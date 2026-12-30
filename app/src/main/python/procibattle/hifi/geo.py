"""The mesh builder of the high-detail models: solids of many triangles made a batch at a time.

A Solid gathers triangles with, for each corner, its place, normal, texture place (metres), colour (RGB, a tint of the
material's own, and how open to the sky it is, 0 to 1) and material (surfaces.NAMES). Units are metres, +Y up, +Z ahead,
+X right; triangles run anticlockwise seen from outside.

    s = Solid()
    s.box((2, 1, 4), ("paint", (0.8, 0.8, 0.85)), bevel=0.05)
    s.lathe([(0.0, 0), (0.5, 0), (0.5, 2), (0.3, 2.4)], ("metal", (0.5, 0.5, 0.5)))      # (radius, height) round Y
    s.tube([(0, 0, 0), (0, 1, 0), (1, 1.5, 0)], 0.05, ("rubber", (0.1, 0.1, 0.1)))
    s.skin(hull, look, cells...)                                                        # a curved hull in plates
    s.merge(other, place(at=(0, 2, 0), yaw=90))
    s.lay("cup", cup, place(at=(0, 0.75, 0)))    # merged too, but s.loose remembers which corners are its: a game that
                                                 # lets things be picked up can take it out again (rooms.LOOSE)
    a = s.arrays()                               # {"pos", "nor", "uv", "col", "mat", "idx"} for a renderer

A look is (material, colour) or (material, colour, glow): how brightly it shines by itself.
"""
import math

import numpy as np

from .surfaces import INDEX


def place(at=(0.0, 0.0, 0.0), yaw=0.0, pitch=0.0, roll=0.0, size=1.0):
    """A 4x4 matrix: scaled, turned (degrees: roll about Z, then pitch about X, then yaw about Y), then moved."""
    y, p, r = (math.radians(v) for v in (yaw, pitch, roll))
    cy, sy, cp, sp, cr, sr = math.cos(y), math.sin(y), math.cos(p), math.sin(p), math.cos(r), math.sin(r)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    rz = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = ry @ rx @ rz * np.asarray(size, float)
    m[:3, 3] = at
    return m


def pointing(at, way, up=(0.0, 1.0, 0.0), size=1.0):
    """A matrix that puts a thing's +Y along a way (its +Z as near to `up` as can be): for what stands on a surface."""
    y = np.asarray(way, float) / np.linalg.norm(way)
    z = np.asarray(up, float) - y * np.dot(up, y)
    if np.linalg.norm(z) < 1e-6:
        z = np.cross(y, (1.0, 0.0, 0.0)) if abs(y[0]) < 0.9 else np.cross(y, (0.0, 1.0, 0.0))
    z = z / np.linalg.norm(z)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = np.cross(y, z) * size, y * size, z * size, at
    return m


def _unit(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def flat_uv(p, n):
    """Texture places in metres for points p seen along their (flat) normals n: from the side each faces most."""
    a = np.argmax(np.abs(n), -1)
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    return np.stack([np.where(a == 0, z, x), np.where(a == 1, z, y)], -1)


def sides(p, n, idx, *more):
    """A smooth surface's corners told apart by the side its triangles face, so that pictures laid on by flat_uv()
    aren't stretched where one side becomes the next: (places, normals, texture places, triangles, *more)."""
    face = np.abs(n[idx].sum(1)).argmax(1)
    use, back = np.unique(idx + face[:, None] * len(p), return_inverse=True)
    old, side = use % len(p), use // len(p)
    return (p[old], n[old], flat_uv(p[old], np.eye(3)[side]), back.reshape(-1, 3), *(m[old] for m in more))


class Solid:
    """Triangles in the making (see the module doc)."""

    def __init__(self):
        self.parts, self.n = [], 0
        self.loose = []  # what could be picked up: (kind, its first corner, one past its last, its 4x4 matrix)
        self.hung = []  # doors, drawers and levers: (those four, its axis, its ends, whether it slides, what it's for)

    def __len__(self):
        """How many triangles."""
        return sum(len(p[5]) for p in self.parts)

    # ------------------------------------------------------------------ putting in
    def add(self, pos, nor, look, idx, uv=None, open_=1.0, tint=None):
        """Corners (n, 3) with normals, and triangles (m, 3). open_: how open to the sky, one number or n of them.
        tint: colours of their own (n, 3) in place of the look's."""
        pos, nor = np.asarray(pos, float).reshape(-1, 3), np.asarray(nor, float).reshape(-1, 3)
        idx = np.asarray(idx, np.int64).reshape(-1, 3)
        if not len(idx):
            return self
        n = len(pos)
        uv = flat_uv(pos, nor) if uv is None else np.asarray(uv, float).reshape(-1, 2)
        col = np.empty((n, 4))
        col[:, :3] = look[1] if tint is None else tint
        col[:, 3] = open_
        glow = look[2] if len(look) > 2 else 0.0
        mat = np.empty((n, 2))
        mat[:, 0], mat[:, 1] = INDEX[look[0]], glow
        self.parts.append((pos, nor, uv, col, mat, idx + self.n))
        self.n += n
        return self

    def quads(self, q, look, open_=1.0, uv=None):
        """Flat quads (k, 4, 3), each anticlockwise from outside. open_: one number, or (k, 4)."""
        q = np.asarray(q, float).reshape(-1, 4, 3)
        k = len(q)
        n = _unit(np.cross(q[:, 2] - q[:, 0], q[:, 3] - q[:, 1]))
        i = np.arange(k)[:, None] * 4
        idx = np.concatenate([i + [0, 1, 2], i + [0, 2, 3]])
        o = np.broadcast_to(open_, (k, 4)).reshape(-1) if np.ndim(open_) else open_
        return self.add(q, np.repeat(n, 4, 0), look, idx, uv, o)

    def grid(self, p, look, open_=1.0, nor=None, uv=None, flip=False, round_=False):
        """A smooth sheet through points (rows, columns, 3). round_: its columns close on themselves."""
        p = np.asarray(p, float)
        r, c = p.shape[:2]
        if nor is None:
            du, dv = np.gradient(p, axis=0), np.gradient(p, axis=1)
            if round_:
                dv[:, 0] = dv[:, -1] = p[:, 1] - p[:, -2]
            nor = _unit(np.cross(dv, du))
            if flip:
                nor = -nor
        else:  # wound to go with the normals it was given
            q = np.cross(p[1:, 1:] - p[:-1, :-1], p[1:, :-1] - p[:-1, 1:])
            flip = float((q * np.asarray(nor)[:-1, :-1]).sum()) < 0
        if uv is None:
            du = np.cumsum(np.r_[0.0, np.linalg.norm(np.diff(p, axis=0), axis=2).mean(1)])
            dv = np.cumsum(np.r_[0.0, np.linalg.norm(np.diff(p, axis=1), axis=2).max(0)])
            uv = np.stack(np.meshgrid(dv, du), -1)
        k = np.arange(r * c).reshape(r, c)
        a, b, d, e = (x.ravel() for x in (k[:-1, :-1], k[:-1, 1:], k[1:, 1:], k[1:, :-1]))
        idx = np.concatenate([np.stack([a, b, d], 1), np.stack([a, d, e], 1)])
        return self.add(p, nor, look, idx[:, ::-1] if flip else idx, uv, open_)

    def plates(self, base, up, high, look, bevel=0.02, inset=0.0, open_=1.0, low=0.45, tint=None):
        """Bevelled slabs standing on quads. base: (k, 4, 3), anticlockwise from above; up: (k, 3); high: one number or
        k; bevel: how wide the slanted edge is; inset: how much smaller the slab is than its quad."""
        base, up = np.asarray(base, float).reshape(-1, 4, 3), np.asarray(up, float).reshape(-1, 1, 3)
        k = len(base)
        high = np.broadcast_to(np.asarray(high, float), (k, )).reshape(-1, 1, 1)
        mid = base.mean(1, keepdims=True)
        out = base - mid
        far = np.linalg.norm(out, axis=2, keepdims=True)

        def shrunk(by):
            return mid + out * np.maximum(0.0, 1.0 - np.asarray(by) * 1.414 / np.maximum(far, 1e-9))

        bev = np.minimum(np.abs(high[:, :, 0]) * 0.8, bevel)[:, :, None] if np.ndim(bevel) == 0 else bevel
        foot = shrunk(inset)
        side = foot + up * (high - bev)
        top = shrunk(inset + bev) + up * high
        self._tinted(top, look, open_, tint)
        nxt = [1, 2, 3, 0]
        for lo, hi, o in ((side, top, (open_, open_)), (foot, side, (low * open_, open_))):
            q = np.stack([lo, lo[:, nxt], hi[:, nxt], hi], 2).reshape(-1, 4, 3)
            self._tinted(q, look, np.tile([o[0], o[0], o[1], o[1]], (len(q), 1)),
                         None if tint is None else np.repeat(tint, 4, 0))
        return self

    def _tinted(self, q, look, open_, tint):
        if tint is None:
            return self.quads(q, look, open_)
        k, before = len(q), len(self.parts)
        self.quads(q, look, open_)
        if len(self.parts) > before:
            self.parts[-1][3][:, :3] = np.repeat(np.asarray(tint, float).reshape(k, 3), 4, 0)
        return self

    # ------------------------------------------------------------------ shapes
    def box(self, size, look, bevel=0.0, at=(0.0, 0.0, 0.0), top=(1.0, 1.0), shift=(0.0, 0.0), matrix=None):
        """A box about `at`, its edges bevelled. top: how big its top is to its bottom (x, z); shift: how far that's
        moved (x, z)."""
        return self.boxes([at], [size], look, bevel, top, shift, matrix)

    def boxes(self, at, size, look, bevel=0.0, top=(1.0, 1.0), shift=(0.0, 0.0), matrix=None, tint=None, open_=1.0,
              low=None, frames=None):
        """Many boxes: middles (k, 3), sizes (k, 3). low: how open their feet are to the sky; frames: each turned its
        own way, (k, 3, 3) of the ways its x, y and z go (columns)."""
        at, size = np.asarray(at, float).reshape(-1, 3), np.asarray(size, float).reshape(-1, 3)
        if not len(at):
            return self
        if frames is not None:
            middle, at = at, np.zeros(at.shape)
        k, h = len(at), np.asarray(size, float).reshape(-1, 3) / 2
        b = np.minimum(np.broadcast_to(np.asarray(bevel, float), (k, )), h.min(1) * 0.9)
        corners = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
        t = np.where(corners[:, 1:2] > 0, np.array([[top[0], 1.0, top[1]]]), 1.0)
        moved = np.where(corners[:, 1:2] > 0, np.array([[shift[0], 0.0, shift[1]]]), 0.0)

        def corner(inward):
            """The eight corners, drawn in along the axes named."""
            c = corners[None] * h[:, None]
            c = c - corners[None] * b[:, None, None] * inward
            return at[:, None] + c * t + moved

        faces = {0: ((4, 6, 7, 5), (1, 3, 2, 0)), 1: ((2, 3, 7, 6), (0, 4, 5, 1)), 2: ((5, 7, 3, 1), (0, 2, 6, 4))}
        out = []
        P = [corner(1.0 - np.eye(3)[a]) for a in range(3)]  # each face's own corners
        for a in range(3):
            for f in faces[a]:
                out.append(P[a][:, f])
        if (b > 0).any():
            for i in range(8):  # edges: between corners that differ along one axis
                for a in range(3):
                    j = i | (4 >> a)
                    if j == i:
                        continue
                    u, v = [w for w in range(3) if w != a]
                    q = np.stack([P[u][:, i], P[u][:, j], P[v][:, j], P[v][:, i]], 1)
                    out.append(self._outward(q, corners[i] + corners[j]))
            tri = []
            for i in range(8):
                q = np.stack([P[0][:, i], P[1][:, i], P[2][:, i], P[2][:, i]], 1)
                tri.append(self._outward(q, corners[i], tri=True))
            out += tri
        q = np.concatenate(out)
        o = open_
        if low is not None:
            y = np.tile(((at[:, 1] - h[:, 1])[:, None]), (len(out), 4))
            high = np.tile((2 * h[:, 1])[:, None], (len(out), 4))
            o = open_ * (low + (1 - low) * np.clip((q[..., 1] - y) / np.maximum(high, 1e-9), 0, 1))
        if frames is not None:
            q = np.einsum("kij,kcj->kci", np.tile(np.asarray(frames, float), (len(out), 1, 1)), q)
            q = q + np.tile(middle, (len(out), 1))[:, None]
        if matrix is not None:
            q = q @ matrix[:3, :3].T + matrix[:3, 3]
        if tint is not None:
            tint = np.tile(np.asarray(tint, float).reshape(-1, 3), (len(out), 1))
        return self._tinted(q, look, o, tint)

    @staticmethod
    def _outward(q, way, tri=False):
        n = np.cross(q[0, 1] - q[0, 0], q[0, 2] - q[0, 0])
        if not np.any(n):
            n = np.cross(q[0, 2] - q[0, 0], q[0, 3] - q[0, 1])
        if np.dot(n, way) >= 0:
            return q
        return q[:, [0, 2, 1, 1]] if tri else q[:, ::-1]

    def lathe(self, profile, look, sides=24, matrix=None, crease=30.0, arc=(0.0, 360.0), squash=(1.0, 1.0)):
        """A profile of (radius, height) points turned round Y, from the bottom up on the outside. Corners sharper than
        `crease` degrees stay sharp."""
        pts = np.asarray(profile, float)
        seg = np.diff(pts, axis=0)
        keep = np.linalg.norm(seg, axis=1) > 1e-9
        pts = np.concatenate([pts[:1], pts[1:][keep]])
        seg = _unit(np.diff(pts, axis=0))
        nor = np.stack([seg[:, 1], -seg[:, 0]], 1)
        runs, start = [], 0
        for i in range(1, len(seg) + 1):
            if i == len(seg) or np.dot(nor[i], nor[i - 1]) < math.cos(math.radians(crease)):
                runs.append((start, i))
                start = i
        a = np.radians(np.linspace(arc[0], arc[1], sides + 1))
        c, s = np.sin(a) * squash[0], np.cos(a) * squash[1]
        for i, j in runs:
            p, n = pts[i:j + 1], nor[i:j]
            m = np.concatenate([n[:1], _unit(n[1:] + n[:-1]), n[-1:]])
            P = np.stack([p[:, :1] * c, np.repeat(p[:, 1:], sides + 1, 1), p[:, :1] * s], -1)
            N = np.stack([m[:, :1] * c, np.repeat(m[:, 1:], sides + 1, 1), m[:, :1] * s], -1)
            r = max(1e-3, float(p[:, 0].max()))
            along = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
            uv = np.stack(np.meshgrid(a * r, along), -1)
            if matrix is not None:
                P, N = P @ matrix[:3, :3].T + matrix[:3, 3], _unit(N @ matrix[:3, :3].T)
            self.grid(P, look, nor=N, uv=uv)
        return self

    def tube(self, path, radius, look, sides=8, closed=False, smooth=True):
        """A pipe along points; radius: one number or one a point."""
        p = np.asarray(path, float)
        if closed:
            p = np.concatenate([p, p[:1]])
        n = len(p)
        way = _unit(np.gradient(p, axis=0) if n > 2 else np.repeat(p[1:] - p[:-1], 2, 0))
        side = np.cross(way[0], (0.0, 1.0, 0.0))
        if np.linalg.norm(side) < 1e-3:
            side = np.array([1.0, 0.0, 0.0])
        a = np.linspace(0, 2 * math.pi, sides + 1)
        r = np.broadcast_to(np.asarray(radius, float), (n, ))
        rings, nors = [], []
        for i in range(n):
            side = side - way[i] * np.dot(side, way[i])
            side = side / max(np.linalg.norm(side), 1e-9)
            up = np.cross(side, way[i])
            ring = np.cos(a)[:, None] * side + np.sin(a)[:, None] * up
            rings.append(p[i] + ring * r[i])
            nors.append(ring)
        self.grid(np.array(rings), look, nor=np.array(nors), flip=True)
        return self

    def ball(self, radius, look, at=(0.0, 0.0, 0.0), rows=12, sides=20, squash=(1.0, 1.0, 1.0), top=0.0, bottom=180.0,
             matrix=None):
        """An ellipsoid, or the part of it between two angles from its top (degrees). matrix: 4x4, for it all."""
        t = np.radians(np.linspace(bottom, top, rows + 1))
        a = np.linspace(0, 2 * math.pi, sides + 1)
        n = np.stack([
            np.sin(t)[:, None] * np.sin(a),
            np.repeat(np.cos(t)[:, None], sides + 1, 1),
            np.sin(t)[:, None] * np.cos(a)
        ], -1)
        q = np.asarray(squash, float)
        pos, nor = n * q * radius + np.asarray(at, float), _unit(n / q)
        if matrix is not None:
            pos, nor = pos @ matrix[:3, :3].T + matrix[:3, 3], nor @ matrix[:3, :3].T
        return self.grid(pos, look, nor=nor)

    def disc(self, radius, look, at=(0.0, 0.0, 0.0), way=(0.0, 1.0, 0.0), sides=24, hole=0.0, open_=1.0):
        m = pointing(at, way)
        a = np.linspace(0, 2 * math.pi, sides + 1)
        ring = np.stack([np.sin(a), 0 * a, np.cos(a)], -1)
        P = np.stack([ring * radius, ring * hole]) @ m[:3, :3].T + m[:3, 3]
        return self.grid(P, look, nor=np.broadcast_to(m[:3, 1], P.shape), open_=open_,
                         uv=np.stack([ring[:, [0, 2]] * radius, ring[:, [0, 2]] * hole]))

    # ------------------------------------------------------------------ all together
    def merge(self, other, matrix=None):
        """Puts another solid in, moved by a 4x4 matrix."""
        turn = back = None
        if matrix is not None:
            turn, back = np.asarray(matrix)[:3, :3], np.linalg.inv(np.asarray(matrix)[:3, :3]).T
        flip = matrix is not None and np.linalg.det(turn) < 0
        start = self.n
        for pos, nor, uv, col, mat, idx in other.parts:
            if matrix is not None:
                pos, nor = pos @ turn.T + matrix[:3, 3], _unit(nor @ back.T)
            self.parts.append((pos, nor, uv, col, mat, (idx[:, ::-1] if flip else idx) + start))
        if not flip:  # (what's been mirrored can't be put back as it was)
            m = np.eye(4) if matrix is None else np.asarray(matrix, float)
            self.loose += [(kind, a + start, b + start, m @ at) for kind, a, b, at in other.loose]
            self.hung += [(kind, a + start, b + start, m @ at, *how) for kind, a, b, at, *how in other.hung]
        self.n += other.n
        return self

    def lay(self, kind, other, matrix=None):
        """merge(), of something that isn't fixed there: `loose` remembers it."""
        self.loose.append((kind, self.n, self.n + other.n, np.eye(4) if matrix is None else np.asarray(matrix, float)))
        return self.merge(other, matrix)

    def hang(self, kind, other, matrix, axis=(0, 1, 0), ends=(0.0, 1.8), slide=False, what=""):
        """merge(), of something that moves where it is: `hung` remembers it. kind: "door", "drawer" or "lever"; axis:
        what it turns on, or slides along, in its own axes; ends: radians or metres from how it's put in."""
        self.hung.append((kind, self.n, self.n + other.n, np.asarray(matrix, float), tuple(axis), tuple(ends), slide,
                          what))
        return self.merge(other, matrix)

    def mirrored(self):
        """The other side: the same with left and right changed over."""
        return Solid().merge(self, np.diag([-1.0, 1.0, 1.0, 1.0]))

    def both(self, other):
        """Puts another solid in, and its mirror image."""
        return self.merge(other).merge(other, np.diag([-1.0, 1.0, 1.0, 1.0]))

    def bounds(self):
        if not self.parts:
            return np.zeros(3), np.zeros(3)
        return np.min([p[0].min(0) for p in self.parts], 0), np.max([p[0].max(0) for p in self.parts], 0)

    def arrays(self):
        """For a renderer: pos, nor, uv (float32), col (float32: RGB, open), mat (float32: material, glow), idx."""
        if not self.parts:
            z = np.zeros
            return {
                "pos": z((0, 3), "f4"), "nor": z((0, 3), "f4"), "uv": z((0, 2), "f4"), "col": z((0, 4), "f4"), "mat": z(
                    (0, 2), "f4"), "idx": z((0, 3), "u4")
            }
        out = {
            k: np.concatenate([p[i] for p in self.parts]).astype(np.float32)
            for i, k in enumerate(("pos", "nor", "uv", "col", "mat"))
        }
        out["idx"] = np.concatenate([p[5] for p in self.parts]).astype(np.uint32)
        return out


# --------------------------------------------------------------------------- curved hulls


class Loft:
    """A hull through cross-sections. stations: rows of (z, half width, top, bottom, middle y, squareness above,
    squareness below, middle x), the last three if wanted: top and bottom are heights over and under the middle;
    squareness 2 is an ellipse, 1 a diamond, 6 nearly a box. straight: straight lines between them in place of curves;
    matrix: where the whole of it goes. Its surface is at(u, v): u from the first
    station to the last (by length), v round from the keel (0) over the right side (0.25), the top (0.5) and the
    left."""

    def __init__(self, stations, straight=False, matrix=None):
        s = np.array([tuple(r) + (0.0, 2.0, 2.0, 0.0)[len(r) - 4:] for r in stations], float)
        self.matrix = matrix
        if s[0, 0] > s[-1, 0]:
            s = s[::-1]
        self.s, self.straight = s, straight
        self.z0, self.z1 = s[0, 0], s[-1, 0]
        self.length = self.z1 - self.z0
        # v runs evenly along the outline of the widest section
        k = int(np.argmax(s[:, 1] * (s[:, 2] + s[:, 3])))
        t = np.linspace(0, 2 * math.pi, 721)
        x, y = self._round(t, s[k, 1:2], s[k, 2:3], s[k, 3:4], s[k, 5:6], s[k, 6:7])
        far = np.r_[0.0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
        self._v, self._t, self.around = far / far[-1], t, float(far[-1])

    @staticmethod
    def _round(t, w, top, low, n_top, n_low):
        c, s = -np.cos(t), np.sin(t)
        n = np.where(c > 0, n_top, n_low)
        r = (np.abs(s)**n + np.abs(c)**n)**(-1.0 / n)
        return w * r * s, np.where(c > 0, top, low) * r * c

    def station(self, z):
        s = self.s
        if self.straight or len(s) < 3:
            return np.stack([np.interp(z, s[:, 0], s[:, i]) for i in range(1, 8)], -1)
        # monotone cubic: it never bulges past its stations
        h = np.diff(s[:, 0])
        k = np.clip(np.searchsorted(s[:, 0], z, "right") - 1, 0, len(s) - 2)
        out = []
        x = (z - s[k, 0]) / h[k]
        for i in range(1, 8):
            d = np.diff(s[:, i]) / h
            m = np.r_[d[0],
                      np.where(d[1:] * d[:-1] > 0, 2 * d[1:] * d[:-1] /
                               np.where(d[1:] + d[:-1] == 0, 1, d[1:] + d[:-1]), 0.0), d[-1]]
            a, b = s[k, i], s[k + 1, i]
            out.append(a * (1 + 2 * x) * (1 - x)**2 + m[k] * h[k] * x * (1 - x)**2 + b * x * x * (3 - 2 * x) +
                       m[k + 1] * h[k] * x * x * (x - 1))
        return np.stack(out, -1)

    def at(self, u, v):
        """The points of the surface there (..., 3)."""
        u, v = np.broadcast_arrays(np.asarray(u, float), np.asarray(v, float))
        z = self.z0 + np.clip(u, 0, 1) * self.length
        s = self.station(z.ravel()).reshape(z.shape + (7, ))
        t = np.interp(v % 1.0, self._v, self._t)
        x, y = self._round(t, s[..., 0], s[..., 1], s[..., 2], s[..., 4], s[..., 5])
        p = np.stack([x + s[..., 6], y + s[..., 3], z], -1)
        return p if self.matrix is None else p @ self.matrix[:3, :3].T + self.matrix[:3, 3]

    def normal(self, u, v):
        e = 1e-3
        u = np.asarray(u, float)
        du = self.at(np.minimum(u + e, 1), v) - self.at(np.maximum(u - e, 0), v)
        dv = self.at(u, np.asarray(v) + e) - self.at(u, np.asarray(v) - e)
        return _unit(np.cross(
            dv, du)) * (-1.0 if self.matrix is not None and np.linalg.det(self.matrix[:3, :3]) < 0 else 1.0)

    def holds(self, p, slack=0.0):
        """Whether points (..., 3) are inside it (or within slack metres of that, roughly)."""
        p = np.asarray(p, float)
        if self.matrix is not None:
            p = (p - self.matrix[:3, 3]) @ np.linalg.inv(self.matrix[:3, :3]).T
        z = p[..., 2]
        s = self.station(np.clip(z, self.z0, self.z1).ravel()).reshape(z.shape + (7, ))
        y = p[..., 1] - s[..., 3]
        up = y > 0
        n = np.where(up, s[..., 4], s[..., 5])
        a = np.abs(p[..., 0] - s[..., 6]) / (s[..., 0] + slack + 1e-9)
        b = np.abs(y) / (np.where(up, s[..., 1], s[..., 2]) + slack + 1e-9)
        return (np.minimum(a, 9)**n + np.minimum(b, 9)**n <= 1.0) & (z > self.z0 - slack) & (z < self.z1 + slack)

    def spot(self, z, v):
        """(place, normal) at a distance along and a way round."""
        u = (z - self.z0) / self.length
        return self.at(u, v), self.normal(u, v)


def split(u0, u1, v0, v1, wide, tall, rng, stop=0.25):
    """Cuts a rectangle into smaller ones, about `wide` by `tall` at the most, unevenly as plates are."""
    out, todo = [], [(u0, u1, v0, v1)]
    while todo:
        a, b, c, d = todo.pop()
        x, y = (b - a) / wide, (d - c) / tall
        if max(x, y) <= 1.0 or (max(x, y) < 1.8 and rng.random() < stop):
            out.append((a, b, c, d))
            continue
        k = rng.choice((0.5, 0.5, 0.38, 0.62, 0.33))
        if x > y:
            m = a + (b - a) * k
            todo += [(a, m, c, d), (m, b, c, d)]
        else:
            m = c + (d - c) * k
            todo += [(a, b, c, m), (a, b, m, d)]
    return out


def skin(solid, loft, looks, cell=1.0, high=0.03, gap=0.012, bevel=0.012, rng=None, under=None, ranges=None,
         mirror=True, detail=1.0, pick=None, curve=0.35, vary=0.09):
    """A hull covered in plates. looks: [(share, look), ...] the plates are drawn from; cell: how big they are (metres);
    high: how far they stand out at the most; under: the look of what shows between them; ranges: only these parts,
    [(u0, u1, v0, v1)] with v from 0 (the keel) to 0.5 (the top) of the right side; mirror: the left side the same;
    pick(u, v, normal, share) may choose a plate's look (None leaves it);
    vary: how unlike each other their shades are. Returns the plates, [(u0, u1, v0, v1, place,
    normal, height, look)], for putting things on them."""
    rng = rng or np.random.default_rng(0)
    side, plates = Solid(), []
    L, A = max(loft.length, 1e-6), loft.around
    share = np.cumsum([s for s, _ in looks])
    under = under or ("composite", (0.06, 0.065, 0.075))
    for u0, u1, v0, v1 in ranges or [(0.0, 1.0, 0.0, 0.5)]:
        nu = max(4, int(math.ceil((u1 - u0) * L / (cell * (0.7 if detail > 0.5 else 1.4)))))
        nv = max(4, int(math.ceil((v1 - v0) * A / (cell * 0.5))) if detail > 0.5 else 8)
        U, V = np.meshgrid(np.linspace(u0, u1, min(nu, 160) + 1), np.linspace(v0, v1, min(nv, 48) + 1), indexing="ij")
        N, sink = loft.normal(U, V), min(high * 0.6, cell * 0.03) + cell * 0.02 if detail > 0.3 else 0.0
        side.grid(loft.at(U, V) - N * sink, under if detail > 0.3 else looks[0][1], nor=N, open_=0.5 if sink else 1.0)
        if detail <= 0.3:
            continue
        for a, b, c, d in split(u0, u1, v0, v1, cell * 1.6 / L, cell / A, rng):
            r = rng.random() * share[-1]
            look = looks[int(np.searchsorted(share, r))][1]
            um, vm = (a + b) / 2, (c + d) / 2
            n = loft.normal(um, vm)
            if pick is not None:
                look = pick(um, vm, n, r) or look
            k = 1.0 + vary * (2.0 * rng.random() - 1.0)
            look = (look[0], tuple(min(1.0, c * k) for c in look[1])) + tuple(look[2:])
            h = high * (0.35 + 0.65 * rng.random())
            size_u, size_v = (b - a) * L, (d - c) * A
            du, dv = min(gap / L, (b - a) * 0.2), min(gap / A, (d - c) * 0.2)
            ku = max(1 if loft.straight else 2, min(6, int(round(size_u / cell / curve * 0.4))))
            kv = max(1, min(8, int(round(size_v / cell / curve * 1.0))))
            _plate(side, loft, (a + du, b - du, c + dv, d - dv), h, min(bevel, h), look, ku, kv)
            plates.append((a, b, c, d, loft.at(um, vm) + n * h, n, h, look))
    solid.merge(side)
    if mirror:
        solid.merge(side, np.diag([-1.0, 1.0, 1.0, 1.0]))
    return plates


def _plate(s, loft, box, h, bevel, look, ku, kv):
    a, b, c, d = box
    eu, ev = bevel / loft.length, bevel / loft.around
    U, V = np.meshgrid(np.linspace(a + eu, b - eu, ku + 1), np.linspace(c + ev, d - ev, kv + 1), indexing="ij")
    N = loft.normal(U, V)
    P = loft.at(U, V) + N * h
    s.grid(P, look, nor=N, uv=np.stack([U * loft.length, V * loft.around], -1))

    def rim(M):  # the slanted edge, down to the hull
        return np.concatenate([M[:-1, 0], M[-1, :-1], M[:0:-1, -1], M[0, :0:-1]])

    u, v, top = rim(U), rim(V), rim(P)
    mu, mv = (a + b) / 2, (c + d) / 2
    foot = loft.at(u + np.sign(u - mu) * eu, v + np.sign(v - mv) * ev)
    j = np.roll(np.arange(len(u)), -1)
    s.quads(np.stack([foot, foot[j], top[j], top], 1), look, open_=np.tile([0.55, 0.55, 1.0, 1.0], (len(u), 1)))
