# B1 设计：统一结果模型与设备画像

> 依据：`docs/product-vision.md`、Issue #35（长期方向）、#24（技术演进路线）。
> 状态：**设计待评审**，本文档不包含实现。

## 1. 目标

把当前"判据行 + 报告"的输出，升级为**统一、版本化、机器可读**的测试结果模型，并引入设备画像。

B1 不新增检测能力，不改变任何判据语义。它解决的是长期资产问题：

- 同一个结论能被 CLI、App、Gate、报告、CI 一致消费
- 功能测试（后续阶段）与环境判据共用外壳，但**结论链分离**
- 历史结果可比较，规则变化不静默污染旧数据

## 2. 数据结构

### 2.1 测试结果记录（`tests[]`）

```json
{
  "test_id": "I05",
  "test_version": 1,
  "chain": "environment",
  "category": "environment/identity",
  "purpose": "系统属性是否残留虚拟 SIM 标识",
  "status": "FAIL",
  "legacy_verdict": "HIT",
  "info_reason": null,
  "applicable": true,
  "permission_state": "granted",
  "sources": [
    {"name": "getprop", "value": "count=75", "status": "OK"}
  ],
  "evidence": {"count": 75, "sample": "persist.radio.vsim.dbg.imei=3522…"},
  "failure_stage": null,
  "error_code": null,
  "duration_ms": null,
  "timeout_ms": null
}
```

字段约束：

| 字段 | 必填 | 说明 |
|---|---|---|
| `test_id` | 是 | 与 `score.CHECKS` 一一对应 |
| `test_version` | 是 | 单条判据语义版本，初始全为 1 |
| `chain` | 是 | `environment` / `capability`（B1 只产出 environment） |
| `status` | 是 | 五态语义见 2.3 |
| `legacy_verdict` | 环境链必填 | `HIT/MISS/INFO`，保留展示层兼容 |
| `info_reason` | `status=UNKNOWN` 时 | 原因码，见 2.4 |
| `sources` | 是 | 至少一项，记录来源与读取状态 |
| `evidence` | 否 | 结构化摘要，禁止放未脱敏原值 |

### 2.2 设备画像（`device_profile`）

```json
{
  "identity": {
    "manufacturer": "samsung", "brand": "samsung", "model": "SM-A5360",
    "device": "a53x", "board": "universal8825", "hardware": "s5e8825",
    "soc_claimed": "unknown", "soc_observed": "universal8825"
  },
  "system": {
    "android": "14", "sdk": 34, "build_id": "UP1A…",
    "tags": "release-keys", "security_patch": "2026-10-05"
  },
  "runtime": {"abis": ["arm64-v8a"], "selinux": "u:r:untrusted_app:s0", "uid": 10098},
  "collector": {"probe_version": "1.5.0", "ruleset": "1.1.0", "fingerprint": "39e2274d…"},
  "environment": {"kind": "container", "evidence": ["lxcfs", "cgroup-systemd"]}
}
```

画像只描述"看到了什么"，不做判定；`environment.kind` 仅供参考，**不进入评分**。

### 2.3 状态语义

| status | 含义 | 计入环境评分 |
|---|---|---|
| `PASS` | 执行完成，未命中 | 否（计入分母） |
| `FAIL` | 执行完成，命中 | 是 |
| `UNKNOWN` | 采集失败/权限不足/证据不足 | 否（不计分母） |
| `NOT_APPLICABLE` | 设备不具备该能力或前置条件不成立 | 否（不计分母） |
| `NOT_RUN` | 本次未执行 | 否（不计分母） |

环境判据的 `legacy_verdict` 映射：`HIT↔FAIL`、`MISS↔PASS`、`INFO↔UNKNOWN`。
**`INFO` 不映射 `NOT_APPLICABLE`**（已由 `tests/doc_rules_check.py` 强制）。

### 2.4 原因码

沿用 `docs/check-mapping.json` 的 `info_reason`：
`non_discriminative` / `insufficient_evidence` / `legacy_downgraded` / `permission_denied`。

## 3. 兼容与迁移

### 3.1 输出兼容

`score-zero.json` 新增 `tests[]` 与 `device_profile`，**保留** `rows[]` 与既有汇总字段。

- 旧消费者（`report_doc.py`、`validate.py`、App）不受影响
- 新消费者只读 `tests[]`
- 删除 `rows[]` 放到 B4 判据治理，届时升主版本

### 3.2 规则版本

B1 **不改判据语义**，因此：

- `RULESET_VERSION` 保持 `1.1.0`
- 规则指纹不变（`tests[]` 是输出层，不进入指纹）
- 基线无需重采

若实现过程中发现必须改语义，则单独提 Issue，走规则版本升级流程。

### 3.3 报告分区

`report_doc.py` 输出调整为三段：

```
## 环境判据（计分）
## 能力矩阵（不计分，B1 占位）
## 数据质量（采集覆盖度、UNKNOWN/NOT_APPLICABLE 数量、证据缺口）
```

环境段内容与现有报告一致，避免读者迁移成本。

### 3.4 Kotlin 侧

App 端 `Scorer.kt` 暂不改结构（仍输出旧结构给 UI）。

- B1 只要求 `tests/parity.sh` 继续通过（判据结论一致）
- App 输出 `tests[]` 排到 B3，避免一次改两端

## 4. 复用与成本

| 现有资产 | B1 如何处理 |
|---|---|
| `score.evaluate()` | 唯一判定入口，扩展为同时产出 `tests[]` |
| `report_doc.py` | 增加分段，不重写 |
| `validate.py` | 新增校验（见 5），复用现有框架 |
| `scripts/sync_docs.py` | 复用；映射增加 `chain` 字段 |
| `tests/parity.sh` | 不变（比对判据结论） |
| `evidence` 流水线 | 不变 |

工作量估算（不含评审）：

| 子任务 | 内容 | 预估 |
|---|---|---|
| B1a | `evaluate()` 产出 `tests[]` + `device_profile` | 1 天 |
| B1b | 报告三段式 + 模板 | 0.5 天 |
| B1c | `validate.py` 4 项新校验 + CI | 0.5 天 |
| B1d | 文档、样例 JSON、回归 | 0.5 天 |

引依赖：**无新增**。

## 5. 验收标准

1. 同一份样本：`tests[]` 46 条，`rows[]` 46 条，逐项 `status ↔ legacy_verdict` 可映射
2. `device_profile` 必填字段齐全，且只含已采集数据（不新增采集）
3. 报告三段式渲染正确，环境段行数与 `tests[]` 中 `chain=environment` 数量一致
4. `validate.py` 新增校验全过：
   - V15 `tests[]` ID 集合 == `CHECKS`
   - V16 `status ↔ legacy_verdict` 映射一致
   - V17 报告分段与 `chain` 分布一致
   - V18 `device_profile` 必填字段非空
5. 现有 parity / canary / 指纹 / Gate / 证据流水线**不回归**
6. 真实设备证据：两台设备各跑一次，`tests[]` 与旧结论逐项一致

## 6. 风险与回滚

| 风险 | 处理 |
|---|---|
| `tests[]` 与 `rows[]` 双份数据不一致 | V16 强制校验；两者由同一 `evaluate()` 产出 |
| 报告读者迁移成本 | 环境段保持现有结构，只加标题 |
| 后续 B2 来源矩阵与 `sources` 字段冲突 | `sources` 设计为数组，B2 直接扩展，不改结构 |

回滚：`tests[]` 为新增字段，回滚只需停止读取，不影响既有输出。

## 7. 不在 B1 范围

- 不实现能力测试（B3 之后）
- 不实现来源矩阵（B2）
- 不清理判据（B4）
- 不改 Kotlin 输出结构

## 8. 待确认

1. `rows[]` 保留到 B4 再删，是否同意
2. `device_profile.environment.kind` 是否需要（它容易诱导"自动判云机"，可先不输出）
3. 报告三段的顺序与环境段是否保持现状
