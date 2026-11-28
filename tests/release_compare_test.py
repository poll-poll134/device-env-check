#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""release_compare 测试：正常对比 / 判定变化 / 规则版本拒绝"""
import json
import os
import shutil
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


tmp = tempfile.mkdtemp()


def score(fixture, out):
    return subprocess.run([sys.executable, "score.py", fixture, "--json", out],
                          cwd=ROOT, capture_output=True, text=True)


try:
    a = os.path.join(tmp, "a.json")
    b = os.path.join(tmp, "b.json")
    r = score("tests/fixtures/probe-cloud-a53.txt", a)
    check("生成 A 结果", os.path.exists(a) and r.returncode in (0, 1), r.stdout[-200:])
    r = score("tests/fixtures/probe-real-pja110.txt", b)
    check("生成 B 结果", os.path.exists(b) and r.returncode in (0, 1), r.stdout[-200:])

    r = subprocess.run([sys.executable, "scripts/release_compare.py", "--prev", a, "--cur", b],
                       cwd=ROOT, capture_output=True, text=True)
    check("正常对比通过", r.returncode == 0, r.stdout + r.stderr)
    check("输出包含判定变化", "判定变化" in r.stdout or "判定无变化" in r.stdout, r.stdout[-200:])

    r = subprocess.run([sys.executable, "scripts/release_compare.py",
                        "--prev", a, "--cur", b, "--markdown"],
                       cwd=ROOT, capture_output=True, text=True)
    check("--markdown 输出表格", "| 指标 |" in r.stdout and "相对指数" in r.stdout)

    # 篡改指纹 → 拒绝比较
    d = json.load(open(b, encoding="utf-8"))
    d["ruleset"]["fingerprint"] = "deadbeefdeadbeef"
    c = os.path.join(tmp, "c.json")
    json.dump(d, open(c, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, "scripts/release_compare.py", "--prev", a, "--cur", c],
                       cwd=ROOT, capture_output=True, text=True)
    check("规则版本不同 → 拒绝", r.returncode == 1 and "拒绝比较" in r.stdout, r.stdout)
    r = subprocess.run([sys.executable, "scripts/release_compare.py", "--prev", a,
                        "--cur", c, "--allow-rules-change"],
                       cwd=ROOT, capture_output=True, text=True)
    check("--allow-rules-change 可强制比较", r.returncode == 0, r.stdout + r.stderr)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] release_compare 测试通过")
