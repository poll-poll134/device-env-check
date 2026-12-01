import com.dsh.probe.CapabilityResult
import com.dsh.probe.CodecAudioCapability

/** codec/audio 能力分层回归（#88 Phase 3） */
private var fails = 0
private var checksRun = 0

private fun check(name: String, cond: Boolean, detail: String = "") {
    
    checksRun++
if (cond) println("  PASS  $name") else { println("  FAIL  $name  $detail"); fails++ }
}

private fun by(rs: List<CapabilityResult>, cap: String, layer: String) =
    rs.firstOrNull { it.capability == cap && it.layer == layer }

fun main() {
    println("==> codec / audio 能力分层（#88 Phase 3）")

    // 1) 正常真机/云机：枚举到、能创建、能配置
    val ok = mapOf(
        "CODEC_AVC_DEC" to "count=3 hw=1 sw=2 create=OK configure=OK",
        "AUDIO_OUT_CAPS" to "outs=4 speaker=1 create=OK"
    )
    val r1 = CodecAudioCapability.evaluate(ok, 120)
    check("codec declared=PASS", by(r1, "codec.avc.decode", "declared")?.status == "PASS")
    check("codec callable=PASS", by(r1, "codec.avc.decode", "callable")?.status == "PASS")
    check("codec exercised=PASS", by(r1, "codec.avc.decode", "exercised")?.status == "PASS")
    check("audio declared=PASS", by(r1, "audio.output", "declared")?.status == "PASS")
    check("audio callable=PASS", by(r1, "audio.output", "callable")?.status == "PASS")

    // 2) 只有软解且创建失败：declared PASS 但 callable FAIL
    val swOnly = mapOf("CODEC_AVC_DEC" to "count=1 hw=0 sw=1 create=ERR:RuntimeException configure=NO")
    val r2 = CodecAudioCapability.evaluate(swOnly)
    check("能枚举但创建失败 → declared=PASS", by(r2, "codec.avc.decode", "declared")?.status == "PASS")
    check("创建失败 → callable=FAIL", by(r2, "codec.avc.decode", "callable")?.status == "FAIL")
    check("创建失败 → exercised=UNKNOWN",
        by(r2, "codec.avc.decode", "exercised")?.status == "UNKNOWN")

    // 3) 无解码器：declared FAIL
    val none = mapOf("CODEC_AVC_DEC" to "count=0 hw=0 sw=0 create=NO configure=NO")
    val r3 = CodecAudioCapability.evaluate(none)
    check("无解码器 → declared=FAIL", by(r3, "codec.avc.decode", "declared")?.status == "FAIL")
    check("无解码器 reason=no_decoder",
        by(r3, "codec.avc.decode", "declared")?.reason == "no_decoder")

    // 4) 能创建但配置失败：exercised FAIL
    val cfgFail = mapOf("CODEC_AVC_DEC" to "count=2 hw=0 sw=2 create=OK configure=ERR:IllegalArgumentException")
    val r4 = CodecAudioCapability.evaluate(cfgFail)
    check("配置失败 → exercised=FAIL", by(r4, "codec.avc.decode", "exercised")?.status == "FAIL")
    check("配置失败 reason=configure_failed",
        by(r4, "codec.avc.decode", "exercised")?.reason == "configure_failed")

    // 5) 音频：无输出设备 → FAIL；能创建 → PASS
    val noOut = mapOf("AUDIO_OUT_CAPS" to "outs=0 speaker=0 create=ERR:UnsupportedOperationException")
    val r5 = CodecAudioCapability.evaluate(noOut)
    check("无输出设备 → declared=FAIL", by(r5, "audio.output", "declared")?.status == "FAIL")
    check("无输出设备 → callable=FAIL", by(r5, "audio.output", "callable")?.status == "FAIL")

    // 6) 未采集 → UNKNOWN(not_collected)
    val empty = emptyMap<String, String>()
    val r6 = CodecAudioCapability.evaluate(empty)
    check("未采集 codec → UNKNOWN", by(r6, "codec.avc.decode", "declared")?.status == "UNKNOWN")
    check("未采集 audio → UNKNOWN", by(r6, "audio.output", "callable")?.status == "UNKNOWN")
    check("未采集 reason=not_collected",
        by(r6, "codec.avc.decode", "declared")?.reason == "not_collected")

    // 7) 枚举异常 → UNKNOWN（不冒充失败）
    val err = mapOf("CODEC_AVC_DEC" to "ERR:RuntimeException", "AUDIO_OUT_CAPS" to "ERR:RuntimeException")
    val r7 = CodecAudioCapability.evaluate(err)
    check("枚举异常 → UNKNOWN", by(r7, "codec.avc.decode", "declared")?.status == "UNKNOWN")
    check("枚举异常不误判 FAIL", r7.none { it.status == "FAIL" }, r7.toString())

    // 8) HEVC/AV1：同一套三层语义（#88 Phase 3 扩展）
    val multi = mapOf(
        "CODEC_AVC_DEC" to "count=4 hw=2 sw=2 create=OK configure=OK",
        "CODEC_HEVC_DEC" to "count=2 hw=1 sw=1 create=OK configure=OK",
        "CODEC_AV1_DEC" to "count=0 hw=0 sw=0 create=NO configure=NO"
    )
    val r8 = CodecAudioCapability.evaluate(multi)
    check("HEVC declared=PASS", by(r8, "codec.hevc.decode", "declared")?.status == "PASS")
    check("HEVC exercised=PASS", by(r8, "codec.hevc.decode", "exercised")?.status == "PASS")
    check("AV1 无解码器 → declared=FAIL(no_decoder)",
        by(r8, "codec.av1.decode", "declared")?.status == "FAIL" &&
            by(r8, "codec.av1.decode", "declared")?.reason == "no_decoder")
    check("AV1 无解码器 → callable=UNKNOWN（不冒充失败）",
        by(r8, "codec.av1.decode", "callable")?.status == "UNKNOWN")
    val hevcOnly = mapOf("CODEC_HEVC_DEC" to "count=1 hw=1 sw=0 create=OK configure=ERR:IllegalArgumentException")
    val r9 = CodecAudioCapability.evaluate(hevcOnly)
    check("HEVC 配置失败 → exercised=FAIL",
        by(r9, "codec.hevc.decode", "exercised")?.status == "FAIL")

    // 9) 编码器：与解码器同一套三层语义（#88 扩展）
    val enc = mapOf(
        "CODEC_AVC_ENC" to "count=2 hw=1 sw=1 create=OK configure=OK",
        "CODEC_HEVC_ENC" to "count=0 hw=0 sw=0 create=NO configure=NO"
    )
    val r10 = CodecAudioCapability.evaluate(enc)
    check("AVC 编码器三层 PASS",
        by(r10, "codec.avc.encode", "declared")?.status == "PASS" &&
            by(r10, "codec.avc.encode", "callable")?.status == "PASS" &&
            by(r10, "codec.avc.encode", "exercised")?.status == "PASS")
    check("无 HEVC 编码器 → declared=FAIL(no_decoder)",
        by(r10, "codec.hevc.encode", "declared")?.status == "FAIL")
    check("编码器状态来自 ENC 键、不受 DEC 键影响",
        by(r10, "codec.avc.encode", "declared")?.evidence?.contains("count=2") == true &&
            by(r10, "codec.avc.encode", "callable")?.evidence?.contains("create=OK") == true,
        by(r10, "codec.avc.encode", "declared")?.evidence ?: "null")

    // 10) audio exercised：播放头推进才算真实回放（#88）
    val playOk = mapOf("AUDIO_OUT_CAPS" to "outs=3 speaker=1 create=OK",
        "AUDIO_PLAY" to "wrote=18000 head=120 head2=240 state=PLAYING")
    val r11 = CodecAudioCapability.evaluate(playOk)
    check("播放头推进 → audio exercised=PASS",
        by(r11, "audio.output", "exercised")?.status == "PASS")
    val playStuck = mapOf("AUDIO_OUT_CAPS" to "outs=3 speaker=1 create=OK",
        "AUDIO_PLAY" to "wrote=18000 head=0 head2=0 state=PLAYING")
    val r12 = CodecAudioCapability.evaluate(playStuck)
    check("创建成功但播放头不动 → exercised=FAIL(no_playback_progress)",
        by(r12, "audio.output", "exercised")?.status == "FAIL" &&
            by(r12, "audio.output", "exercised")?.reason == "no_playback_progress")
    check("能创建 ≠ 能出声（两层结论分离）",
        by(r12, "audio.output", "callable")?.status == "PASS" &&
            by(r12, "audio.output", "exercised")?.status == "FAIL")
    val playMissing = mapOf("AUDIO_OUT_CAPS" to "outs=3 speaker=1 create=OK")
    val r13 = CodecAudioCapability.evaluate(playMissing)
    check("未采集回放数据 → exercised=UNKNOWN(not_collected)",
        by(r13, "audio.output", "exercised")?.status == "UNKNOWN" &&
            by(r13, "audio.output", "exercised")?.reason == "not_collected")

    println()
    if (fails > 0) { println("[FAIL] $fails 项"); System.exit(1) }
    println("[PASS] codec / audio 能力分层测试通过（$checksRun 项断言）")
}
