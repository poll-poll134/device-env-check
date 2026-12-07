package com.dsh.probe

/**
 * 构建信息常量（必须与 AndroidManifest / score.py 保持一致，由 tests/version_parity_test.py 守护）
 */
object BuildInfo {
    const val PROBE_VERSION = "1.21.0"
    const val RULESET_VERSION = "1.3.2"
    /** 计分集合版本（#197）：人工维护；跨此版本分数不可直接比较 */
    const val SCORED_SET_VERSION = "1.3.0"
    /** 实际计分 rule IDs（排序后换行连接）的 SHA-256，由 gen_buildinfo_fingerprint.py 生成 */
    const val SCORED_SET_ID = "be7a8b0edbe8de8a89b687ad30cc36a3f81754371dd6ceb8709a68c6a7a809bd"
    const val RULESET_FINGERPRINT = "32682f1c39031e8f"
    const val APK_VERSION_CODE = 12100
    const val APK_VERSION_NAME = "1.21.0"
}
