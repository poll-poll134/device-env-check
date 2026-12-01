package com.dsh.probe

/**
 * Sensitive —— 字段级脱敏，与 Python 侧 mask.py 保持同一份键表与掩码规则。
 * 纯 Kotlin，不依赖 Android，便于在 JVM 上做 canary 测试。
 */
object Sensitive {

    private val KEYS = mapOf(
        "G_persist_radio_vsim_dbg_imei" to "numeric",
        "G_persist_radio_vsim_imei" to "numeric",
        "G_persist_radio_vsim_imsi" to "numeric",
        "G_persist_radio_vsim_iccid" to "numeric",
        "G_persist_radio_vsim_msisdn" to "numeric",
        "G_gsm_sim_operator_numeric" to "numeric",
        "G_ril_serialno" to "numeric",
        "S_ANDROID_ID" to "id",
        "S_SERIAL" to "id",
        "S_BT_ADDRESS" to "mac",
        "N_MAC" to "mac",
        "S_DEVICE_NAME" to "tail",
        "FP_OAID" to "prop",
        "B_SERIAL" to "id"
    )

    private val PATTERNS = listOf(
        "imei", "imsi", "iccid", "msisdn", "meid", "serialno", "serial_no",
        "android_id", "bt_address", "bluetooth_address", "macaddr", "mac_address",
        "oaid", "vaid", "aaid", "serial"
    )

    fun isSensitive(key: String): Boolean {
        if (KEYS.containsKey(key)) return true
        val k = key.lowercase()
        return PATTERNS.any { it in k }
    }

    private fun mask(v: String, head: Int, tail: Int): String {
        if (v.isEmpty()) return v
        if (v.length <= head + tail) return "*".repeat(maxOf(1, v.length))
        return v.take(head) + "*".repeat(v.length - head - tail) + v.takeLast(tail)
    }

    fun maskValue(key: String, value: String): String {
        if (!isSensitive(key) || value.isEmpty()) return value
        return when (KEYS[key] ?: "numeric") {
            "prop" -> maskProp(value)
            "mac" -> mask(value, 5, 2)
            "id" -> mask(value, 4, 2)
            "tail" -> mask(value, 2, 0)
            // numeric：替换为等长全 9 占位（与 mask.py 一致），保留"可读 + 长度"语义
            else -> if (Regex("""\d{6,}""").matches(value)) "9".repeat(value.length)
            else mask(value, 4, 2)
        }
    }

    /** 形如 "[persist.oaid]: [abc123]" 只打码方括号内的载荷 */
    private fun maskProp(value: String): String {
        val m = Regex("""^(.*\[)([^\]]+)(\]\s*)$""").matchEntire(value)
            ?: return mask(value, 4, 2)
        return m.groupValues[1] + mask(m.groupValues[2], 4, 2) + m.groupValues[3]
    }

    fun maskKv(kv: Map<String, String>): Map<String, String> =
        kv.mapValues { (k, v) -> maskValue(k, v) }

    fun maskText(text: String): String = text.lines().joinToString("\n") { line ->
        val i = line.indexOf('=')
        if (i <= 0) line else line.substring(0, i) + "=" + maskValue(line.substring(0, i).trim(), line.substring(i + 1))
    }
}
