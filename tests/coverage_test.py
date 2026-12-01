#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据覆盖度测试（#44）

- 近乎空的采集不得给出相对指数
- 真实设备/云机样本保持可判定且分数不变
- 覆盖率字段进入 JSON 与报告
"""
import json
import subprocess
import sys
import tempfile
import os

sys.path.insert(0, ".")
import score  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def load(path):
    kv = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if "=" in line and not line.startswith("==="):
            k, _, v = line.rstrip("\n").partition("=")
            kv[k.strip()] = v.strip()
    return kv


# 1) 最小样本：不可判定
minimal = load("tests/fixtures/probe-minimal.txt")
m_cov = score.coverage(minimal, score.evaluate(minimal))
check("最小样本被判定为证据不足", m_cov["assessable"] is False, str(m_cov["ratio"]))
check("最小样本覆盖率低于阈值", m_cov["ratio"] < score.MIN_ASSESSABLE_RATIO, str(m_cov["ratio"]))
check("最小样本列出证据缺口", len(m_cov["missing"]) > 10, str(len(m_cov["missing"])))

# 2) 真实样本：可判定（真机 + 云机）
for name in ("probe-real-pja110.txt", "probe-cloud-a53.txt", "probe-cloud-redmi.txt"):
    kv = load(f"tests/fixtures/{name}")
    cov = score.coverage(kv, score.evaluate(kv))
    check(f"{name} 可判定", cov["assessable"] is True, str(cov["ratio"]))
    check(f"{name} 覆盖率 >= 阈值", cov["ratio"] >= score.MIN_ASSESSABLE_RATIO, str(cov["ratio"]))

# 3) CLI：最小样本不得输出 100 分
with tempfile.TemporaryDirectory() as d:
    js = os.path.join(d, "min.json")
    r = subprocess.run([sys.executable, "score.py", "tests/fixtures/probe-minimal.txt", "--json", js],
                       capture_output=True, text=True)
    check("CLI 输出「证据不足 · 无法判定」", "证据不足 · 无法判定" in r.stdout, r.stdout[-200:])
    check("CLI 不显示 100.0/100", "100.0/100" not in r.stdout)
    data = json.load(open(js, encoding="utf-8"))
    check("JSON 含 assessable=false", data.get("assessable") is False)
    check("JSON 含 coverage 结构", isinstance(data.get("coverage"), dict)
          and "ratio" in data["coverage"] and "missing" in data["coverage"])

    # 4) 真实样本 CLI 仍给分数
    js2 = os.path.join(d, "real.json")
    r2 = subprocess.run([sys.executable, "score.py", "tests/fixtures/probe-cloud-a53.txt", "--json", js2],
                        capture_output=True, text=True)
    check("真实样本 CLI 给出相对指数", "相对指数" in r2.stdout and "无法判定" not in r2.stdout, r2.stdout[-160:])
    d2 = json.load(open(js2, encoding="utf-8"))
    check("真实样本 assessable=true", d2.get("assessable") is True)

# 5) 规则指纹不因覆盖率特性改变
check("规则指纹 == 当前版本（1.3.0）", score.ruleset_fingerprint() == 'da37ffc7322a88c9' and score.RULESET_VERSION == "1.3.0",
      score.ruleset_fingerprint())

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 证据覆盖度测试通过")
