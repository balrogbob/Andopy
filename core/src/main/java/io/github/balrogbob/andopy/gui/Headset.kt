package io.github.balrogbob.andopy.gui

import android.app.Activity
import android.content.Context
import android.os.Build

/**
 * Standalone virtual reality headsets (Meta Quest and others with OpenXR): says whether this is one, and gives the
 * native side (andopy_xr.c) the activity whose program the headset is to show all round the player. The program itself
 * does the rest (andopy_gui.vr), once it finds ANDOPY_VR set.
 */
object Headset {
    private val loaded: Boolean = try {
        System.loadLibrary("andopy_xr")
        true
    } catch (e: UnsatisfiedLinkError) {
        android.util.Log.w("Andopy", "headset library not loaded", e)
        false
    }

    @JvmStatic private external fun activity(activity: Activity?)

    /** Before the program starts, with the activity (one with a headset's intent category); null once it's over. */
    fun show(activity: Activity?): Boolean {
        if (loaded) activity(activity)
        return loaded
    }

    /** Whether Andopy is running in a headset of its own (not a phone, or a PC's headset). */
    fun here(context: Context): Boolean {
        val has = context.packageManager
        return has.hasSystemFeature("android.hardware.vr.headtracking") ||
            has.hasSystemFeature("oculus.hardware.standalone_vr") ||
            Build.MANUFACTURER.equals("Oculus", ignoreCase = true) || Build.MANUFACTURER.equals("Meta", ignoreCase = true)
    }
}
