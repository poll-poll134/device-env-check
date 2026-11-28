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


# ---- phase1-design §6 归类表必须覆盖全部判据（且无多余/重复）----
import re as _re
_p1 = open(os.path.join(ROOT, "docs/phase1-design.md"), encoding="utf-8").read()
_start = _p1.find("## 6. 现有 46 项 → Phase 1 归类")
if _start < 0:
    print("[FAIL] phase 1 设计缺少 §6 归类表")
    sys.exit(1)
_seg = _p1[_start:]
_nxt = _seg.find("\n## ", 5)
if _nxt != -1:
    _seg = _seg[:_nxt]
_rows = _re.findall(r"^\| `([A-Z0-9_]+)` \|", _seg, _re.M)
_check_ids = {c[0] for c in _score.CHECKS}
_missing = sorted(_check_ids - set(_rows))
_extra = sorted(set(_rows) - _check_ids)
if _missing or _extra or len(_rows) != len(_check_ids):
    print(f"[FAIL] phase 1 归类表与判据集不一致：缺 {_missing} 多 {_extra} 行数 {len(_rows)}")
    sys.exit(1)
print(f"[PASS] phase 1 归类表覆盖全部 {len(_rows)} 条判据")


# ---- parity 样本数声明必须等于 tests/fixtures/probe-*.txt 实际数量 ----
import glob as _glob
_fixture_n = len(_glob.glob(os.path.join(ROOT, "tests/fixtures/probe-*.txt")))
_bad_samples = []
for _doc in ("docs/phase1-design.md", "docs/b0-acceptance.md"):
    _text = open(os.path.join(ROOT, _doc), encoding="utf-8").read()
    for _m in _re.finditer(r"(\d+) 个样本", _text):
        if int(_m.group(1)) != _fixture_n:
            _bad_samples.append((_doc, _m.group(1)))
if _bad_samples:
    print(f"[FAIL] parity 样本数声明与实际 fixtures 数（{_fixture_n}）不符：{_bad_samples}")
    sys.exit(1)
print(f"[PASS] parity 样本数声明与 fixtures 数量一致（{_fixture_n} 个）")


# ---- README 设备指纹数声明必须等于探针实际采集的 FP_ 键数 ----
_mai = open(os.path.join(ROOT, "apk/src/com/dsh/probe/MainActivity.java"), encoding="utf-8").read()
_fp_n = len(set(_re.findall(r'"FP_[A-Z_]+"', _mai)))
_readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
_m = _re.search(r"另有 (\d+) 项\*\*设备指纹\*\*", _readme)
if not _m:
    print("[FAIL] README 未找到设备指纹数量声明")
    sys.exit(1)
if int(_m.group(1)) != _fp_n:
    print(f"[FAIL] README 声明 {_m.group(1)} 项设备指纹，探针实际采集 {_fp_n} 项")
    sys.exit(1)
print(f"[PASS] README 设备指纹数与探针采集一致（{_fp_n} 项）")
