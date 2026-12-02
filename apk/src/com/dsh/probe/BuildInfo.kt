package com.dsh.probe

/**
 * 构建信息常量（必须与 AndroidManifest / score.py 保持一致，由 tests/version_parity_test.py 守护）
 */
object BuildInfo {
    const val PROBE_VERSION = "1.19.0"
    const val RULESET_VERSION = "1.3.1"
    const val RULESET_FINGERPRINT = "8a6f171513c2ed81"
    const val APK_VERSION_CODE = 11900
    const val APK_VERSION_NAME = "1.19.0"
}
