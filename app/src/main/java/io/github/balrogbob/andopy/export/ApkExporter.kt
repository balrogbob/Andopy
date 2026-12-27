package io.github.balrogbob.andopy.export

import com.android.apksig.ApkSigner
import java.io.File
import java.io.InputStream
import java.util.zip.CRC32
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

/** What an exported app is called and how it starts. */
data class ExportOptions(
    val appName: String,
    val packageName: String,
    val versionCode: Int,
    val versionName: String,
    /** The entry script, relative to the project folder. */
    val entry: String,
    /** "auto", "portrait" or "landscape". */
    val orientation: String = "auto",
    val fullscreen: Boolean = false,
    val keepScreenOn: Boolean = false,
    /** Copy the packages installed with pip (numpy…) into the app. */
    val includePackages: Boolean = true,
    /** The CPU types to include; fewer makes a smaller APK that runs on fewer devices. */
    val abis: Set<String> = setOf("arm64-v8a", "x86_64"),
    /** For a standalone headset: it opens all round the player there (and on a phone as any app does). */
    val headset: Boolean = false,
)

/**
 * Builds a standalone APK of a Python project, offline, from three parts: the template app (see the
 * :runner module), Andopy's own APK for the Python runtime and native libraries, and the project's
 * files. The result is signed with [key]. Pure JVM code (no Android APIs), so it's tested on a PC too.
 */
class ApkExporter(
    /** Opens the template APK (a fresh stream each call). */
    private val template: () -> InputStream,
    /** Andopy's installed APK, and its split APKs if it was installed in parts. */
    private val hostApks: List<File>,
    private val projectDir: File,
    /** Where pip installed packages, or null. */
    private val sitePackages: File?,
    private val key: SigningKey,
    /** A 192×192 PNG launcher icon, or null for the template's. */
    private val icon: ByteArray? = null,
) {
    class ExportException(message: String) : Exception(message)

    /** Writes the signed APK to [out]. [progress] gets short status lines. */
    fun export(options: ExportOptions, out: File, progress: (String) -> Unit = {}) {
        validate(options)
        val unsigned = File(out.path + ".unsigned")
        try {
            ZipOutputStream(unsigned.outputStream().buffered()).use { zip ->
                val names = HashSet<String>()
                progress("Preparing the app")
                copyTemplate(zip, names, options)
                progress("Adding Python")
                copyRuntime(zip, names, options)
                progress("Adding your files")
                val listed = ArrayList<String>()
                addTree(zip, names, projectDir, APP_ASSETS, listed)
                if (options.includePackages && sitePackages != null && sitePackages.isDirectory) {
                    progress("Adding packages")
                    addTree(zip, names, sitePackages, SITE_ASSETS, listed)
                }
                put(zip, names, "assets/$FILE_LIST", listed.joinToString("\n").toByteArray(), compress = true)
                put(zip, names, "assets/$CONFIG", config(options).toByteArray(), compress = true)
            }
            progress("Signing")
            out.delete()
            ApkSigner.Builder(listOf(ApkSigner.SignerConfig.Builder("andopy", key.privateKey, listOf(key.certificate)).build()))
                .setInputApk(unsigned)
                .setOutputApk(out)
                .setMinSdkVersion(MIN_SDK)
                .setV1SigningEnabled(false)
                .setV2SigningEnabled(true)
                .setV3SigningEnabled(true)
                // Uncompressed native libraries must start on 16 KB pages (Android 15+ devices).
                .setLibraryPageAlignmentBytes(16 * 1024)
                .build()
                .sign()
        } finally {
            unsigned.delete()
        }
    }

    private fun validate(o: ExportOptions) {
        if (!PACKAGE_RE.matches(o.packageName)) {
            throw ExportException("\"${o.packageName}\" isn't a valid package name (like com.example.mygame).")
        }
        if (o.appName.isBlank()) throw ExportException("The app needs a name.")
        if (o.versionCode < 1) throw ExportException("The version code must be 1 or more.")
        if (o.abis.isEmpty()) throw ExportException("Choose at least one CPU type.")
        val entry = File(projectDir, o.entry)
        if (!entry.isFile) throw ExportException("The entry script ${o.entry} isn't in ${projectDir.path}.")
    }

    /** The settings the app reads at start (JSON, written by hand: org.json is Android-only). */
    internal fun config(o: ExportOptions): String = buildString {
        append("{\n")
        append("  \"name\": ").append(jsonString(o.appName)).append(",\n")
        append("  \"entry\": ").append(jsonString(o.entry.replace(File.separatorChar, '/'))).append(",\n")
        append("  \"orientation\": ").append(jsonString(o.orientation)).append(",\n")
        append("  \"fullscreen\": ").append(o.fullscreen).append(",\n")
        append("  \"keep_screen_on\": ").append(o.keepScreenOn).append(",\n")
        append("  \"headset\": ").append(o.headset).append("\n")
        append("}\n")
    }

    private fun jsonString(s: String) = buildString {
        append('"')
        for (c in s) {
            when {
                c == '"' -> append("\\\"")
                c == '\\' -> append("\\\\")
                c < ' ' -> append(String.format("\\u%04x", c.code))
                else -> append(c)
            }
        }
        append('"')
    }

    private fun copyTemplate(zip: ZipOutputStream, names: MutableSet<String>, o: ExportOptions) {
        var sawManifest = false
        var sawIcon = icon == null
        ZipInputStream(template().buffered()).use { input ->
            while (true) {
                val e = input.nextEntry ?: break
                if (e.isDirectory) continue
                val name = e.name
                // Signatures of the template don't apply to the new app.
                if (name.startsWith("META-INF/") && SIGNATURE_RE.matches(name)) continue
                var bytes = input.readBytes()
                when {
                    name == "AndroidManifest.xml" -> {
                        bytes = patchManifest(bytes, o)
                        sawManifest = true
                    }
                    icon != null && name.startsWith("res/") && contains(bytes, ICON_MARKER) -> {
                        bytes = icon
                        sawIcon = true
                    }
                }
                put(zip, names, name, bytes, compress = e.method != ZipEntry.STORED)
            }
        }
        if (!sawManifest) throw ExportException("The app template is damaged (no manifest).")
        if (!sawIcon) throw ExportException("The app template has no icon to replace.")
    }

    internal fun patchManifest(bytes: ByteArray, o: ExportOptions): ByteArray {
        val xml = BinaryXml(bytes)
        if (o.headset) {
            // The template's own names for these do nothing: a headset would give any app that has them the whole view.
            for ((name, real) in HEADSET_NAMES) {
                if (xml.replaceInStrings(name, real) == 0) throw ExportException("The app template is damaged ($name not found).")
            }
            val features = xml.attributes("uses-feature", BinaryXml.ATTR_NAME)
            val required = xml.attributes("uses-feature", BinaryXml.ATTR_REQUIRED)
            if (features.size == required.size) {
                features.zip(required).filter { it.first.stringValue == HEAD_TRACKING }.forEach { it.second.setBoolean(true) }
            }
        }
        if (xml.replaceInStrings(TEMPLATE_PACKAGE, o.packageName) == 0) {
            throw ExportException("The app template is damaged (package name not found).")
        }
        val code = xml.attribute("manifest", BinaryXml.ATTR_VERSION_CODE)
            ?: throw ExportException("The app template is damaged (no versionCode).")
        code.setInt(o.versionCode)
        val name = xml.attribute("manifest", BinaryXml.ATTR_VERSION_NAME)
            ?: throw ExportException("The app template is damaged (no versionName).")
        name.setString(o.versionName)
        val labels = xml.attributes("application", BinaryXml.ATTR_LABEL) + xml.attributes("activity", BinaryXml.ATTR_LABEL)
        if (labels.isEmpty()) throw ExportException("The app template is damaged (no label).")
        labels.forEach { it.setString(o.appName) }
        xml.attributes("application", BinaryXml.ATTR_DEBUGGABLE).forEach { it.setBoolean(false) }
        return xml.toByteArray()
    }

    /** Python, its standard library and the native libraries, from Andopy's own APK. */
    private fun copyRuntime(zip: ZipOutputStream, names: MutableSet<String>, o: ExportOptions) {
        var sawPython = false
        for (apk in hostApks) ZipFile(apk).use { host ->
            for (e in host.entries()) {
                if (e.isDirectory) continue
                val name = e.name
                val wanted = when {
                    name.startsWith("assets/chaquopy/") -> {
                        sawPython = true
                        true
                    }
                    // AndoC is Andopy's own compiler for pip (see app/src/main/cpp/CMakeLists.txt): exported apps don't carry it.
                    name.startsWith("lib/") -> name.split('/').getOrNull(1) in o.abis && name.substringAfterLast('/') != COMPILER_LIB
                    else -> false
                }
                if (!wanted || name in names) continue
                val bytes = host.getInputStream(e).use { it.readBytes() }
                // Native libraries are always stored: Andopy's own APK compresses them (it extracts them, for
                // AndoC), but exported apps load them from the APK, which needs them uncompressed and aligned.
                put(zip, names, name, bytes, compress = !name.startsWith("lib/") && e.method != ZipEntry.STORED)
            }
        }
        if (!sawPython) throw ExportException("Andopy's own APK has no Python runtime in it.")
    }

    /** Adds every file under [dir] as assets/[prefix]/…, listing each as [prefix]/… in [listed]. */
    private fun addTree(zip: ZipOutputStream, names: MutableSet<String>, dir: File, prefix: String, listed: MutableList<String>) {
        val base = dir.canonicalFile
        base.walkTopDown()
            .onEnter { d -> d == base || (!d.name.startsWith(".") && d.name != "__pycache__") }
            .filter { it.isFile && !it.name.startsWith(".") && !it.name.endsWith(".pyc") }
            .forEach { f ->
                val rel = f.relativeTo(base).path.replace(File.separatorChar, '/')
                val path = "$prefix/$rel"
                put(zip, names, "assets/$path", f.readBytes(), compress = true)
                listed.add(path)
            }
    }

    private fun put(zip: ZipOutputStream, names: MutableSet<String>, name: String, bytes: ByteArray, compress: Boolean) {
        if (!names.add(name)) return
        val entry = ZipEntry(name)
        entry.time = FIXED_TIME
        if (!compress) {
            entry.method = ZipEntry.STORED
            entry.size = bytes.size.toLong()
            entry.compressedSize = bytes.size.toLong()
            entry.crc = CRC32().apply { update(bytes) }.value
        } else {
            entry.method = ZipEntry.DEFLATED
        }
        zip.putNextEntry(entry)
        zip.write(bytes)
        zip.closeEntry()
    }

    companion object {
        const val TEMPLATE_PACKAGE = "io.github.balrogbob.andopy.template"
        /** What the template calls a headset's intent categories, and what they are. */
        val HEADSET_NAMES = mapOf(
            "$TEMPLATE_PACKAGE.category.HEADSET" to "com.oculus.intent.category.VR",
            "$TEMPLATE_PACKAGE.category.IMMERSIVE" to "org.khronos.openxr.intent.category.IMMERSIVE_HMD",
        )
        const val HEAD_TRACKING = "android.hardware.vr.headtracking"
        const val APP_ASSETS = "andopy_app"
        const val SITE_ASSETS = "andopy_site"
        const val FILE_LIST = "andopy_files.txt"
        const val CONFIG = "andopy_export.json"
        const val TEMPLATE_ASSET = "export/template.apk"
        /** Andopy's C compiler, a native library in its APK (not copied into exported apps). */
        const val COMPILER_LIB = "libandoc.so"
        private const val MIN_SDK = 24
        private const val FIXED_TIME = 1_262_304_000_000L // 2010-01-01, as Android build tools use
        private val ICON_MARKER = "andopy-icon-placeholder".toByteArray()
        private val SIGNATURE_RE = Regex("META-INF/[^/]+\\.(SF|RSA|DSA|EC|MF)")

        /** Two or more parts, each a letter then letters, digits or underscores. */
        val PACKAGE_RE = Regex("[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z][a-zA-Z0-9_]*)+")

        /** A package name for an app called [name]: io.github.balrogbob.andopy.app.<name>. */
        fun defaultPackage(name: String): String {
            var part = name.lowercase().replace(Regex("[^a-z0-9_]"), "")
            if (part.isEmpty() || !part[0].isLetter()) part = "app$part"
            return "io.github.balrogbob.andopy.app.$part"
        }

        internal fun contains(haystack: ByteArray, needle: ByteArray): Boolean {
            outer@ for (i in 0..haystack.size - needle.size) {
                for (j in needle.indices) if (haystack[i + j] != needle[j]) continue@outer
                return true
            }
            return false
        }
    }
}
