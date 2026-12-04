#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run.sh opt-in 开关门禁（#162 / #88）

断言：
1. run.sh 支持 --capabilities 与 --runtime-integrity
2. 两个变量有默认值（set -u 下不会 unbound）
3. AUTO 只在显式传入时追加 --ez 参数（默认不带）
4. README 记录了这两个命令行开关
"""
import os
import re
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


sh = open(os.path.join(ROOT, "run.sh"), encoding="utf-8").read()
check("解析 --capabilities", "--capabilities)" in sh)
check("解析 --runtime-integrity", "--runtime-integrity)" in sh)
check("变量有默认值", 'CAPABILITIES="${CAPABILITIES:-}"' in sh
      and 'RUNTIME_INTEGRITY="${RUNTIME_INTEGRITY:-}"' in sh)
check("AUTO 追加 capabilities", '--ez capabilities true' in sh)
check("AUTO 追加 runtime_integrity", '--ez runtime_integrity true' in sh)
check("用法说明含两个开关",
      "./run.sh --capabilities" in sh and "./run.sh --runtime-integrity" in sh)

check("支持 --apk 指定 APK", "--apk)" in sh and "APK_ARG" in sh)
check("指定 APK 不存在时报错", "指定的 APK 不存在" in sh)
check("相对路径按调用者目录解析", 'CALLER_PWD="$PWD"' in sh and 'APK_ARG="$CALLER_PWD/$APK_ARG"' in sh)
check("旧 APK 未输出 RI_* 时告警", "[WARN] 探针未输出 RI_*" in sh)
check("旧 APK 未标记 opt-in 时告警", "[WARN] 探针未标记 PROBE_OPT_IN" in sh)

readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("README 记录 --capabilities", "`./run.sh --capabilities`" in readme)
check("README 记录 --runtime-integrity", "`./run.sh --runtime-integrity`" in readme)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] run.sh opt-in 开关门禁通过")
