#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据/夹具隐私扫描：防止明文标识进入公开仓库。

背景：证据样本由 make_evidence 脱敏生成；本扫描作为**第二道门禁**，
检查 data/fixtures 中是否出现真实 MAC / IMEI 形态的明文。

允许的占位：
- MAC：`02:00:00:*` 与全零值（Android 常见占位）
- 数字：全同数字（如 111111111111111）

用法：
    python3 scripts/evidence_privacy_scan.py            # 扫描并对比基线
    python3 scripts/evidence_privacy_scan.py --json out
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = os.path.join(ROOT, "docs", "evidence-privacy-baseline.json")

MAC_RE = re.compile(r"(?i)(?<![0-9a-f])(?:[0-9a-f]{2}:){5}[0-9a-f]{2}(?![0-9a-f])")
IMEI_RE = re.compile(r"(?<![0-9])[0-9]{15}(?![0-9])")


def is_placeholder_mac(v):
    v = v.lower()
    return v.startswith("02:00:00:") or set(v.replace(":", "")) == {"0"}


def is_placeholder_digits(v):
    return len(set(v)) == 1


def scan():
    findings = []
    paths = (glob.glob(os.path.join(ROOT, "docs", "evidence", "data", "*.txt"))
             + glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.txt")))
    for p in sorted(paths):
        rel = os.path.relpath(p, ROOT)
        text = open(p, encoding="utf-8", errors="replace").read()
        for m in MAC_RE.finditer(text):
            if not is_placeholder_mac(m.group(0)):
                findings.append({"file": rel, "kind": "mac", "line": text[:m.start()].count("\n") + 1})
        for m in IMEI_RE.finditer(text):
            if not is_placeholder_digits(m.group(0)):
                findings.append({"file": rel, "kind": "imei", "line": text[:m.start()].count("\n") + 1})
    return findings


def main():
    findings = scan()
    base = {"counts": {}}
    if os.path.exists(BASELINE):
        base = json.load(open(BASELINE, encoding="utf-8"))
    counts = {}
    for f in findings:
        counts[f["kind"]] = counts.get(f["kind"], 0) + 1
    print(f"扫描 {len(findings)} 处可疑明文：{counts or '无'}")
    regressions = []
    for kind, n in counts.items():
        allowed = (base.get("counts") or {}).get(kind, 0)
        if n > allowed:
            regressions.append(f"{kind}: {n} > 基线 {allowed}")
    for i in findings[:10]:
        # 不回显原值，只给文件与行号
        print(f"  - {i['kind']} {i['file']}:{i['line']}")
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
        json.dump({"findings": findings, "counts": counts}, open(out, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    if regressions:
        print("[FAIL] " + "；".join(regressions))
        return 1
    print("[PASS] 证据/夹具未发现超出基线的明文标识")
    return 0


if __name__ == "__main__":
    sys.exit(main())
