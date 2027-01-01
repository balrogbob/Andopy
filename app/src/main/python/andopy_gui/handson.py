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

A game with a player of its own (andopy_gui.afoot.Feet) has the rest in a Folk: how long somebody's held, how they come
along, and how what's small is carried and thrown:

    folk = handson.Folk(view, feet)
    for e in folk.step(dt, eye, [handson.around(who, pos, yaw, (wide, high, long)), ...]):     # before feet.step()
        e.kind                                                  # also "tap" (a squeeze that's over at once: USE, say),
    at = feet.step(...); folk.after()                           # "loose", "bite" (what has teeth), "lands"
    if folk.how(who): pos = folk.place(who, pos, dt, push)      # "carry", "limb" or "flies": they've no say just now
"""
import math
from dataclasses import dataclass

import numpy as np

from andopy_gui import afar

__all__ = ["Being", "Event", "Folk", "Hands", "allowed", "around", "option"]

NEAR, GONE = 0.05, 0.13                                  # m from them: where a touch begins, and is over
SLIPS = 0.55                                             # m that a hand may be off from what it holds
PULL, HARD, FALL = 1.1, 9.0, 9.8                         # m/s they come along; m/s one can be thrown; m/s2
TAP, RESTS = 0.35, 2.0                                   # s: a squeeze that's shorter; till who's got loose can be held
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
    lasts: float = 2.5                                   # for a Folk: seconds till they pull free,
    bites: bool = False                                  # and whether they've teeth, when they're carried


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


def around(who, pos, yaw, size, **like):
    """A Being of that size (m: wide, high, long), standing at pos and facing yaw (degrees; 0: +Z). like: as Being's."""
    wide, high, long = (float(v) for v in size)
    p = np.array(pos, float)
    if long > 1.3 * high:                                # (on four feet)
        r = max(0.08, min(0.5, wide / 2, high / 2))
        n, a = max(0.0, long / 2 - r), math.radians(yaw)
        way, up = np.array((math.sin(a), 0.0, math.cos(a))) * n, np.array((0.0, max(r, high * 0.6), 0.0))
        return Being(who, p, p + up - way, p + up + way, r, **like)
    r = max(0.08, min(0.25 if high > 0.9 else 0.5, wide / 2, long / 2, high / 2))
    return Being(who, p, p + (0.0, r, 0.0), p + (0.0, max(r + 0.01, high - r), 0.0), r, **like)


@dataclass
class _Hold:
    who: object
    how: str                                             # "carry" or "limb"; or, thrown, "flies"
    start: np.ndarray                                    # where they stood
    to: np.ndarray                                       # and where the hand would have them
    lasts: float
    bites: bool
    t: float = 0.0
    bite: float = 0.8                                    # s till it does
    vel: object = None


class Folk:
    """Whoever's about in a first-person game, under its player's hands: see the module's doc."""

    def __init__(self, view, feet):
        self.view, self.feet, self.hands = view, feet, Hands()
        self._has, self._rests, self._W, self._stage, self._landed = {}, {}, np.eye(4), None, []

    def close(self):
        """You're somewhere else."""
        self.hands.close()
        self._has, self._rests, self._landed = {}, {}, []

    def how(self, who):
        """What's being done with them: "carry", "limb", "flies" (thrown, and not down yet) or ""."""
        h = self._has.get(id(who))
        return h.how if h is not None else ""

    def step(self, dt, eye, beings, supports=True):
        """[Event]. eye: the player's; beings: those who are near, and everybody who's held or flies."""
        from andopy_gui import vr
        stage, out = vr.stage(self.view), [Event("lands", w, 0, p, np.zeros(3)) for w, p in self._landed]
        self._landed = []
        self._rests = {k: v - dt for k, v in self._rests.items() if v > dt}
        here = {id(b.who) for b in beings}
        for k in [k for k, h in self._has.items() if h.how == "flies" and k not in here]:
            del self._has[k]
        if not allowed(supports) or stage is None or not stage.world.want:
            return out + self._empty()
        self._stage, W = stage, np.eye(4)
        W[:3, :3], W[:3, 3] = np.asarray(stage.world.origin, float)[:3, :3], eye
        self._W = W
        for i, who in enumerate(self.hands.held):
            h = self._has.get(id(who)) if who is not None else None
            if h is not None:
                h.t += dt
                if h.how == "limb" and h.t > h.lasts:
                    self._loose(h)
                    stage.hands[i].buzz(0.7, 0.05)
                    out.append(Event("loose", who, i, h.to, np.zeros(3)))
        able = [b if b.grab and id(b.who) not in self._rests else
                Being(b.who, b.foot, b.a, b.b, b.r, False) for b in beings if self.how(b.who) != "flies"]
        for e in self.hands.step(stage, W, able, dt, self._skip(stage)):
            if e.kind == "take":
                b = self.hands.seen[id(e.who)]
                self._has.setdefault(id(e.who), _Hold(e.who, "carry" if b.light else "limb", np.array(b.foot, float),
                                                      np.array(b.foot, float), b.lasts, b.bites))
            elif e.kind == "let":
                self._let(e, id(e.who) in here)
            out.append(e)
        for i, who in enumerate(self.hands.held):
            h = self._has.get(id(who)) if who is not None else None
            if h is not None:
                h.to = np.array(self.hands.foot(i), float)
                h.bite -= dt
                if h.bites and h.how == "carry" and h.bite <= 0:
                    h.bite = 1.4
                    stage.hands[i].buzz(0.9, 0.08)
                    out.append(Event("bite", who, i, h.to, np.zeros(3)))
        return out

    def _skip(self, stage):
        """Hands that have something else already."""
        f = self.feet
        return {i for i in (0, 1) if stage.world.armed == i or
                f.climber is not None and f.climber.holds[i] is not None or
                f.world is not None and f.world.hands is not None and f.world.hands[i].held is not None}

    def _let(self, e, here):
        h = self._has.pop(id(e.who), None)
        if h is None:
            return
        n = float(np.linalg.norm(e.speed))
        e.speed = e.speed * min(1.0, HARD / n) if n > 0 else e.speed
        if h.t < TAP and float(np.linalg.norm(h.to - h.start)) < 0.15:
            e.kind = "tap"
        if h.how == "carry" and here:
            h.how, h.vel, h.t = "flies", np.zeros(3) if e.kind == "tap" else np.array(e.speed, float), 0.0
            self._has[id(e.who)] = h

    def _loose(self, h):
        self.hands.drop(h.who)
        self._has.pop(id(h.who), None)
        self._rests[id(h.who)] = RESTS

    def _empty(self):
        """They're all let go of."""
        out = []
        for h in [h for h in self._has.values() if h.how != "flies"]:
            self.hands.drop(h.who)
            del self._has[id(h.who)]
            if h.how == "carry":
                h.how, h.vel = "flies", np.zeros(3)
                self._has[id(h.who)] = h
            out.append(Event("let", h.who, 0, h.to, np.zeros(3)))
        self.hands.close()
        return out

    def after(self):
        """After feet.step(): hands that hold somebody are drawn on them."""
        w = self.feet.world
        if w is None or w.hands is None or self._stage is None:
            return
        for i, side in enumerate(w.hands.sides):
            m = self.hands.at(i, self._stage, self._W) if self.hands.held[i] is not None else None
            if m is not None:
                side.hand.at = m

    # ------------------------------------------------------------------ where they are
    def pull(self, who, pos):
        """How fast they come along, held by a limb at pos: m/s, over the floor."""
        h = self._has.get(id(who))
        v = (h.to - pos) * (1, 0, 1) if h is not None and h.how == "limb" else np.zeros(3)
        far = float(np.linalg.norm(v))
        return v / far * PULL * min(1.0, (far - 0.2) * 5) if far > 0.2 else np.zeros(3)

    def to(self, who):
        """Where the hand would have their feet."""
        return self._has[id(who)].to

    def thrown(self, who):
        """For a game that has them fall and land by itself: how fast they go, once, as they're let go of; else None."""
        h = self._has.get(id(who))
        if h is None or h.how != "flies":
            return None
        del self._has[id(who)]
        return h.vel

    def place(self, who, pos, dt, push, ground=0.0):
        """Where they are now. push(p): p, out of the walls; ground: how high the floor is."""
        h = self._has[id(who)]
        if h.how == "limb":
            return push(np.array(pos, float) + self.pull(who, pos) * dt)
        if h.how == "carry":
            p = push(h.to.copy())
            p[1] = max(ground, h.to[1])
            return p
        h.t += dt
        h.vel = h.vel - (0.0, FALL * dt, 0.0)
        q = np.array(pos, float) + h.vel * dt
        p = push(q.copy())
        if float(np.hypot(*(p - q)[[0, 2]])) > 1e-4:     # (off the wall, and down)
            h.vel = h.vel * (0, 1, 0)
        p[1] = max(ground, q[1])
        if q[1] <= ground or h.t > 6.0:
            p[1] = ground
            del self._has[id(who)]
            self._landed.append((who, p.copy()))
        return p


def _far(p, b):
    """How far a place is from a Being: below 0 in it."""
    a, way = np.asarray(b.a, float), np.asarray(b.b, float) - np.asarray(b.a, float)
    k = min(1.0, max(0.0, float((p - a) @ way) / max(1e-9, float(way @ way))))
    return float(np.linalg.norm(a + way * k - p)) - b.r
