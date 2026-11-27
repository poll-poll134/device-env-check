#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""比对 Python 与 Kotlin 的脱敏结果是否逐字段一致"""
import sys

sys.path.insert(0, ".")
from mask import mask_kv  # noqa: E402
from score import parse  # noqa: E402

kv = parse(sys.argv[1])
py = mask_kv(kv)
kt = {}
for line in open(sys.argv[2], encoding="utf-8"):
    if "=" in line:
        k, v = line.rstrip("\n").split("=", 1)
        kt[k] = v

only_py = [k for k in py if k not in kt]
bad = [k for k in py if k in kt and py[k] != kt[k]]
if only_py or bad:
    if only_py:
        print("  [FAIL] Kotlin 缺少字段:", ", ".join(only_py[:5]))
    for k in bad[:5]:
        print(f"  [FAIL] 不一致 {k}: py={py[k]} kt={kt[k]}")
    sys.exit(1)
print(f"  [PASS] 两端脱敏一致（{len(py)} 字段）")
