"""The keyboard that comes up in a headset when there's something to type: in front of the player, whatever the game.

It needs nothing of a game: whenever a text field of Dear ImGui's is being written in, it's there, to be typed on with
both forefingers, or pointed at and pressed with the trigger; a grip takes hold of it and puts it somewhere else. It
goes when the field's left (Enter, Esc, or a press anywhere else). Stage.board is it.

    stage.board.rest()                                     # each frame that a world has a keyboard of its own (the hub)

The player may do without (vr.likes()): then there's a PC's own.
"""
import math

import numpy as np

from andopy_gui import vr
from andopy_gui.keyboard import AGAIN, WAIT, Keyboard

__all__ = ["Board", "option"]

SIZE = 1024, 328                                         # its pixels, beside the canvas
WIDE = 0.60                                              # metres
AHEAD, DOWN = 0.47, 0.40                                 # from the eyes
LINGERS = 0.15                                           # seconds without a field before it goes (one to the next)
KEYS = {"up": "up_arrow", "down": "down_arrow", "left": "left_arrow", "right": "right_arrow",
        "pageup": "page_up", "pagedown": "page_down"}
STAYS = "Shift", "Ctrl", "F keys"


def wanted():
    return bool(vr.settings().get("keyboard", True))


def option():
    """Whether it comes up, to choose, in an ImGui window (vr.likes() has it)."""
    from andopy_gui import imgui
    changed, on = imgui.checkbox("A keyboard in the air when there's something to type", wanted())
    if changed:
        vr.keep(keyboard=on)


class Board:
    """See the module's doc. open: whether it's up; down: {a hand's side: [the key, seconds till it goes again]}."""

    def __init__(self):
        self.panel = vr.Panel(None, None, WIDE, near=True, over=True, move=True, shown=False)
        self.keys, self.down, self.open = Keyboard(), {}, False
        self._gone, self._rests = 0.0, 0

    def rest(self):
        """There's another keyboard here: for this frame and the next."""
        self._rests = 2

    def panels(self):
        return [self.panel] if self.panel.shown else []

    def step(self, stage, ui, dt):
        """The stage calls it, before what's pointed at. ui: the view's imgui.Renderer, or None."""
        self._rests = max(0, self._rests - 1)
        writes = ui is not None and ui.io is not None and ui.io.want_text_input and not self._rests and wanted()
        self._gone = 0.0 if writes else self._gone + dt
        if writes and not self.open:
            self.open = True
            self._place(stage)
        elif self.open and not writes and (self._gone > LINGERS or self._rests):
            self.open, self.down, self.panel.carried = False, {}, None
            self.keys.shift = self.keys.ctrl = 0
        if self.open:
            stage.typed = SIZE[0]                        # (once it's there it stays: making it again takes time)
        self.panel.shown = self.open and stage._typed > 0
        if self.panel.shown:
            x = stage.size[0] + stage._strip + stage._cuff
            self.panel.area = x, 0, x + SIZE[0], min(SIZE[1], stage.size[1])

    def _place(self, stage):
        """Where hands reach it, below what's being looked at, and turned to the eyes."""
        ahead = -stage.head.R[:, 2]
        flat = math.hypot(ahead[0], ahead[2])
        yaw = math.atan2(-ahead[0], -ahead[2]) if flat > 0.2 else 0.0
        to = np.array([math.sin(yaw) * AHEAD, DOWN, math.cos(yaw) * AHEAD])          # (from it to the eyes)
        tilt = -math.degrees(math.atan2(DOWN, AHEAD))
        self.panel.at = vr.place(stage.head.p - to, math.degrees(yaw), tilt)

    # ------------------------------------------------------------------ typing
    def key(self, h):
        """The key that a hand's at, or None."""
        if h.on is None or h.on[0] is not self.panel:
            return None
        _, u, v, _ = h.on
        x0, y0, x1, y1 = self.panel.area
        x, y = x0 + u * (x1 - x0), y0 + v * (y1 - y0)
        return next((what for what, (a, b, c, d) in self.keys.places((x0, y0, x1 - x0, y1 - y0))
                     if a <= x < c and b <= y < d), None)

    def press(self, stage, ui, pushing, dt):
        """What the hands do to it. pushing(hand, whether it was): the Stage's."""
        for h in stage.hands:
            what, was = self.key(h) if self.panel.shown and h.here and not h.busy else None, self.down.get(h.side)
            if what is None or not pushing(h, was is not None):
                self.down.pop(h.side, None)
            elif was is not None:                        # (a finger that slides goes on with the one it pushed)
                was[1] -= min(dt, 0.05)                  # (a picture that's late isn't a key that's held)
                if was[1] <= 0 and was[0] not in STAYS:
                    was[1] += AGAIN
                    self._type(was[0], ui)
            elif not getattr(h, "_in", False) if h.touching else "trigger" in h.pressed:
                self.down[h.side] = [what, WAIT]
                h.buzz(0.4, 0.012)
                self._type(what, ui)

    def _type(self, what, ui):
        from andopy_gui import imgui
        if ui is None or ui.io is None:
            return
        io, out, shift = ui.io, [], self.keys.shift
        self.keys._press(what, out)
        for name, ctrl in out:
            if len(name) == 1 and not ctrl:
                io.add_input_characters_utf8(name)
                continue
            name = KEYS.get(name, name.lower())
            key = getattr(imgui.Key, "_" + name if name.isdigit() else name, None)
            if key is None:                              # (Ctrl with a sign)
                continue
            mods = [m for m, on in ((imgui.ImGuiMod_Ctrl, ctrl), (imgui.ImGuiMod_Shift, shift)) if on]
            for m in mods:
                io.add_key_event(m, True)
            io.add_key_event(key, True)
            io.add_key_event(key, False)
            for m in mods:
                io.add_key_event(m, False)

    # ------------------------------------------------------------------ what's on it
    def draw(self, stage):
        """imgui.Renderer calls it, before it draws the frame. It's over everything, and no window: the field that's
        being written in stays the one that is."""
        if not self.panel.shown or self.panel.area is None:
            return
        from andopy_gui import imgui
        x0, y0, x1, y1 = self.panel.area
        dl = imgui.get_foreground_draw_list()
        dl.push_clip_rect((x0, y0), (x1, y1))
        dl.add_rect_filled((x0, y0), (x1, y1), imgui.color_u32(0.05, 0.06, 0.08, 1.0))
        self.keys.paint(dl, (x0, y0, x1 - x0, y1 - y0), {k for k, _ in self.down.values()},
                        {self.key(h) for h in stage.hands})
        dl.pop_clip_rect()
