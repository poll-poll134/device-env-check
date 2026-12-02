# B2 设计：设备身份多观察面一致性（草案）

> 状态：**设计草案，待评审**。本文档只定义"同一事实的多来源比对"，不新增判据、不改评分。
> 前置：B1 统一结果模型（`docs/b1-design.md`）。B2 的输出是**派生结论**，与 `tests[]` 分离。

## 1. 目标与边界

目标：对同一身份事实（型号、品牌、设备代号、SoC 平台、系统版本、补丁、内核、指纹构成）
建立来源矩阵，给出 `consistent` / `conflict` / `insufficient` 的明确结论，用于发现"说法不一致"的伪装。

边界（明确不做）：

- **不把"缺失/权限拒绝"当作冲突**：只有一个来源可用时结论必须是 `insufficient`
- **不猜测**：未知平台、未收录别名不强行归类，保持 `insufficient` 并记录原因
- 不新增采集、不改现有 46 条判据与评分、不影响 `ruleset` 指纹
- 不输出"自动判云机"的单一结论（避免两条结论链混用）

## 2. 事实与来源矩阵

事实（fact）与当前探针实际可得的来源：

| fact | 来源（键） | 归一化 |
|---|---|---|
| `model` | `B_MODEL`、`F_DT_MODEL`、`N_DT_MODEL` | trim、大小写不敏感、空白折叠 |
| `device_name` | `S_DEVICE_NAME`（市场名，**不与 model 比对**） | 单独事实，通常单来源 → `insufficient` |
| `brand` | `B_BRAND`、`B_MANUFACTURER` | 同上（两者是不同事实的候选，见 §3.2） |
| `device_codename` | `B_DEVICE`、`B_BOARD`、`B_PRODUCT` | trim、小写 |
| `soc_platform` | `B_SOC_MODEL`、`G_ro_board_platform` | 见 §3.3（平台别名表） |
| `hardware_vendor` | `B_HARDWARE`、`G_ro_hardware` | trim、小写 |
| `gpu_renderer` | `G_RENDERER`、`G_persist_gpu_renderer` | 只取渲染器名（`|` 前），trim、小写 |
| `display_resolution` | 系统宽×高、`G_persist_vendor_resolution_main` | 去掉 `@刷新率`，trim、小写 |
| `android_release` | `B_RELEASE`、`FP_RELEASE` | trim、小写 |
| `release_sdk` | `B_RELEASE` → `B_SDK` | 按 Android↔SDK 映射表判定（如 14↔34）；表未收录 → `insufficient(release_not_in_map)` |
| `security_patch` | `B_SECPATCH`、`G_ro_build_version_security_patch` | 日期格式归一（`YYYY-MM-DD`） |
| `kernel_version` | `F_PROC_VERSION`、`N_PROC_VERSION`、`X_TRI_VERSION`（native 分支） | 提取 `x.y.z` 前缀比较 |
| `fingerprint` | `B_FINGERPRINT` 与 `B_BRAND`/`B_DEVICE`/`B_RELEASE`/`B_ID`/`B_INCREMENTAL` | 按 `brand/product/device:release/id/incremental:type/tags` 分解后逐段比对 |

来源优先级：仅用于报告展示顺序（Build > props > procfs > native），**不参与判定权重**。

## 3. 比较规则

### 3.1 可用性

每个来源先归一为 `{value, status}`，status ∈ `OK / MISSING / DENIED / ERROR`（与 B1 `collection_status` 一致）：

- `OK` 才参与比较
- `MISSING`/`DENIED`/`ERROR` 只记录，不构成冲突

### 3.2 同一事实的定义

- `brand` 与 `manufacturer` **不是同一事实**（Redmi vs Xiaomi 属正常父子关系），不比对
- `model` 允许别名表：如 `SM-A5360` 与 `SM-A5360x` 视为同型（别名在文档中维护，未收录视为不同值 → `conflict` 并给出原文，由报告读者判断）

### 3.3 SoC 平台

- 平台串做"字母+数字"归一：`SM7150` ↔ `sm7150`
- `B_SOC_MODEL` 与 `G_ro_board_platform` 常出现同一芯片的平台名差异（`sm6150` vs `SM7150`），
  **不直接判冲突**：先查“平台别名表”（文档维护，如 sm6150/sm7150 同属 SM7150 平台组），
  未收录时给 `insufficient` 并标记 `alias_unknown`
- `F_CPU_PARTS` 不参与字符串比较，只用于"拓扑宣称"类判据（已由 H01 处理）

### 3.4 指纹分解

`B_FINGERPRINT` 形如 `Brand/product/device:release/id/incremental:type/tags`。
逐段与对应事实比对；任一段不一致 → `conflict` 并列出差异段。

## 4. 结论语义

每个 fact 输出：

```json
{
  "fact": "model",
  "conclusion": "conflict",
  "sources": {
    "B_MODEL": {"value": "SM-A5360", "status": "OK"},
    "F_DT_MODEL": {"value": "rk3588-evb", "status": "OK"}
  },
  "detail": "2 个可用来源不一致"
}
```

- `consistent`：≥2 个可用来源且归一后相同
- `conflict`：≥2 个可用来源且归一后不同
- `insufficient`：可用来源 <2，或平台/别名未知无法比较（附 `reason`）

## 5. 输出结构

`score --json` 增加字段（不影响现有字段）：

```json
{
  "identity_consistency": {
    "facts": [ ...每 fact 一条... ],
    "summary": {"consistent": 3, "conflict": 1, "insufficient": 4}
  }
}
```

- 该字段**不进入评分**，与 `tests[]` 互不影响
- 报告"环境判据"段后新增小节「身份多来源一致性（不计分）」，列出 conflict 详情与 insufficient 原因

## 6. 验收标准（草案）

1. 每个 fact 都有 `conclusion` 与 `sources`，status 取值合法
2. 单来源事实必须是 `insufficient`，不得判 `consistent`
3. 权限拒绝（如 `N_DT_MODEL=ERR:EACCES`）不得计入冲突
4. 真实数据实测（先记录再固化为断言）：
   - 真机（PJA110）不得出现误报冲突（`model` 为 `insufficient`，市场名不参与比对）
   - Redmi 云机实测发现 `android_release` 冲突（`B_RELEASE=14` vs 指纹释放版 `12`）——这正是 B2 要暴露的"说法不一致"
5. 指纹分解结果与 `B_*` 字段逐段可解释
6. `ruleset` 指纹与 `tests[]` 不变；旧消费者不受影响
7. 真机样本上不得出现误报冲突
8. 报告"身份多来源一致性"小节与 JSON 一致；`validate` V21 通过
9. 输出层脱敏：JSON/报告中不出现明文敏感值（canary 通过）

## 7. 非目标 / 待裁定

| 项 | 说明 |
|---|---|
| 平台别名表维护位置 | 建议 `docs/platform-aliases.json`（受控、可测试），待确认 |
| `android_release ↔ SDK` 映射表范围 | 建议只收录当前支持的 Android 12–16 |
| 报告位置 | 建议放在"环境判据"小节内、标记不计分；待评审 |
| 是否影响 `environment_assessment` | 建议不合并：一致性是"独立派生结论"，与 kind_hint 分开 |

## 5. 缺口处置（#76 联动）

所有 `insufficient` / `conflict` 事实必须在 `docs/coverage-disposition.json` 的
`identity.dispositions` 中登记原因与动作（`tests/coverage_gate_test.py` 门禁），
不允许长期悬空。当前登记：

| fact | 原因类别 | 处置 |
|---|---|---|
| `device_name` | design_expected | S_DEVICE_NAME 是用户可改名，不与 model 比对 |
| `model` | permission_limited | 零权限真机仅 Build.MODEL 可用 |
| `soc_platform` | vendor_api_missing | 云机 ro.soc.model 缺失，仅 board.platform |
| `gpu_renderer` | vendor_api_missing | 云机 EGL 初始化依赖，偶发单来源 |
| `display_resolution` | vendor_api_missing | 零权限真机属性不可读 |
| `kernel_version` | resolved | 已补 N_UNAME / SYS_OS_VERSION 交叉来源 |
