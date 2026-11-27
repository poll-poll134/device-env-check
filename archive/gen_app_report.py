#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen_app_report.py —— 生成「纯 App 视角」报告（剔除一切 root 观察）
用法: python3 gen_app_report.py <redmi.json> <a53.json> <control.json> <out.md>
"""
import json
import sys
import time

RED, A53, CTL, OUT = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
R = json.load(open(RED, encoding="utf-8"))
B = json.load(open(A53, encoding="utf-8"))
O = json.load(open(CTL, encoding="utf-8"))
rm = {x["id"]: x for x in R["rows"]}
bm = {x["id"]: x for x in B["rows"]}
om = {x["id"]: x for x in O["rows"]}
ids = [x["id"] for x in R["rows"] if x["id"] in bm and x["id"] in om]

# 这些项在 App 视角下恒为 EACCES，因此「读不到」不代表任何结论
BLINDED = {
    "K04": "/proc/device-tree", "K05": "/proc/version", "K06": "/dev 枚举",
    "K07": "/proc/bus/input/devices", "K08": "/sys/class/thermal",
}

# 测量本身不可靠的项：真机息屏时采样为 0，会导致「不触发」的假象
UNRELIABLE = {"B01"}

both, only_r, only_b, pending = [], [], [], []
for i in ids:
    r = rm[i]["verdict"] == "HIT"
    b = bm[i]["verdict"] == "HIT"
    o = om[i]["verdict"] == "HIT"
    if o:
        continue                      # 真机也中 → 不算判据
    if i in UNRELIABLE:
        if r or b:
            pending.append(i)
        continue
    if r and b:
        both.append(i)
    elif r:
        only_r.append(i)
    elif b:
        only_b.append(i)

L = []
a = L.append
a("# 纯 App 视角检测报告")
a("")
a("> 本报告只使用 **非 root 应用进程** 内读到的数据。")
a("> 所有 root / adb shell 观察（设备树、/dev、板级节点、su、Widevine 库、包列表）**全部剔除**。")
a("")
a(f"生成时间：{time.strftime('%Y-%m-%d %H:%M')}")
a("")
a("---")
a("")
a("## 0. 边界与方法")
a("")
a("**测量进程**（两台云机各一次）：")
a("")
a("```")
a(f"设备 A：uid={R['uid']}  {R['raw'].get('PROBE_SELINUX','')}")
a(f"设备 B：uid={B['uid']}  {B['raw'].get('PROBE_SELINUX','')}")
a("```")
a("")
a("**手段**（全部为非 root 应用可用）：")
a("")
a("- Java API：`PackageManager` / `SensorManager` / `CameraManager` / `DisplayManager` / `MediaDrm`")
a("- `Runtime.exec` 调用系统二进制：`getprop`、`cat`")
a("- **原生 `svc #0` 系统调用**（JNI，绕过 libc 与 Java 层）")
a("- 反射：`ServiceManager.listServices()`")
a("")
a("**未授予任何运行时权限**（定位、电话状态、蓝牙均为 `granted=false`）。")
a("")
a("**对照组**：一台真机（下表 C）跑同一 APK，用于剔除「Android 本来如此」的项。")
a("")
a("---")
a("")
a("## 1. 三台设备")
a("")
a("| | A 云机 | B 云机 | C 真机（对照） |")
a("|---|---|---|---|")
def nm(j):
    b_, m_ = (j.get("brand") or ""), (j.get("model") or "")
    return m_ if m_.lower().startswith(b_.lower()) else f"{b_} {m_}"


a(f"| 宣称机型 | `{nm(R)}` | `{nm(B)}` | `{nm(O)}` |")
a(f"| Android | {R['raw'].get('B_RELEASE')} (SDK {R['raw'].get('B_SDK')}) | {B['raw'].get('B_RELEASE')} (SDK {B['raw'].get('B_SDK')}) | {O['raw'].get('B_RELEASE')} (SDK {O['raw'].get('B_SDK')}) |")
a(f"| 相对指数 | {R['score']} | {B['score']} | {O['score']} |")
a(f"| App 可判定命中 | {len(both)+len(only_r)} | {len(both)+len(only_b)} | 0 |")
a("")
a("---")
a("")
a("## 2. 结论")
a("")
a(f"在**只用普通 App 能拿到的数据**的前提下，两台云机共有 **{len(both)} 项**可检出特征，"
  f"并且这些项在真机上**全部不触发**。")
a("")
a("| 分级 | 项数 | 含义 |")
a("|---|---|---|")
a(f"| 两台云机都能检出 | **{len(both)}** | 底包级问题，换机型也修不掉 |")
a(f"| 待确认（测量不可靠） | {len(pending)} | 需要亮屏复测才能定 |")
a(f"| 仅 A 能检出 | {len(only_r)} | B 已修复 |")
a(f"| 仅 B 能检出 | {len(only_b)} | B 新引入 |")
a("")
a("**结论：即使完全不使用 root，这台设备仍可被普通 App 判定为云机/改机。**")
a("")
a("---")
a("")
a("## 3. 两台云机都能检出的项（底包级）")
a("")
a("| ID | 检测点 | A 实测 | B 实测 | 真机 |")
a("|---|---|---|---|---|")
for i in both:
    da = (rm[i].get("detail") or "").replace("|", "\\|")[:56]
    db = (bm[i].get("detail") or "").replace("|", "\\|")[:56]
    a(f"| `{i}` | {rm[i]['name']} | `{da}` | `{db}` | 不中 |")
a("")
if pending:
    a("---")
    a("")
    a("## 3b. 待确认项（测量条件不满足，**不作结论**）")
    a("")
    a("| ID | 检测点 | A 实测 | B 实测 | 为什么不定 |")
    a("|---|---|---|---|---|")
    for i in pending:
        da = (rm[i].get("detail") or "").replace("|", "\\|")[:44]
        db = (bm[i].get("detail") or "").replace("|", "\\|")[:44]
        a(f"| `{i}` | {rm[i]['name']} | `{da}` | `{db}` | 对照组当时息屏，采样数为 0，「不触发」是假象 |")
    a("")

a("---")
a("")
a("## 4. 仅 A 命中（B 已修复）")
a("")
a("| ID | 检测点 | A 实测 |")
a("|---|---|---|")
for i in only_r:
    da = (rm[i].get("detail") or "").replace("|", "\\|")[:70]
    a(f"| `{i}` | {rm[i]['name']} | `{da}` |")
if only_b:
    a("")
    a("## 4b. 仅 B 命中（新引入）")
    a("")
    a("| ID | 检测点 | B 实测 |")
    a("|---|---|---|")
    for i in only_b:
        db = (bm[i].get("detail") or "").replace("|", "\\|")[:70]
        a(f"| `{i}` | {bm[i]['name']} | `{db}` |")
a("")
a("---")
a("")
a("## 5. App 视角**无法判断**的部分（诚实清单）")
a("")
a("以下路径在 `untrusted_app` 下返回 `EACCES`，**真机同样如此**。所以「读不到」既不能证明存在，也不能证明不存在：")
a("")
a("| 路径 | App 结果 | 真机结果 | 结论 |")
a("|---|---|---|---|")
for k, v in BLINDED.items():
    a(f"| `{v}` | EACCES / null | EACCES / null | **无法判断** |")
a("")
a("还有这些能力对 App 不可见：")
a("")
a("- `Build.getSerial()` / `getImei()` —— `SecurityException`")
a("- 其他应用的安装列表（Android 11+ 包可见性）")
a("- 系统库与厂商分区内容（`/vendor`、`/system` 部分路径）")
a("")
a("**因此本报告不对以下事项下结论**：真实 SoC 型号、板级硬件、是否 root、Widevine 是否存在、云机控制端是否存在。")
a("这些只能靠 root/ADB 观察，属于另一种视角。")
a("")
a("---")
a("")
a("## 6. 复现")
a("")
a("```bash")
a("./run.sh --serial <设备>        # 安装并运行探针，自动出文档")
a("./run.sh --serial <真机> --set-baseline   # 刷新真机基线")
a("```")
a("")
a("原始数据：`out/<时间戳>/probe-zero.txt`（App 进程内的全部读数）。")

open(OUT, "w", encoding="utf-8").write("\n".join(L) + "\n")
print("written:", OUT, len(L), "行")
print("both:", len(both), both)
print("onlyR:", len(only_r), only_r)
print("onlyB:", len(only_b), only_b)
