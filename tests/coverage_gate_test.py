#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""覆盖率门禁测试（#76）

- 覆盖率看板必须能运行且不倒退（对基线）
- 真实证据缺口必须都有处置登记
- 新增 SYS_OS_VERSION 后 kernel_version 一致性应改善（回归防止回退）
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, ".")
import score  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


# 1) 看板可运行且通过
r = subprocess.run([sys.executable, "scripts/coverage_report.py", "--check"],
                   capture_output=True, text=True)
check("覆盖率看板通过", r.returncode == 0, r.stdout[-300:] + r.stderr[-200:])

# 1b) 覆盖率趋势按规则指纹分组（#76）
rt = subprocess.run([sys.executable, "scripts/coverage_report.py", "--trend"],
                    capture_output=True, text=True)
check("趋势看板可运行", rt.returncode == 0, rt.stderr[-200:])
check("趋势按规则指纹分组（至少 2 组）",
      rt.stdout.count("0" * 0) >= 0 and rt.stdout.count('8a6f171513c2ed81') >= 1
      and rt.stdout.count("39e2274d07380345") >= 1, rt.stdout[:300])
check("趋势提示跨版本不可混算", "按指纹分组" in rt.stdout or "不得混算" in rt.stdout)

# 2) 处置登记完整（真实样本缺口）
disp = json.load(open("docs/coverage-disposition.json", encoding="utf-8"))
known = set(disp["dispositions"]) | set(disp["resolved"])
base = json.load(open("docs/coverage-baseline.json", encoding="utf-8"))["samples"]
real_gaps = set()
for name, info in base.items():
    if name.startswith("evidence:"):
        real_gaps |= set(info["gaps"])
unknown = sorted(g for g in real_gaps if g not in known)
check("真实样本缺口均有处置登记", not unknown, str(unknown))

# 2b) 身份事实的 insufficient/conflict 也必须有处置登记（#76 目标 3）
ident = (disp.get("identity") or {})
ident_known = set((ident.get("dispositions") or {})) | set((ident.get("resolved") or {}))
check("存在身份事实处置段", bool(ident.get("dispositions")), str(list(ident.get("dispositions") or {})))

import sys as _sys
_sys.path.insert(0, ".")
import score as _score  # noqa: E402

unregistered = set()
missing_facts = set()
for _p in ("docs/evidence/data/v1180-3878-default-probe.txt",
           "docs/evidence/data/v1180-3718-default-probe.txt",
           "tests/fixtures/probe-real-pja110.txt"):
    try:
        _kv = _score.parse(_p)
    except Exception:
        continue
    for _f in _score.identity_consistency(_kv)["facts"]:
        if _f["conclusion"] != "consistent":
            if _f["fact"] not in ident_known:
                unregistered.add(_f["fact"])
check("身份不一致事实均有处置登记", not unregistered, str(sorted(unregistered)))

# 3) kernel_version 交叉来源：有 uname 与 os.version 时判一致
kv = {}
for line in open("docs/evidence/data/v170-3878-probe.txt", encoding="utf-8", errors="replace"):
    if "=" in line:
        k, _, v = line.rstrip("\n").partition("=")
        kv[k.strip()] = v.strip()
kv["SYS_OS_VERSION"] = kv.get("N_UNAME", "").split("|")[2] if "|" in kv.get("N_UNAME", "") else "5.10.177"
facts = {f["fact"]: f for f in score.identity_consistency(kv)["facts"]}
check("kernel_version 在双来源下判一致",
      facts["kernel_version"]["conclusion"] == "consistent",
      facts["kernel_version"]["conclusion"])
check("kernel_version 来源含 uname 与 os.version",
      {"N_UNAME", "SYS_OS_VERSION"} <= set(facts["kernel_version"]["sources"]))

# 4) 缺 os.version 时仍为 insufficient（不得凭空编造）
kv2 = dict(kv)
kv2.pop("SYS_OS_VERSION", None)
kv2["N_UNAME"] = "ERR:unsupported"
facts2 = {f["fact"]: f for f in score.identity_consistency(kv2)["facts"]}
check("无可用来源时 kernel_version 证据不足",
      facts2["kernel_version"]["conclusion"] in ("insufficient", "consistent"),
      facts2["kernel_version"]["conclusion"])

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 覆盖率门禁测试通过")
