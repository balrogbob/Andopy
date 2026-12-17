plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

/*
 * The template of the apps Andopy exports: one activity that runs the app's Python entry script.
 * Andopy keeps this APK (without Python and native libraries) in its assets. When exporting it
 * adds its own Python runtime and libraries, the user's project, a new package name, label, version
 * and icon, then signs the result. The package name below is replaced in every manifest string, so it
 * must not appear anywhere else.
 */
android {
    namespace = "io.github.balrogbob.andopy.runner"
    compileSdk = 36

    defaultConfig {
        applicationId = "io.github.balrogbob.andopy.template"
        minSdk = 24
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"

        ndk {
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            // Keep the placeholder icon byte for byte so the exporter can find and replace it.
            isCrunchPngs = false
            // No signing config: Andopy signs each exported app with the user's own key.
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    jvmToolchain(17)
}

chaquopy {
    defaultConfig {
        // Must match :app: exported apps run on the Python runtime copied from Andopy's own APK.
        version = "3.13"
    }
}

dependencies {
    implementation(project(":core"))
    implementation("androidx.core:core-ktx:1.16.0")
    implementation("androidx.appcompat:appcompat:1.7.1")
}
