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
    def grab(name):
        m = re.search(rf'{name} = "([0-9a-f.]+)"', src)
        return m.group(1) if m else None
    return src, grab("RULESET_FINGERPRINT"), grab("SCORED_SET_VERSION"), grab("SCORED_SET_ID")


def main():
    src, have_fp, have_ver, have_id = current()
    want_fp = score.ruleset_fingerprint()
    want_ver = score.SCORED_SET_VERSION
    want_id = score.scored_set_id()
    checks = [("RULESET_FINGERPRINT", have_fp, want_fp),
              ("SCORED_SET_VERSION", have_ver, want_ver),
              ("SCORED_SET_ID", have_id, want_id)]
    if "--check" in sys.argv:
        bad = [(n, h, w) for n, h, w in checks if h != w]
        if bad:
            for n, h, w in bad:
                print(f"[FAIL] BuildInfo.{n}={h} ≠ score.py={w}")
            print("       运行 python3 scripts/gen_buildinfo_fingerprint.py 同步")
            return 1
        print(f"[PASS] BuildInfo 指纹/计分集合与 score.py 一致"
              f"（fp={want_fp}，set={want_ver}/{want_id[:16]}…）")
        return 0
    changed = False
    for n, h, w in checks:
        if h != w:
            src = re.sub(rf'{n} = "[0-9a-f.]+"', f'{n} = "{w}"', src)
            print(f"written: BuildInfo.{n} {h} -> {w}")
            changed = True
    if changed:
        open(BI, "w", encoding="utf-8").write(src)
    else:
        print(f"[OK] 已一致（fp={want_fp}，set={want_ver}/{want_id[:16]}…）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
