"""Smooth bodies out of simple ones: capsules and balls that melt into each other, turned into a mesh with its normals,
the shade in its creases, and how much each point follows each bone.

    f = Field()
    f.cone((0, 1, 0), (0, 1.5, 0), 0.14, 0.12, bone=2)          # tapered capsules, each following a bone
    f.ball((0, 1.7, 0), (0.08, 0.1, 0.09), bone=4, melt=0.03)   # melt: how far it blends into what's before it
    f.cut_ball((0.03, 1.7, 0.1), 0.02)                          # dents
    part = f.mesh(0.01, off=0.004, keep=[((0, 0.4, 0), (0, 1, 0))])   # a shell of it: only what's above y 0.4

Clothes are shells of the body under them, cut off by planes, so they fit whoever wears them.
"""
import numpy as np


class Field:
    """Distances to a body (roughly metres): under 0 is inside."""

    def __init__(self):
        self.parts = []  # (kind, bone, melt, numbers)
        self.waves = []  # wrinkles: (place, reach, way, times a metre, how deep)

    def cone(self, a, b, ra, rb=None, bone=0, melt=0.03, flat=(1.0, 1.0, 1.0)):
        """flat: how wide it is along x, y and z against its radius."""
        self.parts.append(("cone", bone, melt, np.asarray(a, float), np.asarray(b, float), float(ra),
                           float(ra if rb is None else rb), np.asarray(flat, float)))
        return self

    def ball(self, at, radii, bone=0, melt=0.03, turn=None):
        r = np.ones(3) * radii
        self.parts.append(("ball", bone, melt, np.asarray(at, float), r, turn))
        return self

    def cut_ball(self, at, radii, melt=0.01, turn=None):
        self.parts.append(("cut", 0, melt, np.asarray(at, float), np.ones(3) * radii, turn))
        return self

    def wrinkle(self, at, reach, way, often, deep):
        self.waves.append((np.asarray(at, float), reach, np.asarray(way, float), often, deep))
        return self

    def copy(self, bones=None):
        """The same, or only the parts that follow some of the bones."""
        f = Field()
        f.parts = [p for p in self.parts if bones is None or p[1] in bones]
        f.waves = list(self.waves)
        return f

    @staticmethod
    def _one(p, q):
        if p[0] == "cone":
            _, _, _, a, b, ra, rb, flat = p
            q, a, b = q / flat, a / flat, b / flat
            d = b - a
            t = np.clip((q - a) @ d / max(float(d @ d), 1e-12), 0.0, 1.0)
            e = q - a - t[:, None] * d
            return (np.sqrt(np.einsum("ij,ij->i", e, e)) - ra - (rb - ra) * t) * flat.min()
        e, r = q - p[3], p[4]
        if p[5] is not None:
            e = e @ p[5]
        k = e / r
        n = np.sqrt(np.einsum("ij,ij->i", k, k))
        g = np.sqrt(np.einsum("ij,ij->i", k / r, k / r))
        return np.where(n > 1e-6, n * (n - 1.0) / np.maximum(g, 1e-9), -r.min())

    def __call__(self, q, each=False):
        """Distances of points (n, 3); each: those of each part too, (parts, n)."""
        q = np.asarray(q, float)
        out, own = np.full(len(q), 1e3), []
        for p in self.parts:
            d, k = self._one(p, q), max(p[2], 1e-6)
            if p[0] == "cut":
                h = np.clip(0.5 - 0.5 * (out + d) / k, 0.0, 1.0)
                out = out + (-d - out) * h + k * h * (1.0 - h)
                own.append(np.full(len(q), 1e3))
                continue
            h = np.clip(0.5 + 0.5 * (out - d) / k, 0.0, 1.0)
            out = out + (d - out) * h - k * h * (1.0 - h)
            own.append(d)
        for at, reach, way, often, deep in self.waves:
            e = q - at
            far = np.sqrt(np.einsum("ij,ij->i", e, e)) / reach
            on = far < 1.0
            if on.any():
                x = (e[on] @ way) * often * 6.2832
                out[on] += deep * (1.0 - far[on]**2) * np.sin(x + 1.7 * np.sin(e[on, 0] * 23.0 + e[on, 1] * 11.0))
        return (out, np.array(own)) if each else out

    def box(self, margin=0.03):
        lo, hi = np.full(3, 1e9), np.full(3, -1e9)
        for p in self.parts:
            if p[0] == "cone":
                r = max(p[5], p[6]) * p[7]
                lo, hi = np.minimum(lo, np.minimum(p[3], p[4]) - r), np.maximum(hi, np.maximum(p[3], p[4]) + r)
            elif p[0] == "ball":
                r = p[4] if p[5] is None else np.full(3, p[4].max())
                lo, hi = np.minimum(lo, p[3] - r), np.maximum(hi, p[3] + r)
        return lo - margin, hi + margin

    def mesh(self, step, off=0.0, keep=(), less=None, soft=0.022, facets=False, cap=True):
        """Its surface, `off` metres out: a dict of pos, nor, idx, open (how open to the light), bones and weights (four
        each). keep: planes [(place, normal)], only what's on their normals' side; less: another Field to leave out;
        soft: how gradually it goes from one bone to the next; facets: flat faces, with hard edges."""
        planes = [(np.asarray(a, float), np.asarray(n, float) / np.linalg.norm(n)) for a, n in keep]

        def d(q):
            v = self(q) - off
            for a, n in planes:
                v = np.maximum(v, -((q - a) @ n))
            if less is not None:
                v = np.maximum(v, -less(q))
            return v

        lo, hi = self.box(abs(off) + step * 1.5 + max((p[2] for p in self.parts), default=0.0) * 0.3)
        for a, n in planes:  # (no need to look past planes that face along an axis)
            for k in range(3):
                if n[k] > 0.999:
                    lo[k] = max(lo[k], a[k] - 2 * step)
                elif n[k] < -0.999:
                    hi[k] = min(hi[k], a[k] + 2 * step)
        n = np.maximum(np.ceil((hi - lo) / step).astype(int) + 1, 3)
        axes = [lo[k] + np.arange(n[k]) * step for k in range(3)]
        coarse = 4 * step  # first where it could be, then only there
        big = [np.arange(0, n[k] + 3, 4) for k in range(3)]
        gc = np.stack(np.meshgrid(*[lo[k] + big[k] * step for k in range(3)], indexing="ij"), -1)
        rough = d(gc.reshape(-1, 3)).reshape(gc.shape[:3])
        near = np.abs(rough) < coarse * 1.9 + 0.01
        near = np.repeat(np.repeat(np.repeat(near, 4, 0), 4, 1), 4, 2)
        fill = np.repeat(np.repeat(np.repeat(rough, 4, 0), 4, 1), 4, 2)
        pad = 2
        near = near[tuple(np.clip(np.arange(n[k]) + pad, 0, near.shape[k] - 1) for k in range(1))]
        near = near[:, np.clip(np.arange(n[1]) + pad, 0, near.shape[1] -
                               1)][:, :, np.clip(np.arange(n[2]) + pad, 0, near.shape[2] - 1)]
        fill = fill[np.clip(np.arange(n[0]) + pad, 0,
                            fill.shape[0] - 1)][:, np.clip(np.arange(n[1]) + pad, 0, fill.shape[1] - 1)]
        val = fill[:, :, np.clip(np.arange(n[2]) + pad, 0, fill.shape[2] - 1)].copy()
        i = np.argwhere(near)
        val[near] = d(np.stack([axes[k][i[:, k]] for k in range(3)], -1))
        pos, idx = nets(val, lo, step)
        if not len(pos):
            return None
        e = step * 0.35

        def slope(q):
            g = np.stack([d(q + np.eye(3)[k] * e) - d(q - np.eye(3)[k] * e) for k in range(3)], -1)
            return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)

        nor = slope(pos)
        pos = pos - nor * np.clip(d(pos), -step * 0.5, step * 0.5)[:, None]
        for a, w in planes:  # (a clean edge where it's cut)
            far = (pos - a) @ w
            on = np.abs(far) < step * 0.75
            pos[on] -= far[on, None] * w
        nor = slope(pos)
        shade = np.ones(len(pos))
        for r, k in ((0.02, 0.40), (0.06, 0.35)):
            shade -= k * np.clip(1.0 - (self(pos + nor * r) - off) / r, 0.0, 1.0)
        bones, weights = self.follow(pos, soft)
        out = dict(pos=pos, nor=nor, idx=idx, open=np.clip(shade, 0.15, 1.0), bones=bones, weights=weights)
        return faceted(out) if facets else out

    def follow(self, q, soft=0.022):
        """Which bones points go with: (n, 4) bones and weights."""
        _, own = self(q, True)
        which = np.array([p[1] for p in self.parts])
        names = np.unique(which)
        best = np.stack([own[which == b].min(0) for b in names], 1)
        w = np.exp(-(best - best.min(1, keepdims=True)) / soft)
        k = min(4, len(names))
        top = np.argsort(-w, axis=1)[:, :k]
        ww = np.take_along_axis(w, top, 1)
        ww[ww < 0.02] = 0.0
        ww /= ww.sum(1, keepdims=True)
        bones, weights = np.zeros((len(q), 4)), np.zeros((len(q), 4))
        bones[:, :k], weights[:, :k] = names[top], ww
        return bones, weights


def nets(v, origin, step, piece=False):
    """The surface where a grid of numbers is 0, as (points, triangles): a point to a cell that it goes through.
    piece: it's one of many that share two layers of numbers with the next, and nothing's in two of them."""
    s = v < 0
    nx, ny, nz = v.shape
    corner = np.stack([
        s[:-1, :-1, :-1], s[1:, :-1, :-1], s[:-1, 1:, :-1], s[1:, 1:, :-1], s[:-1, :-1, 1:], s[1:, :-1, 1:],
        s[:-1, 1:, 1:], s[1:, 1:, 1:]
    ], -1)
    k = corner.sum(-1)
    cells = np.argwhere((k > 0) & (k < 8))
    if not len(cells):
        return np.zeros((0, 3)), np.zeros((0, 3), int)
    at = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 1), (1, 1, 1)])
    c = cells[:, None] + at
    val = v[c[..., 0], c[..., 1], c[..., 2]]
    total, count = np.zeros((len(cells), 3)), np.zeros(len(cells))
    for a, b in ((0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)):
        x = (val[:, a] < 0) != (val[:, b] < 0)
        t = np.where(x, val[:, a] / np.where(x, val[:, a] - val[:, b], 1.0), 0.0)
        total += np.where(x[:, None], at[a] + t[:, None] * (at[b] - at[a]), 0.0)
        count += x
    pos = np.asarray(origin) + (cells + total / count[:, None]) * step
    number = np.full((nx - 1, ny - 1, nz - 1), -1)
    number[tuple(cells.T)] = np.arange(len(cells))
    out = []
    for ax in range(3):  # a quad round every edge that crosses it
        lo = [slice(1, -1)] * 3
        lo[ax] = slice(int(piece), -1)
        hi = list(lo)
        hi[ax] = slice(1 + int(piece), None)
        a, b = s[tuple(lo)], s[tuple(hi)]
        for way in (True, False):
            e = np.argwhere(a & ~b if way else ~a & b)
            if not len(e):
                continue
            for j in range(3):
                e[:, j] += int(piece) if j == ax else 1
            u, w = np.eye(3, dtype=int)[(ax + 1) % 3], np.eye(3, dtype=int)[(ax + 2) % 3]
            q = [number[tuple((e - i * u - j * w).T)] for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))]
            if not way:
                q = q[::-1]
            out += [np.stack(q[:3], 1), np.stack([q[0], q[2], q[3]], 1)]
    if not out:
        return pos, np.zeros((0, 3), int)
    idx = np.concatenate(out)
    return pos, idx[(idx >= 0).all(1)]


def faceted(m):
    """A mesh with a face's own normal at each corner."""
    i = m["idx"].ravel()
    out = {k: v[i] for k, v in m.items() if k != "idx"}
    p = out["pos"].reshape(-1, 3, 3)
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    out["nor"] = np.repeat(n, 3, 0)
    out["idx"] = np.arange(len(i)).reshape(-1, 3)
    return out
