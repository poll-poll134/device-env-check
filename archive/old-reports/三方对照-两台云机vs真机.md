# 三方对照：两台云机 vs 一台真机

- 云机 A：`Redmi Redmi K30`（Android 14）→ 23.3
- 云机 B：`samsung SM-A5360`（Android 14）→ 53.3
- 真机：`OnePlus PJA110`（Android 16）→ 100.0

## 逐项

| ID | 检测点 | Redmi K30 | Galaxy A53 | OnePlus（真机） | 说明 |
|---|---|---|---|---|---|
| `K01` | lxcfs 挂载对 App 可见 | HIT | — | — | **B 已修复** |
| `K02` | cgroup 暴露 systemd 宿主机 | HIT | — | — | **B 已修复** |
| `K03` | 时钟偏差（elapsedRealtime vs uptimeMillis） | HIT | HIT | — | 两台都中 |
| `K04` | /proc/device-tree 对 App 可读 | — | — | — |  |
| `K05` | /proc/version 对 App 可读 | — | — | — |  |
| `K06` | /dev 目录可枚举 | — | — | — |  |
| `K07` | /proc/bus/input/devices 可读 | — | — | — |  |
| `K08` | /sys/class/thermal 可读 | — | — | — |  |
| `K09` | uname() 系统调用暴露宿主内核与主机名 | HIT | — | — | **B 已修复** |
| `I01` | fingerprint 版本与 RELEASE 不符 | HIT | — | — | **B 已修复** |
| `I02` | Build.DISPLAY 带 test-keys 但 TAGS=release-keys | HIT | — | — | **B 已修复** |
| `I03` | 安全补丁晚于构建日期 | HIT | HIT | — | 两台都中 |
| `I04` | OTA 指向内网地址 | HIT | HIT | — | 两台都中 |
| `I05` | 虚拟 SIM 属性泄漏（vsim） | HIT | HIT | — | 两台都中 |
| `I06` | RIL 实现名自带 vsim | HIT | HIT | — | 两台都中 |
| `I07` | App 可直接读到 vsim IMEI | HIT | HIT | — | 两台都中 |
| `I08` | board.platform 与 SOC_MODEL 不属于同一代 | — | — | — |  |
| `I09` | first_api_level 被改成 34 | — | — | — |  |
| `I10` | 存在名为 fake_sensor 的属性 | HIT | HIT | — | 两台都中 |
| `I11` | display 属性与 framebuffer 分辨率矛盾 | HIT | — | — | **B 已修复** |
| `H01` | CPU 拓扑与宣称 SoC 不符（4 大核 A76 + 4 小核 A55） | HIT | HIT | — | 两台都中 |
| `H02` | 显示设备名为通用中文串 | — | — | — |  |
| `H03` | 所有相机分辨率都低于 2MP | HIT | HIT | — | 两台都中 |
| `H04` | 传感器列表存在重复项 | HIT | — | — | **B 已修复** |
| `H05` | 无马达但宣称有指纹/NFC | HIT | HIT | — | 两台都中 |
| `H06` | 厂商私有 feature 泄漏（rockchip=true） | HIT | HIT | — | 两台都中 |
| `H07` | GL 渲染器厂商与 SoC 厂商不一致 | — | — | — |  |
| `R01` | Widevine 声称支持但实为不可用 | — | — | — |  |
| `B01` | 传感器吞吐/方差不像真实 MEMS | HIT | HIT | — | 两台都中 |
| `H09` | 传感器 vendor 全部相同（非真实器件型号） | HIT | — | — | **B 已修复** |
| `N01` | wlan0 使用容器私网地址 | — | — | — |  |
| `N02` | 蓝牙名是耳机型号 | HIT | — | — | **B 已修复** |
| `N03` | 系统包可见 Launcher3（非厂商桌面） | HIT | HIT | — | 两台都中 |
| `S01` | NikGapps 刷机痕迹 | HIT | HIT | — | 两台都中 |
| `S02` | su 二进制对 App 可见 | — | — | — |  |
| `S03` | 云机控制端 App 可见 | — | — | — |  |
| `S04` | 系统包数量远低于目标机型 | — | — | — |  |

## 解读

- **A→B 修复掉的**（9 项）：`K01`、`K02`、`K09`、`I01`、`I02`、`I11`、`H04`、`H09`、`N02`
- **两台云机都还在漏的**（14 项）：`K03`、`I03`、`I04`、`I05`、`I06`、`I07`、`I10`、`H01`、`H03`、`H05`、`H06`、`B01`、`N03`、`S01`
- **真机误报**：0 项 （无）

## 关键值

| 指标 | Redmi K30 | Galaxy A53 | OnePlus 真机 |
|---|---|---|---|
| lxcfs 挂载数 | `4` | `0` | `0` |
| cgroup systemd | `YES` | `no` | `no` |
| 原生 uname() | `Linux|RK8S43P1302301421_3575ac60-af7a-4e` | `Linux|localhost|5.10.177-android12-9-277` | `Linux|localhost|5.15.180-android13-8-o-0` |
| CPU 拓扑 | `d0b=4 d05=4` | `d0b=4 d05=4` | `d0b=0 d05=0` |
| 指纹自洽 | `MISMATCH` | `OK` | `OK` |
| vsim 属性数 | `75` | `75` | `0` |
| RIL 实现名 | `vsim-ril 1.0` | `vsim-ril 1.0` | `ABSENT` |
| 传感器 3 秒采样 | `regA=true regG=true accel_n=6 accel_std=` | `regA=true regG=true accel_n=6 accel_std=` | `regA=true regG=true accel_n=0 accel_std=` |
| board.platform | `sm6150` | `universal8825` | `kalama` |
| SOC_MODEL | `SM7150` | `unknown` | `SM8550` |
