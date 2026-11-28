#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布前后对比：把两次 score 结果的变化整理成可读摘要

用法:
    python3 scripts/release_compare.py --prev before.json --cur after.json
    python3 scripts/release_compare.py --prev b.json --cur c.json --markdown

规则版本（ruleset fingerprint）不同时拒绝比较，除非显式 --allow-rules-change；
这是为了不把"规则变了"误读成"设备变了"。
"""
import argparse
import json
import sys

VERDICTS = ("HIT", "MISS", "INFO")


def load(path):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"[FAIL] 无法读取 {path}: {e}")
    if "rows" not in d or "ruleset" not in d:
        raise SystemExit(f"[FAIL] {path} 不是合法的 score 结果（缺 rows/ruleset）")
    return d


def summarize(d):
    rows = {r["id"]: r["verdict"] for r in d["rows"]}
    return {
        "model": d.get("model"),
        "score": d.get("score"),
        "hit": sum(1 for v in rows.values() if v == "HIT"),
        "miss": sum(1 for v in rows.values() if v == "MISS"),
        "info": sum(1 for v in rows.values() if v == "INFO"),
        "rows_total": len(rows),
        "rows": rows,
        "fingerprint": (d.get("ruleset") or {}).get("fingerprint"),
        "version": (d.get("ruleset") or {}).get("version"),
        "probe": (d.get("probe") or {}).get("version"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prev", required=True)
    ap.add_argument("--cur", required=True)
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--allow-rules-change", action="store_true")
    a = ap.parse_args()

    p, c = summarize(load(a.prev)), summarize(load(a.cur))
    if p["fingerprint"] != c["fingerprint"] and not a.allow_rules_change:
        print(f"[FAIL] 规则版本不同（{p['version']}/{p['fingerprint']} → "
              f"{c['version']}/{c['fingerprint']}），拒绝比较；"
              f"确需比较请加 --allow-rules-change")
        return 1

    changed = []
    for tid in sorted(set(p["rows"]) | set(c["rows"])):
        old, new = p["rows"].get(tid), c["rows"].get(tid)
        if old != new:
            changed.append((tid, old or "-", new or "-"))

    out = []
    if a.markdown:
        out.append(f"# 发布对比：{p['model']} → {c['model']}")
        out.append("")
        out.append("| 指标 | 上一版 | 当前 | 变化 |")
        out.append("|---|---|---|---|")
        for k, label in (("score", "相对指数"), ("hit", "命中"), ("miss", "未命中"),
                         ("info", "不计分"), ("rows_total", "采集项")):
            delta = c[k] - p[k]
            dtxt = f"{delta:+.1f}" if isinstance(delta, float) else f"{delta:+d}"
            out.append(f"| {label} | {p[k]} | {c[k]} | {dtxt} |")
        out.append("")
        if changed:
            out.append("| 判据 | 上一版 | 当前 |")
            out.append("|---|---|---|")
            for tid, old, new in changed:
                out.append(f"| `{tid}` | {old} | {new} |")
        else:
            out.append("判据判定无变化。")
    else:
        print(f"模型: {p['model']} → {c['model']}")
        print(f"指纹: {p['version']}/{p['fingerprint']} → {c['version']}/{c['fingerprint']}")
        print(f"分数: {p['score']} → {c['score']}")
        print(f"命中/未命中/不计分: {p['hit']}/{p['miss']}/{p['info']} → "
              f"{c['hit']}/{c['miss']}/{c['info']}")
        if changed:
            print("判定变化:")
            for tid, old, new in changed:
                print(f"  {tid}: {old} → {new}")
        else:
            print("判定无变化")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
