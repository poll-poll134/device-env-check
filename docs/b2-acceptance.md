# B2 验收对照（设备身份多观察面一致性）

> 范围：`docs/b2-design.md` 所述 B2 第一增量（身份一致性计算、报告小节、validate V21、别名表文档）。
> 不改判据语义与规则指纹；不新增采集。

## 1. 交付物

| 文件 | 作用 |
|---|---|
| `score.py` | `identity_consistency()`：16 类事实、三态结论、别名组、指纹分解；`--json` 增加 `identity_consistency` |
| `report_doc.py` | 报告「环境判据」后新增「身份多来源一致性（不计分）」小节 |
| `validate.py` | V21：报告小节与 JSON 一致（校验项 26 → 27） |
| `docs/platform-aliases.json` | 平台别名组 + Android↔SDK 映射（`scripts/gen_platform_aliases.py` 生成/校验） |
| 测试 | `tests/b2_identity_test.py` |

## 2. 验收标准逐项对照（设计 §6）

| # | 标准 | 状态 | 证据 |
|---|---|---|---|
| 1 | 每事实有 conclusion 与 sources，status 合法（14 类，含 release_sdk） | 通过 | `b2_identity_test`：结构/来源字段/汇总计数一致 |
| 2 | 单来源必须 insufficient | 通过 | "单来源事实为 insufficient" |
| 3 | 权限拒绝不得计入冲突 | 通过 | 掩码/`ERR` 值不参与比较；真机样本 0 冲突 |
| 4 | 真实数据实测（真机零误报 + Redmi release 冲突） | **通过（v1.6.0 APK）**：真机 PJA110 冲突 0；Redmi 冲突 2（android_release / display_resolution） | 真机 PJA110：conflict=0；Redmi：`android_release` 冲突（14 vs 12） |
| 5 | 指纹分解可解释 | 通过 | 8 段分解与 `B_*` 逐段比对测试 |
| 6 | ruleset 指纹与 tests[] 不变 | 通过 | "规则指纹未变""tests[] 不含 identity_consistency" |
| 7 | 真机样本零误报冲突 | **通过**：PJA110 真机实跑 0 冲突 | 真机 fixture：conflict=0 |
| 8 | 报告小节与 JSON 一致 + V21 | 通过 | `b2_identity_test`：报告/V21 断言；云机 validate 27 项 |
| 9 | 输出层脱敏（canary） | 通过 | "敏感来源输出已脱敏"；canary 全过 |

## 3. 云机实测（B2 分支）

| 云机 | 一致 | 冲突 | 证据不足 | validate |
|---|---|---|---|---|
| SM-A5360 | 9 | 0 | 4 | 27 项通过 |
| Redmi K30 | 9 | 1 | 3 | 27 项通过 |

Redmi 冲突行：
- `android_release`（`B_RELEASE`=14 vs `FP_RELEASE`=12）
- `display_resolution`（系统 1080x1920 vs vendor 720x1280@60）

## 4. 未覆盖项 / 待裁定

| 项 | 说明 |
|---|---|
| 真机设备窗口 | 真机 fixture 验证零误报；真机实跑待设备空闲 |
| 别名表位置 | 当前为"实现常量 + 生成 JSON 文档"；若裁定运行时读取 JSON 需调整 |
| 报告位置 | 当前在"环境判据"后、标记不计分；需确认 |
| 新平台收录流程 | 未收录平台 → `conflict(alias_unknown)`，收录需改 `PLATFORM_ALIASES` 并重生成文档 |

## 5. v1.6.0 APK 交付验证（#73）

B2 身份一致性已进入 Android App：

- **UI**：v1.6.1 起首页只在存在已确认冲突时显示「发现 N 项身份冲突：<fact>」；不再展示「证据不足」计数（未知=采集缺陷，完整信息只进导出报告）
- **导出报告**：`01-report.md` 含「身份多来源一致性（不计分）」段（冲突来源值已脱敏）
- **实机证据（v1.6.0，零权限）**

| 设备 | 一致 | 冲突 | 证据不足 | 冲突事实 |
|---|---|---|---|---|
| OnePlus PJA110（真机） | 11 | 0 | 5 | —（无身份冲突误报） |
| SM-A5360（云机，零权限） | 12 | 0 | 4 | — |
| Redmi K30（云机，零权限） | 11 | 2 | 3 | `android_release`、`display_resolution` |

App 与 CLI 的 16 类事实结论逐项一致（parity 对拍覆盖 7 个 fixture）。

## 真机基线维护（2026-12-02）

规则集升级会改变判据语义，`baselines/real-*.json` 必须同步刷新，否则 `compare_multi.py`
会以"规则指纹不符"拒绝计算判别力（工具静默不可用）。

- 当前基线：`baselines/real-PJA110.json`（OnePlus PJA110 / 规则集 1.3.1 / `8a6f171513c2ed81`，
  零权限 31/0/100.0，来源 `docs/evidence/2026-12-02-real-pja110-v1180.md`）
- 门禁：`tests/baseline_fingerprint_test.py`（指纹/版本一致 + `compare_multi` 冒烟）
- 刷新方式：真机运行 `./run.sh --serial <serial> --set-baseline`，或从复测证据的
  `score-zero.json` 复制（必须是 score.py 产物，含 rows/tests/ruleset）
