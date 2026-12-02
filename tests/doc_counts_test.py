#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档数字一致性门禁

背景：规则集 1.3.0 改为固定分母（31 项计分）后，`docs/b3-design.md` 仍写「35 条计分」，
`sync_docs.py` 也按"非 INFO 项数"生成 README，导致文档与产品口径冲突。

本测试扫描 README / docs 中形如「N 条判据」「N 项计分」「N 条计分」的声明，
要求与 `score.CHECKS` / `score.scored_ids()` 一致。允许把数字写成占位短语的部分跳过。
"""
import os
import re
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


total = len(score.CHECKS)
scored = len(score.scored_ids())

# 允许这些文件描述历史口径（显式标注历史/旧版）
HISTORICAL_MARKERS = ("历史", "旧版", "1.2.0", "1.1.0", "当时")

bad = []
TARGETS = [os.path.join(ROOT, "README.md")]
for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, "docs")):
    if any(x in dirpath for x in ("evidence", "stability/data", "analysis")):
        continue
    for fn in filenames:
        if fn.endswith(".md"):
            TARGETS.append(os.path.join(dirpath, fn))

for path in TARGETS:
    text = open(path, encoding="utf-8").read()
    # 总数口径：N 条判据（前面常有"共/当前/现有"）
    for m in re.finditer(r"(\d+)\s*(条判据|条检查|项判据)", text):
        n = int(m.group(1))
        line = text[:m.start()].count("\n") + 1
        ctx = text[max(0, m.start() - 60):m.end() + 20]
        if n != total and not any(k in ctx for k in HISTORICAL_MARKERS):
            bad.append((os.path.relpath(path, ROOT), line, m.group(0)))
    # 计分口径：只匹配总数句式（后面紧跟"，覆盖"/句末/括号），避免误伤"12 项计分但……"
    for m in re.finditer(r"(\d+)\s*(项计分|条计分)(?=[，。、）)]|，覆盖)", text):
        n = int(m.group(1))
        tail = text[m.end():m.end() + 8]
        if "但" in tail:
            continue
        line = text[:m.start()].count("\n") + 1
        ctx = text[max(0, m.start() - 60):m.end() + 20]
        if n != scored and not any(k in ctx for k in HISTORICAL_MARKERS):
            bad.append((os.path.relpath(path, ROOT), line, m.group(0)))

for b in bad:
    print(f"  [FAIL] {b[0]}:{b[1]} 声明「{b[2]}」，实际 采集 {total} / 计分 {scored}")
check("文档中的判据/计分数字与代码一致", not bad, f"{len(bad)} 处不一致")

check("固定分母口径可复算", scored == len([c for c in score.CHECKS
                                    if c[0] not in score.INFO and c[0] not in score.AVAILABILITY]),
      f"{scored}")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print(f"[PASS] 文档数字一致（采集 {total} / 计分 {scored}）")
