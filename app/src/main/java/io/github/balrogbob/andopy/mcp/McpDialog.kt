package io.github.balrogbob.andopy.mcp

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.os.Handler
import android.os.Looper
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.materialswitch.MaterialSwitch
import io.github.balrogbob.andopy.R
import org.json.JSONObject

/** Settings and status for the MCP server. */
object McpDialog {

    /** [beforeStart] runs before the server starts, e.g. to ask for the notification permission. */
    fun show(activity: AppCompatActivity, beforeStart: () -> Unit) {
        val saved = McpConfig.load(activity)
        var token = saved.token
        var certReset = false
        val view = activity.layoutInflater.inflate(R.layout.dialog_mcp, null)

        val enabled = view.findViewById<MaterialSwitch>(R.id.mcp_enabled)
        val network = view.findViewById<MaterialSwitch>(R.id.mcp_network)
        val allowRun = view.findViewById<MaterialSwitch>(R.id.mcp_allow_run)
        val allowWrite = view.findViewById<MaterialSwitch>(R.id.mcp_allow_write)
        val https = view.findViewById<MaterialSwitch>(R.id.mcp_https)
        val urlToken = view.findViewById<MaterialSwitch>(R.id.mcp_url_token)
        val publicUrl = view.findViewById<EditText>(R.id.mcp_public_url)
        val certRow = view.findViewById<android.view.View>(R.id.mcp_cert_row)
        val fingerprint = view.findViewById<TextView>(R.id.mcp_fingerprint)
        val port = view.findViewById<EditText>(R.id.mcp_port)
        val status = view.findViewById<TextView>(R.id.mcp_status)

        val running = McpService.isRunning(activity)
        enabled.isChecked = running
        network.isChecked = saved.allowNetwork
        allowRun.isChecked = saved.allowRun
        allowWrite.isChecked = saved.allowWrite
        https.isChecked = saved.https
        urlToken.isChecked = saved.urlToken
        publicUrl.setText(saved.publicUrl)
        fun showCert() {
            certRow.visibility = if (https.isChecked) android.view.View.VISIBLE else android.view.View.GONE
            fingerprint.visibility = certRow.visibility
            if (https.isChecked) {
                fingerprint.text = activity.getString(R.string.mcp_fingerprint, McpTls.caFingerprint(activity))
            }
        }
        https.setOnCheckedChangeListener { _, _ -> showCert() }
        showCert()
        port.setText(saved.port.toString())

        fun current() = McpConfig(
            port = port.text.toString().toIntOrNull()?.takeIf { it in 1024..65535 } ?: McpConfig.DEFAULT_PORT,
            allowNetwork = network.isChecked,
            allowRun = allowRun.isChecked,
            allowWrite = allowWrite.isChecked,
            https = https.isChecked,
            urlToken = urlToken.isChecked,
            publicUrl = publicUrl.text.toString().trim(),
            token = token,
        )

        fun showStatus() {
            val cfg = current()
            val error = McpService.lastError(activity)
            status.text = when {
                McpService.isRunning(activity) -> activity.getString(R.string.mcp_status_running, cfg.urls().joinToString("\n"))
                error != null -> error
                else -> activity.getString(R.string.mcp_status_stopped)
            }
        }
        showStatus()

        fun copy(label: String, text: String) {
            val cm = activity.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText(label, text))
            Toast.makeText(activity, R.string.copied, Toast.LENGTH_SHORT).show()
        }

        view.findViewById<Button>(R.id.mcp_copy_claude).setOnClickListener {
            val cfg = current()
            val add = "claude mcp add --transport http andopy ${cfg.urls().first()} --header \"Authorization: Bearer ${cfg.token}\""
            if (!cfg.https) {
                copy("command", add)
            } else {
                // Saves the CA certificate and points Claude Code at it (macOS/Linux shells).
                copy("commands", buildString {
                    append("# Save Andopy's certificate authority so Claude Code trusts the server\n")
                    append("cat > ~/.andopy-ca.pem <<'EOF'\n").append(McpTls.caPem(activity)).append("EOF\n")
                    append("# Claude Code must always start with this variable set: add this line to your shell profile\n")
                    append("export NODE_EXTRA_CA_CERTS=~/.andopy-ca.pem\n")
                    append(add).append('\n')
                })
            }
        }
        view.findViewById<Button>(R.id.mcp_copy_connector).setOnClickListener {
            val cfg = current()
            val url = cfg.connectorUrl()
            when {
                url == null -> publicUrl.error = activity.getString(R.string.mcp_public_url_needed)
                !cfg.urlToken -> {
                    urlToken.isChecked = true
                    Toast.makeText(activity, R.string.mcp_url_token_enabled, Toast.LENGTH_LONG).show()
                    copy("connector URL", url)
                }
                else -> copy("connector URL", url)
            }
            if (cfg.https && url != null) {
                Toast.makeText(activity, R.string.mcp_tunnel_https_hint, Toast.LENGTH_LONG).show()
            }
        }
        view.findViewById<Button>(R.id.mcp_copy_cert).setOnClickListener { copy("certificate", McpTls.caPem(activity)) }
        view.findViewById<Button>(R.id.mcp_new_cert).setOnClickListener {
            AlertDialog.Builder(activity)
                .setMessage(R.string.mcp_new_cert_confirm)
                .setPositiveButton(R.string.mcp_new_cert) { _, _ ->
                    McpTls.resetCa(activity)
                    certReset = true
                    showCert()
                    Toast.makeText(activity, R.string.mcp_new_cert_done, Toast.LENGTH_LONG).show()
                }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }
        view.findViewById<Button>(R.id.mcp_copy_json).setOnClickListener {
            val cfg = current()
            val server = JSONObject()
                .put("type", "http")
                .put("url", cfg.urls().first())
                .put("headers", JSONObject().put("Authorization", "Bearer ${cfg.token}"))
            copy("config", JSONObject().put("mcpServers", JSONObject().put("andopy", server)).toString(2))
        }
        view.findViewById<Button>(R.id.mcp_copy_token).setOnClickListener { copy("token", token) }
        view.findViewById<Button>(R.id.mcp_new_token).setOnClickListener {
            AlertDialog.Builder(activity)
                .setMessage(R.string.mcp_new_token_confirm)
                .setPositiveButton(R.string.mcp_new_token) { _, _ ->
                    token = McpConfig.newToken()
                    Toast.makeText(activity, R.string.mcp_new_token_done, Toast.LENGTH_LONG).show()
                }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }

        AlertDialog.Builder(activity)
            .setTitle(R.string.mcp_server)
            .setView(view)
            .setPositiveButton(R.string.mcp_apply) { _, _ ->
                val cfg = current()
                val changed = cfg != saved || certReset
                McpConfig.save(activity, cfg)
                val isRunning = McpService.isRunning(activity)
                when {
                    !enabled.isChecked -> if (isRunning) McpService.stop(activity)
                    isRunning && !changed -> Unit
                    else -> {
                        beforeStart()
                        if (isRunning) {
                            // Restart: the old process must exit before the new one binds the port.
                            McpService.stop(activity)
                            Handler(Looper.getMainLooper()).postDelayed({ McpService.start(activity, cfg) }, 600)
                        } else {
                            McpService.start(activity, cfg)
                        }
                        Toast.makeText(activity, R.string.mcp_started, Toast.LENGTH_SHORT).show()
                    }
                }
            }
            .setNegativeButton(R.string.close, null)
            .show()
    }
}
