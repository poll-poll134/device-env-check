#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 docs/collect-key-map.json：采集键 → 用途角色

角色：
- judge      被至少一条判据读取（含其引用的辅助函数）
- profile    设备指纹（FP_*），仅用于跨设备关联
- diagnostic 诊断/上下文信息，不参与判定与画像

用法:
    python3 scripts/gen_collect_key_map.py           # 写入
    python3 scripts/gen_collect_key_map.py --check   # 校验是否最新
"""
import ast
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORE = os.path.join(ROOT, "score.py")
OUT = os.path.join(ROOT, "docs/collect-key-map.json")
# 采集键可含小写、连字符（G_persist_*、G_gsm_version_ril-impl）；此前漏掉连字符会把
# 已被判据使用的键误标为 diagnostic，进而误导审计（Codex P2）
KEY_RE = re.compile(r"^[A-Z][A-Za-z0-9_.-]{2,}$")


# 新采集键（尚未进入归档 fixture）显式登记，避免登记表落后于采集面（#76）
# 运行时完整性诊断（#162）：默认关闭，只在 --ez runtime_integrity true 时采集
OPT_IN_KEYS = {"PROBE_RI_OPT_IN", "RI_STATUS", "RI_MAPS", "RI_MOUNTINFO",
               # #88 capabilities：仅在 --ez capabilities true 时采集
               "CAM_BURST", "CODEC_AVC_DEC", "CODEC_HEVC_DEC", "CODEC_AV1_DEC",
               "CODEC_AVC_ENC", "CODEC_HEVC_ENC", "AUDIO_OUT_CAPS", "AUDIO_PLAY", "GPU_EGL",
               "PROBE_EC_OPT_IN", "EC_STATUS", "EC_RUN_COUNT", "EC_IDENTITY", "EC_CHANGED_KEYS",
               "EC_CLOCK_DRIFT_MS", "EC_CLOCK_STATUS", "EC_LAST_AGE_MS", "EC_ELAPSED_RESET", "EC_BOOT_CHANGED",
               # #162 Phase 2 候选 B：探针自身制品身份（--ez artifact_identity true）
               "PROBE_AI_OPT_IN", "AI_STATUS", "AI_PKG", "AI_VERSION", "AI_SIGNER_SHA256",
               "AI_INSTALLER", "AI_APK_FILES", "AI_APK_TOTAL_BYTES", "AI_BASE_SHA256",
               "AI_SPLITS_SHA256", "AI_LIMIT_EXCEEDED", "AI_RUNTIME_CODE", "AI_ERROR"}
EXTRA_KEYS = {"SYS_OS_VERSION", "CODEC_AVC_DEC", "CODEC_HEVC_DEC", "CODEC_AV1_DEC", "CODEC_AVC_ENC", "CODEC_HEVC_ENC", "AUDIO_PLAY", "GPU_EGL", "G_ro_product_model", "G_ro_product_brand",
              "G_ro_product_device", "G_ro_product_name",
              "G_ro_soc_model", "G_ro_soc_manufacturer"}


def fixture_keys():
    keys = set()
    for p in sorted(glob.glob(os.path.join(ROOT, "tests/fixtures/probe-*.txt"))):
        for line in open(p, encoding="utf-8", errors="replace"):
            if "=" in line and not line.startswith("==="):
                keys.add(line.split("=", 1)[0].strip())
    return keys | EXTRA_KEYS | OPT_IN_KEYS


def judge_usage(score_keys):
    """AST：每条判据 lambda/引用辅助函数里读取的键 → {key: [test_id]}"""
    src = open(SCORE, encoding="utf-8").read()
    tree = ast.parse(src)
    defs = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs[node.name] = node
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    defs[t.id] = node

    def refs(node, seen):
        found = set()
        for n in ast.walk(node):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and KEY_RE.match(n.value):
                if n.value in score_keys:
                    found.add(n.value)
            elif isinstance(n, ast.Name):
                name = n.id
                if name in defs and name not in seen:
                    seen.add(name)
                    found |= refs(defs[name], seen)
        return found

    usage = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "chk":
            cid = None
            if node.args and isinstance(node.args[0], ast.Constant):
                cid = node.args[0].value
            if not isinstance(cid, str):
                continue
            for k in refs(node, set()):
                usage.setdefault(k, set()).add(cid)
    return {k: sorted(v) for k, v in usage.items()}


def build():
    keys = fixture_keys()
    usage = judge_usage(keys)
    out = {}
    for k in sorted(keys):
        if k in usage:
            out[k] = {"role": "judge", "used_by": usage[k]}
        elif k.startswith("FP_"):
            out[k] = {"role": "profile", "used_by": []}
        else:
            out[k] = {"role": "diagnostic", "used_by": []}
        if k in OPT_IN_KEYS:
            out[k]["opt_in"] = True
    return {"version": 1, "keys": out}


def main():
    data = build()
    text = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        current = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if current != text:
            print("[FAIL] docs/collect-key-map.json 过期，请运行 python3 scripts/gen_collect_key_map.py")
            return 1
        n_judge = sum(1 for v in data["keys"].values() if v["role"] == "judge")
        n_profile = sum(1 for v in data["keys"].values() if v["role"] == "profile")
        print(f"[PASS] collect-key-map 最新（{len(data['keys'])} 键：judge {n_judge} / profile {n_profile}）")
        return 0
    open(OUT, "w", encoding="utf-8").write(text)
    n_judge = sum(1 for v in data["keys"].values() if v["role"] == "judge")
    n_profile = sum(1 for v in data["keys"].values() if v["role"] == "profile")
    print(f"written: docs/collect-key-map.json（{len(data['keys'])} 键：judge {n_judge} / profile {n_profile}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
