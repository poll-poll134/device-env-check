package com.dsh.probe

/**
 * 首页信息架构（v1.6.1 起）：
 *
 * App 只呈现**已确认的结论**；未知 / 证据不足 / 采集不到属于产品自身的
 * 覆盖缺陷，不在首页展示，完整清单保留在导出报告的「数据质量」段中。
 *
 * 见 docs/design/ui-confirmed-findings.md。
 */
object UiSummary {
    /**
     * 身份冲突是已确认的、可行动结论：有冲突才显示，且只列冲突事实。
     * 没有冲突时不显示任何「证据不足」数字，避免把采集缺陷当成用户结论。
     */
    fun conflictHeadline(cons: Consistency.Summary): String? {
        if (cons.conflict <= 0) return null
        val facts = cons.conflicts.joinToString("、") { it.fact }
        return "发现 ${cons.conflict} 项身份冲突：$facts"
    }

    /**
     * 能力验证摘要（#88）：只在有失败/异常时提示；正常不占用首页空间。
     * UNKNOWN / NOT_APPLICABLE 不提示（未观测不等于失败）。
     */
    fun capabilityHeadline(caps: List<CapabilityResult>): String? {
        // NOT_RUN（无权限）/ UNKNOWN（未观测）/ NOT_APPLICABLE（无此能力）都不算异常
        val bad = caps.filter { it.status == CapabilityResult.FAIL }
        if (bad.isEmpty()) return null
        val names = bad.map { "${it.capability}/${it.layer}" }.distinct()
        return "能力异常 ${bad.size} 项：" + names.joinToString("、")
    }
}
