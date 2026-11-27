#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
redblue.py —— 云机/容器「红蓝对抗」自检器

红队 = 攻击方（App / 反作弊 / 风控）在客户端能看到的证据
蓝队 = 容器方（云机厂商 / 自建容器）已有的伪装与隐藏

用法:
    python3 redblue.py                       # 默认连 183.62.127.90:11656
    python3 redblue.py --serial 1.2.3.4:5555
    python3 redblue.py --out ./rb-20261127

方法学警告（2026-11-27 修订）:
    scope 标签的判据是「命令是否只需要普通 App 能用的能力」，不是「我这条命令跑得快不快」。
      APP  = 读文件 / procfs / sysfs，App 零权限可读（已用 ls -lZ 核对 mode=444 等）
      SHELL= 需要 adb shell / root（如 getenforce、su）
      DUMP = 需要 dumpsys / settings / pm 等 shell 命令；普通 App 执行会 Permission Denial
    已实测确认：su <appuid> 执行 dumpsys 会被拒，settings 需要 INTERACT_ACROSS_USERS。
    注意：su <appuid> 在本类云机上不等于真实 App（实测同宿主两次结果相反），
          真正权威的做法是装一个探针 APK，在 zygote fork 出的进程里跑。

判定语义:
    HIT   = 红队命中（容器有特征泄漏 / 自相矛盾）   -> 蓝队失守
    MISS  = 未命中（该向量已被隐藏或本就正常）       -> 蓝队守住了
    SKIP  = 采集失败（无 adb / 权限 / 该机型无此项）

暴露面分级 (scope):
    APP   普通应用零权限即可读到（最致命，反作弊一次调用即中）
    SHELL 只有 adb / root / 系统应用能读到（对 App 风控不构成直接证据，但会被日志/取证命中）
    DUMP  只有 dumpsys 级别能读到

退出码: 0 正常；2 未连接设备
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

GREEN, RED, YEL, DIM, BOLD, CYAN, RST = (
    "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[1m", "\033[36m", "\033[0m",
)
if not sys.stdout.isatty():
    GREEN = RED = YEL = DIM = BOLD = CYAN = RST = ""


class Dev:
    def __init__(self, serial):
        self.serial = serial
        self.cache = {}

    def sh(self, cmd, timeout=25):
        """在设备上执行 shell 命令，返回 (ok, text)。带缓存。"""
        key = cmd
        if key in self.cache:
            return self.cache[key]
        try:
            p = subprocess.run(
                ["adb", "-s", self.serial, "shell", cmd],
                capture_output=True, text=True, timeout=timeout,
            )
            txt = p.stdout or ""
            ok = (p.returncode == 0) or bool(txt.strip())
            res = (ok, txt.strip())
        except subprocess.TimeoutExpired:
            res = (False, "<TIMEOUT>")
        except FileNotFoundError:
            res = (False, "<NO ADB>")
        self.cache[key] = res
        return res

    def prop(self, k):
        return self.sh("getprop " + k)[1]


# ---------------------------------------------------------------------------
# 检查定义
#   每个 check: dict(
#     id, cat, name, scope, cmd, hit(fn(text)->bool), real=真实机基线, why=命中意味着什么, fix=蓝队加固)
#   cmd 返回的文本交给 hit() 判定；hit 为 True 表示「红队命中」。
# ---------------------------------------------------------------------------
CHECKS = []
GROUPS = {
    "K": "内核 / 容器层",
    "B": "构建指纹一致性",
    "H": "硬件存在性",
    "D": "显示子系统",
    "T": "通信与标识",
    "S": "系统与软件栈",
    "C": "时钟一致性",
    "R": "DRM / 安全启动",
    "Q": "数据真实性",
}


def check(cid, cat, name, scope, cmd, hit, real, why, fix):
    CHECKS.append(dict(id=cid, cat=cat, name=name, scope=scope, cmd=cmd,
                       hit=hit, real=real, why=why, fix=fix))


HAS = lambda *ws: (lambda t: any(w.lower() in t.lower() for w in ws))
REG = lambda p, fl=re.I: (lambda t: re.search(p, t, fl) is not None)
NONEMPTY = lambda t: bool(t.strip())


# ========================= K 内核 / 容器层 =========================
check("K01", "K", "lxcfs 挂载泄漏", "APP",
      "cat /proc/self/mounts",
      HAS("lxcfs"),
      "真实机 /proc/self/mounts 中不存在 fuse.lxcfs",
      "普通 App 一行 FileReader 即可读到 fuse.lxcfs —— 直接证明自己是 LXC 容器，且伪装无从解释",
      "把 /proc/self/mounts 用 bind-mount 换成过滤后的副本；或不用 lxcfs，改为在容器内伪造 /proc/meminfo,")

check("K02", "K", "设备树暴露真实板卡", "APP",
      "cat /proc/device-tree/model 2>/dev/null; cat /sys/firmware/devicetree/base/model 2>/dev/null",
      HAS("rockchip", "rk3588", "rk3568", "qemu", "goldfish", "evb", "sunxi", "amlogic"),
      "真实机此处为厂商板名（如 Qualcomm Technologies, Inc. SM7125）或干脆不可读",
      "App 无需权限读 /proc/device-tree/model，得到 'Rockchip RK3588S EVB4 LP4X V10 Board'，与宣称的 Samsung 完全冲突",
      "在容器 mount namespace 内把 /proc/device-tree 与 /sys/firmware/devicetree 覆盖为上层伪装板卡的 DTB 副本")

check("K03", "K", "内核编译者/主机名泄漏", "APP",
      "cat /proc/version",
      REG(r"(vc-server|@server|@build|@docker|@lxc|@localhost|@aliyun|@ubuntu)", re.I),
      "真实机内核串多为 (builder@buildhost) 且 host 名符合厂商命名（如 (SWDH0045@...)）",
      "App 读 /proc/version 看到 'yinmingxuan@vc-server1' —— vc = virtual cluster，厂商与构建者直接暴露",
      "容器内 /proc/version 无法伪造，必须用 mount --bind 覆盖 /proc/version 为伪装串")

check("K04", "K", "/dev 暴露板级设备节点", "APP",
      "ls /dev 2>/dev/null | tr '\\n' ' '",
      HAS("mpp_service", "rga", "mma8452", "tee0", "ve0", "rockchip", "hwrng"),
      "真实手机 /dev 只有 mali0/kgsl-3d0、ion/dma_heap、binder、ashmem 等，无 mpp_service / rga",
      "App 可列 /dev，看到 mpp_service、rga、mma8452_daemon —— Rockchip 媒体/2D 加速器专有节点",
      "容器内用 tmpfs 覆盖 /dev 并只 show 伪装机型应有的节点；或给 /dev 加 SELinux 不可列")

check("K05", "K", "输入设备暴露 PMIC / 板级传感器", "APP",
      "cat /proc/bus/input/devices 2>/dev/null",
      HAS("rk805", "rk8", "rockchip", "gpio-keys", "adc-keys"),
      "真实机输入设备名是 touchpanel 型号、gpio-keys、sensor hub 名字",
      "App 读 /proc/bus/input/devices 看到 'rk805 pwrkey'、'gsensor'、'adc-keys' —— RK805 PMIC 是 Rockchip 专用电源芯片",
      "/proc/bus/input/devices 需要 bind-mount 覆盖为只含伪装机型触摸/按键的版本")

check("K06", "K", "cgroup v1 + systemd 命名空间", "APP",
      "cat /proc/self/cgroup 2>/dev/null; echo '---'; cat /proc/1/cgroup 2>/dev/null",
      HAS("name=systemd"),
      "Android 只用 cgroup v2 单层（0::/...），绝不会出现 name=systemd 控制器",
      "App 读 /proc/self/cgroup 看到 10 个 v1 控制器 + name=systemd —— systemd 宿主机特征，Android 不存在",
      "容器内重新挂载纯 cgroup2，隐藏 v1 层级；/proc/self/cgroup 需 bind 覆盖")

check("K07", "K", "主机名双写矛盾", "APP",
      "uname -n; echo '---'; cat /proc/sys/kernel/hostname",
      lambda t: len([x for x in t.split("---") if x.strip()]) == 2
                and t.split("---")[0].strip() != t.split("---")[1].strip(),
      "真实机 uname -n 与 /proc/sys/kernel/hostname 必然一致（同一 UTS namespace）",
      "uname() 返回 RK8S43P1302301421_<uuid> 而 /proc/sys/kernel/hostname 是 localhost —— lxcfs 只遮了一个",
      "统一 lxcfs 与 UTS namespace 的 hostname；或同时对 uname 用 libc hook 抹平")

check("K08", "K", "thermal zone 命名为通用 SoC 名", "APP",
      "for z in /sys/class/thermal/thermal_zone*/type; do cat $z 2>/dev/null; done",
      HAS("soc-thermal", "gpu-thermal", "bigcore", "littlecore"),
      "真实三星/MTK 机为 mtktscpu、mtktsgpu、battery、ap_therm 等厂商命名",
      "App 读到 soc-thermal/gpu-thermal —— Rockchip 通用 thermal 命名，与 Samsung+MTK 完全不符",
      "覆盖 /sys/class/thermal 为伪装机型命名；或让 thermal HAL 只暴露 type 名可控的假 zone")

check("K09", "K", "loop 设备数量异常", "APP",
      "ls /dev 2>/dev/null | grep -c '^loop'",
      lambda t: t.strip().isdigit() and int(t.strip()) > 64,
      "真实手机 loop 设备通常 < 16 个（有些机型甚至不导出）",
      "本机 512 个 loop 设备 —— 宿主机跑大量容器/镜像的典型特征",
      "容器内 /dev 不导出 loop 设备；或只 mknod 少量")

check("K10", "K", "cmdline 与属性自相矛盾（verified boot）", "APP",
      "cat /proc/cmdline",
      HAS("androidboot.verifiedbootstate=orange"),
      "真实机 cmdline 的 verifiedbootstate 与 ro.boot.verifiedbootstate 一致",
      "cmdline=orange（已解锁）但 getprop ro.boot.verifiedbootstate=green（未解锁）—— 属性是写死的，cmdline 没改",
      "同步修改 cmdline 或属性，使两者一致；cmdline 在容器里可由内核参数控制")

check("K11", "K", "内核版本与宣称机型代际不符", "APP",
      "uname -r",
      lambda t: bool(re.match(r"^\s*6\.", t)) and "6.1" in t,
      "SM-M325FV（2021，Android 12/13）内核为 4.14/4.19 系，不会是 6.1",
      "App 读 uname -r 得 6.1.115，而 Build.MODEL=SM-M325FV —— 版本代际矛盾",
      "无法真正改内核版本；只能 bind 覆盖 /proc/version 与用 seccomp/ptrace hook uname")

check("K12", "K", "宿主机发行版痕迹（/etc）", "APP",
      "head -5 /etc/os-release 2>/dev/null; cat /etc/hostname 2>/dev/null; head -3 /etc/hosts 2>/dev/null",
      HAS("ubuntu", "debian", "centos", "alpine", "buildroot", "lxc", "docker"),
      "Android 无 /etc/os-release，/etc/hostname 通常为空或 localhost",
      "容器复用了宿主机 /etc，App 可直接读到 Linux 发行版信息",
      "容器 rootfs 内不要 bind 宿主机 /etc；/etc 应为 Android 自带的极简版本")


# ========================= B 构建指纹一致性 =========================
check("B01", "B", "fingerprint 版本 vs VERSION.RELEASE", "APP",
      "getprop ro.build.fingerprint; getprop ro.build.version.release",
      lambda t: (lambda ls: len(ls) >= 2 and bool(re.search(r":(\d+)/", ls[0])) and
                 re.search(r":(\d+)/", ls[0]).group(1) != ls[1].strip())(t.splitlines()),
      "真实机 fingerprint 中的 ':<release>/' 段与 ro.build.version.release 完全相等",
      "fingerprint 写 ':12/' 而 release 报 14 —— 只改了 release 属性，这是最常见的改机破绽，Play Integrity 直接判失败",
      "统一 fingerprint/release/sdk 三者；改 fingerprint 需保证与 Build.DESCRIPTION、TAGS、incremental 自洽")

check("B02", "B", "同一分区内 release 与 release_or_codename 打架", "APP",
      "getprop ro.system.build.version.release; getprop ro.system.build.version.release_or_codename",
      lambda t: (lambda ls: len(ls) >= 2 and ls[0].strip() != ls[1].strip())(t.splitlines()),
      "同一分区 release 与 release_or_codename 必须相等（或 codename 为 REL）",
      "ro.system.build.version.release=14 但 release_or_codename=12 —— 同一文件里两个值，说明是批量 sed 替换留下的",
      "按分区统一替换，release 与 release_or_codename 同步")

check("B03", "B", "first_api_level 与机型不符", "APP",
      "getprop ro.product.first_api_level; getprop ro.board.first_api_level",
      lambda t: "34" in t.split(),
      "SM-M325FV 首发 Android 11，first_api_level 应为 30",
      "被改成 34（Android 14 首发机）—— 与机型档案冲突，Play 设备目录可交叉校验",
      "按真实机型首发版本设置；SM-M325FV 用 30")

check("B04", "B", "ODM 分区存在自定义 dbg 构建号", "APP",
      "getprop ro.odm.build.id; getprop ro.system.build.id; getprop ro.odm_dlkm.build.version.incremental",
      REG(r"(dbg-xw|\.dbg|VC\.20\d{6}|eng\.)", re.I),
      "真实机 ODM build id 与 system build id 同一体系（如 SP1A.210812.016）",
      "ro.odm.build.id=VC.20261125.084.dbg-xw、incremental=eng.zhutao.20261125.095540 —— 厂商自定义构建链直接裸奔",
      "ODM build id / incremental 必须伪造成与 system 同体系；eng.* 绝不能出现（eng 版语义=调试版）")

check("B05", "B", "OTA 服务器指向内网", "APP",
      "getprop ro.product.ota.host",
      lambda t: bool(re.search(r"192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.|127\.0\.0\.1|:8\d{3}", t)),
      "真实机 ota.host 为空或厂商公网域名",
      "ro.product.ota.host=192.168.1.1:8888 —— 内网 OTA，暴露容器从内部网络刷机",
      "删除该属性；三星机根本没有这个 key")

check("B06", "B", "安全补丁日期晚于构建日期", "APP",
      "getprop ro.build.version.security_patch; getprop ro.build.date",
      lambda t: (lambda m: bool(m) and m.group(1) > "2022-09")(re.search(r"(\d{4}-\d{2}-\d{2})", t)),
      "安全补丁日期 ≤ 构建日期（通常同月或更早）",
      "build.date=2022-09-09 但 security_patch=2026-10-05 —— 伪造成'最新系统'，时间线不可能",
      "补丁日期必须在构建日期之前且与 incremental 版本对应")

check("B07", "B", "全分区构建时间被复制成同一秒", "APP",
      "getprop ro.build.date; getprop ro.vendor.build.date; getprop ro.product.build.date",
      lambda t: len(set(x.strip() for x in t.splitlines() if x.strip())) == 1 and t.strip(),
      "真实机各分区 build.date 通常不同（vendor/odm 先编译）",
      "system/vendor/product/odm 全为 'Fri Sep 9 12:12:59 +07 2022' —— 一次性复制粘贴",
      "至少给 vendor/odm 不同的构建时间，与真实 OTA 包结构一致")

check("B09", "B", "RIL 实现与 SoC 厂商矛盾", "APP",
      "getprop gsm.version.ril-impl; getprop ro.board.platform",
      lambda t: (lambda ls: len(ls) >= 2 and "qualcomm" in ls[0].lower()
                 and "mt" in ls[1].lower())(t.splitlines()),
      "MediaTek 平台应加载 MTK RIL（mtk-ril / MTK RIL），骁龙平台才是 Qualcomm RIL",
      "ro.board.platform=mt6768（联发科）却 gsm.version.ril-impl='Qualcomm RIL 1.0' —— RIL 层根本没换，只换了属性",
      "RIL 实现串必须与 SoC 档案一致；vsim RIL 应自定义一个与平台匹配的 impl 名")

check("B10", "B", "CPU 微架构变体与 SoC 不符", "APP",
      "getprop dalvik.vm.isa.arm.variant; getprop ro.board.platform",
      lambda t: (lambda ls: len(ls) >= 2 and "cortex-a76" in ls[0].lower()
                 and ("mt6768" in ls[1].lower() or "mt6769" in ls[1].lower()))(t.splitlines()),
      "Helio G80/G85（mt6768/mt6769）为 2×Cortex-A75 + 6×A55，variant 应为 cortex-a75",
      "variant 写成 cortex-a76 —— A76 是 Helio G90/G99 或天玑的核，比目标 SoC 高一代",
      "dalvik.vm.isa.*.variant 按目标 SoC 实际微架构填写")

check("B08", "B", "机型分辨率与渲染分辨率矛盾（property 层）", "APP",
      "getprop persist.vendor.resolution.main; getprop persist.sys.display.width; getprop persist.sys.display.height",
      lambda t: (lambda ls: len(ls) >= 3 and ls[0].strip() != f"{ls[1].strip()}x{ls[2].strip()}")(t.splitlines()),
      "真实机 framebuffer 与 display 逻辑分辨率一致（或仅缩放比不同且无矛盾）",
      "framebuffer=720x1280 但 display 属性=1080x1920 —— 又一层手改痕迹",
      "统一 display 链路：persist.sys.display.* 与 persist.vendor.resolution.* 一致")


# ========================= H 硬件存在性 =========================
check("H01", "H", "GL 渲染器与厂商属性打架", "APP",
      "dumpsys SurfaceFlinger 2>/dev/null | grep -m1 'GLES:'",
      HAS("mali", "adreno", "powervr"),
      "真实机此处渲染器与 SoC 匹配（三星 Exynos=Mali，骁龙=Adreno）",
      "SurfaceFlinger 报 'ARM, Mali-G610'，但 persist.gpu.renderer 宣称 'Adreno (TM) 618'、ro.soc.manufacturer=Mediatek —— 三方互斥",
      "GL 字符串必须与 SoC 档案一致；换 GPU 需要同时换 SoC/机型档案，且 ro.hardware.egl 要指向存在的 lib")

check("H02", "H", "传感器 HAL 使用 AOSP 开源桩名字", "DUMP",
      "dumpsys sensorservice 2>/dev/null | grep -m8 'Sensor '",
      HAS("Open Source Project"),
      "真实机传感器 vendor 字段为芯片名（如 'STMicroelectronics LSM6DSO'、'AKM AK09918'）",
      "'The Accelerometer Sensor Open Source Project' = AOSP 的 sensors.vendor 假 HAL，且所有 sensor 带 data-injection 标志",
      "自研 sensor HAL，把 vendor/name/version/maxRange/resolution 全部伪装成目标机型 BOM 里的型号")

check("H03", "H", "传感器数量与机型 BOM 不符", "DUMP",
      "dumpsys sensorservice 2>/dev/null | grep -m1 'Total'",
      REG(r"Total\s+2[0-9]\s+h/w sensors"),
      "SM-M325FV 实际约 10~14 个 sensor（含虚拟 sensor）",
      "报 21 个 h/w sensor —— 比目标机型多一辈，且包含 ambient_temperature/relative_humidity（手机根本没有）",
      "按目标机型 BOM 精确裁剪 sensor 列表，删掉手机不可能有的 temperature/humidity")

check("H04", "H", "相机数量与机型不符", "DUMP",
      "dumpsys media.camera 2>/dev/null | grep -m1 'Number of camera devices'",
      REG(r"Number of camera devices:\s*[0-2]\s*$"),
      "SM-M325FV 为后置四摄 + 前置一摄，至少 5 个 camera id",
      "只有 2 个 camera，且 ro.hardware.camera=android（AOSP 模拟器相机 HAL）",
      "按目标机型裁剪/补齐 camera id，并伪造 CameraCharacteristics 的 sensor size、focal length、光圈等（当前 focal-length 恒为 5）")

check("H05", "H", "无真实音频 PCM 设备", "APP",
      "ls /dev/snd 2>/dev/null | tr '\\n' ' '",
      lambda t: not any(x in t for x in ("pcmC", "controlC")),
      "真实机 /dev/snd 必有 pcmC0D0p 等 PCM 节点",
      "/dev/snd 只有 seq/timer，但 AudioFlinger 仍接 SPEAKER —— 音频被 avfeed 抓走推流，本地无 codec",
      "容器内 mknod 假 pcm 节点；或接受（App 一般不查 /dev/snd，但录音链路会暴露）")

check("H06", "H", "无真实背光设备", "DUMP",
      "ls /sys/class/backlight 2>/dev/null; echo '---'; dumpsys display 2>/dev/null | grep -m1 'mBacklight='",
      lambda t: "mBacklight=null" in t or not [x for x in t.split("---")[0].split() if x],
      "真实机 /sys/class/backlight 有 panel0-backlight，display 配置里 mBacklight 非 null",
      "mBacklight=null、mNits=null、无 ambient light sensor 绑定 —— 虚拟显示器的典型特征",
      "伪造 backlight sysfs 节点并让 DisplayDeviceConfig 绑定；否则至少让 dump 里可见")

check("H07", "H", "无 NFC / 指纹 / 闪光灯等外设能力", "APP",
      "pm list features 2>/dev/null | tr '\\n' ' '",
      lambda t: not any(f in t for f in ("android.hardware.nfc", "android.hardware.fingerprint",
                                         "android.hardware.camera.flash")),
      "真实 SM-M325FV 具备 NFC、侧边指纹、单色温闪光灯",
      "features 里 nfc/fingerprint/camera.flash 全缺 —— 与宣称机型 BOM 直接冲突",
      "补齐 /vendor/etc/permissions 下 feature XML（注意：补 feature 会让部分依赖指纹/NFC 的 App 装上后运行失败，需一并提供可用实现）")

check("H08", "H", "马达振幅为 0（无振动器）", "SHELL",
      "dumpsys vibrator_manager 2>/dev/null | grep -m1 'HapticChannelMaxVibrationAmplitude'",
      HAS("Amplitude=0.0"),
      "真实机 HapticChannelMaxVibrationAmplitude 为 1.0 或厂商值",
      "振幅 0 且 mVibratorControllers 为空 —— 无马达，震动 API 静默失败",
      "接入 relay 马达或至少让 HAL 报 1.0，避免 App 判为'振动不可用'")


# ========================= D 显示子系统 =========================
check("D01", "D", "wm size / density 被 override", "DUMP",
      "wm size 2>/dev/null; wm density 2>/dev/null",
      HAS("Override size", "Override density"),
      "真实机不会出现 Override 行（除非用户手动改过开发者选项）",
      "Physical 720x1280 / Override 1080x1920，density 320→480 —— 虚拟屏被 App 直接读到，且显示的是缩放假分辨率",
      "用真实物理分辨率启动 SurfaceFlinger，不要用 override；或接受但保证 App 读到的 Build/Display 档案一致")

check("D02", "D", "物理分辨率与机型规格不符", "DUMP",
      "wm size 2>/dev/null | head -1",
      HAS("720x1280"),
      "SM-M325FV 规格为 1080 x 2400（FHD+ 20:9，90Hz AMOLED）",
      "物理 720x1280（16:9）—— 机型分辨率先错，这是 ROM 模板不是该机型",
      "选一个物理分辨率与伪装机型一致的模板，或改伪装机型为 720x1280 的真实机型")

check("D03", "D", "刷新率与机型不符", "DUMP",
      "dumpsys display 2>/dev/null | grep -m1 -o 'renderFrameRate [0-9.]*'",
      lambda t: bool(re.search(r"renderFrameRate\s+60(\.\d+)?\s*$", t)),
      "SM-M325FV 为 90Hz 屏，Display.Mode 应含 90Hz",
      "只有 60Hz 且 supportedModes 只有一个 —— 虚拟屏固定 60fps",
      "至少声明多档 refreshRate，匹配目标机型")

check("D04", "D", "显示设备名为中文自定义串", "DUMP",
      "dumpsys display 2>/dev/null | grep -m1 'DisplayDeviceInfo{'",
      HAS('"内置屏幕"'),
      "三星真实机显示名为 'Built in Screen' 或 'SAMSUNG ...'，随 locale 也是英文资源串",
      "显示名硬编码为中文 '内置屏幕'、deviceProductInfo=null —— 自研 hwcomposer 的默认值",
      "DisplayDeviceInfo.name 按 locale 资源化，deviceProductInfo 填厂商/型号/年份")

check("D05", "D", "无 HDR / 单显示模式 / 无亮度传感器", "SHELL",
      "dumpsys display 2>/dev/null | grep -m1 'supportedHdrTypes'",
      HAS("supportedHdrTypes=[]"),
      "现代三星机 supportedHdrTypes 至少含 HDR10",
      "HDR 为空、mProximitySensor=null、mAmbientLightSensor=空 —— 显示子系统是纯虚拟的",
      "如目标机型支持 HDR，需在 hwcomposer 里声明并真正透传")


# ========================= T 通信与标识 =========================
check("T01", "T", "虚拟 SIM 属性（vsim）裸奔", "APP",
      "getprop 2>/dev/null | grep 'persist.radio.vsim' | head -3",
      HAS("persist.radio.vsim"),
      "真实机不存在任何 persist.radio.vsim.* 属性",
      "存在 60+ 个 persist.radio.vsim.* —— App 执行 getprop 即可看到虚拟 SIM 子系统全貌（IMEI/IMSI/ICCID/MSISDN 全在里面）",
      "vsim 属性改名 + 加 SELinux 上下文限制为 radio 可读；getprop 无法隐藏，必须换属性前缀并限制读取权限")

check("T02", "T", "已注册但 CellIdentity 为空", "DUMP",
      "dumpsys telephony.registry 2>/dev/null | grep -m1 'mCellIdentity='",
      HAS("mCellIdentity=null"),
      "真实机驻网后 CellIdentity 必带 mcc/mnc/ci/tac/arfcn",
      "mVoiceRegState=IN_SERVICE 却 mCellIdentity=null、mCellInfo=[] —— 没有真实小区，只是状态机置位",
      "vsim RIL 必须构造完整 CellIdentityLte/CellInfo，含合理的 ci/tac/pci/arfcn 且随时间变化")

check("T03", "T", "信号强度含哨兵值", "DUMP",
      "dumpsys telephony.registry 2>/dev/null | grep -m1 'mSignalStrength='",
      HAS("2147483647"),
      "真实 modem 返回的 rsrp/rsrq/ta 是有限数值，不会出现 Integer.MAX_VALUE",
      "mTa=2147483647、rssi=2147483647、ssRsrq=2147483647 —— 字段没填就用 MAX_VALUE 占位",
      "vsim 填充合理数值并加抖动；MAX_VALUE 是最典型的风控特征")

check("T04", "T", "数据连接状态与服务态矛盾", "DUMP",
      "dumpsys telephony.registry 2>/dev/null | grep -m1 'mDataConnectionState='",
      HAS("mDataConnectionState=-1"),
      "IN_SERVICE 且 DATA 可用时 mDataConnectionState 不应为 -1",
      "mDataRegState=0(IN_SERVICE) 但 mDataConnectionState=-1 —— 两个状态机没对齐",
      "vsim RIL 需同步 DataConnectionState")

check("T05", "T", "Wi-Fi 框架关闭但网络仍通（虚拟网卡）", "DUMP",
      "dumpsys wifi 2>/dev/null | grep -m1 'Wi-Fi is'; echo '---'; ip -o link show 2>/dev/null | grep -o 'wlan0@if[0-9]*'",
      lambda t: "Wi-Fi is disabled" in t and "@if" in t,
      "真实机若 Wi-Fi 关闭则无 wlan0 载波；wlan0 也不会带 @ifN（veth 记法）",
      "Wi-Fi 框架 disabled，但 ip link 里 wlan0@if5 有 UP+IP(172.27.13.28/16) —— wlan0 是 veth pair，网络来自容器网桥",
      "用 macvlan/物理直通让 wlan0 无 @ifN；或让 ConnectivityManager 报 TRANSPORT_ETHERNET 而非 Wi-Fi")

check("T06", "T", "Wi-Fi 开关设置与框架状态矛盾", "DUMP",
      "settings get global wifi_on; echo '---'; dumpsys wifi 2>/dev/null | grep -m1 'Wi-Fi is'",
      lambda t: t.split("---")[0].strip() == "1" and "disabled" in t,
      "wifi_on=1 时 Wi-Fi 框架必须 enabled",
      "Settings.Global.WIFI_ON=1 但 dumpsys wifi 报 disabled —— 两份状态源，改机后没同步",
      "统一 Wi-Fi 状态源，或彻底关闭 Wi-Fi 子系统并让 wlan0 不被框架感知")

check("T07", "T", "蓝牙 MAC 三处不一致", "DUMP",
      "settings get secure bluetooth_address; dumpsys bluetooth_manager 2>/dev/null | grep -m1 'address:'",
      lambda t: (lambda ls: len(ls) >= 2 and ls[0].strip().upper() !=
                 re.sub(r".*address:\s*", "", ls[1]).strip().upper())(t.splitlines()),
      "真实机 settings 的 bluetooth_address 与 HAL 报的 address 完全一致",
      "settings=6E:69:17:B4:C7:FE，bluetooth_manager=00:1a:7d:c2:32:84 —— 两个不同 MAC，且 6E 是本地管理位随机 MAC",
      "BT MAC 必须由同一来源派生（persist.vendor.bt.bdaddr），三处一致")

check("T08", "T", "设备名残留上一台机器身份", "APP",
      "settings get global device_name",
      HAS("Redmi", "Xiaomi", "OPPO", "vivo", "HUAWEI", "OnePlus", "Pixel"),
      "真实机 device_name 默认等于 Build.MODEL 或用户自定义名",
      "Settings.Global.DEVICE_NAME='Redmi K30'，但 Build.MODEL=SM-M325FV —— 模板克隆残留，任何 App 一行读取即中",
      "改机流程必须重置 device_name、bluetooth_name、settings 里所有机型相关项")

check("T09", "T", "蓝牙名残留耳机型号", "APP",
      "settings get secure bluetooth_name; dumpsys bluetooth_manager 2>/dev/null | grep -m1 'name:'",
      REG(r"(WF-1000|AirPods|Buds|FreeBuds|耳机)", re.I),
      "真实机蓝牙名为 'Galaxy M32 5G' 之类",
      "蓝牙名为 'Sony WF-1000XM4' —— 把耳机名写进了手机名",
      "随 device_name 一起重置")

check("T10", "T", "GPS 坐标为固定假点", "DUMP",
      "dumpsys location 2>/dev/null | grep -m2 'last location='",
      lambda t: len(set(re.findall(r"(?:gps|fused)\s+([0-9.]+,[0-9.]+)", t))) <= 1 and
                bool(re.search(r"hAcc=1\.0\b", t)),
      "真实 GPS 多次读取经纬度会漂移，hAcc 不会是整齐的 1.0",
      "两次采样均为 22.5874xx,113.9516xx（深圳），hAcc=1.0、alt=55.0、vel=1.2、bear=0.0 全固定 —— 写死的坐标",
      "定位注入需加随机游走噪声；hAcc 用 3~30m 区间随机；速度/航向按轨迹推算")

check("T11", "T", "无 GNSS HAL 但 GPS 有定位", "SHELL",
      "pm list features 2>/dev/null | grep -c 'android.hardware.location.gps'",
      lambda t: t.strip() == "0",
      "有 GPS 定位能力就必须声明 location.gps feature",
      "features 无 location.gps，但 LocationManager 的 gps provider 直接返回坐标 —— 无 HAL，纯注入",
      "补 feature 声明（但会吸引依赖真 GPS 的 App），或改为 network provider 定位")


# ========================= S 系统与软件栈 =========================
check("S01", "S", "/system/xbin/su 存在", "APP",
      "ls -l /system/xbin/su /system/bin/su 2>/dev/null",
      HAS("/su"),
      "非 root 真实机不存在 su 二进制",
      "存在 /system/xbin/su（755），App 用 File.exists() 一行即命中 root 检测，银行/游戏风控会直接拒绝",
      "删除 su；或至少改名并 chmod 000（仍会被 inode/字符串扫描发现，最好彻底移除）")

check("S02", "S", "云机控制端 App 可见", "DUMP",
      "pm list packages 2>/dev/null | grep -i cloudphone",
      HAS("cloudphone"),
      "真实机不可能安装 com.cloudphone.groupcontrol",
      "PackageManager.getInstalledPackages() 直接列出 com.cloudphone.groupcontrol（含 BootReceiver + GroupControlService）—— 云机身份实锤",
      "把控制端移出 PackageManager 可见范围：改为 native 常驻进程 + 不走 APK；或改包名并伪装成系统组件")

check("S03", "S", "NikGapps 刷机痕迹", "APP",
      "ls /system/etc/permissions 2>/dev/null | grep -i nikgapps",
      HAS("nikgapps"),
      "官方三星固件没有 NikGapps（这是给 custom ROM 刷 GMS 的包）",
      "/system/etc/permissions/NikGapps-privapp-permissions-google*.xml —— 证明是第三方 ROM 刷 GMS，不是原厂系统",
      "把 GMS 集成进产品分区并改名，去掉所有 NikGapps 文件与前缀")

check("S04", "S", "桌面为 AOSP Launcher3 而非 One UI", "APP",
      "ls /system/priv-app 2>/dev/null | grep -iE 'launcher|touchwiz|oneui|sec.android'",
      HAS("Launcher3"),
      "三星官方固件桌面为 com.sec.android.app.launcher (OneUIHome)",
      "priv-app 里是 Launcher3QuickStep_mp —— AOSP 桌面 + '_mp' 自定义后缀，与 Samsung 身份冲突",
      "换装 One UI Home 并移除 Launcher3；或把伪装机型改成 AOSP 系机型")

check("S05", "S", "缺失核心 hardware feature", "DUMP",
      "pm list features 2>/dev/null | tr '\\n' ' '",
      lambda t: not all(f in t for f in ("android.hardware.touchscreen",
                                         "android.hardware.telephony",
                                         "android.hardware.sensor.accelerometer")),
      "任何真实手机都必须声明 touchscreen / telephony / accelerometer",
      "三者全缺，只剩 android.hardware.faketouch —— Android 模拟器/无触摸设备的签名；Play 会据此过滤掉大量应用",
      "补齐 feature XML，并确保 faketouch 与 touchscreen 不共存（共存会被判为可疑）")

check("S06", "S", "厂商私有 feature 泄漏 rockchip", "DUMP",
      "pm list features 2>/dev/null | grep -i rockchip; ls /system/etc/permissions 2>/dev/null | grep -i rockchip",
      HAS("rockchip"),
      "真实三星机的私有 feature 前缀为 com.sec.feature.*",
      "'rockchip.software.display' feature + vendor.software.display.xml —— 芯片厂身份直接暴露给 App",
      "删除或改名该 feature XML")

check("S07", "S", "包数量远低于目标机型", "DUMP",
      "pm list packages 2>/dev/null | wc -l",
      lambda t: t.strip().isdigit() and int(t.strip()) < 200,
      "三星官方固件通常 300~400 个包",
      "仅 132 个包，且三星系只剩 deviceidservice —— 极简 AOSP，不是 One UI",
      "按目标机型 BOM 补齐系统应用（工作量最大，但也是最能骗过风控的一环）")

check("S08", "S", "SELinux su 域 + adbd root", "SHELL",
      "id; getenforce",
      HAS("u:r:su:s0"),
      "真实非 root 机 adb shell 为 u:r:shell:s0、uid=shell(2000)",
      "adb shell 直接 u:r:su:s0 / uid=0 —— adbd 以 root 运行，任何能连 adb 的进程等于 root",
      "adbd 改为 shell 用户；关闭 service.adb.root")


# ========================= C 时钟一致性 =========================
CLOCK_CMD = ("cut -d' ' -f1 /proc/uptime; echo '---'; "
             "getprop ro.boottime.init; echo '---'; "
             "dumpsys activity 2>/dev/null | grep -m1 'mLastUserUnlockingUptime'")


def _clocks(t):
    """返回 (proc_uptime_s, boottime_init_s, framework_uptime_s)，缺失为 None。"""
    parts = t.split("---")
    def num(i, div=1.0):
        if i >= len(parts):
            return None
        m = re.search(r"(\d+(?:\.\d+)?)\s*$", parts[i].strip())
        return float(m.group(1)) / div if m else None
    return num(0), num(1, 1e9), num(2, 1000.0)


check("C01", "C", "/proc/uptime 与框架 uptime 矛盾（time namespace）", "DUMP",
      CLOCK_CMD,
      lambda t: (lambda a, b, c: None not in (a, c) and abs(a - c) > 86400 * 30)(*_clocks(t)),
      "真实机 /proc/uptime 与 SystemClock.uptimeMillis() 同源，差异 < 数秒",
      "/proc/uptime≈164.8 天，而框架 uptime≈55.5 天 —— 容器用 time namespace 偏移了 BOOTTIME，宿主机 164 天被打回 55 天",
      "统一宿主与容器的 boottime（去掉 time namespace 偏移），或让 lxcfs 同步遮 /proc/uptime")

check("C02", "C", "ro.boottime.init 大于当前框架 uptime（物理不可能）", "DUMP",
      CLOCK_CMD,
      lambda t: (lambda a, b, c: None not in (b, c) and b > c)(*_clocks(t)),
      "ro.boottime.init 是启动时刻的单调时钟读数，必须小于当前 uptime",
      "ro.boottime.init≈162.8 天 > 框架 uptime≈55.5 天 —— 启动事件比'现在'还晚 107 天，属性是从宿主机直接拷来的",
      "boottime 类属性必须由本容器真实内核单调时钟生成，不能从宿主机拷贝")


# ========================= R DRM / 安全启动 =========================
check("R01", "R", "无 Widevine（只有 ClearKey）", "SHELL",
      "ls /vendor/lib64/mediadrm /vendor/lib/mediadrm 2>/dev/null | tr '\\n' ' '",
      lambda t: "widevine" not in t.lower(),
      "真实三星机 /vendor/lib64/mediadrm 必有 libwvhidl.so 或 libwidevine.so",
      "只有 libdrmclearkeyplugin.so —— Netflix/Disney+/Prime 等 Widevine 应用无法播放（L1/L3 都没有）",
      "接入 Widevine L3（需 Google 授权 + 设备证书），或接受该品类不可用")

check("R02", "R", "Keymaster 4.0 软件实现（硬件级证明不可用）", "SHELL",
      "ps -A 2>/dev/null | grep 'keymaster@4.0'; service list 2>/dev/null | grep -m1 keymint",
      HAS("keymaster@4.0"),
      "Android 14 真实机为 KeyMint 3.x（AIDL）+ TEE/StrongBox 硬件后端",
      "跑的是 android.hardware.keymaster@4.0-service（Android 9 时代的 HIDL 软件实现）—— Play Integrity DEVICE 级判定必然失败",
      "Play Integrity 的 DEVICE 判定需要 Google 认证的硬件密钥；云机基本无解，只能接受 MEETS_BASIC_INTEGRITY")


SHOW = {
    "K05": r"Name=.*(rk8|rockchip|gsensor|adc-keys).*",
    "K07": r"localhost|RK8S",
    "B02": r"^\s*1[24]\s*$",
    "H02": r".*Open Source Project.*",
    "H04": r"Number of camera devices.*",
    "H08": r"HapticChannelMaxVibrationAmplitude=[0-9.]*",
    "S06": r".*rockchip.*",
    "T01": r"persist\.radio\.vsim\.[a-z_]+\]: \[.*",
    "T03": r".*2147483647.*",
    "T05": r".*wlan0@if[0-9]*.*",
    "T11": r"^\s*0\s*$",
    "C02": r"mLastUserUnlockingUptime.*",
    "D01": r"Override size.*",
    "H06": r"mBacklight=\S+",
    "S05": r".*faketouch.*",
}


def _show(res):
    raw = res.get("raw") or ""
    pat = SHOW.get(res["id"])
    if pat:
        for ln in raw.splitlines():
            if re.search(pat, ln, re.I):
                return ln.strip()[:130]
    for ln in raw.splitlines():
        if ln.strip():
            return ln.strip()[:130]
    return "(空)"


def run(serial, outdir):
    dev = Dev(serial)

    ok, _ = dev.sh("echo __ping__")
    if "__ping__" not in _:
        print(f"{RED}[FATAL]{RST} 无法连接 {serial}")
        return 2

    results = []
    t0 = time.time()
    for i, c in enumerate(CHECKS, 1):
        ok, txt = dev.sh(c["cmd"])
        try:
            hit = bool(c["hit"](txt)) if ok else None
        except Exception:
            hit = None
        results.append(dict(c, raw=txt[:2000], hit=hit))
        mark = f"{RED}HIT {RST}" if hit else (f"{GREEN}MISS{RST}" if hit is False else f"{YEL}SKIP{RST}")
        print(f"[{i:02d}/{len(CHECKS)}] {mark} {c['id']} ({c['scope']:5s}) {c['name']}", flush=True)

    # ---- 汇总 ----
    def rate(scopes=None):
        rs = [r for r in results if r["hit"] is not None and (scopes is None or r["scope"] in scopes)]
        if not rs:
            return 0, 0, 0.0
        h = sum(1 for r in rs if r["hit"])
        return h, len(rs), (len(rs) - h) / len(rs) * 100

    scope_rows = [(s, rate({s})) for s in ("APP", "SHELL", "DUMP")]
    h_all, n_all, score = rate()

    print(f"\n{BOLD}{'='*78}{RST}")
    print(f"{BOLD} 红蓝对抗结果 · {serial}{RST}")
    print(f"{BOLD}{'='*78}{RST}")
    print(f"  总检测项 {n_all}   红队命中 {RED}{h_all}{RST}   蓝队守住 {GREEN}{n_all-h_all}{RST}   健壮度 {score:.1f}/100")
    for s, (h, n, sc) in scope_rows:
        print(f"    {s:5s}: {h:2d}/{n:2d} 命中，健壮度 {sc:5.1f}/100")

    print(f"\n{BOLD} 按类别{RST}")
    cats = {}
    for r in results:
        if r["hit"] is None:
            continue
        cats.setdefault(r["cat"], []).append(r)
    for cat, rs in sorted(cats.items()):
        h = sum(1 for r in rs if r["hit"])
        bar = "█" * h + "·" * (len(rs) - h)
        print(f"    {GROUPS.get(cat,cat):<16s} {h}/{len(rs)}  {RED if h else GREEN}{bar}{RST}")

    hits = [r for r in results if r["hit"]]
    print(f"\n{BOLD} 命中明细（按暴露面）{RST}")
    for s in ("APP", "SHELL", "DUMP"):
        sub = [r for r in hits if r["scope"] == s]
        if not sub:
            continue
        print(f"\n  {CYAN}── {s} 级（{'零权限 App 即可读取' if s=='APP' else '需 adb/root/系统权限'}）──{RST}")
        for r in sub:
            print(f"  {RED}✗{RST} {r['id']} {r['name']}")
            print(f"      {DIM}实测: {_show(r)}{RST}")

    # ---- 落盘 ----
    os.makedirs(outdir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    js = dict(serial=serial, at=stamp, score=round(score, 1),
              total=n_all, hits=h_all,
              scopes={s: dict(hit=h, total=n, score=round(sc, 1)) for s, (h, n, sc) in scope_rows},
              results=[{k: v for k, v in r.items() if k != "hit"} | {"hit": r["hit"]} for r in results])
    with open(os.path.join(outdir, f"redblue-{stamp}.json"), "w", encoding="utf-8") as f:
        json.dump(js, f, ensure_ascii=False, indent=1)

    md = [f"# 红蓝检测结果 · {serial}", "",
          f"- 时间：{stamp}",
          f"- 健壮度：**{score:.1f}/100**（总 {n_all} 项，命中 {h_all}）", ""]
    for s, (h, n, sc) in scope_rows:
        md.append(f"- {s}: {h}/{n} 命中 → {sc:.1f}/100")
    md += ["", "| ID | 级别 | 分类 | 检测点 | 结论 | 实测 | 加固 |", "|---|---|---|---|---|---|---|"]
    for r in results:
        v = "**HIT**" if r["hit"] else ("MISS" if r["hit"] is False else "SKIP")
        raw = (r["raw"].splitlines()[0][:70].replace("|", "\\|") if r["raw"].strip() else "")
        md.append(f"| {r['id']} | {r['scope']} | {GROUPS.get(r['cat'],r['cat'])} | {r['name']} | {v} | `{raw}` | {r['fix'][:60]} |")
    p = os.path.join(outdir, f"redblue-{stamp}.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print(f"\n{DIM}耗时 {time.time()-t0:.1f}s，结果已写入 {outdir}{RST}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="183.62.127.90:11656")
    ap.add_argument("--out", default="./rb-out")
    a = ap.parse_args()
    sys.exit(run(a.serial, a.out))
