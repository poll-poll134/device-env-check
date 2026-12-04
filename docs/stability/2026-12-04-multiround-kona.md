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

两环境分数相同是**命中集合相同**的巧合，不代表设备等价；分数只在同规则集内可比。

## 4. 复现

```bash
./scripts/multiround.sh 192.168.128.151:1554 3 /tmp/mr-kona
python3 scripts/stability.py /tmp/mr-kona/round-*
python3 scripts/env_identity_diff.py /tmp/mr-kona/round-1/probe-zero.txt /tmp/mr-kona/round-3/probe-zero.txt
```
