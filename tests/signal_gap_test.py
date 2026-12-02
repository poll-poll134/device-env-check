#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""漏报面审计工具门禁（P1）

校验：
1. 工具可运行并产出候选清单
2. 候选里不得包含已参与判定的 key（role=judge）
3. 候选里不得包含可选专项诊断 key（#88 裁定默认不采集）
4. 已被 I06 覆盖的 RIL 键必须被排除；蓝牙地址占位必须被发现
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

    # RIL 实现名已被 I06 覆盖：不得出现在候选里，且采集键表应正确分类
    check("已被 I06 覆盖的 RIL 键不出现在候选中", "G_gsm_version_ril-impl" not in keys, "")
    judge_meta = used.get("G_gsm_version_ril-impl") or {}
    check("RIL 键在采集键表中分类为 judge",
          judge_meta.get("role") == "judge" and "I06" in (judge_meta.get("used_by") or []),
          str(judge_meta))
    # Codex P2：证据归档会把 S_BT_ADDRESS 替换为合成占位，不能作为候选
    check("证据合成键不出现在候选中", "S_BT_ADDRESS" not in keys and "N_MAC" not in keys, "")
    check("蓝牙地址可读性候选仍可发现（BT_ADDRESS_API）", "BT_ADDRESS_API" in keys, "")
    # 错误信息归一化：两侧同为权限拒绝的键不得因 UID 不同被列为候选
    check("同为权限拒绝的 PH 键不因 UID 差异成为候选",
          "PH_SUBSCRIBER_ID" not in keys and "PH_LINE_NUMBER" not in keys, "")

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 漏报面审计工具门禁通过")
