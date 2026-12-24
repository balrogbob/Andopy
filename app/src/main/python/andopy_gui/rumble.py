"""Vibration: the phone's own motor, or the gamepad's two when that is what's being played with.

    from andopy_gui import rumble
    rumble.play("hurt")                       # one of EFFECTS
    rumble.play("explosion", 0.4)             # fainter (farther off)
    rumble.pulse(0.2, strong=0.8, weak=0.3)   # one of your own: seconds, and how hard each motor goes
    rumble.steady(0.3, 0.1)                   # each frame, for as long as it lasts (a rough road): gamepads only

It goes to the gamepad while the player is using one, and to the phone while they play by touch; with a keyboard
and mouse nothing shakes. A faint effect never cuts a harder one short. Where nothing can vibrate (a PC without a
gamepad, a Mac) the calls do nothing.

The player's choice (on or off, and how hard) is saved for every game: controls.option(ctl) shows it, or
rumble.option() on its own. Keep to moments the player feels in the game's world, such as being hit, landing or a
gun's kick: a phone that buzzes at everything is soon switched off.

On Android the app plays the pattern; on a PC a gamepad's motors are driven here, through evdev on Linux (the
player needs to be allowed to write to the gamepad's /dev/input device, as desktop systems set up) and XInput on
Windows.
"""

import ctypes
import glob
import json
import os
import struct
import sys
import time

__all__ = ["EFFECTS", "play", "pulse", "steady", "stop", "settings", "save_settings", "option", "available"]

# name: ((seconds, strong motor, weak motor), ...), each 0..1. A phone has the harder of the two.
EFFECTS = {
    "tick": ((0.012, 0.0, 0.35),),                                  # a choice clicking into place
    "tap": ((0.025, 0.0, 0.6),),                                    # picking up, putting down
    "shot": ((0.045, 0.25, 0.7),),                                  # a gun's kick
    "strike": ((0.06, 0.35, 0.8),),                                 # a blow of yours that lands
    "block": ((0.05, 0.5, 0.3),),
    "jolt": ((0.09, 0.7, 0.4),),                                    # a hard landing, a bump
    "hurt": ((0.14, 0.8, 0.5), (0.08, 0.35, 0.1)),
    "crash": ((0.22, 1.0, 0.8), (0.18, 0.4, 0.2)),
    "explosion": ((0.18, 1.0, 1.0), (0.22, 0.7, 0.3), (0.25, 0.3, 0.0)),
    "heavy": ((0.12, 0.9, 0.0), (0.1, 0.0, 0.0), (0.16, 0.6, 0.0)),        # a giant's footfall
    "heartbeat": ((0.06, 0.5, 0.0), (0.1, 0.0, 0.0), (0.09, 0.35, 0.0)),
    "success": ((0.04, 0.0, 0.5), (0.07, 0.0, 0.0), (0.04, 0.0, 0.5), (0.07, 0.0, 0.0), (0.12, 0.3, 0.9)),
    "fail": ((0.16, 0.6, 0.0), (0.09, 0.0, 0.0), (0.3, 0.45, 0.0)),
}


def _path():
    base = os.environ.get("ANDOPY_WORKSPACE") or os.path.join(os.path.expanduser("~"), ".andopy")
    return os.path.join(base, "rumble.json")


_settings = {}


def settings():
    """{"on": whether anything vibrates, "strength": how hard, 0.1 to 1}, saved for every game."""
    if not _settings:
        _settings.update(on=True, strength=1.0)
        try:
            with open(_path()) as f:
                got = json.load(f)
            _settings["on"] = bool(got.get("on", True))
            _settings["strength"] = min(1.0, max(0.1, float(got.get("strength", 1.0))))
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    return _settings


def save_settings():
    """Remembers settings() for every game."""
    try:
        os.makedirs(os.path.dirname(_path()), exist_ok=True)
        with open(_path(), "w") as f:
            json.dump(settings(), f)
    except OSError:
        pass


# --------------------------------------------------------------------------- playing

_sink = None                    # tests: called with (where, pattern) in place of the motors
_now = {"until": -1.0, "level": 0.0, "steady": -1.0}


def set_sink(func):
    """Sends every pattern to func("pad" or "phone", ((seconds, strong, weak), ...)) and to no motor; None: back to
    the motors."""
    global _sink
    _sink = func
    _now.update(until=-1.0, level=0.0, steady=-1.0)


def _where():
    """What the player is holding: ("pad", its Gamepad), ("phone", the app), or (None, None)."""
    from andopy_gui import gamepad
    pads = gamepad.current()
    if pads is None:
        return None, None
    if pads.active and pads.connected:
        return "pad", pads
    app = getattr(pads.view, "_app", None)
    if app is None or (pads.controls is not None and pads.controls.mode != "touch"):
        return None, None
    return "phone", app


def available():
    """Whether something would vibrate now, as far as can be known."""
    return _where()[0] is not None


def play(effect, strength=1.0):
    """Plays one of EFFECTS, at strength 0..1 of its own. True if it was sent."""
    return _send(EFFECTS[effect], strength)


def pulse(seconds, strong=0.6, weak=0.4):
    """One pulse: each motor's strength 0..1 (strong is the slow, heavy one). True if it was sent."""
    return _send(((min(2.0, float(seconds)), strong, weak),))


def steady(strong, weak=0.0):
    """Keeps the gamepad's motors going for as long as it's called each frame. Quieter than any effect playing."""
    t = time.perf_counter()
    if strong + weak < 0.03 or t < _now["until"] and _now["steady"] < 0 or t < _now["steady"] or _where()[0] != "pad":
        return False
    if not _send(((0.16, strong, weak),)):
        return False
    _now["steady"], _now["until"] = t + 0.1, -1.0               # sent again before it runs out; anything may cut in
    return True


def _send(pattern, strength=1.0):
    s = settings()
    k = min(1.0, max(0.0, float(strength))) * s["strength"]
    if not s["on"] or k < 0.03:
        return False
    where, to = _where()
    if where is None:
        return False
    t = time.perf_counter()
    level = max(max(a, b) for _, a, b in pattern) * k
    if t < _now["until"] and level < _now["level"] * 0.8:
        return False                                            # something harder is still going
    pattern = tuple((float(d), min(1.0, max(0.0, a * k)), min(1.0, max(0.0, b * k))) for d, a, b in pattern)
    _now.update(until=t + sum(p[0] for p in pattern), level=level, steady=-1.0)
    if _sink is not None:
        _sink(where, pattern)
    elif where == "phone":
        _android(to, None, pattern)
    elif getattr(to.view, "_app", None) is not None:
        _android(to.view._app, to.state.dev, pattern)
    else:
        _motors.start(pattern, to.state.name)
    return True


def stop():
    """Stops whatever is vibrating."""
    _now.update(until=-1.0, level=0.0, steady=-1.0)
    where, to = _where()
    if _sink is None and where == "pad" and getattr(to.view, "_app", None) is None:
        _motors.stop()
    elif _sink is None and where is not None:
        app = to if where == "phone" else to.view._app
        _android(app, None if where == "phone" else to.state.dev, ())


def _android(app, dev, pattern):
    """To the app: "ms", "strong" and "weak" of each part, 0..255; "dev" the gamepad's (left out: the phone)."""
    cmd = {"op": "rumble", "ms": [max(1, int(d * 1000 + 0.5)) for d, _, _ in pattern],
           "strong": [int(a * 255 + 0.5) for _, a, _ in pattern], "weak": [int(b * 255 + 0.5) for _, _, b in pattern]}
    if dev is not None:
        cmd["dev"] = dev
    app.send(cmd)


# --------------------------------------------------------------------------- a PC's gamepads

class _Motors:
    """Steps a pattern through a gamepad's motors, a part at a time (frame(), from the view's gamepad)."""

    def __init__(self):
        self.pattern, self.next, self.out, self.name = [], 0.0, None, None

    def start(self, pattern, name):
        if self.out is None or name != self.name:
            self.name = name
            self.out = _open(name)
        self.pattern, self.next = list(pattern), 0.0
        self.frame()

    def frame(self):
        if self.pattern is None or not self.pattern and not self.next:
            return
        t = time.perf_counter()
        if t < self.next:
            return
        if self.pattern:
            seconds, strong, weak = self.pattern.pop(0)
            self.next = t + seconds
            self.out(strong, weak, seconds)
        else:
            self.next = 0.0
            self.out(0.0, 0.0, 0.0)

    def stop(self):
        if self.next:
            self.pattern = []
            self.next = 0.0
            self.out(0.0, 0.0, 0.0)


_motors = _Motors()


def frame():
    """Moves a PC gamepad's pattern on (each view's gamepad does this every frame)."""
    _motors.frame()


def _nothing(strong, weak, seconds):
    pass


def _open(name):
    """A function (strong, weak, seconds) that sets the motors of the gamepad called name."""
    try:
        if sys.platform.startswith("linux"):
            return _evdev(name)
        if sys.platform == "win32":
            return _xinput()
    except (OSError, AttributeError, ValueError):
        pass
    return _nothing


# Linux: force feedback on the gamepad's event device (linux/input.h)

_EV_FF, _FF_RUMBLE = 0x15, 0x50
_POINTER = struct.calcsize("P")
_EFFECT = 48 if _POINTER == 8 else 44                           # sizeof(struct ff_effect)


def _ioc(way, nr, size):
    return way << 30 | size << 16 | ord("E") << 8 | nr


def _ff_effect(ident, strong, weak, seconds):
    """struct ff_effect for a rumble; ident -1: a new one."""
    head = struct.pack("=HhHHHHH2x", _FF_RUMBLE, ident, 0, 0, 0, max(1, min(0x7fff, int(seconds * 1000))), 0)
    return bytearray((head + struct.pack("=HH", int(strong * 0xffff), int(weak * 0xffff))).ljust(_EFFECT, b"\0"))


def _evdev(name):
    import fcntl
    found = []
    for path in sorted(glob.glob("/dev/input/event*")):
        try:
            fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except OSError:
            continue                                            # not ours to write to: not a gamepad, as a rule
        bits, label = bytearray(16), bytearray(256)
        try:
            fcntl.ioctl(fd, _ioc(2, 0x20 + _EV_FF, len(bits)), bits)
            fcntl.ioctl(fd, _ioc(2, 0x06, len(label)), label)
        except OSError:
            bits = bytearray(16)
        if bits[_FF_RUMBLE // 8] >> _FF_RUMBLE % 8 & 1:
            found.append((label.split(b"\0")[0].decode("utf-8", "replace"), fd))
        else:
            os.close(fd)
    if not found:
        return _nothing
    # GLFW gives its gamepad database's name, which isn't always the device's: the likest, else the first
    words = set(name.lower().split())
    best = max(found, key=lambda x: (x[0] == name, len(words & set(x[0].lower().split()))))
    for other in found:
        if other is not best:
            os.close(other[1])
    fd, state = best[1], {"id": -1}

    def out(strong, weak, seconds):
        try:
            if strong or weak:
                effect = _ff_effect(state["id"], strong, weak, seconds + 0.05)
                fcntl.ioctl(fd, _ioc(1, 0x80, _EFFECT), effect)
                state["id"] = struct.unpack_from("=h", effect, 2)[0]
            if state["id"] >= 0:
                os.write(fd, struct.pack("@llHHi", 0, 0, _EV_FF, state["id"], 1 if strong or weak else 0))
        except OSError:                                         # unplugged: looked for again next time
            if _motors.out is out:
                _motors.out = None
                _motors.pattern, _motors.next = [], 0.0
            try:
                os.close(fd)
            except OSError:
                pass
    return out


# Windows: XInput, whose four gamepads GLFW doesn't number, so all of them

def _xinput():
    dll = None
    for lib in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
        try:
            dll = ctypes.WinDLL(lib)
            break
        except OSError:
            continue
    if dll is None:
        return _nothing

    def out(strong, weak, seconds):
        for k in range(4):
            dll.XInputSetState(k, ctypes.byref((ctypes.c_ushort * 2)(int(strong * 0xffff), int(weak * 0xffff))))
    return out


# --------------------------------------------------------------------------- the player's choice

def option():
    """A Dear ImGui checkbox and a slider for settings() (nothing where nothing can vibrate). controls.option()
    has it already."""
    from andopy_gui import imgui
    if not available():
        return
    s = settings()
    changed, s["on"] = imgui.checkbox("Vibration", s["on"])
    if s["on"]:
        imgui.same_line()
        imgui.set_next_item_width(imgui.get_font_size() * 7)
        _, s["strength"] = imgui.slider_float("##vibration", s["strength"], 0.1, 1.0, "%.1f")
        changed = changed or imgui.is_item_deactivated_after_edit()
    if changed:
        save_settings()
        play("jolt")                                            # what it feels like now
