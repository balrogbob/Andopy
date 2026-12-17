package io.github.balrogbob.andopy.ai

import android.content.Context
import android.os.Handler
import android.os.Looper
import io.github.balrogbob.andopy.ConsoleActivity
import io.github.balrogbob.andopy.ConsoleLog
import io.github.balrogbob.andopy.ConsoleScreenshot
import io.github.balrogbob.andopy.Workspace
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * The assistant's tools beyond the open file: run it in the console, read the console's output,
 * and create or read other files. Writing outside the open file's folder, replacing a file and
 * running code need the user's permission ([ask]). Call from a background thread.
 */
class ProjectTools(
    private val context: Context,
    /** The open file, if it's a file in storage (not one opened from another app). */
    private val currentFile: () -> File?,
    /** Starts a program in the console (on the main thread); returns why it couldn't, or null. */
    private val startProgram: (RunRequest) -> String?,
    /** Asks the user; [kind] is what "allow for this chat" remembers. */
    private val ask: (kind: String, title: String, message: String) -> Boolean,
    /** Like [ask], but asks even when the user allowed everything: for running arbitrary files. */
    private val askAlways: (kind: String, title: String, message: String) -> Boolean,
    /** Whether the user stopped the reply, so long waits can end early. */
    private val cancelled: () -> Boolean = { false },
) {
    private val main = Handler(Looper.getMainLooper())

    /** What to start in the console. */
    class RunRequest(
        /** The script to run; null for the file open in the editor. */
        val script: File? = null,
        /** Working folder (and first on sys.path); null for the script's own folder. */
        val workDir: File? = null,
        val title: String? = null,
        /** Close the console once the program ends. */
        val closeWhenDone: Boolean = false,
        /** Stop the program and close the console after this many seconds; 0 for no limit. */
        val stopAfterSeconds: Int = 0,
        /** The user was already asked about this run. */
        val asked: Boolean = false,
    )

    val tools: List<AiTool> = listOf(
        AiTool(
            RUN,
            "Run the file open in the editor in Andopy's console, like the Run button (it's saved first), or " +
                "with path another Python file, e.g. a test script you keep in the project and run again after " +
                "each change. The user is asked for permission each time unless they allowed it for this chat; " +
                "for another file they are always asked (they can allow that file for the chat). Waits until " +
                "the program ends, asks for input, opens a window, or timeout_seconds pass, then returns its " +
                "status and the end of its output. A program still running keeps running for the user; check " +
                "on it later with read_console.",
            schema(
                "path" to prop(
                    "string",
                    "Optional: another .py file to run, relative to the open file's folder (it runs in its own " +
                        "folder). Default: the open file.",
                ),
                "timeout_seconds" to prop("integer", "How long to wait, 1–120. Default 20."),
                CLOSE_PROP to prop("boolean", CLOSE_DOC + " Default false."),
                STOP_PROP to prop("integer", STOP_DOC),
            ),
        ),
        AiTool(
            SCRATCH,
            "Run a scratch script: Python code you write for a quick test, probe or experiment (try an API, " +
                "check a value, call a function from the project, test a fix) without touching the user's files " +
                "or the open file. Prefer this to rewriting the open file to test something. The code is saved to " +
                "a private scratch file (replaced each time) and run in the console with the open file's folder " +
                "as the working folder and first on sys.path, so the project's modules and assets load as usual " +
                "(a module's `if __name__ == \"__main__\"` block doesn't run on import). The user is asked like " +
                "run_file. Returns the status and output like run_file; the console closes by itself when the " +
                "script ends unless close_when_done is false.",
            schema(
                "code" to prop("string", "The complete Python script."),
                "timeout_seconds" to prop("integer", "How long to wait, 1–120. Default 20."),
                CLOSE_PROP to prop("boolean", CLOSE_DOC + " Default true here."),
                STOP_PROP to prop("integer", STOP_DOC),
                required = listOf("code"),
            ),
        ),
        AiTool(
            CONSOLE,
            "Read the console: the newest run's status (running, waiting for input, exit code) and the end " +
                "of its output, including tracebacks. Use it to diagnose errors after the user ran the program.",
            schema("max_chars" to prop("integer", "How much of the output's end to return. Default 8000, at most 50000.")),
        ),
        AiTool(
            SCREENSHOT,
            "See the program: take a screenshot of Andopy's console screen (the program's window, its GUI, " +
                "OpenGL or game view, or its text output) after delay_seconds, which you choose: long enough for " +
                "the program to reach the state you want to look at, e.g. 2–3 s for a window to open, more for an " +
                "animation, a game or a slow start (numpy imports take a few seconds). With run = true the open file " +
                "is started first, like run_file (the user is asked), and the delay counts from its start; " +
                "otherwise the program already in the console is captured. Returns the image with the console's " +
                "status and the end of its output. The program keeps running afterwards.",
            schema(
                "delay_seconds" to prop("number", "Seconds to wait before capturing, 0–120. Default 3."),
                "run" to prop("boolean", "Run the open file first. Default false."),
                "close_after" to prop(
                    "boolean",
                    "Stop the program and close the console once the screenshot is taken, so the user is back in " +
                        "the editor. Default false.",
                ),
            ),
        ),
        AiTool(
            CREATE,
            "Create a file (a module, data file, asset…). A relative path is relative to the open file's folder; " +
                "files there and in its subfolders are created freely. Anywhere else, or replacing an existing file " +
                "(overwrite = true), needs the user's permission. Not for the open file itself: use the edit tools.",
            schema(
                "path" to prop("string", "File path, e.g. \"helpers.py\" or \"assets/level1.txt\"."),
                "content" to prop("string", "The complete file content."),
                "overwrite" to prop("boolean", "Replace the file if it exists. Default false."),
                required = listOf("path", "content"),
            ),
        ),
    )

    /** Handles a read_file call that names another file; null when it's about the open file. */
    fun readOther(input: JSONObject): EditorTools.Result? {
        val path = input.optString("path").trim()
        if (path.isEmpty()) return null
        val target = resolve(path)
        if (target == currentFile()?.canonicalFile) return null
        if (!inBase(target) && !ask(
                "read-outside", "Let the assistant read a file?",
                "It wants to read ${target.path}, outside the open file's folder.",
            )
        ) {
            return denied(READ, "The user didn't allow reading ${target.path}.")
        }
        if (!target.isFile) return error(READ, "No file at ${target.path}.")
        if (target.length() > MAX_READ_BYTES) return error(READ, "${target.name} is too big to read (over 1 MB).")
        val lines = target.readText().split('\n')
        val total = lines.size
        val start = input.optInt("start_line", 1).coerceIn(1, total)
        val end = input.optInt("end_line", total).coerceIn(start, total)
        val body = lines.subList(start - 1, end).joinToString("\n")
        val header = if (start == 1 && end == total) "${target.path} ($total lines):" else "${target.path}, lines $start–$end of $total:"
        return EditorTools.Result(ToolOutcome("$header\n$body"), "Read ${target.name}", body)
    }

    fun call(name: String, input: JSONObject): EditorTools.Result = try {
        when (name) {
            RUN -> runFile(input)
            SCRATCH -> scratch(input.getString("code"), input.optBoolean(CLOSE_PROP, true), stopAfter(input), timeout(input))
            CONSOLE -> console(input.optInt("max_chars", 8000).coerceIn(200, 50_000))
            SCREENSHOT -> screenshot(
                input.optDouble("delay_seconds", 3.0).let { if (it.isNaN()) 3.0 else it }.coerceIn(0.0, 120.0),
                input.optBoolean("run", false),
                input.optBoolean("close_after", false),
            )
            CREATE -> create(input.getString("path"), input.getString("content"), input.optBoolean("overwrite", false))
            else -> error(name, "Unknown tool: $name")
        }
    } catch (e: Exception) {
        error(name, e.message ?: e.toString())
    }

    /** run_file: the open file, or the .py file at path (always asked about, even with everything allowed). */
    private fun runFile(input: JSONObject): EditorTools.Result {
        val close = input.optBoolean(CLOSE_PROP, false)
        val path = input.optString("path").trim()
        val target = if (path.isEmpty()) null else resolve(path)
        if (target == null || target == currentFile()?.canonicalFile) {
            return run(RUN, RunRequest(closeWhenDone = close, stopAfterSeconds = stopAfter(input)), timeout(input))
        }
        if (!target.isFile) return error(RUN, "No file at ${target.path}.")
        if (target.extension.lowercase() !in setOf("py", "pyw")) return error(RUN, "${target.name} isn't a Python file (.py).")
        if (!askAlways(
                "run:${target.path}", "Let the assistant run ${target.name}?",
                "It wants to run ${target.path}, which isn't the open file, in the console. " +
                    "Only allow files you know: they run with Andopy's access to your files.",
            )
        ) {
            return denied(RUN, "The user didn't allow running ${target.path}.")
        }
        val request = RunRequest(target, null, target.name, close, stopAfter(input), asked = true)
        return run(RUN, request, timeout(input))
    }

    /**
     * edit_file and insert_text on a file other than the open one, changed on disk; null when the call is
     * about the open file (no path, or its path), which the editor handles.
     */
    fun editOther(name: String, input: JSONObject): EditorTools.Result? {
        val path = input.optString("path").trim()
        if (path.isEmpty()) return null
        val target = resolve(path)
        if (target == currentFile()?.canonicalFile) return null
        return try {
            if (!target.isFile) return error(name, "No file at ${target.path}. Create it with create_file.")
            if (target.length() > MAX_READ_BYTES) return error(name, "${target.name} is too big to edit (over 1 MB).")
            if (!inBase(target) && !ask(
                    "write-outside", "Let the assistant change a file?",
                    "It wants to change ${target.path}, outside the open file's folder.",
                )
            ) {
                return denied(name, "The user didn't allow changing ${target.path}.")
            }
            val raw = target.readText()
            // Edits are written with \n; a file with Windows line ends keeps them.
            val crlf = raw.contains("\r\n")
            val text = if (crlf) raw.replace("\r\n", "\n") else raw
            val (changed, result) = if (name == "insert_text") insertInto(target, text, input) else editIn(target, text, input)
            if (changed != null) {
                target.writeText(if (crlf) changed.replace("\n", "\r\n") else changed)
                SkillsDialog.notifyChanged(context, target)
            }
            result
        } catch (e: Exception) {
            error(name, e.message ?: e.toString())
        }
    }

    private fun editIn(target: File, text: String, input: JSONObject): Pair<String?, EditorTools.Result> {
        val old = input.getString("old_text").replace("\r\n", "\n")
        val new = input.optString("new_text", "").replace("\r\n", "\n")
        val all = input.optBoolean("replace_all", false)
        val tool = "edit_file"
        if (old.isEmpty()) return null to error(tool, "old_text is empty. Use insert_text to add new lines.")
        val hits = EditorTools.occurrences(text, old)
        if (hits.isEmpty()) {
            return null to error(
                tool,
                "old_text was not found in ${target.name}. It must match exactly, including indentation and blank " +
                    "lines. Use read_file with this path to see the current text.",
            )
        }
        if (hits.size > 1 && !all) {
            return null to error(
                tool,
                "old_text occurs ${hits.size} times in ${target.name}. Include more surrounding lines to pick one, " +
                    "or set replace_all to true.",
            )
        }
        val firstLine = EditorTools.lineOf(text, hits.first())
        val sb = StringBuilder(text)
        for (at in hits.reversed()) sb.replace(at, at + old.length, new)
        val lines = new.count { it == '\n' } + 1
        val where = if (hits.size > 1) "${hits.size} places" else "line $firstLine"
        val summary = "Edited ${target.path} at $where." +
            if (hits.size == 1) " The new text spans lines $firstLine–${firstLine + lines - 1}." else ""
        return sb.toString() to EditorTools.Result(ToolOutcome(summary), "Edited ${target.name} ($where)", EditorTools.diff(old, new))
    }

    private fun insertInto(target: File, text: String, input: JSONObject): Pair<String?, EditorTools.Result> {
        var add = input.getString("text").replace("\r\n", "\n")
        if (!add.endsWith("\n")) add += "\n"
        val lines = text.split('\n')
        // A file ending in a newline has an empty last "line" after it; inserting there appends.
        val count = if (text.endsWith("\n")) lines.size - 1 else lines.size
        val line = input.getInt("line").coerceIn(1, count + 1)
        val changed = if (line <= count) {
            val at = lines.take(line - 1).sumOf { it.length + 1 }
            text.substring(0, at) + add + text.substring(at)
        } else {
            (if (text.isEmpty() || text.endsWith("\n")) text else text + "\n") + add
        }
        val n = add.count { it == '\n' }
        return changed to EditorTools.Result(
            ToolOutcome("Inserted $n line(s) into ${target.path} before line $line."),
            "Inserted $n line(s) into ${target.name} at line $line",
            add.trimEnd('\n').lines().joinToString("\n") { "+ $it" },
        )
    }

    private fun timeout(input: JSONObject) = input.optInt("timeout_seconds", 20).coerceIn(1, 120)

    private fun stopAfter(input: JSONObject) = input.optInt(STOP_PROP, 0).coerceIn(0, MAX_STOP_SECONDS)

    /** Asks, starts [request] and waits for the console to start it: the new run, or why not. */
    private fun startRun(tool: String, request: RunRequest = RunRequest()): Pair<ConsoleLog.Snapshot?, EditorTools.Result?> {
        val name = request.title ?: currentFile()?.name ?: "the open file"
        if (!request.asked && !ask(RUN, "Let the assistant run $name?", "It opens in the console. A program that's running now is stopped first.")) {
            return null to denied(tool, "The user didn't allow running $name.")
        }
        val before = ConsoleLog.read(context)?.runId
        val problem = onMain { startProgram(request) }
        if (problem != null) return null to error(tool, problem)
        val startBy = System.currentTimeMillis() + 15_000
        var snap = ConsoleLog.read(context)
        while ((snap == null || snap.runId == before) && System.currentTimeMillis() < startBy) {
            Thread.sleep(POLL_MS)
            snap = ConsoleLog.read(context)
        }
        if (snap == null || snap.runId == before) return null to error(tool, "The console didn't start.")
        return snap to null
    }

    private fun run(tool: String, request: RunRequest, timeout: Int, detail: String? = null): EditorTools.Result {
        val name = request.title ?: currentFile()?.name ?: "the open file"
        // Wait for the console to start this run, then for it to end or need the user. With a time limit
        // the console ends it, so wait for that (a window or an input prompt doesn't end the wait).
        val (started, failure) = startRun(tool, request)
        if (failure != null) return failure
        var snap = started
        val limited = request.stopAfterSeconds > 0
        val waitSeconds = if (limited) maxOf(timeout, request.stopAfterSeconds + 10) else timeout
        val endBy = System.currentTimeMillis() + waitSeconds * 1000L
        var windowSince = 0L
        while (snap!!.running && (limited || !snap.waitingForInput) && System.currentTimeMillis() < endBy) {
            if (cancelled()) break
            if (snap.windowOpen && !limited) {
                if (windowSince == 0L) windowSince = System.currentTimeMillis()
                if (System.currentTimeMillis() - windowSince > WINDOW_SETTLE_MS) break
            }
            Thread.sleep(POLL_MS)
            snap = ConsoleLog.read(context) ?: break
        }
        val last = snap!!
        val report = report(last, MAX_RUN_CHARS, waitSeconds)
        val shown = if (detail != null) "$detail\n\n── output ──\n$report" else report
        return EditorTools.Result(ToolOutcome(report), "Ran $name: ${state(last, waitSeconds)}", shown)
    }

    private fun scratch(code: String, closeWhenDone: Boolean, stopAfter: Int, timeout: Int): EditorTools.Result {
        if (code.isBlank()) return error(SCRATCH, "code is empty.")
        val file = scratchFile(context)
        file.parentFile?.mkdirs()
        file.writeText(code)
        val workDir = base() ?: Workspace.root(context)
        return run(
            SCRATCH,
            RunRequest(file, workDir, SCRATCH_TITLE, closeWhenDone, stopAfter),
            timeout,
            detail = code,
        )
    }

    private fun console(maxChars: Int): EditorTools.Result {
        val snap = ConsoleLog.read(context)
            ?: return EditorTools.Result(ToolOutcome("Nothing has run in the console yet."), "Read the console", "")
        val report = report(snap, maxChars, null)
        return EditorTools.Result(ToolOutcome(report), "Read the console (${state(snap, null)})", report)
    }

    private fun screenshot(delay: Double, runFirst: Boolean, closeAfter: Boolean): EditorTools.Result {
        val result = capture(delay, runFirst)
        if (closeAfter) ConsoleActivity.requestClose(context)
        return result
    }

    private fun capture(delay: Double, runFirst: Boolean): EditorTools.Result {
        val startedAt: Long
        if (runFirst) {
            val (_, failure) = startRun(SCREENSHOT)
            if (failure != null) return failure
            startedAt = System.currentTimeMillis()
        } else {
            // No question here: the console is usually on top of the editor then, so a dialog would go
            // unseen, and the capture only shows Andopy's own console, never other apps.
            startedAt = System.currentTimeMillis()
        }
        val captureAt = startedAt + (delay * 1000).toLong()
        while (System.currentTimeMillis() < captureAt) {
            if (cancelled()) return error(SCREENSHOT, "Stopped by the user.")
            Thread.sleep(minOf(POLL_MS, captureAt - System.currentTimeMillis()).coerceAtLeast(1))
        }
        val shot = ConsoleScreenshot.request(context)
            ?: return error(
                SCREENSHOT,
                "The console isn't on screen, so there was nothing to capture. " +
                    "Set run to true to start the open file, or ask the user to open the program.",
            )
        shot.error?.let { return error(SCREENSHOT, it) }
        val bitmap = android.graphics.BitmapFactory.decodeFile(shot.file!!.path)
        shot.file.delete()
        if (bitmap == null) return error(SCREENSHOT, "The screenshot couldn't be read.")
        val (w, h) = bitmap.width to bitmap.height
        val image = MediaStore.saveImage(context, bitmap, "screenshot.png")
        bitmap.recycle()
        val snap = ConsoleLog.read(context)
        val taken = "Screenshot of the console screen, ${formatSeconds((shot.time - startedAt) / 1000.0)} after " +
            (if (runFirst) "the program started" else "the request") + " ($w×$h pixels on the device)."
        val text = if (snap != null) taken + "\n\n" + report(snap, MAX_SHOT_CHARS, null) else taken
        return EditorTools.Result(
            ToolOutcome(text, media = listOf(image.toMedia())),
            "Screenshot after ${formatSeconds(delay)}",
            text,
        )
    }

    private fun formatSeconds(s: Double): String =
        if (s == Math.floor(s)) "${s.toLong()} s" else String.format(java.util.Locale.US, "%.1f s", s)

    private fun create(path: String, content: String, overwrite: Boolean): EditorTools.Result {
        if (path.isBlank()) return error(CREATE, "path is empty.")
        val target = resolve(path)
        val open = currentFile()?.canonicalFile
        if (target == open) return error(CREATE, "That's the open file: change it with edit_file or write_file.")
        if (target.isDirectory) return error(CREATE, "${target.path} is a folder.")
        val exists = target.exists()
        if (exists && !overwrite) {
            return error(CREATE, "${target.path} already exists. Set overwrite to true to replace it (the user is asked).")
        }
        if (exists && !ask(OVERWRITE, "Let the assistant replace a file?", "It wants to replace ${target.path}. The old content is lost.")) {
            return denied(CREATE, "The user didn't allow replacing ${target.path}.")
        }
        if (!exists && !inBase(target) && !ask(
                "write-outside", "Let the assistant create a file?",
                "It wants to create ${target.path}, outside the open file's folder.",
            )
        ) {
            return denied(CREATE, "The user didn't allow creating ${target.path}.")
        }
        target.parentFile?.mkdirs()
        target.writeText(content)
        SkillsDialog.notifyChanged(context, target)
        val lines = content.count { it == '\n' } + if (content.endsWith("\n") || content.isEmpty()) 0 else 1
        val verb = if (exists) "Replaced" else "Created"
        return EditorTools.Result(ToolOutcome("$verb ${target.path} ($lines lines)."), "$verb ${target.name}", content)
    }

    // ---- helpers ------------------------------------------------------------------------------

    /** The open file's folder, or the workspace when no local file is open (then nothing is "inside"). */
    private fun base(): File? = currentFile()?.canonicalFile?.parentFile

    private fun resolve(path: String): File {
        val f = File(path.trim())
        return (if (f.isAbsolute) f else File(base() ?: Workspace.root(context), path.trim())).canonicalFile
    }

    private fun inBase(target: File): Boolean {
        val b = base() ?: return false
        return target.path.startsWith(b.path + File.separator)
    }

    private fun state(s: ConsoleLog.Snapshot, timeout: Int?): String = when {
        s.waitingForInput -> "waiting for input"
        s.windowOpen -> "window open"
        s.running -> if (timeout != null) "still running after ${timeout}s" else "running"
        s.stopReason != null -> s.stopReason.replaceFirstChar { it.lowercase() }
        s.died != null -> "process ended unexpectedly"
        s.stoppedByUser -> "stopped by the user"
        else -> "exit code ${s.exitCode ?: 0}"
    }

    private fun report(s: ConsoleLog.Snapshot, maxChars: Int, timeout: Int?): String = buildString {
        append(s.title.ifEmpty { s.path ?: "Console" }).append(": ")
        append(
            when {
                s.waitingForInput -> "still running, waiting for the user to type input in the console."
                s.windowOpen -> "still running with its window open (a GUI program); the user is using it."
                s.running -> if (timeout != null) "still running after $timeout seconds." else "still running."
                s.stopReason != null -> s.stopReason.replaceFirstChar { it.lowercase() } + "."
                s.died != null -> s.died
                s.stoppedByUser -> "stopped by the user before it finished."
                else -> "finished with exit code ${s.exitCode ?: 0}."
            },
        )
        append('\n')
        val text = s.text
        if (text.isBlank()) {
            append("(no output)")
        } else {
            val cut = text.length > maxChars || s.trimmed
            append(if (cut) "Console output (the last ${minOf(maxChars, text.length)} characters):\n" else "Console output:\n")
            append(if (text.length > maxChars) text.substring(text.length - maxChars) else text)
        }
    }

    private fun <T> onMain(block: () -> T): T {
        var result: Result<T>? = null
        val done = CountDownLatch(1)
        main.post {
            result = runCatching(block)
            done.countDown()
        }
        if (!done.await(30, TimeUnit.SECONDS)) throw IllegalStateException("The app didn't respond.")
        return result!!.getOrThrow()
    }

    private fun error(name: String, message: String) =
        EditorTools.Result(ToolOutcome(message, isError = true), "$name failed", message)

    private fun denied(name: String, message: String) =
        EditorTools.Result(ToolOutcome(message, isError = true), "$name: not allowed", message)

    private fun prop(type: String, description: String) = JSONObject().put("type", type).put("description", description)

    private fun schema(vararg props: Pair<String, JSONObject>, required: List<String> = emptyList()) = JSONObject().apply {
        put("type", "object")
        put("properties", JSONObject().apply { props.forEach { (k, v) -> put(k, v) } })
        put("required", JSONArray(required))
    }

    companion object {
        const val RUN = "run_file"
        const val CONSOLE = "read_console"
        const val CREATE = "create_file"
        const val SCREENSHOT = "screenshot"
        const val SCRATCH = "run_scratch"
        private const val SCRATCH_TITLE = "Scratch script"
        private const val CLOSE_PROP = "close_when_done"
        private const val STOP_PROP = "stop_after_seconds"
        private const val MAX_STOP_SECONDS = 600
        private const val CLOSE_DOC =
            "Close the console by itself as soon as the program ends, so the user is back in the editor without " +
                "closing it; the output stays readable with read_console."
        private const val STOP_DOC =
            "Stop the program and close the console after this many seconds, 1–600: for games, windows and other " +
                "programs that don't end by themselves (e.g. run a game for 10 s and read its log). The tool then " +
                "waits for the whole run. Default: no limit."

        /** Where run_scratch keeps its script: private to the app, replaced on each run. */
        fun scratchFile(context: Context) = File(File(context.filesDir, "scratch"), "scratch.py")
        private const val READ = "read_file"
        private const val OVERWRITE = "overwrite"
        private const val POLL_MS = 200L
        private const val WINDOW_SETTLE_MS = 2000L
        private const val MAX_RUN_CHARS = 12_000
        private const val MAX_SHOT_CHARS = 3_000
        private const val MAX_READ_BYTES = 1_000_000L
        val NAMES = setOf(RUN, CONSOLE, CREATE, SCREENSHOT, SCRATCH)
    }
}
