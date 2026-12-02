#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""信号耐久性分析工具门禁（P1）

用 2026-12-02 云容器重建前后的真实证据锁定结论：
- 环境注入型（HIT→MISS）= I04/I05/I06/I07/I10/H06
- 耐久命中（HIT→HIT）至少包含 I03/H01/H03/H05/N02/N03/S01
- 分母/证据缺口逻辑不因重建改变（仍是固定 31 + CAM01）
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


BEFORE = "docs/evidence/data/v1180-3878-default-probe.txt"
AFTER = "docs/evidence/data/v1180-cloud-3878-1202-probe.txt"

with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "dur.json")
    r = subprocess.run([sys.executable, "scripts/signal_durability.py", BEFORE, AFTER,
                        "--json", js], cwd=ROOT, capture_output=True, text=True)
    check("工具可运行", r.returncode == 0, (r.stdout + r.stderr)[-300:])
    data = json.load(open(js, encoding="utf-8")) if os.path.exists(js) else {}
    fragile = {x["id"] for x in data.get("fragile") or []}
    durable = {x["id"] for x in data.get("durable") or []}
    check("识别环境注入型判据", fragile == {"I04", "I05", "I06", "I07", "I10", "H06"},
          str(sorted(fragile)))
    check("识别耐久命中判据",
          {"I03", "H01", "H03", "H05", "N02", "N03", "S01"} <= durable,
          str(sorted(durable)))
    check("无新增命中（重建未引入新信号）", not (data.get("recovered") or []),
          str(data.get("recovered")))
    check("命中数 14 → 8", data.get("before_hits") == 14 and data.get("after_hits") == 8,
          f"{data.get('before_hits')} → {data.get('after_hits')}")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 信号耐久性分析门禁通过")
