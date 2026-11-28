#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stability.py 的回归测试

固定三条契约：
1. 同一设备 + 同一 ruleset fingerprint 才比较
2. 不同 fingerprint 不混算（跨版本比较会制造假抖动）
3. 没有 fingerprint 的历史运行直接排除
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("stability", os.path.join(ROOT, "scripts", "stability.py"))
stability = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stability)

TMP = tempfile.mkdtemp()
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def make_run(name, verdicts, fp="fp-aaa", model="DEV-A", aid="aid-1", at="2026-01-01T00:00:00"):
    d = os.path.join(TMP, name)
    os.makedirs(d, exist_ok=True)
    rows = [{"id": k, "cat": "X", "name": k, "verdict": v, "detail": ""} for k, v in verdicts.items()]
    payload = {
        "at": at, "model": model, "uid": 1000,
        "ruleset": {"version": "1.0.0", "fingerprint": fp} if fp else {},
        "raw": {"S_ANDROID_ID": aid},
        "rows": rows,
    }
    json.dump(payload, open(os.path.join(d, "score-zero.json"), "w"))
    return d


try:
    # 1) 同指纹 + 一条判据抖动
    d1 = make_run("r1", {"I01": "HIT", "K01": "MISS"})
    d2 = make_run("r2", {"I01": "MISS", "K01": "MISS"}, at="2026-01-01T00:01:00")
    runs = stability.collect([d1, d2])
    groups, excluded = stability.group_runs(runs)
    res = stability.analyze(groups)
    check("同指纹归为一组", len(res) == 1 and res[0]["runs"] == 2, f"groups={len(res)}")
    check("检出抖动判据 I01", list(res[0]["flaky"]) == ["I01"], f"flaky={res[0]['flaky']}")
    check("K01 判为稳定", res[0]["checks"].get("K01") is True, str(res[0]["checks"]))
    check("CLI 退出码=1（有抖动）", stability.main([d1, d2, "--quiet"]) == 1)

    # 2) 同指纹且完全一致 → 无抖动
    d3 = make_run("r3", {"I01": "HIT", "K01": "MISS"})
    d4 = make_run("r4", {"I01": "HIT", "K01": "MISS"}, at="2026-01-01T00:02:00")
    groups, _ = stability.group_runs(stability.collect([d3, d4]))
    check("一致运行无抖动", stability.analyze(groups)[0]["flaky"] == {})
    check("CLI 退出码=0（无抖动）", stability.main([d3, d4, "--quiet"]) == 0)

    # 3) 不同指纹必须分组，不能混算
    d5 = make_run("r5", {"I01": "HIT"}, fp="fp-bbb")
    groups, _ = stability.group_runs(stability.collect([d3, d4, d5]))
    check("不同指纹分为两组", len(groups) == 2, f"groups={len(groups)}")

    # 4) 无指纹的历史运行被排除
    d6 = make_run("r6", {"I01": "HIT", "K01": "HIT"}, fp=None)
    groups, excluded = stability.group_runs(stability.collect([d3, d4, d6]))
    check("无指纹运行被排除", len(excluded) == 1 and len(groups) == 1,
          f"excluded={len(excluded)} groups={len(groups)}")

    # 5) 单次运行不足以判断 → 退出码 2
    d7 = make_run("r7", {"I01": "HIT"})
    check("单次运行退出码=2", stability.main([d7, "--quiet"]) == 2)

    # 6) 报告包含抖动表格
    groups, _ = stability.group_runs(stability.collect([d1, d2]))
    md = stability.render(stability.analyze(groups))
    check("报告含抖动判据行", "`I01`" in md and "抖动 1 条" in md, md[:200])
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] stability.py 契约测试通过")
