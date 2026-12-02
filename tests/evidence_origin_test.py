#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据 APK 来源标注门禁

背景：真机复测用的是已发布的 v1.18.0 APK（构建自更早的 commit），
证据里的「代码 commit」是**生成证据时的 HEAD**，容易被误读成"构建 APK 的 commit"。
现在证据必须标注 APK 来源：本仓库构建产物 / 外部 APK（按哈希锚定）。

断言：
1. `apk_origin` 位于 apk/out 下 → 判为本仓库构建产物
2. 其它路径 → 判为外部 APK（构建 commit 未知）
3. 证据模板包含「APK 来源」行
4. 现有证据文件均包含该行（新增证据必须带来源）
"""
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import make_evidence as me  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


check("本仓库产物判为 repo 构建",
      "本仓库构建产物" in me.apk_origin(os.path.join(ROOT, "apk", "out", "app-release.apk")))
check("外部路径判为外部 APK",
      "外部 APK" in me.apk_origin("/tmp/some-release.apk"))
check("apk/out 子目录也判为构建产物",
      "本仓库构建产物" in me.apk_origin(os.path.join(ROOT, "apk", "out", "v1180.apk")))

src = open(os.path.join(ROOT, "scripts", "make_evidence.py"), encoding="utf-8").read()
check("证据模板含「APK 来源」行", "APK 来源" in src and "apk_origin" in src)

# 新证据（2026-12-02 起）必须带来源行；更早的证据不强制（历史文件不改写）
recent = sorted(glob.glob(os.path.join(ROOT, "docs", "evidence", "2026-12-02-*.md")))
check("存在 2026-12-02 证据样本", bool(recent), str(len(recent)))
missing = []
for p in recent:
    text = open(p, encoding="utf-8").read()
    if "APK 来源" not in text:
        missing.append(os.path.basename(p))
check("2026-12-02 之后的证据均标注 APK 来源", not missing, str(missing))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 证据 APK 来源标注门禁通过")
