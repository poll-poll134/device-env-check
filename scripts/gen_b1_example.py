#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 docs/b1-example.json：B1 结果模型的真实样例（供评审参考）

只导出结果模型相关字段（tests[] / device_profile / environment_assessment / 汇总），
不导出 raw 采集数据，避免敏感值入库。

用法:
    python3 scripts/gen_b1_example.py           # 写入
    python3 scripts/gen_b1_example.py --check   # 校验是否最新
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs/b1-example.json")
FIXTURE = "tests/fixtures/probe-cloud-redmi.txt"


def build():
    tmp = tempfile.mkdtemp()
    try:
        sj = os.path.join(tmp, "s.json")
        subprocess.run([sys.executable, "score.py", FIXTURE, "--json", sj],
                       cwd=ROOT, capture_output=True)
        d = json.load(open(sj, encoding="utf-8"))
        return {
            "说明": "由 scripts/gen_b1_example.py 从脱敏样本生成；仅含结果模型字段",
            "sample": FIXTURE,
            "summary": {k: d.get(k) for k in
                        ("model", "score", "hit", "total", "rows_total")},
            "ruleset": d.get("ruleset"),
            "device_profile": d.get("device_profile"),
            "environment_assessment": d.get("environment_assessment"),
            "tests": d.get("tests"),
        }
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    text = json.dumps(build(), ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        cur = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if cur != text:
            print("[FAIL] docs/b1-example.json 过期，请运行 python3 scripts/gen_b1_example.py")
            return 1
        print(f"[PASS] b1-example.json 最新（{len(json.loads(text)['tests'])} 条 tests）")
        return 0
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"written: docs/b1-example.json（{len(json.loads(text)['tests'])} 条 tests）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
