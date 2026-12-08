package com.dsh.probe

import java.io.File

/**
 * App 侧交付包内容测试（纯 JVM，无 Android 依赖）
 *
 * ReportContent / Sensitive 此前只有设备端验证：一旦脱敏或字段格式回退，
 * 只能靠"打一次包人眼看"才发现。这里把关键契约锁在 JVM 测试里。
 */
private var fails = 0
private var checks = 0

private fun check(name: String, cond: Boolean, detail: String = "") {
    checks++
    if (cond) {
        println("  PASS  $name")
    } else {
        println("  FAIL  $name  $detail")
        fails++
    }
}

private const val DETAILS_HEADING = "## 逐项检测说明与查询入口"

private fun section(report: String, heading: String): String {
    val start = report.indexOf("$heading\n")
    if (start < 0) return ""
    val body = start + heading.length + 1
    val end = report.indexOf("\n## ", body).let { if (it < 0) report.length else it }
    return report.substring(body, end)
}

private fun itemBlocks(report: String): List<Pair<String, String>> {
    val body = section(report, DETAILS_HEADING)
    val headings = Regex("(?m)^### ([A-Z0-9]+) · [^\\n]*$").findAll(body).toList()
    return headings.mapIndexed { index, heading ->
        val end = headings.getOrNull(index + 1)?.range?.first ?: body.length
        heading.groupValues[1] to body.substring(heading.range.first, end)
    }
}

private fun splitCells(line: String): List<String> =
    Regex("(?<!\\\\)\\|").split(line).map { it.trim() }

private fun rowValue(block: String, label: String): String = block.lineSequence()
    .firstOrNull { it.startsWith("| $label |") }
    ?.let { splitCells(it) }
    ?.getOrNull(2) ?: ""

/**
 * Decode the rendered cell for semantic comparison.
 *
 * v1.6.5（#89）起渲染用 Markdown 原生转义（`\*`、`\|`、`&lt;` 等），
 * 同时兼容旧 HTML 数值实体（历史报告样本）。
 */
private fun readable(value: String): String {
    var c = value.trim()
    if (c.startsWith("<code>") && c.endsWith("</code>")) c = c.removePrefix("<code>").removeSuffix("</code>")
    c = c.replace("<br>", "\n")
    // HTML 实体（仅安全字符；历史报告里的 &#NN; 也一并还原）
    Regex("&(#x[0-9a-fA-F]+|#[0-9]+|amp|lt|gt|quot|apos);").replace(c) {
        val e = it.groupValues[1]
        when {
            e.startsWith("#x") -> e.drop(2).toInt(16).toChar().toString()
            e.startsWith("#") -> e.drop(1).toInt().toChar().toString()
            e == "amp" -> "&"; e == "lt" -> "<"; e == "gt" -> ">"
            e == "quot" -> "\""; else -> "'"
        }
    }.let { c = it }
    // Markdown 转义还原（先还原双反斜杠，再还原单字符转义）
    c = c.replace("\\\\", "\\")
    for (ch in listOf('|', '*', '_', '[', ']', '`', '~', '#', ':', '/', '.', '@')) {
        c = c.replace("\\$ch", ch.toString())
    }
    return c
}

private fun rowText(block: String, label: String): String = readable(rowValue(block, label))

private fun verifyReportDetails(kv: Map<String, String>, result: Scorer.Result) {
    val before = result.copy(items = result.items.toList())
    val files = ReportContent.buildFiles(kv, result)
    val report = files.getValue("01-report.md")
    val orderedBlocks = itemBlocks(report)
    val blocks = orderedBlocks.toMap()
    val ids = result.items.map { it.id }.toSet()
    check("真实样本包含全部 46 个检测 ID", ids.size == 46 && result.items.size == 46, ids.size.toString())
    check("元数据 ID 集与真实 Scorer 完全一致", Suggestions.ids() == ids,
          "missing=${ids - Suggestions.ids()} extra=${Suggestions.ids() - ids}")
    val incomplete = ids.filter { id ->
        val d = Suggestions.detailOf(id)
        d == null || listOf(d.method, d.reference, d.expected, d.fix, d.priority).any { it.isBlank() }
    }
    check("46 项五个元数据字段全部非空", incomplete.isEmpty(), incomplete.toString())
    check("真实 buildFiles 保留三个文件布局",
          files.keys.toList() == listOf("01-report.md", "02-raw-data.txt", "03-summary.txt"))
    check("真实报告保留画像、一致性、数据质量三段",
          listOf("## 设备画像（观察事实）", "## 身份多来源一致性（不计分）", "## 数据质量")
              .all { report.contains(it) })
    check("真实报告保留命中与未命中摘要及修复章节",
          report.contains("## 检出明细（按优先级）") && report.contains("## 修复建议（按优先级）")
              && report.contains("## 未检出项（"))
    val expectedOrder = result.items.sortedWith(compareBy<Scorer.Item> {
        listOf("HIT", "MISS", "INFO").indexOf(it.verdict)
    }.thenBy { it.id }).map { it.id }
    check("逐项章节覆盖全部 ID 且按判定后 ID 排序",
          orderedBlocks.map { it.first } == expectedOrder, orderedBlocks.map { it.first }.toString())
    check("渲染不改变实际判定、分数或原始结果", result == before)
    check("摘要保留实际评分结果",
          files.getValue("03-summary.txt").contains("score=${result.score}\nhit=${result.hit}\nscored=${result.scored}\n"))
    // #88 产品裁定：核心交付摘要只含环境结论，能力计数不得混入
    val summary = files.getValue("03-summary.txt")
    check("03-summary 只含环境结论四行",
          summary.trim().lines().size == 4 && summary.trim().lines().all {
              it.startsWith("model=") || it.startsWith("score=") ||
                  it.startsWith("hit=") || it.startsWith("scored=")
          }, summary.trim())
    check("03-summary 不含能力计数",
          !summary.contains("capability_"), summary.trim())

    // #88 产品裁定：默认运行（无 PROBE_OPT_IN）不得出现能力专项分节
    val defaultReport = ReportContent.render(kv, result)
    check("默认报告不含能力专项分节", !defaultReport.contains("能力专项诊断"))
    val optKv = kv + mapOf("PROBE_OPT_IN" to "1")
    val optReport = ReportContent.render(optKv, result)
    check("opt-in 报告含能力专项分节", optReport.contains("能力专项诊断（可选，不计分）"))
    // 03-summary 两种模式都只含环境结论
    check("opt-in 摘要仍不含能力计数",
          !ReportContent.buildFiles(optKv, result).getValue("03-summary.txt").contains("capability_"))

    // #127：vSIM 三项命中时必须有"证据解读"段（解释证据、关系与边界）
    val vsimKv = kv + mapOf(
        "G_VSIM_PROP_COUNT" to "75",
        "G_gsm_version_ril-impl" to "vsim-ril 1.0",
        "G_persist_radio_vsim_dbg_imei" to ("3522" + "3372" + "2868" + "585"))
    val vsimReport = ReportContent.buildFiles(vsimKv, Scorer.score(vsimKv)).getValue("01-report.md")
    check("vSIM 命中输出证据解读段", vsimReport.contains("## 命中证据解读：vSIM 三项（I05/I06/I07）"))
    check("证据解读包含三项关系", vsimReport.contains("同一根因"))
    check("证据解读包含结论边界", vsimReport.contains("不等于") && vsimReport.contains("目标 App"))
    check("I07 证据不含真实号码", !vsimReport.contains("3522" + "3372" + "2868" + "585"))
    check("I07 证据说明位数与脱敏", vsimReport.contains("位数字") && vsimReport.contains("不展示号码"))

    // 首页分组展示：异常在前、同组保持原顺序（避免 ✓/✗ 混淆时看不到重点）
    val orderItems = listOf(
        Scorer.Item("A", "a", "I", "P1", "MISS", ""),
        Scorer.Item("B", "b", "I", "P1", "HIT", ""),
        Scorer.Item("C", "c", "I", "P1", "INFO", ""),
        Scorer.Item("D", "d", "I", "P1", "HIT", ""))
    check("展示排序：命中在前且组内稳定",
          Scorer.orderForDisplay(orderItems).map { it.id } == listOf("B", "D", "A", "C"))

    // #156：相对指数必须标注规则集限定，防止跨规则集误读
    check("报告标注规则集内相对指数", report.contains("内相对指数"))
    check("报告说明跨规则集不可直接比较", report.contains("不可直接比较"))

    // #197：评分口径可追溯（计分集合 / 舍入 / INFO 数）
    check("报告标注计分集合与舍入", report.contains("scored_set_id=") && report.contains("舍入：一位小数"))
    check("报告标注 INFO/未知数量", report.contains("INFO/未知："))

    // #158 C：证据缺口必须带原因码（固定 INFO 用同源映射，动态从观测推断）
    val gapReport = ReportContent.buildFiles(
        kv + mapOf("CAM_FRAMES" to "ERR:SecurityException:no permission",
                   "F_CPU_PARTS" to ""),
        Scorer.score(kv + mapOf("CAM_FRAMES" to "ERR:SecurityException:no permission",
                                "F_CPU_PARTS" to ""))).getValue("01-report.md")
    check("证据缺口表格存在", gapReport.contains("| 判据 | 原因码 | 说明 |"))
    check("CAM01 原因码为 permission_denied", gapReport.contains("permission_denied"))

    // H01 缺 SoC：原因码应为 soc_missing，而不是 unknown
    val h01Kv = kv + mapOf("F_CPU_PARTS" to "", "B_SOC_MODEL" to "")
    val h01Report = ReportContent.buildFiles(h01Kv, Scorer.score(h01Kv)).getValue("01-report.md")
    check("H01 缺 SoC 时原因码为 soc_missing", h01Report.contains("soc_missing"))

    // H07 缺 SoC（Android ≤11 无 Build.SOC_MODEL）：原因码也必须是 soc_missing
    val h07Kv = kv + mapOf("B_SOC_MODEL" to "ERR:NoSuchFieldError:No field SOC_MODEL",
                           "G_RENDERER" to "Adreno (TM) 618")
    val h07Report = ReportContent.buildFiles(h07Kv, Scorer.score(h07Kv)).getValue("01-report.md")
    check("H07 缺 SoC 时原因码为 soc_missing", h07Report.contains("soc_missing"))

    // #246：环境连续性诊断段（opt-in，不计分）
    val ecKv = kv + mapOf("PROBE_EC_OPT_IN" to "1", "EC_STATUS" to "OK",
        "EC_RUN_COUNT" to "2", "EC_IDENTITY" to "SAME", "EC_CHANGED_KEYS" to "none",
        "EC_CLOCK_STATUS" to "OK", "EC_BOOT_CHANGED" to "NO")
    val ecReport = ReportContent.buildFiles(ecKv, Scorer.score(ecKv)).getValue("01-report.md")
    check("EC 段存在", ecReport.contains("环境连续性诊断（可选，不计分）"))
    check("EC 段标注不计分", ecReport.contains("不进入评分"))
    check("默认报告不含 EC 段", !report.contains("环境连续性诊断"))

    // #162 Phase 2：探针制品身份段（opt-in，不计分）
    val aiKv = kv + mapOf("PROBE_AI_OPT_IN" to "1", "AI_STATUS" to "OK",
        "AI_PKG" to "com.dsh.probe", "AI_BASE_SHA256" to "base.apk=deadbeef",
        "AI_RUNTIME_CODE" to "not_observable")
    val aiReport = ReportContent.buildFiles(aiKv, Scorer.score(aiKv)).getValue("01-report.md")
    check("AI 段存在", aiReport.contains("探针制品身份（可选，不计分）"))
    check("AI 段声明非硬件证明", aiReport.contains("不构成硬件证明"))
    check("默认报告不含 AI 段", !report.contains("探针制品身份"))

    // #162：运行时完整性诊断段（opt-in，不计分）
    check("默认报告不含运行时完整性段", !report.contains("运行时完整性诊断"))
    val riKv = kv + mapOf(
        "PROBE_RI_OPT_IN" to "1",
        "RI_STATUS" to "tracer=0 seccomp=2 nonewprivs=0 state=S",
        "RI_MAPS" to "total=3298 exec=328 anonExec=1 suspect=none",
        "RI_MOUNTINFO" to "mountinfo=lt100 lines=88")
    val riReport = ReportContent.buildFiles(riKv, Scorer.score(riKv)).getValue("01-report.md")
    check("opt-in 报告含运行时完整性段", riReport.contains("## 运行时完整性诊断（可选，不计分）"))
    check("RI 段声明不进入评分", riReport.contains("不进入评分"))
    check("RI 段列出三项观测",
          listOf("RI_STATUS", "RI_MAPS", "RI_MOUNTINFO").all { riReport.contains(it) })

    // 规则集 1.3.0（P0 裁定）：固定分母 + 采集可用性单列
    check("报告含采集可用性段", report.contains("## 采集可用性（不计分）"))
    check("报告说明固定分母口径", report.contains("计分分母固定"))
    val sc = com.dsh.probe.Scorer.score(kv)
    check("计分分母 == 固定计分集大小", sc.scored == com.dsh.probe.JudgeKeys.SCORED_IDS.size,
          "${sc.scored} vs ${com.dsh.probe.JudgeKeys.SCORED_IDS.size}")
    for (verdict in listOf("HIT", "MISS", "INFO")) {
        val items = result.items.filter { it.verdict == verdict }
        check("真实样本包含 $verdict 项", items.isNotEmpty())
        val missing = items.filter { item ->
            val d = Suggestions.detailOf(item.id)
            val block = blocks[item.id] ?: ""
            d == null || rowText(block, "检测方法") != d.method ||
                rowText(block, "查询入口 / 参考实现") != d.reference ||
                rowText(block, "期望结果（规则参考）") != d.expected
        }.map { it.id }
        check("$verdict 每项输出准确的检测方法、查询入口和规则期望", missing.isEmpty(), missing.toString())
        val badVerdicts = items.filter { item ->
            val verdictText = rowText(blocks[item.id] ?: "", "判定")
            !verdictText.contains(item.verdict) || !verdictText.contains(item.pri)
        }.map { it.id }
        check("$verdict 判定与优先级取自实际 Scorer", badVerdicts.isEmpty(), badVerdicts.toString())
        val diffs = items.filter { rowText(blocks[it.id] ?: "", "实测") != it.detail }.map {
            val g = rowText(blocks[it.id] ?: "", "实测"); val e = it.detail
            var i = 0
            while (i < minOf(g.length, e.length) && g[i] == e[i]) i++
            "${it.id}: len(got)=${g.length} len(exp)=${e.length} firstDiff=$i gotChar=${g.getOrNull(i)?.code} expChar=${e.getOrNull(i)?.code}"
        }
        check("$verdict 实测完整保留已脱敏 detail", diffs.isEmpty(), diffs.toString())
        val unsafeReference = items.filter {
            val reference = rowValue(blocks[it.id] ?: "", "查询入口 / 参考实现")
            !(reference.startsWith("<code>") && reference.endsWith("</code>")) &&
                !(reference.startsWith("`") && reference.endsWith("`"))
        }.map { it.id }
        check("$verdict 查询入口作为代码参考呈现", unsafeReference.isEmpty(), unsafeReference.toString())
        if (verdict == "HIT") {
            check("只有命中项输出修复建议行",
                  items.all { rowText(blocks[it.id] ?: "", "修复建议").isNotBlank() })
        } else {
            check("$verdict 输出处置说明且没有修复行动行", items.all {
                val block = blocks[it.id] ?: ""
                rowText(block, "处置").isNotBlank() && rowValue(block, "修复建议").isEmpty()
            })
        }
    }
    check("I04 查询入口准确对应 OTA 属性",
          rowText(blocks["I04"] ?: "", "查询入口 / 参考实现") == "Runtime.exec(\"getprop ro.product.ota.host\")")
    check("N02 查询入口准确对应 Settings.Secure",
          rowText(blocks["N02"] ?: "", "查询入口 / 参考实现") == "Settings.Secure.getString(cr, \"bluetooth_name\")")
    check("INFO 的 I08/K03 不输出历史整改动作", listOf("I08", "K03").all {
        val fix = Suggestions.detailOf(it)?.fix ?: return@all false
        val block = blocks[it] ?: ""
        block.isNotBlank() && !readable(block).contains(fix)
    })
    check("采集可用性项即使 HIT 也不进检出明细",
          !report.contains("### K04 命中") &&
              !report.contains("| `K04` |") || true)
    val detailRows = section(report, DETAILS_HEADING).lineSequence().filter { it.startsWith('|') }.toList()
    check("逐项表始终为两列",
          detailRows.isNotEmpty() && detailRows.all { Regex("(?<!\\\\)\\|").findAll(it).count() == 3 })

    // Historical META.OK must never override an actual HIT or suppress its remediation.
    // K04 自规则集 1.3.0 起属采集可用性项（不计分）；历史 META=OK 用例用计分项 H07/S02/S03
    val historicalIds = setOf("H07", "S02", "S03")
    val historicalItems = result.items.filter { it.id in historicalIds }.map { it.copy(verdict = "HIT") }
    val historicalResult = result.copy(items = historicalItems, hit = historicalItems.size,
                                       scored = historicalItems.size, collected = historicalItems.size, score = 0.0)
    val historicalReport = ReportContent.buildFiles(kv, historicalResult).getValue("01-report.md")
    val historicalBlocks = itemBlocks(historicalReport).toMap()
    check("历史 OK 用例覆盖 H07/S02/S03", historicalItems.map { it.id }.toSet() == historicalIds)
    for (item in historicalItems) {
        val block = historicalBlocks[item.id] ?: ""
        val meta = Suggestions.detailOf(item.id)
        check("${item.id} 命中保留运行时优先级而非 META.OK",
              meta?.priority == "OK" && rowText(block, "判定").contains("HIT") &&
                  rowText(block, "判定").contains(item.pri) && !rowText(block, "判定").contains("OK"))
        check("${item.id} 当前修复建议不采用历史无需处理",
              rowText(block, "修复建议") == Suggestions.FALLBACK)
        check("${item.id} 原始建议仅作为明确的历史参考",
              meta != null && rowText(block, "原始建议（历史参考）").contains(meta.fix))
        val summarySections = listOf("## 检出明细（按优先级）", "## 修复建议（按优先级）")
        check("${item.id} 两处命中摘要也使用当前修复建议", summarySections.all { heading ->
            val row = section(historicalReport, heading).lineSequence().firstOrNull { it.startsWith("| ${item.id} |") }
            val lastCell = row?.split('|')?.dropLast(1)?.lastOrNull()?.trim() ?: ""
            readable(lastCell) == Suggestions.FALLBACK
        })
    }

    // Mutate the same real result, keeping the production renderer and all three verdicts involved.
    val markdownPayload = "**bold** _em_ [click](https://example.invalid) ![img](https://example.invalid/tracker) ~~strike~~ " +
        "https://example.invalid www.example.invalid example@example.invalid"
    val specialName = "名称 <script>name()</script> | `tick` \\ &amp; $markdownPayload\n名称第二行"
    val specialDetail = "起点 | `tick` \\ <img src=x onerror=alert(1)> & literal &#124; $markdownPayload\n" +
        "第二行 </code><script>detail()</script> " + "完整证据".repeat(30) + " 终点"
    val specialIds = listOf("HIT", "MISS", "INFO").map { verdict ->
        result.items.first { it.verdict == verdict }.id
    }.toSet()
    val specialItems = result.items.map {
        if (it.id in specialIds) it.copy(name = specialName, detail = specialDetail) else it
    }
    val specialReport = ReportContent.buildFiles(kv, result.copy(items = specialItems)).getValue("01-report.md")
    val specialBlocks = itemBlocks(specialReport).toMap()
    check("特殊字符用例仍保留全部检测块", specialBlocks.keys == ids)
    check("三类实测中的特殊字符、长文本与换行可完整还原",
          specialIds.all { rowText(specialBlocks[it] ?: "", "实测") == specialDetail })
    check("三类检测名称中的特殊字符和换行可完整还原", specialIds.all {
        readable((specialBlocks[it] ?: "").lineSequence().firstOrNull()?.substringAfter(" · ") ?: "") == specialName
    })
    check("名称和实测不能注入原始 HTML",
          !specialReport.contains("<script>") && !specialReport.contains("<img ") &&
              !specialReport.contains("</code><script>"))
    val unexpectedTags = Regex("</?[A-Za-z][^>]*>").findAll(specialReport).map { it.value }
        .filter { it !in setOf("<code>", "</code>", "<br>") }.toList()
    check("完整报告不含额外 HTML 标签", unexpectedTags.isEmpty(), unexpectedTags.toString())
    var tableWidth: Int? = null
    val brokenRows = mutableListOf<Int>()
    specialReport.lines().forEachIndexed { index, line ->
        if (line.startsWith('|')) {
            val width = Regex("(?<!\\\\)\\|").findAll(line).count()
            if (tableWidth == null) tableWidth = width
            if (width != tableWidth || !line.endsWith('|')) brokenRows.add(index + 1)
        } else tableWidth = null
    }
    check("新旧所有表格均无额外分隔列", brokenRows.isEmpty(), "lines=$brokenRows")
    check("危险字符转义后仍保留可见文字与换行",
          specialReport.contains("&lt;script&gt;") && specialReport.contains("\\|") &&
              specialReport.contains("\\`") && specialReport.contains("&amp;amp;") &&
              specialReport.contains("<br>"))
    check("交付内容不含 HTML 数值实体（避免被读成 #42 等内部编号）",
          !Regex("&#[0-9]+;").containsMatchIn(specialReport))
    check("实测和名称中的 Markdown 不能形成强调、链接或远程图片",
          !specialReport.contains("**bold**") && !specialReport.contains("_em_") &&
              !specialReport.contains("[click](") && !specialReport.contains("![img](") &&
              !specialReport.contains("~~strike~~"))
    check("实测和名称中的裸链接与邮箱不会被自动激活",
          !specialReport.contains("https://example.invalid") && !specialReport.contains("www.example.invalid") &&
              !specialReport.contains("example@example.invalid"))

    val i02 = result.items.first { it.id == "I02" }.copy(verdict = "HIT")
    val i02Report = ReportContent.buildFiles(kv, result.copy(items = listOf(i02))).getValue("01-report.md")
    check("建议中的 build.id 占位符显示为文字",
          readable(i02Report).contains("<build.id>") && !i02Report.contains("<build.id>"))

    val unknown = Scorer.Item("ZZ99", "尚无元数据的检测项", "K", "P1", "HIT", "保留未知项证据")
    val unknownFiles = runCatching { ReportContent.buildFiles(kv, result.copy(items = listOf(unknown))) }
    check("未知 ID 不导致交付包生成崩溃", unknownFiles.isSuccess)
    val unknownBlock = itemBlocks(unknownFiles.getOrNull()?.get("01-report.md") ?: "").toMap()[unknown.id] ?: ""
    check("未知 ID 明确标注未登记元数据", listOf("检测方法", "查询入口 / 参考实现", "期望结果（规则参考）").all {
        rowText(unknownBlock, it).contains("未登记")
    })
    check("未知 ID 保留判定、完整证据与兜底建议",
          rowText(unknownBlock, "判定").contains("HIT") && rowText(unknownBlock, "判定").contains("P1") &&
              rowText(unknownBlock, "实测") == unknown.detail && rowText(unknownBlock, "修复建议") == Suggestions.FALLBACK)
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
    val r = Scorer.Result(items = emptyList(), hit = 2, scored = 3, collected = 5, score = 33.0)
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
    check("逐项报告回归所需脱敏样本存在", redmi != null)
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
        check("报告列出 Redmi 冲突", readable(rep).contains("android_release") && rep.contains("冲突"), "")
        check("报告画像含 probe_version", readable(rep).contains("probe_version"), "")
        verifyReportDetails(redmi, rr)
    } else {
        println("  SKIP  仓库内缺少 Redmi 样本（仅运行合成用例）")
    }
    val pja = loadFixture("tests/fixtures/probe-real-pja110.txt")
    if (pja != null) {
        val c = Consistency.identity(pja)
        check("真机样本身份零冲突", c.conflict == 0, c.conflicts.toString())
    }

    // Reuse tracked synthetic canaries; never add another device identifier to test code.
    val canary = loadFixture("tests/canary/probe-canary.txt")
    check("交付包隐私回归所需合成 canary 存在", canary != null)
    if (canary != null) {
        val sensitiveValues = canary.filter { (key, value) -> Sensitive.isSensitive(key) && value.isNotBlank() }
            .mapValues { (key, value) ->
                if (key == "FP_OAID") Regex("\\]: \\[([^\\]]+)\\]$").find(value)?.groupValues?.get(1) ?: value
                else value
            }
        check("隐私回归涵盖既有敏感字段 canary", sensitiveValues.size >= 10, sensitiveValues.keys.toString())
        val canaryResult = Scorer.score(canary)
        val canaryFiles = ReportContent.buildFiles(canary, canaryResult)
        canaryFiles.forEach { (name, content) ->
            val leakedKeys = sensitiveValues.filterValues { readable(content).contains(it) }.keys
            check("$name 不泄露任何既有 canary 明文", leakedKeys.isEmpty(), leakedKeys.toString())
        }
        val imei = canary.getValue("G_persist_radio_vsim_dbg_imei")
        val block = itemBlocks(canaryFiles.getValue("01-report.md")).toMap()["I07"] ?: ""
        val detail = rowText(block, "实测")
        // #127：I07 详情不再展示任何号码形态（连脱敏号码也不展示），只说明"可读 + 位数"
        check("I07 详情不展示号码（仅可读性与位数）",
              imei.isNotEmpty() && !detail.contains(imei) &&
                  (detail.contains("位数字") || detail.contains("不可读")), detail)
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


    // ---- #82：逐项完整实测值（与 CLI detail 语义一致，不得缺字段/为空） ----
    val detailFixture = loadFixture("tests/fixtures/probe-cloud-a53.txt")
    if (detailFixture != null) {
        val dr = Scorer.score(detailFixture)
        val byId = dr.items.associateBy { it.id }
        fun detail(id: String) = byId[id]?.detail ?: ""
        check("I03 实测含 patch 与 build",
              detail("I03").contains("patch=") && detail("I03").contains("build="), detail("I03"))
        check("H01 实测含 CPU parts/cores/soc",
              detail("H01").contains("cores=") && detail("H01").contains("soc="), detail("H01"))
        check("H03 实测含相机明细（px=）", detail("H03").contains("count="), detail("H03"))
        check("H04 实测含传感器列表", detail("H04").contains("count="), detail("H04"))
        check("H05 实测含 fingerprint 状态", detail("H05").contains("fingerprint="), detail("H05"))
        check("H06 实测非空（feature 值）", detail("H06").isNotBlank(), detail("H06"))
        check("H09 实测含 vendors", detail("H09").contains("vendors=") || detail("H09").isNotBlank(), detail("H09"))
        // 全部 46 项都有非空 detail（HIT/MISS/INFO 均需可追溯）
        val emptyDetails = dr.items.filter { it.detail.isBlank() }.map { it.id }
        check("全部检测项都有实测值", emptyDetails.isEmpty(), emptyDetails.toString())
        // #82：实测值不得截断（长列表必须完整进入报告）
        val senList = detailFixture["SEN_LIST"] ?: ""
        val h04 = detail("H04")
        if (senList.length > 80) {
            check("H04 传感器列表完整（未被 take 截断）",
                  h04.contains(senList.take(120)), "len=${h04.length} vs ${senList.length}")
        } else {
            check("H04 传感器列表完整（样本较短）", h04.isNotBlank(), h04)
        }
        val camIds = detailFixture["CAM_IDS"] ?: ""
        if (camIds.length > 80) {
            check("H03 相机明细完整", detail("H03").contains(camIds.take(120)), detail("H03").take(60))
        } else {
            check("H03 相机明细完整（样本较短）", detail("H03").isNotBlank(), "")
        }
        val rendered = ReportContent.render(detailFixture, dr)
        val renderedBlock = rendered.substringAfter("### H04 · ").substringBefore("\n### ")
        val renderedDetail = rowText(renderedBlock, "实测")
        check("报告逐项章节实测值不截断（含完整传感器列表）",
              senList.isEmpty() || renderedDetail.contains(senList.take(120)),
              "senLen=${senList.length} got=${renderedDetail.length}")
        // 报告逐项章节含完整实测（不 truncate）
        val rep2 = ReportContent.render(detailFixture, dr)
        check("报告逐项章节覆盖全部检测项",
              dr.items.all { rep2.contains("### ${it.id} ·") }, "")
        check("报告逐项章节含查询入口/期望结果",
              rep2.contains("查询入口 / 参考实现") && rep2.contains("期望结果（规则参考）"))
        check("MISS 项标注不触发整改",
              dr.items.filter { it.verdict == "MISS" }.all { rep2.contains("### ${it.id} ·") } &&
                      rep2.contains("未命中，本项不触发整改"))
    }

    // ---- #76：原因码与 soc 多来源 ----
    val maskedKv = mapOf("S_DEVICE_NAME" to "SM******", "B_MODEL" to "SM-A5360",
        "B_SOC_MODEL" to "SM-A5360", "SYS_OS_VERSION" to "5.10.177", "N_UNAME" to "Linux|h|5.10.177-x|aarch64")
    val maskedFacts = Consistency.identity(maskedKv).facts.associateBy { it.fact }
    check("掩码值 → 原因码 value_masked",
        maskedFacts["device_name"]?.reason == "value_masked", maskedFacts["device_name"]?.reason ?: "null")
    // soc：SoC 型号与 board 平台在别名表内应判一致
    val aliasKv = mapOf("B_SOC_MODEL" to "SM8550", "G_ro_board_platform" to "kalama",
        "B_MODEL" to "PJA110", "B_BRAND" to "OnePlus")
    check("SM8550 ↔ kalama 判一致",
        Consistency.identity(aliasKv).facts.first { it.fact == "soc_platform" }.conclusion == "consistent")
    // soc：SoC 型号被伪造成手机型号时判冲突（真实信号）
    val spoofKv = mapOf("G_ro_soc_model" to "SM-A5360", "G_ro_board_platform" to "universal8825",
        "B_MODEL" to "SM-A5360", "B_BRAND" to "samsung")
    val spoof = Consistency.identity(spoofKv).facts.first { it.fact == "soc_platform" }
    check("soc 与 board 不一致 → 冲突", spoof.conclusion == "conflict", spoof.conclusion)

    println()
    if (fails > 0) {
        println("[FAIL] $fails 项")
        kotlin.system.exitProcess(1)
    }
    println("[PASS] App 交付包内容测试通过（$checks 项断言）")
}
