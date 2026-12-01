#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力分层趋势（#88）

从证据归档（docs/evidence/data/*-probe.txt）计算能力结论，按
(设备标识, 规则指纹) 分组展示能力状态随版本的变化；不跨规则版本比较。

用法:
    python3 scripts/capability_trend.py                 # 打印趋势
    python3 scripts/capability_trend.py --check         # 门禁：能力不得倒退
    python3 scripts/capability_trend.py --write-baseline
"""
import argparse
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score  # noqa: E402

BASELINE = os.path.join(ROOT, "docs", "capability-baseline.json")
DATA_GLOB = os.path.join(ROOT, "docs/evidence/data/*-probe.txt")


def load_kv(path):
    kv = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()
    return kv


def device_key(kv, file_name=""):
    """设备标识：反序列号/序列号 → 证据文件名中的设备标签 → 型号。

    归档证据里两台云机同为 SM-A5360，且序列号被脱敏，只靠 B_MODEL 会把两台设备合并
    成一条（Codex P1）。证据文件名形如 `v1110-3878-probe.txt`，其末段是设备标签。
    """
    model = kv.get("B_MODEL") or "unknown"
    serial = (kv.get("SERIAL") or kv.get("PROBE_SERIAL") or "").strip()
    tail = serial[-4:] if len(serial) >= 4 else ""
    if tail:
        return f"{model}/{tail}"
    m = re.match(r".*-(\d{4})(?:-[a-z]+)?-probe\.txt$", file_name or "")
    if m:
        return f"{model}/{m.group(1)}"
    return model


def evidence_meta():
    """从证据文档解析采集时的规则集与设备（避免用当前指纹冒充历史）。"""
    meta = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "docs/evidence/*.md"))):
        text = open(p, encoding="utf-8").read()
        m = re.search(r"入库副本：`docs/evidence/data/([^`]+)`", text)
        rs = re.search(r"\|\s*规则集\s*\|\s*([0-9.]+)\s*/\s*`([0-9a-f]{8,64})`", text)
        title = re.search(r"^# 复测记录[^\n]*", text, re.M)
        if not m:
            continue
        meta[m.group(1)] = {
            "fingerprint": rs.group(2) if rs else "unknown",
            "ruleset": rs.group(1) if rs else "?",
            "title": (title.group(0) if title else ""),
        }
    return meta


def sample_rows():
    meta = evidence_meta()
    rows = []
    for p in sorted(glob.glob(DATA_GLOB)):
        name = os.path.basename(p)
        kv = load_kv(p)
        if not kv:
            continue
        # 可选专项诊断默认不采集：没有专项键的样本（默认运行）不参与能力趋势
        OPT_KEYS = ("CAM_BURST", "CODEC_AVC_DEC", "CODEC_HEVC_DEC", "CODEC_AV1_DEC",
                    "CODEC_AVC_ENC", "CODEC_HEVC_ENC", "AUDIO_OUT_CAPS", "AUDIO_PLAY",
                    "GPU_EGL")
        if not any(k in kv for k in OPT_KEYS):
            continue
        caps = score.capabilities(kv)
        if not caps:
            continue
        info = meta.get(name, {})
        rows.append({
            "file": name,
            "device": device_key(kv, name),
            "version": kv.get("PROBE_VERSION") or "?",
            "fingerprint": info.get("fingerprint", "unknown"),
            "ruleset": info.get("ruleset", "?"),
            "caps": {(c["capability"], c["layer"]): c["status"] for c in caps},
        })
    return rows


def _ver_key(v):
    """'1.11.0' → (1,11,0)；无法解析时排最前。"""
    try:
        return tuple(int(x) for x in re.findall(r"\d+", v)[:3])
    except Exception:
        return (0,)


def summarize(rows):
    """最新探针版本每台设备的能力状态（按 PROBE_VERSION 排序，不能按文件名字典序）。"""
    latest = {}
    for r in sorted(rows, key=lambda x: (_ver_key(x["version"]), x["file"])):
        latest[r["device"]] = r
    return latest


def diff_versions(rows, old, new):
    """同一设备在两个探针版本之间的能力变化（新增/丢失/状态变化）。

    不同规则集指纹的样本不可直接比较（INFO 降级/判据变化会造成假变化），
    这类设备会跳过并给出警告。
    """
    by_ver, fps = {}, {}
    for r in rows:
        cur = by_ver.setdefault(r["device"], {}).get(r["version"])
        # 同版本多份（如 zero/granted 两轮）合并：优先保留非 NOT_RUN 的更"实证"状态
        if cur is None:
            by_ver[r["device"]][r["version"]] = dict(r["caps"])
        else:
            for k, v in r["caps"].items():
                if cur.get(k) in (None, score.CAP_UNKNOWN, score.CAP_NOT_RUN) and v not in (
                        score.CAP_UNKNOWN, score.CAP_NOT_RUN):
                    cur[k] = v
                cur.setdefault(k, v)
        fps.setdefault(r["device"], {}).setdefault(r["version"], set()).add(r["fingerprint"])

    changed = skipped = 0
    for dev in sorted(by_ver):
        a, b = by_ver[dev].get(old), by_ver[dev].get(new)
        if a is None or b is None:
            continue
        fa, fb = fps[dev].get(old, set()), fps[dev].get(new, set())
        if fa != fb or len(fa | fb) > 1:
            print(f"  [SKIP] {dev}：{old} 与 {new} 采集于不同规则集 "
                  f"({','.join(sorted(fa | fb))})，不比较")
            skipped += 1
            continue
        added = sorted(set(b) - set(a))
        removed = sorted(set(a) - set(b))
        status = sorted(k for k in set(a) & set(b) if a[k] != b[k])
        if not (added or removed or status):
            continue
        changed += 1
        print(f"\n## {dev}：{old} → {new}（规则集 {sorted(fa)[0][:12]}）")
        for k in added:
            print(f"  + {k[0]}/{k[1]}: {b[k]}")
        for k in removed:
            print(f"  - {k[0]}/{k[1]}: 旧 {a[k]}")
        for k in status:
            print(f"  ~ {k[0]}/{k[1]}: {a[k]} → {b[k]}")
    if not changed and not skipped:
        print(f"没有设备同时具备 {old} 与 {new} 的证据，或能力无变化")
    elif skipped:
        print(f"\n注意：{skipped} 台设备因规则集不同被跳过（跨版本比较必须同指纹）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write-baseline", action="store_true")
    ap.add_argument("--diff", nargs=2, metavar=("OLD", "NEW"),
                    help="比较两个探针版本的能力变化，如 --diff 1.9.0 1.11.0")
    a = ap.parse_args()

    rows = sample_rows()
    if not rows:
        print("[FAIL] 没有可用的能力证据")
        return 1

    if a.diff:
        return diff_versions(rows, a.diff[0], a.diff[1])

    # 只比较同规则版本的样本（其它版本单独统计，不混算）
    current_fp = score.ruleset_fingerprint()
    current = [r for r in rows if r["fingerprint"] == current_fp]
    historical = [r for r in rows if r["fingerprint"] != current_fp]
    if not current:
        print(f"[FAIL] 没有与当前规则指纹 {current_fp} 一致的证据")
        return 1
    missed = [r["file"] for r in current if not r["caps"]]
    if missed:
        print(f"[WARN] {len(missed)} 份样本缺少能力字段（旧 APK）：{missed[:3]}")
    current = [r for r in current if r["caps"]]

    latest = summarize(current)
    all_keys = sorted({k for r in latest.values() for k in r["caps"]})
    print(f"{'能力/层':<34s} " + " ".join(f"{d[:12]:>12s}" for d in latest))
    for k in all_keys:
        vals = [latest[d]["caps"].get(k, "-") for d in latest]
        print(f"{k[0] + '/' + k[1]:<34s} " + " ".join(f"{v:>12s}" for v in vals))

    print(f"\n同当前指纹（{current_fp}）样本 {len(current)} 份、设备 {len(latest)} 台；"
          f"其他指纹历史样本 {len(historical)} 份（不参与比较）")

    # 统计每台设备的 PASS 能力数
    positive = {d: sum(1 for v in r["caps"].values() if v == score.CAP_PASS)
                for d, r in latest.items()}
    print("PASS 结论数：" + "、".join(f"{d} {n}" for d, n in positive.items()))

    if a.write_baseline:
        json.dump({"version": 1, "fingerprint": current_fp,
                   "positive": positive},
                  open(BASELINE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"\n已写入基线 {BASELINE}")
        return 0

    if a.check:
        if not os.path.exists(BASELINE):
            print("[FAIL] 缺少能力基线（先运行 --write-baseline）")
            return 1
        base = json.load(open(BASELINE, encoding="utf-8"))
        if base.get("fingerprint") != score.ruleset_fingerprint():
            print(f"[FAIL] 基线指纹 {base.get('fingerprint')} 与当前 "
                  f"{score.ruleset_fingerprint()} 不一致，需重新建立基线")
            return 1
        bad = []
        for d, prev in base.get("positive", {}).items():
            if d not in positive:
                bad.append(f"{d}: 本轮无证据")
            elif positive[d] < prev:
                bad.append(f"{d}: PASS {prev} → {positive[d]}")
        if bad:
            print("[FAIL] 能力结论倒退：" + "；".join(bad))
            return 1
        print("[PASS] 能力结论未倒退")
    return 0


if __name__ == "__main__":
    sys.exit(main())
