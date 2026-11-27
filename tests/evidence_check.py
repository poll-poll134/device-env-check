#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据完整性校验：文档记录与入库原始数据、git 历史必须一致"""
import glob
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0
docs = sorted(glob.glob(os.path.join(ROOT, "docs/evidence/*.md")))
if not docs:
    print("[FAIL] 没有任何证据文档")
    sys.exit(1)

for p in docs:
    text = open(p, encoding="utf-8").read()
    name = os.path.basename(p)

    # 1) 原始数据文件必须存在且 SHA-256 与记录一致
    m = re.search(r"入库副本：`docs/evidence/data/([^`]+)`", text)
    h = re.search(r"入库副本：`docs/evidence/data/[^`]+`\n- 大小：\d+ 字节\n- SHA-256：`([0-9a-f]{64})`", text)
    if not m or not h:
        print(f"  [FAIL] {name}: 缺少原始数据记录")
        fails += 1
        continue
    data_path = os.path.join(ROOT, "docs/evidence/data", m.group(1))
    if not os.path.exists(data_path):
        print(f"  [FAIL] {name}: 数据文件缺失 {m.group(1)}")
        fails += 1
        continue
    actual = hashlib.sha256(open(data_path, "rb").read()).hexdigest()
    if actual != h.group(1):
        print(f"  [FAIL] {name}: SHA-256 不符（记录 {h.group(1)[:16]}，实际 {actual[:16]}）")
        fails += 1

    # 2) commit 必须存在于当前仓库历史
    c = re.search(r"代码 commit \| `([0-9a-f]{6,40})`", text)
    if not c:
        print(f"  [FAIL] {name}: 缺少 commit")
        fails += 1
    else:
        sha = c.group(1)
        r = subprocess.run(["git", "cat-file", "-e", sha], cwd=ROOT, capture_output=True)
        if r.returncode != 0:
            print(f"  [FAIL] {name}: commit {sha} 对象不存在")
            fails += 1
        else:
            # 仅"对象存在"不够：squash/rebase 合并后对象可能残留但不可达，
            # 因此要求它是当前 HEAD 的祖先
            anc = subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"],
                                 cwd=ROOT, capture_output=True)
            if anc.returncode != 0:
                print(f"  [FAIL] {name}: commit {sha} 不是当前提交的祖先"
                      f"（squash/rebase 合并会导致证据不可追溯）")
                fails += 1

    # 3) 正式证据必须从 clean tree 构建（#33）
    if "| 工作树 | clean |" not in text:
        print(f"  [FAIL] {name}: 非 clean tree 构建，不能作为正式证据")
        fails += 1

    # 4) 关键字段齐备
    for field in ("APK SHA-256", "探针版本", "规则集", "相对指数", "源码 diff 摘要"):
        if field not in text:
            print(f"  [FAIL] {name}: 缺少字段 {field}")
            fails += 1

# 4) 验收文档引用的构建 commit 必须与证据一致
acc = os.path.join(ROOT, "docs/b0-acceptance.md")
if os.path.exists(acc) and len(docs) > 0:
    ev_commits = set()
    for p in docs:
        m = re.search(r"代码 commit \| `([0-9a-f]{6,40})`", open(p, encoding="utf-8").read())
        if m:
            ev_commits.add(m.group(1))
    acc_text = open(acc, encoding="utf-8").read()
    missing = [c for c in ev_commits if c not in acc_text]
    if missing:
        print(f"  [FAIL] b0-acceptance.md 未引用证据的构建 commit: {', '.join(sorted(missing))}")
        fails += 1

if fails:
    print(f"[FAIL] {fails} 项证据问题")
    sys.exit(1)
print(f"[PASS] {len(docs)} 份证据完整（哈希、commit、字段）")
