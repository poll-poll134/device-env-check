# 工程工具索引

> 本文件由 `scripts/gen_tooling_index.py` 生成，请勿手改；改脚本 docstring 后重新生成。
> 校验：`tests/tooling_index_test.py`

| 脚本 | 用途 |
|---|---|
| `scripts/artifact_manifest.py` | 构建产物清单：把"结果 ↔ 构建产物"绑定成可校验的 manifest |
| `scripts/assert_count_audit.py` | 断言数量审计：测试自报数量 vs 最新发布记录声称数量 |
| `scripts/attribution_run.py` | 客户现场多轮归因运行器（#156 P0） |
| `scripts/capability_trend.py` | 能力分层趋势（#88） |
| `scripts/coverage_report.py` | 证据覆盖度看板（#76） |
| `scripts/env_identity_diff.py` | 环境身份对比（判断两次采集是否同一环境） |
| `scripts/evidence_consistency.py` | 证据记录一致性审计：记录声明 vs 样本实际 vs 冻结重放 |
| `scripts/evidence_privacy_scan.py` | 证据/夹具隐私扫描：防止明文标识进入公开仓库 |
| `scripts/fence_discrimination.py` | 风控围栏判别力审计（P1） |
| `scripts/frozen_replay.py` | 冻结规则版本重放与四格矩阵（#156 P0 工具） |
| `scripts/gen_b1_example.py` | 生成 docs/b1-example.json：B1 结果模型的真实样例（供评审参考） |
| `scripts/gen_buildinfo_fingerprint.py` | 同步/校验 BuildInfo.RULESET_FINGERPRINT 与 score.py 计算值 |
| `scripts/gen_capability_inventory.py` | 生成 #162 Phase 2 源码级能力盘点：docs/research/capability-inventory.{json,md} |
| `scripts/gen_collect_key_map.py` | 生成 docs/collect-key-map.json：采集键 → 用途角色 |
| `scripts/gen_evidence_index.py` | 生成证据索引 docs/evidence-index.md（样例 ↔ 证据记录 ↔ 分数） |
| `scripts/gen_judge_keys.py` | 从 docs/collect-key-map.json 生成 App 侧判据依赖表（单一数据源，避免双份漂移） |
| `scripts/gen_platform_aliases.py` | 生成 docs/platform-aliases.json：平台别名表（实现常量的文档镜像） |
| `scripts/gen_rule_families.py` | 生成机器可读判据映射（#158 交付 2） |
| `scripts/gen_sources.py` | 从 docs/b1-design.md §11 生成 docs/sources.json（来源注册表） |
| `scripts/gen_tooling_index.py` | 生成工程工具索引（docs/tooling-index.md） |
| `scripts/generate_suggestions.py` | （缺少 docstring） |
| `scripts/kotlin_sources.py` | Kotlin/JVM 编译源集合（单一事实来源） |
| `scripts/make_evidence.py` | make_evidence.py —— 从一次真实运行生成复测记录 |
| `scripts/model_comparison_report.py` | 全量离线模型对照报告（#158 交付 5） |
| `scripts/public_history_scan.py` | 公开仓库历史敏感值扫描（#71 收尾 / 公开数据检查清单） |
| `scripts/release_compare.py` | 发布前后对比：把两次 score 结果的变化整理成可读摘要 |
| `scripts/release_preflight.py` | 发布前检查（release preflight） |
| `scripts/release_record_audit.py` | 历史发布记录审计：docs/releases/*.md ↔ docs/evidence/*-manifest.json |
| `scripts/release_smoke.py` | release_smoke.py —— 发布包设备验收（下载 → 校验 → 安装 → App 原生导出 → 校验） |
| `scripts/score_attribution.py` | 评分归因：对比两份原始采集，逐项解释相对指数差异（P0） |
| `scripts/score_comparability.py` | 跨规则集可比性判定（#197） |
| `scripts/score_model_preview.py` | 评分模型离线预览（#158 交付 3/4） |
| `scripts/signal_durability.py` | 判据信号耐久性分析（P1） |
| `scripts/signal_gap_audit.py` | 漏报面审计：找出「区分云机/真机但未被任何判据使用」的采集键（P1） |
| `scripts/stability.py` | stability.py —— 多轮运行稳定性分析 |
| `scripts/sync_docs.py` | sync_docs.py —— 从 score.py 的判据定义生成机器可读映射与文档数字 |
| `scripts/verify_release_assets.py` | 发布资产校验：下载并核对 GitHub Release 的 APK 哈希、SHA256SUMS、签名证书与版本号 |
