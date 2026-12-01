# Runtime Integrity 能力拓扑（DroidGuard 研究映射）

> 状态：架构拓扑提案 / 待证据验证；不是当前版本已实现能力清单。
> 产品边界：面向设备环境风控围栏与安全入口。本文只扩展运行环境完整性与反篡改观察，不引入 Camera 连拍、Audio、Codec、GPU 等泛硬件检测主线。
> 研究依据：Romain Thomas, *DroidGuard: A Deep Dive Into SafetyNet*, Black Hat Asia 2022（用户提供 PDF）；用户提供的 GMS syscall trace（gms_check_syscall.txt）。

## 1. 设计判断：借鉴纵深，不复制 DroidGuard

DroidGuard 的价值不在于某个 `su` 路径或某条属性规则，而在于把多个观测面组合起来：

1. 预定义布尔检查：文件/属性/库是否存在。
2. 运行时检查：进程、内存映射、动态加载库、调试与 Hook 痕迹。
3. 设备遥测：系统属性、挂载信息、进程状态、启动状态等。
4. 设备信任链：KeyStore 证书链与硬件证明材料。
5. 服务端验证：nonce、签名结果与后端判定，避免把本地自报结论当作可信证明。

本项目应借鉴这些**观测域、证据关联和分层信任**，不照搬其专有 VM、动态字节码分发或反混淆实现。DroidGuard 资料是 2022 年对 SafetyNet 的研究，不代表当前 Play Integrity 内部实现的完整或实时规格。

## 2. 能力拓扑

```
                  Runtime Integrity / 环境完整性
                              |
        +---------------------+----------------------+
        |                     |                      |
  A. 静态环境面          B. 运行时执行面          C. 信任与证明面
        |                     |                      |
  文件/目录/属性         进程/线程/Maps          Verified Boot
  包/签名/构建信息       动态库/加载器            KeyStore 证书链
  Mount/Namespace        Debug/Hook迹象           服务端挑战/签名
        |                     |                      |
        +---------------------+----------------------+
                              |
                    D. 系统调用与行为面
                              |
             文件访问 / proc / sys / ioctl / prctl
                 Binder / socket / 网络路径
                              |
                              v
                  E. 遥测关联与证据归因
                              |
       原始观察 -> 来源/权限/返回码 -> 跨源关联 -> 风险结论
                              |
                              v
              独立于能力诊断、独立于相对指数的
                    环境完整性证据输出
```

### A. 静态环境与制品面

| 子域 | 观察对象 | 典型证据 | 目的 |
|---|---|---|---|
| Root/提权痕迹 | 常见 su 路径、管理组件、相关属性 | 路径状态、属性值、包/文件元信息 | 发现已知提权残留；单点缺失不等于无 Root |
| 系统构建与启动配置 | build tags、fingerprint、boot 状态、security patch | 多来源原始值及一致性结论 | 发现构建身份矛盾、非预期启动状态 |
| 文件系统视图 | mount/mountinfo、关键目录和挂载点 | mount source、target、fs type、flags | 发现容器挂载、异常覆盖和视图差异 |
| 安全策略 | SELinux 状态与相关可观测信息 | enforce 值、读取状态、来源 | 判断策略状态；权限拒绝不能当作关闭或开启 |
| 包与制品身份 | 包名、签名证书摘要、APK 文件摘要 | package metadata、signer digest、file digest | 识别关键组件替换或签名异常 |

### B. 运行时执行与进程完整性面

| 子域 | 观察对象 | 典型证据 | 目的 |
|---|---|---|---|
| 进程身份 | cmdline、status、stat、进程关系 | PID/TID、cmdline、状态、父子关系 | 识别异常进程上下文与运行位置 |
| 内存映射 | `/proc/self/maps`、可执行映射、匿名可执行区 | 映射路径、权限、偏移、文件摘要 | 发现非预期注入、替换或匿名执行区域 |
| 动态加载 | linker、已加载 so、ClassLoader/DEX 路径 | 模块名、来源路径、加载时点 | 发现 Hook/注入框架和非预期加载模块 |
| 调试与跟踪状态 | dumpable、TracerPid、调试相关状态 | prctl 返回值、status 字段、时序 | 识别调试/跟踪环境；需区分合法调试与风险行为 |
| 运行时自完整性 | 自身 APK/DEX/so、关键代码段 | 签名、摘要、加载来源、版本指纹 | 防止探针自身被替换或观测逻辑被篡改 |

### C. 启动信任与设备证明面

| 子域 | 观察对象 | 典型证据 | 可信边界 |
|---|---|---|---|
| Verified Boot | verified boot state、vbmeta device state/digest | 系统报告值及来源 | 本地属性可被伪造，不能单独视为硬件证明 |
| KeyStore | AndroidKeyStore、attestation challenge、证书链 | challenge、证书链、根证书/安全级别验证结果 | 必须验证证书链与挑战绑定；不能只检查 API 调用成功 |
| 服务端挑战 | nonce、请求上下文、签名回执 | 一次性 nonce、服务端验签结果、时间与请求关联 | 防重放；本地采集结果与远端证明分开表达 |
| 组件/安装身份 | GMS/Play 服务版本、安装来源、签名摘要 | 版本、签名、安装器 | 作为上下文证据，不直接等同设备可信 |

> 本域是分级信任：普通 App 读取到的 `verifiedbootstate=green` 只是观察值；只有经可信硬件/KeyStore 证书链与服务端挑战验证的结果，才可提升为远端证明结论。当前项目没有因此获得 Play Integrity 或硬件证明能力。

### D. 系统调用与行为观察面

GMS syscall trace 显示，DroidGuard 相关进程的观察并不局限于 Java 属性读取。trace 中可见：

- 文件系统访问：`openat`、`faccessat`、`newfstatat`、`readlinkat`、`getdents64`，覆盖 GMS 私有数据库、缓存、动态模块、系统目录及 Root 痕迹路径。
- 进程/运行时观察：读取 `/proc/self/status`、`/proc/self/cmdline`、`/proc/self/maps`、`/proc/self/mounts`，并调用 `uname`、`prctl(PR_GET_DUMPABLE)`。
- 安全与设备节点：访问 `/sys/fs/selinux/enforce`、`/sys/devices/virtual/android_usb/android0/state`、`/proc/modules`、`/proc/interrupts` 等。
- IPC 与网络：Unix domain socket、Binder 相关 ioctl、`dnsproxyd`、`fwmarkd`、网络 connect/sendmsg。
- DroidGuard 相关资产：`com.google.android.gms/databases/dg.db`、`app_dgp/*.b/*.d`、`app_dg_cache/.../the.apk`，以及 Phenotype 配置数据库。

这些记录证明的是**该次 trace 中发生了相应系统调用/访问尝试**，不自动证明每个对象内容被成功读取或某项检查的最终语义。必须保留 syscall 返回值：例如 `ret=-13` 是权限拒绝，`ret=-2` 是路径不存在，`ret=0` 或正数才表示相应调用成功；不可把所有失败统一解释为“未发现”。

建议将系统调用观察建模为事件，而不是把 syscall 名称直接当作风险判据：

| 事件字段 | 含义 |
|---|---|
| timestamp | 单调时钟/墙钟及其时基 |
| process / pid / tid | 发起进程与线程 |
| syscall | 系统调用名称 |
| object | 路径、socket、fd 目标或 ioctl 对象 |
| arguments | 脱敏后的关键参数 |
| return / errno | 原始返回值与错误码 |
| permission_context | UID/GID、SELinux 域（可观测时） |
| source / collector_version | 采集来源与采集器版本 |
| correlation_id | 将同一检查链上的多个事件关联起来 |

**产品约束**：默认不做无边界全量 syscall 录制。优先用低成本、定向、可解释的观察点；全量追踪仅用于明确授权的专项取证，单独控制性能、隐私和数据保留。

### E. 遥测关联与证据归因面

单个信号容易被隐藏或伪造，应将不同来源组合成事实：

- 文件存在性 + 系统属性 + 包/模块信息；
- `/proc/self/maps` + 动态加载路径 + 进程身份；
- mountinfo + cgroup + namespace + uname；
- Build/Fingerprint + getprop + device-tree；
- Verified Boot 本地状态 + KeyStore 证书链 + 服务端 nonce 验签。

每个事实必须允许输出：`consistent`、`conflict`、`insufficient`，并保留原始来源、权限状态、错误码和时间。未知、未采集、权限拒绝、路径不存在、解析失败必须分开，不允许把“没看到”写成“没有”。

## 3. 与现有产品能力的关系

| 拓扑域 | 现有基础 | 本次拓扑定位 | 状态 |
|---|---|---|---|
| 设备身份/构建一致性 | Build、Fingerprint、getprop、Device Tree 等多来源事实 | A/E | 已有基础，持续校准 |
| 容器/挂载/命名空间 | cgroup、lxcfs、mount、uname 等判据 | A/D/E | 已有部分判据；尚非完整运行时行为追踪 |
| Root/系统完整性 | su/属性/包/Frida 等判据 | A/B | 已有部分静态信号；运行时面待扩展 |
| 运行进程/内存映射 | 当前有少量进程/系统信息采集 | B/D | 拓扑新增方向，未宣称已实现 |
| 动态库/Hook/注入 | 现有规则有部分已知特征 | B | 需要系统化证据模型和真机验证 |
| 系统调用行为 | 用户提供 GMS trace 作为研究样本 | D | 研究输入，不是本产品已有采集能力 |
| Verified Boot/硬件证明 | 有部分 KeyStore/Widevine 相关判据 | C | 不能等同完整远端硬件证明 |
| 远端挑战/验签 | 当前没有可确认的完整闭环 | C | 未来方向，不纳入当前能力承诺 |
| 遥测关联 | 已有多来源身份一致性、覆盖率治理 | E | 可复用基础，需扩展事件级证据 |

## 4. 与五层能力验证模型的关系

现有 `declared → discoverable → callable → exercised → sustained` 用于描述一个能力是否存在、可调用、被实际执行及持续可用；它不是风险严重度，也不是运行完整性结论。

本拓扑中的 A–E 是**证据域**，可以复用同一证据结果模型，但不能把一个 syscall 事件标成“能力 PASS”，也不能把某个风险命中当作设备功能不可用。环境风控判据、能力诊断、设备信任证明必须保持三条独立语义。

## 5. 实施优先级建议（先研究与验证，不直接扩充计分）

| 优先级 | 工作项 | 价值 | 前置条件 |
|---|---|---|---|
| P0 | 建立事件级证据模型：来源、权限、返回码、时间、关联 ID | 先解决“看到什么、能否读到、结论凭什么” | 不增加默认高成本采集 |
| P1 | 运行时进程/Maps/动态库观察的可行性探底 | 补足静态属性看不到的运行时注入线索 | 普通 App 权限边界、Android 版本差异 |
| P1 | 将 Root/Hook/挂载信号按跨来源事实关联 | 降低单点规则误报与易绕过风险 | 真机/云机反例样本 |
| P2 | Verified Boot 与 KeyStore attestation 的信任链研究 | 区分本地自报与硬件信任 | 证书链验证、nonce、防重放和服务端验证设计 |
| P2 | 定向 syscall 观察原型 | 验证额外行为证据是否有增量价值 | 授权、性能预算、隐私边界与可复现实验 |

### 明确不做

- 不复制 DroidGuard 专有 VM、混淆或动态字节码体系。
- 不把 2022 年 SafetyNet 研究当作当前 Play Integrity 内部规格。
- 不把 syscall 名称清单直接变成大量计分规则。
- 不默认全量录制其他 App/GMS 的私有数据或用户内容。
- 不把普通 App 的本地观察伪装成 TEE/硬件真实性证明。
- 不将 Camera 连拍、Audio、Codec、GPU 等泛硬件专项重新塞回风控主线。

## 6. 研究来源与证据边界

1. Romain Thomas, *DroidGuard: A Deep Dive Into SafetyNet*, Black Hat Asia 2022，用户提供 PDF。重点参考：第 11–17 页架构/数据流；第 25–30 页文件与运行时完整性检查；第 33–36 页遥测与检查关联；第 43–44 页专用进程边界；第 49 页 KeyStore 硬件证明。
2. 用户提供的 `gms_check_syscall.txt`，共 1,575 行。它是特定设备/版本/采集时点的 syscall trace，适合提取观测面与返回码语义，不足以推断所有 Android 版本或所有 GMS 版本都采用相同实现。
3. 本仓库当前实现状态以源码、测试、真实设备证据和发布记录为准。本文中的“拓扑新增方向”不得写成已实现或已验证能力。


## 7. 原始研究依据与项目证据入口

本拓扑不是凭空归纳。正式研究前先阅读仓库中的来源登记和脱敏观察摘录：

- [DroidGuard 原始来源登记、PDF 页码索引与结论边界](../research/sources/README.md)
- [GMS syscall trace 脱敏观察摘录与返回码解释](../research/sources/gms-syscall-observations.md)
- 原始用户材料：DroidGuard Black Hat Asia 2022 PDF（SHA-256 记录于来源登记；整套会议幻灯片不在公开仓库重新分发）
- 原始 GMS syscall trace（SHA-256、行数记录于来源登记；完整原始 trace 保留在用户提供材料中，公开仓库只放脱敏摘录）

执行者应先对照原文页码与 trace 片段，再维护本拓扑。拓扑中每个新增观察域都要注明它来自原文的哪一部分、trace 中哪类真实调用，以及本项目是否已经具备对应实现。
