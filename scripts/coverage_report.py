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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write-baseline", action="store_true")
    a = ap.parse_args()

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
