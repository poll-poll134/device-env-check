#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据缺口原因码门禁（#158 C）

断言：
1. CLI 报告的证据缺口表格含「原因码」列，取自 B1 tests[] 的 result_reason/rule_info_reason
2. 动态 INFO（CAM01 权限拒绝）显示 permission_denied
3. 固定 INFO（如 I08/R01）显示对应原因码，而不是 unknown
4. Kotlin JudgeKeys.INFO_REASON 与 score.py INFO_REASON 完全一致（防双份漂移）
"""
import json
import os
import re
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


kt = open(os.path.join(ROOT, "apk/src/com/dsh/probe/JudgeKeys.kt"), encoding="utf-8").read()
m = re.search(r"val INFO_REASON: Map<String, String> = mapOf\((.*?)\n    \)", kt, re.S)
kt_map = dict(re.findall(r'"([A-Z0-9_]+)" to "([a-z_]+)"', m.group(1))) if m else {}
check("Kotlin 与 Python INFO_REASON 一致", kt_map == score.INFO_REASON,
      f"{kt_map} vs {score.INFO_REASON}")

BASE = os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt")
with tempfile.TemporaryDirectory() as d:
    probe = os.path.join(d, "p.txt")
    text = open(BASE, encoding="utf-8").read()
    # 制造动态 INFO：相机权限拒绝 + 固定 INFO 兼有
    text = re.sub(r"^CAM_FRAMES=.*$", "CAM_FRAMES=ERR:SecurityException:no permission",
                  text, flags=re.M)
    if "CAM_FRAMES=" not in text:
        text += "CAM_FRAMES=ERR:SecurityException:no permission\n"
    open(probe, "w", encoding="utf-8").write(text)
    js, md = os.path.join(d, "s.json"), os.path.join(d, "r.md")
    subprocess.run([sys.executable, "score.py", probe, "--json", js], cwd=ROOT,
                   capture_output=True, text=True)
    subprocess.run([sys.executable, "report_doc.py", probe, js, md], cwd=ROOT,
                   capture_output=True, text=True)
    rep = open(md, encoding="utf-8").read() if os.path.exists(md) else ""
    check("报告含原因码列", "| 证据缺口项 | 原因码 | 说明 |" in rep)
    check("CAM01 显示 permission_denied", re.search(r"\| `CAM01` \| `permission_denied` \|", rep) is not None)
    fixed = [k for k in score.INFO_REASON if k in score.scored_ids()]
    check("固定 INFO 也有具体原因码（非 unknown）",
          any(re.search(rf"\| `{k}` \| `([a-z_]+)` \|", rep) and "unknown" not in
              re.search(rf"\| `{k}` \| `([a-z_]+)` \|", rep).group(1) for k in fixed)
          or not fixed)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 证据缺口原因码门禁通过")
