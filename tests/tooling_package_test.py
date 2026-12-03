#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工具包自包含门禁（package.sh --with-tooling）

断言：
1. prepare_tooling 产出的目录可直接运行 score.py（含 mask.py 等依赖）
2. 可直接运行 score_model_preview.py（含 collect-key-map / rule-families 数据）
3. 不携带需要 git 仓库/docs/evidence 的开发脚本（frozen_replay、attribution_run 等）
"""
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


FIXTURE = os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt")
with tempfile.TemporaryDirectory() as d:
    pkg = os.path.join(d, "tooling")
    r = subprocess.run(["./scripts/prepare_tooling.sh", pkg], cwd=ROOT,
                       capture_output=True, text=True)
    check("prepare_tooling 可运行", r.returncode == 0, (r.stdout + r.stderr)[-300:])
    check("包含 score.py", os.path.exists(os.path.join(pkg, "score.py")))
    check("包含 mask.py", os.path.exists(os.path.join(pkg, "mask.py")))
    check("包含 collect-key-map.json",
          os.path.exists(os.path.join(pkg, "docs/collect-key-map.json")))
    check("包含 rule-families.json",
          os.path.exists(os.path.join(pkg, "docs/rule-families.json")))

    s = subprocess.run([sys.executable, "score.py", FIXTURE, "--json",
                        os.path.join(pkg, "s.json")],
                       cwd=pkg, capture_output=True, text=True)
    check("工具包内 score.py 可运行", s.returncode in (0, 1), s.stderr[-300:])

    p = subprocess.run([sys.executable, "scripts/score_model_preview.py", FIXTURE],
                       cwd=pkg, capture_output=True, text=True)
    check("工具包内预览可运行", p.returncode == 0, (p.stdout + p.stderr)[-300:])

    for dev in ("frozen_replay.py", "attribution_run.py", "evidence_consistency.py",
                "release_record_audit.py", "make_evidence.py"):
        check(f"不携带开发脚本 {dev}",
              not os.path.exists(os.path.join(pkg, "scripts", dev)))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 工具包自包含门禁通过")
