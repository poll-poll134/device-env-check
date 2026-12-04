# 设备环境检测报告

| 项 | 值 |
|---|---|
| 检测对象 | samsung SM-A5360 |
| 系统版本 | Android 14 |
| 检测时间 | 2026-12-04 16:44 |
| 采集方式 | 应用进程内读取，未使用 root |

## 结论

共 31 项检查，检出 **5 项**异常。

**相对指数　83.9 / 100**

> 相对指数 = 未命中 ÷ 计分 × 100，仅用于**同一设备、同一规则集内**的纵向对比，不代表安全等级。
> **规则集限定**：本分数是「规则集 1.3.1（指纹 8a6f1715…）内相对指数」；不同规则集的分数不可直接比较。
> 自规则集 1.3.0 起**计分分母固定**（不随单次采集可用性变化）；采集可用性类检查单独列出，缺证据的计分项按未命中处理。
> 计分集合：scored_set_version=1.3.0，scored_set_id=23c8dd2a0ca144c5…，固定 31 项（K04–K07 不计分）；舍入：一位小数（v1.16.0 起；更早版本的 UI 为整数截断）。
> INFO/未知：12 项（其中计分项内 1 项按未命中处理）。

## 设备画像（观察事实）

| 段 | 字段 | 值 | 来源 | 状态 |
|---|---|---|---|---|
| identity | model | <code>SM-A5360</code> | Build.MODEL | OK |
| identity | soc\_claimed | <code>-</code> | Build.SOC\_MODEL | UNKNOWN |
| system | android | <code>14</code> | Build.VERSION.RELEASE | OK |
| system | security\_patch | <code>2026-10-05</code> | ro.build.version.security\_patch | OK |
| runtime | selinux | <code>u:r:untrusted\_app:s0:c118,c256,c512,c768</code> | /proc/self/attr/current | OK |
| collector | probe\_version | <code>1.20.0</code> | probe | OK |
| collector | ruleset | <code>1.3.1</code> | score | OK |
| collector | fingerprint | <code>8a6f171513c2ed81</code> | score | OK |

## 身份多来源一致性（不计分）

一致 14 · 冲突 0 · 证据不足 2

证据不足的事实： <code>device_name</code>（single\_source）、<code>soc_platform</code>（single\_source）

> 一致性结论只比对同一事实的多来源，不构成评分；缺失/权限拒绝不计为冲突。

## 采集可用性（不计分）

> 本节只反映「本次能否读到」，不反映设备风险，因此**不计入相对指数分母**。
> **不计分 ≠ 恢复正常**：K04–K07 的不可读/异常仍会照常展示，只是不参与指数。

| 判据 | 观测 |
|---|---|
| <code>K04</code> | MISS · <code>ERR:FileNotFoundException:/proc/device-tree/model: open failed: ENOENT (No such file or directory)</code> |
| <code>K05</code> | MISS · <code>ERR:FileNotFoundException:/proc/version: open failed: EACCES (Permission denied)</code> |
| <code>K06</code> | MISS · <code>count=ERR:null board\_nodes=ERR:null</code> |
| <code>K07</code> | MISS · <code>ERR:FileNotFoundException:/proc/bus/input/devices: open failed: EACCES (Permission denied)</code> |

证据缺口（计分项缺证据，按未命中处理）：

| 判据 | 原因码 | 说明 |
|---|---|---|
| <code>CAM01</code> | <code>permission_denied</code> | <code>ERR:SecurityException:validateClientPermissionsLocked:1605: Caller "com.dsh.probe" (PID 10118, UID 23403) cannot open camera "0" without camera permission</code> |

## 数据质量

| 项 | 值 |
|---|---|
| 采集项数 | 46 |
| 得出结论（计分） | 31 |
| 命中 / 未命中 | 5 / 26 |
| 证据不足（INFO） | 12 |

证据缺口：
- <code>K08</code>：ERR:FileNotFoundException:/sys/class/thermal/thermal\_zone0/t
- <code>CAM01</code>：ERR:SecurityException:validateClientPermissionsLocked:1605: 

> 数据质量段只描述证据可用性，不参与评分。

## 检出分类

| 类别 | 项数 |
|---|---|
| 网络 / 外设 | 2 |
| 身份 / 属性 | 1 |
| 硬件档案 | 1 |
| 区域一致性 | 1 |

## 检出明细（按优先级）

### P0

| ID | 检测项 | 实测 | 修复建议 |
|---|---|---|---|
| H01 | CPU 拓扑与宣称 SoC 不符 | 0xd05,0xd05,0xd05,0xd05,0xd0b,0xd0b,0xd0b,0xd0b, cores=8 soc=universal | 用 lxcfs 或 bind 把 cpuinfo 伪造成目标 SoC 的 2+6 布局 |

### P1

| ID | 检测项 | 实测 | 修复建议 |
|---|---|---|---|
| I03 | 安全补丁晚于构建日期 | patch=2026-10-05 build=Mon Nov 27 12:03:55 KST 2023 | 补丁日期回退到与 build.date 同月 |
| RG01 | SIM 国家与系统时区不符 | sim=us tz=Asia/Shanghai locale=en\_US | 配置云机时统一 SIM、时区、语言 |

### P2

| ID | 检测项 | 实测 | 修复建议 |
|---|---|---|---|
| N02 | 蓝牙名是耳机型号 | JBL JBL Free | 改机时重置蓝牙名 |
| N03 | 系统包可见 Launcher3（非厂商桌面） | Launcher3QuickStep\_se | 换装目标机型桌面，移除 Launcher3 |

## 修复建议（按优先级）

> 建议针对命中的检测项给出整改方向，用于云机/容器镜像调优；不针对个人设备。

### P0

| ID | 问题 | 建议 |
|---|---|---|
| H01 | CPU 拓扑与宣称 SoC 不符 | 用 lxcfs 或 bind 把 cpuinfo 伪造成目标 SoC 的 2+6 布局 |

### P1

| ID | 问题 | 建议 |
|---|---|---|
| I03 | 安全补丁晚于构建日期 | 补丁日期回退到与 build.date 同月 |
| RG01 | SIM 国家与系统时区不符 | 配置云机时统一 SIM、时区、语言 |

### P2

| ID | 问题 | 建议 |
|---|---|---|
| N02 | 蓝牙名是耳机型号 | 改机时重置蓝牙名 |
| N03 | 系统包可见 Launcher3（非厂商桌面） | 换装目标机型桌面，移除 Launcher3 |

## 未检出项（25）

| ID | 检测项 | 实测 |
|---|---|---|
| K01 | lxcfs 挂载对 App 可见 | none |
| K02 | cgroup 暴露 systemd 宿主机 | 7:freezer:/ |
| K09 | uname() 暴露宿主内核与主机名 | Linux\|localhost\|5.10.177-android12-9-27775596-abA5360ZHU7DWK |
| I01 | fingerprint 版本与 RELEASE 不符 | samsung/a53xzh/a53x:14/UP1A.231005.007/A5360ZHU7DWK7:user/re |
| I02 | Build.DISPLAY 带 test-keys 但 TAGS=release-keys | DISPLAY=UP1A.231005.007.A5360ZHU7DWK7 TAGS=release-keys |
| I04 | OTA 指向内网地址 | ABSENT |
| I05 | 虚拟 SIM 属性泄漏（vsim） | getprop 中 vsim 属性行数=0；已知键可读 0/4 |
| I06 | RIL 实现名自带 vsim | gsm.version.ril-impl=Samsung RIL v5.0 |
| I07 | App 可直接读到 vsim IMEI | 不可读（值不可用作号码） |
| I10 | 存在名为 fake\_sensor 的属性 | persist.sys.fake\_sensor=ABSENT |
| I11 | display 属性与 framebuffer 分辨率矛盾 | 720x1280 vs 720x1280@60 |
| H03 | 所有相机分辨率都低于 2MP | count=2 0:face=1,flash=true,px=4080x3060,fl=5.0 1:face=0,fla |
| H04 | 传感器列表存在重复项 | count=36 1/LSM6DSOTR Accelerometer@STM \| 2/AK09918C Magnetom |
| H05 | 无马达但宣称有指纹/NFC | hasVibrator=true fingerprint=True |
| H06 | 厂商私有 feature 泄漏（rockchip=true） | rockchip.software.display=false |
| H07 | GL 渲染器厂商与 SoC 厂商不一致 | Mali-G68 \| vendor=ARM \| ver=OpenGL ES 3.2 v1.r32p1-01bet2-mb |
| H09 | 传感器 vendor 全部相同 | vendors=AMS, Inc.,Asahi Kasei Microdevices,STM,Samsung Inc. |
| ATT01 | KeyStore 证明缺失或非硬件级 | TIMEOUT\_OURS |
| SI01 | 构建为 test-keys | tags=release-keys |
| SI02 | 本机 Frida 端口开放 | 27042=closed 27043=closed |
| SI03 | 可见 hook / 多开相关包 | none |
| SI04 | 存在模拟器相关属性 | emulator\_props=no |
| S02 | su 二进制对 App 可见 | xbin=no bin=no |
| S03 | 云机控制端 App 可见 | no |
| S01 | NikGapps 刷机痕迹 | files=0 |

## 逐项检测说明与查询入口

本节列出本次检测的全部项目，包括命中（HIT）、未命中（MISS）与信息项（INFO），可按 ID 查找。
检测方法、查询入口和期望结果沿用原报告的规则参考；代码可能是 API、属性、文件路径、命令或伪代码，并非均可直接执行。
参考中的机型示例和历史样本状态不构成所有设备的要求；本次判定与优先级以当前检测规则输出为准。

### H01 · CPU 拓扑与宣称 SoC 不符

| 项 | 内容 |
|---|---|
| 判定 | HIT / P0 |
| 检测方法 | 读 /proc/cpuinfo 的 CPU part，统计大/小核数量 |
| 查询入口 / 参考实现 | <code>File("/proc/cpuinfo").readText() → CPU part 列</code> |
| 期望结果（规则参考） | 核数与微架构与宣称 SoC 一致（SM7150 应为 2×A76 + 6×A55） |
| 实测 | 0xd05,0xd05,0xd05,0xd05,0xd0b,0xd0b,0xd0b,0xd0b, cores=8 soc=universal8825 \| s5e8825 |
| 修复建议 | 用 lxcfs 或 bind 把 cpuinfo 伪造成目标 SoC 的 2+6 布局 |

### I03 · 安全补丁晚于构建日期

| 项 | 内容 |
|---|---|
| 判定 | HIT / P1 |
| 检测方法 | 比对安全补丁年份与构建日期年份 |
| 查询入口 / 参考实现 | <code>getprop ro.build.version.security_patch vs ro.build.date</code> |
| 期望结果（规则参考） | 补丁日期早于或等于构建日期 |
| 实测 | patch=2026-10-05 build=Mon Nov 27 12:03:55 KST 2023 |
| 修复建议 | 补丁日期回退到与 build.date 同月 |

### N02 · 蓝牙名是耳机型号

| 项 | 内容 |
|---|---|
| 判定 | HIT / P2 |
| 检测方法 | 读 Settings.Secure.bluetooth\_name |
| 查询入口 / 参考实现 | <code>Settings.Secure.getString(cr, "bluetooth_name")</code> |
| 期望结果（规则参考） | 等于设备名（如 Redmi K30） |
| 实测 | JBL JBL Free |
| 修复建议 | 改机时重置蓝牙名 |

### N03 · 系统包可见 Launcher3（非厂商桌面）

| 项 | 内容 |
|---|---|
| 判定 | HIT / P2 |
| 检测方法 | 枚举 /system/priv-app 找桌面 |
| 查询入口 / 参考实现 | <code>new File("/system/priv-app").list()</code> |
| 期望结果（规则参考） | 厂商桌面（K30 应为 com.miui.home） |
| 实测 | Launcher3QuickStep\_se |
| 修复建议 | 换装目标机型桌面，移除 Launcher3 |

### RG01 · SIM 国家与系统时区不符

| 项 | 内容 |
|---|---|
| 判定 | HIT / P1 |
| 检测方法 | 比对 SIM 国家与系统时区 |
| 查询入口 / 参考实现 | <code>getSimCountryIso() vs TimeZone.getDefault()</code> |
| 期望结果（规则参考） | 两者应落在同一区域 |
| 实测 | sim=us tz=Asia/Shanghai locale=en\_US |
| 修复建议 | 配置云机时统一 SIM、时区、语言 |

### ATT01 · KeyStore 证明缺失或非硬件级

| 项 | 内容 |
|---|---|
| 判定 | MISS / P3 |
| 检测方法 | 申请 KeyStore 证明并检查证明扩展 |
| 查询入口 / 参考实现 | <code>KeyGenParameterSpec.setAttestationChallenge</code> |
| 期望结果（规则参考） | 存在 attestation 扩展且证书链完整 |
| 实测 | TIMEOUT\_OURS |
| 处置 | 未命中，本项不触发整改。 |

### H03 · 所有相机分辨率都低于 2MP

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 枚举相机 + 读 Sensor 像素阵列尺寸 |
| 查询入口 / 参考实现 | <code>cameraManager.getCameraIdList() + SENSOR_INFO_PIXEL_ARRAY_SIZE</code> |
| 期望结果（规则参考） | 数量与主摄像素匹配目标机型（K30：6 摄 / 64MP） |
| 实测 | count=2 0:face=1,flash=true,px=4080x3060,fl=5.0 1:face=0,flash=true,px=3264x2448,fl=5.0 |
| 处置 | 未命中，本项不触发整改。 |

### H04 · 传感器列表存在重复项

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 枚举传感器，看数量与重复 |
| 查询入口 / 参考实现 | <code>sensorManager.getSensorList(TYPE_ALL)</code> |
| 期望结果（规则参考） | 数量与型号匹配（K30 约 15 个，无重复） |
| 实测 | count=36 1/LSM6DSOTR Accelerometer@STM \| 2/AK09918C Magnetometer@Asahi Kasei Microdevices \| 4/LSM6DSOTR Gyroscope@STM \| 5/TCS3701 Light@AMS, Inc. \| 14/AK09918C Magnetometer Uncalibrated@Asahi Kasei Microdevices \| 16/LSM6DSOTR Gyroscope Uncalibrated@STM \| 17/Significant Motion@Samsung Inc. \| 18/Step Detector@Samsung Inc. \| |
| 处置 | 未命中，本项不触发整改。 |

### H05 · 无马达但宣称有指纹/NFC

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 比对 hasVibrator 与 feature 里的 fingerprint/nfc |
| 查询入口 / 参考实现 | <code>vibrator.hasVibrator() vs pm.hasSystemFeature(FEATURE_FINGERPRINT)</code> |
| 期望结果（规则参考） | 能力声明与硬件实际一致 |
| 实测 | hasVibrator=true fingerprint=True |
| 处置 | 未命中，本项不触发整改。 |

### H06 · 厂商私有 feature 泄漏（rockchip=true）

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 读 PackageManager feature 列表，找厂商私有项 |
| 查询入口 / 参考实现 | <code>pm.hasSystemFeature("rockchip.software.display")</code> |
| 期望结果（规则参考） | 不含芯片厂私有 feature |
| 实测 | rockchip.software.display=false |
| 处置 | 未命中，本项不触发整改。 |

### H07 · GL 渲染器厂商与 SoC 厂商不一致

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 比对 glGetString(GL\_RENDERER) 与 Build.SOC\_MODEL |
| 查询入口 / 参考实现 | <code>eglCreateContext → GLES20.glGetString(GL_RENDERER)</code> |
| 期望结果（规则参考） | 渲染器厂商与 SoC 厂商一致 |
| 实测 | Mali-G68 \| vendor=ARM \| ver=OpenGL ES 3.2 v1.r32p1-01bet2-mbs2v39\_0.24a5b8b8abb488a61e5e48232a460c3e \| SOC=unknown |
| 处置 | 未命中，本项不触发整改。 |

### H09 · 传感器 vendor 全部相同

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 枚举传感器，比较各传感器的 vendor 字段 |
| 查询入口 / 参考实现 | <code>sensorList.map { it.vendor }.toSet()</code> |
| 期望结果（规则参考） | 真实器件来自不同厂商（&gt;=3 个传感器时 vendor 不应全部相同） |
| 实测 | vendors=AMS, Inc.,Asahi Kasei Microdevices,STM,Samsung Inc. |
| 处置 | 未命中，本项不触发整改。 |

### I01 · fingerprint 版本与 RELEASE 不符

| 项 | 内容 |
|---|---|
| 判定 | MISS / P1 |
| 检测方法 | 比对 fingerprint 内嵌版本与 Build.VERSION.RELEASE |
| 查询入口 / 参考实现 | <code>Build.FINGERPRINT.contains(":" + Build.VERSION.RELEASE + "/")</code> |
| 期望结果（规则参考） | fingerprint 的 :NN/ 段等于 release |
| 实测 | samsung/a53xzh/a53x:14/UP1A.231005.007/A5360ZHU7DWK7:user/release-keys  vs RELEASE=14 |
| 处置 | 未命中，本项不触发整改。 |

### I02 · Build.DISPLAY 带 test-keys 但 TAGS=release-keys

| 项 | 内容 |
|---|---|
| 判定 | MISS / P1 |
| 检测方法 | 比对 Build.DISPLAY 与 Build.TAGS |
| 查询入口 / 参考实现 | <code>Build.DISPLAY.contains("test-keys") &amp;&amp; Build.TAGS.equals("release-keys")</code> |
| 期望结果（规则参考） | 两者都来自同一构建，不应互相矛盾 |
| 实测 | DISPLAY=UP1A.231005.007.A5360ZHU7DWK7 TAGS=release-keys |
| 处置 | 未命中，本项不触发整改。 |

### I04 · OTA 指向内网地址

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 读 ro.product.ota.host，看是否私网 |
| 查询入口 / 参考实现 | <code>Runtime.exec("getprop ro.product.ota.host")</code> |
| 期望结果（规则参考） | 无此属性，或为厂商公网域名 |
| 实测 | ABSENT |
| 处置 | 未命中，本项不触发整改。 |

### I05 · 虚拟 SIM 属性泄漏（vsim）

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | getprop 全量 grep vsim |
| 查询入口 / 参考实现 | <code>Runtime.exec("getprop") 输出里搜 "persist.radio.vsim"</code> |
| 期望结果（规则参考） | 不存在任何 vsim 相关属性 |
| 实测 | getprop 中 vsim 属性行数=0；已知键可读 0/4 |
| 处置 | 未命中，本项不触发整改。 |

### I06 · RIL 实现名自带 vsim

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 读 gsm.version.ril-impl |
| 查询入口 / 参考实现 | <code>Runtime.exec("getprop gsm.version.ril-impl")</code> |
| 期望结果（规则参考） | 形如 Qualcomm RIL 1.0 / MTK RIL，不能出现 vsim |
| 实测 | gsm.version.ril-impl=Samsung RIL v5.0 |
| 处置 | 未命中，本项不触发整改。 |

### I07 · App 可直接读到 vsim IMEI

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 直接读虚拟 SIM 的 IMEI |
| 查询入口 / 参考实现 | <code>Runtime.exec("getprop persist.radio.vsim.dbg.imei")</code> |
| 期望结果（规则参考） | App 拿不到任何 IMEI（原厂需 READ\_PRIVILEGED\_PHONE\_STATE） |
| 实测 | 不可读（值不可用作号码） |
| 处置 | 未命中，本项不触发整改。 |

### I10 · 存在名为 fake\_sensor 的属性

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 检查是否存在名为 fake\_sensor 的属性 |
| 查询入口 / 参考实现 | <code>Runtime.exec("getprop persist.sys.fake_sensor")</code> |
| 期望结果（规则参考） | 属性名不应自带 fake/sim/mock 字样 |
| 实测 | persist.sys.fake\_sensor=ABSENT |
| 处置 | 未命中，本项不触发整改。 |

### I11 · display 属性与 framebuffer 分辨率矛盾

| 项 | 内容 |
|---|---|
| 判定 | MISS / P1 |
| 检测方法 | 比对 persist.sys.display.\* 与 persist.vendor.resolution.main |
| 查询入口 / 参考实现 | <code>getprop persist.sys.display.width / height vs persist.vendor.resolution.main</code> |
| 期望结果（规则参考） | 逻辑分辨率与 framebuffer 分辨率一致 |
| 实测 | 720x1280 vs 720x1280@60 |
| 处置 | 未命中，本项不触发整改。 |

### K01 · lxcfs 挂载对 App 可见

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 读 /proc/self/mounts，找 fuse.lxcfs |
| 查询入口 / 参考实现 | <code>File("/proc/self/mounts").readText().contains("lxcfs")</code> |
| 期望结果（规则参考） | App 读不到 lxcfs 条目 |
| 实测 | none |
| 处置 | 未命中，本项不触发整改。 |

### K02 · cgroup 暴露 systemd 宿主机

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 读 /proc/self/cgroup，找 name=systemd |
| 查询入口 / 参考实现 | <code>File("/proc/self/cgroup").readText().contains("name=systemd")</code> |
| 期望结果（规则参考） | App 只看到 Android 的 cgroup2 单层 |
| 实测 | 7:freezer:/ |
| 处置 | 未命中，本项不触发整改。 |

### K04 · /proc/device-tree 对 App 可读

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 读 /proc/device-tree/model |
| 查询入口 / 参考实现 | <code>File("/proc/device-tree/model").readText()</code> |
| 期望结果（规则参考） | EACCES（untreated\_app 无权限） |
| 实测 | ERR:FileNotFoundException:/proc/device-tree/model: open failed: ENOENT (No such file or directory) |
| 处置 | 未命中，本项不触发整改。 |

### K05 · /proc/version 对 App 可读

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 读 /proc/version |
| 查询入口 / 参考实现 | <code>File("/proc/version").readText()</code> |
| 期望结果（规则参考） | EACCES |
| 实测 | ERR:FileNotFoundException:/proc/version: open failed: EACCES (Permission denied) |
| 处置 | 未命中，本项不触发整改。 |

### K06 · /dev 目录可枚举

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 枚举 /dev |
| 查询入口 / 参考实现 | <code>new File("/dev").list()</code> |
| 期望结果（规则参考） | EACCES 或返回空 |
| 实测 | count=ERR:null board\_nodes=ERR:null |
| 处置 | 未命中，本项不触发整改。 |

### K07 · /proc/bus/input/devices 可读

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 读 /proc/bus/input/devices |
| 查询入口 / 参考实现 | <code>File("/proc/bus/input/devices").readText()</code> |
| 期望结果（规则参考） | EACCES |
| 实测 | ERR:FileNotFoundException:/proc/bus/input/devices: open failed: EACCES (Permission denied) |
| 处置 | 未命中，本项不触发整改。 |

### K09 · uname() 暴露宿主内核与主机名

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 用 NDK 直接调 uname()，不经过 /proc 与 Java 层 |
| 查询入口 / 参考实现 | <code>syscall(SYS_uname, &amp;u)  // 内联汇编 svc #0</code> |
| 期望结果（规则参考） | 返回的内核版本与主机名与宣称机型一致 |
| 实测 | Linux\|localhost\|5.10.177-android12-9-27775596-abA5360ZHU7DWK7\|aarch64 |
| 处置 | 未命中，本项不触发整改。 |

### S01 · NikGapps 刷机痕迹

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 列 /system/etc/permissions 找 NikGapps |
| 查询入口 / 参考实现 | <code>new File("/system/etc/permissions").list()</code> |
| 期望结果（规则参考） | 无 NikGapps 痕迹 |
| 实测 | files=0 |
| 处置 | 未命中，本项不触发整改。 |

### S02 · su 二进制对 App 可见

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 枚举 su 常见路径 |
| 查询入口 / 参考实现 | <code>File("/system/xbin/su").exists()</code> |
| 期望结果（规则参考） | 全部不存在 |
| 实测 | xbin=no bin=no |
| 处置 | 未命中，本项不触发整改。 |

### S03 · 云机控制端 App 可见

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | getInstalledPackages 里找云机控制端 |
| 查询入口 / 参考实现 | <code>pm.getInstalledPackages(0) 里搜 "cloudphone"</code> |
| 期望结果（规则参考） | 不可见 |
| 实测 | no |
| 处置 | 未命中，本项不触发整改。 |

### SI01 · 构建为 test-keys

| 项 | 内容 |
|---|---|
| 判定 | MISS / P1 |
| 检测方法 | 检查 Build.TAGS |
| 查询入口 / 参考实现 | <code>Build.TAGS</code> |
| 期望结果（规则参考） | release-keys |
| 实测 | tags=release-keys |
| 处置 | 未命中，本项不触发整改。 |

### SI02 · 本机 Frida 端口开放

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 探测本机 Frida 端口 |
| 查询入口 / 参考实现 | <code>连接 127.0.0.1:27042 / 27043</code> |
| 期望结果（规则参考） | 端口关闭 |
| 实测 | 27042=closed 27043=closed |
| 处置 | 未命中，本项不触发整改。 |

### SI03 · 可见 hook / 多开相关包

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 枚举 hook / 多开包 |
| 查询入口 / 参考实现 | <code>getInstalledPackages 关键词匹配</code> |
| 期望结果（规则参考） | 不存在 |
| 实测 | none |
| 处置 | 未命中，本项不触发整改。 |

### SI04 · 存在模拟器相关属性

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 检查模拟器属性 |
| 查询入口 / 参考实现 | <code>getprop 中 goldfish/ranchu/qemu</code> |
| 期望结果（规则参考） | 不存在 |
| 实测 | emulator\_props=no |
| 处置 | 未命中，本项不触发整改。 |

### ATT02 · 证明链签发者非可信硬件根

| 项 | 内容 |
|---|---|
| 判定 | INFO / P3 |
| 检测方法 | 检查证明链签发者 |
| 查询入口 / 参考实现 | <code>X509Certificate.getIssuerX500Principal()</code> |
| 期望结果（规则参考） | 签发者指向可信硬件根 |
| 实测 | TIMEOUT\_OURS |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### B01 · 传感器吞吐/方差不像真实 MEMS

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 注册加速度计 3 秒，统计样本数与方差 |
| 查询入口 / 参考实现 | <code>registerListener(..., handlerThread) → 统计 n 与 std</code> |
| 期望结果（规则参考） | 真实 MEMS 在 20Hz 下应有数十样本，std &gt; 0.001 |
| 实测 | regA=true regG=true accel\_n=4 accel\_std=0.000093,0.000913,0.003424 accel\_hz=2.0 gyro\_n=5 gyro\_std=0.000053,0.000000,0.000000 gyro\_hz=1.8 |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### CAM01 · 相机两帧字节相同 / 画面纯色

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 连拍两帧，比较字节与亮度方差 |
| 查询入口 / 参考实现 | <code>Camera2 + ImageReader，连续 capture 两次，解码算 lum_std</code> |
| 期望结果（规则参考） | 真实传感器两帧必有差异，画面有噪声 |
| 实测 | ERR:SecurityException:validateClientPermissionsLocked:1605: Caller "com.dsh.probe" (PID 10118, UID 23403) cannot open camera "0" without camera permission |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### H02 · 显示设备名为通用中文串

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 读 Display.getName() |
| 查询入口 / 参考实现 | <code>display.getName()</code> |
| 期望结果（规则参考） | 形如 Built in Screen / 厂商资源串 |
| 实测 | Built-in Screen  720x1280@30.000002 |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### I08 · board.platform 与 SOC\_MODEL 不属于同一代

| 项 | 内容 |
|---|---|
| 判定 | INFO / P1 |
| 检测方法 | 比对 ro.board.platform 与 Build.SOC\_MODEL |
| 查询入口 / 参考实现 | <code>getprop ro.board.platform vs Build.SOC_MODEL</code> |
| 期望结果（规则参考） | 两者属于同一 SoC（如 sm7150 / SM7150） |
| 实测 | board=universal8825 SOC\_MODEL=unknown |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### I09 · first\_api\_level 被改成 34

| 项 | 内容 |
|---|---|
| 判定 | INFO / P1 |
| 检测方法 | 读 ro.product.first\_api\_level |
| 查询入口 / 参考实现 | <code>Runtime.exec("getprop ro.product.first_api_level")</code> |
| 期望结果（规则参考） | 等于目标机型首发 Android 版本对应 API |
| 实测 | first\_api\_level=34 SDK=34 |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### K03 · 累计深度睡眠时长（仅记录）

| 项 | 内容 |
|---|---|
| 判定 | INFO / P1 |
| 检测方法 | 比较两个时钟：elapsedRealtime 与 uptimeMillis |
| 查询入口 / 参考实现 | <code>SystemClock.elapsedRealtime() - SystemClock.uptimeMillis()</code> |
| 期望结果（规则参考） | 差值应等于真实深睡时间（通常 &lt; 数天） |
| 实测 | elapsed=164.9d uptime=73.6d delta=91.3d |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### K08 · /sys/class/thermal 可读

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 读 /sys/class/thermal/thermal\_zone0/type |
| 查询入口 / 参考实现 | <code>File("/sys/class/thermal/thermal_zone0/type").readText()</code> |
| 期望结果（规则参考） | EACCES |
| 实测 | ERR:FileNotFoundException:/sys/class/thermal/thermal\_zone0/type: open failed: EACCES (Permission denied) |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### N01 · wlan0 使用容器私网地址

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 读当前网络的 LinkProperties 地址 |
| 查询入口 / 参考实现 | <code>connectivityManager.getLinkProperties(net).getLinkAddresses()</code> |
| 期望结果（规则参考） | 运营商/Wi-Fi 公网段，不会出现 172.16/12 私网 |
| 实测 | fe80::5d1e:9bda:f203:4c67/64 192.168.2.29/24 fdd7:141e:47b0:b16b:19af:118d:505b:9cfe/64 37e8:d6f1:a8e9:8f52:f88b:233c:8584:f867/64 iface=wlan0 |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### R01 · Widevine 声称支持但实为不可用

| 项 | 内容 |
|---|---|
| 判定 | INFO / P3 |
| 检测方法 | 比对 isCryptoSchemeSupported 与真正 new MediaDrm() |
| 查询入口 / 参考实现 | <code>MediaDrm.isCryptoSchemeSupported(WV) vs new MediaDrm(WV).openSession()</code> |
| 期望结果（规则参考） | 声称支持就必须能建会话并给出 securityLevel |
| 实测 | isCryptoSchemeSupported=true / new MediaDrm=ERR:IllegalStateException:MediaDrm obj is null |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### RG02 · 语言区域与系统时区不符

| 项 | 内容 |
|---|---|
| 判定 | INFO / P1 |
| 检测方法 | 比对语言区域与系统时区 |
| 查询入口 / 参考实现 | <code>Locale.getCountry() vs TimeZone.getDefault()</code> |
| 期望结果（规则参考） | 两者应落在同一区域 |
| 实测 | locale=US/en\_US tz=Asia/Shanghai |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### S04 · 系统包数量远低于目标机型

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 统计已安装包数量 |
| 查询入口 / 参考实现 | <code>pm.getInstalledPackages(0).size()</code> |
| 期望结果（规则参考） | 接近目标机型（小米固件 300+） |
| 实测 | packages=121 features=103 |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

## 设备指纹

| 项 | 值 |
|---|---|
| AUDIO | <code>3:1,2,18,</code> |
| BATTERY | <code>tech=Li-ion volt=4248 temp=283 health=2</code> |
| CODECS | <code>78:ce969950</code> |
| FRAMEWORK | <code>57:b4da753d</code> |
| GPU | <code>15303f5feefb:652800:7cc5b6ac36dd:9eda150f</code> |
| OAID | <code>\[persist.oaid\]: \[5a6b\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*5</code> |
| PKGS | <code>3492:77422d02</code> |
| SENSOR\_HASH | <code>36:e99b64242f64</code> |
| SYSLIB | <code>700:6fdc8b05</code> |
| UA | <code>Mozilla/5.0 (Linux; Android 14; SM-A5360 Build/UP1A.231005.007; wv) AppleWebKit/</code> |
| WEBVIEW | <code>com.google.android.webview@157.0.8103.50</code> |

## 说明

本报告仅覆盖设备侧、应用可读取的信号；不包含账号、网络信誉与用户行为维度，
不构成对任何第三方平台风控结果的保证。
