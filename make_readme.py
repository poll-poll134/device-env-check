#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_readme.py —— 为交付包生成 00-README.md
用法: python3 make_readme.py <包目录> <score.json>
"""
import json
import os
import sys
import time

pkg, score = sys.argv[1], sys.argv[2]
try:
    from score import load_result
    d = load_result(score)
except ValueError as e:
    print(e)
    sys.exit(2)
rows = d["rows"]
hits = [r for r in rows if r["verdict"] == "HIT"]
brand, model = d.get("brand") or "", d.get("model") or ""
title = model if model.lower().startswith(brand.lower()) else f"{brand} {model}"

L = []
a = L.append
a("# 交付包说明")
a("")
a("| 项 | 值 |")
a("|---|---|")
a(f"| 检测对象 | {title} |")
a(f"| 检测时间 | {time.strftime('%Y-%m-%d %H:%M')} |")
a(f"| 采集项 | {d.get('rows_total')} |")
a(f"| 命中项 | {len(hits)} |")
a(f"| 相对指数 | {d.get('score')} / 100 |")
a("")
a("## 文件索引")
a("")
a("| 文件 | 用途 |")
a("|---|---|")
a("| `01-discrimination.md` | 结论层：哪些问题需要处理、按什么优先级 |")
a("| `02-redblue-report.md` | 过程层：每一项怎么测的、实测值多少 |")
a("| `03-raw-data.txt` | 核对层：应用进程内的原始键值 |")
a("| `data/score.json` | 结构化结果，可用于比对或入库 |")
a("| `data/validate.log` | 报告一致性校验记录 |")
a("| `data/camera.txt` | 相机采集原始结果 |")
a("| `data/discriminate-full.md` | 判别力报告全文 |")
a("")
# 交付包里是否带工具包（package.sh --with-tooling）；有就要在说明里讲清楚怎么用
if os.path.isdir(os.path.join(pkg, "tooling")):
    a("## 工具包（tooling/）")
    a("")
    a("| 文件 | 用途 |")
    a("|---|---|")
    a("| `tooling/run.sh` | 一条命令重新检测（探针已放在默认路径） |")
    a("| `tooling/hunt.sh` | 检测 + 判别力 + 校验 |")
    a("| `tooling/score.py` 等 | 判据/报告/校验/分析脚本（自包含，无需原仓库） |")
    a("| `tooling/scripts/score_model_preview.py` | 模型离线预览（当前/区间/主题三视图） |")
    a("| `tooling/scripts/stability.py` | 多轮抖动分析 |")
    a("| `tooling/baselines/` | 真机基线，供判别力对照 |")
    a("| `tooling/probe.apk` | 探针 APK |")
    a("")
    a("用法：`cd tooling && ./run.sh --serial <设备序列号>`（设备已装探针时加 `--no-install`）。")
    a("可选诊断默认关闭：加 `--capabilities`（专项诊断）或 `--runtime-integrity`（运行时完整性，"
      "需探针 ≥ 1.20.0）。")
    a("")
    a("## 复核方式")
a("")
a("`01` 中每一条结论，都能在 `02` 找到对应的采集方式与实测值，再在 `03` 中找到原始键值。三层可逐级回溯。")
a("")
a("## 边界")
a("")
a("本检测仅覆盖设备侧、应用可读取的信号；不包含账号、网络信誉与用户行为维度，"
  "不构成对任何第三方平台风控结果的保证。检测结果仅对本次采集的这台设备、这个时刻有效。")

open(f"{pkg}/00-README.md", "w", encoding="utf-8").write("\n".join(L) + "\n")
print(f"README written")
