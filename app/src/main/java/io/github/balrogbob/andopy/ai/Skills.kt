package io.github.balrogbob.andopy.ai

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/** One built-in guide: a short summary that's always in the prompt, and a body loaded on request. */
class Skill(val name: String, val summary: String, val body: String)

/**
 * Andopy's built-in guides for the assistant ("skills"), kept as Markdown in assets/skills.
 * Only names and summaries go in the system prompt; the model calls read_skill for the rest, so
 * it can learn what's special about Andopy without the whole manual in every request.
 */
object Skills {
    const val TOOL_NAME = "read_skill"
    private const val DIR = "skills"

    @Volatile
    private var cached: List<Skill>? = null

    /** The bundled guides, sorted by name. Reads the assets once. */
    fun all(context: Context): List<Skill> = cached ?: synchronized(this) {
        cached ?: run {
            val assets = context.applicationContext.assets
            val names = assets.list(DIR).orEmpty().filter { it.endsWith(".md") }.sorted()
            names.mapNotNull { file ->
                runCatching {
                    parse(file.removeSuffix(".md"), assets.open("$DIR/$file").bufferedReader().use { it.readText() })
                }.getOrNull()
            }.also { cached = it }
        }
    }

    /**
     * Reads a guide: optional front matter between `---` lines with `name:` and `summary:`,
     * then the Markdown body. Without a summary, the body's first non-heading line is used.
     */
    fun parse(fallbackName: String, text: String): Skill {
        val src = text.replace("\r\n", "\n")
        var name = fallbackName
        var summary = ""
        var body = src
        if (src.startsWith("---\n")) {
            val end = src.indexOf("\n---", 4)
            if (end > 0) {
                for (line in src.substring(4, end).lines()) {
                    val colon = line.indexOf(':')
                    if (colon <= 0) continue
                    val value = line.substring(colon + 1).trim()
                    when (line.substring(0, colon).trim().lowercase()) {
                        "name" -> if (value.isNotEmpty()) name = value
                        "summary", "description" -> summary = value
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

    /** The part of the system prompt that lists the guides. */
    fun catalog(skills: List<Skill>, withTool: Boolean): String = buildString {
        if (skills.isEmpty()) return ""
        append("Built-in Andopy guides")
        append(
            if (withTool) {
                " (load one with the $TOOL_NAME tool whenever a request touches its topic, before answering; " +
                    "they describe Andopy behavior that differs from desktop Python):"
            } else {
                " (summaries only):"
            },
        )
        for (s in skills) append("\n- ").append(s.name).append(": ").append(s.summary)
    }

    fun tool(skills: List<Skill>): AiTool = AiTool(
        TOOL_NAME,
        "Load one of Andopy's built-in guides by name. Each explains something specific to Andopy " +
            "(its GUI toolkit, package installs, environment limits, Python basics for beginners). " +
            "Available: ${skills.joinToString { it.name }}.",
        JSONObject().apply {
            put("type", "object")
            put(
                "properties",
                JSONObject().put(
                    "name",
                    JSONObject().put("type", "string")
                        .put("enum", JSONArray(skills.map { it.name }))
                        .put("description", "The guide's name."),
                ),
            )
            put("required", JSONArray(listOf("name")))
        },
    )

    /** Answers a read_skill call: the guide's text, or an error naming the guides there are. */
    fun read(skills: List<Skill>, name: String?): ToolOutcome {
        val key = name?.trim()?.removeSuffix(".md").orEmpty()
        val skill = skills.firstOrNull { it.name.equals(key, ignoreCase = true) }
            ?: return ToolOutcome(
                "No guide named \"$key\". Available: ${skills.joinToString { it.name }}.",
                isError = true,
            )
        return ToolOutcome(skill.body)
    }
}
