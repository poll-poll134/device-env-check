#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""matrix.py —— 横向对照：多台设备 / 多个实例的判据矩阵

用法:
    python3 matrix.py [--out file.md] out/*/score-zero.json

规则版本：矩阵只在**同一 ruleset.fingerprint** 内比较（#60）。
判据 ID 集合相同不代表语义相同；无指纹的历史运行不参与。
"""
import glob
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
        d["_file"] = f
        runs.append(d)
    except ValueError as e:
        skipped.append(str(e))
if skipped:
    print(f"跳过 {len(skipped)} 个无法解析/结构不符的输入（不参与对照）：")
    for why in skipped[:5]:
        print(f"  - {why}")

# 规则版本过滤：以最新一次运行所属指纹为准，其余版本不参与横向比较
for d in runs:
    d["_fp"] = ((d.get("ruleset") or {}).get("fingerprint") or "")
with_fp = [d for d in runs if d["_fp"]]
excluded_fp = len(runs) - len(with_fp)
if with_fp:
    newest = max(with_fp, key=lambda d: d.get("at") or "")
    cur_fp = newest["_fp"]
    cur_ver = (newest.get("ruleset") or {}).get("version") or "?"
    dropped_other_ver = [d for d in with_fp if d["_fp"] != cur_fp]
    runs = [d for d in with_fp if d["_fp"] == cur_fp]
else:
    cur_fp, cur_ver, dropped_other_ver = "", "?", []

# 每台设备（model + android_id）取最新一次
latest = {}
for d in runs:
    key = (d.get("model"), (d.get("raw") or {}).get("S_ANDROID_ID", ""), d.get("uid"))
    cur = latest.get(key)
    if cur is None or (d.get("at") or "") > (cur.get("at") or ""):
        latest[key] = d
devs = sorted(latest.values(), key=lambda x: (x.get("model") or ""))

if not devs:
    print("没有可用数据")
    sys.exit(2)

# 判据集合取并集
ids = []
seen = set()
for d in devs:
    for r in d["rows"]:
        if r["id"] not in seen:
            seen.add(r["id"])
            ids.append(r["id"])

name = {}
for d in devs:
    for r in d["rows"]:
        name.setdefault(r["id"], r["name"])

# 共同判据集合：保证分母一致才可横向比较
scored_sets = []
for d in devs:
    scored_sets.append({r["id"] for r in d["rows"] if r["verdict"] in ("HIT", "MISS")})
common = set.intersection(*scored_sets) if scored_sets else set()
common_n = len(common)

L = []
a = L.append
a("# 横向对照")
a("")
if cur_fp:
    a("- 规则版本：`%s`（指纹 `%s`）" % (cur_ver, cur_fp[:8]))
    skip = excluded_fp + len(dropped_other_ver)
    if skip:
        a("- 已排除 %d 次运行（%d 次无指纹 / %d 次其他规则版本），避免跨版本比较"
          % (skip, excluded_fp, len(dropped_other_ver)))
    a("")
a("为保证可比，下表按**共同判据集合**计算（各设备都参与的 %d 项）。" % common_n)
a("")
a("| 设备 | 采集 | 各自计分 | 共同判据命中 | 可比指数 |")
a("|---|---|---|---|---|")
for d in devs:
    own = sum(1 for r in d["rows"] if r["verdict"] in ("HIT", "MISS"))
    hc = sum(1 for r in d["rows"] if r["id"] in common and r["verdict"] == "HIT")
    sc = 0 if common_n == 0 else ((common_n - hc) * 100) // common_n
    a("| `%s` | %d | %d | %d / %d | %d |" % (
        d.get("model"), d.get("rows_total") or d.get("total"), own, hc, common_n, sc))
a("")
missing = [(d.get("model"), len(scored_sets[i] - common)) for i, d in enumerate(devs)]
if any(m[1] for m in missing):
    a("> 各设备判据集不一致：" + "、".join(f"{m} 缺 {n} 项" for m, n in missing if n)
      + "。缺项不计入可比指数。")
    a("")
a("## 判据矩阵")
a("")
head = "| ID | 检测项 | " + " | ".join(d.get("model") or "?" for d in devs) + " |"
a(head)
a("|" + "---|" * (2 + len(devs)))
for i in ids:
    cells = []
    for d in devs:
        v = next((r["verdict"] for r in d["rows"] if r["id"] == i), None)
        cells.append({"HIT": "●", "MISS": "·", "INFO": "—"}.get(v, " "))
    a("| `%s` | %s | %s |" % (i, name.get(i, "")[:34], " | ".join(cells)))
a("")
a("图例：● 命中　· 未命中　— 不参与判定")
a("")
a("## 只在部分设备命中的判据")
a("")
diff = []
for i in ids:
    hs = []
    for d in devs:
        v = next((r["verdict"] for r in d["rows"] if r["id"] == i), None)
        if v == "HIT":
            hs.append(d.get("model"))
    if 0 < len(hs) < len(devs):
        diff.append((i, hs))
if diff:
    a("| ID | 检测项 | 命中于 |")
    a("|---|---|---|")
    for i, hs in diff:
        a("| `%s` | %s | %s |" % (i, name.get(i, "")[:30], "、".join(hs)))
else:
    a("无：所有判据在各设备上表现一致。")
a("")

md = "\n".join(L) + "\n"
if out:
    open(out, "w", encoding="utf-8").write(md)
    print("written:", out)
print(f"设备 {len(devs)} 台，判据 {len(ids)} 条")
