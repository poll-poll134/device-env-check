#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compare_multi.py —— 任意云机 vs 全部真机基线的判别力报告

用法:
    python3 compare_multi.py <cloud.json> <baseline.json> [more.json ...] [--out report.md]

判定:
    基线必须是真机采集（命中项应接近 0）；命中 >= 3 的文件会被拒绝，
    防止把另一台云机当基线，算出"误报 12 条"之类的无意义结论。
    真判据 = 云机命中 且 所有基线都不命中
    误报   = 云机命中 且 至少一个基线也命中
    无效   = 云机不命中（该样本上无判别力）
"""
import glob
import json
import os
import sys
import time

args = sys.argv[1:]
out_path = None
if "--out" in args:
    i = args.index("--out")
    out_path = args[i + 1]
    args = args[:i] + args[i + 2:]

if len(args) < 2:
    print(__doc__)
    sys.exit(2)

cloud_p, base_ps = args[0], args[1:]
try:
    from score import HARD
except Exception:
    HARD = set()

try:
    C = json.load(open(cloud_p, encoding="utf-8"))
except (OSError, ValueError) as e:
    print(f"无法读取输入 score JSON: {cloud_p}: {e}")
    sys.exit(3)
if not isinstance(C.get("rows"), list):
    print(f"输入 score JSON 缺少 rows 列表（{cloud_p}），请用当前 score.py 重新生成")
    sys.exit(3)
try:
    from score import RULESET_VERSION, ruleset_fingerprint
    CUR_FP, CUR_VER = ruleset_fingerprint(), RULESET_VERSION
except Exception:
    CUR_FP, CUR_VER = (C.get("ruleset") or {}).get("fingerprint"), (C.get("ruleset") or {}).get("version")

# 输入云机结果自身也必须由当前规则生成
_cfp = (C.get("ruleset") or {}).get("fingerprint")
if _cfp is None:
    print("输入 score JSON 未记录规则指纹，无法确认结果与当前规则一致；请重跑检测。")
    sys.exit(3)
if CUR_FP and _cfp != CUR_FP:
    print(f"输入结果由旧规则生成（{_cfp[:8]}），当前规则 {CUR_FP[:8]}；请重跑检测后再比较。")
    sys.exit(3)

bases, rejected = [], []
for p in base_ps:
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        rejected.append((p, None, f"无法读取: {e}"))
        continue
    rs = d.get("ruleset") or {}
    fp = rs.get("fingerprint")
    if fp is None:
        rejected.append((p, d, "基线未记录规则指纹（旧版本采集）"))
        continue
    if fp != CUR_FP:
        rejected.append((p, d, f"规则指纹不符（基线 {rs.get('version','?')}/{fp[:8]}，当前 {CUR_VER}/{CUR_FP[:8]}）"))
        continue
    if not isinstance(d.get("rows"), list):
        rejected.append((p, d, "缺少 rows 列表（请用当前 score.py 重新生成）"))
        continue
    _hits = sum(1 for x in d.get("rows", []) if x.get("verdict") == "HIT")
    if _hits >= 3:
        rejected.append((p, d, f"疑似非真机基线（命中 {_hits} 项），拒绝用于判别力计算"))
        continue
    bases.append((p, d, {x["id"]: x for x in d["rows"]}))

# 成功路径也必须报告被排除的基线，否则用户看不到"为什么基线数变少"
if rejected:
    print(f"已排除 {len(rejected)} 个基线（不参与判别力计算）：")
    for _p, _d, why in rejected:
        print(f"  - {os.path.basename(_p)}: {why}")

if not bases:
    print("没有与当前规则版本兼容的真机基线，无法计算判别力。")
    print("需要重新采集基线：./run.sh --serial <真机> --set-baseline")
    for p, _d, why in rejected:
        print(f"  - {p}: {why}")
    sys.exit(2)

def nm(j):
    b_, m_ = (j.get("brand") or ""), (j.get("model") or "")
    return m_ if m_.lower().startswith(b_.lower()) else f"{b_} {m_}"

cm = {x["id"]: x for x in C["rows"]}
# 判据集合以云机实际产出的行为准，不能只取第一台基线的交集
ids = [x["id"] for x in C["rows"]]

# 每台基线对每条判据的覆盖情况：必须存在且判定为 HIT/MISS 才算有效证据
def verdict_in(m, i):
    r = m.get(i)
    return r.get("verdict") if r else None


def missing_baselines(i):
    """返回缺少该判据有效判定的基线名"""
    out = []
    for _, d, m in bases:
        if verdict_in(m, i) not in ("HIT", "MISS"):
            out.append(nm(d))
    return out


tp, fp, blind, info_set, uncovered = [], [], [], set(), []
for i in ids:
    ch = cm[i]["verdict"] == "HIT"
    lack = missing_baselines(i)
    fired = [nm(d) for _, d, m in bases if verdict_in(m, i) == "HIT"]
    if cm[i]["verdict"] == "INFO":
        blind.append(i)
        info_set.add(i)
    elif not ch:
        blind.append(i)
    elif lack:
        # 有基线没采到这条：证据不足，不能当真判据
        uncovered.append((i, lack))
        blind.append(i)
    elif fired:
        fp.append((i, fired))
    else:
        tp.append(i)

tp_hard = [i for i in tp if i in HARD]

try:
    from redblue_doc import META
except Exception:
    META = {}


def pri(i):
    return META.get(i, ("", "", "", "", "P2"))[4]


def fixof(i):
    return META.get(i, ("", "", "", "", ""))[3]


L = []
a = L.append
a(f"# 判别力报告 · {nm(C)}")
a("")
a("| 项 | 值 |")
a("|---|---|")
a(f"| 目标 | `{nm(C)}`　Android {C.get('raw',{}).get('B_RELEASE','?')} |")
a(f"| 基线 | {len(bases)} 台真机：" + "、".join(f"`{nm(d)}`" for _, d, _ in bases) + " |")
a(f"| 生成 | {time.strftime('%Y-%m-%d %H:%M')} |")
a("")
a("## 基线状态")
a("")
a("| 基线 | 规则版本 | 指纹 | 状态 |")
a("|---|---|---|---|")
for p_, d_, m_ in bases:
    rs = d_.get("ruleset") or {}
    a(f"| `{nm(d_)}` | {rs.get('version','?')} | `{(rs.get('fingerprint') or '?')[:8]}` | 参与统计 |")
for p_, d_, why in rejected:
    rs = (d_ or {}).get("ruleset") or {}
    label = nm(d_) if d_ else p_
    a(f"| `{label}` | {rs.get('version','?')} | `{(rs.get('fingerprint') or '?')[:8]}` | 不参与：{why} |")
a("")
a(f"当前规则集：{CUR_VER} / `{(CUR_FP or '?')[:8]}`")
a("")
a("## 结论")
a("")
a(f"在 App 零权限视角下，仍有 **{len(tp)} 条**可检出特征，且在所有真机基线上均不触发。"
  f"误报：{'0 条。' if not fp else f'{len(fp)} 条。'}")
a("")
by_pri = {}
for i in tp:
    by_pri.setdefault(pri(i), []).append(i)
order = [x for x in ["P0", "P1", "P2", "P3"] if x in by_pri]
if order:
    a("按处理优先级：" + "、".join(f"**{p}** {len(by_pri[p])} 条" for p in order) + "。")
a("")
a("## 判据清单（按优先级）")
a("")
TITLE = {"P0": "P0 — 需优先处理", "P1": "P1 — 构建字段一致性",
         "P2": "P2 — 机型档案对齐", "P3": "P3 — 结构性限制"}
for p in order:
    a(f"### {TITLE.get(p, p)}")
    a("")
    a("| ID | 检测点 | 实测 | 修复建议 |")
    a("|---|---|---|---|")
    for i in by_pri[p]:
        d = (cm[i].get("detail") or "").replace("|", "\\|")[:52]
        f = fixof(i).replace("|", "\\|")[:40]
        a(f"| `{i}` | {cm[i]['name']} | `{d}` | {f} |")
    a("")
REASON = {
    "H02": "真机的显示名也是同一字符串，无法区分",
    "N01": "真机也可能落在 172.x 私网段",
    "S04": "真机因包可见性限制，可见包数本就很少",
    "I09": "新机型 first_api_level 同样为 34",
    "R01": "无 Widevine 的 AOSP 设备也会返回支持",
    "K08": "真机同样允许读取 thermal",
    "I08": "board 与 SOC 存在代号映射，无法可靠比较",
    "RG02": "中文用户常年使用英文界面，组合正常",
    "ATT02": "证明链签发者为十六进制编码，无法可靠解析",
}

a("## 其余项目：要不要在意")
a("")
a(f"除上面 {len(tp)} 条判据外，其余 {len(ids) - len(tp)} 项分类如下。")
a("")

NO_CARE = {
    "K08": "该路径能否读取取决于厂商策略，真实设备上也可能拒绝",
    "H02": "真实设备的显示名也是同一字符串",
    "I09": "新发布的机型该字段同样为 34",
    "N01": "真实设备也可能落在 172.x 私网段",
    "S04": "真实设备因包可见性限制，可见包数更少",
    "RG02": "中文用户常年使用英文界面，属常见组合",
}
CANNOT_TELL = {
    "I08": "board 与 SOC 使用代号映射，无对照表无法比较",
    "R01": "无 Widevine 的设备同样会返回“支持”，需实际播放才能确认",
    "ATT02": "证明链签发者为十六进制编码，需解码后才能判断",
}


def fired_on(i):
    return [nm(dd) for _, dd, m in bases if m.get(i, {}).get("verdict") == "HIT"]


fp_map = {i: fired_on(i) for i in ids if fired_on(i)}
unc_map = {i: missing_baselines(i) for i, _ in uncovered}
g_unc = [i for i, _ in uncovered]
g_fp = [i for i in ids if i not in tp and i not in unc_map and i in fp_map]
g_info = [i for i in ids if i not in tp and i not in unc_map and i not in fp_map and i in info_set]
g_none = [i for i in ids if i not in tp and i not in unc_map and i not in fp_map and i not in info_set]

# 分组必须完整覆盖除真判据外的所有项
assert len(tp) + len(g_unc) + len(g_fp) + len(g_info) + len(g_none) == len(ids), \
    "分类未覆盖全部判据: %d+%d+%d+%d+%d != %d" % (
        len(tp), len(g_unc), len(g_fp), len(g_info), len(g_none), len(ids))

no_care = [i for i in g_info if i in NO_CARE] + [i for i in g_fp if i in NO_CARE]
cannot = [i for i in g_info if i in CANNOT_TELL]
other = [i for i in g_info if i not in NO_CARE and i not in CANNOT_TELL]
no_care = sorted(set(no_care))
cannot = sorted(set(cannot))
rest = sorted(set(other + [i for i in g_fp if i not in NO_CARE]))

if g_unc:
    a(f"### 基线未覆盖（{len(g_unc)} 项）")
    a("")
    a("这些判据在云机上命中，但基线缺少有效判定（缺失或为 INFO），**不能认定为真判据**。")
    a("")
    a("| ID | 检测点 | 缺失基线 | 实测 |")
    a("|---|---|---|---|")
    for i in g_unc:
        d = (cm[i].get("detail") or "").replace("|", "\\|")[:40]
        a("| `%s` | %s | %s | `%s` |" % (i, cm[i]["name"], "、".join(unc_map[i]), d))
    a("")

if no_care:
    a(f"### 不用在意（{len(no_care)} 项）")
    a("")
    a("这些是真实设备上也会出现的正常现象，不构成风险。")
    a("")
    a("| ID | 检测点 | 本次结果 | 为什么不用管 |")
    a("|---|---|---|---|")
    for i in no_care:
        d = (cm[i].get("detail") or "").replace("|", "\\|")[:40]
        a("| `%s` | %s | `%s` | %s |" % (i, cm[i]["name"], d, NO_CARE[i]))
    a("")

if cannot:
    a(f"### 判断不了（{len(cannot)} 项）")
    a("")
    a("数据不足以定性，需要补充信息或人工确认。**这几项不要当结论用。**")
    a("")
    a("| ID | 检测点 | 本次结果 | 缺什么 |")
    a("|---|---|---|---|")
    for i in cannot:
        d = (cm[i].get("detail") or "").replace("|", "\\|")[:40]
        a("| `%s` | %s | `%s` | %s |" % (i, cm[i]["name"], d, CANNOT_TELL[i]))
    a("")

if rest:
    a(f"### 需要人工看一下（{len(rest)} 项）")
    a("")
    a("| ID | 检测点 | 本次结果 |")
    a("|---|---|---|")
    for i in rest:
        d = (cm[i].get("detail") or "").replace("|", "\\|")[:50]
        a("| `%s` | %s | `%s` |" % (i, cm[i]["name"], d))
    a("")

if g_none:
    a(f"### 本次没有出现（{len(g_none)} 项）")
    a("")
    a("这台设备上没触发，本次不构成风险信号；**不代表以后不会出现**，换镜像或换实例需重测。")
    a("")
    a("| ID | 检测点 | 本次结果 |")
    a("|---|---|---|")
    for i in g_none:
        d = (cm[i].get("detail") or "").replace("|", "\\|")[:50]
        a("| `%s` | %s | `%s` |" % (i, cm[i]["name"], d))
    a("")

a("> 判定规则：真判据 = 这台设备命中 **且** 所有真机基线都不命中。")
a("")

md = "\n".join(L) + "\n"
if out_path:
    open(out_path, "w", encoding="utf-8").write(md)
    print(f"written: {out_path}")
print(f"真判据 {len(tp)}（硬指标 {len(tp_hard)}）｜误报 {len(fp)}｜无效 {len(blind)}")
sys.exit(0 if not fp else 1)
