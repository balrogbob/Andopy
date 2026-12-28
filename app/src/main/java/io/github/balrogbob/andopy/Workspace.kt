package io.github.balrogbob.andopy

import android.app.ActivityManager
import android.content.Context
import android.os.Process
import java.io.File

object Workspace {
    private const val EXAMPLES_VERSION = 38  // 35: titans; 36: gamepads, achievements; 37: 20 new games; 38: by hand in VR

    /** Examples rewritten in a version: replaced in workspaces from older versions (a copy that differs is kept as .bak). */
    private val UPDATED = mapOf(
        6 to setOf("fps_crypt.py", "rts_skirmish.py", "rpg_village.py"),
        9 to setOf("voxel_survival.py", "rpg_village.py"),
        22 to setOf("apexridge_racing.py"),
        23 to setOf("fps_crypt.py", "rts_skirmish.py"),
        25 to setOf("lanternwick_tales.py"),
        27 to setOf("rpg_village.py"),
        28 to setOf("rpg_village.py"),
        29 to setOf("saltreach_isles.py", "rts_skirmish.py", "galactic_dominion.py", "apexridge_racing.py",
                "ashen_spiral.py"),
        31 to setOf("fps_crypt.py", "ashen_spiral.py", "rpg_village.py"),
        32 to setOf("fps_crypt.py", "ashen_spiral.py", "cinderhill_vigil.py", "voxel_survival.py", "rpg_village.py",
                "saltreach_isles.py", "apexridge_racing.py", "mossmere_leap.py", "factory_2d.py", "rts_skirmish.py",
                "galactic_dominion.py"),
        33 to setOf("fps_crypt.py", "ashen_spiral.py", "rpg_village.py", "galactic_dominion.py", "hollowstar_run.py",
                "farhaul_traders.py"),
        34 to setOf("cinderhill_vigil.py", "lanternwick_tales.py"),
        36 to setOf("apexridge_racing.py", "ashen_spiral.py", "cinderhill_vigil.py", "factory_2d.py", "fps_crypt.py",
                "galactic_dominion.py", "lanternwick_tales.py", "mossmere_leap.py", "parlour.py", "rpg_village.py",
                "rts_skirmish.py", "saltreach_isles.py", "touch_walk.py", "voxel_survival.py"),
        37 to setOf("apexridge_racing.py", "ashen_spiral.py", "cinderhill_vigil.py", "emberwing_sortie.py",
                "factory_2d.py", "fps_crypt.py", "galactic_dominion.py", "game_maker.py", "lanternwick_tales.py",
                "mossmere_leap.py", "parlour.py", "rpg_village.py", "rts_skirmish.py", "saltreach_isles.py",
                "voxel_survival.py"),
    )

    /** Folder where the user's scripts live. Visible to file managers and over USB. */
    fun root(context: Context): File {
        val base = context.getExternalFilesDir(null) ?: context.filesDir
        return File(base, "projects").apply { mkdirs() }
    }

    /**
     * Loads the audio, GL, Dear ImGui, voxel and headset libraries and tells Python where the workspace and the user's skills
     * are, as ANDOPY_WORKSPACE and ANDOPY_SKILLS,
     * so scripts can import helpers kept in a skill folder, and whether they're to be shown [inHeadset] (ANDOPY_VR).
     * Python must be started.
     */
    fun exportToPython(context: Context, inHeadset: Boolean = false) {
        // Loaded here so that Python's ctypes finds it already in the process, by name.
        for (lib in listOf("andopy_audio", "andopy_gl", "andopy_imgui", "andopy_voxel", "andopy_xr")) {
            try {
                System.loadLibrary(lib)
            } catch (e: UnsatisfiedLinkError) {
                android.util.Log.w("Andopy", "$lib not loaded", e)
            }
        }
        val environ = com.chaquo.python.Python.getInstance().getModule("os")["environ"] ?: return
        environ.callAttr("__setitem__", "ANDOPY_NATIVE_LIB_DIR", context.applicationInfo.nativeLibraryDir)
        environ.callAttr("__setitem__", "ANDOPY_WORKSPACE", root(context).absolutePath)
        environ.callAttr("__setitem__", "ANDOPY_SKILLS", File(root(context), "skills").absolutePath)
        if (inHeadset) environ.callAttr("__setitem__", "ANDOPY_VR", "1")
    }

    /** Where pip installs packages at runtime. */
    fun sitePackages(context: Context): File =
        File(context.filesDir, "site-packages").apply { mkdirs() }

    fun home(context: Context): File = File(context.filesDir, "home").apply { mkdirs() }

    fun pipCache(context: Context): File = File(context.cacheDir, "pip").apply { mkdirs() }

    /**
     * Copies the bundled example scripts into the workspace, once per examples version: new ones, and
     * ones rewritten since the version installed before (an old copy that differs is kept as name.bak).
     */
    fun installExamples(context: Context, prefs: Prefs) {
        val installed = prefs.examplesVersion
        if (installed >= EXAMPLES_VERSION) return
        val dest = File(root(context), "examples").apply { mkdirs() }
        val assets = context.assets
        val rewritten = if (installed == 0) emptySet<String>()
            else UPDATED.filterKeys { it > installed }.values.flatten().toSet()
        assets.list("examples")?.forEach { name ->
            val out = File(dest, name)
            val bundled = assets.open("examples/$name").use { it.readBytes() }
            if (out.exists() && name in rewritten && !out.readBytes().contentEquals(bundled)) {
                val backup = File(dest, "$name.bak")
                backup.delete()
                out.renameTo(backup)
            }
            if (!out.exists()) {
                out.writeBytes(bundled)
            }
        }
        prefs.examplesVersion = EXAMPLES_VERSION
    }

    /** Kills a leftover program process, if any. Returns true if one was found. */
    fun killRunner(context: Context): Boolean {
        val am = context.getSystemService(ActivityManager::class.java) ?: return false
        var found = false
        am.runningAppProcesses?.forEach {
            if (it.processName.endsWith(":runner")) {
                Process.killProcess(it.pid)
                found = true
            }
        }
        return found
    }

    fun isValidName(name: String): Boolean =
        name.isNotBlank() && !name.contains('/') && name != "." && name != ".."
}
