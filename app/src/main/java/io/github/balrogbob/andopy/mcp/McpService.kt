package io.github.balrogbob.andopy.mcp

import android.app.ActivityManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.os.Process
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import fi.iki.elonen.NanoHTTPD
import io.github.balrogbob.andopy.MainActivity
import io.github.balrogbob.andopy.R
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException

/**
 * Hosts the MCP server in its own ":mcp" process as a foreground service, so it keeps running
 * while the user works in other apps and shows a notification the whole time it is reachable.
 * Stopping the service ends the process, which also ends any Python program it was running.
 */
class McpService : Service() {

    private var server: McpHttpServer? = null
    private var config: McpConfig? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var wifiLock: WifiManager.WifiLock? = null
    private var lastActivity = ""

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        val cfg = intent?.let { McpConfig.fromIntent(it) }
        if (cfg == null) {
            stopSelf()
            return START_NOT_STICKY
        }
        startInForeground(getString(R.string.mcp_starting))

        server?.stop()
        server = null
        config = cfg
        try {
            val python = PythonExecutor(applicationContext)
            val tools = McpTools(applicationContext, cfg, python)
            val s = McpHttpServer(cfg, tools, appVersion()) { activity ->
                lastActivity = activity
                updateNotification()
            }
            if (cfg.https) {
                val hosts = if (cfg.allowNetwork) McpConfig.lanAddresses() else emptyList()
                s.makeSecure(McpTls.serverSocketFactory(applicationContext, hosts), null)
            }
            s.start(NanoHTTPD.SOCKET_READ_TIMEOUT, true)
            server = s
            writeStatus(this, running = true, urls = cfg.urls(), error = null)
            acquireLocks(cfg)
            updateNotification()
        } catch (e: Exception) {
            // IOException for a busy port; GeneralSecurityException if the certificate can't be made.
            writeStatus(this, running = false, urls = emptyList(), error = getString(R.string.mcp_error_start, cfg.port, e.message ?: e.toString()))
            stopSelf()
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        server?.stop()
        server = null
        releaseLocks()
        val status = readStatus(this)
        writeStatus(this, running = false, urls = emptyList(), error = status.optString("error").ifEmpty { null })
        super.onDestroy()
        // End the process so a runaway Python program can't outlive the server.
        Process.killProcess(Process.myPid())
    }

    private fun startInForeground(text: String) {
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0
        ServiceCompat.startForeground(this, NOTIFICATION_ID, buildNotification(text), type)
    }

    private fun updateNotification() {
        val cfg = config ?: return
        val where = cfg.urls().first().substringAfter("://").removeSuffix("/mcp")
        val text = if (lastActivity.isEmpty()) where else "$where · $lastActivity"
        getSystemService(NotificationManager::class.java)?.notify(NOTIFICATION_ID, buildNotification(text))
    }

    private fun buildNotification(text: String): android.app.Notification {
        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 26 && nm?.getNotificationChannel(CHANNEL_ID) == null) {
            nm?.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, getString(R.string.mcp_channel), NotificationManager.IMPORTANCE_LOW),
            )
        }
        val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), flags)
        val stop = PendingIntent.getService(this, 1, Intent(this, McpService::class.java).setAction(ACTION_STOP), flags)
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.mcp_running))
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(open)
            .addAction(0, getString(R.string.stop), stop)
            .build()
    }

    @Suppress("DEPRECATION")
    private fun acquireLocks(cfg: McpConfig) {
        releaseLocks()
        wakeLock = getSystemService(PowerManager::class.java)
            ?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "andopy:mcp")
            ?.apply { setReferenceCounted(false); acquire() }
        if (cfg.allowNetwork) {
            // Keeps Wi-Fi awake with the screen off so network clients stay connected.
            wifiLock = (applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager)
                ?.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "andopy:mcp")
                ?.apply { setReferenceCounted(false); acquire() }
        }
    }

    private fun releaseLocks() {
        wakeLock?.takeIf { it.isHeld }?.release()
        wifiLock?.takeIf { it.isHeld }?.release()
        wakeLock = null
        wifiLock = null
    }

    private fun appVersion(): String = try {
        packageManager.getPackageInfo(packageName, 0).versionName ?: "0"
    } catch (e: Exception) {
        "0"
    }

    companion object {
        private const val ACTION_STOP = "io.github.balrogbob.andopy.MCP_STOP"
        private const val CHANNEL_ID = "mcp"
        private const val NOTIFICATION_ID = 1

        fun start(context: Context, config: McpConfig) {
            writeStatus(context, running = false, urls = emptyList(), error = null)
            ContextCompat.startForegroundService(context, config.toIntent(Intent(context, McpService::class.java)))
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, McpService::class.java))
        }

        /** True while the server's process is alive and reports itself running. */
        fun isRunning(context: Context): Boolean {
            val am = context.getSystemService(ActivityManager::class.java) ?: return false
            val alive = am.runningAppProcesses?.any { it.processName.endsWith(":mcp") } == true
            return alive && readStatus(context).optBoolean("running")
        }

        fun lastError(context: Context): String? = readStatus(context).optString("error").ifEmpty { null }

        private fun statusFile(context: Context) = File(context.filesDir, "mcp_status.json")

        private fun readStatus(context: Context): JSONObject = try {
            JSONObject(statusFile(context).readText())
        } catch (e: Exception) {
            JSONObject()
        }

        private fun writeStatus(context: Context, running: Boolean, urls: List<String>, error: String?) {
            val o = JSONObject().put("running", running).put("urls", JSONArray(urls))
            if (error != null) o.put("error", error)
            try {
                statusFile(context).writeText(o.toString())
            } catch (e: IOException) {
                // Status is informational only.
            }
        }
    }
}
