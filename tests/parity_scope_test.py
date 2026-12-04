#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双实现 parity 覆盖范围门禁

断言 parity.sh 同时覆盖：
1. tests/fixtures 夹具
2. docs/evidence/data 归档证据样本（历史版本样本也要双实现一致）
"""
import glob
import os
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


sh = open(os.path.join(ROOT, "tests/parity.sh"), encoding="utf-8").read()
check("覆盖 fixtures", "tests/fixtures/probe-*.txt" in sh)
check("覆盖证据样本", "docs/evidence/data/*-probe.txt" in sh)
n = len(glob.glob(os.path.join(ROOT, "docs/evidence/data/*-probe.txt")))
check(f"证据样本数量 ≥ 60（当前 {n}）", n >= 60, str(n))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] parity 覆盖范围门禁通过")
