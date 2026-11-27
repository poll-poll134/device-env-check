# 判别力对照：云机 vs 真机

- 云机：`Redmi Redmi K30`（Android 14）
- 真机：`OnePlus PJA110`（Android 16）

## 结论

- **真判据（云机中 / 真机不中）：23 项**
- **误报（真机也中）：0 项**
- **两边都不中：14 项**（对该样本无效，不代表永远无效）

云机相对指数 **23.3**，真机 **100.0**。

## 逐项对照

| ID | 检测点 | 云机 | 真机 | 判别力 | 云机实测 |
|---|---|---|---|---|---|
| `K01` | lxcfs 挂载对 App 可见 | HIT | — | **真判据** | `lxcfs /proc/cpuinfo fuse.lxcfs rw,nosuid,nodev,relatime,user` |
| `K02` | cgroup 暴露 systemd 宿主机 | HIT | — | **真判据** | `10:pids:/` |
| `K03` | 时钟偏差（elapsedRealtime vs uptimeMillis） | HIT | — | **真判据** | `elapsed=165.0d uptime=56.3d delta=108.6d` |
| `K04` | /proc/device-tree 对 App 可读 | — | — | 无效 | `ERR:FileNotFoundException:/proc/device-tree/model: open fail` |
| `K05` | /proc/version 对 App 可读 | — | — | 无效 | `ERR:FileNotFoundException:/proc/version: open failed: EACCES` |
| `K06` | /dev 目录可枚举 | — | — | 无效 | `count=ERR:null board_nodes=ERR:null` |
| `K07` | /proc/bus/input/devices 可读 | — | — | 无效 | `ERR:FileNotFoundException:/proc/bus/input/devices: open fail` |
| `K08` | /sys/class/thermal 可读 | — | — | 无效 | `ERR:FileNotFoundException:/sys/class/thermal/thermal_zone0/t` |
| `K09` | uname() 系统调用暴露宿主内核与主机名 | HIT | — | **真判据** | `Linux\|RK8S43P1302301421_3575ac60-af7a-4eff-bfdd-55d0cc9d60a` |
| `I01` | fingerprint 版本与 RELEASE 不符 | HIT | — | **真判据** | `Redmi/phoenix/phoenix:12/SKQ1.210908.001/V13.0.6.0.SGHCNXM:u` |
| `I02` | Build.DISPLAY 带 test-keys 但 TAGS=release-keys | HIT | — | **真判据** | `DISPLAY=SKQ1.210908.001 test-keys TAGS=release-keys` |
| `I03` | 安全补丁晚于构建日期 | HIT | — | **真判据** | `patch=2026-10-05 build=Wed Sep 28 09:57:02 CST 2022` |
| `I04` | OTA 指向内网地址 | HIT | — | **真判据** | `192.168.1.1:8888` |
| `I05` | 虚拟 SIM 属性泄漏（vsim） | HIT | — | **真判据** | `count=75` |
| `I06` | RIL 实现名自带 vsim | HIT | — | **真判据** | `vsim-ril 1.0` |
| `I07` | App 可直接读到 vsim IMEI | HIT | — | **真判据** | `869843217277238` |
| `I08` | board.platform 与 SOC_MODEL 不属于同一代 | — | — | 无效 | `board=sm6150 SOC_MODEL=SM7150` |
| `I09` | first_api_level 被改成 34 | — | — | 无效 | `first_api_level=34 SDK=34` |
| `I10` | 存在名为 fake_sensor 的属性 | HIT | — | **真判据** | `persist.sys.fake_sensor=0` |
| `I11` | display 属性与 framebuffer 分辨率矛盾 | HIT | — | **真判据** | `1080x1920 vs 720x1280@60` |
| `H01` | CPU 拓扑与宣称 SoC 不符（4 大核 A76 + 4 小核 A55） | HIT | — | **真判据** | `0xd0b,0xd05,0xd05,0xd05,0xd05,0xd0b,0xd0b,0xd0b, cores=8` |
| `H02` | 显示设备名为通用中文串 | — | — | 无效 | `内置屏幕  1080x1920@60.000004` |
| `H03` | 所有相机分辨率都低于 2MP | HIT | — | **真判据** | `count=2 0:face=1,flash=true,px=1280x720,fl=5.0 1:face=0,flas` |
| `H04` | 传感器列表存在重复项 | HIT | — | **真判据** | `count=39 22/sns_tilt  Wakeup@qualcomm \| 18/pedometer  Non-w` |
| `H05` | 无马达但宣称有指纹/NFC | HIT | — | **真判据** | `hasVibrator=false fingerprint=True` |
| `H06` | 厂商私有 feature 泄漏（rockchip=true） | HIT | — | **真判据** | `rockchip.software.display=true` |
| `H07` | GL 渲染器厂商与 SoC 厂商不一致 | — | — | 无效 | `Adreno (TM) 618 \| vendor=Qualcomm \| ver= \| SOC=SM7150` |
| `R01` | Widevine 声称支持但实为不可用 | — | — | 无效 | `isCryptoSchemeSupported=true / new MediaDrm=ERR:IllegalState` |
| `B01` | 传感器吞吐/方差不像真实 MEMS | HIT | — | **真判据** | `regA=true regG=true accel_n=6 accel_std=0.000172,0.001039,0.` |
| `H09` | 传感器 vendor 全部相同（非真实器件型号） | HIT | — | **真判据** | `vendors=qualcomm` |
| `N01` | wlan0 使用容器私网地址 | — | — | 无效 | `172.27.13.28/16 fe80::f4c4:690f:231a:627f/64 iface=wlan0` |
| `N02` | 蓝牙名是耳机型号 | HIT | — | **真判据** | `Sony WF-SP800N` |
| `N03` | 系统包可见 Launcher3（非厂商桌面） | HIT | — | **真判据** | `Launcher3QuickStep_mp` |
| `S01` | NikGapps 刷机痕迹 | HIT | — | **真判据** | `files=2` |
| `S02` | su 二进制对 App 可见 | — | — | 无效 | `xbin=no bin=no` |
| `S03` | 云机控制端 App 可见 | — | — | 无效 | `no` |
| `S04` | 系统包数量远低于目标机型 | — | — | 无效 | `packages=125 features=98` |

## 关键数值对比

| 指标 | 云机 | 真机 |
|---|---|---|
| lxcfs 挂载数 | `4` | `0` |
| 原生 uname() | `Linux|RK8S43P1302301421_3575ac60-af7a-4eff-bfdd-55d0` | `Linux|localhost|5.15.180-android13-8-o-01178-g721d9d` |
| vsim 属性数 | `75` | `0` |
| cgroup systemd | `YES` | `no` |
| CPU 拓扑 | `d0b=4 d05=4` | `d0b=0 d05=0` |
| 传感器 3 秒采样 | `regA=true regG=true accel_n=6 accel_std=0.000172,0.0` | `regA=true regG=true accel_n=0 accel_std=n/a gyro_n=0` |
| /proc/version | `ERR:FileNotFoundException:/proc/version: open failed` | `ERR:FileNotFoundException:/proc/version: open failed` |
| 显示设备名 | `内置屏幕` | `内置屏幕` |
| 传感器数量 | `39` | `39` |
| 可见包数 | `125` | `1` |

