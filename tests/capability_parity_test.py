#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力分层双实现一致性（#88）

App 侧（Kotlin CapabilityResult）与 Python `score.capabilities()` 必须同语义：
同一采集输入 → 同一 (能力, 层) 集合与同一 status/reason。
"""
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


# 1) Python 侧在真实样本上应产出能力结论
kv = {}
for line in open(os.path.join(ROOT, "docs/evidence/data/v190-3878-probe.txt"),
                 encoding="utf-8", errors="replace"):
    if "=" in line:
        k, _, v = line.rstrip("\n").partition("=")
        kv[k.strip()] = v.strip()
caps = score.capabilities(kv)
check("Python 产出能力结论", len(caps) > 0, str(len(caps)))
keys = {(c["capability"], c["layer"]) for c in caps}
check("覆盖 sensor/camera/codec/audio",
      {c.split(".")[0] for c in {k[0] for k in keys}} >= {"sensor", "camera", "codec", "audio"},
      str(sorted({k[0] for k in keys})))
check("状态值都在约定集合内",
      all(c["status"] in {score.CAP_PASS, score.CAP_FAIL, score.CAP_UNKNOWN,
                          score.CAP_NOT_RUN, score.CAP_NOT_APPLICABLE} for c in caps))

# 2) 关键语义：零权限相机必须 NOT_RUN 而不是 FAIL
cam = {(c["layer"]): c["status"] for c in caps if c["capability"] == "camera"}
check("零权限 callable=NOT_RUN", cam.get("callable") == score.CAP_NOT_RUN, cam.get("callable"))
check("零权限 exercised=NOT_RUN", cam.get("exercised") == score.CAP_NOT_RUN, cam.get("exercised"))
check("零权限 sustained=NOT_RUN", cam.get("sustained") == score.CAP_NOT_RUN, cam.get("sustained"))

# 3) JSON 输出包含 capabilities 与 summary
with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "s.json")
    r = subprocess.run([sys.executable, "score.py", "tests/fixtures/probe-cloud-a53.txt",
                        "--json", js], cwd=ROOT, capture_output=True, text=True)
    data = json.load(open(js, encoding="utf-8"))
    check("JSON 含 capabilities", isinstance(data.get("capabilities"), list)
          and len(data["capabilities"]) > 0)
    check("JSON 含 capability_summary", isinstance(data.get("capability_summary"), dict)
          and sum(data["capability_summary"].values()) == len(data["capabilities"]))

# 4) Kotlin ↔ Python 逐项一致（调用 parity 工具）
r = subprocess.run(["./tests/parity.sh"], cwd=ROOT, capture_output=True, text=True)
check("双实现 parity（含能力分层）通过", r.returncode == 0, (r.stdout + r.stderr)[-300:])

# 5) 畸形数值不得中断（Codex P2）：score.py 仍能产出 JSON
import subprocess as _sp, tempfile as _tf
with _tf.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
    f.write("B_MODEL=SM-X\nB_BRAND=samsung\nM_SENSOR_NOISE=regA=true accel_n=n/a\n"
            "CAM_COUNT=x\nCAM_FRAMES=frames=x bytes=x/y\nCAM_BURST=n=x span_ms=y\n"
            "CODEC_AVC_DEC=count=x create=NO configure=NO\nAUDIO_OUT_CAPS=outs=1 speaker=1 create=NO\n")
    mal = f.name
js2 = mal + ".json"
r = _sp.run([sys.executable, "score.py", mal, "--json", js2], cwd=ROOT,
            capture_output=True, text=True)
check("畸形数值不中断评分", r.returncode in (0, 1) and os.path.exists(js2),
      (r.stdout + r.stderr)[-200:])
if os.path.exists(js2):
    md = json.load(open(js2, encoding="utf-8"))
    check("畸形输入仍产出能力结论", len(md.get("capabilities") or []) > 0)

# 6) 失败回退与 App 一致（Codex P2）：create=NO 但有设备 → FAIL 而非 UNKNOWN
caps_audio = {(c["capability"], c["layer"]): c for c in score.capabilities(
    {"AUDIO_OUT_CAPS": "outs=1 speaker=1 create=NO"})}
check("audio create=NO → FAIL(track_init_failed)",
      caps_audio.get(("audio.output", "callable"), {}).get("status") == score.CAP_FAIL)
caps_codec = {(c["capability"], c["layer"]): c for c in score.capabilities(
    {"CODEC_AVC_DEC": "count=2 hw=0 sw=2 create=NO configure=NO"})}
check("codec 有解码器但创建失败 → FAIL(create_failed)",
      caps_codec.get(("codec.avc.decode", "callable"), {}).get("status") == score.CAP_FAIL)

# 7) burst 字段缺失/非法不得当成 0 帧（Codex P2）
def _sustained(burst):
    caps = {c["layer"]: c for c in score.capabilities({"CAM_BURST": burst})
            if c["capability"] == "camera"}
    return caps.get("sustained", {})

check("burst 缺 n → UNKNOWN",
      _sustained("span_ms=1000").get("status") == score.CAP_UNKNOWN,
      str(_sustained("span_ms=1000")))
check("burst n 合法 span 非法 → UNKNOWN（不当 0 帧）",
      _sustained("n=4 span_ms=n/a").get("status") == score.CAP_UNKNOWN)
check("burst n=0 → FAIL(burst_failed)",
      _sustained("n=0 span_ms=0").get("status") == score.CAP_FAIL
      and _sustained("n=0 span_ms=0").get("reason") == "burst_failed")
check("burst 正常 → PASS", _sustained("n=6 span_ms=2000").get("status") == score.CAP_PASS)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 能力分层双实现一致性通过")
