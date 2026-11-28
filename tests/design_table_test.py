#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1 设计 §14.7 来源声明表的自动校验

约束：
1. 表格必须覆盖全部 46 条判据，ID 集合与 score.CHECKS 一致
2. `judges_availability=true` 必须恰好是 K04–K08（可读性判据）
3. 每行的 requires 不能为空（除明确标注 — 的占位）
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import score  # noqa: E402

design = open(os.path.join(ROOT, "docs/b1-design.md"), encoding="utf-8").read()
if "### 14.7" not in design:
    print("[FAIL] 设计文档缺少 §14.7 来源声明表")
    sys.exit(1)
sec = design.split("### 14.7", 1)[1]

ids = re.findall(r"^\| `([A-Z0-9]+)` \|", sec, re.M)
known = [c[0] for c in score.CHECKS]
fails = 0

missing = sorted(set(known) - set(ids))
extra = sorted(set(ids) - set(known))
if missing or extra:
    print(f"[FAIL] 表格与 CHECKS 不一致：缺 {missing} 多 {extra}")
    fails += 1
else:
    print(f"  PASS  表格覆盖全部 {len(known)} 条判据")

ja = set(re.findall(r"^\| `([A-Z0-9]+)` \|[^\n]*\| true \|", sec, re.M))
if ja != {"K04", "K05", "K06", "K07", "K08"}:
    print(f"[FAIL] judges_availability=true 应恰好是 K04–K08，实际 {sorted(ja)}")
    fails += 1
else:
    print("  PASS  可读性判据（K04–K08）标记正确")

empty = [m for m in re.findall(r"^\| `([A-Z0-9]+)` \| — \|", sec, re.M)]
if empty:
    print(f"[FAIL] 以下判据 requires 为空：{empty}")
    fails += 1
else:
    print("  PASS  所有判据都有 requires")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] B1 §14.7 来源声明表校验通过")
