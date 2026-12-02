# 云容器环境漂移记录（2026-12-02）

> 结论：两台授权云机被重建/重置后，vSIM 与 RK3588 伪环境属性消失。评分与判定**仍然确定性**，
> 但命中数相应下降。这是**环境漂移**，不是 APK/规则/权限基线回归。

## 1. 观测

| 设备 | 12-01（v1.18.0 证据） | 12-02（最新 Release 复测） |
|---|---|---|
| 3878 | 计分 31 / 命中 14 / 指数 54.8 | 计分 31 / **命中 8 / 指数 74.2** |
| 3718 | 计分 31 / 命中 13 / 指数 58.1 | 计分 31 / **命中 7 / 指数 77.4** |

- 两轮重复运行，`03-summary.txt` 逐字节一致（确定性未变）
- 分母仍为 **31**（规则集 1.3.1 固定分母生效）
- 证据缺口仍为 `CAM01`（零权限相机）

## 2. 差异明细（12-01 → 12-02）

**命中变化 6 项（HIT → MISS）**：`I04`、`I05`、`I06`、`I07`、`I10`、`H06`

对应采集值变化（与 12-01 存档逐键比对，`scripts/score_attribution.py`）：

| 采集键 | 12-01 | 12-02 |
|---|---|---|
| `G_VSIM_PROP_COUNT` | 75 | **0** |
| `G_gsm_version_ril-impl` | `vsim-ril 1.0` | `Samsung RIL v5.0` |
| `G_ro_product_ota_host` | `192.168.1.1:8888` | ABSENT |
| `G_persist_sys_fake_sensor` | `0` | ABSENT |
| `G_persist_radio_vsim_dbg_imei/imsi/iccid/msisdn` | 合成/可读 | ABSENT |
| `P_FEATURES` 中 `rockchip.software.display` | true | **false** |
| `T_UPTIME_MS` | ~41 分钟 | ~81 分钟（近期重启） |

设备侧 `adb shell getprop` 独立复核一致：两机 vsim 属性 0 行、RIL=Samsung RIL v5.0。

## 3. 解读

- 容器**被重建/重置**：vSIM 栈与 RK3588 伪环境属性未被重新注入，RIL 恢复为 Samsung 原生实现
- 判据行为正确：证据不存在时不再命中（不是漏报，也不是脚本/签名/权限问题）
- 旧证据（`docs/evidence/2026-12-01-v1180-*`）仍有效，但其分数**不可在当前容器复现**
- 当前容器状态已归档：`docs/evidence/2026-12-02-v1180-cloud-3878-1202.md`、`...-3718-1202.md`
- 若要复现 12-01 的 54.8 / 58.1，需要平台侧恢复容器的 vSIM/RK 伪环境后重测

## 4. 影响与处理

1. **趋势/基线**：能力趋势与覆盖率按规则指纹分组，不受影响；但"设备×分数"对照需按日期区分
2. **发布记录**：v1.18.0 发布记录里的云机分数是 12-01 环境下的实测，仍准确；不改写
3. **候选判据**：`I05/I06/I07` 的 vsim 信号依赖平台伪环境存在与否，属"环境可消失信号"；
   这进一步说明不应把单一伪环境信号当作长期稳定判据
4. **下一步**：等待平台恢复容器伪环境，或接受当前"干净容器"基线（74.2 / 77.4）作为新对照；
   两者都需要重新记录证据

## 5. 复现

```bash
# 当前容器（干净环境）
python3 score.py /tmp/verify-3878-probe.txt   # 需要先按 README 复测流程抓取探针
python3 scripts/score_attribution.py \
  docs/evidence/data/v1180-3878-default-probe.txt /tmp/verify-3878-probe.txt \
  --label-old 12-01 --label-new 12-02
```
