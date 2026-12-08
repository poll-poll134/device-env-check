#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sync_docs.py —— 从 score.py 的判据定义生成机器可读映射与文档数字

单一来源：判据 ID / 分类 / 名称来自 score.CHECKS 与 score.CATS；
处置与归档理由在本文件的 DIMENSION_OF / DISPOSITION_OF 中维护。

用法:
    python3 scripts/sync_docs.py          # 重新生成 JSON 与文档片段
    python3 scripts/sync_docs.py --check  # 只校验，不写入；不一致则 exit 1
"""
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import score  # noqa: E402

MAPPING_JSON = os.path.join(ROOT, "docs/check-mapping.json")
README = os.path.join(ROOT, "README.md")
DESIGN = os.path.join(ROOT, "docs/phase1-design.md")

# ---- 单一来源：每项判据的 Phase 1 归类 ----
# 处置取值：keep / downgrade / merge / transform / remove
# 原因码：non_discriminative / insufficient_evidence / legacy_downgraded / permission_denied
DISPOSITION = {
    "K01": ("环境/容器", "keep", None, None, "lxcfs 挂载是强信号"),
    "K02": ("环境/容器", "keep", None, None, "cgroup 暴露宿主"),
    "K03": ("证据/低置信", "downgrade", "legacy_downgraded", None, "深度睡眠差值不是时钟异常"),
    "K04": ("环境/容器", "keep", None, None, "device-tree 可读性"),
    "K05": ("环境/容器", "keep", None, None, "/proc/version 可读性"),
    "K06": ("环境/容器", "keep", None, None, "/dev 枚举范围"),
    "K07": ("环境/容器", "keep", None, None, "input devices 可读性"),
    "K08": ("证据/低置信", "downgrade", "insufficient_evidence", None, "可读性取决于厂商策略"),
    "K09": ("环境/容器", "keep", None, None, "uname 暴露宿主内核"),
    "I01": ("环境/身份", "keep", None, None, "指纹内部自洽"),
    "I02": ("环境/身份", "downgrade", "non_discriminative", None, "Xiaomi 官方 ROM 的 DISPLAY 也含 test-keys，不构成矛盾 → 固定 INFO"),
    "I03": ("环境/身份", "keep", None, None, "补丁晚于构建"),
    "I04": ("环境/身份", "keep", None, None, "OTA 指向内网"),
    "I05": ("环境/身份", "keep", None, None, "vsim 属性泄漏"),
    "I06": ("环境/身份", "keep", None, None, "RIL 名自带 vsim"),
    "I07": ("环境/身份", "keep", None, None, "vsim IMEI 可读"),
    "I08": ("环境/身份", "merge", "superseded", "H01", "SoC 一致性并入 H01 来源矩阵"),
    "I09": ("证据/低置信", "downgrade", "non_discriminative", None, "新机型同值"),
    "I10": ("环境/身份", "keep", None, None, "fake_sensor 属性"),
    "I11": ("环境/显示", "downgrade", "non_discriminative", None, "依赖自定义属性（真机 ABSENT），固定 INFO；多来源矩阵留待未来证据（#244）"),
    "H01": ("环境/身份", "keep", None, None, "CPU 拓扑 vs 宣称 SoC（查表）"),
    "H02": ("—", "remove", "non_discriminative", None, "真机同值，无判别力"),
    "H03": ("环境/硬件", "keep", None, None, "相机分辨率声明"),
    "H04": ("环境/硬件", "merge", None, "硬件组", "传感器重复项并入硬件组"),
    "H05": ("环境/硬件", "keep", None, None, "无马达却声明指纹/NFC"),
    "H06": ("环境/身份", "keep", None, None, "厂商私有 feature"),
    "H07": ("环境/硬件", "keep", None, None, "GL 渲染器与 SoC 厂商不符"),
    "H09": ("环境/硬件", "merge", None, "硬件组", "传感器 vendor 一致性并入硬件组"),
    "B01": ("证据/低置信", "downgrade", "insufficient_evidence", None, "采样不稳定，已 INFO"),
    "CAM01": ("环境/行为", "downgrade", "insufficient_evidence", None, "无权限/无相机时不适用"),
    "RG01": ("环境/区域", "transform", None, "区域一致性矩阵", "多来源记录，冲突才提示"),
    "RG02": ("证据/低置信", "downgrade", "non_discriminative", None, "中英混用常见"),
    "ATT01": ("环境/证明", "keep", None, None, "证明链存在性"),
    "ATT02": ("证据/低置信", "downgrade", "insufficient_evidence", None, "编码无法可靠解析"),
    "R01": ("能力/DRM", "transform", "deferred", "能力验证阶段（延期）", "Widevine 需实际播放验证"),
    "SI01": ("环境/完整性", "keep", None, None, "test-keys 构建"),
    "SI02": ("环境/完整性", "keep", None, None, "Frida 端口"),
    "SI03": ("环境/完整性", "keep", None, None, "hook / 多开包"),
    "SI04": ("环境/完整性", "keep", None, None, "模拟器属性"),
    "N01": ("证据/低置信", "downgrade", "non_discriminative", None, "真机也可能私网"),
    "N02": ("环境/外设", "keep", None, None, "蓝牙名异常"),
    "N03": ("环境/镜像", "keep", None, None, "Launcher3 残留"),
    "S01": ("环境/镜像", "keep", None, None, "NikGapps 痕迹"),
    "S02": ("环境/完整性", "keep", None, None, "su 可见"),
    "S03": ("环境/镜像", "keep", None, None, "云机控制端可见"),
    "S04": ("证据/低置信", "downgrade", "non_discriminative", None, "包可见性受限"),
}

DISPOSITIONS = ("keep", "downgrade", "merge", "transform", "remove")
INFO_REASONS = ("non_discriminative", "insufficient_evidence", "legacy_downgraded",
                "permission_denied", "superseded", "deferred")

DIM_EXAMPLES = {
    "K": "lxcfs 挂载、cgroup 暴露 systemd、`uname()` 泄露宿主内核",
    "I": "`vsim-ril`、虚拟 SIM 属性、内网 OTA、补丁日期矛盾",
    "H": "CPU 拓扑与宣称 SoC 不符、相机全 720p、无马达但有指纹",
    "N": "wlan0 私网地址、蓝牙名是耳机型号",
    "S": "test-keys、Frida 端口、hook 包、模拟器属性",
    "B": "传感器采样特征、相机帧是否逐帧变化",
    "R": "SIM 归属国与系统时区不符",
    "A": "KeyStore 证明链缺失或非硬件级",
}


def build_mapping():
    checks = []
    for cid, cat, name, _fn, _df in score.CHECKS:
        if cid not in DISPOSITION:
            raise SystemExit(f"判据 {cid} 未归类")
        dim, disp, reason, target, note = DISPOSITION[cid]
        checks.append({
            "id": cid,
            "name": name,
            "category": cat,
            "dimension": dim,
            "disposition": disp,
            "info_reason": reason,
            "target": target,
            "note": note,
        })
    return checks


def validate(checks):
    errors = []
    ids = [c["id"] for c in checks]
    known = [x[0] for x in score.CHECKS]
    if len(ids) != len(set(ids)):
        errors.append("存在重复 ID")
    if set(ids) != set(known):
        errors.append(f"ID 集合与 score.CHECKS 不一致：缺 {set(known)-set(ids)}，多 {set(ids)-set(known)}")
    if len(ids) != 46:
        errors.append(f"判据数量 {len(ids)} != 46")
    for c in checks:
        if c["disposition"] not in DISPOSITIONS:
            errors.append(f"{c['id']} 处置非法: {c['disposition']}")
        if c["disposition"] in ("downgrade", "remove") and not c["info_reason"]:
            errors.append(f"{c['id']} 需要原因码")
        if c["info_reason"] and c["info_reason"] not in INFO_REASONS:
            errors.append(f"{c['id']} 原因码非法: {c['info_reason']}")
        if c["disposition"] in ("merge", "transform") and not c["target"]:
            errors.append(f"{c['id']} 缺少目标")
    # 运行时会产出 INFO 的判据必须有原因码（#42）
    by_id = {c["id"]: c for c in checks}
    for cid in getattr(score, "INFO", set()):
        if cid not in by_id:
            continue
        if not by_id[cid]["info_reason"]:
            errors.append(f"{cid} 运行时会产出 INFO，但缺少 info_reason")
    return errors


def stats_block(checks):
    cnt = Counter(c["disposition"] for c in checks)
    rows = ["| 处置 | 数量 |", "|---|---|"]
    for d in DISPOSITIONS:
        rows.append(f"| {d} | {cnt.get(d, 0)} |")
    rows.append(f"| **合计** | **{len(checks)}** |")
    return "\n".join(rows)


def mapping_table(checks):
    rows = ["| ID | 原类别 | 检测点 | Phase 1 归类 | 处置 | 原因 / 目标 |", "|---|---|---|---|---|---|"]
    for c in checks:
        # 原因码与目标可能同时存在（如 merge 到 H01 且原因为 superseded），都要展示
        extra = " → ".join(x for x in (c["info_reason"], c["target"]) if x) or "—"
        rows.append("| `%s` | %s | %s | %s | %s | %s |" % (
            c["id"], score.CATS.get(c["category"], c["category"]), c["name"],
            c["dimension"], c["disposition"], extra))
    return "\n".join(rows)


def dimensions_block():
    cnt = Counter(x[1] for x in score.CHECKS)
    total = sum(cnt.values())
    # 计分口径必须与产品一致（规则集 1.3.0+ 固定分母：score.scored_ids()），
    # 不能用"非 INFO 项数"——那会把采集可用性判据算进分母，正是 P0 修复掉的口径。
    scored_count = len(score.scored_ids())
    rows = [f"{total} 项采集、{scored_count} 项计分，覆盖 {len(score.CATS)} 个维度：",
            "", "| 维度 | 项数 | 例子 |", "|---|---|---|"]
    for code, label in score.CATS.items():
        rows.append(f"| {label} | {cnt.get(code, 0)} | {DIM_EXAMPLES.get(code, '')} |")
    return "\n".join(rows)


def replace_block(text, begin, end, body):
    i = text.find(begin)
    j = text.find(end)
    if i < 0 or j < 0:
        raise SystemExit(f"找不到标记 {begin} / {end}")
    return text[:i + len(begin)] + "\n" + body + "\n" + text[j:]


def main():
    check_only = "--check" in sys.argv
    checks = build_mapping()
    errors = validate(checks)
    if errors:
        print("[FAIL] 映射校验失败：")
        for e in errors:
            print("  -", e)
        return 1

    mapping = {
        "version": 1,
        "ruleset": score.RULESET_VERSION,
        "source": "score.CHECKS",
        "dimensions": score.CATS,
        "checks": checks,
        "stats": dict(Counter(c["disposition"] for c in checks)),
    }
    mapping_text = json.dumps(mapping, ensure_ascii=False, indent=2) + "\n"

    readme_text = replace_block(
        open(README, encoding="utf-8").read(),
        "<!-- DIMENSIONS:BEGIN -->", "<!-- DIMENSIONS:END -->", dimensions_block())
    design_text = replace_block(
        open(DESIGN, encoding="utf-8").read(),
        "<!-- STATS:BEGIN -->", "<!-- STATS:END -->", stats_block(checks))
    design_text = replace_block(
        design_text, "<!-- MAPPING:BEGIN -->", "<!-- MAPPING:END -->", mapping_table(checks))

    targets = [
        (MAPPING_JSON, mapping_text),
        (README, readme_text),
        (DESIGN, design_text),
    ]
    if check_only:
        bad = [p for p, t in targets if not os.path.exists(p) or open(p, encoding="utf-8").read() != t]
        if bad:
            print("[FAIL] 以下文件与判据定义不一致，请运行 python3 scripts/sync_docs.py：")
            for p in bad:
                print("  -", os.path.relpath(p, ROOT))
            return 1
        print("[PASS] 文档与判据定义一致")
        return 0

    for p, t in targets:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(t)
    print(f"[OK] 已生成 {os.path.relpath(MAPPING_JSON, ROOT)} 并同步 README / phase1-design.md")
    print("  处置统计:", dict(Counter(c['disposition'] for c in checks)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
