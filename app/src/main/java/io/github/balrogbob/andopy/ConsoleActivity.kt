package io.github.balrogbob.andopy

import android.content.ClipData
import android.content.ClipboardManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Bundle
import android.os.Process
import android.text.Spannable
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.graphics.Typeface
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.Menu
import android.view.MenuItem
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.addCallback
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.google.android.material.appbar.MaterialToolbar
import io.github.balrogbob.andopy.gui.GuiBridge
import io.github.balrogbob.andopy.gui.GuiHost
import kotlin.concurrent.thread

/**
 * Runs one Python program (a script, the interactive console or pip) and shows its output.
 *
 * This activity lives in the separate ":runner" process. When it closes, the process is
 * killed, so each run gets a fresh interpreter and runaway programs are always stopped.
 */
open class ConsoleActivity : AppCompatActivity() {

    /** Whether the program is shown in a headset (HeadsetActivity). */
    protected open val inHeadset get() = false

    /** The program has ended, with the end of its error output, and any packages it stopped for (names and spaces). */
    protected open fun onEnded(code: Int, errors: String, missing: String) {
        if (missing.isNotEmpty()) offerPackages(missing)
    }

    private lateinit var toolbar: MaterialToolbar
    private lateinit var scroll: ScrollView
    private lateinit var output: TextView
    private lateinit var input: EditText
    private lateinit var sendButton: ImageButton
    private lateinit var bridge: ConsoleBridge
    private lateinit var consolePane: View
    private lateinit var guiPane: FrameLayout
    private lateinit var gui: GuiHost

    /** Whether the GUI program's window is shown instead of the console. */
    private var guiShown = false
    private var hadWindow = false
    private var consoleTitle: CharSequence = ""

    private var runner: PyObject? = null
    private var running = false
    private var exitCode: Int? = null
    /** Shares the output with the assistant (see ConsoleLog). */
    private var log: ConsoleLog.Writer? = null

    /** Answers the assistant's screenshot requests while the console is visible. */
    private var screenshots: ConsoleScreenshot.Responder? = null
    private var visible = false

    /** Lets the assistant close the console (after a screenshot it asked to close after). */
    private val closeReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            stopByConsole(getString(R.string.console_closed_by_assistant))
        }
    }

    /** Stops the program when the time limit the assistant set (EXTRA_STOP_AFTER) is up. */
    private val stopTimer = Runnable {
        val seconds = intent.getIntExtra(EXTRA_STOP_AFTER, 0)
        stopByConsole(getString(R.string.console_time_limit, seconds))
    }

    /** The end of the program's error output, for "Ask the assistant to fix". */
    private val errorTail = StringBuilder()

    private var errColor = 0
    private var inputColor = 0
    private var infoColor = 0

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_console)

        toolbar = findViewById(R.id.toolbar)
        scroll = findViewById(R.id.scroll)
        output = findViewById(R.id.output)
        input = findViewById(R.id.input)
        sendButton = findViewById(R.id.send)

        setSupportActionBar(toolbar)
        supportActionBar?.setDisplayHomeAsUpEnabled(true)
        title = intent.getStringExtra(EXTRA_TITLE) ?: getString(R.string.console)
        consoleTitle = title

        consolePane = findViewById(R.id.console_pane)
        guiPane = findViewById(R.id.gui_pane)
        gui = GuiHost(this, guiPane, object : GuiHost.Listener {
            override fun onWindowsChanged() = onGuiWindowsChanged()
            override fun onGuiError(message: String) {
                appendOutput(message, errColor)
                errorTail.append(message)
            }
        })
        // Python programs in this process find the GUI through this (see andopy_gui/_core.py).
        GuiBridge.install(gui.bridge)

        errColor = ContextCompat.getColor(this, R.color.console_error)
        inputColor = ContextCompat.getColor(this, R.color.console_input)
        infoColor = ContextCompat.getColor(this, R.color.console_info)

        output.setText("", TextView.BufferType.EDITABLE)
        output.textSize = Prefs(this).fontSize

        bridge = ConsoleBridge { chunks ->
            for (chunk in chunks) {
                appendOutput(chunk.text, if (chunk.isErr) errColor else null)
                if (chunk.isErr) {
                    errorTail.append(chunk.text)
                    if (errorTail.length > MAX_ERROR_CHARS) errorTail.delete(0, errorTail.length - MAX_ERROR_CHARS)
                }
            }
        }
        bridge.onInputStateChanged = { waiting ->
            log?.waitingForInput(waiting && running)
            if (waiting && running) {
                toolbar.subtitle = getString(R.string.status_waiting_input)
                input.requestFocus()
                getSystemService(InputMethodManager::class.java)
                    ?.showSoftInput(input, InputMethodManager.SHOW_IMPLICIT)
            } else if (running) {
                toolbar.subtitle = getString(R.string.status_running)
            }
        }

        input.setOnEditorActionListener { _, actionId, event ->
            val isEnter = event != null && event.keyCode == KeyEvent.KEYCODE_ENTER &&
                event.action == KeyEvent.ACTION_DOWN
            if (actionId == EditorInfo.IME_ACTION_SEND || actionId == EditorInfo.IME_ACTION_DONE || isEnter) {
                sendInput()
                true
            } else {
                false
            }
        }
        sendButton.setOnClickListener { sendInput() }

        onBackPressedDispatcher.addCallback(this) {
            when {
                guiShown && running && gui.requestClose() -> {}
                guiShown -> showGui(false)
                else -> requestClose()
            }
        }

        screenshots = ConsoleScreenshot.Responder(this) { visible }.also { it.register() }
        ContextCompat.registerReceiver(this, closeReceiver, IntentFilter(ACTION_CLOSE), ContextCompat.RECEIVER_NOT_EXPORTED)

        startProgram()
    }

    override fun onStart() {
        super.onStart()
        visible = true
    }

    override fun onStop() {
        visible = false
        super.onStop()
    }

    private fun startProgram() {
        val mode = intent.getStringExtra(EXTRA_MODE) ?: MODE_SCRIPT
        val path = intent.getStringExtra(EXTRA_PATH)
        val args = intent.getStringArrayExtra(EXTRA_ARGS) ?: emptyArray()
        val workDir = intent.getStringExtra(EXTRA_WORK_DIR)
        log = ConsoleLog.Writer(this, intent.getStringExtra(EXTRA_TITLE) ?: "", path, mode)
        val site = Workspace.sitePackages(this).absolutePath
        val home = Workspace.home(this).absolutePath
        val cache = Workspace.pipCache(this).absolutePath

        running = true
        toolbar.subtitle = getString(R.string.status_running)
        invalidateOptionsMenu()
        val stopAfter = intent.getIntExtra(EXTRA_STOP_AFTER, 0)
        if (stopAfter > 0) output.postDelayed(stopTimer, stopAfter * 1000L)

        if (mode == MODE_PIP) {
            appendOutput("$ pip ${args.joinToString(" ")}\n", infoColor, bold = true)
        }

        thread(name = "python-main", isDaemon = true) {
            var code: Int
            try {
                val py = Python.getInstance()
                val module = py.getModule("andopy_runner")
                runner = module
                Workspace.exportToPython(this@ConsoleActivity, inHeadset)
                val result = when (mode) {
                    MODE_REPL -> module.callAttr("run_repl", bridge, site, home, workDir)
                    MODE_PIP -> module.callAttr("run_pip", args, bridge, site, home, cache)
                    else -> module.callAttr("run_script", path, bridge, site, home, args, workDir)
                }
                code = result?.toInt() ?: 0
            } catch (e: Throwable) {
                bridge.write("\n$e\n", true)
                code = -1
            }
            // What it lacked, if that's what stopped it (the assistant's runs close by themselves: it reads the error).
            val missing = if (mode == MODE_PIP || intent.getBooleanExtra(EXTRA_CLOSE_WHEN_DONE, false)) "" else
                runCatching { runner?.callAttr("missing_packages")?.toString() }.getOrNull().orEmpty()
            runOnUiThread { onProgramFinished(code, missing) }
        }
    }

    private fun onGuiWindowsChanged() {
        val hasWindow = gui.visibleWindow != null
        log?.windowOpen(hasWindow)
        // Show a program's window when it first appears, and the console when the last one closes.
        if (hasWindow && !hadWindow) showGui(true)
        if (!hasWindow && guiShown) showGui(false)
        hadWindow = hasWindow
        updateTitle()
        invalidateOptionsMenu()
    }

    private fun showGui(show: Boolean) {
        guiShown = show && gui.visibleWindow != null
        guiPane.visibility = if (guiShown) View.VISIBLE else View.INVISIBLE
        consolePane.visibility = if (guiShown) View.GONE else View.VISIBLE
        if (!guiShown) {
            gui.arrowPadVisible = false
            getSystemService(InputMethodManager::class.java)?.hideSoftInputFromWindow(guiPane.windowToken, 0)
        }
        updateTitle()
        invalidateOptionsMenu()
    }

    private fun updateTitle() {
        title = if (guiShown) gui.visibleWindow?.title ?: consoleTitle else consoleTitle
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (guiShown && running && gui.onKeyEvent(event)) return true
        return super.dispatchKeyEvent(event)
    }

    override fun dispatchGenericMotionEvent(event: MotionEvent): Boolean {
        if (guiShown && running && gui.onGamepadMotion(event)) return true
        return super.dispatchGenericMotionEvent(event)
    }

    private fun onProgramFinished(code: Int, missing: String) {
        bridge.flush()
        gui.shutdown()
        running = false
        exitCode = code
        val ed = output.editableText
        if (ed.isNotEmpty() && ed[ed.length - 1] != '\n') appendOutput("\n", null)
        appendOutput(getString(R.string.program_finished, code) + "\n", infoColor, bold = true)
        toolbar.subtitle = getString(R.string.status_finished, code)
        log?.finished(code)
        input.isEnabled = false
        sendButton.isEnabled = false
        invalidateOptionsMenu()
        output.removeCallbacks(stopTimer)
        // The assistant asked for the console to close by itself once the program ends.
        if (intent.getBooleanExtra(EXTRA_CLOSE_WHEN_DONE, false)) {
            output.postDelayed({ if (!isFinishing) finish() }, CLOSE_DELAY_MS)
        }
        onEnded(code, errorTail.toString().trim(), missing)
    }

    /** Asks whether to install the packages a program stopped for; the editor then shows its pip dialog with them. */
    private fun offerPackages(missing: String) {
        if (isFinishing || isDestroyed) return
        AlertDialog.Builder(this)
            .setTitle(R.string.missing_title)
            .setMessage(getString(R.string.missing_message, missing.replace(" ", "\n")))
            .setPositiveButton(R.string.missing_install) { _, _ ->
                setResult(RESULT_INSTALL, Intent().putExtra(EXTRA_PACKAGES, missing))
                finish()
            }
            .setNegativeButton(R.string.missing_later, null)
            .show()
    }

    /** Ends the program (if it still runs) and closes the console, noting [why] in the output and log. */
    private fun stopByConsole(why: String) {
        if (isFinishing) return
        output.removeCallbacks(stopTimer)
        if (running) {
            bridge.flush()
            val ed = output.editableText
            if (ed.isNotEmpty() && ed[ed.length - 1] != '\n') appendOutput("\n", null)
            appendOutput("[$why]\n", infoColor, bold = true)
            log?.stopped(why)
        }
        finish()
    }

    private fun sendInput() {
        if (!running) return
        val line = input.text.toString()
        input.text.clear()
        appendOutput(line + "\n", inputColor)
        bridge.submitLine(line)
    }

    private fun appendOutput(text: CharSequence, color: Int?, bold: Boolean = false) {
        val atBottom = isScrolledToBottom()
        val ed = output.editableText
        val start = ed.length
        ed.append(text)
        log?.append(text)
        if (color != null) {
            ed.setSpan(ForegroundColorSpan(color), start, ed.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        if (bold) {
            ed.setSpan(StyleSpan(Typeface.BOLD), start, ed.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        if (ed.length > MAX_OUTPUT_CHARS) {
            ed.delete(0, ed.length - TRIMMED_OUTPUT_CHARS)
        }
        if (atBottom) {
            scroll.post { scroll.scrollTo(0, output.bottom) }
        }
    }

    private fun isScrolledToBottom(): Boolean {
        val child = scroll.getChildAt(0) ?: return true
        return scroll.scrollY + scroll.height >= child.bottom - SCROLL_SLOP_PX
    }

    private fun interruptProgram() {
        val module = runner ?: return
        // Interrupting needs the GIL, which a busy program may hold for a moment: don't block the UI.
        thread(name = "python-interrupt", isDaemon = true) {
            try {
                module.callAttr("interrupt")
            } catch (e: Throwable) {
                // The program may have finished in the meantime.
            }
        }
    }

    private fun requestClose() {
        if (!running) {
            finish()
            return
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.stop_program_title)
            .setMessage(R.string.stop_program_message)
            .setPositiveButton(R.string.stop) { _, _ -> finish() }
            .setNegativeButton(R.string.keep_running, null)
            .show()
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menuInflater.inflate(R.menu.console, menu)
        return true
    }

    override fun onPrepareOptionsMenu(menu: Menu): Boolean {
        val mode = intent.getStringExtra(EXTRA_MODE) ?: MODE_SCRIPT
        menu.findItem(R.id.action_interrupt).isVisible = running
        menu.findItem(R.id.action_stop).isVisible = running
        menu.findItem(R.id.action_rerun).isVisible = !running && mode != MODE_PIP
        val hasWindow = gui.visibleWindow != null
        menu.findItem(R.id.action_show_app).isVisible = hasWindow && !guiShown
        menu.findItem(R.id.action_show_console).isVisible = guiShown
        menu.findItem(R.id.action_keyboard).isVisible = guiShown && running
        menu.findItem(R.id.action_arrow_keys).isVisible = guiShown && running
        menu.findItem(R.id.action_arrow_keys).isChecked = gui.arrowPadVisible
        menu.findItem(R.id.action_eof).isVisible = running && !guiShown
        menu.findItem(R.id.action_ask_ai).isVisible =
            !running && mode == MODE_SCRIPT && (exitCode ?: 0) != 0 && errorTail.isNotBlank()
        return super.onPrepareOptionsMenu(menu)
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            android.R.id.home -> requestClose()
            R.id.action_interrupt -> interruptProgram()
            R.id.action_show_app -> showGui(true)
            R.id.action_show_console -> showGui(false)
            R.id.action_keyboard -> gui.showKeyboard()
            R.id.action_arrow_keys -> {
                gui.arrowPadVisible = !gui.arrowPadVisible
                invalidateOptionsMenu()
            }
            R.id.action_stop -> finish()
            R.id.action_eof -> {
                appendOutput("^D\n", inputColor)
                bridge.submitEof()
            }
            R.id.action_rerun -> {
                // The editor relaunches us in a fresh process.
                setResult(RESULT_RERUN, Intent().putExtras(intent))
                finish()
            }
            R.id.action_ask_ai -> {
                setResult(RESULT_ASK_AI, Intent().putExtra(EXTRA_ERROR, errorTail.toString().trim()))
                finish()
            }
            R.id.action_copy -> {
                val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newPlainText("Andopy output", output.text.toString()))
                Toast.makeText(this, R.string.copied, Toast.LENGTH_SHORT).show()
            }
            R.id.action_clear -> output.editableText.clear()
            else -> return super.onOptionsItemSelected(item)
        }
        return true
    }

    override fun onDestroy() {
        screenshots?.unregister()
        runCatching { unregisterReceiver(closeReceiver) }
        output.removeCallbacks(stopTimer)
        super.onDestroy()
        if (isFinishing) {
            log?.stopped()
            // Ends the program (if still running) and gives the next run a clean interpreter.
            Process.killProcess(Process.myPid())
        }
    }

    companion object {
        const val EXTRA_MODE = "mode"
        const val EXTRA_PATH = "path"
        const val EXTRA_ARGS = "args"
        const val EXTRA_TITLE = "title"
        const val EXTRA_WORK_DIR = "work_dir"
        /** Close the console as soon as the program ends (set by the assistant). */
        const val EXTRA_CLOSE_WHEN_DONE = "close_when_done"
        /** Stop the program and close the console after this many seconds (set by the assistant). */
        const val EXTRA_STOP_AFTER = "stop_after"
        private const val CLOSE_DELAY_MS = 600L
        private const val ACTION_CLOSE = "io.github.balrogbob.andopy.CLOSE_CONSOLE"

        /** Asks an open console to stop its program and close. */
        fun requestClose(context: Context) {
            context.sendBroadcast(Intent(ACTION_CLOSE).setPackage(context.packageName))
        }

        const val MODE_SCRIPT = "script"
        const val MODE_REPL = "repl"
        const val MODE_PIP = "pip"

        const val RESULT_RERUN = android.app.Activity.RESULT_FIRST_USER + 1
        const val RESULT_ASK_AI = android.app.Activity.RESULT_FIRST_USER + 2
        const val EXTRA_ERROR = "error"
        /** The user would like these packages (their names, separated by spaces: EXTRA_PACKAGES). */
        const val RESULT_INSTALL = android.app.Activity.RESULT_FIRST_USER + 3
        const val EXTRA_PACKAGES = "packages"
        private const val MAX_ERROR_CHARS = 6000

        private const val MAX_OUTPUT_CHARS = 400_000
        private const val TRIMMED_OUTPUT_CHARS = 300_000
        private const val SCROLL_SLOP_PX = 48
    }
}
