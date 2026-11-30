package com.dsh.probe

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** 交付包内容生成（纯逻辑，无 Android 依赖，可在 JVM 上做泄露测试） */
object ReportContent {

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
        l("| 检测对象 | $title |")
        l("| 系统版本 | Android ${kv["B_RELEASE"] ?: ""} |")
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
                l("| $sec | $name | `${f.value ?: "-"}` | ${f.source} | ${f.status} |")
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
                    .joinToString("；") { (k, v) -> "`$k`=`${Sensitive.maskValue(k, v.value ?: "")}`" }
                l("| `${f.fact}` | $vals | 冲突 |")
            }
            l()
        }
        if (cons.insufficients.isNotEmpty()) {
            l("证据不足的事实： " + cons.insufficients.joinToString("、") {
                "`${it.fact}`（${it.reason ?: "unknown"}）"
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
            q.gaps.forEach { l("- `${it.id}`：`${it.detail.take(60)}`") }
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
                l("| $k | ${v.size} |")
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
                    l("| ${it.id} | ${it.name} | `${it.detail.take(70)}` | ${Suggestions.fixOf(it.id)} |")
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
                sub.forEach { l("| ${it.id} | ${it.name} | ${Suggestions.fixOf(it.id)} |") }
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
            miss.forEach { l("| ${it.id} | ${it.name} | `${it.detail.take(60)}` |") }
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
                l("| ${k.removePrefix("FP_")} | `${Sensitive.maskValue(k, v).take(80)}` |")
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
