# QTI Kona 容器三轮稳定性（2026-12-04）

> 目的：验证探针在 **Android 10 容器**上的同日稳定性（此前稳定性数据来自 Android 14 云机）。
> 设备：QTI Kona 容器 `192.168.128.151:1554`（Android 10，userdebug，root ADB）
> 探针：v1.20.0 正式资产（`22e002a8…`，构建 commit `79a8003`）
> 规则集：1.3.1 / `8a6f171513c2ed81`

## 1. 结果

| 轮 | 计分 | 命中 | 相对指数 |
|---|---|---|---|
| r1 | 31 | 5 | **83.9** |
| r2 | 31 | 5 | **83.9** |
| r3 | 31 | 5 | **83.9** |

`scripts/stability.py`：46 条判据，**抖动 0 条**，运行次数 3。

## 2. 环境身份

`env_identity_diff.py` r1 vs r3：**身份字段一致（同一环境）**。

## 3. 与其它环境对照

| 环境 | Android | 同日三轮 | 抖动 |
|---|---|---|---|
| 云机 3878（SM-A5360） | 14 | 83.9 / 83.9 / 83.9 | 0 |
| Kona 容器 | 10 | 83.9 / 83.9 / 83.9 | 0 |

两环境同为 83.9 只是**命中数相同**的巧合，命中集合完全不同：

- Kona（Android 10）：`CAM01`、`H03`、`H07`、`H09`、`K02`
- 云机 3878（Android 14）：`H01`、`I03`、`N02`、`N03`、`RG01`

因此不能据此认为设备等价；分数只在同规则集内比较，具体差异必须看命中项。
（复算：两样本分别 `python3 score.py <probe>`，取 verdict=HIT 且属于计分集合的 ID。）

## 4. 复现

```bash
./scripts/multiround.sh 192.168.128.151:1554 3 /tmp/mr-kona
python3 scripts/stability.py /tmp/mr-kona/round-*
python3 scripts/env_identity_diff.py /tmp/mr-kona/round-1/probe-zero.txt /tmp/mr-kona/round-3/probe-zero.txt
```
