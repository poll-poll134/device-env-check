#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""历史发布记录审计：docs/releases/*.md ↔ docs/evidence/*-manifest.json。

离线核对（不发网络请求）：
1. 记录声明的 APK SHA-256 == manifest.apk_sha256
2. 记录声明的版本号 == manifest.probe_version
3. 记录声明的规则集版本/指纹 == manifest
4. manifest.git_commit 存在且不晚于该 release 的 tag（若 tag 存在）
5. 记录引用的证据文件存在

用法：
    python3 scripts/release_record_audit.py            # 全量
    python3 scripts/release_record_audit.py --json out
"""
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def has_tag(tag):
    return subprocess.run(["git", "-C", ROOT, "rev-parse", "--verify", "-q",
                           f"refs/tags/{tag}"], capture_output=True).returncode == 0


def git_ok(commit):
    return subprocess.run(["git", "-C", ROOT, "cat-file", "-e", commit],
                          capture_output=True).returncode == 0


def audit():
    issues, rows = [], []
    for rec in sorted(glob.glob(os.path.join(ROOT, "docs", "releases", "v*.md"))):
        ver = os.path.basename(rec)[:-3]
        text = open(rec, encoding="utf-8").read()
        row = {"version": ver, "record": os.path.relpath(rec, ROOT)}
        rows.append(row)

        m = re.search(r"APK SHA-256 \| `([0-9a-f]{64})`", text)
        man_path = os.path.join(ROOT, "docs", "evidence", f"{ver}-manifest.json")
        if not m:
            issues.append(f"{ver}: 记录缺少 APK SHA-256")
        if not os.path.exists(man_path):
            issues.append(f"{ver}: 缺少 manifest docs/evidence/{ver}-manifest.json")
            continue
        man = json.load(open(man_path, encoding="utf-8"))
        row["manifest"] = os.path.basename(man_path)
        if m and man.get("apk_sha256") != m.group(1):
            issues.append(f"{ver}: 记录哈希 ≠ manifest（{m.group(1)[:12]} vs {str(man.get('apk_sha256'))[:12]}）")
        if man.get("probe_version") != ver.lstrip("v"):
            issues.append(f"{ver}: manifest.probe_version={man.get('probe_version')} 与版本不一致")
        # 记录内部声明的版本（标题与状态行）
        declared = set(re.findall(r"v(\d+\.\d+\.\d+)", text))
        if declared and ver.lstrip("v") not in declared:
            issues.append(f"{ver}: 记录正文声明的版本 {sorted(declared)} 与文件名不一致")
        # 记录里的规则集行
        rs = re.search(r"规则集 \| ([0-9.]+) / `([0-9a-f]+)`", text)
        if rs:
            if rs.group(1) != man.get("ruleset_version") or rs.group(2) != man.get("ruleset_fingerprint"):
                issues.append(f"{ver}: 记录规则集 {rs.group(1)}/{rs.group(2)} ≠ manifest "
                              f"{man.get('ruleset_version')}/{man.get('ruleset_fingerprint')}")
        # git commit 存在性
        gc = man.get("git_commit")
        if gc and not git_ok(gc):
            issues.append(f"{ver}: manifest.git_commit {gc[:12]} 在仓库中不存在")
        # 已发布 tag 存在时：该 commit 必须是 tag 的祖先
        if gc and has_tag(ver):
            r = subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", gc, ver],
                               capture_output=True)
            if r.returncode != 0:
                issues.append(f"{ver}: manifest.git_commit 不是 tag {ver} 的祖先")
        # 记录引用的证据文件存在（反引号路径与 markdown 链接都支持）
        refs = set(re.findall(r"docs/evidence/[A-Za-z0-9._/-]+\.(?:md|json)", text))
        for link in sorted(refs):
            if not os.path.exists(os.path.join(ROOT, link)):
                issues.append(f"{ver}: 引用的证据文件不存在 {link}")
    return rows, issues


def main():
    rows, issues = audit()
    print(f"发布记录 {len(rows)} 份，问题 {len(issues)} 项")
    for i in issues:
        print(f"  - {i}")
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
        json.dump({"rows": rows, "issues": issues}, open(out, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(f"已写入 {out}")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
