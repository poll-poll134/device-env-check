package com.dsh.probe

import java.io.File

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


    // ---- B1/B2：设备画像 / 身份一致性 / 数据质量 ----
    fun loadFixture(path: String): Map<String, String>? {
        val f = File(path)
        if (!f.exists()) return null
        val kv = LinkedHashMap<String, String>()
        f.readLines().forEach { line ->
            val i = line.indexOf('=')
            if (i > 0) kv[line.substring(0, i)] = line.substring(i + 1)
        }
        return kv
    }

    val redmi = loadFixture("tests/fixtures/probe-cloud-redmi.txt")
    if (redmi != null) {
        val c = Consistency.identity(redmi)
        check("Redmi 身份冲突 = android_release + display_resolution",
              c.conflicts.map { it.fact }.toSet() == setOf("android_release", "display_resolution"),
              c.conflicts.toString())
        check("Redmi 事实数 16", c.facts.size == 16, c.facts.size.toString())
        val rr = Scorer.score(redmi)
        val rep = ReportContent.render(redmi, rr)
        check("报告含 B1/B2 三段",
              rep.contains("设备画像（观察事实）") && rep.contains("身份多来源一致性（不计分）")
                      && rep.contains("数据质量"), rep.take(200))
        check("报告列出 Redmi 冲突", rep.contains("android_release") && rep.contains("冲突"), "")
        check("报告画像含 probe_version", rep.contains("probe_version"), "")
    } else {
        println("  SKIP  仓库内缺少 Redmi 样本（仅运行合成用例）")
    }
    val pja = loadFixture("tests/fixtures/probe-real-pja110.txt")
    if (pja != null) {
        val c = Consistency.identity(pja)
        check("真机样本身份零冲突", c.conflict == 0, c.conflicts.toString())
    }

    // 合成用例：品牌冲突 / 平台别名 / release_sdk / 掩码不可用
    val synth = mapOf(
        "B_BRAND" to "Redmi",
        "B_FINGERPRINT" to "Xiaomi/prod/dev:14/ID/INC:user/release-keys",
        "B_SOC_MODEL" to "SM8550", "G_ro_board_platform" to "kalama",
        "B_RELEASE" to "14", "B_SDK" to "33",
        "S_DEVICE_NAME" to "CanaryPhoneXYZ",
        "PROBE_SELINUX" to "ERR:SecurityException:x",
        "PROBE_VERSION" to BuildInfo.PROBE_VERSION
    )
    val sc = Consistency.identity(synth)
    check("品牌冲突被检出", sc.conflicts.any { it.fact == "brand" }, sc.conflicts.toString())
    check("SM8550 ↔ kalama 别名判一致", sc.facts.first { it.fact == "soc_platform" }.conclusion == "consistent")
    check("release_sdk 14↔33 冲突", sc.conflicts.any { it.fact == "release_sdk" }, "")
    check("掩码值不可用于比较（device_name insufficient）",
          sc.facts.first { it.fact == "device_name" }.conclusion == "insufficient")
    val prof = Consistency.deviceProfile(synth)
    check("缺失字段 → NOT_COLLECTED", prof["identity"]!!["model"]!!.status == "NOT_COLLECTED")
    check("SecurityException → DENIED", prof["runtime"]!!["selinux"]!!.status == "DENIED")
    check("collector 版本/规则/指纹齐备",
          prof["collector"]!!["probe_version"]!!.value == BuildInfo.PROBE_VERSION
                  && prof["collector"]!!["ruleset"]!!.value == BuildInfo.RULESET_VERSION)


    // ---- v1.6.1：首页只呈现确认结论 ----
    val redmiCons = Consistency.identity(redmi ?: emptyMap())
    val headline = UiSummary.conflictHeadline(redmiCons)
    check("有冲突时首页显示冲突摘要", headline != null && headline.contains("android_release"), headline ?: "null")
    check("冲突摘要不含证据不足/采集数字", headline != null && !headline.contains("证据不足") && !headline.contains("采集"), headline ?: "null")
    val cleanCons = Consistency.identity(mapOf(
        "B_MODEL" to "OnePlus PJA110", "B_BRAND" to "OnePlus",
        "S_DEVICE_NAME" to "OnePlus PJA110", "B_RELEASE" to "16", "B_SDK" to "36"))
    check("无冲突时首页不显示身份行", UiSummary.conflictHeadline(cleanCons) == null, "")

    println()
    if (fails > 0) {
        println("[FAIL] $fails 项")
        kotlin.system.exitProcess(1)
    }
    println("[PASS] App 交付包内容测试通过")
}
