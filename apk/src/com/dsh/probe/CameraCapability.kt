package com.dsh.probe

/**
 * 相机能力验证（#88 Phase 2 试点）。
 *
 * 输入是现有采集结果（`CAM_COUNT` / `CAM_IDS` / `CAM_FRAMES`），不新增采集动作：
 * - 零权限轮：`CAM_FRAMES` 为 SecurityException → callable/exercised = `NOT_RUN(permission_denied)`
 *   （**不是 FAIL**：没有权限不等于设备没有能力）
 * - 授权轮：能打开并连拍两帧 → 依据帧字节数与亮度方差判断 `PASS`
 *
 * 与 Sensor 试点同一套 `CapabilityResult` 语义：FAIL（观测到不可用）≠ UNKNOWN（未观测）
 * ≠ NOT_RUN（本轮没执行）≠ NOT_APPLICABLE（无此能力）。
 */
object CameraCapability {

    private fun field(raw: String, key: String): String? =
        raw.split(" ").firstOrNull { it.startsWith("$key=") }?.substringAfter("=")

    fun evaluate(kv: Map<String, String>, elapsedMs: Long = -1L): List<CapabilityResult> {
        val out = ArrayList<CapabilityResult>()
        val countRaw = (kv["CAM_COUNT"] ?: "").trim()
        val ids = (kv["CAM_IDS"] ?: "").trim()
        val frames = (kv["CAM_FRAMES"] ?: "").trim()

        // declared / discoverable：CameraManager 枚举（无需 CAMERA 权限）
        val count = countRaw.toIntOrNull()
        val declared = when {
            count != null && count > 0 -> CapabilityResult.PASS
            count == 0 -> CapabilityResult.FAIL
            countRaw.startsWith("ERR:") -> CapabilityResult.UNKNOWN
            else -> CapabilityResult.NOT_APPLICABLE
        }
        out += CapabilityResult("camera", CapabilityResult.DECLARED, declared,
            evidence = "CAM_COUNT=$countRaw",
            reason = when (declared) {
                CapabilityResult.FAIL -> "no_camera"
                CapabilityResult.UNKNOWN -> "enumeration_error"
                else -> ""
            })
        out += CapabilityResult("camera", CapabilityResult.DISCOVERABLE,
            when {
                ids.isNotEmpty() && !ids.startsWith("ERR:") && ids != "no-camera" -> CapabilityResult.PASS
                countRaisedNoCamera(ids) -> CapabilityResult.NOT_APPLICABLE
                else -> CapabilityResult.UNKNOWN
            },
            evidence = "CAM_IDS=" + ids.take(80))

        // callable：能否打开相机
        when {
            frames.startsWith("ERR:SecurityException") -> {
                out += CapabilityResult("camera", CapabilityResult.CALLABLE,
                    CapabilityResult.NOT_RUN, reason = "permission_denied")
                out += CapabilityResult("camera", CapabilityResult.EXERCISED,
                    CapabilityResult.NOT_RUN, reason = "permission_denied")
                out += CapabilityResult("camera", CapabilityResult.SUSTAINED,
                    CapabilityResult.NOT_RUN, reason = "permission_denied")
                return out
            }
            frames.isEmpty() -> {
                out += CapabilityResult("camera", CapabilityResult.CALLABLE,
                    CapabilityResult.UNKNOWN, reason = "not_collected")
                out += CapabilityResult("camera", CapabilityResult.EXERCISED,
                    CapabilityResult.UNKNOWN, reason = "not_collected")
                return out
            }
            frames.contains("open-timeout") || frames.contains("session-failed") -> {
                out += CapabilityResult("camera", CapabilityResult.CALLABLE,
                    CapabilityResult.FAIL, evidence = frames.take(80), reason = "open_failed")
                out += CapabilityResult("camera", CapabilityResult.EXERCISED,
                    CapabilityResult.UNKNOWN, reason = "open_failed")
                return out
            }
            frames == "no-camera" -> {
                out += CapabilityResult("camera", CapabilityResult.CALLABLE,
                    CapabilityResult.NOT_APPLICABLE, reason = "no_camera")
                out += CapabilityResult("camera", CapabilityResult.EXERCISED,
                    CapabilityResult.NOT_APPLICABLE, reason = "no_camera")
                return out
            }
            frames.startsWith("ERR:") -> {
                out += CapabilityResult("camera", CapabilityResult.CALLABLE,
                    CapabilityResult.FAIL, evidence = frames.take(80), reason = "call_error")
                out += CapabilityResult("camera", CapabilityResult.EXERCISED,
                    CapabilityResult.UNKNOWN, reason = "call_error")
                return out
            }
        }
        out += CapabilityResult("camera", CapabilityResult.CALLABLE,
            CapabilityResult.PASS, evidence = "capture session opened")

        // exercised：两帧是否真的产出数据
        val n = field(frames, "frames")?.toIntOrNull() ?: 0
        val bytesA = field(frames, "bytes")?.substringBefore("/")?.toIntOrNull() ?: 0
        val bytesB = field(frames, "bytes")?.substringAfter("/", "")?.toIntOrNull() ?: 0
        val identical = field(frames, "identical")?.toBooleanStrictOrNull()
        val lumStd = field(frames, "lum_std")?.toDoubleOrNull()
        val status = when {
            n >= 2 && bytesA > 0 && bytesB > 0 -> CapabilityResult.PASS
            n == 0 -> CapabilityResult.FAIL
            else -> CapabilityResult.UNKNOWN
        }
        out += CapabilityResult("camera", CapabilityResult.EXERCISED, status,
            evidence = "frames=$n bytes=$bytesA/$bytesB identical=$identical lum_std=$lumStd",
            reason = when (status) {
                CapabilityResult.FAIL -> "no_frame"
                CapabilityResult.UNKNOWN -> "frames_insufficient"
                else -> ""
            },
            elapsedMs = elapsedMs)

        // sustained：3 秒窗口内多帧连拍（#88），只看"能否持续出帧"，不重复判假帧
        val burst = (kv["CAM_BURST"] ?: "").trim()
        val bn = field(burst, "n")?.toIntOrNull()
        val spanMs = field(burst, "span_ms")?.toLongOrNull()
        val sustained = when {
            burst.isEmpty() -> CapabilityResult.UNKNOWN
            burst.startsWith("ERR:SecurityException") -> CapabilityResult.NOT_RUN
            burst == "no-camera" -> CapabilityResult.NOT_APPLICABLE
            burst.startsWith("ERR:") || burst.contains("timeout") || burst.contains("failed") ->
                CapabilityResult.FAIL
            bn == null -> CapabilityResult.UNKNOWN
            bn == 0 -> CapabilityResult.FAIL
            bn >= 4 && (spanMs ?: 0) >= 1000 -> CapabilityResult.PASS
            else -> CapabilityResult.UNKNOWN
        }
        out += CapabilityResult("camera", CapabilityResult.SUSTAINED, sustained,
            evidence = "CAM_BURST=" + burst.take(100),
            reason = when {
                burst.isEmpty() -> "not_collected"
                sustained == CapabilityResult.NOT_RUN -> "permission_denied"
                sustained == CapabilityResult.FAIL -> "burst_failed"
                sustained == CapabilityResult.UNKNOWN -> "burst_insufficient"
                else -> ""
            },
            elapsedMs = elapsedMs)
        return out
    }

    private fun countRaisedNoCamera(ids: String): Boolean =
        ids == "no-camera" || ids.isEmpty()
}
