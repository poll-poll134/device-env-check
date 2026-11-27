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

    /** 异步评估，结果在后台线程回调。 */
    fun evaluateAsync(ctx: Context, cb: (GateResult) -> Unit) {
        val app = ctx.applicationContext
        io.execute { runCatching { cb(evaluate(app)) } }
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

        val p = s.propDump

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
        val big = A76.findAll(s.cpuinfo).count()
        val little = A55.findAll(s.cpuinfo).count()
        if (big >= 4 && little >= 4) add(50, "cpu_4x_a76_4x_a55")

        // 5) 容器痕迹（新镜像已陆续修掉，权重调低，仅作佐证）
        if (s.mounts.contains("lxcfs")) add(30, "lxcfs_mount")
        if (s.cgroup.contains("name=systemd")) add(30, "cgroup_systemd")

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

    private fun read(path: String): String =
        runCatching { File(path).readText() }.getOrDefault("")

    private fun exec(cmd: String): String = runCatching {
        val p = ProcessBuilder(cmd).redirectErrorStream(true).start()
        val text = p.inputStream.bufferedReader().use { it.readText() }
        p.waitFor()
        text
    }.getOrDefault("")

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

data class Signals(
    val propDump: String = "",
    val cpuinfo: String = "",
    val mounts: String = "",
    val cgroup: String = ""
)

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
    var got = 0
    val hasProps = s.propDump.isNotBlank() && s.propDump.contains("]: [")
    if (hasProps) got += 50 else errors += "propDump 为空或不可读"
    if (s.cpuinfo.isNotBlank()) got += 20 else errors += "cpuinfo 为空"
    if (s.mounts.isNotBlank()) got += 20 else errors += "mounts 为空"
    if (s.cgroup.isNotBlank()) got += 10 else errors += "cgroup 为空"
    return Coverage(got, errors, usable = hasProps)
}
