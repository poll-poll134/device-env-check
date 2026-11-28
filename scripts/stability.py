#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stability.py —— 多轮运行稳定性分析

同一设备、同一规则版本（ruleset fingerprint）下，逐判据比较多次运行的 verdict 是否一致。
不同规则版本的结果**不放在一起比较**（INFO 降级/判据变化会造成假抖动，见 #45）。

用法:
    python3 scripts/stability.py out/*/                     # 目录（自动找 score-zero.json）
    python3 scripts/stability.py out/*/score-zero.json      # 直接给文件
    python3 scripts/stability.py --min-runs 3 --out s.md out/*

退出码:
    0  所有分组无抖动
    1  存在抖动判据
    2  没有足够数据（每个 (设备, 规则版本) 组都少于 min-runs 次运行）
"""
import argparse
import glob
import json
import os
import sys

MIN_RUNS = 2


def _load_one(path):
    """接受目录或文件；返回 score JSON dict 或 None。"""
    if os.path.isdir(path):
        path = os.path.join(path, "score-zero.json")
    if not path.endswith(".json") or not os.path.exists(path):
        return None
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return None


def collect(paths):
    """把路径列表展开为运行记录（含来源文件）。"""
    files = []
    for p in paths:
        if any(c in p for c in "*?["):
            files.extend(sorted(glob.glob(p)))
        else:
            files.append(p)
    runs = []
    for f in files:
        d = _load_one(f)
        if d is None:
            continue
        if os.path.isdir(f):
            f = os.path.join(f, "score-zero.json")
        d["_file"] = f
        runs.append(d)
    return runs


def device_key(d):
    """设备身份：model + AndroidID（无则 uid），避免把不同设备混在一起。"""
    raw = d.get("raw") or {}
    aid = raw.get("S_ANDROID_ID") or ""
    return (d.get("model") or "?", aid or ("uid=%s" % d.get("uid")))


def group_runs(runs):
    """按 (设备, 规则版本指纹) 分组。

    没有 ruleset.fingerprint 的历史运行无法确认规则版本是否一致，
    一律排除在比较之外（否则跨版本混算会制造假抖动，见 #45）。
    返回 (groups, excluded)。
    """
    groups = {}
    excluded = []
    for d in runs:
        rs = d.get("ruleset") or {}
        fp = rs.get("fingerprint")
        if not fp:
            excluded.append(d)
            continue
        key = (device_key(d), fp, rs.get("version") or "?")
        groups.setdefault(key, []).append(d)
    return groups, excluded


def analyze(groups, min_runs=MIN_RUNS):
    """对每个分组计算逐判据稳定性。返回结构化结果列表。"""
    out = []
    for (dev, fp, ver), rs in sorted(groups.items(), key=lambda x: (x[0][0][0], x[0][1])):
        rs = sorted(rs, key=lambda d: d.get("at") or "")
        res = {
            "model": dev[0],
            "device_id": dev[1],
            "fingerprint": fp,
            "ruleset_version": ver,
            "runs": len(rs),
            "first_at": rs[0].get("at") if rs else None,
            "last_at": rs[-1].get("at") if rs else None,
            "enough": len(rs) >= min_runs,
            "checks": {},
            "flaky": {},
        }
        if not res["enough"]:
            out.append(res)
            continue
        per = {}
        for d in rs:
            for row in d.get("rows") or []:
                per.setdefault(row["id"], []).append(row.get("verdict"))
        res["checks"] = {k: len(set(v)) == 1 for k, v in per.items()}
        res["flaky"] = {k: v for k, v in per.items() if len(set(v)) > 1}
        out.append(res)
    return out


def render(results, min_runs=MIN_RUNS, excluded=0):
    lines = ["# 多轮稳定性分析", ""]
    if not results:
        lines.append("没有可用运行数据。")
        return "\n".join(lines) + "\n"
    total_flaky = sum(len(r["flaky"]) for r in results)
    stable_groups = [r for r in results if r["enough"] and not r["flaky"]]
    short = [r for r in results if not r["enough"]]
    lines.append("- 分组：%d（设备 × 规则版本）" % len(results))
    lines.append("- 抖动分组：%d" % (len(results) - len(stable_groups) - len(short)))
    lines.append("- 抖动判据总数：%d" % total_flaky)
    lines.append("- 运行次数不足（<%d）的分组：%d" % (min_runs, len(short)))
    if excluded:
        lines.append("- 无规则指纹、已排除的历史运行：%d" % excluded)
    lines.append("")
    for r in results:
        lines.append("## %s（%s）" % (r["model"], r["device_id"]))
        lines.append("")
        lines.append("- 规则版本：`%s`（指纹 `%s`）" % (r["ruleset_version"], r["fingerprint"]))
        lines.append("- 运行次数：%d（%s → %s）" % (r["runs"], r["first_at"], r["last_at"]))
        if not r["enough"]:
            lines.append("- **不足 %d 次，不参与稳定性判断**" % min_runs)
            lines.append("")
            continue
        n_checks = len(r["checks"])
        lines.append("- 判据：%d 条，其中抖动 %d 条" % (n_checks, len(r["flaky"])))
        if r["flaky"]:
            lines.append("")
            lines.append("| 判据 | 各轮 verdict |")
            lines.append("|---|---|")
            for cid, vs in sorted(r["flaky"].items()):
                dist = {}
                for v in vs:
                    dist[v] = dist.get(v, 0) + 1
                cell = ", ".join("%s×%d" % (k, n) for k, n in sorted(dist.items()))
                lines.append("| `%s` | %s |" % (cid, cell))
        lines.append("")
    if short:
        lines.append("> 注意：不同规则版本的结果不能放在一起比较，因此按指纹分组；")
        lines.append("> 上表中「不足」的分组说明该规则版本下运行次数不够。")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="多轮运行稳定性分析")
    ap.add_argument("paths", nargs="+", help="运行目录或 score-zero.json")
    ap.add_argument("--out", help="输出 Markdown 文件")
    ap.add_argument("--min-runs", type=int, default=MIN_RUNS)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    runs = collect(args.paths)
    if not runs:
        print("[FAIL] 没有找到可分析的结果文件", file=sys.stderr)
        return 2
    groups, excluded = group_runs(runs)
    results = analyze(groups, args.min_runs)
    md = render(results, args.min_runs, len(excluded))
    if args.out:
        open(args.out, "w", encoding="utf-8").write(md)
        if not args.quiet:
            print("written: %s" % args.out)
    elif not args.quiet:
        sys.stdout.write(md)

    if not any(r["enough"] for r in results):
        return 2
    return 1 if any(r["flaky"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
