#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N02（蓝牙名是耳机型号）的规则级回归测试（#49）

真实云机上遇到 `JBL JBL Free` 曾漏检；这里固定正例与反例，
防止以后缩减模式或误扩成过宽匹配（如 `Free`/`Hands`）。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import score  # noqa: E402

N02 = next(c for c in score.CHECKS if c[0] == "N02")
fn = N02[3]

POSITIVE = [
    "JBL JBL Free",          # 实测云机（原漏检）
    "Sony WF-SP800N",        # 实测云机
    "AirPods Pro",
    "WH-1000XM4",
    "HUAWEI FreeBuds 5",
    "EDIFIER W820NB",
    "SoundCore Liberty 4",
]
NEGATIVE = [
    "SM-A5360",              # 真机默认蓝牙名
    "OnePlus 12",
    "HandsFree",             # 含 Free 但不是耳机品牌
    "Freebox Server",        # 含 Free 的家庭网关
    "ERR:SecurityException:Settings key: <bluetooth_name> ...",
    "",
]

fails = 0
for v in POSITIVE:
    ok = bool(fn({"S_BT_NAME": v}))
    print(("  PASS  " if ok else "  FAIL  ") + f"正例 {v!r} → HIT")
    fails += 0 if ok else 1
for v in NEGATIVE:
    ok = not fn({"S_BT_NAME": v})
    print(("  PASS  " if ok else "  FAIL  ") + f"反例 {v!r} → MISS")
    fails += 0 if ok else 1

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] N02 规则回归通过")
