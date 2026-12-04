#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""首页评分口径提示门禁（#197 B5）

断言首页源码同时包含：
1. 相对指数标签标注「规则集内」
2. 底部版本行标注「分数仅同规则可比」
且首页不出现"提升/下降/改善"之类跨版本结论词。
"""
import os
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


ui = open(os.path.join(ROOT, "apk/src/com/dsh/probe/Ui.kt"), encoding="utf-8").read()
check("首页标注规则集内相对指数", "相对指数（规则集内）" in ui)
check("版本行标注仅同规则可比", "分数仅同规则可比" in ui)
for word in ("提升", "改善", "更安全"):
    check(f"首页不出现结论词「{word}」", word not in ui)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 首页评分口径提示门禁通过")
