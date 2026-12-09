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
) : ChatBackend {

    @Volatile
    private var connection: HttpURLConnection? = null

    @Volatile
    private var cancelled = false

    override fun stream(system: String, messages: List<ChatMessage>, conversationId: String, onText: (String) -> Unit): StopNote {
        val body = JSONObject().apply {
            // llama.cpp ignores the model name; most other servers require one.
            if (model.isNotBlank()) put("model", model)
            put("stream", true)
            put("messages", JSONArray().apply {
                put(JSONObject().put("role", "system").put("content", system))
                for (m in messages) {
                    val role = if (m.role == ChatMessage.Role.USER) "user" else "assistant"
                    put(JSONObject().put("role", role).put("content", m.content))
                }
            })
        }

        val conn = open("/chat/completions")
        connection = conn
        var stop = StopNote.NONE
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
            if (code !in 200..299) throw ChatException(httpError(conn, code))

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
                    val text = delta?.optString("content", "")?.takeIf { it != "null" }.orEmpty()
                    if (text.isNotEmpty()) onText(text)
                    when (choice.optString("finish_reason")) {
                        "length" -> stop = StopNote.TRUNCATED
                        "content_filter" -> stop = StopNote.REFUSED
                    }
                }
            }
        } catch (e: ChatException) {
            throw e
        } catch (e: IOException) {
            if (cancelled) return StopNote.NONE
            throw ChatException("Could not reach $baseUrl (${e.message}). Is the server running?", e)
        } finally {
            conn.disconnect()
            connection = null
        }
        return stop
    }

    /** Lists the model names the server offers, for the settings screen. */
    fun listModels(): List<String> {
        val conn = open("/models")
        try {
            val code = conn.responseCode
            if (code !in 200..299) throw ChatException(httpError(conn, code))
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

    private fun httpError(conn: HttpURLConnection, code: Int): String {
        val raw = try {
            conn.errorStream?.bufferedReader()?.readText().orEmpty()
        } catch (e: IOException) {
            ""
        }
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
}
