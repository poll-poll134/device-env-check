# 云机三轮稳定性测量（2026-12-04）

> 目的：验证当前容器在**同一天内**是否稳定，并与 12-02 / 12-03 的跨日漂移区分。
> 设备：自有授权云机 3878（SM-A5360 / Android 14），零权限、App 默认流程。
> 探针：master 构建 v1.20.0；规则集 1.3.1 / `8a6f171513c2ed81`。

## 1. 每轮结果

| 轮 | 计分 | 命中 | 证据缺口 | 相对指数 |
|---|---|---|---|---|
| r1 | 31 | 5 | CAM01 | **83.9** |
| r2 | 31 | 5 | CAM01 | **83.9** |
| r3 | 31 | 5 | CAM01 | **83.9** |

`scripts/stability.py`：46 条判据，**抖动 0 条**，运行次数 3。

## 2. 环境身份

`env_identity_diff.py` 对比 r1 与 r3：**身份字段一致（同一环境）**。
说明当天三轮之间没有发生容器重建/注入配置变化。

## 3. 与跨日漂移的关系

- 12-02 → 12-03 的分数变化（8/74.2 → 5/83.9）已定位为**环境身份变化**
  （相机 profile、振动器、feature、NikGapps），不是抖动（见 `2026-12-03-cloud-container-drift-2.md`）。
- 12-04 三轮稳定在 83.9 → 当前实例在测量窗口内是稳定的。
- 因此"分数变了"必须先看身份字段，再看命中变化；`stability.py` 的抖动统计只回答"同一环境内是否稳定"。

## 4. 口径提醒

- 上表是**纯零权限**（`probe-zero.txt` 单独评分）。
- `run.sh` 的显示分数包含相机真实性专轮（本次为 80.6），两者差 1 个 `CAM01` 命中；
  引用时必须注明口径（见漂移文档 §6）。

## 5. 复现

```bash
./scripts/multiround.sh <ip:port> 3 /tmp/mr
python3 scripts/stability.py /tmp/mr/round-*        # 传轮次目录（不支持直接传根目录）
python3 scripts/env_identity_diff.py /tmp/mr/round-1/probe-zero.txt /tmp/mr/round-3/probe-zero.txt
```
