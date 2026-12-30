"""What's on a player's arm in a headset: how they are, a map and the last words, for a glance; and, for a game that has
one, a menu that comes up over it and is worked with the other hand (andopy_gui.wristmenu has how it's written).

    w = wrist.of(view)                                 # always: on a screen there's only its menu, in a window
    w.show(bars=[("Health", 0.7, (210, 60, 50))], lines=["Find the lift"], map=self.draw_map)     # each frame
    w.say("The door's open")                           # stays there a while
    w.menu = wristmenu.Menu(text, does=..., values=..., fills=...)       # if it's to have one
    if keys.tap("tab"): w.toggle()                     # on a screen; in a headset it's touched

It's lit while it's looked at. map(dl, (x0, y0, x1, y1)) draws on a Dear ImGui draw list. The menu opens at a touch of
the display, or at a press of the trigger while the other hand points at it, or with Menu + Y (or X); it goes along
with the arm till it's taken hold of with a grip, and stays in the air there. Lowering the arm puts it away.

Dear ImGui draws it with the rest of the game's (imgui.Renderer), so there's nothing else to call. The player says
which arm, or neither, with the rest of what they like (vr.likes()).
"""
import math

import numpy as np

from andopy_gui import vr

__all__ = ["Wrist", "of", "options"]

FACE, HOLO = (480, 200), (480, 600)                      # their pixels, one over the other beside the canvas
CUFF = 480
WIDE = 0.16                                              # metres: the display's
OPEN = 0.36                                              # and the menu's
INK, BACK = (226, 236, 244), (0.03, 0.05, 0.075, 0.96)
KEEPS = 6.0                                              # seconds that words stay


def of(view):
    """The view's Wrist, made the first time."""
    w = getattr(view, "_wrist", None)
    if w is None:
        w = view._wrist = Wrist(view)
    return w


def _imgui():
    from andopy_gui import imgui
    return imgui


def _side():
    side = vr.settings().get("wrist", "left")
    return side if side in ("left", "right", "off") else "left"


def options():
    """Which arm it's on, to choose, in an ImGui window (vr.likes() has it)."""
    imgui = _imgui()
    imgui.text("The display on your arm")
    for name in ("left", "right", "off"):
        imgui.same_line()
        if imgui.radio_button(name + "##wrist", _side() == name) and _side() != name:
            vr.keep(wrist=name)


class Wrist:
    """See the module's doc. menu: a wristmenu.Menu, or None; open: whether it's up."""

    def __init__(self, view):
        self.view, self.menu, self.open = view, None, False
        self.bars, self.lines, self.map, self.said = (), (), None, []
        self.face = vr.Panel(None, None, WIDE, near=True)
        self.holo = vr.Panel(None, None, OPEN, near=True, over=True, move=True)
        self.face.reach, self.face.arm = 0.6, 0
        self.arm, self.lit = 0, 0.0                      # which hand's; how much it's lit, 0 to 1
        self.pinned = False                              # the menu's been put somewhere: it stays there
        self._told, self._away, self._drawn, self._tall = 0, 0.0, False, HOLO[1] / 2

    # ------------------------------------------------------------------ what a game says
    def show(self, bars=(), lines=(), map=None):
        """What's on it now: bars [(words, 0 to 1, a colour, 0 to 255)], lines of words, and what draws a map. Each
        frame that the player has it on."""
        self.bars, self.lines, self.map, self._told = tuple(bars), tuple(lines), map, 3

    def say(self, text, seconds=KEEPS):
        """Words that stay there a while (the same ones aren't said twice)."""
        text = str(text)
        if text and not (self.said and self.said[-1][0] == text):
            self.said = self.said[-2:] + [[text, seconds]]
            s = vr.stage(self.view)
            if s is not None and self._on(s):
                s.hands[self.arm].buzz(0.18, 0.02)

    def toggle(self, on=None):
        """Opens the menu, or closes it."""
        on = not self.open if on is None else on
        on = on and self.menu is not None
        if on and not self.open:
            self.menu.at, self.menu.wrong = [], ""
        self.open, self.pinned, self._away = on, False, 0.0
        self.holo.carried = None

    # ------------------------------------------------------------------ in a headset
    def _on(self, stage):
        """Whether the player has it on their arm now."""
        return (self._told > 0 or self.menu is not None) and _side() != "off" and stage.world.on and \
            stage.world.hands and not stage._menus

    def panels(self):
        """Those that are to be seen, for the Stage. (The display's drawn with the arm it's on.)"""
        return [p for p, on in ((self.face, self.lit > 0.02), (self.holo, self.open)) if on and p.shown]

    def step(self, stage, dt):
        """The stage calls it, before what's pointed at."""
        self._told = max(0, self._told - 1)
        self.said = [[t, left - dt] for t, left in self.said if left > dt]
        on = self._on(stage)
        stage.cuff = CUFF if on else stage.cuff          # (once it's there it stays: making it again takes time)
        self.arm = 1 if _side() == "right" else 0
        if stage.world.armed == self.arm:                # (that arm's hand is busy with a weapon)
            self.arm = 1 - self.arm
        h = stage.hands[self.arm]
        self.face.shown = self.holo.shown = on and stage._cuff > 0
        if not on:
            self.lit, self.open, self._drawn = 0.0, False, False
            return
        x0 = stage.size[0] + stage._strip
        low = min(HOLO[1], stage.size[1] - FACE[1])
        self.holo.area = (x0, 0, x0 + HOLO[0], max(120, min(low, int(self._tall))))     # (as high as what's in it)
        self.face.area = (x0, low, x0 + FACE[0], low + FACE[1])
        self.face.at, self.face.arm = self.where(h, stage.body.forearm(h)), self.arm
        eyes = stage.head.p
        to = eyes - self.face.at[:3, 3]
        far = max(1e-6, float(np.linalg.norm(to)))
        faces, looks = float(to @ self.face.at[:3, 2]) / far, float(to @ stage.head.R[:, 2]) / far
        more = 0.12 if self.lit > 0.5 else 0.0
        seen = h.here and not h.keeps and faces > 0.5 - more and looks > 0.86 - more and far < 0.9
        self.lit += ((1.0 if seen else 0.0) - self.lit) * min(1.0, dt * (12.0 if seen else 6.0))
        self.face.alpha = self.lit
        if self.menu is None:
            self.open = False
        if self.open:
            self._follow(stage, h, seen, looks, dt)

    def _follow(self, stage, h, seen, looks, dt):
        """The menu, over the arm and turned to the player; or where they've put it."""
        self.pinned = self.pinned or self.holo.carried is not None
        self.holo.arm = None if self.pinned else self.arm
        up = self.holo.high(stage.size) / 2 + 0.07
        at = h.grip.p * 0.8 + self.face.at[:3, 3] * 0.2  # (over the wrist, and a little beyond it)
        at[1] = max(at[1], self.face.at[1, 3])
        out = at - stage.head.p
        out[1] = 0.0
        at = at + out / max(0.1, float(np.linalg.norm(out))) * 0.05 + (0.0, up, 0.0)
        if self.pinned:
            to = stage.head.p - self.holo.at[:3, 3]
            self._away = 0.0 if np.linalg.norm(to) < 2.5 else 9.0          # (it's been left behind)
        else:
            if not self._drawn:
                self._drawn, self._at = True, at
            self._at = self._at + (at - self._at) * min(1.0, dt * 9.0)
            to = stage.head.p - self._at
            yaw = math.degrees(math.atan2(to[0], to[2]))
            tilt = -math.degrees(math.atan2(to[1], math.hypot(to[0], to[2])))
            self.holo.at = vr.place(self._at, yaw, tilt)
            low = stage.head.p[1] - self.face.at[1, 3] > 0.62 or not h.here
            self._away = self._away + dt if low and not seen else 0.0
        if self._away > 1.2:
            self.toggle(False)
        if not self.open:
            self._drawn = False

    def where(self, h, arm=None):
        """Where the display is, on the back of that Hand's arm: a 4x4 matrix. arm: a body.Body's forearm() of it."""
        side = -1.0 if h.side == 0 else 1.0              # (which way the back of the hand is)
        R = h.aim.R
        m = np.eye(4)
        if arm is not None:                              # (strapped to that)
            wrist, d = arm
            goes, d = d, d + R[:, 2] * 1.5               # (but no further round than reads well)
            d = d / max(1e-6, float(np.linalg.norm(d)))
            out = side * R[:, 0]
            out = out - d * float(out @ d)
            far = float(np.linalg.norm(out))
            if far > 0.2:
                out /= far
                m[:3, 0], m[:3, 1], m[:3, 2] = side * d, np.cross(out, side * d), out
                rises = max(0.0, float(goes @ out)) * (WIDE / 2 + 0.05)     # (clear of a forearm that's bent up)
                m[:3, 3] = wrist + d * 0.075 + out * (0.046 + rises)
                return m
        m[:3, 0], m[:3, 1], m[:3, 2] = side * R[:, 2], -R[:, 1], side * R[:, 0]
        m[:3, 3] = h.grip.p + R @ np.array([side * 0.066, 0.0, 0.135])
        return m

    def solids(self):
        """What it's fixed to, to be drawn with the arm: [(matrix, colour)] of cubes a metre wide."""
        m = self.face.at
        return [(m @ vr.place((0, 0, -0.006)) @ np.diag([WIDE + 0.012, WIDE * FACE[1] / FACE[0] + 0.012, 0.010, 1.0]),
                 (0.10, 0.11, 0.13, 1.0)),
                (m @ vr.place((0, 0, -0.024)) @ np.diag([WIDE * 0.55, 0.058, 0.030, 1.0]), (0.16, 0.17, 0.19, 1.0))]

    # ------------------------------------------------------------------ what's on it
    def draw(self):
        """imgui.Renderer calls it, before it draws the frame."""
        stage = vr.stage(self.view)
        if stage is None:
            if self.open and self.menu is not None:
                self._window()
            return
        if not self._on(stage) or not stage._cuff or self.face.area is None:
            return
        if self.lit > 0.02:
            self._face()
        if self.open and self.holo.area is not None:
            self._holo()

    def _begin(self, name, area, flags=0):
        imgui = _imgui()
        W = imgui.WindowFlags_
        x0, y0, x1, y1 = area
        imgui.set_next_window_pos((x0, y0))
        imgui.set_next_window_size((x1 - x0, y1 - y0))
        imgui.push_style_color(imgui.Col_.window_bg, BACK)
        imgui.begin(name, None, W.no_title_bar | W.no_resize | W.no_move | W.no_collapse | W.no_docking |
                    W.no_saved_settings | W.no_focus_on_appearing | flags)
        imgui.pop_style_color()
        return imgui

    def _face(self):
        from andopy_gui import hud
        x0, y0, x1, y1 = self.face.area
        W = _imgui().WindowFlags_
        imgui = self._begin("##wrist", self.face.area, W.no_scrollbar | W.no_scroll_with_mouse)
        dl = imgui.get_window_draw_list()
        if imgui.is_window_hovered() and imgui.is_mouse_clicked(0) and self.menu is not None:
            self.toggle()
        left, right = x0 + 16, x1 - 16
        if self.map is not None:
            side = y1 - y0 - 16
            right = x1 - side - 20
            box = (x1 - side - 8, y0 + 8, x1 - 8, y1 - 8)
            dl.push_clip_rect(box[:2], box[2:], True)
            self.map(dl, box)
            dl.pop_clip_rect()
        y = y0 + 14
        for words, v, colour in self.bars[:3]:
            hud.text(dl, (left, y), INK, str(words), 23)
            v = max(0.0, min(1.0, float(v)))
            dl.add_rect_filled((left + 88, y + 5), (right, y + 23), hud.col((255, 255, 255), 0.12), 4)
            if v > 0.0:
                dl.add_rect_filled((left + 88, y + 5), (left + 88 + (right - left - 88) * v, y + 23),
                                   hud.col(colour), 4)
            y += 31
        rows = [(w, INK) for line in self.lines for w in hud.wrapped(str(line), right - left, 23)]
        rows += [(w, (250, 214, 120)) for t, _ in self.said for w in hud.wrapped(t, right - left, 23)]
        foot = 28 if self.menu is not None else 6
        room = max(1, int((y1 - foot - y) / 27))
        for words, colour in rows[-room:]:
            hud.text(dl, (left, y), colour, words, 23)
            y += 27
        if self.menu is not None:
            hud.text(dl, (left, y1 - 29), (130, 170, 200), "Close the menu" if self.open else "Touch: " +
                     self.menu.title.lower(), 20)
        imgui.end()

    def _holo(self):
        imgui = self._begin("##wristmenu", self.holo.area)
        self._pages(imgui, 46)
        imgui.end()

    def _pages(self, imgui, high):
        m, here = self.menu, self.menu.here
        wide = imgui.get_window_width() - imgui.get_style().window_padding[0]
        if m.at:
            if imgui.button("<  Back", (0, high)):
                m.back()
            imgui.same_line()
        imgui.align_text_to_frame_padding()
        imgui.text(m.words(here.words) if m.at else m.title)
        imgui.same_line(wide - high)
        if imgui.button("X##close", (high, high)):
            self.toggle(False)
            return
        imgui.separator()
        imgui.begin_child(f"page{'/'.join(m.at)}", (0, 0))
        top = imgui.get_cursor_screen_pos()[1] - imgui.get_window_pos()[1]
        m.draw(high)
        long = imgui.get_cursor_screen_pos()[1] - imgui.get_window_pos()[1] + imgui.get_scroll_y() - top
        imgui.end_child()
        self._tall = high + long + 5 * imgui.get_style().window_padding[1]

    def _window(self):
        """On a screen: at its right side."""
        w, h = self.view._imgui.shown
        em = max(15.0, h / 40)
        wide = min(w * 0.9, em * 22)
        imgui = self._begin("##wristmenu", (w - wide - 10, 10, w - 10, min(h - 10, em * 34)))
        self._pages(imgui, em * 1.9)
        imgui.end()
