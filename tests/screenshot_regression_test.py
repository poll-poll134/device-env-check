#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""截图派生回归（#197）

**来源声明：本测试的 34/7/79 与 31/3/90.3 来自客户 UI 截图派生值，不是原始 probe，
也不是 raw-data fixture。**只能验证"截图算术与判据语义"，不能替代 #156 的原始数据归因。

覆盖：
1. 旧版 34 项 / 7 HIT：27/34 = 79.4，UI 整数显示 79
2. 新版 31 项 / 3 HIT：28/31 = 90.3（一位小数）
3. CAM01 两版判定语义一致：identical=true 或 lum_std<0.01 → HIT
4. H01 未判定（缺 SoC/拓扑）是 INFO，不是 HIT
5. K04–K07：旧实现计入计分；新实现不计分但仍是采集可用性项
6. 跨规则集比较不出现"差值"，只给原始数值与计分范围变化
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import score  # noqa: E402
import frozen_replay as fr  # noqa: E402
import score_comparability as sc  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def cam01(kv):
    fn = next(vf for cid, cat, name, vf, df in score.CHECKS if cid == "CAM01")
    return fn(kv)


def h01_verdict(kv):
    rows = score.evaluate(kv)
    return next(r[3] for r in rows if r[0] == "H01")


# 1) 旧版截图算术（UI 整数显示）
check("旧版 27/34 = 79.4", round((34 - 7) / 34 * 100, 1) == 79.4)
check("旧版 UI 显示整数 79", int((34 - 7) / 34 * 100) == 79)
# 2) 新版截图算术
check("新版 28/31 = 90.3", round((31 - 3) / 31 * 100, 1) == 90.3)
check("新版不取整（一位小数）", (31 - 3) / 31 * 100 != 90)

# 3) CAM01 语义：不能把 identical=false 误读为未命中
check("CAM01 identical=true → HIT", cam01({"CAM_FRAMES": "identical=true lum_std=0.00"}))
check("CAM01 identical=false 但 lum_std=0.00 → HIT",
      cam01({"CAM_FRAMES": "identical=false lum_std=0.00"}))
check("CAM01 正常画面 → MISS", not cam01({"CAM_FRAMES": "identical=false lum_std=0.42"}))

# 4) H01 未判定是 INFO，不是 HIT
check("H01 缺 SoC → INFO", h01_verdict({"F_CPU_PARTS": "", "B_SOC_MODEL": ""}) == "INFO")

# 4.5) 显示语义：旧版整数截断、新版一位小数（#197 C2）
old_ui = open(os.path.join(fr.worktree("v1.7.5"), "apk/src/com/dsh/probe/Ui.kt"), encoding="utf-8").read()
old_sc = open(os.path.join(fr.worktree("v1.7.5"), "apk/src/com/dsh/probe/Scorer.kt"), encoding="utf-8").read()
new_ui = open(os.path.join(ROOT, "apk/src/com/dsh/probe/Ui.kt"), encoding="utf-8").read()
new_sc = open(os.path.join(ROOT, "apk/src/com/dsh/probe/Scorer.kt"), encoding="utf-8").read()
check("旧版 score 为 Int（整数截断）", "val score: Int" in old_sc)
check("旧版整数除法", "((scored.size - hit) * 100) / scored.size" in old_sc)
check("旧首页直接 toString()", "r.score.toString()" in old_ui)
check("新版 score 为 Double", "val score: Double" in new_sc)
check("新版一位小数格式化", 'String.format(java.util.Locale.US, "%.1f", r.score)' in new_ui)

# 5) K04–K07 计分范围
old = fr.impl_meta("v1.7.5")
old_scored = set(old["checks"]) - set(old["info"]) - set(old["availability"])
check("旧实现把 K04–K07 计入计分", {"K04", "K05", "K06", "K07"} <= old_scored)
new_scored = set(score.scored_ids())
check("新实现不计分 K04–K07", not ({"K04", "K05", "K06", "K07"} & new_scored))
check("K04–K07 仍是采集可用性项（单独展示）", set(score.AVAILABILITY) == {"K04", "K05", "K06", "K07"})

# 6) 跨规则集比较：不可比、无差值、列出范围变化
old_p = os.path.join(ROOT, "docs/evidence/data/v160-redmi-probe.txt")
with tempfile.TemporaryDirectory() as d:
    old_json = os.path.join(d, "old.json")
    new_json = os.path.join(d, "new.json")
    subprocess.run([sys.executable, "score.py", os.path.abspath(old_p), "--json", old_json],
                   cwd=fr.worktree("v1.7.5"), capture_output=True)
    subprocess.run([sys.executable, "score.py", os.path.abspath(old_p), "--json", new_json],
                   cwd=ROOT, capture_output=True)
    a = json.load(open(old_json, encoding="utf-8"))
    b = json.load(open(new_json, encoding="utf-8"))
    r = sc.compare(a, b)
    check("跨规则集判定为不可比", r["comparable"] is False)
    check("不可比时不输出差值", r.get("delta") is None)
    check("列出移出计分 K04–K07",
          set(r.get("removed_from_scoring", [])) >= {"K04", "K05", "K06", "K07"},
          str(r.get("removed_from_scoring")))
    check("附带不可直接比较说明", "不可直接比较" in (r.get("note") or ""))

    # 同指纹但评估不可用 → 不给差值（Codex P2）
    import copy
    b2 = copy.deepcopy(b)
    b2["assessable"] = False
    r2 = sc.compare(b, b2)
    check("评估不可用时不比较", r2["comparable"] is False and r2.get("delta") is None,
          str(r2)[:160])

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 截图派生回归通过（非原始 probe，仅验证算术与语义）")
