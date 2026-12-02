#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评分模型离线预览（#158 交付 3/4）

**只读预览，不改变正式评分**：导入 score.evaluate() 与 docs/rule-families.json，
在命令行输出「当前指数」与两个候选视图，供评分架构设计评审：

1. 当前实现：index = (D − hits) / D，缺失证据按"未命中"（乐观）
2. 证据区间：安全下限 = (D − hits − unknown) / D，上限 = (D − hits) / D
   —— 上下界是"已知 + 未知"的边界，**不是概率置信区间**
3. 风险主题聚合：同一根因多条判据只算一次（family 命中即算该主题命中），
   index_family = (F − families_hit) / F，F 为有计分成员的主题数

用法：
    python3 scripts/score_model_preview.py <probe.txt> [--json OUT]
    python3 scripts/score_model_preview.py probe1 probe2 ...     # 批量对比
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score  # noqa: E402

FAMILIES = os.path.join(ROOT, "docs", "rule-families.json")


def load_families():
    data = json.load(open(FAMILIES, encoding="utf-8"))
    by_rule = {r["rule_id"]: r for r in data["rules"]}
    return by_rule, data["risk_families"]


def preview(path):
    kv = score.parse(path)
    rows = score.evaluate(kv)
    scored_ids = set(score.scored_ids())
    by_rule, family_defs = load_families()

    hits = [r for r in rows if r[0] in scored_ids and r[3] == "HIT"]
    unknown = [r for r in rows if r[0] in scored_ids and r[3] == "INFO"]
    D = len(scored_ids)

    current = round((D - len(hits)) / D * 100, 1)
    safe_lower = round((D - len(hits) - len(unknown)) / D * 100, 1)   # 未知按风险计
    safe_upper = current                                             # 未知按安全计

    # 主题聚合：同一主题内任一判据 HIT 视为该主题命中（去重）
    fam_members = {}
    for cid in scored_ids:
        fam = (by_rule.get(cid) or {}).get("risk_family")
        if fam:
            fam_members.setdefault(fam, []).append(cid)
    fam_hits = {}
    for fam, members in fam_members.items():
        fam_hits[fam] = [m for m in members if m in {r[0] for r in hits}]
    F = len(fam_members)
    fam_hit_n = sum(1 for fam, hs in fam_hits.items() if hs)
    family_index = round((F - fam_hit_n) / F * 100, 1) if F else 0.0

    # 当前指数在主题聚合下会被"重复放大"的程度
    duplicate_amplification = len(hits) - fam_hit_n

    return {
        "probe": os.path.basename(path),
        "model": kv.get("B_MODEL"),
        "scored": D,
        "hits": len(hits),
        "unknown": [r[0] for r in unknown],
        "hit_ids": [r[0] for r in hits],
        "current_index": current,
        "safety_range": [safe_lower, safe_upper],
        "families_total": F,
        "families_hit": fam_hit_n,
        "families_hit_detail": {k: v for k, v in fam_hits.items() if v},
        "family_index": family_index,
        "duplicate_amplification": duplicate_amplification,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("probes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = []
    for p in a.probes:
        if not os.path.exists(p):
            print(f"[FAIL] 找不到 {p}")
            return 2
        r = preview(p)
        out.append(r)
        print(f"== {r['probe']}（{r['model']}）")
        print(f"   计分 {r['scored']} / 命中 {r['hits']} / 未知 {len(r['unknown'])}"
              f"{('：' + '、'.join(r['unknown'])) if r['unknown'] else ''}")
        print(f"   当前指数            {r['current_index']}")
        print(f"   证据区间（安全下限~上限） {r['safety_range'][0]} ~ {r['safety_range'][1]}")
        print(f"   主题聚合指数        {r['family_index']}"
              f"（{r['families_total']} 个主题 / {r['families_hit']} 个命中）")
        print(f"   重复放大            {r['duplicate_amplification']} 项（命中数 − 主题命中数）")
        if r["families_hit_detail"]:
            for fam, ids in r["families_hit_detail"].items():
                print(f"     - {fam}: {', '.join(ids)}")
        print()
    if a.json:
        json.dump(out, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"已写入 {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
