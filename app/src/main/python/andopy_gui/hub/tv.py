"""The TV in the hub's game room: it shows another program's window, and lends it the player's controllers.

    tv = TV(sound)
    tv.step(eye, stage, state)                # each frame: eye, the seat in the house; state: the controllers'
    tv.page(stage), tv.window(rect, em)       # in the ImGui frame: what's chosen on it, in a headset or on a screen
    tv.glows(glow, back)                      # to be drawn, by Place.draw
    tv.show(window), tv.play(), tv.stop(), tv.off()

What's played with (MODES): a gamepad the computer takes for a real one (with the vgamepad package, and the driver it
brings), keys and a mouse in one of the usual ways, or a hand that points at the picture. Nothing's sent to a program
that isn't in front, and when it no longer is, the player has their controllers back. Menu with X or Y does that too.
"""
import json
import math
import os

import numpy as np

from andopy_gui import gamepad, imgui, programs, scene, vr
from andopy_gui.gl import gles as g
from andopy_gui.hub import house
from procibattle.hifi.geo import place

WIDE, HIGH = house.TV[0], house.TV[0] * 9 / 16
AT = (house.GAME[0] + (house.GAME[1] - house.GAME[0]) / 2, house.TV[1], house.GAME[3] + 0.10)       # its middle
PAGE, BAR = (960, 540), (960, 84)                        # pixels of what's on it, and of the strip under it
LOOK = 2.0                                               # seconds between looks at what's running
TURN, WHEEL = 1100.0, 9.0                                # the mouse: pixels a second; the wheel's clicks a second
MODES = {"pad": "Gamepad", "retro": "Keys: arrows, Z X A S", "wasd": "Keys: W A S D, and the mouse",
         "hand": "Point at it, like a mouse", "watch": "Only watch"}
WORDS = {"pad": "Your controllers are a gamepad: Menu is Start, Menu + A is Select, "
                "Menu + the right stick is the d-pad.",
         "retro": "What most emulators begin with: the left stick is the arrows; A is X, B is Z, X is S, Y is A, "
                  "grips Q and W, Menu is Enter, Menu + A is Right Shift.",
         "wasd": "Left stick to walk, right stick to look. Triggers are the mouse's buttons; A is Space, B is C, "
                 "X is R, Y is E, the left grip Shift, the right one Ctrl, Menu is Escape.",
         "hand": "Trigger to click, grip for the other button, a stick to scroll. A is Space (it pauses most films), "
                 "B is Escape.",
         "watch": "Your controllers stay yours."}
_DPAD = {"up": "up", "down": "down", "left": "left", "right": "right"}
BINDS = {"retro": {**_DPAD, "a": "x", "b": "z", "x": "s", "y": "a", "lb": "q", "rb": "w", "start": "enter",
                   "select": "right shift"},
         "wasd": {"up": "1", "right": "2", "down": "3", "left": "4", "a": "space", "b": "c", "x": "r", "y": "e",
                  "lb": "shift", "rb": "ctrl", "ls": "f", "rs": "q", "start": "escape", "select": "tab"},
         "hand": {**_DPAD, "a": "space", "b": "escape", "start": "enter"}}
STICKS = {"retro": ("left", "right", "up", "down"), "wasd": ("a", "d", "w", "s")}
PADS = {"a": "A", "b": "B", "x": "X", "y": "Y", "lb": "LEFT_SHOULDER", "rb": "RIGHT_SHOULDER", "start": "START",
        "select": "BACK", "ls": "LEFT_THUMB", "rs": "RIGHT_THUMB", "up": "DPAD_UP", "down": "DPAD_DOWN",
        "left": "DPAD_LEFT", "right": "DPAD_RIGHT"}


def _path():
    return os.path.join(os.path.dirname(gamepad._path()), "hub_tv.json")


def fits(size):
    """How much of the screen a picture (width, height) has, each way: 1, or less where there are bars."""
    k = size[0] / max(1, size[1]) * HIGH / WIDE
    return min(1.0, k), min(1.0, 1.0 / k)


class Pad:
    """A gamepad that isn't there: the computer takes it for a real one. OSError: it can't be had (it says why)."""

    def __init__(self):
        try:
            import vgamepad
            self.names, self.pad = vgamepad.XUSB_BUTTON, vgamepad.VX360Gamepad()
        except ImportError:
            raise OSError("it needs the vgamepad package: python -m pip install vgamepad") from None
        except Exception as e:  # noqa: BLE001  (its driver isn't there, or won't)
            raise OSError(f"vgamepad can't make one: {e}") from None

    def put(self, state):
        """The controllers, as they are (a gamepad.State), or None: let go."""
        p, held, a = self.pad, state.buttons if state is not None else (), state.axes if state is not None else {}
        for n, name in PADS.items():
            b = getattr(self.names, "XUSB_GAMEPAD_" + name)
            (p.press_button if n in held else p.release_button)(button=b)
        p.left_joystick_float(x_value_float=a.get("lx", 0.0), y_value_float=-a.get("ly", 0.0))
        p.right_joystick_float(x_value_float=a.get("rx", 0.0), y_value_float=-a.get("ry", 0.0))
        p.left_trigger_float(value_float=a.get("lt", 0.0))
        p.right_trigger_float(value_float=a.get("rt", 0.0))
        p.update()


class TV:
    """See the module's doc. shown: the programs.Window that's on, or None; playing: whether it has the controllers."""

    def __init__(self, sound):
        self.sound, self.shown, self.playing, self.open = sound, None, False, True
        self.capture = self.player = self.pad = None
        self.list, self.modes, self.said, self.time = [], {}, "", 0.0
        self.friends, self.shared = False, False         # whether there are any to share it with, and whether it is
        self.film = None                                 # a friend's TV, on yours (shown.Reel), while nothing else is
        self.texture, self.size, self.light = None, (16, 9), np.zeros(3)
        self.at = None                                   # where a hand points at the picture, 0 to 1 each way
        self._looked, self._leads, self._mesh, self._stage = -9.0, 1, None, None
        self.screen = vr.Panel(None, None, WIDE, near=True)
        self.bar = vr.Panel(None, None, WIDE * 0.62, near=True)
        self.glass = vr.Panel((0, 0, 1600, 900), None, WIDE)     # the picture itself
        self.screen.reach = self.bar.reach = 9.0
        try:
            with open(_path(), encoding="utf-8") as f:
                self.modes = {str(k): v for k, v in json.load(f)["modes"].items() if v in MODES}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass                                         # (there's none yet, or it's not ours)

    # ------------------------------------------------------------------ what's on
    @property
    def mode(self):
        """How the program that's on is played."""
        return self.modes.get(self.shown.name or self.shown.title, "watch") if self.shown is not None else "watch"

    def choose(self, mode):
        """How it's to be played: remembered for the program."""
        if mode not in MODES:
            raise ValueError(f"no such way to play: {mode!r}")
        self.said = ""
        if mode == "pad" and self.pad is None:           # (now: most games only look for one when they start)
            try:
                self.pad = Pad()
            except OSError as e:
                self.said = f"No gamepad: {e}"
                return
        self.modes[self.shown.name or self.shown.title] = mode
        try:
            os.makedirs(os.path.dirname(_path()), exist_ok=True)
            with open(_path(), "w", encoding="utf-8") as f:
                json.dump({"modes": self.modes}, f, indent=1)
        except OSError:
            pass                                         # (it's asked again, next time)

    def look(self):
        """What's running now."""
        self._looked = self.time
        self.list = programs.windows()

    def show(self, window):
        """Puts a program's window on."""
        self.off()
        try:
            self.capture, self.player = programs.Capture(window.id), programs.Player(window.id)
        except OSError as e:
            self.said = str(e)
            return
        if self.capture.state == "hidden":
            self.player.focus()                          # (there's nothing to see of a window that's minimised)
        self.shown, self.said = window, ""
        if self.mode == "pad":
            self.choose("pad")
        self.sound("ui_click", 0.4)

    def off(self):
        """Nothing's on."""
        self.stop()
        if self.capture is not None:
            self.capture.stop()
        if self.texture is not None:
            self.texture.delete()
        self.shown = self.capture = self.player = self.texture = None
        self.shared = False                              # (another window's another question)
        self.open, self.light = True, np.zeros(3)

    def play(self):
        """The controllers are the program's."""
        if self.shown is None or self.mode == "watch":
            return
        if self.mode == "pad" and self.pad is None:
            self.choose("pad")
            if self.pad is None:
                return
        self.player.focus()
        self.playing, self.open, self.said, self._since = True, False, "", self.time
        self._held, self._lent, self._behind = True, False, 0.0
        self.sound("ui_click", 0.4)

    def stop(self, why=""):
        """They're the player's again."""
        if self.playing:
            self.player.release()
            if self.pad is not None:
                self.pad.put(None)
        self.playing, self.said, self.at = False, why or self.said, None
        if self._stage is not None:
            self._stage.lend = False

    # ------------------------------------------------------------------ each frame
    def step(self, dt, eye=None, stage=None, state=None, here=True):
        """eye: where the player's seat is, in the house; here: whether they're in the room (its page can be used)."""
        self.time, self._stage = self.time + dt, stage
        if here and self.open and self.time - self._looked > LOOK:
            self.look()
        self._picture()
        if stage is None or not here:
            self.leave(stage)
            return
        W = np.array(stage.world.origin, float)
        W[:3, 3] += eye
        back = np.linalg.inv(W)
        k = min(1.0, stage.size[1] / (PAGE[1] + BAR[1]))
        w, (pw, ph), bh = stage.size[0], (int(PAGE[0] * k), int(PAGE[1] * k)), int(BAR[1] * k)
        self.screen.area, self.screen.at = (w, 0, w + pw, ph), back @ place((AT[0], AT[1], AT[2] + 0.07))
        self.glass.at = back @ place(AT)                 # (the page is in front of it by more than depth's in doubt)
        self.bar.area = w, ph, w + pw, ph + bh
        self.bar.at = back @ place((AT[0], AT[1] - HIGH / 2 - 0.17, AT[2] + 0.30), pitch=-12.0)
        self.bar.near = not self.playing
        self.scale, stage.strip = k, pw
        stage.more = [self.screen] if self.open else [self.bar]
        if self.playing:
            self._play(dt, stage, state, W)

    def leave(self, stage):
        """Nobody's in the room."""
        self.stop()
        if stage is not None and (self.screen in stage.more or self.bar in stage.more):
            stage.more = []

    def _picture(self):
        """The newest of what's on, as a texture; and the light that falls from it."""
        if self.capture is None:
            if self.film is not None:
                self.film.texture()
                self.light = self.light * 0.8 + self.film.light * 0.2
            return
        a = self.capture.take()
        if a is None:
            if not self.capture.running and self.capture.state == "closed":
                title, why = self.shown.title, self.capture.why
                self.off()
                self.said = f"{title}: {why or 'its window has closed'}"
            return
        h, w = a.shape[:2]
        if self.texture is None or self.size != (w, h):
            if self.texture is not None:
                self.texture.delete()
            self.size, self.texture = (w, h), scene.Texture(width=w, height=h, repeat=False)
            g.glBindTexture(g.GL_TEXTURE_2D, self.texture.id)
            g.glTexParameteri(g.GL_TEXTURE_2D, g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR_MIPMAP_LINEAR)
        g.glBindTexture(g.GL_TEXTURE_2D, self.texture.id)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexSubImage2D(g.GL_TEXTURE_2D, 0, 0, 0, w, h, g.GL_RGBA, g.GL_UNSIGNED_BYTE, a)
        g.glGenerateMipmap(g.GL_TEXTURE_2D)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        few = a[::max(1, h // 18), ::max(1, w // 32), 2::-1].reshape(-1, 3).mean(0) / 255.0
        self.light = self.light * 0.8 + few * few ** 0.6 * 0.2

    def _play(self, dt, stage, state, W):
        """What the controllers do is the program's."""
        if not stage.lend and self.time > self._since:   # (Menu with X or Y: vr.Stage gave them back)
            if self._lent:
                self._lent = False
                return self.stop()
        stage.lend = self._lent = True
        if self.time - self._since < 0.5:                # (it takes a moment to come to the front)
            return
        self._behind = 0.0 if self.player.front else self._behind + min(dt, 0.1)
        if self._behind > 0.35:                          # (a notice may come up before it, for a moment)
            return self.stop("Its window isn't in front any more: Play brings it back")
        if self._behind:                                 # (what's in front now mustn't get the keys)
            return self.player.keys(set())
        state, mode = state or gamepad.State(), self.mode
        if self._held:                                   # (the press on Play itself isn't the game's)
            self._held = bool(state.buttons) or max(state.axes["lt"], state.axes["rt"]) > 0.2
            if self._held:
                return
        if mode == "pad":
            return self.pad.put(state)
        want = {BINDS[mode][b] for b in state.buttons if b in BINDS[mode]}
        lx, ly = state.stick("l")
        if mode in STICKS:
            for name, on in zip(STICKS[mode], (lx < -0.4, lx > 0.4, ly < -0.4, ly > 0.4)):
                if on:
                    want.add(name)
        self.player.keys(want)
        if mode == "wasd":
            rx, ry = state.stick("r")
            self.player.nudge(rx * abs(rx) ** 0.6 * TURN * dt, ry * abs(ry) ** 0.6 * TURN * dt)
            self.player.button(0, state.axes["rt"] > 0.45)
            self.player.button(1, state.axes["lt"] > 0.45)
        elif mode == "hand":
            self._hand(dt, stage, state)

    _lent, _held, _since, _rolled, _behind, scale = False, False, 0.0, 0.0, 0.0, 1.0

    def _hand(self, dt, stage, state):
        """A hand's the mouse: the one whose trigger was pulled last."""
        for i, h in enumerate(stage.hands):
            if "trigger" in h.pressed and h.here:
                self._leads = i
        h, was = stage.hands[self._leads], self.at
        got = self.glass.meets(h.aim.p, h.aim.ahead, stage.size) if h.here else None
        self.at = None
        if got is not None:
            (kx, ky), (u, v, _) = fits(self.size), got
            u, v = (u - 0.5) / kx + 0.5, (v - 0.5) / ky + 0.5
            if 0 <= u <= 1 and 0 <= v <= 1:
                self.at = u, v
                if was is None or math.dist(was, self.at) > 0.0006:
                    self.player.point(u, v)
        on = self.at is not None
        self.player.button(0, "trigger" in h.held and (on or 0 in self.player.down))
        self.player.button(1, "grip" in h.held and (on or 1 in self.player.down))
        y = h.stick[1]
        self._rolled = self._rolled + y * abs(y) * WHEEL * dt if abs(y) > 0.25 else 0.0
        if abs(self._rolled) >= 1 or abs(y) > 0.25 and self._rolled == y * abs(y) * WHEEL * dt:
            self.player.wheel(math.copysign(1, y))
            self._rolled = math.copysign(1e-6, y)

    # ------------------------------------------------------------------ what's written on it
    def page(self, stage):
        """In a headset: the page on the screen, or the strip under it."""
        if self.screen not in stage.more and self.bar not in stage.more or \
                stage._strip < self.screen.area[2] - self.screen.area[0]:
            return                                       # (just come in: there's no room for it till the next frame)
        if self.open and self.screen in stage.more:
            x, y, x1, y1 = self.screen.area
            self.window((x, y, x1 - x, y1 - y), 23.0 * self.scale)
        elif self.bar in stage.more:
            self._strip()

    def _strip(self):
        x, y, x1, y1 = self.bar.area
        em, F = 24.0 * self.scale, imgui.WindowFlags_
        imgui.set_next_window_pos((x, y))
        imgui.set_next_window_size((x1 - x, y1 - y))
        imgui.push_font(imgui.get_font(), em)
        imgui.begin("###tvbar", None, F.no_decoration | F.no_move | F.no_saved_settings | F.no_nav)
        if self.playing:
            imgui.text_wrapped(f"{MODES[self.mode]}.  Menu + X or Y: your controllers are yours again")
        else:
            size = (x1 - x - em) / 3 - em * 0.4, y1 - y - em * 0.8
            if imgui.button("Programs", size):
                self.open = True
            imgui.same_line()
            imgui.begin_disabled(self.mode == "watch")
            if imgui.button("Play", size):
                self.play()
            imgui.end_disabled()
            imgui.same_line()
            if imgui.button("Switch it off", size):
                self.off()
        imgui.end()
        imgui.pop_font()

    def window(self, rect, em, way_out=None):
        """What's running, and how it's played. way_out: a button's words; whether it was pressed."""
        F, out, headset = imgui.WindowFlags_, False, self._stage is not None
        imgui.set_next_window_pos(rect[:2])
        imgui.set_next_window_size(rect[2:])
        imgui.push_font(imgui.get_font(), em)
        imgui.begin("The TV###tv", None, F.no_collapse | F.no_move | F.no_resize | F.no_saved_settings)
        high = 2.6 if self.shown is None else (13.0 if headset else 5.0) + (2.0 if self.friends else 0.0)
        why = programs.can()
        imgui.text_wrapped(why or "Touch a program, and its window's on the TV")
        chosen = None
        if imgui.begin_child("programs", (0, -em * high), True):
            for i, w in enumerate(self.list):
                on = self.shown is not None and w.id == self.shown.id
                if on:
                    imgui.push_style_color(imgui.Col_.button, (0.42, 0.24, 0.62, 1.0))
                title = w.title if len(w.title) < 62 else w.title[:60] + "..."
                if imgui.button(f"{title}##{i}", (-1, em * 1.7)):
                    chosen = w
                if on:
                    imgui.pop_style_color()
            if not self.list and not why:
                imgui.text_disabled("Nothing has a window open. Start it on the computer, and it's here.")
        imgui.end_child()
        if self.shown is not None:
            if self.friends:
                _, self.shared = imgui.checkbox("My friends see it too", self.shared)
            if headset:
                for i, (k, words) in enumerate(MODES.items()):
                    if i % 2:
                        imgui.same_line(rect[2] * 0.5)
                    if imgui.radio_button(words, self.mode == k):
                        self.choose(k)
                imgui.text_wrapped(self.said or WORDS[self.mode])
            third = (imgui.get_content_region_avail()[0] - em) / (3 if headset else 1)
            if headset:
                if imgui.button("Play" if self.mode != "watch" else "Watch", (third, em * 2)):
                    self.open = False
                    self.play()
                imgui.same_line()
                if imgui.button("Close this", (third, em * 2)):
                    self.open = False
                imgui.same_line()
            if imgui.button("Switch it off", (third, em * 2)):
                self.off()
        elif self.said:
            imgui.text_wrapped(self.said)
        if way_out and imgui.button(way_out, (-1, em * 2)):
            out = True
        imgui.end()
        imgui.pop_font()
        if chosen is not None:
            self.show(chosen)
        return out

    # ------------------------------------------------------------------ to be drawn
    def glows(self, glow, back):
        if self._mesh is None:
            self._mesh = scene.Mesh([(-WIDE / 2, -HIGH / 2, 0), (WIDE / 2, -HIGH / 2, 0), (WIDE / 2, HIGH / 2, 0),
                                     (-WIDE / 2, HIGH / 2, 0)], None, [(0, 0), (1, 0), (1, 1), (0, 1)], None,
                                    [0, 1, 2, 0, 2, 3])
        x, y = self.at or (-9.0, -9.0)
        texture, size = self.texture, self.size
        if self.shown is None and self.film is not None:
            texture, size = self.film.texture(), self.film.size
        glow.draw("tv", self._mesh, back @ place(AT), texture, tint=(*fits(size), 0.0),
                  colour=(x, y, size[0] / size[1]), time=self.time)
