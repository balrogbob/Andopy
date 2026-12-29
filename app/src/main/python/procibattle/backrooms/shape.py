"""Building what a place is made of, for a renderer with one picture a material (backrooms.surfaces): corners with a
place, a normal, a place on the picture, a tint and how they shine by themselves.

    s = Shape(level.index)                              # {a material's name: its picture's number}
    s.quad((0, 0, 0), (1, 0, 0), (0, 2, 0), "brick")     # from a corner along two sides; it faces u x v
    s.box((0, 1, 0), (0.4, 0.4, 0.4), "metal", tint=(0.8, 0.2, 0.1))
    s.tube((0, 1, 0), (4, 1, 0), 0.1, "rust")
    a = s.arrays()                                      # pos, nor, uv, col, mat (float32), idx (uint32)

Pictures are laid on in metres (surfaces.SIZE says how many each covers), or once over all of a quad with fit=True. col
is the tint and how much it shines by itself; mat is the picture's number and what sort of corner it is: PLAIN, lit by a
lamp that flickers (FLICKER), or a HALO's, which a renderer turns to face the player (its normal is then right, up, and
how big), or SKY, seen through. In a thing with parts that move, the sort is which part it's of.
"""
import math

import numpy as np

from .surfaces import SIZE

PLAIN, FLICKER, HALO, HALO_FLICKER, SKY = 0.0, 1.0, 2.0, 3.0, 4.0


def turn(yaw=0.0, pitch=0.0, roll=0.0):
    """A 3x3 matrix: radians about Z, then X, then Y."""
    cy, sy, cp, sp, cr, sr = (f(a) for a in (yaw, pitch, roll) for f in (math.cos, math.sin))
    return np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]]) @ \
        np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])


def place(at=(0.0, 0.0, 0.0), yaw=0.0, pitch=0.0, roll=0.0):
    """A 4x4 matrix: turned (radians), then moved."""
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = turn(yaw, pitch, roll), at
    return m


def facing(at, nx, nz):
    """A matrix for a thing that stands at `at` with its front (+Z) towards (nx, nz)."""
    return place(at, math.atan2(nx, nz))


def _unit(v):
    return v / max(1e-12, float(np.linalg.norm(v)))


def _grid(rows, sides):
    """Triangles of a sheet of rows by sides."""
    i = (np.arange(rows)[:, None] * (sides + 1) + np.arange(sides)).ravel()
    return np.concatenate([np.stack([i, i + 1, i + sides + 2], 1), np.stack([i, i + sides + 2, i + sides + 1], 1)])


class Shape:
    """See the module's doc."""

    def __init__(self, index):
        self.index, self.parts, self.n = index, [], 0
        self.sort = PLAIN                               # what the corners put in from now on are

    def __len__(self):
        """How many triangles."""
        return sum(len(p[5]) for p in self.parts)

    def add(self, pos, nor, uv, look, idx, tint=(1.0, 1.0, 1.0), glow=0.0):
        """Corners (n, 3), their normals, their places on the picture (n, 2: 1 is all of it), and triangles."""
        pos = np.asarray(pos, np.float32).reshape(-1, 3)
        n = len(pos)
        col, mat = np.empty((n, 4), np.float32), np.empty((n, 2), np.float32)
        col[:, :3], col[:, 3] = tint, glow
        mat[:, 0], mat[:, 1] = self.index[look], self.sort
        self.parts.append((pos, np.broadcast_to(np.asarray(nor, np.float32), (n, 3)),
                           np.asarray(uv, np.float32).reshape(-1, 2), col, mat,
                           np.asarray(idx, np.int64).reshape(-1, 3) + self.n))
        self.n += n
        return self

    def quad(self, at, u, v, look, tint=(1.0, 1.0, 1.0), glow=0.0, start=(0.0, 0.0), fit=False, flip=False):
        """at: a corner; u, v: its sides. start: where on the material (metres) that corner is. fit: the picture once
        over all of it (flip: the other way round, left to right)."""
        at, u, v = (np.asarray(q, float) for q in (at, u, v))
        if fit:
            a, b = 0.004, 0.996
            uv = [(b, a), (a, a), (a, b), (b, b)] if flip else [(a, a), (b, a), (b, b), (a, b)]
        else:
            w, h = SIZE[look]
            x0, y0 = start
            x1, y1 = x0 + float(np.linalg.norm(u)), y0 + float(np.linalg.norm(v))
            uv = [(x0 / w, y0 / h), (x1 / w, y0 / h), (x1 / w, y1 / h), (x0 / w, y1 / h)]
        return self.add([at, at + u, at + u + v, at + v], _unit(np.cross(u, v)), uv, look, [(0, 1, 2), (0, 2, 3)],
                        tint, glow)

    def box(self, middle, size, look, tint=(1.0, 1.0, 1.0), glow=0.0, matrix=None, faces="lrdubf", fit=False):
        """faces: which of its left (-x), right, down, up, back (-z) and front."""
        c, half = np.asarray(middle, float), np.asarray(size, float) / 2
        X, Y, Z = np.diag(half * 2)
        for name, sign, u, v in (("l", (-1, -1, -1), Z, Y), ("r", (1, -1, 1), -Z, Y), ("d", (-1, -1, -1), X, Z),
                                 ("u", (-1, 1, 1), X, -Z), ("b", (1, -1, -1), -X, Y), ("f", (-1, -1, 1), X, Y)):
            if name in faces:
                at = c + np.array(sign) * half
                if matrix is not None:
                    m = np.asarray(matrix)
                    at, u, v = m[:3, :3] @ at + m[:3, 3], m[:3, :3] @ u, m[:3, :3] @ v
                self.quad(at, u, v, look, tint, glow, fit=fit)
        return self

    def lathe(self, profile, look, sides=12, matrix=None, tint=(1.0, 1.0, 1.0), glow=0.0):
        """A profile of (radius, height), from the bottom up, turned round Y, its corners sharp."""
        p = np.asarray(profile, float)
        w, h = SIZE[look]
        a = np.linspace(0, 2 * math.pi, sides + 1)
        ring = np.stack([np.sin(a), 0 * a, np.cos(a)], -1)
        m = np.eye(4) if matrix is None else np.asarray(matrix, float)
        far = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
        round_ = max(1e-6, float(p[:, 0].max())) * a
        for k in range(len(p) - 1):
            (r0, y0), (r1, y1) = p[k], p[k + 1]
            if math.hypot(r1 - r0, y1 - y0) < 1e-9:
                continue
            q = np.concatenate([ring * r0 + (0, y0, 0), ring * r1 + (0, y1, 0)])
            n = np.concatenate([ring * (y1 - y0) + (0, r0 - r1, 0)] * 2)
            n = n / np.maximum(1e-9, np.linalg.norm(n, axis=1, keepdims=True))
            uv = np.stack([np.tile(round_, 2) / w, np.repeat(far[k:k + 2], sides + 1) / h], -1)
            self.add(q @ m[:3, :3].T + m[:3, 3], n @ m[:3, :3].T, uv, look, _grid(1, sides), tint, glow)
        return self

    def ball(self, middle, r, look, tint=(1.0, 1.0, 1.0), glow=0.0, squash=(1.0, 1.0, 1.0), rows=8, sides=12,
             matrix=None, fit=False):
        t, a = np.linspace(math.pi, 0, rows + 1), np.linspace(0, 2 * math.pi, sides + 1)
        n = np.stack([np.sin(t)[:, None] * np.sin(a), np.cos(t)[:, None] * np.ones_like(a),
                      np.sin(t)[:, None] * np.cos(a)], -1).reshape(-1, 3)
        q = n * r * np.asarray(squash) + np.asarray(middle, float)
        n = n / np.asarray(squash)
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        w, h = (2 * math.pi * r, math.pi * r) if fit else SIZE[look]
        uv = np.stack([np.tile(a, rows + 1) * r / w, np.repeat(math.pi - t, sides + 1) * r / h], -1)
        if matrix is not None:
            m = np.asarray(matrix, float)
            q, n = q @ m[:3, :3].T + m[:3, 3], n @ m[:3, :3].T
        return self.add(q, n, uv, look, _grid(rows, sides), tint, glow)

    def tube(self, a, b, r, look, sides=10, tint=(1.0, 1.0, 1.0), caps=False, r2=None, glow=0.0):
        """A pipe from a to b (r2: how thick it is there)."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        way = b - a
        long = float(np.linalg.norm(way))
        if long < 1e-6:
            return self
        y = way / long
        x = _unit(np.cross(y, (0.0, 1.0, 0.0) if abs(y[1]) < 0.9 else (1.0, 0.0, 0.0)))
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, np.cross(x, y), a
        p = [(r, 0.0), (r if r2 is None else r2, long)]
        return self.lathe([(0.0, 0.0), *p, (0.0, long)] if caps else p, look, sides, m, tint, glow)

    def pipe(self, points, r, look, sides=10, tint=(1.0, 1.0, 1.0)):
        """A pipe along points, a ball at each bend."""
        points = [np.asarray(p, float) for p in points]
        for a, b in zip(points, points[1:]):
            self.tube(a, b, r, look, sides, tint)
        for p in points[1:-1]:
            self.ball(p, r, look, tint, rows=6, sides=sides)
        return self

    def halo(self, at, size, tint, strength, sort=HALO):
        """A glow that hangs about a lamp."""
        was, self.sort = self.sort, sort
        c = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)], float)
        self.add(np.repeat([at], 4, 0), np.concatenate([c, np.full((4, 1), size)], 1), c * 0.5 + 0.5, "plain",
                 [(0, 1, 2), (0, 2, 3)], tint, strength)
        self.sort = was
        return self

    def merge(self, other, matrix=None):
        """Puts another shape in, moved by a 4x4 matrix."""
        for pos, nor, uv, col, mat, idx in other.parts:
            if matrix is not None:
                m = np.asarray(matrix, np.float32)
                pos, nor = pos @ m[:3, :3].T + m[:3, 3], nor @ m[:3, :3].T
            self.parts.append((pos, nor, uv, col, mat, idx + self.n))
        self.n += other.n
        return self

    def arrays(self):
        if not self.parts:
            return {"pos": np.zeros((0, 3), "f4"), "nor": np.zeros((0, 3), "f4"), "uv": np.zeros((0, 2), "f4"),
                    "col": np.zeros((0, 4), "f4"), "mat": np.zeros((0, 2), "f4"), "idx": np.zeros((0, 3), "u4")}
        cat = [np.concatenate([p[k] for p in self.parts]) for k in range(6)]
        return {"pos": cat[0].astype("f4"), "nor": cat[1].astype("f4"), "uv": cat[2], "col": cat[3], "mat": cat[4],
                "idx": cat[5].astype("u4")}
