package io.github.balrogbob.andopy.runner

import android.app.Application
import android.os.Build
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

class RunnerApp : Application() {
    override fun onCreate() {
        super.onCreate()
        // (the process that only shows a report has no use for Python)
        if (Build.VERSION.SDK_INT >= 28 && getProcessName().endsWith(":report")) return
        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
    }
}
