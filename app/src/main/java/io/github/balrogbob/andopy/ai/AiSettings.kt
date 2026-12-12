package io.github.balrogbob.andopy.ai

import android.content.Context
import androidx.core.content.edit

enum class Provider { ANTHROPIC, OPENAI_COMPATIBLE }

/** Assistant configuration. Each provider keeps its own key and model so switching loses nothing. */
class AiSettings(context: Context) {
    private val sp = context.getSharedPreferences("andopy_ai", Context.MODE_PRIVATE)

    var provider: Provider
        get() = runCatching { Provider.valueOf(sp.getString("provider", null) ?: "") }.getOrDefault(Provider.ANTHROPIC)
        set(v) = sp.edit { putString("provider", v.name) }

    var anthropicKey: String
        get() = SecretStore.decrypt(sp.getString("anthropic_key", null))
        set(v) = sp.edit { putString("anthropic_key", SecretStore.encrypt(v.trim())) }

    var anthropicModel: String
        get() = sp.getString("anthropic_model", null)?.takeIf { it.isNotBlank() } ?: DEFAULT_CLAUDE_MODEL
        set(v) = sp.edit { putString("anthropic_model", v.trim()) }

    var openAiBaseUrl: String
        get() = sp.getString("openai_base_url", null)?.takeIf { it.isNotBlank() } ?: Preset.LLAMA_CPP.baseUrl
        set(v) = sp.edit { putString("openai_base_url", v.trim().trimEnd('/')) }

    var openAiKey: String
        get() = SecretStore.decrypt(sp.getString("openai_key", null))
        set(v) = sp.edit { putString("openai_key", SecretStore.encrypt(v.trim())) }

    var openAiModel: String
        get() = sp.getString("openai_model", "") ?: ""
        set(v) = sp.edit { putString("openai_model", v.trim()) }

    /** Whether the OpenAI-compatible model takes images (many local models don't). */
    var openAiVision: Boolean
        get() = sp.getBoolean("openai_vision", false)
        set(v) = sp.edit { putBoolean("openai_vision", v) }

    /** Whether the current model can be sent images (every Claude model can). */
    val canSeeImages: Boolean
        get() = provider == Provider.ANTHROPIC || openAiVision

    var includeFile: Boolean
        get() = sp.getBoolean("include_file", true)
        set(v) = sp.edit { putBoolean("include_file", v) }

    /** How many rounds of tool calls one reply may make before it stops and waits for the user. */
    var maxToolRounds: Int
        get() = sp.getInt("max_tool_rounds", DEFAULT_TOOL_ROUNDS).coerceIn(1, MAX_TOOL_ROUNDS)
        set(v) = sp.edit { putInt("max_tool_rounds", v.coerceIn(1, MAX_TOOL_ROUNDS)) }

    /**
     * Skip every permission question: the assistant may run code, replace and create files anywhere,
     * download and talk to GitHub without asking. Unsafe, and off by default.
     */
    var allowAll: Boolean
        get() = sp.getBoolean("allow_all", false)
        set(v) = sp.edit { putBoolean("allow_all", v) }

    /** Show the model's reasoning as it streams, instead of a collapsed section. */
    var expandThinking: Boolean
        get() = sp.getBoolean("expand_thinking", false)
        set(v) = sp.edit { putBoolean("expand_thinking", v) }

    /** Show each tool call's details (code written, output read) instead of a collapsed line. */
    var expandTools: Boolean
        get() = sp.getBoolean("expand_tools", false)
        set(v) = sp.edit { putBoolean("expand_tools", v) }

    /** The chat that was open last, reopened when the app starts. */
    var lastChatId: String?
        get() = sp.getString("last_chat", null)
        set(v) = sp.edit { putString("last_chat", v) }

    val isConfigured: Boolean
        get() = when (provider) {
            Provider.ANTHROPIC -> anthropicKey.isNotEmpty()
            Provider.OPENAI_COMPATIBLE -> openAiBaseUrl.isNotEmpty()
        }

    /** Short label for the assistant header, e.g. "Claude · claude-opus-5-5". */
    fun describe(): String = when (provider) {
        Provider.ANTHROPIC -> "Claude · $anthropicModel"
        Provider.OPENAI_COMPATIBLE -> (openAiModel.ifBlank { "default model" }) + " · " +
            openAiBaseUrl.removePrefix("https://").removePrefix("http://")
    }

    /** Common OpenAI-compatible servers. */
    enum class Preset(val label: String, val baseUrl: String, val needsKey: Boolean) {
        LLAMA_CPP("llama.cpp server (this device)", "http://127.0.0.1:8080/v1", false),
        OLLAMA("Ollama (this device)", "http://127.0.0.1:11434/v1", false),
        LM_STUDIO("LM Studio (on your network)", "http://192.168.1.2:1234/v1", false),
        OPENAI("OpenAI", "https://api.openai.com/v1", true),
        OPENROUTER("OpenRouter", "https://openrouter.ai/api/v1", true),
        OPENCODE_GO("OpenCode Go", "https://opencode.ai/zen/go/v1", true),
        OPENCODE("OpenCode API", "https://opencode.ai/inference/openai/v1", true),
    }

    companion object {
        const val DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
        const val DEFAULT_TOOL_ROUNDS = 25
        const val MAX_TOOL_ROUNDS = 200
        val CLAUDE_MODELS = listOf("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")
    }
}
