#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""客户现场多轮归因运行器（#156 P0）

输入：客户按计划导出的 6 份交付包（A 组 = v1.7.5 × 3 轮，B 组 = v1.18.0 × 3 轮）。
每个包可以是 .zip（App 导出）或目录（含 02-raw-data.txt）。

输出：
  1. 每轮四格矩阵（A_i / B_i × 旧/新实现）
  2. 三轮聚合：逐判据在各格中的 verdict 集合 → 稳定分类
     - scope_stable：旧计分/新不计分，且各轮一致
     - impl_stable：同输入换实现稳定变化
     - input_stable：同实现换输入稳定变化
     - jitter：同一格三轮内 verdict 不一致
     - unknown / none
  3. 每份包的 PROBE_VERSION 与 03-summary 记录（用于核对客户是否按版本/轮次采集）

用法：
    python3 scripts/attribution_run.py --a A1.zip A2.zip A3.zip \
        --b B1.zip B2.zip B3.zip --md report.md --json report.json \
        --old v1.7.5 --new v1.18.0

只读：不修改工作区；旧实现用 git worktree 冻结重放。
"""
import argparse
import json
import os
import re
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import frozen_replay as fr  # noqa: E402
import env_identity_diff as eid  # noqa: E402


def bundle_probe(bundle, workdir):
    """从 zip 或目录取 02-raw-data.txt，返回 (probe_path, version, summary)。"""
    version, summary = None, {}
    if os.path.isdir(bundle):
        raw = os.path.join(bundle, "02-raw-data.txt")
        sm = os.path.join(bundle, "03-summary.txt")
    else:
        with zipfile.ZipFile(bundle) as z:
            names = z.namelist()
            raw_name = next((n for n in names if n.endswith("02-raw-data.txt")), None)
            if not raw_name:
                raise SystemExit(f"[FAIL] {bundle} 缺少 02-raw-data.txt")
            # 唯一输出名：不同目录的同名 zip 不能互相覆盖（Codex P1）
            import tempfile as _tf
            fd, raw = _tf.mkstemp(prefix="bundle-", suffix=".txt", dir=workdir)
            os.close(fd)
            open(raw, "wb").write(z.read(raw_name))
            sm_name = next((n for n in names if n.endswith("03-summary.txt")), None)
            if sm_name:
                sm_text = z.read(sm_name).decode("utf-8", "replace")
                summary = dict(re.findall(r"^(\w+)=(.*)$", sm_text, re.M))
            sm = None
    if os.path.exists(raw):
        for line in open(raw, encoding="utf-8", errors="replace"):
            if line.startswith("PROBE_VERSION="):
                version = line.strip().split("=", 1)[1]
                break
    if sm and os.path.exists(sm):
        summary = dict(re.findall(r"^(\w+)=(.*)$", open(sm, encoding="utf-8").read(), re.M))
    return raw, version, summary


def build_identity(pa, pb):
    """逐轮对比环境身份（A_i vs B_i、同组相邻轮次），并校验字段覆盖。

    Codex P2：不能只看前两轮；输入字段不足时不能报"一致"。
    """
    def coverage(kv):
        return sum(1 for k in eid.IDENTITY_KEYS if k in kv)

    prov_a = [eid.load(p) for p, _, _ in pa]
    prov_b = [eid.load(p) for p, _, _ in pb]
    cov = {"A": [coverage(kv) for kv in prov_a], "B": [coverage(kv) for kv in prov_b]}
    enough = all(c >= eid.MIN_IDENTITY_KEYS for c in cov["A"] + cov["B"])
    per_round = [{"round": i + 1, "changed": eid.diff(prov_a[i], prov_b[i])}
                 for i in range(min(len(prov_a), len(prov_b)))]
    rounds_a = [{"from": i + 1, "to": i + 2, "changed": eid.diff(prov_a[i], prov_a[i + 1])}
                for i in range(len(prov_a) - 1)]
    rounds_b = [{"from": i + 1, "to": i + 2, "changed": eid.diff(prov_b[i], prov_b[i + 1])}
                for i in range(len(prov_b) - 1)]
    any_change = any(x["changed"] for x in per_round + rounds_a + rounds_b)
    return {"coverage": cov, "enough_identity": enough,
            "A_vs_B": per_round, "A_rounds": rounds_a, "B_rounds": rounds_b,
            "same": (False if any_change else (True if enough else None))}


def run(one_round, old, new):
    """一轮：返回 frozen_replay.matrix 的结果。"""
    return fr.matrix(old, new, one_round)


def aggregate(rounds):
    """三轮聚合：逐判据统计 4 格 verdict 集合。"""
    ids = set()
    for r in rounds:
        for row in r["matrix"]:
            ids.add(row["rule_id"])
    out = []
    for rid in sorted(ids):
        cells = {}
        scope = None
        for r in rounds:
            row = next((x for x in r["matrix"] if x["rule_id"] == rid), None)
            if not row:
                continue
            scope = row["scope"]
            for key, val in row.items():
                if "::" in key:
                    cells.setdefault(key, set()).add(val)
        flat = {}
        for k, v in cells.items():
            vals = {x for x in v if x is not None}
            flat[k] = vals
        stable = all(len(v) <= 1 for v in flat.values())
        old_only = scope == "old_only"
        if old_only:
            flag = "scope_stable" if stable else "scope_jitter"
        elif not stable:
            flag = "jitter"
        else:
            a_old = next(iter(flat.get("old::A", {None})))
            a_new = next(iter(flat.get("new::A", {None})))
            b_old = next(iter(flat.get("old::B", {None})))
            b_new = next(iter(flat.get("new::B", {None})))
            if a_old != a_new or b_old != b_new:
                flag = "impl_stable"
            elif a_new != b_new:
                flag = "input_stable"
            else:
                flag = "none"
        out.append({"rule_id": rid, "scope": scope, "cells": {k: sorted(map(str, v)) for k, v in flat.items()},
                    "flag": flag})
    return out


def hit_changes(rounds):
    """逐轮配对 A→B 的 verdict 变化。

    返回 [(rule_id, [(round, a, b)], kind)]；kind：
      stable_change = 所有轮次变化方向一致
      jitter        = 各轮变化方向相反/不一致（聚合集合会掩盖这种抖动）
    """
    # 记录所有轮次（含未变化），避免"某轮变化、其他轮不变"被误判为稳定变化
    per = {}
    for i, r in enumerate(rounds, 1):
        for row in r["matrix"]:
            a, b = row.get("new::A"), row.get("new::B")
            per.setdefault(row["rule_id"], []).append((i, a, b))
    out = []
    for rid in sorted(per):
        trans = [t for t in per[rid] if t[1] != t[2]]
        entries = per[rid]
        if not trans:
            continue
        changed_all = all(a != b for _, a, b in entries)
        pairs = {(a, b) for _, a, b in trans}
        kind = "stable_change" if changed_all and len(pairs) == 1 else "jitter"
        out.append((rid, entries, kind))
    return out


def decision_summary(rounds, agg, identity=None):
    """把聚合结果压成可复核的结论（客户报告最前面看这个）。

    关键：判定必须由数据推导——不能假设"命中数不变"，也不能把"轮次间抖动"
    误说成"A/B 输入差异"（Codex P2 ×2）。
    """
    from collections import Counter
    cnt = Counter(x["flag"] for x in agg)
    n = len(rounds)
    hits = {"old_A": [], "old_B": [], "new_A": [], "new_B": []}
    for r in rounds:
        hits["old_A"].append(r["old"]["A"]["hit"])
        hits["old_B"].append(r["old"]["B"]["hit"])
        hits["new_A"].append(r["new"]["A"]["hit"])
        hits["new_B"].append(r["new"]["B"]["hit"])

    def fmt(v):
        return f"{v[0]}" if len(set(v)) == 1 else f"{min(v)}–{max(v)}"

    # 同一轮内 A 与 B 的配对差异（才是"A/B 输入不同"的证据）
    paired = 0
    for r in rounds:
        for impl in ("old", "new"):
            for row in r["matrix"]:
                a, b = row.get(f"{impl}::A"), row.get(f"{impl}::B")
                if a is not None and b is not None and a != b:
                    paired += 1
                    break
    # 同一格在不同轮次间是否抖动（与 A/B 无关）
    temporal = False
    for r in rounds[:1]:
        for row in r["matrix"]:
            for key in ("old::A", "old::B", "new::A", "new::B"):
                vals = {rr_row.get(key) for rr in rounds
                        for rr_row in rr["matrix"] if rr_row["rule_id"] == row["rule_id"]}
                if len({v for v in vals if v is not None}) > 1:
                    temporal = True
                    break
            if temporal:
                break
        break

    lines = ["## 结论摘要", ""]
    lines.append(f"- 轮次：{n}；命中数：旧实现 A={fmt(hits['old_A'])} B={fmt(hits['old_B'])}；"
                 f"新实现 A={fmt(hits['new_A'])} B={fmt(hits['new_B'])}")
    hit_changed = (set(hits["old_A"]) != set(hits["new_A"])
                   or set(hits["old_B"]) != set(hits["new_B"]))
    if identity:
        if identity.get("same") is False:
            lines.append("- **环境身份**：A/B 或轮次间身份字段不同；"
                         "输入差异可能来自环境，而不是版本。")
        elif identity.get("same") is None:
            lines.append("- **环境身份**：输入缺少身份字段，无法判断是否同一环境。")
    lines.append(f"- 分类计数：scope_stable={cnt.get('scope_stable',0)}、"
                 f"impl_stable={cnt.get('impl_stable',0)}、input_stable={cnt.get('input_stable',0)}、"
                 f"jitter={cnt.get('jitter',0)}、none={cnt.get('none',0)}")
    if hit_changed:
        lines.append("- 命中数在旧/新实现间发生变化：这来自**移出计分的旧计分项**"
                     "（如 K04–K07 在旧版为 HIT），不是环境变化；具体见逐项表。")
    if cnt.get("impl_stable", 0):
        lines.append("- **判定**：存在**判据实现层面**的稳定变化（同输入换实现 verdict 改变）；"
                     "需回到判据源码 diff 逐项核查，不能只用规则口径解释。")
    elif paired:
        lines.append(f"- **判定**：A/B 两份输入存在差异（配对差异轮次 {paired}/{n}）；"
                     f"请结合「命中变化」清单定位是环境、权限还是采集实现差异。")
    elif temporal:
        lines.append("- **判定**：同一输入在**轮次之间**抖动（A/B 同轮一致）；"
                     "这属于运行状态/时序波动，不能归因于 A/B 输入差异。")
    else:
        lines.append("- **判定**：A/B 的差异**完全由规则口径解释**（K04–K07 移出计分等）；"
                     "同输入跨实现无 verdict 变化，指数变化来自分母"
                     + ("与移出项的命中。" if hit_changed else "。"))
    lines.append("")
    return lines


def to_markdown(rounds, agg, provenance, old, new, identity=None):
    pns = ["A", "B"]
    lines = ["# 客户现场归因（多轮）", "",
             f"- 旧实现：`{old}`；新实现：`{new}`",
             f"- 轮次：{len(rounds)} 轮", "",
             ""]
    lines += decision_summary(rounds, agg, identity)
    lines += ["## 输入核对", "", "| 组 | 轮 | PROBE_VERSION | 包内 summary |", "|---|---|---|---|"]
    for group in ("A", "B"):
        for i, p in enumerate(provenance[group], 1):
            lines.append(f"| {group} | {i} | {p['version']} | {p['summary'] or '-'} |")
    lines += ["", "## 环境身份", ""]
    identity = identity or {}
    cov = identity.get("coverage") or {}
    lines.append(f"- 身份字段覆盖：A={cov.get('A')}、B={cov.get('B')}（阈值 {eid.MIN_IDENTITY_KEYS}）")
    if not identity.get("enough_identity", True):
        lines.append("- **无法判断**：有输入缺少身份字段，不能断言同一环境")
    else:
        lines.append("- 结论：**同一环境**" if identity.get("same") else "- 结论：**环境身份已变化**")
    for item in identity.get("A_vs_B") or []:
        if item["changed"]:
            keys = "、".join(c["key"] for c in item["changed"])
            lines.append(f"- 第 {item['round']} 轮 A vs B：{keys}")
    for label, name in (("A_rounds", "A 组相邻轮次"), ("B_rounds", "B 组相邻轮次")):
        for item in identity.get(label) or []:
            if item["changed"]:
                keys = "、".join(c["key"] for c in item["changed"])
                lines.append(f"- {name} {item['from']}→{item['to']}：{keys}")
    if identity.get("same") is False:
        lines.append("")
        lines.append("> A/B 身份字段不同：输入差异可能来自环境而非版本；"
                     "归因前应先确认是否同一实例/同一注入配置。")
    lines += ["", "## 每轮四格结果", ""]
    for i, r in enumerate(rounds, 1):
        lines += [f"### 第 {i} 轮", "", "| 版本 | 输入 | 规则集 | 分母 | 命中 | 指数 |", "|---|---|---|---|---|---|"]
        for impl in ("old", "new"):
            for pn in pns:
                c = r[impl][pn]
                rs = c.get("ruleset") or {}
                lines.append(f"| {c['tag']} | {pn} | {rs.get('version')} | {c['total']} | "
                             f"{c['hit']} | {c['score']} |")
        lines.append("")
    # 分数核对：App 显示（03-summary） vs 重放（旧/新实现）
    lines += ["## 分数核对（App 显示 vs 重放）", "",
              "| 轮 | A 组 summary | B 组 summary | 旧实现(A/B) | 新实现(A/B) |", "|---|---|---|---|---|"]
    for i, r in enumerate(rounds, 1):
        sa = provenance["A"][i - 1].get("summary") or {}
        sb = provenance["B"][i - 1].get("summary") or {}
        lines.append(
            f"| {i} | {sa.get('score', '-')} | {sb.get('score', '-')} | "
            f"{r['old']['A']['score']} / {r['old']['B']['score']} | "
            f"{r['new']['A']['score']} / {r['new']['B']['score']} |")
    lines += ["", "> 旧版 App 的 03-summary 可能显示整数（如 76），重放值为一位小数（76.5）；",
              "> 新旧版显示规则不同，不能把整数与小数直接相减。", ""]

    # 命中变化清单：逐轮配对比较（Codex P2：聚合集合会掩盖方向相反的抖动）
    lines += ["## 命中变化（逐轮配对 A → B，同实现）", "",
              "| 判据 | 逐轮变化 | 分类 |", "|---|---|---|"]
    hcs = hit_changes(rounds)
    for rid, transitions, kind in hcs:
        detail = "；".join(
            f"r{i}: {a}→{b}" if a != b else f"r{i}: {a}（不变）"
            for i, a, b in transitions)
        lines.append(f"| {rid} | {detail} | {kind} |")
    if not hcs:
        lines.append("| - | - | 各轮均无变化 |")
    lines.append("")

    lines += ["## 三轮聚合分类", "", "| 判据 | scope | 分类 | 各格 verdict（去重） |", "|---|---|---|---|"]
    for row in agg:
        cells = "; ".join(f"{k}={','.join(v) if v else '-'}" for k, v in sorted(row["cells"].items()))
        lines.append(f"| {row['rule_id']} | {row['scope']} | {row['flag']} | {cells} |")
    from collections import Counter
    cnt = Counter(x["flag"] for x in agg)
    lines += ["", "## 分类统计", ""]
    for k in ("scope_stable", "scope_jitter", "impl_stable", "input_stable", "jitter", "none", "unknown"):
        if cnt.get(k):
            lines.append(f"- {k}: {cnt[k]}")
    lines += ["", "> 旧实现分母/取整由该版本 score.py 产出；未用当前 31 分母替代。"]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", nargs="+", required=True, help="A 组（v1.7.5）导出包/目录")
    ap.add_argument("--b", nargs="+", required=True, help="B 组（v1.18.0）导出包/目录")
    ap.add_argument("--old", default="v1.7.5")
    ap.add_argument("--new", default="v1.18.0")
    ap.add_argument("--md")
    ap.add_argument("--json")
    a = ap.parse_args()

    with tempfile.TemporaryDirectory() as d:
        pa = [bundle_probe(p, d) for p in a.a]
        pb = [bundle_probe(p, d) for p in a.b]
        prov = {"A": [{"version": v, "summary": s} for _, v, s in pa],
                "B": [{"version": v, "summary": s} for _, v, s in pb]}
        identity = build_identity(pa, pb)
        # 版本核对（不阻断，但显著提示）
        bad = []
        for group, items, want in (("A", pa, a.old.lstrip("v")), ("B", pb, a.new.lstrip("v"))):
            for i, (_, v, _) in enumerate(items, 1):
                if v != want:
                    bad.append(f"{group}{i}: PROBE_VERSION={v}，期望 {want}")
        if bad:
            print("[WARN] 版本不一致：" + "；".join(bad))

        if len(pa) != len(pb):
            raise SystemExit(f"[FAIL] A/B 组数量不一致（{len(pa)} vs {len(pb)}）："
                             f"请补足到相同轮次，不能静默丢弃多余输入")
        n = len(pa)
        rounds = [run([pa[i][0], pb[i][0]], a.old, a.new) for i in range(n)]
        # 供 aggregate 使用的固定格名
        for r in rounds:
            keys = list(r["old"].keys())
            A, B = keys[0], keys[1]
            for row in r["matrix"]:
                for impl in ("old", "new"):
                    row[f"{impl}::A"] = row.pop(f"{impl}::{A}", None)
                    row[f"{impl}::B"] = row.pop(f"{impl}::{B}", None)
            # cells 也改成 A/B 键，供 markdown 渲染
            for impl in ("old", "new"):
                r[impl] = {"A": r[impl][A], "B": r[impl][B]}
        agg = aggregate(rounds)
        md = to_markdown(rounds, agg, prov, a.old, a.new, identity)
        if a.md:
            open(a.md, "w", encoding="utf-8").write(md)
            print(f"已写入 {a.md}")
        else:
            print(md)
        if a.json:
            open(a.json, "w", encoding="utf-8").write(
                json.dumps({"provenance": prov, "identity": identity,
                            "rounds": rounds, "aggregate": agg},
                           ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
