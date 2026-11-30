# 设备环境检测报告

| 项 | 值 |
|---|---|
| 检测对象 | samsung SM-A5360 |
| 系统版本 | Android 14 |
| 检测时间 | 2026-11-30 14:27 |
| 采集方式 | 应用进程内读取，未使用 root |

## 结论

共 35 项检查，检出 **14 项**异常。

**相对指数　60 / 100**

> 相对指数 = 未命中 ÷ 计分 × 100，仅用于同一设备不同时间的纵向对比，不代表安全等级。

## 设备画像（观察事实）

| 段 | 字段 | 值 | 来源 | 状态 |
|---|---|---|---|---|
| identity | model | <code>SM-A5360</code> | Build&#46;MODEL | OK |
| identity | soc&#95;claimed | <code>-</code> | Build&#46;SOC&#95;MODEL | UNKNOWN |
| system | android | <code>14</code> | Build&#46;VERSION&#46;RELEASE | OK |
| system | security&#95;patch | <code>2026-10-05</code> | ro&#46;build&#46;version&#46;security&#95;patch | OK |
| runtime | selinux | <code>u&#58;r&#58;untrusted&#95;app&#58;s0&#58;c106,c256,c512,c768</code> | /proc/self/attr/current | OK |
| collector | probe&#95;version | <code>1&#46;6&#46;4</code> | probe | OK |
| collector | ruleset | <code>1&#46;1&#46;0</code> | score | OK |
| collector | fingerprint | <code>39e2274d07380345</code> | score | OK |

## 身份多来源一致性（不计分）

一致 12 · 冲突 0 · 证据不足 4

证据不足的事实： <code>model</code>（single&#95;source）、<code>device&#95;name</code>（single&#95;source）、<code>soc&#95;platform</code>（single&#95;source）、<code>kernel&#95;version</code>（no&#95;usable&#95;source）

> 一致性结论只比对同一事实的多来源，不构成评分；缺失/权限拒绝不计为冲突。

## 数据质量

| 项 | 值 |
|---|---|
| 采集项数 | 46 |
| 得出结论（计分） | 35 |
| 命中 / 未命中 | 14 / 21 |
| 证据不足（INFO） | 11 |

证据缺口：
- <code>K08</code>：<code>ERR&#58;FileNotFoundException&#58;/sys/class/thermal/thermal&#95;zone0/t</code>

> 数据质量段只描述证据可用性，不参与评分。

## 检出分类

| 类别 | 项数 |
|---|---|
| 身份 / 属性 | 6 |
| 硬件档案 | 4 |
| 行为层 | 1 |
| 区域一致性 | 1 |
| 网络 / 外设 | 1 |
| 系统完整性 | 1 |

## 检出明细（按优先级）

### P0

| ID | 检测项 | 实测 | 修复建议 |
|---|---|---|---|
| I04 | OTA 指向内网地址 | <code>192&#46;168&#46;1&#46;1&#58;8888</code> | 直接删除该属性（原厂机型没有这个 key） |
| I05 | 虚拟 SIM 属性泄漏（vsim） | <code>count=75</code> | 属性名与值全部改名（如 persist&#46;vendor&#46;radio&#46;dbg&#46;&#42;）+ SELinux 限权 |
| I06 | RIL 实现名自带 vsim | <code>vsim-ril 1&#46;0</code> | 改为与目标平台匹配的 RIL 实现名 |
| I07 | App 可直接读到 vsim IMEI | <code>3522&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;85</code> | 与 I05 同批处理，属性必须不可读 |
| I10 | 存在名为 fake&#95;sensor 的属性 | <code>persist&#46;sys&#46;fake&#95;sensor=0</code> | 删除或改名 |
| H01 | CPU 拓扑与宣称 SoC 不符 | <code>0xd05,0xd05,0xd05,0xd05,0xd0b,0xd0b,0xd0b,0xd0b, cores=8 soc=universal</code> | 用 lxcfs 或 bind 把 cpuinfo 伪造成目标 SoC 的 2+6 布局 |

### P1

| ID | 检测项 | 实测 | 修复建议 |
|---|---|---|---|
| I03 | 安全补丁晚于构建日期 | <code>patch=2026-10-05 build=Mon Nov 27 12&#58;03&#58;55 KST 2023</code> | 补丁日期回退到与 build&#46;date 同月 |
| RG01 | SIM 国家与系统时区不符 | <code>sim=us tz=Asia/Shanghai locale=en&#95;US</code> | 配置云机时统一 SIM、时区、语言 |

### P2

| ID | 检测项 | 实测 | 修复建议 |
|---|---|---|---|
| H03 | 所有相机分辨率都低于 2MP | <code>count=2 0&#58;face=1,flash=true,px=1280x720,fl=5&#46;0 1&#58;face=0,flash=true,px=</code> | 按目标机型 BOM 补齐 camera id 与 characteristics |
| H05 | 无马达但宣称有指纹/NFC | <code>hasVibrator=false fingerprint=True</code> | 要么补马达实现，要么去掉 fingerprint/nfc 声明 |
| H06 | 厂商私有 feature 泄漏（rockchip=true） | <code>rockchip&#46;software&#46;display=true</code> | 删除该 feature XML 或改名 |
| CAM01 | 相机两帧字节相同 / 画面纯色 | <code>frames=2 identical=true bytes=399768/399768 lum&#95;std=0&#46;00</code> | 接入真实采集链路，或注入逐帧变化的图像 |
| N03 | 系统包可见 Launcher3（非厂商桌面） | <code>Launcher3QuickStep&#95;se </code> | 换装目标机型桌面，移除 Launcher3 |
| S01 | NikGapps 刷机痕迹 | <code>files=2</code> | 把 GMS 集成进产品分区并改名 |

## 修复建议（按优先级）

> 建议针对命中的检测项给出整改方向，用于云机/容器镜像调优；不针对个人设备。

### P0

| ID | 问题 | 建议 |
|---|---|---|
| I04 | OTA 指向内网地址 | 直接删除该属性（原厂机型没有这个 key） |
| I05 | 虚拟 SIM 属性泄漏（vsim） | 属性名与值全部改名（如 persist&#46;vendor&#46;radio&#46;dbg&#46;&#42;）+ SELinux 限权 |
| I06 | RIL 实现名自带 vsim | 改为与目标平台匹配的 RIL 实现名 |
| I07 | App 可直接读到 vsim IMEI | 与 I05 同批处理，属性必须不可读 |
| I10 | 存在名为 fake&#95;sensor 的属性 | 删除或改名 |
| H01 | CPU 拓扑与宣称 SoC 不符 | 用 lxcfs 或 bind 把 cpuinfo 伪造成目标 SoC 的 2+6 布局 |

### P1

| ID | 问题 | 建议 |
|---|---|---|
| I03 | 安全补丁晚于构建日期 | 补丁日期回退到与 build&#46;date 同月 |
| RG01 | SIM 国家与系统时区不符 | 配置云机时统一 SIM、时区、语言 |

### P2

| ID | 问题 | 建议 |
|---|---|---|
| H03 | 所有相机分辨率都低于 2MP | 按目标机型 BOM 补齐 camera id 与 characteristics |
| H05 | 无马达但宣称有指纹/NFC | 要么补马达实现，要么去掉 fingerprint/nfc 声明 |
| H06 | 厂商私有 feature 泄漏（rockchip=true） | 删除该 feature XML 或改名 |
| CAM01 | 相机两帧字节相同 / 画面纯色 | 接入真实采集链路，或注入逐帧变化的图像 |
| N03 | 系统包可见 Launcher3（非厂商桌面） | 换装目标机型桌面，移除 Launcher3 |
| S01 | NikGapps 刷机痕迹 | 把 GMS 集成进产品分区并改名 |

## 未检出项（21）

| ID | 检测项 | 实测 |
|---|---|---|
| K01 | lxcfs 挂载对 App 可见 | <code>none</code> |
| K02 | cgroup 暴露 systemd 宿主机 | <code>7&#58;freezer&#58;/</code> |
| K04 | /proc/device-tree 对 App 可读 | <code>ERR&#58;FileNotFoundException&#58;/proc/device-tree/model&#58; open fail</code> |
| K05 | /proc/version 对 App 可读 | <code>ERR&#58;FileNotFoundException&#58;/proc/version&#58; open failed&#58; EACCES</code> |
| K06 | /dev 目录可枚举 | <code>count=ERR&#58;null board&#95;nodes=ERR&#58;null</code> |
| K07 | /proc/bus/input/devices 可读 | <code>ERR&#58;FileNotFoundException&#58;/proc/bus/input/devices&#58; open fail</code> |
| K09 | uname() 暴露宿主内核与主机名 | <code>Linux&#124;localhost&#124;5&#46;10&#46;177-android12-9-27775596-abA5360ZHU7DWK</code> |
| I01 | fingerprint 版本与 RELEASE 不符 | <code>samsung/a53xzh/a53x&#58;14/UP1A&#46;231005&#46;007/A5360ZHU7DWK7&#58;user/re</code> |
| I02 | Build&#46;DISPLAY 带 test-keys 但 TAGS=release-keys | <code>DISPLAY=UP1A&#46;231005&#46;007&#46;A5360ZHU7DWK7 TAGS=release-keys</code> |
| I11 | display 属性与 framebuffer 分辨率矛盾 | <code>720x1280 vs 720x1280&#64;60</code> |
| H04 | 传感器列表存在重复项 | <code>count=36 1/LSM6DSOTR Accelerometer&#64;STM &#124; 2/AK09918C Magnetom</code> |
| H07 | GL 渲染器厂商与 SoC 厂商不一致 | <code>Mali-G68 &#124; vendor=ARM &#124; ver=OpenGL ES 3&#46;2 v1&#46;r32p1-01bet2-mb</code> |
| H09 | 传感器 vendor 全部相同 | <code>vendors=AMS, Inc&#46;,Asahi Kasei Microdevices,STM,Samsung Inc&#46;</code> |
| ATT01 | KeyStore 证明缺失或非硬件级 | <code>TIMEOUT&#95;OURS</code> |
| SI01 | 构建为 test-keys | <code>tags=release-keys</code> |
| SI02 | 本机 Frida 端口开放 | <code>27042=closed 27043=closed</code> |
| SI03 | 可见 hook / 多开相关包 | <code>none</code> |
| SI04 | 存在模拟器相关属性 | <code>emulator&#95;props=no</code> |
| S02 | su 二进制对 App 可见 | <code>xbin=no bin=no</code> |
| S03 | 云机控制端 App 可见 | <code>no</code> |
| N02 | 蓝牙名是耳机型号 | <code>JBL JBL Free</code> |

## 逐项检测说明与查询入口

本节列出本次检测的全部项目，包括命中（HIT）、未命中（MISS）与信息项（INFO），可按 ID 查找。
检测方法、查询入口和期望结果沿用原报告的规则参考；代码可能是 API、属性、文件路径、命令或伪代码，并非均可直接执行。
参考中的机型示例和历史样本状态不构成所有设备的要求；本次判定与优先级以当前检测规则输出为准。

### CAM01 · 相机两帧字节相同 / 画面纯色

| 项 | 内容 |
|---|---|
| 判定 | HIT / P2 |
| 检测方法 | 连拍两帧，比较字节与亮度方差 |
| 查询入口 / 参考实现 | <code>Camera2 + ImageReader，连续 capture 两次，解码算 lum&#95;std</code> |
| 期望结果（规则参考） | 真实传感器两帧必有差异，画面有噪声 |
| 实测 | <code>frames=2 identical=true bytes=399768/399768 lum&#95;std=0&#46;00</code> |
| 修复建议 | 接入真实采集链路，或注入逐帧变化的图像 |

### H01 · CPU 拓扑与宣称 SoC 不符

| 项 | 内容 |
|---|---|
| 判定 | HIT / P0 |
| 检测方法 | 读 /proc/cpuinfo 的 CPU part，统计大/小核数量 |
| 查询入口 / 参考实现 | <code>File("/proc/cpuinfo")&#46;readText() → CPU part 列</code> |
| 期望结果（规则参考） | 核数与微架构与宣称 SoC 一致（SM7150 应为 2×A76 + 6×A55） |
| 实测 | <code>0xd05,0xd05,0xd05,0xd05,0xd0b,0xd0b,0xd0b,0xd0b, cores=8 soc=universal8825 &#124; s5e8825</code> |
| 修复建议 | 用 lxcfs 或 bind 把 cpuinfo 伪造成目标 SoC 的 2+6 布局 |

### H03 · 所有相机分辨率都低于 2MP

| 项 | 内容 |
|---|---|
| 判定 | HIT / P2 |
| 检测方法 | 枚举相机 + 读 Sensor 像素阵列尺寸 |
| 查询入口 / 参考实现 | <code>cameraManager&#46;getCameraIdList() + SENSOR&#95;INFO&#95;PIXEL&#95;ARRAY&#95;SIZE</code> |
| 期望结果（规则参考） | 数量与主摄像素匹配目标机型（K30：6 摄 / 64MP） |
| 实测 | <code>count=2 0&#58;face=1,flash=true,px=1280x720,fl=5&#46;0 1&#58;face=0,flash=true,px=1280x720,fl=5&#46;0 </code> |
| 修复建议 | 按目标机型 BOM 补齐 camera id 与 characteristics |

### H05 · 无马达但宣称有指纹/NFC

| 项 | 内容 |
|---|---|
| 判定 | HIT / P2 |
| 检测方法 | 比对 hasVibrator 与 feature 里的 fingerprint/nfc |
| 查询入口 / 参考实现 | <code>vibrator&#46;hasVibrator() vs pm&#46;hasSystemFeature(FEATURE&#95;FINGERPRINT)</code> |
| 期望结果（规则参考） | 能力声明与硬件实际一致 |
| 实测 | <code>hasVibrator=false fingerprint=True</code> |
| 修复建议 | 要么补马达实现，要么去掉 fingerprint/nfc 声明 |

### H06 · 厂商私有 feature 泄漏（rockchip=true）

| 项 | 内容 |
|---|---|
| 判定 | HIT / P2 |
| 检测方法 | 读 PackageManager feature 列表，找厂商私有项 |
| 查询入口 / 参考实现 | <code>pm&#46;hasSystemFeature("rockchip&#46;software&#46;display")</code> |
| 期望结果（规则参考） | 不含芯片厂私有 feature |
| 实测 | <code>rockchip&#46;software&#46;display=true</code> |
| 修复建议 | 删除该 feature XML 或改名 |

### I03 · 安全补丁晚于构建日期

| 项 | 内容 |
|---|---|
| 判定 | HIT / P1 |
| 检测方法 | 比对安全补丁年份与构建日期年份 |
| 查询入口 / 参考实现 | <code>getprop ro&#46;build&#46;version&#46;security&#95;patch vs ro&#46;build&#46;date</code> |
| 期望结果（规则参考） | 补丁日期早于或等于构建日期 |
| 实测 | <code>patch=2026-10-05 build=Mon Nov 27 12&#58;03&#58;55 KST 2023</code> |
| 修复建议 | 补丁日期回退到与 build&#46;date 同月 |

### I04 · OTA 指向内网地址

| 项 | 内容 |
|---|---|
| 判定 | HIT / P0 |
| 检测方法 | 读 ro&#46;product&#46;ota&#46;host，看是否私网 |
| 查询入口 / 参考实现 | <code>Runtime&#46;exec("getprop ro&#46;product&#46;ota&#46;host")</code> |
| 期望结果（规则参考） | 无此属性，或为厂商公网域名 |
| 实测 | <code>192&#46;168&#46;1&#46;1&#58;8888</code> |
| 修复建议 | 直接删除该属性（原厂机型没有这个 key） |

### I05 · 虚拟 SIM 属性泄漏（vsim）

| 项 | 内容 |
|---|---|
| 判定 | HIT / P0 |
| 检测方法 | getprop 全量 grep vsim |
| 查询入口 / 参考实现 | <code>Runtime&#46;exec("getprop") 输出里搜 "persist&#46;radio&#46;vsim"</code> |
| 期望结果（规则参考） | 不存在任何 vsim 相关属性 |
| 实测 | <code>count=75</code> |
| 修复建议 | 属性名与值全部改名（如 persist&#46;vendor&#46;radio&#46;dbg&#46;&#42;）+ SELinux 限权 |

### I06 · RIL 实现名自带 vsim

| 项 | 内容 |
|---|---|
| 判定 | HIT / P0 |
| 检测方法 | 读 gsm&#46;version&#46;ril-impl |
| 查询入口 / 参考实现 | <code>Runtime&#46;exec("getprop gsm&#46;version&#46;ril-impl")</code> |
| 期望结果（规则参考） | 形如 Qualcomm RIL 1&#46;0 / MTK RIL，不能出现 vsim |
| 实测 | <code>vsim-ril 1&#46;0</code> |
| 修复建议 | 改为与目标平台匹配的 RIL 实现名 |

### I07 · App 可直接读到 vsim IMEI

| 项 | 内容 |
|---|---|
| 判定 | HIT / P0 |
| 检测方法 | 直接读虚拟 SIM 的 IMEI |
| 查询入口 / 参考实现 | <code>Runtime&#46;exec("getprop persist&#46;radio&#46;vsim&#46;dbg&#46;imei")</code> |
| 期望结果（规则参考） | App 拿不到任何 IMEI（原厂需 READ&#95;PRIVILEGED&#95;PHONE&#95;STATE） |
| 实测 | <code>3522&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;85</code> |
| 修复建议 | 与 I05 同批处理，属性必须不可读 |

### I10 · 存在名为 fake&#95;sensor 的属性

| 项 | 内容 |
|---|---|
| 判定 | HIT / P0 |
| 检测方法 | 检查是否存在名为 fake&#95;sensor 的属性 |
| 查询入口 / 参考实现 | <code>Runtime&#46;exec("getprop persist&#46;sys&#46;fake&#95;sensor")</code> |
| 期望结果（规则参考） | 属性名不应自带 fake/sim/mock 字样 |
| 实测 | <code>persist&#46;sys&#46;fake&#95;sensor=0</code> |
| 修复建议 | 删除或改名 |

### N03 · 系统包可见 Launcher3（非厂商桌面）

| 项 | 内容 |
|---|---|
| 判定 | HIT / P2 |
| 检测方法 | 枚举 /system/priv-app 找桌面 |
| 查询入口 / 参考实现 | <code>new File("/system/priv-app")&#46;list()</code> |
| 期望结果（规则参考） | 厂商桌面（K30 应为 com&#46;miui&#46;home） |
| 实测 | <code>Launcher3QuickStep&#95;se </code> |
| 修复建议 | 换装目标机型桌面，移除 Launcher3 |

### RG01 · SIM 国家与系统时区不符

| 项 | 内容 |
|---|---|
| 判定 | HIT / P1 |
| 检测方法 | 比对 SIM 国家与系统时区 |
| 查询入口 / 参考实现 | <code>getSimCountryIso() vs TimeZone&#46;getDefault()</code> |
| 期望结果（规则参考） | 两者应落在同一区域 |
| 实测 | <code>sim=us tz=Asia/Shanghai locale=en&#95;US</code> |
| 修复建议 | 配置云机时统一 SIM、时区、语言 |

### S01 · NikGapps 刷机痕迹

| 项 | 内容 |
|---|---|
| 判定 | HIT / P2 |
| 检测方法 | 列 /system/etc/permissions 找 NikGapps |
| 查询入口 / 参考实现 | <code>new File("/system/etc/permissions")&#46;list()</code> |
| 期望结果（规则参考） | 无 NikGapps 痕迹 |
| 实测 | <code>files=2</code> |
| 修复建议 | 把 GMS 集成进产品分区并改名 |

### ATT01 · KeyStore 证明缺失或非硬件级

| 项 | 内容 |
|---|---|
| 判定 | MISS / P3 |
| 检测方法 | 申请 KeyStore 证明并检查证明扩展 |
| 查询入口 / 参考实现 | <code>KeyGenParameterSpec&#46;setAttestationChallenge</code> |
| 期望结果（规则参考） | 存在 attestation 扩展且证书链完整 |
| 实测 | <code>TIMEOUT&#95;OURS</code> |
| 处置 | 未命中，本项不触发整改。 |

### H04 · 传感器列表存在重复项

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 枚举传感器，看数量与重复 |
| 查询入口 / 参考实现 | <code>sensorManager&#46;getSensorList(TYPE&#95;ALL)</code> |
| 期望结果（规则参考） | 数量与型号匹配（K30 约 15 个，无重复） |
| 实测 | <code>count=36 1/LSM6DSOTR Accelerometer&#64;STM &#124; 2/AK09918C Magnetometer&#64;Asahi Kasei Microdevices &#124; 4/LSM6DSOTR Gyroscope&#64;STM &#124; 5/TCS3701 Light&#64;AMS, Inc&#46; &#124; 14/AK09918C Magnetometer Uncalibrated&#64;Asahi Kasei Microdevices &#124; 16/LSM6DSOTR Gyroscope Uncalibrated&#64;STM &#124; 17/Significant Motion&#64;Samsung Inc&#46; &#124; 18/Step Detector&#64;Samsung Inc&#46; &#124; </code> |
| 处置 | 未命中，本项不触发整改。 |

### H07 · GL 渲染器厂商与 SoC 厂商不一致

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 比对 glGetString(GL&#95;RENDERER) 与 Build&#46;SOC&#95;MODEL |
| 查询入口 / 参考实现 | <code>eglCreateContext → GLES20&#46;glGetString(GL&#95;RENDERER)</code> |
| 期望结果（规则参考） | 渲染器厂商与 SoC 厂商一致 |
| 实测 | <code>Mali-G68 &#124; vendor=ARM &#124; ver=OpenGL ES 3&#46;2 v1&#46;r32p1-01bet2-mbs2v39&#95;0&#46;24a5b8b8abb488a61e5e48232a460c3e &#124; SOC=unknown</code> |
| 处置 | 未命中，本项不触发整改。 |

### H09 · 传感器 vendor 全部相同

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 枚举传感器，比较各传感器的 vendor 字段 |
| 查询入口 / 参考实现 | <code>sensorList&#46;map { it&#46;vendor }&#46;toSet()</code> |
| 期望结果（规则参考） | 真实器件来自不同厂商（&gt;=3 个传感器时 vendor 不应全部相同） |
| 实测 | <code>vendors=AMS, Inc&#46;,Asahi Kasei Microdevices,STM,Samsung Inc&#46;</code> |
| 处置 | 未命中，本项不触发整改。 |

### I01 · fingerprint 版本与 RELEASE 不符

| 项 | 内容 |
|---|---|
| 判定 | MISS / P1 |
| 检测方法 | 比对 fingerprint 内嵌版本与 Build&#46;VERSION&#46;RELEASE |
| 查询入口 / 参考实现 | <code>Build&#46;FINGERPRINT&#46;contains("&#58;" + Build&#46;VERSION&#46;RELEASE + "/")</code> |
| 期望结果（规则参考） | fingerprint 的 &#58;NN/ 段等于 release |
| 实测 | <code>samsung/a53xzh/a53x&#58;14/UP1A&#46;231005&#46;007/A5360ZHU7DWK7&#58;user/release-keys  vs RELEASE=14</code> |
| 处置 | 未命中，本项不触发整改。 |

### I02 · Build&#46;DISPLAY 带 test-keys 但 TAGS=release-keys

| 项 | 内容 |
|---|---|
| 判定 | MISS / P1 |
| 检测方法 | 比对 Build&#46;DISPLAY 与 Build&#46;TAGS |
| 查询入口 / 参考实现 | <code>Build&#46;DISPLAY&#46;contains("test-keys") &amp;&amp; Build&#46;TAGS&#46;equals("release-keys")</code> |
| 期望结果（规则参考） | 两者都来自同一构建，不应互相矛盾 |
| 实测 | <code>DISPLAY=UP1A&#46;231005&#46;007&#46;A5360ZHU7DWK7 TAGS=release-keys</code> |
| 处置 | 未命中，本项不触发整改。 |

### I11 · display 属性与 framebuffer 分辨率矛盾

| 项 | 内容 |
|---|---|
| 判定 | MISS / P1 |
| 检测方法 | 比对 persist&#46;sys&#46;display&#46;&#42; 与 persist&#46;vendor&#46;resolution&#46;main |
| 查询入口 / 参考实现 | <code>getprop persist&#46;sys&#46;display&#46;width / height vs persist&#46;vendor&#46;resolution&#46;main</code> |
| 期望结果（规则参考） | 逻辑分辨率与 framebuffer 分辨率一致 |
| 实测 | <code>720x1280 vs 720x1280&#64;60</code> |
| 处置 | 未命中，本项不触发整改。 |

### K01 · lxcfs 挂载对 App 可见

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 读 /proc/self/mounts，找 fuse&#46;lxcfs |
| 查询入口 / 参考实现 | <code>File("/proc/self/mounts")&#46;readText()&#46;contains("lxcfs")</code> |
| 期望结果（规则参考） | App 读不到 lxcfs 条目 |
| 实测 | <code>none</code> |
| 处置 | 未命中，本项不触发整改。 |

### K02 · cgroup 暴露 systemd 宿主机

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 读 /proc/self/cgroup，找 name=systemd |
| 查询入口 / 参考实现 | <code>File("/proc/self/cgroup")&#46;readText()&#46;contains("name=systemd")</code> |
| 期望结果（规则参考） | App 只看到 Android 的 cgroup2 单层 |
| 实测 | <code>7&#58;freezer&#58;/</code> |
| 处置 | 未命中，本项不触发整改。 |

### K04 · /proc/device-tree 对 App 可读

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 读 /proc/device-tree/model |
| 查询入口 / 参考实现 | <code>File("/proc/device-tree/model")&#46;readText()</code> |
| 期望结果（规则参考） | EACCES（untreated&#95;app 无权限） |
| 实测 | <code>ERR&#58;FileNotFoundException&#58;/proc/device-tree/model&#58; open failed&#58; ENOENT (No such file or directory)</code> |
| 处置 | 未命中，本项不触发整改。 |

### K05 · /proc/version 对 App 可读

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 读 /proc/version |
| 查询入口 / 参考实现 | <code>File("/proc/version")&#46;readText()</code> |
| 期望结果（规则参考） | EACCES |
| 实测 | <code>ERR&#58;FileNotFoundException&#58;/proc/version&#58; open failed&#58; EACCES (Permission denied)</code> |
| 处置 | 未命中，本项不触发整改。 |

### K06 · /dev 目录可枚举

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 枚举 /dev |
| 查询入口 / 参考实现 | <code>new File("/dev")&#46;list()</code> |
| 期望结果（规则参考） | EACCES 或返回空 |
| 实测 | <code>count=ERR&#58;null board&#95;nodes=ERR&#58;null</code> |
| 处置 | 未命中，本项不触发整改。 |

### K07 · /proc/bus/input/devices 可读

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 读 /proc/bus/input/devices |
| 查询入口 / 参考实现 | <code>File("/proc/bus/input/devices")&#46;readText()</code> |
| 期望结果（规则参考） | EACCES |
| 实测 | <code>ERR&#58;FileNotFoundException&#58;/proc/bus/input/devices&#58; open failed&#58; EACCES (Permission denied)</code> |
| 处置 | 未命中，本项不触发整改。 |

### K09 · uname() 暴露宿主内核与主机名

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 用 NDK 直接调 uname()，不经过 /proc 与 Java 层 |
| 查询入口 / 参考实现 | <code>syscall(SYS&#95;uname, &amp;u)  // 内联汇编 svc #0</code> |
| 期望结果（规则参考） | 返回的内核版本与主机名与宣称机型一致 |
| 实测 | <code>Linux&#124;localhost&#124;5&#46;10&#46;177-android12-9-27775596-abA5360ZHU7DWK7&#124;aarch64</code> |
| 处置 | 未命中，本项不触发整改。 |

### N02 · 蓝牙名是耳机型号

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | 读 Settings&#46;Secure&#46;bluetooth&#95;name |
| 查询入口 / 参考实现 | <code>Settings&#46;Secure&#46;getString(cr, "bluetooth&#95;name")</code> |
| 期望结果（规则参考） | 等于设备名（如 Redmi K30） |
| 实测 | <code>JBL JBL Free</code> |
| 处置 | 未命中，本项不触发整改。 |

### S02 · su 二进制对 App 可见

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 枚举 su 常见路径 |
| 查询入口 / 参考实现 | <code>File("/system/xbin/su")&#46;exists()</code> |
| 期望结果（规则参考） | 全部不存在 |
| 实测 | <code>xbin=no bin=no</code> |
| 处置 | 未命中，本项不触发整改。 |

### S03 · 云机控制端 App 可见

| 项 | 内容 |
|---|---|
| 判定 | MISS / P2 |
| 检测方法 | getInstalledPackages 里找云机控制端 |
| 查询入口 / 参考实现 | <code>pm&#46;getInstalledPackages(0) 里搜 "cloudphone"</code> |
| 期望结果（规则参考） | 不可见 |
| 实测 | <code>no</code> |
| 处置 | 未命中，本项不触发整改。 |

### SI01 · 构建为 test-keys

| 项 | 内容 |
|---|---|
| 判定 | MISS / P1 |
| 检测方法 | 检查 Build&#46;TAGS |
| 查询入口 / 参考实现 | <code>Build&#46;TAGS</code> |
| 期望结果（规则参考） | release-keys |
| 实测 | <code>tags=release-keys</code> |
| 处置 | 未命中，本项不触发整改。 |

### SI02 · 本机 Frida 端口开放

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 探测本机 Frida 端口 |
| 查询入口 / 参考实现 | <code>连接 127&#46;0&#46;0&#46;1&#58;27042 / 27043</code> |
| 期望结果（规则参考） | 端口关闭 |
| 实测 | <code>27042=closed 27043=closed</code> |
| 处置 | 未命中，本项不触发整改。 |

### SI03 · 可见 hook / 多开相关包

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 枚举 hook / 多开包 |
| 查询入口 / 参考实现 | <code>getInstalledPackages 关键词匹配</code> |
| 期望结果（规则参考） | 不存在 |
| 实测 | <code>none</code> |
| 处置 | 未命中，本项不触发整改。 |

### SI04 · 存在模拟器相关属性

| 项 | 内容 |
|---|---|
| 判定 | MISS / P0 |
| 检测方法 | 检查模拟器属性 |
| 查询入口 / 参考实现 | <code>getprop 中 goldfish/ranchu/qemu</code> |
| 期望结果（规则参考） | 不存在 |
| 实测 | <code>emulator&#95;props=no</code> |
| 处置 | 未命中，本项不触发整改。 |

### ATT02 · 证明链签发者非可信硬件根

| 项 | 内容 |
|---|---|
| 判定 | INFO / P3 |
| 检测方法 | 检查证明链签发者 |
| 查询入口 / 参考实现 | <code>X509Certificate&#46;getIssuerX500Principal()</code> |
| 期望结果（规则参考） | 签发者指向可信硬件根 |
| 实测 | <code>TIMEOUT&#95;OURS</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### B01 · 传感器吞吐/方差不像真实 MEMS

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 注册加速度计 3 秒，统计样本数与方差 |
| 查询入口 / 参考实现 | <code>registerListener(&#46;&#46;&#46;, handlerThread) → 统计 n 与 std</code> |
| 期望结果（规则参考） | 真实 MEMS 在 20Hz 下应有数十样本，std &gt; 0&#46;001 |
| 实测 | <code>regA=true regG=true accel&#95;n=4 accel&#95;std=0&#46;000303,0&#46;000467,0&#46;003645 gyro&#95;n=4 gyro&#95;std=0&#46;000067,0&#46;000067,0&#46;000000</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### H02 · 显示设备名为通用中文串

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 读 Display&#46;getName() |
| 查询入口 / 参考实现 | <code>display&#46;getName()</code> |
| 期望结果（规则参考） | 形如 Built in Screen / 厂商资源串 |
| 实测 | <code>Built-in Screen  720x1280&#64;30&#46;000002</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### I08 · board&#46;platform 与 SOC&#95;MODEL 不属于同一代

| 项 | 内容 |
|---|---|
| 判定 | INFO / P1 |
| 检测方法 | 比对 ro&#46;board&#46;platform 与 Build&#46;SOC&#95;MODEL |
| 查询入口 / 参考实现 | <code>getprop ro&#46;board&#46;platform vs Build&#46;SOC&#95;MODEL</code> |
| 期望结果（规则参考） | 两者属于同一 SoC（如 sm7150 / SM7150） |
| 实测 | <code>board=universal8825 SOC&#95;MODEL=unknown</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### I09 · first&#95;api&#95;level 被改成 34

| 项 | 内容 |
|---|---|
| 判定 | INFO / P1 |
| 检测方法 | 读 ro&#46;product&#46;first&#95;api&#95;level |
| 查询入口 / 参考实现 | <code>Runtime&#46;exec("getprop ro&#46;product&#46;first&#95;api&#95;level")</code> |
| 期望结果（规则参考） | 等于目标机型首发 Android 版本对应 API |
| 实测 | <code>first&#95;api&#95;level=34 SDK=34</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### K03 · 累计深度睡眠时长（仅记录）

| 项 | 内容 |
|---|---|
| 判定 | INFO / P1 |
| 检测方法 | 比较两个时钟：elapsedRealtime 与 uptimeMillis |
| 查询入口 / 参考实现 | <code>SystemClock&#46;elapsedRealtime() - SystemClock&#46;uptimeMillis()</code> |
| 期望结果（规则参考） | 差值应等于真实深睡时间（通常 &lt; 数天） |
| 实测 | <code>elapsed=97&#46;2d uptime=27&#46;6d delta=69&#46;6d</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### K08 · /sys/class/thermal 可读

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 读 /sys/class/thermal/thermal&#95;zone0/type |
| 查询入口 / 参考实现 | <code>File("/sys/class/thermal/thermal&#95;zone0/type")&#46;readText()</code> |
| 期望结果（规则参考） | EACCES |
| 实测 | <code>ERR&#58;FileNotFoundException&#58;/sys/class/thermal/thermal&#95;zone0/type&#58; open failed&#58; EACCES (Permission denied)</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### N01 · wlan0 使用容器私网地址

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 读当前网络的 LinkProperties 地址 |
| 查询入口 / 参考实现 | <code>connectivityManager&#46;getLinkProperties(net)&#46;getLinkAddresses()</code> |
| 期望结果（规则参考） | 运营商/Wi-Fi 公网段，不会出现 172&#46;16/12 私网 |
| 实测 | <code>fe80&#58;&#58;5d1e&#58;9bda&#58;f203&#58;4c67/64 192&#46;168&#46;2&#46;29/24 fdd7&#58;141e&#58;47b0&#58;b16b&#58;19af&#58;118d&#58;505b&#58;9cfe/64 37e8&#58;d6f1&#58;a8e9&#58;8f52&#58;f88b&#58;233c&#58;8584&#58;f867/64 iface=wlan0</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### R01 · Widevine 声称支持但实为不可用

| 项 | 内容 |
|---|---|
| 判定 | INFO / P3 |
| 检测方法 | 比对 isCryptoSchemeSupported 与真正 new MediaDrm() |
| 查询入口 / 参考实现 | <code>MediaDrm&#46;isCryptoSchemeSupported(WV) vs new MediaDrm(WV)&#46;openSession()</code> |
| 期望结果（规则参考） | 声称支持就必须能建会话并给出 securityLevel |
| 实测 | <code>isCryptoSchemeSupported=true / new MediaDrm=ERR&#58;IllegalStateException&#58;MediaDrm obj is null</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### RG02 · 语言区域与系统时区不符

| 项 | 内容 |
|---|---|
| 判定 | INFO / P1 |
| 检测方法 | 比对语言区域与系统时区 |
| 查询入口 / 参考实现 | <code>Locale&#46;getCountry() vs TimeZone&#46;getDefault()</code> |
| 期望结果（规则参考） | 两者应落在同一区域 |
| 实测 | <code>locale=US/en&#95;US tz=Asia/Shanghai</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

### S04 · 系统包数量远低于目标机型

| 项 | 内容 |
|---|---|
| 判定 | INFO / P2 |
| 检测方法 | 统计已安装包数量 |
| 查询入口 / 参考实现 | <code>pm&#46;getInstalledPackages(0)&#46;size()</code> |
| 期望结果（规则参考） | 接近目标机型（小米固件 300+） |
| 实测 | <code>packages=120 features=98</code> |
| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |

## 设备指纹

| 项 | 值 |
|---|---|
| AUDIO | <code>3&#58;1,2,18,</code> |
| BATTERY | <code>tech=Li-ion volt=4333 temp=369 health=2</code> |
| CODECS | <code>78&#58;ce969950</code> |
| FRAMEWORK | <code>57&#58;b4da753d</code> |
| GPU | <code>15303f5feefb&#58;652800&#58;7cc5b6ac36dd&#58;9eda150f</code> |
| OAID | <code>&#91;persist&#46;oaid&#93;&#58; &#91;5a6b&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;&#42;5</code> |
| PKGS | <code>3470&#58;c9788c18</code> |
| SENSOR&#95;HASH | <code>36&#58;e99b64242f64</code> |
| SYSLIB | <code>700&#58;6fdc8b05</code> |
| UA | <code>Mozilla/5&#46;0 (Linux; Android 14; SM-A5360 Build/UP1A&#46;231005&#46;007; wv) AppleWebKit/</code> |
| WEBVIEW | <code>com&#46;google&#46;android&#46;webview&#64;157&#46;0&#46;8103&#46;50</code> |

## 说明

本报告仅覆盖设备侧、应用可读取的信号；不包含账号、网络信誉与用户行为维度，
不构成对任何第三方平台风控结果的保证。
