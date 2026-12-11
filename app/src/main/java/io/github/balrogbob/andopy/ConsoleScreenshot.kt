package io.github.balrogbob.andopy

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.PixelCopy
import androidx.core.content.ContextCompat
import java.io.File
import java.io.FileOutputStream
import kotlin.concurrent.thread

/**
 * Screenshots of the console for the assistant. The console runs in the ":runner" process and the
 * assistant in the main one, so the assistant asks with a broadcast and the console answers with a file.
 * PixelCopy captures the whole window, OpenGL and other SurfaceViews included (Android 8+).
 */
object ConsoleScreenshot {
    private const val ACTION = "io.github.balrogbob.andopy.CONSOLE_SCREENSHOT"
    private const val EXTRA_OUT = "out"
    private const val ANSWER_MS = 8_000L

    /** A capture: [file] holds a PNG, or [error] says why there is none. [time] is when it was taken. */
    class Shot(val file: File?, val error: String?, val time: Long)

    private fun dir(context: Context) = File(context.filesDir, "console").apply { mkdirs() }

    /**
     * Asks the console for a screenshot and waits for it (background thread). Null when no console
     * answered: it isn't open, or isn't on screen.
     */
    fun request(context: Context): Shot? {
        val out = File(dir(context), "shot-${System.nanoTime()}.png")
        val err = File(out.path + ".err")
        context.sendBroadcast(Intent(ACTION).setPackage(context.packageName).putExtra(EXTRA_OUT, out.path))
        val sent = System.currentTimeMillis()
        while (System.currentTimeMillis() - sent < ANSWER_MS) {
            if (out.isFile) return Shot(out, null, out.lastModified())
            if (err.isFile) {
                val message = err.readText()
                err.delete()
                return if (message == NOT_SHOWN) null else Shot(null, message, System.currentTimeMillis())
            }
            Thread.sleep(50)
        }
        return null
    }

    private const val NOT_SHOWN = "not shown"

    /** Used by the console: answers requests while the activity is alive. */
    class Responder(private val activity: Activity, private val isShown: () -> Boolean) {
        private val main = Handler(Looper.getMainLooper())
        private val receiver = object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) {
                val path = intent.getStringExtra(EXTRA_OUT) ?: return
                // Only into our own folder.
                val out = File(path)
                if (out.parentFile?.canonicalPath != dir(activity).canonicalPath) return
                capture(out)
            }
        }

        fun register() {
            ContextCompat.registerReceiver(activity, receiver, IntentFilter(ACTION), ContextCompat.RECEIVER_NOT_EXPORTED)
        }

        fun unregister() {
            runCatching { activity.unregisterReceiver(receiver) }
        }

        private fun capture(out: File) {
            if (!isShown() || activity.isFinishing) {
                fail(out, NOT_SHOWN)
                return
            }
            val decor = activity.window.decorView
            val w = decor.width
            val h = decor.height
            if (w <= 0 || h <= 0) {
                fail(out, NOT_SHOWN)
                return
            }
            val bitmap = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                try {
                    PixelCopy.request(activity.window, bitmap, { result ->
                        if (result == PixelCopy.SUCCESS) {
                            save(bitmap, out)
                        } else {
                            bitmap.recycle()
                            fail(out, "The screen couldn't be captured (PixelCopy error $result).")
                        }
                    }, main)
                } catch (e: Exception) {
                    bitmap.recycle()
                    fail(out, "The screen couldn't be captured: ${e.message}")
                }
            } else {
                // Android 7 can only draw the views; OpenGL views come out black.
                decor.draw(Canvas(bitmap))
                save(bitmap, out)
            }
        }

        private fun save(bitmap: Bitmap, out: File) {
            thread(isDaemon = true, name = "screenshot") {
                try {
                    val tmp = File(out.path + ".tmp")
                    FileOutputStream(tmp).use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
                    tmp.renameTo(out)
                } catch (e: Exception) {
                    fail(out, "The screenshot couldn't be saved: ${e.message}")
                } finally {
                    bitmap.recycle()
                }
            }
        }

        private fun fail(out: File, message: String) {
            runCatching {
                val tmp = File(out.path + ".err.tmp")
                tmp.writeText(message)
                tmp.renameTo(File(out.path + ".err"))
            }
        }
    }
}
