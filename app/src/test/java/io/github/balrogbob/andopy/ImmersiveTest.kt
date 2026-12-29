package io.github.balrogbob.andopy

import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File
import java.nio.file.Files

class ImmersiveTest {

    @Test
    fun whatSuitsAHeadset() {
        val dir = Files.createTempDirectory("programs").toFile()
        fun put(name: String, text: String) = File(dir, name).apply { parentFile!!.mkdirs(); writeText(text) }
        put("world.py", "from andopy_gui import gl\ngl.run(gl.window('x'), print)\n")
        put("parts/__init__.py", "import os\n")
        put("parts/view.py", "from andopy_gui.maker import runtime\nruntime._app.run(None)\n")
        val programs = mapOf(
            "world.py" to true,
            put("words.py", "print('hello')\nname = input()\n").name to false,
            put("windows.py", "import tkinter as tk\ntk.Tk().mainloop()\n").name to false,
            put("main.py", "import os, world as w\nw.go()\n").name to true,
            put("deep.py", "from parts.view import play\nplay()\n").name to true,
            put("round.py", "import round\nfrom . import other\n").name to false,
            "missing.py" to false,
        )
        for ((name, suits) in programs) assertEquals(name, suits, Immersive.suits(File(dir, name)))
        dir.deleteRecursively()
    }
}
