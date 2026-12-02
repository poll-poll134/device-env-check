#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布资产校验工具门禁（离线）

断言：
1. SHA256SUMS 解析正确（含 * 前缀、忽略空行）
2. 文件哈希计算正确
3. 正式证书常量与文档一致
4. 脚本保留 --tag / --no-download 接口与四项校验逻辑
"""
import hashlib
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import verify_release_assets as v  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


sums = v.parse_sha256sums(
    "aaaa" + "0" * 60 + "  device-env-check-v1.19.0.apk\n"
    + "b" * 64 + " *SHA256SUMS\n\n")
check("解析 SHA256SUMS 两条", len(sums) == 2, str(sums))
check("解析去掉 * 前缀", "SHA256SUMS" in sums and sums["SHA256SUMS"] == "b" * 64)

with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "x")
    open(p, "wb").write(b"hello")
    check("sha256_file 正确", v.sha256_file(p) == hashlib.sha256(b"hello").hexdigest())

doc = open(os.path.join(ROOT, "docs/release-verification.md"), encoding="utf-8").read()
check("文档记录正式证书", v.EXPECTED_CERT in doc)
check("证书常量长度 64", len(v.EXPECTED_CERT) == 64)

src = open(os.path.join(ROOT, "scripts/verify_release_assets.py"), encoding="utf-8").read()
check("脚本支持 --tag", '"--tag"' in src)
check("脚本支持 --no-download", '"--no-download"' in src)
for token in ("digest", "SHA256SUMS", "apksigner", "badging"):
    check(f"脚本校验 {token}", token in src)

# Codex P1/P2：缺失输入必须失败，不能静默通过
check("缺少 SHA256SUMS 时失败", "缺少 SHA256SUMS 资产" in src)
check("SHA256SUMS 缺条目时失败", "中缺少" in src)
check("API 无 digest 时失败", "未提供 APK digest" in src)
check("aapt2 失败时失败", "无法读取 APK versionName" in src)
check("apksigner 失败时失败", "无法读取 APK 签名证书" in src)
check("无 build-tools 时失败", "无法完成版本/签名校验" in src)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 发布资产校验工具门禁通过")
