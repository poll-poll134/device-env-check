# GMS Phase 2 候选准入矩阵（#162）

> 机器可读版本：`docs/research/gms-phase2-candidate-matrix.json`（门禁校验字段完整性）。
> 基线：master @ 2026-12-08，规则集 1.3.3（计分 29），Phase 1/EC 已完成，不重复。

## 决策摘要

| 候选 | 决策 | 理由（最短） |
|---|---|---|
| **A. 动态模块与 executable mappings 关联** | **reject** | 普通 App 无公开 API 把 mapping 归属到模块加载来源；项目无 NDK/JNI；与 RI_MAPS 高度重叠且 Phase 1 已证明无独立增益 |
| **B. 探针自身制品身份与运行时完整性** | **prototype**（仅 package identity + artifact digest） | PackageManager/APK 文件均为公开接口，可对账发布资产；运行时代码身份无可靠接口 → 拆出 reject |
| **C. Keystore Key Attestation 信任链** | **research_only** | 本地无法验证信任根，必须服务端验签/吊销；超出 App-only 边界 |

## B 的拆分与边界

| 层 | 可行性 | 决策 |
|---|---|---|
| Package identity（包名/version/signer digest/installer） | API 28+/30+ 公开 | **prototype** |
| Artifact identity（base/split APK 路径 + SHA-256） | 自身 APK 可读 | **prototype**（上限 64MB/500ms） |
| Runtime code identity（运行时 DEX/native 与安装制品一致） | 普通 App 无可靠观测接口 | **reject**（不包装成已有能力） |
| Trust boundary | 本地可自报信息可被高权限环境伪造 | 报告必须注明，不声称硬件证明 |

## 原型验收

- 仅 opt-in、不改默认行为、不计分、不改指纹；
- 输出状态：`OK / UNSUPPORTED / PERMISSION_DENIED / NOT_FOUND / PARSE_ERROR / NOT_RUN`（只取实际适用）；
- 真机/云机/模拟器 + debuggable/split APK/多 signer 反例；
- base APK 摘要与发布资产 SHA-256 对账；签名摘要与发布证书一致；
- 与 S03/SI03/身份判据去重分析。
