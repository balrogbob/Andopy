package io.github.balrogbob.andopy.git

import org.eclipse.jgit.api.Git
import org.eclipse.jgit.lib.PersonIdent
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** GitRepo against bare repositories on disk (file:// URLs): no network needed. */
class GitRepoTest {
    private lateinit var tmp: File
    private lateinit var remoteUrl: String

    @Before
    fun setUp() {
        GitRepo.setUp()
        tmp = Files.createTempDirectory("gitrepo").toFile()
        val seed = File(tmp, "seed")
        Git.init().setDirectory(seed).setInitialBranch("main").call().use { git ->
            File(seed, "main.py").writeText("a = 1\nb = 2\nc = 3\n")
            File(seed, "lib/mylib").mkdirs()
            File(seed, "lib/mylib/__init__.py").writeText("VALUE = 42\n")
            git.add().addFilepattern(".").call()
            val who = PersonIdent("Seed", "seed@example.com")
            git.commit().setMessage("Initial").setAuthor(who).setCommitter(who).call()
        }
        val remote = File(tmp, "remote.git")
        Git.cloneRepository().setURI(seed.toURI().toString()).setDirectory(remote).setBare(true).call().close()
        remoteUrl = remote.toURI().toString()
    }

    @After
    fun tearDown() {
        tmp.deleteRecursively()
    }

    private fun clone(name: String) = GitRepo.clone(remoteUrl, File(tmp, name), null, null)

    @Test
    fun cloneCommitPushPull() {
        clone("a").use { a ->
            assertEquals("main", a.branch)
            assertTrue(a.status().isClean)
            File(a.root, "main.py").appendText("d = 4\n")
            File(a.root, "new.txt").writeText("hi")
            val s = a.status()
            assertEquals(listOf("main.py"), s.changed)
            assertEquals(listOf("new.txt"), s.untracked)
            a.commitAll("Add d", "Tester", "t@example.com")
            assertTrue(a.status().isClean)
            assertEquals(1 to 0, a.tracking())
            assertTrue(a.push(null).ok)
            assertEquals(0 to 0, a.tracking())
        }
        clone("b").use { b ->
            assertTrue(File(b.root, "new.txt").isFile)
            assertTrue(b.log(1).first().contains("Add d (Tester)"))
        }
    }

    @Test
    fun pullFastForwardAndMerge() {
        val a = clone("a")
        val b = clone("b")
        File(a.root, "main.py").writeText("a = 10\nb = 2\nc = 3\n")
        a.commitAll("a changes line 1", "A", "a@x")
        a.push(null)

        val ff = b.pull(null)
        assertEquals(GitRepo.PullState.UPDATED, ff.state)
        assertEquals(listOf("main.py"), ff.files)
        assertEquals("a = 10\nb = 2\nc = 3\n", File(b.root, "main.py").readText())

        // Different lines on each side merge cleanly.
        File(a.root, "main.py").writeText("a = 10\nb = 2\nc = 30\n")
        a.commitAll("a changes line 3", "A", "a@x")
        a.push(null)
        File(b.root, "main.py").writeText("a = 100\nb = 2\nc = 3\n")
        b.commitAll("b changes line 1", "B", "b@x")
        val merged = b.pull(null)
        assertEquals(GitRepo.PullState.MERGED, merged.state)
        assertEquals("a = 100\nb = 2\nc = 30\n", File(b.root, "main.py").readText())
        assertTrue(b.push(null).ok)
        a.close()
        b.close()
    }

    @Test
    fun conflictIsUndoneThenResolved() {
        val a = clone("a")
        val b = clone("b")
        File(a.root, "main.py").writeText("a = 'theirs'\nb = 2\nc = 3\n")
        a.commitAll("theirs", "A", "a@x")
        a.push(null)
        File(b.root, "main.py").writeText("a = 'mine'\nb = 2\nc = 3\n")
        b.commitAll("mine", "B", "b@x")

        // Pushing first is refused: the remote moved on.
        assertFalse(b.push(null).ok)

        val clash = b.pull(null)
        assertEquals(GitRepo.PullState.CONFLICT, clash.state)
        assertEquals(listOf("main.py"), clash.files)
        // Nothing changed: no conflict markers, no merge in progress.
        assertEquals("a = 'mine'\nb = 2\nc = 3\n", File(b.root, "main.py").readText())
        assertTrue(b.status().isClean)

        val mine = b.pull(null, GitRepo.Prefer.MINE)
        assertEquals(GitRepo.PullState.MERGED, mine.state)
        assertEquals("a = 'mine'\nb = 2\nc = 3\n", File(b.root, "main.py").readText())
        assertTrue(b.push(null).ok)

        val theirs = a.pull(null)
        assertEquals(GitRepo.PullState.UPDATED, theirs.state)
        assertEquals("a = 'mine'\nb = 2\nc = 3\n", File(a.root, "main.py").readText())
        a.close()
        b.close()
    }

    @Test
    fun pullNeedsCommittedWork() {
        clone("a").use { a ->
            File(a.root, "main.py").appendText("x = 1\n")
            try {
                a.pull(null)
                fail("pull with uncommitted changes")
            } catch (e: GitRepo.GitException) {
                assertTrue(e.message!!.contains("Commit or discard"))
            }
            assertEquals(listOf("main.py"), a.discard())
            assertTrue(a.status().isClean)
        }
    }

    @Test
    fun branches() {
        val a = clone("a")
        a.createBranch("feature")
        assertEquals("feature", a.branch)
        File(a.root, "feature.py").writeText("print('f')\n")
        a.commitAll("Feature", "A", "a@x")
        assertNull(a.tracking())
        assertEquals(GitRepo.PullState.NO_REMOTE_BRANCH, a.pull(null).state)
        assertTrue(a.push(null).ok)
        assertEquals(0 to 0, a.tracking())

        val b = clone("b")
        b.fetch(null)
        val names = b.branches()
        assertTrue(names.any { it.name == "feature" && it.remoteOnly })
        assertTrue(names.any { it.name == "main" && it.current })
        val changed = b.checkout("feature")
        assertEquals("feature", b.branch)
        assertEquals(listOf("feature.py"), changed)
        assertTrue(File(b.root, "feature.py").isFile)
        assertEquals(listOf("feature.py"), b.checkout("main"))
        assertFalse(File(b.root, "feature.py").exists())
        try {
            b.createBranch("bad name")
            fail("invalid branch name")
        } catch (e: GitRepo.GitException) {
            // expected
        }
        a.close()
        b.close()
    }

    @Test
    fun vendorCopiesFilesWithoutHistory() {
        val project = File(tmp, "project").apply { mkdirs() }
        val dest = File(project, "mylib")
        val files = GitRepo.vendor(remoteUrl, dest, null, "lib/mylib", null, File(tmp, "scratch"))
        assertEquals(listOf(File(dest, "__init__.py")), files)
        assertEquals("VALUE = 42\n", File(dest, "__init__.py").readText())
        assertFalse(File(dest, ".git").exists())
        assertTrue(File(tmp, "scratch").listFiles().isNullOrEmpty())

        val whole = GitRepo.vendor(remoteUrl, File(project, "all"), null, null, null, File(tmp, "scratch"))
        assertEquals(2, whole.size)
        assertFalse(File(project, "all/.git").exists())
        try {
            GitRepo.vendor(remoteUrl, File(project, "x"), null, "../../etc", null, File(tmp, "scratch"))
            fail("subfolder outside the repository")
        } catch (e: GitRepo.GitException) {
            // expected
        }
    }

    @Test
    fun urls() {
        assertEquals("owner/name", GitRepo.gitHubSlug("https://github.com/owner/name.git"))
        assertEquals("owner/name", GitRepo.gitHubSlug("https://github.com/owner/name"))
        assertEquals("owner/name", GitRepo.gitHubSlug("git@github.com:owner/name.git"))
        assertNull(GitRepo.gitHubSlug("https://gitlab.com/owner/name"))
        assertEquals("name", GitRepo.nameFromUrl("https://github.com/owner/name.git/"))
        assertTrue(GitHub.isGitHubHttps("https://github.com/a/b"))
        assertFalse(GitHub.isGitHubHttps("https://github.com.evil.example/a/b"))
        assertFalse(GitHub.isGitHubHttps("http://github.com/a/b"))
    }
}
