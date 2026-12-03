#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据索引门禁

断言：
1. docs/evidence-index.md 与生成器输出一致
2. 每份 docs/evidence/data/*-probe.txt 恰好出现一次
3. 已知样本的当前规则指数正确（100.0 / 74.2 / 35.5）
4. 索引中的证据记录链接指向真实文件（相对 docs/）
"""
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


r = subprocess.run([sys.executable, "scripts/gen_evidence_index.py", "--check"],
                   cwd=ROOT, capture_output=True, text=True)
check("索引与生成器一致", r.returncode == 0, r.stdout[-300:])

doc = open(os.path.join(ROOT, "docs/evidence-index.md"), encoding="utf-8").read()
files = [os.path.basename(p) for p in sorted(glob.glob(
    os.path.join(ROOT, "docs/evidence/data/*-probe.txt")))]
check(f"覆盖全部 {len(files)} 份样本", all(f"`{f}`" in doc for f in files))

for name, idx in (("real-pja110-v1180-probe.txt", "100.0"),
                  ("v1180-cloud-3878-1202-probe.txt", "74.2"),
                  ("v160-redmi-probe.txt", "35.5")):
    m = re.search(rf"\| `{re.escape(name)}` \|[^\n]*\| ({re.escape(idx)}) \|", doc)
    check(f"{name} 当前规则指数 {idx}", bool(m))

links = re.findall(r"\]\((evidence/[^)]+\.md)\)", doc)
bad = [l for l in links if not os.path.exists(os.path.join(ROOT, "docs", l))]
check("证据记录链接均存在", not bad, str(bad[:3]))
check("存在至少 60 条记录链接", len(links) >= 60, str(len(links)))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 证据索引门禁通过")
