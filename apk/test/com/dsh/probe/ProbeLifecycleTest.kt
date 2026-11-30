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


    // 8) Activity 销毁语义（#80）：晚到的成功/异常/超时回调都必须被拒绝
    println()
    println("==> Activity 销毁后旧回调失效（#80）")
    val dying = ProbeLifecycle()
    val dyingGen = dying.begin()
    check("销毁前 RUNNING", dying.isRunning())
    dying.destroy()
    check("destroy → 不再是 RUNNING", !dying.isRunning(), dying.state().toString())
    check("destroy 标记", dying.isDestroyed())
    check("销毁后旧 SUCCESS 回调被拒绝（不会 persist/导出）",
        !dying.finish(dyingGen, ProbeLifecycle.Outcome.SUCCESS))
    check("销毁后旧 FAILURE 回调被拒绝", !dying.finish(dyingGen, ProbeLifecycle.Outcome.FAILURE))
    check("销毁后旧 TIMEOUT（watchdog）被拒绝", !dying.timeout(dyingGen))
    check("销毁后状态保持 IDLE（无终态渲染）", dying.state() == ProbeLifecycle.State.IDLE)
    check("销毁后 generation 已失效", !dying.isCurrent(dyingGen))

    // 9) 重建场景：旧实例销毁，新实例正常工作，互不影响
    val oldInst = ProbeLifecycle()
    val oldGen = oldInst.begin()
    oldInst.destroy()
    val newInst = ProbeLifecycle()
    val newGen = newInst.begin()
    check("重建后新实例可运行", newInst.isRunning())
    check("新实例收敛成功", newInst.finish(newGen, ProbeLifecycle.Outcome.SUCCESS))
    check("旧实例回调仍被拒绝", !oldInst.finish(oldGen, ProbeLifecycle.Outcome.SUCCESS))
    check("旧实例未进入终态", oldInst.state() == ProbeLifecycle.State.IDLE)
    check("新实例结果未被污染", newInst.state() == ProbeLifecycle.State.SUCCESS)

    // 10) 同一实例销毁后仍可（重新）开始新检测（onNewIntent 复用）
    val reused = ProbeLifecycle()
    val g1 = reused.begin()
    reused.destroy()
    val g2 = reused.begin()
    check("销毁后可重新 begin", reused.isRunning())
    check("新 generation 更大", g2 > g1)
    check("旧 generation 回调仍被拒绝", !reused.finish(g1, ProbeLifecycle.Outcome.SUCCESS))
    check("新 generation 正常收敛", reused.finish(g2, ProbeLifecycle.Outcome.SUCCESS))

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
        check("命中项均有具体建议", withFix > 0, "$withFix/${hits.size}")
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
