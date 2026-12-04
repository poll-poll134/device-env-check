#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成证据索引 docs/evidence-index.md（样例 ↔ 证据记录 ↔ 分数）。

用途：审计/归因时快速定位样本（设备、版本、规则指纹、分数、对应证据记录）。
只读现有文件，不改评分。

用法：
    python3 scripts/gen_evidence_index.py           # 写入
    python3 scripts/gen_evidence_index.py --check   # 校验是否最新
"""
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score  # noqa: E402

OUT = os.path.join(ROOT, "docs", "evidence-index.md")


def probe_meta(path):
    kv = score.parse(path)
    return kv


def compute(kv):
    rows = score.evaluate(kv)
    scored = [r for r in rows if r[0] in score.scored_ids()]
    hits = sum(1 for r in scored if r[3] == "HIT")
    d = len(score.scored_ids())
    return hits, d, round((d - hits) / d * 100, 1) if d else 0.0


def evidence_records():
    """data 文件名 → 引用它的证据记录（相对路径）。"""
    m = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "docs", "evidence", "*.md"))):
        rel = os.path.relpath(p, ROOT)
        text = open(p, encoding="utf-8", errors="replace").read()
        for data in glob.glob(os.path.join(ROOT, "docs", "evidence", "data", "*-probe.txt")):
            base = os.path.basename(data)
            if base in text:
                m.setdefault(base, []).append(rel)
    return m


def record_ruleset(records):
    """从证据记录里读采集时规则集（版本/指纹）；无记录返回 None。"""
    import re
    for rel in records:
        try:
            text = open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        m = re.search(r"规则集 \| ([0-9.]+) / `([0-9a-f]+)`", text)
        if m:
            return (m.group(1), m.group(2))
    return None


def build():
    recs = evidence_records()
    rows = []
    for p in sorted(glob.glob(os.path.join(ROOT, "docs", "evidence", "data", "*-probe.txt"))):
        base = os.path.basename(p)
        kv = probe_meta(p)
        hits, d, idx = compute(kv)
        rows.append({
            "file": base,
            "model": kv.get("B_MODEL", "?"),
            "brand": kv.get("B_MANUFACTURER", "?"),
            "probe": kv.get("PROBE_VERSION", "?"),
            "os": kv.get("B_RELEASE", ""),
            "hits": hits,
            "scored": d,
            "index": idx,
            "records": recs.get(base, []),
            "record_ruleset": record_ruleset(recs.get(base, [])),
        })
    return rows


def to_markdown(rows):
    import score as _s
    lines = [
        "# 证据索引（自动生成）",
        "",
        f"> 由 `scripts/gen_evidence_index.py` 生成；样本 {len(rows)} 份，"
        f"当前规则集 {_s.RULESET_VERSION}（`{_s.ruleset_fingerprint()}`）。",
        "> 分数按**当前规则集**重算；历史版本当时分数见对应证据记录。",
        "",
        "| 样本 | 设备 | 系统 | 探针 | 采集时规则集 | 命中/计分 | 当前规则指数 | 证据记录 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        recs = "、".join(
            f"[{os.path.basename(x)}]({os.path.relpath(x, 'docs')})" for x in r["records"]
        ) or "（未引用）"
        rs = r.get("record_ruleset")
        rs_text = f"{rs[0]} / `{rs[1][:8]}…`" if rs else "-"
        lines.append(
            f"| `{r['file']}` | {r['brand']} {r['model']} | {r['os']} | {r['probe']} | "
            f"{rs_text} | {r['hits']}/{r['scored']} | {r['index']} | {recs} |")
    lines += ["", "## 说明", "",
              "- 「当前规则指数」按现行规则集重算，**不等同于**该样本当时发布的分数；",
              "- 跨规则集不可直接比较（见 `docs/release-verification.md` 与报告口径）；",
              "- 未引用样本通常是合成/边界夹具，需人工确认后使用。"]
    return "\n".join(lines) + "\n"


def main():
    text = to_markdown(build())
    if "--check" in sys.argv:
        cur = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if cur != text:
            print("[FAIL] docs/evidence-index.md 不是最新，请运行 python3 scripts/gen_evidence_index.py")
            return 1
        print("[PASS] 证据索引最新")
        return 0
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"written: docs/evidence-index.md（{len(build())} 份样本）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
