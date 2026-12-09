package io.github.balrogbob.andopy.ai

import com.anthropic.client.AnthropicClient
import com.anthropic.client.okhttp.AnthropicOkHttpClient
import com.anthropic.core.http.StreamResponse
import com.anthropic.errors.AnthropicIoException
import com.anthropic.errors.AnthropicServiceException
import com.anthropic.errors.PermissionDeniedException
import com.anthropic.errors.RateLimitException
import com.anthropic.errors.UnauthorizedException
import com.anthropic.models.beta.AnthropicBeta
import com.anthropic.models.beta.messages.BetaOutputConfig
import com.anthropic.models.beta.messages.BetaRawMessageStreamEvent
import com.anthropic.models.beta.messages.BetaStopReason
import com.anthropic.models.beta.messages.MessageCreateParams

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

    override fun stream(system: String, messages: List<ChatMessage>, conversationId: String, onText: (String) -> Unit): StopNote {
        val builder = MessageCreateParams.builder()
            .model(model)
            .maxTokens(64000L)
            .system(system)
        for (m in messages) {
            when (m.role) {
                ChatMessage.Role.USER -> builder.addUserMessage(m.content)
                ChatMessage.Role.ASSISTANT -> builder.addAssistantMessage(m.content)
            }
        }
        if (isCurrentGeneration(model)) {
            // Medium effort keeps answers quick for interactive help.
            builder.outputConfig(BetaOutputConfig.builder().effort(BetaOutputConfig.Effort.MEDIUM).build())
        }
        if (supportsServerFallbacks(model)) {
            // If a safety classifier declines a request, let the API retry it on a fallback model.
            builder.fallbacksDefault()
            builder.addBeta(AnthropicBeta.SERVER_SIDE_FALLBACK_2026_07_01)
        }

        var stop = StopNote.NONE
        try {
            client.beta().messages().createStreaming(builder.build()).use { response ->
                current = response
                if (cancelled) return StopNote.NONE
                response.stream().forEach { event ->
                    event.contentBlockDelta().ifPresent { delta ->
                        delta.delta().text().ifPresent { onText(it.text()) }
                    }
                    event.messageDelta().ifPresent { md ->
                        md.delta().stopReason().ifPresent { reason ->
                            stop = when (reason) {
                                BetaStopReason.REFUSAL -> StopNote.REFUSED
                                BetaStopReason.MAX_TOKENS -> StopNote.TRUNCATED
                                else -> stop
                            }
                        }
                    }
                }
            }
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
        return stop
    }

    override fun cancel() {
        cancelled = true
        try {
            current?.close()
        } catch (e: Exception) {
            // Closing an already-finished stream is harmless.
        }
    }

    private fun isCurrentGeneration(model: String) =
        listOf("claude-opus-5", "claude-sonnet-5", "claude-haiku-5", "claude-fable-5").any { model.startsWith(it) }

    private fun supportsServerFallbacks(model: String) =
        model == "claude-opus-5-5" || model == "claude-opus-5" || model == "claude-sonnet-5-5" ||
            model.startsWith("claude-fable-5")
}
