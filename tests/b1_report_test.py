#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1 报告三段式测试（设计 §4.3）

检查：环境判据 → 能力矩阵（占位）→ 数据质量 三段顺序与内容，
以及"环境段逐项行数 == chain=environment 数量"。
"""
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def run(args):
    return subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True)


tmp = tempfile.mkdtemp()
fix = "tests/fixtures/probe-cloud-redmi.txt"
sj = os.path.join(tmp, "s.json")
report = os.path.join(tmp, "r.md")
try:
    run(["score.py", fix, "--json", sj])
    d = json.load(open(sj, encoding="utf-8"))
    r = run(["report_doc.py", fix, sj, report])
    check("report_doc 成功", r.returncode == 0, (r.stdout + r.stderr)[-300:])
    text = open(report, encoding="utf-8").read()

    i_env = text.find("## 环境判据（计分）")
    i_cap = text.find("## 能力验证（不计分）")
    i_qual = text.find("## 数据质量")
    check("三个分段都存在", min(i_env, i_cap, i_qual) >= 0)
    check("分段顺序：环境 → 能力验证 → 数据质量", 0 <= i_env < i_cap < i_qual)

    # 环境段逐项表行数 == chain=environment 数量
    env_part = text[i_env:i_cap]
    m = re.search(r"## 4\. 逐项结果\n\n\|.*?\n\|[-|]+\n(.*?)\n## ", env_part, re.S)
    env_rows = len(re.findall(r"^\| `[A-Z0-9]+` \|", m.group(1), re.M)) if m else -1
    chain_n = sum(1 for t in d["tests"] if t.get("chain") == "environment")
    check(f"环境段逐项行数 == chain=environment（{chain_n}）", env_rows == chain_n,
          f"报告 {env_rows} / tests {chain_n}")

    # 数据质量段：UNKNOWN 与证据缺口
    qual = text[i_qual:]
    unknown = [t for t in d["tests"] if t["execution_status"] == "UNKNOWN"]
    check("数据质量段含 UNKNOWN 数量", f"| 证据不足（UNKNOWN） | {len(unknown)} |" in qual, qual[:200])
    check("数据质量段列出证据缺口", all(t["test_id"] in qual for t in unknown), str(unknown))
    check("数据质量段声明不参与评分", "不参与评分" in qual)

    # 能力矩阵占位不计数
    cap = text[i_cap:i_qual]
    check("能力段描述不参与评分", "不计分" in cap or "独立" in cap)
    check("能力段含状态表头", "| 能力 | 层级 | 状态 |" in cap)

    # validate 必须包含 B1 的 V15–V20 且通过
    rj = os.path.join(tmp, "b.json")
    disc = os.path.join(tmp, "d.md")
    run(["score.py", "tests/fixtures/probe-real-pja110.txt", "--json", rj])
    run(["compare_multi.py", sj, rj, "--out", disc])
    v = run(["validate.py", "--report", report, "--score", sj, "--probe", fix,
             "--discriminate", disc])
    check("validate 通过（含 B1 校验）", v.returncode == 0, (v.stdout + v.stderr)[-300:])
    for code in ("V15", "V16", "V17", "V18", "V19", "V20"):
        check(f"validate 输出 {code}", f"{code} " in v.stdout, v.stdout[-200:])
finally:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] B1 报告三段式测试通过")
