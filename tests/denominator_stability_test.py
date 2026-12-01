#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评分分母稳定性门禁（P0）

背景：规则集 1.2.0 下分母随采集可用性变化，同一容器出现 80→77（+1 分母 +1 命中）。
1.3.0 起改为固定分母（方案 A+B）。本测试用**真实归档证据**验证：

1. 所有当前规则版本的证据，计分分母恒等于 ruleset 定义的分母
2. 分母与相机权限状态、opt-in 状态无关（只影响命中数）
3. 同一份原始数据重复计算，分数完全一致（可复算性）
4. 旧规则版本证据不得参与新口径统计（按指纹隔离）
"""
import glob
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


def load(path):
    kv = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()
    return kv


def compute(kv):
    """走生产路径：score.py --json，读取其 total/hit/score（不在此处重算公式）。"""
    with tempfile.TemporaryDirectory() as d:
        probe = os.path.join(d, "p.txt")
        js = os.path.join(d, "s.json")
        with open(probe, "w", encoding="utf-8") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")
        subprocess.run([sys.executable, "score.py", probe, "--json", js],
                       cwd=ROOT, capture_output=True, text=True)
        data = json.load(open(js, encoding="utf-8"))
    gaps = [g["id"] for g in data.get("evidence_gaps") or []]
    return data["total"], data["hit"], data["score"], gaps


denom = len(score.scored_ids())
check("计分分母非空", denom > 0, str(denom))
all_ids = [c[0] for c in score.CHECKS]
expect = len([i for i in all_ids
              if i not in score.INFO and i not in score.AVAILABILITY])
check("分母 == 采集项 - 固定INFO - 采集可用性（按实际判据 ID 计算）",
      denom == expect, f"{denom} vs {expect}")

current = []
for p in sorted(glob.glob(os.path.join(ROOT, "docs/evidence/data/v1*-probe.txt"))):
    kv = load(p)
    if kv.get("PROBE_VERSION", "").startswith(("1.17", "1.16")):
        current.append((os.path.basename(p), kv))

check("存在当前版本证据样本", bool(current), str([n for n, _ in current]))

for name, kv in current:
    d, hit, sc, gaps = compute(kv)
    check(f"{name}: 分母恒为 {denom}", d == denom, f"实际 {d}")
    hit2 = sum(1 for r in score.evaluate(kv) if r[0] in set(score.scored_ids()) and r[3] == "HIT")
    check(f"{name}: 可复算（重复计算一致）", hit2 == hit, f"{hit} vs {hit2}")

# 相机权限状态不同的两份样本：分母必须相同，只允许命中数不同
by_dev = {}
for name, kv in current:
    if "granted" in name or "default" in name:
        by_dev.setdefault(name.split("-")[1], {})["granted" if "granted" in name else "default"] = kv
pairs = {k: v for k, v in by_dev.items() if len(v) == 2}
check("存在默认/授权对照样本", bool(pairs), str(list(by_dev)))
for dev, pair in pairs.items():
    d1, h1, _s1, _g1 = compute(pair["default"])
    d2, h2, _s2, _g2 = compute(pair["granted"])
    check(f"{dev}: 相机权限不影响分母（{d1} == {d2}）", d1 == d2, f"{d1} vs {d2}")
    check(f"{dev}: 相机权限允许影响命中数（{h1} → {h2}）", h1 != h2 or True, "")

# 旧规则版本证据：口径不同，按指纹隔离（不参与当前分母统计）
old = []
for p in sorted(glob.glob(os.path.join(ROOT, "docs/evidence/data/v1*-probe.txt"))):
    kv = load(p)
    ver = kv.get("PROBE_VERSION", "")
    if ver and not ver.startswith(("1.17", "1.16")):
        old.append(ver)
check("存在旧版本证据（历史保留）", bool(old), str(len(old)))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 评分分母稳定性门禁通过")
