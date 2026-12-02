#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""风控围栏判别力审计（P1）

对「已知云机/容器」与「已知真机」两组样本，逐判据统计 HIT 率，
回答三个问题：
1. 哪些判据在真机上 HIT（潜在误报：真机不该被判成云机信号）
2. 哪些判据在云机上从不 HIT（对当前云机没有判别贡献）
3. 哪些判据在两类设备上都 HIT（无判别力，若计分则只增加误报风险）

注意：真机样本来自历史归档（最近一次抓取），当前规则版本下用离线重算，
其中 N02 语义变化不影响该样本（蓝牙名读取失败 → MISS）。结论需注明这一点。

用法:
    python3 scripts/fence_discrimination.py [--json OUT]
"""
import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score  # noqa: E402

CLOUD_GLOB = [
    os.path.join(ROOT, "docs/evidence/data/v1*-probe.txt"),
    os.path.join(ROOT, "tests/fixtures/probe-cloud-*.txt"),
]
REAL_FILES = [
    os.path.join(ROOT, "docs/evidence/data/real-pja110-probe.txt"),
    os.path.join(ROOT, "docs/evidence/data/v160-pja110-probe.txt"),
    os.path.join(ROOT, "docs/evidence/data/real-pja110-v1180-probe.txt"),  # 2026-12-02 真机复测
    os.path.join(ROOT, "tests/fixtures/probe-real-pja110.txt"),
]


def load(path):
    kv = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()
    return kv


def _version_of(name):
    import re as _re
    m = _re.search(r"v(\d+)(\d)(\d)-", name)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = _re.search(r"v1(\d+)", name)
    return (0,)


def verdicts(path):
    return {r[0]: r[3] for r in score.evaluate(load(path))}


def collect():
    cloud_paths = []
    for pat in CLOUD_GLOB:
        cloud_paths += glob.glob(pat)
    # 只保留云机/容器样本（B_MODEL 非真机机型）
    cloud = []
    for p in sorted(cloud_paths):
        kv = load(p)
        if kv.get("B_MODEL") in ("PJA110",):
            continue
        cloud.append((os.path.basename(p), verdicts(p)))
    real = []
    for p in REAL_FILES:
        if os.path.exists(p):
            real.append((os.path.basename(p), verdicts(p)))
    return cloud, real


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()

    cloud, real = collect()
    if not cloud or not real:
        print(f"[FAIL] 样本不足：cloud={len(cloud)} real={len(real)}")
        return 1

    # 只统计同一容器（SM-A5360 云机、当前规则版本 1.2.0）用于稳定性：
    # 排除旧规则版本样本（v1.0–v1.6 属指纹 39e…），否则会把规则升级误当抖动
    same = [(n, v) for n, v in cloud if _version_of(n) >= (1, 7, 0)]
    ids = [r[0] for r in score.evaluate({})]
    rows = []
    for cid in ids:
        ch = sum(1 for _n, v in cloud if v.get(cid) == "HIT")
        rh = sum(1 for _n, v in real if v.get(cid) == "HIT")
        scored = [v.get(cid) for _n, v in cloud if v.get(cid) in ("HIT", "MISS")]
        # 按设备分组再看抖动：不同云机实例的区域/网络配置本来就不同，不能混算
        by_dev = {}
        for n, v in same:
            dev = "3718" if "3718" in n else ("3878" if "3878" in n else "other")
            if v.get(cid) in ("HIT", "MISS"):
                by_dev.setdefault(dev, set()).add(v.get(cid))
        flips_same = any(len(s2) > 1 for s2 in by_dev.values())
        sc_same = [v.get(cid) for _n, v in same if v.get(cid) in ("HIT", "MISS")]
        rows.append({
            "id": cid,
            "name": next((r[2] for r in score.evaluate({}) if r[0] == cid), ""),
            "cloud_hit": ch, "cloud_n": len(cloud), "cloud_rate": round(ch / len(cloud), 3),
            "real_hit": rh, "real_n": len(real), "real_rate": round(rh / len(real), 3),
            "scored_in_cloud": bool(scored),
            "flips_same_container": flips_same,
            "same_n": len(sc_same),
        })

    print(f"样本：云机/容器 {len(cloud)} 份，真机 {len(real)} 份（真机为历史归档，离线重算）\n")
    print(f"{'ID':<6s}{'云机HIT':>10s}{'真机HIT':>10s}  分类")
    buckets = {"fp_real": [], "no_cloud": [], "both": [], "missing_real": []}
    for r in rows:
        if r["real_hit"] > 0 and r["cloud_hit"] > 0:
            cls = "两类都命中（无区分）"
            buckets["both"].append(r)
        elif r["real_hit"] > 0:
            cls = "★ 仅真机命中（潜在误报）"
            buckets["fp_real"].append(r)
        elif r["cloud_hit"] == 0 and r["real_hit"] == 0:
            cls = "均未命中（对两类都无贡献 / 或需特定场景）"
            buckets["missing_real"].append(r) if False else None
            cls = "两类都未命中"
            buckets["no_cloud"].append(r)
        else:
            cls = "仅云机命中（判别力）"
        print(f"{r['id']:<6s}{r['cloud_hit']:>4d}/{r['cloud_n']:<5d}{r['real_hit']:>4d}/{r['real_n']:<5d}  {cls}")

    # 语义分层：固定 INFO 不计分 vs 计分项
    info_only = [r for r in rows if not r["scored_in_cloud"]]
    scored_rows = [r for r in rows if r["scored_in_cloud"]]
    never_hit = [r for r in scored_rows if r["cloud_hit"] == 0]
    flips = [r for r in rows if r["flips_same_container"]]

    print("\n== 语义分层 ==")
    print(f"  从不参与评分（INFO 固定或本轮不可判定）：{len(info_only)} 项")
    print(f"  参与评分：{len(scored_rows)} 项；其中云机从未命中：{len(never_hit)} 项"
          + ("：" + "、".join(r["id"] for r in never_hit) if never_hit else ""))
    print(f"  同一容器内 verdict 抖动：{len(flips)} 项"
          + ("：" + "、".join(f"{r['id']}({r['same_n']}份)" for r in flips) if flips else ""))

    print(f"\n汇总：")
    print(f"  仅云机命中（有判别力）：{len(rows) - len(buckets['both']) - len(buckets['fp_real']) - len(buckets['no_cloud'])} 项")
    print(f"  两类都命中（无区分）：{len(buckets['both'])} 项")
    print(f"  仅真机命中（误报风险）：{len(buckets['fp_real'])} 项"
          + ("：" + "、".join(r["id"] for r in buckets["fp_real"]) if buckets["fp_real"] else ""))
    print(f"  两类都未命中（当前样本无贡献）：{len(buckets['no_cloud'])} 项")

    if a.json:
        json.dump({"rows": rows, "samples": {"cloud": len(cloud), "real": len(real)}},
                  open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"\n已写入 {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
