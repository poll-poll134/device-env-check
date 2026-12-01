package com.dsh.probe

/**
 * 编解码与音频输出能力（#88 Phase 3 试点）。
 *
 * 复用现有采集：`CODEC_AVC_DEC`（枚举/创建/配置三步）、`AUDIO_OUT_CAPS`（输出设备枚举/创建 AudioTrack）。
 * 两者都不需要运行时权限（录音才需要 RECORD_AUDIO，本项只用输出侧）。
 *
 * 分层语义与 sensor/camera 一致：
 * - declared：系统枚举到该能力
 * - callable：能实例化对象
 * - exercised：完成一次真实配置（codec configure / AudioTrack 初始化）
 */
object CodecAudioCapability {

    private fun field(raw: String, key: String): String? =
        raw.split(" ").firstOrNull { it.startsWith("$key=") }?.substringAfter("=")

    fun evaluate(kv: Map<String, String>, elapsedMs: Long = -1L): List<CapabilityResult> {
        val out = ArrayList<CapabilityResult>()
        out += codec(kv, elapsedMs, "CODEC_AVC_DEC", "codec.avc.decode")
        out += codec(kv, elapsedMs, "CODEC_HEVC_DEC", "codec.hevc.decode")
        out += codec(kv, elapsedMs, "CODEC_AV1_DEC", "codec.av1.decode")
        out += codec(kv, elapsedMs, "CODEC_AVC_ENC", "codec.avc.encode")
        out += codec(kv, elapsedMs, "CODEC_HEVC_ENC", "codec.hevc.encode")
        out += audio(kv, elapsedMs)
        return out
    }

    private fun codec(kv: Map<String, String>, elapsedMs: Long,
                      key: String, cap: String): List<CapabilityResult> {
        val raw = (kv[key] ?: "").trim()
        if (raw.isEmpty()) {
            return listOf(
                CapabilityResult(cap, CapabilityResult.DECLARED, CapabilityResult.UNKNOWN,
                    reason = "not_collected"),
                CapabilityResult(cap, CapabilityResult.CALLABLE, CapabilityResult.UNKNOWN,
                    reason = "not_collected"),
                CapabilityResult(cap, CapabilityResult.EXERCISED, CapabilityResult.UNKNOWN,
                    reason = "not_collected")
            )
        }
        if (raw.startsWith("ERR:")) {
            return listOf(
                CapabilityResult(cap, CapabilityResult.DECLARED, CapabilityResult.UNKNOWN,
                    evidence = raw.take(80), reason = "enumeration_error"),
                CapabilityResult(cap, CapabilityResult.CALLABLE, CapabilityResult.UNKNOWN,
                    evidence = raw.take(80), reason = "enumeration_error"),
                CapabilityResult(cap, CapabilityResult.EXERCISED, CapabilityResult.UNKNOWN,
                    reason = "enumeration_error")
            )
        }
        val count = field(raw, "count")?.toIntOrNull()
        val create = field(raw, "create") ?: "NO"
        val configure = field(raw, "configure") ?: "NO"
        val declared = when {
            count == null -> CapabilityResult.UNKNOWN
            count > 0 -> CapabilityResult.PASS
            else -> CapabilityResult.FAIL
        }
        val callable = when {
            create == "OK" -> CapabilityResult.PASS
            create.startsWith("ERR:") -> CapabilityResult.FAIL
            count != null && count > 0 -> CapabilityResult.FAIL
            else -> CapabilityResult.UNKNOWN
        }
        val exercised = when {
            configure == "OK" -> CapabilityResult.PASS
            configure.startsWith("ERR:") -> CapabilityResult.FAIL
            callable == CapabilityResult.PASS -> CapabilityResult.FAIL
            else -> CapabilityResult.UNKNOWN
        }
        return listOf(
            CapabilityResult(cap, CapabilityResult.DECLARED, declared,
                evidence = raw.take(100),
                reason = if (declared == CapabilityResult.FAIL) "no_decoder" else ""),
            CapabilityResult(cap, CapabilityResult.CALLABLE, callable,
                evidence = "create=$create",
                reason = if (callable == CapabilityResult.FAIL) "create_failed" else ""),
            CapabilityResult(cap, CapabilityResult.EXERCISED, exercised,
                evidence = "configure=$configure",
                reason = if (exercised == CapabilityResult.FAIL) "configure_failed" else "",
                elapsedMs = elapsedMs)
        )
    }

    private fun audio(kv: Map<String, String>, elapsedMs: Long): List<CapabilityResult> {
        val out = ArrayList<CapabilityResult>()
        val raw = (kv["AUDIO_OUT_CAPS"] ?: "").trim()
        if (raw.isEmpty()) {
            return listOf(
                CapabilityResult("audio.output", CapabilityResult.DECLARED, CapabilityResult.UNKNOWN,
                    reason = "not_collected"),
                CapabilityResult("audio.output", CapabilityResult.CALLABLE, CapabilityResult.UNKNOWN,
                    reason = "not_collected"),
                CapabilityResult("audio.output", CapabilityResult.EXERCISED, CapabilityResult.UNKNOWN,
                    reason = "not_collected")
            )
        }
        if (raw.startsWith("ERR:")) {
            return listOf(
                CapabilityResult("audio.output", CapabilityResult.DECLARED, CapabilityResult.UNKNOWN,
                    evidence = raw.take(80), reason = "enumeration_error"),
                CapabilityResult("audio.output", CapabilityResult.CALLABLE, CapabilityResult.UNKNOWN,
                    evidence = raw.take(80), reason = "enumeration_error"),
                CapabilityResult("audio.output", CapabilityResult.EXERCISED, CapabilityResult.UNKNOWN,
                    reason = "enumeration_error")
            )
        }
        val outs = field(raw, "outs")?.toIntOrNull()
        val speaker = field(raw, "speaker")?.toIntOrNull()
        val create = field(raw, "create") ?: "NO"
        val declared = when {
            outs == null -> CapabilityResult.UNKNOWN
            outs > 0 -> CapabilityResult.PASS
            else -> CapabilityResult.FAIL
        }
        val callable = when {
            create == "OK" -> CapabilityResult.PASS
            create.startsWith("ERR:") -> CapabilityResult.FAIL
            outs != null && outs > 0 -> CapabilityResult.FAIL
            else -> CapabilityResult.UNKNOWN
        }
        out += CapabilityResult("audio.output", CapabilityResult.DECLARED, declared,
            evidence = "outs=$outs speaker=$speaker",
            reason = if (declared == CapabilityResult.FAIL) "no_output_device" else "")
        out += CapabilityResult("audio.output", CapabilityResult.CALLABLE, callable,
            evidence = "create=$create",
            reason = if (callable == CapabilityResult.FAIL) "track_init_failed" else "",
            elapsedMs = elapsedMs)

        // exercised：写入静音样本后播放头是否推进（真实回放，非仅创建成功）
        val play = (kv["AUDIO_PLAY"] ?: "").trim()
        val head2 = field(play, "head2")?.toIntOrNull()
        val wrote = field(play, "wrote")?.toIntOrNull()
        val exercised = when {
            play.isEmpty() -> CapabilityResult.UNKNOWN
            play.startsWith("ERR:") -> CapabilityResult.FAIL
            play == "state=UNINITIALIZED" -> CapabilityResult.FAIL
            head2 == null -> CapabilityResult.UNKNOWN
            head2 > 0 -> CapabilityResult.PASS
            wrote != null && wrote <= 0 -> CapabilityResult.FAIL
            else -> CapabilityResult.FAIL
        }
        out += CapabilityResult("audio.output", CapabilityResult.EXERCISED, exercised,
            evidence = "AUDIO_PLAY=" + play.take(80),
            reason = when {
                play.isEmpty() -> "not_collected"
                exercised == CapabilityResult.FAIL -> "no_playback_progress"
                exercised == CapabilityResult.UNKNOWN -> "playback_unknown"
                else -> ""
            },
            elapsedMs = elapsedMs)
        return out
    }
}
