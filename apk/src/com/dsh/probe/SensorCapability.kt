package com.dsh.probe

/**
 * 传感器能力验证（#88 Phase 1 试点）。
 *
 * 输入是现有采集结果 `M_SENSOR_NOISE`（零权限、固定 2s 采样，不新增采集动作），
 * 输出 declared / callable / exercised 三层结论；真正执行层复用 ProbeLifecycle 的超时语义。
 *
 * `M_SENSOR_NOISE` 现有格式：
 *   regA=true regG=true accel_n=4 accel_std=0.000226,... gyro_n=5 gyro_std=...
 * 空传感器或错误时为 no-sensor / ERR:...
 *
 * 不改变判据：B01 仍按原逻辑判定，能力结果只做独立呈现。
 */
object SensorCapability {

    /** sustained 层门槛：实测采样率达到请求速率（≈50Hz）的一半即视为持续可用 */
    const val SUSTAINED_MIN_HZ = 25.0

    private fun field(raw: String, key: String): String? =
        raw.split(" ").firstOrNull { it.startsWith("$key=") }?.substringAfter("=")

    private fun num(raw: String, key: String): Int? = field(raw, key)?.toIntOrNull()

    fun evaluate(kv: Map<String, String>, elapsedMs: Long = -1L): List<CapabilityResult> {
        val raw = (kv["M_SENSOR_NOISE"] ?: "").trim()
        val results = ArrayList<CapabilityResult>()

        // declared / discoverable：优先用传感器列表；无列表时用注册结果兜底（Codex P2）
        val senList = kv["SEN_LIST"] ?: ""
        val regA = field(raw, "regA")?.toBooleanStrictOrNull()
        val regG = field(raw, "regG")?.toBooleanStrictOrNull()

        val explicitlyNone = raw == "no-sensor" || raw.startsWith("ERR:no-sensor")
        fun declaredOf(cap: String, keyword: String, reg: Boolean?, regName: String): CapabilityResult {
            val inList = senList.contains(keyword, ignoreCase = true)
            val status: String
            val evidence: String
            when {
                inList -> { status = CapabilityResult.PASS; evidence = "sensor 列表含该类型" }
                senList.isNotBlank() -> {
                    status = CapabilityResult.NOT_APPLICABLE; evidence = "sensor 列表无该类型"
                }
                reg == true -> { status = CapabilityResult.PASS; evidence = "$regName=true（列表缺失，按注册结果兜底）" }
                explicitlyNone -> { status = CapabilityResult.NOT_APPLICABLE; evidence = "系统无该传感器" }
                reg == false -> { status = CapabilityResult.FAIL; evidence = "$regName=false" }
                else -> { status = CapabilityResult.UNKNOWN; evidence = "无传感器列表与注册结果" }
            }
            return CapabilityResult(cap, CapabilityResult.DECLARED, status, evidence = evidence,
                reason = if (status == CapabilityResult.FAIL) "sensor_absent" else "")
        }
        results += declaredOf("sensor.accel", "Accelerometer", regA, "regA")
        results += declaredOf("sensor.gyro", "Gyroscope", regG, "regG")

        if (raw.isEmpty() || raw.startsWith("ERR:no-sensor") || raw == "no-sensor") {
            val reason = if (raw.isEmpty()) "not_collected" else "no_sensor"
            for (cap in listOf("sensor.accel", "sensor.gyro")) {
                results += CapabilityResult(cap, CapabilityResult.CALLABLE, CapabilityResult.UNKNOWN,
                    reason = reason)
                results += CapabilityResult(cap, CapabilityResult.EXERCISED, CapabilityResult.UNKNOWN,
                    reason = reason)
                results += CapabilityResult(cap, CapabilityResult.SUSTAINED, CapabilityResult.UNKNOWN,
                    reason = reason)
            }
            return results
        }
        if (raw.startsWith("ERR:")) {
            for (cap in listOf("sensor.accel", "sensor.gyro")) {
                results += CapabilityResult(cap, CapabilityResult.CALLABLE, CapabilityResult.FAIL,
                    evidence = raw.take(80), reason = "collection_error")
                results += CapabilityResult(cap, CapabilityResult.EXERCISED, CapabilityResult.UNKNOWN,
                    reason = "collection_error")
                results += CapabilityResult(cap, CapabilityResult.SUSTAINED, CapabilityResult.UNKNOWN,
                    reason = "collection_error")
            }
            return results
        }

        // callable：registerListener 是否返回 true（regA/regG 已在上面解析）
        results += CapabilityResult("sensor.accel", CapabilityResult.CALLABLE,
            when (regA) {
                true -> CapabilityResult.PASS
                false -> CapabilityResult.FAIL
                null -> CapabilityResult.UNKNOWN
            },
            evidence = "regA=${regA ?: "unknown"}", reason = if (regA == false) "register_failed" else "")
        results += CapabilityResult("sensor.gyro", CapabilityResult.CALLABLE,
            when (regG) {
                true -> CapabilityResult.PASS
                false -> CapabilityResult.FAIL
                null -> CapabilityResult.UNKNOWN
            },
            evidence = "regG=${regG ?: "unknown"}", reason = if (regG == false) "register_failed" else "")

        // exercised：采样数与噪声是否有实际数据
        for ((cap, nKey, stdKey) in listOf(
            Triple("sensor.accel", "accel_n", "accel_std"),
            Triple("sensor.gyro", "gyro_n", "gyro_std")
        )) {
            val n = num(raw, nKey) ?: 0
            val std = field(raw, stdKey) ?: "n/a"
            val status = when {
                n >= 3 && std != "n/a" -> CapabilityResult.PASS
                n == 0 -> CapabilityResult.FAIL
                else -> CapabilityResult.UNKNOWN
            }
            results += CapabilityResult(
                cap, CapabilityResult.EXERCISED, status,
                evidence = "$nKey=$n $stdKey=$std",
                reason = when (status) {
                    CapabilityResult.FAIL -> "no_samples"
                    CapabilityResult.UNKNOWN -> "samples_insufficient"
                    else -> ""
                },
                elapsedMs = elapsedMs
            )

            // sustained：实测采样率是否达到请求速率的一半（请求 20ms ≈ 50Hz）
            val hzKey = if (cap == "sensor.accel") "accel_hz" else "gyro_hz"
            val hz = field(raw, hzKey)?.toDoubleOrNull()
            val sustained = when {
                hz == null -> CapabilityResult.UNKNOWN
                hz >= SUSTAINED_MIN_HZ -> CapabilityResult.PASS
                hz <= 0.0 -> CapabilityResult.FAIL
                else -> CapabilityResult.UNKNOWN   // 有数据但速率偏低：不下结论为不可用
            }
            results += CapabilityResult(
                cap, CapabilityResult.SUSTAINED, sustained,
                evidence = "$hzKey=" + (field(raw, hzKey) ?: "n/a") + "（请求 ≈50Hz）",
                reason = when (sustained) {
                    CapabilityResult.UNKNOWN -> if (hz == null) "rate_not_collected" else "rate_below_requested"
                    CapabilityResult.FAIL -> "no_callback_rate"
                    else -> ""
                },
                elapsedMs = elapsedMs
            )
        }
        return results
    }
}
