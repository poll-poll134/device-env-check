import com.dsh.probe.CameraCapability
import com.dsh.probe.CapabilityResult

/** 相机能力分层回归（#88 Phase 2） */
private var fails = 0
private var checksRun = 0

private fun check(name: String, cond: Boolean, detail: String = "") {
    
    checksRun++
if (cond) println("  PASS  $name") else { println("  FAIL  $name  $detail"); fails++ }
}

private fun by(rs: List<CapabilityResult>, layer: String) = rs.firstOrNull { it.layer == layer }

fun main() {
    println("==> 相机能力分层（#88 Phase 2）")

    // 1) 真实真机样本（授权轮）：两帧不同 → PASS
    val real = mapOf(
        "CAM_COUNT" to "2",
        "CAM_IDS" to "0:face=1,flash=true,px=4096x3072,fl=5.59 1:face=0,flash=false,px=4608x3456,fl=3.23",
        "CAM_FRAMES" to "frames=2 identical=false bytes=512899/513981 lum_std=0.50"
    )
    val r1 = CameraCapability.evaluate(real, 3200)
    check("declared=PASS", by(r1, "declared")?.status == "PASS")
    check("discoverable=PASS", by(r1, "discoverable")?.status == "PASS")
    check("callable=PASS", by(r1, "callable")?.status == "PASS")
    check("exercised=PASS", by(r1, "exercised")?.status == "PASS")
    check("evidence 含帧数与字节", by(r1, "exercised")?.evidence?.contains("bytes=512899/513981") == true)
    check("elapsedMs 透传", by(r1, "exercised")?.elapsedMs == 3200L)

    // 2) 零权限轮：SecurityException → NOT_RUN(permission_denied)，不是 FAIL
    val denied = mapOf("CAM_COUNT" to "2", "CAM_IDS" to "0:face=1", "CAM_FRAMES" to
        "ERR:SecurityException:validateClientPermissionsLocked:1605: Caller cannot open camera")
    val r2 = CameraCapability.evaluate(denied)
    check("零权限 callable=NOT_RUN", by(r2, "callable")?.status == "NOT_RUN")
    check("零权限 reason=permission_denied", by(r2, "callable")?.reason == "permission_denied")
    check("零权限 exercised=NOT_RUN", by(r2, "exercised")?.status == "NOT_RUN")
    check("零权限不算 FAIL",
        r2.none { it.status == "FAIL" }, r2.toString())
    check("零权限仍可声明能力 declared=PASS", by(r2, "declared")?.status == "PASS")

    // 3) 云机假相机：两帧相同 → 仍 PASS（能力可用），差异由判据层解释
    val fake = mapOf("CAM_COUNT" to "2", "CAM_IDS" to "0:face=1 px=1280x720",
        "CAM_FRAMES" to "frames=2 identical=true bytes=399768/399768 lum_std=0.00")
    val r3 = CameraCapability.evaluate(fake)
    check("假相机 exercised=PASS（能力可用）", by(r3, "exercised")?.status == "PASS")
    check("假相机证据保留 identical=true",
        by(r3, "exercised")?.evidence?.contains("identical=true") == true)

    // 4) 无相机 → NOT_APPLICABLE
    val none = mapOf("CAM_COUNT" to "0", "CAM_IDS" to "no-camera", "CAM_FRAMES" to "no-camera")
    val r4 = CameraCapability.evaluate(none)
    check("无相机 declared=FAIL(no_camera)", by(r4, "declared")?.status == "FAIL")
    check("无相机 exercised=NOT_APPLICABLE", by(r4, "exercised")?.status == "NOT_APPLICABLE")
    check("无相机不冒充足证据不足", by(r4, "exercised")?.status != "UNKNOWN")

    // 5) 打开失败 → FAIL(open_failed)，exercised=UNKNOWN
    val timeout = mapOf("CAM_COUNT" to "1", "CAM_IDS" to "0", "CAM_FRAMES" to "open-timeout")
    val r5 = CameraCapability.evaluate(timeout)
    check("打开超时 callable=FAIL", by(r5, "callable")?.status == "FAIL")
    check("打开超时 exercised=UNKNOWN", by(r5, "exercised")?.status == "UNKNOWN")

    // 6) 未采集 → UNKNOWN(not_collected)
    val missing = mapOf("CAM_COUNT" to "2", "CAM_IDS" to "0:face=1")
    val r6 = CameraCapability.evaluate(missing)
    check("未采集 exercised=UNKNOWN", by(r6, "exercised")?.status == "UNKNOWN")
    check("未采集 reason=not_collected", by(r6, "exercised")?.reason == "not_collected")

    // 7) sustained（多帧连拍，#88）
    val burstOk = mapOf("CAM_COUNT" to "2", "CAM_IDS" to "0:face=1",
        "CAM_FRAMES" to "frames=2 bytes=100/120 identical=false lum_std=1.0",
        "CAM_BURST" to "n=5 span_ms=2000 avg_gap_ms=500 identical_pairs=4/4 bytes=100-120 lum_std=0.5-1.2")
    val r7 = CameraCapability.evaluate(burstOk)
    check("持续出帧 → sustained=PASS", by(r7, "sustained")?.status == "PASS")
    val burstShort = mapOf("CAM_COUNT" to "1", "CAM_IDS" to "0", "CAM_FRAMES" to "frames=2 bytes=1/2",
        "CAM_BURST" to "n=2 span_ms=400 avg_gap_ms=400 identical_pairs=0/1 bytes=1-2 lum_std=1.0-1.0")
    val r8 = CameraCapability.evaluate(burstShort)
    check("帧数不足 → sustained=UNKNOWN", by(r8, "sustained")?.status == "UNKNOWN")
    check("帧数不足 reason=burst_insufficient", by(r8, "sustained")?.reason == "burst_insufficient")
    val burstDenied = mapOf("CAM_COUNT" to "1", "CAM_IDS" to "0",
        "CAM_FRAMES" to "ERR:SecurityException:x", "CAM_BURST" to "ERR:SecurityException:y")
    val r9 = CameraCapability.evaluate(burstDenied)
    check("无权限 → sustained=NOT_RUN", by(r9, "sustained")?.status == "NOT_RUN")
    check("无权限 sustained reason=permission_denied", by(r9, "sustained")?.reason == "permission_denied")
    val burstMissing = mapOf("CAM_COUNT" to "1", "CAM_IDS" to "0", "CAM_FRAMES" to "frames=2 bytes=1/2")
    val r10 = CameraCapability.evaluate(burstMissing)
    check("没有连拍数据 → sustained=UNKNOWN(not_collected)",
        by(r10, "sustained")?.status == "UNKNOWN" && by(r10, "sustained")?.reason == "not_collected")
    val burstFail = mapOf("CAM_COUNT" to "1", "CAM_IDS" to "0", "CAM_FRAMES" to "frames=2 bytes=1/2",
        "CAM_BURST" to "open-timeout")
    val r11 = CameraCapability.evaluate(burstFail)
    check("连拍打开失败 → sustained=FAIL", by(r11, "sustained")?.status == "FAIL")

    // 8) sustained 独立于 CAM_FRAMES（Codex P2）
    val framesEmpty = mapOf("CAM_COUNT" to "1", "CAM_IDS" to "0",
        "CAM_BURST" to "n=5 span_ms=2000 avg_gap_ms=500 identical_pairs=4/4 bytes=1-2 lum_std=1.0-1.0")
    val r12 = CameraCapability.evaluate(framesEmpty)
    check("CAM_FRAMES 缺失时仍输出 sustained",
        by(r12, "sustained")?.status == "PASS", r12.map { "${it.layer}=${it.status}" }.toString())
    val noCam = mapOf("CAM_COUNT" to "0", "CAM_IDS" to "no-camera",
        "CAM_FRAMES" to "no-camera", "CAM_BURST" to "no-camera")
    val r13 = CameraCapability.evaluate(noCam)
    check("无相机时 sustained=NOT_APPLICABLE",
        by(r13, "sustained")?.status == "NOT_APPLICABLE", by(r13, "sustained").toString())
    val zeroFrames = mapOf("CAM_COUNT" to "1", "CAM_IDS" to "0", "CAM_FRAMES" to "frames=2 bytes=1/2",
        "CAM_BURST" to "n=0 span_ms=0 avg_gap_ms=0 identical_pairs=0/0 bytes=- lum_std=n/a-n/a")
    val r14 = CameraCapability.evaluate(zeroFrames)
    check("连拍 0 帧 → sustained=FAIL", by(r14, "sustained")?.status == "FAIL")
    check("连拍 0 帧 reason=burst_failed", by(r14, "sustained")?.reason == "burst_failed")

    println()
    if (fails > 0) { println("[FAIL] $fails 项"); System.exit(1) }
    println("[PASS] 相机能力分层测试通过（$checksRun 项断言）")
}
