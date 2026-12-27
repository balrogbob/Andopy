package io.github.balrogbob.andopy.export

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.util.zip.ZipFile

class ApkExportTest {

    @Test
    fun defaultPackageNames() {
        assertEquals("io.github.balrogbob.andopy.app.mygame", ApkExporter.defaultPackage("My Game!"))
        assertEquals("io.github.balrogbob.andopy.app.app3d", ApkExporter.defaultPackage("3D"))
        assertEquals("io.github.balrogbob.andopy.app.app", ApkExporter.defaultPackage("—"))
        assertTrue(ApkExporter.PACKAGE_RE.matches(ApkExporter.defaultPackage("Snake 2")))
        assertFalse(ApkExporter.PACKAGE_RE.matches("nodots"))
        assertFalse(ApkExporter.PACKAGE_RE.matches("com.1bad"))
    }

    @Test
    fun findsMarker() {
        assertTrue(ApkExporter.contains("xxandopy-iconyy".toByteArray(), "andopy-icon".toByteArray()))
        assertFalse(ApkExporter.contains("andopy-ico".toByteArray(), "andopy-icon".toByteArray()))
    }

    @Test
    fun keyRoundTrip() {
        val dir = Files.createTempDirectory("key").toFile()
        val file = File(dir, "k.p12")
        val key = SigningKey.loadOrCreate(file, "Test, \"User\"")
        val again = SigningKey.loadOrCreate(file)
        assertEquals(key.certificate, again.certificate)
        assertEquals(95, key.fingerprint.length)
        dir.deleteRecursively()
    }

    /**
     * A full export from a real Andopy APK (CI sets ANDOPY_HOST_APK after assembleDebug, then checks
     * the result with apksigner and aapt2). Skipped when there's no APK.
     */
    @Test
    fun exportsFromHostApk() {
        val host = System.getenv("ANDOPY_HOST_APK")?.let(::File)
        assumeTrue("ANDOPY_HOST_APK not set", host != null && host.isFile)
        val out = System.getenv("ANDOPY_EXPORT_OUT")?.let(::File) ?: File.createTempFile("export", ".apk")
        val work = Files.createTempDirectory("export").toFile()
        val project = File(work, "game").apply { mkdirs() }
        File(project, "main.py").writeText("print('hello from an exported app')\n")
        File(project, "data").mkdirs()
        File(project, "data/level.txt").writeText("###\n")
        File(project, ".andopy_app.json").writeText("{}")
        val site = File(work, "site/pkg").apply { mkdirs() }.parentFile
        File(site, "pkg/__init__.py").writeText("X = 1\n")

        val template = ZipFile(host!!).use { z ->
            val e = z.getEntry("assets/" + ApkExporter.TEMPLATE_ASSET)
            assertNotNull("the template is in Andopy's assets", e)
            z.getInputStream(e).readBytes()
        }
        // The template must not carry Python or libraries itself: they come from Andopy.
        java.util.zip.ZipInputStream(template.inputStream()).use { zin ->
            while (true) {
                val e = zin.nextEntry ?: break
                assertFalse(e.name, e.name.startsWith("lib/") || e.name.startsWith("assets/chaquopy/"))
            }
        }
        val icon = tinyPng()
        val key = SigningKey.create("CI")
        ApkExporter({ template.inputStream() }, listOf(host), project, site, key, icon).export(
            ExportOptions(
                appName = "CI Game",
                packageName = "io.github.balrogbob.andopy.app.citest",
                versionCode = 3,
                versionName = "1.2",
                entry = "main.py",
                orientation = "landscape",
                fullscreen = true,
                abis = setOf("arm64-v8a"),
            ),
            out,
        ) { println("export: $it") }

        ZipFile(out).use { z ->
            val names = z.entries().toList().map { it.name }.toSet()
            assertTrue("main.py", "assets/andopy_app/main.py" in names)
            assertTrue("data", "assets/andopy_app/data/level.txt" in names)
            assertFalse("hidden files stay out", "assets/andopy_app/.andopy_app.json" in names)
            assertTrue("packages", "assets/andopy_site/pkg/__init__.py" in names)
            assertTrue("python", names.any { it.startsWith("assets/chaquopy/") })
            assertTrue("arm64 libs", names.any { it.startsWith("lib/arm64-v8a/") && it.endsWith(".so") })
            assertFalse("no x86_64", names.any { it.startsWith("lib/x86_64/") })
            assertFalse("no AndoC compiler", names.any { it.endsWith("/libandoc.so") || it.startsWith("assets/andoc/") })
            assertTrue("dex", "classes.dex" in names)
            val config = String(z.getInputStream(z.getEntry("assets/andopy_export.json")).readBytes())
            assertTrue(config, config.contains("\"orientation\": \"landscape\""))
            val manifest = BinaryXml(z.getInputStream(z.getEntry("AndroidManifest.xml")).readBytes())
            println(manifest.dump())
            assertTrue(manifest.strings.contains("io.github.balrogbob.andopy.app.citest"))
            assertFalse(manifest.strings.any { it.contains(ApkExporter.TEMPLATE_PACKAGE) })
            assertEquals("CI Game", manifest.attribute("application", BinaryXml.ATTR_LABEL)?.stringValue)
            assertEquals(3, manifest.attribute("manifest", BinaryXml.ATTR_VERSION_CODE)?.data)
        }
        println("Exported ${out.length()} bytes to $out")
        forHeadset(template, host, project, key, File(work, "headset.apk"))
        work.deleteRecursively()
    }

    /** The same game for a headset, whose own categories an ordinary app must not have. */
    private fun forHeadset(template: ByteArray, host: File, project: File, key: SigningKey, out: File) {
        fun manifest(headset: Boolean): BinaryXml {
            val exporter = ApkExporter({ template.inputStream() }, listOf(host), project, null, key)
            val options = ExportOptions("CI Game", "com.example.vr", 1, "1.0", "main.py", headset = headset,
                abis = setOf("arm64-v8a"))
            assertTrue(exporter.config(options).contains("\"headset\": $headset"))
            exporter.export(options, out)
            ZipFile(out).use { z ->
                assertNotNull("the OpenXR loader", z.getEntry("lib/arm64-v8a/libopenxr_loader.so"))
                return BinaryXml(z.getInputStream(z.getEntry("AndroidManifest.xml")).readBytes())
            }
        }
        val vr = manifest(true)
        val flat = manifest(false)
        for (name in ApkExporter.HEADSET_NAMES.values) {
            assertTrue(name, name in vr.strings)
            assertFalse(name, name in flat.strings)
        }
        for ((xml, value) in listOf(vr to -1, flat to 0)) {
            val at = xml.attributes("uses-feature", BinaryXml.ATTR_NAME).indexOfFirst { it.stringValue == ApkExporter.HEAD_TRACKING }
            assertEquals(value, xml.attributes("uses-feature", BinaryXml.ATTR_REQUIRED)[at].data)
        }
    }

    /** A 1×1 PNG. */
    private fun tinyPng(): ByteArray = java.util.Base64.getDecoder().decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    )
}
