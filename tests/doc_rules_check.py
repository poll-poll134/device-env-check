#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设计文档关键规则一致性校验：禁止已废弃的状态映射表述回潮"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (文件 glob, 禁止的正则, 说明)
FORBIDDEN = [
    (["docs/phase1-design.md", "docs/product-vision.md"],
     r"INFO\s*(?:↔|->|→)\s*[^。\n]*NOT_APPLICABLE",
     "INFO 不得映射为 NOT_APPLICABLE（弱信号不等于设备不具备能力）"),
    (["docs/phase1-design.md"],
     r"因真机同样出现[^。\n]*NOT_APPLICABLE",
     "旧表述：真机同样出现应映射为 UNKNOWN/non_discriminative"),
]

fails = 0
for patterns, rx, why in FORBIDDEN:
    for pat in patterns:
        for p in glob.glob(os.path.join(ROOT, pat)):
            text = open(p, encoding="utf-8").read()
            for m in re.finditer(rx, text):
                line = text[:m.start()].count("\n") + 1
                print(f"  [FAIL] {os.path.relpath(p, ROOT)}:{line} {why}")
                fails += 1

if fails:
    print(f"[FAIL] {fails} 处过时表述")
    sys.exit(1)
print("[PASS] 设计文档状态映射表述一致")
