"""The computer on the hub's desk: a screen with the app on it (app.py), a keyboard for your forefingers, and a mouse to
take hold of and push about. In a headset; without one, the app has the window to itself while you're sitting there.

    desk = Desk(shelf, sound)
    desk.hands(stage, eye, ui)                # each frame in a headset, before ImGui's; eye: the seat, in the house
    desk.page(stage)                          # in the ImGui frame: the app, on the screen
    desk.rows(), desk.glows(glow, back)       # to be drawn, by Place.draw

A finger that goes down through a key's top has pressed it. Shift and Ctrl wait for the next key, for somebody who types
with two fingers. The mouse is held with the grip: pushed about, its trigger clicks, and its stick's the wheel.
"""
import math

import numpy as np

from andopy_gui import imgui, scene, vr
from andopy_gui.hub import app, house, lights
from andopy_gui.maker import hifi_view
from procibattle import fonts
from procibattle.hifi.geo import Solid, place

TOP = 0.7575                                             # the desk's
SEAT = (9.90, 0.0)                                       # where somebody sits at it (x, z), and how high their eyes are
SAT = 1.22
WIDE, HIGH = 1.04, 0.65                                  # the screen
TALL = 800                                               # what's on it, in pixels: so high, if there's room for that
SCREEN = (house.DESK[0] + 0.27, TOP + 0.135 + HIGH / 2, 0.0)
PITCH, CAP, DEEP = 0.034, 0.0255, 0.006                  # from key to key, a key's top, and how far one goes down
SLOPE = 0.003                                            # how much wider it is at its foot, on each side
BOARD = (house.DESK[0] - 0.215, TOP + 0.020)             # the keys' middle (x), and their tops (y)
ROWS = (("Esc", "`~", "1!", "2@", "3#", "4$", "5%", "6^", "7&", "8*", "9(", "0)", "-_", "=+", ("Back", 2.0)),
        (("Tab", 1.5), *"qwertyuiop", "[{", "]}", ("\\|", 1.5), "Del"),
        (("Ctrl", 1.75), *"asdfghjkl", ";:", "'\"", ("Enter", 2.25), "Home"),
        (("Shift", 2.25), *"zxcvbnm", ",<", ".>", "/?", ("Shift", 1.75), "Up", "End"),
        (("Undo", 1.5), ("Copy", 1.5), ("Cut", 1.25), ("", 5.75), ("Paste", 1.5), ("Save", 1.5),
         "Left", "Down", "Right"))
NAMED = {"Esc": "escape", "Back": "backspace", "Del": "delete", "Enter": "enter", "Home": "home", "End": "end",
         "Up": "up_arrow", "Left": "left_arrow", "Down": "down_arrow", "Right": "right_arrow"}
CHORDS = {"Undo": "z", "Copy": "c", "Cut": "x", "Paste": "v", "Save": "s"}
SIGNS = {"Up": "^", "Down": "v", "Left": "<", "Right": ">"}
MOUSE = (0.034, 0.030, 0.055)                            # half as wide, how high, half as long
PAD = (0.115, 0.13)                                      # where it goes: so far each way
MOUSE_AT = (house.DESK[0] - 0.215, 0.46)                 # to begin with (x, z)
ROAM = (0.30, -0.09), (0.32, 0.70)                       # where it can be pushed to, off the pad too: so far from the
                                                         # desk's middle to you, and away (the tower's there); and
                                                         # to the right, from and to
LIFTED = 0.28                                            # over the desk by this much, a hand has picked it up
SPEED = 5200.0                                           # pixels to a metre it's pushed
MOD_CTRL, MOD_SHIFT = imgui.ImGuiMod_Ctrl, imgui.ImGuiMod_Shift
BODY, DARK = ("composite", (0.10, 0.11, 0.125)), ("composite", (0.045, 0.05, 0.058))


class Key:
    """name; signs: what it types, without and with Shift; u, v: its middle (to the right, away from you); wide."""

    def __init__(self, what, wide, u, v):
        self.name, self.u, self.v, self.wide = what, u, v, wide
        self.signs = None
        if len(what) == 1:
            self.signs = what, what.upper()
        elif len(what) == 2 and what != "Up":
            self.signs = what[0], what[1]
        elif what == "":
            self.signs = " ", " "

    @property
    def label(self):
        return SIGNS.get(self.name) or (self.signs[1] if self.signs and self.name.isalpha() else self.name)


def keys():
    out = []
    for r, row in enumerate(ROWS):
        at = 0.0
        for k in row:
            what, wide = k if isinstance(k, tuple) else (k, 1.0)
            out.append(Key(what, wide, (at + wide / 2 - 8.0) * PITCH, (2 - r) * PITCH))
            at += wide
    return out


class Board:
    """The keyboard: down (the keys that are), and what they've done to Dear ImGui."""

    def __init__(self, sound):
        self.keys, self.down, self.sound = keys(), {}, sound     # down: {finger: Key}
        self.shift = self.ctrl = False
        self._over = [None, None]                        # how high each finger was over the keys' tops

    def finger(self, i, p, stage_hand, io):
        """A finger's end is at p (right, up from the tops, away), in metres, or None."""
        was, self._over[i] = self._over[i], None if p is None else p[1]
        on = self.down.get(i)
        if on is not None and (p is None or p[1] > 0.004 or not self._is(on, p, 0.008)):
            del self.down[i]
            self._up(on, io)
            on = None
        if p is None or on is not None or was is None or not (was > 0.0 >= p[1] > -0.05):
            return
        key = next((k for k in self.keys if self._is(k, p, 0.0) and k not in self.down.values()), None)
        if key is not None:
            self.down[i] = key
            self.press(key, io)
            self.sound("ui_click", 0.22)
            if stage_hand is not None:
                stage_hand.buzz(0.5, 0.012)

    @staticmethod
    def _is(k, p, slack):
        return abs(p[0] - k.u) <= k.wide * PITCH / 2 + slack and abs(p[2] - k.v) <= PITCH / 2 + slack

    def press(self, k, io):
        K = imgui.Key
        if k.name in ("Shift", "Ctrl"):
            on = k.name.lower()
            setattr(self, on, not getattr(self, on))
        elif k.name in CHORDS or self.ctrl and k.signs and k.name.isalpha():
            key = getattr(K, CHORDS.get(k.name, k.name))
            for what, down in ((MOD_CTRL, True), (key, True), (key, False), (MOD_CTRL, False)):
                io.add_key_event(what, down)
            self.ctrl = False
        elif k.name == "Tab":
            io.add_input_characters_utf8("    ")
        elif k.signs:
            io.add_input_characters_utf8(k.signs[self.shift])
            self.shift = False
        else:
            if self.shift:
                io.add_key_event(MOD_SHIFT, True)
            io.add_key_event(getattr(K, NAMED[k.name]), True)        # (it goes again and again while it's down)

    def _up(self, k, io):
        if k.name in NAMED:
            io.add_key_event(getattr(imgui.Key, NAMED[k.name]), False)
            if self.shift:
                io.add_key_event(MOD_SHIFT, False)
                self.shift = False

    def rest(self, io):
        """Nobody's at it."""
        for k in self.down.values():
            self._up(k, io)
        self.down, self._over = {}, [None, None]


class Desk:
    """See the module's doc."""

    def __init__(self, shelf, sound):
        self.app, self.board, self.sound = app.App(shelf, sound), Board(sound), sound
        self.screen = vr.Panel(None, None, WIDE, near=True)
        self.mouse = np.array(MOUSE_AT)                  # where it lies (x, z)
        self.held = None                                 # (the hand that has it, where it was in that hand's place)
        self.at, self.moved = [TALL * 0.9, TALL * 0.5], False         # what it points at; whether it's used
        self.solid = self.caps = self.letters = self.foot = None
        self.tower = lights.Tower()
        self._mouse = self._shown = None
        self._clicks = False
        self.wide, self.high = int(TALL * WIDE / HIGH), TALL

    def make(self):
        """Puts it on the GPU."""
        x, z = house.DESK
        s = Solid()
        m = place(SCREEN)
        s.box((0.030, HIGH + 0.036, WIDE + 0.036), DARK, 0.008, (0.0186, 0, 0), matrix=m)
        s.box((0.05, 0.24, 0.40), BODY, 0.015, (0.055, 0, 0), matrix=m)
        s.box((0.02, 0.34, 0.09), BODY, 0.006, (SCREEN[0] + 0.075, TOP + 0.17, 0))
        s.box((0.20, 0.012, 0.32), BODY, 0.005, (SCREEN[0] + 0.03, TOP + 0.006, 0))
        s.box((5 * PITCH + 0.022, 0.011, 16 * PITCH + 0.022), BODY, 0.004, (BOARD[0], TOP + 0.0055, 0))
        s.box((2 * PAD[0] + 0.05, 0.003, 2 * PAD[1] + 0.05), ("cloth", (0.10, 0.17, 0.19)), 0.001,
              (MOUSE_AT[0], TOP + 0.0015, MOUSE_AT[1]))
        self.tower.solids(s)
        self.solid = hifi_view.Thing(s.arrays())
        s = Solid()
        s.ball(1.0, ("paint", (0.62, 0.61, 0.58)), (0, 0, 0), 12, 24, (MOUSE[2], MOUSE[1], MOUSE[0]), 0.0, 90.0)
        s.box((0.018, 0.010, 0.006), DARK, 0.002, (0.030, MOUSE[1] * 0.86, 0))
        self._mouse = hifi_view.Thing(s.arrays())
        self.foot = lights.ring(MOUSE[0] - 0.001, MOUSE[0] + 0.005, 40, (MOUSE[2] + 0.004) / (MOUSE[0] + 0.004))
        self.wheel = lights.strips([((0.030, MOUSE[1] * 0.86 + 0.0052, 0), (0.010, 0.0012, 0.0066))])
        self._letters()

    def _letters(self):
        """A picture of every key's top, in one: a row of cells for each row of keys."""
        px = 64
        a = np.zeros((5 * px, 16 * px, 4), np.uint8)
        a[..., :3] = 12, 13, 16                          # (their sides; the tops are lighter. Alpha: the letters)
        for k in self.board.keys:
            y, x = int((2 - k.v / PITCH) * px), round((k.u / PITCH + 8.0 - k.wide / 2) * px)
            a[y + 2:y + px - 2, x + 2:x + round(k.wide * px) - 2, :3] = 50, 55, 63
            look = (232, 214, 176) if k.signs else (150, 190, 214)
            two = k.signs and not k.name.isalpha() and k.name
            f = fonts.font("rounded", size=17 if two else 25 if len(k.label) == 1 else 15)
            for text, dy in ((two[1], -13), (two[0], 14)) if two else ((k.label, 0),):
                if not text:
                    continue
                r = f.render(text, look)
                y = int((2 - k.v / PITCH + 0.5) * px - r.shape[0] / 2 + dy)
                x = int((k.u / PITCH + 8.0) * px - r.shape[1] / 2)
                part = a[y:y + r.shape[0], x:x + r.shape[1]]
                r = r[:part.shape[0], :part.shape[1]]
                al = r[..., 3:] / 255.0
                part[..., :3] = part[..., :3] * (1 - al) + r[..., :3] * al
                part[..., 3] = np.maximum(part[..., 3], r[..., 3])
        self.letters = scene.Texture(a, repeat=False)

    # ------------------------------------------------------------------ hands
    def near(self, at):
        """Whether somebody at (x, z) is at the desk."""
        return abs(at[0] - SEAT[0]) < 0.75 and abs(at[1]) < 1.1

    def hands(self, stage, eye, ui):
        """What the player's hands do to it. eye: where the seat is, in the house."""
        W = np.array(stage.world.origin, float)
        W[:3, 3] += eye                                  # from the seat to the house
        back = np.linalg.inv(W)
        m = np.eye(4)                                    # the screen faces -x: its right is +z
        m[:3, 0], m[:3, 2], m[:3, 3] = (0, 0, 1), (-1, 0, 0), np.array(SCREEN) - (0.002, 0, 0)
        w = stage.size[0]
        self.high = min(TALL, stage.size[1])
        self.wide = int(self.high * WIDE / HIGH)
        self.screen.area, self.screen.at = (w, 0, w + self.wide, self.high), back @ m
        stage.strip, stage.more = self.wide, [self.screen]
        io = ui.io
        for i, h in enumerate(stage.hands):
            p = None
            if h.here and h.holds is None and (self.held is None or self.held[0] is not h):
                q = (W @ (*h.tip, 1.0))[:3]
                p = q[2], q[1] - BOARD[1], q[0] - BOARD[0]
                if abs(p[0]) > 8.6 * PITCH or abs(p[2]) > 3.2 * PITCH or p[1] > 0.25:
                    p = None
                else:
                    h.busy = True                        # (it's typing: what it points at beyond is no matter)
            self.board.finger(i, p, h, io)
        self._push(stage, W, back, io, w)

    def _push(self, stage, W, back, io, w):
        """The mouse."""
        if self.held is None:
            for h in stage.hands:
                q = (W @ (*h.grip.p, 1.0))[:3]
                far = math.dist(q, (self.mouse[0], TOP + 0.03, self.mouse[1]))
                if h.here and h.holds is None and far < 0.11 and "grip" in h.pressed:
                    self.held, self.moved = (h, q), True
                    h.buzz(0.4, 0.03)
        if self.held is None:
            return
        h, was = self.held
        if not h.here or "grip" not in h.held:
            self.held = None
            if self._clicks:
                self._clicks = False
                io.add_mouse_button_event(0, False)
            return
        q = (W @ (*h.grip.p, 1.0))[:3]
        by, self.held = q - was, (h, q)
        h.busy = h.keeps = h.steers = True               # (its stick's the wheel)
        h.shape = "open"
        if q[1] < TOP + LIFTED:                          # (there's no desk to rest a hand on: it needn't be right down)
            self.at[0] = min(self.wide - 1.0, max(0.0, self.at[0] + by[2] * SPEED))
            self.at[1] = min(self.high - 1.0, max(0.0, self.at[1] - by[0] * SPEED))
        # (the arrow goes with the hand to the edges of the screen, whatever stops the mouse)
        for i, (low, high) in enumerate(((house.DESK[0] - ROAM[0][0], house.DESK[0] + ROAM[0][1]), ROAM[1])):
            self.mouse[i] = min(high, max(low, q[i * 2]))
        io.add_mouse_source_event(imgui.MouseSource.mouse)
        io.add_mouse_pos_event(w + self.at[0], self.at[1])
        click = "trigger" in h.held
        if click != self._clicks:
            self._clicks = click
            io.add_mouse_button_event(0, click)
            h.buzz(0.3, 0.012)
        if abs(h.stick[1]) > 0.25:
            io.add_mouse_wheel_event(0.0, h.stick[1] * 0.25)

    def leave(self, stage, io):
        """Nobody's near it any more."""
        self.board.rest(io)
        if self._clicks:
            io.add_mouse_button_event(0, False)
        self.held, self._clicks = None, False
        if stage is not None and self.screen in stage.more:
            stage.more = []

    def page(self, stage):
        """The app, on the part of the canvas that's the screen's."""
        w = stage.size[0]
        if self.screen not in stage.more or stage._strip < self.wide:
            return
        self.app.draw((w, 0, self.wide, self.high), 21.0 * self.high / TALL, "Stand up")
        if self.held is not None:                        # its arrow
            dl, (x, y) = imgui.get_foreground_draw_list(), (w + self.at[0], self.at[1])
            for grow, c in ((2.0, (0, 0, 0, 1)), (0.0, (1, 1, 1, 1))):
                dl.add_triangle_filled((x - grow, y - 2 * grow), (x - grow, y + 25 + 2 * grow),
                                       (x + 18 + 2 * grow, y + 18 + grow), imgui.color_u32(*c))

    # ------------------------------------------------------------------ to be drawn
    def rows(self):
        """[(Thing, matrix)] of it."""
        if self.solid is None:
            self.make()
        return [(self.solid, np.eye(4)), (self._mouse, place((self.mouse[0], TOP + 0.003, self.mouse[1])))]

    def glows(self, glow, back):
        """The keys, which have a light of their own."""
        b = self.board
        now = tuple(sorted(b.keys.index(k) for k in b.down.values())), b.shift, b.ctrl
        if now != self._shown:
            if self.caps is not None:
                self.caps.delete()
            self._shown, self.caps = now, self._caps(now[0])
        how = self.app.lights.how(back)
        glow.draw("keys", self.caps, back @ place((BOARD[0], BOARD[1], 0.0)), self.letters, **how)
        m = back @ place((self.mouse[0], TOP + 0.0045, self.mouse[1]))
        flat = np.eye(4)
        flat[:3, 1], flat[:3, 2] = (0, 0, -1), (0, 1, 0)  # (from facing +z to facing up)
        glow.draw("lit", self.foot, m @ flat, **how)
        glow.draw("lit", self.wheel, m, **how)
        self.tower.glows(glow, back, self.app.lights)

    def _caps(self, down):
        """Every key's block, its top with its letter on it."""
        pos, uv, idx = [], [], []
        ring = ((-1, -1), (-1, 1), (1, 1), (1, -1))
        for n, k in enumerate(self.board.keys):
            waits = k.name in ("Shift", "Ctrl") and getattr(self.board, k.name.lower())
            y = -DEEP if n in down or waits else 0.0
            w, d = k.wide * PITCH / 2 - (PITCH - CAP) / 2, CAP / 2
            us, vs = (k.u / PITCH + 8.0) / 16.0, 0.5 + k.v / PITCH / 5.0
            du, dv = k.wide / 32.0, 0.1
            top = [(k.v + d * a, y, k.u + w * b) for a, b in ring]
            foot = [(k.v + (d + SLOPE) * a, -0.009, k.u + (w + SLOPE) * b) for a, b in ring]
            faces = [(top, [(us + (du - 0.0022) * b, vs + (dv - 0.007) * a) for a, b in ring])]
            faces += [((top[i], top[(i + 1) % 4], foot[(i + 1) % 4], foot[i]), [(us - du, vs + dv)] * 4)
                      for i in range(4)]
            for q, t in faces:
                at = len(pos)
                pos += q
                uv += t
                idx += [at, at + 1, at + 2, at, at + 2, at + 3]
        return scene.Mesh(pos, None, uv, None, idx)
