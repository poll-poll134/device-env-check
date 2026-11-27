package com.yourco.gate

import android.content.Context
import android.os.Build
import android.provider.Settings
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.Executors

/**
 * CloudPhoneGate —— 轻量“环境识别”，不是门禁。
 *
 * 设计目标：
 *  - 零权限、零弹窗、零 UI
 *  - 总耗时 < 50ms（一次 getprop + 三次文件读）
 *  - 永远不抛异常：任何失败都返回 CLEAN（fail-open，绝不误伤真实用户）
 *  - 只回答“像不像”，把处置权留给调用方
 *
 * 用法：
 *   CloudPhoneGate.evaluateAsync(context) { r ->
 *       if (r.level != Level.CLEAN) reportToBackend(r)   // 只上报，不阻断
 *   }
 */
object CloudPhoneGate {

    private const val PREF = "cloud_phone_gate"
    private const val KEY_LAST = "last_result"
    private const val TTL_MS = 24L * 60 * 60 * 1000

    private val io = Executors.newSingleThreadExecutor { r ->
        Thread(r, "cloud-phone-gate").apply { isDaemon = true }
    }

    // ---------------- 对外 API ----------------

    /** 同步评估。约 50ms，请勿在主线程调用。 */
    fun evaluate(ctx: Context): GateResult {
        val r = try {
            val s = collect()
            val cov = coverageOf(s)
            val (score, hits) = score(s, Build.VERSION.RELEASE, Build.FINGERPRINT)
            // 采集不完整时不得伪装成 CLEAN：CLEAN 必须是「确实检查过且没有证据」
            val level = when {
                !cov.usable -> Level.UNKNOWN
                score == 0 && cov.percent < MIN_COVERAGE_FOR_CLEAN -> Level.UNKNOWN
                else -> levelOf(score)
            }
            GateResult(
                level = level,
                score = score,
                signals = hits,
                deviceId = deviceId(ctx),
                model = Build.MODEL ?: "",
                fingerprint = Build.FINGERPRINT ?: "",
                checkedAt = System.currentTimeMillis(),
                coverage = cov.percent,
                errors = cov.errors
            )
        } catch (t: Throwable) {
            emptyResult(ctx, "evaluate: " + t.javaClass.simpleName)
        }
        runCatching { save(ctx, r) }
        return r
    }

    private val pending = java.util.concurrent.atomic.AtomicInteger(0)

    /**
     * 异步评估，结果在后台线程回调。
     * 队列有上限：排队过多时立即回调 UNKNOWN，避免单线程被永久阻塞的任务拖死。
     */
    fun evaluateAsync(ctx: Context, cb: (GateResult) -> Unit) {
        val app = ctx.applicationContext
        if (pending.incrementAndGet() > MAX_PENDING) {
            pending.decrementAndGet()
            runCatching {
                cb(GateResult(
                    level = Level.UNKNOWN, score = 0, signals = emptyList(),
                    deviceId = "", model = Build.MODEL ?: "", fingerprint = Build.FINGERPRINT ?: "",
                    checkedAt = System.currentTimeMillis(), coverage = 0,
                    errors = listOf("队列已满，本次评估被拒绝")
                ))
            }
            return
        }
        io.execute {
            try {
                val r = evaluate(app)
                runCatching { cb(r) }
            } finally {
                pending.decrementAndGet()
            }
        }
    }

    /** 读缓存（24 小时内有效），没有则返回 null。 */
    fun cached(ctx: Context): GateResult? = runCatching {
        val sp = ctx.getSharedPreferences(PREF, Context.MODE_PRIVATE)
        val raw = sp.getString(KEY_LAST, null) ?: return null
        val p = raw.split('\u0001')
        if (p.size < 9) return null
        val at = p[6].toLongOrNull() ?: return null
        if (System.currentTimeMillis() - at > TTL_MS) return null
        GateResult(
            level = Level.valueOf(p[0]),
            score = p[1].toIntOrNull() ?: 0,
            signals = if (p[2].isEmpty()) emptyList() else p[2].split(','),
            deviceId = p[3],
            model = p[4],
            fingerprint = p[5],
            checkedAt = at,
            coverage = p[7].toIntOrNull() ?: 0,
            errors = if (p[8].isEmpty()) emptyList() else p[8].split(',')
        )
    }.getOrNull()

    // ---------------- 纯逻辑（可单测） ----------------

    internal fun levelOf(score: Int): Level = when {
        score >= 100 -> Level.LIKELY      // 虚拟 SIM 级证据，基本可确定
        score >= 50 -> Level.SUSPECT      // 多项弱信号叠加
        else -> Level.CLEAN
    }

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
                if (total >= maxBytes) truncated = true
            }
            val v = String(buf, 0, total)
            Source(
                v, if (v.isBlank()) Source.Status.EMPTY else Source.Status.OK,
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
            val worker = Thread {
                try {
                    val buf = ByteArray(maxBytes)
                    var total = 0
                    p.inputStream.use { ins ->
                        while (total < maxBytes) {
                            val r = ins.read(buf, total, minOf(8192, maxBytes - total))
                            if (r <= 0) break
                            total += r
                        }
                    }
                    out[0] = buf.copyOf(total)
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
            val truncated = (out[0]?.size ?: 0) >= maxBytes
            if (truncated) runCatching { p.destroyForcibly() }
            // 有界等待，避免子进程不退出时无限阻塞
            val code = runCatching {
                if (p.waitFor(500, java.util.concurrent.TimeUnit.MILLISECONDS)) p.exitValue() else -1
            }.getOrDefault(-1)
            val v = out[0]?.let { String(it) } ?: ""
            val status = when {
                err[0] != null -> Source.Status.ERROR
                v.isBlank() -> Source.Status.EMPTY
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
    private fun deviceId(ctx: Context): String = runCatching {
        val androidId = Settings.Secure.getString(ctx.contentResolver, Settings.Secure.ANDROID_ID) ?: ""
        val raw = "$androidId|${Build.FINGERPRINT}|${Build.MODEL}|${Build.BOARD}"
        MessageDigest.getInstance("SHA-256")
            .digest(raw.toByteArray())
            .joinToString("") { "%02x".format(it) }
            .substring(0, 32)
    }.getOrDefault("")

    // ---------------- 缓存 ----------------

    private fun save(ctx: Context, r: GateResult) {
        ctx.getSharedPreferences(PREF, Context.MODE_PRIVATE).edit()
            .putString(
                KEY_LAST,
                listOf(
                    r.level.name, r.score.toString(), r.signals.joinToString(","),
                    r.deviceId, r.model, r.fingerprint, r.checkedAt.toString(),
                    r.coverage.toString(), r.errors.joinToString(",")
                ).joinToString("\u0001")
            ).apply()
    }

    private fun emptyResult(ctx: Context, why: String) = GateResult(
        level = Level.UNKNOWN, score = 0, signals = emptyList(),
        deviceId = runCatching { deviceId(ctx) }.getOrDefault(""),
        model = Build.MODEL ?: "", fingerprint = Build.FINGERPRINT ?: "",
        checkedAt = System.currentTimeMillis(),
        coverage = 0, errors = listOf(why)
    )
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
private const val MAX_PENDING = 2

/** 单个采集源的结果：值 + 状态 + 错误原因 + 耗时 */
data class Source(
    val value: String = "",
    val status: Status = Status.EMPTY,
    val error: String = "",
    val elapsedMs: Long = 0L
) {
    enum class Status { OK, EMPTY, MISSING, DENIED, TIMEOUT, ERROR }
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
