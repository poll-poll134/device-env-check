package com.dsh.probe

/**
 * 检测说明与修复建议；来源为 CLI 同用的 redblue_doc.META。
 * 由 python3 scripts/generate_suggestions.py 生成，请修改来源后重新生成。
 * 查询字段保留原参考实现，不代表所有片段都可直接作为命令执行。
 */
object Suggestions {

    data class Detail(
        val method: String,
        val reference: String,
        val expected: String,
        val fix: String,
        val priority: String
    )

    private val DETAILS: Map<String, Detail> = linkedMapOf(
        "K01" to Detail(
            method = "读 /proc/self/mounts，找 fuse.lxcfs",
            reference = "File(\"/proc/self/mounts\").readText().contains(\"lxcfs\")",
            expected = "App 读不到 lxcfs 条目",
            fix = "容器内 bind 一份过滤后的 mounts 副本",
            priority = "P0"
        ),
        "K02" to Detail(
            method = "读 /proc/self/cgroup，找 name=systemd",
            reference = "File(\"/proc/self/cgroup\").readText().contains(\"name=systemd\")",
            expected = "App 只看到 Android 的 cgroup2 单层",
            fix = "容器内重挂纯 cgroup2，或 bind 一份 Android 布局的 cgroup",
            priority = "P0"
        ),
        "K03" to Detail(
            method = "比较两个时钟：elapsedRealtime 与 uptimeMillis",
            reference = "SystemClock.elapsedRealtime() - SystemClock.uptimeMillis()",
            expected = "差值应等于真实深睡时间（通常 < 数天）",
            fix = "去掉 time namespace 的 boottime 偏移，让容器时钟与宿主一致",
            priority = "P1"
        ),
        "K04" to Detail(
            method = "读 /proc/device-tree/model",
            reference = "File(\"/proc/device-tree/model\").readText()",
            expected = "EACCES（untreated_app 无权限）",
            fix = "无需处理，保持现有 SELinux 策略",
            priority = "OK"
        ),
        "K05" to Detail(
            method = "读 /proc/version",
            reference = "File(\"/proc/version\").readText()",
            expected = "EACCES",
            fix = "无需处理",
            priority = "OK"
        ),
        "K06" to Detail(
            method = "枚举 /dev",
            reference = "new File(\"/dev\").list()",
            expected = "EACCES 或返回空",
            fix = "无需处理",
            priority = "OK"
        ),
        "K07" to Detail(
            method = "读 /proc/bus/input/devices",
            reference = "File(\"/proc/bus/input/devices\").readText()",
            expected = "EACCES",
            fix = "无需处理",
            priority = "OK"
        ),
        "K08" to Detail(
            method = "读 /sys/class/thermal/thermal_zone0/type",
            reference = "File(\"/sys/class/thermal/thermal_zone0/type\").readText()",
            expected = "EACCES",
            fix = "无需处理",
            priority = "OK"
        ),
        "K09" to Detail(
            method = "用 NDK 直接调 uname()，不经过 /proc 与 Java 层",
            reference = "syscall(SYS_uname, &u)  // 内联汇编 svc #0",
            expected = "返回的内核版本与主机名与宣称机型一致",
            fix = "在 libc 层 hook uname 无效（可被原生绕过），需内核侧处理或接受该泄漏",
            priority = "P0"
        ),
        "I01" to Detail(
            method = "比对 fingerprint 内嵌版本与 Build.VERSION.RELEASE",
            reference = "Build.FINGERPRINT.contains(\":\" + Build.VERSION.RELEASE + \"/\")",
            expected = "fingerprint 的 :NN/ 段等于 release",
            fix = "fingerprint / release / sdk / incremental 一次性按机型档案生成",
            priority = "P1"
        ),
        "I02" to Detail(
            method = "比对 Build.DISPLAY 与 Build.TAGS",
            reference = "Build.DISPLAY.contains(\"test-keys\") && Build.TAGS.equals(\"release-keys\")",
            expected = "两者都来自同一构建，不应互相矛盾",
            fix = "Build.DISPLAY 用干净的 <build.id>，不要拼 test-keys",
            priority = "P1"
        ),
        "I03" to Detail(
            method = "比对安全补丁年份与构建日期年份",
            reference = "getprop ro.build.version.security_patch vs ro.build.date",
            expected = "补丁日期早于或等于构建日期",
            fix = "补丁日期回退到与 build.date 同月",
            priority = "P1"
        ),
        "I04" to Detail(
            method = "读 ro.product.ota.host，看是否私网",
            reference = "Runtime.exec(\"getprop ro.product.ota.host\")",
            expected = "无此属性，或为厂商公网域名",
            fix = "直接删除该属性（原厂机型没有这个 key）",
            priority = "P0"
        ),
        "I05" to Detail(
            method = "getprop 全量 grep vsim",
            reference = "Runtime.exec(\"getprop\") 输出里搜 \"persist.radio.vsim\"",
            expected = "不存在任何 vsim 相关属性",
            fix = "属性名与值全部改名（如 persist.vendor.radio.dbg.*）+ SELinux 限权",
            priority = "P0"
        ),
        "I06" to Detail(
            method = "读 gsm.version.ril-impl",
            reference = "Runtime.exec(\"getprop gsm.version.ril-impl\")",
            expected = "形如 Qualcomm RIL 1.0 / MTK RIL，不能出现 vsim",
            fix = "改为与目标平台匹配的 RIL 实现名",
            priority = "P0"
        ),
        "I07" to Detail(
            method = "直接读虚拟 SIM 的 IMEI",
            reference = "Runtime.exec(\"getprop persist.radio.vsim.dbg.imei\")",
            expected = "App 拿不到任何 IMEI（原厂需 READ_PRIVILEGED_PHONE_STATE）",
            fix = "与 I05 同批处理，属性必须不可读",
            priority = "P0"
        ),
        "I08" to Detail(
            method = "比对 ro.board.platform 与 Build.SOC_MODEL",
            reference = "getprop ro.board.platform vs Build.SOC_MODEL",
            expected = "两者属于同一 SoC（如 sm7150 / SM7150）",
            fix = "统一机型档案，board.platform 与 SOC_MODEL 必须同源",
            priority = "P1"
        ),
        "I09" to Detail(
            method = "读 ro.product.first_api_level",
            reference = "Runtime.exec(\"getprop ro.product.first_api_level\")",
            expected = "等于目标机型首发 Android 版本对应 API",
            fix = "按目标机型设置（K30 应为 29，不是 34）",
            priority = "P1"
        ),
        "I10" to Detail(
            method = "检查是否存在名为 fake_sensor 的属性",
            reference = "Runtime.exec(\"getprop persist.sys.fake_sensor\")",
            expected = "属性名不应自带 fake/sim/mock 字样",
            fix = "删除或改名",
            priority = "P0"
        ),
        "I11" to Detail(
            method = "比对 persist.sys.display.* 与 persist.vendor.resolution.main",
            reference = "getprop persist.sys.display.width / height vs persist.vendor.resolution.main",
            expected = "逻辑分辨率与 framebuffer 分辨率一致",
            fix = "统一显示链路属性",
            priority = "P1"
        ),
        "H01" to Detail(
            method = "读 /proc/cpuinfo 的 CPU part，统计大/小核数量",
            reference = "File(\"/proc/cpuinfo\").readText() → CPU part 列",
            expected = "核数与微架构与宣称 SoC 一致（SM7150 应为 2×A76 + 6×A55）",
            fix = "用 lxcfs 或 bind 把 cpuinfo 伪造成目标 SoC 的 2+6 布局",
            priority = "P0"
        ),
        "H02" to Detail(
            method = "读 Display.getName()",
            reference = "display.getName()",
            expected = "形如 Built in Screen / 厂商资源串",
            fix = "按 locale 资源化，不要硬编码中文",
            priority = "P2"
        ),
        "H03" to Detail(
            method = "枚举相机 + 读 Sensor 像素阵列尺寸",
            reference = "cameraManager.getCameraIdList() + SENSOR_INFO_PIXEL_ARRAY_SIZE",
            expected = "数量与主摄像素匹配目标机型（K30：6 摄 / 64MP）",
            fix = "按目标机型 BOM 补齐 camera id 与 characteristics",
            priority = "P2"
        ),
        "H04" to Detail(
            method = "枚举传感器，看数量与重复",
            reference = "sensorManager.getSensorList(TYPE_ALL)",
            expected = "数量与型号匹配（K30 约 15 个，无重复）",
            fix = "按 BOM 裁剪，去掉重复项",
            priority = "P2"
        ),
        "H05" to Detail(
            method = "比对 hasVibrator 与 feature 里的 fingerprint/nfc",
            reference = "vibrator.hasVibrator() vs pm.hasSystemFeature(FEATURE_FINGERPRINT)",
            expected = "能力声明与硬件实际一致",
            fix = "要么补马达实现，要么去掉 fingerprint/nfc 声明",
            priority = "P2"
        ),
        "H06" to Detail(
            method = "读 PackageManager feature 列表，找厂商私有项",
            reference = "pm.hasSystemFeature(\"rockchip.software.display\")",
            expected = "不含芯片厂私有 feature",
            fix = "删除该 feature XML 或改名",
            priority = "P2"
        ),
        "H07" to Detail(
            method = "比对 glGetString(GL_RENDERER) 与 Build.SOC_MODEL",
            reference = "eglCreateContext → GLES20.glGetString(GL_RENDERER)",
            expected = "渲染器厂商与 SoC 厂商一致",
            fix = "无需处理（当前已一致）",
            priority = "OK"
        ),
        "R01" to Detail(
            method = "比对 isCryptoSchemeSupported 与真正 new MediaDrm()",
            reference = "MediaDrm.isCryptoSchemeSupported(WV) vs new MediaDrm(WV).openSession()",
            expected = "声称支持就必须能建会话并给出 securityLevel",
            fix = "结构性：需 Google Widevine 授权与设备证书，云机基本拿不到",
            priority = "P3"
        ),
        "B01" to Detail(
            method = "注册加速度计 3 秒，统计样本数与方差",
            reference = "registerListener(..., handlerThread) → 统计 n 与 std",
            expected = "真实 MEMS 在 20Hz 下应有数十样本，std > 0.001",
            fix = "给合成传感器注入符合物理模型的噪声与采样率",
            priority = "P2"
        ),
        "H09" to Detail(
            method = "枚举传感器，比较各传感器的 vendor 字段",
            reference = "sensorList.map { it.vendor }.toSet()",
            expected = "真实器件来自不同厂商（>=3 个传感器时 vendor 不应全部相同）",
            fix = "按真实传感器列表逐项填充 vendor（如 Bosch/ST/QTI），不要全填同一个",
            priority = "P2"
        ),
        "CAM01" to Detail(
            method = "连拍两帧，比较字节与亮度方差",
            reference = "Camera2 + ImageReader，连续 capture 两次，解码算 lum_std",
            expected = "真实传感器两帧必有差异，画面有噪声",
            fix = "接入真实采集链路，或注入逐帧变化的图像",
            priority = "P2"
        ),
        "RG01" to Detail(
            method = "比对 SIM 国家与系统时区",
            reference = "getSimCountryIso() vs TimeZone.getDefault()",
            expected = "两者应落在同一区域",
            fix = "配置云机时统一 SIM、时区、语言",
            priority = "P1"
        ),
        "RG02" to Detail(
            method = "比对语言区域与系统时区",
            reference = "Locale.getCountry() vs TimeZone.getDefault()",
            expected = "两者应落在同一区域",
            fix = "同上",
            priority = "P1"
        ),
        "ATT01" to Detail(
            method = "申请 KeyStore 证明并检查证明扩展",
            reference = "KeyGenParameterSpec.setAttestationChallenge",
            expected = "存在 attestation 扩展且证书链完整",
            fix = "接入真实 TEE 或接受该维度不可用",
            priority = "P3"
        ),
        "ATT02" to Detail(
            method = "检查证明链签发者",
            reference = "X509Certificate.getIssuerX500Principal()",
            expected = "签发者指向可信硬件根",
            fix = "同上",
            priority = "P3"
        ),
        "SI01" to Detail(
            method = "检查 Build.TAGS",
            reference = "Build.TAGS",
            expected = "release-keys",
            fix = "使用 release-keys 构建",
            priority = "P1"
        ),
        "SI02" to Detail(
            method = "探测本机 Frida 端口",
            reference = "连接 127.0.0.1:27042 / 27043",
            expected = "端口关闭",
            fix = "关闭调试端口",
            priority = "P0"
        ),
        "SI03" to Detail(
            method = "枚举 hook / 多开包",
            reference = "getInstalledPackages 关键词匹配",
            expected = "不存在",
            fix = "移除相关包",
            priority = "P0"
        ),
        "SI04" to Detail(
            method = "检查模拟器属性",
            reference = "getprop 中 goldfish/ranchu/qemu",
            expected = "不存在",
            fix = "清理相关属性",
            priority = "P0"
        ),
        "N01" to Detail(
            method = "读当前网络的 LinkProperties 地址",
            reference = "connectivityManager.getLinkProperties(net).getLinkAddresses()",
            expected = "运营商/Wi-Fi 公网段，不会出现 172.16/12 私网",
            fix = "改用 macvlan / 物理直通，让 wlan0 拿到真实段地址",
            priority = "P2"
        ),
        "N02" to Detail(
            method = "读 Settings.Secure.bluetooth_name",
            reference = "Settings.Secure.getString(cr, \"bluetooth_name\")",
            expected = "等于设备名（如 Redmi K30）",
            fix = "改机时重置蓝牙名",
            priority = "P2"
        ),
        "N03" to Detail(
            method = "枚举 /system/priv-app 找桌面",
            reference = "new File(\"/system/priv-app\").list()",
            expected = "厂商桌面（K30 应为 com.miui.home）",
            fix = "换装目标机型桌面，移除 Launcher3",
            priority = "P2"
        ),
        "S01" to Detail(
            method = "列 /system/etc/permissions 找 NikGapps",
            reference = "new File(\"/system/etc/permissions\").list()",
            expected = "无 NikGapps 痕迹",
            fix = "把 GMS 集成进产品分区并改名",
            priority = "P2"
        ),
        "S02" to Detail(
            method = "枚举 su 常见路径",
            reference = "File(\"/system/xbin/su\").exists()",
            expected = "全部不存在",
            fix = "无需处理（已隐藏）",
            priority = "OK"
        ),
        "S03" to Detail(
            method = "getInstalledPackages 里找云机控制端",
            reference = "pm.getInstalledPackages(0) 里搜 \"cloudphone\"",
            expected = "不可见",
            fix = "无需处理（包可见性已挡住）",
            priority = "OK"
        ),
        "S04" to Detail(
            method = "统计已安装包数量",
            reference = "pm.getInstalledPackages(0).size()",
            expected = "接近目标机型（小米固件 300+）",
            fix = "按 BOM 补齐系统应用",
            priority = "P2"
        )
    )

    /** 未登记 ID 的明确兜底；现有检测项必须由生成检查保证完整。 */
    const val FALLBACK = "按该项命中的字段核对机型档案与容器配置"

    fun detailOf(id: String): Detail? = DETAILS[id]

    fun ids(): Set<String> = DETAILS.keys.toSet()

    fun fixOf(id: String): String = detailOf(id)?.fix ?: FALLBACK

    fun priorityOf(id: String): String = detailOf(id)?.priority ?: "P2"

    fun has(id: String): Boolean = DETAILS.containsKey(id)
}
