package com.dsh.probe

import java.io.File

/** 输出 Kotlin 侧的脱敏结果，供 tests/canary_test.sh 断言不含明文 */
fun main(args: Array<String>) {
    val kv = LinkedHashMap<String, String>()
    File(args[0]).readLines().forEach { line ->
        val i = line.indexOf('=')
        if (i > 0) kv[line.substring(0, i)] = line.substring(i + 1)
    }
    val sb = StringBuilder()
    Sensitive.maskKv(kv).forEach { (k, v) -> sb.append(k).append('=').append(v).append('\n') }
    // 评分明细同样不得含明文
    Scorer.score(kv).items.forEach { sb.append(it.id).append('\t').append(it.detail).append('\n') }
    print(sb)
}
