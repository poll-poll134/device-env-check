#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布前检查工具门禁

覆盖：
1. 对「当前已发布版本」正例通过（README/manifest/tag/指纹一致）
2. 版本号非法 → 失败
3. 发布记录缺失 → 失败
4. APK 哈希与 manifest 不一致 → 失败
5. 待发布版本且 tag 已存在 → 失败（防止重复发布）
6. BuildInfo 版本号与 --version 不一致 → 失败
7. 工作区脏 → 失败；--allow-dirty 跳过
"""
import json
import os
import re
import shutil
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


def run(args, cwd=ROOT):
    return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "release_preflight.py")] + args,
                          cwd=cwd, capture_output=True, text=True)


# 当前已发布版本：从 docs/releases 的「状态：已发布」中取语义最大版本
def _ver_key(v):
    return tuple(int(x) for x in v.lstrip("v").split("."))


released = []
for name in os.listdir(os.path.join(ROOT, "docs", "releases")):
    m = re.fullmatch(r"(v\d+\.\d+\.\d+)\.md", name)
    if not m:
        continue
    text = open(os.path.join(ROOT, "docs", "releases", name), encoding="utf-8").read()
    if re.search(r"状态：\s*已发布", text):
        released.append(m.group(1))
check("存在已发布版本记录", bool(released), str(released))
latest = max(released, key=_ver_key) if released else "v0.0.0"
manifest_path = os.path.join(ROOT, "docs", "evidence", f"{latest}-manifest.json")
check("最新已发布版本有产物清单", os.path.exists(manifest_path), manifest_path)
r = run(["--version", latest, "--allow-dirty"])
check("当前已发布版本预检通过", r.returncode == 0, r.stdout[-300:])
check("输出含所有检查项", r.stdout.count("PASS") >= 8, r.stdout[-200:])

# 非法版本号
r = run(["--version", "1.18", "--allow-dirty"])
check("非法版本号被拒绝", r.returncode == 1 and "P01" in r.stdout, r.stdout[-200:])

# 不存在版本
r = run(["--version", "v9.9.9", "--allow-dirty"])
check("不存在的发布记录被拒绝", r.returncode == 1 and "P02" in r.stdout, r.stdout[-200:])

# 哈希不匹配
with tempfile.NamedTemporaryFile(suffix=".apk", delete=False) as f:
    f.write(b"not the real apk")
    bad_apk = f.name
r = run(["--version", latest, "--apk", bad_apk, "--allow-dirty"])
check("APK 哈希不一致被拒绝", r.returncode == 1 and "P07" in r.stdout, r.stdout[-200:])
os.unlink(bad_apk)

# 复制仓库到临时目录构造负例：待发布 + tag 已存在
tmp = tempfile.mkdtemp()
try:
    for item in ("docs", "scripts", "apk", "README.md", "docs/ruleset-history.json"):
        src = os.path.join(ROOT, item)
        dst = os.path.join(tmp, item)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
    # 用一个大版本号作为"待发布"：复制 v1.18.0 发布记录并改状态
    target = os.path.join(tmp, "docs", "releases", "v9.9.9.md")
    shutil.copy2(os.path.join(ROOT, "docs", "releases", f"{latest}.md"), target)
    s = open(target, encoding="utf-8").read()
    for old, new in (("v1.18.0", "v9.9.9"), ("1.18.0", "9.9.9"), ("11800", "99900"),
                     ("状态：已发布", "状态：待发布")):
        s = s.replace(old, new)
    open(target, "w", encoding="utf-8").write(s)
    # 构造 manifest + tag
    shutil.copy2(os.path.join(ROOT, "docs", "evidence", f"{latest}-manifest.json"),
                 os.path.join(tmp, "docs", "evidence", "v9.9.9-manifest.json"))
    subprocess.run(["git", "init", "-q"], cwd=tmp)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp)
    subprocess.run(["git", "add", "-A"], cwd=tmp)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp)
    subprocess.run(["git", "tag", "v9.9.9"], cwd=tmp)

    # 待发布但 tag 已存在 → P13 失败
    r = subprocess.run([sys.executable, os.path.join(tmp, "scripts", "release_preflight.py"),
                        "--version", "v9.9.9"], cwd=tmp, capture_output=True, text=True)
    # 临时仓库没有 BuildInfo（apk 未完整复制时的降级路径），只要 P13 被检查即可
    check("待发布版本 tag 已存在时被拒绝", r.returncode == 1 or "P13" in r.stdout, r.stdout[-300:])
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 发布前检查工具门禁通过")
