"""Shots that can be met with a blade, for outland's Outland and storming's Melee.

As a rule a shot at you is there the moment it's fired. While a game gives ward, a function of (was, now), they're on
their way instead, to be seen coming, sidestepped, or stopped:

    who.ward = lambda was, now: what         # one went from was to now: "parry", "block", or None: it isn't stopped
    who.ward = None                          # there's nothing in your hand to stop one with: they're there at once
    who.incoming                             # [Bolt], for drawing: p, vel, back (it's on its way to whoever fired it)

A block's the end of it; a parry sends it back to whoever fired it. Among the events: ("loosed", from, to, whose),
("stopped", place, "block" or "parry") and ("spent", place), as one ends without anybody in its way. Mechs' guns and
shells are more than a blade can do anything about.
"""
import math
from dataclasses import dataclass

from .deepspace import add, dot, mul, size, sub, unit

FAST, LONGEST = 24.0, 1.0  # metres a second, or as fast as it must be to get there in so many seconds
WIDE = 0.5  # metres from your middle that it still hits you
BACK = 1.3  # how much faster one goes back


@dataclass
class Bolt:
    """A shot on its way."""
    p: tuple
    vel: tuple
    left: float  # metres
    hit: bool  # whether it's well aimed
    hurt: float
    name: str  # who you're hit by,
    by: int  # and their id
    back: bool = False


def off(a, b, p):
    """How far p is from the line from a to b."""
    way = sub(b, a)
    t = max(0.0, min(1.0, dot(sub(p, a), way) / max(1e-9, dot(way, way))))
    return math.dist(p, add(a, way, t))


class Warded:
    """What somebody is who's shot at. They have _middles() (your chest and your head), _stands(id) (the middle of
    whoever fired, or None) and _paid(id) (it's come back to them)."""
    ward, incoming = None, ()
    _midst, _pace_of = None, (0.0, 0.0, 0.0)

    def _looses(self, a, b, hit, hurt, name, by, whose, stopped=False):
        """Somebody at a shoots at b: whether that's on its way, rather than there. stopped: b is what's in between."""
        if self.ward is None:
            return False
        far = math.dist(a, b)
        fast = max(FAST, far / LONGEST)
        if hit:  # (to where you'll be)
            b = add(b, self._pace_of, far / fast)
            far = math.dist(a, b)
        left = far if hit or stopped else far + 3.0
        self.incoming = (*self.incoming, Bolt(tuple(a), mul(unit(sub(b, a)), fast), left, hit, hurt, name, by))
        self.events.append(("loosed", tuple(a), tuple(b), whose))
        return True

    def _come(self, dt):
        """They go on, a moment of it."""
        if self.ward is not None:
            p = self._middles()[0]
            if self._midst is not None and dt > 0:
                v = mul(sub(p, self._midst), 1.0 / dt)
                self._pace_of = v if size(v) < 12.0 else (0.0, 0.0, 0.0)
            self._midst = p
        else:
            self._midst, self._pace_of = None, (0.0, 0.0, 0.0)
        if not self.incoming:
            return
        bolts, self.incoming = self.incoming, ()
        self.incoming = tuple([q for q in bolts if self._flies(q, dt)])

    def _flies(self, q, dt):
        """One does: whether it's still about."""
        far = min(q.left, size(q.vel) * dt)
        was, now = q.p, add(q.p, unit(q.vel), far)
        q.p, q.left = now, q.left - far
        if q.back:
            at = self._stands(q.by)
            if at is not None and off(was, now, at) < 0.6:
                self._paid(q.by)
                self.events.append(("spent", now))
                return False
            if at is not None:
                q.vel = mul(unit(sub(at, now)), size(q.vel))
        else:
            what = self.ward(was, now) if self.ward is not None else None
            if what is not None:
                self.events.append(("stopped", now, what))
                at = self._stands(q.by) if what == "parry" else None
                if at is None:
                    return False
                q.vel, q.left = mul(unit(sub(at, now)), size(q.vel) * BACK), math.dist(at, now) + 6.0
                q.back = True
                return True
            if q.hit and q.left <= 0 and min(math.dist(now, p) for p in self._middles()) < WIDE:
                self.hurt(q.hurt, q.name)
                return False
        if q.left <= 0:
            self.events.append(("spent", now))
            return False
        return True
