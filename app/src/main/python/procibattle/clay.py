"""Models worked by hand, like clay: every stroke of a tool is a step, and the steps are the model.

    from procibattle.clay import Piece

    COLOURS = {"red": ("paint", (0.7, 0.1, 0.1)), "steel": ("metal", (0.6, 0.6, 0.65))}

    def build():
        p = Piece("mug", COLOURS, grid=0.005)
        b = p.part("body")
        b.can((0, 0.05, 0), (0.04, 0.045, 0.10), "red")                    # size: radius below, above, and height
        b.can((0, 0.06, 0), (0.034, 0.039, 0.10), how="cut")               # taken out of what's there
        b.stroke([(0.04, 0.08, 0), (0.07, 0.07, 0), (0.04, 0.03, 0)], 0.007, "steel", melt=0.01)
        return p.made()

Metres, +Y up, +Z ahead. What a step can do (each takes a place first; `turn` is degrees about Y, X, Z):

    ball, box, can, stroke    how: "add" (it melts into what's there, `melt` metres far), "cut", "paint" (only the
                              colour) or "hard" (laid beside the clay, with its own sharp edges)
    smooth, pull              rub it smooth; take hold of it and draw it somewhere
    blocks                    cubes `block` metres big, from one corner to another, both of them numbers of cubes
    mesh                      triangles, from another program or a kit (add_model)

`mirror=True` does it on the other side (x) too. A Part's own clay melts together, and never with another part's.

    p.made()                  a made.Made: for procgen.Rig, the Game Maker, a .glb
    p.text()                  this very file: a program that builds it, a function for each part. p.tidy() first leaves
                              out the steps that don't show
    part.to_blocks()          the clay as cubes; part.to_clay(): cubes (and what's hard) as clay
    strip(p), rebuild(d)      to give it to others: names of steps and numbers, and no code. What comes from others is
                              checked, number by number, and the file is written anew by whoever got it

For drawing it while it's worked: part.do(step), part.undo(), part.dirty and part.chunk(key). Needs numpy.
"""
import base64
import json
import keyword
import math
import re
import struct
import time
import zlib

import numpy as np

from . import made as made_
from . import signing
from .hifi import surfaces
from .hifi.sculpt import nets

C = 16                                                   # samples along a chunk
BAND = 8                                                 # how many samples off a surface its distance is known
MOST_STEPS, MOST_CHUNKS, MOST_CELLS = 4000, 2000, 3_000_000      # a part's; and what one step may touch
MOST_WORK = 60_000_000                                    # places looked at, in a piece from somebody else
MOST_TRIANGLES, MOST_POINTS, MOST_PARTS, MOST_COLOURS = 60_000, 400, 24, 64
FAR = 20.0                                               # metres: nothing's further off than that
HOWS = ("add", "cut", "paint", "hard")
USES = ("part", "weapon", "vehicle", "outfit", "avatar")

_AT, _SIZE, _TURN = ("at", 3, -FAR, FAR, None), ("size", 3, 1e-4, FAR, None), ("turn", 3, -360.0, 360.0, (0, 0, 0))
_MELT, _HOW = ("melt", 1, 0.0, 1.0, 0.0), ("how", 1, 0, 3, "add")
_MIRROR = ("mirror", 1, 0, 1, False)
STEPS = {  # name: its numbers, in order: (field, how many, least, most, what it is if it isn't said)
    "ball": (_AT, _SIZE, _TURN, _MELT, _HOW, _MIRROR),
    "box": (_AT, _SIZE, _TURN, ("round", 1, 0.0, 1.0, 0.0), _MELT, _HOW, _MIRROR),
    "can": (_AT, _SIZE, _TURN, _MELT, _HOW, _MIRROR),
    "stroke": (("radius", 1, 1e-4, 5.0, None), ("end", 1, 1e-4, 5.0, None), _MELT, _HOW, _MIRROR,
               ("points", -3, -FAR, FAR, None)),         # (-3: any number of threes)
    "smooth": (_AT, ("radius", 1, 1e-4, 5.0, None), ("much", 1, 0.0, 1.0, 0.5), _MIRROR),
    "pull": (_AT, ("by", 3, -5.0, 5.0, None), ("radius", 1, 1e-4, 5.0, None), _MIRROR),
    "blocks": (("lo", 3, -4096, 4096, None), ("hi", 3, -4096, 4096, None), _HOW, _MIRROR),
    "mesh": (_AT, _TURN, ("scale", 1, 1e-4, 1000.0, 1.0), _MIRROR)
}
NAMES = tuple(STEPS)
WHOLE = {"how", "mirror", "lo", "hi"}
COLOURED = ("ball", "box", "can", "stroke", "blocks", "mesh")


class ClayError(ValueError):
    """A step or a piece that can't be, with why."""


# --------------------------------------------------------------------------- steps

class Step:
    """One stroke: its name, its colour (a number in the piece's colours, or -1), its numbers in a row, and a mesh's
    points and triangles."""
    __slots__ = ("name", "colour", "numbers", "points", "tris")

    def __init__(self, name, colour, numbers, points=None, tris=None):
        self.name, self.colour, self.numbers, self.points, self.tris = name, colour, tuple(numbers), points, tris

    def get(self, field):
        k = 0
        for name, n, *_ in STEPS[self.name]:
            v = self.numbers[k:] if n < 0 else self.numbers[k:k + n]
            if name == field:
                return np.array(v, float).reshape(-1, 3) if n < 0 else v[0] if n == 1 else np.array(v, float)
            k += max(n, 0)
        raise KeyError(field)

    how = property(lambda self: HOWS[int(self.get("how"))])

    def but(self, **fields):
        """The same with other numbers."""
        return step(self.name, self.colour, **{**{f[0]: self.get(f[0]) for f in STEPS[self.name]}, **fields},
                    points_=self.points, tris_=self.tris)

    def __eq__(self, other):
        return isinstance(other, Step) and (self.name, self.colour, self.numbers) == (
            other.name, other.colour, other.numbers) and (self.points is other.points or (
                self.points is not None and other.points is not None and np.array_equal(self.points, other.points)
                and np.array_equal(self.tris, other.tris)))

    __hash__ = None


def step(name, colour=-1, points_=None, tris_=None, **fields):
    """A Step, from its fields by name: checked, and rounded to a tenth of a millimetre (what's kept is what's done)."""
    if name not in STEPS:
        raise ClayError(f"there's no step {name!r}: it's one of {', '.join(NAMES)}")
    row = []
    for field, n, lo, hi, usual in STEPS[name]:
        v = fields.pop(field, usual)
        if v is None:
            raise ClayError(f"{name}: how about its {field}?")
        if field == "how" and isinstance(v, str):
            if v not in HOWS:
                raise ClayError(f"{name}: how is one of {', '.join(HOWS)}, not {v!r}")
            v = HOWS.index(v)
        v = [float(q) for q in np.asarray(v, float).ravel()]
        if n > 0 and len(v) == 1 and n == 3 and field == "size":
            v = v * 3
        if len(v) != n if n > 0 else not v or len(v) % 3 or len(v) > 3 * MOST_POINTS:
            raise ClayError(f"{name}: {field} is {n} numbers" if n > 0 else
                            f"{name}: {field} are 1 to {MOST_POINTS} places")
        if not all(math.isfinite(q) and lo - 1e-9 <= q <= hi + 1e-9 for q in v):
            raise ClayError(f"{name}: {field} is from {lo} to {hi}, not {v[:3]}")
        row += [float(round(q)) if field in WHOLE else round(q, 4) + 0.0 for q in v]
    if fields:
        raise ClayError(f"{name} has no {', '.join(fields)}")
    if name == "mesh":
        points_, tris_ = _checked(points_, tris_)
    return Step(name, int(colour), row, points_, tris_)


def _checked(p, t):
    try:
        p, t = np.asarray(p, float).reshape(-1, 3), np.asarray(t, np.int64).reshape(-1, 3)
    except (TypeError, ValueError):
        raise ClayError("mesh: points are threes of numbers, and so are triangles") from None
    if not len(p) or not len(t) or len(t) > MOST_TRIANGLES or len(p) > 3 * MOST_TRIANGLES:
        raise ClayError(f"mesh: 1 to {MOST_TRIANGLES} triangles")
    if not np.isfinite(p).all() or np.abs(p).max() > 1000.0 or t.min() < 0 or t.max() >= len(p):
        raise ClayError("mesh: a point is nowhere, or a triangle has a corner that isn't there")
    return p, t


def fewer_points(points, near):
    """A line of places without those that don't bend it by more than `near`."""
    p = np.asarray(points, float)
    keep, todo = {0, len(p) - 1}, [(0, len(p) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        v, q = p[b] - p[a], p[a + 1:b] - p[a]
        t = np.clip(q @ v / max(float(v @ v), 1e-12), 0.0, 1.0)
        d = np.linalg.norm(q - t[:, None] * v, axis=1)
        k = int(d.argmax())
        if d[k] > near:
            keep.add(a + 1 + k)
            todo += [(a, a + 1 + k), (a + 1 + k, b)]
    return p[sorted(keep)]


# --------------------------------------------------------------------------- how far off a shape is

def _ball(q, r):
    k = q / r
    n = np.sqrt(np.einsum("ij,ij->i", k, k))
    g = np.sqrt(np.einsum("ij,ij->i", k / r, k / r))
    return np.where(n > 1e-6, n * (n - 1.0) / np.maximum(g, 1e-9), -r.min())


def _box(q, size, r):
    r = min(r, float(size.min()) / 2)
    p = np.abs(q) - size / 2 + r
    out = np.maximum(p, 0.0)
    return np.sqrt(np.einsum("ij,ij->i", out, out)) + np.minimum(p.max(1), 0.0) - r


def _can(q, low, top, high):
    h, x, y = high / 2, np.hypot(q[:, 0], q[:, 2]), q[:, 1]
    ax, ay = x - np.minimum(x, np.where(y < 0, low, top)), np.abs(y) - h
    k = np.array((top - low, 2 * h))
    t = np.clip(((top - x) * k[0] + (h - y) * k[1]) / (k @ k), 0.0, 1.0)
    bx, by = x - top + k[0] * t, y - h + k[1] * t
    inside = (bx < 0) & (ay < 0)
    return np.where(inside, -1.0, 1.0) * np.sqrt(np.minimum(ax * ax + ay * ay, bx * bx + by * by))


def _stroke(q, points, r0, r1, some=None):
    """some: only these of its pieces."""
    if len(points) == 1:
        return np.linalg.norm(q - points[0], axis=1) - r0
    long_ = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
    whole = max(long_[-1], 1e-9)
    out = np.full(len(q), 1e9)
    for k in range(len(points) - 1) if some is None else some:
        a, b, s0, s1 = points[k], points[k + 1], long_[k] / whole, long_[k + 1] / whole
        v, e = b - a, q - a
        t = np.clip(e @ v / max(float(v @ v), 1e-12), 0.0, 1.0)
        e = e - t[:, None] * v
        out = np.minimum(out, np.sqrt(np.einsum("ij,ij->i", e, e)) - (r0 + (r1 - r0) * (s0 + (s1 - s0) * t)))
    return out


def _reach(s):
    """(the least, the most) corner of what a shape's step fills, without its mirrored self."""
    if s.name == "stroke":
        p, r = s.get("points"), max(s.get("radius"), s.get("end"))
        return p.min(0) - r, p.max(0) + r
    size = s.get("size")
    half = size.copy() if s.name == "ball" else np.array((max(size[:2]), size[2] / 2, max(size[:2]))) \
        if s.name == "can" else size / 2
    half = np.abs(made_.turned(s.get("turn"))) @ half
    return s.get("at") - half, s.get("at") + half


def _off(s, q):
    """How far places (n, 3) are off a shape's surface: under 0, they're in it."""
    if s.name == "stroke":
        return _stroke(q, s.get("points"), s.get("radius"), s.get("end"))
    q = (q - s.get("at")) @ made_.turned(s.get("turn"))
    size = s.get("size")
    return _ball(q, size) if s.name == "ball" else _box(q, size, s.get("round")) if s.name == "box" else _can(q, *size)


def _soft_min(a, b, k):
    if k <= 1e-6:
        return np.minimum(a, b)
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


# --------------------------------------------------------------------------- the grids

class Grid:
    """Numbers at whole places in space, in chunks that are there where something is."""

    def __init__(self, *kinds):
        self.kinds = kinds                               # (dtype, what there is where nothing is)
        self.chunks = {}                                 # {(x, y, z): [an array (C, C, C) of each kind]}

    def _over(self, lo, hi):
        rows = []
        for i, j in zip(lo.tolist(), np.asarray(hi).tolist()):
            row = []
            for n in range(i // C, (j - 1) // C + 1):
                a, b = max(i, n * C), min(j, n * C + C)
                row.append((n, slice(a - n * C, b - n * C), slice(a - i, b - i)))
            rows.append(row)
        for x, ix, ox in rows[0]:
            for y, iy, oy in rows[1]:
                for z, iz, oz in rows[2]:
                    yield (x, y, z), (ix, iy, iz), (ox, oy, oz)

    def take(self, lo, hi):
        """Arrays of what's from lo up to hi (whole numbers)."""
        lo, hi = np.asarray(lo, int), np.asarray(hi, int)
        out = [np.full(tuple(hi - lo), usual, kind) for kind, usual in self.kinds]
        for key, inner, outer in self._over(lo, hi):
            c = self.chunks.get(key)
            if c is not None:
                for o, a in zip(out, c):
                    o[outer] = a[inner]
        return out

    def put(self, lo, arrays, was=None):
        """Puts arrays back from lo on. was: a dict that gets what the chunks were, for those it hasn't got. Returns
        the keys of the chunks that changed."""
        lo, changed = np.asarray(lo, int), []
        for key, inner, outer in self._over(lo, lo + arrays[0].shape):
            c = self.chunks.get(key)
            new = [a[outer] for a in arrays]
            if c is None:
                if (new[0] == self.kinds[0][1]).all():
                    continue
                if len(self.chunks) >= MOST_CHUNKS:
                    raise ClayError("it's too big for how fine its clay is: make it coarser")
            elif all(np.array_equal(a[inner], n) for a, n in zip(c, new)):
                continue
            if was is not None and key not in was:
                was[key] = c
            c = [np.full((C, C, C), usual, kind) for kind, usual in self.kinds] if c is None else [a.copy() for a in c]
            for a, n in zip(c, new):
                a[inner] = n
            self.chunks[key] = c
            changed.append(key)
        return changed

    def bounds(self):
        """(lo, hi) in whole places round all the chunks, or None."""
        if not self.chunks:
            return None
        k = np.array(list(self.chunks))
        return k.min(0) * C, (k.max(0) + 1) * C


def _at_places(v, q):
    """A grid's numbers between its places: q (n, 3) in places from its corner."""
    top = np.array(v.shape) - 1
    q = np.clip(q, 0, top - 1e-6)
    i = q.astype(int)
    f = q - i
    out = 0.0
    for x in (0, 1):
        for y in (0, 1):
            for z in (0, 1):
                w = (f[:, 0] if x else 1 - f[:, 0]) * (f[:, 1] if y else 1 - f[:, 1]) * (f[:, 2] if z else 1 - f[:, 2])
                out = out + w * v[i[:, 0] + x, i[:, 1] + y, i[:, 2] + z]
    return out


def boxes(cells):
    """A block of cubes (an array: 0 nothing, else a colour and 1) as few boxes: [(lo, hi, colour)], both corners in."""
    left, out = cells.copy(), []
    nx, ny, nz = cells.shape
    for x, y, z in np.argwhere(cells):
        c = left[x, y, z]
        if not c:
            continue
        run = left[x, y, z:] == c
        k = nz if run.all() else z + int(run.argmin())
        j, i = y + 1, x + 1
        while j < ny and (left[x, j, z:k] == c).all():
            j += 1
        while i < nx and (left[i, y:j, z:k] == c).all():
            i += 1
        left[x:i, y:j, z:k] = 0
        out.append(((int(x), int(y), int(z)), (i - 1, j - 1, k - 1), int(c) - 1))
    return out


def cube_faces(cells, joined=True):
    """What's seen of a block of cubes that has one more cube all round it, as [(corners (4, 3), colour)] in cubes from
    its corner; joined: as few as it takes."""
    out = []
    for ax in range(3):
        u, w = (ax + 1) % 3, (ax + 2) % 3
        for way in (1, -1):
            shown = np.where(np.roll(cells, -way, ax) == 0, cells, 0)
            shown = np.moveaxis(shown, (ax, u, w), (0, 1, 2))[1:-1, 1:-1, 1:-1]
            for a in np.flatnonzero(shown.any((1, 2))):
                s = shown[a].copy()
                for i, j in np.argwhere(s):
                    c = s[i, j]
                    if not c:
                        continue
                    m = n = 1
                    if joined:
                        run = s[i, j:] == c
                        n = len(run) if run.all() else int(run.argmin())
                        while i + m < len(s) and (s[i + m, j:j + n] == c).all():
                            m += 1
                    s[i:i + m, j:j + n] = 0
                    q = np.zeros((4, 3))
                    q[:, ax] = a + 1 + (way > 0)
                    q[:, u], q[:, w] = np.array((0, m, m, 0)) + i + 1, np.array((0, 0, n, n)) + j + 1
                    out.append((q if way > 0 else q[::-1], int(c) - 1))
    return out


def inside(points, tris, colours, lo, shape, size):
    """Which of a block of places (from lo, `size` apart) are inside closed triangles: an array of 0 or a colour and
    1. It counts how often it goes through them on the way up."""
    p = (np.asarray(points, float) - lo) / size + (1.7e-5, 0.0, 2.3e-5)          # (never right through an edge)
    hits = {}
    for (a, b, c), colour in zip(p[tris], colours):
        n = (b[0] - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (b[2] - a[2])
        if abs(n) < 1e-14:
            continue
        x0, x1 = max(0, math.ceil(min(a[0], b[0], c[0]))), min(shape[0] - 1, math.floor(max(a[0], b[0], c[0])))
        z0, z1 = max(0, math.ceil(min(a[2], b[2], c[2]))), min(shape[2] - 1, math.floor(max(a[2], b[2], c[2])))
        if x1 < x0 or z1 < z0:
            continue
        x, z = np.meshgrid(np.arange(x0, x1 + 1), np.arange(z0, z1 + 1), indexing="ij")
        u = ((x - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (z - a[2])) / n
        v = ((b[0] - a[0]) * (z - a[2]) - (x - a[0]) * (b[2] - a[2])) / n
        on = (u >= 0) & (v >= 0) & (u + v <= 1)
        for i, j, y in zip(x[on].tolist(), z[on].tolist(), (a[1] + u * (b[1] - a[1]) + v * (c[1] - a[1]))[on].tolist()):
            hits.setdefault((i, j), []).append((y, colour))
    out = np.zeros(shape, np.uint8)
    for (i, j), ys in hits.items():
        ys.sort()
        for (y0, c0), (y1, c1) in zip(ys[::2], ys[1::2]):
            a, b = max(0, math.ceil(y0)), min(shape[1] - 1, math.floor(y1))
            if b >= a:
                k = np.arange(a, b + 1)
                out[i, a:b + 1, j] = np.where(k - y0 < y1 - k, c0, c1) + 1
    return out


# --------------------------------------------------------------------------- a part

class Part:
    """Some steps, and the clay and the cubes that they've made. dirty: keys of the chunks to draw anew (chunk)."""

    def __init__(self, piece, name, at=(0, 0, 0), turn=(0, 0, 0)):
        self.piece, self.name = piece, name
        self.at, self.turn = tuple(float(v) for v in at), tuple(float(v) for v in turn)
        self.steps, self.undone = [], []
        self.work, self.most_work = 0, None              # how much that's been, and may be
        self._clear()

    def _clear(self):
        """No clay and no cubes, and what was there is to be drawn anew."""
        self.dirty = {("clay", k) for k in getattr(self, "clay", Grid()).chunks} | {
            ("cubes", k) for k in getattr(self, "cubes", Grid()).chunks} | {("hard", None)}
        self.clay = Grid((np.float32, BAND * self.piece.grid), (np.uint8, 0))
        self.cubes = Grid((np.uint8, 0))
        self._was = []                                   # what each of the last steps changed

    # ----------------------------------------------------------------------- the steps
    def ball(self, at, size, colour=None, turn=(0, 0, 0), melt=0.0, how="add", mirror=False):
        """size: its radius, or one along x, y and z."""
        return self._step("ball", colour, at=at, size=size, turn=turn, melt=melt, how=how, mirror=mirror)

    def box(self, at, size, colour=None, turn=(0, 0, 0), round=0.0, melt=0.0, how="add", mirror=False):
        """round: how far its edges are rounded."""
        return self._step("box", colour, at=at, size=size, turn=turn, round=round, melt=melt, how=how, mirror=mirror)

    def can(self, at, size, colour=None, turn=(0, 0, 0), melt=0.0, how="add", mirror=False):
        """size: its radius below, its radius above, and how high it is."""
        return self._step("can", colour, at=at, size=size, turn=turn, melt=melt, how=how, mirror=mirror)

    def stroke(self, points, radius, colour=None, end=None, melt=0.0, how="add", mirror=False):
        """Clay squeezed out along some places; end: its radius at the last of them."""
        return self._step("stroke", colour, points=points, radius=radius, end=radius if end is None else end,
                          melt=melt, how=how, mirror=mirror)

    def smooth(self, at, radius, much=0.5, mirror=False):
        return self._step("smooth", None, at=at, radius=radius, much=much, mirror=mirror)

    def pull(self, at, by, radius, mirror=False):
        """What's round `at` goes along `by`, the less the further off it is."""
        return self._step("pull", None, at=at, by=by, radius=radius, mirror=mirror)

    def blocks(self, lo, hi=None, colour=None, how="add", mirror=False):
        """From one cube to another, both in it. (Cube (0, 0, 0) begins at the middle, and goes to +x, +y, +z.)"""
        return self._step("blocks", colour, lo=lo, hi=lo if hi is None else hi, how=how, mirror=mirror)

    def mesh(self, text, colour, at=(0, 0, 0), turn=(0, 0, 0), scale=1.0, mirror=False):
        """Triangles, from made.pack's text."""
        p, t = _unpack(text)
        return self.do(step("mesh", self.piece.number(colour), p, t, at=at, turn=turn, scale=scale, mirror=mirror))

    def _step(self, name, colour, **fields):
        how = fields.get("how", "paint")
        if colour is None and name in COLOURED and how != "cut":
            raise ClayError(f"{name}: what colour?")
        return self.do(step(name, -1 if colour is None or how == "cut" else self.piece.number(colour), **fields))

    def do(self, s):
        """Does a step, and keeps it. Returns the part."""
        if len(self.steps) >= MOST_STEPS:
            raise ClayError(f"that's {MOST_STEPS} steps: tidy() it, or begin another part")
        was = self._apply(s)
        self.steps.append(s)
        self.undone = []
        self._was = (self._was + [was])[-60:]
        return self

    def undo(self):
        """The last step undone. Returns it, or None."""
        if not self.steps:
            return None
        s = self.steps.pop()
        self.undone.append(s)
        if self._was:
            for grid, key, c in self._was.pop():
                self.put_back(grid, key, c)
            self.dirty.add(("hard", None))
        else:
            self.again()
        return s

    def redo(self):
        if not self.undone:
            return None
        s, rest = self.undone[-1], self.undone[:-1]
        self.do(s)
        self.undone = rest
        return s

    def again(self, steps=None):
        """Everything done anew, from other steps if there are some."""
        if steps is not None:
            self.steps, self.undone = list(steps), []
        self._clear()
        for s in self.steps:
            self._was = (self._was + [self._apply(s)])[-60:]
        return self

    def all_dirty(self):
        """All of it's to be seen anew."""
        for grid in ("clay", "cubes"):
            self.dirty |= {(grid, (x + i, y + j, z + k)) for x, y, z in getattr(self, grid).chunks
                           for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)}
        self.dirty.add(("hard", None))

    def put_back(self, grid, key, c):
        """A chunk as it was: None if it wasn't there."""
        chunks = getattr(self, grid).chunks
        was = {key: chunks.get(key)}
        if c is None:
            chunks.pop(key, None)
        else:
            chunks[key] = c
        self._touch(grid, was)

    def _touch(self, grid, was):
        """Chunks aren't what they were ({key: that}): they're dirty, and those beside them that it shows in."""
        g = getattr(self, grid)
        usual = [u for _, u in g.kinds]
        for (x, y, z), old in was.items():
            new = g.chunks.get((x, y, z))
            other = False
            for a, b in zip(old or usual, new or usual):
                other = other | (a != b)
            if not np.any(other):
                continue
            beside = []
            for ax in ((1, 2), (0, 2), (0, 1)):          # (a chunk's skin is made with two places of the next)
                row = np.broadcast_to(other, (C, C, C)).any(ax)
                beside.append([0] + [-1] * bool(row[:2].any()) + [1] * bool(row[-2:].any()))
            for i in beside[0]:
                for j in beside[1]:
                    for k in beside[2]:
                        self.dirty.add((grid, (x + i, y + j, z + k)))

    def _apply(self, s):
        """Does it to the grids. Returns [(grid, chunk, what it was)]."""
        if s.colour >= len(self.piece.colours):
            raise ClayError(f"there's no colour {s.colour}")
        if s.name == "mesh" or s.name in ("ball", "box", "can", "stroke", "blocks") and s.how == "hard":
            if s.name == "blocks":
                raise ClayError("blocks are hard as they are")
            self.dirty.add(("hard", None))
            return []
        if s.name == "blocks":
            name, was = "cubes", self._blocks(s)
        else:
            name, was = "clay", {}
            if s.name in ("smooth", "pull"):
                for m in (False, True)[:1 + bool(s.get("mirror"))]:
                    self._rub(s, m, was) if s.name == "smooth" else self._pull(s, m, was)
            else:
                self._shape(s, was)
        self._touch(name, was)
        return [(name, k, c) for k, c in was.items()]

    def _worked(self, cells, times=1):
        if cells > MOST_CELLS:
            raise ClayError("that's too big for how fine the clay is: make it coarser")
        self.work += cells * times
        if self.most_work is not None and self.work > self.most_work:
            raise ClayError("that would take too long to build")

    def _region(self, lo, hi, more, times=1):
        """The places (whole numbers) round something in metres, and `more` metres."""
        g = self.piece.grid
        lo, hi = np.floor((lo - more) / g).astype(int), np.ceil((hi + more) / g).astype(int) + 1
        self._worked(float(np.prod((hi - lo).astype(float))), times)
        return lo, hi

    def _places(self, lo, hi):
        g = self.piece.grid
        return np.stack(np.meshgrid(*[np.arange(a, b) * g for a, b in zip(lo, hi)], indexing="ij"), -1).reshape(-1, 3)

    def _shape(self, s, was):
        g, how = self.piece.grid, s.how
        band = BAND * g
        melt = min(s.get("melt"), band)
        a, b = _reach(s)
        for flip in (1.0, -1.0)[:1 + bool(s.get("mirror"))]:
            side = np.array((flip, 1.0, 1.0))
            ends = np.array((a * side, b * side))
            far = g if how == "paint" else band + melt
            many = np.prod((np.ptp(ends, 0) + 2 * far) / g + 2) * (1 + len(s.numbers) // 60)
            if many > 150_000:
                self._shape_big(s, side, ends, far, was)
                continue
            lo, hi = self._region(ends.min(0), ends.max(0), far, 1 + len(s.numbers) // 30)
            d, c = self.clay.take(lo, hi)
            off = _off(s, self._places(lo, hi) * side).reshape(d.shape)
            self.clay.put(lo, self._mixed(s, d, c, off, melt), was)

    def _mixed(self, s, d, c, off, melt):
        """What the clay (d, c) is with a shape in it whose surface is so far off."""
        band = BAND * self.piece.grid
        if s.how == "paint":
            return d, np.where(off < 0, s.colour, c).astype(np.uint8)
        if s.how == "cut":
            d = -_soft_min(-d, off, melt)
        else:
            c = np.where(off < d, s.colour, c).astype(np.uint8)
            d = _soft_min(d, off, melt)
        return np.clip(d, -band, band).astype(np.float32), c

    def _shape_big(self, s, side, ends, far, was):
        """_shape, chunk by chunk: only those that it comes near to."""
        g, wide = self.piece.grid, C * self.piece.grid
        lo, hi = np.floor((ends.min(0) - far) / wide).astype(int), np.floor((ends.max(0) + far) / wide).astype(int) + 1
        if np.prod((hi - lo).astype(float)) > 40_000:
            raise ClayError("that's too big for how fine the clay is: make it coarser")
        keys = np.stack(np.meshgrid(*[np.arange(a, b) for a, b in zip(lo, hi)], indexing="ij"), -1).reshape(-1, 3)
        mid = (keys * wide + (C - 1) / 2 * g) * side
        reach = math.sqrt(3) * (C - 1) / 2 * g + far
        pieces = None
        if s.name == "stroke" and len(s.get("points")) > 1:
            n = len(s.get("points")) - 1
            r0, r1 = s.get("radius"), s.get("end")
            pieces = np.stack([_stroke(mid, s.get("points"), r0, r1, [k]) for k in range(n)]) < reach
            near = pieces.any(0)
        elif s.name == "ball" and s.numbers[3] != s.numbers[4] or s.name == "ball" and s.numbers[4] != s.numbers[5]:
            near = np.ones(len(keys), bool)              # (how far off an egg is, is only known near it)
        else:
            near = _off(s, mid) < reach
        rows = np.flatnonzero(near)
        times = 1 if pieces is None else float(pieces[:, rows].sum()) / max(1, len(rows))
        if len(rows) > MOST_CHUNKS:
            raise ClayError("that's too big for how fine the clay is: make it coarser")
        self._worked(0, 0)
        self.work += len(rows) * C ** 3 * times
        unit = np.stack(np.meshgrid(*[np.arange(C)] * 3, indexing="ij"), -1).reshape(-1, 3)
        for i in rows:
            at = keys[i] * C
            q = (at + unit) * g * side
            off = _off(s, q) if pieces is None else _stroke(q, s.get("points"), s.get("radius"), s.get("end"),
                                                            np.flatnonzero(pieces[:, i]))
            d, c = self.clay.take(at, at + C)
            self.clay.put(at, self._mixed(s, d, c, off.reshape(d.shape), min(s.get("melt"), BAND * g)), was)

    def _rub(self, s, flip, was):
        at, r = s.get("at") * ((-1.0 if flip else 1.0), 1.0, 1.0), s.get("radius")
        lo, hi = self._region(at - r, at + r, 2 * self.piece.grid)
        d, c = self.clay.take(lo, hi)
        w = np.linalg.norm(self._places(lo, hi) - at, axis=1).reshape(d.shape) / r
        w = np.clip(1.0 - w * w, 0.0, 1.0) * s.get("much")
        for _ in range(4):
            m = d.astype(float)
            for ax in range(3):
                e = np.pad(m, [(1, 1) if k == ax else (0, 0) for k in range(3)], mode="edge")
                m = (np.take(e, range(0, d.shape[ax]), ax) + 2 * m + np.take(e, range(2, d.shape[ax] + 2), ax)) / 4
            d = d + (m - d) * w
        self.clay.put(lo, (d.astype(np.float32), c), was)

    def _pull(self, s, flip, was):
        side = np.array((-1.0 if flip else 1.0, 1.0, 1.0))
        g, at, by, r = self.piece.grid, s.get("at") * side, s.get("by") * side, s.get("radius")
        n = max(1, math.ceil(float(np.linalg.norm(by)) / (0.35 * r)))            # (a long way a bit at a time)
        if n > 60:
            raise ClayError("pull: that's a long way for so small a hold")
        for k in range(n):
            mid, v = at + by * (k / n), by / n
            lo, hi = self._region(mid - r, mid + r, g)
            more = math.ceil(float(np.abs(v).max()) / g) + 1
            d, c = self.clay.take(lo - more, hi + more)
            q = self._places(lo, hi)
            w = np.clip(1.0 - np.einsum("ij,ij->i", q - mid - v * 0.5, q - mid - v * 0.5) / (r * r), 0.0, 1.0) ** 2
            back = (q - v * w[:, None]) / g - (lo - more)
            shape = tuple(hi - lo)
            i = np.clip(np.round(back).astype(int), 0, np.array(c.shape) - 1)
            self.clay.put(lo, (_at_places(d, back).reshape(shape).astype(np.float32),
                               c[i[:, 0], i[:, 1], i[:, 2]].reshape(shape)), was)

    def _blocks(self, s):
        a, b, was = s.get("lo").astype(int), s.get("hi").astype(int), {}
        ways = [(np.minimum(a, b), np.maximum(a, b) + 1)]
        if s.get("mirror"):
            lo, hi = ways[0]
            ways.append((np.array((-hi[0], *lo[1:])), np.array((-lo[0], *hi[1:]))))
        for lo, hi in ways:
            self._worked(float(np.prod((hi - lo).astype(float))))
            c, = self.cubes.take(lo, hi)
            c = np.zeros_like(c) if s.how == "cut" else np.where(c > 0, s.colour + 1, 0).astype(np.uint8) \
                if s.how == "paint" else np.full_like(c, s.colour + 1)
            self.cubes.put(lo, (c, ), was)
        return was

    # ----------------------------------------------------------------------- what it looks like
    def chunk(self, key):
        """What's seen of a chunk that was in `dirty`, as (points, normals, colour numbers, triangles), or None."""
        grid, k = key
        if grid == "hard":
            rows = self._hard()
            if not rows:
                return None
            p = np.concatenate([q.reshape(-1, 3) for q, _ in rows])
            c = np.concatenate([np.full(len(q) * 3, i) for q, i in rows])
            n = made_.crease_normals(p.reshape(-1, 3, 3), 40.0).reshape(-1, 3)
            return p, n, c, np.arange(len(p)).reshape(-1, 3)
        if grid == "cubes":
            if k not in self.cubes.chunks:
                return None
            lo = np.array(k) * C - 1
            rows = cube_faces(self.cubes.take(lo, lo + C + 2)[0])
            return self._cubed(rows, lo) if rows else None
        lo = np.array(k) * C - 1
        near = [c[0] for c in (self.clay.chunks.get((k[0] + i, k[1] + j, k[2] + h)) for i in (-1, 0, 1)
                               for j in (-1, 0, 1) for h in (-1, 0, 1)) if c is not None]
        if not any(c.min() < 0 for c in near):
            return None
        return self._skin(lo - 1, lo + C + 3)

    def _cubed(self, rows, lo):
        q = np.array([r[0] for r in rows])
        n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        i = np.arange(len(q))[:, None] * 4
        return ((q + lo) * self.piece.block).reshape(-1, 3), np.repeat(n, 4, 0), np.repeat([r[1] for r in rows], 4), \
            np.concatenate([i + (0, 1, 2), i + (0, 2, 3)])

    def _skin(self, lo, hi):
        """The clay's surface from place lo up to hi: the outermost places are only for the normals."""
        d, c = self.clay.take(lo, hi)
        v = d[1:-1, 1:-1, 1:-1].astype(float)
        if not ((v < 0).any() and (v >= 0).any()):
            return None
        g = self.piece.grid
        p, t = nets(v, (1.0, 1.0, 1.0), 1.0, True)
        if not len(t):
            return None
        e = np.concatenate([np.eye(3), -np.eye(3)])[:, None] * 0.75
        n = _at_places(d, (p + e).reshape(-1, 3)).reshape(6, -1)
        n = (n[:3] - n[3:]).T
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        i = np.round(p - n * 0.3).astype(int)
        return (p + lo) * g, n, c[i[:, 0], i[:, 1], i[:, 2]].astype(int), t

    def _hard(self):
        """[(triangles (t, 3, 3), colour)] of what's hard."""
        out = []
        for s in self.steps:
            if s.name == "mesh":
                p, t = s.points * s.get("scale"), s.tris
            elif s.name in ("ball", "box", "can", "stroke") and s.how == "hard":
                if s.name == "stroke":
                    p, t = _tube(s.get("points"), s.get("radius"), s.get("end"))
                else:
                    size = s.get("size")
                    p, faces = made_.shape_ball(tuple(size), 10, 16) if s.name == "ball" else \
                        made_.shape_box(size, bevel=min(s.get("round"), size.min() * 0.49)) if s.name == "box" else \
                        made_.shape_lathe([(size[0], -size[2] / 2), (size[1], size[2] / 2)], 24)
                    t = made_.cut(p, faces) if isinstance(faces, list) else faces
            else:
                continue
            if s.name != "stroke":
                p = p @ made_.turned(s.get("turn")).T + s.get("at")
            q = p[t]
            out.append((q, s.colour))
            if s.get("mirror"):
                out.append(((q * (-1.0, 1.0, 1.0))[:, ::-1], s.colour))
        return out

    def shapes(self, most=20000):
        """All of it, as [(triangles (t, 3, 3), colour number)], for a Made: at most so many triangles of clay."""
        out = self._hard()
        b = self.cubes.bounds()
        if b is not None:
            by = {}
            for q, c in cube_faces(self.cubes.take(b[0] - 1, b[1] + 1)[0]):
                by.setdefault(c, []).append(q)
            for c, q in by.items():
                q = (np.array(q) + b[0] - 1) * self.piece.block
                out.append((np.concatenate([q[:, (0, 1, 2)], q[:, (0, 2, 3)]]), c))
        b = self.clay.bounds()
        skin = self._skin(b[0] - 3, b[1] + 3) if b is not None else None
        if skin is not None:
            p, _, c, t = skin
            if len(t) > most:
                from .convert import thin
                t = np.asarray(thin(p, t, most))
            c = np.sort(c[t], 1)[:, 1]                   # (two corners of three, if there are)
            for k in np.unique(c):
                out.append((p[t[c == k]], int(k)))
        return out

    def bounds(self):
        """(least, most) corner of it, in metres, or None."""
        ends = []
        for grid, size in ((self.clay, self.piece.grid), (self.cubes, self.piece.block)):
            for k, c in grid.chunks.items():
                i = np.argwhere(c[0] < 0 if grid is self.clay else c[0] > 0)
                if len(i):
                    ends += [(np.array(k) * C + i.min(0)) * size,
                             (np.array(k) * C + i.max(0) + (grid is self.cubes)) * size]
        for q, _ in self._hard():
            ends += [q.reshape(-1, 3).min(0), q.reshape(-1, 3).max(0)]
        return (np.min(ends, 0), np.max(ends, 0)) if ends else None

    def touch(self, at, reach=0.0):
        """How far a place is off the clay's or the cubes' surface, roughly (under 0: it's in it), or None if it's
        nowhere near."""
        g, best = self.piece.grid, None
        q = np.asarray(at, float)
        i = np.floor(q / g).astype(int)
        d = float(_at_places(self.clay.take(i, i + 2)[0].astype(float), (q / g - i)[None])[0])
        if d < BAND * g * 0.98:
            best = d
        n = np.floor((q - reach) / self.piece.block).astype(int), np.floor((q + reach) / self.piece.block).astype(int)
        if self.cubes.take(n[0], n[1] + 1)[0].any():
            best = 0.0 if best is None else min(best, 0.0)
        return best

    def ray(self, at, way, far=50.0):
        """Where a line first meets it: (place, the way out of it there), or None. way: a unit vector."""
        at, way, box = np.asarray(at, float), np.asarray(way, float), self.bounds()
        if box is None:
            return None
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.sort(np.stack([(box[0] - 1e-3 - at) / way, (box[1] + 1e-3 - at) / way]), 0)
        t0, t1 = max(0.0, float(np.nanmax(t[0]))), min(far, float(np.nanmin(t[1])))
        if t1 < t0:
            return None
        best = None
        small = min(self.piece.grid if self.clay.chunks else 1e9, self.piece.block if self.cubes.chunks else 1e9) * 0.5
        if small < 1e8:
            q = at + way * np.arange(t0, t1 + small, small)[:, None]
            solid = np.zeros(len(q), bool)
            for grid, size, off in ((self.clay, self.piece.grid, 0.5), (self.cubes, self.piece.block, 0.0)):
                if grid.chunks:
                    i = np.floor(q / size + off).astype(int)
                    lo, hi = i.min(0), i.max(0) + 1
                    v, i = grid.take(lo, hi)[0], i - lo
                    v = v[i[:, 0], i[:, 1], i[:, 2]]
                    solid |= v < 0 if grid is self.clay else v > 0
            if solid.any():
                k = int(solid.argmax())
                p = q[k]
                e = np.eye(3) * small * 2
                n = np.array([self._full(p + v) - self._full(p - v) for v in e])
                n = -way if np.linalg.norm(n) < 1e-9 else n / np.linalg.norm(n)
                best = float((p - at) @ way), p, n
        for q, _ in self._hard():
            e1, e2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
            h = np.cross(way, e2)
            det = np.einsum("ij,ij->i", e1, h)
            det = np.where(np.abs(det) < 1e-14, np.inf, det)
            s = at - q[:, 0]
            u, k = np.einsum("ij,ij->i", s, h) / det, np.cross(s, e1)
            v, t = k @ way / det, np.einsum("ij,ij->i", e2, k) / det
            on = (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6) & (t < (best[0] if best else far))
            if on.any():
                j = int(np.where(on, t, np.inf).argmin())
                n = np.cross(e1[j], e2[j])
                best = float(t[j]), at + way * t[j], n / max(1e-12, float(np.linalg.norm(n)))
        return None if best is None else best[1:]

    def _full(self, p):
        """How empty it is at a place: for which way is out."""
        g, b = self.piece.grid, self.piece.block
        i, j = np.floor(p / g).astype(int), np.floor(p / b).astype(int)
        return float(_at_places(self.clay.take(i, i + 2)[0].astype(float), (p / g - i)[None])[0]) / g - \
            (4.0 if self.cubes.take(j, j + 1)[0].any() else 0.0)

    # ----------------------------------------------------------------------- from one to the other
    def to_blocks(self, block=None):
        """All of it as cubes. (block: the size of them, for the whole piece, if it's none of its parts' yet.)"""
        if block is not None:
            self.piece.set_block(block)
        size, box = self.piece.block, self.bounds()
        if box is None:
            return self
        lo = np.floor(box[0] / size - 1e-6).astype(int)
        shape = tuple(np.ceil(box[1] / size + 1e-6).astype(int) - lo)
        if np.prod(np.array(shape, float)) > MOST_CELLS:
            raise ClayError("that would be too many cubes: make them bigger")
        cells = np.zeros(shape, np.uint8)
        first = (lo + 0.5) * size
        if self.clay.chunks:
            q = np.stack(np.meshgrid(*[f + np.arange(n) * size for f, n in zip(first, shape)], indexing="ij"),
                         -1).reshape(-1, 3) / self.piece.grid
            a, b = self.clay.bounds()
            d, c = self.clay.take(a - 1, b + 1)
            near = np.logical_and(q > a, q < b - 1).all(1)
            i = np.round(q[near] - a + 1).astype(int)
            on = _at_places(d, q[near] - a + 1) < 0
            cells.reshape(-1)[np.flatnonzero(near)[on]] = c[i[:, 0], i[:, 1], i[:, 2]][on] + 1
        was, = self.cubes.take(lo, lo + shape)
        cells = np.where(was > 0, was, cells)
        for t, c in self._lumps():
            m = inside(t.reshape(-1, 3), np.arange(len(t) * 3).reshape(-1, 3), c, first, shape, size)
            cells = np.where(m > 0, m, cells)
        rows = boxes(cells)
        if len(rows) > MOST_STEPS:
            raise ClayError("that would be too many cubes: make them bigger")
        return self.again([step("blocks", c, lo=lo + a, hi=lo + b) for a, b, c in rows])

    def _lumps(self):
        """What's hard: [(triangles, colours)], the meshes that stand together at once (one body's in many colours)."""
        rows = self._hard()
        if not rows:
            return []
        return [(np.concatenate([q for q, _ in rows]), np.concatenate([np.full(len(q), c) for q, c in rows]))]

    def to_clay(self):
        """All of it as clay: what's hard, and the cubes, whose edges melt into each other a little."""
        g, block, steps = self.piece.grid, self.piece.block, []
        for s in self.steps:
            if s.name == "blocks" or s.name == "mesh":
                continue
            steps.append(s.but(how="add") if s.name in ("ball", "box", "can", "stroke") and s.how == "hard" else s)
        b = self.cubes.bounds()
        if b is not None:
            steps += self._boxed(boxes(self.cubes.take(*b)[0]), b[0], block)
        rows = [s for s in self.steps if s.name == "mesh"]
        if rows:
            it = Part(self.piece, self.name)
            it.steps = rows
            box = it.bounds()
            size = max(2 * g, float(np.cbrt(np.prod(box[1] - box[0]) / 60_000)))
            lo = np.floor(box[0] / size).astype(int)
            shape = tuple(np.ceil(box[1] / size).astype(int) - lo + 1)
            t, c = it._lumps()[0]
            m = inside(t.reshape(-1, 3), np.arange(len(t) * 3).reshape(-1, 3), c, (lo + 0.5) * size, shape, size)
            steps += self._boxed(boxes(m), lo, size)
        if len(steps) > MOST_STEPS:
            raise ClayError("that's too fine to be clay: make its cubes bigger")
        return self.again(steps)

    @staticmethod
    def _boxed(rows, lo, size):
        out = []
        for a, b, c in rows:
            a, b = (lo + a) * size, (lo + np.array(b) + 1) * size
            out.append(step("box", c, at=(a + b) / 2, size=b - a, melt=size * 0.5))
        return out

    # ----------------------------------------------------------------------- fewer steps
    def tidy(self, seconds=2.0):
        """Leaves out the steps that nobody sees any more, and says the rest with fewer numbers. Returns how many
        steps that was."""
        n, g = len(self.steps), self.piece.grid
        until = time.perf_counter() + seconds
        cubes = [s for s in self.steps if s.name == "blocks"]
        b = self.cubes.bounds()
        if cubes:
            rows = [] if b is None else [step("blocks", c, lo=b[0] + a, hi=b[0] + z) for a, z, c in
                                         boxes(self.cubes.take(*b)[0])]
            cubes = rows if len(rows) < len(cubes) else cubes
        clay = []
        for s in self.steps:
            if s.name == "blocks":
                continue
            if s.name == "stroke":
                s = s.but(points=fewer_points(s.get("points"), g * 0.15))
            clay.append(s)
        more = True
        while more:                                      # (once one's gone, another may not be needed either)
            more = False
            for i in range(len(clay) - 1, -1, -1):
                if time.perf_counter() > until:
                    more = False
                    break
                if clay[i].name in ("smooth", "pull") or clay[i].name != "mesh" and clay[i].how != "hard":
                    if self._same(clay, clay[:i] + clay[i + 1:], i):
                        del clay[i]
                        more = True
        self.again(clay + cubes)
        return n - len(self.steps)

    def _touched(self, s):
        """The places that a clay step can change, (lo, hi) in metres."""
        g = self.piece.grid
        if s.name in ("smooth", "pull"):
            at, r = s.get("at"), s.get("radius") + 3 * g
            ends = [at - r, at + r]
            if s.name == "pull":
                ends += [at + s.get("by") - r, at + s.get("by") + r]
        else:
            a, b = _reach(s)
            more = BAND * g * 2 + s.get("melt")
            ends = [a - more, b + more]
        ends = np.array(ends)
        if s.get("mirror"):
            ends = np.concatenate([ends, ends * (-1.0, 1.0, 1.0)])
        return ends.min(0), ends.max(0)

    def _same(self, a, b, i):
        """Whether the clay looks the same after the steps b as after a, round step i of a."""
        lo, hi = self._touched(a[i])
        g, seen = self.piece.grid, []
        where = np.floor(lo / g).astype(int), np.ceil(hi / g).astype(int)
        if np.prod((where[1] - where[0]).astype(float)) > MOST_CELLS:
            return False
        for steps in (a, b):
            it = Part(self.piece, self.name)
            for s in steps:
                if s.name == "mesh" or s.name not in ("smooth", "pull") and s.how == "hard":
                    continue
                l, h = self._touched(s)
                if (l < hi).all() and (h > lo).all():
                    it._apply(s)
            seen.append(it.clay.take(*where))
        (d0, c0), (d1, c1) = seen
        near = np.minimum(np.abs(d0), np.abs(d1)) < g * 1.5
        return not near.any() or bool(np.abs(d0 - d1)[near].max() < g * 0.06 and (c0 == c1)[near & (d0 < 0)].all())


def _tube(points, r0, r1, sides=12):
    """A stroke's triangles, with sharp ends."""
    p = np.asarray(points, float)
    if len(p) == 1:
        q, faces = made_.shape_ball(r0, 8, sides)
        return q + p[0], made_.cut(q, faces) if isinstance(faces, list) else faces
    way = np.gradient(p, axis=0)
    way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
    side = np.cross(way[0], np.eye(3)[int(np.abs(way[0]).argmin())])
    rings, a = [], np.linspace(0, 2 * math.pi, sides, endpoint=False)
    for k, (q, w) in enumerate(zip(p, way)):
        side = side - w * (side @ w)
        side /= max(np.linalg.norm(side), 1e-9)
        r = r0 + (r1 - r0) * k / (len(p) - 1)
        rings.append(q + r * (np.cos(a)[:, None] * side + np.sin(a)[:, None] * np.cross(w, side)))
    q = np.concatenate(rings + [p[:1], p[-1:]])
    t, n = [], len(p) * sides
    for k in range(len(p) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            a, b, c, d = k * sides + i, k * sides + j, (k + 1) * sides + j, (k + 1) * sides + i
            t += [(a, b, c), (a, c, d)]
    for i in range(sides):
        j = (i + 1) % sides
        t += [(n, j, i), (n + 1, n - sides + i, n - sides + j)]
    return q, np.array(t)


# --------------------------------------------------------------------------- a piece

class Piece:
    """See the module. grid: how fine the clay is, block: how big the cubes are, both in metres; use: what it's for,
    one of USES."""

    def __init__(self, name, colours, grid=0.01, block=0.02, use="part"):
        self.name, self.colours = _named(name, "name"), {}
        for k, c in dict(colours).items():
            self.colour(k, *c)
        if not 0.001 <= grid <= 0.25 or not 0.002 <= block <= 1.0:
            raise ClayError("grid is from 0.001 to 0.25 metres, block from 0.002 to 1")
        if use not in USES:
            raise ClayError(f"use is one of {', '.join(USES)}")
        self.grid, self.block, self.use, self.parts = round(float(grid), 5), round(float(block), 5), use, []

    def colour(self, name, material, rgb, glow=0.0):
        """Another colour, or an old one mixed anew."""
        name = _named(name, "a colour's name")
        rgb = tuple(round(float(v), 3) for v in rgb)
        if material not in surfaces.MATERIALS:
            raise ClayError(f"{name}: a material is one of {', '.join(surfaces.NAMES)}")
        if len(rgb) != 3 or not all(0.0 <= v <= 1.0 for v in rgb) or not 0.0 <= glow <= 10.0:
            raise ClayError(f"{name}: red, green and blue are from 0 to 1, and glow from 0 to 10")
        if name not in self.colours and len(self.colours) >= MOST_COLOURS:
            raise ClayError(f"{MOST_COLOURS} colours are the most")
        self.colours[name] = (material, rgb, round(float(glow), 2)) if glow else (material, rgb)
        return name

    def number(self, colour):
        try:
            return list(self.colours).index(colour)
        except ValueError:
            raise ClayError(f"there's no colour {colour!r}: it's one of {', '.join(self.colours)}") from None

    def near(self, rgb, material=None, within=0.07):
        """The name of the colour that's most like one; if none's that near, a new one."""
        rgb = np.clip(np.asarray(rgb, float), 0.0, 1.0)
        rows = sorted((float(np.linalg.norm(rgb - c[1])), k) for k, c in self.colours.items()
                      if material in (None, c[0]))
        if rows and (rows[0][0] < within or len(self.colours) >= MOST_COLOURS):
            return rows[0][1]
        if len(self.colours) >= MOST_COLOURS:
            return next(iter(self.colours))
        return self.colour(f"colour {len(self.colours) + 1}", material or "paint", rgb)

    def set_block(self, block):
        if any(p.cubes.chunks for p in self.parts):
            raise ClayError("there are cubes already")
        if not 0.002 <= block <= 1.0:
            raise ClayError("block is from 0.002 to 1 metres")
        self.block = round(float(block), 5)

    def part(self, name=None, at=(0, 0, 0), turn=(0, 0, 0)):
        """A new Part. at and turn: where it is in the piece."""
        if len(self.parts) >= MOST_PARTS:
            raise ClayError(f"{MOST_PARTS} parts are the most")
        name = _named(name or f"part {len(self.parts) + 1}", "a part's name")
        if any(p.name == name for p in self.parts):
            raise ClayError(f"there's a part {name!r} already")
        if len(at) != 3 or len(turn) != 3 or not all(math.isfinite(v) and abs(v) <= FAR for v in at) or \
                not all(math.isfinite(v) and abs(v) <= 360 for v in turn):
            raise ClayError(f"{name}: at and turn are three numbers each")
        self.parts.append(Part(self, name, [round(float(v), 4) for v in at], [round(float(v), 2) for v in turn]))
        return self.parts[-1]

    def add_model(self, made, at=(0, 0, 0), scale=1.0, most=8000):
        """Another model (a made.Made: bringin.load's, of a .glb or .obj; or kit()'s), a part for each of its own."""
        from .convert import thin
        whole = max(1, made.triangles)
        places, new = made.places(), []
        for name, shapes in made._pieces().items():
            if not shapes:
                continue
            by = {}
            for q, uv, colour, *_ in shapes:
                look = made.look(colour)
                rgb = look[1]
                if colour in made.pictures:
                    img = made.pictures[colour]
                    rgb = img[..., :3].reshape(-1, 3).mean(0) / 255.0
                own = self.near(rgb, look[0])
                if look[2]:
                    m, c = self.colours[own][:2]
                    if len(self.colours[own]) < 3:
                        own = self.colour(f"glow {len(self.colours) + 1}"[:24], m, c, min(10.0, look[2])) \
                            if len(self.colours) < MOST_COLOURS else own
                by.setdefault(own, []).append(np.asarray(q, float).reshape(-1, 3))
            word = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()[:20] or "part"
            n, taken = 2, {p.name for p in self.parts}
            free = word
            while free in taken:
                free, n = f"{word} {n}", n + 1
            part = self.part(free)
            m = places[name]
            for own, q in by.items():
                q = np.concatenate(q) @ m[:3, :3].T + m[:3, 3]
                p, i = np.unique(np.round(q, 6), axis=0, return_inverse=True)
                t = i.reshape(-1, 3)
                t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
                if whole > most and len(t) > 12:
                    t = np.asarray(thin(p, t, max(12, int(len(t) * most / whole))))
                if not len(t):
                    continue
                used, i = np.unique(t, return_inverse=True)
                part.do(step("mesh", self.number(own), p[used], i.reshape(-1, 3), at=at, scale=scale))
            new.append(part)
        return new

    def bounds(self):
        """(least, most) corner of all of it, or None."""
        ends = []
        for part in self.parts:
            b = part.bounds()
            if b is not None:
                m = made_.turned(part.turn)
                q = np.array([[b[i][0], b[j][1], b[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)])
                ends.append(q @ m.T + part.at)
        return (np.concatenate(ends).min(0), np.concatenate(ends).max(0)) if ends else None

    def tidy(self, seconds=2.0):
        until = time.perf_counter() + seconds
        return sum(p.tidy(max(0.1, until - time.perf_counter())) for p in self.parts)

    def made(self, most=20000):
        """The made.Made of it."""
        m = made_.Made(self.name, self.colours, smooth=40)
        m.piece = self                                   # (so that whoever loads the program can work on)
        names = list(self.colours)
        for part in self.parts:
            it = m.part(part.name, at=part.at, turn=part.turn)
            for q, c in part.shapes(most // max(1, len(self.parts))):
                it._add((q.reshape(-1, 3), np.arange(len(q) * 3).reshape(-1, 3)), names[c], (0, 0, 0), (0, 0, 0))
        return m

    def text(self, by=None):
        """The program that builds it."""
        out = [f'"""{self.name.capitalize()}: made by hand with Andopy' + (f", by {_person(by)}" if by else "")
               + '. Change it, and that\'s how it is."""',
               "from procibattle import made", "from procibattle.clay import Piece", "", "COLOURS = {"]
        out += [f"    {_quoted(k)}: {_code(c)}," for k, c in self.colours.items()]
        out += ["}", ""]
        taken, calls, names = {"build", "made", "Piece", "COLOURS", "p"}, [], list(self.colours)
        for part in self.parts:
            word = re.sub(r"[^a-z0-9]+", "_", part.name).strip("_") or "part"
            word = "part_" + word if word[0].isdigit() or keyword.iskeyword(word) else word
            free, n = word, 2
            while free in taken:
                free, n = f"{word}_{n}", n + 1
            taken.add(free)
            where = "".join(f", {k}={_code(v)}" for k, v in (("at", part.at), ("turn", part.turn)) if any(v))
            calls.append(f"    {free}(p.part({_quoted(part.name)}{where}))")
            out += ["", f"def {free}(b):"] + ["    " + r for s in part.steps for r in _line(s, names)]
            out += [] if part.steps else ["    pass"]
            out += [""]
        out += ["", "def build():", f"    p = Piece({_quoted(self.name)}, COLOURS, grid={_code(self.grid)}, "
                f"block={_code(self.block)}, use={_quoted(self.use)})", *calls, "    return p.made()", "", "",
                'if __name__ == "__main__":', "    made.show(build)", ""]
        return "\n".join(out)


def _named(name, what):
    name = str(name).lower().strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9 _-]{0,31}", name):
        raise ClayError(f"{what} is up to 32 letters, numbers and spaces, not {name[:40]!r}")
    return name


def _person(name):
    if not re.fullmatch(r"\w[\w '_-]{0,23}", str(name)):
        raise ClayError(f"by: a name is up to 24 letters, numbers and spaces, not {str(name)[:40]!r}")
    return str(name)


def _quoted(s):
    return json.dumps(s)


def _code(v):
    if isinstance(v, str):
        return _quoted(v)
    if isinstance(v, (tuple, list, np.ndarray)):
        return "(" + ", ".join(_code(q) for q in v) + ("," if len(v) == 1 else "") + ")"
    v = round(float(v), 5) + 0.0
    return str(int(v)) if v == int(v) else repr(v)


def _line(s, names):
    """A step as a line of the program, or more if it's long."""
    head, more = [], []
    colour = _quoted(names[s.colour]) if s.colour >= 0 else None
    if s.name == "mesh":
        head = ['"""\\\n' + "\n".join(re.findall(".{1,112}", made_.pack(s.points, s.tris))) + '"""', colour]
    for field, n, _, _, usual in STEPS[s.name]:
        v = s.get(field)
        if s.name == "stroke" and field in ("points", "end"):
            if field == "end" and v != s.get("radius"):
                more.append(f"end={_code(v)}")
            continue
        if field == "how":
            if s.how != "add":
                more.append(f'how="{s.how}"')
        elif field == "mirror":
            if v:
                more.append("mirror=True")
        elif usual is None:
            if field == "hi" and (v == s.get("lo")).all():
                continue
            if field == "size" and s.name == "ball" and v[0] == v[1] == v[2]:
                v = v[0]
            head.append(_code(v))
        elif not np.array_equal(v, usual):
            more.append(f"{field}={_code(v)}")
    if s.name == "stroke":
        head.insert(0, "[" + ", ".join(_code(q) for q in s.get("points")) + "]")
    if s.name != "mesh" and colour is not None:
        bare = s.name == "blocks" and len(head) == 1
        head.append("colour=" + colour if bare else colour)
    text = f"b.{s.name}(" + ", ".join(head + more) + ")"
    if len(text) <= 114 or s.name == "mesh":
        return text.split("\n") if s.name != "mesh" else [text]
    rows, row = [], ""
    for word in re.split(r"(?<=\),) |(?<=[\w\"],) (?=\w+=|\")", text):       # (between places, not inside one)
        if row and len(row) + len(word) > 112:
            rows.append(row)
            row = "    " + word
        else:
            row = f"{row} {word}" if row else word
    return rows + [row]


# --------------------------------------------------------------------------- to and from others

def _unpack(text):
    """made.unpack, for a text from anywhere: it can't grow past what a mesh may be."""
    if not isinstance(text, str) or len(text) > 4_000_000:
        raise ClayError("mesh: that's no mesh")
    try:
        d = zlib.decompressobj()
        raw = d.decompress(base64.b85decode(re.sub(r"\s", "", text)), 40 * MOST_TRIANGLES)
        flags, n, t, *box = struct.unpack_from("<BII6f", raw)
        k = struct.calcsize("<BII6f")
        if flags or d.unconsumed_tail or n > 3 * MOST_TRIANGLES or t > MOST_TRIANGLES or \
                len(raw) != k + 6 * n + 12 * t or not all(math.isfinite(v) for v in box):
            raise ClayError("mesh: that's no mesh")
    except (ValueError, struct.error, zlib.error):
        raise ClayError("mesh: that's no mesh") from None
    p, tris, _, _, _ = made_.unpack(text)
    return _checked(p, tris)


def strip(piece, by="", secret=None):
    """What's sent of a piece: a dict of plain names and numbers, for json. With a secret key (signing.new_key) it says
    whose it is, and shows if it's been changed since."""
    d = {"clay": 1, "name": piece.name, "use": piece.use, "grid": piece.grid, "block": piece.block,
         "colours": [[k, surfaces.INDEX[c[0]], *c[1], c[2] if len(c) > 2 else 0.0] for k, c in piece.colours.items()],
         "parts": [[p.name, [*p.at, *p.turn], [_row(s) for s in p.steps]] for p in piece.parts]}
    if by:
        d["by"] = _person(by)
    if secret is not None:
        d["key"] = signing.public_key(secret).hex()
        d["mark"] = signing.sign(secret, _told(d)).hex()
    return d


def _row(s):
    row = [NAMES.index(s.name), s.colour, *[int(v) if v == int(v) else v for v in s.numbers]]
    return row + [made_.pack(s.points, s.tris)] if s.name == "mesh" else row


def _told(d):
    """What's signed: all of it but the mark, always written the same way."""
    return b"andopy clay 1\n" + json.dumps({k: v for k, v in d.items() if k != "mark"}, sort_keys=True,
                                          separators=(",", ":"), allow_nan=False).encode()


def signed(d):
    """Whose it is: the key (hex) that it's signed with, None if it isn't signed. ClayError if it was changed after."""
    if "mark" not in d and "key" not in d:
        return None
    try:
        key, mark = bytes.fromhex(d["key"]), bytes.fromhex(d["mark"])
        good = signing.verify(key, _told(d), mark)
    except (KeyError, TypeError, ValueError):
        good = False
    if not good:
        raise ClayError("it was changed after it was signed")
    return d["key"].lower()


def rebuild(d):
    """The Piece of a dict from somebody else, or a ClayError that says what's wrong with it. Nothing in it is ever
    run: it's names of steps, that are looked up here, and numbers, each of which is checked."""
    def numbers(v, n, what):
        if not isinstance(v, list) or len(v) != n or not all(type(q) in (int, float) and math.isfinite(q) for q in v):
            raise ClayError(f"{what}: {n} numbers")
        return v
    if not isinstance(d, dict) or d.get("clay") != 1:
        raise ClayError("that's no piece, or one from a newer Andopy")
    extra = set(d) - {"clay", "name", "use", "grid", "block", "colours", "parts", "by", "key", "mark"}
    if extra:
        raise ClayError(f"there's something in it that doesn't belong: {sorted(map(str, extra))[0][:20]}")
    if not isinstance(d.get("name"), str) or not isinstance(d.get("by", ""), str):
        raise ClayError("it has no name")
    if d.get("by"):
        _person(d["by"])
    grid, block = numbers([d.get("grid"), d.get("block")], 2, "grid and block")
    if not isinstance(d.get("colours"), list) or not 1 <= len(d["colours"]) <= MOST_COLOURS:
        raise ClayError(f"1 to {MOST_COLOURS} colours")
    colours = {}
    for row in d["colours"]:
        if not isinstance(row, list) or len(row) != 6 or not isinstance(row[0], str) or row[0] in colours:
            raise ClayError("a colour is a name of its own and five numbers")
        m, r, g, b, glow = numbers(row[1:], 5, "a colour")
        if m not in range(len(surfaces.NAMES)):
            raise ClayError("a colour's of no material")
        colours[row[0]] = surfaces.NAMES[int(m)], (r, g, b), glow
    p = Piece(d["name"], colours, grid, block, d.get("use") if isinstance(d.get("use"), str) else "")
    if len(p.colours) != len(colours):
        raise ClayError("two colours have one name")
    if not isinstance(d.get("parts"), list) or len(d["parts"]) > MOST_PARTS:
        raise ClayError(f"at most {MOST_PARTS} parts")
    triangles = 0
    for row in d["parts"]:
        if not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], str) or not isinstance(row[2], list) \
                or len(row[2]) > MOST_STEPS:
            raise ClayError("a part is a name, six numbers and its steps")
        at = numbers(row[1], 6, row[0][:32])
        part = p.part(row[0], at[:3], at[3:])
        for r in row[2]:
            if not isinstance(r, list) or len(r) < 3 or type(r[0]) is not int or not 0 <= r[0] < len(NAMES) or \
                    type(r[1]) is not int or not -1 <= r[1] < len(colours):
                raise ClayError(f"{part.name}: there's a step that isn't one")
            name, n, points, tris = NAMES[r[0]], r[2:], None, None
            if name == "mesh":
                points, tris = _unpack(n.pop())
                triangles += len(tris)
                if triangles > MOST_TRIANGLES:
                    raise ClayError(f"at most {MOST_TRIANGLES} triangles")
            numbers(n, len(n), name)
            fields, k = {}, 0
            for field, many, *_ in STEPS[name]:
                fields[field] = n[k:] if many < 0 else n[k:k + many]
                k = len(n) if many < 0 else k + many
            if k != len(n):
                raise ClayError(f"{name}: it has {len(n)} numbers")
            s = step(name, r[1], points, tris, **fields)
            if (s.colour < 0) == (name in COLOURED and (name == "mesh" or s.how != "cut")):
                raise ClayError(f"{name}: what colour?")
            part.most_work = MOST_WORK - sum(q.work for q in p.parts[:-1])
            part.do(s)
            part.most_work = None
    return p


_PICTURES = {}


def kit(asset, variant=None, seed=0, colours=12):
    """One of the kits' models (registry's) as a Made, for Piece.add_model: each triangle in the colour that its picture
    has there, of a few colours in all."""
    from . import atlas, registry, texgen
    model = registry.build(asset, variant, seed)
    lay = atlas.layout(model)
    if lay.name not in _PICTURES:
        _PICTURES[lay.name] = np.asarray(texgen.atlas_image("woodland", "blue", 64, layout=lay.name))[..., :3] / 255.0
    image = _PICTURES[lay.name]
    tris = model.world_mesh().tris
    p = np.array([t[:3] for t in tris], float)
    uv = np.array([[lay.to_atlas(t[6], *t[3 + k]) for k in range(3)] for t in tris], float)
    at = np.array([(1 / 3, 1 / 3, 1 / 3), (0.7, 0.15, 0.15), (0.15, 0.7, 0.15), (0.15, 0.15, 0.7)]) @ uv
    size = np.array(image.shape[1::-1])
    i = np.clip((at * size).astype(int), 0, size - 1)
    rgb = image[i[..., 1], i[..., 0]].mean(1)
    lit = np.array([t[6] in lay.unlit for t in tris])
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    looks, own = [], np.zeros(len(p), int)
    for glow in (False, True):
        left = np.flatnonzero(lit == glow)
        within = 0.05
        while len(left):                                 # (the most of it first, with what's like it)
            keys, back = np.unique(np.round(rgb[left] / 0.08).astype(int), axis=0, return_inverse=True)
            c = rgb[left][back.ravel() == np.bincount(back.ravel(), area[left]).argmax()].mean(0)
            near = np.linalg.norm(rgb[left] - c, axis=1) < max(within, 0.08)
            if len(looks) >= colours - 1:
                near[:] = True
            if not near.any():
                near[np.linalg.norm(rgb[left] - c, axis=1).argmin()] = True
            own[left[near]] = len(looks)
            looks.append(("lit", tuple(c), 2.0) if glow else ("paint", tuple(c)))
            left, within = left[~near], within * 1.35
    m = made_.Made(asset.split("/")[-1], {f"c{k}": c for k, c in enumerate(looks)}, smooth=40)
    piece = m.part(asset.split("/")[-1])
    for k in range(len(looks)):
        if (own == k).any():
            piece._add((p[own == k].reshape(-1, 3), np.arange(3 * int((own == k).sum())).reshape(-1, 3)), f"c{k}",
                       (0, 0, 0), (0, 0, 0))
    return m
