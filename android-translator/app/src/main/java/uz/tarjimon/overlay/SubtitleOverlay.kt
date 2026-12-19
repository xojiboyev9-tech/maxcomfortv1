package uz.tarjimon.overlay

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.graphics.PixelFormat
import android.text.method.ScrollingMovementMethod
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView

/** Boshqa ilovalar ustida turadigan, surib bo'ladigan subtitr oynasi. */
class SubtitleOverlay(
    private val context: Context,
    textSizeSp: Int,
    private val onPauseToggle: () -> Unit,
    private val onScreenTranslate: () -> Unit,
    private val onClose: () -> Unit,
) {
    private val wm = context.getSystemService(WindowManager::class.java)
    private val root: LinearLayout
    private val subtitle: TextView
    private val status: TextView
    private val pauseBtn: TextView
    private val params: WindowManager.LayoutParams
    private var attached = false

    init {
        val dp = { v: Int -> TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), context.resources.displayMetrics).toInt() }

        root = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundResource(R.drawable.overlay_bg)
            setPadding(dp(12), dp(4), dp(12), dp(10))
        }

        val bar = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        status = TextView(context).apply {
            setTextColor(Color.parseColor("#90CAF9"))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            text = "Tinglanmoqda…"
        }
        bar.addView(status, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))

        fun button(label: String, action: () -> Unit) = TextView(context).apply {
            text = label
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
            setPadding(dp(10), dp(4), dp(10), dp(4))
            setOnClickListener { action() }
        }
        pauseBtn = button("⏸") { onPauseToggle() }
        bar.addView(pauseBtn)
        bar.addView(button("📝") { onScreenTranslate() })
        bar.addView(button("✕") { onClose() })
        root.addView(bar)

        subtitle = TextView(context).apply {
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, textSizeSp.toFloat())
            setShadowLayer(4f, 0f, 0f, Color.BLACK)
            maxLines = 8
            isVerticalScrollBarEnabled = true
            movementMethod = ScrollingMovementMethod()
            text = "Video qo'ying — tarjima shu yerda chiqadi"
        }
        root.addView(subtitle)

        params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL
            y = dp(90)
            horizontalMargin = 0.03f
        }
        enableDrag(bar)
        enableDrag(subtitle)
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun enableDrag(view: View) {
        var startY = 0
        var touchY = 0f
        var moved = false
        view.setOnTouchListener { v, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> { startY = params.y; touchY = e.rawY; moved = false; false }
                MotionEvent.ACTION_MOVE -> {
                    val dy = (touchY - e.rawY).toInt()   // gravity=BOTTOM, shuning uchun teskari
                    if (moved || kotlin.math.abs(dy) > 12) {
                        moved = true
                        params.y = (startY + dy).coerceAtLeast(0)
                        if (attached) wm.updateViewLayout(root, params)
                        true
                    } else false
                }
                MotionEvent.ACTION_UP -> { if (moved) v.cancelLongPress(); moved }
                else -> false
            }
        }
    }

    fun show() {
        if (!attached) { wm.addView(root, params); attached = true }
    }

    fun remove() {
        if (attached) { runCatching { wm.removeView(root) }; attached = false }
    }

    fun setSubtitle(text: String) {
        subtitle.text = text
        subtitle.scrollTo(0, 0)
    }

    fun setStatus(text: String) { status.text = text }

    fun setPaused(paused: Boolean) { pauseBtn.text = if (paused) "▶" else "⏸" }

    /** Ekran rasmini olishda oynaning o'zi tushib qolmasligi uchun. */
    fun setVisible(visible: Boolean) { root.visibility = if (visible) View.VISIBLE else View.INVISIBLE }
}
