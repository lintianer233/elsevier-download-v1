#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 含氟卡宾清单.html 这类参考清单中提取 Elsevier (10.1016/) DOI。
- 按 <details class='grp'> 分组，组名取自 <span class='gname'>
- 每个组内收集 <span class='doi'> 裸 DOI
- 只保留 10.1016/ 前缀（Elsevier/ScienceDirect）
- 可选 --group 过滤：组名包含该子串才纳入（如 "Tetrahedron Letters"）

输出 JSON：{"groups":{"组名":[doi...]}, "dois":[...去重], "count":N}
与 dl_elsevier_batch.py 的 --list 输入格式兼容（脚本读 ['dois']）。

用法:
  python parse_elsevier.py "D:/BaiduNetdiskDownload/含氟卡宾清单.html" elsevier_items.json
  python parse_elsevier.py "清单.html" cpl.json --group "Chemical Physics Letters"
"""
import argparse, re, json, html as htmllib

def norm(s):
    return htmllib.unescape(s).strip().lower()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html", help="清单 HTML 文件路径")
    ap.add_argument("out", help="输出 JSON 路径")
    ap.add_argument("--group", default=None,
                    help="仅纳入组名包含该子串的分组（为空=全部 Elsevier 组）")
    args = ap.parse_args()

    raw = open(args.html, encoding="utf-8").read()
    groups = {}
    flat = []
    for g in re.finditer(r"<details class='grp'>[\s\S]*?</details>", raw):
        block = g.group(0)
        gm = re.search(r"<span class='gname'>([^<]*)</span>", block)
        gname = htmllib.unescape(gm.group(1)).strip() if gm else "(未命名组)"
        if args.group and args.group not in gname:
            continue
        dois = []
        for dm in re.finditer(r"<span class='doi'>([^<]*)</span>", block):
            d = norm(dm.group(1))
            if d.startswith("10.1016/"):
                dois.append(d)
        if not dois:
            continue
        groups[gname] = dois
        for d in dois:
            if d not in flat:
                flat.append(d)

    out = {"groups": groups, "dois": flat, "count": len(flat)}
    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"组数: {len(groups)}  总 Elsevier DOI(去重): {len(flat)}")
    for k, v in groups.items():
        print(f"  {k}: {len(v)}")
    print("写出 ->", args.out)

if __name__ == "__main__":
    main()
