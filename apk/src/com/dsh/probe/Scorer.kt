package com.dsh.probe

/**
 * Scorer —— 与命令行版 score.py 等价的 32 条计分判据（46 采集；运行时 INFO 不计入此数，固定计分集合见 score.scored_ids）。
 * 输入是探针采集到的 key=value 映射，输出命中明细与相对指数。
 */
object Scorer {

    data class Item(
        val id: String,
        val name: String,
        val cat: String,
        val pri: String,
        val verdict: String,   // HIT / MISS / INFO
        val detail: String
    )

    data class Result(
        val items: List<Item>,
        val hit: Int,
        val scored: Int,
        val collected: Int,
        /** 相对指数：一位小数，与 Python 侧 round(...,1) 一致（规则集 1.3.0 固定分母） */
        val score: Double,
        /** 证据覆盖率（#44）：有证据判据 / 有依赖声明的判据 */
        val evidenceRatio: Double = 1.0,
        val evidenceChecks: Int = 0,
        val evidenceTotal: Int = 0,
        /** 证据是否足以给出相对指数；false 时 UI/报告只显示「证据不足，无法判定」 */
        val assessable: Boolean = true
    )

    /** 判据是否有证据：依赖键中至少一半是可用值（与 score.py coverage() 同语义） */
    private fun usable(v: String?): Boolean {
        val t = (v ?: "").trim()
        return t.isNotEmpty() && !t.startsWith("ERR")
    }

    /** 采集证据覆盖度（#44）：把「判据不成立」与「根本没有证据」分开 */
    private fun coverageOf(kv: Map<String, String>): Triple<Double, Int, Int> {
        var withEvidence = 0
        var total = 0
        for ((id, keys) in JudgeKeys.MAP) {
            if (keys.isEmpty()) continue
            total++
            val ok = keys.count { usable(kv[it]) }
            if (ok.toDouble() / keys.size >= JudgeKeys.EVIDENCE_KEY_RATIO) withEvidence++
        }
        val ratio = if (total > 0) withEvidence.toDouble() / total else 0.0
        return Triple(ratio, withEvidence, total)
    }

    /** 宣称 SoC -> 可接受的 CPU part 拓扑集合。同一 SoC 存在多种核心配置变体。 */
    private val SOC_CPU_EXPECT = mapOf(
        "rk3588" to listOf(mapOf("0xd0b" to 4, "0xd05" to 4)),
        // 主场景：RK3588 伪装 SM-A5360（Exynos 1280 = 2x A78 + 6x A55）
        "universal8825" to listOf(mapOf("0xd41" to 2, "0xd05" to 6)),
        "exynos 1280" to listOf(mapOf("0xd41" to 2, "0xd05" to 6)),
        // OnePlus PJA110 实测为 2x X3 + 1x A715，与常见 1+2 变体并存
        "sm8550" to listOf(
            mapOf("0xd4d" to 1, "0xd4e" to 2, "0xd47" to 2, "0xd46" to 3),
            mapOf("0xd4d" to 2, "0xd4e" to 1, "0xd47" to 2, "0xd46" to 3)
        ),
        "kalama" to listOf(
            mapOf("0xd4d" to 1, "0xd4e" to 2, "0xd47" to 2, "0xd46" to 3),
            mapOf("0xd4d" to 2, "0xd4e" to 1, "0xd47" to 2, "0xd46" to 3)
        )
    )

    /** 与 Python 侧一致的 SoC 字符串构造：缺失与 unknown 都视为没有信息。 */
    private fun socString(kv: Map<String, String>): String =
        listOf("B_SOC_MODEL", "G_ro_board_platform", "B_BOARD")
            .mapNotNull { (kv[it] ?: "").trim().lowercase().ifEmpty { null } }
            .filter { it != "unknown" && it != "null" && it != "absent" }
            .joinToString(" | ")

    private val INFO = setOf(
        "I09", "R01", "K08", "I08", "H02", "S04", "N01", "I02", "I11", "RG02", "ATT02", "B01", "K03"
    )

    private fun n(s: String?): Int = s?.replace(Regex("[^0-9-]"), "")?.toIntOrNull() ?: 0
    /** 时钟类数值超过 Int 上限，必须用 Long */
    private fun nl(s: String?): Long = s?.replace(Regex("[^0-9-]"), "")?.toLongOrNull() ?: 0L
    private fun isErr(s: String?): Boolean = s == null || s.isEmpty() || s.startsWith("ERR")

    /** 首页分组展示排序：命中（异常）在前，其次未命中，INFO 最后；同组保持原顺序。 */
    fun orderForDisplay(items: List<Item>): List<Item> {
        fun rank(v: String) = when (v) {
            "HIT" -> 0
            "MISS" -> 1
            else -> 2
        }
        return items.sortedWith(compareBy({ rank(it.verdict) }))
    }

    @JvmStatic
    fun score(kv: Map<String, String>): Result {
        val items = ArrayList<Item>()

        fun add(
            id: String, name: String, cat: String, pri: String,
            d: String = "", infoWhen: (() -> Boolean)? = null, hitFn: () -> Boolean
        ) {
            val v = try {
                when {
                    id in INFO -> "INFO"
                    infoWhen?.invoke() == true -> "INFO"
                    hitFn() -> "HIT"
                    else -> "MISS"
                }
            } catch (t: Throwable) {
                "INFO"
            }
            // 实测值去掉首尾空白：渲染到报告里不应出现不可见尾随空格（#89 交付质量）
            items.add(Item(id, name, cat, pri, v, d.trim()))
        }

        val parts = kv["F_CPU_PARTS"] ?: ""
        val senList = kv["SEN_LIST"] ?: ""
        val camIds = kv["CAM_IDS"] ?: ""

        // ---- 容器 ----
        add("K01", "lxcfs 挂载对 App 可见", "K", "P0", kv["F_MOUNTS_LXC_SAMPLE"] ?: "") {
            n(kv["F_MOUNTS_LXC_COUNT"]) > 0
        }
        add("K02", "cgroup 暴露 systemd 宿主机", "K", "P0", kv["F_CGROUP_HEAD"] ?: "") {
            kv["F_CGROUP_SYSTEMD"] == "YES"
        }
        add("K03", "累计深度睡眠时长（仅记录）", "K", "P1",
            "elapsed=%.1fd uptime=%.1fd delta=%.1fd".format(
                nl(kv["T_ELAPSED_MS"]) / 86400e3,
                nl(kv["T_UPTIME_MS"]) / 86400e3,
                (nl(kv["T_ELAPSED_MS"]) - nl(kv["T_UPTIME_MS"])) / 86400e3)) {
            nl(kv["T_ELAPSED_MS"]) - nl(kv["T_UPTIME_MS"]) > 30L * 86400 * 1000
        }
        add("K04", "/proc/device-tree 对 App 可读", "K", "P2", kv["F_DT_MODEL"] ?: "") {
            !isErr(kv["F_DT_MODEL"])
        }
        add("K05", "/proc/version 对 App 可读", "K", "P2", kv["F_PROC_VERSION"] ?: "") {
            !isErr(kv["F_PROC_VERSION"])
        }
        add("K06", "/dev 目录可枚举", "K", "P2", "count=" + (kv["F_DEV_COUNT"] ?: "") + " board_nodes=" + (kv["F_DEV_BOARD_NODES"] ?: "")) {
            !isErr(kv["F_DEV_COUNT"])
        }
        add("K07", "/proc/bus/input/devices 可读", "K", "P2", kv["F_INPUT_READ"] ?: "") {
            !isErr(kv["F_INPUT_READ"])
        }
        add("K08", "/sys/class/thermal 可读", "K", "P2", kv["F_THERMAL_TYPE"] ?: "") {
            !isErr(kv["F_THERMAL_TYPE"])
        }
        add("K09", "uname() 暴露宿主内核与主机名", "K", "P0", kv["N_UNAME"] ?: "") {
            val u = kv["N_UNAME"] ?: ""
            !isErr(u) && Regex("_[0-9a-f]{8}-[0-9a-f]{4}").containsMatchIn(u)
        }

        // ---- 身份 / 属性 ----
        add("I01", "fingerprint 版本与 RELEASE 不符", "I", "P1",
            (kv["B_FINGERPRINT"] ?: "") + "  vs RELEASE=" + (kv["B_RELEASE"] ?: "")) {
            kv["B_FP_SELF_CONSISTENT"] == "MISMATCH"
        }
        add("I02", "Build.DISPLAY 带 test-keys 但 TAGS=release-keys", "I", "P1",
            "DISPLAY=" + (kv["B_DISPLAY"] ?: "") + " TAGS=" + (kv["B_TAGS"] ?: "")) {
            (kv["B_DISPLAY"] ?: "").contains("test-keys") && (kv["B_TAGS"] ?: "").contains("release-keys")
        }
        add("I03", "安全补丁晚于构建日期", "I", "P1",
            "patch=" + (kv["G_ro_build_version_security_patch"] ?: "") +
                    " build=" + (kv["G_ro_build_date"] ?: "")) {
            val p = kv["G_ro_build_version_security_patch"] ?: ""
            val b = kv["G_ro_build_date"] ?: ""
            p.length >= 4 && b.length >= 4 && p.substring(0, 4) > b.substring(b.length - 4)
        }
        add("I04", "OTA 指向内网地址", "I", "P0", kv["G_ro_product_ota_host"] ?: "") {
            Regex("(192\\.168\\.|10\\.|172\\.(1[6-9]|2\\d|3[01])\\.|127\\.0\\.0\\.1)")
                .containsMatchIn(kv["G_ro_product_ota_host"] ?: "")
        }
        // #127：命中证据要能让使用者理解（说明读了什么、为什么命中、脱敏边界）
        val vsimKnownKeys = listOf(
            "G_persist_radio_vsim_dbg_imei", "G_persist_radio_vsim_dbg_imsi",
            "G_persist_radio_vsim_dbg_iccid", "G_persist_radio_vsim_msisdn"
        )
        val vsimKnownReadable = vsimKnownKeys.count { k ->
            val v = (kv[k] ?: "").trim()
            v.isNotEmpty() && v != "ABSENT" && !v.startsWith("ERR:")
        }
        add("I05", "虚拟 SIM 属性泄漏（vsim）", "I", "P0",
            "getprop 中 vsim 属性行数=" + (kv["G_VSIM_PROP_COUNT"] ?: "") +
                "；已知键可读 " + vsimKnownReadable + "/4") {
            n(kv["G_VSIM_PROP_COUNT"]) > 0
        }
        val rilImpl = kv["G_gsm_version_ril-impl"] ?: ""
        add("I06", "RIL 实现名自带 vsim", "I", "P0",
            "gsm.version.ril-impl=" + rilImpl +
                (if (rilImpl.lowercase().contains("vsim")) "（值含 vsim）" else "")) {
            (kv["G_gsm_version_ril-impl"] ?: "").lowercase().contains("vsim")
        }
        val vsimImei = (kv["G_persist_radio_vsim_dbg_imei"] ?: "").trim()
        add(
            "I07", "App 可直接读到 vsim IMEI", "I", "P0",
            if (Regex("\\d{14,16}").matches(vsimImei))
                "可读 · " + vsimImei.length + " 位数字（报告统一脱敏，不展示号码）"
            else if (vsimImei.isEmpty()) "不可读（空）"
            // 不可读分支不回显原始值（可能是敏感/金丝雀值）
            else if (vsimImei.startsWith("ERR:")) "不可读（采集受限）"
            else "不可读（值不可用作号码）"
        ) {
            Regex("\\d{14,16}").matches(vsimImei)
        }
        add("I08", "board.platform 与 SOC_MODEL 不属于同一代", "I", "P1",
            "board=" + (kv["G_ro_board_platform"] ?: "") + " SOC_MODEL=" + (kv["B_SOC_MODEL"] ?: "")) { false }
        add("I09", "first_api_level 被改成 34", "I", "P1",
            "first_api_level=" + (kv["G_ro_product_first_api_level"] ?: "") + " SDK=" + (kv["B_SDK"] ?: "")) { false }
        add("I10", "存在名为 fake_sensor 的属性", "I", "P0",
            "persist.sys.fake_sensor=" + (kv["G_persist_sys_fake_sensor"] ?: "")) {
            (kv["G_persist_sys_fake_sensor"] ?: "ABSENT") != "ABSENT"
        }
        add("I11", "display 属性与 framebuffer 分辨率矛盾", "I", "P1",
            (kv["G_persist_sys_display_width"] ?: "") + "x" + (kv["G_persist_sys_display_height"] ?: "") +
                    " vs " + (kv["G_persist_vendor_resolution_main"] ?: "")) {
            val w = kv["G_persist_sys_display_width"] ?: ""
            val h = kv["G_persist_sys_display_height"] ?: ""
            val r = kv["G_persist_vendor_resolution_main"] ?: ""
            w.toIntOrNull() != null && h.toIntOrNull() != null && r.isNotEmpty() &&
                    r.split("@")[0] != "${w}x${h}"
        }

        // ---- 硬件 ----
        // 只对已核实过的 SoC 判定；未知平台返回 INFO，不冒充通用规则
        val socName = socString(kv)
        val socExpect = SOC_CPU_EXPECT.entries.firstOrNull { socName.contains(it.key) }?.value
        add(
            "H01", "CPU 拓扑与宣称 SoC 不符", "H", "P0",
            (kv["F_CPU_PARTS"] ?: "") + " cores=" + (kv["F_CPU_CORES"] ?: "") +
                    " soc=" + (socName.trim().ifEmpty { "?" }),
            infoWhen = { socExpect == null || parts.isEmpty() }
        ) {
            val matched = socExpect!!.any { topo ->
                topo.all { (part, cnt) -> Regex(part).findAll(parts).count() == cnt }
            }
            !matched
        }
        add(
            "H02", "显示设备名为通用中文串", "H", "P2",
            (kv["D_NAME"] ?: "") + "  " + (kv["D_MODE"] ?: "")
        ) {
            listOf("内置屏幕", "内置", "屏幕").any { (kv["D_NAME"] ?: "").contains(it) }
        }
        add("H03", "所有相机分辨率都低于 2MP", "H", "P2",
            "count=" + (kv["CAM_COUNT"] ?: "") + " " + (kv["CAM_IDS"] ?: "")) {
            val px = Regex("px=(\\d+)x").findAll(camIds).map { it.groupValues[1].toInt() }.toList()
            px.isNotEmpty() && px.all { it < 1920 }
        }
        add("H04", "传感器列表存在重复项", "H", "P2",
            "count=" + (kv["SEN_COUNT"] ?: "") + " " + (kv["SEN_LIST"] ?: "")) {
            // 真机会同时列同型号的 Wakeup / Non-wakeup 条目（合法），必须按完整描述符判重
            // 与 score.py _sen_descs 完全同构：去 @vendor、首尾空白、内部空白折叠为单空格
            val descs = senList.split("|").map {
                it.substringBefore("@").trim().split(Regex("\\s+")).joinToString(" ")
            }.filter { it.isNotEmpty() }
            descs.size != descs.toSet().size
        }
        add("H05", "无马达但宣称有指纹/NFC", "H", "P2",
            "hasVibrator=" + (kv["V_HAS_VIBRATOR"] ?: "") +
                    " fingerprint=" + (if ((kv["P_FEATURES"] ?: "").contains("fingerprint=true")) "True" else "False")) {
            (kv["V_HAS_VIBRATOR"] ?: "") == "false" && (kv["P_FEATURES"] ?: "").contains("fingerprint=true")
        }
        add("H06", "厂商私有 feature 泄漏（rockchip=true）", "H", "P2",
            (kv["P_FEATURES"] ?: "").split(" ").firstOrNull { it.contains("rockchip") } ?: "none") {
            (kv["P_FEATURES"] ?: "").split(" ").any { it.contains("rockchip") && it.endsWith("=true") }
        }
        add("H07", "GL 渲染器厂商与 SoC 厂商不一致", "H", "P2",
            (kv["G_RENDERER"] ?: "").ifEmpty { "ERR:null" } + " | SOC=" + (kv["B_SOC_MODEL"] ?: ""),
            infoWhen = {
                val m = (kv["B_SOC_MODEL"] ?: "").trim().lowercase()
                m.isEmpty() || m.startsWith("err") || m in setOf("unknown", "null", "absent")
            }) {
            val r = (kv["G_RENDERER"] ?: "").lowercase()
            val m = (kv["B_SOC_MODEL"] ?: "").lowercase()
            (r.contains("adreno") && !m.contains("qti") && !m.contains("sm")) ||
                    (r.contains("mali") && (m.contains("qti") || m.contains("sm")))
        }
        add("H09", "传感器 vendor 全部相同", "H", "P2",
            "vendors=" + senList.split("|").mapNotNull { it.substringAfterLast("@", "").trim().ifEmpty { null } }
                .toSortedSet().take(4).joinToString(",")) {
            val v = senList.split("|").mapNotNull { it.substringAfterLast("@", "").trim().ifEmpty { null } }
            v.size >= 3 && v.toSet().size == 1
        }

        // ---- 行为 ----
        add("B01", "传感器吞吐/方差不像真实 MEMS", "B", "P2", kv["M_SENSOR_NOISE"] ?: "") {
            val t = kv["M_SENSOR_NOISE"] ?: ""
            val m = Regex("accel_n=(\\d+) accel_std=([0-9.]+)").find(t)
            m != null && (m.groupValues[1].toInt() < 15 || m.groupValues[2].toDouble() < 0.0005)
        }
        add("CAM01", "相机两帧字节相同 / 画面纯色", "B", "P2", kv["CAM_FRAMES"] ?: "") {
            val t = kv["CAM_FRAMES"] ?: ""
            t.contains("identical=true") ||
                    (Regex("lum_std=([0-9.]+)").find(t)?.groupValues?.get(1)?.toDoubleOrNull() ?: 9.0) < 0.01
        }

        // ---- 区域 ----
        add("RG01", "SIM 国家与系统时区不符", "R", "P1",
            "sim=" + (kv["RG_SIM_COUNTRY"] ?: "") + " tz=" + (kv["RG_TZ"] ?: "") +
                    " locale=" + (kv["RG_LOCALE"] ?: "")) {
            !tzOk(kv["RG_SIM_COUNTRY"] ?: "", kv["RG_TZ"] ?: "")
        }
        add("RG02", "语言区域与系统时区不符", "R", "P1",
            "locale=" + (kv["RG_LOCALE_COUNTRY"] ?: "") + "/" + (kv["RG_LOCALE"] ?: "") +
                    " tz=" + (kv["RG_TZ"] ?: "")) { false }

        // ---- 设备证明 ----
        add("ATT01", "KeyStore 证明缺失或非硬件级", "A", "P3", kv["ATT_RESULT"] ?: "") {
            val t = kv["ATT_RESULT"] ?: ""
            t.isNotEmpty() && (t.contains("ext=false") || t.contains("chain=0") || t.contains("chain=1 "))
        }
        add("ATT02", "证明链签发者非可信硬件根", "A", "P3", kv["ATT_RESULT"] ?: "") { false }

        // ---- 系统完整性 ----
        add("SI01", "构建为 test-keys", "S", "P1", "tags=" + (kv["SI_TAGS"] ?: "")) {
            (kv["SI_TAGS"] ?: "").contains("test-keys")
        }
        add("SI02", "本机 Frida 端口开放", "S", "P0",
            "27042=" + (kv["SI_FRIDA_27042"] ?: "") + " 27043=" + (kv["SI_FRIDA_27043"] ?: "")) {
            kv["SI_FRIDA_27042"] == "open" || kv["SI_FRIDA_27043"] == "open"
        }
        add("SI03", "可见 hook / 多开相关包", "S", "P0", kv["SI_HOOK_PKGS"] ?: "") {
            (kv["SI_HOOK_PKGS"] ?: "none") != "none"
        }
        add("SI04", "存在模拟器相关属性", "S", "P0", "emulator_props=" + (kv["SI_EMU_PROPS"] ?: "")) {
            (kv["SI_EMU_PROPS"] ?: "").startsWith("YES")
        }
        add("S02", "su 二进制对 App 可见", "S", "P0",
            "xbin=" + (kv["F_SU_SYSTEM_XBIN"] ?: "") + " bin=" + (kv["F_SU_SYSTEM_BIN"] ?: "")) {
            listOf("F_SU_SYSTEM_XBIN", "F_SU_SYSTEM_BIN", "F_SU_SBIN", "F_SU_SUPERUSER")
                .any { kv[it] == "YES" }
        }
        add("S04", "系统包数量远低于目标机型", "S", "P2",
            "packages=" + (kv["P_PKG_COUNT"] ?: "") + " features=" + (kv["P_FEATURE_COUNT"] ?: "")) {
            n(kv["P_PKG_COUNT"]) in 1..199
        }
        add("S03", "云机控制端 App 可见", "S", "P2", kv["P_HAS_CLOUDPHONE"] ?: "") {
            (kv["P_HAS_CLOUDPHONE"] ?: "no").startsWith("YES")
        }

        // ---- 网络 / 外设 ----
        add("N01", "wlan0 使用容器私网地址", "N", "P2", kv["N_LINK_ADDR"] ?: "") { false }
        add("N02", "蓝牙名是耳机型号", "N", "P2", kv["S_BT_NAME"] ?: "") {
            isHeadphoneName(kv["S_BT_NAME"] ?: "", kv)
        }
        add("N03", "系统包可见 Launcher3（非厂商桌面）", "N", "P2", kv["F_PRIVAPP_LAUNCHER"] ?: "") {
            (kv["F_PRIVAPP_LAUNCHER"] ?: "").lowercase().contains("launcher3")
        }

        // ---- 镜像残留 ----
        add("S01", "NikGapps 刷机痕迹", "S", "P2", "files=" + (kv["F_PERMS_NIKGAPPS"] ?: "")) {
            n(kv["F_PERMS_NIKGAPPS"]) > 0
        }
        add("R01", "Widevine 声称支持但实为不可用", "A", "P3",
            "isCryptoSchemeSupported=" + (kv["R_WIDEVINE"] ?: "") +
                    " / new MediaDrm=" + (kv["R_WV_LEVEL"] ?: "")) { false }

        // 无相机权限时该条不具备判定条件，不应记为 MISS（否则与命令行口径不一致）
        val fixed = items.map {
            if (it.id == "CAM01" && it.detail.startsWith("ERR")) it.copy(verdict = "INFO") else it
        }
        // P0 裁定（方案 A+B）：计分分母固定为规则集定义的计分集，不随采集可用性变化；
        // 采集可用性判据（JudgeKeys.AVAILABILITY）单独展示、不计分。
        val scoredSet = JudgeKeys.SCORED_IDS
        val scored = fixed.filter { it.id in scoredSet }
        val hit = scored.count { it.verdict == "HIT" }
        val scoreExact = if (scored.isEmpty()) 0.0
        else ((scored.size - hit) * 1000.0 / scored.size).let { Math.round(it) / 10.0 }
        val (ratio, evChecks, evTotal) = coverageOf(kv)
        val assessable = evTotal == 0 || ratio >= JudgeKeys.MIN_ASSESSABLE_RATIO
        return Result(fixed, hit, scored.size, fixed.size, scoreExact,
            ratio, evChecks, evTotal, assessable)
    }

    /**
     * 蓝牙名是否为耳机/音频设备（#49，与 score.py is_headphone_name 同语义）。
     *
     * - 明确品类/型号词直接命中
     * - 品牌词命中且不出现在设备自身标识里（避免 Sony Xperia 之类误判）
     * - 采集失败（ERR/空/null）不命中：证据不足不等于耳机
     */
    private fun isHeadphoneName(name: String, kv: Map<String, String>): Boolean {
        val n = name.trim()
        if (n.isEmpty() || n.startsWith("ERR:") ||
            n.lowercase() in setOf("null", "none", "unknown", "n/a")
        ) return false
        val patterns = Regex(
            "wf-|wh-|wi-|airpods|buds|freebuds|enco|tws|pxc|momentum|quietcomfort|" +
                    "soundlink|soundcore|liberty|space a40|charge|flip \\d|boombox|" +
                    "耳机|headphone|earbud|earphone", RegexOption.IGNORE_CASE
        )
        if (patterns.containsMatchIn(n)) return true
        val low = n.lowercase()
        val deviceText = listOf("B_BRAND", "B_MODEL", "B_MANUFACTURER", "B_DEVICE", "B_PRODUCT")
            .joinToString(" ") { kv[it] ?: "" }.lowercase().replace(" ", "")
        val brands = listOf(
            "jbl", "sony", "bose", "sennheiser", "beats", "realme", "soundcore", "anker",
            "edifier", "marshall", "harman", "akg", "audio-technica", "jabra", "plantronics",
            "skullcandy", "1more", "qcy", "haylou", "fiio", "shure", "final", "moondrop",
            "nothing ear", "oneplus buds", "oppo enco", "vivo tws", "huawei freebuds",
            "xiaomi buds", "redmi buds", "lenovo thinkplus", "baseus", "ugreen", "tozo"
        )
        for (brand in brands) {
            if (low.contains(brand)) {
                if (deviceText.contains(brand.replace(" ", ""))) return false
                return true
            }
        }
        return false
    }

    private fun tzOk(country: String, tz: String): Boolean {
        if (country.isBlank() || tz.isBlank()) return true
        return when (country.uppercase()) {
            "CN" -> tz.startsWith("Asia/Shanghai") || tz.startsWith("Asia/Chongqing") ||
                    tz.startsWith("Asia/Urumqi") || tz.startsWith("Asia/Harbin") ||
                    tz.startsWith("Asia/Taipei") || tz.startsWith("Asia/Hong_Kong") ||
                    tz.startsWith("Asia/Macau") || tz.startsWith("PRC")
            "US" -> tz.startsWith("America/") || tz.startsWith("Pacific/Honolulu")
            "GB", "DE", "FR", "IT", "ES", "NL", "PL", "SE" -> tz.startsWith("Europe/")
            "JP", "KR", "SG", "MY", "TH", "VN", "PH", "ID", "IN" -> tz.startsWith("Asia/")
            else -> true
        }
    }

    val CAT_NAME = mapOf(
        "K" to "容器 / 命名空间", "I" to "身份 / 属性", "H" to "硬件档案",
        "B" to "行为层", "R" to "区域一致性", "A" to "设备证明",
        "S" to "系统完整性", "N" to "网络 / 外设"
    )
}
