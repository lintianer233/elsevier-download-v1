#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Elsevier ScienceDirect 全文 PDF 下载器（走 api.elsevier.com 官方 API 通道）
- 绕过 Web CDN 的 Cloudflare 反爬（api.elsevier.com 无 Cloudflare 前置）
- 需要免费的 Elsevier API Key（https://dev.elsevier.com 注册获取）
- 机构需开通 "Full-text Article Retrieval API" 权限；若限校园IP，请连机构VPN后运行

用法:
  python dl_elsevier_api.py --key <APIKEY> --pii S0009261472871793 --out out.pdf
  python dl_elsevier_api.py --key <APIKEY> --doi "10.1016/0009-2614(72)87179-3" --out out.pdf
  # 或从环境变量读取 key:
  set ELSEVIER_API_KEY=xxxx
  python dl_elsevier_api.py --doi "10.1016/0009-2614(72)87179-3" --out out.pdf
"""
import argparse, os, sys, json, time
import requests

API = "https://api.elsevier.com/content/article"

def build_url(pii=None, doi=None):
    if pii:
        return f"{API}/PII/{pii}", {"httpAccept": "application/pdf"}
    if doi:
        from urllib.parse import quote
        return f"{API}/DOI/{quote(doi)}", {"httpAccept": "application/pdf"}
    raise SystemExit("必须提供 --pii 或 --doi")

def download(key, pii=None, doi=None, out=None, timeout=90):
    url, params = build_url(pii, doi)
    params["apiKey"] = key
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/pdf",
    }
    print(f"[*] GET {url}")
    r = requests.get(url, params=params, headers=headers, timeout=timeout)
    ct = r.headers.get("content-type", "")
    print(f"[*] HTTP {r.status_code}  Content-Type: {ct}  长度: {len(r.content)}")
    if r.status_code == 200 and "application/pdf" in ct and r.content[:4] == b"%PDF":
        if not out:
            stem = pii or (doi.replace("/", "_").replace("(", "").replace(")", "") if doi else "elsevier")
            out = f"{stem}.pdf"
        with open(out, "wb") as f:
            f.write(r.content)
        print(f"[OK] 已保存: {out}  ({len(r.content)/1024:.1f} KB)")
        return True
    # 非 PDF：打印错误正文（通常是 entitlement / IP 限制 / 无权限）
    print("[!] 未返回有效 PDF，响应前 600 字：")
    try:
        print(r.content[:600].decode("utf-8", "replace"))
    except Exception:
        print(r.content[:600])
    # 尝试解析 JSON 错误
    try:
        j = r.json()
        print("[!] API 错误信息:", json.dumps(j, ensure_ascii=False)[:600])
    except Exception:
        pass
    return False

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default=os.environ.get("ELSEVIER_API_KEY", ""))
    ap.add_argument("--pii", default=None)
    ap.add_argument("--doi", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    if not args.key:
        print("缺少 API Key：请用 --key 或环境变量 ELSEVIER_API_KEY")
        sys.exit(2)
    if not args.pii and not args.doi:
        print("必须提供 --pii 或 --doi")
        sys.exit(2)
    ok = download(args.key, pii=args.pii, doi=args.doi, out=args.out)
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
