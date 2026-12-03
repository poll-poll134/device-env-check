#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行时完整性诊断报告段门禁（#162）

断言：
1. 默认探针（无 RI 键）报告不出现「运行时完整性诊断」段
2. opt-in 探针（含 PROBE_RI_OPT_IN + RI_*）报告出现该段，且列出三项观测
3. 该段不改变评分（同输入分数一致）与规则集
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


BASE = os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt")
with tempfile.TemporaryDirectory() as d:
    # 默认
    probe = os.path.join(d, "p.txt")
    text = open(BASE, encoding="utf-8").read()
    open(probe, "w", encoding="utf-8").write(text)
    js = os.path.join(d, "s.json")
    md = os.path.join(d, "r.md")
    subprocess.run([sys.executable, "score.py", probe, "--json", js], cwd=ROOT,
                   capture_output=True, text=True)
    subprocess.run([sys.executable, "report_doc.py", probe, js, md], cwd=ROOT,
                   capture_output=True, text=True)
    default_report = open(md, encoding="utf-8").read() if os.path.exists(md) else ""
    check("默认报告无运行时完整性段", "运行时完整性诊断" not in default_report)

    # opt-in
    ri_probe = os.path.join(d, "pri.txt")
    ri_text = text.rstrip("\n") + (
        "\nPROBE_RI_OPT_IN=1\n"
        "RI_STATUS=tracer=0 seccomp=2 nonewprivs=0 state=S\n"
        "RI_MAPS=total=3298 exec=328 anonExec=1 suspect=none\n"
        "RI_MOUNTINFO=mountinfo=lt100 lines=88\n")
    open(ri_probe, "w", encoding="utf-8").write(ri_text)
    ri_js = os.path.join(d, "sri.json")
    ri_md = os.path.join(d, "rri.md")
    subprocess.run([sys.executable, "score.py", ri_probe, "--json", ri_js], cwd=ROOT,
                   capture_output=True, text=True)
    subprocess.run([sys.executable, "report_doc.py", ri_probe, ri_js, ri_md], cwd=ROOT,
                   capture_output=True, text=True)
    ri_report = open(ri_md, encoding="utf-8").read() if os.path.exists(ri_md) else ""
    check("opt-in 报告含运行时完整性段", "运行时完整性诊断（可选，不计分）" in ri_report)
    check("段编号连续（2.1 → 2.2）",
          "## 2.1 评分口径" in ri_report and "## 2.2 运行时完整性诊断" in ri_report
          and "## 2.3 运行时完整性诊断" not in ri_report)
    check("段内列出三项观测",
          all(k in ri_report for k in ("RI_STATUS", "RI_MAPS", "RI_MOUNTINFO")))
    check("段内声明不进入评分", "不进入评分" in ri_report)

    # 评分不变
    d1 = __import__("json").load(open(js, encoding="utf-8"))
    d2 = __import__("json").load(open(ri_js, encoding="utf-8"))
    check("RI_* 不改变计分/命中/指数",
          (d1["total"], d1["hit"], d1["score"]) == (d2["total"], d2["hit"], d2["score"]),
          f"{(d1['total'], d1['hit'], d1['score'])} vs {(d2['total'], d2['hit'], d2['score'])}")
    check("RI_* 不改变规则指纹", d1["ruleset"] == d2["ruleset"])

    # Codex P2：长 suspect 路径不得被静默截断
    long_probe = os.path.join(d, "plong.txt")
    long_path = "/data/app/~~abcdefghijklmnop==/com.example.verylongpackage-$RANDOM/base.apk!/lib/arm64-v8a/libfrida-gadget.so"
    long_maps = "total=3298 exec=328 anonExec=1 capped=0 system_lib=1068 " \
                "suspect=" + long_path + "," + long_path.replace("gadget", "gadget2")
    open(long_probe, "w", encoding="utf-8").write(
        ri_text.replace("RI_MAPS=total=3298 exec=328 anonExec=1 suspect=none",
                        "RI_MAPS=" + long_maps))
    lj = os.path.join(d, "sl.json")
    lm = os.path.join(d, "rl.md")
    subprocess.run([sys.executable, "score.py", long_probe, "--json", lj], cwd=ROOT,
                   capture_output=True, text=True)
    subprocess.run([sys.executable, "report_doc.py", long_probe, lj, lm], cwd=ROOT,
                   capture_output=True, text=True)
    long_report = open(lm, encoding="utf-8").read() if os.path.exists(lm) else ""
    check("长 suspect 路径完整保留（不静默截断）",
          long_path in long_report and long_path.replace("gadget", "gadget2") in long_report,
          "报告未完整包含 suspect 路径")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 运行时完整性诊断报告段门禁通过")
