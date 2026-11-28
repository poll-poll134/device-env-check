#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验项数量一致性：README / validate.py 声明的数量必须等于实际执行的 PASS 数

背景：README 写"20 项一致性校验"，validate.py docstring 曾写"共 21 条"，
而实际执行是 20 条（V1..V14 含子项）。手写数字与代码实际不符时读者会被误导。
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp()


def run(args):
    return subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True)


fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


try:
    fix = "tests/fixtures/probe-cloud-a53.txt"
    sj = os.path.join(TMP, "s.json")
    rj = os.path.join(TMP, "b.json")
    run(["score.py", fix, "--json", sj])
    run(["score.py", "tests/fixtures/probe-real-pja110.txt", "--json", rj])
    report = os.path.join(TMP, "r.md")
    run(["report_doc.py", fix, sj, report])
    disc = os.path.join(TMP, "d.md")
    run(["compare_multi.py", sj, rj, "--out", disc])

    r = run(["validate.py", "--report", report, "--score", sj, "--probe", fix,
             "--discriminate", disc])
    actual = len(re.findall(r"^  PASS", r.stdout, re.M))
    check("validate 实际通过", r.returncode == 0, (r.stdout + r.stderr)[-300:])
    check("实际校验项数 > 0", actual > 0, f"actual={actual}")

    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    m = re.search(r"做 (\d+) 项一致性校验", readme)
    check("README 声明了数量", bool(m))
    if m:
        check(f"README 数量与实际一致（{actual}）", int(m.group(1)) == actual,
              f"README={m.group(1)} 实际={actual}")

    src = open(os.path.join(ROOT, "validate.py"), encoding="utf-8").read()
    d = re.search(r"校验项（共 (\d+) 条）", src)
    check("validate.py 声明了数量", bool(d))
    if d:
        check(f"validate.py 数量与实际一致（{actual}）", int(d.group(1)) == actual,
              f"docstring={d.group(1)} 实际={actual}")
    # 代码注释中的"N 条计分判据"也必须等于实际计分数
    import re as _re
    import sys as _sys
    _sys.path.insert(0, str(ROOT))
    import score as _score
    _kv = _score.parse(os.path.join(ROOT, fix))
    _rows = _score.evaluate(_kv)
    _scored = sum(1 for r in _rows if r[3] in ("HIT", "MISS"))
    _kt = open(os.path.join(ROOT, "apk/src/com/dsh/probe/Scorer.kt"), encoding="utf-8").read()
    _m = _re.search(r"等价的 (\d+) 条计分判据", _kt)
    check("Scorer.kt 声明了计分判据数", bool(_m))
    if _m:
        check(f"Scorer.kt 计分判据数与实际一致（{_scored}）", int(_m.group(1)) == _scored,
              f"注释={_m.group(1)} 实际={_scored}")
finally:
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 校验项数量一致性测试通过")
