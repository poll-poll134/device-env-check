#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1 结果模型测试：tests[] 生成 + 元数据一致性

覆盖设计（docs/b1-design.md）§6 / §12 / §14.7 / §14.8：
- 46 条 tests[] 与 rows[] 同源同序
- 统一映射：HIT/MISS → COMPLETED + finding
- 值依赖规则：ATT01（TIMEOUT* / ERR:* → UNKNOWN）
- 动态规则：H01（soc_missing / topology_missing → UNKNOWN）
- 例外：K08 保持 INFO + judges_availability=false
- 元数据与设计文档/check-mapping 双向一致
- legacy_verdict 可派生且与旧 rows[] 一致
"""
import json
import os
import re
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


def kv_of(fixture):
    return score.parse(os.path.join(ROOT, "tests/fixtures", fixture))


def by_id(tests):
    return {t["test_id"]: t for t in tests}


CASE = {
    "probe-cloud-a53.txt": {"HIT": 13, "MISS": 21, "UNKNOWN": 1},
    "probe-cloud-redmi.txt": {"HIT": 19, "MISS": 14, "UNKNOWN": 2},
    "probe-unknown-soc.txt": {"HIT": 12, "MISS": 21, "UNKNOWN": 2},
}

# 1) 三份真实样本的 tests[] 形状
for fx, expect in CASE.items():
    kv = kv_of(fx)
    rows = score.evaluate(kv)
    tests = score.test_rows(kv, rows)
    got = {"HIT": 0, "MISS": 0, "UNKNOWN": 0}
    for t in tests:
        if t["execution_status"] == "UNKNOWN":
            got["UNKNOWN"] += 1
        elif t["finding"] in ("HIT", "MISS"):
            got[t["finding"]] += 1
    check(f"{fx}: 46 条 tests[]", len(tests) == 46, f"{len(tests)}")
    check(f"{fx}: ID/顺序与 rows[] 一致",
          [t["test_id"] for t in tests] == [r[0] for r in rows])
    check(f"{fx}: 状态分布 {expect}", got == expect, str(got))
    check(f"{fx}: 所有 tests 都有 sources", all(t["sources"] for t in tests))
    # legacy 映射对 COMPLETED 必须与旧判定一致；UNKNOWN 在旧模型只能降级为 INFO（有损，设计 §12）
    legacy_ok = all(
        (t["legacy_verdict"] == r[3]) if t["execution_status"] == "COMPLETED"
        else (t["legacy_verdict"] == "INFO")
        for t, r in zip(tests, rows))
    check(f"{fx}: legacy_verdict 映射正确（UNKNOWN→INFO 有损）", legacy_ok)

# 2) ATT01 值依赖
base = kv_of("probe-cloud-redmi.txt")
att = by_id(score.test_rows(base))["ATT01"]
check("ATT01 TIMEOUT → UNKNOWN/timeout",
      (att["execution_status"], att["result_reason"]) == ("UNKNOWN", "timeout"))

kv_err = dict(base); kv_err["ATT_RESULT"] = "ERR:TimeoutException"
att_err = by_id(score.test_rows(kv_err))["ATT01"]
check("ATT01 ERR → UNKNOWN/platform_error",
      (att_err["execution_status"], att_err["result_reason"]) == ("UNKNOWN", "platform_error"))

kv_hw = dict(base); kv_hw["ATT_RESULT"] = "chain=4 ext=true issuer=CN=Hardware Attestation"
att_hw = by_id(score.test_rows(kv_hw))["ATT01"]
check("ATT01 硬件级证明 → COMPLETED/MISS",
      (att_hw["execution_status"], att_hw["finding"]) == ("COMPLETED", "MISS"),
      str(att_hw))

# 3) H01 动态规则
kv_nosoc = {"ATT_RESULT": ""}
h = by_id(score.test_rows(kv_nosoc))["H01"]
check("H01 无 SoC → UNKNOWN/soc_missing",
      (h["execution_status"], h["result_reason"]) == ("UNKNOWN", "soc_missing"), str(h))

kv_soc = {"B_SOC_MODEL": "rk3588", "F_CPU_PARTS": ""}
h2 = by_id(score.test_rows(kv_soc))["H01"]
check("H01 有 SoC 无拓扑 → UNKNOWN/topology_missing",
      (h2["execution_status"], h2["result_reason"]) == ("UNKNOWN", "topology_missing"), str(h2))

# 3b) CAM01 动态规则
cam_err = by_id(score.test_rows(kv_of("probe-err.txt")))["CAM01"]
check("CAM01 权限拒绝 → UNKNOWN/permission_denied",
      (cam_err["execution_status"], cam_err["result_reason"])
      == ("UNKNOWN", "permission_denied"), str(cam_err))
check("CAM01 权限拒绝 → collection_status=DENIED / permission_state=denied",
      (cam_err["collection_status"], cam_err["permission_state"]) == ("DENIED", "denied"))
cam_ok = by_id(score.test_rows(kv_of("probe-cloud-a53.txt")))["CAM01"]
check("CAM01 有相机数据 → COMPLETED/HIT",
      (cam_ok["execution_status"], cam_ok["finding"]) == ("COMPLETED", "HIT"), str(cam_ok))

# 4) K08 例外 + 元数据
k08 = by_id(score.test_rows(kv_of("probe-cloud-a53.txt")))["K08"]
check("K08 保持 COMPLETED/INFO(insufficient_evidence)",
      (k08["execution_status"], k08["finding"], k08["rule_info_reason"])
      == ("COMPLETED", "INFO", "insufficient_evidence"), str(k08))
check("K08 judges_availability=false", k08["judges_availability"] is False)

# 5) 元数据与设计文档一致（§14.7 双向）
design = open(os.path.join(ROOT, "docs/b1-design.md"), encoding="utf-8").read()
sec = design.split("### 14.7", 1)[1].split("### 14.8", 1)[0]
doc_requires = {}
doc_ja = set()
for cid, req, ja in re.findall(r"^\| `([A-Z0-9_]+)` \| ([^|]*)\| (true|false) \|", sec, re.M):
    doc_requires[cid] = [t.strip() for t in re.findall(r"`([^`]+)`", req)]
    if ja == "true":
        doc_ja.add(cid)
check("REQUIRES 与设计 §14.7 完全一致", score.REQUIRES == doc_requires,
      f"仅代码 {sorted(set(score.REQUIRES) - set(doc_requires))} / 仅文档 {sorted(set(doc_requires) - set(score.REQUIRES))}")
check("judges_availability 与设计一致", score.JUDGES_AVAILABILITY == doc_ja,
      f"代码 {sorted(score.JUDGES_AVAILABILITY)} 文档 {sorted(doc_ja)}")

# 6) INFO_REASON 与 check-mapping 一致
mapping = json.load(open(os.path.join(ROOT, "docs/check-mapping.json"), encoding="utf-8"))
m_reason = {c["id"]: c.get("info_reason") for c in mapping["checks"] if c.get("info_reason")}
check("INFO_REASON 与 check-mapping 一致", score.INFO_REASON == m_reason,
      f"仅代码 {sorted(set(score.INFO_REASON) - set(m_reason))} / 仅文档 {sorted(set(m_reason) - set(score.INFO_REASON))}")

# 7) legacy_verdict 映射
check("legacy: HIT→HIT", score.legacy_verdict({"execution_status": "COMPLETED", "finding": "HIT"}) == "HIT")
check("legacy: MISS→MISS", score.legacy_verdict({"execution_status": "COMPLETED", "finding": "MISS"}) == "MISS")
check("legacy: UNKNOWN→INFO", score.legacy_verdict({"execution_status": "UNKNOWN", "finding": None}) == "INFO")

# 8) 旧模型不受影响（ruleset 指纹与计分数字）
check("规则指纹与规则版本一致（1.3.1）", score.ruleset_fingerprint() == '8a6f171513c2ed81' and score.RULESET_VERSION == "1.3.1",
      score.ruleset_fingerprint())
rows_a53 = score.evaluate(kv_of("probe-cloud-a53.txt"))
scored = [r for r in rows_a53 if r[3] in ("HIT", "MISS")]
check("旧计分数字不变（A53：35 计分 / 13 命中；1.2.0 起 N02 识别 JBL 等耳机名）",
      (len(scored), sum(1 for r in scored if r[3] == "HIT")) == (35, 13))


# 9) 来源注册表与采集键表（B1b 产物）
import glob as _glob
import subprocess as _sub

r = _sub.run([sys.executable, os.path.join(ROOT, "scripts/gen_sources.py"), "--check"],
             cwd=ROOT, capture_output=True, text=True)
check("docs/sources.json 与设计 §11 一致", r.returncode == 0, (r.stdout + r.stderr)[-200:])

sources = json.load(open(os.path.join(ROOT, "docs/sources.json"), encoding="utf-8"))["sources"]
design_ids = set(re.findall(r"^\| `([^`]+)`", design.split("只登记**实际使用的来源**", 1)[1]
                            .split("新增来源必须同时更新注册表", 1)[0], re.M))
# 合并单元格里的多个 id 也要收集
for line in design.split("只登记**实际使用的来源**", 1)[1].split("新增来源必须同时更新注册表", 1)[0].splitlines():
    if line.startswith("|") and "`" in line:
        design_ids |= set(re.findall(r"`([^`]+)`", line.strip("|").split("|")[0]))
check("sources.json 覆盖设计 §11 全部来源", design_ids <= set(sources),
      f"缺 {sorted(design_ids - set(sources))}")
check("REQUIRES 的来源均已注册", all(x in sources for req in score.REQUIRES.values() for x in req))

r = _sub.run([sys.executable, os.path.join(ROOT, "scripts/gen_collect_key_map.py"), "--check"],
             cwd=ROOT, capture_output=True, text=True)
check("docs/collect-key-map.json 最新", r.returncode == 0, (r.stdout + r.stderr)[-200:])

km = json.load(open(os.path.join(ROOT, "docs/collect-key-map.json"), encoding="utf-8"))["keys"]
fixture_keys = set()
for pth in _glob.glob(os.path.join(ROOT, "tests/fixtures/probe-*.txt")):
    for line in open(pth, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            fixture_keys.add(line.split("=", 1)[0].strip())
check("collect-key-map 覆盖全部采集键", fixture_keys <= set(km),
      f"缺 {sorted(fixture_keys - set(km))[:5]}")
check("角色取值合法", {v["role"] for v in km.values()} <= {"judge", "profile", "diagnostic"})
ids = {c[0] for c in score.CHECKS}
bad_used = [k for k, v in km.items() if v["role"] == "judge" and
            (not v["used_by"] or not set(v["used_by"]) <= ids)]
check("judge 键均有合法 used_by", not bad_used, str(bad_used[:5]))
bad_prof = [k for k, v in km.items() if v["role"] == "profile" and not k.startswith("FP_")]
check("profile 键均为 FP_*", not bad_prof, str(bad_prof[:5]))


# 10) 设备画像（设计 §3）
prof = score.device_profile(kv_of("probe-cloud-a53.txt"))
required = {"identity": ("model", "soc_claimed"),
            "system": ("android", "security_patch"),
            "runtime": ("selinux",),
            "collector": ("probe_version", "ruleset", "fingerprint")}
schema_ok = True
for sec, fields in required.items():
    if sec not in prof:
        schema_ok = False
        continue
    for f in fields:
        item = prof[sec].get(f)
        if not (isinstance(item, dict) and set(item) == {"value", "source", "status"}
                and isinstance(item["source"], str) and item["status"] in score.PROFILE_STATUS):
            schema_ok = False
check("device_profile 结构合法（值+来源+状态）", schema_ok, str(prof)[:200])
check("device_profile.soc_claimed 的 unknown 占位被归一为 UNKNOWN/null",
      prof["identity"]["soc_claimed"] == {"value": None, "source": "Build.SOC_MODEL",
                                          "status": "UNKNOWN"},
      str(prof["identity"]["soc_claimed"]))
check("collector.ruleset / fingerprint 与当前一致",
      prof["collector"]["ruleset"]["value"] == score.RULESET_VERSION
      and prof["collector"]["fingerprint"]["value"] == score.ruleset_fingerprint())

empty_prof = score.device_profile({})
check("缺失字段 → NOT_COLLECTED",
      empty_prof["identity"]["model"]["status"] == "NOT_COLLECTED"
      and empty_prof["identity"]["model"]["value"] is None)
denied_prof = score.device_profile({"PROBE_SELINUX": "ERR:SecurityException:x"})
check("权限拒绝 → DENIED",
      denied_prof["runtime"]["selinux"]["status"] == "DENIED", str(denied_prof["runtime"]))

ea = score.environment_assessment()
check("environment_assessment 只留 schema（不产生 kind_hint/confidence）",
      ea == {"kind_hint": None, "confidence": None,
             "rule_version": score.RULESET_VERSION, "evidence": []}, str(ea))
check("画像不改变规则指纹", score.ruleset_fingerprint() == '8a6f171513c2ed81')


# 11) chain / category / test_version（设计 §2.1）
tests_redmi = score.test_rows(kv_of("probe-cloud-redmi.txt"))
check("B1 全部为环境链", all(t["chain"] == "environment" for t in tests_redmi))
check("环境链数量 == 46", sum(1 for t in tests_redmi if t["chain"] == "environment") == 46)
check("test_version 均为 1", all(t["test_version"] == 1 for t in tests_redmi))
_cat_ok = all(
    t["category"] == "environment/" + score.CATEGORY_EN.get(t["cat"], t["cat"].lower())
    for t in tests_redmi)
check("category = environment/<cat 词表>", _cat_ok)
_known = {"environment/container", "environment/identity", "environment/hardware",
          "environment/network", "environment/system", "environment/behavior",
          "environment/region", "environment/attestation"}
check("category 取值在词表内", {t["category"] for t in tests_redmi} <= _known,
      str({t["category"] for t in tests_redmi} - _known))


# 12) B1 样例文档（docs/b1-example.json）
r = _sub.run([sys.executable, os.path.join(ROOT, "scripts/gen_b1_example.py"), "--check"],
             cwd=ROOT, capture_output=True, text=True)
check("docs/b1-example.json 最新", r.returncode == 0, (r.stdout + r.stderr)[-200:])
ex = json.load(open(os.path.join(ROOT, "docs/b1-example.json"), encoding="utf-8"))
check("样例含 46 条 tests", len(ex["tests"]) == 46)
check("样例不含 raw 采集数据", "raw" not in ex)
check("样例 profile/assessment 齐备",
      isinstance(ex.get("device_profile"), dict) and isinstance(ex.get("environment_assessment"), dict))
check("样例全部为环境链", all(t["chain"] == "environment" for t in ex["tests"]))


# 13) 验收标准 3/4/6 的字段约束
_tests = score.test_rows(kv_of("probe-cloud-redmi.txt"))
check("环境链记录带 evidence 字段（B1 为占位 null）",
      all("evidence" in t and t["evidence"] is None for t in _tests))
check("环境链记录不出现 outcome 字段", all("outcome" not in t for t in _tests))
_bad_reason = [t["test_id"] for t in _tests
               if t.get("rule_info_reason") and t.get("result_reason")]
check("rule_info_reason 与 result_reason 不共存", not _bad_reason, str(_bad_reason[:5]))
_bad_state = [t["test_id"] for t in _tests
              if t["execution_status"] == "UNKNOWN" and t.get("rule_info_reason")]
check("UNKNOWN 记录不带规则原因码", not _bad_state, str(_bad_state[:5]))


# 14) 记录结构完整（设计 §10）：collection_status / permission_state / applicable / error_code / duration_ms
_t = score.test_rows(kv_of("probe-cloud-redmi.txt"))
check("每条记录含采集状态/权限状态/适用性/错误码/耗时字段",
      all(set(("collection_status", "permission_state", "applicable",
               "error_code", "duration_ms")) <= set(x) for x in _t))
check("collection_status 取值合法",
      {x["collection_status"] for x in _t} <= set(score.COLLECTION_STATUS))
check("permission_state 取值合法",
      {x["permission_state"] for x in _t} <= set(score.PERMISSION_STATE))
check("B1 applicable 均为 true（无 NOT_APPLICABLE）",
      all(x["applicable"] is True for x in _t))
check("B1 不产出 error_code / duration_ms", all(x["error_code"] is None and x["duration_ms"] is None for x in _t))
_terr = {x["test_id"]: x for x in score.test_rows(kv_of("probe-err.txt"))}
check("CAM01 权限缺失 → collection_status=DENIED / permission_state=denied",
      _terr["CAM01"]["collection_status"] == "DENIED" and _terr["CAM01"]["permission_state"] == "denied")
check("H01 来源缺失 → collection_status=MISSING", _terr["H01"]["collection_status"] == "MISSING")
check("ATT01 超时 → collection_status=ERROR", _terr["ATT01"]["collection_status"] == "ERROR")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] B1 结果模型测试通过")
