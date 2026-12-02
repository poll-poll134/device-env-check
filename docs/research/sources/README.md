# Research source register: DroidGuard / Android runtime integrity

状态：研究依据登记（非实现规格、非产品承诺）
关联：PR #126、Issue #88
整理日期：2026-12-01

本目录把拓扑设计的原始依据、来源位置、可支持的结论和不能推出的结论放在仓库内。实现人员应先阅读本文件及对应证据摘录，再决定是否提出代码变更。

## Source A — DroidGuard: A Deep Dive into SafetyNet

- 作者：Romain Thomas
- 活动：Black Hat Asia 2022
- 标题：*DroidGuard: A Deep Dive into SafetyNet*
- 用户提供原始文件：`asia-22-Thomas-DroidGuard-A-Deep-Dive-Into-Safetynet-slides.pdf`
- 原文件 SHA-256：`a86741cef3c7d059f852aa5649142b54bd49dfefdf89f3191cddd18299c721bc`
- 原始文件大小：4,163,039 bytes
- 版权/分发边界：此处登记书目信息、页码索引和基于原文的技术摘要，不在公开仓库重新分发整套会议幻灯片。请通过原作者/Black Hat 的正式渠道获取原件。

### 页码索引（以用户提供 PDF 的页码为准）

| PDF 页码 | 原文主题 | 对本项目可借鉴的点 |
|---|---|---|
| 2 | SafetyNet 的设备完整性目标及 Root、定制固件、模拟器等威胁 | 明确威胁模型，而不是从硬件清单出发 |
| 14 | 本演讲目标与非目标 | 研究完整性检查，不把绕过/对抗技巧作为产品目标 |
| 15–17 | DroidGuard 与 SafetyNet Attestation 关系、结果生成问题 | 本地执行观察与远端证明需要区分 |
| 22 | DroidGuard VM handler：syscall、dlsym、算术、buffer、SHA256、JNI 等 | 纵深执行与多种观察手段的存在；不应照搬专有 VM |
| 25–30 | 设备完整性检查示例 | 文件、运行时与系统层观察面可组合 |
| 33–36 | 遥测与检查关联 | 多条观察结果需要关联分析，而非单点规则堆叠 |
| 37 | DroidGuard 可能承载的其他程序/任务 | 说明其用途可能超出单一 attestation；具体任务归属仍是作者研究判断 |
| 43–44 | 专用进程/边界讨论 | 进程边界与执行上下文是分析维度 |
| 49 | KeyStore 硬件证明 | 本地属性读取与可信硬件证明不是同一等级的证据 |

### 本项目允许得出的结论

1. Android 设备完整性研究可以组合静态文件/属性、运行时进程、系统调用、设备遥测和硬件证明等观察面。
2. 需要记录检查所观察的对象、实际调用、返回结果和证据来源。
3. 本地自报属性不能直接等同硬件信任；硬件证明需要验证证书链及挑战绑定。

### 本项目不得据此声称

- 该 2022 年 SafetyNet 研究完整描述当前 Play Integrity 的内部实现。
- 所有 Android/GMS 版本都执行相同检查。
- 本项目已经实现 DroidGuard 的 VM、动态字节码、服务端验证或硬件证明。
- 某个被观察到的文件路径或 syscall 本身就是有效风险判据。

## Source B — 用户提供的 GMS syscall trace

- 原文件：`gms_check_syscall.txt`
- 原始 SHA-256：`3424c074d163b2cac0a7005b9596ba01835811c17f91793579f9d155d662ad22`
- 原始大小：200,652 bytes
- 行数：1,574
- 内容性质：特定设备、系统/GMS 版本与采集时点的一份 syscall trace；不是 Google 官方规格。
- 公开仓库策略：保留原文件 hash、行数和脱敏摘录，不直接公开完整原始 trace。原文件包含瞬态 PID/TID、内存地址、GMS 私有缓存文件名和设备路径细节；需要原件时从原始会话材料取回并核验 hash。

详见 [GMS syscall trace observations](gms-syscall-observations.md)。

## Source C — 项目自己的真实设备证据

外部研究只能提出候选观察面，是否适用于本产品必须由本项目自己的普通 App 权限边界、真实云机/真机样本、误报反例与成本测量决定。

- 当前判据、规则版本和证据以仓库源码、`docs/evidence/`、CI 与正式 APK 为准。
- 研究拓扑中的“未实现”项不得出现在 README 的已支持能力或用户交付承诺中。
- 新检测点必须先说明具体风控威胁、普通 App 可操作性、真机误报风险、云机判别增益和性能/隐私成本。
