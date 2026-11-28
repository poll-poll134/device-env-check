#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 步骤引用完整性校验

防止 workflow 里引用了仓库中不存在的脚本/测试文件（这类问题在分支合并、
拆分 PR 时很容易出现：某个步骤属于另一个尚未合并的分支）。

检查范围：
- `python3 <repo 路径>`、`bash <repo 路径>`、`./<repo 路径>`
- 只校验仓库内相对路径（以 tests/ scripts/ gate/ apk/ docs/ 开头，或以 ./ 开头）
- 忽略 /tmp/ 等绝对路径与变量（$、`）
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, ".github/workflows/ci.yml")

if not os.path.exists(WF):
    print("[FAIL] 未找到 ci.yml")
    sys.exit(1)

text = open(WF, encoding="utf-8").read()
PREFIXES = ("tests/", "scripts/", "gate/", "apk/", "docs/", "baselines/")

refs = set()
for m in re.finditer(r"(?:python3|bash|sh|java -jar)?\s*(\./[A-Za-z0-9_./-]+|[A-Za-z0-9_./-]+\.(?:py|sh))", text):
    p = m.group(1)
    if p.startswith("./"):
        p = p[2:]
    elif not p.startswith(PREFIXES):
        continue
    if any(c in p for c in "$`*"):
        continue
    refs.add(p)

fails = 0
checked = 0
for p in sorted(refs):
    if not p.startswith(PREFIXES):
        continue
    path = os.path.join(ROOT, p)
    checked += 1
    if not os.path.exists(path):
        print(f"  [FAIL] ci.yml 引用了不存在的文件: {p}")
        fails += 1
        continue
    if p.endswith(".sh") and not os.access(path, os.X_OK) and ("bash " in text or f"./{p}" in text):
        print(f"  [FAIL] 脚本没有可执行权限: {p}")
        fails += 1

# ---- 结构检查：内联 run 后面不得再跟更深缩进的行（曾把新步骤插进 run 块，
#      导致 `run: |` 变成空块、脚本行被挂到下一个 step 上，workflow 解析失败）----
lines = text.splitlines()
step_indent = None
prev_run_inline = False
for i, line in enumerate(lines):
    if not line.strip():
        continue
    indent = len(line) - len(line.lstrip())
    stripped = line.lstrip()
    if indent == 6 and stripped.startswith("- "):
        step_indent = 6
        prev_run_inline = False
        continue
    if step_indent is None:
        continue
    if indent <= step_indent:
        prev_run_inline = False
        continue
    if stripped.startswith("run:"):
        value = stripped[len("run:"):].strip()
        prev_run_inline = bool(value) and value not in ("|", ">", "|-", ">-")
        continue
    if prev_run_inline:
        print(f"  [FAIL] ci.yml:{i+1} 内联 run 之后出现更深缩进行，YAML 结构已损坏")
        fails += 1
        break

# ---------------- 步骤归属校验 ----------------
# 合并多个分支时，并集脚本可能把步骤插到错误的 job（曾把 CLI 测试插进 gate-tests、
# N_IFACES 插进 kotlin-parity）。这里按"每个 job 允许出现的工具"做语义校验。
def _job_blocks(text):
    jobs, cur = {}, None
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^  ([a-z][a-z0-9-]*):$", line)
        if m:
            cur = m.group(1)
            jobs[cur] = []
            i += 1
            continue
        if cur:
            rm = re.match(r"^\s+run: (.*)", line)
            if rm:
                v = rm.group(1).strip()
                if v in ("|", ">", "|-", ">-"):
                    i += 1
                    block = []
                    while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > 8):
                        block.append(lines[i].strip())
                        i += 1
                    jobs[cur].append("\n".join(block))
                    continue
                jobs[cur].append(v)
        i += 1
    return jobs


def _doc_job_claims():
    """读取验收文档 §7 的「job（N 项）」声明"""
    acc = os.path.join(ROOT, "docs/b0-acceptance.md")
    if not os.path.exists(acc):
        return {}
    body = open(acc, encoding="utf-8").read()
    return {m.group(1): int(m.group(2))
            for m in re.finditer(r"\| `([a-z-]+)`（(\d+) 项）", body)}


jobs = _job_blocks(text)
RULES = {
    # job: (禁止出现的片段, 说明)
    "python-checks": (("kotlinc", "javac", "java -jar"), "纯 Python 检查，不应编译 Kotlin/Java"),
    "gate-tests": (("python3 tests/",), "Gate/探针采集测试，不应跑 Python 测试"),
    "kotlin-parity": (("python3 tests/", "javac "), "双实现/变异/脱敏，不应跑 Python 测试或 javac"),
}
for job, (forbidden, why) in RULES.items():
    if job not in jobs:
        print(f"  [FAIL] ci.yml 缺少 job: {job}")
        fails += 1
        continue
    bad = []
    for body in jobs[job]:
        for frag in forbidden:
            if frag in body:
                bad.append(frag)
    if bad:
        print(f"  [FAIL] {job} 含不属于该 job 的命令 {sorted(set(bad))}：{why}")
        fails += 1
    else:
        print(f"  PASS  {job} 步骤归属正确")

# 文档 §7 声明的项数必须等于实际 run 步骤数（防止加测试后文档过期）
_claims = _doc_job_claims()
if not _claims:
    print("  [FAIL] 验收文档 §7 未找到 job 项数声明")
    fails += 1
for _job, _claimed in _claims.items():
    _actual = len(jobs.get(_job, []))
    if _claimed != _actual:
        print(f"  [FAIL] 文档声明 {_job} {_claimed} 项，实际 {_actual} 项")
        fails += 1
    else:
        print(f"  PASS  {_job} 项数与文档一致（{_actual}）")

if fails:
    print(f"[FAIL] {fails} 处 CI 引用/结构问题（检查 {checked} 个路径）")
    sys.exit(1)
print(f"[PASS] CI 步骤引用的 {checked} 个仓库文件均存在，且步骤结构正常")
