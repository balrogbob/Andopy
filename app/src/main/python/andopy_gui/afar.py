"""Taking things from afar, in a headset: point at something that's out of reach, squeeze the grip, and it comes to
your hand. A door, a drawer or a lever that you point at goes as your hand does, from where you are. What's really at
your hand always comes first.

A game that supports it says so, and then it's there to be chosen (vr.likes()): off to begin with for somebody who
plays alone. Whoever hosts a game has it from the start, and their guests have it if the host says so. A physics.World
does all the rest by itself:

    world.afar = 5.0         # metres: this game supports it. None: it doesn't
    afar.starts = True       # and it's what the game's about: on from the start for everybody

What a game picks up in its own way can have it too, with a stage from vr.stage(view):

    far = stage.afar.reach(5.0)                                  # each frame. 0: not now
    got = stage.afar.seek(hand, W, far, [(thing, place, size)])  # what hand points at, and it's shown: (thing, place)
"""
import math
import os
import sys

import numpy as np

__all__ = ["Afar", "allowed", "choose", "comes", "game", "option", "starts"]

NEAR = 0.20                                              # nearer than this, the hand itself is for
WIDE, KEEPS = math.radians(7), math.radians(10)          # how far off it may point, and still, once it has found it
COMES = 9.0                                              # m/s
GAIN = 2.0                                               # how much further than the hand a door goes
MARK = (0.55, 0.95, 0.75, 1.0)

name = ""                                                # what it's called, if not as its file is
starts = False                                           # whether that's on till the player says no, in this game
_asked = [0.0]                                           # how far the game supports it, as it said last


def game():
    """What the player's choice for this game is kept under."""
    if name:
        return name
    path = getattr(sys.modules.get("__main__"), "__file__", None) or sys.argv[0] or "andopy"
    return os.path.splitext(os.path.basename(path))[0]


def _kept(name):
    from andopy_gui import vr
    kept = vr.settings().get(name)
    return kept if isinstance(kept, dict) else {}


def _room():
    """The andopy_gui.net.Room they're all in, if they play with others."""
    net = sys.modules.get("andopy_gui.net")
    return net.current() if net is not None else None


def allowed(far, what="afar"):
    """How far off things can be taken, in metres, where the game supports so far. 0: they can't be, as things are."""
    if not far or far <= 0:
        return 0.0
    room = _room()
    if room is not None and not room.hosting and room.lets.get(what) is not True:
        return 0.0
    begins = room is not None or (starts and what == "afar")
    return float(far) if _kept(what).get(game(), begins) else 0.0


def option():
    """Whether it's so in this game, to choose, in an ImGui window (vr.likes() has it)."""
    choose("afar", _asked[0], "Take things from afar: point at them and squeeze the grip")


def choose(what, far, words):
    """A tick for something that a game may support, and for a host whether guests may too."""
    from andopy_gui import imgui, vr
    if not far:
        return
    room = _room()
    if room is not None and not room.hosting and room.lets.get(what) is not True:
        imgui.text_disabled(words + " (if the host lets you)")
        return
    changed, on = imgui.checkbox(words, allowed(far, what) > 0)
    if changed:
        vr.keep(**{what: dict(_kept(what), **{game(): on})})
    if room is not None and room.hosting:
        changed, on = imgui.checkbox(f"My guests may too##{what}", room.lets.get(what) is True)
        if changed:
            room.let(what, on)


class Afar:
    """A vr.Stage's."""

    def __init__(self, stage):
        self.stage = stage
        self._was = [None, None]                         # what each hand pointed at last
        self._marks = [None, None]                       # [where that is, from the seat; how big; frames to show it]

    def reach(self, far):
        """How far a hand can take things now, where the game supports so far."""
        _asked[0] = far or 0.0
        return allowed(far)

    def free(self, h):
        """Whether a hand has nothing else to do."""
        return h.here and not (h.busy or h.keeps or h.on or h.holds or h.over or self.stage.lend or self.stage._menus
                               or self.stage.world.armed == h.side)

    def seek(self, h, W, far, spots, clear=None):
        """What a hand points at, of [(what, its place, how big it is)]: (what, place), or None. W: a 4x4 matrix from
        the seat to where the places are; clear(from, place, what) says whether nothing's in between."""
        was, self._was[h.side] = self._was[h.side], None
        if far <= 0 or not spots or not self.free(h):
            return None
        W = np.asarray(W, float)
        p, way = (W @ (*h.aim.p, 1.0))[:3], W[:3, :3] @ h.aim.ahead
        way = way / np.linalg.norm(way)
        d = np.array([s[1] for s in spots], float).reshape(-1, 3) - p
        big = np.array([s[2] for s in spots], float)
        along, dist = d @ way, np.linalg.norm(d, axis=1)
        aside = np.maximum(0.0, np.linalg.norm(d - along[:, None] * way, axis=1) - big)
        off = np.arctan2(aside, along)
        same = np.array([s[0] is was for s in spots])
        can = np.nonzero((along > 0) & (dist - big < far) & (dist > NEAR) & (off < np.where(same, KEEPS, WIDE)))[0]
        straight = np.arctan2(np.linalg.norm(d - along[:, None] * way, axis=1), along)
        score = off + straight * 0.5 + dist * 0.012 - same * math.radians(1)      # (of big ones, what's in the middle)
        for i in can[np.argsort(score[can])][:4]:
            what, at, size = spots[i]
            if clear is None or clear(p, d[i] + p, what):
                break
        else:
            return None
        self._was[h.side] = what
        self._marks[h.side] = [(np.linalg.inv(W) @ (*at, 1.0))[:3], min(0.25, max(0.03, size)), 2]
        if what is not was:
            h.buzz(0.12, 0.012)
        return what, np.array(at, float)

    def draw(self, eye):
        from andopy_gui import vr
        s = self.stage
        for h, mark in zip(s.hands, self._marks):
            if mark is None or mark[2] <= 0 or not s.world.on or h.keeps:
                continue
            at, size, _ = mark
            p, far = h.aim.p, float(np.linalg.norm(at - h.aim.p))
            for k in np.linspace(0.12, 0.92, 9):
                r = 0.009 + 0.004 * k * far
                s.solid(eye, s._dot, vr.place(p + (at - p) * k) @ np.diag([r, r, r, 1.0]), MARK, 0.0)
            z = at - p                                   # a ring of dots round it, as it's seen from the hand
            z = z / max(1e-6, np.linalg.norm(z))
            x = np.cross((0.0, 1.0, 0.0) if abs(z[1]) < 0.9 else (1.0, 0.0, 0.0), z)
            x /= np.linalg.norm(x)
            y, r = np.cross(z, x), size + 0.03
            for a in np.arange(12) * math.tau / 12:
                s.solid(eye, s._dot, vr.place(at + (x * math.cos(a) + y * math.sin(a)) * r) @
                        np.diag([*[0.012 + 0.007 * far] * 3, 1.0]), MARK, 0.0)

    def step(self):
        """The stage calls it each frame, before the game's."""
        for m in self._marks:
            if m is not None:
                m[2] -= 1


def comes(gap, dt):
    """What's left of the way to the hand (a vector) after dt more."""
    n = float(np.linalg.norm(gap))
    return gap * max(0.0, 1.0 - COMES * dt / n) if n > 1e-6 else np.zeros(3)
