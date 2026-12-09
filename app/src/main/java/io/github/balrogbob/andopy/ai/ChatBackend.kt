package io.github.balrogbob.andopy.ai

/** One turn of the conversation, as sent to the model. */
data class ChatMessage(val role: Role, val content: String) {
    enum class Role { USER, ASSISTANT }
}

/** Why a reply ended, when that is worth telling the user. */
enum class StopNote { NONE, TRUNCATED, REFUSED }

/** A chat model. [stream] blocks the calling (background) thread and reports text as it arrives. */
interface ChatBackend {
    /** [conversationId] stays the same for every request of one conversation. */
    fun stream(system: String, messages: List<ChatMessage>, conversationId: String, onText: (String) -> Unit): StopNote

    /** Cancels a running [stream] from another thread. */
    fun cancel()

    companion object {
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
