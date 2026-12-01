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
# Codex P2：只放行命中退出码 1，其它错误必须中断；且分析仅限本次轮次
tail = src.split("score.py", 1)[1][:400] if "score.py" in src else ""
check("仅放行 score.py 退出码 1（其它错误中断）",
      "rc" in tail and '$rc" -ne 0' in tail and '$rc" -ne 1' in tail, tail[:120])
check("不使用无条件的 || true 掩盖评分错误", "|| true" not in tail, tail[:120])
check("复用输出目录时清理旧轮次", 'rm -rf "$OUT"' in src)
check("分析仅使用本次轮次文件（显式列表）",
      "ROUND_FILES" in src and "round-$i/score-zero.json" in src)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 多轮稳定性脚本契约通过")
