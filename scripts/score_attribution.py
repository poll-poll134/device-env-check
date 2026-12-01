#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评分归因：对比两份原始采集，逐项解释相对指数差异（P0）

同一规则版本下，相对指数 = (计分 - 命中) / 计分 × 100。
计分分母来自「非 INFO」的检查项，因此**采集可用性变化会改变分母**，
即使规则代码一字未改，分数也可能变化。本工具把这种变化逐项摊开：

- 两份输入的 score/hit/scored 与算式
- 逐项：verdict、是否计入分母、依赖键的原始值
- 分类归因：
  - 分母变化（INFO ↔ HIT/MISS）
  - 命中变化（HIT ↔ MISS）
  - 采集值变化（依赖键值不同但 verdict 相同）
  - 新增/缺失检查项

用法:
    python3 scripts/score_attribution.py OLD.txt NEW.txt [--label-old A] [--label-new B]
"""
import argparse
import json
import sys

sys.path.insert(0, ".")
import score  # noqa: E402


def load(path):
    kv = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()
    return kv


def summarize(rows):
    # 规则集 1.3.0+：分母固定为 scored_ids()（P0 裁定方案 A+B）
    ids = set(score.scored_ids())
    scored = [r for r in rows if r[0] in ids]
    hit = [r for r in scored if r[3] == "HIT"]
    info = [r for r in rows if r[0] not in ids]
    return {
        "total": len(rows),
        "scored": len(scored),
        "hit": len(hit),
        "info": len(info),
        "score": round((len(scored) - len(hit)) / len(scored) * 100, 1) if scored else None,
        "evidence_gaps": [r[0] for r in scored if r[3] == "INFO"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--label-old", default="OLD")
    ap.add_argument("--label-new", default="NEW")
    a = ap.parse_args()

    old_kv, new_kv = load(a.old), load(a.new)
    old_rows, new_rows = score.evaluate(old_kv), score.evaluate(new_kv)
    so, sn = summarize(old_rows), summarize(new_rows)

    print(f"== {a.label_old} vs {a.label_new} ==")
    print(f"{'':<8s}{'计分':>6s}{'命中':>6s}{'INFO':>6s}{'指数':>8s}")
    print(f"{a.label_old:<8s}{so['scored']:>6d}{so['hit']:>6d}{so['info']:>6d}{str(so['score']):>8s}")
    print(f"{a.label_new:<8s}{sn['scored']:>6d}{sn['hit']:>6d}{sn['info']:>6d}{str(sn['score']):>8s}")
    if so["score"] is not None and sn["score"] is not None:
        print(f"\n算式：{a.label_old} ({so['scored']}-{so['hit']})/{so['scored']} = {so['score']}"
              f"  →  {a.label_new} ({sn['scored']}-{sn['hit']})/{sn['scored']} = {sn['score']}")
        if so["scored"] == sn["scored"]:
            print(f"分母固定：{so['scored']}（规则集 1.3.0 起不再随采集可用性变化）")
        else:
            print(f"⚠ 分母不同：{so['scored']} → {sn['scored']}（旧规则集或跨版本比较，需按指纹隔离）")
        if so["evidence_gaps"] or sn["evidence_gaps"]:
            print(f"证据缺口：{a.label_old} {so['evidence_gaps'] or '无'}；"
                  f"{a.label_new} {sn['evidence_gaps'] or '无'}")

    kmap = score.judge_key_map()
    old_by = {r[0]: r for r in old_rows}
    new_by = {r[0]: r for r in new_rows}
    ids = [r[0] for r in old_rows] + [i for i in new_by if i not in old_by]

    changes = {"denominator": [], "hit": [], "value": [], "missing": []}
    for cid in ids:
        o, n = old_by.get(cid), new_by.get(cid)
        if o is None or n is None:
            changes["missing"].append((cid, "仅在旧样本" if n is None else "仅在新样本"))
            continue
        ov, nv = o[3], n[3]
        o_scored, n_scored = ov in ("HIT", "MISS"), nv in ("HIT", "MISS")
        if o_scored != n_scored:
            changes["denominator"].append((cid, ov, nv))
            continue
        if o_scored and n_scored and ov != nv:
            changes["hit"].append((cid, ov, nv))
            continue
        # 采集值变化（verdict 相同）
        for key in kmap.get(cid, []):
            if old_kv.get(key) != new_kv.get(key):
                changes["value"].append((cid, key, old_kv.get(key), new_kv.get(key)))

    def show(title, items, fmt):
        if not items:
            return
        print(f"\n## {title}（{len(items)} 项）")
        for it in items:
            print("  " + fmt(it))

    if so["scored"] == sn["scored"]:
        show("证据状态变化：INFO ↔ HIT/MISS（分母固定，仅影响命中数）", changes["denominator"],
             lambda x: f"{x[0]}: {x[1]} → {x[2]}")
    else:
        show("分母变化：INFO ↔ 计分（旧规则集口径）", changes["denominator"],
             lambda x: f"{x[0]}: {x[1]} → {x[2]}  ← 影响分母，进而影响所有项权重")
    show("命中变化：HIT ↔ MISS", changes["hit"],
         lambda x: f"{x[0]}: {x[1]} → {x[2]}")
    show("采集值变化（判定未变）", changes["value"],
         lambda x: f"{x[0]}: {x[1]}  {str(x[2])[:40]!r} → {str(x[3])[:40]!r}")
    show("检查项增删", changes["missing"], lambda x: f"{x[0]}: {x[1]}")

    if not any(changes.values()):
        print("\n两份输入的判定与计分完全一致（差异仅在未参与判定的采集键）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
