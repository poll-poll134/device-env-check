import com.dsh.probe.CapabilityResult
import com.dsh.probe.GraphicsCapability

private var fails = 0
private var checksRun = 0
private fun check(n: String, c: Boolean, d: String = "") {
    
    checksRun++
if (c) println("  PASS  $n") else { println("  FAIL  $n  $d"); fails++ }
}
private fun by(rs: List<CapabilityResult>, l: String) = rs.firstOrNull { it.layer == l }

fun main() {
    println("==> 图形能力分层（#88）")
    val ok = mapOf("GPU_EGL" to
        "gl=3.2 egl_init=OK config=OK ctx=OK surface=OK clear=OK px=00ff00ff")
    val r1 = GraphicsCapability.evaluate(ok, 50)
    check("declared=PASS", by(r1, "declared")?.status == "PASS")
    check("callable=PASS", by(r1, "callable")?.status == "PASS")
    check("exercised=PASS（读回绿色）", by(r1, "exercised")?.status == "PASS")
    check("证据含像素值", by(r1, "exercised")?.evidence?.contains("00ff00ff") == true)

    val mismatch = mapOf("GPU_EGL" to
        "gl=3.2 egl_init=OK config=OK ctx=OK surface=OK clear=MISMATCH px=00000000")
    val r2 = GraphicsCapability.evaluate(mismatch)
    check("渲染颜色不符 → exercised=FAIL", by(r2, "exercised")?.status == "FAIL")
    check("渲染颜色不符 reason=render_mismatch",
        by(r2, "exercised")?.reason == "render_mismatch")

    val noCtx = mapOf("GPU_EGL" to "gl=3.2 egl_init=OK config=FAIL")
    val r3 = GraphicsCapability.evaluate(noCtx)
    check("EGL config 失败 → callable=FAIL", by(r3, "callable")?.status == "FAIL")
    check("上下文未建立 → exercised=UNKNOWN", by(r3, "exercised")?.status == "UNKNOWN")

    val unknownGl = mapOf("GPU_EGL" to "gl=? egl_init=OK config=OK ctx=OK clear=OK px=00ff00ff")
    val r6 = GraphicsCapability.evaluate(unknownGl)
    check("GLES 版本不可读 → declared=UNKNOWN(gl_version_unreadable)",
        by(r6, "declared")?.status == "UNKNOWN" &&
            by(r6, "declared")?.reason == "gl_version_unreadable",
        by(r6, "declared").toString())
    check("GLES 版本不可读不影响渲染结论",
        by(r6, "exercised")?.status == "PASS")

    val none = mapOf("GPU_EGL" to "")
    val r4 = GraphicsCapability.evaluate(none)
    check("未采集 → 三层 UNKNOWN", r4.all { it.status == "UNKNOWN" })

    val err = mapOf("GPU_EGL" to "ERR:RuntimeException:boom")
    val r5 = GraphicsCapability.evaluate(err)
    check("采集异常 → UNKNOWN（不冒充失败）", r5.none { it.status == "FAIL" })

    println()
    if (fails > 0) { println("[FAIL] $fails 项"); System.exit(1) }
    println("[PASS] 图形能力分层测试通过（$checksRun 项断言）")
}
