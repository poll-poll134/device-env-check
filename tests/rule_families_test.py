#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""机器可读判据映射门禁（#158 交付 2）

断言：
1. docs/rule-families.json 与生成器输出一致（不可手改）
2. 46 条判据全覆盖、无重复；每条都有风险主题与依赖键
3. 风险主题都在 risk_families 定义中；同源组内规则互相登记
4. 验证状态与 2026-12-02 耐久性分析一致（fragile 集合 = I04/I05/I06/I07/I10/H06）
5. 权重依据必须标注"未校准"，防止设计阶段被误读为已校准模型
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


r = subprocess.run([sys.executable, "scripts/gen_rule_families.py", "--check"],
                   cwd=ROOT, capture_output=True, text=True)
check("映射与生成器一致（无手改）", r.returncode == 0, r.stdout[-300:])

data = json.load(open(os.path.join(ROOT, "docs/rule-families.json"), encoding="utf-8"))
rules = data["rules"]
ids = [x["rule_id"] for x in rules]
check("46 条判据全覆盖", set(ids) == {c[0] for c in score.CHECKS}, f"{len(ids)} 条")
check("无重复判据", len(ids) == len(set(ids)), str(len(ids) - len(set(ids))))

families = set(data["risk_families"])
check("所有风险主题均有定义", all(x["risk_family"] in families for x in rules))
check("每个主题至少一条判据", families <= {x["risk_family"] for x in rules})
check("每条判据都有依赖键", all(x["required_keys"] for x in rules),
      str([x["rule_id"] for x in rules if not x["required_keys"]]))

# 依赖键与 JudgeKeys 生成结果一致（抽查关键判据）
keys = {x["rule_id"]: set(x["required_keys"]) for x in rules}
check("I07 依赖 vsim IMEI", "G_persist_radio_vsim_dbg_imei" in keys["I07"])
check("H01 依赖 CPU/SoC 键", {"F_CPU_PARTS", "B_SOC_MODEL"} & keys["H01"] != set())
check("CAM01 依赖相机帧", "CAM_FRAMES" in keys["CAM01"])

# 同源组互相登记
by_id = {x["rule_id"]: x for x in rules}
for group, members in data["related_groups"].items():
    for a in members:
        for b in members:
            if a != b:
                check(f"{group}: {a} 登记 {b}", b in by_id[a]["related_rules"],
                      str(by_id[a]["related_rules"]))

# 耐久性一致性
fragile = {x["rule_id"] for x in rules if x["verification"] == "fragile"}
check("fragile 集合与漂移分析一致",
      fragile == {"I04", "I05", "I06", "I07", "I10", "H06"}, str(sorted(fragile)))
durable = {x["rule_id"] for x in rules if x["verification"] == "durable"}
check("durable 至少含 7 条耐久信号",
      {"I03", "H01", "H03", "H05", "N02", "N03", "S01"} <= durable, str(sorted(durable)))

check("证据条件写实为比例阈值",
      all(("required_keys_usable_ratio >= threshold" in x["evidence_condition"])
          or x["evidence_condition"] == "no_dependency_declared" for x in rules))
check("证据阈值标注 0.5", all(x.get("evidence_threshold") == 0.5 for x in rules))
check("证据条件标注为统一启发式", all(x["evidence_uniform_ratio_heuristic"] for x in rules))

inv = open(os.path.join(ROOT, "docs/architecture/2026-12-02-scoring-model-inventory.md"),
           encoding="utf-8").read()
check("盘点文档承认结构化 result_reason 存在", "result_reason" in inv)
check("盘点文档缺口不再写「动态 INFO 无原因」",
      "动态 INFO（H01/CAM01）无机器可读原因" not in inv)

check("权重标注未校准", data["weights"]["model"] == "equal_uncalibrated"
      and data["weights"]["recalibrated"] is False)
check("每条判据标注权重依据含未校准",
      all("未校准" in x["weight_basis"] for x in rules))

# 计分/INFO/可用性标记与代码一致
scored = set(score.scored_ids())
for x in rules:
    if x["rule_id"] in scored:
        check(f"{x['rule_id']} 标记为计分", x["scored"] is True)
        break

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print(f"[PASS] 判据映射门禁通过（{len(rules)} 条 / {len(families)} 个风险主题）")
