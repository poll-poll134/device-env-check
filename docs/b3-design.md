# B3 设计：测试与证据流水线（草案）

> 状态：**设计草案，待评审**。目标是把"结果可追溯、证据可复算、基线可版本化、设备差异可比较"
> 固化成流水线，而不是靠人肉记忆与临时命令。

## 1. 现状与差距

已有能力（B0/B1/B2 阶段交付）：

- 判据执行与评分：`score.py`（46 条判据、35 条计分、规则指纹）
- 证据生成：`scripts/make_evidence.py`（从产物计算，不手填）
- 证据校验：`tests/evidence_check.py`（哈希、commit 可追溯、数字可复算、规则版本一致）
- 基线：`baselines/*.json` + 基线真实性守卫（`compare_multi.py`）
- 跨设备分析：`matrix.py` / `trend.py`（按规则指纹分组）
- 交付脱敏：`deliver.py` + 公开仓卫士 `tests/plaintext_ident_test.py`
- CI：3 个 job（报告一致性/双实现/Gate），公开仓免费 runner

差距：

1. 构建产物（APK、探针版本）与结果之间只有证据文档人工记录，没有产物清单
2. 证据生成仍依赖本机（云机 ADB），CI 无法自动产证据
3. 基线没有"版本历史"，只有当前快照 + `baselines/archive/`
4. 跨设备样本固定为 2 台云机，缺少真实设备样本的持续接入
5. 历史回归靠工具手动跑，没有"每次发布自动对比上一版"的入口

## 2. 目标

1. 任一交付结果都能追溯到**确切构建产物**（APK SHA-256 + 探针版本 + 规则指纹）
2. 证据生成/校验/入库是一条命令链，且能在本机与 CI 复用
3. 基线可版本化、可比较、更替有记录
4. 跨设备样本（云机 + 真机）用同一套样本格式，差异可查询
5. 发布时自动生成"本次 vs 上一版"的历史回归摘要

## 3. 设计

### 3.1 构建产物清单（本分支已实现）

新增 `scripts/artifact_manifest.py`：

- 从 `apk/out/app-release.apk`、`score.py` 指纹、`PROBE_VERSION` 生成 `manifest.json`
- 字段：`apk_sha256`、`apk_size`、`probe_version`、`ruleset_version`、`ruleset_fingerprint`、`git_commit`、`built_at`
- 证据文档直接引用 manifest，不再手写 APK 哈希

### 3.2 证据流水线

```
build（产物）→ install/run（云机）→ score --json → make_evidence → evidence_check → 入库
```

- 入口：`scripts/evidence_run.sh <serial>`（封装现有 run.sh + make_evidence + 校验）
- CI 边界：CI 只跑静态检查（证据完整性/可复算/卫士）；设备步骤需要 ADB，保留为本机手工触发
- 每次发布必须附 1 份真机或云机证据；证据与 manifest 一起提交

### 3.3 基线版本注册表

- `baselines/registry.json`：每次基线更新记录 `{model, ruleset_fingerprint, captured_at, device_kind, source_evidence}`
- 基线更替必须同 PR 更新 registry 与 `baselines/<model>.json`
- 旧基线移入 `baselines/archive/` 并登记；`compare_multi.py` 只接受 registry 内的基线

### 3.4 跨设备样本

- 样本目录统一为 `samples/<device_kind>/<model>/`（云机/真机同一格式）
- `matrix.py` 增加"样本来源"列（本机证据 / 云端证据）
- 真机样本在设备空闲窗口补采，不阻塞其它工作

### 3.5 历史回归（本分支已实现）

- `scripts/release_compare.py --prev <基线> --cur <新结果>`：输出分数/命中/判定变化清单，
  规则版本不同时拒绝比较
- 发布 PR 必须附该摘要；规则版本变化时明确标注"不可比"

### 3.6 安全与脱敏

- 公开仓卫士拦截明文标识（已实现）
- 交付/证据入库前必须过 `deliver.py --check` 与 `repo_id_check.py`

## 4. 验收标准（草案）

1. 任一证据文档都能回溯到一份 manifest（APK SHA/探针版本/指纹一致）
2. 证据链一条命令跑通，失败时明确停在哪一步
3. 基线 registry 与基线文件一致，旧基线有归档记录
4. 发布对比脚本能输出可读的变化摘要，规则版本变化时拒绝比较
5. 历史结果按规则指纹分组，不混合不同规则版本
6. 公开仓卫士与证据校验在 CI 常驻
7. 不引入付费基础设施；设备证据仍由本机/云机产生

## 5. 非目标

- 不建设常驻设备农场/自托管 runner（成本与维护不允许）
- 不做服务化平台、看板、团队协作（平台化留到真实需求出现）
- 不改变判据语义（规则变化走既有版本流程）

## 6. 待裁定

| 项 | 说明 |
|---|---|
| 样本目录是否迁移到 `samples/` | 会动现有 `out/` 约定，需确认 |
| 基线 registry 是否强制 | 强制会让每次基线更新多一步 |
| 证据保留周期 | 仓库内保留最近 N 份还是全量 |
