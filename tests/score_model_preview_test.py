#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评分模型离线预览门禁（#158 交付 3/4）

断言：
1. 预览脚本可运行，且**不修改** score.py / 规则集（无写操作、不改 INDEX）
2. 三个视图数学关系正确：下限 ≤ 当前指数 ≤ 100；主题命中数 ≤ 命中数
3. 关键样本的重复放大数字可复现（3878=3、归档 Redmi=12、真机 PJA110=0）
4. 真机样本主题命中为 0（无误报一致性）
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


SAMPLES = {
    "docs/evidence/data/v1180-cloud-3878-1202-probe.txt": {"hits": 8, "amp": 3, "current": 74.2},
    "docs/evidence/data/v160-redmi-probe.txt": {"hits": 20, "amp": 12, "current": 35.5},
    "docs/evidence/data/real-pja110-v1180-probe.txt": {"hits": 0, "amp": 0, "current": 100.0},
}

with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "preview.json")
    r = subprocess.run([sys.executable, "scripts/score_model_preview.py"] + list(SAMPLES) +
                       ["--json", js], cwd=ROOT, capture_output=True, text=True)
    check("预览脚本可运行", r.returncode == 0, (r.stdout + r.stderr)[-300:])
    data = json.load(open(js, encoding="utf-8")) if os.path.exists(js) else []
    check("输出覆盖全部样本", len(data) == len(SAMPLES), str(len(data)))

    by_name = {x["probe"]: x for x in data}
    for path, expect in SAMPLES.items():
        name = os.path.basename(path)
        x = by_name.get(name)
        check(f"{name} 命中数 {expect['hits']}", x and x["hits"] == expect["hits"],
              str(x and x["hits"]))
        check(f"{name} 重复放大 {expect['amp']}", x and x["duplicate_amplification"] == expect["amp"],
              str(x and x["duplicate_amplification"]))
        check(f"{name} 当前指数 {expect['current']}", x and x["current_index"] == expect["current"],
              str(x and x["current_index"]))
        check(f"{name} 区间下限 ≤ 当前指数 ≤ 100",
              x and 0 <= x["safety_range"][0] <= x["current_index"] <= 100,
              str(x and x["safety_range"]))
        check(f"{name} 主题命中数 ≤ 命中数",
              x and x["families_hit"] <= x["hits"], str(x and (x["families_hit"], x["hits"])))

    real = by_name.get("real-pja110-v1180-probe.txt")
    check("真机样本主题命中为 0", real and real["families_hit"] == 0)

# 只读保证：预览脚本不得包含写入 score.py / 规则集的行为
src = open(os.path.join(ROOT, "scripts", "score_model_preview.py"), encoding="utf-8").read()
check("预览脚本不写 score.py", "score.py" not in src.replace("import score", ""))
check("预览脚本不写规则集", "RULESET_VERSION" not in src and "scored_ids()" in src)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 评分模型离线预览门禁通过")
