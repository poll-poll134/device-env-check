#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 #162 Phase 2 源码级能力盘点：docs/research/capability-inventory.{json,md}

从当前源码/规则定义自动生成，避免手工估数：
- scored_rules：计分规则（ID/类别/名称/输入键/分母归属）
- fixed_info / availability：不计分的固定 INFO 与采集可用性判据
- collected_keys：采集键（角色/默认或 opt-in/源码位置/消费者）
- diagnostics：RI_*/EC_* 等诊断字段
- capability_checks：capabilities() 消费的能力字段
- derived_facts：score.py 派生函数及其输入键
- duplicates：同一键多次采集 / 同一路径重复读取
- unregistered_collected_keys：MainActivity 采集但未登记到 collect-key-map 的键

用法：
    python3 scripts/gen_capability_inventory.py           # 写入
    python3 scripts/gen_capability_inventory.py --check   # 校验是否最新
"""
import ast
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score  # noqa: E402

OUT_JSON = os.path.join(ROOT, "docs/research/capability-inventory.json")
OUT_MD = os.path.join(ROOT, "docs/research/capability-inventory.md")
KEYMAP = os.path.join(ROOT, "docs/collect-key-map.json")
MAIN = os.path.join(ROOT, "apk/src/com/dsh/probe/MainActivity.java")


def main_collected():
    """MainActivity 中 safe("KEY"/kv("KEY" 的采集键与行号；同键多次记录。"""
    text = open(MAIN, encoding="utf-8").read()
    out = {}
    for i, line in enumerate(text.splitlines(), 1):
        for m in re.finditer(r'(?:safe|kv)\("([A-Z][A-Za-z0-9_.-]{2,})"', line):
            out.setdefault(m.group(1), []).append(i)
    return out


def source_reads():
    """同一路径被重复读取的次数（如 /proc/self/maps）。"""
    text = open(MAIN, encoding="utf-8").read()
    cnt = {}
    for m in re.finditer(r'readFile\("([^"]+)"\)|readLinesCapped\("([^"]+)"', text):
        p = m.group(1) or m.group(2)
        cnt[p] = cnt.get(p, 0) + 1
    return {p: n for p, n in cnt.items() if n > 1}


def functions_consuming(score_src, fn_names, allowed=None):
    """收集指定函数集合（含其调用的模块级函数）读取的 kv 键。"""
    tree = ast.parse(score_src)
    fns = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    seen, calls, keys = set(), [], set()
    queue = list(fn_names)
    while queue:
        name = queue.pop()
        if name in seen or name not in fns:
            continue
        seen.add(name)
        node = fns[name]
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name):
                calls.append(sub.func.id)
                if sub.func.id in fns and sub.func.id not in seen:
                    queue.append(sub.func.id)
            # kv.get("X") / kv["X"]
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) \
                    and sub.func.attr == "get" and sub.args \
                    and isinstance(sub.args[0], ast.Constant) and isinstance(sub.args[0].value, str):
                keys.add(sub.args[0].value)
            if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name) \
                    and sub.value.id == "kv" and isinstance(sub.slice, ast.Constant) \
                    and isinstance(sub.slice.value, str):
                keys.add(sub.slice.value)
            # 变量键（如 for k in ("CODEC_AVC_DEC", ...): kv.get(k)）：
            # 采集函数内的键常量本身也要计入，否则盘点会漏掉能力检查字段（Codex P2）
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str) \
                    and re.match(r"^[A-Z][A-Za-z0-9_.-]{2,}$", sub.value) \
                    and (allowed is None or sub.value in allowed):
                keys.add(sub.value)
    return sorted(k for k in keys if re.match(r"^[A-Z][A-Za-z0-9_.-]{2,}$", k)), sorted(set(calls))


def main():
    keymap = json.load(open(KEYMAP, encoding="utf-8"))["keys"]
    collected = main_collected()
    jmap = score.judge_key_map()
    info_ids = {c[0] for c in score.CHECKS} & set(score.INFO)
    avail = set(score.AVAILABILITY)
    scored = set(score.scored_ids())

    rules = []
    for cid, cat, name, _fn, _df in score.CHECKS:
        status = "scored" if cid in scored else ("fixed_info" if cid in info_ids else
                                                ("availability" if cid in avail else "other"))
        rules.append({
            "id": cid, "category": cat, "name": name, "status": status,
            "input_keys": jmap.get(cid, []),
            "source": "score.py CHECKS",
        })

    score_src = open(os.path.join(ROOT, "score.py"), encoding="utf-8").read()
    allowed_keys = set(keymap)
    cap_keys, cap_calls = functions_consuming(score_src, ["capabilities"], allowed_keys)
    derived = []
    judge_keys = sorted({k for ks in score.judge_key_map().values() for k in ks})
    for fn in ("capabilities", "device_profile", "environment_assessment", "coverage"):
        keys, calls = functions_consuming(score_src, [fn], allowed_keys)
        item = {"function": fn, "input_keys": keys, "calls": calls[:12]}
        if fn == "coverage":
            # 覆盖度通过 judge_key_map() 间接读取，键来自变量；显式解析依赖来源
            item["input_keys"] = judge_keys
            item["dynamic"] = True
            item["key_source"] = "score.judge_key_map()"
        if fn == "environment_assessment":
            item["kind"] = "schema_only"
            item["note"] = "B1 只保留 schema，不读取 kv；无输入键属于设计而非遗漏"
        derived.append(item)

    diag_keys = {k: v for k, v in keymap.items() if v.get("role") == "diagnostic"}
    collected_keys = []
    for k, meta in sorted(keymap.items()):
        lines = collected.get(k, [])
        collected_keys.append({
            "key": k, "role": meta.get("role"), "opt_in": bool(meta.get("opt_in")),
            "used_by": meta.get("used_by") or [],
            "main_activity_lines": lines,
            "source": "apk/src/com/dsh/probe/MainActivity.java" if lines else "未在 MainActivity 直接采集",
        })
    unregistered = sorted(k for k in collected if k not in keymap)
    multi = {k: v for k, v in collected.items() if len(v) > 1}
    dup_paths = source_reads()

    inv = {
        "schema_version": 1,
        "issue": 162,
        "generated_from": {
            "master_file": "score.py",
            "ruleset_version": score.RULESET_VERSION,
            "ruleset_fingerprint": score.ruleset_fingerprint(),
            "scored_set_id": score.scored_set_id(),
        },
        "counts": {
            "checks_total": len(score.CHECKS),
            "scored_rules": len(scored),
            "fixed_info": len(info_ids),
            "availability": len(avail),
            "collected_keys": len(keymap),
            "diagnostic_keys": len(diag_keys),
            "unregistered_collected_keys": len(unregistered),
            "multi_collected_keys": len(multi),
        },
        "scored_rules": rules,
        "collected_keys": collected_keys,
        "diagnostics": {k: v for k, v in sorted(diag_keys.items())},
        "capability_checks": {"keys": cap_keys, "from": "score.capabilities()"},
        "derived_facts": derived,
        "duplicates": {
            "multi_collected_keys": multi,
            "repeated_path_reads": dup_paths,
        },
        "unregistered_collected_keys": unregistered,
        "notes": [
            "字段数 ≠ 独立检测能力数；scored_rules 才是进入指数的规则。",
            "diagnostics（RI_*/EC_*）为 opt-in，不计分、不改规则指纹。",
            "unregistered_collected_keys 是采集但未登记角色的键，需在后续清理或登记。",
        ],
    }

    md = ["# 能力盘点（自动生成，#162 Phase 2）", "",
          "> 由 `scripts/gen_capability_inventory.py` 从当前源码/规则定义生成；"
          "`--check` 保证最新。字段数 ≠ 独立检测能力数。", "",
          f"- 规则集：{score.RULESET_VERSION} / `{score.ruleset_fingerprint()}`",
          f"- 判据：{len(score.CHECKS)}（计分 {len(scored)} / 固定 INFO {len(info_ids)} / 采集可用性 {len(avail)}）",
          f"- 采集键：{len(keymap)}（诊断 {len(diag_keys)}；未登记 {len(unregistered)}；重复采集 {len(multi)}）", "",
          "## 计分规则", "", "| ID | 类别 | 名称 | 输入键 |", "|---|---|---|---|"]
    for r in rules:
        if r["status"] == "scored":
            md.append(f"| `{r['id']}` | {r['category']} | {r['name']} | {'、'.join('`'+k+'`' for k in r['input_keys'][:6])} |")
    md += ["", "## 不计分判据", "", "| ID | 状态 | 输入键 |", "|---|---|---|"]
    for r in rules:
        if r["status"] != "scored":
            md.append(f"| `{r['id']}` | {r['status']} | {'、'.join('`'+k+'`' for k in r['input_keys'][:6])} |")
    md += ["", "## 诊断字段（opt-in，不计分）", "", "| 键 | 开关 |", "|---|---|"]
    for k, v in sorted(diag_keys.items()):
        md.append(f"| `{k}` | {'opt-in' if v.get('opt_in') else 'default'} |")
    md += ["", "## 能力检查字段（capabilities()）", ""]
    md.append("、".join(f"`{k}`" for k in cap_keys))
    md += ["", "## 派生事实", "", "| 函数 | 输入键 |", "|---|---|"]
    for d in derived:
        md.append(f"| `{d['function']}` | {'、'.join('`'+k+'`' for k in d['input_keys'][:10])} |")
    md += ["", "## 重复/未登记", "",
           f"- 重复采集键：{json.dumps(multi, ensure_ascii=False) if multi else '无'}",
           f"- 重复读取路径：{json.dumps(dup_paths, ensure_ascii=False) if dup_paths else '无'}",
           f"- 未登记采集键：{'、'.join('`'+k+'`' for k in unregistered) if unregistered else '无'}", ""]
    md_text = "\n".join(md)

    if "--check" in sys.argv:
        old = open(OUT_JSON, encoding="utf-8").read() if os.path.exists(OUT_JSON) else ""
        old_md = open(OUT_MD, encoding="utf-8").read() if os.path.exists(OUT_MD) else ""
        if old != json.dumps(inv, ensure_ascii=False, indent=1) + "\n" or old_md != md_text:
            print("[FAIL] 能力盘点不是最新，请运行 python3 scripts/gen_capability_inventory.py")
            return 1
        print("[PASS] 能力盘点与源码一致")
        return 0
    open(OUT_JSON, "w", encoding="utf-8").write(json.dumps(inv, ensure_ascii=False, indent=1) + "\n")
    open(OUT_MD, "w", encoding="utf-8").write(md_text)
    print(f"written: {OUT_JSON} / {OUT_MD}")
    print(f"  checks={len(score.CHECKS)} scored={len(scored)} keys={len(keymap)} "
          f"diagnostics={len(diag_keys)} unregistered={len(unregistered)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
