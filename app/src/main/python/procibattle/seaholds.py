"""Bases of your own at sea, for the space game: floating on it, hanging at a depth, or standing on its floor.

    sc.may_moor("floating")                          # why there can't be one before your ship, or "" (KINDS)
    k = sc.moor("deep")                              # it's begun, with somewhere for a ship like yours: a Mooring
    sc.may_hold(k); sc.hold(k, True)                 # pylons down to the sea floor (or none any more)
    sc.may_sink(k, -80.0); sc.sink(k, -80.0)         # one under water that nothing holds goes to another depth
    k.legs                                           # its pylons: [(x, z, from, to)], metres in its own axes
    sc.moorings                                      # those on the planet you're near
    sc.dry                                           # your ship's in a hangar of one: no water there

A Mooring is a rock that isn't there (rockwork.Rock): it goes round with its planet, up is +Y, and what it has for
rock is the sea floor (Bed). So whatever a base on an asteroid has, one at sea has too: what's built (hideout), its
air, hangars with their doors (hangaring), ships that land on it (perching), friends who are told, and being kept. What
holds air holds the water out, and a hangar door's field does both; through an open hatch the water comes in, and is
pumped out again once that's shut.

Events: ("moored", name), ("pylons", name, whether), ("sunk", name: it's where it was sent). Standard library only, but
for what's built, and what the sea floor is asked."""
import math

from . import deepspace as ds, hangaring, hideout
from .rockwork import Rock, name_of

ZERO = (0.0, 0.0, 0.0)
KINDS = ("floating", "deep", "floor")
DECK = 3.0                                               # metres: how high a floating one's deck is over the water
LEAST = {"floating": 5.0, "deep": 32.0, "floor": 24.0}   # metres of water it takes
LOW, LEG = 12.0, 4.0                                     # how far under the water one is at least; off the floor
PYLONS, HOLDS = 400.0, 3                                 # metres they reach; tonnes of construction supplies for them
ROUGH = 14.0                                             # metres the sea floor may go up and down under one on it
OVER, FAST, APART = 400.0, 40.0, 300.0                   # metres over the water, m/s: to begin one; and from the next
SPEED = 1.5                                              # m/s: how fast one goes up or down
KNOWN = 40000.0                                          # metres: how near one is when it's about
GRID = 12.0                                              # metres between the places the sea floor is asked at
REACH = 1.1                                              # metres round a pylon that's no way through for a ship
AIRY = 0.3                                               # (how thick air is to be breathed)


class Mooring(Rock):
    """One. way, turn: where on its planet, and how it's turned, in the planet's own axes; high: over the sea."""
    sea = True

    def __init__(self, key, body, kept):
        self.key, self.body, self.kept = key, body, kept
        self.size, self.seed, self.good, self.left = 30.0, 0, "", 0.0
        self.way, self.turn = ds.unit(tuple(kept["way"])), ds.qunit(tuple(kept["q"]))
        self._legs = None

    high = property(lambda self: self.kept["high"])
    floating = property(lambda self: self.kept["kind"] == "floating")
    held = property(lambda self: bool(self.kept["held"]))
    moves = property(lambda self: self.kept["to"] != self.kept["high"])

    @property
    def at(self):
        return self.body.above(self.body.outside(self.way), self.high)

    @property
    def q(self):
        return ds.qunit(ds.qmul(ds.qabout(self.body.axis, self.body.turned), self.turn))

    def under(self, x, z):
        """The direction from the planet's middle of a place so far off its own, in the planet's axes."""
        return ds.unit(ds.add(ds.mul(self.way, self.body.true), ds.qturn(self.turn, (x, 0.0, z))))

    legs = ()


class Bed:
    """What a Mooring has for a rockwork.Work: how far places are over the sea floor. ask(way): its height there."""
    lodes, digs, stale, turn, shape = (), (), (), 0, (1.0, 1.0, 1.0)

    def __init__(self, k, ask):
        self.k, self.ask, self.had = k, ask, {}

    def _spot(self, i, j):
        y = self.had.get((i, j))
        if y is None:
            y = float(self.ask(self.k.under(i * GRID, j * GRID)))
            if y > -1e8:                                 # (else its planet isn't there yet)
                self.had[i, j] = y
        return y

    def floor(self, x, z):
        """How high it is there, in the Mooring's axes."""
        u, v = x / GRID, z / GRID
        i, j = math.floor(u), math.floor(v)
        u, v = u - i, v - j
        a, b = (self._spot(i + n, j) * (1 - v) + self._spot(i + n, j + 1) * v for n in (0, 1))
        return a * (1 - u) + b * u - self.k.high

    def at(self, p):
        import numpy as np
        return np.array([q[1] - self.floor(float(q[0]), float(q[2])) for q in np.asarray(p, float).reshape(-1, 3)])

    face = whole = at

    def meets(self, at, way, far):
        """How far along a way the floor is, or None."""
        was, t = 0.0, 0.0
        while t <= far:
            p = ds.add(tuple(map(float, at)), tuple(map(float, way)), t)
            high = p[1] - self.floor(p[0], p[2])
            if high <= 0:
                for _ in range(12):
                    mid = (was + t) / 2
                    p = ds.add(tuple(map(float, at)), tuple(map(float, way)), mid)
                    was, t = (mid, t) if p[1] > self.floor(p[0], p[2]) else (was, mid)
                return t
            was, t = t, t + max(0.5, high * 0.4)
        return None

    def rough(self, x, z):
        """(the lowest, the highest) of it within so far of the middle."""
        some = [self.floor(x * a / 3, z * b / 3) for a in range(-3, 4) for b in range(-3, 4)]
        return min(some), max(some)

    def save(self):
        return {}


def raft(name="raft", long=18.0, wide=8.0):
    """What floats to begin with: a deck for a ship so long and with so much to each side, and a cabin at its end."""
    b = hideout.plot(name)
    w, d = round(max(20.0, wide * 2 + 8.0)), round(max(24.0, long * 1.2 + 4.0))
    b.box((0, DECK - 0.6, -4), (w, 0.6, d + 8), "hull")
    for x in (-1, 1):
        for z in (-1, 1):
            b.can((x * (w / 2 - 2.5), -4, -4 + z * (d / 2 + 1.5)), (3.4, DECK + 3.4, 3.4), "yellow")
    r = min(w, d) / 2 - 3
    for x, z, a, c in ((0, r, 2 * r, 0.3), (0, -r, 2 * r, 0.3), (r, 0, 0.3, 2 * r), (-r, 0, 0.3, 2 * r)):
        b.box((x, DECK, z), (a, 0.02, c), "yellow")      # (where ships come down)
    for x in (-1, 1):
        for z in (-1, 1):
            b.can((x * (w / 2 - 0.5), DECK, z * (d / 2 - 0.5)), (0.3, 0.35, 0.3), "lamp")
    z = -d / 2 - 4
    b.chamber((0, DECK - 0.2, z), (8, 3, 6), "hull", "inside")
    b.hatch((0, DECK, z + 3), (1.2, 2.1, 0.3), "inside", "steel")
    b.porthole((0, DECK + 0.8, z - 3), (4, 1.3, 0.3), "glass", "inside", kind="wide")
    b.box((w / 2 + 1.5, -0.3, -4), (3, 0.5, 4), "steel")                # (up out of the water)
    b.stairs((w / 2 + 0.75, 0.2, -8), (1.5, DECK - 0.2, 4), "steel", turn=180)
    return b


def den(name="deep", ship=(8.0, 4.0, 3.0, 9.0)):
    """What's under water to begin with: a hangar with a field in its door, a cabin and an airlock. ship: girth()."""
    b = hideout.plot(name)
    wide, up, tall, half = ship
    door = math.ceil(2 * (wide + hangaring.ROOM) + 2), math.ceil(tall + up + 2.5)
    turns = half < 14.0                                  # (a small one's turned in there; others back out)
    x = math.ceil(max(door[0] + 2, 2 * half + 5 if turns else 0))
    y, z = door[1] + 2, math.ceil(2 * half + 6)
    b.chamber((0, 0, 0), (x, y, z), "hull", "inside")
    b.hangar((0, 0.2, z / 2 - 0.1), (door[0], door[1], 0.6), "hull", "steel", kind="shielded")
    b.hatch((0, 0.2, -z / 2), (1.2, 2.1, 0.5), "inside", "steel")
    for e in (-1, 1):
        b.porthole((e * (x / 2), 1.6, 0), (min(6.0, z * 0.3), 1.6, 0.3), "glass", "inside", turn=90, kind="wide")
        for u in (-1, 1):                                # (lights, to find it by)
            b.can((e * (x / 2 - 0.5), y, u * (z / 2 - 0.5)), (0.4, 0.5, 0.4), "lamp")
        b.can((e * (door[0] / 2 + 0.6), 0.2, z / 2 + 0.25), (0.3, 1.2, 0.3), "lamp")
    c = -z / 2 - 3
    b.chamber((0, 0, c), (8, 3, 6), "hull", "inside")
    b.airlock((5.7, 0, c), (3.4, 2.8, 2.4), "hull", "inside")
    b.porthole((0, 0.9, c - 3), (4, 1.4, 0.3), "glass", "inside", kind="wide")
    return b


class Seaholds:
    """The part of a Scene that has to do with them."""
    moorings = ()

    # ------------------------------------------------------------------ which there are
    def _moor(self):
        """Those about, from what's kept; the same ones each time."""
        was, out = {k.key: k for k in self.moorings}, []
        for r in self._worked().values():
            d = r.get("base")
            sea = d.get("sea") if d else None
            if not sea or d["system"] != self.system or not 0 <= sea["body"] < len(self.space.bodies) - 1:
                continue
            key, body = tuple(r["key"]), self.space.bodies[sea["body"] + 1]
            k = was.get(key)
            if k is None or k.kept is not sea or k.body is not body:
                k = Mooring(key, body, sea)
            if ds.size(self.rel(k.at)) < KNOWN:
                out.append(k)
                if k.key not in was or k._legs is None:
                    self._shaped(k)
        self.moorings = out
        return out

    def _ask(self, body):
        """(what gives the height of the ground there)"""
        return lambda way: self.ground(body, way)[0] if self.ground is not None else -1e9

    def bed_of(self, k):
        """The sea floor round one, as what it has for a rock."""
        return Bed(k, self._ask(k.body))

    def _shaped(self, k):
        """How big it is, and where its pylons are, from what's built."""
        b = self.base_on(k)
        if b is None or not b.building.steps:
            k.size, k.legs, k._legs = 30.0, (), None
            return
        lo, hi = ([float(v) for v in e] for e in b.building.bounds)
        k.size = 2.0 * max(ds.size(tuple(max(-a, c) for a, c in zip(lo, hi))), 10.0)
        k.legs, k._legs = self._legs(k, b, lo, hi) if k.held else ((), True)

    def _legs(self, k, b, lo, hi):
        bed, out, mid = self.work_on(k), [], [(a + c) / 2 for a, c in zip(lo, hi)]
        sure = True
        long = [(c - a) / 2 for a, c in zip(lo, hi)]
        some = []                                        # (where there's something to be under)
        for i in range(-6, 7):
            for j in range(-6, 7):
                x, z = mid[0] + long[0] * i * 0.143, mid[2] + long[2] * j * 0.143
                hit = b.building.ray((x, lo[1] - 1.0, z), (0.0, 1.0, 0.0), hi[1] - lo[1] + 2.0)
                if hit is not None:
                    some.append((x, z, lo[1] - 1.0 + float(hit[0]) + 0.05))
        if not some:
            return (), True
        ends = lambda n: (-1, 0, 1) if long[n] > 40 else (-1, 1)         # noqa: E731
        for u in ends(0):
            for v in ends(2):
                if u == 0 == v:
                    continue
                x, z, top = max(some, key=lambda s: (s[0] - mid[0]) / long[0] * u + (s[1] - mid[2]) / long[2] * v -
                                0.3 * (not u) * abs(s[0] - mid[0]) / long[0] -
                                0.3 * (not v) * abs(s[1] - mid[2]) / long[2])
                foot = bed.floor(x, z)
                sure &= foot > -1e7
                if -1e7 < foot < lo[1] and all(math.hypot(x - o[0], z - o[1]) > 4 for o in out):
                    out.append((x, z, foot, top))
        return tuple(out), True if sure else None

    # ------------------------------------------------------------------ a new one
    def _sea_spot(self, kind):
        """(why not, the body's index, what's kept of one there) before your ship."""
        s = self.ship
        b = s.body
        if b is None or self.ground is None or s.height > OVER * 3:
            return "There's no sea here", None, None
        long = s.spec["long"]
        ahead = ds.add(s.ahead, s.n, -ds.dot(s.ahead, s.n))
        ahead = ds.unit(ahead, ds.unit(ds.cross(s.n, (0.3, 0.9, 0.2))))
        at = self.space.move(s.at, ds.mul(ahead, 30.0 + long * 1.6))
        n, high = b.up(at)
        q = ds.facing(ds.unit(ds.add(ds.mul(ahead, -1.0), n, ds.dot(ahead, n))), n)
        turned = ds.qabout(b.axis, -b.turned)
        d = {"kind": "floating" if kind == "floating" else "deep", "high": 0.0, "to": 0.0, "held": kind == "floor",
             "way": list(b.inside(n)), "q": list(ds.qunit(ds.qmul(turned, q))), "body": self.space.bodies.index(b) - 1}
        k = Mooring(("sea", self.system, d["body"], -1, 0), b, d)
        got = self.ground(b, b.inside(n))
        if got[0] < -1e8:
            return "Nothing's known of the ground here yet", None, None
        if got[2] is None or got[0] >= got[2]:
            return "There's no sea here", None, None
        bed = Bed(k, self._ask(b))
        size = max(16.0, long * 0.8)
        low, top = bed.rough(size, size + 6.0)
        least = LEAST[kind]
        if kind != "floating":
            least += sum(self.girth()[1:3])
        if top > -least:
            return f"The water's too shallow: it takes {least:.0f} m", None, None
        tall = sum(self.girth()[1:3]) + 5.0
        if kind == "deep":
            d["high"] = max(top + LEG, min(-LOW - tall, high))
        elif kind == "floor":
            if top - low > ROUGH:
                return "The sea floor's too rough here", None, None
            d["high"] = top + LEG
        d["to"] = d["high"]
        return "", d["body"], d

    def may_moor(self, kind="floating"):
        """Why there can't be a base on the sea before your ship, under it or on its floor, or ""."""
        return self._moorable(kind)[0]

    def _moorable(self, kind):
        s = self.ship
        if kind not in KINDS:
            return "There's no such thing", None, None
        if self.docked or self.suited or self.podded or self.landed or s.landed or self.tow is not None or \
                self.setting is not None or self.perched is not None or s.stride:
            return "From your ship, over the sea or in it", None, None
        if self.combat:
            return "Not while they're shooting", None, None
        if s.height > OVER:
            return "Lower, over the sea or in it", None, None
        if ds.size(s.vel) > FAST:
            return "Slower", None, None
        if not s.spec["lands"] or s.spec["size"] not in "SM":
            return "From a smaller ship: one that could use it", None, None
        why, i, d = self._sea_spot(kind)
        if why:
            return why, None, None
        at = s.body.above(s.body.outside(d["way"]), d["high"])
        if any(ds.size(self.space.look(at, k.at)) < APART + k.size / 2 for k in self.moorings):
            return f"There's one near: {APART:.0f} m apart, at least", None, None
        if any(p.kind == "town" and ds.size(self.space.look(at, p.at)) < 1200.0 for p in self.near):
            return "Too near the town", None, None
        if self.u.ship.cargo.get("construction", 0.0) < hideout.COST:
            return f"It takes {hideout.COST} t of construction supplies, in your ship", None, None
        return "", i, d

    def moor(self, kind="floating", name="", free=False):
        """One's begun before your ship, with room for her: its Mooring, or None."""
        why, i, d = self._moorable(kind)
        if why:
            if not free or "supplies" not in why:
                return None
            _, i, d = self._sea_spot(kind)
        if not free:
            c = self.u.ship
            c.cargo["construction"] -= hideout.COST
        n = 1 + max([r["key"][3] for r in self._worked().values() if r["key"][:3] == ["sea", self.system, i]],
                    default=0)
        key = ["sea", self.system, i, n, self.rng.randrange(1 << 30)]  # (a friend may begin one just now)
        name = name or self._sea_name(kind)
        wide, up, tall, half = self.girth()
        b = raft(name, half * 2, wide) if kind == "floating" else den(name, (wide, up, tall, half))
        from . import joinery
        self._worked()[name_of(tuple(key))] = {"key": key, "turn": 0.0, "mined": 0.0, "base": {
            "name": name, "at": [0.0, 0.0, 0.0], "q": [1.0, 0.0, 0.0, 0.0], "of": joinery.strip(b), "by": "",
            "spot": [0.0, 0.0, 0.0], "system": self.system, "sea": d}}
        self._moor()
        k = next(k for k in self.moorings if list(k.key) == key)
        self._stones[k.key] = k
        self.u.note("base", name)
        self.base_done(k)
        self.events.append(("moored", name))
        return k

    def _sea_name(self, kind):
        had = {r["base"]["name"] for r in self._worked().values() if r.get("base")}
        one = {"floating": "raft", "deep": "deep", "floor": "sea floor"}[kind]
        return next(n for n in (one, *(f"{one} {i}" for i in range(2, 999))) if n not in had)

    # ------------------------------------------------------------------ held, or let go; up and down
    def _ours(self, k):
        b = self.base_on(k)
        return b is not None and not b.by

    def may_hold(self, k):
        """Why there can't be pylons under one, or ""."""
        if not self._ours(k):
            return "It isn't yours"
        if k.held:
            return "It's held already"
        if k.moves:
            return "It's on its way"
        deep = -self.work_on(k).floor(0.0, 0.0)
        if deep > 1e7:
            return "Nothing's known of the ground here yet"
        if deep > PYLONS:
            return f"It's {deep:.0f} m down to the floor: they reach {PYLONS:.0f}"
        if self._sea_supplies() < HOLDS:
            return f"They take {HOLDS} t of construction supplies, in your ship"
        return ""

    def _sea_craft(self):
        m = self.walked if self.suited else None
        return self.u.craft(m.craft) if m is not None else None if self.suited else self.u.ship

    def _sea_supplies(self):
        c = self._sea_craft()
        return c.cargo.get("construction", 0.0) if c is not None else 0.0

    def hold(self, k, on=True):
        """Pylons go down from it, or are let go. Whether that was done."""
        if on and self.may_hold(k) or not on and not (self._ours(k) and k.held):
            return False
        if on:
            self._sea_craft().cargo["construction"] -= HOLDS
        k.kept["held"] = bool(on)
        self._shaped(k)
        self.send_base(k.key)
        self.events.append(("pylons", self.base_on(k).name, bool(on)))
        return True

    def depths(self, k):
        """(how low, how high) one under water can go."""
        b = self.base_on(k)
        lo, hi = b.building.bounds
        x, z = (max(abs(float(lo[n])), abs(float(hi[n]))) for n in (0, 2))
        _, top = self.work_on(k).rough(x, z)
        return top + k.high - float(lo[1]) + LEG, -LOW - float(hi[1])

    def may_sink(self, k, high=None):
        """Why one can't go up or down, or ""."""
        if not self._ours(k):
            return "It isn't yours"
        if k.floating:
            return "It floats"
        if k.held:
            return "Its pylons hold it"
        low, top = self.depths(k)
        if low < -1e7:
            return "Nothing's known of the ground here yet"
        if top - low < 1.0:
            return "There's no room to go up or down"
        return "" if high is None or low - 0.01 <= high <= top + 0.01 else "Not so far"

    def sink(self, k, high):
        """It goes to another depth, slowly: whether it's begun to."""
        if self.may_sink(k, high):
            return False
        k.kept["to"] = float(high)
        self.send_base(k.key)
        return True

    # ------------------------------------------------------------------ a while of it
    def _seas_step(self, dt):
        if self.moorings and self.dry:                   # (while the base has her, nothing else asks)
            self.ship.sea = self._swims = None
        for k in self.moorings:
            if k.moves:
                d = k.kept["to"] - k.high
                by = max(-SPEED * dt, min(SPEED * dt, d))
                m = self.walked                          # (a ship that waits in it goes along)
                b = self.base_on(k)
                if m is not None and b is not None and b.far(
                        ds.qback(k.q, self.space.look(k.at, m.ship.at))) < 1.0:
                    m.ship.at = m.ship.body.above(m.ship.n, m.ship.height + by)
                k.kept["high"] = k.kept["to"] if abs(d) <= abs(by) + 1e-9 else k.high + by
                if not k.moves:
                    if b is not None:
                        self.events.append(("sunk", b.name))

    @property
    def dry(self):
        """Whether your ship's in a hangar at sea, or you're in a room of one: there's no water about you."""
        if self.indoors and self.suited:
            return True
        got = self.hall() if self.moorings else None
        return got is not None and got[0].sea and self._seen_from(got[0], got[2])[0][2] < 0.0

    def sea_near(self, far=60.0):
        """The Mooring your ship (or you) is by, or None."""
        return next((k for k in self.moorings if (b := self.base_on(k)) is not None and
                     b.far(self.in_rock(k, ZERO)) < far), None)

    def breathes(self):
        """Whether there's air to breathe where you are, out of doors: over the sea, on a planet that has some."""
        s = self.ship
        b = s.body
        if b is None or b.star or b.thick(s.height) < AIRY or s.deep:
            return False
        kind = self.u.systems[self.system].bodies[self.space.bodies.index(b) - 1]["kind"]
        return kind in ("terran", "ocean", "jungle", "desert", "arid", "tundra", "ice", "city")

    # ------------------------------------------------------------------ what's hard about them
    def _sea_bumps(self, let):
        """Your ship against what's built, its pylons, and down on a deck."""
        s = self.ship
        if self.suited or self.podded or s.stride or self.setting is not None or self.perched is not None:
            return
        for k in self.moorings:
            b = self.base_on(k)
            if k is let or b is None or ds.size(self.rel(k.at)) > k.size + s.spec["long"] + 450.0:
                continue
            p = self.in_rock(k, ZERO)
            for x, z, low, top in k.legs:
                off = p[0] - x, 0.0, p[2] - z
                if low < p[1] < top and ds.size(off) < REACH + s.spec["long"] * 0.2:
                    n = ds.qturn(k.q, ds.mul(ds.unit(off, (1.0, 0.0, 0.0)), -1.0))
                    self._knock(k.at, max(0.0, ds.dot(s.vel, n)), n)
                    break
            if not (k.floating and self._comes_down(k, b, p)):
                self._walls(k, b)

    def _comes_down(self, k, b, p):
        """Flown down on a deck by hand: whether she's over one, and its to say what she meets."""
        from .perching import SOFT, _tall
        s, up = self.ship, ds.qturn(k.q, (0.0, 1.0, 0.0))
        tall = _tall(s)
        hit = b.building.ray(p, (0.0, -1.0, 0.0), tall + 6.0)
        if hit is None or p[1] - float(hit[0]) < 0.3:
            return False
        low, down = float(hit[0]) - tall, -ds.dot(s.vel, up)
        if low > 0.15:
            return down > ds.size(s.vel) * 0.5           # (else she flies against what stands there)
        ahead = ds.qback(k.q, s.ahead)
        flat = ds.unit((ahead[0], 0.0, ahead[2]), (0.0, 0.0, 1.0))
        if s.spec["lands"] and s.spec["size"] in "SM" and ds.dot(s.top, up) > 0.8 and -0.5 <= down < SOFT and \
                ds.size(s.vel) < SOFT * 1.3 and self._level(b, (p[0], p[1] - float(hit[0]), p[2]), flat):
            s.at = self.space.move(s.at, ds.mul(up, -low))
            s.q = ds.facing(ds.qturn(k.q, flat), up)
            self._stand_on(k)
        else:
            self._knock(self.space.move(s.at, ds.mul(up, -10.0)), max(0.0, down), ds.mul(up, -1.0))
        return True

    def _level(self, b, p, ahead):
        """Whether there's an even deck for her at a place, and nothing that stands on it in her way."""
        s = self.ship
        wide, up, tall, half = self.girth()
        side = (ahead[2], 0.0, -ahead[0])
        n, most = max(2, math.ceil(half / 3.0)), tall + up + 1.0
        for i in range(-n, n + 1):
            for j in (-1.0, -0.5, 0.0, 0.5, 1.0):
                feet = abs(j) <= 0.5 and abs(i) <= n * 0.8
                q = ds.add(ds.add(p, side, j * wide), ahead, half * i / n)
                hit = b.building.ray((q[0], q[1] + most, q[2]), (0.0, -1.0, 0.0), most + 0.4)
                high = most - float(hit[0]) if hit is not None else None
                if high is None and feet or high is not None and high > (0.4 if feet else 0.8):
                    return False
        return s.spec["lands"]

    def deck_near(self, far):
        """The floating one that's nearest, if it has a deck within so far of you; or None."""
        some = [(ds.size(self.rel(k.at)), i, k) for i, k in enumerate(self.moorings) if k.floating]
        best = min(some, default=None)
        return best[2] if best is not None and best[0] < far + best[2].size / 2 else None

    def deck_spot(self, k, near):
        """Where on a floating one your ship can stand, nearest to a place in its axes: (the place, up, 0), or None."""
        b = self.base_on(k)
        if b is None or not b.building.steps:
            return None
        lo, hi = ([float(v) for v in e] for e in b.building.bounds)
        taken = [q for q in self._spoken_for(k)]
        ahead = ds.qback(k.q, self.ship.ahead)
        flat = ds.unit((ahead[0], 0.0, ahead[2]), (0.0, 0.0, 1.0))
        ways = [(0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (-1.0, 0.0, 0.0)]
        ways.sort(key=lambda w: -ds.dot(w, flat))
        half, out = self.ship.spec["long"] / 2, []
        step = max(2.0, half / 4)
        nx, nz = (max(1, int((hi[n] - lo[n]) / step)) for n in (0, 2))
        for i in range(nx + 1):
            for j in range(nz + 1):
                x, z = lo[0] + (hi[0] - lo[0]) * i / nx, lo[2] + (hi[2] - lo[2]) * j / nz
                hit = b.building.ray((x, hi[1] + 1.0, z), (0.0, -1.0, 0.0), hi[1] + 1.0)
                if hit is None or hi[1] + 1.0 - float(hit[0]) < 0.5:     # (not in the water)
                    continue
                p = x, hi[1] + 1.0 - float(hit[0]), z
                if any(ds.size(ds.sub(p, q)) < r + half for q, r in taken):
                    continue
                room = min(x - lo[0], hi[0] - x, z - lo[2], hi[2] - z)
                out.append((math.hypot(p[0] - near[0], p[2] - near[2]) * 0.3 - min(room, half) * 2.0, p))
        for _, p in sorted(out)[:60]:
            for w in ways:
                if self._level(b, p, w):
                    return p, (0.0, 1.0, 0.0), w
        return None

    def over_deck(self, k, p, tall):
        """A place on the way down to one, clear over whatever stands on it."""
        b, r = self.base_on(k), self.ship.spec["long"] * 0.6
        lo, hi = b.building.bounds
        if all(float(lo[n]) - r < p[n] < float(hi[n]) + r for n in (0, 2)):
            return p[0], max(p[1], float(hi[1]) + tall + 2.0), p[2]
        return p[0], max(p[1], tall + 2.0), p[2]


def heard(d, bodies):
    """What a friend says of where a base is at sea, checked."""
    kind = str(d["kind"])
    num = [float(v) for v in (d["high"], d["to"], *d["way"], *d["q"])]
    if kind not in ("floating", "deep") or len(num) != 9 or not all(math.isfinite(v) for v in num) or \
            not all(-2e4 < v <= 0.0 for v in num[:2]) or not 0 <= int(d["body"]) < bodies or \
            ds.size(num[2:5]) < 0.5 or sum(v * v for v in num[5:]) < 0.5:
        raise ValueError("nowhere at sea")
    return {"kind": kind, "high": num[0], "to": num[1], "held": bool(d["held"]), "way": list(ds.unit(tuple(num[2:5]))),
            "q": list(ds.qunit(tuple(num[5:]))), "body": int(d["body"])}


__all__ = ["Bed", "KINDS", "Mooring", "PYLONS", "Seaholds", "den", "raft"]
