# B0 验收证据

> B0 范围：Issue #18–#27 的缺陷修复，以及 #24 的 Phase 1 设计修订。
> 本文件用于独立复核：每一项都给出修复提交、验证命令、实际输出。
> 当前提交：`22ef2ee`

## 1. 结论

| Issue | 问题 | 修复提交 | 验证方式 | 状态 |
|---|---|---|---|---|
| #18 | procfs 用 File.length() 定长读取恒为空 | `1e0f992` | procfs 回归测试（Linux/Android） | 通过（macOS 跳过） |
| #19 | 规则指纹未覆盖辅助函数与全局常量 | `a51ffb5` | `tests/fingerprint_test.py` | 通过 |
| #20 | 脱敏 tail=0 错误、两端不一致、OAID 遗漏 | `1e0f992` | canary 两端逐字段对拍 | 通过 |
| #21 | CI 未跑 Gate；JSON 脱敏空跑 | `a51ffb5` | CI gate-tests job + `--check-json` | 通过 |
| #22 | release 依赖 debug keystore；Build Tools 硬编码 | `1e0f992` | 正反构建验证 | 通过 |
| #23 | 缺真实设备复测证据 | `a51ffb5` | `docs/evidence/` | 通过（未知 SoC 待现场） |
| #24 | Phase 1 设计 | `efe39ed`/`a70c2ff`/`22ef2ee` | 设计文档评审 | 待你评审 |
| #25 | 报告正文明文输出 FP_OAID | `a51ffb5` | canary 扫描全部交付物 | 通过 |
| #26 | 截断源仍计完整覆盖 | `a51ffb5` + `22ef2ee` | Gate 边界测试 | 通过 |
| #27 | 指纹未覆盖 evaluate() 执行语义 | `22ef2ee` | `tests/fingerprint_test.py` | 通过 |

## 2. 逐项验证

### #18 procfs 读取

修复：`read()` 改为 8192 字节分块读到 EOF，不再使用 `File.length()`。

验证命令：
```bash
kotlinc -include-runtime -d /tmp/g.jar gate/src/com/yourco/gate/GateCore.kt gate/src/com/yourco/gate/GateSelfTest.kt
java -jar /tmp/g.jar | grep procfs
```

实际输出（macOS，无 /proc）：
```
SKIP  procfs 回归（当前系统无 /proc，仅在 Android/Linux 生效）
```

说明：该用例在 Android/Linux 上执行断言；macOS 无 /proc 自动跳过。**这条是唯一依赖平台的测试，已在文档标注。**

### #19 / #27 规则指纹

修复：
- #19 用 AST 收集判据引用的模块级函数与常量，纳入指纹
- #27 把统一执行入口 `evaluate()` 及其依赖也纳入指纹
- `compare_multi.py` 校验输入 score JSON 自身的指纹

验证命令：
```bash
python3 tests/fingerprint_test.py
```

实际输出：
```
  PASS  改辅助函数 num(): 变化（期望变化）
  PASS  改全局表 SOC_CPU_EXPECT: 变化（期望变化）
  PASS  改判据本体 I05 阈值: 变化（期望变化）
  PASS  改 evaluate 的 CAM01 覆盖条件: 变化（期望变化）
  PASS  改 evaluate 的异常降级语义: 变化（期望变化）
  PASS  改注释: 未变（期望不变）

[PASS] 规则指纹能捕获语义变化、忽略无关改动
```

### #20 / #25 脱敏

修复：
- `tail=0` 显式处理（Python `v[-0:]` 返回全文的坑）
- 补 OAID / 序列号 / 设备名
- 报告正文的 `FP_*` 值也走脱敏
- 交付内容抽成 `ReportContent.buildFiles()` 纯函数，可在 JVM 扫描

验证命令：
```bash
KOTLINC=... ./tests/canary_test.sh
```

实际输出：
```
==> Python 交付路径
==> Kotlin 交付路径
  [PASS] 两端脱敏一致（30 字段）

[PASS] 所有交付物均无明文敏感值
```

### #21 CI 与 Gate

修复：Gate 拆分为 `GateCore.kt`（纯逻辑）+ `CloudPhoneGate.kt`（Android 壳），自测不再依赖 android.jar；CI 新增 `gate-tests` job；`deliver.py --check-json` 覆盖 JSON。

验证命令：
```bash
kotlinc -include-runtime -d /tmp/g.jar gate/src/com/yourco/gate/GateCore.kt gate/src/com/yourco/gate/GateSelfTest.kt
java -jar /tmp/g.jar
```

实际输出：
```
  PASS  exec 截断长度=上限
  SKIP  procfs 回归（当前系统无 /proc，仅在 Android/Linux 生效）

通过 30  失败 0
```

### #22 构建解耦

验证（本机无 debug keystore 场景）：
```bash
KS=/nonexistent ./build_apk.sh --variant release   # 成功
KS=/nonexistent ./build_apk.sh --variant dev       # 明确失败
```

实际输出：
```
release: OK -> apk/out/app-release.apk (704K，release)
dev:     [FAIL] 开发构建需要 debug keystore：/nonexistent/debug.keystore
```

### #26 截断语义

修复：
- 新增 `Source.Status.TRUNCATED`
- `read()` 与 `exec()` 都多读 1 字节，区分“恰好等于上限”与“确实超限”
- 截断源**不计覆盖分**（原实现半权重与说明不符，已统一）
- 主证据源截断 → `usable=false`，不给 CLEAN

验证输出见上方 Gate 测试（30 项，含 3 项 exec 边界、5 项 read 边界）。

### #23 真实设备证据

见 `docs/evidence/`：

| 记录 | 结果 | 原始数据 |
|---|---|---|
| `2026-11-27-real-pja110.md` | 采集 46 / 计分 34 / 命中 0 / 指数 100.0 | `data/real-pja110-probe.txt` |
| `2026-11-27-cloud-a5360.md` | 采集 46 / 计分 35 / 命中 14 / 指数 60.0 | `data/cloud-a5360-probe.txt` |

两份记录均含 commit、APK 签名 SHA-256、debuggable 属性、build-tools 版本、探针版本、规则指纹、校验状态，原始数据已脱敏并通过 `deliver.py --check`。

## 3. 测试套件汇总

| 套件 | 命令 | 结果 |
|---|---|---|
| 双实现 parity | `./tests/parity.sh` | [PASS] 全部样本双实现一致 |
| 变异测试 | `./tests/mutation_test.sh` | [PASS] 变异被 parity 捕获 |
| 交付脱敏 canary | `./tests/canary_test.sh` | [PASS] 所有交付物均无明文敏感值 |
| 规则指纹 | `python3 tests/fingerprint_test.py` | [PASS] 规则指纹能捕获语义变化、忽略无关改动 |
| Gate 自测 | `java -jar gate-tests.jar` | 通过 30  失败 0 |
| 报告一致性 | `python3 validate.py ...` | 云机实跑通过（20 项） |

## 4. CI 门禁

`.github/workflows/ci.yml` 三个 job：

| job | 内容 |
|---|---|
| `python-checks` | 报告生成 + `validate.py` + 规则指纹回归 + 交付脱敏（Python 路径） |
| `kotlin-parity` | 6 类样本 parity + 变异测试 + 全路径 canary |
| `gate-tests` | Gate 纯逻辑编译与运行（不依赖 Android SDK） |

## 5. 未覆盖项（明确标注）

| 项 | 状态 | 原因 |
|---|---|---|
| 未知 SoC 真实设备证据 | 未覆盖 | 手上只有 SM8550 与 RK3588 两台；合成样本已在 parity 覆盖，但不冒充实测 |
| CI 实际运行结果 | 未附 | 本地无法执行 GitHub Actions；workflow 已提交，需在仓库触发后查看 |
| release 签名在 CI 中构建 | 未启用 | 需要把签名密钥注入 Secrets；当前 release 只在本地出包 |
| macOS 上的 procfs 回归 | 跳过 | 平台无 /proc，仅 Linux/Android 生效 |

## 6. 复核建议顺序

1. 先看测试套件：`./tests/parity.sh`、`python3 tests/fingerprint_test.py`、`./tests/canary_test.sh`
2. 再看 Gate：编译并运行 `GateCore.kt + GateSelfTest.kt`
3. 再看真实设备记录：`docs/evidence/` 两份
4. 最后看设计：`docs/phase1-design.md`

需要我在哪一项补更多原始输出，直接说。
