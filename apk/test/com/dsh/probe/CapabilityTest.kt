import com.dsh.probe.CapabilityResult
import com.dsh.probe.SensorCapability

/** 能力验证（#88 Phase 1）回归：传感器三层状态语义 */
private var fails = 0
private var checksRun = 0

private fun check(name: String, cond: Boolean, detail: String = "") {
    
    checksRun++
if (cond) println("  PASS  $name") else { println("  FAIL  $name  $detail"); fails++ }
}

private fun byKey(rs: List<CapabilityResult>, cap: String, layer: String) =
    rs.firstOrNull { it.capability == cap && it.layer == layer }

fun main() {
    println("==> 传感器能力分层（#88 Phase 1）")

    // 1) 真实云机样本：有数据 → PASS
    val ok = mapOf(
        "SEN_LIST" to "1/LSM6DSOTR Accelerometer@STM | 4/LSM6DSOTR Gyroscope@STM",
        "M_SENSOR_NOISE" to "regA=true regG=true accel_n=4 accel_std=0.000226,0.000845,0.003653 gyro_n=5 gyro_std=0.000100,0.000200,0.000300"
    )
    val r1 = SensorCapability.evaluate(ok, 2100)
    check("accel declared=PASS", byKey(r1, "sensor.accel", "declared")?.status == "PASS")
    check("accel callable=PASS", byKey(r1, "sensor.accel", "callable")?.status == "PASS")
    check("accel exercised=PASS", byKey(r1, "sensor.accel", "exercised")?.status == "PASS")
    check("gyro exercised=PASS", byKey(r1, "sensor.gyro", "exercised")?.status == "PASS")
    check("evidence 含样本数与 std",
        byKey(r1, "sensor.accel", "exercised")?.evidence?.contains("accel_n=4") == true)
    check("elapsedMs 透传", byKey(r1, "sensor.accel", "exercised")?.elapsedMs == 2100L)

    // 2) 真机零权限样本：注册成功但 0 样本 → exercised=FAIL(no_samples)，不是 UNKNOWN
    val zero = mapOf("M_SENSOR_NOISE" to "regA=true regG=true accel_n=0 accel_std=n/a gyro_n=0 gyro_std=n/a")
    val r2 = SensorCapability.evaluate(zero)
    check("0 样本 → exercised=FAIL", byKey(r2, "sensor.accel", "exercised")?.status == "FAIL")
    check("0 样本 reason=no_samples", byKey(r2, "sensor.accel", "exercised")?.reason == "no_samples")
    check("callable 仍为 PASS", byKey(r2, "sensor.accel", "callable")?.status == "PASS")

    // 3) 无传感器 → NOT_APPLICABLE / UNKNOWN（不是 FAIL）
    val none = mapOf("M_SENSOR_NOISE" to "no-sensor", "SEN_LIST" to "")
    val r3 = SensorCapability.evaluate(none)
    check("无传感器 declared=NOT_APPLICABLE", byKey(r3, "sensor.accel", "declared")?.status == "NOT_APPLICABLE")
    check("无传感器 exercised=UNKNOWN", byKey(r3, "sensor.accel", "exercised")?.status == "UNKNOWN")
    check("无传感器不是 FAIL",
        r3.none { it.status == "FAIL" }, r3.toString())

    // 4) 未采集 → UNKNOWN(not_collected)
    val missing = emptyMap<String, String>()
    val r4 = SensorCapability.evaluate(missing)
    check("未采集 → UNKNOWN", byKey(r4, "sensor.accel", "exercised")?.status == "UNKNOWN")
    check("未采集 reason=not_collected", byKey(r4, "sensor.accel", "exercised")?.reason == "not_collected")

    // 5) 采集错误 → callable=FAIL(collection_error)，exercised=UNKNOWN
    val err = mapOf("M_SENSOR_NOISE" to "ERR:SecurityException")
    val r5 = SensorCapability.evaluate(err)
    check("采集错误 callable=FAIL", byKey(r5, "sensor.accel", "callable")?.status == "FAIL")
    check("采集错误 exercised=UNKNOWN", byKey(r5, "sensor.accel", "exercised")?.status == "UNKNOWN")

    // 6) register 失败 → callable=FAIL(register_failed)
    val regFail = mapOf("M_SENSOR_NOISE" to "regA=false regG=false accel_n=0 accel_std=n/a gyro_n=0 gyro_std=n/a")
    val r6 = SensorCapability.evaluate(regFail)
    check("register 失败 → FAIL", byKey(r6, "sensor.accel", "callable")?.status == "FAIL")
    check("register 失败 reason=register_failed",
        byKey(r6, "sensor.accel", "callable")?.reason == "register_failed")

    // 7) 无传感器列表但注册失败 → declared=FAIL（不是静默 PASS）
    val onlyRegFail = mapOf("M_SENSOR_NOISE" to
        "regA=false regG=false accel_n=0 accel_std=n/a gyro_n=0 gyro_std=n/a")
    val r7 = SensorCapability.evaluate(onlyRegFail)
    check("无列表但注册失败 → declared=FAIL",
        byKey(r7, "sensor.accel", "declared")?.status == "FAIL",
        byKey(r7, "sensor.accel", "declared").toString())
    check("无列表但注册失败 reason=sensor_absent",
        byKey(r7, "sensor.accel", "declared")?.reason == "sensor_absent")

    // 8) sustained 层（#88）：实测采样率
    val fast = mapOf("SEN_LIST" to "Accelerometer", "M_SENSOR_NOISE" to
        "regA=true regG=true accel_n=95 accel_std=0.01,0.01,0.01 accel_hz=48.0 gyro_n=90 gyro_std=0.01,0.01,0.01 gyro_hz=46.5")
    val r8 = SensorCapability.evaluate(fast)
    check("采样率达标 → sustained=PASS", byKey(r8, "sensor.accel", "sustained")?.status == "PASS")
    val slow = mapOf("SEN_LIST" to "Accelerometer", "M_SENSOR_NOISE" to
        "regA=true regG=true accel_n=4 accel_std=0.1,0.1,0.1 accel_hz=2.0 gyro_n=5 gyro_std=0.1,0.1,0.1 gyro_hz=2.5")
    val r9 = SensorCapability.evaluate(slow)
    check("采样率偏低 → sustained=UNKNOWN（不下结论）",
        byKey(r9, "sensor.accel", "sustained")?.status == "UNKNOWN")
    check("采样率偏低 reason=rate_below_requested",
        byKey(r9, "sensor.accel", "sustained")?.reason == "rate_below_requested")
    val noRate = mapOf("SEN_LIST" to "Accelerometer", "M_SENSOR_NOISE" to
        "regA=true regG=true accel_n=10 accel_std=0.1,0.1,0.1 gyro_n=10 gyro_std=0.1,0.1,0.1")
    val r10 = SensorCapability.evaluate(noRate)
    check("旧数据无采样率 → UNKNOWN(rate_not_collected)",
        byKey(r10, "sensor.accel", "sustained")?.status == "UNKNOWN" &&
            byKey(r10, "sensor.accel", "sustained")?.reason == "rate_not_collected")

    // 9) sustained：0Hz 与样本不足必须区分（Codex P2）
    val zeroRate = mapOf("SEN_LIST" to "Accelerometer", "M_SENSOR_NOISE" to
        "regA=true regG=true accel_n=0 accel_std=n/a accel_hz=0.0 gyro_n=0 gyro_std=n/a gyro_hz=0.0")
    val r11 = SensorCapability.evaluate(zeroRate)
    check("0Hz → sustained=FAIL(no_callback_rate)",
        byKey(r11, "sensor.accel", "sustained")?.status == "FAIL" &&
            byKey(r11, "sensor.accel", "sustained")?.reason == "no_callback_rate")
    val fewSamples = mapOf("SEN_LIST" to "Accelerometer", "M_SENSOR_NOISE" to
        "regA=true regG=true accel_n=2 accel_std=n/a accel_hz=n/a gyro_n=2 gyro_std=n/a gyro_hz=n/a")
    val r12 = SensorCapability.evaluate(fewSamples)
    check("样本不足（n/a）→ sustained=UNKNOWN",
        byKey(r12, "sensor.accel", "sustained")?.status == "UNKNOWN")

    println()
    if (fails > 0) { println("[FAIL] $fails 项"); System.exit(1) }
    println("[PASS] 传感器能力分层测试通过（$checksRun 项断言）")
}
