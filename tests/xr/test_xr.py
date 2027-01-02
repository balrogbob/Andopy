"""Tests andopy_gui.vr: the native OpenXR layer (andopy_xr.c) against a runtime made for the tests (fake_runtime.c,
which takes note of what a real one would refuse), and with a pretend headset the hands, panels and gamepad.

Run: python tests/xr/test_xr.py [test names]  (exits nonzero on failure; needs Mesa, as tests/games does)
"""
import ctypes
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
OUT = tempfile.mkdtemp(prefix="andopy-xr-")
XR, FAKE = os.path.join(OUT, "libandopy_xr.so"), os.path.join(OUT, "libfake_runtime.so")

for lib, src in ((XR, os.path.join(CPP, "andopy_xr.c")), (FAKE, os.path.join(HERE, "fake_runtime.c"))):
    subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", "-std=gnu11", "-Wall", "-Wextra",
                    "-Werror", "-Wno-missing-field-initializers", "-fvisibility=hidden", "-I" + CPP, src, "-o", lib,
                    "-ldl", "-lm"], check=True)
os.environ["ANDOPY_XR_LIB"] = XR
sys.path[:0] = [os.path.join(ROOT, "tests", "games"), os.path.join(ROOT, "tests")]

import harness  # noqa: E402
import hearing  # noqa: E402
import parts  # noqa: E402
import tkinter as tk  # noqa: E402
import numpy as np  # noqa: E402
from andopy_gui import ears, gamepad, gl, imgui, physics, posture, procgen, scene, stereo, touch, vr  # noqa: E402
from andopy_gui.gl import gles as g  # noqa: E402

failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


def near(a, b, tol=1e-4):
    return np.allclose(np.asarray(a, float), np.asarray(b, float), atol=tol)


def window(w=640, h=400):
    root = tk.Tk()
    harness.bridge.sizes = {}
    view = gl.GLView(root, width=w, height=h)
    harness.bridge.sizes[view._id] = (w, h)
    view.pack(fill="both", expand=True)
    root.update()
    assert gl._native().agl_offscreen(view._gl_id, w, h) == 0
    return view


def play(view, steps, draw=None):
    """Runs gl.run, going on with the generator before each frame, till it's done."""
    def one(f):
        if draw is not None:
            draw(f)
        try:
            next(steps)
        except StopIteration:
            return False

    try:
        gl.run(view, one)
    finally:
        vr.stop(view)
        view.master.destroy()


def picture(texture, w, h):
    """A texture's pixels, from the top."""
    fbo = g.glGenFramebuffers(1)
    g.glBindFramebuffer(g.GL_FRAMEBUFFER, fbo)
    g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_TEXTURE_2D, texture, 0)
    raw = g.glReadPixels(0, 0, w, h, g.GL_RGBA, g.GL_UNSIGNED_BYTE)
    g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
    g.glDeleteFramebuffers([fbo])
    return np.frombuffer(raw, np.uint8).reshape(h, w, 4)[::-1].astype(int)


def fill(f, colour):
    g.glClearColor(*colour, 1.0)
    g.glClear(g.GL_COLOR_BUFFER_BIT)


# --------------------------------------------------------------------------- the native layer

def fake():
    lib = ctypes.CDLL(FAKE)
    lib.fake_wrong.restype = ctypes.c_char_p
    lib.fake_input.argtypes = [ctypes.c_char_p, ctypes.c_float, ctypes.c_float]
    lib.fake_profile.argtypes = [ctypes.c_char_p]
    manifest = os.path.join(OUT, "fake.json")
    with open(manifest, "w") as f:
        json.dump({"file_format_version": "1.0.0", "runtime": {"library_path": "./libfake_runtime.so"}}, f)
    os.environ["XR_RUNTIME_JSON"] = manifest
    return lib


def seven(p, R=None):
    return (ctypes.c_float * 7)(*vr._seven(np.array(p, float), np.eye(3) if R is None else R))


def test_openxr():
    lib, view = fake(), window()
    check("a runtime is there", vr.available())
    lib.fake_no_headset(1)
    check("no headset: no stage", vr.start(view) is None and "isn't connected" in vr.why, vr.why)
    check("nothing's left of it", lib.fake_left() == 0)
    lib.fake_no_headset(0)
    lib.fake_no_pictures(1)
    check("no pictures: whose fault, and with which OpenGL", vr.start(view) is None and all(
        t in vr.why for t in ("xrEnumerateSwapchainImages: ", "Fake runtime", "wants OpenGL 4.3", "Mesa")), vr.why)
    print(vr.why)
    check("nothing's left of that", lib.fake_left() == 0)
    lib.fake_no_pictures(0)
    os.environ["ANDOPY_VR"] = "1"
    seen, hand = [], "/user/hand/%s/input/%s"

    def put(side, what, x, y=0.0):
        lib.fake_input((hand % (side, what)).encode(), x, y)

    def steps():
        while vr.stage(view) is None or not vr.stage(view).focused:
            yield
        s = vr.stage(view)
        check("whose it is", (s.headset.name, s.headset.runtime) == ("Fake headset", "Fake runtime"))
        check("its size and colours", s.headset.sizes[0] == (320, 352) and s.headset.srgb)
        check("its rate", s.headset.rate(80) == 72.0)
        turned = vr.turned(yaw=30, tilt=-10)
        lib.fake_head(seven((0.1, 1.5, 0.2), turned))
        lib.fake_hand(1, 1, seven((0.3, 1.1, -0.3), vr.turned(tilt=40)), seven((0.3, 1.1, -0.35), turned))
        lib.fake_hand(0, 0, seven((0, 0, 0)), seven((0, 0, 0)))
        put("right", "trigger/value", 0.8)
        put("right", "squeeze/value", 0.9)
        put("right", "thumbstick", 0.5, -0.25)
        put("right", "b/click", 1)
        put("left", "menu/click", 1)
        put("left", "x/click", 1)
        yield
        yield
        left, right = s.hands
        check("the head", near(s.head.p, (0.1, 1.5, 0.2)) and near(s.head.R, turned), s.head)
        a, b = (e.pose.p for e in s.eyes)
        check("the eyes are apart, along its right", near(b - a, turned[:, 0] * 0.064))
        check("the floor", abs(s.floor + 1.6) < 1e-5)
        hides = [s.headset.mask(e) for e in (0, 1)]
        check("what the lenses hide", [m.shape for m in hides] == [(2, 3, 2)] * 2 and near(hides[0][0], [
            (-0.6, 0.5), (-9, 0.5), (-9, 9)]) and near(hides[1][1], [(0.6, 0.5), (9, 9), (0.6, 9)]), hides)
        check("the right hand", right.here and near(right.grip.p, (0.3, 1.1, -0.3)) and near(right.aim.R, turned))
        check("the left one's away", not left.here)
        check("trigger and grip", abs(right.trigger - 0.8) < 1e-6 and {"trigger", "grip", "second"} == right.held,
              right.held)
        check("the stick", near(right.stick, (0.5, -0.25)))
        check("the left one's buttons", {"menu", "first"} == left.held, left.held)
        right.buzz(0.5, 0.05)
        got = (ctypes.c_float * 3)()
        lib.fake_buzz(got)
        check("it shakes", near(got, (1, 0.5, 0.05)), list(got))
        check("both eyes are shown", lib.fake_layers() == 1)
        img = picture(lib.fake_picture(0), 320, 352)
        check("the game's on the big screen", ((img[..., 0] > 180) & (img[..., 1] < 90)).sum() > 2000,
              img.reshape(-1, 4).mean(0))
        whole = picture(lib.fake_picture(1), 320, 352)
        s.sharp = 0.6
        for _ in range(5):
            yield
        check("less of it is drawn", (lib.fake_shown(1, 0), lib.fake_shown(1, 1)) == (192, 211) and
              s.eyes[1].width == 192, (lib.fake_shown(1, 0), lib.fake_shown(1, 1)))
        part = picture(lib.fake_picture(1), 320, 352)[352 - 211:, :192]
        at = np.ix_(((np.arange(211) + 0.5) / 0.6).astype(int), ((np.arange(192) + 0.5) / 0.6).astype(int))
        off = np.abs(whole[at] - part).max(-1) > 60
        check("the same view, in its lower left corner", off.mean() < 0.03, off.mean())
        s.sharp = 1.0
        flat = (ctypes.c_float * 6)()
        vr.settings()["layers"] = True
        yield
        yield
        lib.fake_panel(flat)
        check("the headset shows the big screen itself", lib.fake_layers() == 2 and near(flat[3:5], (3.2, 2.0)) and
              near(flat[:3], s.big.at[:3, 3] + (0, s._by, 0)), list(flat))
        img = picture(lib.fake_picture(int(flat[5])), *s.size)
        check("with the game on it", near(img[400, 600], (230, 51, 26, 255), 2), img[400, 600])
        img = picture(lib.fake_picture(1), 320, 352)
        check("seen through the eyes'", (img[..., 3] == 0).sum() > 2000 and (img[..., 0] > 180).sum() == 0)
        lib.fake_no_panel(1)
        yield
        yield
        yield
        check("a headset that won't is asked no more", lib.fake_layers() == 1 and not vr.settings()["layers"])
        lib.fake_render(0)
        yield
        yield
        check("nothing's drawn when nobody looks", lib.fake_layers() == 0)
        lib.fake_render(1)
        lib.fake_recentre()
        yield
        yield
        check("recentred", s.recentred == 1)
        for name, button in ((b"valve/index_controller", "b/click"), (b"htc/vive_controller", "menu/click"),
                             (b"microsoft/motion_controller", "menu/click")):
            check("knows it", lib.fake_profile(b"/interaction_profiles/" + name) == 1, name)
            put("right", button, 1)
            yield
            yield
            check("its second button", "second" in right.held, (name, right.held))
        lib.fake_state(4)                                # VISIBLE: something's over the game
        yield
        yield
        check("out of focus", not s.focused)
        seen.append(lib.fake_frames())
        lib.fake_state(6)                                # STOPPING, then EXITING: the player leaves
        lib.fake_state(8)
        for _ in range(4):
            yield
        check("back in the window", vr.stage(view) is None)

    try:
        play(view, steps(), lambda f: fill(f, (0.9, 0.2, 0.1)))
    finally:
        del os.environ["ANDOPY_VR"]
    check("frames were shown", seen and seen[0] > 10, seen)
    check("a real runtime wouldn't mind", not lib.fake_wrong(), lib.fake_wrong().decode())
    check("it's let go of", lib.fake_left() == 0)


def test_by_direct3d():
    """On Windows, pictures go by Direct3D where the driver can't share OpenGL's: here with Wine, if it's installed."""
    cc, wine = shutil.which("x86_64-w64-mingw32-gcc"), shutil.which("wine64") or "/usr/lib/wine/wine64"
    if not (cc and os.path.exists(wine) and shutil.which("xvfb-run")):
        print("  skipped: it takes mingw-w64, Wine and Xvfb")
        return
    exe = os.path.join(OUT, "test_dx.exe")
    subprocess.run([cc, "-O1", "-w", "-I" + CPP, os.path.join(HERE, "test_dx.c"), "-o", exe, "-ldxgi", "-ld3d11",
                    "-lopengl32", "-lgdi32"], check=True)
    env = {"HOME": OUT, "PATH": "/usr/bin:/bin", "WINEPREFIX": os.path.join(OUT, "wine"), "WINEDEBUG": "-all",
           "WINEDLLOVERRIDES": "mscoree,mshtml="}
    script = f'for way in 3 1 2 0; do "{wine}" "{exe}" $way || echo "FAIL $way"; done'
    r = subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1280x800x24", "sh", "-c", script], env=env, timeout=240,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    check("by Direct3D, each way across", r.stdout.count("fine") == 4 and "FAIL" not in r.stdout, r.stdout[-1500:])


def test_sharpness():
    """Fewer pixels when a headset's GPU can't keep up, and only if it's them that take the time."""
    def play_on(sharp, took, seconds):
        t, seen = 0.0, []
        while t < seconds:
            dt = took(sharp.now)
            seen.append(sharp.frame(dt, 1 / 72))
            t += dt
        return seen

    fine = vr.Sharpness()
    check("all of it, when it's quick", set(play_on(fine, lambda k: 1 / 72, 30)) == {1.0})
    pixels = vr.Sharpness()
    seen = play_on(pixels, lambda k: max(1.0, 1.7 * k * k) / 72, 60)
    check("as much as it can do", seen[-1] == 0.8 and seen.count(0.8) > len(seen) * 0.7, seen[-1])
    slow = vr.Sharpness()
    seen = play_on(slow, lambda k: 1.8 / 72, 60)
    check("no less, if that's no help", seen.count(1.0) > len(seen) * 0.9, seen.count(1.0) / len(seen))


def test_no_runtime():
    view = window()
    os.environ["XR_RUNTIME_JSON"] = os.path.join(OUT, "none.json")
    check("no runtime", not vr.available() and vr.start(view) is None and "no OpenXR runtime" in vr.why, vr.why)
    with open(os.path.join(OUT, "bad.json"), "w") as f:
        f.write("{}")
    os.environ["XR_RUNTIME_JSON"] = os.path.join(OUT, "bad.json")
    check("a bad description", vr.start(view) is None and "bad.json" in vr.why, vr.why)
    del os.environ["XR_RUNTIME_JSON"]
    view.master.destroy()


# --------------------------------------------------------------------------- places

def test_places():
    for yaw, tilt, roll in ((0, 0, 0), (40, -20, 10), (179, 5, 0), (90, 80, -170), (-120, 0, 95)):
        R = vr.turned(yaw, tilt, roll)
        check("a quaternion says the same", near(vr.turn_of(vr._seven((0, 0, 0), R)[3:]), R, 1e-6), (yaw, tilt, roll))
    m = vr.place((1, 2, 3), yaw=90)
    check("yaw's to the left", near(vr.Pose((0, 0, 0), m[:3, :3]).ahead, (-1, 0, 0)))
    check("tilt's up", vr.Pose((0, 0, 0), vr.turned(tilt=30)).ahead[1] > 0.49)
    check("and back", near(vr.back_from(m) @ m, np.eye(4)))
    eye = vr.Eye(0, vr.Pose((0, 0, 1)), (-1.2, 0.8, 1.0, -0.9), 100, 100)
    P = eye.projection(0.1, 50) @ eye.view
    for p, want in (((-1.2 * 2, 0, -1), -1), ((0.8 * 2, 0, -1), 1)):
        q = P @ np.array([*p, 1.0])
        check("a view's sides", abs(q[0] / q[3] - want) < 1e-6, q)
    for z, want in ((0.9, -1), (-49, 1)):
        q = P @ np.array([0, 0, z, 1.0])
        check("near and far", abs(q[2] / q[3] - want) < 1e-6, q)
    p = vr.Panel(area=(100, 50, 300, 150), at=vr.place((0, 1, -2)), wide=1.0)
    check("a panel's height", p.high((640, 400)) == 0.5)
    check("the middle", near(p.meets((0, 1, 0), (0, 0, -1), (640, 400)), (0.5, 0.5, 2)))
    check("its top left", near(p.meets((-0.4, 1.2, 0), (0, 0, -1), (640, 400)), (0.1, 0.1, 2)))
    check("not from behind, nor past its side", p.meets((0, 1, -3), (0, 0, 1), (640, 400)) is None and
          p.meets((0.6, 1, 0), (0, 0, -1), (640, 400)) is None)


# --------------------------------------------------------------------------- a pretend headset

def pretend(view, **options):
    head = vr.Pretend(size=(320, 320))
    vr.settings()["inside"] = True                       # (whatever the last test left it at)
    return vr.start(view, head, canvas=(640, 400), scale=1.0, **options), head


def ahead_of(head, side, x, y, z=-0.4):
    """Puts a hand down pointing straight ahead from there."""
    head.grip[side] = vr.Pose((x, y, z))
    head.aim[side] = vr.Pose((x, y, z))


def test_pointing_and_touching():
    view = window()
    s, head = pretend(view)
    layer = touch.layer(view)
    button = layer.button((0.0, 0.0, 0.5, 0.5), name="corner")
    log = []

    def steps():
        head.here = [False, True]
        ahead_of(head, 1, -0.8, 0.5)                     # the big screen is 3.2 m by 2, 2.4 m away
        yield
        yield
        right = s.hands[1]
        check("it points at the screen", right.on is not None and near(right.on[1:3], (0.25, 0.25), 1e-6), right.on)
        check("but doesn't press", not button.held)
        head.trigger[1] = 1.0
        yield
        yield
        check("the trigger presses", button.held)
        check("and the hand feels it", len(head.buzzed) == 1, head.buzzed)
        head.trigger[1] = 0.45
        yield
        yield
        check("half let go is still held", button.held)
        head.trigger[1] = 0.0
        yield
        yield
        check("let go", not button.held)
        ahead_of(head, 1, -0.8, 0.5, -2.2)               # up close, with a finger
        tip = 0.105 + 2.2
        yield
        yield
        check("a finger near it touches", right.touching and not button.held, (right.on, tip))
        ahead_of(head, 1, -0.8, 0.5, -2.31)
        yield
        yield
        check("a finger in it presses", button.held)
        ahead_of(head, 1, -0.8, 0.5, -2.2)
        yield
        yield
        check("and out again", not button.held)
        ahead_of(head, 1, -0.8, 0.5)                     # taken hold of, and moved half a metre to the right
        head.squeeze[1] = 1.0
        yield
        yield
        ahead_of(head, 1, -0.3, 0.5)
        yield
        yield
        check("the screen's carried", near(s.big.at[:3, 3], (0.5, 0, -2.4)), s.big.at[:3, 3])
        head.squeeze[1] = 0.0
        ahead_of(head, 1, 0.0, 0.0)
        yield
        yield
        check("and stays where it's put", near(s.big.at[:3, 3], (0.5, 0, -2.4)))
        fixed = vr.Panel(area=(0, 0, 320, 200), at=vr.place((0, 0, -1.0)), wide=1.0, head=True)
        s.panels = [fixed]
        head.head = vr.Pose((0, 0, 0), vr.turned(yaw=90))        # glasses go with the head
        head.aim[1] = vr.Pose((0, 0, 0), vr.turned(yaw=90))
        head.grip[1] = vr.Pose((0, 0, 0), vr.turned(yaw=90))
        yield
        yield
        check("a panel that goes with the head", right.on is not None and near(right.on[1:], (0.5, 0.5, 1.0)), right.on)
        log.append(True)

    play(view, steps())
    check("all of it ran", log)


def test_scene_and_panels():
    view = window()
    s, head = pretend(view, samples=1)
    eyes, sizes = [], []

    def world(eye):
        eyes.append(eye)
        g.glClearColor(0.0, 0.0, 1.0, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT)

    s.scene = world
    s.panels = [vr.Panel(area=(0, 0, 320, 400), at=vr.place((0, 0, -1)), wide=0.5),
                vr.Panel(area=(320, 0, 640, 400), at=vr.place((0, 0, -1)), wide=0.5, shown=False)]
    head.here = [False, False]

    def draw(f):
        sizes.append((f.width, f.height))
        g.glEnable(g.GL_SCISSOR_TEST)
        for x, colour in ((0, (1, 0, 0)), (320, (0, 1, 0))):
            g.glScissor(x, 0, 320, 400)
            fill(f, colour)
        g.glDisable(g.GL_SCISSOR_TEST)

    def steps():
        yield
        yield
        a, b = (picture(t.id, 320, 320) for t in head.textures)
        check("the world's behind", near(a[10, 10, :3], (0, 0, 255), 2), a[10, 10])
        check("the panel's before it", near(a[160, 170, :3], (255, 0, 0), 2), a[160, 170])
        s.panels[0].shown, s.panels[1].shown = False, True
        yield
        yield
        a, b = (picture(t.id, 320, 320) for t in head.textures)
        check("the other part of the canvas", near(a[160, 170, :3], (0, 255, 0), 2), a[160, 170])
        where = [np.nonzero(i[160, :, 1] > 128)[0].mean() for i in (a, b)]
        check("each eye has its own view of it", where[0] != where[1], where)
        head.over = True
        yield

    play(view, steps(), draw)
    check("the canvas has its size", set(sizes[:4]) == {(640, 400)}, set(sizes))
    check("each eye, once a frame", [e.index for e in eyes[:4]] == [0, 1, 0, 1])


class Table:
    """A 3D game that knows nothing of headsets: a ball and boxes on a floor, drawn in each of the ways there are."""

    def __init__(self, view, cam):
        self.view, self.cam, self.ui, self.kit = view, cam, imgui.Renderer(view, ini=None), None
        self.target, self.marks, self.sight = None, None, []

    def draw(self, f):
        if self.kit is None:
            self.kit = (scene.Mesh.sphere(0.3), scene.Mesh.cube(0.6), scene.Mesh.plane(20, 20),
                        scene.RenderTarget(32, 32))
        ball, box, floor, small = self.kit
        spare = scene.Mesh.cube(0.2)                     # made and thrown away in the same frame
        with small:                                      # a picture drawn on the way, with a camera of its own
            scene.clear((1, 1, 1, 1))
            scene.draw(box, scene.Camera((0, 0, 3), (0, 0, 0)), small, color=(1, 0, 0), lit=False)
        scene.clear((0.0, 0.0, 0.4, 1.0))
        scene.draw(floor, self.cam, f, model=scene.translate(0, -1, 0), color=(0.2, 0.2, 0.2), lit=False)
        scene.draw(ball, self.cam, f, model=scene.translate(0, 0, 0), color=(0, 1, 0), lit=False)
        scene.draw(spare, self.cam, f, model=scene.translate(-1.2, 0, 0), color=(1, 0, 1), lit=False)
        spare.delete()
        r = procgen.renderer().begin(self.cam, f, procgen.Lights(ambient=(1, 1, 1), sun=(0, 0, 0)))
        r.draw(box, scene.translate(1, 0, -1), tint=(1, 1, 0, 1))
        self.sight.append(r.sees((3.3, 0, 0), 0.1))
        r.end()
        self.marks = procgen.project(self.cam, f, (0, 0, 0))
        self.ui.new_frame(f)
        dl = imgui.get_foreground_draw_list()
        if self.marks is not None:
            x, y = self.marks
            dl.add_rect_filled((x - 8, y - 8), (x + 8, y + 8), imgui.color_u32(1, 1, 1, 1))
        self.ui.render()


def spot(img, colour, tol=6):
    """The middle of what has a colour, in pixels, or None."""
    y, x = np.nonzero(np.abs(img[:, :, :3].astype(int) - colour).max(2) <= tol)
    return (x.mean(), y.mean()) if len(x) else None


def test_any_game():
    """A game's world in both eyes, the very same as drawn for each on its own; its marks where things are."""
    view = window()
    s, head = pretend(view, samples=1)
    cam = scene.Camera((0.4, 0.5, 4.0), (0.4, 0.5, 3.0), near=0.1, far=50)
    game = Table(view, cam)
    head.here = [False, False]
    head.head = vr.Pose((0.1, 0.05, -0.1), vr.turned(yaw=8, tilt=-6))
    kept = {}

    def look(_):                                         # (between frames: both eyes are done)
        if head.textures:
            kept["now"] = [picture(t.id, 320, 320).copy() for t in head.textures]
    s.before = look

    def steps():
        for _ in range(4):
            yield
        check("it's all round", s.world.on and s.world.kind == "inside", (s.world.on, s.world.kind))
        a, b = kept["world"] = kept["now"]
        base = s.world.base
        seat = np.eye(4)
        seat[:3, :3], seat[:3, 3] = stereo._about_y(base), cam.position
        for img, eye in zip((a, b), s.eyes):             # where a ball at the world's middle ought to be
            q = eye.projection(0.1, 50) @ eye.view @ np.linalg.inv(seat) @ np.array([0, 0, 0, 1.0])
            want = (q[0] / q[3] + 1) * 160, (1 - q[1] / q[3]) * 160
            got = spot(img, (0, 255, 0))
            check("a ball's where it should be", got is not None and np.hypot(got[0] - want[0], got[1] - want[1]) < 1.5,
                  (got, want))
            mark = spot(img, (255, 255, 255), 90)
            check("and its mark is on it", mark is not None and np.hypot(mark[0] - want[0], mark[1] - want[1]) < 3.0,
                  (mark, want))
            check("the sky", near(img[3, 3, :3], (0, 0, 102), 2), img[3, 3])
            check("what was thrown away", spot(img, (255, 0, 255)) is not None)
            check("what the renderer drew", spot(img, (255, 255, 0)) is not None)
        x = [spot(i, (0, 255, 0))[0] for i in (a, b)]
        check("each eye has its own view", abs(x[0] - x[1]) > 3, x)
        check("what's off to a side is drawn", game.sight[-1])
        small = picture(game.kit[3].texture.id, 32, 32)
        check("the picture on the way is right", near(small[16, 16, :3], (255, 0, 0), 2), small[16, 16])
        s.step_in(False)
        for _ in range(3):
            yield
        check("on the big screen", not s.world.on and s._shown_panels() == [s.big])
        shot = picture(s.canvas.texture.id, 640, 400)
        check("flat, as it is", near(shot[3, 3], (0, 0, 102, 255), 2) and spot(shot, (0, 255, 0)), shot[3, 3])
        s.step_in(True)
        yield
        yield
        s.panels, s.scene = [], lambda eye: direct(eye, base)
        yield
        yield
        kept["direct"] = kept["now"]

    def direct(eye, base):
        """The same, drawn for one eye with matrices of its own."""
        seat = np.eye(4)
        seat[:3, :3], seat[:3, 3] = stereo._about_y(base), cam.position

        class Own:
            position = cam.position
            view_matrix = staticmethod(lambda: (eye.view @ np.linalg.inv(seat)).astype(np.float32))
            projection_matrix = staticmethod(lambda _: eye.projection(0.1, 50).astype(np.float32))
        f = Frame(320, 320)
        ball, box, floor, _ = game.kit
        scene.clear((0.0, 0.0, 0.4, 1.0))
        scene.draw(floor, Own, f, model=scene.translate(0, -1, 0), color=(0.2, 0.2, 0.2), lit=False)
        scene.draw(ball, Own, f, model=scene.translate(0, 0, 0), color=(0, 1, 0), lit=False)
        extra = scene.Mesh.cube(0.2)
        scene.draw(extra, Own, f, model=scene.translate(-1.2, 0, 0), color=(1, 0, 1), lit=False)
        extra.delete()
        scene.draw(box, Own, f, model=scene.translate(1, 0, -1), color=(1, 1, 0), lit=False)

    play(view, steps(), lambda f: game.draw(f) if s.scene is None else None)
    for a, b in zip(kept["world"], kept["direct"]):
        off = (np.abs(a[:, :, :3].astype(int) - b[:, :, :3]).max(2) > 8).mean()
        check("the same as drawn on its own", off < 0.004, off)          # (all but the mark)


class Frame:
    def __init__(self, w, h):
        self.width, self.height, self.aspect = w, h, w / h


def test_aim_follows_the_head():
    """On foot: the game's own look is turned to where the head is, whatever its speed, and the stick turns by steps."""
    for speed in (0.3, -0.11):
        view = window()
        s, head = pretend(view, samples=1)
        cam = scene.Camera(near=0.1, far=50)
        game = Table(view, cam)
        look = touch.layer(view).drag((0.5, 0, 1, 1))
        gamepad.layer(view).playing = True
        me = {"yaw": 70.0, "pitch": 0.0}

        def draw(f):
            dx, dy = look.take()
            me["yaw"] += dx * speed
            me["pitch"] = max(-80, min(80, me["pitch"] + dy * speed))
            y, p = math.radians(me["yaw"]), math.radians(me["pitch"])
            cam.position = np.array([0.0, 0.0, 4.0], np.float32)
            cam.target = cam.position + (math.cos(p) * math.sin(y), math.sin(p), -math.cos(p) * math.cos(y))
            game.draw(f)

        def steps():
            for _ in range(5):
                yield
            check("it's played", gamepad.layer(view).playing and s.world.on)
            start = me["yaw"]
            head.head = vr.Pose((0, 0, 0), vr.turned(yaw=-25, tilt=12))
            for _ in range(8):
                yield
            check("it turns with the head", abs(me["yaw"] - start - 25) < 0.5, (speed, me["yaw"] - start))
            check("up as well", abs(me["pitch"] - 12) < 0.5, (speed, me["pitch"]))
            head.stick[1], turned = (0.6, 0.0), []
            for _ in range(8):
                yield
                turned.append(me["yaw"])
            head.stick[1] = (0.0, 0.0)
            for _ in range(8):
                yield
            check("the stick turns it smoothly", all(0 < b - a < 8 for a, b in zip(turned[2:], turned[3:])), turned)
            start = me["yaw"] - 25
            vr.settings()["steps"] = True
            head.stick[1] = (1.0, 0.0)
            for _ in range(8):
                yield
            check("a push turns a step, once", abs(me["yaw"] - start - 25 - stereo.STEP) < 0.6, me["yaw"] - start)
            head.stick[1] = (0.0, 0.0)
            me["yaw"] += 150.0                           # a door that leads somewhere else
            for _ in range(8):
                yield
            check("a game may turn them itself", abs(me["yaw"] - start - 175 - stereo.STEP) < 1.0, me["yaw"] - start)
            vr.settings()["steps"] = False

        play(view, steps(), draw)


def test_sounds_stay_put():
    """A sound with a place, while the head turns and moves: it's heard from where it is, with two ears."""
    view = window()
    s, head = pretend(view, samples=1)
    cam = scene.Camera((0.0, 1.0, 4.0), (0.0, 1.0, 3.0), near=0.1, far=50)
    game = Table(view, cam)

    def steps(heard):
        for _ in range(4):
            yield
        v = procgen.play("coin", at=(0.0, 1.0, 1.0), camera=cam)
        check("ahead", near(v.spot[:3], (0, 0, -3), 0.05) and v.spot[4], v.spot)
        head.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(yaw=90))         # (to the left)
        yield
        yield
        check("turn left, and it's on the right", near(v.spot[:3], (3, 0, 0), 0.05), v.spot)
        head.head = vr.Pose((0.0, 0.5, -1.0), vr.turned(yaw=180))
        yield
        yield
        check("lean towards it and turn round", near(v.spot[:3], (0, -0.5, 2), 0.05), v.spot)
        loud = v.spot[3]
        s.step_in(False)
        yield
        yield
        yield
        check("on the big screen it's the game's camera", near(v.spot[:3], (0, 0, -3), 0.05) and v.spot[3] < loud and
              not v.spot[4], v.spot)
        v.on = False
        yield
        check("over with", not any(r() is v for r, _ in ears._placed))

    with hearing.listen() as heard:
        play(view, steps(heard), game.draw)


def afoot_game(view, s):
    """A game seen from the player's own eyes, 1.6 m over a floor: (the Camera, what it draws)."""
    cam = scene.Camera((0.0, 1.6, 4.0), (0.0, 1.6, 3.0), near=0.1, far=50)
    game = Table(view, cam)
    gamepad.layer(view).playing = True
    return cam, game


def test_skies_in_a_cockpit():
    """What's painted over the whole picture by the way each pixel looks (a sky, a planet) is where things that are
    really there are, in both eyes, whichever way the head's turned in its seat."""
    view = window()
    s, head = pretend(view, samples=1)
    cam = scene.Camera((0.0, 0.0, 0.0), (0.0, 0.0, -1.0), near=0.1, far=5000)
    cam.kind, kit, way = "riding", [], np.array([-0.35, 0.12, -1.0])
    way /= np.linalg.norm(way)

    def draw(f):
        if not kit:
            kit.extend((scene.Mesh.sphere(1.0), scene.Mesh([(-1, -1, 0), (3, -1, 0), (-1, 3, 0)]), scene.Shader(
                "#version 300 es\nlayout(location = 0) in vec3 position; uniform mat4 back; out vec3 v_way;"
                "void main() { vec4 p = back * vec4(position.xy, 1.0, 1.0); v_way = p.xyz / p.w;"
                "gl_Position = vec4(position.xy, 1.0, 1.0); }",
                "#version 300 es\nprecision highp float; in vec3 v_way; uniform vec3 way; out vec4 frag;"
                "void main() { frag = vec4(0.0, 0.0, dot(normalize(v_way), way) > 0.9995 ? 1.0 : 0.0, 1.0); }")))
        ball, whole, sky = kit
        V, P = cam.view_matrix().astype(float), cam.projection_matrix(f.aspect).astype(float)
        P[2, 2:] = -10.5 / 9.5, -10.0 / 9.5              # (from 0.5 to 10 m: not the camera's own)
        scene.clear((0, 0, 0, 1))
        sky.use()
        sky.set("back", np.linalg.inv(P @ V).astype(np.float32))
        sky.set("way", tuple(way))
        gl.gles.glDisable(gl.gles.GL_DEPTH_TEST)
        whole.draw()
        gl.gles.glEnable(gl.gles.GL_DEPTH_TEST)
        scene.draw(ball, cam, f, model=scene.translate(*(way * 2000)) @ scene.scale(30), color=(1, 0, 0), lit=False)

    def steps():
        for yaw, tilt in ((0, 0), (25, 0), (-20, 10), (35, -12)):
            head.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(yaw=yaw, tilt=tilt))
            for _ in range(4):
                yield
            for e in (0, 1):
                img = picture(head.textures[e].id, 320, 320)[:, :, :3].astype(int) if e else kept["left"]
                blue, red = (np.argwhere(2 * img[:, :, k] - img.sum(2) > 128) for k in (2, 0))   # (no hands)
                off = np.abs(blue.mean(0) - red.mean(0)).max() if len(blue) and len(red) else None
                check(f"at {yaw}, {tilt} the sky's where it should be for eye {e}", off is not None and off < 1.5, off)

    kept = {}

    def before(_):                                       # (between frames: both eyes are done)
        if head.textures:
            kept["left"] = picture(head.textures[0].id, 320, 320)[:, :, :3].astype(int)
    s.before = before
    play(view, steps(), draw)


def wait(seconds):
    """Frames, for so long (by the clock: what glides does so by the time a frame took)."""
    t = time.perf_counter()
    while time.perf_counter() - t < seconds:
        yield


def till(when, most=20.0):
    """Frames, until it's so: for what glides there, however long a frame takes."""
    t = time.perf_counter()
    while not when() and time.perf_counter() - t < most:
        yield


def test_crouching():
    """Standing up: down is down, for the game's rules too; the stick has nothing to do with it."""
    view = window()
    s, head = pretend(view, samples=1)
    cam, game = afoot_game(view, s)
    sees = {}

    def draw(f):
        game.draw(f)
        sees["eye"] = np.linalg.inv(cam.view_matrix())[:3, 3]

    def steps():
        for _ in range(4):
            yield
        check("up", posture.low(view) == 0 and not posture.crouched(view) and posture.quiet(view) == 1.0)
        floor = s.floor
        head.head = vr.Pose((0.1, -0.5, -0.2))
        head.stick[0] = (0.0, 1.0)
        yield
        yield
        check("crouched", abs(posture.low(view) - 0.5) < 1e-3 and posture.crouched(view) and posture.quiet(view) < 1)
        check("the head's there", near(posture.head(view), (0.1, -0.5, -0.2)), posture.head(view))
        check("and the view", near(sees["eye"], (0.1, 1.1, 3.8), 1e-3), sees["eye"])
        check("it walks slowly", abs(s._pad().stick("l")[1] + 0.5) < 0.01, s._pad().stick("l"))
        head.stick[0] = (0.0, 0.4)
        yield
        full = gamepad.State({"ly": -0.4}).stick("l")[1]
        check("a stick that's pushed a little isn't lost", abs(s._pad().stick("l")[1] - full / 2) < 0.01
              and full < -0.2, (s._pad().stick("l"), full))
        head.stick[0] = (0.0, 1.0)
        yield
        head.stick[0] = (0.0, 0.0)
        head.stick[1] = (0.0, -1.0)
        for _ in range(12):
            yield
        check("the stick doesn't matter", abs(posture.low(view) - 0.5) < 1e-3 and s.floor == floor)
        head.head = vr.Pose((0.0, -0.25, 0.0))
        yield
        check("not all the way up", posture.crouched(view))
        head.head = vr.Pose((0.0, -0.1, 0.0))
        yield
        check("up again", not posture.crouched(view))
        for _ in till(lambda: near(s.head.p[1], -0.9, 0.01)):
            posture.hold(view, 0.9)
            yield
        check("a low roof", near(s.head.p[1], -0.9, 0.01) and abs(posture.low(view) - 0.9) < 0.01, s.head.p)
        yield from till(lambda: near(s.head.p[1], -0.1, 0.01))
        check("and out from under it", near(s.head.p[1], -0.1, 0.01), s.head.p)
        s.posture.measure()
        yield from till(lambda: near(s.head.p[1], 0.0, 1e-3))
        check("that's how high I am", near(s.head.p[1], 0.0, 1e-3) and posture.low(view) == 0.0, s.head.p)

    play(view, steps(), draw)


def test_own_body():
    """Look down, and there you are: a chest, arms to the hands, legs that walk and bend. Not from outside, though."""
    view = window()
    s, head = pretend(view, samples=1)
    cam, game = afoot_game(view, s)
    down, kept, moves = vr.turned(tilt=-62), {}, [0.0, 0.0]
    shots = os.environ.get("ANDOPY_TEST_SHOTS")

    def look(_):
        if head.textures:
            kept["now"] = picture(head.textures[0].id, *head.sizes[0]).copy()
    s.before = look

    def draw(f):
        cam.position = cam.position + (moves[0], 0.0, moves[1])
        cam.target = cam.position + (0.0, 0.0, -1.0)
        game.draw(f)

    def frames(name, n=12):
        for _ in range(n):
            yield
        if shots:
            from PIL import Image
            os.makedirs(shots, exist_ok=True)
            Image.fromarray(kept["now"][:, :, :3].astype(np.uint8)).save(os.path.join(shots, f"body-{name}.png"))

    def joint(name):
        b = s.body
        return (b.matrix @ (*b.who.joint(b.pose, name), 1.0))[:3]

    def steps():
        b = s.body
        vr.settings()["body"] = True
        ahead_of(head, 0, -0.18, -0.45, -0.35)
        ahead_of(head, 1, 0.18, -0.45, -0.35)
        for _ in range(2000):
            yield
            if b.shown:
                break
            time.sleep(0.01)
        check("it's there", b.shown and b.who is not None, b._look)
        yield from frames("ahead")
        check("under the eyes", near(joint("neck")[[0, 2]], (0.0, 0.09), 0.05), joint("neck"))
        check("on its feet", abs(joint("foot.l")[1] + 1.6) < 0.15 and abs(joint("foot.r")[1] + 1.6) < 0.15,
              (joint("foot.l"), joint("foot.r")))
        check("left is left", joint("foot.l")[0] < joint("foot.r")[0] and joint("arm.l")[0] < joint("arm.r")[0])
        for i, side in enumerate("lr"):
            check("an arm goes to its hand", np.linalg.norm(joint("hand." + side) - head.grip[i].p) < 0.13,
                  (joint("hand." + side), head.grip[i].p))
        plain = kept["now"]
        head.head = vr.Pose((0.0, -0.05, -0.08), down)
        yield from frames("down", 30)
        check("and still under them", np.linalg.norm(joint("neck")[[0, 2]] - s.head.p[[0, 2]]) < 0.25, joint("neck"))
        seen = kept["now"]
        vr.settings()["body"] = False
        yield from frames("off", 3)
        check("only hands, if they'd rather", not b.shown)
        much = (np.abs(seen - kept["now"])[:, :, :3].max(2) > 12).mean()
        check("it's in the picture", much > 0.12, much)
        vr.settings()["body"] = True
        head.head = vr.Pose((0.0, -0.6, -0.1), vr.turned(tilt=-45))
        yield from frames("crouched", 30)
        check("knees bend", joint("shin.l")[2] < joint("foot.l")[2] - 0.15 and joint("hips")[1] < -1.05,
              (joint("shin.l"), joint("foot.l"), joint("hips")))
        check("feet stay on the floor", abs(joint("foot.l")[1] + 1.6) < 0.15, joint("foot.l"))
        head.head = vr.Pose((0.0, -0.05, -0.08), down)
        yield from frames("up", 30)
        moves[1], feet = -0.02, []
        for i in range(120):
            yield
            feet.append((joint("foot.l")[2], joint("foot.r")[2]))
            if shots and i in (100, 110):
                yield from frames(f"walk{i}", 1)
        feet = np.array(feet[30:])
        check("the legs walk", np.ptp(feet[:, 0]) > 0.15 and np.corrcoef(feet.T)[0, 1] < -0.5,
              (np.ptp(feet, axis=0), np.corrcoef(feet.T)[0, 1], b.pace))
        moves[1] = 0.0
        head.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(yaw=120))
        yield from frames("turned", 60)
        check("it turns after the head", 60 < math.degrees(b.yaw) < 115, math.degrees(b.yaw))
        real = b.step                                    # (at a headset's own pace, not this computer's)
        b.step = lambda dt: real(1 / 60)
        head.head = vr.Pose((0.22, -0.05, 0.0))
        yield from frames("back", 80)
        head.head = vr.Pose((0.0, 0.0, 0.0))
        yield from frames("middle", 80)
        here = joint("foot.l")
        for i in range(40):                              # (two thirds of a second: as long as that takes somebody)
            head.head = vr.Pose((0.2 * (i + 1) / 40, -0.001 * (i + 1), 0.0))
            yield
        yield from frames("leant", 20)
        check("leaning's no step", np.linalg.norm(joint("foot.l") - here) < 0.12, (joint("foot.l"), here))
        check("but the neck goes along", abs(joint("neck")[0] - 0.2) < 0.07, joint("neck"))
        head.head = vr.Pose((0.0, 0.0, 0.0))
        yield from frames("again", 80)
        yield from frames("steady", 40)
        here, went = [joint("foot." + q) for q in "lr"], None
        gone, paces = 0.0, []
        for _ in range(60):                              # a real step or two, a metre a second by the body's own clock
            was = b.time
            head.head = vr.Pose((0.0, 0.0, -gone))
            yield
            gone += min(0.05, b.time - was)
            paces.append(b.pace)
            if went is None and max(np.linalg.norm(joint("foot." + q) - p) for q, p in zip("lr", here)) > 0.06:
                went = gone
        check("real steps: the feet go soon", went is not None and went < 0.24, went)
        check("real steps: and keep up", 0.75 < np.mean(paces[-15:]) < 1.25, paces[-15:])
        yield from frames("stopped", 60)
        check("real steps: and stop", b.pace < 0.2, b.pace)
        b.step = real
        s.dress("skin", (0.5, 0.3, 0.2), (0.7, 0.1, 0.1))
        for _ in range(2000):
            yield
            if b._look[-1] is not None:
                break
            time.sleep(0.01)
        head.head = vr.Pose((0.0, -0.05, -0.08), down)
        yield from frames("dressed", 40)
        check("the game's sleeves", b._look[-1] == (0.7, 0.1, 0.1) and b.shown, b._look)
        cam.body = False
        yield
        yield
        check("a game may have its own", not b.shown)
        cam.body, cam.kind = None, "outside"
        yield
        yield
        check("nor from outside", not b.shown)
        check("a plain picture", plain is not None)

    play(view, steps(), draw)


def test_seated():
    """From a chair: the eyes are as high as a standing player's; the stick crouches, till it's pulled again."""
    view = window()
    vr.settings()["seated"] = True
    try:
        s, head = pretend(view, samples=1)
        head.head = vr.Pose((0.0, -0.4, 0.0))
        cam, game = afoot_game(view, s)

        def pull(y):
            head.stick[1] = (0.0, y)
            yield
            head.stick[1] = (0.0, 0.0)
            yield from wait(0.5)

        def steps():
            for _ in range(3):                           # (the first may take seconds: the game's art's made)
                yield
            yield from wait(1.0)
            hand = s.hands[1].grip.p[1]
            check("a standing player's height", near(s.head.p[1], 0.0, 1e-3), s.head.p)
            check("the floor and the hands with it", near(s.floor, -0.85, 1e-3) and near(hand, 0.05, 1e-3),
                  (s.floor, hand))
            check("a chair is no crouch", posture.low(view) == 0.0)
            head.head = vr.Pose((0.2, -0.75, 0.0))
            yield
            yield
            check("nor is leaning down", posture.low(view) == 0.0 and near(s.head.p[1], -0.35, 0.01), s.head.p)
            head.head = vr.Pose((0.0, -0.4, 0.0))
            yield
            yield from pull(-1.0)
            check("down", posture.crouched(view) and near(s.head.p[1], -posture.CROUCH, 0.01), s.head.p)
            check("the hands too, and that's no blow", near(s.hands[1].grip.p[1], hand - posture.CROUCH, 0.01) and
                  np.linalg.norm(s.hands[1].speed) < 0.2, s.hands[1].grip.p)
            for _ in range(20):
                yield
            check("it stays", posture.crouched(view))
            yield from pull(-1.0)
            check("again, and up", not posture.crouched(view) and near(s.head.p[1], 0.0, 0.01), s.head.p)
            yield from pull(-1.0)
            yield from pull(1.0)
            check("or push it up", not posture.crouched(view))
            head.stick[1] = (0.9, -0.5)
            for _ in range(4):
                yield
            check("turning isn't crouching", not s.posture.down)
            head.stick[1] = (0.0, 0.0)
            yield from pull(-1.0)
            cam.rides = True                             # (into a cockpit)
            yield from wait(0.6)
            check("nobody crouches at the wheel", posture.low(view) == 0.0 and near(s.head.p[1], 0.0, 0.01), s.head.p)
            vr.settings()["seated"] = False
            head.head = vr.Pose()
            yield from wait(0.5)
            check("standing up again", near(s.head.p[1], 0.0, 1e-3) and near(s.floor, -1.25), (s.head.p, s.floor))

        play(view, steps(), game.draw)
    finally:
        vr.settings().pop("seated", None)


def test_head_in_a_wall():
    view = window()
    s, head = pretend(view, samples=1)
    cam, game = afoot_game(view, s)
    world = physics.World(view=view)
    world.fixed(physics.Box((0.5, 3.0, 2.0)), (0.8, 1.5, 4.0))

    def lean(x):
        head.head = vr.Pose((x, -0.1, 0.0))
        t = time.perf_counter()
        while time.perf_counter() - t < 0.7:
            s.posture.walls(world, cam.position, s.world.origin[:3, :3], physics.THINGS)
            yield

    def steps():
        for _ in range(3):
            yield
        yield from lean(0.3)
        check("beside it", s.posture.dark < 0.01, s.posture.dark)
        yield from lean(0.5)
        check("close to it", 0.2 < s.posture.dark < 0.7, s.posture.dark)
        light = picture(head.textures[1].id, 320, 320)[..., :3].max()
        yield from lean(0.8)
        dark = picture(head.textures[1].id, 320, 320)[40:-40, 40:-40, :3]
        check("in it, it's dark", s.posture.dark > 0.98 and light > 60 and np.median(dark) < 6,
              (s.posture.dark, light, np.median(dark)))
        yield from wait(0.6)
        check("and it's over when nobody says so", s.posture.dark < 0.02, s.posture.dark)

    play(view, steps(), game.draw)
    world.close()


def test_from_afar():
    """Point, squeeze, and it's in the hand; doors go as the hand does; and who may, alone and with others."""
    from andopy_gui import afar, net
    from andopy_gui.leaves import Leaves
    view = window()
    s, head = pretend(view, samples=1)
    cam, game = afoot_game(view, s)
    world = physics.World(view=view)
    world.fixed(physics.Box((40.0, 0.2, 40.0)), (0, -0.1, 0))
    seat, leaves, touched = [np.eye(4)], Leaves(world), [False]
    vr.settings().pop("afar", None)

    def put(p, at):
        """The right hand at a place from the seat, that points at one in the world."""
        q = (np.linalg.inv(s.world.origin) @ (*at, 1.0))[:3]
        z = np.asarray(p, float) - q
        z /= np.linalg.norm(z)
        x = np.cross((0.0, 1.0, 0.0), z)
        x /= np.linalg.norm(x)
        head.grip[1] = head.aim[1] = vr.Pose(p, np.stack([x, np.cross(z, x), z], 1))

    def draw(f):
        dt = min(f.dt, 0.05)
        leaves.step(dt)
        world.step(dt)
        leaves.after()
        game.draw(f)

    def steps():
        for _ in range(4):
            yield
        o = s.world.origin
        seat[0] = o.copy()
        there = lambda x, y, z: (o @ (x, y, z, 1.0))[:3]  # noqa: E731
        ball = world.free(physics.Ball(0.06), there(0.2, -0.3, -3.0), 0.3, weight=0.0)
        put((0.2, -0.3, -0.4), ball.p)
        yield
        yield
        side = world.hands[1]
        head.squeeze[1] = 1.0
        yield from wait(0.3)
        check("afar: not where a game doesn't have it", side.held is None and side.far is None)
        head.squeeze[1] = 0.0
        yield
        world.afar = 5.0
        yield
        yield
        check("afar: alone, it's off till it's asked for", side.far is None and afar.allowed(5.0) == 0)
        vr.keep(afar={afar.game(): True})
        yield
        yield
        check("afar: it's pointed at", side.far is not None and side.far[0] is ball, side.far)
        shot("afar")
        head.squeeze[1] = 1.0
        yield
        yield
        way = float(np.linalg.norm(ball.p - there(0.2, -0.3, -0.4)))
        check("afar: it's on its way", side.held is ball and 0.3 < way < 2.7, way)
        yield from wait(0.9)
        way = float(np.linalg.norm(ball.p - there(0.2, -0.3, -0.4)))
        check("afar: it's in the hand", side.held is ball and way < 0.12 and s.hands[1].at is not None, way)
        head.squeeze[1] = 0.0
        yield
        yield
        check("afar: it isn't thrown by having come", side.held is None and np.linalg.norm(ball.speed) < 0.5,
              ball.speed)
        ball.put(there(0.2, -0.3, -3.0))
        wall = world.fixed(physics.Box((2.0, 2.0, 0.1)), there(0.2, -0.3, -1.8))
        yield
        yield
        check("afar: not through a wall", side.far is None, side.far)
        wall.remove()
        ball.remove()
        # a door, two and a half metres off: it opens as the hand is drawn back
        base = np.eye(4)
        base[:3, :3], base[:3, 3] = o[:3, :3], there(-0.2, -0.6, -2.5)
        door = leaves.add([physics.Box((0.8, 1.6, 0.05), (0.4, 0.4, 0.0))], base, "door", (0, 1, 0), (0.0, -1.5))
        put((0.2, -0.3, -0.5), there(0.3, -0.2, -2.5))
        yield
        yield
        check("afar: a door", side.far is not None and side.far[0] is door, side.far)
        head.squeeze[1] = 1.0
        yield
        yield
        for k in range(20):
            head.grip[1] = vr.Pose((0.2, -0.3, -0.5 + 0.25 * k / 19), head.grip[1].R)
            head.aim[1] = head.grip[1]
            yield
        yield from wait(0.2)
        check("afar: it opens from here", door.hold[1] is not None and door.share > 0.35, (door.share, door.hold))
        head.squeeze[1] = 0.0
        yield
        yield
        check("afar: and it's let go of", door.hold[1] is None and side.rig is None)
        # with others: the host has it, and says whether guests do
        vr.keep(afar={})
        host = net.host("afar/1", "Ann", seats=2, find=False)
        for _ in range(300):
            if host.state == "open":
                break
            yield
        check("afar: whoever hosts has it", net.current() is host and afar.allowed(5.0) == 5.0, host)
        guest = net.join("afar/1", "Ben", f"127.0.0.1:{host.addresses[0].rsplit(':', 1)[1]}"
                         if ":" in host.addresses[0] else "127.0.0.1")
        yield from wait(1.5)
        check("afar: a guest hasn't", net.current() is guest and afar.allowed(5.0) == 0, (guest, guest.why))
        host.let("afar", True)
        yield from wait(2.5)
        check("afar: till the host says so", afar.allowed(5.0) == 5.0 and guest.lets == {"afar": True}, guest.lets)
        guest.close()
        host.close()
        check("afar: and alone again", net.current() is None and afar.allowed(5.0) == 0)
        touched[0] = True

    def shot(name):
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            Image.fromarray(picture(head.textures[1].id, 320, 320)[..., :3].astype(np.uint8)).save(
                os.path.join(os.environ["ANDOPY_SHOTS"], name + ".png"))

    play(view, steps(), draw)
    check("afar: all of it", touched[0])
    world.close()
    vr.settings().pop("afar", None)


def test_hands_on_people():
    """andopy_gui.handson: a touch, a hold, a pull that slips, a throw, and whoever may only be touched."""
    import types
    from andopy_gui import handson

    class Hand:
        here, busy, keeps, on, shape = True, False, False, None, "open"

        def __init__(self, side):
            self.side, self.grip, self.aim = side, vr.Pose((side * 9.0 - 9.0, 0.0, 0.0), np.eye(3)), vr.Pose()
            self.held, self.pressed = set(), set()

        def buzz(self, *a):
            pass
    stage = types.SimpleNamespace(hands=[Hand(0), Hand(1)])
    h, W, hands = stage.hands[1], np.eye(4), handson.Hands()
    W[:3, 3] = (10.0, 1.6, 0.0)                          # (where the seat is)
    ann, kid = types.SimpleNamespace(), types.SimpleNamespace()
    foot = [np.array((10.0, 0.0, -0.6))]

    def step(p, grip=None, skip=()):
        h.grip = vr.Pose(np.asarray(p, float) - W[:3, 3], np.eye(3))
        h.pressed, h.busy, h.keeps = ({"grip"} if grip else set()) - h.held, h.keeps, False
        h.held = set() if grip is False else h.held | h.pressed
        some = [handson.Being(ann, foot[0], foot[0] + (0, 0.2, 0), foot[0] + (0, 1.6, 0), 0.2),
                handson.Being(kid, (12.0, 0, 0), (12.0, 0.2, 0), (12.0, 0.9, 0), 0.2, grab=False)]
        return [(e.kind, e.who) for e in hands.step(stage, W, some, 1 / 72, skip)]
    check("hands on: out of reach", step((10, 1.2, 0)) == [])
    check("hands on: a hand that's busy", step((10, 1.2, -0.38), skip=(1, )) == [])
    check("hands on: touched, once", step((10, 1.2, -0.38)) == [("touch", ann)] and step((10, 1.2, -0.39)) == [])
    check("hands on: held", step((10, 1.2, -0.38), True) == [("take", ann)] and h.keeps and hands.holds(ann))
    step((10.2, 1.2, -0.38))
    check("hands on: where the hand would have them", np.allclose(hands.foot(1), (10.2, 0, -0.6)), hands.foot(1))
    at = hands.at(1, stage, W)
    check("hands on: it's seen on them", np.allclose(at[:3, 3], (0, -0.4, -0.38)), at)
    check("hands on: it slips off", step((10.9, 1.2, -0.38)) == [("let", ann)] and not hands.holds(ann))
    step((10, 1.2, 0), False)
    step((10, 1.2, -0.38))
    step((10, 1.2, -0.38), True)
    for k in range(1, 7):
        foot[0] = foot[0] + (0.05, 0, 0)
        step((10 + 0.05 * k, 1.2, -0.38))
    h.held = set()
    some = hands.step(stage, W, [handson.Being(ann, foot[0], foot[0], foot[0] + (0, 1, 0), 0.2)], 1 / 72)
    check("hands on: let go of, as fast as the hand goes", some[0].kind == "let" and 2.0 < some[0].speed[0] < 4.0, some)
    h.keeps = False
    step((10, 1.2, 0), False)
    check("hands on: somebody small is only touched", step((12, 0.8, 0.22), True) == [("touch", kid)] and
          hands.held == [None, None])
    vr.settings().pop("people", None)
    check("hands on: off till it's asked for", not handson.allowed())
    handson.afar.starts = True
    check("hands on: and where only taking from afar isn't", not handson.allowed() and handson.afar.allowed(1.0) == 1.0)
    handson.afar.starts = False
    vr.keep(people={handson.afar.game(): True})
    check("hands on: and not where a game doesn't have it", handson.allowed() and not handson.allowed(False))
    vr.settings().pop("people", None)


def test_kinds_of_camera():
    view = window()
    s, head = pretend(view, samples=1)
    cam = scene.Camera((0, 20, 20), (0, 0, 0), near=1, far=200)
    game = Table(view, cam)

    def steps():
        yield
        yield
        yield
        check("from afar, a model on a table", s.world.kind == "outside" and 5 < s.world.scale < 6, s.world.scale)
        up = s.world.view(cam, scene.look_at(cam.position, cam.target))[:3, :3].T[:, 1]
        check("leaning by what's left of its slope", abs(math.degrees(math.acos(up[1])) - 20) < 1, up)
        cam.up = np.array([0.3, 1, 0], np.float32)
        yield
        yield
        check("one that banks carries the head", s.world.kind == "riding" and s.world.scale == 1)
        cam.up, cam.kind = np.array([0, 1, 0], np.float32), "inside"
        yield
        yield
        check("or as the game says", s.world.kind == "inside")

    play(view, steps(), game.draw)


def test_marks_and_glass():
    """The words are low and go along with the head, but stay on a cockpit's glass; marks are over their things
    wherever those are seen, on the words' part of the view or not."""
    view = window()
    s, head = pretend(view, samples=1)
    cam = scene.Camera((0, 0, 4), (0, 0, 0), near=0.1, far=50)
    cam.kind, game = "inside", Table(view, cam)
    head.here = [False, False]
    aside = lambda x, y: cam.position + (4 * math.tan(math.radians(x)), 4 * math.tan(math.radians(y)), -4)

    kept = {}

    def look(_):                                         # (between frames: both eyes are done)
        if head.textures:
            kept["now"] = [picture(t.id, 320, 320).copy() for t in head.textures]
    s.before = look

    def over(what):
        """Whether the ball in the middle of the game's world has its mark on it, in both eyes."""
        for img in kept["now"]:
            ball, mark = spot(img, (0, 255, 0)), spot(img, (255, 255, 255), 90)
            check(what, ball is not None and mark is not None and math.dist(ball, mark) < 5, (ball, mark))

    def steps():
        for _ in range(4):
            yield
        at = s.glasses.at
        mid = np.linalg.inv(head.head.matrix) @ at.matrix if hasattr(at, "matrix") else np.asarray(at)
        check("the words are low", mid[1, 3] < -0.1 * abs(mid[2, 3]), mid)
        over("a mark's on what's straight ahead")
        for x, y in ((38, 0), (-38, 0), (0, 34)):        # (the glasses end before that)
            cam.target = aside(-x, -y)
            yield
            yield
            yield
            over(f"and on what's {x}, {y} aside")
        cam.kind, cam.target = "riding", aside(0, 0)
        head.head = vr.Pose()
        for _ in range(3):
            yield
        there, lens = np.array(world_of(s.glasses)), cam.projection_matrix(1.6).copy()
        for turn in (-30, 30):
            head.head = vr.Pose((0, 0, 0), vr.turned(yaw=turn))
            for _ in range(3):
                yield
            check("the glass stays when the head turns", np.allclose(there, world_of(s.glasses), atol=1e-4))
            check("so does the game's own view", np.allclose(lens, cam.projection_matrix(1.6), atol=1e-5))
            over("the mark's still on it")

    def world_of(panel):
        at = np.asarray(getattr(panel.at, "matrix", panel.at), float)
        return s.head.matrix @ at if panel.head else at

    play(view, steps(), game.draw)


def test_what_is_seen():
    """What neither eye sees isn't drawn, nor what the lenses hide."""
    from andopy_gui import stereo
    view = window()
    vr.Pretend.hidden = None
    s, head = pretend(view, samples=1)
    cam, got = scene.Camera(near=0.1, far=50), {}
    cam.position, cam.target = np.array([0.0, 0.0, 4.0]), np.zeros(3)
    game = Table(view, cam)
    rng, wall = np.random.default_rng(3), []

    def draw(f):
        game.draw(f)
        wall.append(scene.Mesh.cube(80)) if not wall else None
        scene.draw(wall[0], cam, f, model=scene.translate(0, 0, -70), color=(0.9, 0.5, 0.1), lit=False)
        if got.get("ask"):
            lens, looks = cam.projection_matrix(f.aspect), np.asarray(cam.view_matrix(), float)
            wide = stereo.wide(np.asarray(lens)) @ looks
            p = rng.uniform(-1, 1, (4000, 3)) * rng.choice((0.4, 3, 40), (4000, 1)) + (0, 0, 4)
            far = np.linalg.norm(p, axis=1) > 5
            p = np.concatenate([p, np.ones((4000, 1))], 1)

            def inside(m, spare=0.0):
                q = p @ m.T
                return (np.abs(q[:, :2]) <= q[:, 3:] * (1 + spare)).all(1) & (q[:, 3] > 0) & \
                    (np.abs(q[:, 2]) <= q[:, 3])
            both = np.zeros(4000, bool)
            for e in s.eyes:
                both |= inside(e.projection(0.12, 45) @ s.world._through(e) @ looks)
            got["seen"] = both.sum(), (both & ~inside(wide)).sum(), (inside(wide) & far).sum()
            old = np.array(lens, float)
            old[0, 0] = old[1, 1] = 1 / math.tan(math.radians(stereo.WIDE / 2))
            got["old"] = (inside(old @ looks) & far).sum()
            got["ask"] = False

    def look(e):
        t = picture(head.textures[e].id, 320, 320)[:, :, :3].astype(int)
        return t[:24, :24].mean((0, 1)), t[:24, -24:].mean((0, 1)), t[100:220, 100:220].copy()

    def steps():
        for turn, cam.kind in ((0, "inside"), (35, "inside"), (-50, "riding"), (50, "riding")):
            head.head = vr.Pose((0.1, 0.05, 0.0), vr.turned(yaw=turn, tilt=-turn / 3))
            yield
            yield
            got["ask"] = True
            yield
            check("both eyes' views are in the one that's asked", got["seen"][0] > 200 and got["seen"][1] == 0, got)
            check("and little else", got["seen"][2] < got["old"] * 0.8 or cam.kind == "riding", got)
        cam.kind = "inside"
        head.head = vr.Pose()
        for _ in range(3):
            yield
        got["bare"], ops = look(1), len(s.world._ops)
        corner = lambda d: np.array([[(d * 0.5, 0.5), (d * 9, 0.5), (d * 9, 9)],
                                     [(d * 0.5, 0.5), (d * 9, 9), (d * 0.5, 9)]])
        head.hidden, head.masks = [corner(-1), corner(1)], 2
        for _ in range(3):
            yield
        got["masked"] = look(1)
        check("the mask isn't one of the game's own calls", len(s.world._ops) == ops, (ops, len(s.world._ops)))

    play(view, steps(), draw)
    a, b = got["bare"], got["masked"]
    check("the middle's as it was", np.abs(a[2] - b[2]).max() <= 2, np.abs(a[2] - b[2]).max())
    check("so is the corner that's seen", np.abs(a[0] - b[0]).max() < 2, (a[0], b[0]))
    check("nothing's drawn in the one that isn't", np.abs(a[1] - b[1]).max() > 5, (a[1], b[1]))


def test_edges():
    """For who likes it: what's far aside goes dark while a stick moves the player."""
    view = window()
    s, head = pretend(view, samples=1)
    pads, cam, got = gamepad.layer(view), scene.Camera(near=0.1, far=50), {}
    cam.position, cam.target = np.zeros(3), np.array([0.0, 0.0, -1.0])
    game = Table(view, cam)

    def draw(f):
        pads.playing = True
        game.draw(f)

    def look():
        t = picture(head.textures[1].id, 320, 320)[:, :, :3]     # (the left one is being drawn)
        return [round(float(a.mean()), 1) for a in (t[150:170, 150:170], t[:24, :24])]

    def steps():
        for _ in range(4):
            yield
        got["still"] = look()
        kept = dict(vr.settings())
        try:
            for on in (False, True):
                vr.settings()["edges"] = on
                head.stick[0] = (0.0, 1.0)
                t = s.time
                while s.time - t < 1.2:
                    yield
                got[on] = s._going, look()
            head.stick[0] = (0.0, 0.0)
            t = s.time
            while s.time - t < 2.0:
                yield
            got["then"] = s._going
        finally:
            vr.settings().clear()
            vr.settings().update(kept)

    play(view, steps(), draw)
    check("not unless it's asked for", got[False][0] == 0, got)
    check("walking, the corners go dark and the middle doesn't", got[True][0] > 0.8 and got[True][1][1] < 3 and
          got[True][1][0] > 20 and got["still"][1] > 20, got)
    check("and it goes when they stand still", got["then"] < 0.05, got)


def test_menus_in_the_world():
    view = window()
    s, head = pretend(view, samples=1)
    game = Table(view, scene.Camera((0, 0, 4), (0, 0, 3)))
    pads = gamepad.layer(view)

    def steps():
        pads.playing = True
        for _ in range(3):
            yield
        check("in play, glasses, with marks behind", s._shown_panels() == [s.marks, s.glasses])
        head.head = vr.Pose((0, 0, 0), vr.turned(yaw=60, tilt=30))
        pads.playing = False
        for _ in range(3):
            yield
        check("a menu's before you, upright", s._shown_panels() == [s.menu] and s.menu.at[0, 3] < -1.4 and
              near(s.menu.at[:3, 1], (0, 1, 0)), s.menu.at)
        head.buttons[0], head.buttons[1] = {"menu"}, {"second"}
        yield
        yield
        head.buttons[0], head.buttons[1] = set(), set()
        yield
        yield
        check("Menu and B: out of it", not s.world.want and not s.world.on)

    play(view, steps(), game.draw)


def test_as_a_gamepad():
    """Every button and stick, in a game that knows gamepads."""
    view = window()
    s, head = pretend(view)
    pads, done = gamepad.layer(view), []
    pads.bind({"rt": ("space", "Fire"), "x": ("f", "Use"), "start": ("Escape", "Menu")})

    def steps():
        pads.playing = True
        ahead_of(head, 0, -0.3, 0.0)                     # (both pointing at the big screen all the while)
        ahead_of(head, 1, 0.3, 0.0)
        yield
        yield
        for side, what, name in ((0, "first", "x"), (0, "second", "y"), (0, "stick", "ls"), (1, "first", "a"),
                                 (1, "second", "b"), (1, "stick", "rs")):
            head.buttons[side].add(what)
            yield
            yield
            check(f"{name} is down", pads.held == {name}, pads.held)
            head.buttons[side].clear()
        for side, name in ((0, "l"), (1, "r")):
            head.trigger[side] = 1.0
            yield
            yield
            check("a trigger", pads.held == {name + "t"} and pads.state.axes[name + "t"] == 1.0, pads.held)
            check("isn't a finger on the screen", s._down is None)
            head.trigger[side], head.squeeze[side] = 0.0, 1.0
            yield
            yield
            check("a grip", pads.held == {name + "b"}, pads.held)
            check("doesn't carry the screen off", s.big.carried is None)
            head.squeeze[side] = 0.0
            head.stick[side] = (0.5, 1.0)                # (up on a stick is below 0 on a gamepad)
            yield
            yield
            x, y = pads.state.axes[name + "x"], pads.state.axes[name + "y"]
            check("a stick", (x, y) == (0.5, -1.0), (x, y))
            head.stick[side] = (0.0, 0.0)
        check("what the buttons are called", pads.prompt("f", "F") == "X" and pads.prompt("space", "Space") ==
              "Right trigger" and ("Menu", "Menu") in pads.help(), pads.help())
        # the menu button, by itself and held
        head.buttons[0] = {"menu"}
        for _ in range(3):
            yield
            check("Start waits till it's let go", "start" not in pads.held, pads.held)
        head.buttons[0] = set()
        got = set()
        for _ in range(3):
            yield
            got |= pads.held
        check("Start", got == {"start"}, got)
        for _ in range(400):
            yield
            if not pads.held:
                break
        check("and it's over", not pads.held)
        head.buttons[0] = {"menu"}
        for stick, name in (((-1, 0), "left"), ((1, 0), "right"), ((0, 1), "up"), ((0, -1), "down")):
            head.stick[1] = stick
            yield
            yield
            check("the d-pad", pads.held == {name} and pads.state.axes["rx"] == pads.state.axes["ry"] == 0, pads.held)
        head.stick[1], head.buttons[1] = (0.0, 0.0), {"first"}
        yield
        yield
        check("Select", pads.held == {"select"}, pads.held)
        head.buttons[0], head.buttons[1] = set(), set()
        for _ in range(4):
            yield
            check("no Start after that", "start" not in pads.held)
        s.hands[1].busy = False
        s.before = lambda st: setattr(st.hands[1], "busy", True)       # a hand that holds something of the game's
        head.trigger[1] = 1.0
        yield
        yield
        check("a busy hand's trigger isn't the gamepad's", not pads.held, pads.held)
        head.trigger[1], head.squeeze[1] = 0.0, 1.0
        head.stick[1], head.buttons[1] = (0.5, 1.0), {"first"}
        yield
        yield
        ax = pads.state.axes
        check("but you can turn with it, and jump", pads.held == {"a"} and (ax["rx"], ax["ry"]) == (0.5, -1.0),
              (pads.held, ax))
        s.before = lambda st: setattr(st.hands[1], "steers", True)     # (what it holds goes by the stick)
        yield
        yield
        check("unless those are for what it holds", not pads.held and pads.state.axes["rx"] == 0, pads.held)
        s.before = None
        head.stick[1], head.buttons[1], head.squeeze[1] = (0.0, 0.0), set(), 0.0
        done.append(True)

    play(view, steps())
    check("all of it ran", done)


def test_pointer_games_and_real_gamepads():
    view = window()
    s, head = pretend(view)
    pads, done = gamepad.layer(view), []
    pads.bind({}, pointer=True)
    button = touch.layer(view).button((0.5, 0.5, 1.0, 1.0), name="unit")

    def steps():
        pads.playing = True
        head.here = [True, True]
        ahead_of(head, 0, -5.0, 0.0)                     # (past the screen's side)
        ahead_of(head, 1, 0.8, -0.5)
        yield
        yield
        head.trigger[1] = 1.0
        yield
        yield
        check("a hand points and its trigger presses", button.held and "rt" not in pads.held, pads.held)
        head.trigger[1] = 0.0
        head.stick[0], head.stick[1] = (0.0, 1.0), (-1.0, 0.0)
        yield
        yield
        ax = pads.state.axes
        check("the left stick is the wheel", (ax["lx"], ax["ly"], ax["rt"], ax["lt"]) == (0, 0, 1, 0), ax)
        check("the right one pans", ax["rx"] == -1.0)
        check("help says so", ("Trigger", "Click") in pads.help(), pads.help())
        head.stick[0] = head.stick[1] = (0.0, 0.0)
        pads.playing = False                             # its menus: a real gamepad, beside the hands
        harness.pad(view, "axes", {"lx": 1.0})
        harness.pad(view, "down", "b")
        yield
        yield
        yield
        check("a real gamepad works too", pads.state.axes["lx"] == 1.0 and "b" in pads.held, pads.state)
        harness.pad(view, "up", "b")
        harness.pad(view, "axes", {})
        head.buttons[1] = {"first"}
        yield
        yield
        yield
        check("and the hands with it", pads.held == {"a"}, pads.held)
        done.append(True)

    play(view, steps())
    check("all of it ran", done)
    check("the gamepad's its own again", gamepad._source is None)


def test_holds():
    """Wheels, sticks and levers in the hands: what they're worth, where they end, and who has them."""
    from andopy_gui import holds as H
    turn = lambda c, r, a: np.array([math.cos(a) * r, math.sin(a) * r, 0.0])  # noqa: E731
    w = H.Wheel("steer", scene.translate(0.0, -0.3, 0.5), 0.18, 1.7)
    out = np.array([0.0, -0.3, 0.5])
    w.take(0, out + turn(w, 0.18, 0.0))
    w.take(1, out + turn(w, 0.18, math.pi))
    w.follow({0: out + turn(w, 0.18, 0.4), 1: out + turn(w, 0.18, math.pi + 0.4)}, 0.02)
    check("wheel: two hands turn it", near(w.angle, 0.4, 1e-6) and near(w.value, 0.4 / 1.7, 1e-6), w.angle)
    del w.hands[1]
    for k in range(5, 40):                                  # on and on: it stops, and slips through the hand
        w.follow({0: out + turn(w, 0.18, 0.1 * k)}, 0.02)
    check("wheel: it has an end", w.value == 1.0, w.value)
    w.follow({0: out + turn(w, 0.18, 3.8)}, 0.02)
    check("wheel: and comes straight back from it", near(w.angle, 1.6, 1e-6), w.angle)
    w.hands.clear()
    w.home(10.0)
    check("wheel: it goes home", w.angle == 0.0)

    y = H.Yoke("fly", np.eye(4), [(0.15, 0, 0), (-0.15, 0, 0)])
    y.take(0, np.array([0.16, 0.0, 0.0]))
    y.take(1, np.array([-0.16, 0.0, 0.0]))
    check("yoke: a grip each", {y.hands[0][0], y.hands[1][0]} == {0, 1} and y.far(np.zeros(3)) == 9.0, y.hands)
    y.follow({s: np.array([*turn(y, 0.16, a + 0.3)[:2], 0.045]) for s, a in ((0, 0.0), (1, math.pi))}, 0.02)
    check("yoke: turned and pushed", near(y.value, (0.3 / 1.1, 0.5), 1e-6), y.value)

    k = H.Stick("legs", np.eye(4), 0.2, 0.35, stays=("ahead", ))
    k.take(0, np.array([0.0, 0.2, 0.0]))
    k.follow({0: np.array([-0.2 * math.sin(0.35), 0.2 * math.cos(0.35), 0.0])}, 0.02)
    check("stick: all the way to the right", near(k.value, (1.0, 0.0), 1e-6), k.value)
    k.follow({0: np.array([0.004, 0.2, 0.2])}, 0.02)
    check("stick: ahead, and a little's nothing", near(k.value, (0.0, 1.0), 1e-6), k.value)
    k.hands.clear()
    k.home(5.0)
    check("stick: what stays, stays", k.value == (0.0, 1.0), k.value)

    v = H.Lever("gear", np.eye(4), 0.2, 0.5)
    v.take(1, np.array([0.0, 0.2, 0.0]))
    end = v.follow({1: np.array([0.0, 0.2 * math.cos(0.9), 0.2 * math.sin(0.9)])}, 0.02)
    check("lever: to its end, and it's felt", v.value == 1.0 and end, (v.value, end))
    for c in (w, y, k, v):
        c.hands.clear()
        c.take(0, c.at[:3, 3] + (0.1, 0.15, 0.0))
        m = c.bar(0)
        check(f"{c.name}: a hand's place is a turn and a move", near(m[:3, :3] @ m[:3, :3].T, np.eye(3), 1e-6)
              and near(np.linalg.det(m[:3, :3]), 1.0, 1e-6), m)

    # a mech's two, held in a headset
    view = window(320, 200)
    s, head = pretend(view)
    s.world.want = True
    cam = scene.Camera(near=0.1, far=50)
    cam.kind = "riding"
    at = (0.3, -0.5, 0.4), (-0.3, -0.5, 0.4)
    both = H.Holds([H.Stick(n, scene.translate(*p), 0.15, 0.3) for n, p in zip(("legs", "body"), at)])
    both.quiet = "held"
    m, pads, now = H.MechSticks(both), gamepad.layer(view), [0.0]

    def draw(f):
        pads.playing = True
        scene.clear((0, 0, 0.2, 1))
        r = procgen.renderer()
        r.begin(cam, f)
        r.draw(scene.Mesh.cube(0.5), scene.translate(0, 0, -4), None, (1, 1, 1))
        r.end()
        both.keep(view)
        now[0] += 0.02
        m.step(now[0])

    def put(side, right=0.0, ahead=0.0):
        x, y, z = at[side]
        head.grip[side] = vr.Pose((-x + 0.15 * math.sin(right), y + 0.15, -z - 0.15 * math.sin(ahead)), np.eye(3))

    def steps():
        put(0)
        put(1)
        for _ in range(4):
            yield
        check("mech: nobody has them yet", m.walk is None and m.yaw is None and not any(m.pulls))
        head.squeeze[:] = [1.0, 1.0]
        yield
        yield
        check("mech: held", sorted(both.values) == ["body", "legs"], both.values)
        put(0, 0.2, 0.25)
        put(1, -0.2, 0.25)
        head.trigger[0] = 1.0
        yield
        yield
        check("mech: walk, turn, look", m.walk > 0.5 and m.turn > 0.3 and m.yaw < -0.2 and m.nod > 0.3,
              (m.walk, m.turn, m.yaw, m.nod))
        check("mech: a trigger's its own side's, and no gamepad's", m.pulls == (True, False) and "lt" not in pads.held,
              (m.pulls, pads.held))
        head.trigger[0] = 0.0
        head.buttons[0] = {"first"}
        yield
        yield
        check("mech: a step to the left", m.side == -1.0 and not m.both, m.side)
        head.buttons[0] = set()
        for _ in range(20):
            yield
        got = []
        head.buttons[1] = {"first"}
        for _ in range(4):
            yield
            got.append(m.both)
        check("mech: both within a second, one after the other", sum(got) == 1 and m.lift and m.side == 1.0, got)
        head.buttons[1] = set()
        for _ in range(70):
            yield
        head.buttons[1], got = {"first", "second"}, []
        for _ in range(4):
            yield
            got.append((m.both, m.weapon, m.mark))
        check("mech: later it's only a step, and the second's for weapons", got.count((False, True, False)) == 1
              and not any(g[0] or g[2] for g in got) and not m.lift, got)
        head.squeeze[:] = [0.0, 0.0]
        yield
        yield
        check("mech: let go of", m.walk is None and both.values == {}, both.values)

    play(view, steps(), draw)


def test_aim_by_hand():
    """A weapon in the hand: the shots go where it points, the feet where the player looks, and a swing's a blow."""
    view = window()
    s, head = pretend(view)
    pads, cam = gamepad.layer(view), scene.Camera(near=0.1, far=50)
    turn, seen, box = [0.0, 0.0], {}, scene.Mesh.cube(0.5)
    look = touch.layer(view).drag((0.0, 0.0, 1.0, 1.0))
    hands = [procgen.Viewmodel("fps/gun", "pistol"), procgen.Viewmodel("fps/melee", "sword")]
    seen["weapon"] = 0

    def draw(f):
        pads.playing = True
        dx, dy = look.take()
        turn[0] += dx * 0.3
        turn[1] -= dy * 0.3
        ahead = vr.turned(-turn[0], turn[1]) @ np.array([0.0, 0.0, -1.0])
        cam.position, cam.target = np.zeros(3), ahead
        scene.clear((0, 0, 0.2, 1))
        r = procgen.renderer()
        r.begin(cam, f)
        r.draw(box, scene.translate(0, -1, -4), None, (1, 1, 1))
        hands[seen["weapon"]].update(0.05)
        hands[seen["weapon"]].draw(r)
        if hands[0]._at is not None and seen["weapon"] == 0:
            seen["muzzle"] = hands[0].socket(r, "muzzle")
        r.end()
        seen["ahead"] = ahead

    def steps():
        head.grip[1] = vr.Pose((0.2, -0.3, -0.4), vr.turned(-20, 10))
        head.aim[1] = head.grip[1]
        for _ in range(30):
            yield
        want = head.aim[1].R @ np.array([0.0, 0.0, -1.0])
        check("the aim's the hand's", s.world.armed == 1 and near(seen["ahead"], want, 0.02),
              (s.world.armed, seen, want))
        check("the dot too", near(s.world.aim(), want, 0.02), s.world.aim())
        off = seen["muzzle"] - s.world.origin[:3, :3] @ head.grip[1].p
        check("and the barrel", off @ want / np.linalg.norm(off) > 0.8 and np.linalg.norm(off) < 0.5, (off, want))
        head.stick[0] = (0.0, 1.0)
        yield
        yield
        a = s.world.walk(0.0, 1.0)
        want = -math.sin(math.radians(20)), math.cos(math.radians(20))
        check("ahead's where the head looks", near(a, want, 0.03), a)
        head.stick[0] = (0.0, 0.0)
        seen["weapon"] = 1
        for _ in range(5):
            yield
        check("no blow yet", "rt" not in pads.held)
        blows = 0
        for k in range(12):
            head.grip[1] = head.aim[1] = vr.Pose((0.2, 0.1 - 0.09 * k, -0.4), vr.turned(-20, 40 - 9 * k))
            yield
            blows += "rt" in pads.pressed if hasattr(pads, "pressed") else "rt" in pads.held
        check("a swing's a blow", blows >= 1, blows)

    play(view, steps(), draw)


def test_two_hands():
    """The other hand takes hold of a long gun with a squeeze: then it points from hand to hand, until that opens."""
    view = window()
    s, head = pretend(view)
    pads, cam, turn, seen = gamepad.layer(view), scene.Camera(near=0.1, far=50), [0.0, 0.0], {}
    look = touch.layer(view).drag((0.0, 0.0, 1.0, 1.0))
    gun = procgen.Viewmodel("fps/gun", "rifle")

    def draw(f):
        pads.playing = True
        dx, dy = look.take()
        turn[0] += dx * 0.3
        turn[1] -= dy * 0.3
        cam.position, cam.target = np.zeros(3), vr.turned(-turn[0], turn[1]) @ np.array([0.0, 0.0, -1.0])
        scene.clear((0, 0, 0.2, 1))
        r = procgen.renderer()
        r.begin(cam, f)
        gun.update(0.05)
        gun.draw(r)
        r.end()
        seen["ahead"], seen["lb"] = cam.target, seen.get("lb", False) or "lb" in pads.held

    def steps():
        ahead_of(head, 1, 0.1, -0.3, -0.3)
        ahead_of(head, 0, -0.4, -0.6, -0.2)              # (nowhere near it)
        for _ in range(30):
            yield
        w = s.world
        check("dressed like the arms", s._wears is not None, s._wears)
        check("in one hand", w.armed == 1 and not w.both and w._fits[1] is not None, (w.armed, w.both, w._fits))
        head.squeeze[0] = 1.0
        for _ in range(3):
            yield
        check("a squeeze away from it isn't one of it", not w.both)
        head.squeeze[0] = 0.0
        yield
        at = (w.pose(1) @ w._fits[1])[:3, 3]
        check("ahead of the first", at[2] < -0.45, at)
        ahead_of(head, 0, *at)
        yield
        yield
        seen["lb"] = False
        head.squeeze[0] = 1.0
        yield
        yield
        check("taken hold of", w.both)
        check("drawn on it", near(w.on_weapon(0)[:3, 3], at, 0.01), w.on_weapon(0))
        head.grip[0] = vr.Pose((at[0] - 0.12, at[1] + 0.08, at[2]))      # (the first hand's as it was)
        for _ in range(20):
            yield
        want = head.grip[0].p - head.grip[1].p
        want /= np.linalg.norm(want)
        lies = w.on_weapon(0)[:3, 3] - head.grip[1].p
        check("it points from hand to hand", near(lies / np.linalg.norm(lies), want, 0.02), (lies, want))
        check("so does the aim", seen["ahead"][0] < -0.2 and seen["ahead"][1] > 0.1 and
              near(seen["ahead"], w.pose(1)[:3, :3] @ np.array([0.0, 0.0, -1.0]), 0.03), seen["ahead"])
        check("and that squeeze is nothing else", not seen["lb"])
        head.squeeze[0] = 0.0
        for _ in range(20):
            yield
        check("let go of", not w.both and near(seen["ahead"], (0.0, 0.0, -1.0), 0.03), (w.both, seen["ahead"]))
        vr.keep(clasp=True)                              # (and for whoever can't keep squeezing)
        ahead_of(head, 0, *(w.pose(1) @ w._fits[1])[:3, 3])
        yield
        yield
        for n, both in ((0, True), (1, False)):
            head.squeeze[0] = 1.0
            yield
            yield
            head.squeeze[0] = 0.0
            for _ in range(5):
                yield
            check("one squeeze takes hold, the next lets go", w.both == both, (n, w.both))
        vr.keep(clasp=False)

    play(view, steps(), draw)


def at_part(s, place):
    """Where a place in a weapon's own frame is, in the player's room."""
    m = s.world.pose(s.world.armed) @ s.works._at
    return (m @ np.array([place[0], place[1], place[2], 1.0]))[:3]


def test_a_hand_that_stays_shut():
    """For whoever can't keep squeezing: what's taken is kept till the next squeeze, and an empty hand's as ever."""
    view = window()
    s, head = pretend(view, samples=1)
    cam, game = afoot_game(view, s)
    world = physics.World(view=view)
    world.fixed(physics.Box((40.0, 0.2, 40.0)), (0, -0.1, 0))
    hand = s.hands[1]

    def draw(f):
        world.step(min(f.dt, 0.05))
        game.draw(f)

    def squeeze(n=3):
        head.squeeze[1] = 1.0
        for _ in range(n):
            yield
        head.squeeze[1] = 0.0
        for _ in range(3):
            yield

    def steps():
        for _ in range(4):
            yield
        there = lambda x, y, z: (s.world.origin @ (x, y, z, 1.0))[:3]  # noqa: E731
        ball = world.free(physics.Ball(0.06), there(0.2, -0.3, -0.4), 0.3, weight=0.0)
        side = world.hands[1]

        def put(p):
            head.grip[1] = vr.Pose(p, vr.turned(tilt=-25))
        put((0.2, -0.3, -0.36))
        yield
        yield
        yield from squeeze()
        check("shut: not unless it's asked for", side.held is None and "grip" not in hand.held)
        ball.put(there(0.2, -0.3, -0.4))
        yield
        try:
            vr.keep(clasp=True)
            yield from squeeze()
            yield from wait(0.6)
            check("shut: it keeps what it took", side.held is ball and "grip" in hand.held, (side.held, hand.held))
            for i in range(12):
                put((0.2 - 0.02 * i, -0.3, -0.36))
                yield
            head.stick[0] = (0.0, 1.0)
            yield
            yield
            ax = gamepad.layer(view).state.axes
            check("it's no hindrance to walking", side.held is ball and ax["ly"] < -0.9, ax)
            head.stick[0] = head.stick[1] = (0.0, 0.0)
            yield
            check("shut: and takes it along", side.held is ball and
                  np.linalg.norm(ball.p - there(-0.02, -0.3, -0.4)) < 0.15, ball.p)
            head.squeeze[1] = 1.0
            yield
            yield
            check("shut: the next squeeze lets go", side.held is None and "grip" not in hand.held, side.held)
            yield from wait(0.3)
            check("shut: and doesn't take it again", side.held is None and "grip" not in hand.held)
            head.squeeze[1] = 0.0
            yield
            put((0.5, 0.1, -0.5))                        # (nothing's there)
            yield
            yield from squeeze()
            check("shut: with nothing in it, it opens", "grip" not in hand.held and not hand._shut)
            ball.put(there(0.2, -0.3, -0.4))
            put((0.2, -0.3, -0.36))
            yield
            yield from squeeze()
            check("shut: taken anew", side.held is ball)
            side.let = side.grip.drop()                  # (the game takes it away, or a wall does)
            ball.put(there(0.2, -0.3, -2.0))
            for _ in range(36):                          # (half a second, as the pretend headset counts)
                yield
            check("shut: what's gone, it lets go of by itself", "grip" not in hand.held, hand.held)
            ball.put(there(0.2, -0.3, -0.4))
            yield
            yield from squeeze()
            vr.keep(clasp=False)
            yield
            yield
            check("shut: no more once it's not wanted", side.held is None and "grip" not in hand.held)
        finally:
            vr.keep(clasp=False)

    play(view, steps(), draw)
    world.close()


def test_by_hand():
    """A slide, a handle and a pump that are pulled, a bow that's drawn, and a scope that's looked through."""
    from andopy_gui import handling
    view = window()
    s, head = pretend(view)
    pads, cam, turn = gamepad.layer(view), scene.Camera(near=0.05, far=80), [0.0, 0.0]
    look = touch.layer(view).drag((0.0, 0.0, 1.0, 1.0))
    guns = {k: procgen.Viewmodel(*k.split()) for k in ("fps/gun pistol", "fps/gun rifle", "fps/gun shotgun",
                                                       "fps/bow longbow", "fps/gun revolver")}
    now, cube = {"gun": "fps/gun pistol", "shots": 2, "loosed": [], "says": []}, scene.Mesh.cube(1.0)

    def draw(f):
        pads.playing = True
        dx, dy = look.take()
        turn[0] += dx * 0.3
        turn[1] -= dy * 0.3
        cam.position, cam.target = np.zeros(3), vr.turned(-turn[0], turn[1]) @ np.array([0.0, 0.0, -1.0])
        w = handling.of(view)
        if w is not None:
            w.hold(guns[now["gun"]], now["shots"])
            w.tell(now["says"].append)
            if w.loosed:
                now["loosed"].append((w.loosed, cam.target.copy()))
        scene.clear((0, 0, 0.2, 1))
        r = procgen.renderer()
        r.begin(cam, f)
        m = np.eye(4, dtype=np.float32)
        m[:3, 3] = 0.0, 0.0, -40.0
        r.draw(cube, m @ np.diag(np.array([1.2, 1.2, 1.2, 1.0], np.float32)), None, (1.0, 0.1, 0.1, 1.0))
        guns[now["gun"]].update(0.05)
        guns[now["gun"]].draw(r)
        r.end()

    def shot(name):
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            eye = picture(head.textures[0].id, *head.sizes[0])[..., :3].astype(np.uint8)
            Image.fromarray(eye).save(os.path.join(os.environ["ANDOPY_SHOTS"], name + ".png"))

    def wait(n=3):
        for _ in range(n):
            yield

    def pull(place, far):
        """The left hand takes that place of the weapon and goes so far back with it."""
        at = at_part(s, place)
        ahead_of(head, 0, *at)
        yield from wait()
        head.squeeze[0] = 1.0
        yield from wait()
        for k in range(1, 6):
            ahead_of(head, 0, at[0], at[1], at[2] + far * k / 5)
            yield
        yield

    def let_go():
        head.squeeze[0] = 0.0
        yield from wait()
        ahead_of(head, 0, -0.4, -0.6, -0.2)
        yield from wait(20)

    def steps():
        w = s.works
        ahead_of(head, 1, 0.1, -0.15, -0.35)
        ahead_of(head, 0, -0.4, -0.6, -0.2)
        yield from wait(30)
        slide = guns["fps/gun pistol"].model.meta["action"]
        check("pistol: worked by hand, and ready", w.manual and w.ready() and w.hint == "", (w.on, w.open, w.hint))
        now["shots"] = 1
        w.fired(1)
        check("pistol: ready again by itself", w.ready() and not w.open)
        now["shots"] = 0
        w.fired(0)
        yield from wait(20)
        check("pistol: empty, its slide's back", w.open and w.back > 0.9 * slide["travel"] and not w.ready(), w.back)
        check("pistol: and says so", now["says"] and "clip" in now["says"][-1], now["says"])
        shot("hand_pistol_empty")
        now["shots"] = 10
        w.load()
        yield from wait(10)
        check("pistol: a clip isn't all", not w.ready() and "slide" in w.hint, w.hint)
        yield from pull(np.array(slide["at"]) - (0, 0, w.back), 0.05)
        check("pistol: held", w._held and s.hands[0].at is not None and not s.world.both, (w._held, s.world.both))
        shot("hand_pistol_pull")
        yield from let_go()
        check("pistol: and ready", w.ready() and w.back < 0.005, (w.open, w.back))

        now.update(gun="fps/gun rifle", shots=5)
        yield from wait(10)
        bolt = guns["fps/gun rifle"].model.meta["action"]
        w.fired(0)
        now["shots"] = 0
        w.load()
        now["shots"] = 20
        yield
        check("rifle: wants its handle pulled", not w.ready() and "handle" in w.hint, w.hint)
        yield from pull(bolt["at"], 0.02)
        yield from let_go()
        check("rifle: a little isn't enough", not w.ready())
        yield from pull(bolt["at"], 0.12)
        check("rifle: no farther back than it goes", abs(w.back - bolt["travel"]) < 1e-6, w.back)
        shot("hand_rifle_pull")
        yield from let_go()
        check("rifle: ready", w.ready())

        now.update(gun="fps/gun shotgun", shots=5)
        yield from wait(10)
        fore = s.world._fits[1][:3, 3]
        at = (s.world.pose(1) @ np.append(fore, 1.0))[:3]
        ahead_of(head, 0, *at)
        yield from wait()
        head.squeeze[0] = 1.0
        yield from wait(4)
        check("shotgun: held with both", s.world.both and w.ready())
        w.fired(4)
        now["shots"] = 4
        yield from wait(4)
        check("shotgun: wants pumping after each", not w.ready() and "Pump" in w.hint, w.hint)
        for z in (0.03, 0.06, 0.1):
            ahead_of(head, 0, at[0], at[1], at[2] + z)
            yield
        yield
        check("shotgun: back", w.back > 0.08 and not w.ready(), w.back)
        shot("hand_pump")
        for z in (0.06, 0.03, 0.0):
            ahead_of(head, 0, at[0], at[1], at[2] + z)
            yield
        yield
        check("shotgun: and ready", w.ready() and s.world.both, (w.open, w.back))
        yield from let_go()

        now.update(gun="fps/gun revolver", shots=0)
        yield from wait(5)
        check("revolver: nothing to pull", not w.manual and w.on and w.ready())

        now.update(gun="fps/bow longbow", shots=1)
        ahead_of(head, 0, 0.0, -0.1, -0.5)
        ahead_of(head, 1, 0.3, -0.5, -0.2)
        yield from wait(30)
        check("bow: in the left hand", s.world.armed == 0 and w.bow and not w.ready(), s.world.armed)
        nock = (s.world.pose(0) @ s.world._fits[1])[:3, 3]
        check("bow: its string's behind it", nock[2] > -0.40 and abs(nock[0]) < 0.03, nock)
        ahead_of(head, 1, *nock)
        yield from wait()
        head.squeeze[1] = 1.0
        yield from wait()
        check("bow: string in hand", s.world.both)
        for k in range(1, 11):
            ahead_of(head, 1, nock[0] + 0.01 * k, nock[1], nock[2] + 0.035 * k)
            yield
        yield from wait(4)
        check("bow: drawn", 0.3 < w.pull < 0.42, w.pull)
        want = head.grip[0].p - head.grip[1].p
        want /= np.linalg.norm(want)
        lies = s.world.pose(0)[:3, :3] @ np.array([0.0, 0.0, -1.0])
        check("bow: it points from hand to hand", near(lies, want, 0.08), (lies, want))
        shot("hand_bow")
        check("bow: not yet", not now["loosed"])
        head.squeeze[1] = 0.0
        yield from wait(4)
        check("bow: loosed, once", len(now["loosed"]) == 1 and 0.7 < now["loosed"][0][0] <= 1.0, now["loosed"])
        check("bow: where it pointed", near(now["loosed"][0][1], want, 0.08), (now["loosed"], want))
        check("bow: and the string's home", w.pull == 0.0 and not s.world.both)

        now.update(gun="fps/gun rifle", shots=5)
        ahead_of(head, 0, -0.4, -0.6, -0.2)
        ahead_of(head, 1, 0.1, -0.3, -0.35)
        yield from wait(20)
        check("scope: nothing in it from there", not w._seen and w.sighted is None and w._scope is not None)
        eye = guns["fps/gun rifle"].model.meta["scope"]["eye"]
        off = at_part(s, eye) - head.grip[1].p
        left = s.eyes[0].pose.p
        ahead_of(head, 1, *(left + (0.0, 0.0, -0.10) - off))
        yield from wait(20)
        check("scope: looked through", w._seen and w.sighted is not None)
        inside = picture(w._target.texture.id, handling.SIZE, handling.SIZE)
        red = (inside[..., 0] > 100) & (inside[..., 2] < 90)
        rows, cols = np.nonzero(red)
        wide = cols.max() - cols.min() if len(cols) else 0
        # 1.2 m at 40 m through a lens 9 degrees wide
        fits = handling.SIZE * 1.2 / (2 * 40.0 * math.tan(math.radians(4.5)))
        check("scope: as much nearer as it should be", abs(wide - fits) < 0.12 * fits, (wide, fits))
        check("scope: and it's in the middle", abs(cols.mean() - handling.SIZE / 2) < 25 and
              abs(rows.mean() - handling.SIZE / 2) < 40, (cols.mean(), rows.mean()))
        shot("hand_scope")
        vr.settings()["handling"] = False
        yield from wait()
        check("one who'd rather not", handling.of(view) is None and not w.on)
        check("still has a scope", w._seen)
        vr.settings()["handling"] = True
        yield

    play(view, steps(), draw)


def test_people_in_a_made_game():
    """The Game Maker's people and creatures under a hand: they turn round, come along, are picked up and thrown, and
    get loose; a quick squeeze is still USE, and a child's only touched."""
    from andopy_gui import handson
    from andopy_gui.maker import grasp, project as proj
    from andopy_gui.maker import runtime
    from procibattle import work
    d = proj.default_data("first_person", "Hands")
    lv = proj.new_level("The green", "region/medieval", "temperate", 11, {"size": 40})
    d["levels"], d["player"]["viewmodel"] = [lv], None
    lv["encounters"]["on"] = False
    person = {"asset": "characters/everyday", "seed": 1}
    lv["entities"] = [
        proj.new_entity("npc", name="Wren", model=person, entity_id="wren", lines=["Good day."]),
        proj.new_entity("npc", name="Pip", model={"asset": "characters/children", "seed": 2}, entity_id="pip"),
        proj.new_entity("animal", name="Hen", entity_id="hen", animal="speckled_hen", wander=0,
                        model={"asset": work.world_asset("speckled_hen")[0], "variant": "speckled_hen"}),
        proj.new_entity("enemy", name="Bandit", model=person, entity_id="foe", aggro=0.5, damage=0)]
    view = window()
    s, head = pretend(view)
    game = runtime.Game(proj.Project(d, tempfile.mkdtemp(prefix="andopy-hands-")), view, imgui.Renderer(view),
                        editor=True)
    says, told, done = [], [], []

    def shot(name):
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            eye = picture(head.textures[0].id, *head.sizes[0])[..., :3].astype(np.uint8)
            Image.fromarray(eye).save(os.path.join(os.environ["ANDOPY_SHOTS"], name + ".png"))

    def wait(seconds):
        t = game.time
        while game.time - t < seconds:
            yield

    def steps():
        for _ in range(1500):
            if game.state == "play":
                break
            yield
        who = {e.id: e for e in game.entities}
        g, say = game.things.grasp, game.say
        game.say = lambda text, *a: (says.append(text), say(text, *a))
        here = game.player.pos.copy()
        for e in who.values():
            e.handled = lambda what, by, e=e: told.append((e.id, what))
        away = game.level.floor(here + (6.0, 1.0, 6.0), radius=8.0)

        def ahead():
            v = np.asarray(s.world.origin, float)[:3, :3] @ (0.0, 0.0, -1.0) * (1.0, 0.0, 1.0)
            return v / np.linalg.norm(v)

        def stage_for(e, far=0.75):
            """Just that one, before the player."""
            for o in who.values():
                o.pos = away.copy()
            e.pos = game.level.floor((here + ahead() * far + (0.0, 0.5, 0.0)).astype(np.float32))
            told.clear()

        def hand(p):
            """The left hand to a place in the level."""
            eye = game.player.pos + np.array((0.0, 1.6 + game.player.lift, 0.0))
            q = s.world.origin[:3, :3].T @ (np.asarray(p, float) - eye)
            head.grip[0] = head.aim[0] = vr.Pose(q)

        head.grip[1] = head.aim[1] = vr.Pose((0.4, -0.7, 0.0))
        wren, pip, hen, foe = (who[k] for k in ("wren", "pip", "hen", "foe"))
        check("made people: who's a child", grasp.small_child(pip.model) and not grasp.small_child(wren.model))
        vr.keep(people={handson.afar.game(): True})
        stage_for(wren)
        shoulder = wren.pos + (0.0, 1.3, 0.0)
        hand(shoulder)
        yield from wait(0.3)
        check("made people: not where the level doesn't have it", not told and not handson.allowed(False), told)
        lv["environment"]["touch"] = True
        hand(here + (0.0, 1.9, 0.0))
        yield from wait(0.1)
        hand(shoulder)
        yield from wait(0.2)
        check("made people: a touch, and they turn round", told == [("wren", "touch")] and
              any(q.startswith("Wren: ") for q in says), (told, says))
        head.squeeze[0] = 1.0
        yield from wait(0.15)
        shot("made_people")
        check("made people: held", wren.grip is not None and wren.grip.how == "limb" and game.talking is None, told)
        head.squeeze[0] = 0.0
        yield from wait(0.15)
        check("made people: a quick squeeze is USE", wren.grip is None and game.talking is not None, told)
        game.talking = None
        yield from wait(0.2)
        was = wren.pos.copy()
        head.squeeze[0] = 1.0
        for k in range(30):
            hand(shoulder + (0.012 * k, 0.0, 0.0))
            yield from wait(0.03)
        moved = wren.pos - was
        check("made people: they come along", 0.05 < moved[0] < 0.5 and game.talking is None, moved)
        head.squeeze[0] = 0.0
        yield from wait(0.2)
        check("made people: let go of, there they stay", wren.grip is None and game.talking is None and
              near(wren.pos, was + moved, 0.1) and wren.led is not None, (wren.pos, wren.led))

        stage_for(pip)
        hand(pip.pos + (0.0, 0.7, 0.0))
        yield from wait(0.2)
        head.squeeze[0] = 1.0
        yield from wait(0.2)
        check("made people: a child's touched, never held", told[0] == ("pip", "touch") and pip.grip is None and
              ("pip", "take") not in told and g.hands.held[0] is None, told)
        head.squeeze[0] = 0.0
        game.talking = None
        yield from wait(0.2)

        stage_for(hen)
        hand(hen.pos + (0.0, 0.25, 0.0))
        yield from wait(0.2)
        head.squeeze[0] = 1.0
        yield from wait(0.5)
        check("made people: a hen's picked up", hen.grip is not None and hen.grip.how == "carry", (told, g._size(hen)))
        up = hen.pos + (0.0, 1.1, 0.0)
        for k in range(12):
            hand(up + (0.0, 0.25 - 1.1 * (1 - k / 11), 0.0))
            yield from wait(0.03)
        check("made people: and comes along", abs(hen.pos[1] - up[1]) < 0.15, (hen.pos, up))
        shot("made_people_hen")
        way = ahead() + (0.0, 0.4, 0.0)
        at = np.array(up, float) + (0.0, 0.25, 0.0)
        for k in range(6):
            hand(at + way * 0.1 * k)
            yield
        head.squeeze[0] = 0.0
        yield
        yield
        check("made people: thrown", hen.grip is not None and hen.grip.how == "flies", (hen.grip, told))
        yield from wait(2.5)
        floor = game.level.floor(hen.pos)
        check("made people: it lands on its feet", hen.grip is None and floor is not None and
              abs(hen.pos[1] - floor[1]) < 0.05 and math.dist(hen.pos, up) > 1.0, (hen.pos, floor))

        stage_for(foe)
        check("made people: asleep", not foe.awake)
        hand(foe.pos + (0.0, 1.3, 0.0))
        yield from wait(0.15)
        check("made people: a touch wakes a foe", foe.awake, told)
        hand(foe.pos + (0.0, 1.3, 0.0))
        head.squeeze[0] = 1.0
        yield from wait(0.3)
        check("made people: it's held", foe.grip is not None and foe.blow is None, told)
        yield from wait(2.6)
        check("made people: and gets loose", foe.grip is None and g.hands.held[0] is None and ("foe", "loose") in told,
              told)
        head.squeeze[0] = 0.0
        done.append(True)

    play(view, steps(), game.frame)
    vr.settings().pop("people", None)
    check("made people: all of it", done)
    game.finish()


def test_by_hand_in_a_made_game():
    """The Game Maker's first person: a shotgun's pumped, a clip and a pull load a rifle, and an arrow flies as far as
    it was drawn."""
    from andopy_gui.maker import loot, project as proj
    from andopy_gui.maker import runtime
    from procibattle import gear
    d = proj.default_data("first_person", "By hand")
    d["levels"], d["player"]["viewmodel"] = [proj.new_level("The inn", "walkable/tavern", None, 1)], None
    d["levels"][0]["encounters"]["on"] = False
    view = window()
    s, head = pretend(view)
    game = runtime.Game(proj.Project(d, tempfile.mkdtemp(prefix="andopy-hand-")), view, imgui.Renderer(view),
                        editor=True)
    shots = []

    def draw(f):
        n = len(game.bolts)
        game.frame(f)
        if len(game.bolts) > n:
            shots.append(float(np.linalg.norm(game.bolts[-1]["vel"])))

    def wait(seconds):
        t = s.time
        while s.time - t < seconds:
            yield

    def trigger():
        head.trigger[1] = 1.0
        yield from wait(0.12)
        head.trigger[1] = 0.0
        yield from wait(1.3)

    def steps():
        ahead_of(head, 1, 0.1, -0.15, -0.35)
        ahead_of(head, 0, -0.4, -0.6, -0.2)
        for _ in range(1500):
            if game.state == "play":
                break
            yield
        p, mode = game.player, game.mode
        shotgun, rifle = (gear.roll(r, "modern", 1, "common", seed=3) for r in ("shotgun", "rifle"))
        bow = gear.roll("rifle", "tribal", 1, "common", seed=3)
        for gun in (rifle, bow, shotgun):
            loot.take(game, gun)
        loot.equip(game, shotgun)
        yield from wait(1.0)
        full = shotgun["stats"]["magazine"]
        w = s.works
        check("made by hand: a shotgun", mode.handled is w and w.manual and w.each and p.ammo == full, (p.ammo, w.on))
        yield from trigger()
        check("made by hand: a shot", p.ammo == full - 1 and w.open, (p.ammo, w.open))
        yield from trigger()
        check("made by hand: not another", p.ammo == full - 1 and p.reload_t <= 0, p.ammo)
        loot.reload(game)
        check("made by hand: a button does it too", not w.open)
        yield from trigger()
        check("made by hand: and then it shoots", p.ammo == full - 2, p.ammo)

        loot.equip(game, rifle)
        p.ammo = 1
        yield from wait(1.0)
        yield from trigger()
        check("made by hand: the last of it", p.ammo == 0 and p.reload_t <= 0 and w.open, (p.ammo, p.reload_t))
        ahead_of(head, 0, *mode.belt.place("pouch_2")[:3, 3])
        yield from wait(0.1)
        head.squeeze[0] = 1.0
        yield from wait(0.5)
        ahead_of(head, 0, 0.1, -0.18, -0.41)
        yield from wait(0.2)
        check("made by hand: a clip's in", p.ammo == rifle["stats"]["magazine"] and w.open, (p.ammo, w.open))
        head.squeeze[0] = 0.0
        yield from wait(0.1)
        at = at_part(s, w._meta["action"]["at"])
        ahead_of(head, 0, *at)
        yield from wait(0.1)
        head.squeeze[0] = 1.0
        yield from wait(0.1)
        ahead_of(head, 0, at[0], at[1], at[2] + 0.09)
        yield from wait(0.1)
        head.squeeze[0] = 0.0
        yield from wait(0.1)
        check("made by hand: and pulled", not w.open and w.ready(), (w.open, w.back))

        loot.equip(game, bow)
        ahead_of(head, 0, 0.0, -0.1, -0.5)
        ahead_of(head, 1, 0.3, -0.5, -0.2)
        yield from wait(1.0)
        fast = []
        for far in (0.16, 0.44):
            for _ in range(600):
                if w.shots > 0:
                    break
                yield
            n = len(shots)
            yield from trigger()
            check("made by hand: a trigger's nothing to a bow", len(shots) == n)
            nock = (s.world.pose(0) @ s.world._fits[1])[:3, 3]
            ahead_of(head, 1, *nock)
            yield from wait(0.1)
            head.squeeze[1] = 1.0
            yield from wait(0.1)
            for k in range(1, 9):
                ahead_of(head, 1, nock[0], nock[1], nock[2] + far * k / 8)
                yield
            yield from wait(0.1)
            head.squeeze[1] = 0.0
            yield from wait(0.15)
            check("made by hand: an arrow", len(shots) == n + 1, (shots, w.pull))
            fast.append(shots[-1])
            ahead_of(head, 1, 0.3, -0.5, -0.2)
            yield from wait(0.1)
        check("made by hand: drawn farther, faster", fast[1] > 1.4 * fast[0], fast)
        check("made by hand: nothing went wrong", not game.scripts.errors, game.scripts.errors)

    try:
        play(view, steps(), draw)
    finally:
        vr.stop(view)


def test_blows():
    """A sword hits what it's swung through, harder the faster, comes after the hand, and stops what's coming when it's
    held across."""
    from andopy_gui import blows
    view = window()
    s, head = pretend(view)
    pads, cam, turn = gamepad.layer(view), scene.Camera(near=0.05, far=80), [0.0, 0.0]
    look = touch.layer(view).drag((0.0, 0.0, 1.0, 1.0))
    arms = {k: procgen.Viewmodel("fps/melee", k) for k in ("sword", "warhammer")}
    now = {"arm": "sword", "hits": [], "foes": [("near", (0.0, -1.5, -1.0), 0.3, 1.8), ("far", (0.0, -1.5, -4.0), 0.3,
                                                                                         1.8)]}

    def draw(f):
        pads.playing = True
        dx, dy = look.take()
        turn[0] += dx * 0.3
        turn[1] -= dy * 0.3
        cam.position, cam.target = np.zeros(3), vr.turned(-turn[0], turn[1]) @ np.array([0.0, 0.0, -1.0])
        b = blows.of(view)
        if b is not None:
            b.hold(arms[now["arm"]], rate=1.5)
            now["hits"] += b.hits(now["foes"])
        scene.clear((0, 0, 0.2, 1))
        r = procgen.renderer()
        r.begin(cam, f)
        arms[now["arm"]].draw(r)
        r.end()

    def level(turned=0.0):
        """How a hand's held whose sword points ahead and level, then turned to a side: degrees."""
        return vr.turned(turned, -70.0)

    def swing(frames, first=-60.0, last=60.0):
        lags = []
        for k in range(frames + 1):
            head.grip[1] = head.aim[1] = vr.Pose((0.0, -0.3, -0.35), level(first + (last - first) * k / frames))
            yield
            lags.append(math.degrees(math.acos(min(1.0, (np.trace(s.world.pose(1)[:3, :3].T @ head.aim[1].R) - 1)
                                                   / 2))))
        now["lag"] = max(lags)

    def rest(n=40):
        for _ in range(n):
            yield

    def steps():
        b = s.blows
        head.grip[1] = head.aim[1] = vr.Pose((0.0, -0.3, -0.35), level(-60.0))
        yield from rest()
        check("a blade's in the hand", b.on and b.fast < 0.1 and b.ends is not None, (b.on, b.fast))
        tip = s.world.pose(1)[:3, :3] @ b.ends[1]
        check("as long as it looks", 0.7 < np.linalg.norm(tip) < 1.0, tip)
        yield from swing(150)
        check("slowly through somebody's no blow", now["hits"] == [], now["hits"])
        yield from rest()
        yield from swing(16, 60.0, -60.0)
        yield from rest()
        check("a swing's one blow, on who's near", [h[0] for h in now["hits"]] == ["near"], now["hits"])
        soft, lag = now["hits"][-1][2], now["lag"]
        check("where they are", near(now["hits"][-1][1][[0, 2]], (0.0, -1.0), 0.5), now["hits"][-1][1])
        yield from swing(7)
        yield from rest()
        check("a faster one's harder", len(now["hits"]) == 2 and now["hits"][-1][2] > 1.3 * soft, now["hits"])
        yield from swing(16, 60.0, -60.0)
        yield from rest(5)
        yield from swing(16)
        yield from rest()
        check("one at once after another isn't as much", len(now["hits"]) == 4 and
              now["hits"][3][2] < 0.8 * now["hits"][2][2], [h[2] for h in now["hits"]])
        now["arm"] = "warhammer"
        yield from rest()
        yield from swing(16, 60.0, -60.0)
        check("a hammer comes slower after the hand", now["lag"] > 1.5 * lag > 0, (now["lag"], lag))

        now["arm"], now["hits"] = "sword", []
        head.grip[1] = head.aim[1] = vr.Pose((0.35, -0.6, -0.1), vr.turned(0.0, -150.0))
        yield from rest()
        foe = (0.0, 0.0, -1.5)
        check("lowered, it stops nothing", b.guard(foe) is None)
        head.grip[1] = head.aim[1] = vr.Pose((0.35, -0.3, -0.4), level(75.0))
        yield from rest(5)
        check("raised just then, it parries", b.guard(foe) == "parry", (b.raised, b.fast))
        yield from rest(90)
        check("held there, it blocks", b.guard(foe) == "block", (b.raised, b.fast))
        check("but not what's behind", b.guard((0.0, 0.0, 1.5)) is None)
        mid = b.middle.astype(float)
        check("it stops a shot that comes to it", b.stops(mid + (0, 0, -0.1), mid + (0, 0, 0.1)) == "block", mid)
        check("a fast one too", b.stops(mid + (0, 0, -4.0), mid + (0, 0, 4.0)) == "block")
        check("not one that goes by", b.stops(mid + (0, 0.5, -0.1), mid + (0, 0.5, 0.1)) is None)
        check("nor one that hasn't come yet", b.stops(mid + (0, 0, -2.0), mid + (0, 0, -1.8)) is None)
        head.grip[1] = head.aim[1] = vr.Pose((0.2, -0.3, -0.4), level(0.0))
        yield from rest(90)
        check("nor does one that points at them", b.guard(foe) is None)
        vr.settings()["blows"] = False
        yield from rest(3)
        check("one who'd rather not", blows.of(view) is None and not b.on and s.world.heavy is None)
        vr.settings()["blows"] = True
        yield

    play(view, steps(), draw)


def test_blows_in_a_made_game():
    """The Game Maker's first person: a sword's swing hurts a foe, and theirs is blocked, parried or felt."""
    from andopy_gui.maker import loot, project as proj
    from andopy_gui.maker import runtime
    from procibattle import gear
    d = proj.default_data("first_person", "Blows")
    d["levels"], d["player"]["viewmodel"] = [proj.new_level("The inn", "walkable/tavern", None, 1)], None
    d["levels"][0]["encounters"]["on"] = False
    view = window()
    s, head = pretend(view)
    game = runtime.Game(proj.Project(d, tempfile.mkdtemp(prefix="andopy-blows-")), view, imgui.Renderer(view),
                        editor=True)

    def hand(turned, tipped=-70.0, x=0.0, y=-0.3, z=-0.35):
        head.grip[1] = head.aim[1] = vr.Pose((x, y, z), vr.turned(turned, tipped))

    def wait(seconds):
        t = s.time
        while s.time - t < seconds:
            yield

    def steps():
        hand(-60.0)
        head.grip[0] = head.aim[0] = vr.Pose((-0.4, -0.6, -0.2), np.eye(3))
        for _ in range(1500):
            if game.state == "play":
                break
            yield
        p, mode, b = game.player, game.mode, s.blows
        loot.take(game, gear.roll("melee", "fantasy", 1, "common", seed=3))
        yield from wait(1.0)
        check("made blows: a sword in the hand", mode.blade is b and b.on, mode.blade)
        way = s.world.origin[:3, :3] @ np.array([0.0, 0.0, -1.0])
        way[1] = 0.0
        foe = game.spawn("enemy", p.pos + (way * 1.0).astype(np.float32), health=500, damage=10, range=1.8, rate=9.0,
                         speed=0.0, aggro=0.1)
        yield
        foe.cool = 99.0
        yield from wait(0.5)
        health = foe.health
        check("made blows: nobody's hurt by standing there", health == foe.max_health, health)
        t = s.time
        while s.time - t < 0.3:                          # (however long a frame takes)
            hand(-60.0 + 400.0 * (s.time - t))
            yield
        yield from wait(0.4)
        check("made blows: a swing hurts", foe.health < health and foe.awake, (foe.health, health))
        after = foe.health
        yield from wait(1.0)
        check("made blows: once", foe.health == after)

        def theirs():
            """They strike. What the player has left of what they had."""
            foe.pos[:] = p.pos + way * 1.0
            before = p.health
            foe.strike(p)
            now = p.health == before
            yield from wait(0.7)
            check("made blows: theirs takes a moment", now)
            felt.append(before - p.health)

        felt = []
        hand(0.0, -150.0, 0.35, -0.6, -0.1)
        yield from wait(0.5)
        yield from theirs()
        hand(75.0, -70.0, 0.35, -0.3, -0.4)
        yield from wait(1.5)
        yield from theirs()
        check("made blows: felt, then a fifth of it", felt[0] > 5 and abs(felt[1] - felt[0] * 0.2) < 0.02 * felt[0],
              felt)
        check("made blows: it isn't put off", foe.reels == 0)
        hand(0.0, -150.0, 0.35, -0.6, -0.1)
        yield from wait(0.5)
        foe.pos[:] = p.pos + way * 1.0
        before = p.health
        foe.strike(p)
        while foe.blow is not None and foe.blow[0] > 0.2:
            yield
        hand(75.0, -70.0, 0.35, -0.3, -0.4)
        yield from wait(0.4)
        check("made blows: parried", p.health == before and foe.reels > 0.0, (before - p.health, foe.reels))

        # one who shoots
        foe.health = 0.0
        foe.alive = False
        room = next(r for r in (way * 5.0, way * 4.0, np.array([5.0, 0, 0]), np.array([-5.0, 0, 0]),
                                np.array([0, 0, 5.0]), np.array([0, 0, -5.0]))
                    if game.level.clear_line(p.pos, p.pos + r.astype(np.float32)))
        far = game.spawn("enemy", p.pos + room.astype(np.float32), health=500, damage=10, range=9.0, rate=99.0,
                         speed=0.0, aggro=0.1)
        yield
        far.cool = 99.0

        def shot(blade=None):
            """They shoot, and blade(where the shot is) goes where it will. What the player has less of."""
            before = p.health
            far.strike(p)
            check("made blows: a shot takes a while", p.health == before and len(game.darts) == 1, game.darts)
            t = s.time
            while game.darts and s.time - t < 6.0:
                if blade is not None:
                    blade(game.darts[0])
                yield
            felt.append(before - p.health)
        hand(0.0, -150.0, 0.35, -0.6, -0.1)
        yield from wait(0.5)
        yield from shot()
        check("made blows: it's felt", felt[-1] > 5, felt)

        def across(d, off=0.0):
            """The blade lies across its way, off metres higher."""
            to = np.linalg.inv(s.world.origin)
            at, v = (to @ np.append(p.pos + p.head + (0, 1.25, 0), 1.0))[:3], to[:3, :3] @ room
            v = v / np.linalg.norm(v)
            side = np.cross(v, (0.0, 1.0, 0.0))
            R = np.stack([side, v, np.cross(side, v)], 1)
            tip = b.turn @ (b.ends[0] + b.ends[1]) / 2 if b.turn is not None else np.zeros(3)
            head.grip[1] = head.aim[1] = vr.Pose(at + v * 0.5 - tip + (0.0, off, 0.0), R @ vr.turned(90.0, -70.0))
        for _ in range(20):
            across(None)
            yield
        yield from wait(1.0)                             # (it's held still)
        yield from shot()
        check("made blows: a blade stops it", felt[-1] == 0 and far.health == 500, (felt, far.health))

        def bat(d):
            near_ = float(np.linalg.norm(d["pos"] - p.pos - p.head - (0, 1.25, 0)))
            across(d, 0.0 if d["back"] else 0.5 - min(1.0, max(0.0, (1.7 - near_) / 1.2)))
        bat({"pos": far.pos, "back": False})
        yield from wait(0.5)
        yield from shot(bat)
        check("made blows: a swing sends it back", felt[-1] == 0 and far.health < 500, (felt, far.health))
        check("made blows: nothing went wrong", not game.scripts.errors, game.scripts.errors)

    try:
        play(view, steps(), game.frame)
    finally:
        vr.stop(view)


def test_digging_by_hand():
    """A world of blocks in the Game Maker: what's swung into a block works it, a stroke a blow, till it comes out."""
    from andopy_gui.maker import loot, project as proj
    from andopy_gui.maker import runtime
    from procibattle import gear
    d = proj.default_data("first_person", "Digging")
    d["levels"] = [proj.new_level("The hills", "voxel/world", "hills", 7, {"size": "small"})]
    d["player"]["viewmodel"] = None
    d["levels"][0]["encounters"]["on"] = False
    view = window()
    s, head = pretend(view)
    game = runtime.Game(proj.Project(d, tempfile.mkdtemp(prefix="andopy-dig-")), view, imgui.Renderer(view),
                        editor=True)

    def hand(tipped):
        head.grip[1] = head.aim[1] = vr.Pose((0.1, -0.35, -0.3), vr.turned(0.0, tipped))

    def over(a, b, seconds):
        t = s.time
        while s.time - t < seconds:
            hand(a + (b - a) * (s.time - t) / seconds)
            yield
        hand(b)

    def steps():
        hand(20.0)
        for _ in range(3000):
            if game.state == "play":
                break
            yield
        p, dig = game.player, game.digging
        loot.take(game, gear.roll("melee", "fantasy", 1, "common", seed=3))
        yield from over(20.0, 20.0, 1.0)
        way = (s.world.origin[:3, :3] @ np.array([0.0, 0.0, -1.0])).round()
        cell = tuple(int(math.floor(c)) for c in p.pos + way * 0.95 + (0, 1.2, 0))
        w = dig.world
        for dx in range(-2, 3):                          # (room to swing, whatever the hills are like there)
            for dz in range(-2, 3):
                for dy in range(0, 4):
                    w.set(int(p.pos[0]) + dx, int(p.pos[1]) + dy, int(p.pos[2]) + dz, 0)
        w.set(*cell, "dirt")
        p.pos = (p.pos - way * 0.3).astype(np.float32)
        w.step(None)
        yield
        yield from over(20.0, 15.0, 0.5)
        check("digging by hand: nothing by holding it", w.block(*cell).name == "dirt" and dig.beaten[0] is None,
              dig.beaten)
        n, beaten = 0, []
        while w.block(*cell).name == "dirt" and n < 12:
            yield from over(15.0, -80.0, 0.25)
            yield from over(-80.0, -80.0, 0.1)
            beaten.append(dig.beaten)
            n += 1
            yield from over(-80.0, 15.0, 0.6)
        check("digging by hand: each swing's a stroke", beaten[0][0] == cell and beaten[0][1] >= 0.5, beaten)
        check("digging by hand: and it comes out", w.block(*cell).name == "air" and 1 < n < 10, (n, beaten))

    play(view, steps(), game.frame)


def test_a_panel_of_the_headsets():
    """What the headset puts together from the panel it shows itself and the eyes' pictures is what was in those alone,
    with the hands before it; and it's tried before it's kept."""
    view = window()
    vr.settings().update(inside=True, wrist="off", layers=False)
    head = vr.Pretend(size=(800, 800))
    s = vr.start(view, head, scale=1.6)
    ui, pads, cam, cube = imgui.Renderer(view, ini=None), gamepad.layer(view), scene.Camera(), scene.Mesh.cube(1.0)
    pads.playing = True
    ground = vr.place((0, -1.5, -4)) @ np.diag([9.0, 0.2, 9.0, 1.0])

    def draw(f):
        cam.position, cam.target = np.zeros(3), np.array([0.0, 0.0, -1.0])
        r = procgen.renderer()
        r.begin(cam, f)
        r.draw(cube, ground.astype(np.float32), None, (0.3, 0.5, 0.3, 1))
        r.end()
        ui.new_frame(f)
        dl = imgui.get_foreground_draw_list()
        dl.add_rect_filled((300, 500), (1000, 780), imgui.color_u32(0.8, 0.2, 0.1, 1))
        dl.add_rect_filled((300, 100), (1000, 480), imgui.color_u32(0.0, 0.0, 0.0, 0.5))
        dl.add_text((400, 200), imgui.color_u32(1, 1, 1, 1), "Words over the world")
        ui.render()

    def seen():
        """What the player sees: the panel, behind the left eye's picture."""
        eye = s.eyes[0]
        mine = picture(head.textures[0].id, 800, 800)
        if head.where is None:
            return mine[..., :3], mine
        at, wide, high = head.where
        l, r, u, d = eye.tangents
        x, y = np.meshgrid(l + (np.arange(800) + 0.5) / 800 * (r - l), u - (np.arange(800) + 0.5) / 800 * (u - d))
        way = np.stack([x, y, -np.ones_like(x)], -1) @ eye.pose.R.T
        o = at[:3, :3].T @ (eye.pose.p - at[:3, 3])
        way = way @ at[:3, :3]
        t = -o[2] / way[..., 2]
        a, b = (o[0] + way[..., 0] * t) / wide + 0.5, 0.5 - (o[1] + way[..., 1] * t) / high
        w, h = s.size
        sheet = picture(head.sheet.id, w, h)
        on = (a >= 0) & (a < 1) & (b >= 0) & (b < 1)
        got = sheet[np.clip((b * h).astype(int), 0, h - 1), np.clip((a * w).astype(int), 0, w - 1), :3] * on[..., None]
        return np.clip(mine[..., :3] + got * (1 - mine[..., 3:] / 255), 0, 255), mine

    def steps():
        head.grip[1] = head.aim[1] = vr.Pose((0.02, -0.28, -0.45), np.eye(3))
        for _ in range(4):
            yield
        was, _ = seen()
        vr._trial[0] = 9e9
        s.trial = lambda dt: None
        yield
        yield
        got, mine = seen()
        off = np.abs(got - was).max(-1)
        check("panel: it's the HUD", s.layer is s.glasses and head.where is not None)
        check("panel: the same all told", np.mean(off > 24) < 0.012, (np.mean(off > 24), off.mean()))
        hole = mine[..., 3] < 10
        check("panel: only that shows through", hole.sum() > 40000 and mine[~hole][:, 3].min() >= 0 and
              np.mean((mine[..., 3] > 10) & (mine[..., 3] < 250)) < 0.02, hole.sum())
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            Image.fromarray(np.concatenate([was, got, mine[..., :3], np.repeat(mine[..., 3:], 3, -1)], 1).astype(
                np.uint8)).save(os.path.join(os.environ["ANDOPY_SHOTS"], "panel.png"))
        del s.trial
        vr._trial[0] = 0.05
        for _ in range(30):
            yield
        check("panel: given up if nobody says it's fine", s.layer is None and not vr.settings()["layers"])
        head.panels = False
        vr.settings()["layers"] = True
        yield
        yield
        check("panel: a headset that can't", s.layer is None and not vr.settings()["layers"])

    try:
        play(view, steps(), draw)
    finally:
        vr._trial[0] = None
        vr.settings().pop("layers", None)


def test_blinking():
    """Going to where the left hand points, in a game that knows nothing of it: it walks there, and stops at walls."""
    from andopy_gui.maker import modes, runtime
    from andopy_gui.maker import project as proj
    folder = tempfile.mkdtemp(prefix="andopy-blink-")
    d = proj.default_data("first_person", "Blink")
    d["levels"], d["player"]["viewmodel"] = [proj.new_level("The inn", "walkable/tavern", None, 1)], None
    d["levels"][0]["encounters"]["on"] = False
    view = window()
    vr.settings().update(inside=True, wrist="off", blink=True)
    head = vr.Pretend(size=(500, 500))
    s = vr.start(view, head, scale=1.6)
    game = runtime.Game(proj.Project(d, folder), view, imgui.Renderer(view, ini=None), editor=True)

    step = s.blink.step
    s.blink.step = lambda dt: step(1 / 60)               # (steady time: how often it's seen goes by the clock)

    def draw(f):
        s.took = f.dt = 1 / 60
        return game.frame(f)

    def steps():
        b, out = s.blink, vr.Pose((0.5, -0.9, 0.2), np.eye(3))
        head.grip[0] = head.grip[1] = out
        for _ in range(1500):
            if game.state == "play":
                break
            yield
        for _ in range(3):
            yield
        p = game.player
        # the freest way to go from here
        far = {}
        for yaw in range(0, 360, 30):
            q = np.array(p.pos, float)
            for _ in range(20):
                q = np.asarray(game.level.walk(q, modes.forward(yaw) * 0.1), float)
            far[yaw] = np.linalg.norm(q - p.pos)
        p.yaw = float(max(far, key=far.get))
        for _ in range(3):
            yield
        check("blink: it's on", b.on and s.world.kind == "inside", (b.walks, s.posture.afoot))
        start = np.array(p.pos, float)
        down = vr.turned(0, -42)
        head.grip[0] = head.aim[0] = vr.Pose((-0.2, -0.3, -0.3), down)
        head.stick[0] = (0.0, 1.0)
        for _ in range(4):
            yield
        check("blink: an arc to the ground", b.aims and b.spot is not None and abs(b.spot[1] + 1.6) < 0.02 and
              -2.6 < b.spot[2] < -1.2, b.spot)
        check("blink: nobody's gone yet", np.linalg.norm(p.pos - start) < 0.01)
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            Image.fromarray(picture(head.textures[0].id, 500, 500)[..., :3].astype(np.uint8)).resize(
                (1000, 1000)).save(os.path.join(os.environ["ANDOPY_SHOTS"], "blink.png"))
        want = (s.world.origin @ np.append(b.spot, 1.0))[:3]
        head.stick[0] = (0.0, 0.0)
        places, went = [], []
        for _ in range(400):
            yield
            places.append(tuple(np.round(s.world.origin[:3, 3], 3)))
            went.append(tuple(np.round(p.pos, 3)))
            if b.goal is None and not b.aims and len(places) > 3:
                break
        for _ in range(3):
            yield
        check("blink: there", np.linalg.norm((p.pos - want)[[0, 2]]) < 0.3, (p.pos, want, start))
        check("blink: seen from fewer places than it went by", len(set(places)) < 0.7 * len(set(went)) + 1,
              (len(set(places)), len(set(went))))
        check("blink: and now from where it is", np.linalg.norm(
            (s.world.origin[:3, 3] - p.pos)[[0, 2]]) < 0.02, (s.world.origin[:3, 3], p.pos))
        start = np.array(p.pos, float)
        head.stick[0] = (0.0, -1.0)
        for _ in range(60):
            yield
        back = (np.asarray(p.pos, float) - start) @ s.world.origin[:3, 2]        # (behind who's looking)
        check("blink: a step back, and only one", 0.5 < back < 1.1, back)
        head.stick[0] = (0.0, 0.0)
        yield
        yield
        head.aim[0] = head.grip[0] = vr.Pose((-0.2, -0.3, -0.3), vr.turned(0, 75))
        head.stick[0] = (0.0, 1.0)
        yield
        yield
        check("blink: held up high it goes nowhere", b.aims and b.spot is None)
        head.stick[0] = (0.0, 0.0)
        yield
        yield
        check("blink: so nobody goes", b.goal is None)
        # against a wall: it gives up
        p.yaw = float(min(far, key=far.get))
        head.aim[0] = head.grip[0] = vr.Pose((-0.2, -0.3, -0.3), vr.turned(0, 20))
        for _ in range(3):
            head.stick[0] = (0.0, 1.0)
            for _ in range(3):
                yield
            head.stick[0] = (0.0, 0.0)
            for _ in range(90):
                yield
        check("blink: no further than a wall lets it", b.goal is None and
              abs(p.pos[1] - start[1]) < 1.0, (b.goal, p.pos))
        vr.settings()["blink"] = False
        yield
        yield
        head.stick[0] = (0.0, -1.0)
        start = np.array(p.pos, float)
        for _ in range(12):
            yield
        check("blink: and the stick as it was", not b.on and np.linalg.norm(p.pos - start) > 0.2, p.pos - start)
        head.stick[0] = (0.0, 0.0)

    try:
        play(view, steps(), draw)
    finally:
        vr.settings().pop("blink", None)


def test_the_keyboard():
    """A text field anywhere brings up a keyboard: fingers and triggers type on it, and it goes with the field."""
    for playing in (False, True):
        view = window()
        vr.settings().update(inside=playing, keyboard=True, wrist="off")
        head = vr.Pretend(size=(900, 900))
        s = vr.start(view, head, scale=1.6)
        ui, cam, cube = imgui.Renderer(view, ini=None), scene.Camera(near=0.1, far=50), scene.Mesh.cube(1.0)
        text, ask, pressed = ["", ""], [0], []

        def draw(f):
            fill(f, (0.1, 0.2, 0.3))
            if playing:
                cam.position, cam.target = np.zeros(3), np.array([0.0, 0.0, -1.0])
                r = procgen.renderer()
                r.begin(cam, f)
                r.draw(cube, vr.place((0, -1.5, -4)).astype(np.float32), None, (0.3, 0.4, 0.3, 1))
                r.end()
            ui.new_frame(f)
            imgui.set_next_window_pos((20, 20))
            imgui.set_next_window_size((500, 300))
            imgui.begin("Names")
            for i in (0, 1):
                if ask[0] == i + 1:
                    imgui.set_keyboard_focus_here()
                    ask[0] = 0
                _, text[i] = imgui.input_text(f"name {i}", text[i])
            if imgui.button("Press"):
                pressed.append(1)
            imgui.end()
            ui.render()

        def spot(what):
            p = s.board.panel
            x0, y0, x1, y1 = p.area
            a, b, c, d = dict(s.board.keys.places((x0, y0, x1 - x0, y1 - y0)))[what]
            u, v = ((a + c) / 2 - x0) / (x1 - x0), ((b + d) / 2 - y0) / (y1 - y0)
            return lambda far: p.at[:3, :3] @ ((u - 0.5) * p.wide, (0.5 - v) * p.high(s.size), far) + p.at[:3, 3]

        def tap(what, hand=1):
            """A finger onto a key and back."""
            at = spot(what)
            for far in (0.05, 0.02, -0.004, 0.03, 0.06):
                head.grip[hand] = head.aim[hand] = vr.Pose(at(far) - np.array([0.0, 0.012, -0.105]), np.eye(3))
                yield
                yield

        def steps():
            head.grip[0] = head.grip[1] = head.aim[0] = head.aim[1] = vr.Pose((0.6, -0.9, 0.3), np.eye(3))
            for _ in range(4):
                yield
            check("keys: none with nothing to type", not s.board.open and s.beside == s._cuff, s.beside)
            ask[0] = 1
            for _ in range(5):
                yield
            p = s.board.panel
            check("keys: up with a field", s.board.open and p in s._shown_panels() and p.area is not None)
            check("keys: within reach, facing the eyes", 0.4 < np.linalg.norm(p.at[:3, 3] - s.head.p) < 0.8 and
                  (s.head.p - p.at[:3, 3]) @ p.at[:3, 2] > 0.4, p.at)
            for k, hand in (("Shift", 0), ("h", 1), ("i", 0), ("1!", 1), (" ", 0), ("x", 1), ("Back", 1), ("o", 1)):
                yield from tap(k, hand)
            check("keys: typed by hand", text == ["Hi1 o", ""], text)
            x0, y0, x1, y1 = p.area
            part = picture(s.canvas.texture.id, s.canvas.width, s.canvas.height)[y0:y1, x0:x1]
            check("keys: they're drawn", part[..., :3].max() > 200 and part[..., 3].min() > 240, part.max())
            if os.environ.get("ANDOPY_SHOTS"):
                head.head = vr.Pose((0, 0, 0), vr.turned(0, -25))
                yield
                yield
                from PIL import Image
                fbo = s._target(s.eyes[0])[1]
                g.glBindFramebuffer(g.GL_FRAMEBUFFER, fbo)
                raw = g.glReadPixels(0, 0, 900, 900, g.GL_RGBA, g.GL_UNSIGNED_BYTE)
                g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
                Image.frombytes("RGBA", (900, 900), raw).convert("RGB").transpose(1).save(
                    os.path.join(os.environ["ANDOPY_SHOTS"], f"keyboard{int(playing)}.png"))
                head.head = vr.Pose((0, 0, 0), np.eye(3))
                yield
            # pointed at from further off, both hands
            at = spot("z")(0.0)
            way = np.array([0.05, 0.25, 0.35])
            back = way / np.linalg.norm(way)
            right = np.cross((0, 1, 0), back)
            right /= np.linalg.norm(right)
            pose = vr.Pose(at + way, np.stack([right, np.cross(back, right), back], axis=1))
            head.grip[0] = vr.Pose((0.6, -0.9, 0.3), np.eye(3))
            head.aim[0] = head.grip[0]
            head.grip[1] = head.aim[1] = pose
            yield
            yield
            check("keys: a hand points at one", s.board.key(s.hands[1]) == "z", s.board.key(s.hands[1]))
            head.trigger[1] = 1.0
            yield
            yield
            head.trigger[1] = 0.0
            yield
            yield
            check("keys: and types with the trigger", text[0] == "Hi1 oz" and not pressed, text)
            ask[0] = 2
            for _ in range(4):
                yield
            check("keys: still there for the next field", s.board.open)
            yield from tap("q")
            check("keys: which it types in", text == ["Hi1 oz", "q"], text)
            yield from tap("Enter")
            t = time.perf_counter()
            while time.perf_counter() - t < 0.4:
                yield
            check("keys: gone with the field", not s.board.open and p not in s._shown_panels())
            vr.settings()["keyboard"] = False
            ask[0] = 1
            for _ in range(5):
                yield
            check("keys: not if it isn't wanted", ui.io.want_text_input and not s.board.open)
            vr.settings()["keyboard"] = True
            for _ in range(3):
                s.board.rest()
                yield
            check("keys: nor where there's another", not s.board.open)

        try:
            play(view, steps(), draw)
        finally:
            vr.settings().pop("keyboard", None)


def test_wrist():
    """The display on an arm: lit for a glance; its menu, touched open and worked by the other hand; and on a screen."""
    from andopy_gui import wrist, wristmenu
    view = window()
    vr.settings().update(inside=True, wrist="left")
    head = vr.Pretend(size=(900, 900))
    s = vr.start(view, head, scale=1.6)
    ui, pads, cam = imgui.Renderer(view, ini=None), gamepad.layer(view), scene.Camera(near=0.1, far=50)
    did, values, look = [], {"torch": False, "volume": 3, "pace": "slow", "gold": 7}, [0]
    w, cube = wrist.of(view), scene.Mesh.cube(1.0)
    drag = touch.layer(view).drag((0.0, 0.0, 1.0, 1.0))
    menu = wristmenu.Menu(
        "Gold: {gold}\nTorch = torch\nMore:\n    Jump -> jump high\n    <- bag\n", {"jump": did.append}, values,
        {"bag": lambda: [("A potion", lambda: did.append("potion")), ("An empty tin", None)]}, title="Things")

    def draw(f):
        pads.playing = True
        drag.take()
        cam.position, cam.target = np.zeros(3), np.array([0.0, 0.0, -1.0])
        r = procgen.renderer()
        r.begin(cam, f)
        r.draw(cube, np.diag([4.0, 0.1, 4.0, 1.0]).astype(np.float32) + np.array(
            [[0, 0, 0, 0], [0, 0, 0, -1.3], [0, 0, 0, -3], [0, 0, 0, 0]], np.float32), None, (0.3, 0.4, 0.3, 1))
        r.end()
        ui.new_frame(f)
        if look[0] == 0:
            w.show([("Health", 0.6, (210, 60, 50))], ["Find the lift"],
                   lambda dl, box: dl.add_rect_filled(box[:2], box[2:], imgui.color_u32(0, 1, 0, 1)))
        ui.render()

    def wait(seconds):
        t = s.time
        while s.time - t < seconds:
            yield

    # the left arm across the chest: its hand to the right, its back up to the eyes
    ahead, back = np.array([0.9, 0.1, -0.1]), np.array([0.0, 0.75, 0.66])
    ahead = ahead / np.linalg.norm(ahead)
    back = back - ahead * (back @ ahead)
    back = back / np.linalg.norm(back)
    R = np.stack([-back, np.cross(-ahead, -back), -ahead], axis=1)
    arm = vr.Pose((0.06, -0.27, -0.36), R)

    def press(u, v, panel):
        """The other hand's finger, onto a spot of a panel and back."""
        for far in (0.05, 0.03, -0.004, -0.004, 0.03, 0.06):
            m, high = panel.at, panel.high(s.size)
            tip = m[:3, :3] @ np.array([(u - 0.5) * panel.wide, (0.5 - v) * high, far]) + m[:3, 3]
            pose = vr.Pose(tip - np.array([0.0, 0.012, -0.105]), np.eye(3))
            head.grip[1] = head.aim[1] = pose
            yield
            yield

    def lit(part):
        """How bright a panel's part of the canvas is."""
        x0, y0, x1, y1 = (int(v) for v in part)
        return picture(s.canvas.texture.id, s.canvas.width, s.canvas.height)[y0:y1, x0:x1]

    def shot(name):
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            eye = picture(head.textures[1].id, 900, 900)[..., :3].astype(np.uint8)
            Image.fromarray(eye).save(os.path.join(os.environ["ANDOPY_SHOTS"], name + ".png"))

    def steps():
        head.head = vr.Pose((0, 0, 0), vr.turned(tilt=-35))
        head.grip[1] = head.aim[1] = vr.Pose((0.3, -0.5, -0.2), np.eye(3))
        yield from wait(0.3)
        check("wrist: dark while the arm's down", w.lit < 0.05 and w.face not in s._shown_panels(), w.lit)
        head.grip[0] = head.aim[0] = arm
        yield from wait(0.7)
        check("wrist: lit for a glance", w.lit > 0.9 and w.face in s._shown_panels(), (w.lit, w.face.at))
        check("wrist: and it reads the right way up", w.face.at[0, 0] > 0.8 and w.face.at[1, 1] > 0.3, w.face.at)
        x0, y0, x1, y1 = w.face.area
        check("wrist: beside the game's own canvas", x0 >= s.size[0] and s.canvas.width == s.size[0] + wrist.CUFF)
        green = lit((x1 - 150, y0 + 40, x1 - 40, y1 - 40))
        check("wrist: with its map", green[..., 1].mean() > 200 > 60 > green[..., 0].mean(), green.mean((0, 1)))
        shot("wrist_face")
        yield from press(0.3, 0.5, w.face)
        check("wrist: with no menu, a touch does nothing", not w.open)
        w.menu = menu
        yield
        yield from press(0.3, 0.5, w.face)
        yield from wait(0.5)
        check("wrist: a touch opens the menu", w.open and w.holo in s._shown_panels())
        check("wrist: over the arm, facing the player", w.holo.at[1, 3] > w.face.at[1, 3] + 0.1 and
              (s.head.p - w.holo.at[:3, 3]) @ w.holo.at[:3, 2] > 0.98 * np.linalg.norm(w.holo.at[:3, 3]), w.holo.at)
        shot("wrist_menu")
        check("wrist: the arm's own hand can't press it", s.hands[0].on is None, s.hands[0].on)
        yield from press(0.05, 120 / w.holo.area[3], w.holo)
        check("wrist: a switch", values["torch"] is True, values)
        yield from press(0.3, 166 / w.holo.area[3], w.holo)
        check("wrist: a page in it", menu.at == ["More"], menu.at)
        yield from press(0.3, 93 / w.holo.area[3], w.holo)
        yield from press(0.3, 145 / w.holo.area[3], w.holo)
        check("wrist: a button, and one of the program's", did == ["high", "potion"], did)
        yield from press(0.05, 35 / w.holo.area[3], w.holo)
        check("wrist: and back", menu.at == [] and w.open, menu.at)
        at = w.holo.at[:3, 3].copy()                     # taken hold of from a little way off
        head.grip[1] = head.aim[1] = vr.Pose(at + w.holo.at[:3, 2] * 0.3, w.holo.at[:3, :3])
        yield
        yield
        head.squeeze[1] = 1.0
        yield
        yield
        head.grip[1] = head.aim[1] = vr.Pose(at + w.holo.at[:3, 2] * 0.3 + (0.1, 0, 0), w.holo.at[:3, :3])
        yield
        head.squeeze[1] = 0.0
        yield
        yield
        check("wrist: taken hold of, it's put elsewhere", w.pinned and abs(w.holo.at[0, 3] - at[0] - 0.1) < 0.02,
              (w.pinned, w.holo.at[:3, 3] - at))
        head.grip[0] = head.aim[0] = vr.Pose((-0.2, -0.8, -0.2), np.eye(3))
        yield from wait(1.8)
        check("wrist: and stays, with the arm down", w.open)
        w.toggle(False)
        for _ in range(2):
            head.buttons[0] = {"menu"}
            yield
            head.buttons[0] = {"menu", "second"}
            yield
            yield
            head.buttons[0] = set()
            yield
            yield
            check("wrist: Menu and Y", w.open == (_ == 0), (w.open, _))
        w.toggle(True)
        yield from wait(1.8)
        check("wrist: put away with the arm down", not w.open)
        w.menu, look[0] = None, 1
        yield from wait(0.2)
        check("wrist: gone, when the game has nothing for it", not w.panels())
        w.menu = menu
        w.toggle(True)
        vr.stop(view)
        yield
        yield
        check("wrist: on a screen, a window", w.open and imgui.get_io().display_size[0] == view.size_px[0])

    play(view, steps(), draw)


def test_wrist_in_a_made_game():
    """The Game Maker's first person: health, what to do and a radar on the arm, and the project's own menu."""
    from andopy_gui import wrist
    from andopy_gui.maker import project as proj
    from andopy_gui.maker import runtime
    folder = tempfile.mkdtemp(prefix="andopy-wrist-")
    d = proj.default_data("first_person", "Wrist")
    d["levels"], d["player"]["viewmodel"] = [proj.new_level("The inn", "walkable/tavern", None, 1)], None
    d["levels"][0]["encounters"]["on"] = False
    d["scripts"] = ["scripts/mine.py"]
    os.makedirs(os.path.join(folder, "scripts"))
    with open(os.path.join(folder, "scripts", "mine.py"), "w") as f:
        f.write("def drink(game, what):\n    game.player.gold += 5\n    game.say(what)\n\n\n"
                "def shelf(game):\n    return [('A jug', None)]\n")
    with open(os.path.join(folder, "wrist.menu"), "w") as f:
        f.write("Gold: {gold}\nDrink -> drink ale\nLamp = lamp\nMore:\n    <- shelf\n    Nothing -> nothing\n")
    view = window()
    vr.settings().update(inside=True, wrist="left")
    head = vr.Pretend(size=(320, 320))
    s = vr.start(view, head, scale=1.6)
    game = runtime.Game(proj.Project(d, folder), view, imgui.Renderer(view, ini=None), editor=True)

    def steps():
        head.grip[0] = head.grip[1] = vr.Pose((0.2, -0.3, -0.4), np.eye(3))
        for _ in range(1500):
            if game.state == "play":
                break
            yield
        w = wrist.of(view)
        game.spawn("enemy", tuple(np.asarray(game.player.pos, float) + (0.0, 0.0, -3.0)))
        game.player.health = game.player.max_health / 2
        game.say("The door's open")
        for _ in range(4):
            yield
        check("made: what's wrong in its menu is said", [e for e in game.scripts.errors if "line 6" in e] and
              len(game.scripts.errors) == 1, game.scripts.errors)
        check("made: health on the arm", w.bars[0][0] == "Health" and abs(w.bars[0][1] - 0.5) < 0.05, w.bars)
        check("made: and what's said", [t for t, _ in w.said] == ["The door's open"], w.said)
        blips = game.arm._map_of(s)
        check("made: the foe on the radar", any(c == (214, 62, 52) and 2.0 < math.hypot(a, b) < 4.0
                                                for a, b, c, _ in blips), blips)
        w.toggle(True)
        yield
        yield
        m, gold = w.menu, game.player.gold
        m.does.get("drink")("ale")
        m.set("lamp", True)
        check("made: the script's function, and a flag", game.player.gold == gold + 5 and game.msg == "ale" and
              game.flags.get("lamp") is True and m.words("{gold}") == str(gold + 5), (game.msg, game.flags))
        check("made: and what fills it", m.fills["shelf"]() == [("A jug", None)])
        check("made: it's up", w.open and w.holo in s._shown_panels())
        game.finish()
        yield
        check("made: gone with the game", w.menu is None and not w.open)

    try:
        play(view, steps(), lambda f: game.running and game.frame(f))
    finally:
        vr.stop(view)


def test_belt():
    """Holsters and pouches: guns change places, a medkit's used at the chest, a grenade's thrown, a clip's loaded."""
    from andopy_gui import belt
    view = window()
    s, head = pretend(view)
    pads, cam, got, seen = gamepad.layer(view), scene.Camera(near=0.1, far=50), [], {"lb": 0}
    look = touch.layer(view).drag((0.0, 0.0, 1.0, 1.0))
    gun, wears = procgen.Viewmodel("fps/gun", "pistol"), {}
    I = belt.Item
    wears.update(hip_right=None, shoulder_right=I("rifle", kind="gun"), pouch_1=I("medkit", "2 medkits"),
                 pouch_2=I("grenade", kind="throw"), pouch_3=I("clip", kind="load"))

    def draw(f):
        pads.playing = True
        look.take()
        cam.position, cam.target = np.zeros(3), np.array([0.0, 0.0, -1.0])
        r = procgen.renderer()
        r.begin(cam, f)
        b = belt.of(view)
        if b is not None:
            b.wear(**wears)
            got.extend(b.events)
            seen["shown"] = b.shown()
        gun.draw(r)
        r.end()
        seen["lb"] += "lb" in pads.held

    def to(side, p):
        head.grip[side] = head.aim[side] = vr.Pose(p)

    def steps():
        to(1, (0.2, -0.3, -0.4))
        to(0, (-0.2, -0.3, -0.4))
        for _ in range(12):
            yield
        b = s.belt
        check("it's worn", b is not None and len(seen["shown"]) == 4, seen.get("shown"))
        at = {n: b.place(n)[:3, 3] for n in belt.PLACES}
        check("hips to the sides, pouches ahead", at["hip_right"][0] > 0.15 > -0.15 > at["hip_left"][0] and
              at["pouch_2"][2] < at["hip_left"][2] and -0.8 < at["hip_left"][1] < -0.4, at)
        to(1, at["hip_right"])
        yield
        yield
        head.squeeze[1] = 1.0
        yield
        yield
        head.squeeze[1] = 0.0
        yield
        check("put away", [e[:3] for e in got] == [("holster", 1, "hip_right")], got)
        del got[:]
        to(1, at["shoulder_right"])
        yield
        yield
        head.squeeze[1] = 1.0
        yield
        yield
        yield
        check("drawn, once", [e[:3] for e in got] == [("draw", 1, "shoulder_right")], got)
        head.squeeze[1] = 0.0
        to(1, (0.2, -0.3, -0.4))
        yield
        del got[:]
        for name, end in (("pouch_1", "use"), ("pouch_3", "load")):
            to(0, at[name])
            yield
            yield
            head.squeeze[0] = 1.0
            yield
            yield
            check("it's in the hand", b.held[0] is not None and b.held[0][0] == name, b.held)
            check("and drawn there", any(e[2] == 0 for e in seen["shown"]))
            to(0, (-0.3, -0.35, -0.45))
            t = s.time
            while s.time - t < 0.5:
                yield
            check("not yet", not got, got)
            to(0, tuple((b.waist() @ np.append(belt.CHEST, 1.0))[:3]) if end == "use" else (0.19, -0.32, -0.42))
            yield
            yield
            check(end, [e[:2] for e in got] == [(end, 0)], got)
            head.squeeze[0] = 0.0
            yield
            yield
            del got[:]
        for fast in (False, True):
            to(0, at["pouch_2"])
            yield
            yield
            head.squeeze[0] = 1.0
            yield
            yield
            for k in range(12):
                to(0, (-0.2, -0.3 + (0.01 * k if fast else 0.0), -0.2 - (0.09 * k if fast else 0.0)))
                yield
            head.squeeze[0] = 0.0
            yield
            yield
            if not fast:
                check("put back", not got and b.held[0] is None, got)
        check("thrown", [e[:3] for e in got] == [("throw", 0, "pouch_2")] and got[0][5][2] < -1.0, got)
        check("none of it was the gamepad's", not seen["lb"], seen["lb"])

    play(view, steps(), draw)


def _on_foot(level):
    """A first-person game of one level, in a pretend headset, and a check that it can be jumped about and climbed."""
    from andopy_gui.maker import project as proj
    from andopy_gui.maker import runtime
    d = proj.default_data("first_person", "Feet")
    level["encounters"]["on"] = False
    d["levels"], d["player"]["viewmodel"] = [level], None
    p = proj.Project(d, tempfile.mkdtemp(prefix="andopy-feet-"))
    view = window()
    s, head = pretend(view)
    game = runtime.Game(p, view, imgui.Renderer(view), editor=True)
    done, what = [], level["name"]

    def steps():
        for _ in range(1500):
            if game.state == "play" and game.things.world is not None and game.things.world.hands is not None:
                break
            yield
        me, mode, w = game.player, game.mode, game.things.world
        head.grip[0] = head.grip[1] = vr.Pose((0.2, -0.6, -0.2), np.eye(3))
        yield
        head.buttons[1], top = {"first"}, 0.0
        for _ in range(60):
            yield
            head.buttons[1] = set()
            top = max(top, me.lift)
        check(f"{what}: a jump, and down again", 0.5 < top < 0.75 and me.lift == 0, (top, me.lift))
        c, here, best = mode.climber, me.pos.copy(), None
        for r in np.arange(0.0, 12.0, 0.4):
            for a in np.arange(0.0, 6.28, 0.52 if r else 7.0):
                q = here + (r * np.sin(a), 0, r * np.cos(a))
                low = mode._floor(q) if best is None else None
                if low is None or abs(low - here[1]) > 2.5 or not c._room(np.array([q[0], low + 0.02, q[2]])):
                    continue
                if game.things.blocks is not None:
                    game.things.blocks.step(q)
                eye = np.array([q[0], low + 1.6, q[2]])
                for b in np.arange(0.0, 6.28, 0.39):
                    for y in (1.7, 1.45, 1.2, 1.0):
                        h = np.array([q[0] + 0.5 * np.sin(b), low + y, q[2] + 0.5 * np.cos(b)])
                        got = w.hold(h, 0.1)
                        if best is None and got is not None and got[4] > 60 and got[0].kind == physics.FIXED and \
                                got[2][1] > low + 0.6 and not w.near(h, 0.03) and c._clear(eye, h):
                            best = np.array([q[0], low, q[2]], np.float32), h
        check(f"{what}: there's something to hold", best is not None)
        me.pos = best[0].copy()

        def hand_to(h):
            rel = np.linalg.inv(s.world.origin[:3, :3]) @ (h - me.pos - (0, 1.6, 0))
            head.grip[1] = head.aim[1] = vr.Pose(rel, np.eye(3))
        for _ in range(4):
            hand_to(best[1])
            yield
        head.squeeze[1] = 1.0
        yield
        yield
        check(f"{what}: held", c.held and s.hands[1].shape == "hold", (c.holds, s.hands[1].shape))
        q, low = head.grip[1].p.copy(), float(me.pos[1])
        for k in range(40):
            head.grip[1] = head.aim[1] = vr.Pose(q - (0, 0.6 * (k + 1) / 40, 0), np.eye(3))
            yield
        check(f"{what}: up by it", 0.45 < me.pos[1] - low < 0.75, me.pos[1] - low)
        head.squeeze[1] = 0.0
        for _ in range(120):
            yield
        check(f"{what}: let go", c.on or not c.off, (c.on, c.off, me.pos - best[0]))
        head.stick[0] = (0.0, -1.0)
        for _ in range(240):
            yield
            if not c.off:
                break
        head.stick[0] = (0.0, 0.0)
        check(f"{what}: and back on its own floor", not c.off and abs(me.pos[1] - mode._floor(me.pos)) < 0.05,
              me.pos - best[0])
        done.append(True)

    try:
        play(view, steps(), game.frame)
        check(f"{what}: it all happened", done == [True])
    finally:
        vr.stop(view)


def test_on_foot_in_a_made_game():
    from andopy_gui.maker import project as proj
    _on_foot(proj.new_level("The inn", "walkable/tavern", None, 1))


def test_on_foot_in_blocks():
    from andopy_gui.maker import project as proj
    _on_foot(proj.new_level("The blocky wilds", "voxel/world", "hills", 7, {"size": "medium"}))


def test_belt_in_a_made_game():
    """The Game Maker's first person: the bag's first weapons are in holsters, and a clip's on the belt."""
    from andopy_gui.maker import loot, project as proj
    from andopy_gui.maker import runtime
    from procibattle import gear
    d = proj.default_data("first_person", "Belt")
    d["levels"], d["player"]["viewmodel"] = [proj.new_level("The inn", "walkable/tavern", None, 1)], None
    d["levels"][0]["encounters"]["on"] = False
    view = window()
    s, head = pretend(view)
    game = runtime.Game(proj.Project(d, tempfile.mkdtemp(prefix="andopy-belt-")), view, imgui.Renderer(view),
                        editor=True)

    def steps():
        head.grip[0] = head.grip[1] = vr.Pose((0.2, -0.3, -0.4), np.eye(3))
        for _ in range(1500):
            if game.state == "play":
                break
            yield
        p = game.player
        pistol, rifle, sword = (gear.roll(r, "modern", 1, seed=3) for r in ("pistol", "rifle", "melee"))
        for w in (pistol, rifle, sword):
            loot.take(game, w)
        for _ in range(4):
            yield
        b, mode = game.mode.belt, game.mode
        check("made: worn", b is not None and sorted(b.items) == ["hip_right", "pouch_2", "shoulder_right"],
              b and b.items)

        def grab(side, name):
            head.grip[side] = head.aim[side] = vr.Pose(b.place(name)[:3, 3], np.eye(3))
            yield
            yield
            head.squeeze[side] = 1.0
            yield
            yield

        head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.2, -0.4), np.eye(3))
        yield
        yield from grab(1, "shoulder_right")
        head.squeeze[1] = 0.0
        head.grip[1] = head.aim[1] = vr.Pose((0.2, -0.3, -0.4), np.eye(3))
        yield
        yield
        check("made: the rifle in the hand, the pistol where it was", p.weapon is rifle and p.bag == [sword, pistol] and
              b.items["shoulder_right"].key is pistol, (p.weapon["name"], b.items))
        check("made: they're drawn", len(mode.worn) == 3 and not game.scripts.errors, (mode.worn, game.scripts.errors))
        p.ammo = 1
        yield from grab(0, "pouch_2")
        check("made: a clip in the hand", b.held[0] is not None)
        t = s.time
        while s.time - t < 0.4:
            yield
        head.grip[0] = head.aim[0] = vr.Pose((0.19, -0.33, -0.46), np.eye(3))
        yield
        yield
        yield
        check("made: and in the rifle", p.ammo == rifle["stats"]["magazine"] and b.held[0] is None, (p.ammo, b.held))

    try:
        play(view, steps(), game.frame)
    finally:
        vr.stop(view)


def test_the_hubs_weapons():
    """What's in the hub's bag is in the holsters of a game that was gone into from there: drawn, shot, thrown, put
    away."""
    from andopy_gui import carried
    from andopy_gui.maker import project as proj
    from andopy_gui.maker import runtime
    d = proj.default_data("first_person", "Hub's")
    d["levels"], d["player"]["viewmodel"] = [proj.new_level("The inn", "walkable/tavern", None, 1)], None
    d["levels"][0]["encounters"]["on"] = False
    view = window()
    s, head = pretend(view)
    game = runtime.Game(proj.Project(d, tempfile.mkdtemp(prefix="andopy-carried-")), view, imgui.Renderer(view),
                        editor=True)
    if os.environ.get("ANDOPY_SHOTS"):
        head.sizes = [(900, 900)] * 2 + head.sizes[2:]
    bag = carried.bag()
    bag.things = [carried.weapon("rifle", "cut"), carried.weapon("pistol", "league"), carried.weapon("grenade", "cut")]
    bag.out, was = None, os.environ.get("ANDOPY_HUB")
    os.environ["ANDOPY_HUB"] = "1"

    def rest(side, p=(0.2, -0.3, -0.4)):
        head.grip[side] = head.aim[side] = vr.Pose((p[0] if side else -p[0], *p[1:]), np.eye(3))

    def steps():
        rest(0), rest(1)
        for _ in range(1500):
            if game.state == "play":
                break
            yield
        for _ in range(4):
            yield
        b, arms, p = game.mode.belt, game.mode.arms, game.player
        rifle, pistol, bombs = bag.weapons
        check("hub's: in the holsters", b is not None and {k: v.key["name"] for k, v in b.lent.items() if v} == {
              "shoulder_right": rifle["name"], "hip_right": pistol["name"], "pouch_4": bombs["name"]}, b and b.lent)

        def grab(side, name):
            head.squeeze[side] = 0.0
            head.grip[side] = head.aim[side] = vr.Pose(b.place(name)[:3, 3], np.eye(3))
            yield
            yield
            head.squeeze[side] = 1.0
            yield
            yield
        yield from grab(1, "hip_right")
        check("hub's: the pistol's in the hand", bag.out is pistol and arms.out is pistol, (bag.out, b.lent))
        rest(1)
        eye = p.pos + (0, 1.6, 0)
        ahead = -np.array(s.world.origin)[:3, 2]
        foe = game._make(proj.new_entity("enemy", p.pos + ahead * 1.4, health=60))
        foe.update = lambda dt: None
        game.entities.append(foe)
        for _ in range(3):
            yield
        for _ in range(12):                              # (the hand's put where it points at the foe's middle)
            at = (np.array(s.world.origin) @ np.array([*head.grip[1].p, 1.0]))[:3]
            way = np.linalg.inv(np.array(s.world.origin)[:3, :3]) @ (foe.pos + (0, 0.9, 0) - at)
            z = -way / np.linalg.norm(way)
            x = np.cross((0, 1, 0), z)
            x /= np.linalg.norm(x)
            head.grip[1] = head.aim[1] = vr.Pose(head.grip[1].p, np.stack([x, np.cross(z, x), z], 1))
            yield
            head.trigger[1] = 1.0
            yield
            yield
            head.trigger[1] = 0.0
            for _ in range(6):
                yield
            if foe.health < 60:
                break
        check("hub's: it hurts, and it's a shot less", foe.health < 60 and pistol["shots"] < pistol["full"],
              (foe.health, pistol["shots"], eye))
        check("hub's: and it's seen in the hand", arms._at is not None and float(np.linalg.norm(
            arms._at[:3, 3] - (np.array(s.world.origin) @ np.array([*head.grip[1].p, 1.0]))[:3])) < 0.3, arms._at)
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            pic = picture(head.textures[1].id, *head.sizes[1])
            Image.fromarray(pic[..., :3].astype(np.uint8)).save(os.path.join(os.environ["ANDOPY_SHOTS"], "carried.png"))
        rest(0)
        yield from grab(1, "hip_right")
        head.squeeze[1] = 0.0
        for _ in range(3):
            yield
        check("hub's: put back", bag.out is None and b.lent["hip_right"] is not None, (bag.out, b.lent))
        rest(1)
        yield
        yield from grab(1, "pouch_4")
        n, was_ = bombs["shots"], foe.health             # (it's right before the hand: it may go off at once)
        far, then = 0.0, s.time
        for i in range(8):                               # (at 3 m/s, however long a frame takes)
            far, then = far + 3.0 * min(0.1, s.time - then), s.time
            head.grip[1] = head.aim[1] = vr.Pose((0.2, -0.2 + 0.5 * far, -0.3 - 0.85 * far), np.eye(3))
            if i == 6:
                head.squeeze[1] = 0.0
            yield
        check("hub's: a grenade's thrown", bombs["shots"] == n - 1 and
              (foe.health < was_ or any(q[3] is bombs for q in arms.bolts)), (bombs["shots"], arms.bolts))
        t = s.time
        while arms.bolts and s.time - t < 6.0:
            yield
        check("hub's: and goes off", not arms.bolts and not game.scripts.errors, game.scripts.errors)

    try:
        play(view, steps(), game.frame)
    finally:
        os.environ.pop("ANDOPY_HUB")
        if was is not None:
            os.environ["ANDOPY_HUB"] = was
        bag.things, bag.out = [], None
        bag.keep()
        vr.stop(view)


def test_things_in_a_made_game():
    """A Game Maker level through a headset: its things have weight, hands take them by the grip, foes mind them."""
    from andopy_gui.maker import project as proj
    from andopy_gui.maker import runtime
    d = proj.default_data("first_person", "Hands")
    lv = proj.new_level("The inn", "walkable/tavern", None, 1)
    lv["encounters"]["on"] = False
    d["levels"], d["player"]["viewmodel"] = [lv], None
    p = proj.Project(d, tempfile.mkdtemp(prefix="andopy-hands-"))
    view = window()
    s, head = pretend(view)
    game = runtime.Game(p, view, imgui.Renderer(view), editor=True)
    done = []

    def hand_to(place):
        """The right hand to a place in the level."""
        q = np.linalg.inv(s.world.origin) @ np.array([*place, 1.0])
        head.grip[1] = head.aim[1] = vr.Pose(q[:3], np.eye(3))

    def steps():
        for _ in range(900):
            if game.state == "play" and game.things.world is not None and game.things.world.hands is not None:
                break
            yield
        t = game.things
        check("it's played inside", t.world is not None and t.world.hands is not None, (game.state, s.world.kind))
        names = {x.name for x in t.loose}
        check("the stools are loose, the bar isn't", "bar stool" in names and "bar counter" not in names, names)
        check("all at rest", all(x.body.asleep for x in t.loose))
        me = game.player.pos.copy()
        coin = game._make(proj.new_entity("pickup", me + (1.4, 0, 1.0), gold=5))
        cup = {"asset": "items/consumable", "variant": None}
        mug = game._make(proj.new_entity("prop", me + (0, 1.2, 0), model=cup))
        foe = game._make(proj.new_entity("enemy", me + (0, 0, 2.0), health=30))
        foe.update = lambda dt: None
        game.entities += [coin, mug, foe]
        yield
        yield
        body = mug.body
        check("a prop to pick up", body is not None and body.mass < 10, body)
        hand_to(body.matrix[:3, 3])
        for _ in range(8):
            yield
        hand_to(mug.body.matrix[:3, 3])
        yield
        head.squeeze[1] = 1.0
        yield
        yield
        right = t.world.hands[1]
        check("the grip takes it", right.held is body, right.held)
        check("it's no other button", "rb" not in gamepad.layer(view).held, gamepad.layer(view).held)
        hand_to(me + (0.1, 1.4, 0.4))
        for _ in range(25):
            yield
        check("it comes along", np.linalg.norm(body.p - (me + (0.1, 1.4, 0.4))) < 0.25, body.p - me)
        check("and so does the entity", near(mug.pos, body.p, 0.02))
        was = foe.health
        for k in range(5):
            hand_to(me + (0.0, 1.35, 0.1 + 0.3 * k))
            yield
        head.squeeze[1] = 0.0
        for _ in range(40):
            yield
        check("let go", right.held is None and np.linalg.norm(body.p - me) > 1.0, body.p - me)
        check("the foe felt it", foe.health < was, (was, foe.health))
        gold = game.player.gold
        hand_to(coin.pos + (0, 0.35, 0))
        for _ in range(6):
            yield
        check("gold by hand", game.player.gold == gold + 5, game.player.gold)
        s.step_in(False)
        yield
        yield
        check("nothing of it on the big screen", game.things.world is None and mug.body is None)
        done.append(True)

    try:
        play(view, steps(), game.frame)
    finally:
        game.finish()
    check("all of it ran", done)
    check("no errors in the game", not game.scripts.errors, game.scripts.errors[:2])


def test_a_buildings_things():
    """What stands loose in a building of the player's own can be taken in a level, in its own colours; on a screen it's
    part of the house."""
    from andopy_gui.maker import project as proj
    from andopy_gui.maker import runtime
    from procibattle import joinery
    b = joinery.Building("den", {"oak": ("boards", (0.5, 0.3, 0.2)), "red": ("paint", (0.8, 0.1, 0.1))})
    b.floor((0, 0, 0), (5, 0.2, 5), "oak")
    b.box((0.6, 0.2, 0.6), (0.3, 0.4, 0.3), "red", name="bed")     # (loose_parts would leave one of that name)
    b.kit("kitbash/pipe", (-1, 0.2, 0.5), name="pipe")
    b.box((1.5, 0.2, -1), (0.3, 0.3, 0.3), "oak", name="step")
    b.prop("bed")
    b.prop("pipe")
    d = proj.default_data("first_person", "Den")
    lv = proj.new_level("The inn", "walkable/tavern", None, 1)
    lv["encounters"]["on"] = False
    lv["entities"].append(proj.new_entity("building", (60.0, 0.0, 0.0), yaw=90.0,
                                          model={"asset": "mine/den", "variant": None, "seed": 0}))
    d["levels"], d["player"]["viewmodel"] = [lv], None
    folder = tempfile.mkdtemp(prefix="andopy-den-")
    os.makedirs(os.path.join(folder, "models"))
    with open(os.path.join(folder, "models", "den.py"), "w") as f:
        f.write(b.text())
    proj.load_models(folder)
    view = window()
    s, head = pretend(view)
    game = runtime.Game(proj.Project(d, folder), view, imgui.Renderer(view), editor=True)
    done = []

    def steps():
        for _ in range(1500):
            if game.state == "play" and game.things.world is not None and game.things.world.hands is not None:
                break
            yield
        t, level = game.things, game.level
        mine = {x.name: x for x in t.loose if x.name in ("bed", "pipe", "step")}
        check("those that are loose", set(mine) == {"bed", "pipe"}, mine)
        at = mine["bed"].home[:3, 3]
        check("where they were put", near(at, (60.6, 0.4, -0.6), 0.02), at)
        check("in its own colours", mine["bed"].layout != t.loose[0].layout, mine["bed"].layout)
        check("its walls are drawn without them", level.static.triangles < t._still.triangles,
              (level.static.triangles, t._still.triangles))
        check("at rest", mine["bed"].body.asleep)
        me = game.player
        me.pos = np.array([at[0] - 0.9, 0.2, at[2]], np.float32)
        for _ in range(5):
            yield

        def hand_to(p):
            q = np.linalg.inv(s.world.origin) @ np.array([*p, 1.0])
            head.grip[1] = head.aim[1] = vr.Pose(q[:3], np.eye(3))
        for _ in range(8):
            hand_to(at)
            yield
        head.squeeze[1] = 1.0
        for _ in range(3):
            hand_to(at)
            yield
        right = t.world.hands[1]
        check("it's taken", right.held is mine["bed"].body, right.held)
        for k in range(30):
            hand_to(at + (0, min(0.8, k * 0.04), 0))
            yield
        check("and comes along", mine["bed"].body.p[1] > at[1] + 0.6, mine["bed"].body.p)
        head.squeeze[1] = 0.0
        for _ in range(150):
            yield
        check("and falls to the floor again", abs(mine["bed"].body.p[1] - at[1]) < 0.2, mine["bed"].body.p)
        s.step_in(False)
        yield
        yield
        check("whole again on a screen", t.world is None and level.static is not None and not t.loose)
        done.append(True)

    try:
        play(view, steps(), game.frame)
    finally:
        game.finish()
    check("all of it ran", done)
    check("no errors in the game", not game.scripts.errors, game.scripts.errors[:2])


def test_doors_by_hand():
    """Doors, cupboards and lids go with the hand that has hold of them, or pushes."""
    from andopy_gui.maker import project as proj
    from andopy_gui.maker import runtime
    d = proj.default_data("first_person", "Doors")
    lv = proj.new_level("The house", "walkable/medieval", None, 1)
    lv["encounters"]["on"] = False
    d["levels"], d["player"]["viewmodel"] = [lv], None
    view = window()
    s, head = pretend(view)
    game = runtime.Game(proj.Project(d, tempfile.mkdtemp(prefix="andopy-doors-")), view, imgui.Renderer(view),
                        editor=True)
    done = []

    def steps():
        for _ in range(1500):
            if game.state == "play" and game.things.world is not None and game.things.world.hands is not None:
                break
            yield
        me, things = game.player, game.things
        game.entities[:] = [e for e in game.entities if e.kind not in ("npc", "enemy", "animal")]
        kinds = [x.data["part"].split("/")[-1] for x in things._doors]
        check("there are doors and cupboards", len(kinds) > 2 and any("door_l" in k for k in kinds), kinds)

        def hand_to(p, side=1):
            rel = np.linalg.inv(s.world.origin[:3, :3]) @ (np.asarray(p, float) - s.world.origin[:3, 3])
            head.grip[side] = head.aim[side] = vr.Pose(rel, np.eye(3))

        def stand(x, away=1.3):
            """In front of one, on the side that it opens to."""
            free = x.at(0.0)[:3, :3] @ ((x.lo + x.hi) / 2) + x.at(0.0)[:3, 3]
            out = x.at(x.ends[1] * 0.3)
            out = out[:3, :3] @ ((x.lo + x.hi) / 2) + out[:3, 3] - free
            out[1] = 0
            out /= np.linalg.norm(out)
            me.pos = np.array([free[0], me.pos[1], free[2]], np.float32) + np.float32(out * away)
            return out

        def edge(x, value, r=0.0):
            """A place on its far edge, r out from its middle, at a value."""
            q = (x.lo + x.hi) / 2
            along = next(i for i in range(3) if i != x.across and abs(x.axis[i]) < 0.7)
            q[along] = (x.lo if abs(x.lo[along]) > abs(x.hi[along]) else x.hi)[along] * 0.85
            q[x.across] += r
            m = x.at(value)
            return m[:3, :3] @ q + m[:3, 3]

        x = next(x for x in things._doors if x.data["part"].endswith("door_l"))
        stand(x)
        for _ in range(90):
            yield
        check("a cupboard doesn't open by itself", x.share == 0, x.share)
        hand_to(edge(x, 0.0))
        yield
        yield
        head.squeeze[1] = 1.0
        yield
        yield
        check("a hand takes hold of it", x.hold[1] is not None and s.hands[1].shape == "hold",
              (x.hold, s.hands[1].shape))
        for k in range(30):
            hand_to(edge(x, x.ends[1] * 0.6 * (k + 1) / 30))
            yield
        t = s.time
        while s.time - t < 0.3:
            yield
        check("and it goes along", abs(x.share - 0.6) < 0.03 and abs(x.data["open"] - x.share) < 1e-6, x.share)
        check("with the hand on it", np.linalg.norm((s.world.origin @ s.hands[1].at)[:3, 3] - edge(x, x.value)) < 0.03,
              s.hands[1].at)
        head.squeeze[1] = 0.0
        yield
        hand_to(me.pos + (0, 1.2, 0))
        for _ in range(60):
            yield
        check("it stays where it's left", 0.4 < x.share < 0.8 and x.hold[1] is None, x.share)

        x = max((x for x in things._doors if x.kind == "door" and not x.data["part"].endswith(("door_l", "door_r"))),
                key=lambda x: x.hi[1] - x.lo[1])
        stand(x, 1.4)                                    # (it opens to here: it's pushed from the other side)
        for _ in range(90):
            yield
        check("nor does a door", x.share < 0.02, x.share)
        out = stand(x, -1.3)
        way = 1 if (x.matrix[:3, :3][:, x.across] @ out) > 0 else -1
        for k in range(50):
            hand_to(edge(x, 0.0, way * (-0.5 + 0.9 * k / 50)))
            yield
        pushed = x.share
        check("an open hand pushes it", pushed > 0.1, pushed)
        hand_to(me.pos + (0, 1.2, 0))
        for _ in range(90):
            yield
        check("and it swings on", x.share > pushed + 0.01, (pushed, x.share))
        x.data["open"] = x.data["target"] = 0.0
        x.data["locked"] = "key"
        yield
        yield
        for k in range(40):
            hand_to(edge(x, 0.0, way * (-0.5 + 0.9 * k / 40)))
            yield
        check("a locked one doesn't move", x.share == 0, x.share)
        done.append(True)

    try:
        play(view, steps(), game.frame)
    finally:
        vr.stop(view)
    check("all of it ran", done)
    check("no errors in the game", not game.scripts.errors, game.scripts.errors[:2])


def test_drawers():
    """A desk's drawers slide, and what's put in one goes with it."""
    from andopy_gui.maker import project as proj
    from andopy_gui.maker import runtime
    d = proj.default_data("first_person", "Drawers")
    lv = proj.new_level("The office", "walkable/modern", None, 1)
    lv["encounters"]["on"] = False
    d["levels"], d["player"]["viewmodel"] = [lv], None
    view = window()
    s, head = pretend(view, samples=1)
    game = runtime.Game(proj.Project(d, tempfile.mkdtemp(prefix="andopy-drawers-")), view, imgui.Renderer(view),
                        editor=True)
    done = []

    def steps():
        for _ in range(1500):
            if game.state == "play" and game.things.world is not None and game.things.world.hands is not None:
                break
            yield
        me, things = game.player, game.things
        game.entities[:] = [e for e in game.entities if e.kind not in ("npc", "enemy", "animal")]
        check("there are drawers", len(things.drawers) > 10, len(things.drawers))
        near = min(things.drawers, key=lambda x: abs(x.base[1, 3] - me.pos[1] - 0.6) +
                   0.1 * np.linalg.norm(x.base[:3, 3] - me.pos))
        x, out = near, near.base[:3, :3] @ near.axis
        front = x.base[:3, 3] + x.base[:3, :3] @ np.array([0.0, x.hi[1] * 0.6, 0.02])

        def hand_to(p, side=1):
            rel = np.linalg.inv(s.world.origin[:3, :3]) @ (np.asarray(p, float) - s.world.origin[:3, 3])
            head.grip[side] = head.aim[side] = vr.Pose(rel, np.eye(3))

        me.pos = np.float32((front[0] + out[0] * 0.8, me.pos[1], front[2] + out[2] * 0.8))
        for _ in range(5):
            yield
        hand_to(front)
        yield
        yield
        head.squeeze[1] = 1.0
        yield
        yield
        check("a hand takes hold of it", x.hold[1] is not None, things.leaves.near(front))
        for k in range(20):
            hand_to(front + out * 0.3 * (k + 1) / 20)
            yield
        t = s.time
        while s.time - t < 0.2:
            yield
        check("it slides", abs(x.value - 0.3) < 0.02, x.value)
        head.squeeze[1] = 0.0
        yield
        hand_to(me.pos + (0, 1.5, 0))
        ball = things.world.free(physics.Ball(0.03), front + out * 0.16, 0.2)
        t = s.time
        while s.time - t < 0.8:
            yield
        check("it holds what's put in it", ball.p[1] > x.base[1, 3] and ball.p[1] < front[1], (ball.p, front))
        was = x.value
        for k in range(40):                              # pushed shut with the flat of a hand
            hand_to(front + out * (0.5 - 0.5 * k / 40))
            yield
        check("a push shuts it", x.value < 0.1 < was, (was, x.value))
        rel = ball.p - x.matrix[:3, 3]
        check("with that inside", abs(rel @ out) < x.hi[2] - x.lo[2] and ball.p[1] > x.base[1, 3], rel)
        done.append(True)

    try:
        play(view, steps(), game.frame)
    finally:
        vr.stop(view)
    check("all of it ran", done)
    check("no errors in the game", not game.scripts.errors, game.scripts.errors[:2])


class _Climbing:
    """Two pretend hands that go up a cliff of the Game Maker's climbing mode, as somebody's would."""

    def __init__(self, game, s, head):
        self.game, self.s, self.head = game, s, head
        self.rel = [np.array((-0.2, -0.5, -0.3)), np.array((0.2, -0.5, -0.3))]

    def eye(self):
        return np.asarray(self.game.hands.at, float) + (0, 1.6, 0)

    def hand(self, i, rel=None):
        """Puts a hand at a place from the eyes, in the world's axes."""
        if rel is not None:
            self.rel[i] = np.array(rel, float)
        q = np.linalg.inv(self.s.world.origin[:3, :3]) @ self.rel[i]
        self.head.grip[i] = self.head.aim[i] = vr.Pose(q, np.eye(3))

    def reach(self, i, at, frames=8):
        """Moves a free hand to a place in the world, and takes hold."""
        self.head.squeeze[i] = 0.0
        a = self.rel[i].copy()
        for k in range(1, frames + 1):
            self.hand(i, a + (at - self.eye() - a) * k / frames)
            yield
        self.hand(i, at - self.eye())
        self.head.squeeze[i] = 1.0
        yield
        yield

    def pull(self, i, to, frames=14):
        """Pulls on a hand that holds: it goes to there from the eyes, or rather they go."""
        a = self.rel[i].copy()
        for k in range(1, frames + 1):
            self.hand(i, a + (np.array(to) - a) * k / frames)
            yield

    def stand(self, x):
        """Walks along a ledge, facing the wall."""
        c = self.game.hands
        for _ in range(400):
            d = x - self.eye()[0]
            if abs(d) < 0.12 and c.on and not c.slack.any():
                break
            self.head.stick[0] = (max(-1.0, min(1.0, d * 3)) if c.on else 0.0, 0.0)
            yield
        self.head.stick[0] = (0.0, 0.0)
        yield

    def up(self, holds, top):
        """From where it stands, by these holds, on to the ledge at top."""
        c, crag = self.game.hands, self.game.crag
        yield from self.stand(float(np.clip(holds[0][0], -3.4, 3.4)))
        i, xs = 1, [h[0] for h in holds]
        ways = [(x, y) for x, y, _ in holds] + [(xs[-1], top)]
        for x, y in ways:
            q = crag.grips[crag.good | (y == top)]
            d = np.hypot(q[:, 0] - x, (q[:, 1] - y) * 1.5)
            at = q[d.argmin()]
            for _ in range(6):                           # (nearer first, if it's out of reach)
                if np.linalg.norm(at - self.eye()) < 0.80:
                    break
                if c.on:
                    yield from self.stand(at[0])
                    break
                yield from self.pull(1 - i, self.rel[1 - i] - (0, 0.14, 0), 6)
            yield from self.reach(i, at)
            if c.holds[i] is None:
                self.missed.append((x, y))
                self.head.squeeze[i] = 0.0
                continue
            self.head.squeeze[1 - i] = 0.0
            yield from self.pull(i, (0.12 if i else -0.12, -1.0 if y == top else -0.25, -0.34))
            i = 1 - i
        self.head.squeeze[0] = self.head.squeeze[1] = 0.0
        for _ in range(60):
            yield
            if c.on and not c.slack.any():
                break

    missed = ()


def test_climbing_game():
    """The Game Maker's climbing mode: up a cliff by hand, over its ledges, a fall, a hand that tires, and the bell."""
    from andopy_gui.maker import climb_play
    from andopy_gui.maker import project as proj
    d = proj.default_data("climb", "Up")
    proj.climb_settings(d)["climbs"][0].update(seed=3, tall=10.0, grade=2, rock="sandstone", ledges=[5.0])
    folder = tempfile.mkdtemp(prefix="andopy-climb-")
    os.makedirs(os.path.join(folder, "scripts"))
    with open(os.path.join(folder, "scripts", "seen.py"), "w") as f:
        f.write("seen = []\n" + "".join(f"def {n}(game, *a):\n    seen.append(({n!r}, *a[-1:]))\n" for n in (
            "on_climb", "on_grip", "on_slip", "on_ledge", "on_crystal", "on_fall", "on_climb_won")))
    d["scripts"] = ["scripts/seen.py"]
    view = window()
    s, head = pretend(view)
    if os.environ.get("ANDOPY_SHOTS"):
        head.sizes = [(900, 900)] * 2 + head.sizes[2:]
    game = climb_play.Climbs(proj.Project(d, folder), view, imgui.Renderer(view), editor=True)
    done, pictures = [], {}

    big, whole = ("wall", "rest", "trees", "valley"), {}

    def plain(on):
        """The scenery's only drawn for the pictures: it takes a while without a graphics card."""
        for n in big:
            whole.setdefault(n, getattr(game.place, n))
            setattr(game.place, n, game.place.frame if on else whole[n])
        game.place.near = on

    def eye_picture(name):
        plain(False)
        yield
        yield
        pictures[name] = picture(head.textures[1].id, *head.sizes[1])
        plain(True)

    def steps():
        for _ in range(900):
            if game.state == "play" and game.world is not None and game.world.hands is not None:
                break
            yield
        plain(True)
        c, crag, run, bot = game.hands, game.crag, game.run, _Climbing(game, s, head)
        bot.missed = []
        for _ in range(20):
            yield
        check("you stand on the ground, facing the cliff", c.on and abs(c.p[1]) < 0.05 and s.world.kind == "inside" and
              s.world.origin[2, 2] > 0.99, (c.p, s.world.kind))
        check("the clock waits for a hand on the rock", run.took == 0.0 and not run.started)
        bot.hand(1, (0.2, 0.2, -0.3))                    # a squeeze at nothing holds nothing
        head.squeeze[1] = 1.0
        yield
        yield
        check("air's no hold", not c.held)
        head.squeeze[1] = 0.0
        yield
        first = [h for h in crag.route if h[1] < 5.0]
        yield from bot.up(first, 5.0)
        check("up on the first ledge", c.on and abs(c.p[1] - 5.0) < 0.1 and run.ledge == 1,
              (c.p, run.ledge, bot.missed))
        check("nothing was out of reach", not bot.missed, bot.missed)
        for _ in range(3):
            yield
        yield from eye_picture("ledge")
        rest = [h for h in crag.route if h[1] > 5.0]     # a fall: backwards, off the ledge
        was = run.falls
        head.stick[0] = (0.0, -1.0)
        for _ in range(300):
            if run.falls > was:
                break
            yield
        head.stick[0] = (0.0, 0.0)
        for _ in range(60):
            yield
        check("a fall ends on the last ledge", run.falls == was + 1 and c.on and abs(c.p[1] - 5.0) < 0.1,
              (run.falls, c.p))
        yield from bot.up(rest, crag.top)
        check("up at the top", c.on and abs(c.p[1] - crag.top) < 0.1 and run.ledge == 2, (c.p, run.ledge, bot.missed))
        check("not won yet", run.state == "climbing" and game.stars == {})
        yield from bot.stand(game.bell[0])
        head.stick[0] = (0.0, 1.0)
        for _ in range(240):
            if c.p[2] - game.bell[2] < 0.62:
                break
            yield
        head.stick[0] = (0.0, 0.0)
        yield
        yield from eye_picture("top")
        bell = np.array(game.place.bell_middle(game.bell)) - bot.eye()
        for k in range(16):                              # a swing at it
            bot.hand(1, bell + (0, 0, 0.5 - 0.5 * k / 15))
            yield
        check("the bell's rung, and that's it done", run.state == "won" and game.stars.get("Climb 1", 0) >= 1,
              (run.state, game.stars, bell))
        for _ in range(150):
            yield
        check("and there's an end to it", game.over)
        done.append(True)

    try:
        play(view, steps(), game.frame)
    finally:
        vr.stop(view)
    check("the climb was all climbed", done)
    check("no errors in its script", not game.scripts.errors, game.scripts.errors[:2])
    seen = game.scripts.modules["seen.py"].seen if game.scripts.modules else []
    names = [e[0] for e in seen]
    check("the script heard of it all", {"on_climb", "on_grip", "on_ledge", "on_fall", "on_climb_won"} <= set(names) and
          [e[1] for e in seen if e[0] == "on_ledge"] == [1, 2], set(names))
    for name, p in pictures.items():
        check(f"there's a picture from {name}", len(np.unique((p[::8, ::8, :3] // 16).reshape(-1, 3), axis=0)) > 40)
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            Image.fromarray(p[..., :3].astype(np.uint8)).save(os.path.join(os.environ["ANDOPY_SHOTS"], f"{name}.png"))


class _InTheBackrooms:
    """Two pretend hands that do what there is to do in the Game Maker's backrooms mode, as somebody's would."""

    def __init__(self, game, s, head):
        self.game, self.s, self.head = game, s, head
        self.at = [np.array((-0.25, -0.5, -0.2)), np.array((0.25, -0.5, -0.2))]
        for i in (0, 1):
            self.hand(i)

    def hand(self, i, rel=None):
        """Puts a hand at a place from the eyes, in the room's axes."""
        if rel is not None:
            self.at[i] = np.array(rel, float)
        self.head.grip[i] = self.head.aim[i] = vr.Pose(self.at[i], np.eye(3))

    def to(self, i, at, frames=6):
        """Moves a hand to a place in the world."""
        turn = self.s.world.origin[:3, :3]
        a = self.at[i].copy()
        for k in range(1, frames + 1):
            b = np.linalg.inv(turn) @ (np.asarray(at, float) - self.game.hands.base())
            self.hand(i, a + (b - a) * k / frames)
            yield

    def grab(self, i, on=True):
        self.head.squeeze[i] = 1.0 if on else 0.0
        yield
        yield

    def lit(self):
        """Waits till the eyes are open and the rooms are there."""
        for _ in range(3000):
            r = self.game.run
            if self.game.dim < 0.02 and self.game.place.ready(r.x, r.z, 1):
                return
            time.sleep(0.004)
            yield

    def find(self, kind, off=0.62):
        """Stands them before something of a kind, the nearest there is. Its Use."""
        from andopy_gui.maker import backrooms
        r = self.game.run
        w = r.world
        goals = [tuple(q["at"]) for q in w.goals]
        for a in range(400):
            spots = [(c, q) for c in w.recipes for q in w.plan(*c).spots if q["kind"] == kind
                     and not r.k.get((c, q["id"])) and q["id"] not in r.taken.get(c, ())]
            if spots:
                break
            size = w.cell * 32                           # (on to where it was put, or anywhere)
            c = goals[a % len(goals)] if goals and a < 4 else (a, 0)
            w.walk([((c[0] + 0.5) * size, (c[1] + 0.5) * size)])
        size = w.cell * 32
        c, q = min(spots, key=lambda v: math.hypot((v[0][0] + 0.5) * size - r.x, (v[0][1] + 0.5) * size - r.z))
        m = backrooms.frame_of(w, c, q)
        r.x, r.z = (m[:3, :3] @ (0.0, 0.0, off) + m[:3, 3])[[0, 2]]
        r.yaw, r.y = math.atan2(m[0, 2], m[2, 2]), w.floor(r.x, r.z)
        w.walk([(r.x, r.z)])
        r.lurkers.clear()
        r.wait = 1e9
        self.game.hands.reset()
        self.frame = m
        yield from self.lit()
        for _ in range(20):                              # (there may be something to be pushed aside by)
            yield

    def use(self, kind):
        """The nearest thing of a kind, as the rules have it."""
        r = self.game.run
        got = [u for u in r.usable(r.x, r.z, 2.4) if u.kind == kind]
        return min(got, key=lambda u: math.hypot(u.at[0] - r.x, u.at[2] - r.z)) if got else None


def test_backrooms_game():
    """The Game Maker's backrooms mode: the torch, a wheel, a door, a drawer, a locker, things thrown and drunk, and
    a way out up a ladder, all by hand."""
    from andopy_gui.maker import backrooms, backrooms_play
    from andopy_gui.maker import project as proj
    d = proj.default_data("backrooms", "Under")
    spec = proj.backrooms_settings(d)["wanders"][0]
    spec.update(seed=3, levels=["yellow", "tunnels", "offices"], size=1, creatures=0, anchor_first=True, outages=False)
    view = window()
    s, head = pretend(view)
    if os.environ.get("ANDOPY_SHOTS"):
        head.sizes = [(900, 900)] * 2 + head.sizes[2:]
    game = backrooms_play.Wanders(proj.Project(d, tempfile.mkdtemp(prefix="andopy-backrooms-")), view,
                                  imgui.Renderer(view), editor=True)
    game.clock = lambda: 1000.0
    done = []

    def eye_picture(name):
        yield
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            p = picture(head.textures[1].id, *head.sizes[1])
            Image.fromarray(p[..., :3].astype(np.uint8)).save(os.path.join(os.environ["ANDOPY_SHOTS"], f"{name}.png"))

    def steps():
        for _ in range(3000):
            if game.state == "play" and game.stage is not None:
                break
            yield
        r, bot = game.run, _InTheBackrooms(game, s, head)
        yield from bot.lit()
        check("a headset's in the backrooms", s.world.kind == "inside" and game.wear is not None, s.world.kind)
        yield from eye_picture("vr_yellow")

        # the torch, off the hip
        yield from bot.to(0, game.hands._hip()[:3, 3])
        yield from bot.grab(0)
        check("the torch is in the hand", game.hands.held[0] is not None and game.hands.held[0].what == "torch")
        bot.hand(0, (-0.2, -0.3, -0.35))
        head.trigger[0] = 1.0
        yield
        yield
        head.trigger[0] = 0.0
        yield
        at, way = game.hands.torch()
        ahead = -(s.world.origin[:3, :3] @ (0.0, 0.0, 1.0))
        check("its button puts it on, and it shines where it points", r.torch and near(way, ahead, 0.01),
              (r.torch, way))
        yield from eye_picture("vr_torch")
        yield from bot.grab(0, False)
        check("let go of, it's on the hip again", game.hands.held[0] is None)

        # a loose thing: picked up, and thrown
        r.lying.append(backrooms.Thing("loose", game.hands.base() + ahead * 0.5 - (0, 0.6, 0), which=4))
        r.lying[-1].still = True
        yield from bot.to(1, r.lying[-1].p + (0, 0.05, 0))
        yield from bot.grab(1)
        check("something's picked up", game.hands.held[1] is not None and game.hands.held[1].what == "loose"
              and not r.lying, game.hands.held)
        bot.hand(1, (0.2, 0.0, 0.0))
        yield
        began = time.perf_counter()
        for k in range(1, 5):                            # (four metres a second, however slowly it's drawn)
            far = 4.0 * (time.perf_counter() - began)
            bot.hand(1, (0.2, 0.0, -far - 0.05))
            if k == 4:
                head.squeeze[1] = 0.0
            yield
        yield
        check("and thrown the way the arm went", len(r.lying) == 1 and r.lying[0].v @ ahead > 1.0,
              [t.v for t in r.lying])

        # a wheel, hand over hand
        r.enter("tunnels")
        game._open(r)
        yield from bot.find("valve")
        u = bot.use("valve")
        check("a wheel's within reach", u is not None and abs(u.at[1] - r.y - 1.12) < 0.05, u and u.at)
        f, n = bot.frame, r.works
        for turn in range(8):
            for k in range(0, 9):
                a = math.radians(60 - 18 * k)
                rim = f[:3, :3] @ (0.17 * math.cos(a), 1.12 + 0.17 * math.sin(a), 0.14) + f[:3, 3]
                yield from bot.to(1, rim, 1)
                if k == 0:
                    yield from bot.grab(1)
            if turn == 1:
                yield from eye_picture("vr_valve")
            yield from bot.grab(1, False)
            if r.works > n:
                break
        check("and turned", r.works == n + 1 and turn > 1, (r.works, turn, r.k))

        # up the ladder
        r.works = r.level.need
        r._ask()
        yield from bot.find("hatch")
        f, y = bot.frame, 1.55
        side = 1
        for _ in range(12):
            up = r.y
            yield from bot.to(side, f[:3, :3] @ (0.14, 0.0, 0.14) + f[:3, 3] + (0, up + y - f[1, 3], 0))
            yield from bot.grab(side)
            if game.hands.held[side] is None:
                break
            head.squeeze[1 - side] = 0.0
            a = bot.at[side].copy()
            for k in range(1, 9):
                bot.hand(side, a - (0, 0.055 * k, 0))
                yield
            if _ == 1:
                yield from eye_picture("vr_ladder")
            if r.next is not None:
                break
            side = 1 - side
        check("hand over hand, out of the hatch", r.next is not None and r.next[0] == "offices", (r.next, r.y))
        head.squeeze[0] = head.squeeze[1] = 0.0
        for _ in range(3000):
            if r.level.name == "offices" and game.dim < 0.02:
                break
            time.sleep(0.004)
            yield
        check("on the next level", r.level.name == "offices")
        yield from eye_picture("vr_offices")

        # a drawer
        yield from bot.find("drawers", 0.75)
        u = bot.use("drawers")
        yield from bot.to(1, u.at)
        yield from bot.grab(1)
        yield from bot.to(1, u.at + bot.frame[:3, :3] @ (0, 0, 0.42), 20)
        check("a drawer's pulled out", r.k.get(u.id, 0) > 0.8, (r.k, u.id))
        yield from eye_picture("vr_drawer")
        yield from bot.grab(1, False)

        # a locker to hide in, and out of it with a push
        yield from bot.find("locker", 0.7)
        u = bot.use("locker")
        yield from bot.to(1, u.at)
        yield from bot.grab(1)
        for k in range(1, 26):
            yield from bot.to(1, bot.frame[:3, :3] @ r.handle("locker", k / 25) + bot.frame[:3, 3], 1)
        yield
        yield from bot.grab(1, False)
        check("into a locker", r.hidden is not None, (r.k, u.id))
        for _ in range(30):
            yield
        yield from eye_picture("vr_locker")
        yield from bot.grab(1)
        yield from bot.grab(1, False)
        check("and out again", r.hidden is None and not r.world.solid(r.x, r.z))

        # an anchor from the belt, and a drink
        r.bag["drink"], r.nerves = 1, 0.4
        yield
        b = game.hands.belt
        check("what's in the bag is on the belt", {q.key for q in b.items.values()} >= {"drink", "anchor"}, b.items)
        done.append(True)

    play(view, steps(), game.frame)
    check("all of it was tried", bool(done))
    check("nothing went wrong in it", not game.scripts.errors, game.scripts.errors)


def test_backrooms_walking():
    """Nobody's head is ever quite still: the stick goes on taking them where they look."""
    from andopy_gui.maker import backrooms_play
    from andopy_gui.maker import project as proj
    d = proj.default_data("backrooms", "Walks")
    spec = proj.backrooms_settings(d)["wanders"][0]
    spec.update(seed=3, levels=["yellow"], size=1, creatures=0, outages=False)
    view = window(160, 100)
    s, head = pretend(view)
    head.sizes = [(96, 96)] * len(head.sizes)
    game = backrooms_play.Wanders(proj.Project(d, tempfile.mkdtemp(prefix="andopy-backrooms-")), view,
                                  imgui.Renderer(view), editor=True)
    game.clock = lambda: 1000.0
    seen = {}

    def steps():
        for _ in range(3000):
            if game.state == "play" and game.stage is not None:
                break
            yield
        r, bot = game.run, _InTheBackrooms(game, s, head)
        yield from bot.lit()
        x, z, path, off, n = r.x, r.z, 0.0, [], 0
        head.stick[0] = (0.0, 1.0)
        began = r.took
        while r.took - began < 1.6:
            n += 1
            head.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(6.0 * math.sin(n * 0.06) + 0.4 * (-1) ** n, -5.0))
            was = r.x, r.z
            yield
            path += math.dist(was, (r.x, r.z))
            way = s.world.origin[:3, :3] @ -s.head.R[:, 2]
            off.append(abs(math.remainder(math.atan2(-way[0], -way[2]) - r.yaw, 2 * math.pi)))
        head.stick[0], head.head = (0.0, 0.0), vr.Pose()
        seen.update(path=path, gone=math.hypot(r.x - x, r.z - z), off=math.degrees(max(off[3:])), frames=n)

    play(view, steps(), game.frame)
    check("they walk straight on", seen["path"] > 1.0 and seen["gone"] > 0.9 * seen["path"], seen)
    check("the way they look", seen["off"] < 3.0, seen)


def test_backrooms_pools():
    """The backrooms' two places without a number, in a headset: swimming with one's arms, looking up from under the
    water, a ladder out of it; balls to wade in, and the slide."""
    from andopy_gui.maker import backrooms_play
    from andopy_gui.maker import project as proj
    d = proj.default_data("backrooms", "Aside")
    spec = proj.backrooms_settings(d)["wanders"][0]
    spec.update(seed=3, levels=["yellow"], size=1, creatures=0, outages=False)
    view = window()
    s, head = pretend(view)
    if os.environ.get("ANDOPY_SHOTS"):
        head.sizes = [(900, 900)] * 2 + head.sizes[2:]
    game = backrooms_play.Wanders(proj.Project(d, tempfile.mkdtemp(prefix="andopy-backrooms-")), view,
                                  imgui.Renderer(view), editor=True)
    game.clock = lambda: 1000.0
    done = []

    def eye_picture(name):
        yield
        if os.environ.get("ANDOPY_SHOTS"):
            from PIL import Image
            p = picture(head.textures[1].id, *head.sizes[1])
            Image.fromarray(p[..., :3].astype(np.uint8)).save(os.path.join(os.environ["ANDOPY_SHOTS"], f"{name}.png"))

    def steps():
        for _ in range(3000):
            if game.state == "play" and game.stage is not None:
                break
            yield
        r, bot = game.run, _InTheBackrooms(game, s, head)
        yield from bot.lit()
        r.enter("pools")
        game._open(r)
        yield from bot.lit()
        yield from eye_picture("vr_pools")
        yield from bot.find("ladder", 1.2)
        w = r.world
        r.y = r.level.water - 1.5
        for _ in range(20):
            yield
        check("they float in a pool", r.swims and not r.under, (r.y, r.swims))
        yield from eye_picture("vr_pools_swim")

        # strokes: from out before them back to their sides, a second or so of it each
        r.push[:] = 0.0
        turn = s.world.origin[:3, :3]
        ahead = turn @ (0.0, 0.0, -1.0)
        x, z, swum = r.x, r.z, 0.0
        for stroke in range(3):
            for i, side in ((0, -1), (1, 1)):
                bot.hand(i, (side * 0.15, -0.30, -0.60))
            yield
            head.squeeze[0] = head.squeeze[1] = 1.0
            began = time.perf_counter()
            while True:
                k = min(1.0, (time.perf_counter() - began) / 0.5)
                for i, side in ((0, -1), (1, 1)):
                    bot.hand(i, (side * (0.15 + 0.35 * k), -0.35, -0.60 + 0.65 * k))
                yield
                swum = max(swum, float(r.push @ ahead))
                if k >= 1:
                    break
            head.squeeze[0] = head.squeeze[1] = 0.0
            yield
        gone = (r.x - x) * ahead[0] + (r.z - z) * ahead[2]
        check("arms that pull through the water carry them ahead", swum > 0.3 and gone > 0.05, (swum, gone))

        # under it, looking up
        yield from bot.find("ladder", 1.2)
        for _ in range(4):
            r.y, r.push[:] = -2.6, 0.0
            yield
        check("under the water", r.under and game.eyes()[1] < r.level.water - 0.4, game.eyes())
        yield from eye_picture("vr_pools_under")

        # out up the ladder
        yield from bot.find("ladder", 0.45)
        r.y = r.level.water - 1.5
        for _ in range(10):
            yield
        u = bot.use("ladder")
        check("a ladder's within reach", u is not None, r.y)
        yield from bot.to(1, u.at)
        yield from bot.grab(1)
        yield from bot.grab(1, False)
        check("and up it, out of the pool", not r.swims and abs(r.y) < 0.35 and w.depth(r.x, r.z) < 0.2, r.y)

        # the playrooms, and down the slide
        r.enter("playrooms")
        game._open(r)
        yield from bot.lit()
        yield from eye_picture("vr_playrooms")
        head.buttons[1] = {"second"}                     # (B's no crouch in here: nobody could see that they were)
        yield
        yield
        head.buttons[1] = set()
        yield
        check("no button makes them creep", not r.crouched and not game.crouch)
        was, most = r.y, r.y
        head.buttons[1] = {"first"}
        for _ in range(12):
            yield
            most = max(most, r.y)
        head.buttons[1] = set()
        check("A jumps, as it does everywhere", most > was + 0.15, (was, most))
        for _ in range(60):
            yield
        head.head = vr.Pose((0.0, -0.5, 0.0))            # low down, as they are in a chair: they can still jump
        for _ in range(4):
            yield
        low, was, most = r.crouched, r.y, r.y
        head.buttons[1] = {"first"}
        for _ in range(12):
            yield
            most = max(most, r.y)
        head.buttons[1], head.head = set(), vr.Pose()
        check("and from low down", low and most > was + 0.15, (low, was, most))

        # in among the balls, by somebody who sits: with the stick pushed halfway they still get on
        w = r.world
        x, z = next(((c[0] * 32 + i + 0.5) * w.cell, (c[1] * 32 + j + 0.5) * w.cell) for c in w.recipes
                    for p in [w.plan(*c)] for i in range(4, 28) for j in range(4, 28)
                    if (p.what[i - 3:i + 4, j - 3:j + 4] == 0).all() and p.floor[i - 3:i + 4, j - 3:j + 4].max() < -0.6
                    and p.floor[i, j] > -0.7)
        r.x, r.z, r.y = x, z, w.floor(x, z)
        head.head = vr.Pose((0.0, -0.6, 0.0))
        for _ in range(4):
            yield
        yield from bot.lit()
        r.x, r.z, r.y, took, pops = x, z, w.floor(x, z), r.took, 0
        head.stick[0] = (0.0, 0.55)
        while r.took - took < 2.0:
            yield
            pops = max(pops, len(game.pops.all))
        head.stick[0] = (0.0, 0.0)
        gone = math.hypot(r.x - x, r.z - z)
        check("they wade through the balls, sitting", r.crouched and 0.7 < gone < 2.4, (r.crouched, gone))
        check("and some jump up about them", 1 <= pops <= backrooms_play.POPS, pops)
        yield from eye_picture("vr_pit")
        head.head = vr.Pose()
        for _ in range(60):
            yield
        yield from bot.find("slide", 1.4)
        yield from eye_picture("vr_slide")
        yield from bot.find("slide", 0.9)
        u = bot.use("slide")
        yield from bot.to(1, u.at)
        yield from bot.grab(1)
        yield from bot.grab(1, False)
        for _ in range(10):
            yield
        check("into the slide", r.state == "funrooms" and game.down, r.state)
        if os.environ.get("ANDOPY_SHOTS"):               # (what the other levels look like from in there)
            r.state, r.shut = "in", 0.0
            for name in ("garage", "tunnels", "bricks", "hotel"):
                r.enter(name)
                game._open(r)
                yield from bot.lit()
                yield from eye_picture("vr_" + name)
        done.append(True)

    play(view, steps(), game.frame)
    check("all of it was tried there", bool(done))
    check("nothing went wrong in it there", not game.scripts.errors, game.scripts.errors)


def test_strokes():
    """Arms that pull through water: ahead for a stroke, next to nothing for its way back or out of the water."""
    from andopy_gui import afoot

    class Hand:
        here, busy, held = True, False, {"grip"}

        def __init__(self, speed, high=-0.3):
            self.speed, self.grip = np.array(speed, float), vr.Pose((0.2, high, -0.4))

    def after(speed, high=-0.3, seconds=0.5):
        a, n = afoot.Strokes(), int(seconds * 72)
        for _ in range(n):
            v = a.step(1 / 72, [Hand(speed, high)], np.eye(3), (0, 0, -1), lambda q: q[1] < 0)
        return a, v

    a, v = after((0, 0, 1.2))
    check("strokes: a pull takes you ahead", v[2] < -0.8 and abs(v[0]) < 1e-9, v)
    back, w = after((0, 0, -1.2))
    check("strokes: its way back hardly undoes it", 0 < w[2] < 0.15 * -v[2], (v, w))
    check("strokes: none in the air", not after((0, 0, 1.2), 0.2)[1].any())
    check("strokes: a hand that's still does nothing", not after((0, 0, 0.3))[1].any())
    check("strokes: a pull down takes you up", after((0, 1.2, 0))[1][1] < -0.8 < 0.8 < after((0, -1.2, 0))[1][1])
    for _ in range(72 * 4):
        v = a.step(1 / 72, [], np.eye(3), (0, 0, -1), lambda q: True)
    check("strokes: water slows you", -0.05 < v[2] < 0, v)


def test_weightless_in_a_made_game():
    """The Game Maker's level where nothing weighs anything: drifting, pulled along by a hand, let go of, a kick off;
    and the same on a screen, with the stick."""
    from andopy_gui.maker import project as proj
    from andopy_gui.maker import runtime
    d = proj.default_data("first_person", "Adrift")
    d["levels"], d["player"]["viewmodel"] = [proj.new_level("The inn", "walkable/tavern", None, 1)], None
    d["levels"][0]["encounters"]["on"] = False
    d["levels"][0]["environment"]["gravity"] = "none"
    view = window()
    s, head = pretend(view)
    game = runtime.Game(proj.Project(d, tempfile.mkdtemp(prefix="andopy-adrift-")), view, imgui.Renderer(view),
                        editor=True)
    done = []

    def steps():
        ahead_of(head, 1, 0.2, -0.5, -0.2)
        ahead_of(head, 0, -0.2, -0.5, -0.2)
        for _ in range(1500):
            if game.state == "play" and game.things.world is not None and game.things.world.hands is not None:
                break
            yield
        p, w = game.player, game.things.world
        floor = float(p.pos[1])
        for _ in range(30):
            yield
        c = game.mode.climber
        check("adrift: up off the floor by itself", c.adrift and c.off and p.pos[1] > floor + 0.03, (p.pos, floor))
        loose = [t.body for t in game.things.loose]
        was = np.array([b.p for b in loose])
        for _ in range(20):
            yield
        moved = np.linalg.norm(np.array([b.p for b in loose]) - was, axis=1)
        check("adrift: what's loose drifts too", len(loose) > 5 and np.median(moved) > 0.01, moved)

        c.v[:], best = 0.0, None                         # something that can be held, near where one can be
        for x in np.arange(p.pos[0] - 4, p.pos[0] + 4, 0.4):
            for z in np.arange(p.pos[2] - 4, p.pos[2] + 4, 0.4):
                feet = np.array((x, floor + 0.3, z))
                if best is not None or game.level.grid.node_at(x, floor, z) is None or not c._room(feet):
                    continue
                for a in np.arange(0, 6.28, 0.785):
                    q = feet + (0, 1.1, 0) + np.array((math.sin(a), 0.0, math.cos(a))) * 0.5
                    got = w.hold(q, 0.08)
                    if best is None and got is not None and got[4] > 60 and got[0].kind != physics.FREE and \
                            c._clear(feet + (0, 1.6, 0), q, 0.12):
                        best = feet, q
        check("adrift: there's something to hold", best is not None)
        feet, q = best
        c.p, c.v[:] = feet.copy(), 0.0

        def to(q):
            rel = np.linalg.inv(s.world.origin[:3, :3]) @ (np.asarray(q) - c.p - (0, 1.6, 0))
            ahead_of(head, 1, *rel)
        for _ in range(3):
            c.v[:] = 0.0
            to(q)
            yield
        head.squeeze[1] = 1.0
        yield
        yield
        check("adrift: a hand has hold of it", c.held, (feet, q))
        a, was = head.grip[1].p.copy(), c.p.copy()
        for k in range(12):                              # down with the hand: up with the rest
            ahead_of(head, 1, *(a - (0, 0.05 * (k + 1), 0)))
            yield
        check("adrift: pulled along by it", 0.3 < c.p[1] - was[1] < 0.7, c.p - was)
        head.squeeze[1] = 0.0
        yield
        yield
        v = c.v.copy()
        check("adrift: and on, once it's let go of", not c.held and v[1] > 0.1, v)
        for _ in range(300):
            yield
            if c.v[1] < 0.1:
                break
        check("adrift: a ceiling stops that", c.v[1] < 0.02 and c.p[1] < game.level.bounds[1][1], (c.v, c.p))
        head.buttons[1] = {"first"}
        yield
        yield
        head.buttons[1] = set()
        yield
        look = -s.world.origin[:3, 2]
        check("adrift: a kick off it, the way you look", c.v @ look > 1.0, (c.v, look))
        vr.stop(view)
        for _ in range(4):
            yield
        check("adrift: on a screen as well", game.things.world is not None and game.things.world.hands is None and
              game.mode.climber is not None and game.mode.climber.off)
        c = game.mode.climber
        c.v[:] = 0.0
        for _ in range(10):
            c.step(0.1, c.p, (0, 0, 1), (0, 1.0, 0), False)
        check("adrift: jets push you", c.v[1] > 0.4 or c.landed or c.p[1] > floor + 0.5, (c.v, c.p))
        done.append(True)

    play(view, steps(), game.frame)
    check("adrift: all of it was tried", done)
    check("adrift: nothing went wrong in it", not game.scripts.errors, game.scripts.errors)


def test_climbing_rules():
    """The climbing mode's clock, hands, falls and stars, without a window."""
    from andopy_gui.maker import climb
    from andopy_gui.maker import project as proj
    spec = proj.climb_settings(proj.default_data("climb", "Up"))["climbs"][0]
    spec.update(tall=10.0, need=1, falls=1)
    c = climb.wall(spec)
    run = climb.Run(spec, c)
    check("nothing's wrong with it", climb.check(spec, c) == [], climb.check(spec, c))
    run.step(1.0)
    check("no hurry till you've begun", run.took == 0.0)
    slipped, t = [], 0.0
    while not slipped and t < 60:
        slipped, t = run.step(0.1, (9.0, None)), t + 0.1
    check("a small edge is held for its time", slipped == [0] and abs(t - 9.0) < 0.2, t)
    run.step(4.0, (None, math.inf))
    check("and a rest does a hand good", run.tired[0] == 0.0, run.tired)
    check("no bell without the crystal", not run.ring() and run.state == "climbing")
    check("a crystal's to be had", run.touch(run.gem(0)) == [0] and run.touch(run.gem(0)) == [])
    y, out = c.shelves[0]
    check("a ledge counts once", run.stood((0.0, y, out - 0.3)) == 1 and run.stood((0.2, y, out - 0.3)) is None)
    run.stood((0.2, y - 0.08, out))                      # (a foot that's on its way down off it)
    check("and a fall ends there", run.fell()[1] == y and run.state == "climbing")
    again = climb.Run(spec, c, json.loads(json.dumps(run.kept())))
    check("it's kept", again.kept() == run.kept())
    check("rung", run.ring() and run.state == "won" and climb.stars(spec, run) == 2 + (len(c.crystals) == 1),
          climb.feats(spec, run))
    again.fell()
    check("one fall too many", again.state == "lost")
    check("a hold out of reach is noticed", climb.check(dict(spec, need=0, holds=[[0, 1.4, "jug"]]))[0].startswith(
        "there's no way up past"))
    check("nonsense is too", climb.problems(dict(spec, grade=9)) and climb.problems(dict(spec, hour="tea")))


def test_quads_turn_right():
    """The hands' models are right-handed, so that a left one's the mirror of it, and point ahead."""
    from procibattle.hifi import controls
    a = controls.hand("point")
    end = a["pos"][a["pos"][:, 2].argmax()]
    check("the finger's where a touch is", near(end[:2], controls.TIP[:2], 0.012) and
          math.isclose(end[2], controls.TIP[2], abs_tol=0.012), end)


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]

if __name__ == "__main__":
    for t in parts.chosen(TESTS):
        try:
            t()
            print("done", t.__name__)
        except Exception:
            traceback.print_exc()
            failures.append(t.__name__)
    print("FAILED: " + ", ".join(failures) if failures else "all passed")
    sys.exit(bool(failures))
