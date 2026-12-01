#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仓库明文标识扫描：跟踪文件里不得出现未脱敏的 IMEI/IMSI 级数字串

规则：独立的 14~16 位数字串视为设备标识候选，必须属于合成值白名单。
掩码（含 *）、archive/、证据数据（已有 evidence_check）除外。
"""
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SYNTHETIC = {"***REMOVED***", "310150123456789", "89860012345678901234",
             "***REMOVED***", "0123456789abcdef", "CANARYOAID0123456789"}
SKIP_PREFIX = ("archive/", "docs/evidence/data/", "tests/fixtures/", "tests/canary/")
TEXT_EXT = (".md", ".txt", ".kt", ".java", ".py", ".sh", ".json", ".yml", ".yaml")

# 必须用 -z：默认配置下 git 会给非 ASCII 文件名加引号并转义，
# 导致中文文件名无法通过后缀判断而被跳过（CI 环境即默认配置）
out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT,
                     capture_output=True, text=True).stdout
files = [f for f in out.split("\0") if f]
pattern = re.compile(r"(?<!\d)(\d{14,16})(?!\d)")
# SHA-256/SHA-1 等长十六进制摘要里可能恰好出现 14~16 位连续数字（如 APK 哈希），
# 这是校验值而不是设备标识；仅当整个 token 是 >=32 位的十六进制串时跳过。
HEX_TOKEN = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32,}(?![0-9a-fA-F])")
fails = 0
for rel in files:
    if not rel.endswith(TEXT_EXT) or rel.startswith(SKIP_PREFIX):
        continue
    path = os.path.join(ROOT, rel)
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except Exception:
        continue
    for ln, line in enumerate(lines, 1):
        hex_spans = [(h.start(), h.end()) for h in HEX_TOKEN.finditer(line)]
        for m in pattern.finditer(line):
            # 位于 SHA-256 等十六进制摘要内部的数字串是校验值，不是设备标识
            if any(a <= m.start() and m.end() <= b for a, b in hex_spans):
                continue
            # 只在该数字串本身处于掩码上下文时跳过，而不是整行有 * 就跳过
            around = line[max(0, m.start() - 16):m.end() + 16]
            # 全同数字串是 mask.py 的等长占位（如 999999999999999），不是真实标识
            if (m.group(1) in SYNTHETIC or "*" in around
                    or re.fullmatch(r"(\d)\1+", m.group(1))):
                continue
            masked = m.group(1)[:4] + "*********" + m.group(1)[-2:]
            print(f"  [FAIL] {rel}:{ln} 疑似明文标识 {masked}")
            fails += 1

if fails:
    print(f"[FAIL] {fails} 处疑似明文设备标识")
    sys.exit(1)
print("[PASS] 跟踪文件中无未脱敏的长数字标识")
