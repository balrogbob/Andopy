package io.github.balrogbob.andopy.ai

import android.content.Context
import android.content.Intent
import android.graphics.Typeface
import android.net.Uri
import android.provider.OpenableColumns
import android.text.InputType
import android.util.TypedValue
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import io.github.balrogbob.andopy.R
import io.github.balrogbob.andopy.mcp.McpTools
import java.io.File
import kotlin.concurrent.thread

/**
 * The assistant's Skills screen: lists Andopy's guides and the user's own skills, shows one,
 * deletes the user's, and adds a skill pasted into a box or read from a Markdown file.
 * Create it while the activity is being created: it registers the file picker.
 */
class SkillsDialog(private val activity: AppCompatActivity) {

    /** The add form waiting for the file picker, if any. */
    private var pending: AddForm? = null

    private val picker = activity.registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        val form = pending
        if (uri != null && form != null) load(uri, form)
    }

    private class AddForm(val name: EditText, val content: EditText)

    fun show() {
        thread(name = "skills", isDaemon = true) {
            val skills = runCatching { Skills.all(activity) }.getOrElse { emptyList() }
            activity.runOnUiThread { if (!activity.isFinishing) showList(skills) }
        }
    }

    private fun showList(skills: List<Skill>) {
        val adapter = object : ArrayAdapter<Skill>(activity, android.R.layout.simple_list_item_2, android.R.id.text1, skills) {
            override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
                val view = super.getView(position, convertView, parent)
                val skill = skills[position]
                view.findViewById<TextView>(android.R.id.text1).text = activity.getString(
                    if (skill.builtIn) R.string.ai_skill_builtin else R.string.ai_skill_yours, skill.name,
                )
                view.findViewById<TextView>(android.R.id.text2).apply {
                    text = skill.summary
                    maxLines = 3
                }
                return view
            }
        }
        AlertDialog.Builder(activity)
            .setTitle(R.string.ai_skills)
            .setAdapter(adapter) { _, which -> showSkill(skills[which]) }
            .setPositiveButton(R.string.ai_skill_add) { _, _ -> showAdd() }
            .setNegativeButton(R.string.close, null)
            .show()
    }

    private fun showSkill(skill: Skill) {
        val where = skill.dir?.path ?: skill.file?.path
        val text = TextView(activity).apply {
            setTextIsSelectable(true)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            setPadding(dp(20), dp(8), dp(20), dp(8))
            this.text = buildString {
                if (where != null) append(activity.getString(R.string.ai_skill_location, where)).append("\n\n")
                append(skill.body)
            }
        }
        val builder = AlertDialog.Builder(activity)
            .setTitle(skill.name)
            .setView(ScrollView(activity).apply { addView(text) })
            .setPositiveButton(R.string.close) { _, _ -> show() }
        if (!skill.builtIn) builder.setNeutralButton(R.string.delete) { _, _ -> confirmDelete(skill) }
        builder.show()
    }

    private fun confirmDelete(skill: Skill) {
        AlertDialog.Builder(activity)
            .setTitle(activity.getString(R.string.ai_skill_delete_title, skill.name))
            .setMessage(if (skill.dir != null) R.string.ai_skill_delete_folder else R.string.ai_skill_delete_file)
            .setPositiveButton(R.string.delete) { _, _ ->
                if (Skills.delete(skill)) {
                    notifyChanged(activity, skill.dir ?: skill.file!!)
                    toast(activity.getString(R.string.ai_skill_deleted, skill.name))
                }
                show()
            }
            .setNegativeButton(android.R.string.cancel) { _, _ -> show() }
            .show()
    }

    private fun showAdd() {
        val name = EditText(activity).apply {
            setHint(R.string.ai_skill_name_hint)
            setSingleLine(true)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        }
        val content = EditText(activity).apply {
            setHint(R.string.ai_skill_content_hint)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            minLines = 6
            maxLines = 12
            gravity = android.view.Gravity.TOP or android.view.Gravity.START
            typeface = Typeface.MONOSPACE
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            setHorizontallyScrolling(false)
        }
        val form = AddForm(name, content)
        val pick = Button(activity, null, androidx.appcompat.R.attr.borderlessButtonStyle).apply {
            setText(R.string.ai_skill_pick_file)
            setOnClickListener {
                pending = form
                picker.launch(arrayOf("text/markdown", "text/plain", "text/*", "application/octet-stream"))
            }
        }
        val note = TextView(activity).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            text = activity.getString(R.string.ai_skill_add_note, Skills.userDir(activity).path)
            setPadding(0, dp(8), 0, 0)
        }
        val box = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(8), dp(20), 0)
            addView(name)
            addView(content)
            addView(pick)
            addView(note)
        }
        val dialog = AlertDialog.Builder(activity)
            .setTitle(R.string.ai_skill_add_title)
            .setView(ScrollView(activity).apply { addView(box) })
            .setPositiveButton(R.string.save, null)
            .setNegativeButton(android.R.string.cancel) { _, _ -> pending = null }
            .create()
        dialog.setOnShowListener {
            // Checked here so a mistake keeps the dialog (and the pasted text) open.
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val text = content.text.toString()
                val typed = name.text.toString().ifBlank { Skills.declaredName(text).orEmpty() }
                val safe = Skills.sanitize(typed)
                when {
                    text.isBlank() -> content.error = activity.getString(R.string.ai_skill_need_content)
                    safe == null -> name.error = activity.getString(R.string.ai_skill_need_name)
                    Skills.exists(activity, safe) -> confirmReplace(safe) { save(dialog, safe, text) }
                    else -> save(dialog, safe, text)
                }
            }
        }
        dialog.setOnDismissListener { if (pending === form) pending = null }
        dialog.show()
    }

    private fun confirmReplace(name: String, then: () -> Unit) {
        AlertDialog.Builder(activity)
            .setMessage(activity.getString(R.string.ai_skill_replace, name))
            .setPositiveButton(R.string.replace) { _, _ -> then() }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun save(dialog: AlertDialog, name: String, text: String) {
        try {
            val file = Skills.save(activity, name, text)
            notifyChanged(activity, file)
            dialog.dismiss()
            toast(activity.getString(R.string.ai_skill_saved, name))
            show()
        } catch (e: Exception) {
            toast(e.message ?: e.toString())
        }
    }

    /** Reads a picked file into the form; fills in the name from the front matter or file name. */
    private fun load(uri: Uri, form: AddForm) {
        val text = try {
            activity.contentResolver.openInputStream(uri)?.use { input ->
                val bytes = input.readNBytesCompat(MAX_FILE + 1)
                if (bytes.size > MAX_FILE) {
                    toast(activity.getString(R.string.ai_skill_too_big))
                    return
                }
                String(bytes, Charsets.UTF_8)
            }
        } catch (e: Exception) {
            null
        }
        if (text == null) {
            toast(activity.getString(R.string.ai_skill_read_failed))
            return
        }
        form.content.setText(text)
        if (form.name.text.isBlank()) {
            val fromFile = displayName(uri)?.substringBeforeLast('.')
            form.name.setText(Skills.sanitize(Skills.declaredName(text) ?: fromFile ?: "").orEmpty())
        }
    }

    private fun displayName(uri: Uri): String? = runCatching {
        activity.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0) else null
        }
    }.getOrNull()

    private fun java.io.InputStream.readNBytesCompat(limit: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buf = ByteArray(8192)
        while (out.size() < limit) {
            val n = read(buf, 0, minOf(buf.size, limit - out.size()))
            if (n < 0) break
            out.write(buf, 0, n)
        }
        return out.toByteArray()
    }

    private fun toast(text: String) = Toast.makeText(activity, text, Toast.LENGTH_SHORT).show()

    private fun dp(v: Int) = (v * activity.resources.displayMetrics.density).toInt()

    companion object {
        private const val MAX_FILE = 512 * 1024

        /** Tells the file browser (and an editor showing the file) that the workspace changed. */
        fun notifyChanged(context: Context, vararg files: File) {
            context.sendBroadcast(
                Intent(McpTools.ACTION_FILES_CHANGED).setPackage(context.packageName)
                    .putExtra(McpTools.EXTRA_PATHS, files.map { it.path }.toTypedArray()),
            )
        }
    }
}
