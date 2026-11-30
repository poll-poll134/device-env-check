#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据依赖表单一致性（#44 / #88）

单一数据源：docs/collect-key-map.json
生成物：apk/src/com/dsh/probe/JudgeKeys.kt（scripts/gen_judge_keys.py）

任一文件手工漂移都必须失败，避免 Python 与 App 的覆盖率口径不一致。
"""
import json
import re
import subprocess
import sys

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


keys = json.load(open("docs/collect-key-map.json", encoding="utf-8"))["keys"]
by_check = {}
for key, meta in keys.items():
    if meta.get("role") != "judge":
        continue
    for cid in meta.get("used_by") or []:
        by_check.setdefault(cid, []).append(key)

kt = open("apk/src/com/dsh/probe/JudgeKeys.kt", encoding="utf-8").read()
entries = dict(re.findall(r'"([A-Z0-9]+)" to listOf\(([^)]*)\)', kt))
parsed = {cid: [x.strip().strip('"') for x in v.split(",") if x.strip()]
          for cid, v in entries.items()}

check("Kotlin 判据数与 JSON 一致", set(parsed) == set(by_check),
      f"缺={set(by_check)-set(parsed)} 多={set(parsed)-set(by_check)}")
diffs = {cid: (sorted(by_check[cid]), sorted(parsed.get(cid, [])))
         for cid in by_check if sorted(by_check[cid]) != sorted(parsed.get(cid, []))}
check("每个判据的依赖键与 JSON 完全一致", not diffs, str(list(diffs)[:3]))

# 生成器可重跑且结果稳定
r = subprocess.run([sys.executable, "scripts/gen_judge_keys.py"], capture_output=True, text=True)
check("生成器可正常执行", r.returncode == 0, r.stderr[-200:])
kt2 = open("apk/src/com/dsh/probe/JudgeKeys.kt", encoding="utf-8").read()
check("重新生成内容一致（无手动改动残留）", kt2 == kt)

# 阈值与 Python 侧一致
sys.path.insert(0, ".")
import score  # noqa: E402
check("证据键比例阈值一致",
      f"EVIDENCE_KEY_RATIO = {score.EVIDENCE_KEY_RATIO}" in kt)
check("可判定比例阈值一致",
      f"MIN_ASSESSABLE_RATIO = {score.MIN_ASSESSABLE_RATIO}" in kt)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 判据依赖表单一致性通过")
