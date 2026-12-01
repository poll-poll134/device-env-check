#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力矩阵与代码同步门禁（#88）

防止文档漂移：矩阵里「已实现」的层必须真的在代码里出现；
代码里实现的能力层也必须在矩阵中登记为已实现。
"""
import csv
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MATRIX = os.path.join(ROOT, "docs/architecture/capability-test-matrix.csv")
LAYERS = {"declared", "discoverable", "callable", "exercised", "sustained"}

# 能力实现文件 → 该文件负责的能力 ID
# (实现文件, 该文件负责的能力 ID)；层按该能力显式声明，避免同文件多能力互相污染
IMPL = [
    ("apk/src/com/dsh/probe/SensorCapability.kt", "sensor.accel", ["declared", "callable", "exercised", "sustained"]),
    ("apk/src/com/dsh/probe/SensorCapability.kt", "sensor.gyro", ["declared", "callable", "exercised", "sustained"]),
    ("apk/src/com/dsh/probe/CameraCapability.kt", "camera",
     ["declared", "discoverable", "callable", "exercised", "sustained"]),
    ("apk/src/com/dsh/probe/CodecAudioCapability.kt", "codec.avc.decode",
     ["declared", "callable", "exercised"]),
    ("apk/src/com/dsh/probe/CodecAudioCapability.kt", "codec.hevc.decode",
     ["declared", "callable", "exercised"]),
    ("apk/src/com/dsh/probe/CodecAudioCapability.kt", "codec.av1.decode",
     ["declared", "callable", "exercised"]),
    ("apk/src/com/dsh/probe/CodecAudioCapability.kt", "codec.avc.encode",
     ["declared", "callable", "exercised"]),
    ("apk/src/com/dsh/probe/CodecAudioCapability.kt", "codec.hevc.encode",
     ["declared", "callable", "exercised"]),
    ("apk/src/com/dsh/probe/CodecAudioCapability.kt", "audio.output",
     ["declared", "callable", "exercised"]),
    ("apk/src/com/dsh/probe/GraphicsCapability.kt", "graphics.egl",
     ["declared", "callable", "exercised"]),
]

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


rows = list(csv.DictReader(open(MATRIX, encoding="utf-8")))
check("矩阵非空", len(rows) > 0, str(len(rows)))
bad_layers = sorted({r["layer"] for r in rows} - LAYERS)
check("矩阵层级都在五层定义内", not bad_layers, str(bad_layers))

implemented = {}
for rel, cap, layers in IMPL:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    # 实现文件必须真的引用了该能力名，避免"登记了但代码没有"
    assert cap.split(".")[0] in src, f"{rel} 未出现能力 {cap}"
    implemented[cap] = {l.lower() for l in layers}

# 1) 代码实现的每个 (能力, 层) 都必须在矩阵中标记为已实现
missing = []
for cap, layers in implemented.items():
    for layer in sorted(layers):
        row = next((r for r in rows if r["capability"] == cap and r["layer"] == layer), None)
        if row is None:
            missing.append(f"{cap}/{layer} 未登记")
        elif not row["next_step"].startswith("已实现"):
            missing.append(f"{cap}/{layer} next_step={row['next_step']}")
check("代码实现的层都登记为已实现", not missing, str(missing))

# 2) 矩阵中标记已实现的行，代码里必须真的有该层
fake = []
for r in rows:
    if not r["next_step"].startswith("已实现"):
        continue
    layers = implemented.get(r["capability"])
    if layers is None or r["layer"] not in layers:
        fake.append(f"{r['capability']}/{r['layer']}")
check("矩阵标记已实现的行在代码中存在", not fake, str(fake))

# 3) 未实现的能力不能写 PASS 状态（避免把计划当结论）
planned_bad = [f"{r['capability']}/{r['layer']}"
               for r in rows
               if not r["next_step"].startswith("已实现")
               and ("PASS" in r["status_real_device"] or "PASS" in r["status_cloud"])]
check("未实现能力不写 PASS 状态", not planned_bad, str(planned_bad))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 能力矩阵与代码同步")
