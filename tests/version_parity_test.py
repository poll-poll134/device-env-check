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
check("BuildInfo.PROBE_VERSION 形如 1.6.x", bool(probe) and re.match(r"^1\.6\.\d+$", probe), str(probe))
check("BuildInfo.PROBE_VERSION == APK_VERSION_NAME",
      probe == const("APK_VERSION_NAME"), f"{probe} vs {const('APK_VERSION_NAME')}")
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
check("versionCode 大于 v1.6.0（1600）", mc and int(mc.group(1)) > 1600)

check("MainActivity 使用 BuildInfo.PROBE_VERSION",
      "BuildInfo.PROBE_VERSION" in main_activity)
check("MainActivity 不再硬编码 1.5.0",
      '"1.5.0"' not in main_activity)

check("ReportContent 含设备画像段", "设备画像（观察事实）" in report)
check("ReportContent 含身份一致性段", "身份多来源一致性（不计分）" in report)
check("ReportContent 含数据质量段", "## 数据质量" in report)
# v1.6.1 起首页只呈现确认结论：冲突通过 UiSummary 条件渲染，未知/证据不足不上首页。
# 只检查可执行代码，忽略注释（注释里会出现"数据质量"等说明词）。
ui_code = "\n".join(line.split("//", 1)[0] for line in ui.splitlines())
check("Ui 使用 UiSummary 呈现身份冲突", "UiSummary.conflictHeadline(cons)" in ui_code)
check("Ui 首页不再展示证据不足/数据质量",
      "证据不足" not in ui_code and "数据质量" not in ui_code)
check("Ui 展示探针/规则版本", "BuildInfo.PROBE_VERSION" in ui and "BuildInfo.RULESET_VERSION" in ui)

# #77 回归：启动意图里的诊断/导出开关必须 consume-once，否则「重试」会反复触发
_ma = main_activity
check("MainActivity 有 consumeLaunchFlags（一次性消费启动开关）",
      "consumeLaunchFlags()" in _ma)
# 只允许在 consumeLaunchFlags 中出现一次，且读后必须 removeExtra
check("sim_fail/sim_timeout 只在启动时读取一次",
      _ma.count('getBooleanExtra("sim_fail", false)') == 1
      and _ma.count('getBooleanExtra("sim_timeout", false)') == 1)
check("读取后从 Intent 移除（避免重试重复注入）",
      _ma.count('removeExtra("sim_fail")') == 1 and _ma.count('removeExtra("sim_timeout")') == 1)
check("sim_recreate 诊断钩子存在且一次性",
      _ma.count('getBooleanExtra("sim_recreate", false)') == 1
      and _ma.count('removeExtra("sim_recreate")') == 1)
check("onDestroy 使本实例 generation 失效（#80）",
      "lifecycle.destroy()" in _ma and "onDestroy" in _ma)
check("启动开关在 Activity 重建后不丢失（onSaveInstanceState）",
      "onSaveInstanceState" in _ma and "restoreLaunchFlags" in _ma)
check("export 开关同样通过字段消费",
      'getBooleanExtra("export", false)' in _ma and "exportMode" in _ma)

check("Consistency 实现 16 类事实", report is not None and len(
    re.findall(r'"\w+" to listOf\(', open("apk/src/com/dsh/probe/Consistency.kt", encoding="utf-8").read())) >= 16)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] v1.6 APK 版本与能力一致性测试通过")
