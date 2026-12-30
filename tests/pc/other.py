"""Another program with a window: four colours, and it writes down what it's told."""
import ctypes
import sys
import time

import glfw

glfw.init()
w = glfw.create_window(640, 360, sys.argv[1], None, None)
glfw.set_window_pos(w, 40, 30)
glfw.make_context_current(w)


def gl(name, *kinds):
    return ctypes.CFUNCTYPE(None, *kinds)(ctypes.cast(glfw.get_proc_address(name), ctypes.c_void_p).value)


def say(*a):
    print(*a, flush=True)


I, F = ctypes.c_int, ctypes.c_float
enable, cut = gl("glEnable", I), gl("glScissor", I, I, I, I)
colour, clear = gl("glClearColor", F, F, F, F), gl("glClear", I)
glfw.set_key_callback(w, lambda w, k, code, how, mods: how < 2 and say("down" if how else "up", k))
glfw.set_mouse_button_callback(w, lambda w, n, how, mods: say("press" if how else "let", n,
                                                              *(int(v) for v in glfw.get_cursor_pos(w))))
LIFE = 300                       # seconds: longer than any test of it, on a slow computer too
until = time.time() + LIFE
while time.time() < until and not glfw.window_should_close(w):
    enable(0x0C11)
    for x, y, c in ((0, 180, (1, 0, 0)), (320, 180, (0, 1, 0)), (0, 0, (0, 0, 1)), (320, 0, (1, 1, 0))):
        cut(x, y, 320, 180)
        colour(*c, 1)
        clear(0x4000)
    glfw.swap_buffers(w)
    glfw.poll_events()
    if until - time.time() < LIFE - 0.1 and say.__defaults__ is None:
        say("ready")
        say.__defaults__ = ()
    time.sleep(0.01)
