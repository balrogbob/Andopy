package io.github.balrogbob.andopy

import java.io.File

/**
 * Whether a program can go all round somebody in a headset: what draws with andopy_gui can. One that only prints, or has
 * tkinter windows, can't: it's run as ever, and the headset shows that as a floating window, with its own keyboard.
 */
object Immersive {
    private val IMPORT = Regex("""^\s*(?:from\s+([\w.]+)\s+import\b|import\s+([\w., ]+))""", RegexOption.MULTILINE)
    private const val MOST = 60

    /** Looks at the program and at those of its own modules, beside it, that it brings in. */
    fun suits(script: File): Boolean {
        val waiting = ArrayDeque(listOf(script))
        val seen = mutableSetOf<String>()
        val folder = script.absoluteFile.parentFile
        while (waiting.isNotEmpty() && seen.size < MOST) {
            val file = waiting.removeFirst()
            if (!seen.add(file.path)) continue
            val text = runCatching { file.readText() }.getOrNull() ?: continue
            for (m in IMPORT.findAll(text)) {
                val names = m.groupValues[1].ifEmpty { m.groupValues[2] }.split(',')
                for (name in names.map { it.trim().substringBefore(" ").trim('.') }.filter { it.isNotEmpty() }) {
                    if (name == "andopy_gui" || name.startsWith("andopy_gui.")) return true
                    val path = File(folder, name.replace('.', '/'))
                    waiting += listOf(File(path.path + ".py"), File(path, "__init__.py")).filter { it.isFile }
                }
            }
        }
        return false
    }
}
