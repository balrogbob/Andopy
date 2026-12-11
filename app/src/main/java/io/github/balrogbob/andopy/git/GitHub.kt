package io.github.balrogbob.andopy.git

import android.content.Context
import androidx.core.content.edit
import io.github.balrogbob.andopy.ai.SecretStore
import org.eclipse.jgit.transport.CredentialsProvider
import org.eclipse.jgit.transport.UsernamePasswordCredentialsProvider
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/**
 * The user's GitHub account: a personal access token (kept encrypted, like the assistant's keys), the
 * name and email for commits, and the few REST calls Git can't do (who am I, open a pull request).
 * The token is only ever sent to github.com.
 */
class GitHub(context: Context) {
    private val sp = context.getSharedPreferences("andopy_git", Context.MODE_PRIVATE)

    var token: String
        get() = SecretStore.decrypt(sp.getString("token", null))
        set(v) = sp.edit { putString("token", SecretStore.encrypt(v.trim())) }

    var login: String
        get() = sp.getString("login", "") ?: ""
        set(v) = sp.edit { putString("login", v) }

    /** The name and email commits are made with. */
    var authorName: String
        get() = sp.getString("author_name", "") ?: ""
        set(v) = sp.edit { putString("author_name", v.trim()) }

    var authorEmail: String
        get() = sp.getString("author_email", "") ?: ""
        set(v) = sp.edit { putString("author_email", v.trim()) }

    val signedIn get() = token.isNotEmpty()

    /** Credentials for [url]: the token for github.com over HTTPS, nothing for anything else. */
    fun credentialsFor(url: String?): CredentialsProvider? {
        if (!signedIn || url == null || !isGitHubHttps(url)) return null
        return UsernamePasswordCredentialsProvider(login.ifEmpty { "x-access-token" }, token)
    }

    /**
     * Checks [newToken] with GitHub and keeps it with the account's login, name and no-reply email.
     * Returns the login. Throws GitRepo.GitException with a message for the user.
     */
    fun signIn(newToken: String): String {
        val user = request("GET", "/user", null, newToken.trim())
        val login = user.getString("login")
        token = newToken
        this.login = login
        if (authorName.isEmpty()) authorName = user.optString("name").takeIf { it.isNotBlank() && it != "null" } ?: login
        if (authorEmail.isEmpty()) authorEmail = "${user.optLong("id")}+$login@users.noreply.github.com"
        return login
    }

    fun signOut() = sp.edit { remove("token"); remove("login") }

    /** The repository's default branch (the usual base of a pull request). */
    fun defaultBranch(slug: String): String = request("GET", "/repos/$slug", null).optString("default_branch", "main")

    class PullRequest(val number: Int, val url: String)

    fun createPullRequest(slug: String, title: String, body: String, head: String, base: String): PullRequest {
        val json = JSONObject().put("title", title).put("body", body).put("head", head).put("base", base)
        val pr = request("POST", "/repos/$slug/pulls", json)
        return PullRequest(pr.getInt("number"), pr.getString("html_url"))
    }

    private fun request(method: String, path: String, body: JSONObject?, auth: String = token): JSONObject {
        if (auth.isEmpty()) throw GitRepo.GitException("Add a GitHub token first (Git → GitHub account).")
        val conn = URL(API + path).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = method
            conn.connectTimeout = 15_000
            conn.readTimeout = 30_000
            conn.setRequestProperty("Accept", "application/vnd.github+json")
            conn.setRequestProperty("X-GitHub-Api-Version", "2022-11-28")
            conn.setRequestProperty("Authorization", "Bearer $auth")
            conn.setRequestProperty("User-Agent", "Andopy")
            if (body != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                conn.outputStream.use { it.write(body.toString().toByteArray()) }
            }
            val code = conn.responseCode
            val text = (if (code in 200..299) conn.inputStream else conn.errorStream)?.bufferedReader()?.use { it.readText() }.orEmpty()
            if (code !in 200..299) throw GitRepo.GitException(describe(code, text))
            return JSONObject(text.ifEmpty { "{}" })
        } catch (e: IOException) {
            throw GitRepo.GitException("Couldn't reach GitHub: ${e.message}")
        } finally {
            conn.disconnect()
        }
    }

    private fun describe(code: Int, text: String): String {
        val json = runCatching { JSONObject(text) }.getOrNull()
        val message = json?.optString("message").orEmpty()
        // A pull request that can't be made says why in errors[].message.
        val details = json?.optJSONArray("errors")?.let { a ->
            (0 until a.length()).mapNotNull { a.optJSONObject(it)?.optString("message")?.takeIf { m -> m.isNotBlank() } }
        }.orEmpty()
        return when (code) {
            401 -> "GitHub didn't accept the token. Make a new one and add it again."
            403 -> "The token isn't allowed to do this ($message). Fine-grained tokens need Contents and Pull requests read and write access to the repository."
            404 -> "GitHub says not found: the repository doesn't exist, or the token can't see it."
            else -> "GitHub returned an error ($code): " + (listOf(message) + details).filter { it.isNotBlank() }.joinToString(" — ")
        }
    }

    companion object {
        private const val API = "https://api.github.com"

        /** Where to make a token, with the right permissions picked. */
        const val NEW_TOKEN_URL = "https://github.com/settings/personal-access-tokens/new"

        fun isGitHubHttps(url: String): Boolean = Regex("^https://([^/@]+@)?github\\.com/", RegexOption.IGNORE_CASE).containsMatchIn(url)
    }
}
