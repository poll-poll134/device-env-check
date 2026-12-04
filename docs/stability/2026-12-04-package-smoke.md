# 交付包冒烟（`package.sh --with-tooling`，2026-12-04）

> 目的：验证 `package.sh` 全链路（检测 → 报告 → 脱敏 → 工具包 → zip）以及新加的
> 模型预览/稳定性脚本在**解包后的工具包内**可用。
> 设备：自有授权云机 3878（SM-A5360 / Android 14），零权限 App 默认流程。

## 1. 产物

```bash
./package.sh <ip:port> --with-tooling
# ==> deliver-SM-A5360-20261204-135245.zip (1.6M)
```

目录结构（节选）：

```
deliver-…/
├── 00-README.md
├── 01-discrimination.md
├── 02-redblue-report.md
├── 03-raw-data.txt
├── data/{score.json, discriminate-full.md}
└── tooling/
    ├── run.sh / hunt.sh / score.py / report_doc.py / …
    ├── scripts/{score_model_preview.py, stability.py, signal_durability.py}
    ├── docs/{collect-key-map.json, rule-families.json}
    ├── baselines/real-PJA110.json
    └── probe.apk
```

## 2. 校验

| 检查 | 结果 |
|---|---|
| `deliver.py --check`（脱敏） | 通过（否则 package.sh 会拒绝打包） |
| 工具包 README 段 | 含 `run.sh/hunt.sh/score_model_preview/stability/baselines/probe.apk` |
| 解包后 `score.py` | 可运行（exit=1 表示有命中，属预期） |
| 解包后 `score_model_preview.py` | 可运行（当前指数 83.9） |
| 包体 | 1.6 MB（含 APK 与工具包） |

## 3. 结论

- 交付包在解包后**自包含**：不依赖原仓库即可重新评分、预览模型、做多轮稳定性分析；
- `rule-families.json` 已随包（预览需要的唯一数据依赖）；
- 工具包不携带需要 git 仓库/`docs/evidence` 的开发脚本（见 `tests/tooling_package_test.py`）。

## 4. 复现

```bash
./package.sh <ip:port> --with-tooling
unzip -q deliver-*.zip -d /tmp/pkg && cd /tmp/pkg/deliver-*/tooling
python3 score.py ../03-raw-data.txt --json /tmp/x.json
python3 scripts/score_model_preview.py ../03-raw-data.txt
```
