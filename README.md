# 设备环境检测

在**普通 App 进程内**（`untrusted_app`，无 root）读取设备信号，判断一台设备是真实手机还是云端虚拟设备，并给出可复算的证据。

两种形态：**电脑批处理**（`run.sh` / `package.sh`）与**手机端 App**（`DeviceCheck.apk`）。两者用同一套判据，结果一致。

## 判据

46 项采集、34 项计分，覆盖 7 个维度：

| 维度 | 项数 | 例子 |
|---|---|---|
| 容器 / 命名空间 | 9 | lxcfs 挂载、cgroup 暴露 systemd、`uname()` 泄露宿主内核 |
| 身份 / 属性 | 11 | `vsim-ril`、虚拟 SIM 属性、内网 OTA、补丁日期矛盾 |
| 硬件档案 | 9 | CPU 拓扑与宣称 SoC 不符、相机全 720p、无马达但有指纹 |
| 区域一致性 | 2 | SIM 归属国与系统时区不符 |
| 设备证明 | 2 | KeyStore 证明链缺失或非硬件级 |
| 系统完整性 | 8 | test-keys、Frida 端口、hook 包、模拟器属性 |
| 行为层 | 2 | 传感器采样特征、相机帧是否逐帧变化 |
| 网络 / 外设 | 3 | wlan0 私网地址、蓝牙名是耳机型号 |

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
adb install DeviceCheck.apk
```

点图标 → 一个按钮 → 约 10 秒出结果 → 可导出交付包到
`/sdcard/Android/data/com.dsh.probe/files/deliver/`。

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

`validate.py` 会对报告做 20 项一致性校验，包括**从原始数据重算全部判定**并逐条比对。

## 双实现一致性

App 侧判定在 Kotlin（`apk/src/.../Scorer.kt`），命令行侧在 Python（`score.py`）。
两者必须逐项给出相同判定，否则视为 bug：

```bash
./tests/parity.sh        # 同一份样本分别喂给两侧，逐项比对
```

样本在 `tests/fixtures/`（已脱敏）。CI 在每次 push 时同时跑：

- `python-checks`：生成报告 + `validate.py` 全量校验
- `parity`：编译 Kotlin 侧，与 Python 侧逐项比对

## 结果示例

同一套判据，两台机器：

| 设备 | 计分 | 命中 | 相对指数 |
|---|---|---|---|
| 云机（RK3588S + LXC，伪装 SM-A5360） | 34 | 13 | 61 |
| 真机（OnePlus PJA110，Android 16） | 34 | 0 | 100 |

云机上确认存在的证据：

```
gsm.version.ril-impl         = vsim-ril 1.0
persist.radio.vsim.*         = 75 条
persist.radio.vsim.dbg.imei  = 3522**********5（脱敏）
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

## 目录

```
apk/                Android 工程（Java 采集 + Kotlin 评分/UI）
apk/jni/            原生 syscall 层（绕过 /proc 权限限制）
baselines/          真机基线（对照用）
run.sh              主流程
hunt.sh             一条命令封装
package.sh          出交付包
score.py            判据定义与评分
report_doc.py       红蓝报告生成
compare_multi.py    判别力报告
matrix.py           横向对照
trend.py            纵向跟踪
validate.py         报告一致性校验
tests/parity.sh     双实现（Kotlin / Python）判定比对
tests/fixtures/     脱敏样本数据
.github/workflows/  CI
```
