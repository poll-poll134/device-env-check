#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建产物清单：把"结果 ↔ 构建产物"绑定成可校验的 manifest

用法:
    python3 scripts/artifact_manifest.py --apk apk/out/app-release.apk --out manifest.json
    python3 scripts/artifact_manifest.py --check manifest.json

manifest 字段：apk / apk_sha256 / apk_size / probe_version / ruleset_version /
ruleset_fingerprint / git_commit。证据流水线用它避免手填 APK 哈希。
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def probe_version():
    # 优先从 BuildInfo.kt 读取（1.6 起探针版本改为常量引用）
    bi = os.path.join(ROOT, "apk/src/com/dsh/probe/BuildInfo.kt")
    try:
        text = open(bi, encoding="utf-8").read()
    except OSError:
        text = ""
    m = re.search(r'const val PROBE_VERSION = "([^"]+)"', text)
    if m:
        return m.group(1)
    # 兼容旧布局：直接写在 MainActivity 字符串里
    p = os.path.join(ROOT, "apk/src/com/dsh/probe/MainActivity.java")
    try:
        text = open(p, encoding="utf-8").read()
    except OSError:
        return "unknown"
    m = re.search(r'kv\("PROBE_VERSION",\s*"([^"]+)"\)', text)
    return m.group(1) if m else "unknown"


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()
    except OSError:
        return "unknown"


def build(apk_path):
    import score
    apk = os.path.abspath(apk_path)
    if not os.path.exists(apk):
        raise SystemExit(f"[FAIL] APK 不存在: {apk}")
    raw = open(apk, "rb").read()
    return {
        "apk": os.path.relpath(apk, ROOT),
        "apk_sha256": hashlib.sha256(raw).hexdigest(),
        "apk_size": len(raw),
        "probe_version": probe_version(),
        "ruleset_version": score.RULESET_VERSION,
        "ruleset_fingerprint": score.ruleset_fingerprint(),
        "git_commit": git_commit(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk")
    ap.add_argument("--out")
    ap.add_argument("--check")
    a = ap.parse_args()

    if a.check:
        try:
            recorded = json.load(open(a.check, encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"[FAIL] 无法读取 manifest: {e}")
            return 1
        current = build(recorded["apk"])
        diffs = [k for k in current if recorded.get(k) != current[k]]
        if diffs:
            print("[FAIL] manifest 与当前产物不一致: " + ", ".join(diffs))
            return 1
        print(f"[PASS] manifest 一致（apk_sha256 {current['apk_sha256'][:16]}…）")
        return 0

    if not a.apk or not a.out:
        ap.print_help()
        return 2
    data = build(a.apk)
    open(a.out, "w", encoding="utf-8").write(
        json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    print(f"written: {a.out}（apk_sha256 {data['apk_sha256'][:16]}…）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
