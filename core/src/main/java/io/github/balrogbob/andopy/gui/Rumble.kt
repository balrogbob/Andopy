package io.github.balrogbob.andopy.gui

import android.content.Context
import android.media.AudioAttributes
import android.os.Build
import android.os.CombinedVibration
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.view.InputDevice
import org.json.JSONArray
import org.json.JSONObject

/**
 * Vibration for Python programs (andopy_gui.rumble): the "rumble" command has a pattern's parts as "ms" (how long),
 * "strong" and "weak" (how hard each motor goes, 0 to 255), and "dev", a gamepad's device id, or none for the
 * phone itself, whose one motor takes the harder of the two. No parts: stop.
 */
class Rumble(private val context: Context) {
    private val phone: Vibrator? =
        if (Build.VERSION.SDK_INT >= 31) {
            context.getSystemService(VibratorManager::class.java)?.defaultVibrator
        } else {
            @Suppress("DEPRECATION")
            context.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
        }

    private val game = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME).build()

    fun play(c: JSONObject) {
        val ms = c.optJSONArray("ms") ?: return
        val times = LongArray(ms.length()) { ms.optLong(it).coerceIn(1, 5000) }
        val strong = levels(c.optJSONArray("strong"), times.size)
        val weak = levels(c.optJSONArray("weak"), times.size)
        if (!c.has("dev")) {
            one(phone, times, harder(strong, weak))
            return
        }
        val device = InputDevice.getDevice(c.optInt("dev")) ?: return
        if (Build.VERSION.SDK_INT >= 31) {
            val manager = device.vibratorManager
            val ids = manager.vibratorIds
            if (ids.size >= 2) {
                manager.cancel()
                val both = CombinedVibration.startParallel()
                var some = false
                for ((id, level) in listOf(ids[0] to strong, ids[1] to weak)) {
                    if (level.any { it > 0 }) {
                        both.addVibrator(id, VibrationEffect.createWaveform(times, level, -1))
                        some = true
                    }
                }
                if (some) manager.vibrate(both.combine())
                return
            }
        }
        @Suppress("DEPRECATION")
        one(device.vibrator, times, harder(strong, weak))
    }

    private fun levels(a: JSONArray?, n: Int) = IntArray(n) { (a?.optInt(it) ?: 0).coerceIn(0, 255) }

    private fun harder(a: IntArray, b: IntArray) = IntArray(a.size) { maxOf(a[it], b[it]) }

    @Suppress("DEPRECATION")
    private fun one(v: Vibrator?, times: LongArray, level: IntArray) {
        if (v == null || !v.hasVibrator()) return
        if (level.none { it > 0 }) {
            v.cancel()
        } else if (Build.VERSION.SDK_INT >= 26) {
            v.vibrate(VibrationEffect.createWaveform(times, level, -1), game)
        } else {
            // before Android 8: only on and off, in turns that begin with off
            val turns = ArrayList<Long>().apply { add(0L) }
            var on = true
            for (k in times.indices) {
                if ((level[k] > 0) == on) {
                    turns[turns.size - 1] = turns.last() + times[k]
                } else {
                    turns.add(times[k])
                    on = !on
                }
            }
            v.vibrate(longArrayOf(0L) + turns.toLongArray(), -1, game)
        }
    }
}
