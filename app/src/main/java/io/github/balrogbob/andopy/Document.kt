package io.github.balrogbob.andopy

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import java.io.File

/** A file open in the editor: either in the workspace or a document picked from the device. */
sealed class Document {
    abstract val name: String
    abstract fun key(): String
    abstract fun read(context: Context): String
    abstract fun write(context: Context, text: String)

    data class Local(val file: File) : Document() {
        override val name: String get() = file.name
        override fun key() = file.absolutePath
        override fun read(context: Context) = file.readText()
        override fun write(context: Context, text: String) {
            file.parentFile?.mkdirs()
            file.writeText(text)
        }
    }

    data class External(val uri: Uri, override val name: String) : Document() {
        override fun key() = uri.toString()
        override fun read(context: Context): String =
            context.contentResolver.openInputStream(uri)?.use { it.readBytes().toString(Charsets.UTF_8) }
                ?: throw IllegalStateException("Cannot open $uri")

        override fun write(context: Context, text: String) {
            // "wt" truncates; some providers only support "w".
            val out = try {
                context.contentResolver.openOutputStream(uri, "wt")
            } catch (e: Exception) {
                context.contentResolver.openOutputStream(uri, "w")
            } ?: throw IllegalStateException("Cannot write $uri")
            out.use { it.write(text.toByteArray(Charsets.UTF_8)) }
        }
    }

    companion object {
        fun fromKey(context: Context, key: String): Document? {
            return if (key.startsWith("content:")) {
                val uri = Uri.parse(key)
                External(uri, displayName(context, uri))
            } else {
                val f = File(key)
                if (f.isFile) Local(f) else null
            }
        }

        fun displayName(context: Context, uri: Uri): String {
            try {
                context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                    ?.use { c -> if (c.moveToFirst() && !c.isNull(0)) return c.getString(0) }
            } catch (e: Exception) {
                // Fall through to the URI's last segment.
            }
            return uri.lastPathSegment?.substringAfterLast('/') ?: "untitled.py"
        }
    }
}
