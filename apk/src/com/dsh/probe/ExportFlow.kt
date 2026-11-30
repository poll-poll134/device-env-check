package com.dsh.probe

/**
 * 无人值守导出流程状态（#77 / Codex review P2）
 *
 * 缺陷：导出失败后点「重试」只重新检测，因 export 意图已被消费，第二次不会再导出，
 * 存储问题恢复后也无法补导出。
 *
 * 规则：
 * - `begin()` 进入待导出；失败时保持 pending，允许直接重试导出
 * - `succeeded()` 清除 pending
 * - 每个 Activity 持有一份（实例隔离）
 */
class ExportFlow {

    private var pending = false

    @Synchronized
    fun begin() {
        pending = true
    }

    @Synchronized
    fun succeeded() {
        pending = false
    }

    @Synchronized
    fun failed() {
        // 失败不清理：保持待导出，重试时直接重新导出而不是重新检测
        pending = true
    }

    @Synchronized
    fun isPending(): Boolean = pending

    @Synchronized
    fun reset() {
        pending = false
    }
}
