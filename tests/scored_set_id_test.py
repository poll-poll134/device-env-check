#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scored_set_id / scored_set_version 门禁（#197）

scored_set_id 必须由**实际计分 rule IDs**规范化计算：
去重 → 字典序升序 → "\n" 连接 → UTF-8 → SHA-256（小写 hex）。
scored_set_version 是人工版本号，与 id 独立。

覆盖：
1. 顺序变化：同一集合不同传入顺序 → id 相同
2. 集合变化：增/删计分 ID → id 不同
3. 缺失元数据：JSON 无 scoring.scored_set_* → 不可比、无差值
4. 版本变化：同 id 但 scored_set_version 不同 → 不可比
5. 跨规则集 + 截图派生 34/7 vs 31/3：不可比、无差值、保留原始值
6. 双实现绑定：BuildInfo.SCORED_SET_ID/VERSION == score.py 计算值
"""
import hashlib
import json
import os
import re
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


def result(fp="8a6f171513c2ed81", version="1.3.0", set_id=None, total=31, hit=3,
           index=90.3, assessable=True, scored_ids=None, scoring=True):
    ids = scored_ids if scored_ids is not None else ["K02"]
    d = {"ruleset": {"version": "1.3.1", "fingerprint": fp},
         "total": total, "hit": hit, "score": index,
         "assessable": assessable, "rows": [], "scored_ids": ids}
    if scoring:
        d["scoring"] = {"scored_set_version": version,
                        "scored_set_id": set_id if set_id is not None
                        else score.scored_set_id_from_ids(ids)}
    return d


# 0) 哈希定义：排序 + 换行 + sha256
ids = score.scored_ids()
want = hashlib.sha256("\n".join(sorted(set(ids))).encode("utf-8")).hexdigest()
check("id 等于规范化 SHA-256", score.scored_set_id() == want)
check("id 为 64 位 hex", bool(re.fullmatch(r"[0-9a-f]{64}", score.scored_set_id())))

# 1) 顺序变化不改变 id
check("传入顺序不同 id 相同",
      score.scored_set_id_from_ids(ids) == score.scored_set_id_from_ids(list(reversed(ids))))
check("重复 ID 去重后 id 相同",
      score.scored_set_id_from_ids(ids + ids[:3]) == score.scored_set_id_from_ids(ids))

# 2) 集合变化改变 id
check("增加计分 ID → id 变化",
      score.scored_set_id_from_ids(ids + ["Z99"]) != score.scored_set_id())
check("删除计分 ID → id 变化",
      score.scored_set_id_from_ids(ids[:-1]) != score.scored_set_id())

# 3) 缺失元数据：同指纹也不可比
no_meta = result(scoring=False)
with_meta = result()
r = sc.compare(no_meta, with_meta)
check("缺失元数据不可比", r["comparable"] is False and r.get("delta") is None)
check("缺失元数据有明确说明",
      r.get("scored_set_metadata_missing") is True and "缺少" in (r.get("note") or ""))
check("缺失元数据仍保留计分范围差异字段",
      "removed_from_scoring" in r and "added_to_scoring" in r)

# 4) 版本变化：同 id 不同 version → 不可比
v2 = result(version="1.4.0")
r2 = sc.compare(with_meta, v2)
check("版本变化不可比", r2["comparable"] is False and r2.get("delta") is None)

# 5) 跨规则集 / 截图派生
old = result(fp="9433d27771e820b4", version="1.2.0", total=34, hit=7, index=79.4,
             scored_ids=["K02", "K04", "K05", "K06", "K07"])
r3 = sc.compare(old, with_meta)
check("跨规则集不可比", r3["comparable"] is False and r3.get("delta") is None)
check("跨规则集列出移出 K04–K07",
      set(r3.get("removed_from_scoring", [])) >= {"K04", "K05", "K06", "K07"},
      str(r3.get("removed_from_scoring")))
check("截图两版保留原始值", r3["a"]["index"] == 79.4 and r3["b"]["index"] == 90.3)

# 6) 双实现绑定
bi = open(os.path.join(ROOT, "apk/src/com/dsh/probe/BuildInfo.kt"), encoding="utf-8").read()
def grab(name):
    m = re.search(rf'{name} = "([0-9a-f.]+)"', bi)
    return m.group(1) if m else None
check("BuildInfo.SCORED_SET_ID == score.py", grab("SCORED_SET_ID") == score.scored_set_id())
check("BuildInfo.SCORED_SET_VERSION == score.py", grab("SCORED_SET_VERSION") == score.SCORED_SET_VERSION)

# 7) 真实 JSON 带两个字段
with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "s.json")
    subprocess.run([sys.executable, "score.py", "tests/fixtures/probe-cloud-a53.txt",
                    "--json", js], cwd=ROOT, capture_output=True)
    s = (json.load(open(js, encoding="utf-8")).get("scoring") or {})
    check("JSON 含 scored_set_version", s.get("scored_set_version") == score.SCORED_SET_VERSION)
    check("JSON 含 scored_set_id", s.get("scored_set_id") == score.scored_set_id())

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] scored_set_id/version 门禁通过")
