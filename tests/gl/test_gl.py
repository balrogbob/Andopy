"""Tests andopy_gui.gl against the real C library and the system's OpenGL ES (Mesa, no screen needed).

The library is built here with the system's C compiler. Views are drawn offscreen (EGL pbuffers on
Mesa's surfaceless platform) and checked by reading their pixels back.

Run: python tests/gl/test_gl.py  (exits nonzero on failure; needs libegl-dev and Mesa's EGL/GLES)
"""
import array
import os
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
OUT = tempfile.mkdtemp(prefix="andopy-gl-")
LIB = os.path.join(OUT, "libandopy_gl.so")

subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", "-Wall", os.path.join(CPP, "andopy_gl.c"),
                "-o", LIB, "-lEGL", "-lpthread"], check=True)
os.environ["ANDOPY_GL_LIB"] = LIB
os.environ.setdefault("EGL_PLATFORM", "surfaceless")
sys.path.insert(0, os.path.join(ROOT, "tests", "gui"))

from fakegui import bridge  # noqa: E402  (also puts Andopy's Python on the path)

import tkinter as tk  # noqa: E402
from andopy_gui import gl  # noqa: E402
from andopy_gui.gl.gles import *  # noqa: E402,F401,F403

failures = []


def check(name, cond):
    if not cond:
        failures.append(name)
        print("FAIL", name)


def pixel(rgba, w, x, y):
    i = (y * w + x) * 4
    return tuple(rgba[i:i + 4])


def near(a, b, tol=3):
    return all(abs(p - q) <= tol for p, q in zip(a, b))


VS = """#version 300 es
layout(location = 0) in vec2 pos;
layout(location = 1) in vec3 color;
out vec3 v_color;
uniform mat4 transform;
void main() { v_color = color; gl_Position = transform * vec4(pos, 0.0, 1.0); }
"""

FS = """#version 300 es
precision mediump float;
in vec3 v_color;
out vec4 frag;
void main() { frag = vec4(v_color, 1.0); }
"""


def test_clear_and_info():
    view = gl.OffscreenView(64, 32)
    with view.frame() as f:
        check("frame size", (f.width, f.height) == (64, 32))
        glClearColor(1.0, 0.0, 0.0, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
        px = view.read_pixels()
        check("read size", len(px) == 64 * 32 * 4)
        check("clear red", near(pixel(px, 64, 10, 10), (255, 0, 0, 255)))
        version = glGetString(GL_VERSION)
        check("es version string", isinstance(version, str) and "OpenGL ES" in version)
        check("max texture size", glGetIntegerv(GL_MAX_TEXTURE_SIZE) >= 1024)
        gl.gles.check_error("clear")
    view.close()


def test_triangle_with_numpy_and_lists():
    import numpy as np
    view = gl.OffscreenView(100, 100)
    with view.frame():
        prog = gl.program(VS, FS)
        check("program", prog > 0)
        verts = np.array([-1, -1, 1, 0, 0,
                          3, -1, 1, 0, 0,
                          -1, 3, 1, 0, 0], dtype=np.float32)  # covers the whole view, red
        vao = glGenVertexArrays(1)
        vbo = glGenBuffers(1)
        glBindVertexArray(vao)
        glBindBuffer(GL_ARRAY_BUFFER, vbo)
        glBufferData(GL_ARRAY_BUFFER, verts, GL_STATIC_DRAW)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 20, 0)
        glEnableVertexAttribArray(1)
        glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, 20, 8)
        glUseProgram(prog)
        loc = glGetUniformLocation(prog, "transform")
        check("uniform location", loc >= 0)
        # scale x and y by 0.5: the triangle now covers only the lower-left quarter, roughly
        glUniformMatrix4fv(loc, 1, GL_FALSE, [0.5, 0, 0, 0, 0, 0.5, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])
        glUniformMatrix4fv(loc, 1, GL_TRUE, np.diag([0.5, 0.5, 1, 1]).astype(np.float32))  # ES 3 allows transpose
        gl.gles.check_error("transposed matrix")
        glClearColor(0, 0, 1, 1)
        glClear(GL_COLOR_BUFFER_BIT)
        glDrawArrays(GL_TRIANGLES, 0, 3)
        px = view.read_pixels()  # top row first
        check("inside red", near(pixel(px, 100, 30, 70), (255, 0, 0, 255)))
        check("outside blue", near(pixel(px, 100, 90, 10), (0, 0, 255, 255)))
        gl.gles.check_error("triangle")
        glDeleteBuffers([vbo])
        glDeleteVertexArrays([vao])
        glDeleteProgram(prog)
    view.close()


def test_shader_errors():
    view = gl.OffscreenView(8, 8)
    with view.frame():
        try:
            gl.compile_shader(GL_FRAGMENT_SHADER, "#version 300 es\nvoid main() { nope; }")
            check("bad shader raises", False)
        except gl.GLError as e:
            check("error names shader", "fragment shader" in str(e))
    view.close()


def test_texture_roundtrip():
    view = gl.OffscreenView(4, 4)
    with view.frame():
        tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, tex)
        data = bytes([0, 255, 0, 255] * 16)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 4, 4, 0, GL_RGBA, GL_UNSIGNED_BYTE, data)
        fbo = glGenFramebuffers(1)
        glBindFramebuffer(GL_FRAMEBUFFER, fbo)
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0)
        check("fbo complete", glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE)
        raw = glReadPixels(0, 0, 4, 4, GL_RGBA, GL_UNSIGNED_BYTE)
        check("texture readback", raw == data)
        buf = array.array("B", bytes(64))
        glReadPixels(0, 0, 4, 4, GL_RGBA, GL_UNSIGNED_BYTE, buf)
        check("readback into buffer", bytes(buf) == data)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glDeleteFramebuffers([fbo])
        glDeleteTextures([tex])
    view.close()


def test_views_give_their_places_back():
    for k in range(100):                                    # let go of without closing
        view = gl.OffscreenView(4, 4)
        view.itself = view                                  # (and only the collector can tell)
        with view.frame() as f:
            assert f is not None, k
    view = None
    held = []
    try:
        for _ in range(100):
            held.append(gl.OffscreenView(4, 4))
        raise AssertionError("there's no end to the views")
    except gl.GLError as e:
        assert "too many" in str(e), e
    assert len(held) >= 30, len(held)
    held.pop().close()
    view = gl.OffscreenView(4, 4)                           # one closed makes room for one
    with view.frame() as f:
        assert f is not None
    view.close()
    view.close()                                            # twice does no harm
    for v in held:
        v.close()


def test_glview_widget_and_loop():
    root = tk.Tk()
    view = gl.GLView(root, width=200, height=120)
    view.pack(fill="both", expand=True)
    root.update()
    news = [c for c in bridge.commands if c["op"] == "new" and c["id"] == view._id]
    check("glview created", news and news[0]["type"] == "glview")
    check("glview tracked", any(c["op"] == "track" and c["id"] == view._id for c in bridge.commands))
    check("no surface yet", view.begin() is None and not view.ready)
    # stand in for Android attaching a window: back the view with a pbuffer
    gl._native().agl_offscreen(view._gl_id, 40, 30)
    check("ready", view.ready)
    frames = []
    clicks = []
    view.bind("<Button-1>", lambda e: clicks.append((e.x, e.y)))

    def draw(f):
        frames.append((f.width, f.height, f.number))
        glClearColor(0, 1, 0, 1)
        glClear(GL_COLOR_BUFFER_BIT)
        if f.number == 2:
            bridge.events.put({"t": "touch", "id": view._id, "a": "down", "p": 0, "x": 5, "y": 6,
                               "rx": 5, "ry": 6})
        return f.number < 5

    gl.run(view, draw)
    check("five frames", [n for _, _, n in frames] == [1, 2, 3, 4, 5])
    check("frame size", frames[0][:2] == (40, 30))
    check("touch delivered between frames", clicks == [(5, 6)])
    # the loop also stops when the window is closed
    count = []

    def closer(f):
        count.append(1)
        if len(count) == 3:
            root.destroy()

    gl.run(view, closer)
    check("stops when window closes", len(count) == 3)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        try:
            t()
            print("ok", t.__name__)
        except Exception:
            failures.append(t.__name__)
            traceback.print_exc()
    if failures:
        print(f"{len(failures)} failure(s)")
        sys.exit(1)
    print("all gl tests passed")


if __name__ == "__main__":
    main()
