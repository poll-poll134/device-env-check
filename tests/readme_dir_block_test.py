#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""README「目录」块路径门禁

背景：README 的目录块是纯文本（不在反引号/链接里），doc_paths_test 检查不到。
`stability.py` 实际在 `scripts/stability.py`，README 却写成根目录——用户按文档执行会失败。

断言：目录块里每一条「路径 + 说明」的路径都必须真实存在。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


text = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
m = re.search(r"^## 目录\s*\n\s*```\n(.*?)\n```", text, re.S | re.M)
check("找到 README 目录块", bool(m))
entries = []
if m:
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        token = parts[0]
        # 只校验 ASCII 路径 token；以中文开头的续行（如"工程工具索引见 …"）跳过
        if not re.fullmatch(r"[A-Za-z0-9_./-]+", token):
            continue
        entries.append(token)

check("目录块含条目", len(entries) >= 10, str(len(entries)))
missing = [e for e in entries if not os.path.exists(os.path.join(ROOT, e))]
check("目录块所有路径都存在", not missing, str(missing))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print(f"[PASS] README 目录块路径全部存在（{len(entries)} 条）")
