#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""multiround.sh opt-in 开关门禁

断言：
1. 支持 --capabilities / --runtime-integrity，位置参数仍兼容
2. AUTO 只在显式传入时追加
3. 旧 APK 未输出对应键时给出 WARN
4. --help 可用
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


sh = open(os.path.join(ROOT, "scripts/multiround.sh"), encoding="utf-8").read()
check("解析 --capabilities", "--capabilities) CAPABILITIES=1" in sh)
check("解析 --runtime-integrity", "--runtime-integrity) RUNTIME_INTEGRITY=1" in sh)
check("位置参数兼容（POS 数组）", "POS+=(" in sh and 'POS[0]' in sh)
check("AUTO 追加 capabilities", '--ez capabilities true' in sh)
check("AUTO 追加 runtime_integrity", '--ez runtime_integrity true' in sh)
check("RI 缺失告警", "[WARN] 第 $i 轮未输出 RI_*" in sh)
check("opt-in 缺失告警", "[WARN] 第 $i 轮未标记 PROBE_OPT_IN" in sh)

r = subprocess.run(["bash", "scripts/multiround.sh", "--help"], cwd=ROOT,
                   capture_output=True, text=True)
check("--help 可用", r.returncode == 0 and "--runtime-integrity" in (r.stdout + r.stderr),
      (r.stdout + r.stderr)[:160])

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] multiround opt-in 门禁通过")
