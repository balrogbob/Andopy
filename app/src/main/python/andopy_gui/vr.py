"""Virtual reality, through OpenXR: a Meta Quest on its own, or a PC's headset (SteamVR, Virtual Desktop, Meta's link).

Every game that runs with gl.run() can be played in a headset as it is: its picture is on a big screen in front of you,
the hands' controllers are a gamepad, and pointing at the picture (or touching it) is a finger on it.

    left hand: stick, X, Y, trigger (LT), grip (LB), stick press (LS)       right hand: the same, A, B, RT, RB, RS
    Menu: Start as it's let go; while it's held, the right stick is the d-pad and A is Select
    Menu held for a second: the way out (quit, the big screen, or back to the PC's window)

In menus, and in games that know nothing of gamepads, the trigger presses what the hand points at. In play, a game
that does know them has every stick and button to itself; one played with a pointer (strategy) has the hand for it, the
left stick for the wheel and the right one to pan. A real gamepad works too, in place of the hands or with them.

A 3D game's world is all round you; Menu + B puts it on the screen, and again steps back in. Its HUD is on glasses, in
play, and its menus are on a screen in front of you. On foot, you aim by looking and the right stick turns you
(andopy_gui.stereo has how, and what a game may say about it).

    ANDOPY_VR=1 andopy run game.py        (or "andopy run --vr game.py"; ANDOPY_VR=pretend needs no headset)

A game made for it draws the world round the player instead:

    stage = vr.start(view)                # None, with the reason in vr.why, if there's no headset
    stage.scene = draw_world              # draw_world(eye), for each eye, after the game's own draw(frame)
    stage.panels = [vr.Panel(area=(0, 0, 640, 480), at=vr.place((0.4, -0.3, -0.6), tilt=-30), wide=0.4)]

draw(frame) still runs once a frame, and draws what's flat: the HUD, the menus. That's the canvas, frame.width by
frame.height with nothing behind it, and each Panel shows a part of it somewhere: a floating window, a screen in a
cockpit, or (head=True) glasses that go along with the head. Panels are pointed at and touched like the big screen.

Places are in metres, in the seat's space: x right, y up, z back, from where the head is when the player sits at ease.

    eye.view, eye.projection(near, far)   # 4x4 matrices, as numpy has them (rows first), from the seat's space
    eye.position, eye.width, eye.height   # the framebuffer is bound, and the viewport set
    stage.head                            # a Pose: p (where), R (3x3: its right, up and back as columns), matrix
    stage.hands[0], stage.hands[1]        # left and right: grip and aim Poses, trigger, squeeze, stick, held, pressed
    hand.busy = True                      # this frame it's holding something of the game's: its trigger and grip aren't
                                          # a gamepad's (hand.steers = True: nor are its stick and its buttons)
    stage.hands[1].buzz(0.5, 0.03)        # how hard, how long
    stage.leaving = game.save             # called before the player quits from in there; vr.quit(view) does it too

vr.keep(glasses=43) is how much of the view (degrees, top to bottom) a game's HUD takes: a lens blurs farther out; and
vr.keep(low=0.22) how far below the middle it is, in its own heights. In a cockpit it's on the glass
before the seat, and stays there; what marks things out there (scene.sights) is all across the view.
"""

import ctypes
import json
import math
import os
import sys
import time
import types

import numpy as np

from andopy_gui import _platform, afar, blink, blows, body, ears, gamepad, handling, handson, posture, rumble, stereo
from andopy_gui.gl._frame import Frame

__all__ = ["start", "stage", "stop", "quit", "wanted", "available", "why", "place", "Pose", "Hand", "Panel", "Eye",
           "Stage", "Pretend", "XrError"]

FINGER = -78                                             # the hand's finger on the touch layer
CANVAS = (1280, 800)
PAD_NAMES = {                                            # what the hands' buttons are to a game that knows gamepads
    "a": "A", "b": "B", "x": "X", "y": "Y", "lb": "Left grip", "rb": "Right grip", "lt": "Left trigger",
    "rt": "Right trigger", "ls": "Left stick press", "rs": "Right stick press", "start": "Menu", "select": "Menu + A",
    "up": "Menu + right stick up", "down": "Menu + right stick down", "left": "Menu + right stick left",
    "right": "Menu + right stick right", "pointer": "Trigger"
}
LONG = 0.9                                               # seconds the menu button's held for the way out
why = ""                                                 # why start() gave None


class XrError(RuntimeError):
    """There's no headset to be had, or it has gone."""


# --------------------------------------------------------------------------- places

def turn_of(q):
    """A quaternion (x, y, z, w) as a 3x3 matrix."""
    x, y, z, w = q
    n = x * x + y * y + z * z + w * w
    s = 2.0 / n if n > 0 else 0.0
    return np.array([[1 - s * (y * y + z * z), s * (x * y - z * w), s * (x * z + y * w)],
                     [s * (x * y + z * w), 1 - s * (x * x + z * z), s * (y * z - x * w)],
                     [s * (x * z - y * w), s * (y * z + x * w), 1 - s * (x * x + y * y)]])


def turned(yaw=0.0, tilt=0.0, roll=0.0):
    """A 3x3 matrix from degrees: yaw to the left, tilt up, roll to the left."""
    a, b, c = (math.radians(v) for v in (yaw, tilt, roll))
    Y = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    X = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    Z = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return Y @ X @ Z


def place(p, yaw=0.0, tilt=0.0, roll=0.0):
    """A 4x4 matrix: at p, turned by degrees. A Panel there faces +z, towards someone at the origin."""
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = turned(yaw, tilt, roll), p
    return m


def back_from(m):
    """The way back from a 4x4 matrix that turns and moves."""
    out = np.eye(4)
    out[:3, :3] = m[:3, :3].T
    out[:3, 3] = -m[:3, :3].T @ m[:3, 3]
    return out


class Pose:
    """Where something is (p) and how it's turned (R). ahead: the way it faces."""

    __slots__ = ("p", "R")

    def __init__(self, p=(0.0, 0.0, 0.0), R=None):
        self.p = np.array(p, float)
        self.R = np.eye(3) if R is None else np.asarray(R, float)

    @classmethod
    def of(cls, seven):
        return cls(seven[:3], turn_of(seven[3:7]))

    @property
    def matrix(self):
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = self.R, self.p
        return m

    @property
    def ahead(self):
        return -self.R[:, 2]

    def __repr__(self):
        return f"<Pose at {np.round(self.p, 3).tolist()} facing {np.round(self.ahead, 2).tolist()}>"


# --------------------------------------------------------------------------- the headset, by way of andopy_xr.c

class _HandC(ctypes.Structure):
    _fields_ = [("here", ctypes.c_int32), ("buttons", ctypes.c_int32), ("grip", ctypes.c_float * 7),
                ("aim", ctypes.c_float * 7), ("trigger", ctypes.c_float), ("squeeze", ctypes.c_float),
                ("stick", ctypes.c_float * 2)]


class _FrameC(ctypes.Structure):
    _fields_ = [("state", ctypes.c_int32), ("draw", ctypes.c_int32), ("recentred", ctypes.c_int32),
                ("floor", ctypes.c_float), ("time", ctypes.c_double), ("period", ctypes.c_double),
                ("head", ctypes.c_float * 7), ("eye", ctypes.c_float * 7 * 2), ("fov", ctypes.c_float * 4 * 2),
                ("hand", _HandC * 2)]


PANEL = 6                                                # the pictures of the panel the headset shows itself
BUTTON_BITS = {"first": 1, "second": 2, "stick": 4, "menu": 8}
_lib = None


def _native():
    global _lib
    if _lib is None:
        lib = _platform.load_library("andopy_xr", "ANDOPY_XR_LIB", XrError)
        F, IP = ctypes.c_float, ctypes.POINTER(ctypes.c_int)
        for name, res, args in (("axr_error", ctypes.c_char_p, []), ("axr_runtime", ctypes.c_char_p, []),
                                ("axr_headset", ctypes.c_char_p, []), ("axr_ready", ctypes.c_int, []),
                                ("axr_srgb", ctypes.c_int, []), ("axr_frame_size", ctypes.c_int, []),
                                ("axr_open", ctypes.c_int, [ctypes.c_char_p] * 3),
                                ("axr_start", ctypes.c_int, [F, ctypes.c_int, ctypes.c_int]),
                                ("axr_size", None, [ctypes.c_int, IP, IP]), ("axr_rate", F, [F]),
                                ("axr_way", ctypes.c_int, [ctypes.c_int]), ("axr_by", ctypes.c_char_p, []),
                                ("axr_frame", ctypes.c_int, [ctypes.POINTER(_FrameC)]),
                                ("axr_take", ctypes.c_uint, [ctypes.c_int]), ("axr_give", None, [ctypes.c_int]),
                                ("axr_part", None, [F]), ("axr_masks", ctypes.c_int, []),
                                ("axr_mask", ctypes.c_int, [ctypes.c_int, ctypes.POINTER(F), ctypes.c_int]),
                                ("axr_show", ctypes.c_int, [F, F]),
                                ("axr_panel_start", ctypes.c_int, [ctypes.c_int, ctypes.c_int]),
                                ("axr_panel", None, [ctypes.POINTER(F), F, F]),
                                ("axr_buzz", None, [ctypes.c_int, F, F, F]),
                                ("axr_controller", ctypes.c_char_p, [ctypes.c_int]), ("axr_close", None, [])):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = res, args
        if lib.axr_frame_size() != ctypes.sizeof(_FrameC):
            raise XrError("andopy_xr is of another version")
        _lib = lib
    return _lib


def _manifests():
    """Where the active OpenXR runtime's description may be, best first (as the OpenXR loader looks for it)."""
    if os.environ.get("XR_RUNTIME_JSON"):
        yield os.environ["XR_RUNTIME_JSON"]
        return
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Khronos\OpenXR\1") as key:
                yield winreg.QueryValueEx(key, "ActiveRuntime")[0]
        except OSError:
            pass
        return
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    dirs = [home] + (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":") + ["/usr/local/etc", "/etc",
                                                                                     "/usr/local/share", "/usr/share"]
    for d in dirs:
        for name in (f"active_runtime.{os.uname().machine}.json", "active_runtime.json"):
            yield os.path.join(d, "openxr", "1", name)


def runtime():
    """(the active OpenXR runtime's library, the function that makes the agreement with it), or raises XrError."""
    if _platform.on_android():
        return "libopenxr_loader.so", ""
    for path in _manifests():
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                about = json.load(f)["runtime"]
            lib = about["library_path"]
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise XrError(f"{path} doesn't say where the headset's program is ({e})") from None
        if ("/" in lib or "\\" in lib) and not os.path.isabs(lib):
            lib = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(path)), lib))
        return lib, (about.get("functions") or {}).get("xrNegotiateLoaderRuntimeInterface", "")
    raise XrError("no OpenXR runtime is set up: start SteamVR, Virtual Desktop or Meta's program, and choose it as the "
                  "active OpenXR runtime in its settings")


class _OpenXR:
    """The real headset."""

    pretend = False

    def __init__(self, scale=1.0, foveation=2, warp=False):
        self.lib = lib = _native()
        path, name = runtime()
        wants = os.environ.get("ANDOPY_XR_WAY", "").strip().lower()
        ways = {"gl": (0,), "d3d": (1,)}.get(wants) or ((0,) if sys.platform != "win32" else
                                                       (1, 0) if lib.axr_way(0) else (0, 1))
        trouble = []
        for way in ways:                                 # by OpenGL, or Direct3D where the driver won't have that
            lib.axr_way(way)
            opened = not lib.axr_open(os.fsencode(path), name.encode(), b"Andopy")
            if opened and not lib.axr_start(scale, foveation, warp):
                break
            trouble.append(lib.axr_error().decode("utf-8", "replace"))
            lib.axr_close()
            if not opened and "can't show" not in trouble[-1]:
                raise XrError(trouble[-1])
        else:
            raise XrError("; and the other way: ".join(trouble))
        self.by = lib.axr_by().decode()                  # "OpenGL", "Direct3D" or "Direct3D, through memory"
        if way:
            print("vr: the headset gets its pictures by", self.by, file=sys.stderr)
        self.name = lib.axr_headset().decode("utf-8", "replace") or "headset"
        self.runtime = lib.axr_runtime().decode("utf-8", "replace")
        self.sizes = [self._size(k) for k in range(6)]
        self.srgb = bool(lib.axr_srgb())
        self.now = _FrameC()

    def _size(self, which):
        w, h = ctypes.c_int(), ctypes.c_int()
        self.lib.axr_size(which, ctypes.byref(w), ctypes.byref(h))
        return w.value, h.value

    def _fine(self, r):
        if r:
            raise XrError(self.lib.axr_error().decode("utf-8", "replace"))

    def frame(self):
        self._fine(self.lib.axr_frame(ctypes.byref(self.now)))
        return self.now

    def take(self, which):
        return self.lib.axr_take(which)

    def give(self, which):
        self.lib.axr_give(which)

    def part(self, much):
        self.lib.axr_part(much)

    @property
    def masks(self):
        return self.lib.axr_masks()

    def mask(self, which):
        """What an eye's lens hides of its picture, as triangles: (n, 3, 2), right and up a metre ahead of it."""
        n = self.lib.axr_mask(which, None, 0)
        out = np.zeros(n, np.float32)
        if n and self.lib.axr_mask(which, out.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), n) != n:
            n = 0
        return out[:n - n % 6].reshape(-1, 3, 2)

    def panel_start(self, wide, high):
        """Whether the headset shows a flat panel itself, of so many pixels: what's drawn into take(PANEL)."""
        return not self.lib.axr_panel_start(wide, high)

    def panel(self, at, wide, high):
        """Where that is this frame, behind the eyes' pictures: a 4x4 matrix, and metres."""
        self.lib.axr_panel((ctypes.c_float * 7)(*_seven(at[:3, 3], at[:3, :3])), wide, high)

    def show(self, near=0.1, far=100.0):
        self._fine(self.lib.axr_show(near, far))

    def buzz(self, hand, hard, seconds, rate=0.0):
        self.lib.axr_buzz(hand, hard, seconds, rate)

    def rate(self, want=0.0):
        return self.lib.axr_rate(want)

    def close(self):
        self.lib.axr_close()


def _seven(p, R):
    """A place and a 3x3 matrix, as seven numbers."""
    w = math.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2])) / 2
    x = math.copysign(math.sqrt(max(0.0, 1 + R[0, 0] - R[1, 1] - R[2, 2])) / 2, R[2, 1] - R[1, 2])
    y = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] + R[1, 1] - R[2, 2])) / 2, R[0, 2] - R[2, 0])
    z = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] - R[1, 1] + R[2, 2])) / 2, R[1, 0] - R[0, 1])
    return (*p, x, y, z, w)


class Pretend:
    """A headset that isn't there, for tests and for making a game without one: head and hands go where they're put
    (vr.stage(view).headset.head = Pose(...)), or script(headset, seconds), if there's one, puts them each frame."""

    pretend, runtime, name, srgb = True, "none", "Pretend headset", False
    script = None                                        # for every one: vr.Pretend.script = staticmethod(func)
    panels, sheet, where = True, None, None              # whether it shows a panel itself; that, and where it is
    masks, hidden = 1, None                              # hidden: what the lenses hide, two of what mask() gives

    def __init__(self, size=(960, 960), **_):
        self.sizes = [tuple(size)] * 2 + [(0, 0)] * 4
        self.head, self.apart, self.n, self.over = Pose(), 0.063, 0, False
        self.grip = [Pose((s * 0.18, -0.35, -0.35), turned(tilt=-25)) for s in (-1, 1)]
        self.aim = [None, None]                          # None: along the grip, a little up
        self.here = [True, True]
        self.trigger, self.squeeze = [0.0, 0.0], [0.0, 0.0]
        self.stick, self.buttons = [(0.0, 0.0), (0.0, 0.0)], [set(), set()]
        self.fov = ((-1.05, 0.9, 0.95, -1.05), (-0.9, 1.05, 0.95, -1.05))
        self.buzzed, self.textures, self.now = [], None, _FrameC()

    def frame(self):
        c, t = self.now, self.n / 72.0
        self.n += 1
        if self.script is not None:
            self.script(self, t)
        c.state, c.draw, c.time, c.period, c.floor = -1 if self.over else 2, 1, t, 1 / 72, -1.25
        c.head[:] = _seven(self.head.p, self.head.R)
        for e in (0, 1):
            c.eye[e][:] = _seven(self.head.p + self.head.R[:, 0] * self.apart * (e - 0.5), self.head.R)
            c.fov[e][:] = self.fov[e]
            h, grip = c.hand[e], self.grip[e]
            aim = self.aim[e] or Pose(grip.p, grip.R @ turned(tilt=25))
            h.here = self.here[e]
            h.grip[:], h.aim[:] = _seven(grip.p, grip.R), _seven(aim.p, aim.R)
            h.trigger, h.squeeze, h.stick[:] = self.trigger[e], self.squeeze[e], self.stick[e]
            h.buttons = sum(BUTTON_BITS[b] for b in self.buttons[e])
        return c

    def mask(self, which):
        return np.zeros((0, 3, 2), np.float32) if self.hidden is None else np.asarray(self.hidden[which], np.float32)

    def panel_start(self, wide, high):
        if self.sheet is None or (self.sheet.width, self.sheet.height) != (wide, high):
            from andopy_gui import scene
            self.sheet = scene.Texture(width=wide, height=high, repeat=False)
        return self.panels

    def panel(self, at, wide, high):
        self.where = np.array(at), wide, high

    def take(self, which):
        if which == PANEL:
            return self.sheet.id
        if which > 1:
            return 0
        if self.textures is None:
            from andopy_gui import scene
            self.textures = [scene.Texture(width=w, height=h, repeat=False) for w, h in self.sizes[:2]]
        return self.textures[which].id

    def give(self, which):
        pass

    def part(self, much):
        pass

    def show(self, near=0.1, far=100.0):
        pass

    def buzz(self, hand, hard, seconds, rate=0.0):
        self.buzzed.append((hand, hard, seconds))

    def rate(self, want=0.0):
        return 72.0

    def close(self):
        for t in self.textures or ():
            t.delete()
        self.textures = None


# --------------------------------------------------------------------------- what's in the stage

class Hand:
    """One of the player's hands. held and pressed have "trigger", "grip", "first" (A or X), "second" (B or Y),
    "stick" and "menu". tip: the forefinger's end."""

    def __init__(self, stage_, side):
        self.stage, self.side = stage_, side             # 0 left, 1 right
        self.here = False
        self.grip, self.aim = Pose(), Pose()
        self.tip = np.zeros(3)
        self.speed, self.turning = np.zeros(3), np.zeros(3)      # m/s and radians/s
        self.trigger = self.squeeze = 0.0
        self.stick = (0.0, 0.0)                          # right and up are positive
        self.held, self.pressed, self.released = set(), set(), set()
        self.busy = False
        self.hangs = False                               # they hang by it (afoot.Climber says)
        self.keeps = False                               # it holds something in a game's world (physics.Hands says)
        self.clasps = False                              # it has hold of something else: a weapon's barrel, a menu
        self.steers = self._steered = False              # its stick and buttons are for what it holds; so they were
        self._shut = self._squeezed = self._opens = False                # (see _grip)
        self._empty = 0.0
        self.on = None                                   # the Panel it's pointing at or touching: (panel, u, v, far)
        self.shape = "point"                             # how it's drawn: "point", "open", "fist"
        self.at = None                                   # where it's drawn, if not where it is: on what it holds
        self.shown = True
        self.holds = self.over = None                    # a wheel or a stick it has, or could take (andopy_gui.holds)

    def buzz(self, hard=0.4, seconds=0.03, rate=0.0):
        self.stage.headset.buzz(self.side, max(0.0, min(1.0, hard)), seconds, rate)

    def _grip(self, squeezed, dt, waits):
        """For whoever can't keep squeezing (vr.keep(clasp=True)): what a hand has taken it keeps, with the grip let go
        of, till the next squeeze. An empty hand opens by itself. waits: there's a menu up. (shut?, a new squeeze?)"""
        new, self._squeezed = squeezed and not self._squeezed, squeezed
        has = self.keeps or self.clasps or self.holds is not None        # (as the last frame left them)
        self._empty = 0.0 if has or waits else self._empty + dt
        if not self._shut:
            self._shut = has and not squeezed and "grip" in self.held and bool(settings().get("clasp"))
            return squeezed or self._shut, False
        if new and not waits:
            self._shut = False
            self._opens = has                            # (that squeeze lets go; or, with nothing in it, takes anew)
            return not has, not has
        if self._empty > 0.4 or not settings().get("clasp"):
            self._shut = False
        return squeezed or self._shut, False

    def _read(self, c, dt=0.0, waits=False):
        was_here, self.here = self.here, bool(c.here)
        if self.here:
            old, self.grip, self.aim = (self.grip, self.aim), Pose.of(c.grip), Pose.of(c.aim)
            if was_here and dt > 1e-4:                   # (a little smoothed: one bad frame isn't a blow)
                turn = self.aim.R @ old[1].R.T
                turn = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / 2
                self.speed = self.speed * 0.5 + (self.grip.p - old[0].p) / dt * 0.5
                self.turning = self.turning * 0.5 + turn / dt * 0.5
            else:
                self.speed, self.turning = np.zeros(3), np.zeros(3)
        self.trigger, self.squeeze, self.stick = c.trigger, c.squeeze, (c.stick[0], c.stick[1])
        was = self.held
        held = {n for n, bit in BUTTON_BITS.items() if c.buttons & bit}
        for n, v in (("trigger", self.trigger), ("grip", self.squeeze)):
            if v > (0.35 if n in was else 0.55):
                held.add(n)
        squeezed = "grip" in held
        if self._opens:                                  # (the squeeze that let go is over once the grip is)
            self._opens = self._squeezed = squeezed
            held.discard("grip")
        else:
            shut, anew = self._grip(squeezed, dt, waits)
            held = held | {"grip"} if shut else held - {"grip"}
            was = was - {"grip"} if anew else was
        self.held, self.pressed, self.released = held, held - was, was - held
        # where the forefinger's end is, held out: from the fist, along the way it points
        self.tip = self.grip.p + self.aim.R @ np.array([0.0, 0.012, -0.105])


class Panel:
    """A part of the canvas, somewhere. area: (left, top, right, bottom) on it, in its pixels (None: all of it).
    at: a 4x4 matrix (vr.place()), the middle, facing +z; with head=True, from the head instead of the seat.
    wide: metres. touch: it's pointed at and touched. over: drawn over whatever is nearer. move: taken hold of, with a
    grip, it goes where the hand takes it. back: a colour behind it. near: one of Stage.more, that an empty hand can
    point at (its trigger's a press then) though the game's being played, from no further off than reach."""

    reach = 2.5

    def __init__(self, area=None, at=None, wide=1.0, head=False, touch=True, over=False, move=False, back=None,
                 alpha=1.0, shown=True, near=False):
        self.area, self.at, self.wide = area, place((0, 0, -2.0)) if at is None else np.asarray(at, float), wide
        self.head, self.touch, self.over, self.move = head, touch, over, move
        self.back, self.alpha, self.shown = back, alpha, shown
        self.near, self.carried, self.picture = near, None, None     # (picture: a RenderTarget, not the canvas)
        self.arm = None                                  # the hand (0 or 1) whose arm it's on: only the other works it

    def rect(self, canvas):
        return self.area or (0, 0, *canvas)

    def high(self, canvas):
        x0, y0, x1, y1 = self.rect(canvas)
        return self.wide * (y1 - y0) / max(1.0, x1 - x0)

    def meets(self, p, way, canvas, at=None):
        """Where a line from p meets it: (u, v from the top left, 0 to 1; how far along), or None. at: where it is, if
        not self.at (it goes along with the head)."""
        at = self.at if at is None else at
        q = at[:3, :3].T @ (np.asarray(p, float) - at[:3, 3])
        d = at[:3, :3].T @ np.asarray(way, float)
        if q[2] <= 0 or d[2] >= -1e-6:                   # (from behind, or going away)
            return None
        t = -q[2] / d[2]
        return self._spot(q + d * t, canvas, t)

    def under(self, p, canvas, at=None):
        """A finger's end at p: (u, v, how far in front of it, below 0 behind), or None off its sides."""
        at = self.at if at is None else at
        q = at[:3, :3].T @ (np.asarray(p, float) - at[:3, 3])
        return self._spot(q, canvas, q[2])

    def _spot(self, q, canvas, t):
        u, v = q[0] / self.wide + 0.5, 0.5 - q[1] / self.high(canvas)
        return (u, v, t) if 0 <= u <= 1 and 0 <= v <= 1 else None


class Eye:
    """What scene(eye) draws with. near, far: what the last of its depth is measured by (set them if they differ):
    the panels and hands are drawn into the same."""

    def __init__(self, index, pose, tangents, width, height):
        self.index, self.pose, self.tangents, self.width, self.height = index, pose, tangents, width, height
        self.view = back_from(pose.matrix)
        self.near, self.far = 0.05, 100.0

    @property
    def position(self):
        return self.pose.p

    @property
    def aspect(self):
        return self.width / self.height

    def projection(self, near, far):
        left, right, up, down = self.tangents
        m = np.zeros((4, 4))
        m[0, 0], m[0, 2] = 2 / (right - left), (right + left) / (right - left)
        m[1, 1], m[1, 2] = 2 / (up - down), (up + down) / (up - down)
        m[2, 2], m[2, 3], m[3, 2] = -(far + near) / (far - near), -2 * far * near / (far - near), -1.0
        return m


_MASK_VS = """#version 300 es
layout(location = 0) in vec3 position;
uniform vec4 part;
void main() { gl_Position = vec4(position.xy * part.xy - part.zw, -1.0, 1.0); }
"""
_MASK_FS = """#version 300 es
precision mediump float;
out vec4 frag;
void main() { frag = vec4(0.0); }
"""
_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 2) in vec2 uv;
uniform mat4 at;
uniform vec4 part;
out vec2 spot;
void main() { spot = mix(part.xy, part.zw, uv); gl_Position = at * vec4(position, 1.0); }
"""
_FS = """#version 300 es
precision highp float;
uniform sampler2D picture;
uniform vec4 back;
uniform float alpha, whole;
in vec2 spot;
out vec4 frag;
void main() {                                            // (its colours are already as strong as its alpha)
    vec4 c;
    if (whole > 0.5) {
        c = textureLod(picture, spot, 0.0);
    } else {                                             // four finer ones, or words are a blur between two sizes
        vec2 x = dFdx(spot), y = dFdy(spot), a = 0.125 * x + 0.375 * y, b = 0.375 * x - 0.125 * y;
        x *= 0.5;
        y *= 0.5;
        c = 0.25 * (textureGrad(picture, spot + a, x, y) + textureGrad(picture, spot - a, x, y) +
                    textureGrad(picture, spot + b, x, y) + textureGrad(picture, spot - b, x, y));
    }
    frag = vec4(c.rgb + back.rgb * back.a * (1.0 - c.a), c.a + back.a * (1.0 - c.a)) * alpha;
}
"""
_ROOM_VS = """#version 300 es
layout(location = 0) in vec3 position;
uniform mat4 back;
out vec3 way;
void main() {
    vec4 p = back * vec4(position.xy, 1.0, 1.0);
    way = p.xyz / p.w;
    gl_Position = vec4(position.xy, 1.0, 1.0);
}
"""
_ROOM_FS = """#version 300 es
precision highp float;
uniform vec3 eye;
uniform float floor_;
in vec3 way;
out vec4 frag;
void main() {
    vec3 d = normalize(way), c = mix(vec3(0.020, 0.026, 0.045), vec3(0.055, 0.07, 0.11), smoothstep(-0.3, 0.9, d.y));
    if (d.y < -0.01) {                                   // a floor to know which way is down by
        vec3 p = eye + d * ((floor_ - eye.y) / d.y);
        vec2 g = abs(fract(p.xz - 0.5) - 0.5) / fwidth(p.xz);
        c += vec3(0.05, 0.08, 0.12) * (1.0 - min(min(g.x, g.y), 1.0)) * exp(-length(p.xz - eye.xz) * 0.35);
    }
    frag = vec4(c, 1.0);
}
"""
_EDGES_FS = """#version 300 es
precision highp float;
uniform float wide;                                      // how far from straight ahead it's clear (a tangent)
uniform float all;                                       // how dark it is everywhere
in vec3 way;
out vec4 frag;
void main() {
    float t = way.z < 0.0 ? length(way.xy) / -way.z : 9.0;
    frag = vec4(0.0, 0.0, 0.0, max(all, smoothstep(wide, wide * 1.45, t)));
}
"""
_SOLID_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 3) in vec4 color;
uniform mat4 at, turn;
out vec3 n;
out vec4 c;
void main() { n = mat3(turn) * normal; c = color; gl_Position = at * vec4(position, 1.0); }
"""
_SOLID_FS = """#version 300 es
precision highp float;
uniform vec4 tint;
uniform float lit;
in vec3 n;
in vec4 c;
out vec4 frag;
void main() {
    float l = mix(1.0, 0.45 + 0.55 * max(0.0, dot(normalize(n), normalize(vec3(0.3, 0.9, 0.35)))), lit);
    frag = vec4(c.rgb * tint.rgb * l, tint.a);
}
"""


class Sharpness:
    """How much of the eyes' pictures to draw, each way, for a headset's own GPU to keep up: 1 is all of it.

    When frames come late for a while, it tries the least; if that's no quicker, it isn't the pixels that hold things
    up, and they're all drawn again. If it is, it goes up by steps for as long as frames come on time."""

    STEPS = (0.6, 0.7, 0.8, 0.9, 1.0)

    def __init__(self):
        self.step, self.trying, self.was = len(self.STEPS) - 1, None, 0.0
        self._n, self._sum, self._rest = 0, 0.0, 3.0      # (what a game loads as it starts says nothing)

    @property
    def now(self):
        return self.STEPS[self.step]

    def frame(self, dt, period):
        """After every frame: how long it took, and how long the headset gives it. How much to draw of the next."""
        if dt <= 0.0 or dt > 0.25:                       # (something was loading)
            return self.now
        if self._rest > 0.0:
            self._rest -= dt
            return self.now
        self._n, self._sum = self._n + 1, self._sum + dt
        if self._sum < 1.0:
            return self.now
        took = self._sum / self._n / period
        self._n, self._sum = 0, 0.0
        late, top = took > 1.15, len(self.STEPS) - 1
        if self.trying == "least":
            self.trying = None
            if took > self.was * 0.92:                   # (no help)
                self.step, self._rest = top, 30.0
        elif self.trying == "more":
            self.trying = None
            if late:
                self.step, self._rest = self.step - 1, 20.0
        elif late and self.step:
            self.was, self.step, self.trying, self._rest = took, 0, "least", 0.2
        elif not late and self.step < top:
            self.step, self.trying, self._rest = self.step + 1, "more", 0.2
        return self.now


class Stage:
    """A view, shown in a headset. vr.start(view) makes it."""

    def __init__(self, view, headset, canvas=CANVAS, scale=1.6, samples=4):
        from andopy_gui import scene
        from andopy_gui.gl import gles as g
        self.view, self.headset, self.samples = view, headset, samples
        self.hands = [Hand(self, 0), Hand(self, 1)]
        self.head, self.eyes, self.floor = Pose(), [], -1.25
        self.scene = None                                # scene(eye): the world, for a game made for this
        self.before = None                               # called with the stage once a frame, before draw(frame)
        self.after = None                                # after(eye): over the panels, under the hands
        self.panels = None                               # None: the big screen
        self.big = Panel(at=place((0.0, 0.0, -2.4)), wide=3.2, move=True)
        self.glasses = Panel(at=place((0.0, 0.0, -2.0)), head=True, over=True)       # a game's HUD, in its world
        self.marks = Panel(head=True, over=True, touch=False)        # what's marked out there: all across the view
        self.world = stereo.World(self)
        self.posture = posture._now[0] = posture.Posture(self)   # crouching and leaning, and playing from a chair
        self.world.want = settings()["inside"]
        self._menu, self._start, self._now = (None, False), -9.0, 0.0      # (see _chord)
        self.pad = True                                  # whether the hands are a gamepad too
        self.grips = True                                # and whether its bumpers are the grips
        self.focused, self.recentred, self.time, self.period = False, 0, 0.0, 1 / 72
        self.body = body.Body(self)                      # the player's own, under their eyes
        self.works = handling.Works(self)                # the slide, string or scope of what's in their hand
        self.blink = blink.Blink(self)                   # getting about by pointing
        self.afar = afar.Afar(self)                      # taking what's out of reach
        self.blows = blows.Blows(self)                   # and the swings of a blade
        self.belt = None                                 # what the player wears: a belt.Belt, once a game has one
        self.holds = None                                # the holds.Holds of the seat the player's in, if there's one
        self.models, self._wears = {}, _own_hands()      # {how dressed: {shape: Mesh}} for the right hand; see dress()
        self._g, self._scene = g, scene
        self.menu = Panel(at=place((0.0, 0.0, -1.9)), wide=2.2, move=True)          # and its menus
        self._menus = self._stepped = self._plays = False
        self._taken = 0
        self._down = None                                # the hand whose finger is on a panel: (hand, how)
        self._eyes, self._t, self._t0, self.frames = {}, None, time.perf_counter(), 0
        self._quad = scene.Mesh([(-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0)], None,
                                [(0, 0), (1, 0), (1, 1), (0, 1)], None, [0, 1, 2, 0, 2, 3])
        self._whole = scene.Mesh([(-1, -1, 0), (3, -1, 0), (-1, 3, 0)])
        self._shaders = {"mask": scene.Shader(_MASK_VS, _MASK_FS), "panel": scene.Shader(_VS, _FS),
                         "room": scene.Shader(_ROOM_VS, _ROOM_FS),
                         "edges": scene.Shader(_ROOM_VS, _EDGES_FS),
                         "solid": scene.Shader(_SOLID_VS, _SOLID_FS)}
        self._ray = scene.Mesh.cube(1.0)
        self._dot = scene.Mesh.sphere(0.5, 12, 8)
        self._late = self._how_many()
        self.sharp = 1.0                                 # how much of the eyes' pictures is drawn, each way
        self.sharpness = Sharpness() if _platform.on_android() else None   # (sets it: a PC's own settings do there)
        self.canvas, self.size = None, canvas            # size: what the game sees of it; the rest's to its right
        self.strip = self._strip = 0                     # so many pixels more, for panels of a world's own (more)
        self.cuff = self._cuff = 0                       # and beside that, for what's on the player's arm
        self.typed = self._typed = 0                     # and for the keyboard, once there's been something to type
        from andopy_gui import typist                    # (it needs this one)
        self.board = typist.Board()                      # that keyboard
        self.more = []                                   # Panels in a game's world, with its glasses: it fills this
        self.asking = False                              # whether the way out's up: Menu, held down (ask())
        self.leaving = None                              # called before the game's quit from there: to save it
        self.quitting = False
        self.lend = False                                # the hands are a gamepad for something else (the hub's TV):
                                                         # sticks turn and walk nobody. Menu + X or Y ends it
        self.took = 0.0                                  # seconds the last frame took
        self._picture = [os.environ.get("ANDOPY_VR_PICTURE") or None, 0.0, 12.0]    # (for the hub: see _snap)
        self._was_scale = view.__dict__.get("_scale")
        view._scale = lambda: scale
        self.resize(*canvas)
        self._pads = gamepad._source
        gamepad.set_source(self._pad)
        rumble.set_sink(self._shake)
        view._vr = self

    # ------------------------------------------------------------------ the canvas
    def resize(self, width, height):
        """Makes the canvas another size."""
        self.size, self._strip, self._cuff, self._typed = (width, height), self.strip, self.cuff, self.typed
        width += self.beside
        if self.canvas is not None:
            if (self.canvas.width, self.canvas.height) == (width, height):
                return
            self.canvas.delete()
        g = self._g
        self.canvas = self._scene.RenderTarget(width, height)
        g.glBindTexture(g.GL_TEXTURE_2D, self.canvas.texture.id)
        g.glTexParameteri(g.GL_TEXTURE_2D, g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR_MIPMAP_LINEAR)
        g.glGenerateMipmap(g.GL_TEXTURE_2D)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        self.view.size_px = self.size

    @property
    def beside(self):
        """How many pixels wide what's to the right of the game's part of the canvas is."""
        return self._strip + self._cuff + self._typed

    # ------------------------------------------------------------------ a frame
    def step(self, draw, shot=None):
        """One frame: waits for the headset, then draws. What draw(frame) gave (False: stop), or None if there was
        nothing to draw yet. shot: a file for a picture of what the eyes see."""
        c = self.headset.frame()
        if c.state < 0:
            stop(self.view)
            return False if _platform.on_android() else None     # (a headset of its own has no window to go on in)
        self.focused = c.state == 2
        self.recentred = c.recentred
        if c.state == 0:
            return None
        try:
            return self._step(c, draw, shot)
        finally:
            if getattr(self.view, "_vr", None) is self:
                self.headset.show()

    def _step(self, c, draw, shot):
        g, now = self._g, time.perf_counter()
        dt = 0.0 if self._t is None else now - self._t
        self._now, self.took = now, dt
        if (self.strip, self.cuff, self.typed) != (self._strip, self._cuff, self._typed):
            self.resize(*self.size)
        moved = c.time - self.time                       # (where hands are is told for when a frame's seen: what's
        moved = moved if 1e-4 < moved < 0.5 else dt      # between two of those is what their speeds go by)
        self._t, self.time, self.period, self._floor = now, c.time, c.period or 1 / 72, c.floor or self._floor
        self.frames += 1
        self._lower(c, self.posture.step(c, dt))
        if c.draw:
            if self.sharpness is not None:
                self.sharp = self.sharpness.frame(dt, self.period)
            self.headset.part(self.sharp)
            sizes = [[int(n * self.sharp + 0.5) for n in size] for size in self.headset.sizes[:2]]
            self.head = Pose.of(c.head)
            self.eyes = [Eye(e, Pose.of(c.eye[e]), tuple(c.fov[e]), *sizes[e]) for e in (0, 1)]
        for h, was in zip(self.hands, c.hand):
            h._read(was, moved, self._menus or bool(self.lend))
            h.clasps, h._steered, h.steers = False, h.steers, False
            h.busy, h.keeps, h.shown, h.at, h.hangs = h.keeps, False, True, None, False
            h.shape = "fist" if "grip" in h.held else "point"
        if self.before is not None:
            self.before(self)
        self.works.step(dt)
        self.world.steer()
        self.blows.step(moved)
        self._place_big()
        if self.holds is not None:
            self.holds.step(self, dt)
        else:
            for h in self.hands:
                h.holds = h.over = None
        if self.belt is not None:
            self.belt.step(dt)
        if self.wrist is not None:
            self.wrist.step(self, dt)
        self.board.step(self, getattr(self.view, "_imgui", None), dt)
        self._point(dt)
        self.blink.step(dt)
        self.afar.step()
        w, h = self.size
        self.view.size_px = (w, h)
        self._current()
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.canvas.fbo)
        g.glViewport(0, 0, w, h)
        g.glDisable(g.GL_SCISSOR_TEST)
        g.glDepthMask(True)
        g.glColorMask(True, True, True, True)
        g.glClearColor(0.0, 0.0, 0.0, 0.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT | g.GL_STENCIL_BUFFER_BIT)
        f = Frame(self.view, w, h, self.view._scale(), now - self._t0, dt, self.frames)
        gamepad.layer(self.view).frame()
        inside = False
        self.world.begin(self.eyes if c.draw and self.scene is None and self.panels is None else ())
        try:
            keep = draw(f)
        finally:
            inside = self.world.finish()
        if self.quitting:
            keep = False
        if getattr(self.view, "_vr", None) is not self:  # (it was switched off in there)
            self.world._empty()
            return keep
        self.body.step(dt)
        if inside and self.world.armed is not None and not self._menus:
            r = int(h * 0.022)                           # (its crosshairs are for the head: there's a dot instead)
            x, y = self.world.middle(w, h)
            g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.canvas.fbo)
            g.glEnable(g.GL_SCISSOR_TEST)
            g.glClearColor(0.0, 0.0, 0.0, 0.0)
            for a, b in ((x, y), (w / 2, h / 2)):        # (or in the middle, if it doesn't know of scene.middle)
                g.glScissor(int(a) - r, h - int(b) - r, 2 * r, 2 * r)
                g.glClear(g.GL_COLOR_BUFFER_BIT)
            g.glDisable(g.GL_SCISSOR_TEST)
        g.glBindTexture(g.GL_TEXTURE_2D, self.canvas.texture.id)
        g.glGenerateMipmap(g.GL_TEXTURE_2D)
        shot = shot or self._snap(dt)
        if inside and c.draw:
            self.works.look()
        self.layer = self._layer() if c.draw else None
        shown = []
        for eye in self.eyes if c.draw else ():
            if inside and eye.index == 0:                # (its world's in there already)
                if not self._taken:
                    continue
            elif not self._ready(eye):
                continue
            elif inside:
                self.world.draw(eye)
            self._eye(eye, inside)
            shown.append((eye, self._taken))
            if not self.headset.pretend:                 # (it can't be looked at once it's given back)
                self._mirror(shown[-1:], shot)
                self.headset.give(eye.index)
        if self.headset.pretend and shown:
            self._mirror(shown, shot)
        self.world._empty()
        return keep

    layer = None                                         # the Panel that the headset shows itself, in this frame
    _sheet = None

    def _layer(self):
        """Gives the headset the big panel (a menu, a HUD, a screen) to show by itself, if that's wanted: it's sharper
        than one that's in the eyes' pictures, which are bent for the lenses once more. Those have a hole there instead
        (_flat), so that hands are in front of it as ever. The Panel, or None."""
        if not (_trial[0] is not None or settings().get("layers")):
            return None
        p = next((p for p in self._shown_panels() if p in (self.big, self.menu, self.glasses) and p.area is None), None)
        if p is None or not hasattr(self.headset, "panel_start"):
            return None
        w, h = self.size
        if not self.headset.panel_start(w, h):           # (it can't: then it's as it was)
            _trial[0] = None
            keep(layers=False)
            return None
        texture = self.headset.take(PANEL)
        if not texture:
            return None
        g = self._g
        if self._sheet is None:
            self._sheet = g.glGenFramebuffers(1)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self._sheet)
        g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_TEXTURE_2D, texture, 0)
        g.glViewport(0, 0, w, h)
        self._raw()
        g.glDisable(g.GL_SCISSOR_TEST)
        g.glDisable(g.GL_BLEND)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        g.glColorMask(True, True, True, True)
        self._one(p, np.diag([2.0, 2.0, 1.0, 1.0]), True)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
        self.headset.give(PANEL)
        at = self._at(p).copy()
        at[1, 3] += self._by                             # (as the headset has it: _lower())
        self.headset.panel(at, p.wide, p.high(self.size))
        return p

    def trial(self, dt):
        """While that's being tried: it's kept only if the player can read it. (imgui.Renderer.render does this.)"""
        if _trial[0] is None:
            return
        from andopy_gui import imgui
        _trial[0] -= dt
        if _trial[0] <= 0:
            _trial[0] = None
            return
        w, h = self.size
        em, F = imgui.get_font_size(), imgui.WindowFlags_
        imgui.set_next_window_pos((w / 2, h / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(w * 0.7, em * 22), 0))
        imgui.set_next_window_focus()
        imgui.begin("Sharper words###vrtrial", None, F.no_collapse | F.no_move | F.no_resize | F.no_saved_settings)
        imgui.text_wrapped("Can you read this, with nothing black or missing round it?")
        if imgui.button("Yes, keep it like this", (-1, em * 2.6)):
            _trial[0] = None
            keep(layers=True)
        elif imgui.button(f"No (it goes back by itself in {math.ceil(_trial[0])})", (-1, em * 2.6)):
            _trial[0] = None
        imgui.end()

    def _snap(self, dt):
        """Where the hub wants a picture of this world for its portal, now and then while it's being played."""
        path, played, when = self._picture
        if path is None or self.asking or self._menus:
            return None
        self._picture[1] = played = played + min(dt, 0.1)
        if played < when:
            return None
        self._picture[2] = played + 90.0
        return path

    def _lower(self, c, by):
        """Everything the headset says, so much further down: the game's eye is where the player's are to be."""
        if by:
            for seven in (c.head, *c.eye, *(p for h in c.hand for p in (h.grip, h.aim))):
                seven[1] -= by
        self.floor = self._floor - by
        more, self._by = by - self._by, by
        for h in self.hands:                             # (that's no blow)
            h.grip.p[1] -= more
            h.aim.p[1] -= more

    _by, _floor = 0.0, -1.25

    @property
    def wrist(self):
        """What's on the player's arm: a wrist.Wrist, once a game has one."""
        return getattr(self.view, "_wrist", None)

    def _place_big(self):
        """The screen for a game's menus while its world's all round: where the player looks when they come up."""
        pads = gamepad.layer(self.view)
        self._plays = self._plays or pads.playing        # (a game that never says it's played has only the one way)
        menus = self.world.on and (self._plays and not pads.playing or self.asking)
        if menus and not self._menus:
            ahead = -self.head.R[:, 2]
            yaw = math.degrees(math.atan2(-ahead[0], -ahead[2]))
            at = self.head.p + turned(yaw) @ np.array([0.0, -0.3, -1.9])
            self.menu.at = place(at, yaw)
        self._menus = menus

    def _current(self):
        """The view's own GL context, on a PC, whatever its window is doing."""
        if _platform.desktop():
            import glfw
            handle = getattr(self.view.master, "_handle", None)
            if handle is not None and glfw.get_current_context() != handle:
                glfw.make_context_current(handle)
            self._g._bind_default_vao()

    def _shown_panels(self):
        return self._games_panels() + self.board.panels()

    def _games_panels(self):
        if self.panels is not None:
            return [p for p in self.panels if p.shown]
        if not self.world.on:
            return [self.big] if self.big.shown else []
        if self._menus:
            return [self.menu]
        self.glasses.wide = 4.0 * math.tan(math.radians(self.world.fov / 2)) * self.size[0] / self.size[1]
        self.glasses.at, self.glasses.head = self.world.panel(), self.world.kind != "riding"
        marks = []
        if self.world.marked is not None:
            (self.marks.at, self.marks.wide), self.marks.picture = self.world.marked, self.world._sheet
            marks = [self.marks]
        return marks + [self.glasses] + [p for p in self.more if p.shown] + \
            (self.wrist.panels() if self.wrist is not None else [])

    def _at(self, p):
        return self.head.matrix @ p.at if p.head else p.at

    # ------------------------------------------------------------------ pointing and touching
    def _point(self, dt):
        """What the hands point at, touch and carry, told to the view as a finger."""
        size, panels = self.size, [p for p in self._shown_panels() if p.touch]
        flat = self._sole()                              # (then the triggers are the game's own)
        for h in self.hands:
            h.on, h.touching = None, False
            if not h.here or h.holds is not None:
                continue
            for p in panels:
                if p.carried and p.carried[0] is h:
                    if "grip" in h.held:
                        p.at = h.aim.matrix @ p.carried[1]
                        h.busy = h.clasps = True
                    else:
                        p.carried = None
            best = None
            for p in panels:
                if p.arm == h.side:
                    continue
                near = p.under(h.tip, size, self._at(p))
                if near is not None and -0.06 < near[2] < 0.10:
                    best, h.touching = (p, *near), True
                    break
                got = p.meets(h.aim.p, h.aim.ahead, size, self._at(p)) if not flat or p.near else None
                if got is not None and p.near and got[2] > p.reach:
                    got = None
                if got is not None and (best is None or got[2] < best[3]):
                    best = (p, *got)
            h.on = best
            if best is not None and best[0].move and not best[0].head and "grip" in h.pressed and not h.touching:
                best[0].carried = h, back_from(h.aim.matrix) @ best[0].at
                h.busy = h.clasps = True
        self._press(size, dt)

    def _press(self, size, dt):
        from andopy_gui import touch
        layer, ui = touch.layer(self.view), getattr(self.view, "_imgui", None)
        pads = gamepad.layer(self.view)

        def spot(h):
            p, u, v, _ = h.on
            x0, y0, x1, y1 = p.rect(size)
            return x0 + u * (x1 - x0), y0 + v * (y1 - y0)

        def event(x, y):
            s = self.view._scale()
            return types.SimpleNamespace(pointer=FINGER, x=int(x / s), y=int(y / s), fx=x / s, fy=y / s, dx=0.0, dy=0.0,
                                         num=1, ms=None, from_pad=True)

        def pushing(h, was):
            if h.touching:
                return h.on[3] < (0.012 if was else 0.0)
            return "trigger" in h.held

        typing = self.board.panel                        # (it's no part of the game: its presses go no further)
        self.board.press(self, ui, pushing, dt)
        if self._down is not None:
            h, last = self._down
            if h.on is not None and h.on[0] is not typing and pushing(h, True) and h.here:
                at = spot(h)
                self._down = h, at
                layer._move(event(*at))
            else:
                self._down = None
                layer._up(event(*last))
        else:
            for h in sorted(self.hands, key=lambda h: h is not getattr(self, "_leads", self.hands[1])):
                if h.on is None or h.busy or h.on[0] is typing:
                    continue
                start = pushing(h, False) and (not getattr(h, "_in", False) if h.touching else "trigger" in h.pressed)
                if start:
                    self._leads = h
                    self._down = h, spot(h)
                    layer._down(event(*spot(h)))
                    h.buzz(0.35, 0.015)
                    break
        for h in self.hands:                             # (a finger that has come from behind isn't pushing)
            h._in = h.touching and h.on is not None and h.on[3] < 0.012
        lead = next((h for h in (getattr(self, "_leads", self.hands[1]), *self.hands[::-1])
                     if h.on is not None and h.on[0] is not typing), None)
        if ui is not None and self._down is None:
            ui.hover(*(spot(lead) if lead is not None else (-3.4e38, -3.4e38)))
        if lead is not None:
            y = lead.stick[1]
            if ui is not None and ui.io is not None and abs(y) > 0.25:
                ui.io.add_mouse_wheel_event(0.0, y * abs(y) * 9.0 * self.period)
        pads.active = pads.active or self.pad

    def _sole(self):
        """Whether a game that knows gamepads is being played on the big screen: then sticks, triggers and grips are its
        own wherever the hands point."""
        pads = gamepad.layer(self.view)
        return self.panels is None and pads.playing and not pads.pointer_play and not self.asking

    def _pad(self):
        """The hands, as a gamepad (PAD_NAMES has what's what), together with a real one if there is one."""
        real = self._pads() if self._pads is not None else \
            max(gamepad.plugged(self.view), key=gamepad._busy, default=None)
        if not self.pad:
            return real
        if self.lend:                                    # (what they work could be a gamepad to us: never itself)
            real = None
        if self.asking:                                  # (the hands are for the way out)
            self._chord({}, set())
            return gamepad.State(name="VR hands", names=PAD_NAMES)
        axes, held = {}, set()
        flat, pointing = self._sole(), gamepad.layer(self.view).playing and self.panels is None
        if self.lend:
            flat = pointing = False
        going = 0.0
        for h, side, first, second in zip(self.hands, "lr", "xa", "yb"):
            if h.steers or h._steered or not h.here:
                continue
            full = h.busy                                # (it holds something: you still walk, turn and jump with it)
            points = h.on is not None and h.on[0].touch
            if not full and (self.lend or flat or not points) and not (h.on is not None and h.on[0].near):
                axes[side + "t"] = 1.0 if self.world.swing(h.side) else h.trigger
            if h.holds is None and (self.lend or flat or pointing or not points):
                axes[side + "x"], axes[side + "y"] = h.stick[0], -h.stick[1]
            grip = "grip" if self.grips and h.over is None and not full else ""
            held |= {n for n, k in ((side + "b", grip), (first, "first"), (second, "second"), (side + "s", "stick"))
                     if k in h.held}
        if pointing and not flat:                        # a hand points better than a stick: that one's the wheel
            y = axes.get("ly", 0.0)
            axes.update(lx=0.0, ly=0.0, lt=max(0.0, y), rt=max(0.0, -y))
        if flat and self.world.on and self.world.kind == "inside" and not any("menu" in h.held for h in self.hands):
            self.world.stick(axes.get("rx", 0.0))        # (the head looks up and down)
            axes["rx"] = axes["ry"] = 0.0
            blinks = self.blink.on
            x, y = axes.get("lx", 0.0), -axes.get("ly", 0.0)
            x, y = self.blink.stick(x, y) if blinks else self.world.walk(x, y)
            axes["lx"], axes["ly"] = gamepad.State.slowed(x, -y, self.posture.pace)
            going = 0.0 if blinks else math.hypot(x, y)
            going = min(1.0, max(going * 1.2 - 0.2, 1.3 * abs(self.world._sweep)))
        going = going if settings().get("edges") else 0.0
        self._going += (going - self._going) * min(1.0, (9.0 if going > self._going else 4.0) * self.period)
        self._chord(axes, held)
        if real is not None and gamepad._busy(real) > 0.05:
            held |= real.buttons
            axes = {k: max(axes.get(k, 0.0), v, key=abs) for k, v in real.axes.items()}
        elif not any(h.here for h in self.hands):
            return real or gamepad.State(name="VR hands", names=PAD_NAMES)
        return gamepad.State(axes, held, "VR hands", names=PAD_NAMES)

    def _chord(self, axes, held):
        """The menu button: Start when it's let go; while it's held, the right stick is the d-pad and A is Select."""
        now, down = self._now, any("menu" in h.held for h in self.hands if h.here)
        was, used = self._menu
        if down:
            if was is None:
                was, used = now, False
            x, y = axes.get("rx", 0.0), axes.get("ry", 0.0)
            axes["rx"] = axes["ry"] = 0.0
            way = {n for n, on in (("left", x < -0.5), ("right", x > 0.5), ("up", y < -0.5), ("down", y > 0.5)) if on}
            if "a" in held:
                held.discard("a")
                way.add("select")
            held |= way
            step = "b" in held
            held.discard("b")
            if step and not self._stepped:
                self.step_in(not self.world.want)
            self._stepped = step
            used = used or bool(way) or step
            if held & {"x", "y"}:
                if self.lend:
                    self.lend, used = False, True
                elif self.wrist is not None and self.wrist.menu is not None:
                    if not self._flicked:
                        self.wrist.toggle()
                    self._flicked = used = True
                    held -= {"x", "y"}
            else:
                self._flicked = False
            if not used and now - was > LONG:            # held, and nothing with it: the way out
                used, self.asking = True, not self.asking
                for h in self.hands:
                    if "menu" in h.held:
                        h.buzz(0.6, 0.06)
                if self.asking and getattr(self.view, "_imgui", None) is None:
                    self.quit()                          # (there's nothing to ask it with)
            self._menu = was, used
        else:
            if was is not None and not used:
                if self.asking:
                    self.asking = False
                else:
                    self._start = now
            self._menu = None, False
        if now - self._start < 0.12:
            held.add("start")

    def quit(self):
        """Ends the program, from the headset: the frame that's being drawn is the last."""
        if not self.quitting:
            self.quitting, self.asking = True, False
            if self.leaving is not None:
                self.leaving()

    def ask(self):
        """The way out, over whatever the game has drawn (imgui.Renderer.render does this)."""
        from andopy_gui import imgui
        w, h = self.size
        em, F = imgui.get_font_size(), imgui.WindowFlags_
        imgui.set_next_window_pos((w / 2, h / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(w * 0.7, em * 24), 0))
        imgui.set_next_window_focus()
        imgui.begin("In the headset###vrway", None, F.no_collapse | F.no_move | F.no_resize | F.no_saved_settings)
        size = -1, em * 2.6
        if imgui.button("Go on", size):
            self.asking = False
        hub, saves = os.environ.get("ANDOPY_HUB"), self.leaving is not None
        if hub and imgui.button("Save, and warp back to the hub" if saves else "Warp back to the hub", size):
            self.quit()                                  # (its program waits for this one to end)
        if self.world.on or not self.world.want:
            if imgui.button("Put it on the big screen" if self.world.want else "Step inside its world", size):
                self.step_in(not self.world.want)
                self.asking = False
        if _platform.desktop() and imgui.button("Take the headset off: play on the PC's screen", size):
            self.asking = False
            stop(self.view)
        if not hub and imgui.button("Save, and quit" if saves else "Quit", size):
            self.quit()
        imgui.separator()
        likes()
        imgui.end()

    def step_in(self, inside=True):
        """Into a 3D game's world, or out of it to the big screen (Menu + B does it too). It's remembered."""
        self.world.want = bool(inside)
        keep(inside=bool(inside))

    def _shake(self, where, pattern):
        hard, long = max((max(a, b) for _, a, b in pattern), default=0.0), sum(d for d, _, _ in pattern)
        for h in self.hands:
            h.buzz(hard, long)

    # ------------------------------------------------------------------ drawing
    def _how_many(self):
        """On a phone's kind of GPU, many samples a pixel can be drawn straight into a texture."""
        if _platform.desktop():
            return None
        g = self._g
        if "GL_EXT_multisampled_render_to_texture" not in str(g.glGetString(g.GL_EXTENSIONS)):
            return None
        get = ctypes.CDLL("libEGL.so").eglGetProcAddress
        get.restype, get.argtypes = ctypes.c_void_p, [ctypes.c_char_p]
        I, U = ctypes.c_int, ctypes.c_uint
        a, b = get(b"glFramebufferTexture2DMultisampleEXT"), get(b"glRenderbufferStorageMultisampleEXT")
        if not a or not b:
            return None
        return ctypes.CFUNCTYPE(None, U, U, U, U, I, I)(a), ctypes.CFUNCTYPE(None, U, I, U, I, I)(b)

    def _target(self, eye):
        """The framebuffer an eye's drawn in, and the one its texture is on (the same where many samples can go
        straight in)."""
        g, key = self._g, eye.index
        got = self._eyes.get(key)
        w, h = self.headset.sizes[key]                   # (whole, whatever's drawn of it: see Sharpness)
        if got is not None and got[3] == (w, h, self.samples):
            return got
        kind = g.GL_SRGB8_ALPHA8 if self.headset.srgb else g.GL_RGBA8
        most = int(g.glGetIntegerv(g.GL_MAX_SAMPLES))
        n = min(self.samples, most)
        out = g.glGenFramebuffers(1)
        depth = g.glGenRenderbuffers(1)
        g.glBindRenderbuffer(g.GL_RENDERBUFFER, depth)
        if self._late is not None or n < 2:
            if n >= 2:
                self._late[1](g.GL_RENDERBUFFER, n, g.GL_DEPTH24_STENCIL8, w, h)
            else:
                g.glRenderbufferStorage(g.GL_RENDERBUFFER, g.GL_DEPTH24_STENCIL8, w, h)
            g.glBindFramebuffer(g.GL_FRAMEBUFFER, out)
            g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, g.GL_DEPTH_STENCIL_ATTACHMENT, g.GL_RENDERBUFFER, depth)
            draw = out
        else:
            draw, colour = g.glGenFramebuffers(1), g.glGenRenderbuffers(1)
            g.glRenderbufferStorageMultisample(g.GL_RENDERBUFFER, n, g.GL_DEPTH24_STENCIL8, w, h)
            g.glBindRenderbuffer(g.GL_RENDERBUFFER, colour)
            g.glRenderbufferStorageMultisample(g.GL_RENDERBUFFER, n, kind, w, h)
            g.glBindFramebuffer(g.GL_FRAMEBUFFER, draw)
            g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_RENDERBUFFER, colour)
            g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, g.GL_DEPTH_STENCIL_ATTACHMENT, g.GL_RENDERBUFFER, depth)
        self._eyes[key] = got = draw, out, n, (w, h, self.samples)
        return got

    def _raw(self):
        """Colours go into the headset's pictures as they are: they're made for a screen already."""
        try:
            self._g.glDisable(0x8DB9)                    # GL_FRAMEBUFFER_SRGB, and GL_FRAMEBUFFER_SRGB_EXT
            while self._g.glGetError():
                pass
        except self._g.GLError:
            pass

    def _ready(self, eye, colour=(0.0, 0.0, 0.0, 1.0)):
        """Takes an eye's next picture and gets it ready to draw in. False if there's none."""
        self._taken = texture = self.headset.take(eye.index)
        if not texture:
            return False
        g = self._g
        draw, out, n, _ = self._target(eye)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, out)
        if draw == out and n >= 2:
            self._late[0](g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_TEXTURE_2D, texture, 0, n)
        else:
            g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_TEXTURE_2D, texture, 0)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, draw)
        g.glViewport(0, 0, eye.width, eye.height)
        self._raw()
        g.glDisable(g.GL_SCISSOR_TEST)
        g.glDepthMask(True)
        g.glColorMask(True, True, True, True)
        g.glClearColor(*colour)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT | g.GL_STENCIL_BUFFER_BIT)
        self.hide(eye)
        return True

    def hide(self, eye):
        """What an eye's lens hides needn't be drawn: it's filled up to the front, right after its depth's cleared.
        (An eye's framebuffer is bound; all else is left as it was.)"""
        with self.world.unseen():
            self._hide(eye)

    def _hide(self, eye):
        g = self._g
        if self._masks[0] != self.headset.masks:
            for m in self._masks[1]:
                if m is not None:
                    m.delete()
            made = []
            for e in (0, 1):
                t = self.headset.mask(e).reshape(-1, 2)
                p = np.concatenate([t, np.zeros((len(t), 1), np.float32)], 1)
                made.append(self._scene.Mesh(p) if len(p) else None)
            self._masks = self.headset.masks, made
        mesh = None if eye.index is None else self._masks[1][eye.index]       # (a scope's isn't an eye)
        if mesh is None:
            return
        caps = [(c, g.glIsEnabled(c)) for c in (g.GL_DEPTH_TEST, g.GL_CULL_FACE, g.GL_STENCIL_TEST, g.GL_BLEND)]
        was = [int(g.glGetIntegerv(c)) for c in (g.GL_CURRENT_PROGRAM, g.GL_VERTEX_ARRAY_BINDING, g.GL_DEPTH_FUNC)]
        deep, colours = np.zeros(4, np.uint8), np.zeros(4, np.uint8)
        g.glGetBooleanv(g.GL_DEPTH_WRITEMASK, deep)
        g.glGetBooleanv(g.GL_COLOR_WRITEMASK, colours)
        s = self._shaders["mask"].use()
        left, right, up, down = eye.tangents
        s.set("part", (2 / (right - left), 2 / (up - down), (right + left) / (right - left), (up + down) / (up - down)))
        for c, _ in caps[1:]:
            g.glDisable(c)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthFunc(g.GL_ALWAYS)
        g.glDepthMask(True)
        g.glColorMask(False, False, False, False)
        mesh.draw()
        for c, on in caps:
            (g.glEnable if on else g.glDisable)(c)
        g.glColorMask(*map(bool, colours))
        g.glDepthMask(bool(deep[0]))
        g.glDepthFunc(was[2])
        g.glUseProgram(was[0])
        g.glBindVertexArray(was[1])

    _masks = None, (None, None)

    def _eye(self, eye, inside=False):
        """The rest of an eye's picture: a world of the game's own, the panels and the hands."""
        g = self._g
        draw, out, n, _ = self._target(eye)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, draw)
        g.glViewport(0, 0, eye.width, eye.height)
        if inside:
            self._edges(eye)
        elif self.scene is not None:
            self.scene(eye)
            g.glBindFramebuffer(g.GL_FRAMEBUFFER, draw)
            g.glViewport(0, 0, eye.width, eye.height)
        else:
            self._room(eye)
        self._flat(eye)
        if self.after is not None:
            self.after(eye)
        self._draw_hands(eye)
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(True)
        if draw != out:
            g.glBindFramebuffer(g.GL_READ_FRAMEBUFFER, draw)
            g.glBindFramebuffer(g.GL_DRAW_FRAMEBUFFER, out)
            g.glBlitFramebuffer(0, 0, eye.width, eye.height, 0, 0, eye.width, eye.height, g.GL_COLOR_BUFFER_BIT,
                                g.GL_NEAREST)
        elif not _platform.desktop():                    # (what's behind needn't be kept: it saves a phone's GPU work)
            g.glInvalidateFramebuffer(g.GL_FRAMEBUFFER, 1, np.array([g.GL_DEPTH_STENCIL_ATTACHMENT], np.uint32))
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)

    def _room(self, eye):
        g, s = self._g, self._shaders["room"].use()
        view = eye.view.copy()
        view[:3, 3] = 0.0
        s.set("back", np.linalg.inv(eye.projection(0.1, 10.0) @ view).astype(np.float32))
        s.set("eye", tuple(map(float, eye.position)))
        s.set("floor_", float(self.floor))
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_BLEND)
        g.glDisable(g.GL_CULL_FACE)
        self._whole.draw()

    def _edges(self, eye):
        """Darkens what's far aside while a stick moves or turns the player, if they like it so (likes()); and
        everything, with the head in a wall."""
        dark = max(self.posture.dark, self.blink.dark) if self.world.on else 0.0
        if self._going < 0.02 and dark < 0.02:
            return
        g, s = self._g, self._shaders["edges"].use()
        s.set("back", np.linalg.inv(eye.projection(0.1, 10.0)).astype(np.float32))
        s.set("wide", 1.5 - 0.95 * self._going if self._going >= 0.02 else 1e3)
        s.set("all", float(dark))
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        self._whole.draw()
        g.glEnable(g.GL_DEPTH_TEST)

    _flicked = False                                     # Menu + Y has done its work
    _going = 0.0                                         # how much a stick's moving the player, 0 to 1, not at once

    def _flat(self, eye, panels=None):
        g, size = self._g, self.size
        P = eye.projection(eye.near, eye.far) @ eye.view
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glDisable(g.GL_CULL_FACE)
        g.glDepthMask(False)
        if panels is None:                               # (what's on an arm is drawn after the arm)
            face = self.wrist.face if self.wrist is not None else None
            panels = [p for p in self._shown_panels() if p is not face]
        if self.layer in panels:                         # (what's drawn is all there, but where that shows through)
            g.glColorMask(False, False, False, True)
            g.glClearColor(0.0, 0.0, 0.0, 1.0)
            g.glClear(g.GL_COLOR_BUFFER_BIT)
            g.glColorMask(True, True, True, True)
        for p in sorted(panels, key=lambda p: (p is not self.marks, p.over)):          # (screens hide marks)
            (g.glDisable if p.over else g.glEnable)(g.GL_DEPTH_TEST)
            pic = p.picture
            at = self._at(p) @ np.diag([p.wide, p.high((pic.width, pic.height) if pic else size), 1.0, 1.0])
            if p is self.layer:                          # (it darkens what's behind it, and adds nothing)
                g.glBlendFuncSeparate(g.GL_ZERO, g.GL_ONE_MINUS_SRC_ALPHA, g.GL_ZERO, g.GL_ZERO)
            self._one(p, P @ at)
            g.glBlendFunc(g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glDepthMask(True)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)

    def solid(self, eye, mesh, at, tint=(1.0, 1.0, 1.0, 1.0), lit=1.0):
        """Draws a coloured Mesh at a 4x4 matrix."""
        s = self._shaders["solid"].use()
        s.set("at", (eye.projection(eye.near, eye.far) @ eye.view @ at).astype(np.float32))
        s.set("turn", np.asarray(at, np.float32))
        s.set("tint", tuple(tint))
        s.set("lit", float(lit))
        mesh.draw()

    def dress(self, wear=None, colour=(0.5, 0.35, 0.25), sleeve=(0.3, 0.3, 0.32), like=None):
        """What the player's hands look like when the game doesn't draw them itself: "skin", "shell", "glove", "suit"
        or "metal" in a colour, with a sleeve (procibattle's hifi.hands); like: (skin, sleeve), the names a character
        or an fps/ model has them by. dress() is what they have to begin with: those of whoever the player is in the
        hub's mirror, or gloves."""
        if like is not None:
            try:
                from procibattle.hifi import hands
            except ImportError:
                return
            how = hands.like(*like)
            wear, colour, sleeve = how["wear"], how["colour"], how["sleeve"]
        self._wears = _own_hands() if wear is None else (wear, tuple(colour), tuple(sleeve))

    def _hand_models(self):
        bare = self.body.hands                           # (at the end of an arm they've no sleeve)
        how = self._wears if bare is None else bare
        got = self.models.pop(how, None)
        if got is None:
            try:
                from procibattle.hifi import controls, hands
                got = {}
                for shape in controls.SHAPES:
                    if bare is not None:
                        a = hands.make(shape, *bare, step=body.STEP)
                    elif self._wears is None:
                        a = controls.hand(shape)
                    else:
                        wear, colour, sleeve = self._wears
                        a = hands.make(shape, wear, colour, step=0.0030, sleeve=sleeve)
                    about = np.array([-1.0, 1.0, -1.0], np.float32)          # (they look along +Z, as models do)
                    got[shape] = self._scene.Mesh(a["pos"] * about, a["nor"] * about, None, a["col"], a["idx"])
            except (ImportError, OSError):
                got = {"point": self._scene.Mesh.cube(0.05)}
        self.models[how] = got
        while len(self.models) > 4:                      # (those worn longest ago)
            for m in self.models.pop(next(iter(self.models))).values():
                m.delete()
        return got

    def _one(self, p, at, whole=False):
        """A panel's part of the canvas, or its own picture, with a matrix. whole: pixel for pixel."""
        g, s, pic = self._g, self._shaders["panel"].use(), p.picture
        w, h = self.canvas.width, self.canvas.height
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glBindTexture(g.GL_TEXTURE_2D, (pic or self.canvas).texture.id)
        x0, y0, x1, y1 = p.rect(self.size) if pic is None else (0, 0, w, h)
        s.set("picture", 0)
        s.set("at", at.astype(np.float32))
        s.set("part", (x0 / w, 1 - y1 / h, x1 / w, 1 - y0 / h))
        s.set("back", tuple(p.back) if p.back else (0.0, 0.0, 0.0, 0.0))
        s.set("alpha", float(p.alpha))
        s.set("whole", float(whole))
        self._quad.draw()

    def _useful(self, h):
        """Whether a hand has any business in the picture: not in a game that's seen from behind or from above, but for
        what it points at, touches or holds."""
        return not self.world.on or self.world.hands or self._menus or h.at is not None or h.on is not None or h.keeps

    def _draw_hands(self, eye):
        g = self._g
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_BLEND)
        g.glDisable(g.GL_CULL_FACE)
        self.body.draw(eye)
        self.works.draw(eye)
        self.blink.draw(eye)
        self.afar.draw(eye)
        models = self._hand_models()
        aim = self.world.aim() if self.world.on and not self._menus else None
        if aim is not None:                              # where a shot would go
            g.glDisable(g.GL_DEPTH_TEST)
            self.solid(eye, self._dot, place(aim * 12.0) @ np.diag([0.08, 0.08, 0.08, 1.0]), (1.0, 0.45, 0.3, 1.0), 0.0)
            g.glEnable(g.GL_DEPTH_TEST)
        for h in self._arm(eye):
            if not h.here or not self._useful(h) or not h.shown and h.on is None:
                continue
            held = None if h.keeps or self._menus else self.world.on_weapon(h.side)
            if held is not None:
                m = held @ np.diag([1.0 if h.side == 0 else -1.0, 1.0, -1.0, 1.0])       # (as they're modelled)
                if h.shown:
                    self.solid(eye, models.get("hold") or models["point"], m)
                continue
            if self.world.armed == h.side and not h.keeps and not self._menus:
                continue                                 # (the weapon has a hand on it)
            if h.at is not None:
                m = np.array(h.at)
            else:
                m = h.grip.matrix
                m[:3, :3] = h.aim.R                      # (a controller's grip leans: the hand goes the way it points)
            if h.side == 0:
                m = m @ np.diag([-1.0, 1.0, 1.0, 1.0])
            if h.shown:                                  # (a game may draw it itself: hands of who's played)
                self.solid(eye, models.get(h.shape) or models["point"], m)
            if h.on is None or h.touching or h.busy:
                if h.touching:
                    self._mark(eye, h, 0.008)
                continue
            far = h.on[3]
            ray = h.aim.matrix @ place((0, 0, -far / 2 - 0.05)) @ np.diag([0.002, 0.002, max(0.01, far - 0.1), 1.0])
            g.glEnable(g.GL_BLEND)
            g.glBlendFuncSeparate(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA, g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA)
            self.solid(eye, self._ray, ray, (0.5, 0.85, 1.0, 0.45), 0.0)
            g.glDisable(g.GL_BLEND)
            self._mark(eye, h, 0.007 * max(0.4, far))

    def _arm(self, eye):
        """The hands, to be drawn: the one with a display on its arm first, and then that, under the other's finger."""
        w = self.wrist
        if w is None or not w.face.shown or not self.hands[w.arm].here:
            yield from self.hands
            return
        yield self.hands[w.arm]
        for m, colour in w.solids():
            self.solid(eye, self._ray, m, colour)
        if w.lit > 0.02:
            self._flat(eye, [w.face])
            self._g.glDisable(self._g.GL_BLEND)
        yield self.hands[1 - w.arm]

    def _mark(self, eye, h, size):
        """A dot where a hand's pointing."""
        p, u, v, _ = h.on
        high = p.high(self.size)
        at = self._at(p) @ place(((u - 0.5) * p.wide, (0.5 - v) * high, 0.002)) @ np.diag([size, size, size, 1.0])
        down = self._down is not None and self._down[0] is h
        self.solid(eye, self._dot, at, (1.0, 0.75, 0.3, 1.0) if down else (0.6, 0.9, 1.0, 1.0), 0.0)

    def _add(self, eye, box, corner, k):
        """The panel that the headset shows itself, in the window: seen by an eye, k times its size."""
        g, p = self._g, self.layer
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
        g.glEnable(g.GL_SCISSOR_TEST)
        g.glScissor(*box)
        g.glViewport(int(corner[0]), int(corner[1]), int(eye.width * k), int(eye.height * k))
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE)
        at = self._at(p) @ np.diag([p.wide, p.high(self.size), 1.0, 1.0])
        self._one(p, eye.projection(eye.near, eye.far) @ eye.view @ at)
        g.glDisable(g.GL_BLEND)
        g.glDisable(g.GL_SCISSOR_TEST)
        g.glEnable(g.GL_DEPTH_TEST)

    def _mirror(self, shown, shot):
        """What the eyes see, in the window on a PC: the left one's, or both with no headset."""
        if not _platform.desktop() or shown[0][0].index and not self.headset.pretend:
            return
        import glfw
        g, handle = self._g, getattr(self.view.master, "_handle", None)
        if handle is None:
            return
        w, h = glfw.get_framebuffer_size(handle)
        if w <= 0 or h <= 0:
            return
        if not getattr(self, "_swap", False):
            self._swap = True
            glfw.swap_interval(0)                        # (the headset says when)
        g.glBindFramebuffer(g.GL_DRAW_FRAMEBUFFER, 0)
        g.glClearColor(0.0, 0.0, 0.0, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT)
        each = w // len(shown)
        for i, (eye, _) in enumerate(shown):
            g.glBindFramebuffer(g.GL_READ_FRAMEBUFFER, self._target(eye)[1])
            k = max(each / eye.width, h / eye.height) if len(shown) == 1 else min(each / eye.width, h / eye.height)
            a, b = min(eye.width, each / k), min(eye.height, h / k)
            x, y = i * each + (each - a * k) / 2, (h - b * k) / 2
            u, v = (eye.width - a) / 2, (eye.height - b) / 2
            g.glBlitFramebuffer(int(u), int(v), int(u + a), int(v + b), int(x), int(y), int(x + a * k), int(y + b * k),
                                g.GL_COLOR_BUFFER_BIT, g.GL_LINEAR)
            if self.layer is not None:                   # (the window hasn't the headset to show that)
                self._add(eye, (int(x), int(y), int(a * k), int(b * k)), (x - u * k, y - v * k), k)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
        if shot:
            from andopy_gui.gl._desktop import _save_frame
            _save_frame(types.SimpleNamespace(width=w, height=h), shot)
        glfw.swap_buffers(handle)

    def close(self):
        """Back to the window."""
        view = self.view
        view._vr = None
        ears.seat = None
        gamepad.set_source(self._pads)
        rumble.set_sink(None)
        view.__dict__.pop("_scale", None)
        if self._was_scale is not None:
            view._scale = self._was_scale
        view.__dict__.pop("size_px", None)
        if _platform.desktop():
            view._vsync_set = False
        g = self._g
        for draw, out, *_ in self._eyes.values():
            g.glDeleteFramebuffers(list({draw, out}))
        self._eyes = {}
        self.canvas.delete()
        self.headset.close()


# --------------------------------------------------------------------------- starting and stopping

_settings = {}


def _path():
    return os.path.join(os.path.dirname(gamepad._path()), "vr.json")


def settings():
    """What the player likes in a headset: {"inside"}: whether 3D games are all round them, or on the big screen; and
    what games keep there with keep()."""
    if not _settings:
        _settings["inside"] = True
        try:
            with open(_path()) as f:
                _settings.update(json.load(f))
        except (OSError, ValueError, TypeError):
            pass
    return _settings


def keep(**what):
    """Remembers what the player has chosen, for settings(): keep(swapped=True)."""
    settings().update(what)
    try:
        os.makedirs(os.path.dirname(_path()), exist_ok=True)
        with open(_path(), "w") as f:
            json.dump(settings(), f)
    except OSError:
        pass


def _own_hands():
    """The player's own, as Stage.dress() has them: (wear, colour, sleeve), or None for gloves."""
    try:
        wear, colour, sleeve = settings()["hands"]
        if wear in ("skin", "shell", "glove", "suit", "metal"):
            return wear, tuple(float(c) for c in colour)[:3], tuple(float(c) for c in sleeve)[:3]
    except (KeyError, TypeError, ValueError):
        pass
    return None


_trial = [None]                                          # seconds left to say that the headset's own panel's readable


def likes():
    """What the player likes, to choose, in an ImGui window: a game's options may have it too."""
    from andopy_gui import imgui, typist, wrist
    now = settings()
    posture.options()
    body.option()
    handling.option()
    blows.option()
    steps = bool(now.get("steps"))
    changed, on = imgui.checkbox("A hand keeps what it's taken till you squeeze again", bool(now.get("clasp")))
    if changed:
        keep(clasp=on)
    imgui.text("The right stick turns you")
    for name, on in (("smoothly", False), ("by steps", True)):
        imgui.same_line()
        if imgui.radio_button(name, steps == on) and steps != on:
            keep(steps=on)
    changed, on = imgui.checkbox("Darken the edges while a stick moves you", bool(now.get("edges")))
    if changed:
        keep(edges=on)
    wide = float(now.get("glasses", stereo.FOV))
    wrist.options()
    typist.option()
    blink.option()
    afar.option()
    handson.option()
    sharp = _trial[0] is not None or bool(now.get("layers"))
    changed, on = imgui.checkbox("Sharper words and menus (the headset shows them itself)", sharp)
    if changed:                                          # (tried first: not every headset's program can do it)
        _trial[0] = 15.0 if on else None
        keep(layers=False)
    changed, wide = imgui.slider_float("How far out words go", wide, 32.0, 56.0, "%.0f")
    if changed:
        keep(glasses=round(wide))
    low = float(now.get("low", stereo.LOW)) * 100
    changed, low = imgui.slider_float("And how low", low, 0.0, 40.0, "%.0f%%")
    if changed:
        keep(low=round(low) / 100)


def wanted():
    """Whether this program was started for a headset: ANDOPY_VR is "1" ("pretend": one that isn't there)."""
    return os.environ.get("ANDOPY_VR", "").strip().lower() not in ("", "0", "no", "off", "false")


def available():
    """Whether a headset's program is set up here (it may not be running)."""
    if os.environ.get("ANDOPY_VR", "").strip().lower() == "pretend":
        return True
    try:
        return runtime() is not None and (not _platform.on_android() or _native() is not None)
    except XrError:
        return False


def stage(view):
    """The view's Stage while it's shown in a headset, or None."""
    return getattr(view, "_vr", None)


def _gate():
    """A world of the hub's (andopy_gui.hub) waits here, all loaded, till the hub has let go of the headset: it says so
    in a file, $ANDOPY_VR_GATE.ready, and goes on once there's another, .go."""
    gate = os.environ.pop("ANDOPY_VR_GATE", "")
    if gate:
        with open(gate + ".ready", "w"):
            pass
        until = time.perf_counter() + 60.0
        while not os.path.exists(gate + ".go") and time.perf_counter() < until and os.path.isdir(os.path.dirname(gate)):
            time.sleep(0.01)


def start(view, headset=None, **options):
    """Shows a view in the headset from here on. Its Stage, or None (vr.why says why not). headset: a Pretend."""
    global why
    if stage(view) is not None:
        return stage(view)
    why = ""
    _gate()
    if not _platform.desktop():                          # (GL may not have been started yet)
        from andopy_gui.gl import _android
        _android._ensure_context()
    elif getattr(view.master, "_handle", None) is not None:      # (another window's may be: what's made is in it)
        import glfw
        glfw.make_context_current(view.master._handle)
    try:
        if headset is None:
            if os.environ.get("ANDOPY_VR", "").strip().lower() == "pretend":
                headset = Pretend()
            else:
                headset = _OpenXR(float(os.environ.get("ANDOPY_VR_SCALE") or 1.0))
        return Stage(view, headset, **options)
    except XrError as e:
        why = str(e)
        print("vr:", why, file=sys.stderr)
        return None


def stop(view):
    """Back to the window, or the phone's screen."""
    s = stage(view)
    if s is not None:
        s.close()


def quit(view):
    """Ends the program, if it's in a headset (it saves itself first, if it has said how: Stage.leaving)."""
    s = stage(view)
    if s is not None:
        s.quit()


def _maybe(view):
    """gl.run() asks at its start: the view's Stage, if the program was started for a headset."""
    if stage(view) is None and wanted() and not getattr(view, "_vr_tried", False):
        view._vr_tried = True
        if start(view) is None and _platform.on_android():
            raise XrError(why)                           # (nothing else could be seen)
    return stage(view)
