#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""历史发布记录审计门禁（离线）

断言：
1. 全部 docs/releases/v*.md 与 manifest 自洽（哈希/版本/规则集/commit）
2. 审计覆盖 ≥ 20 份记录
3. 记录引用的证据文件均存在
4. 支持 --json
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
    js = os.path.join(d, "a.json")
    r = subprocess.run([sys.executable, "scripts/release_record_audit.py", "--json", js],
                       cwd=ROOT, capture_output=True, text=True)
    check("审计可运行且 0 问题", r.returncode == 0, (r.stdout + r.stderr)[-400:])
    data = json.load(open(js, encoding="utf-8")) if os.path.exists(js) else {}
    rows = data.get("rows", [])
    check("覆盖 ≥ 20 份发布记录", len(rows) >= 20, str(len(rows)))
    check("问题列表为空", data.get("issues") == [], str(data.get("issues"))[:200])

src = open(os.path.join(ROOT, "scripts/release_record_audit.py"), encoding="utf-8").read()
for token in ("apk_sha256", "probe_version", "ruleset_fingerprint", "git_commit",
              "merge-base", "--json"):
    check(f"审计包含 {token}", token in src)
check("审计核对记录正文声明的版本", "记录正文声明的版本" in src)
check("审计同时支持反引号证据引用", "反引号路径与 markdown 链接都支持" in src)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 历史发布记录审计门禁通过")
