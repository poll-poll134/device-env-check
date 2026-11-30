import java.io.File

/**
 * #89 交付内容扫描的渲染夹具：
 * 用真实 Scorer + ReportContent 渲染全部 fixture，写到指定目录供 Python 侧扫描。
 */
fun main(args: Array<String>) {
    val outDir = File(args.getOrElse(0) { "/tmp/delivery-noise" })
    outDir.mkdirs()
    val fixtures = File("tests/fixtures").listFiles { f -> f.name.startsWith("probe-") && f.name.endsWith(".txt") }
        ?: emptyArray()
    for (f in fixtures) {
        val kv = LinkedHashMap<String, String>()
        f.readLines().forEach { line ->
            val i = line.indexOf('=')
            if (i > 0) kv[line.substring(0, i)] = line.substring(i + 1)
        }
        val r = com.dsh.probe.Scorer.score(kv)
        val files = com.dsh.probe.ReportContent.buildFiles(kv, r)
        val dir = File(outDir, f.nameWithoutExtension)
        dir.mkdirs()
        files.forEach { (name, content) -> File(dir, name).writeText(content) }
    }
    println("rendered ${fixtures.size} fixtures to $outDir")
}
