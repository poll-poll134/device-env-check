#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据覆盖度看板（#76）

输出每个样本的覆盖率、缺口判据，并与基线比较；任何缺口缺少处置登记即失败。

用法:
    python3 scripts/coverage_report.py            # 打印看板
    python3 scripts/coverage_report.py --check    # CI 门禁（覆盖率不得倒退 + 缺口必须有处置）
"""
import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score  # noqa: E402

BASELINE = os.path.join(ROOT, "docs/coverage-baseline.json")
DISPOSITION = os.path.join(ROOT, "docs/coverage-disposition.json")


def samples():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "tests/fixtures/probe-*.txt"))):
        out.append(("fixture:" + os.path.basename(p), p))
    for p in sorted(glob.glob(os.path.join(ROOT, "docs/evidence/data/*-probe.txt")))[-3:]:
        out.append(("evidence:" + os.path.basename(p), p))
    return out


def load_kv(path):
    kv = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()
    return kv


def trend():
    """按规则版本统计历史证据覆盖率（#76：覆盖率随趋势跟踪，跨版本按指纹隔离）。"""
    import re
    rows = []
    for p in sorted(glob.glob(os.path.join(ROOT, "docs/evidence/*.md"))):
        text = open(p, encoding="utf-8").read()
        # 证据头部：| 规则集 | 1.2.0 / `9433d27771e820b4` |
        m = re.search(r"\|\s*规则集\s*\|\s*([0-9.]+)\s*/\s*`([0-9a-f]{8,64})`", text)
        if not m:
            m = re.search(r"规则指纹[^`]*`([0-9a-f]{8,64})`", text)
        d = re.search(r"入库副本：`docs/evidence/data/([^`]+)`", text)
        if not d:
            continue
        data = os.path.join(ROOT, "docs/evidence/data", d.group(1))
        if not os.path.exists(data):
            continue
        kv = load_kv(data)
        if not kv:
            continue
        cov = score.coverage(kv, score.evaluate(kv))
        rows.append({
            "file": os.path.basename(p),
            "fingerprint": (m.group(2) if m and m.lastindex and m.lastindex >= 2 else (m.group(1) if m else "unknown")),
            "version": (m.group(1) if m and m.lastindex and m.lastindex >= 2 else "?"),
            "ratio": cov["ratio"],
            "assessable": cov["assessable"],
            "gaps": len(cov["missing"]),
        })
    if not rows:
        print("没有可用于趋势的证据")
        return 0
    # 跨版本比较按指纹分组（trend/matrix 同原则）
    by_fp = {}
    for r in rows:
        by_fp.setdefault(r["fingerprint"], []).append(r)
    print(f"{'规则指纹':<34s} {'样本数':>4s} {'平均覆盖':>8s} {'最低':>6s} {'可判定':>5s}")
    for fp, rs in sorted(by_fp.items(), key=lambda kv: -len(kv[1])):
        avg = sum(x["ratio"] for x in rs) / len(rs)
        low = min(x["ratio"] for x in rs)
        ok = sum(1 for x in rs if x["assessable"])
        print(f"{fp:<34s} {len(rs):>4d} {avg*100:7.1f}% {low*100:5.1f}% {ok:>3d}/{len(rs)}")
    print("\n按样本：")
    for r in sorted(rows, key=lambda x: (x["fingerprint"], x["file"])):
        print(f"  {r['file']:<44s} fp={r['fingerprint'][:12]:<14s} 覆盖 {r['ratio']*100:5.1f}% 缺口 {r['gaps']}")
    current = score.ruleset_fingerprint()
    stale = [r for r in rows if r["fingerprint"] != current]
    if stale:
        print(f"\n注意：{len(stale)} 份历史证据采集于旧规则指纹（当前 {current}），"
              "跨版本比较必须按指纹分组（不得混算）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write-baseline", action="store_true")
    ap.add_argument("--trend", action="store_true", help="按规则版本统计历史证据覆盖率")
    a = ap.parse_args()

    if a.trend:
        return trend()

    disp = json.load(open(DISPOSITION, encoding="utf-8"))
    known = set(disp.get("dispositions", {})) | set(disp.get("resolved", {}))
    base = {}
    if os.path.exists(BASELINE):
        base = json.load(open(BASELINE, encoding="utf-8")).get("samples", {})

    rows = {}
    fails = 0
    print(f"{'样本':<44s} {'覆盖':>6s}  {'可判定':>6s}  缺口")
    for name, path in samples():
        kv = load_kv(path)
        if not kv:
            continue
        evaluated = score.evaluate(kv)
        cov = score.coverage(kv, evaluated)
        gaps = [m["id"] for m in cov["missing"]]
        rows[name] = {"ratio": cov["ratio"], "assessable": cov["assessable"], "gaps": gaps}
        tag = "真实" if name.startswith("evidence:") else "合成"
        print(f"{tag} {name:<44s} {cov['ratio']*100:5.1f}%  {str(cov['assessable']):>6s}  {','.join(gaps[:6])}")
        # 合成 fixture 的缺口来自「构造数据本来就不全」，不要求处置登记；
        # 真实设备/云机证据（evidence/*）的缺口必须有处置（#76）。
        is_real = name.startswith("evidence:")
        missing_disp = [g for g in gaps if g not in known] if is_real else []
        if missing_disp:
            print(f"  [FAIL] 缺口未登记处置: {missing_disp}")
            fails += 1
        # 真实证据样本必须已进入基线，否则回归检查会被静默跳过（Codex P2）
        if a.check and is_real and name not in base:
            print(f"  [FAIL] 真实证据样本缺少覆盖率基线: {name}（运行 --write-baseline 更新）")
            fails += 1
        if a.check and name in base:
            if cov["ratio"] + 1e-9 < base[name]["ratio"]:
                print(f"  [FAIL] 覆盖率倒退: {base[name]['ratio']} -> {cov['ratio']}")
                fails += 1
            new_gaps = set(gaps) - set(base[name]["gaps"])
            if new_gaps:
                print(f"  [FAIL] 出现新的证据缺口: {sorted(new_gaps)}")
                fails += 1

    if a.write_baseline:
        json.dump({"version": 1, "samples": rows}, open(BASELINE, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(f"\n已写入基线 {BASELINE}")

    if a.check and fails:
        print(f"\n[FAIL] 覆盖率门禁：{fails} 项")
        return 1
    print("\n[PASS] 覆盖率看板检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
