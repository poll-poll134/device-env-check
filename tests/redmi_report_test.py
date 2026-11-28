#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Redmi 镜像报告回归（H09 命中样本）

背景：H09（传感器 vendor 全部相同）缺少 redblue_doc.META 条目时，Redmi K30 云机
（H09 命中，而 A53 不命中）上 report_doc.py 抛 KeyError，且 run.sh 吞掉了错误，
导致报告静默缺失、一致性校验被跳过、package 打不出完整交付包。

本测试用脱敏后的 Redmi 样本覆盖该路径：
- 评分：46 项采集 / 34 计分 / 20 命中 / 41.2（公开清理后 I07 变为 MISS）
- H09 与 CAM01 必须 HIT
- 报告生成成功且包含 H09 行
- validate 全过
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests/fixtures/probe-cloud-redmi.txt")
fails = 0


def run(args):
    return subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True)


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


tmp = tempfile.mkdtemp()
score_json = os.path.join(tmp, "s.json")
report_md = os.path.join(tmp, "r.md")
try:
    check("样本存在", os.path.isfile(FIX))
    r = run(["score.py", FIX, "--json", score_json])
    check("score.py 成功", r.returncode in (0, 1) and os.path.isfile(score_json),
          (r.stdout + r.stderr)[-200:])
    d = json.load(open(score_json, encoding="utf-8"))
    v = {row["id"]: row["verdict"] for row in d["rows"]}
    check("数字与归档 Redmi 一致（46/34/20/41.2；公开清理后 I07 变为 MISS）",
          (len(d["rows"]), d["total"], d["hit"], d["score"]) == (46, 34, 20, 41.2),
          f"实际 {len(d['rows'])}/{d['total']}/{d['hit']}/{d['score']}")
    check("H09 命中", v.get("H09") == "HIT", str(v.get("H09")))
    check("CAM01 命中（相机数据已并入）", v.get("CAM01") == "HIT", str(v.get("CAM01")))

    r = run(["report_doc.py", FIX, score_json, report_md])
    check("report_doc 成功（H09 不再 KeyError）", r.returncode == 0, (r.stdout + r.stderr)[-300:])
    text = open(report_md, encoding="utf-8").read() if os.path.isfile(report_md) else ""
    check("报告包含 H09 行", "`H09`" in text)

    r = run(["validate.py", "--report", report_md, "--score", score_json, "--probe", FIX])
    check("validate 通过", r.returncode == 0, (r.stdout + r.stderr)[-300:])
finally:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] Redmi 镜像报告回归通过")
