#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力清单总览与代码/矩阵对账（#88）

`docs/architecture/capability-verification-target.md` 的「4.5 能力清单总览」
必须与 capability-test-matrix.csv 中「已实现」的行完全一致，
否则架构文档会逐渐变成过期描述。
"""
import csv
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "docs/architecture/capability-verification-target.md")
MATRIX = os.path.join(ROOT, "docs/architecture/capability-test-matrix.csv")

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


rows = [r for r in csv.DictReader(open(MATRIX, encoding="utf-8"))
        if r["next_step"].startswith("已实现")]
impl = {(r["capability"], r["layer"]) for r in rows}
check("矩阵有已实现能力行", bool(impl), str(len(impl)))

text = open(DOC, encoding="utf-8").read()
m = re.search(r"## 4\.5 能力清单总览.*?(?=\n## )", text, re.S)
check("架构文档含 4.5 能力清单总览", bool(m))

if m:
    section = m.group(0)
    # 文档里声明的能力实体数
    m2 = re.search(r"共 \*\*(\d+) 个能力实体、(\d+) 个能力层结论\*\*", section)
    check("文档声明了能力实体/层结计数", bool(m2), section[:80])
    caps = {c for c, _l in impl}
    if m2:
        check(f"能力实体数与矩阵一致（{m2.group(1)}）", int(m2.group(1)) == len(caps),
              f"文档 {m2.group(1)} / 矩阵 {len(caps)}")
        check(f"层结论数与矩阵一致（{m2.group(2)}）", int(m2.group(2)) == len(impl),
              f"文档 {m2.group(2)} / 矩阵 {len(impl)}")
    # 从表格行提取能力名（支持 `camera` 这类无点号名称，按 " / " 拆分）
    doc_caps = set()
    for line in section.splitlines():
        if not line.startswith("| `"):
            continue
        first_cell = line.split("|")[1]
        for name in re.findall(r"`([^`]+)`", first_cell):
            for part in name.split(" / "):
                doc_caps.add(part.strip())
    unknown = sorted(c for c in doc_caps if c not in caps)
    check("文档表格中的能力都在矩阵中已实现", not unknown, str(unknown))
    missing = sorted(c for c in caps if c not in doc_caps)
    check("矩阵已实现的能力都在文档表格中", not missing, str(missing))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 能力清单与代码/矩阵一致")
