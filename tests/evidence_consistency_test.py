#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据记录一致性审计门禁（抽样）

断言：
1. 最新 5 份证据记录可被精确 commit 重放且分数一致（0 错误）
2. 审计使用 commit 级重放（不是就近 tag）
3. BuildInfo 指纹滞后只作为提示（不误报为记录错误）
4. make_evidence 已加指纹一致性守卫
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


with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "audit.json")
    r = subprocess.run([sys.executable, "scripts/evidence_consistency.py",
                        "--limit", "5", "--json", js],
                       cwd=ROOT, capture_output=True, text=True)
    check("抽样审计可运行", r.returncode == 0, (r.stdout + r.stderr)[-400:])
    data = json.load(open(js, encoding="utf-8")) if os.path.exists(js) else {}
    check("审计 5 份记录", len(data.get("rows", [])) == 5, str(len(data.get("rows", []))))
    check("0 个错误", data.get("issues") == [], str(data.get("issues"))[:200])
    check("提示单独报告", isinstance(data.get("warnings"), list))

src = open(os.path.join(ROOT, "scripts/evidence_consistency.py"), encoding="utf-8").read()
check("使用 commit 重放", "run_commit" in src)
check("支持 --limit", '"--limit"' in src)

me = open(os.path.join(ROOT, "scripts/make_evidence.py"), encoding="utf-8").read()
check("make_evidence 有指纹一致性守卫",
      "RULESET_FINGERPRINT 与 score.py 计算指纹不一致" in me)
check("make_evidence 检查报告指纹是否过期", "已过期" in me)

# 缺字段必须报错（Codex P2）
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import evidence_consistency as ec  # noqa: E402
bad = {"record": "x.md", "commit": None, "probe": None, "ruleset": None,
       "data": None, "score": None}
check("缺字段时产生 5 条错误", len(ec.field_issues(bad)) == 5, str(ec.field_issues(bad)))
ok = {"record": "y.md", "commit": "abc1234", "probe": "1.18.0",
      "ruleset": ("1.3.1", "8a6f17"), "data": "a-probe.txt",
      "score": {"scored": 31, "hit": 0, "index": 100.0}}
check("字段齐全时无错误", ec.field_issues(ok) == [])

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 证据一致性审计门禁通过")
