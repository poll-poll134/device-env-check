package com.dsh.probe

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView

/** 单页面的三种状态：待机 / 检测中 / 结果 */
object Ui {

    private const val BG = "#0D1117"
    private const val FG = "#E6EDF3"
    private const val DIM = "#7D8590"
    private const val FAINT = "#484F58"
    private const val RED = "#F85149"
    private const val ORANGE = "#F0883E"
    private const val GREEN = "#3FB950"

    private fun tv(ctx: Context, s: String, size: Float, color: String) = TextView(ctx).apply {
        text = s
        textSize = size
        setTextColor(Color.parseColor(color))
    }

    private fun pill(ctx: Context, text: String, bg: String, fg: String, onClick: () -> Unit) =
        Button(ctx).apply {
            this.text = text
            setTextColor(Color.parseColor(fg))
            textSize = 15f
            isAllCaps = false
            setPadding(0, 24, 0, 24)
            background = GradientDrawable().apply {
                cornerRadius = 120f
                setColor(Color.parseColor(bg))
            }
            stateListAnimator = null
            setOnClickListener { onClick() }
        }

    private fun root(ctx: Context) = LinearLayout(ctx).apply {
        orientation = LinearLayout.VERTICAL
        setBackgroundColor(Color.parseColor(BG))
        setPadding(48, 64, 48, 48)
    }

    @JvmStatic
    fun idle(ctx: Context, onStart: Runnable): View {
        val r = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.parseColor(BG))
            setPadding(64, 0, 64, 0)
        }
        r.addView(tv(ctx, "设备环境检测", 27f, FG).apply {
            typeface = Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER
        })
        r.addView(tv(ctx, "在应用进程内读取设备信号，不使用 root。\n检测耗时约 10 秒。", 14f, DIM).apply {
            gravity = Gravity.CENTER
            setPadding(0, 26, 0, 44)
        })
        r.addView(pill(ctx, "开始检测", FG, BG) { onStart.run() }.apply {
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT
            )
        })
        r.addView(tv(ctx, "结果可直接导出交付包", 12f, FAINT).apply {
            gravity = Gravity.CENTER
            setPadding(0, 36, 0, 0)
        })
        return r
    }

    @JvmStatic
    fun progress(ctx: Context): View {
        val r = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.parseColor(BG))
        }
        r.addView(ProgressBar(ctx))
        r.addView(tv(ctx, "正在检测…", 16f, "#9AA5B1").apply { setPadding(0, 40, 0, 0) })
        return r
    }


    /**
     * 明确终态页（#77）：异常 / 超时 / 导出完成都必须有可理解界面，不允许停在 loading。
     * onAction 为 null 时只显示标题与说明。
     */
    @JvmStatic
    fun status(ctx: Context, title: String, detail: String, action: String, onAction: Runnable?): View {
        val r = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.parseColor(BG))
            setPadding(64, 0, 64, 0)
        }
        r.addView(tv(ctx, title, 22f, FG).apply {
            typeface = Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER
        })
        r.addView(tv(ctx, detail, 13f, DIM).apply {
            gravity = Gravity.CENTER
            setPadding(0, 16, 0, 0)
        })
        if (onAction != null) {
            r.addView(pill(ctx, action, "#21262D", FG) { onAction.run() }.apply {
                setPadding(0, 32, 0, 0)
            })
        }
        return r
    }

    @JvmStatic
    fun result(
        ctx: Context,
        kv: Map<String, String>,
        r: Scorer.Result,
        onExport: Runnable,
        onRerun: Runnable
    ): View {
        val root = root(ctx)
        val model = "${kv["B_BRAND"] ?: ""} ${kv["B_MODEL"] ?: "未采集"}".trim()

        root.addView(tv(ctx, "当前运行环境", 13f, DIM))
        root.addView(tv(ctx, model, 22f, FG).apply {
            typeface = Typeface.DEFAULT_BOLD
            setPadding(0, 6, 0, 2)
        })
        root.addView(tv(ctx, "Android ${kv["B_RELEASE"] ?: "-"}　${kv["B_ABIS"] ?: ""}", 13f, DIM))

        val sc = if (r.score >= 85) GREEN else if (r.score >= 60) ORANGE else RED
        root.addView(TextView(ctx).apply {
            // #44：证据不足时不给分数，避免「几乎空采集 = 100 分」误导
            text = if (r.assessable) r.score.toString() else "—"
            textSize = 62f
            setTextColor(Color.parseColor(sc))
            typeface = Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER
            setPadding(0, 26, 0, 0)
        })
        root.addView(tv(ctx, "相对指数", 12f, DIM).apply { gravity = Gravity.CENTER })

        val verdict = when {
            kv.isEmpty() -> "未采集到数据"
            !r.assessable -> "证据不足 · 无法判定"
            r.hit == 0 -> "未发现异常"
            r.score >= 85 -> "发现 ${r.hit} 项轻微异常"
            r.score >= 60 -> "发现 ${r.hit} 项异常"
            else -> "发现 ${r.hit} 项异常，建议处理"
        }
        root.addView(tv(ctx, verdict, 15f, sc).apply {
            gravity = Gravity.CENTER
            setPadding(0, 10, 0, 2)
        })
        val sub = if (r.assessable) {
            "共检查 ${r.scored} 项"
        } else {
            "证据覆盖 ${r.evidenceChecks}/${r.evidenceTotal}，不足以给出分数"
        }
        root.addView(tv(ctx, sub, 12f, "#6E7681").apply {
            gravity = Gravity.CENTER
            setPadding(0, 2, 0, 4)
        })

        val cons = Consistency.identity(kv)
        root.addView(tv(ctx, "探针 v${BuildInfo.PROBE_VERSION} · 规则 ${BuildInfo.RULESET_VERSION}", 11f, FAINT).apply {
            gravity = Gravity.CENTER
            setPadding(0, 8, 0, 0)
        })
        // 首页只呈现已确认结论：身份冲突存在时才显示；未知/证据不足属于产品覆盖缺陷，
        // 不在首页展示（完整清单见导出报告的「数据质量」段）。
        // 可选专项能力（sensor metadata / camera burst / codec / audio / graphics）默认不采集，
        // 首页也不展示其异常：核心首页只呈现风控围栏结论（#88 产品裁定）
        val optCaps = SensorCapability.evaluate(kv) + CameraCapability.evaluate(kv) +
                CodecAudioCapability.evaluate(kv) + GraphicsCapability.evaluate(kv)
        UiSummary.capabilityHeadline(optCaps)?.let { line ->
            root.addView(tv(ctx, line, 12f, ORANGE).apply {
                gravity = Gravity.CENTER
                setPadding(0, 8, 0, 0)
            })
        }
        UiSummary.conflictHeadline(cons)?.let { line ->
            root.addView(tv(ctx, line, 12f, ORANGE).apply {
                gravity = Gravity.CENTER
                setPadding(0, 10, 0, 0)
            })
        }

        val row = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, 16, 0, 4)
        }
        row.addView(pill(ctx, "导出交付包", FG, BG) { onExport.run() }, w())
        row.addView(View(ctx).apply { layoutParams = LinearLayout.LayoutParams(24, 1) })
        row.addView(pill(ctx, "重新检测", "#21262D", FG) { onRerun.run() }, w())
        root.addView(row)

        listOf("K", "I", "H", "R", "A", "S", "B", "N").forEach { cat ->
            val items = r.items.filter { it.cat == cat }
            if (items.isNotEmpty()) root.addView(section(ctx, cat, items))
        }

        val fps = kv.filterKeys { it.startsWith("FP_") }.toSortedMap()
        if (fps.isNotEmpty()) {
            root.addView(tv(ctx, "设备指纹　${fps.size} 项", 14f, DIM).apply {
                typeface = Typeface.DEFAULT_BOLD
                setPadding(0, 34, 0, 10)
            })
            fps.forEach { (k, v) ->
                root.addView(tv(ctx, k.removePrefix("FP_"), 12.5f, "#C9D1D9"))
                root.addView(tv(ctx, "   ${v.take(84)}", 10.5f, "#6E7681").apply { setPadding(0, 2, 0, 6) })
            }
        }

        root.addView(tv(ctx, "本检测仅覆盖设备侧、应用可读取的信号，不含账号、网络与行为维度。", 11f, FAINT)
            .apply { setPadding(0, 40, 0, 20) })

        return ScrollView(ctx).apply { addView(root) }
    }

    private fun w() = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)

    private fun section(ctx: Context, cat: String, items: List<Scorer.Item>): LinearLayout {
        val hitN = items.count { it.verdict == "HIT" }
        val wrap = LinearLayout(ctx).apply { orientation = LinearLayout.VERTICAL }

        val header = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, 26, 0, 10)
        }
        val arrow = tv(ctx, if (hitN > 0) "▾" else "▸", 13f, "#6E7681").apply { setPadding(0, 0, 8, 0) }
        val title = tv(ctx, Scorer.CAT_NAME[cat] ?: cat, 14f, FG).apply {
            typeface = Typeface.DEFAULT_BOLD
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
        }
        val status = tv(
            ctx, if (hitN > 0) "$hitN 项异常" else "正常", 13f, if (hitN > 0) ORANGE else GREEN
        )
        header.addView(arrow)
        header.addView(title)
        header.addView(status)

        val body = LinearLayout(ctx).apply { orientation = LinearLayout.VERTICAL }
        items.forEach { body.addView(row(ctx, it)) }
        body.visibility = if (hitN > 0) View.VISIBLE else View.GONE

        header.setOnClickListener {
            val show = body.visibility != View.VISIBLE
            body.visibility = if (show) View.VISIBLE else View.GONE
            arrow.text = if (show) "▾" else "▸"
        }
        wrap.addView(header)
        wrap.addView(body)
        return wrap
    }

    private fun row(ctx: Context, it: Scorer.Item): LinearLayout {
        val line = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, 9, 0, 9)
        }
        val (mark, color) = when (it.verdict) {
            "HIT" -> "✗" to RED
            "MISS" -> "✓" to GREEN
            else -> "—" to "#6E7681"
        }
        line.addView(tv(ctx, "$mark ${it.name}", 13.5f, if (it.verdict == "HIT") FG else "#8B949E"))
        val d = it.detail.trim()
        if (d.isNotEmpty() && d != "null") {
            line.addView(tv(ctx, "   ${d.take(90)}", 11f, color).apply { setPadding(0, 3, 0, 0) })
        }
        return line
    }
}
