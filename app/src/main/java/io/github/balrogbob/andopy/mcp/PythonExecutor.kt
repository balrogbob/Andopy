package io.github.balrogbob.andopy.mcp

import android.content.Context
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import io.github.balrogbob.andopy.Workspace
import org.json.JSONObject
import java.io.File
import java.util.concurrent.Callable
import java.util.concurrent.ExecutionException
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException

/**
 * Runs Python for MCP clients inside the MCP service's process. One program runs at a time.
 * A program that ignores KeyboardInterrupt after its timeout blocks further runs until the
 * user restarts the server (which ends the process).
 */
class PythonExecutor(private val context: Context) {

    class Result(val exitCode: Int, val stdout: String, val stderr: String, val truncated: Boolean, val timedOut: Boolean)

    private val executor = Executors.newSingleThreadExecutor { r -> Thread(r, "mcp-python").apply { isDaemon = true } }

    @Volatile
    var stuck = false
        private set

    private val runner: PyObject by lazy {
        if (!Python.isStarted()) Python.start(AndroidPlatform(context.applicationContext))
        Workspace.exportToPython(context)
        Python.getInstance().getModule("andopy_runner")
    }

    fun run(code: String?, script: File?, args: List<String>, stdin: String?, timeoutSeconds: Int): Result {
        val root = Workspace.root(context)
        return execute(timeoutSeconds) {
            runner.callAttr(
                "run_capture", code, script?.absolutePath, args.toTypedArray(), stdin,
                Workspace.sitePackages(context).absolutePath, Workspace.home(context).absolutePath,
                root.absolutePath, root.absolutePath,
            ).toString()
        }
    }

    fun pip(args: List<String>, timeoutSeconds: Int): Result = execute(timeoutSeconds) {
        runner.callAttr(
            "pip_capture", args.toTypedArray(), Workspace.sitePackages(context).absolutePath,
            Workspace.home(context).absolutePath, Workspace.pipCache(context).absolutePath,
        ).toString()
    }

    private fun execute(timeoutSeconds: Int, call: () -> String): Result {
        if (stuck) {
            throw IllegalStateException(
                "An earlier program is still running and did not respond to KeyboardInterrupt. " +
                    "Restart the MCP server in Andopy to end it.",
            )
        }
        val future = executor.submit(Callable { call() })
        val json = try {
            future.get(timeoutSeconds.toLong(), TimeUnit.SECONDS)
        } catch (e: TimeoutException) {
            interrupt()
            try {
                future.get(GRACE_SECONDS, TimeUnit.SECONDS)
            } catch (e2: TimeoutException) {
                stuck = true
                executor.execute { stuck = false } // runs once the program finally ends
                return Result(-1, "", "Timed out after $timeoutSeconds s and could not be interrupted.", false, true)
            }
        } catch (e: ExecutionException) {
            throw IllegalStateException(e.cause?.message ?: e.toString(), e.cause)
        }
        val o = JSONObject(json)
        return Result(
            o.optInt("exit_code"), o.optString("stdout"), o.optString("stderr"),
            o.optBoolean("truncated"), timedOut = false,
        ).let { r ->
            // A run that ended because of our interrupt is reported as a timeout.
            if (future.isDone && interrupted) {
                interrupted = false
                Result(r.exitCode, r.stdout, r.stderr + "\n[Timed out after $timeoutSeconds s]", r.truncated, true)
            } else {
                r
            }
        }
    }

    @Volatile
    private var interrupted = false

    private fun interrupt() {
        interrupted = true
        // Needs the GIL, so call from a separate thread rather than the busy one.
        Thread {
            try {
                runner.callAttr("interrupt")
            } catch (e: Throwable) {
                // The program may have just finished.
            }
        }.start()
    }

    companion object {
        private const val GRACE_SECONDS = 5L
    }
}
