package io.github.balrogbob.andopy.runner

import android.content.Intent
import android.content.pm.ActivityInfo
import android.graphics.Typeface
import android.os.Bundle
import android.os.Process
import android.text.Spannable
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.addCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import com.chaquo.python.Python
import io.github.balrogbob.andopy.ConsoleBridge
import io.github.balrogbob.andopy.gui.GuiBridge
import io.github.balrogbob.andopy.gui.GuiHost
import io.github.balrogbob.andopy.gui.Headset
import kotlin.concurrent.thread

/**
 * The only screen of an exported app. Runs the app's entry script like Andopy's console does: its
 * window (tkinter, OpenGL, Dear ImGui) fills the screen once it opens, and text output, input() and
 * tracebacks show in a plain console otherwise. Closing the screen ends the process, so the next
 * start gets a fresh interpreter.
 */
class RunnerActivity : AppCompatActivity() {
    private lateinit var files: AppFiles
    private lateinit var scroll: ScrollView
    private lateinit var output: TextView
    private lateinit var input: EditText
    private lateinit var inputRow: View
    private lateinit var consolePane: View
    private lateinit var guiPane: FrameLayout
    private lateinit var gui: GuiHost
    private lateinit var bridge: ConsoleBridge

    private var running = false
    private var guiShown = false
    private var hadWindow = false
    private var hadOutput = false
    /** Exported for a headset, and in one. */
    private var inHeadset = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        files = AppFiles(this)
        inHeadset = files.config.optBoolean("headset") && Headset.here(this) && Headset.show(this)
        applyConfig()
        setContentView(R.layout.activity_runner)
        if (files.config.optBoolean("fullscreen")) findViewById<View>(R.id.root).fitsSystemWindows = false

        scroll = findViewById(R.id.scroll)
        output = findViewById(R.id.output)
        input = findViewById(R.id.input)
        inputRow = findViewById(R.id.input_row)
        consolePane = findViewById(R.id.console_pane)
        guiPane = findViewById(R.id.gui_pane)
        output.setText("", TextView.BufferType.EDITABLE)

        gui = GuiHost(this, guiPane, object : GuiHost.Listener {
            override fun onWindowsChanged() = onGuiWindowsChanged()
            override fun onGuiError(message: String) = append(message, color(R.color.console_err))
        })
        GuiBridge.install(gui.bridge)

        bridge = ConsoleBridge { chunks ->
            for (chunk in chunks) {
                hadOutput = true
                append(chunk.text, if (chunk.isErr) color(R.color.console_err) else null)
            }
        }
        bridge.onInputStateChanged = { waiting ->
            inputRow.visibility = if (waiting && running) View.VISIBLE else View.GONE
            if (waiting && running) {
                input.requestFocus()
                getSystemService(InputMethodManager::class.java)?.showSoftInput(input, InputMethodManager.SHOW_IMPLICIT)
            }
        }
        input.setOnEditorActionListener { _, actionId, event ->
            val enter = event != null && event.keyCode == KeyEvent.KEYCODE_ENTER && event.action == KeyEvent.ACTION_DOWN
            if (actionId == EditorInfo.IME_ACTION_SEND || actionId == EditorInfo.IME_ACTION_DONE || enter) {
                sendInput()
                true
            } else {
                false
            }
        }
        findViewById<Button>(R.id.send).setOnClickListener { sendInput() }

        onBackPressedDispatcher.addCallback(this) {
            if (!(guiShown && running && gui.requestClose())) finish()
        }

        start()
    }

    private fun applyConfig() {
        val c = files.config
        requestedOrientation = when (if (inHeadset) "landscape" else c.optString("orientation")) {
            "portrait" -> ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT
            "landscape" -> ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
            else -> ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        }
        if (inHeadset || c.optBoolean("keep_screen_on")) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        if (c.optBoolean("fullscreen")) {
            WindowCompat.setDecorFitsSystemWindows(window, false)
            WindowInsetsControllerCompat(window, window.decorView).apply {
                hide(WindowInsetsCompat.Type.systemBars())
                systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        }
    }

    private fun start() {
        running = true
        thread(name = "python-main", isDaemon = true) {
            var code: Int
            try {
                files.extractIfNeeded()
                for (lib in listOf("andopy_audio", "andopy_gl", "andopy_imgui", "andopy_voxel", "andopy_xr")) {
                    try {
                        System.loadLibrary(lib)
                    } catch (e: UnsatisfiedLinkError) {
                        android.util.Log.w("AndopyApp", "$lib not loaded", e)
                    }
                }
                val py = Python.getInstance()
                py.getModule("os")["environ"]?.let { env ->
                    env.callAttr("__setitem__", "ANDOPY_NATIVE_LIB_DIR", applicationInfo.nativeLibraryDir)
                    env.callAttr("__setitem__", "ANDOPY_WORKSPACE", files.appDir.absolutePath)
                    env.callAttr("__setitem__", "ANDOPY_EXPORTED_APP", "1")
                    if (inHeadset) env.callAttr("__setitem__", "ANDOPY_VR", "1")
                }
                val result = py.getModule("andopy_runner").callAttr(
                    "run_script", files.entry.absolutePath, bridge, files.siteDir.absolutePath,
                    files.homeDir.absolutePath, arrayOf<String>(),
                )
                code = result?.toInt() ?: 0
            } catch (e: Throwable) {
                bridge.write("\n$e\n", true)
                code = -1
            }
            runOnUiThread { onFinished(code) }
        }
    }

    private fun onFinished(code: Int) {
        bridge.flush()
        gui.shutdown()
        running = false
        inputRow.visibility = View.GONE
        if (inHeadset) {
            // The console can't be seen there: what went wrong goes on a panel of its own.
            if (code != 0) {
                val said = output.text.toString().trimEnd() + "\n\n" + getString(R.string.crashed)
                startActivity(Intent(this, ReportActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    .putExtra(ReportActivity.EXTRA_TEXT, said.takeLast(ReportActivity.MAX_CHARS)))
            }
            finish()
            return
        }
        if (code == 0 && !hadOutput) {
            // A program that only showed a window (or nothing) closes with it.
            finish()
            return
        }
        showGui(false)
        val ed = output.editableText
        if (ed.isNotEmpty() && ed[ed.length - 1] != '\n') append("\n", null)
        val note = if (code == 0) getString(R.string.finished, code) else getString(R.string.crashed)
        append(note + "\n", color(R.color.console_info), bold = true)
    }

    private fun onGuiWindowsChanged() {
        val hasWindow = gui.visibleWindow != null
        if (hasWindow && !hadWindow) showGui(true)
        if (!hasWindow && guiShown) showGui(false)
        hadWindow = hasWindow
        gui.visibleWindow?.title?.takeIf { it.isNotEmpty() }?.let { title = it }
    }

    private fun showGui(show: Boolean) {
        guiShown = show && gui.visibleWindow != null
        guiPane.visibility = if (guiShown) View.VISIBLE else View.INVISIBLE
        consolePane.visibility = if (guiShown) View.GONE else View.VISIBLE
        if (!guiShown) {
            getSystemService(InputMethodManager::class.java)?.hideSoftInputFromWindow(guiPane.windowToken, 0)
        }
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (guiShown && running && gui.onKeyEvent(event)) return true
        return super.dispatchKeyEvent(event)
    }

    override fun dispatchGenericMotionEvent(event: MotionEvent): Boolean {
        if (guiShown && running && gui.onGamepadMotion(event)) return true
        return super.dispatchGenericMotionEvent(event)
    }

    private fun sendInput() {
        if (!running) return
        val line = input.text.toString()
        input.text.clear()
        append(line + "\n", color(R.color.console_input))
        bridge.submitLine(line)
    }

    private fun append(text: CharSequence, color: Int?, bold: Boolean = false) {
        val ed = output.editableText
        val start = ed.length
        ed.append(text)
        if (color != null) ed.setSpan(ForegroundColorSpan(color), start, ed.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
        if (bold) ed.setSpan(StyleSpan(Typeface.BOLD), start, ed.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
        if (ed.length > MAX_OUTPUT_CHARS) ed.delete(0, ed.length - TRIMMED_OUTPUT_CHARS)
        scroll.post { scroll.scrollTo(0, output.bottom) }
    }

    private fun color(res: Int) = ContextCompat.getColor(this, res)

    override fun onDestroy() {
        super.onDestroy()
        if (isFinishing) Process.killProcess(Process.myPid())
    }

    companion object {
        private const val MAX_OUTPUT_CHARS = 400_000
        private const val TRIMMED_OUTPUT_CHARS = 300_000
    }
}
