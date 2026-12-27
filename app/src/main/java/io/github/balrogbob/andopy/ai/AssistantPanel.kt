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
import android.text.style.ForegroundColorSpan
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
import org.json.JSONObject
import kotlin.concurrent.thread

/**
 * The assistant chat in the editor's right-hand drawer. Answers stream in. The assistant can read
 * and edit the open file with tools; its reasoning and tool calls show as collapsed sections the
 * user can expand. Code blocks in answers can be inserted at the cursor, replace the file, or be copied.
 */
class AssistantPanel(
    private val activity: AppCompatActivity,
    root: View,
    private val editor: CodeEditor,
    private val fileName: () -> String?,
    private val openSettings: () -> Unit,
    /** The open file, when it's a file in storage. */
    private val currentFile: () -> java.io.File? = { null },
    /** Starts the open file or a scratch script in the console (main thread); returns why it couldn't, or null. */
    private val runFile: (ProjectTools.RunRequest) -> String? = { "Running isn't available here." },
    /** Saves the open file if it has unsaved changes (main thread). */
    private val saveFile: () -> Unit = {},
) {
    /** One message. [fileContext] is sent with the newest question only and is not saved. */
    private class Entry(
        val role: ChatMessage.Role,
        val text: String,
        var fileContext: String?,
        val tools: List<String> = emptyList(),
        /** An answer's tool rounds, replayed in full so the model knows what it already did. */
        val steps: List<ChatStore.Step> = emptyList(),
        /** The answer's text after its last tool round. */
        val tail: String = "",
        /** Why the answer ended early: "tool_limit", "stopped", "error" or "truncated". */
        val stop: String? = null,
        /** Files attached to a question. */
        val attachments: List<Attachment> = emptyList(),
    ) {
        /** The text as the model sees it, for answers saved before tool rounds were kept: it names the tools used. */
        fun requestText(): String {
            if (tools.isEmpty()) return text
            val used = "[Andopy: tool calls in this answer: ${tools.joinToString("; ")}]"
            return if (text.isEmpty()) used else "$text\n\n$used"
        }

        /** The answer as messages: each tool round (calls, then results), then its closing text. */
        fun requestMessages(): List<ChatMessage> {
            if (steps.isEmpty()) return listOf(ChatMessage(role, requestText()))
            val out = ArrayList<ChatMessage>()
            for (step in steps) {
                out.add(ChatMessage(ChatMessage.Role.ASSISTANT, step.text, calls = step.calls))
                out.add(ChatMessage(ChatMessage.Role.USER, "", results = step.results))
            }
            // Always end on the assistant's side, so the next question starts a new turn.
            val ending = when (stop) {
                "tool_limit" -> "[Andopy: this reply was stopped here because it reached the limit of tool-call rounds per reply. " +
                    "Everything above was done. If the user says continue, pick up from here without redoing it.]"
                "stopped" -> "[Andopy: the user stopped this reply here. Everything above was done.]"
                "error" -> "[Andopy: an error interrupted this reply here. Everything above was done.]"
                "truncated" -> "[Andopy: this reply was cut off by the output length limit.]"
                else -> null
            }
            val closing = listOfNotNull(tail.trim().ifEmpty { null }, ending).joinToString("\n\n").ifEmpty { "(Done.)" }
            out.add(ChatMessage(ChatMessage.Role.ASSISTANT, closing))
            return out
        }
    }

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
    private val editorTools = EditorTools(editor, fileName)
    private val skillsDialog = SkillsDialog(activity)
    private val projectTools = ProjectTools(
        activity, currentFile, runFile, ::askPermission,
        askAlways = { kind, title, message -> askPermission(kind, title, message, evenIfAllowAll = true) },
    ) { cancelRequested }
    private val gitTools = GitTools(activity, currentFile, saveFile, ::askPermission)

    /** Files attached to the message being written, shown as chips above the input. */
    private val pending = ArrayList<Attachment>()
    private val attachmentRow: LinearLayout = root.findViewById(R.id.ai_attachments)
    private val attachmentScroll: View = root.findViewById(R.id.ai_attachments_scroll)
    private var importing = 0
    private val attachLauncher = activity.registerForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.OpenMultipleDocuments(),
    ) { uris -> if (uris.isNotEmpty()) importAttachments(uris) }

    /** What the user allowed for the rest of this chat ("Allow for this chat"). */
    private val grants = java.util.Collections.synchronizedSet(HashSet<String>())
    private val store = ChatStore(activity)
    private var chatTitle: String? = null
    private var chatCreated = 0L

    private var backend: ChatBackend? = null
    private var cancelRequested = false
    private val busy get() = backend != null

    /** The newest assistant turn, which Regenerate replaces. */
    private var lastTurn: TurnView? = null

    /** A question whose reply failed, kept so Retry can send it again. */
    private var failedQuestion: Entry? = null

    init {
        root.findViewById<ImageButton>(R.id.ai_settings).setOnClickListener { openSettings() }
        root.findViewById<ImageButton>(R.id.ai_clear).setOnClickListener { clear() }
        root.findViewById<ImageButton>(R.id.ai_history).setOnClickListener { showConversations() }
        root.findViewById<ImageButton>(R.id.ai_skills).setOnClickListener { skillsDialog.show() }
        send.setOnClickListener {
            if (busy) cancel() else if (importing > 0) {
                toast(R.string.ai_attach_wait)
            } else {
                val text = input.text.toString().trim()
                if (text.isNotEmpty() || pending.isNotEmpty()) {
                    if (!settings.isConfigured) {
                        openSettings()
                        return@setOnClickListener
                    }
                    val files = pending.toList()
                    input.text.clear()
                    pending.clear()
                    showPending()
                    ask(text, attachments = files)
                }
            }
        }
        root.findViewById<ImageButton>(R.id.ai_attach).setOnClickListener {
            try {
                attachLauncher.launch(arrayOf("*/*"))
            } catch (e: android.content.ActivityNotFoundException) {
                toast(R.string.no_file_picker)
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
        // Reopen the chat that was open last, so a crash or an update loses nothing.
        val last = settings.lastChatId
        if (last == null || !openChat(last)) showWelcome()
    }

    /** Called after the settings dialog closes. */
    fun refreshHeader() {
        subtitle.text = when {
            !settings.isConfigured -> activity.getString(R.string.ai_not_configured)
            settings.allowAll -> "⚠ " + activity.getString(R.string.ai_allow_all_on) + " · " + settings.describe()
            else -> settings.describe()
        }
    }

    /** Sends [prompt] as the user's next message. */
    fun ask(prompt: String, forceIncludeFile: Boolean = false, attachments: List<Attachment> = emptyList()) {
        if (busy) return
        if (!settings.isConfigured) {
            openSettings()
            return
        }
        if (history.isEmpty() && failedQuestion == null) messages.removeAllViews()
        lastTurn?.hideRegenerate()
        failedQuestion = null

        val attach = forceIncludeFile || includeFile.isChecked
        val context = if (attach) fileContext() else null
        history.add(Entry(ChatMessage.Role.USER, prompt, context, attachments = attachments))
        addUserBubble(prompt, attached = context != null, attachments = attachments)
        persist()
        startReply()
    }

    /** Replaces the last answer with a new one, or retries a question whose answer failed. */
    private fun regenerate() {
        if (busy) return
        val turn = lastTurn ?: return
        val question = failedQuestion ?: run {
            if (history.lastOrNull()?.role != ChatMessage.Role.ASSISTANT) return
            history.removeAt(history.size - 1)
            history.removeAt(history.size - 1)
        }
        failedQuestion = null
        // The file may have changed since (for example by the last answer's edits): send it as it is now.
        if (question.fileContext != null) question.fileContext = fileContext()
        history.add(question)
        messages.removeView(turn.root)
        lastTurn = null
        startReply()
    }

    private fun startReply() {
        val turn = TurnView()
        messages.addView(turn.root)
        lastTurn = turn
        scrollToBottom()

        val request = buildRequest()
        val seesImages = settings.canSeeImages
        val chat = ChatBackend.create(settings, userAgent)
        val conversation = conversationId
        backend = chat
        cancelRequested = false
        setBusy(true)

        // Deltas are queued and applied in batches: one main-thread update per token makes long answers crawl.
        // The rounds of tool calls, kept for later requests; tail is the text since the last round.
        val steps = java.util.Collections.synchronizedList(ArrayList<ChatStore.Step>())
        val tail = StringBuffer()
        val listener = object : TurnListener {
            override fun onText(delta: String) {
                tail.append(delta)
                turn.queue(Kind.TEXT, delta)
            }

            override fun onToolRound(text: String, calls: List<ToolCallRecord>, results: List<ToolResultRecord>) {
                steps.add(ChatStore.Step(text, calls, results))
                tail.setLength(0)
            }

            override fun onThinking(delta: String) = turn.queue(Kind.THINKING, delta)

            override fun onToolCall(name: String, input: JSONObject): ToolOutcome {
                if (cancelRequested) return ToolOutcome("Stopped by the user.", isError = true)
                val result = when (name) {
                    Skills.TOOL_NAME -> readSkill(input)
                    Skills.WRITE_TOOL_NAME -> writeSkill(input)
                    in ProjectTools.NAMES -> projectTools.call(name, input)
                    in GitTools.NAMES -> gitTools.call(name, input)
                    "read_file" -> projectTools.readOther(input) ?: editorTools.call(name, input)
                    "edit_file", "insert_text" -> projectTools.editOther(name, input) ?: editorTools.call(name, input)
                    else -> editorTools.call(name, input)
                }
                turn.queue(Kind.TOOL, result)
                return result.outcome
            }

            override fun onNotice(text: String) = turn.queue(Kind.NOTICE, text)
        }

        thread(name = "assistant", isDaemon = true) {
            var error: String? = null
            var note = StopNote.NONE
            try {
                // The user's skills can change between requests, so they're read each time (off the main thread).
                val skills = Skills.all(activity)
                // Screenshots are only offered to models that can see them.
                val project = projectTools.tools.filter { it.name != ProjectTools.SCREENSHOT || seesImages }
                note = chat.run(systemPrompt(skills), request, conversation, editorTools.tools + project + gitTools.tools + Skills.tools(skills), listener)
            } catch (e: ChatException) {
                error = e.message
            } catch (e: Exception) {
                error = e.toString()
            }
            val cancelled = cancelRequested
            handler.post { finishReply(turn, note, error, cancelled, steps.toList(), tail.toString()) }
        }
    }

    private fun finishReply(
        turn: TurnView,
        note: StopNote,
        error: String?,
        cancelled: Boolean,
        steps: List<ChatStore.Step>,
        tail: String,
    ) {
        backend = null
        setBusy(false)
        turn.finish()
        val said = turn.said()
        val tools = turn.tools()
        val answered = said.isNotEmpty() || tools.isNotEmpty() || steps.isNotEmpty()
        val stop = when {
            error != null -> "error"
            cancelled -> "stopped"
            note == StopNote.TOOL_LIMIT -> "tool_limit"
            note == StopNote.TRUNCATED -> "truncated"
            else -> null
        }
        if (answered) {
            history.add(Entry(ChatMessage.Role.ASSISTANT, said, null, tools, steps, tail, stop))
        } else if (history.lastOrNull()?.role == ChatMessage.Role.USER) {
            // Nothing came back: take the question out so the next request stays valid, but keep it for Retry.
            failedQuestion = history.removeAt(history.size - 1)
        }
        val notice = when {
            error != null -> activity.getString(R.string.ai_error, error)
            cancelled -> activity.getString(R.string.ai_stopped)
            note == StopNote.REFUSED -> activity.getString(R.string.ai_refused)
            note == StopNote.TRUNCATED -> activity.getString(R.string.ai_truncated)
            note == StopNote.TOOL_LIMIT -> activity.getString(R.string.ai_tool_limit, settings.maxToolRounds)
            !answered -> activity.getString(R.string.ai_empty)
            else -> null
        }
        if (notice != null) turn.notice(notice, isError = error != null)
        turn.showRegenerate(retry = failedQuestion != null)
        scrollToBottom()
        persist()
        if (answered && chatTitle == null) nameChat()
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
        resetChat()
        settings.lastChatId = null
        showWelcome()
    }

    private fun resetChat() {
        history.clear()
        failedQuestion = null
        lastTurn = null
        conversationId = java.util.UUID.randomUUID().toString()
        grants.clear()
        chatTitle = null
        chatCreated = 0L
        messages.removeAllViews()
    }

    // ---- Saved chats ---------------------------------------------------------------------------

    /** Saves the open chat, including a question still waiting for (or without) an answer. */
    private fun persist() {
        val saved = history.map { ChatStore.Message(it.role, it.text, it.tools, it.steps, it.tail, it.stop, it.attachments) } +
            listOfNotNull(failedQuestion?.let { ChatStore.Message(it.role, it.text, attachments = it.attachments) })
        if (saved.isEmpty()) return
        val now = System.currentTimeMillis()
        if (chatCreated == 0L) chatCreated = now
        try {
            store.save(ChatStore.Chat(conversationId, chatTitle, chatCreated, now, saved))
            settings.lastChatId = conversationId
        } catch (e: Exception) {
            Toast.makeText(activity, activity.getString(R.string.ai_save_failed, e.message), Toast.LENGTH_SHORT).show()
        }
    }

    /** Shows a saved chat. Returns false if it can't be read. */
    private fun openChat(id: String): Boolean {
        if (busy) return false
        val chat = store.load(id) ?: return false
        resetChat()
        conversationId = chat.id
        grants.clear()
        chatTitle = chat.title
        chatCreated = chat.created
        for (m in chat.messages) {
            when (m.role) {
                ChatMessage.Role.USER -> {
                    history.add(Entry(m.role, m.text, null, attachments = m.attachments))
                    addUserBubble(m.text, attached = false, attachments = m.attachments)
                }
                ChatMessage.Role.ASSISTANT -> {
                    history.add(Entry(m.role, m.text, null, m.tools, m.steps, m.tail, m.stop))
                    val turn = TurnView()
                    turn.showSaved(m.text, m.tools, m.steps.flatMap { st -> st.results.flatMap { it.media } })
                    messages.addView(turn.root)
                    lastTurn = turn
                }
            }
        }
        if (history.lastOrNull()?.role == ChatMessage.Role.USER) {
            // The app stopped before this question was answered: offer to send it again.
            failedQuestion = history.removeAt(history.size - 1)
            val turn = TurnView()
            turn.showSaved("", emptyList(), emptyList())
            turn.notice(activity.getString(R.string.ai_unanswered), isError = false)
            messages.addView(turn.root)
            lastTurn = turn
        }
        lastTurn?.showRegenerate(retry = failedQuestion != null)
        settings.lastChatId = chat.id
        scrollToBottom()
        return true
    }

    private fun showConversations() {
        val chats = store.list()
        if (chats.isEmpty()) {
            toast(R.string.ai_no_chats)
            return
        }
        val format = java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.MEDIUM, java.text.DateFormat.SHORT)
        val adapter = object : android.widget.ArrayAdapter<ChatStore.Summary>(
            activity, android.R.layout.simple_list_item_2, android.R.id.text1, chats,
        ) {
            override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
                val view = super.getView(position, convertView, parent)
                val chat = chats[position]
                val open = chat.id == conversationId
                view.findViewById<TextView>(android.R.id.text1).text = if (open) "● " + chat.title else chat.title
                view.findViewById<TextView>(android.R.id.text2).text = activity.getString(
                    R.string.ai_chat_details, format.format(java.util.Date(chat.updated)), chat.count,
                )
                return view
            }
        }
        val dialog = androidx.appcompat.app.AlertDialog.Builder(activity)
            .setTitle(R.string.ai_conversations)
            .setAdapter(adapter) { _, which ->
                if (busy) toast(R.string.ai_busy) else if (!openChat(chats[which].id)) toast(R.string.ai_open_failed)
            }
            .setPositiveButton(R.string.ai_new_chat) { _, _ -> clear() }
            .setNegativeButton(R.string.close, null)
            .create()
        dialog.show()
        dialog.listView?.setOnItemLongClickListener { _, _, position, _ ->
            dialog.dismiss()
            chatOptions(chats[position])
            true
        }
    }

    private fun chatOptions(chat: ChatStore.Summary) {
        androidx.appcompat.app.AlertDialog.Builder(activity)
            .setTitle(chat.title)
            .setItems(arrayOf(activity.getString(R.string.rename), activity.getString(R.string.delete))) { _, which ->
                if (which == 0) renameChat(chat) else deleteChat(chat)
            }
            .show()
    }

    private fun renameChat(chat: ChatStore.Summary) {
        val field = EditText(activity).apply {
            setText(chat.title)
            setSingleLine(true)
            selectAll()
        }
        val box = android.widget.FrameLayout(activity).apply {
            setPadding(dp(20), dp(8), dp(20), 0)
            addView(field)
        }
        androidx.appcompat.app.AlertDialog.Builder(activity)
            .setTitle(R.string.rename)
            .setView(box)
            .setPositiveButton(android.R.string.ok) { _, _ ->
                val title = field.text.toString().trim()
                if (title.isNotEmpty()) setChatTitle(chat.id, title)
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun deleteChat(chat: ChatStore.Summary) {
        androidx.appcompat.app.AlertDialog.Builder(activity)
            .setMessage(activity.getString(R.string.ai_delete_chat, chat.title))
            .setPositiveButton(R.string.delete) { _, _ ->
                if (chat.id == conversationId && busy) {
                    toast(R.string.ai_busy)
                    return@setPositiveButton
                }
                store.delete(chat.id)
                if (chat.id == conversationId) clear()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun setChatTitle(id: String, title: String) {
        if (id == conversationId) {
            chatTitle = title
            persist()
        } else {
            store.rename(id, title)
        }
    }

    /** Asks the model for a short title, from the first question and answer, in the background. */
    private fun nameChat() {
        val question = history.firstOrNull { it.role == ChatMessage.Role.USER }?.text ?: return
        val answer = history.firstOrNull { it.role == ChatMessage.Role.ASSISTANT }?.requestText() ?: ""
        val id = conversationId
        val prompt = "Write a short title (2 to 6 words) for a conversation that starts like this. " +
            "Reply with only the title.\n\nUser: " + question.take(1500) + "\n\nAssistant: " + answer.take(1500)
        val chat = ChatBackend.create(settings, userAgent)
        thread(name = "chat-title", isDaemon = true) {
            val reply = StringBuilder()
            val listener = object : TurnListener {
                override fun onText(delta: String) {
                    reply.append(delta)
                }

                override fun onThinking(delta: String) {}

                override fun onToolCall(name: String, input: JSONObject) = ToolOutcome("No tools here.", isError = true)
            }
            try {
                chat.run(TITLE_PROMPT, listOf(ChatMessage(ChatMessage.Role.USER, prompt)), id, emptyList(), listener, quick = true)
            } catch (e: Exception) {
                return@thread // keep the title taken from the question
            }
            val title = reply.toString().lineSequence().map { it.trim() }.firstOrNull { it.isNotEmpty() }
                ?.trim('"', '\'', '*', '#', '`', ' ', '.')
                ?.removePrefix("Title:")?.trim()
                ?.take(60)
            if (!title.isNullOrBlank()) {
                handler.post {
                    // Only if nobody named the chat meanwhile.
                    if (id == conversationId) {
                        if (chatTitle == null) setChatTitle(id, title)
                    } else if (store.load(id)?.title == null) {
                        store.rename(id, title)
                    }
                }
            }
        }
    }

    private fun buildRequest(): List<ChatMessage> {
        // Only the newest user message carries the file, so the model always sees the current version
        // without the conversation growing by a full copy of the file each turn.
        val lastUser = history.indexOfLast { it.role == ChatMessage.Role.USER }
        return history.flatMapIndexed { i, e ->
            if (e.role == ChatMessage.Role.ASSISTANT) {
                e.requestMessages()
            } else {
                val parts = listOfNotNull(
                    attachmentText(e.attachments),
                    if (i == lastUser) e.fileContext else null,
                    e.text.ifBlank { null },
                )
                val media = e.attachments.filter { it.kind == Attachment.Kind.IMAGE || it.kind == Attachment.Kind.PDF }
                    .map { it.toMedia() }
                listOf(ChatMessage(e.role, parts.joinToString("\n\n").ifEmpty { "(see the attachment)" }, media = media))
            }
        }
    }

    /** Attached text files written into the message, and where other attached files were saved. */
    private fun attachmentText(attachments: List<Attachment>): String? {
        val out = ArrayList<String>()
        for (a in attachments) {
            when (a.kind) {
                Attachment.Kind.TEXT -> {
                    val body = runCatching { java.io.File(a.path).readText() }.getOrNull()
                    out.add(
                        if (body == null) "[Attached file `${a.name}`: no longer available]"
                        else "Attached file `${a.name}`:\n```${fenceLanguage(a.name)}\n${body.trimEnd()}\n```",
                    )
                }
                Attachment.Kind.FILE -> out.add(
                    "[Attached file `${a.name}` (${MediaStore.describeSize(a.size)}, ${a.mime}): saved at ${a.path} " +
                        "so programs can open it.]",
                )
                else -> {}
            }
        }
        return if (out.isEmpty()) null else out.joinToString("\n\n")
    }

    private fun fenceLanguage(name: String) = when (name.substringAfterLast('.', "").lowercase()) {
        "py", "pyw" -> "python"
        "json" -> "json"
        "md" -> "markdown"
        "csv" -> "csv"
        "html", "htm" -> "html"
        "xml" -> "xml"
        "toml" -> "toml"
        "yaml", "yml" -> "yaml"
        else -> ""
    }

    private fun importAttachments(uris: List<android.net.Uri>) {
        importing++
        thread(name = "attach", isDaemon = true) {
            val added = ArrayList<Attachment>()
            val errors = ArrayList<String>()
            for (uri in uris) {
                try {
                    added.add(MediaStore.import(activity, uri))
                } catch (e: Exception) {
                    errors.add(activity.getString(R.string.ai_attach_failed, uri.lastPathSegment ?: "file", e.message ?: e.toString()))
                }
            }
            handler.post {
                importing--
                pending.addAll(added)
                showPending()
                errors.firstOrNull()?.let { Toast.makeText(activity, it, Toast.LENGTH_LONG).show() }
                if (added.any { it.kind == Attachment.Kind.IMAGE } && !settings.canSeeImages) {
                    Toast.makeText(activity, R.string.ai_attach_no_vision, Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    /** The chips of files waiting to be sent; tapping one removes it. */
    private fun showPending() {
        attachmentRow.removeAllViews()
        attachmentScroll.visibility = if (pending.isEmpty()) View.GONE else View.VISIBLE
        for (a in pending.toList()) {
            val chip = LayoutInflater.from(activity).inflate(R.layout.item_ai_action, attachmentRow, false) as TextView
            chip.text = a.label() + "  ✕"
            chip.contentDescription = activity.getString(R.string.ai_attach_remove, a.name)
            chip.setOnClickListener {
                pending.remove(a)
                // Not sent: its copy in the app's storage isn't needed.
                MediaStore.deleteAll(activity, listOf(a.path))
                showPending()
            }
            attachmentRow.addView(chip)
        }
    }

    /** A row of small previews of [images]; tapping one shows it full size. */
    private fun thumbnails(images: List<Media>): View? {
        val shown = images.filter { it.isImage && it.exists() }
        if (shown.isEmpty()) return null
        val row = LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(10), dp(2), dp(10), dp(6))
        }
        for (m in shown) {
            val bitmap = decodeSampled(m.path, dp(THUMB_DP)) ?: continue
            row.addView(android.widget.ImageView(activity).apply {
                setImageBitmap(bitmap)
                adjustViewBounds = true
                maxHeight = dp(THUMB_DP)
                contentDescription = m.name
                layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(THUMB_DP)).apply {
                    marginEnd = dp(6)
                }
                setOnClickListener { showImage(m) }
            })
        }
        return if (row.childCount == 0) null else HorizontalScrollView(activity).apply { addView(row) }
    }

    private fun showImage(m: Media) {
        val metrics = activity.resources.displayMetrics
        val bitmap = decodeSampled(m.path, maxOf(metrics.widthPixels, metrics.heightPixels)) ?: return
        val view = android.widget.ImageView(activity).apply {
            setImageBitmap(bitmap)
            adjustViewBounds = true
        }
        androidx.appcompat.app.AlertDialog.Builder(activity)
            .setTitle(m.name)
            .setView(view)
            .setPositiveButton(android.R.string.ok, null)
            .show()
    }

    /** Decodes an image no larger than about [maxEdge] pixels, to keep memory low. */
    private fun decodeSampled(path: String, maxEdge: Int): android.graphics.Bitmap? {
        val bounds = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
        android.graphics.BitmapFactory.decodeFile(path, bounds)
        if (bounds.outWidth <= 0) return null
        var sample = 1
        while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= maxEdge) sample *= 2
        return android.graphics.BitmapFactory.decodeFile(path, android.graphics.BitmapFactory.Options().apply { inSampleSize = sample })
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
            sb.append("\n\nI have this part selected (from line ${cursor.leftLine + 1}):\n```python\n")
                .append(selection).append("\n```")
        }
        return sb.toString()
    }

    private fun systemPrompt(skills: List<Skill>): String =
        SYSTEM_PROMPT.replace("{file}", fileName() ?: "untitled.py") + "\n\n" +
            Skills.catalog(skills, Skills.userDir(activity).path)

    /**
     * Asks the user whether the assistant may do something; blocks the calling (background) thread.
     * "Allow for this chat" remembers [kind] until the chat changes. "Allow everything" in the settings
     * answers yes without asking, except with [evenIfAllowAll] (running files other than the open one).
     */
    private fun askPermission(kind: String, title: String, message: String, evenIfAllowAll: Boolean = false): Boolean {
        if ((settings.allowAll && !evenIfAllowAll) || kind in grants) return true
        if (cancelRequested) return false
        val done = java.util.concurrent.CountDownLatch(1)
        var answer = 0 // 0 no, 1 once, 2 for this chat
        handler.post {
            if (activity.isFinishing) {
                done.countDown()
                return@post
            }
            androidx.appcompat.app.AlertDialog.Builder(activity)
                .setTitle(title)
                .setMessage(message)
                .setPositiveButton(R.string.ai_allow) { _, _ -> answer = 1 }
                .setNeutralButton(R.string.ai_allow_chat) { _, _ -> answer = 2 }
                .setNegativeButton(R.string.ai_deny) { _, _ -> answer = 0 }
                .setOnDismissListener { done.countDown() }
                .show()
        }
        if (!done.await(10, java.util.concurrent.TimeUnit.MINUTES)) return false
        if (answer == 2) grants.add(kind)
        return answer > 0 && !cancelRequested
    }

    private fun readSkill(input: JSONObject): EditorTools.Result {
        val name = input.optString("name")
        val file = input.optString("file").ifBlank { null }
        val outcome = Skills.read(Skills.all(activity), name, file)
        val what = if (file != null) "$name/$file" else name
        val title = if (outcome.isError) "Skill $what: not found" else "Read skill: $what"
        return EditorTools.Result(outcome, title, outcome.text)
    }

    private fun writeSkill(input: JSONObject): EditorTools.Result {
        val name = input.optString("skill")
        return try {
            val file = Skills.write(activity, name, input.optString("path").ifBlank { null }, input.getString("content"))
            SkillsDialog.notifyChanged(activity, file)
            val rel = file.relativeTo(Skills.userDir(activity)).path
            EditorTools.Result(
                ToolOutcome("Saved ${file.path}. It's available as the skill \"${Skills.sanitize(name)}\"."),
                "Saved skill file $rel",
                input.optString("content"),
            )
        } catch (e: Exception) {
            val message = e.message ?: e.toString()
            EditorTools.Result(ToolOutcome(message, isError = true), "$WRITE_FAILED: $message", message)
        }
    }

    private fun quickActions(): List<Pair<String, () -> String>> = listOf(
        activity.getString(R.string.ai_action_explain) to {
            if (editor.cursor.isSelected) "Explain what the selected code does." else "Explain what this program does, step by step."
        },
        activity.getString(R.string.ai_action_bugs) to { "Find bugs or problems in this code and fix them." },
        activity.getString(R.string.ai_action_improve) to { "Improve this code to make it clearer and more Pythonic." },
        activity.getString(R.string.ai_action_comments) to { "Add helpful comments and docstrings to this code." },
        activity.getString(R.string.ai_action_tests) to { "Write tests for this code that I can run as a plain script (no pytest needed)." },
    )

    // ---- One assistant turn --------------------------------------------------------------------

    /**
     * The views of one answer, in the order things happened: reasoning and tool calls as collapsed
     * sections, and the text, which is rendered as Markdown once the answer is complete.
     */
    private enum class Kind { TEXT, THINKING, TOOL, NOTICE }

    private inner class TurnView {
        val root = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
        private val waiting = baseText().apply {
            text = activity.getString(R.string.ai_thinking)
            setTextColor(color(R.color.console_info))
        }
        private val textParts = ArrayList<Pair<LinearLayout, StringBuilder>>()
        private val toolNotes = ArrayList<String>()

        /** The text part being streamed: a plain (not selectable) view that is appended to, never re-set. */
        private var streaming: TextView? = null
        private var thought: Collapsible? = null
        private var regenerate: View? = null

        /** Events from the background thread, merged and applied in batches on the main thread. */
        private val pending = ArrayList<Pair<Kind, Any>>()
        private var flushScheduled = false

        init {
            root.addView(waiting)
        }

        /** Called from any thread. Consecutive text or thinking deltas are merged into one. */
        fun queue(kind: Kind, payload: Any) {
            synchronized(pending) {
                val last = pending.lastOrNull()
                if (last != null && last.first == kind && (kind == Kind.TEXT || kind == Kind.THINKING)) {
                    (last.second as StringBuilder).append(payload as String)
                } else {
                    pending.add(kind to if (payload is String && kind != Kind.NOTICE) StringBuilder(payload) else payload)
                }
                if (!flushScheduled) {
                    flushScheduled = true
                    handler.postDelayed(::flush, FLUSH_MS)
                }
            }
        }

        /** Applies everything queued so far. Runs on the main thread. */
        fun flush() {
            val items = synchronized(pending) {
                flushScheduled = false
                ArrayList(pending).also { pending.clear() }
            }
            if (items.isEmpty()) return
            val follow = isAtBottom()
            for ((kind, payload) in items) {
                when (kind) {
                    Kind.TEXT -> text(payload.toString())
                    Kind.THINKING -> thinking(payload.toString())
                    Kind.TOOL -> tool(payload as EditorTools.Result)
                    Kind.NOTICE -> notice(payload as String, isError = false)
                }
            }
            if (follow) scrollToBottom()
        }

        private fun text(delta: String) {
            endThought()
            val tv = streaming ?: run {
                val box = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
                val view = baseText(selectable = false).apply { setText("", TextView.BufferType.EDITABLE) }
                box.addView(view)
                add(box)
                textParts.add(box to StringBuilder())
                view.also { streaming = it }
            }
            textParts.last().second.append(delta)
            // An editable buffer re-lays out only the changed paragraph, not the whole answer.
            tv.editableText.append(delta)
        }

        private fun thinking(delta: String) {
            endText()
            val section = thought ?: Collapsible(activity.getString(R.string.ai_thinking_now), italic = true, startExpanded = settings.expandThinking).also {
                add(it.view)
                thought = it
            }
            section.append(delta)
        }

        private fun tool(result: EditorTools.Result) {
            endText()
            endThought()
            val error = result.outcome.isError
            val section = Collapsible("🔧 " + result.title, monospace = true, error = error, startExpanded = settings.expandTools)
            section.setBody(diffColored(result.detail))
            add(section.view)
            thumbnails(result.outcome.media)?.let { add(it) }
            toolNotes.add(if (error) "${result.title}: ${result.outcome.text}" else result.title)
        }

        fun notice(message: String, isError: Boolean) {
            endText()
            endThought()
            add(noteView(message, isError))
        }

        fun finish() {
            flush()
            endText()
            endThought()
            root.removeView(waiting)
            for ((box, sb) in textParts) {
                box.removeAllViews()
                renderMarkdown(box, sb.toString())
            }
        }

        /** What the model said this turn. */
        fun said(): String = textParts.joinToString("\n\n") { it.second.toString().trim() }.trim()

        /** The tool calls this turn made, as one line each. */
        fun tools(): List<String> = toolNotes.toList()

        /** Shows a saved answer: its tool calls as lines, then its text. */
        fun showSaved(text: String, tools: List<String>, images: List<Media>) {
            root.removeView(waiting)
            for (t in tools) {
                root.addView(TextView(activity).apply {
                    this.text = "🔧 $t"
                    setTextColor(color(R.color.console_info))
                    setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
                    setPadding(dp(10), dp(6), dp(10), dp(6))
                })
            }
            toolNotes.addAll(tools)
            thumbnails(images)?.let { root.addView(it) }
            if (text.isNotEmpty()) {
                val box = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
                renderMarkdown(box, text)
                root.addView(box)
                textParts.add(box to StringBuilder(text))
            }
        }

        fun showRegenerate(retry: Boolean) {
            hideRegenerate()
            val button = TextView(activity).apply {
                text = activity.getString(if (retry) R.string.ai_retry else R.string.ai_regenerate)
                setTextColor(color(R.color.accent_blue))
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
                setPadding(dp(10), dp(4), dp(10), dp(8))
                setOnClickListener { regenerate() }
            }
            root.addView(button)
            regenerate = button
        }

        fun hideRegenerate() {
            regenerate?.let { root.removeView(it) }
            regenerate = null
        }

        private fun add(view: View) {
            if (waiting.parent != null) root.removeView(waiting)
            root.addView(view)
        }

        private fun endText() {
            streaming = null
        }

        private fun endThought() {
            thought?.setTitle(activity.getString(R.string.ai_thought))
            thought = null
        }
    }

    /**
     * A header that expands to show its body, collapsed unless [startExpanded]. While collapsed the body text
     * is only kept, not shown, so a long streaming reasoning costs nothing on screen.
     */
    private inner class Collapsible(
        title: String,
        italic: Boolean = false,
        monospace: Boolean = false,
        error: Boolean = false,
        startExpanded: Boolean = false,
    ) {
        val view = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
        private val header = TextView(activity).apply {
            setTextColor(color(if (error) R.color.console_error else R.color.console_info))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            setPadding(dp(10), dp(6), dp(10), dp(6))
            setSingleLine(true)
            ellipsize = android.text.TextUtils.TruncateAt.END
        }
        private val body: TextView = baseText(selectable = false).apply {
            visibility = if (startExpanded) View.VISIBLE else View.GONE
            if (startExpanded) setText("", TextView.BufferType.EDITABLE)
            setTextColor(color(R.color.console_info))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, if (monospace) 12f else 13f)
            if (monospace) typeface = Typeface.MONOSPACE
            if (italic) setTypeface(typeface, Typeface.ITALIC)
            if (monospace) setBackgroundResource(R.drawable.ai_code_bg)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT,
            ).apply { setMargins(dp(6), 0, dp(6), dp(4)) }
        }
        private val content = SpannableStringBuilder()
        private var title = title
        private val expanded get() = body.visibility == View.VISIBLE

        init {
            view.addView(header)
            view.addView(body)
            header.setOnClickListener {
                if (expanded) {
                    body.visibility = View.GONE
                    body.text = "" // drop the copy; [content] keeps the text
                } else {
                    body.setText(SpannableStringBuilder(content), TextView.BufferType.EDITABLE)
                    body.visibility = View.VISIBLE
                }
                update()
            }
            update()
        }

        fun setBody(text: CharSequence) {
            content.clear()
            content.append(text)
            if (expanded) body.setText(SpannableStringBuilder(content), TextView.BufferType.EDITABLE)
        }

        fun append(delta: String) {
            content.append(delta)
            if (expanded) body.editableText.append(delta)
        }

        fun setTitle(t: String) {
            title = t
            update()
        }

        private fun update() {
            header.text = (if (expanded) "▾ " else "▸ ") + title
        }
    }

    // ---- Views -------------------------------------------------------------------------------

    private fun setBusy(isBusy: Boolean) {
        send.setImageResource(if (isBusy) R.drawable.ic_stop else R.drawable.ic_send)
        send.contentDescription = activity.getString(if (isBusy) R.string.stop else R.string.send)
    }

    private fun showWelcome() {
        messages.addView(noteView(activity.getString(R.string.ai_welcome), isError = false))
    }

    private fun addUserBubble(text: String, attached: Boolean, attachments: List<Attachment> = emptyList()) {
        val tv = baseText()
        val lines = listOfNotNull(
            text.ifEmpty { null },
            if (attached) "📎 ${fileName() ?: "file"}" else null,
        ) + attachments.map { it.label() }
        tv.text = lines.joinToString("\n")
        tv.setBackgroundResource(R.drawable.ai_user_bubble)
        tv.layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
            setMargins(dp(40), dp(10), 0, dp(4))
        }
        messages.addView(tv)
        thumbnails(attachments.filter { it.kind == Attachment.Kind.IMAGE }.map { it.toMedia() })?.let { thumbs ->
            thumbs.layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT,
            ).apply { setMargins(dp(40), 0, 0, 0) }
            messages.addView(thumbs)
        }
        scrollToBottom()
    }

    private fun noteView(text: String, isError: Boolean): TextView = baseText().apply {
        this.text = text
        setTextColor(color(if (isError) R.color.console_error else R.color.console_info))
    }

    private fun baseText(selectable: Boolean = true): TextView = TextView(activity).apply {
        if (selectable) setTextIsSelectable(true)
        setTextColor(color(R.color.editor_fg))
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        setPadding(dp(10), dp(6), dp(10), dp(6))
        setLineSpacing(0f, 1.1f)
    }

    /** Colors "- " lines red and "+ " lines green. */
    private fun diffColored(detail: String): CharSequence {
        val out = SpannableStringBuilder()
        val red = color(R.color.console_error)
        val green = color(R.color.console_input)
        detail.lines().forEachIndexed { i, line ->
            if (i > 0) out.append('\n')
            val start = out.length
            out.append(line)
            val c = when {
                line.startsWith("- ") -> red
                line.startsWith("+ ") -> green
                else -> null
            }
            if (c != null) out.setSpan(ForegroundColorSpan(c), start, out.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        return out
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
        val codeBg = color(R.color.toolbar_bg)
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

    /** True when the chat is scrolled to (near) the end, so new text should keep it there. */
    private fun isAtBottom(): Boolean {
        val child = scroll.getChildAt(0) ?: return true
        return child.bottom - (scroll.height + scroll.scrollY) < dp(120)
    }

    private fun toast(res: Int) = Toast.makeText(activity, res, Toast.LENGTH_SHORT).show()

    private fun color(res: Int) = ContextCompat.getColor(activity, res)

    private fun dp(v: Int) = (v * activity.resources.displayMetrics.density).toInt()

    companion object {
        private const val WRITE_FAILED = "Writing the skill failed"

        private const val TITLE_PROMPT = "You name chat conversations. Reply with a short title only."

        /** How often streamed text reaches the screen. */
        private const val FLUSH_MS = 80L

        /** Height of image previews in the chat. */
        private const val THUMB_DP = 96

        private val SYSTEM_PROMPT = """
            You are the coding assistant built into Andopy, a Python IDE running on an Android phone or tablet.
            The user writes Python 3.13 in a small-screen editor and runs it in a text console. The file open in the editor is `{file}`.

            About the environment:
            - Scripts run with CPython 3.13 (Chaquopy) inside the app. Standard input and output go to a text console, so input() and print() work.
            - GUI programs can use tkinter (with ttk) and turtle: Andopy draws them with Android views. Touch counts as mouse button 1. ttk.Treeview, Text tag styling and Canvas.create_window are not supported. pygame and Kivy are not available. Andopy adds extras for games (canvas item alpha, fast PhotoImage frame swaps, chroma key); read the andopy-gui guide before writing GUI code.
            - Sound: the built-in andopy_audio module plays WAV/MP3/FLAC/Ogg files, beeps and generated audio (pygame.mixer and winsound don't exist); read the andopy-audio guide first.
            - GPU graphics: andopy_gui.gl gives OpenGL ES 3.0 in a GLView widget with the program owning the frame loop (PyOpenGL, moderngl, glfw, pyglet don't exist); read the andopy-gl guide first.
            - Dear ImGui: andopy_gui.imgui is a second GUI toolkit (immediate mode, docking, imgui-bundle-style snake_case API; pyimgui and imgui-bundle don't exist); read the andopy-imgui guide first.
            - 3D: andopy_gui.scene adds meshes (cube/sphere/plane/OBJ/numpy), a lit default shader, textures, render targets and a touch orbit camera on top of andopy_gui.gl (panda3d, ursina, vpython don't exist); read the andopy-scene guide first.
            - Generated 3D models: andopy_gui.procgen draws models from the bundled procibattle generator (tanks, soldiers, RTS buildings, characters with walk/attack clips, items, villages, forests, dungeon levels) with no asset files; read the andopy-procgen guide before writing a 3D game.
            - Block worlds: the built-in andopy_voxel module keeps a world of 1 m blocks in native code (stb_voxel_render): generated terrain, set/raycast/move, light, flowing water and lava, a renderer and procibattle models as voxels; read the andopy-voxel guide before writing a block game.
            - Pixel-art 3D: the built-in andopy_texel module draws procgen scenes as texel splats (pixels fixed to the world, lit, outlined and posterized in native code) with actors on top and a BVH for rays; read the andopy-texel guide first.
            - Keyboard and mouse: andopy_gui.controls gives a game touch or keyboard-and-mouse controls (a menu option, saved for every game), hides the touch sticks in mouse mode and locks the mouse for a look; read andopy-gl.
            - Shields and force fields: procgen.Shields draws procibattle.shields Shields (spell wards and ship shields) as blue hex-grid ovals that light up where they're struck, with flares and sounds; read andopy-procgen.
            - Snow and ice in other 3D games: the built-in andopy_surface module keeps snow depth, ice on water, glaze and grip over procgen landscapes or maker levels in native code and draws it over the ground; read the andopy-surface guide first.
            - Multiplayer games: andopy_gui.net has rooms on the same Wi-Fi or over the internet through a relay (andopy_gui.relay), a lobby window, reconnection and a shared clock; read the andopy-net guide first.
            - Virtual reality: every gl.run game plays in a headset (Meta Quest, or a PC's through OpenXR); andopy_gui.vr gives a game panels, hands and a world of its own there, and andopy_gui.physics has things to pick up and throw; read the andopy-vr guide first.
            - Game maker: andopy_gui.maker makes whole 3D games from game.json (play mode, generated levels, placed things) plus Python scripts that subclass maker.Prop/Npc/Enemy/Exit (the game_maker.py example is its editor); read the andopy-maker guide before writing or changing a maker game.
            - The user can install packages with the app's pip screen. Pure-Python packages always work; packages with native code work only if an Android build exists (numpy, pandas and pillow do).
            - Files the script opens are relative to the script's own folder.
            - The user can turn a script and its folder into a standalone Android app (menu: Export as app (APK)); the exported app runs the script the same way, with the environment variable ANDOPY_EXPORTED_APP set to "1".

            Editing the open file:
            - When you have tools, use them to change the open file instead of printing code: edit_file for targeted changes (the cheapest), insert_text to add lines, write_file only for a new file or a full rewrite. Use read_file when you need the current text, for example after earlier edits. Changes appear in the editor at once and the user can undo them.
            - After editing, say briefly what you changed. Don't repeat the code you wrote with a tool.
            - Only edit when the user asks for a change (fix, add, improve, write…). For questions and explanations, just answer.
            - Other files: read_file with path reads another file; create_file makes new files (modules, data, assets) next to the open file. Writing elsewhere or replacing a file asks the user.
            - Running and debugging: run_file runs the open file in the console (the user is asked first) and returns its output and exit status; read_console shows the newest run's output, e.g. a traceback after the user ran it. Run after a change only when that helps (to check a fix, or when the user asks); programs that wait for input or open a window keep running for the user. run_file with path runs another .py file of the project (the user is always asked): keep test scripts you'll run more than once as files (create_file) and rerun them instead of rewriting the scratch script. For one-off tests, probes and experiments use run_scratch, which runs code you write from a private scratch file in the project's folder, instead of rewriting the open file. When you run something only to check it, set close_when_done so the user doesn't have to close the console, and give games and windowed programs stop_after_seconds so they end by themselves.
            - Seeing the program: screenshot captures the console screen (a window, GUI, OpenGL or game view, or the text output) after a delay you choose, optionally running the open file first. Use it to check how a GUI or game looks or behaves, or when the user says something looks wrong; pick a delay long enough for the program to get to the state you want to see.
            - Git and GitHub: git_clone downloads a repository into the workspace, or with vendor = true copies a library's files (or one subfolder) into the project without history, which is the easy way to use a pure-Python library that isn't on PyPI or to pin its source. git_status, git_commit, git_pull, git_push, git_branch and git_pull_request work on the repository the open file is in; each asks the user. Pushing and pull requests need the user's GitHub token (menu: Git… → GitHub account).
            - The user can attach files to a message: images and PDFs are shown to you, text files are included in the message, and other files are saved in the workspace's attachments folder (the message says where) so programs can open them.
            - Without tools, put code in fenced ```python blocks; the app gives each block buttons to insert it at the cursor or replace the whole file.

            How to answer:
            - Be concise; the screen is small. Lead with the answer.
            - When explaining an error, name the cause first, then the fix.
        """.trimIndent()
    }
}
