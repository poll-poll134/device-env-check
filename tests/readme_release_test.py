#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""README 发布信息一致性（#69）

背景：README 的「最新正式版本」曾被批量哈希替换脚本覆盖成旧版本号 + 新哈希，
宣称的版本与实际发布完全对不上，且没有门禁能发现。

校验：
1. README 声明的最新版本 == docs/releases/ 中语义版本最大的那个
2. README 的 APK SHA-256 == 该版本 evidence manifest 中的 apk_sha256
3. 该版本存在发布记录文档
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
REL_DIR = os.path.join(ROOT, "docs/releases")
EV_DIR = os.path.join(ROOT, "docs/evidence")

fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def ver_key(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


all_versions = [f[:-3] for f in os.listdir(REL_DIR)
                if re.match(r"^v\d+\.\d+\.\d+\.md$", f)]
check("存在发布记录", bool(all_versions), str(all_versions[:3]))


def published(v):
    """发布记录里显式标注「已发布」才算正式版本（待发布不得被当成最新发布）。"""
    text = open(os.path.join(REL_DIR, v + ".md"), encoding="utf-8").read()
    return "状态：已发布" in text


versions = [v for v in all_versions if published(v)]
check("存在已发布版本记录", bool(versions), str(all_versions[:3]))
pending = sorted(set(all_versions) - set(versions), key=ver_key)
if pending:
    print(f"  INFO  未发布版本（不参与最新版本判定）：{', '.join(pending)}")
latest = max(versions, key=ver_key)

text = open(README, encoding="utf-8").read()
head = text[text.find("## 最新正式版本"):text.find("## 产品长期方向")]
m = re.search(r"\*\*(v\d+\.\d+\.\d+)\*\*", head)
check("README 声明了最新版本", bool(m), head[:120])
declared = m.group(1) if m else "?"

check(f"README 版本 == 仓库最新发布（{latest}）", declared == latest,
      f"README={declared} 实际最新={latest}")

manifest = os.path.join(EV_DIR, f"{latest}-manifest.json")
check("最新版本有产物清单", os.path.exists(manifest), manifest)
apk_sha = None
if os.path.exists(manifest):
    apk_sha = json.load(open(manifest, encoding="utf-8")).get("apk_sha256")

declared_sha = re.search(r"APK SHA-256：`([0-9a-f]{64})`", head)
check("README 声明了 APK SHA-256", bool(declared_sha), head[:160])
if apk_sha and declared_sha:
    check("README 哈希 == 最新版本产物清单哈希",
          declared_sha.group(1) == apk_sha,
          f"README={declared_sha.group(1)[:16]} 清单={apk_sha[:16]}")

for sec in ("## 支持范围与已验证设备", "## 已知限制", "## 非目标"):
    check(f"README 含 {sec[3:]} 段", sec in text)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] README 发布信息一致")
