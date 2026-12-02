#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据信号耐久性分析（P1）

场景：同一台设备/容器在**环境被重建**前后各抓一份探针，比较每条计分判据的结论：

  durable    HIT → HIT      环境重建后仍命中（相对耐久）
  fragile    HIT → MISS     仅存在于被重建掉的伪环境里（环境注入型信号）
  recovered  MISS → HIT     重建后新出现（可能是新注入/新漂移，需人工确认）
  stable     MISS → MISS    两次都不命中
  evidence   INFO → ...     采集不可用导致的证据缺口变化

用途：判断哪些判据可以承担长期产品承诺，哪些只能作为"环境存在时的附加证据"。
不新增判据、不改变评分。

用法:
    python3 scripts/signal_durability.py BEFORE.txt AFTER.txt [--json OUT]
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score  # noqa: E402


def verdicts(path):
    kv = score.parse(path)
    ids = set(score.scored_ids())
    return {r[0]: r[3] for r in score.evaluate(kv) if r[0] in ids}


def classify(before, after):
    groups = {"durable": [], "fragile": [], "recovered": [], "stable": [],
              "evidence": []}
    for cid in sorted(set(before) | set(after)):
        b, a = before.get(cid, "UNKNOWN"), after.get(cid, "UNKNOWN")
        if b == "INFO" or a == "INFO":
            groups["evidence"].append({"id": cid, "before": b, "after": a})
        elif b == "HIT" and a == "HIT":
            groups["durable"].append({"id": cid, "before": b, "after": a})
        elif b == "HIT" and a == "MISS":
            groups["fragile"].append({"id": cid, "before": b, "after": a})
        elif b == "MISS" and a == "HIT":
            groups["recovered"].append({"id": cid, "before": b, "after": a})
        else:
            groups["stable"].append({"id": cid, "before": b, "after": a})
    return groups


def judged_keys(cid):
    try:
        return score.judge_key_map().get(cid) or []
    except Exception:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("--json")
    a = ap.parse_args()
    for p in (a.before, a.after):
        if not os.path.exists(p):
            print(f"[FAIL] 找不到探针文件: {p}")
            return 2

    before, after = verdicts(a.before), verdicts(a.after)
    groups = classify(before, after)

    b_hits = sum(1 for v in before.values() if v == "HIT")
    a_hits = sum(1 for v in after.values() if v == "HIT")
    print(f"计分判据 {len(before)} 项；命中 {b_hits} → {a_hits}")
    print(f"耐久 {len(groups['durable'])} / 环境注入 {len(groups['fragile'])}"
          f" / 新增 {len(groups['recovered'])} / 稳定未命中 {len(groups['stable'])}"
          f" / 证据缺口 {len(groups['evidence'])}")

    if groups["fragile"]:
        print("\n== 环境注入型（HIT → MISS）：不应单独承担长期承诺 ==")
        for item in groups["fragile"]:
            keys = "、".join(judged_keys(item["id"])[:4]) or "-"
            print(f"  {item['id']}  依赖键: {keys}")
    if groups["recovered"]:
        print("\n== 环境重建后新增命中（需确认是漂移还是新注入） ==")
        for item in groups["recovered"]:
            keys = "、".join(judged_keys(item["id"])[:4]) or "-"
            print(f"  {item['id']}  依赖键: {keys}")
    if groups["durable"]:
        print("\n== 耐久命中（重建前后均命中） ==")
        print("  " + "、".join(i["id"] for i in groups["durable"]))
    if groups["evidence"]:
        print("\n== 证据状态变化 ==")
        for item in groups["evidence"]:
            print(f"  {item['id']}: {item['before']} → {item['after']}")

    if a.json:
        json.dump({"before_hits": b_hits, "after_hits": a_hits, **groups},
                  open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"\n已写入 {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
