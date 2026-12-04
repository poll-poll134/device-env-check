#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评分口径双实现一致性门禁（#197）

断言 CLI 报告与 App 报告模板都表达同样的四件事：
1. 规则集内相对指数、跨规则集不可直接比较
2. 计分集合（固定 31，K04–K07 不计分）
3. 舍入方式（一位小数；更早为整数）
4. INFO/未知数量与"其中计分项按未命中处理"
5. 不计分 ≠ 恢复正常
"""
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


app = open(os.path.join(ROOT, "apk/src/com/dsh/probe/ReportContent.kt"), encoding="utf-8").read()

with tempfile.TemporaryDirectory() as d:
    probe = os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt")
    js, md = os.path.join(d, "s.json"), os.path.join(d, "r.md")
    subprocess.run([sys.executable, "score.py", probe, "--json", js], cwd=ROOT,
                   capture_output=True, text=True)
    subprocess.run([sys.executable, "report_doc.py", probe, js, md], cwd=ROOT,
                   capture_output=True, text=True)
    cli = open(md, encoding="utf-8").read() if os.path.exists(md) else ""

for label, text in (("CLI", cli), ("App", app)):
    check(f"{label}: 规则集内相对指数", "内相对指数" in text)
    check(f"{label}: 跨规则集不可直接比较", "不可直接比较" in text)
    check(f"{label}: 计分集合固定 31", "计分集合" in text or "固定 ${r.scored}" in text)
    check(f"{label}: K04–K07 不计分", "K04–K07" in text)
    check(f"{label}: 舍入说明", "舍入" in text and "整数" in text)
    check(f"{label}: INFO/未知数量", "INFO/未知" in text)
    check(f"{label}: 不计分 ≠ 恢复正常", "不计分 ≠ 恢复正常" in text or "不计分 ≠ 恢复正常" in text)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 评分口径双实现一致")
