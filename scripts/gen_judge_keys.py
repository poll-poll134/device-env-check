#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 docs/collect-key-map.json 生成 App 侧判据依赖表（单一数据源，避免双份漂移）。

输出：apk/src/com/dsh/probe/JudgeKeys.kt
校验：tests/judge_keys_test.py 会比对生成结果与 JSON 是否一致。
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "docs", "collect-key-map.json")
OUT = os.path.join(ROOT, "apk", "src", "com", "dsh", "probe", "JudgeKeys.kt")


def main():
    keys = json.load(open(SRC, encoding="utf-8"))["keys"]
    by_check = {}
    for key, meta in keys.items():
        if meta.get("role") != "judge":
            continue
        for cid in meta.get("used_by") or []:
            by_check.setdefault(cid, []).append(key)
    import sys
    sys.path.insert(0, ROOT)
    import score as _score
    scored_ids = _score.scored_ids()
    availability = sorted(_score.AVAILABILITY)
    lines = [
        "package com.dsh.probe",
        "",
        "/**",
        " * 判据依赖的采集键（由 scripts/gen_judge_keys.py 从 docs/collect-key-map.json 生成）。",
        " *",
        " * 单一数据源：不要手改本文件；修改 JSON 后重新生成，tests/judge_keys_test.py 会校验一致性。",
        " */",
        "object JudgeKeys {",
        "    /** 证据充分性阈值：依赖键中至少一半可用，视为该判据有证据（与 score.py 一致） */",
        "    const val EVIDENCE_KEY_RATIO = 0.5",
        "    /** 可判定阈值：有证据判据占比低于该值时不给相对指数（#44） */",
        "    const val MIN_ASSESSABLE_RATIO = 0.6",
        "",
        "    val MAP: Map<String, List<String>> = mapOf(",
    ]
    for cid in sorted(by_check):
        arr = ", ".join(f'"{k}"' for k in sorted(by_check[cid]))
        lines.append(f'        "{cid}" to listOf({arr}),')
    lines += ["    )", ""]
    lines.append("    /** 固定计分集（规则集 1.3.0，P0 裁定方案 A）：不随采集可用性变化 */")
    lines.append("    val SCORED_IDS: Set<String> = setOf(")
    for cid in scored_ids:
        lines.append(f'        "{cid}",')
    lines.append("    )")
    lines.append("")
    lines.append("    /** 固定 INFO 原因码（与 score.py INFO_REASON 一致，供报告解释证据缺口） */")
    lines.append("    val INFO_REASON: Map<String, String> = mapOf(")
    for cid in sorted(_score.INFO_REASON):
        lines.append(f'        "{cid}" to "{_score.INFO_REASON[cid]}",')
    lines.append("    )")
    lines.append("")
    lines.append("    /** 采集可用性判据（方案 B）：不计分，单独展示 */")
    lines.append("    val AVAILABILITY: Set<String> = setOf(")
    for cid in availability:
        lines.append(f'        "{cid}",')
    lines.append("    )")
    lines.append("}")
    lines.append("")
    open(OUT, "w", encoding="utf-8").write("\n".join(lines))
    print(f"written: {OUT}（{len(by_check)} 个判据）")


if __name__ == "__main__":
    main()
