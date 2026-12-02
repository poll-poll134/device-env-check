#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布前检查（release preflight）

背景：发布流程此前靠人工重复：构建 → 证据 → manifest → tag → Release → 回读 → 改 README。
其中出现过 README 哈希被批量替换误改、发布记录漏改状态、证据与 APK 不对应等问题。
本脚本把可机器校验的部分固化，发布前跑一次（或 CI 跑最新版本）即可提前暴露问题。

用法：
    python3 scripts/release_preflight.py --version v1.18.0 [--apk apk/out/app-release.apk]
    python3 scripts/release_preflight.py --version v1.18.0 --allow-dirty   # 仅排查

检查项：
  P01 版本号格式合法（vX.Y.Z）
  P02 发布记录 docs/releases/<version>.md 存在
  P03 发布记录「状态：已发布 / 待发布」合法
  P04 发布记录含版本号
  P05 证据产物清单 docs/evidence/<version>-manifest.json 存在
  P05b manifest.probe_version 与 --version 一致
  P06 提供 APK 时：APK 存在
  P07 提供 APK 时：manifest.apk_sha256 == 实际哈希
  P08 提供 APK 时：BuildInfo versionName 与版本一致
  P09 提供 APK 时：BuildInfo versionCode 与版本一致
  P10 已发布时：README 最新版本区指向该版本
  P11 已发布时：README APK SHA-256 == manifest
  P12 git 工作区干净（--allow-dirty 可跳过）
  P13 tag 状态（待发布→不应存在；已发布→应存在，仅提示）
  P14 manifest 规则指纹存在于 docs/ruleset-history.json
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0
warns = 0


def ok(cond, pid, msg):
    global fails
    if cond:
        print(f"  PASS  {pid}  {msg}")
    else:
        print(f"  FAIL  {pid}  {msg}")
        fails += 1


def warn(cond, pid, msg):
    global warns
    if cond:
        print(f"  PASS  {pid}  {msg}")
    else:
        print(f"  WARN  {pid}  {msg}")
        warns += 1


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, help="如 v1.18.0")
    ap.add_argument("--apk", help="待发布 APK 路径（可选，提供则校验哈希与版本）")
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args()
    ver = a.version
    print(f"== 发布前检查 {ver} ==")

    # P01
    m = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", ver)
    ok(bool(m), "P01", f"版本号格式 {ver}")
    if not m:
        print("\n[FAIL] 版本号非法，终止")
        return 1

    # P02/P03
    rel = os.path.join(ROOT, "docs", "releases", f"{ver}.md")
    ok(os.path.exists(rel), "P02", f"发布记录存在：docs/releases/{ver}.md")
    released = False
    if os.path.exists(rel):
        text = open(rel, encoding="utf-8").read()
        status = re.search(r"状态：\s*(\S+)", text)
        ok(bool(status) and status.group(1).startswith(("已发布", "待发布")),
           "P03", f"发布记录状态合法：{(status.group(1)[:8] if status else '缺失')}")
        released = bool(re.search(r"状态：\s*已发布", text))
        ok(ver in text, "P04", "发布记录标题/正文含版本号")

    # P05 manifest
    man_path = os.path.join(ROOT, "docs", "evidence", f"{ver}-manifest.json")
    man = None
    ok(os.path.exists(man_path), "P05", f"产物清单存在：docs/evidence/{ver}-manifest.json")
    if os.path.exists(man_path):
        man = json.load(open(man_path, encoding="utf-8"))

    if man:
        ok(man.get("probe_version") == ver.lstrip("v"), "P05b",
           f"manifest.probe_version == {ver.lstrip('v')}（实际 {man.get('probe_version')}）")

    if a.apk:
        ok(os.path.exists(a.apk), "P06", f"APK 存在：{a.apk}")
        if os.path.exists(a.apk) and man:
            actual = sha256(a.apk)
            ok(actual == man.get("apk_sha256"), "P07",
               f"APK 哈希 == manifest（{actual[:16]}…）")
        # BuildInfo
        bi = os.path.join(ROOT, "apk", "src", "com", "dsh", "probe", "BuildInfo.kt")
        if os.path.exists(bi):
            src = open(bi, encoding="utf-8").read()
            name = re.search(r'APK_VERSION_NAME\s*=\s*"([^"]+)"', src)
            code = re.search(r"APK_VERSION_CODE\s*=\s*(\d+)", src)
            want_code = m.group(1) + m.group(2).zfill(2) + m.group(3).zfill(2)
            ok(name and name.group(1) == ver.lstrip("v"), "P08",
               f"BuildInfo versionName == {ver.lstrip('v')}（实际 {name.group(1) if name else '?'}）")
            ok(code and code.group(1) == want_code, "P09",
               f"BuildInfo versionCode == {want_code}（实际 {code.group(1) if code else '?'}）")

    # P10 README（仅已发布状态要求指向该版本）
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    if released:
        ok(re.search(rf"\*\*{re.escape(ver)}\*\*", readme), "P10",
           f"README 最新版本区指向 {ver}")
        if man:
            ok(man.get("apk_sha256") in readme, "P11",
               "README APK SHA-256 == manifest")
    else:
        warn(True, "P10", f"发布记录为「待发布」，README 暂不要求指向 {ver}")

    # P12 clean tree
    if a.allow_dirty:
        print("  SKIP  P12  工作区干净（--allow-dirty）")
    else:
        out = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                             capture_output=True, text=True).stdout
        ok(not out.strip(), "P12", "工作区干净" + ("" if not out.strip() else f"：{out.splitlines()[:3]}"))

    # P13 tag 状态（发布前不应存在；已发布后应存在）
    local = subprocess.run(["git", "tag", "-l", ver], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    remote = subprocess.run(["git", "ls-remote", "--tags", "origin", ver],
                            cwd=ROOT, capture_output=True, text=True).stdout.strip()
    has_tag = bool(local) or bool(remote)
    if released:
        warn(has_tag, "P13", f"已发布版本 tag 存在（本地={bool(local)} 远端={bool(remote)}）")
    else:
        ok(not has_tag, "P13", "待发布版本 tag 尚未存在")

    # P14 规则指纹在历史表中
    if man:
        history = os.path.join(ROOT, "docs", "ruleset-history.json")
        known = set()
        if os.path.exists(history):
            known = {r.get("fingerprint") for r in json.load(open(history, encoding="utf-8"))["rulesets"]}
        fp = man.get("ruleset_fingerprint") or man.get("fingerprint")
        ok(fp in known if fp else False, "P14",
           f"manifest 指纹在 ruleset-history 中（{fp}）")

    print()
    if fails:
        print(f"[FAIL] {fails} 项发布前检查未通过")
        return 1
    print(f"[PASS] 发布前检查通过（{warns} 条提示）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
