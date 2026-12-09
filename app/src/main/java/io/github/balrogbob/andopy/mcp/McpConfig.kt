package io.github.balrogbob.andopy.mcp

import android.content.Context
import android.content.Intent
import android.util.Base64
import androidx.core.content.edit
import io.github.balrogbob.andopy.ai.SecretStore
import java.net.Inet4Address
import java.net.NetworkInterface
import java.security.SecureRandom

/** Settings for the MCP server, kept in the editor process and handed to the service in its start intent. */
data class McpConfig(
    val port: Int,
    val allowNetwork: Boolean,
    val allowRun: Boolean,
    val allowWrite: Boolean,
    val https: Boolean,
    /** Accept the token as the last part of the URL (/mcp/<token>), for clients that can't send headers. */
    val urlToken: Boolean,
    /** Public HTTPS address of a tunnel to this server, e.g. https://name.trycloudflare.com. Informational. */
    val publicUrl: String,
    val token: String,
) {
    val bindHost: String get() = if (allowNetwork) "0.0.0.0" else "127.0.0.1"

    fun toIntent(intent: Intent): Intent = intent
        .putExtra("port", port)
        .putExtra("allow_network", allowNetwork)
        .putExtra("allow_run", allowRun)
        .putExtra("allow_write", allowWrite)
        .putExtra("https", https)
        .putExtra("url_token", urlToken)
        .putExtra("public_url", publicUrl)
        .putExtra("token", token)

    /** Addresses clients can use, e.g. http://192.168.1.20:8765/mcp. */
    fun urls(): List<String> {
        val hosts = if (allowNetwork) lanAddresses() + "127.0.0.1" else listOf("127.0.0.1")
        val scheme = if (https) "https" else "http"
        return hosts.distinct().map { "$scheme://$it:$port/mcp" }
    }

    /** The URL to give a claude.ai custom connector: the tunnel address with the token in the path. */
    fun connectorUrl(): String? {
        val base = normalizePublicUrl(publicUrl) ?: return null
        return "$base/mcp/$token"
    }

    companion object {
        const val DEFAULT_PORT = 8765

        /** Accepts "name.trycloudflare.com" or a full URL; returns "https://host[:port]" or null. */
        fun normalizePublicUrl(raw: String): String? {
            var s = raw.trim().trimEnd('/')
            if (s.isEmpty()) return null
            if (!s.contains("://")) s = "https://$s"
            if (!s.startsWith("https://")) return null
            s = s.removeSuffix("/mcp")
            val host = s.removePrefix("https://").substringBefore('/')
            if (host.isEmpty() || host.contains(' ')) return null
            return "https://$host"
        }

        fun fromIntent(intent: Intent): McpConfig? {
            val token = intent.getStringExtra("token") ?: return null
            return McpConfig(
                port = intent.getIntExtra("port", DEFAULT_PORT),
                allowNetwork = intent.getBooleanExtra("allow_network", false),
                allowRun = intent.getBooleanExtra("allow_run", true),
                allowWrite = intent.getBooleanExtra("allow_write", true),
                https = intent.getBooleanExtra("https", true),
                urlToken = intent.getBooleanExtra("url_token", false),
                publicUrl = intent.getStringExtra("public_url").orEmpty(),
                token = token,
            )
        }

        private fun prefs(context: Context) = context.getSharedPreferences("andopy_mcp", Context.MODE_PRIVATE)

        fun load(context: Context): McpConfig {
            val sp = prefs(context)
            var token = SecretStore.decrypt(sp.getString("token", null))
            if (token.isEmpty()) {
                token = newToken()
                sp.edit { putString("token", SecretStore.encrypt(token)) }
            }
            return McpConfig(
                port = sp.getInt("port", DEFAULT_PORT),
                allowNetwork = sp.getBoolean("allow_network", false),
                allowRun = sp.getBoolean("allow_run", true),
                allowWrite = sp.getBoolean("allow_write", true),
                https = sp.getBoolean("https", true),
                urlToken = sp.getBoolean("url_token", false),
                publicUrl = sp.getString("public_url", "").orEmpty(),
                token = token,
            )
        }

        fun save(context: Context, config: McpConfig) {
            prefs(context).edit {
                putInt("port", config.port)
                putBoolean("allow_network", config.allowNetwork)
                putBoolean("allow_run", config.allowRun)
                putBoolean("allow_write", config.allowWrite)
                putBoolean("https", config.https)
                putBoolean("url_token", config.urlToken)
                putString("public_url", config.publicUrl)
                putString("token", SecretStore.encrypt(config.token))
            }
        }

        fun newToken(): String {
            val bytes = ByteArray(32).also { SecureRandom().nextBytes(it) }
            return Base64.encodeToString(bytes, Base64.URL_SAFE or Base64.NO_PADDING or Base64.NO_WRAP)
        }

        fun lanAddresses(): List<String> = try {
            NetworkInterface.getNetworkInterfaces().toList()
                .filter { it.isUp && !it.isLoopback }
                .flatMap { it.inetAddresses.toList() }
                .filterIsInstance<Inet4Address>()
                .filter { it.isSiteLocalAddress || it.hostAddress?.startsWith("100.") == true } // LAN or Tailscale
                .mapNotNull { it.hostAddress }
        } catch (e: Exception) {
            emptyList()
        }
    }
}
