package io.github.balrogbob.andopy.ai

import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.view.View
import android.widget.ArrayAdapter
import android.widget.AutoCompleteTextView
import android.widget.Button
import android.widget.EditText
import android.widget.RadioButton
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import io.github.balrogbob.andopy.R
import kotlin.concurrent.thread

/** Lets the user pick the assistant's provider, key and model. */
object AiSettingsDialog {

    fun show(activity: AppCompatActivity, onSaved: () -> Unit) {
        val settings = AiSettings(activity)
        val view = activity.layoutInflater.inflate(R.layout.dialog_ai_settings, null)

        val claude = view.findViewById<RadioButton>(R.id.ai_provider_claude)
        val openAi = view.findViewById<RadioButton>(R.id.ai_provider_openai)
        val claudeSection = view.findViewById<View>(R.id.ai_claude_section)
        val openAiSection = view.findViewById<View>(R.id.ai_openai_section)

        val claudeKey = view.findViewById<EditText>(R.id.ai_claude_key)
        val claudeModel = view.findViewById<AutoCompleteTextView>(R.id.ai_claude_model)
        val baseUrl = view.findViewById<EditText>(R.id.ai_openai_url)
        val openAiKey = view.findViewById<EditText>(R.id.ai_openai_key)
        val openAiModel = view.findViewById<AutoCompleteTextView>(R.id.ai_openai_model)
        val toolRounds = view.findViewById<EditText>(R.id.ai_tool_rounds)
        toolRounds.setText(settings.maxToolRounds.toString())

        claudeKey.setText(settings.anthropicKey)
        claudeModel.setText(settings.anthropicModel)
        claudeModel.setAdapter(ArrayAdapter(activity, android.R.layout.simple_dropdown_item_1line, AiSettings.CLAUDE_MODELS))
        claudeModel.threshold = 0
        claudeModel.setOnClickListener { claudeModel.showDropDown() }
        baseUrl.setText(settings.openAiBaseUrl)
        openAiKey.setText(settings.openAiKey)
        openAiModel.setText(settings.openAiModel)
        openAiModel.threshold = 0
        val vision = view.findViewById<android.widget.CheckBox>(R.id.ai_openai_vision)
        vision.isChecked = settings.openAiVision

        fun showSection() {
            claudeSection.visibility = if (claude.isChecked) View.VISIBLE else View.GONE
            openAiSection.visibility = if (openAi.isChecked) View.VISIBLE else View.GONE
        }
        claude.isChecked = settings.provider == Provider.ANTHROPIC
        openAi.isChecked = settings.provider == Provider.OPENAI_COMPATIBLE
        claude.setOnCheckedChangeListener { _, _ -> showSection() }
        openAi.setOnCheckedChangeListener { _, _ -> showSection() }
        showSection()

        view.findViewById<TextView>(R.id.ai_claude_get_key).setOnClickListener {
            openUrl(activity, "https://console.anthropic.com/settings/keys")
        }

        view.findViewById<Button>(R.id.ai_openai_presets).setOnClickListener {
            val presets = AiSettings.Preset.entries
            AlertDialog.Builder(activity)
                .setTitle(R.string.ai_presets)
                .setItems(presets.map { it.label }.toTypedArray()) { _, which ->
                    baseUrl.setText(presets[which].baseUrl)
                    baseUrl.setSelection(baseUrl.text.length)
                }
                .show()
        }

        val handler = Handler(Looper.getMainLooper())
        view.findViewById<Button>(R.id.ai_openai_fetch_models).setOnClickListener { button ->
            button.isEnabled = false
            val backend = OpenAiCompatBackend(
                baseUrl.text.toString().trim(), openAiKey.text.toString().trim(), "", andopyUserAgent(activity),
            )
            thread(isDaemon = true) {
                val result = runCatching { backend.listModels() }
                handler.post {
                    button.isEnabled = true
                    result.onSuccess { models ->
                        if (models.isEmpty()) {
                            Toast.makeText(activity, R.string.ai_no_models, Toast.LENGTH_LONG).show()
                        } else {
                            openAiModel.setAdapter(ArrayAdapter(activity, android.R.layout.simple_dropdown_item_1line, models))
                            AlertDialog.Builder(activity)
                                .setTitle(R.string.ai_model)
                                .setItems(models.toTypedArray()) { _, which -> openAiModel.setText(models[which]) }
                                .show()
                        }
                    }.onFailure { e ->
                        Toast.makeText(activity, e.message ?: e.toString(), Toast.LENGTH_LONG).show()
                    }
                }
            }
        }

        AlertDialog.Builder(activity)
            .setTitle(R.string.ai_settings)
            .setView(view)
            .setPositiveButton(R.string.save) { _, _ ->
                settings.provider = if (openAi.isChecked) Provider.OPENAI_COMPATIBLE else Provider.ANTHROPIC
                settings.anthropicKey = claudeKey.text.toString()
                settings.anthropicModel = claudeModel.text.toString()
                settings.openAiBaseUrl = baseUrl.text.toString()
                settings.openAiKey = openAiKey.text.toString()
                settings.openAiModel = openAiModel.text.toString()
                settings.openAiVision = vision.isChecked
                toolRounds.text.toString().toIntOrNull()?.let { settings.maxToolRounds = it }
                onSaved()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun openUrl(activity: AppCompatActivity, url: String) {
        try {
            activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        } catch (e: Exception) {
            Toast.makeText(activity, url, Toast.LENGTH_LONG).show()
        }
    }
}
