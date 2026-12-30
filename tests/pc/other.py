"""Another program with a window: four colours, and it writes down what it's told. It draws them with OpenGL, or on a
Windows without that (GitHub's) as Windows does; a Mac without it has the window, and nothing in it."""
import ctypes
import sys
import time

import glfw

glfw.init()
w = glfw.create_window(640, 360, sys.argv[1], None, None)
OPENGL = bool(w)
if not OPENGL:
    glfw.window_hint(glfw.CLIENT_API, glfw.NO_API)
    w = glfw.create_window(640, 360, sys.argv[1], None, None)
glfw.set_window_pos(w, 40, 30)
if OPENGL:
    glfw.make_context_current(w)


def gl(name, *kinds):
    return ctypes.CFUNCTYPE(None, *kinds)(ctypes.cast(glfw.get_proc_address(name), ctypes.c_void_p).value)


def say(*a):
    print(*a, flush=True)


I, F, P = ctypes.c_int, ctypes.c_float, ctypes.c_void_p
PARTS = ((0, 180, (1, 0, 0)), (320, 180, (0, 1, 0)), (0, 0, (0, 0, 1)), (320, 0, (1, 1, 0)))     # (from the bottom)
if OPENGL:
    enable, cut = gl("glEnable", I), gl("glScissor", I, I, I, I)
    colour, clear = gl("glClearColor", F, F, F, F), gl("glClear", I)

    def paint():
        enable(0x0C11)
        for x, y, c in PARTS:
            cut(x, y, 320, 180)
            colour(*c, 1)
            clear(0x4000)
        glfw.swap_buffers(w)
elif sys.platform == "win32":
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    user.GetDC.restype, user.GetDC.argtypes = P, (P,)
    user.ReleaseDC.argtypes, user.FillRect.argtypes = (P, P), (P, P, P)
    gdi.CreateSolidBrush.restype, gdi.CreateSolidBrush.argtypes = P, (ctypes.c_uint32,)
    BRUSHES = [gdi.CreateSolidBrush(255 * (r | g << 8 | b << 16)) for _, _, (r, g, b) in PARTS]

    def paint():
        hwnd = glfw.get_win32_window(w)
        dc = user.GetDC(hwnd)
        for (x, y, _), brush in zip(PARTS, BRUSHES):
            user.FillRect(dc, (I * 4)(x, 180 - y, x + 320, 360 - y), brush)
        user.ReleaseDC(hwnd, dc)
else:
    def paint():
        pass
glfw.set_key_callback(w, lambda w, k, code, how, mods: how < 2 and say("down" if how else "up", k))
glfw.set_mouse_button_callback(w, lambda w, n, how, mods: say("press" if how else "let", n,
                                                              *(int(v) for v in glfw.get_cursor_pos(w))))
LIFE = 300                       # seconds: longer than any test of it, on a slow computer too
until = time.time() + LIFE
while time.time() < until and not glfw.window_should_close(w):
    paint()
    glfw.poll_events()
    if until - time.time() < LIFE - 0.1 and say.__defaults__ is None:
        say("ready")
        say.__defaults__ = ()
    time.sleep(0.01)
