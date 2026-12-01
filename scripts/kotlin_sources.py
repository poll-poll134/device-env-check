#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kotlin/JVM 编译源集合（单一事实来源）

背景：编译列表散落在 check_all.sh / parity.sh / delivery_noise_test.py / canary_test.sh /
CI workflow 五处，加新文件时极易漏改或把两个路径拼成一个参数（真实踩过 3 次）。

用法：
    python3 scripts/kotlin_sources.py <target> [--root DIR]
    python3 scripts/kotlin_sources.py --list-targets
    python3 scripts/kotlin_sources.py --check        # 校验每个源文件都被某个 target 使用

target 输出一行一个文件（相对仓库根），便于 shell 里 `mapfile -t` 或 xargs 使用。
"""
import argparse
import os
import sys

# target → (apk 侧文件, 测试侧文件)
TARGETS = {
    # 判据/身份/能力全量对拍（Kotlin ↔ Python）
    "parity": (
        ["BuildInfo.kt", "JudgeKeys.kt", "Sensitive.kt", "Scorer.kt", "Consistency.kt",
         "Suggestions.kt", "CapabilityResult.kt", "SensorCapability.kt",
         "CameraCapability.kt", "CodecAudioCapability.kt",
         "GraphicsCapability.kt"],
        ["tests/parity/ScorerMain.kt"],
    ),
    # 能力分层纯 JVM 单元：每个测试有独立 main()，必须分开编译
    "capability-sensor": (
        ["CapabilityResult.kt", "SensorCapability.kt"],
        ["apk/test/com/dsh/probe/CapabilityTest.kt"],
    ),
    "capability-camera": (
        ["CapabilityResult.kt", "CameraCapability.kt"],
        ["apk/test/com/dsh/probe/CameraCapabilityTest.kt"],
    ),
    "capability-codec": (
        ["CapabilityResult.kt", "CodecAudioCapability.kt"],
        ["apk/test/com/dsh/probe/CodecAudioTest.kt"],
    ),
    "capability-graphics": (
        ["CapabilityResult.kt", "GraphicsCapability.kt"],
        ["apk/test/com/dsh/probe/GraphicsCapabilityTest.kt"],
    ),
    # 报告/交付内容渲染
    "delivery": (
        ["BuildInfo.kt", "JudgeKeys.kt", "Sensitive.kt", "Scorer.kt", "Consistency.kt",
         "Suggestions.kt", "UiSummary.kt", "CapabilityResult.kt", "SensorCapability.kt",
         "CameraCapability.kt", "CodecAudioCapability.kt", "GraphicsCapability.kt",
         "ReportContent.kt"],
        ["tests/delivery/NoiseMain.kt"],
    ),
    # 检测生命周期（#77）
    "lifecycle": (
        ["BuildInfo.kt", "JudgeKeys.kt", "Sensitive.kt", "Scorer.kt", "Consistency.kt",
         "Suggestions.kt", "UiSummary.kt", "CapabilityResult.kt", "SensorCapability.kt",
         "CameraCapability.kt", "CodecAudioCapability.kt", "GraphicsCapability.kt",
         "ReportContent.kt", "ProbeLifecycle.kt", "ExportFlow.kt"],
        ["apk/test/com/dsh/probe/ProbeLifecycleTest.kt"],
    ),
    # 报告内容单元测试
    "report": (
        ["BuildInfo.kt", "JudgeKeys.kt", "Sensitive.kt", "Scorer.kt", "Consistency.kt",
         "Suggestions.kt", "UiSummary.kt", "CapabilityResult.kt", "SensorCapability.kt",
         "CameraCapability.kt", "CodecAudioCapability.kt", "GraphicsCapability.kt",
         "ReportContent.kt"],
        ["apk/test/com/dsh/probe/ReportContentTest.kt"],
    ),
}


# 只能在 Android 运行时编译（依赖 android.* 或 Activity 生命周期），不进入 JVM 测试集合
ANDROID_ONLY = {
    "Report.kt": "依赖 android.graphics/File 输出路径",
    "Ui.kt": "依赖 android.view/Activity 视图",
}


def root_dir(explicit=None):
    if explicit:
        return os.path.abspath(explicit)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def paths(target, root):
    apk, tests = TARGETS[target]
    out = [os.path.join(root, "apk/src/com/dsh/probe", f) for f in apk]
    out += [os.path.join(root, t) for t in tests]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target", nargs="?")
    ap.add_argument("--root")
    ap.add_argument("--list-targets", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    root = root_dir(a.root)

    if a.list_targets:
        for t in sorted(TARGETS):
            print(t)
        return 0

    if a.check:
        src_dir = os.path.join(root, "apk/src/com/dsh/probe")
        users = {}
        for t in TARGETS:
            for p in paths(t, root):
                users.setdefault(p, []).append(t)
        problems = []
        for f in sorted(os.listdir(src_dir)):
            if not f.endswith(".kt"):
                continue
            p = os.path.join(src_dir, f)
            if p not in users and f not in ANDROID_ONLY:
                problems.append(f"{f} 未被任何 target 使用，且未登记 Android-only 原因")
        for t in TARGETS:
            for p in paths(t, root):
                if not os.path.exists(p):
                    problems.append(f"{t}: 缺少文件 {os.path.relpath(p, root)}")
        if problems:
            for x in problems:
                print(f"  [FAIL] {x}")
            return 1
        print(f"  PASS  {len(TARGETS)} 个 target 的源集合完整，apk 侧文件全部被引用")
        return 0

    if not a.target:
        ap.error("需要 target 或 --list-targets/--check")
    if a.target not in TARGETS:
        print(f"未知 target: {a.target}（可用：{', '.join(sorted(TARGETS))}）", file=sys.stderr)
        return 2
    for p in paths(a.target, root):
        print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
