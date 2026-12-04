#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""产品方向边界门禁（#88 裁定）

背景：product-vision.md 曾描述"覆盖全部硬件能力的检测平台"，与 2026-12-01 产品裁定冲突。
本测试把方向约束固化为可执行断言，防止后续文档/README 漂移回能力扩张路线。

断言：
1. product-vision.md 明确核心定位=设备环境风控围栏，且泛硬件能力为 optional diagnostic
2. 不得把 Camera/Audio/Codec/Graphics 等写成核心主线或"后续能力验证阶段"
3. README 与 product-vision 的定位/边界一致
4. 可选专项诊断的默认行为（关闭、不计分、不进首页/摘要）在文档中有明确表述
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


vision = open(os.path.join(ROOT, "docs/product-vision.md"), encoding="utf-8").read()
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()

# 1) 核心定位
for phrase in ("设备环境风控围栏", "安全入口", "社媒"):
    check(f"product-vision 含核心定位「{phrase}」", phrase in vision)

# 2) 泛硬件能力必须明确降级
check("product-vision 明确 optional diagnostic",
      "optional diagnostic" in vision.lower() or "可选专项诊断" in vision)
check("product-vision 明确默认关闭", "默认" in vision and "关闭" in vision)
check("product-vision 明确不计分", "不计分" in vision)
check("product-vision 明确不进首页/摘要",
      "不进入首页" in vision or "不进首页" in vision)

# 3) 禁止把泛硬件写成核心主线或后续路线
FORBIDDEN = [
    (r"后续能力验证阶段", "旧的「后续能力验证阶段」路线必须移除"),
    (r"Camera\s*实际打开和出帧[^。\n]*作为[^。\n]*主线", "泛硬件不得作为核心主线"),
]
for rx, why in FORBIDDEN:
    check(f"product-vision 无过时表述：{why}", not re.search(rx, vision))

# 「覆盖所有 Android 硬件」只允许以否定形式出现（不是 / 不做 / 不得）
hits = [m.start() for m in re.finditer("覆盖所有 Android 硬件", vision)]
negated = all(any(n in vision[max(0, i - 12):i] for n in ("不是", "不做", "不得"))
              for i in hits)
check("product-vision 对「覆盖所有 Android 硬件」只做否定表述", negated, str(hits))

# 4) README 一致性
check("README 含核心定位「设备环境风控围栏」", "设备环境风控围栏" in readme)
check("README 说明泛硬件为 optional diagnostic",
      "optional diagnostic" in readme.lower() or "可选专项诊断" in readme)
check("README 链接 product-vision", "docs/product-vision.md" in readme)

# 5) 架构指导文档存在且声明边界
guide = os.path.join(ROOT, "docs/architecture/product-direction-guidance-126-127.md")
check("存在产品架构指导文档", os.path.exists(guide))
if os.path.exists(guide):
    g = open(guide, encoding="utf-8").read()
    check("架构指导声明明确不属于核心主线的能力",
          "不属于当前核心主线" in g)
    check("架构指导声明泛硬件只保留为 opt-in 资产",
          "opt-in" in g and "不得进入默认执行" in g)

# 可比范围必须写清（#197 B2）
check("产品愿景写明同规则集内可比",
      "同一规则集/指纹内" in open(os.path.join(ROOT, "docs/product-vision.md"),
                                    encoding="utf-8").read())

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 产品方向边界门禁通过")
