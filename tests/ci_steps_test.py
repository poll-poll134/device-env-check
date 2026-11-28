#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 步骤引用完整性校验

防止 workflow 里引用了仓库中不存在的脚本/测试文件（这类问题在分支合并、
拆分 PR 时很容易出现：某个步骤属于另一个尚未合并的分支）。

检查范围：
- `python3 <repo 路径>`、`bash <repo 路径>`、`./<repo 路径>`
- 只校验仓库内相对路径（以 tests/ scripts/ gate/ apk/ docs/ 开头，或以 ./ 开头）
- 忽略 /tmp/ 等绝对路径与变量（$、`）
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, ".github/workflows/ci.yml")

if not os.path.exists(WF):
    print("[FAIL] 未找到 ci.yml")
    sys.exit(1)

text = open(WF, encoding="utf-8").read()
PREFIXES = ("tests/", "scripts/", "gate/", "apk/", "docs/", "baselines/")

refs = set()
for m in re.finditer(r"(?:python3|bash|sh|java -jar)?\s*(\./[A-Za-z0-9_./-]+|[A-Za-z0-9_./-]+\.(?:py|sh))", text):
    p = m.group(1)
    if p.startswith("./"):
        p = p[2:]
    elif not p.startswith(PREFIXES):
        continue
    if any(c in p for c in "$`*"):
        continue
    refs.add(p)

fails = 0
checked = 0
for p in sorted(refs):
    if not p.startswith(PREFIXES):
        continue
    path = os.path.join(ROOT, p)
    checked += 1
    if not os.path.exists(path):
        print(f"  [FAIL] ci.yml 引用了不存在的文件: {p}")
        fails += 1
        continue
    if p.endswith(".sh") and not os.access(path, os.X_OK) and ("bash " in text or f"./{p}" in text):
        print(f"  [FAIL] 脚本没有可执行权限: {p}")
        fails += 1

# ---- 结构检查：内联 run 后面不得再跟更深缩进的行（曾把新步骤插进 run 块，
#      导致 `run: |` 变成空块、脚本行被挂到下一个 step 上，workflow 解析失败）----
lines = text.splitlines()
step_indent = None
prev_run_inline = False
for i, line in enumerate(lines):
    if not line.strip():
        continue
    indent = len(line) - len(line.lstrip())
    stripped = line.lstrip()
    if indent == 6 and stripped.startswith("- "):
        step_indent = 6
        prev_run_inline = False
        continue
    if step_indent is None:
        continue
    if indent <= step_indent:
        prev_run_inline = False
        continue
    if stripped.startswith("run:"):
        value = stripped[len("run:"):].strip()
        prev_run_inline = bool(value) and value not in ("|", ">", "|-", ">-")
        continue
    if prev_run_inline:
        print(f"  [FAIL] ci.yml:{i+1} 内联 run 之后出现更深缩进行，YAML 结构已损坏")
        fails += 1
        break

if fails:
    print(f"[FAIL] {fails} 处 CI 引用/结构问题（检查 {checked} 个路径）")
    sys.exit(1)
print(f"[PASS] CI 步骤引用的 {checked} 个仓库文件均存在，且步骤结构正常")
