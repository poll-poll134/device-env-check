#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析与评分的鲁棒性：异常输入不得崩溃，且应给出明确结果

覆盖：空文件、缺 MODEL、重复键、超长值、非法 UTF-8、CRLF、无等号行、
超大数字、Unicode、只有注释、二进制噪声。
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import score  # noqa: E402

CASES = []


def case(name, raw_bytes, expect_rows=True):
    CASES.append((name, raw_bytes, expect_rows))


case("空文件", b"")
case("只有换行", b"\n\n\n")
case("缺 B_MODEL", b"B_BRAND=samsung\nF_CPU_PARTS=0xd05\n")
case("重复键", b"B_MODEL=SM-A5360\nB_MODEL=SM-A5361\nB_BRAND=samsung\n")
case("超长值", b"B_MODEL=X\nG_ro_test=" + b"a" * 200000 + b"\n")
case("非法 UTF-8", b"B_MODEL=\xff\xfe\x00bad\nB_BRAND=samsung\n")
case("CRLF", b"B_MODEL=SM-A5360\r\nB_BRAND=samsung\r\n")
case("无等号行", b"just some noise\nB_MODEL=SM-A5360\n")
case("超大数字", b"B_MODEL=X\nT_ELAPSED_MS=999999999999999999999999\nT_UPTIME_MS=-5\n")
case("Unicode", "B_MODEL=测试机型\nB_BRAND=品牌\n".encode())
case("注释行", b"# comment\n// another\nB_MODEL=SM-A5360\n")
case("二进制噪声", bytes(range(256)) * 100)

fails = 0
for name, raw, expect_rows in CASES:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".txt")
    tmp.write(raw)
    tmp.close()
    try:
        # 1) parse 不崩溃
        try:
            kv = score.parse(tmp.name)
        except Exception as e:
            print(f"  [FAIL] {name}: parse 抛出 {type(e).__name__}: {e}")
            fails += 1
            continue
        # 2) evaluate 不崩溃，且行数等于判据数
        try:
            rows = score.evaluate(kv)
        except Exception as e:
            print(f"  [FAIL] {name}: evaluate 抛出 {type(e).__name__}: {e}")
            fails += 1
            continue
        if expect_rows and len(rows) != len(score.CHECKS):
            print(f"  [FAIL] {name}: evaluate 返回 {len(rows)} 行，应为 {len(score.CHECKS)}")
            fails += 1
        # 3) CLI 退出码合法（0/1/2）
        r = subprocess.run([sys.executable, "score.py", tmp.name, "--json", "/dev/null"],
                           cwd=ROOT, capture_output=True, text=True)
        if r.returncode not in (0, 1, 2):
            print(f"  [FAIL] {name}: CLI 退出码 {r.returncode}")
            fails += 1
    finally:
        os.unlink(tmp.name)

if fails:
    print(f"[FAIL] {fails} 项鲁棒性问题")
    sys.exit(1)
print(f"[PASS] {len(CASES)} 类异常输入均未崩溃，退出码合法")
