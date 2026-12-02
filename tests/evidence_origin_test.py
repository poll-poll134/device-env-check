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
import re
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


# 造一个 apk/out 下但**没有 buildinfo** 的文件，验证"未验证"分支
import tempfile as _tf
_out = os.path.join(ROOT, "apk", "out")
os.makedirs(_out, exist_ok=True)
_nb = os.path.join(_out, "test-no-buildinfo.apk")
with open(_nb, "wb") as f:
    f.write(b"dummy")
try:
    check("本仓库路径但无 buildinfo → 标注未验证", "未验证" in me.apk_origin(_nb))
finally:
    os.unlink(_nb)
check("外部路径判为外部 APK",
      "外部 APK" in me.apk_origin("/tmp/some-release.apk"))

# buildinfo 校验：哈希一致才认构建 commit
import json as _json, tempfile as _tmp, shutil as _sh
with _tmp.TemporaryDirectory() as d:
    apk = os.path.join(d, "app-release.apk")
    _sh.copy2(os.path.join(ROOT, "apk", "out", "app-release.apk"), apk) if os.path.exists(
        os.path.join(ROOT, "apk", "out", "app-release.apk")) else open(apk, "wb").write(b"x")
    import hashlib as _h
    sha = _h.sha256(open(apk, "rb").read()).hexdigest()
    _json.dump({"commit": "abcdef123456", "apk_sha256": sha}, open(apk + ".buildinfo", "w"))
    out = me.apk_origin(apk, sha)
    check("buildinfo 哈希一致 → 认构建 commit", "buildinfo 校验一致" in out and "abcdef123456" in out, out)
    out2 = me.apk_origin(apk, "0" * 64)
    check("buildinfo 哈希不符 → 不认构建 commit", "未验证" in out2 or "外部" in out2, out2)

src = open(os.path.join(ROOT, "scripts", "make_evidence.py"), encoding="utf-8").read()
check("证据模板含「APK 来源」行", "APK 来源" in src and "apk_origin" in src)

# 新证据（2026-12-02 起）必须带来源行；更早的证据不强制（历史文件不改写）
# 日期无关：>= 2026-12-02 的证据都必须带来源行（未来日期同样纳入）
CUTOFF = "2026-12-02"
recent = []
for p in sorted(glob.glob(os.path.join(ROOT, "docs", "evidence", "*.md"))):
    m = re.match(r"(\d{4}-\d{2}-\d{2})-", os.path.basename(p))
    if m and m.group(1) >= CUTOFF:
        recent.append(p)
check("存在 cutoff 之后的证据样本", bool(recent), str(len(recent)))
missing = []
for p in recent:
    text = open(p, encoding="utf-8").read()
    if "APK 来源" not in text:
        missing.append(os.path.basename(p))
check(f"{CUTOFF} 起（含未来日期）证据均标注 APK 来源", not missing, str(missing))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 证据 APK 来源标注门禁通过")
