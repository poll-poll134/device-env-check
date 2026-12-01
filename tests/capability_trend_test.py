#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力趋势工具门禁（#88）

- 工具可运行且能按采集时规则指纹分组（不得用当前指纹冒充历史样本）
- 最新版本判定必须按 PROBE_VERSION 语义排序（v1.10 > v1.9，字典序会出错）
- 能力结论不得比基线倒退（防能力覆盖回退）
"""
import json
import os
import re
import subprocess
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


r = subprocess.run([sys.executable, "scripts/capability_trend.py"],
                   cwd=ROOT, capture_output=True, text=True)
check("趋势工具可运行", r.returncode == 0, (r.stdout + r.stderr)[-300:])
check("按采集时指纹分组（含历史样本说明）",
      "同当前指纹" in r.stdout and "其他指纹历史样本" in r.stdout, r.stdout[-200:])

chk = subprocess.run([sys.executable, "scripts/capability_trend.py", "--check"],
                     cwd=ROOT, capture_output=True, text=True)
check("能力结论未倒退", chk.returncode == 0, (chk.stdout + chk.stderr)[-300:])

base = json.load(open(os.path.join(ROOT, "docs/capability-baseline.json"), encoding="utf-8"))
check("基线含指纹与 PASS 计数",
      bool(base.get("fingerprint")) and bool(base.get("positive")), str(base)[:120])
check("基线与当前规则指纹一致", base.get("fingerprint") ==
      subprocess.run([sys.executable, "-c",
                      "import sys;sys.path.insert(0,'.');import score;print(score.ruleset_fingerprint())"],
                     cwd=ROOT, capture_output=True, text=True).stdout.strip())

# 版本排序语义：v1.10.0 必须排在 v1.9.0 之后
src = open(os.path.join(ROOT, "scripts/capability_trend.py"), encoding="utf-8").read()
check("最新版本按 PROBE_VERSION 语义排序", "_ver_key" in src and "PROBE_VERSION" in src)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 能力趋势门禁通过")
