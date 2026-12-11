package io.github.balrogbob.andopy.ai

import android.content.DialogInterface
import android.graphics.Typeface
import android.os.Handler
import android.os.Looper
import android.util.TypedValue
import android.widget.HorizontalScrollView
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import io.github.balrogbob.andopy.R
import io.github.rosemoe.sora.event.CreateContextMenuEvent
import io.github.rosemoe.sora.widget.CodeEditor
import io.github.rosemoe.sora.widget.component.EditorTextActionWindow
import io.github.rosemoe.sora.widget.schemes.EditorColorScheme
import org.json.JSONObject
import kotlin.concurrent.thread

/**
 * "Suggest code": asks the assistant's model for the code that belongs at the cursor and shows it
 * for the user to insert. Offered in the editor's long-press bar and its right-click menu.
 */
class CodeSuggester(
    private val activity: AppCompatActivity,
    private val editor: CodeEditor,
    private val fileName: () -> String?,
    private val openSettings: () -> Unit,
) {
    private val settings = AiSettings(activity)
    private val handler = Handler(Looper.getMainLooper())
    private val userAgent = andopyUserAgent(activity)

    /** Adds "Suggest code" to the long-press bar and the right-click menu. */
    fun install() {
        editor.subscribeAlways(CreateContextMenuEvent::class.java) { event ->
            event.menu.add(R.string.ai_suggest_code).setOnMenuItemClickListener {
                suggest()
                true
            }
        }
        // The long-press bar is a row of icon buttons; add ours at the front so it is always visible.
        val window = editor.getComponent(EditorTextActionWindow::class.java)
        val row = ((window.view.getChildAt(0) as? HorizontalScrollView)?.getChildAt(0) as? LinearLayout) ?: return
        val size = (45 * activity.resources.displayMetrics.density).toInt()
        val button = ImageButton(activity).apply {
            setImageResource(R.drawable.ic_suggest)
            contentDescription = activity.getString(R.string.ai_suggest_code)
            tooltipTextCompat(activity.getString(R.string.ai_suggest_code))
            val outValue = TypedValue()
            activity.theme.resolveAttribute(android.R.attr.selectableItemBackground, outValue, true)
            setBackgroundResource(outValue.resourceId)
            setColorFilter(editor.colorScheme.getColor(EditorColorScheme.TEXT_ACTION_WINDOW_ICON_COLOR))
            setOnClickListener {
                window.dismiss()
                suggest()
            }
        }
        row.addView(button, 0, LinearLayout.LayoutParams(size, size))
    }

    /** Suggests code to insert at the cursor (after the selection, if there is one). */
    fun suggest() {
        if (!settings.isConfigured) {
            openSettings()
            return
        }
        val snapshot = editor.text.toString()
        val at = editor.cursor.right.coerceIn(0, snapshot.length)
        val prefix = snapshot.substring(maxOf(0, at - PREFIX_CHARS), at)
        val suffix = snapshot.substring(at, minOf(snapshot.length, at + SUFFIX_CHARS))
        val prompt = buildString {
            append("File `").append(fileName() ?: "untitled.py").append("`")
            if (at - PREFIX_CHARS > 0) append(" (earlier lines left out)")
            append(". Write the code that belongs at <CURSOR>.\n\n")
            append(prefix).append("<CURSOR>").append(suffix)
        }

        val output = TextView(activity).apply {
            typeface = Typeface.MONOSPACE
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            setTextColor(ContextCompat.getColor(activity, R.color.editor_fg))
            setTextIsSelectable(true)
            val pad = (16 * activity.resources.displayMetrics.density).toInt()
            setPadding(pad, pad / 2, pad, pad / 2)
            text = activity.getString(R.string.ai_thinking)
        }
        val scroll = ScrollView(activity).apply {
            addView(HorizontalScrollView(activity).apply { addView(output) })
        }
        val dialog = AlertDialog.Builder(activity)
            .setTitle(R.string.ai_suggest_code)
            .setView(scroll)
            .setPositiveButton(R.string.ai_insert, null)
            .setNeutralButton(R.string.ai_retry_short, null)
            .setNegativeButton(android.R.string.cancel, null)
            .create()

        var backend: ChatBackend? = null
        var suggestion = ""

        fun start() {
            backend?.cancel()
            suggestion = ""
            output.text = activity.getString(R.string.ai_thinking)
            dialog.getButton(DialogInterface.BUTTON_POSITIVE).isEnabled = false
            val chat = ChatBackend.create(settings, userAgent)
            backend = chat
            val reply = StringBuilder()
            var updateScheduled = false
            val listener = object : TurnListener {
                override fun onText(delta: String) {
                    synchronized(reply) {
                        reply.append(delta)
                        if (updateScheduled) return
                        updateScheduled = true
                    }
                    // At most one screen update every 100 ms, however fast the text arrives.
                    handler.postDelayed({
                        val now = synchronized(reply) {
                            updateScheduled = false
                            reply.toString()
                        }
                        if (backend === chat) output.text = now
                    }, 100)
                }

                override fun onThinking(delta: String) {}

                override fun onToolCall(name: String, input: JSONObject) = ToolOutcome("No tools here.", isError = true)
            }
            thread(name = "suggest", isDaemon = true) {
                var error: String? = null
                try {
                    chat.run(SYSTEM_PROMPT, listOf(ChatMessage(ChatMessage.Role.USER, prompt)),
                        java.util.UUID.randomUUID().toString(), emptyList(), listener, quick = true)
                } catch (e: ChatException) {
                    error = e.message
                } catch (e: Exception) {
                    error = e.toString()
                }
                handler.post {
                    if (backend !== chat) return@post
                    backend = null
                    if (error != null) {
                        output.text = activity.getString(R.string.ai_error, error)
                        return@post
                    }
                    suggestion = clean(synchronized(reply) { reply.toString() })
                    output.text = suggestion.ifEmpty { activity.getString(R.string.ai_no_suggestion) }
                    dialog.getButton(DialogInterface.BUTTON_POSITIVE).isEnabled = suggestion.isNotEmpty()
                }
            }
        }

        dialog.setOnShowListener {
            dialog.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener {
                insert(suggestion, snapshot, at)
                dialog.dismiss()
            }
            dialog.getButton(DialogInterface.BUTTON_NEUTRAL).setOnClickListener { start() }
            start()
        }
        dialog.setOnDismissListener {
            val b = backend
            backend = null
            if (b != null) thread(isDaemon = true) { b.cancel() }
        }
        dialog.show()
    }

    private fun insert(text: String, snapshot: String, at: Int) {
        if (text.isEmpty()) return
        val content = editor.text
        if (content.toString() == snapshot) {
            val pos = content.indexer.getCharPosition(at)
            editor.setSelection(pos.line, pos.column)
        } else {
            // The file changed meanwhile: insert at the cursor as it is now.
            Toast.makeText(activity, R.string.ai_suggest_moved, Toast.LENGTH_SHORT).show()
        }
        editor.insertText(text, text.length)
    }

    /** Strips Markdown fences and explanations that models add despite being asked not to. */
    private fun clean(reply: String): String {
        var s = reply
        val fence = Regex("```[a-zA-Z0-9_+-]*\\n([\\s\\S]*?)(\\n```|$)").find(s)
        if (fence != null) s = fence.groupValues[1]
        s = s.replace("<CURSOR>", "")
        return s.trimEnd()
    }

    private fun ImageButton.tooltipTextCompat(text: String) {
        if (android.os.Build.VERSION.SDK_INT >= 26) tooltipText = text
    }

    companion object {
        private const val PREFIX_CHARS = 8000
        private const val SUFFIX_CHARS = 3000

        private val SYSTEM_PROMPT = """
            You are a code completion engine in a Python editor. The user's file is shown with the marker <CURSOR>.
            Reply with only the text to insert at <CURSOR>: no explanation, no Markdown fences, and nothing that is already before or after the cursor.
            The text is inserted exactly as you write it, so continue the current line where it stops, and indent new lines correctly for their position.
            Complete the statement, block or function the user is writing; if a comment just above describes what to write, write that. Keep it short: usually a few lines, never the rest of the file.
        """.trimIndent()
    }
}
