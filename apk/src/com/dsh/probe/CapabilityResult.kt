package com.dsh.probe

/**
 * 能力验证结果模型（#88 Phase 1）。
 *
 * 与环境判据（HIT/MISS/INFO）严格分离：
 * - 判据回答「这台设备有没有异常迹象」
 * - 能力结果回答「这项能力在这个环境里能不能声明/发现/调用/跑出数据」
 *
 * 五层与状态按 `docs/architecture/capability-verification-target.md`：
 * declared → discoverable → callable → exercised → sustained
 *
 * 约束：`UNKNOWN`（没观测到）不同于 `FAIL`（观测到不可用），`NOT_RUN` 表示本轮没执行。
 */
data class CapabilityResult(
    val capability: String,
    val layer: String,
    val status: String,
    val evidence: String = "",
    val reason: String = "",
    val elapsedMs: Long = -1
) {
    fun toReportLine(): String {
        val detail = listOf(evidence, reason).filter { it.isNotBlank() }.joinToString("；")
        return "- `${capability}` / ${layer}：**$status**" + if (detail.isNotBlank()) "（$detail）" else ""
    }

    companion object {
        const val DECLARED = "declared"
        const val DISCOVERABLE = "discoverable"
        const val CALLABLE = "callable"
        const val EXERCISED = "exercised"
        const val SUSTAINED = "sustained"

        const val PASS = "PASS"
        const val FAIL = "FAIL"
        const val UNKNOWN = "UNKNOWN"
        const val NOT_RUN = "NOT_RUN"
        const val NOT_APPLICABLE = "NOT_APPLICABLE"
    }
}
