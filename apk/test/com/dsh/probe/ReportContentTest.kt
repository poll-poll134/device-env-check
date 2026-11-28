package com.dsh.probe

/**
 * App 侧交付包内容测试（纯 JVM，无 Android 依赖）
 *
 * ReportContent / Sensitive 此前只有设备端验证：一旦脱敏或字段格式回退，
 * 只能靠"打一次包人眼看"才发现。这里把关键契约锁在 JVM 测试里。
 */
private var fails = 0

private fun check(name: String, cond: Boolean, detail: String = "") {
    if (cond) {
        println("  PASS  $name")
    } else {
        println("  FAIL  $name  $detail")
        fails++
    }
}

fun main() {
    val kv = mapOf(
        "B_MODEL" to "SM-A5360",
        "B_BRAND" to "samsung",
        "B_RELEASE" to "14",
        "B_SDK" to "34",
        "PROBE_VERSION" to "1.5.0",
        "G_persist_radio_vsim_dbg_imei" to "***REMOVED***",
        "S_ANDROID_ID" to "0123456789abcdef"
    )
    val r = Scorer.Result(items = emptyList(), hit = 2, scored = 3, collected = 5, score = 33)
    val files = ReportContent.buildFiles(kv, r)

    check("交付包为三个文件", files.keys.toList() == listOf("01-report.md", "02-raw-data.txt", "03-summary.txt"),
          files.keys.toString())

    val report = files["01-report.md"]!!
    check("报告含检测对象与相对指数", report.contains("SM-A5360") && report.contains("相对指数"), report.take(120))

    val raw = files["02-raw-data.txt"]!!
    check("原始数据已脱敏（不含完整 IMEI）", !raw.contains("***REMOVED***"), raw.lines().firstOrNull { it.contains("imei") } ?: "")
    check("原始数据已脱敏（不含完整 ANDROID_ID）", !raw.contains("0123456789abcdef"), "")

    val summary = files["03-summary.txt"]!!
    check("摘要含 model/score/hit/scored",
          summary.contains("model=SM-A5360") && summary.contains("score=33")
                  && summary.contains("hit=2") && summary.contains("scored=3"), summary)

    println()
    if (fails > 0) {
        println("[FAIL] $fails 项")
        kotlin.system.exitProcess(1)
    }
    println("[PASS] App 交付包内容测试通过")
}
