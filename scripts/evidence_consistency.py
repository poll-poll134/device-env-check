#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据记录一致性审计：记录声明 vs 样本实际 vs 冻结重放。

检查：
1. 记录声明的 `探针版本` == 样本 `PROBE_VERSION`
2. 记录声明的 `规则集版本/指纹` == 该 commit 实际规则集（用 `git show <commit>:apk/.../BuildInfo.kt` 核对）
3. 记录里的「计分 / 命中 / 相对指数」== 用**冻结版本重放**得到的值（不拿当前分母替代）

用法：
    python3 scripts/evidence_consistency.py            # 全量审计
    python3 scripts/evidence_consistency.py --json out # 机器可读结果
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import frozen_replay as fr  # noqa: E402

SCORE_RE = re.compile(r"采集 (\d+) 项 / 计分 (\d+) / 命中 (\d+) / 相对指数 ([0-9.]+)")


def record_info(md):
    t = open(md, encoding="utf-8").read()
    commit = re.search(r"\| 代码 commit \| `([0-9a-f]{7,40})`", t)
    probe = re.search(r"\| 探针版本 \| ([^ |]+)", t)
    rs = re.search(r"\| 规则集 \| ([0-9.]+) / `([0-9a-f]+)`", t)
    data = re.search(r"docs/evidence/data/([A-Za-z0-9._-]+-probe\.txt)", t)
    sc = SCORE_RE.search(t)
    return {
        "record": os.path.relpath(md, ROOT),
        "commit": commit.group(1) if commit else None,
        "probe": probe.group(1) if probe else None,
        "ruleset": (rs.group(1), rs.group(2)) if rs else None,
        "data": data.group(1) if data else None,
        "score": {"scored": int(sc.group(2)), "hit": int(sc.group(3)),
                  "index": float(sc.group(4))} if sc else None,
    }


def field_issues(info):
    """记录缺少审计必需字段时必须报错，不能静默跳过（Codex P2）。"""
    out = []
    for key, label in (("commit", "代码 commit"), ("probe", "探针版本"),
                       ("ruleset", "规则集版本/指纹"), ("data", "引用样本"),
                       ("score", "计分/命中/指数")):
        if not info.get(key):
            out.append(f"{info['record']}: 缺少或无法解析「{label}」字段")
    return out


def ruleset_at(commit):
    r = os.popen(f"git -C {ROOT} show {commit}:apk/src/com/dsh/probe/BuildInfo.kt 2>/dev/null").read()
    v = re.search(r'RULESET_VERSION = "([^"]+)"', r)
    f = re.search(r'RULESET_FINGERPRINT = "([^"]+)"', r)
    return (v.group(1) if v else None, f.group(1) if f else None)


def tag_for_commit(commit):
    out = os.popen(f"git -C {ROOT} tag --contains {commit} 2>/dev/null").read().split()
    return out[0] if out else None


def probe_version(path):
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("PROBE_VERSION="):
            return line.strip().split("=", 1)[1]
    return None


def audit():
    issues, rows, warnings = [], [], []
    files = sorted(glob.glob(os.path.join(ROOT, "docs/evidence", "*.md")))
    limit = 0
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    if limit:
        files = files[-limit:]
    for md in files:
        info = record_info(md)
        rows.append(info)
        issues.extend(field_issues(info))
        if not info["data"]:
            issues.append(f"{info['record']}: 未引用样本")
            continue
        sample = os.path.join(ROOT, "docs/evidence/data", info["data"])
        if not os.path.exists(sample):
            issues.append(f"{info['record']}: 样本缺失 {info['data']}")
            continue
        pv = probe_version(sample)
        if info["probe"] and pv != info["probe"]:
            issues.append(f"{info['record']}: 探针版本声明 {info['probe']} ≠ 样本 {pv}")
        # 冻结重放：精确到记录里的 commit（不用就近 tag，避免代码漂移）
        if info["commit"]:
            try:
                rep = fr.run_commit(info["commit"], sample)
            except SystemExit as e:
                issues.append(f"{info['record']}: 重放失败（{info['commit']}）：{e}")
                continue
            got = {"scored": rep["total"], "hit": rep["hit"], "index": rep["score"]}
            if info["score"] and got != info["score"]:
                issues.append(f"{info['record']}: 分数声明 {info['score']} ≠ 重放 {got}（commit {info['commit']}）")
            # 记录声明的规则集/指纹 vs 该 commit 实际计算
            if info["ruleset"]:
                actual = (rep["ruleset"]["version"], rep["ruleset"]["fingerprint"])
                if actual != info["ruleset"]:
                    issues.append(f"{info['record']}: 规则集声明 {info['ruleset']} ≠ 该 commit 计算 {actual}")
            # BuildInfo 是否与计算指纹一致（开发中间提交可能滞后；released tag 应一致）
            bi = ruleset_at(info["commit"])
            if bi[1] and rep["ruleset"] and bi[1] != rep["ruleset"]["fingerprint"]:
                warnings.append(f"{info['record']}: BuildInfo 指纹 {bi[1]} ≠ 计算 {rep['ruleset']['fingerprint']}（该 commit 非发布点？）")
    return rows, issues, warnings


def main():
    rows, issues, warnings = audit()
    print(f"记录 {len(rows)} 份，错误 {len(issues)} 项，提示 {len(warnings)} 项")
    for i in issues:
        print(f"  - [错误] {i}")
    for w in warnings:
        print(f"  - [提示] {w}")
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
        json.dump({"rows": rows, "issues": issues, "warnings": warnings}, open(out, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(f"已写入 {out}")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
