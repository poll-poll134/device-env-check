# 能力盘点（自动生成，#162 Phase 2）

> 由 `scripts/gen_capability_inventory.py` 从当前源码/规则定义生成；`--check` 保证最新。字段数 ≠ 独立检测能力数。

- 规则集：1.3.3 / `2a2c859d4d7e0336`
- 判据：46（计分 29 / 固定 INFO 13 / 采集可用性 4）
- 采集键：230（诊断 142；未登记 4；重复采集 6）

## 计分规则

| ID | 类别 | 名称 | 输入键 |
|---|---|---|---|
| `K01` | K | lxcfs 挂载对 App 可见 | `F_MOUNTS_LXC_COUNT`、`F_MOUNTS_LXC_SAMPLE` |
| `K02` | K | cgroup 暴露 systemd 宿主机 | `F_CGROUP_HEAD`、`F_CGROUP_SYSTEMD` |
| `K09` | K | uname() 系统调用暴露宿主内核与主机名 | `N_UNAME` |
| `I01` | I | fingerprint 版本与 RELEASE 不符 | `B_FINGERPRINT`、`B_FP_SELF_CONSISTENT`、`B_RELEASE` |
| `I03` | I | 安全补丁晚于构建日期 | `G_ro_build_date`、`G_ro_build_version_security_patch` |
| `I04` | I | OTA 指向内网地址 | `G_ro_product_ota_host` |
| `I05` | I | 虚拟 SIM 属性泄漏（vsim） | `G_VSIM_PROP_COUNT`、`G_persist_radio_vsim_dbg_iccid`、`G_persist_radio_vsim_dbg_imei`、`G_persist_radio_vsim_dbg_imsi`、`G_persist_radio_vsim_msisdn` |
| `I06` | I | RIL 实现名自带 vsim | `G_gsm_version_ril-impl` |
| `I07` | I | App 可直接读到 vsim IMEI | `G_persist_radio_vsim_dbg_imei` |
| `I10` | I | 存在名为 fake_sensor 的属性 | `G_persist_sys_fake_sensor` |
| `H01` | H | CPU 拓扑与宣称 SoC 不符 | `B_BOARD`、`B_SOC_MODEL`、`F_CPU_CORES`、`F_CPU_PARTS`、`G_ro_board_platform` |
| `H03` | H | 所有相机分辨率都低于 2MP | `CAM_COUNT`、`CAM_IDS` |
| `H04` | H | 传感器列表存在重复项 | `SEN_COUNT`、`SEN_LIST` |
| `H05` | H | 无马达但宣称有指纹/NFC | `P_FEATURES`、`V_HAS_VIBRATOR` |
| `H06` | H | 厂商私有 feature 泄漏（rockchip=true） | `P_FEATURES` |
| `H07` | H | GL 渲染器厂商与 SoC 厂商不一致 | `B_SOC_MODEL`、`G_RENDERER` |
| `H09` | H | 传感器 vendor 全部相同（非真实器件型号） | `SEN_LIST` |
| `CAM01` | B | 相机两帧字节相同 / 画面纯色（假相机） | `CAM_FRAMES` |
| `RG01` | R | SIM 国家与系统时区不符 | `RG_LOCALE`、`RG_SIM_COUNTRY`、`RG_TZ` |
| `ATT01` | A | KeyStore 证明缺失或非硬件级 | `ATT_RESULT` |
| `SI01` | S | 构建为 test-keys | `SI_TAGS` |
| `SI02` | S | 本机 Frida 端口开放 | `SI_FRIDA_27042`、`SI_FRIDA_27043` |
| `SI03` | S | 可见 hook / 多开相关包 | `SI_HOOK_PKGS` |
| `SI04` | S | 存在模拟器相关属性 | `SI_EMU_PROPS` |
| `N02` | N | 蓝牙名是耳机型号 | `B_BRAND`、`B_DEVICE`、`B_MANUFACTURER`、`B_MODEL`、`B_PRODUCT`、`S_BT_NAME` |
| `N03` | N | 系统包可见 Launcher3（非厂商桌面） | `F_PRIVAPP_LAUNCHER` |
| `S01` | S | NikGapps 刷机痕迹 | `F_PERMS_NIKGAPPS` |
| `S02` | S | su 二进制对 App 可见 | `F_SU_SBIN`、`F_SU_SUPERUSER`、`F_SU_SYSTEM_BIN`、`F_SU_SYSTEM_XBIN` |
| `S03` | S | 云机控制端 App 可见 | `P_HAS_CLOUDPHONE` |

## 不计分判据

| ID | 状态 | 输入键 |
|---|---|---|
| `K03` | fixed_info | `T_ELAPSED_MS`、`T_UPTIME_MS` |
| `K04` | availability | `F_DT_MODEL` |
| `K05` | availability | `F_PROC_VERSION` |
| `K06` | availability | `F_DEV_BOARD_NODES`、`F_DEV_COUNT` |
| `K07` | availability | `F_INPUT_READ` |
| `K08` | fixed_info | `F_THERMAL_TYPE` |
| `I02` | fixed_info | `B_DISPLAY`、`B_TAGS` |
| `I08` | fixed_info | `B_SOC_MODEL`、`G_ro_board_platform` |
| `I09` | fixed_info | `B_SDK`、`G_ro_product_first_api_level` |
| `I11` | fixed_info | `G_persist_sys_display_height`、`G_persist_sys_display_width`、`G_persist_vendor_resolution_main` |
| `H02` | fixed_info | `D_MODE`、`D_NAME` |
| `R01` | fixed_info | `R_WIDEVINE`、`R_WV_LEVEL` |
| `B01` | fixed_info | `M_SENSOR_NOISE` |
| `RG02` | fixed_info | `RG_LOCALE`、`RG_LOCALE_COUNTRY`、`RG_TZ` |
| `ATT02` | fixed_info | `ATT_RESULT` |
| `N01` | fixed_info | `N_LINK_ADDR` |
| `S04` | fixed_info | `P_FEATURE_COUNT`、`P_PKG_COUNT` |

## 诊断字段（opt-in，不计分）

| 键 | 开关 |
|---|---|
| `AI_APK_FILES` | opt-in |
| `AI_APK_TOTAL_BYTES` | opt-in |
| `AI_BASE_SHA256` | opt-in |
| `AI_ERROR` | opt-in |
| `AI_INSTALLER` | opt-in |
| `AI_LIMIT_EXCEEDED` | opt-in |
| `AI_PKG` | opt-in |
| `AI_RUNTIME_CODE` | opt-in |
| `AI_SIGNER_SHA256` | opt-in |
| `AI_SPLITS_SHA256` | opt-in |
| `AI_STATUS` | opt-in |
| `AI_VERSION` | opt-in |
| `AUDIO_OUT_CAPS` | opt-in |
| `AUDIO_PLAY` | opt-in |
| `BT_ADDRESS_API` | default |
| `BT_NAME_API` | default |
| `B_ABIS` | default |
| `B_CODENAME` | default |
| `B_HARDWARE` | default |
| `B_HOST` | default |
| `B_ID` | default |
| `B_INCREMENTAL` | default |
| `B_SECPATCH` | default |
| `B_SERIAL` | default |
| `B_SOC_MANUFACTURER` | default |
| `B_TYPE` | default |
| `B_USER` | default |
| `CAM_BURST` | opt-in |
| `CODEC_AV1_DEC` | opt-in |
| `CODEC_AVC_DEC` | opt-in |
| `CODEC_AVC_ENC` | opt-in |
| `CODEC_HEVC_DEC` | opt-in |
| `CODEC_HEVC_ENC` | opt-in |
| `D_HDR` | default |
| `D_IDENTIFICATION` | default |
| `D_MODES` | default |
| `D_SIZE` | default |
| `EC_BOOT_CHANGED` | opt-in |
| `EC_CHANGED_KEYS` | opt-in |
| `EC_CLOCK_DRIFT_MS` | opt-in |
| `EC_CLOCK_STATUS` | opt-in |
| `EC_ELAPSED_RESET` | opt-in |
| `EC_IDENTITY` | opt-in |
| `EC_LAST_AGE_MS` | opt-in |
| `EC_RUN_COUNT` | opt-in |
| `EC_STATUS` | opt-in |
| `F_BTIME` | default |
| `F_CMDLINE` | default |
| `F_DEV_LOOP_COUNT` | default |
| `F_DEV_MMCBLK_COUNT` | default |
| `F_DT_COMPAT` | default |
| `F_HOSTNAME` | default |
| `F_INPUT_NAMES` | default |
| `F_INPUT_RK805` | default |
| `F_MEMTOTAL_KB` | default |
| `F_MOUNTS_TOTAL` | default |
| `F_OSRELEASE` | default |
| `F_PRIVAPP_COUNT` | default |
| `F_PROC_UPTIME` | default |
| `F_THERMAL_TEMP` | default |
| `GPU_EGL` | opt-in |
| `G_dalvik_vm_isa_arm_variant` | default |
| `G_persist_gpu_renderer` | default |
| `G_persist_sys_display_dpi` | default |
| `G_ro_hardware` | default |
| `G_ro_odm_build_id` | default |
| `G_ro_product_brand` | default |
| `G_ro_product_device` | default |
| `G_ro_product_model` | default |
| `G_ro_product_name` | default |
| `G_ro_soc_manufacturer` | default |
| `G_ro_soc_model` | default |
| `L_GPS_LAST` | default |
| `L_NET_LAST` | default |
| `L_PROVIDERS` | default |
| `M_BAT_CAPACITY` | default |
| `M_BAT_CYCLE` | default |
| `M_BAT_HEALTH` | default |
| `M_MAPS_LINES` | default |
| `M_MAPS_SUSPECT` | default |
| `M_SELF_CMDLINE` | default |
| `M_STATUS_SECCOMP` | default |
| `M_SVC_ALL` | default |
| `M_SVC_COUNT` | default |
| `M_SVC_SUSPECT` | default |
| `M_VENDOR_PROP` | default |
| `M_WLAN_MAC_SYSFS` | default |
| `N_AVAILABLE` | default |
| `N_CGROUP_SYSTEMD` | default |
| `N_CONN_TRANSPORTS` | default |
| `N_CPU_PARTS` | default |
| `N_DEV_LIST` | default |
| `N_DT_COMPAT` | default |
| `N_DT_MODEL` | default |
| `N_IFACES` | default |
| `N_INPUT_RK805` | default |
| `N_MOUNTS_LXC` | default |
| `N_PROC_VERSION` | default |
| `N_STAT_SU` | default |
| `N_STAT_SYSTEM` | default |
| `N_THERMAL` | default |
| `N_WIFI_ENABLED` | default |
| `PH_IMEI` | default |
| `PH_LINE_NUMBER` | default |
| `PH_NETWORK_TYPE` | default |
| `PH_OPERATOR` | default |
| `PH_PHONE_TYPE` | default |
| `PH_SIM_STATE` | default |
| `PH_SUBSCRIBER_ID` | default |
| `PROBE_AI_OPT_IN` | opt-in |
| `PROBE_EC_OPT_IN` | opt-in |
| `PROBE_PID` | default |
| `PROBE_RI_OPT_IN` | opt-in |
| `PROBE_SELINUX` | default |
| `PROBE_UID` | default |
| `PROBE_VERSION` | default |
| `P_HAS_VENDING` | default |
| `RG_NET_COUNTRY` | default |
| `RG_TZ_OFFSET_H` | default |
| `RI_MAPS` | opt-in |
| `RI_MOUNTINFO` | opt-in |
| `RI_STATUS` | opt-in |
| `R_CLEARKEY` | default |
| `SEN_AOSP_STUB` | default |
| `SI_DEBUGGABLE` | default |
| `SYS_OS_VERSION` | default |
| `S_ANDROID_ID` | default |
| `S_BOOT_COUNT` | default |
| `S_BT_ADDRESS` | default |
| `S_DEVICE_NAME` | default |
| `S_TIMEZONE` | default |
| `S_WIFI_ON` | default |
| `T_UPTIME_VS_PROC` | default |
| `T_WALL_MS` | default |
| `V_AMPLITUDE` | default |
| `X_EXEC_GETPROP` | default |
| `X_EXEC_SU` | default |
| `X_EXEC_WHICH_SU` | default |
| `X_GETPROP_OK` | default |
| `X_TRI_MOUNTS` | default |
| `X_TRI_VERSION` | default |
| `_PHASE` | default |

## 能力检查字段（capabilities()）

`AUDIO_OUT_CAPS`、`AUDIO_PLAY`、`CAM_BURST`、`CAM_COUNT`、`CAM_FRAMES`、`CAM_IDS`、`CODEC_AV1_DEC`、`CODEC_AVC_DEC`、`CODEC_AVC_ENC`、`CODEC_HEVC_DEC`、`CODEC_HEVC_ENC`、`GPU_EGL`、`M_SENSOR_NOISE`、`SEN_LIST`

## 派生事实

| 函数 | 输入键 |
|---|---|
| `capabilities` | `AUDIO_OUT_CAPS`、`AUDIO_PLAY`、`CAM_BURST`、`CAM_COUNT`、`CAM_FRAMES`、`CAM_IDS`、`CODEC_AV1_DEC`、`CODEC_AVC_DEC`、`CODEC_AVC_ENC`、`CODEC_HEVC_DEC` |
| `device_profile` | `B_MODEL`、`B_RELEASE`、`B_SECPATCH`、`B_SOC_MODEL`、`PROBE_SELINUX`、`PROBE_VERSION` |
| `environment_assessment` |  |
| `coverage` | `ATT_RESULT`、`B_BOARD`、`B_BRAND`、`B_DEVICE`、`B_DISPLAY`、`B_FINGERPRINT`、`B_FP_SELF_CONSISTENT`、`B_MANUFACTURER`、`B_MODEL`、`B_PRODUCT` |

## 重复/未登记

- 重复采集键：{"EC_STATUS": [283, 306], "EC_CLOCK_DRIFT_MS": [290, 295, 299], "EC_CLOCK_STATUS": [291, 296, 300], "EC_ELAPSED_RESET": [292, 301], "AI_STATUS": [336, 390], "GATE_RESULT": [1080, 1082]}
- 重复读取路径：{"/proc/self/status": 2, "/proc/self/maps": 3, "/proc/self/mounts": 4, "/proc/bus/input/devices": 3, "/proc/cpuinfo": 2}
- 未登记采集键：`FATAL`、`GATE_RESULT`、`PROBE_OPT_IN`、`WATCHDOG`
