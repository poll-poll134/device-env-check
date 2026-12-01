#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 与 check_all 测试清单对账

背景：CI 的 python-checks 与 scripts/check_all.sh 都显式枚举测试，
两边各加各的会导致「CI 有、本地没有」——本地全绿但 CI 失败，或反之。
曾发生 15 个测试只进 CI 未进 check_all（Codex P2 指出）。

规则：CI python-checks 中每个 `python3 tests/*.py` 或 `python3 scripts/*.py`
（单行命令）必须也出现在 check_all.sh 中。
"""
import json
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


ci_path = os.path.join(ROOT, ".github/workflows/ci.yml")
text = open(ci_path, encoding="utf-8").read()
# 只取 python-checks job 片段
start = text.find("  python-checks:")
end = text.find("\n  gate-tests:")
job = text[start:end]
cmds = []
for line in job.splitlines():
    line = line.strip()
    m = re.match(r"(?:run: )?python3 (tests/[\w/]+\.py|scripts/[\w/]+\.py)( .*)?$", line)
    if m:
        cmds.append(f"python3 {m.group(1)}")
cmds = list(dict.fromkeys(cmds))
check("解析到 CI python 测试命令", len(cmds) >= 20, str(len(cmds)))

check_all = open(os.path.join(ROOT, "scripts/check_all.sh"), encoding="utf-8").read()
missing = [c for c in cmds if c not in check_all]
check("CI 的 Python 测试都出现在 check_all.sh 中", not missing, "；".join(missing))

# 反向：check_all 中 step 提到的 tests/*.py 必须存在于 CI 或明确标注仅本地
local_only = []
for m in re.finditer(r'step "[^"]+" python3 (tests/[\w/]+\.py)', check_all):
    local_only.append(m.group(1))
not_in_ci = [c for c in dict.fromkeys(local_only) if c.replace("tests/", "tests/") not in job]
# 允许仅本地运行的历史测试白名单
ALLOW_LOCAL_ONLY = set()
bad = [c for c in not_in_ci if c not in ALLOW_LOCAL_ONLY]
check("check_all 的 Python 测试也出现在 CI 中", not bad, "；".join(bad))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print(f"[PASS] CI 与 check_all 测试清单一致（CI {len(cmds)} 条 / check_all {len(set(local_only))} 条）")
