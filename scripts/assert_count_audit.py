#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""断言数量审计：测试自报数量 vs 最新发布记录声称数量

背景：发布记录曾写「113 项断言」而实际 110 项——因为人工数错，
读者无法核对。现在各测试会自报数量（`（N 项断言）`），本脚本对比文档声称。

用法:
    python3 scripts/assert_count_audit.py           # 打印对比
    python3 scripts/assert_count_audit.py --check   # CI 门禁：不一致即失败
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KOTLINC = os.environ.get("KOTLINC", "kotlinc")

# 发布记录里的名称 → kotlin_sources target
SUITES = {
    "CapabilityTest": "capability-sensor",
    "CameraCapabilityTest": "capability-camera",
    "CodecAudioTest": "capability-codec",
    "GraphicsCapabilityTest": "capability-graphics",
    "ReportContentTest": "report",
}


def latest_release_doc():
    rels = [p for p in glob.glob(os.path.join(ROOT, "docs/releases/v*.md"))]
    def vk(p):
        return tuple(int(x) for x in re.findall(r"\d+", os.path.basename(p))[:3])
    return max(rels, key=vk)


def run_suite(target):
    src = subprocess.run([sys.executable, "scripts/kotlin_sources.py", target],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    jar = f"/tmp/audit-{target}.jar"
    comp = subprocess.run([KOTLINC, "-include-runtime", "-d", jar] + src,
                          capture_output=True, text=True)
    if comp.returncode != 0:
        print(f"  [FAIL] {target} 编译失败：{comp.stderr.strip()[-200:]}")
        return None
    r = subprocess.run(["java", "-jar", jar], capture_output=True, text=True)
    m = re.search(r"（(\d+) 项断言）", r.stdout)
    if not m:
        print(f"  [FAIL] {target} 未输出断言数量（exit={r.returncode}）："
              f"{(r.stdout + r.stderr).strip()[-200:]}")
        return None
    return int(m.group(1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    doc = latest_release_doc()
    text = open(doc, encoding="utf-8").read()
    claims = {}
    for name in SUITES:
        # 名称前必须是边界（行首/空白/反引号），否则 CapabilityTest 会命中
        # GraphicsCapabilityTest 等更长名称（Codex P2）
        pattern = r"(?<![A-Za-z])" + re.escape(name) + r"[^0-9\n]{0,12}(\d+) 项断言"
        m = re.search(pattern, text)
        if m:
            claims[name] = int(m.group(1))

    print(f"最新发布记录：{os.path.basename(doc)}")
    print(f"{'套件':<24s} {'文档声称':>8s} {'实际':>6s}")
    bad = []
    for name, claim in claims.items():
        actual = run_suite(SUITES[name])
        mark = "" if actual == claim else "  ← 不一致"
        print(f"{name:<24s} {claim:>8d} {str(actual):>6s}{mark}")
        if actual is None:
            bad.append(f"{name}: 文档声称 {claim}，但无法取得实际数量")
        elif actual != claim:
            bad.append(f"{name}: 文档 {claim} / 实际 {actual}")

    if a.check and bad:
        print("[FAIL] 断言数量不一致：" + "；".join(bad))
        return 1
    if not claims:
        print("（该版本记录未声称具体断言数）")
    print("[PASS] 断言数量一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
