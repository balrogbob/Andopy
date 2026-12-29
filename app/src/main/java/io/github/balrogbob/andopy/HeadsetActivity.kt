package io.github.balrogbob.andopy

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.WindowManager
import io.github.balrogbob.andopy.gui.Headset
import java.io.File

/**
 * Runs a program as the console does, but in a headset: its 3D view goes all round the player (see andopy_gui.vr). The
 * manifest gives it the headset's intent category. Nothing of the console can be seen there, so what went wrong, if
 * something did, is kept for the editor to show ([takeError]) when it's back.
 */
class HeadsetActivity : ConsoleActivity() {
    override val inHeadset get() = true

    override fun onCreate(savedInstanceState: Bundle?) {
        errorFile(this).delete()
        missingFile(this).delete()
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        Headset.show(this)
        super.onCreate(savedInstanceState)
    }

    override fun onEnded(code: Int, errors: String, missing: String) {
        if (code != 0) errorFile(this).writeText(errors.ifBlank { getString(R.string.program_finished, code) })
        if (missing.isNotEmpty()) missingFile(this).writeText(missing)
        // Back to the editor's panel, as it was.
        packageManager.getLaunchIntentForPackage(packageName)?.let { startActivity(it) }
        finish()
    }

    companion object {
        private fun errorFile(context: Context) = File(context.cacheDir, "headset-error.txt")

        private fun missingFile(context: Context) = File(context.cacheDir, "headset-missing.txt")

        /** What the last program in the headset ended with, once, if it was an error. */
        fun takeError(context: Context): String? = take(errorFile(context))

        /** The packages it lacked, separated by spaces, once, if that was why. */
        fun takeMissing(context: Context): String? = take(missingFile(context))

        private fun take(file: File): String? {
            if (!file.isFile) return null
            return runCatching { file.readText() }.getOrNull().also { file.delete() }
        }

        /** The same run as an [intent] for the console, in the headset. */
        fun of(context: Context, intent: Intent): Intent =
            Intent(context, HeadsetActivity::class.java).setAction(Intent.ACTION_MAIN).putExtras(intent)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
}
