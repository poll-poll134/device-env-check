#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""漏报面审计：找出「区分云机/真机但未被任何判据使用」的采集键（P1）

方法：
1. 取已知云机/容器样本与真机样本，逐 key 计算取值集合
2. 只保留在两类设备上**取值可区分**的 key（云机非空且真机不同/为空，或反之）
3. 排除已参与判定的 key（docs/collect-key-map.json role=judge）
4. 输出候选清单，并标注两类的样例取值（截断，避免泄露敏感信息）

用途：为「提高判别力/减少漏报」提供候选，不直接新增判据（新增判据需规则集版本升级与设备证据）。

用法:
    python3 scripts/signal_gap_audit.py [--json OUT] [--min-diff 1]
"""
import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import score as _score  # noqa: E402

CLOUD_GLOBS = [
    os.path.join(ROOT, "docs/evidence/data/v1160-*-probe.txt"),
    os.path.join(ROOT, "tests/fixtures/probe-cloud-*.txt"),
]
REAL_FILES = [
    os.path.join(ROOT, "docs/evidence/data/real-pja110-probe.txt"),
    os.path.join(ROOT, "docs/evidence/data/v160-pja110-probe.txt"),
    os.path.join(ROOT, "docs/evidence/data/real-pja110-v1180-probe.txt"),  # 2026-12-02 真机复测
    os.path.join(ROOT, "tests/fixtures/probe-real-pja110.txt"),
]
# 这些键天然会在同类设备间变化（时间/网络/PID），不据此判断
NOISE_PREFIX = ("T_", "N_", "PROBE_", "X_", "M_", "B_", "FP_", "SYS_WxH", "D_")
# 可选专项诊断（#88 裁定：默认不采集，不能作为围栏判据来源）
OPTIONAL_KEYS = ("CAM_BURST", "CODEC_AVC_DEC", "CODEC_HEVC_DEC", "CODEC_AV1_DEC",
                 "CODEC_AVC_ENC", "CODEC_HEVC_ENC", "AUDIO_OUT_CAPS", "AUDIO_PLAY", "GPU_EGL")


import re as _re

# 错误信息里的易变标识（PID/UID/UUID/数字）不能作为"设备差异"；归一到异常类型
_ERR_PID_UID = _re.compile(r"\(PID \d+, UID \d+\)")
_ERR_NUM = _re.compile(r"\b\d{4,}\b")


def normalize(value):
    """把取值归一为可用于比较的形态（Codex P2）。"""
    if value is None:
        return None
    v = value.strip()
    if v.startswith("ERR:"):
        # 只保留异常类型：ERR:SecurityException / ERR:FileNotFoundException ...
        m = _re.match(r"ERR:([A-Za-z]+)", v)
        head = m.group(1) if m else v[4:][:40]
        return f"ERR:{head}"
    if v.startswith(("00:", "02:")):
        return "BT_ADDR"          # 蓝牙地址形态，值本身不应参与比较
    return _ERR_NUM.sub("<N>", v)[:40]


def load(path):
    kv = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()
    return kv


def synthesized_keys():
    """证据归档时被 make_evidence 替换为合成值的键（不能用来推断设备特征）。

    Codex P2：`S_BT_ADDRESS` 在证据里是 `02:00:00:00:00:01`，那是脱敏产物，
    不是云机真实行为；用这类键做"可区分信号"会得出错误结论。
    """
    import ast as _ast
    path = os.path.join(ROOT, "scripts", "make_evidence.py")
    try:
        tree = _ast.parse(open(path, encoding="utf-8").read())
    except Exception:
        return set()
    for node in tree.body:
        if isinstance(node, _ast.Assign) and any(
                isinstance(t, _ast.Name) and t.id == "SYNTH" for t in node.targets):
            return {k.value for k in node.value.keys
                    if isinstance(k, _ast.Constant)}
    return set()


def judge_keys():
    try:
        import json as _json
        data = _json.load(open(os.path.join(ROOT, "docs", "collect-key-map.json"),
                               encoding="utf-8"))["keys"]
        return {k for k, m in data.items() if m.get("role") == "judge"}
    except Exception:
        return set()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()

    cloud = [load(p) for p in sorted(sum((glob.glob(g) for g in CLOUD_GLOBS), []))]
    real = [load(p) for p in REAL_FILES if os.path.exists(p)]
    if not cloud or not real:
        print(f"[FAIL] 样本不足 cloud={len(cloud)} real={len(real)}")
        return 1

    used = judge_keys() | synthesized_keys()
    keys = sorted({k for kv in cloud + real for k in kv})
    candidates = []
    for key in keys:
        if key in used or key in OPTIONAL_KEYS or key.startswith(NOISE_PREFIX):
            continue
        cv = {normalize(kv.get(key)) for kv in cloud if kv.get(key) is not None}
        rv = {normalize(kv.get(key)) for kv in real if kv.get(key) is not None}
        if not cv and not rv:
            continue
        # 判别条件：两类取值集合互不相交，且至少一类取值稳定（<=3 种）
        if cv & rv:
            continue
        if len(cv) > 3 or len(rv) > 3:
            continue
        candidates.append({
            "key": key,
            "cloud": sorted(cv)[:3],
            "real": sorted(rv)[:3],
        })

    print(f"样本：云机/容器 {len(cloud)} 份，真机 {len(real)} 份；"
          f"未被判据使用且取值可区分的 key：{len(candidates)}\n")
    print(f"{'采集键':<28s}{'云机取值':<34s}{'真机取值':<34s}")
    for c in candidates:
        cl = ", ".join(x[:14] for x in c["cloud"]) or "（缺失）"
        rl = ", ".join(x[:14] for x in c["real"]) or "（缺失）"
        print(f"{c['key']:<28s}{cl:<34s}{rl:<34s}")

    if a.json:
        json.dump(candidates, open(a.json, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(f"\n已写入 {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
