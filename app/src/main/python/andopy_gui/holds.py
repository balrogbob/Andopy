"""Wheels, sticks and levers taken hold of with the player's own hands, in a headset (andopy_gui.vr): what a car's, a
mech's or a plane's cockpit has. procgen.Cockpit uses it for its own; a game with another cab makes one:

    holds = Holds([Wheel("steer", place(at, pitch=-23), 0.18, 1.7), Stick("legs", place(at), 0.16, 0.3)])
    holds.keep(view)                      # each frame the player's in the seat; nothing without a headset
    holds.values                          # {"steer": 0.4, "legs": (aside, ahead)}: only what's in a hand
    holds.of("steer")                     # the hands (vr.Hand) that have it
    wheel.angle, stick.aside, stick.ahead # radians, to draw them by: they go home when let go of

A hand takes hold with the grip, within reach of a thing, and has it till the grip's let go. While it does, its trigger
and buttons are still the game's (a gamepad's RT, A, B...), unless holds.quiet says it reads them from the hands itself,
but its grip and its stick aren't. Two hands on a wheel turn it together, and either may let go and take it again
elsewhere.

A mech has two sticks, and MechSticks is what they and their buttons say, for any game with one.

Places are in metres from the driver's eye with the axes models have: +X to the left, +Y up, +Z ahead. Positive is
right, and ahead.
"""
import math

import numpy as np

__all__ = ["Holds", "Wheel", "Yoke", "Stick", "Lever", "MechSticks", "FLIP"]

FLIP = np.diag([-1.0, 1.0, -1.0, 1.0])                   # those axes, and a headset's (+X right, +Z back)
AWAY = 0.30                                              # metres a hand may stray from what it holds
NEAR = 0.13                                              # how close it must be to take hold
ELBOW = np.array([0.27, -0.55, 0.02])                    # the left one, about where it is of somebody sitting


def _wrap(a):
    return math.remainder(a, math.tau)


def _clip(v, most):
    return max(-most, min(most, v))


def _bar(p, y, z):
    """A bar's 4x4 matrix: +Y along it, +Z as near to z as may be."""
    y = np.asarray(y, float) / np.linalg.norm(y)
    z = np.asarray(z, float) - y * float(np.dot(z, y))
    z /= np.linalg.norm(z)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = np.cross(y, z), y, z, p
    return m


class Control:
    """One of them. at: its own space's 4x4 matrix from the eye. back: how fast it goes home, radians a second."""
    back = 7.0

    def __init__(self, name, at):
        self.name, self.at, self._in = name, np.asarray(at, float), np.linalg.inv(np.asarray(at, float))
        self.hands = {}                                  # {side: where it was taken}

    def own(self, p):
        return (self._in @ np.append(p, 1.0))[:3]

    def strays(self, side, p):
        """How far a hand is from its hold on it."""
        return float(np.linalg.norm(p - self.bar(side)[:3, 3]))

    def home(self, dt):
        """Nobody has it: back to where it rests."""


class Wheel(Control):
    """A steering wheel, seen from the driver's side (its -Z), that turns about its Z. turn: radians either way."""

    def __init__(self, name, at, r, turn=1.7, thick=0.02):
        super().__init__(name, at)
        self.r, self.turn, self.angle, self.thick = r, turn, 0.0, thick

    @property
    def value(self):
        return self.angle / self.turn

    def far(self, p):
        """How far a hand is from what may be held of it, metres."""
        x, y, z = self.own(p)
        return math.hypot(math.hypot(x, y) - self.r, z)

    def take(self, side, p):
        x, y, _ = self.own(p)
        self.hands[side] = _wrap(math.atan2(y, x) - self.angle)

    def follow(self, where, dt):
        """where: {side: the hand's place}. Whether it's just come to its end."""
        turn = much = 0.0
        for side, p in where.items():
            x, y, _ = self.own(p)
            k = min(1.0, math.hypot(x, y) / self.r)**2 + 1e-3        # (near the middle it says little)
            turn += _wrap(math.atan2(y, x) - self.hands[side] - self.angle) * k
            much += k
        was, want = self.angle, self.angle + turn / much
        self.angle = _clip(want, self.turn)
        if self.angle != want:                           # (it slips through the hands)
            for side, p in where.items():
                x, y, _ = self.own(p)
                self.hands[side] = _wrap(math.atan2(y, x) - self.angle)
        return abs(self.angle) == self.turn != abs(was)

    def home(self, dt):
        self.angle -= _clip(self.angle, self.back * dt)

    def bar(self, side):
        """Where a hand is on it: (4x4 matrix, +Y along what it holds to the thumb), from the eye."""
        a = self.hands[side] + self.angle
        c, s = math.cos(a), math.sin(a)
        way = 1.0 if side == 0 else -1.0                 # thumbs up at the sides, and to each other over the top
        return self.at @ _bar((c * self.r, s * self.r, 0.0), (-s * way, c * way, 0.0), (0.0, 0.0, 1.0))


class Yoke(Control):
    """A plane's: two upright grips at places, that turn together about Z, and slide along it (slide metres)."""

    def __init__(self, name, at, places, turn=1.1, slide=0.09):
        super().__init__(name, at)
        self.places = [np.asarray(p, float) for p in places]
        self.turn, self.slide, self.angle, self.push = turn, slide, 0.0, 0.0

    @property
    def value(self):
        return self.angle / self.turn, self.push / self.slide

    def _spot(self, i):
        c, s = math.cos(self.angle), math.sin(self.angle)
        x, y, z = self.places[i]
        return np.array([c * x - s * y, s * x + c * y, z + self.push])

    def far(self, p):
        q = self.own(p)
        return min(float(np.linalg.norm(q - self._spot(i))) for i in range(len(self.places))
                   if all(i != h[0] for h in self.hands.values())) if len(self.hands) < len(self.places) else 9.0

    def take(self, side, p):
        q = self.own(p)
        free = [i for i in range(len(self.places)) if all(i != h[0] for h in self.hands.values())]
        i = min(free, key=lambda i: float(np.linalg.norm(q - self._spot(i))))
        self.hands[side] = i, _wrap(math.atan2(q[1], q[0]) - self.angle), q[2] - self.push

    def follow(self, where, dt):
        turn = push = 0.0
        for side, p in where.items():
            q, (_, a, z) = self.own(p), self.hands[side]
            turn += _wrap(math.atan2(q[1], q[0]) - a - self.angle) / len(where)
            push += (q[2] - z) / len(where)
        self.angle, self.push = _clip(self.angle + turn, self.turn), _clip(push, self.slide)
        return False

    def home(self, dt):
        self.angle -= _clip(self.angle, self.back * dt)
        self.push -= _clip(self.push, dt)

    def bar(self, side):
        c, s = math.cos(self.angle), math.sin(self.angle)
        return self.at @ _bar(self._spot(self.hands[side][0]), (-s, c, 0.0), (0.0, 0.0, 1.0))


class Stick(Control):
    """A stick that stands on its pivot (its space's middle, +Y up it): its handle's long metres up, and it leans to
    either side and ahead or back, lean radians at most. stays: what isn't sprung ("aside", "ahead"), but keeps where
    it's put, with a notch in the middle."""

    def __init__(self, name, at, long, lean=0.35, stays=(), dead=0.08):
        super().__init__(name, at)
        self.long, self.lean, self.stays, self.dead = long, lean, tuple(stays), dead
        self.aside = self.ahead = 0.0

    def _share(self, v):
        n = abs(v) / self.lean
        return 0.0 if n < self.dead else math.copysign((n - self.dead) / (1.0 - self.dead), v)

    @property
    def value(self):
        return self._share(self.aside), self._share(self.ahead)

    def _spot(self):
        c = math.cos(self.ahead)
        return np.array([-math.sin(self.aside) * c, math.cos(self.aside) * c, math.sin(self.ahead)]) * self.long

    def far(self, p):
        return float(np.linalg.norm(self.own(p) - self._spot())) if not self.hands else 9.0

    def take(self, side, p):
        self.hands[side] = self.own(p) - self._spot()

    def follow(self, where, dt):
        was = self.value
        for side, p in where.items():
            q = self.own(p) - self.hands[side]
            y = max(0.3 * self.long, q[1])
            self.aside = _clip(math.atan2(-q[0], y), self.lean)
            self.ahead = _clip(math.atan2(q[2], math.hypot(q[0], y)), self.lean)
        now = self.value
        return any(k in self.stays and (a == 0.0) != (b == 0.0) for k, a, b in zip(("aside", "ahead"), was, now))

    def home(self, dt):
        if "aside" not in self.stays:
            self.aside -= _clip(self.aside, self.back * dt)
        if "ahead" not in self.stays:
            self.ahead -= _clip(self.ahead, self.back * dt)

    def bar(self, side):
        p = self._spot()
        return self.at @ _bar(p, p, (0.0, 0.0, 1.0))


class Lever(Control):
    """One that goes ahead and back about its pivot (its space's middle) and stays where it's put. across: a bar lies
    over the top of it, else there's a knob."""

    def __init__(self, name, at, long, lean=0.5, across=True):
        super().__init__(name, at)
        self.long, self.lean, self.across, self.ahead = long, lean, across, 0.0

    @property
    def value(self):
        return self.ahead / self.lean

    def _spot(self):
        return np.array([0.0, math.cos(self.ahead), math.sin(self.ahead)]) * self.long

    def far(self, p):
        return float(np.linalg.norm(self.own(p) - self._spot())) if not self.hands else 9.0

    def take(self, side, p):
        q = self.own(p)
        self.hands[side] = _wrap(math.atan2(q[2], q[1]) - self.ahead)

    def follow(self, where, dt):
        was = self.ahead
        for side, p in where.items():
            q = self.own(p)
            self.ahead = _clip(_wrap(math.atan2(q[2], q[1]) - self.hands[side]), self.lean)
        return abs(self.ahead) == self.lean != abs(was)

    def bar(self, side):
        p = self._spot()
        across = (-1.0 if side == 0 else 1.0, 0.0, 0.0)  # thumbs to the middle
        return self.at @ _bar(p, across if self.across else p, (0.0, 0.0, 1.0))


class Holds:
    """The controls about a seat. See the module doc."""

    def __init__(self, controls):
        self.controls = list(controls)
        self.stage, self._left = None, 0
        self.quiet = ""                                  # "held": a hand that has one is no gamepad; "all": neither is

    def __getitem__(self, name):
        return next(c for c in self.controls if c.name == name)

    def keep(self, view):
        """They're there for this frame and the next. Whether there's a headset to take them in."""
        from andopy_gui import vr
        stage = vr.stage(view)
        if stage is None or not stage.world.want:
            self.drop()
            return False
        self.stage, self._left = stage, 3
        if stage.holds is not self:
            if stage.holds is not None:
                stage.holds.drop()
            stage.holds = self
        return stage.world.on

    def drop(self):
        """Lets go of everything."""
        for c in self.controls:
            c.hands.clear()
        if self.stage is not None and self.stage.holds is self:
            self.stage.holds = None
        self.stage = None

    @property
    def values(self):
        """{name: its value} of what's held."""
        return {c.name: c.value for c in self.controls if c.hands}

    def of(self, name):
        """The hands that have one."""
        return [self.stage.hands[i] for i in self[name].hands] if self.stage is not None else []

    def bars(self):
        """{side: (the control, the 4x4 matrix of what the hand's on)}, from the eye: to draw arms by."""
        out = {}
        for c in self.controls:
            for i in c.hands:
                m = c.bar(i)
                p = m[:3, 3]                             # (round it so the forearm goes back to its elbow)
                arm = p - ELBOW * (1.0 if i == 0 else -1.0, 1.0, 1.0)
                arm /= np.linalg.norm(arm)
                y = m[:3, 1] - arm * float(m[:3, 1] @ arm)           # (a wrist gives, so it needn't be quite along it)
                out[i] = c, _bar(p, m[:3, 1] + 1.6 * y / max(0.2, np.linalg.norm(y)), arm)
        return out

    @staticmethod
    def spot(hand):
        return FLIP[:3, :3] @ hand.grip.p

    def step(self, stage, dt):
        """For the Stage, each frame, once the hands are read."""
        self._left -= 1
        if self._left < 0:
            self.drop()
            return
        for h in stage.hands:
            i, p = h.side, self.spot(h)
            got = next((c for c in self.controls if i in c.hands), None)
            if got is not None and (not h.here or "grip" not in h.held or got.strays(i, p) > AWAY or stage._menus):
                del got.hands[i]
                h.buzz(0.2, 0.02)
                got = None
            if got is None and h.here and not (h.keeps or h.busy or stage._menus) and self.controls:
                c = min(self.controls, key=lambda c: c.far(p))
                was, h.over = h.over, c if c.far(p) < NEAR else None
                if h.over is not None:
                    if was is None:
                        h.buzz(0.12, 0.012)
                    if "grip" in h.pressed:
                        c.take(i, p)
                        h.buzz(0.5, 0.03)
                        got = c
            else:
                h.over = got
            h.holds = got
            if self.quiet and (got is not None or self.quiet == "all") and \
                    not any("menu" in o.held for o in stage.hands):
                h.busy = h.steers = True
        for c in self.controls:
            if c.hands:
                if c.follow({i: self.spot(stage.hands[i]) for i in c.hands}, dt):
                    for i in c.hands:
                        stage.hands[i].buzz(0.45, 0.02)
            else:
                c.home(dt)
        for i, (_, m) in self.bars().items():
            h = stage.hands[i]
            h.at, h.shape = FLIP @ m @ FLIP, "fist"


def gentle(v, power=1.4):
    """-1 to 1, finer in the middle."""
    return math.copysign(abs(v)**power, v)


class MechSticks:
    """A mech's two sticks: the left one for its legs, the right one for its body. step() each frame, after
    holds.keep(); then what's here is what the player wants:

        walk, turn      -1 to 1: ahead, and all of it to the right. None: nobody has that stick
        yaw, nod        -1 to 1: how fast its body turns to the right and looks up; its legs go straight on. Or None
        side            a step to the side: 1 right, -1 left. The first button of the hand with that stick
        both            this frame, both first buttons were pressed within TOGETHER seconds: jump jets, or whatever
                        a mech has instead of them; lift: since then one of them is still held
        weapon, mark    this frame, the second button: the right hand's, for other weapons; the left's, for the
                        next target
        middle          this frame, the body's stick was pressed in: it's to look straight ahead again
        cool            the same of the legs' stick, for whatever else the game has
        pulls           (left, right): each trigger, for its own side's weapons

    nosed (vr.settings()["nosed"]) has the right stick look up when it's pulled back, as a plane's does."""
    TOGETHER = 1.0

    def __init__(self, holds, legs="legs", body="body"):
        self.holds, self.names = holds, (legs, body)
        self.last, self.lift = [-9.0, -9.0], False
        self._clear()

    def _clear(self):
        self.walk = self.turn = self.yaw = self.nod = None
        self.side, self.pulls = 0.0, (False, False)
        self.both = self.weapon = self.mark = self.middle = self.cool = False

    def step(self, t):
        """t: the game's time, in seconds."""
        self._clear()
        stage = self.holds.stage
        if stage is None:
            self.lift = False
            return
        legs, body = (next(iter(self.holds.of(n)), None) for n in self.names)
        self.pulls = tuple("trigger" in h.held and (h.on is None or h.holds is not None) for h in stage.hands)
        for i, h in enumerate((legs, body)):
            if h is None:
                continue
            self.side += ("first" in h.held) * (1.0 if i else -1.0)
            if "first" in h.pressed:
                self.last[i] = t
                if abs(self.last[0] - self.last[1]) <= self.TOGETHER:
                    self.last, self.both, self.lift = [-9.0, -9.0], True, True
                    for o in stage.hands:
                        o.buzz(0.7, 0.05)
            if "second" in h.pressed or "stick" in h.pressed:
                h.buzz(0.3, 0.02)
        if legs is not None:
            x, z = self.holds[self.names[0]].value
            self.turn, self.walk = gentle(x), gentle(z, 1.2)
            self.mark, self.cool = "second" in legs.pressed, "stick" in legs.pressed
        if body is not None:
            from andopy_gui import vr
            x, z = self.holds[self.names[1]].value
            self.yaw, self.nod = gentle(x, 1.6), gentle(-z if vr.settings().get("nosed") else z, 1.6)
            self.weapon, self.middle = "second" in body.pressed, "stick" in body.pressed
        self.lift = self.lift and any(h is not None and "first" in h.held for h in (legs, body))
