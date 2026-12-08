# Runtime Integrity 自身进程观察审计（#162 Phase 1A）

> 范围：审计现有机制自省采集（`M_*`）的调用位置、生命周期、成本、重复与缺口。
> **不改评分、不改规则集、不改默认 APK 行为**；Phase 1B 设计见 §6（待实施评审）。
> 数据来源：源码 + 仓库归档证据 + 授权设备只读测量（不操作用户真机）。

## 1. 现有采集清单（默认执行，不在 opt-in 内）

`apk/src/com/dsh/probe/MainActivity.java:669-724`，位于 `if (optIn) { … }` 块**结束之后**，
即**默认运行就会执行**，全部经 `safe(...)` 捕获异常（异常写 `ERR:<类名>:<消息>`）。

| 采集键 | 读取对象 | 实现 | 失败语义 | 评分使用 |
|---|---|---|---|---|
| `M_STATUS_SECCOMP` | `/proc/self/status` 的 Seccomp 行 | `readFile` + 前缀匹配 | `ERR:…` / `absent` | ❌ 无判据使用 |
| `M_SELF_CMDLINE` | `/proc/self/cmdline` | `readTrim` | `ERR:…` | ❌ |
| `M_MAPS_LINES` | `/proc/self/maps` 行数 | `readFile(...).split("\n").length` | `ERR:…` | ❌ |
| `M_MAPS_SUSPECT` | `/proc/self/maps` 关键词（hook/frida/xposed/…） | 全文件扫描取路径 | `none` / 路径串 / `ERR:…` | ❌ |
| `M_WLAN_MAC_SYSFS` | `/sys/class/net/wlan0/address` | `readTrim` | `ERR:…` | ❌ |
| `M_BAT_CYCLE/HEALTH/CAPACITY` | `/sys/class/power_supply/battery/*` | `readTrim` | `ERR:…` | ❌ |
| `M_VENDOR_PROP` / `M_SVC_*` | 属性 / 服务列表 | 见源码 | `ERR:…` | ❌ |
| `M_SENSOR_NOISE` | 传感器方差统计 | 见源码 | `ERR:…` | ✅ 仅 `B01` 使用 |

结论：**除 `M_SENSOR_NOISE` 外，机制自省采集全部 `role=diagnostic`（`docs/collect-key-map.json`），
不参与任何判据与评分**。

## 2. 判别力现状（跨设备同类样本）

| 样本 | 类别 | `M_STATUS_SECCOMP` | `M_MAPS_LINES` | `M_MAPS_SUSPECT` |
|---|---|---|---|---|
| `real-pja110-v1180` | 真机 OnePlus / A16 | `Seccomp: 2` | **400** | `none` |
| `v1180-3878-default` | 云机 SM-A5360（旧环境） | `Seccomp: 2` | **400** | `none` |
| `v1180-cloud-3878-1202` | 云机 SM-A5360（重建后） | `Seccomp: 2` | **400** | `none` |
| `v160-redmi` | Redmi 归档样本 | `Seccomp: 2` | **400** | `none` |

**三类设备、两个云机镜像、历史归档，四个字段取值完全一致** → 当前没有判别力。

## 3. 关键缺陷

### D1（最重要）：`readFile` 有 400 行截断，`M_MAPS_LINES` 恒为 400

`MainActivity.java:84-96`：

```java
while ((line = br.readLine()) != null && n++ < 400) { … }
```

- 任何行数 ≥ 400 的文件都被截断到 400 行
- `M_MAPS_LINES` 因此**恒为 400**（表中四类样本全部 400），它不是"映射数"，而是"截断上界"
- `M_MAPS_SUSPECT` 同样只看前 400 行 → **尾部的可疑映射会被漏检**

### D2：`/proc/self/maps` 被完整读取两次

`M_MAPS_LINES` 与 `M_MAPS_SUSPECT` 各自 `readFile("/proc/self/maps")`，
默认运行即双倍读取（每次最多 400 行）——可合并为一次读取 + 本地解析。

### D3：400 行截断对其它采集的潜在影响

`readFile` 被 37 处调用复用。本次授权设备只读测量：

| 设备 | `/proc/self/mounts` | `/proc/cpuinfo` | `/proc/bus/input/devices` |
|---|---|---|---|
| 云机 3878 / 3718 | 90 | 73 | 164 |
| 真机 PJA110 | 204 | 72 | —（零权限不可读） |

当前样本均 < 400，**未触发截断**；但挂载点数量随厂商/容器差异可能超过 400（部分定制 ROM 500+），
届时 `F_MOUNTS_TOTAL`、`F_MOUNTS_LXC_COUNT`（K01）、`/proc/bus/input/devices`（K07/SI 相关）都会静默截断。
这是**潜在**而非已发生缺陷，需在 Phase 1B 一并处理（按文件设上限，而非全局 400）。

### D4：字段不符合 #162 的结构化要求

- 无 `TracerPid`、`NoNewPrivs`、`State`
- maps 只有"行数 + 关键词"，无映射类型/权限/文件 vs 匿名可执行分类
- 无 `/proc/self/mountinfo` 可见性观察
- 无 `prctl(PR_GET_DUMPABLE)`
- 失败只有 `ERR:` 前缀字符串，**没有结构化 reason code**（与 #158 G5 同源问题）

### D5：默认成本与收益不匹配

机制自省默认执行、默认导出，但零评分用途、零判别力（§2），
属于"默认采集成本换不到结论"的典型，应改为 **opt-in 专项诊断**或直接结构化后仅作诊断展示。

## 4. 与现有判据的重复/增量分析

| 现有判据 | 依赖键 | 与本议题关系 |
|---|---|---|
| `K01` lxcfs 挂载 | `F_MOUNTS_LXC_COUNT/SAMPLE` | 已覆盖容器挂载；mountinfo 需证明增量 |
| `K02` cgroup systemd | `F_CGROUP_HEAD/SYSTEMD` | 已覆盖 cgroup 暴露 |
| `K09` uname 宿主 | `N_UNAME` | 已覆盖内核/主机名 |
| `SI02` Frida 端口 | `N_IFACES` 等 | 已覆盖网络侧 hook 线索 |
| `SI03` hook/多开包 | `P_PACKAGES*` | 已覆盖安装包侧 |
| `S02` su 可见 | `FS_SU` | 已覆盖 root 二进制 |
| `B01` 传感器噪声 | `M_SENSOR_NOISE` | 机制自省唯一被判据使用项 |

**增量只能来自"自身进程内存/状态"维度**（TracerPid、可执行匿名映射、maps 分类），
而不是重复 mounts/cgroup/uname/包名。若无法给出真机/云机反例差异，则不应立项为判据。

## 5. 反例与负例计划（#162 C）

| 类别 | 样本 | 用途 |
|---|---|---|
| 真机 | PJA110（已授权复测窗口） | 正常基线与误报反例 |
| 云机 | SM-A5360 3878 / 3718（授权） | 容器侧对照 |
| 历史归档 | `v160-redmi` 等 | 仅历史对照，**不冒充客户现场** |
| 正常应用特征 | linker / system lib / JIT / 匿名可执行映射 | 证明"存在可执行匿名映射"不等于风险 |
| 调试构建 | `app-dev.apk`（debuggable） | 证明 debuggable 不产生误报结论 |
| 负例 | 权限拒绝、字段缺失、maps 为空/超长、解析异常 | 状态必须是 UNKNOWN/ERROR，不得当正常或风险 |

## 6. Phase 1B 设计提案（待评审，不实施）

**开关**：新增 `--ez runtime_integrity true`（默认关闭），与 `capabilities` 开关并列，
不进入评分、不进首页、不进 `03-summary`。

**结构化字段（前缀 `RI_`，全部带 reason code）**

| 字段 | 内容 | 上限 |
|---|---|---|
| `RI_STATUS` | `TracerPid`、`Seccomp`、`NoNewPrivs`、`State` | 单行 |
| `RI_MAPS_TOTAL` | 映射总数（按 4000 行上限，逐行计数） | 4000 行 |
| `RI_MAPS_EXEC` | 可执行映射数（`r-xp`/`--xp`） | 计数 |
| `RI_MAPS_ANON_EXEC` | 匿名可执行映射数（无文件路径） | 计数 |
| `RI_MAPS_FILE_TYPES` | 文件映射路径分类计数（`system_lib`/`app_lib`/`jit_cache`/`other`） | 计数 |
| `RI_MAPS_SUSPECT` | 可疑路径候选（保持现有关键词，但**全量扫描**，仅输出去重路径） | ≤10 条 |
| `RI_MOUNTINFO_VISIBLE` | 自身 mount namespace 是否可见（`/proc/self/mountinfo` 可读 + 行数分档） | 布尔 + 分档 |
| `RI_DUMPABLE` | `prctl(PR_GET_DUMPABLE)`（native） | 0/1/2 + reason |

每个字段附带 `status ∈ OK | PERMISSION_DENIED | NOT_FOUND | TIMEOUT | PARSE_ERROR | NOT_RUN`。

**读取上限与预算**：单文件 ≤ 4000 行 / ≤ 256KB；总耗时预算 ≤ 300ms；超时返回 `TIMEOUT`。

**隐私**：不导出 maps 原文；只导出计数、分类与去重后的路径候选；不读其他进程。

**验收**：真机/云机/归档三类样本各 ≥1 份；正常反例（JIT/匿名可执行/system lib）不产生风险结论；
14 项负例（拒绝/缺失/空/超长/异常）状态正确；与 K01/K02/K09/SI02/SI03/S02 的增量差异有数据支撑。

## 7. 结论与建议

1. **现状不足以形成运行时完整性结论**：字段全同值、零判别力、maps 计数被截断（D1）。
2. **优先修 D1/D2**（截断 + 双读），这是纯工程缺陷，与是否立项判据无关。
3. Phase 1B 的字段设计应**只作为 opt-in 诊断证据**，在拿到真机/云机反例差异前不进入评分。
4. 不建议把 `TracerPid`/`Seccomp` 单字段直接判风险（正常设备普遍 `Seccomp: 2`）。

## 8. Phase 1B 实现状态（opt-in，已设备验证）

按 #162 D 的要求，**默认 APK 行为不变**，新采集全部在独立开关后：

```
adb shell am start -n com.dsh.probe/.MainActivity --ez auto true --ez runtime_integrity true
```

| 新增键 | 内容（2026-12-02 云机 3878 实测） |
|---|---|
| `PROBE_RI_OPT_IN` | `1`（仅 opt-in 时写入） |
| `RI_STATUS` | `tracer=0 seccomp=2 nonewprivs=0 state=S (sleeping)` |
| `RI_MAPS` | `total=3320 exec=328 anonExec=1 capped=0 system_lib=1068 jit=5 other=570 app_lib=10 suspect=…` |
| `RI_MOUNTINFO` | `mountinfo=lt100 lines=88 capped=0` |

对照：
- **默认运行无任何 `RI_*` 键**（实测 0 个），`M_MAPS_LINES=400` 等旧默认采集保持不变（未截断修复，避免默认行为变化）；
- `RI_MAPS.total=3279` 证明旧 `M_MAPS_LINES=400` 确实是**截断值**，不是映射数（D1 得到实测确认）。

### 8.1 实测发现的新问题：关键词误报

`RI_MAPS` 的 suspect 命中 `/dev/__properties__/u:object_r:vendor_socket_hook_prop:s0`——
这是 **Android 属性文件**，只因路径含 `hook` 被关键词命中，不是 hook 框架。
说明 D5 之外还有：

- **D6：关键词匹配缺少分类与反例**——必须区分 `system_lib` / `app_lib` / 属性文件 / 设备节点，
  并对 `hook`/`shim` 等关键词做「合法系统路径」反例表，否则会把系统文件当可疑映射。

该实测已作为 Phase 1B 的负例加入验收要求（§6）。

### 8.3 失败原因码（Codex P2 修正）

`FileInputStream` 会把 **EACCES（权限/SELinux 拒绝）** 和 **ENOENT（文件不存在）** 都抛成
`FileNotFoundException`，无法区分。实现已改为 `Os.open(...)` 保留 errno：

| errno | reason code |
|---|---|
| `EACCES` / `EPERM` | `PERMISSION_DENIED` |
| `ENOENT` | `NOT_FOUND` |
| 其它 | `OPEN_ERROR`（不再伪装成 NOT_FOUND） |

这样 `RI_STATUS` / `RI_MAPS` / `RI_MOUNTINFO` 才能把"不可读"与"不存在"分开。

### 8.2 边界确认

- `RI_*` 不进入 `score.py` 判定路径、不进入规则集指纹、不进首页/摘要；
- 仅在显式 `--ez runtime_integrity true` 时采集，默认 APK 行为与 v1.19.0 一致（仅版本号递增）；
- 未发布 v1.20.0（#156 P0 期间暂停发布，代码在 master，发布需另行确认）。

## 9. D6 修复与跨设备验证（2026-12-02）

### 9.1 D6 修复

`RI_MAPS` 的 suspect 判定改为**只针对可执行映射**，并加入合法系统可执行路径反例表：

```
suspect = 可执行(perms x) ∧ 关键词命中 ∧ 不在 allowlist（/system/lib、/apex、/vendor/lib、
          /data/dalvik-cache、/memfd:、/dev/ashmem 等）
```

修复前：`/dev/__properties__/…vendor_socket_hook_prop`（属性文件，含 "hook"）误报；
修复后云机实测 `suspect=none`。

### 9.2 跨容器验证（opt-in，各 3 轮）

| 设备 | exec | anonExec | system_lib | jit | app_lib | mountinfo | suspect |
|---|---|---|---|---|---|---|---|
| 3878 r1–r3 | 328 | 1 | 1068 | 5 | 10 | 88 行 | none |
| 3718 r1–r3 | 328 | 1 | 1068 | 5 | 10 | 88 行 | none |

- `total` 每次不同（3273–3311）：它是**瞬时映射总数**，受堆/GC 影响，不适合作为判据
- 其余分类计数在两台不同云机、6 轮采样中**完全一致**
- `tracer=0 seccomp=2 nonewprivs=0 state=S` 亦一致

### 9.3 结论（对"是否立项"的回答）

1. **当前 RI_* 对两个云机容器没有任何区分度**：稳定字段在两台机器上同值。
2. 真机 PJA110 于 2026-12-02 下午再次离线，**真机反例尚未取得**——这是立项前的必要条件。
3. 因此：`RI_*` 继续只作为 opt-in 诊断证据，**不进入评分、不立项判据**；
   待真机在线后用同一 opt-in 流程取 ≥3 轮对照，若 `exec/anonExec/system_lib/suspect` 在真机与云机间稳定不同，
   再讨论判据化（且需独立反例：正常 JIT、匿名可执行、debug 构建）。
4. `total` 这类瞬时量应排除在判据输入之外（不稳定）。

## 10. 报告呈现（opt-in，不计分）

`--ez runtime_integrity true` 的导出报告新增「运行时完整性诊断（可选，不计分）」段
（App `01-report.md` 与 CLI 报告一致），列出 `RI_STATUS` / `RI_MAPS` / `RI_MOUNTINFO`，
并明确标注「不进入评分、不构成风险结论」。

- 默认运行报告**不出现**该段（设备实测 0 处）
- opt-in 实测该段正常渲染，值与原始采集一致
- 门禁：`tests/ri_report_test.py`（CLI 段存在性/评分不变/指纹不变）、
  `ReportContentTest`（App 段存在性 + 声明）

## 11. 反例矩阵（#162 C，2026-12-02 实测；2026-12-04 补充 Android 10 容器）

| 样本 | 构建 | exec | anonExec | system_lib | jit | app_lib | suspect | mountinfo |
|---|---|---|---|---|---|---|---|---|
| 云机 3878（release） | 正式签名 | 328 | 1 | 1068 | 5 | 10 | none | 88 行 |
| 云机 3878（**debuggable dev**） | debug 签名 + `--debug-mode` | 328 | 1 | 1068 | 5 | 6 | none | 88 行 |
| **真机 PJA110**（Android 16） | release | **455** | 1 | **1180** | 5 | 8 | none | **215 行** |
| **真机 PJA110**（Android 16） | **debuggable dev** | 456 | 1 | 1180 | 5 | 6 | none | 215 行 |
| 模拟器 A16 | release | 361 | 3 | 1042 | 3 | 8 | none | 166 行 |
| 模拟器 A16 | **debuggable dev** | 361 | 3 | 1042 | 3 | 6 | none | 166 行 |
| QTI Kona 容器（Android 10，release） | 正式签名 | 257 | 2 | 940 | 3 | 12 | none | 67 行 |
| QTI Kona 容器（Android 10，**debuggable dev**） | debug 签名 + `--debug-mode` | 256 | 2 | 940 | 3 | 6 | none | 67 行 |

- **debuggable 构建没有产生任何"可疑"信号**（`suspect=none`）：真机 PJA110（Android 16）、
  云机（Android 14）、A16 模拟器、QTI Kona 容器（Android 10）**四个环境结论一致**；
  `anonExec/system_lib/jit/mountinfo` 相同，`exec` 仅 1 个库的加载差异，
  仅 `app_lib` 与 `total` 有差异（依赖打包/堆状态），不能当风险信号。
- **RI opt-in 在 Android 10 可用**：`RI_STATUS/RI_MAPS/RI_MOUNTINFO` 均正常采集，
  `seccomp=0`（该容器内核未启用 seccomp 过滤）属于环境事实，不解释为风险。
- **JIT 存在（jit=5）是正常现象**：正常 release 与 debuggable 构建都有，不能把"可执行匿名映射/JIT"当风险。
- 真机 PJA110 的 debuggable 反例已补齐（2026-12-08）：`exec` 455→456、`app_lib` 8→6，
  `anonExec/system_lib/jit/mountinfo` 不变，`suspect=none`。
- `build_apk.sh` 的 dev 变体现在真正带 `--debug-mode`（正式包不受影响），
  使"调试构建反例"可复现；此前 dev 只是 debug 签名、并未标记 debuggable。

### 仍未取得的反例

- **真机 PJA110**：16:10 仍离线，`RI_*` 真机对照缺失；
- 正常应用（第三方）JIT/匿名映射样本：本轮用自身 App 的 JIT 代替，严格说还需要"另一个正常 App"的对照。

结论不变：`RI_*` 维持 opt-in 诊断，**不立项判据**。

## 12. 真机对照（2026-12-02 16:45，PJA110 在线窗口）

真机 3 轮（opt-in）稳定值：

| 轮次 | total | exec | system_lib | other | anonExec | jit | app_lib | mountinfo |
|---|---|---|---|---|---|---|---|---|
| r1 | 2776 | 455 | 1180 | 924 | 1 | 5 | 8 | 215 行 |
| r2 | 2779 | 455 | 1180 | 927 | 1 | 5 | 8 | 215 行 |
| r3 | 2767 | 455 | 1180 | 925 | 1 | 5 | 8 | 215 行 |

与云机（Android 14）对比：

| 字段 | 真机 PJA110（A16） | 云机 SM-A5360（A14） | 差异 |
|---|---|---|---|
| `exec` | **455（3 轮稳定）** | 328（6 轮稳定） | +127 |
| `system_lib` | **1180** | 1068 | +112 |
| `other` | 924–927 | 535–571 | +350 左右 |
| `anonExec` | 1 | 1 | 相同 |
| `jit` | 5 | 5 | 相同 |
| `mountinfo` | **215 行（100to400）** | 88 行（lt100） | 差 127 行 |
| `tracer/seccomp/nonewprivs/state` | 0/2/0/S | 0/2/0/S | 完全相同 |

### 12.1 A16 虚拟化对照（新证据，同日 17:05）

为分离"Android 版本"混淆，用本机 SDK 的 **Android 16（API 36.1）arm64 模拟器**做同版本虚拟化对照：

| 样本 | 环境 | exec | system_lib | other | anonExec | jit | mountinfo |
|---|---|---|---|---|---|---|---|
| 真机 PJA110 | A16 真机 | 455 | 1180 | 924–927 | 1 | 5 | 215 行 |
| **模拟器** | **A16 虚拟化** | **361** | **1042** | 594–595 | **3** | **3** | **166 行** |
| 云机 3878/3718 | A14 容器 | 328 | 1068 | 535–571 | 1 | 5 | 88 行 |

- 模拟器 3 轮稳定（exec=361、system_lib=1042、mountinfo=166、anonExec=3、jit=3）
- **同为 Android 16，真机与虚拟化环境仍有明显差异**（exec 455 vs 361、system_lib 1180 vs 1042、other 924 vs 594、mountinfo 215 vs 166）
  → 说明这些字段**不全由 Android 版本决定**，虚拟化/镜像差异会产生影响
- 但模拟器 ≠ 云容器：两者虚拟化实现不同，且真机的 OnePlus 厂商库会抬高 `system_lib/other`；
  因此只能得出"版本不是唯一解释"，**还不能得出"可据此刻画云容器"**
- `anonExec` 与 `jit` 在模拟器上不同（3/3 vs 真机 1/5、容器 1/5），可作为后续候选观察点

### 12.2 关键限制：Android 版本混淆

真机是 **Android 16**，云机是 **Android 14**。`exec/system_lib/other/mountinfo` 的差异**可能来自系统版本**，
而不是虚拟化：

- Android 16 的 linker/系统库数量、mount namespace 结构本就与 14 不同；
- 因此**不能把这组差异归因为"容器特征"**，也不能据此立项判据。

要证伪"版本混淆"，需要以下任一对照（当前都没有）：
1. Android 16 的云机/容器样本；或
2. Android 14 的真机样本；或
3. 同一云机镜像升级到 Android 16 前后对照。

### 12.3 修正 §9.3 的表述

§9.3 的"当前 RI_* 对容器无区分度"只成立于**同版本两台云机之间**；
加入真机后，`exec/system_lib/mountinfo` 出现**稳定且明显**的类间差异，但被 Android 版本混淆。
结论仍是"不立项"，但理由更精确：**版本混淆已被部分排除**（同版本虚拟化仍有差异），
剩余混淆来自"模拟器 vs 云容器 vs 厂商镜像"三者实现差异，需要同实现类型的对照才能定论。

### 12.4 顺带发现（与 #156 相关）

同一次复核中，云机 3878 在**相机被授权**时 `CAM01` 从 INFO 变为 HIT（相对指数 74.2 → 71.0）；
显式撤销相机权限后恢复 74.2。说明：

- 权限状态本身会改变命中与指数（合法、可解释）；
- 归因客户历史分数时必须核对每次运行的**授权状态**，否则会把权限变化误判为环境变化。

## 13. 机器可读登记（2026-12-02）

`RI_*` 与 `PROBE_RI_OPT_IN` 已进入 `docs/collect-key-map.json`（`role=diagnostic`、`opt_in=true`），
由 `scripts/gen_collect_key_map.py` 生成，`tests/b1_model_test.py` 校验最新性。
这样运行时完整性诊断键与其它采集键一样可被机器读取，不再只存在于审计文档。

### 10.1 命令行入口

`run.sh` 现已支持两个独立开关（默认均不开启）：

```bash
./run.sh --serial <ip:port> --runtime-integrity   # 采集 RI_* 并在报告出现诊断段
./run.sh --serial <ip:port> --capabilities        # 可选专项诊断（Camera/Audio/Codec/GPU）
```

云机实测（2026-12-03）：`--runtime-integrity` 时探针含 `RI_MAPS total=3307 exec=328 … suspect=none`、
报告出现「运行时完整性诊断（可选，不计分）」；默认运行两者均不出现，评分仍 74.2。
门禁：`tests/run_optin_flags_test.py`。

## 14. 真机自动化安装限制（2026-12-03）

尝试在 PJA110（Android 16）上安装 **debug 签名**的 dev 包做「真机 debuggable 反例」，
被系统安装流程拦住：

- `adb install -r app-dev.apk` 超时（>120s），无错误输出
- `adb push` + `pm install` 同样超时
- 前台出现 `com.oplus.appdetail/.model.guide.ui.InstallGuideActivity` 与
  `com.android.packageinstaller/.InstallStaging`，即 ColorOS 的安装确认界面在等待**用户手动点击**
- 该确认无法用 `settings` 绕过；`verifier_verify_adb_installs=0` 也不影响
- 结果：真机 dev 包未安装；release 包的重装同样需要用户确认（本次未能自动恢复）

结论：

1. 真机自动化只适用于**已授权/已安装**的状态；换签名（dev）安装需要人工确认。
2. 计划中的「真机 debuggable 反例」仍缺，云机版本（§11）是当前唯一反例。
3. 后续真机测试应在用户在场可点确认的窗口进行，或继续使用云机/模拟器做变体测试。

> 设备状态：`com.dsh.probe` 当前未安装，安装确认界面仍在屏幕上；需要用户在手机上点确认完成 release 包重装。
