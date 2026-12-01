#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多轮稳定性脚本契约（#45）

- scripts/multiround.sh 必须存在、shell 语法有效
- 必须复用 scripts/stability.py 做分析（不另写一套比较逻辑）
- 只做零权限基线轮：不得出现 pm grant（避免擅自改变设备授权状态）
- 轮次目录结构需与 stability.py 的输入约定一致（round-*/score-zero.json）
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts/multiround.sh")
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


check("multiround.sh 存在", os.path.exists(SCRIPT))
src = open(SCRIPT, encoding="utf-8").read() if os.path.exists(SCRIPT) else ""

r = subprocess.run(["bash", "-n", SCRIPT], capture_output=True, text=True)
check("shell 语法有效", r.returncode == 0, r.stderr[-200:])

check("复用 stability.py 做分析", "scripts/stability.py" in src)
check("不使用 pm grant（只跑零权限基线）", not re.search(r"pm\s+grant", src))
check("会撤销运行时权限", "pm revoke" in src)
check("轮次目录与 stability 输入约定一致",
      "round-" in src and "score-zero.json" in src)
check("忽略 score.py 的命中退出码（避免多轮中断）",
      "score.py" in src and "|| true" in src.split("score.py", 1)[1][:200])

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 多轮稳定性脚本契约通过")
