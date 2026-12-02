#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据变体判定门禁

背景：`make_evidence.py` 曾用文件名是否含 "release" 判断变体，
导致正式签名 APK（复制为 v1180b.apk）的复测记录写着「开发构建，使用本机 debug 证书」。
本测试锁定：
1. 代码不得再按文件名判断变体
2. detect_variant 对正式签名 APK 返回 release（文件改名后仍正确）
3. 变体判定依据是 apk/verify_apk.sh 的 release 校验，而不是路径
"""
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


src = open(os.path.join(ROOT, "scripts", "make_evidence.py"), encoding="utf-8").read()
check("不再按文件名判断变体",
      '"release" in os.path.basename' not in src and "'release' in os.path.basename" not in src)
check("存在 detect_variant 且调用 verify_apk.sh",
      "def detect_variant" in src and '"apk/verify_apk.sh", apk, "release"' in src)
check("支持 --variant 显式指定", "--variant" in src and "auto" in src)

apk = os.path.join(ROOT, "apk", "out", "app-release.apk")
if os.path.exists(apk):
    import make_evidence as me
    with tempfile.TemporaryDirectory() as d:
        plain = os.path.join(d, "no-variant-hint.apk")
        shutil.copy2(apk, plain)
        check("正式签名 APK 改名后仍判定为 release",
              me.detect_variant(plain) == "release", me.detect_variant(plain))
else:
    print("  SKIP  本机无构建产物 apk/out/app-release.apk（CI 环境不构建），跳过实测判定")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 证据变体判定门禁通过")
