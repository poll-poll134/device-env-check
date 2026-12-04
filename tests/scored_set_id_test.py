#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scored_set_id 反例测试（#197）

四类反例：
1. 跨规则集（1.2.0 → 1.3.1）：不可比、无差值、列出 K04–K07 移出
2. 同指纹但计分集合版本不同：不可比、无差值、说明 scored_set_id
3. 任一份评估不可用（assessable=false）：不可比、无差值
4. 截图派生 34/7（1.2.0）vs 31/3（1.3.0）：不可比，只保留原始数值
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
import score_comparability as sc  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def result(ruleset="1.3.1", fp="8a6f171513c2ed81", set_id="1.3.0", total=31, hit=3,
           score_value=90.3, assessable=True, scored_ids=None):
    d = {"ruleset": {"version": ruleset, "fingerprint": fp},
         "scoring": {"scored_set_id": set_id},
         "total": total, "hit": hit, "score": score_value,
         "assessable": assessable, "rows": []}
    if scored_ids is not None:
        d["scored_ids"] = scored_ids
    return d


# 0) 当前 JSON 必须带 scored_set_id，且与 score.py 常量一致
check("score.py 暴露 SCORED_SET_ID", getattr(score, "SCORED_SET_ID", None) == "1.3.0")
with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "s.json")
    subprocess.run([sys.executable, "score.py", "tests/fixtures/probe-cloud-a53.txt",
                    "--json", js], cwd=ROOT, capture_output=True)
    data = json.load(open(js, encoding="utf-8"))
    check("JSON scoring.scored_set_id 存在",
          (data.get("scoring") or {}).get("scored_set_id") == score.SCORED_SET_ID)

# 1) 跨规则集（合成旧版：无 scoring 字段，模拟 v1.7.5）
old = result(ruleset="1.2.0", fp="9433d27771e820b4", set_id=None, total=34, hit=7,
             score_value=79.4)
old["scoring"] = {}
new = result()
r1 = sc.compare(old, new)
check("跨规则集不可比", r1["comparable"] is False)
check("跨规则集无差值", r1.get("delta") is None)

# 2) 同指纹但 scored_set_id 不同
a = result(set_id="1.2.0", total=34, hit=7, score_value=79.4)
r2 = sc.compare(a, new)
check("计分集合版本不同即不可比", r2["comparable"] is False and r2.get("delta") is None)
check("说明含 scored_set_id", "scored_set_id" in (r2.get("note") or ""))

# 3) 评估不可用
b = result(assessable=False)
r3 = sc.compare(new, b)
check("assessable=false 不可比", r3["comparable"] is False and r3.get("delta") is None)

# 4) 截图派生：34/7（1.2.0）vs 31/3（1.3.0），不产生 +10.9 之类结论
shot_old = result(ruleset="1.2.0", fp="9433d27771e820b4", set_id="1.2.0",
                  total=34, hit=7, score_value=79.4,
                  scored_ids=["K02", "K04", "K05", "K06", "K07"])
shot_new = result(total=31, hit=3, score_value=90.3, scored_ids=["K02"])
r4 = sc.compare(shot_old, shot_new)
check("截图两版不可比", r4["comparable"] is False)
check("截图两版不输出差值", "delta" not in r4 or r4["delta"] is None)
check("保留原始数值", r4["a"]["index"] == 79.4 and r4["b"]["index"] == 90.3)
check("列出移出计分 K04–K07",
      set(r4.get("removed_from_scoring", [])) >= {"K04", "K05", "K06", "K07"},
      str(r4.get("removed_from_scoring")))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] scored_set_id 四类反例通过")
