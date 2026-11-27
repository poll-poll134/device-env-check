#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pure_doc.py —— 纯 App 视角的红蓝报告（单设备，不含任何 root/ADB 观察）
用法: python3 pure_doc.py <probe.txt> <score.json> <out.md>
"""
import json
import sys
import time

from redblue_doc import META
from score import CATS


def main():
    probe_p, score_p, out_p = sys.argv[1], sys.argv[2], sys.argv[3]
    kv = {}
    for line in open(probe_p, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()
    js = json.load(open(score_p, encoding="utf-8"))
    rows = js["rows"]
    hits = [r for r in rows if r["verdict"] == "HIT"]
    miss = [r for r in rows if r["verdict"] == "MISS"]
    total = js["total"]

    L = []
    a = L.append
    a(f"# 红蓝对抗报告 · {js.get('brand')} {js.get('model')}")
    a("")
    a("> **纯 App 视角**：本报告全部数据来自一个普通应用进程内的读数，"
      "不含任何 root / ADB / dumpsys 观察。")
    a("")
    a("| 项 | 值 |")
    a("|---|---|")
    a(f"| 测量进程 UID | `{js.get('uid')}` |")
    a(f"| SELinux | `{kv.get('PROBE_SELINUX', '?')}` |")
    a(f"| 系统 | Android {kv.get('B_RELEASE')} (SDK {kv.get('B_SDK')}) |")
    a(f"| 运行时权限 | **零**（定位/电话/蓝牙均未授予） |")
    a(f"| 采集时间 | {time.strftime('%Y-%m-%d %H:%M')} |")
    a("")
    a("采集手段：Java API、`Runtime.exec` 调系统二进制（`getprop`/`cat`）、"
      "**NDK 原生 `svc #0` 系统调用**（绕过 libc 与 Java 层）、`ServiceManager` 反射。")
    a("以上均为非 root 应用可用的能力。")
    a("")
    a("---")
    a("")
    a("## 1. 评分")
    a("")
    a(f"**检测项 {total}　命中 {len(hits)}　守住 {len(miss)}**")
    a("")
    a(f"- 硬指标（不依赖任何基线）：**{js.get('hard_hit')}/{js.get('hard_total')}**")
    a(f"- 启发式（需基线对照才能定性）：{js.get('heur_hit')}/{js.get('heur_total')}")
    a(f"- 相对指数：{js.get('score')}/100（仅用于同一设备多次对比，不是绝对量）")
    a("")
    a("| 类别 | 命中 / 总数 |")
    a("|---|---|")
    cats = {}
    for r in rows:
        if r["verdict"] == "INFO":
            continue
        cats.setdefault(r["cat"], []).append(r)
    for c, rs in cats.items():
        h = sum(1 for r in rs if r["verdict"] == "HIT")
        a(f"| {CATS.get(c, c)} | {h} / {len(rs)} |")
    a("")
    a("---")
    a("")
    a("## 2. 对抗总表")
    a("")
    a("| ID | 检测点 | App 实测 | 判定 |")
    a("|---|---|---|---|")
    for r in rows:
        ev = (r["detail"] or "").replace("|", "\\|")[:64]
        mark = {"HIT": "**HIT**", "MISS": "MISS"}.get(r["verdict"], "—")
        a(f"| `{r['id']}` | {r['name']} | `{ev}` | {mark} |")
    a("")
    a("> 注：`B01` 的判定依赖采样率基线，若目标机型本身采样率偏低则可能误判，属待确认项。")
    a("")
    a("---")
    a("")
    a("## 3. 命中项详解")
    a("")
    for r in hits:
        meta = META.get(r["id"], ("", "", "", "", "P2"))
        method, code, expect, fix, pri = meta
        a(f"### `{r['id']}` {r['name']}")
        a("")
        a(f"- **红队手法**：{method}")
        a(f"- **红队代码**：`{code}`")
        a(f"- **期望**：{expect}")
        a(f"- **App 实测**：`{(r['detail'] or '')[:150]}`")
        a(f"- **判定**：**HIT —— 失守**（优先级 {pri}）")
        a(f"- **修复**：{fix}")
        a("")
    a("---")
    a("")
    a("## 4. 守住项（App 视角读不到或本身正常）")
    a("")
    a("| ID | 检测点 | App 实测 |")
    a("|---|---|---|")
    for r in miss:
        ev = (r["detail"] or "").replace("|", "\\|")[:70]
        a(f"| `{r['id']}` | {r['name']} | `{ev}` |")
    a("")
    a("> 说明：`EACCES` 只表示**该进程读不到**，不代表设备上不存在。"
      "这类项在本视角下无法定性。")
    a("")
    a("---")
    a("")
    a("## 5. 红队可复制代码（仅本机实际命中的）")
    a("")
    a("```kotlin")
    have = {r["id"] for r in hits}
    snips = [
        ("I06", 'Runtime.exec("getprop gsm.version.ril-impl")        // "vsim-ril 1.0"'),
        ("I07", 'Runtime.exec("getprop persist.radio.vsim.dbg.imei") // 明文 IMEI'),
        ("I05", 'Runtime.exec("getprop").split().count { it.contains("persist.radio.vsim") }'),
        ("I10", 'Runtime.exec("getprop persist.sys.fake_sensor")'),
        ("H01", 'File("/proc/cpuinfo").readText()  // 统计 CPU part：0xd0b/0xd05'),
        ("I01", 'Build.FINGERPRINT.contains(":" + Build.VERSION.RELEASE + "/")'),
        ("I03", 'getprop ro.build.version.security_patch vs ro.build.date'),
        ("I04", 'getprop ro.product.ota.host'),
        ("K03", "SystemClock.elapsedRealtime() - SystemClock.uptimeMillis()"),
        ("H06", 'pm.hasSystemFeature("rockchip.software.display")'),
    ]
    for cid, code in snips:
        if cid in have:
            a(f"// {cid}")
            a(code)
            a("")
    a("```")
    a("")
    a("---")
    a("")
    a("## 6. 修复优先级")
    a("")
    for tier, title in [("P0", "一票否决（不做等于裸奔）"),
                        ("P1", "指纹自洽"), ("P2", "档案对齐"), ("P3", "结构性无解")]:
        sub = [r for r in hits if META.get(r["id"], ("", "", "", "", "P2"))[4] == tier]
        if not sub:
            continue
        a(f"### {tier} —— {title}")
        a("")
        a("| ID | 问题 | 修复 |")
        a("|---|---|---|")
        for r in sub:
            a(f"| `{r['id']}` | {r['name']} | {META[r['id']][3]} |")
        a("")
    a("---")
    a("")
    a("## 7. 复现")
    a("")
    a("```bash")
    a("./run.sh --serial <这台设备>")
    a("```")
    a("")
    a("原始读数：`probe-zero.txt`（该进程内的全部采集结果）。")

    open(out_p, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"written: {out_p} ({len(L)} 行)")


if __name__ == "__main__":
    main()
