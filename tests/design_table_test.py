#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1 设计 §14.7 来源声明表的自动校验

约束：
1. 表格必须覆盖全部 46 条判据，ID 集合与 score.CHECKS 一致
2. `judges_availability=true` 必须恰好是 K04–K07（K08 因真机可能合法不可读而例外）
3. 每行的 requires 不能为空（除明确标注 — 的占位）
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import score  # noqa: E402

design = open(os.path.join(ROOT, "docs/b1-design.md"), encoding="utf-8").read()
if "### 14.7" not in design:
    print("[FAIL] 设计文档缺少 §14.7 来源声明表")
    sys.exit(1)
sec = design.split("### 14.7", 1)[1]
# 只看 14.7 表本身：14.8 及之后小节包含示例值（INFO/TIMEOUT_OURS 等），会污染来源解析
sec = sec.split("### 14.8", 1)[0]

ids = re.findall(r"^\| `([A-Z0-9]+)` \|", sec, re.M)
known = [c[0] for c in score.CHECKS]
fails = 0

missing = sorted(set(known) - set(ids))
extra = sorted(set(ids) - set(known))
if missing or extra:
    print(f"[FAIL] 表格与 CHECKS 不一致：缺 {missing} 多 {extra}")
    fails += 1
else:
    print(f"  PASS  表格覆盖全部 {len(known)} 条判据")

ja = set(re.findall(r"^\| `([A-Z0-9]+)` \|[^\n]*\| true \|", sec, re.M))
if ja != {"K04", "K05", "K06", "K07"}:
    print(f"[FAIL] judges_availability=true 应恰好是 K04–K07，实际 {sorted(ja)}")
    fails += 1
else:
    print("  PASS  可读性判据（K04–K07）标记正确")

if re.search(r"^\| `K08` \|[^\n]*\| false \|", sec, re.M) is None:
    print("[FAIL] K08 应为 judges_availability=false")
    fails += 1
else:
    print("  PASS  K08 显式标记 false")

empty = [m for m in re.findall(r"^\| `([A-Z0-9]+)` \| — \|", sec, re.M)]
if empty:
    print(f"[FAIL] 以下判据 requires 为空：{empty}")
    fails += 1
else:
    print("  PASS  所有判据都有 requires")

# 来源注册表（§11）与 §14.7 的一致性
reg_sec = design.split("只登记**实际使用的来源**", 1)[1].split("新增来源必须同时更新注册表", 1)[0]
registry = set()
for line in reg_sec.splitlines():
    if line.startswith("|") and "`" in line:
        for tok in re.findall(r"`([^`]+)`", line.split("|")[1]):
            registry.add(tok.strip())
registry.discard("")
declared = re.search(r"当前 (\d+) 个", design)
if declared and int(declared.group(1)) != len(registry):
    print(f"[FAIL] 注册表数量与文字不符：文字 {declared.group(1)}，表格 {len(registry)}")
    fails += 1
else:
    print(f"  PASS  注册表数量一致（{len(registry)} 个）")

used = set()
for req in re.findall(r"^\| `[A-Z0-9]+` \| ([^|]*)\||", sec, re.M):
    used.update(t.strip() for t in re.findall(r"`([^`]+)`", req))
unknown = sorted(used - registry)
if unknown:
    print(f"[FAIL] §14.7 引用了未登记来源：{unknown}")
    fails += 1
else:
    print("  PASS  判据来源全部已登记")

# b1-design 声明的 INFO 判据数必须与实际一致
import score as _sc
_m = re.search(r"当前 (\d+) 条 `INFO` 判据的映射", design)
_actual_info = sum(1 for c in _sc.CHECKS if c[0] in _sc.INFO)
if _m and int(_m.group(1)) != _actual_info:
    print(f"[FAIL] 设计声明 INFO {_m.group(1)} 条，实际 {_actual_info} 条")
    fails += 1
else:
    print(f"  PASS  INFO 判据数一致（{_actual_info} 条）")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] B1 §14.7 来源声明表校验通过")
