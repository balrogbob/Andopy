package io.github.balrogbob.andopy.runner

import android.content.Context
import org.json.JSONObject
import java.io.File

/**
 * The exported program's files. The exporter puts the project under assets/andopy_app/, the pip
 * packages under assets/andopy_site/, the list of both in assets/andopy_files.txt and the settings in
 * assets/andopy_export.json. They're copied to app storage on the first start after each install or
 * update, because Python (and native extension modules) need real files.
 */
class AppFiles(private val context: Context) {
    val appDir = File(context.filesDir, "app")
    val siteDir = File(context.filesDir, "site-packages")
    val homeDir = File(context.filesDir, "home").apply { mkdirs() }

    val config: JSONObject = try {
        JSONObject(context.assets.open(CONFIG).bufferedReader().use { it.readText() })
    } catch (e: Exception) {
        JSONObject()
    }

    val entry: File get() = File(appDir, config.optString("entry", "main.py"))

    /** Copies the files out if this install hasn't yet. Runs on a background thread. */
    fun extractIfNeeded() {
        val stamp = File(context.filesDir, ".andopy_extracted")
        val installed = context.packageManager.getPackageInfo(context.packageName, 0).lastUpdateTime.toString()
        if (stamp.isFile && stamp.readText() == installed && entry.isFile) return
        // Packages come only from the APK; the program's folder may hold files it saved, which stay.
        siteDir.deleteRecursively()
        val list = context.assets.open(FILE_LIST).bufferedReader().use { it.readLines() }
        for (line in list) {
            val path = line.trim()
            if (path.isEmpty()) continue
            val target = when {
                path.startsWith("$APP_ASSETS/") -> File(appDir, path.removePrefix("$APP_ASSETS/"))
                path.startsWith("$SITE_ASSETS/") -> File(siteDir, path.removePrefix("$SITE_ASSETS/"))
                else -> continue
            }
            target.parentFile?.mkdirs()
            context.assets.open(path).use { input -> target.outputStream().use { input.copyTo(it) } }
        }
        siteDir.mkdirs()
        stamp.writeText(installed)
    }

    companion object {
        const val CONFIG = "andopy_export.json"
        const val FILE_LIST = "andopy_files.txt"
        const val APP_ASSETS = "andopy_app"
        const val SITE_ASSETS = "andopy_site"
    }
}
