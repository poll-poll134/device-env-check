#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仓库卫士：禁止把未解决的合并冲突标记提交进仓库"""
import subprocess
import sys

PATS = ("<<<<<<< ", "=======", ">>>>>>> ")
bad = []
files = subprocess.run(["git", "ls-files", "-z"], capture_output=True).stdout.split(b"\x00")
for fb in files:
    if not fb:
        continue
    f = fb.decode("utf-8", "replace")
    try:
        data = open(f, "rb").read()
    except OSError:
        continue
    if b"\x00" in data:
        continue
    for i, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        if line.startswith(PATS):
            bad.append(f"{f}:{i}")
if bad:
    print("[FAIL] 发现未解决的合并冲突标记:")
    for b in bad[:20]:
        print("   ", b)
    sys.exit(1)
print(f"[PASS] 未发现合并冲突标记（检查 {len([f for f in files if f])} 个跟踪文件）")
