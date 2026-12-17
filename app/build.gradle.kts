import java.util.zip.CRC32
import java.util.zip.ZipEntry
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

androidComponents {
    onVariants { variant ->
        variant.sources.assets?.addGeneratedSourceDirectory(packExportTemplate, PackExportTemplate::outputDir)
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
