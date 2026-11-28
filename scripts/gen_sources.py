#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 docs/b1-design.md §11 生成 docs/sources.json（来源注册表）

用法:
    python3 scripts/gen_sources.py           # 写入
    python3 scripts/gen_sources.py --check   # 只校验是否最新（CI/测试用）
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESIGN = os.path.join(ROOT, "docs/b1-design.md")
OUT = os.path.join(ROOT, "docs/sources.json")


def parse_registry():
    text = open(DESIGN, encoding="utf-8").read()
    seg = text.split("只登记**实际使用的来源**", 1)[1].split("新增来源必须同时更新注册表", 1)[0]
    sources = {}
    for line in seg.splitlines():
        if not line.startswith("|") or line.startswith("|---") or "`" not in line:
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        ids = re.findall(r"`([^`]+)`", cells[0])
        kind = cells[1].replace("`", "").strip()
        desc = cells[2] if len(cells) > 2 else ""
        desc = desc.replace("`", "").strip()
        for sid in ids:
            sources[sid] = {"name": sid, "kind": kind, "description": desc}
    return sources


def main():
    data = {"version": 1, "sources": parse_registry()}
    text = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        current = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if current != text:
            print("[FAIL] docs/sources.json 与设计 §11 不一致，请运行 python3 scripts/gen_sources.py")
            return 1
        print(f"[PASS] sources.json 与设计 §11 一致（{len(data['sources'])} 个来源）")
        return 0
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"written: docs/sources.json（{len(data['sources'])} 个来源）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
