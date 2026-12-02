#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成工程工具索引（docs/tooling-index.md）

从 scripts/*.py 的模块 docstring 提取一句话用途，避免手工维护清单漂移。
测试：tests/tooling_index_test.py 会重新生成并比对，禁止手改索引。
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "tooling-index.md")

HEADER = """# 工程工具索引

> 本文件由 `scripts/gen_tooling_index.py` 生成，请勿手改；改脚本 docstring 后重新生成。
> 校验：`tests/tooling_index_test.py`

| 脚本 | 用途 |
|---|---|
"""


def summary(path):
    text = open(path, encoding="utf-8").read()
    m = re.match(r'#!/usr/bin/env python3\n# -\*- coding: utf-8 -\*-\n"""(.+?)(?:\n\n|\n""")', text, re.S)
    if not m:
        m = re.match(r'"""(.+?)(?:\n\n|\n""")', text, re.S)
    if not m:
        return "（缺少 docstring）"
    first = m.group(1).strip().splitlines()[0].strip()
    return first.rstrip("。")


def build():
    rows = []
    for f in sorted(glob.glob(os.path.join(ROOT, "scripts", "*.py"))):
        name = os.path.basename(f)
        if name.startswith("_"):
            continue
        rows.append(f"| `scripts/{name}` | {summary(f)} |")
    return HEADER + "\n".join(rows) + "\n"


def main():
    text = build()
    if "--check" in sys.argv:
        current = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if current != text:
            print("[FAIL] docs/tooling-index.md 与脚本 docstring 不一致，请运行 "
                  "python3 scripts/gen_tooling_index.py")
            return 1
        print("[PASS] 工具索引与脚本一致")
        return 0
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"written: {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
