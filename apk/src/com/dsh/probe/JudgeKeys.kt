package com.dsh.probe

/**
 * 判据依赖的采集键（由 scripts/gen_judge_keys.py 从 docs/collect-key-map.json 生成）。
 *
 * 单一数据源：不要手改本文件；修改 JSON 后重新生成，tests/judge_keys_test.py 会校验一致性。
 */
object JudgeKeys {
    /** 证据充分性阈值：依赖键中至少一半可用，视为该判据有证据（与 score.py 一致） */
    const val EVIDENCE_KEY_RATIO = 0.5
    /** 可判定阈值：有证据判据占比低于该值时不给相对指数（#44） */
    const val MIN_ASSESSABLE_RATIO = 0.6

    val MAP: Map<String, List<String>> = mapOf(
        "ATT01" to listOf("ATT_RESULT"),
        "ATT02" to listOf("ATT_RESULT"),
        "B01" to listOf("M_SENSOR_NOISE"),
        "CAM01" to listOf("CAM_FRAMES"),
        "H01" to listOf("B_BOARD", "B_SOC_MODEL", "F_CPU_CORES", "F_CPU_PARTS", "G_ro_board_platform"),
        "H02" to listOf("D_MODE", "D_NAME"),
        "H03" to listOf("CAM_COUNT", "CAM_IDS"),
        "H04" to listOf("SEN_COUNT", "SEN_LIST"),
        "H05" to listOf("P_FEATURES", "V_HAS_VIBRATOR"),
        "H06" to listOf("P_FEATURES"),
        "H07" to listOf("B_SOC_MODEL", "G_RENDERER"),
        "H09" to listOf("SEN_LIST"),
        "I01" to listOf("B_FINGERPRINT", "B_FP_SELF_CONSISTENT", "B_RELEASE"),
        "I02" to listOf("B_DISPLAY", "B_TAGS"),
        "I03" to listOf("G_ro_build_date", "G_ro_build_version_security_patch"),
        "I04" to listOf("G_ro_product_ota_host"),
        "I05" to listOf("G_VSIM_PROP_COUNT", "G_persist_radio_vsim_dbg_iccid", "G_persist_radio_vsim_dbg_imei", "G_persist_radio_vsim_dbg_imsi", "G_persist_radio_vsim_msisdn"),
        "I06" to listOf("G_gsm_version_ril-impl"),
        "I07" to listOf("G_persist_radio_vsim_dbg_imei"),
        "I08" to listOf("B_SOC_MODEL", "G_ro_board_platform"),
        "I09" to listOf("B_SDK", "G_ro_product_first_api_level"),
        "I10" to listOf("G_persist_sys_fake_sensor"),
        "I11" to listOf("G_persist_sys_display_height", "G_persist_sys_display_width", "G_persist_vendor_resolution_main"),
        "K01" to listOf("F_MOUNTS_LXC_COUNT", "F_MOUNTS_LXC_SAMPLE"),
        "K02" to listOf("F_CGROUP_HEAD", "F_CGROUP_SYSTEMD"),
        "K03" to listOf("T_ELAPSED_MS", "T_UPTIME_MS"),
        "K04" to listOf("F_DT_MODEL"),
        "K05" to listOf("F_PROC_VERSION"),
        "K06" to listOf("F_DEV_BOARD_NODES", "F_DEV_COUNT"),
        "K07" to listOf("F_INPUT_READ"),
        "K08" to listOf("F_THERMAL_TYPE"),
        "K09" to listOf("N_UNAME"),
        "N01" to listOf("N_LINK_ADDR"),
        "N02" to listOf("B_BRAND", "B_DEVICE", "B_MANUFACTURER", "B_MODEL", "B_PRODUCT", "S_BT_NAME"),
        "N03" to listOf("F_PRIVAPP_LAUNCHER"),
        "R01" to listOf("R_WIDEVINE", "R_WV_LEVEL"),
        "RG01" to listOf("RG_LOCALE", "RG_SIM_COUNTRY", "RG_TZ"),
        "RG02" to listOf("RG_LOCALE", "RG_LOCALE_COUNTRY", "RG_TZ"),
        "S01" to listOf("F_PERMS_NIKGAPPS"),
        "S02" to listOf("F_SU_SBIN", "F_SU_SUPERUSER", "F_SU_SYSTEM_BIN", "F_SU_SYSTEM_XBIN"),
        "S03" to listOf("P_HAS_CLOUDPHONE"),
        "S04" to listOf("P_FEATURE_COUNT", "P_PKG_COUNT"),
        "SI01" to listOf("SI_TAGS"),
        "SI02" to listOf("SI_FRIDA_27042", "SI_FRIDA_27043"),
        "SI03" to listOf("SI_HOOK_PKGS"),
        "SI04" to listOf("SI_EMU_PROPS"),
    )

    /** 固定计分集（规则集 1.3.0，P0 裁定方案 A）：不随采集可用性变化 */
    val SCORED_IDS: Set<String> = setOf(
        "K01",
        "K02",
        "K09",
        "I01",
        "I03",
        "I04",
        "I05",
        "I06",
        "I07",
        "I10",
        "H01",
        "H03",
        "H04",
        "H05",
        "H06",
        "H07",
        "H09",
        "CAM01",
        "RG01",
        "ATT01",
        "SI01",
        "SI02",
        "SI03",
        "SI04",
        "N02",
        "N03",
        "S01",
        "S02",
        "S03",
    )

    /** 固定 INFO 原因码（与 score.py INFO_REASON 一致，供报告解释证据缺口） */
    val INFO_REASON: Map<String, String> = mapOf(
        "ATT02" to "insufficient_evidence",
        "B01" to "insufficient_evidence",
        "CAM01" to "insufficient_evidence",
        "H02" to "non_discriminative",
        "I02" to "non_discriminative",
        "I08" to "superseded",
        "I09" to "non_discriminative",
        "I11" to "non_discriminative",
        "K03" to "legacy_downgraded",
        "K08" to "insufficient_evidence",
        "N01" to "non_discriminative",
        "R01" to "deferred",
        "RG02" to "non_discriminative",
        "S04" to "non_discriminative",
    )

    /** 采集可用性判据（方案 B）：不计分，单独展示 */
    val AVAILABILITY: Set<String> = setOf(
        "K04",
        "K05",
        "K06",
        "K07",
    )
}
