package io.github.balrogbob.andopy.gui

import android.os.Handler
import android.os.Looper
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

/**
 * The channel between a Python program and the GUI shown by [GuiHost].
 *
 * Python (andopy_gui/_core.py) calls these methods from the program's thread:
 *
 * - [post] sends a batch of commands (a JSON array). They run on the UI thread, in order.
 * - [request] asks a question (a JSON object) and returns an id; [poll] waits for the answer.
 * - [nextEvent] waits for the next user event (a JSON object), such as a click.
 *
 * Every wait takes a timeout, so Python can poll in short slices and stay interruptible.
 */
class GuiBridge internal constructor(private val host: GuiHost) {

    private val handler = Handler(Looper.getMainLooper())
    private val pending = AtomicInteger()
    private val lock = Object()
    private val events = LinkedBlockingQueue<String>()
    private val results = ConcurrentHashMap<Int, String>()
    private val nextRequest = AtomicInteger()

    @Volatile
    var active = true
        internal set

    /** Runs a batch of commands on the UI thread. Never blocks; see [awaitCapacity]. */
    fun post(json: String) {
        pending.incrementAndGet()
        handler.post {
            try {
                host.execute(json)
            } finally {
                pending.decrementAndGet()
                synchronized(lock) { lock.notifyAll() }
            }
        }
    }

    /** Waits until at most [max] batches are still queued. Returns false on timeout. */
    fun awaitCapacity(max: Int, timeoutMs: Long): Boolean {
        synchronized(lock) {
            if (pending.get() > max) lock.wait(timeoutMs)
            return pending.get() <= max
        }
    }

    /** Starts a request; the answer comes from [poll] with the returned id. */
    fun request(json: String): Int {
        val id = nextRequest.incrementAndGet()
        handler.post {
            host.request(json) { answer ->
                results[id] = answer
                synchronized(lock) { lock.notifyAll() }
            }
        }
        return id
    }

    /** The answer to request [id] (a JSON object), or null if it isn't ready within the timeout. */
    fun poll(id: Int, timeoutMs: Long): String? {
        results.remove(id)?.let { return it }
        synchronized(lock) {
            results.remove(id)?.let { return it }
            lock.wait(timeoutMs)
        }
        return results.remove(id)
    }

    /** The next user event, or null if none arrives within the timeout. */
    fun nextEvent(timeoutMs: Long): String? = events.poll(timeoutMs, TimeUnit.MILLISECONDS)

    internal fun emit(event: String) {
        if (active) events.offer(event)
    }

    companion object {
        @Volatile
        private var instance: GuiBridge? = null

        /** The bridge of the console in this process, or null where no GUI can be shown (e.g. MCP runs). */
        @JvmStatic
        fun current(): GuiBridge? = instance

        internal fun install(bridge: GuiBridge?) {
            instance = bridge
        }
    }
}
