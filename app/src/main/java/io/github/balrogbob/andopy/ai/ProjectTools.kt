package io.github.balrogbob.andopy.ai

import android.content.Context
import android.os.Handler
import android.os.Looper
import io.github.balrogbob.andopy.ConsoleLog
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
    /** Starts the open file in the console (on the main thread); returns why it couldn't, or null. */
    private val runOpenFile: () -> String?,
    /** Asks the user; [kind] is what "allow for this chat" remembers. */
    private val ask: (kind: String, title: String, message: String) -> Boolean,
) {
    private val main = Handler(Looper.getMainLooper())

    val tools: List<AiTool> = listOf(
        AiTool(
            RUN,
            "Run the file open in the editor in Andopy's console, like the Run button (it's saved first). " +
                "The user is asked for permission each time unless they allowed it for this chat. Waits until " +
                "the program ends, asks for input, opens a window, or timeout_seconds pass, then returns its " +
                "status and the end of its output. A program still running keeps running for the user; check " +
                "on it later with read_console.",
            schema("timeout_seconds" to prop("integer", "How long to wait, 1–120. Default 20.")),
        ),
        AiTool(
            CONSOLE,
            "Read the console: the newest run's status (running, waiting for input, exit code) and the end " +
                "of its output, including tracebacks. Use it to diagnose errors after the user ran the program.",
            schema("max_chars" to prop("integer", "How much of the output's end to return. Default 8000, at most 50000.")),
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
            RUN -> run(input.optInt("timeout_seconds", 20).coerceIn(1, 120))
            CONSOLE -> console(input.optInt("max_chars", 8000).coerceIn(200, 50_000))
            CREATE -> create(input.getString("path"), input.getString("content"), input.optBoolean("overwrite", false))
            else -> error(name, "Unknown tool: $name")
        }
    } catch (e: Exception) {
        error(name, e.message ?: e.toString())
    }

    private fun run(timeout: Int): EditorTools.Result {
        val file = currentFile()
        val name = file?.name ?: "the open file"
        if (!ask(RUN, "Let the assistant run $name?", "It opens in the console. A program that's running now is stopped first.")) {
            return denied(RUN, "The user didn't allow running $name.")
        }
        val before = ConsoleLog.read(context)?.runId
        val problem = onMain { runOpenFile() }
        if (problem != null) return error(RUN, problem)

        // Wait for the console to start this run, then for it to end or need the user.
        val startBy = System.currentTimeMillis() + 15_000
        var snap = ConsoleLog.read(context)
        while ((snap == null || snap.runId == before) && System.currentTimeMillis() < startBy) {
            Thread.sleep(POLL_MS)
            snap = ConsoleLog.read(context)
        }
        if (snap == null || snap.runId == before) return error(RUN, "The console didn't start.")
        val endBy = System.currentTimeMillis() + timeout * 1000L
        var windowSince = 0L
        while (snap!!.running && !snap.waitingForInput && System.currentTimeMillis() < endBy) {
            if (snap.windowOpen) {
                if (windowSince == 0L) windowSince = System.currentTimeMillis()
                if (System.currentTimeMillis() - windowSince > WINDOW_SETTLE_MS) break
            }
            Thread.sleep(POLL_MS)
            snap = ConsoleLog.read(context) ?: break
        }
        val last = snap!!
        val report = report(last, MAX_RUN_CHARS, timeout)
        return EditorTools.Result(ToolOutcome(report), "Ran $name: ${state(last, timeout)}", report)
    }

    private fun console(maxChars: Int): EditorTools.Result {
        val snap = ConsoleLog.read(context)
            ?: return EditorTools.Result(ToolOutcome("Nothing has run in the console yet."), "Read the console", "")
        val report = report(snap, maxChars, null)
        return EditorTools.Result(ToolOutcome(report), "Read the console (${state(snap, null)})", report)
    }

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
        private const val READ = "read_file"
        private const val OVERWRITE = "overwrite"
        private const val POLL_MS = 200L
        private const val WINDOW_SETTLE_MS = 2000L
        private const val MAX_RUN_CHARS = 12_000
        private const val MAX_READ_BYTES = 1_000_000L
        val NAMES = setOf(RUN, CONSOLE, CREATE)
    }
}
