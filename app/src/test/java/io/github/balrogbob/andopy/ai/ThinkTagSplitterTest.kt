package io.github.balrogbob.andopy.ai

import org.junit.Assert.assertEquals
import org.junit.Test

class ThinkTagSplitterTest {
    private fun split(vararg chunks: String): Pair<String, String> {
        val text = StringBuilder()
        val thinking = StringBuilder()
        val splitter = ThinkTagSplitter({ text.append(it) }, { thinking.append(it) })
        chunks.forEach(splitter::feed)
        splitter.flush()
        return text.toString() to thinking.toString()
    }

    @Test
    fun plainTextPassesThrough() {
        assertEquals("hello world" to "", split("hello ", "world"))
    }

    @Test
    fun thinkSectionIsSeparated() {
        assertEquals("Answer." to "plan", split("<think>plan</think>Answer."))
    }

    @Test
    fun tagsSplitAcrossChunks() {
        assertEquals("Done" to "a b", split("<thi", "nk>a ", "b</th", "ink>", "Done"))
    }

    @Test
    fun lessThanThatIsNotATagIsKept() {
        assertEquals("if a < b: <tag>" to "", split("if a <", " b: <t", "ag>"))
    }
}
