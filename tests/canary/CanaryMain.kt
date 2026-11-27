package com.dsh.probe

import java.io.File

/**
 * mode=mask  : 输出脱敏后的 key=value，供与 Python mask_kv 逐行比对
 * mode=files : 输出生产交付包（ReportContent.buildFiles）的全部内容，供泄露扫描
 * mode=detail: 输出评分明细
 */
fun main(args: Array<String>) {
    val kv = LinkedHashMap<String, String>()
    File(args[0]).readLines().forEach { line ->
        val i = line.indexOf('=')
        if (i > 0) kv[line.substring(0, i)] = line.substring(i + 1)
    }
    val mode = args.getOrNull(1) ?: "mask"
    val sb = StringBuilder()
    when (mode) {
        "files" -> ReportContent.buildFiles(kv, Scorer.score(kv))
            .forEach { (name, content) -> sb.append("### ").append(name).append('\n').append(content) }
        "detail" -> Scorer.score(kv).items.forEach { sb.append(it.id).append('\t').append(it.detail).append('\n') }
        else -> Sensitive.maskKv(kv).forEach { (k, v) -> sb.append(k).append('=').append(v).append('\n') }
    }
    print(sb)
}
