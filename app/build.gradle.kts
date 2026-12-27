import org.gradle.api.DefaultTask
import org.gradle.api.GradleException
import org.gradle.api.file.ConfigurableFileCollection
import org.gradle.api.file.DirectoryProperty
import org.gradle.api.provider.Property
import org.gradle.api.tasks.Input
import org.gradle.api.tasks.InputDirectory
import org.gradle.api.tasks.InputFiles
import org.gradle.api.tasks.Internal
import org.gradle.api.tasks.OutputDirectory
import org.gradle.api.tasks.Optional
import org.gradle.api.tasks.TaskAction
import java.security.MessageDigest
import java.util.zip.CRC32
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

android {
    namespace = "io.github.balrogbob.andopy"
    compileSdk = 36

    defaultConfig {
        applicationId = "io.github.balrogbob.andopy"
        minSdk = 24
        targetSdk = 36
        // CI builds count up with the run number, so each new APK installs as an update.
        versionCode = System.getenv("GITHUB_RUN_NUMBER")?.toIntOrNull()?.plus(100) ?: 4
        versionName = "0.4.0"

        ndk {
            // Chaquopy ships Python 3.12+ for 64-bit ABIs only.
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
    }

    // Release signing comes from environment variables (set by CI from repository secrets):
    // ANDOPY_KEYSTORE (path to the .jks file), ANDOPY_KEYSTORE_PASSWORD, ANDOPY_KEY_ALIAS, ANDOPY_KEY_PASSWORD.
    val releaseKeystore = System.getenv("ANDOPY_KEYSTORE")?.let { file(it) }?.takeIf { it.isFile }
    signingConfigs {
        // A fixed, public debug key (committed on purpose). Every debug build, local or CI, is signed
        // with it, so a newer debug APK installs over an older one without wiping the app's data.
        getByName("debug") {
            storeFile = file("debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
        if (releaseKeystore != null) {
            create("release") {
                storeFile = releaseKeystore
                storePassword = System.getenv("ANDOPY_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ANDOPY_KEY_ALIAS")
                keyPassword = System.getenv("ANDOPY_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            // Python code calls into Kotlin classes by reflection, so keep shrinking off.
            isMinifyEnabled = false
            // Without a release key (e.g. local builds), fall back to the debug key so the APK still installs.
            signingConfig = signingConfigs.findByName("release") ?: signingConfigs.getByName("debug")
        }
    }

    // Native code: Andopy's audio library (miniaudio), loaded from Python with ctypes.
    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
            version = "3.22.1"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
        isCoreLibraryDesugaringEnabled = true
    }

    packaging {
        // Native libraries are extracted to nativeLibraryDir instead of run from the APK. AndoC (libandoc.so, built
        // from CMakeLists.txt) is a compiler that pip runs as a program, and Android runs only extracted files.
        jniLibs {
            useLegacyPackaging = true
        }
        resources.excludes += listOf(
            "META-INF/{AL2.0,LGPL2.1}",
            "META-INF/DEPENDENCIES",
            "META-INF/LICENSE.md",
            "META-INF/NOTICE.md",
            "META-INF/INDEX.LIST",
            "META-INF/versions/9/module-info.class",
            "META-INF/versions/*/module-info.class",
        )
    }
}

kotlin {
    jvmToolchain(17)
}

chaquopy {
    defaultConfig {
        version = "3.13"
        pip {
            // pip itself is bundled so users can install pure-Python packages at runtime.
            install("pip")
        }
        // pip reads its own files from disk, so keep it extracted rather than inside the APK.
        extractPackages("pip")
    }
}

/**
 * The template of exported apps: the :runner APK without the parts each export copies from Andopy's own
 * APK (Python in assets/chaquopy, native libraries in lib/), which keeps Andopy small.
 */
abstract class PackExportTemplate : DefaultTask() {
    @get:InputFile
    abstract val template: RegularFileProperty

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun pack() {
        val out = outputDir.get().file("export/template.apk").asFile
        out.parentFile.mkdirs()
        ZipInputStream(template.get().asFile.inputStream().buffered()).use { input ->
            ZipOutputStream(out.outputStream().buffered()).use { zip ->
                while (true) {
                    val e = input.nextEntry ?: break
                    if (e.isDirectory || e.name.startsWith("lib/") || e.name.startsWith("assets/chaquopy/")) continue
                    val bytes = input.readBytes()
                    val copy = ZipEntry(e.name)
                    copy.time = 1_262_304_000_000L
                    if (e.method == ZipEntry.STORED) {
                        copy.method = ZipEntry.STORED
                        copy.size = bytes.size.toLong()
                        copy.compressedSize = bytes.size.toLong()
                        copy.crc = CRC32().apply { update(bytes) }.value
                    }
                    zip.putNextEntry(copy)
                    zip.write(bytes)
                    zip.closeEntry()
                }
            }
        }
    }
}

val packExportTemplate = tasks.register<PackExportTemplate>("packExportTemplate") {
    dependsOn(":runner:assembleRelease")
    template.set(rootProject.layout.projectDirectory.file("runner/build/outputs/apk/release/runner-release-unsigned.apk"))
}

/**
 * AndoC's resources for the device: one zip per CPU type, with the layout tools/android-resources.sh writes for a
 * checkout. Per CPU type: AndoC's headers (include/), the NDK's C library headers (sysroot/), its stub libraries and
 * start files for API 24, AndoC's helper library (lib/), and Python's headers from Chaquopy's target artifact
 * (python/include/python3.13). VERSION holds a hash of the zips, so the app extracts them again when they change.
 * The zips are written deterministically, so the task is incremental.
 */
abstract class PackAndocResources : DefaultTask() {
    /** AndoC's own headers: its include/ folder. */
    @get:Optional
    @get:InputDirectory
    abstract val andocInclude: DirectoryProperty

    /** AndoC's archives per CPU type (<arch>/libandoc_rt.a and the others), when tools/build_andoc_rt.py has run. */
    @get:Optional
    @get:InputDirectory
    abstract val andocLib: DirectoryProperty

    /** The Android NDK. Its files are not hashed; its revision is the input. */
    @get:Internal
    abstract val ndkDir: DirectoryProperty

    @get:Input
    abstract val ndkRevision: Property<String>

    /** The NDK's host folder: linux-x86_64, darwin-x86_64 or windows-x86_64. */
    @get:Input
    abstract val hostTag: Property<String>

    /** Chaquopy's target artifacts, one per CPU type (each file name contains its CPU type). */
    @get:InputFiles
    abstract val pythonTargets: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun pack() {
        val out = outputDir.get().asFile.resolve("andoc")
        out.deleteRecursively()
        out.mkdirs()
        val digest = MessageDigest.getInstance("SHA-256")
        val prebuilt = ndkDir.get().asFile.resolve("toolchains/llvm/prebuilt/${hostTag.get()}")
        val sysroot = prebuilt.resolve("sysroot")
        for ((abi, arch) in PackAndocResources.ABI_ARCH) {
            val triple = "$arch-linux-android"
            val libDir = sysroot.resolve("usr/lib/$triple/${PackAndocResources.API}")
            if (!libDir.isDirectory) throw GradleException("The NDK has no API ${PackAndocResources.API} libraries for $triple")
            val stage = temporaryDir.resolve(abi)
            stage.deleteRecursively()
            stage.mkdirs()

            andocInclude.orNull?.asFile?.takeIf { it.isDirectory }?.let { inc ->
                inc.copyPlaced(stage.resolve("include"))
                for (d in PackAndocResources.WINDOWS_HEADERS) stage.resolve("include/$d").deleteRecursively()
            }

            // Headers: everything except the other CPU types' arch-specific folders.
            for (e in sysroot.resolve("usr/include").listFiles().orEmpty()) {
                if (e.name.contains("-linux-android") && e.name != triple) continue
                e.copyPlaced(stage.resolve("sysroot/$triple/usr/include/${e.name}"))
            }
            // Stub shared libraries and start files for the API level.
            for (f in libDir.listFiles().orEmpty()) {
                if (f.name.endsWith(".so") || (f.name.startsWith("crt") && f.name.endsWith(".o"))) {
                    f.copyPlaced(stage.resolve("sysroot/$triple/usr/lib/$triple/${PackAndocResources.API}/${f.name}"))
                }
            }
            for (f in PackAndocResources.START_FILES) {
                libDir.resolve(f).copyPlaced(stage.resolve("lib/$arch/$f"))
            }

            // Helper routines: AndoC's own build when the checkout has one, else the NDK's compiler-rt builtins.
            val own = andocLib.orNull?.asFile?.resolve("$arch/libandoc_rt.a")?.takeIf { it.isFile }
            val rt = own ?: prebuilt.resolve("lib/clang").listFiles().orEmpty()
                .map { it.resolve("lib/linux/libclang_rt.builtins-$arch-android.a") }
                .firstOrNull { it.isFile }
                ?: throw GradleException("The NDK has no helper library for $arch")
            rt.copyPlaced(stage.resolve("lib/$arch/libandoc_rt.a"))
            // The C23 library functions that Android's C library lacks, and the C++ runtime and library.
            for (f in PackAndocResources.ARCHIVES) {
                andocLib.orNull?.asFile?.resolve("$arch/$f")?.takeIf { it.isFile }
                    ?.copyPlaced(stage.resolve("lib/$arch/$f"))
            }

            // Python's headers, from Chaquopy's target for this CPU type.
            val target = pythonTargets.files.singleOrNull { it.name.contains(abi) }
                ?: throw GradleException("No Chaquopy Python target for $abi")
            ZipFile(target).use { z ->
                for (e in z.entries().toList()) {
                    if (e.isDirectory || !e.name.startsWith("include/python3.13/")) continue
                    val dest = stage.resolve("python/" + e.name)
                    dest.parentFile.mkdirs()
                    z.getInputStream(e).use { input -> dest.outputStream().use { input.copyTo(it) } }
                }
            }

            val zip = out.resolve("res-$abi.zip")
            writeZip(stage, zip)
            digest.update(abi.toByteArray())
            digest.update(zip.readBytes())
        }
        out.resolve("VERSION").writeText(digest.digest().joinToString("") { "%02x".format(it) }.take(16) + "\n")
    }

    /** A file or folder copied to [dest], creating its parent folders. */
    private fun File.copyPlaced(dest: File) {
        dest.parentFile.mkdirs()
        if (isDirectory) copyRecursively(dest, overwrite = true) else copyTo(dest, overwrite = true)
    }

    /** Every file under [dir], in name order with fixed timestamps: the same input gives the same bytes. */
    private fun writeZip(dir: File, zipFile: File) {
        val files = dir.walkTopDown().filter { it.isFile }
            .sortedBy { it.relativeTo(dir).invariantSeparatorsPath }
            .toList()
        ZipOutputStream(zipFile.outputStream().buffered()).use { zip ->
            for (f in files) {
                val entry = ZipEntry(f.relativeTo(dir).invariantSeparatorsPath)
                entry.time = PackAndocResources.FIXED_TIME
                zip.putNextEntry(entry)
                f.inputStream().use { it.copyTo(zip) }
                zip.closeEntry()
            }
        }
    }

    companion object {
        const val API = 24
        const val FIXED_TIME = 1_262_304_000_000L // 2010-01-01, as Android build tools use
        /** Android CPU type -> the NDK's triple prefix. */
        val ABI_ARCH: Map<String, String> = linkedMapOf("arm64-v8a" to "aarch64", "x86_64" to "x86_64")
        /** Folders of AndoC's include/ that only its Windows targets use. */
        val WINDOWS_HEADERS = listOf("windows", "posix")
        val ARCHIVES = listOf("libandoc_c23.a", "libandocxx.a", "libandocstd.a")
        val START_FILES = listOf("crtbegin_dynamic.o", "crtend_android.o", "crtbegin_so.o", "crtend_so.o")
    }
}

// The Python build the app runs (Chaquopy's plugin version 17.2.0 uses 3.13.16-0), and the NDK's host folder.
val chaquopyPythonBuild = "3.13.16-0"
val ndkHostTag: String = System.getProperty("os.name").let {
    when {
        it.startsWith("Mac") -> "darwin-x86_64"
        it.startsWith("Windows") -> "windows-x86_64"
        else -> "linux-x86_64"
    }
}

// AndoC's sources: the andoc/ git submodule. Without it these resources are not built (see CMakeLists.txt too).
val andocDir: File = file("src/main/cpp/andoc")
val andocSdk = androidComponents.sdkComponents
val andocResources = tasks.register<PackAndocResources>("packAndocResources") {
    val sdk = andocSdk
    andocInclude.set(andocDir.resolve("include"))
    // Optional inputs must be left unset rather than point at a missing folder (Gradle rejects those).
    listOf(andocDir.resolve("lib"), layout.buildDirectory.dir("andoc-rt/lib").get().asFile)
        .firstOrNull { it.isDirectory }?.let { andocLib.set(it) }
    ndkDir.set(sdk.ndkDirectory)
    ndkRevision.set(sdk.ndkDirectory.map { dir ->
        dir.file("source.properties").asFile.takeIf { it.isFile }?.readText() ?: ""
    })
    hostTag.set(ndkHostTag)
    pythonTargets.from(PackAndocResources.ABI_ARCH.keys.map { abi ->
        configurations.detachedConfiguration(
            dependencies.create("com.chaquo.python:target:$chaquopyPythonBuild:$abi@zip"))
    })
    outputDir.set(layout.buildDirectory.dir("generated/andoc/assets"))
    onlyIf { andocDir.resolve("include/stddef.h").isFile }
}

/**
 * The OpenXR loader for standalone headsets (Khronos's own build of it), which andopy_gui.vr opens by name. Its AAR
 * keeps the libraries where only a C++ build finds them, so they're taken out for the APK here.
 */
abstract class UnpackOpenXr : DefaultTask() {
    @get:InputFiles
    abstract val aar: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun unpack() {
        val out = outputDir.get().asFile
        out.deleteRecursively()
        ZipFile(aar.singleFile).use { zip ->
            for (abi in listOf("arm64-v8a", "x86_64")) {
                val name = "prefab/modules/openxr_loader/libs/android.$abi/libopenxr_loader.so"
                val e = zip.getEntry(name) ?: throw GradleException("$name isn't in ${aar.singleFile}")
                val to = out.resolve("$abi/libopenxr_loader.so")
                to.parentFile.mkdirs()
                zip.getInputStream(e).use { input -> to.outputStream().use { input.copyTo(it) } }
            }
        }
    }
}

val openXrLoader = tasks.register<UnpackOpenXr>("unpackOpenXr") {
    aar.from(configurations.detachedConfiguration(
        dependencies.create("org.khronos.openxr:openxr_loader_for_android:1.1.41@aar")))
    outputDir.set(layout.buildDirectory.dir("generated/openxr/jniLibs"))
}

androidComponents {
    onVariants { variant ->
        variant.sources.jniLibs?.addGeneratedSourceDirectory(openXrLoader, UnpackOpenXr::outputDir)
        variant.sources.assets?.addGeneratedSourceDirectory(packExportTemplate, PackExportTemplate::outputDir)
        variant.sources.assets?.addGeneratedSourceDirectory(andocResources, PackAndocResources::outputDir)
    }
}

dependencies {
    implementation(project(":core"))

    // Signs the apps Andopy exports (the same library as Android's apksigner).
    implementation("com.android.tools.build:apksig:8.13.0")

    // Git (clone, commit, pull, push, branches) in pure Java. The 5.13 line runs on Android 8+;
    // newer JGit needs Java runtime APIs Android doesn't have.
    implementation("org.eclipse.jgit:org.eclipse.jgit:5.13.5.202508271544-r")

    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.5")

    implementation("androidx.core:core-ktx:1.16.0")
    implementation("androidx.appcompat:appcompat:1.7.1")
    implementation("androidx.activity:activity-ktx:1.10.1")
    implementation("androidx.recyclerview:recyclerview:1.4.0")
    implementation("androidx.drawerlayout:drawerlayout:1.2.0")
    implementation("com.google.android.material:material:1.12.0")

    // Official Anthropic SDK, for the Claude assistant.
    implementation("com.anthropic:anthropic-java:3.16.0")

    // Small embedded HTTP server for the MCP server.
    implementation("org.nanohttpd:nanohttpd:2.3.1")

    // Creates the certificates for the MCP server's HTTPS.
    implementation("org.bouncycastle:bcpkix-jdk18on:1.87")

    implementation(platform("io.github.Rosemoe.sora-editor:bom:0.23.6"))
    implementation("io.github.Rosemoe.sora-editor:editor")
    implementation("io.github.Rosemoe.sora-editor:language-textmate")

    testImplementation("junit:junit:4.13.2")
}
