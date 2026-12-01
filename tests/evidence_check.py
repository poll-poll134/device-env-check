#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据完整性校验：文档记录与入库原始数据、git 历史必须一致"""
import glob
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0
def _known_fingerprints():
    """读取 docs/ruleset-history.json，返回 {fingerprint: version}。"""
    import json
    path = os.path.join(ROOT, "docs", "ruleset-history.json")
    try:
        data = json.load(open(path, encoding="utf-8"))
    except Exception:
        return {}
    return {r["fingerprint"]: r["version"] for r in data.get("rulesets", [])}


docs = sorted(glob.glob(os.path.join(ROOT, "docs/evidence/*.md")))
if not docs:
    print("[FAIL] 没有任何证据文档")
    sys.exit(1)

for p in docs:
    text = open(p, encoding="utf-8").read()
    name = os.path.basename(p)

    # 1) 原始数据文件必须存在且 SHA-256 与记录一致
    m = re.search(r"入库副本：`docs/evidence/data/([^`]+)`", text)
    h = re.search(r"入库副本：`docs/evidence/data/[^`]+`\n- 大小：\d+ 字节\n- SHA-256：`([0-9a-f]{64})`", text)
    if not m or not h:
        print(f"  [FAIL] {name}: 缺少原始数据记录")
        fails += 1
        continue
    data_path = os.path.join(ROOT, "docs/evidence/data", m.group(1))
    if not os.path.exists(data_path):
        print(f"  [FAIL] {name}: 数据文件缺失 {m.group(1)}")
        fails += 1
        continue
    actual = hashlib.sha256(open(data_path, "rb").read()).hexdigest()
    if actual != h.group(1):
        print(f"  [FAIL] {name}: SHA-256 不符（记录 {h.group(1)[:16]}，实际 {actual[:16]}）")
        fails += 1

    # 2) commit 必须存在于当前仓库历史
    c = re.search(r"代码 commit \| `([0-9a-f]{6,40})`", text)
    if not c:
        print(f"  [FAIL] {name}: 缺少 commit")
        fails += 1
    else:
        sha = c.group(1)
        r = subprocess.run(["git", "cat-file", "-e", sha], cwd=ROOT, capture_output=True)
        if r.returncode != 0:
            print(f"  [FAIL] {name}: commit {sha} 对象不存在")
            fails += 1
        else:
            # 仅"对象存在"不够：squash/rebase 合并后对象可能残留但不可达，
            # 因此要求它是当前 HEAD 的祖先
            anc = subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"],
                                 cwd=ROOT, capture_output=True)
            if anc.returncode != 0:
                print(f"  [FAIL] {name}: commit {sha} 不是当前提交的祖先"
                      f"（squash/rebase 合并会导致证据不可追溯）")
                fails += 1

    # 3) 正式证据必须从 clean tree 构建（#33）
    if "| 工作树 | clean |" not in text:
        print(f"  [FAIL] {name}: 非 clean tree 构建，不能作为正式证据")
        fails += 1

    # 4) 数字必须能由入库原始数据复算（#41）
    try:
        sys.path.insert(0, ROOT)
        import score as _score
        np = re.search(r"采集 (\d+) 项 / 计分 (\d+) / 命中 (\d+) / 相对指数 ([\d.]+)", text)
        fp = re.search(r"规则集 \| [\d.]+ / `([0-9a-f]+)`", text)
        if np and fp and fp.group(1) == _score.ruleset_fingerprint():
            kv = _score.parse(data_path)
            rows = _score.evaluate(kv)
            # 规则集 1.3.0+：固定分母（scored_ids），与产品口径一致
            ids = set(_score.scored_ids()) if hasattr(_score, "scored_ids") else set()
            if ids:
                scored = [r for r in rows if r[0] in ids]
            else:
                scored = [r for r in rows if r[3] in ("HIT", "MISS")]
            hit = sum(1 for r in scored if r[3] == "HIT")
            exp = round((len(scored) - hit) / len(scored) * 100, 1) if scored else 0.0
            got = (int(np.group(1)), int(np.group(2)), int(np.group(3)), float(np.group(4)))
            want = (len(rows), len(scored), hit, exp)
            if got != want:
                print(f"  [FAIL] {name}: 数字不可复算 记录{got} 复算{want}")
                fails += 1
        elif fp and fp.group(1) == _score.ruleset_fingerprint():
            # 指纹一致却解析不到数字，说明证据格式变了，不能静默放过（#40）
            print(f"  [FAIL] {name}: 无法从证据文档解析结果数字")
            fails += 1
        elif fp:
            # 证据必须与当前规则版本一致：规则变了而证据没重生成 = 证据失效（#57）
            # 历史证据按其采集时的规则版本记录，不因后续规则升级而失效（#49）；
            # 但必须是 docs/ruleset-history.json 中登记过的版本，未知指纹仍然失败。
            known = _known_fingerprints()
            if fp.group(1) in known:
                print(f"  INFO  {name}: 证据规则指纹采集于历史规则 {known[fp.group(1)]}"
                      f"（当前 {_score.RULESET_VERSION}），按历史记录保留")
            else:
                print(f"  [FAIL] {name}: 未知规则指纹 {fp.group(1)}（当前 "
                      f"{_score.ruleset_fingerprint()}）")
                fails += 1
        else:
            print(f"  [FAIL] {name}: 未找到规则指纹，无法确认证据有效性")
            fails += 1

    except Exception as e:
        print(f"  [FAIL] {name}: 复算异常 {e}")
        fails += 1

    # 5) 关键字段齐备
    for field in ("APK SHA-256", "探针版本", "规则集", "相对指数", "源码 diff 摘要"):
        if field not in text:
            print(f"  [FAIL] {name}: 缺少字段 {field}")
            fails += 1

# 4) 验收文档引用的构建 commit 必须与证据一致
#    只对 B0 批次证据做该校验：后续阶段（B1+）的证据不要求出现在 b0-acceptance.md 中，
#    否则每加一份新阶段证据都要改 B0 验收文档（未来耦合）。历史文档无批次字段 → 视为 B0。
acc = os.path.join(ROOT, "docs/b0-acceptance.md")
if os.path.exists(acc) and len(docs) > 0:
    ev_commits = set()
    for p in docs:
        t = open(p, encoding="utf-8").read()
        bm = re.search(r"验收批次 \| (\w+) \|", t)
        batch = bm.group(1) if bm else "B0"
        if batch != "B0":
            continue
        m = re.search(r"代码 commit \| `([0-9a-f]{6,40})`", t)
        if m:
            ev_commits.add(m.group(1))
    acc_text = open(acc, encoding="utf-8").read()
    missing = [c for c in ev_commits if c not in acc_text]
    if missing:
        print(f"  [FAIL] b0-acceptance.md 未引用证据的构建 commit: {', '.join(sorted(missing))}")
        fails += 1

if fails:
    print(f"[FAIL] {fails} 项证据问题")
    sys.exit(1)
print(f"[PASS] {len(docs)} 份证据完整（哈希、commit、字段）")


# 5) 验收文档中引用的每个提交都必须存在，且是当前 HEAD 的祖先
#    （防止历史被改写后"修过了"的声明无法追溯；规则指纹不是提交，需排除）
_acc_path = os.path.join(ROOT, "docs/b0-acceptance.md")
if os.path.exists(_acc_path):
    _acc = open(_acc_path, encoding="utf-8").read()
    try:
        sys.path.insert(0, ROOT)
        import score as _sc
        _fp = _sc.ruleset_fingerprint()
    except Exception:
        _fp = ""
    _tokens = sorted(set(re.findall(r"`([0-9a-f]{6,40})`", _acc)))
    _bad = []
    _checked = 0
    for _c in _tokens:
        if _fp and (_fp.startswith(_c) or _c.startswith(_fp[:8])):
            continue  # 规则指纹，不是提交
        _checked += 1
        if subprocess.run(["git", "cat-file", "-e", _c], cwd=ROOT,
                          capture_output=True).returncode != 0:
            _bad.append((_c, "对象不存在"))
            continue
        if subprocess.run(["git", "merge-base", "--is-ancestor", _c, "HEAD"], cwd=ROOT,
                          capture_output=True).returncode != 0:
            _bad.append((_c, "不是当前 HEAD 的祖先"))
    if _bad:
        print(f"  [FAIL] 验收文档引用的提交不可追溯: {_bad}")
        fails += 1
    else:
        print(f"  PASS  验收文档引用的 {_checked} 个提交均可追溯")
