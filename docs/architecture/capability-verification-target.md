# 目标架构与当前差距对照（Phase 0）

状态：设计草案（基于 v1.6.4 盘点）
关联：#88、#24

## 1. 目标数据流

```
采集（现有 kv） ──┬─→ 环境判据 evaluate() → HIT/MISS/INFO（不变）
                  │
                  └─→ 能力验证 CapabilityRunner → CapabilityResult[]
                                                  │
                                     ┌────────────┴────────────┐
                                     ↓                          ↓
                              报告「能力验证」独立分节     机器可读 capability JSON
```

原则：

1. **不新增与现有结果模型重复的状态体系**：能力状态是独立枚举，但复用同一证据/导出管线
2. **环境判据与能力结论不混算**：报告分节，分数不含能力项
3. **能力验证必须有时限与终态**：复用 `ProbeLifecycle` 的 generation + 看门狗语义
4. **未观测 ≠ 不通过**：`NOT_RUN` / `UNKNOWN` 与 `FAIL` 严格区分

## 2. 能力分层（每能力最多五层）

| 层 | 含义 | 判定方式 | 可能结果 |
|---|---|---|---|
| declared | 系统声明具备该能力 | Manifest/PackageManager/属性 | PASS / FAIL / NOT_APPLICABLE |
| discoverable | 能被枚举到 | 枚举 API | PASS / FAIL / UNKNOWN |
| callable | 能成功调用一次 | 打开/创建会话 | PASS / FAIL / NOT_RUN（权限） |
| exercised | 完成一次真实动作 | 采集样本/输出数据 | PASS / FAIL / UNKNOWN |
| sustained | 持续可用（时长/稳定性） | 固定窗口采样 | PASS / FAIL / NOT_RUN |

约束：
- 不是每个能力都需要全部层（如 Codec 可能只需 declared + callable）
- 每层结果必须带 `evidence`（数值/错误码/耗时）
- `INFO`（判据不下结论）与 `UNKNOWN`（能力未观测）不同，报告中分别出现

## 3. 组件对照

| 组件 | 当前 | 目标 | 动作 |
|---|---|---|---|
| 采集入口 | `MainActivity.run()` 162 keys | 保持，能力试点复用现有 keys | **复用** |
| 生命周期 | `ProbeLifecycle`（IDLE/RUNNING/终态） | 能力动作共用同一 generation 语义 | **复用** |
| 判据 | `score.py` 46 判据 + Kotlin 镜像 | 不动 | **复用** |
| 能力结果模型 | 无 | `CapabilityResult(capability, layer, status, evidence, elapsedMs, reason)` | **新增** |
| 能力执行器 | 相机/传感器 smoke 散落在 MainActivity | `CapabilityRunner`（可注册、可超时、可单测） | **改造** |
| 报告 | 单一「逐项检测说明」 | 增加「能力验证（不计分）」分节 | **修改** |
| 导出 | 3 文件 | 增加 `04-capability.json`（暂不产出）（可选，需确认兼容性） | **暂不做**（Phase 1 再定） |
| 机器可读矩阵 | 无 | `docs/architecture/capability-test-matrix.csv` | **新增（本 Phase）** |
| Python 侧 | 只有判据 | 能力结果消费/校验（读取能力 JSON） | **暂不做** |
| Play Integrity/硬件证明 | 无 | 明确不做 | **不做** |

## 4. 差距清单（可执行项）

| # | 差距 | 具体改动 | 成本 | 风险 |
|---|---|---|---|---|
| G1 | 能力状态无模型 | 新增 `CapabilityResult` + 枚举 | 低 | 若命名与判据混淆会误导用户 |
| G2 | smoke 散落在 Activity | 抽 `CapabilityRunner`，注册式 | 中 | 抽取时可能改变现有超时语义 |
| G3 | 无独立报告分节 | 报告加「能力验证（不计分）」 | 低 | 报告变长 |
| G4 | 无机器可读矩阵 | CSV/JSON 矩阵 + 校验测试 | 低 | 需与代码保持同步（加测试） |
| G5 | 无「未观测」表达 | 用 `NOT_RUN` + `reason` | 低 | 易被误读为失败，需文案约束 |

## 4.1 Phase 1 实现状态（v1.6.6 起）

已落地（代码 + 测试 + 报告分节），范围严格限制在 Sensor 的 declared/callable/exercised 三层：

| 组件 | 实现 | 位置 |
|---|---|---|
| 结果模型 | `CapabilityResult(capability, layer, status, evidence, reason, elapsedMs)` | `apk/src/com/dsh/probe/CapabilityResult.kt` |
| Sensor 评估 | 复用现有 `M_SENSOR_NOISE`，零新增采集 | `apk/src/com/dsh/probe/SensorCapability.kt` |
| 报告 | 独立「能力验证（不计分）」分节 | `apk/src/com/dsh/probe/ReportContent.kt` |
| 首页 | 仅 FAIL 时提示「能力异常 N 项」，UNKNOWN/NOT_APPLICABLE 不提示 | `apk/src/com/dsh/probe/UiSummary.kt` |
| 测试 | 18 项状态语义断言（含 0 样本 / 无传感器 / 未采集 / 采集错误 / 注册失败） | `apk/test/com/dsh/probe/CapabilityTest.kt` |

状态语义（与目标一致）：

- `FAIL`：观测到不可用（如 0 样本、registerListener 返回 false、采集异常）
- `UNKNOWN`：未观测到（未采集 / 采集错误后无法判断 / 样本不足）
- `NOT_APPLICABLE`：该环境无此能力（无传感器）
- `PASS`：该层验证成功

真实样本对照（同一实现）：

| 样本 | declared | callable | exercised |
|---|---|---|---|
| 云机 A53 | PASS | PASS | PASS（accel 4 样本 / gyro 5 样本） |
| 真机 PJA110（v1.6.0 零权限时点） | PASS | PASS | **FAIL（0 样本）** |
| 最小样本（4 字段） | NOT_APPLICABLE | UNKNOWN | UNKNOWN |

> 真机 exercised=FAIL 表示「当时没有采到样本」，不是设备能力结论；需在授权/前台操作后复测。

## 4.2 Phase 2 实现状态（v1.7.4 起）

相机能力验证已落地（`apk/src/com/dsh/probe/CameraCapability.kt`），4 层：
declared / discoverable / callable / exercised。

| 轮次 | callable | exercised | 说明 |
|---|---|---|---|
| 零权限 | `NOT_RUN(permission_denied)` | `NOT_RUN(permission_denied)` | 无权限 ≠ 无能力 |
| 授权 | `PASS` | `PASS`（含 frames/bytes/identical/lum_std） | 云机假相机仍 PASS，假帧由 CAM01 判定 |

回归：`apk/test/com/dsh/probe/CameraCapabilityTest.kt`（20 项）；
设备证据：`docs/evidence/2026-11-30-v174-{3878,3718}-{zero,granted}.md`。

## 4.3 sustained 层实现（v1.7.5 起，Sensor）

- 采集侧新增 `accel_hz` / `gyro_hz`：由回调时间戳计算实测采样率（请求 20ms ≈ 50Hz）
- 判定：≥25Hz `PASS`；有数据但偏低 `UNKNOWN(rate_below_requested)`；
  0Hz `FAIL(no_callback_rate)`；无速率数据 `UNKNOWN(rate_not_collected)`
- 云机合成传感器实测 2.0Hz → `UNKNOWN`（不武断判不可用）
- 门槛 25Hz 为首版经验值，需真机数据校准（真机当前无速率样本）

## 4.4 camera sustained 实现（v1.8.0 起）

- 采集 `CAM_BURST`（3 秒窗口最多 6 帧，独立键，不改 `CAM_FRAMES`/`CAM01`）
- 判定：n ≥ 4 且 span ≥ 1000ms → `PASS`；不足 `UNKNOWN(burst_insufficient)`；
  零帧/打开失败 `FAIL(burst_failed)`；零权限 `NOT_RUN`；无相机 `NOT_APPLICABLE`
- 云机实测（授权轮）：`n=6 span≈2000ms identical_pairs=3/5` → `sustained=PASS`，
  同时 `CAM01` 仍判假帧 —— **同一次采集里"能出帧"与"帧可信"分开结论**
- 关键实现约束（Codex P2）：sustained 必须独立评估，不能被 `CAM_FRAMES` 的早退分支丢弃

## 4.5 能力清单总览（当前实现，按能力×层）

下表是**代码事实**（`SensorCapability.kt` / `CameraCapability.kt` / `CodecAudioCapability.kt` /
`GraphicsCapability.kt`），与 `docs/architecture/capability-test-matrix.csv` 由 CI 门禁交叉校验。

| 能力 | declared | discoverable | callable | exercised | sustained |
|---|---|---|---|---|---|
| `sensor.accel` / `sensor.gyro` | ✅ | — | ✅ | ✅ | ✅ |
| `camera` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `codec.avc.decode` / `codec.hevc.decode` / `codec.av1.decode` | ✅ | — | ✅ | ✅ | — |
| `codec.avc.encode` / `codec.hevc.encode` | ✅ | — | ✅ | ✅ | — |
| `audio.output` | ✅ | — | ✅ | ✅ | — |
| `graphics.egl` | ✅ | — | ✅ | ✅ | — |

共 **10 个能力实体、34 个能力层结论**。每一层的判定语义：

- `declared`：系统声明存在（枚举/属性/版本可读）
- `discoverable`：可枚举出具体条目（仅相机使用）
- `callable`：能实例化/建立（创建解码器、建 EGL 上下文、创建 AudioTrack）
- `exercised`：完成一次真实动作（连拍出帧 / configure / 离屏渲染读回 / 播放头推进）
- `sustained`：时间窗内持续满足（采样率 / 3 秒多帧）

失败语义统一为：`FAIL`（观测到不可用）≠ `UNKNOWN`（未观测）≠ `NOT_RUN`（无权限未执行）
≠ `NOT_APPLICABLE`（无此能力）。

**已明确不做**（避免把未验证包装成已验证）：

| 能力 | 原因 |
|---|---|
| `camera` 以外的媒体输入（录音） | 需 `RECORD_AUDIO`，违反零权限基线原则 |
| Vulkan / shader 编译 | 采集窗口与失败面过大，收益/成本不划算 |
| Play Integrity / Key Attestation / DRM | 无法在普通 App 进程内验证，不做 |
| 振动 | 需 `VIBRATE` 权限，为单项能力扩大权限面不值得 |

## 5. Phase 1 试点建议（结论）

**推荐先做 Sensor**，理由（与 Camera 对比见下表）：

| 维度 | Sensor | Camera |
|---|---|---|
| 现有实现 | `sensorNoise()` 2s 固定窗口 | `cameraFrames()` 两帧 + session |
| 权限 | 无需 | 需 CAMERA（零权限基线不可用） |
| 超时/回收 | 固定 sleep，无长尾 | 多级 latch，已处理但复杂 |
| 云机表现 | 可观测（合成传感器有噪声/无噪声） | 多为 `ERR:SecurityException` 或无相机 |
| 信息价值 | 中（合成传感器可识别） | 高（假相机是最强云机信号） |
| 实现成本 | 低 | 中 |

**建议**：Phase 1 先做 **Sensor 的 exercised 层**（把现有 `M_SENSOR_NOISE` 提升为
`CapabilityResult`，含 accel/gyro 样本数、标准差、采样间隔、耗时），
Camera 作为 Phase 2，先在**授权轮**（`--granted`）验证 callable/exercised，
零权限轮记录 `NOT_RUN(reason=permission_denied)`。

## 6. 验收定义（试点）

- 输入：现有 kv（不新增采集）；真机样本当前 `accel_n=0`（v1.6.0 零权限时点），
  故真机侧只能记 `UNKNOWN`，不得表述为已验证
- 执行：≤3s，必在 `PROBE_DEADLINE_MS` 内返回
- 输出：`CapabilityResult(capability="sensor.accel", layer="exercised", status=..., evidence={samples,std,intervalMs}, elapsedMs)`
- 失败路径：无传感器 → `NOT_APPLICABLE`；注册失败 → `FAIL(reason=register_failed)`；样本不足 → `UNKNOWN`
- 报告：独立分节，标注「不计分」
- 测试：JVM 单测（合成输入）+ 云机实跑证据
