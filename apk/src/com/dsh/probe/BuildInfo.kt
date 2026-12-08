package com.dsh.probe

/**
 * 构建信息常量（必须与 AndroidManifest / score.py 保持一致，由 tests/version_parity_test.py 守护）
 */
object BuildInfo {
    const val PROBE_VERSION = "1.22.0"
    const val RULESET_VERSION = "1.3.3"
    /** 计分集合版本（#197）：人工维护；跨此版本分数不可直接比较 */
    const val SCORED_SET_VERSION = "1.3.0"
    /** 实际计分 rule IDs（排序后换行连接）的 SHA-256，由 gen_buildinfo_fingerprint.py 生成 */
    const val SCORED_SET_ID = "95b12699a652267c318e5b5189749b13786a6c073fd1ee62a96612b9147dcc60"
    const val RULESET_FINGERPRINT = "2a2c859d4d7e0336"
    const val APK_VERSION_CODE = 12200
    const val APK_VERSION_NAME = "1.22.0"
}
