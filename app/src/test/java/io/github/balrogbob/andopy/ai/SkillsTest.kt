package io.github.balrogbob.andopy.ai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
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
    fun catalogListsSummaries() {
        val text = Skills.catalog(listOf(Skill("a", "first", ""), Skill("b", "second", "")), withTool = true)
        assertTrue(text.contains("read_skill"))
        assertTrue(text.contains("\n- a: first\n- b: second"))
        assertEquals("", Skills.catalog(emptyList(), withTool = true))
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
