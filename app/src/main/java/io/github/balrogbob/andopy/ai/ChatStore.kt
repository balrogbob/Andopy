package io.github.balrogbob.andopy.ai

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * Saved assistant conversations: one JSON file per chat in the app's private storage, holding the raw
 * text of every message. Saved after each question and answer, so a chat survives crashes and updates.
 */
class ChatStore(context: Context) {
    private val dir = File(context.filesDir, "chats").apply { mkdirs() }

    /** One message as saved. [tools] names the tool calls an answer made, for display and for the model. */
    class Message(val role: ChatMessage.Role, val text: String, val tools: List<String> = emptyList())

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

    fun delete(id: String) {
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
            Message(role, m.optString("text"), tools)
        }
        return Chat(
            id = json.getString("id"),
            title = json.optString("title").takeIf { !json.isNull("title") && it.isNotBlank() },
            created = json.optLong("created"),
            updated = json.optLong("updated"),
            messages = messages,
        )
    }

    companion object {
        /** A title from the first question, until (or unless) the model names the chat. */
        fun fallbackTitle(chat: Chat): String {
            val first = chat.messages.firstOrNull { it.role == ChatMessage.Role.USER }?.text?.lineSequence()
                ?.firstOrNull { it.isNotBlank() }?.trim() ?: return "Empty chat"
            return if (first.length <= 50) first else first.take(48).trimEnd() + "…"
        }
    }
}
