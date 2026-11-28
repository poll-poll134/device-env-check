#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公开仓卫士：禁止真实设备标识以明文写回仓库（vsim 属性 / 位置数据）"""
import importlib.util
import os
import re
import subprocess
import sys

# 证据副本里 IMEI/IMSI 会写成 make_evidence 的合成值（保持可复算），
# 这些是受控占位，不属于明文真实标识；从生成器导入，避免两处维护。
_spec = importlib.util.spec_from_file_location(
    "make_evidence", os.path.join(os.path.dirname(__file__), "..", "scripts", "make_evidence.py"))
_me = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_me)
SYNTH_VALUES = {str(v) for v in _me.SYNTH.values()}

SKIP_PREFIX = ("tests/canary/",)
SKIP_FILES = {
    "tests/fixtures_privacy_allowlist.txt",   # 合成 canary 白名单
    "tests/evidence_mask_test.py",            # 脱敏单测中的合成输入
    "tests/plaintext_ident_test.py",          # 本文件自身含模式串
}
PATS = [
    re.compile(r"G_persist_radio_vsim_[A-Za-z0-9_.]*=[+0-9]{6,}"),
    re.compile(r"\[persist\.(?:radio\.vsim|sim)[^\]]*\]\s*:\s*\[[+0-9]{6,}\]"),
    re.compile(r"L_GPS_LAST=[-+]?\d+\.\d+,[-+]?\d+\.\d+"),
    re.compile(r"\[persist\.(?:radio\.vsim|sim)\.isim_impi\]: \[[^\]]*@"),
    re.compile(r"\[persist\.(?:radio\.vsim|sim)\.isim_ist\]: \[[0-9a-fA-F]{6,}\]"),
    re.compile(r"/Users/[A-Za-z0-9._-]+/"),
]

files = subprocess.run(["git", "ls-files", "-z"], capture_output=True).stdout.split(b"\x00")
bad = []
for fb in files:
    if not fb:
        continue
    f = fb.decode("utf-8", "replace")
    if f.startswith(SKIP_PREFIX) or f in SKIP_FILES:
        continue
    try:
        data = open(f, "rb").read()
    except OSError:
        continue
    if b"\x00" in data:
        continue
    for i, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        for p in PATS:
            m = p.search(line)
            if not m:
                continue
            # vsim 键值行：允许 make_evidence 的受控合成值（保持证据可复算）
            val = line.rsplit("=", 1)[-1].strip() if "=" in line else ""
            if any(val == v or val.startswith(v) for v in SYNTH_VALUES):
                break
            bad.append(f"{f}:{i}")
            break

if bad:
    print("[FAIL] 发现疑似真实设备标识明文（应写 ***REMOVED*** / <REDACTED_*> 占位）:")
    for b in bad[:20]:
        print("   ", b)
    print(f"[FAIL] 共 {len(bad)} 处")
    sys.exit(1)
print(f"[PASS] 未发现明文 vsim 标识/真实坐标（检查 {len([f for f in files if f])} 个跟踪文件）")
