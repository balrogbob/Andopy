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
import com.anthropic.models.beta.messages.BetaBase64ImageSource
import com.anthropic.models.beta.messages.BetaBase64PdfSource
import com.anthropic.models.beta.messages.BetaContentBlockParam
import com.anthropic.models.beta.messages.BetaImageBlockParam
import com.anthropic.models.beta.messages.BetaRequestDocumentBlock
import com.anthropic.models.beta.messages.BetaMessageParam
import com.anthropic.models.beta.messages.BetaOutputConfig
import com.anthropic.models.beta.messages.BetaRawMessageStreamEvent
import com.anthropic.models.beta.messages.BetaStopReason
import com.anthropic.models.beta.messages.BetaThinkingConfigAdaptive
import com.anthropic.models.beta.messages.BetaTool
import com.anthropic.models.beta.messages.BetaToolResultBlockParam
import com.anthropic.models.beta.messages.BetaToolUseBlockParam
import com.anthropic.models.beta.messages.MessageCreateParams
import org.json.JSONArray
import org.json.JSONObject

/**
 * Claude through the Anthropic API, using the user's own API key from the Claude Console.
 */
class AnthropicBackend(
    apiKey: String,
    private val model: String,
    private val maxToolRounds: Int = 25,
) : ChatBackend {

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
            repeat(maxToolRounds) {
                if (cancelled) return StopNote.NONE
                val builder = MessageCreateParams.builder()
                    .model(model)
                    .maxTokens(if (quick) 4000L else 64000L)
                    .system(system)
                for (m in messages) addHistory(builder, m)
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
                val records = ArrayList<ToolCallRecord>()
                val outcomes = ArrayList<ToolResultRecord>()
                val results = calls.map { call ->
                    var inputText = "{}"
                    val outcome = try {
                        @Suppress("UNCHECKED_CAST")
                        val input = JSONObject(call._input().convert(Map::class.java) as Map<String, Any?>)
                        inputText = input.toString()
                        listener.onToolCall(call.name(), input)
                    } catch (e: Exception) {
                        ToolOutcome("Invalid tool input: ${e.message}", isError = true)
                    }
                    records.add(ToolCallRecord(call.id(), call.name(), inputText))
                    outcomes.add(ToolResultRecord(call.id(), outcome.text, outcome.isError, outcome.media))
                    toolResult(call.id(), outcome.text, outcome.isError, outcome.media)
                }
                loop.add(LoopMessage.Results(results))
                val text = message.content().mapNotNull { it.text().orElse(null)?.text() }.joinToString("")
                listener.onToolRound(text, records, outcomes)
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

    /** A saved message, with its tool calls or results, as API content. */
    private fun addHistory(builder: MessageCreateParams.Builder, m: ChatMessage) {
        when (m.role) {
            ChatMessage.Role.USER -> {
                if (m.results.isEmpty() && m.media.isEmpty()) {
                    builder.addUserMessage(m.content)
                } else {
                    // Tool results first, as the API requires, then images and documents, then the text.
                    val blocks = m.results.map { toolResult(it.id, it.content, it.isError, it.media) }.toMutableList()
                    val notes = ArrayList<String>()
                    for (media in m.media) {
                        val block = mediaBlock(media)
                        if (block != null) blocks.add(block) else notes.add(media.placeholder())
                    }
                    val text = (notes + listOf(m.content)).filter { it.isNotBlank() }.joinToString("\n\n")
                    if (text.isNotBlank() || blocks.isEmpty()) blocks.add(BetaContentBlockParam.ofText(text.ifBlank { "(empty)" }))
                    builder.addUserMessageOfContentBlockParams(blocks)
                }
            }
            ChatMessage.Role.ASSISTANT -> {
                if (m.calls.isEmpty()) {
                    builder.addAssistantMessage(m.content.ifBlank { "(no text)" })
                } else {
                    val blocks = ArrayList<BetaContentBlockParam>()
                    if (m.content.isNotBlank()) blocks.add(BetaContentBlockParam.ofText(m.content))
                    for (c in m.calls) {
                        val input = BetaToolUseBlockParam.Input.builder()
                        val obj = runCatching { JSONObject(c.input) }.getOrElse { JSONObject() }
                        for (key in obj.keys()) input.putAdditionalProperty(key, JsonValue.from(toPlain(obj.get(key))))
                        blocks.add(
                            BetaContentBlockParam.ofToolUse(
                                BetaToolUseBlockParam.builder().id(safeId(c.id)).name(c.name).input(input.build()).build(),
                            ),
                        )
                    }
                    builder.addAssistantMessageOfContentBlockParams(blocks)
                }
            }
        }
    }

    private fun toolResult(id: String, text: String, isError: Boolean, media: List<Media> = emptyList()): BetaContentBlockParam {
        val builder = BetaToolResultBlockParam.builder().toolUseId(safeId(id)).isError(isError)
        val images = media.filter { it.isImage && it.exists() }
        if (images.isEmpty()) {
            builder.content(text.ifEmpty { "(empty)" })
        } else {
            // A screenshot goes back inside the tool result, next to its description.
            val blocks = ArrayList<BetaToolResultBlockParam.Content.Block>()
            blocks.add(BetaToolResultBlockParam.Content.Block.ofText(text.ifEmpty { "(image)" }))
            for (image in images) blocks.add(BetaToolResultBlockParam.Content.Block.ofImage(imageSource(image)))
            builder.contentOfBlocks(blocks)
        }
        return BetaContentBlockParam.ofToolResult(builder.build())
    }

    private fun imageSource(media: Media): BetaBase64ImageSource = BetaBase64ImageSource.builder()
        .data(media.base64())
        .mediaType(BetaBase64ImageSource.MediaType.of(media.mime))
        .build()

    /** An image or PDF as a content block, or null when it can't be sent (the caller says so in text). */
    private fun mediaBlock(media: Media): BetaContentBlockParam? = when {
        !media.exists() -> null
        media.isImage -> BetaContentBlockParam.ofImage(BetaImageBlockParam.builder().source(imageSource(media)).build())
        media.isPdf -> BetaContentBlockParam.ofDocument(
            BetaRequestDocumentBlock.builder()
                .source(BetaBase64PdfSource.builder().data(media.base64()).build())
                .title(media.name)
                .build(),
        )
        else -> null
    }

    /** Tool call IDs from another provider may hold characters the API rejects. */
    private fun safeId(id: String) = id.replace(Regex("[^a-zA-Z0-9_-]"), "_").ifEmpty { "call" }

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
