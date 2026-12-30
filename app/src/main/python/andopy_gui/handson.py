"""People and creatures under a player's hands, in a headset: what's touched, what's taken hold of, and let go of. It's
something to be chosen, like taking things from afar (andopy_gui.afar), and by the same rules: a game that supports it
says so, and then it's in vr.likes(): off to begin with for somebody who plays alone; whoever hosts a game has it from
the start, and their guests have it if the host says so.

    hands = handson.Hands()
    if handson.allowed():                                       # each frame: this says that the game supports it, too
        for e in hands.step(stage, W, [handson.Being(who, foot, a, b, r)]):
            e.kind                                              # "touch", "take" or "let"
            e.who, e.side, e.place, e.speed                     # whom, which hand, where it is, and how fast (vectors)
    hands.foot(side)                                            # where the feet of whoever it holds would now be

W: a 4x4 matrix from the seat to the axes the places are in. A Being is as thick as r round the line from a to b, and
who is the game's own object for them. What comes of it, whether they come along or pull free, is the game's to say
(procibattle.touching has rules for that); hands.drop(who) opens a hand that has them.

Somebody small should only ever be touched, never held: grab=False.
"""
from dataclasses import dataclass

import numpy as np

from andopy_gui import afar

__all__ = ["Being", "Event", "Hands", "allowed", "option"]

NEAR, GONE = 0.05, 0.13                                  # m from them: where a touch begins, and is over
SLIPS = 0.55                                             # m that a hand may be off from what it holds
WORDS = "Touch and take hold of people and creatures"
_asked = [False]


def allowed(supports=True):
    """Whether hands may, as things are, in a game that supports it."""
    _asked[0] = bool(supports)
    return afar.allowed(1.0 if supports else 0.0, "people") > 0


def option():
    """Whether it's so in this game, to choose, in an ImGui window (vr.likes() has it)."""
    afar.choose("people", _asked[0], WORDS)


@dataclass
class Being:
    who: object
    foot: object                                         # where they stand
    a: object
    b: object
    r: float
    grab: bool = True
    light: bool = False                                  # they go wherever the hand goes: it never slips off


@dataclass
class Event:
    kind: str
    who: object
    side: int
    place: np.ndarray
    speed: np.ndarray


class Hands:
    def __init__(self):
        self.close()

    def close(self):
        self.held, self._off = [None, None], [None, None]        # whom each has, and the hand from their feet
        self.on, self.near = [None, None], [None, None]          # whom it touches; whom it could take
        self._was, self._now = [[], []], [None, None]

    def holds(self, who):
        return any(h is who for h in self.held)

    def foot(self, side):
        return self._now[side] - self._off[side]

    def drop(self, who):
        for i in (0, 1):
            if self.held[i] is who:
                self.held[i] = self._off[i] = None

    def _speed(self, i):
        was = self._was[i]
        t = sum(dt for _, dt in was[1:])
        return (was[-1][0] - was[0][0]) / t if t > 1e-4 else np.zeros(3)

    def step(self, stage, W, beings, dt, skip=()):
        """[Event], once a frame. skip: hands (0, 1) that have something else to do."""
        out, W = [], np.asarray(W, float)
        self.seen = {id(b.who): b for b in beings}
        for i, h in enumerate(stage.hands):
            who, self.near[i] = self.held[i], None
            if not h.here:
                self._let(i, out)
                self.on[i], self._was[i] = None, []
                continue
            p = self._now[i] = (W @ (*h.grip.p, 1.0))[:3]
            self._was[i] = (self._was[i] + [(p, max(1e-4, dt))])[-6:]
            if who is not None:
                b = self.seen.get(id(who))
                if b is None or "grip" not in h.held or \
                        not b.light and np.linalg.norm(b.foot + self._off[i] - p) > SLIPS:
                    self._let(i, out)
                else:
                    h.busy = h.keeps = True
                    h.shape = "hold"
                continue
            if i in skip or h.busy or h.on is not None:
                self.on[i] = None
                continue
            far, b = min(((_far(p, b), b) for b in beings), key=lambda e: e[0], default=(9.0, None))
            if self.on[i] is not None and (b is None or b.who is not self.on[i] or far > GONE):
                self.on[i] = None
            if b is None or far > NEAR:
                continue
            if self.on[i] is None:
                self.on[i] = b.who
                out.append(Event("touch", b.who, i, p, self._speed(i)))
                h.buzz(0.18, 0.02)
            if b.grab:
                self.near[i] = b.who
                if "grip" in h.pressed:
                    self.held[i], self._off[i] = b.who, p - np.asarray(b.foot, float)
                    h.busy = h.keeps = True
                    h.shape = "hold"
                    h.buzz(0.45, 0.03)
                    out.append(Event("take", b.who, i, p, self._speed(i)))
        return out

    def _let(self, i, out):
        who, self.held[i] = self.held[i], None
        self._off[i] = None
        if who is not None and not self.holds(who):      # (the other hand may have them still)
            out.append(Event("let", who, i, self._now[i], self._speed(i)))

    def at(self, side, stage, W):
        """Where a hand that holds somebody is to be seen: on them. A 4x4 matrix from the seat, or None."""
        b = self.seen.get(id(self.held[side])) if self.held[side] is not None else None
        if b is None:
            return None
        h = stage.hands[side]
        m = h.grip.matrix
        m[:3, :3] = h.aim.R
        m[:3, 3] = (np.linalg.inv(W) @ (*(np.asarray(b.foot, float) + self._off[side]), 1.0))[:3]
        return m

    seen = {}


def _far(p, b):
    """How far a place is from a Being: below 0 in it."""
    a, way = np.asarray(b.a, float), np.asarray(b.b, float) - np.asarray(b.a, float)
    k = min(1.0, max(0.0, float((p - a) @ way) / max(1e-9, float(way @ way))))
    return float(np.linalg.norm(a + way * k - p)) - b.r
