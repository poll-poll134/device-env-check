# B1 验收对照（统一结果模型与设备画像）

> 范围：`docs/b1-design.md` 所述 B1 阶段（结果模型 `tests[]`、`device_profile`、
> `environment_assessment`、报告三段式、validate V15–V20）。
> 规则语义未变（当时 `RULESET_VERSION` 为 1.1.0，历史指纹见 docs/ruleset-history.json），本阶段不重采基线。

## 1. 交付物

| 文件 | 作用 |
|---|---|
| `score.py` | `test_rows()` / `legacy_verdict()` / `device_profile()` / `environment_assessment()` / `load_result()`；`--json` 增加 `tests[]`、`device_profile`、`environment_assessment` |
| `docs/sources.json` | 来源注册表（31 个），由 `scripts/gen_sources.py` 从设计 §11 生成 |
| `docs/collect-key-map.json` | 采集键用途表（judge / profile / diagnostic），由 `scripts/gen_collect_key_map.py` AST 推导 |
| `docs/b1-example.json` | 可校验的结果模型样例，由 `scripts/gen_b1_example.py` 生成 |
| `report_doc.py` | 报告三段式：环境判据（计分）→ 能力矩阵（B1 占位）→ 数据质量 |
| `validate.py` | 新增 V15–V20（校验项 20 → 26） |
| 测试 | `tests/b1_model_test.py`、`tests/b1_report_test.py` |

## 2. 验收标准逐项对照（设计 §6）

| # | 标准 | 状态 | 证据 |
|---|---|---|---|
| 1 | `tests[]` 与 `rows[]` 各 46 条、`test_id` 一一对应 | 通过 | `b1_model_test`："46 条 tests[]""ID/顺序与 rows[] 一致" |
| 2 | `legacy_verdict` 可由状态派生 | 通过 | `b1_model_test`："legacy_verdict 映射正确"；`validate` V16 |
| 3 | 环境链无 `outcome`、能力链无 `finding` | 通过 | `b1_model_test`："环境链记录不出现 outcome 字段"（B1 无能力链记录） |
| 4 | 两类原因码不互相污染 | 通过 | `b1_model_test`："两类原因码不共存""UNKNOWN 不带规则原因码" |
| 5 | `sources` 均存在于注册表 | 通过 | `b1_model_test`："REQUIRES 的来源均已注册"；`validate` V19 |
| 6 | `tests[].evidence` 无明文敏感值 | 通过 | B1 `evidence` 为占位 `null`；`validate` V20 对 `tests[]` 全文扫描 14~16 位明文 |
| 7 | `device_profile` 字段对象与状态合法 | 通过 | `b1_model_test`："结构合法""unknown 占位归一""缺失 → NOT_COLLECTED""权限拒绝 → DENIED"；`validate` V18 |
| 8 | `environment_assessment` 带版本/证据且不进评分 | 通过 | `b1_model_test`："只留 schema"；字段含 `rule_version`/`evidence`，不进入 `score` 计算 |
| 9 | 报告三段式；环境段行数 == `chain=environment` 数量 | 通过 | `b1_report_test`："分段顺序""环境段逐项行数 == 46"；`validate` V17 |
| 10 | V15–V20 全过 | 通过 | `validate` 输出 26 项 PASS（含 V15–V20） |
| 11 | 既有 parity / canary / 指纹 / Gate / 证据流水线不回归 | 通过 | `scripts/check_all.sh` 全过（含 parity、mutation、canary、Gate、证据完整性） |
| 12 | 两台设备各跑一次，`tests[]` 与旧结论逐项一致 | **通过（v1.6.0 APK 三设备）**：PJA110 真机 / SM-A5360 云机 / Redmi 云机；App 导出的设备画像、数据质量段与 CLI 逐项一致 | 清理前原始实测：A53 14/35/60.0；Redmi 21/34/38.2。**公开前清历史后**归档样例中 IMEI 被替换为 `***REMOVED***`，`I07` 相应变为 MISS：A53 12/35/65.7；Redmi 19/34/44.1（原始实测结论见 `docs/evidence/`）。两台云机的 `COMPLETED` 记录与 `rows[].verdict` **逐项一致**；`UNKNOWN` 差异均为预期：`H01`（旧 INFO → topology_missing）、`ATT01`（旧 MISS → timeout）。真机复测待设备窗口 |
| 13 | 46 条判据逐条标注来源与可判定性 | 通过 | `REQUIRES` 46 条、`JUDGES_AVAILABILITY` = K04–K07；`b1_model_test` 与设计 §14.7 双向一致 |
| 14 | `H01` 动态 INFO → `UNKNOWN + soc_missing/topology_missing` | 通过 | `b1_model_test`："H01 无 SoC → soc_missing""有 SoC 无拓扑 → topology_missing" |

## 3. 测试矩阵

| 文件 | 覆盖 |
|---|---|
| `tests/b1_model_test.py` | 结果模型/逐值规则/元数据一致性/画像/字段约束/样例 |
| `tests/b1_report_test.py` | 报告三段式/环境段行数/数据质量段/validate V15–V20 输出 |
| `tests/validate_count_test.py` | 校验项数量（README / docstring / 实际）一致 |
| `scripts/check_all.sh` | 全量本地检查（含上述所有测试） |

## 4. 兼容性与回滚

- `rows[]`、汇总字段、`ruleset` 指纹均保持；旧消费者与证据流水线不受影响
- 如需回滚：停止读取 `tests[]`/`device_profile` 即可；`--json` 的旧字段语义未变
- 删除 `rows[]` 属 B4 主版本变更，不在 B1

## 5. 未覆盖项

| 项 | 说明 |
|---|---|
| 真机证据 | 两台云机已验证；真机被其他项目占用，需窗口后补一次 |
| `test_version` 纳入指纹 | 设计中列为待裁定项；当前未纳入（纳入需重采基线） |
| `environment_assessment.kind_hint` | B1 按设计保持"只留 schema"，不产生值 |
| `NOT_APPLICABLE` | B1 不产出，保留为 B4 扩展位 |
| `evidence` 结构化 | B1 为占位 `null`，B2 起逐步填充 |

## 6. v1.6.0 APK 交付验证（#73）

B1 能力已进入 Android App，而不仅是 CLI：

- **UI**：结果显示页展示 `探针 v1.6.1 · 规则 1.1.0`；v1.6.1 起首页不再展示「数据质量/证据不足」（未知=采集缺陷，完整清单只进导出报告，见 `docs/design/ui-confirmed-findings.md`）
- **导出报告**：`01-report.md` 含「设备画像（观察事实）」与「数据质量」两段
- **版本/构建常量**：`BuildInfo` ↔ `AndroidManifest` ↔ `score.py` 由 `tests/version_parity_test.py` 守护
- **实机证据（v1.6.0，零权限）**

| 设备 | 采集 | 计分 | 命中 | 相对指数 | 数据质量段 |
|---|---|---|---|---|---|
| OnePlus PJA110（真机） | 46 | 34 | 0 | 100.0 | 证据不足 12（CAM01/R01 权限拒绝） |
| SM-A5360（云机，零权限） | 46 | 34 | 13 | 61.8 | 证据不足 12 |
| Redmi K30（云机，零权限） | 46 | 33 | 20 | 39.4 | 证据不足 13 |

App 导出与 CLI 复算逐项一致；三份交付包均通过敏感值扫描。

- 授权模式：云机 SM-A5360 已验证（与零权限一致）；**真机 PJA110 NOT_RUN**（该机 adb shell 无
  `GRANT_RUNTIME_PERMISSIONS`，App 不主动申请权限，需人工在系统设置授权后复测）。
