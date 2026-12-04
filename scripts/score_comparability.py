#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨规则集可比性判定（#197）

给定两份 score JSON（任意版本），判断能否直接比较指数：
- 指纹相同 → 可比，给出差值
- 指纹不同 → **不可直接比较**；只列出原始数值与计分范围变化（K04–K07 等）

用法：
    python3 scripts/score_comparability.py 旧.json 新.json [--json out]
"""
import json
import sys


def scored_set(d):
    """计分集合：新版用 scored_ids；旧版按实现语义 = verdict 为 HIT/MISS 的行。"""
    if isinstance(d.get("scored_ids"), list):
        return set(d["scored_ids"])
    return {r["id"] for r in d.get("rows", []) if r.get("verdict") in ("HIT", "MISS")}


def describe(d):
    rs = d.get("ruleset") or {}
    return {
        "probe_version": (d.get("collector") or {}).get("probe_version", {}).get("value")
        if isinstance(d.get("collector"), dict) else d.get("probe", {}).get("version"),
        "ruleset_version": rs.get("version"),
        "ruleset_fingerprint": rs.get("fingerprint"),
        "scored_set_version": (d.get("scoring") or {}).get("scored_set_version"),
        "scored_set_id": (d.get("scoring") or {}).get("scored_set_id"),
        "scored": d.get("total"),
        "hit": d.get("hit"),
        "index": d.get("score"),
    }


def compare(a, b):
    da, db = describe(a), describe(b)
    same_fp = (da["ruleset_fingerprint"] == db["ruleset_fingerprint"]
               and da["ruleset_fingerprint"] is not None)
    sa, sb = scored_set(a), scored_set(b)
    metadata_missing = (da["scored_set_id"] is None or db["scored_set_id"] is None
                        or da["scored_set_version"] is None or db["scored_set_version"] is None)
    same_set = (not metadata_missing
                and da["scored_set_id"] == db["scored_set_id"]
                and da["scored_set_version"] == db["scored_set_version"])
    assessable = bool(a.get("assessable", True)) and bool(b.get("assessable", True))
    comparable = same_fp and same_set and assessable
    out = {"a": da, "b": db, "comparable": comparable,
           "same_fingerprint": same_fp, "same_scored_set": same_set,
           "scored_set_metadata_missing": metadata_missing,
           "assessable": assessable}
    sa, sb = scored_set(a), scored_set(b)
    if metadata_missing and same_fp:
        out["delta"] = None
        out["removed_from_scoring"] = sorted(sa - sb)
        out["added_to_scoring"] = sorted(sb - sa)
        out["note"] = ("缺少 scored_set_id / scored_set_version 元数据："
                       "无法确认计分集合相同，不给出差值。")
        return out
    if not same_set:
        out["delta"] = None
        out["removed_from_scoring"] = sorted(sa - sb)
        out["added_to_scoring"] = sorted(sb - sa)
        out["note"] = ("计分集合不同（scored_set_id / scored_set_version）："
                       "指数不可直接比较；只列原始数值与计分范围变化。")
        return out
    if not assessable:
        out["delta"] = None
        out["note"] = "至少一份结果评估不可用（assessable=false）：不给出差值。"
        return out
    if comparable:
        out["delta"] = None if None in (da["index"], db["index"]) else round(db["index"] - da["index"], 1)
        return out
    sa, sb = scored_set(a), scored_set(b)
    out["removed_from_scoring"] = sorted(sa - sb)
    out["added_to_scoring"] = sorted(sb - sa)
    out["note"] = ("规则集/指纹不同：指数不可直接比较；"
                   "上面只列原始数值与计分范围变化，不给出差值。")
    return out


def main():
    if len(sys.argv) < 3:
        print("用法: python3 scripts/score_comparability.py 旧.json 新.json [--json out]")
        return 2
    a = json.load(open(sys.argv[1], encoding="utf-8"))
    b = json.load(open(sys.argv[2], encoding="utf-8"))
    r = compare(a, b)
    print("旧：" + json.dumps(r["a"], ensure_ascii=False))
    print("新：" + json.dumps(r["b"], ensure_ascii=False))
    if r["comparable"]:
        print(f"可比（同指纹）：差值 {r.get('delta')}")
    else:
        print("不可直接比较：" + r["note"])
        if r["removed_from_scoring"]:
            print("  移出计分：" + "、".join(r["removed_from_scoring"]))
        if r["added_to_scoring"]:
            print("  新增计分：" + "、".join(r["added_to_scoring"]))
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
        json.dump(r, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
