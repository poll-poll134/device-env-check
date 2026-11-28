#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""报告元数据覆盖：每条判据都必须在 redblue_doc.META 中有修复建议

背景：H09（传感器 vendor 全部相同）缺少 META 条目，导致在 Redmi K30 云机
（H09 命中）上 report_doc.py 抛 KeyError、报告静默缺失、一致性校验被跳过。
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
code = (
    "import score, redblue_doc;"
    "ids=[c[0] for c in score.CHECKS];"
    "print('|'.join(ids));"
    "print('|'.join(redblue_doc.META.keys()))"
)
r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
if r.returncode != 0:
    print("[FAIL] 无法导入 score / redblue_doc")
    print(r.stderr[-300:])
    sys.exit(1)
ids_line, meta_line = r.stdout.strip().splitlines()[:2]
ids = [i for i in ids_line.split("|") if i]
meta = [m for m in meta_line.split("|") if m]
fails = 0
missing = [i for i in ids if i not in meta]
extra = [m for m in meta if m not in ids]
if missing:
    print(f"  [FAIL] 以下判据缺少 META 条目：{missing}")
    fails += 1
else:
    print(f"  PASS  META 覆盖全部 {len(ids)} 条判据")
if extra:
    print(f"  [FAIL] META 含未知判据：{extra}")
    fails += 1
else:
    print("  PASS  META 无多余条目")
print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 报告元数据覆盖校验通过")
