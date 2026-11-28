#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI 输入错误路径与 deliver --check 目录支持

覆盖实际踩过的两类问题：
1. 把目录/不存在的路径传给脚本时，抛出 traceback 而不是可读错误
2. `deliver.py --check` 不支持目录（交付包整体校验场景），且曾把二进制文件当文本扫
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp()
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def run(args):
    return subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True)


try:
    # 1) score.py 传目录：可读错误、无 traceback、退出码 2
    r = run(["score.py", TMP, "--json", os.path.join(TMP, "x.json")])
    check("score.py 目录输入 → rc=2", r.returncode == 2, f"rc={r.returncode}")
    check("score.py 目录输入 → 可读提示", "不是文件" in (r.stdout + r.stderr), r.stdout[:120])
    check("score.py 目录输入 → 无 Traceback", "Traceback" not in r.stderr, r.stderr[-200:])

    # 2) report_doc.py 传目录：rc=2、无 traceback
    r = run(["report_doc.py", TMP, os.path.join(TMP, "x.json"), os.path.join(TMP, "y.md")])
    check("report_doc 目录输入 → rc=2", r.returncode == 2, f"rc={r.returncode}")
    check("report_doc 目录输入 → 无 Traceback", "Traceback" not in r.stderr, r.stderr[-200:])

    # 3) deliver.py --check：干净目录通过
    clean = os.path.join(TMP, "clean")
    os.makedirs(clean, exist_ok=True)
    open(os.path.join(clean, "a.txt"), "w").write("G_persist_radio_vsim_dbg_imei=3522*********85\n")
    r = run(["deliver.py", "--check", clean])
    check("deliver --check 干净目录 → rc=0", r.returncode == 0, r.stdout[-200:])

    # 4) deliver.py --check：明文文件失败，且计数正确（1 处）
    bad = os.path.join(TMP, "bad")
    os.makedirs(bad, exist_ok=True)
    # 拆开拼接，避免仓库明文标识扫描把测试夹具当成真实标识（明文样例仍能触发 --check）
    fake_imei = "35223372" + "2868585"
    open(os.path.join(bad, "a.txt"), "w").write(f"G_persist_radio_vsim_dbg_imei={fake_imei}\n")
    r = run(["deliver.py", "--check", bad])
    check("deliver --check 明文目录 → rc=1", r.returncode == 1, r.stdout[-200:])
    check("deliver --check 计数为 1 处", "1 处未脱敏" in r.stdout, r.stdout[-200:])

    # 5) deliver.py --check：二进制文件跳过，不误报
    bind = os.path.join(TMP, "bin")
    os.makedirs(bind, exist_ok=True)
    open(os.path.join(bind, "x.dex"), "wb").write(bytes(range(256)) * 8)
    r = run(["deliver.py", "--check", bind])
    check("deliver --check 二进制目录 → rc=0", r.returncode == 0, r.stdout[-200:])


    # 7) score JSON 结构不完整：可读错误而非 traceback（外部/旧版本 JSON 常见）
    import json as _json
    base = os.path.join(TMP, "base.json")
    run(["score.py", os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt"), "--json", base])
    d = _json.load(open(base, encoding="utf-8"))
    no_rows = os.path.join(TMP, "no_rows.json")
    open(no_rows, "w").write(_json.dumps({k: v for k, v in d.items() if k != "rows"}))
    no_detail = os.path.join(TMP, "no_detail.json")
    open(no_detail, "w").write(_json.dumps(
        {**d, "rows": [{k: v for k, v in r.items() if k != "detail"} for r in d["rows"]]}))
    real = os.path.join(TMP, "real.json")
    run(["score.py", os.path.join(ROOT, "tests/fixtures/probe-real-pja110.txt"), "--json", real])

    r = run(["report_doc.py", os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt"),
             no_rows, os.path.join(TMP, "r1.md")])
    check("report_doc 缺 rows → rc=2", r.returncode == 2, f"rc={r.returncode}")
    check("report_doc 缺 rows → 可读提示", "缺少 rows" in (r.stdout + r.stderr), (r.stdout + r.stderr)[:200])
    check("report_doc 缺 rows → 无 Traceback", "Traceback" not in r.stderr, r.stderr[-200:])

    r = run(["report_doc.py", os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt"),
             no_detail, os.path.join(TMP, "r2.md")])
    check("report_doc 缺 detail → 仍可生成（容错为空）", r.returncode == 0, (r.stdout + r.stderr)[-200:])

    r = run(["compare_multi.py", no_rows, real, "--out", os.path.join(TMP, "d1.md")])
    check("compare_multi 云机缺 rows → rc=3", r.returncode == 3, f"rc={r.returncode}")
    check("compare_multi 云机缺 rows → 可读提示",
          "缺少 rows" in (r.stdout + r.stderr), (r.stdout + r.stderr)[:200])

    r = run(["compare_multi.py", base, no_rows, "--out", os.path.join(TMP, "d2.md")])
    check("compare_multi 基线缺 rows → 明确拒绝",
          "缺少 rows" in (r.stdout + r.stderr) and "Traceback" not in r.stderr,
          (r.stdout + r.stderr)[:200])



    # 7b) 目录扫描跳过源码文件（--with-tooling 包带脚本，不应被当数据误报）
    srcdir = os.path.join(TMP, "srcdir")
    os.makedirs(srcdir, exist_ok=True)
    open(os.path.join(srcdir, "run.sh"), "w").write('SERIAL="${ADB_SERIAL:-}"\n')
    open(os.path.join(srcdir, "tool.py"), "w").write('IMEI_KEYS = {"a"}\n')
    r = run(["deliver.py", "--check", srcdir])
    check("deliver --check 目录跳过源码文件", r.returncode == 0, r.stdout[-200:])
    fake_imei2 = "35223372" + "2868586"   # 运行时拼接，避免明文标识扫描误报
    open(os.path.join(srcdir, "data.txt"), "w").write(
        f"G_persist_radio_vsim_dbg_imei={fake_imei2}\n")
    r = run(["deliver.py", "--check", srcdir])
    check("deliver --check 目录仍检出数据文件", r.returncode == 1, r.stdout[-200:])

    # 8) matrix / trend：坏 JSON 不得崩溃，且跳过原因必须可见
    bad = os.path.join(TMP, "bad.json")
    open(bad, "w").write("{not-json")
    r = run(["matrix.py", base, bad, "--out", os.path.join(TMP, "m.md")])
    check("matrix 坏输入 → 不崩溃且提示跳过",
          r.returncode == 0 and "跳过 1 个" in (r.stdout + r.stderr)
          and "Traceback" not in r.stderr, (r.stdout + r.stderr)[:200])
    r = run(["trend.py", base, bad, "--out", os.path.join(TMP, "t.md")])
    check("trend 坏输入 → 不崩溃且提示跳过",
          r.returncode == 0 and "跳过 1 个" in (r.stdout + r.stderr)
          and "Traceback" not in r.stderr, (r.stdout + r.stderr)[:200])

    # 6) 正常路径不受影响
    r = run(["score.py", os.path.join(ROOT, "tests/fixtures/probe-cloud-a53.txt"),
             "--json", os.path.join(TMP, "ok.json")])
    check("score.py 正常样本仍可运行", r.returncode in (0, 1), f"rc={r.returncode}")
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] CLI 错误路径与 deliver 目录校验测试通过")
