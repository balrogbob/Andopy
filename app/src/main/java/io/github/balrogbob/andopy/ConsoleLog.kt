package io.github.balrogbob.andopy

import android.app.ActivityManager
import android.content.Context
import org.json.JSONObject
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

/**
 * The console's output and state, shared through files: the console runs in its own process
 * (":runner"), and the assistant, in the main process, reads them to see how a run went.
 * Only the newest run is kept, and only its last [KEEP_CHARS] characters.
 */
object ConsoleLog {
    private const val KEEP_CHARS = 200_000
    private const val FLUSH_MS = 250L

    class Snapshot(
        val runId: Long,
        val title: String,
        val path: String?,
        val mode: String,
        val running: Boolean,
        val exitCode: Int?,
        val waitingForInput: Boolean,
        val windowOpen: Boolean,
        val stoppedByUser: Boolean,
        /** Why the console stopped the program itself (a time limit the assistant set), or null. */
        val stopReason: String?,
        val text: String,
        val trimmed: Boolean,
    )

    private fun dir(context: Context) = File(context.filesDir, "console").apply { mkdirs() }

    /** The newest run, or null if nothing has run yet. A run whose process is gone counts as ended. */
    fun read(context: Context): Snapshot? {
        val d = dir(context)
        val status = runCatching { JSONObject(File(d, "status.json").readText()) }.getOrNull() ?: return null
        val text = runCatching { File(d, "log.txt").readText() }.getOrDefault("")
        val alive = status.optBoolean("running") && runnerAlive(context)
        return Snapshot(
            runId = status.optLong("id"),
            title = status.optString("title"),
            path = status.optString("path").ifEmpty { null },
            mode = status.optString("mode"),
            running = alive,
            exitCode = if (status.has("exit")) status.optInt("exit") else null,
            waitingForInput = alive && status.optBoolean("input"),
            windowOpen = alive && status.optBoolean("window"),
            stoppedByUser = status.optBoolean("stopped") || (status.optBoolean("running") && !alive),
            stopReason = status.optString("reason").ifEmpty { null },
            text = text,
            trimmed = status.optBoolean("trimmed"),
        )
    }

    private fun runnerAlive(context: Context): Boolean {
        val am = context.getSystemService(ActivityManager::class.java) ?: return true
        return am.runningAppProcesses?.any { it.processName.endsWith(":runner") } ?: true
    }

    /** Used by the console: collects output and writes it out a few times a second. */
    class Writer(context: Context, private val title: String, private val path: String?, private val mode: String) {
        private val dir = dir(context)
        private val id = System.currentTimeMillis()
        private val text = StringBuilder()
        private var trimmed = false
        private var running = true
        private var exit: Int? = null
        private var input = false
        private var window = false
        private var stopped = false
        private var reason = ""
        private val io = Executors.newSingleThreadScheduledExecutor { r -> Thread(r, "console-log").apply { isDaemon = true } }
        private var pending: ScheduledFuture<*>? = null

        init {
            writeNow()
        }

        @Synchronized
        fun append(chunk: CharSequence) {
            text.append(chunk)
            if (text.length > KEEP_CHARS) {
                text.delete(0, text.length - KEEP_CHARS)
                trimmed = true
            }
            schedule()
        }

        @Synchronized
        fun waitingForInput(waiting: Boolean) {
            if (input != waiting) {
                input = waiting
                schedule()
            }
        }

        @Synchronized
        fun windowOpen(open: Boolean) {
            if (window != open) {
                window = open
                schedule()
            }
        }

        /** The program ended; written at once. */
        fun finished(code: Int) {
            synchronized(this) {
                running = false
                exit = code
                input = false
                window = false
            }
            flushNow()
        }

        /**
         * The console was closed while the program ran, by the user or, with a [why], by the console
         * itself (e.g. a time limit); written at once.
         */
        fun stopped(why: String? = null) {
            synchronized(this) {
                if (!running) return
                running = false
                stopped = true
                if (why != null) reason = why
            }
            flushNow()
        }

        private fun schedule() {
            if (pending?.isDone == false) return
            pending = io.schedule({ writeNow() }, FLUSH_MS, TimeUnit.MILLISECONDS)
        }

        private fun flushNow() {
            pending?.cancel(false)
            writeNow()
        }

        private fun writeNow() {
            val (body, status) = synchronized(this) {
                text.toString() to JSONObject()
                    .put("id", id).put("title", title).put("path", path ?: "").put("mode", mode)
                    .put("running", running).put("input", input).put("window", window)
                    .put("stopped", stopped).put("reason", reason).put("trimmed", trimmed)
                    .apply { exit?.let { put("exit", it) } }
                    .toString()
            }
            try {
                atomicWrite(File(dir, "log.txt"), body)
                atomicWrite(File(dir, "status.json"), status)
            } catch (_: Exception) {
                // Best effort: the log only helps the assistant.
            }
        }

        private fun atomicWrite(file: File, content: String) {
            val tmp = File(file.parentFile, file.name + ".tmp")
            tmp.writeText(content)
            tmp.renameTo(file)
        }
    }
}
