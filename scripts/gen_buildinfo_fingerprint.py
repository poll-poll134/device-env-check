#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同步/校验 BuildInfo.RULESET_FINGERPRINT 与 score.py 计算值。

背景：指纹只在规则集变化时改变，容易被忘记同步（历史上 32d9ab1 就出现过
BuildInfo 仍是旧指纹，而 score.py 已变），导致 APK 展示的指纹与证据记录不一致。

用法：
    python3 scripts/gen_buildinfo_fingerprint.py           # 写入
    python3 scripts/gen_buildinfo_fingerprint.py --check   # 校验（CI/门禁）
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BI = os.path.join(ROOT, "apk", "src", "com", "dsh", "probe", "BuildInfo.kt")
sys.path.insert(0, ROOT)
import score  # noqa: E402


def current():
    src = open(BI, encoding="utf-8").read()
    m = re.search(r'RULESET_FINGERPRINT = "([0-9a-f]+)"', src)
    return src, (m.group(1) if m else None)


def main():
    src, have = current()
    want = score.ruleset_fingerprint()
    if "--check" in sys.argv:
        if have != want:
            print(f"[FAIL] BuildInfo.RULESET_FINGERPRINT={have} ≠ score.py 计算={want}")
            print("       运行 python3 scripts/gen_buildinfo_fingerprint.py 同步")
            return 1
        print(f"[PASS] BuildInfo 指纹与规则集一致（{want}）")
        return 0
    if have == want:
        print(f"[OK] 已一致（{want}）")
        return 0
    src = re.sub(r'RULESET_FINGERPRINT = "[0-9a-f]+"',
                 f'RULESET_FINGERPRINT = "{want}"', src)
    open(BI, "w", encoding="utf-8").write(src)
    print(f"written: BuildInfo.RULESET_FINGERPRINT {have} -> {want}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
