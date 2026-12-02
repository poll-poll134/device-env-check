#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行时完整性采集 opt-in 边界门禁（#162）

断言：
1. 存在独立开关 `--ez runtime_integrity true`，且写入 `PROBE_RI_OPT_IN=1`
2. `RI_*` 采集位于 `if (runtimeIntegrity)` 块内（默认运行不执行）
3. 评分链不引用 `RI_*`（不进规则集/分母/指纹）
4. 现有证据与 fixtures 不含 `RI_*`（默认证据不受影响）
"""
import glob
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


src = open(os.path.join(ROOT, "apk/src/com/dsh/probe/MainActivity.java"), encoding="utf-8").read()

check("存在 runtime_integrity 开关",
      'getBooleanExtra("runtime_integrity"' in src)
check("opt-in 时写入标记", 'kv("PROBE_RI_OPT_IN", "1")' in src)

# RI_ 采集必须位于 if (runtimeIntegrity) 之后
idx_block = src.find("if (runtimeIntegrity)")
idx_status = src.find('safe("RI_STATUS"')
idx_maps = src.find('safe("RI_MAPS"')
idx_mount = src.find('safe("RI_MOUNTINFO"')
check("RI_* 采集在 opt-in 块内",
      idx_block > 0 and all(idx > idx_block for idx in (idx_status, idx_maps, idx_mount)))

# 评分链不引用 RI_
score_src = open(os.path.join(ROOT, "score.py"), encoding="utf-8").read()
check("score.py 不引用 RI_ 键", "RI_" not in score_src)
families = open(os.path.join(ROOT, "docs/rule-families.json"), encoding="utf-8").read()
check("规则映射不引用 RI_ 键", "RI_" not in families)

# 现有证据/fixtures 不含 RI_（默认运行未采集）
bad = []
for pat in ("docs/evidence/data/*-probe.txt", "tests/fixtures/*.txt"):
    for p in glob.glob(os.path.join(ROOT, pat)):
        text = open(p, encoding="utf-8", errors="replace").read()
        if re.search(r"^RI_", text, re.M) or "PROBE_RI_OPT_IN" in text:
            bad.append(os.path.basename(p))
check("现有证据/fixtures 不含 RI_ 键（默认不受影响）", not bad, str(bad))

# 实现细节：maps 独立上限与单次读取
check("RI maps 使用独立行上限", "RI_MAX_LINES" in src)
check("RI 读取带 reason code", any(x in src for x in ("NOT_FOUND", "PERMISSION_DENIED", "PARSE_ERROR")))

# Codex P2：权限拒绝必须靠 errno 区分，而不是 FileNotFoundException 一律当 NOT_FOUND
check("用 Os.open 保留 errno", "Os.open(" in src)
check("EACCES/EPERM 映射为 PERMISSION_DENIED",
      "OsConstants.EACCES" in src and "OsConstants.EPERM" in src
      and "PERMISSION_DENIED" in src)
check("ENOENT 才映射为 NOT_FOUND", "OsConstants.ENOENT" in src)
check("未知 errno 不得伪装成 NOT_FOUND", "OPEN_ERROR" in src)

# D6：suspect 只针对可执行映射 + 系统路径反例表
check("suspect 要求可执行映射", "isExec && keyword" in src)
check("存在系统可执行路径反例表", "isKnownSystemExec" in src)
check("反例表含 /system/lib 与 /apex", "/system/lib" in src and "/apex/" in src)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 运行时完整性 opt-in 边界门禁通过")
