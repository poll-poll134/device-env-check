# 现有采集与验证资产盘点（Phase 0）

状态：盘点完成（基于 v1.6.4，master `1ae0fa6`）
关联：#88（Phase 0）、#24（父路线）
方法：结论逐条指向代码位置、证据文件或标注「推断」。

## 1. 采集实现（Android 侧）

### 1.1 总体结构

| 项 | 事实 | 位置 |
|---|---|---|
| 采集入口 | 单个 `Map<String,String>` 键值流，统一 `safe(key, supplier)` | `apk/src/com/dsh/probe/MainActivity.java`（`run()`） |
| 采集键数量 | **162** 个 `safe(...)` + 13 个直接 `kv(...)` | 同上 |
| 执行线程 | 单后台线程 `probe-run`；相机/传感器各自启 `HandlerThread` | `beginProbe()`、`cameraFrames()`、`sensorNoise()` |
| 看门狗 | 25s 强制 `TIMEOUT` 终态（v1.6.3 起不可复活） | `PROBE_DEADLINE_MS=25000`、`apk/src/com/dsh/probe/ProbeLifecycle.kt` |
| 结果模型 | `kv` → `Scorer.score()` → `Scorer.Result(items)` | `apk/src/com/dsh/probe/Scorer.kt` |
| 报告路径 | 同一份 `kv` + `Result` 渲染 Markdown + 原始数据 + 摘要 | `apk/src/com/dsh/probe/ReportContent.kt` 与 `apk/src/com/dsh/probe/Report.kt` |
| 双实现 | Kotlin `apk/src/com/dsh/probe/Scorer.kt`（App）与 Python `score.py`（CLI）同判据；`tests/parity.sh` 对拍 | `tests/parity.sh` |

### 1.2 能力相关采集 keys（按能力分类）

| 能力 | 现有 keys | 覆盖面 |
|---|---|---|
| Camera | `CAM_COUNT`、`CAM_IDS`、`CAM_FRAMES` | 枚举 + 静态能力 + 两帧连拍（v1.6.0 起） |
| Sensor | `M_SENSOR_NOISE`、`FP_*`（部分） | 加速度计/陀螺仪 2s 采样方差 |
| Audio | `FP_AUDIO` | 仅指纹式属性串 |
| Codec | `FP_CODECS` | 仅 codec 计数/摘要 |
| GPU | `FP_GPU`、`G_RENDERER`（属性） | 名称级 |
| Display | `D_NAME`、`D_MODE`、`D_MODES`、`D_SIZE`、`D_HDR`、`D_IDENTIFICATION` | 枚举 + 当前模式 |
| Network | `N_*`（17 个：接口、MAC、IPv6、链路地址等） | 静态信息为主 |
| Lifecycle | `T_ELAPSED_MS`、`T_UPTIME_MS`、`K03` | 仅时长对比 |

> 注：能力键与「环境判据键」共用同一 kv 通道；能力项目前**没有独立的状态枚举**
> （见第 3 节，本阶段不建议新增体系，复用现有 INFO/HIT/MISS + 说明文字）。

## 2. 判据（Python 侧，46 项）

| 分类 | 数量 | 含义 |
|---|---|---|
| I（身份/构建） | 11 | 属性与构建字段一致性 |
| K（容器/命名空间） | 9 | lxcfs、cgroup、时钟、uname |
| H（硬件档案） | 9 | CPU 拓扑、显示、相机、传感器、GPU |
| S（系统完整性） | 8 | root/Frida/模拟器属性/包数量 |
| N（网络） | 3 | 接口、MAC、蓝牙名 |
| A（设备证明） | 2 | KeyStore 证明、Widevine |
| R（区域） | 2 | SIM/时区/语言 |
| B（行为） | 2 | 传感器噪声、相机帧差异 |

- **能力相关判据**：`H03`（相机分辨率）、`B01`（传感器噪声）、`CAM01`（相机帧）、`H02/H04/H05/H06/H07/H09`（硬件档案）、`R01`（DRM）
- 判据输出 `HIT/MISS/INFO` 表示「环境异常/未命中/不下结论」，**不是**功能能力 PASS/FAIL

## 3. 历史证据盘点（区分来源）

| 来源 | 文件 | 性质 |
|---|---|---|
| 真机 | `docs/evidence/2026-11-27-real-pja110.md` | OnePlus PJA110，Android 16，物理设备 |
| 云机 | `docs/evidence/2026-11-27-cloud-a5360.md`、`2026-11-30-v16*`（a53/3718/3878/redmi） | RK3588S + LXC，伪装 SM-A5360 / Redmi K30 |
| 合成 fixture | `tests/fixtures/probe-*.txt`（8 个） | 单测与 parity 用，非真实设备结论 |
| 基线 | `baselines/real-PJA110.json` | 真机字段基线与容差 |

边界说明：
- 云机的 `CAM01`、`R01`、`K08` 等多为权限拒绝或容器不可读 → 只能证明「该环境不可观测」
- 真机 PJA110 证据为 v1.6.0 时点，v1.6.2+ 未复测（所有者要求不操作真机链）
- 合成 fixture 不能用于任何「机型兼容性」结论

## 4. 权限与可观测边界

| 权限 | 用途 | 现状 |
|---|---|---|
| `CAMERA` | 两帧连拍（`CAM_FRAMES`） | 默认零权限 → `ERR:SecurityException` |
| `READ_PHONE_STATE` / `READ_PHONE_NUMBERS` | 运营商/SIM 信息 | 默认零权限 → `ERR` |
| `ACCESS_FINE/COARSE_LOCATION` | 位置与 GNSS | 默认零权限 → `ERR` |
| `BLUETOOTH_CONNECT` | 蓝牙名/设备 | 默认零权限 → `ERR` |

- App **不主动申请**运行时权限（源码无 `requestPermissions`），零权限是交付基线
- adb 授权路径仅用于 `run.sh --granted` 对照轮
- **普通 App 无法可靠验证**：硬件真实性（TEE 证明）、DRM 实际解码、真实摄像头光学特性、屏幕物理尺寸

## 5. 成本与风险（基于现有实现）

| 能力 | 采集耗时 | 权限侵入 | 失败回收 | 设备差异 |
|---|---|---|---|---|
| Camera | ~0.5–4s（两帧 + session） | 需 CAMERA | 已有多级超时与 `ERR:` 语义 | 云机无相机/伪相机 |
| Sensor | 固定 2s | 无需权限 | 已固定时长，无长尾 | 云机合成传感器 |
| Audio/Codec | <100ms | 无需权限 | 属性读取，失败即 `ERR` | 云机多为桩实现 |
| Display | <100ms | 无需权限 | 同上 | 分辨率/刷新率差异大 |
| Network | <100ms | 无需（部分需 WIFI_STATE） | 同上 | 容器网络差异大 |

## 6. 与目标架构的差距（摘要）

见 `docs/architecture/capability-verification-target.md` 的组件对照，核心差距：

1. **状态词汇**：现有只有判据 HIT/MISS/INFO；能力验证需要 declared/discoverable/callable/exercised/sustained
2. **证据粒度**：能力验证需要「动作 + 结果 + 时间戳」，现在是单值字符串
3. **可重复性**：传感器/相机已有固定时长 smoke，但未作为独立回归项
4. **报告呈现**：能力结果需要与「环境异常」分节，避免混算

## 7. 结论

- 现有采集已覆盖 Camera/Sensor/Audio/Codec/GPU/Display/Network/Lifecycle 的**字段级**信息
- 真正缺少的是「分层的功能验证动作」与「独立于判据的能力结果模型」
- Phase 1 试点应从**已有 smoke 实现、失败可回收、无需新权限**的能力开始：Sensor 成本最低，Camera 信息价值最高（详见试点建议）
