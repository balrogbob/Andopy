package io.github.balrogbob.andopy

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Build
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.addCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.ActionBarDrawerToggle
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.GravityCompat
import androidx.drawerlayout.widget.DrawerLayout
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.appbar.MaterialToolbar
import io.github.balrogbob.andopy.ai.AiSettingsDialog
import io.github.balrogbob.andopy.ai.AssistantPanel
import io.github.balrogbob.andopy.ai.ProjectTools
import io.github.balrogbob.andopy.ai.CodeSuggester
import io.github.balrogbob.andopy.gui.Headset
import io.github.balrogbob.andopy.mcp.McpDialog
import io.github.balrogbob.andopy.mcp.McpTools
import io.github.rosemoe.sora.event.ContentChangeEvent
import io.github.rosemoe.sora.widget.CodeEditor
import io.github.rosemoe.sora.widget.EditorSearcher
import java.io.File

class MainActivity : AppCompatActivity() {

    private lateinit var prefs: Prefs
    private lateinit var drawer: DrawerLayout
    private lateinit var toolbar: MaterialToolbar
    private lateinit var editor: CodeEditor
    private lateinit var findBar: View
    private lateinit var findText: EditText
    private lateinit var replaceText: EditText
    private lateinit var pathLabel: TextView
    private lateinit var fileAdapter: FileListAdapter
    private lateinit var assistant: AssistantPanel

    private var document: Document? = null
    private var dirty = false
    private var loading = false
    private lateinit var currentDir: File

    private val consoleLauncher =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            when (result.resultCode) {
                ConsoleActivity.RESULT_RERUN -> {
                    val extras = result.data?.extras
                    if (extras != null) {
                        // A run again by the user doesn't close or stop by itself, as the assistant's might.
                        extras.remove(ConsoleActivity.EXTRA_CLOSE_WHEN_DONE)
                        extras.remove(ConsoleActivity.EXTRA_STOP_AFTER)
                        launchConsole(Intent(this, ConsoleActivity::class.java).putExtras(extras))
                    }
                }
                ConsoleActivity.RESULT_ASK_AI -> {
                    askToFix(result.data?.getStringExtra(ConsoleActivity.EXTRA_ERROR).orEmpty())
                }
                ConsoleActivity.RESULT_INSTALL ->
                    showPipDialog(result.data?.getStringExtra(ConsoleActivity.EXTRA_PACKAGES).orEmpty())
            }
        }

    private val notificationPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { /* the server runs either way */ }

    /** Keeps the editor in step with changes made by MCP clients (which run in another process). */
    private val mcpReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                McpTools.ACTION_FILES_CHANGED -> {
                    refreshFiles()
                    val open = (document as? Document.Local)?.file ?: return
                    val paths = intent.getStringArrayExtra(McpTools.EXTRA_PATHS) ?: return
                    if (open.absolutePath !in paths) return
                    when {
                        !open.isFile -> {
                            document = null
                            dirty = true
                            updateTitle()
                        }
                        dirty -> toast(getString(R.string.mcp_file_changed, open.name))
                        else -> reloadFromDisk(open)
                    }
                }
                McpTools.ACTION_OPEN_FILE -> {
                    val path = intent.getStringExtra(McpTools.EXTRA_PATH) ?: return
                    val f = File(path)
                    if (f.isFile) {
                        drawer.closeDrawers()
                        openDocument(Document.Local(f))
                    }
                }
            }
        }
    }

    private val openDocumentLauncher =
        registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
            if (uri != null) openExternal(uri)
        }

    private val exportDialog = io.github.balrogbob.andopy.export.ExportDialog(this)

    private val gitDialog by lazy {
        io.github.balrogbob.andopy.git.GitDialog(
            this,
            saveOpenFile = { if (dirty) save() },
            showFolder = { dir ->
                currentDir = dir
                prefs.lastDirectory = dir.absolutePath
                refreshFiles()
                drawer.openDrawer(GravityCompat.START)
            },
        )
    }

    private val saveAsLauncher =
        registerForActivityResult(ActivityResultContracts.CreateDocument("text/x-python")) { uri ->
            if (uri != null) {
                persistPermission(uri)
                val doc = Document.External(uri, Document.displayName(this, uri))
                if (writeDocument(doc)) setDocument(doc)
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        prefs = Prefs(this)

        drawer = findViewById(R.id.drawer)
        toolbar = findViewById(R.id.toolbar)
        editor = findViewById(R.id.editor)
        findBar = findViewById(R.id.find_bar)
        findText = findViewById(R.id.find_text)
        replaceText = findViewById(R.id.replace_text)
        pathLabel = findViewById(R.id.path_label)

        setSupportActionBar(toolbar)
        val toggle = ActionBarDrawerToggle(this, drawer, toolbar, R.string.open_files, R.string.close_files)
        drawer.addDrawerListener(toggle)
        toggle.syncState()

        EditorSetup.init(this)
        EditorSetup.configure(editor, prefs)
        editor.subscribeAlways(ContentChangeEvent::class.java) {
            if (!loading && !dirty) {
                dirty = true
                updateTitle()
            }
        }

        setupSymbolBar()
        setupFindBar()
        setupDrawer()
        assistant = AssistantPanel(
            activity = this,
            root = findViewById(R.id.ai_panel),
            editor = editor,
            fileName = { document?.name },
            openSettings = { AiSettingsDialog.show(this) { assistant.refreshHeader() } },
            currentFile = { (document as? Document.Local)?.file },
            runFile = { runForAssistant(it) },
            saveFile = { if (dirty) save() },
        )
        CodeSuggester(
            activity = this,
            editor = editor,
            fileName = { document?.name },
            openSettings = { AiSettingsDialog.show(this) { assistant.refreshHeader() } },
        ).install()

        onBackPressedDispatcher.addCallback(this) {
            when {
                drawer.isDrawerOpen(GravityCompat.START) -> drawer.closeDrawer(GravityCompat.START)
                drawer.isDrawerOpen(GravityCompat.END) -> drawer.closeDrawer(GravityCompat.END)
                findBar.visibility == View.VISIBLE -> hideFindBar()
                else -> {
                    saveIfNeeded()
                    finish()
                }
            }
        }

        val filter = IntentFilter().apply {
            addAction(McpTools.ACTION_FILES_CHANGED)
            addAction(McpTools.ACTION_OPEN_FILE)
        }
        ContextCompat.registerReceiver(this, mcpReceiver, filter, ContextCompat.RECEIVER_NOT_EXPORTED)

        Workspace.installExamples(this, prefs)
        refreshFiles()

        if (!handleViewIntent(intent)) {
            val restored = prefs.lastDocument?.let { Document.fromKey(this, it) }
            val fallback = File(Workspace.root(this), "examples/hello.py")
            when {
                restored != null && openDocument(restored, quiet = true) -> Unit
                fallback.isFile -> openDocument(Document.Local(fallback))
                else -> newFile()
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleViewIntent(intent)
    }

    override fun onPause() {
        super.onPause()
        if (prefs.autoSave) saveIfNeeded()
    }

    override fun onResume() {
        super.onResume()
        refreshFiles()
        showHeadsetError()
    }

    override fun onDestroy() {
        super.onDestroy()
        unregisterReceiver(mcpReceiver)
        editor.release()
    }

    // ---- Documents -------------------------------------------------------------------------

    private fun handleViewIntent(intent: Intent?): Boolean {
        if (intent?.action != Intent.ACTION_VIEW && intent?.action != Intent.ACTION_EDIT) return false
        val uri = intent.data ?: return false
        openExternal(uri)
        return true
    }

    private fun openExternal(uri: Uri) {
        persistPermission(uri)
        openDocument(Document.External(uri, Document.displayName(this, uri)))
    }

    private fun persistPermission(uri: Uri) {
        try {
            contentResolver.takePersistableUriPermission(
                uri,
                Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION,
            )
        } catch (e: Exception) {
            // Not every provider grants persistable permissions; the file still opens this session.
        }
    }

    private fun openDocument(doc: Document, quiet: Boolean = false): Boolean {
        if (doc == document) return true
        saveIfNeeded()
        val text = try {
            doc.read(this)
        } catch (e: Exception) {
            if (!quiet) toast(getString(R.string.error_open, e.message))
            return false
        }
        loading = true
        editor.setText(text)
        loading = false
        setDocument(doc)
        dirty = false
        updateTitle()
        return true
    }

    private fun reloadFromDisk(file: File) {
        val text = try {
            file.readText()
        } catch (e: Exception) {
            return
        }
        if (text == editor.text.toString()) return
        val line = editor.cursor.leftLine
        loading = true
        editor.setText(text)
        loading = false
        dirty = false
        updateTitle()
        val lastLine = (editor.text.lineCount - 1).coerceAtLeast(0)
        editor.setSelection(line.coerceAtMost(lastLine), 0)
    }

    private fun setDocument(doc: Document) {
        document = doc
        prefs.lastDocument = doc.key()
        fileAdapter.highlighted = (doc as? Document.Local)?.file
        updateTitle()
    }

    private fun updateTitle() {
        val doc = document
        toolbar.title = (if (dirty) "• " else "") + (doc?.name ?: getString(R.string.untitled))
        toolbar.subtitle = when (doc) {
            is Document.Local -> doc.file.parentFile?.let { relativePath(it) }
            is Document.External -> getString(R.string.device_file)
            null -> null
        }
    }

    private fun relativePath(dir: File): String {
        val root = Workspace.root(this)
        val rel = dir.absolutePath.removePrefix(root.absolutePath).trimStart('/')
        return if (rel.isEmpty()) "~" else "~/$rel"
    }

    /** Saves the current document. Returns false if saving failed. */
    private fun save(): Boolean {
        val doc = document
        if (doc == null) {
            promptNewFile(initialText = editor.text.toString())
            return false
        }
        if (!writeDocument(doc)) return false
        dirty = false
        updateTitle()
        return true
    }

    private fun writeDocument(doc: Document): Boolean = try {
        doc.write(this, editor.text.toString())
        true
    } catch (e: Exception) {
        toast(getString(R.string.error_save, e.message))
        false
    }

    private fun saveIfNeeded() {
        if (dirty && document != null) save()
    }

    private fun newFile() {
        promptNewFile(initialText = "")
    }

    private fun promptNewFile(initialText: String) {
        promptName(R.string.new_file, "main.py") { name ->
            val fileName = if (name.contains('.')) name else "$name.py"
            val file = File(currentDir, fileName)
            if (file.exists()) {
                toast(getString(R.string.error_exists, fileName))
                return@promptName
            }
            saveIfNeeded()
            file.writeText(initialText)
            refreshFiles()
            document = null
            openDocument(Document.Local(file))
        }
    }

    // ---- Running ---------------------------------------------------------------------------

    private fun runCurrent(inHeadset: Boolean = false, configure: (Intent) -> Unit = {}) {
        val doc = document
        if (doc == null || (dirty && !save())) {
            if (doc == null) promptNewFile(initialText = editor.text.toString())
            return
        }
        val script: File = when (doc) {
            is Document.Local -> doc.file
            is Document.External -> {
                // Scripts from other apps run from a private copy.
                val dir = File(cacheDir, "external-run").apply { mkdirs() }
                File(dir, doc.name.ifBlank { "script.py" }).apply { writeText(editor.text.toString()) }
            }
        }
        val intent = Intent(this, ConsoleActivity::class.java)
            .putExtra(ConsoleActivity.EXTRA_MODE, ConsoleActivity.MODE_SCRIPT)
            .putExtra(ConsoleActivity.EXTRA_PATH, script.absolutePath)
            .putExtra(ConsoleActivity.EXTRA_ARGS, splitArgs(prefs.scriptArgs))
            .putExtra(ConsoleActivity.EXTRA_TITLE, doc.name)
        configure(intent)
        // (What only prints or has tkinter windows is a floating window there, like this one: nobody could see it else.)
        if (inHeadset && Immersive.suits(script)) launchInHeadset(HeadsetActivity.of(this, intent))
        else launchConsole(intent)
    }

    /** A task of its own, as headsets need: nothing comes back from it but what HeadsetActivity keeps (onResume). */
    private fun launchInHeadset(intent: Intent) {
        val wait = if (Workspace.killRunner(this)) 300L else 0L
        Handler(Looper.getMainLooper()).postDelayed({ startActivity(intent) }, wait)
    }

    private fun showHeadsetError() {
        val missing = HeadsetActivity.takeMissing(this)
        val error = HeadsetActivity.takeError(this) ?: return
        val dialog = AlertDialog.Builder(this)
            .setTitle(R.string.headset_error)
            .setNeutralButton(R.string.ask_ai_fix) { _, _ -> askToFix(error) }
        if (missing == null) {
            dialog.setMessage(error).setPositiveButton(android.R.string.ok, null)
        } else {
            dialog.setMessage(getString(R.string.missing_message, missing.replace(" ", "\n")) + "\n\n" + error)
                .setPositiveButton(R.string.missing_install) { _, _ -> showPipDialog(missing) }
                .setNegativeButton(R.string.missing_later, null)
        }
        dialog.show()
    }

    private fun askToFix(error: String) {
        drawer.openDrawer(GravityCompat.END)
        assistant.ask(getString(R.string.ai_fix_prompt, error), forceIncludeFile = true)
    }

    private fun exportApp() {
        val file = (document as? Document.Local)?.file
        if (file == null) {
            toast(getString(R.string.export_needs_file))
            return
        }
        if (dirty && !save()) return
        exportDialog.show(file)
    }

    /** Runs the open file, or a scratch script, for the assistant: null once the console is starting, else why not. */
    private fun runForAssistant(request: ProjectTools.RunRequest): String? {
        val options = { intent: Intent ->
            intent.putExtra(ConsoleActivity.EXTRA_CLOSE_WHEN_DONE, request.closeWhenDone)
            if (request.stopAfterSeconds > 0) intent.putExtra(ConsoleActivity.EXTRA_STOP_AFTER, request.stopAfterSeconds)
            Unit
        }
        val script = request.script
        if (script != null) {
            // The open file is saved too, so the scratch script imports what the editor shows.
            if (dirty && document is Document.Local && !save()) return "The open file couldn't be saved, so nothing was run."
            val intent = Intent(this, ConsoleActivity::class.java)
                .putExtra(ConsoleActivity.EXTRA_MODE, ConsoleActivity.MODE_SCRIPT)
                .putExtra(ConsoleActivity.EXTRA_PATH, script.absolutePath)
                .putExtra(ConsoleActivity.EXTRA_TITLE, request.title ?: script.name)
            request.workDir?.let { intent.putExtra(ConsoleActivity.EXTRA_WORK_DIR, it.absolutePath) }
            options(intent)
            launchConsole(intent)
            return null
        }
        if (document == null) return "No file is open in the editor. Ask the user to save it as a file first."
        if (dirty && !save()) return "The open file couldn't be saved, so it wasn't run."
        runCurrent(configure = options)
        return null
    }

    private fun openRepl() {
        val workDir = (document as? Document.Local)?.file?.parentFile ?: Workspace.root(this)
        launchConsole(
            Intent(this, ConsoleActivity::class.java)
                .putExtra(ConsoleActivity.EXTRA_MODE, ConsoleActivity.MODE_REPL)
                .putExtra(ConsoleActivity.EXTRA_WORK_DIR, workDir.absolutePath)
                .putExtra(ConsoleActivity.EXTRA_TITLE, getString(R.string.python_console)),
        )
    }

    private fun runPip(args: List<String>) {
        val fullArgs = ArrayList(args)
        val extra = prefs.pipExtraIndex
        if (args.firstOrNull() in setOf("install", "download") && extra.isNotEmpty()) {
            fullArgs.add(1, "--extra-index-url")
            fullArgs.add(2, extra)
        }
        launchConsole(
            Intent(this, ConsoleActivity::class.java)
                .putExtra(ConsoleActivity.EXTRA_MODE, ConsoleActivity.MODE_PIP)
                .putExtra(ConsoleActivity.EXTRA_ARGS, fullArgs.toTypedArray())
                .putExtra(ConsoleActivity.EXTRA_TITLE, getString(R.string.packages)),
        )
    }

    private fun launchConsole(intent: Intent) {
        // Normally the console's process exits with it, but make sure no old program lingers.
        if (Workspace.killRunner(this)) {
            Handler(Looper.getMainLooper()).postDelayed({ consoleLauncher.launch(intent) }, 300)
        } else {
            consoleLauncher.launch(intent)
        }
    }

    private fun splitArgs(s: String): Array<String> {
        // Shell-like splitting with support for "double" and 'single' quotes.
        val out = ArrayList<String>()
        val cur = StringBuilder()
        var quote: Char? = null
        var any = false
        for (c in s) {
            when {
                quote != null && c == quote -> quote = null
                quote != null -> cur.append(c)
                c == '"' || c == '\'' -> { quote = c; any = true }
                c.isWhitespace() -> {
                    if (cur.isNotEmpty() || any) out.add(cur.toString())
                    cur.clear(); any = false
                }
                else -> { cur.append(c); any = true }
            }
        }
        if (cur.isNotEmpty() || any) out.add(cur.toString())
        return out.toTypedArray()
    }

    // ---- Dialogs ---------------------------------------------------------------------------

    /** The dialog for pip, with these packages [wanted] in it already (separated by spaces). */
    private fun showPipDialog(wanted: String = "") {
        val view = layoutInflater.inflate(R.layout.dialog_pip, null)
        val packages = view.findViewById<EditText>(R.id.pip_packages)
        val index = view.findViewById<EditText>(R.id.pip_index)
        packages.setText(wanted)
        index.setText(prefs.pipExtraIndex)
        val dialog = AlertDialog.Builder(this)
            .setTitle(R.string.packages)
            .setView(view)
            .setNegativeButton(android.R.string.cancel, null)
            .create()

        fun names(): List<String> = packages.text.toString().split(Regex("[\\s,]+")).filter { it.isNotBlank() }
        fun go(vararg base: String, needsNames: Boolean = true) {
            prefs.pipExtraIndex = index.text.toString()
            val n = names()
            if (needsNames && n.isEmpty()) {
                packages.error = getString(R.string.pip_enter_package)
                return
            }
            dialog.dismiss()
            runPip(base.toList() + n)
        }
        view.findViewById<Button>(R.id.pip_install).setOnClickListener { go("install") }
        view.findViewById<Button>(R.id.pip_uninstall).setOnClickListener { go("uninstall", "-y") }
        view.findViewById<Button>(R.id.pip_list).setOnClickListener { go("list", needsNames = false) }
        dialog.show()
    }

    private fun showArgsDialog() {
        val input = EditText(this).apply {
            setText(prefs.scriptArgs)
            hint = getString(R.string.arguments_hint)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.arguments)
            .setView(padded(input))
            .setPositiveButton(android.R.string.ok) { _, _ -> prefs.scriptArgs = input.text.toString() }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun promptName(titleRes: Int, initial: String, onOk: (String) -> Unit) {
        val input = EditText(this).apply {
            setText(initial)
            setSingleLine()
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            setSelectAllOnFocus(true)
        }
        AlertDialog.Builder(this)
            .setTitle(titleRes)
            .setView(padded(input))
            .setPositiveButton(android.R.string.ok) { _, _ ->
                val name = input.text.toString().trim()
                if (Workspace.isValidName(name)) onOk(name) else toast(getString(R.string.error_invalid_name))
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
        input.requestFocus()
    }

    private fun padded(view: View): View {
        val pad = (20 * resources.displayMetrics.density).toInt()
        return FrameLayout(this).apply {
            setPadding(pad, pad / 2, pad, 0)
            addView(view)
        }
    }

    private fun showFileActions(file: File) {
        val actions = arrayOf(getString(R.string.rename), getString(R.string.delete))
        AlertDialog.Builder(this)
            .setTitle(file.name)
            .setItems(actions) { _, which ->
                when (which) {
                    0 -> renameFile(file)
                    1 -> deleteFile(file)
                }
            }
            .show()
    }

    private fun renameFile(file: File) {
        promptName(R.string.rename, file.name) { name ->
            val target = File(file.parentFile, name)
            if (target.exists()) {
                toast(getString(R.string.error_exists, name))
                return@promptName
            }
            val wasOpen = (document as? Document.Local)?.file
            saveIfNeeded()
            if (!file.renameTo(target)) {
                toast(getString(R.string.error_rename))
                return@promptName
            }
            if (wasOpen != null && wasOpen.absolutePath.startsWith(file.absolutePath)) {
                val moved = File(target, wasOpen.absolutePath.removePrefix(file.absolutePath))
                setDocument(Document.Local(if (wasOpen == file) target else moved))
            }
            refreshFiles()
        }
    }

    private fun deleteFile(file: File) {
        AlertDialog.Builder(this)
            .setTitle(R.string.delete)
            .setMessage(getString(R.string.confirm_delete, file.name))
            .setPositiveButton(R.string.delete) { _, _ ->
                val open = (document as? Document.Local)?.file
                if (!file.deleteRecursively()) toast(getString(R.string.error_delete))
                if (open != null && !open.exists()) {
                    document = null
                    dirty = true
                    updateTitle()
                }
                refreshFiles()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun showAbout() {
        AlertDialog.Builder(this)
            .setTitle(R.string.app_name)
            .setMessage(getString(R.string.about_text, BuildConfigInfo.versionName(this), Workspace.root(this).absolutePath))
            .setPositiveButton(android.R.string.ok, null)
            .show()
    }

    // ---- Drawer ----------------------------------------------------------------------------

    private fun setupDrawer() {
        currentDir = prefs.lastDirectory?.let(::File)?.takeIf {
            it.isDirectory && it.absolutePath.startsWith(Workspace.root(this).absolutePath)
        } ?: Workspace.root(this)

        fileAdapter = FileListAdapter(
            onClick = { f ->
                if (f.isDirectory) {
                    currentDir = f
                    prefs.lastDirectory = f.absolutePath
                    refreshFiles()
                } else {
                    openDocument(Document.Local(f))
                    drawer.closeDrawer(GravityCompat.START)
                }
            },
            onLongClick = ::showFileActions,
        )
        findViewById<RecyclerView>(R.id.file_list).apply {
            layoutManager = LinearLayoutManager(this@MainActivity)
            adapter = fileAdapter
        }
        findViewById<ImageButton>(R.id.btn_new_file).setOnClickListener { newFile() }
        findViewById<ImageButton>(R.id.btn_new_folder).setOnClickListener {
            promptName(R.string.new_folder, "project") { name ->
                File(currentDir, name).mkdirs()
                refreshFiles()
            }
        }
        findViewById<ImageButton>(R.id.btn_open_device).setOnClickListener {
            openDocumentLauncher.launch(arrayOf("*/*"))
        }
    }

    private fun refreshFiles() {
        if (!::fileAdapter.isInitialized) return
        if (!currentDir.isDirectory) currentDir = Workspace.root(this)
        fileAdapter.show(currentDir, Workspace.root(this))
        pathLabel.text = relativePath(currentDir)
    }

    // ---- Editor helpers --------------------------------------------------------------------

    private fun setupSymbolBar() {
        val bar = findViewById<LinearLayout>(R.id.symbols)
        val symbols = listOf("⇥", "(", ")", ":", "=", "\"", "'", "[", "]", "{", "}", ".", ",", "_", "#", "+", "-", "*", "/", "<", ">", "!", "\\", "|", "&", "%")
        for (symbol in symbols) {
            val b = layoutInflater.inflate(R.layout.item_symbol, bar, false) as TextView
            b.text = symbol
            b.setOnClickListener {
                if (symbol == "⇥") editor.insertText("    ", 4) else editor.insertText(symbol, symbol.length)
            }
            bar.addView(b)
        }
    }

    private fun setupFindBar() {
        val options = EditorSearcher.SearchOptions(EditorSearcher.SearchOptions.TYPE_NORMAL, true)
        findText.addTextChangedListener(object : android.text.TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = Unit
            override fun afterTextChanged(s: android.text.Editable?) {
                val q = s?.toString().orEmpty()
                if (q.isEmpty()) editor.searcher.stopSearch() else editor.searcher.search(q, options)
            }
        })
        findViewById<ImageButton>(R.id.find_next).setOnClickListener { if (editor.searcher.hasQuery()) editor.searcher.gotoNext() }
        findViewById<ImageButton>(R.id.find_prev).setOnClickListener { if (editor.searcher.hasQuery()) editor.searcher.gotoPrevious() }
        findViewById<ImageButton>(R.id.find_close).setOnClickListener { hideFindBar() }
        findViewById<Button>(R.id.replace_one).setOnClickListener {
            if (editor.searcher.hasQuery()) {
                if (editor.searcher.isMatchedPositionSelected) editor.searcher.replaceThis(replaceText.text.toString())
                else editor.searcher.gotoNext()
            }
        }
        findViewById<Button>(R.id.replace_all).setOnClickListener {
            if (editor.searcher.hasQuery()) editor.searcher.replaceAll(replaceText.text.toString())
        }
    }

    private fun showFindBar() {
        findBar.visibility = View.VISIBLE
        findText.requestFocus()
        val q = findText.text.toString()
        if (q.isNotEmpty()) editor.searcher.search(q, EditorSearcher.SearchOptions(EditorSearcher.SearchOptions.TYPE_NORMAL, true))
    }

    private fun hideFindBar() {
        findBar.visibility = View.GONE
        editor.searcher.stopSearch()
        editor.requestFocus()
    }

    private fun changeFontSize(delta: Float) {
        prefs.fontSize = prefs.fontSize + delta
        editor.setTextSize(prefs.fontSize)
    }

    private fun toast(msg: String) {
        Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
    }

    // ---- Menu ------------------------------------------------------------------------------

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menuInflater.inflate(R.menu.main, menu)
        return true
    }

    override fun onPrepareOptionsMenu(menu: Menu): Boolean {
        menu.findItem(R.id.action_run_headset).isVisible = Headset.here(this)
        menu.findItem(R.id.action_word_wrap).isChecked = prefs.wordWrap
        menu.findItem(R.id.action_auto_save).isChecked = prefs.autoSave
        return super.onPrepareOptionsMenu(menu)
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            R.id.action_run -> runCurrent()
            R.id.action_run_headset -> runCurrent(inHeadset = true)
            R.id.action_assistant -> {
                if (drawer.isDrawerOpen(GravityCompat.END)) drawer.closeDrawer(GravityCompat.END)
                else drawer.openDrawer(GravityCompat.END)
            }
            R.id.action_undo -> editor.undo()
            R.id.action_redo -> editor.redo()
            R.id.action_save -> if (save()) toast(getString(R.string.saved))
            R.id.action_new -> newFile()
            R.id.action_open_device -> openDocumentLauncher.launch(arrayOf("*/*"))
            R.id.action_save_as -> saveAsLauncher.launch(document?.name ?: "main.py")
            R.id.action_find -> showFindBar()
            R.id.action_arguments -> showArgsDialog()
            R.id.action_repl -> openRepl()
            R.id.action_pip -> showPipDialog()
            R.id.action_export -> exportApp()
            R.id.action_git -> gitDialog.show((document as? Document.Local)?.file ?: currentDir)
            R.id.action_mcp -> McpDialog.show(this) {
                if (Build.VERSION.SDK_INT >= 33 &&
                    checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
                ) {
                    notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
                }
            }
            R.id.action_font_bigger -> changeFontSize(1f)
            R.id.action_font_smaller -> changeFontSize(-1f)
            R.id.action_word_wrap -> {
                prefs.wordWrap = !prefs.wordWrap
                editor.isWordwrap = prefs.wordWrap
                invalidateOptionsMenu()
            }
            R.id.action_auto_save -> {
                prefs.autoSave = !prefs.autoSave
                invalidateOptionsMenu()
            }
            R.id.action_about -> showAbout()
            else -> return super.onOptionsItemSelected(item)
        }
        return true
    }
}

private object BuildConfigInfo {
    fun versionName(activity: AppCompatActivity): String = try {
        activity.packageManager.getPackageInfo(activity.packageName, 0).versionName ?: "?"
    } catch (e: Exception) {
        "?"
    }
}
