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

# ---- #42：运行时会产出 INFO 的判据必须有原因码 ----
import json as _json
sys.path.insert(0, ROOT)
import score as _score

_mapping = _json.load(open(os.path.join(ROOT, "docs/check-mapping.json"), encoding="utf-8"))
_by_id = {c["id"]: c for c in _mapping["checks"]}
_missing = [cid for cid in sorted(getattr(_score, "INFO", set()))
            if cid in _by_id and not _by_id[cid].get("info_reason")]
if _missing:
    print(f"[FAIL] 运行时会产出 INFO 但缺少 info_reason: {_missing}")
    sys.exit(1)
print("[PASS] 运行时 INFO 判据均有原因码")

# 被取代/延期的判据必须使用对应原因码，且目标仍保留
_expect = {"I08": "superseded", "R01": "deferred"}
for cid, reason in _expect.items():
    c = _by_id.get(cid) or {}
    if c.get("info_reason") != reason:
        print(f"[FAIL] {cid} 原因码应为 {reason}，实际 {c.get('info_reason')}")
        sys.exit(1)
    if not c.get("target"):
        print(f"[FAIL] {cid} 缺少处置目标")
        sys.exit(1)
print("[PASS] superseded / deferred 原因码与目标齐备")
