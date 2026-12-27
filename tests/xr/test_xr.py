"""Tests andopy_gui.vr: the native OpenXR layer (andopy_xr.c) against a runtime made for the tests (fake_runtime.c,
which takes note of what a real one would refuse), and with a pretend headset the hands, panels and gamepad.

Run: python tests/xr/test_xr.py [test names]  (exits nonzero on failure; needs Mesa, as tests/games does)
"""
import ctypes
import json
import math
import os
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
OUT = tempfile.mkdtemp(prefix="andopy-xr-")
XR, FAKE = os.path.join(OUT, "libandopy_xr.so"), os.path.join(OUT, "libfake_runtime.so")

for lib, src in ((XR, os.path.join(CPP, "andopy_xr.c")), (FAKE, os.path.join(HERE, "fake_runtime.c"))):
    subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", "-std=gnu11", "-Wall", "-Wextra",
                    "-Werror", "-Wno-missing-field-initializers", "-fvisibility=hidden", "-I" + CPP, src, "-o", lib, "-ldl", "-lm"],
                   check=True)
os.environ["ANDOPY_XR_LIB"] = XR
sys.path[:0] = [os.path.join(ROOT, "tests", "games"), os.path.join(ROOT, "tests")]

import harness  # noqa: E402
import parts  # noqa: E402
import tkinter as tk  # noqa: E402
import numpy as np  # noqa: E402
from andopy_gui import gamepad, gl, touch, vr  # noqa: E402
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
        check("a busy hand's buttons aren't the gamepad's", not pads.held, pads.held)
        s.before = None
        head.trigger[1] = 0.0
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
