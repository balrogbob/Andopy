package io.github.balrogbob.andopy.ai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class SkillsTest {
    @Test
    fun parsesFrontMatter() {
        val s = Skills.parse("file", "---\nname: gui\nsummary: The toolkit: alpha, frames.\n---\n# Title\n\nBody text.\n")
        assertEquals("gui", s.name)
        assertEquals("The toolkit: alpha, frames.", s.summary)
        assertEquals("# Title\n\nBody text.", s.body)
    }

    @Test
    fun withoutFrontMatterUsesFileNameAndFirstLine() {
        val s = Skills.parse("basics", "# Basics\r\n\r\nFirst real line.\r\nMore.")
        assertEquals("basics", s.name)
        assertEquals("First real line.", s.summary)
    }

    @Test
    fun readsByNameAndReportsUnknown() {
        val skills = listOf(Skill("packages", "How to install.", "Use the pip screen."))
        assertEquals("Use the pip screen.", Skills.read(skills, "Packages.md").text)
        val missing = Skills.read(skills, "nope")
        assertTrue(missing.isError)
        assertTrue(missing.text.contains("packages"))
    }

    @Test
    fun catalogListsSummariesAndTheFolder() {
        val mine = Skill("b", "second", "", file = File("/w/skills/b.md"))
        val text = Skills.catalog(listOf(Skill("a", "first", ""), mine), "/w/skills")
        assertTrue(text.contains("read_skill"))
        assertTrue(text.contains("\n- a: first\n- b (the user's): second"))
        assertTrue(text.contains("/w/skills"))
        assertEquals("", Skills.catalog(emptyList(), null))
    }

    @Test
    fun descriptionWorksAsSummary() {
        val s = Skills.parse("x", "---\nname: \"other\"\ndescription: Use for sprites.\n---\nBody")
        assertEquals("other", s.name)
        assertEquals("Use for sprites.", s.summary)
        assertEquals("other", Skills.declaredName("---\nname: other\n---\n"))
        assertNull(Skills.declaredName("# no front matter"))
    }

    @Test
    fun sanitizesNames() {
        assertEquals("my-game-helpers", Skills.sanitize("  My Game Helpers.md "))
        assertEquals("a_b-c", Skills.sanitize("a_b/../c"))
        assertNull(Skills.sanitize("../"))
    }

    @Test
    fun folderSkillsReadTheirFilesButNothingOutside() {
        val root = kotlin.io.path.createTempDirectory("skills").toFile()
        try {
            val dir = File(root, "tools").apply { mkdirs() }
            File(dir, "SKILL.md").writeText("---\nsummary: Tools.\n---\nUse helper.py.")
            File(dir, "lib").mkdirs()
            File(dir, "lib/helper.py").writeText("X = 1\n")
            File(root, "secret.txt").writeText("no")
            val skill = Skill("tools", "Tools.", "Use helper.py.", dir = dir)
            val main = Skills.read(listOf(skill), "tools")
            assertTrue(main.text, main.text.contains("lib/helper.py") && main.text.contains(dir.path))
            assertEquals("X = 1\n", Skills.read(listOf(skill), "tools", "lib/helper.py").text)
            assertTrue(Skills.read(listOf(skill), "tools", "../secret.txt").isError)
            assertTrue(Skills.read(listOf(skill), "tools", "missing.py").isError)
            assertNull(Skills.inside(dir, "../secret.txt"))
        } finally {
            root.deleteRecursively()
        }
    }

    /** Every bundled guide has front matter with a name matching its file and a one-line summary. */
    @Test
    fun bundledGuidesAreWellFormed() {
        val dir = listOf(File("src/main/assets/skills"), File("app/src/main/assets/skills")).first { it.isDirectory }
        val files = dir.listFiles { f -> f.name.endsWith(".md") }!!.sortedBy { it.name }
        assertTrue(files.size >= 4)
        for (f in files) {
            val s = Skills.parse("?", f.readText())
            assertEquals(f.name.removeSuffix(".md"), s.name)
            assertTrue("${f.name} summary", s.summary.length in 40..400)
            assertFalse("${f.name} body", s.body.startsWith("---"))
        }
    }
}
