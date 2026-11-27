#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""比较单个样本的 Python 与 Kotlin 判定结果"""
import json
import sys

sys.path.insert(0, ".")
from score import evaluate, parse  # noqa: E402

kv = parse(sys.argv[1])
rows = evaluate(kv)
py = {cid: v for cid, _c, _n, v, _d in rows}
scored = [r for r in rows if r[3] in ("HIT", "MISS")]
hit = sum(1 for r in scored if r[3] == "HIT")
score = int((len(scored) - hit) / len(scored) * 100) if scored else 0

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
if kt["score"] != score:
    bad.append(f"指数 py={score} kt={kt['score']}")

if bad:
    print("       " + "；".join(bad))
    sys.exit(1)
print(f"       {len(py)} 项 · 计分 {len(scored)} · 命中 {hit} · 指数 {score}")
