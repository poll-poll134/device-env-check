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

    private fun field(raw: String, key: String): String? =
        raw.split(" ").firstOrNull { it.startsWith("$key=") }?.substringAfter("=")

    private fun num(raw: String, key: String): Int? = field(raw, key)?.toIntOrNull()

    fun evaluate(kv: Map<String, String>, elapsedMs: Long = -1L): List<CapabilityResult> {
        val raw = (kv["M_SENSOR_NOISE"] ?: "").trim()
        val results = ArrayList<CapabilityResult>()

        // declared / discoverable：来自传感器列表（无需权限）
        val senList = kv["SEN_LIST"] ?: ""
        val hasAccel = senList.contains("Accelerometer", ignoreCase = true) ||
                raw.contains("regA=") || raw.contains("accel_n=")
        val hasGyro = senList.contains("Gyroscope", ignoreCase = true) ||
                raw.contains("regG=") || raw.contains("gyro_n=")
        for ((cap, present) in listOf("sensor.accel" to hasAccel, "sensor.gyro" to hasGyro)) {
            results += CapabilityResult(
                cap, CapabilityResult.DECLARED,
                if (present) CapabilityResult.PASS else CapabilityResult.NOT_APPLICABLE,
                evidence = if (present) "sensor 列表含该类型" else "sensor 列表无该类型"
            )
        }

        if (raw.isEmpty() || raw.startsWith("ERR:no-sensor") || raw == "no-sensor") {
            val reason = if (raw.isEmpty()) "not_collected" else "no_sensor"
            for (cap in listOf("sensor.accel", "sensor.gyro")) {
                results += CapabilityResult(cap, CapabilityResult.CALLABLE, CapabilityResult.UNKNOWN,
                    reason = reason)
                results += CapabilityResult(cap, CapabilityResult.EXERCISED, CapabilityResult.UNKNOWN,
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
            }
            return results
        }

        // callable：registerListener 是否返回 true
        val regA = field(raw, "regA")?.toBooleanStrictOrNull()
        val regG = field(raw, "regG")?.toBooleanStrictOrNull()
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
        }
        return results
    }
}
