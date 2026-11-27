#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""样本隐私校验：样本与入库证据中出现的敏感字段值必须都在已审核清单里

样本是合成/脱敏数据，但一旦有人把真实设备 dump 直接提交，CI 应当拦住。
做法：维护 tests/fixtures_privacy_allowlist.txt（敏感 key=value 的已审核快照）。
新增的敏感值不在清单中 → 失败，需要人工确认是合成值后再更新清单。

用法：
  python3 tests/fixtures_check.py           # 校验
  python3 tests/fixtures_check.py --update  # 重新生成清单（改动需在 PR 中说明）
"""
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mask import is_sensitive  # noqa: E402

ALLOWLIST = os.path.join(ROOT, "tests/fixtures_privacy_allowlist.txt")
# 只覆盖人工维护的样本；docs/evidence/data 由 make_evidence 生成且已有
# evidence_check（哈希 + 数字复算）覆盖，避免每次重采证据都要改 allowlist
PATTERNS = ["tests/fixtures/*.txt", "tests/canary/*.txt"]


def collect():
    pairs = set()
    for pat in PATTERNS:
        for path in sorted(glob.glob(os.path.join(ROOT, pat))):
            rel = os.path.relpath(path, ROOT)
            for line in open(path, encoding="utf-8", errors="replace"):
                if "=" not in line:
                    continue
                k, v = line.rstrip("\r\n").split("=", 1)
                if is_sensitive(k.strip()):
                    pairs.add(f"{k.strip()}={v.strip()}\t{rel}")
    return pairs


def main():
    current = collect()
    if "--update" in sys.argv:
        body = "# 敏感字段已审核快照（合成或脱敏值）。新增条目必须在 PR 中说明来源。\n"
        body += "\n".join(sorted(current)) + "\n"
        open(ALLOWLIST, "w", encoding="utf-8").write(body)
        print(f"[OK] 已更新 {os.path.relpath(ALLOWLIST, ROOT)}（{len(current)} 条）")
        return 0

    if not os.path.exists(ALLOWLIST):
        print("[FAIL] 缺少 allowlist，先运行 --update 并人工确认")
        return 1
    approved = {l.rstrip("\r\n") for l in open(ALLOWLIST, encoding="utf-8")
                if l.strip() and not l.startswith("#")}
    new = sorted(current - approved)
    if new:
        print(f"[FAIL] {len(new)} 个敏感值不在已审核清单中：")
        for item in new[:10]:
            kv, src = item.split("\t")
            print(f"  {src}: {kv.split('=')[0]}=<已隐藏>")
        print("  如确认为合成值，运行 python3 tests/fixtures_check.py --update 并在 PR 中说明")
        return 1
    print(f"[PASS] 样本隐私校验通过（{len(current)} 条敏感值均已审核）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
