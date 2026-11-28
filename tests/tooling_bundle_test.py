#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工具包自包含性测试（package.sh --with-tooling 的离线验证）

背景：`--with-tooling` 曾只复制 7 个脚本，缺 mask.py / redblue_doc.py，
解包后 run.sh 因 import 失败而不可用；探针也不在 run.sh 的默认路径。

现在准备逻辑抽到 scripts/prepare_tooling.sh，本测试离线生成一份工具包并验证：
- 依赖脚本齐全、Python import 可用
- run.sh / hunt.sh 能在解包目录里启动（--help / 用法提示）
- 探针落到 apk/out/app-release.apk
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp()
target = os.path.join(TMP, "tooling")
fake_apk = os.path.join(TMP, "probe.apk")
open(fake_apk, "wb").write(b"FAKE-APK-CONTENT")
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def run(args, cwd=ROOT):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True)


try:
    r = run(["bash", os.path.join(ROOT, "scripts/prepare_tooling.sh"), target, fake_apk])
    check("prepare_tooling.sh 成功", r.returncode == 0, (r.stdout + r.stderr)[-300:])

    required = ["run.sh", "hunt.sh", "score.py", "mask.py", "redblue_doc.py",
                "report_doc.py", "compare_multi.py", "validate.py", "deliver.py",
                "matrix.py", "trend.py", "make_readme.py",
                "scripts/check_all.sh", "scripts/stability.py",
                "scripts/prepare_tooling.sh", "apk/out/app-release.apk"]
    missing = [f for f in required if not os.path.isfile(os.path.join(target, f))]
    check("工具包脚本齐全", not missing, f"缺 {missing}")
    check("探针落在默认路径且内容一致",
          os.path.isfile(os.path.join(target, "apk/out/app-release.apk"))
          and open(os.path.join(target, "apk/out/app-release.apk"), "rb").read() == b"FAKE-APK-CONTENT")
    check("baselines 已复制",
          os.path.isdir(os.path.join(target, "baselines"))
          and any(f.endswith(".json") for f in os.listdir(os.path.join(target, "baselines"))))

    # 关键：解包目录里 Python 模块可导入（这就是当初失效的原因）
    r = run([sys.executable, "-c", "import score, mask, redblue_doc, report_doc, deliver"],
            cwd=target)
    check("解包目录内 Python import 可用", r.returncode == 0, r.stderr[-300:])

    # run.sh / hunt.sh 能在解包目录启动
    r = run(["bash", "run.sh", "--help"], cwd=target)
    check("run.sh --help 可用", r.returncode == 0 and "--serial" in (r.stdout + r.stderr),
          (r.stdout + r.stderr)[:200])
    r = run(["bash", "hunt.sh"], cwd=target)
    check("hunt.sh 无参数给出用法", r.returncode == 2 and "用法" in (r.stdout + r.stderr),
          f"rc={r.returncode}")

    # 缺参数必须报错，而不是生成半个包
    r = run(["bash", os.path.join(ROOT, "scripts/prepare_tooling.sh")])
    check("prepare_tooling.sh 缺参数 → 退出码 2", r.returncode == 2, f"rc={r.returncode}")
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 工具包自包含性测试通过")
