package com.dsh.probe

/**
 * GPU 图形能力（#88 graphics）。
 *
 * 复用 `GPU_EGL` 采集（EGL 初始化 → 上下文 → pbuffer → glClear → 读像素）：
 * - declared：设备声明的 GLES 版本可读
 * - callable：EGL 初始化 + 创建上下文成功
 * - exercised：离屏渲染并**读回期望颜色**（真的画出来，而不是只建上下文）
 *
 * 不伪造：任一步失败都按层归因，不用 UNKNOWN 掩盖观测到的失败。
 */
object GraphicsCapability {

    private fun field(raw: String, key: String): String? =
        raw.split(" ").firstOrNull { it.startsWith("$key=") }?.substringAfter("=")

    fun evaluate(kv: Map<String, String>, elapsedMs: Long = -1L): List<CapabilityResult> {
        val raw = (kv["GPU_EGL"] ?: "").trim()
        val cap = "graphics.egl"
        if (raw.isEmpty()) {
            return listOf(
                CapabilityResult(cap, CapabilityResult.DECLARED, CapabilityResult.UNKNOWN,
                    reason = "not_collected"),
                CapabilityResult(cap, CapabilityResult.CALLABLE, CapabilityResult.UNKNOWN,
                    reason = "not_collected"),
                CapabilityResult(cap, CapabilityResult.EXERCISED, CapabilityResult.UNKNOWN,
                    reason = "not_collected")
            )
        }
        if (raw.startsWith("ERR:")) {
            return listOf(
                CapabilityResult(cap, CapabilityResult.DECLARED, CapabilityResult.UNKNOWN,
                    evidence = raw.take(80), reason = "collection_error"),
                CapabilityResult(cap, CapabilityResult.CALLABLE, CapabilityResult.UNKNOWN,
                    evidence = raw.take(80), reason = "collection_error"),
                CapabilityResult(cap, CapabilityResult.EXERCISED, CapabilityResult.UNKNOWN,
                    reason = "collection_error")
            )
        }

        val gl = field(raw, "gl")
        val declared = when {
            gl == null -> CapabilityResult.UNKNOWN
            gl == "?" -> CapabilityResult.UNKNOWN      // 采集器读不到 GLES 版本（Codex P2）
            gl.startsWith("ERR:") -> CapabilityResult.UNKNOWN
            else -> CapabilityResult.PASS
        }
        val ctxOk = field(raw, "ctx") == "OK"
        val callable = when {
            ctxOk -> CapabilityResult.PASS
            field(raw, "egl_init") == "NO_DISPLAY" -> CapabilityResult.FAIL
            field(raw, "egl_init")?.startsWith("FAIL") == true -> CapabilityResult.FAIL
            field(raw, "config") == "FAIL" -> CapabilityResult.FAIL
            field(raw, "ctx") == "FAIL" -> CapabilityResult.FAIL
            else -> CapabilityResult.UNKNOWN
        }
        val clear = field(raw, "clear")
        val exercised = when {
            clear == "OK" -> CapabilityResult.PASS
            clear == "MISMATCH" -> CapabilityResult.FAIL
            callable == CapabilityResult.PASS -> CapabilityResult.FAIL
            else -> CapabilityResult.UNKNOWN
        }
        return listOf(
            CapabilityResult(cap, CapabilityResult.DECLARED, declared,
                evidence = "gl=" + (gl ?: "?"),
                reason = if (declared == CapabilityResult.UNKNOWN) "gl_version_unreadable" else ""),
            CapabilityResult(cap, CapabilityResult.CALLABLE, callable,
                evidence = "egl_init=" + (field(raw, "egl_init") ?: "?") +
                        " ctx=" + (field(raw, "ctx") ?: "?"),
                reason = if (callable == CapabilityResult.FAIL) "egl_context_failed" else ""),
            CapabilityResult(cap, CapabilityResult.EXERCISED, exercised,
                evidence = "clear=" + (clear ?: "?") + " px=" + (field(raw, "px") ?: "?"),
                reason = when (exercised) {
                    CapabilityResult.FAIL -> "render_mismatch"
                    CapabilityResult.UNKNOWN -> "render_not_reached"
                    else -> ""
                },
                elapsedMs = elapsedMs)
        )
    }
}
