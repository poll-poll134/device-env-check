package com.dsh.probe

/**
 * B1 设备画像 + B2 身份多来源一致性（纯 Kotlin，无 Android 依赖）
 *
 * 与 Python 侧 score.device_profile / score.identity_consistency 保持同一语义，
 * 由 tests/parity 与 tests/version_parity_test.py 守护一致性。
 */
object Consistency {

    data class Field(val value: String?, val source: String, val status: String)

    data class Source(val value: String?, val status: String)

    data class Fact(
        val fact: String,
        val conclusion: String,
        val reason: String?,
        val sources: Map<String, Source>
    )

    data class Summary(val facts: List<Fact>) {
        val consistent: Int get() = facts.count { it.conclusion == "consistent" }
        val conflict: Int get() = facts.count { it.conclusion == "conflict" }
        val insufficient: Int get() = facts.count { it.conclusion == "insufficient" }
        val conflicts: List<Fact> get() = facts.filter { it.conclusion == "conflict" }
        val insufficients: List<Fact> get() = facts.filter { it.conclusion == "insufficient" }
    }

    data class Quality(
        val collected: Int,
        val scored: Int,
        val hit: Int,
        val miss: Int,
        val info: Int,
        val gaps: List<Scorer.Item>
    )

    private val FACTS: List<Pair<String, List<String>>> = listOf(
        "model" to listOf("B_MODEL", "F_DT_MODEL", "N_DT_MODEL", "G_ro_product_model"),
        "device_name" to listOf("S_DEVICE_NAME"),
        "brand" to listOf("B_BRAND", "FP_BRAND", "G_ro_product_brand"),
        "product" to listOf("B_PRODUCT", "FP_PRODUCT", "G_ro_product_name"),
        "device_codename" to listOf("B_DEVICE", "FP_DEVICE", "G_ro_product_device"),
        "android_release" to listOf("B_RELEASE", "FP_RELEASE"),
        "release_sdk" to listOf("B_RELEASE", "B_SDK"),
        "build_id" to listOf("B_ID", "FP_ID"),
        "incremental" to listOf("B_INCREMENTAL", "FP_INCREMENTAL"),
        "build_type" to listOf("B_TYPE", "FP_TYPE"),
        "security_patch" to listOf("B_SECPATCH", "G_ro_build_version_security_patch"),
        "soc_platform" to listOf("B_SOC_MODEL", "G_ro_soc_model", "G_ro_board_platform"),
        "gpu_renderer" to listOf("G_RENDERER", "G_persist_gpu_renderer"),
        "display_resolution" to listOf("SYS_WxH", "G_persist_vendor_resolution_main"),
        "hardware_vendor" to listOf("B_HARDWARE", "G_ro_hardware"),
        // uname(2) 不依赖 /proc 可读性（#76，与 score.py 同源）
        "kernel_version" to listOf("F_PROC_VERSION", "N_PROC_VERSION", "N_UNAME", "SYS_OS_VERSION")
    )

    private val ALIASES: Map<String, Set<String>> = mapOf(
        "sm7150" to setOf("sm7150", "sm6150"),
        "sm8550" to setOf("sm8550", "kalama"),
        "exynos1280" to setOf("exynos1280", "universal8825", "s5e8825")
    )

    private val RELEASE_SDK: Map<String, String> = mapOf(
        "12" to "31", "13" to "33", "14" to "34", "15" to "35", "16" to "36"
    )

    /** 观察事实字段：只存原值 + 状态，不猜测、不填 unknown 占位 */
    fun field(raw: String?, source: String): Field {
        val v = (raw ?: "").trim()
        return when {
            v.isEmpty() -> Field(null, source, "NOT_COLLECTED")
            v.startsWith("ERR:") ->
                Field(null, source, if (v.contains("SecurityException")) "DENIED" else "UNKNOWN")
            v.contains('*') && v.length > 2 -> Field(null, source, "UNKNOWN")
            v.lowercase() in setOf("unknown", "absent", "null", "none", "n/a") ->
                Field(null, source, "UNKNOWN")
            else -> Field(v, source, "OK")
        }
    }

    /** B_FINGERPRINT 拆成 8 段（brand/product/device:release/id/incremental:type/tags） */
    fun fingerprintParts(kv: Map<String, String>): Map<String, String> {
        val fp = (kv["B_FINGERPRINT"] ?: "").trim()
        if (fp.isEmpty()) return emptyMap()
        return try {
            val i1 = fp.indexOf(':')
            if (i1 < 0) return emptyMap()
            val head = fp.substring(0, i1)
            val rest = fp.substring(i1 + 1)
            val h = head.split("/")
            if (h.size < 3) return emptyMap()
            val i2 = rest.indexOf(':')
            if (i2 < 0) return emptyMap()
            val rid = rest.substring(0, i2)
            val rest2 = rest.substring(i2 + 1)
            val r = rid.split("/")
            if (r.size < 3) return emptyMap()
            val tt = rest2.split("/", limit = 2)
            linkedMapOf(
                "FP_BRAND" to h[0], "FP_PRODUCT" to h[1], "FP_DEVICE" to h[2],
                "FP_RELEASE" to r[0], "FP_ID" to r[1], "FP_INCREMENTAL" to r[2],
                "FP_TYPE" to tt[0], "FP_TAGS" to (tt.getOrNull(1) ?: "")
            )
        } catch (t: Throwable) {
            emptyMap()
        }
    }

    private fun norm(fact: String, raw: String): String {
        val v = raw.trim()
        if (v.isEmpty()) return ""
        return when (fact) {
            "gpu_renderer" -> v.substringBefore('|').trim().lowercase()
            "display_resolution" -> v.replace(Regex("@\\d+"), "").replace(" ", "").lowercase()
            "kernel_version" -> Regex("(\\d+\\.\\d+(\\.\\d+)?)").find(v)?.groupValues?.get(1) ?: v.lowercase()
            else -> v.replace(Regex("\\s+"), " ").lowercase()
        }
    }

    private fun addField(kv: Map<String, String>, fp: Map<String, String>, key: String): Field {
        val raw = if (key.startsWith("FP_")) fp[key] else kv[key]
        return field(raw, key)
    }

    private fun resolveFact(
        fact: String, keys: List<String>, kv: Map<String, String>, fp: Map<String, String>
    ): Fact {
        // display_resolution 需要把宽×高合成一个来源
        if (fact == "display_resolution") {
            var w = (kv["G_persist_sys_display_width"] ?: "").trim()
            var h = (kv["G_persist_sys_display_height"] ?: "").trim()
            if (w.equals("ABSENT", true)) w = ""
            if (h.equals("ABSENT", true)) h = ""
            val syn = if (w.isNotEmpty() && h.isNotEmpty()) "${w}x$h" else ""
            val sources = linkedMapOf(
                "SYS_WxH" to field(syn, "SYS_WxH"),
                "G_persist_vendor_resolution_main" to field(kv["G_persist_vendor_resolution_main"], "G_persist_vendor_resolution_main")
            )
            val usable = sources.entries.filter { it.value.status == "OK" && it.value.value != null }
                .map { it.key to norm(fact, it.value.value!!) }
            // 值被掩码（如 SM******）与"根本没采集"要区分原因（#76）
        val masked = keys.any { k ->
            val v = (if (k.startsWith("FP_")) fp[k] else kv[k]) ?: ""
            val t = v.trim()
            t.contains("*") && t.length > 2 && sources[k]?.status == "UNKNOWN"
        }
        return fact(fact, usable, sources, masked)
        }
        val sources = linkedMapOf<String, Field>()
        for (k in keys) sources[k] = addField(kv, fp, k)
        val usable = sources.entries.filter { it.value.status == "OK" && it.value.value != null }
            .map { it.key to norm(fact, it.value.value!!) }
        if (fact == "release_sdk") {
            val rel = (kv["B_RELEASE"] ?: "").trim()
            val sdk = (kv["B_SDK"] ?: "").trim()
            val mapped = RELEASE_SDK[rel]
            val conclusion = when {
                rel.isEmpty() || sdk.isEmpty() -> "insufficient"
                mapped == null -> "insufficient"
                mapped == sdk -> "consistent"
                else -> "conflict"
            }
            val reason = when {
                rel.isEmpty() || sdk.isEmpty() -> "no_usable_source"
                mapped == null -> "release_not_in_map"
                else -> null
            }
            return Fact(fact, conclusion, reason, sources.mapValues { Source(it.value.value, it.value.status) })
        }
        // 值被掩码（如 SM******）与"根本没采集"要区分原因（#76）
        val masked = keys.any { k ->
            val v = (if (k.startsWith("FP_")) fp[k] else kv[k]) ?: ""
            val t = v.trim()
            t.contains("*") && t.length > 2 && sources[k]?.status == "UNKNOWN"
        }
        return fact(fact, usable, sources, masked)
    }

    private fun fact(name: String, usable: List<Pair<String, String>>, sources: Map<String, Field>,
                     maskedSource: Boolean = false): Fact {
        val mapped = sources.mapValues { Source(it.value.value, it.value.status) }
        val vals = usable.map { it.second }.toSet()
        if (usable.isEmpty()) {
            val statuses = sources.values.map { it.status }
            val reason = when {
                maskedSource -> "value_masked"
                "DENIED" in statuses -> "permission_restricted"
                else -> "no_usable_source"
            }
            return Fact(name, "insufficient", reason, mapped)
        }
        if (usable.size == 1) return Fact(name, "insufficient", "single_source", mapped)
        if (vals.size == 1) return Fact(name, "consistent", null, mapped)
        if (name == "soc_platform") {
            val groups = vals.map { v ->
                ALIASES.entries.firstOrNull { v in it.value }?.key ?: v
            }.toSet()
            if (groups.size == 1) return Fact(name, "consistent", null, mapped)
            return Fact(name, "conflict", "alias_unknown", mapped)
        }
        return Fact(name, "conflict", null, mapped)
    }

    /** B2：身份多来源一致性（派生结论，不计分） */
    fun identity(kv: Map<String, String>): Summary {
        val fp = fingerprintParts(kv)
        return Summary(FACTS.map { (name, keys) -> resolveFact(name, keys, kv, fp) })
    }

    /** B1：设备画像（观察事实，字段 = 值 + 来源 + 状态） */
    fun deviceProfile(kv: Map<String, String>): Map<String, Map<String, Field>> {
        return linkedMapOf(
            "identity" to linkedMapOf(
                "model" to field(kv["B_MODEL"], "Build.MODEL"),
                "soc_claimed" to field(kv["B_SOC_MODEL"], "Build.SOC_MODEL")
            ),
            "system" to linkedMapOf(
                "android" to field(kv["B_RELEASE"], "Build.VERSION.RELEASE"),
                "security_patch" to field(kv["B_SECPATCH"], "ro.build.version.security_patch")
            ),
            "runtime" to linkedMapOf(
                "selinux" to field(kv["PROBE_SELINUX"], "/proc/self/attr/current")
            ),
            "collector" to linkedMapOf(
                "probe_version" to field(kv["PROBE_VERSION"], "probe"),
                "ruleset" to Field(BuildInfo.RULESET_VERSION, "score", "OK"),
                "fingerprint" to Field(BuildInfo.RULESET_FINGERPRINT, "score", "OK")
            )
        )
    }

    /** 数据质量：证据缺口 = 采集异常（ERR/ABSENT）导致的 INFO 项 */
    fun quality(r: Scorer.Result): Quality {
        val info = r.items.filter { it.verdict == "INFO" }
        val gaps = info.filter {
            val d = it.detail.trim()
            d.startsWith("ERR") || d.contains("ABSENT", ignoreCase = true)
        }
        return Quality(
            collected = r.collected, scored = r.scored, hit = r.hit,
            miss = maxOf(0, r.scored - r.hit), info = info.size, gaps = gaps
        )
    }
}
