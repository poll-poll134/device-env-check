#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.6 APK 版本/能力一致性守护

确保：BuildInfo ↔ AndroidManifest ↔ score.py 的版本/规则指纹一致；
B1/B2 能力确实进入 App 报告/UI/导出（不是只在 CLI）。
"""
import re
import sys

sys.path.insert(0, ".")
import score  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


bi = open("apk/src/com/dsh/probe/BuildInfo.kt", encoding="utf-8").read()
manifest = open("apk/AndroidManifest.xml", encoding="utf-8").read()
main_activity = open("apk/src/com/dsh/probe/MainActivity.java", encoding="utf-8").read()
report = open("apk/src/com/dsh/probe/ReportContent.kt", encoding="utf-8").read()
ui = open("apk/src/com/dsh/probe/Ui.kt", encoding="utf-8").read()


def const(name):
    m = re.search(r'const val ' + name + r' = "([^"]+)"', bi)
    return m.group(1) if m else None


def int_const(name):
    m = re.search(r"const val " + name + r" = (\d+)", bi)
    return int(m.group(1)) if m else None


probe = const("PROBE_VERSION")
check("BuildInfo.PROBE_VERSION == 1.6.0", probe == "1.6.0", str(probe))
check("BuildInfo.RULESET_VERSION == score.RULESET_VERSION",
      const("RULESET_VERSION") == score.RULESET_VERSION,
      f"{const('RULESET_VERSION')} vs {score.RULESET_VERSION}")
check("BuildInfo.RULESET_FINGERPRINT == score.ruleset_fingerprint()",
      const("RULESET_FINGERPRINT") == score.ruleset_fingerprint(),
      f"{const('RULESET_FINGERPRINT')} vs {score.ruleset_fingerprint()}")

mv = re.search(r'android:versionName="([^"]+)"', manifest)
mc = re.search(r'android:versionCode="(\d+)"', manifest)
check("Manifest versionName 存在", bool(mv), manifest[:120])
check("Manifest versionName == BuildInfo.APK_VERSION_NAME",
      mv and mv.group(1) == const("APK_VERSION_NAME"), f"{mv.group(1) if mv else None}")
check("Manifest versionCode == BuildInfo.APK_VERSION_CODE",
      mc and int(mc.group(1)) == int_const("APK_VERSION_CODE"),
      f"{mc.group(1) if mc else None}")
check("versionCode 单调大于 v1.5.0（0）", mc and int(mc.group(1)) > 0)

check("MainActivity 使用 BuildInfo.PROBE_VERSION",
      "BuildInfo.PROBE_VERSION" in main_activity)
check("MainActivity 不再硬编码 1.5.0",
      '"1.5.0"' not in main_activity)

check("ReportContent 含设备画像段", "设备画像（观察事实）" in report)
check("ReportContent 含身份一致性段", "身份多来源一致性（不计分）" in report)
check("ReportContent 含数据质量段", "## 数据质量" in report)
check("Ui 展示身份一致性", "身份一致性" in ui)
check("Ui 展示数据质量", "数据质量" in ui)
check("Ui 展示探针/规则版本", "BuildInfo.PROBE_VERSION" in ui and "BuildInfo.RULESET_VERSION" in ui)

check("Consistency 实现 16 类事实", report is not None and len(
    re.findall(r'"\w+" to listOf\(', open("apk/src/com/dsh/probe/Consistency.kt", encoding="utf-8").read())) >= 16)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] v1.6 APK 版本与能力一致性测试通过")
