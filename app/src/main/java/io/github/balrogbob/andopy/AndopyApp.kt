package io.github.balrogbob.andopy

import android.app.Application
import android.os.Build
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File

class AndopyApp : Application() {

    override fun onCreate() {
        super.onCreate()
        // Python only lives in the ":runner" process; the editor process stays light.
        if (isRunnerProcess()) {
            if (!Python.isStarted()) {
                Python.start(AndroidPlatform(this))
            }
        }
    }

    companion object {
        fun currentProcessName(): String {
            if (Build.VERSION.SDK_INT >= 28) return Application.getProcessName()
            return try {
                File("/proc/self/cmdline").readText().substringBefore('\u0000').trim()
            } catch (e: Exception) {
                ""
            }
        }

        fun isRunnerProcess(): Boolean = currentProcessName().endsWith(":runner")
    }
}
