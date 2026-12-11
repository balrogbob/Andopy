package io.github.balrogbob.andopy.gui

import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.StateListDrawable
import android.util.TypedValue
import android.view.Gravity
import android.widget.TextView
import org.json.JSONObject
import kotlin.math.ceil

/** A font as sent by Python: a family class, a size in Tk units and style flags. */
data class TkFont(
    val family: String = "sans-serif",
    val size: Float = DEFAULT_SIZE,
    val bold: Boolean = false,
    val italic: Boolean = false,
    val underline: Boolean = false,
    val overstrike: Boolean = false,
) {
    val typeface: Typeface by lazy {
        val style = when {
            bold && italic -> Typeface.BOLD_ITALIC
            bold -> Typeface.BOLD
            italic -> Typeface.ITALIC
            else -> Typeface.NORMAL
        }
        Typeface.create(family, style)
    }

    fun applyTo(view: TextView) {
        view.typeface = typeface
        view.setTextSize(TypedValue.COMPLEX_UNIT_DIP, size)
        var flags = view.paintFlags and (Paint.UNDERLINE_TEXT_FLAG or Paint.STRIKE_THRU_TEXT_FLAG).inv()
        if (underline) flags = flags or Paint.UNDERLINE_TEXT_FLAG
        if (overstrike) flags = flags or Paint.STRIKE_THRU_TEXT_FLAG
        view.paintFlags = flags
    }

    fun applyTo(paint: Paint, density: Float) {
        paint.typeface = typeface
        paint.textSize = size * density
        paint.isUnderlineText = underline
        paint.isStrikeThruText = overstrike
    }

    companion object {
        const val DEFAULT_SIZE = 14.67f

        fun from(o: Any?): TkFont {
            if (o !is JSONObject) return TkFont()
            return TkFont(
                family = o.optString("f", "sans-serif"),
                size = o.optDouble("s", DEFAULT_SIZE.toDouble()).toFloat(),
                bold = o.optBoolean("b"),
                italic = o.optBoolean("i"),
                underline = o.optBoolean("u"),
                overstrike = o.optBoolean("o"),
            )
        }
    }
}

/** Measured multi-line text, shared by canvas text items and Python's bbox/font.measure requests. */
class TextBlock(val lines: List<String>, val width: Float, val lineHeight: Float, val ascent: Float) {
    val height get() = lineHeight * lines.size

    companion object {
        /** Splits [text] into lines, wrapping at [wrapWidth] pixels when it's positive. */
        fun measure(text: String, paint: Paint, wrapWidth: Float): TextBlock {
            val fm = paint.fontMetrics
            val lineHeight = ceil(fm.descent - fm.ascent)
            val lines = ArrayList<String>()
            for (raw in text.split('\n')) {
                if (wrapWidth <= 0f || raw.isEmpty()) {
                    lines.add(raw)
                    continue
                }
                var rest = raw
                while (rest.isNotEmpty()) {
                    var n = paint.breakText(rest, true, wrapWidth, null)
                    if (n <= 0) n = 1
                    if (n < rest.length) {
                        // Break at the last space that fits, like Tk's word wrapping.
                        val space = rest.lastIndexOf(' ', n)
                        if (space > 0) n = space + 1
                    }
                    lines.add(rest.substring(0, n).trimEnd())
                    rest = rest.substring(n)
                }
            }
            var width = 0f
            for (line in lines) width = maxOf(width, paint.measureText(line))
            return TextBlock(lines, width, lineHeight, -fm.ascent)
        }
    }
}

object TkStyle {
    // Default colors, close to Tk on Windows.
    const val FACE = 0xFFF0F0F0.toInt()
    const val BUTTON = 0xFFE1E1E1.toInt()
    const val BUTTON_BORDER = 0xFFADADAD.toInt()
    const val ACTIVE = 0xFFE5F1FB.toInt()
    const val ACCENT = 0xFF0078D7.toInt()
    const val FIELD_BORDER = 0xFF7A7A7A.toInt()
    const val DISABLED_FG = 0xFFA3A3A3.toInt()

    /** Reads a color option: null when absent, [Color.TRANSPARENT] for "" (no color). */
    fun color(o: JSONObject, key: String): Int? {
        if (!o.has(key)) return null
        if (o.isNull(key)) return Color.TRANSPARENT
        return o.optLong(key).toInt()
    }

    /** A filled box with an optional border, for frames, labels and canvases. */
    fun box(fill: Int, relief: String, borderPx: Int): Drawable {
        val d = GradientDrawable()
        d.setColor(fill)
        if (borderPx > 0 && relief != "flat") {
            val stroke = when (relief) {
                "solid" -> Color.BLACK
                "sunken", "groove" -> darker(fill, 0.55f)
                else -> darker(fill, 0.7f)
            }
            d.setStroke(borderPx, stroke)
        }
        return d
    }

    /** A button background that changes color while pressed. */
    fun button(fill: Int, active: Int, relief: String, borderPx: Int, radiusPx: Float): Drawable {
        fun shape(color: Int, border: Int): GradientDrawable = GradientDrawable().apply {
            setColor(color)
            cornerRadius = radiusPx
            if (borderPx > 0 && relief != "flat") setStroke(borderPx, border)
        }
        val border = if (fill == BUTTON) BUTTON_BORDER else darker(fill, 0.7f)
        return StateListDrawable().apply {
            addState(intArrayOf(android.R.attr.state_pressed), shape(active, ACCENT))
            addState(intArrayOf(), shape(fill, border))
        }
    }

    /** An entry field background with a border that turns blue while focused. */
    fun field(fill: Int, borderPx: Int): Drawable {
        fun shape(border: Int): GradientDrawable = GradientDrawable().apply {
            setColor(fill)
            setStroke(borderPx, border)
        }
        return StateListDrawable().apply {
            addState(intArrayOf(android.R.attr.state_focused), shape(ACCENT))
            addState(intArrayOf(), shape(FIELD_BORDER))
        }
    }

    fun darker(color: Int, factor: Float): Int = Color.argb(
        Color.alpha(color),
        (Color.red(color) * factor).toInt(),
        (Color.green(color) * factor).toInt(),
        (Color.blue(color) * factor).toInt(),
    )

    fun tint(color: Int) = ColorStateList.valueOf(color)

    /** Gravity for a Tk anchor (n, ne, e, se, s, sw, w, nw or center). */
    fun gravity(anchor: String): Int {
        val h = when {
            anchor == "center" -> Gravity.CENTER_HORIZONTAL
            anchor.endsWith("w") -> Gravity.START
            anchor.endsWith("e") -> Gravity.END
            else -> Gravity.CENTER_HORIZONTAL
        }
        val v = when {
            anchor == "center" -> Gravity.CENTER_VERTICAL
            anchor.startsWith("n") -> Gravity.TOP
            anchor.startsWith("s") -> Gravity.BOTTOM
            else -> Gravity.CENTER_VERTICAL
        }
        return h or v
    }

    fun textAlignment(justify: String): Int = when (justify) {
        "left" -> android.view.View.TEXT_ALIGNMENT_VIEW_START
        "right" -> android.view.View.TEXT_ALIGNMENT_VIEW_END
        else -> android.view.View.TEXT_ALIGNMENT_CENTER
    }
}
