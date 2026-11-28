#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""trend.py / matrix.py 的规则版本隔离测试（#60）

最容易漏掉的场景：**判据 ID 集合相同、规则语义不同**（例如 1.1.0 → 1.1.1 只改了一个正则）。
两个工具都必须按 ruleset.fingerprint 隔离，不能把不同版本的运行放在一起比较。
"""
import json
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


def mkrun(name, model, aid, fp, ver, at, hits):
    d = os.path.join(TMP, name)
    os.makedirs(d, exist_ok=True)
    rows = [{"id": i, "cat": "I", "name": i,
             "verdict": "HIT" if i in hits else "MISS", "detail": ""}
            for i in ("I01", "K01")]
    hit = sum(1 for r in rows if r["verdict"] == "HIT")
    scored = sum(1 for r in rows if r["verdict"] in ("HIT", "MISS"))
    payload = {"at": at, "model": model, "uid": 1000,
               "ruleset": {"version": ver, "fingerprint": fp} if fp else {},
               "raw": {"S_ANDROID_ID": aid}, "rows": rows,
               "rows_total": len(rows), "total": scored, "hit": hit,
               "score": round((scored - hit) / scored * 100, 1) if scored else 0.0,
               "hard_hit": 0, "hard_total": 0, "heur_hit": hit, "heur_total": scored}
    json.dump(payload, open(os.path.join(d, "score-zero.json"), "w"))
    return os.path.join(d, "score-zero.json")


def run_tool(tool, out, files):
    return subprocess.run([sys.executable, os.path.join(ROOT, tool), "--out", out] + files,
                          cwd=ROOT, capture_output=True, text=True)


try:
    # ---- trend：同一设备、同一判据集、不同指纹 ----
    f1 = mkrun("t1", "DEV-A", "aid-1", "fp-old-0001", "1.1.0", "2026-01-01T01:00:00", {"I01"})
    f2 = mkrun("t2", "DEV-A", "aid-1", "fp-old-0001", "1.1.0", "2026-01-01T01:05:00", set())
    f3 = mkrun("t3", "DEV-A", "aid-1", "fp-new-0002", "1.1.1", "2026-01-01T02:00:00", {"I01"})
    f4 = mkrun("t4", "DEV-A", "aid-1", "fp-new-0002", "1.1.1", "2026-01-01T02:05:00", {"I01"})
    t = os.path.join(TMP, "trend.md")
    r = run_tool("trend.py", t, [f1, f2, f3, f4])
    text = open(t, encoding="utf-8").read() if os.path.exists(t) else ""
    check("trend 返回 0", r.returncode == 0, r.stderr[-200:])
    check("trend 按两个规则版本分节", text.count("\n## ") == 2, f"sections={text.count('## ')}")
    check("trend 输出两个指纹", "fp-old-0" in text and "fp-new-0" in text, text[:200])
    check("trend 不同版本之间不产生跨版本变化行",
          "移除 I01" not in text.split("fp-new-0")[1] if "fp-new-0" in text else False,
          "新版本区段不应出现旧版本差异")

    # ---- matrix：不同指纹的设备不能并列 ----
    a = mkrun("m1", "DEV-A", "aid-1", "fp-new-0002", "1.1.1", "2026-01-01T03:00:00", {"I01"})
    b = mkrun("m2", "DEV-B", "aid-2", "fp-new-0002", "1.1.1", "2026-01-01T03:01:00", set())
    c = mkrun("m3", "DEV-C", "aid-3", "fp-old-0001", "1.1.0", "2026-01-01T02:00:00", {"K01"})
    m = os.path.join(TMP, "matrix.md")
    r = run_tool("matrix.py", m, [a, b, c])
    text = open(m, encoding="utf-8").read() if os.path.exists(m) else ""
    check("matrix 返回 0", r.returncode == 0, r.stderr[-200:])
    check("matrix 只保留最新规则版本的设备",
          "DEV-A" in text and "DEV-B" in text and "DEV-C" not in text, text[:300])
    check("matrix 说明排除数量", "已排除" in text and "其他规则版本" in text, text[:300])

    # ---- 无指纹运行：trend 排除 ----
    n1 = mkrun("n1", "DEV-N", "aid-9", None, "?", "2026-01-01T05:00:00", {"I01"})
    n2 = mkrun("n2", "DEV-N", "aid-9", None, "?", "2026-01-01T05:05:00", set())
    t2f = os.path.join(TMP, "trend2.md")
    r = run_tool("trend.py", t2f, [n1, n2])
    text = open(t2f, encoding="utf-8").read() if os.path.exists(t2f) else ""
    check("trend 排除无指纹运行", "DEV-N" not in text, text[:300])
    check("trend 提示排除数量", "无规则指纹" in r.stdout, r.stdout[:200])
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] trend/matrix 规则版本隔离测试通过")
