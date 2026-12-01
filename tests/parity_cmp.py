#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""比较单个样本的 Python 与 Kotlin 判定结果"""
import json
import sys

sys.path.insert(0, ".")
from score import evaluate, parse, identity_consistency, device_profile, capabilities  # noqa: E402

kv = parse(sys.argv[1])
rows = evaluate(kv)
py = {cid: v for cid, _c, _n, v, _d in rows}
# 计分口径与产品一致（规则集 1.3.0）：固定分母 = scored_ids()
import score as _score
ids = set(_score.scored_ids())
scored = [r for r in rows if r[0] in ids]
hit = sum(1 for r in scored if r[3] == "HIT")
score = round((len(scored) - hit) / len(scored) * 100, 1) if scored else 0.0

kt = json.load(open(sys.argv[2], encoding="utf-8"))
ktv = kt["verdicts"]

bad = []
only_py = sorted(set(py) - set(ktv))
only_kt = sorted(set(ktv) - set(py))
if only_py:
    bad.append(f"仅 Python 有 {only_py}")
if only_kt:
    bad.append(f"仅 Kotlin 有 {only_kt}")
diff = sorted(k for k in set(py) & set(ktv) if py[k] != ktv[k])
if diff:
    bad.append("判定不一致 " + ", ".join(f"{k}(py={py[k]},kt={ktv[k]})" for k in diff))
if kt["scored"] != len(scored):
    bad.append(f"计分分母 py={len(scored)} kt={kt['scored']}")
if kt["hit"] != hit:
    bad.append(f"命中数 py={hit} kt={kt['hit']}")
if abs(kt["score"] - score) > 0.05:
    bad.append(f"指数 py={score} kt={kt['score']}")

# #88 能力分层（App 侧 CapabilityResult ↔ Python capabilities）
if "capabilities" in kt:
    py_caps = {f"{c['capability']}/{c['layer']}": f"{c['status']}|{c['reason']}"
               for c in capabilities(kv)}
    kt_caps = kt["capabilities"]
    d = sorted(k for k in set(py_caps) | set(kt_caps) if py_caps.get(k) != kt_caps.get(k))
    if d:
        bad.append("能力分层不一致 " + ", ".join(
            f"{k}(py={py_caps.get(k)},kt={kt_caps.get(k)})" for k in d))

# B2 身份一致性（Kotlin 侧新增字段后强制对拍；旧版本 JSON 没有则跳过）
if "identity" in kt:
    ic = identity_consistency(kv)
    py_id = {f["fact"]: f["conclusion"] for f in ic["facts"]}
    kt_id = kt["identity"]
    d = sorted(k for k in py_id if py_id[k] != kt_id.get(k))
    if d:
        bad.append("身份一致性不一致 " + ", ".join(f"{k}(py={py_id[k]},kt={kt_id.get(k)})" for k in d))
    if set(py_id) != set(kt_id):
        bad.append("身份事实集合不一致")
    prof = device_profile(kv)
    py_prof = {f"{sec}.{n}": v["status"] for sec, fields in prof.items() for n, v in fields.items()}
    kt_prof = kt.get("profile", {})
    d = sorted(k for k in py_prof if py_prof[k] != kt_prof.get(k))
    if d:
        bad.append("画像状态不一致 " + ", ".join(f"{k}(py={py_prof[k]},kt={kt_prof.get(k)})" for k in d))

if bad:
    print("       " + "；".join(bad))
    sys.exit(1)
print(f"       {len(py)} 项 · 计分 {len(scored)} · 命中 {hit} · 指数 {score}")
