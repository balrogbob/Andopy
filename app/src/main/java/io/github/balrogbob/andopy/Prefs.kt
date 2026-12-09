package io.github.balrogbob.andopy

import android.content.Context
import androidx.core.content.edit

class Prefs(context: Context) {
    private val sp = context.getSharedPreferences("andopy", Context.MODE_PRIVATE)

    var fontSize: Float
        get() = sp.getFloat("font_size", 14f)
        set(v) = sp.edit { putFloat("font_size", v.coerceIn(MIN_FONT, MAX_FONT)) }

    var wordWrap: Boolean
        get() = sp.getBoolean("word_wrap", false)
        set(v) = sp.edit { putBoolean("word_wrap", v) }

    var autoSave: Boolean
        get() = sp.getBoolean("auto_save", true)
        set(v) = sp.edit { putBoolean("auto_save", v) }

    /** Either an absolute file path or a content:// URI string. */
    var lastDocument: String?
        get() = sp.getString("last_document", null)
        set(v) = sp.edit { putString("last_document", v) }

    var lastDirectory: String?
        get() = sp.getString("last_directory", null)
        set(v) = sp.edit { putString("last_directory", v) }

    var examplesVersion: Int
        get() = sp.getInt("examples_version", 0)
        set(v) = sp.edit { putInt("examples_version", v) }

    /** Extra package index for pip, e.g. Chaquopy's repository of Android builds of native packages. */
    var pipExtraIndex: String
        get() = sp.getString("pip_extra_index", DEFAULT_EXTRA_INDEX) ?: ""
        set(v) = sp.edit { putString("pip_extra_index", v.trim()) }

    var scriptArgs: String
        get() = sp.getString("script_args", "") ?: ""
        set(v) = sp.edit { putString("script_args", v) }

    companion object {
        const val MIN_FONT = 8f
        const val MAX_FONT = 32f
        const val DEFAULT_EXTRA_INDEX = "https://chaquo.com/pypi-13.1"
    }
}
