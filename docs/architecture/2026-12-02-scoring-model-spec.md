# 下一代评分模型规范（#158 交付 3，设计稿）

> 状态：**设计稿，未实施**。本文不改变规则集 1.3.1 的任何行为；正式评分仍按 `score.py` 当前逻辑。
> 输入：`docs/architecture/2026-12-02-scoring-model-inventory.md`（事实盘点）、
> `docs/rule-families.json`（判据 → 风险主题映射）、
> `scripts/score_model_preview.py`（单样本预览）、`scripts/model_comparison_report.py`（全量对照，
> 输出 `docs/architecture/2026-12-02-model-comparison.md`）。

## 1. 目标与非目标

**目标**
1. 把"证据不足（UNKNOWN）"与"确认未命中（MISS）"分离，不再让缺失证据伪装成安全。
2. 同一根因的多条判据（如 vSIM 的 I05/I06/I07）在聚合时**不重复放大**。
3. 输出同时表达**风险**、**证据覆盖**与**不确定性**，且三者不合成一个伪精确总分。
4. 权重可审计：没有依据时保持等权并明确标注未校准。

**非目标**
- 不引入概率/置信度数字，除非有统计依据（当前没有）。
- 不改变采集面、不新增判据、不改变可选专项诊断边界。
- 不用于解释客户 Redmi 77/80/90.3（#156 仍是唯一最高优先级，需客户原始数据）。

## 2. 判据状态（扩展 B1，不替换）

| 状态 | 含义 | 计分参与方式 |
|---|---|---|
| `HIT` | 有足够证据支持风险成立 | 计入风险 |
| `MISS` | 有足够证据支持风险不成立 | 计入"确认安全" |
| `UNKNOWN` | 证据不足/来源不完整/无法可靠判断 | **单独计入未知权重**，不并入 MISS |
| `NOT_APPLICABLE` | 可信证据确认不适用（如设备无该能力） | 移出分母（固定规则集层面预先声明） |
| `NOT_RUN` | 本轮未执行（opt-in 未开启等） | 移出分母，并记录原因 |

说明：B1 已在 `tests[]` 输出 `execution_status/finding/result_reason`；本规范只要求在**评分**中使用这些字段，
不新增采集。

**UNKNOWN 的推导（关键）**：状态不能只看 `evaluate()` 的 verdict——现行实现里，证据缺失时判据函数可能返回 `MISS`
（例如属性 `ABSENT` 被当作"不成立"）。预览脚本按**依赖键可用性**重新推导：

```
可用依赖键比例 ≥ 阈值(0.5) → HIT/MISS 可判定
否则                        → UNKNOWN（无论 verdict 是 MISS 还是 INFO）
```

这使 `I04`（OTA 属性 ABSENT）、`I10`（fake_sensor 缺失）等从"确认安全"变回"未知"：
云机 3878 的未知项由 1 个（仅 CAM01）变为 3 个（I04、I10、CAM01）。

### 2.1 可判定性条件（逐判据，替代统一比例）

当前实现用「依赖键可用比例 ≥ 0.5」统一判定（缺口 G2）。本规范要求逐判据声明：

```json
{
  "rule_id": "CAM01",
  "required_keys": ["CAM_FRAMES"],
  "completeness": {"mode": "all_present", "keys": ["CAM_FRAMES"]},
  "state_mapping": {"present_and_valid": "HIT/MISS", "permission_denied": "UNKNOWN",
                    "timeout": "UNKNOWN", "not_supported": "NOT_APPLICABLE"}
}
```

`mode` 允许：`all_present` / `any_present` / `ratio>=k` / `custom(reason)`。
未逐判据证明前，沿用 `ratio>=0.5` 但必须标注 `heuristic: true`（`rule-families.json` 已如此标注）。

## 3. 聚合与去重

### 3.1 固定总权重

规则集版本固定判据集合与权重（默认等权 1），**分母不随单轮采集变化**；UNKNOWN 保留在分母中但单独计量。

### 3.2 主题级聚合（去重）

`docs/rule-families.json` 定义 9 个风险主题与 9 个同源组。聚合规则：

1. 同一同源组内多条 HIT → 该主题记 1 次命中，其余为"附加证据"（记录数量，不重复加权）。
2. 主题内不同根因的判据可各自贡献（例如 `build_provenance` 同时命中 test-keys 与 OTA 内网，属两个子问题）。

离线预览已量化当前实现的重复放大：

| 样本 | 命中数 | 主题命中数 | 重复放大 |
|---|---|---|---|
| 云机 3878（2026-12-02） | 8 | 5 | **3** |
| 归档 Redmi 容器 | 20 | 8 | **12** |
| 真机 PJA110 | 0 | 0 | 0 |

（复现：`python3 scripts/score_model_preview.py docs/evidence/data/v1180-cloud-3878-1202-probe.txt ...`）

### 3.3 三个视图（并存，不合并）

| 视图 | 定义 | 用途 |
|---|---|---|
| 当前指数（legacy） | `(D − hits) / D` | 仅用于与历史版本对照；继续标注"规则集内相对指数" |
| 证据区间 | 安全下限 `(D − hits − unknown)/D` ~ 上限 `(D − hits)/D` | 表达"未知可能落在哪" |
| 主题聚合指数 | `(F − family_hits) / F` | 表达"独立风险主题层面还剩多少" |

**禁止**把三者加权成一个总分；报告并列呈现，并说明各自含义。

## 4. 权重原则

1. 默认等权 1，`weight_basis: equal_uncalibrated`。
2. 任何非等权都必须给出依据（真实样本统计 / 明确安全定义 / 可复核专家规则），并在 `ruleset-history` 记录。
3. 当前**不存在**校准数据，因此不引入概率、置信度或小数系数（防止伪精确）。
4. `HARD` 集合语义固定为「无需真机基线即可判定」，**不等于**"不会误报"。

## 5. 不确定性表达

- 区间 `[lower, upper]` 是**边界**（未知按风险 vs 未知按安全），不是统计置信区间；文案必须写明。
- 若证据覆盖低于阈值（现状 0.6），只显示"证据不足，无法形成可靠评价"，**不显示任何数值视图**
  （预览脚本对 `probe-minimal.txt` 即抑制全部数值，并列出 31 个未知项）。
- 必须同时显示：规则集版本+指纹、计分项数、未知项及 `result_reason`、覆盖面。
- 相对指数/区间只允许在同一规则集指纹内比较（v1.19.0 起报告已标注）。

## 6. 输出契约（提案，版本化）

```json
{
  "model_version": "2.0.0-preview",
  "ruleset": {"version": "1.3.1", "fingerprint": "8a6f171513c2ed81"},
  "weights": {"model": "equal_uncalibrated", "total": 31},
  "views": {
    "legacy_index": 74.2,
    "safety_range": [71.0, 74.2],
    "family_index": 44.4
  },
  "counts": {"scored": 31, "hit": 8, "miss": 22, "unknown": 1},
  "unknown": [{"rule_id": "CAM01", "reason": "permission_denied"}],
  "families": [{"family": "virtual_sim", "state": "HIT", "evidence": ["I05","I06","I07"]}],
  "coverage": {"ratio": 0.87, "assessable": true}
}
```

约束：`views` 只增不改语义；`legacy_index` 永久保留以便历史对照；`unknown` 必带原因码。

## 7. 迁移与兼容

1. 先以 `--model-preview`（离线脚本）跑历史证据，产出对照表，不进 APK/CLI 默认输出。
2. 规则集升级到 2.0.0 时，`legacy_index` 保留；报告同时展示两个视图并解释差异。
3. 历史分数只按各自规则集指纹比较（已有 `ruleset-history.json` 与门禁）。

## 8. 验收（设计阶段）

- 事实盘点中的 10 项缺口：每项要么在本规范中被覆盖，要么明确"不在本轮解决"。
- `rule-families.json` 覆盖 46 条判据、9 主题、9 同源组（已达成）。
- 离线预览脚本可复现 §3.2 的重复放大数字（已达成）。
- **不修改** `score.py` 判定、分母、报告指数或 APK 行为（当前状态即如此）。

## 9. 明确不在本设计内

- 概率化风险评分 / 机器学习权重
- 采集面扩展（新属性、新 API、新硬件能力）
- 可选专项诊断进入核心评分
- 用本模型解释客户历史分数（#156 范围，需客户原始数据）
