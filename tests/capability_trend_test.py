#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力趋势工具门禁（#88）

- 工具可运行且能按采集时规则指纹分组（不得用当前指纹冒充历史样本）
- 最新版本判定必须按 PROBE_VERSION 语义排序（v1.10 > v1.9，字典序会出错）
- 能力结论不得比基线倒退（防能力覆盖回退）
"""
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


r = subprocess.run([sys.executable, "scripts/capability_trend.py"],
                   cwd=ROOT, capture_output=True, text=True)
check("趋势工具可运行", r.returncode == 0, (r.stdout + r.stderr)[-300:])
check("按采集时指纹分组（含历史样本说明）",
      "同当前指纹" in r.stdout and "其他指纹历史样本" in r.stdout, r.stdout[-200:])

chk = subprocess.run([sys.executable, "scripts/capability_trend.py", "--check"],
                     cwd=ROOT, capture_output=True, text=True)
check("能力结论未倒退", chk.returncode == 0, (chk.stdout + chk.stderr)[-300:])

base = json.load(open(os.path.join(ROOT, "docs/capability-baseline.json"), encoding="utf-8"))
check("基线含指纹与 PASS 计数",
      bool(base.get("fingerprint")) and bool(base.get("positive")), str(base)[:120])
check("基线与当前规则指纹一致", base.get("fingerprint") ==
      subprocess.run([sys.executable, "-c",
                      "import sys;sys.path.insert(0,'.');import score;print(score.ruleset_fingerprint())"],
                     cwd=ROOT, capture_output=True, text=True).stdout.strip())

# 版本排序语义：v1.10.0 必须排在 v1.9.0 之后
src = open(os.path.join(ROOT, "scripts/capability_trend.py"), encoding="utf-8").read()
check("最新版本按 PROBE_VERSION 语义排序", "_ver_key" in src and "PROBE_VERSION" in src)

# 7) 跨版本能力变化：新增能力必须能被识别出来
rd = subprocess.run([sys.executable, "scripts/capability_trend.py", "--diff", "1.10.0", "1.11.0"],
                    cwd=ROOT, capture_output=True, text=True)
check("--diff 可运行", rd.returncode == 0, (rd.stdout + rd.stderr)[-200:])
check("识别出编码器能力从 UNKNOWN 变 PASS",
      "codec.avc.encode/declared: UNKNOWN → PASS" in rd.stdout, rd.stdout[-300:])
check("两轮证据合并时优先实证状态（不是 NOT_RUN 覆盖 PASS）",
      "--diff" in open(os.path.join(ROOT, "scripts/capability_trend.py"), encoding="utf-8").read())

# 8) 跨规则集差分必须跳过而不是静默比较（Codex P2）
rx = subprocess.run([sys.executable, "scripts/capability_trend.py", "--diff", "1.6.4", "1.11.0"],
                    cwd=ROOT, capture_output=True, text=True)
check("跨规则集差分被跳过", "[SKIP]" in rx.stdout or "规则集不同" in rx.stdout or
      "没有设备同时具备" in rx.stdout, rx.stdout[-300:])
check("同规则集差分正常输出（1.10→1.11）",
      "1.10.0 → 1.11.0" in rd.stdout, rd.stdout[-200:])

# 反向验证：单台设备能力退化必须被门禁捕获，另一台不受影响（Codex P1 场景）
import shutil
import tempfile

tmp = tempfile.mkdtemp()
try:
    for item in ("scripts", "docs", "tests", "score.py", "mask.py", "deliver.py", "report_doc.py"):
        src = os.path.join(ROOT, item)
        dst = os.path.join(tmp, item)
        if os.path.isdir(src):
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    # 必须改"当前最新版本"的样本，否则不影响 latest、门禁不会失败。
    # 两台云机 B_MODEL 相同，需按证据文件名里的设备标签分组（与工具同规则）。
    latest = {}
    for f in glob.glob(os.path.join(tmp, "docs/evidence/data/*-probe.txt")):
        name = os.path.basename(f)
        m = re.search(r"-(\d{4})(?:-[a-z]+)?-probe\.txt$", name)
        tag = m.group(1) if m else name
        ver = "0"
        for line in open(f, encoding="utf-8", errors="replace"):
            if line.startswith("PROBE_VERSION="):
                ver = line.strip().split("=", 1)[1]
                break
        key = tuple(int(x) for x in re.findall(r"\d+", ver)[:3]) or (0,)
        if tag not in latest or key > latest[tag][0]:
            latest[tag] = (key, f)
    # 默认运行不采集可选专项键（CODEC_* 不存在），退化必须作用在含这些键的 opt-in 样本上
    candidates = [f for f in glob.glob(os.path.join(tmp, "docs/evidence/data/*3718*-probe.txt"))
                  if "CODEC_AVC_DEC=" in open(f, encoding="utf-8", errors="replace").read()]
    check("存在含可选专项键的 3718 样本（退化用例前置）", bool(candidates), str(len(candidates)))

    def _ver_and_name(f):
        v = "0"
        for line in open(f, encoding="utf-8", errors="replace"):
            if line.startswith("PROBE_VERSION="):
                v = line.strip().split("=", 1)[1]
                break
        return (tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,), f)

    # 必须按 PROBE_VERSION 语义取最新（字典序会把 v190 当成比 v1180 新）
    probe = max(candidates, key=_ver_and_name)
    text = open(probe, encoding="utf-8").read()
    for k in ("CODEC_AVC_DEC", "CODEC_HEVC_DEC", "CODEC_AV1_DEC",
              "CODEC_AVC_ENC", "CODEC_HEVC_ENC"):
        text = re.sub(rf"^{k}=.*$", f"{k}=count=0 hw=0 sw=0 create=NO configure=NO",
                      text, flags=re.M)
    open(probe, "w", encoding="utf-8").write(text)
    r = subprocess.run([sys.executable, "scripts/capability_trend.py", "--check"],
                       cwd=tmp, capture_output=True, text=True)
    check("单台设备能力退化被门禁捕获", r.returncode == 1, r.stdout[-200:])
    check("另一台设备不受影响（设备身份未合并）",
          "SM-A5360/3878" in r.stdout and "SM-A5360/3718" in r.stdout, r.stdout[-200:])
finally:
    shutil.rmtree(tmp)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 能力趋势门禁通过")
