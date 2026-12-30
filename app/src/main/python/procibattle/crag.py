"""Cliffs to climb by hand, made of little cubes (a sixteenth of a metre): a wall from a seed, its ledges to rest on,
the holds that go up it, crystals off the way, and which parts of any of it fingers can close over. Nothing's drawn
here.

    from procibattle import crag
    c = crag.Crag({"seed": 4, "grade": 2, "rock": "sandstone", "tall": 18})
    c.solid                                     # [x, y, z] cubes; where[k] = c.corner + (x, y, z) * CELL, in metres
    c.mesh()                                    # all of it as one mesh: {"pos", "nor", "rock", "idx"}
    c.grip((0.3, 1.7, 0.1))                     # what a hand there can hold: a Grip (where, how long), or None
    c.top, c.shelves                            # how high it is, and [(how high, how far out)] to stand on
    c.climb()                                   # how high a chain of holds in reach of each other goes, from the ground

+x is right, looking at it, +y up and +z out of it towards you: at the ground its face is about z = 0. What can be held
is worked out from the cubes themselves: a lip of two cubes or more, or a crack a hand goes into. So whatever juts out
far enough does, not only the holds, and a lip only two cubes deep can't be held for long.

A plan is plain data: PLAN has every part of one, and what it is if left out. Holds, ledges, bumps and crystals are by
the seed until they're given: holds [[x, y, kind], ...] (HOLDS; where fingers go), ledges [y, ...], bumps [[x, y, how
wide, how far out], ...] (inward if less than 0), crystals [[x, y], ...]. problems(plan) says what's wrong with one,
and Crag.plan() is the one it has turned out to have, to change by hand.
"""
import math
from collections import namedtuple

import numpy as np

from .noise import rng_for

CELL = 1 / 16
PLAN = {"seed": 1, "rock": "granite", "grade": 2, "wide": 8.0, "tall": 14.0, "lean": None, "ledges": None,
        "bumps": None, "holds": None, "crystals": None}
GRADES = {1: "Gentle", 2: "Easy", 3: "Steady", 4: "Hard", 5: "Fierce"}
WIDE, TALL, LEAN = (4.0, 16.0), (4.0, 48.0), (-0.40, 0.25)      # the least and the most of each
MOST = {"holds": 600, "ledges": 16, "bumps": 40, "crystals": 30}
SHELF = 0.62                                    # how far the wall steps back at a ledge
BACK = 2.4                                      # and how much of its top there is to stand on

# a rock's cubes: four shades of it by 1 to 4, 5: what grows (or lies) on top, 6: a hold, chalked by many hands
ROCKS = {
    "granite": ((0.52, 0.51, 0.52), (0.60, 0.58, 0.57), (0.44, 0.43, 0.45), (0.55, 0.50, 0.47), (0.36, 0.45, 0.24),
                (0.86, 0.85, 0.82)),
    "sandstone": ((0.76, 0.52, 0.34), (0.84, 0.62, 0.42), (0.66, 0.40, 0.26), (0.80, 0.56, 0.32), (0.62, 0.58, 0.34),
                  (0.96, 0.87, 0.74)),
    "limestone": ((0.80, 0.78, 0.72), (0.88, 0.86, 0.80), (0.68, 0.67, 0.63), (0.76, 0.70, 0.60), (0.42, 0.52, 0.28),
                  (0.98, 0.95, 0.86)),
    "basalt": ((0.25, 0.26, 0.29), (0.32, 0.32, 0.35), (0.19, 0.20, 0.23), (0.30, 0.27, 0.26), (0.34, 0.42, 0.22),
               (0.74, 0.74, 0.72)),
    "ice": ((0.66, 0.80, 0.92), (0.78, 0.89, 0.97), (0.52, 0.70, 0.86), (0.70, 0.84, 0.90), (0.95, 0.97, 1.00),
            (0.98, 0.93, 0.80)),
}
# what a hold is: how wide, high and deep in cubes; deep is less than 0 for those that go into the wall
HOLDS = {"jug": (6, 3, 4), "rail": (18, 2, 3), "crimp": (5, 1, 2), "horn": (3, 5, 5), "pocket": (4, 3, -4),
         "crack": (2, 14, -5)}
NAMES = {"jug": "A good big one", "rail": "A rail", "crimp": "A small edge", "horn": "A horn", "pocket": "A pocket",
         "crack": "A crack"}
# by grade: how far up and across the next hold is, how likely one more beside it, how the wall leans, and what they are
_WAYS = {1: ((0.26, 0.38), 0.24, 0.75, -0.22, {"jug": 6, "rail": 3, "horn": 1}),
         2: ((0.32, 0.46), 0.32, 0.50, -0.12, {"jug": 5, "rail": 2, "horn": 1, "pocket": 1, "crack": 1}),
         3: ((0.38, 0.54), 0.40, 0.30, -0.04, {"jug": 4, "rail": 1, "horn": 1, "pocket": 2, "crack": 1, "crimp": 2}),
         4: ((0.46, 0.62), 0.46, 0.16, 0.03, {"jug": 3, "rail": 1, "pocket": 2, "crack": 1, "crimp": 4}),
         5: ((0.52, 0.68), 0.50, 0.08, 0.09, {"jug": 2, "pocket": 2, "horn": 1, "crimp": 6})}
REACH, STANDING = 0.98, 2.0                     # from a hold to the next, for climb(); and from a floor to the first
TOUCH = 0.13                                    # how near a hand has to be
LONG = (0.0, 9.0, math.inf)                     # seconds a hand can hang from: nothing, a small edge, a good hold

Grip = namedtuple("Grip", "at long")            # where it is (metres), and for how many seconds a hand can hang by it


def problems(plan):
    """What's wrong with a plan: a list of lines."""
    p, out = {**PLAN, **plan}, []
    out += [f"unknown part {k!r}" for k in plan if k not in PLAN]
    if p["rock"] not in ROCKS:
        out.append(f"rock should be one of {tuple(ROCKS)}")
    if p["grade"] not in GRADES:
        out.append("grade should be 1 to 5")
    for k, (lo, hi) in (("wide", WIDE), ("tall", TALL), ("lean", LEAN)):
        v = p[k]
        if not (v is None and k == "lean") and not (_number(v) and lo <= v <= hi):
            out.append(f"{k} should be {lo:g} to {hi:g}")
    if out:
        return out
    x, y = p["wide"] / 2, p["tall"]
    for k, n in (("holds", 3), ("ledges", 0), ("bumps", 4), ("crystals", 2)):
        rows = p[k]
        if rows is None:
            continue
        if not isinstance(rows, (list, tuple)) or len(rows) > MOST[k]:
            out.append(f"{k} should be a list of {MOST[k]} at the most")
            continue
        for i, row in enumerate(rows):
            if n == 0:
                if not (_number(row) and 1.5 <= row <= y - 1.0):
                    out.append(f"ledge {i + 1} should be 1.5 to {y - 1.0:g} m up")
            elif not isinstance(row, (list, tuple)) or len(row) != n or not all(
                    _number(v) for v in (row[:2] if k == "holds" else row)):
                out.append(f"{k[:-1]} {i + 1} should be {n} things")
            elif not (abs(row[0]) <= x and 0 <= row[1] <= y):
                out.append(f"{k[:-1]} {i + 1} isn't on the wall")
            elif k == "holds" and row[2] not in HOLDS:
                out.append(f"hold {i + 1} should be one of {tuple(HOLDS)}")
            elif k == "bumps" and not (0.2 <= row[2] <= 6 and abs(row[3]) <= 1.5):
                out.append(f"bump {i + 1} should be 0.2 to 6 m wide, and 1.5 m out or in at the most")
    return out


def _number(v):
    return isinstance(v, (int, float, np.number)) and not isinstance(v, bool) and math.isfinite(v)


def _waves(rng, x, y, size, octaves=3):
    """Smooth noise about -1 to 1 at places x[:, None], y[None] (metres), its lumps about so big."""
    out, most = 0.0, 0.0
    for k in range(octaves):
        s, a = size / 2**k, 0.5**k
        u, v = x / s, y / s
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        g = rng.uniform(-1, 1, (i.max() - i.min() + 2, j.max() - j.min() + 2))
        i, j, u, v = i - i.min(), j - j.min(), u - np.floor(u), v - np.floor(v)
        u, v = (u * u * (3 - 2 * u))[:, None], (v * v * (3 - 2 * v))[None]
        a00, a10, a01, a11 = g[i][:, j], g[i + 1][:, j], g[i][:, j + 1], g[i + 1][:, j + 1]
        out, most = out + a * ((a00 * (1 - u) + a10 * u) * (1 - v) + (a01 * (1 - u) + a11 * u) * v), most + a
    return out / most * 1.6


class Crag:
    """See the module's doc. face[x, y]: how far out the wall comes, in cubes, before its holds are put on it."""

    def __init__(self, plan=None):
        self.p = p = {**PLAN, **(plan or {})}
        wrong = problems(p)
        if wrong:
            raise ValueError("; ".join(wrong))
        p["wide"], p["tall"] = (round(p[k] * 2) / 2 for k in ("wide", "tall"))       # (to the half metre)
        self.rock, self.grade, self.top = p["rock"], p["grade"], float(p["tall"])
        self.nx, self.ny = round(p["wide"] / CELL), round(p["tall"] / CELL)
        self.lean = _WAYS[self.grade][3] if p["lean"] is None else float(p["lean"])
        self.ledges = self._ledges() if p["ledges"] is None else sorted(float(y) for y in p["ledges"])
        self._shape()
        self.route, self.crystals, bare = [], [], (self.solid, self.stuff)
        for self._try in range(12):             # (now and then the rock's in the way of the first way up it)
            self.solid, self.stuff = (q.copy() for q in bare)
            if p["holds"] is None:
                self.crystals, self.route = [], self._route()
                self.holds = [[round(float(x), 3), round(float(y), 3), k] for x, y, k in self.route + self._more()]
                self.crystals = [[round(float(x), 2), round(float(y), 2)] for x, y in self.crystals]
            else:
                self.holds = [[float(x), float(y), k] for x, y, k in p["holds"]]
            self._carve()
            self._find()
            if p["holds"] is not None or self.climb() >= self.top:
                break
        if p["crystals"] is not None:
            self.crystals = [[float(x), float(y)] for x, y in p["crystals"]]

    def _rng(self, what):
        return rng_for("crag", self.p["seed"], what)

    def plan(self):
        """The plan it has, with nothing left to the seed but the lie of the rock."""
        return {**self.p, "lean": self.lean, "ledges": list(self.ledges), "holds": [list(h) for h in self.holds],
                "bumps": [list(b) for b in self.bumps], "crystals": [list(c) for c in self.crystals]}

    # ------------------------------------------------------------------ the wall
    def _ledges(self):
        rng, out, y = self._rng("ledges"), [], 0.0
        while True:
            y += rng.uniform(4.0, 5.4)
            if y > self.top - 3.0:
                return out
            out.append(round(round(y / CELL) * CELL, 4))

    def _shape(self):
        rng, p = self._rng("face"), self.p
        x = (np.arange(self.nx) + 0.5) * CELL - p["wide"] / 2
        y = (np.arange(self.ny) + 0.5) * CELL
        steps = np.searchsorted(np.array(self.ledges, float), y, side="right")
        floors = np.array([0.0, *self.ledges])
        out = y * min(self.lean, 0.0) - SHELF * steps
        if self.lean > 0:                       # leaning out, from each ledge afresh
            out = out + (y - floors[steps]) * self.lean
        out = np.repeat(out[None], self.nx, 0)
        rough = {"basalt": 0.22, "ice": 0.26, "limestone": 0.34, "sandstone": 0.28, "granite": 0.38}[self.rock]
        calm = np.clip(np.min(np.abs(y[:, None] - np.array([-9.0, *self.ledges])[None]), 1) / 0.6, 0.25, 1)
        out = out + _waves(rng, x, y, 2.6) * rough * calm
        if self.rock == "basalt":               # columns, side by side
            edges = np.cumsum(rng.uniform(0.35, 0.65, int(p["wide"] / 0.35) + 2)) - p["wide"] / 2
            k = np.searchsorted(edges, x)
            near = np.abs(x - np.concatenate([[-99.0], edges])[k]), np.abs(x - np.concatenate([edges, [99.0]])[k])
            out = out + (rng.uniform(-0.05, 0.05, len(edges) + 1)[k] - 0.06 * (np.minimum(*near) < CELL))[:, None]
        elif self.rock in ("sandstone", "limestone"):    # beds, one on another: a cube in or out, no more
            beds = np.cumsum(rng.uniform(0.2, 0.7, int(self.top / 0.2) + 2))
            out = out + (rng.uniform(-0.03, 0.03, len(beds) + 1)[np.searchsorted(beds, y)])[None]
        self.bumps = [list(map(float, b)) for b in p["bumps"]] if p["bumps"] is not None else []
        if p["bumps"] is None:
            lots = self._rng("bumps")
            for _ in range(int(self.top * p["wide"] / 26)):
                big = lots.uniform(0.7, 1.6)
                b = (lots.uniform(-0.45, 0.45) * p["wide"], lots.uniform(0.5, self.top - 1), big,
                     big * lots.uniform(-0.16, 0.20))
                self.bumps.append([round(float(v), 2) for v in b])
        for bx, by, big, far in self.bumps:
            d = np.hypot(x[:, None] - bx, y[None] - by) / big
            out = out + far * np.clip(1.0 - d * d, 0, 1)**1.5
        # what's worn doesn't step far at once, but at a ledge: only holds and ledges have an edge
        face = np.round(out / CELL).astype(int)
        for j in range(self.ny - 2, -1, -1):
            if steps[j + 1] == steps[j]:
                face[:, j] = np.minimum(face[:, j], face[:, j + 1] + 1)
        for q in range(1, len(floors) + 1):     # ledges are level all along
            j = round((floors[q] if q < len(floors) else self.top) / CELL) - 1
            face[:, j] = np.maximum(face[:, j], face[:, max(0, j - 3)])
        self._low = int(face.min()) - round(BACK / CELL)
        self.face = face - self._low
        deep = int(self.face.max()) + 8
        self.corner = np.array([-p["wide"] / 2, 0.0, self._low * CELL])
        self.solid = np.arange(deep)[None, None] < self.face[:, :, None]
        self.stuff = np.zeros(self.solid.shape, np.uint8)
        blotch = _waves(rng, x, y * 1.6, 1.4)
        shade = 1 + (blotch > 0.25) + 2 * (_waves(rng, x, y, 0.8, 2) > 0.42)
        if self.rock in ("sandstone", "limestone"):
            wavy = y[None] + 0.25 * _waves(rng, x, y, 3.0)
            cuts = np.cumsum(rng.uniform(0.15, 0.9, int(self.top / 0.15) + 9))
            shade = rng.integers(1, 5, len(cuts) + 1)[np.searchsorted(cuts, wavy + 0.5)]
        self.stuff[:] = np.minimum(shade, 4)[:, :, None]
        grows = _waves(rng, x, np.arange(deep) * CELL, 0.7)
        up = np.flatnonzero(np.isin(np.arange(1, self.ny + 1), [round(f / CELL) for f in floors[1:]]))
        for j in (*up, self.ny - 1):
            self.stuff[:, j][grows > (-9 if j == self.ny - 1 else 0.05)] = 5

    def out(self, x, y):
        """How far out the wall is there (metres), under any hold."""
        i = min(self.nx - 1, max(0, int((x - self.corner[0]) / CELL)))
        j = min(self.ny - 1, max(0, int(y / CELL)))
        return float((self.face[i, j] + self._low) * CELL)

    @property
    def shelves(self):
        """[(how high, how far out its edge is)] of what there is to stand on, up to the top."""
        return [(y, self.out(0.0, y - CELL)) for y in (*self.ledges, self.top)]

    # ------------------------------------------------------------------ its holds
    def _pick(self, rng):
        kinds = _WAYS[self.grade][4]
        w = np.array(list(kinds.values()), float)
        return list(kinds)[rng.choice(len(w), p=w / w.sum())]

    def _route(self):
        rng, (up, side, _, _, _) = self._rng(("route", self._try)), _WAYS[self.grade]
        out, edge = [], self.p["wide"] / 2 - 0.7
        x, way, low = rng.uniform(-0.4, 0.4) * edge, rng.choice((-1, 1)), 0.0
        for top in (*self.ledges, self.top):
            y, hand = low + rng.uniform(1.25, 1.45), 1
            x = float(np.clip(x + rng.uniform(-1, 1), -edge, edge))
            while y < top - 0.30:
                out.append([x + hand * 0.12, y, self._pick(rng)])
                rise = rng.uniform(*up)
                y += rise
                if rng.random() < 0.12:
                    way = -way
                x += way * min(rng.uniform(0.0, side), math.sqrt(0.86**2 - rise**2) - 0.24)
                if abs(x) > edge:
                    x, way = math.copysign(edge, x), -way
                hand = -hand
            low = top
        return out

    def _more(self):
        """Holds beside those of the way up, and the ones that go to a crystal."""
        rng, extra = self._rng("more"), _WAYS[self.grade][2]
        out, edge = [], self.p["wide"] / 2 - 0.4
        put = [(x, y) for x, y, _ in self.route]

        def free(x, y):
            return abs(x) < edge and 0.5 < y < self.top - 0.4 and all(
                abs(x - a) > 0.40 or abs(y - b) > 0.22 for a, b in put) and all(
                    not -0.55 < y - f < 0.25 for f in self.ledges)

        def add(x, y, kind):
            if free(x, y):
                put.append((x, y))
                out.append([x, y, kind])
                return True
            return False

        for x, y, _ in self.route:
            for s in (-1, 1):
                if rng.random() < extra:
                    add(x + s * rng.uniform(0.42, 0.62), y + rng.uniform(-0.18, 0.18), self._pick(rng))
        for n in range(max(1, round(self.top / 6))):
            for _ in range(30):
                x, y, _ = self.route[rng.integers(len(self.route))]
                s = -1 if x > 0 else 1
                far = rng.uniform(1.2, 1.9)
                if y < 2.0 or not free(x + s * far, y) or any(
                        math.dist((x + s * far, y), c) < 2 for c in self.crystals):
                    continue
                for k in range(1, 4):
                    add(x + s * far * k / 3, y + rng.uniform(-0.12, 0.12) - 0.25 * (k == 3), "jug")
                self.crystals.append([x + s * far, y + 0.22])
                break
        return out

    def _carve(self):
        for x, y, kind in self.holds:
            w, h, d = HOLDS[kind]
            i = round((x - self.corner[0]) / CELL - w / 2)
            j = round(y / CELL) - (h if d > 0 else h // 2 if w < 3 else 0)
            i, j = min(max(0, i), self.nx - w), min(max(1, j), self.ny - h - 1)
            at = slice(i, i + w)
            k = int(np.median(self.face[at, j:j + h]))
            if d > 0:                           # it juts out, and tapers underneath
                for q in range(h):
                    out = d if q == h - 1 else max(1, round(d * (q + 1.5) / (h + 0.5)))
                    self.solid[at, j + q, :k + out] = True
                    self.stuff[at, j + q, max(0, k - 1):k + out] = 6
                self.solid[at, j + h:j + h + 3, k:] = False
                if kind in ("jug", "horn"):     # no sharp corners
                    for q in (i, i + w - 1):
                        self.solid[q, j:j + h, k + d - 1:] = False
            else:
                self.stuff[max(0, i - 1):i + w + 1, j - 1:j + h + 1, k + d - 1:] = 6
                self.solid[at, j:j + h, k + d:] = False
                self.solid[at, j - 1, k + d:k] = True
        self.stuff[~self.solid] = 0

    # ------------------------------------------------------------------ what fingers can close over
    def _find(self):
        s = np.pad(self.solid, ((2, 2), (1, 3), (2, 2)))
        s[2:-2, 0] = True
        mid = slice(2, -2), slice(1, -3), slice(2, -2)

        def at(dx, dy, dz):
            return s[2 + dx:s.shape[0] - 2 + dx, 1 + dy:s.shape[1] - 3 + dy, 2 + dz:s.shape[2] - 2 + dz]

        here = s[mid]
        # a lip: rock with nothing over it or in front, and that goes two cubes back
        lip = here & ~at(0, 0, 1) & ~at(0, 1, 0) & ~at(0, 2, 0) & ~at(0, 1, -1) & at(0, 0, -1) & ~at(0, 1, 1)
        deep = lip & ~at(0, 1, -2)
        # a crack: nothing here, open to the front, rock close on both sides
        crack = ~here & ~at(0, 0, 1) & ~at(0, 0, -1) & ~at(0, 1, 0) & ~at(0, -1, 0) & at(-1, 0, 0) & \
            (at(1, 0, 0) | at(2, 0, 0) & ~at(1, 0, 0))
        crack[[0, -1]] = False
        cells = np.argwhere(lip | crack)
        good = (deep | crack)[tuple(cells.T)]
        self.grips = self.corner + (cells + (0.5, 1.0, 0.5)) * CELL
        cut = ~lip[tuple(cells.T)]
        self.grips[cut, 1] -= CELL / 2
        self.good = good
        self._near = {}
        for n, key in enumerate(map(tuple, np.floor(self.grips / 0.25).astype(int))):
            self._near.setdefault(key, []).append(n)

    def grip(self, p, far=TOUCH):
        """What a hand at p can hold: the nearest Grip within so far, or None."""
        p = np.asarray(p, float)
        lo, hi = np.floor((p - far) / 0.25).astype(int), np.floor((p + far) / 0.25).astype(int)
        some = [n for x in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1) for z in range(lo[2], hi[2] + 1)
                for n in self._near.get((x, y, z), ())]
        if not some:
            return None
        some = np.array(some)
        d = np.linalg.norm(self.grips[some] - p, axis=1)
        good = self.good[some]
        d = d - 0.03 * good                     # (a good one, of two about as near)
        n = int(d.argmin())
        return Grip(self.grips[some[n]].copy(), LONG[2 if good[n] else 1]) if d[n] <= far else None

    def climb(self, reach=REACH):
        """How high hands get, from the ground and from hold to hold (metres): its top, if it can be climbed."""
        cells = np.unique(np.round(self.grips / 0.2).astype(int), axis=0) * 0.2
        if not len(cells):
            return 0.0
        floors = [(0.0, None), *((y, None) for y in self.ledges)]
        got = cells[:, 1] <= STANDING
        new = got.copy()
        while new.any():
            a, more = cells[new], np.zeros(len(cells), bool)
            for k in range(0, len(a), 256):
                more |= (((cells[None] - a[k:k + 256, None])**2).sum(2) <= reach * reach).any(0)
            for y, _ in floors[1:]:             # up on a ledge you stand, and reach higher
                if (a[:, 1] > y - 0.25).any():
                    more |= (cells[:, 1] > y) & (cells[:, 1] <= y + STANDING)
            new = more & ~got
            got |= new
        if not got.any():
            return 0.0
        high = float(cells[got, 1].max())
        return self.top if high >= self.top - 0.25 else high

    # ------------------------------------------------------------------ to draw it, and to bump into it
    def mesh(self, wide=0.0006):
        """All its faces as one mesh, as few and as big as they can be: {"pos": (n, 3) metres, "nor": (n, 3), "rock":
        (n,) which of a rock's six colours less one, "idx": (m, 3)}. wide: how much each laps over the next (metres),
        so nothing shows between them."""
        return greedy(self.stuff, self.corner, CELL, wide)

    def air(self, step=2, sun=(0.35, 0.8, 0.5)):
        """How open to the sky each place is, and to the sun, a cube of `step` at a time: uint8 [x, y, z, 2]; its
        first corner is at self.corner."""
        n = [math.ceil(q / step) for q in self.solid.shape]
        s = np.zeros([q * step for q in n], np.float32)
        s[tuple(slice(0, q) for q in self.solid.shape)] = self.solid
        s = s.reshape(n[0], step, n[1], step, n[2], step).mean((1, 3, 5))
        shut = np.zeros_like(s)
        for r, w in ((1, 0.40), (3, 0.35), (6, 0.25)):
            b = np.pad(s, r + 1, mode="edge")
            b[:, :, -r - 1:] = 0
            b[:, -r - 1:] = 0
            for axis in range(3):
                c = np.cumsum(b, axis)
                b = np.take(c, np.arange(2 * r + 1, c.shape[axis]), axis) - np.take(
                    c, np.arange(0, c.shape[axis] - 2 * r - 1), axis)
            b = b / (2 * r + 1)**3
            shut += w * b[tuple(slice(0, q) for q in n)]
        way = np.asarray(sun, float) / np.linalg.norm(sun)
        light, far = np.ones_like(s), 1.0
        while far < 28:                         # the shadow of what's between here and the sun
            d = np.round(way * far).astype(int)
            src = tuple(slice(max(0, k), q + min(0, k)) for k, q in zip(d, n))
            dst = tuple(slice(max(0, -k), q + min(0, -k)) for k, q in zip(d, n))
            if any(q.stop <= q.start for q in src):
                break
            light[dst] *= 1.0 - np.clip(s[src] * 1.2 - 0.1, 0, 1) * (0.55 if far < 2 else 0.8)
            far += 1.0 + far * 0.08
        light[:, -1][s[:, -1] > 0] = 1.0        # (what's under the very top's cubes is for the top itself: open sky)
        shut[:, -1][s[:, -1] > 0] = 0.1
        out = np.stack([np.clip(1.25 - 1.15 * shut, 0, 1), light], -1)
        return np.round(out * 255).astype(np.uint8)


_FACES = [(0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)]


def greedy(stuff, corner=(0.0, 0.0, 0.0), cell=1.0, wide=0.0, sides=_FACES):
    """The faces that show of a box of cubes [x, y, z] (0: nothing there), those alike and side by side made one: see
    Crag.mesh. For any voxels, not only a crag's. sides: which ways' faces: (axis, 1 or -1)."""
    stuff = np.asarray(stuff)
    pos, nor, rock, idx, n = [], [], [], [], 0
    for axis, way in sides:
        a = np.moveaxis(stuff, axis, 0)         # [layer, u, v]
        there = a > 0
        hid = np.zeros_like(there)
        if way > 0:
            hid[:-1] = there[1:]
        else:
            hid[1:] = there[:-1]
        m = np.where(there & ~hid, a, 0)
        cut = np.pad(m, ((0, 0), (0, 0), (1, 1)))
        ends = cut[:, :, 1:] != cut[:, :, :-1]  # where something else begins, along v
        layer, u, v = np.nonzero(ends)
        kind = cut[layer, u, v + 1]
        v1 = np.append(v[1:], 0)
        got = kind > 0
        layer, u, v, v1, kind = (q[got].astype(np.int64) for q in (layer, u, v, v1, kind))
        if not len(u):
            continue
        order = np.lexsort((u, kind, v1, v, layer))          # and the same run in the next u goes on with it
        layer, u, v, v1, kind = (q[order] for q in (layer, u, v, v1, kind))
        first = np.ones(len(u), bool)
        first[1:] = (layer[1:] != layer[:-1]) | (v[1:] != v[:-1]) | (v1[1:] != v1[:-1]) | (kind[1:] != kind[:-1]) | (
            u[1:] != u[:-1] + 1)
        at = np.flatnonzero(first)
        last = np.append(at[1:], len(u)) - 1
        u0, u1 = u[at], u[last] + 1
        layer, v0, v1, kind = layer[at] + (way > 0), v[at], v1[at], kind[at]
        e = wide / cell
        quad = np.zeros((len(at), 4, 3))
        others = [q for q in range(3) if q != axis]
        quad[:, :, axis] = layer[:, None]
        quad[:, :, others[0]] = np.stack([u0 - e, u1 + e, u1 + e, u0 - e], 1)
        quad[:, :, others[1]] = np.stack([v0 - e, v0 - e, v1 + e, v1 + e], 1)
        flip = (way > 0) == (axis == 1)         # (which way round they're wound: outside to the front)
        order = np.array((0, 2, 1, 0, 3, 2) if flip else (0, 1, 2, 0, 2, 3))
        normal = np.zeros(3)
        normal[axis] = way
        pos.append(quad.reshape(-1, 3))
        nor.append(np.repeat(normal[None], len(at) * 4, 0))
        rock.append(np.repeat(kind - 1, 4))
        idx.append((n + np.arange(len(at))[:, None] * 4 + order).reshape(-1, 3))
        n += len(at) * 4
    if not n:
        return {"pos": np.zeros((0, 3), np.float32), "nor": np.zeros((0, 3), np.float32),
                "rock": np.zeros(0, np.uint8), "idx": np.zeros((0, 3), np.uint32)}
    return {"pos": (np.concatenate(pos) * cell + np.asarray(corner, float)).astype(np.float32),
            "nor": np.concatenate(nor).astype(np.float32), "rock": np.concatenate(rock).astype(np.uint8),
            "idx": np.concatenate(idx).astype(np.uint32)}
