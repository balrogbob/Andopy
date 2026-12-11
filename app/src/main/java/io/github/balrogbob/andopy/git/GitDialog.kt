package io.github.balrogbob.andopy.git

import android.content.Intent
import android.graphics.Typeface
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.util.TypedValue
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import io.github.balrogbob.andopy.R
import io.github.balrogbob.andopy.Workspace
import io.github.balrogbob.andopy.ai.SkillsDialog
import java.io.File
import kotlin.concurrent.thread

/**
 * The Git screen: for the repository the open file is in, its branch, changed files and the actions
 * (commit, pull, push, branches, pull request); elsewhere, cloning a repository into the workspace.
 * Every Git call runs on a background thread behind a progress dialog.
 */
class GitDialog(
    private val activity: AppCompatActivity,
    /** Saves the open file, so Git sees what's in the editor. */
    private val saveOpenFile: () -> Unit,
    /** Shows a cloned repository in the file browser. */
    private val showFolder: (File) -> Unit,
) {
    private val handler = Handler(Looper.getMainLooper())
    private val github = GitHub(activity)

    /** Shows the repository [file] is in, or the clone screen. */
    fun show(file: File?) {
        if (android.os.Build.VERSION.SDK_INT < 26) {
            toast(activity.getString(R.string.git_needs_oreo))
            return
        }
        saveOpenFile()
        val root = file?.let { GitRepo.find(it) }
        if (root == null) showNoRepo(file) else showRepo(root)
    }

    private fun showNoRepo(file: File?) {
        val where = (if (file?.isDirectory == true) file else file?.parentFile)?.name
        AlertDialog.Builder(activity)
            .setTitle(R.string.git_title)
            .setMessage(
                (if (where != null) activity.getString(R.string.git_not_repo, where) + "\n\n" else "") +
                    activity.getString(R.string.git_clone_intro),
            )
            .setPositiveButton(R.string.git_clone) { _, _ -> showClone() }
            .setNeutralButton(R.string.git_account) { _, _ -> showAccount(null) }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    // ---- A repository --------------------------------------------------------------------------

    private class Snapshot(
        val branch: String,
        val slug: String?,
        val url: String?,
        val status: GitRepo.Status,
        val tracking: Pair<Int, Int>?,
    )

    private fun showRepo(root: File) {
        work(R.string.git_reading, {
            GitRepo.open(root).use { repo ->
                Snapshot(repo.branch, GitRepo.gitHubSlug(repo.remoteUrl), repo.remoteUrl, repo.status(), repo.tracking())
            }
        }) { snap -> showRepo(root, snap) }
    }

    private fun showRepo(root: File, s: Snapshot) {
        val box = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(8), dp(20), dp(4))
        }
        val head = buildString {
            append(s.slug ?: root.name).append('\n')
            append(activity.getString(R.string.git_on_branch, s.branch))
            s.tracking?.let { (ahead, behind) ->
                if (ahead > 0 || behind > 0) append("  ↑$ahead ↓$behind")
            }
            if (!github.signedIn && s.url != null && GitHub.isGitHubHttps(s.url)) {
                append("\n").append(activity.getString(R.string.git_no_token_hint))
            }
        }
        box.addView(text(head))
        val changes = if (s.status.isClean) activity.getString(R.string.git_clean)
        else activity.getString(R.string.git_changes, s.status.count) + "\n" + s.status.lines().take(MAX_LINES).joinToString("\n") +
            (if (s.status.count > MAX_LINES) "\n…" else "")
        box.addView(text(changes, mono = true).apply { setPadding(0, dp(8), 0, dp(8)) })

        lateinit var dialog: AlertDialog
        fun action(res: Int, enabled: Boolean = true, run: () -> Unit) {
            box.addView(TextView(activity).apply {
                setText(res)
                isEnabled = enabled
                alpha = if (enabled) 1f else 0.4f
                setTextColor(ContextCompat.getColor(activity, R.color.accent_blue))
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
                setPadding(0, dp(10), 0, dp(10))
                setOnClickListener {
                    dialog.dismiss()
                    run()
                }
            })
        }
        action(R.string.git_commit, !s.status.isClean) { showCommit(root) }
        action(R.string.git_pull, s.url != null) { pull(root, GitRepo.Prefer.NONE) }
        action(R.string.git_push, s.url != null) { push(root) }
        action(R.string.git_branches) { showBranches(root) }
        action(R.string.git_pull_request, s.slug != null) { showPullRequest(root, s) }
        action(R.string.git_discard, !s.status.isClean) { confirmDiscard(root, s.status) }
        action(R.string.git_history) { showHistory(root) }
        action(R.string.git_account) { showAccount(root) }
        action(R.string.git_clone) { showClone() }

        dialog = AlertDialog.Builder(activity)
            .setTitle(R.string.git_title)
            .setView(ScrollView(activity).apply { addView(box) })
            .setNegativeButton(R.string.close, null)
            .show()
    }

    private fun showCommit(root: File) {
        val box = form()
        val message = field(box, R.string.git_commit_message, "", multiline = true)
        val push = CheckBox(activity).apply {
            setText(R.string.git_push_after)
            isChecked = true
        }
        box.addView(push)
        AlertDialog.Builder(activity)
            .setTitle(R.string.git_commit)
            .setView(box)
            .setPositiveButton(R.string.git_commit) { _, _ ->
                val text = message.text.toString().trim().ifEmpty { "Update from Andopy" }
                work(R.string.git_committing, {
                    GitRepo.open(root).use { repo ->
                        val id = repo.commitAll(text, github.authorName.ifEmpty { github.login }, github.authorEmail)
                        val pushed = if (push.isChecked && repo.remoteUrl != null) repo.push(github.credentialsFor(repo.remoteUrl)).message else null
                        listOfNotNull(activity.getString(R.string.git_committed, id), pushed).joinToString("\n")
                    }
                }) { msg -> done(root, msg) }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun pull(root: File, prefer: GitRepo.Prefer) {
        work(R.string.git_pulling, {
            GitRepo.open(root).use { it.pull(github.credentialsFor(it.remoteUrl), prefer) }
        }) { result ->
            notifyChanged(root, result.files)
            if (result.state == GitRepo.PullState.CONFLICT) {
                AlertDialog.Builder(activity)
                    .setTitle(R.string.git_conflict_title)
                    .setMessage(result.message)
                    .setPositiveButton(R.string.git_keep_mine) { _, _ -> pull(root, GitRepo.Prefer.MINE) }
                    .setNeutralButton(R.string.git_take_theirs) { _, _ -> pull(root, GitRepo.Prefer.THEIRS) }
                    .setNegativeButton(android.R.string.cancel, null)
                    .show()
            } else {
                done(root, result.message)
            }
        }
    }

    private fun push(root: File) {
        work(R.string.git_pushing, {
            GitRepo.open(root).use { it.push(github.credentialsFor(it.remoteUrl)) }
        }) { result -> done(root, result.message) }
    }

    private fun showBranches(root: File) {
        work(R.string.git_reading, {
            GitRepo.open(root).use { repo ->
                if (repo.remoteUrl != null) runCatching { repo.fetch(github.credentialsFor(repo.remoteUrl)) }
                repo.branches()
            }
        }) { branches ->
            val labels = branches.map { b ->
                when {
                    b.current -> "● ${b.name}"
                    b.remoteOnly -> "${b.name}  " + activity.getString(R.string.git_remote_only)
                    else -> b.name
                }
            }
            AlertDialog.Builder(activity)
                .setTitle(R.string.git_branches)
                .setItems(labels.toTypedArray()) { _, which ->
                    val b = branches[which]
                    if (!b.current) {
                        work(R.string.git_switching, { GitRepo.open(root).use { it.checkout(b.name) } }) { files ->
                            notifyChanged(root, files)
                            done(root, activity.getString(R.string.git_switched, b.name))
                        }
                    }
                }
                .setPositiveButton(R.string.git_new_branch) { _, _ -> showNewBranch(root) }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }
    }

    private fun showNewBranch(root: File) {
        val box = form()
        val name = field(box, R.string.git_branch_name, "")
        AlertDialog.Builder(activity)
            .setTitle(R.string.git_new_branch)
            .setView(box)
            .setPositiveButton(R.string.git_create) { _, _ ->
                val n = name.text.toString().trim().replace(' ', '-')
                work(R.string.git_switching, { GitRepo.open(root).use { it.createBranch(n) } }) {
                    done(root, activity.getString(R.string.git_branch_created, n))
                }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun showPullRequest(root: File, s: Snapshot) {
        val slug = s.slug ?: return
        if (!github.signedIn) {
            showAccount(root)
            return
        }
        work(R.string.git_reading, {
            val base = github.defaultBranch(slug)
            val last = GitRepo.open(root).use { it.log(1).firstOrNull()?.substringAfter(' ')?.substringBeforeLast(" (") }
            base to last
        }) { (base, last) ->
            if (s.branch == base) {
                AlertDialog.Builder(activity)
                    .setTitle(R.string.git_pull_request)
                    .setMessage(activity.getString(R.string.git_pr_needs_branch, base))
                    .setPositiveButton(R.string.git_new_branch) { _, _ -> showNewBranch(root) }
                    .setNegativeButton(android.R.string.cancel, null)
                    .show()
                return@work
            }
            val box = form()
            val title = field(box, R.string.git_pr_title, last ?: s.branch)
            val body = field(box, R.string.git_pr_body, "", multiline = true)
            val baseField = field(box, R.string.git_pr_base, base)
            box.addView(text(activity.getString(R.string.git_pr_note, s.branch)))
            AlertDialog.Builder(activity)
                .setTitle(R.string.git_pull_request)
                .setView(ScrollView(activity).apply { addView(box) })
                .setPositiveButton(R.string.git_create) { _, _ ->
                    work(R.string.git_creating_pr, {
                        GitRepo.open(root).use { repo ->
                            val pushed = repo.push(github.credentialsFor(repo.remoteUrl))
                            if (!pushed.ok) throw GitRepo.GitException(pushed.message)
                        }
                        github.createPullRequest(
                            slug, title.text.toString().trim().ifEmpty { s.branch }, body.text.toString(),
                            s.branch, baseField.text.toString().trim().ifEmpty { base },
                        )
                    }) { pr ->
                        AlertDialog.Builder(activity)
                            .setTitle(activity.getString(R.string.git_pr_created, pr.number))
                            .setMessage(pr.url)
                            .setPositiveButton(R.string.git_open) { _, _ -> open(pr.url) }
                            .setNegativeButton(R.string.close, null)
                            .show()
                    }
                }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }
    }

    private fun confirmDiscard(root: File, status: GitRepo.Status) {
        AlertDialog.Builder(activity)
            .setTitle(R.string.git_discard)
            .setMessage(activity.getString(R.string.git_discard_confirm, status.lines().take(MAX_LINES).joinToString("\n")))
            .setPositiveButton(R.string.git_discard) { _, _ ->
                work(R.string.git_working, { GitRepo.open(root).use { it.discard() } }) { files ->
                    notifyChanged(root, files)
                    done(root, activity.getString(R.string.git_discarded, files.size))
                }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun showHistory(root: File) {
        work(R.string.git_reading, { GitRepo.open(root).use { it.log(50) } }) { lines ->
            AlertDialog.Builder(activity)
                .setTitle(R.string.git_history)
                .setView(ScrollView(activity).apply {
                    addView(text(lines.joinToString("\n").ifEmpty { "—" }, mono = true).apply { setPadding(dp(20), dp(8), dp(20), dp(8)) })
                })
                .setPositiveButton(R.string.close, null)
                .show()
        }
    }

    // ---- Clone and account ---------------------------------------------------------------------

    private fun showClone() {
        val box = form()
        val url = field(box, R.string.git_clone_url, "https://github.com/")
        val folder = field(box, R.string.git_clone_folder, "")
        val branch = field(box, R.string.git_clone_branch, "")
        url.setOnFocusChangeListener { _, focused ->
            if (!focused && folder.text.isBlank()) folder.setText(GitRepo.nameFromUrl(url.text.toString()))
        }
        box.addView(text(activity.getString(R.string.git_clone_note)))
        AlertDialog.Builder(activity)
            .setTitle(R.string.git_clone)
            .setView(ScrollView(activity).apply { addView(box) })
            .setPositiveButton(R.string.git_clone) { _, _ ->
                val u = url.text.toString().trim()
                val dir = File(Workspace.root(activity), folder.text.toString().trim().ifEmpty { GitRepo.nameFromUrl(u) })
                work(R.string.git_cloning, {
                    GitRepo.clone(u, dir, branch.text.toString().trim().ifEmpty { null }, github.credentialsFor(u)).use { it.root }
                }) { cloned ->
                    showFolder(cloned)
                    toast(activity.getString(R.string.git_cloned, cloned.name))
                }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun showAccount(root: File?) {
        val box = form()
        box.addView(text(
            if (github.signedIn) activity.getString(R.string.git_signed_in_as, github.login)
            else activity.getString(R.string.git_token_intro),
        ))
        box.addView(TextView(activity).apply {
            setText(R.string.git_make_token)
            setTextColor(ContextCompat.getColor(activity, R.color.accent_blue))
            setPadding(0, dp(8), 0, dp(4))
            setOnClickListener { open(GitHub.NEW_TOKEN_URL) }
        })
        val token = field(box, R.string.git_token, "").apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            if (github.signedIn) hint = activity.getString(R.string.git_token_keep)
        }
        val name = field(box, R.string.git_author_name, github.authorName)
        val email = field(box, R.string.git_author_email, github.authorEmail)
        val builder = AlertDialog.Builder(activity)
            .setTitle(R.string.git_account)
            .setView(ScrollView(activity).apply { addView(box) })
            .setPositiveButton(R.string.save) { _, _ ->
                github.authorName = name.text.toString()
                github.authorEmail = email.text.toString()
                val t = token.text.toString().trim()
                if (t.isEmpty()) {
                    root?.let { showRepo(it) }
                    return@setPositiveButton
                }
                work(R.string.git_checking_token, { github.signIn(t) }) { login ->
                    toast(activity.getString(R.string.git_signed_in_as, login))
                    root?.let { showRepo(it) }
                }
            }
            .setNegativeButton(android.R.string.cancel, null)
        if (github.signedIn) builder.setNeutralButton(R.string.git_sign_out) { _, _ -> github.signOut() }
        builder.show()
    }

    // ---- Helpers ---------------------------------------------------------------------------------

    /** Runs [block] off the main thread behind a progress dialog; errors are shown, results go to [then]. */
    private fun <T> work(label: Int, block: () -> T, then: (T) -> Unit) {
        val progress = AlertDialog.Builder(activity)
            .setView(text(activity.getString(label)).apply { setPadding(dp(24), dp(20), dp(24), dp(20)) })
            .setCancelable(false)
            .show()
        thread(name = "git", isDaemon = true) {
            val result = runCatching(block)
            handler.post {
                progress.dismiss()
                if (activity.isFinishing) return@post
                result.onSuccess(then).onFailure { e ->
                    AlertDialog.Builder(activity)
                        .setTitle(R.string.git_failed)
                        .setMessage(e.message ?: e.toString())
                        .setPositiveButton(android.R.string.ok, null)
                        .show()
                }
            }
        }
    }

    private fun done(root: File, message: String) {
        toast(message)
        showRepo(root)
    }

    /** Lets the editor reload files Git changed, and the file browser update. */
    private fun notifyChanged(root: File, files: List<String>) {
        SkillsDialog.notifyChanged(activity, *files.map { File(root, it) }.toTypedArray(), root)
    }

    private fun open(url: String) {
        runCatching { activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }
            .onFailure { toast(url) }
    }

    private fun form() = LinearLayout(activity).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(20), dp(8), dp(20), 0)
    }

    private fun field(parent: LinearLayout, label: Int, value: String, multiline: Boolean = false): EditText {
        parent.addView(TextView(activity).apply {
            setText(label)
            setPadding(0, dp(8), 0, 0)
        })
        return EditText(activity).apply {
            setText(value)
            if (multiline) {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
                minLines = 2
                maxLines = 6
            } else {
                isSingleLine = true
            }
            parent.addView(this)
        }
    }

    private fun text(s: String, mono: Boolean = false) = TextView(activity).apply {
        text = s
        setTextIsSelectable(true)
        if (mono) {
            typeface = Typeface.MONOSPACE
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
        }
    }

    private fun toast(s: String) = Toast.makeText(activity, s, Toast.LENGTH_LONG).show()

    private fun dp(v: Int) = (v * activity.resources.displayMetrics.density).toInt()

    companion object {
        private const val MAX_LINES = 40
    }
}
