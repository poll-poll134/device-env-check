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
 *  - 采集有超时与输出上限（见 GateCore），不会无界阻塞
 *  - 不抛异常：采集失败时返回 UNKNOWN，由调用方决定 fail-open 还是上报
 *  - CLEAN 只在采集完整且无证据时给出；采集不足一律 UNKNOWN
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
    private const val MAX_PENDING = 2

    private val io = Executors.newSingleThreadExecutor { r ->
        Thread(r, "cloud-phone-gate").apply { isDaemon = true }
    }

    // ---------------- 对外 API ----------------

    /** 同步评估。约 50ms，请勿在主线程调用。 */
    fun evaluate(ctx: Context): GateResult {
        val r = try {
            val s = GateCore.collect()
            val cov = coverageOf(s)
            val (score, hits) = GateCore.score(s, Build.VERSION.RELEASE, Build.FINGERPRINT)
            // 采集不完整时不得伪装成 CLEAN：CLEAN 必须是「确实检查过且没有证据」
            val level = when {
                !cov.usable -> Level.UNKNOWN
                score == 0 && cov.percent < MIN_COVERAGE_FOR_CLEAN -> Level.UNKNOWN
                else -> GateCore.levelOf(score)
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

