#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评分稳定性证据门禁（P1）

用归档的多轮探针（docs/stability/data/）验证固定分母上线后的稳定性：
1. 所有轮次计分分母相同（规则集固定分母）
2. 同一设备同一权限模式的多轮「命中数 + 指数」完全一致
3. 相机授权对照：分母不变、命中数增加（说明分数变化可解释）

任何一条不满足即失败——防止以后把"分数波动"重新引入而无人发现。
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs/stability/data")
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def score_of(path):
    with tempfile.TemporaryDirectory() as d:
        js = os.path.join(d, "s.json")
        subprocess.run([sys.executable, "score.py", path, "--json", js],
                       cwd=ROOT, capture_output=True, text=True)
        return json.load(open(js, encoding="utf-8"))


files = sorted(glob.glob(os.path.join(DATA, "2026-12-01-*-probe.txt")))
check("存在稳定性归档探针", len(files) >= 10, str(len(files)))

groups = {}
for f in files:
    m = re.search(r"2026-12-01-(.+)-r\d+-probe\.txt$", os.path.basename(f))
    if not m:
        continue
    mode = m.group(1)          # 3878 / 3718 / 3878-granted
    groups.setdefault(mode, []).append(f)

check("分组覆盖两台设备 + 授权对照", {"3878", "3718", "3878-granted"} <= set(groups),
      str(sorted(groups)))

denoms = set()
for mode, fs in sorted(groups.items()):
    results = []
    for f in sorted(fs):
        d = score_of(f)
        denoms.add(d["total"])
        results.append((d["total"], d["hit"], d["score"],
                        tuple(g["id"] for g in d.get("evidence_gaps") or [])))
    check(f"{mode}: 多轮结果完全一致（{len(results)} 轮）",
          len(set(results)) == 1,
          f"{len(set(results))} 种不同结果：{sorted(set(results))[:3]}")

check("所有轮次分母相同（规则集固定分母）", len(denoms) == 1, str(sorted(denoms)))
check("分母等于固定计分集大小（31）", denoms == {31}, str(sorted(denoms)))

# 授权对照：分母不变、命中增加
if "3878" in groups and "3878-granted" in groups:
    base = score_of(sorted(groups["3878"])[0])
    granted = score_of(sorted(groups["3878-granted"])[0])
    check("相机授权不改变分母", base["total"] == granted["total"],
          f"{base['total']} vs {granted['total']}")
    check("相机授权改变命中数（14→15）", granted["hit"] > base["hit"],
          f"{base['hit']} vs {granted['hit']}")
    check("相机授权消除证据缺口",
          [g["id"] for g in granted.get("evidence_gaps") or []] == [],
          str([g["id"] for g in granted.get("evidence_gaps") or []]))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 评分稳定性证据门禁通过")
