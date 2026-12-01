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
    sb.append("\n  },\n")
    val cons = Consistency.identity(kv)
    sb.append("  \"identity\": {\n")
    cons.facts.forEachIndexed { idx, f ->
        if (idx > 0) sb.append(",\n")
        sb.append("    \"").append(f.fact).append("\": \"").append(f.conclusion).append("\"")
    }
    sb.append("\n  },\n")
    sb.append("  \"profile\": {\n")
    val prof = Consistency.deviceProfile(kv)
    val entries = prof.flatMap { (sec, fields) -> fields.map { (n, f) -> "$sec.$n" to f.status } }
    entries.forEachIndexed { idx, (k, v) ->
        if (idx > 0) sb.append(",\n")
        sb.append("    \"").append(k).append("\": \"").append(v).append("\"")
    }
    sb.append("\n  },\n")
    val caps = com.dsh.probe.SensorCapability.evaluate(kv) +
            com.dsh.probe.CameraCapability.evaluate(kv) +
            com.dsh.probe.CodecAudioCapability.evaluate(kv) +
            com.dsh.probe.GraphicsCapability.evaluate(kv)
    sb.append("  \"capabilities\": {\n")
    caps.forEachIndexed { idx, c ->
        if (idx > 0) sb.append(",\n")
        sb.append("    \"").append(c.capability).append("/").append(c.layer)
          .append("\": \"").append(c.status).append("|").append(c.reason).append("\"")
    }
    sb.append("\n  }\n}\n")
    print(sb)
}
