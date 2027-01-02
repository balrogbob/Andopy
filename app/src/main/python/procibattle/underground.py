"""What's under the ground of procibattle.outland's planets: pits dug with the cutter, caves whose rooms and passages
go down into the rock, and diggings of your own, that begin where a pit gets deep. Rules and shapes only. Needs numpy.

    land.pit(direction)                                  # the ground's lower there: what came of it, or ""
    land.go_under(site); land.cave; land.come_up()       # a cave you're in: a Cave, or None
    c = Cave(seed)                                       # rock with rooms in it, in a box of its own (metres)
    c.floor(x, y, z)                                     # the floor under a place, or None
    c.dig((x, y, z), 1.4)                                # more of it's air: how much rock that was (cubic metres)
    for k in c.chunks: c.arrays(k)                       # a piece of its walls, for a renderer (hifi.geo's arrays)
    c.stale                                              # the pieces that have changed since they were asked for

A cave's rock is a grid of numbers: how many metres it is to the wall, more than nothing in the air. So it can be dug
into anywhere, and holds you up, stops you and is drawn from the same thing. While you're in one, land.high() and all
that rests on it (creatures, veins, things) go by its floors.
"""
import math
import random

import numpy as np

from . import deepspace as ds

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
CELL, SPAN, HIGH = 0.8, (152, 48, 152), 15.0  # metres; cells across, up and along; metres from the way in to the roof
CHUNK = 19  # cells a side of what's drawn at once (up, the whole of it)
CELL_CAVE = 1700.0  # metres: there's a cave in about half of the squares so big
CRATERS = 80  # as many are kept of each planet
COOLS = 900.0  # seconds till a battlefield's a third as bad (six hours of the game's)
PIT, DEEP = 0.55, 5.0  # what one bite of the cutter takes off the ground, and how deep before it's a way down
PITS, DUG = 260, 1400  # how many are kept, a planet and a cave
NAMES = ["Hollow", "Drip", "Long Dark", "Gullet", "Sink", "Quiet Hall", "Crooked Stair", "Cold Mouth", "Echo", "Warren"]
SOIL = {  # what comes out of the ground, dug
    "desert": "silica", "ice": "ice", "tundra": "ice", "city": "scrap"
}


def _noise(shape, cells, rng):
    """Smooth lumps, about -1 to 1, so many cells across."""
    n = [int(math.ceil(s / cells)) + 2 for s in shape]
    a = rng.normal(size=n)
    for ax, s in enumerate(shape):
        x = np.arange(s) / cells
        i = x.astype(int)
        t = x - i
        t = (t * t * (3 - 2 * t)).reshape([-1 if k == ax else 1 for k in range(3)])
        a = np.take(a, i, ax) * (1 - t) + np.take(a, i + 1, ax) * t
    return a * 0.7


class Cave:
    """See the module doc. own: diggings, that begin as one small room. dug: [[x, y, z, r]], what's been dug before."""

    def __init__(self, seed, own=False, dug=()):
        self.seed, self.own = seed, own
        self.long = tuple(n * CELL for n in SPAN)
        r = random.Random(f"cave-{seed}")
        self.way_in = (self.long[0] / 2, self.long[1] - HIGH, 9.0 if not own else self.long[2] / 2)
        self.rooms, self.ways = self._plan(r)
        self.f = self._rock(np.random.default_rng(r.randrange(1 << 30)))
        self.chunks = [(i, j) for i in range(SPAN[0] // CHUNK) for j in range(SPAN[2] // CHUNK)]
        self.stale = set(self.chunks)
        self.dug = []
        for q in dug:
            self.dig(q[:3], q[3])

    def _plan(self, r):
        """Rooms, [(x, floor, z, radius, height)], from the way in to the deepest; and which lead to which."""
        x, y, z = self.way_in
        if self.own:
            return [(x, y, z, 2.6, 2.7)], []
        rooms, ways, a = [(x, y, z, 4.6, 4.0)], [], 0.0

        def clear(i, q, j=-1):
            """Whether a way from a room to another crosses no other room, nor another way (that would be a pitfall)."""
            p = rooms[i]
            n = int(math.hypot(q[0] - p[0], q[2] - p[2]))
            line = [(p[0] + (q[0] - p[0]) * t / n, p[2] + (q[2] - p[2]) * t / n) for t in range(n + 1)]
            some = [v for v in line if math.hypot(v[0] - p[0], v[1] - p[2]) > p[3] + 1]
            if any(math.hypot(v[0] - o[0], v[1] - o[2]) < o[3] + 6 for k, o in enumerate(rooms) if k not in (i, j)
                   for v in line):
                return False
            for a, b, _ in ways:
                u, w = rooms[a], rooms[b]
                for t in range(31):
                    e = u[0] + (w[0] - u[0]) * t / 30, u[2] + (w[2] - u[2]) * t / 30
                    if any(math.hypot(e[0] - o[0], e[1] - o[2]) < o[3] + 1 for o in (p, q)):
                        continue
                    if any(math.dist(e, v) < 7 for v in some):
                        return False
            return True

        for i in range(r.randrange(6, 10)):
            for t in range(40):
                j = len(rooms) - 1 if t < 20 else r.randrange(len(rooms))
                q = rooms[j]
                big = r.uniform(4.0, 7.5) if r.random() < 0.75 else r.uniform(9.0, 13.0)
                b = a + r.uniform(-1.2, 1.2) if t < 20 else r.uniform(-math.pi, math.pi)
                far = q[3] + big + r.uniform(5.0, 14.0)
                p = q[0] + math.sin(b) * far, q[2] + math.cos(b) * far
                if min(p[0], p[1], self.long[0] - p[0], self.long[2] - p[1]) < big + 3 or any(
                        math.hypot(p[0] - o[0], p[1] - o[2]) < o[3] + big + 3 for o in rooms):
                    continue
                if not clear(j, (p[0], 0.0, p[1], big)):
                    continue
                low = max(2.5, q[1] - r.uniform(0.0, 0.42) * (far - q[3] - big))
                rooms.append((p[0], low, p[1], big, min(self.long[1] - low - 2, big * r.uniform(0.7, 1.1) + 2.0)))
                ways.append((j, len(rooms) - 1, r.uniform(2.0, 2.8)))
                a = b
                break
        for i in range(len(rooms)):  # a way round or two
            for j in range(i + 2, len(rooms)):
                p, q = rooms[i], rooms[j]
                gap = math.hypot(p[0] - q[0], p[2] - q[2]) - p[3] - q[3]
                if gap < 12 and abs(p[1] - q[1]) < 0.4 * gap and r.random() < 0.5 and not any(
                        {i, j} == {a, b} for a, b, _ in ways) and clear(i, q, j):
                    ways.append((i, j, 2.0))
        return rooms, ways

    def _rock(self, rng):
        nx, ny, nz = SPAN
        f = np.full(SPAN, -3.0, np.float32)
        X, Y, Z = (np.arange(n) * CELL for n in SPAN)
        lumps = (_noise(SPAN, 5.0, rng) * 0.75 + _noise(SPAN, 2.2, rng) * 0.22).astype(np.float32)

        def part(lo, hi, shape, rough=0.9):
            at = tuple(slice(max(0, int(a / CELL)), min(n, int(b / CELL) + 2)) for a, b, n in zip(lo, hi, SPAN))
            x, y, z = X[at[0]][:, None, None], Y[at[1]][None, :, None], Z[at[2]][None, None, :]
            v, floor = shape(x, y, z)
            n = lumps[at]
            f[at] = np.maximum(f[at], np.minimum(v + n * rough, floor + n * 0.22))

        for x0, y0, z0, r, h in self.rooms:
            def room(x, y, z):
                d = np.sqrt(((x - x0) / r)**2 + ((y - y0) / h)**2 + ((z - z0) / r)**2)
                return (1.0 - d) * min(r, h), y - y0
            part((x0 - r - 3, y0 - 3, z0 - r - 3), (x0 + r + 3, y0 + h + 3, z0 + r + 3), room)
        for i, j, r in self.ways:
            (xa, ya, za, ra, _), (xb, yb, zb, rb, _) = self.rooms[i], self.rooms[j]
            n = math.hypot(xb - xa, zb - za)
            ex, ez = (xb - xa) / n, (zb - za) / n

            def way(x, y, z, r=r):
                t = np.clip(((x - xa) * ex + (z - za) * ez) / n, 0.0, 1.0)
                bend = np.sin(t * math.pi * 2) * min(2.5, n * 0.08)
                low = ya + (yb - ya) * np.clip((n * t - ra * 0.9) / (n - (ra + rb) * 0.9), 0.0, 1.0)
                off = np.hypot(x - xa - ex * n * t - ez * bend, z - za - ez * n * t + ex * bend)
                return r - np.hypot(off, (y - low - 1.2) * 0.8), y - low
            box = ((min(xa, xb) - r - 5, min(ya, yb) - 3, min(za, zb) - r - 5),
                   (max(xa, xb) + r + 5, max(ya, yb) + 2 * r + 4, max(za, zb) + r + 5))
            part(*box, way, 0.55)
            part(*box, lambda x, y, z: way(x, y, z, 1.35), 0.0)  # (never too tight to get through)
        for ax in range(3):  # the box's own sides are rock
            for k in (0, 1, -1, -2):
                f[tuple(k if a == ax else slice(None) for a in range(3))] = -1.0
        return f

    # ------------------------------------------------------------------ what's where
    def air(self, x, y, z):
        """Metres to the nearest wall, about: less than nothing in the rock."""
        x, y, z = x / CELL, y / CELL, z / CELL
        i, j, k = int(x), int(y), int(z)
        if not (0 <= x < SPAN[0] - 1 and 0 <= y < SPAN[1] - 1 and 0 <= z < SPAN[2] - 1):
            return -3.0
        a, b, c = x - i, y - j, z - k
        f = self.f[i:i + 2, j:j + 2, k:k + 2].tolist()
        (p, q), (r, s) = f
        lo = (p[0] * (1 - c) + p[1] * c) * (1 - b) + (q[0] * (1 - c) + q[1] * c) * b
        hi = (r[0] * (1 - c) + r[1] * c) * (1 - b) + (s[0] * (1 - c) + s[1] * c) * b
        return lo * (1 - a) + hi * a

    def floor(self, x, y, z, step=0.7, down=40.0):
        """How high the floor is under a place (or a step up from it), or None: it's in the rock, or there's none."""
        h = y + step
        was = self.air(x, h, z)
        while was <= 0.0 and h > y - 0.2:  # (a low roof)
            h -= 0.2
            was = self.air(x, h, z)
        if was <= 0.0:
            return None
        while h > max(0.0, y - down):
            v = self.air(x, h - 0.35, z)
            if v <= 0.0:
                return h - 0.35 * was / (was - v)
            h, was = h - 0.35, v
        return None

    def open(self, x, y, z, tall=1.7, r=0.35):
        """Whether somebody could stand there."""
        return self.air(x, y + 0.9, z) > r * 0.8 and self.air(x, y + tall, z) > 0.05

    def dig(self, p, r):
        """See the module doc."""
        lo = [max(2, int((p[a] - r) / CELL) - 1) for a in range(3)]
        hi = [min(SPAN[a] - 2, int((p[a] + r) / CELL) + 3) for a in range(3)]
        if any(a >= b for a, b in zip(lo, hi)):
            return 0.0
        at = tuple(slice(a, b) for a, b in zip(lo, hi))
        q = np.meshgrid(*(np.arange(a, b) * CELL for a, b in zip(lo, hi)), indexing="ij")
        ball = (r - np.sqrt(sum((v - w)**2 for v, w in zip(q, p)))).astype(np.float32)
        was = self.f[at]
        got = float(((was <= 0) & (ball > 0)).sum()) * CELL**3
        self.f[at] = np.maximum(was, ball)
        self.dug.append([round(float(v), 1) for v in (*p, r)])
        for i in range((lo[0] - 2) // CHUNK, (hi[0] + 1) // CHUNK + 1):
            for j in range((lo[2] - 2) // CHUNK, (hi[2] + 1) // CHUNK + 1):
                if (i, j) in self.chunks:
                    self.stale.add((i, j))
        return got

    # ------------------------------------------------------------------ its walls
    def arrays(self, chunk, colour=(0.40, 0.37, 0.34)):
        """A piece of the rock's face, seen from the air (surface nets): {"pos", "nor", "uv", "col", "mat", "idx"}."""
        from .hifi.geo import flat_uv
        from .hifi.surfaces import INDEX
        self.stale.discard(chunk)
        i0, j0 = chunk[0] * CHUNK, chunk[1] * CHUNK
        i1, j1 = min(SPAN[0] - 1, i0 + CHUNK + 1), min(SPAN[2] - 1, j0 + CHUNK + 1)
        f = self.f[i0:i1 + 1, :, j0:j1 + 1]
        s = f > 0
        n = tuple(v - 1 for v in f.shape)
        total, count = np.zeros(n + (3, ), np.float32), np.zeros(n, np.float32)
        for ax in range(3):  # where the face crosses each cell's edges
            a = [slice(None)] * 3
            b = [slice(None)] * 3
            a[ax], b[ax] = slice(None, -1), slice(1, None)
            u, v = f[tuple(a)], f[tuple(b)]
            hit = s[tuple(a)] != s[tuple(b)]
            t = np.where(hit, u / np.where(hit, u - v, 1.0), 0.0)
            o1, o2 = [k for k in range(3) if k != ax]
            for d1 in (0, 1):
                for d2 in (0, 1):
                    at = [slice(None)] * 3
                    at[o1], at[o2] = slice(d1, d1 + n[o1]), slice(d2, d2 + n[o2])
                    h, w = hit[tuple(at)], t[tuple(at)]
                    count += h
                    total[..., ax] += w
                    total[..., o1] += h * d1
                    total[..., o2] += h * d2
        full = count > 0
        idx = np.full(n, -1, np.int64)
        idx[full] = np.arange(int(full.sum()))
        cell = np.argwhere(full).astype(np.float32)
        pos = (cell + total[full] / count[full][:, None] + (i0, 0, j0)) * CELL
        tris = []
        for ax in range(3):
            o1, o2 = (ax + 1) % 3, (ax + 2) % 3
            a = [slice(1, -1)] * 3
            b = [slice(1, -1)] * 3
            a[ax], b[ax] = slice(0, -1), slice(1, None)
            u, v = s[tuple(a)], s[tuple(b)]
            for way in (True, False):
                at = np.argwhere((u != v) & (u == way))
                at[:, o1] += 1
                at[:, o2] += 1
                keep = np.ones(len(at), bool)  # (each face is one piece's only)
                for k, most in ((0, CHUNK), (2, CHUNK)):
                    keep &= at[:, k] <= most if k != ax else at[:, k] < most
                at = at[keep]
                e1, e2 = np.eye(3, dtype=int)[o1], np.eye(3, dtype=int)[o2]
                q = [idx[tuple((at - d).T)] for d in (e1 * 0, e1, e1 + e2, e2)]
                if way:
                    q = q[::-1]
                tris += [np.stack([q[0], q[1], q[2]], 1), np.stack([q[0], q[2], q[3]], 1)]
        tris = np.concatenate(tris) if tris else np.zeros((0, 3), int)
        # its slope, from the rock itself
        g = pos / CELL
        nor = np.stack([self._at(g + e) - self._at(g - e) for e in np.eye(3) * 0.75], 1)
        nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-6)
        shade = np.clip(0.35 + 0.35 * self._at(g + nor * 2.2) / 1.6, 0.25, 1.0)  # (corners are darker)
        band = 0.90 + 0.10 * np.sin(pos[:, 1] * 2.1 + np.sin(pos[:, 0] * 0.21) * 2 + np.sin(pos[:, 2] * 0.17) * 2)
        col = np.ones((len(pos), 4), np.float32)
        col[:, :3] = np.asarray(colour) * band[:, None] * np.where(nor[:, 1:2] > 0.75, (1.10, 1.02, 0.92), 1.0)
        col[:, 3] = shade
        # each triangle's texture lies one way all over: points where that changes are there twice
        side = np.argmax(np.abs(nor[tris].sum(1)), -1) if len(tris) else np.zeros(0, int)
        both, tris = np.unique(tris * 3 + side[:, None], return_inverse=True)
        tris, side = tris.reshape(-1, 3), np.eye(3)[both % 3]
        both //= 3
        pos, nor, col = pos[both], nor[both], col[both]
        return {"pos": pos.astype(np.float32), "nor": nor.astype(np.float32),
                "uv": flat_uv(pos, side).astype(np.float32), "col": col,
                "mat": np.tile(np.float32((INDEX["rock"], 0.0)), (len(pos), 1)), "idx": tris.astype(np.uint32)}

    def _at(self, g):
        """The rock's numbers at places in cells."""
        g = np.clip(g, 0, np.array(SPAN) - 1.001)
        i = g.astype(int)
        t = g - i
        out = 0.0
        for a in (0, 1):
            for b in (0, 1):
                for c in (0, 1):
                    w = np.abs(1 - a - t[:, 0]) * np.abs(1 - b - t[:, 1]) * np.abs(1 - c - t[:, 2])
                    out = out + w * self.f[i[:, 0] + a, i[:, 1] + b, i[:, 2] + c]
        return out


class Delver:
    """The part of outland.Outland that has to do with it."""

    cave = under = None  # the Cave you're in, and the Site it's of
    look_from = None  # the height high() looks for a floor from (yours, or whoever's it's working out)

    # ------------------------------------------------------------------ pits
    def _pits(self):
        """What you've dug on this planet: [[x, y, z, deep]]."""
        return self.f.setdefault("pits", {}).setdefault(self.key, [])

    def _dig_all(self):
        """The ground's as you left it. (A Ground that's been kept has them already.)"""
        if not getattr(self.ground, "digs", None):
            for x, y, z, deep, wide in self._craters():
                self.ground.dig((x, y, z), deep, wide)
            for x, y, z, deep in self._pits():
                self.ground.dig((x, y, z), deep)

    def _craters(self):
        """What's been knocked into this planet: [[x, y, z, deep, wide]]."""
        return self.f.setdefault("craters", {}).setdefault(self.key, [])

    def crater(self, d, wide, deep):
        """Something heavy has come down there, or gone off: a bowl with a rim, for good (or till there are CRATERS
        newer ones). Whether there is one: not in a town, nor in your base, over a cave or in water."""
        d = unit(d)
        if not self.u.allows("craters") or self.cave is not None or self.built(d, wide * 1.4) or \
                self.sea and self.high(d) < deep * 0.5 or any(
                    s.kind == "cave" and math.dist(s.d, d) * self.R < wide * 1.5 + 7 for s in self.sites.values()):
            return False
        some = self._craters()
        for q in list(some):
            far = math.dist(q[:3], d) * self.R
            if far < q[4] * 0.6 and wide < q[4] * 0.5:  # (it's lost in a bigger one)
                return True
            if far < wide * 0.5 and q[4] <= wide * 1.3:  # (a hole in the very same place is the one hole)
                self._smooth_out(q)
        if len(some) >= CRATERS:  # (of the older half the smallest has been blown away)
            self._smooth_out(min(some[:len(some) // 2], key=lambda q: q[4]))
        some.append([*map(float, d), round(deep, 2), round(wide, 2)])
        self.ground.dig(d, *some[-1][3:])
        if self.shared is not None:
            self.shared.dug("crater", some[-1])
        self._redig(d, wide * 1.6)
        return True

    def _smooth_out(self, q):
        self._craters().remove(q)
        self.ground.undig(q[:3])
        self._redig(tuple(q[:3]), q[4] * 1.6)

    def _redig(self, d, r):
        """What's been dug near there is another matter now. (The ground's own heights are as they were.)"""
        for k in [k for k in self.tiles if math.dist(self._in(k, 0.5, 0.5), d) * self.R < r + 60]:
            self.tiles[k] = self.tiles[k][0], self._digs_by(k)
        self.changed = (d, r)

    def ploughed(self, at, damage, wide):
        """Something's burst: the hole it leaves, if it was on the ground, and what's near is fought over."""
        d = unit(at)
        if self.cave is None and size(at) - self.R - self.high(d) < wide * 0.4 and wide * 0.42 > 1.6:
            self.crater(d, wide * 0.42, wide * 0.42 * 0.27)
        self._heats(at, damage * max(2.0, wide) / 4.0e5)

    # ------------------------------------------------------------------ where there's been fighting
    def _heats(self, at, n):
        """A battle's gone on there: for some time nobody builds or mends much round it."""
        some, now = self.f.setdefault("fought", {}).setdefault(self.key, []), self.u.time
        d = unit(at)
        q = min(some, key=lambda q: math.dist(q[:3], d), default=None)
        if q is None or math.dist(q[:3], d) * self.R > 150.0:
            q = [*map(float, d), 0.0, now]
            some.append(q)
            del some[:-24]
        q[3], q[4] = min(1.0, q[3] * math.exp((q[4] - now) / COOLS) + n), now
        for p in self.towns:
            if math.dist(p.way, d) * self.R < 500.0:
                self.u.fought(p, n)
                if math.dist(p.way, d) * self.R < 190.0:
                    p.hull = max(0.2, p.hull - n * 0.5)

    def fought(self, p, far=400.0):
        """How much of a battlefield a place is: 0 to 1."""
        d, now = unit(p), self.u.time
        return min(1.0, sum(q[3] * math.exp((q[4] - now) / COOLS) for q in self.f.get("fought", {}).get(self.key, ())
                            if math.dist(q[:3], d) * self.R < far))

    def peace(self, p):
        """How fast things are built and mended there, for what it would be in peace."""
        return 1.0 - 0.8 * self.fought(p)

    def pit_at(self, d):
        """(which of your pits a direction is in, or None; how deep it is there)."""
        return next(((i, q[3]) for i, q in enumerate(self._pits()) if math.dist(q[:3], d) * self.R < 1.6), (None, 0.0))

    def pit(self, d):
        """One bite of the cutter out of the ground: "dug", "way" (it's gone right through, into diggings of your own,
        and there's a way down), or "" where nobody may, or it's as deep as it goes."""
        d = unit(d)
        if not self.u.allows("caves") or self.built(d, 3.0) or self.cave is not None or self.sea and self.high(d) < 0.3:
            return ""
        if any(s.kind == "cave" and math.dist(s.d, d) * self.R < 7 for s in self.sites.values()):
            return ""
        i, deep = self.pit_at(d)
        pits = self._pits()
        if deep >= DEEP:
            return ""
        if i is None:
            if len(pits) >= PITS:
                x, y, z, old = pits.pop(0)  # (the oldest has fallen in)
                self.ground.undig((x, y, z))
                self._forget((x, y, z), 12)
            pits.append([*d, 0.0])
            i = len(pits) - 1
        pits[i][3] = round(deep + PIT, 2)
        self.ground.dig(tuple(pits[i][:3]), pits[i][3])
        if self.shared is not None:
            self.shared.dug("pit", pits[i])
        self._forget(tuple(pits[i][:3]), 12)
        self.u.note("dig", self.key)
        if pits[i][3] < DEEP:
            return "dug"
        key = f"{self.key}/c-own{len(self._caves())}.{int(self.u.time)}"
        self._caves()[key] = dict(way=pits[i][:3], own=True, name="Your diggings", dug=[],
                                  seed=self.rng.randrange(1 << 30), on=self.key)
        if self.shared is not None:
            self.shared.dug_through(key)
        self._around()
        self.events.append(("through", key))
        return "way"

    # ------------------------------------------------------------------ caves
    def _caves(self):
        """What's kept of caves: those you've dug in, and your own diggings."""
        return self.f.setdefault("caves", {})

    def _cave_in(self, k):
        """The cave in a cell of CELL_CAVE, or None: the same each time."""
        from .outland import Site
        memo = self.__dict__.setdefault("_cave_memo", {})
        if k not in memo:
            r, s = random.Random(f"c-{self.u.seed}-{self.info['seed']}-{k}"), None
            if r.random() < 0.5 and self.u.allows("caves"):
                d = self._in(k, 0.1 + 0.8 * r.random(), 0.1 + 0.8 * r.random())
                if not (self.sea and self.high(d) < 9.0) and not self.built(d, 40.0) and not any(
                        math.dist(p.way, d) * self.R < 450 for p in self.towns) and dot(self.slope(d, 5.0), d) > 0.72:
                    s = Site(f"{self.key}/c{'.'.join(map(str, k))}", "cave",
                             f"The {r.choice(NAMES)}", d, r.randrange(1 << 20))
                    s.p = mul(d, self.R + self.high(d))
            memo[k] = s
        return memo[k]

    def caves_near(self, d=None):
        """The caves (and your diggings) within a few kilometres, nearest first, whether they've been seen or not."""
        d, n = d or self.up, max(4, int(self.R * math.pi / 2 / CELL_CAVE))
        out = {s.key: s for s in self._own_caves()}
        for i in range(-2, 3):
            for j in range(-2, 3):
                f, a, b = self._face(self.put_flat(d, i * CELL_CAVE * 0.95, j * CELL_CAVE * 0.95))
                s = self._cave_in((f, int((a + 1) / 2 * n), int((b + 1) / 2 * n), n))
                if s is not None:
                    out[s.key] = s
        return sorted(out.values(), key=lambda s: math.dist(s.d, d))

    def surface_way(self):
        """Where you'd be on the planet's face: the way in, if you're under it."""
        return self.up if self.under is None else self.put_flat(self.under.d, 0.0, 6.5)

    def _own_caves(self):
        from .outland import Site
        memo, out = self.__dict__.setdefault("_own_memo", {}), []
        for key, c in self._caves().items():
            if c.get("own") and c["on"] == self.key:
                if key not in memo:
                    d = tuple(c["way"])
                    memo[key] = Site(key, "cave", c["name"], d, c["seed"], owner="you")
                    memo[key].p = mul(d, self.R + self.high(d))
                out.append(memo[key])
        return out

    def _find_caves(self, keep):
        """For _around: those near you are there."""
        for k in self._keys(CELL_CAVE):
            keep.add(("c", *k))
            if ("c", *k) not in self.cells:
                self.cells["c", *k] = 1
                s = self._cave_in(k)
                if s is not None:
                    self.sites[s.key] = s
        for s in self._own_caves():
            if s.key not in self.sites and math.dist(s.p, self.p) < 400:
                self.sites[s.key] = s

    def go_under(self, s):
        """Down into a cave (its Site)."""
        from .outland import Thing
        kept = self._caves().get(s.key, {})
        self.get_off()
        if self.shared is not None:
            self.shared.leave()
        for o in list(self.sites.values()):
            self._close(o)
        self.mobs, self.nodes, self.things, self.sites, self.cells, self.town_mobs = {}, {}, {}, {}, {}, {}
        self.cave, self.under = Cave(s.seed, bool(kept.get("own")), kept.get("dug", ())), s
        x, y, z = self.cave.way_in
        d = tuple(s.d)
        e = unit((d[2], 0.0, -d[0]), (1.0, 0.0, 0.0))
        # (its axes: x, up and z ahead, where its floor is from the planet's middle, and the way in)
        self.cave_axes = cross(d, e), d, e
        self.cave_low = size(s.p) - 12.0 - y
        self.cave_mid = x, z
        self.vel, self.water = (0.0, 0.0, 0.0), 0.0
        z += 0.6
        self.look_from = y + 1.0
        self.p = self.of_cave(x, (self.cave.floor(x, y + 1.0, z) or y) + 0.05, z)
        self.up = unit(self.p)
        self.ahead, self.pitch = self._flat(self.cave_axes[2]), 0.0
        self.marks[s.key] = 2
        with self._of(s.key + "/in", lambda: self.cave is not None):
            self._furnish()
        key = s.key + "/up"
        self.things[key] = Thing(key, "up", self.of_cave(x, y, z - 1.8), "The way out", None, 0, 3.0)
        if s.key not in self.f["known"]:
            self.f["known"].append(s.key)
        self.u.note("cave", s.key)
        self.events.append(("under", s))

    def come_up(self):
        """Out again, by the way in."""
        s, self.cave, self.under, self.look_from = self.under, None, None, None
        self.go_to(self.put_flat(s.d, 0.0, 6.5))
        self.ahead = self._flat(sub(self.p, s.p))
        self.pitch = 0.0
        self.events.append(("up", s))

    def in_cave(self, p):
        """A place in the cave's own axes: x, y (up) and z, metres."""
        a, _, c = self.cave_axes
        d = unit(p)
        return (dot(d, a) * self.R + self.cave_mid[0], size(p) - self.cave_low, dot(d, c) * self.R + self.cave_mid[1])

    def of_cave(self, x, y, z):
        a, up, c = self.cave_axes
        d = unit(add(add(up, a, (x - self.cave_mid[0]) / self.R), c, (z - self.cave_mid[1]) / self.R))
        return mul(d, self.cave_low + y)

    def _cave_high(self, d):
        """For high(): the floor of the cave there, as metres over the sea; far down if there's none."""
        x, _, z = self.in_cave(d)
        y = self.look_from if self.look_from is not None else self.in_cave(self.p)[1]
        h = self.cave.floor(x, y, z)
        return (h if h is not None else y - 60.0) + self.cave_low - self.R

    def _furnish(self):
        """What's down there: veins, beasts, wardens and what they guard, the same each time but for what's taken."""
        from .outland import Node, Species, Thing
        s, c = self.under, self.cave
        r, taken = random.Random(f"in-{s.seed}"), self.f["taken"]
        gone = taken.get(s.key + "!") is not None and self.u.time - taken[s.key + "!"] < 7200

        def on(room, near=0.75):
            """Somewhere on a room's floor."""
            for _ in range(12):
                a, q = r.uniform(0, 2 * math.pi), room[3] * near * math.sqrt(r.random())
                x, z = room[0] + math.sin(a) * q, room[2] + math.cos(a) * q
                y = c.floor(x, room[1] + 1.2, z)
                if y is not None:
                    return self.of_cave(x, y, z)
            return self.of_cave(room[0], room[1], room[2])

        if c.own:
            return
        if self.species:
            climate = self.species[0].climate
            sp = Species(f"{self.key}:under{s.seed % 3}", "Pale " + self.species[s.seed % len(self.species)].name,
                         "crawler", 1 + s.seed % 8, round(0.6 + 0.3 * (s.seed % 4), 2), 0.8, 3, climate, False)
        else:
            sp = None
        for i, room in enumerate(c.rooms[1:], 1):
            for j in range(r.randrange(1, 4) + (room[3] > 8) * 3):
                key = f"{s.key}/n{i}.{j}"
                kind = r.choices(["ore", "crystal", "silica", "stone"], [5, 1 + i * 0.7, 2, 1])[0]
                p, big = on(room, 0.95), r.uniform(0.8, 1.5)
                if key in taken and self.u.time - taken[key] < 7200:
                    continue
                self.nodes[key] = Node(key, kind, p, r.randrange(1, 9), big, (8 if kind == "crystal" else 14) * big)
            if sp is not None and not gone and r.random() < 0.5:
                for _ in range(r.randrange(1, 4)):
                    self._beast(sp, on(room), f"{s.key}{i}").site = s.key
            if r.random() < 0.3:
                key = f"{s.key}/crate{i}"
                p, seed = on(room), r.randrange(1 << 20)
                if key not in taken:
                    self.things[key] = Thing(key, "crate", p, "Somebody's crate", s, seed)
        last = c.rooms[-1]
        key, p, seed = s.key + "/deep", on(last, 0.3), r.randrange(1 << 20)
        old = r.random() < 0.6
        if key not in taken:
            self.things[key] = Thing(key, "relic" if old else "tablet", p, "Something old" if old else "Carved wall", s,
                                     seed)
        if old and not gone and r.random() < 0.7:
            for _ in range(r.randrange(1, 3)):
                self._mob("warden", on(last), r.randrange(1, 5), 150.0, site=s.key, name="Warden", size=2.1,
                          look=dict(people="engine", role="guard", style="engine"))

    # ------------------------------------------------------------------ getting about in one
    def _cave_step(self, p, step, tall=1.7, r=0.35):
        """A step, kept out of the rock: slid along it."""
        x, y, z = self.in_cave(p)
        a, _, c = self.cave_axes
        dx, dz = dot(step, a), dot(step, c)
        # (up a step's height, so what's underfoot isn't in the way)
        ok = self.cave.open
        for k, (u, v) in enumerate(((dx, dz), (dx, 0.0), (0.0, dz))):
            for low in (0.0, 0.45):
                if ok(x + u, y + low, z + v, tall, r):
                    return step if k == 0 else add(mul(a, u), c, v)
        if ok(x, y, z, tall, r) or not (dx or dz):
            return (0.0, 0.0, 0.0)
        return mul(step, 0.5) if self.cave.air(x + dx * 3, y + 0.9, z + dz * 3) > self.cave.air(x, y + 0.9, z) else (
            0.0, 0.0, 0.0)  # (out of a tight place, never further in)

    def _roof(self, p, rise):
        """Whether your head's against the rock, going up."""
        if self.cave is None or rise <= 0:
            return False
        x, y, z = self.in_cave(p)
        return self.cave.air(x, y + 1.85, z) <= 0.1

    def _dig_at(self, eye, aim):
        """Where the cutter meets the ground or the rock, near enough to dig: a place, or None."""
        for i in range(1, 12):
            q = add(eye, aim, i * 0.42)
            if self.cave is not None:
                if self.cave.air(*self.in_cave(q)) <= 0.0:
                    return q
            elif self.solid(q):
                return q
        return None

    def delve(self, p):
        """One bite of the cutter at a place, on the ground or in a cave. What came of it, as pit()."""
        r = self.rng
        if self.cave is None:
            got = self.bite(p)
            if not isinstance(got, dict):
                if got != "No" and self.u.time - getattr(self, "_why_t", -9.0) > 4.0:
                    self._why_t = self.u.time
                    self.events.append(("say", got))
                return ""
            for item, n in got.items():
                self._get(item, n)
            return "dug"
        kept = self._caves().setdefault(self.under.key, dict(dug=[], own=False))
        if len(self.cave.dug) >= DUG:
            self.events.append(("say", "The rock's loose all round. Any more and it'd come down."))
            return ""
        got = self.cave.dig(self.in_cave(p), 1.35)
        kept["dug"] = self.cave.dug
        if got <= 0.0:
            return ""
        if self.shared is not None:
            self.shared.dug("cut", self.cave.dug[-1])
        self._get(r.choices(["stone", "ore", "silica", "crystal"], [70, 18, 9, 3])[0], max(1, round(got / 1.6)))
        self.u.note("dig", self.key)
        return "dug"
