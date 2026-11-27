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

    /** 导出交付包，返回 zip 路径 */
    @JvmStatic
    fun export(ctx: Context, kv: Map<String, String>, r: Scorer.Result): File {
        val stamp = timestamp()
        val base = File(ctx.getExternalFilesDir(null) ?: ctx.filesDir, "deliver")
        base.mkdirs()
        val dir = File(base, "deliver-$stamp")
        dir.mkdirs()

        ReportContent.buildFiles(kv, r).forEach { (name, content) ->
            File(dir, name).writeText(content, Charsets.UTF_8)
        }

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
