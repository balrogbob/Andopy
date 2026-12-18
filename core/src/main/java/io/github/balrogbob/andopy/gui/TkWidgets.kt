package io.github.balrogbob.andopy.gui

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.drawable.BitmapDrawable
import android.graphics.drawable.ColorDrawable
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.text.method.PasswordTransformationMethod
import android.text.method.SingleLineTransformationMethod
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.ArrayAdapter
import android.widget.CompoundButton
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ListPopupWindow
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.widget.AppCompatCheckBox
import androidx.appcompat.widget.AppCompatEditText
import androidx.appcompat.widget.AppCompatRadioButton
import androidx.appcompat.widget.AppCompatTextView
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * The Android side of one Tk widget. Python sends Tk option names and values (colors as
 * ARGB numbers, sizes in Tk units); each widget applies the ones that make sense for it.
 */
abstract class TkWidget(val host: GuiHost, val id: Int) {
    abstract val view: View
    val lp = TkLayoutParams()
    protected val context: Context get() = host.context

    /** Where children managed by pack/grid/place go, for frames and windows. */
    open val container: TkContainer? get() = null

    open fun configure(o: JSONObject) {}
    open fun onDestroy() {}

    /** Called when an image this widget may show changed. */
    open fun imageChanged(imageId: Int) {}

    protected fun px(units: Double) = host.px(units)
    protected fun px(o: JSONObject, key: String, default: Double) = px(o.optDouble(key, default))

    protected fun tag() {
        view.setTag(GuiHost.TAG_ID, id)
    }
}

/** frame and labelframe. */
class TkFrameWidget(host: GuiHost, id: Int, labelled: Boolean) : TkWidget(host, id) {
    private val frame = TkContainer(context)
    override val view: View get() = frame
    override val container get() = frame
    private var bg = TkStyle.FACE
    private var relief = if (labelled) "groove" else "flat"
    private var bd = if (labelled) 2.0 else 0.0

    init {
        tag()
        if (labelled) frame.label = ""
        apply()
    }

    override fun configure(o: JSONObject) {
        TkStyle.color(o, "background")?.let { bg = it }
        if (o.has("relief")) relief = o.optString("relief")
        if (o.has("borderwidth")) bd = o.optDouble("borderwidth")
        if (o.has("width")) frame.ownW = px(o, "width", 0.0)
        if (o.has("height")) frame.ownH = px(o, "height", 0.0)
        if (o.has("padx")) frame.padX = px(o, "padx", 0.0)
        if (o.has("pady")) frame.padY = px(o, "pady", 0.0)
        if (o.has("text")) frame.label = o.optString("text")
        if (o.has("font")) TkFont.from(o.opt("font")).applyTo(frame.labelPaint, host.density)
        TkStyle.color(o, "foreground")?.let { frame.labelPaint.color = it }
        apply()
    }

    private fun apply() {
        frame.border = px(bd)
        frame.background = if (frame.label != null) ColorDrawable(bg) else TkStyle.box(bg, relief, px(bd))
        frame.requestLayout()
        frame.invalidate()
    }
}

/** label, message, button and menubutton: text and/or an image. */
open class TkLabelWidget(host: GuiHost, id: Int, private val isButton: Boolean) : TkWidget(host, id) {
    protected val tv = AppCompatTextView(context)
    override val view: View get() = tv

    private var bg = if (isButton) TkStyle.BUTTON else TkStyle.FACE
    private var fg = Color.BLACK
    private var activeBg = TkStyle.ACTIVE
    private var disabledFg = TkStyle.DISABLED_FG
    private var relief = if (isButton) "raised" else "flat"
    private var bd = if (isButton) 1.0 else 0.0
    private var padX = if (isButton) 10.0 else 1.0
    private var padY = if (isButton) 5.0 else 1.0
    private var widthChars = 0.0
    private var heightLines = 0.0
    private var image = 0
    private var compound = "none"
    private var font = TkFont()
    private var state = "normal"
    private var anchor = "center"
    private var text = ""

    init {
        tag()
        tv.includeFontPadding = false
        if (isButton) {
            tv.isClickable = true
            tv.isFocusable = true
            tv.setOnClickListener { if (state != "disabled") host.emit(JSONObject().put("t", "cmd").put("id", id)) }
        }
        refresh()
    }

    override fun configure(o: JSONObject) {
        if (o.has("text")) text = o.optString("text")
        TkStyle.color(o, "background")?.let { bg = it }
        TkStyle.color(o, "foreground")?.let { fg = it }
        TkStyle.color(o, "activebackground")?.let { activeBg = it }
        TkStyle.color(o, "disabledforeground")?.let { disabledFg = it }
        if (o.has("relief")) relief = o.optString("relief")
        if (o.has("borderwidth")) bd = o.optDouble("borderwidth")
        if (o.has("padx")) padX = o.optDouble("padx")
        if (o.has("pady")) padY = o.optDouble("pady")
        if (o.has("width")) widthChars = o.optDouble("width")
        if (o.has("height")) heightLines = o.optDouble("height")
        if (o.has("image")) image = o.optInt("image")
        if (o.has("compound")) compound = o.optString("compound")
        if (o.has("font")) font = TkFont.from(o.opt("font"))
        if (o.has("state")) state = o.optString("state")
        if (o.has("anchor")) anchor = o.optString("anchor")
        if (o.has("justify")) tv.textAlignment = TkStyle.textAlignment(o.optString("justify"))
        if (o.has("wraplength")) {
            val w = px(o, "wraplength", 0.0)
            tv.maxWidth = if (w > 0) w + tv.paddingLeft + tv.paddingRight else Int.MAX_VALUE
        }
        refresh()
    }

    override fun imageChanged(imageId: Int) {
        if (imageId == image) refresh()
    }

    private fun refresh() {
        font.applyTo(tv)
        tv.setTextColor(if (state == "disabled") disabledFg else fg)
        tv.isEnabled = state != "disabled"
        val bdPx = px(bd)
        tv.setPadding(px(padX) + bdPx, px(padY) + bdPx, px(padX) + bdPx, px(padY) + bdPx)
        tv.background = if (isButton && relief != "flat") {
            TkStyle.button(bg, activeBg, relief, max(bdPx, 1), 2 * host.density)
        } else if (isButton) {
            TkStyle.button(bg, activeBg, relief, 0, 0f)
        } else {
            TkStyle.box(bg, relief, bdPx)
        }
        tv.gravity = TkStyle.gravity(anchor)

        val bmp = host.images[image]?.bitmap
        val hasImage = bmp != null
        if (bmp != null) {
            val d = BitmapDrawable(context.resources, bmp)
            d.paint.isFilterBitmap = false
            d.setBounds(0, 0, px(bmp.width.toDouble()), px(bmp.height.toDouble()))
            tv.compoundDrawablePadding = if (compound == "none") 0 else px(2.0)
            when (compound) {
                "top" -> tv.setCompoundDrawables(null, d, null, null)
                "bottom" -> tv.setCompoundDrawables(null, null, null, d)
                "right" -> tv.setCompoundDrawables(null, null, d, null)
                "left" -> tv.setCompoundDrawables(d, null, null, null)
                else -> tv.setCompoundDrawables(null, d, null, null)
            }
        } else {
            tv.setCompoundDrawables(null, null, null, null)
        }
        // An image hides the text unless compound says where to put it.
        tv.text = if (hasImage && compound == "none") "" else text

        // Tk sizes: characters for text, pixels for images.
        val hPad = tv.paddingLeft + tv.paddingRight
        val vPad = tv.paddingTop + tv.paddingBottom
        lp.fixedW = when {
            widthChars <= 0 -> -1
            hasImage -> px(widthChars) + hPad
            else -> (widthChars * tv.paint.measureText("0")).roundToInt() + hPad
        }
        lp.fixedH = when {
            heightLines <= 0 -> -1
            hasImage -> px(heightLines) + vPad
            else -> (heightLines * tv.lineHeight).roundToInt() + vPad
        }
        tv.requestLayout()
    }
}

/** checkbutton and radiobutton. Python owns the variable; this only shows and reports the state. */
class TkCheckWidget(host: GuiHost, id: Int, radio: Boolean) : TkWidget(host, id) {
    private val button: CompoundButton = if (radio) AppCompatRadioButton(context) else AppCompatCheckBox(context)
    override val view: View get() = button
    private var updating = false
    private var font = TkFont()

    init {
        tag()
        button.setTextColor(Color.BLACK)
        button.setBackgroundColor(TkStyle.FACE)
        button.buttonTintList = TkStyle.tint(TkStyle.ACCENT)
        font.applyTo(button)
        button.setOnCheckedChangeListener { _, checked ->
            if (!updating) host.emit(JSONObject().put("t", "check").put("id", id).put("v", checked))
        }
    }

    override fun configure(o: JSONObject) {
        if (o.has("text")) button.text = o.optString("text")
        TkStyle.color(o, "foreground")?.let { button.setTextColor(it) }
        TkStyle.color(o, "background")?.let { button.setBackgroundColor(it) }
        TkStyle.color(o, "selectcolor")?.let { if (it != Color.TRANSPARENT && it != Color.WHITE) button.buttonTintList = TkStyle.tint(it) }
        if (o.has("font")) {
            font = TkFont.from(o.opt("font"))
            font.applyTo(button)
        }
        if (o.has("state")) button.isEnabled = o.optString("state") != "disabled"
        if (o.has("checked")) {
            updating = true
            button.isChecked = o.optBoolean("checked")
            updating = false
        }
        if (o.has("width")) {
            val w = o.optDouble("width")
            lp.fixedW = if (w > 0) (w * button.paint.measureText("0")).roundToInt() + px(32.0) else -1
            button.requestLayout()
        }
    }
}

/** entry and text: editable text, mirrored to Python on every change. */
class TkEntryWidget(host: GuiHost, id: Int, private val multiline: Boolean) : TkWidget(host, id) {
    private val edit = AppCompatEditText(context)
    override val view: View get() = edit
    private var updating = false
    private var font = TkFont(family = if (multiline) "monospace" else "sans-serif")
    private var widthChars = if (multiline) 80.0 else 20.0
    private var heightLines = if (multiline) 24.0 else 0.0
    private var bg = Color.WHITE
    private var state = "normal"
    private val keyListener = edit.keyListener

    init {
        tag()
        edit.setTextColor(Color.BLACK)
        edit.setHintTextColor(Color.GRAY)
        edit.includeFontPadding = false
        edit.setPadding(px(4.0), px(3.0), px(4.0), px(3.0))
        if (multiline) {
            edit.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            edit.gravity = Gravity.TOP or Gravity.START
            edit.isVerticalScrollBarEnabled = true
        } else {
            edit.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            edit.isSingleLine = true
            edit.imeOptions = EditorInfo.IME_ACTION_DONE or EditorInfo.IME_FLAG_NO_EXTRACT_UI
            edit.gravity = Gravity.CENTER_VERTICAL or Gravity.START
            edit.setOnEditorActionListener { _, _, event ->
                if (event == null || event.action == android.view.KeyEvent.ACTION_DOWN) {
                    host.emitKey(id, "down", "Return", "\r")
                    host.emitKey(id, "up", "Return", "\r")
                }
                true
            }
        }
        edit.imeOptions = edit.imeOptions or EditorInfo.IME_FLAG_NO_EXTRACT_UI
        edit.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                if (!updating) host.emit(JSONObject().put("t", "text").put("id", id).put("v", s.toString()))
            }
        })
        edit.setOnFocusChangeListener { _, hasFocus ->
            host.emit(JSONObject().put("t", "focus").put("id", id).put("v", hasFocus))
        }
        refresh()
    }

    override fun configure(o: JSONObject) {
        if (o.has("text")) {
            val text = o.optString("text")
            if (edit.text.toString() != text) {
                updating = true
                val sel = edit.selectionEnd
                edit.setText(text)
                edit.setSelection(sel.coerceIn(0, text.length))
                updating = false
            }
        }
        TkStyle.color(o, "background")?.let { bg = it }
        TkStyle.color(o, "foreground")?.let { edit.setTextColor(it) }
        TkStyle.color(o, "selectbackground")?.let { edit.highlightColor = it }
        if (o.has("font")) font = TkFont.from(o.opt("font"))
        if (o.has("width")) widthChars = o.optDouble("width")
        if (o.has("height")) heightLines = o.optDouble("height")
        if (o.has("justify")) edit.textAlignment = TkStyle.textAlignment(o.optString("justify"))
        if (o.has("show")) {
            val show = o.optString("show")
            edit.transformationMethod = if (show.isNotEmpty()) PasswordTransformationMethod.getInstance()
            else if (multiline) null else SingleLineTransformationMethod.getInstance()
        }
        if (o.has("wrap") && multiline) edit.setHorizontallyScrolling(o.optString("wrap") == "none")
        if (o.has("state")) state = o.optString("state")
        refresh()
    }

    fun append(text: String) {
        updating = true
        edit.text?.append(text)
        updating = false
    }

    fun scrollToEnd() {
        edit.post {
            val layout = edit.layout ?: return@post
            val y = layout.height - (edit.height - edit.paddingTop - edit.paddingBottom)
            edit.scrollTo(0, max(0, y))
        }
    }

    private fun refresh() {
        font.applyTo(edit)
        edit.background = TkStyle.field(bg, max(1, px(1.0)))
        val editable = state == "normal"
        edit.keyListener = if (editable) keyListener else null
        edit.isFocusable = state != "disabled"
        edit.isFocusableInTouchMode = state != "disabled"
        edit.alpha = if (state == "disabled") 0.6f else 1f
        val hPad = edit.paddingLeft + edit.paddingRight
        val vPad = edit.paddingTop + edit.paddingBottom
        lp.fixedW = if (widthChars > 0) (widthChars * edit.paint.measureText("0")).roundToInt() + hPad else -1
        lp.fixedH = if (multiline && heightLines > 0) (heightLines * edit.lineHeight).roundToInt() + vPad else -1
        edit.requestLayout()
    }
}

class TkCanvasWidget(host: GuiHost, id: Int) : TkWidget(host, id) {
    val canvas = TkCanvasView(context, host)
    override val view: View get() = canvas
    private var w = 378.0
    private var h = 265.0
    private var bd = 0.0
    private var hl = 1.0

    init {
        tag()
        size()
    }

    override fun configure(o: JSONObject) {
        if (o.has("width")) w = o.optDouble("width")
        if (o.has("height")) h = o.optDouble("height")
        if (o.has("borderwidth")) bd = o.optDouble("borderwidth")
        if (o.has("highlightthickness")) hl = o.optDouble("highlightthickness")
        if (o.has("relief")) canvas.relief = o.optString("relief")
        TkStyle.color(o, "background")?.let { canvas.fillColor = if (it == Color.TRANSPARENT) TkStyle.FACE else it }
        canvas.borderUnits = bd.toFloat()
        size()
        canvas.invalidate()
    }

    override fun imageChanged(imageId: Int) = canvas.invalidate()

    private fun size() {
        lp.fixedW = px(w + 2 * (bd + hl))
        lp.fixedH = px(h + 2 * (bd + hl))
        canvas.requestLayout()
    }
}

/** scale: a slider with an optional label and value, horizontal or vertical. */
class TkScaleWidget(host: GuiHost, id: Int) : TkWidget(host, id) {
    private val scale = ScaleView(context)
    override val view: View get() = scale

    init {
        tag()
    }

    override fun configure(o: JSONObject) {
        with(scale) {
            if (o.has("from")) from = o.optDouble("from")
            if (o.has("to")) to = o.optDouble("to")
            if (o.has("resolution")) resolution = o.optDouble("resolution")
            if (o.has("digits")) digits = o.optInt("digits")
            if (o.has("value")) value = o.optDouble("value")
            if (o.has("orient")) horizontal = o.optString("orient") == "horizontal"
            if (o.has("length")) length = o.optDouble("length").toFloat()
            if (o.has("width")) thickness = o.optDouble("width").toFloat()
            if (o.has("sliderlength")) slider = o.optDouble("sliderlength").toFloat()
            if (o.has("showvalue")) showValue = o.optBoolean("showvalue")
            if (o.has("label")) label = o.optString("label")
            if (o.has("state")) active = o.optString("state") != "disabled"
            TkStyle.color(o, "background")?.let { bg = it }
            TkStyle.color(o, "foreground")?.let { fg = it }
            TkStyle.color(o, "troughcolor")?.let { trough = it }
            if (o.has("font")) TkFont.from(o.opt("font")).applyTo(textPaint, 1f)
            requestLayout()
            invalidate()
        }
    }

    @SuppressLint("ViewConstructor")
    private inner class ScaleView(context: Context) : View(context) {
        var from = 0.0
        var to = 100.0
        var resolution = 1.0
        var digits = 0
        var value = 0.0
        var horizontal = false
        var length = 100f
        var thickness = 15f
        var slider = 30f
        var showValue = true
        var label = ""
        var active = true
        var bg = TkStyle.FACE
        var fg = Color.BLACK
        var trough = 0xFFC3C3C3.toInt()
        val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = TkFont.DEFAULT_SIZE }
        private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
        private val d = host.density
        private val pad = 2f

        private val lineH get() = textPaint.fontMetrics.let { it.descent - it.ascent }
        private val valueW get() = maxOf(textPaint.measureText(format(from)), textPaint.measureText(format(to)))

        fun format(v: Double): String {
            if (digits > 0) return "%.${max(0, digits - 1 - kotlin.math.log10(maxOf(abs(from), abs(to), 1.0)).toInt())}f".format(v)
            if (resolution >= 1.0 || resolution <= 0.0) return v.roundToLong().toString()
            val decimals = maxOf(0, -kotlin.math.floor(kotlin.math.log10(resolution)).toInt())
            return "%.${decimals}f".format(v)
        }

        private fun Double.roundToLong() = kotlin.math.round(this).toLong()

        override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
            val labelH = if (label.isNotEmpty()) lineH else 0f
            val w: Float
            val h: Float
            if (horizontal) {
                w = length + 2 * pad
                h = labelH + (if (showValue) lineH else 0f) + thickness + 2 * pad
            } else {
                w = (if (showValue) valueW + 4 else 0f) + thickness + 2 * pad + (if (label.isNotEmpty()) textPaint.measureText(label) + 4 else 0f)
                h = length + 2 * pad
            }
            setMeasuredDimension(
                resolveSize((w * d).roundToInt(), widthMeasureSpec),
                resolveSize((h * d).roundToInt(), heightMeasureSpec),
            )
        }

        private fun fraction(): Float = if (to == from) 0f else ((value - from) / (to - from)).toFloat().coerceIn(0f, 1f)

        override fun onDraw(canvas: Canvas) {
            canvas.drawColor(bg)
            canvas.save()
            canvas.scale(d, d)
            val w = width / d
            val h = height / d
            textPaint.color = fg
            val asc = -textPaint.fontMetrics.ascent
            if (horizontal) {
                var y = pad
                if (label.isNotEmpty()) {
                    canvas.drawText(label, pad, y + asc, textPaint)
                    y += lineH
                }
                val track = w - 2 * pad
                val sx = pad + fraction() * (track - slider)
                if (showValue) {
                    val text = format(value)
                    val tx = (sx + slider / 2 - textPaint.measureText(text) / 2).coerceIn(0f, w - textPaint.measureText(text))
                    canvas.drawText(text, tx, y + asc, textPaint)
                    y += lineH
                }
                paint.color = trough
                canvas.drawRect(pad, y, w - pad, y + thickness, paint)
                paint.color = if (active) TkStyle.ACCENT else TkStyle.DISABLED_FG
                canvas.drawRect(sx, y, sx + slider, y + thickness, paint)
            } else {
                var x = pad
                if (label.isNotEmpty()) {
                    canvas.drawText(label, x, pad + asc, textPaint)
                    x += textPaint.measureText(label) + 4
                }
                val track = h - 2 * pad
                val sy = pad + fraction() * (track - slider)
                if (showValue) {
                    val text = format(value)
                    canvas.drawText(text, x + valueW - textPaint.measureText(text), (sy + slider / 2 + asc / 2).coerceIn(asc, h), textPaint)
                    x += valueW + 4
                }
                paint.color = trough
                canvas.drawRect(x, pad, x + thickness, h - pad, paint)
                paint.color = if (active) TkStyle.ACCENT else TkStyle.DISABLED_FG
                canvas.drawRect(x, sy, x + thickness, sy + slider, paint)
            }
            canvas.restore()
        }

        @SuppressLint("ClickableViewAccessibility")
        override fun onTouchEvent(event: MotionEvent): Boolean {
            if (!active) return false
            if (event.actionMasked == MotionEvent.ACTION_DOWN) parent?.requestDisallowInterceptTouchEvent(true)
            val f = if (horizontal) {
                (event.x / d - pad - slider / 2) / (width / d - 2 * pad - slider)
            } else {
                (event.y / d - pad - slider / 2) / (height / d - 2 * pad - slider)
            }
            var v = from + f.coerceIn(0f, 1f) * (to - from)
            if (resolution > 0) v = from + kotlin.math.round((v - from) / resolution) * resolution
            if (v != value) {
                value = v
                invalidate()
                host.emit(JSONObject().put("t", "value").put("id", id).put("v", v))
            }
            return true
        }
    }
}

/** listbox: a list of lines with single or multiple selection. */
class TkListboxWidget(host: GuiHost, id: Int) : TkWidget(host, id) {
    private val list = RecyclerView(context)
    override val view: View get() = list
    private var items = emptyList<String>()
    private val selected = HashSet<Int>()
    private var multiple = false
    private var font = TkFont()
    private var fg = Color.BLACK
    private var selBg = TkStyle.ACCENT
    private var selFg = Color.WHITE
    private var widthChars = 20.0
    private var heightRows = 10.0
    private val measure = TextView(context)

    private val adapter = object : RecyclerView.Adapter<RecyclerView.ViewHolder>() {
        override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): RecyclerView.ViewHolder {
            val tv = TextView(parent.context)
            tv.setPadding(px(3.0), px(2.0), px(3.0), px(2.0))
            tv.isSingleLine = true
            tv.layoutParams = RecyclerView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
            return object : RecyclerView.ViewHolder(tv) {}
        }

        override fun getItemCount() = items.size

        override fun onBindViewHolder(holder: RecyclerView.ViewHolder, position: Int) {
            val tv = holder.itemView as TextView
            tv.text = items[position]
            font.applyTo(tv)
            val sel = position in selected
            tv.setTextColor(if (sel) selFg else fg)
            tv.setBackgroundColor(if (sel) selBg else Color.TRANSPARENT)
            tv.setOnClickListener {
                val pos = holder.bindingAdapterPosition
                if (pos == RecyclerView.NO_POSITION) return@setOnClickListener
                if (multiple) {
                    if (!selected.remove(pos)) selected.add(pos)
                } else {
                    selected.clear()
                    selected.add(pos)
                }
                notifyDataSetChanged()
                host.emit(JSONObject().put("t", "sel").put("id", id).put("v", JSONArray(selected.sorted())))
            }
        }
    }

    init {
        tag()
        list.layoutManager = LinearLayoutManager(context)
        list.adapter = adapter
        list.background = TkStyle.field(Color.WHITE, max(1, px(1.0)))
        list.setPadding(px(1.0), px(1.0), px(1.0), px(1.0))
        list.isVerticalScrollBarEnabled = true
        size()
    }

    @SuppressLint("NotifyDataSetChanged")
    override fun configure(o: JSONObject) {
        o.optJSONArray("items")?.let { a -> items = List(a.length()) { a.optString(it) } }
        o.optJSONArray("selection")?.let { a ->
            selected.clear()
            for (i in 0 until a.length()) selected.add(a.optInt(i))
        }
        if (o.has("selectmode")) multiple = o.optString("selectmode") in setOf("multiple", "extended")
        if (o.has("font")) font = TkFont.from(o.opt("font"))
        TkStyle.color(o, "foreground")?.let { fg = it }
        TkStyle.color(o, "background")?.let { list.background = TkStyle.field(it, max(1, px(1.0))) }
        TkStyle.color(o, "selectbackground")?.let { selBg = it }
        TkStyle.color(o, "selectforeground")?.let { selFg = it }
        if (o.has("width")) widthChars = o.optDouble("width")
        if (o.has("height")) heightRows = o.optDouble("height")
        if (o.has("see")) list.scrollToPosition(o.optInt("see").coerceIn(0, max(0, items.size - 1)))
        adapter.notifyDataSetChanged()
        size()
    }

    fun rowHeight(): Int {
        font.applyTo(measure)
        return measure.lineHeight + px(4.0)
    }

    /** The index of the row at [y] pixels from the top. */
    fun nearest(y: Int): Int {
        val child = list.findChildViewUnder(0f, y.toFloat())
        val pos = if (child != null) list.getChildAdapterPosition(child) else -1
        return if (pos >= 0) pos else if (items.isEmpty()) -1 else items.size - 1
    }

    private fun size() {
        font.applyTo(measure)
        lp.fixedW = if (widthChars > 0) (widthChars * measure.paint.measureText("0")).roundToInt() + px(8.0) else -1
        lp.fixedH = if (heightRows > 0) (heightRows * rowHeight()).roundToInt() + px(2.0) else -1
        list.requestLayout()
    }
}

/** spinbox and combobox: an entry with arrow buttons or a drop-down list. */
class TkSpinWidget(host: GuiHost, id: Int, private val combo: Boolean) : TkWidget(host, id) {
    private val row = LinearLayout(context)
    override val view: View get() = row
    private val edit = AppCompatEditText(context)
    private var updating = false
    private var values = emptyList<String>()
    private var font = TkFont()
    private var widthChars = 20.0
    private var readonly = false
    private val keyListener = edit.keyListener

    init {
        tag()
        row.orientation = LinearLayout.HORIZONTAL
        row.background = TkStyle.field(Color.WHITE, max(1, px(1.0)))
        row.gravity = Gravity.CENTER_VERTICAL
        edit.background = null
        edit.isSingleLine = true
        edit.includeFontPadding = false
        edit.setTextColor(Color.BLACK)
        edit.setPadding(px(4.0), px(3.0), px(2.0), px(3.0))
        edit.imeOptions = EditorInfo.IME_ACTION_DONE or EditorInfo.IME_FLAG_NO_EXTRACT_UI
        edit.setOnEditorActionListener { _, _, event ->
            if (event == null || event.action == android.view.KeyEvent.ACTION_DOWN) {
                host.emitKey(id, "down", "Return", "\r")
                host.emitKey(id, "up", "Return", "\r")
            }
            true
        }
        edit.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                if (!updating) host.emit(JSONObject().put("t", "text").put("id", id).put("v", s.toString()))
            }
        })
        edit.setOnFocusChangeListener { _, hasFocus ->
            host.emit(JSONObject().put("t", "focus").put("id", id).put("v", hasFocus))
        }
        row.addView(edit, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        if (combo) {
            val arrow = smallButton("▼") { showList() }
            row.addView(arrow)
            edit.setOnClickListener { if (readonly) showList() }
        } else {
            val arrows = LinearLayout(context)
            arrows.orientation = LinearLayout.VERTICAL
            arrows.addView(smallButton("▲") { host.emit(JSONObject().put("t", "spin").put("id", id).put("v", 1)) })
            arrows.addView(smallButton("▼") { host.emit(JSONObject().put("t", "spin").put("id", id).put("v", -1)) })
            row.addView(arrows)
        }
        refresh()
    }

    private fun smallButton(text: String, onClick: () -> Unit): TextView {
        val b = TextView(context)
        b.text = text
        b.setTextColor(Color.DKGRAY)
        b.textSize = if (combo) 12f else 8f
        b.gravity = Gravity.CENTER
        b.setPadding(px(6.0), 0, px(6.0), 0)
        b.isClickable = true
        b.setOnClickListener { onClick() }
        return b
    }

    private fun showList() {
        if (values.isEmpty()) return
        val popup = ListPopupWindow(context)
        popup.anchorView = row
        popup.setAdapter(ArrayAdapter(context, android.R.layout.simple_list_item_1, values))
        popup.setOnItemClickListener { _, _, position, _ ->
            popup.dismiss()
            host.emit(JSONObject().put("t", "combo").put("id", id).put("v", position))
        }
        popup.show()
    }

    override fun configure(o: JSONObject) {
        if (o.has("text")) {
            val text = o.optString("text")
            if (edit.text.toString() != text) {
                updating = true
                edit.setText(text)
                edit.setSelection(text.length)
                updating = false
            }
        }
        o.optJSONArray("values")?.let { a -> values = List(a.length()) { a.optString(it) } }
        if (o.has("font")) font = TkFont.from(o.opt("font"))
        TkStyle.color(o, "foreground")?.let { edit.setTextColor(it) }
        TkStyle.color(o, "background")?.let { row.background = TkStyle.field(it, max(1, px(1.0))) }
        if (o.has("width")) widthChars = o.optDouble("width")
        if (o.has("justify")) edit.textAlignment = TkStyle.textAlignment(o.optString("justify"))
        if (o.has("state")) {
            val state = o.optString("state")
            readonly = state == "readonly" || state == "disabled"
            edit.keyListener = if (readonly) null else keyListener
            row.alpha = if (state == "disabled") 0.6f else 1f
            row.isEnabled = state != "disabled"
        }
        refresh()
    }

    private fun refresh() {
        font.applyTo(edit)
        lp.fixedW = if (widthChars > 0) (widthChars * edit.paint.measureText("0")).roundToInt() + px(30.0) else -1
        row.requestLayout()
    }
}

class TkProgressWidget(host: GuiHost, id: Int) : TkWidget(host, id) {
    private val bar = ProgressBar(context, null, android.R.attr.progressBarStyleHorizontal)
    override val view: View get() = bar
    private var maximum = 100.0

    init {
        tag()
        bar.max = 10000
        bar.progressTintList = TkStyle.tint(0xFF06B025.toInt())
        lp.fixedW = px(100.0)
    }

    override fun configure(o: JSONObject) {
        if (o.has("maximum")) maximum = o.optDouble("maximum", 100.0)
        if (o.has("mode")) bar.isIndeterminate = o.optString("mode") == "indeterminate"
        if (o.has("value")) bar.progress = if (maximum > 0) (o.optDouble("value") / maximum * 10000).roundToInt() else 0
        if (o.has("length")) lp.fixedW = px(o, "length", 100.0)
        bar.requestLayout()
    }
}

/** scrollbar (Android widgets scroll by themselves, so it takes no room) and separator. */
class TkPlainWidget(host: GuiHost, id: Int, separator: Boolean) : TkWidget(host, id) {
    private val plain = View(context)
    override val view: View get() = plain

    init {
        tag()
        if (separator) {
            plain.setBackgroundColor(TkStyle.BUTTON_BORDER)
            lp.fixedW = max(1, px(1.0))
            lp.fixedH = max(1, px(1.0))
        } else {
            lp.fixedW = 0
            lp.fixedH = 0
        }
    }

    override fun configure(o: JSONObject) {}
}

/** ttk.Notebook: a row of tabs over the selected child. */
class TkNotebookWidget(host: GuiHost, id: Int) : TkWidget(host, id) {
    private val box = LinearLayout(context)
    override val view: View get() = box
    private val strip = LinearLayout(context)
    private val content = FrameLayout(context)
    private var tabs = JSONArray()
    private var selected = 0

    init {
        tag()
        box.orientation = LinearLayout.VERTICAL
        box.setBackgroundColor(TkStyle.FACE)
        val scroll = HorizontalScrollView(context)
        scroll.isHorizontalScrollBarEnabled = false
        scroll.addView(strip)
        box.addView(scroll)
        content.background = TkStyle.box(Color.WHITE, "solid", 0)
        box.addView(content, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
    }

    override fun configure(o: JSONObject) {
        o.optJSONArray("tabs")?.let { tabs = it }
        if (o.has("sel")) selected = o.optInt("sel")
        rebuild()
    }

    private fun rebuild() {
        strip.removeAllViews()
        val keep = HashSet<View>()
        for (i in 0 until tabs.length()) {
            val t = tabs.optJSONObject(i) ?: continue
            val child = host.widgets[t.optInt("id")]?.view ?: continue
            keep.add(child)
            if (child.parent !== content) {
                (child.parent as? ViewGroup)?.removeView(child)
                content.addView(child, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
            }
            child.visibility = if (i == selected) View.VISIBLE else View.INVISIBLE
            if (t.optString("state") == "hidden") continue
            val tab = TextView(context)
            tab.text = t.optString("text")
            tab.setPadding(px(12.0), px(6.0), px(12.0), px(6.0))
            tab.setTextColor(if (i == selected) TkStyle.ACCENT else Color.BLACK)
            tab.setBackgroundColor(if (i == selected) Color.WHITE else TkStyle.FACE)
            tab.isEnabled = t.optString("state") != "disabled"
            tab.setOnClickListener { host.emit(JSONObject().put("t", "tab").put("id", id).put("v", i)) }
            strip.addView(tab)
        }
        for (i in content.childCount - 1 downTo 0) {
            if (content.getChildAt(i) !in keep) content.removeViewAt(i)
        }
        box.requestLayout()
    }
}

/**
 * A Tk window (the root or a Toplevel): an optional menu bar over a scrollable frame.
 * Touches anywhere in it can be reported to Python for bind("<Button-1>") and friends.
 */
class TkWindow(host: GuiHost, id: Int) : TkWidget(host, id) {
    private val root = WindowView(context)
    override val view: View get() = root
    private val frame = TkContainer(context)
    override val container get() = frame
    val menuBar = LinearLayout(context)
    private val menuScroll = HorizontalScrollView(context)
    val scroll = ScrollView(context)
    var title = "tk"
    var withdrawn = false
    var reportTouches = false

    init {
        root.orientation = LinearLayout.VERTICAL
        root.setBackgroundColor(TkStyle.FACE)
        menuScroll.isHorizontalScrollBarEnabled = false
        menuScroll.addView(menuBar)
        menuScroll.setBackgroundColor(Color.WHITE)
        menuScroll.visibility = View.GONE
        root.addView(menuScroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        scroll.isFillViewport = true
        scroll.addView(frame, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        root.addView(scroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        frame.setTag(GuiHost.TAG_ID, id)
        frame.setBackgroundColor(TkStyle.FACE)
    }

    override fun configure(o: JSONObject) {
        TkStyle.color(o, "background")?.let {
            frame.setBackgroundColor(it)
            root.setBackgroundColor(it)
        }
        if (o.has("padx")) frame.padX = px(o, "padx", 0.0)
        if (o.has("pady")) frame.padY = px(o, "pady", 0.0)
        frame.requestLayout()
    }

    fun setMenu(items: JSONArray?) {
        menuBar.removeAllViews()
        if (items == null || items.length() == 0) {
            menuScroll.visibility = View.GONE
            return
        }
        menuScroll.visibility = View.VISIBLE
        for (i in 0 until items.length()) {
            val item = items.optJSONObject(i) ?: continue
            if (item.optString("k") == "separator") continue
            val tab = TextView(context)
            tab.text = item.optString("l")
            tab.setTextColor(if (item.optBoolean("e", true)) Color.BLACK else TkStyle.DISABLED_FG)
            tab.setPadding(px(10.0), px(6.0), px(10.0), px(6.0))
            TkFont().applyTo(tab)
            tab.isClickable = true
            tab.setOnClickListener {
                if (!item.optBoolean("e", true)) return@setOnClickListener
                if (item.optString("k") == "cascade") {
                    host.showMenu(tab, item.optJSONArray("m") ?: JSONArray(), listOf(i)) { path ->
                        if (path != null) host.emit(JSONObject().put("t", "menu").put("id", id).put("v", JSONArray(path)))
                    }
                } else {
                    host.emit(JSONObject().put("t", "menu").put("id", id).put("v", JSONArray(listOf(i))))
                }
            }
            menuBar.addView(tab)
        }
    }

    /** Locks the mouse to this window (Android's pointer capture, API 26+): moves come relative, the
     * pointer hidden, until [on] is false or the system takes the capture away (Esc, a switch of app). */
    fun capturePointer(on: Boolean) {
        if (android.os.Build.VERSION.SDK_INT < android.os.Build.VERSION_CODES.O) {
            host.pointerCaptureChanged(false)
            return
        }
        if (on) {
            root.isFocusable = true
            root.isFocusableInTouchMode = true
            root.requestFocus()
            root.requestPointerCapture()
        } else {
            root.releasePointerCapture()
        }
    }

    private inner class WindowView(context: Context) : LinearLayout(context) {
        override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
            if (reportTouches) host.reportTouch(this, ev)
            return super.dispatchTouchEvent(ev)
        }

        override fun dispatchGenericMotionEvent(ev: MotionEvent): Boolean {
            if (reportTouches && host.reportMouse(this, ev)) return true
            return super.dispatchGenericMotionEvent(ev)
        }

        override fun dispatchCapturedPointerEvent(ev: MotionEvent): Boolean {
            if (host.reportCaptured(this, ev)) return true
            return super.dispatchCapturedPointerEvent(ev)
        }

        override fun onPointerCaptureChange(hasCapture: Boolean) {
            super.onPointerCaptureChange(hasCapture)
            host.pointerCaptureChanged(hasCapture)
        }
    }
}
