#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境身份对比（判断两次采集是否同一环境）。

用途：云机/容器会被平台重建；判断"是否同一环境"必须看探针值，
不能只看 IP/端口/实例名。本工具对比两份 probe 的身份字段并给出结论。

身份字段（可核对、相对稳定）：
  B_* 构建/机型、SOC、CAM_IDS（相机 profile）、P_FEATURE_COUNT/P_FEATURES、
  F_CPU_PARTS、G_VSIM_PROP_COUNT、G_gsm_version_ril-impl、F_CGROUP_HEAD

输出：
  - 变化字段（旧值 → 新值，截断显示）
  - 结论：身份一致 / 环境已变化（N 项）
  - 与评分命中变化分开：本工具不解释分数

用法：
    python3 scripts/env_identity_diff.py <旧-probe.txt> <新-probe.txt> [--json out]
"""
import json
import sys

IDENTITY_KEYS = [
    "B_MANUFACTURER", "B_BRAND", "B_MODEL", "B_DEVICE", "B_PRODUCT",
    "B_FINGERPRINT", "B_DISPLAY", "B_ID", "B_RELEASE", "B_SDK",
    "B_SECPATCH", "B_TAGS", "B_TYPE", "B_HOST", "B_BUILD_DATE",
    "B_SOC_MODEL", "B_SOC_MANUFACTURER", "B_BOARD", "B_HARDWARE", "B_ABIS",
    "CAM_COUNT", "CAM_IDS",
    "P_FEATURE_COUNT", "P_PKG_COUNT", "F_PERMS_NIKGAPPS",
    "V_HAS_VIBRATOR", "V_AMPLITUDE",
    "F_CPU_PARTS", "F_CPU_CORES",
    "G_VSIM_PROP_COUNT", "G_gsm_version_ril-impl",
    "F_CGROUP_HEAD",
]


def load(path):
    kv = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()
    return kv


def diff(old, new):
    changes = []
    for k in IDENTITY_KEYS:
        a, b = old.get(k), new.get(k)
        if a is None and b is None:
            continue
        if a != b:
            changes.append({"key": k, "old": a, "new": b})
    return changes


def main():
    if len(sys.argv) < 3:
        print("用法: python3 scripts/env_identity_diff.py <旧-probe> <新-probe> [--json out]")
        return 2
    old, new = load(sys.argv[1]), load(sys.argv[2])
    changes = diff(old, new)
    print(f"对比：{sys.argv[1]} → {sys.argv[2]}")
    if not changes:
        print("结论：身份字段一致（同一环境）")
    else:
        print(f"结论：环境身份已变化（{len(changes)} 项）")
        for c in changes:
            a = (c["old"] or "")[:60]
            b = (c["new"] or "")[:60]
            print(f"  - {c['key']}: {a!r} → {b!r}")
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
        json.dump({"old": sys.argv[1], "new": sys.argv[2],
                   "changed": changes, "same_environment": not changes},
                  open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
