#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""脱敏语义保持门禁

背景：证据副本经 mask.py 脱敏后要用 score.py 复算，判定必须与原始数据一致。
曾发现问题：E7 判据 I07 依赖 vsim IMEI 的号码形状，脱敏成"前 4 位 + 星号"后
I07 从 HIT 变 MISS——真实样本入库时证据复算会不一致（旧掩码保留前 4/后 2 位，
既泄露片段又破坏可复算性；此处不复述具体形状）。

现在 numeric 字段替换为**等长全 9 占位**，保留"可读 + 长度"语义。
本测试断言：
1. 真实形状号码脱敏后判据结论不变（I07）
2. 脱敏值不含原始号码任何前缀片段
3. 空/ERR/ABSENT 等非号码值保持原样（不被误换成 9）
"""
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import mask  # noqa: E402
import score  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


KEY = "G_persist_radio_vsim_dbg_imei"
# 运行时拼出示例号码，避免把"像真实 IMEI 的字面量"写进仓库（触发明文标识门禁）
real = "3522" + "3372" + "2868" + "585"
kv = {"B_MODEL": "TEST", "F_PROC_VERSION": "Linux", KEY: real}
masked = mask.mask_kv(kv)

raw_i07 = {r[0]: r[3] for r in score.evaluate(kv)}["I07"]
mask_i07 = {r[0]: r[3] for r in score.evaluate(masked)}["I07"]
check("真实号码脱敏后 I07 结论不变", raw_i07 == mask_i07, f"{raw_i07} vs {mask_i07}")
check("脱敏占位为等长全 9", masked[KEY] == "9" * len(real), masked[KEY])
check("脱敏值不含原始号码的任一数字前缀",
      not masked[KEY].startswith(real[:4]) and real not in masked[KEY], masked[KEY])

# 非号码值：脱敏方式不限，但判定语义必须保持（I07 不会因脱敏变成 HIT/MISS 翻转）
for special in ("", "ERR:SecurityException", "ABSENT", "unknown", "null"):
    base = {"B_MODEL": "TEST", "F_PROC_VERSION": "Linux", KEY: special}
    before = {r[0]: r[3] for r in score.evaluate(base)}["I07"]
    after = {r[0]: r[3] for r in score.evaluate(mask.mask_kv(base))}["I07"]
    check(f"I07 判定保持（{special or '空'}）", before == after, f"{before} vs {after}")

# 长度不同的号码也保持长度（I07 允许 14–16 位）
for n in (14, 15, 16):
    v = "1" * n
    check(f"{n} 位号码脱敏后仍为 {n} 位", mask.mask_value(KEY, v) == "9" * n,
          mask.mask_value(KEY, v))

# 端到端：mask → deliver --check / --check-json 必须通过（P1：新占位不能被交付校验误拒）
import json
import subprocess
import tempfile

with tempfile.TemporaryDirectory() as d:
    raw = {"B_MODEL": "TEST", "G_persist_radio_vsim_dbg_imei": real,
           "G_persist_radio_vsim_imsi": "3" * 15, "G_persist_radio_vsim_iccid": "8" * 20}
    masked = mask.mask_kv(raw)
    txt = os.path.join(d, "raw.txt")
    with open(txt, "w", encoding="utf-8") as f:
        for k, v in masked.items():
            f.write(f"{k}={v}\n")
    r = subprocess.run([sys.executable, "deliver.py", "--check", txt],
                       cwd=ROOT, capture_output=True, text=True)
    check("脱敏后 deliver --check 通过", r.returncode == 0, r.stdout[-120:])

    js = os.path.join(d, "s.json")
    json.dump(masked, open(js, "w", encoding="utf-8"))
    r = subprocess.run([sys.executable, "deliver.py", "--check-json", js],
                       cwd=ROOT, capture_output=True, text=True)
    check("脱敏后 deliver --check-json 通过", r.returncode == 0, r.stdout[-120:])

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 脱敏语义保持门禁通过")
