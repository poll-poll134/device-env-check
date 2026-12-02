#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工具索引门禁：docs/tooling-index.md 必须与 scripts/*.py docstring 一致"""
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


r = subprocess.run([sys.executable, "scripts/gen_tooling_index.py", "--check"],
                   cwd=ROOT, capture_output=True, text=True)
check("索引与脚本 docstring 一致", r.returncode == 0, r.stdout[-300:])

doc = open(os.path.join(ROOT, "docs", "tooling-index.md"), encoding="utf-8").read()
listed = set(re.findall(r"`(scripts/[^`]+\.py)`", doc))
actual = {f"scripts/{f}" for f in os.listdir(os.path.join(ROOT, "scripts"))
          if f.endswith(".py") and not f.startswith("_")}
missing = sorted(actual - listed)
check("所有脚本都出现在索引中", not missing, str(missing))

check("索引标注自动生成", "请勿手改" in doc and "gen_tooling_index.py" in doc)

# 关键工具必须出现（防止被误删）
for key in ("scripts/release_preflight.py", "scripts/public_history_scan.py",
            "scripts/signal_durability.py", "scripts/score_attribution.py"):
    check(f"索引包含 {key}", key in listed)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 工具索引门禁通过")
