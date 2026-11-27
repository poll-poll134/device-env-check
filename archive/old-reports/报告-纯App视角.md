# 纯 App 视角检测报告

> 本报告只使用 **非 root 应用进程** 内读到的数据。
> 所有 root / adb shell 观察（设备树、/dev、板级节点、su、Widevine 库、包列表）**全部剔除**。

生成时间：2026-11-27 15:38

---

## 0. 边界与方法

**测量进程**（两台云机各一次）：

```
设备 A：uid=10055  u:r:untrusted_app:s0:c55,c256,c512,c768
设备 B：uid=10098  u:r:untrusted_app:s0:c98,c256,c512,c768
```

**手段**（全部为非 root 应用可用）：

- Java API：`PackageManager` / `SensorManager` / `CameraManager` / `DisplayManager` / `MediaDrm`
- `Runtime.exec` 调用系统二进制：`getprop`、`cat`
- **原生 `svc #0` 系统调用**（JNI，绕过 libc 与 Java 层）
- 反射：`ServiceManager.listServices()`

**未授予任何运行时权限**（定位、电话状态、蓝牙均为 `granted=false`）。

**对照组**：一台真机（下表 C）跑同一 APK，用于剔除「Android 本来如此」的项。

---

## 1. 三台设备

| | A 云机 | B 云机 | C 真机（对照） |
|---|---|---|---|
| 宣称机型 | `Redmi K30` | `samsung SM-A5360` | `OnePlus PJA110` |
| Android | 14 (SDK 34) | 14 (SDK 34) | 16 (SDK 36) |
| 相对指数 | 23.3 | 53.3 | 100.0 |
| App 可判定命中 | 22 | 13 | 0 |

---

## 2. 结论

在**只用普通 App 能拿到的数据**的前提下，两台云机共有 **13 项**可检出特征，并且这些项在真机上**全部不触发**。

| 分级 | 项数 | 含义 |
|---|---|---|
| 两台云机都能检出 | **13** | 底包级问题，换机型也修不掉 |
| 待确认（测量不可靠） | 1 | 需要亮屏复测才能定 |
| 仅 A 能检出 | 9 | B 已修复 |
| 仅 B 能检出 | 0 | B 新引入 |

**结论：即使完全不使用 root，这台设备仍可被普通 App 判定为云机/改机。**

---

## 3. 两台云机都能检出的项（底包级）

| ID | 检测点 | A 实测 | B 实测 | 真机 |
|---|---|---|---|---|
| `K03` | 时钟偏差（elapsedRealtime vs uptimeMillis） | `elapsed=165.0d uptime=56.3d delta=108.6d` | `elapsed=107.6d uptime=47.8d delta=59.8d` | 不中 |
| `I03` | 安全补丁晚于构建日期 | `patch=2026-10-05 build=Wed Sep 28 09:57:02 CST 2022` | `patch=2026-10-05 build=Mon Nov 27 12:03:55 KST 2023` | 不中 |
| `I04` | OTA 指向内网地址 | `192.168.1.1:8888` | `192.168.1.1:8888` | 不中 |
| `I05` | 虚拟 SIM 属性泄漏（vsim） | `count=75` | `count=75` | 不中 |
| `I06` | RIL 实现名自带 vsim | `vsim-ril 1.0` | `vsim-ril 1.0` | 不中 |
| `I07` | App 可直接读到 vsim IMEI | `869843217277238` | `352233722868585` | 不中 |
| `I10` | 存在名为 fake_sensor 的属性 | `persist.sys.fake_sensor=0` | `persist.sys.fake_sensor=0` | 不中 |
| `H01` | CPU 拓扑与宣称 SoC 不符（4 大核 A76 + 4 小核 A55） | `0xd0b,0xd05,0xd05,0xd05,0xd05,0xd0b,0xd0b,0xd0b, cores=8` | `0xd05,0xd05,0xd05,0xd05,0xd0b,0xd0b,0xd0b,0xd0b, cores=8` | 不中 |
| `H03` | 所有相机分辨率都低于 2MP | `count=2 0:face=1,flash=true,px=1280x720,fl=5.0 1:face=0,` | `count=2 0:face=1,flash=true,px=1280x720,fl=5.0 1:face=0,` | 不中 |
| `H05` | 无马达但宣称有指纹/NFC | `hasVibrator=false fingerprint=True` | `hasVibrator=false fingerprint=True` | 不中 |
| `H06` | 厂商私有 feature 泄漏（rockchip=true） | `rockchip.software.display=true` | `rockchip.software.display=true` | 不中 |
| `N03` | 系统包可见 Launcher3（非厂商桌面） | `Launcher3QuickStep_mp` | `Launcher3QuickStep_se` | 不中 |
| `S01` | NikGapps 刷机痕迹 | `files=2` | `files=2` | 不中 |

---

## 3b. 待确认项（测量条件不满足，**不作结论**）

| ID | 检测点 | A 实测 | B 实测 | 为什么不定 |
|---|---|---|---|---|
| `B01` | 传感器吞吐/方差不像真实 MEMS | `regA=true regG=true accel_n=6 accel_std=0.00` | `regA=true regG=true accel_n=6 accel_std=0.00` | 对照组当时息屏，采样数为 0，「不触发」是假象 |

---

## 4. 仅 A 命中（B 已修复）

| ID | 检测点 | A 实测 |
|---|---|---|
| `K01` | lxcfs 挂载对 App 可见 | `lxcfs /proc/cpuinfo fuse.lxcfs rw,nosuid,nodev,relatime,user_id=0,grou` |
| `K02` | cgroup 暴露 systemd 宿主机 | `10:pids:/` |
| `K09` | uname() 系统调用暴露宿主内核与主机名 | `Linux\|RK8S43P1302301421_3575ac60-af7a-4eff-bfdd-55d0cc9d60a5\|6.1.115` |
| `I01` | fingerprint 版本与 RELEASE 不符 | `Redmi/phoenix/phoenix:12/SKQ1.210908.001/V13.0.6.0.SGHCNXM:user/releas` |
| `I02` | Build.DISPLAY 带 test-keys 但 TAGS=release-keys | `DISPLAY=SKQ1.210908.001 test-keys TAGS=release-keys` |
| `I11` | display 属性与 framebuffer 分辨率矛盾 | `1080x1920 vs 720x1280@60` |
| `H04` | 传感器列表存在重复项 | `count=39 22/sns_tilt  Wakeup@qualcomm \| 18/pedometer  Non-wakeup@qual` |
| `H09` | 传感器 vendor 全部相同（非真实器件型号） | `vendors=qualcomm` |
| `N02` | 蓝牙名是耳机型号 | `Sony WF-SP800N` |

---

## 5. App 视角**无法判断**的部分（诚实清单）

以下路径在 `untrusted_app` 下返回 `EACCES`，**真机同样如此**。所以「读不到」既不能证明存在，也不能证明不存在：

| 路径 | App 结果 | 真机结果 | 结论 |
|---|---|---|---|
| `/proc/device-tree` | EACCES / null | EACCES / null | **无法判断** |
| `/proc/version` | EACCES / null | EACCES / null | **无法判断** |
| `/dev 枚举` | EACCES / null | EACCES / null | **无法判断** |
| `/proc/bus/input/devices` | EACCES / null | EACCES / null | **无法判断** |
| `/sys/class/thermal` | EACCES / null | EACCES / null | **无法判断** |

还有这些能力对 App 不可见：

- `Build.getSerial()` / `getImei()` —— `SecurityException`
- 其他应用的安装列表（Android 11+ 包可见性）
- 系统库与厂商分区内容（`/vendor`、`/system` 部分路径）

**因此本报告不对以下事项下结论**：真实 SoC 型号、板级硬件、是否 root、Widevine 是否存在、云机控制端是否存在。
这些只能靠 root/ADB 观察，属于另一种视角。

---

## 6. 复现

```bash
./run.sh --serial <设备>        # 安装并运行探针，自动出文档
./run.sh --serial <真机> --set-baseline   # 刷新真机基线
```

原始数据：`out/<时间戳>/probe-zero.txt`（App 进程内的全部读数）。
