package io.github.balrogbob.andopy.gui

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.view.View
import android.view.ViewGroup
import kotlin.math.max

enum class Manager { NONE, PACK, GRID, PLACE }

/** How a widget is laid out in its container. Each widget keeps one for its whole life. */
class TkLayoutParams : ViewGroup.LayoutParams(WRAP_CONTENT, WRAP_CONTENT) {
    var manager = Manager.NONE
    var pack = TkLayout.PackSpec()
    var grid = TkLayout.GridSpec()
    var place = TkLayout.PlaceSpec()

    /** A size the widget asks for itself (e.g. width=20 characters), in pixels; -1 for its natural size. */
    var fixedW = -1
    var fixedH = -1
}

/**
 * A Tk frame (or window, or label frame): lays out its children with pack, grid and place.
 */
@SuppressLint("ViewConstructor")
class TkContainer(context: Context) : ViewGroup(context) {

    val packOrder = ArrayList<View>()
    val rows = HashMap<Int, TkLayout.Track>()
    val cols = HashMap<Int, TkLayout.Track>()
    var propagate = true

    /** The frame's own width/height options in pixels, used when it has no packed or gridded children. */
    var ownW = -1
    var ownH = -1

    /** Border and padding inside the frame, in pixels. */
    var border = 0
    var padX = 0
    var padY = 0

    /** A label frame's title. */
    var label: String? = null
    val labelPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val linePaint = Paint().apply { style = Paint.Style.STROKE }

    private val rects = HashMap<View, TkLayout.Rect?>()

    init {
        clipChildren = true
        setWillNotDraw(false)
    }

    private val labelHeight: Int
        get() = if (label.isNullOrEmpty()) 0 else (labelPaint.fontMetrics.let { it.descent - it.ascent }).toInt()

    private val insetLeft get() = border + padX
    private val insetRight get() = border + padX
    private val insetTop get() = max(border, labelHeight) + padY
    private val insetBottom get() = border + padY

    /** Adds [child] to this container (moving it from any other) and lays it out again. */
    fun manage(child: View, lp: TkLayoutParams) {
        if (child.parent !== this) {
            (child.parent as? ViewGroup)?.removeView(child)
            addView(child, lp)
        } else {
            child.layoutParams = lp
        }
        if (lp.manager == Manager.PACK) {
            if (child !in packOrder) packOrder.add(child)
        } else {
            packOrder.remove(child)
        }
        requestLayout()
    }

    fun setPackOrder(order: List<View>) {
        packOrder.clear()
        packOrder.addAll(order.filter { it.parent === this })
        requestLayout()
    }

    fun forget(child: View) {
        packOrder.remove(child)
        rects.remove(child)
        if (child.parent === this) removeView(child)
        requestLayout()
    }

    override fun onViewRemoved(child: View) {
        super.onViewRemoved(child)
        packOrder.remove(child)
        rects.remove(child)
    }

    override fun checkLayoutParams(p: LayoutParams?) = p is TkLayoutParams
    override fun generateDefaultLayoutParams() = TkLayoutParams()
    override fun generateLayoutParams(p: LayoutParams?) = TkLayoutParams()
    override fun shouldDelayChildPressedState() = false

    private fun params(v: View) = v.layoutParams as TkLayoutParams

    private fun natural(child: View): TkLayout.Size {
        val lp = params(child)
        val ws = if (lp.fixedW >= 0) MeasureSpec.makeMeasureSpec(lp.fixedW, MeasureSpec.EXACTLY) else UNSPECIFIED
        val hs = if (lp.fixedH >= 0) MeasureSpec.makeMeasureSpec(lp.fixedH, MeasureSpec.EXACTLY) else UNSPECIFIED
        child.measure(ws, hs)
        return TkLayout.Size(child.measuredWidth, child.measuredHeight)
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val packed = packOrder.filter { it.parent === this && it.visibility != GONE && params(it).manager == Manager.PACK }
        val gridded = ArrayList<View>()
        val placed = ArrayList<View>()
        for (i in 0 until childCount) {
            val c = getChildAt(i)
            if (c.visibility == GONE) continue
            when (params(c).manager) {
                Manager.GRID -> gridded.add(c)
                Manager.PLACE -> placed.add(c)
                else -> {}
            }
        }
        val packReqs = packed.map { natural(it) }
        val gridReqs = gridded.map { natural(it) }
        val placeReqs = placed.map { natural(it) }
        val packSpecs = packed.map { params(it).pack }
        val gridSpecs = gridded.map { params(it).grid }

        val insetW = insetLeft + insetRight
        val insetH = insetTop + insetBottom
        var reqW: Int
        var reqH: Int
        if (propagate && (packed.isNotEmpty() || gridded.isNotEmpty())) {
            val p = TkLayout.packRequest(packSpecs, packReqs)
            val g = TkLayout.gridRequest(gridSpecs, gridReqs, rows, cols)
            reqW = max(p.w, g.w) + insetW
            reqH = max(p.h, g.h) + insetH
        } else {
            reqW = if (ownW >= 0) ownW else insetW
            reqH = if (ownH >= 0) ownH else insetH
        }
        if (!label.isNullOrEmpty()) reqW = max(reqW, (labelPaint.measureText(label) + 2 * border + 16 * resources.displayMetrics.density).toInt())

        val w = resolve(reqW, widthMeasureSpec)
        val h = resolve(reqH, heightMeasureSpec)
        setMeasuredDimension(w, h)

        val iw = max(0, w - insetW)
        val ih = max(0, h - insetH)
        rects.clear()
        TkLayout.packArrange(packSpecs, packReqs, iw, ih).forEachIndexed { i, r -> rects[packed[i]] = r }
        TkLayout.gridArrange(gridSpecs, gridReqs, rows, cols, iw, ih).forEachIndexed { i, r -> rects[gridded[i]] = r }
        placed.forEachIndexed { i, c -> rects[c] = TkLayout.placeArrange(params(c).place, placeReqs[i], iw, ih) }
        for ((child, r) in rects) {
            if (r == null) {
                child.measure(MeasureSpec.makeMeasureSpec(0, MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(0, MeasureSpec.EXACTLY))
            } else {
                child.measure(
                    MeasureSpec.makeMeasureSpec(r.w, MeasureSpec.EXACTLY),
                    MeasureSpec.makeMeasureSpec(r.h, MeasureSpec.EXACTLY),
                )
            }
        }
    }

    private fun resolve(req: Int, spec: Int): Int = when (MeasureSpec.getMode(spec)) {
        MeasureSpec.EXACTLY -> MeasureSpec.getSize(spec)
        MeasureSpec.AT_MOST -> minOf(req, MeasureSpec.getSize(spec))
        else -> req
    }

    override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
        for (i in 0 until childCount) {
            val c = getChildAt(i)
            val rect = rects[c]
            if (rect == null) {
                c.layout(0, 0, 0, 0)
            } else {
                val x = insetLeft + rect.x
                val y = insetTop + rect.y
                c.layout(x, y, x + rect.w, y + rect.h)
            }
        }
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val text = label
        if (text.isNullOrEmpty()) return
        // A label frame: a line around the inside with the title over it at the top left.
        val d = resources.displayMetrics.density
        val lh = labelHeight
        linePaint.color = TkStyle.BUTTON_BORDER
        linePaint.strokeWidth = d
        val top = lh / 2f
        val textX = 8 * d
        val textW = labelPaint.measureText(text)
        canvas.drawLine(d, top, textX - 2 * d, top, linePaint)
        canvas.drawLine(textX + textW + 2 * d, top, width - d, top, linePaint)
        canvas.drawLine(d, top, d, height - d, linePaint)
        canvas.drawLine(width - d, top, width - d, height - d, linePaint)
        canvas.drawLine(d, height - d, width - d, height - d, linePaint)
        canvas.drawText(text, textX, -labelPaint.fontMetrics.ascent, labelPaint)
    }

    companion object {
        private val UNSPECIFIED = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED)
    }
}
