#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""探针自身制品身份（#162 Phase 2 候选 B）门禁

- opt-in 时报告出现「探针制品身份（可选，不计分）」段
- 默认运行不出现；不改变评分/规则指纹
- run.sh / README 暴露 --artifact-identity
"""
import json
import os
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
AI_LINES = """PROBE_AI_OPT_IN=1
AI_STATUS=OK
AI_PKG=com.dsh.probe
AI_VERSION=1.24.0(12400)
AI_SIGNER_SHA256=607129b4bbf820800f37ed8c5938664fee83f0722bb988129cb0c0f91cb41495
AI_INSTALLER=unknown
AI_APK_FILES=1
AI_APK_TOTAL_BYTES=770573
AI_BASE_SHA256=base.apk=deadbeef
AI_SPLITS_SHA256=none
AI_LIMIT_EXCEEDED=NO
AI_RUNTIME_CODE=not_observable
"""


def run(probe_path):
    d = tempfile.mkdtemp()
    js, md = os.path.join(d, "s.json"), os.path.join(d, "r.md")
    subprocess.run([sys.executable, "score.py", probe_path, "--json", js], cwd=ROOT,
                   capture_output=True, text=True)
    subprocess.run([sys.executable, "report_doc.py", probe_path, js, md], cwd=ROOT,
                   capture_output=True, text=True)
    return json.load(open(js, encoding="utf-8")), open(md, encoding="utf-8").read()


d = tempfile.mkdtemp()
opt = os.path.join(d, "opt.txt")
open(opt, "w", encoding="utf-8").write(
    open(BASE, encoding="utf-8").read().rstrip("\n") + "\n" + AI_LINES)
j_opt, r_opt = run(opt)
j_def, r_def = run(BASE)

check("opt-in 报告出现 AI 段", "探针制品身份（可选，不计分）" in r_opt)
check("AI 段含签名摘要", "AI_SIGNER_SHA256" in r_opt and "607129b4" in r_opt)
check("AI 段声明不计分/非硬件证明", "不进入评分" in r_opt and "不构成硬件证明" in r_opt)
check("默认报告不含 AI 段", "探针制品身份" not in r_def)
# Codex P2：split 摘要不得被静默截断
long_split = ",".join("split%d.apk=%s" % (i, "a" * 64) for i in range(3))
d2 = tempfile.mkdtemp()
p2 = os.path.join(d2, "opt2.txt")
open(p2, "w", encoding="utf-8").write(
    open(BASE, encoding="utf-8").read().rstrip("\n") + "\n"
    + AI_LINES.replace("AI_SPLITS_SHA256=none", "AI_SPLITS_SHA256=" + long_split))
_, r2 = run(p2)
check("split 摘要完整展示", long_split in r2 and "截断" not in r2)
check("AI 不改变分数", j_opt["score"] == j_def["score"] and j_opt["hit"] == j_def["hit"])
check("AI 不改变规则指纹", j_opt["ruleset"]["fingerprint"] == j_def["ruleset"]["fingerprint"])

sh = open(os.path.join(ROOT, "run.sh"), encoding="utf-8").read()
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("run.sh 支持 --artifact-identity", "--artifact-identity" in sh and "artifact_identity" in sh)
check("README 记录 --artifact-identity", "--artifact-identity" in readme)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 探针制品身份门禁通过")
