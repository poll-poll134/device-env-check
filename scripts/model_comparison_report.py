#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量离线模型对照报告（#158 交付 5）

对仓库内**当前规则版本**的历史证据样本，逐一输出：
当前指数（legacy）/ 证据区间 / 主题聚合指数 / 未知项 / 重复放大，
并生成 markdown 对照文档（docs/architecture/2026-12-02-model-comparison.md）。

约束：只读；不修改 score.py、规则集、报告指数；不用于解释客户历史分数（#156）。

用法：
    python3 scripts/model_comparison_report.py            # 写入 markdown
    python3 scripts/model_comparison_report.py --check    # 校验是否最新
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import score  # noqa: E402
import score_model_preview as preview  # noqa: E402

OUT = os.path.join(ROOT, "docs", "architecture", "2026-12-02-model-comparison.md")


def probe_version(path):
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("PROBE_VERSION="):
            return line.strip().split("=", 1)[1]
    return "0"


def collect():
    rows = []
    for p in sorted(glob.glob(os.path.join(ROOT, "docs", "evidence", "data", "*-probe.txt"))):
        ver = probe_version(p)
        nums = [int(x) for x in re.findall(r"\d+", ver)[:3]] or [0]
        if tuple(nums) < (1, 18, 0):
            continue   # 只对照当前规则版本（1.3.1）的样本
        r = preview.preview(p)
        r["probe_version"] = ver
        rows.append(r)
    return rows


def build_markdown(rows):
    fp = score.ruleset_fingerprint()
    lines = [
        "# 全量离线模型对照（#158 交付 5，设计阶段）",
        "",
        f"> 规则集 {score.RULESET_VERSION} / `{fp}`；样本：`docs/evidence/data/` 中 "
        f"PROBE_VERSION ≥ 1.18.0 的 {len(rows)} 份。",
        "> **只读对照**：不改变正式评分；不用于解释客户历史分数（#156 需客户原始数据）。",
        "> 生成脚本：`scripts/model_comparison_report.py`（门禁：`tests/model_comparison_report_test.py`）",
        "",
        "## 1. 逐样本对照",
        "",
        "| 样本 | 计分 | 命中 | 未知 | 主题命中 | 重复放大 | 当前指数 | 证据区间 | 主题指数 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        if not r["assessable"]:
            lines.append(f"| `{r['probe']}` | {r['scored']} | — | {len(r['unknown'])} | — | — | 抑制 | 抑制 | 抑制 |")
            continue
        lo, hi = r["safety_range"]
        lines.append(
            f"| `{r['probe']}` | {r['scored']} | {r['hits']} | {len(r['unknown'])} | "
            f"{r['families_hit']} | **{r['duplicate_amplification']}** | {r['current_index']} | "
            f"{lo}–{hi} | {r['family_index']} |")

    ok = [r for r in rows if r["assessable"]]
    lines += ["", "## 2. 汇总", ""]
    if ok:
        amps = [r["duplicate_amplification"] for r in ok]
        unk = [len(r["unknown"]) for r in ok]
        lines += [
            f"- 可评估样本：{len(ok)} / {len(rows)}；抑制：{len(rows) - len(ok)}",
            f"- 重复放大（命中数 − 主题命中数）：平均 **{sum(amps)/len(amps):.1f}**，"
            f"最大 **{max(amps)}**，为 0 的样本 {sum(1 for a in amps if a == 0)} 个",
            f"- 未知项：平均 {sum(unk)/len(unk):.1f}，最大 {max(unk)}",
            "- 证据区间宽度：平均 "
            f"{sum(r['current_index'] - r['safety_range'][0] for r in ok)/len(ok):.1f} 分",
        ]
    else:
        lines.append("- 没有可评估样本")

    lines += ["", "## 3. 解读（设计阶段）", ""]
    lines += [
        "1. **主题聚合会显著改变排序**：命中数相同的样本，主题命中数可能差很多；"
        "按命中计分会把同一根因算多次（vSIM、构建来源、传感器三组最明显）。",
        "2. **当前指数偏乐观**：未知项按\"未命中\"参与指数，证据区间把未知按风险计入后下限明显下移；"
        "覆盖不足的样本应直接不给数值。",
        "3. **未知 ≠ 安全**：`ABSENT` 属性、权限拒绝、采集失败都可能是\"看不到\"而非\"不存在\"。",
        "",
        "## 4. 边界与下一步",
        "",
        "- 本报告只用于模型设计评审，不改变正式输出；",
        "- 若要进入实施，需要：规则集 2.0 提案 + App/CLI 双实现 + 历史基线重建（另行评审）；",
        "- 客户 Redmi 77→90.3 的归因仍按 #156 处理，需客户旧/新原始数据。",
    ]
    return "\n".join(lines) + "\n"


def main():
    rows = collect()
    text = build_markdown(rows)
    if "--check" in sys.argv:
        cur = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if cur != text:
            print("[FAIL] 对照报告不是最新，请运行 python3 scripts/model_comparison_report.py")
            return 1
        print("[PASS] 对照报告与样本一致")
        return 0
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"written: {os.path.relpath(OUT, ROOT)}（{len(rows)} 份样本）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
