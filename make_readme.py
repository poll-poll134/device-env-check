#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_readme.py —— 为交付包生成 00-README.md
用法: python3 make_readme.py <包目录> <score.json>
"""
import json
import sys
import time

pkg, score = sys.argv[1], sys.argv[2]
d = json.load(open(score, encoding="utf-8"))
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
