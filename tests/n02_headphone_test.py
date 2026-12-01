#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N02 耳机蓝牙名识别回归（#49）

真实样本：
- Redmi K30 镜像：`Sony WF-SP800N`（旧规则已命中）
- SM-A5360 镜像：`JBL JBL Free`（旧规则漏检）
- SM-A5360 镜像 2：`Sennheiser PXC 550-II`（旧规则漏检）
- 真机 PJA110：`ERR:SecurityException`（不得误报）
"""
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


SAMSUNG = {"B_BRAND": "samsung", "B_MODEL": "SM-A5360"}

# 1) 真实命中样本（旧规则漏检的必须命中）
check("JBL JBL Free → 耳机", score.is_headphone_name("JBL JBL Free", SAMSUNG))
check("Sennheiser PXC 550-II → 耳机", score.is_headphone_name("Sennheiser PXC 550-II", SAMSUNG))
check("Sony WF-SP800N → 耳机（旧规则已命中，不得回退）",
      score.is_headphone_name("Sony WF-SP800N", SAMSUNG))

# 2) 真机/设备名不得误报
check("真机蓝牙名 ERR 不误报", not score.is_headphone_name("ERR:SecurityException:x", {}))
check("设备型号名不误报", not score.is_headphone_name("SM-A5360", SAMSUNG))
check("OnePlus PJA110 不误报",
      not score.is_headphone_name("OnePlus PJA110", {"B_BRAND": "OnePlus", "B_MODEL": "PJA110"}))
check("Sony 手机的蓝牙名不因品牌词误报",
      not score.is_headphone_name("Sony Xperia 1", {"B_BRAND": "Sony", "B_MODEL": "Xperia 1"}))
check("空值不误报", not score.is_headphone_name("", SAMSUNG))

# 3) 端到端：JBL 样本 N02 判定为 HIT
kv = dict(SAMSUNG)
kv.update({"B_RELEASE": "14", "B_SDK": "34", "S_BT_NAME": "JBL JBL Free"})
rows = {r[0]: r[3] for r in score.evaluate(kv)}
check("JBL 样本 N02=HIT", rows.get("N02") == "HIT", rows.get("N02"))
kv["S_BT_NAME"] = "ERR:SecurityException:x"
rows = {r[0]: r[3] for r in score.evaluate(kv)}
check("ERR 样本 N02 不为 HIT", rows.get("N02") != "HIT", rows.get("N02"))

# 4) 规则版本与指纹已升级到 1.2.0
check("规则版本 1.3.0", score.RULESET_VERSION == "1.3.0", score.RULESET_VERSION)
check("指纹已随语义变更（1.3.0）", score.ruleset_fingerprint() == 'da37ffc7322a88c9' and score.RULESET_VERSION == "1.3.0",
      score.ruleset_fingerprint())

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] N02 耳机识别回归通过")
