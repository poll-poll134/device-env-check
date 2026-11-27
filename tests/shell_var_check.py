#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shell 变量展开校验：$VAR 后紧跟非 ASCII 字符会被 bash 当作变量名的一部分

`set -u` 下会报 unbound variable，且在成功路径上不会暴露，容易漏到失败路径才炸。
已在本仓出现多次（$RC）、$RELEASE_KEYSTORE）、$f，）。
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# $VAR 后紧跟非 ASCII（未加花括号）
BAD = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)([^\x00-\x7f])")
# 排除注释行中的示例
fails = 0
for path in glob.glob(os.path.join(ROOT, "**", "*.sh"), recursive=True):
    if "/archive/" in path:
        continue
    for ln, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        for m in BAD.finditer(line):
            print(f"  [FAIL] {os.path.relpath(path, ROOT)}:{ln} "
                  f"${m.group(1)} 后紧跟 {m.group(2)!r}，应写 ${{{m.group(1)}}}")
            fails += 1

if fails:
    print(f"[FAIL] {fails} 处危险变量展开")
    sys.exit(1)
print("[PASS] Shell 变量展开写法安全")
