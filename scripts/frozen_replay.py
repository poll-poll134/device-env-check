#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""冻结规则版本重放与四格矩阵（#156 P0 工具）

用户已确认现场对照计划（v1.7.5 → v1.18.0，各 3 轮）。本工具在**不改变工作区**的前提下：

1. 用 git worktree 检出指定 tag，调用该版本**自带的 score.py** 重放任意探针输入；
2. 支持「两份输入 × 两个版本」的四格矩阵，逐判据对比 verdict 与计分资格；
3. 保留旧实现的分母与取整方式（**不拿当前固定 31 分母代替旧实现**）。

用法：
    # 单格重放
    python3 scripts/frozen_replay.py --tag v1.7.5 --probe docs/evidence/data/x.txt --json out.json

    # 四格矩阵（输入 A/B × 版本 old/new）
    python3 scripts/frozen_replay.py --old v1.7.5 --new v1.18.0 \
        --probe A.txt --probe B.txt --md matrix.md --json matrix.json

矩阵输出：
  - 每格：规则集版本/指纹、计分分母、命中数、指数
  - 逐判据四格 verdict 表
  - 差异分类：scope（旧计分、新不计分）/ impl（同输入换实现）/ input（同实现换输入）/ unknown
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(tempfile.gettempdir(), "dsh-frozen")


def sh(cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"[FAIL] {' '.join(cmd)}\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
    return r


def worktree(tag):
    """确保 tag 的 worktree 存在（缓存在 /tmp/dsh-frozen/<tag>）。"""
    os.makedirs(CACHE, exist_ok=True)
    # tag 可能含 /，替换为 _ 作为目录名
    safe = tag.replace("/", "_")
    path = os.path.join(CACHE, safe)
    if not os.path.isdir(os.path.join(path, ".git")) and not os.path.exists(os.path.join(path, "score.py")):
        sh(["git", "worktree", "add", "--detach", "--force", path, tag], cwd=ROOT)
    if not os.path.exists(os.path.join(path, "score.py")):
        raise SystemExit(f"[FAIL] {tag} 没有 score.py")
    return path


def worktree_commit(commit):
    """按 commit 检出 worktree（缓存），用于精确重放当时代码。"""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, "commit-" + commit)
    if not os.path.exists(os.path.join(path, "score.py")):
        sh(["git", "worktree", "add", "--detach", "--force", path, commit], cwd=ROOT)
    return path


def run_commit(commit, probe):
    """用该 commit 自带的 score.py 重放（证据记录审计用）。"""
    path = worktree_commit(commit)
    probe = os.path.abspath(probe)
    out = os.path.join(tempfile.mkdtemp(prefix="frozen-c-"), "s.json")
    r = sh([sys.executable, "score.py", probe, "--json", out], cwd=path, check=False)
    if r.returncode not in (0, 1) or not os.path.exists(out):
        raise SystemExit(f"[FAIL] commit {commit} 重放失败（exit {r.returncode}）\n{r.stderr[-400:]}")
    d = json.load(open(out, encoding="utf-8"))
    rs = d.get("ruleset")
    if not rs:
        # 早期版本 JSON 没有 ruleset 字段：直接在该 worktree 里计算
        code = ("import json,score;"
                "print(json.dumps({'version':score.RULESET_VERSION,"
                "'fingerprint':score.ruleset_fingerprint(),"
                "'checks':len(score.CHECKS)}))")
        rr = sh([sys.executable, "-c", code], cwd=path, check=False)
        try:
            rs = json.loads(rr.stdout.strip().splitlines()[-1])
        except Exception:
            rs = None
    return {
        "commit": commit,
        "ruleset": rs,
        "total": d.get("total"),
        "hit": d.get("hit"),
        "score": d.get("score"),
        "rows": {x["id"]: x["verdict"] for x in d.get("rows", [])},
    }


def impl_meta(tag):
    """从冻结版本源码提取规则集版本、INFO/AVAILABILITY 集合与判据数。"""
    path = worktree(tag)
    src = open(os.path.join(path, "score.py"), encoding="utf-8").read()
    rv = re.search(r'^RULESET_VERSION = "([^"]+)"', src, re.M)
    info = re.search(r"^INFO = \{(.*?)\}", src, re.M | re.S)
    avail = re.search(r"^AVAILABILITY = \{(.*?)\}", src, re.M | re.S)
    ids = re.findall(r'chk\("([A-Z][A-Z0-9_]+)"', src)
    return {
        "tag": tag,
        "commit": sh(["git", "rev-parse", f"{tag}^{{commit}}"], cwd=ROOT).stdout.strip(),
        "ruleset_version": rv.group(1) if rv else None,
        "info": sorted(re.findall(r'"([A-Z][A-Z0-9_]+)"', info.group(1))) if info else [],
        "availability": sorted(re.findall(r'"([A-Z][A-Z0-9_]+)"', avail.group(1))) if avail else [],
        "checks": ids,
    }


def run(tag, probe):
    """用冻结版本重放，返回解析后的 JSON。"""
    path = worktree(tag)
    probe = os.path.abspath(probe)   # worktree 有自己的 cwd，必须传绝对路径
    out = os.path.join(tempfile.mkdtemp(prefix="frozen-"), "s.json")
    r = sh([sys.executable, "score.py", probe, "--json", out], cwd=path, check=False)
    # 旧/新 score.py 在指数 <85 时以 exit 1 作为 CI 门禁信号；0/1 都算重放成功
    if r.returncode not in (0, 1) or not os.path.exists(out):
        raise SystemExit(f"[FAIL] {tag} 重放 {probe} 失败（exit {r.returncode}）\n"
                         f"{r.stdout[-500:]}\n{r.stderr[-500:]}")
    d = json.load(open(out, encoding="utf-8"))
    rows = {x["id"]: x["verdict"] for x in d.get("rows", [])}
    meta = impl_meta(tag)
    scored = [i for i in meta["checks"] if i not in set(meta["info"])]
    avail = set(meta["availability"])
    scored = [i for i in scored if i not in avail]
    return {
        "tag": tag,
        "probe": os.path.basename(probe),
        "diagnostic": d.get("diagnostics") or {},
        "ruleset": d.get("ruleset"),
        "total": d.get("total"),
        "hit": d.get("hit"),
        "score": d.get("score"),
        "rows": rows,
        "scored_ids": scored,
        "info_ids": [i for i, v in rows.items() if v == "INFO"],
        "coverage": d.get("coverage"),
    }


def probe_labels(probes):
    """给每个输入一个唯一标签：basename 冲突时改用完整路径（Codex P2）。"""
    bases = [os.path.basename(p) for p in probes]
    labels = []
    for p, b in zip(probes, bases):
        labels.append(b if bases.count(b) == 1 else p)
    return labels


def matrix(old, new, probes):
    labels = probe_labels(probes)
    cells = {"old": {}, "new": {}}
    for impl in ("old", "new"):
        tag = old if impl == "old" else new
        cells[impl] = {label: run(tag, p) for label, p in zip(labels, probes)}

    meta_old, meta_new = impl_meta(old), impl_meta(new)
    ids = sorted(set(meta_old["checks"]) | set(meta_new["checks"]))
    names = {}
    for impl in cells.values():
        for c in impl.values():
            for rid in c["rows"]:
                names.setdefault(rid, rid)

    old_scored = set(meta_old["checks"]) - set(meta_old["info"]) - set(meta_old["availability"])
    new_scored = set(meta_new["checks"]) - set(meta_new["info"]) - set(meta_new["availability"])

    probe_names = labels
    rows = []
    for rid in ids:
        row = {"rule_id": rid}
        for impl in ("old", "new"):
            for pn in probe_names:
                c = cells[impl].get(pn)
                row[f"{impl}::{pn}"] = (c["rows"].get(rid) if c else None)
        row["scope"] = ("old_only" if rid in old_scored and rid not in new_scored
                        else "new_only" if rid in new_scored and rid not in old_scored
                        else "both" if rid in old_scored and rid in new_scored else "neither")
        row["flag"] = classify(row, probe_names)
        rows.append(row)

    summary = {
        "old": {p: {k: cells["old"][p][k] for k in ("tag", "ruleset", "total", "hit", "score")}
                for p in probe_names},
        "new": {p: {k: cells["new"][p][k] for k in ("tag", "ruleset", "total", "hit", "score")}
                for p in probe_names},
        "meta": {"old": {k: meta_old[k] for k in ("tag", "commit", "ruleset_version", "checks")},
                 "new": {k: meta_new[k] for k in ("tag", "commit", "ruleset_version", "checks")}},
        "matrix": rows,
    }
    return summary


def classify(row, probe_names):
    """差异分类（保守）：impl / input / scope / none / unknown"""
    a_old, b_old = (row.get(f"old::{p}") for p in probe_names)
    a_new, b_new = (row.get(f"new::{p}") for p in probe_names)
    if row["scope"] == "old_only":
        return "scope"
    if None in (a_old, a_new, b_old, b_new):
        return "unknown"
    # 任一输入出现"同输入换实现"的 verdict 变化，都算 impl（Codex P2）
    if a_old != a_new or b_old != b_new:
        return "impl"
    if a_new != b_new:
        return "input"
    return "none"


def to_markdown(summary):
    pns = list(summary["old"].keys())
    lines = ["# 冻结版本四格矩阵（frozen replay）", ""]
    lines += ["## 每格结果", "", "| 版本 | 输入 | 规则集 | 指纹 | 计分分母 | 命中 | 指数 |",
              "|---|---|---|---|---|---|---|"]
    for impl in ("old", "new"):
        for pn in pns:
            c = summary[impl][pn]
            rs = c["ruleset"] or {}
            lines.append(f"| {c['tag']} | `{pn}` | {rs.get('version')} | {rs.get('fingerprint')} | "
                         f"{c['total']} | {c['hit']} | {c['score']} |")
    lines += ["", "## 逐判据四格 verdict", "",
              "| 判据 | " + " | ".join(f"{i}×{p}" for i in ("old", "new") for p in pns) + " | scope | 分类 |",
              "|---|" + "---|" * (2 * len(pns) + 2)]
    for row in summary["matrix"]:
        cells = " | ".join(str(row.get(f"{i}::{p}")) for i in ("old", "new") for p in pns)
        lines.append(f"| {row['rule_id']} | {cells} | {row['scope']} | {row['flag']} |")
    lines += ["", "## 差异分类统计", ""]
    from collections import Counter
    cnt = Counter(r["flag"] for r in summary["matrix"])
    for k in ("scope", "impl", "input", "none", "unknown"):
        lines.append(f"- {k}: {cnt.get(k, 0)}")
    lines += ["", "> 旧实现的分母与取整由该版本 score.py 产出，未用当前 31 分母替代。"]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag")
    ap.add_argument("--probe", action="append", default=[])
    ap.add_argument("--old")
    ap.add_argument("--new")
    ap.add_argument("--json")
    ap.add_argument("--md")
    a = ap.parse_args()

    if a.tag:
        if not a.probe:
            print("[FAIL] --tag 需要 --probe")
            return 2
        results = {p: run(a.tag, p) for p in a.probe}
        out = {"meta": impl_meta(a.tag), "results": results}
        if a.json:
            open(a.json, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=1))
        print(json.dumps({p: {k: r[k] for k in ("ruleset", "total", "hit", "score")}
                          for p, r in results.items()}, ensure_ascii=False, indent=1))
        return 0

    if not (a.old and a.new and len(a.probe) == 2):
        print("[FAIL] 矩阵模式需要 --old TAG --new TAG --probe A --probe B")
        return 2
    s = matrix(a.old, a.new, a.probe)
    md = to_markdown(s)
    if a.md:
        open(a.md, "w", encoding="utf-8").write(md)
        print(f"已写入 {a.md}")
    else:
        print(md)
    if a.json:
        open(a.json, "w", encoding="utf-8").write(json.dumps(s, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
