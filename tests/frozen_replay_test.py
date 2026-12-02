#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""冻结版本重放工具门禁（#156 P0）

断言：
1. 四格矩阵可运行，且**旧实现用自己的分母**（动态 33/34），不被当前固定 31 替代
2. 规则集版本/指纹来自各自版本（1.2.0 / 1.3.1）
3. 同输入跨实现（impl）无 verdict 变化——与判据源码 diff 的结论一致
4. K04–K07 被正确归类为 scope（旧计分、新不计分）
5. 重放不修改工作区（git status 干净）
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


before = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                        capture_output=True, text=True).stdout

with tempfile.TemporaryDirectory() as d:
    md = os.path.join(d, "m.md")
    js = os.path.join(d, "m.json")
    r = subprocess.run([sys.executable, "scripts/frozen_replay.py",
                        "--old", "v1.7.5", "--new", "v1.18.0",
                        "--probe", "docs/evidence/data/v160-redmi-probe.txt",
                        "--probe", "docs/evidence/data/v1180-cloud-3878-1202-probe.txt",
                        "--md", md, "--json", js], cwd=ROOT, capture_output=True, text=True)
    check("四格矩阵可运行", r.returncode == 0, (r.stdout + r.stderr)[-400:])
    data = json.load(open(js, encoding="utf-8")) if os.path.exists(js) else {}

    old = data.get("old", {})
    new = data.get("new", {})
    a_old = old.get("v160-redmi-probe.txt", {})
    b_old = old.get("v1180-cloud-3878-1202-probe.txt", {})
    a_new = new.get("v160-redmi-probe.txt", {})
    b_new = new.get("v1180-cloud-3878-1202-probe.txt", {})

    check("旧实现版本为 1.2.0", a_old.get("ruleset", {}).get("version") == "1.2.0")
    check("新实现版本为 1.3.1", a_new.get("ruleset", {}).get("version") == "1.3.1")
    check("旧实现保留动态分母（33 与 34）",
          (a_old.get("total"), b_old.get("total")) == (33, 34),
          f"{a_old.get('total')} / {b_old.get('total')}")
    check("新实现固定分母 31", (a_new.get("total"), b_new.get("total")) == (31, 31))
    check("旧样本指数 39.4", a_old.get("score") == 39.4, str(a_old.get("score")))
    check("新样本指数 74.2", b_new.get("score") == 74.2, str(b_new.get("score")))

    from collections import Counter
    cnt = Counter(x["flag"] for x in data.get("matrix", []))
    check("同输入跨实现无 verdict 变化（impl=0）", cnt.get("impl", 0) == 0, str(dict(cnt)))
    scope = [x["rule_id"] for x in data.get("matrix", []) if x["flag"] == "scope"]
    check("K04–K07 归类为 scope", set(scope) == {"K04", "K05", "K06", "K07"}, str(scope))

# 同名输入的矩阵标签必须可区分（Codex P2）
with tempfile.TemporaryDirectory() as d2:
    import shutil
    a = os.path.join(d2, "a"); b = os.path.join(d2, "b")
    os.makedirs(a); os.makedirs(b)
    shutil.copy(os.path.join(ROOT, "docs/evidence/data/v160-redmi-probe.txt"),
                os.path.join(a, "probe.txt"))
    shutil.copy(os.path.join(ROOT, "docs/evidence/data/v1180-cloud-3878-1202-probe.txt"),
                os.path.join(b, "probe.txt"))
    js2 = os.path.join(d2, "m.json")
    r2 = subprocess.run([sys.executable, "scripts/frozen_replay.py",
                         "--old", "v1.7.5", "--new", "v1.18.0",
                         "--probe", os.path.join(a, "probe.txt"),
                         "--probe", os.path.join(b, "probe.txt"),
                         "--json", js2], cwd=ROOT, capture_output=True, text=True)
    check("同名输入矩阵可运行", r2.returncode == 0, (r2.stdout + r2.stderr)[-300:])
    d2data = json.load(open(js2, encoding="utf-8")) if os.path.exists(js2) else {}
    check("同名输入标签唯一（不互相覆盖）",
          len(d2data.get("old", {})) == 2 and len(d2data.get("new", {})) == 2,
          str(list(d2data.get("old", {}).keys())))

after = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                       capture_output=True, text=True).stdout
check("重放不修改工作区", before == after)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 冻结版本重放门禁通过")
