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

On a PC (Andopy for PC: the andopy-pc package) the same API opens GLFW windows: gl.window() is a desktop
window, the mouse is finger 0, keys and the wheel arrive as tkinter-style events, and shaders written for
"#version 300 es" run on desktop OpenGL (see andopy_gui.gl._desktop).
"""

from andopy_gui import _platform
from andopy_gui.gl._frame import Frame
from andopy_gui.gl import gles  # noqa: E402

__all__ = ["GLView", "OffscreenView", "Frame", "window", "run", "compile_shader", "link_program",
           "program", "GLError", "available", "backend"]

GLError = gles.GLError


def backend():
    """"android" (Andopy, EGL surfaces from Android) or "desktop" (GLFW windows on a PC)."""
    return _platform.backend()


if _platform.desktop():
    from andopy_gui.gl._desktop import GLView, OffscreenView, available, run, window  # noqa: E402,F401
else:
    # _native: for the tests
    from andopy_gui.gl._android import GLView, OffscreenView, _native, available, run, window  # noqa: E402,F401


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
