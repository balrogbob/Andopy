package io.github.balrogbob.andopy.git

import org.eclipse.jgit.api.CreateBranchCommand
import org.eclipse.jgit.api.Git
import org.eclipse.jgit.api.ListBranchCommand
import org.eclipse.jgit.api.MergeResult
import org.eclipse.jgit.api.ResetCommand
import org.eclipse.jgit.api.errors.CheckoutConflictException
import org.eclipse.jgit.api.errors.TransportException
import org.eclipse.jgit.diff.DiffEntry
import org.eclipse.jgit.diff.DiffFormatter
import org.eclipse.jgit.lib.BranchTrackingStatus
import org.eclipse.jgit.lib.Config
import org.eclipse.jgit.lib.Constants
import org.eclipse.jgit.lib.ObjectId
import org.eclipse.jgit.lib.PersonIdent
import org.eclipse.jgit.lib.ProgressMonitor
import org.eclipse.jgit.lib.Repository
import org.eclipse.jgit.merge.ContentMergeStrategy
import org.eclipse.jgit.storage.file.FileBasedConfig
import org.eclipse.jgit.storage.file.WindowCacheConfig
import org.eclipse.jgit.transport.CredentialsProvider
import org.eclipse.jgit.transport.RefSpec
import org.eclipse.jgit.transport.RemoteRefUpdate
import org.eclipse.jgit.util.FS
import org.eclipse.jgit.util.SystemReader
import org.eclipse.jgit.util.io.DisabledOutputStream
import java.io.Closeable
import java.io.File

/**
 * A Git working copy in the workspace, through JGit (pure Java, so it runs on Android and is tested on
 * a PC). Only what a phone IDE needs: clone, status, commit, pull, push and branches. A pull never
 * leaves a half-merged tree: on conflicts it's undone and the files are reported, so the user can pull
 * again keeping their version or GitHub's. Every call blocks; use a background thread.
 */
class GitRepo private constructor(private val git: Git) : Closeable {
    private val repo: Repository get() = git.repository

    val root: File get() = repo.workTree

    /** The checked-out branch, or a short commit id when detached. */
    val branch: String get() = repo.branch ?: "?"

    val remoteUrl: String? get() = repo.config.getString("remote", "origin", "url")

    class Status(
        val changed: List<String>,
        val added: List<String>,
        val removed: List<String>,
        val untracked: List<String>,
        val conflicting: List<String>,
    ) {
        val isClean get() = changed.isEmpty() && added.isEmpty() && removed.isEmpty() && untracked.isEmpty() && conflicting.isEmpty()
        val count get() = changed.size + added.size + removed.size + untracked.size + conflicting.size

        /** One line per file: M changed, A added, D removed, ? new and not yet added, C conflict. */
        fun lines(): List<String> = changed.map { "M $it" } + added.map { "A $it" } + removed.map { "D $it" } +
            untracked.map { "? $it" } + conflicting.map { "C $it" }
    }

    fun status(): Status {
        val s = git.status().call()
        return Status(
            changed = (s.modified + s.changed).sorted(),
            added = s.added.sorted(),
            removed = (s.missing + s.removed).sorted(),
            untracked = s.untracked.sorted(),
            conflicting = s.conflicting.sorted(),
        )
    }

    /** Commits ahead of and behind the branch on GitHub (as of the last fetch), or null without one. */
    fun tracking(): Pair<Int, Int>? =
        BranchTrackingStatus.of(repo, branch)?.let { it.aheadCount to it.behindCount }

    /** Stages everything (new, changed and deleted files) and commits it. Returns the short commit id. */
    fun commitAll(message: String, name: String, email: String): String {
        require(message.isNotBlank()) { "The commit needs a message." }
        if (status().isClean) throw GitException("Nothing to commit: no files changed.")
        git.add().addFilepattern(".").call()
        git.add().setUpdate(true).addFilepattern(".").call()
        val who = PersonIdent(name.ifBlank { "Andopy user" }, email.ifBlank { "andopy@users.noreply.github.com" })
        val commit = git.commit().setMessage(message.trim()).setAuthor(who).setCommitter(who).call()
        return commit.id.abbreviate(7).name()
    }

    /** Throws away uncommitted changes to [paths] (all files when empty), new files included. */
    fun discard(paths: List<String> = emptyList()): List<String> {
        val status = status()
        val untracked = status.untracked.filter { paths.isEmpty() || it in paths }
        val tracked = (status.changed + status.removed + status.added + status.conflicting).filter { paths.isEmpty() || it in paths }
        if (tracked.isNotEmpty()) {
            git.reset().setRef(Constants.HEAD).apply { tracked.forEach { addPath(it) } }.call()
            git.checkout().setStartPoint(Constants.HEAD).apply { tracked.forEach { addPath(it) } }.call()
            // Files added but never committed aren't in HEAD: the checkout leaves them, so delete them.
            status.added.filter { it in tracked }.forEach { File(root, it).delete() }
        }
        untracked.forEach { File(root, it).delete() }
        return tracked + untracked
    }

    enum class PullState { UP_TO_DATE, UPDATED, MERGED, CONFLICT, NO_REMOTE_BRANCH }

    /** What a pull did; [files] are the files it changed, or the ones in conflict. */
    class PullResult(val state: PullState, val files: List<String>, val message: String)

    /** Which side wins where both changed the same lines. */
    enum class Prefer { NONE, MINE, THEIRS }

    /**
     * Fetches and merges the branch from GitHub. Uncommitted changes must be committed (or discarded)
     * first, so an undone merge can never lose work.
     */
    fun pull(credentials: CredentialsProvider?, prefer: Prefer = Prefer.NONE, progress: ProgressMonitor? = null): PullResult {
        val dirty = status()
        if (dirty.count - dirty.untracked.size > 0) {
            throw GitException("Commit or discard your changes first (${dirty.count - dirty.untracked.size} changed files).")
        }
        val name = branch
        net { git.fetch().setRemote(REMOTE).setCredentialsProvider(credentials).apply { progress?.let { setProgressMonitor(it) } }.call() }
        val remote = repo.exactRef("refs/remotes/$REMOTE/$name")
            ?: return PullResult(PullState.NO_REMOTE_BRANCH, emptyList(), "The branch $name isn't on the remote yet. Push it first.")
        val before = repo.resolve(Constants.HEAD)
        val merge = try {
            git.merge().include(remote.objectId)
            .setMessage("Merge $REMOTE/$name into $name")
            .apply {
                when (prefer) {
                    Prefer.MINE -> setContentMergeStrategy(ContentMergeStrategy.OURS)
                    Prefer.THEIRS -> setContentMergeStrategy(ContentMergeStrategy.THEIRS)
                    Prefer.NONE -> {}
                }
            }
            .call()
        } catch (e: CheckoutConflictException) {
            throw GitException("The remote changes files you haven't committed: ${e.conflictingPaths.joinToString(", ")}. Commit or delete them, then pull.")
        }
        return when (merge.mergeStatus) {
            MergeResult.MergeStatus.ALREADY_UP_TO_DATE -> PullResult(PullState.UP_TO_DATE, emptyList(), "Already up to date.")
            MergeResult.MergeStatus.FAST_FORWARD -> {
                val files = changedBetween(before, repo.resolve(Constants.HEAD))
                PullResult(PullState.UPDATED, files, "Updated ${files.size} file(s).")
            }
            MergeResult.MergeStatus.MERGED -> {
                val files = changedBetween(before, repo.resolve(Constants.HEAD))
                PullResult(PullState.MERGED, files, "Merged the remote changes (${files.size} file(s) changed).")
            }
            MergeResult.MergeStatus.CONFLICTING -> {
                val files = merge.conflicts?.keys?.sorted() ?: emptyList()
                // Undo the merge: back to the commit we had, which holds all the user's work.
                git.reset().setMode(ResetCommand.ResetType.HARD).setRef(before.name).call()
                PullResult(
                    PullState.CONFLICT, files,
                    "The same lines changed here and on the remote in: ${files.joinToString(", ")}. Nothing was changed. " +
                        "Pull again keeping your version or theirs where they clash.",
                )
            }
            else -> throw GitException("The merge failed (${merge.mergeStatus}).")
        }
    }

    class PushResult(val ok: Boolean, val message: String)

    /** Pushes the current branch to the same name on GitHub, and makes it track that branch. */
    fun push(credentials: CredentialsProvider?, progress: ProgressMonitor? = null): PushResult {
        val name = branch
        val results = net {
            git.push().setRemote(REMOTE).setCredentialsProvider(credentials)
                .setRefSpecs(RefSpec("refs/heads/$name:refs/heads/$name"))
                .apply { progress?.let { setProgressMonitor(it) } }
                .call()
        }
        val update = results.flatMap { it.remoteUpdates }.firstOrNull()
            ?: return PushResult(false, "Nothing was pushed.")
        val result = when (update.status) {
            RemoteRefUpdate.Status.OK -> PushResult(true, "Pushed $name.")
            RemoteRefUpdate.Status.UP_TO_DATE -> PushResult(true, "$name is already up to date on the remote.")
            RemoteRefUpdate.Status.REJECTED_NONFASTFORWARD, RemoteRefUpdate.Status.REJECTED_REMOTE_CHANGED ->
                PushResult(false, "The remote has commits you don't have yet. Pull first, then push.")
            else -> PushResult(false, "The push was refused (${update.status}${update.message?.let { ": $it" } ?: ""}).")
        }
        if (result.ok) track(name)
        return result
    }

    private fun track(name: String) {
        val config = repo.config
        if (config.getString("branch", name, "remote") == null) {
            config.setString("branch", name, "remote", REMOTE)
            config.setString("branch", name, "merge", "refs/heads/$name")
            config.save()
        }
    }

    class Branch(val name: String, val current: Boolean, val remoteOnly: Boolean)

    /** Local branches, then branches only on the remote (as of the last fetch). */
    fun branches(): List<Branch> {
        val current = branch
        val local = git.branchList().call().map { Repository.shortenRefName(it.name) }
        val remote = git.branchList().setListMode(ListBranchCommand.ListMode.REMOTE).call()
            .map { Repository.shortenRefName(it.name).removePrefix("$REMOTE/") }
            .filter { it != Constants.HEAD && it !in local }
        return local.sorted().map { Branch(it, it == current, false) } + remote.sorted().map { Branch(it, false, true) }
    }

    /** Fetches, so [branches] and [tracking] are current. */
    fun fetch(credentials: CredentialsProvider?) {
        net { git.fetch().setRemote(REMOTE).setCredentialsProvider(credentials).call() }
    }

    private fun <T> net(block: () -> T): T = try {
        block()
    } catch (e: TransportException) {
        throw GitException(transportMessage(e, remoteUrl ?: REMOTE))
    }

    /** Makes a branch from the current commit and switches to it. */
    fun createBranch(name: String): List<String> {
        if (!Repository.isValidRefName("refs/heads/$name")) throw GitException("\"$name\" isn't a valid branch name.")
        if (repo.exactRef("refs/heads/$name") != null) throw GitException("A branch named $name already exists.")
        git.checkout().setCreateBranch(true).setName(name).call()
        return emptyList()
    }

    /** Switches to a local branch, or to a remote one (making a local branch that tracks it). Returns changed files. */
    fun checkout(name: String): List<String> {
        val before = repo.resolve(Constants.HEAD)
        try {
            if (repo.exactRef("refs/heads/$name") != null) {
                git.checkout().setName(name).call()
            } else {
                if (repo.exactRef("refs/remotes/$REMOTE/$name") == null) throw GitException("There's no branch named $name.")
                git.checkout().setCreateBranch(true).setName(name).setStartPoint("$REMOTE/$name")
                    .setUpstreamMode(CreateBranchCommand.SetupUpstreamMode.TRACK).call()
            }
        } catch (e: CheckoutConflictException) {
            throw GitException("Commit or discard your changes to ${e.conflictingPaths.joinToString(", ")} before switching branches.")
        }
        return changedBetween(before, repo.resolve(Constants.HEAD))
    }

    /** The newest commits, one line each. */
    fun log(max: Int = 20): List<String> =
        git.log().setMaxCount(max).call().map { c ->
            "${c.id.abbreviate(7).name()} ${c.shortMessage} (${c.authorIdent.name})"
        }

    private fun changedBetween(a: ObjectId?, b: ObjectId?): List<String> {
        if (a == null || b == null || a == b) return emptyList()
        DiffFormatter(DisabledOutputStream.INSTANCE).use { f ->
            f.setRepository(repo)
            return f.scan(git.repository.parseCommit(a).tree, git.repository.parseCommit(b).tree).flatMap { d ->
                listOfNotNull(
                    d.oldPath.takeIf { it != DiffEntry.DEV_NULL },
                    d.newPath.takeIf { it != DiffEntry.DEV_NULL },
                ).distinct()
            }
        }
    }

    override fun close() = git.close()

    class GitException(message: String) : Exception(message)

    companion object {
        const val REMOTE = "origin"

        @Volatile
        private var ready = false

        /**
         * Prepares JGit for Android, once: no system or user git config (there's no git installed and
         * no home folder to read it from) and no JMX statistics (Android has no JMX).
         */
        @Synchronized
        fun setUp() {
            if (ready) return
            val parent = SystemReader.getInstance()
            SystemReader.setInstance(object : SystemReader() {
                override fun getHostname(): String = "andopy"
                override fun getenv(variable: String?): String? = parent.getenv(variable)
                override fun getProperty(key: String?): String? = parent.getProperty(key)
                override fun openUserConfig(parent: Config?, fs: FS?): FileBasedConfig = EmptyConfig(parent, fs)
                override fun openSystemConfig(parent: Config?, fs: FS?): FileBasedConfig = EmptyConfig(parent, fs)
                override fun openJGitConfig(parent: Config?, fs: FS?): FileBasedConfig = EmptyConfig(parent, fs)
                override fun getCurrentTime(): Long = System.currentTimeMillis()
                override fun getTimezone(time: Long): Int = parent.getTimezone(time)
            })
            WindowCacheConfig().apply { setExposeStatsViaJmx(false) }.install()
            ready = true
        }

        /** A config with no file behind it: loads and saves nothing. */
        private class EmptyConfig(parent: Config?, fs: FS?) : FileBasedConfig(parent, File("/dev/null"), fs) {
            override fun load() {}
            override fun save() {}
            override fun isOutdated(): Boolean = false
        }

        /** The working copy [file] is in (it or a folder above it), or null. */
        fun find(file: File): File? {
            var dir: File? = if (file.isDirectory) file else file.parentFile
            while (dir != null) {
                if (File(dir, ".git").exists()) return dir
                dir = dir.parentFile
            }
            return null
        }

        fun open(root: File): GitRepo {
            setUp()
            return GitRepo(Git.open(root))
        }

        /** Clones [url] into [dir], which must not exist or be empty. */
        fun clone(url: String, dir: File, branch: String?, credentials: CredentialsProvider?, progress: ProgressMonitor? = null): GitRepo {
            setUp()
            if (dir.exists() && (dir.list()?.isNotEmpty() == true)) throw GitException("${dir.path} already exists and isn't empty.")
            try {
                val git = Git.cloneRepository().setURI(url).setDirectory(dir).setCredentialsProvider(credentials)
                    .apply {
                        if (!branch.isNullOrBlank()) setBranch(branch)
                        progress?.let { setProgressMonitor(it) }
                    }
                    .call()
                return GitRepo(git)
            } catch (e: TransportException) {
                dir.deleteRecursively()
                throw GitException(transportMessage(e, url))
            }
        }

        /**
         * Copies a repository's files (or only [subfolder] of it) into [dest] without Git history: for
         * using a library's source in a project. Clones into [scratch] first. Returns the files copied.
         */
        fun vendor(
            url: String, dest: File, branch: String?, subfolder: String?, credentials: CredentialsProvider?, scratch: File,
            progress: ProgressMonitor? = null,
        ): List<File> {
            val tmp = File(scratch, "vendor-${System.nanoTime()}")
            try {
                clone(url, tmp, branch, credentials, progress).close()
                val from = if (subfolder.isNullOrBlank()) tmp else File(tmp, subfolder.trim('/')).canonicalFile
                if (!from.path.startsWith(tmp.canonicalPath) || !from.exists()) {
                    throw GitException("There's no $subfolder in that repository.")
                }
                val copied = ArrayList<File>()
                if (from.isFile) {
                    val target = if (dest.isDirectory) File(dest, from.name) else dest
                    from.copyTo(target, overwrite = true)
                    copied.add(target)
                } else {
                    from.walkTopDown().onEnter { it.name != ".git" }.filter { it.isFile }.forEach { f ->
                        val target = File(dest, f.relativeTo(from).path)
                        f.copyTo(target, overwrite = true)
                        copied.add(target)
                    }
                }
                return copied
            } finally {
                tmp.deleteRecursively()
            }
        }

        /** The repository's name from its URL: https://github.com/a/b.git -> b. */
        fun nameFromUrl(url: String): String =
            url.trimEnd('/').substringAfterLast('/').substringAfterLast(':').removeSuffix(".git").ifEmpty { "repo" }

        /** "owner/name" for a GitHub URL (https or ssh form), or null. */
        fun gitHubSlug(url: String?): String? {
            if (url == null) return null
            val m = Regex("github\\.com[/:]([^/]+)/([^/]+?)(\\.git)?/?$").find(url.trim()) ?: return null
            return "${m.groupValues[1]}/${m.groupValues[2]}"
        }

        fun transportMessage(e: Exception, url: String): String {
            val m = e.message.orEmpty()
            return when {
                "not authorized" in m.lowercase() || "authentication" in m.lowercase() || "401" in m ->
                    "GitHub refused the sign-in for $url. Check your token (it needs Contents read and write access to this repository)."
                "not found" in m.lowercase() || "404" in m ->
                    "No repository at $url, or it's private and your token can't see it."
                else -> "Couldn't reach $url: $m"
            }
        }
    }
}
