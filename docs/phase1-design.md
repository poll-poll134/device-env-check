# Phase 1 设计：统一结果模型与能力验证

> 对应 Issue #24。本文件只定义 Phase 1 的范围、模型、映射与批次计划；
> 不包含 Phase 2/3 的运行时质量与矩阵化内容。

## 1. 产品边界

本仓输出**两条互不替代的结论链**：

| 结论链 | 回答的问题 | 计分 |
|---|---|---|
| 环境画像 / 一致性检测 | 设备对 App 暴露的身份、硬件、系统、网络、权限是否自洽 | 有（仅经真机基线验证的判据） |
| 功能能力 / 兼容性验证 | 声明的能力是否真实可用，典型操作是否成功 | 无（另一张能力矩阵） |

硬约束：

- 环境异常**不自动等于**功能失败；功能不可用**不自动等于**云机。
- 无法从普通 App 进程验证的能力，标 `UNKNOWN` 或 `NOT_APPLICABLE`，不得伪装成已通过。
- 不承诺绕过 Play Integrity、硬件 Key Attestation、DRM 或任何服务端认证。
- 缺失/权限拒绝**不作为矛盾证据**，只作为证据缺口。

## 2. 统一测试结果模型

每个测试点输出一条记录（JSON 可序列化），环境判据与功能测试共用同一外壳、不同 `signal_kind`。

```json
{
  "test_id": "CAM_OPEN",
  "category": "capability/camera",
  "test_version": 1,
  "purpose": "声明的相机是否真的能打开并出帧",
  "method": "Camera2 open + acquire 2 frames",
  "applicable": true,
  "status": "PASS",
  "permission_state": "granted",
  "sources": [
    {"name": "PackageManager.hasSystemFeature", "value": "camera=2", "status": "OK"},
    {"name": "CameraManager.getCameraIdList", "value": "0,1", "status": "OK"},
    {"name": "Camera2.onImageAvailable", "value": "2 frames, bytes 399768/399768", "status": "OK"}
  ],
  "evidence": {"frames": 2, "identical": false, "lum_std": 0.00, "open_ms": 320},
  "duration_ms": 1820,
  "timeout_ms": 5000,
  "failure_stage": null,
  "error_code": null,
  "signal_kind": "capability",
  "device_profile": {
    "android": "14", "sdk": 34, "soc_claimed": "Exynos 1280",
    "soc_observed": "universal8825", "kernel": "6.1.115",
    "vendor": "samsung", "probe_version": "1.5.0", "ruleset": "1.1.0"
  }
}
```

### 状态枚举

| status | 含义 | 是否计入环境评分 |
|---|---|---|
| `PASS` | 测试执行完成且符合预期 | 环境判据：未命中；能力测试：能力可用 |
| `FAIL` | 测试执行完成且不符合预期 | 环境判据：命中；能力测试：能力异常 |
| `UNKNOWN` | 采集失败/权限不足/证据不足，无法判定 | **不计** |
| `NOT_APPLICABLE` | 设备本不具备该能力（如无 NFC） | **不计** |
| `NOT_RUN` | 未执行（超时、前置条件不满足） | **不计** |

`signal_kind` 取值：`environment`（参与环境评分）、`capability`（只进能力矩阵）、`both`（同一证据两用，但分数只算环境侧）、`neither`（诊断信息）。

### 与旧模型的关系

现有 `HIT/MISS/INFO` 保留给红蓝判据，作为环境判据的**展示层**：

- `HIT` ↔ `FAIL(signal_kind=environment)`
- `MISS` ↔ `PASS(signal_kind=environment)`
- `INFO` ↔ `UNKNOWN` 或 `NOT_APPLICABLE`

迁移期两套并存，`score.py` 输出新增 `tests[]` 数组，旧 `rows[]` 保留兼容，直至 Phase 2。

## 3. 设备画像

每次运行生成一份 `device_profile`，写入 score JSON 并随报告归档：

- 身份：manufacturer/brand/model/device/product/board/hardware/fingerprint/soc
- 系统：android/sdk/build_id/tags/security_patch/kernel（如可读）
- 运行面：ABI 列表、SELinux、uid、页大小
- 采集面：probe_version、ruleset version+fingerprint、采集时间
- 能力面：相机/传感器/编解码/GL 的声明摘要（详细证据留在 tests[]）

画像只描述“看到了什么”，不做判定。

## 4. 身份多观察面一致性（Phase 1 核心）

同一字段从多个来源读取，**冲突才追责，缺失只记录**：

| 字段 | 来源 |
|---|---|
| 机型/品牌 | `Build.*`、`ro.product.*`、`ro.build.fingerprint` 解析 |
| SoC | `Build.SOC_MODEL`、`ro.board.platform`、`ro.soc.*`、CPU part 拓扑 |
| 显示 | `Display` API、`WindowMetrics`、`persist.sys.display.*`、framebuffer 实际尺寸 |
| 内核 | `uname()` 原生调用、`/proc/version`（若可读） |
| ABI | `Build.SUPPORTED_ABIS`、`getauxval`/原生、`/proc/cpuinfo` |

输出 `source_matrix[field][source] = {value, status}`，并对每个字段给出：

- `consistent`：所有可用来源一致
- `conflict`：至少两个可用来源矛盾（列出冲突链）
- `insufficient`：可用来源 < 2

只有 `conflict` 才产生环境判据命中；`insufficient` 不计。

## 5. 能力验证 smoke tests（Phase 1）

每项都按「声明 → 可发现 → 可调用 → 实际完成」四层记录：

| 能力 | 声明 | 可发现 | 可调用 | 实际完成 |
|---|---|---|---|---|
| Camera | hasSystemFeature / 数量 | getIdList / characteristics | open / createCaptureSession | 连续 2 帧，字节与亮度变化 |
| Sensor | getSensorList | 类型/vendor/version/wakeup | registerListener | 采样数/时间戳单调性/抖动 |
| Codec | media_codec 列表 | 硬件加速标识 | createDecoderByType | 短片段编解码成功与耗时 |
| GPU | GL renderer/version | GL 扩展与常量 | EGL 初始化 / 离屏渲染 | 像素哈希 + caps 哈希 |

失败时必须区分：`无权限` / `不支持` / `被占用` / `打开失败` / `出帧超时` / `内容异常`。
这些失败原因写入 `failure_stage`，不能一律记为 FAIL。

## 6. 网络 / SIM / 权限的适用性

- 权限状态单独记录（`granted/denied/not_declared/restricted`），权限拒绝对应 `UNKNOWN`。
- 无 SIM、飞行模式、无网络 → 对应测试 `NOT_APPLICABLE`，**不得**判为矛盾。
- 区域：SIM 国家、网络国家、Locale、时区**分别记录**；不再用简单国家-时区映射直接判异常（RG01 改造）。

## 7. 现有 46 项 → 新功能域映射

处置口径：**保留**（语义清晰、有判别力）、**降级**（保留但不计分/低置信）、**合并**（与其他项重叠）、**改造**（并入能力 smoke 或多来源矩阵）、**移除**（无判别力）。

统计：

| 处置 | 数量 |
|---|---|
| 保留 | 27 |
| 降级 | 8 |
| 改造 | 8 |
| 合并 | 1 |
| 移除 | 1 |

<details>
<summary>完整映射表（46 行）</summary>

| ID | 原类别 | 检测点 | 新功能域 | 处置 | 说明 |
|---|---|---|---|---|---|
| `K01` | 容器 / 命名空间 | lxcfs 挂载对 App 可见 | 环境画像/容器 | 保留 | lxcfs 挂载是强信号 |
| `K02` | 容器 / 命名空间 | cgroup 暴露 systemd 宿主机 | 环境画像/容器 | 保留 | cgroup systemd 暴露宿主 |
| `K03` | 容器 / 命名空间 | 累计深度睡眠时长（elapsedRealtime - uptimeMillis，仅记录） | 环境信号/低置信 | 降级 | 深度睡眠差值非时钟异常，仅记录 |
| `K04` | 容器 / 命名空间 | /proc/device-tree 对 App 可读 | 环境画像/容器 | 保留 | device-tree 可读性 |
| `K05` | 容器 / 命名空间 | /proc/version 对 App 可读 | 环境画像/容器 | 保留 | /proc/version 可读性 |
| `K06` | 容器 / 命名空间 | /dev 目录可枚举 | 环境画像/容器 | 保留 | /dev 枚举范围 |
| `K07` | 容器 / 命名空间 | /proc/bus/input/devices 可读 | 环境画像/容器 | 保留 | input devices 可读性 |
| `K08` | 容器 / 命名空间 | /sys/class/thermal 可读 | 环境信号/低置信 | 降级 | thermal 可读性取决于厂商策略 |
| `K09` | 容器 / 命名空间 | uname() 系统调用暴露宿主内核与主机名 | 环境画像/容器 | 保留 | uname 暴露宿主内核 |
| `I01` | 身份 / 属性 | fingerprint 版本与 RELEASE 不符 | 环境画像/身份 | 保留 | 指纹内部自洽 |
| `I02` | 身份 / 属性 | Build.DISPLAY 带 test-keys 但 TAGS=release-keys | 环境画像/身份 | 保留 | test-keys 与 TAGS 矛盾 |
| `I03` | 身份 / 属性 | 安全补丁晚于构建日期 | 环境画像/身份 | 保留 | 补丁晚于构建 |
| `I04` | 身份 / 属性 | OTA 指向内网地址 | 环境画像/身份 | 保留 | OTA 指向内网 |
| `I05` | 身份 / 属性 | 虚拟 SIM 属性泄漏（vsim） | 环境画像/身份 | 保留 | vsim 属性泄漏 |
| `I06` | 身份 / 属性 | RIL 实现名自带 vsim | 环境画像/身份 | 保留 | RIL 名自带 vsim |
| `I07` | 身份 / 属性 | App 可直接读到 vsim IMEI | 环境画像/身份 | 保留 | vsim IMEI 可读 |
| `I08` | 身份 / 属性 | board.platform 与 SOC_MODEL 不属于同一代 | 环境画像/身份 | 合并 | 与 H01 重叠，并入 SoC 一致性矩阵 |
| `I09` | 身份 / 属性 | first_api_level 被改成 34 | 环境信号/低置信 | 降级 | 新机型同样为 34 |
| `I10` | 身份 / 属性 | 存在名为 fake_sensor 的属性 | 环境画像/身份 | 保留 | fake_sensor 属性 |
| `I11` | 身份 / 属性 | display 属性与 framebuffer 分辨率矛盾 | 环境画像/显示 | 改造 | 改为多来源显示一致性矩阵 |
| `H01` | 硬件档案 | CPU 拓扑与宣称 SoC 不符 | 环境画像/身份 | 保留 | CPU 拓扑 vs 宣称 SoC（查表） |
| `H02` | 硬件档案 | 显示设备名为通用中文串 | 环境信号/低置信 | 移除 | 真机同值，无判别力 |
| `H03` | 硬件档案 | 所有相机分辨率都低于 2MP | 能力验证/相机 | 改造 | 并入相机能力 smoke（声明 vs 实际） |
| `H04` | 硬件档案 | 传感器列表存在重复项 | 能力验证/传感器 | 改造 | 并入传感器声明一致性 |
| `H05` | 硬件档案 | 无马达但宣称有指纹/NFC | 能力验证/外设 | 改造 | 改为振动/指纹声明 vs 可调用 |
| `H06` | 硬件档案 | 厂商私有 feature 泄漏（rockchip=true） | 环境画像/身份 | 保留 | 厂商私有 feature |
| `H07` | 硬件档案 | GL 渲染器厂商与 SoC 厂商不一致 | 能力验证/GPU | 改造 | 并入 GPU 能力 + 身份一致性 |
| `R01` | 硬件档案 | Widevine 声称支持但实为不可用 | 未分类 | 待定 |  |
| `B01` | 行为层 | 传感器吞吐/方差不像真实 MEMS | 能力验证/传感器 | 降级 | 采样不稳定，已 INFO |
| `H09` | 硬件档案 | 传感器 vendor 全部相同（非真实器件型号） | 能力验证/传感器 | 改造 | 并入传感器 vendor 一致性 |
| `CAM01` | 行为层 | 相机两帧字节相同 / 画面纯色（假相机） | 能力验证/相机 | 改造 | 升级为出帧/超时/帧变化 smoke |
| `RG01` | 区域一致性 | SIM 国家与系统时区不符 | 环境画像/区域 | 改造 | 多来源记录，不做简单国家映射 |
| `RG02` | 区域一致性 | 语言区域与系统时区不符 | 环境信号/低置信 | 降级 | 中英混用属常见 |
| `ATT01` | 设备证明 | KeyStore 证明缺失或非硬件级 | 环境画像/证明 | 保留 | 证明链存在性 |
| `ATT02` | 设备证明 | 证明链签发者非可信硬件根 | 环境信号/低置信 | 降级 | 编码无法可靠解析 |
| `SI01` | 系统 / 软件栈 | 构建为 test-keys | 环境画像/完整性 | 保留 | test-keys 构建 |
| `SI02` | 系统 / 软件栈 | 本机 Frida 端口开放 | 环境画像/完整性 | 保留 | Frida 端口 |
| `SI03` | 系统 / 软件栈 | 可见 hook / 多开相关包 | 环境画像/完整性 | 保留 | hook/多开包 |
| `SI04` | 系统 / 软件栈 | 存在模拟器相关属性 | 环境画像/完整性 | 保留 | 模拟器属性 |
| `N01` | 网络 / 外设 | wlan0 使用容器私网地址 | 环境信号/网络 | 降级 | 真机也可能私网 |
| `N02` | 网络 / 外设 | 蓝牙名是耳机型号 | 环境画像/外设 | 保留 | 蓝牙名异常 |
| `N03` | 网络 / 外设 | 系统包可见 Launcher3（非厂商桌面） | 环境画像/镜像 | 保留 | Launcher3 残留 |
| `S01` | 系统 / 软件栈 | NikGapps 刷机痕迹 | 环境画像/镜像 | 保留 | NikGapps 痕迹 |
| `S02` | 系统 / 软件栈 | su 二进制对 App 可见 | 环境画像/完整性 | 保留 | su 可见 |
| `S03` | 系统 / 软件栈 | 云机控制端 App 可见 | 环境画像/镜像 | 保留 | 云机控制端可见 |
| `S04` | 系统 / 软件栈 | 系统包数量远低于目标机型 | 环境信号/镜像 | 降级 | 包可见性受限 |

</details>

### 需要重点处理的判据

- **I08 ↔ H01**：都表达“宣称 SoC 与实际不符”，I08 无对照表、H01 有查表。Phase 1 合并为 `IDENT_SOC_MATRIX`，I08 降级为矩阵中的一个来源。
- **H02**：真机与云机取值相同，无判别力 → 移除。
- **H03/H04/H05/H07/H09**：当前是“读特征值猜真假”，改为“声明 vs 实际能力”的分层结论，原判据保留为其中一层。
- **CAM01**：从“两帧字节比较”升级为完整相机 smoke，字节比较只作为最后一层。
- **I11**：单点比较改为显示多来源矩阵。
- **RG01**：简单国家-时区映射容易误伤（跨境卡/漫游），改为多来源记录 + 冲突才提示。

## 8. 实施批次

小批次推进，每批独立可验收，不一次性堆完。

### B0 前置修复（必须先做）

对应 Issue #18–#23，这些是正确性问题，会污染 Phase 1 的结论：

| Issue | 修复内容 |
|---|---|
| #18 | Gate 的 procfs 读取改为读到 EOF（`File.length()` 对 procfs 返回 0），并加重试与上限 |
| #19 | 规则指纹纳入辅助函数与全局常量；并校验输入 score JSON 自身的指纹 |
| #20 | 脱敏 `tail=0` 修复、两端一致；补 OAID/序列号等字段 |
| #21 | CI 增加 Gate 自测；脱敏检查覆盖真实 JSON 与 App 导出路径 |
| #22 | release 构建不再依赖本机 debug keystore；校验器与构建器统一 Build Tools 探测 |
| #23 | 补真实设备复测记录（一加 + 云机），带 commit SHA 与原始数据摘要 |

验收：CI 全绿且上述每项的回归测试能在失败时准确定位。

### B1 结果模型与画像

- `score.py` 输出 `tests[]` + `device_profile`，旧 `rows[]` 保留。
- `report_doc.py` 分两段：环境判据 / 能力矩阵，互不污染。
- 旧判据全部映射到 `tests[]`，`signal_kind=environment`。

验收：同一份样本生成的报告中，环境段与能力段条目数可对上；`validate.py` 校验两段不重叠。

### B2 身份多观察面矩阵

- 采集层新增 Build/props/native/display 四类来源。
- 输出 `source_matrix` 与 `consistent/conflict/insufficient`。
- 合并 I08 → 矩阵来源；I11 改造为显示矩阵。

验收：真机样本 `conflict=0`；构造样本能稳定复现特定字段冲突。

### B3 能力 smoke（Camera / Sensor / Codec / GPU）

- 四类能力按四层状态采集，失败原因分层。
- 能力结论只进能力矩阵，不影响环境分数。

验收：无权限样本 → `UNKNOWN`；无相机设备 → `NOT_APPLICABLE`；真机全部 `PASS`；云机可稳定复现相机/传感器异常。

### B4 网络 / SIM / 权限适用性

- SIM/网络/区域多来源记录与 `NOT_APPLICABLE` 处理。
- RG01 改造为冲突提示，不再单点判异常。

验收：无 SIM、飞行模式、双卡、代理场景各有样本。

### B5 判据清理

- 按映射表执行：移除 H02、合并 I08、降级 8 项、改造 8 项。
- 规则版本升到 2.0，基线需重采（旧基线归档）。

验收：判据总数与映射表一致；重采基线后真机误报仍为 0。

## 9. 本阶段不做

- 不增加几十条静态字符串判据。
- 不把弱信号（私网 IP、包数量、时区）升级为硬指标。
- 不以环境分数代替兼容性结论。
- 不做通用 UI 自动化或性能实验室。
- 不宣称能从 App 侧证明硬件真实性。

## 10. 成本与维护

- B1/B2 改动集中在 `score.py` / `report_doc.py` / 探针采集，复用现有规则版本与校验体系。
- B3 新增能力测试模块，独立于判据，失败不影响环境评分。
- 不引入新语言或框架；Kotlin/Python 双实现一致性仍由 `tests/parity.sh` 守护。
