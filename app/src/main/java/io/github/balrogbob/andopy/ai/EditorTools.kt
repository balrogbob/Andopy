package io.github.balrogbob.andopy.ai

import android.os.Handler
import android.os.Looper
import io.github.rosemoe.sora.widget.CodeEditor
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Tools that let the assistant read and change the file open in the editor. Changes go through the
 * editor, so they show up at once and the user can undo them.
 */
class EditorTools(private val editor: CodeEditor, private val fileName: () -> String?) {

    /** What a call did, for the chat's collapsible tool view. */
    class Result(val outcome: ToolOutcome, val title: String, val detail: String)

    private val main = Handler(Looper.getMainLooper())

    val tools: List<AiTool> = listOf(
        AiTool(
            "read_file",
            "Read the file open in the editor, or some of its lines. Lines are numbered from 1. " +
                "Use it to see the current text before editing, especially after earlier edits. " +
                "With path, read another file instead (relative to the open file's folder; files elsewhere " +
                "need the user's permission).",
            schema(
                "path" to prop("string", "Optional: another file to read, e.g. \"helpers.py\". Default: the open file."),
                "start_line" to prop("integer", "First line to read. Default 1."),
                "end_line" to prop("integer", "Last line to read. Default: the end of the file."),
            ),
        ),
        AiTool(
            "edit_file",
            "Replace text in the open file, or with path in another file of the project. old_text must match " +
                "the file exactly, including indentation, and must occur once unless replace_all is true; include " +
                "a few surrounding lines to make it unique. Prefer this to rewriting a whole file (write_file, " +
                "create_file with overwrite) for changes.",
            schema(
                "path" to prop("string", PATH_DOC),
                "old_text" to prop("string", "The exact text to replace."),
                "new_text" to prop("string", "The text to put in its place (empty to delete)."),
                "replace_all" to prop("boolean", "Replace every occurrence. Default false."),
                required = listOf("old_text", "new_text"),
            ),
        ),
        AiTool(
            "insert_text",
            "Insert lines into the open file, or with path into another file, before the given line. Use " +
                "line = (number of lines + 1) to append at the end, or 1 to insert at the top.",
            schema(
                "path" to prop("string", PATH_DOC),
                "line" to prop("integer", "The line to insert before, from 1."),
                "text" to prop("string", "The text to insert. A final newline is added if missing."),
                required = listOf("line", "text"),
            ),
        ),
        AiTool(
            "write_file",
            "Replace the whole open file. Only for new files or complete rewrites; use edit_file for changes.",
            schema(
                "content" to prop("string", "The complete new contents of the file."),
                required = listOf("content"),
            ),
        ),
    )

    /** Runs a tool call. Safe to call from a background thread: the work happens on the main thread. */
    fun call(name: String, input: JSONObject): Result {
        var result: Result? = null
        val done = CountDownLatch(1)
        main.post {
            result = try {
                when (name) {
                    "read_file" -> read(input)
                    "edit_file" -> edit(input)
                    "insert_text" -> insert(input)
                    "write_file" -> write(input)
                    else -> error(name, "Unknown tool: $name")
                }
            } catch (e: Exception) {
                error(name, e.message ?: e.toString())
            }
            done.countDown()
        }
        if (!done.await(30, TimeUnit.SECONDS)) return error(name, "The editor did not respond.")
        return result!!
    }

    private val file get() = fileName() ?: "untitled.py"

    private fun read(input: JSONObject): Result {
        val lines = editor.text.toString().split('\n')
        val total = lines.size
        val start = input.optInt("start_line", 1).coerceIn(1, total)
        val end = input.optInt("end_line", total).coerceIn(start, total)
        val body = lines.subList(start - 1, end).joinToString("\n")
        val header = if (start == 1 && end == total) "$file ($total lines):" else "$file, lines $start–$end of $total:"
        val title = if (start == 1 && end == total) "Read $file" else "Read $file, lines $start–$end"
        return Result(ToolOutcome("$header\n$body"), title, body)
    }

    private fun edit(input: JSONObject): Result {
        val old = input.getString("old_text")
        val new = input.optString("new_text", "")
        val all = input.optBoolean("replace_all", false)
        if (old.isEmpty()) return error("edit_file", "old_text is empty. Use insert_text to add new lines.")
        val text = editor.text.toString()
        val hits = occurrences(text, old)
        if (hits.isEmpty()) {
            return error(
                "edit_file",
                "old_text was not found in $file. It must match exactly, including indentation and blank lines. " +
                    "Use read_file to see the current text.",
            )
        }
        if (hits.size > 1 && !all) {
            return error(
                "edit_file",
                "old_text occurs ${hits.size} times in $file. Include more surrounding lines to pick one, " +
                    "or set replace_all to true.",
            )
        }
        val firstLine = lineOf(text, hits.first())
        val content = editor.text
        content.beginBatchEdit()
        try {
            // From the end, so earlier offsets stay valid.
            for (at in hits.reversed()) content.replace(at, at + old.length, new)
        } finally {
            content.endBatchEdit()
        }
        reveal(firstLine)
        val lines = new.count { it == '\n' } + 1
        val where = if (hits.size > 1) "${hits.size} places" else "line $firstLine"
        val summary = "Edited $file at $where." + if (hits.size == 1) " The new text spans lines $firstLine–${firstLine + lines - 1}." else ""
        return Result(ToolOutcome(summary), "Edited $file ($where)", diff(old, new))
    }

    private fun insert(input: JSONObject): Result {
        var add = input.getString("text")
        if (!add.endsWith("\n")) add += "\n"
        val text = editor.text.toString()
        val lines = text.split('\n')
        val line = input.getInt("line").coerceIn(1, lines.size + 1)
        val content = editor.text
        if (line <= lines.size) {
            content.insert(line - 1, 0, add)
        } else {
            // After the last line: terminate it first if needed.
            val last = content.lineCount - 1
            content.insert(last, content.getColumnCount(last), if (text.isEmpty() || text.endsWith("\n")) add else "\n$add")
        }
        reveal(line)
        val count = add.count { it == '\n' }
        return Result(
            ToolOutcome("Inserted $count line(s) into $file before line $line."),
            "Inserted $count line(s) into $file at line $line",
            add.trimEnd('\n').lines().joinToString("\n") { "+ $it" },
        )
    }

    private fun write(input: JSONObject): Result {
        var new = input.getString("content")
        if (new.isNotEmpty() && !new.endsWith("\n")) new += "\n"
        val content = editor.text
        content.replace(0, content.length, new)
        reveal(1)
        val count = new.count { it == '\n' }
        return Result(ToolOutcome("Replaced $file ($count lines)."), "Rewrote $file ($count lines)", new.trimEnd('\n'))
    }

    private fun error(name: String, message: String) =
        Result(ToolOutcome(message, isError = true), "$name failed", message)

    private fun reveal(line: Int) {
        val l = (line - 1).coerceIn(0, editor.text.lineCount - 1)
        editor.setSelection(l, 0)
        editor.ensurePositionVisible(l, 0)
    }

    private fun prop(type: String, description: String) = JSONObject().put("type", type).put("description", description)

    companion object {
        private const val PATH_DOC =
            "Optional: another file to change, e.g. \"helpers.py\" (relative to the open file's folder; files " +
                "elsewhere need the user's permission). Default: the open file."

        fun occurrences(text: String, needle: String): List<Int> {
            val out = ArrayList<Int>()
            var i = text.indexOf(needle)
            while (i >= 0) {
                out.add(i)
                i = text.indexOf(needle, i + needle.length)
            }
            return out
        }

        fun lineOf(text: String, index: Int) = text.substring(0, index).count { it == '\n' } + 1

        fun diff(old: String, new: String): String {
            val a = old.trimEnd('\n').lines().joinToString("\n") { "- $it" }
            val b = if (new.isEmpty()) "" else new.trimEnd('\n').lines().joinToString("\n") { "+ $it" }
            return if (b.isEmpty()) a else "$a\n$b"
        }
    }

    private fun schema(vararg props: Pair<String, JSONObject>, required: List<String> = emptyList()): JSONObject =
        JSONObject().apply {
            put("type", "object")
            put("properties", JSONObject().apply { props.forEach { (k, v) -> put(k, v) } })
            put("required", JSONArray(required))
        }
}
