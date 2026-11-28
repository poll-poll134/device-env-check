#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""artifact_manifest 测试：生成/校验/漂移检测"""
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
try:
    apk = os.path.join(tmp, "fake.apk")
    open(apk, "wb").write(b"fake-apk-bytes")
    manifest = os.path.join(tmp, "manifest.json")
    r = subprocess.run([sys.executable, "scripts/artifact_manifest.py",
                        "--apk", apk, "--out", manifest],
                       cwd=ROOT, capture_output=True, text=True)
    check("生成 manifest", r.returncode == 0, r.stdout + r.stderr)
    d = json.load(open(manifest, encoding="utf-8"))
    check("含 apk_sha256/size", d.get("apk_sha256") and d.get("apk_size") == 14, str(d.get("apk_size")))
    sys.path.insert(0, ROOT)
    import score
    bi = open(os.path.join(ROOT, "apk/src/com/dsh/probe/BuildInfo.kt"), encoding="utf-8").read()
    import re as _re
    expect_probe = _re.search(r'const val PROBE_VERSION = "([^"]+)"', bi).group(1)
    check("含探针版本与规则指纹",
          d.get("probe_version") == expect_probe
          and d.get("ruleset_version") == score.RULESET_VERSION
          and d.get("ruleset_fingerprint") == score.ruleset_fingerprint(),
          str({k: d.get(k) for k in ("probe_version", "ruleset_version")}))
    check("含 git_commit", len(d.get("git_commit", "")) == 40)
    r = subprocess.run([sys.executable, "scripts/artifact_manifest.py", "--check", manifest],
                       cwd=ROOT, capture_output=True, text=True)
    check("--check 一致时通过", r.returncode == 0, r.stdout + r.stderr)
    open(apk, "ab").write(b"tampered")
    r = subprocess.run([sys.executable, "scripts/artifact_manifest.py", "--check", manifest],
                       cwd=ROOT, capture_output=True, text=True)
    check("产物变化时 --check 失败", r.returncode == 1, r.stdout + r.stderr)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] artifact_manifest 测试通过")
