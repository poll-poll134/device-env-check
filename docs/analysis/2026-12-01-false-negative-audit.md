# 漏报面审计：未被判据使用但可分云机/真机的采集键（P1）

> 工具：`scripts/signal_gap_audit.py`（可重复执行，数字均可复算）。
> 样本：云机/容器 7 份（v1.16.0 证据 + fixtures），真机 PJA110 3 份（历史归档）。
> 目的：为"提高判别力/减少漏报"提供**候选清单**；本文件不新增判据，
> 新增判据需规则集版本升级 + 真机/云机双证据（见仓库流程）。

## 结论摘要

21 个采集键**未被任何判据使用**且在两类设备上取值可区分。按判别价值分三档：

### A 档：直接指向容器/云机特征（值得评估）

| 采集键 | 云机/容器 | 真机 | 说明 |
|---|---|---|---|
| `P_HAS_VENDING` | `true` | `false` | 云机镜像带 Google Play；真机该样本无 |
| `PH_SIM_STATE` | `5` | `1` | SIM 状态差异（5=READY / 1=ABSENT） |
| `S_BT_ADDRESS` | `02:00:00:00:00…`（伪造） | `ERR:SecurityException` | 云机给出占位蓝牙地址 |
| `BT_ADDRESS_API` / `BT_NAME_API` | 真实设备名（JBL/Sennheiser） | 权限拒绝 | 云机可读真实蓝牙名，真机零权限读不到 |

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

其中 `persist.radio.vsim.*` 系列已有 `G_persist_radio_vsim_dbg_*` 判据来源；
RIL 实现名 `vsim-ril` 由 **I06** 覆盖（本轮修正采集键表归类后确认，不再列为缺口）。

## 与现有判据的关系

- 已判据覆盖 `persist.radio.vsim.*`（I05/I07 等）、RIL 实现名 `vsim-ril`（**I06**，本轮修正归类）、
  `S_BT_NAME`（N02）等
- **未被覆盖**：`P_HAS_VENDING`、`PH_SIM_STATE`、`S_BT_ADDRESS`、`BT_ADDRESS_API`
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

1. 评估 2 个高置信判据：`S_BT_ADDRESS` 为占位地址（`02:00:00:00:00:00`）、`P_HAS_VENDING` 真假
   （RIL 实现名已由 I06 覆盖，不重复新增）
2. 需要先补真机样本（当前真机仅 3 份历史归档），否则无法验证误报面
3. 任何新增都伴随规则集版本升级（1.3.0 → 1.4.0）与双云机 + 真机证据

## 复现

```bash
python3 scripts/signal_gap_audit.py            # 打印候选清单
python3 scripts/signal_gap_audit.py --json /tmp/gaps.json
```

## 真机反例评估（A/B 档候选的误报面）

用归档真机样本（PJA110，1.5.0/1.6.0/脱敏 fixture，共 3 份）复核候选判据的误报风险：

| 候选键 | 真机实测 | 误报风险 | 结论 |
|---|---|---|---|
| `S_BT_ADDRESS` | `ERR:SecurityException`（权限拒绝） | **低**：真机给出真实 MAC 或 ERR，均非 `02:00:…` 占位 | **可进入判据设计**（HIT 条件应为"值等于占位地址"） |
| `BT_ADDRESS_API` / `BT_NAME_API` | `ERR:SecurityException`（需 BLUETOOTH_CONNECT） | 低（ERR 不命中） | 可选：与 S_BT_ADDRESS 同源，避免重复计数 |
| `P_HAS_VENDING` | `false`（国行无 Play） | **高**：海外真机/Pixel 通常为 `true`，会误报 | **不建议作为判据**（只能作画像字段） |
| `PH_SIM_STATE` | `1`（ABSENT） | **高**：真机插卡即为 `5`(READY)，与云机状态重叠 | **不建议单独成判据** |
| `F_THERMAL_TEMP` | `29787–33807`（可读） | 中：云机不可读，但部分真机内核也可能不可读 | 可作**辅助**信号，需更多真机样本 |
| `F_MEMTOTAL_KB` / `F_MOUNTS_TOTAL` / `F_PRIVAPP_COUNT` | 15.5GB / 215–217 / 25 | 高（机型差异） | 仅画像，不作判据 |

**结论**：A 档 4 个候选中，只有 `S_BT_ADDRESS` 在现有真机反例下具备低误报风险；
`P_HAS_VENDING` / `PH_SIM_STATE` 明确不适合作为风控判据（真实设备常见状态与"云机特征"重叠）。

### 真机样本限制

- 3 份样本均来自同一台 PJA110（历史归档），**不能代表全部真机**；
- 真机当前已重新在线（`ff2d98c8`，Android 16，探针已安装），但按既定约束
  「不碰一加真机控制链」，**未经确认不运行新采集**；
- 因此上述评估是"基于历史归档的下界估计"，正式立项仍需真机复测。
