"""Gamepads: play with a controller, on a PC (GLFW) or Android (USB or Bluetooth), beside touch and keys.

Every GL view reads the gamepad by itself, once a frame, so a program does nothing to get the menus:
the d-pad or left stick moves through Dear ImGui's windows, A presses, B goes back (Escape), and the right
stick moves a pointer that RT clicks. A game says what its buttons do in play:

    from andopy_gui import controls, gl, touch

    fire = pad.button((0.8, 0.6, 1, 1), name="fire")        # a touch button, a stick and a look area as ever
    move, look = pad.stick((0, 0.3, 0.45, 1)), pad.drag((0.45, 0.1, 1, 1))
    ctl = controls.Controls(view)
    ctl.pads.bind({"rt": ("@fire", "Fire"), "x": ("f", "Use"), "start": ("Escape", "Menu")})

    def draw(f):
        ctl.update(playing=game["state"] == "play")         # False: the gamepad works the menus instead

A target is "@name", the touch layer's button of that name (held and pressed read as if a finger were on
it), or a Tk keysym ("space", "Escape", "f"), pressed as if on a keyboard; "@ward|g" is the key when
there is no such button. "mouse2" and "mouse3" click those buttons, and "wheel_up" and "wheel_down" turn
the wheel a notch (for games with controls.Controls). bind(..., menus={"y": ("w", "Ward")}) has keys for the
menus too, on buttons they leave free (x, y, select, lt, ls, rs). The left stick is the view's touch stick
(else the keys W, A, S and D), the right one its look area. With pointer=True (strategy games) the left
stick moves a pointer in play too: A is a click or a finger (hold it to drag), X a right click, the right
stick pans (stick_keys) and LT and RT are the wheel.

Buttons go by place, whatever is printed on them: a (bottom), b (right), x (left), y (top); lb, rb, lt, rt;
select, start; ls, rs (the sticks pressed in); up, down, left, right (the d-pad).

    pads = gamepad.layer(view)
    pads.connected, pads.active            # one is plugged in; it is what the player used last
    pads.state.axes["lx"], pads.state.buttons
    pads.prompt("@fire", "Space")          # "RT" while the gamepad is in use, "Space" otherwise
    gamepad.every(view)                    # a State for each of them: several players at one screen
    gamepad.set_source(lambda: gamepad.State({"lx": 1.0}, {"a"}))      # tests and replays: a made-up gamepad
"""

import json
import math
import os
import sys
import time
import types

from andopy_gui import ears, rumble

__all__ = ["State", "Gamepad", "BUTTONS", "NAMES", "layer", "current", "read", "every", "set_source", "settings",
           "save_settings"]

BUTTONS = ("a", "b", "x", "y", "lb", "rb", "lt", "rt", "select", "start", "ls", "rs", "up", "down", "left", "right")
NAMES = {"a": "A", "b": "B", "x": "X", "y": "Y", "lb": "LB", "rb": "RB", "lt": "LT", "rt": "RT", "select": "Select",
         "start": "Start", "ls": "Left stick press", "rs": "Right stick press", "up": "D-pad up",
         "down": "D-pad down", "left": "D-pad left", "right": "D-pad right"}
AXES = ("lx", "ly", "rx", "ry", "lt", "rt")
DEAD = 0.18             # how far a stick rests from its middle
TRIGGER = 0.4           # how far a trigger goes before it counts as pressed
LOOK = 620.0            # Tk units a second of look at full tilt (as a finger's drag)
POINTER = 620.0         # Tk units a second the pointer moves
WHEEL = 7.0             # notches a second at full pull
FINGER = -77            # the pointer's finger on the touch layer
_NAV = {"up": "gamepad_dpad_up", "down": "gamepad_dpad_down", "left": "gamepad_dpad_left",
        "right": "gamepad_dpad_right", "a": "gamepad_face_down", "x": "gamepad_face_left",
        "lb": "gamepad_l1", "rb": "gamepad_r1"}
_ARROWS = {"up": "Up", "down": "Down", "left": "Left", "right": "Right", "a": "Return"}


class State:
    """A gamepad at one moment. axes: lx, ly, rx, ry (-1..1, right and down positive), lt, rt (0..1);
    buttons: the names held (BUTTONS); dev: Android's number for it; names: what its own buttons are called, where
    that isn't NAMES."""

    __slots__ = ("axes", "buttons", "name", "dev", "names")

    def __init__(self, axes=None, buttons=(), name="Gamepad", dev=None, names=None):
        self.axes = dict.fromkeys(AXES, 0.0)
        self.axes.update(axes or {})
        self.buttons = set(buttons)
        self.name, self.dev, self.names = name, dev, names or NAMES

    def stick(self, side):
        """(x, y) of the "l" or "r" stick, its dead zone taken off and never past 1."""
        x, y = self.axes[side + "x"], self.axes[side + "y"]
        n = math.hypot(x, y)
        if n <= DEAD:
            return 0.0, 0.0
        k = min(1.0, (n - DEAD) / (0.97 - DEAD)) / n
        return x * k, y * k

    @staticmethod
    def slowed(x, y, k):
        """The axes for a stick at x and y to give k (0 to 1) of what it would: that's not k of the axes, most of which
        its dead zone would take."""
        n = math.hypot(x, y)
        if n <= DEAD or k >= 1.0:
            return x, y
        to = (DEAD + min(1.0, (n - DEAD) / (0.97 - DEAD)) * (0.97 - DEAD) * k) / n
        return x * to, y * to

    def __repr__(self):
        return f"<State {self.name} {sorted(self.buttons)}>"


# --------------------------------------------------------------------------- where gamepads come from

_source = None


def set_source(func):
    """Reads the gamepad from func() (a State, or None when there is none) in place of the real one; None: the
    real one again."""
    global _source
    _source = func


def read(view=None):
    """The gamepad's State now, or None with none connected (of several, the one in use)."""
    if _source is not None:
        return _source()
    pads = every(view)
    return max(pads, key=_busy) if pads else None


def every(view=None):
    """The State of each gamepad that's connected, always in the same order: a player for each."""
    if _source is not None:
        return [s for s in (_source(),) if s is not None]
    return plugged(view)


def plugged(view=None):
    """The State of each real gamepad, whatever set_source has put in their place."""
    app = getattr(view, "_app", None)
    if app is not None:                                # Android: the app's events keep these (tkinter)
        return [State(p["axes"], p["buttons"], p.get("name") or "Gamepad", dev)
                for dev, p in getattr(app, "pads", {}).items()]
    return _glfw()


def _busy(s):
    return len(s.buttons) * 2 + max(math.hypot(*s.stick("l")), math.hypot(*s.stick("r")), s.axes["lt"], s.axes["rt"])


_GLFW = {"a": "A", "b": "B", "x": "X", "y": "Y", "lb": "LEFT_BUMPER", "rb": "RIGHT_BUMPER", "select": "BACK",
         "start": "START", "ls": "LEFT_THUMB", "rs": "RIGHT_THUMB", "up": "DPAD_UP", "down": "DPAD_DOWN",
         "left": "DPAD_LEFT", "right": "DPAD_RIGHT"}
_seen = {"at": -9.0, "ids": []}


def _glfw():
    glfw = sys.modules.get("glfw")
    if glfw is None:
        return []
    try:
        now = time.monotonic()
        if now - _seen["at"] > 1.0:                    # looking for new ones is the slow part: once a second
            _seen["at"] = now
            _seen["ids"] = [j for j in range(glfw.JOYSTICK_LAST + 1)
                            if glfw.joystick_present(j) and glfw.joystick_is_gamepad(j)]
        out = []
        for j in _seen["ids"]:
            s = glfw.get_gamepad_state(j)
            if not s:
                continue
            ax = [float(v) for v in s.axes]
            names = {n for n, g in _GLFW.items() if s.buttons[getattr(glfw, "GAMEPAD_BUTTON_" + g)]}
            name = glfw.get_gamepad_name(j)
            out.append(State({"lx": ax[0], "ly": ax[1], "rx": ax[2], "ry": ax[3],
                              "lt": (ax[4] + 1) / 2, "rt": (ax[5] + 1) / 2}, names,
                             name.decode("utf-8", "replace") if isinstance(name, bytes) else name or "Gamepad"))
        return out
    except Exception:  # noqa: BLE001  an older GLFW, or one that has shut down: no gamepad
        return []


# --------------------------------------------------------------------------- the player's settings

def _path():
    base = os.environ.get("ANDOPY_WORKSPACE") or os.path.join(os.path.expanduser("~"), ".andopy")
    return os.path.join(base, "gamepad.json")


_settings = {}


def settings():
    """{"look": the look's speed (1 is usual), "invert": look up by pulling down}, saved for every game."""
    if not _settings:
        _settings.update(look=1.0, invert=False)
        try:
            with open(_path()) as f:
                got = json.load(f)
            _settings["look"] = min(3.0, max(0.2, float(got.get("look", 1.0))))
            _settings["invert"] = bool(got.get("invert", False))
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


# --------------------------------------------------------------------------- a view's gamepad

class Gamepad:
    """What the gamepad does in one view (gamepad.layer(view) makes it; the view steps it each frame)."""

    def __init__(self, view):
        self.view = view
        self.state = State()
        self.connected = False
        self.active = False         # the gamepad is what the player used last
        self.playing = False        # binds and sticks play the game; otherwise the gamepad works the menus
        self.pointer_play = False   # the left stick moves a pointer in play
        self.binds = {}             # button -> (target, label)
        self.menu_binds = {}        # the same, while the gamepad works the menus (keysyms only)
        self.stick_keys = ("w", "a", "s", "d")
        self.pointer = None         # (x, y) in pixels, while the gamepad moves one
        self.controls = None        # the view's controls.Controls, if it has them
        self.pressed = set()        # buttons that went down this frame
        self.held = set()           # buttons down now, triggers too
        self._stale = set()         # down since before the mode changed: ignored until they come up
        self._mode = "menu"
        self._keys = {}             # keysym -> what holds it down
        self._nav = set()           # ImGui keys down
        self._buttons = {}          # button -> what its press reached: a touch Button or a keysym
        self._finger = self._shown = False
        self._t = self._bound = None

    # -- set up

    def bind(self, binds=None, pointer=False, stick_keys=("w", "a", "s", "d"), menus=None):
        """What the buttons do in play: {button: target or (target, label)} (see the module's doc). None: nothing.
        pointer: the left stick moves a pointer. stick_keys: up, left, down, right for a stick with nothing else
        to move. menus: keys for buttons the menus leave free. The same again changes nothing, so a game with
        several ways to play can say each frame which it is in."""
        want = (binds, pointer, tuple(stick_keys), menus)
        if want == self._bound:
            return
        self._let_go()
        self._bound = want
        self.binds, self.menu_binds = {}, {}
        for into, given in ((self.binds, binds), (self.menu_binds, menus)):
            for name, t in (given or {}).items():
                if name not in BUTTONS:
                    raise ValueError(f"no gamepad button {name!r}: use {', '.join(BUTTONS)}")
                into[name] = (t, "") if isinstance(t, str) else tuple(t)
        if pointer:
            self.binds.setdefault("x", ("mouse3", "Right click"))
        self.pointer_play, self.stick_keys = pointer, tuple(stick_keys)

    def prompt(self, target, other):
        """What to press for a target: the gamepad button's name while the gamepad is in use, else other."""
        if self.active:
            for name, (t, _) in (self.binds if self.playing else self.menu_binds or self.binds).items():
                if t == target or target in t.split("|"):
                    return self.state.names.get(name, NAMES[name])
        return other

    def help(self):
        """[(button's name, what it does)] for the binds with labels, and the sticks."""
        names = {**NAMES, **self.state.names}
        out = [("Left stick", "Pointer" if self.pointer_play else "Move")]
        if self.pointer_play:
            out += [("A", "Click"), ("Right stick", "Pan"), ("LT RT", "Zoom")]
            if "pointer" in names:                     # (it has a better way to point: a hand's)
                out = [(names["pointer"], "Click"), ("Right stick", "Pan"), ("Left stick", "Zoom")]
        elif self._look_area() is not None:
            out.append(("Right stick", "Look"))
        return out + [(names[n], label) for binds in (self.binds, self.menu_binds) for n, (_, label) in binds.items()
                      if label]

    # -- each frame

    def frame(self, dt=None):
        """Reads the gamepad and passes on what changed (the view does this at the start of each frame)."""
        global _current
        _current = self
        rumble.frame()
        ears.frame()
        now = time.perf_counter()
        dt = min(0.1, max(0.0, now - self._t)) if self._t is not None else 1 / 60
        self._t = now
        state = read(self.view) if self._focused() else None
        if state is None:
            if self.connected:
                self._let_go()
                self.state, self.held, self.pressed = State(), set(), set()
                self.connected = self.active = False
            return
        self.connected, self.state = True, state
        held = set(state.buttons)
        for t in ("lt", "rt"):
            if state.axes[t] > (TRIGGER * 0.6 if t in self.held else TRIGGER):
                held.add(t)
        self.pressed, gone = held - self.held, self.held - held
        self.held = held
        if self.pressed or _busy(state) > 0.3:
            self.active = True
        mode = "menu" if not self.playing else "pointer" if self.pointer_play else "play"
        if mode != self._mode:
            self._let_go()
            self._mode, self._stale = mode, set(held)
            self.pressed = set()
        self._stale &= held
        live = held - self._stale
        if mode == "menu":
            self._menu(live, dt)
        else:
            self._play(self.pressed - self._stale, gone, live, dt)

    def _focused(self):
        """Whether the view's window has the keyboard: a gamepad plays the window in front."""
        handle = getattr(getattr(self.view, "master", None), "_handle", None)
        glfw = sys.modules.get("glfw")
        if handle is None or glfw is None or _source is not None:
            return True
        on = bool(glfw.get_window_attrib(handle, glfw.FOCUSED))
        self._had_focus = on or getattr(self, "_had_focus", False)
        return on or not self._had_focus               # a window system with no focus to give: always

    # -- the menus

    def _menu(self, live, dt):
        ui = getattr(self.view, "_imgui", None)
        lx, ly = self.state.stick("l")
        go = set(live)
        for name, on in (("left", lx < -0.55), ("right", lx > 0.55), ("up", ly < -0.55), ("down", ly > 0.55)):
            if on:
                go.add(name)
        if ui is not None and ui.io is not None:
            if "a" in go and "a" in self.pressed and not ui.chosen() and self.pointer is None:
                go.add("down")                         # nothing chosen yet: the first press shows what A would do
                go.discard("a")
                self._stale.add("a")
            want = {k for b, k in _NAV.items() if b in go and b not in self.menu_binds}
            if "b" in live and (ui.busy() or "gamepad_face_right" in self._nav):
                want.add("gamepad_face_right")         # B closes a list or lets go of a slider before the menu
            for key, on in [(k, True) for k in want - self._nav] + [(k, False) for k in self._nav - want]:
                ui.gamepad_key(key, on)
            if want:
                self._hide()
            self._nav = want
        else:
            self._hold({s: b for b, s in _ARROWS.items() if b in go})
        for b in ("b", "start"):
            if b in self.pressed and b not in self._stale and not (b == "b" and ui is not None and ui.busy()):
                self._tap("Escape")
        for b in self.pressed & set(self.menu_binds):
            if b not in self._stale:
                self._tap(self.menu_binds[b][0])
        self._point(self.state.stick("r"), "rt" in live, dt)

    # -- play

    def _play(self, pressed, gone, live, dt):
        for name in gone:
            self._release(name)
        for name in BUTTONS:
            if name in pressed and name in self.binds:
                self._press(name, self.binds[name][0])
        for name, t in self._buttons.items():          # how far a trigger is pulled (a racing car's pedals)
            if name in ("lt", "rt") and not isinstance(t, str):
                t.pad_amount = self.state.axes[name] or None        # (None: a trigger that is only a button)
        lx, ly = self.state.stick("l")
        rx, ry = self.state.stick("r")
        if self.pointer_play:
            self._point((lx, ly), "a" in live and "a" not in self.binds, dt)
            self._steer(rx, ry)
            pull = (0 if "rt" in self.binds else self.state.axes["rt"]) - \
                (0 if "lt" in self.binds else self.state.axes["lt"])
            if abs(pull) > 0.1:
                self._wheel(pull * WHEEL * dt)
            return
        if "up" not in self.binds and "left" not in self.binds:        # a d-pad with nothing else to do moves too
            lx = max(-1.0, min(1.0, lx + ("right" in live) - ("left" in live)))
            ly = max(-1.0, min(1.0, ly + ("down" in live) - ("up" in live)))
        stick = next((r for r in self._regions() if hasattr(r, "pad_value")), None)
        for r in self._regions(enabled=False):
            if hasattr(r, "pad_value"):
                r.pad_value = (lx, ly) if r is stick else (0.0, 0.0)
        if stick is None:
            self._steer(lx, ly)
        area = self._look_area()
        if area is not None and (rx or ry):
            s, n = settings(), math.hypot(rx, ry)
            k = LOOK * self._scale() * s["look"] * dt * (0.35 + 0.65 * n)      # slow near the middle, for aiming
            area.pad_move(rx * k, ry * k * 0.65 * (-1 if s["invert"] else 1))

    def _regions(self, enabled=True):
        tl = getattr(self.view, "_touch_layer", None)
        return [r for r in tl._regions if r.enabled or not enabled] if tl is not None else []

    def _look_area(self):
        return next((r for r in self._regions() if hasattr(r, "pad_move")), None)

    def _press(self, name, target):
        for t in target.split("|"):
            if t in ("mouse2", "mouse3", "wheel_up", "wheel_down"):
                c = self.controls
                if c is not None and t.startswith("mouse"):
                    c.clicked.add(int(t[5:]))
                elif c is not None:
                    c.wheel += 1.0 if t == "wheel_up" else -1.0
                return
            if not t.startswith("@"):
                self._buttons[name] = t
                self._hold_key(t, name)
                return
            btn = next((r for r in self._regions() if r.name == t[1:] and hasattr(r, "pad_down")), None)
            if btn is not None:
                self._buttons[name] = btn
                btn.pad_down()
                return

    def _release(self, name):
        t = self._buttons.pop(name, None)
        if isinstance(t, str):
            self._drop_key(t, name)
        elif t is not None and t not in self._buttons.values():
            t.pad_up()

    def _steer(self, x, y):
        up, left, down, right = self.stick_keys
        self._hold({k: "stick" for k, on in ((up, y < -0.4), (left, x < -0.4), (down, y > 0.4), (right, x > 0.4))
                    if on})

    # -- keys, as if typed (Dear ImGui is not told: the menus have their own way)

    def _key(self, kind, sym):
        try:
            self.view.event_generate(f"<{kind}-{sym}>", from_pad=True)
        except Exception:  # noqa: BLE001  the window is closing
            pass

    def _hold_key(self, sym, by):
        new = sym not in self._keys
        self._keys.setdefault(sym, set()).add(by)
        if new:
            self._key("KeyPress", sym)

    def _drop_key(self, sym, by):
        who = self._keys.get(sym)
        if who is not None:
            who.discard(by)
            if not who:
                del self._keys[sym]
                self._key("KeyRelease", sym)

    def _hold(self, want):
        """Holds just these keys for the stick (or the menus' arrows)."""
        for sym in [s for s, who in self._keys.items() if "stick" in who and s not in want]:
            self._drop_key(sym, "stick")
        for sym in want:
            self._hold_key(sym, "stick")

    def _tap(self, sym):
        self._key("KeyPress", sym)
        self._key("KeyRelease", sym)

    # -- the pointer

    def _scale(self):
        s = getattr(self.view, "_scale", None)
        return float(s()) if callable(s) else 1.0

    def _event(self):
        s = self._scale()
        x, y = self.pointer[0] / s, self.pointer[1] / s
        return types.SimpleNamespace(pointer=FINGER, x=int(x), y=int(y), fx=x, fy=y, dx=0.0, dy=0.0, num=1, ms=None,
                                     from_pad=True)

    def _point(self, stick, down, dt):
        """Moves the pointer by a stick; down: its button is held (a finger on the view, a click)."""
        x, y = stick
        w, h = getattr(self.view, "size_px", None) or (1.0, 1.0)
        first = self.pointer is None and (down or self.active and self._mode == "pointer")
        if x or y or first:
            self._shown = True
            px, py = self.pointer or (w / 2, h / 2)
            n = math.hypot(x, y)
            k = POINTER * self._scale() * dt * (0.3 + 0.9 * n)
            self.pointer = (min(w - 1.0, max(0.0, px + x * k)), min(h - 1.0, max(0.0, py + y * k)))
            if self.controls is not None:
                self.controls.pointer = self.pointer
            ui = getattr(self.view, "_imgui", None)
            if ui is not None and not self._finger:
                ui.hover(*self.pointer)
        if self.pointer is None:
            return
        from andopy_gui import touch
        tl = touch.layer(self.view)
        if down and not self._finger:
            self._finger = True
            tl._down(self._event())
        elif self._finger and not down:
            self._finger = False
            tl._up(self._event())
        elif self._finger and (x or y):
            tl._move(self._event())

    def _wheel(self, notches):
        ui = getattr(self.view, "_imgui", None)
        if ui is not None and ui.wants_mouse:
            ui.io.add_mouse_wheel_event(0.0, notches)
        elif self.controls is not None:
            self.controls.wheel += notches

    def _hide(self):
        if self.pointer is not None and not self._finger:
            self.pointer = None
            ui = getattr(self.view, "_imgui", None)
            if ui is not None:
                ui.hover(-3.4e38, -3.4e38)

    def draw(self):
        """Draws the pointer over everything (imgui.Renderer.render does this)."""
        if self.pointer is None or not self.active:
            return
        from andopy_gui import imgui
        dl, s = imgui.get_foreground_draw_list(), self._scale()
        x, y = self.pointer
        pts = [(x, y), (x, y + 17 * s), (x + 4.5 * s, y + 13 * s), (x + 12 * s, y + 12 * s)]
        dl.add_triangle_filled(pts[0], pts[1], pts[2], imgui.color_u32(1, 1, 1))
        dl.add_triangle_filled(pts[0], pts[2], pts[3], imgui.color_u32(1, 1, 1))
        dl.add_polyline(pts + pts[:1], imgui.color_u32(0, 0, 0), 1.5 * s)
        if self._finger:
            dl.add_circle((x, y), 9 * s, imgui.color_u32(1, 0.85, 0.3), thickness=2 * s)

    # -- letting go

    def used_other(self):
        """The player touched the screen, the keys or the mouse: prompts and on-screen buttons are theirs again."""
        self.active = False
        if self._mode == "menu":
            self._hide()

    def _let_go(self):
        """Releases everything the gamepad holds."""
        for name in list(self._buttons):
            self._release(name)
        for sym in list(self._keys):
            del self._keys[sym]
            self._key("KeyRelease", sym)
        ui = getattr(self.view, "_imgui", None)
        for key in self._nav:
            if ui is not None:
                ui.gamepad_key(key, False)
        self._nav = set()
        for r in self._regions(enabled=False):
            if hasattr(r, "pad_value"):
                r.pad_value = (0.0, 0.0)
        if self._finger:
            self._finger = False
            from andopy_gui import touch
            touch.layer(self.view)._up(self._event())
        self._hide()


_current = None             # the Gamepad of the view drawn last


def current():
    """The Gamepad of the view being played in, or None before any has drawn."""
    return _current


def layer(view):
    """The view's Gamepad (made on first use)."""
    g = getattr(view, "_gamepad", None)
    if g is None:
        g = view._gamepad = Gamepad(view)
    return g
