package io.github.balrogbob.andopy.gui

import android.view.Surface
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.View
import org.json.JSONObject

/**
 * Hands GL views' window surfaces to the native GL library (andopy_gl.c), where Python draws on
 * them with OpenGL ES. Python owns the frame loop; this side only says when a surface comes and goes.
 */
object GlSurfaces {
    val loaded: Boolean = try {
        System.loadLibrary("andopy_gl")
        true
    } catch (e: UnsatisfiedLinkError) {
        android.util.Log.w("Andopy", "GL library not loaded", e)
        false
    }

    @JvmStatic external fun attach(id: Int, surface: Surface, density: Float)

    @JvmStatic external fun detach(id: Int)
}

/** glview: a SurfaceView Python draws on with OpenGL ES (andopy_gui.gl.GLView). Sized like a canvas. */
class TkGlWidget(host: GuiHost, id: Int) : TkWidget(host, id) {
    private val surfaceView = SurfaceView(context)
    override val view: View get() = surfaceView
    private var w = 300.0
    private var h = 200.0
    private var attached = false

    init {
        tag()
        size()
        surfaceView.isFocusable = true
        surfaceView.isFocusableInTouchMode = true
        surfaceView.holder.addCallback(object : SurfaceHolder.Callback {
            override fun surfaceCreated(holder: SurfaceHolder) = attach(holder)

            override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) = attach(holder)

            override fun surfaceDestroyed(holder: SurfaceHolder) = detach()
        })
    }

    private fun attach(holder: SurfaceHolder) {
        if (!GlSurfaces.loaded || !holder.surface.isValid) return
        GlSurfaces.attach(id, holder.surface, host.density)
        attached = true
    }

    private fun detach() {
        if (!attached) return
        attached = false
        GlSurfaces.detach(id)
    }

    override fun configure(o: JSONObject) {
        if (o.has("width")) w = o.optDouble("width")
        if (o.has("height")) h = o.optDouble("height")
        size()
    }

    override fun onDestroy() = detach()

    private fun size() {
        lp.fixedW = px(w)
        lp.fixedH = px(h)
        surfaceView.requestLayout()
    }
}
