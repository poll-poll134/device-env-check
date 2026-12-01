#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档中的脚本/文件引用一致性

扫描 README 与 docs/*.md 里反引号包裹的文件名（.py/.sh/.kt/.java/.json/.apk/.txt/.md），
要求：路径存在，或同名文件在仓库中存在（允许简写）；跨 PR 引用单独白名单。

背景：README 曾把 `build_apk.sh` 写成 `build_apk.py`；也曾让用户
`adb install DeviceCheck.apk`（仓库里并无该文件）。文档指错文件名会让读者直接执行失败。
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGETS = [os.path.join(ROOT, "README.md")] + sorted(
    os.path.join(ROOT, "docs", f) for f in os.listdir(os.path.join(ROOT, "docs"))
    if f.endswith(".md")) + sorted(
    # 根目录其它 md（如对照说明）也纳入：曾引用已删除的截图而无人发现
    os.path.join(ROOT, f) for f in os.listdir(ROOT)
    if f.endswith(".md") and f != "README.md")

# 仓库中**已跟踪**文件名（用于允许"简写"引用）。
# 只统计 git 跟踪的文件：否则本地未跟踪的产物会让检查通过、而 CI 干净克隆里却失败。
basenames = set()
tracked_paths = set()
try:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    tracked_paths = {p for p in out.split("\0") if p}
    basenames = {os.path.basename(p) for p in tracked_paths}
except (OSError, subprocess.CalledProcessError):
    for dirpath, _dirnames, filenames in os.walk(ROOT):
        if "/.git" in dirpath or "/out" in dirpath:
            continue
        rel = os.path.relpath(dirpath, ROOT)
        for f in filenames:
            tracked_paths.add(os.path.normpath(os.path.join(rel, f)))
            basenames.add(f)

# 生成产物或跨 PR 引用（当前分支不存在的文件）
ALLOW = {
    "score-zero.json",      # 运行期生成
    "probe-zero.txt",       # 运行期生成
    "docs/b1-design.md",    # 由 PR #37 引入
    "docs/sources.json",    # B1 设计中的未来产物（来源注册表）
    "sources.json",         # 同上（文档中的简写）
    "scripts/check_all.sh", # 由 PR #40 引入
    "jni/rawprobe.c",       # 路径写法见 README 上下文
    "app-release.apk",            # build_apk.sh 生成，不随仓库分发
    "app-dev.apk",                # 同上（dev 变体）
    "apk/out/app-release.apk",    # 同上（带目录写法）
    "apk/out/app-dev.apk",        # 同上
    "docs/platform-aliases.json",  # B2 设计中的未来产物（平台别名表）
    "scripts/artifact_manifest.py",  # 在 b3 设计分支先出现（实现后仍被引用）
    "manifest.json",                 # b3 设计中的示例输出路径
    "baselines/registry.json",       # b3 设计中的未来产物（基线注册表）
    "platform-aliases.json",       # 同上（简写）
    "01-report.md",               # App 导出交付包内文件（设备端生成）
    "02-raw-data.txt",            # 同上
    "03-summary.txt",             # 同上
}

PATH_RE = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|sh|kt|java|json|apk|txt|md))`")

fails = 0
checked = 0
for path in TARGETS:
    if not os.path.exists(path):
        continue
    text = open(path, encoding="utf-8").read()
    for m in PATH_RE.finditer(text):
        ref = m.group(1)
        if ref in ALLOW or ref.startswith(("http", "/")):
            continue
        checked += 1
        # 只认已跟踪文件：本地未跟踪产物不应让检查通过（CI 干净克隆里会失败）
        if os.path.normpath(ref) in tracked_paths:
            continue
        if os.path.basename(ref) in basenames:
            continue
        print(f"  [FAIL] {os.path.relpath(path, ROOT)}: 引用了不存在的文件 {ref}")
        fails += 1

# 相对链接与图片（markdown 语法 `[text](path)` / `![alt](path)`）必须指向仓库内已跟踪文件。
# 背景：#43 删除过一张截图，若文档仍引用它，读者会点到 404。
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
links_checked = 0
for path in TARGETS:
    if not os.path.exists(path):
        continue
    text = open(path, encoding="utf-8").read()
    for m in LINK_RE.finditer(text):
        ref = m.group(1)
        if ref.startswith(("http", "mailto:", "data:", "#")):
            continue
        ref = ref.split("#")[0]
        if not ref:
            continue
        target = os.path.normpath(os.path.join(os.path.dirname(path), ref))
        rel = os.path.relpath(target, ROOT)
        links_checked += 1
        if rel in tracked_paths:
            continue
        print(f"  [FAIL] {os.path.relpath(path, ROOT)}: 链接指向不存在的文件 {ref}")
        fails += 1

# 图片引用（反引号路径或 markdown 图片语法）：必须指向仓库内存在的文件。
# 背景：#43 删除过一张截图，文档仍引用它但没人发现（原检查只看 .py/.sh/.kt 等代码文件）。
IMG_RE = re.compile(r"`([^`]+\.(?:png|jpg|jpeg|webp))`")
MD_IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+\.(?:png|jpg|jpeg|webp))\)")
images_checked = 0
for path in TARGETS:
    if not os.path.exists(path):
        continue
    text = open(path, encoding="utf-8").read()
    for rx in (IMG_RE, MD_IMG_RE):
        for m in rx.finditer(text):
            ref = m.group(1)
            if ref.startswith(("http", "/")):
                continue
            images_checked += 1
            # 相对文档目录解析（docs/guide.md 里的 images/a.png 相对 docs/）；
            # 反引号形式常写仓库根相对路径，两种都接受（Codex P2）
            doc_rel = os.path.normpath(os.path.join(os.path.dirname(path), ref))
            root_rel = os.path.normpath(ref)
            if (doc_rel in tracked_paths or root_rel in tracked_paths
                    or os.path.exists(doc_rel) or os.path.exists(os.path.join(ROOT, ref))):
                continue
            print(f"  [FAIL] {os.path.relpath(path, ROOT)}: 图片不存在 {ref}")
            fails += 1

if fails:
    print(f"[FAIL] {fails} 处文档引用问题（检查 {checked} 个代码引用 + {links_checked} 个链接）")
    sys.exit(1)
print(f"[PASS] 文档中的 {checked} 个代码引用 + {links_checked} 个相对链接 + {images_checked} 个图片引用均有效")
