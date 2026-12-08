#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""#162 Phase 2：能力盘点 + 候选矩阵门禁

- inventory.json 与源码/规则一致（--check）
- 盘点计数与运行时一致（46 判据 / 29 计分 / 13 INFO / 4 可用性）
- 计分规则均有输入键；RI_/EC_ 诊断均 opt-in
- 候选矩阵字段完整，且只允许 B 进入 prototype
"""
import json
import os
import subprocess
import sys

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


r = subprocess.run([sys.executable, "scripts/gen_capability_inventory.py", "--check"],
                   cwd=ROOT, capture_output=True, text=True)
check("盘点与源码一致", r.returncode == 0, (r.stdout + r.stderr)[-300:])

d = json.load(open(os.path.join(ROOT, "docs/research/capability-inventory.json"),
                    encoding="utf-8"))
c = d["counts"]
check("判据总数 46", c["checks_total"] == len(score.CHECKS) == 46, str(c["checks_total"]))
check("计分 29", c["scored_rules"] == len(score.scored_ids()) == 29, str(c["scored_rules"]))
check("固定 INFO 13", c["fixed_info"] == 13, str(c["fixed_info"]))
check("采集可用性 4", c["availability"] == 4, str(c["availability"]))
check("采集键与映射一致", c["collected_keys"] == len(
    json.load(open(os.path.join(ROOT, "docs/collect-key-map.json"), encoding="utf-8"))["keys"]))

no_keys = [r0["id"] for r0 in d["scored_rules"]
           if r0["status"] == "scored" and not r0["input_keys"]]
check("计分规则均有输入键", not no_keys, str(no_keys))

diag = d["diagnostics"]
cap = set(d["capability_checks"]["keys"])
check("能力字段包含循环变量键 CODEC_AVC_DEC", "CODEC_AVC_DEC" in cap, str(sorted(cap)))
check("能力字段包含 GPU_EGL", "GPU_EGL" in cap, str(sorted(cap)))
ck = {x["key"]: x for x in d["collected_keys"]}
check("能力字段在采集中标记 opt-in",
      all(ck.get(k, {}).get("opt_in") for k in ("CODEC_AVC_DEC", "AUDIO_PLAY", "GPU_EGL")),
      str({k: ck.get(k, {}).get("opt_in") for k in ("CODEC_AVC_DEC", "AUDIO_PLAY", "GPU_EGL")}))

check("RI_* 为 opt-in 诊断", all(v.get("opt_in") for k, v in diag.items() if k.startswith("RI_")))
check("EC_* 为 opt-in 诊断", all(v.get("opt_in") for k, v in diag.items() if k.startswith("EC_")))

facts = {x["function"]: x for x in d["derived_facts"]}
check("coverage 输入键已解析", len(facts["coverage"]["input_keys"]) > 10
      and facts["coverage"].get("key_source") == "score.judge_key_map()")
check("environment_assessment 标注 schema_only",
      facts["environment_assessment"].get("kind") == "schema_only")

m = json.load(open(os.path.join(ROOT, "docs/research/gms-phase2-candidate-matrix.json"),
                   encoding="utf-8"))
required = {"candidate_id", "gms_source_ref", "observable", "source_location", "android_scope",
            "evidence_state", "expected_increment", "overlap_with_existing",
            "false_positive_cases", "false_negative_cases", "test_matrix",
            "performance_cost_ms", "privacy_class", "opt_in_default", "decision", "reason"}
ids = {x["candidate_id"] for x in m["candidates"]}
check("候选 A/B/C 齐全", ids == {"A", "B", "C"}, str(ids))
for cand in m["candidates"]:
    missing = required - set(cand)
    check(f"{cand['candidate_id']} 字段完整", not missing, str(missing))
    check(f"{cand['candidate_id']} 决策合法",
          cand["decision"] in ("prototype", "research_only", "reject"), cand["decision"])
check("仅 B 进入原型", m["decision_summary"]["prototype"] == ["B"],
      str(m["decision_summary"]["prototype"]))
check("A 淘汰/C 仅研究",
      m["decision_summary"]["reject"] == ["A"] and m["decision_summary"]["research_only"] == ["C"])

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 能力盘点与候选矩阵门禁通过")
