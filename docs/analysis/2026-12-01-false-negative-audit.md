# 漏报面审计：未被判据使用但可分云机/真机的采集键（P1）

> 工具：`scripts/signal_gap_audit.py`（可重复执行，数字均可复算）。
> 样本：云机/容器 7 份（v1.16.0 证据 + fixtures），真机 PJA110 4 份（3 份历史归档 + 2026-12-02 v1.18.0 复测）。
> 目的：为"提高判别力/减少漏报"提供**候选清单**；本文件不新增判据，
> 新增判据需规则集版本升级 + 真机/云机双证据（见仓库流程）。

## 结论摘要

19 个采集键**未被任何判据使用**且在两类设备上取值可区分（已排除证据归档时的合成脱敏键）。按判别价值分三档：

### A 档：直接指向容器/云机特征（值得评估）

| 采集键 | 云机/容器 | 真机 | 说明 |
|---|---|---|---|
| `P_HAS_VENDING` | `true` | `false` | 云机镜像带 Google Play；真机该样本无 |
| `PH_SIM_STATE` | `5` | `1` | SIM 状态差异（5=READY / 1=ABSENT） |
| `BT_ADDRESS_API` / `BT_NAME_API` | 真实设备名/MAC（JBL/Sennheiser） | 权限拒绝 | 云机可读，真机零权限读不到；**只能说明可读性差异，不是云机特征** |

### B 档：镜像配置差异（需更多样本确认，可能是机型差异而非云机特征）

| 采集键 | 云机 | 真机 |
|---|---|---|
| `F_MEMTOTAL_KB` | 5.0–7.8 GB | 15.5 GB |
| `F_MOUNTS_TOTAL` | 88–101 | 215–217 |
| `F_PRIVAPP_COUNT` | 38 | 25 |
| `F_THERMAL_TEMP` | 读取失败 | 29787–33807 |
| `G_dalvik_vm_isa_arm_variant` | cortex-a76 | cortex-a75 |
| `G_persist_gpu_renderer` | Adreno/Mali 字符串 | ABSENT |

> B 档很可能只是"SoC/机型不同"，不能直接当云机信号使用；需更多真机样本对照。

### C 档：不可用于判据（隐私/敏感或口径已覆盖）

`PH_IMEI`、`PH_LINE_NUMBER`、`PH_SUBSCRIBER_ID`、`PH_NETWORK_TYPE`、`L_GPS_LAST`、
`L_NET_LAST`、`G_persist_radio_vsim_msisdn`、`S_DEVICE_NAME`（脱敏值）、`PH_OPERATOR`、`SYS_OS_VERSION`。

### 关于 `S_BT_ADDRESS`（Codex P2 修正）

审计初版把 `S_BT_ADDRESS` 列为 A 档候选（证据里显示 `02:00:00:00:00:01`）。
但该值来自 `scripts/make_evidence.py` 的 `SYNTH` 合成脱敏，**不是云机真实行为**：
云机原始探针实际返回真实形态 MAC（如 `00:1f:3c:…`）。已修正工具排除合成键，
该候选改为"未验证"，不得据此设计判据。

其中 `persist.radio.vsim.*` 系列已有 `G_persist_radio_vsim_dbg_*` 判据来源；
RIL 实现名 `vsim-ril` 由 **I06** 覆盖（本轮修正采集键表归类后确认，不再列为缺口）。

## 与现有判据的关系

- 已判据覆盖 `persist.radio.vsim.*`（I05/I07 等）、RIL 实现名 `vsim-ril`（**I06**，本轮修正归类）、
  `S_BT_NAME`（N02）等
- **未被覆盖**：`P_HAS_VENDING`、`PH_SIM_STATE`、`BT_ADDRESS_API`/`BT_NAME_API`（S_BT_ADDRESS 证据为合成值，不可用）
- 这批键的共同价值：都是**容器镜像特征**（Play 存在、SIM 状态、蓝牙地址占位），
  属于 P1 要求的"高判别力容器/虚拟化信号"

### 本轮修正（Codex P2 ×2）

1. **RIL 键归类错误**：采集键表生成器的 KEY_RE 不含连字符，导致 `G_gsm_version_ril-impl`
   被误标为 diagnostic，审计因此误报"未覆盖"。已修正正则并重新生成（judge 73→74），
   I06 现有判据被正确识别。
2. **错误信息归一化**：`ERR:...(PID 10106, UID 6742)` 里的 PID/UID 属安装级差异，
   直接比较会把"同一种权限拒绝"误判为设备差异。已归一到异常类型（`ERR:SecurityException`），
   候选数由 29 降为 21。

## 建议（需裁定，不在本轮实施）

1. 只有当拿到**未脱敏原始观测 + 真机反例**后，才评估任何候选判据；
   当前没有一项满足立项门槛（RIL 实现名已由 I06 覆盖；S_BT_ADDRESS 为合成值；P_HAS_VENDING/PH_SIM_STATE 误报风险高）
2. 真机样本仍少（当前 4 份、同一机型），需更多真机机型才能验证误报面
3. 任何新增都伴随规则集版本升级（1.3.0 → 1.4.0）与双云机 + 真机证据

## 复现

```bash
python3 scripts/signal_gap_audit.py            # 打印候选清单
python3 scripts/signal_gap_audit.py --json /tmp/gaps.json
```

## 真机反例评估（A/B 档候选的误报面）

用真机样本（PJA110：1.5.0/1.6.0/脱敏 fixture + 2026-12-02 v1.18.0 复测，共 4 份）复核候选判据的误报风险：

| 候选键 | 真机实测 | 误报风险 | 结论 |
|---|---|---|---|
| `BT_ADDRESS_API` / `BT_NAME_API` | `ERR:SecurityException`（需 BLUETOOTH_CONNECT） | 低（ERR 不命中） | 可选：与 S_BT_ADDRESS 同源，避免重复计数 |
| `P_HAS_VENDING` | `false`（国行无 Play） | **高**：海外真机/Pixel 通常为 `true`，会误报 | **不建议作为判据**（只能作画像字段） |
| `PH_SIM_STATE` | `1`（ABSENT） | **高**：真机插卡即为 `5`(READY)，与云机状态重叠 | **不建议单独成判据** |
| `F_THERMAL_TEMP` | `29787–33807`（可读） | 中：云机不可读，但部分真机内核也可能不可读 | 可作**辅助**信号，需更多真机样本 |
| `F_MEMTOTAL_KB` / `F_MOUNTS_TOTAL` / `F_PRIVAPP_COUNT` | 15.5GB / 215–217 / 25 | 高（机型差异） | 仅画像，不作判据 |

**结论**：A 档候选中没有一项可直接立项：
- `S_BT_ADDRESS` 的证据是脱敏合成产物，**不得当作云机信号**；
- `P_HAS_VENDING` / `PH_SIM_STATE` 的真机常见状态与云机重叠，误报风险高；
- `BT_ADDRESS_API` / `BT_NAME_API` 只反映"可读性随权限变化"，不是云机特征；
- `F_THERMAL_TEMP` 可作辅助信号，但需更多真机样本。

**要推进任何一项，前提都是：拿到未脱敏原始观测 + 真机复测，再按立项门槛评审。**

### 真机样本限制

- 样本均来自同一台 PJA110，**不能代表全部真机**；
- 2026-12-02 已获授权用正式 v1.18.0 在真机复测（3 轮 31/0/100.0，0 误报），
  原始实测确认：`S_BT_ADDRESS=ERR`（权限拒绝）、`P_HAS_VENDING=false`、`PH_SIM_STATE=1`、
  `F_THERMAL_TEMP` 可读（32212）——与历史归档一致；
- 结论仍为：候选判据需更多真机机型样本 + 未脱敏原始观测，当前不立项。
