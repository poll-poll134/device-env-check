package com.yourco.gate

/**
 * 逻辑自测：直接用真实采集到的样本，验证评分分级。
 * 不依赖 Android 运行时（只调纯函数）。
 *
 * 运行：
 *   java -cp out:<kotlin-stdlib.jar> com.yourco.gate.GateSelfTestKt
 */
fun main() {
    var pass = 0
    var fail = 0

    fun check(name: String, cond: Boolean, detail: String = "") {
        if (cond) { pass++; println("  PASS  $name") }
        else { fail++; println("  FAIL  $name  $detail") }
    }

    // ---- 样本 1：实测云机 Galaxy A53 ----
    val cloud = Signals(
        propDump = Source("""
            [persist.radio.vsim.dbg.imei]: [490154203237518]   // 合成测试号
            [persist.radio.vsim.msisdn]: [+8615589068424]
            [gsm.version.ril-impl]: [vsim-ril 1.0]
            [persist.sys.fake_sensor]: [0]
            [ro.product.ota.host]: [192.168.1.1:8888]
        """.trimIndent(), Source.Status.OK),
        cpuinfo = Source((1..8).joinToString("\n") { "processor\t: $it\nCPU part\t: ${if (it <= 4) "0xd05" else "0xd0b"}" }, Source.Status.OK),
        mounts = Source("/dev/block/dm-0 / ext4 ro 0 0", Source.Status.OK),
        cgroup = Source("7:freezer:/", Source.Status.OK)
    )
    val (cs, ch) = GateCore.score(cloud, "14", "samsung/a53xzh/a53x:14/UP1A.231005.007/A5360ZHU7DWK7:user/release-keys")
    check("云机得分 >= 100", cs >= 100, "score=$cs")
    check("云机判定 LIKELY", GateCore.levelOf(cs) == Level.LIKELY)
    check("命中 vsim 两条", ch.contains("vsim_props") && ch.contains("vsim_ril"), ch.toString())

    // ---- 样本 2：实测真机 OnePlus ----
    val real = Signals(
        propDump = Source("""
            [ro.product.ota.host]: []
            [gsm.version.ril-impl]: [Qualcomm RIL 1.0]
        """.trimIndent(), Source.Status.OK),
        cpuinfo = Source((1..8).joinToString("\n") { "processor\t: $it" }, Source.Status.OK),
        mounts = Source("/dev/block/dm-0 / ext4 ro 0 0", Source.Status.OK),
        cgroup = Source("0::/", Source.Status.OK)
    )
    val (rs, rh) = GateCore.score(real, "16", "OnePlus/PJA110/OP5943L1:16/BP2A.250605.015/T.4668907:user/release-keys")
    check("真机得分 0", rs == 0, "score=$rs hits=$rh")
    check("真机判定 CLEAN", GateCore.levelOf(rs) == Level.CLEAN)

    // ---- 样本 3：只有 CPU 拓扑 ----
    val cpuOnly = Signals(
        cpuinfo = Source((1..8).joinToString("\n") { "CPU part\t: ${if (it <= 4) "0xd05" else "0xd0b"}" }, Source.Status.OK)
    )
    val (s3, _) = GateCore.score(cpuOnly, "14", "x/y/z:14/ID/INC:user/release-keys")
    check("仅 CPU 拓扑 -> SUSPECT", GateCore.levelOf(s3) == Level.SUSPECT, "score=$s3")

    // ---- 样本 4：只有指纹不自洽（定制 ROM 可能触发，不应单独定性）----
    val fpOnly = Signals()
    val (s4, _) = GateCore.score(fpOnly, "14", "someone/rom/device:12/ID/INC:user/release-keys")
    check("仅指纹不自洽 -> CLEAN（避免误伤刷机用户）", GateCore.levelOf(s4) == Level.CLEAN, "score=$s4")

    // ---- 样本 5：空数据 → 不可判定，绝不能是 CLEAN ----
    val cov5 = coverageOf(Signals())
    check("空数据采集不可用", !cov5.usable, cov5.toString())
    check("空数据覆盖度 0", cov5.percent == 0, "coverage=${cov5.percent}")

    // ---- 样本 6：主证据源缺失 → UNKNOWN ----
    val partial = Signals(
        propDump = Source("", Source.Status.MISSING, "ENOENT"),
        cpuinfo = Source("processor: 0", Source.Status.OK),
        mounts = Source("/dev x", Source.Status.OK),
        cgroup = Source("0::/", Source.Status.OK)
    )
    check("无 propDump 不可用", !coverageOf(partial).usable)

    // ---- 样本 7：采集完整但无异常 → 才允许 CLEAN ----
    val full = Signals(
        propDump = Source("[ro.build.version.release]: [14]\n[ro.product.model]: [PJA110]", Source.Status.OK),
        cpuinfo = Source("processor\t: 0", Source.Status.OK),
        mounts = Source("/dev/block/dm-0 / ext4 ro 0 0", Source.Status.OK),
        cgroup = Source("5:freezer:/", Source.Status.OK)
    )
    val covFull = coverageOf(full)
    check("完整采集可用", covFull.usable, covFull.toString())
    check("完整采集覆盖度 100", covFull.percent == 100, "coverage=${covFull.percent}")

    // ---- 样本 8：覆盖度不足时不给 CLEAN ----
    val thin = Signals(
        propDump = Source("[ro.build.version.release]: [14]", Source.Status.OK),
        cpuinfo = Source("", Source.Status.EMPTY),
        mounts = Source("", Source.Status.EMPTY),
        cgroup = Source("", Source.Status.EMPTY)
    )
    val covThin = coverageOf(thin)
    check("仅 propDump 覆盖 50", covThin.percent == 50, "coverage=${covThin.percent}")
    check("覆盖 50 < 门槛", 50 < MIN_COVERAGE_FOR_CLEAN)

    // ---- 边界 ----
    check("阈值 99 -> SUSPECT", GateCore.levelOf(99) == Level.SUSPECT)
    check("阈值 100 -> LIKELY", GateCore.levelOf(100) == Level.LIKELY)
    check("阈值 49 -> CLEAN", GateCore.levelOf(49) == Level.CLEAN)

    // ---- 采集可靠性（#13）----
    val timeout = GateCore.exec("/bin/sleep 3", timeoutMs = 200)
    check("子进程超时被终止", timeout.status == Source.Status.TIMEOUT, timeout.toString())
    check("超时耗时受控", timeout.elapsedMs < 1500, "elapsed=${timeout.elapsedMs}")

    val missing = GateCore.read("/definitely/not/here/proc")
    check("缺失文件 -> MISSING", missing.status == Source.Status.MISSING, missing.toString())

    val big = java.io.File.createTempFile("gate-big", ".txt")
    big.writeText("x".repeat(10_000))
    val capped = GateCore.read(big.absolutePath, maxBytes = 1000)
    check("大文件按上限截断", capped.status == Source.Status.TRUNCATED && capped.value.length == 1000,
        "status=${capped.status} len=${capped.value.length}")
    big.delete()

    val empty = java.io.File.createTempFile("gate-empty", ".txt")
    check("空文件 -> EMPTY", GateCore.read(empty.absolutePath).status == Source.Status.EMPTY)
    empty.delete()

    // ---- #26 回归：截断必须传递到结论层 ----
    val bigFile = java.io.File.createTempFile("gate-trunc", ".txt")
    bigFile.writeText("x".repeat(1500))
    val trunc = GateCore.read(bigFile.absolutePath, maxBytes = 1000)
    check("超限文件 -> TRUNCATED", trunc.status == Source.Status.TRUNCATED, trunc.toString())
    check("截断值长度=上限", trunc.value.length == 1000, "len=${trunc.value.length}")

    val exactFile = java.io.File.createTempFile("gate-exact", ".txt")
    exactFile.writeText("y".repeat(1000))
    val exact = GateCore.read(exactFile.absolutePath, maxBytes = 1000)
    check("恰好等于上限 -> OK 而非截断", exact.status == Source.Status.OK, exact.toString())

    val truncSignals = Signals(
        propDump = Source("[a]: [b]", Source.Status.TRUNCATED, "输出超限已截断"),
        cpuinfo = Source("ok", Source.Status.OK),
        mounts = Source("ok", Source.Status.OK),
        cgroup = Source("ok", Source.Status.OK)
    )
    val covTrunc = coverageOf(truncSignals)
    check("截断主证据源不可用", !covTrunc.usable, covTrunc.toString())
    check("截断覆盖度低于完整", covTrunc.percent < 100, "coverage=${covTrunc.percent}")
    bigFile.delete(); exactFile.delete()

    // ---- #26 回归（exec 路径）：恰好等于上限不应误标截断 ----
    run {
        val c = "/bin/sh"
        val sh = java.io.File(c)
        if (sh.exists()) {
            // 输出恰好 100 字节
            val exactOut = GateCore.exec(listOf(c, "-c", "printf 'a%.0s' $(seq 1 100)"), maxBytes = 100)
            check("exec 恰好等于上限 -> OK", exactOut.status == Source.Status.OK,
                "status=${exactOut.status} len=${exactOut.value.length}")
            // 输出 200 字节，上限 100 -> TRUNCATED
            val overOut = GateCore.exec(listOf(c, "-c", "printf 'b%.0s' $(seq 1 200)"), maxBytes = 100)
            check("exec 超限 -> TRUNCATED", overOut.status == Source.Status.TRUNCATED,
                "status=${overOut.status} len=${overOut.value.length}")
            check("exec 截断长度=上限", overOut.value.length == 100, "len=${overOut.value.length}")
        } else {
            println("  SKIP  exec 边界（当前系统无 /bin/sh）")
        }
    }

    // ---- #18 回归：procfs 的 File.length() 为 0，必须仍能读到内容 ----
    val procFile = java.io.File("/proc/self/status")
    if (procFile.exists()) {
        val pr = GateCore.read("/proc/self/status")
        check("procfs 能读到内容", pr.status == Source.Status.OK && pr.value.isNotEmpty(),
            "len(${procFile.length()})=${pr.value.length} status=${pr.status}")
    } else {
        println("  SKIP  procfs 回归（当前系统无 /proc，仅在 Android/Linux 生效）")
    }

    println()
    println("通过 $pass  失败 $fail")
    if (fail > 0) System.exit(1)
}
