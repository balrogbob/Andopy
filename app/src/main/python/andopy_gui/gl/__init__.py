"""OpenGL ES 3.0 drawing in Andopy windows.

A GLView is a tkinter widget you draw on with OpenGL ES. Your program owns the loop, as with
glfw or pygame: each frame, draw between view.begin() and view.end() (or let run() do it).

    import tkinter as tk
    from andopy_gui import gl
    from andopy_gui.gl.gles import *

    view = gl.window("Triangle")          # a window filled by one GLView (or gl.GLView(parent, ...))

    def draw(frame):                      # frame.width/height in pixels, frame.dt in seconds
        glClearColor(0.1, 0.1, 0.2, 1)
        glClear(GL_COLOR_BUFFER_BIT)

    gl.run(view, draw)                    # until the window closes

Touch and keys arrive as tkinter events on the view (bind "<Button-1>", "<B1-Motion>", "<Key>"; every
finger has event.pointer). Event coordinates are in Tk units; multiply by frame.scale for pixels.
tkinter widgets can sit beside a GLView in the same window.
"""

import ctypes
import os
import time

import tkinter
from andopy_gui.gl import gles

__all__ = ["GLView", "OffscreenView", "Frame", "window", "run", "compile_shader", "link_program",
           "program", "GLError", "available"]

GLError = gles.GLError
_lib = None


def _native():
    global _lib
    if _lib is not None:
        return _lib
    candidates = []
    if os.environ.get("ANDOPY_GL_LIB"):
        candidates.append(os.environ["ANDOPY_GL_LIB"])
    # By name first: Andopy has already loaded it, and the window surfaces live in that copy.
    candidates.append("libandopy_gl.so")
    if os.environ.get("ANDOPY_NATIVE_LIB_DIR"):
        candidates.append(os.path.join(os.environ["ANDOPY_NATIVE_LIB_DIR"], "libandopy_gl.so"))
    errors = []
    for path in candidates:
        try:
            lib = ctypes.CDLL(path)
            break
        except OSError as e:
            errors.append(str(e))
    else:
        raise GLError("Andopy's GL library isn't available: " + "; ".join(errors))
    I, P = ctypes.c_int, ctypes.POINTER(ctypes.c_int)
    for name, res, args in (
        ("agl_init", I, []), ("agl_ready", I, []), ("agl_error", ctypes.c_char_p, []),
        ("agl_begin", I, [I, P, P]), ("agl_end", I, [I]), ("agl_offscreen", I, [I, I, I]),
        ("agl_density", ctypes.c_float, [I]), ("agl_has_surface", I, [I]), ("agl_forget", None, [I]),
        ("agl_shutdown", None, []),
    ):
        fn = getattr(lib, name)
        fn.restype = res
        fn.argtypes = args
    _lib = lib
    return lib


def available():
    """Whether OpenGL ES can be used here."""
    try:
        _native()
        return True
    except GLError:
        return False


def _ensure_context():
    lib = _native()
    if not lib.agl_ready() and lib.agl_init() != 0:
        raise GLError(lib.agl_error().decode("utf-8", "replace"))
    return lib


class Frame:
    """One frame being drawn: its size in pixels, scale (pixels per Tk unit), time and dt in seconds."""

    def __init__(self, view, width, height, scale, t, dt, number):
        self.view = view
        self.width = width
        self.height = height
        self.scale = scale
        self.time = t
        self.dt = dt
        self.number = number

    @property
    def aspect(self):
        return self.width / self.height if self.height else 1.0


class _Drawable:
    """begin()/end() and the frame context manager, shared by on-screen and offscreen views."""

    _gl_id = 0
    _started = None
    _last = None
    _frames = 0
    _open = False

    def begin(self):
        """Starts a frame. Returns a Frame (draw now, then end()) or None (nothing to draw on yet)."""
        lib = _ensure_context()
        w, h = ctypes.c_int(0), ctypes.c_int(0)
        r = lib.agl_begin(self._gl_id, ctypes.byref(w), ctypes.byref(h))
        if r < 0:
            raise GLError(lib.agl_error().decode("utf-8", "replace"))
        if r == 0:
            return None
        self._open = True
        now = time.perf_counter()
        if self._started is None:
            self._started = now
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self._frames += 1
        gles.glViewport(0, 0, w.value, h.value)
        self.size_px = (w.value, h.value)
        return Frame(self, w.value, h.value, self._scale(), now - self._started, dt, self._frames)

    def end(self):
        """Shows the frame begun with begin()."""
        if not self._open:
            return
        self._open = False
        if _native().agl_end(self._gl_id) != 0:
            raise GLError(_native().agl_error().decode("utf-8", "replace"))

    def frame(self):
        """`with view.frame() as f:` draws one frame if f isn't None, and always ends it."""
        view = self

        class _Ctx:
            def __enter__(self):
                self.f = view.begin()
                return self.f

            def __exit__(self, *exc):
                if self.f is not None:
                    view.end()
                return False

        return _Ctx()

    def _scale(self):
        return 1.0


class GLView(_Drawable, tkinter.Widget):
    """A widget you draw on with OpenGL ES 3.0 (see the module docs). width and height are in Tk units."""

    _kind = "glview"
    _class = "GLView"
    _defaults = {"width": 300, "height": 200, "takefocus": ""}

    def __init__(self, master=None, cnf={}, **kw):
        _native()  # fail early, with a clear message, where GL isn't available
        tkinter.Widget.__init__(self, master, "glview", cnf, kw)
        self._gl_id = self._id

    def _after_create(self):
        self._track()

    def _scale(self):
        return float(_native().agl_density(self._gl_id)) or 1.0

    @property
    def ready(self):
        """Whether the view has a surface on screen to draw on yet."""
        return bool(_native().agl_has_surface(self._gl_id))

    def destroy(self):
        if self._open:
            self.end()
        try:
            _native().agl_forget(self._gl_id)
        except GLError:
            pass
        super().destroy()


class OffscreenView(_Drawable):
    """A view drawn into memory: for tests, or rendering pictures without a window."""

    _next = -1

    def __init__(self, width, height):
        OffscreenView._next -= 1
        self._gl_id = OffscreenView._next
        self.width = int(width)
        self.height = int(height)
        if _native().agl_offscreen(self._gl_id, self.width, self.height) != 0:
            raise GLError("couldn't make an offscreen view")

    def read_pixels(self):
        """The current frame's pixels as RGBA bytes, top row first. Call between begin() and end()."""
        raw = gles.glReadPixels(0, 0, self.width, self.height, gles.GL_RGBA, gles.GL_UNSIGNED_BYTE)
        row = self.width * 4
        return b"".join(raw[r * row:(r + 1) * row] for r in range(self.height - 1, -1, -1))

    def close(self):
        _native().agl_forget(self._gl_id)


def window(title=None, master=None, **kw):
    """A window filled by one GLView, which is returned (its window is view.master)."""
    root = master if master is not None else tkinter._get_default_root()
    if title is not None and hasattr(root, "title"):
        root.title(title)
    view = GLView(root, **kw)
    view.pack(fill="both", expand=True)
    return view


def _alive(widget):
    w = widget
    while w is not None:
        if not getattr(w, "_alive", True):
            return False
        w = getattr(w, "master", None)
    return True


def run(view, draw, fps=None):
    """Calls draw(frame) for every frame of view until its window closes (or draw returns False).

    tkinter events and after() timers are handled between frames. Frames are paced by the screen's
    refresh rate; fps caps it lower. Exceptions from draw stop the loop and propagate."""
    app = view._app
    min_dt = 1.0 / fps if fps else 0.0
    try:
        while _alive(view):
            start = time.perf_counter()
            app.conn.flush()
            app.conn.process_pending()
            if not _alive(view):
                break
            f = view.begin()
            if f is None:
                time.sleep(0.02)
                continue
            try:
                keep = draw(f)
            finally:
                view.end()
            if keep is False:
                break
            if min_dt:
                left = min_dt - (time.perf_counter() - start)
                if left > 0:
                    time.sleep(left)
    finally:
        app.conn.flush()


# --------------------------------------------------------------------------- shaders

def compile_shader(kind, source):
    """Compiles a shader (GL_VERTEX_SHADER or GL_FRAGMENT_SHADER); raises GLError with the log."""
    s = gles.glCreateShader(kind)
    gles.glShaderSource(s, source)
    gles.glCompileShader(s)
    if not gles.glGetShaderiv(s, gles.GL_COMPILE_STATUS):
        log = gles.glGetShaderInfoLog(s)
        gles.glDeleteShader(s)
        name = "vertex" if kind == gles.GL_VERTEX_SHADER else "fragment"
        raise GLError(f"{name} shader didn't compile:\n{log}")
    return s


def link_program(*shaders, attributes=None):
    """Links shaders into a program; attributes ({name: location}) binds attribute locations first."""
    p = gles.glCreateProgram()
    for s in shaders:
        gles.glAttachShader(p, s)
    for name, loc in (attributes or {}).items():
        gles.glBindAttribLocation(p, loc, name)
    gles.glLinkProgram(p)
    if not gles.glGetProgramiv(p, gles.GL_LINK_STATUS):
        log = gles.glGetProgramInfoLog(p)
        gles.glDeleteProgram(p)
        raise GLError(f"program didn't link:\n{log}")
    return p


def program(vertex_source, fragment_source, attributes=None):
    """Compiles and links a vertex and a fragment shader (GLSL ES: start with "#version 300 es")."""
    vs = compile_shader(gles.GL_VERTEX_SHADER, vertex_source)
    fs = compile_shader(gles.GL_FRAGMENT_SHADER, fragment_source)
    try:
        return link_program(vs, fs, attributes=attributes)
    finally:
        gles.glDeleteShader(vs)
        gles.glDeleteShader(fs)
