# B1 设计：统一结果模型与设备画像

> 依据：`docs/product-vision.md`、Issue #35（长期方向）、#24（技术演进路线）。
> 状态：**设计待复审**（已按评审意见修订；原评审 PR 已按并行度治理收敛进集成 PR #66）。本文档不含实现。

## 1. 目标

把当前"判据行 + 报告"的输出，升级为统一、版本化、机器可读的测试结果模型，并引入设备画像。

B1 不新增检测能力，不改变判据语义。它解决的是长期资产问题：

- 同一结论能被 CLI、App、Gate、报告、CI 一致消费
- 功能测试（后续阶段）与环境判据共用外壳，但**两条结论链的语义字段不同**
- 历史结果可比较，规则变化不静默污染旧数据

## 2. 结果记录

### 2.1 外层统一，结果字段按 chain 区分

不把"环境发现"表达成"测试失败"。两条链共用执行外壳，结果字段分开：

| 字段 | 环境链 | 能力链（后续） |
|---|---|---|
| `execution_status` | `COMPLETED` / `UNKNOWN` / `NOT_APPLICABLE` / `NOT_RUN` | 同左 |
| `finding` | `HIT` / `MISS` / `INFO` | — |
| `outcome` | — | `PASS` / `FAIL` |

- `execution_status` 只回答"这次执行有没有得到结果"
- `finding` 表达环境判据的结论（命中/未命中/低判别力）
- `outcome` 表达功能测试是否通过
- **`HIT` 不等于测试失败**，报告与消费者不得把两者混用

兼容：保留 `legacy_verdict`（`HIT/MISS/INFO`），由 `execution_status + finding` 派生，
仅用于旧报告与旧消费者过渡，不是新模型的唯一语义。

**`chain` 与 `category` 取值**：B1 全部判据属于环境链（`chain="environment"`），
能力链在 B2 引入。`category` 采用 `environment/<词表>`，词表固定为：

| 词 | 对应现有维度 |
|---|---|
| `container` | 容器 / 命名空间（K） |
| `identity` | 身份 / 属性（I） |
| `hardware` | 硬件档案（H） |
| `network` | 网络 / 外设（N） |
| `system` | 系统 / 软件栈（S） |
| `behavior` | 行为层（B） |
| `region` | 区域一致性（R） |
| `attestation` | 设备证明（A） |

新增词必须同时更新本表与实现（`score.CATEGORY_EN`），否则校验失败。

### 2.2 记录结构

```json
{
  "test_id": "I05",
  "test_version": 1,
  "chain": "environment",
  "category": "environment/identity",
  "purpose": "系统属性是否残留虚拟 SIM 标识",
  "execution_status": "COMPLETED",
  "finding": "HIT",
  "legacy_verdict": "HIT",
  "rule_info_reason": null,
  "result_reason": null,
  "collection_status": "OK",
  "permission_state": "granted",
  "applicable": true,
  "sources": ["getprop"],
  "evidence": {"kind": "count", "count": 75, "digest": "sha256:8f3c…"},
  "failure_stage": null,
  "error_code": null,
  "duration_ms": 12,
  "timeout_ms": 1500
}
```

### 2.3 两类 reason 必须分开

| 字段 | 来源 | 取值 | 含义 |
|---|---|---|---|
| `rule_info_reason` | `docs/check-mapping.json` | `non_discriminative` / `insufficient_evidence` / `legacy_downgraded` / `permission_denied` | **规则治理元数据**：这条判据为什么不计分 |
| `result_reason` | 本次执行 | `permission_denied` / `source_missing` / `timeout` / `parse_error` / `insufficient_evidence` / `not_supported` / `soc_missing` / `topology_missing` | **本次为什么没得出结果** |

禁止把静态 `rule_info_reason` 复制进每次运行结果——"规则判别力弱"与"这次没采到数据"是不同事实。

### 2.4 sources 使用注册表

避免每条 test 自造来源名称：

- 新增 `docs/sources.json`：`source_id → {name, kind(prop/file/native/api/service), description}`
- `tests[].sources` 只存 `source_id` 列表
- 采集状态记在结果记录上（`collection_status`），不散落在 sources 里
- 需要区分截断/超时时，用 `collection_status` 的取值表达（`OK` / `TRUNCATED` / `TIMEOUT` / `DENIED` / `MISSING`）

### 2.5 evidence 不允许出现原始敏感值

- `evidence` 只放：计数、布尔、枚举、字段存在性、脱敏摘要（如 `3522*********85`）或不可逆摘要
- 需要原始值时用 `evidence_ref` 指向受控存储，不进入 `tests[]`
- 脱敏仍由 `mask.py` / `Sensitive.kt` 统一执行，`tests[]` 接受同一套 canary 扫描

### 2.6 test_version 规则

- 单条判据的 `test_version` 从 1 开始
- 递增条件：该判据的判定语义、阈值、适用条件或 evidence 结构变化
- 不递增：仅改动依赖它的辅助函数但如果语义等价、或仅输出格式变化
- 与规则指纹的关系：全局 `ruleset.fingerprint` 仍覆盖全部判据与执行语义；
  `test_version` 提供**单条判据级**的变更标识，便于历史结果逐条比较
- 实现时 `test_version` 参与指纹计算（改版本号即改指纹，旧基线自动失效）

## 3. 设备画像

### 3.1 只存观察事实，字段为「值 + 来源 + 状态」

```json
{
  "identity": {
    "model":     {"value": "SM-A5360", "source": "Build.MODEL", "status": "OK"},
    "soc_claimed": {"value": null, "source": "Build.SOC_MODEL", "status": "UNKNOWN"}
  },
  "system": {
    "android": {"value": "14", "source": "Build.VERSION.RELEASE", "status": "OK"},
    "security_patch": {"value": "2026-10-05", "source": "ro.build.version.security_patch", "status": "OK"}
  },
  "runtime": {
    "selinux": {"value": "u:r:untrusted_app:s0", "source": "/proc/self/attr/current", "status": "OK"}
  },
  "collector": {
    "probe_version": {"value": "1.5.0", "source": "probe", "status": "OK"},
    "ruleset": {"value": "1.1.0", "source": "score", "status": "OK"},
    "fingerprint": {"value": "39e2274d…", "source": "score", "status": "OK"}
  }
}
```

字段状态取值：`OK` / `UNKNOWN` / `NOT_COLLECTED` / `DENIED` / `NOT_SUPPORTED`。

**不要求 value 非空。** 不同 Android 版本、SoC、厂商策略下，SOC/Kernel/Vendor 确实可能读不到；
不允许填 `unknown` 字符串或猜测值来"凑完整"。校验的是**字段对象与状态存在且取值合法**。

### 3.2 推断结果独立存放

画像不承担判定。派生结论放到独立字段：

```json
{
  "environment_assessment": {
    "kind_hint": "container",
    "confidence": "medium",
    "rule_version": "1.1.0",
    "evidence": ["lxcfs_mount", "cgroup_systemd"]
  }
}
```

- 明确标注为**派生结果**，不是观察事实
- 携带规则版本、置信度与证据引用
- 不进入评分，不影响 `tests[]`

## 4. 兼容与迁移

### 4.1 输出兼容

`score-zero.json` 新增 `tests[]`、`device_profile`、`environment_assessment`，**保留** `rows[]` 与既有汇总字段。

- 旧消费者不受影响
- 新消费者只读 `tests[]`
- 删除 `rows[]` 放到 B4，届时升主版本

### 4.2 规则版本

B1 不改判据语义：

- `RULESET_VERSION` 保持 `1.1.0`
- 若引入 `test_version` 到指纹计算，指纹会变化 → 需重采基线；这是可接受的（实现前会在 Issue 中确认）
- 若为保持指纹不变而不把 `test_version` 纳入指纹，则单条语义变化会漏检——**不建议**

### 4.3 报告分区

```
## 环境判据（计分）
## 能力矩阵（不计分，B1 占位）
## 数据质量（采集覆盖度、UNKNOWN/NOT_APPLICABLE 数量、证据缺口）
```

环境段内容与现有报告一致。

### 4.4 Kotlin 侧

App 端 `Scorer.kt` 暂不改结构（继续输出旧结构给 UI）。

- B1 只要求 `tests/parity.sh` 继续通过
- App 输出 `tests[]` 排到 B3

## 5. 复用与成本

| 现有资产 | B1 如何处理 |
|---|---|
| `score.evaluate()` | 唯一判定入口，扩展为同时产出 `tests[]` + `device_profile` |
| `report_doc.py` | 增加分段，不重写 |
| `validate.py` | 新增校验（见 6），复用现有框架 |
| `scripts/sync_docs.py` | 复用；新增 `docs/sources.json` 校验 |
| `tests/parity.sh` | 不变 |
| evidence 流水线 | 不变 |

工作量：

| 子任务 | 内容 | 预估 |
|---|---|---|
| B1a | `evaluate()` 产出 `tests[]` / `device_profile` / `sources.json` | 1.5 天 |
| B1b | 报告三段式 | 0.5 天 |
| B1c | `validate.py` 新校验 + CI | 0.5 天 |
| B1d | 文档、样例 JSON、回归、基线重采 | 0.5 天 |

依赖：**无新增外部依赖**。

## 6. 验收标准

1. 同一份样本：`tests[]` 46 条，`rows[]` 46 条，`test_id` 一一对应
2. `legacy_verdict` 可由 `execution_status + finding` 派生且双向一致
3. 环境链记录不出现 `outcome` 字段；能力链记录不出现 `finding` 字段
4. `rule_info_reason` 与 `result_reason` 不互相污染：静态映射值不得出现在本次运行结果里
5. `sources` 中的 `source_id` 全部存在于 `docs/sources.json`
6. `tests[].evidence` 通过 canary 扫描，无明文敏感值
7. `device_profile` 每个必填字段是对象且 status 合法；**不校验 value 非空**
8. `environment_assessment` 存在时带 `rule_version` 与 `evidence`，且不进入评分
9. 报告三段式渲染正确，环境段行数 == `chain=environment` 的数量
10. `validate.py` 新增校验全过：
    - V15 `tests[]` ID 集合 == `CHECKS`
    - V16 `legacy_verdict` 可派生且一致
    - V17 报告分段与 `chain` 分布一致
    - V18 `device_profile` 字段对象与状态合法（不校验值非空）
    - V19 `sources` 引用均存在于注册表
    - V20 `tests[].evidence` 无明文敏感值
11. 现有 parity / canary / 指纹 / Gate / 证据流水线不回归
12. 真实设备证据：两台设备各跑一次，`tests[]` 与旧结论逐项一致
13. 46 条判据逐条标注"依赖来源"与"来源不可用时是否仍可判定"，可读性判据保持 `MISS`
14. `h01()` 的动态 INFO 在 `probe-unknown-soc.txt` 上产出 `UNKNOWN + soc_missing/topology_missing`，`legacy_verdict` 仍为 `INFO`

## 7. 风险与回滚

| 风险 | 处理 |
|---|---|
| 双份数据不一致 | V16 强制派生一致性；两者同一 `evaluate()` 产出 |
| `test_version` 纳入指纹导致基线失效 | 实现前确认；失效则按流程重采，不做"假兼容" |
| 报告读者迁移成本 | 环境段保持现有结构 |
| sources 注册表膨胀 | 只登记实际使用的来源；新增来源需同时更新注册表 |

回滚：新增字段，回滚只需停止读取。

## 8. 不在 B1 范围

- 能力测试实现（B3 之后）
- 来源矩阵（B2）
- 判据清理（B4）
- Kotlin 输出结构调整

## 9. 待确认

1. `test_version` 是否纳入全局指纹（我倾向**纳入**，代价是基线重采一次）
2. `environment_assessment` 的 `kind_hint` 是否在 B1 就输出，还是只留 schema 不产生值
3. 报告三段的顺序是否按「环境判据 → 能力矩阵 → 数据质量」

## 10. 示例记录（覆盖全部状态）

以下取自当前 46 条判据的真实形态，用来说明字段组合。`legacy_verdict` 仅作过渡。

### 10.1 命中（环境链）

```json
{"test_id":"I05","test_version":1,"chain":"environment","category":"environment/identity",
 "execution_status":"COMPLETED","finding":"HIT","legacy_verdict":"HIT",
 "rule_info_reason":null,"result_reason":null,"collection_status":"OK",
 "permission_state":"granted","applicable":true,"sources":["prop"],
 "evidence":{"kind":"count","count":75},"duration_ms":12}
```

### 10.2 未命中（环境链）

```json
{"test_id":"K01","test_version":1,"chain":"environment","category":"environment/container",
 "execution_status":"COMPLETED","finding":"MISS","legacy_verdict":"MISS",
 "rule_info_reason":null,"result_reason":null,"collection_status":"OK",
 "permission_state":"granted","applicable":true,"sources":["proc.mounts"],
 "evidence":{"kind":"count","count":0},"duration_ms":3}
```

### 10.3 低判别力 / 规则降级（INFO）

```json
{"test_id":"K03","test_version":1,"chain":"environment","category":"environment/container",
 "execution_status":"COMPLETED","finding":"INFO","legacy_verdict":"INFO",
 "rule_info_reason":"legacy_downgraded","result_reason":null,"collection_status":"OK",
 "permission_state":"granted","applicable":true,"sources":["api.clock"],
 "evidence":{"kind":"duration","elapsed_days":107,"uptime_days":47}}
```

### 10.4 本次无结果（UNKNOWN）

```json
{"test_id":"CAM01","test_version":1,"chain":"environment","category":"environment/behavior",
 "execution_status":"UNKNOWN","finding":null,"legacy_verdict":"INFO",
 "rule_info_reason":null,"result_reason":"permission_denied","collection_status":"DENIED",
 "permission_state":"denied","applicable":true,"sources":["api.camera2"],
 "evidence":{"kind":"none"},"duration_ms":0}
```

### 10.5 设备不具备能力（NOT_APPLICABLE）

```json
{"test_id":"CAM01","test_version":1,"chain":"environment","category":"environment/behavior",
 "execution_status":"NOT_APPLICABLE","finding":null,"legacy_verdict":"INFO",
 "rule_info_reason":null,"result_reason":"not_supported","collection_status":"OK",
 "permission_state":"granted","applicable":false,"sources":["api.camera2"],
 "evidence":{"kind":"absence","reason":"no_camera"}}
```

### 10.6 采集异常（UNKNOWN）

```json
{"test_id":"H01","test_version":1,"chain":"environment","category":"environment/identity",
 "execution_status":"UNKNOWN","finding":null,"legacy_verdict":"INFO",
 "rule_info_reason":null,"result_reason":"source_missing","collection_status":"MISSING",
 "permission_state":"granted","applicable":true,"sources":["proc.cpuinfo"],
 "evidence":{"kind":"none"},"error_code":"ENOENT"}
```

### 10.7 与旧 INFO 的对应关系

当前 13 条 `INFO` 判据的映射：

| test_id | rule_info_reason |
|---|---|
| K03 | `legacy_downgraded` |
| K08 / R01 / ATT02 / B01 | `insufficient_evidence` |
| I09 / S04 / N01 / RG02 / I02 / I11 | `non_discriminative`（I02：Xiaomi 官方 DISPLAY 也含 test-keys；I11：依赖自定义属性，真机 ABSENT） |
| I08 | `superseded`（待 B4 合并到 H01，`target` 指向 H01） |
| H02 | 已列入 `remove`，B1 仍在 `rows[]` 中呈现；`rule_info_reason` 用 `non_discriminative` |
| H01 | **动态 INFO**：SoC 未收录/信息缺失/CPU 拓扑缺失时返回 INFO。映射为 `UNKNOWN + soc_missing` / `topology_missing`，不是静态降级 |

> `superseded` 是本次设计新增的原因码：用于"已被其他判据取代"的过渡状态。
> 实现时需同步加入 `scripts/sync_docs.py` 的允许集与映射条目。

## 11. sources 注册表提案

`docs/sources.json` 只登记**实际使用的来源**（当前 31 个，其中 `native` 为尚未细分的占位项），
供 `tests[].sources` 与 `device_profile[].source` 引用。
标注"仅画像"的来源（`api.codec` / `api.webview` / `api.battery` / `api.audio` / `native.getdents`）
只被设备画像字段消费，不出现在 §14.7 的判据 `requires` 中：

| source_id | kind | 对应采集 |
|---|---|---|
| `prop` | prop | `getprop` |
| `proc.mounts` / `proc.cgroup` / `proc.cpuinfo` | file | `/proc/*` |
| `proc.version` / `proc.devicetree` | file | 可读性取决于内核配置 |
| `proc.input` | file | `/proc/bus/input/devices` |
| `sys.thermal` | file | `/sys/class/thermal` |
| `fs.dev` | dir | `/dev` 枚举 |
| `native.uname` / `native.getdents` | native | Native svc 调用 |
| `api.build` | api | `Build.*` |
| `api.settings` | api | `Settings.Secure` |
| `api.pkgmanager` | api | 包与 feature 查询 |
| `api.camera2` / `api.sensor` / `api.audio` | api | 硬件管理接口 |
| `api.codec` / `api.gles` / `api.webview` | api | 能力枚举 |
| `api.keystore` | api | 证明链 |
| `api.clock` | api | 运行时时钟 |
| `api.battery` | api | 电池粘性广播 |
| `net.loopback` | net | 回环端口探测 |
| `net.iface` | net | 网络接口与链路地址 |
| `api.display` | api | 显示模式/尺寸/HDR/标识 |
| `api.vibrator` | api | 振动器与振幅 |
| `api.drm` | api | Widevine/MediaDrm 能力 |
| `api.telephony` | api | SIM 归属国与时区信息 |
| `fs.system` | dir | /system 下 su/权限痕迹 |
| `native` | native | 其他 native 采集（如 stat） |

新增来源必须同时更新注册表；`tests[].sources` 只允许引用已登记项。

## 12. 迁移映射表

| 旧 `verdict` | 新 `execution_status` | 新 `finding` | 说明 |
|---|---|---|---|
| `HIT` | `COMPLETED` | `HIT` | 判据命中 |
| `MISS` | `COMPLETED` | `MISS` | 判据未命中 |
| `INFO` | `COMPLETED` | `INFO` | 必须带 `rule_info_reason` |
| （判定依赖的数据不可用） | `UNKNOWN` | `null` | 带 `result_reason`；如 `h01()` 的 SoC/拓扑缺失 |
| （读取失败即判定对象） | `COMPLETED` | `MISS` | 如 K04–K07 可读性判据，同时记 `collection_status` |
| （采集异常/超时，且不影响判定成立） | `COMPLETED` | 按实际 | 记录 `collection_status`，不改变结论 |
| （设备无该能力） | `NOT_APPLICABLE` | `null` | 带 `result_reason=not_supported` |
| （本次未执行） | `NOT_RUN` | `null` | 保留位 |

旧 `rows[]` 与新 `tests[]` 由同一 `evaluate()` 产出，禁止两边分别计算。

## 13. 三个待确认问题的建议默认值

| 问题 | 建议 | 理由 |
|---|---|---|
| `test_version` 是否纳入全局指纹 | **纳入** | 单条判据语义变化的可追溯性优先；代价是基线重采一次，设备都在手边，成本低 |
| `environment_assessment.kind_hint` | **B1 只留 schema，不产生值** | 一旦产生值容易被下游当"自动判云机"，与两条结论链分离原则冲突 |
| 报告三段顺序 | **环境判据 → 能力矩阵（占位）→ 数据质量** | 环境段与现有报告结构一致，迁移成本最低 |

若你同意以上默认值，我按此实现；不同意请指出，我改设计。

## 14. 证据可用性：把 #44 / #50 落成可实现的规则

#44（数据缺失被判 MISS）和 #50（云机 KeyStore 证明恒超时）在真实设备上都有实例。
B1 必须给出**逐判据可执行的判定规则**，而不是笼统的"失败就是 UNKNOWN"。

### 14.1 逐判据声明两个元数据

每条判据在 `score.CHECKS` 上增加（实现时）：

| 元数据 | 含义 | 例 |
|---|---|---|
| `requires` | 判定成立所依赖的来源（`docs/sources.json` 的 `source_id`） | ATT01 → `api.keystore` |
| `judges_availability` | 判定对象是否就是"该来源是否可用" | K04–K07 → `true` |

### 14.2 运行时映射（唯一入口）

```
if 判据.judges_availability:
    # 读取失败本身就是观测结果
    execution_status = COMPLETED
    finding = HIT/MISS（按现有判据语义）
    collection_status = DENIED/MISSING/TIMEOUT
else if 任一 requires 来源状态 != OK:
    execution_status = UNKNOWN
    result_reason = <来源状态映射>
else:
    execution_status = COMPLETED
    finding = HIT/MISS/INFO（按现有语义）
```

来源状态到 `result_reason` 的映射：`DENIED→permission_denied`、`MISSING→source_missing`、
（可细化为更具体的原因，如 `H01` 的 `soc_missing`/`topology_missing`；细化时必须同步本词表）、
`TIMEOUT→timeout`、`ERROR→parse_error`、`EMPTY/TRUNCATED→insufficient_evidence`。

### 14.3 三个真实案例的预期结果

| 判据 | 现状（1.1.1） | B1 后期望 |
|---|---|---|
| `ATT01`（KeyStore 证明） | 云机 `ATT_RESULT=TIMEOUT` 却记 `MISS`、计入分母 | `UNKNOWN + timeout`，不计分母；真机 `chain=4` 仍 `COMPLETED/MISS` |
| `K04`–`K07`（可读性） | 云机 `EACCES/ENOENT` 记 `MISS` | 保持 `COMPLETED/MISS`，另记 `collection_status`（`judges_availability=true`） |
| `H01`（SoC 拓扑） | SoC/拓扑缺失时动态 `INFO` | `UNKNOWN + soc_missing/topology_missing`，`legacy_verdict=INFO` |
| `N_IFACES`（网络接口） | 平台返回 null → 旧版裸 NPE；现为 `ERR:NO_IFACES`（#52） | 作为来源状态 `ERROR` 传播，不再进判据结论 |

### 14.4 探针侧前置条件

- `ATT_RESULT` 需区分"我方超时"与"平台失败"（#50 方案 C）：`TIMEOUT_OURS` / `ERR:<类名>`，
  否则 B1 无法判断该记 `UNKNOWN` 还是保持既有结论
- 采集键的显式状态（如 `ERR:NO_IFACES`）应统一为 `ERR:<CODE>` 形式，便于映射到 `result_reason`

### 14.5 验收标准（追加）

15. `tests[]` 中 `UNKNOWN` 的判据不计入分母，且 `result_reason` 与采集状态一致
16. `judges_availability=true` 的判据在来源不可用时仍产出 `COMPLETED/MISS`
17. 用两台云机 + 真机的现有证据数据回放，`ATT01` 在云机上为 `UNKNOWN`、真机为 `COMPLETED/MISS`
18. `N_IFACES` 返回 `ERR:NO_IFACES` 时进入 `result_reason` 而不是判据结论

### 14.6 与 #49 的关系

N02 的规则变更（#49）是独立语义变更，走版本与基线流程；B1 的证据可用性模型不依赖它，
但两者都改 `RULESET_VERSION` 时必须按顺序合并并各自重采基线。

### 14.7 46 条判据的来源声明（草案）

下表由 `score.py` 的判定/证据表达式静态推导（helper 内部读取手工补全），作为 B1 实现时的初始声明。
实现时必须加校验：**`requires` 只能包含该判据实际读取的来源**，且 `judges_availability=true` 的判据在来源不可用时仍产出 `COMPLETED/MISS`（§14.2）。

| 判据 | requires（来源） | judges_availability |
|---|---|---|
| `ATT01` | `api.keystore` | false |
| `ATT02` | `api.keystore` | false |
| `B01` | `api.sensor` | false |
| `CAM01` | `api.camera2` | false |
| `H01` | `api.build`, `proc.cpuinfo`, `prop` | false |
| `H02` | `api.display` | false |
| `H03` | `api.camera2` | false |
| `H04` | `api.sensor` | false |
| `H05` | `api.pkgmanager`, `api.vibrator` | false |
| `H06` | `api.pkgmanager` | false |
| `H07` | `api.build`, `api.gles`, `prop` | false |
| `H09` | `api.sensor` | false |
| `I01` | `api.build` | false |
| `I02` | `api.build` | false |
| `I03` | `prop` | false |
| `I04` | `prop` | false |
| `I05` | `prop` | false |
| `I06` | `prop` | false |
| `I07` | `prop` | false |
| `I08` | `api.build`, `prop` | false |
| `I09` | `api.build`, `prop` | false |
| `I10` | `prop` | false |
| `I11` | `proc.cpuinfo`, `prop` | false |
| `K01` | `proc.mounts` | false |
| `K02` | `proc.cgroup` | false |
| `K03` | `api.clock` | false |
| `K04` | `proc.devicetree` | true |
| `K05` | `proc.version` | true |
| `K06` | `fs.dev` | true |
| `K07` | `proc.input` | true |
| `K08` | `sys.thermal` | false |
| `K09` | `native.uname` | false |
| `N01` | `net.iface` | false |
| `N02` | `api.settings` | false |
| `N03` | `api.pkgmanager` | false |
| `R01` | `api.drm` | false |
| `RG01` | `api.telephony` | false |
| `RG02` | `api.telephony` | false |
| `S01` | `fs.system` | false |
| `S02` | `fs.system` | false |
| `S03` | `api.pkgmanager` | false |
| `S04` | `api.pkgmanager` | false |
| `SI01` | `api.build` | false |
| `SI02` | `net.loopback` | false |
| `SI03` | `api.pkgmanager` | false |
| `SI04` | `prop` | false |

> 说明：`native` 表示尚未细分到具体 native 采集入口的占位来源；实现时应拆到具体 `source_id`。

### 14.8 逐值规则（实现前裁决稿）

用三份真实样本（A53 云机 / Redmi 云机 / unknown-soc）套用 §12 映射表后发现：
**多数判据可由 verdict 直接映射，但 3 类判据必须看"值"或"运行时状态"，不能只看 verdict。**

| 判据 | 现状 | B1 规则 |
|---|---|---|
| `ATT01` | `TIMEOUT_OURS` 时判 `MISS` | **值依赖**：判定为 `MISS` 时再看 `ATT_RESULT`，见下方伪代码 |
| `H01` | SoC/拓扑缺失时动态 `INFO` | **动态**：`h01()` 返回 `INFO` → `UNKNOWN`，原因区分 `soc_missing` / `topology_missing` |
| `CAM01` | 相机数据不可用（`ERR`/no-frame/timeout）时 `INFO` | **动态**：权限拒绝→`UNKNOWN + permission_denied`；其它不可用→`UNKNOWN + insufficient_evidence` |
| `K08` | `INFO(insufficient_evidence)` | **保持 INFO**：`judges_availability=false`（见下） |

```text
# ATT01（其余 44 条用 §12 统一映射）
if verdict != MISS:
    COMPLETED / finding=verdict
elif ATT_RESULT.startswith("TIMEOUT"):
    UNKNOWN / result_reason="timeout"            # 我方预算到期，平台未响应
elif ATT_RESULT.startswith("ERR:"):
    UNKNOWN / result_reason="platform_error"     # 平台明确抛错
else:
    COMPLETED / finding=MISS                     # 确实拿到证明但非硬件级

# CAM01（相机数据不可用 = 证据缺失，按 #44 记 UNKNOWN）
if CAM_FRAMES 为 ERR/no-frame/no-camera/timeout/failed:
    UNKNOWN / result_reason="insufficient_evidence"

# H01
if h01(kv) == INFO:
    if not soc_string:   UNKNOWN / result_reason="soc_missing"
    elif not cpu_parts:  UNKNOWN / result_reason="topology_missing"
           # 直接在 result_reason 中区分，便于统计与排障
```

**K08 例外说明**：`/sys/class/thermal` 在部分真实设备上可能合法不可读，若按"可用性判据"
（`judges_availability=true`）处理，会在真机上产生误报风险；因此 B1 保持现状 `INFO`，
`judges_availability=false`。若未来要改为可用性语义，属于判定变更，需递增规则版本并重采基线。

**NOT_APPLICABLE**：B1 不产出该状态（当前 46 条判据没有自然来源），保留为 B4 的扩展位。

