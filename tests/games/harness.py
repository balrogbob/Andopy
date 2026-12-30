"""Run Andopy example programs offscreen on Mesa: gl.window gives an offscreen view, gl.run draws a fixed
number of frames, scripted touches and keys go in through the fake GUI bridge, and chosen frames are
saved as PNG.

    import harness
    shots = harness.run("rts_skirmish.py", frames=120, save={60: "rts.png"},
                        script={10: [("down", 300, 200), ("up", 300, 200)]})

Builds Andopy's GL, Dear ImGui and voxel libraries once into $ANDOPY_TEST_BUILD (default: a temp folder).
Needs g++, libegl-dev, libgles-dev and Mesa.
"""
import atexit
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
EXAMPLES = os.path.join(ROOT, "app", "src", "main", "assets", "examples")
OUT = os.environ.get("ANDOPY_TEST_BUILD") or os.path.join(tempfile.gettempdir(), "andopy-games-build")


def _stale(lib, sources):
    """Whether lib is missing or older than any of its sources."""
    return not os.path.exists(lib) or os.path.getmtime(lib) < max(os.path.getmtime(os.path.join(CPP, s))
                                                                   for s in sources)


def _build():
    os.makedirs(OUT, exist_ok=True)
    gl_lib = os.path.join(OUT, "libandopy_gl.so")
    imgui_lib = os.path.join(OUT, "libandopy_imgui.so")
    if _stale(gl_lib, ["andopy_gl.c"]):
        subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", os.path.join(CPP, "andopy_gl.c"),
                        "-o", gl_lib, "-lEGL", "-lpthread"], check=True)
    sources = ["andopy_imgui.cpp", "cimgui/cimgui.cpp", "imgui/imgui.cpp", "imgui/imgui_draw.cpp",
               "imgui/imgui_tables.cpp", "imgui/imgui_widgets.cpp", "imgui/imgui_demo.cpp",
               "imgui/backends/imgui_impl_opengl3.cpp"]
    if _stale(imgui_lib, sources):
        cxx = os.environ.get("CXX", "c++")

        def compile_one(src):
            obj = os.path.join(OUT, src.replace("/", "_") + ".o")
            subprocess.run([cxx, "-c", "-fPIC", "-O1", "-w", '-DIMGUI_USER_CONFIG="andopy_imconfig.h"',
                            "-I" + CPP, "-I" + os.path.join(CPP, "imgui"), os.path.join(CPP, src), "-o", obj],
                           check=True)
            return obj

        with ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
            objs = list(pool.map(compile_one, sources))
        subprocess.run([cxx, "-shared", "-o", imgui_lib] + objs + ["-lGLESv2"], check=True)
    voxel_lib = os.path.join(OUT, "libandopy_voxel.so")
    voxel = ["andopy_voxel.c", "andopy_voxel_model.c", "andopy_draw.c", "andopy_surface.c", "andopy_belts.c",
             "andopy_texel.c", "andopy_noise.c", "andopy_phys.c", "andopy_film.c",
             "stb/stb_voxel_render.h", "stb/stb_perlin.h", "stb/stb_image.h"]
    if _stale(voxel_lib, voxel):
        subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O2", "-w", "-fvisibility=hidden",
                        "-I" + CPP] + [os.path.join(CPP, s) for s in voxel if s.endswith(".c")]
                       + ["-o", voxel_lib, "-lm"], check=True)
    return gl_lib, imgui_lib, voxel_lib


GL_LIB, IMGUI_LIB, VOXEL_LIB = _build()
os.environ["ANDOPY_GL_LIB"] = GL_LIB
os.environ["ANDOPY_IMGUI_LIB"] = IMGUI_LIB
os.environ["ANDOPY_VOXEL_LIB"] = VOXEL_LIB
os.environ.setdefault("EGL_PLATFORM", "surfaceless")
for _name in ("ANDOPY_SAVES", "ANDOPY_WORKSPACE"):       # never the player's own saved games and settings
    os.environ[_name] = tempfile.mkdtemp(prefix="andopy-test-")
    atexit.register(shutil.rmtree, os.environ[_name], True)
WORKSPACE = os.environ["ANDOPY_WORKSPACE"]
os.environ.setdefault("ANDOPY_PROCGEN_CACHE", os.path.join(OUT, "procgen-cache"))
sys.path.insert(0, os.path.join(ROOT, "tests", "gui"))
os.chdir(OUT)  # Dear ImGui saves imgui.ini in the working folder: keep it out of the repository

from fakegui import bridge  # noqa: E402  (also puts Andopy's Python on the path)

import tkinter as tk  # noqa: E402
from andopy_gui import gl  # noqa: E402
from andopy_gui.gl.gles import (GL_FRAMEBUFFER, GL_RGBA, GL_UNSIGNED_BYTE, glBindFramebuffer,  # noqa: E402
                                 glReadPixels)
from procibattle import pngio  # noqa: E402

import numpy as np  # noqa: E402


def touch(view, action, x, y, p=0):
    """A finger event in Tk units (the fake bridge's scale is 1: pixels)."""
    bridge.events.put({"t": "touch", "id": view._id, "a": action, "p": p, "x": x, "y": y, "rx": x, "ry": y})


def key(view, sym, action="both", ch=None):
    for a in (("down", "up") if action == "both" else (action,)):
        e = {"t": "key", "id": view.master._id, "a": a, "state": 0, "sym": sym}
        if ch:
            e["ch"] = ch
        bridge.events.put(e)


def mouse(view, action, x=0.0, y=0.0, b=0, d=0.0, dx=0.0, dy=0.0):
    """A mouse event as Android reports one (ChromeOS): "motion" (with dx, dy while locked), "press" and
    "release" of button b, or "wheel" by d notches. A locked mouse's events go to the view that locked it."""
    e = {"t": "mouse", "id": view._id, "a": action, "x": x, "y": y, "rx": x, "ry": y}
    if b:
        e["b"] = b
    if d:
        e["d"] = d
    if dx or dy:
        e.update(dx=dx, dy=dy, locked=True)
    bridge.events.put(e)


def pad(view, action, what=None, dev=7):
    """A gamepad's event as Android reports one: "down", "up" or "tap" of a button (its name in
    andopy_gui.gamepad), "axes" with {"lx": 1.0, ...} (those left out are at rest), or "gone". dev: which of several."""
    e = {"t": "pad", "id": view.master._id, "dev": dev, "name": "Test pad"}
    if action == "axes":
        bridge.events.put(dict(e, a=action, **(what or {})))
    elif action == "gone":
        bridge.events.put(dict(e, a=action))
    else:
        for a in (("down", "up") if action == "tap" else (action,)):
            bridge.events.put(dict(e, a=a, b=what))


class Result:
    def __init__(self):
        self.frames = 0
        self.saved = {}
        self.error = None
        self.globals = None
        self.seconds = 0.0


def _eyes(stage):
    """What a pretend headset's eyes see, side by side."""
    both = []
    for eye in stage.eyes:
        glBindFramebuffer(GL_FRAMEBUFFER, stage._target(eye)[1])
        raw = glReadPixels(0, 0, eye.width, eye.height, GL_RGBA, GL_UNSIGNED_BYTE)
        both.append(np.frombuffer(raw, np.uint8).reshape(eye.height, eye.width, 4)[::-1, :, :3])
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    return np.ascontiguousarray(np.concatenate(both, axis=1))


def run(example, frames=60, size=(960, 540), save=None, script=None, dt=1 / 30, keep_saves=False,
        drive=None):
    """Runs an example (a file in the examples folder, or a path) for `frames` frames.

    save: {frame number: png path}; script: {frame number: [("down"|"move"|"up", x, y[, finger]) or
    ("key", keysym) or ("keydown"/"keyup", keysym) or ("mouse", action, {x, y, b, d, dx, dy}) or
    ("pad", action, button or axes) or a callable(view, globals)]}. Frame time is faked to
    dt per frame and random is seeded, so runs are repeatable. Returns a Result (frames drawn, saved paths,
    the program's globals). drive: a generator function (view, globals) run on up to its next yield before each
    frame; the run ends with it, or with the program (it has `frames` frames to finish, or the run fails).
    Saved games are forgotten first, unless keep_saves."""
    if not keep_saves:
        shutil.rmtree(os.environ["ANDOPY_SAVES"], ignore_errors=True)
    path = example if os.path.isabs(example) else os.path.join(EXAMPLES, example)
    res = Result()
    save, script = save or {}, script or {}
    w, h = size
    state = {}

    def window(title=None, master=None, **kw):
        root = master if master is not None else tk.Tk()
        bridge.sizes = {}
        view = gl.GLView(root, width=w, height=h)
        bridge.sizes[view._id] = (w, h)
        view.pack(fill="both", expand=True)
        root.update()
        if gl._native().agl_offscreen(view._gl_id, w, h) != 0:
            raise RuntimeError("no room for another view: something isn't closing its own")
        state["view"] = view
        return view

    def run_loop(view, draw, fps=None):
        app = view._app
        app.conn.flush()
        app.conn.process_pending()
        getattr(app, "pads", {}).clear()              # (an earlier program's gamepad: menus are longer with one)
        clock = {"t": 0.0}
        real_perf = time.perf_counter
        time.perf_counter = lambda: clock["t"]  # GL frames read time here: make it step by dt
        start = real_perf()
        driver = drive(view, res.globals) if drive is not None else None
        try:
            for n in range(1, frames + 1):
                if driver is not None:
                    try:
                        next(driver)
                    except StopIteration:
                        driver = None
                        break
                for ev in script.get(n, []):
                    if callable(ev):
                        ev(view, res.globals)
                    elif ev[0] == "key":
                        key(view, ev[1])
                    elif ev[0] in ("keydown", "keyup"):
                        key(view, ev[1], ev[0][3:])
                    elif ev[0] == "pad":                    # ("pad", "down"|"up"|"axes"|"gone", what)
                        pad(view, *ev[1:])
                    elif ev[0] == "mouse":                  # ("mouse", action, {x, y, b, d, dx, dy})
                        mouse(view, ev[1], **(ev[2] if len(ev) > 2 else {}))
                    else:
                        touch(view, ev[0], ev[1], ev[2], ev[3] if len(ev) > 3 else 0)
                app.conn.flush()
                app.conn.process_pending()
                clock["t"] += dt
                stage = getattr(view, "_vr", None)
                if stage is not None:                       # (a headset, that drive has put on: what its eyes see)
                    keep, res.frames = stage.step(draw), n
                    if n in save:
                        res.saved[n] = path = save[n]
                        pngio.write_png(path, _eyes(stage))
                    if keep is False:
                        break
                    continue
                f = view.begin()
                if f is None:
                    continue
                try:
                    keep = draw(f)
                    if n in save:
                        raw = glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE)
                        img = np.frombuffer(raw, np.uint8).reshape(h, w, 4)[::-1]
                        pngio.write_png(save[n], np.ascontiguousarray(img[:, :, :3]))
                        res.saved[n] = save[n]
                finally:
                    view.end()
                res.frames = n
                if keep is False:
                    driver = None
                    break
            if driver is not None:
                raise TimeoutError(f"{example}: the driver wasn't done after {res.frames} frames")
        finally:
            time.perf_counter = real_perf
            res.seconds = real_perf() - start

    afar = sys.modules.get("andopy_gui.afar")
    if afar is not None:
        afar.starts = False                     # (one that's about it says so itself)
    random.seed(0)  # the examples' own random choices (seeds, AI) repeat too
    real = gl.window, gl.run
    gl.window, gl.run = window, run_loop
    try:
        g = {"__name__": "__main__", "__file__": path}
        res.globals = g
        with open(path, encoding="utf-8") as src:
            code = compile(src.read(), path, "exec")
        exec(code, g)
    finally:
        gl.window, gl.run = real
        if "view" in state:
            try:
                state["view"].master.destroy()
            except tk.TclError:  # already gone
                pass
    return res


def pad_run(example, play, frames=900, **kw):
    """Plays an example with a scripted gamepad: play(view, globals, p) is a generator, p the gamepad."""
    size = kw.pop("size", (480, 270))

    class Pad:
        def __init__(self, view):
            self.view, self.state = view, view._gamepad

        def tap(self, name):
            pad(self.view, "down", name)
            yield
            yield
            pad(self.view, "up", name)
            yield
            yield

        def wake(self):
            """Picks the gamepad up: a nudge of a stick, too small to choose anything else."""
            yield from self.hold(3, lx=0.45)

        def axes(self, **ax):
            pad(self.view, "axes", ax)

        def hold(self, n, **ax):
            self.axes(**ax)
            for _ in range(n):
                yield
            self.axes()
            yield
            yield

        def until(self, cond, n=600):
            for _ in range(n):
                if cond():
                    return
                yield
            raise TimeoutError(f"{example}: waited {n} frames")

    def drive(view, g):
        pad(view, "gone")                      # whatever an earlier run left held
        yield
        p = Pad(view)
        yield from play(view, g, p)

    return run(example, frames=frames, size=size, drive=drive, **kw)
