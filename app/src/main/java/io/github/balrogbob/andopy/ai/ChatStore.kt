package io.github.balrogbob.andopy.ai

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * Saved assistant conversations: one JSON file per chat in the app's private storage, holding the raw
 * text of every message. Saved after each question and answer, so a chat survives crashes and updates.
 */
class ChatStore(private val context: Context) {
    private val dir = File(context.filesDir, "chats").apply { mkdirs() }

    /** One round of an answer: what the model wrote, the tools it called, and what they returned. */
    class Step(val text: String, val calls: List<ToolCallRecord>, val results: List<ToolResultRecord>)

    /**
     * One message as saved. [text] is everything an answer said (for display), [tools] names its tool
     * calls (for display). [steps] keeps the full tool exchange and [tail] the text after the last round,
     * so later requests can replay exactly what happened; [stop] says why the answer ended early, if it did.
     */
    class Message(
        val role: ChatMessage.Role,
        val text: String,
        val tools: List<String> = emptyList(),
        val steps: List<Step> = emptyList(),
        val tail: String = "",
        val stop: String? = null,
        /** Files the user attached to a question. */
        val attachments: List<Attachment> = emptyList(),
    )

    class Chat(val id: String, var title: String?, val created: Long, var updated: Long, val messages: List<Message>)

    class Summary(val id: String, val title: String, val updated: Long, val count: Int)

    fun list(): List<Summary> = (dir.listFiles { f -> f.name.endsWith(".json") } ?: emptyArray())
        .mapNotNull { f -> runCatching { read(f) }.getOrNull() }
        .map { Summary(it.id, it.title ?: fallbackTitle(it), it.updated, it.messages.size) }
        .sortedByDescending { it.updated }

    fun load(id: String): Chat? = file(id).takeIf { it.isFile }?.let { runCatching { read(it) }.getOrNull() }

    fun save(chat: Chat) {
        val json = JSONObject()
            .put("id", chat.id)
            .put("title", chat.title ?: JSONObject.NULL)
            .put("created", chat.created)
            .put("updated", chat.updated)
            .put("messages", JSONArray().apply {
                for (m in chat.messages) {
                    put(JSONObject().put("role", m.role.name.lowercase()).put("text", m.text).apply {
                        if (m.tools.isNotEmpty()) put("tools", JSONArray(m.tools))
                        if (m.steps.isNotEmpty()) {
                            put("steps", JSONArray().apply { m.steps.forEach { put(stepJson(it)) } })
                            put("tail", m.tail)
                        }
                        if (m.stop != null) put("stop", m.stop)
                        if (m.attachments.isNotEmpty()) put("attachments", JSONArray().apply { m.attachments.forEach { put(it.toJson()) } })
                    })
                }
            })
        // Write a new file and rename it over the old one, so a crash never leaves half a chat.
        val tmp = File(dir, chat.id + ".json.tmp")
        tmp.writeText(json.toString(1))
        if (!tmp.renameTo(file(chat.id))) {
            file(chat.id).delete()
            tmp.renameTo(file(chat.id))
        }
    }

    fun rename(id: String, title: String) {
        val chat = load(id) ?: return
        chat.title = title
        save(chat)
    }

    /** Deletes the chat and the images and files it kept in [MediaStore]. */
    fun delete(id: String) {
        load(id)?.let { chat ->
            val paths = chat.messages.flatMap { m ->
                m.attachments.map { it.path } + m.steps.flatMap { s -> s.results.flatMap { r -> r.media.map { it.path } } }
            }
            MediaStore.deleteAll(context, paths)
        }
        file(id).delete()
    }

    private fun file(id: String) = File(dir, id.filter { it.isLetterOrDigit() || it == '-' } + ".json")

    private fun read(f: File): Chat {
        val json = JSONObject(f.readText())
        val arr = json.optJSONArray("messages") ?: JSONArray()
        val messages = (0 until arr.length()).mapNotNull { i ->
            val m = arr.optJSONObject(i) ?: return@mapNotNull null
            val role = if (m.optString("role") == "assistant") ChatMessage.Role.ASSISTANT else ChatMessage.Role.USER
            val tools = m.optJSONArray("tools")?.let { t -> (0 until t.length()).map { t.optString(it) } } ?: emptyList()
            val steps = m.optJSONArray("steps")?.let { a -> (0 until a.length()).mapNotNull { a.optJSONObject(it)?.let(::step) } }
                ?: emptyList()
            val attachments = m.optJSONArray("attachments")?.let { a ->
                (0 until a.length()).mapNotNull { a.optJSONObject(it)?.let { o -> Attachment.fromJson(o) } }
            } ?: emptyList()
            Message(role, m.optString("text"), tools, steps, m.optString("tail"), m.optString("stop").ifEmpty { null }, attachments)
        }
        return Chat(
            id = json.getString("id"),
            title = json.optString("title").takeIf { !json.isNull("title") && it.isNotBlank() },
            created = json.optLong("created"),
            updated = json.optLong("updated"),
            messages = messages,
        )
    }

    private fun stepJson(step: Step) = JSONObject()
        .put("text", step.text)
        .put("calls", JSONArray().apply {
            step.calls.forEach { put(JSONObject().put("id", it.id).put("name", it.name).put("input", it.input)) }
        })
        .put("results", JSONArray().apply {
            step.results.forEach { r ->
                put(JSONObject().put("id", r.id).put("content", r.content).put("error", r.isError).apply {
                    if (r.media.isNotEmpty()) put("media", JSONArray().apply { r.media.forEach { put(mediaJson(it)) } })
                })
            }
        })

    private fun step(o: JSONObject): Step {
        val calls = o.optJSONArray("calls") ?: JSONArray()
        val results = o.optJSONArray("results") ?: JSONArray()
        return Step(
            o.optString("text"),
            (0 until calls.length()).mapNotNull { i ->
                calls.optJSONObject(i)?.let { ToolCallRecord(it.optString("id"), it.optString("name"), it.optString("input", "{}")) }
            },
            (0 until results.length()).mapNotNull { i ->
                results.optJSONObject(i)?.let {
                    val media = it.optJSONArray("media")?.let { a -> (0 until a.length()).mapNotNull { j -> a.optJSONObject(j)?.let(::media) } }
                    ToolResultRecord(it.optString("id"), it.optString("content"), it.optBoolean("error"), media ?: emptyList())
                }
            },
        )
    }

    private fun mediaJson(m: Media) = JSONObject().put("path", m.path).put("mime", m.mime).put("name", m.name)

    private fun media(o: JSONObject) = Media(o.optString("path"), o.optString("mime"), o.optString("name"))

    companion object {
        /** A title from the first question, until (or unless) the model names the chat. */
        fun fallbackTitle(chat: Chat): String {
            val question = chat.messages.firstOrNull { it.role == ChatMessage.Role.USER } ?: return "Empty chat"
            val first = question.text.lineSequence().firstOrNull { it.isNotBlank() }?.trim()
                ?: question.attachments.firstOrNull()?.name ?: return "Empty chat"
            return if (first.length <= 50) first else first.take(48).trimEnd() + "…"
        }
    }
}
