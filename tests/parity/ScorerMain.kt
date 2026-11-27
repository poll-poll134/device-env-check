package com.dsh.probe

import java.io.File

/** 输出 Kotlin 侧判定与汇总，供 tests/parity.sh 与 Python 侧比对 */
fun main(args: Array<String>) {
    val kv = LinkedHashMap<String, String>()
    File(args[0]).readLines().forEach { line ->
        val i = line.indexOf('=')
        if (i > 0) kv[line.substring(0, i)] = line.substring(i + 1)
    }
    val r = Scorer.score(kv)
    val sb = StringBuilder("{\n")
    sb.append("  \"hit\": ").append(r.hit).append(",\n")
    sb.append("  \"scored\": ").append(r.scored).append(",\n")
    sb.append("  \"score\": ").append(r.score).append(",\n")
    sb.append("  \"verdicts\": {\n")
    r.items.sortedBy { it.id }.forEachIndexed { idx, it ->
        if (idx > 0) sb.append(",\n")
        sb.append("    \"").append(it.id).append("\": \"").append(it.verdict).append("\"")
    }
    sb.append("\n  }\n}\n")
    print(sb)
}
