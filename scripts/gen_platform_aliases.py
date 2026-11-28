#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 docs/platform-aliases.json：平台别名表（实现常量的文档镜像）

来源：score.PLATFORM_ALIASES（运行时判定用该常量；本文件用于文档与评审）
用法:
    python3 scripts/gen_platform_aliases.py           # 写入
    python3 scripts/gen_platform_aliases.py --check   # 校验是否最新
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "docs/platform-aliases.json")


def build():
    import score
    groups = {canon: sorted(aliases) for canon, aliases in sorted(score.PLATFORM_ALIASES.items())}
    return {
        "说明": "平台别名组：同组值视为同一平台；未在组内出现的新平台按未收录处理（insufficient/alias_unknown）",
        "version": 1,
        "groups": groups,
        "release_sdk": dict(sorted(score.RELEASE_SDK.items())),
    }


def main():
    text = json.dumps(build(), ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        cur = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if cur != text:
            print("[FAIL] docs/platform-aliases.json 过期，请运行 python3 scripts/gen_platform_aliases.py")
            return 1
        print(f"[PASS] platform-aliases.json 最新（{len(json.loads(text)['groups'])} 组）")
        return 0
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"written: docs/platform-aliases.json（{len(json.loads(text)['groups'])} 组）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
