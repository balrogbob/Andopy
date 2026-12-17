package io.github.balrogbob.andopy.ai

import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import io.github.balrogbob.andopy.Workspace
import io.github.balrogbob.andopy.git.GitHub
import io.github.balrogbob.andopy.git.GitRepo
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * The assistant's Git tools: clone a repository (or copy a library's files into the project without
 * history), see the status, commit, pull, switch or create branches, and open a pull request. Anything
 * that downloads, changes files or talks to GitHub asks the user first ([ask]; "Allow for this chat"
 * works per kind). Call from a background thread.
 */
class GitTools(
    private val context: Context,
    /** The open file, if it's a file in storage. */
    private val currentFile: () -> File?,
    /** Saves the open file (main thread), so Git sees the editor's text. */
    private val saveOpenFile: () -> Unit,
    private val ask: (kind: String, title: String, message: String) -> Boolean,
) {
    private val main = Handler(Looper.getMainLooper())
    private val github = GitHub(context)

    val tools: List<AiTool> = listOf(
        AiTool(
            CLONE,
            "Download a Git repository (GitHub or any https Git URL) into the workspace. Two uses: " +
                "(1) to work on a repository: a full clone with history, by default into a new folder in the workspace root; " +
                "(2) to use a library's source in the project (vendoring): set vendor = true, optionally with subfolder " +
                "(e.g. the package folder inside the repository), and the files are copied without Git history, by default " +
                "into the open file's folder. A relative path is relative to the open file's folder. The user is asked first. " +
                "Private GitHub repositories need the user's GitHub token. Cloning large repositories is slow on a phone.",
            schema(
                "url" to prop("string", "Repository URL, e.g. https://github.com/owner/name."),
                "path" to prop("string", "Destination folder. Defaults: the repository's name in the workspace root (clone), or in the open file's folder (vendor)."),
                "branch" to prop("string", "Branch or tag to use instead of the default branch."),
                "vendor" to prop("boolean", "Copy the files without history (for using a library). Default false."),
                "subfolder" to prop("string", "With vendor: copy only this folder (or file) of the repository, e.g. \"src/mylib\"."),
                required = listOf("url"),
            ),
        ),
        AiTool(
            STATUS,
            "Show the Git repository the open file (or path) is in: branch, remote, commits ahead/behind, changed files and recent commits.",
            schema("path" to prop("string", "A file or folder in the repository. Default: the open file.")),
        ),
        AiTool(
            COMMIT,
            "Commit every change in the open file's repository (new, changed and deleted files), optionally pushing to GitHub. The user is asked first.",
            schema(
                "message" to prop("string", "The commit message: a short summary line, then details if useful."),
                "push" to prop("boolean", "Push the branch after committing. Default false."),
                "path" to prop("string", "A file or folder in the repository. Default: the open file."),
                required = listOf("message"),
            ),
        ),
        AiTool(
            PULL,
            "Fetch and merge the current branch from the remote. Uncommitted changes must be committed first. " +
                "If both sides changed the same lines nothing is changed and the files are listed; pull again with " +
                "prefer = \"mine\" or \"theirs\" (after checking with the user). The user is asked first.",
            schema(
                "prefer" to prop("string", "\"mine\" or \"theirs\": which side wins where both changed the same lines."),
                "path" to prop("string", "A file or folder in the repository. Default: the open file."),
            ),
        ),
        AiTool(
            PUSH,
            "Push the current branch to the remote (GitHub needs the user's token). The user is asked first.",
            schema("path" to prop("string", "A file or folder in the repository. Default: the open file.")),
        ),
        AiTool(
            BRANCH,
            "Switch to a branch (local, or one on the remote), or create a new branch from the current commit and switch to it. The user is asked first.",
            schema(
                "name" to prop("string", "Branch name."),
                "create" to prop("boolean", "Create it. Default false."),
                "path" to prop("string", "A file or folder in the repository. Default: the open file."),
                required = listOf("name"),
            ),
        ),
        AiTool(
            PULL_REQUEST,
            "Open a GitHub pull request from the current branch: pushes it, then creates the pull request and returns its link. " +
                "Commit first. Needs the user's GitHub token. The user is asked first.",
            schema(
                "title" to prop("string", "Pull request title."),
                "body" to prop("string", "Description (Markdown)."),
                "base" to prop("string", "Branch to merge into. Default: the repository's default branch."),
                "path" to prop("string", "A file or folder in the repository. Default: the open file."),
                required = listOf("title"),
            ),
        ),
    )

    fun call(name: String, input: JSONObject): EditorTools.Result = try {
        if (Build.VERSION.SDK_INT < 26) {
            error(name, "Git needs Android 8.0 or newer.")
        } else {
            when (name) {
                CLONE -> clone(input)
                STATUS -> status(input)
                COMMIT -> commit(input)
                PULL -> pull(input)
                PUSH -> push(input)
                BRANCH -> branch(input)
                PULL_REQUEST -> pullRequest(input)
                else -> error(name, "Unknown tool: $name")
            }
        }
    } catch (e: GitRepo.GitException) {
        error(name, e.message ?: "Git failed.")
    } catch (e: Exception) {
        error(name, e.message ?: e.toString())
    }

    private fun clone(input: JSONObject): EditorTools.Result {
        val url = input.getString("url").trim()
        val vendor = input.optBoolean("vendor", false) || input.optString("subfolder").isNotBlank()
        val subfolder = input.optString("subfolder").trim().ifEmpty { null }
        val branch = input.optString("branch").trim().ifEmpty { null }
        val defaultName = if (vendor && subfolder != null) subfolder.trimEnd('/').substringAfterLast('/') else GitRepo.nameFromUrl(url)
        val path = input.optString("path").trim()
        val dest = when {
            path.isNotEmpty() -> resolve(path)
            vendor -> File(base() ?: Workspace.root(context), defaultName).canonicalFile
            else -> File(Workspace.root(context), defaultName).canonicalFile
        }
        val what = if (vendor) "copy ${subfolder ?: "the files"} of $url (without history)" else "clone $url"
        if (!ask(CLONE, "Let the assistant download a repository?", "It wants to $what into ${dest.path}.")) {
            return denied(CLONE, "The user didn't allow downloading $url.")
        }
        val credentials = github.credentialsFor(url)
        return if (vendor) {
            val files = GitRepo.vendor(url, dest, branch, subfolder, credentials, context.cacheDir)
            SkillsDialog.notifyChanged(context, dest)
            val listing = files.take(60).joinToString("\n") { it.relativeTo(dest.parentFile ?: dest).path } +
                if (files.size > 60) "\n… and ${files.size - 60} more" else ""
            ok("Copied ${files.size} file(s) into ${dest.path}:\n$listing", "Vendored ${dest.name} (${files.size} files)")
        } else {
            GitRepo.clone(url, dest, branch, credentials).use { repo ->
                SkillsDialog.notifyChanged(context, dest)
                val top = dest.list()?.filter { it != ".git" }?.sorted().orEmpty()
                ok(
                    "Cloned $url into ${dest.path} (branch ${repo.branch}). Top level: ${top.joinToString(", ")}.\n" +
                        "Open files there with read_file using absolute paths.",
                    "Cloned ${dest.name}",
                )
            }
        }
    }

    private fun status(input: JSONObject): EditorTools.Result = withRepo(input, STATUS) { repo ->
        val s = repo.status()
        val text = buildString {
            append("Repository: ").append(repo.root.path).append('\n')
            append("Remote: ").append(repo.remoteUrl ?: "none").append('\n')
            append("Branch: ").append(repo.branch)
            repo.tracking()?.let { (a, b) -> append(" (ahead $a, behind $b as of the last fetch)") }
            append('\n')
            append(if (s.isClean) "No uncommitted changes.\n" else "Uncommitted changes (M changed, A added, D deleted, ? new, C conflict):\n" + s.lines().take(200).joinToString("\n") + "\n")
            append("Recent commits:\n").append(repo.log(5).joinToString("\n"))
            if (!github.signedIn) append("\nThe user has no GitHub token set (needed for push, private repositories and pull requests).")
        }
        ok(text, "Git status (${repo.branch}, ${s.count} changed)")
    }

    private fun commit(input: JSONObject): EditorTools.Result {
        val message = input.getString("message").trim()
        val push = input.optBoolean("push", false)
        return withRepo(input, COMMIT) { repo ->
            val files = repo.status()
            if (files.isClean) return@withRepo error(COMMIT, "Nothing to commit: no files changed.")
            val summary = files.lines().take(30).joinToString("\n")
            if (!ask(COMMIT, "Let the assistant commit?", "Commit ${files.count} file(s) on ${repo.branch}:\n\n\"$message\"\n\n$summary")) {
                return@withRepo denied(COMMIT, "The user didn't allow the commit.")
            }
            val id = repo.commitAll(message, github.authorName.ifEmpty { github.login }, github.authorEmail)
            var text = "Committed $id on ${repo.branch} (${files.count} file(s))."
            if (push) text += "\n" + doPush(repo).first
            ok(text, "Committed $id")
        }
    }

    private fun pull(input: JSONObject): EditorTools.Result = withRepo(input, PULL) { repo ->
        val prefer = when (input.optString("prefer").lowercase()) {
            "mine", "ours" -> GitRepo.Prefer.MINE
            "theirs" -> GitRepo.Prefer.THEIRS
            else -> GitRepo.Prefer.NONE
        }
        if (!ask(PULL, "Let the assistant pull?", "Fetch and merge ${repo.branch} from ${repo.remoteUrl ?: "the remote"} into ${repo.root.name}.")) {
            return@withRepo denied(PULL, "The user didn't allow the pull.")
        }
        val result = repo.pull(github.credentialsFor(repo.remoteUrl), prefer)
        SkillsDialog.notifyChanged(context, *result.files.map { File(repo.root, it) }.toTypedArray())
        val text = result.message + if (result.files.isNotEmpty() && result.state != GitRepo.PullState.CONFLICT) {
            "\n" + result.files.take(100).joinToString("\n")
        } else ""
        if (result.state == GitRepo.PullState.CONFLICT) error(PULL, text) else ok(text, "Pulled ${repo.branch}: ${result.state.name.lowercase().replace('_', ' ')}")
    }

    private fun push(input: JSONObject): EditorTools.Result = withRepo(input, PUSH) { repo ->
        if (!ask(PUSH, "Let the assistant push?", "Push ${repo.branch} to ${repo.remoteUrl ?: "the remote"}.")) {
            return@withRepo denied(PUSH, "The user didn't allow the push.")
        }
        val (message, ok) = doPush(repo)
        if (ok) ok(message, "Pushed ${repo.branch}") else error(PUSH, message)
    }

    private fun doPush(repo: GitRepo): Pair<String, Boolean> {
        if (repo.remoteUrl == null) return "This repository has no remote to push to." to false
        val r = repo.push(github.credentialsFor(repo.remoteUrl))
        return r.message to r.ok
    }

    private fun branch(input: JSONObject): EditorTools.Result {
        val name = input.getString("name").trim()
        val create = input.optBoolean("create", false)
        return withRepo(input, BRANCH) { repo ->
            val verb = if (create) "create the branch $name and switch to it" else "switch to the branch $name"
            if (!ask(BRANCH, "Let the assistant change branches?", "It wants to $verb in ${repo.root.name}.")) {
                return@withRepo denied(BRANCH, "The user didn't allow changing branches.")
            }
            if (create) {
                repo.createBranch(name)
                ok("Created $name from ${repo.log(1).firstOrNull() ?: "the current commit"} and switched to it.", "New branch $name")
            } else {
                if (repo.remoteUrl != null) runCatching { repo.fetch(github.credentialsFor(repo.remoteUrl)) }
                val files = repo.checkout(name)
                SkillsDialog.notifyChanged(context, *files.map { File(repo.root, it) }.toTypedArray())
                ok("Switched to $name (${files.size} file(s) differ from the previous branch).", "Switched to $name")
            }
        }
    }

    private fun pullRequest(input: JSONObject): EditorTools.Result {
        val title = input.getString("title").trim()
        val body = input.optString("body")
        return withRepo(input, PULL_REQUEST) { repo ->
            val slug = GitRepo.gitHubSlug(repo.remoteUrl)
                ?: return@withRepo error(PULL_REQUEST, "The remote isn't a GitHub repository.")
            if (!github.signedIn) return@withRepo error(PULL_REQUEST, "The user hasn't added a GitHub token (menu: Git… → GitHub account).")
            val base = input.optString("base").trim().ifEmpty { github.defaultBranch(slug) }
            if (repo.branch == base) {
                return@withRepo error(PULL_REQUEST, "The current branch is $base, the base. Create a branch (git_branch with create = true), commit there, then open the pull request.")
            }
            if (!repo.status().isClean) {
                return@withRepo error(PULL_REQUEST, "There are uncommitted changes. Commit them first (git_commit) or leave them out on purpose.")
            }
            if (!ask(PULL_REQUEST, "Let the assistant open a pull request?", "Push ${repo.branch} and open a pull request into $base on $slug:\n\n$title")) {
                return@withRepo denied(PULL_REQUEST, "The user didn't allow the pull request.")
            }
            val (pushMessage, pushed) = doPush(repo)
            if (!pushed) return@withRepo error(PULL_REQUEST, pushMessage)
            val pr = github.createPullRequest(slug, title, body, repo.branch, base)
            ok("Opened pull request #${pr.number}: ${pr.url}", "Pull request #${pr.number}")
        }
    }

    // ---- helpers ------------------------------------------------------------------------------

    private fun withRepo(input: JSONObject, tool: String, block: (GitRepo) -> EditorTools.Result): EditorTools.Result {
        onMain(saveOpenFile)
        val path = input.optString("path").trim()
        val start = if (path.isNotEmpty()) resolve(path) else currentFile() ?: Workspace.root(context)
        val root = GitRepo.find(start)
            ?: return error(tool, "${start.path} isn't in a Git repository. Clone one with git_clone, or open a file inside one.")
        return GitRepo.open(root).use(block)
    }

    private fun base(): File? = currentFile()?.canonicalFile?.parentFile

    private fun resolve(path: String): File {
        val f = File(path)
        return (if (f.isAbsolute) f else File(base() ?: Workspace.root(context), path)).canonicalFile
    }

    private fun onMain(block: () -> Unit) {
        val done = CountDownLatch(1)
        main.post {
            runCatching(block)
            done.countDown()
        }
        done.await(10, TimeUnit.SECONDS)
    }

    private fun ok(text: String, title: String) = EditorTools.Result(ToolOutcome(text), title, text)

    private fun error(name: String, message: String) =
        EditorTools.Result(ToolOutcome(message, isError = true), "$name failed", message)

    private fun denied(name: String, message: String) =
        EditorTools.Result(ToolOutcome(message, isError = true), "$name: not allowed", message)

    private fun prop(type: String, description: String) = JSONObject().put("type", type).put("description", description)

    private fun schema(vararg props: Pair<String, JSONObject>, required: List<String> = emptyList()) = JSONObject().apply {
        put("type", "object")
        put("properties", JSONObject().apply { props.forEach { (k, v) -> put(k, v) } })
        put("required", JSONArray(required))
    }

    companion object {
        const val CLONE = "git_clone"
        const val STATUS = "git_status"
        const val COMMIT = "git_commit"
        const val PULL = "git_pull"
        const val PUSH = "git_push"
        const val BRANCH = "git_branch"
        const val PULL_REQUEST = "git_pull_request"
        val NAMES = setOf(CLONE, STATUS, COMMIT, PULL, PUSH, BRANCH, PULL_REQUEST)
    }
}
