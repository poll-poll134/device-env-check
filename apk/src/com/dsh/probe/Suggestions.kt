package com.dsh.probe

/**
 * 修复建议（remediation）——与 Python 侧 `redblue_doc.META` 的建议列同源。
 *
 * 背景：v1.6.0 重构导出报告时漏掉了「修复建议」数据，导致交付包只剩判定、
 * 没有可行动的整改建议（#77 附带问题）。这里把建议与优先级补齐，并保持：
 * - 只给通用整改方向，不含任何真实设备标识
 * - 与 CLI 报告（report_doc.py 第 5、8 节）内容一致，便于双实现对齐
 */
object Suggestions {

    /** ID -> (优先级, 修复建议) */
    private val FIX: Map<String, Pair<String, String>> = mapOf(
        "K01" to ("P0" to "容器内 bind 一份过滤后的 mounts 副本"),
        "K02" to ("P0" to "容器内重挂纯 cgroup2，或 bind 一份 Android 布局的 cgroup"),
        "K03" to ("P1" to "去掉 time namespace 的 boottime 偏移，让容器时钟与宿主一致"),
        "K09" to ("P0" to "在 libc 层 hook uname 无效（可被原生绕过），需内核侧处理或接受该泄漏"),
        "I01" to ("P1" to "fingerprint / release / sdk / incremental 一次性按机型档案生成"),
        "I02" to ("P1" to "Build.DISPLAY 用干净的 build.id，不要拼 test-keys"),
        "I03" to ("P1" to "补丁日期回退到与 build.date 同月"),
        "I04" to ("P0" to "直接删除该属性（原厂机型没有这个 key）"),
        "I05" to ("P0" to "属性名与值全部改名（如 persist.vendor.radio.dbg.*）+ SELinux 限权"),
        "I06" to ("P0" to "改为与目标平台匹配的 RIL 实现名"),
        "I07" to ("P0" to "与 I05 同批处理，属性必须不可读"),
        "I08" to ("P1" to "统一机型档案，board.platform 与 SOC_MODEL 必须同源"),
        "I10" to ("P0" to "删除或改名"),
        "I11" to ("P1" to "统一显示链路属性"),
        "H01" to ("P0" to "用 lxcfs 或 bind 把 cpuinfo 伪造成目标 SoC 的 2+6 布局"),
        "H02" to ("P2" to "按 locale 资源化，不要硬编码中文"),
        "H03" to ("P2" to "按目标机型 BOM 补齐 camera id 与 characteristics"),
        "H04" to ("P2" to "按 BOM 裁剪，去掉重复项"),
        "H05" to ("P2" to "要么补马达实现，要么去掉 fingerprint/nfc 声明"),
        "H06" to ("P2" to "删除该 feature XML 或改名"),
        "H09" to ("P2" to "按真实传感器列表逐项填充 vendor（如 Bosch/ST/QTI），不要全填同一个"),
        "R01" to ("P3" to "结构性：需 Google Widevine 授权与设备证书，云机基本拿不到"),
        "B01" to ("P2" to "给合成传感器注入符合物理模型的噪声与采样率"),
        "RG01" to ("P1" to "配置云机时统一 SIM、时区、语言"),
        "RG02" to ("P1" to "同上"),
        "ATT01" to ("P3" to "接入真实 TEE 或接受该维度不可用"),
        "ATT02" to ("P3" to "同上"),
        "SI01" to ("P1" to "使用 release-keys 构建"),
        "SI02" to ("P0" to "关闭调试端口"),
        "SI03" to ("P0" to "移除相关包"),
        "SI04" to ("P0" to "清理相关属性"),
        "CAM01" to ("P2" to "接入真实采集链路，或注入逐帧变化的图像"),
        "N01" to ("P2" to "改用 macvlan / 物理直通，让 wlan0 拿到真实段地址"),
        "N02" to ("P2" to "改机时重置蓝牙名"),
        "N03" to ("P2" to "换装目标机型桌面，移除 Launcher3"),
        "S01" to ("P2" to "把 GMS 集成进产品分区并改名"),
        "S04" to ("P2" to "按 BOM 补齐系统应用")
    )

    /** 未登记建议时的兜底文案：不给空列，也不假装有具体方案 */
    const val FALLBACK = "按该项命中的字段核对机型档案与容器配置"

    fun fixOf(id: String): String = FIX[id]?.second ?: FALLBACK

    fun priorityOf(id: String): String = FIX[id]?.first ?: "P2"

    fun has(id: String): Boolean = FIX.containsKey(id)
}
