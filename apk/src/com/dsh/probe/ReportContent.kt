package com.dsh.probe

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** 交付包内容生成（纯逻辑，无 Android 依赖，可在 JVM 上做泄露测试） */
object ReportContent {

    /**
     * 表格/正文文本转义（#89）。
     *
     * 约束：
     * 1. 安全：用户数据不得形成 HTML/链接/强调 → `<`/`>`/`&` 用**实体**，协议/强调字符用反斜杠
     * 2. 可读：**不使用 `&#NN;` 数值实体**——纯文本阅读时会像 `#42`、`#46` 之类的内部编号
     * 3. 保列：表格内 `|` 必须转义为 `\|`，换行转 `<br>`
     *
     * 因此只对需要的字符做最小转义，`.`/`:`/`@`/`-` 等普通字符原样保留。
     */
    private fun mdText(value: String): String {
        val sb = StringBuilder(value.length + 16)
        for (c in value) {
            when (c) {
                '&' -> sb.append("&amp;")
                '<' -> sb.append("&lt;")
                '>' -> sb.append("&gt;")
                '\\' -> sb.append("\\\\")
                '|' -> sb.append("\\|")
                '*', '_', '[', ']', '`', '~', '#' -> sb.append('\\').append(c)
                '\r' -> {}
                '\n' -> sb.append("<br>")
                else -> sb.append(c)
            }
        }
        // 裸链接/邮箱会被自动激活，需在文本层面转义（CommonMark 支持这些反斜杠转义）
        var out = sb.toString()
            .replace("http://", "http\\:\\/\\/")
            .replace("https://", "https\\:\\/\\/")
            .replace("www.", "www\\.")
        out = Regex("([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\\.[A-Za-z]{2,})").replace(out) { m ->
            m.groupValues[1].replace(".", "\\.") + "\\@" + m.groupValues[2].replace(".", "\\.")
        }
        return out
    }

    /**
     * 设备派生值（指纹、来源值等）既要代码样式，又要完整 Markdown 转义（Codex P2）。
     * 与 codeCell（仅用于可信 META 参考实现）区分，避免设备值里的 `*`/`[`/` 破坏结构。
     */
    private fun valueCell(value: String): String = "<code>${mdText(value)}</code>"

    /**
     * 代码/参考实现用 `<code>` 包裹（交付报告为 Markdown，App 自带渲染）。
     *
     * - 只做安全转义（`&`/`<`/`>`/`|`），**不使用 `&#NN;` 数值实体**，
     *   避免纯文本阅读时出现 `#42` 之类伪内部编号（#89）
     * - 换行压成空格，保证表格列数稳定
     */
    private fun codeCell(value: String): String {
        val oneLine = StringBuilder()
        for (c in value) {
            when (c) {
                '&' -> oneLine.append("&amp;")
                '<' -> oneLine.append("&lt;")
                '>' -> oneLine.append("&gt;")
                '|' -> oneLine.append("\\|")
                '\r', '\n' -> oneLine.append(' ')
                else -> oneLine.append(c)
            }
        }
        return "<code>${oneLine}</code>"
    }

    private fun actionableFix(item: Scorer.Item): String {
        val metadata = Suggestions.detailOf(item.id)
        // META 的 OK 条目是原样本的“无需处理”，不能覆盖本次实际 HIT。
        return if (metadata == null || metadata.priority == "OK") Suggestions.FALLBACK else metadata.fix
    }

    /** 交付包内的三个文件内容；原始数据在此处统一脱敏 */
    /**
     * 证据缺口原因码（#158 C）：固定 INFO 用与 score.py 同源的映射；
     * 动态 INFO（CAM01/H01 等）从观测文本推断，仅用于解释，不参与判定。
     */
    private fun infoReason(id: String, detail: String, kv: Map<String, String>): String {
        // 固定 INFO 用同源映射；CAM01/H01 是动态 INFO，实际原因以本次观测为准
        if (id !in setOf("CAM01", "H01", "H07")) JudgeKeys.INFO_REASON[id]?.let { return it }
        // H07：SoC 型号不可用 → soc_missing（与 score.py _h07_soc_missing 同语义）
        if (id == "H07") {
            val soc = (kv["B_SOC_MODEL"] ?: "").trim().lowercase()
            return if (soc.isEmpty() || soc.startsWith("err") ||
                soc in setOf("unknown", "null", "absent")) "soc_missing"
            else "insufficient_evidence"
        }
        // H01：与 score.py _h01_result 同语义（SoC 缺失 vs 拓扑缺失）
        if (id == "H01") {
            val soc = (kv["B_SOC_MODEL"] ?: "").trim()
            val cores = (kv["F_CPU_PARTS"] ?: "").trim()
            return when {
                soc.isEmpty() || soc.equals("unknown", ignoreCase = true) -> "soc_missing"
                cores.isEmpty() -> "topology_missing"
                else -> "insufficient_evidence"
            }
        }
        val d = detail.trim()
        return when {
            d.contains("SecurityException") || d.contains("permission", ignoreCase = true) ->
                "permission_denied"
            d.contains("timeout", ignoreCase = true) -> "timeout"
            d.startsWith("ERR:") -> "collection_error"
            d.isEmpty() -> "insufficient_evidence"
            else -> "unknown"
        }
    }

    fun buildFiles(kv: Map<String, String>, r: Scorer.Result): Map<String, String> {
        val masked = Sensitive.maskKv(kv)
        return linkedMapOf(
            "01-report.md" to render(kv, r),
            "02-raw-data.txt" to masked.entries.joinToString("\n") { "${it.key}=${it.value}" },
            // 核心交付摘要只含环境结论；能力计数属于可选专项诊断，不得混入（#88 产品裁定）
            "03-summary.txt" to
                "model=${kv["B_MODEL"]}\nscore=${r.score}\nhit=${r.hit}\nscored=${r.scored}\n"
        )
    }

    fun render(kv: Map<String, String>, r: Scorer.Result): String {
        val sb = StringBuilder()
        fun l(s: String = "") = sb.append(s).append('\n')

        val model = kv["B_MODEL"] ?: "unknown"
        val brand = kv["B_BRAND"] ?: ""
        val title = if (model.lowercase().startsWith(brand.lowercase())) model else "$brand $model"

        l("# 设备环境检测报告")
        l()
        l("| 项 | 值 |")
        l("|---|---|")
        l("| 检测对象 | ${mdText(title)} |")
        l("| 系统版本 | Android ${mdText(kv["B_RELEASE"] ?: "")} |")
        l("| 检测时间 | ${SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).format(Date())} |")
        l("| 采集方式 | 应用进程内读取，未使用 root |")
        l()
        l("## 结论")
        l()
        l("共 ${r.scored} 项检查，检出 **${r.hit} 项**异常。")
        l()
        l("**相对指数　${r.score} / 100**")
        l()
        l("> 相对指数 = 未命中 ÷ 计分 × 100，仅用于**同一设备、同一规则集内**的纵向对比，不代表安全等级。")
        l("> **规则集限定**：本分数是「规则集 ${BuildInfo.RULESET_VERSION}"
                + "（指纹 ${BuildInfo.RULESET_FINGERPRINT.take(8)}…）内相对指数」；"
                + "不同规则集的分数不可直接比较。")
        l("> 自规则集 1.3.0 起**计分分母固定**（不随单次采集可用性变化）；"
          + "采集可用性类检查单独列出，缺证据的计分项按未命中处理。")
        val infoAll = r.items.count { it.verdict == "INFO" }
        val infoScored = r.items.count { it.verdict == "INFO" && it.id in JudgeKeys.SCORED_IDS }
        l("> 计分集合：scored_set_version=${BuildInfo.SCORED_SET_VERSION}，scored_set_id=${BuildInfo.SCORED_SET_ID.take(16)}…，固定 ${r.scored} 项（K04–K07 不计分）；"
                + "舍入：一位小数（v1.16.0 起；更早版本的 UI 为整数截断）。")
        l("> INFO/未知：${infoAll} 项（其中计分项内 ${infoScored} 项按未命中处理）。")
        l()

        // ---- B1 设备画像（观察事实） ----
        l("## 设备画像（观察事实）")
        l()
        l("| 段 | 字段 | 值 | 来源 | 状态 |")
        l("|---|---|---|---|---|")
        Consistency.deviceProfile(kv).forEach { (sec, fields) ->
            fields.forEach { (name, f) ->
                l("| ${mdText(sec)} | ${mdText(name)} | ${valueCell(f.value ?: "-")} | ${mdText(f.source)} | ${mdText(f.status)} |")
            }
        }
        l()

        // ---- B2 身份多来源一致性（不计分） ----
        val cons = Consistency.identity(kv)
        l("## 身份多来源一致性（不计分）")
        l()
        l("一致 ${cons.consistent} · 冲突 ${cons.conflict} · 证据不足 ${cons.insufficient}")
        l()
        if (cons.conflicts.isNotEmpty()) {
            l("| 事实 | 来源值 | 结论 |")
            l("|---|---|---|")
            cons.conflicts.forEach { f ->
                val vals = f.sources.entries.filter { it.value.status == "OK" }
                    .joinToString("；") { (k, v) -> "${codeCell(k)}=${valueCell(Sensitive.maskValue(k, v.value ?: ""))}" }
                l("| ${codeCell(f.fact)} | $vals | 冲突 |")
            }
            l()
        }
        if (cons.insufficients.isNotEmpty()) {
            l("证据不足的事实： " + cons.insufficients.joinToString("、") {
                "${codeCell(it.fact)}（${mdText(it.reason ?: "unknown")}）"
            })
            l()
        }
        l("> 一致性结论只比对同一事实的多来源，不构成评分；缺失/权限拒绝不计为冲突。")
        l()

        // ---- 采集可用性（不计分，P0 裁定方案 B） ----
        val availability = r.items.filter { it.id in JudgeKeys.AVAILABILITY }
        val evidenceGaps = r.items.filter { it.id in JudgeKeys.SCORED_IDS && it.verdict == "INFO" }
        if (availability.isNotEmpty() || evidenceGaps.isNotEmpty()) {
            l("## 采集可用性（不计分）")
            l()
            l("> 本节只反映「本次能否读到」，不反映设备风险，因此**不计入相对指数分母**。")
            l("> **不计分 ≠ 恢复正常**：K04–K07 的不可读/异常仍会照常展示，只是不参与指数。")
            l()
            if (availability.isNotEmpty()) {
                l("| 判据 | 观测 |")
                l("|---|---|")
                availability.forEach { item ->
                    l("| ${codeCell(item.id)} | ${mdText(item.verdict)} · ${valueCell(item.detail.ifBlank { "-" })} |")
                }
                l()
            }
            if (evidenceGaps.isNotEmpty()) {
                l("证据缺口（计分项缺证据，按未命中处理）：")
                l()
                l("| 判据 | 原因码 | 说明 |")
                l("|---|---|---|")
                evidenceGaps.forEach { item ->
                    l("| ${codeCell(item.id)} | ${codeCell(infoReason(item.id, item.detail, kv))} | "
                            + "${valueCell(item.detail.ifBlank { "-" })} |")
                }
                l()
            }
        }

        // ---- 命中证据解读：vSIM 三项（#127） ----
        val vsimHits = r.items.filter { it.id in setOf("I05", "I06", "I07") && it.verdict == "HIT" }
        if (vsimHits.isNotEmpty()) {
            l("## 命中证据解读：vSIM 三项（I05/I06/I07）")
            l()
            l("> 本节只解释已命中的证据，不新增检测、不影响评分。")
            l()
            l("| 判据 | 读到的对象 | 为什么命中 | 能说明什么 |")
            l("|---|---|---|---|")
            vsimHits.forEach { item ->
                val (obj, why, implies) = when (item.id) {
                    "I05" -> Triple("App 进程可见的 getprop 输出",
                        "其中 ${item.detail.substringAfter("行数=").substringBefore("；")} 行属于 persist.radio.vsim",
                        "属性面未隔离：vSIM 栈痕迹对普通 App 可见")
                    "I06" -> Triple("gsm.version.ril-impl",
                        "RIL 实现名直接自报 vsim", "框架面：虚拟化替换了 RIL 实现，而非只仿真外部设备")
                    else -> Triple("persist.radio.vsim.dbg.imei",
                        "无需 READ_PRIVILEGED_PHONE_STATE 即可读取",
                        "敏感值面未隔离：IMEI 可被任意 App 读取")
                }
                l("| ${codeCell(item.id)} | ${mdText(obj)} | ${mdText(why)} | ${mdText(implies)} |")
            }
            l()
            l("**三项关系**：同一根因（镜像使用 vSIM 栈且属性未隔离）在属性面、框架面、敏感值面的三层证据；"
                    + "三项都来自同一次 getprop 采集的不同属性，互相印证，但不是彼此独立的读取路径。")
            l()
            l("**结论边界**：")
            l()
            l("- 证明的是「该镜像对普通 App 暴露 vSIM 痕迹与敏感值」，**不等于**「目标 App 一定会判定为云机」")
            l("- 不代表设备不安全或存在漏洞；风险取决于目标 App 的检测策略")
            l("- 号码类值在交付包内统一脱敏，报告只显示「可读 + 位数」，不展示号码")
            l()
        }

        // ---- 运行时完整性诊断（#162，opt-in，不计分） ----
        val riKeys = listOf("RI_STATUS", "RI_MAPS", "RI_MOUNTINFO").filter { kv[it] != null }
        if (kv["PROBE_RI_OPT_IN"] == "1" && riKeys.isNotEmpty()) {
            l("## 运行时完整性诊断（可选，不计分）")
            l()
            l("> 本节只记录**自身进程**的运行时观察，用于专项排查；**不进入评分、不构成风险结论**。")
            l("> 观测值需要在真机/云机反例齐全后才可能作为判据候选（见 #162）。")
            l()
            l("| 观测 | 值 |")
            l("|---|---|")
            riKeys.forEach { key ->
                val raw = (kv[key] ?: "").trim()
                l("| ${codeCell(key)} | ${valueCell(raw.ifBlank { "-" })} |")
            }
            l()
        }

        // ---- 环境连续性诊断（#246，opt-in，不计分） ----
        val ecKeys = listOf("EC_STATUS", "EC_RUN_COUNT", "EC_IDENTITY", "EC_CHANGED_KEYS",
            "EC_CLOCK_STATUS", "EC_CLOCK_DRIFT_MS", "EC_LAST_AGE_MS", "EC_BOOT_CHANGED", "EC_ELAPSED_RESET")
            .filter { kv[it] != null }
        if (kv["PROBE_EC_OPT_IN"] == "1" && ecKeys.isNotEmpty()) {
            l("## 环境连续性诊断（可选，不计分）")
            l()
            l("> 比较同一设备**跨运行**的环境身份哈希与时钟关系，用于发现环境重建/迁移/快照回滚；")
            l("> 只在本机持久化哈希前缀，不上传、不导出原文；**不进入评分、不构成风险结论**。")
            l()
            l("| 观测 | 值 |")
            l("|---|---|")
            ecKeys.forEach { key -> l("| ${codeCell(key)} | ${valueCell((kv[key] ?: "").trim().ifBlank { "-" })} |") }
            l()
        }

        // ---- 探针制品身份（#162 Phase 2，opt-in，不计分） ----
        val aiKeys = listOf("AI_STATUS", "AI_PKG", "AI_VERSION", "AI_SIGNER_SHA256",
            "AI_INSTALLER", "AI_APK_FILES", "AI_APK_TOTAL_BYTES", "AI_BASE_SHA256",
            "AI_SPLITS_SHA256", "AI_LIMIT_EXCEEDED", "AI_RUNTIME_CODE").filter { kv[it] != null }
        if (kv["PROBE_AI_OPT_IN"] == "1" && aiKeys.isNotEmpty()) {
            l("## 探针制品身份（可选，不计分）")
            l()
            l("> 校验**探针自身**的安装制品（签名摘要/APK 摘要/安装来源）；")
            l("> 本地信息可被高权限环境伪造，**不构成硬件证明**；运行时代码一致性无普通 App 接口。")
            l("> **不进入评分、不构成风险结论**。")
            l()
            l("| 观测 | 值 |")
            l("|---|---|")
            aiKeys.forEach { key -> l("| ${codeCell(key)} | ${valueCell((kv[key] ?: "").trim().ifBlank { "-" })} |") }
            l()
        }

        // ---- 数据质量 ----
        val q = Consistency.quality(r)
        if (!r.assessable) {
            l("> **证据不足 · 本报告不给出相对指数**：可用于判定的证据覆盖 "
                    + "${r.evidenceChecks}/${r.evidenceTotal}。请先排除采集受限（权限、容器、系统限制）。")
            l()
        }

        l("## 数据质量")
        l()
        l("| 项 | 值 |")
        l("|---|---|")
        l("| 采集项数 | ${q.collected} |")
        l("| 得出结论（计分） | ${q.scored} |")
        l("| 命中 / 未命中 | ${q.hit} / ${q.miss} |")
        l("| 证据不足（INFO） | ${q.info} |")
        if (q.gaps.isNotEmpty()) {
            l()
            l("证据缺口：")
            q.gaps.forEach { l("- ${codeCell(it.id)}：${mdText(it.detail.take(60))}") }
        }
        l()
        l("> 数据质量段只描述证据可用性，不参与评分。")
        l()

        // 只有计分项的 HIT 才算"异常"；采集可用性项（K04–K07）的 HIT 只是"可读"观测
        val hits = r.items.filter { it.verdict == "HIT" && it.id in JudgeKeys.SCORED_IDS }
        val groups = hits.groupBy { Scorer.CAT_NAME[it.cat] ?: it.cat }
        if (hits.isNotEmpty()) {
            l("## 检出分类")
            l()
            l("| 类别 | 项数 |")
            l("|---|---|")
            groups.entries.sortedByDescending { it.value.size }.forEach { (k, v) ->
                l("| ${mdText(k)} | ${v.size} |")
            }
            l()
            l("## 检出明细（按优先级）")
            l()
            for (pri in listOf("P0", "P1", "P2", "P3")) {
                val sub = hits.filter { it.pri == pri }
                if (sub.isEmpty()) continue
                l("### $pri")
                l()
                l("| ID | 检测项 | 实测 | 修复建议 |")
                l("|---|---|---|---|")
                sub.forEach {
                    l("| ${mdText(it.id)} | ${mdText(it.name)} | ${mdText(it.detail.take(70))} | ${mdText(actionableFix(it))} |")
                }
                l()
            }
            l("## 修复建议（按优先级）")
            l()
            l("> 建议针对命中的检测项给出整改方向，用于云机/容器镜像调优；不针对个人设备。")
            l()
            for (pri in listOf("P0", "P1", "P2", "P3")) {
                val sub = hits.filter { it.pri == pri }
                if (sub.isEmpty()) continue
                l("### $pri")
                l()
                l("| ID | 问题 | 建议 |")
                l("|---|---|---|")
                sub.forEach { l("| ${mdText(it.id)} | ${mdText(it.name)} | ${mdText(actionableFix(it))} |") }
                l()
            }
        } else {
            l("## 检出分类")
            l()
            l("未检出异常项。")
            l()
        }

        val miss = r.items.filter { it.verdict == "MISS" && it.id in JudgeKeys.SCORED_IDS }
        if (miss.isNotEmpty()) {
            l("## 未检出项（${miss.size}）")
            l()
            l("| ID | 检测项 | 实测 |")
            l("|---|---|---|")
            miss.forEach { l("| ${mdText(it.id)} | ${mdText(it.name)} | ${mdText(it.detail.take(60))} |") }
            l()
        }

        l("## 逐项检测说明与查询入口")
        l()
        l("本节列出本次检测的全部项目，包括命中（HIT）、未命中（MISS）与信息项（INFO），可按 ID 查找。")
        l("检测方法、查询入口和期望结果沿用原报告的规则参考；代码可能是 API、属性、文件路径、命令或伪代码，并非均可直接执行。")
        l("参考中的机型示例和历史样本状态不构成所有设备的要求；本次判定与优先级以当前检测规则输出为准。")
        l()
        val verdictOrder = mapOf("HIT" to 0, "MISS" to 1, "INFO" to 2)
        r.items.sortedWith(compareBy<Scorer.Item> { verdictOrder[it.verdict] ?: 3 }.thenBy { it.id })
            .forEach { item ->
                val metadata = Suggestions.detailOf(item.id)
                l("### ${mdText(item.id)} · ${mdText(item.name)}")
                l()
                l("| 项 | 内容 |")
                l("|---|---|")
                l("| 判定 | ${mdText(item.verdict)} / ${mdText(item.pri)} |")
                l("| 检测方法 | ${mdText(metadata?.method ?: "未登记此检测项的方法")} |")
                l("| 查询入口 / 参考实现 | ${codeCell(metadata?.reference ?: "未登记此检测项的查询参考")} |")
                l("| 期望结果（规则参考） | ${mdText(metadata?.expected ?: "未登记此检测项的期望结果")} |")
                l("| 实测 | ${mdText(item.detail)} |")
                when (item.verdict) {
                    "HIT" -> {
                        l("| 修复建议 | ${mdText(actionableFix(item))} |")
                        if (metadata?.priority == "OK") {
                            l("| 原始建议（历史参考） | ${mdText(metadata.fix)}；仅描述原样本，本次已命中，应按上方建议复核。 |")
                        }
                    }
                    "MISS" -> l("| 处置 | 未命中，本项不触发整改。 |")
                    else -> l("| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |")
                }
                l()
            }

        // 能力验证（#88 Phase 1）：与环境判据分离，不计分
        val caps = SensorCapability.evaluate(kv) + CameraCapability.evaluate(kv) +
                CodecAudioCapability.evaluate(kv) +
                GraphicsCapability.evaluate(kv)
        // 仅在显式启用可选专项采集（--ez capabilities true，采集侧写入 PROBE_OPT_IN=1）
        // 时才渲染本节：默认运行不得让泛硬件能力出现在核心报告里（#88 产品裁定）
        if (kv["PROBE_OPT_IN"] == "1" && caps.isNotEmpty()) {
            l("## 能力专项诊断（可选，不计分）")
            l()
            l("> 本节描述设备能力在本环境中的可观测状态（声明/发现/调用/跑出数据），")
            l("> 与环境判据的 HIT/MISS/INFO 相互独立；`UNKNOWN` 表示未观测到，不等同于失败。")
            l()
            l("| 能力 | 层级 | 状态 | 证据 / 原因 |")
            l("|---|---|---|---|")
            caps.forEach { c ->
                val detail = listOf(c.evidence, c.reason).filter { it.isNotBlank() }.joinToString("；")
                l("| ${mdText(c.capability)} | ${mdText(c.layer)} | ${mdText(c.status)} | ${mdText(detail)} |")
            }
            l()
        }

        val fps = kv.filterKeys { it.startsWith("FP_") }.toSortedMap()
        if (fps.isNotEmpty()) {
            l("## 设备指纹")
            l()
            l("| 项 | 值 |")
            l("|---|---|")
            fps.forEach { (k, v) ->
                // 报告正文也属于交付物，指纹值必须走同一套脱敏
                l("| ${mdText(k.removePrefix("FP_"))} | ${valueCell(Sensitive.maskValue(k, v).take(80))} |")
            }
            l()
        }

        l("## 说明")
        l()
        l("本报告仅覆盖设备侧、应用可读取的信号；不包含账号、网络信誉与用户行为维度，")
        l("不构成对任何第三方平台风控结果的保证。")
        return sb.toString()
    }
}
