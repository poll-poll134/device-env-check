#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""横向/纵向/判别力工具的冒烟测试

matrix.py（横向对照）、trend.py（纵向跟踪）、compare_multi.py（判别力）
是分析层的主要出口，此前没有任何测试。这里用样本数据跑通并校验关键结构，
防止重构或规则改动导致工具静默输出空表/错表。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import score  # noqa: E402

TMP = tempfile.mkdtemp()
fails = 0


def run(args, expect=()):
    r = subprocess.run([sys.executable] + args, cwd=ROOT,
                       capture_output=True, text=True)
    return r


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


try:
    # 准备两台设备的 score JSON
    jsons = []
    for fx, tag in [("probe-cloud-a53.txt", "cloud"), ("probe-real-pja110.txt", "real")]:
        out = os.path.join(TMP, tag, "score-zero.json")   # trend 用目录名当时间标签
        os.makedirs(os.path.dirname(out), exist_ok=True)
        r = run(["score.py", os.path.join("tests/fixtures", fx), "--json", out])
        check(f"score 生成 {tag}", r.returncode in (0, 1) and os.path.exists(out),
              r.stderr[-200:])
        jsons.append(out)
    # 同一设备的第二次运行（供 trend 纵向对比）
    repeat = os.path.join(TMP, "cloud2", "score-zero.json")
    os.makedirs(os.path.dirname(repeat), exist_ok=True)
    shutil.copy(jsons[0], repeat)

    # ---- matrix.py：横向对照 ----
    m = os.path.join(TMP, "matrix.md")
    r = run(["matrix.py", "--out", m] + jsons + [repeat])
    check("matrix.py 返回 0", r.returncode == 0, r.stderr[-200:])
    text = open(m, encoding="utf-8").read() if os.path.exists(m) else ""
    check("matrix 含标题与共同判据说明",
          "横向对照" in text and "共同判据" in text, text[:100])
    check("matrix 列出两台设备",
          "SM-A5360" in text and "PJA110" in text, text[:200])
    # 统计"设备"表体行（表头之后、空行之前）
    lines = text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.startswith("| 设备 |"))
    except StopIteration:
        start = -1
    dev_rows = 0
    if start >= 0:
        for l in lines[start + 2:]:
            if not l.startswith("|"):
                break
            dev_rows += 1
    # matrix 按 model+android_id+uid 取最新一次，同一设备的重复运行应被去重
    check("matrix 设备行数为 2（同设备重复运行已去重）", dev_rows == 2, f"rows={dev_rows}")

    # ---- trend.py：纵向跟踪 ----
    t = os.path.join(TMP, "trend.md")
    r = run(["trend.py", "--out", t] + jsons + [repeat])
    check("trend.py 返回 0", r.returncode == 0, r.stderr[-200:])
    text = open(t, encoding="utf-8").read() if os.path.exists(t) else ""
    check("trend 含标题与设备分组", "纵向跟踪" in text and "## SM-A5360" in text, text[:200])
    check("trend 统计同集运行次数（2 次）", "同集运行：2 次" in text, text[:400])

    # ---- compare_multi.py：判别力 ----
    d = os.path.join(TMP, "disc.md")
    r = run(["compare_multi.py", jsons[0], jsons[1], "--out", d])
    check("compare_multi.py 返回 0", r.returncode == 0, r.stderr[-200:])
    text = open(d, encoding="utf-8").read() if os.path.exists(d) else ""
    check("判别力报告含判据表", "判别力" in text or "判据" in text, text[:100])

    # 云机不能当基线：命中 >=3 的文件必须被拒绝（否则会算出"误报 N 条"的假结论）
    r = run(["compare_multi.py", jsons[0], jsons[0], "--out",
             os.path.join(TMP, "disc_bad.md")])
    check("云机当基线 → 退出码 2", r.returncode == 2, f"rc={r.returncode}")
    check("云机当基线 → 明确拒绝原因",
          "疑似非真机基线" in (r.stdout + r.stderr), (r.stdout + r.stderr)[:200])
    # 混合输入：只采纳真机基线
    mixed = os.path.join(TMP, "disc_mixed.md")
    r = run(["compare_multi.py", jsons[0], jsons[0], jsons[1], "--out", mixed])
    check("混合输入 → 返回 0（跳过云机基线）", r.returncode == 0, r.stderr[-200:])
    text = open(mixed, encoding="utf-8").read() if os.path.exists(mixed) else ""
    check("混合输入 → 报告只列 1 台真机基线", "1 台真机" in text, text[:300])
    check("混合输入 → 明确告知排除原因",
          "已排除" in (r.stdout + r.stderr) and "疑似非真机基线" in (r.stdout + r.stderr),
          (r.stdout + r.stderr)[:300])

    # ---- 空输入：不得崩溃 ----
    e = os.path.join(TMP, "empty.md")
    r = run(["matrix.py", "--out", e])
    # 空输入是已定义的契约：退出码 2 + 明确提示，而不是任意异常退出
    check("matrix 空输入 → 退出码 2", r.returncode == 2, f"rc={r.returncode}")
    check("matrix 空输入 → 提示没有可用数据",
          "没有可用数据" in (r.stdout + r.stderr), (r.stdout + r.stderr)[:120])
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 分析工具冒烟测试通过")
