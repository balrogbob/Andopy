"""Tests andopy_gui.imgui against the real Dear ImGui library and OpenGL ES (Mesa, no screen needed).

Builds Andopy's GL and Dear ImGui libraries with the system's compilers, checks that the Python
mirrors of Dear ImGui's structs match the C++ layout, then runs a GUI in an offscreen GLView and
drives it with simulated touches and typing.

Run: python tests/imgui/test_imgui.py  (exits nonzero on failure; needs g++, libegl-dev, libgles-dev)
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import traceback
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
OUT = tempfile.mkdtemp(prefix="andopy-imgui-")


def build():
    gl = os.path.join(OUT, "libandopy_gl.so")
    subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", "-Wall", os.path.join(CPP, "andopy_gl.c"),
                    "-o", gl, "-lEGL", "-lpthread"], check=True)
    sources = ["andopy_imgui.cpp", "cimgui/cimgui.cpp", "imgui/imgui.cpp", "imgui/imgui_draw.cpp",
               "imgui/imgui_tables.cpp", "imgui/imgui_widgets.cpp", "imgui/imgui_demo.cpp",
               "imgui/backends/imgui_impl_opengl3.cpp"]
    cxx = os.environ.get("CXX", "c++")

    def compile_one(src):
        obj = os.path.join(OUT, src.replace("/", "_") + ".o")
        subprocess.run([cxx, "-c", "-fPIC", "-O1", "-w", '-DIMGUI_USER_CONFIG="andopy_imconfig.h"',
                        "-I" + CPP, "-I" + os.path.join(CPP, "imgui"), os.path.join(CPP, src), "-o", obj], check=True)
        return obj

    with ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
        objs = list(pool.map(compile_one, sources))
    lib = os.path.join(OUT, "libandopy_imgui.so")
    subprocess.run([cxx, "-shared", "-o", lib] + objs + ["-lGLESv2"], check=True)
    return gl, lib


GL_LIB, IMGUI_LIB = build()
os.environ["ANDOPY_GL_LIB"] = GL_LIB
os.environ["ANDOPY_IMGUI_LIB"] = IMGUI_LIB
os.environ.setdefault("EGL_PLATFORM", "surfaceless")
sys.path.insert(0, os.path.join(ROOT, "tests", "gui"))

from fakegui import bridge  # noqa: E402  (also puts Andopy's Python on the path)

import tkinter as tk  # noqa: E402
from andopy_gui import gl, imgui  # noqa: E402
from andopy_gui.gl.gles import GL_RGBA, GL_UNSIGNED_BYTE, glReadPixels  # noqa: E402
from andopy_gui.imgui import _bindings, _runtime  # noqa: E402

failures = []
TYPED = "Ünïcode " + "x" * 300


def check(name, cond):
    if not cond:
        failures.append(name)
        print("FAIL", name)


def test_struct_layouts():
    lib = _runtime.lib
    lib.aim_struct_size.restype = ctypes.c_long
    lib.aim_struct_size.argtypes = [ctypes.c_char_p]
    lib.aim_field.restype = ctypes.c_char_p
    lib.aim_field.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_long), ctypes.POINTER(ctypes.c_char_p)]
    classes = {c._cname: c for c in vars(_bindings).values()
               if isinstance(c, type) and issubclass(c, _runtime._Struct) and hasattr(c, "_cname")}
    bad = []
    for name, cls in classes.items():
        if lib.aim_struct_size(name.encode()) != ctypes.sizeof(cls):
            bad.append(f"size of {name}: C++ {lib.aim_struct_size(name.encode())}, Python {ctypes.sizeof(cls)}")
    off, st = ctypes.c_long(), ctypes.c_char_p()
    n = lib.aim_field_count()
    for i in range(n):
        field = lib.aim_field(i, ctypes.byref(off), ctypes.byref(st)).decode()
        cls = classes[st.value.decode()]
        if getattr(cls, field).offset != off.value:
            bad.append(f"{st.value.decode()}.{field}: C++ {off.value}, Python {getattr(cls, field).offset}")
    for b in bad[:20]:
        print("  ", b)
    check("struct layouts match", not bad)
    check("many fields checked", n > 400 and len(classes) > 30)


def offscreen_view(w=480, h=360):
    root = tk.Tk()
    view = gl.GLView(root, width=w, height=h)
    view.pack()
    root.update()
    gl._native().agl_offscreen(view._gl_id, w, h)
    return root, view


def touch(view, action, x, y, p=0):
    bridge.events.put({"t": "touch", "id": view._id, "a": action, "p": p, "x": x, "y": y, "rx": x, "ry": y})


def key(view, ch=None, sym=None):
    for a in ("down", "up"):
        e = {"t": "key", "id": view.master._id, "a": a, "state": 0}
        if ch:
            e["ch"] = ch
        if sym:
            e["sym"] = sym
        bridge.events.put(e)


def test_widgets_touch_and_typing():
    root, view = offscreen_view()
    state = {"frame": 0, "clicks": 0, "v": 0.25, "text": "hi", "checked": False, "btn": None, "field": None,
             "pixels": None, "combo": 1}

    def gui():
        s = state
        s["frame"] += 1
        f = s["frame"]
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_size((400, 300))
        imgui.begin("Test", None, imgui.WindowFlags_.no_move)
        imgui.text(f"frame {f} 100% done")  # '%' must not be read as a format
        if imgui.button("Press me"):
            s["clicks"] += 1
        s["btn"] = imgui.get_item_rect_min() + (5, 5)
        changed, s["v"] = imgui.slider_float("value", s["v"], 0.0, 1.0)
        changed, s["checked"] = imgui.checkbox("check", s["checked"])
        changed, s["combo"] = imgui.combo("pick", s["combo"], ["a", "b", "c"])
        changed, s["text"] = imgui.input_text("name", s["text"])
        s["field"] = imgui.get_item_rect_min() + (8, 5)
        imgui.end()
        # script the user
        bx, by = s["btn"]
        fx, fy = s["field"]
        if f == 3:
            touch(view, "down", bx, by)
        elif f == 5:
            touch(view, "up", bx, by)
        elif f == 7:
            touch(view, "down", fx, fy)
        elif f == 9:
            touch(view, "up", fx, fy)
        elif f == 11:
            for _ in range(3):
                key(view, sym="BackSpace", ch="\b")
            for ch in TYPED:  # longer than the starting buffer
                key(view, ch=ch)
        return f < 30

    imgui.run(gui, view=view, ini=None)
    check("button clicked once", state["clicks"] == 1)
    # the touch put the cursor before "hi" (so the backspaces had nothing to delete); the text grew past
    # its starting buffer
    check("text typed", TYPED in state["text"] and len(state["text"]) == len(TYPED) + 2)
    check("keyboard shown for editing", any(c["op"] == "kbd" and c["show"] for c in bridge.commands))
    check("values pass through", state["v"] == 0.25 and state["combo"] == 1)
    root.destroy()


def test_draws_pixels_and_draw_list():
    root, view = offscreen_view(200, 150)
    r = imgui.Renderer(view, ini=None)
    out = {}

    def draw(f):
        from andopy_gui.gl.gles import glClearColor, glClear, GL_COLOR_BUFFER_BIT
        glClearColor(0, 0, 0, 1)
        glClear(GL_COLOR_BUFFER_BIT)
        r.new_frame(f)
        dl = imgui.get_foreground_draw_list()
        dl.add_rect_filled((20, 20), (60, 60), imgui.color_u32(1, 0, 0))
        dl.add_polyline([(0, 100), (50, 120), (100, 100)], imgui.color_u32(0, 1, 0), 3.0)
        if f.number == 1:
            # old pyimgui's order (rounding, flags, thickness): a clear error naming the argument
            try:
                dl.add_rect((1, 1), (5, 5), imgui.color_u32(1, 1, 1), 0, 0, 2.0)
                out["argerr"] = "no error"
            except TypeError as e:
                out["argerr"] = str(e)
        imgui.show_demo_window()
        r.render()
        if f.number == 3:
            px = glReadPixels(0, 0, 200, 150, GL_RGBA, GL_UNSIGNED_BYTE)
            i = ((150 - 40) * 200 + 40) * 4  # (40, 40) from the top
            out["red"] = tuple(px[i:i + 4])
            return False

    try:
        gl.run(view, draw)
    finally:
        r.close()
    check("draw list rectangle drawn", out.get("red") == (255, 0, 0, 255))
    err = out.get("argerr", "")
    check("wrong argument type explained", "ImDrawList.add_rect(" in err and "argument 7 (flags)" in err and "thickness" in err)
    root.destroy()


def test_get_io_before_first_frame():
    # like Dear ImGui's own examples: context, io and style set up first, then frames
    def no_context_raises():
        try:
            imgui.get_io()
            return False
        except imgui.ImGuiError:
            return True

    check("get_io() without a context raises", imgui.get_current_context() or no_context_raises())
    root, view = offscreen_view(120, 90)
    r = imgui.Renderer(view, ini=None)
    io = imgui.get_io()
    io.config_windows_move_from_title_bar_only = False
    imgui.get_style().alpha = 0.5
    sizes = []

    def draw(f):
        r.new_frame(f)
        sizes.append(tuple(imgui.get_io().display_size))
        imgui.begin("w")
        imgui.text("hi")
        imgui.end()
        r.render()
        return f.number < 2

    try:
        gl.run(view, draw)
        check("settings made before the first frame are kept",
              not imgui.get_io().config_windows_move_from_title_bar_only and abs(imgui.get_style().alpha - 0.5) < 1e-6)
    finally:
        r.close()
    check("frames ran", sizes[-1:] == [(120.0, 90.0)])
    check("get_io() after close raises", no_context_raises())
    root.destroy()


def test_check_failure_raises():
    root, view = offscreen_view(100, 100)

    def gui():
        imgui.begin("never ended")

    try:
        imgui.run(gui, view=view, ini=None)
        check("missing end() raises", False)
    except imgui.ImGuiError as e:
        check("message explains", "Begin" in str(e) or "End" in str(e))
    root.destroy()


def test_point_lists():
    """Every point of a list goes to ImGui, as pairs or as numpy arrays (half of them used to)."""
    import numpy as np
    from andopy_gui.imgui import _runtime
    points = [(0.0, 1.0), (2.0, 3.0), (4.0, 5.0)]
    for given in (points, np.array(points)):
        buf, n = _runtime._vec_array(given, imgui.ImVec2)
        check("three 2D points are three", n == 3 and list(buf) == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0])
    buf, n = _runtime._vec_array([(1, 2, 3, 4), (5, 6, 7, 8)], imgui.ImVec4)
    check("two 4D points are two", n == 2 and list(buf) == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0])


def test_api_shapes():
    root, view = offscreen_view(300, 300)
    seen = {}

    def gui():
        io = imgui.get_io()
        seen["display"] = tuple(io.display_size)
        seen["camel"] = io.DisplaySize == io.display_size
        imgui.begin("Shapes")
        seen["color"] = imgui.color_edit3("c", [0.1, 0.2, 0.3])
        seen["drag2"] = imgui.drag_int2("d", [1, 2])
        opened = imgui.collapsing_header("hdr", 0, True)
        seen["hdr"] = opened
        imgui.plot_lines("plot", [0.0, 1.0, 0.5])
        import numpy as np
        imgui.plot_histogram("hist", np.array([1, 2, 3], dtype=np.float32))
        seen["win_pos"] = imgui.get_window_pos()
        imgui.end()
        dock = imgui.get_id("dock")
        seen["dock_id"] = dock
        seen["hsv"] = imgui.color_convert_rgb_to_hsv(1.0, 0.0, 0.0)
        return False

    imgui.run(gui, view=view, ini=None)
    check("display size", seen["display"] == (300.0, 300.0))
    check("CamelCase fields", seen["camel"])
    check("color_edit3 returns (changed, list)", seen["color"][0] is False and
          [round(c, 3) for c in seen["color"][1]] == [0.1, 0.2, 0.3])
    check("drag_int2", seen["drag2"] == (False, [1, 2]))
    check("collapsing header with visibility", isinstance(seen["hdr"], tuple) and seen["hdr"][1] is True)
    check("vec2 returns", len(seen["win_pos"]) == 2)
    check("ids are ints", isinstance(seen["dock_id"], int) and seen["dock_id"] != 0)
    check("outputs returned", tuple(round(v, 3) for v in seen["hsv"]) == (0.0, 1.0, 1.0))
    check("enum names", imgui.WindowFlags_.no_title_bar == imgui.ImGuiWindowFlags_NoTitleBar == 1)
    root.destroy()


def test_multitouch_imgui_with_game_regions():
    """One finger drags an ImGui slider while others use a stick and a look region, all at once."""
    from andopy_gui import touch as touchmod
    root, view = offscreen_view(600, 400)
    layer = touchmod.layer(view)
    stick = layer.stick((0, 0.5, 0.5, 1), radius=50)
    look = layer.drag((0.5, 0, 1, 1))
    caught = []
    layer.on_touch(down=lambda f: caught.append(f.id))
    s = {"frame": 0, "v": 0.0, "slider": None, "stick": [], "look": [0.0, 0.0], "owners": {}}

    def gui():
        s["frame"] += 1
        f = s["frame"]
        imgui.set_next_window_pos((0, 0))
        imgui.set_next_window_size((280, 150))
        imgui.begin("Panel", None, imgui.WindowFlags_.no_move)
        imgui.set_next_item_width(200)
        _, s["v"] = imgui.slider_float("v", s["v"], 0.0, 1.0)
        s["slider"] = (imgui.get_item_rect_min(), imgui.get_item_rect_max())
        imgui.end()
        layer.debug_draw()
        dx, dy = look.take()
        s["look"][0] += dx
        s["look"][1] += dy
        s["stick"].append(stick.value)
        (x0, y0), (x1, y1) = s["slider"]
        ym = (y0 + y1) / 2
        if f == 3:
            touch(view, "down", x0 + 2, ym, p=5)          # on the slider
            touch(view, "down", 100, 300, p=6)            # the stick
            touch(view, "down", 450, 100, p=7)            # the look region
        elif f == 5:
            touch(view, "move", x1 - 2, ym, p=5)          # drag the slider to the end...
            touch(view, "move", 150, 300, p=6)            # ...while pushing the stick right...
            touch(view, "move", 470, 90, p=7)             # ...and looking around
        elif f == 6:
            s["owners"] = {fid: touchmod._owner_name(fg.owner) for fid, fg in layer.fingers.items()}
            s["held"] = stick.value
        elif f == 8:
            for p, (x, y) in ((5, (x1 - 2, ym)), (6, (150, 300)), (7, (470, 90))):
                touch(view, "up", x, y, p=p)
        elif f == 10:
            touch(view, "down", 290, 170, p=8)            # outside everything: the catch-all
            touch(view, "up", 290, 170, p=8)
        return f < 14

    imgui.run(gui, view=view, ini=None)
    check("owners", s["owners"] == {5: "imgui", 6: "stick", 7: "drag"})
    check("slider dragged during the other touches", s["v"] > 0.9)
    check("stick pushed right while held", s["held"] == (1.0, 0.0))
    check("stick released", s["stick"][-1] == (0.0, 0.0))
    check("look deltas", s["look"] == [20.0, -10.0])
    check("catch-all got the stray finger", caught == [8])
    check("all fingers released", not layer.fingers)
    root.destroy()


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
    print("all imgui tests passed")


if __name__ == "__main__":
    main()
