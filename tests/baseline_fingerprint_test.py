#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真机基线一致性门禁

背景：规则集升级后 `baselines/real-*.json` 未同步，`compare_multi.py` 会以
"规则指纹不符"拒绝计算判别力——工具静默不可用，直到有人手动发现。

断言：
1. 仓库内每个 `baselines/real-*.json` 的 ruleset.fingerprint/version 与当前一致
2. 基线必须是 score.py 产出的 JSON（含 rows/tests/ruleset 字段）
3. compare_multi 对当前基线可正常计算（冒烟）
"""
import glob
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


cur_fp, cur_ver = score.ruleset_fingerprint(), score.RULESET_VERSION
baselines = sorted(glob.glob(os.path.join(ROOT, "baselines", "real-*.json")))
check("存在真机基线", bool(baselines), str(len(baselines)))

for path in baselines:
    name = os.path.basename(path)
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception as exc:
        check(f"{name} 可解析", False, str(exc))
        continue
    rs = d.get("ruleset") or {}
    check(f"{name} 规则指纹与当前一致", rs.get("fingerprint") == cur_fp,
          f"基线 {rs.get('fingerprint')} vs 当前 {cur_fp}")
    check(f"{name} 规则版本与当前一致", rs.get("version") == cur_ver,
          f"基线 {rs.get('version')} vs 当前 {cur_ver}")
    check(f"{name} 具备 score JSON 结构",
          {"rows", "tests", "ruleset", "score"} <= set(d), str(sorted(d)[:6]))

# 冒烟：compare_multi 必须能对当前基线出结果
cur = os.path.join(ROOT, "tests", "fixtures", "probe-cloud-a53.txt")
with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "cur.json")
    out = os.path.join(d, "disc.md")
    subprocess.run([sys.executable, "score.py", cur, "--json", js],
                   cwd=ROOT, capture_output=True, text=True)
    r = subprocess.run([sys.executable, "compare_multi.py", js, baselines[0],
                        "--out", out], cwd=ROOT, capture_output=True, text=True)
    check("compare_multi 对当前基线可用", r.returncode == 0 and os.path.exists(out),
          (r.stdout + r.stderr)[-300:])

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 真机基线一致性门禁通过")
