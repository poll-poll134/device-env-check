#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""漏报面审计工具门禁（P1）

校验：
1. 工具可运行并产出候选清单
2. 候选里不得包含已参与判定的 key（role=judge）
3. 候选里不得包含可选专项诊断 key（#88 裁定默认不采集）
4. 高价值候选（RIL 实现名 / 蓝牙地址占位）必须被发现
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


with tempfile.TemporaryDirectory() as d:
    out = os.path.join(d, "gaps.json")
    r = subprocess.run([sys.executable, "scripts/signal_gap_audit.py", "--json", out],
                       cwd=ROOT, capture_output=True, text=True)
    check("工具可运行", r.returncode == 0, (r.stdout + r.stderr)[-300:])
    gaps = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else []
    check("产出候选", len(gaps) > 0, str(len(gaps)))

    keys = {g["key"] for g in gaps}
    used = json.load(open(os.path.join(ROOT, "docs/collect-key-map.json"),
                          encoding="utf-8"))["keys"]
    judge = {k for k, m in used.items() if m.get("role") == "judge"}
    overlap = sorted(keys & judge)
    check("候选不包含已参与判定的 key", not overlap, str(overlap))

    optional = {"CAM_BURST", "CODEC_AVC_DEC", "CODEC_HEVC_DEC", "CODEC_AV1_DEC",
                "CODEC_AVC_ENC", "CODEC_HEVC_ENC", "AUDIO_OUT_CAPS", "AUDIO_PLAY", "GPU_EGL"}
    bad = sorted(keys & optional)
    check("候选不包含可选专项诊断 key", not bad, str(bad))

    check("发现 RIL 实现名候选", "G_gsm_version_ril-impl" in keys, "")
    check("发现蓝牙地址占位候选", "S_BT_ADDRESS" in keys, "")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 漏报面审计工具门禁通过")
