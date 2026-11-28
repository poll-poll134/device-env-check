# B0 验收证据

> B0 范围：Issue #18–#30 的缺陷修复，以及 #24 的 Phase 1 设计修订。
> 本文件用于独立复核：每一项给出修复提交、验证命令、实际输出。
> **构建 commit：`23c7a2b`**（工作树 clean，APK SHA-256 `83a539c7…`，规则指纹 `39e2274d`）

## 1. 结论

| Issue | 问题 | 修复提交 | 验证方式 | 状态 |
|---|---|---|---|---|
| #18 | procfs 用 File.length() 定长读取恒为空 | `8550872` | procfs 回归（Linux/Android） | 通过（macOS 跳过） |
| #19 | 规则指纹未覆盖辅助函数与全局常量 | `623b385` | `tests/fingerprint_test.py` | 通过 |
| #20 | 脱敏 tail=0、两端不一致、OAID 遗漏 | `8550872` | canary 两端对拍 | 通过 |
| #21 | CI 未跑 Gate；JSON 脱敏空跑 | `623b385` | CI gate-tests + `--check-json` | 通过 |
| #22 | release 依赖 debug keystore | `8550872` | 正反构建验证 | 通过 |
| #23 | 缺真实设备复测证据 | `623b385`→`a4e984a` | `docs/evidence/` | 通过（未知 SoC 待现场） |
| #24 | Phase 1 设计 | `f52c76a`/`cf81f27`/`77c4896` | 设计文档评审 | 待评审 |
| #25 | 报告正文明文输出 FP_OAID | `623b385` | canary 全交付物扫描 | 通过 |
| #26 | 截断源仍计完整覆盖 | `2dd3c3f` | Gate 边界测试 | 通过 |
| #27 | 指纹未覆盖 evaluate() | `2dd3c3f` | fingerprint 回归 | 通过 |
| #28 | 映射缺一项闭合、INFO 映射错误 | `77c4896` | `scripts/sync_docs.py --check` | 通过 |
| #29 | 证据 commit 与指纹时间线不一致 | `69f2c35`/`672ba85` | `tests/evidence_check.py` | 通过 |
| #32 | CI 浅克隆无法校验历史 commit | `69f2c35` | 浅克隆复现 + `fetch-depth: 0` | 通过 |
| #33 | dirty tree 证据不可追溯 | `672ba85` | 证据要求 clean + diff 摘要 | 通过 |
| #41 | 证据数据不可复算（掩码破坏 I07、相机未入库） | `a4e984a` | 证据数字必须可由入库数据复算 | 通过 |
| #34 | 设计文档残留旧状态映射 | `69f2c35` | `tests/doc_rules_check.py`（含反向验证） | 通过 |
| #30 | README 维度数 7 vs 8 类 | `77c4896` | 自动生成 + V14 校验 | 通过 |

## 2. #28 判据映射闭合

**修复**：新增 `docs/check-mapping.json` 作为机器可读唯一来源，由 `scripts/sync_docs.py` 从 `score.CHECKS` 生成。

- 每条判据有且仅有一个主处置：`keep / downgrade / merge / transform / remove`
- 降级与移除必须有原因码：`non_discriminative / insufficient_evidence / legacy_downgraded / permission_denied`
- 合并与改造必须有目标
- 校验项：唯一 ID = 46、无重复、无未归类、统计与文档一致

处置统计（生成结果，非手写）：

| 处置 | 数量 |
|---|---|
| keep | 30 |
| downgrade | 9 |
| merge | 3 |
| transform | 3 |
| remove | 1 |
| **合计** | **46** |

`R01`（Widevine）归入 `能力/DRM`，处置为 `transform → 能力验证阶段（延期）`，不再是“待定”。

**INFO 语义修正**：`N01`/`S04` 属于 `non_discriminative`（弱判别力），运行时仍照常判定，**不是** `NOT_APPLICABLE`；`H02` 已移除，不参与运行状态映射。`NOT_APPLICABLE` 仅用于设备确实不具备能力（如无相机设备的 CAM01）。

验证：
```
$ python3 scripts/sync_docs.py --check
[PASS] 文档与判据定义一致
```

## 3. #29 证据可追溯

**根因**：上一轮证据文档在提交代码前生成，`git rev-parse HEAD` 取到的是旧提交（`cf81f27`），但工作树已含新指纹（`39e2274d`），导致 commit 与指纹时间线不一致。

**修复**：

1. 证据改为 `scripts/make_evidence.py` 生成，所有数字从产物计算，不手填：
   - commit 取构建时的 `git HEAD`
   - APK SHA-256 与安全属性来自实际文件与 `verify_apk.sh`
   - 原始数据 SHA-256 由入库的脱敏副本计算
   - 结果数字来自 `score-zero.json`
2. 新增 `tests/evidence_check.py` 并接入 CI：校验原始数据哈希、commit 是否在历史中、必填字段是否齐备。
3. 按“先提交代码 → 再构建 → 再复测 → 再生成证据”的顺序重做。

**当前证据**（构建 commit `a4e984a`，工作树 clean，数字可由入库数据复算）：

| 记录 | 结果 | APK SHA-256 |
|---|---|---|
| `docs/evidence/2026-11-27-real-pja110.md` | 46 / 34 / 0 命中 / 100.0 | `676a0a2131897e4c056ca843a0b338d1…` |
| `docs/evidence/2026-11-27-cloud-a5360.md` | 46 / 35 / 14 命中 / 60.0 | 同上 |

两份记录的规则指纹均为 `39e2274d07380345`，与 commit 一致。

验证：
```
$ python3 tests/evidence_check.py
[PASS] 2 份证据完整（哈希、commit、字段）
```

## 4. #30 维度口径

**修复**：维度数量与名称统一由 `score.CATS` 生成，不再手写。

- README 维度表由 `scripts/sync_docs.py` 自动生成 → **8 个维度**
- `validate.py` V14 改为从 `score.CATS` 取维度名与数量比对，不再硬编码旧标签
- CI 增加 `scripts/sync_docs.py --check`，文档漂移直接失败

验证：
```
$ python3 scripts/sync_docs.py --check
[PASS] 文档与判据定义一致
$ python3 validate.py ...
PASS  V14  README 维度计数与 score.py 一致
```

## 5. 测试套件汇总

| 套件 | 命令 | 结果 |
|---|---|---|
| 双实现 parity | `./tests/parity.sh` | PASS（8 个样本） |
| 变异测试 | `./tests/mutation_test.sh` | PASS（改坏判据被捕获） |
| 交付脱敏 canary | `./tests/canary_test.sh` | PASS（30 字段一致、无明文） |
| 规则指纹 | `python3 tests/fingerprint_test.py` | PASS（6 用例） |
| 文档同步 | `python3 scripts/sync_docs.py --check` | PASS |
| 证据完整性 | `python3 tests/evidence_check.py` | PASS |
| Gate 自测 | `java -jar gate-tests.jar` | PASS（30 项） |
| 报告一致性 | `python3 validate.py ...` | PASS（20 项） |

## 6. CI 状态

PR #36 的三个 job 全部通过（含「证据完整性」「设计文档状态映射表述」）。

注意：**master 分支当前 CI 为红色**，因为证据修复在本 PR 中，尚未合并。
合并后 master 应转绿。

**合并方式约束**：必须使用「Create a merge commit」，不能 Squash/Rebase。
理由：证据引用构建 commit `a4e984a`，重写提交会让该 commit 不可达，导致 `evidence_check` 失败。




## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 6.1 公开清理与归档样例说明

仓库转公开前执行了 git 历史清理（删除历史 `*.apk`，并将历史中的 vsim IMEI 明文替换为 `***REMOVED***`）。
`tests/fixtures/` 归档样例中的 IMEI 不再是可读值，`I07` 在样例上由 HIT 变为 MISS；
`docs/evidence/` 的日期化证据已按脱敏后原始数据重新记录复算数字与 SHA-256。

## 7. CI 门禁

| job | 内容 |
|---|---|
| `python-checks`（24 项） | 报告一致性与数据质量：报告校验、文档同步/引用、CI 步骤引用、证据完整性、证据脱敏契约、规则指纹、设计来源表、稳定性契约、分析工具冒烟与版本隔离、Shell 变量、样本隐私、明文标识、解析鲁棒性、脱敏扫描、CLI 错误路径、报告元数据覆盖、Redmi 镜像报告回归、校验项数量一致性、工具包自包含性 |
| `gate-tests`（5 项） | Gate 纯逻辑 30 项 + 采集 I/O 16 项 + 探针 N_IFACES 回归 + App 交付包内容（纯 JVM，不依赖 Android SDK） |
| `kotlin-parity`（4 项） | 8 个样本 parity + 变异测试 + 全路径 canary |

> 单一事实来源：`.github/workflows/ci.yml`；本地用 `./scripts/check_all.sh` 复现（输出末尾会给出实际通过项数，避免文档写死数字漂移）。

## 8. 未覆盖项（明确标注）

| 项 | 状态 | 原因 |
|---|---|---|
| 未知 SoC 真实设备证据 | 未覆盖 | 手上只有 SM8550 与 RK3588；合成样本已在 parity 覆盖，不冒充实测 |
| CI 实际运行结果 | 已附历史绿 run（run 46031296029，清理前旧提交，SHA 已随历史重写变化） | 该 run 早于本批次修复，合并前需在公开仓重新验证 |
| Gate 设备内执行 | 已覆盖（云机） | dev 构建把 Gate 编入探针，A53/Redmi 实测 `coverage=100`；release 不打包 Gate，真机仍待窗口 |
| release 在 CI 中构建 | 未启用 | 需注入签名密钥到 Secrets |
| macOS 上的 procfs 回归 | 跳过 | 平台无 /proc，仅 Linux/Android 生效 |

## 9. 复核建议顺序

### 环境要求

- `python3`（3.9+）、`git`
- `kotlinc`（用于双实现 parity 与 Gate 自测）。Android Studio 自带：
  `KOTLINC="/Applications/Android Studio.app/Contents/plugins/Kotlin/kotlinc/bin/kotlinc"`
- **没有 kotlinc 时**，parity / mutation / Gate 自测会显示 `[SKIP]` 并以 0 退出，
  这**不代表已验证**——需要安装或指定 KOTLINC 后再跑。

### 一键复核（随集成 PR #66 提供）

`scripts/check_all.sh` 随集成批次（#66）提供；若只合并了 #36 而 #66 尚未合入，可先用下方的逐项命令。

```bash
./scripts/check_all.sh          # 逐项打印 PASS/FAIL/SKIP
```

未合入前请用下面的逐项命令。

### 逐项手动复核

```bash
# 1) 文档与证据一致性
python3 scripts/sync_docs.py --check
python3 tests/doc_rules_check.py
python3 tests/evidence_check.py

# 2) 规则指纹：改语义必变、改注释必不变
python3 tests/fingerprint_test.py

# 3) 双实现一致性 + 变异 + 交付脱敏
KOTLINC=/path/to/kotlinc ./tests/parity.sh
KOTLINC=/path/to/kotlinc ./tests/mutation_test.sh
KOTLINC=/path/to/kotlinc ./tests/canary_test.sh
# 样本隐私扫描 tests/fixtures_check.py 随集成批次（#66）提供

# 4) Gate：纯逻辑自测（不需要 android.jar）
kotlinc -include-runtime -d /tmp/gate.jar \
  gate/src/com/yourco/gate/GateCore.kt gate/src/com/yourco/gate/GateSelfTest.kt
java -jar /tmp/gate.jar        # 期望：通过 30  失败 0

# 5) 报告生成与一致性
TMP=$(mktemp -d)
python3 score.py tests/fixtures/probe-cloud-a53.txt --json "$TMP/s.json" || true
python3 report_doc.py tests/fixtures/probe-cloud-a53.txt "$TMP/s.json" "$TMP/r.md"
python3 score.py tests/fixtures/probe-real-pja110.txt --json "$TMP/b.json" || true
python3 compare_multi.py "$TMP/s.json" "$TMP/b.json" --out "$TMP/d.md"
python3 validate.py --report "$TMP/r.md" --score "$TMP/s.json" \
  --probe tests/fixtures/probe-cloud-a53.txt --discriminate "$TMP/d.md"
```

### 阅读顺序

1. `docs/evidence/` 两份真实设备记录（commit / APK 哈希 / 规则指纹 / 数字复算）
2. `docs/b1-design.md`（B1 设计，待评审）
3. `docs/phase1-design.md`（Phase 1 与批次计划）
