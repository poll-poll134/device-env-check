# 客户 Redmi 容器：跨版本对照采集指引（#156）

> 目的：用**同一台容器实例**、同一权限设置，分别跑旧版（v1.7.5）与新版（v1.18.0）各 3 轮，
> 让我们能把 77 → 90.3 的变化逐项归因。
> 关键前提：**不要清空、重建或迁移容器**；两版必须跑在同一实例上。

## 1. 使用的正式发布包（已核对哈希/签名）

| 组 | APK | SHA-256 |
|---|---|---|
| A | [v1.7.5 release APK](https://github.com/poll-poll134/device-env-check/releases/download/v1.7.5/device-env-check-v1.7.5.apk) | `85fc35e4cf4cc56d07de7805d9d4fd7b15bd5dd7cde347267fce179f4a018b1e` |
| B | [v1.18.0 release APK](https://github.com/poll-poll134/device-env-check/releases/download/v1.18.0/device-env-check-v1.18.0.apk) | `6705b22f07a4c386bb5e0c059261830f571164217ef8acada16145c5ab7f5050` |

下载地址：GitHub Releases 对应 tag。可用仓库脚本本地复核：

```bash
python3 scripts/verify_release_assets.py --tag v1.7.5
python3 scripts/verify_release_assets.py --tag v1.18.0
```

## 2. 采集步骤

1. **先保存现有历史导出包**（如果容器里还有旧版本留下的导出文件），再继续。
2. 安装 **A 组（v1.7.5）**，按 App 默认流程运行：
   - 不额外授权任何权限（相机/定位/电话/蓝牙都保持默认）；
   - 不开启 `capabilities` / `runtime_integrity` 等可选开关；
   - 点「重新检测」→「导出交付包」，重复 3 轮；
   - 每轮文件命名为 `A1.zip`、`A2.zip`、`A3.zip`。
3. 在同一容器上**覆盖升级到 B 组（v1.18.0）**：
   - 同样默认流程、同样权限状态；
   - 同样 3 轮，命名为 `B1.zip`、`B2.zip`、`B3.zip`。
4. 期间保持系统、容器、网络配置不变；如果平台强制重建了容器，请在第 1 轮前告知我们。

> 注意：仓库里的 `run.sh` 会在零权限轮之后自动跑一次"相机真实性专轮"（会临时授予 CAMERA）。
> 客户现场请**只用 App 默认流程**，不要混入该专轮，避免口径不一致。

## 3. 提供什么

- 6 个导出 ZIP（每个含 `01-report.md` / `02-raw-data.txt` / `03-summary.txt`）；
- 每版的 APK 版本号（`03-summary.txt` 里有 `model/score/hit/scored`）；
- 如果某轮失败或重试过，请注明。

## 4. 我们拿到后会做什么

1. **环境身份核对**：`scripts/env_identity_diff.py` 对比 A/B 是否同一环境
   （相机 profile、振动器、feature、包集合、vSIM 属性等），避免把"环境变了"当成"版本差异"。
2. **四格矩阵**：A/B 输入 × v1.7.5/v1.18.0 评分实现，逐判据列出 verdict。
3. **三轮聚合**：区分稳定变化、输入变化、轮次抖动。
4. **结论**：哪些命中是"移出计分"（K04–K07）、哪些是采集/权限/环境、哪些无法归因。

## 5. 我们不会做的事

- 不会拿内部云机或 PJA110 的数据替代你的样本；
- 不会用当前规则集去"重算并解释"旧版本分数（旧实现按其自身分母与取整）；
- 不会在证据不足时给结论——缺什么会明确写"无法归因"。
