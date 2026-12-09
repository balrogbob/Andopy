package io.github.balrogbob.andopy.ai

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Typeface
import android.os.Handler
import android.os.Looper
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.BackgroundColorSpan
import android.text.style.StyleSpan
import android.text.style.TypefaceSpan
import android.util.TypedValue
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import io.github.balrogbob.andopy.R
import io.github.rosemoe.sora.widget.CodeEditor
import kotlin.concurrent.thread

/**
 * The assistant chat in the editor's right-hand drawer. Answers stream in; code blocks
 * in answers can be inserted at the cursor, replace the whole file, or be copied.
 */
class AssistantPanel(
    private val activity: AppCompatActivity,
    root: View,
    private val editor: CodeEditor,
    private val fileName: () -> String?,
    private val openSettings: () -> Unit,
) {
    private class Entry(val role: ChatMessage.Role, val text: String, val fileContext: String?)

    private val settings = AiSettings(activity)
    private val handler = Handler(Looper.getMainLooper())
    private val subtitle: TextView = root.findViewById(R.id.ai_subtitle)
    private val scroll: ScrollView = root.findViewById(R.id.ai_scroll)
    private val messages: LinearLayout = root.findViewById(R.id.ai_messages)
    private val input: EditText = root.findViewById(R.id.ai_input)
    private val send: ImageButton = root.findViewById(R.id.ai_send)
    private val includeFile: CheckBox = root.findViewById(R.id.ai_include_file)
    private val history = ArrayList<Entry>()
    private var conversationId = java.util.UUID.randomUUID().toString()
    private val userAgent = andopyUserAgent(activity)

    private var backend: ChatBackend? = null
    private var cancelRequested = false
    private val busy get() = backend != null

    init {
        root.findViewById<ImageButton>(R.id.ai_settings).setOnClickListener { openSettings() }
        root.findViewById<ImageButton>(R.id.ai_clear).setOnClickListener { clear() }
        send.setOnClickListener {
            if (busy) cancel() else {
                val text = input.text.toString().trim()
                if (text.isNotEmpty()) {
                    input.text.clear()
                    ask(text)
                }
            }
        }
        includeFile.isChecked = settings.includeFile
        includeFile.setOnCheckedChangeListener { _, checked -> settings.includeFile = checked }

        val actions = root.findViewById<LinearLayout>(R.id.ai_actions)
        for ((label, prompt) in quickActions()) {
            val chip = LayoutInflater.from(activity).inflate(R.layout.item_ai_action, actions, false) as TextView
            chip.text = label
            chip.setOnClickListener { if (!busy) ask(prompt()) }
            actions.addView(chip)
        }
        refreshHeader()
        showWelcome()
    }

    /** Called after the settings dialog closes. */
    fun refreshHeader() {
        subtitle.text = if (settings.isConfigured) settings.describe() else activity.getString(R.string.ai_not_configured)
    }

    /** Sends [prompt] as the user's next message. */
    fun ask(prompt: String, forceIncludeFile: Boolean = false) {
        if (busy) return
        if (!settings.isConfigured) {
            openSettings()
            return
        }
        if (history.isEmpty()) messages.removeAllViews()

        val attach = forceIncludeFile || includeFile.isChecked
        val context = if (attach) fileContext() else null
        history.add(Entry(ChatMessage.Role.USER, prompt, context))
        addUserBubble(prompt, attached = context != null)

        val answerView = addAssistantStreamingView()
        val reply = StringBuilder()
        val request = buildRequest()
        val chat = ChatBackend.create(settings, userAgent)
        val conversation = conversationId
        backend = chat
        cancelRequested = false
        setBusy(true)

        var pendingUpdate = false
        thread(name = "assistant", isDaemon = true) {
            var error: String? = null
            var note = StopNote.NONE
            try {
                note = chat.stream(SYSTEM_PROMPT, request, conversation) { delta ->
                    synchronized(reply) { reply.append(delta) }
                    if (!pendingUpdate) {
                        pendingUpdate = true
                        handler.postDelayed({
                            pendingUpdate = false
                            answerView.text = synchronized(reply) { reply.toString() }
                            scrollToBottom()
                        }, 60)
                    }
                }
            } catch (e: ChatException) {
                error = e.message
            } catch (e: Exception) {
                error = e.toString()
            }
            handler.post {
                val text = synchronized(reply) { reply.toString() }
                finishReply(answerView, text, note, error, cancelled = cancelRequested)
            }
        }
    }

    private fun finishReply(view: TextView, text: String, note: StopNote, error: String?, cancelled: Boolean) {
        backend = null
        setBusy(false)
        val container = view.parent as ViewGroup
        container.removeView(view)
        if (text.isNotEmpty()) {
            history.add(Entry(ChatMessage.Role.ASSISTANT, text, null))
            renderMarkdown(container, text)
        } else if (error == null) {
            // Nothing came back: drop the unanswered question so the next request stays valid.
            if (history.lastOrNull()?.role == ChatMessage.Role.USER) history.removeAt(history.size - 1)
        }
        val notice = when {
            error != null -> activity.getString(R.string.ai_error, error)
            cancelled -> activity.getString(R.string.ai_stopped)
            note == StopNote.REFUSED -> activity.getString(R.string.ai_refused)
            note == StopNote.TRUNCATED -> activity.getString(R.string.ai_truncated)
            else -> null
        }
        if (notice != null) {
            container.addView(noteView(notice, isError = error != null))
            if (error != null && text.isEmpty() && history.lastOrNull()?.role == ChatMessage.Role.USER) {
                history.removeAt(history.size - 1)
            }
        }
        scrollToBottom()
    }

    /** Stops the running reply. The panel stays busy until the request has actually ended. */
    private fun cancel() {
        val b = backend ?: return
        cancelRequested = true
        thread(isDaemon = true) { b.cancel() }
    }

    private fun clear() {
        if (busy) {
            cancel()
            return
        }
        history.clear()
        conversationId = java.util.UUID.randomUUID().toString()
        messages.removeAllViews()
        showWelcome()
    }

    private fun buildRequest(): List<ChatMessage> {
        // Only the newest user message carries the file, so the model always sees the current version
        // without the conversation growing by a full copy of the file each turn.
        val lastUser = history.indexOfLast { it.role == ChatMessage.Role.USER }
        return history.mapIndexed { i, e ->
            val content = if (i == lastUser && e.fileContext != null) e.fileContext + "\n\n" + e.text else e.text
            ChatMessage(e.role, content)
        }
    }

    private fun fileContext(): String? {
        val text = editor.text.toString()
        if (text.isBlank()) return null
        val name = fileName() ?: "untitled.py"
        val cursor = editor.cursor
        val selection = if (cursor.isSelected) text.substring(cursor.left, cursor.right) else null
        val sb = StringBuilder("My current file is `$name`:\n```python\n").append(text)
        if (!text.endsWith("\n")) sb.append('\n')
        sb.append("```")
        if (!selection.isNullOrBlank()) {
            sb.append("\n\nI have this part selected:\n```python\n").append(selection).append("\n```")
        }
        return sb.toString()
    }

    private fun quickActions(): List<Pair<String, () -> String>> = listOf(
        activity.getString(R.string.ai_action_explain) to {
            if (editor.cursor.isSelected) "Explain what the selected code does." else "Explain what this program does, step by step."
        },
        activity.getString(R.string.ai_action_bugs) to { "Find bugs or problems in this code and show how to fix them." },
        activity.getString(R.string.ai_action_improve) to { "Suggest improvements to make this code clearer and more Pythonic. Show the improved version." },
        activity.getString(R.string.ai_action_comments) to { "Add helpful comments and docstrings to this code. Return the complete file." },
        activity.getString(R.string.ai_action_tests) to { "Write tests for this code that I can run as a plain script (no pytest needed)." },
    )

    // ---- Views -------------------------------------------------------------------------------

    private fun setBusy(isBusy: Boolean) {
        send.setImageResource(if (isBusy) R.drawable.ic_stop else R.drawable.ic_send)
        send.contentDescription = activity.getString(if (isBusy) R.string.stop else R.string.send)
    }

    private fun showWelcome() {
        messages.addView(noteView(activity.getString(R.string.ai_welcome), isError = false))
    }

    private fun addUserBubble(text: String, attached: Boolean) {
        val tv = baseText()
        tv.text = if (attached) "$text\n📎 ${fileName() ?: "file"}" else text
        tv.setBackgroundResource(R.drawable.ai_user_bubble)
        tv.layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
            setMargins(dp(40), dp(10), 0, dp(4))
        }
        messages.addView(tv)
        scrollToBottom()
    }

    private fun addAssistantStreamingView(): TextView {
        val container = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
        val tv = baseText()
        tv.text = activity.getString(R.string.ai_thinking)
        container.addView(tv)
        messages.addView(container)
        scrollToBottom()
        return tv
    }

    private fun noteView(text: String, isError: Boolean): TextView = baseText().apply {
        this.text = text
        setTextColor(ContextCompat.getColor(activity, if (isError) R.color.console_error else R.color.console_info))
    }

    private fun baseText(): TextView = TextView(activity).apply {
        setTextIsSelectable(true)
        setTextColor(ContextCompat.getColor(activity, R.color.editor_fg))
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        setPadding(dp(10), dp(6), dp(10), dp(6))
        setLineSpacing(0f, 1.1f)
    }

    /** Minimal Markdown: fenced code blocks become code views; `code` and **bold** are styled. */
    private fun renderMarkdown(container: ViewGroup, text: String) {
        val prose = StringBuilder()
        val code = StringBuilder()
        var inCode = false
        fun flushProse() {
            val s = prose.toString().trim('\n')
            if (s.isNotBlank()) container.addView(baseText().apply { this.text = inlineMarkdown(s) })
            prose.clear()
        }
        for (line in text.lines()) {
            if (line.trimStart().startsWith("```")) {
                if (inCode) {
                    container.addView(codeView(code.toString().trimEnd('\n')))
                    code.clear()
                } else {
                    flushProse()
                }
                inCode = !inCode
            } else if (inCode) {
                code.append(line).append('\n')
            } else {
                prose.append(line).append('\n')
            }
        }
        if (inCode && code.isNotEmpty()) container.addView(codeView(code.toString().trimEnd('\n')))
        flushProse()
    }

    private fun inlineMarkdown(s: String): CharSequence {
        val out = SpannableStringBuilder()
        val codeBg = ContextCompat.getColor(activity, R.color.toolbar_bg)
        var i = 0
        while (i < s.length) {
            when {
                s.startsWith("**", i) && s.indexOf("**", i + 2) > i + 2 -> {
                    val end = s.indexOf("**", i + 2)
                    val start = out.length
                    out.append(s, i + 2, end)
                    out.setSpan(StyleSpan(Typeface.BOLD), start, out.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                    i = end + 2
                }
                s[i] == '`' && s.indexOf('`', i + 1) > i + 1 -> {
                    val end = s.indexOf('`', i + 1)
                    val start = out.length
                    out.append(s, i + 1, end)
                    out.setSpan(TypefaceSpan("monospace"), start, out.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                    out.setSpan(BackgroundColorSpan(codeBg), start, out.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                    i = end + 1
                }
                else -> {
                    out.append(s[i])
                    i++
                }
            }
        }
        return out
    }

    private fun codeView(code: String): View {
        val view = LayoutInflater.from(activity).inflate(R.layout.item_ai_code, messages, false)
        view.findViewById<TextView>(R.id.code_text).text = code
        view.findViewById<HorizontalScrollView>(R.id.code_scroll).isHorizontalScrollBarEnabled = true
        view.findViewById<Button>(R.id.code_insert).setOnClickListener {
            editor.insertText(code, code.length)
            toast(R.string.ai_inserted)
        }
        view.findViewById<Button>(R.id.code_replace).setOnClickListener {
            // Select-all then insert keeps the change undoable.
            editor.selectAll()
            editor.insertText(code + if (code.endsWith("\n")) "" else "\n", code.length)
            toast(R.string.ai_replaced)
        }
        view.findViewById<Button>(R.id.code_copy).setOnClickListener {
            val cm = activity.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText("code", code))
            toast(R.string.copied)
        }
        return view
    }

    private fun scrollToBottom() {
        scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }
    }

    private fun toast(res: Int) = Toast.makeText(activity, res, Toast.LENGTH_SHORT).show()

    private fun dp(v: Int) = (v * activity.resources.displayMetrics.density).toInt()

    companion object {
        private val SYSTEM_PROMPT = """
            You are the coding assistant built into Andopy, a Python IDE running on an Android phone or tablet.
            The user writes Python 3.13 in a small-screen editor and runs it in a text console.

            About the environment:
            - Scripts run with CPython 3.13 (Chaquopy) inside the app. Standard input and output go to a text console, so input() and print() work.
            - There is no desktop GUI: tkinter, turtle and pygame windows are not available. Prefer text-based programs.
            - The user can install packages with the app's pip screen. Pure-Python packages always work; packages with native code work only if an Android build exists (numpy, pandas and pillow do).
            - Files the script opens are relative to the script's own folder.

            How to answer:
            - Be concise; the screen is small. Lead with the answer.
            - Put code in fenced ```python blocks. The app gives each block buttons to insert it at the cursor or to replace the whole file, so when you change the user's file, give the complete updated file in one block unless the change is a small, self-contained snippet.
            - When explaining an error, name the cause first, then the fix.
        """.trimIndent()
    }
}
