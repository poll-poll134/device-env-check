#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""trend.py —— 纵向跟踪：同一台设备随时间的判据变化

用法:
    python3 trend.py [--out file.md] out/*/score-zero.json

只比较「判据集完全一致」的运行，避免检查项增减导致的假变化。
"""
import glob
import hashlib
import json
import sys

args = [a for a in sys.argv[1:] if not a.startswith("--")]
out = None
if "--out" in sys.argv:
    out = sys.argv[sys.argv.index("--out") + 1]
    args = [a for a in args if a != out]
files = []
for a in args:
    files.extend(glob.glob(a) if any(c in a for c in "*?[") else [a])

runs = []
for f in files:
    try:
        d = json.load(open(f, encoding="utf-8"))
        scored = tuple(sorted(r["id"] for r in d["rows"] if r["verdict"] in ("HIT", "MISS")))
        d["_sig"] = hashlib.md5(("|".join(scored)).encode()).hexdigest()[:8]
        d["_scored"] = len(scored)
        runs.append(d)
    except Exception:
        pass

groups = {}
for d in runs:
    key = ((d.get("model") or "?"), (d.get("raw") or {}).get("S_ANDROID_ID", ""))
    groups.setdefault(key, []).append(d)

L = []
a = L.append
a("# 纵向跟踪")
a("")

shown = 0
for (model, aid), ds in sorted(groups.items()):
    ds.sort(key=lambda x: x.get("at") or "")
    if len(ds) < 2:
        continue
    # 取最新判据集，只保留同集运行
    sig = ds[-1]["_sig"]
    same = [d for d in ds if d["_sig"] == sig]
    if len(same) < 2:
        continue
    shown += 1
    a(f"## {model}")
    a("")
    a(f"- 设备标识：`{aid or '未采集'}`")
    a(f"- 判据集：{ds[-1]['_scored']} 项（版本 `{sig}`）")
    a(f"- 同集运行：{len(same)} 次（其余 {len(ds) - len(same)} 次判据集不同，不参与对比）")
    a("")
    a("| 时间 | 命中 | 相对指数 | 较上次变化 |")
    a("|---|---|---|---|")
    prev = None
    for d in same:
        delta = "—"
        if prev is not None:
            ph = {r["id"] for r in prev["rows"] if r["verdict"] == "HIT"}
            ch = {r["id"] for r in d["rows"] if r["verdict"] == "HIT"}
            add = ch - ph
            rem = ph - ch
            if not add and not rem:
                delta = "无变化"
            else:
                parts = []
                if add:
                    parts.append("新增 " + "、".join(sorted(add)))
                if rem:
                    parts.append("消除 " + "、".join(sorted(rem)))
                delta = "；".join(parts)
        a(f"| {(d.get('at') or '')[5:16]} | {d.get('hit')} | {d.get('score')} | {delta} |")
        prev = d
    a("")

    # 判据稳定性：同一判据集多次运行下的命中率
    if len(same) >= 3:
        cnt = {}
        for d in same:
            for r in d["rows"]:
                if r["verdict"] not in ("HIT", "MISS"):
                    continue
                cnt.setdefault(r["id"], [0, r["name"]])
                if r["verdict"] == "HIT":
                    cnt[r["id"]][0] += 1
        flaky = [(i, v[0], v[1]) for i, v in cnt.items() if 0 < v[0] < len(same)]
        a(f"**判据稳定性**（{len(same)} 次运行）")
        a("")
        if flaky:
            a("| ID | 检测项 | 命中次数 | 稳定率 |")
            a("|---|---|---|---|")
            for i, c, nm in sorted(flaky, key=lambda x: -x[1]):
                a(f"| `{i}` | {nm[:30]} | {c}/{len(same)} | {c * 100 // len(same)}% |")
            a("")
            a("> 上表为**不稳定判据**：同一设备同一版本下结果不一致，其结论需复测确认。")
        else:
            a("所有判据在多次运行中结果一致（无抖动）。")
        a("")

if shown == 0:
    a("没有可对比的纵向数据（需要同一设备、同一判据集下至少 2 次运行）。")
    a("")

md = "\n".join(L) + "\n"
if out:
    open(out, "w", encoding="utf-8").write(md)
    print("written:", out)
print(f"设备组 {shown} 个")
