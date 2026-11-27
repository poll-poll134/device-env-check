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
            val (score, hits) = score(s, Build.VERSION.RELEASE, Build.FINGERPRINT)
            GateResult(
                level = levelOf(score),
                score = score,
                signals = hits,
                deviceId = deviceId(ctx),
                model = Build.MODEL ?: "",
                fingerprint = Build.FINGERPRINT ?: "",
                checkedAt = System.currentTimeMillis()
            )
        } catch (t: Throwable) {
            emptyResult(ctx)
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
        if (p.size < 7) return null
        val at = p[6].toLongOrNull() ?: return null
        if (System.currentTimeMillis() - at > TTL_MS) return null
        GateResult(
            level = Level.valueOf(p[0]),
            score = p[1].toIntOrNull() ?: 0,
            signals = if (p[2].isEmpty()) emptyList() else p[2].split(','),
            deviceId = p[3],
            model = p[4],
            fingerprint = p[5],
            checkedAt = at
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
                    r.deviceId, r.model, r.fingerprint, r.checkedAt.toString()
                ).joinToString("\u0001")
            ).apply()
    }

    private fun emptyResult(ctx: Context) = GateResult(
        level = Level.CLEAN, score = 0, signals = emptyList(),
        deviceId = runCatching { deviceId(ctx) }.getOrDefault(""),
        model = Build.MODEL ?: "", fingerprint = Build.FINGERPRINT ?: "",
        checkedAt = System.currentTimeMillis()
    )
}

enum class Level { CLEAN, SUSPECT, LIKELY }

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
    val checkedAt: Long
)
