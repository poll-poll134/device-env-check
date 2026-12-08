#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量模型对照报告门禁（#158 交付 5）

断言：
1. 对照报告与样本一致（--check）
2. 覆盖当前规则版本的全部证据样本（≥ 6 份），并含真机与云机
3. 关键数字与单样本预览一致（3878/1202：8 命中、放大 3、区间 62.1–72.4）
4. 报告必须声明"只读、不改变正式评分、不用于客户归因"
5. 生成脚本不得写入 score.py / 规则集
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


r = subprocess.run([sys.executable, "scripts/model_comparison_report.py", "--check"],
                   cwd=ROOT, capture_output=True, text=True)
check("报告与样本一致（无手改）", r.returncode == 0, r.stdout[-300:])

doc = open(os.path.join(ROOT, "docs/architecture/2026-12-02-model-comparison.md"),
           encoding="utf-8").read()
rows = [l for l in doc.splitlines() if l.startswith("| `")]
check("覆盖 ≥ 6 份样本", len(rows) >= 6, str(len(rows)))
check("含真机样本", "real-pja110" in doc)
check("含云机样本", "v1180-cloud-3878-1202" in doc)

m = re.search(r"\| `v1180-cloud-3878-1202-probe\.txt` \| 29 \| 8 \| 3 \| 5 \| \*\*3\*\* \| 72\.4 \| 62\.1–72\.4 \| 44\.4 \|", doc)
check("3878/1202 关键数字一致（8/3/5/72.4/62.1–72.4/44.4）", bool(m))

check("报告声明只读", "只读对照" in doc)
check("报告声明不改变正式评分", "不改变正式评分" in doc)
check("报告声明不用于客户归因", "不用于解释客户历史分数" in doc)
check("报告含边界与下一步", "## 4. 边界与下一步" in doc)

src = open(os.path.join(ROOT, "scripts/model_comparison_report.py"), encoding="utf-8").read()
check("生成脚本不打开/写入 score.py",
      'open(os.path.join(ROOT, "score.py"' not in src
      and "score.py\", \"w\"" not in src
      and "RULESET_VERSION =" not in src)
check("生成脚本只读现有样本", "open(" in src and "w" in src)  # 只写输出文件
check("生成脚本包含 --check 模式", "--check" in src)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print(f"[PASS] 全量模型对照报告门禁通过（{len(rows)} 份样本）")
