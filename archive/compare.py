#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compare.py —— 云机 vs 真机 的逐项判别力对照
用法: python3 compare.py <cloud.json> <real.json> [out.md]
"""
import json
import sys

c = json.load(open(sys.argv[1], encoding="utf-8"))
r = json.load(open(sys.argv[2], encoding="utf-8"))
out = sys.argv[3] if len(sys.argv) > 3 else None

cm = {x["id"]: x for x in c["rows"]}
rm = {x["id"]: x for x in r["rows"]}
ids = [x["id"] for x in c["rows"] if x["id"] in rm]

true_pos, false_pos, useless = [], [], []
for i in ids:
    ch = cm[i]["verdict"] == "HIT"
    rh = rm[i]["verdict"] == "HIT"
    if ch and not rh:
        true_pos.append(i)
    elif ch and rh:
        false_pos.append(i)
    elif not ch and rh:
        false_pos.append(i)
    else:
        useless.append(i)

L = []
a = L.append
a("# 判别力对照：云机 vs 真机")
a("")
a(f"- 云机：`{c['brand']} {c['model']}`（Android {c.get('raw',{}).get('B_RELEASE','?')}）")
a(f"- 真机：`{r['brand']} {r['model']}`（Android {r.get('raw',{}).get('B_RELEASE','?')}）")
a("")
a("## 结论")
a("")
a(f"- **真判据（云机中 / 真机不中）：{len(true_pos)} 项**")
a(f"- **误报（真机也中）：{len(false_pos)} 项**")
a(f"- **两边都不中：{len(useless)} 项**（对该样本无效，不代表永远无效）")
a("")
a(f"云机相对指数 **{c['score']}**，真机 **{r['score']}**。")
a("")
a("## 逐项对照")
a("")
a("| ID | 检测点 | 云机 | 真机 | 判别力 | 云机实测 |")
a("|---|---|---|---|---|---|")
for i in ids:
    ch = "HIT" if cm[i]["verdict"] == "HIT" else "—"
    rh = "HIT" if rm[i]["verdict"] == "HIT" else "—"
    if i in true_pos:
        v = "**真判据**"
    elif i in false_pos:
        v = "误报"
    else:
        v = "无效"
    d = (cm[i].get("detail") or "").replace("|", "\\|")[:60]
    a(f"| `{i}` | {cm[i]['name']} | {ch} | {rh} | {v} | `{d}` |")
a("")
a("## 关键数值对比")
a("")
a("| 指标 | 云机 | 真机 |")
a("|---|---|---|")
ck, rk = c.get("raw", {}), r.get("raw", {})
for k, label in [
    ("F_MOUNTS_LXC_COUNT", "lxcfs 挂载数"),
    ("N_UNAME", "原生 uname()"),
    ("G_VSIM_PROP_COUNT", "vsim 属性数"),
    ("F_CGROUP_SYSTEMD", "cgroup systemd"),
    ("N_CPU_PARTS", "CPU 拓扑"),
    ("M_SENSOR_NOISE", "传感器 3 秒采样"),
    ("F_PROC_VERSION", "/proc/version"),
    ("D_NAME", "显示设备名"),
    ("SEN_COUNT", "传感器数量"),
    ("P_PKG_COUNT", "可见包数"),
]:
    a(f"| {label} | `{str(ck.get(k,''))[:52]}` | `{str(rk.get(k,''))[:52]}` |")
a("")

md = "\n".join(L) + "\n"
if out:
    open(out, "w", encoding="utf-8").write(md)
print(md)
