#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""客户多轮归因运行器门禁（#156 P0）

用合成导出包（2 轮 A/B）验证：
1. 能读取 zip 内 02-raw-data.txt 并重放
2. 三轮聚合分类正确：K04–K07 → scope_stable；无 impl_stable
3. 版本不一致时给出 WARN 但不中断
4. 不修改工作区
"""
import json
import os
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


before = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                        capture_output=True, text=True).stdout

A_SRC = os.path.join(ROOT, "docs/evidence/data/v160-redmi-probe.txt")
B_SRC = os.path.join(ROOT, "docs/evidence/data/v1180-cloud-3878-1202-probe.txt")


def make(src, ver, out):
    text = open(src, encoding="utf-8").read()
    text = "\n".join((f"PROBE_VERSION={ver}") if l.startswith("PROBE_VERSION=") else l
                     for l in text.splitlines()) + "\n"
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("02-raw-data.txt", text)
        z.writestr("03-summary.txt", "model=SYNTH\nscore=0\nhit=0\nscored=0\n")


with tempfile.TemporaryDirectory() as d:
    A = [os.path.join(d, f"A{i}.zip") for i in (1, 2)]
    B = [os.path.join(d, f"B{i}.zip") for i in (1, 2)]
    for i, p in enumerate(A, 1):
        make(A_SRC, "1.7.5", p)
    for i, p in enumerate(B, 1):
        make(B_SRC, "1.18.0", p)
    md, js = os.path.join(d, "r.md"), os.path.join(d, "r.json")
    r = subprocess.run([sys.executable, "scripts/attribution_run.py",
                        "--a", *A, "--b", *B, "--md", md, "--json", js],
                       cwd=ROOT, capture_output=True, text=True)
    check("多轮归因可运行", r.returncode == 0, (r.stdout + r.stderr)[-400:])
    data = json.load(open(js, encoding="utf-8")) if os.path.exists(js) else {}
    check("处理 2 轮", len(data.get("rounds", [])) == 2)
    prov = data.get("provenance", {})
    check("A 组版本 1.7.5", all(x["version"] == "1.7.5" for x in prov.get("A", [])))
    check("B 组版本 1.18.0", all(x["version"] == "1.18.0" for x in prov.get("B", [])))

    ident = data.get("identity") or {}
    check("JSON 含环境身份对比", "A_vs_B" in ident)
    check("合成 A/B 身份有差异", ident.get("same") is False, str(ident.get("A_vs_B"))[:120])
    check("身份覆盖逐轮记录", len(ident.get("coverage", {}).get("A", [])) == 2)
    agg = {x["rule_id"]: x["flag"] for x in data.get("aggregate", [])}
    scope = {k for k, v in agg.items() if v == "scope_stable"}
    check("K04–K07 判为 scope_stable", scope == {"K04", "K05", "K06", "K07"}, str(sorted(scope)))
    check("无 impl_stable", not any(v == "impl_stable" for v in agg.values()))
    md_text = open(md, encoding="utf-8").read() if os.path.exists(md) else ""
    check("报告包含输入核对与聚合分类",
          "## 输入核对" in md_text and "## 三轮聚合分类" in md_text)
    check("报告包含结论摘要", "## 结论摘要" in md_text)
    check("报告包含环境身份段", "## 环境身份" in md_text)
    check("报告标注环境身份已变化", "环境身份已变化" in md_text, md_text[:200])
    check("结论摘要给出判定", "**判定**" in md_text)
    # 合成输入 A/B 不同（Redmi vs 云机）→ 应判为输入差异
    check("输入不同时判定为输入差异", "两份输入存在差异" in md_text, md_text[:200])
    check("报告包含分数核对（App 显示 vs 重放）", "## 分数核对（App 显示 vs 重放）" in md_text)
    check("报告包含命中变化清单", "## 命中变化（逐轮配对 A → B，同实现）" in md_text)
    # 合成输入 A/B 本就不同（Redmi vs 云机），命中变化清单必须非空
    hc = md_text.split("## 命中变化（逐轮配对 A → B，同实现）")[-1].split("## 三轮聚合分类")[0] \
        if "## 命中变化（逐轮配对 A → B，同实现）" in md_text else ""
    check("命中变化清单非空", hc.count("|") >= 6 and "均无变化" not in hc, hc[:120])
    check("命中变化按逐轮配对展示", "r1:" in hc or "r2:" in hc, hc[:160])

    # 方向相反的抖动不能被聚合集合掩盖（Codex P2）
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import attribution_run as ar  # noqa: E402
    fake = [
        {"matrix": [{"rule_id": "I05", "new::A": "HIT", "new::B": "MISS"}]},
        {"matrix": [{"rule_id": "I05", "new::A": "MISS", "new::B": "HIT"}]},
    ]
    hc2 = ar.hit_changes(fake)
    check("方向相反的抖动标记为 jitter",
          hc2 and hc2[0][0] == "I05" and hc2[0][2] == "jitter", str(hc2))
    one = [{"matrix": [{"rule_id": "I06", "new::A": "MISS", "new::B": "HIT"}]},
           {"matrix": [{"rule_id": "I06", "new::A": "MISS", "new::B": "HIT"}]}]
    hc3 = ar.hit_changes(one)
    check("一致变化标记为 stable_change", hc3 and hc3[0][2] == "stable_change", str(hc3))
    # 某轮变化、另一轮不变 → 不能算 stable_change
    mixed = [{"matrix": [{"rule_id": "I07", "new::A": "HIT", "new::B": "MISS"}]},
             {"matrix": [{"rule_id": "I07", "new::A": "HIT", "new::B": "HIT"}]}]
    hc4 = ar.hit_changes(mixed)
    check("部分轮次变化标记为 jitter", hc4 and hc4[0][2] == "jitter", str(hc4))

    # P2-1：命中数变化必须被摘要如实说明（不能假设"命中数不变"）
    fake_hit = [{
        "old": {"A": {"hit": 8}, "B": {"hit": 8}},
        "new": {"A": {"hit": 4}, "B": {"hit": 4}},
        "matrix": [{"rule_id": "K04", "old::A": "HIT", "old::B": "HIT",
                    "new::A": None, "new::B": None, "scope": "old_only", "flag": "scope"}],
    }]
    dsum = "".join(ar.decision_summary(fake_hit, ar.aggregate(fake_hit)))
    check("命中变化被摘要说明", "命中数在旧/新实现间发生变化" in dsum, dsum[:200])

    # P2-2：同轮 A=B、但轮次间变化 → 判为轮次抖动，不能归因 A/B
    fake_j = [
        {"old": {"A": {"hit": 8}, "B": {"hit": 8}}, "new": {"A": {"hit": 8}, "B": {"hit": 8}},
         "matrix": [{"rule_id": "I05", "old::A": "HIT", "old::B": "HIT",
                     "new::A": "HIT", "new::B": "HIT", "scope": "both", "flag": "none"}]},
        {"old": {"A": {"hit": 8}, "B": {"hit": 8}}, "new": {"A": {"hit": 8}, "B": {"hit": 8}},
         "matrix": [{"rule_id": "I05", "old::A": "MISS", "old::B": "MISS",
                     "new::A": "MISS", "new::B": "MISS", "scope": "both", "flag": "none"}]},
    ]
    dsum2 = "".join(ar.decision_summary(fake_j, ar.aggregate(fake_j)))
    check("轮次抖动不归因 A/B", "轮次之间" in dsum2 or "抖动" in dsum2, dsum2[:200])

    # 版本不一致 → WARN 但不中断
    bad = os.path.join(d, "badA.zip")
    make(A_SRC, "1.18.0", bad)
    r2 = subprocess.run([sys.executable, "scripts/attribution_run.py",
                         "--a", bad, A[1], "--b", B[0], B[1], "--json", os.path.join(d, "r2.json")],
                        cwd=ROOT, capture_output=True, text=True)
    check("版本不一致给出 WARN 且不中断",
          r2.returncode == 0 and "[WARN] 版本不一致" in (r2.stdout + r2.stderr),
          (r2.stdout + r2.stderr)[-200:])

# 身份字段不足 → 报告"无法判断"，不能报一致
with tempfile.TemporaryDirectory() as dmini:
    ma = os.path.join(dmini, "A.zip"); mb = os.path.join(dmini, "B.zip")
    for pth, ver in ((ma, "1.7.5"), (mb, "1.18.0")):
        with zipfile.ZipFile(pth, "w") as z:
            z.writestr("02-raw-data.txt", f"PROBE_VERSION={ver}\nB_MODEL=X\n")
    mmd = os.path.join(dmini, "r.md")
    rm = subprocess.run([sys.executable, "scripts/attribution_run.py",
                         "--a", ma, "--b", mb, "--md", mmd],
                        cwd=ROOT, capture_output=True, text=True)
    mtext = open(mmd, encoding="utf-8").read() if os.path.exists(mmd) else ""
    check("身份字段不足时标注无法判断", rm.returncode == 0 and "无法判断" in mtext,
          mtext[:200])

# P1：不同目录同名 zip 不能互相覆盖
with tempfile.TemporaryDirectory() as d3:
    da, db = os.path.join(d3, "A"), os.path.join(d3, "B")
    os.makedirs(da); os.makedirs(db)
    same_a = os.path.join(da, "export.zip")
    same_b = os.path.join(db, "export.zip")
    make(A_SRC, "1.7.5", same_a)
    make(B_SRC, "1.18.0", same_b)
    js3 = os.path.join(d3, "r3.json")
    r3 = subprocess.run([sys.executable, "scripts/attribution_run.py",
                         "--a", same_a, "--b", same_b, "--json", js3],
                        cwd=ROOT, capture_output=True, text=True)
    check("同名 zip（不同目录）可运行", r3.returncode == 0, (r3.stdout + r3.stderr)[-300:])
    d3data = json.load(open(js3, encoding="utf-8")) if os.path.exists(js3) else {}
    a0 = d3data.get("rounds", [{}])[0].get("old", {}).get("A", {}) if d3data else {}
    b0 = d3data.get("rounds", [{}])[0].get("old", {}).get("B", {}) if d3data else {}
    check("同名 zip 解析出两个不同输入",
          bool(a0) and bool(b0) and a0.get("score") != b0.get("score"),
          f"{a0.get('score')} vs {b0.get('score')}")

# P2：A/B 数量不一致必须报错（重新生成输入，避免引用已关闭的临时目录）
with tempfile.TemporaryDirectory() as d4:
    a4 = os.path.join(d4, "A.zip")
    b4 = [os.path.join(d4, f"B{i}.zip") for i in (1, 2)]
    make(A_SRC, "1.7.5", a4)
    for p in b4:
        make(B_SRC, "1.18.0", p)
    r4 = subprocess.run([sys.executable, "scripts/attribution_run.py",
                         "--a", a4, "--b", *b4,
                         "--json", os.path.join(d4, "r4.json")],
                        cwd=ROOT, capture_output=True, text=True)
    check("A/B 数量不一致时报错",
          r4.returncode != 0 and "数量不一致" in (r4.stdout + r4.stderr),
          (r4.stdout + r4.stderr)[-200:])

after = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                       capture_output=True, text=True).stdout
check("归因运行不修改工作区", before == after)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 客户多轮归因运行器门禁通过")
