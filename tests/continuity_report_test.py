#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境连续性诊断（#246）门禁

断言：
1. opt-in 时 CLI 报告出现「环境连续性诊断（可选，不计分）」段并展示 EC_* 观测
2. 默认运行不出现该段
3. EC_* 不进入评分、不改变分数/规则指纹
4. run.sh 暴露 --continuity 且 README 有用法
"""
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


BASE = os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt")
EC_LINES = """PROBE_EC_OPT_IN=1
EC_STATUS=OK
EC_RUN_COUNT=2
EC_IDENTITY=SAME
EC_CHANGED_KEYS=none
EC_CLOCK_DRIFT_MS=12
EC_CLOCK_STATUS=OK
EC_LAST_AGE_MS=3600000
EC_BOOT_CHANGED=NO
"""


def run(probe_path):
    d = tempfile.mkdtemp()
    js = os.path.join(d, "s.json")
    md = os.path.join(d, "r.md")
    subprocess.run([sys.executable, "score.py", probe_path, "--json", js],
                   cwd=ROOT, capture_output=True, text=True)
    subprocess.run([sys.executable, "report_doc.py", probe_path, js, md],
                   cwd=ROOT, capture_output=True, text=True)
    return json.load(open(js, encoding="utf-8")), open(md, encoding="utf-8").read()


d = tempfile.mkdtemp()
opt = os.path.join(d, "opt.txt")
base = open(BASE, encoding="utf-8").read()
open(opt, "w", encoding="utf-8").write(base.rstrip("\n") + "\n" + EC_LINES)
j_opt, r_opt = run(opt)
j_def, r_def = run(BASE)

check("opt-in 报告出现 EC 段", "环境连续性诊断（可选，不计分）" in r_opt)
check("EC 段展示 identity", "EC_IDENTITY" in r_opt and "SAME" in r_opt)
check("EC 段注明不计分", "不进入评分" in r_opt)
check("默认报告不含 EC 段", "环境连续性诊断" not in r_def)
check("EC 不改变分数", j_opt["score"] == j_def["score"] and j_opt["hit"] == j_def["hit"])
check("EC 不改变规则指纹", j_opt["ruleset"]["fingerprint"] == j_def["ruleset"]["fingerprint"])
check("EC 不进入计分集合", j_opt["total"] == j_def["total"] == 29)

sh = open(os.path.join(ROOT, "run.sh"), encoding="utf-8").read()
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("run.sh 支持 --continuity", "--continuity" in sh and "environment_continuity" in sh)
check("README 记录 --continuity", "--continuity" in readme)
check("multiround 透传 --continuity",
      "--continuity" in open(os.path.join(ROOT, "scripts/multiround.sh"), encoding="utf-8").read())

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 环境连续性诊断门禁通过")
