"""Touch, or keyboard and mouse: one switch for a game's controls (Chromebooks and PCs as well as phones).

    from andopy_gui import controls, gl, touch

    view = gl.window("Game")
    pad = touch.layer(view)
    move, look = pad.stick((0, 0.3, 0.45, 1)), pad.drag((0.45, 0.1, 1, 1))
    ctl = controls.Controls(view)                     # the player's saved choice, or the platform's

    def draw(f):
        ctl.update(playing=game["state"] == "play")    # locks the mouse in play, frees it in menus
        dx, dy = ctl.look(look)                        # the drag on a touch screen, the mouse otherwise
        if ctl.down(1) or fire_btn.held: ...           # left button held (or the on-screen button)
        if ctl.tap("e") or use_btn.pressed: ...        # a key pressed this frame
        ...
        if ctl.touch: draw_the_on_screen_buttons()
        ctl.hint(f)                                    # "click to play" while the mouse is free
        controls.option(ctl)                           # in a menu: Touch / Keyboard & mouse
        ctl.end_frame()

In "mouse" mode the touch layer's sticks, drags and buttons take no fingers (Dear ImGui and catch-all
handlers still do), so clicking never lands on a hidden virtual stick. With lock=True (first- and
third-person games) the mouse is locked to the view while playing: it is hidden, and its moves are the look.
Esc frees it; a click on the game (not on a window) locks it again. Locking works on a PC (GLFW) and on
Android with a mouse, ChromeOS included (pointer capture). Games without a look (strategy, 2D) pass
lock=False and keep the pointer: left button, right button and the wheel are theirs.

A gamepad works beside either: the sticks move and look, and ctl.pads.bind({...}) says what the buttons do in
play (andopy_gui.gamepad). update(playing=False) gives it to the menus. ctl.prompt("@use", "F") names what to
press on whichever the player is using.

The choice is saved for every game (controls.json in the workspace); $ANDOPY_CONTROLS ("touch" or "mouse")
overrides it, for tests.
"""

import json
import os

from andopy_gui import _platform, carried, ears, friends, gamepad, prizes, rumble, touch

__all__ = ["Controls", "MODES", "LABELS", "preferred", "save", "option"]

MODES = ("touch", "mouse")
LABELS = {"touch": "Touch", "mouse": "Keyboard & mouse"}


def _path():
    base = os.environ.get("ANDOPY_WORKSPACE") or os.path.join(os.path.expanduser("~"), ".andopy")
    return os.path.join(base, "controls.json")


def preferred():
    """The controls to start with: $ANDOPY_CONTROLS, the player's saved choice, or keyboard and mouse on a PC
    and touch on Android."""
    forced = os.environ.get("ANDOPY_CONTROLS", "").strip().lower()
    if forced in MODES:
        return forced
    try:
        with open(_path()) as f:
            mode = json.load(f).get("mode")
        if mode in MODES:
            return mode
    except (OSError, ValueError, AttributeError):
        pass
    return "mouse" if _platform.backend() == "desktop" else "touch"


def save(mode):
    """Remembers mode ("touch" or "mouse") for every game."""
    try:
        os.makedirs(os.path.dirname(_path()), exist_ok=True)
        with open(_path(), "w") as f:
            json.dump({"mode": mode}, f)
    except OSError:
        pass


class Controls:
    """A view's controls: the mode, keys held and tapped, mouse buttons, the wheel and a locked mouse's look.
    lock: lock the mouse to the view while playing, in mouse mode (for games that look around).
    sensitivity: the mouse's look against a finger's drag (1: the same pixels)."""

    def __init__(self, view, mode=None, lock=True, sensitivity=0.6):
        self.view, self.pad = view, touch.layer(view)
        self.pads = gamepad.layer(view)                # its gamepad: ctl.pads.bind({...}) says what the buttons do
        self.pads.controls = self
        self.lock_wanted, self.sensitivity = lock, sensitivity
        self.held, self.tapped = set(), set()          # lower-case Tk keysyms
        self.buttons, self.clicked, self.released = set(), set(), set()     # mouse buttons 1-3
        self.wheel = 0.0                               # notches since the last frame (up is positive)
        self.pointer = (0.0, 0.0)                      # where the mouse is, in pixels (when it isn't locked)
        self.playing = False
        self._look, self._mouse_at = [0.0, 0.0], None
        self._was_playing = False
        root = view.master
        root.bind("<KeyPress>", self._key_down, add="+")
        root.bind("<KeyRelease>", lambda e: self.held.discard(e.keysym.lower()), add="+")
        root.bind("<FocusOut>", lambda e: self.held.clear(), add="+")
        for seq, func in (("<Motion>", self._motion), ("<ButtonPress>", self._press),
                          ("<ButtonRelease>", self._release), ("<MouseWheel>", self._wheel)):
            try:     # on the window: the view's own <Button-1> (the touch layer's) comes first, then these
                root.bind(seq, func, add="+")
            except Exception:  # noqa: BLE001  (a view without that event)
                pass
        self.mode = None
        self.set_mode(mode or preferred(), save_it=False)

    # -- the mode

    @property
    def touch(self):
        """Whether the player uses touch (draw the on-screen sticks and buttons): not while playing with a
        gamepad, until a finger comes back to the screen."""
        return self.mode == "touch" and not self.pads.active

    @property
    def mouse(self):
        """Whether the player uses a keyboard and mouse (a gamepad may be in use beside them)."""
        return self.mode == "mouse"

    @property
    def locked(self):
        """Whether the mouse is locked to the view (its moves are the look)."""
        return bool(getattr(self.view, "pointer_locked", False))

    def set_mode(self, mode, save_it=True):
        if mode not in MODES:
            raise ValueError(f"controls mode must be one of {MODES}, not {mode!r}")
        self.mode = mode
        self.pad.regions_on = mode == "touch"
        if mode == "touch":
            self.unlock()
        if save_it:
            save(mode)

    # -- each frame

    def update(self, playing=True):
        """Call at the start of a frame. playing: the game is being played (no menu or dialog open): in mouse
        mode with lock, the mouse is locked as play starts and freed when it stops."""
        carried.keys(self.tapped)
        friends.keys(self.tapped)
        self.playing = self.pads.playing = prizes.playing = bool(playing) and not prizes.frozen() and \
            not friends.showing
        if self.mouse and self.lock_wanted:
            if self.playing and not self._was_playing:
                self.lock()
            elif not self.playing and self.locked:
                self.unlock()
        self._was_playing = self.playing
        self.pad.suspended = self.locked

    def end_frame(self):
        """Call at the end of a frame: taps, clicks, presses of on-screen buttons and the wheel are for the frame
        they came in."""
        self.tapped.clear()
        self.clicked.clear()
        self.released.clear()
        self.wheel = 0.0
        self.pad.forget_presses()

    def lock(self):
        lock = getattr(self.view, "pointer_lock", None)
        if lock is not None and not self.locked:
            lock(True)
        self._look = [0.0, 0.0]

    def unlock(self):
        lock = getattr(self.view, "pointer_lock", None)
        if lock is not None and self.locked:
            lock(False)
        self.pad.suspended = False

    # -- reading it

    def down(self, *names):
        """Whether any of these is held: keysyms ("w", "space", "shift_l") or mouse buttons (1 left, 2 middle,
        3 right)."""
        return any((n in self.buttons) if isinstance(n, int) else (n in self.held) for n in names)

    def tap(self, *names):
        """Whether any of these was pressed this frame (keysyms or mouse buttons)."""
        return any((n in self.clicked) if isinstance(n, int) else (n in self.tapped) for n in names)

    def jump(self, button=None):
        """Whether a jump was asked for in this frame, in a game seen from the eyes: Space when the mouse looks
        (its left button fires), C, or an on-screen button (a touch region)."""
        return self.tap("c") or self.mouse and self.tap("space") or button is not None and button.pressed

    def axis(self, minus, plus):
        """-1, 0 or 1 from two groups of keys: axis(("a", "left"), ("d", "right"))."""
        return float(self.down(*plus)) - float(self.down(*minus))

    def look(self, drag=None):
        """(dx, dy) to look by, in pixels as a touch drag gives them: the drag's take() on a touch screen, the
        locked mouse's moves (times sensitivity) otherwise, and the gamepad's right stick in both."""
        if self.mode == "touch":
            return drag.take() if drag is not None else (0.0, 0.0)
        px, py = drag.take_pad() if drag is not None else (0.0, 0.0)
        if drag is not None:
            drag.take()
        (dx, dy), self._look = self._look, [0.0, 0.0]
        k = self.sensitivity * self.pad.scale
        return dx * k + px, dy * k + py

    def prompt(self, target, keys, touch_name=None):
        """What to press, on what the player is using: the gamepad button bound to target ("@fire", "f"), the
        on-screen button's name, or the keys."""
        return self.pads.prompt(target, touch_name if self.mode == "touch" and touch_name else keys)

    def hint(self, f, text="Click to play  -  Esc frees the mouse"):
        """Draws text in the middle of the screen while the mouse should be locked but isn't (inside an ImGui
        frame)."""
        if self.pads.active or not (self.mouse and self.lock_wanted and self.playing and not self.locked):
            return
        from andopy_gui import imgui
        dl = imgui.get_foreground_draw_list()
        w, _ = imgui.calc_text_size(text)
        x, y = f.width / 2 - w / 2, f.height * 0.62
        pad = 8 * self.pad.scale
        dl.add_rect_filled((x - pad, y - pad), (x + w + pad, y + 18 * self.pad.scale + pad),
                           imgui.color_u32(0, 0, 0, 0.55), 6 * self.pad.scale)
        dl.add_text((x, y), imgui.color_u32(1, 1, 1, 0.95), text)

    # -- events

    def _key_down(self, e):
        k = e.keysym.lower()
        if not getattr(e, "from_pad", False):
            self.pads.used_other()
        elif k == "escape" and self.locked:    # a gamepad's Start opens the menu; the mouse goes free with it
            self.unlock()
        if k == "escape" and self.locked:      # Esc frees the mouse, and is only that
            self.unlock()
            return
        self.held.add(k)
        self.tapped.add(k)

    def _motion(self, e):
        at, was = (getattr(e, "fx", e.x), getattr(e, "fy", e.y)), self._mouse_at
        self._mouse_at = at
        if was is None or abs(at[0] - was[0]) + abs(at[1] - was[1]) > 2:
            self.pads.used_other()             # (a mouse that only trembles on the table isn't in use)
        if self.locked:
            self._look[0] += float(getattr(e, "dx", 0.0) or 0.0)
            self._look[1] += float(getattr(e, "dy", 0.0) or 0.0)
        else:
            s = self.pad.scale
            self.pointer = (getattr(e, "fx", e.x) * s, getattr(e, "fy", e.y) * s)

    def _press(self, e):
        b = int(getattr(e, "num", 1) or 1)
        self.pads.used_other()
        if not self.locked:
            self._motion(e)                    # where the click was (a right click may come with no move first)
        if self.mouse and self.lock_wanted and self.playing and not self.locked:
            f = self.pad.fingers.get(getattr(e, "pointer", 0)) if b == 1 else None
            if f is None or f.owner is None:   # not a click on a window or a button: it takes the mouse back
                self.lock()
                return
        if self.mode == "touch" and b == 1:
            return                             # a finger, the touch layer's
        self.buttons.add(b)
        self.clicked.add(b)

    def _release(self, e):
        b = int(getattr(e, "num", 1) or 1)
        if b in self.buttons:
            self.buttons.discard(b)
            self.released.add(b)

    def _wheel(self, e):
        self.wheel += float(getattr(e, "delta", 0) or 0) / 120.0


def option(ctl, label="Controls"):
    """Dear ImGui radio buttons choosing ctl's mode (saved for every game). Returns True when it changed."""
    from andopy_gui import imgui
    imgui.text(f"{label}:")
    changed = False
    for mode in MODES:
        imgui.same_line()
        if imgui.radio_button(f"{LABELS[mode]}##controls", ctl.mode == mode) and ctl.mode != mode:
            ctl.set_mode(mode)
            changed = True
    pads = ctl.pads
    if pads.connected:
        does = "Gamepad: " + ", ".join(f"{b}: {what[:1].lower() + what[1:]}" for b, what in pads.help())
        imgui.push_text_wrap_pos(0.0)
        imgui.text_disabled(does + ".")
        imgui.pop_text_wrap_pos()
        if any(b == "Right stick" and what == "Look" for b, what in pads.help()):
            s = gamepad.settings()
            imgui.set_next_item_width(120 * ctl.pad.scale)
            slid, s["look"] = imgui.slider_float("Look speed##pad", s["look"], 0.2, 3.0, "%.1f")
            imgui.same_line()
            flipped, s["invert"] = imgui.checkbox("Invert##pad", s["invert"])
            if flipped or (slid and not imgui.is_any_mouse_down()) or imgui.is_item_deactivated_after_edit():
                gamepad.save_settings()
    rumble.option()
    ears.option()
    return changed
