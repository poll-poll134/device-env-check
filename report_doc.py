#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""report_doc.py —— 中性审计口径的检测报告
用法: python3 report_doc.py <probe.txt> <score.json> <out.md>
"""
import json
import os

from mask import mask_text
import sys
import time

from redblue_doc import META
from score import CATS, load_result

PERM_NEEDED = {"CAM01": "CAMERA"}


def main():
    if len(sys.argv) < 4:
        print("用法: python3 report_doc.py <probe.txt> <score.json> <out.md>")
        return 2
    probe_p, score_p, out_p = sys.argv[1], sys.argv[2], sys.argv[3]
    for label, path in (("探针输出", probe_p), ("评分 JSON", score_p)):
        if not os.path.isfile(path):
            print(f"找不到{label}: {path}")
            return 2
    kv = {}
    for line in open(probe_p, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()

    try:
        js = load_result(score_p)
    except ValueError as e:
        print(e)
        return 2
    rows = js["rows"]
    # 计分口径（规则集 1.3.0+）：分母固定为 scored_ids；
    # 采集可用性项（AVAILABILITY）与固定 INFO 项不计分，缺证据的计分项计入未命中。
    scored_ids = set(js.get("scored_ids") or [r["id"] for r in rows
                                             if r["verdict"] in ("HIT", "MISS")])
    hits = [r for r in rows if r["id"] in scored_ids and r["verdict"] == "HIT"]
    miss = [r for r in rows if r["id"] in scored_ids and r["verdict"] != "HIT"]
    info = [r for r in rows if r["id"] not in scored_ids]
    total = len(scored_ids)

    L = []
    a = L.append

    brand = js.get("brand") or ""
    model = js.get("model") or ""
    title = model if model.lower().startswith(brand.lower()) else f"{brand} {model}"

    a(f"# 红蓝对抗报告 · {title}")
    a("")
    a("## 环境判据（计分）")
    a("")
    a("## 1. 基本信息")
    a("")
    a("| 项 | 值 |")
    a("|---|---|")
    a(f"| 设备 | `{title}` |")
    a(f"| 系统 | Android {kv.get('B_RELEASE')} (SDK {kv.get('B_SDK')}) |")
    a(f"| 进程 UID | `{js.get('uid')}` |")
    a(f"| SELinux 上下文 | `{kv.get('PROBE_SELINUX', '')}` |")
    need_perm = [r for r in rows if r["id"] in PERM_NEEDED and r["verdict"] != "INFO"]
    if need_perm:
        extra = "、".join(f"{r['id']} 需临时授予 {PERM_NEEDED[r['id']]}" for r in need_perm)
        a(f"| 运行时权限 | 主轮未授予；例外：{extra}（测后撤销） |")
    else:
        a("| 运行时权限 | 未授予（定位、电话、蓝牙、相机均未授权） |")
    a("| 采集方式 | Java API、exec 系统二进制、原生 svc 系统调用、ServiceManager 反射 |")
    a(f"| 采集时间 | {time.strftime('%Y-%m-%d %H:%M')} |")
    a("")
    a("判定口径：`HIT` 表示该进程可检出异常；`MISS` 表示未检出；`INFO` 表示该项目前不具备判定条件，不计入统计。")
    a("")
    a("## 2. 结果汇总")
    a("")
    rows_total = len(rows)
    a(f"共采集 {rows_total} 项：计分 {total}（命中 {len(hits)}，未命中 {len(miss)}），不计 {len(info)}")
    a("")
    cov = js.get("coverage") or {}
    assessable = js.get("assessable", True)
    if assessable:
        a(f"**相对指数　{js.get('score')}/100**")
        a("")
        _rs = (js.get("ruleset") or {})
        a(f"> 相对指数 = 未命中 {len(miss)} ÷ 计分 {total} × 100。"
          "该数值仅用于**同一设备、同一规则集内的纵向对比**，不代表安全等级，也不代表平台风控结果。")
        a(">")
        a(f"> **规则集限定**：本分数是「规则集 {_rs.get('version','?')}（指纹 {(_rs.get('fingerprint') or '?')[:8]}…）内相对指数」。"
          "不同规则集/指纹的分数**不可直接比较**（计分范围与分母不同，例如 1.3.0 起采集可用性项移出评分）。")
        _sc = (js.get("scoring") or {})
        a(">")
        a(f"> 计分集合：scored_set_version={_sc.get('scored_set_version', '?')}，scored_set_id={(_sc.get('scored_set_id') or '?')[:16]}…，固定 {total} 项（K04–K07 不计分）；"
          f"舍入：{_sc.get('rounding', 'one_decimal')}（v1.16.0 起为一位小数，更早的 UI 为整数截断）；"
          f"INFO/未知：{len([r for r in rows if r['verdict'] == 'INFO'])} 项（其中计分项内 "
          f"{len([r for r in rows if r['id'] in scored_ids and r['verdict'] == 'INFO'])} 项按未命中处理）。")
    else:
        a("**证据不足 · 无法判定**")
        a("")
        a(f"> 本次采集可用于判定的证据覆盖 {cov.get('checks_with_evidence', 0)}"
          f"/{cov.get('checks_with_keys', 0)}（{float(cov.get('ratio', 0)) * 100:.0f}%），"
          f"低于 {float(cov.get('min_assessable_ratio', 0.6)) * 100:.0f}% 阈值，"
          "因此**不给出相对指数**。请先排除采集受限（权限、容器、系统限制）后复测。")
        gaps = [m["id"] for m in (cov.get("missing") or [])][:12]
        if gaps:
            a("")
            a("证据缺口（前 12 项）：" + "、".join(f"`{g}`" for g in gaps))
    a("")
    a(f"硬指标（不依赖对照基线）：{js.get('hard_hit')}/{js.get('hard_total')}")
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
    a("## 2.1 评分口径（规则集固定分母）")
    a("")
    a("> 自规则集 1.3.0 起，计分分母由规则集固定，不再随单次采集可用性变化；")
    a("> 采集可用性类检查单独列出，缺证据的计分项按未命中处理并在下方「证据缺口」中标注。")
    a("> **不计分 ≠ 恢复正常**：K04–K07 的不可读/异常仍会照常展示，只是不参与指数。")
    a("")
    gaps = js.get("evidence_gaps") or []
    avail = js.get("availability") or []
    a(f"- 计分项数：{js.get('total')}（固定）")
    a(f"- 证据缺口：{len(gaps)} 项")
    a(f"- 采集可用性项（不计分）：{len(avail)} 项")
    a("")
    if gaps:
        a("| 证据缺口项 | 原因码 | 说明 |")
        a("|---|---|---|")
        # 原因码优先取 B1 tests[] 的结构化字段（#158 C：未知项必须带原因）
        reasons = {}
        for t in (js.get("tests") or []):
            reasons[t.get("test_id")] = t.get("result_reason") or t.get("rule_info_reason") or "unknown"
        for g in gaps:
            reason = reasons.get(g["id"], "unknown")
            a(f"| `{g['id']}` | `{reason}` | {g.get('name') or ''}（{g.get('detail') or '采集不可用'}） |")
        a("")
    if avail:
        a("| 采集可用性项 | 观测 |")
        a("|---|---|")
        for r in avail:
            a(f"| `{r['id']}` | {r['verdict']} · {r.get('detail') or ''} |")
        a("")

    # #127：命中证据解读（vSIM 三项）——只解释已命中证据，不新增检测
    vsim_hits = [r for r in rows if r["id"] in ("I05", "I06", "I07") and r["verdict"] == "HIT"]
    if vsim_hits:
        a("## 2.2 命中证据解读：vSIM 三项（I05/I06/I07）")
        a("")
        a("> 本节只解释已命中的证据，不新增检测、不影响评分。")
        a("")
        a("| 判据 | 读到的对象 | 为什么命中 | 能说明什么 |")
        a("|---|---|---|---|")
        why = {
            "I05": ("App 进程可见的 getprop 输出", "vSIM 属性行数 > 0",
                    "属性面未隔离：vSIM 栈痕迹对普通 App 可见"),
            "I06": ("gsm.version.ril-impl", "RIL 实现名直接自报 vsim",
                    "框架面：虚拟化替换了 RIL 实现"),
            "I07": ("persist.radio.vsim.dbg.imei", "无需特权权限即可读取",
                    "敏感值面未隔离：IMEI 可被任意 App 读取"),
        }
        for r in vsim_hits:
            obj, w, imp = why[r["id"]]
            a(f"| `{r['id']}` | {obj} | {w} | {imp} |")
        a("")
        a("**三项关系**：同一根因（镜像使用 vSIM 栈且属性未隔离）在属性面、框架面、敏感值面的三层证据；"
          "三项都来自同一次 getprop 采集的不同属性，互相印证，但不是彼此独立的读取路径。")
        a("")
        a("**结论边界**：")
        a("")
        a("- 证明的是「该镜像对普通 App 暴露 vSIM 痕迹与敏感值」，**不等于**「目标 App 一定会判定为云机」")
        a("- 不代表设备不安全或存在漏洞；风险取决于目标 App 的检测策略")
        a("- 号码类值在交付包内统一脱敏，报告只显示「可读 + 位数」，不展示号码")
        a("")

    # #162：运行时完整性诊断（opt-in，不计分）
    ri_keys = [k for k in ("RI_STATUS", "RI_MAPS", "RI_MOUNTINFO") if kv.get(k)]
    if kv.get("PROBE_RI_OPT_IN") == "1" and ri_keys:
        a("## 2.2 运行时完整性诊断（可选，不计分）")
        a("")
        a("> 只记录自身进程观察，用于专项排查；**不进入评分，不构成风险结论**。")
        a("")
        a("| 观测 | 值 |")
        a("|---|---|")
        for k in ri_keys:
            raw = str(kv.get(k))
            # 诊断证据不静默截断：suspect 路径可能很长且多条（Codex P2）；
            # 仅在极端长度时显式标注截断并指向原始数据
            if len(raw) > 2000:
                raw = raw[:2000] + "…（截断，完整值见 02-raw-data.txt）"
            a(f"| `{k}` | `{raw}` |")
        a("")

    # #246：环境连续性诊断（opt-in，不计分）
    ec_keys = [k for k in ("EC_STATUS", "EC_RUN_COUNT", "EC_IDENTITY", "EC_CHANGED_KEYS",
                           "EC_CLOCK_STATUS", "EC_CLOCK_DRIFT_MS", "EC_LAST_AGE_MS",
                           "EC_BOOT_CHANGED", "EC_ELAPSED_RESET") if kv.get(k)]
    if kv.get("PROBE_EC_OPT_IN") == "1" and ec_keys:
        a("## 2.3 环境连续性诊断（可选，不计分）")
        a("")
        a("> 比较同一设备**跨运行**的环境身份哈希与时钟关系，用于发现环境重建/迁移/快照回滚；")
        a("> 只在本机持久化哈希前缀，不上传、不导出原文；**不进入评分，不构成风险结论**。")
        a("")
        a("| 观测 | 值 |")
        a("|---|---|")
        for k in ec_keys:
            a(f"| `{k}` | `{str(kv.get(k))[:160]}` |")
        a("")

    # #162 Phase 2：探针自身制品身份（opt-in，不计分）
    ai_keys = [k for k in ("AI_STATUS", "AI_PKG", "AI_VERSION", "AI_SIGNER_SHA256",
                           "AI_INSTALLER", "AI_APK_FILES", "AI_APK_TOTAL_BYTES",
                           "AI_BASE_SHA256", "AI_SPLITS_SHA256", "AI_LIMIT_EXCEEDED",
                           "AI_RUNTIME_CODE") if kv.get(k)]
    if kv.get("PROBE_AI_OPT_IN") == "1" and ai_keys:
        a("## 2.4 探针制品身份（可选，不计分）")
        a("")
        a("> 校验**探针自身**的安装制品（签名摘要/APK 摘要/安装来源）；")
        a("> 本地可自报信息可被高权限环境伪造，**不构成硬件证明**；运行时代码一致性无普通 App 接口。")
        a("> **不进入评分，不构成风险结论**。")
        a("")
        a("| 观测 | 值 |")
        a("|---|---|")
        for k in ai_keys:
            raw = str(kv.get(k))
            if len(raw) > 2000:
                raw = raw[:2000] + "…（截断，完整值见 02-raw-data.txt）"
            a(f"| `{k}` | `{raw}` |")
        a("")

    a("## 3. 维度覆盖")
    a("")
    a("| 维度 | 项数 | 状态 |")
    a("|---|---|---|")
    DIMS = [("设备属性与构建字段", "I"), ("容器与命名空间", "K"), ("硬件档案", "H"),
            ("行为层", "B"), ("区域一致性", "R"), ("设备证明", "A"), ("系统完整性", "S")]
    for name, code in DIMS:
        n = sum(1 for r in rows if r["cat"] == code)
        if n:
            a(f"| {name} | {n} | 已覆盖 |")
    a("| 网络信誉 | — | 未接入 |")
    a("")
    a("## 4. 逐项结果")
    a("")
    a("| ID | 检测项 | 所需权限 | 实测 | 判定 |")
    a("|---|---|---|---|---|")
    order = {"HIT": 0, "MISS": 1, "INFO": 2}
    for r in sorted(rows, key=lambda x: (order.get(x["verdict"], 3), x["id"])):
        ev = (r.get("detail") or "").replace("|", "\\|")[:70]
        mark = {"HIT": "**HIT**", "MISS": "MISS", "INFO": "INFO"}.get(r["verdict"], "")
        perm = PERM_NEEDED.get(r["id"], "—")
        a(f"| `{r['id']}` | {r['name']} | {perm} | `{ev}` | {mark} |")
    a("")
    a("## 5. 命中项明细")
    a("")
    for r in hits:
        meta = META.get(r["id"], ("", "", "", "", "P2"))
        method, code, expect, fix, pri = meta
        a(f"### {r['id']}　{r['name']}")
        a("")
        a(f"| 项 | 内容 |")
        a("|---|---|")
        a(f"| 检测方法 | {method} |")
        a(f"| 参考实现 | `{code}` |")
        a(f"| 期望结果 | {expect} |")
        a(f"| 实测 | `{(r.get('detail') or '')[:160]}` |")
        if r["id"] in PERM_NEEDED:
            a(f"| 所需权限 | {PERM_NEEDED[r['id']]}（临时授予，采集后撤销） |")
        a(f"| 判定 | HIT（优先级 {pri}） |")
        a(f"| 修复建议 | {fix} |")
        a("")
    a("**红队可复制代码（仅列本机命中的）**")
    a("")
    a("```kotlin")
    snips = [
        ("I06", 'Runtime.exec("getprop gsm.version.ril-impl")        // "vsim-ril 1.0"'),
        ("I07", 'Runtime.exec("getprop persist.radio.vsim.dbg.imei") // 明文 IMEI'),
        ("I05", 'Runtime.exec("getprop") 中统计 "persist.radio.vsim" 出现次数'),
        ("I10", 'Runtime.exec("getprop persist.sys.fake_sensor")'),
        ("I04", 'Runtime.exec("getprop ro.product.ota.host")'),
        ("H01", 'File("/proc/cpuinfo").readText()  // CPU part 0xd0b / 0xd05 计数'),
        ("H06", 'pm.hasSystemFeature("rockchip.software.display")'),
        ("K03", "SystemClock.elapsedRealtime() - SystemClock.uptimeMillis()"),
        ("K01", 'File("/proc/self/mounts").readText().contains("lxcfs")'),
        ("RG01", "getSimCountryIso() vs TimeZone.getDefault().getID()"),
        ("B01", "registerListener 3 秒，统计样本数与标准差"),
        ("CAM01", "Camera2 连拍两帧，比较字节长度与亮度方差"),
    ]
    have = {r["id"] for r in hits}
    for cid, code in snips:
        if cid in have:
            a(f"// {cid}")
            a(code)
            a("")
    a("```")
    a("")
    a("## 6. 未命中项")
    a("")
    a("| ID | 检测项 | 实测 |")
    a("|---|---|---|")
    for r in miss:
        ev = (r.get("detail") or "").replace("|", "\\|")[:80]
        a(f"| `{r['id']}` | {r['name']} | `{ev}` |")
    a("")
    a("未命中表示该进程未能读取对应内容，或读取到的值与预期一致；不代表该内容在设备上不存在。")
    a("")
    if info:
        a("## 7. 不计入统计项")
        a("")
        a("| ID | 检测项 | 实测 | 原因 |")
        a("|---|---|---|---|")
        for r in info:
            ev = (r.get("detail") or "").replace("|", "\\|")[:70]
            a(f"| `{r['id']}` | {r['name']} | `{ev}` | 需对照基线或需额外权限，本条不下结论 |")
        a("")
    a("## 8. 修复建议（按优先级）")
    a("")
    for tier, name in [("P0", "需优先处理"), ("P1", "构建字段一致性"),
                       ("P2", "机型档案对齐"), ("P3", "结构性限制")]:
        sub = [r for r in hits if META.get(r["id"], ("", "", "", "", "P2"))[4] == tier]
        if not sub:
            continue
        a(f"### {tier} — {name}")
        a("")
        a("| ID | 问题 | 建议 |")
        a("|---|---|---|")
        for r in sub:
            a(f"| `{r['id']}` | {r['name']} | {META[r['id']][3]} |")
        a("")
    a("## 9. 复现")
    a("")
    a("```bash")
    a("./run.sh --serial <设备>")
    a("```")
    a("")
    a("原始采集数据：`probe-zero.txt`。")
    a("")
    ic = js.get("identity_consistency")
    a("## 身份多来源一致性（不计分）")
    a("")
    if isinstance(ic, dict) and isinstance(ic.get("facts"), list):
        sm = ic.get("summary") or {}
        a(f"一致 {sm.get('consistent', 0)} · 冲突 {sm.get('conflict', 0)} · "
          f"证据不足 {sm.get('insufficient', 0)}")
        a("")
        conflicts = [f for f in ic["facts"] if f.get("conclusion") == "conflict"]
        if conflicts:
            a("| 事实 | 来源值 | 结论 |")
            a("|---|---|---|")
            for f in conflicts:
                vals = "；".join(
                    f"`{k}`={v.get('value')}"
                    for k, v in f["sources"].items() if v.get("status") == "OK")
                a(f"| `{f['fact']}` | {vals} | 冲突 |")
            a("")
        insuff = [f for f in ic["facts"] if f.get("conclusion") == "insufficient"]
        if insuff:
            a("证据不足的事实：" + "、".join(
                f"`{f['fact']}`（{f.get('reason') or 'unknown'}）" for f in insuff))
            a("")
        a("> 一致性结论只比对同一事实的多来源，不构成评分；缺失/权限拒绝不计为冲突。")
    else:
        a("（旧版结果缺少 `identity_consistency`，请用当前 score.py 重新生成）")
    a("")
    a("## 能力验证（不计分）")
    a("")
    caps = js.get("capabilities") or []
    if caps:
        a("> 描述设备能力在本环境中的可观测状态（声明/发现/调用/跑出数据），"
          "与环境判据的 HIT/MISS/INFO 相互独立；`UNKNOWN` 表示未观测到，不等同于失败。")
        a("")
        a("| 能力 | 层级 | 状态 | 证据 / 原因 |")
        a("|---|---|---|---|")
        for c in caps:
            detail = "；".join(x for x in (c.get("evidence") or "", c.get("reason") or "") if x)
            a(f"| {c['capability']} | {c['layer']} | {c['status']} | {detail} |")
        a("")
        summ = js.get("capability_summary") or {}
        if summ:
            a("状态计数：" + "、".join(f"{k} {v}" for k, v in sorted(summ.items())))
            a("")
    else:
        a("（旧版结果缺少 `capabilities`，请用当前 score.py 重新生成）")
        a("")
    a("## 数据质量")
    a("")
    tests = js.get("tests")
    if isinstance(tests, list) and tests:
        unknown = [t for t in tests if t.get("execution_status") == "UNKNOWN"]
        na = [t for t in tests if t.get("execution_status") == "NOT_APPLICABLE"]
        done = [t for t in tests if t.get("execution_status") == "COMPLETED"]
        a("| 项 | 值 |")
        a("|---|---|")
        a(f"| 采集项数 | {js.get('rows_total')} |")
        a(f"| 得出结论（COMPLETED） | {len(done)} |")
        a(f"| 证据不足（UNKNOWN） | {len(unknown)} |")
        a(f"| 不适用（NOT_APPLICABLE） | {len(na)} |")
        if unknown:
            a("")
            a("证据缺口：")
            for t in unknown:
                a(f"- `{t['test_id']}`：`{t.get('result_reason')}`")
        a("")
        a("> 数据质量段只描述证据可用性，不参与评分。")
    else:
        a("（旧版结果缺少 `tests[]`，无法给出数据质量统计；请用当前 score.py 重新生成）")
    a("")

    open(out_p, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"written: {out_p} ({len(L)} 行)")


if __name__ == "__main__":
    sys.exit(main())
