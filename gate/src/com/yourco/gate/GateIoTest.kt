package com.yourco.gate

import java.io.File

/**
 * read()/exec() 的 I/O 行为自测（纯 JVM，不依赖 Android）。
 *
 * 这两者才是 Gate 真正的采集代码：判定逻辑有 GateSelfTest 覆盖，但采集从未被测过。
 * 本测试固定 #18/#26 的修复语义：
 *  - procfs 的 length() 不可信 → 必须读到 EOF
 *  - 恰好等于上限不能判为截断；多 1 字节才算截断
 *  - 超时必须强制结束子进程
 */
fun main() {
    var pass = 0
    var fail = 0
    val dir = File(System.getProperty("java.io.tmpdir"), "gate-io-test-${System.nanoTime()}")
    dir.mkdirs()

    fun check(name: String, ok: Boolean, detail: String = "") {
        if (ok) { pass++; println("  PASS  $name") }
        else { fail++; println("  FAIL  $name  $detail") }
    }

    fun file(name: String, content: String) = File(dir, name).apply { writeText(content) }

    // ---------- read(): 状态区分 ----------
    val missing = GateCore.read(File(dir, "nope.txt").path)
    check("read 缺失 → MISSING", missing.status == Source.Status.MISSING, "got=${missing.status}")

    val empty = GateCore.read(file("empty.txt", "").path)
    check("read 空文件 → EMPTY", empty.status == Source.Status.EMPTY, "got=${empty.status}")

    val blank = GateCore.read(file("blank.txt", "   \n\t\n").path)
    check("read 全空白 → EMPTY", blank.status == Source.Status.EMPTY, "got=${blank.status}")

    val normal = GateCore.read(file("ok.txt", "hello-proc").path)
    check("read 正常 → OK 且内容一致",
        normal.status == Source.Status.OK && normal.value == "hello-proc",
        "got=${normal.status}/${normal.value}")

    // ---------- read(): 截断边界（#26）----------
    val exact = GateCore.read(file("exact.txt", "0123456789abcdef").path, maxBytes = 16)
    check("read 恰好 16 字节 → OK（不误判截断）",
        exact.status == Source.Status.OK && exact.value.length == 16,
        "got=${exact.status}/${exact.value.length}")

    val over = GateCore.read(file("over.txt", "0123456789abcdefg").path, maxBytes = 16)
    check("read 17 字节 → TRUNCATED 且截到 16",
        over.status == Source.Status.TRUNCATED && over.value.length == 16,
        "got=${over.status}/${over.value.length}")

    val big = GateCore.read(file("big.txt", "x".repeat(5000)).path, maxBytes = 100)
    check("read 5000 字节 → TRUNCATED/100",
        big.status == Source.Status.TRUNCATED && big.value.length == 100,
        "got=${big.status}/${big.value.length}")

    val dirSrc = GateCore.read(dir.path, maxBytes = 16)
    check("read 目录 → MISSING/ERROR（不崩溃）",
        dirSrc.status == Source.Status.MISSING || dirSrc.status == Source.Status.ERROR,
        "got=${dirSrc.status}")

    // 权限拒绝：以 root 运行时无法模拟，跳过
    val deniedFile = file("denied.txt", "secret").apply { setReadable(false, false) }
    if (!deniedFile.canRead()) {
        val denied = GateCore.read(deniedFile.path)
        check("read 无权限 → DENIED", denied.status == Source.Status.DENIED, "got=${denied.status}")
    } else {
        println("  SKIP  read 无权限（当前用户可读，跳过）")
    }
    deniedFile.setReadable(true, false)

    // ---------- exec(): 状态区分 ----------
    val echo = GateCore.exec(listOf("sh", "-c", "printf hello"))
    check("exec 正常 → OK 且内容一致",
        echo.status == Source.Status.OK && echo.value == "hello",
        "got=${echo.status}/${echo.value}")

    val echoExact = GateCore.exec(listOf("sh", "-c", "printf 0123456789abcdef"), maxBytes = 16)
    check("exec 恰好 16 字节 → OK（不误判截断）",
        echoExact.status == Source.Status.OK && echoExact.value.length == 16,
        "got=${echoExact.status}/${echoExact.value.length}")

    val echoOver = GateCore.exec(listOf("sh", "-c", "printf 0123456789abcdefg"), maxBytes = 16)
    check("exec 17 字节 → TRUNCATED 且截到 16",
        echoOver.status == Source.Status.TRUNCATED && echoOver.value.length == 16,
        "got=${echoOver.status}/${echoOver.value.length}")

    val quiet = GateCore.exec(listOf("sh", "-c", "true"))
    check("exec 无输出 → EMPTY", quiet.status == Source.Status.EMPTY, "got=${quiet.status}")

    val nonzero = GateCore.exec(listOf("sh", "-c", "exit 3"))
    check("exec 非零退出 → detail 带 exit=3",
        nonzero.error.contains("exit=3"), "got=${nonzero.error}")

    val timedOut = GateCore.exec(listOf("sh", "-c", "sleep 5"), timeoutMs = 200)
    check("exec 超时 → TIMEOUT 且快速返回",
        timedOut.status == Source.Status.TIMEOUT && timedOut.elapsedMs < 3000,
        "got=${timedOut.status}/${timedOut.elapsedMs}ms")

    val noBin = GateCore.exec(listOf("/definitely/not/a/binary"))
    check("exec 不存在的程序 → ERROR（不崩溃）",
        noBin.status == Source.Status.ERROR, "got=${noBin.status}")

    dir.deleteRecursively()

    println()
    println("通过 $pass  失败 $fail")
    if (fail > 0) System.exit(1)
}
