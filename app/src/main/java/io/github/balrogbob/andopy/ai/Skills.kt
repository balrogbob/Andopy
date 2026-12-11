package io.github.balrogbob.andopy.ai

import android.content.Context
import io.github.balrogbob.andopy.Workspace
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * One guide for the assistant: a short summary that's always in the prompt, and a body loaded on request.
 * A user skill has a [file] (`skills/name.md`) or a [dir] (`skills/name/` with SKILL.md and maybe scripts).
 */
class Skill(
    val name: String,
    val summary: String,
    val body: String,
    val file: File? = null,
    val dir: File? = null,
) {
    val builtIn get() = file == null && dir == null
}

/**
 * Guides for the assistant ("skills"): Andopy's own, kept as Markdown in assets/skills, plus the user's,
 * in the workspace's skills folder. Only names and summaries go in the system prompt; the model calls
 * read_skill for the rest, so it learns what it needs without the whole manual in every request.
 */
object Skills {
    const val TOOL_NAME = "read_skill"
    const val WRITE_TOOL_NAME = "write_skill_file"
    const val SKILL_FILE = "SKILL.md"
    const val FOLDER = "skills"
    private const val ASSET_DIR = "skills"
    private const val MAX_SUMMARY = 300
    private const val MAX_READ = 100_000
    private const val MAX_LISTED_FILES = 60

    @Volatile
    private var builtIns: List<Skill>? = null

    /** Andopy's bundled guides, sorted by name. Reads the assets once. */
    fun builtIn(context: Context): List<Skill> = builtIns ?: synchronized(this) {
        builtIns ?: run {
            val assets = context.applicationContext.assets
            val names = assets.list(ASSET_DIR).orEmpty().filter { it.endsWith(".md") }.sorted()
            names.mapNotNull { file ->
                runCatching {
                    parse(file.removeSuffix(".md"), assets.open("$ASSET_DIR/$file").bufferedReader().use { it.readText() })
                }.getOrNull()
            }.also { builtIns = it }
        }
    }

    /** The user's skills folder in the workspace (created if missing). */
    fun userDir(context: Context): File = File(Workspace.root(context), FOLDER).apply { mkdirs() }

    /** The user's skills: `name.md` files and `name/` folders holding SKILL.md. Read fresh each time. */
    fun user(context: Context): List<Skill> {
        val entries = userDir(context).listFiles().orEmpty().sortedBy { it.name.lowercase() }
        return entries.mapNotNull { f ->
            runCatching {
                when {
                    f.isFile && f.name.endsWith(".md", ignoreCase = true) && !f.name.startsWith(".") -> {
                        val s = parse(f.name.dropLast(3), f.readText())
                        Skill(f.name.dropLast(3), s.summary.take(MAX_SUMMARY), s.body, file = f)
                    }
                    f.isDirectory && !f.name.startsWith(".") -> {
                        val main = skillFile(f) ?: return@runCatching null
                        val s = parse(f.name, main.readText())
                        Skill(f.name, s.summary.take(MAX_SUMMARY), s.body, file = null, dir = f)
                    }
                    else -> null
                }
            }.getOrNull()
        }
    }

    /** Everything the assistant can read: Andopy's guides, then the user's (which win on a name clash). */
    fun all(context: Context): List<Skill> {
        val mine = user(context)
        val names = mine.map { it.name.lowercase() }.toSet()
        return builtIn(context).filter { it.name.lowercase() !in names } + mine
    }

    private fun skillFile(dir: File): File? =
        dir.listFiles()?.firstOrNull { it.isFile && it.name.equals(SKILL_FILE, ignoreCase = true) }

    /**
     * Reads a guide: optional front matter between `---` lines with `name:` and `summary:` (or
     * `description:`, as other skill formats use), then the Markdown body. Without a summary, the
     * body's first non-heading line is used.
     */
    fun parse(fallbackName: String, text: String): Skill {
        val src = text.removePrefix("﻿").replace("\r\n", "\n")
        var name = fallbackName
        var summary = ""
        var body = src
        if (src.startsWith("---\n")) {
            val end = src.indexOf("\n---", 4)
            if (end > 0) {
                for (line in src.substring(4, end).lines()) {
                    val colon = line.indexOf(':')
                    if (colon <= 0) continue
                    val value = line.substring(colon + 1).trim().removeSurrounding("\"")
                    when (line.substring(0, colon).trim().lowercase()) {
                        "name" -> if (value.isNotEmpty()) name = value
                        "summary", "description" -> if (summary.isEmpty()) summary = value
                    }
                }
                body = src.substring(src.indexOf('\n', end + 1).let { if (it < 0) src.length else it + 1 })
            }
        }
        body = body.trim()
        if (summary.isEmpty()) {
            summary = body.lineSequence().map { it.trim() }.firstOrNull { it.isNotEmpty() && !it.startsWith("#") } ?: ""
        }
        return Skill(name, summary, body)
    }

    /** The front matter's name, if the text has one (for naming an imported skill). */
    fun declaredName(text: String): String? {
        val src = text.removePrefix("﻿").replace("\r\n", "\n")
        if (!src.startsWith("---\n") || src.indexOf("\n---", 4) < 0) return null
        return parse("", src).name.takeIf { it.isNotBlank() }
    }

    /** A safe file name for a skill: lowercase letters, digits, - and _; null if nothing is left. */
    fun sanitize(name: String): String? {
        val s = name.trim().removeSuffix(".md").lowercase()
            .replace(Regex("[^a-z0-9_-]+"), "-").trim('-', '_').take(64)
        return s.ifEmpty { null }
    }

    /** The part of the system prompt that lists the guides. */
    fun catalog(skills: List<Skill>, skillsPath: String?): String = buildString {
        if (skills.isEmpty() && skillsPath == null) return ""
        append(
            "Skills: guides you can load with the $TOOL_NAME tool. Load one whenever a request touches its " +
                "topic, before answering; Andopy's own describe behavior that differs from desktop Python.",
        )
        for (s in skills) {
            append("\n- ").append(s.name)
            if (!s.builtIn) append(" (the user's)")
            append(": ").append(s.summary)
        }
        if (skillsPath != null) {
            append("\nThe user's own skills live in $skillsPath; the andopy-environment skill explains how to add one.")
        }
    }

    /** Tools for the in-app assistant: read any skill, and write the user's. */
    fun tools(skills: List<Skill>): List<AiTool> = listOf(
        AiTool(
            TOOL_NAME,
            "Load a skill (a guide) by name: Andopy's own explain its GUI toolkit, package installs, " +
                "environment limits and Python basics; the user's may add their own know-how or scripts. " +
                "For a skill folder, the answer lists its other files; pass file to read one of them. " +
                "Available: ${skills.joinToString { it.name }}.",
            schema(
                "name" to prop("The skill's name."),
                "file" to prop("Optional: a file inside the skill's folder, e.g. scripts/helper.py."),
                required = listOf("name"),
            ),
        ),
        AiTool(
            WRITE_TOOL_NAME,
            "Create or replace a file in one of the user's skills (in the skills folder of their workspace). " +
                "A new skill needs SKILL.md: front matter with name and summary (one line saying when to use it), " +
                "then Markdown. Add scripts (e.g. helper.py) next to it. Only when the user asks for a skill.",
            schema(
                "skill" to prop("The skill's name: lowercase letters, digits and dashes."),
                "path" to prop("File inside the skill's folder. Default SKILL.md."),
                "content" to prop("The complete file content."),
                required = listOf("skill", "content"),
            ),
        ),
    )

    /** Answers a read_skill call: the guide's text (and its folder's files), or an error. */
    fun read(skills: List<Skill>, name: String?, file: String? = null): ToolOutcome {
        val key = name?.trim()?.removeSuffix(".md").orEmpty()
        val skill = skills.firstOrNull { it.name.equals(key, ignoreCase = true) }
            ?: return ToolOutcome("No skill named \"$key\". Available: ${skills.joinToString { it.name }}.", isError = true)
        if (!file.isNullOrBlank() && !file.equals(SKILL_FILE, ignoreCase = true)) {
            val dir = skill.dir ?: return ToolOutcome("The skill \"${skill.name}\" has no other files.", isError = true)
            val target = inside(dir, file) ?: return ToolOutcome("$file is outside the skill's folder.", isError = true)
            if (!target.isFile) return ToolOutcome("No file $file in the skill \"${skill.name}\".", isError = true)
            return ToolOutcome(limit(target.readText()))
        }
        val text = StringBuilder(skill.body)
        skill.dir?.let { dir ->
            val others = dir.walkTopDown().filter { it.isFile && it != skillFile(dir) }
                .map { it.relativeTo(dir).path }.sorted().toList()
            text.append("\n\n[Skill folder: ${dir.path}")
            if (others.isNotEmpty()) {
                text.append("\nOther files (read with file=…): ")
                text.append(others.take(MAX_LISTED_FILES).joinToString(", "))
                if (others.size > MAX_LISTED_FILES) text.append(", … (${others.size - MAX_LISTED_FILES} more)")
            }
            text.append("]")
        }
        skill.file?.let { text.append("\n\n[Skill file: ${it.path}]") }
        return ToolOutcome(limit(text.toString()))
    }

    /**
     * Writes a file of a user skill, making `skills/<skill>/` (a `skills/<skill>.md` becomes its SKILL.md first).
     * Returns the file written.
     */
    fun write(context: Context, skillName: String, path: String?, content: String): File {
        val name = sanitize(skillName) ?: throw IllegalArgumentException("\"$skillName\" isn't a usable skill name.")
        val root = userDir(context)
        val dir = File(root, name)
        val single = File(root, "$name.md")
        val rel = path?.trim()?.ifEmpty { null } ?: SKILL_FILE
        if (!dir.isDirectory && single.isFile && rel.equals(SKILL_FILE, ignoreCase = true)) {
            // Replacing a one-file skill's text: keep it one file.
            single.writeText(content)
            return single
        }
        dir.mkdirs()
        if (single.isFile && skillFile(dir) == null) single.renameTo(File(dir, SKILL_FILE))
        val target = inside(dir, rel) ?: throw IllegalArgumentException("$rel is outside the skill's folder.")
        target.parentFile?.mkdirs()
        target.writeText(content)
        return target
    }

    /** Saves a skill as one file, skills/<name>.md, or as the SKILL.md of an existing folder skill. */
    fun save(context: Context, name: String, content: String): File {
        val safe = sanitize(name) ?: throw IllegalArgumentException("\"$name\" isn't a usable skill name.")
        val root = userDir(context)
        val dir = File(root, safe)
        val target = if (dir.isDirectory) File(dir, SKILL_FILE) else File(root, "$safe.md")
        target.writeText(content)
        return target
    }

    /** True if a user skill of this name exists. */
    fun exists(context: Context, name: String): Boolean {
        val safe = sanitize(name) ?: return false
        val root = userDir(context)
        return File(root, "$safe.md").isFile || File(root, safe).isDirectory
    }

    fun delete(skill: Skill): Boolean = when {
        skill.dir != null -> skill.dir.deleteRecursively()
        skill.file != null -> skill.file.delete()
        else -> false
    }

    /** [rel] resolved inside [dir], or null if it escapes it. */
    internal fun inside(dir: File, rel: String): File? {
        val base = dir.canonicalFile
        val target = File(base, rel.trim().trimStart('/')).canonicalFile
        return target.takeIf { it.path.startsWith(base.path + File.separator) }
    }

    private fun limit(text: String) =
        if (text.length <= MAX_READ) text else text.take(MAX_READ) + "\n[… cut at $MAX_READ characters]"

    private fun prop(description: String) = JSONObject().put("type", "string").put("description", description)

    private fun schema(vararg props: Pair<String, JSONObject>, required: List<String>) = JSONObject().apply {
        put("type", "object")
        put("properties", JSONObject().apply { props.forEach { (k, v) -> put(k, v) } })
        put("required", JSONArray(required))
    }
}
