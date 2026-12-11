package io.github.balrogbob.andopy.mcp

import fi.iki.elonen.NanoHTTPD
import org.json.JSONException
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.security.MessageDigest

/**
 * A minimal MCP server using the Streamable HTTP transport: JSON-RPC messages are POSTed to
 * /mcp and answered with plain JSON. It is stateless (no sessions) and offers no server-to-client
 * stream, so GET returns 405 as the specification allows.
 */
class McpHttpServer(
    private val config: McpConfig,
    private val tools: McpTools,
    private val version: String,
    private val onActivity: (String) -> Unit,
) : NanoHTTPD(config.bindHost, config.port) {

    override fun serve(session: IHTTPSession): Response {
        val path = session.uri.trimEnd('/')
        val pathToken = path.removePrefix("/mcp/").takeIf { path.startsWith("/mcp/") && !it.contains('/') }
        if (path != "/mcp" && pathToken == null) {
            return text(Response.Status.NOT_FOUND, "Not found. The MCP endpoint is /mcp.")
        }
        if (pathToken != null && !config.urlToken) {
            return text(Response.Status.NOT_FOUND, "Not found. Turn on \"Allow token in URL\" in Andopy to use this address.")
        }

        // Protection against DNS rebinding: browsers send Origin, MCP clients normally don't.
        session.headers["origin"]?.let { origin ->
            if (!isLocalOrigin(origin)) return text(Response.Status.FORBIDDEN, "Origin not allowed.")
        }
        if (!authorized(session.headers["authorization"], pathToken)) {
            return text(Response.Status.UNAUTHORIZED, "Missing or wrong bearer token.").apply {
                addHeader("WWW-Authenticate", "Bearer")
            }
        }
        if (session.method != Method.POST) {
            return text(Response.Status.METHOD_NOT_ALLOWED, "Use POST.").apply { addHeader("Allow", "POST") }
        }

        val body = try {
            readBody(session)
        } catch (e: IllegalArgumentException) {
            return text(Response.Status.PAYLOAD_TOO_LARGE, e.message ?: "Too large")
        }
        val message = try {
            JSONObject(body)
        } catch (e: JSONException) {
            return json(rpcError(JSONObject.NULL, -32700, "Parse error (batches are not supported)"))
        }

        // Notifications and responses from the client need no answer.
        if (!message.has("method") || !message.has("id")) {
            return newFixedLengthResponse(Response.Status.ACCEPTED, "application/json", "")
        }
        return json(handle(message))
    }

    private fun handle(msg: JSONObject): JSONObject {
        val id = msg.get("id")
        val params = msg.optJSONObject("params") ?: JSONObject()
        return when (val method = msg.getString("method")) {
            "initialize" -> {
                val requested = params.optString("protocolVersion")
                val versionToUse = if (requested in SUPPORTED_VERSIONS) requested else SUPPORTED_VERSIONS.first()
                val client = params.optJSONObject("clientInfo")?.optString("name").orEmpty()
                onActivity(if (client.isNotEmpty()) "Connected: $client" else "Client connected")
                rpcResult(id, JSONObject()
                    .put("protocolVersion", versionToUse)
                    .put("capabilities", JSONObject().put("tools", JSONObject().put("listChanged", false)))
                    .put("serverInfo", JSONObject().put("name", "andopy").put("title", "Andopy").put("version", version))
                    .put("instructions", INSTRUCTIONS))
            }
            "ping" -> rpcResult(id, JSONObject())
            "tools/list" -> rpcResult(id, JSONObject().put("tools", tools.list()))
            "tools/call" -> {
                val name = params.optString("name")
                if (!tools.has(name)) {
                    rpcError(id, -32602, "Unknown tool: $name")
                } else {
                    onActivity("Running $name…")
                    val result = tools.call(name, params.optJSONObject("arguments") ?: JSONObject())
                    onActivity(if (result.optBoolean("isError")) "$name failed" else "$name done")
                    rpcResult(id, result)
                }
            }
            else -> rpcError(id, -32601, "Method not found: $method")
        }
    }

    private fun authorized(header: String?, pathToken: String?): Boolean {
        if (pathToken != null) {
            return MessageDigest.isEqual(config.token.toByteArray(), pathToken.toByteArray())
        }
        val expected = "Bearer ${config.token}".toByteArray()
        val given = (header ?: "").trim().toByteArray()
        return MessageDigest.isEqual(expected, given)
    }

    private fun isLocalOrigin(origin: String): Boolean {
        val host = origin.substringAfter("://").substringBefore('/').substringBeforeLast(':').removeSurrounding("[", "]")
        return host == "localhost" || host == "127.0.0.1" || host == "::1"
    }

    private fun readBody(session: IHTTPSession): String {
        val length = session.headers["content-length"]?.toLongOrNull() ?: 0L
        if (length > MAX_BODY_BYTES) throw IllegalArgumentException("Request body over ${MAX_BODY_BYTES / 1024 / 1024} MB")
        val out = ByteArrayOutputStream(length.toInt().coerceAtLeast(0))
        val buf = ByteArray(16 * 1024)
        var remaining = length
        val input = session.inputStream
        while (remaining > 0) {
            val n = input.read(buf, 0, minOf(buf.size.toLong(), remaining).toInt())
            if (n < 0) break
            out.write(buf, 0, n)
            remaining -= n
        }
        return out.toString("UTF-8")
    }

    private fun rpcResult(id: Any, result: JSONObject) =
        JSONObject().put("jsonrpc", "2.0").put("id", id).put("result", result)

    private fun rpcError(id: Any, code: Int, message: String) =
        JSONObject().put("jsonrpc", "2.0").put("id", id)
            .put("error", JSONObject().put("code", code).put("message", message))

    private fun json(o: JSONObject): Response =
        newFixedLengthResponse(Response.Status.OK, "application/json; charset=utf-8", o.toString())

    private fun text(status: Response.Status, s: String): Response =
        newFixedLengthResponse(status, "text/plain; charset=utf-8", s)

    companion object {
        private const val MAX_BODY_BYTES = 16L * 1024 * 1024
        private val SUPPORTED_VERSIONS = listOf("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

        private val INSTRUCTIONS = """
            Andopy is a Python IDE running on the user's Android device. These tools work on the user's
            Andopy workspace: the folder that holds their Python scripts and projects, which they also see
            in Andopy's file browser and editor. Paths are relative to the workspace root.
            run_python executes CPython 3.13 on the device (text output only; GUI programs must be run by the user in the app). Files you
            write appear in the user's editor; use open_in_editor to show the user a file. Andopy has its own tkinter (drawn with Android views, with extras for games)
            and other differences from desktop Python: read the guides with read_skill before writing code for it. To make
            a skill for the user, write skills/<name>/SKILL.md (front matter with name and summary).
        """.trimIndent().replace("\n", " ")
    }
}
