#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""风控围栏判别力工具门禁（P1）

不变量：
1. 工具可运行，且分类桶齐全
2. **真机样本上任何判据都不得 HIT**（真机不能误报）
3. 有判别力的判据数量不得为 0（否则围栏失去意义）
4. 同一云机实例、同一规则版本下不得出现 verdict 抖动
"""
import json
import subprocess
import sys
import tempfile
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "disc.json")
    r = subprocess.run([sys.executable, "scripts/fence_discrimination.py", "--json", js],
                       cwd=ROOT, capture_output=True, text=True)
    check("工具可运行", r.returncode == 0, (r.stdout + r.stderr)[-400:])
    data = json.load(open(js, encoding="utf-8")) if os.path.exists(js) else {}
    rows = data.get("rows", [])
    check("产出逐判据结果", len(rows) >= 40, str(len(rows)))

    fp = [x["id"] for x in rows if x["real_hit"] > 0]
    check("真机样本上无判据命中（不变量：真机不能误报）", not fp, str(fp))

    useful = [x["id"] for x in rows
              if x["cloud_hit"] > 0 and x["real_hit"] == 0]
    check("存在有判别力的判据", len(useful) >= 10, str(len(useful)))

    flips = [x["id"] for x in rows if x.get("flips_same_container")]
    check("同一云机实例内无 verdict 抖动", not flips, str(flips))

    check("输出汇总行", "仅云机命中" in r.stdout and "误报风险" in r.stdout)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 风控围栏判别力门禁通过")
