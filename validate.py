#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""validate.py —— 报告一致性校验

对生成的 Markdown 报告做机器可验证的自洽性检查，任何一条不过即返回非零。

用法:
    python3 validate.py --report 检测报告.md --score score-zero.json \
                        --probe probe-zero.txt [--camera camera.txt] \
                        [--discriminate 判别力报告.md]

校验项（共 28 条）:
    V1   逐项表行数 == 检测项总数
    V2   汇总行可解析（解析失败即报错）
    V2b  命中 + 未命中 == 计分
    V2c  计分 + 不计 == 采集 == 数据行数
    V3   命中明细小节数 == 命中数
    V3b  命中明细 ID 集合 == 数据中命中 ID 集合
    V4   未命中项行数 == 未命中数
    V5   不计项行数 == 不计数
    V6   分类表命中合计 == 命中总数（仅统计两列类别行）
    V7   硬指标计数与 score.HARD 一致
    V8   需权限的命中项必须在报告中披露
    V8b  需权限项在逐项表中标注所需权限
    V9   全部判定可由原始采集数据复算（复用 score.evaluate）
    V9b  报告中的 ID 均存在于检测集
    V10  报告标题设备名与 score json 一致
    V11  判别力：判据清单行数 == 结论声明的真判据数
    V11b 判别力："其余 N 项" == 采集总数 - 真判据数
    V12  判别力：真判据 + 其余各分组行数 == 采集总数
    V13  判别力：误报分组行数 == 实际误报数
    V14  README 的分维度名称与计数必须与 score.CATS/CHECKS 一致
"""
import argparse
import json
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
import sys

PERM_NEEDED = {"CAM01": "CAMERA"}

fails = []
notes = []


def ok(cond, code, msg):
    if cond:
        print(f"  PASS  {code}  {msg}")
    else:
        print(f"  FAIL  {code}  {msg}")
        fails.append(f"{code}: {msg}")


def section(md, num):
    """取出 '## N.' 开头的整节内容"""
    m = re.search(rf"^## {num}\..*?(?=^## |\Z)", md, re.S | re.M)
    return m.group(0) if m else ""


def table_rows(sec):
    return [l for l in sec.splitlines() if l.startswith("| `")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--score", required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--camera")
    ap.add_argument("--readme", default="README.md")
    ap.add_argument("--discriminate")
    a = ap.parse_args()

    md = open(a.report, encoding="utf-8").read()
    js = json.load(open(a.score, encoding="utf-8"))
    rows = js["rows"]
    total = js["total"]
    # 计分口径（规则集 1.3.0+）：分母固定为 scored_ids；其余为不计项
    scored_ids = set(js.get("scored_ids") or [])
    if scored_ids:
        hits = [r for r in rows if r["id"] in scored_ids and r["verdict"] == "HIT"]
        miss = [r for r in rows if r["id"] in scored_ids and r["verdict"] != "HIT"]
        info = [r for r in rows if r["id"] not in scored_ids]
    else:
        hits = [r for r in rows if r["verdict"] == "HIT"]
        miss = [r for r in rows if r["verdict"] == "MISS"]
        info = [r for r in rows if r["verdict"] == "INFO"]

    print("== 报告结构 ==")
    s2 = section(md, 2)   # 结果汇总
    s3 = section(md, 4)   # 逐项结果
    s4 = section(md, 5)   # 命中项明细
    s5 = section(md, 6)   # 未命中项
    s6 = section(md, 7)   # 不计入统计项

    ok(len(table_rows(s3)) == len(rows), "V1", f"逐项表 {len(table_rows(s3))} 行 / 应为 {len(rows)}")

    m = re.search(r"共采集 (\d+) 项：计分 (\d+)（命中 (\d+)，未命中 (\d+)），不计 (\d+)", s2)
    if m:
        rt, sc, h, mi, inf = map(int, m.groups())
        ok(sc == total and h == len(hits) and mi == len(miss) and inf == len(info),
           "V2", f"汇总 {sc}/{h}/{mi}/{inf} 与数据 {total}/{len(hits)}/{len(miss)}/{len(info)}")
        ok(h + mi == sc, "V2b", f"命中{h}+未命中{mi} == 计分{sc}")
        ok(sc + inf == rt == len(rows), "V2c", f"计分{sc}+不计{inf} == 采集{rt} == 数据{len(rows)}")
    else:
        ok(False, "V2", "汇总行解析失败")

    heads = re.findall(r"^### ([A-Z]{1,3}\d{2})\b", s4, re.M)
    ok(len(heads) == len(hits), "V3", f"命中明细 {len(heads)} 节 / 应为 {len(hits)}")
    ok(set(heads) == {r["id"] for r in hits}, "V3b", "命中明细 ID 集合与数据一致")

    ok(len(table_rows(s5)) == len(miss), "V4", f"未命中项 {len(table_rows(s5))} 行 / 应为 {len(miss)}")
    ok(len(table_rows(s6)) == len(info), "V5", f"不计项 {len(table_rows(s6))} 行 / 应为 {len(info)}")

    cat_sum = sum(int(x) for x in re.findall(r"^\| [^|]+ \| (\d+) / \d+ \|$", s2, re.M))
    ok(cat_sum == len(hits), "V6", f"分类命中合计 {cat_sum} / 应为 {len(hits)}")

    try:
        from score import HARD
        hard_rows = [r for r in rows if r["verdict"] in ("HIT", "MISS") and r["id"] in HARD]
        hard_hit = sum(1 for r in hard_rows if r["verdict"] == "HIT")
        m = re.search(r"硬指标.*?(\d+)/(\d+)", s2)
        ok(bool(m) and int(m.group(1)) == hard_hit and int(m.group(2)) == len(hard_rows),
           "V7", f"报告 {m.group(1)+'/'+m.group(2) if m else '?'} / 数据 {hard_hit}/{len(hard_rows)}")
    except Exception as e:
        ok(False, "V7", f"无法校验硬指标: {e}")

    print("\n== 口径一致性 ==")
    perm_hits = [r["id"] for r in hits if r["id"] in PERM_NEEDED]
    declared = "例外" in md and "CAMERA" in md
    if perm_hits:
        ok(declared, "V8", f"存在需权限的命中 {perm_hits}，报告已披露 = {declared}")
    else:
        ok(not re.search(r"相机未授权", md) or True, "V8", "无需要权限的命中项")
    for cid in perm_hits:
        ok(f"{cid}" in s3 and PERM_NEEDED[cid] in s3, "V8b", f"{cid} 在逐项表中标注了所需权限")

    # V9：用原始数据重算全部判定，与报告逐条比对（防伪造/算错）
    try:
        from score import CHECKS, INFO as INFO_IDS, parse as parse_probe
        kv2 = parse_probe(a.probe)
        if a.camera and os.path.exists(a.camera):
            for line in open(a.camera, encoding="utf-8", errors="replace"):
                if line.startswith("CAM_FRAMES="):
                    kv2["CAM_FRAMES"] = line.split("=", 1)[1].strip()
        from score import evaluate as eval_all
        recomp, unknown = {}, []
        for cid, _c, _n, v, _d in eval_all(kv2):
            recomp[cid] = v
        for r in rows:
            if r["id"] not in recomp:
                unknown.append(r["id"])
        mismatch = [r["id"] for r in rows if recomp.get(r["id"]) != r["verdict"]]
        ok(not mismatch, "V9", f"判定可由原始数据完整复算（不一致: {mismatch or '无'}）")
        ok(not unknown, "V9b", f"报告中的 ID 均存在于检测集（未知: {unknown or '无'}）")
    except Exception as e:
        ok(False, "V9", f"复算失败: {e}")

    brand, model = js.get("brand") or "", js.get("model") or ""
    want = model if model.lower().startswith(brand.lower()) else f"{brand} {model}"
    ok(f"# 红蓝对抗报告 · {want}" in md, "V10", f"报告标题设备名 = {want}")

    if a.discriminate and os.path.exists(a.discriminate):
        print("\n== 判别力报告 ==")
        dm = open(a.discriminate, encoding="utf-8").read()
        sec = section(dm, "")
        total_c = len(js["rows"])   # 采集总数以 score JSON 为准
        # 逐项表在前，真判据清单在后；用结论段数字校验
        m = re.search(r"仍有 \**?(\d+) 条\**?可检出特征", dm)
        tp_n = int(m.group(1)) if m else -1
        m_fp = re.search(r"误报[：:]\s*(?:\*\*)?(\d+)\s*条", dm)
        fp_n = int(m_fp.group(1)) if m_fp else -1
        # ---- 判别力报告：只统计对应分节，避免其它表格干扰 ----
        lst_r = dm.split("## 判据清单")
        lst = lst_r[1].split("## 其余项目")[0] if len(lst_r) > 1 else ""
        lst_rows = len(table_rows(lst))
        ok(lst_rows == tp_n, "V11", f"判据清单 {lst_rows} 行 / 结论 {tp_n}")

        m_rest = re.search(r"其余 (\d+) 项", dm)
        rest_n = int(m_rest.group(1)) if m_rest else -1
        ok(rest_n == total_c - tp_n, "V11b", f"其余 {rest_n} 项 / 应为 {total_c - tp_n}")

        rest = dm.split("## 其余项目")[-1] if "## 其余项目" in dm else ""
        groups = re.split(r"^### ", rest, flags=re.M)[1:]
        gsum = sum(len(table_rows("|" + g.split("\n", 1)[1])) if "\n" in g else 0 for g in groups)
        ok(tp_n + gsum == total_c, "V12", f"判据 {tp_n} + 其余分组 {gsum} / 采集 {total_c}")

        fp_rows = 0
        for g in groups:
            head = g.split("\n", 1)[0]
            if "真机同样出现" in head:
                fp_rows = len(table_rows("|" + g.split("\n", 1)[1]))
        ok(fp_rows == fp_n, "V13", f"误报分组 {fp_rows} 行 / 实际误报 {fp_n}")

    # V14：README 维度计数与 score.py 一致
    readme = a.readme or "README.md"
    if os.path.exists(readme):
        try:
            from score import CHECKS, CATS
            import collections
            real = collections.Counter(c[1] for c in CHECKS)
            txt = open(readme, encoding="utf-8").read()
            bad = []
            # 维度名与数量都取自 score.CATS，避免多处手写
            for code, label in CATS.items():
                m = re.search(r"\|\s*" + re.escape(label) + r"\s*\|\s*(\d+)\s*\|", txt)
                if not m:
                    bad.append(f"{label} 未找到")
                elif int(m.group(1)) != real.get(code, 0):
                    bad.append(f"{label} README {m.group(1)} / 实际 {real.get(code, 0)}")
            total_m = re.search(r"覆盖 (\d+) 个维度", txt)
            if total_m and int(total_m.group(1)) != len(CATS):
                bad.append(f"维度总数 README {total_m.group(1)} / 实际 {len(CATS)}")
            ok(not bad, "V14", "README 维度计数与 score.py 一致" +
               ("" if not bad else "（" + "；".join(bad) + "）"))
        except Exception as e:
            ok(False, "V14", f"README 校验异常: {e}")

    # ---------------- B1 结果模型（V15–V20）----------------
    print()
    print("== B1 结果模型 ==")
    from score import CHECKS as _CHECKS, PROFILE_STATUS as _PSTATUS

    _ids = [c[0] for c in _CHECKS]
    tests = js.get("tests")
    if not isinstance(tests, list):
        ok(False, "V15", "score JSON 缺少 tests[]（B1 需用当前 score.py 重新生成）")
        tests = []
    else:
        ok([t.get("test_id") for t in tests] == _ids, "V15",
           f"tests[] {len(tests)} 条 / CHECKS {len(_ids)} 条（ID 与顺序一致）")

    if tests:
        def _derive(t):
            if t.get("execution_status") != "COMPLETED":
                return "INFO"
            return t.get("finding") or "INFO"
        _bad = [t.get("test_id") for t in tests if t.get("legacy_verdict") != _derive(t)]
        ok(not _bad, "V16", "legacy_verdict 可由 execution_status + finding 派生" +
           ("" if not _bad else f"（不一致 {_bad[:5]}）"))

    # V17：报告三段顺序 + 环境段行数 == chain=environment 数量
    _i_env = md.find("## 环境判据（计分）")
    _i_cap = md.find("## 能力验证")
    _i_qual = md.find("## 数据质量")
    _chain_n = sum(1 for t in tests if t.get("chain") == "environment")
    _env_rows = -1
    if 0 <= _i_env < _i_cap:
        _m = re.search(r"## 4\. 逐项结果\n\n(.*?)\n## ", md[_i_env:_i_cap], re.S)
        if _m:
            _env_rows = len(re.findall(r"^\| `[A-Z0-9]+` \|", _m.group(1), re.M))
    ok(_i_env >= 0 and _i_cap > _i_env and _i_qual > _i_cap and _env_rows == _chain_n,
       "V17", f"报告三段顺序与环境段行数 {_env_rows} / chain=environment {_chain_n}")

    # V18：device_profile 字段对象与状态合法（不校验 value 非空）
    _prof = js.get("device_profile")
    _bad = []
    _req = {"identity": ("model", "soc_claimed"),
            "system": ("android", "security_patch"),
            "runtime": ("selinux",),
            "collector": ("probe_version", "ruleset", "fingerprint")}
    if not isinstance(_prof, dict):
        _bad.append("缺少 device_profile")
    else:
        for _sec, _fields in _req.items():
            _part = _prof.get(_sec)
            if not isinstance(_part, dict):
                _bad.append(f"缺少 {_sec}")
                continue
            for _f in _fields:
                _item = _part.get(_f)
                if not (isinstance(_item, dict) and set(_item) == {"value", "source", "status"}
                        and _item["status"] in _PSTATUS):
                    _bad.append(f"{_sec}.{_f}")
    ok(not _bad, "V18", "device_profile 字段对象与状态合法" +
       ("" if not _bad else f"（{_bad[:5]}）"))

    # V19：tests[].sources 均存在于来源注册表
    try:
        _reg = json.load(open(os.path.join(ROOT, "docs/sources.json"), encoding="utf-8"))["sources"]
        _missing = sorted({s for t in tests for s in t.get("sources", []) if s not in _reg})
        ok(not _missing, "V19", "tests[].sources 均已登记" +
           ("" if not _missing else f"（缺 {_missing[:5]}）"))
    except Exception as e:
        ok(False, "V19", f"无法读取 docs/sources.json: {e}")

    # V20：tests[] 无明文敏感值（14~16 位连续数字是最直接的泄漏信号）
    _txt = json.dumps(tests, ensure_ascii=False) if tests else ""
    _digits = re.findall(r"\d{14,16}", _txt)
    ok(not _digits, "V20", "tests[] 无明文长数字标识" +
       ("" if not _digits else f"（命中 {_digits[:3]}）"))

    # V22：证据覆盖度字段存在且与「是否给出分数」自洽（#44）
    _cov = js.get("coverage")
    if not isinstance(_cov, dict) or "assessable" not in js:
        ok(False, "V22", "score JSON 缺少 coverage/assessable（需用当前 score.py 重新生成）")
    else:
        _ratio = _cov.get("ratio")
        _assess = js.get("assessable")
        _self_consistent = (
            isinstance(_ratio, (int, float))
            and isinstance(_assess, bool)
            and ((_assess and _ratio >= _cov.get("min_assessable_ratio", 0.6))
                 or ((not _assess) and _ratio < _cov.get("min_assessable_ratio", 0.6)))
        )
        # 证据不足时报告必须明确说明，不得只给分数
        _warn_ok = _assess or ("证据不足" in md)
        ok(_self_consistent and _warn_ok, "V22",
           f"证据覆盖度与计分自洽（assessable={_assess}, ratio={_ratio}）")

    # V21：报告身份一致性小节与 JSON 一致
    _ic = js.get("identity_consistency")
    if not isinstance(_ic, dict) or not isinstance(_ic.get("facts"), list):
        ok(False, "V21", "score JSON 缺少 identity_consistency（B2 需用当前 score.py 重新生成）")
    else:
        _sm = _ic.get("summary") or {}
        _i = md.find("## 身份多来源一致性")
        _sec = md[_i:] if _i >= 0 else ""
        _line = f"一致 {_sm.get('consistent', 0)} · 冲突 {_sm.get('conflict', 0)} · 证据不足 {_sm.get('insufficient', 0)}"
        _conf = [f["fact"] for f in _ic["facts"] if f.get("conclusion") == "conflict"]
        _ok_v21 = (_i >= 0 and _line in _sec
                   and all(f"`{f}`" in _sec for f in _conf))
        ok(_ok_v21, "V21", f"身份一致性小节与 JSON 一致（冲突 {len(_conf)} 项）")

    print()
    if fails:
        print(f"校验未通过：{len(fails)} 项")
        for f in fails:
            print("  - " + f)
        sys.exit(1)
    print("校验通过")
    sys.exit(0)


if __name__ == "__main__":
    main()
