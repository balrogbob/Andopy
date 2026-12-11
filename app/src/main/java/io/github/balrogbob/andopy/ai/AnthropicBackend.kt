package io.github.balrogbob.andopy.ai

import com.anthropic.client.AnthropicClient
import com.anthropic.client.okhttp.AnthropicOkHttpClient
import com.anthropic.core.JsonValue
import com.anthropic.core.http.StreamResponse
import com.anthropic.errors.AnthropicIoException
import com.anthropic.errors.AnthropicServiceException
import com.anthropic.errors.PermissionDeniedException
import com.anthropic.errors.RateLimitException
import com.anthropic.errors.UnauthorizedException
import com.anthropic.helpers.BetaMessageAccumulator
import com.anthropic.models.beta.AnthropicBeta
import com.anthropic.models.beta.messages.BetaContentBlockParam
import com.anthropic.models.beta.messages.BetaMessageParam
import com.anthropic.models.beta.messages.BetaOutputConfig
import com.anthropic.models.beta.messages.BetaRawMessageStreamEvent
import com.anthropic.models.beta.messages.BetaStopReason
import com.anthropic.models.beta.messages.BetaThinkingConfigAdaptive
import com.anthropic.models.beta.messages.BetaTool
import com.anthropic.models.beta.messages.BetaToolResultBlockParam
import com.anthropic.models.beta.messages.MessageCreateParams
import org.json.JSONArray
import org.json.JSONObject

/**
 * Claude through the Anthropic API, using the user's own API key from the Claude Console.
 */
class AnthropicBackend(apiKey: String, private val model: String) : ChatBackend {

    private val client: AnthropicClient = AnthropicOkHttpClient.builder()
        .apiKey(apiKey)
        .build()

    @Volatile
    private var current: StreamResponse<BetaRawMessageStreamEvent>? = null

    @Volatile
    private var cancelled = false

    /** Messages added during this reply's tool loop: the model's turns and our tool results. */
    private sealed class LoopMessage {
        class Assistant(val param: BetaMessageParam) : LoopMessage()
        class Results(val blocks: List<BetaContentBlockParam>) : LoopMessage()
    }

    override fun run(
        system: String,
        messages: List<ChatMessage>,
        conversationId: String,
        tools: List<AiTool>,
        listener: TurnListener,
        quick: Boolean,
    ): StopNote {
        val betaTools = tools.map(::toBetaTool)
        val loop = ArrayList<LoopMessage>()
        try {
            repeat(ChatBackend.MAX_TOOL_ROUNDS) {
                if (cancelled) return StopNote.NONE
                val builder = MessageCreateParams.builder()
                    .model(model)
                    .maxTokens(if (quick) 4000L else 64000L)
                    .system(system)
                for (m in messages) {
                    when (m.role) {
                        ChatMessage.Role.USER -> builder.addUserMessage(m.content)
                        ChatMessage.Role.ASSISTANT -> builder.addAssistantMessage(m.content)
                    }
                }
                for (m in loop) {
                    when (m) {
                        is LoopMessage.Assistant -> builder.addMessage(m.param)
                        is LoopMessage.Results -> builder.addUserMessageOfContentBlockParams(m.blocks)
                    }
                }
                betaTools.forEach { builder.addTool(it) }
                configure(builder, quick)

                val accumulator = BetaMessageAccumulator.create()
                client.beta().messages().createStreaming(builder.build()).use { response ->
                    current = response
                    if (cancelled) return StopNote.NONE
                    response.stream().forEach { event ->
                        accumulator.accumulate(event)
                        event.contentBlockDelta().ifPresent { d ->
                            d.delta().text().ifPresent { if (it.text().isNotEmpty()) listener.onText(it.text()) }
                            d.delta().thinking().ifPresent { if (it.thinking().isNotEmpty()) listener.onThinking(it.thinking()) }
                        }
                    }
                }
                current = null
                if (cancelled) return StopNote.NONE

                val message = accumulator.message()
                when (message.stopReason().orElse(null)) {
                    BetaStopReason.REFUSAL -> return StopNote.REFUSED
                    BetaStopReason.MAX_TOKENS -> return StopNote.TRUNCATED
                    BetaStopReason.TOOL_USE -> Unit
                    else -> return StopNote.NONE
                }

                val calls = message.content().mapNotNull { it.toolUse().orElse(null) }
                if (calls.isEmpty()) return StopNote.NONE
                loop.add(LoopMessage.Assistant(message.toParam()))
                // Every call gets a result, all in one message, even when one fails.
                val results = calls.map { call ->
                    val outcome = try {
                        @Suppress("UNCHECKED_CAST")
                        val input = JSONObject(call._input().convert(Map::class.java) as Map<String, Any?>)
                        listener.onToolCall(call.name(), input)
                    } catch (e: Exception) {
                        ToolOutcome("Invalid tool input: ${e.message}", isError = true)
                    }
                    BetaContentBlockParam.ofToolResult(
                        BetaToolResultBlockParam.builder()
                            .toolUseId(call.id())
                            .content(outcome.text)
                            .isError(outcome.isError)
                            .build(),
                    )
                }
                loop.add(LoopMessage.Results(results))
            }
            return StopNote.TOOL_LIMIT
        } catch (e: UnauthorizedException) {
            throw ChatException("The API key was rejected. Check it in the assistant settings.", e)
        } catch (e: PermissionDeniedException) {
            throw ChatException("This API key is not allowed to use $model.", e)
        } catch (e: RateLimitException) {
            throw ChatException("Rate limit reached. Wait a moment and try again.", e)
        } catch (e: AnthropicServiceException) {
            throw ChatException("The Anthropic API returned an error (${e.statusCode()}): ${e.message}", e)
        } catch (e: AnthropicIoException) {
            if (cancelled) return StopNote.NONE
            throw ChatException("Could not reach the Anthropic API. Check your internet connection.", e)
        } catch (e: RuntimeException) {
            if (cancelled) return StopNote.NONE
            throw e
        } finally {
            current = null
        }
    }

    private fun configure(builder: MessageCreateParams.Builder, quick: Boolean) {
        if (supportsAdaptiveThinking(model)) {
            // Show a readable summary of the model's reasoning; the panel keeps it collapsed.
            builder.thinking(
                BetaThinkingConfigAdaptive.builder().display(BetaThinkingConfigAdaptive.Display.SUMMARIZED).build(),
            )
        }
        if (isCurrentGeneration(model)) {
            // Medium effort keeps answers quick for interactive help; suggestions use low.
            val effort = if (quick) BetaOutputConfig.Effort.LOW else BetaOutputConfig.Effort.MEDIUM
            builder.outputConfig(BetaOutputConfig.builder().effort(effort).build())
        }
        if (supportsServerFallbacks(model)) {
            // If a safety classifier declines a request, let the API retry it on a fallback model.
            builder.fallbacksDefault()
            builder.addBeta(AnthropicBeta.SERVER_SIDE_FALLBACK_2026_07_01)
        }
    }

    override fun cancel() {
        cancelled = true
        try {
            current?.close()
        } catch (e: Exception) {
            // Closing an already-finished stream is harmless.
        }
    }

    private fun toBetaTool(tool: AiTool): BetaTool {
        val properties = BetaTool.InputSchema.Properties.builder()
        val props = tool.schema.optJSONObject("properties") ?: JSONObject()
        for (key in props.keys()) properties.putAdditionalProperty(key, JsonValue.from(toPlain(props.get(key))))
        val required = tool.schema.optJSONArray("required")
        return BetaTool.builder()
            .name(tool.name)
            .description(tool.description)
            .inputSchema(
                BetaTool.InputSchema.builder()
                    .properties(properties.build())
                    .required((0 until (required?.length() ?: 0)).map { required!!.getString(it) })
                    .build(),
            )
            .build()
    }

    /** org.json values to plain maps and lists, which the SDK can serialize. */
    private fun toPlain(value: Any?): Any? = when (value) {
        is JSONObject -> value.keys().asSequence().associateWith { toPlain(value.get(it)) }
        is JSONArray -> (0 until value.length()).map { toPlain(value.get(it)) }
        JSONObject.NULL -> null
        else -> value
    }

    private fun isCurrentGeneration(model: String) =
        listOf("claude-opus-5", "claude-sonnet-5", "claude-haiku-5", "claude-fable-5").any { model.startsWith(it) }

    private fun supportsAdaptiveThinking(model: String) =
        isCurrentGeneration(model) ||
            listOf("claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8", "claude-sonnet-4-6").any { model.startsWith(it) }

    private fun supportsServerFallbacks(model: String) =
        model == "claude-opus-5-5" || model == "claude-opus-5" || model == "claude-sonnet-5-5" ||
            model.startsWith("claude-fable-5")
}
