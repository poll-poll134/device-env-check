# Phase 1 设计：先把测试体系做可信

> 对应 Issue #24（已按评审意见修订）。
> 本版**移除了原 Phase 1 中的 Camera/Sensor/Codec/GPU 能力测试**，改为在测试体系可信之后再评估。
> 修订理由见第 8 节。

## 0. 目标定位

要建的是一套**能发现工程问题**的工程工具，不是一套"看起来检测项很多"的工具。

因此 Phase 1 的验收标准不是"新增了多少检测点"，而是：

- 每一条结论都能追溯到原始证据；
- 同一份输入，两套实现给出同一结论；
- 规则一改，旧结论自动失效而不是悄悄沿用；
- 交付物默认不含明文标识；
- 真实设备上跑得出、跑得稳、失败能定位到阶段。

**检测项数量不是 KPI。**

## 1. 产品边界

本仓输出两条互不替代的结论链：

| 结论链 | 回答的问题 | 计分 |
|---|---|---|
| 环境画像 / 一致性检测 | 设备对 App 暴露的身份、硬件、系统、网络、权限是否自洽 | 有（仅经真机基线验证的判据） |
| 功能能力 / 兼容性验证 | 声明的能力是否真实可用 | 无（Phase 1 不建设，见第 8 节） |

硬约束：

- 环境异常不自动等于功能失败；功能不可用不自动等于云机。
- 缺失与权限拒绝只作为证据缺口，**不得**当作矛盾证据。
- 不承诺绕过 Play Integrity、硬件 Key Attestation、DRM 或任何服务端认证。

## 2. 统一测试结果模型

每个测试点输出一条记录，环境判据与（未来的）功能测试共用同一外壳。

```json
{
  "test_id": "I05",
  "category": "environment/identity",
  "test_version": 1,
  "signal_kind": "environment",
  "status": "FAIL",
  "permission_state": "granted",
  "sources": [{"name": "getprop 扫描", "value": "count=75", "status": "OK"}],
  "evidence": {"count": 75},
  "duration_ms": null,
  "failure_stage": null,
  "error_code": null
}
```

### 状态枚举

| status | 含义 | 是否计入环境评分 |
|---|---|---|
| `PASS` | 执行完成且符合预期 | 未命中 |
| `FAIL` | 执行完成且不符合预期 | 命中 |
| `UNKNOWN` | 采集失败/权限不足/证据不足 | 不计 |
| `NOT_APPLICABLE` | 设备本不具备该能力 | 不计 |
| `NOT_RUN` | 未执行 | 不计 |

`signal_kind`：`environment` / `capability` / `both` / `neither`。Phase 1 只产出 `environment` 与 `neither`。

### 与旧模型的关系

`HIT/MISS/INFO` 保留为展示层：`HIT↔FAIL`、`MISS↔PASS`、**`INFO↔UNKNOWN`**。

`INFO` 一律映射为 `UNKNOWN`，具体原因由 `info_reason` 区分（见下节）。
**`INFO` 不得映射为 `NOT_APPLICABLE`**——后者只表示设备不具备该能力，
判断依据是设备能力事实，不是判据的判别力强弱。

### INFO 的语义细分

`INFO` 不再是一个笼统状态，按**原因码**区分（写入 `docs/check-mapping.json` 的 `info_reason`）：

| 原因码 | 含义 | 运行时显示 |
|---|---|---|
| `non_discriminative` | 真机同样出现，无判别力 | `UNKNOWN`（保留实测值） |
| `insufficient_evidence` | 现有手段无法判定 | `UNKNOWN` |
| `legacy_downgraded` | 语义被纠正/降级 | `UNKNOWN` |
| `permission_denied` | 权限不足 | `UNKNOWN` |

**`NOT_APPLICABLE` 只用于设备确实不具备该能力或前置条件不成立**（例如设备无相机时的 `CAM01`），
不得用于弱信号。已移除的判据（`H02`）不参与运行状态映射。

因此：`N01`（私网地址）、`S04`（包数量）属于 `non_discriminative`，运行时仍照常判定，
只是不计入环境评分，**不是** `NOT_APPLICABLE`。

## 3. 设备画像

每次运行生成 `device_profile`，写入 score JSON：

- 身份：manufacturer/brand/model/device/product/board/hardware/fingerprint/soc
- 系统：android/sdk/build_id/tags/security_patch
- 运行面：ABI、SELinux、uid
- 采集面：probe_version、ruleset version+fingerprint、采集时间

画像只描述"看到了什么"，不做判定。

## 4. 身份多观察面一致性（Phase 1 核心之一）

同一字段跨来源读取，**冲突才追责，缺失只记录**：

| 字段 | 来源 |
|---|---|
| 机型/品牌 | `Build.*`、`ro.product.*`、fingerprint 解析 |
| SoC | `Build.SOC_MODEL`、`ro.board.platform`、`ro.soc.*`、CPU part 拓扑 |
| 显示 | `Display` API、`WindowMetrics`、`persist.sys.display.*` |
| 内核 | `uname()` 原生、`/proc/version`（若可读） |
| ABI | `Build.SUPPORTED_ABIS`、原生、`/proc/cpuinfo` |

输出 `source_matrix[field][source] = {value, status}`，每个字段给出：

- `consistent`：所有可用来源一致
- `conflict`：至少两个可用来源矛盾（列出冲突链）
- `insufficient`：可用来源 < 2

只有 `conflict` 命中判据；`insufficient` 记为 `UNKNOWN`。

这是"发现工程问题"最直接的形态：**能指出是哪两个来源、各自报了什么，而不是给一个 HIT。**

## 5. 测试体系可信度（Phase 1 核心之二）

这一节是 Phase 1 的重点，比增加检测项更重要。

### 5.1 规则指纹与基线版本

- 指纹覆盖：判据 ID、语义源码、**依赖的辅助函数与全局常量**、INFO/HARD/CATS 归类、规则版本。
- score JSON、报告、基线都记录 `ruleset{version,fingerprint}` 与 `probe.version`。
- 基线指纹不符 → 不参与统计，报告中单列原因；输入结果指纹不符 → 直接拒绝比较。
- 回归：改语义指纹必变、改注释指纹不变（`tests/fingerprint_test.py`）。

### 5.2 双实现一致性

- Python（CLI）与 Kotlin（App）判定逐项一致，覆盖 8 个样本：云机（A53/Redmi 两个镜像）、真机、
  未知 SoC、字段缺失、ERR、阈值边界、最小样本。样本集合由 `tests/fixtures/probe-*.txt` 自动收集。
- 比对项：ID 集合、逐项 verdict、计分分母、命中数、指数。
- 变异测试证明门禁有效：改坏一条判据，parity 必须失败。

### 5.3 脱敏与交付物安全

- 统一键表（Python/Kotlin 同一份规则），覆盖 IMEI/IMSI/ICCID/MSISDN/序列号/AndroidID/蓝牙 MAC/OAID。
- 交付物全路径扫描：报告正文、原始数据、summary、App 导出 ZIP 内容。
- canary 测试写入唯一合成值，断言任何交付路径都不出现原值；两端脱敏结果逐字段对拍。
- 样本使用**合成但格式合法**的值，保证脱敏后可复算。

### 5.4 CI 门禁

每次 push 执行：

| 任务 | 内容 |
|---|---|
| 报告一致性 | 生成报告 + `validate.py` 全量校验（20+ 项） |
| 规则指纹回归 | 语义变化必被捕获 |
| 双实现 parity | 8 个样本逐项比对 |
| 变异测试 | 改坏判据必须被 parity 捕获 |
| 脱敏 canary | 全交付路径无明文、两端一致 |
| Gate 自测 | 纯 JVM 运行（不依赖 Android SDK） |

### 5.5 真实设备证据

每次涉及采集层或判据层的改动，产出 `docs/evidence/<日期>-<设备>.md`：

- commit SHA、APK variant、签名证书摘要、debuggable、build-tools 版本
- 探针版本、规则版本与指纹
- 设备/系统版本、结果摘要、校验状态
- 脱敏原始数据入库（`docs/evidence/data/`）并给 SHA-256

无法取得真实设备证据的项目标记"待现场验证"，不以 fixture 冒充。

## 6. 现有 46 项 → Phase 1 归类

处置口径：**保留**（语义清晰、有判别力）、**降级**（保留但不计分/仅作证据）、**合并**（与其他项重叠）、**改造**（并入多来源矩阵）、**移除**（无判别力）。

<!-- STATS:BEGIN -->
| 处置 | 数量 |
|---|---|
| keep | 29 |
| downgrade | 11 |
| merge | 3 |
| transform | 2 |
| remove | 1 |
| **合计** | **46** |
<!-- STATS:END -->

<details>
<summary>完整映射表（46 行）</summary>

<!-- MAPPING:BEGIN -->
| ID | 原类别 | 检测点 | Phase 1 归类 | 处置 | 原因 / 目标 |
|---|---|---|---|---|---|
| `K01` | 容器 / 命名空间 | lxcfs 挂载对 App 可见 | 环境/容器 | keep | — |
| `K02` | 容器 / 命名空间 | cgroup 暴露 systemd 宿主机 | 环境/容器 | keep | — |
| `K03` | 容器 / 命名空间 | 累计深度睡眠时长（elapsedRealtime - uptimeMillis，仅记录） | 证据/低置信 | downgrade | legacy_downgraded |
| `K04` | 容器 / 命名空间 | /proc/device-tree 对 App 可读 | 环境/容器 | keep | — |
| `K05` | 容器 / 命名空间 | /proc/version 对 App 可读 | 环境/容器 | keep | — |
| `K06` | 容器 / 命名空间 | /dev 目录可枚举 | 环境/容器 | keep | — |
| `K07` | 容器 / 命名空间 | /proc/bus/input/devices 可读 | 环境/容器 | keep | — |
| `K08` | 容器 / 命名空间 | /sys/class/thermal 可读 | 证据/低置信 | downgrade | insufficient_evidence |
| `K09` | 容器 / 命名空间 | uname() 系统调用暴露宿主内核与主机名 | 环境/容器 | keep | — |
| `I01` | 身份 / 属性 | fingerprint 版本与 RELEASE 不符 | 环境/身份 | keep | — |
| `I02` | 身份 / 属性 | Build.DISPLAY 带 test-keys 但 TAGS=release-keys | 环境/身份 | downgrade | non_discriminative |
| `I03` | 身份 / 属性 | 安全补丁晚于构建日期 | 环境/身份 | keep | — |
| `I04` | 身份 / 属性 | OTA 指向内网地址 | 环境/身份 | keep | — |
| `I05` | 身份 / 属性 | 虚拟 SIM 属性泄漏（vsim） | 环境/身份 | keep | — |
| `I06` | 身份 / 属性 | RIL 实现名自带 vsim | 环境/身份 | keep | — |
| `I07` | 身份 / 属性 | App 可直接读到 vsim IMEI | 环境/身份 | keep | — |
| `I08` | 身份 / 属性 | board.platform 与 SOC_MODEL 不属于同一代 | 环境/身份 | merge | superseded → H01 |
| `I09` | 身份 / 属性 | first_api_level 被改成 34 | 证据/低置信 | downgrade | non_discriminative |
| `I10` | 身份 / 属性 | 存在名为 fake_sensor 的属性 | 环境/身份 | keep | — |
| `I11` | 身份 / 属性 | display 属性与 framebuffer 分辨率矛盾 | 环境/显示 | downgrade | non_discriminative |
| `H01` | 硬件档案 | CPU 拓扑与宣称 SoC 不符 | 环境/身份 | keep | — |
| `H02` | 硬件档案 | 显示设备名为通用中文串 | — | remove | non_discriminative |
| `H03` | 硬件档案 | 所有相机分辨率都低于 2MP | 环境/硬件 | keep | — |
| `H04` | 硬件档案 | 传感器列表存在重复项 | 环境/硬件 | merge | 硬件组 |
| `H05` | 硬件档案 | 无马达但宣称有指纹/NFC | 环境/硬件 | keep | — |
| `H06` | 硬件档案 | 厂商私有 feature 泄漏（rockchip=true） | 环境/身份 | keep | — |
| `H07` | 硬件档案 | GL 渲染器厂商与 SoC 厂商不一致 | 环境/硬件 | keep | — |
| `R01` | 硬件档案 | Widevine 声称支持但实为不可用 | 能力/DRM | transform | deferred → 能力验证阶段（延期） |
| `B01` | 行为层 | 传感器吞吐/方差不像真实 MEMS | 证据/低置信 | downgrade | insufficient_evidence |
| `H09` | 硬件档案 | 传感器 vendor 全部相同（非真实器件型号） | 环境/硬件 | merge | 硬件组 |
| `CAM01` | 行为层 | 相机两帧字节相同 / 画面纯色（假相机） | 环境/行为 | downgrade | insufficient_evidence |
| `RG01` | 区域一致性 | SIM 国家与系统时区不符 | 环境/区域 | transform | 区域一致性矩阵 |
| `RG02` | 区域一致性 | 语言区域与系统时区不符 | 证据/低置信 | downgrade | non_discriminative |
| `ATT01` | 设备证明 | KeyStore 证明缺失或非硬件级 | 环境/证明 | keep | — |
| `ATT02` | 设备证明 | 证明链签发者非可信硬件根 | 证据/低置信 | downgrade | insufficient_evidence |
| `SI01` | 系统 / 软件栈 | 构建为 test-keys | 环境/完整性 | keep | — |
| `SI02` | 系统 / 软件栈 | 本机 Frida 端口开放 | 环境/完整性 | keep | — |
| `SI03` | 系统 / 软件栈 | 可见 hook / 多开相关包 | 环境/完整性 | keep | — |
| `SI04` | 系统 / 软件栈 | 存在模拟器相关属性 | 环境/完整性 | keep | — |
| `N01` | 网络 / 外设 | wlan0 使用容器私网地址 | 证据/低置信 | downgrade | non_discriminative |
| `N02` | 网络 / 外设 | 蓝牙名是耳机型号 | 环境/外设 | keep | — |
| `N03` | 网络 / 外设 | 系统包可见 Launcher3（非厂商桌面） | 环境/镜像 | keep | — |
| `S01` | 系统 / 软件栈 | NikGapps 刷机痕迹 | 环境/镜像 | keep | — |
| `S02` | 系统 / 软件栈 | su 二进制对 App 可见 | 环境/完整性 | keep | — |
| `S03` | 系统 / 软件栈 | 云机控制端 App 可见 | 环境/镜像 | keep | — |
| `S04` | 系统 / 软件栈 | 系统包数量远低于目标机型 | 证据/低置信 | downgrade | non_discriminative |
<!-- MAPPING:END -->

</details>

### 重点处理项

- **I08 ↔ H01**：都表达"宣称 SoC 与实际不符"。合并为 SoC 一致性矩阵，I08 作为矩阵中的一个来源。
- **H02**：真机与云机同值，无判别力 → 移除。
- **H04 / H09**：传感器内部一致性，合并进硬件组，不作为独立判据。
- **I11**：单点比较改为显示多来源矩阵。
- **RG01**：国家-时区简单映射易误伤跨境卡/漫游，改为多来源记录，冲突才提示。
- **K03 / CAM01 / B01 / RG02 等 9 项**：证据不足或受环境影响，处置为 `downgrade`（见 `docs/check-mapping.json`），不参与计分。

## 7. 批次计划

| 批次 | 内容 | 状态 |
|---|---|---|
| **B0** | 缺陷修复：#18–#34（含规则指纹、脱敏、Gate、CI、证据、映射闭合） | 待独立验收（PR #36 / #31） |
| **B1** | 结果模型与画像：`tests[]`、`device_profile`、报告分段、validate 新校验 | 设计评审中（#66 / docs/b1-design.md） |
| **B2** | 身份多观察面矩阵：来源矩阵 + `consistent/conflict/insufficient` | 待开工 |
| **B3** | 测试体系加固：证据流水线、基线管理、CI 矩阵补全 | 待开工 |
| **B4** | 判据清理：按第 6 节执行合并/降级/移除，规则升 2.0 | 待开工 |
| **B5** | 真实设备矩阵：Android × SoC × 分支，标记未测组合 | 待开工 |
| **（后续）** | 能力验证阶段：Camera/Sensor/Codec/GPU smoke，先单设备后矩阵 | 未排期 |

每批独立验收，不并行堆叠。

## 8. 能力测试：延期到后续能力验证阶段

原设计中 Phase 1 包含 Camera/Sensor/Codec/GPU 的"声明 vs 实际"能力测试。**本版将其从当前批次移出，但保留在路线图中，不是删除。**

### 8.1 为什么要分开

1. **结论链不同**：能力结论回答"设备能不能用"，环境结论回答"设备是不是云机"。混在同一批次会让报告复杂度上升，却不增加判别可信度。
2. **当前优先级**：测试体系自身（指纹、基线、证据、脱敏、CI）还有可改进处。这些不修，新增能力测试只会扩大不可信面。
3. **成本结构**：能力测试要处理权限、占用、超时、硬件差异，维护面远大于现有判据集合。

### 8.2 两个门槛必须区分

| 门槛 | 含义 | 条件 |
|---|---|---|
| **能力 smoke 实现/单设备验证** | 能在指定设备上跑通并给出 PASS/FAIL/UNKNOWN，结论限定该设备 | 有任意一台可运行设备即可（现有 OnePlus + RK3588 云机已满足） |
| **跨 SoC 兼容性结论 / 判别力校准** | 能对"某 SoC 组合是否通过"下结论 | 至少 3 台不同 SoC 的真机基线，且判据在真机上校准过 |

第二项是**结论泛化**的门槛，不是实现能力 smoke 的前置条件。能力 smoke 的 PASS/FAIL 是功能可用性结果，不依赖红蓝判别基线。

### 8.3 后续实施方式（记录，不在本批次）

- 先用现有 OnePlus 真机 + RK3588 云机做小范围 smoke，**报告明确标注设备范围**
- 每项给出四层状态：声明 → 可发现 → 可调用 → 实际完成
- 失败原因分层：无权限 / 不支持 / 被占用 / 打开失败 / 超时 / 内容异常
- 结论只进能力矩阵，不进环境评分
- 有更多真机后再扩展兼容矩阵与泛化结论

### 8.4 重新立项的条件

- B1–B4 完成，测试体系有稳定门禁与证据流水线
- 确认能力矩阵的使用方与用途（谁看、用来做什么决定）
- 单设备 smoke 能在 CI 之外复现（真实设备证据流水线就绪）

## 9. 本阶段不做

- 不增加几十条静态字符串判据。
- 不把弱信号（私网 IP、包数量、时区）升级为硬指标。
- 不以环境分数代替兼容性结论。
- **本批次不做 Camera/Sensor/Codec/GPU 能力测试**（延期到后续能力验证阶段，见第 8 节）。
- 不做运行时行为测试（生命周期、后台恢复、WebView）。
- 不做容器隔离与多实例资源测试。
- 不宣称能从 App 侧证明硬件真实性。

## 10. 成本与维护

- B1/B2 改动集中在 `score.py` / `report_doc.py` / 探针采集。
- 不引入新语言、新框架、新外部依赖。
- 新增的每个测试都必须能进 CI；进不了 CI 的测试视为未完成。
