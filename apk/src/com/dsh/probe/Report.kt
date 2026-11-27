package com.dsh.probe

import android.content.Context
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** Report —— 在设备上生成 Markdown 报告并打包 */
object Report {

    fun timestamp(): String =
        SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())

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
                l("| ID | 检测项 | 实测 |")
                l("|---|---|---|")
                sub.forEach { l("| ${it.id} | ${it.name} | `${it.detail.take(70)}` |") }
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
            fps.forEach { (k, v) -> l("| ${k.removePrefix("FP_")} | `${v.take(80)}` |") }
            l()
        }

        l("## 说明")
        l()
        l("本报告仅覆盖设备侧、应用可读取的信号；不包含账号、网络信誉与用户行为维度，")
        l("不构成对任何第三方平台风控结果的保证。")
        return sb.toString()
    }

    /** 导出交付包，返回 zip 路径 */
    @JvmStatic
    fun export(ctx: Context, kv: Map<String, String>, r: Scorer.Result): File {
        val stamp = timestamp()
        val base = File(ctx.getExternalFilesDir(null) ?: ctx.filesDir, "deliver")
        base.mkdirs()
        val dir = File(base, "deliver-$stamp")
        dir.mkdirs()

        File(dir, "01-report.md").writeText(render(kv, r), Charsets.UTF_8)
        // 交付包内的原始数据一律脱敏；完整值不随包发出
        val masked = Sensitive.maskKv(kv)
        File(dir, "02-raw-data.txt").writeText(
            masked.entries.joinToString("\n") { "${it.key}=${it.value}" }, Charsets.UTF_8
        )
        File(dir, "03-summary.txt").writeText(
            "model=${kv["B_MODEL"]}\nscore=${r.score}\nhit=${r.hit}\nscored=${r.scored}\n",
            Charsets.UTF_8
        )

        val zip = File(base, "deliver-$stamp.zip")
        ZipOutputStream(zip.outputStream().buffered()).use { zos ->
            dir.listFiles()?.forEach { f ->
                zos.putNextEntry(ZipEntry(f.name))
                f.inputStream().use { it.copyTo(zos) }
                zos.closeEntry()
            }
        }
        return zip
    }

    /** 读取探针写出的 key=value 文件 */
    fun loadProbe(ctx: Context): Map<String, String> {
        val f = File(ctx.getExternalFilesDir(null) ?: ctx.filesDir, "probe.txt")
        if (!f.exists()) return emptyMap()
        val m = LinkedHashMap<String, String>()
        f.readLines().forEach { line ->
            if (line.isBlank() || line.startsWith("===")) return@forEach
            val i = line.indexOf('=')
            if (i > 0) m[line.substring(0, i)] = line.substring(i + 1)
        }
        return m
    }
}
