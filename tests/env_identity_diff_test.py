#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境身份对比工具门禁

断言：
1. 同一文件自比 → 身份一致
2. 12-02 vs 12-03 云机样本 → 检出 5 项变化（相机/振动器/feature/NikGapps）
3. 构建身份（B_FINGERPRINT）未变（证明不是整机重建）
4. 支持 --json
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


OLD = os.path.join(ROOT, "docs/evidence/data/v1180-cloud-3878-1202-probe.txt")
NEW = os.path.join(ROOT, "docs/evidence/data/v1190-cloud-3878-1203-probe.txt")

r = subprocess.run([sys.executable, "scripts/env_identity_diff.py", OLD, OLD],
                   cwd=ROOT, capture_output=True, text=True)
check("自比一致", r.returncode == 0 and "身份字段一致" in r.stdout, r.stdout[-200:])

with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "diff.json")
    r = subprocess.run([sys.executable, "scripts/env_identity_diff.py", OLD, NEW, "--json", js],
                       cwd=ROOT, capture_output=True, text=True)
    check("跨日对比可运行", r.returncode == 0, r.stderr[-200:])
    data = json.load(open(js, encoding="utf-8")) if os.path.exists(js) else {}
    keys = {c["key"] for c in data.get("changed", [])}
    check("检出 5 项变化", len(keys) == 5, str(sorted(keys)))
    check("检出相机 profile 变化", "CAM_IDS" in keys)
    check("检出振动器变化", "V_HAS_VIBRATOR" in keys)
    check("检出 NikGapps 变化", "F_PERMS_NIKGAPPS" in keys)
    check("结论为环境已变化", data.get("same_environment") is False)
    # 构建身份未变：不是整机重建
    check("构建指纹未变", "B_FINGERPRINT" not in keys)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 环境身份对比门禁通过")
