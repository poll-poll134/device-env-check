#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交付包内部工程信息扫描（#89）

扫描**最终交付内容**（App 导出的 01-report.md / 02-raw-data.txt / 03-summary.txt），
禁止内部研发追踪信息泄漏给使用者：

禁用项：
- Issue/PR 编号引用（`#42`、`Issue #12`、`PR #34`）
- GitHub issues/pull 链接、CI run URL、commit SHA
- 内部阶段/研发状态词汇（按显式词表）
- HTML 数值实体（`&#42;` 会被纯文本阅读误认成 `#42`）

保留项（不得误报）：
- ARM 内联汇编 `svc #0`
- C/C++ `#include`
- Markdown 标题 `##`
- 产品检测项 ID（I04/H01/…）、Android API/属性/路径
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- 禁用模式 ----
FORBIDDEN = [
    (re.compile(r"(?<![\w&])#\d{1,4}\b"), "Issue/PR 编号引用"),
    (re.compile(r"\b(?:Issue|issue|PR|pull request)\s*#\d+"), "Issue/PR 编号引用"),
    (re.compile(r"https?://github\.com/[^\s)]*"), "GitHub 内部链接"),
    (re.compile(r"https?://[^\s)]*actions/runs/\d+"), "CI run 链接"),
    (re.compile(r"\b[0-9a-f]{40}\b"), "commit SHA"),
    (re.compile(r"&#\d+;"), "HTML 数值实体（易被读成 #42 类编号）"),
]
# 内部研发状态词汇（仅在交付包中出现即视为泄漏）
INTERNAL_VOCAB = [
    "P0 阻断", "发布阻断", "待合并", "已合并到 master", "CI 全绿", "Codex review",
    "PR #", "Issue #", "backlog", "Phase 0", "Phase 1", "回归门禁",
]
# ---- 允许项（正例，扫描时先剔除再判断） ----
ALLOW_EXAMPLES = [
    "svc #0",          # ARM 内联汇编
    "#include",        # C 预处理
    "## 结论",         # Markdown 标题
    "### I04",         # 章节 + 检测项 ID
    "ro.product.model", "Settings.Secure.getString", "/proc/cpuinfo",
]


def scan_text(name, text, fails):
    # 去掉允许项后再扫
    cleaned = text
    for ok in ALLOW_EXAMPLES:
        cleaned = cleaned.replace(ok, "")
    for pat, why in FORBIDDEN:
        for m in pat.finditer(cleaned):
            line_no = cleaned[:m.start()].count("\n") + 1
            fails.append(f"{name}:{line_no} {why} -> {m.group(0)[:40]}")
    for word in INTERNAL_VOCAB:
        if word in cleaned:
            fails.append(f"{name} 内部词汇 -> {word}")


def scan_dir(root, fails):
    for dirpath, _, files in os.walk(root):
        for fn in sorted(files):
            if not fn.endswith((".md", ".txt", ".json")):
                continue
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, root)
            scan_text(rel, open(p, encoding="utf-8", errors="replace").read(), fails)


def main():
    fails = []
    # 1) 渲染夹具（需要 kotlinc；CI 的 gate-tests 提供）
    tmp = tempfile.mkdtemp()
    render_dir = os.path.join(tmp, "rendered")
    kotlinc = os.environ.get("KOTLINC", "kotlinc")
    jar = os.path.join(tmp, "noise.jar")
    cmd = [kotlinc, "-include-runtime", "-d", jar,
           "apk/src/com/dsh/probe/BuildInfo.kt", "apk/src/com/dsh/probe/JudgeKeys.kt",
           "apk/src/com/dsh/probe/Sensitive.kt",
           "apk/src/com/dsh/probe/Scorer.kt", "apk/src/com/dsh/probe/Consistency.kt",
           "apk/src/com/dsh/probe/Suggestions.kt", "apk/src/com/dsh/probe/UiSummary.kt",
           "apk/src/com/dsh/probe/CapabilityResult.kt",
           "apk/src/com/dsh/probe/SensorCapability.kt",
           "apk/src/com/dsh/probe/CameraCapability.kt",
           "apk/src/com/dsh/probe/CodecAudioCapability.kt",
           "apk/src/com/dsh/probe/ReportContent.kt", "tests/delivery/NoiseMain.kt"]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        print("  FAIL  交付内容渲染失败（kotlinc）")
        print(r.stderr[-800:])
        return 1
    r = subprocess.run(["java", "-jar", jar, render_dir], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        print("  FAIL  渲染夹具执行失败")
        print(r.stdout[-500:], r.stderr[-500:])
        return 1
    scan_dir(render_dir, fails)

    # 2) 已归档的当前版本真实导出包（若有，必须干净）
    archived = os.path.join(ROOT, "tests/delivery/samples")
    if os.path.isdir(archived):
        scan_dir(archived, fails)

    # 2b) 历史版本样本：扫描器必须能识别出旧版噪声（回归证明，不作为门禁失败）
    legacy = os.path.join(ROOT, "tests/delivery/legacy/v1.6.4")
    if os.path.isdir(legacy):
        legacy_fails = []
        scan_dir(legacy, legacy_fails)
        if len(legacy_fails) < 5:
            fails.append(f"历史 v1.6.4 样本未被扫描器识别（仅 {len(legacy_fails)} 处）")
        else:
            print(f"  INFO  历史样本 v1.6.4 命中 {len(legacy_fails)} 处（证明扫描器有效）")

    # 3) 正例自检：允许项不得被判为违规
    probe = "内联汇编 svc #0；C 预处理 #include <stdio.h>；标题 ## 结论；检测项 I04；属性 ro.product.model"
    probe_fails = []
    scan_text("positive-control", probe, probe_fails)
    if probe_fails:
        fails.extend(f"误报: {f}" for f in probe_fails)

    # 4) 反例自检：典型泄漏必须被抓住
    negative = "详见 Issue #42 与 PR #89，见 https://github.com/o/r/issues/42 ，commit " + "a"*40
    neg_fails = []
    scan_text("negative-control", negative, neg_fails)
    if len(neg_fails) < 2:
        fails.append("反例未被检出：扫描器失效")

    if fails:
        print(f"  [FAIL] 交付包内部信息扫描：{len(fails)} 处")
        for f in fails[:15]:
            print("        " + f)
        return 1
    print("  [PASS] 交付内容无内部工程信息（含正反例自检）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
