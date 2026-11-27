package com.yourco.gate

import java.io.File

/**
 * GateCore —— CloudPhoneGate 的纯逻辑部分，不依赖 Android，可在 JVM 上编译与测试。
 * 判定、覆盖度、采集（文件/子进程）都在这里；Context 相关留在 CloudPhoneGate。
 */
object GateCore {

    internal fun collect(): Signals = Signals(
        propDump = exec("/system/bin/getprop"),
        cpuinfo = read("/proc/cpuinfo"),
        mounts = read("/proc/self/mounts"),
        cgroup = read("/proc/self/cgroup")
    )

    /** 读取文件，区分缺失/拒绝/空内容，不吞掉异常类型 */
    internal fun read(path: String, maxBytes: Int = MAX_OUTPUT_BYTES): Source {
        val t0 = System.nanoTime()
        fun el() = (System.nanoTime() - t0) / 1_000_000
        return try {
            val f = File(path)
            if (!f.exists()) return Source("", Source.Status.MISSING, "ENOENT", el())
            // procfs 的 File.length() 通常为 0，不能用来定长读取；必须读到 EOF
            val buf = ByteArray(maxBytes)
            var total = 0
            var truncated = false
            java.io.FileInputStream(f).use { ins ->
                while (total < maxBytes) {
                    val r = ins.read(buf, total, minOf(8192, maxBytes - total))
                    if (r <= 0) break
                    total += r
                }
                // 恰好读满时再探 1 字节，区分“刚好等于上限”与“确实超限”
                if (total >= maxBytes && ins.read() >= 0) truncated = true
            }
            val v = String(buf, 0, total)
            Source(
                v,
                when {
                    v.isBlank() -> Source.Status.EMPTY
                    truncated -> Source.Status.TRUNCATED
                    else -> Source.Status.OK
                },
                if (truncated) "输出超限已截断" else "", el()
            )
        } catch (e: java.io.FileNotFoundException) {
            val m = e.message ?: ""
            val denied = m.contains("EACCES") || m.contains("Permission denied")
            Source("", if (denied) Source.Status.DENIED else Source.Status.MISSING,
                if (denied) "EACCES" else "ENOENT", el())
        } catch (e: SecurityException) {
            Source("", Source.Status.DENIED, "EACCES", el())
        } catch (e: Throwable) {
            Source("", Source.Status.ERROR, e.javaClass.simpleName, el())
        }
    }

    /** 执行命令，带超时与输出上限；超时强制结束进程 */
    internal fun exec(
        cmd: String,
        timeoutMs: Long = EXEC_TIMEOUT_MS,
        maxBytes: Int = MAX_OUTPUT_BYTES
    ): Source = exec(cmd.trim().split(Regex("\\s+")), timeoutMs, maxBytes)

    internal fun exec(
        argv: List<String>,
        timeoutMs: Long = EXEC_TIMEOUT_MS,
        maxBytes: Int = MAX_OUTPUT_BYTES
    ): Source {
        val t0 = System.nanoTime()
        fun el() = (System.nanoTime() - t0) / 1_000_000
        var proc: Process? = null
        return try {
            val p = ProcessBuilder(argv).redirectErrorStream(true).start()
            proc = p
            val out = arrayOfNulls<ByteArray>(1)
            val err = arrayOfNulls<String>(1)
            val overflow = java.util.concurrent.atomic.AtomicBoolean(false)
            val worker = Thread {
                try {
                    // 多读 1 字节，区分“恰好等于上限”与“确实超限”
                    val limit = maxBytes + 1
                    val buf = ByteArray(limit)
                    var total = 0
                    p.inputStream.use { ins ->
                        while (total < limit) {
                            val r = ins.read(buf, total, minOf(8192, limit - total))
                            if (r <= 0) break
                            total += r
                        }
                    }
                    if (total > maxBytes) overflow.set(true)
                    out[0] = buf.copyOf(minOf(total, maxBytes))
                } catch (t: Throwable) {
                    err[0] = t.javaClass.simpleName
                }
            }
            worker.isDaemon = true
            worker.start()
            worker.join(timeoutMs)
            if (worker.isAlive) {
                runCatching { p.destroyForcibly() }
                return Source("", Source.Status.TIMEOUT, "超时 ${timeoutMs}ms", el())
            }
            // 只有真正读到第 maxBytes+1 字节才算超限
            val truncated = overflow.get()
            if (truncated) runCatching { p.destroyForcibly() }
            // 有界等待，避免子进程不退出时无限阻塞
            val code = runCatching {
                if (p.waitFor(500, java.util.concurrent.TimeUnit.MILLISECONDS)) p.exitValue() else -1
            }.getOrDefault(-1)
            val v = out[0]?.let { String(it) } ?: ""
            val status = when {
                err[0] != null -> Source.Status.ERROR
                v.isBlank() -> Source.Status.EMPTY
                truncated -> Source.Status.TRUNCATED
                else -> Source.Status.OK
            }
            Source(
                v, status,
                err[0] ?: when {
                    truncated -> "输出超限已截断"
                    code != 0 -> "exit=$code"
                    else -> ""
                },
                el()
            )
        } catch (t: Throwable) {
            Source("", Source.Status.ERROR, t.javaClass.simpleName, el())
        } finally {
            runCatching { proc?.destroy() }
        }
    }

    // ---------------- 稳定设备标识 ----------------

    /** 用于关联同一安装环境，不含任何可直接识别个人的信息。 */
    internal fun score(s: Signals, release: String, fingerprint: String): Pair<Int, List<String>> {
        var total = 0
        val hits = mutableListOf<String>()
        fun add(w: Int, name: String) { total += w; hits += name }

        val p = s.propDump.value

        // 1) 虚拟 SIM：真机绝无此项，权重最高
        if (p.contains("persist.radio.vsim")) add(100, "vsim_props")
        if (p.contains("vsim-ril")) add(100, "vsim_ril")

        // 2) 模板级残留
        if (p.contains("[persist.sys.fake_sensor]")) add(60, "fake_sensor_prop")
        if (PRIVATE_OTA.containsMatchIn(p)) add(40, "ota_host_private")

        // 3) 构建指纹自洽（定制 ROM 可能误判，故权重低）
        if (release.isNotEmpty() && fingerprint.isNotEmpty() && !fingerprint.contains(":$release/")) {
            add(30, "fingerprint_mismatch")
        }

        // 4) CPU 拓扑：4×A76 + 4×A55（RK3588 系特征）
        val big = A76.findAll(s.cpuinfo.value).count()
        val little = A55.findAll(s.cpuinfo.value).count()
        if (big >= 4 && little >= 4) add(50, "cpu_4x_a76_4x_a55")

        // 5) 容器痕迹（新镜像已陆续修掉，权重调低，仅作佐证）
        if (s.mounts.value.contains("lxcfs")) add(30, "lxcfs_mount")
        if (s.cgroup.value.contains("name=systemd")) add(30, "cgroup_systemd")

        return total to hits
    }

    private val PRIVATE_OTA =
        Regex("""\[ro\.product\.ota\.host]: \[(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)""")
    private val A76 = Regex("""CPU part\s*:\s*0xd0b""")
    private val A55 = Regex("""CPU part\s*:\s*0xd05""")

    // ---------------- 采集 ----------------

    internal fun levelOf(score: Int): Level = when {
        score >= 100 -> Level.LIKELY      // 虚拟 SIM 级证据，基本可确定
        score >= 50 -> Level.SUSPECT      // 多项弱信号叠加
        else -> Level.CLEAN
    }

}

enum class Level {
    /** 采集完整且未发现证据 */
    CLEAN,
    /** 存在多项弱信号 */
    SUSPECT,
    /** 存在虚拟 SIM 级强证据 */
    LIKELY,
    /** 采集失败或不完整，结论不可用（调用方仍可自行 fail-open） */
    UNKNOWN
}

/** 采集超时上限 */
internal const val EXEC_TIMEOUT_MS = 1500L
/** 单源输出上限，防止 readText 无界读取 */
internal const val MAX_OUTPUT_BYTES = 256 * 1024
/** 异步队列上限 */

/** 单个采集源的结果：值 + 状态 + 错误原因 + 耗时 */
data class Source(
    val value: String = "",
    val status: Status = Status.EMPTY,
    val error: String = "",
    val elapsedMs: Long = 0L
) {
    enum class Status { OK, EMPTY, TRUNCATED, MISSING, DENIED, TIMEOUT, ERROR }
}

data class Signals(
    val propDump: Source = Source(),
    val cpuinfo: Source = Source(),
    val mounts: Source = Source(),
    val cgroup: Source = Source()
) {
    val propText: String get() = propDump.value
    val cpuText: String get() = cpuinfo.value
    val mountsText: String get() = mounts.value
    val cgroupText: String get() = cgroup.value
}

data class GateResult(
    val level: Level,
    val score: Int,
    val signals: List<String>,
    val deviceId: String,
    val model: String,
    val fingerprint: String,
    val checkedAt: Long,
    /** 采集覆盖度 0-100 */
    val coverage: Int = 100,
    /** 采集失败原因，为空表示全部采集源可用 */
    val errors: List<String> = emptyList()
)

/** 低于该覆盖度时，不给 CLEAN */
internal const val MIN_COVERAGE_FOR_CLEAN = 80

internal data class Coverage(val percent: Int, val errors: List<String>, val usable: Boolean)

/** 判断采集是否足以支撑结论。propDump 是主证据源，缺失即不可用。 */
internal fun coverageOf(s: Signals): Coverage {
    val errors = mutableListOf<String>()
    fun credit(src: Source, weight: Int, name: String): Int {
        if (src.status == Source.Status.OK) return weight
        errors += "$name: ${src.status}" + if (src.error.isNotEmpty()) "(${src.error})" else ""
        return 0
    }
    var got = 0
    got += credit(s.propDump, 50, "propDump")
    got += credit(s.cpuinfo, 20, "cpuinfo")
    got += credit(s.mounts, 20, "mounts")
    got += credit(s.cgroup, 10, "cgroup")
    val usable = s.propDump.status == Source.Status.OK && s.propDump.value.contains("]: [")
    return Coverage(got, errors, usable)
}
