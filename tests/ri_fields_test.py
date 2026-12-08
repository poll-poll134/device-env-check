#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Runtime Integrity 字段登记门禁（#162 Phase 1 交付物 2/6）

断言：
1. `docs/research/runtime-integrity-fields.json` 与代码一致（字段键存在于 MainActivity）
2. 所有 RI 字段是 opt-in / diagnostic / 不进评分（collect-key-map）
3. 行数上限与代码常量一致（RI_STATUS 256；RI_MAPS/MOUNTINFO 4000）
4. 未实施项不应出现在采集键表里
5. 增量价值判断明确为“不评分/不改指纹/不改默认行为”
6. 差距分析文档存在且覆盖字段与决策
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIELDS = os.path.join(ROOT, "docs/research/runtime-integrity-fields.json")
GAP = os.path.join(ROOT, "docs/research/gms-runtime-integrity-gap-analysis.md")
MAIN = os.path.join(ROOT, "apk/src/com/dsh/probe/MainActivity.java")
KEYS = os.path.join(ROOT, "docs/collect-key-map.json")
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


d = json.load(open(FIELDS, encoding="utf-8"))
main = open(MAIN, encoding="utf-8").read()
gap = open(GAP, encoding="utf-8").read()
keys = json.load(open(KEYS, encoding="utf-8"))["keys"]

check("opt-in 开关声明", d.get("opt_in") is True and "runtime_integrity" in d.get("switch", ""))
check("前缀 RI_", d.get("prefix") == "RI_")

for f in d["fields"]:
    k = f["key"]
    check(f"{k} 在 MainActivity 中采集", f'"{k}"' in main)
    check(f"{k} 登记为 opt-in diagnostic",
          keys.get(k, {}).get("opt_in") is True and keys.get(k, {}).get("role") == "diagnostic")
    check(f"{k} 默认关闭", f.get("default_enabled") is False)
    if f.get("kind") == "observation":
        check(f"{k} 状态码含 PARSE_ERROR", "PARSE_ERROR" in (f.get("status_codes") or []),
              str(f.get("status_codes")))
    check(f"{k} 在差距分析中有记录", k in gap)

# 行数上限与代码一致
m = re.search(r"RI_MAX_LINES = (\d+)", main)
check("RI_MAX_LINES 存在", bool(m), str(m))
if m:
    cap = int(m.group(1))
    for f in d["fields"]:
        if f["key"] in ("RI_MAPS", "RI_MOUNTINFO"):
            check(f"{f['key']} 行数上限 == RI_MAX_LINES({cap})", f["limit_lines"] == cap,
                  str(f["limit_lines"]))
check("RI_STATUS 上限 256", any(f["key"] == "RI_STATUS" and f["limit_lines"] == 256
                                 for f in d["fields"]))
check("RI_STATUS 读取用 readLinesCapped(…, 256)",
      bool(re.search(r"readLinesCapped\(\"/proc/self/status\", 256\)", main)))

for f in d["not_implemented"]:
    check(f"{f['key']} 未实施项不在采集表中", f["key"] not in keys)
    check(f"{f['key']} 未实施项在差距分析中有决策", f["key"] in gap)

v = d.get("value_judgment") or {}
check("价值判断：不评分", v.get("scored") is False)
check("价值判断：不改指纹", v.get("ruleset_fingerprint_affected") is False)
check("价值判断：不改默认 APK 行为", v.get("default_apk_behavior_changed") is False)
check("价值判断：diagnostic_only", v.get("decision") == "diagnostic_only")

# 与评分隔离：RI_ 字段不得出现在 scored_ids
sys.path.insert(0, ROOT)
import score  # noqa: E402
check("RI 字段不进入计分集合", not any(cid.startswith("RI_") for cid in score.scored_ids()))
check("RI 字段不进入规则指纹覆盖的判据", all(k not in [c[0] for c in score.CHECKS]
                                          for k in ("RI_STATUS", "RI_MAPS", "RI_MOUNTINFO")))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] Runtime Integrity 字段登记门禁通过")
