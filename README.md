# 设备环境检测

在**普通 App 进程内**（`untrusted_app`，无 root）读取设备信号，判断一台设备是真实手机还是云端虚拟设备，并给出可复算的证据。

两种形态：**电脑批处理**（`run.sh` / `package.sh`）与**手机端 App**（`apk/out/app-release.apk`，包名 `com.dsh.probe`）。两者用同一套判据，结果一致。

> 源码 `master` 当前为 **1.20.0（未发布）**；最新正式发布仍是 v1.19.0（见下文）。
> 因 #156 客户归因未闭环，发布暂停；1.20.0 只含 opt-in 诊断与报告/诊断改进，评分与规则集未变。

## 最新正式版本

| 版本 | 下载 | 说明 |
|---|---|---|
| **v1.23.0** | [Release](https://github.com/poll-poll134/device-env-check/releases/tag/v1.23.0) | 环境连续性 opt-in 诊断（#246）+ 检测升级路线 |

- APK SHA-256：`1bcd22806212c18f06929a798d2f7234902b8af4e27f85935975e4fc5d0547fc`
- 包名 `com.dsh.probe`，minSdk 29，arm64-v8a，正式签名（与 v1.5.0 起同一证书，可直接覆盖升级）
- 各版本变更：`docs/releases/` 目录（按版本号倒序查看）

## 产品长期方向

本项目是**面向社媒等目标 App 的设备环境风控围栏与安全入口**：在普通 App 可读权限边界内识别云手机、容器、虚拟化与设备身份伪装，输出可解释、可复核的风险证据。Camera / 录音 / Audio / Codec / Graphics 等泛硬件能力仅作为 **optional diagnostic（默认关闭、不计分、不进首页与交付摘要）** 保留，不属核心主线。完整方向与边界见 [产品长期方向](docs/product-vision.md)，方向基准 Issue：[ #35 ](https://github.com/poll-poll134/device-env-check/issues/35)、[#88](https://github.com/poll-poll134/device-env-check/issues/88)。

## 运行视角与权限边界

探针始终以**普通应用**身份运行（`u:r:untrusted_app`），不使用 root、不依赖系统签名、不调用隐藏 API：

- **不主动申请运行时权限**：源码中没有 `requestPermissions` / `checkSelfPermission` 调用
- **Manifest 声明了电话/定位/相机/蓝牙等权限**，仅用于 `run.sh --granted` 的授权对照轮：
  由 adb 临时授予、跑完即撤销；默认安装一律未授予
- 因此默认基线是**零权限**：读不到的数据会记为 `ERR:SecurityException` / `ERR:NO_*`，
  这些"读不到"本身就是证据（证据可用性语义见 #44）

授权对照轮的作用是区分"读不到"与"不存在"：实测两台云机在授权后**没有任何判据翻转**，
说明静默判据不是被权限挡住（详见 #48）。

## 支持范围与已验证设备

**支持范围**：Android 10+（minSdk 29）的 arm64-v8a 设备；以普通应用身份运行，
不依赖 root、系统签名或隐藏 API。核心能力是**设备环境风控围栏与安全入口**（环境画像、
一致性检测、相对指数与证据链）。

> 传感器/相机连拍/编解码/音频/图形等属 **optional diagnostic（可选专项诊断）**，
> 默认不采集、不进入核心报告与摘要；仅在显式 `--ez capabilities true` 时运行，
> 不作为产品能力承诺。
>
> **运行时完整性诊断**（#162）是另一个独立 opt-in：`--ez runtime_integrity true`。
> 默认关闭，不进入评分/首页/摘要；结果只写入原始探针与报告的「运行时完整性诊断（可选，不计分）」段。
>
> 命令行同样支持这两个开关：`./run.sh --capabilities`（可选专项诊断）、
> `./run.sh --runtime-integrity`（运行时完整性）、`./run.sh --continuity`（环境连续性诊断）、
> `./run.sh --artifact-identity`（探针自身制品身份），默认均不开启；用 `--apk <path>` 可指定构建产物。

**已验证设备**（证据在 `docs/evidence/`，均记录 APK 哈希、commit、规则指纹）：

| 设备 | 系统 | 验证状态 |
|---|---|---|
| 云机 SM-A5360（RK3588S + LXC，非真实手机） | Android 14 | 持续实测；容器会漂移：**12-02** 重建后 31/8/74.2（3878）、31/7/77.4（3718）；**12-03** 再次变化（相机 profile/feature/包集合）为 31/5/83.9、31/4/87.1（纯零权限口径，不含相机专轮）。基线必须按日期引用，见 `docs/analysis/2026-12-02-cloud-container-drift.md` 与 `docs/analysis/2026-12-03-cloud-container-drift-2.md` |
| OnePlus PJA110（真机） | Android 16 | **2026-12-02 复测通过**：v1.18.0 零权限 3 轮均 31/0/100.0，0 误报（证据 `docs/evidence/2026-12-02-real-pja110-v1180.md`） |
| Redmi K30（样本） | Android 14 | 归档样本，用于回归对照 |

> 未列出的 SoC/Android 组合**不承诺**结论；横向对比必须按规则指纹隔离（见 `trend.py` / `matrix.py`）。

## 已知限制

- **零权限基线**：相机、位置、电话、蓝牙名等默认读不到，记为 `ERR:SecurityException` 等证据缺失，
  不等于设备不具备该能力；授权对照轮由 `run.sh --granted` 显式执行。
- **容器/云机限制**：`/proc/device-tree`、`/sys/class/thermal` 等路径常不可读，
  相关判据按"不适用/证据不足"处理，已在覆盖度处置登记中标明。
- **能力层边界**：`NOT_RUN`（无权限未执行）不等于 `FAIL`；sustained 采样率阈值（25Hz）为首版经验值，
  真机尚未校准。
- **不做绕过**：不绕过 Play Integrity、硬件 Key Attestation、DRM 或第三方风控；
  无法从普通 App 验证的能力不会被标成"已验证"。
- **分数只在同一规则集内可比**：相对指数是「规则集 X 内相对指数」；规则集升级会改变计分范围
  （例如 1.3.0 起采集可用性项 K04–K07 移出评分），跨规则集的分数不可直接纵向比较。
- **环境可漂移**：云机/容器可能被重建（vSIM/RK 伪环境属性消失、RIL 恢复厂商实现），
  命中数会随之变化；同一镜像不同时期的分数不可直接比较，需按证据日期与规则指纹区分
  （实例见 `docs/analysis/2026-12-02-cloud-container-drift.md`）。
- 检测结果**不是**安全认证，也不能直接作为第三方平台风控结论。

## 非目标

- 不提供"改机/过检/刷机"工具，不协助规避平台风控；
- 不承诺覆盖全部 Android 机型与厂商定制差异；
- 不做性能基准或功耗评测；
- 不收集、不上传任何设备数据（报告全部在本地生成）。

## 判据

<!-- DIMENSIONS:BEGIN -->
46 项采集、29 项计分，覆盖 8 个维度：

| 维度 | 项数 | 例子 |
|---|---|---|
| 容器 / 命名空间 | 9 | lxcfs 挂载、cgroup 暴露 systemd、`uname()` 泄露宿主内核 |
| 身份 / 属性 | 11 | `vsim-ril`、虚拟 SIM 属性、内网 OTA、补丁日期矛盾 |
| 硬件档案 | 9 | CPU 拓扑与宣称 SoC 不符、相机全 720p、无马达但有指纹 |
| 网络 / 外设 | 3 | wlan0 私网地址、蓝牙名是耳机型号 |
| 系统 / 软件栈 | 8 | test-keys、Frida 端口、hook 包、模拟器属性 |
| 行为层 | 2 | 传感器采样特征、相机帧是否逐帧变化 |
| 区域一致性 | 2 | SIM 归属国与系统时区不符 |
| 设备证明 | 2 | KeyStore 证明链缺失或非硬件级 |
<!-- DIMENSIONS:END -->

另有 11 项**设备指纹**（OAID、WebView UA、MediaCodec、GPU、传感器列表哈希等），只采集不评分，用于跨设备关联。

每一项都有 `ID / 检测方法 / 参考实现 / 期望值 / 实测值 / 判定 / 修复建议`，不做黑盒结论。

## 关键约束：真机不能误报

所有判据必须在真实手机上不触发。每条规则第一次上线前都要在真机基线上跑一遍，命中的一律降级为“不参与判定”。

已经被降级的例子：

| 判据 | 为什么降级 |
|---|---|
| `H02` 显示设备名 | 真机也是同一字符串 |
| `N01` 172.x 私网 | 真机也可能落在该网段 |
| `B01` 传感器方差 | 真机采样数不稳定，复跑会翻转 |
| `K08` thermal 可读 | 能否读取取决于厂商策略 |
| `H01` CPU 拓扑 | 只对已核实的 SoC 判定；认不出宿主平台时返回 `INFO` |
| `K03` 深度睡眠差值 | 该差值反映休眠时长，不是时钟异常 |

## 用法

### 手机端（推荐演示）

```bash
./build_apk.sh --variant release     # 产出 apk/out/app-release.apk（正式签名）
adb install apk/out/app-release.apk
```

> 没有现成 APK 时先构建；开发自测可用 `./build_apk.sh --variant dev`（debug 签名，产物 `app-dev.apk`）。

点图标 → 一个按钮 → 约 10 秒出结果 → 可导出交付包到
`/sdcard/Android/data/com.dsh.probe/files/deliver/`。

App 导出的包含三个文件：`01-report.md`（结论与逐项）、`02-raw-data.txt`（脱敏原始键值）、
`03-summary.txt`（机器可读摘要：model/score/hit/scored）。无焦点窗口的设备（如部分云机）
可用 `--ez export true` 触发无人值守导出，日志标签 `DSHPROBE` 会输出 `EXPORT_OK <路径>`。

### 电脑批处理

```bash
export ADB_SERIAL=1.2.3.4:5555

./hunt.sh $ADB_SERIAL              # 检测 + 判别力 + 校验
./package.sh $ADB_SERIAL           # 再打成交付包 zip
./package.sh $ADB_SERIAL --with-tooling   # 连探针与脚本一起打包
```

## 产出

```
红蓝对抗报告.md     逐项对抗过程：怎么测、实测多少、怎么修
判别力报告.md       结论层：哪些是真判据、按 P0/P1/P2 分级
原始数据.txt        原始键值，核对每一个数字
横向对照.md         多设备矩阵（按共同判据集计算，保证可比）
纵向跟踪.md         同设备时间序列 + 逐条判据稳定性
```

`validate.py` 会对报告做 28 项一致性校验（含 B1 结果模型 V15–V20），包括**从原始数据重算全部判定**并逐条比对。

## 规则版本

判据语义、阈值或 INFO 条件变化时，`RULESET_VERSION` 必须递增，规则指纹（覆盖 ID、语义源码、名称、INFO/HARD 归类）随之变化。

- 基线、score JSON、报告都记录版本与指纹
- 指纹不匹配的基线**不参与**判别力统计，报告中单列「基线状态」
- 历史基线归档在 `baselines/archive/`，不会被自动加载

## 双实现一致性

App 侧判定在 Kotlin（`apk/src/.../Scorer.kt`），命令行侧在 Python（`score.py`）。
两者必须逐项给出相同判定，否则视为 bug：

```bash
./tests/parity.sh         # 遍历全部样本，比对判定/计分分母/命中数/指数
./tests/mutation_test.sh  # 故意改坏一条判据，parity 必须失败
./tests/canary_test.sh    # 交付物不得含明文敏感值
```

样本在 `tests/fixtures/`：云机、真机、未知 SoC、字段缺失、ERR/权限拒绝、阈值边界。
敏感字段使用**合成值**（格式合法、不指向真实设备），保证脱敏后仍可复算。

CI 每次 push 跑三组：报告一致性、双实现一致性 + 变异测试、交付物脱敏扫描。

## 构建

```bash
./build_apk.sh                  # 开发构建 -> apk/out/app-dev.apk
./build_apk.sh --variant release # 正式构建，需要受控签名环境变量
```

正式构建要求 `RELEASE_KEYSTORE / RELEASE_KEY_ALIAS / RELEASE_STORE_PASS / RELEASE_KEY_PASS`，
缺失则直接失败；构建后由 `apk/verify_apk.sh` 校验 debuggable、包名、minSdk、ABI 与签名来源。
开发构建使用本机 debug 证书，输出名与校验信息都会标注为 dev，不得作为正式交付。

便捷入口（从本机私密文件读取签名配置）：

```bash
./apk/release.sh
# 默认读取 $XDG_CONFIG_HOME/device-env-check/signing.env
# 或指定：SIGNING_ENV=/path/to/signing.env ./apk/release.sh
```

**签名密钥管理**

- 密钥库与口令存放在**仓库之外**的私密目录，文件权限 600，已加入 `.gitignore`
- CI 中通过 Secrets 注入，不要把密钥或口令写进任何脚本、Issue、PR
- 更换签名密钥会导致设备上已安装的版本无法覆盖升级，需先卸载

**密钥丢失的应急流程**

Android 要求同一包名的更新必须使用同一签名，因此密钥不可恢复意味着该包名的发布生命结束。

1. 先用备份恢复；确认备份也不可用后，才进入下列步骤
2. 新包名发布：修改 `apk/AndroidManifest.xml` 中 `package`（如 `com.dsh.probe2`），
   同时更新 `run.sh` 的 `PKG` 与 `build_apk.sh` / `apk/verify_apk.sh` 中的包名断言
3. 生成新密钥：`keytool -genkeypair ...`，重新走一遍 `./apk/release.sh`
4. 已安装用户必须**卸载重装**（同包名不同签名无法覆盖，且卸载会清空应用数据）
5. 后端侧注意：包名变化会导致上报数据断档，需要按新包名重新建立关联
6. 在 Release 说明里标注包名变更与迁移方式，避免使用者混装

预防措施：`release.jks` 与口令分开保存（口令不入同一目录），备份文件带校验值，
定期用 `apk/verify_apk.sh` 验证现有产物仍可由该密钥验证通过。

## 结果示例

同一套判据，两台机器：

| 设备 | 计分 | 命中 | 相对指数 |
|---|---|---|---|
| 云机（RK3588S + LXC，伪装 SM-A5360） | 35 | 14 | 60 |
| 真机（OnePlus PJA110，Android 16） | 35 | 0 | 100 |

云机上确认存在的证据：

```
gsm.version.ril-impl         = vsim-ril 1.0
persist.radio.vsim.*         = 75 条（设备 getprop 枚举；探针只采集其中 4 条关键项）
persist.radio.vsim.dbg.imei  = 4901*********18（样本为合成测试号）
persist.sys.fake_sensor      = 0
CPU 拓扑                      = 4×A76 + 4×A55（宣称 2+6）
安全补丁 2026-10-05 vs 构建 2023-11-27
```

## 相对指数是什么

`未命中 ÷ 计分 × 100`。

- 只用于**同一设备不同时间**的纵向对比
- 不代表安全等级，也不代表平台风控结果
- 不同判据集之间不可比（工具会按共同判据集重算“可比指数”）

## 边界

- 只覆盖**设备侧、应用可读取**的信号
- 不含账号、网络信誉、用户行为维度
- 网络维度尚未接入
- 结论只对本次采集的这台设备、这个时刻有效

## 路线图

Phase 1 设计与实施计划见 [docs/phase1-design.md](docs/phase1-design.md)。

Phase 1 的目标是**先把测试体系做可信**（规则指纹、双实现一致性、交付脱敏、CI 门禁、真实设备证据），
而不是扩充检测项数量。Camera/Sensor/Codec/GPU 能力测试已明确移出 Phase 1。

真实设备复测记录见 `docs/evidence/`。

B0（缺陷修复批次）的逐项验收证据见 [docs/b0-acceptance.md](docs/b0-acceptance.md)：
每个 Issue 的修复提交、验证命令与实际输出。

## 归档说明

`archive/` 保存早期阶段的产物（adb/root 视角的探测脚本、旧版报告、死脚本）。
这些文件**未做脱敏**，且不代表当前实现，仅作历史留档，不要外发或作为交付物引用。

## 目录

```
apk/                Android 工程（Java 采集 + Kotlin 评分/UI）
apk/jni/            原生 syscall 层（绕过 /proc 权限限制）
baselines/          真机基线（对照用）
run.sh              主流程
hunt.sh             一条命令封装
package.sh          出交付包
score.py            判据定义与评分（唯一判定入口 evaluate）
report_doc.py       红蓝报告生成
compare_multi.py    判别力报告（校验基线规则指纹，拒绝非真机基线）
matrix.py           横向对照
trend.py            纵向跟踪
scripts/stability.py 多轮稳定性分析（按设备 × 规则指纹分组，识别逐判据抖动）
validate.py         报告一致性校验
mask.py             统一脱敏策略（与 App 侧 Sensitive.kt 同键表）
deliver.py          生成脱敏交付数据；--check / --check-json 扫描残留
scripts/sync_docs.py        从 score.CHECKS 生成 check-mapping.json 与文档数字
scripts/make_evidence.py    从真实运行生成复测记录（commit/APK/数据哈希均为计算值）
scripts/check_all.sh        本地一键复现全部 CI 检查
docs/               产品方向、Phase 1 设计、B1 设计、验收证据、协作约定
                    工程工具索引见 docs/tooling-index.md（自动生成）
tests/              双实现比对、变异、canary、指纹、文档、证据、Shell 检查
tests/fixtures/     脱敏样本数据
archive/            历史归档（未脱敏，勿外发）
.github/workflows/  CI
```

## 许可证

本项目采用 **GPL-3.0** 许可证，详见 [LICENSE](LICENSE)。

- 允许复制、修改、分发；衍生分发需按 GPL-3.0 条件开放相应源码
- 不提供任何担保；不将本工具的检测结果视为安全认证或第三方风控结论

## 参与贡献与安全

- 贡献流程见 [CONTRIBUTING.md](CONTRIBUTING.md)
- 安全报告见 [SECURITY.md](SECURITY.md)
- 行为准则见 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)

多轮稳定性：`./scripts/multiround.sh <serial> [轮数] [输出根目录] [--capabilities] [--runtime-integrity] [--continuity]`，交给 `scripts/stability.py` 逐判据比较抖动。

判断两次采集是否同一环境：`python3 scripts/env_identity_diff.py 旧样本 新样本`（相机/振动器/feature/包集合等身份字段）。

客户现场跨版本对照的采集步骤见 `docs/customer-redmi-attribution-guide.md`（#156）。

跨规则集分数如何读：见 `docs/migration/ruleset-1.2.0-to-1.3.1.md`（1.2.0 → 1.3.1 的计分范围与舍入差异）。
