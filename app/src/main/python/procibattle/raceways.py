"""Racing in a space game: tubes of forcefield flown through asteroids and past stars, antigrav pipes and car circuits
on planets. No weapons: everybody has the same machine, in one of sixteen paint jobs.

    c = raceways.Course("reef", seed=4)          # "reef" and "flare" (tubes in space), "pipe" (on a planet)
    c = raceways.Course("circuit", 4, high)      # cars, on a road built over the ground: high(x, z) is its height there
    h = raceways.Heat(c, league=0, paint=5, name="You")
    h.step(1 / 60, steer=0.2, lift=0.0, throttle=1.0, brake=0.0, boost=False, hop=False)
    h.take()                                     # ("go",), ("lap", racer, n, time), ("finish", racer, place), ("ring",
                                                 #   racer), ("wall", racer, speed), ("block", racer),
                                                 #   ("bump", racer, speed)
    h.me.place, h.me.laps, h.me.speed, h.me.energy; h.standings(); h.over
    h.pose(racer)                                # (where, ahead, up) in the course's own metres

A tube is flown in: steer and lift turn the ship, which slides before it follows, and the forcefield costs speed. A pipe
is driven on, all the way round the inside of it: there are blocks to go round, and hop crosses to the other side. Rings
(tubes) and strips (pipes) fill the boost, and so does following close behind somebody. steer is to the right.

For a universe.Universe, Racing says where races are, who's let into which, and what they pay:

    u.raceways(place)                            # [{"id", "kind", "seed", "name"}]: what's raced from there
    u.race_league(i)                             # "" if you may enter that league, or why not
    u.race_entry(way, league)                    # pays the fee: whether you could
    u.race_done(way, league, place, best)        # what it paid

Coordinates: metres, y up; sideways is positive to the LEFT of the way round, as racetrack's.
"""
import math
import random

import numpy as np

from . import racetrack as RT

KINDS = {  # radius of the tube, how long (m), the tightest bend, most climb, top speed (m/s)
    "reef": dict(r=26.0, long=(9000, 13000), bend=190.0, climb=0.34, top=235.0),
    "flare": dict(r=28.0, long=(11000, 15000), bend=230.0, climb=0.40, top=250.0),
    "pipe": dict(r=15.0, long=(5200, 7600), bend=120.0, climb=0.16, top=165.0),
    "circuit": dict(r=0.0, long=(0, 0), bend=0.0, climb=0.08, top=88.0)
}
TITLES = {"reef": "Asteroid tube", "flare": "Star tube", "pipe": "Antigrav pipe", "circuit": "Car circuit"}
LEAGUES = (  # name, fee, prizes for the first three, how good they are
    ("Open", 500, (5000, 2500, 1200), (0.62, 0.80)), ("Masters", 2500, (24000, 11000, 5000), (0.76, 0.91)),
    ("Grand Prix", 12000, (120000, 50000, 22000), (0.87, 0.985)))
PAINTS = 16
FIELD = 16  # machines on the grid (cars: 12)
STEP = 4.0  # metres between a tube's samples
LIGHTS = 4.0  # seconds before the off
WIDE = 2.1  # half as wide as a race ship is, about
NAMES = ("Ashe", "Brannic", "Corvane", "Dellimer", "Ekko", "Farrowby", "Gallisand", "Hespera", "Imre", "Joskin",
         "Kestry", "Lorne", "Maddox", "Nivelle", "Oskarine", "Prudhoe", "Quillon", "Rasmere", "Sable", "Tamsin",
         "Ulverton", "Vesper", "Wrenfield", "Xanthe", "Yarrowick", "Zeller")
FIRST = ("Ada", "Bo", "Cato", "Dex", "Ines", "Juno", "Kit", "Lux", "Milo", "Nell", "Ozan", "Pia", "Remy", "Saga", "Teo",
         "Uma", "Vik", "Wyn", "Yara", "Zed")
WORDS = {"reef": ("Gravel Run", "The Needle's Eyes", "Breaker Loop", "Tumblestone", "Hollow Shoals", "The Grinder"),
         "flare": ("Corona Mile", "Candle Run", "The Long Noon", "Moth Loop", "Daystar Ring", "Singewing"),
         "pipe": ("The Spool", "Ribbon Bowl", "Whirl Street", "Left-Hand Thread", "Coilway", "Looking-Glass"),
         "circuit": ("Dustline Raceway", "Hillfoot Circuit", "Foundry Bends", "Saltpan Ring", "Three Barns",
                     "Ninefold")}


# --------------------------------------------------------------------------- the shape of a course
def _round(v, times, loop=True):
    for _ in range(times):
        v = (np.roll(v, 1, 0) + 2 * v + np.roll(v, -1, 0)) / 4
    return v


def _even(p, step):
    """A closed line's points again, the same distance apart."""
    q = np.concatenate([p, p[:1]])
    d = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    n = max(16, int(round(d[-1] / step)))
    s = np.arange(n) * d[-1] / n
    return np.stack([np.interp(s, d, q[:, k]) for k in range(q.shape[1])], 1), d[-1]


def _loop(rng, long, bend, climb):
    """A closed line in space that nowhere bends tighter than `bend`, or None."""
    n = rng.randint(8, 12)
    a = [2 * math.pi * (k + rng.uniform(-0.28, 0.28)) / n for k in range(n)]
    r = [rng.uniform(0.62, 1.0) if rng.random() < 0.7 else rng.uniform(0.30, 0.5) for _ in range(n)]
    tall = [rng.uniform(-1, 1) for _ in range(n)]
    p = np.array([(q * math.cos(b) * 1.3, 0.0, q * math.sin(b)) for q, b in zip(r, a)])
    for _ in range(4):  # (its corners cut off, again and again)
        w = np.roll(p, -1, 0)
        p = np.stack([0.75 * p + 0.25 * w, 0.25 * p + 0.75 * w], 1).reshape(-1, 3)
    p, d = _even(p, 1.0 / 60)
    p *= long / d
    p, d = _even(p, STEP)
    p = _round(p, 160)
    m = len(p)
    y = np.interp(np.arange(m) * n / m, np.arange(n + 1), tall + tall[:1])
    y = _round(y, 2200)
    y -= y.mean()
    slope = np.abs(np.diff(y)).max() / STEP
    p[:, 1] = y * climb / max(slope, 1e-9)
    p, d = _even(p, STEP)
    p = _round(p, 30)
    t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    k = np.linalg.norm(np.roll(t, -1, 0) - np.roll(t, 1, 0), axis=1) / (2 * STEP)
    return p if k.max() < 1.0 / bend else None


def _apart(p, need):
    """Whether no part of it comes near another."""
    q = p[::8]
    m = len(q)
    d = np.linalg.norm(q[:, None] - q[None], axis=2)
    i = np.abs(np.arange(m)[:, None] - np.arange(m)[None])
    far = np.minimum(i, m - i) * 8 * STEP > need * math.pi
    return not np.any((d < need) & far)


def over(high, grade, step):
    """A road's height over ground of such heights, that nowhere climbs more than `grade`."""
    v = np.array(high, float)
    for _ in range(2):
        for i in range(1 - len(v), len(v)):
            v[i] = max(v[i], v[i - 1] - grade * step)
        for i in range(len(v) - 1, -len(v), -1):
            v[i] = max(v[i], v[(i + 1) % len(v)] - grade * step)
    return v


class Course:
    """See the module doc. high(x, z): the ground's height round a course on a planet."""

    def __init__(self, kind, seed=0, high=None):
        if kind not in KINDS:
            raise ValueError(f"unknown course {kind!r}: use one of {tuple(KINDS)}")
        self.kind, self.seed, self.high = kind, int(seed), high
        self.spec = s = KINDS[kind]
        self.r, self.top, self.laps = s["r"], s["top"], 3 if kind == "pipe" else 2
        self.track, self.rocks, self.rings, self.strips, self.blocks = None, [], [], [], []
        rng = self.rng = random.Random(f"raceway-{kind}-{seed}")
        if kind == "circuit":
            return self._circuit()
        for i in range(200):
            p = _loop(rng, rng.uniform(*s["long"]) * (1 + 0.002 * i), s["bend"], s["climb"])
            if p is not None and _apart(p, 2 * s["r"] + (330.0 if kind == "reef" else 60.0)):
                break
        else:
            raise RuntimeError(f"no {kind} course found for seed {seed}")
        if high is not None:
            v = np.array([high(x, z) for x, z in p[::4, [0, 2]]])
            v = np.interp(np.arange(len(p)) / 4, np.arange(len(v) + 1), np.append(v, v[0]))
            p[:, 1] = _round(over(v + self.r + 6.0, 0.22, STEP), 60) + (p[:, 1] - p[:, 1].min()) * 0.5
        self._frames(p)
        self._furnish(rng)
        self.line = self._line()

    def _frames(self, p):
        """The axes at each sample: along, to the left and up, and how they turn from one to the next."""
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        left = np.cross((0.0, 1.0, 0.0), t)
        left /= np.linalg.norm(left, axis=1, keepdims=True)
        up = np.cross(t, left)
        self.n, self.p, self.t, self.left, self.up = len(p), p, t, left, up
        gaps = np.linalg.norm(np.roll(p, -1, 0) - p, axis=1)
        self.length, self.ds = float(gaps.sum()), float(gaps.mean())
        dt = (np.roll(t, -1, 0) - np.roll(t, 1, 0)) / (2 * self.ds)
        dl = (np.roll(left, -1, 0) - np.roll(left, 1, 0)) / (2 * self.ds)
        k = np.stack([(dt * left).sum(1), (dt * up).sum(1), (dl * up).sum(1)], 1)
        i = int(np.argmin(_round(np.linalg.norm(k[:, :2], axis=1), 200)))  # (the line's where it's straightest)
        for name in ("p", "t", "left", "up"):
            setattr(self, name, np.roll(getattr(self, name), -i, 0))
        self.bend = np.roll(k, -i, 0)  # to the left, up, and how it rolls
        self._k = [tuple(q) for q in self.bend.tolist()]

    def at(self, s):
        """(the place, along, left, up) at s metres round."""
        a = (s % self.length) / self.ds
        i = int(a) % self.n
        j, k = (i + 1) % self.n, a - int(a)
        return tuple(q[i] * (1 - k) + q[j] * k for q in (self.p, self.t, self.left, self.up))

    def turn(self, s):
        return self._k[int((s % self.length) / self.ds) % self.n]

    def _furnish(self, rng):
        """Rocks it goes through, rings and strips, blocks."""
        long, r = self.length, self.r
        if self.kind == "reef":
            s = 500.0
            while s < long - 500:
                big = rng.uniform(150, 260)
                self.rocks.append((s, big * 1.15, big, rng.randrange(1 << 20)))
                s += big * 2.6 + rng.uniform(300, 1300)
        s = 380.0
        while s < long - 200:
            if self.kind == "pipe":
                self.strips.append((s, rng.uniform(-math.pi, math.pi)))
            else:
                a, q = rng.uniform(0, 2 * math.pi), rng.uniform(0.15, 0.62) * r
                self.rings.append((s, q * math.cos(a), q * math.sin(a)))
            s += rng.uniform(260, 620) * (0.7 if self.kind == "pipe" else 1.0)
        if self.kind == "pipe":
            s = 620.0
            while s < long - 250:
                self.blocks.append((s, rng.uniform(-math.pi, math.pi), rng.uniform(0.35, 0.85)))
                s += rng.uniform(230, 520)

    def _line(self):
        """The way a good pilot goes: how far left and up at each sample, and how fast."""
        o, lim = np.zeros((self.n, 2)), self.r * 0.68
        w = 6  # (samples to either side: a long view gives a smoother line, sooner)
        base = self.p
        for _ in range(260):
            q = base + self.left * o[:, :1] + self.up * o[:, 1:]
            mid = (np.roll(q, w, 0) + np.roll(q, -w, 0)) / 2 - base
            o = np.stack([(mid * self.left).sum(1), (mid * self.up).sum(1)], 1)
            far = np.linalg.norm(o, axis=1, keepdims=True)
            o *= np.minimum(1.0, lim / np.maximum(far, 1e-9))
        o = _round(o, 12)
        q = base + self.left * o[:, :1] + self.up * o[:, 1:]
        t = np.roll(q, -4, 0) - np.roll(q, 4, 0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        k = np.linalg.norm(np.roll(t, -4, 0) - np.roll(t, 4, 0), axis=1) / (8 * self.ds)
        v = np.minimum(self.top * 1.4, 1.02 * TURN / np.maximum(k, 1e-6))
        for i in range(2 * self.n - 1, -1, -1):  # (slowing down for what's ahead)
            i %= self.n
            v[i] = min(v[i], math.sqrt(v[(i + 1) % self.n]**2 + 2 * 60.0 * self.ds))
        return o.tolist(), v.tolist()

    # ------------------------------------------------------------------ cars
    def _circuit(self):
        style = self.style = self.rng.choice(("circuit", "circuit", "oval", "rally"))
        t = self.track = RT.Track(style, self.seed % 1000)
        self.car = {"circuit": "formula", "oval": "stock", "rally": "rally"}[style]
        t.xz = t.xz - (t.xz.max(0) + t.xz.min(0)) / 2
        if self.high is not None:
            v = np.full(t.n, -1e9)
            for f in (-1.0, -0.5, 0.0, 0.5, 1.0):
                side = np.where(f > 0, t.barrier_l, t.barrier_r)
                q = t.xz + t.normal * (f * side)[:, None]
                v = np.maximum(v, [self.high(x, z) for x, z in q])
            t.y = _round(over(v + 0.9, 0.09, t.ds), 40)
            t.y = np.maximum(t.y, v + 0.35)
        self.length, self.n, self.ds = t.length, t.n, t.ds
        self.r, self.laps = t.width / 2, max(2, round(6000 / t.length))
        self.p = np.stack([t.xz[:, 0], t.y, t.xz[:, 1]], 1)

    def reach(self):
        """How far from its middle it goes."""
        return float(np.linalg.norm(self.p[:, [0, 2]], axis=1).max())


# --------------------------------------------------------------------------- those who race
TURN = 1.05  # radians a second, flat out
GRIP = 2.7  # how fast a ship goes where it points
KICK = 26.0  # metres a second, from a ring


class Pilot:
    """A race ship in a tube."""

    pipe = False

    def __init__(self, course, name, paint, s, x=0.0, y=0.0):
        self.c, self.name, self.paint = course, name, paint
        self.s, self.x, self.y = float(s), float(x), float(y)
        self.yaw = self.pitch = self.roll = 0.0  # from the way round: to the left and up are positive
        self.vel = [0.0, 0.0, 0.0]  # to the left, up, along
        self.speed, self.energy, self.going, self.boosting = 0.0, 0.5, 0.0, False
        self.steer = self.lift = 0.0
        self.laps, self.lap_start, self.last_lap, self.best_lap = 0, 0.0, None, None
        self.finished, self.place, self.tow, self.stun = None, 0, 0.0, 0.0
        self.skill, self.top = None, course.top
        self.wander = 0.0

    def step(self, dt, steer, lift, throttle, brake, boost, hop, tell):
        """steer: to the right; lift: up."""
        self.steer += (max(-1.0, min(1.0, steer)) - self.steer) * min(1.0, dt * 7)
        self.lift += (max(-1.0, min(1.0, lift)) - self.lift) * min(1.0, dt * 7)
        self.boosting = bool(boost) and self.energy > 0.0 and self.stun <= 0
        top = self.top * (1.0 + 0.32 * self.boosting + 0.09 * self.tow)
        push = 62.0 * throttle * (1.6 if self.boosting else 1.0) * max(0.0, 1.0 - self.going / top)
        self.energy = max(0.0, min(1.0, self.energy + (-0.30 if self.boosting else 0.012 + 0.05 * self.tow) * dt))
        self.stun = max(0.0, self.stun - dt)
        self.going += (push - 78.0 * brake - (8.0 if self.going > top else 0.0)) * dt
        self._go(dt, brake, hop, tell)
        self.speed = self.going

    def _go(self, dt, brake, hop, tell):
        c = self.c
        kx, ky, kr = c.turn(self.s)
        # it turns quicker with the brake on, and when slower
        quick = TURN * (1.0 + 0.55 * brake) * (0.75 + 0.25 * min(2.0, self.top / max(40.0, self.going)))
        self.yaw -= self.steer * quick * dt
        self.pitch += self.lift * quick * dt
        self.pitch = max(-1.2, min(1.2, self.pitch))
        cp = math.cos(self.pitch)
        to = math.sin(self.yaw) * cp * self.going, math.sin(self.pitch) * self.going, math.cos(
            self.yaw) * cp * self.going
        k = min(1.0, dt * GRIP)
        v = [a + (b - a) * k for a, b in zip(self.vel, to)]
        slip = math.dist(v, to)
        self.going = max(0.0, self.going - slip * 0.33 * dt * (1.0 + brake))
        ds = v[2] * dt / max(0.4, 1.0 - kx * self.x - ky * self.y)
        self.x += v[0] * dt
        self.y += v[1] * dt
        # the way bends under it
        self.yaw -= kx * ds
        self.pitch -= ky * ds * math.cos(self.yaw)
        a, b, r = kx * ds, ky * ds, kr * ds
        v = [v[0] - a * v[2], v[1] - b * v[2], v[2] + a * v[0] + b * v[1]]
        v = [v[0] + r * v[1], v[1] - r * v[0], v[2]]
        self.x, self.y = self.x + r * self.y, self.y - r * self.x
        self.s += ds
        far, edge = math.hypot(self.x, self.y), c.r - WIDE
        if far > edge:
            nx, ny = self.x / far, self.y / far
            out = v[0] * nx + v[1] * ny
            self.x, self.y = nx * edge, ny * edge
            if out > 0:
                v[0] -= nx * out * 1.25
                v[1] -= ny * out * 1.25
                self.going = max(self.going * 0.35, self.going - out * 0.55 - 30.0 * dt)
                # and it's turned along the wall
                off = math.sin(self.yaw) * nx + math.sin(self.pitch) * ny
                if off > 0:
                    turn = min(1.0, dt * 9 + 0.12)
                    self.yaw -= math.asin(max(-1.0, min(1.0, off * nx))) * turn
                    self.pitch -= math.asin(max(-1.0, min(1.0, off * ny))) * turn
                if out > 7.0:
                    self.energy = max(0.0, self.energy - out * 0.004)
                    tell("wall", self, out)
        self.vel = v
        self.roll += (self.steer * 0.95 - self.roll) * min(1.0, dt * 5)

    def drive(self, dt):
        """What somebody who isn't you does: the words of step()."""
        c = self.c
        o, fast = c.line
        i = int((self.s % c.length) / c.ds)
        j = (i + int(max(20.0, self.going * 0.42) / c.ds)) % c.n
        k = 0.62 + 0.38 * self.skill
        w = math.sin(self.s * 0.0041 + self.wander) * (1.0 - self.skill) * c.r * 0.9
        far = max(20.0, self.going * 0.42)
        # where that is from here, in the axes here
        d = c.p[j] + c.left[j] * (o[j][0] + w) + c.up[j] * (o[j][1] + self.offset()) - c.p[i % c.n]
        x, y, z = float(d @ c.left[i % c.n]) - self.x, float(d @ c.up[i % c.n]) - self.y, float(d @ c.t[i % c.n])
        a = math.remainder(math.atan2(x, max(z, far * 0.3)) - self.yaw, 2 * math.pi)
        b = math.atan2(y, math.hypot(x, z)) - self.pitch
        want = min(fast[i % c.n], fast[(i + 8) % c.n]) * k
        boost = self.energy > 0.35 and fast[(i + 40) % c.n] > self.top * 1.15 or self.boosting and self.energy > 0.05 \
            and want > self.going
        return (-a * 3.2, b * 3.2, 1.0 if self.going < want else 0.35, 1.0 if self.going > want * 1.10 else 0.0,
                boost and self.skill > 0.7, False)

    def offset(self):
        """To the side of the line, so they aren't all in a row."""
        return math.sin(self.wander * 7.0) * self.c.r * 0.22

    def pose(self):
        p, t, left, up = self.c.at(self.s)
        cp = math.cos(self.pitch)
        ahead = left * (math.sin(self.yaw) * cp) + up * math.sin(self.pitch) + t * (math.cos(self.yaw) * cp)
        top = up - ahead * float(up @ ahead)
        top /= np.linalg.norm(top)
        side = np.cross(top, ahead)
        top = top * math.cos(self.roll) - side * math.sin(self.roll)
        return p + left * self.x + up * self.y, ahead, top

    def spread(self):
        """Where it is across the tube, to tell who's next to whom."""
        return self.x, self.y

    def shove(self, dx, dy):
        self.x += dx
        self.y += dy


class Skimmer(Pilot):
    """A race ship on the inside of a pipe: `a` is how far round it is, from the bottom to the left."""

    pipe = True
    HOP = 0.62  # seconds to the other side

    def __init__(self, course, name, paint, s, x=0.0, y=0.0):
        super().__init__(course, name, paint, s)
        self.a, self.air, self.side = x / (course.r - 1.0), 0.0, 0.0
        self._was()

    def _was(self):
        q = (self.c.r - 1.0) * (1.0 - 2.0 * self.high_up())
        self.x, self.y = q * math.sin(self.a), -q * math.cos(self.a)

    def high_up(self):
        """0 on the wall; 1 on the one opposite."""
        if self.air <= 0:
            return 0.0
        k = 1.0 - self.air / self.HOP
        return k * k * (3 - 2 * k)

    def _go(self, dt, brake, hop, tell):
        c = self.c
        q = c.r - 1.0
        kx, ky, kr = c.turn(self.s)
        if self.air > 0:
            self.air -= dt
            if self.air <= 0:  # down on the other side, which is the other way round
                self.air = 0.0
                self.a = math.remainder(self.a + math.pi, 2 * math.pi)
                self.yaw, self.side, self.roll = -self.yaw, -self.side, -self.roll
                tell("land", self)
        elif hop:
            self.air = self.HOP
            tell("hop", self)
        up = self.high_up()
        quick = (TURN + 0.35) * (1.0 + 0.55 * brake) * (0.35 if self.air > 0 else 1.0)
        self.yaw = max(-1.3, min(1.3, self.yaw - self.steer * quick * dt))
        want = math.sin(self.yaw) * self.going
        self.side += (want - self.side) * min(1.0, dt * (GRIP + 1.6))
        lost = abs(want - self.side) * 0.36 + abs(self.steer) * self.going * 0.035
        self.going = max(0.0, self.going - lost * dt)
        along = math.cos(self.yaw) * self.going
        ds = along * dt / max(0.4, 1.0 - kx * self.x - ky * self.y)
        # what of the bend is along the wall: none of it, out on the outside
        bend = kx * math.cos(self.a) + ky * math.sin(self.a)
        self.yaw -= bend * ds * (1.0 - up * 2.0)
        self.side -= bend * ds * along * (1.0 - up * 2.0)
        self.a = math.remainder(self.a + (self.side * dt) / q - kr * ds, 2 * math.pi)
        was = self.s
        self.s += ds
        self._was()
        self.vel = [self.side, 0.0, along]
        self.roll += (self.steer * 0.55 - self.roll) * min(1.0, dt * 5)
        if self.air > 0:
            return
        for s, a, wide in c.blocks:
            gap = (s - was) % c.length
            if gap <= ds and abs(math.remainder(self.a - a, 2 * math.pi)) < wide + 1.6 / q:
                self.going *= 0.30
                self.stun = 0.8
                self.energy = max(0.0, self.energy - 0.15)
                tell("block", self)

    def drive(self, dt):
        c = self.c
        s, L = self.s % c.length, c.length
        i = int(s / c.ds)
        kx, ky, _ = c.turn(s + self.going * 0.5)
        bend = math.hypot(kx, ky)
        # the outside of a bend needs no steering; a strip's worth the trip; blocks aren't
        want = math.atan2(-kx, ky) if bend > 0.0012 else self.a
        best = 1e9
        for q, a in c.strips:
            gap = (q - s) % L
            if 10 < gap < self.going * 2.2 and gap < best and abs(math.remainder(a - self.a, 2 * math.pi)) < gap / 60:
                want, best = a, gap
        want += math.sin(self.wander + s * 0.003) * (1.0 - self.skill) * 1.2 + (self.wander % 1.0 - 0.5) * 1.1
        hop = False
        for q, a, wide in c.blocks:
            gap = (q - s) % L
            if gap < self.going * (0.6 + 0.9 * self.skill):
                off = math.remainder(want - a, 2 * math.pi)
                clear = wide + 0.42
                if abs(off) < clear:
                    side = math.copysign(1.0, math.remainder(self.a - a, 2 * math.pi))
                    want = a + side * clear
                near = abs(math.remainder(self.a - a, 2 * math.pi))
                if gap < self.going * 0.45 and near < wide + 0.12 and self.air <= 0 and self.wander % 1.0 < self.skill:
                    hop = gap < self.going * 0.4
                break
        d = math.remainder(want - self.a, 2 * math.pi)
        turn = max(-0.75, min(0.75, d * (c.r / max(30.0, self.going * 0.5)) * 1.6)) - self.yaw
        fast = self.top * (0.80 + 0.22 * self.skill)
        straight = np.abs(c.bend[[(i + 20) % c.n, (i + 60) % c.n], :2]).max() < 0.0022
        boost = straight and self.energy > 0.4 or self.boosting and self.energy > 0.05
        return (-turn * 3.5, 0.0, 1.0 if self.going < fast * 1.2 else 0.3, 0.0, boost and self.skill > 0.7, hop)

    def pose(self):
        p, t, left, up = self.c.at(self.s)
        n = up * math.cos(self.a) - left * math.sin(self.a)  # (to the middle)
        side = left * math.cos(self.a) + up * math.sin(self.a)
        k = self.high_up()
        if k:  # (over it goes)
            w = math.pi * k
            n = n * math.cos(w) + side * math.sin(w)
            side = np.cross(n, t)
        ahead = side * math.sin(self.yaw) * (1.0 - 2.0 * k) + t * math.cos(self.yaw)
        ahead /= np.linalg.norm(ahead)
        top = n * math.cos(self.roll) - np.cross(n, ahead) * math.sin(self.roll)
        return p + left * self.x + up * self.y, ahead, top

    def spread(self):
        return self.x, self.y

    def shove(self, dx, dy):
        if self.air <= 0:
            self.a += (dx * math.cos(self.a) + dy * math.sin(self.a)) / (self.c.r - 1.0)


class Car(RT.Racer):
    """A car on a circuit, with what the others have."""

    pipe, boosting, energy, stun, tow, going = False, False, 0.0, 0.0, 0.0, 0.0
    skill, driver = None, None

    def pose(self):
        pitch, roll = self.pitch_roll()
        f = np.array([math.sin(self.yaw) * math.cos(pitch), -math.sin(pitch), math.cos(self.yaw) * math.cos(pitch)])
        up = np.array([0.0, 1.0, 0.0]) - f * f[1]
        up /= np.linalg.norm(up)
        side = np.cross(up, f)
        return np.array(self.pos), f, up * math.cos(roll) - side * math.sin(roll)


# --------------------------------------------------------------------------- a race
class Heat:
    """See the module doc. paint: yours, 0 to 15; everybody else has another. trial: you by yourself, against the
    clock."""

    def __init__(self, course, laps=0, league=0, paint=0, name="You", seed=0, trial=False):
        self.c, self.laps, self.league, self.trial = course, laps or course.laps, league, trial
        rng = random.Random(f"heat-{course.kind}-{course.seed}-{league}-{seed}")
        n = 1 if trial else 12 if course.track is not None else FIELD
        paints = [p for p in range(PAINTS) if p != paint]
        rng.shuffle(paints)
        lo, hi = LEAGUES[league][3]
        mine = n - 1 if n < 4 else n // 2 + 1  # (you start in the second half)
        firsts, names = rng.sample(FIRST, 18), rng.sample(NAMES, 18)
        self.racers, k = [], 0
        for i in range(n):
            you = i == mine or trial
            who = name if you else f"{firsts[k]} {names[k]}"
            coat = paint if you else paints[k]
            if course.track is not None:
                r = Car(course.track, course.car, *course.track.grid(n)[i], name=who, colour=coat)
                r.paint = coat
                r._last_s = r.s
            else:
                back = 16.0 + (i // 2) * 15.0 + (i % 2) * 7.0
                side = (1 if i % 2 else -1) * 6.0
                r = (Skimmer if course.kind == "pipe" else Pilot)(course, who, coat, -back, side, -2.0)
            if you:
                self.me = r
            else:
                r.skill = hi - (hi - lo) * (0.7 * i / n + 0.3 * rng.random())
                r.wander = rng.uniform(0, 60)
                if course.track is not None:
                    r.spec = dict(r.spec, vmax=r.spec["vmax"] * (0.84 + 0.16 * r.skill))
                    r.driver = RT.Driver(course.track, r, r.skill, rng.randrange(1 << 20))
                k += 1
            r.place = i + 1
            r.gone = -1 if course.track is None else 0
            self.racers.append(r)
        for r in self.racers:
            if getattr(r, "driver", None) is not None:
                r.driver.others = self.racers
        self.time, self.events, self.over, self.finished = -LIGHTS, [], False, []
        self.race = RT.Race(course.track, self.racers, laps) if course.track is not None else None
        self.stuck = {}

    def tell(self, *e):
        self.events.append(e)

    def take(self):
        out, self.events = self.events, []
        return out

    def progress(self, r):
        """Metres since the off."""
        return self.race.progress(r) if self.race is not None else r.s

    def pose(self, r):
        return r.pose()

    def standings(self):
        return sorted(self.racers, key=lambda r: r.place)

    @property
    def light(self):
        """How many of the four lamps are lit; 0 once it's begun."""
        return 0 if self.time >= 0 else 1 + int((self.time + LIGHTS) / LIGHTS * 4)

    def step(self, dt, steer=0.0, lift=0.0, throttle=0.0, brake=0.0, boost=False, hop=False, hand=0.0):
        """hand: a car's handbrake, on a circuit."""
        was = self.time
        self.time += dt
        if self.time < 0:
            return
        if was < 0:
            self.tell("go")
        if self.race is not None:
            return self._cars(dt, steer, throttle, brake, hand)
        for i, r in enumerate(self.racers):
            before = r.s
            if r.finished is not None:
                a = (*r.drive(dt)[:2], 0.55, 0.0, False, False) if r.skill else self._home(r, dt)
            elif r is self.me:
                a = steer, lift, throttle, brake, boost, hop
            else:
                a = r.drive(dt)
            r.step(dt, *a, self.tell)
            self._passed(r, before)
        self._apart(dt)
        self._tow()
        self._places()

    def _home(self, r, dt):
        r.skill, r.wander = 0.7, 1.0
        return (*r.drive(dt)[:2], 0.55, 0.0, False, False)

    def _passed(self, r, before):
        c = self.c
        if r.s > before:
            for s, x, y in c.rings:
                if (s - before) % c.length < r.s - before and math.hypot(r.x - x, r.y - y) < RING:
                    self._fills(r)
            if r.pipe and r.air <= 0:
                for s, a in c.strips:
                    on = (s - before) % c.length < r.s - before + STRIP and \
                        abs(math.remainder(r.a - a, 2 * math.pi)) < 2.8 / c.r
                    if on and self.time - self.stuck.get(id(r), -9) > 1:
                        self.stuck[id(r)] = self.time
                        self._fills(r)
        lap = math.floor(r.s / c.length)
        if lap > r.gone:
            r.gone = lap
            if lap > 0 and r.finished is None:
                r.laps = lap
                r.last_lap, r.lap_start = self.time - r.lap_start, self.time
                r.best_lap = min(r.best_lap or 1e9, r.last_lap)
                self.tell("lap", r, lap, r.last_lap)
                if lap >= self.laps:
                    r.finished = self.time
                    self.finished.append(r)
                    r.place = len(self.finished)
                    self.tell("finish", r, r.place)
                    self.over = self.over or r is self.me

    def _fills(self, r):
        r.energy = min(1.0, r.energy + 0.22)
        r.going += KICK * (0.7 if r.pipe else 1.0)
        self.tell("ring", r)

    def _apart(self, dt):
        """Ships that touch push each other off."""
        rs = sorted(self.racers, key=lambda r: r.s % self.c.length)
        for i, p in enumerate(rs):
            for j in range(1, min(7, len(rs))):
                q = rs[(i + j) % len(rs)]
                gap = (q.s - p.s) % self.c.length
                if gap > 9.0:
                    break
                (ax, ay), (bx, by) = p.spread(), q.spread()
                d = math.hypot(bx - ax, by - ay)
                if d > 2.4 * WIDE:
                    continue
                n = ((bx - ax) / d, (by - ay) / d) if d > 0.05 else (1.0, 0.0)
                push = (2.4 * WIDE - d) * min(1.0, dt * 16) / 2
                p.shove(-n[0] * push, -n[1] * push)
                q.shove(n[0] * push, n[1] * push)
                over = p.going - q.going
                if gap > 3.0 and over > 0:  # (from behind: the one in front gets some of it)
                    p.going -= over * min(1.0, dt * 5)
                    q.going += over * min(1.0, dt * 3)
                    if over > 12:
                        self.tell("bump", p, over)

    def _tow(self):
        """It's easier going behind somebody."""
        for r in self.racers:
            x, y = r.spread()
            on = r.going > 60 and any(
                6.0 < (q.s - r.s) % self.c.length < 70.0 and math.hypot(q.spread()[0] - x, q.spread()[1] - y) < 6.0
                for q in self.racers if q is not r)
            r.tow += ((1.0 if on else 0.0) - r.tow) * 0.05

    def _places(self):
        left = sorted((r for r in self.racers if r.finished is None), key=lambda r: -r.s)
        for i, r in enumerate(left):
            r.place = len(self.finished) + i + 1

    def _cars(self, dt, steer, throttle, brake, hand):
        for r in self.racers:
            if r is self.me:
                r.control(throttle, brake, steer, hand)
            else:
                r.control(*r.driver.drive())
                r.going = r.speed
        self.race.step(dt)
        for r in self.racers:
            r.going = r.speed
            if r.hit > 5:
                self.tell("wall", r, r.hit)
        for e in self.race.pop_events():
            if e[0] == "lap":
                self.tell("lap", *e[1:4])
            elif e[0] == "finish":
                self.finished.append(e[1])
                self.tell("finish", e[1], e[2])
                self.over = self.over or e[1] is self.me
            elif e[0] in ("best", "wrong_way"):
                self.tell(*e)
            elif e[0] == "hit":
                self.tell("bump", e[1], e[2])


RING, STRIP = 7.5, 10.0  # how wide a ring is, and how long a strip


# --------------------------------------------------------------------------- where they are, for a universe
class Racing:
    """For universe.Universe."""

    def racing(self):
        """What's kept about it: {"on", "wins" in each league, "best" times, your "paint"}."""
        q = self.you.more.setdefault("racing", {})
        for k, v in (("on", True), ("wins", [0, 0, 0]), ("best", {}), ("paint", 0), ("ran", 0)):
            q.setdefault(k, v)
        return q

    def raceways(self, p):
        """[{"id", "kind", "seed", "name"}]: the courses that are raced from a place."""
        if p is None or not self.racing()["on"] or p.was or self.hostile("you", p.owner):
            return []
        rng = random.Random(f"raceways-{self.seed}-{p.id}")
        if p.has.get("city"):
            kinds = ["pipe", "circuit"]
        elif p.kind == "town":
            kinds = [rng.choice(("pipe", "circuit", "circuit"))] if rng.random() < 0.3 else []
        elif p.dock and p.owner != "you":
            kinds = [rng.choice(("reef", "reef", "flare"))] if rng.random() < 0.45 else []
        else:
            kinds = []
        out = []
        for k in kinds:
            seed = rng.randrange(1000)
            out.append(dict(id=f"{p.id}-{k}", kind=k, seed=seed, name=WORDS[k][seed % len(WORDS[k])]))
        return out

    def race_league(self, i):
        """"" if you may enter a league, or what's missing."""
        won = self.racing()["wins"]
        if i == 1 and not won[0]:
            return "Win an Open race first"
        if i == 2 and won[1] < 2:
            return f"Win {2 - won[1]} more Masters race{'s' * (won[1] < 1)} first"
        return ""

    def race_entry(self, way, league):
        """Pays to be on the grid: whether you are."""
        fee = LEAGUES[league][1]
        if self.race_league(league) or self.you.money < fee:
            return False
        self.you.money -= fee
        self.racing()["ran"] += 1
        return True

    def race_done(self, way, league, place, best=None):
        """What your place paid. league None: a trial, for the time alone."""
        q = self.racing()
        if place:
            self.note("race", way["kind"])
        if best is not None and best < q["best"].get(way["id"], 1e9):
            q["best"][way["id"]] = round(best, 3)
        if league is None or not place:
            return 0
        got = LEAGUES[league][2][place - 1] if place <= 3 else 0
        self.you.money += got
        if place == 1:
            q["wins"][league] += 1
            self.note("won_race", str(league))
        return got


def stage(space, way, at, course):
    """The chart's place for the middle of a course in space, raced from a station at `at`."""
    rng = random.Random(f"stage-{way['id']}")
    a = rng.uniform(0, 2 * math.pi)
    if way["kind"] == "flare":  # (with the star filling a good part of the sky)
        star = space.bodies[0]
        d = math.cos(a), 0.12, math.sin(a)
        return star.above(d, star.small * 0.15)
    up = space.near(at)[1]
    side = (up[1], -up[0], 0.0) if abs(up[2]) < 0.9 else (0.0, up[2], -up[1])
    n = math.sqrt(sum(v * v for v in side))
    far = course.reach() + 9000.0
    return space.move(at, tuple(u * far * 0.6 + v / n * far for u, v in zip(up, side)))


def ground(way, high, R):
    """(the axes there as columns: east, up and south, how far that is from the planet's middle, high(x, z) in them) of
    a place on a planet. high(d): the ground's height in a direction."""
    c = np.asarray(way, float)
    e = np.array((c[2], 0.0, -c[0])) if abs(c[1]) < 0.99999 else np.array((1.0, 0.0, 0.0))
    e /= np.linalg.norm(e)
    s = np.cross(e, c)
    low = R + high(tuple(c))

    def there(x, z):
        d = c * low + e * x + s * z
        d /= math.sqrt(float(d @ d))
        return float(d @ c) * (R + high(tuple(d.tolist()))) - low

    return np.stack([e, c, s], 1), low, there


def spot(way, start, high, R, reach, near):
    """The best ground for a course within a few kilometres of a place on a planet: a direction. near: how far from it
    at the least."""
    axes, low, there = ground(start, high, R)
    rng = random.Random(f"spot-{way['id']}")
    best = None
    first = rng.uniform(0, 2 * math.pi)
    for i in range(14):
        a, far = first + i * 2.4, near + reach + 260.0 * i
        x, z = math.cos(a) * far, math.sin(a) * far
        v = [there(x + reach * f * math.cos(b), z + reach * f * math.sin(b)) for f, b in
             ((0.0, 0.0), *((0.5, k * math.pi / 2) for k in range(4)),
              *((0.95, 0.5 + k * math.pi / 3) for k in range(6)))]
        rough = max(v) - min(v) + 6.0 * i
        if best is None or rough < best[0]:
            best = rough, x, z
    d = axes[:, 1] * low + axes[:, 0] * best[1] + axes[:, 2] * best[2]
    return tuple((d / np.linalg.norm(d)).tolist())


__all__ = ["Course", "Heat", "Racing", "KINDS", "LEAGUES", "PAINTS", "TITLES", "ground", "spot", "stage"]
