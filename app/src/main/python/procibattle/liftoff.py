"""Ships that take themselves off the ground, for procibattle.skirmish: one that stands on a planet winds up her engines,
rises straight up, lifts her nose and stops there, in the air: then she's whoever's at the controls'. Once she's clear
of what's round her feet they can have her sooner, by asking, and she loses what way she has on by and by.

    scene.lift_off()                         # she stands on the ground: whether she's begun
    scene.rising                             # a Rise while she's at it, or None: .stage, .share, .wind (0 to 1)

And coming down, with flight assist on and nobody turning her, she levels herself over the last of it, so that her feet
meet the ground together.

Events: ("rising", body's name) as she begins, ("aloft", body's name) when she's yours. Standard library only."""
import math
from dataclasses import dataclass

from . import deepspace as ds
from .deepspace import cross, dot, mul, size, sub, unit

ZERO = 0.0, 0.0, 0.0
WIND = 1.3                                               # seconds: the engines, before she moves
NOSE = math.radians(6.0)                                 # how far it comes up
LEAST, MOST = 14.0, 90.0                                 # metres: how high she takes herself
LEVEL = 18.0, 0.35                                       # metres over her feet; radians a second


@dataclass
class Rise:
    body: object
    start: float                                         # the height she stood at
    top: float                                           # how far up she goes
    clear: float                                         # and from where on she can be had
    long: float                                          # seconds, once she moves
    t: float = 0.0
    up: float = 0.0                                      # how far she's got
    last: tuple = None                                   # where it put her

    @property
    def wind(self):
        """How far the engines have wound up."""
        k = min(1.0, self.t / WIND)
        return k * k * (3 - 2 * k)

    @property
    def share(self):
        return max(0.0, min(1.0, (self.t - WIND) / self.long))

    @property
    def stage(self):
        return "wind" if self.t < WIND else "rise"

    def high(self):
        """(how far up she is by now, how fast she goes)."""
        k = self.share
        return self.top * k * k * k * (4 - 3 * k), self.top * 12 * k * k * (1 - k) / self.long

    def nose(self):
        k = max(0.0, min(1.0, (self.share - 0.35) / 0.65))
        return NOSE * k * k * (3 - 2 * k)


class Rises:
    """The part of a Scene that has to do with it."""
    rising, _way_on = None, 0.0                          # (and how fast she was going up, as she was handed over)

    def lift_off(self):
        """She takes herself up from where she stands on a planet. Whether she does."""
        s = self.ship
        if not s.landed or s.body is None or self.suited or self.podded or self.rising is not None:
            return False
        long = s.spec["long"]
        top = max(LEAST, min(MOST, long * 0.8 + 6.0))
        s.landed, self.landed = False, ""
        s.vel, s.spin, s.stride = ZERO, ZERO, 0.0
        self.rising = Rise(s.body, s.height, top, top * 0.45, 3.0 + math.sqrt(top) * 0.5, last=s.at)
        self.events.append(("rising", s.body.name))
        return True

    def _rise_step(self, dt, hands):
        """A while of it. hands: somebody wants her. Whether she's still at it."""
        r, s = self.rising, self.ship
        if s.body is not r.body or self.docked or s.landed or self.suited or self.podded or \
                size(sub(s.at, r.last)) > 30.0 + 2000.0 * dt:            # (she's been put somewhere else)
            self.rising = None
            return False
        nose = r.nose()
        r.t += dt
        up, fast = r.high()
        s.at = self.space.move(s.at, mul(s.n, up - r.up))
        r.up, r.last = up, s.at
        s.q = ds.qunit(ds.qmul(s.q, ds.qabout((1.0, 0.0, 0.0), nose - r.nose())))
        s.vel, s.spin, s.stride = mul(s.n, fast), ZERO, 0.0
        s.push = 0.0, r.wind * (1.0 - 0.35 * r.share), 0.0
        s.sense()
        if r.share >= 1.0 or up >= r.clear and (hands or self.auto):
            self.rising, self._way_on = None, fast
            self.events.append(("aloft", r.body.name))
        return True

    def _eased(self, want, dt):
        """What she's told, just after: with flight assist she'd stop dead."""
        self._way_on *= math.exp(-1.6 * dt)
        if self._way_on < 0.2 or self.auto or not self.ship.assist or "pace" in want:
            self._way_on = 0.0
            return want
        return dict(want, pace=mul(self.ship.n, self._way_on))

    def _levels(self, want, dt):
        """Near the ground, and sinking."""
        s, turn = self.ship, want.get("turn", ZERO)
        if s.below is None or not s.assist or s.stride or not s.spec["lands"] or self.suited or self.podded or \
                max(map(abs, turn)) > 0.1 or dot(s.vel, s.n) > -0.3:
            return
        tall = getattr(s, "tall", s.spec["long"] * 0.09 + 1.5)
        c = dot(s.top, s.n)
        if s.height - s.below - tall > LEVEL[0] + s.spec["long"] * 0.2 or not 0.5 < c < 0.999999:
            return
        off, axis = math.acos(c), unit(cross(s.top, s.n))
        s.q = ds.qunit(ds.qmul(ds.qabout(axis, min(off, max(0.03, min(LEVEL[1], off * 2.5)) * dt)), s.q))


__all__ = ["Rise", "Rises"]
