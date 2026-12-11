package io.github.balrogbob.andopy.ai

import org.json.JSONObject

/**
 * One message of the conversation, as sent to the model. An assistant message may carry the tool
 * [calls] it made; the user message after it then carries their [results]. Replaying both lets the
 * model see what it already did in earlier replies (files read, edits made, program output).
 */
data class ChatMessage(
    val role: Role,
    val content: String,
    val calls: List<ToolCallRecord> = emptyList(),
    val results: List<ToolResultRecord> = emptyList(),
    /** Images and documents sent with a user message (see [Media]). */
    val media: List<Media> = emptyList(),
) {
    enum class Role { USER, ASSISTANT }
}

/**
 * An image or PDF given to the model, kept as a file in the app's storage (see [MediaStore]) so a saved
 * chat can send it again. [name] is what the user (or the tool) called it.
 */
data class Media(val path: String, val mime: String, val name: String) {
    val isImage get() = mime.startsWith("image/")
    val isPdf get() = mime == "application/pdf"

    fun base64(): String = android.util.Base64.encodeToString(java.io.File(path).readBytes(), android.util.Base64.NO_WRAP)

    fun exists() = java.io.File(path).isFile

    /** What a model that can't take this media is told instead. */
    fun placeholder(): String = when {
        !exists() -> "[$name: no longer available]"
        isImage -> "[Image $name: not sent, because this model is set up without image input. " +
            "The user can turn on \"Model can see images\" in the assistant settings.]"
        else -> "[$name: this model can't read PDF files directly.]"
    }
}

/** A tool call the model made: [input] is its JSON object of arguments, as text. */
data class ToolCallRecord(val id: String, val name: String, val input: String)

/** What a tool call returned, matched to the call by [id]. */
data class ToolResultRecord(
    val id: String,
    val content: String,
    val isError: Boolean,
    /** Images the tool returned (a screenshot). */
    val media: List<Media> = emptyList(),
)

/** Why a reply ended, when that is worth telling the user. */
enum class StopNote { NONE, TRUNCATED, REFUSED, TOOL_LIMIT }

/** A tool the model may call. [schema] is the JSON Schema of its input object. */
class AiTool(val name: String, val description: String, val schema: JSONObject)

/** What a tool call returned, sent back to the model. */
class ToolOutcome(val text: String, val isError: Boolean = false, val media: List<Media> = emptyList())

/** Receives a reply as it streams in. Called on the backend's (background) thread, in order. */
interface TurnListener {
    fun onText(delta: String)

    /** The model's visible reasoning (a summary, for Claude). */
    fun onThinking(delta: String)

    /** Runs a tool call and returns its result. Blocks the background thread until done. */
    fun onToolCall(name: String, input: JSONObject): ToolOutcome

    /** Something the user should know about the request, e.g. that tools were turned off. */
    fun onNotice(text: String) {}

    /**
     * One finished round of the reply: the text the model wrote, the tools it called and what they
     * returned. Lets the app keep the whole exchange for later requests.
     */
    fun onToolRound(text: String, calls: List<ToolCallRecord>, results: List<ToolResultRecord>) {}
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
        /** [AiSettings.maxToolRounds] limits tool rounds per reply, so a confused model can't loop forever. */
        fun create(settings: AiSettings, userAgent: String): ChatBackend = when (settings.provider) {
            Provider.ANTHROPIC -> AnthropicBackend(settings.anthropicKey, settings.anthropicModel, settings.maxToolRounds)
            Provider.OPENAI_COMPATIBLE -> OpenAiCompatBackend(
                settings.openAiBaseUrl, settings.openAiKey, settings.openAiModel, userAgent, settings.maxToolRounds,
                vision = settings.openAiVision,
            )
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
