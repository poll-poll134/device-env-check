#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B2 身份一致性测试（设计 docs/b2-design.md）

覆盖：事实/来源结构、三态结论、缺失与权限不构成冲突、别名组、指纹分解、
真机零误报、真实云机差异（Redmi android_release）、不影响 tests[]/指纹。
"""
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


def kv_of(fx):
    return score.parse(os.path.join(ROOT, "tests/fixtures", fx))


def facts_of(ic):
    return {f["fact"]: f for f in ic["facts"]}


FACTS = ["model", "device_name", "brand", "product", "device_codename",
         "android_release", "build_id", "incremental", "build_type",
         "security_patch", "soc_platform", "hardware_vendor", "kernel_version",
         "release_sdk", "gpu_renderer", "display_resolution"]

# 1) 结构
ic = score.identity_consistency(kv_of("probe-cloud-redmi.txt"))
check("16 类事实齐全", sorted(f["fact"] for f in ic["facts"]) == sorted(FACTS),
      str([f["fact"] for f in ic["facts"]]))
check("每个事实带 sources 与合法结论",
      all(set(f) >= {"fact", "conclusion", "sources", "reason"}
          and f["conclusion"] in ("consistent", "conflict", "insufficient")
          for f in ic["facts"]))
check("每个来源带 value/status",
      all(set(v) == {"value", "source", "status"}
          for f in ic["facts"] for v in f["sources"].values()))
check("汇总计数与事实一致",
      ic["summary"]["consistent"] + ic["summary"]["conflict"] + ic["summary"]["insufficient"]
      == len(ic["facts"]))

# 2) 真机零误报冲突（验收标准 7）
real = score.identity_consistency(kv_of("probe-real-pja110.txt"))
check("真机样本无 conflict", real["summary"]["conflict"] == 0, str(real["summary"]))
check("真机 model 为 insufficient（市场名不参与比对）",
      facts_of(real)["model"]["conclusion"] == "insufficient")

# 3) 真实差异：Redmi 指纹释放版与 Build 不一致
redmi = facts_of(score.identity_consistency(kv_of("probe-cloud-redmi.txt")))
check("Redmi android_release 冲突被检出",
      redmi["android_release"]["conclusion"] == "conflict",
      str(redmi["android_release"]))

# 4) 掩码值不可用（fixtures 中的 *** 不应造成假冲突）
check("被掩码的 S_DEVICE_NAME 不作为可用来源",
      redmi["device_name"]["conclusion"] == "insufficient",
      str(redmi["device_name"]))

# 5) 单来源必须 insufficient（不得 consistent）
a53 = facts_of(score.identity_consistency(kv_of("probe-cloud-a53.txt")))
check("单来源事实为 insufficient", a53["model"]["conclusion"] == "insufficient")

# 6) 别名组：同组视为一致；未知别名给 conflict(alias_unknown)
alias_kv = {"B_SOC_MODEL": "SM8550", "G_ro_board_platform": "kalama"}
f = facts_of(score.identity_consistency(alias_kv))["soc_platform"]
check("SM8550 ↔ kalama 经别名组判 consistent", f["conclusion"] == "consistent", str(f))
unknown_kv = {"B_SOC_MODEL": "SM9999", "G_ro_board_platform": "some_platform"}
f2 = facts_of(score.identity_consistency(unknown_kv))["soc_platform"]
check("未知平台别名 → conflict(alias_unknown)",
      f2["conclusion"] == "conflict" and f2["reason"] == "alias_unknown", str(f2))

# 7) 指纹分解
kv = {"B_FINGERPRINT": "BrandX/prod/device:14/ID1/INC1:user/release-keys",
      "B_TYPE": "user"}
fp = score._fingerprint_parts(kv)
check("指纹 8 段可分解", fp.get("FP_BRAND") == "BrandX" and fp.get("FP_DEVICE") == "device"
      and fp.get("FP_RELEASE") == "14" and fp.get("FP_TYPE") == "user", str(fp))
icp = facts_of(score.identity_consistency(kv))
check("指纹 build_type 与 Build.TYPE 一致", icp["build_type"]["conclusion"] == "consistent")

# 8) 不影响 tests[] 与规则指纹
check("规则指纹与规则版本一致（1.3.3）", score.ruleset_fingerprint() == '2a2c859d4d7e0336' and score.RULESET_VERSION == "1.3.3")
t = score.test_rows(kv_of("probe-cloud-redmi.txt"))
check("tests[] 不含 identity_consistency 字段", all("identity_consistency" not in x for x in t))

# 8b) 输出层脱敏（canary 会检查 JSON 无明文）
_mask_ic = score.identity_consistency({"S_DEVICE_NAME": "CanaryPhoneXYZ"})
check("敏感来源输出已脱敏", "CanaryPhoneXYZ" not in json.dumps(_mask_ic, ensure_ascii=False))

# 9) score --json 输出该字段
tmp = tempfile.mkdtemp()
sj = os.path.join(tmp, "s.json")
subprocess.run([sys.executable, "score.py", "tests/fixtures/probe-cloud-redmi.txt", "--json", sj],
               cwd=ROOT, capture_output=True)
d = json.load(open(sj, encoding="utf-8"))
check("--json 含 identity_consistency", "identity_consistency" in d)
import shutil
shutil.rmtree(tmp, ignore_errors=True)

# 10) 报告小节 + validate V21
tmp2 = tempfile.mkdtemp()
sj2 = os.path.join(tmp2, "s.json")
report = os.path.join(tmp2, "r.md")
disc = os.path.join(tmp2, "d.md")
real_j = os.path.join(tmp2, "b.json")
subprocess.run([sys.executable, "score.py", "tests/fixtures/probe-cloud-redmi.txt", "--json", sj2],
               cwd=ROOT, capture_output=True)
subprocess.run([sys.executable, "report_doc.py", "tests/fixtures/probe-cloud-redmi.txt", sj2, report],
               cwd=ROOT, capture_output=True)
subprocess.run([sys.executable, "score.py", "tests/fixtures/probe-real-pja110.txt", "--json", real_j],
               cwd=ROOT, capture_output=True)
subprocess.run([sys.executable, "compare_multi.py", sj2, real_j, "--out", disc],
               cwd=ROOT, capture_output=True)
text = open(report, encoding="utf-8").read()
check("报告含身份一致性小节", "## 身份多来源一致性" in text)
check("报告列出 Redmi 的 release 冲突", "`android_release`" in text and "`FP_RELEASE`=12" in text)
v = subprocess.run([sys.executable, "validate.py", "--report", report, "--score", sj2,
                    "--probe", "tests/fixtures/probe-cloud-redmi.txt", "--discriminate", disc],
                   cwd=ROOT, capture_output=True, text=True)
check("validate 通过（含 V21）", v.returncode == 0, (v.stdout + v.stderr)[-300:])
check("validate 输出 V21", "V21 " in v.stdout, v.stdout[-200:])
shutil.rmtree(tmp2, ignore_errors=True)



# 11) 别名表文档与实现同步
_r = subprocess.run([sys.executable, "scripts/gen_platform_aliases.py", "--check"],
                    cwd=ROOT, capture_output=True, text=True)
check("platform-aliases.json 与实现一致", _r.returncode == 0, (_r.stdout + _r.stderr)[-200:])
_pa = json.load(open(os.path.join(ROOT, "docs/platform-aliases.json"), encoding="utf-8"))
check("别名文档含 sm8550/kalama 组",
      "kalama" in _pa["groups"].get("sm8550", []), str(_pa["groups"].get("sm8550")))
check("别名文档含 release_sdk 映射", _pa.get("release_sdk", {}).get("14") == 34)


# 12) release ↔ SDK 映射事实
_r14 = facts_of(score.identity_consistency({"B_RELEASE": "14", "B_SDK": "34"}))["release_sdk"]
check("14↔34 映射一致", _r14["conclusion"] == "consistent", str(_r14))
_rbad = facts_of(score.identity_consistency({"B_RELEASE": "14", "B_SDK": "33"}))["release_sdk"]
check("14↔33 映射冲突", _rbad["conclusion"] == "conflict", str(_rbad))
_runk = facts_of(score.identity_consistency({"B_RELEASE": "99", "B_SDK": "99"}))["release_sdk"]
check("未收录版本 → insufficient(release_not_in_map)",
      _runk["conclusion"] == "insufficient" and _runk["reason"] == "release_not_in_map", str(_runk))


# 13) GPU 渲染器与显示分辨率
_g = facts_of(score.identity_consistency(kv_of("probe-cloud-a53.txt")))["gpu_renderer"]
check("GPU 渲染器两来源一致（A53）", _g["conclusion"] == "consistent", str(_g))
_dr = facts_of(score.identity_consistency(kv_of("probe-cloud-redmi.txt")))["display_resolution"]
check("Redmi 显示分辨率冲突被检出", _dr["conclusion"] == "conflict", str(_dr))
_da = facts_of(score.identity_consistency(kv_of("probe-cloud-a53.txt")))["display_resolution"]
check("A53 显示分辨率一致", _da["conclusion"] == "consistent", str(_da))
_real13 = facts_of(score.identity_consistency(kv_of("probe-real-pja110.txt")))
check("真机显示分辨率不误报冲突", _real13["display_resolution"]["conclusion"] == "insufficient",
      str(_real13["display_resolution"]))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] B2 身份一致性测试通过")
