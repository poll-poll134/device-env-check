#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据副本脱敏契约测试（scripts/make_evidence.sanitized_lines）

证据副本必须"可复算"：
- 判定相关的敏感字段用**合成合法值**替代（掩码会破坏 I07 的 14~16 位数字判定，#41）
- 占位值（0/unknown/ERR）必须保持掩码，否则 MISS 会被变成 HIT
- 非判定字段一律掩码
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import make_evidence  # noqa: E402

TMP = tempfile.mkdtemp()
run = os.path.join(TMP, "run")
os.makedirs(run, exist_ok=True)
REAL_LIKE_IMEI = "35223372" + "2868585"            # 15 位样例，运行时拼接避免被明文扫描误报
REAL_LIKE_IMSI = "46001701" + "424968"
open(os.path.join(run, "probe-zero.txt"), "w", encoding="utf-8").write(
    "B_MODEL=Redmi K30\n"
    f"G_persist_radio_vsim_dbg_imei={REAL_LIKE_IMEI}\n"     # 15 位真号码 → 合成号
    "G_persist_radio_vsim_imei=0\n"                          # 占位值 → 保持掩码
    f"G_persist_radio_vsim_imsi={REAL_LIKE_IMSI}\n"          # 合成值
    "S_SERIAL=ABC123456789\n"                                # 合成值
    "S_ANDROID_ID=deadbeefcafebabe\n"
    "FP_OAID=[persist.oaid]: [5a6b1234567890abcdef1234]\n"   # 非判定字段 → 掩码
    "G_ro_product_model=Redmi K30\n"
    "L_GPS_LAST=22.575465,113.938770 hAcc=1.0\n"
    "M_SENSOR_NOISE=regA=true regG=true accel_n=4 accel_std=0.000226,0.000845,0.003653\n"
)
open(os.path.join(run, "camera.txt"), "w", encoding="utf-8").write(
    "CAM_FRAMES=frames=2 identical=false bytes=399768/399768 lum_std=0.00\n")

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


try:
    lines = make_evidence.sanitized_lines(run)
    text = "\n".join(lines)

    imei_line = [l for l in lines if l.startswith("G_persist_radio_vsim_dbg_imei=")][0]
    imei_val = imei_line.split("=", 1)[1]
    check("15 位 IMEI 被替换为 15 位合成号（判定保持）",
          imei_val.isdigit() and len(imei_val) in (14, 15, 16) and imei_val != REAL_LIKE_IMEI,
          imei_line)
    check("占位 IMEI(0) 保持掩码而非替换",
          any(l.startswith("G_persist_radio_vsim_imei=") and "***REMOVED***" not in l
              and "*" in l for l in lines),
          [l for l in lines if l.startswith("G_persist_radio_vsim_imei=")])
    check("IMSI 替换为合成值", "G_persist_radio_vsim_imsi=310150123456789" in text)
    check("SERIAL 替换为合成值", "S_SERIAL=SYNTH0000001" in text)
    check("ANDROID_ID 替换为合成值", "S_ANDROID_ID=0123456789abcdef" in text)
    check("非判定字段（OAID）被掩码",
          not any("5a6b1234567890abcdef1234" in l for l in lines),
          [l for l in lines if "OAID" in l])
    check("原始 IMEI 未出现在证据副本中", REAL_LIKE_IMEI not in text)
    check("GPS 坐标被替换为占位符",
          any(l.startswith("L_GPS_LAST=<REDACTED_COORD>") for l in lines),
          [l for l in lines if l.startswith("L_GPS_LAST")])
    check("证据副本不含真实坐标", "22.575465" not in text)
    check("传感器标准差未被误当坐标脱敏",
          "accel_std=0.000226" in text, [l for l in lines if "M_SENSOR_NOISE" in l])
    check("相机结果已并入且仅一次",
          text.count("CAM_FRAMES=") == 1 and "identical=false" in text)
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 证据副本脱敏契约测试通过")
