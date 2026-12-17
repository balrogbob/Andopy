package io.github.balrogbob.andopy.ai

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.provider.OpenableColumns
import io.github.balrogbob.andopy.Workspace
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream

/**
 * A file the user attached to a chat message. Images and PDFs go to the model as they are (when it can
 * take them), text files are written into the message, and anything else is saved in the workspace's
 * attachments folder so programs can use it; the model is told where.
 */
class Attachment(val kind: Kind, val name: String, val path: String, val mime: String, val size: Long) {
    enum class Kind { IMAGE, PDF, TEXT, FILE }

    fun toMedia() = Media(path, mime, name)

    /** One line for the chat bubble. */
    fun label(): String = when (kind) {
        Kind.IMAGE -> "🖼 $name"
        Kind.PDF -> "📄 $name"
        Kind.TEXT -> "📎 $name"
        Kind.FILE -> "📦 $name (${MediaStore.describeSize(size)})"
    }

    fun toJson(): JSONObject = JSONObject()
        .put("kind", kind.name.lowercase()).put("name", name).put("path", path).put("mime", mime).put("size", size)

    companion object {
        fun fromJson(o: JSONObject): Attachment? {
            val kind = runCatching { Kind.valueOf(o.optString("kind").uppercase()) }.getOrNull() ?: return null
            return Attachment(kind, o.optString("name"), o.optString("path"), o.optString("mime"), o.optLong("size"))
        }
    }
}

/**
 * Where chat images, PDFs and attached text live: one folder in the app's private storage. Files here
 * belong to the chats that name them and are deleted with them.
 */
object MediaStore {
    /** Claude works best with images up to this many pixels on the long side; bigger ones are scaled down. */
    private const val MAX_IMAGE_EDGE = 1568
    private const val MAX_TEXT_BYTES = 400_000L
    private const val MAX_PDF_BYTES = 20_000_000L
    private const val MAX_FILE_BYTES = 100_000_000L

    fun dir(context: Context) = File(context.filesDir, "chat_media").apply { mkdirs() }

    private fun newFile(context: Context, ext: String) =
        File(dir(context), java.util.UUID.randomUUID().toString() + "." + ext)

    /** Whether [path] is one of ours (so deleting a chat may delete it). */
    fun owns(context: Context, path: String): Boolean =
        path.startsWith(dir(context).canonicalPath + File.separator)

    /**
     * Copies a file the user picked. Runs on a background thread. Throws an exception with a message
     * for the user when the file can't be used.
     */
    fun import(context: Context, uri: Uri): Attachment {
        val resolver = context.contentResolver
        var name = "file"
        var size = -1L
        resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                c.getString(0)?.let { name = it }
                if (!c.isNull(1)) size = c.getLong(1)
            }
        }
        val mime = resolver.getType(uri) ?: guessMime(name)

        if (mime.startsWith("image/")) {
            val bitmap = resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it) }
            if (bitmap != null) return saveImage(context, bitmap, name, preferPng = mime == "image/png")
            // An image Android can't decode is kept as a plain file below.
        }
        if (mime == "application/pdf") {
            if (size > MAX_PDF_BYTES) throw IllegalArgumentException("$name is too big to send (PDFs up to 20 MB).")
            val file = newFile(context, "pdf")
            copy(context, uri, file, MAX_PDF_BYTES)
            return Attachment(Attachment.Kind.PDF, name, file.path, mime, file.length())
        }
        if (size in 0..MAX_TEXT_BYTES || size < 0) {
            val bytes = resolver.openInputStream(uri)?.use { readUpTo(it, MAX_TEXT_BYTES.toInt() + 1) }
                ?: throw IllegalArgumentException("Couldn't open $name.")
            if (bytes.size <= MAX_TEXT_BYTES && looksLikeText(bytes)) {
                val file = newFile(context, "txt")
                file.writeBytes(bytes)
                return Attachment(Attachment.Kind.TEXT, name, file.path, mime, bytes.size.toLong())
            }
        }
        // Anything else: put it where the user's programs can open it.
        val folder = File(Workspace.root(context), "attachments").apply { mkdirs() }
        val target = unique(folder, safeName(name))
        copy(context, uri, target, MAX_FILE_BYTES)
        return Attachment(Attachment.Kind.FILE, name, target.path, mime, target.length())
    }

    /** Saves a screenshot (or any bitmap) for the model, scaled down if needed. */
    fun saveImage(context: Context, bitmap: Bitmap, name: String, preferPng: Boolean = true): Attachment {
        val scaled = scaleDown(bitmap)
        // PNG keeps text sharp; photos and very large PNGs become JPEG.
        var png = preferPng
        var file = newFile(context, if (png) "png" else "jpg")
        write(scaled, file, png)
        if (png && file.length() > 3_000_000L) {
            file.delete()
            png = false
            file = newFile(context, "jpg")
            write(scaled, file, false)
        }
        if (scaled !== bitmap) scaled.recycle()
        val mime = if (png) "image/png" else "image/jpeg"
        return Attachment(Attachment.Kind.IMAGE, name, file.path, mime, file.length())
    }

    fun deleteAll(context: Context, paths: Collection<String>) {
        for (p in paths) if (owns(context, p)) File(p).delete()
    }

    fun describeSize(bytes: Long): String = when {
        bytes >= 1_000_000 -> String.format(java.util.Locale.US, "%.1f MB", bytes / 1_000_000.0)
        bytes >= 1_000 -> "${bytes / 1_000} KB"
        else -> "$bytes bytes"
    }

    private fun write(bitmap: Bitmap, file: File, png: Boolean) {
        FileOutputStream(file).use {
            bitmap.compress(if (png) Bitmap.CompressFormat.PNG else Bitmap.CompressFormat.JPEG, if (png) 100 else 88, it)
        }
    }

    private fun scaleDown(bitmap: Bitmap): Bitmap {
        val edge = maxOf(bitmap.width, bitmap.height)
        if (edge <= MAX_IMAGE_EDGE) return bitmap
        val f = MAX_IMAGE_EDGE.toFloat() / edge
        return Bitmap.createScaledBitmap(
            bitmap, (bitmap.width * f).toInt().coerceAtLeast(1), (bitmap.height * f).toInt().coerceAtLeast(1), true,
        )
    }

    private fun copy(context: Context, uri: Uri, target: File, limit: Long) {
        val input = context.contentResolver.openInputStream(uri) ?: throw IllegalArgumentException("Couldn't open the file.")
        input.use { ins ->
            FileOutputStream(target).use { out ->
                val buf = ByteArray(64 * 1024)
                var total = 0L
                while (true) {
                    val n = ins.read(buf)
                    if (n < 0) break
                    total += n
                    if (total > limit) {
                        out.close()
                        target.delete()
                        throw IllegalArgumentException("The file is too big (over ${describeSize(limit)}).")
                    }
                    out.write(buf, 0, n)
                }
            }
        }
    }

    /** Reads at most [limit] bytes (InputStream.readNBytes needs Android 13). */
    private fun readUpTo(input: java.io.InputStream, limit: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buf = ByteArray(64 * 1024)
        while (out.size() < limit) {
            val n = input.read(buf, 0, minOf(buf.size, limit - out.size()))
            if (n < 0) break
            out.write(buf, 0, n)
        }
        return out.toByteArray()
    }

    /** Valid UTF-8 without NUL bytes. */
    internal fun looksLikeText(bytes: ByteArray): Boolean {
        if (bytes.any { it == 0.toByte() }) return false
        val decoder = Charsets.UTF_8.newDecoder()
        return try {
            decoder.decode(java.nio.ByteBuffer.wrap(bytes))
            true
        } catch (e: java.nio.charset.CharacterCodingException) {
            false
        }
    }

    private fun guessMime(name: String): String {
        val ext = name.substringAfterLast('.', "").lowercase()
        return android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext) ?: when (ext) {
            "py", "pyw", "txt", "md", "csv", "json", "toml", "ini", "cfg", "yaml", "yml", "xml", "html", "js", "kv" -> "text/plain"
            else -> "application/octet-stream"
        }
    }

    private fun safeName(name: String) =
        name.replace(Regex("[\\\\/:*?\"<>|\\x00-\\x1f]"), "_").trim().ifEmpty { "file" }.take(120)

    private fun unique(folder: File, name: String): File {
        var f = File(folder, name)
        val base = name.substringBeforeLast('.')
        val ext = name.substringAfterLast('.', "").let { if (it.isEmpty() || it == name) "" else ".$it" }
        var i = 2
        while (f.exists()) f = File(folder, "$base ($i)$ext").also { i++ }
        return f
    }
}
