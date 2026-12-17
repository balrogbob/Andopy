package io.github.balrogbob.andopy.gui

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.DashPathEffect
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.view.MotionEvent
import android.view.View
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.sin

/** One item on a Tk canvas: a line, rectangle, oval, polygon, arc, text or image. */
class CanvasItem(val id: Int, val kind: String) {
    var coords = FloatArray(0)
    var fill: Int? = if (kind == "line" || kind == "polygon" || kind == "text") Color.BLACK else null
    var outline: Int? = if (kind == "rectangle" || kind == "oval" || kind == "arc") Color.BLACK else null
    var width = 1f
    var dash: FloatArray? = null
    var capStyle = "butt"
    var joinStyle = "round"
    var smooth = false
    var arrow = "none"
    var arrowShape = floatArrayOf(8f, 10f, 3f)
    var text = ""
    var font = TkFont()
    var anchor = "center"
    var justify = "left"
    var wrapWidth = 0f
    var angle = 0f
    var start = 0f
    var extent = 90f
    var arcStyle = "pieslice"
    var image = 0
    var hidden = false

    /** Andopy addition: opacity of the whole item, 0 (invisible) to 1 (opaque). Tk's stipple maps here too. */
    var alpha = 1f

    fun configure(o: JSONObject) {
        if (o.has("fill")) fill = colorOrNone(o, "fill")
        if (o.has("outline")) outline = colorOrNone(o, "outline")
        if (o.has("width")) {
            if (kind == "text") wrapWidth = o.optDouble("width", 0.0).toFloat()
            else width = o.optDouble("width", 1.0).toFloat()
        }
        if (o.has("dash")) {
            val a = o.optJSONArray("dash")
            dash = if (a == null || a.length() == 0) null else FloatArray(a.length()) { a.optDouble(it).toFloat() }
        }
        if (o.has("capstyle")) capStyle = o.optString("capstyle")
        if (o.has("joinstyle")) joinStyle = o.optString("joinstyle")
        if (o.has("smooth")) smooth = o.optBoolean("smooth")
        if (o.has("arrow")) arrow = o.optString("arrow")
        if (o.has("arrowshape")) {
            val a = o.optJSONArray("arrowshape")
            if (a != null && a.length() == 3) arrowShape = FloatArray(3) { a.optDouble(it).toFloat() }
        }
        if (o.has("text")) text = o.optString("text")
        if (o.has("font")) font = TkFont.from(o.opt("font"))
        if (o.has("anchor")) anchor = o.optString("anchor")
        if (o.has("justify")) justify = o.optString("justify")
        if (o.has("angle")) angle = o.optDouble("angle", 0.0).toFloat()
        if (o.has("start")) start = o.optDouble("start", 0.0).toFloat()
        if (o.has("extent")) extent = o.optDouble("extent", 90.0).toFloat()
        if (o.has("style")) arcStyle = o.optString("style")
        if (o.has("image")) image = o.optInt("image")
        if (o.has("state")) hidden = o.optString("state") == "hidden"
        if (o.has("alpha")) alpha = o.optDouble("alpha", 1.0).toFloat().coerceIn(0f, 1f)
    }

    private fun colorOrNone(o: JSONObject, key: String): Int? {
        val c = TkStyle.color(o, key)
        return if (c == null || c == Color.TRANSPARENT) null else c
    }
}

/** A Tk canvas: a display list of items drawn in order, in Tk units scaled by the screen density. */
@SuppressLint("ViewConstructor")
class TkCanvasView(context: Context, private val host: GuiHost) : View(context) {

    private val items = ArrayList<CanvasItem>()
    private val byId = HashMap<Int, CanvasItem>()

    var fillColor = Color.WHITE
    var borderUnits = 0f
    var relief = "flat"

    /** Canvas coordinates shown at the top left corner (set by scrolling). */
    var originX = 0f
    var originY = 0f

    private val density = context.resources.displayMetrics.density
    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val bitmapPaint = Paint().apply { isFilterBitmap = false }
    private val path = Path()
    private val rect = RectF()

    fun create(id: Int, kind: String, coords: JSONArray, o: JSONObject?) {
        val item = CanvasItem(id, kind)
        item.coords = toFloats(coords)
        if (o != null) item.configure(o)
        items.add(item)
        byId[id] = item
        invalidate()
    }

    fun setCoords(id: Int, coords: JSONArray) {
        byId[id]?.coords = toFloats(coords)
        invalidate()
    }

    fun configureItem(id: Int, o: JSONObject) {
        byId[id]?.configure(o)
        invalidate()
    }

    fun delete(ids: JSONArray?) {
        if (ids == null) {
            items.clear()
            byId.clear()
        } else {
            for (i in 0 until ids.length()) byId.remove(ids.optInt(i))?.let { items.remove(it) }
        }
        invalidate()
    }

    /** Moves [id] directly above item [after] in the display list, or to the bottom when [after] is 0. */
    fun restack(id: Int, after: Int) {
        val item = byId[id] ?: return
        items.remove(item)
        val below = byId[after]
        val at = if (below == null) 0 else items.indexOf(below) + 1
        items.add(at.coerceIn(0, items.size), item)
        invalidate()
    }

    fun textBlock(item: CanvasItem): TextBlock {
        item.font.applyTo(textPaint, 1f)
        return TextBlock.measure(item.text, textPaint, item.wrapWidth)
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(event: MotionEvent): Boolean {
        // Touches are reported to Python by the window; keep the gesture here so it isn't scrolled away.
        if (event.actionMasked == MotionEvent.ACTION_DOWN) parent?.requestDisallowInterceptTouchEvent(true)
        return true
    }

    override fun onDraw(canvas: Canvas) {
        canvas.drawColor(fillColor)
        canvas.save()
        canvas.scale(density, density)
        canvas.translate(-originX, -originY)
        for (item in items) {
            if (item.hidden || item.alpha <= 0f) continue
            itemAlpha = item.alpha
            try {
                draw(canvas, item)
            } catch (e: RuntimeException) {
                // A malformed item must not break the whole canvas.
            }
        }
        canvas.restore()
        if (borderUnits > 0f && relief != "flat") {
            val b = borderUnits * density
            stroke.pathEffect = null
            stroke.strokeWidth = b
            stroke.color = if (relief == "solid") Color.BLACK else TkStyle.darker(fillColor, 0.6f)
            canvas.drawRect(b / 2, b / 2, width - b / 2, height - b / 2, stroke)
        }
    }

    /** The alpha of the item being drawn, applied to every color it uses. */
    private var itemAlpha = 1f

    private fun mod(color: Int): Int {
        if (itemAlpha >= 1f) return color
        val a = ((color ushr 24) * itemAlpha).toInt().coerceIn(0, 255)
        return (a shl 24) or (color and 0x00FFFFFF)
    }

    private fun setupStroke(item: CanvasItem, color: Int) {
        stroke.color = mod(color)
        stroke.strokeWidth = if (item.width <= 0f) 1f / density else item.width
        stroke.strokeCap = when (item.capStyle) {
            "round" -> Paint.Cap.ROUND
            "projecting" -> Paint.Cap.SQUARE
            else -> Paint.Cap.BUTT
        }
        stroke.strokeJoin = when (item.joinStyle) {
            "bevel" -> Paint.Join.BEVEL
            "miter" -> Paint.Join.MITER
            else -> Paint.Join.ROUND
        }
        stroke.pathEffect = item.dash?.let { d ->
            val pattern = if (d.size % 2 == 0) d else d + d
            DashPathEffect(FloatArray(pattern.size) { pattern[it] * maxOf(1f, item.width) }, 0f)
        }
    }

    private fun draw(canvas: Canvas, item: CanvasItem) {
        val c = item.coords
        when (item.kind) {
            "line" -> {
                if (c.size < 4) return
                val color = item.fill ?: return
                buildPath(c, item.smooth, closed = false)
                setupStroke(item, color)
                canvas.drawPath(path, stroke)
                if (item.arrow == "last" || item.arrow == "both") arrowHead(canvas, item, c[c.size - 2], c[c.size - 1], c[c.size - 4], c[c.size - 3], color)
                if (item.arrow == "first" || item.arrow == "both") arrowHead(canvas, item, c[0], c[1], c[2], c[3], color)
            }
            "polygon" -> {
                if (c.size < 4) return
                buildPath(c, item.smooth, closed = true)
                path.fillType = Path.FillType.EVEN_ODD
                item.fill?.let { fill.color = mod(it); canvas.drawPath(path, fill) }
                item.outline?.let { setupStroke(item, it); canvas.drawPath(path, stroke) }
            }
            "rectangle", "oval" -> {
                if (c.size < 4) return
                rect.set(minOf(c[0], c[2]), minOf(c[1], c[3]), maxOf(c[0], c[2]), maxOf(c[1], c[3]))
                val oval = item.kind == "oval"
                item.fill?.let {
                    fill.color = mod(it)
                    if (oval) canvas.drawOval(rect, fill) else canvas.drawRect(rect, fill)
                }
                item.outline?.let {
                    setupStroke(item, it)
                    if (oval) canvas.drawOval(rect, stroke) else canvas.drawRect(rect, stroke)
                }
            }
            "arc" -> {
                if (c.size < 4) return
                rect.set(minOf(c[0], c[2]), minOf(c[1], c[3]), maxOf(c[0], c[2]), maxOf(c[1], c[3]))
                val startAngle = -item.start
                val sweep = -item.extent
                when (item.arcStyle) {
                    "arc" -> item.outline?.let { setupStroke(item, it); canvas.drawArc(rect, startAngle, sweep, false, stroke) }
                    "chord" -> {
                        path.reset()
                        path.arcTo(rect, startAngle, sweep, true)
                        path.close()
                        item.fill?.let { fill.color = mod(it); canvas.drawPath(path, fill) }
                        item.outline?.let { setupStroke(item, it); canvas.drawPath(path, stroke) }
                    }
                    else -> {
                        item.fill?.let { fill.color = mod(it); canvas.drawArc(rect, startAngle, sweep, true, fill) }
                        item.outline?.let { setupStroke(item, it); canvas.drawArc(rect, startAngle, sweep, true, stroke) }
                    }
                }
            }
            "text" -> {
                if (c.size < 2 || item.text.isEmpty()) return
                val color = item.fill ?: return
                val block = textBlock(item)
                textPaint.color = mod(color)
                textPaint.style = Paint.Style.FILL
                val x0 = c[0] - TkLayout.anchorH(item.anchor) * block.width
                val y0 = c[1] - TkLayout.anchorV(item.anchor) * block.height
                canvas.save()
                if (item.angle != 0f) canvas.rotate(-item.angle, c[0], c[1])
                for ((i, line) in block.lines.withIndex()) {
                    val lw = textPaint.measureText(line)
                    val dx = when (item.justify) {
                        "right" -> block.width - lw
                        "center" -> (block.width - lw) / 2
                        else -> 0f
                    }
                    canvas.drawText(line, x0 + dx, y0 + block.ascent + i * block.lineHeight, textPaint)
                }
                canvas.restore()
            }
            "image" -> {
                if (c.size < 2) return
                val bmp = host.images[item.image]?.bitmap ?: return
                val w = bmp.width.toFloat()
                val h = bmp.height.toFloat()
                val x0 = c[0] - TkLayout.anchorH(item.anchor) * w
                val y0 = c[1] - TkLayout.anchorV(item.anchor) * h
                rect.set(x0, y0, x0 + w, y0 + h)
                bitmapPaint.alpha = (255 * itemAlpha).toInt()
                canvas.drawBitmap(bmp, null, rect, bitmapPaint)
            }
        }
    }

    private fun buildPath(c: FloatArray, smooth: Boolean, closed: Boolean) {
        path.reset()
        val n = c.size / 2
        fun x(i: Int) = c[2 * ((i + n) % n)]
        fun y(i: Int) = c[2 * ((i + n) % n) + 1]
        if (!smooth || n < 3) {
            path.moveTo(x(0), y(0))
            for (i in 1 until n) path.lineTo(x(i), y(i))
            if (closed) path.close()
            return
        }
        // Tk's smoothing: a quadratic spline through the midpoints, with the points as controls.
        if (closed) {
            path.moveTo((x(n - 1) + x(0)) / 2, (y(n - 1) + y(0)) / 2)
            for (i in 0 until n) path.quadTo(x(i), y(i), (x(i) + x(i + 1)) / 2, (y(i) + y(i + 1)) / 2)
            path.close()
        } else {
            path.moveTo(x(0), y(0))
            for (i in 1 until n - 1) {
                val last = i == n - 2
                val ex = if (last) x(n - 1) else (x(i) + x(i + 1)) / 2
                val ey = if (last) y(n - 1) else (y(i) + y(i + 1)) / 2
                path.quadTo(x(i), y(i), ex, ey)
            }
        }
    }

    private fun arrowHead(canvas: Canvas, item: CanvasItem, tipX: Float, tipY: Float, fromX: Float, fromY: Float, color: Int) {
        val len = hypot(tipX - fromX, tipY - fromY)
        if (len == 0f) return
        val a = atan2(tipY - fromY, tipX - fromX)
        val (d1, d2, d3) = Triple(item.arrowShape[0], item.arrowShape[1], item.arrowShape[2] + item.width / 2)
        val ux = cos(a)
        val uy = sin(a)
        val p = Path()
        p.moveTo(tipX, tipY)
        p.lineTo(tipX - d2 * ux - d3 * uy, tipY - d2 * uy + d3 * ux)
        p.lineTo(tipX - d1 * ux, tipY - d1 * uy)
        p.lineTo(tipX - d2 * ux + d3 * uy, tipY - d2 * uy - d3 * ux)
        p.close()
        fill.color = mod(color)
        canvas.drawPath(p, fill)
    }

    private fun toFloats(a: JSONArray): FloatArray = FloatArray(a.length()) { a.optDouble(it, 0.0).toFloat() }
}
