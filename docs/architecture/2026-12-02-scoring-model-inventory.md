# 当前评分模型事实盘点（#158 交付 1）

> 范围：对照 **当前正式实现**（规则集 1.3.1）盘点数据流、状态语义、既有机器可读资产与缺口。
> 本文件**不提出算法**、不改评分行为；只为下一代评分架构设计提供可核对的地基。
> 交付 2（机器可读判据映射）见 `docs/rule-families.json` 与 `scripts/gen_rule_families.py`。

## 1. 数据流（当前实现）

```
设备采集（Android）
  apk/src/com/dsh/probe/MainActivity.java
  └─ 46 条判据依赖的采集键（getprop/procfs/sysfs/PackageManager/KeyStore/相机/传感器…）
        │  probe.txt（key=value，同一行格式）
        ▼
判定（Python 为唯一判定入口；Kotlin 为等价实现）
  score.py: evaluate(kv) → rows[(id, cat, name, verdict, detail)]
    verdict ∈ {HIT, MISS, INFO}；detail 为证据描述（已脱敏）
  apk/.../Scorer.kt: score(kv) → Result(items, hit, scored, collected, score, …)
        │
        ├─ 计分集合：score.py: scored_ids() = CHECKS − INFO − AVAILABILITY（固定 31）
        │             Scorer.kt: JudgeKeys.SCORED_IDS（由 scripts/gen_judge_keys.py 生成）
        ├─ 命中数：scored 中 verdict == "HIT" 的数量
        ├─ 相对指数：round((|scored| − hit) / |scored| × 100, 1)（App 一位小数）
        └─ 证据缺口：scored 中 verdict == "INFO" 的项（按未命中参与指数，报告单列）
        │
        ▼
报告与界面
  01-report.md / report_doc.py  ← 逐项表、证据缺口、命中证据解读、数据质量
  03-summary.txt               ← 4 行（model/score/hit/scored）
  Ui.kt 首页                   ← 相对指数、命中数、"共检查 N 项"、分组明细
```

### 1.1 关键代码锚点

| 职责 | 位置 |
|---|---|
| 判据定义（46 条） | `score.py:139 CHECKS`，`chk(...)` 逐条注册 |
| 固定 INFO 集合（11 条生效） | `score.py:42 INFO` |
| 采集可用性集合（4 条） | `score.py:50 AVAILABILITY` |
| 硬指标集合（7 条） | `score.py:41 HARD` |
| 固定计分集合 | `score.py:53 scored_ids()`；Kotlin `JudgeKeys.SCORED_IDS` |
| 证据覆盖判定 | `score.py:204 coverage()`；阈值 `JudgeKeys.EVIDENCE_KEY_RATIO=0.5`、`MIN_ASSESSABLE_RATIO=0.6` |
| Kotlin 评分 | `apk/.../Scorer.kt:97 score()`；`JudgeKeys.MAP` 为依赖键表 |
| 依赖键生成 | `scripts/gen_judge_keys.py` → `JudgeKeys.kt`（单一来源：`docs/collect-key-map.json`） |
| 报告结构校验 | `validate.py`（V1–V22）；`tests/*` 多处 |
| 报告数字口径 | `report_doc.py`、`apk/.../ReportContent.kt` |

## 2. 状态语义盘点

### 2.1 当前实现的三种 verdict

| verdict | 含义（实现事实） | 是否计分 | UI 记号 | 报告位置 |
|---|---|---|---|---|
| `HIT` | 判据函数判定风险成立 | 是（在 scored 集合内） | `✗ 命中（异常）` | 检出明细 |
| `MISS` | 判据函数判定不成立 | 是 | `✓ 未命中（正常）` | 未命中项 |
| `INFO` | 固定 INFO / 动态不可判定（H01、CAM01）/ 判据抛异常兜底 | **否** | `—` | 不计入统计项 + 数据质量 |

### 2.2 与 B1 结果模型（`docs/b1-example.json`）的映射

B1 定义了 `execution_status`、`collection_status`、`finding`、`legacy_verdict` 等字段；
当前评分链只消费 `legacy_verdict`（HIT/MISS/INFO）。B1 的 `UNKNOWN / NOT_APPLICABLE / NOT_RUN` **在 `tests[]` 中已存在**（`execution_status` + `result_reason`），
但**没有进入评分主链**：评分只读 `legacy_verdict`，INFO 一律按"未命中"处理。
"状态已经产出、但打分不使用"是 #158 要解决的核心缺口之一。

| B1 概念 | 评分链当前表现 |
|---|---|
| `finding=HIT/MISS` | 对应 verdict |
| `finding=UNKNOWN`（证据不足） | 被压成 `INFO`，在固定分母下按"未命中"参与指数 |
| `NOT_APPLICABLE` | 无独立状态；部分判据固定 `INFO` 表达 |
| `NOT_RUN` | 无独立状态；未执行与不可判定无法区分 |
| reason code | 固定 INFO 有 `rule_info_reason`（`INFO_REASON`/`check-mapping.json`）；动态 INFO 也有结构化 `result_reason`（如 CAM01=`permission_denied`、H01=`soc_missing`） |

## 3. 既有机器可读资产

| 文件 | 内容 | 生成方式 | 本次是否复用 |
|---|---|---|---|
| `docs/check-mapping.json` | 46 条判据：id/name/category/dimension/disposition/info_reason | `scripts/sync_docs.py` | ✅ 维度来源 |
| `docs/collect-key-map.json` | 采集键角色（judge/profile）与 used_by | `scripts/gen_collect_key_map.py` | ✅ 依赖键交叉校验 |
| `apk/.../JudgeKeys.kt` | 判据 → 依赖键、SCORED_IDS、AVAILABILITY | `scripts/gen_judge_keys.py` | ✅ 依赖键来源 |
| `docs/b1-example.json` | 统一结果模型样例（tests[] 全字段） | `scripts/gen_b1_example.py` | ✅ 状态语义对照 |
| `docs/coverage-disposition.json` | 证据缺口处置（16 项 + identity 6 项） | 手工维护 + 门禁 | ✅ 缺口语义 |
| `docs/ruleset-history.json` | 规则版本与指纹 | 手工维护 | ✅ 版本可比性 |
| **`docs/rule-families.json`（新增）** | 判据 → 风险主题/依赖键/同源组/验证状态/权重依据 | `scripts/gen_rule_families.py` | ✅ #158 交付 2 |
| `docs/platform-aliases.json` | SoC 平台别名 | 手工维护 | — |
| `docs/sources.json` | 判据来源声明 | `scripts/gen_sources.py` | — |

> 证据条件已写实：`required_keys_usable_ratio >= threshold`（阈值 0.5，来自 `score.coverage()`）。

## 4. 已知缺口（逐项给出代码位置）

| # | 缺口 | 具体位置 | 影响 |
|---|---|---|---|
| G1 | **缺失证据按"未命中"参与指数** | `score.py` 主流程 `scored ← scored_ids`；`hit ← verdict=="HIT"`；缺失项不入 hit | "没证据"与"确认无风险"不可区分，会低估风险（#156 直接相关） |
| G2 | **统一的"依赖键一半可用"启发式** | `score.py:204 coverage()`、`JudgeKeys.EVIDENCE_KEY_RATIO` | 46 条判据共用同一比例规则，未逐条证明适用 |
| G3 | **等权计数、无风险主题聚合** | 评分只数 `hit` 个数，不区分风险主题/严重度 | vsim 三条判据（I05/I06/I07）同根因却计 3 次 |
| G4 | **单条相对指数混合"风险"与"覆盖"** | `score.py` 仅用 coverage 决定 `assessable` 阈值；报告只给一个指数 | 用户易把指数读成安全等级 |
| G5 | **结构化原因存在但评分链不消费** | `score.py` 的 `tests[]` 已输出 `result_reason`（H01=`soc_missing`、CAM01=`permission_denied`、异常=`parse_error`）；但计分只读 `legacy_verdict`，把 INFO 当"未命中" | 原因可查却无法进入风险/覆盖计算；报告也不按原因聚合 |
| G6 | **INFO 集合在 Python/Kotlin 各写一份** | `score.py:42 INFO` 与 `Scorer.kt` INFO（Kotlin 11 项 vs Python 12 项，含 H04_OLD 占位） | 存在漂移风险（目前靠 parity 测试兜底）。**决策：H04_OLD 保留到下一次规则集升级**（删除会改变指纹，见 `tests/fingerprint_test.py` 的 LEGACY_INFO 注释） |
| G7 | **`HARD` 语义易被误读** | `score.py:41 HARD` | "无需基线"≠"不会误报"；文档已标注但仍需在模型规范中定义清楚 |
| G8 | **首页"共检查 31 项"术语歧义** | `Ui.kt` 首页 `共检查 ${r.scored} 项` | 采集 46 / 计分 31 容易被读成"只检查了 31 项"（已有可比性提示，但术语未改） |
| G9 | **可选专项诊断与核心链路边界靠约定** | `JudgeKeys.SCORED_IDS` 排除专项键；报告按 `PROBE_OPT_IN` 分段 | 结构上已隔离，但缺少"专项诊断永不进入评分"的机器断言（有测试，非 schema 级） |
| G10 | **没有不确定性输出** | 报告只有单一指数 + 覆盖百分比 | 无法表达"风险区间/未知权重" |

## 5. 与 #158 设计目标的对应

| #158 要求 | 当前状态 | 下一步 |
|---|---|---|
| A 证据与判据状态分离 | 三态 verdict；B1 状态未进入评分 | 在 `rule-families.json` 上扩展 `state_mapping` + 每判据完整性条件（设计文档） |
| B 固定权重与风险聚合 | 固定分母已实现；等权、无主题聚合 | 基于 `risk_families`/`related_groups` 设计聚合与去重规则（不实施） |
| C 不确定性与输出 | 无区间 | 设计"已确认风险/已确认未命中/未知权重"三分的离线原型 |
| D 评分边界与语义 | 专项诊断已隔离；可比性已在 v1.19.0 起标注 | 模型规范中固化术语 |

## 6. 边界声明

- 本盘点**不改变**任何评分、判据、采集或报告行为；
- 新映射文件不进入 `score.py` 判定路径，仅作为设计/文档/后续聚合的输入；
- 客户 Redmi 归因（#156）仍是最高优先级 P0；本文件不用于解释其 77/80/90.3。
