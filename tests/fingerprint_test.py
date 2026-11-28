#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规则指纹回归：改语义必须变，改无关内容必须不变"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fp_of(repo):
    code = "import score;print(score.ruleset_fingerprint())"
    r = subprocess.run([sys.executable, "-c", code], cwd=repo, capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return r.stdout.strip()


def mutate(repo, old, new, filename="score.py"):
    p = os.path.join(repo, filename)
    s = open(p, encoding="utf-8").read()
    if old not in s:
        raise SystemExit(f"变异锚点未找到: {old[:40]}")
    open(p, "w", encoding="utf-8").write(s.replace(old, new, 1))


def main():
    base = fp_of(ROOT)
    if not base:
        print("[FAIL] 无法计算基准指纹")
        return 1
    print(f"  基准指纹 {base}")

    cases = [
        # (说明, 旧串, 新串, 期望是否变化)
        ("改辅助函数 num()", "def num(v, default=0):", "def num(v, default=1):", True),
        ("改全局表 SOC_CPU_EXPECT",
         '"rk3588": [{"0xd0b": 4, "0xd05": 4}],', '"rk3588": [{"0xd0b": 8}],', True),
        ("改判据本体 I05 阈值",
         'lambda kv: num(kv.get("G_VSIM_PROP_COUNT")) > 0',
         'lambda kv: num(kv.get("G_VSIM_PROP_COUNT")) > 1', True),
        ("改 evaluate 的 CAM01 覆盖条件",
         '"no-camera", "timeout", "failed"', '"no-camera", "timeoutX", "failed"', True),
        ("改 evaluate 的异常降级语义",
         '        except Exception:\n            verdict, hit = "INFO", None',
         '        except Exception:\n            verdict, hit = "MISS", None', True),
        ("改注释", "# ---------------- K 容器 ----------------", "# ---- K ----", False),
    ]

    fails = 0
    for desc, old, new, should_change in cases:
        tmp = tempfile.mkdtemp()
        try:
            for f in ("score.py", "mask.py"):
                shutil.copy(os.path.join(ROOT, f), tmp)
            mutate(tmp, old, new)
            got = fp_of(tmp)
            changed = got != base
            ok = changed == should_change
            print(f"  {'PASS' if ok else 'FAIL'}  {desc}: {'变化' if changed else '未变'}（期望{'变化' if should_change else '不变'}）")
            if not ok:
                fails += 1
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # INFO 集合里的 id 必须是真实判据；历史遗留项需显式允许
    LEGACY_INFO = {"H04_OLD"}  # 删除会改变规则指纹，随下一次版本升级处理（#49/B1）
    r = subprocess.run(
        [sys.executable, "-c",
         "import score;print('|'.join(sorted(score.INFO)));print('|'.join(c[0] for c in score.CHECKS))"],
        cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        print("  FAIL  读取 INFO/CHECKS 失败")
        fails += 1
        info_set, ids = set(), set()
    else:
        info_line, ids_line = r.stdout.strip().splitlines()[:2]
        info_set = set(info_line.split("|")) if info_line else set()
        ids = set(ids_line.split("|")) if ids_line else set()
    unknown_info = sorted(info_set - ids - LEGACY_INFO)
    if unknown_info:
        print(f"  FAIL  INFO 含未知判据: {unknown_info}")
        fails += 1
    else:
        print(f"  PASS  INFO 均为真实判据（遗留占位 {len(info_set & LEGACY_INFO)} 项显式允许）")

    print()
    if fails:
        print(f"[FAIL] {fails} 项不符合预期")
        return 1
    print("[PASS] 规则指纹能捕获语义变化、忽略无关改动")
    return 0


if __name__ == "__main__":
    sys.exit(main())
