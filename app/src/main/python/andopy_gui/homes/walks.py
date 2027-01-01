"""Who comes down the street of homes (street.py) when nobody has one there: some of those that live in the backrooms
(procibattle.backrooms.lurkers), who walk on its lawns and its road, and don't fit through a front door.

    s = Strays(building)                      # building(n): the plot's Building, or None if it isn't made yet
    for word, *more in s.step(dt, prey): ...  # as Lurker.step's; prey: its {"x", "z", "seen", "hidden"}
    s.rows(back)                              # [(Thing, matrix)], for a maker.hifi_view.View
"""
import math
import types

import numpy as np
from procibattle import backrooms as B
from procibattle.backrooms import world as BW

from andopy_gui.homes import street

CELL, N = 0.6, BW.N
KINDS = ("turnkey", "porter", "hushabout", "clerk")
MANY, NEAR, FAR = 3, 22.0, 60.0                          # how many there are; how far off they come, and go
STUFF = {"cloth": "cloth", "wallpaper": "cloth", "metal": "metal", "chrome": "metal", "brass": "metal",
         "wood": "boards", "plain": "composite"}


class _Walks(BW.World):
    """The street, as a grid of what can be walked on."""

    def __init__(self, building):                        # (it's made of none of its parent's levels)
        self.cell, self.building, self._made = CELL, building, {}
        self.level = types.SimpleNamespace(water=None, over=None, ground=0.0, height=6.0, name="street")

    def plan(self, cx, cz):
        got = self._made.get((cx, cz))
        if got is None:
            got = types.SimpleNamespace(
                what=np.zeros((N, N), np.uint8), low=np.zeros((N, N), bool), shut=np.zeros((N, N), bool),
                blind=np.zeros((N, N), bool), floor=np.zeros((N, N), np.float32), top=np.full((N, N), 6.0, np.float32))
            x0, z0, size = cx * N * CELL, cz * N * CELL, N * CELL
            whole = True
            for n in street.near(x0 + size / 2, size / 2 + street.WIDE):
                b = self.building(n)
                if b is None:
                    whole = False
                    continue
                base = street.base(n)
                for lo, hi in boxes(b):
                    a, c = (base @ (*lo, 1.0))[:3], (base @ (*hi, 1.0))[:3]
                    lo, hi = np.minimum(a, c), np.maximum(a, c)
                    i0, j0 = (max(0, math.floor((v - o) / CELL + 0.25)) for v, o in ((lo[0], x0), (lo[2], z0)))
                    i1, j1 = (min(N, math.ceil((v - o) / CELL - 0.25)) for v, o in ((hi[0], x0), (hi[2], z0)))
                    if i1 > i0 and j1 > j0:
                        (got.what if hi[1] > 1.4 else got.low)[i0:i1, j0:j1] = BW.WALL if hi[1] > 1.4 else True
            if whole:
                self._made[cx, cz] = got
        return got


def boxes(b):
    """What's in the way in a building, for somebody on the ground: [(least corner, most corner)]."""
    out = []
    for t in b.things():
        if t.hinge is None:
            for p in t.shape.pieces if t.shape is not None else ():
                q = np.asarray(p.points)
                lo, hi = q.min(0), q.max(0)
                if lo[1] < 1.2 and hi[1] > 0.45:
                    out.append((lo, hi))
            if t.shape is None:
                out.append(tuple(np.asarray(v) for v in t.box))
    return out


class _Stuff(dict):
    """The backrooms' materials, by what's nearest to them here."""

    def __missing__(self, name):
        from procibattle.hifi import surfaces
        return surfaces.INDEX[STUFF.get(name, "composite")]


class Strays:
    """See the module's doc."""

    def __init__(self, building, seed=0):
        self.world, self.rng = _Walks(building), np.random.default_rng([seed, 41])
        import random
        self.dice = random.Random(seed)
        self.all, self.wait, self._gpu = [], 6.0, {}

    def step(self, dt, prey, noises=()):
        """What they say and do: Lurker.step's words, each with who it was at its end."""
        out, w = [], self.world
        self.all = [q for q in self.all if math.hypot(q.x - prey["x"], q.z - prey["z"]) < FAR]
        self.wait -= dt
        if self.wait <= 0 and len(self.all) < MANY:
            self.wait = self.dice.uniform(9.0, 20.0)
            a = self.dice.choice((-1, 1)) * self.dice.uniform(NEAR, NEAR + 14.0)
            x, z = prey["x"] + a, self.dice.uniform(street.LAWN, street.ACROSS - street.LAWN)
            if not w.solid(x, z):
                self.all.append(B.lurkers.Lurker(w, self.dice.choice(KINDS), x, z, self.dice))
        for q in self.all:
            out += [(*e, q) for e in q.step(dt, prey, noises)]
        return out

    def gone(self):
        """Nobody's there now. How many went."""
        n, self.all = len(self.all), []
        return n

    def rows(self, back):
        out = []
        for q in self.all:
            for part, m in zip(self._things(q.kind), q.parts()):
                if part is not None:
                    out.append((part, back @ q.matrix() @ m))
        return out

    def _things(self, kind):
        """Its parts on the GPU, one by one."""
        if kind not in self._gpu:
            from procibattle.hifi import surfaces

            from andopy_gui.maker import hifi_view
            s, out = B.lurkers.body(kind, _Stuff()), []
            pos, nor, uv, col, mat = (np.concatenate([p[k] for p in s.parts]) for k in range(5))
            idx = np.concatenate([p[5] for p in s.parts])
            glow = col[:, 3] > 0
            mat[glow, 0] = surfaces.INDEX["lit"]
            for k in range(int(mat[:, 1].max()) + 1):
                tris = idx[mat[idx[:, 0], 1] == k]
                if not len(tris):
                    out.append(None)
                    continue
                used, new = np.unique(tris, return_inverse=True)
                m = np.stack([mat[used, 0], col[used, 3]], -1).astype(np.float32)
                c = np.concatenate([col[used, :3], np.ones((len(used), 1))], -1).astype(np.float32)
                out.append(hifi_view.Thing({"pos": pos[used], "nor": nor[used], "uv": uv[used], "col": c, "mat": m,
                                            "idx": new.reshape(-1, 3).astype(np.uint32)}))
            self._gpu[kind] = out
        return self._gpu[kind]

    def delete(self):
        for parts in self._gpu.values():
            for p in parts:
                if p is not None:
                    p.delete()
        self._gpu = {}
