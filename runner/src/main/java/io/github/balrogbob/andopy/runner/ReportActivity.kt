package io.github.balrogbob.andopy.runner

import android.os.Bundle
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat

/** What a program said before it stopped with an error in a headset, on a plain panel: the headset showed only its window. */
class ReportActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val space = (16 * resources.displayMetrics.density).toInt()
        val text = TextView(this).apply {
            text = intent.getStringExtra(EXTRA_TEXT)
            typeface = android.graphics.Typeface.MONOSPACE
            setTextIsSelectable(true)
            setTextColor(ContextCompat.getColor(this@ReportActivity, R.color.console_fg))
            setPadding(space, space, space, space)
        }
        setContentView(ScrollView(this).apply {
            setBackgroundColor(ContextCompat.getColor(this@ReportActivity, R.color.console_bg))
            fitsSystemWindows = true
            addView(text)
        })
    }

    companion object {
        const val EXTRA_TEXT = "text"
        /** An intent can't carry more than about a megabyte. */
        const val MAX_CHARS = 20_000
    }
}
