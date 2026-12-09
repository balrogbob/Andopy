package io.github.balrogbob.andopy

import android.content.Context
import android.graphics.Typeface
import io.github.rosemoe.sora.langs.textmate.TextMateColorScheme
import io.github.rosemoe.sora.langs.textmate.TextMateLanguage
import io.github.rosemoe.sora.langs.textmate.registry.FileProviderRegistry
import io.github.rosemoe.sora.langs.textmate.registry.GrammarRegistry
import io.github.rosemoe.sora.langs.textmate.registry.ThemeRegistry
import io.github.rosemoe.sora.langs.textmate.registry.model.ThemeModel
import io.github.rosemoe.sora.langs.textmate.registry.provider.AssetsFileResolver
import io.github.rosemoe.sora.widget.CodeEditor
import org.eclipse.tm4e.core.registry.IThemeSource

/** Sets up the code editor: TextMate grammar for Python and the dark theme. */
object EditorSetup {
    private const val THEME_NAME = "andopy-dark"
    private const val THEME_PATH = "textmate/themes/andopy-dark.json"

    @Volatile
    private var initialized = false

    fun init(context: Context) {
        if (initialized) return
        synchronized(this) {
            if (initialized) return
            FileProviderRegistry.getInstance().addFileProvider(AssetsFileResolver(context.applicationContext.assets))
            val stream = FileProviderRegistry.getInstance().tryGetInputStream(THEME_PATH)
            val theme = ThemeModel(IThemeSource.fromInputStream(stream, THEME_PATH, null), THEME_NAME)
            theme.isDark = true
            ThemeRegistry.getInstance().loadTheme(theme)
            ThemeRegistry.getInstance().setTheme(THEME_NAME)
            GrammarRegistry.getInstance().loadGrammars("textmate/languages.json")
            initialized = true
        }
    }

    fun configure(editor: CodeEditor, prefs: Prefs) {
        editor.colorScheme = TextMateColorScheme.create(ThemeRegistry.getInstance())
        val language = TextMateLanguage.create("source.python", true)
        language.tabSize = 4
        language.useTab(false)
        editor.setEditorLanguage(language)
        editor.typefaceText = Typeface.MONOSPACE
        editor.typefaceLineNumber = Typeface.MONOSPACE
        editor.tabWidth = 4
        editor.isWordwrap = prefs.wordWrap
        editor.setTextSize(prefs.fontSize)
        editor.isLineNumberEnabled = true
    }
}
