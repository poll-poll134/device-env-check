#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布资产校验：下载并核对 GitHub Release 的 APK 哈希、SHA256SUMS、签名证书与版本号。

用途：发布后/审计时的供应链核对，也用于确认客户现场使用的 APK 与发布资产一致。
默认只读网络与临时目录，不改仓库。

用法：
    python3 scripts/verify_release_assets.py                 # 校验最近 3 个 release
    python3 scripts/verify_release_assets.py --tag v1.19.0   # 校验指定 tag
    python3 scripts/verify_release_assets.py --no-download   # 只核对 API digest 与 SHA256SUMS 内容

依赖：gh CLI（或设置 GITHUB_TOKEN）、Android build-tools 的 aapt2/apksigner。
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "poll-poll134/device-env-check"
# 正式签名证书 SHA-256（见 docs/release-verification.md）
EXPECTED_CERT = "607129b4bbf820800f37ed8c5938664fee83f0722bb988129cb0c0f91cb41495"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_sha256sums(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r"([0-9a-f]{64})\s+\*?(\S+)$", line.strip())
        if m:
            out[m.group(2)] = m.group(1)
    return out


def gh_api(path):
    if os.environ.get("GITHUB_TOKEN") and not _has_gh():
        req = urllib.request.Request("https://api.github.com" + path,
                                     headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                                              "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"[FAIL] gh api {path}: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout)


def _has_gh():
    return subprocess.run(["which", "gh"], capture_output=True).returncode == 0


def find_build_tools():
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or \
        os.path.expanduser("~/Library/Android/sdk")
    try:
        cands = sorted(os.path.join(sdk, "build-tools", x) for x in os.listdir(os.path.join(sdk, "build-tools")))
        return cands[-1] if cands else None
    except Exception:
        return None


def apk_version(apk, bt):
    aapt2 = os.path.join(bt, "aapt2")
    r = subprocess.run([aapt2, "dump", "badging", apk], capture_output=True, text=True)
    m = re.search(r"versionName='([^']+)'", r.stdout)
    return m.group(1) if m else None


def apk_cert(apk, bt):
    r = subprocess.run([os.path.join(bt, "apksigner"), "verify", "--print-certs", apk],
                       capture_output=True, text=True)
    m = re.search(r"certificate SHA-256 digest: ([0-9a-f]{64})", r.stdout)
    return m.group(1) if m else None


def verify_tag(tag, download=True):
    rel = gh_api(f"/repos/{REPO}/releases/tags/{tag}")
    assets = {a["name"]: a for a in rel.get("assets", [])}
    apk_name = next((n for n in assets if n.endswith(".apk")), None)
    if not apk_name:
        return {"tag": tag, "ok": False, "errors": ["没有 APK 资产"]}
    errors, notes = [], []

    # 1) API digest 与 SHA256SUMS 一致性
    api_digest = (assets[apk_name].get("digest") or "").removeprefix("sha256:")
    sums_text = ""
    if "SHA256SUMS" in assets:
        url = assets["SHA256SUMS"].get("browser_download_url")
        with urllib.request.urlopen(url, timeout=30) as r:
            sums_text = r.read().decode()
    sums = parse_sha256sums(sums_text)
    if "SHA256SUMS" not in assets:
        errors.append("release 缺少 SHA256SUMS 资产，无法交叉校验")
    elif not sums.get(apk_name):
        errors.append(f"SHA256SUMS 中缺少 {apk_name} 的条目")
    if not api_digest:
        errors.append("GitHub API 未提供 APK digest，无法校验")
    elif sums.get(apk_name) and sums[apk_name] != api_digest:
        errors.append(f"SHA256SUMS 与 API digest 不一致：{sums.get(apk_name)} vs {api_digest}")

    # 2) 下载并核对
    actual, version, cert = None, None, None
    if download:
        bt = find_build_tools()
        with tempfile.TemporaryDirectory() as d:
            apk = os.path.join(d, apk_name)
            url = assets[apk_name]["browser_download_url"]
            req = urllib.request.Request(url, headers={"User-Agent": "dsh-verify"})
            with urllib.request.urlopen(req, timeout=120) as r, open(apk, "wb") as f:
                f.write(r.read())
            actual = sha256_file(apk)
            if api_digest and actual != api_digest:
                errors.append(f"下载文件哈希与 API digest 不一致：{actual} vs {api_digest}")
            if sums.get(apk_name) and actual != sums[apk_name]:
                errors.append(f"下载文件哈希与 SHA256SUMS 不一致：{actual} vs {sums[apk_name]}")
            if bt:
                version = apk_version(apk, bt)
                cert = apk_cert(apk, bt)
                # P1：工具失败时返回 None 必须视为失败，不能静默通过
                if not version:
                    errors.append("无法读取 APK versionName（aapt2 失败）")
                elif tag.lstrip("v") != version:
                    errors.append(f"APK versionName={version} 与 tag {tag} 不一致")
                if not cert:
                    errors.append("无法读取 APK 签名证书（apksigner 失败）")
                elif cert != EXPECTED_CERT:
                    errors.append(f"签名证书不是正式证书：{cert}")
            else:
                errors.append("找不到 Android build-tools，无法完成版本/签名校验")

    return {"tag": tag, "apk": apk_name, "api_digest": api_digest, "actual": actual,
            "version": version, "cert": cert, "ok": not errors, "errors": errors, "notes": notes}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", action="append")
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args()
    tags = a.tag
    if not tags:
        rels = gh_api(f"/repos/{REPO}/releases?per_page=3")
        tags = [r["tag_name"] for r in rels]
    fails = 0
    for tag in tags:
        r = verify_tag(tag, download=not a.no_download)
        print(f"== {r['tag']} ({r.get('apk')})")
        print(f"   版本: {r.get('version')}  证书: {(r.get('cert') or '')[:16]}…  "
              f"digest: {(r.get('api_digest') or '')[:16]}…")
        for n in r.get("notes", []):
            print(f"   INFO  {n}")
        for e in r.get("errors", []):
            print(f"   FAIL  {e}")
        print(f"   {'[PASS]' if r['ok'] else '[FAIL]'}")
        fails += 0 if r["ok"] else 1
    print()
    if fails:
        print(f"[FAIL] {fails} 个 release 未通过")
        return 1
    print("[PASS] 发布资产校验通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
