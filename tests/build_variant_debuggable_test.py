#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建变体门禁：dev 必须可调试、release 必须不可调试（#162 C 反例支撑）

断言（静态 + 若存在构建产物则实测）：
1. build_apk.sh 仅为 dev 变体传 --debug-mode，release 不带
2. 若 apk/out/app-dev.apk 存在：aapt2 badging 显示 application-debuggable
3. 若 apk/out/app-release.apk 存在：不得显示 application-debuggable
"""
import os
import subprocess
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


sh = open(os.path.join(ROOT, "build_apk.sh"), encoding="utf-8").read()
check("仅 dev 变体传 --debug-mode",
      '[ "$VARIANT" = "dev" ] && AAPT_DEBUG="--debug-mode"' in sh)
check("aapt2 link 使用 $AAPT_DEBUG", "--target-sdk-version 34 $AAPT_DEBUG" in sh)

va = open(os.path.join(ROOT, "apk", "verify_apk.sh"), encoding="utf-8").read()
check("verify 对 release 仍要求非 debuggable",
      '[ "$VARIANT" = "release" ]' in va and "非 debuggable" in va)
check("verify 对 dev 允许 debuggable",
      "开发构建允许 debuggable" in va)

sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or \
      os.path.expanduser("~/Library/Android/sdk")
bt = None
try:
    cands = sorted(os.path.join(sdk, "build-tools", x)
                   for x in os.listdir(os.path.join(sdk, "build-tools")))
    bt = cands[-1] if cands else None
except Exception:
    bt = None
aapt2 = os.path.join(bt, "aapt2") if bt else None

if aapt2 and os.path.exists(aapt2):
    def debuggable(apk):
        if not os.path.exists(apk):
            return None
        out = subprocess.run([aapt2, "dump", "badging", apk],
                             capture_output=True, text=True).stdout
        return "application-debuggable" in out

    dev = debuggable(os.path.join(ROOT, "apk", "out", "app-dev.apk"))
    rel = debuggable(os.path.join(ROOT, "apk", "out", "app-release.apk"))
    if dev is None:
        print("  SKIP  无 app-dev.apk（未做 dev 构建）")
    else:
        check("dev 构建标记 debuggable", dev is True)
    if rel is None:
        print("  SKIP  无 app-release.apk（未做 release 构建）")
    else:
        check("release 构建不标记 debuggable", rel is False)
else:
    print("  SKIP  找不到 aapt2（无 SDK）")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 构建变体门禁通过")
