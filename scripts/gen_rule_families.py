#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成机器可读判据映射（#158 交付 2）

把「判据 → 风险主题 / 必需证据键 / 同源判据 / 验证状态 / 权重依据」固化为
`docs/rule-families.json`，供评分模型设计、报告解释与后续聚合去重使用。

数据来源（单一事实来源，避免再造配置）：
  - score.py: CHECKS / INFO / AVAILABILITY / HARD / scored_ids()
  - apk/src/com/dsh/probe/JudgeKeys.kt: MAP（判据 → 依赖采集键）
  - docs/check-mapping.json: 维度与处置
  - 本脚本内 RISK_FAMILIES / RELATED_GROUPS / VERIFICATION（人工维护，需评审）

本脚本**不改变任何评分行为**，只产出映射文件。
校验：tests/rule_families_test.py

用法：
    python3 scripts/gen_rule_families.py            # 写入
    python3 scripts/gen_rule_families.py --check    # 只校验是否最新
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "rule-families.json")
sys.path.insert(0, ROOT)
import score  # noqa: E402

# 风险主题（产品语义，不是技术分类）。每个判据必须且只能属于一个主主题。
RISK_FAMILIES = {
    "container_virtualization": "容器 / 虚拟化隔离缺失（挂载、cgroup、内核路径、uname）",
    "virtual_sim": "虚拟 SIM / vSIM 栈痕迹（属性、RIL 实现、可读 IMEI）",
    "vendor_image_forgery": "厂商镜像伪造注入（fake_sensor、RK 私有 feature）",
    "build_provenance": "构建来源与 OTA/包管理异常（test-keys、补丁、桌面、系统包）",
    "hardware_profile": "硬件档案与宣称不符（SoC 拓扑、平台代际、渲染器、显示）",
    "camera_media": "相机/媒体真实性（假相机帧、DRM 可用性、相机分辨率）",
    "sensor_attestation": "传感器与设备证明（重复传感器、vendor 单调、KeyStore 链）",
    "runtime_integrity": "运行时完整性（root、hook、多开、模拟器属性）",
    "region_network": "区域与网络配置矛盾（SIM/时区、私网 wlan、蓝牙名）",
}

# rule_id → (family, applicability)
FAMILY_OF = {
    # 容器 / 虚拟化
    "K01": "container_virtualization", "K02": "container_virtualization",
    "K03": "container_virtualization", "K04": "container_virtualization",
    "K05": "container_virtualization", "K06": "container_virtualization",
    "K07": "container_virtualization", "K08": "container_virtualization",
    "K09": "container_virtualization",
    # vSIM
    "I05": "virtual_sim", "I06": "virtual_sim", "I07": "virtual_sim",
    # 厂商镜像伪造
    "I10": "vendor_image_forgery", "H06": "vendor_image_forgery",
    # 构建来源 / OTA / 包管理
    "I01": "build_provenance", "I02": "build_provenance", "I03": "build_provenance",
    "I04": "build_provenance", "I09": "build_provenance", "SI01": "build_provenance",
    "S01": "build_provenance", "S03": "build_provenance", "S04": "build_provenance",
    "N03": "build_provenance",
    # 硬件档案
    "H01": "hardware_profile", "H07": "hardware_profile", "I08": "hardware_profile",
    "H02": "hardware_profile",
    # 相机 / 媒体
    "CAM01": "camera_media", "H03": "camera_media", "R01": "camera_media",
    # 传感器 / 证明
    "H04": "sensor_attestation", "H05": "sensor_attestation", "H09": "sensor_attestation",
    "B01": "sensor_attestation", "ATT01": "sensor_attestation",
    "ATT02": "sensor_attestation",
    # 运行时完整性
    "SI02": "runtime_integrity", "SI03": "runtime_integrity",
    "SI04": "runtime_integrity", "S02": "runtime_integrity",
    # 区域 / 网络
    "RG01": "region_network", "RG02": "region_network",
    "N01": "region_network", "N02": "region_network",
    # 显示身份
    "I11": "hardware_profile",
}

# 同源判据组：同一根因的多条证据（聚合时不得机械重复放大）
RELATED_GROUPS = {
    "vsim_stack": ["I05", "I06", "I07"],
    "rk_injected_image": ["I10", "H06"],
    "container_paths": ["K01", "K02", "K04", "K05", "K06", "K07", "K09"],
    "build_mismatch": ["I01", "I02", "I03", "SI01", "S01", "S04", "N03", "S03"],
    "camera_authenticity": ["CAM01", "H03"],
    "sensor_duplication": ["H04", "H09"],
    "attestation_chain": ["ATT01", "ATT02"],
    "runtime_hooks": ["SI02", "SI03", "SI04", "S02"],
    "region_config": ["RG01", "RG02", "N01"],
}

# 验证状态（来自 2026-12-01/02 真实证据）：
#   durable  = 容器重建前后均命中（相对耐久）
#   fragile  = 只在注入伪环境存在时命中（环境注入型）
#   unknown  = 尚无跨环境对照证据
VERIFICATION = {
    "durable": ["I03", "H01", "H03", "H05", "N02", "N03", "RG01", "S01"],
    "fragile": ["I04", "I05", "I06", "I07", "I10", "H06"],
}

WEIGHT_BASIS = "equal_uncalibrated（等权，未校准；#158 设计阶段不赋予概率/置信度）"


def judge_keys():
    """从 JudgeKeys.kt 读取判据 → 依赖键（单一事实来源）。"""
    path = os.path.join(ROOT, "apk", "src", "com", "dsh", "probe", "JudgeKeys.kt")
    text = open(path, encoding="utf-8").read()
    m = re.search(r"val MAP: Map<String, List<String>> = mapOf\((.*?)\n    \)", text, re.S)
    out = {}
    if not m:
        return out
    for line in m.group(1).splitlines():
        mm = re.match(r'\s*"([A-Z0-9_]+)" to listOf\((.*)\),?\s*$', line)
        if mm:
            out[mm.group(1)] = re.findall(r'"([A-Za-z0-9_.\-]+)"', mm.group(2))
    return out


def dimension_map():
    try:
        data = json.load(open(os.path.join(ROOT, "docs", "check-mapping.json"), encoding="utf-8"))
        return {c["id"]: c.get("dimension") for c in data["checks"]}
    except Exception:
        return {}


def build():
    keys = judge_keys()
    dims = dimension_map()
    verification = {}
    for cid in VERIFICATION["durable"]:
        verification[cid] = "durable"
    for cid in VERIFICATION["fragile"]:
        verification[cid] = "fragile"

    rules = []
    for cid, cat, name, _vf, _df in score.CHECKS:
        fam = FAMILY_OF.get(cid)
        if not fam:
            raise SystemExit(f"[FAIL] 判据 {cid} 未分配风险主题，请在 FAMILY_OF 中补充")
        rules.append({
            "rule_id": cid,
            "name": name,
            "category": cat,
            "dimension": dims.get(cid),
            "risk_family": fam,
            "scored": cid in score.scored_ids(),
            "fixed_info": cid in score.INFO,
            "availability": cid in score.AVAILABILITY,
            "hard": cid in score.HARD,
            "required_keys": keys.get(cid, []),
            # 当前实现事实：coverage() 以"依赖键可用比例 ≥ 阈值"判定是否有证据
            # （score.py coverage(); 阈值 JudgeKeys.EVIDENCE_KEY_RATIO=0.5），
            # 不是"任意一个键可用"；这是统一启发式，逐判据未单独证明。
            "evidence_condition": ("required_keys_usable_ratio >= threshold"
                                   if keys.get(cid) else "no_dependency_declared"),
            "evidence_threshold": 0.5,
            "evidence_uniform_ratio_heuristic": True,
            "weight_basis": WEIGHT_BASIS,
            "related_rules": [x for group in RELATED_GROUPS.values() if cid in group for x in group if x != cid],
            "related_groups": [g for g, members in RELATED_GROUPS.items() if cid in members],
            "verification": verification.get(cid, "unknown"),
            "applicability": "all_devices" if cid not in score.AVAILABILITY else "readability_probe",
        })

    return {
        "version": 1,
        "source": "score.CHECKS + JudgeKeys.MAP + check-mapping.json（本文件由脚本生成）",
        "note": ("#158 交付 2：判据 → 风险主题/证据键/同源组/验证状态/权重依据。"
                 "当前权重一律等权未校准；本文件不改变评分行为。"),
        "weights": {"model": "equal_uncalibrated", "recalibrated": False},
        "risk_families": RISK_FAMILIES,
        "related_groups": RELATED_GROUPS,
        "rules": rules,
    }


def main():
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        cur = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if cur != text:
            print("[FAIL] docs/rule-families.json 不是最新，请运行 python3 scripts/gen_rule_families.py")
            return 1
        print("[PASS] 判据映射与代码一致")
        return 0
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"written: {os.path.relpath(OUT, ROOT)}（{len(build()['rules'])} 条判据）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
