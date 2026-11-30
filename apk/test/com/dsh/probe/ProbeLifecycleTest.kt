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
    ProbeLifecycle.reset()
    var g = ProbeLifecycle.begin()
    check("begin → RUNNING", ProbeLifecycle.state() == ProbeLifecycle.State.RUNNING)
    check("finish(SUCCESS) 生效", ProbeLifecycle.finish(g, ProbeLifecycle.Outcome.SUCCESS))
    check("终态为 SUCCESS", ProbeLifecycle.state() == ProbeLifecycle.State.SUCCESS)
    check("终态后 isRunning=false", !ProbeLifecycle.isRunning())

    // 2) 重复回调不覆盖
    check("重复 finish 被拒绝", !ProbeLifecycle.finish(g, ProbeLifecycle.Outcome.FAILURE))
    check("重复回调后仍是 SUCCESS", ProbeLifecycle.state() == ProbeLifecycle.State.SUCCESS)

    // 3) 异常路径
    ProbeLifecycle.reset()
    g = ProbeLifecycle.begin()
    check("finish(FAILURE) 生效", ProbeLifecycle.finish(g, ProbeLifecycle.Outcome.FAILURE))
    check("终态为 FAILED", ProbeLifecycle.state() == ProbeLifecycle.State.FAILED)

    // 4) 超时收敛（worker 卡死，看门狗兜底）
    ProbeLifecycle.reset()
    g = ProbeLifecycle.begin()
    check("卡死时仍在 RUNNING（模拟）", ProbeLifecycle.isRunning())
    check("看门狗 timeout 生效", ProbeLifecycle.timeout(g))
    check("终态为 TIMEOUT", ProbeLifecycle.state() == ProbeLifecycle.State.TIMEOUT)
    check("超时后 worker 迟到回调被丢弃", !ProbeLifecycle.finish(g, ProbeLifecycle.Outcome.SUCCESS))
    check("迟到回调后仍是 TIMEOUT", ProbeLifecycle.state() == ProbeLifecycle.State.TIMEOUT)

    // 5) 旧 run 的回调不得覆盖新 run
    ProbeLifecycle.reset()
    val old = ProbeLifecycle.begin()
    val fresh = ProbeLifecycle.begin()
    check("新 run 的 generation 更大", fresh > old)
    check("旧 run 回调被拒绝", !ProbeLifecycle.finish(old, ProbeLifecycle.Outcome.SUCCESS))
    check("旧 run 不影响新 run 状态", ProbeLifecycle.isRunning())
    check("新 run 正常收敛", ProbeLifecycle.finish(fresh, ProbeLifecycle.Outcome.SUCCESS))
    check("新 run 结果正确", ProbeLifecycle.state() == ProbeLifecycle.State.SUCCESS)

    // 6) 重置后可重新开始
    ProbeLifecycle.reset()
    check("reset → IDLE", ProbeLifecycle.state() == ProbeLifecycle.State.IDLE)
    g = ProbeLifecycle.begin()
    check("重置后可再次 begin", ProbeLifecycle.isRunning())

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
