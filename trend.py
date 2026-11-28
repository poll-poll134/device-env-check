#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""trend.py —— 纵向跟踪：同一台设备随时间的判据变化

用法:
    python3 trend.py [--out file.md] out/*/score-zero.json

只比较「同一设备 + 同一规则版本 + 判据集完全一致」的运行。
规则版本用 ruleset.fingerprint 判定：判据 ID 集合相同不等于语义相同（#60），
无指纹的历史运行不参与比较。
"""
import glob
import hashlib
import sys

from score import load_result

args = [a for a in sys.argv[1:] if not a.startswith("--")]
out = None
if "--out" in sys.argv:
    out = sys.argv[sys.argv.index("--out") + 1]
    args = [a for a in args if a != out]
files = []
for a in args:
    files.extend(glob.glob(a) if any(c in a for c in "*?[") else [a])

runs = []
skipped = []
for f in files:
    try:
        d = load_result(f)
        scored = tuple(sorted(r["id"] for r in d["rows"] if r["verdict"] in ("HIT", "MISS")))
        d["_sig"] = hashlib.md5(("|".join(scored)).encode()).hexdigest()[:8]
        d["_scored"] = len(scored)
        d["_fp"] = ((d.get("ruleset") or {}).get("fingerprint") or "")
        d["_ver"] = ((d.get("ruleset") or {}).get("version") or "?")
        runs.append(d)
    except ValueError as e:
        skipped.append(str(e))
if skipped:
    print(f"跳过 {len(skipped)} 个无法解析/结构不符的输入（不参与跟踪）：")
    for why in skipped[:5]:
        print(f"  - {why}")

groups = {}
excluded_no_fp = 0
for d in runs:
    if not d.get("_fp"):
        excluded_no_fp += 1
        continue
    key = ((d.get("model") or "?"), (d.get("raw") or {}).get("S_ANDROID_ID", ""), d["_fp"])
    groups.setdefault(key, []).append(d)

L = []
a = L.append
a("# 纵向跟踪")
a("")

shown = 0
for (model, aid, fp), ds in sorted(groups.items()):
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
    a(f"- 规则版本：`{ds[-1]['_ver']}`（指纹 `{fp[:8]}`）")
    a(f"- 判据集：{ds[-1]['_scored']} 项（签名 `{sig}`）")
    a(f"- 同版本同集运行：{len(same)} 次（其余 {len(ds) - len(same)} 次判据集不同，不参与对比）")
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
    a("没有可对比的纵向数据（需要同一设备、同一规则版本、同一判据集下至少 2 次运行）。")
    a("")

md = "\n".join(L) + "\n"
if out:
    open(out, "w", encoding="utf-8").write(md)
    print("written:", out)
print(f"设备组 {shown} 个")

if excluded_no_fp:
    print(f"note: 已排除 {excluded_no_fp} 次无规则指纹的历史运行（无法确认版本一致）")
