package com.dsh.probe

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** 交付包内容生成（纯逻辑，无 Android 依赖，可在 JVM 上做泄露测试） */
object ReportContent {

    /** 表格中的观测值/参考代码必须保持为文本，不能改变列数或注入 HTML。 */
    private fun tableText(value: String): String = value
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("|", "&#124;")
        .replace("`", "&#96;")
        .replace("\\", "&#92;")
        .replace("*", "&#42;")
        .replace("_", "&#95;")
        .replace("[", "&#91;")
        .replace("]", "&#93;")
        .replace("!", "&#33;")
        .replace("~", "&#126;")
        .replace(":", "&#58;")
        .replace("@", "&#64;")
        .replace(".", "&#46;")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "<br>")

    private fun codeCell(value: String): String = "<code>${tableText(value)}</code>"

    private fun actionableFix(item: Scorer.Item): String {
        val metadata = Suggestions.detailOf(item.id)
        // META 的 OK 条目是原样本的“无需处理”，不能覆盖本次实际 HIT。
        return if (metadata == null || metadata.priority == "OK") Suggestions.FALLBACK else metadata.fix
    }

    /** 交付包内的三个文件内容；原始数据在此处统一脱敏 */
    fun buildFiles(kv: Map<String, String>, r: Scorer.Result): Map<String, String> {
        val masked = Sensitive.maskKv(kv)
        return linkedMapOf(
            "01-report.md" to render(kv, r),
            "02-raw-data.txt" to masked.entries.joinToString("\n") { "${it.key}=${it.value}" },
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
        l("| 检测对象 | ${tableText(title)} |")
        l("| 系统版本 | Android ${tableText(kv["B_RELEASE"] ?: "")} |")
        l("| 检测时间 | ${SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).format(Date())} |")
        l("| 采集方式 | 应用进程内读取，未使用 root |")
        l()
        l("## 结论")
        l()
        l("共 ${r.scored} 项检查，检出 **${r.hit} 项**异常。")
        l()
        l("**相对指数　${r.score} / 100**")
        l()
        l("> 相对指数 = 未命中 ÷ 计分 × 100，仅用于同一设备不同时间的纵向对比，不代表安全等级。")
        l()

        // ---- B1 设备画像（观察事实） ----
        l("## 设备画像（观察事实）")
        l()
        l("| 段 | 字段 | 值 | 来源 | 状态 |")
        l("|---|---|---|---|---|")
        Consistency.deviceProfile(kv).forEach { (sec, fields) ->
            fields.forEach { (name, f) ->
                l("| ${tableText(sec)} | ${tableText(name)} | ${codeCell(f.value ?: "-")} | ${tableText(f.source)} | ${tableText(f.status)} |")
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
                    .joinToString("；") { (k, v) -> "${codeCell(k)}=${codeCell(Sensitive.maskValue(k, v.value ?: ""))}" }
                l("| ${codeCell(f.fact)} | $vals | 冲突 |")
            }
            l()
        }
        if (cons.insufficients.isNotEmpty()) {
            l("证据不足的事实： " + cons.insufficients.joinToString("、") {
                "${codeCell(it.fact)}（${tableText(it.reason ?: "unknown")}）"
            })
            l()
        }
        l("> 一致性结论只比对同一事实的多来源，不构成评分；缺失/权限拒绝不计为冲突。")
        l()

        // ---- 数据质量 ----
        val q = Consistency.quality(r)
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
            q.gaps.forEach { l("- ${codeCell(it.id)}：${codeCell(it.detail.take(60))}") }
        }
        l()
        l("> 数据质量段只描述证据可用性，不参与评分。")
        l()

        val hits = r.items.filter { it.verdict == "HIT" }
        val groups = hits.groupBy { Scorer.CAT_NAME[it.cat] ?: it.cat }
        if (hits.isNotEmpty()) {
            l("## 检出分类")
            l()
            l("| 类别 | 项数 |")
            l("|---|---|")
            groups.entries.sortedByDescending { it.value.size }.forEach { (k, v) ->
                l("| ${tableText(k)} | ${v.size} |")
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
                    l("| ${tableText(it.id)} | ${tableText(it.name)} | ${codeCell(it.detail.take(70))} | ${tableText(actionableFix(it))} |")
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
                sub.forEach { l("| ${tableText(it.id)} | ${tableText(it.name)} | ${tableText(actionableFix(it))} |") }
                l()
            }
        } else {
            l("## 检出分类")
            l()
            l("未检出异常项。")
            l()
        }

        val miss = r.items.filter { it.verdict == "MISS" }
        if (miss.isNotEmpty()) {
            l("## 未检出项（${miss.size}）")
            l()
            l("| ID | 检测项 | 实测 |")
            l("|---|---|---|")
            miss.forEach { l("| ${tableText(it.id)} | ${tableText(it.name)} | ${codeCell(it.detail.take(60))} |") }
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
                l("### ${tableText(item.id)} · ${tableText(item.name)}")
                l()
                l("| 项 | 内容 |")
                l("|---|---|")
                l("| 判定 | ${tableText(item.verdict)} / ${tableText(item.pri)} |")
                l("| 检测方法 | ${tableText(metadata?.method ?: "未登记此检测项的方法")} |")
                l("| 查询入口 / 参考实现 | ${codeCell(metadata?.reference ?: "未登记此检测项的查询参考")} |")
                l("| 期望结果（规则参考） | ${tableText(metadata?.expected ?: "未登记此检测项的期望结果")} |")
                l("| 实测 | ${codeCell(item.detail)} |")
                when (item.verdict) {
                    "HIT" -> {
                        l("| 修复建议 | ${tableText(actionableFix(item))} |")
                        if (metadata?.priority == "OK") {
                            l("| 原始建议（历史参考） | ${tableText(metadata.fix)}；仅描述原样本，本次已命中，应按上方建议复核。 |")
                        }
                    }
                    "MISS" -> l("| 处置 | 未命中，本项不触发整改。 |")
                    else -> l("| 处置 | 仅供信息或尚不具备判定条件，不据此要求整改。 |")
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
                l("| ${tableText(k.removePrefix("FP_"))} | ${codeCell(Sensitive.maskValue(k, v).take(80))} |")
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
