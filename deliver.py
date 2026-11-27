#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deliver.py —— 生成交付用脱敏数据

用法:
    python3 deliver.py <原始 probe.txt> <输出文件>
    python3 deliver.py --check <文件> [<文件>...]   # 断言无明文敏感值残留
"""
import sys

from mask import is_sensitive, mask_text


def write(src, dst):
    text = open(src, encoding="utf-8", errors="replace").read()
    with open(dst, "w", encoding="utf-8") as f:
        f.write(mask_text(text))
    print(f"written: {dst}")


def check(paths):
    bad = 0
    for p in paths:
        for ln in open(p, encoding="utf-8", errors="replace"):
            if "=" not in ln:
                continue
            k, v = ln.split("=", 1)
            v = v.strip()
            if is_sensitive(k.strip()) and v and "*" not in v and not v.startswith("ERR"):
                print(f"[FAIL] {p}: {k.strip()} 含明文值")
                bad += 1
    print("[PASS] 交付文件无明文敏感值" if not bad else f"[FAIL] {bad} 处未脱敏")
    return 0 if not bad else 1


def check_json(paths):
    """递归扫描 JSON 中所有字符串值，敏感键不得出现明文"""
    import json

    bad = 0

    def walk(node, key=""):
        nonlocal bad
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, k)
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str):
            if is_sensitive(key) and node and "*" not in node and not node.startswith("ERR"):
                print(f"[FAIL] JSON 字段 {key} 含明文：{node[:40]}")
                bad += 1

    for p in paths:
        try:
            walk(json.load(open(p, encoding="utf-8")))
        except Exception as e:
            print(f"[FAIL] {p} 不是合法 JSON：{e}")
            bad += 1
    print("[PASS] JSON 无明文敏感值" if not bad else f"[FAIL] {bad} 处未脱敏")
    return 0 if not bad else 1


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--check":
        sys.exit(check(sys.argv[2:]))
    if len(sys.argv) >= 3 and sys.argv[1] == "--check-json":
        sys.exit(check_json(sys.argv[2:]))
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    write(sys.argv[1], sys.argv[2])
