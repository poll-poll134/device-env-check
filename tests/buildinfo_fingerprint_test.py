#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BuildInfo 指纹门禁

断言：
1. BuildInfo.RULESET_FINGERPRINT == score.ruleset_fingerprint()
2. --check 模式可用（不一致时非 0）
3. check_all / CI 已接入该检查
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


src = open(os.path.join(ROOT, "apk/src/com/dsh/probe/BuildInfo.kt"), encoding="utf-8").read()
have = re.search(r'RULESET_FINGERPRINT = "([0-9a-f]+)"', src).group(1)
check("BuildInfo 指纹 == score.py 计算", have == score.ruleset_fingerprint(),
      f"{have} vs {score.ruleset_fingerprint()}")

r = subprocess.run([sys.executable, "scripts/gen_buildinfo_fingerprint.py", "--check"],
                   cwd=ROOT, capture_output=True, text=True)
check("--check 通过", r.returncode == 0, r.stdout[-200:])

sh = open(os.path.join(ROOT, "scripts/check_all.sh"), encoding="utf-8").read()
check("check_all 已接入", "gen_buildinfo_fingerprint.py --check" in sh)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] BuildInfo 指纹门禁通过")
