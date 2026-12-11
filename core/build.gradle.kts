plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}

// Shared by Andopy and the template of exported apps (:runner): the Android side of andopy_gui
// (the Tk widget host, OpenGL surfaces) and the console bridge Python writes to.
android {
    namespace = "io.github.balrogbob.andopy.core"
    compileSdk = 36

    defaultConfig {
        minSdk = 24
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    implementation("androidx.core:core-ktx:1.16.0")
    implementation("androidx.appcompat:appcompat:1.7.1")
    implementation("androidx.recyclerview:recyclerview:1.4.0")

    testImplementation("junit:junit:4.13.2")
}
