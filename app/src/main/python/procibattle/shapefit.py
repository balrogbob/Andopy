"""Finds the boxes, cylinders, balls, turned shapes and prisms in a heap of triangles, for convert.py.

    fits = shapefit.fit(points, tris)        # one shape's: a Fit, or None if it's nothing of the kind
    fits.call, fits.args, fits.at, fits.turn # made.Piece's method, what it's given, and where

Every guess is built again as made.py would and laid over the triangles: it only counts if each corner of the one is a
corner of the other, and the area and the way it faces are the same. Needs numpy.
"""
import itertools
import math

import numpy as np

from . import made


class Fit:
    """call: the name of a made.Piece method; args: its keyword arguments but for colour, at and turn."""

    def __init__(self, call, args, at, turn):
        self.call, self.args, self.at, self.turn = call, args, np.asarray(at, float), turn


def weld(points, tris, near):
    """(points, tris) with corners closer than `near` made one, and triangles of no size left out."""
    if not len(tris):
        return points[:0], tris
    key = np.round(points / near).astype(np.int64)
    _, first, back = np.unique(key, axis=0, return_index=True, return_inverse=True)
    order = np.argsort(np.argsort(first))                # (kept in the order they came in: copies stay comparable)
    p, t = points[np.sort(first)], order[back.ravel()][tris]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    return p, t


def islands(n, tris):
    """Which island each triangle is in: those that share corners."""
    up = np.arange(n)
    while True:                                          # (every corner takes the least number round it)
        low = up[tris].min(1)
        new = up.copy()
        for k in range(3):
            np.minimum.at(new, tris[:, k], low)
        new = new[new]
        if (new == up).all():
            break
        up = new
    return np.unique(up[tris[:, 0]], return_inverse=True)[1].ravel()


def tidy(points, tris):
    """Only the points the triangles use."""
    used, back = np.unique(tris, return_inverse=True)
    return points[used], back.reshape(-1, 3)


def closed(tris):
    """Whether every edge has a triangle on both its sides."""
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    a = {(int(i), int(j)) for i, j in e}
    return len(a) == len(e) and all((j, i) in a for i, j in a)


def shell(points, tris, near):
    """Whether a mesh is a shell with next to no way in: its back needn't be drawn."""
    t = weld(points, tris, near)[1]
    if not len(t):
        return True
    e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    _, count = np.unique(np.sort(e, 1), axis=0, return_counts=True)
    return float((count == 1).sum()) < 0.03 * len(count)


def polygons(points, tris, flat=0.9999995):
    """Triangles joined into flat polygons: [[a point's number, ...], ...], anticlockwise."""
    n = np.cross(points[tris[:, 1]] - points[tris[:, 0]], points[tris[:, 2]] - points[tris[:, 0]])
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
    side = {}
    for k, t in enumerate(tris.tolist()):
        for i in range(3):
            side.setdefault((t[i], t[(i + 1) % 3]), []).append(k)
    up = list(range(len(tris)))

    def top(k):
        while up[k] != k:
            up[k] = up[up[k]]
            k = up[k]
        return k
    for (i, j), ks in side.items():
        other = side.get((j, i))
        if i < j and other and len(ks) == len(other) == 1 and n[ks[0]] @ n[other[0]] > flat:
            a, b = top(ks[0]), top(other[0])
            if a != b and n[a] @ n[b] > flat:
                up[b] = a
    groups = {}
    for k in range(len(tris)):
        groups.setdefault(top(k), []).append(k)
    out = []
    for ks in groups.values():
        own = [tris[k].tolist() for k in ks]
        if len(own) == 1:
            out.append(own[0])
            continue
        edges = {(t[i], t[(i + 1) % 3]) for t in own for i in range(3)}
        rim = {}
        for i, j in edges:
            if (j, i) not in edges:
                rim.setdefault(i, []).append(j)
        loop = [min(rim)] if rim else []
        while loop and len(rim.get(loop[-1], ())) == 1:
            k = rim[loop[-1]][0]
            if k == loop[0]:
                break
            loop.append(k)
            if len(loop) > len(rim):
                break
        whole = {v for t in own for v in t}
        if loop and len(loop) == len(rim) == len(whole) and all(len(q) == 1 for q in rim.values()):
            out.append(loop)
        else:                                            # (it has a hole, or a point in the middle)
            out += own
    return out


def _area(p, t):
    c = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) / 2
    return np.linalg.norm(c, axis=1).sum(), c.sum(0), (c * (p[t].mean(1) - p.mean(0))).sum() / 3


def gap(a, b):
    """How far the points of a are from b's nearest, at most."""
    worst = 0.0
    for k in range(0, len(a), 512):
        worst = max(worst, float(np.sqrt(((a[k:k + 512, None] - b[None]) ** 2).sum(-1).min(1)).max()))
    return worst


def same(points, tris, fit, near):
    """Whether what a fit builds is these triangles, over again."""
    args = dict(fit.args)
    shape = {"box": lambda: made.shape_box(**args), "ball": lambda: made.shape_ball(**args),
             "cylinder": lambda: made.shape_lathe([(args["bottom"], -args["height"] / 2),
                                                   (args["top"], args["height"] / 2)],
                                                  *(args.get(k, d) for k, d in _LATHE)),
             "lathe": lambda: made.shape_lathe(args["profile"], *(args.get(k, d) for k, d in _LATHE),
                                               loop=args.get("loop", False)),
             "prism": lambda: made.shape_prism(**args),
             "flat": lambda: (np.array(args["points"], float), [list(range(len(args["points"])))])}[fit.call]()
    p, t = shape[0] @ made.turned(fit.turn).T + fit.at, made.cut(*shape)
    if len(p) != len(points) or gap(points, p) > near or gap(p, points) > near:
        return False
    (a0, s0, v0), (a1, s1, v1) = _area(points, tris), _area(p, t)
    size = max(float(np.linalg.norm(np.ptp(points, 0))), 1e-12)
    slack = max(0.01 * a0, 8 * near * size)
    return abs(a0 - a1) < slack and np.linalg.norm(s0 - s1) < slack and abs(v0 - v1) < slack * size


_LATHE = (("sides", 16), ("ends", (True, True)), ("phase", 0.0), ("squash", (1.0, 1.0)))


def straight(turn):
    """A turn with what's as good as 0, 90 or 180 made so, and none of it over 180."""
    out = []
    for v in turn:
        v = (v + 180.0) % 360.0 - 180.0
        r = round(v / 15.0) * 15.0
        out.append(r if abs(v - r) < 2e-3 else v)
    return tuple(180.0 if v == -180.0 else v + 0.0 for v in out)


def _least(frames):
    """Of [(3x3 matrix, anything), ...], the one that's turned least."""
    return max(frames, key=lambda f: (round(float(np.trace(f[0])), 4), round(float(f[0][1, 1]), 4)))


def fit(points, tris, near):
    """A Fit for a welded shape's triangles, to within `near` metres; None if it's none of them."""
    if len(tris) == 0 or len(points) < 3:
        return None
    polys = polygons(points, tris) if len(tris) <= 4000 else []
    tries = (_flat, _box, _prism, _turned, _cut_box)
    for one in tries:
        for f in one(points, tris, polys, near):
            f.turn = straight(f.turn)
            if same(points, tris, f, near):
                return f
    return None


def _flat(p, t, polys, near):
    if len(polys) == 1:
        at = p.mean(0)
        yield Fit("flat", {"points": [tuple(q) for q in p[polys[0]] - at]}, at, (0, 0, 0))


def _box(p, t, polys, near):
    if len(p) != 8 or len(polys) != 6 or any(len(q) != 4 for q in polys):
        return
    found = []
    for a, b in itertools.permutations(polys, 2):
        if set(a) & set(b):
            continue
        n = made.newell(p[b])
        n = n / max(np.linalg.norm(n), 1e-30)
        if made.newell(p[a]) @ n > -0.9999 * np.linalg.norm(made.newell(p[a])):
            continue
        ca, cb = p[a].mean(0), p[b].mean(0)
        for k in range(4):
            x = p[a[(k + 1) % 4]] - p[a[k]]
            x = x / max(np.linalg.norm(x), 1e-30)
            r = np.stack([x, n, np.cross(x, n)], 1)
            lo, hi = (p[a] - ca) @ r, (p[b] - cb) @ r
            s, up = (cb - ca) @ r, np.abs(hi).max(0)
            hx, _, hz = np.abs(lo).max(0)
            if hx < near or hz < near:
                continue
            args = {"size": (2 * hx, float(s[1]), 2 * hz)}
            if abs(up[0] - hx) > near or abs(up[2] - hz) > near:
                args["top"] = (float(up[0] / hx), float(up[2] / hz))
            if abs(s[0]) > near or abs(s[2]) > near:
                args["shift"] = (float(s[0]), float(s[2]))
            found.append((r, args, (ca + r[:, 1] * s[1] / 2)))
    plain = [f for f in found if len(f[1]) == 1]
    if plain or found:
        r, args, at = _least(plain or found)
        yield Fit("box", args, at, made.turn_of(r))


def _cut_box(p, t, polys, near):
    if len(p) != 24 or len(polys) != 26:
        return
    big = sorted((q for q in polys if len(q) == 4), key=lambda q: -np.linalg.norm(made.newell(p[q])))
    for q in big[:3]:
        y = made.newell(p[q])
        x = p[q[1]] - p[q[0]]
        x, y = x / np.linalg.norm(x), y / np.linalg.norm(y)
        r = np.stack([x, y, np.cross(x, y)], 1)
        frames = []
        for i, j in itertools.permutations(range(3), 2):
            for si, sj in itertools.product((1, -1), repeat=2):
                a, b = r[:, i] * si, r[:, j] * sj
                m = np.stack([a, b, np.cross(a, b)], 1)
                frames.append((m, None))
        r = _least(frames)[0]
        q = p @ r
        lo, hi = q.min(0), q.max(0)
        mid, half = (lo + hi) / 2, (hi - lo) / 2
        inner = np.abs(q - mid)
        b = [half[k] - inner[inner[:, k] < half[k] - near, k].max() for k in range(3)
             if (inner[:, k] < half[k] - near).any()]
        if len(b) == 3 and max(b) - min(b) < near:
            yield Fit("box", {"size": tuple(2 * half), "bevel": float(np.mean(b))}, r @ mid, made.turn_of(r))


def _frame(y, hint=None):
    """A 3x3 turn whose Y is that way, turned as little as it can be (or with its X towards hint)."""
    if hint is None:
        k = int(np.argmax(np.abs(y)))
        hint = [(0.0, 1.0, 0.0), (1.0, 0.0, 0.0), (1.0, 0.0, 0.0)][k]
        if k == 0:
            hint = (0.0, -1.0, 0.0) if y[0] > 0 else (0.0, 1.0, 0.0)
    x = np.asarray(hint, float) - y * (y @ hint)
    x = x / np.linalg.norm(x)
    return np.stack([x, y, np.cross(x, y)], 1)


def _prism(p, t, polys, near):
    n = len(p) // 2
    if len(p) % 2 or n < 3 or len(polys) != n + 2:
        return
    ends = [q for q in polys if len(q) == n]
    for a, b in itertools.combinations(ends, 2):
        if set(a) & set(b) or n == 4 and len(ends) > 2 and len(polys) != 6:
            continue
        y = made.newell(p[b])
        if y[int(np.argmax(np.abs(y)))] < 0:
            a, b, y = b, a, -y
        y = y / np.linalg.norm(y)
        if n > 4 and _round(p[a], near):                 # (that's a cylinder)
            return
        r = _frame(y)
        q = p[a] @ r
        high = float((p[b].mean(0) - p[a].mean(0)) @ y)
        at = (q.min(0) + q.max(0)) / 2
        yield Fit("prism", {"outline": [tuple(v) for v in (q - at)[:, [0, 2]]], "height": high},
                  r @ (at + (0, high / 2, 0)), made.turn_of(r))
        if n > 4:
            return


def _round(q, near):
    r = np.linalg.norm(q - q.mean(0), axis=1)
    d = np.linalg.norm(q - np.roll(q, 1, 0), axis=1)
    return np.ptp(r) < near and np.ptp(d) < 2 * near


def _turned(p, t, polys, near):
    """Cylinders, cones, balls, and whatever else a lathe would make."""
    if len(p) < 5:
        return
    c = p.mean(0)
    ways = [np.eye(3)[1], np.eye(3)[0], np.eye(3)[2]]
    ways += [v for v in np.linalg.eigh((p - c).T @ (p - c))[1].T]
    for q in sorted((q for q in polys if len(q) > 4), key=len, reverse=True)[:2]:
        n = made.newell(p[q])
        ways.append(n / np.linalg.norm(n))
    frames = []
    for y in ways:
        y = y if y[int(np.argmax(np.abs(y)))] > 0 else -y
        if not any(abs(y @ m[:, 1]) > 0.9999999 for m in frames):
            frames.append(_frame(y))
    e = np.linalg.eigh((p - c).T @ (p - c))[1]           # (an egg lies along its own three ways)
    frames += [_frame(e[:, i] * (1 if e[int(np.argmax(np.abs(e[:, i]))), i] > 0 else -1), e[:, i - 1])
               for i in (0, 1, 2)]
    for m in frames:
        got = _lathe(p, t, m, near)
        if got is not None:
            yield from got
            return


def _lathe(p, t, r, near):
    q = (p - p.mean(0)) @ r
    flat = q[:, [0, 2]]
    sx, sz = np.sqrt((flat**2).mean(0))
    if min(sx, sz) < near:
        return None
    squash = (1.0, 1.0)
    if abs(sx - sz) > 0.5 * near:
        squash = (1.0, float(sz / sx))
        flat = flat / squash
    rad, ang = np.linalg.norm(flat, axis=1), np.arctan2(flat[:, 1], flat[:, 0])
    # rings: points as high and as far out as each other
    rings, ring = [], np.full(len(p), -1)
    order = np.lexsort((rad, np.round(q[:, 1] / (2 * near))))
    for k in order:
        for i in range(len(rings) - 1, max(len(rings) - 4, -1), -1):
            if abs(rings[i][0] - rad[k]) < 2 * near and abs(rings[i][1] - q[k, 1]) < 2 * near:
                ring[k] = i
                break
        else:
            ring[k] = len(rings)
            rings.append((rad[k], q[k, 1]))
    count = np.bincount(ring)
    round_ = [i for i in range(len(rings)) if count[i] > 1]
    if not round_ or len(rings) < 2:
        return None
    sides = int(count[round_[0]])
    if sides < 3 or any(count[i] != sides for i in round_) or \
            any(rings[i][0] > 2 * near for i in range(len(rings)) if count[i] == 1):
        return None
    k0 = np.nonzero(ring == round_[0])[0]
    phase = np.angle(np.exp(1j * ang[k0] * sides).mean()) / sides
    turn = (ang - phase) * sides / (2 * np.pi)
    off = np.abs(turn - np.round(turn)) * 2 * np.pi / sides * rad
    if (off[np.isin(ring, round_)] > 2 * near).any():
        return None
    # and how they follow one another
    tr = ring[t]
    next_ = [set() for _ in rings]
    own = [False] * len(rings)
    for f in np.unique(np.sort(tr, 1), axis=0).tolist():
        s = set(f)
        if len(s) == 3:
            return None
        if len(s) == 1:
            own[f[0]] = True
            continue
        a, b = s
        next_[a].add(b)
        next_[b].add(a)
    if any(len(s) > 2 or not s for s in next_):
        return None
    tips = [i for i, s in enumerate(next_) if len(s) == 1]
    loop = not tips
    start = 0 if loop else min(tips, key=lambda i: rings[i][1])
    path = [start]
    while True:
        go = [i for i in next_[path[-1]] if i not in path[-2:] and i not in path[1:]]
        go = [i for i in go if i != start]
        if not go:
            break
        path.append(go[0])
    if len(path) != len(rings) or loop and len(path) < 3:
        return None
    profile = [(0.0 if count[i] == 1 else float(np.mean(rad[ring == i])), float(np.mean(q[ring == i, 1])))
               for i in path]
    ends = (loop or own[path[0]] or count[path[0]] == 1, loop or own[path[-1]] or count[path[-1]] == 1)
    mid = (min(h for _, h in profile) + max(h for _, h in profile)) / 2
    at, degrees = p.mean(0) + r[:, 1] * mid, math.degrees(phase)
    profile = [(a, h - mid) for a, h in profile]
    turn = made.turn_of(r)
    more = {"sides": sides}
    if abs((degrees + 180 / sides) % (360 / sides) - 180 / sides) > 0.01:
        more["phase"] = degrees
    egg = squash != (1.0, 1.0)
    if egg:
        more["squash"] = squash
    if not all(ends):
        more["ends"] = tuple(bool(v) for v in ends)
    out = []
    for line, e in ((profile, ends), (profile[::-1], ends[::-1])):
        kw = dict(more, ends=tuple(bool(v) for v in e)) if "ends" in more else dict(more)
        big = max(a for a, _ in line)
        high = line[-1][1]
        if len(line) == 2 and line[0][1] < line[1][1] - near:
            out.append(Fit("cylinder", {"bottom": line[0][0], "top": line[1][0], "height": 2 * high, **kw}, at, turn))
        elif not loop and len(line) > 3 and line[0][0] == line[-1][0] == 0 and high > 0:
            rows = len(line) - 1
            a = -np.pi / 2 + np.pi * np.arange(rows + 1) / rows
            big = float(np.mean([w / math.cos(v) for (w, _), v in zip(line[1:-1], a[1:-1])]))
            if all(abs(w - big * math.cos(v)) < near and abs(h - high * math.sin(v)) < near
                   for (w, h), v in zip(line, a)):
                size = (big, high, big * squash[1])
                size = big if max(size) - min(size) < near else size
                kw.pop("squash", None)
                out.append(Fit("ball", {"radius": size, "rows": rows, **kw}, at, turn))
        kw = dict(kw, loop=True) if loop else kw
        out.append(Fit("lathe", {"profile": line, **kw}, at, turn))
    return out


# --------------------------------------------------------------------------- copies

def copy_of(a, b, near):
    """How points b are points a (in the same order) moved, turned or mirrored: (at, turn, mirrored), about a's middle;
    or None."""
    if a.shape != b.shape:
        return None
    ca, cb = a.mean(0), b.mean(0)
    pa, pb = a - ca, b - cb
    if abs(np.sqrt((pa**2).sum()) - np.sqrt((pb**2).sum())) > near * math.sqrt(len(a)):
        return None
    if np.abs(pa - pb).max() < near:
        return cb, (0.0, 0.0, 0.0), False
    for flip in (False, True):
        q = pa * (-1, 1, 1) if flip else pa
        u, _, v = np.linalg.svd(q.T @ pb)
        d = np.sign(np.linalg.det(v.T @ u.T))
        r = v.T @ np.diag([1, 1, d]) @ u.T
        if np.abs(q @ r.T - pb).max() < near:
            return cb, straight(made.turn_of(r)), flip
    return None
