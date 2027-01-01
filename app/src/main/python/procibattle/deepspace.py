"""Flying in space, and a space whose planets are small on the map and the right size underfoot (standard library only).

A ship here has mass and thrusters and keeps the speed it has: six degrees of freedom, no friction, and planets that
pull. Flight assist, on unless it's switched off, is a computer working the same thrusters to give the speed that's
asked for. The stride drive is for the long way between worlds: it carries a ship along without changing its momentum,
the slower the nearer it is to anything big.

The scale. Real planets are hopelessly far apart, so on a system's map ("chart") a world is a ball a dozen times too
small, and the way between worlds is short. But whoever comes down to it must find a planet of 6 000 km. So a Body has
two radii, the chart's (`small`) and the true one (`true`), and grows from one to the other as you come closer: its
radius for somebody at height h is radius(h). What is seen of a ball depends only on the height over its radius, so the
trick lives in one smooth function, seen(h): the height at which the true planet would look just so. Near the ground
seen(h) is h. Far off it's h times true / small. Between the two (Body.lo to Body.hi, some four powers of ten) it goes
over so gently that a planet never looms more than half as quickly again as a ball that stays as it is, and never jumps.

    from procibattle import deepspace as ds
    home = ds.Body("Tessaly", at=(0, 0, 0), true=6.3e6, gravity=9.8, air=9000.0)
    sp = ds.Space([home, ds.Body("Oon", at=(9e7, 0, 2e7), true=1.8e6, gravity=1.6)])
    ship = ds.Ship("courier", sp, at=home.above((0, 1, 0), 400e3))
    ship.step(1 / 30, thrust=(0, 0, 1), turn=(0.2, 0, 0))     # ahead, nose up; or stride=True, boost=True
    ship.at, ship.vel, ship.q, ship.height, ship.body
    sp.look(ship.at, other.at)             # where another thing is from here (metres, the chart's axes)
    home.sight(ship.at)                    # to draw the planet: true-size eye, and the scale to draw it at
    pilot = ds.Pilot(ship)                 # the computer's hands: pilot.fly_to(at), pilot.hold(), pilot.aim(at)

Positions are the chart's: metres, float, +Y up. A thing at height h over a Body is at its middle plus the way up times
(small + h), so heights are always true metres. Sideways is not: Space.move() turns true metres into the chart's and
Space.look() turns them back, so that ships fly beside each other as they would anywhere. (All that growing has to go
somewhere: two ships that dive side by side from 2 000 km up, each looking straight ahead, are drawn slowly apart, as
if the planet under them swelled. A pilot who keeps beside another never knows.) Things that stand on the ground are
best kept in the planet's own frame, and drawn with it. Ships' axes: +X right, +Y up, +Z ahead.
"""
import math

# ------------------------------------------------------------------------------------------------- vectors


def add(a, b, k=1.0):
    return a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k


def sub(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def mul(a, k):
    return a[0] * k, a[1] * k, a[2] * k


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def size(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def unit(a, other=(0.0, 1.0, 0.0)):
    n = size(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else other


def qmul(a, b):
    """Quaternions are (w, x, y, z); qmul(a, b) turns by b first."""
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw)


def qturn(q, v):
    """v, in a ship's axes, in the world's."""
    w, x, y, z = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return (v[0] + w * tx + y * tz - z * ty, v[1] + w * ty + z * tx - x * tz, v[2] + w * tz + x * ty - y * tx)


def qback(q, v):
    """v, in the world's axes, in a ship's."""
    return qturn((q[0], -q[1], -q[2], -q[3]), v)


def qabout(axis, angle):
    s = math.sin(angle / 2)
    return math.cos(angle / 2), axis[0] * s, axis[1] * s, axis[2] * s


def qunit(q):
    n = math.sqrt(sum(c * c for c in q)) or 1.0
    return tuple(c / n for c in q)


def facing(ahead, up=(0.0, 1.0, 0.0)):
    """The way a ship is turned that looks `ahead`, with its top as near to `up` as can be."""
    z = unit(ahead, (0.0, 0.0, 1.0))
    x = cross(up, z)
    if size(x) < 1e-6:
        x = cross((0.0, 0.0, 1.0) if abs(z[2]) < 0.9 else (1.0, 0.0, 0.0), z)
    x = unit(x)
    y = cross(z, x)
    t = x[0] + y[1] + z[2]
    if t > 0:
        s = 2 * math.sqrt(t + 1.0)
        q = s / 4, (y[2] - z[1]) / s, (z[0] - x[2]) / s, (x[1] - y[0]) / s
    elif x[0] > y[1] and x[0] > z[2]:
        s = 2 * math.sqrt(1 + x[0] - y[1] - z[2])
        q = (y[2] - z[1]) / s, s / 4, (y[0] + x[1]) / s, (z[0] + x[2]) / s
    elif y[1] > z[2]:
        s = 2 * math.sqrt(1 + y[1] - x[0] - z[2])
        q = (z[0] - x[2]) / s, (y[0] + x[1]) / s, s / 4, (z[1] + y[2]) / s
    else:
        s = 2 * math.sqrt(1 + z[2] - x[0] - y[1])
        q = (x[1] - y[0]) / s, (z[0] + x[2]) / s, (z[1] + y[2]) / s, s / 4
    return qunit(q)


# ------------------------------------------------------------------------------------------------- worlds

HOUR, DAY = 150.0, 3600.0  # seconds: an hour and a day of a ship's clock, wherever she is
SHRINK = 12.0  # how many times too small a planet is on the chart
LO, HI = 18000.0, 3.4e7  # under LO a planet has its true size, over HI the chart's
STATIONS = 9.0e5  # no station's lower than this over a planet (m)


class Body:
    """A planet, a moon or a star (see the module doc). gravity: at the ground (m/s2). air: the height over which its
    air thins to a third (0: none). day: seconds for a turn about `axis` (0: it doesn't turn): whatever is near the
    ground is carried round with it, and nothing is higher up than `hi` a tenth."""

    def __init__(self, name, at=(0.0, 0.0, 0.0), true=6.0e6, small=None, gravity=9.8, air=0.0, day=0.0,
                 axis=(0.0, 1.0, 0.0), star=False, lo=LO, hi=HI, **more):
        self.name, self.at, self.true = name, tuple(map(float, at)), float(true)
        self.small = float(small or true / SHRINK)
        self.gravity, self.air, self.day, self.axis = gravity, air, day, unit(axis)
        self.star, self.lo, self.hi, self.turned = star, lo, hi, 0.0
        self.more = more
        self._grow = math.log(self.true / self.small)
        self._span = math.log(hi / lo)

    def _limit(self, hi):
        self.hi = max(self.lo * 20.0, hi)
        self._span = math.log(self.hi / self.lo)

    def seen(self, h):
        """How high somebody at height h would have to be over the true planet for it to look as it does."""
        if h <= self.lo:
            return h
        u = min(1.0, math.log(h / self.lo) / self._span)
        return h * math.exp(self._grow * u * u * (3.0 - 2.0 * u))

    def unseen(self, f):
        """The height that seen() makes f of."""
        if f <= self.lo:
            return f
        a, b = self.lo, f
        for _ in range(60):
            h = math.sqrt(a * b)
            if self.seen(h) < f:
                a = h
            else:
                b = h
        return math.sqrt(a * b)

    def radius(self, h):
        """The radius it has for somebody at height h."""
        return self.true if h <= self.lo else self.true * h / self.seen(h)

    def up(self, at):
        """(the way up at a place, the height there)."""
        d = sub(at, self.at)
        r = size(d)
        return ((d[0] / r, d[1] / r, d[2] / r) if r > 1e-6 else (0.0, 1.0, 0.0)), r - self.small

    def above(self, way, h=0.0):
        """The place at height h, in a direction from its middle."""
        return add(self.at, unit(way), self.small + h)

    def sight(self, at):
        """How to draw it for an eye at a place: {"middle": where its middle is from there, "scale": draw the true
        planet this many times as big, "eye": where the eye is over the true planet (its own axes, turned with it),
        "seen": how high that is, "angle": half the width it has in the sky (radians)}."""
        n, h = self.up(at)
        f, r = self.seen(h), self.radius(h)
        return {
            "middle": mul(n, -(r + h)), "scale": r / self.true, "seen": f, "eye": mul(self.inside(n), self.true + f),
            "angle": math.asin(min(1.0, self.true / max(self.true, self.true + f)))
        }

    def pull(self, h):
        """Gravity at a height."""
        return self.gravity / (1.0 + max(0.0, self.seen(h)) / self.true)**2

    def thick(self, h):
        """How thick the air is at a height: 1 at the sea, 0 in space."""
        return math.exp(-max(0.0, h) / self.air) if self.air and h < self.air * 12 else 0.0

    # ---- its turning
    def turn(self, dt):
        if self.day:
            self.turned = (self.turned + dt * 2 * math.pi / self.day) % (2 * math.pi)

    def carried(self, h):
        """How much of its turning is shared at a height: 1 near the ground, 0 from a tenth of hi (or from STATIONS, if
        that's lower: they don't go round with it)."""
        if not self.day:
            return 0.0
        a, b = math.log(max(self.lo, self.air * 10)), math.log(min(self.hi / 10, STATIONS))
        u = min(1.0, max(0.0, (math.log(max(h, 1.0)) - a) / max(1e-6, b - a)))
        return 1.0 - u * u * (3.0 - 2.0 * u)

    def inside(self, way):
        """A direction of the chart's axes in the planet's own, which turn with it."""
        return qturn(qabout(self.axis, -self.turned), way) if self.turned else way

    def outside(self, way):
        """And back."""
        return qturn(qabout(self.axis, self.turned), way) if self.turned else way


class Space:
    """The chart: the bodies, and what a metre is at each place."""

    wall = 0.0  # inside a world: how far from the middle its ground is, all round (procibattle.hollow)

    def __init__(self, bodies=()):
        self.bodies, self._asked = list(bodies), (None, None)
        for b in self.bodies:  # none reaches into another's growing
            gaps = [size(sub(b.at, o.at)) - b.small - o.small for o in self.bodies if o is not b]
            if gaps:
                b._limit(min(b.hi, 0.45 * min(gaps)))

    def near(self, at):
        """(the nearest body, the way up, the height), or (None, up, a very long way)."""
        if at is self._asked[0]:  # (your own place is asked for over and over)
            return self._asked[1]
        best, low = None, 1e18
        for b in self.bodies:
            h = math.dist(at, b.at) - b.small
            if h < low:
                best, low = b, h
        got = (best, *best.up(at)) if best is not None else (None, (0.0, 1.0, 0.0), 1e18)
        if type(at) is tuple:
            self._asked = at, got
        return got

    def move(self, at, way):
        """The place `way` (true metres, the chart's axes) from another."""
        far = size(way)
        if not far:
            return at
        done = 0.0
        while done < 1.0:
            b, n, h = self.near(at)
            if b is None or h >= b.hi * 1.5:
                part = min(1.0 - done, max(1e-3, 0.3 * (h - (b.hi if b else 0)) / far)) if b else 1.0 - done
                at = add(at, way, part)
            else:
                part = min(1.0 - done, max(0.002, 0.05 * (abs(h) + 2e4) / far))
                d = mul(way, part)
                rise = dot(d, n)
                k = (b.small + h) / (b.radius(h) + h)
                to = add(add(at, n, rise * (1 - k)), d, k)
                n2, h2 = b.up(to)  # (along a curved ground: the height is what was risen, and its bend)
                r, side = b.radius(h) + h, size(sub(d, mul(n, rise)))
                want = math.sqrt((r + rise)**2 + side * side) - r + h
                at = add(to, n2, want - h2)
            done += part
        return at

    def look(self, at, to):
        """Where a place is from another: true metres, the chart's axes."""
        b, n, h = self.near(at)
        c, m, g = self.near(to)
        if b is None or b is not c or max(h, g) >= b.hi:
            return sub(to, at)
        r = b.radius(max(h, g))
        return sub(mul(m, r + g), mul(n, r + h))

    def blocked(self, at, to, slack=0.0):
        """The body between two places, if there's one."""
        way = sub(to, at)
        far = size(way)
        if far < 1:
            return None
        way = mul(way, 1 / far)
        for b in self.bodies:
            d = sub(b.at, at)
            t = dot(d, way)
            wide = max(slack, 0.45) if b.star and slack else slack  # (a wide berth for a star)
            if 0 < t < far and dot(d, d) - t * t < (b.small * (1 + wide))**2:
                return b
        return None

    def turn(self, dt):
        for b in self.bodies:
            b.turn(dt)


# ------------------------------------------------------------------------------------------------- ships
# How each class flies. mass: tonnes; long: metres; push: m/s2 ahead, back and to the sides (up and down too);
# agile: rad/s2, and turn: the quickest it's let turn (rad/s); fast: what flight assist will ask for (m/s); boost: how
# many times as hard it can push for a while; stride: the quickest the drive takes it (m/s); lands: on the ground.
CLASSES = {
    "interceptor": dict(size="S", mass=14, long=14, push=(62, 40, 34), agile=5.0, turn=2.1, fast=420, boost=2.4,
                        stride=2.6e6, lands=True, hull=260, shield=220),
    "fighter": dict(size="S", mass=22, long=18, push=(50, 34, 28), agile=3.9, turn=1.7, fast=360, boost=2.3,
                    stride=2.4e6, lands=True, hull=420, shield=320),
    "bomber": dict(size="S", mass=46, long=26, push=(34, 22, 19), agile=2.0, turn=1.1, fast=280, boost=2.0,
                   stride=2.0e6, lands=True, hull=900, shield=520),
    "scout": dict(size="S", mass=16, long=16, push=(56, 34, 30), agile=3.6, turn=1.7, fast=460, boost=2.8, stride=4.0e6,
                  lands=True, hull=240, shield=260),
    "shuttle": dict(size="S", mass=30, long=20, push=(30, 24, 22), agile=2.2, turn=1.2, fast=260, boost=1.8,
                    stride=2.0e6, lands=True, hull=380, shield=260),
    "courier": dict(size="M", mass=90, long=34, push=(38, 24, 22), agile=1.7, turn=1.0, fast=320, boost=2.2,
                    stride=3.2e6, lands=True, hull=900, shield=700),
    "corvette": dict(size="M", mass=240, long=48, push=(32, 22, 19), agile=1.3, turn=0.8, fast=280, boost=2.0,
                     stride=2.4e6, lands=True, hull=2400, shield=1800),
    "gunship": dict(size="M", mass=420, long=60, push=(26, 19, 17), agile=1.0, turn=0.65, fast=240, boost=1.8,
                    stride=2.2e6, lands=True, hull=4200, shield=2600),
    "freighter": dict(size="M", mass=900, long=80, push=(18, 14, 14), agile=0.5, turn=0.4, fast=200, boost=1.6,
                      stride=2.2e6, lands=True, hull=3200, shield=1600),
    "miner": dict(size="M", mass=1100, long=74, push=(17, 14, 14), agile=0.5, turn=0.4, fast=190, boost=1.5,
                  stride=2.0e6, lands=True, hull=3600, shield=1400),
    "frigate": dict(size="L", mass=9e3, long=170, push=(14, 9, 8), agile=0.28, turn=0.26, fast=200, boost=1.6,
                    stride=2.2e6, lands=False, hull=16000, shield=9000),
    "destroyer": dict(size="L", mass=4e4, long=320, push=(10, 6, 5), agile=0.14, turn=0.16, fast=170, boost=1.5,
                      stride=2.0e6, lands=False, hull=52000, shield=26000),
    "hauler": dict(size="L", mass=1.2e5, long=420, push=(6, 4, 4), agile=0.08, turn=0.1, fast=140, boost=1.3,
                   stride=2.0e6, lands=False, hull=30000, shield=9000),
    "cruiser": dict(size="XL", mass=1.6e5, long=620, push=(7, 4, 3.5), agile=0.07, turn=0.1, fast=150, boost=1.4,
                    stride=2.0e6, lands=False, hull=120000, shield=60000),
    "carrier": dict(size="XL", mass=6e5, long=1150, push=(5, 3, 2.6), agile=0.035, turn=0.06, fast=120, boost=1.3,
                    stride=1.8e6, lands=False, hull=210000, shield=110000),
    "constructor": dict(size="XL", mass=3.2e5, long=880, push=(5, 3, 3), agile=0.05, turn=0.08, fast=130, boost=1.3,
                        stride=1.8e6, lands=False, hull=90000, shield=40000),
    "supercarrier": dict(size="XXL", mass=2.4e6, long=2100, push=(3.6, 2.2, 2), agile=0.018, turn=0.035, fast=100,
                         boost=1.2, stride=1.6e6, lands=False, hull=420000, shield=240000),
    "dreadnought": dict(size="XXL", mass=3.1e6, long=2400, push=(3.4, 2, 1.8), agile=0.016, turn=0.032, fast=95,
                        boost=1.2, stride=1.6e6, lands=False, hull=640000, shield=320000),
}


class Rows(dict):
    """A table of classes that has a line for every hull of anybody's own too (procibattle.designing), and for every
    prototype (procibattle.prototypes), and for the ships there's only one of, though it doesn't list them."""

    def __init__(self, rows, make, only=None):
        super().__init__(rows)
        self._make, self.only = make, only or {}

    def __missing__(self, kind):
        if kind in self.only:
            return self.only[kind]
        if isinstance(kind, str) and ("~" in kind or "!" in kind):
            return self._make(kind)
        raise KeyError(kind)

    def get(self, kind, other=None):
        try:
            return self[kind]
        except KeyError:
            return other

    def __contains__(self, kind):
        return super().__contains__(kind) or kind in self.only or isinstance(kind, str) and (
            "~" in kind or "!" in kind) and self.get(kind) is not None


def _own(kind):
    from . import designing, prototypes
    return (prototypes if "!" in kind else designing).spec(kind)


# ships there's only one of: nobody builds them, and they've no prototypes (the Marauder: procibattle.storming)
UNIQUE = {
    "marauder": dict(size="M", mass=330, long=56, push=(30, 21, 18), agile=1.15, turn=0.75, fast=270, boost=2.0,
                     stride=2.6e6, lands=True, hull=3400, shield=2400),
    # mechs as long as ships, from their feet up, and what carries them (procibattle.colossus)
    "colossus": dict(size="L", mass=5.2e4, long=262, push=(24, 20, 18), agile=0.5, turn=0.55, fast=210, boost=1.8,
                     stride=1.0, lands=False, hull=56000, shield=18000),
    "bearer": dict(size="XL", mass=2.2e5, long=640, push=(8, 5, 4.5), agile=0.08, turn=0.11, fast=170, boost=1.5,
                   stride=2.2e6, lands=False, hull=70000, shield=52000),
    "chimera": dict(size="M", mass=6200, long=109, push=(56, 44, 40), agile=1.5, turn=1.0, fast=360, boost=2.3,
                    stride=3.2e6, lands=True, hull=48000, shield=36000),
    # and a car (procibattle.spacecar)
    "spacecar": dict(size="S", mass=2.6, long=6.4, push=(60, 42, 38), agile=4.0, turn=2.0, fast=500, boost=2.8,
                     stride=7.0e6, lands=True, hull=1700, shield=3600),
    # those that work for a living, in every size (procibattle.workships)
    "prospector": dict(size="S", mass=62, long=25, push=(30, 24, 21), agile=1.9, turn=1.1, fast=250, boost=1.8,
                       stride=2.1e6, lands=True, hull=620, shield=300),
    "ore barge": dict(size="L", mass=8.0e4, long=300, push=(7, 5, 4.5), agile=0.10, turn=0.12, fast=140, boost=1.3,
                      stride=1.9e6, lands=False, hull=34000, shield=9000),
    "strip miner": dict(size="XL", mass=4.4e5, long=760, push=(4.4, 3, 2.8), agile=0.045, turn=0.07, fast=115,
                        boost=1.2, stride=1.7e6, lands=False, hull=130000, shield=42000),
    "lighter": dict(size="S", mass=55, long=26, push=(28, 22, 20), agile=1.8, turn=1.1, fast=250, boost=1.7,
                    stride=2.2e6, lands=True, hull=480, shield=260),
    "bulk hauler": dict(size="XL", mass=7.0e5, long=980, push=(3.8, 2.6, 2.4), agile=0.03, turn=0.05, fast=110,
                        boost=1.2, stride=1.8e6, lands=False, hull=95000, shield=30000),
    "wrecker": dict(size="S", mass=70, long=27, push=(32, 28, 24), agile=2.0, turn=1.2, fast=250, boost=1.9,
                    stride=2.1e6, lands=True, hull=780, shield=340),
    "salvager": dict(size="M", mass=980, long=82, push=(20, 17, 16), agile=0.65, turn=0.45, fast=210, boost=1.7,
                     stride=2.2e6, lands=True, hull=4200, shield=1900),
    "breaker": dict(size="L", mass=7.0e4, long=340, push=(8, 6, 5.5), agile=0.12, turn=0.14, fast=150, boost=1.4,
                    stride=2.0e6, lands=False, hull=46000, shield=14000),
    "reclaimer": dict(size="XL", mass=4.8e5, long=820, push=(4.8, 3.4, 3.2), agile=0.045, turn=0.07, fast=120,
                      boost=1.3, stride=1.8e6, lands=False, hull=150000, shield=52000),
    "pocket carrier": dict(size="M", mass=640, long=92, push=(27, 20, 18), agile=0.85, turn=0.6, fast=250, boost=1.9,
                           stride=2.6e6, lands=False, hull=3400, shield=3000),
    # the one the grey had to be beaten for (procibattle.prometheus): as big as a frigate, and flies like a corvette
    "prometheus": dict(size="L", mass=1.1e4, long=230, push=(30, 21, 18), agile=1.0, turn=0.62, fast=290, boost=2.0,
                       stride=3.6e6, lands=False, hull=24000, shield=52000),
    # and the grey's two (procibattle.hollow)
    "greyship": dict(size="XL", mass=2.6e5, long=560, push=(11, 7, 6), agile=0.12, turn=0.16, fast=210, boost=1.6,
                     stride=2.8e6, lands=False, hull=76000, shield=64000),
    "greydart": dict(size="S", mass=15, long=13, push=(66, 48, 42), agile=5.2, turn=2.2, fast=440, boost=2.3,
                     stride=2.6e6, lands=False, hull=300, shield=280)
}
CLASSES = Rows(CLASSES, _own, UNIQUE)


def base(kind):
    """The class a kind of ship is, or was drawn from (procibattle.designing, procibattle.prototypes)."""
    return kind.split("~", 1)[0].split("!", 1)[0]


def called(kind):
    """What to call it: its class, or the name its designer gave it."""
    if "!" in kind:
        return "Genome Corp " + base(kind) if kind.endswith("!genome") else base(kind) + " prototype"
    return kind.split("~")[2] if kind.count("~") > 1 else kind


DRONES = {  # what ships carry (procibattle.drones): the same words
    "cargo drone": dict(size="S", mass=1.5, long=5, push=(60, 44, 40), agile=6.0, turn=2.6, fast=330, boost=1.7,
                        stride=2.0e5, lands=False, hull=90, shield=40),
    "combat drone": dict(size="S", mass=1.6, long=6, push=(74, 50, 46), agile=6.5, turn=2.8, fast=430, boost=1.9,
                         stride=2.0e5, lands=False, hull=130, shield=70),
    "freight drone": dict(size="S", mass=9, long=11, push=(36, 28, 24), agile=3.0, turn=1.6, fast=260, boost=1.4,
                          stride=2.0e5, lands=False, hull=180, shield=60),
    "construction drone": dict(size="S", mass=4, long=8, push=(44, 34, 32), agile=4.0, turn=2.0, fast=260, boost=1.4,
                               stride=2.0e5, lands=False, hull=160, shield=60),
    "salvage drone": dict(size="S", mass=6, long=9, push=(40, 32, 30), agile=3.6, turn=1.9, fast=260, boost=1.4,
                          stride=2.0e5, lands=False, hull=240, shield=60)
}


SUIT = dict(size="S", mass=0.2, long=2.2, push=(9, 9, 9), agile=2.4, turn=1.3, fast=70, boost=2.0, stride=1.0,
            lands=False, hull=80, shield=10)  # somebody out in the dark (procibattle.bailing)

POD = dict(size="S", mass=9, long=9, push=(48, 34, 34), agile=4.0, turn=1.8, fast=330, boost=1.8, stride=1.0,
           lands=False, hull=420, shield=260)  # a boarding pod, with you in it (procibattle.storming)

FORTS = {  # stations, when they're fought (procibattle.boarding): how long, their hull, their shield
    k: dict(size=z, mass=1e8, long=long, push=(0, 0, 0), agile=0.01, turn=0.01, fast=1, boost=1.0, stride=1.0,
            lands=False, hull=hull, shield=shield)
    for k, z, long, hull, shield in (("outpost", "L", 260, 26000, 10000), ("refinery", "L", 720, 60000, 22000),
                                     ("factory", "L", 1000, 70000, 25000), ("port", "XL", 900, 110000, 45000),
                                     ("yard", "XL", 1400, 130000, 50000), ("citadel", "XXL", 2200, 320000, 150000),
                                     ("genome", "XL", 600, 160000, 60000),
                                     ("anchorage", "L", 300, 60000, 20000))
}


def spec_of(kind):
    """What a class of ship, a drone, a station or somebody in a suit is like."""
    return CLASSES.get(kind) or DRONES.get(kind) or FORTS.get(kind) or (
        SUIT if kind == "suit" else POD if kind == "boarding pod" else CLASSES[kind])


SPOOL = 3.0  # seconds before the stride drive carries
LEAN = 2.6  # it goes no faster than would take this many seconds to the nearest ground
LOW = 700.0  # nor lower than this over ground that's known (Ship.below)
CLEAR = 6000.0  # and not at all lower than this, nor in air (up to five times its height)
DRAG = 2.6e-4
WATER = ((10000.0, 50.0), (20000.0, 30.0), (math.inf, 15.0))  # under water: down to a depth, no faster than this (m/s)
SPLASH = 50.0  # it goes into water unharmed at this
WRECK = 450.0  # and so much faster than that breaks a sound ship, her shield and all


def sea_pace(deep):
    """How fast a ship can go so far under water (metres)."""
    return next(v for most, v in WATER if deep <= most)


def splash(blow):
    """What share of a ship's shield and hull together it costs to meet water at a speed (m/s)."""
    return (max(0.0, blow - SPLASH) / WRECK)**1.5


class Ship:
    """A ship in flight. at: where (the chart's metres); vel: its momentum over its mass (m/s, the chart's axes); q: how
    it's turned; spin: how fast it turns (rad/s, its own axes); stride: what the drive carries it by (m/s, ahead)."""

    def __init__(self, kind, space, at=(0.0, 0.0, 0.0), vel=(0.0, 0.0, 0.0), ahead=None, up=None, **changes):
        self.kind, self.space, self.at, self.vel = kind, space, tuple(map(float, at)), tuple(map(float, vel))
        self.spec = dict(spec_of(kind), **changes)
        b, n, _ = space.near(self.at)
        self.q = facing(ahead or ((0.0, 0.0, 1.0) if abs(n[2]) < 0.9 else (1.0, 0.0, 0.0)), up or n)
        self.spin = (0.0, 0.0, 0.0)
        self.assist, self.landed, self.stride, self.spool = True, False, 0.0, 0.0
        self.juice = 1.0  # for the boost
        self.push = (0.0, 0.0, 0.0)  # what the thrusters are doing, -1 to 1 (for their flames)
        self.heat = 0.0  # of coming down through air, 0 to 1
        self.held = ""  # why the drive won't carry
        self.below = None  # the height of the ground under it, if the game says: the drive then carries lower down
        self.sea = None  # the height of the water here, if there's any it can go into
        self.sense()

    def sense(self):
        self.body, self.n, self.height = self.space.near(self.at)

    ahead = property(lambda self: qturn(self.q, (0.0, 0.0, 1.0)))
    top = property(lambda self: qturn(self.q, (0.0, 1.0, 0.0)))
    right = property(lambda self: qturn(self.q, (1.0, 0.0, 0.0)))
    speed = property(lambda self: size(self.vel))

    @property
    def deep(self):
        """How far under water it is (metres), or 0."""
        return max(0.0, self.sea - self.height) if self.sea is not None else 0.0

    @property
    def moving(self):
        """Its velocity, the drive's part too."""
        return add(self.vel, self.ahead, self.stride) if self.stride else self.vel

    def floor(self):
        """The height under which the stride drive won't carry."""
        if self.body is None:
            return 0.0
        high = max(CLEAR, self.body.air * 5)
        return min(high, self.below + LOW) if self.below is not None else high

    def limit(self):
        """How fast the stride drive can go here (0: not at all), and why."""
        low = self.floor()
        if self.deep:
            return 0.0, "Under water"
        if self.landed or self.body is not None and self.height < low:
            return 0.0, "Too low"
        if self.below is not None:  # (it slows as the ground comes up, whatever the ground does)
            return min(self.spec["stride"], max(150.0, (self.height - self.below - LOW * 0.6) / LEAN)), ""
        room = self.height - low * 0.9
        if self.space.wall:
            out = dot(self.ahead, unit(self.at))
            room = min(room, self.space.wall - size(self.at)) if out > 0 else room
        return min(self.spec["stride"], max(2000.0, room / LEAN)), ""

    def step(self, dt, thrust=(0.0, 0.0, 0.0), turn=(0.0, 0.0, 0.0), boost=False, stride=False, pace=None, busy=False,
             carry=True):
        """dt seconds go by. thrust: right, up and ahead, -1 to 1: with flight assist what share of its `fast` speed to
        have, without it how hard to push. turn: nose up, right and roll to the right, -1 to 1. pace: (m/s, the chart's
        axes) keep the speed against this instead of standing still (a station, a ship to land on). busy: the
        stride drive's being held down by somebody. carry: False if carry() has turned it with its planet already."""
        s = self.spec
        self.sense()
        b, n, h = self.body, self.n, self.height
        if carry:
            self._carry(b, h, dt)
            n = self.n
        thrust = tuple(max(-1.0, min(1.0, t)) for t in thrust)
        turn = tuple(max(-1.0, min(1.0, t)) for t in turn)
        if self.landed:
            self.vel, self.spin, self.stride, self.push = (0.0, ) * 3, (0.0, ) * 3, 0.0, (0.0, ) * 3
            if thrust[1] <= 0.3:
                return
            self.landed = False
        # ---- turning
        slow = 0.35 if self.stride else 1.0
        want = (-turn[0] * s["turn"] * slow, turn[1] * s["turn"] * slow, -turn[2] * s["turn"] * 1.3 * slow)
        most = s["agile"] * dt
        spin = self.spin
        if self.assist:
            spin = tuple(w + max(-most, min(most, t - w)) for w, t in zip(spin, want))
        else:
            spin = tuple(
                max(-s["turn"] * 1.6, min(s["turn"] * 1.6, w + t / s["turn"] * most)) for w, t in zip(spin, want))
        self.spin = spin
        rate = size(spin)
        if rate > 1e-9:
            self.q = qunit(qmul(self.q, qabout(mul(spin, 1 / rate), rate * dt)))
        # ---- pushing
        ahead, back, side = s["push"]
        g = b.pull(h) if b is not None else 0.0
        thick = b.thick(h) if b is not None else 0.0
        deep = self.deep
        wet = min(1.0, deep / (1.0 + s["long"] * 0.08))  # how much of it is in the water: that holds it up
        g, thick = g * (1.0 - wet), thick * (1.0 - wet)
        most, fast = sea_pace(deep), s["fast"]
        if wet:
            fast = min(fast, most / s["boost"] if boost else most)
        boost = boost and self.juice > 0 and not self.stride
        self.juice = max(0.0, self.juice - dt / 6) if boost else min(1.0, self.juice + dt / 14)
        k = s["boost"] if boost else 1.0
        if self.assist:
            base = pace or (0.0, 0.0, 0.0)
            aim = tuple(t * fast * (k if j == 2 else 1.0) * (1.0 if j == 2 and t > 0 else 0.6)
                        for j, t in enumerate(thrust))
            short = sub(add(base, qturn(self.q, aim)), self.vel)
            need = qback(self.q, add(mul(short, 1 / max(dt, 0.12)), n, g))
        else:
            need = thrust[0] * side, thrust[1] * side, thrust[2] * (ahead if thrust[2] > 0 else back)
            need = mul(need, k)
        lift = max(side, g * 1.4 if s["lands"] else side)  # (what lands can always hold itself up)
        cap = ((side, side), (side, lift), (back, ahead * k))
        got = tuple(
            max(-c[0] * (k if j < 2 else 1.0), min(c[1] * (k if j < 2 else 1.0), a))
            for j, (a, c) in enumerate(zip(need, cap)))
        self.push = tuple(a / (c[1] if a > 0 else c[0]) for a, c in zip(got, cap))
        v = add(add(self.vel, qturn(self.q, got), dt), n, -g * dt)
        # ---- air
        speed = size(v)
        if thick > 1e-6 and speed:
            v = mul(v, 1 / (1 + DRAG * thick * speed * dt))
            self.heat += (min(1.0, math.sqrt(thick) * (speed / 1800.0)**3) - self.heat) * min(1.0, dt * 1.5)
        else:
            self.heat = max(0.0, self.heat - dt * 0.5)
        if wet and speed > 0:  # (water stops what's too fast for it, soon)
            to = most + (speed - most) * math.exp(-2.4 * wet * dt) if speed > most else speed
            v = mul(v, to / speed * (1.0 if self.assist else math.exp(-0.12 * wet * dt)))
        self.vel = v
        # ---- the stride drive
        top, self.held = self.limit()
        if busy and top:
            top, self.held = 0.0, "Held down"
        if stride and top:
            self.spool = min(1.0, self.spool + dt / SPOOL)
            if self.spool >= 1.0:
                self.stride = min(top, self.stride + (self.stride * 1.1 + 1500.0) * dt)
        else:
            self.spool = max(0.0, self.spool - dt)
            self.stride = min(top, self.stride * math.exp(-3.0 * dt))
            if self.stride < 60:
                self.stride = 0.0
        self.at = self.space.move(self.at, mul(self.moving, dt))
        self.sense()

    def carry(self, dt):
        """Turn with the planet, as step() does: for a game that turns planets first, then lets everybody look about."""
        self.sense()
        self._carry(self.body, self.height, dt)

    def _carry(self, b, h, dt):
        """Near the ground everything goes round with the planet."""
        k = b.carried(h) if b is not None else 0.0
        if k:
            q = qabout(b.axis, 2 * math.pi / b.day * dt * k)
            self.at = add(b.at, qturn(q, sub(self.at, b.at)))
            self.vel, self.q = qturn(q, self.vel), qunit(qmul(q, self.q))
            self.n = qturn(q, self.n)

    def touch(self, ground, normal=None, tall=2.0):
        """The ground (or a deck) under it, at a height: "" in the air, "landed", or "hit" with self.blow, how hard
        (m/s). tall: from its middle down to its feet."""
        low = self.height - tall - ground
        if low > 0 or self.landed:
            return ""
        up = normal or self.n
        down = -dot(self.vel, up)
        self.at = add(self.at, self.n, -low)
        self.sense()
        if down < 0:
            return ""
        flat = dot(self.top, up)
        along = add(self.vel, up, down)
        if down < 9.0 and size(along) < 14.0 and flat > 0.8 and self.spec["lands"]:
            self.landed, self.vel, self.spin = True, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            self.q = facing(add(self.ahead, up, -dot(self.ahead, up)), up)
            return "landed"
        self.blow = down + 0.3 * size(along)
        self.vel = add(mul(along, 0.7), up, down * 0.25)
        return "hit"

    def to_dict(self):
        return {
            "kind": self.kind, "at": list(self.at), "vel": list(self.vel), "q": list(self.q), "spin": list(self.spin),
            "assist": self.assist, "landed": self.landed, "juice": self.juice, "stride": self.stride,
            "spool": self.spool
        }

    @classmethod
    def from_dict(cls, d, space, **changes):
        s = cls(d["kind"], space, d["at"], d["vel"], **changes)
        s.q, s.spin = tuple(d["q"]), tuple(d["spin"])
        s.assist, s.landed, s.juice = d["assist"], d["landed"], d["juice"]
        s.stride, s.spool = d["stride"], d["spool"]
        return s


class Pilot:
    """The computer at a ship's controls: each of these gives what Ship.step wants (a dict of its words)."""

    def __init__(self, ship):
        self.ship = ship

    def aim(self, way, up=None):
        """Turn to look along a direction (the chart's axes)."""
        s = self.ship
        x, y, z = qback(s.q, unit(way, s.ahead))
        yaw, pitch = math.atan2(x, z), math.atan2(y, math.hypot(x, z))
        top = qback(s.q, up or s.top)
        roll = math.atan2(top[0], top[1]) if up and z > 0.3 and size(top) else 0.0
        out = []
        for angle, w, limit in ((pitch, -s.spin[0], 1.0), (yaw, s.spin[1], 1.0), (roll, -s.spin[2], 1.3)):
            best = math.sqrt(2 * s.spec["agile"] * 0.7 * abs(angle))  # as fast as can still be stopped
            rate = min(s.spec["turn"] * limit, best, abs(angle) * 4.0)
            out.append(math.copysign(rate / (s.spec["turn"] * limit), angle))
        return tuple(out)

    def go(self, vel, turn=(0.0, 0.0, 0.0), **more):
        """Have a velocity (the chart's axes)."""
        s = self.ship
        v = qback(s.q, vel)
        f = s.spec["fast"]
        t = (v[0] / (0.6 * f), v[1] / (0.6 * f), v[2] / (f if v[2] > 0 else 0.6 * f))
        most = max(1.0, *map(abs, t))
        return dict(thrust=tuple(c / most for c in t), turn=turn, **more)

    def hold(self, up=None):
        return self.go((0.0, 0.0, 0.0), self.aim(self.ship.ahead, up) if up else (0.0, 0.0, 0.0))

    def fly_to(self, at, near=50.0, pace=(0.0, 0.0, 0.0), fast=None, up=None):
        """Go to a place and stop `near` metres off it, by the stride drive if it's far, and round what's in the way.
        self.left is how far it still is."""
        s = self.ship
        s.sense()
        way = s.space.look(s.at, at)
        far = self.left = size(way)
        way = unit(way, s.ahead)
        b = s.space.blocked(s.at, at, 0.02)
        if b is not None and size(sub(at, b.at)) > b.small * 1.02:  # over the shoulder of a planet
            out = sub(s.at, b.at)
            side = unit(sub(way, mul(unit(out), dot(way, unit(out)))), s.right)
            high = b.small * 1.5
            way = unit(add(side, unit(out), max(-0.3, min(3.0, 3.0 * (high - size(out) + b.small) / high))))
            far = max(far, 1e6)
        elif s.body is not None and s.height < s.body.small * 3:
            m, g = s.body.up(at)
            angle = math.acos(max(-1.0, min(1.0, dot(m, s.n))))
            if angle > 0.03 and g < s.body.small * 3:  # to somewhere else on the same planet: over the bend of it
                gone = (s.body.radius(s.height) + s.height) * angle
                over = max(g, s.floor() * 1.3, min(s.body.small * 1.5, gone * 0.4))
                side = unit(sub(m, mul(s.n, dot(m, s.n))), s.right)
                rise = 2.5 * (over - s.height) / gone
                way = unit(add(side, s.n, max(-3.0, min(3.0, rise))))
        if s.body is not None and s.height < s.body.hi and s.space.near(at)[0] is not s.body:
            # (a line on the chart isn't one here: sideways, the planet's bigger than it's drawn there)
            wide = (s.body.radius(s.height) + s.height) / (s.body.small + s.height)
            rise = dot(way, s.n)
            way = unit(add(mul(s.n, rise), sub(way, mul(s.n, rise)), wide))
        lined = dot(s.ahead, way)
        top, _ = s.limit()
        run = far / LEAN
        least = 8000.0 if s.below is None else 500.0
        if far > least + near and top and (s.stride or far > least * 2.5):
            on = lined > 0.995 and s.stride < run or s.stride and s.stride < run * 0.9
            return self.go(mul(way, s.spec["fast"] * 0.5), self.aim(way, up), stride=bool(on))
        d = max(0.0, far - near)
        brake = min(s.spec["push"][1], s.spec["push"][2]) * 0.6
        speed = min(fast or s.spec["fast"], math.sqrt(2 * brake * d))
        if s.body is not None and s.height < 3000 and dot(way, s.n) < -0.2:
            speed = min(speed, 20 + s.height * 0.15)
        turn = self.aim(way, up) if far > max(300.0, near * 2) else self.aim(s.ahead, up)
        return self.go(add(pace, way, speed), turn)

    def set_down(self, at, ground, tall=2.0):
        """Come down on a place of the ground (its height given), level."""
        s = self.ship
        way = s.space.look(s.at, at)
        flat = sub(way, mul(s.n, dot(way, s.n)))
        off = size(flat)
        if s.below is not None and off < 40:
            ground = s.below
        high = s.height - ground - tall
        self.left = math.hypot(off, high)
        v = mul(unit(flat, (0.0, 0.0, 0.0)), min(s.spec["fast"] * 0.6, off * 0.35)) if off > 0.3 else (0.0, 0.0, 0.0)
        soft = max(2.0, s.spec["push"][2] - s.body.pull(s.height)) * 0.4  # (what it can surely brake by)
        fall = min(s.spec["fast"] * 0.6, math.sqrt(2 * soft * max(0.0, high - 6)) + 2.5, max(1.5, 2.5 + high * 0.5))
        sink = fall if off < 12 + high * 0.5 else (fall * 0.6 if high > 150 else -4.0)
        look = flat if off > 120 else sub(s.ahead, mul(s.n, dot(s.ahead, s.n)))
        return self.go(add(v, s.n, -sink), self.aim(unit(look, s.ahead), s.n))
