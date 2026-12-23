package io.github.balrogbob.andopy.gui

import android.annotation.SuppressLint
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.util.Base64
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.InputDevice
import android.view.KeyEvent
import android.view.Menu
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.ViewTreeObserver
import android.view.inputmethod.BaseInputConnection
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputConnection
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.widget.PopupMenu
import androidx.core.view.MenuCompat
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt

class TkImage(var bitmap: Bitmap, val growable: Boolean) {
    /** Andopy's chroma key: pixels of this color (within [tolerance] per channel) become transparent. */
    var chroma: Int? = null
    var tolerance = 0

    fun applyChroma() {
        val key = chroma ?: return
        val w = bitmap.width
        val h = bitmap.height
        val px = IntArray(w * h)
        bitmap.getPixels(px, 0, w, 0, 0, w, h)
        val kr = (key shr 16) and 0xFF
        val kg = (key shr 8) and 0xFF
        val kb = key and 0xFF
        var changed = false
        for (i in px.indices) {
            val c = px[i]
            if (abs(((c shr 16) and 0xFF) - kr) <= tolerance && abs(((c shr 8) and 0xFF) - kg) <= tolerance &&
                abs((c and 0xFF) - kb) <= tolerance && (c ushr 24) != 0
            ) {
                px[i] = 0
                changed = true
            }
        }
        if (changed) bitmap.setPixels(px, 0, w, 0, 0, w, h)
    }
}

/**
 * Shows the windows of a Python GUI program (tkinter, for now) inside [pane] and runs the
 * commands Python sends through [bridge]. All methods run on the UI thread.
 */
class GuiHost(val context: Context, private val pane: FrameLayout, private val listener: Listener) {

    interface Listener {
        /** The visible window, its title or the set of windows changed. */
        fun onWindowsChanged()

        /** A command failed; [message] should be shown like a program error. */
        fun onGuiError(message: String)
    }

    val density = context.resources.displayMetrics.density
    val bridge = GuiBridge(this)
    val widgets = HashMap<Int, TkWidget>()
    val images = HashMap<Int, TkImage>()

    private val handler = Handler(Looper.getMainLooper())
    private val windowLayer = FrameLayout(context)
    private val windows = ArrayList<TkWindow>()
    private val trackers = HashMap<Int, Pair<View, View.OnLayoutChangeListener>>()
    private val keyCatcher = KeyCatcher(context)
    private val arrowPad: View
    private var reportTouches = false
    /** One finger on the screen: the widget it grabbed when it went down, and where it last was. */
    private class Finger(val target: View, var x: Float, var y: Float)

    /** Fingers down, by Android pointer id. Each one is reported to Python as its own "mouse". */
    private val fingers = HashMap<Int, Finger>()
    private var openDialog: AlertDialog? = null
    private var openPopup: PopupMenu? = null
    private var errors = 0
    private val gamepads = Gamepads(this)
    private val rumble by lazy { Rumble(context) }

    /** The window shown on top, if any isn't withdrawn. */
    val visibleWindow: TkWindow? get() = windows.lastOrNull { !it.withdrawn }

    var arrowPadVisible: Boolean
        get() = arrowPad.visibility == View.VISIBLE
        set(value) {
            arrowPad.visibility = if (value) View.VISIBLE else View.GONE
        }

    init {
        pane.addView(windowLayer, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        pane.addView(keyCatcher, FrameLayout.LayoutParams(1, 1))
        arrowPad = buildArrowPad()
        arrowPad.visibility = View.GONE
        pane.addView(
            arrowPad,
            FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM or Gravity.END),
        )
    }

    fun px(units: Double): Int = (units * density).roundToInt()
    private fun units(px: Int): Int = (px / density).roundToInt()
    private fun unitsF(px: Float): Double = (px / density).toDouble()

    fun emit(event: JSONObject) = bridge.emit(event.toString())

    fun emitKey(id: Int, action: String, sym: String?, ch: String?, state: Int = 0) {
        val e = JSONObject().put("t", "key").put("id", id).put("a", action).put("state", state)
        if (sym != null) e.put("sym", sym)
        if (ch != null) e.put("ch", ch)
        emit(e)
    }

    // ------------------------------------------------------------------ commands

    fun execute(json: String) {
        val commands = try {
            JSONArray(json)
        } catch (e: Exception) {
            report("bad command batch: $e")
            return
        }
        for (i in 0 until commands.length()) {
            val c = commands.optJSONObject(i) ?: continue
            try {
                run(c)
            } catch (e: Exception) {
                report("${c.optString("op")}: $e")
            }
        }
    }

    private fun report(message: String) {
        // Stop after a few, so a loop of failing calls can't flood the console.
        if (errors++ < 20) listener.onGuiError("[GUI] $message\n")
    }

    private fun run(c: JSONObject) {
        val id = c.optInt("id")
        when (c.optString("op")) {
            "new" -> create(id, c.optString("type"), c.optJSONObject("o"))
            "cfg" -> widgets[id]?.configure(c.optJSONObject("o") ?: JSONObject())
            "pack", "grid", "place" -> manage(id, c)
            "forget" -> forget(id)
            "porder" -> containerOf(id)?.let { box ->
                val order = c.optJSONArray("order") ?: JSONArray()
                box.setPackOrder((0 until order.length()).mapNotNull { widgets[order.optInt(it)]?.view })
            }
            "rowcfg", "colcfg" -> containerOf(id)?.let { box ->
                val tracks = if (c.optString("op") == "rowcfg") box.rows else box.cols
                val t = tracks.getOrPut(c.optInt("index")) { TkLayout.Track() }
                val o = c.optJSONObject("o") ?: JSONObject()
                if (o.has("weight")) t.weight = o.optInt("weight")
                if (o.has("minsize")) t.minSize = px(o.optDouble("minsize"))
                if (o.has("pad")) t.pad = px(o.optDouble("pad"))
                box.requestLayout()
            }
            "propagate" -> containerOf(id)?.let { it.propagate = c.optBoolean("on", true); it.requestLayout() }
            "del" -> destroy(id)
            "title" -> (widgets[id] as? TkWindow)?.let { it.title = c.optString("text"); listener.onWindowsChanged() }
            "show" -> (widgets[id] as? TkWindow)?.let {
                it.withdrawn = false
                windows.remove(it)
                windows.add(it)
                updateWindows()
            }
            "hide" -> (widgets[id] as? TkWindow)?.let { it.withdrawn = true; updateWindows() }
            "menubar" -> (widgets[id] as? TkWindow)?.setMenu(c.optJSONArray("items"))
            "focus" -> focus(id)
            "kbd" -> if (c.optBoolean("show")) showKeyboard() else hideKeyboard()
            "track" -> track(id, c.optBoolean("on", true))
            "pointer" -> visibleWindow?.capturePointer(c.optBoolean("on", true))
            "touch" -> {
                reportTouches = c.optBoolean("on", true)
                windows.forEach { it.reportTouches = reportTouches }
            }
            "raise" -> widgets[id]?.view?.bringToFront()
            "ci" -> canvas(id)?.create(c.optInt("k"), c.optString("t"), c.optJSONArray("c") ?: JSONArray(), c.optJSONObject("o"))
            "cc" -> canvas(id)?.setCoords(c.optInt("k"), c.optJSONArray("c") ?: JSONArray())
            "co" -> canvas(id)?.configureItem(c.optInt("k"), c.optJSONObject("o") ?: JSONObject())
            "cd" -> canvas(id)?.delete(c.optJSONArray("k"))
            "cr" -> canvas(id)?.restack(c.optInt("k"), c.optInt("after"))
            "cv" -> canvas(id)?.let {
                it.originX = c.optDouble("x").toFloat()
                it.originY = c.optDouble("y").toFloat()
                it.invalidate()
            }
            "imgdel" -> images.remove(id)
            "imgput" -> putPixels(id, c)
            "imgblank" -> images[id]?.let { it.bitmap.eraseColor(Color.TRANSPARENT); imageChanged(id) }
            "imgload" -> loadImage(id, c)
            "imgchroma" -> images[id]?.let { img ->
                img.chroma = if (c.isNull("c")) null else c.optLong("c").toInt()
                img.tolerance = c.optInt("tol", 0).coerceIn(0, 255)
                img.applyChroma()
                imageChanged(id)
            }
            "imgtrans" -> images[id]?.let { img ->
                val x = c.optInt("x")
                val y = c.optInt("y")
                if (x in 0 until img.bitmap.width && y in 0 until img.bitmap.height) {
                    val p = img.bitmap.getPixel(x, y)
                    img.bitmap.setPixel(x, y, if (c.optBoolean("on")) p and 0x00FFFFFF else p or (0xFF shl 24))
                    imageChanged(id)
                }
            }
            "tapp" -> (widgets[id] as? TkEntryWidget)?.append(c.optString("text"))
            "tsee" -> (widgets[id] as? TkEntryWidget)?.scrollToEnd()
            "clip" -> {
                val cm = context.getSystemService(ClipboardManager::class.java)
                cm?.setPrimaryClip(ClipData.newPlainText("tk", c.optString("text")))
            }
            "toast" -> Toast.makeText(context, c.optString("text"), Toast.LENGTH_SHORT).show()
            "bell" -> pane.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
            "rumble" -> rumble.play(c)
            else -> report("unknown command ${c.optString("op")}")
        }
    }

    private fun create(id: Int, type: String, o: JSONObject?) {
        val w: TkWidget = when (type) {
            "window" -> TkWindow(this, id)
            "frame" -> TkFrameWidget(this, id, labelled = false)
            "labelframe" -> TkFrameWidget(this, id, labelled = true)
            "label" -> TkLabelWidget(this, id, isButton = false)
            "button" -> TkLabelWidget(this, id, isButton = true)
            "checkbutton" -> TkCheckWidget(this, id, radio = false)
            "radiobutton" -> TkCheckWidget(this, id, radio = true)
            "entry" -> TkEntryWidget(this, id, multiline = false)
            "text" -> TkEntryWidget(this, id, multiline = true)
            "canvas" -> TkCanvasWidget(this, id)
            "glview" -> TkGlWidget(this, id)
            "scale" -> TkScaleWidget(this, id)
            "listbox" -> TkListboxWidget(this, id)
            "spinbox" -> TkSpinWidget(this, id, combo = false)
            "combobox" -> TkSpinWidget(this, id, combo = true)
            "progressbar" -> TkProgressWidget(this, id)
            "separator" -> TkPlainWidget(this, id, separator = true)
            "notebook" -> TkNotebookWidget(this, id)
            else -> TkPlainWidget(this, id, separator = false)
        }
        widgets[id] = w
        if (o != null) w.configure(o)
        if (w is TkWindow) {
            w.reportTouches = reportTouches
            windowLayer.addView(w.view, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
            windows.add(w)
            updateWindows()
        }
    }

    private fun containerOf(id: Int): TkContainer? = widgets[id]?.container

    private fun canvas(id: Int): TkCanvasView? = (widgets[id] as? TkCanvasWidget)?.canvas

    private fun manage(id: Int, c: JSONObject) {
        val w = widgets[id] ?: return
        val box = containerOf(c.optInt("in")) ?: return
        val o = c.optJSONObject("o") ?: JSONObject()
        fun pad(key: String, index: Int): Int {
            val a = o.optJSONArray(key) ?: return 0
            return px(a.optDouble(index, 0.0))
        }
        when (c.optString("op")) {
            "pack" -> {
                val fill = o.optString("fill", "none")
                w.lp.manager = Manager.PACK
                w.lp.pack = TkLayout.PackSpec(
                    side = when (o.optString("side", "top")) {
                        "bottom" -> TkLayout.Side.BOTTOM
                        "left" -> TkLayout.Side.LEFT
                        "right" -> TkLayout.Side.RIGHT
                        else -> TkLayout.Side.TOP
                    },
                    fillX = fill == "x" || fill == "both",
                    fillY = fill == "y" || fill == "both",
                    expand = o.optBoolean("expand"),
                    padLeft = pad("padx", 0), padRight = pad("padx", 1),
                    padTop = pad("pady", 0), padBottom = pad("pady", 1),
                    ipadX = px(o.optDouble("ipadx", 0.0)), ipadY = px(o.optDouble("ipady", 0.0)),
                    anchor = o.optString("anchor", "center"),
                )
            }
            "grid" -> {
                w.lp.manager = Manager.GRID
                w.lp.grid = TkLayout.GridSpec(
                    row = o.optInt("row"), column = o.optInt("column"),
                    rowSpan = max(1, o.optInt("rowspan", 1)), columnSpan = max(1, o.optInt("columnspan", 1)),
                    sticky = o.optString("sticky"),
                    padLeft = pad("padx", 0), padRight = pad("padx", 1),
                    padTop = pad("pady", 0), padBottom = pad("pady", 1),
                    ipadX = px(o.optDouble("ipadx", 0.0)), ipadY = px(o.optDouble("ipady", 0.0)),
                )
            }
            else -> {
                w.lp.manager = Manager.PLACE
                fun optPx(key: String): Int? = if (o.has(key) && !o.isNull(key)) px(o.optDouble(key)) else null
                fun optRel(key: String): Float? = if (o.has(key) && !o.isNull(key)) o.optDouble(key).toFloat() else null
                w.lp.place = TkLayout.PlaceSpec(
                    x = optPx("x") ?: 0, y = optPx("y") ?: 0,
                    relX = optRel("relx") ?: 0f, relY = optRel("rely") ?: 0f,
                    width = optPx("width"), height = optPx("height"),
                    relWidth = optRel("relwidth"), relHeight = optRel("relheight"),
                    anchor = o.optString("anchor", "nw"),
                )
            }
        }
        box.manage(w.view, w.lp)
        c.optJSONArray("order")?.let { order ->
            box.setPackOrder((0 until order.length()).mapNotNull { widgets[order.optInt(it)]?.view })
        }
    }

    private fun forget(id: Int) {
        val w = widgets[id] ?: return
        w.lp.manager = Manager.NONE
        when (val parent = w.view.parent) {
            is TkContainer -> parent.forget(w.view)
            is ViewGroup -> parent.removeView(w.view)
        }
    }

    private fun destroy(id: Int) {
        val w = widgets.remove(id) ?: return
        trackers.remove(id)?.let { (v, l) -> v.removeOnLayoutChangeListener(l) }
        w.onDestroy()
        (w.view.parent as? ViewGroup)?.removeView(w.view)
        if (w is TkWindow) {
            windows.remove(w)
            updateWindows()
        }
    }

    private fun updateWindows() {
        val top = visibleWindow
        for (w in windows) w.view.visibility = if (w === top) View.VISIBLE else View.INVISIBLE
        top?.view?.bringToFront()
        listener.onWindowsChanged()
    }

    private fun focus(id: Int) {
        val v = widgets[id]?.view ?: return
        val target = if (v is EditText) v else (v as? ViewGroup)?.let { findEdit(it) }
        if (target != null) target.requestFocus() else keyCatcher.requestFocus()
    }

    private fun findEdit(group: ViewGroup): EditText? {
        for (i in 0 until group.childCount) {
            val c = group.getChildAt(i)
            if (c is EditText) return c
        }
        return null
    }

    private fun track(id: Int, on: Boolean) {
        trackers.remove(id)?.let { (v, l) -> v.removeOnLayoutChangeListener(l) }
        if (!on) return
        val w = widgets[id] ?: return
        val v = (w as? TkWindow)?.scroll ?: w.view
        val l = View.OnLayoutChangeListener { _, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom ->
            if (right - left != oldRight - oldLeft || bottom - top != oldBottom - oldTop) {
                emit(JSONObject().put("t", "conf").put("id", id).put("w", units(right - left)).put("h", units(bottom - top)))
            }
        }
        v.addOnLayoutChangeListener(l)
        trackers[id] = v to l
        if (v.width > 0 && v.height > 0) {
            emit(JSONObject().put("t", "conf").put("id", id).put("w", units(v.width)).put("h", units(v.height)))
        }
    }

    // ------------------------------------------------------------------ requests

    fun request(json: String, reply: (String) -> Unit) {
        val q = try {
            JSONObject(json)
        } catch (e: Exception) {
            reply(JSONObject().put("error", "bad request").toString())
            return
        }
        fun answer(o: JSONObject) = reply(o.toString())
        try {
            when (q.optString("q")) {
                "sync" -> afterLayout { answer(JSONObject()) }
                "geom" -> afterLayout { answer(geometry(q.optInt("id"))) }
                "screen" -> afterLayout {
                    val w = if (pane.width > 0) pane.width else context.resources.displayMetrics.widthPixels
                    val h = if (pane.height > 0) pane.height else context.resources.displayMetrics.heightPixels
                    answer(JSONObject().put("w", units(w)).put("h", units(h)))
                }
                "textsize" -> answer(measureText(q))
                "imgnew" -> answer(newImage(q))
                "imgload" -> answer(loadImage(q.optInt("id"), q))
                "imgcopy" -> answer(copyImage(q))
                "imgget" -> {
                    val img = images[q.optInt("id")]
                    val x = q.optInt("x")
                    val y = q.optInt("y")
                    if (img == null || x !in 0 until img.bitmap.width || y !in 0 until img.bitmap.height) {
                        answer(JSONObject().put("error", "coordinates out of range"))
                    } else {
                        answer(JSONObject().put("c", img.bitmap.getPixel(x, y).toLong() and 0xFFFFFFFFL))
                    }
                }
                "imgwrite" -> answer(writeImage(q))
                "dialog" -> dialog(q) { answer(JSONObject().put("v", it ?: JSONObject.NULL)) }
                "popup" -> popupAt(q) { path -> answer(JSONObject().put("v", path?.let { JSONArray(it) } ?: JSONObject.NULL)) }
                "nearest" -> {
                    val lb = widgets[q.optInt("id")] as? TkListboxWidget
                    answer(JSONObject().put("v", lb?.nearest(px(q.optDouble("y"))) ?: -1))
                }
                "clipget" -> {
                    val cm = context.getSystemService(ClipboardManager::class.java)
                    val text = cm?.primaryClip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(context)?.toString()
                    answer(JSONObject().put("v", text ?: JSONObject.NULL))
                }
                else -> answer(JSONObject().put("error", "unknown request ${q.optString("q")}"))
            }
        } catch (e: Exception) {
            answer(JSONObject().put("error", e.toString()))
        }
    }

    /** Runs [block] once pending layout is done (or after half a second if the screen isn't updating). */
    private fun afterLayout(block: () -> Unit) {
        if (pane.isLaidOut && !pane.isLayoutRequested) {
            block()
            return
        }
        var done = false
        val observer = pane.viewTreeObserver
        lateinit var listener: ViewTreeObserver.OnGlobalLayoutListener
        val finish = {
            if (!done) {
                done = true
                if (observer.isAlive) observer.removeOnGlobalLayoutListener(listener)
                block()
            }
        }
        listener = ViewTreeObserver.OnGlobalLayoutListener { finish() }
        observer.addOnGlobalLayoutListener(listener)
        handler.postDelayed({ finish() }, 500)
    }

    private fun geometry(id: Int): JSONObject {
        val w = widgets[id]
        val v = (w as? TkWindow)?.scroll ?: w?.view
        val o = JSONObject()
        if (v == null || !v.isAttachedToWindow || v.width == 0 || v.height == 0) {
            o.put("w", 1).put("h", 1).put("x", 0).put("y", 0).put("rx", 0).put("ry", 0).put("mapped", false)
        } else {
            val a = IntArray(2)
            val b = IntArray(2)
            v.getLocationInWindow(a)
            pane.getLocationInWindow(b)
            o.put("w", units(v.width)).put("h", units(v.height))
                .put("x", units(v.left)).put("y", units(v.top))
                .put("rx", units(a[0] - b[0])).put("ry", units(a[1] - b[1]))
                .put("mapped", v.isShown)
        }
        if (v != null && w !is TkWindow) {
            val lp = w?.lp
            val ws = if (lp != null && lp.fixedW >= 0) View.MeasureSpec.makeMeasureSpec(lp.fixedW, View.MeasureSpec.EXACTLY) else UNSPECIFIED
            val hs = if (lp != null && lp.fixedH >= 0) View.MeasureSpec.makeMeasureSpec(lp.fixedH, View.MeasureSpec.EXACTLY) else UNSPECIFIED
            v.measure(ws, hs)
            o.put("reqw", units(v.measuredWidth)).put("reqh", units(v.measuredHeight))
        }
        return o
    }

    private fun measureText(q: JSONObject): JSONObject {
        val paint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG)
        TkFont.from(q.opt("font")).applyTo(paint, 1f)
        val block = TextBlock.measure(q.optString("text"), paint, q.optDouble("width", 0.0).toFloat())
        val fm = paint.fontMetrics
        return JSONObject()
            .put("w", block.width.toDouble())
            .put("h", block.height.toDouble())
            .put("ascent", (-fm.ascent).toDouble())
            .put("descent", fm.descent.toDouble())
            .put("linespace", block.lineHeight.toDouble())
    }

    // ------------------------------------------------------------------ images

    /** Decodes PNG, GIF, JPEG, WebP, BMP, and Netpbm (PPM, PGM, PAM) into a mutable bitmap. */
    private fun decodeImage(bytes: ByteArray): Bitmap? {
        Netpbm.decode(bytes)?.let { img ->
            val bmp = Bitmap.createBitmap(img.width, img.height, Bitmap.Config.ARGB_8888)
            bmp.setPixels(img.pixels, 0, img.width, 0, 0, img.width, img.height)
            return bmp
        }
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.copy(Bitmap.Config.ARGB_8888, true)
    }

    /** The bytes of an image from a "file" path or base64 "data", or an error message. */
    private fun imageBytes(q: JSONObject): Pair<ByteArray?, String?> = when {
        q.has("file") -> try {
            File(q.optString("file")).readBytes() to null
        } catch (e: Exception) {
            null to "couldn't open \"${q.optString("file")}\": ${e.message}"
        }
        q.has("data") -> try {
            Base64.decode(q.optString("data"), Base64.DEFAULT) to null
        } catch (e: IllegalArgumentException) {
            null to "invalid image data"
        }
        else -> null to null
    }

    private fun newImage(q: JSONObject): JSONObject {
        val id = q.optInt("id")
        val (bytes, error) = imageBytes(q)
        if (error != null) return JSONObject().put("error", error)
        val decoded: Bitmap? = if (bytes != null) {
            decodeImage(bytes) ?: return JSONObject().put("error", "couldn't recognize image data")
        } else {
            null
        }
        val growable = decoded == null && (q.optInt("w") <= 0 || q.optInt("h") <= 0)
        val bitmap = decoded
            ?: Bitmap.createBitmap(max(1, q.optInt("w")), max(1, q.optInt("h")), Bitmap.Config.ARGB_8888)
        images[id] = TkImage(bitmap, growable)
        val reportW = if (decoded == null) max(0, q.optInt("w")) else bitmap.width
        val reportH = if (decoded == null) max(0, q.optInt("h")) else bitmap.height
        return JSONObject().put("w", reportW).put("h", reportH)
    }

    /**
     * Replaces an image's picture with new file or data, keeping the image, so every widget and canvas
     * item showing it updates: PhotoImage.configure(data=...), the fast way to show animation frames.
     */
    private fun loadImage(id: Int, q: JSONObject): JSONObject {
        val img = images[id] ?: return JSONObject().put("error", "no such image")
        val (bytes, error) = imageBytes(q)
        if (error != null) return JSONObject().put("error", error)
        val decoded = bytes?.let { decodeImage(it) } ?: return JSONObject().put("error", "couldn't recognize image data")
        img.bitmap = decoded
        img.applyChroma()
        imageChanged(id)
        return JSONObject().put("w", img.bitmap.width).put("h", img.bitmap.height)
    }

    private fun copyImage(q: JSONObject): JSONObject {
        val src = images[q.optInt("src")] ?: return JSONObject().put("error", "no such image")
        val zx = max(1, q.optInt("zx", 1))
        val zy = max(1, q.optInt("zy", 1))
        val sx = max(1, q.optInt("sx", 1))
        val sy = max(1, q.optInt("sy", 1))
        val w = max(1, src.bitmap.width * zx / sx)
        val h = max(1, src.bitmap.height * zy / sy)
        val copy = Bitmap.createScaledBitmap(src.bitmap, w, h, false).copy(Bitmap.Config.ARGB_8888, true)
        images[q.optInt("id")] = TkImage(copy, false)
        return JSONObject().put("w", w).put("h", h)
    }

    private fun putPixels(id: Int, c: JSONObject) {
        val img = images[id] ?: return
        val rows = c.optJSONArray("rows") ?: return
        val x0 = c.optInt("x")
        val y0 = c.optInt("y")
        // A rectangle filled with one color is sent as a single pixel plus its size.
        val fillW = c.optInt("fw", 0)
        val fillH = c.optInt("fh", 0)
        val needW: Int
        val needH: Int
        if (fillW > 0 && fillH > 0) {
            needW = x0 + fillW
            needH = y0 + fillH
        } else {
            var widest = 0
            for (r in 0 until rows.length()) widest = max(widest, rows.optJSONArray(r)?.length() ?: 0)
            needW = x0 + widest
            needH = y0 + rows.length()
        }
        if (img.growable && (needW > img.bitmap.width || needH > img.bitmap.height)) {
            val bigger = Bitmap.createBitmap(max(needW, img.bitmap.width), max(needH, img.bitmap.height), Bitmap.Config.ARGB_8888)
            android.graphics.Canvas(bigger).drawBitmap(img.bitmap, 0f, 0f, null)
            img.bitmap = bigger
        }
        val bmp = img.bitmap
        if (fillW > 0 && fillH > 0) {
            val color = rows.optJSONArray(0)?.optLong(0)?.toInt() ?: return
            for (y in y0 until minOf(needH, bmp.height)) for (x in x0 until minOf(needW, bmp.width)) {
                if (x >= 0 && y >= 0) bmp.setPixel(x, y, color)
            }
        } else {
            for (r in 0 until rows.length()) {
                val row = rows.optJSONArray(r) ?: continue
                val y = y0 + r
                if (y !in 0 until bmp.height) continue
                for (k in 0 until row.length()) {
                    val x = x0 + k
                    if (x in 0 until bmp.width) bmp.setPixel(x, y, row.optLong(k).toInt())
                }
            }
        }
        imageChanged(id)
    }

    private fun writeImage(q: JSONObject): JSONObject {
        val img = images[q.optInt("id")] ?: return JSONObject().put("error", "no such image")
        val format = if (q.optString("format").lowercase().contains("jp")) Bitmap.CompressFormat.JPEG else Bitmap.CompressFormat.PNG
        FileOutputStream(File(q.optString("path"))).use { img.bitmap.compress(format, 95, it) }
        return JSONObject()
    }

    private fun imageChanged(id: Int) {
        for (w in widgets.values) w.imageChanged(id)
    }

    // ------------------------------------------------------------------ dialogs and menus

    private fun dialog(q: JSONObject, done: (Any?) -> Unit) {
        openDialog?.dismiss()
        var answered = false
        val finish = { v: Any? ->
            if (!answered) {
                answered = true
                openDialog = null
                done(v)
            }
        }
        val b = AlertDialog.Builder(context).setTitle(q.optString("title").ifEmpty { null })
        when (q.optString("kind")) {
            "input" -> {
                val edit = EditText(context)
                edit.setText(q.optString("initial"))
                edit.setSelectAllOnFocus(true)
                edit.inputType = when (q.optString("type")) {
                    "int" -> InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_SIGNED
                    "float" -> InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_SIGNED or InputType.TYPE_NUMBER_FLAG_DECIMAL
                    else -> InputType.TYPE_CLASS_TEXT
                }
                if (q.optBoolean("password")) edit.inputType = edit.inputType or InputType.TYPE_TEXT_VARIATION_PASSWORD
                val box = LinearLayout(context)
                box.orientation = LinearLayout.VERTICAL
                val pad = px(20.0)
                box.setPadding(pad, px(8.0), pad, 0)
                if (q.optString("prompt").isNotEmpty()) {
                    box.addView(TextView(context).apply { text = q.optString("prompt") })
                }
                box.addView(edit)
                b.setView(box)
                b.setPositiveButton(android.R.string.ok) { _, _ -> finish(edit.text.toString()) }
                b.setNegativeButton(android.R.string.cancel) { _, _ -> finish(null) }
                b.setOnCancelListener { finish(null) }
                val d = b.create()
                d.setOnShowListener { edit.requestFocus() }
                d.window?.setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE)
                openDialog = d
                d.show()
                return
            }
            "list" -> {
                val items = q.optJSONArray("items") ?: JSONArray()
                b.setItems(Array(items.length()) { items.optString(it) }) { _, which -> finish(which) }
                b.setNegativeButton(android.R.string.cancel) { _, _ -> finish(null) }
                b.setOnCancelListener { finish(null) }
            }
            else -> {
                val message = listOf(q.optString("message"), q.optString("detail")).filter { it.isNotEmpty() }.joinToString("\n\n")
                b.setMessage(message)
                val buttons = q.optJSONArray("buttons") ?: JSONArray().put("OK")
                if (buttons.length() > 0) b.setPositiveButton(buttons.optString(0)) { _, _ -> finish(0) }
                if (buttons.length() > 1) b.setNegativeButton(buttons.optString(1)) { _, _ -> finish(1) }
                if (buttons.length() > 2) b.setNeutralButton(buttons.optString(2)) { _, _ -> finish(2) }
                b.setOnCancelListener { finish(q.optInt("cancel", -1)) }
            }
        }
        val d = b.create()
        openDialog = d
        d.show()
    }

    private fun popupAt(q: JSONObject, done: (List<Int>?) -> Unit) {
        val anchor = View(context)
        val lp = FrameLayout.LayoutParams(1, 1)
        lp.leftMargin = px(q.optDouble("x"))
        lp.topMargin = px(q.optDouble("y"))
        pane.addView(anchor, lp)
        anchor.post {
            showMenu(anchor, q.optJSONArray("items") ?: JSONArray(), emptyList()) { path ->
                pane.removeView(anchor)
                done(path)
            }
        }
    }

    /**
     * Shows a Tk menu as a popup. Cascades open a second popup; [done] gets the index path
     * of the chosen entry, or null if the menu was dismissed.
     */
    fun showMenu(anchor: View, items: JSONArray, base: List<Int>, done: (List<Int>?) -> Unit) {
        openPopup?.dismiss()
        val popup = PopupMenu(context, anchor)
        val actions = HashMap<Int, Int>()
        var group = 0
        for (i in 0 until items.length()) {
            val it = items.optJSONObject(i) ?: continue
            val kind = it.optString("k")
            if (kind == "separator") {
                group++
                continue
            }
            if (kind == "tearoff") continue
            val label = it.optString("l") + if (kind == "cascade") "  ▸" else ""
            val mi = popup.menu.add(group, i + 1, Menu.NONE, label)
            mi.isEnabled = it.optBoolean("e", true)
            if (kind == "checkbutton" || kind == "radiobutton") {
                mi.isCheckable = true
                mi.isChecked = it.optBoolean("c")
            }
            actions[i + 1] = i
        }
        MenuCompat.setGroupDividerEnabled(popup.menu, true)
        var handled = false
        popup.setOnMenuItemClickListener { mi ->
            val index = actions[mi.itemId] ?: return@setOnMenuItemClickListener false
            handled = true
            val item = items.optJSONObject(index)
            if (item?.optString("k") == "cascade") {
                anchor.post { showMenu(anchor, item.optJSONArray("m") ?: JSONArray(), base + index, done) }
            } else {
                done(base + index)
            }
            true
        }
        popup.setOnDismissListener {
            if (openPopup === popup) openPopup = null
            if (!handled) {
                handled = true
                done(null)
            }
        }
        openPopup = popup
        popup.show()
    }

    // ------------------------------------------------------------------ input

    /**
     * Reports touches in a window to Python. Every finger is its own mouse button 1, on the widget it
     * first touched (an implicit grab, as with a mouse), told apart by its pointer number "p".
     */
    fun reportTouch(root: ViewGroup, ev: MotionEvent) {
        val rootLoc = IntArray(2)
        root.getLocationOnScreen(rootLoc)
        if (ev.isFromSource(InputDevice.SOURCE_MOUSE)) {
            mouseButtons(root, ev, primary = false)
            // the right or middle button alone is a button, not a finger: report where the mouse goes instead
            val primary = (ev.buttonState and MotionEvent.BUTTON_PRIMARY) != 0
            if (ev.actionMasked == MotionEvent.ACTION_DOWN && !primary) return
            if (ev.actionMasked == MotionEvent.ACTION_MOVE && fingers.isEmpty()) {
                sendMouse(root, ev.x, ev.y, "motion")
                return
            }
        }
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> {
                val i = ev.actionIndex
                val target = findTarget(root, ev.getX(i), ev.getY(i)) ?: return
                val finger = Finger(target, rootLoc[0] + ev.getX(i), rootLoc[1] + ev.getY(i))
                fingers[ev.getPointerId(i)] = finger
                sendTouch(ev.getPointerId(i), finger, "down", ev.eventTime)
            }
            MotionEvent.ACTION_MOVE -> {
                for (i in 0 until ev.pointerCount) {
                    val finger = fingers[ev.getPointerId(i)] ?: continue
                    val sx = rootLoc[0] + ev.getX(i)
                    val sy = rootLoc[1] + ev.getY(i)
                    if (abs(sx - finger.x) < density && abs(sy - finger.y) < density) continue
                    finger.x = sx
                    finger.y = sy
                    sendTouch(ev.getPointerId(i), finger, "move", ev.eventTime)
                }
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP -> {
                val i = ev.actionIndex
                val finger = fingers.remove(ev.getPointerId(i)) ?: return
                finger.x = rootLoc[0] + ev.getX(i)
                finger.y = rootLoc[1] + ev.getY(i)
                sendTouch(ev.getPointerId(i), finger, "up", ev.eventTime)
            }
            MotionEvent.ACTION_CANCEL -> {
                for ((pid, finger) in fingers) sendTouch(pid, finger, "cancel", ev.eventTime)
                fingers.clear()
            }
        }
    }

    /** Mouse buttons down (MotionEvent.BUTTON_* bits), to report presses and releases once each. */
    private var buttonsDown = 0
    /** Where a captured (locked) mouse has gone since capture, in units: Python gets it as motion. */
    private var lockedX = 0.0
    private var lockedY = 0.0

    /**
     * A mouse that hovers, scrolls or presses its other buttons (ChromeOS, a mouse on a tablet): reported
     * to Python as "mouse" events (motion, wheel, press and release of buttons 2 and 3). Returns true if
     * it was the mouse's.
     */
    fun reportMouse(root: ViewGroup, ev: MotionEvent): Boolean {
        if (!ev.isFromSource(InputDevice.SOURCE_CLASS_POINTER)) return false
        when (ev.actionMasked) {
            MotionEvent.ACTION_HOVER_MOVE, MotionEvent.ACTION_HOVER_ENTER -> sendMouse(root, ev.x, ev.y, "motion")
            MotionEvent.ACTION_SCROLL ->
                sendMouse(root, ev.x, ev.y, "wheel", d = ev.getAxisValue(MotionEvent.AXIS_VSCROLL).toDouble())
            MotionEvent.ACTION_BUTTON_PRESS, MotionEvent.ACTION_BUTTON_RELEASE ->
                mouseButtons(root, ev, primary = false)
            else -> return false
        }
        return true
    }

    /** A locked mouse's event: moves are relative; every button is reported (no fingers while locked). */
    fun reportCaptured(root: ViewGroup, ev: MotionEvent): Boolean {
        when (ev.actionMasked) {
            MotionEvent.ACTION_MOVE, MotionEvent.ACTION_HOVER_MOVE, MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP,
            MotionEvent.ACTION_BUTTON_PRESS, MotionEvent.ACTION_BUTTON_RELEASE -> {
                var dx = ev.x
                var dy = ev.y
                for (h in 0 until ev.historySize) {
                    dx += ev.getHistoricalX(h)
                    dy += ev.getHistoricalY(h)
                }
                mouseButtons(root, ev, primary = true)
                if (dx != 0f || dy != 0f) {
                    lockedX += unitsF(dx)
                    lockedY += unitsF(dy)
                    val id = visibleWindow?.let { lockedTarget(it) } ?: return true
                    emit(JSONObject().put("t", "mouse").put("id", id).put("a", "motion").put("x", lockedX)
                        .put("y", lockedY).put("dx", unitsF(dx)).put("dy", unitsF(dy)).put("locked", true))
                }
            }
            MotionEvent.ACTION_SCROLL -> {
                val id = visibleWindow?.let { lockedTarget(it) } ?: return true
                emit(JSONObject().put("t", "mouse").put("id", id).put("a", "wheel")
                    .put("d", ev.getAxisValue(MotionEvent.AXIS_VSCROLL).toDouble()).put("x", lockedX).put("y", lockedY))
            }
            else -> return false
        }
        return true
    }

    /** The view a locked mouse's events go to: the GL view (or other widget) last under the mouse. */
    private var lockTarget = 0

    private fun lockedTarget(w: TkWindow): Int = if (lockTarget != 0) lockTarget else w.id

    fun pointerCaptureChanged(captured: Boolean) {
        if (!captured) buttonsDown = 0
        emit(JSONObject().put("t", "mouse").put("id", lockTarget).put("a", "lock").put("v", captured))
    }

    /** Reports buttons that went down or up (2 middle, 3 right; 1 too when primary, i.e. while locked). */
    private fun mouseButtons(root: ViewGroup, ev: MotionEvent, primary: Boolean) {
        val now = ev.buttonState
        val changed = now xor buttonsDown
        buttonsDown = now
        for ((bit, num) in listOf(MotionEvent.BUTTON_PRIMARY to 1, MotionEvent.BUTTON_TERTIARY to 2,
                MotionEvent.BUTTON_SECONDARY to 3)) {
            if ((changed and bit) == 0 || (num == 1 && !primary)) continue
            val action = if ((now and bit) != 0) "press" else "release"
            if (primary) {
                val id = visibleWindow?.let { lockedTarget(it) } ?: continue
                emit(JSONObject().put("t", "mouse").put("id", id).put("a", action).put("b", num)
                    .put("x", lockedX).put("y", lockedY))
            } else {
                sendMouse(root, ev.x, ev.y, action, b = num)
            }
        }
    }

    /** A mouse event at (x, y) in root, for the widget under it. */
    private fun sendMouse(root: ViewGroup, x: Float, y: Float, action: String, b: Int = 0, d: Double = 0.0) {
        val target = findTarget(root, x, y) ?: return
        val id = target.getTag(TAG_ID) as? Int ?: return
        val rootLoc = IntArray(2)
        val loc = IntArray(2)
        val origin = IntArray(2)
        root.getLocationOnScreen(rootLoc)
        target.getLocationOnScreen(loc)
        pane.getLocationOnScreen(origin)
        val sx = rootLoc[0] + x
        val sy = rootLoc[1] + y
        lockTarget = id
        val e = JSONObject().put("t", "mouse").put("id", id).put("a", action)
            .put("x", unitsF(sx - loc[0])).put("y", unitsF(sy - loc[1]))
            .put("rx", unitsF(sx - origin[0])).put("ry", unitsF(sy - origin[1]))
        if (b != 0) e.put("b", b)
        if (d != 0.0) e.put("d", d)
        emit(e)
    }

    /** A finger's event for Python: pointer is Android's pointer id, ms the event's uptime clock. */
    private fun sendTouch(pointer: Int, finger: Finger, action: String, ms: Long) {
        val id = finger.target.getTag(TAG_ID) as? Int ?: return
        val loc = IntArray(2)
        val origin = IntArray(2)
        finger.target.getLocationOnScreen(loc)
        pane.getLocationOnScreen(origin)
        emit(
            JSONObject().put("t", "touch").put("id", id).put("a", action).put("p", pointer).put("ms", ms)
                .put("x", unitsF(finger.x - loc[0])).put("y", unitsF(finger.y - loc[1]))
                .put("rx", unitsF(finger.x - origin[0])).put("ry", unitsF(finger.y - origin[1])),
        )
    }

    private fun findTarget(v: View, x: Float, y: Float): View? {
        if (v is ViewGroup) {
            for (i in v.childCount - 1 downTo 0) {
                val c = v.getChildAt(i)
                if (c.visibility != View.VISIBLE) continue
                val cx = x + v.scrollX - c.left
                val cy = y + v.scrollY - c.top
                if (cx >= 0 && cy >= 0 && cx < c.width && cy < c.height) {
                    findTarget(c, cx, cy)?.let { return it }
                }
            }
        }
        return if (v.getTag(TAG_ID) is Int) v else null
    }

    /** A key from a hardware or soft keyboard. Returns true if it was sent to Python. */
    fun onKeyEvent(event: KeyEvent): Boolean {
        val focused = (context as? android.app.Activity)?.currentFocus
        if (focused is EditText && focused.isAttachedToWindow) return false
        if (gamepads.onKey(event)) return true
        when (event.keyCode) {
            KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_VOLUME_UP, KeyEvent.KEYCODE_VOLUME_DOWN,
            KeyEvent.KEYCODE_VOLUME_MUTE, KeyEvent.KEYCODE_MENU, KeyEvent.KEYCODE_HOME,
            KeyEvent.KEYCODE_POWER, KeyEvent.KEYCODE_APP_SWITCH,
            -> return false
        }
        val action = when (event.action) {
            KeyEvent.ACTION_DOWN -> "down"
            KeyEvent.ACTION_UP -> "up"
            else -> return true
        }
        val unicode = event.unicodeChar
        val ch = if (unicode != 0 && unicode and KeyCharacterMapCombining == 0) String(Character.toChars(unicode)) else null
        var state = 0
        if (event.isShiftPressed) state = state or 1
        if (event.isCapsLockOn) state = state or 2
        if (event.isCtrlPressed) state = state or 4
        if (event.isAltPressed) state = state or 8
        emitKey(focusedId(), action, keySym(event.keyCode), ch, state)
        return true
    }

    /** A gamepad's sticks and triggers. Returns true if it was sent to Python. */
    fun onGamepadMotion(event: MotionEvent): Boolean = gamepads.onMotion(event)

    private fun focusedId(): Int = visibleWindow?.id ?: 0

    fun showKeyboard() {
        keyCatcher.requestFocus()
        context.getSystemService(InputMethodManager::class.java)?.showSoftInput(keyCatcher, 0)
    }

    fun hideKeyboard() {
        context.getSystemService(InputMethodManager::class.java)?.hideSoftInputFromWindow(keyCatcher.windowToken, 0)
    }

    /** Sends WM_DELETE_WINDOW for the visible window, as the window manager's close button would. */
    fun requestClose(): Boolean {
        val w = visibleWindow ?: return false
        emit(JSONObject().put("t", "close").put("id", w.id))
        return true
    }

    /** The program ended: stop reporting events and close menus and dialogs. */
    fun shutdown() {
        bridge.active = false
        gamepads.close()
        openDialog?.dismiss()
        openPopup?.dismiss()
        arrowPadVisible = false
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun buildArrowPad(): View {
        val grid = LinearLayout(context)
        grid.orientation = LinearLayout.VERTICAL
        grid.setPadding(px(8.0), px(8.0), px(8.0), px(8.0))
        fun key(label: String, sym: String, ch: String? = null): TextView {
            val b = TextView(context)
            b.text = label
            b.gravity = Gravity.CENTER
            b.setTextColor(Color.WHITE)
            b.textSize = 20f
            b.background = android.graphics.drawable.GradientDrawable().apply {
                setColor(0x99000000.toInt())
                cornerRadius = px(8.0).toFloat()
            }
            val repeat = object : Runnable {
                override fun run() {
                    emitKey(focusedId(), "down", sym, ch)
                    handler.postDelayed(this, 60)
                }
            }
            b.setOnTouchListener { v, e ->
                when (e.actionMasked) {
                    MotionEvent.ACTION_DOWN -> {
                        v.isPressed = true
                        emitKey(focusedId(), "down", sym, ch)
                        handler.postDelayed(repeat, 400)
                    }
                    MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                        v.isPressed = false
                        handler.removeCallbacks(repeat)
                        emitKey(focusedId(), "up", sym, ch)
                    }
                }
                true
            }
            val size = px(52.0)
            b.layoutParams = LinearLayout.LayoutParams(size, size).apply { setMargins(px(3.0), px(3.0), px(3.0), px(3.0)) }
            return b
        }
        fun spacer(): View = View(context).apply { layoutParams = LinearLayout.LayoutParams(px(58.0), px(58.0)) }
        fun row(vararg views: View) = LinearLayout(context).apply { views.forEach { addView(it) } }
        grid.addView(row(key("␣", "space", " "), key("▲", "Up"), key("⏎", "Return", "\r")))
        grid.addView(row(key("◀", "Left"), key("▼", "Down"), key("▶", "Right")))
        return grid
    }

    private inner class KeyCatcher(context: Context) : View(context) {
        init {
            isFocusable = true
            isFocusableInTouchMode = true
        }

        override fun onCheckIsTextEditor() = true

        override fun onCreateInputConnection(outAttrs: EditorInfo): InputConnection {
            outAttrs.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
            outAttrs.imeOptions = EditorInfo.IME_FLAG_NO_EXTRACT_UI or EditorInfo.IME_ACTION_NONE
            return object : BaseInputConnection(this, false) {
                override fun commitText(text: CharSequence?, newCursorPosition: Int): Boolean {
                    text?.forEach { c ->
                        val sym = if (c == '\n') "Return" else null
                        emitKey(focusedId(), "down", sym, c.toString())
                        emitKey(focusedId(), "up", sym, c.toString())
                    }
                    return true
                }

                override fun deleteSurroundingText(beforeLength: Int, afterLength: Int): Boolean {
                    repeat(max(1, beforeLength)) {
                        emitKey(focusedId(), "down", "BackSpace", "\b")
                        emitKey(focusedId(), "up", "BackSpace", "\b")
                    }
                    return true
                }
            }
        }
    }

    companion object {
        val TAG_ID = io.github.balrogbob.andopy.core.R.id.tk_widget_id
        private val UNSPECIFIED = View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED)
        private const val KeyCharacterMapCombining = android.view.KeyCharacterMap.COMBINING_ACCENT

        /** Tk's keysym for keys that aren't plain characters (Python names those from the character). */
        fun keySym(code: Int): String? = when (code) {
            KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER -> "Return"
            KeyEvent.KEYCODE_DEL -> "BackSpace"
            KeyEvent.KEYCODE_FORWARD_DEL -> "Delete"
            KeyEvent.KEYCODE_TAB -> "Tab"
            KeyEvent.KEYCODE_ESCAPE -> "Escape"
            KeyEvent.KEYCODE_SPACE -> "space"
            KeyEvent.KEYCODE_DPAD_UP -> "Up"
            KeyEvent.KEYCODE_DPAD_DOWN -> "Down"
            KeyEvent.KEYCODE_DPAD_LEFT -> "Left"
            KeyEvent.KEYCODE_DPAD_RIGHT -> "Right"
            KeyEvent.KEYCODE_PAGE_UP -> "Prior"
            KeyEvent.KEYCODE_PAGE_DOWN -> "Next"
            KeyEvent.KEYCODE_MOVE_HOME -> "Home"
            KeyEvent.KEYCODE_MOVE_END -> "End"
            KeyEvent.KEYCODE_INSERT -> "Insert"
            KeyEvent.KEYCODE_SHIFT_LEFT -> "Shift_L"
            KeyEvent.KEYCODE_SHIFT_RIGHT -> "Shift_R"
            KeyEvent.KEYCODE_CTRL_LEFT -> "Control_L"
            KeyEvent.KEYCODE_CTRL_RIGHT -> "Control_R"
            KeyEvent.KEYCODE_ALT_LEFT -> "Alt_L"
            KeyEvent.KEYCODE_ALT_RIGHT -> "Alt_R"
            KeyEvent.KEYCODE_CAPS_LOCK -> "Caps_Lock"
            in KeyEvent.KEYCODE_F1..KeyEvent.KEYCODE_F12 -> "F${code - KeyEvent.KEYCODE_F1 + 1}"
            else -> null
        }
    }
}
