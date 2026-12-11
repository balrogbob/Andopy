package io.github.balrogbob.andopy.ai

import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/**
 * Any server that speaks the OpenAI chat-completions protocol: llama.cpp's llama-server,
 * Ollama, LM Studio, OpenAI, OpenRouter and many more.
 */
class OpenAiCompatBackend(
    private val baseUrl: String,
    private val apiKey: String,
    private val model: String,
    private val userAgent: String,
    private val maxToolRounds: Int = 25,
    /** Whether the model takes images; when false they're replaced by a note. */
    private val vision: Boolean = false,
) : ChatBackend {

    @Volatile
    private var connection: HttpURLConnection? = null

    @Volatile
    private var cancelled = false

    /** An HTTP error from the server, kept apart so a rejected tools field can be retried without tools. */
    private class HttpError(val code: Int, val raw: String, message: String) : Exception(message)

    private class ToolCall(var id: String = "", var name: String = "", val arguments: StringBuilder = StringBuilder())

    private class Round(val text: String, val calls: List<ToolCall>, val finish: String)

    override fun run(
        system: String,
        messages: List<ChatMessage>,
        conversationId: String,
        tools: List<AiTool>,
        listener: TurnListener,
        quick: Boolean,
    ): StopNote {
        val history = JSONArray().apply {
            put(JSONObject().put("role", "system").put("content", system))
            for (m in messages) {
                when {
                    m.role == ChatMessage.Role.ASSISTANT && m.calls.isNotEmpty() ->
                        put(assistantWithCalls(m.content, m.calls.map { ToolCall(it.id, it.name, StringBuilder(it.input)) }))
                    m.role == ChatMessage.Role.USER && m.results.isNotEmpty() -> {
                        for (r in m.results) put(toolMessage(r.id, r.content, r.isError))
                        toolImages(m.results.flatMap { it.media })?.let { put(it) }
                        if (m.content.isNotBlank() || m.media.isNotEmpty()) put(userMessage(m.content, m.media))
                    }
                    m.role == ChatMessage.Role.USER -> put(userMessage(m.content, m.media))
                    else -> {
                        val role = if (m.role == ChatMessage.Role.USER) "user" else "assistant"
                        put(JSONObject().put("role", role).put("content", m.content))
                    }
                }
            }
        }
        var toolSpecs = toOpenAiTools(tools)

        repeat(maxToolRounds) {
            if (cancelled) return StopNote.NONE
            val round = try {
                stream(history, toolSpecs, conversationId, listener)
            } catch (e: HttpError) {
                if (toolSpecs == null || !looksLikeToolsRejected(e)) throw ChatException(e.message ?: "HTTP ${e.code}")
                // Many local servers (llama.cpp without --jinja, older Ollama models) can't do tool calls.
                toolSpecs = null
                listener.onNotice(TOOLS_UNSUPPORTED)
                stream(history, null, conversationId, listener)
            } ?: return StopNote.NONE

            when (round.finish) {
                "length" -> return StopNote.TRUNCATED
                "content_filter" -> return StopNote.REFUSED
            }
            if (round.calls.isEmpty()) return StopNote.NONE

            history.put(assistantWithCalls(round.text, round.calls))
            val results = ArrayList<ToolResultRecord>()
            for (c in round.calls) {
                val outcome = try {
                    listener.onToolCall(c.name, JSONObject(c.arguments.toString().ifBlank { "{}" }))
                } catch (e: Exception) {
                    ToolOutcome("Invalid tool input (the arguments must be a JSON object): ${e.message}", isError = true)
                }
                history.put(toolMessage(c.id, outcome.text, outcome.isError))
                results.add(ToolResultRecord(c.id, outcome.text, outcome.isError, outcome.media))
            }
            // Tool messages can only hold text, so images (screenshots) follow in a user message.
            toolImages(results.flatMap { it.media })?.let { history.put(it) }
            listener.onToolRound(
                round.text,
                round.calls.map { ToolCallRecord(it.id, it.name, it.arguments.toString().ifBlank { "{}" }) },
                results,
            )
        }
        return StopNote.TOOL_LIMIT
    }

    private fun assistantWithCalls(text: String, calls: List<ToolCall>) = JSONObject().apply {
        put("role", "assistant")
        put("content", if (text.isEmpty()) JSONObject.NULL else text)
        put("tool_calls", JSONArray().apply {
            for (c in calls) {
                put(JSONObject().put("id", c.id).put("type", "function").put(
                    "function", JSONObject().put("name", c.name).put("arguments", c.arguments.toString().ifBlank { "{}" }),
                ))
            }
        })
    }

    /** A user message; with images (or files the model can't read) it becomes a list of parts. */
    private fun userMessage(text: String, media: List<Media>): JSONObject {
        val message = JSONObject().put("role", "user")
        if (media.isEmpty()) return message.put("content", text)
        val notes = ArrayList<String>()
        val images = JSONArray()
        for (m in media) {
            if (vision && m.isImage && m.exists()) images.put(imagePart(m)) else notes.add(m.placeholder())
        }
        val body = (notes + listOf(text)).filter { it.isNotBlank() }.joinToString("\n\n")
        if (images.length() == 0) return message.put("content", body)
        val parts = JSONArray()
        parts.put(JSONObject().put("type", "text").put("text", body.ifBlank { "(see the image)" }))
        for (i in 0 until images.length()) parts.put(images.get(i))
        return message.put("content", parts)
    }

    /** The images that tool calls returned, as a user message after the tool messages; null if none. */
    private fun toolImages(media: List<Media>): JSONObject? {
        val images = media.filter { it.isImage }
        if (images.isEmpty()) return null
        if (!vision) {
            return JSONObject().put("role", "user").put(
                "content",
                "[Andopy: the tool returned ${images.size} image(s), not sent because this model is set up without image input.]",
            )
        }
        val parts = JSONArray().put(JSONObject().put("type", "text").put("text", "[Andopy: the image(s) the tool call above returned.]"))
        for (m in images) if (m.exists()) parts.put(imagePart(m))
        return JSONObject().put("role", "user").put("content", parts)
    }

    private fun imagePart(m: Media) = JSONObject().put("type", "image_url")
        .put("image_url", JSONObject().put("url", "data:${m.mime};base64,${m.base64()}"))

    private fun toolMessage(id: String, text: String, isError: Boolean) =
        JSONObject().put("role", "tool").put("tool_call_id", id).put("content", if (isError) "Error: $text" else text)

    /** Streams one model response. Returns null when cancelled. */
    private fun stream(history: JSONArray, tools: JSONArray?, conversationId: String, listener: TurnListener): Round? {
        val body = JSONObject().apply {
            // llama.cpp ignores the model name; most other servers require one.
            if (model.isNotBlank()) put("model", model)
            put("stream", true)
            put("messages", history)
            if (tools != null) put("tools", tools)
        }

        val conn = open("/chat/completions")
        connection = conn
        val text = StringBuilder()
        val calls = sortedMapOf<Int, ToolCall>()
        var finish = ""
        val thinkSplitter = ThinkTagSplitter(
            onText = { text.append(it); listener.onText(it) },
            onThinking = listener::onThinking,
        )
        try {
            conn.requestMethod = "POST"
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json")
            conn.setRequestProperty("Accept", "text/event-stream")
            if (isOpenCode()) {
                // OpenCode Go/Zen route and cache prompts per conversation using this header.
                conn.setRequestProperty("x-opencode-session", conversationId)
            }
            conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }

            val code = conn.responseCode
            if (code !in 200..299) {
                val raw = readError(conn)
                throw HttpError(code, raw, httpError(code, raw))
            }

            conn.inputStream.bufferedReader(Charsets.UTF_8).useLines { lines ->
                for (line in lines) {
                    if (cancelled) break
                    if (!line.startsWith("data:")) continue
                    val data = line.removePrefix("data:").trim()
                    if (data == "[DONE]") break
                    if (data.isEmpty()) continue
                    val json = JSONObject(data)
                    json.optJSONObject("error")?.let { throw ChatException(it.optString("message", data)) }
                    val choice = json.optJSONArray("choices")?.optJSONObject(0) ?: continue
                    val delta = choice.optJSONObject("delta")
                    if (delta != null) {
                        // llama.cpp and DeepSeek send "reasoning_content"; Ollama and OpenRouter send "reasoning".
                        val reasoning = delta.optStringOrEmpty("reasoning_content").ifEmpty { delta.optStringOrEmpty("reasoning") }
                        if (reasoning.isNotEmpty()) listener.onThinking(reasoning)
                        val content = delta.optStringOrEmpty("content")
                        if (content.isNotEmpty()) thinkSplitter.feed(content)
                        delta.optJSONArray("tool_calls")?.let { arr ->
                            for (i in 0 until arr.length()) {
                                val tc = arr.optJSONObject(i) ?: continue
                                val call = calls.getOrPut(tc.optInt("index", i)) { ToolCall() }
                                tc.optStringOrEmpty("id").takeIf { it.isNotEmpty() }?.let { call.id = it }
                                tc.optJSONObject("function")?.let { f ->
                                    f.optStringOrEmpty("name").takeIf { it.isNotEmpty() }?.let { call.name = it }
                                    call.arguments.append(f.optStringOrEmpty("arguments"))
                                }
                            }
                        }
                    }
                    choice.optStringOrEmpty("finish_reason").takeIf { it.isNotEmpty() }?.let { finish = it }
                }
            }
            thinkSplitter.flush()
        } catch (e: ChatException) {
            throw e
        } catch (e: HttpError) {
            throw e
        } catch (e: IOException) {
            if (cancelled) return null
            throw ChatException("Could not reach $baseUrl (${e.message}). Is the server running?", e)
        } finally {
            conn.disconnect()
            connection = null
        }
        if (cancelled) return null
        val toolCalls = calls.values.filter { it.name.isNotEmpty() }
        toolCalls.forEachIndexed { i, c -> if (c.id.isEmpty()) c.id = "call_$i" }
        return Round(text.toString(), toolCalls, finish)
    }

    /** Lists the model names the server offers, for the settings screen. */
    fun listModels(): List<String> {
        val conn = open("/models")
        try {
            val code = conn.responseCode
            if (code !in 200..299) throw ChatException(httpError(code, readError(conn)))
            val json = JSONObject(conn.inputStream.bufferedReader().readText())
            val data = json.optJSONArray("data") ?: return emptyList()
            return (0 until data.length()).mapNotNull { data.optJSONObject(it)?.optString("id") }.filter { it.isNotBlank() }
        } catch (e: IOException) {
            throw ChatException("Could not reach $baseUrl (${e.message}). Is the server running?", e)
        } finally {
            conn.disconnect()
        }
    }

    override fun cancel() {
        cancelled = true
        connection?.disconnect()
    }

    private fun toOpenAiTools(tools: List<AiTool>): JSONArray? {
        if (tools.isEmpty()) return null
        return JSONArray().apply {
            for (t in tools) {
                put(JSONObject().put("type", "function").put(
                    "function",
                    JSONObject().put("name", t.name).put("description", t.description).put("parameters", t.schema),
                ))
            }
        }
    }

    private fun looksLikeToolsRejected(e: HttpError): Boolean =
        e.code in listOf(400, 404, 422, 500, 501) &&
            listOf("tool", "jinja", "function").any { e.raw.contains(it, ignoreCase = true) }

    private fun open(path: String): HttpURLConnection {
        val conn = URL(baseUrl.trimEnd('/') + path).openConnection() as HttpURLConnection
        conn.connectTimeout = 15_000
        conn.readTimeout = 300_000 // local models on a phone can be slow to start answering
        if (apiKey.isNotBlank()) conn.setRequestProperty("Authorization", "Bearer $apiKey")
        // Identify as Andopy rather than as a generic HTTP library (OpenCode Go requires this).
        conn.setRequestProperty("User-Agent", userAgent)
        return conn
    }

    private fun isOpenCode(): Boolean {
        val host = try {
            URL(baseUrl).host.lowercase()
        } catch (e: Exception) {
            return false
        }
        return host == "opencode.ai" || host.endsWith(".opencode.ai")
    }

    private fun readError(conn: HttpURLConnection): String = try {
        conn.errorStream?.bufferedReader()?.readText().orEmpty()
    } catch (e: IOException) {
        ""
    }

    private fun httpError(code: Int, raw: String): String {
        val message = try {
            JSONObject(raw).optJSONObject("error")?.optString("message")
        } catch (e: Exception) {
            null
        } ?: raw.take(300)
        return when (code) {
            401, 403 -> "The server rejected the API key ($code). $message"
            404 -> "Not found (404). Check the server address and model name. $message"
            else -> "The server returned an error ($code). $message"
        }.trim()
    }

    private fun JSONObject.optStringOrEmpty(key: String): String =
        if (isNull(key)) "" else optString(key, "")

    companion object {
        const val TOOLS_UNSUPPORTED =
            "This server doesn't support tool calls, so the assistant can't edit the file directly. " +
                "(For llama.cpp, start llama-server with --jinja.)"
    }
}

/**
 * Splits `<think>…</think>` sections, which some local models write into the answer text,
 * from the answer itself. Tags may be split across stream chunks.
 */
internal class ThinkTagSplitter(private val onText: (String) -> Unit, private val onThinking: (String) -> Unit) {
    private var inThink = false
    private val pending = StringBuilder()

    fun feed(chunk: String) {
        pending.append(chunk)
        while (true) {
            val tag = if (inThink) "</think>" else "<think>"
            val at = pending.indexOf(tag)
            if (at >= 0) {
                emit(pending.substring(0, at))
                pending.delete(0, at + tag.length)
                inThink = !inThink
                continue
            }
            // Keep a possible partial tag at the end for the next chunk.
            var keep = 0
            for (n in minOf(tag.length - 1, pending.length) downTo 1) {
                if (tag.startsWith(pending.substring(pending.length - n))) {
                    keep = n
                    break
                }
            }
            emit(pending.substring(0, pending.length - keep))
            pending.delete(0, pending.length - keep)
            return
        }
    }

    fun flush() {
        emit(pending.toString())
        pending.clear()
    }

    private fun emit(s: String) {
        if (s.isEmpty()) return
        if (inThink) onThinking(s) else onText(s)
    }
}
