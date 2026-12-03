# 证据记录一致性审计

> 工具：`scripts/evidence_consistency.py`（只读）；门禁：`tests/evidence_consistency_test.py`（抽样 5 份）。
> 目的：确认每份证据记录里的**探针版本、规则集指纹、计分/命中/指数**与"该记录 commit 时点的代码"一致。

## 审计方法

1. 从记录解析：`代码 commit`、`探针版本`、`规则集版本/指纹`、`采集/计分/命中/相对指数`、引用样本
2. 用 `git worktree` 检出该 commit，调用**该 commit 自带** `score.py` 重放样本（不用就近 tag，避免代码漂移）
3. 对比：记录分数 == 重放分数；记录指纹 == 该 commit 计算的指纹
4. 另查：该 commit 的 `BuildInfo.RULESET_FINGERPRINT` 是否与计算指纹一致（不一致只作为**提示**，
   因为开发中间提交可能尚未重新生成 BuildInfo，发布 tag 必须一致）

## 全量结果（2026-12-03）

```
记录 67 份，错误 0 项，提示 4 项
```

- 67 份记录的分数全部能被各自 commit 精确复现（含 1.1.0/1.2.0/1.3.0/1.3.1 各历史版本）
- 4 条提示：`2026-12-01-v1160-*` 记录构建于 commit `32d9ab1`，
  该 commit 的 `BuildInfo.RULESET_FINGERPRINT` 仍为旧值 `9433d277…`，而 `score.py` 计算为 `da37ffc7…`；
  **记录本身正确**（记录取计算值），且 `v1.16.0` 发布 tag 的 BuildInfo 已一致。
- 这暴露一个工程质量缺口：开发中间提交可能忘记重新生成 BuildInfo 指纹。
  已在 `scripts/make_evidence.py` 加守卫：BuildInfo 指纹 ≠ 计算指纹时**拒绝生成证据**；
  并新增 `scripts/gen_buildinfo_fingerprint.py`（`--check` 进 check_all/CI），
  规则集变化后忘记同步 BuildInfo 会直接拦住提交。

## 复现

```bash
# 全量（约 67 次冻结重放）
python3 scripts/evidence_consistency.py

# 只审计最新 N 份（CI 门禁用 N=5）
python3 scripts/evidence_consistency.py --limit 5

# 机器可读
python3 scripts/evidence_consistency.py --json /tmp/audit.json
```

## 边界

- 审计只验证"记录 ↔ 代码 ↔ 样本"的自洽，不验证样本本身的采集真实性；
- 重放使用该 commit 的 Python 实现，App 显示取整差异（整数 vs 一位小数）已在
  `docs/analysis/2026-12-03-dryrun-frozen-replay.md` 说明。
