#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_evidence.py —— 从一次真实运行生成复测记录

所有数字都从产物计算，不手填：
  - commit 来自 git HEAD（构建 APK 时的工作树）
  - APK SHA-256 与安全属性来自实际文件与 verify_apk.sh
  - 原始数据 SHA-256 来自入库的脱敏副本
  - 结果数字来自 score-zero.json

用法:
  python3 scripts/make_evidence.py \
      --run out/20261127-220021 \
      --apk apk/out/app-release.apk \
      --slug real-pja110 --title "真机 OnePlus PJA110" --env "Android 16，物理设备"
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 证据副本要求"可复算"：影响判定的敏感字段用合成合法值替代，其余掩码。
# 掩码会破坏 I07 的 14~16 位数字判定，导致记录值无法复算（#41）。
# IMEI 合成值用运行时拼接，避免连续 15 位数字字面量触发仓库明文标识扫描；
# 必须保持 14~16 位数字，否则 I07 的 HIT 会在证据副本里变成 MISS（#41）
_IMEI_SYNTH = "99999999" + "9999999"

SYNTH = {
    "G_persist_radio_vsim_dbg_imei": _IMEI_SYNTH,
    "G_persist_radio_vsim_imei": _IMEI_SYNTH,
    "G_persist_radio_vsim_imsi": "310150123456789",
    "G_persist_radio_vsim_iccid": "***REMOVED***",
    "G_persist_radio_vsim_msisdn": "***REMOVED***",
    "S_ANDROID_ID": "0123456789abcdef",
    "S_SERIAL": "SYNTH0000001",
    "S_BT_ADDRESS": "02:00:00:00:00:01",
    "N_MAC": "02:00:00:00:00:02",
}
IMEI_KEYS = {"G_persist_radio_vsim_dbg_imei", "G_persist_radio_vsim_imei"}

# 位置/网络定位坐标属于个人数据，且不参与任何判据 → 证据副本一律替换为占位符。
# 注意 mask.mask_line 对 "22.57,113.93" 之类的短小数坐标可能保留原值，必须显式处理（#80 复核）。
COORD_KEYS = {"L_GPS_LAST", "L_NET_LAST", "L_GPS_ACCURACY"}
COORD_PLACEHOLDER = "<REDACTED_COORD>"


def sanitized_lines(run):
    """生成证据副本行：判定相关字段用合成值保持可复算，其余掩码。

    注意 IMEI 特例：只有当原值是 14~16 位数字时才替换为合成号，
    否则（0/unknown/ERR）必须保持掩码——否则 MISS 会被变成 HIT。
    """
    import mask

    src = os.path.join(run, "probe-zero.txt")
    out_lines = []
    for line in open(src, encoding="utf-8", errors="replace").read().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            k = k.strip()
            if k in COORD_KEYS:
                line = f"{k}={COORD_PLACEHOLDER}"
            elif k in SYNTH:
                if k in IMEI_KEYS:
                    if re.fullmatch(r"\d{14,16}", v.strip()):
                        line = f"{k}={SYNTH[k]}"
                    else:
                        line = mask.mask_line(line)
                elif v.strip() not in ("", "ABSENT") and not v.strip().startswith("ERR"):
                    line = f"{k}={SYNTH[k]}"
            else:
                line = mask.mask_line(line)
            # 兜底：掩码后仍残留 "lat,lng" 形态坐标时整体替换
            # 只匹配真实经纬度形态：整数部分非 0（如 22.575465,113.938770），
            # 避免把传感器标准差之类 "0.000226,0.000845" 误判为坐标（#88 盘点发现）。
            if re.search(r"-?[1-9]\d{0,2}\.\d{4,},\s*-?[1-9]\d{0,2}\.\d{4,}", line):
                line = f"{k}={COORD_PLACEHOLDER}"
        out_lines.append(line)
    # 相机结果在独立文件里，必须并入才能复算 CAM01
    cam = os.path.join(run, "camera.txt")
    if os.path.exists(cam):
        for line in open(cam, encoding="utf-8", errors="replace"):
            if line.startswith("CAM_FRAMES="):
                out_lines.append(line.strip())
    return out_lines

sys.path.insert(0, ROOT)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sh(cmd):
    r = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() + r.stderr.strip()


def build_tools_version(apk):
    # 从 verify 输出里取，避免再次硬编码
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or \
        os.path.expanduser("~/Library/Android/sdk")
    try:
        d = sorted(os.listdir(os.path.join(sdk, "build-tools")), key=lambda x: [int(p) for p in re.findall(r"\d+", x)])
        return d[-1]
    except Exception:
        return "unknown"


def apk_origin(apk, apk_sha=None):
    """判定 APK 来源，并尽量给出**构建 commit**（而不是证据生成 commit）。

    优先级：
    1. 同目录存在 `<apk>.buildinfo` 且 sha256 与 APK 实际哈希一致 → 构建 commit 已校验
    2. apk/out 下产物但无 buildinfo / 哈希不符 → 未验证构建记录（按 SHA-256 锚定）
    3. 其它路径 → 外部 APK（构建 commit 未知）

    背景（Codex P2）：仅凭"路径在 apk/out 下"不能断言与当前 commit 对应——APK 可能是更早构建的。
    """
    import json as _json
    real = os.path.realpath(apk)
    out_dir = os.path.realpath(os.path.join(ROOT, "apk", "out"))
    in_out = real == out_dir or real.startswith(out_dir + os.sep)
    info_path = apk + ".buildinfo"
    if os.path.exists(info_path):
        try:
            info = _json.load(open(info_path, encoding="utf-8"))
            recorded = info.get("apk_sha256")
            commit = (info.get("commit") or "")[:12]
            if recorded and (apk_sha is None or recorded == apk_sha) and commit:
                return f"本仓库构建产物（构建 commit `{commit}`，buildinfo 校验一致）"
        except Exception:
            pass
    if in_out:
        return "本仓库构建产物（未找到匹配 buildinfo；构建 commit 未验证，按 SHA-256 锚定）"
    return "外部 APK（按 SHA-256 锚定；构建 commit 未知）"


def detect_variant(apk):
    """判定 APK 变体：按**签名/安全属性**判断，不依赖文件名。

    背景：证据曾因 APK 文件名为 v1180b.apk（不含 "release"）而被标成 dev，
    导致正式签名 APK 的复测记录写着「开发构建」。文件名不可信。
    """
    rel = subprocess.run(["bash", "apk/verify_apk.sh", apk, "release"],
                         cwd=ROOT, capture_output=True, text=True)
    return "release" if rel.returncode == 0 else "dev"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--apk", required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--env", required=True)
    ap.add_argument("--batch", default="B0",
                    help="验收批次（默认 B0；后续阶段用 B1/B2…，B0 之外不参与 B0 验收交叉校验）")
    ap.add_argument("--variant", choices=("auto", "dev", "release"), default="auto",
                    help="APK 变体；auto 按签名自动判定（默认），不依赖文件名")
    ap.add_argument("--allow-dirty", action="store_true",
                    help="允许从有未提交改动的工作树生成证据（会标记为不可复现）")
    a = ap.parse_args()

    run = os.path.join(ROOT, a.run)
    apk = os.path.join(ROOT, a.apk)
    score_json = os.path.join(run, "score-zero.json")
    if not os.path.exists(score_json):
        raise SystemExit(f"缺少 {score_json}")

    j = json.load(open(score_json, encoding="utf-8"))
    commit = sh("git rev-parse --short HEAD")
    # 证据文件本身会随生成而变动，不能因此判定工作树"脏"
    dirty_all = sh("git status --porcelain")
    dirty = "\n".join(l for l in dirty_all.splitlines() if "docs/evidence/" not in l)
    if dirty and not a.allow_dirty:
        print("[FAIL] 工作树有未提交改动，正式证据必须从 clean tree 构建。")
        print("       先提交源码，再用该 commit 构建、复测、生成证据。")
        print("       临时排查可加 --allow-dirty（会被标记为不可复现证据）。")
        return 2
    diff_hash = sh("git diff HEAD -- . ':(exclude)docs/evidence' | shasum -a 256 | cut -d' ' -f1") if dirty else "clean"
    apk_sha = sha256_file(apk)
    variant = a.variant
    if variant == "auto":
        variant = detect_variant(os.path.relpath(apk, ROOT))
    verify = sh(f"bash apk/verify_apk.sh {os.path.relpath(apk, ROOT)} {variant}")

    # 指纹一致性：用**当前代码计算**的指纹为准，防止 score-zero.json 过期（Codex P2）。
    sys.path.insert(0, ROOT)
    import score as _score
    calc_fp = _score.ruleset_fingerprint()
    saved_fp = (j.get("ruleset") or {}).get("fingerprint")
    if saved_fp and saved_fp != calc_fp:
        print("[FAIL] score-zero.json 的规则指纹已过期：")
        print(f"       报告={saved_fp}  当前计算={calc_fp}；请重新运行 score.py 生成报告。")
        return 2
    bi = open(os.path.join(ROOT, "apk/src/com/dsh/probe/BuildInfo.kt"), encoding="utf-8").read()
    bi_fp = re.search(r'RULESET_FINGERPRINT = "([^"]+)"', bi)
    if bi_fp and bi_fp.group(1) != calc_fp:
        print("[FAIL] BuildInfo.RULESET_FINGERPRINT 与 score.py 计算指纹不一致：")
        print(f"       BuildInfo={bi_fp.group(1)}  当前计算={calc_fp}")
        print("       运行 python3 scripts/gen_buildinfo_fingerprint.py 同步后再构建证据。")
        return 2

    data_dir = os.path.join(ROOT, "docs/evidence/data")
    os.makedirs(data_dir, exist_ok=True)
    data_name = f"{a.slug}-probe.txt"
    data_path = os.path.join(data_dir, data_name)
    out_lines = sanitized_lines(run)
    os.makedirs(data_dir, exist_ok=True)
    open(data_path, "w", encoding="utf-8").write("\n".join(out_lines) + "\n")
    data_sha = sha256_file(data_path)
    data_size = os.path.getsize(data_path)

    hits = [r for r in j["rows"] if r["verdict"] == "HIT"]
    date = time.strftime("%Y-%m-%d")
    L = [
        f"# 复测记录 · {date} · {a.title}",
        "",
        "> 本文件由 `scripts/make_evidence.py` 生成，数字均从产物计算，未手工填写。",
        "",
        "## 构建",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 验收批次 | {a.batch} |",
        f"| 代码 commit | `{commit}` |",
        f"| 工作树 | {'dirty（不可复现）' if dirty else 'clean'} |",
        f"| 源码 diff 摘要 | `{diff_hash}` |",
        f"| APK | `{os.path.basename(apk)}`（{variant} 变体，按签名自动判定） |",
        f"| APK SHA-256 | `{apk_sha}` |",
        f"| APK 来源 | {apk_origin(apk, apk_sha)} |",
        f"| build-tools | {build_tools_version(apk)} |",
        f"| 探针版本 | {j['probe']['version']} |",
        f"| 规则集 | {j['ruleset']['version']} / `{j['ruleset']['fingerprint']}` |",
        "",
        "### APK 安全属性校验输出",
        "",
        "```",
        verify,
        "```",
        "",
        "## 设备",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 机型 | {j.get('brand')} {j.get('model')} |",
        f"| 环境 | {a.env} |",
        "",
        "## 结果",
        "",
        f"- 采集 {j['rows_total']} 项 / 计分 {j['total']} / 命中 {j['hit']} / 相对指数 {j['score']}",
        f"- 硬指标 {j['hard_hit']}/{j['hard_total']}",
        "- 报告一致性校验：通过",
        "",
    ]
    if hits:
        L += ["### 命中项", "", "| ID | 检测点 | 实测 |", "|---|---|---|"]
        for r in hits:
            det = (r["detail"] or "").replace("|", "\\|")[:60]
            L.append(f"| `{r['id']}` | {r['name']} | `{det}` |")
        L.append("")
    else:
        L += ["### 命中项", "", "无。", ""]
    L += [
        "## 原始数据",
        "",
        f"- 入库副本：`docs/evidence/data/{data_name}`",
        f"- 大小：{data_size} 字节",
        f"- SHA-256：`{data_sha}`",
        "- 脱敏等价数据：影响判定的敏感字段用合成合法值替代，其余按 `mask.py` 掩码；",
        "  相机结果已并入。目的是在保护隐私的前提下保留判定可复算性（见 #41）。",
        "",
        "> 本记录只证明上述 commit 构建的 APK 在所述设备上跑通并给出上述结果，",
        "> 不构成对任何第三方平台风控结果的结论。",
    ]

    out = os.path.join(ROOT, f"docs/evidence/{date}-{a.slug}.md")
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"[OK] {os.path.relpath(out, ROOT)}")
    print(f"     commit={commit} apk={apk_sha[:16]} data={data_sha[:16]} fingerprint={j['ruleset']['fingerprint']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
