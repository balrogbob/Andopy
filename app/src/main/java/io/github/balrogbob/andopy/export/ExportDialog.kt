package io.github.balrogbob.andopy.export

import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Rect
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.InputType
import android.view.View
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import io.github.balrogbob.andopy.Immersive
import io.github.balrogbob.andopy.R
import io.github.balrogbob.andopy.Workspace
import io.github.balrogbob.andopy.gui.Headset
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import kotlin.concurrent.thread

/**
 * "Export as app": asks for the app's name, package, version and options, builds a signed APK of the
 * open file's folder (see [ApkExporter]) and offers to install, share or save it. The choices are kept
 * per project in a hidden .andopy_app.json, so the next export only needs a new version.
 * Create it in the activity's onCreate (it registers for activity results).
 */
class ExportDialog(private val activity: AppCompatActivity) {
    private val handler = Handler(Looper.getMainLooper())
    private var onIcon: ((Uri) -> Unit)? = null
    private var pendingSave: File? = null

    private val pickIcon = activity.registerForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) onIcon?.invoke(uri)
    }
    private val saveApk = activity.registerForActivityResult(
        ActivityResultContracts.CreateDocument("application/vnd.android.package-archive"),
    ) { uri -> val file = pendingSave; if (uri != null && file != null) copyTo(file, uri) }
    private val saveKey = activity.registerForActivityResult(
        ActivityResultContracts.CreateDocument("application/x-pkcs12"),
    ) { uri -> if (uri != null) copyTo(keyFile(), uri) }

    /** Shows the dialog for exporting [entry] with the files of its folder. */
    fun show(entry: File) {
        val project = entry.parentFile ?: return
        val saved = loadSettings(project)
        val iconFile = File(project, ICON_FILE)
        var iconBytes: ByteArray? = iconFile.takeIf { it.isFile }?.readBytes()

        val form = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(8), dp(20), 0)
        }
        fun label(res: Int) = TextView(activity).apply {
            setText(res)
            setPadding(0, dp(10), 0, 0)
            setTextAppearance(com.google.android.material.R.style.TextAppearance_Material3_TitleSmall)
        }
        fun field(text: String, type: Int = InputType.TYPE_CLASS_TEXT) = EditText(activity).apply {
            setText(text)
            inputType = type
            isSingleLine = true
        }

        val defaultName = saved?.optString("name")?.ifBlank { null } ?: entry.nameWithoutExtension
            .replace('_', ' ').replaceFirstChar { it.uppercase() }
        val name = field(defaultName, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_WORDS)
        val pkg = field(saved?.optString("package")?.ifBlank { null } ?: ApkExporter.defaultPackage(defaultName))
        var pkgEdited = saved?.has("package") == true
        name.addTextChangedListener(object : android.text.TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun afterTextChanged(s: android.text.Editable?) {
                if (!pkgEdited) pkg.setText(ApkExporter.defaultPackage(s.toString()))
            }
        })
        pkg.setOnFocusChangeListener { _, focused -> if (focused) pkgEdited = true }
        val nextCode = (saved?.optInt("version_code", 0) ?: 0) + 1
        val versionName = field(saved?.optString("version_name")?.ifBlank { null } ?: "1.0")
        val versionCode = field(nextCode.toString(), InputType.TYPE_CLASS_NUMBER)

        val orientationPicker = Spinner(activity).apply {
            adapter = ArrayAdapter(
                activity, android.R.layout.simple_spinner_dropdown_item,
                activity.resources.getStringArray(R.array.export_orientations),
            )
            setSelection(ORIENTATIONS.indexOf(saved?.optString("orientation") ?: "auto").coerceAtLeast(0))
        }
        fun check(res: Int, value: Boolean) = CheckBox(activity).apply {
            setText(res)
            isChecked = value
        }
        val fullscreen = check(R.string.export_fullscreen, saved?.optBoolean("fullscreen") ?: false)
        val screenOn = check(R.string.export_keep_screen_on, saved?.optBoolean("keep_screen_on") ?: false)
        val headset = check(R.string.export_headset, saved?.optBoolean("headset")
            ?: (Headset.here(activity) && Immersive.suits(entry)))
        val site = Workspace.sitePackages(activity)
        val siteSize = folderSize(site)
        val packages = check(R.string.export_packages, saved?.optBoolean("packages", siteSize > 0) ?: (siteSize > 0)).apply {
            text = activity.getString(R.string.export_packages, formatSize(siteSize))
            isEnabled = siteSize > 0
            if (siteSize == 0L) isChecked = false
        }
        val savedAbis = saved?.optJSONArray("abis")?.let { a -> (0 until a.length()).map { a.optString(it) } }
        val arm = check(R.string.export_abi_arm, savedAbis?.contains("arm64-v8a") ?: true)
        val x86 = check(R.string.export_abi_x86, savedAbis?.contains("x86_64") ?: true)

        val iconView = ImageView(activity).apply {
            layoutParams = LinearLayout.LayoutParams(dp(56), dp(56)).apply { marginEnd = dp(12) }
        }
        fun showIcon() {
            val bytes = iconBytes
            if (bytes != null) iconView.setImageBitmap(BitmapFactory.decodeByteArray(bytes, 0, bytes.size))
            else iconView.setImageResource(R.mipmap.ic_launcher)
        }
        showIcon()
        val iconButton = Button(activity, null, 0, com.google.android.material.R.style.Widget_Material3_Button_TextButton).apply {
            setText(R.string.export_choose_icon)
            setOnClickListener {
                onIcon = { uri ->
                    thread(isDaemon = true) {
                        val png = runCatching { iconPng(uri) }.getOrNull()
                        handler.post {
                            if (png == null) toast(R.string.export_icon_failed) else {
                                iconBytes = png
                                showIcon()
                            }
                        }
                    }
                }
                pickIcon.launch("image/*")
            }
        }
        val iconRow = LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = android.view.Gravity.CENTER_VERTICAL
            setPadding(0, dp(8), 0, 0)
            addView(iconView)
            addView(iconButton)
        }

        form.addView(TextView(activity).apply {
            text = activity.getString(R.string.export_intro, entry.name, project.name)
        })
        form.addView(label(R.string.export_name)); form.addView(name)
        form.addView(label(R.string.export_package)); form.addView(pkg)
        form.addView(label(R.string.export_version_name)); form.addView(versionName)
        form.addView(label(R.string.export_version_code)); form.addView(versionCode)
        form.addView(iconRow)
        form.addView(label(R.string.export_orientation)); form.addView(orientationPicker)
        form.addView(fullscreen); form.addView(screenOn); form.addView(headset); form.addView(packages)
        form.addView(label(R.string.export_abis)); form.addView(arm); form.addView(x86)
        form.addView(TextView(activity).apply {
            setPadding(0, dp(10), 0, dp(8))
            setTextAppearance(com.google.android.material.R.style.TextAppearance_Material3_BodySmall)
            text = activity.getString(R.string.export_key_note)
        })
        val scroll = ScrollView(activity).apply { addView(form) }

        val dialog = AlertDialog.Builder(activity)
            .setTitle(R.string.export_title)
            .setView(scroll)
            .setPositiveButton(R.string.export_build, null)
            .setNeutralButton(R.string.export_save_key, null)
            .setNegativeButton(android.R.string.cancel, null)
            .show()
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener { saveKeyCopy() }
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val abis = buildSet {
                if (arm.isChecked) add("arm64-v8a")
                if (x86.isChecked) add("x86_64")
            }
            val options = ExportOptions(
                appName = name.text.toString().trim(),
                packageName = pkg.text.toString().trim(),
                versionCode = versionCode.text.toString().toIntOrNull() ?: 0,
                versionName = versionName.text.toString().trim().ifEmpty { "1.0" },
                entry = entry.name,
                orientation = ORIENTATIONS[orientationPicker.selectedItemPosition.coerceIn(0, ORIENTATIONS.size - 1)],
                fullscreen = fullscreen.isChecked,
                keepScreenOn = screenOn.isChecked,
                includePackages = packages.isChecked,
                headset = headset.isChecked,
                abis = abis,
            )
            dialog.dismiss()
            iconBytes?.let { if (!iconFile.isFile || !iconFile.readBytes().contentEquals(it)) iconFile.writeBytes(it) }
            build(project, options, iconBytes)
        }
    }

    private fun build(project: File, options: ExportOptions, icon: ByteArray?) {
        val status = TextView(activity).apply {
            setPadding(dp(24), dp(16), dp(24), dp(8))
            setText(R.string.export_working)
        }
        val progress = AlertDialog.Builder(activity)
            .setTitle(activity.getString(R.string.export_building, options.appName))
            .setView(status)
            .setCancelable(false)
            .show()
        thread(name = "export", isDaemon = true) {
            val out = File(outputDir(), safeFileName("${options.appName}-${options.versionName}") + ".apk")
            val result = runCatching {
                val key = SigningKey.loadOrCreate(keyFile())
                val info = activity.applicationInfo
                val hosts = listOf(File(info.sourceDir)) + (info.splitSourceDirs ?: emptyArray()).map { File(it) }
                ApkExporter(
                    template = { activity.assets.open(ApkExporter.TEMPLATE_ASSET) },
                    hostApks = hosts,
                    projectDir = project,
                    sitePackages = Workspace.sitePackages(activity),
                    key = key,
                    icon = icon,
                ).export(options, out) { line -> handler.post { status.text = line } }
                saveSettings(project, options)
            }
            handler.post {
                progress.dismiss()
                result.onSuccess { done(out, options) }.onFailure { e ->
                    out.delete()
                    AlertDialog.Builder(activity)
                        .setTitle(R.string.export_failed)
                        .setMessage(e.message ?: e.toString())
                        .setPositiveButton(android.R.string.ok, null)
                        .show()
                }
            }
        }
    }

    private fun done(apk: File, options: ExportOptions) {
        AlertDialog.Builder(activity)
            .setTitle(R.string.export_done)
            .setMessage(activity.getString(R.string.export_done_message, options.appName, formatSize(apk.length()), apk.name))
            .setPositiveButton(R.string.export_install) { _, _ -> install(apk) }
            .setNeutralButton(R.string.export_share) { _, _ -> share(apk) }
            .setNegativeButton(R.string.export_save) { _, _ ->
                pendingSave = apk
                saveApk.launch(apk.name)
            }
            .show()
    }

    private fun uriFor(file: File): Uri = FileProvider.getUriForFile(activity, activity.packageName + ".files", file)

    private fun install(apk: File) {
        if (android.os.Build.VERSION.SDK_INT >= 26 && !activity.packageManager.canRequestPackageInstalls()) {
            AlertDialog.Builder(activity)
                .setTitle(R.string.export_install)
                .setMessage(R.string.export_allow_install)
                .setPositiveButton(R.string.export_open_settings) { _, _ ->
                    runCatching {
                        activity.startActivity(
                            Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + activity.packageName)),
                        )
                    }
                }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
            return
        }
        val intent = Intent(Intent.ACTION_VIEW)
            .setDataAndType(uriFor(apk), "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        try {
            activity.startActivity(intent)
        } catch (e: ActivityNotFoundException) {
            toast(R.string.export_no_installer)
        }
    }

    private fun share(apk: File) {
        val intent = Intent(Intent.ACTION_SEND)
            .setType("application/vnd.android.package-archive")
            .putExtra(Intent.EXTRA_STREAM, uriFor(apk))
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        activity.startActivity(Intent.createChooser(intent, apk.name))
    }

    private fun saveKeyCopy() {
        thread(isDaemon = true) {
            val ok = runCatching { SigningKey.loadOrCreate(keyFile()) }.isSuccess
            handler.post {
                if (ok) saveKey.launch("andopy-export-key.p12") else toast(R.string.export_failed)
            }
        }
    }

    private fun copyTo(file: File, uri: Uri) {
        thread(isDaemon = true) {
            val ok = runCatching {
                activity.contentResolver.openOutputStream(uri)?.use { out -> file.inputStream().use { it.copyTo(out) } }
                    ?: error("no stream")
            }.isSuccess
            handler.post { toast(if (ok) R.string.export_saved else R.string.export_save_failed) }
        }
    }

    /** The picked image, cropped to a square and scaled to 192×192, as PNG. */
    private fun iconPng(uri: Uri): ByteArray {
        val source = activity.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it) }
            ?: error("not an image")
        val side = minOf(source.width, source.height)
        val crop = Rect((source.width - side) / 2, (source.height - side) / 2, (source.width + side) / 2, (source.height + side) / 2)
        val icon = Bitmap.createBitmap(ICON_PX, ICON_PX, Bitmap.Config.ARGB_8888)
        Canvas(icon).drawBitmap(source, crop, Rect(0, 0, ICON_PX, ICON_PX), android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG))
        source.recycle()
        return ByteArrayOutputStream().also { icon.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()
    }

    private fun loadSettings(project: File): JSONObject? =
        runCatching { JSONObject(File(project, SETTINGS_FILE).readText()) }.getOrNull()

    private fun saveSettings(project: File, o: ExportOptions) {
        val json = JSONObject()
            .put("name", o.appName).put("package", o.packageName)
            .put("version_code", o.versionCode).put("version_name", o.versionName)
            .put("orientation", o.orientation).put("fullscreen", o.fullscreen).put("keep_screen_on", o.keepScreenOn)
            .put("packages", o.includePackages).put("headset", o.headset).put("abis", JSONArray(o.abis.toList()))
        File(project, SETTINGS_FILE).writeText(json.toString(1))
    }

    private fun outputDir() = File(activity.getExternalFilesDir(null) ?: activity.filesDir, "exports").apply { mkdirs() }

    /** Kept next to the workspace; Andopy's own data, so a copy should be saved somewhere safe. */
    private fun keyFile() = File(Workspace.root(activity).parentFile, "signing/export-key.p12")

    private fun folderSize(dir: File): Long = if (!dir.isDirectory) 0L else dir.walkTopDown().filter { it.isFile }.sumOf { it.length() }

    private fun formatSize(bytes: Long): String = android.text.format.Formatter.formatShortFileSize(activity, bytes)

    private fun safeFileName(s: String) = s.replace(Regex("[^A-Za-z0-9._-]+"), "_").trim('_').ifEmpty { "app" }

    private fun toast(res: Int) = Toast.makeText(activity, res, Toast.LENGTH_SHORT).show()

    private fun dp(v: Int) = (v * activity.resources.displayMetrics.density).toInt()

    companion object {
        const val SETTINGS_FILE = ".andopy_app.json"
        const val ICON_FILE = ".andopy_icon.png"
        private const val ICON_PX = 192
        private val ORIENTATIONS = listOf("auto", "portrait", "landscape")
    }
}
