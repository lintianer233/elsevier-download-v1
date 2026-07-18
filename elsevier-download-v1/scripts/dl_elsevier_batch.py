#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Elsevier (ScienceDirect) 批量下载器  —  api.elsevier.com 通道
- 主 PDF: 走 api.elsevier.com (无 Cloudflare 前置，需免费 API Key + 机构 entitlement)
- SI (补充材料): 尽力而为 —— 用真实 Edge(CDP 调试端口) 访问文章页提取 SI 链接，
                 经 els-cdn.com (未被 Cloudflare 拦) 下载；无 SI / 检测受限则跳过
- 支持: --list 批量, --interval 间隔秒, 断点续传(跳过已下主PDF), 单篇容错

用法:
  set ELSEVIER_API_KEY=xxxx
  python dl_elsevier_batch.py --list elsevier_two_journals.json --interval 15 \
        --out "D:/BaiduNetdiskDownload/含氟卡宾20260713"
"""
import argparse, os, sys, json, time, re
from urllib.parse import quote
import requests
from playwright.sync_api import sync_playwright

API = "https://api.elsevier.com/content/article"
CDP = "http://127.0.0.1:9229"
HOST = "https://www.sciencedirect.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0"

def log(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)

def pii_of(doi):
    return ''.join(c for c in doi.split('/')[-1] if c.isalnum())

def safe_name(doi):
    # 与手动下载文件名保持一致：仅把 '/' 换 '_'，保留括号（Windows 文件名允许）
    return doi.replace('/', '_').replace(':', '_')

def pdf_path(out, doi):
    return os.path.join(out, safe_name(doi) + ".pdf")

def dl_pdf(doi, key, out):
    url = f"{API}/DOI/{quote(doi)}"
    params = {"apiKey": key, "httpAccept": "application/pdf"}
    r = requests.get(url, params=params, headers={"User-Agent": UA, "Accept": "application/pdf"}, timeout=90)
    if r.status_code == 200 and r.content[:4] == b"%PDF":
        p = pdf_path(out, doi)
        with open(p, "wb") as f:
            f.write(r.content)
        return True, len(r.content)
    return False, r.status_code

def find_si_links(doi, ctx, max_retry=2):
    """真实 Edge 访问文章页，提取 SI 真实链接 (mmc / attachment / els-cdn / supplementary)"""
    pii = pii_of(doi)
    last_err = None
    for attempt in range(max_retry):
        pg = ctx.new_page()
        try:
            r = pg.goto(f"{HOST}/science/article/pii/{pii}", wait_until='domcontentloaded', timeout=30000)
            if not (r and r.status == 200):
                last_err = f"HTTP {r.status if r else 'None'}"
                pg.close(); time.sleep(3); continue
            pg.wait_for_timeout(3000)
            links = pg.evaluate("""()=>{
                const as=[...document.querySelectorAll('a[href]')];
                const out=[];
                for(const e of as){
                    const t=(e.textContent||'').trim(); const h=e.getAttribute('href')||'';
                    if(/mmc|attachment|els-cdn|supplementary|s2\\.0.*(?:mmc|sup)/i.test(t+' '+h)){
                        try{ out.push(new URL(h, location.href).href); }catch(e){ out.push(h); }
                    }
                }
                // 也看页面文本是否含 Supplementary material 区
                const hasSup=/supplementary material|supporting information/i.test(document.body.innerText);
                return {links:[...new Set(out)], hasSup};
            }""")
            pg.close()
            if links.get('hasSup') or links.get('links'):
                return links.get('links', []), None
            return [], None  # 无 SI
        except Exception as e:
            last_err = str(e)[:100]
            try: pg.close()
            except Exception: pass
            time.sleep(3)
    return [], last_err  # 检测受限(如 Cloudflare)

def dl_si(url, ctx, dest):
    """真实 Edge 导航 els-cdn SI URL 并捕获下载"""
    pg = ctx.new_page()
    try:
        with pg.expect_download(timeout=45000) as dl_info:
            pg.goto(url, wait_until='domcontentloaded', timeout=30000)
        dl = dl_info.value
        dl.save_as(dest)
        sz = os.path.getsize(dest) if os.path.exists(dest) else 0
        pg.close()
        return sz > 0, sz
    except Exception as e:
        pg.close()
        return False, str(e)[:80]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", required=True, help="含 dois 列表的 json (本脚本取 ['dois'])")
    ap.add_argument("--key", default=os.environ.get("ELSEVIER_API_KEY", ""))
    ap.add_argument("--interval", type=int, default=15)
    ap.add_argument("--out", default="D:/BaiduNetdiskDownload/含氟卡宾20260713")
    ap.add_argument("--no-si", action="store_true", help="跳过 SI 检测")
    args = ap.parse_args()
    if not args.key:
        print("缺少 API Key（--key 或环境变量 ELSEVIER_API_KEY）"); sys.exit(2)
    os.makedirs(args.out, exist_ok=True)

    data = json.load(open(args.list, encoding='utf-8'))
    dois = data.get('dois') or data.get('DOI') or (data if isinstance(data, list) else [])
    total = len(dois)
    log(f"清单 DOI 数: {total}，间隔 {args.interval}s，输出 {args.out}")

    done = set(json.load(open("elsevier_done.json")) if os.path.exists("elsevier_done.json") else [])
    no_si = set(json.load(open("elsevier_nosi.json")) if os.path.exists("elsevier_nosi.json") else [])
    si_manifest = json.load(open("elsevier_si.json")) if os.path.exists("elsevier_si.json") else {}

    b = None
    ctx = None
    if not args.no_si:
        try:
            from playwright.sync_api import sync_playwright
            pw = sync_playwright().start()
            b = pw.chromium.connect_over_cdp(CDP)
            ctx = b.contexts[0]
            log("已连接调试 Edge (SI 检测可用)")
        except Exception as e:
            log(f"调试 Edge 连接失败，仅下主PDF: {str(e)[:80]}")
            ctx = None

    stat = {"pdf_ok":0, "pdf_skip":0, "pdf_fail":0, "si_ok":0, "si_none":0, "si_fail":0, "fails":[]}
    for i, doi in enumerate(dois, 1):
        doi = doi.strip().lower()
        log(f"[{i}/{total}] {doi}")
        # ---- 主 PDF ----
        p = pdf_path(args.out, doi)
        if os.path.exists(p) and open(p,'rb').read(4) == b"%PDF":
            stat["pdf_skip"] += 1
            log(f"   主PDF 已存在, 跳过")
        else:
            ok, info = dl_pdf(doi, args.key, args.out)
            if ok:
                stat["pdf_ok"] += 1
                done.add(doi)
                log(f"   主PDF OK ({info/1024:.0f}KB)")
            else:
                stat["pdf_fail"] += 1
                stat["fails"].append((doi, f"pdf:{info}"))
                log(f"   主PDF 失败 HTTP/状态={info}")
        # ---- SI (尽力) ----
        if not args.no_si and ctx is not None and doi not in no_si:
            if doi in si_manifest:
                log(f"   SI 已记录, 跳过检测")
            else:
                si_links, err = find_si_links(doi, ctx)
                if err:
                    stat["si_fail"] += 1
                    log(f"   SI 检测受限: {err}")
                elif si_links:
                    saved = []
                    for j, u in enumerate(si_links, 1):
                        fn = f"{safe_name(doi)}_SI{j}_{os.path.basename(u).split('?')[0] or 'file'}"
                        dest = os.path.join(args.out, fn)
                        ok, sz = dl_si(u, ctx, dest)
                        if ok:
                            saved.append(fn); stat["si_ok"] += 1
                            log(f"   SI{j} OK {fn} ({sz/1024:.0f}KB)")
                        else:
                            log(f"   SI{j} 下载失败")
                    if saved:
                        si_manifest[doi] = saved
                    else:
                        no_si.add(doi)
                else:
                    stat["si_none"] += 1
                    no_si.add(doi)
                    log(f"   无 SI")
        # ---- 间隔 ----
        if i < total:
            time.sleep(args.interval)

    # 保存状态
    json.dump(sorted(done), open("elsevier_done.json","w"), indent=0)
    json.dump(sorted(no_si), open("elsevier_nosi.json","w"), indent=0)
    json.dump(si_manifest, open("elsevier_si.json","w",encoding='utf-8'), ensure_ascii=False, indent=1)
    log("=== 完成 ===")
    log(f"主PDF: 新增{stat['pdf_ok']} 跳过{stat['pdf_skip']} 失败{stat['pdf_fail']}")
    log(f"SI: 有{stat['si_ok']} 无{stat['si_none']} 检测受限{stat['si_fail']}")
    if stat["fails"]:
        log("失败清单:")
        for d, why in stat["fails"]:
            log(f"   {d} -> {why}")

if __name__ == "__main__":
    main()
