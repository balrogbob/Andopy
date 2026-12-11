package io.github.balrogbob.andopy.ai

import org.json.JSONObject

/** One turn of the conversation, as sent to the model. */
data class ChatMessage(val role: Role, val content: String) {
    enum class Role { USER, ASSISTANT }
}

/** Why a reply ended, when that is worth telling the user. */
enum class StopNote { NONE, TRUNCATED, REFUSED, TOOL_LIMIT }

/** A tool the model may call. [schema] is the JSON Schema of its input object. */
class AiTool(val name: String, val description: String, val schema: JSONObject)

/** What a tool call returned, sent back to the model. */
class ToolOutcome(val text: String, val isError: Boolean = false)

/** Receives a reply as it streams in. Called on the backend's (background) thread, in order. */
interface TurnListener {
    fun onText(delta: String)

    /** The model's visible reasoning (a summary, for Claude). */
    fun onThinking(delta: String)

    /** Runs a tool call and returns its result. Blocks the background thread until done. */
    fun onToolCall(name: String, input: JSONObject): ToolOutcome

    /** Something the user should know about the request, e.g. that tools were turned off. */
    fun onNotice(text: String) {}
}

/** A chat model. [run] blocks the calling (background) thread. */
interface ChatBackend {
    /**
     * Sends the conversation and streams the reply to [listener]. When the model calls one of [tools],
     * the backend runs it through the listener and continues, until the model is done.
     * [conversationId] stays the same for every request of one conversation. [quick] asks for a fast,
     * low-effort answer (code suggestions).
     */
    fun run(
        system: String,
        messages: List<ChatMessage>,
        conversationId: String,
        tools: List<AiTool>,
        listener: TurnListener,
        quick: Boolean = false,
    ): StopNote

    /** Cancels a running [run] from another thread. */
    fun cancel()

    companion object {
        /** Tool rounds allowed in one reply, so a confused model can't loop forever. */
        const val MAX_TOOL_ROUNDS = 16

        fun create(settings: AiSettings, userAgent: String): ChatBackend = when (settings.provider) {
            Provider.ANTHROPIC -> AnthropicBackend(settings.anthropicKey, settings.anthropicModel)
            Provider.OPENAI_COMPATIBLE ->
                OpenAiCompatBackend(settings.openAiBaseUrl, settings.openAiKey, settings.openAiModel, userAgent)
        }
    }
}

/** How Andopy identifies itself to model servers, e.g. "Andopy/0.3.1". */
fun andopyUserAgent(context: android.content.Context): String {
    val version = try {
        context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "0"
    } catch (e: Exception) {
        "0"
    }
    return "Andopy/$version (Android ${android.os.Build.VERSION.RELEASE})"
}

/** An error with a message that can be shown to the user as-is. */
class ChatException(message: String, cause: Throwable? = null) : Exception(message, cause)
