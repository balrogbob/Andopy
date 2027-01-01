"""Docks that bring ships in themselves, for procibattle.skirmish: once a ship that's expected is through the field over
a hangar's mouth, the dock has the helm. It carries her to her pad and stops, turns her at a steady rate to face the way
out, and lowers her; and when she leaves it lifts her, and sends her out through the field. Ships too big for a hangar
are brought round to an arm, turned, and laid alongside.

    scene.berth = 1                          # whose pad it is, where there are several of you
    scene.leave(led=True)                    # the dock takes her out (without: she's put behind the field, and flies)
    scene.tow                                # a Tow while the dock has her, or None: .share (0 to 1), .out, .stage

Events: ("tow", place id, out) as it takes her, then ("docked", id) as ever, or ("cast", id) when she's yours again.
Standard library only."""
import math
from dataclasses import dataclass

from . import deepspace as ds
from .deepspace import add, mul, size, sub, unit

ZERO = 0.0, 0.0, 0.0

LOWER = 2.6, 30.0                                        # m/s: how quickly ships are set down; the big ones, sideways
SPEED = 9.0, 90.0                                        # m/s: in a hangar; round a station
TURN = 0.6, 0.22                                         # radians a second
RAMP = 0.5                                               # seconds: how long the turn takes to start, and to stop
LEAST, MOST = 3.0, 30.0                                  # seconds for the way in
AWAY = 30.0                                              # m/s: how fast they're sent out


@dataclass
class Tow:
    """What a dock's doing with a ship, all of it in the station's own axes."""
    place: str
    out: bool
    at: tuple                                            # where she was (going out: where she's going), and how fast
    vel: tuple
    q: tuple                                             # how she was turned
    hover: tuple                                         # where she's turned, and where she stands
    down: tuple
    times: tuple                                         # seconds: in, the turn and down; or up and out
    big: bool = False
    side: float = 1.0                                    # which way round her nose goes
    t: float = 0.0
    last: tuple = None                                   # where it put her

    @property
    def share(self):
        return min(1.0, self.t / sum(self.times))

    @property
    def stage(self):
        """"in", "turn" and "down", or "up" and "out"."""
        t = self.t
        for name, long in zip(("up", "out") if self.out else ("in", "turn", "down"), self.times):
            if t < long:
                return name
            t -= long
        return name


def smooth(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def steady(t, long):
    """A share of a turn, as a machine makes it: the same rate all the way, but for a moment at each end."""
    t, r = max(0.0, min(long, t)), min(RAMP, long / 2)
    top = 1.0 / max(1e-6, long - r)
    if t < r:
        return top * t * t / (2 * r)
    if t > long - r:
        return 1.0 - top * (long - t)**2 / (2 * r)
    return top * (t - r / 2)


def _curve(a, va, b, vb, k, long):
    """From a to b, leaving and getting there at those speeds: a share of the way (long: how many seconds it all is)."""
    k2, k3 = k * k, k * k * k
    p, q, r, s = 2 * k3 - 3 * k2 + 1, k3 - 2 * k2 + k, 3 * k2 - 2 * k3, k3 - k2
    return tuple(p * x + q * long * v + r * y + s * long * w for x, v, y, w in zip(a, va, b, vb))


def _between(a, b, k):
    """Part of the way from one turn to another."""
    d = sum(x * y for x, y in zip(a, b))
    b = b if d >= 0 else tuple(-v for v in b)
    d = min(1.0, abs(d))
    o = math.acos(d)
    if o < 1e-4:
        return b
    u, v = math.sin((1 - k) * o) / math.sin(o), math.sin(k * o) / math.sin(o)
    return ds.qunit(tuple(u * x + v * y for x, y in zip(a, b)))


def _heading(q):
    """Which way a nose points, round the station's own up: 0 is straight out."""
    x, _, z = ds.qturn(q, (0.0, 0.0, 1.0))
    return math.atan2(x, z)


def _round(a, b, k):
    """Part of the way from one direction to another, over the top of a ball (never through its middle)."""
    o = math.acos(max(-1.0, min(1.0, ds.dot(a, b))))
    if o < 1e-4:
        return b
    if o > math.pi - 1e-3:
        b = unit(add(b, (b[1], b[2], b[0]), 0.01))
        o = math.acos(max(-1.0, min(1.0, ds.dot(a, b))))
    return unit(add(mul(a, math.sin((1 - k) * o)), b, math.sin(k * o)))


class Docks:
    """The part of a Scene that has to do with it."""
    tow, berth = None, 0

    def pad(self, p, seat=None):
        """Where a ship of yours stands in a hangar, in the station's axes, and how wide the pad is."""
        pads = self.shape_of(p)["pads"]
        return pads[(self.berth if seat is None else seat) % len(pads)]

    def quay(self, p, seat=None, long=None):
        """Where one that's too big for it lies."""
        seat = self.berth if seat is None else seat
        shape, long = self.shape_of(p), long or self.ship.spec["long"]
        if shape["bay"] is None:                         # (there's only the arm, and they lie close to it)
            x, y, z = shape["at"]
            return (x + (1, -1)[seat % 2] * (shape["arms"] + long * (0.25 + seat // 2) + 6.0), y, z)
        return ((1, -1)[seat % 2] * (shape["arms"] + long * (0.3 + seat // 2) + 60.0), 0.0, shape["mouth"] * 0.4)

    def berth_at(self, p):
        """(where your ship's turned, and where she stands then)."""
        s, shape = self.ship, self.shape_of(p)
        long = s.spec["long"]
        if shape["bay"] is None:                         # (she comes down to it from higher up, and further off)
            x, y, z = self.quay(p)
            return (x + math.copysign(long * 0.35 + 20.0, x), y + long * 0.3 + 20.0, z), (x, y, z)
        if s.spec["size"] not in "SM":
            at = self.quay(p)                            # (well clear, or her tail would sweep the station)
            return (math.copysign(max(abs(at[0]) + 120.0, shape["arms"] + long * 0.6 + 80.0), at[0]), at[1], at[2]), at
        x, y, z, _ = self.pad(p)
        tall = getattr(s, "tall", long * 0.13 + 0.8)
        w, h, deep = shape["bay"]
        room, mid = max(0.0, w / 2 - long * 0.5 - 3.0), shape["mouth"] - deep / 2
        deeper = max(0.0, deep / 2 - long * 0.5 - 3.0)
        return (max(-room, min(room, x)), min(h / 2 - tall * 1.2, y + tall + max(3.0, h * 0.1)),
                max(mid - deeper, min(mid + deeper, z))), (x, y + tall, z)

    def _lowering(self, hover, down, big):
        """Seconds to set her down, or lift her."""
        return max(6.0 if big else 1.6, (size(sub(hover, down)) * 1.5) / LOWER[big])

    def reel_in(self, p):
        """The dock has her from here on."""
        s, t = self.ship, self.turned(p)
        at, vel = self.inside(p), ds.qback(t, s.vel)
        q = ds.qunit(ds.qmul((t[0], -t[1], -t[2], -t[3]), s.q))
        hover, down = self.berth_at(p)
        big = self.alongside(p)
        far = size(sub(hover, at))
        if big:
            far = max(far, math.acos(max(-1.0, min(1.0, ds.dot(unit(at), unit(hover))))) * size(at))
        long = min(MOST, max(LEAST, far / SPEED[big]))
        vel = mul(vel, min(1.0, 2.6 * far / long / max(1e-6, size(vel))))        # (or she'd go too far, and come back)
        yaw = abs(_heading(q))
        self.tow = Tow(p.id, False, at, vel, q, hover, down,
                       (long, yaw / TURN[big] + RAMP if yaw > 0.02 else 0.1, self._lowering(hover, down, big)), big,
                       1.0 if hover[0] < 0 else -1.0)
        self.auto, s.stride, self.target = None, 0.0, None
        self.events.append(("tow", p.id, False))

    def send_out(self, p):
        """Off her pad, and away."""
        s = self.ship
        hover, down = self.berth_at(p)
        big = self.alongside(p)
        field, long = self.shape_of(p)["mouth"], s.spec["long"]
        end = (hover[0], max(0.0, hover[1]), field + long) if big else \
            (hover[0] * 0.35, hover[1] * 0.4, field + long * 0.55 + 14.0)
        away = AWAY * (1.5 if big else 1.0)
        self.tow = Tow(p.id, True, end, (0.0, 0.0, away), (1.0, 0.0, 0.0, 0.0), hover, down,
                       (self._lowering(hover, down, big), min(MOST, size(sub(end, hover)) / (away * 0.55))), big)
        self._towed(p, 0.0)
        self.events.append(("tow", p.id, True))

    def _tow_step(self, dt):
        """A while of it."""
        w, p = self.tow, self.u.places.get(self.tow.place)
        if p is None or not p.dock or self.suited or self.podded or \
                w.last and size(sub(self.inside(p), w.last)) > 50.0:     # (it's gone, you've got out, or she has)
            self.tow = None
            return
        w.t += dt
        self._towed(p, dt)
        if w.share < 1.0:
            return
        self.tow = None
        if w.out:
            self.ship.vel = ds.qturn(self.turned(p), w.vel)
            self.events.append(("cast", p.id))
        else:
            self._arrive(p)

    def _towed(self, p, dt):
        w, s, t = self.tow, self.ship, self.turned(p)
        at, q = self._where(w)
        was = self.inside(p)
        w.last = at
        s.at, s.q = self.spot(p, at), ds.qunit(ds.qmul(t, q))
        s.vel = ds.qturn(t, mul(sub(at, was), 1.0 / dt)) if dt > 0 else ZERO
        s.spin, s.stride = ZERO, 0.0
        s.sense()

    @staticmethod
    def _where(w):
        """Where she is, and how she's turned."""
        here = (1.0, 0.0, 0.0, 0.0)

        def lowered(k):                                  # over her pad first, if she was turned beside it
            over = (w.down[0], w.hover[1], w.down[2])
            if w.big or size(sub(over, w.hover)) < 0.3:
                return add(w.hover, sub(w.down, w.hover), smooth(k))
            return add(w.hover, sub(over, w.hover), smooth(k * 2)) if k < 0.5 else \
                add(over, sub(w.down, over), smooth(k * 2 - 1))

        if w.out:
            one, two = w.times
            if w.t < one:
                return lowered(1.0 - w.t / one), here
            return _curve(w.hover, ZERO, w.at, w.vel, min(1.0, (w.t - one) / two), two), here
        one, two, three = w.times
        yaw = _heading(w.q)
        if abs(yaw) > 2.0 and yaw * w.side < 0:          # (her nose goes round by the middle of the hangar)
            yaw += 2 * math.pi * w.side
        if w.t >= one + two:
            return lowered((w.t - one - two) / three), here
        if w.t >= one:
            return w.hover, ds.qabout((0.0, 1.0, 0.0), yaw * (1.0 - steady(w.t - one, two)))
        k = w.t / one
        q = _between(w.q, ds.qabout((0.0, 1.0, 0.0), yaw), smooth(k * 1.5))      # (level, and no more than that yet)
        if not w.big:
            return _curve(w.at, w.vel, w.hover, ZERO, k, one), q
        a, b = size(w.at), size(w.hover)                 # round the station, well out, and then closer
        at = mul(_round(unit(w.at), unit(w.hover), smooth(k / 0.85)), a + (b - a) * smooth((k - 0.35) / 0.65))
        return add(at, w.vel, one * k * (1 - k)**3), q


__all__ = ["Docks", "Tow"]
