package io.github.balrogbob.andopy.mcp

import android.content.Context
import android.content.Intent
import io.github.balrogbob.andopy.Workspace
import io.github.balrogbob.andopy.ai.Skills
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** A tool failure reported to the client as an error result (not a protocol error). */
class ToolError(message: String) : Exception(message)

/** The tools Andopy offers to MCP clients. All paths are confined to the workspace folder. */
class McpTools(
    private val context: Context,
    private val config: McpConfig,
    private val python: PythonExecutor,
) {
    private val root: File = Workspace.root(context).canonicalFile

    private class Tool(
        val name: String,
        val description: String,
        val schema: JSONObject,
        val annotations: JSONObject,
        val run: (JSONObject) -> String,
    )

    private val tools: List<Tool> = buildList {
        add(Tool(
            "list_files",
            "List files and folders in the Andopy workspace (the folder the user's Python projects live in). " +
                "Paths are relative to the workspace root.",
            schema(
                "path" to prop("string", "Folder to list, relative to the workspace root. Defaults to the root."),
                "recursive" to prop("boolean", "List all subfolders too. Defaults to false."),
            ),
            hints(readOnly = true),
        ) { listFiles(it.optString("path", "."), it.optBoolean("recursive", false)) })

        add(Tool(
            "read_file",
            "Read a text file from the workspace. Use offset and limit (1-based line numbers) for large files.",
            schema(
                "path" to prop("string", "File path relative to the workspace root."),
                "offset" to prop("integer", "First line to return, starting at 1."),
                "limit" to prop("integer", "Maximum number of lines to return."),
                required = listOf("path"),
            ),
            hints(readOnly = true),
        ) { readFile(it.getString("path"), it.optInt("offset", 0), it.optInt("limit", 0)) })

        if (config.allowWrite) {
            add(Tool(
                "write_file",
                "Create or overwrite a text file in the workspace (parent folders are created). " +
                    "If the file is open in Andopy's editor, the editor reloads it.",
                schema(
                    "path" to prop("string", "File path relative to the workspace root."),
                    "content" to prop("string", "The complete new file content."),
                    required = listOf("path", "content"),
                ),
                hints(destructive = true, idempotent = true),
            ) { writeFile(it.getString("path"), it.getString("content")) })

            add(Tool(
                "edit_file",
                "Replace exact text in a workspace file. old_text must match exactly once unless replace_all is true.",
                schema(
                    "path" to prop("string", "File path relative to the workspace root."),
                    "old_text" to prop("string", "The exact text to replace, including whitespace and indentation."),
                    "new_text" to prop("string", "The replacement text."),
                    "replace_all" to prop("boolean", "Replace every occurrence. Defaults to false."),
                    required = listOf("path", "old_text", "new_text"),
                ),
                hints(destructive = true),
            ) { editFile(it.getString("path"), it.getString("old_text"), it.getString("new_text"), it.optBoolean("replace_all", false)) })

            add(Tool(
                "move_path",
                "Move or rename a file or folder inside the workspace.",
                schema(
                    "from" to prop("string", "Existing path relative to the workspace root."),
                    "to" to prop("string", "New path relative to the workspace root. Must not exist yet."),
                    required = listOf("from", "to"),
                ),
                hints(destructive = true),
            ) { movePath(it.getString("from"), it.getString("to")) })

            add(Tool(
                "delete_path",
                "Delete a file, or a folder with recursive=true. This cannot be undone.",
                schema(
                    "path" to prop("string", "Path relative to the workspace root."),
                    "recursive" to prop("boolean", "Required to delete a folder that is not empty."),
                    required = listOf("path"),
                ),
                hints(destructive = true),
            ) { deletePath(it.getString("path"), it.optBoolean("recursive", false)) })
        }

        if (config.allowRun) {
            add(Tool(
                "run_python",
                "Run Python 3.13 on the Android device and return the exit code, stdout and stderr. " +
                    "Give either `code` (run with the workspace root as the working directory) or `path` to a " +
                    "script in the workspace (run as __main__ from its own folder). Standard library plus packages " +
                    "installed with the pip tool. No GUI (tkinter/turtle). One program runs at a time.",
                schema(
                    "code" to prop("string", "Python source to run."),
                    "path" to prop("string", "Script path relative to the workspace root."),
                    "args" to JSONObject().put("type", "array").put("items", JSONObject().put("type", "string"))
                        .put("description", "Command-line arguments (sys.argv[1:])."),
                    "stdin" to prop("string", "Text supplied as standard input. input() sees end-of-file after it."),
                    "timeout_seconds" to prop("integer", "Stop the program after this many seconds (default 60, max 600)."),
                ),
                hints(destructive = true, openWorld = true),
            ) { runPython(it) })

            add(Tool(
                "pip",
                "Run pip on the device, e.g. [\"install\", \"requests\"], [\"list\"] or [\"uninstall\", \"-y\", \"rich\"]. " +
                    "Packages install into Andopy's own site-packages. Only wheels install (no source builds on the device): " +
                    "pure-Python packages work; packages with native code need an Android build " +
                    "(add [\"--extra-index-url\", \"https://chaquo.com/pypi-13.1\"]). Kivy and pygame are not available; " +
                    "tkinter is built into Andopy (see the andopy-gui guide).",
                schema(
                    "args" to JSONObject().put("type", "array").put("items", JSONObject().put("type", "string"))
                        .put("description", "Arguments after `pip`."),
                    required = listOf("args"),
                ),
                hints(destructive = true, openWorld = true),
            ) { pip(it) })
        }

        add(Tool(
            Skills.TOOL_NAME,
            "Read a skill: a guide to how Python on Andopy differs from a desktop, or one of the user's own. " +
                "Andopy's: " + Skills.builtIn(context).joinToString(" ") { "${it.name}: ${it.summary}" } +
                " The user's own skills are in the workspace's ${Skills.FOLDER}/ folder (name.md, or name/SKILL.md " +
                "with scripts); read_skill with no name lists every skill. Pass file to read another file of a skill folder.",
            schema(
                "name" to prop("string", "The skill's name. Leave out to list the skills."),
                "file" to prop("string", "Optional: a file inside the skill's folder, e.g. helper.py."),
            ),
            hints(readOnly = true, idempotent = true),
        ) { args ->
            val skills = Skills.all(context)
            val name = args.optString("name").ifBlank { null }
            if (name == null) {
                skills.joinToString("\n") { "- ${it.name}${if (it.builtIn) "" else " (user's)"}: ${it.summary}" }
            } else {
                val outcome = Skills.read(skills, name, args.optString("file").ifBlank { null })
                if (outcome.isError) throw ToolError(outcome.text)
                outcome.text
            }
        })

        add(Tool(
            "open_in_editor",
            "Show a workspace file in Andopy's editor so the user can see it. Works while Andopy is open on screen.",
            schema("path" to prop("string", "File path relative to the workspace root."), required = listOf("path")),
            hints(readOnly = true),
        ) { openInEditor(it.getString("path")) })
    }

    fun list(): JSONArray = JSONArray().apply {
        for (t in tools) {
            put(JSONObject()
                .put("name", t.name)
                .put("description", t.description)
                .put("inputSchema", t.schema)
                .put("annotations", t.annotations))
        }
    }

    fun has(name: String) = tools.any { it.name == name }

    /** Runs a tool and returns an MCP CallToolResult. */
    fun call(name: String, args: JSONObject): JSONObject {
        val tool = tools.first { it.name == name }
        return try {
            textResult(tool.run(args), isError = false)
        } catch (e: ToolError) {
            textResult(e.message ?: "Error", isError = true)
        } catch (e: org.json.JSONException) {
            textResult("Invalid arguments: ${e.message}", isError = true)
        } catch (e: Exception) {
            textResult("${e.javaClass.simpleName}: ${e.message}", isError = true)
        }
    }

    // ---- Implementations ---------------------------------------------------------------------

    private fun resolve(path: String): File {
        val p = path.trim().ifEmpty { "." }
        val f = (if (p.startsWith("/")) File(p) else File(root, p)).canonicalFile
        if (f != root && !f.path.startsWith(root.path + File.separator)) {
            throw ToolError("$path is outside the workspace. Use paths relative to the workspace root.")
        }
        return f
    }

    private fun rel(f: File): String = if (f == root) "." else f.path.removePrefix(root.path + File.separator)

    private fun listFiles(path: String, recursive: Boolean): String {
        val dir = resolve(path)
        if (!dir.isDirectory) throw ToolError("$path is not a folder.")
        val lines = ArrayList<String>()
        fun walk(d: File) {
            val children = d.listFiles()
                ?.filter { !it.name.startsWith(".") && it.name != "__pycache__" }
                ?.sortedWith(compareBy<File>({ !it.isDirectory }, { it.name.lowercase() }))
                ?: return
            for (c in children) {
                if (lines.size >= MAX_LIST_ENTRIES) return
                lines.add(if (c.isDirectory) rel(c) + "/" else "${rel(c)}  (${c.length()} bytes)")
                if (recursive && c.isDirectory) walk(c)
            }
        }
        walk(dir)
        if (lines.isEmpty()) return "(empty folder)"
        if (lines.size >= MAX_LIST_ENTRIES) lines.add("… listing stopped at $MAX_LIST_ENTRIES entries")
        return lines.joinToString("\n")
    }

    private fun readFile(path: String, offset: Int, limit: Int): String {
        val f = resolve(path)
        if (!f.isFile) throw ToolError("$path does not exist or is not a file.")
        if (offset <= 0 && limit <= 0) {
            if (f.length() > MAX_READ_BYTES) {
                throw ToolError("$path is ${f.length()} bytes; read it in parts with offset and limit.")
            }
            return f.readText()
        }
        val lines = f.readLines()
        val start = (offset.coerceAtLeast(1) - 1).coerceAtMost(lines.size)
        val end = if (limit > 0) (start + limit).coerceAtMost(lines.size) else lines.size
        val body = lines.subList(start, end).joinToString("\n")
        return "[lines ${start + 1}-$end of ${lines.size}]\n$body"
    }

    private fun writeFile(path: String, content: String): String {
        val f = resolve(path)
        if (f.isDirectory) throw ToolError("$path is a folder.")
        val existed = f.exists()
        f.parentFile?.mkdirs()
        f.writeText(content)
        notifyChanged(f)
        return (if (existed) "Overwrote " else "Created ") + "${rel(f)} (${content.length} characters)."
    }

    private fun editFile(path: String, old: String, new: String, all: Boolean): String {
        val f = resolve(path)
        if (!f.isFile) throw ToolError("$path does not exist or is not a file.")
        if (old.isEmpty()) throw ToolError("old_text must not be empty.")
        val text = f.readText()
        var count = 0
        var at = text.indexOf(old)
        while (at >= 0) {
            count++
            at = text.indexOf(old, at + old.length)
        }
        when {
            count == 0 -> throw ToolError("old_text was not found in $path.")
            count > 1 && !all -> throw ToolError("old_text occurs $count times in $path. Add surrounding text to make it unique, or set replace_all.")
        }
        val updated = if (all) text.replace(old, new) else text.replaceFirst(old, new)
        f.writeText(updated)
        notifyChanged(f)
        return "Replaced ${if (all) count else 1} occurrence(s) in ${rel(f)}."
    }

    private fun movePath(from: String, to: String): String {
        val src = resolve(from)
        val dst = resolve(to)
        if (src == root) throw ToolError("Cannot move the workspace root.")
        if (!src.exists()) throw ToolError("$from does not exist.")
        if (dst.exists()) throw ToolError("$to already exists.")
        dst.parentFile?.mkdirs()
        if (!src.renameTo(dst)) throw ToolError("Could not move $from to $to.")
        notifyChanged(src, dst)
        return "Moved ${rel(src)} to ${rel(dst)}."
    }

    private fun deletePath(path: String, recursive: Boolean): String {
        val f = resolve(path)
        if (f == root) throw ToolError("Cannot delete the workspace root.")
        if (!f.exists()) throw ToolError("$path does not exist.")
        if (f.isDirectory && !recursive && (f.list()?.isNotEmpty() == true)) {
            throw ToolError("$path is a folder that is not empty. Set recursive=true to delete it and its contents.")
        }
        if (!f.deleteRecursively()) throw ToolError("Could not delete everything in $path.")
        notifyChanged(f)
        return "Deleted ${rel(f)}."
    }

    private fun runPython(args: JSONObject): String {
        val code = args.optString("code").takeIf { args.has("code") && it.isNotEmpty() }
        val path = args.optString("path").takeIf { args.has("path") && it.isNotEmpty() }
        if ((code == null) == (path == null)) throw ToolError("Give exactly one of `code` or `path`.")
        val script = path?.let { resolve(it) }?.also { if (!it.isFile) throw ToolError("$path does not exist.") }
        val timeout = args.optInt("timeout_seconds", DEFAULT_TIMEOUT).coerceIn(1, MAX_TIMEOUT)
        val stdin = if (args.has("stdin")) args.optString("stdin") else null
        val result = python.run(code, script, stringList(args.optJSONArray("args")), stdin, timeout)
        return formatRun(result)
    }

    private fun pip(args: JSONObject): String {
        val list = stringList(args.optJSONArray("args"))
        if (list.isEmpty()) throw ToolError("args must not be empty, e.g. [\"install\", \"requests\"].")
        return formatRun(python.pip(list, PIP_TIMEOUT))
    }

    private fun openInEditor(path: String): String {
        val f = resolve(path)
        if (!f.isFile) throw ToolError("$path does not exist or is not a file.")
        context.sendBroadcast(Intent(ACTION_OPEN_FILE).setPackage(context.packageName).putExtra(EXTRA_PATH, f.path))
        return "Asked Andopy to show ${rel(f)}. It appears if Andopy is open on screen."
    }

    private fun formatRun(r: PythonExecutor.Result): String = buildString {
        append("exit code: ").append(r.exitCode)
        if (r.timedOut) append(" (timed out)")
        append("\n--- stdout ---\n").append(r.stdout.ifEmpty { "(empty)" })
        if (!r.stdout.endsWith("\n")) append('\n')
        append("--- stderr ---\n").append(r.stderr.ifEmpty { "(empty)" })
        if (r.truncated) append("\n[output truncated]")
    }

    private fun notifyChanged(vararg files: File) {
        context.sendBroadcast(
            Intent(ACTION_FILES_CHANGED).setPackage(context.packageName)
                .putExtra(EXTRA_PATHS, files.map { it.path }.toTypedArray()),
        )
    }

    // ---- Schema helpers ----------------------------------------------------------------------

    private fun stringList(a: JSONArray?): List<String> =
        if (a == null) emptyList() else (0 until a.length()).map { a.get(it).toString() }

    private fun prop(type: String, description: String) = JSONObject().put("type", type).put("description", description)

    private fun schema(vararg props: Pair<String, JSONObject>, required: List<String> = emptyList()): JSONObject {
        val p = JSONObject()
        for ((k, v) in props) p.put(k, v)
        return JSONObject().put("type", "object").put("properties", p).put("required", JSONArray(required))
            .put("additionalProperties", false)
    }

    private fun hints(
        readOnly: Boolean = false,
        destructive: Boolean = false,
        idempotent: Boolean = false,
        openWorld: Boolean = false,
    ) = JSONObject()
        .put("readOnlyHint", readOnly)
        .put("destructiveHint", destructive)
        .put("idempotentHint", idempotent)
        .put("openWorldHint", openWorld)

    private fun textResult(text: String, isError: Boolean) = JSONObject()
        .put("content", JSONArray().put(JSONObject().put("type", "text").put("text", text)))
        .put("isError", isError)

    companion object {
        const val ACTION_FILES_CHANGED = "io.github.balrogbob.andopy.FILES_CHANGED"
        const val ACTION_OPEN_FILE = "io.github.balrogbob.andopy.OPEN_FILE"
        const val EXTRA_PATHS = "paths"
        const val EXTRA_PATH = "path"

        private const val MAX_LIST_ENTRIES = 2000
        private const val MAX_READ_BYTES = 512 * 1024
        private const val DEFAULT_TIMEOUT = 60
        private const val MAX_TIMEOUT = 600
        private const val PIP_TIMEOUT = 600
    }
}
