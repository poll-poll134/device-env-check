#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kotlin 编译源集合一致性门禁

背景：编译列表曾在 check_all / parity / canary / delivery / CI 五处手写，
加文件时漏改或把两个路径拼成一个参数（真实踩过 3 次）。现在统一由
`scripts/kotlin_sources.py` 给出。

本测试校验：
1. 源集合自检通过（apk 侧 .kt 都被某个 target 使用，或登记为 Android-only）
2. 脚本/CI 不再手写 apk 侧 .kt 列表（只允许通过 kotlin_sources.py 间接引用）
"""
import glob
import os
import re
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


r = subprocess.run([sys.executable, "scripts/kotlin_sources.py", "--check"],
                   cwd=ROOT, capture_output=True, text=True)
check("源集合自检通过", r.returncode == 0, (r.stdout + r.stderr)[-300:])

targets = subprocess.run([sys.executable, "scripts/kotlin_sources.py", "--list-targets"],
                         cwd=ROOT, capture_output=True, text=True).stdout.split()
check("targets 非空", len(targets) > 0, str(targets))
check("关键 target 齐备",
      {"parity", "delivery", "report", "lifecycle",
       "capability-sensor", "capability-camera", "capability-codec"} <= set(targets),
      str(targets))

# 手写 .kt 列表检查：允许出现在 kotlin_sources.py 本身与注释/文档中
allowed_files = {"scripts/kotlin_sources.py"}
scanned = []
scanned += glob.glob(os.path.join(ROOT, "scripts", "*.sh"))
scanned += glob.glob(os.path.join(ROOT, "tests", "*.sh"))
scanned += glob.glob(os.path.join(ROOT, "tests", "*.py"))
scanned += [os.path.join(ROOT, ".github/workflows/ci.yml")]
offenders = []
for p in scanned:
    rel = os.path.relpath(p, ROOT)
    if rel in allowed_files:
        continue
    text = open(p, encoding="utf-8", errors="replace").read()
    # 统计 apk/src 侧 .kt 出现次数（README/文档类不算）
    # 只在"编译/构建上下文"里算违规：同一行出现 kotlinc 或 -d 或 .jar 参数
    for line in text.splitlines():
        if "apk/src/com/dsh/probe/" not in line:
            continue
        if any(tok in line for tok in ("kotlinc", "-include-runtime", ".jar ", "kotlinc ")):
            offenders.append(f"{rel}: {line.strip()[:80]}")
            break
check("脚本与 CI 不再手写 .kt 列表", not offenders, ", ".join(offenders))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] Kotlin 源集合门禁通过")
