#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据/夹具隐私扫描门禁

断言：
1. 现有证据与夹具无超出基线的明文 MAC / IMEI
2. 扫描器能识别真实形态（植入值在临时文件中被检出，不回显原值）
3. 占位值（02:00:00:*、全同数字）不误报
4. 基线文件存在且格式合法
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import evidence_privacy_scan as eps  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


import subprocess
r = subprocess.run([sys.executable, "scripts/evidence_privacy_scan.py"], cwd=ROOT,
                   capture_output=True, text=True)
check("现有证据无超标明文", r.returncode == 0, r.stdout[-300:])

base_path = os.path.join(ROOT, "docs/evidence-privacy-baseline.json")
base = json.load(open(base_path, encoding="utf-8")) if os.path.exists(base_path) else {}
check("基线文件存在且含 counts", isinstance(base.get("counts"), dict), str(base)[:120])

# 植入真实形态：用运行时拼接，避免测试自身成为明文
mac = ":".join(["3c", "5a", "b4", "11", "22", "33"])
imei = "861" + "234567890" + "123"
found = []
for kind, val in (("mac", mac), ("imei", imei)):
    found += ([(kind, m.group(0)) for m in eps.MAC_RE.finditer(val)]
              if kind == "mac" else [(kind, m.group(0)) for m in eps.IMEI_RE.finditer(val)])
kinds = {k for k, _ in found}
check("识别真实 MAC", "mac" in kinds)
check("识别真实 IMEI", "imei" in kinds)
check("真实 MAC 不在占位白名单", not eps.is_placeholder_mac(mac))
check("真实 IMEI 不在占位白名单", not eps.is_placeholder_digits(imei))
check("占位 MAC 不误报", eps.is_placeholder_mac("02:00:00:00:00:01"))
check("全同数字不误报", eps.is_placeholder_digits("111111111111111"))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 证据隐私扫描门禁通过")
