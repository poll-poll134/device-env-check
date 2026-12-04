#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评分可比性口径门禁（#156 D4/D5）

要求：CLI 报告与 App 报告模板都必须明确写出
1. 相对指数是「规则集 X 内相对指数」
2. 不同规则集/指纹的分数不可直接比较

背景：客户 Redmi 容器 77（规则 1.2.0）→ 90.3（规则 1.3.1）被误读为风险下降；
实际计分范围已变（K04–K07 移出），跨规则分数不可比。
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


cli = open(os.path.join(ROOT, "report_doc.py"), encoding="utf-8").read()
app = open(os.path.join(ROOT, "apk/src/com/dsh/probe/ReportContent.kt"), encoding="utf-8").read()
home = open(os.path.join(ROOT, "apk/src/com/dsh/probe/Ui.kt"), encoding="utf-8").read()
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()

for name, text in (("CLI 报告", cli), ("App 报告", app)):
    check(f"{name} 写明「规则集 X 内相对指数」", "内相对指数" in text)
    check(f"{name} 写明不同规则集不可直接比较", "不可直接比较" in text)

check("首页标注分数可比范围", "分数仅同规则可比" in home)
check("README 说明分数只在同一规则集内可比", "分数只在同一规则集内可比" in readme)

# 实际生成的 CLI 报告里必须出现
import subprocess
import tempfile

with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "s.json")
    md = os.path.join(d, "r.md")
    fix = os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt")
    subprocess.run([sys.executable, "score.py", fix, "--json", js], cwd=ROOT,
                   capture_output=True, text=True)
    subprocess.run([sys.executable, "report_doc.py", fix, js, md], cwd=ROOT,
                   capture_output=True, text=True)
    text = open(md, encoding="utf-8").read() if os.path.exists(md) else ""
    check("生成的报告含规则集限定条款", "内相对指数" in text and "不可直接比较" in text)
    check("报告含计分集合/舍入/INFO 口径",
          "计分集合：" in text and "舍入：" in text and "INFO/未知：" in text)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 评分可比性口径门禁通过")
