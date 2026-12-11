package io.github.balrogbob.andopy

import android.os.Handler
import android.os.Looper
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/**
 * Connects the Python program's stdin/stdout/stderr to the console UI.
 *
 * Python calls [write] and [readLine] from its own thread (see andopy_runner.py).
 * Output is batched and delivered to [sink] on the main thread.
 */
class ConsoleBridge(private val sink: (List<Chunk>) -> Unit) {

    class Chunk(val text: CharSequence, val isErr: Boolean)

    private val input = LinkedBlockingQueue<String>()
    private val lock = Object()
    private val pending = ArrayList<Pair<StringBuilder, Boolean>>()
    private var pendingChars = 0
    private var flushScheduled = false
    private val mainHandler = Handler(Looper.getMainLooper())

    /** True while the program is blocked waiting for a line of input. */
    @Volatile
    var waitingForInput = false
        private set

    var onInputStateChanged: ((Boolean) -> Unit)? = null

    private val flushRunnable = Runnable { flush() }

    /** Called from Python. */
    fun write(text: String, isErr: Boolean) {
        synchronized(lock) {
            // Back-pressure: don't let a runaway print loop exhaust memory.
            while (pendingChars > MAX_PENDING_CHARS) {
                lock.wait(50)
            }
            val last = pending.lastOrNull()
            if (last != null && last.second == isErr) {
                last.first.append(text)
            } else {
                pending.add(StringBuilder(text) to isErr)
            }
            pendingChars += text.length
            if (!flushScheduled) {
                flushScheduled = true
                mainHandler.postDelayed(flushRunnable, FLUSH_DELAY_MS)
            }
        }
    }

    /**
     * Called from Python. Returns a line ending in "\n", "" for end of input,
     * or null if nothing was typed within [timeoutMs].
     */
    fun readLine(timeoutMs: Int): String? {
        setWaiting(true)
        val line = input.poll(timeoutMs.toLong(), TimeUnit.MILLISECONDS)
        if (line != null) setWaiting(false)
        return line
    }

    /** Called from the UI with a line typed by the user (without the newline). */
    fun submitLine(line: String) {
        input.put(line + "\n")
    }

    /** Signals end of input (like Ctrl-D). */
    fun submitEof() {
        input.put("")
    }

    /** Called on the main thread to deliver any buffered output immediately. */
    fun flush() {
        val chunks: List<Chunk>
        synchronized(lock) {
            mainHandler.removeCallbacks(flushRunnable)
            flushScheduled = false
            if (pending.isEmpty()) return
            chunks = pending.map { Chunk(it.first, it.second) }
            pending.clear()
            pendingChars = 0
            lock.notifyAll()
        }
        sink(chunks)
    }

    private fun setWaiting(waiting: Boolean) {
        if (waitingForInput == waiting) return
        waitingForInput = waiting
        mainHandler.post {
            if (waiting) flush()
            onInputStateChanged?.invoke(waiting)
        }
    }

    companion object {
        private const val FLUSH_DELAY_MS = 30L
        private const val MAX_PENDING_CHARS = 256 * 1024
    }
}
