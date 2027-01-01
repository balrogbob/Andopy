"""The ground of procibattle.outland's planets, dug into anywhere: pits, tunnels into a mountain's side, halls under it.

    land.bite(p)                                         # the cutter's: {"stone": 3, ...}, {} or why not
    land.hall()                                          # a room cut into the rock ahead of you
    land.solid(p); land.covered()                        # whether a place is in the ground; whether there's rock over you
    for w in land.delfs: w.stale, w.arrays(chunk)        # for a renderer: a worldground patch's arrays
    w.mask, w.turn                                       # where the ground's own face is gone, seen from above

The ground is a height to each place, until somebody digs. Where they have, and some way round it, it's a Delf: a grid
of numbers as an asteroid's is (procibattle.rockwork), CELL metres apart, in blocks that are made when they're wanted and
made again when they change. So there may be rock over your head, and a planet costs nothing where nobody has dug.

What's kept is the bites, in the planet's own axes, in u.you.more's foot["dug"]: out of them all of it's made again, the
same each time and for everybody. Friends are told of each (procibattle.caravan). Needs numpy.

Ore lies about in lodes, here and there in the rock, and in the stones on top of it: of a few sorts to each planet,
ores_of(kind, seed).
"""
import math
import random

import numpy as np

from . import deepspace as ds
from . import rockwork

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
CELL, C = rockwork.CELL, rockwork.C
WIDE = 256                                               # cells from the middle of a Delf to its mask's edge
REACH = 104.0                                            # metres from its middle: bites so far off are a Delf's
MOST = 5000                                              # bites, a planet
BITE = 1.35                                              # metres: the cutter's
ABOUT = 900.0                                            # metres: Delfs so near are made
VEINS_APART = 22.0                                       # metres: there's a lode, or none, to each cube so big
HALL = 11.0, 3.2, 11.0                                   # half a hall: wide, high, long
PASSAGE, ROOM = (1.6, 1.5, 4.0), (5.0, 2.0, 5.0)         # and half of each part of a room off it
ORES = {  # what may be found on each kind of planet: (sort, how often)
    "": (("copper", 4), ("nickel", 3), ("titan", 2), ("silica", 2), ("gold", 1), ("gem", 0.7), ("crystal", 1)),
    "ice": (("ice", 5), ("nickel", 3), ("titan", 2), ("crystal", 2), ("gem", 1)),
    "lava": (("titan", 4), ("copper", 3), ("gold", 2), ("gem", 2)),
    "crystal": (("crystal", 6), ("gem", 3), ("silica", 2), ("nickel", 1)),
    "city": (("copper", 4), ("scrap", 5), ("nickel", 2))
}
ROCK = {  # the colour of each kind's rock
    "desert": (0.55, 0.40, 0.27), "arid": (0.48, 0.30, 0.22), "ice": (0.55, 0.62, 0.70), "tundra": (0.42, 0.42, 0.42),
    "lava": (0.20, 0.17, 0.16), "toxic": (0.36, 0.38, 0.27), "crystal": (0.40, 0.36, 0.48)
}
HUES = {  # and of what's in it
    "ore": (0.72, 0.42, 0.22), "copper": (0.30, 0.66, 0.50), "nickel": (0.72, 0.74, 0.62), "titan": (0.55, 0.60, 0.72),
    "silica": (0.80, 0.80, 0.68), "gold": (0.95, 0.72, 0.20), "gem": (0.85, 0.20, 0.35), "crystal": (0.70, 0.42, 0.95),
    "ice": (0.60, 0.80, 0.98), "scrap": (0.50, 0.30, 0.15)
}


def ores_of(kind, seed):
    """The three sorts of ore a planet has, the commonest first (and iron: that's everywhere)."""
    r = random.Random(f"ores-{seed}")
    some, out = list(ORES.get(kind, ORES[""])), []
    while some and len(out) < 3:
        one = r.choices(some, [w for _, w in some])[0]
        some.remove(one)
        out.append(one)
    return [k for k, w in sorted(out, key=lambda q: -q[1])]


class Delf(rockwork.Work):
    """A piece of a planet's ground that's been dug into, as numbers. Its axes: metres, y straight up at its middle."""

    def __init__(self, ground, way, kind="", seed=0):
        self.ground, self.way, self.kind, self.seed = ground, tuple(way), kind, seed
        d = self.way
        self.x = unit((d[2], 0.0, -d[0]), (1.0, 0.0, 0.0))
        self.F = np.stack([self.x, d, cross(self.x, d)], 1)
        self.q = _quaternion(self.F)
        self.O = np.array(d) * (ground.R + float(ground.elevation(np.array(d)[None])[0]))
        self._seed = seed % 100003
        self.colour = ROCK.get(kind, (0.42, 0.39, 0.36))
        self.sorts = ores_of(kind, seed)
        self.mask = np.zeros((2 * WIDE, 2 * WIDE), np.uint8)
        self.grids, self.stale, self.digs, self.turn = {}, set(), [], 0
        self._high, self._coat, self._cubes = {}, None, {}

    # ------------------------------------------------------------------ places
    def inn(self, p):
        """Places in the planet's axes, in its own."""
        return (np.asarray(p, float).reshape(-1, 3) - self.O) @ self.F

    def out(self, p):
        return np.asarray(p, float).reshape(-1, 3) @ self.F.T + self.O

    def _tile(self, key):
        """The ground's height as it was, over one block's square, and a cell more."""
        t = self._high.get(key)
        if t is None:
            a = (np.arange(C + 1) + np.asarray(key)[:, None] * C) * CELL
            x, z = np.meshgrid(a[0], a[1], indexing="ij")
            p = self.out(np.stack([x, np.zeros_like(x), z], -1))
            far = np.linalg.norm(p, axis=1)
            d = p / far[:, None]
            r = self.ground.R + self.ground.elevation(d)
            t = self._high[key] = ((r - far) / (d @ self.F[:, 1])).reshape(C + 1, C + 1)
        return t

    def surface(self, x, z):
        """(how high the ground was there, and how steep: 1 on the level)."""
        x, z = np.asarray(x, float) / CELL, np.asarray(z, float) / CELL
        i, j = np.floor(x / C).astype(int), np.floor(z / C).astype(int)
        y, lean = np.zeros(x.shape), np.ones(x.shape)
        for key in {(int(a), int(b)) for a, b in zip(i.reshape(-1), j.reshape(-1))}:
            some = (i == key[0]) & (j == key[1])
            t, u, v = self._tile(key), x[some] - key[0] * C, z[some] - key[1] * C
            a, b = np.minimum(u.astype(int), C - 1), np.minimum(v.astype(int), C - 1)
            u, v = u - a, v - b
            p, q, r, s = t[a, b], t[a + 1, b], t[a, b + 1], t[a + 1, b + 1]
            y[some] = (p * (1 - u) + q * u) * (1 - v) + (r * (1 - u) + s * u) * v
            dx, dz = (q - p) * (1 - v) + (s - r) * v, (r - p) * (1 - u) + (s - q) * u
            lean[some] = 1.0 / np.sqrt(1.0 + (dx * dx + dz * dz) / CELL**2)
        return y, lean

    def whole(self, p):
        """How far out of the ground places are, as it was before anybody dug."""
        p = np.asarray(p, float).reshape(-1, 3)
        y, lean = self.surface(p[:, 0], p[:, 2])
        return (p[:, 1] - y) * lean

    def _points(self, key):
        return super()._points(key)

    # ------------------------------------------------------------------ digging
    def row(self, g):
        """A bite that's kept (the planet's axes), as it is in this one's."""
        at = self.inn(g[:3])[0]
        if len(g) == 4:
            return [*at, g[3]]
        return [*at, *g[3:6], *ds.qmul(_back(self.q), tuple(g[6:10]))]

    def _note(self, g):
        at, r = np.asarray(g[:3]), self._far(g)
        todo = self._chunks(at - r, at + r)
        for k in todo:
            if k in self.grids:
                p = self._points(k)
                self.grids[k] = np.maximum(self.grids[k], self._bite(g, p).reshape((C + 4, ) * 3)).astype(np.float32)
        self.digs.append(g)
        self.stale.update(todo)
        # where the ground's own face is gone
        lo = np.maximum(np.floor((at[[0, 2]] - r) / CELL).astype(int) - 1, -WIDE)
        hi = np.minimum(np.ceil((at[[0, 2]] + r) / CELL).astype(int) + 1, WIDE - 1)
        if (hi < lo).any():
            return
        i, j = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1), indexing="ij")
        x, z = (i.reshape(-1) + 0.5) * CELL, (j.reshape(-1) + 0.5) * CELL
        y, lean = self.surface(x, z)
        if y.min() > at[1] + r + 1 or y.max() < at[1] - r - 1:
            return
        gone = self._bite(g, np.stack([x, y, z], 1)) > -0.35 / np.maximum(lean, 0.3)
        i, j, y = i.reshape(-1)[gone] + WIDE, j.reshape(-1)[gone] + WIDE, y[gone]
        new = self.mask[i, j] == 0
        if new.any():
            self.mask[i[new], j[new]] = 255
            self.turn += 1
            for a, b, c in zip(x[gone][new], y[new], z[gone][new]):
                k = np.floor(np.array([a, b, c]) / (CELL * C)).astype(int)
                self.stale.add(tuple(k.tolist()))
                for e in (-1, 1):
                    self.stale.add((int(k[0]), int((b + e * 1.5) // (CELL * C)), int(k[2])))

    def cut(self, g):
        """One that's just been made: what came out of it, {sort: cubic metres}, with plain rock as ""."""
        far, at = self._far(g), np.asarray(g[:3])
        step = CELL if len(g) == 4 else 1.0
        a = [np.arange(math.ceil((at[i] - far) / step), math.floor((at[i] + far) / step) + 1) for i in range(3)]
        p = np.stack(np.meshgrid(*a, indexing="ij"), -1).reshape(-1, 3) * step
        p = p[self._bite(g, p) > 0] if len(p) else p
        p = p[self.at(p) < 0] if len(p) else p
        got = {}
        if len(p):
            rest = np.ones(len(p), bool)
            for k in self.lodes_by(at, far):
                there = rest & (self._in(k, p) > 0)
                if there.any():
                    rest &= ~there
                    got[k.good] = got.get(k.good, 0.0) + float(there.sum()) * step**3
            got[""] = float(rest.sum()) * step**3
        self._note(g)
        return got

    def reset(self):
        """The ground about it isn't what it was (somebody has built there, or something's fallen)."""
        digs, self.digs, self.grids, self._high, self._coat = self.digs, [], {}, {}, None
        self.mask[:] = 0
        for g in digs:
            self._note(g)
        self.turn += 1

    # ------------------------------------------------------------------ ore
    def lodes_by(self, at, far):
        """Those within so far of a place (its own axes)."""
        out, mid = [], self.out(at)[0] / VEINS_APART
        n = int(math.ceil((far + 5.0) / VEINS_APART))
        base = np.floor(mid).astype(int).tolist()
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                for k in range(-n, n + 1):
                    key = base[0] + i, base[1] + j, base[2] + k
                    if key not in self._cubes:
                        self._cubes[key] = self._lode(key)
                    q = self._cubes[key]
                    if q is not None and math.dist(q.at, at) < q.r * 1.3 + far:
                        out.append(q)
        return out

    def _lode(self, key):
        r = random.Random(f"lode-{self.seed}-{key}")
        if r.random() > 0.42:
            return None
        p = [(c + r.uniform(0.15, 0.85)) * VEINS_APART for c in key]
        good = r.choices([*self.sorts, "ore"], [5, 3, 1.5, 4])[0]
        big = r.uniform(1.4, 4.6) * (0.6 if good in ("gem", "gold") else 1.0)
        return rockwork.Lode(tuple(self.inn(p)[0].tolist()), big, good, 1.0, 1.0)

    @property
    def lodes(self):
        return [q for q in self._cubes.values() if q is not None]

    # ------------------------------------------------------------------ standing and walking
    def near(self, p, off=1.0):
        """Whether a place (its own axes) is within so far of anything that's been dug."""
        if not self.digs or max(abs(p[0]), abs(p[2])) > WIDE * CELL - 2:
            return False
        return bool((np.abs(self._middles() - np.asarray(p)).max(1) < self._reaches() + off).any())

    def _middles(self):
        if len(self.__dict__.get("_mids", ())) != len(self.digs):
            self._mids = np.array([g[:3] for g in self.digs], float).reshape(-1, 3)
            self._fars = np.array([self._far(g) for g in self.digs], float)
        return self._mids

    def _reaches(self):
        self._middles()
        return self._fars

    def air(self, p):
        """How far out of the rock one place is, near enough."""
        return float(self.at(np.asarray(p, float))[0])

    def floor(self, x, y, z, down=60.0):
        """The floor under a place, or None if there isn't any so far down."""
        t = np.concatenate([np.arange(0.0, 6.0, 0.25), np.arange(6.0, down, 0.5)])
        p = np.stack([np.full(len(t), x), y - t, np.full(len(t), z)], 1)
        v = self.at(p)
        if v[0] < 0:                                     # (in it: up, if it isn't far)
            q = np.stack([np.full(13, x), y + np.arange(13) * 0.2, np.full(13, z)], 1)
            u = self.at(q)
            i = int(np.argmax(u >= 0))
            return float(q[i, 1] - 0.2 * u[i] / max(1e-6, u[i] - u[i - 1])) if u[i] >= 0 else None
        i = int(np.argmax(v < 0))
        if v[i] >= 0:
            return None
        return float(p[i, 1] + (p[i - 1, 1] - p[i, 1]) * -v[i] / max(1e-6, v[i - 1] - v[i]))

    def open(self, x, y, z, tall=1.7, r=0.35):
        """Whether there's room to stand there."""
        a = np.array([(0, 0), (r, 0), (-r, 0), (0, r), (0, -r)], float)
        h = np.array([0.5, tall * 0.55, tall])
        p = np.stack([np.repeat(a[:, 0], 3) + x, np.tile(h, 5) + y, np.repeat(a[:, 1], 3) + z], 1)
        return bool((self.at(p) > 0).all())

    def roofed(self, x, y, z):
        """Whether there's rock overhead."""
        t = np.arange(0.5, 40.0, 0.5)
        return bool((self.at(np.stack([np.full(len(t), x), y + t, np.full(len(t), z)], 1)) < 0).any())

    # ------------------------------------------------------------------ for whoever draws it
    def _painted(self, x, z):
        """(colour, mix, glow) of the ground's own face there."""
        if self._coat is None:
            n, step = 64, 4.0
            a = (np.arange(-2, n + 3) - n // 2) * step
            gx, gz = np.meshgrid(a, a, indexing="ij")
            p = self.out(np.stack([gx, np.zeros_like(gx), gz], -1))
            d = (p / np.linalg.norm(p, axis=1, keepdims=True)).reshape(n + 5, n + 5, 3)
            h = self.ground.elevation(d)
            q = d * (self.ground.R + h)[..., None]
            m = np.cross(q[2:, 1:-1] - q[:-2, 1:-1], q[1:-1, 2:] - q[1:-1, :-2])
            m /= np.maximum(np.linalg.norm(m, axis=-1, keepdims=True), 1e-9)
            up = np.abs((m * d[1:-1, 1:-1]).sum(-1))[1:-1, 1:-1]
            self._coat = np.concatenate([np.asarray(c, float) for c in self.ground._paint(d, h, up, step)], -1)
        t = self._coat
        u, v = (np.clip(c / 4.0 + 32, 0, t.shape[0] - 1.001) for c in (x, z))
        i, j = u.astype(int), v.astype(int)
        u, v = (u - i)[:, None], (v - j)[:, None]
        t = (t[i, j] * (1 - u) + t[i + 1, j] * u) * (1 - v) + (t[i, j + 1] * (1 - u) + t[i + 1, j + 1] * u) * v
        return t[:, :3], t[:, 3:7], t[:, 7:10]

    def arrays(self, key):
        """A block, as worldground.Ground.arrays gives a patch (None if nothing's to be seen of it), with shut: how far
        from the daylight each corner is, 0 to 1."""
        from .hifi.sculpt import nets
        self.stale.discard(key)
        v = self._grid(key)
        if not v.min() < 0 < v.max():
            return None
        p, idx = nets(v[1:-1, 1:-1, 1:-1], np.asarray(key) * C * CELL, CELL, piece=True)
        if not len(idx):
            return None
        y, lean = self.surface(p[:, 0], p[:, 2])
        deep = (y - p[:, 1]) * lean
        mine = np.abs(deep) < 0.12                       # (still its own face: there only where that isn't drawn)
        i, j = (np.clip(np.floor(p[:, c] / CELL).astype(int) + WIDE, 1, 2 * WIDE - 2) for c in (0, 2))
        gone = np.zeros(len(p), bool)
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                gone |= self.mask[i + a, j + b] > 0
        idx = idx[(~mine | gone)[idx].any(1)]
        if not len(idx):
            return None
        used, idx = np.unique(idx, return_inverse=True)
        p, idx, deep, mine = p[used], idx.reshape(-1, 3), deep[used], mine[used]
        g = p / CELL - np.asarray(key) * C + 1
        nor = rockwork._between(np.stack(np.gradient(v), -1), g)
        nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
        idx = rockwork._outward(p, nor, idx)
        col, mix, glow = self._painted(p[:, 0], p[:, 2])
        # turf, then earth, then rock
        band = 0.88 + 0.12 * np.sin(p[:, 1] * 1.7 + 2 * np.sin(p[:, 0] * 0.23) + 2 * np.sin(p[:, 2] * 0.19))
        rock = np.array(self.colour) * band[:, None]
        earth = col * 0.45 + np.array(self.colour) * 0.35
        a = np.clip((deep - 0.1) / 0.25, 0, 1)[:, None]
        b = np.clip((deep + 0.3 * rockwork._noise(p, self._seed) - 0.8) / 0.8, 0, 1)[:, None]
        col = col + (earth - col) * a
        col = col + (rock - col) * b
        mix = mix + (np.array([0.0, 0.6, 0.4, 0.0]) - mix) * a
        mix = mix + (np.array([0.0, 0.0, 1.0, 0.0]) - mix) * b
        glow = glow * (1 - a)
        for k in self.lodes_by((np.asarray(key) + 0.5) * C * CELL, C * CELL):
            much = np.clip(self._in(k, p) * 5.0, 0, 1)[:, None] * b
            if much.any():
                speck = 0.5 + 0.5 * rockwork._noise(p * 4.0, self._seed + 8)[:, None]
                hue = np.array(HUES.get(k.good, HUES["ore"]))
                col = col + (hue * (0.6 + 0.6 * speck) - col) * much * 0.85
                glow = glow + hue * much * np.clip(speck, 0, 1) * 0.16
        shut = self._shut(p + nor * 0.6)
        shut[mine] *= 0.5
        q = self.out(p)
        mid = self.out((np.asarray(key) + 0.5) * C * CELL)[0]
        q = (q - mid).astype(np.float32)
        nor = (nor @ self.F.T).astype(np.float32)
        col = np.clip(col, 0, 1).astype(np.float32)
        return {"origin": mid, "size": C * CELL, "radius": float(np.linalg.norm(q, axis=1).max()), "pos": q,
                "slide": np.zeros_like(q), "nor": nor, "nor2": nor, "col": col, "col2": col,
                "mix": np.clip(mix, 0, 1).astype(np.float32), "glow": glow.astype(np.float32),
                "shut": shut.astype(np.float32), "idx": np.ascontiguousarray(idx, np.uint32), "sea": None}

    def _shut(self, p):
        """How much of the sky rock's in the way of."""
        out = np.zeros(len(p))
        far = np.array([0.8, 1.8, 3.2, 5.5, 9.0, 15.0, 24.0])
        for way, w in (((0, 1, 0), 0.32), ((0.7, 0.7, 0), 0.17), ((-0.7, 0.7, 0), 0.17), ((0, 0.7, 0.7), 0.17),
                       ((0, 0.7, -0.7), 0.17)):
            q = p[:, None] + far[None, :, None] * np.array(way, float)
            out += w * (self.at(q.reshape(-1, 3)).reshape(len(p), -1) < 0).any(1)
        return out


def _back(q):
    return q[0], -q[1], -q[2], -q[3]


def _quaternion(m):
    """The turn that a matrix is (its columns: where x, y and z go)."""
    w = math.sqrt(max(0.0, 1 + m[0, 0] + m[1, 1] + m[2, 2])) / 2
    x = math.copysign(math.sqrt(max(0.0, 1 + m[0, 0] - m[1, 1] - m[2, 2])) / 2, m[2, 1] - m[1, 2])
    y = math.copysign(math.sqrt(max(0.0, 1 - m[0, 0] + m[1, 1] - m[2, 2])) / 2, m[0, 2] - m[2, 0])
    z = math.copysign(math.sqrt(max(0.0, 1 - m[0, 0] - m[1, 1] + m[2, 2])) / 2, m[1, 0] - m[0, 1])
    return ds.qunit(tuple(map(float, (w, x, y, z))))


class Groundworks:
    """What an outland.Outland has of it."""

    look_high = None                                     # metres over the sea that high() looks for a floor from

    def _start_delfs(self):
        self.delfs, self._told_digs, self._changes = [], 0, 0

    def dug(self):
        """What's been dug on this planet: [[x, y, z, r]], or a hall's [x, y, z, half its sizes, its turn]."""
        return self.f.setdefault("dug", {}).setdefault(self.key, [])

    def _delfs_about(self):
        """Those near you are made, and those far off let go. (They come out the same each time.)"""
        rows = self.dug()
        if not rows:
            self.delfs = []
            return
        ways = self.__dict__.setdefault("_ways", [])     # (the middles, in the order they were begun)
        if self._told_digs > len(rows):
            self._told_digs, self._ways, self.delfs = 0, [], []
            ways = self._ways
        for g in rows[self._told_digs:]:
            if not any(math.dist(g[:3], w) < REACH * 0.7 for w in ways):
                ways.append(tuple(g[:3]))
        self._told_digs = len(rows)
        have = {w.key: w for w in self.delfs}
        self.delfs = []
        for w in ways:
            far = math.dist(w, self.p)
            if w in have and far < ABOUT * 1.4:
                self.delfs.append(have[w])
            elif far < ABOUT:
                self.delfs.append(self._delf(w))
        new = self.ground.changes[self._changes:]
        self._changes = len(self.ground.changes)
        for w in self.delfs:
            if w.seen < self._changes and any(
                    math.dist(mul(tuple(d), self.R + h), w.key) < r + REACH + 60 for d, r, h in new[:]):
                w.reset()
            w.seen = self._changes

    def _delf(self, at):
        w = Delf(self.ground, unit(at), self.kind, self.info["seed"])
        w.key, w.seen = tuple(at), len(self.ground.changes)
        for g in self.dug():
            if math.dist(g[:3], at) < REACH + w._far(g):
                w._note(w.row(g))
        return w

    def _delf_at(self, p, off=1.0):
        """(one that a place is in reach of, the place in its axes), or None."""
        for w in self.delfs:
            if math.dist(p, w.key) < REACH + 4:
                q = w.inn(p)[0]
                if w.near(q, off):
                    return w, q
        return None

    def solid(self, p):
        """Whether a place is in the ground."""
        if size(p) >= self.R + self._face_high(unit(p)):
            return False
        return not any(math.dist(p, w.key) < REACH + 4 and w.near(q := w.inn(p)[0], 0.0) and w.air(q) > 0
                       for w in self.delfs)

    def _dug_floor(self, d, top):
        """For high(): the floor there, as metres over the sea; top: the ground's own. From look_high down, if that's
        said, or else from above."""
        look = top + 0.5 if self.look_high is None else self.look_high
        p = mul(d, self.R + min(look, top + 0.5))
        for w in self.delfs:
            if math.dist(p, w.key) > REACH + 40:
                continue
            x, y, z = w.inn(p)[0].tolist()
            i, j = int(x // CELL) + WIDE, int(z // CELL) + WIDE
            if not (0 <= i < 2 * WIDE and 0 <= j < 2 * WIDE) or look > top + 0.4 and not w.mask[i, j]:
                continue
            if look <= top + 0.4 and not w.near((x, y, z), 3.0) and not w.mask[i, j]:
                continue
            f = w.floor(x, y, z)
            if f is not None:
                return size(tuple(w.out((x, f, z))[0].tolist())) - self.R
        return top

    def footing(self, p):
        """high(), for somebody at a place: what's under them."""
        was, self.look_high = self.look_high, size(p) - self.R + 0.6
        try:
            return self.high(unit(p))
        finally:
            self.look_high = was

    def covered(self, p=None, deep=1.0):
        """Whether there's rock over a place (you), and it isn't out in the open."""
        p = self.p if p is None else p
        if not self.delfs or self.cave is not None:
            return False
        p = add(p, unit(p), 1.0)
        got = self._delf_at(p)
        return got is not None and got[0].whole(got[1])[0] < -deep and got[0].roofed(*got[1])

    def shut_in(self):
        """How far from the daylight you are, 0 to 1."""
        got = self._delf_at(add(self.p, self.up, 1.4))
        if got is None:
            return 0.0
        k = (float(got[0]._shut(np.array([got[1]]))[0]) - 0.4) / 0.55
        return max(0.0, min(1.0, k))

    def gone(self, p):
        """Whether the ground's own face has been dug away there (or next to it)."""
        for w in self.delfs:
            x, _, z = w.inn(p)[0].tolist()
            i, j = int(x // CELL) + WIDE, int(z // CELL) + WIDE
            if 1 < i < 2 * WIDE - 2 and 1 < j < 2 * WIDE - 2 and w.mask[i - 1:i + 2, j - 1:j + 2].any():
                return True
        return False

    def _delf_step(self, p, step):
        """A step, kept out of the rock that's been dug about in."""
        got = self._delf_at(add(p, step)) if self.delfs else None
        if got is None:
            return step
        w, _ = got
        x, y, z = w.inn(p)[0].tolist()
        v = w.F.T @ np.asarray(step, float)
        for k, (a, b) in enumerate(((v[0], v[2]), (v[0], 0.0), (0.0, v[2]))):
            for low in (0.0, 0.35):
                if w.open(x + a, y + low, z + b):
                    return step if k == 0 else tuple((w.F @ np.array([a, 0.0, b])).tolist())
        if w.open(x, y, z) or not (v[0] or v[2]):
            return (0.0, 0.0, 0.0)
        return mul(step, 0.5) if w.air((x + 3 * v[0], y + 0.9, z + 3 * v[2])) > w.air((x, y + 0.9, z)) else (
            0.0, 0.0, 0.0)                               # (out of a tight place, never further in)

    def _delf_roof(self, p, rise):
        """Whether your head's against it."""
        got = self._delf_at(add(p, unit(p), 1.8)) if self.delfs and rise > 0 else None
        return got is not None and got[0].air(got[1]) <= 0.1

    # ------------------------------------------------------------------ digging
    def may_dig(self, p, r=BITE):
        """"" or why nobody may."""
        d = unit(p)
        if not self.u.allows("caves") or self.cave is not None:
            return "No"
        if len(self.dug()) >= MOST:
            return "The ground's loose all round. Any more and it'd come down."
        if any(s.kind == "cave" and math.dist(s.p, p) < 9 for s in self.sites.values()):
            return "Too near the cave"
        if self.built(d, 3.0) and size(p) > self.R + self._face_high(d) - 9.0:
            return "Not under people's feet"
        if self.sea and size(p) - r < self.R + 0.4:
            return "Water's coming in"
        return ""

    def bite(self, p, r=BITE):
        """One bite out of the ground at a place: {item: how many}, or why not."""
        why = self.may_dig(p, r)
        return why or self._cut([*(round(c, 2) for c in p), r])

    def _cut(self, g):
        got = self._dig_row(g)
        out = {}
        from .underground import SOIL
        soil = SOIL.get(self.kind, "stone")
        for k, n in got.items():
            if k:
                out[k] = out.get(k, 0) + max(1, round(n * 0.9))
            elif n > 0.3:
                what = soil if self.rng.random() < 0.3 else "stone"
                out[what] = out.get(what, 0) + max(1, round(n * 0.4))
        if self.shared is not None:
            self.shared.dug("bite", g)
        if got:
            self.u.note("dig", self.key)
        return out

    def _dig_row(self, g):
        """It's kept, and made. {sort: cubic metres}."""
        self._delfs_about()
        rows = self.dug()
        got = None
        for w in self.delfs:
            if math.dist(g[:3], w.key) < REACH + w._far(g):
                k = w.cut(w.row(g))
                got = k if got is None else got
        rows.append(g)
        begun = len(self.delfs)
        self._delfs_about()
        if got is None and len(self.delfs) > begun:      # (somewhere new: it was all rock)
            w = self.delfs[-1]
            w.digs.pop()
            got = w.cut(w.row(g))
        for k in [k for k, n in self.nodes.items() if math.dist(n.p, g[:3]) < Delf._far(g) + 0.4]:
            del self.nodes[k]
            self.f["taken"][k] = self.u.time
        return got or {}

    def _hollow(self, mid, half, z):
        """A row for a room: its middle, half its sizes, and the way its length goes."""
        up = unit(mid)
        z = unit(sub(z, mul(up, dot(z, up))))
        q = _quaternion(np.stack([cross(up, z), up, z], 1))
        return [*(round(c, 2) for c in mid), *half, *(round(c, 5) for c in q)]

    def hall(self):
        """A hall where you stand, for a base of your own: cut clean, with a level floor. "" or why not."""
        up = self.up
        mid = add(self.p, up, HALL[1])
        why = self.may_dig(self.p, 0.3)
        if why:
            return why
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                q = add(add(add(self.p, up, HALL[1] * 2 + 2.0), self.ahead, a * HALL[2]), self.right(), b * HALL[0])
                if size(q) > self.R + self._face_high(unit(q)):
                    return "It wants more rock overhead: further in, or deeper"
        for item, n in self._cut(self._hollow(mid, HALL, self.ahead)).items():
            self._get(item, min(n, 60))
        return ""

    def room(self):
        """A passage into the rock ahead of you, and a room at the end of it. "" or why not."""
        up, z = self.up, self._flat(self.ahead)
        at = add(self.p, up, PASSAGE[1])
        far = next((i * 0.5 for i in range(1, 40) if self.solid(add(at, z, i * 0.5))), None)
        if far is None or far > 7.0:
            return "Stand nearer to the rock, and face it"
        mid = add(at, z, far + PASSAGE[2] - 1.0)
        end = add(add(self.p, up, ROOM[1]), z, far + PASSAGE[2] * 2 - 2.0 + ROOM[2])
        why = self.may_dig(end, 2.5)
        if why:
            return why
        if size(add(end, up, ROOM[1] + 1.0)) > self.R + self._face_high(unit(end)):
            return "There isn't rock enough there"
        for row in (self._hollow(mid, PASSAGE, z), self._hollow(end, ROOM, z)):
            for item, n in self._cut(row).items():
                self._get(item, min(n, 40))
        return ""
