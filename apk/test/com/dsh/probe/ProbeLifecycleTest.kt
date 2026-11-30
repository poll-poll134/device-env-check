package com.dsh.probe

import java.io.File

/**
 * 检测生命周期回归测试（#77）
 *
 * 验证：成功、异常、超时、卡死数据源、重复/过期回调 —— 都必须收敛到唯一终态，
 * 不允许留在 RUNNING（即 UI 无限转圈）。
 */
private var fails = 0

private fun check(name: String, cond: Boolean, detail: String = "") {
    if (cond) {
        println("  PASS  $name")
    } else {
        println("  FAIL  $name  $detail")
        fails++
    }
}

/**
 * #80：用真实状态机执行排队中的旧回调，并观察共享文件、导出和 UI 副作用。
 * 队列可控，因此不依赖 sleep 或线程调度；这不是 Android Activity 重建实测。
 */
private fun destroyedCallbacksDoNotWrite() {
    println("==> Activity 销毁后的晚到回调（#80）")
    val dir = java.nio.file.Files.createTempDirectory("probe-lifecycle-").toFile()
    try {
        for (outcome in ProbeLifecycle.Outcome.values()) {
            val oldActivity = ProbeLifecycle()
            val replacement = ProbeLifecycle()
            val oldGen = oldActivity.begin()
            val newGen = replacement.begin()
            val probe = File(dir, "probe.txt")
            val exports = mutableListOf<String>()
            val renders = mutableListOf<String>()
            var watchdogWrites = 0

            // 模拟回调已排队，或 worker 忽略取消、在清队列之后才返回。
            val lateCallback = {
                if (outcome == ProbeLifecycle.Outcome.TIMEOUT && oldActivity.isCurrent(oldGen)) {
                    watchdogWrites++
                }
                if (oldActivity.finish(oldGen, outcome)) {
                    probe.writeText("old:$outcome")
                    exports.add("old:$outcome")
                    renders.add("old:$outcome")
                }
            }

            oldActivity.destroy()
            check("销毁 A 不作废 B（$outcome）", replacement.isCurrent(newGen))
            if (replacement.finish(newGen, ProbeLifecycle.Outcome.SUCCESS)) {
                probe.writeText("replacement:success")
                exports.add("replacement:success")
                renders.add("replacement:success")
            }
            check("新实例先完成并写入共享结果（$outcome）",
                probe.readText() == "replacement:success")

            lateCallback()
            lateCallback() // 同一旧回调重复投递也不得产生副作用。
            check("旧 $outcome 回调不覆盖新结果", probe.readText() == "replacement:success")
            check("旧 $outcome 回调不重复导出", exports == listOf("replacement:success"))
            check("旧 $outcome 回调不更新旧界面", renders == listOf("replacement:success"))
            check("销毁后 watchdog 不再写部分采集数据（$outcome）", watchdogWrites == 0)
            check("拒绝晚到 $outcome 后仍为 DESTROYED",
                oldActivity.state() == ProbeLifecycle.State.DESTROYED)
        }
    } finally {
        dir.deleteRecursively()
    }

    val destroyed = ProbeLifecycle()
    val pendingGen = destroyed.begin()
    destroyed.destroy()
    val destroyedGen = destroyed.generation()
    destroyed.destroy()
    check("destroy 幂等", destroyed.generation() == destroyedGen && destroyed.isDestroyed())
    check("销毁后旧 generation 无效", !destroyed.isCurrent(pendingGen))
    check("销毁不触发终态 UI 自愈", !destroyed.isRunning() && !destroyed.isTerminal())
    destroyed.reset()
    check("reset 不能复活已销毁的实例", destroyed.isDestroyed())
    val attemptedGen = destroyed.begin()
    check("迟到的开始操作不能复活已销毁实例", destroyed.isDestroyed() && !destroyed.isRunning())
    check("销毁后的 begin token 不能完成", !destroyed.finish(attemptedGen, ProbeLifecycle.Outcome.SUCCESS))

    val idle = ProbeLifecycle()
    idle.destroy()
    idle.reset()
    idle.begin()
    check("尚未检测的 Activity 销毁后也不会复活", idle.isDestroyed())

    val completed = ProbeLifecycle()
    val completedGen = completed.begin()
    completed.finish(completedGen, ProbeLifecycle.Outcome.SUCCESS)
    completed.destroy()
    check("成功后销毁不再被视为可渲染的终态", completed.isDestroyed() && !completed.isTerminal())

    val live = ProbeLifecycle()
    val failedGen = live.begin()
    check("其他存活实例仍能报告失败", live.finish(failedGen, ProbeLifecycle.Outcome.FAILURE))
    val retryGen = live.begin()
    check("存活实例失败后重试仍可成功", live.finish(retryGen, ProbeLifecycle.Outcome.SUCCESS))
    check("重试后拒绝失败 run 的迟到回调", !live.finish(failedGen, ProbeLifecycle.Outcome.TIMEOUT))
}

fun main() {
    println("==> 检测生命周期状态机")

    // 1) 正常成功
    val lc = ProbeLifecycle()
    var g = lc.begin()
    check("begin → RUNNING", lc.state() == ProbeLifecycle.State.RUNNING)
    check("finish(SUCCESS) 生效", lc.finish(g, ProbeLifecycle.Outcome.SUCCESS))
    check("终态为 SUCCESS", lc.state() == ProbeLifecycle.State.SUCCESS)
    check("终态后 isRunning=false", !lc.isRunning())

    // 2) 重复回调不覆盖
    check("重复 finish 被拒绝", !lc.finish(g, ProbeLifecycle.Outcome.FAILURE))
    check("重复回调后仍是 SUCCESS", lc.state() == ProbeLifecycle.State.SUCCESS)

    // 3) 异常路径
    lc.reset()
    g = lc.begin()
    check("finish(FAILURE) 生效", lc.finish(g, ProbeLifecycle.Outcome.FAILURE))
    check("终态为 FAILED", lc.state() == ProbeLifecycle.State.FAILED)

    // 4) 超时收敛（worker 卡死，看门狗兜底）
    lc.reset()
    g = lc.begin()
    check("卡死时仍在 RUNNING（模拟）", lc.isRunning())
    check("看门狗 timeout 生效", lc.timeout(g))
    check("终态为 TIMEOUT", lc.state() == ProbeLifecycle.State.TIMEOUT)
    check("超时后 worker 迟到回调被丢弃", !lc.finish(g, ProbeLifecycle.Outcome.SUCCESS))
    check("迟到回调后仍是 TIMEOUT", lc.state() == ProbeLifecycle.State.TIMEOUT)

    // 5) 旧 run 的回调不得覆盖新 run
    lc.reset()
    val old = lc.begin()
    val fresh = lc.begin()
    check("新 run 的 generation 更大", fresh > old)
    check("旧 run 回调被拒绝", !lc.finish(old, ProbeLifecycle.Outcome.SUCCESS))
    check("旧 run 不影响新 run 状态", lc.isRunning())
    check("新 run 正常收敛", lc.finish(fresh, ProbeLifecycle.Outcome.SUCCESS))
    check("新 run 结果正确", lc.state() == ProbeLifecycle.State.SUCCESS)

    // 6) 重置后可重新开始
    lc.reset()
    check("reset → IDLE", lc.state() == ProbeLifecycle.State.IDLE)
    g = lc.begin()
    check("重置后可再次 begin", lc.isRunning())

    // 7) 多实例隔离（Codex P2）：两个 Activity 各自独立，互不作废
    val instA = ProbeLifecycle()
    val instB = ProbeLifecycle()
    val genA = instA.begin()
    val genB = instB.begin()
    check("B 开始后 A 仍在 RUNNING", instA.isRunning(), instA.state().toString())
    check("A 的 generate 未被 B 作废", instA.isCurrent(genA))
    check("A 可正常收敛", instA.finish(genA, ProbeLifecycle.Outcome.SUCCESS))
    check("B 不受 A 影响仍在 RUNNING", instB.isRunning())
    check("B 可正常收敛", instB.finish(genB, ProbeLifecycle.Outcome.TIMEOUT))
    check("两实例终态互不干扰",
        instA.state() == ProbeLifecycle.State.SUCCESS && instB.state() == ProbeLifecycle.State.TIMEOUT)

    println()
    destroyedCallbacksDoNotWrite()

    println()
    println("==> 导出台账（Codex P2：失败重试必须重新导出）")
    val ef = ExportFlow()
    ef.begin()
    check("开始导出后 pending", ef.isPending())
    ef.failed()
    check("导出失败后仍保持 pending（可重试导出）", ef.isPending())
    ef.begin()
    check("重试导出仍在 pending", ef.isPending())
    ef.succeeded()
    check("导出成功后清除 pending", !ef.isPending())
    ef.reset()
    check("reset 清除 pending", !ef.isPending())

    println()
    println("==> 导出报告：修复建议数据（#77 附带）")

    val fixture = File("tests/fixtures/probe-cloud-redmi.txt")
    if (!fixture.exists()) {
        println("  SKIP  缺少 Redmi 样本")
    } else {
        val kv = LinkedHashMap<String, String>()
        fixture.readLines().forEach { line ->
            val i = line.indexOf('=')
            if (i > 0) kv[line.substring(0, i)] = line.substring(i + 1)
        }
        val r = Scorer.score(kv)
        val rep = ReportContent.render(kv, r)
        check("报告含「修复建议（按优先级）」章节", rep.contains("## 修复建议（按优先级）"))
        check("检出明细含「修复建议」列", rep.contains("| ID | 检测项 | 实测 | 修复建议 |"))
        val hits = r.items.filter { it.verdict == "HIT" }
        check("确有命中项（前提）", hits.isNotEmpty(), hits.size.toString())
        val withFix = hits.count { Suggestions.has(it.id) }
        check("命中项均有具体建议", withFix == hits.size, "$withFix/${hits.size}")
        check("建议不含占位空串", hits.all { Suggestions.fixOf(it.id).isNotBlank() })
        // 抽样核对与 Python 侧同源
        check("I04 建议与 CLI 一致",
            Suggestions.fixOf("I04") == "直接删除该属性（原厂机型没有这个 key）",
            Suggestions.fixOf("I04"))
        check("I05 建议与 CLI 一致",
            Suggestions.fixOf("I05").contains("persist.vendor.radio.dbg"),
            Suggestions.fixOf("I05"))
        check("未登记项有兜底建议",
            Suggestions.fixOf("ZZ99") == Suggestions.FALLBACK, Suggestions.fixOf("ZZ99"))
        // 报告仍保留完整证据三段
        check("报告保留设备画像/身份一致性/数据质量",
            rep.contains("设备画像（观察事实）") &&
                    rep.contains("身份多来源一致性（不计分）") &&
                    rep.contains("## 数据质量"))
    }

    println()
    if (fails > 0) {
        println("[FAIL] $fails 项")
        System.exit(1)
    }
    println("[PASS] 检测生命周期与修复建议测试通过")
}
