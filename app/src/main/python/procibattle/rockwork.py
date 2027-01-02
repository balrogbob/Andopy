"""Asteroids that are dug into: by hand, with a beam, by what hits them, and by whoever builds in them.

    k = scene.rocks[0]                                   # a skirmish.Rock
    w = scene.work_on(k)                                 # its Work: the rock close to, in its own axes (metres)
    w.face(p)                                            # how far out of the rock a place is (less than 0: in it)
    scene.dig_rock(k, p, 1.0)                            # a bite: {"copper": tonnes, ...}
    w.lodes                                              # [Lode]: where its ore is; they're made once it's looked at
    w.skin(), w.stale, w.arrays(chunk)                   # for a renderer, and for what walks on it: geo's arrays

A rock nobody has touched is a mesh. Where it's dug, the facets that were bitten into go, and what's in their place is
a grid of numbers, CELL metres apart (how far it is to the rock's face), drawn as a smooth surface through them. So a
rock is as fine as one likes where somebody's been at it, and costs nothing where nobody has. What's kept is the bites.

Ore lies in lodes. They're there from the first scan, bite or shot, the same ones each time, and hold together what the
rock held for a ship's beam. What's between them is rock.

A rock that's been worked on stands still from then on, and stays, however little is left in it. Rocks is what a
skirmish.Scene has of it; u.you.more["rocks"] keeps it. Needs numpy for Work, and nothing for the rest.
"""
import math
import random
from dataclasses import dataclass

from . import deepspace as ds

CELL, C = 0.5, 16                                        # metres between the numbers; cells along a chunk
DENSE, STONE = 0.25, 0.02                                # tonnes a cubic metre: of ore in a lode, of plain rock
MOST, SCARS = 6000, 900                                  # bites a rock: all told, and those that are only shots
KEPT = 60                                                # rocks that are remembered, besides those with a base
DEEP = 4.0                                               # metres: further from its face than that it's all the same
TOLD = 150                                               # bites in one message to a friend
HAUL = 3000.0                                            # metres: what you cut by hand gets to your ship from so far
CREEP = 0.5                                              # m/s: no rock's face goes faster than that, turning


@dataclass
class Rock:
    """One that's about. (What's at sea instead, a seaholds.Mooring, says so: sea.)"""
    key: tuple
    at: tuple  # on the chart
    size: float
    seed: int
    good: str
    left: float  # tonnes

    sea = False


@dataclass
class Lode:
    at: tuple                                            # in the rock's own axes
    r: float
    good: str
    whole: float                                         # tonnes
    left: float


def turned_by(seed, a):
    """A rock's turning: so far round the axis it has."""
    return ds.qabout(ds.unit((math.sin(seed), 1.0, math.cos(seed * 1.7))), a)


def name_of(key):
    return ":".join(map(str, key))


def tonnes(big):
    """What's in a rock so many metres across."""
    return big**1.6 / 14.0


def _noise(p, seed):
    """Lumps some metres big, about -1 to 1, the same ones at the same place."""
    import numpy as np
    rng = np.random.default_rng(seed)
    out = np.zeros(len(p))
    for k, much in ((0.9, 0.5), (1.7, 0.3), (3.1, 0.2)):
        a, b = rng.normal(size=(2, 3))
        out += much * np.sin(p @ a * k + 1.7 * np.sin(p @ b * k * 0.7 + seed % 7)) * np.cos(p @ np.roll(b, 1) * k)
    return out


class Work:
    """See the module doc. has: {good: share} of the belt it's in; kept: what save() gave."""

    def __init__(self, seed, size, good="ore", has=None, colour=(0.40, 0.37, 0.34), vein=None, kept=None):
        import numpy as np

        from .hifi import wild
        self.seed, self.size, self.good, self.has = seed, size, good, dict(has or {good: 1.0})
        self.colour, self.vein = colour, vein or (lambda g: (0.5, 0.6, 0.9))
        self.n = n = int(min(96, max(26, size * 0.785 / 1.5)))
        self.rng, self._seed, self.shape, self.high = wild.rock_form(seed % 7 + 1)
        self.D = wild.cube_sides(n)
        d = self.D.reshape(-1, 3)
        self._r = self.high(d)
        self.P = (d * self._r[:, None] * self.shape * size / 2).reshape(self.D.shape)
        P = self.P
        a, b, c, e = P[:, :-1, :-1], P[:, :-1, 1:], P[:, 1:, 1:], P[:, 1:, :-1]
        self._split = np.cross(a, c)                     # (the plane from the middle through a facet's diagonal)
        self._side = np.sign((self._split * b).sum(-1))
        flat = []
        for t in ((a, b, c), (a, c, e)):
            m = np.cross(t[1] - t[0], t[2] - t[0])
            m /= np.maximum(np.linalg.norm(m, axis=-1, keepdims=True), 1e-12)
            flat.append(m * np.sign((m * t[0]).sum(-1, keepdims=True)))
        self._flat = np.stack(flat)
        self._quad = (a + b + c + e) / 4
        self._wide = np.sqrt(np.max([((q - self._quad)**2).sum(-1) for q in (a, b, c, e)], 0))
        self.hidden = np.zeros(self._quad.shape[:3], bool)
        self.grids, self.stale, self.turn = {}, set(), 0  # (turn: how many times the skin has changed)
        self._look = self._skin = self._lodes = None
        kept = kept or {}
        self.digs = []
        self.taken = list(kept.get("taken", ()))
        self.scars = int(kept.get("scars", 0))
        for g in kept.get("digs", ()):
            self._note([float(v) for v in g])

    def save(self):
        taken = [round(k.whole - k.left, 3) for k in self._lodes] if self._lodes is not None else self.taken
        return {"digs": [list(g) for g in self.digs], "taken": taken, "scars": self.scars}

    # ------------------------------------------------------------------ where its face is
    def _facet(self, p):
        """Which facet each place is over: (side, row, column), and how far along in it."""
        import numpy as np
        q = p / self.shape
        ax = np.abs(q).argmax(1)
        k = np.arange(len(q))
        m = q[k, ax]
        m = np.where(np.abs(m) < 1e-9, 1e-9, m)
        g = np.stack([q[k, (ax + 1) % 3] / m, q[k, (ax + 2) % 3] / np.abs(m)], 1)
        g = (np.arctan(g) * (4 / math.pi) + 1) * 0.5 * self.n
        i = np.clip(g.astype(int), 0, self.n - 1)
        return (ax * 2 + (m < 0), i[:, 0], i[:, 1]), g - i

    def whole(self, p):
        """How far out of the rock places are, as it was before anybody dug."""
        import numpy as np
        p = np.asarray(p, float).reshape(-1, 3)
        f, _ = self._facet(p)
        half = ((self._split[f] * p).sum(1) * self._side[f] < 0).astype(int)
        return (self._flat[(half, *f)] * (p - self.P[:, :-1, :-1][f])).sum(1)

    def _bite(self, g, p):
        """How far inside a bite places are."""
        import numpy as np
        if len(g) == 4:
            d = np.linalg.norm(p - g[:3], axis=1)
            return g[3] - d + 0.22 * min(1.0, g[3] * 0.6) * _noise(p, self._seed)
        x = np.asarray(p - g[:3]) @ self._axes(g[6:10])  # a room's: a box, and how it's turned
        q = np.abs(x) - g[3:6]
        return -(np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0))

    @staticmethod
    def _axes(q):
        import numpy as np
        return np.array([ds.qturn(tuple(q), e) for e in ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0))]).T

    def face(self, p):
        """How far out of the rock places are, as it is."""
        import numpy as np
        p = np.asarray(p, float).reshape(-1, 3)
        v = np.clip(self.whole(p), -DEEP, DEEP)
        for g in self.digs:
            near = (np.abs(p - g[:3]) < self._far(g)).all(1)
            if near.any():
                v[near] = np.maximum(v[near], self._bite(g, p[near]))
        return v

    def at(self, p):
        """The same, quicker and a little rougher: out of the numbers where there are any. For what's in the way."""
        import numpy as np
        p = np.asarray(p, float).reshape(-1, 3)
        v = self.whole(p)
        keys = np.floor(p / (CELL * C)).astype(int)
        for key in {tuple(k) for k in keys.tolist()}:
            if key in self.grids or key in self.stale:
                some = (keys == key).all(1)
                g = p[some] / CELL - np.asarray(key) * C + 1
                v[some] = _between(self._grid(key)[..., None], g)[:, 0]
        return v

    def meets(self, at, way, far):
        """How far off its face is, some way: None if it isn't within reach."""
        import numpy as np
        t = np.arange(0.0, far, CELL * 0.4)
        v = self.at(np.asarray(at, float) + np.asarray(way, float) * t[:, None])
        i = np.argmax(v < 0)
        if v[i] >= 0:
            return None
        return float(t[i]) if i == 0 else float(t[i - 1] + (t[i] - t[i - 1]) * v[i - 1] / (v[i - 1] - v[i]))

    @staticmethod
    def _far(g):
        return g[3] + 0.3 if len(g) == 4 else math.sqrt(g[3]**2 + g[4]**2 + g[5]**2)

    # ------------------------------------------------------------------ digging
    def _points(self, key):
        import numpy as np
        a = np.arange(-1, C + 3)
        g = np.stack(np.meshgrid(a, a, a, indexing="ij"), -1).reshape(-1, 3)
        return (g + np.asarray(key) * C) * CELL

    def _grid(self, key):
        """A chunk's numbers, made when they're first wanted."""
        import numpy as np
        v = self.grids.get(key)
        if v is None:
            p = self._points(key)
            v = np.clip(self.whole(p), -DEEP, DEEP)
            lo, hi = p[0], p[-1]
            for g in self.digs:
                if ((np.asarray(g[:3]) + self._far(g) > lo) & (np.asarray(g[:3]) - self._far(g) < hi)).all():
                    v = np.maximum(v, self._bite(g, p))
            self.grids[key] = v = v.astype(np.float32).reshape((C + 4, ) * 3)
        return v

    def _chunks(self, lo, hi):
        """Those that show, or lean on, what's between two corners."""
        import numpy as np
        a = np.floor((np.asarray(lo) / CELL - 3) / C).astype(int)
        b = np.floor((np.asarray(hi) / CELL + 2) / C).astype(int)
        return [(i, j, k) for i in range(a[0], b[0] + 1) for j in range(a[1], b[1] + 1) for k in range(a[2], b[2] + 1)]

    def _note(self, g):
        """A bite, and what has to be drawn anew for it. How much of each chunk it took: {chunk: what's gone}."""
        import numpy as np
        at, r = np.asarray(g[:3]), self._far(g)
        todo = self._chunks(at - r, at + r)
        old = [k for k in todo if k in self.grids]
        for k in old:
            p = self._points(k)
            self.grids[k] = np.maximum(self.grids[k], self._bite(g, p).reshape((C + 4, ) * 3)).astype(np.float32)
        self.digs.append(g)
        self.stale.update(todo)
        new = ~self.hidden & (np.linalg.norm(self._quad - at, axis=-1) < self._wide + r + CELL)
        if new.any():
            self.hidden |= new
            self.turn += 1
            half = self._wide[new][:, None]
            for lo, hi in zip(self._quad[new] - half, self._quad[new] + half):
                self.stale.update(k for k in self._chunks(lo, hi) if k not in self.grids)
            self.stale.update(k for k in self._near_edge(at, r + 2 * float(self._wide[new].max())))

    def _near_edge(self, at, r):
        import numpy as np
        mid = (np.array(list(self.grids) or np.zeros((0, 3))).reshape(-1, 3) + 0.5) * C * CELL
        return [k for k, m in zip(list(self.grids), mid) if np.linalg.norm(m - at) < r + C * CELL]

    def dig(self, at, r, box=None, scar=False):
        """A round bite, r metres, or a room's: box = (half as wide, high, deep), q. {good: tonnes}, with plain stone as
        ""; None if there was nothing there, or there's been enough dug here."""
        import numpy as np
        if len(self.digs) >= MOST or scar and self.scars >= SCARS:
            return None
        g = [round(float(v), 3) for v in (*at, *((r, ) if box is None else (*box[0], *box[1])))]
        far = self._far(g)
        a = [np.arange(math.ceil((g[i] - far) / CELL), math.floor((g[i] + far) / CELL) + 1) for i in range(3)]
        p = np.stack(np.meshgrid(*a, indexing="ij"), -1).reshape(-1, 3) * CELL
        p = p[(self._bite(g, p) > 0) & (self.whole(p) < 0)] if len(p) else p
        p = p[self._still(p)]
        if not len(p):
            return None
        got, one = {}, CELL**3
        rest = np.ones(len(p), bool)
        for k in self.lodes:
            there = rest & (self._in(k, p) > 0)
            n = int(there.sum())
            if n:
                rest &= ~there
                t = min(k.left, n * one * DENSE)
                k.left -= t
                got[k.good] = got.get(k.good, 0.0) + t
        got[""] = int(rest.sum()) * one * STONE
        self.scars += bool(scar)
        self._note(g)
        return got

    def _still(self, p):
        """Which of some places are rock yet."""
        import numpy as np
        out = np.ones(len(p), bool)
        if not len(p):
            return out
        cells = np.round(p / CELL).astype(int)
        keys = np.floor_divide(cells, C)
        for key in {tuple(k) for k in keys.tolist()}:
            some = (keys == key).all(1)
            if any(np.linalg.norm(np.asarray(g[:3]) - (np.asarray(key) + 0.5) * C * CELL) < self._far(g) + C * CELL
                   for g in self.digs):
                i = cells[some] - np.asarray(key) * C + 1
                out[some] = self._grid(key)[tuple(i.T)] < 0
        return out

    # ------------------------------------------------------------------ ore
    @property
    def lodes(self):
        if self._lodes is None:
            self._lodes = self._seeded()
            for k, t in zip(self._lodes, self.taken):
                k.left = max(0.0, k.whole - t)
        return self._lodes

    def _seeded(self):
        r = random.Random(f"lodes-{self.seed}-{self.size:.2f}")
        n = int(min(14, 2 + self.size / 45))
        share = [r.uniform(0.6, 1.4) for _ in range(n)]
        out, all_ = [], tonnes(self.size)
        for i, s in enumerate(share):
            good = self.good if i < max(1, round(n * 0.7)) else r.choices(list(self.has), self.has.values())[0]
            t = all_ * s / sum(share)
            big = min(self.size * 0.2, (3 * t / (4 * math.pi * DENSE))**(1 / 3))
            for _ in range(20):
                way = ds.unit((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)))
                out_ = self._out(way)
                far = out_ - big * 0.55 if i % 3 == 0 else out_ * r.uniform(0.15, 0.75)  # (some show in its face)
                at = ds.mul(way, max(0.0, far))
                if all(math.dist(at, o.at) > big + o.r for o in out):
                    break
            out.append(Lode(at, big, good, t, t))
        return out

    def _out(self, way):
        """How far from the middle its face is, some way."""
        import numpy as np
        q = np.asarray(way, float) / self.shape
        long = float(np.linalg.norm(q))
        return float(self.high(q[None] / long)[0]) * self.size / 2 / long

    def _in(self, k, p):
        """How deep in a lode places are: less than 0, not at all."""
        import numpy as np
        return 1.0 - np.linalg.norm(p - np.asarray(k.at), axis=1) / k.r + 0.25 * _noise(p, self._seed + 3)

    # ------------------------------------------------------------------ for whoever draws it, or walks on it
    def _outside(self):
        """(normals, colours and openness, ore) of its own facets' corners."""
        import numpy as np
        if self._look is None:
            from .hifi.wild import _bumps, rock_ore
            d, e = self.D.reshape(-1, 3), 0.02
            t1 = np.cross(d, np.where(np.abs(d[:, 1:2]) < 0.9, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)))
            t1 /= np.linalg.norm(t1, axis=1, keepdims=True)
            t2 = np.cross(d, t1)

            def at(q):
                q = q / np.linalg.norm(q, axis=1, keepdims=True)
                return q * self.high(q)[:, None] * self.shape

            nor = np.cross(at(d + t1 * e) - at(d - t1 * e), at(d + t2 * e) - at(d - t2 * e))
            nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-12)
            nor *= np.sign((nor * d).sum(1, keepdims=True))
            col = np.ones((len(d), 4))
            col[:, :3] = np.array(self.colour) * (1.0 + 0.16 * _bumps(d, self._seed + 5, 3))[:, None]
            col[:, 3] = np.clip(0.75 + (self._r - 1.0) * 1.3, 0.35, 1.0)
            ore = rock_ore(d, self._seed)
            col[:, :3] += (np.array(self.vein(self.good)) - col[:, :3]) * ore[:, None] * 0.9
            col[:, :3] = np.clip(col[:, :3], 0, 1)
            k = self.P.shape[:3]
            self._look = nor.reshape(*k, 3), col.reshape(*k, 4), ore.reshape(k)
        return self._look

    def skin(self):
        """What nobody's dug into of it, and the crystals that stand on that: geo's arrays."""
        import numpy as np

        from .hifi import geo, wild
        from .hifi.surfaces import INDEX
        if self._skin is None:
            nor, col, ore = self._outside()
            m = self.n + 1
            k = np.arange(6 * m * m).reshape(6, m, m)
            q = np.stack([k[:, :-1, :-1], k[:, :-1, 1:], k[:, 1:, 1:], k[:, 1:, :-1]], -1).reshape(-1, 4)
            P, N = self.P.reshape(-1, 3), nor.reshape(-1, 3)
            idx = _outward(P, N, np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]))
            p, n, uv, idx, c, o = geo.sides(P, N, idx, col.reshape(-1, 4), ore.reshape(-1))
            a = _packed(p, n, uv, c, np.stack([np.full(len(p), INDEX["rock"]), o * 0.35], 1), idx)
            s = geo.Solid()

            def at(d):
                return d / np.linalg.norm(d, axis=1, keepdims=True) * self.high(d)[:, None] * self.shape

            self._feet = np.array(wild.rock_crystals(s, self.rng, at, self.size, self.vein(self.good)))
            part = np.repeat(np.arange(len(s.parts)), [len(x[5]) for x in s.parts])
            c = s.arrays()
            self._spikes = []                            # (places all through each of them)
            for i, foot in enumerate(self._feet):
                v = np.unique(c["pos"][c["idx"][part == i].ravel()], axis=0)
                self._spikes.append((foot + (v[:, None] - foot) * np.linspace(0, 1, 24)[:, None]).reshape(-1, 3))
            c["idx"] = c["idx"] + len(a["pos"])
            self._skin = {k: np.concatenate([a[k], c[k]]) for k in a}, len(a["idx"]), part
        a, n, part = self._skin
        gone = self.hidden.reshape(-1)
        stands = self.at(self._feet * 0.98) < 0
        rooms = [g for g in self.digs if len(g) > 4]
        for i in np.flatnonzero(stands) if rooms else ():                # (nor in a room, or a hangar's lane)
            p = self._spikes[i]
            stands[i] = not any((self._bite(g, p[near]) > -0.5).any() for g in rooms
                                if (near := (np.abs(p - g[:3]) < self._far(g) + 0.5).all(1)).any())
        return dict(a, idx=a["idx"][np.concatenate([~gone, ~gone, stands[part]])])

    def arrays(self, key):
        """A chunk of what's been dug: geo's arrays."""
        import numpy as np

        from .hifi.geo import sides
        from .hifi.sculpt import nets
        from .hifi.surfaces import INDEX
        self.stale.discard(key)
        v = self._grid(key)
        if not (v.min() < 0 < v.max()):
            return _nothing()
        p, idx = nets(v[1:-1, 1:-1, 1:-1], np.asarray(key) * C * CELL, CELL, piece=True)
        if not len(idx):
            return _nothing()
        # what's still its own face is as the facet was, and is there only where that has gone
        (f, i, j), t = self._facet(p)
        mine = np.abs(self.whole(p)) < 0.12
        keep = ~mine | self.hidden[f, i, j]
        idx = idx[keep[idx].any(1)]
        if not len(idx):
            return _nothing()
        g = p / CELL - np.asarray(key) * C + 1
        slope = np.stack(np.gradient(v), -1)
        nor = _between(slope, g)
        nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
        idx = _outward(p, nor, idx)
        col, mat = np.ones((len(p), 4)), np.zeros((len(p), 2))
        mat[:, 0] = INDEX["rock"]
        band = 0.86 + 0.12 * np.sin(p[:, 1] * 1.9 + 2 * np.sin(p[:, 0] * 0.31) + 2 * np.sin(p[:, 2] * 0.27))
        col[:, :3] = np.array(self.colour) * 0.9 * band[:, None]
        deep = np.clip(-self.whole(p), 0, None)
        col[:, 3] = np.clip(0.85 - deep * 0.09, 0.04, 1.0)  # (no sun down there)
        for k in self.lodes:
            if np.linalg.norm((np.asarray(key) + 0.5) * C * CELL - k.at) < k.r * 1.4 + C * CELL:
                much = np.clip(self._in(k, p) * 5.0, 0, 1)[:, None]
                speck = 0.55 + 0.45 * _noise(p * 4.0, self._seed + 8)[:, None]
                col[:, :3] += (np.array(self.vein(k.good)) * (0.55 + 0.45 * speck) - col[:, :3]) * much * 0.85
                mat[:, 1] = np.maximum(mat[:, 1], (much * np.clip(speck, 0, 1) * 0.5)[:, 0])
        if mine.any():
            N, K, O = self._outside()
            w = np.stack([(1 - t[:, 0]) * (1 - t[:, 1]), (1 - t[:, 0]) * t[:, 1], t[:, 0] * t[:, 1],
                          t[:, 0] * (1 - t[:, 1])], 1)[mine]
            f, i, j = f[mine], i[mine], j[mine]

            def mixed(a):
                q = np.stack([a[f, i, j], a[f, i, j + 1], a[f, i + 1, j + 1], a[f, i + 1, j]], 1)
                return (q * w.reshape(*w.shape, *(1, ) * (q.ndim - 2))).sum(1)

            nor[mine], col[mine], mat[mine, 1] = mixed(N), mixed(K), mixed(O) * 0.35
        p, nor, uv, idx, col, mat = sides(p, nor, idx, np.clip(col, 0, 1), mat)
        return _packed(p, nor, uv, col, mat, idx)


class Rocks:
    """What a Scene has of it."""

    def _start_rocks(self):
        self._cut, self._moaned = {}, -99.0  # (tonnes cut by hand, not told of yet)
        self.works, self._stones = {}, {}  # {key: Work}, {key: Rock}: those that are about
        self.mined.update({tuple(r["key"]): r.get("mined", 0.0) for r in self._worked().values()})

    def _worked(self):
        """{name: what's kept of it} of the rocks somebody has been at."""
        return self.u.you.more.setdefault("rocks", {})

    def _same_rocks(self, new):
        """The rocks that are about, each the one it was."""
        for i, k in enumerate(new):
            new[i] = self._stones.get(k.key, k)
        self._stones = {k.key: k for k in (*new, *self._moor())}
        for key in [k for k in self.works if k not in self._stones]:
            del self.works[key]
        return new

    def rock_turned(self, k):
        """How a rock's turned (a quaternion): slowly, unless it's been worked on."""
        if k.sea:
            return k.q
        r = self.rock_kept(k)
        a = r["turn"] if r is not None else self._angle(k)
        return turned_by(k.seed, a)

    def _angle(self, k):
        return (k.seed + self.u.time * min(0.02 + (k.seed % 5) * 0.008, CREEP / (k.size * 0.6))) % (2 * math.pi)

    def in_rock(self, k, v):
        """A place (from you), in a rock's own axes."""
        return ds.qback(self.rock_turned(k), ds.sub(v, self.rel(k.at)))

    def work_on(self, k):
        """A rock as it is close to: its Work."""
        w = self.works.get(k.key)
        if w is None and k.sea:
            w = self.works[k.key] = self.bed_of(k)
        if w is None:
            place = self.u.places.get(k.key[0])
            kept = self.rock_kept(k)
            w = self.works[k.key] = Work(k.seed, k.size, k.good, place.has if place else None,
                                         vein=self.rock_hue, kept=kept)
        return w

    @staticmethod
    def rock_hue(good):
        """The colour of an ore; a game puts its own here."""
        return {"copper": (0.85, 0.45, 0.22), "ice": (0.55, 0.80, 1.0), "nickel": (0.80, 0.84, 0.72)}.get(
            good, (0.62, 0.50, 0.38))

    def _record(self, k):
        """What's kept of a rock, from now on."""
        all_, name = self._worked(), name_of(k.key)
        r = all_.get(name)
        if r is None:
            a = self._angle(k)
            spare = [n for n, o in all_.items() if not o.get("base") and o["key"][0:1] and
                     tuple(o["key"]) not in self._stones]
            if len(all_) >= KEPT and spare:
                del all_[min(spare, key=lambda n: len(all_[n].get("digs", ())))]
            r = all_[name] = {"key": list(k.key), "turn": a, "mined": self.mined.get(k.key, 0.0)}
        return r

    def _keep_rock(self, k, w):
        r = self._record(k)
        r.update(w.save())
        r["mined"] = self.mined.get(k.key, 0.0)
        return r

    def dig_rock(self, k, at, r, box=None, scar=False, told=False):
        """Rock taken out of a rock, at a place in its own axes: {good: tonnes}, or None if nothing came of it. scar: by
        a shot; told: a friend's, who has what's in it."""
        if k.sea:
            return None
        w = self.work_on(k)
        got = w.dig(at, r, box, scar)
        if got is None:
            return None
        ore = sum(n for g, n in got.items() if g)
        k.left = max(0.0, k.left - ore)
        self.mined[k.key] = self.mined.get(k.key, 0.0) + ore
        self._keep_rock(k, w)
        if self.u.shared is not None and not told:
            self.u.shared.put("dig", list(k.key), self.rock_kept(k)["turn"], *w.digs[-1])
        return got

    def cut_rock(self, k, at, r):
        """The same by hand, in a suit: the ore goes across to your ship, if she's near. What came of it, or None."""
        got = self.dig_rock(k, at, r)
        m = self.walked
        if got is None:
            return None
        near = m is not None and ds.size(self.rel(m.ship.at)) < HAUL
        for g, n in got.items():
            if not g or n <= 0:
                continue
            took = self.u.gain(g, n, self.u.craft(m.craft)) if near else 0.0
            self._cut[g] = self._cut.get(g, 0.0) + took
            if took < n * 0.5 and self.u.time > self._moaned + 20.0:
                self._moaned = self.u.time
                self.events.append(("full", "", 0) if near else ("nobody", "", 0))
            if self._cut[g] >= 1.0:
                self.events.append(("mined", g, self._cut[g]))
                self.u.note("mine", g, self._cut[g])
                self._cut[g] = 0.0
        return got

    def _told_dig(self, key, turn, *bites):
        """A friend's bites, in a rock that's about or isn't."""
        key = (key[0], *map(int, key[1:]))
        k, r = self._stones.get(key), self._worked().get(name_of(key))
        if key[0] not in self.u.places:
            return
        if r is None:
            r = self._worked()[name_of(key)] = {"key": list(key), "turn": turn, "mined": self.mined.get(key, 0.0)}
        had = {tuple(g) for g in r.get("digs", ())}
        for g in bites:
            if len(g) not in (4, 10) or tuple(g) in had:
                continue
            if k is not None:
                self.dig_rock(k, g[:3], g[3], None if len(g) == 4 else (g[3:6], g[6:10]), told=True)
            elif len(r.setdefault("digs", [])) < MOST:
                r["digs"].append(list(g))

    def tell_rocks(self):
        """For a friend who's just come: how the rocks of this system have been dug, and what's built on them."""
        for r in list(self._worked().values()):
            if (r.get("base") or {}).get("sea") and r["base"]["system"] == self.system:
                self.send_base(r["key"])
                continue
            p = self.u.places.get(r["key"][0])
            if p is None or p.system != self.system:
                continue
            digs = r.get("digs", [])
            for i in range(0, len(digs), TOLD):
                self.u.shared.put("dug", r["key"], r["turn"], digs[i:i + TOLD])
            self.send_base(r["key"])

    def lodes_of(self, k):
        """Where a rock's ore is: they're known from now on."""
        w = self.work_on(k)
        w.lodes
        self._keep_rock(k, w)["known"] = True
        return w.lodes

    def rock_kept(self, k):
        """What's kept of a rock that's been worked on, or None."""
        return self._worked().get(name_of(k.key))

    def rock_known(self, k):
        """Whether its lodes have been seen."""
        return bool((self.rock_kept(k) or {}).get("known"))

    def rock_ahead(self, far=3000.0):
        """The rock you look at, or None."""
        best = None
        for k in self._stones.values():
            if k.sea:
                continue
            v = self.rel(k.at)
            along = ds.dot(v, self.ship.ahead)
            off = math.sqrt(max(0.0, ds.dot(v, v) - along * along))
            if along > 0 and ds.size(v) - k.size * 0.5 < far and off < k.size * 0.5 + along * 0.05 and \
                    (best is None or along < best[0]):
                best = along, k
        return best[1] if best else None

    def _scar(self, k, q, hurt):
        """A shot has hit a rock, somewhere (from you): a crater."""
        if ds.size(q) > 2500.0 or (self.rock_kept(k) or {}).get("base"):
            return
        w = self.work_on(k)
        p = self.in_rock(k, q)
        way = ds.unit(p)
        self.dig_rock(k, ds.mul(way, w._out(way)), min(5.0, 0.35 * hurt**0.42), scar=True)

    def _bored(self, k, got, dt):
        """A ship's beam at a rock: what it has had comes out of its lodes, and a hole goes in."""
        w = self.works.get(k.key)
        if w is not None:
            all_ = sum(o.left for o in w.lodes)
            if all_ > k.left:
                for o in w.lodes:
                    o.left *= k.left / all_
        self._bores = getattr(self, "_bores", 0.0) + dt
        if self._bores < 0.5 or (self.rock_kept(k) or {}).get("base"):
            return
        self._bores = 0.0
        q = ds.mul(self.ship.ahead, 1.0)
        v = self.rel(k.at)
        along = ds.dot(v, q)
        off2 = ds.dot(v, v) - along * along
        r = k.size * 0.45
        p = self.in_rock(k, ds.mul(q, along - math.sqrt(max(0.0, r * r - off2))))
        way = ds.unit(p)
        w = self.work_on(k)
        big = {"S": 0.9, "M": 1.3, "L": 2.2}.get(self.ship.spec["size"], 3.0)
        at = ds.mul(way, w._out(way))
        for _ in range(6):  # (as deep as it's gone already)
            if w.at(at)[0] < 0:
                break
            at = ds.mul(way, max(0.0, ds.size(at) - big))
        taken = [o.left for o in w.lodes]
        got = w.dig(at, big, scar=True)
        for o, t in zip(w.lodes, taken):  # (that's in your hold already)
            o.left = t
        if got is not None:
            self._keep_rock(k, w)
            if self.u.shared is not None:
                self.u.shared.put("dig", list(k.key), self.rock_kept(k)["turn"], *w.digs[-1])


def _between(a, g):
    """Numbers of a grid, at places between."""
    import numpy as np
    g = np.clip(g, 0, np.array(a.shape[:3]) - 1.001)
    i = g.astype(int)
    t = g - i
    out = 0.0
    for c in range(8):
        k = np.array((c >> 2 & 1, c >> 1 & 1, c & 1))
        w = np.abs(1 - k - t).prod(1)
        out = out + w[:, None] * a[tuple((i + k).T)]
    return out


def _outward(p, n, idx):
    """Triangles wound the way their corners' normals go."""
    import numpy as np
    if not len(idx):
        return idx
    m = np.cross(p[idx[:, 1]] - p[idx[:, 0]], p[idx[:, 2]] - p[idx[:, 0]])
    return np.where((m * n[idx].sum(1)).sum(1)[:, None] < 0, idx[:, ::-1], idx)


def _packed(p, n, uv, col, mat, idx):
    import numpy as np
    out = {k: np.ascontiguousarray(v, np.float32) for k, v in
           (("pos", p), ("nor", n), ("uv", uv), ("col", col), ("mat", mat))}
    out["idx"] = np.ascontiguousarray(idx, np.uint32)
    return out


def _nothing():
    from .hifi.geo import Solid
    return Solid().arrays()
