package io.github.balrogbob.andopy

import android.app.ActivityManager
import android.content.Context
import android.os.Process
import java.io.File

object Workspace {
    private const val EXAMPLES_VERSION = 2

    /** Folder where the user's scripts live. Visible to file managers and over USB. */
    fun root(context: Context): File {
        val base = context.getExternalFilesDir(null) ?: context.filesDir
        return File(base, "projects").apply { mkdirs() }
    }

    /** Where pip installs packages at runtime. */
    fun sitePackages(context: Context): File =
        File(context.filesDir, "site-packages").apply { mkdirs() }

    fun home(context: Context): File = File(context.filesDir, "home").apply { mkdirs() }

    fun pipCache(context: Context): File = File(context.cacheDir, "pip").apply { mkdirs() }

    /** Copies the bundled example scripts into the workspace, once per examples version. */
    fun installExamples(context: Context, prefs: Prefs) {
        if (prefs.examplesVersion >= EXAMPLES_VERSION) return
        val dest = File(root(context), "examples").apply { mkdirs() }
        val assets = context.assets
        assets.list("examples")?.forEach { name ->
            val out = File(dest, name)
            if (!out.exists()) {
                assets.open("examples/$name").use { input ->
                    out.outputStream().use { input.copyTo(it) }
                }
            }
        }
        prefs.examplesVersion = EXAMPLES_VERSION
    }

    /** Kills a leftover program process, if any. Returns true if one was found. */
    fun killRunner(context: Context): Boolean {
        val am = context.getSystemService(ActivityManager::class.java) ?: return false
        var found = false
        am.runningAppProcesses?.forEach {
            if (it.processName.endsWith(":runner")) {
                Process.killProcess(it.pid)
                found = true
            }
        }
        return found
    }

    fun isValidName(name: String): Boolean =
        name.isNotBlank() && !name.contains('/') && name != "." && name != ".."
}
