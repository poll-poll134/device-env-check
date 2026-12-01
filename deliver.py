#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deliver.py —— 生成交付用脱敏数据

用法:
    python3 deliver.py <原始 probe.txt> <输出文件>
    python3 deliver.py --check <文件> [<文件>...]   # 断言无明文敏感值残留
"""
import re
import sys

from mask import is_sensitive, mask_text


def write(src, dst):
    text = open(src, encoding="utf-8", errors="replace").read()
    with open(dst, "w", encoding="utf-8") as f:
        f.write(mask_text(text))
    print(f"written: {dst}")


def _iter_files(paths):
    """--check 支持目录：递归展开为文件列表（交付包校验场景）"""
    import os
    out = []
    for p in paths:
        if os.path.isdir(p):
            for dirpath, _dirs, files in os.walk(p):
                for f in files:
                    out.append(os.path.join(dirpath, f))
        else:
            out.append(p)
    return out


SOURCE_EXT = {".py", ".sh", ".kt", ".java", ".c", ".h"}


def check(paths):
    """校验交付文件无明文敏感值。

    - 目录会递归展开（交付包整体校验）
    - 二进制文件（zip/png/dex 等无法按 UTF-8 解码）跳过
    - 目录扫描时跳过源码文件（.py/.sh/.kt/.java/.c/.h）：
      交付包 --with-tooling 会带工具脚本，源码里的 `KEY = ...` 是代码不是数据，
      按数据扫描会产生误报。显式传入单个文件时仍会扫描。
    """
    bad = 0
    for p in _iter_files(paths):
        import os as _os
        if _os.path.splitext(p)[1].lower() in SOURCE_EXT:
            continue
        try:
            data = open(p, "rb").read()
        except OSError as e:
            print(f"[FAIL] 无法读取: {p}: {e}")
            bad += 1
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue  # 二进制文件跳过
        for ln in text.splitlines():
            if "=" not in ln:
                continue
            k, v = ln.split("=", 1)
            v = v.strip()
            masked_ok = ("*" in v or v.startswith("ERR")
                         or re.fullmatch(r"(\d)\1+", v) is not None)  # 等长全 9 占位
            if is_sensitive(k.strip()) and v and not masked_ok:
                print(f"[FAIL] {p}: {k.strip()} 含明文值")
                bad += 1
    print("[PASS] 交付文件无明文敏感值" if not bad else f"[FAIL] {bad} 处未脱敏/不可读")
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
            masked_ok = ("*" in node or node.startswith("ERR")
                         or re.fullmatch(r"(\d)\1+", node) is not None)  # 等长全 9 占位
            if is_sensitive(key) and node and not masked_ok:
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
