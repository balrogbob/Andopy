"""What the fun hall's games (midway.py) are played with: models on the GPU, their signs, and bits of art for them."""
import math

import numpy as np

from andopy_gui import scene
from andopy_gui.gl import gles
from andopy_gui.maker import hifi_view
from procibattle.hifi.geo import Solid, place

NEON = ((1.00, 0.16, 0.55), (0.10, 0.75, 1.00), (1.00, 0.72, 0.10), (0.35, 1.00, 0.35), (0.66, 0.32, 1.00))
TOY = 0.052                                              # a toy's radius, as it falls and rolls
STEEL, DARK = ("metal", (0.62, 0.63, 0.66)), ("composite", (0.04, 0.04, 0.05))
CREAM, INK = (0.90, 0.86, 0.76), (0.02, 0.02, 0.03)


def _thing(s):
    t = hifi_view.Thing(s.arrays())
    t.of = s.arrays()
    return t


class Bunch(hifi_view.Thing):
    """Many things that move, drawn as one: a draw for each of a hundred coins costs far more than moving their corners.

        bunch.put([(Thing, matrix)])          # where they are now; only what's moved is worked out again
        bunch.at                              # where the bunch itself is, for what draws it
    """
    skin = False

    def __init__(self):
        self.what, self.vao, self.buffers, self.at = (), None, [], np.eye(4)
        self.solid = self.clear = self.triangles = 0
        self.middle, self.radius = np.zeros(3), 0.0

    def put(self, rows):
        what = tuple(id(t) for t, _ in rows)
        if what != self.what:
            self._made_of([t for t, _ in rows])
            self.what = what
        if not rows:
            return
        m = np.array([q for _, q in rows], np.float64)
        fresh = np.arange(len(rows)) if self.were is None else np.flatnonzero((m != self.were).any((1, 2)))
        if not len(fresh):
            return
        whole = self.were is None
        if whole:
            self.base = m[:, :3, 3].mean(0)
            self.at = place(self.base)
        self.were = m
        for i in fresh:
            a, (k, n) = self.parts[i], self.spans[i]
            q = m[i, :3, :3]
            self.pos[k:k + n] = a["pos"] @ q.T + (m[i, :3, 3] - self.base)
            self.nor[k:k + n] = a["nor"] @ np.linalg.inv(q)
        k, n = self.spans[fresh[0]][0], sum(self.spans[fresh[-1]])
        lo, hi = self.pos[k:n].min(0), self.pos[k:n].max(0)
        self.box = (lo, hi) if whole else (np.minimum(lo, self.box[0]), np.maximum(hi, self.box[1]))
        self.middle, self.radius = sum(self.box) / 2, float(np.linalg.norm(self.box[1] - self.box[0])) / 2
        for b, data in zip(self.buffers, (self.pos, self.nor)):
            gles.glBindBuffer(gles.GL_ARRAY_BUFFER, b)
            gles.glBufferSubData(gles.GL_ARRAY_BUFFER, k * 12, data[k:n])

    def _made_of(self, things):
        if self.vao is not None:
            self.delete()
        self.vao = self.were = None
        self.solid = self.clear = self.triangles = 0
        if not things:
            return
        self.parts, self.spans, at, idx = [t.of for t in things], [], 0, []
        for a in self.parts:
            self.spans.append((at, len(a["pos"])))
            idx.append(np.asarray(a["idx"]) + at)
            at += len(a["pos"])
        self.pos, self.nor = np.zeros((at, 3), np.float32), np.zeros((at, 3), np.float32)
        whole = {k: np.concatenate([a[k] for a in self.parts]) for k in ("uv", "col", "mat")}
        hifi_view.Thing.__init__(self, dict(whole, pos=self.pos, nor=self.nor, idx=np.concatenate(idx)))


def net(s, M, at, size, gap):
    """Strings across a flat box: size has a 0 in it."""
    at, size = np.array(at, float), np.array(size, float)
    flat = int(np.argmin(size))
    u, v = [k for k in range(3) if k != flat]
    q = []
    for a, b in ((u, v), (v, u)):
        n = max(1, round(size[a] / gap))
        for i in range(n + 1):
            c, e, w = at.copy(), np.zeros(3), np.zeros(3)
            c[a] += size[a] * (i / n - 0.5)
            e[b], w[a] = size[b] / 2, 0.003
            q.append([(M @ (*p, 1.0))[:3] for p in (c - e - w, c + e - w, c + e + w, c - e + w)])
    s.quads(q, ("cloth", (0.45, 0.45, 0.48)))


def along(v, at):
    """A matrix whose -z goes the way v, at a place."""
    z = -np.asarray(v, float) / max(1e-9, float(np.linalg.norm(v)))
    x = np.cross((0.0, 1.0, 0.0), z)
    x /= max(1e-9, float(np.linalg.norm(x)))
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, np.cross(z, x), z, at
    return m


def upright(at, like):
    """Where a thing is, but as upright as something else."""
    m = np.array(like, float)
    m[:3, 3] = at[:3, 3]
    return m


def star(r, at=(0, 0, 0)):
    """A star's five points, as quads in the xz plane."""
    c, out = np.array(at, float), []
    p = [c + (math.sin(a) * k, 0, -math.cos(a) * k) for a, k in
         ((math.pi * i / 5, r if i % 2 == 0 else r * 0.42) for i in range(10))]
    for i in range(0, 10, 2):
        out.append([c, p[i - 1], p[i], p[(i + 1) % 10]])
    return out


def ball(r, look):
    s = Solid()
    s.ball(r, look, (0, 0, 0), 14, 22)
    for k in (0, 90):
        s.tube([(r * 0.995 * math.cos(a) * math.cos(math.radians(k)), r * 0.995 * math.sin(a),
                 r * 0.995 * math.cos(a) * math.sin(math.radians(k)))
                for a in np.linspace(0, 2 * math.pi, 25)], r * 0.02, ("composite", (0.75, 0.60, 0.30)), 4)
    return _thing(s)


def basketball(r):
    s = Solid()
    s.ball(r, ("rubber", (0.78, 0.26, 0.05)), (0, 0, 0), 18, 28)
    line = ("rubber", INK)
    t = np.linspace(0, 2 * math.pi, 41)
    s.tube([(r * math.cos(a), r * math.sin(a), 0) for a in t], 0.0022, line, 5)
    s.tube([(r * math.cos(a), 0, r * math.sin(a)) for a in t], 0.0022, line, 5)
    for e in (-1, 1):
        s.tube([(e * r *
                 (0.52 + 0.16 * math.cos(2 * a)), r * math.sin(a) * math.sqrt(1 - (0.52 + 0.16 * math.cos(2 * a))**2),
                 r * math.cos(a) * math.sqrt(1 - (0.52 + 0.16 * math.cos(2 * a))**2)) for a in t], 0.0022, line, 5)
    return _thing(s)


def dart(c):
    """Its point to -z."""
    s = Solid()
    q = place((0, 0, 0), pitch=-90)                      # +y to -z
    s.lathe([(0.0, 0.075), (0.0016, 0.052), (0.0016, 0.040), (0.0055, 0.036), (0.0070, 0.015), (0.0055, -0.012),
             (0.0030, -0.018), (0.0028, -0.045), (0.0, -0.046)], ("metal", (0.72, 0.70, 0.62)), 12, q)
    for k in range(4):
        m = place((0, 0, 0), roll=45 + 90 * k)
        f = [(0, 0.002, 0.030), (0, 0.020, 0.044), (0, 0.020, 0.066), (0, 0.002, 0.070)]
        for g in (f, f[::-1]):
            s.quads([[(m @ (*p, 1.0))[:3] for p in g]], ("composite", tuple(0.8 * q for q in c)))
    return _thing(s)


def wedge(r0, r1, parts):
    """The part of the board that's lit."""
    s, a = Solid(), np.linspace(0, 2 * math.pi / parts, 7)
    for k in (0.0, 1.0):                                 # (a frame of light round it)
        r = r1 if k else r0
        s.tube([(r * math.cos(q), 0.003, r * math.sin(q)) for q in a], 0.005, ("lit", (1.0, 0.85, 0.3), 2.6), 6)
    for q in (a[0], a[-1]):
        s.tube([(r0 * math.cos(q), 0.003, r0 * math.sin(q)), (r1 * math.cos(q), 0.003, r1 * math.sin(q))], 0.005,
               ("lit", (1.0, 0.85, 0.3), 2.6), 6)
    return _thing(s)


# ---------------------------------------------------------------------------------------------- toys, from the deep
def _eyes(s, z, y, apart, r=0.011, tilt=0.0):
    for e in (-1, 1):
        s.ball(r, ("shell", CREAM), (e * apart, y, z), 8, 12)
        s.ball(r * 0.55, ("shell", INK), (e * apart * 1.02, y + tilt, z + r * 0.62), 6, 10)


def _puffer(s):
    s.ball(0.044, ("cloth", (0.95, 0.66, 0.10)), (0, 0, 0), 12, 18)
    s.ball(0.036, ("cloth", CREAM), (0, -0.010, 0.006), 10, 16)
    rng = np.random.default_rng(2)
    for _ in range(16):
        v = rng.normal(size=3)
        v /= np.linalg.norm(v)
        if v[2] < 0.5:
            s.tube([v * 0.040, v * 0.056], 0.0035, ("cloth", (0.95, 0.40, 0.08)), 5)
    _eyes(s, 0.034, 0.014, 0.021)
    s.ball(0.008, ("cloth", (0.95, 0.40, 0.08)), (0, -0.006, 0.043), 6, 10)


def _octopus(s):
    c = ("cloth", (0.62, 0.20, 0.72))
    s.ball(0.040, c, (0, 0.014, 0), 12, 18)
    for i in range(8):
        a = 2 * math.pi * (i + 0.5) / 8
        d = np.array((math.cos(a), 0, math.sin(a)))
        s.tube([d * 0.018 + (0, -0.010, 0), d * 0.036 + (0, -0.030, 0), d * 0.050 + (0, -0.036, 0),
                d * 0.054 + (0, -0.026, 0)], 0.0085, c, 8)
    _eyes(s, 0.033, 0.020, 0.016)


def _turtle(s):
    s.ball(0.044, ("cloth", (0.10, 0.42, 0.22)), (0, 0.0, 0), 12, 18, (1.0, 0.72, 1.1))
    s.ball(0.042, ("cloth", (0.80, 0.72, 0.36)), (0, -0.010, 0), 10, 16, (1.0, 0.62, 1.1))
    skin = ("cloth", (0.36, 0.72, 0.30))
    s.ball(0.019, skin, (0, 0.006, 0.052), 8, 14)
    for x in (-1, 1):
        for z in (-1, 1):
            s.ball(0.014, skin, (x * 0.040, -0.016, z * 0.030), 6, 10, (1.3, 0.6, 1.0))
    _eyes(s, 0.066, 0.012, 0.010, 0.006)


def _jelly(s):
    c = ("cloth", (0.30, 0.72, 0.95))
    s.ball(0.044, c, (0, 0.006, 0), 12, 18, bottom=100)
    s.disc(0.043, ("cloth", (0.85, 0.92, 0.98)), (0, -0.001, 0), (0, -1, 0), 18)
    for i in range(7):
        a = 2 * math.pi * i / 7
        x, z = 0.026 * math.cos(a), 0.026 * math.sin(a)
        s.tube([(x, 0, z), (x * 1.2, -0.018, z * 1.1), (x * 0.9, -0.034, z), (x * 1.2, -0.050, z)], 0.0055,
               ("cloth", NEON[i % 5]), 6)
    _eyes(s, 0.037, 0.018, 0.015, 0.009)


def _starfish(s):
    c = ("cloth", (0.95, 0.36, 0.24))
    s.ball(0.024, c, (0, 0, 0), 8, 14, (1, 1, 0.8))
    for i in range(5):
        a = math.pi / 2 + 2 * math.pi * i / 5
        d = np.array((math.cos(a), math.sin(a), 0))
        s.tube([d * 0.008, d * 0.034], 0.016, c, 10)
        s.ball(0.0155, c, d * 0.038, 8, 12)
    _eyes(s, 0.017, 0.006, 0.010, 0.008)


def _submarine(s):
    c = ("cloth", (0.98, 0.78, 0.12))
    s.ball(0.040, c, (0, -0.004, 0), 12, 18, (0.85, 0.80, 1.25))
    s.tube([(0, 0.02, 0.004), (0, 0.044, 0.004)], 0.013, c, 12)
    s.ball(0.013, c, (0, 0.044, 0.004), 6, 12)
    for x in (-1, 1):
        for z in (-0.018, 0.016):
            s.ball(0.0085, ("cloth", (0.50, 0.85, 0.95)), (x * 0.031, 0.0, z), 6, 12)
    for i in range(3):
        a = 2 * math.pi * i / 3
        s.tube([(0, -0.004, -0.050), (0.018 * math.cos(a), -0.004 + 0.018 * math.sin(a), -0.055)], 0.005,
               ("cloth", (0.85, 0.20, 0.15)), 6)


TOYS = (_puffer, _octopus, _turtle, _jelly, _starfish, _submarine)


def toy(k):
    s = Solid()
    TOYS[k](s)
    return _thing(s)


def claw():
    """(its head, one of its three prongs, a metre of cable, the rail it goes along)."""
    head, prong, cable, rail = Solid(), Solid(), Solid(), Solid()
    head.lathe([(0.0, 0.075), (0.012, 0.075), (0.016, 0.055), (0.034, 0.045), (0.036, 0.008), (0.026, 0.0), (0.0, 0.0)],
               STEEL, 24)
    prong.tube([(0, 0, 0), (0, -0.018, 0.036), (0, -0.050, 0.048), (0, -0.080, 0.036), (0, -0.098, 0.010)], 0.0048,
               STEEL, 8)
    prong.ball(0.0065, ("rubber", (0.8, 0.1, 0.1)), (0, -0.098, 0.010), 6, 10)
    cable.tube([(0, 0.0, 0), (0, 1.0, 0)], 0.0035, DARK, 6)
    rail.box((0.98, 0.022, 0.035), STEEL, 0.004, (0, 0, 0))
    return tuple(map(_thing, (head, prong, cable, rail)))


def lever(c):
    s = Solid()
    s.lathe([(0.030, 0.0), (0.024, 0.012), (0.0, 0.014)], ("rubber", INK), 20)
    s.tube([(0, 0, 0), (0, 0.065, 0)], 0.007, STEEL, 12)
    s.ball(0.020, ("paint", tuple(0.8 * q for q in c)), (0, 0.075, 0), 12, 18)
    return _thing(s)


def button(c, r=0.034, high=0.022):
    s = Solid()
    s.lathe([(0.0, high * 0.55), (r * 0.75, high * 0.5), (r * 0.94, high * 0.36), (r, 0.0), (r, -high)],
            ("lit", c, 1.1), 28)
    return _thing(s)


def reef(s, m, w, h):
    """Painted at the back of the claw's sea: hills of coral, weed, and bubbles."""
    def flat(points, look, z):
        s.quads([[(m @ (x, y, z, 1.0))[:3] for x, y in q] for q in points], look)
    flat([[(-w / 2, 0), (w / 2, 0), (w / 2, h), (-w / 2, h)]], ("paint", (0.01, 0.09, 0.20)), 0.0)
    x = np.linspace(-w / 2, w / 2, 25)
    for k, c in enumerate(((0.02, 0.16, 0.30), (0.03, 0.24, 0.36))):
        y = [h * (0.42 - 0.17 * k) + 0.05 * math.sin(q * (9 + 5 * k) + k * 2) for q in x]
        flat([[(a, 0), (b, 0), (b, q), (a, p)] for a, b, p, q in zip(x, x[1:], y, y[1:])], ("paint", c),
             0.0012 * (k + 1))
    rng = np.random.default_rng(4)
    for i in range(9):
        x0, high, c = rng.uniform(-w / 2 + 0.05, w / 2 - 0.05), rng.uniform(0.25, 0.6), NEON[i % 5]
        t = np.linspace(0, 1, 9)
        p = [(x0 + 0.025 * math.sin(q * 7 + i), high * q) for q in t]
        flat([[(a - 0.012 * (1 - u), b), (a + 0.012 * (1 - u), b), (c1 + 0.012 * (1 - v), d), (c1 - 0.012 * (1 - v), d)]
              for (a, b), (c1, d), u, v in zip(p, p[1:], t, t[1:])], ("paint", tuple(0.45 * q for q in c)), 0.0038)
    for _ in range(22):
        s.disc(rng.uniform(0.006, 0.016), ("lit", (0.4, 0.8, 1.0), 0.6),
               (m @ (rng.uniform(-w / 2 + 0.03, w / 2 - 0.03), rng.uniform(0.4, h - 0.05), 0.005, 1.0))[:3], m[:3,
                                                                                                               2], 14)


def waves(s, m, w, h):
    """Behind the coins: waves, and a sun going down in them."""
    def flat(points, look, z):
        s.quads([[(m @ (x, y, z, 1.0))[:3] for x, y in q] for q in points], look)
    flat([[(-w / 2, 0), (w / 2, 0), (w / 2, h), (-w / 2, h)]], ("paint", (0.42, 0.12, 0.20)), 0.0)
    s.disc(0.15, ("lit", (1.0, 0.62, 0.18), 0.9), (m @ (0, h * 0.55, 0.0015, 1.0))[:3], m[:3, 2], 36)
    x = np.linspace(-w / 2, w / 2, 41)
    for k in range(4):
        top = h * (0.52 - 0.12 * k)
        y = [top + 0.022 * abs(math.sin(q * 14 + k * 0.9)) for q in x]
        c = np.array((0.02, 0.30, 0.42)) * (0.5 + 0.22 * k)
        flat([[(a, 0), (b, 0), (b, q), (a, p)] for a, b, p, q in zip(x, x[1:], y, y[1:])], ("paint", tuple(c)),
             0.003 + 0.0015 * k)


def coin(r, thick):
    s, t, c = Solid(), thick / 2, ("metal", (0.95, 0.68, 0.20))
    s.lathe([(0.0, t * 0.7), (r * 0.80, t * 0.7), (r * 0.84, t), (r * 0.97, t), (r, t * 0.6), (r, -t * 0.6),
             (r * 0.97, -t), (r * 0.84, -t), (r * 0.80, -t * 0.7), (0.0, -t * 0.7)], c, 20)
    for e in (-1, 1):
        q = [[(p[0], e * t * 0.78, p[2]) for p in z] for z in star(r * 0.55)]
        s.quads(q if e > 0 else [z[::-1] for z in q], ("metal", (0.60, 0.36, 0.08)))
    return _thing(s)


def shelf(w, h, d):
    s = Solid()
    s.box((w, h, d), ("metal", (0.55, 0.57, 0.62)), 0.003)
    s.box((w - 0.02, h * 0.35, 0.002), ("lit", NEON[1], 1.4), 0, (0, 0, d / 2 + 0.001))
    return _thing(s)


def chute():
    s = Solid()
    for x in (-1, 1):
        s.box((0.006, 0.12, 0.05), STEEL, 0.002, (x * 0.034, 0.03, 0))
    s.box((0.074, 0.12, 0.005), STEEL, 0.002, (0, 0.03, -0.022))
    s.ball(0.012, ("lit", NEON[2], 2.0), (0, 0.10, 0.0), 8, 12)
    return _thing(s)


def frog(c):
    """A rubber one, sitting: its nose to -z."""
    s = Solid()
    body, pale = ("rubber", tuple(0.12 + 0.7 * q for q in c)), ("rubber", CREAM)
    s.ball(0.030, body, (0, 0.0, 0.004), 10, 16, (1.0, 0.72, 1.15))
    s.ball(0.021, body, (0, 0.012, -0.022), 8, 14, (1.15, 0.80, 0.9))
    s.ball(0.024, pale, (0, -0.007, -0.006), 8, 14, (1.0, 0.7, 1.15))
    for e in (-1, 1):
        s.ball(0.0085, body, (e * 0.013, 0.027, -0.025), 8, 12)
        s.ball(0.0055, ("shell", INK), (e * 0.0155, 0.029, -0.031), 6, 10)
        s.tube([(e * 0.020, -0.004, 0.018), (e * 0.040, 0.008, 0.010), (e * 0.034, -0.019, 0.022),
                (e * 0.044, -0.020, 0.004)], 0.007, body, 8)
        s.tube([(e * 0.016, -0.004, -0.018), (e * 0.027, -0.018, -0.030)], 0.0055, body, 8)
    return _thing(s)


def lily(c, gold=False):
    """A leaf a metre across its half, to be made smaller; as thick as its pad (3 cm)."""
    s = Solid()
    look, rim = ("plant", c) if not gold else ("metal", c), tuple(min(1.0, 1.6 * q) for q in c)
    s.lathe([(0.0, 0.010), (0.86, 0.012), (1.0, 0.020), (1.0, -0.004), (0.9, -0.014), (0.0, -0.014)], look, 40)
    for i in range(9):
        a = 2 * math.pi * i / 9
        s.quads([[(math.cos(a + d) * r, 0.0135, math.sin(a + d) * r)
                  for d, r in ((0.05, 0.2), (0.006, 0.9), (-0.006, 0.9), (-0.05, 0.2))][::-1]], ("plant", rim))
    return _thing(s)


def reeds(s, m, w):
    rng = np.random.default_rng(8)
    for i in range(34):
        x, h, d = rng.uniform(-w / 2, w / 2), rng.uniform(0.35, 1.0), rng.uniform(-0.10, 0.10)
        p = [(m @ (x + d * t * t, h * t, 0.0, 1.0))[:3] for t in np.linspace(0, 1, 5)]
        s.tube(p, 0.008, ("plant", (0.12, rng.uniform(0.34, 0.5), 0.10)), 5)
        if i % 3 == 0:
            s.tube([p[-1] - (0, 0.08, 0), p[-1] + (0, 0.02, 0)], 0.017, ("cloth", (0.30, 0.14, 0.05)), 8)


def catapult():
    """Turns at 0; its cup and its handle to +z."""
    s = Solid()
    s.tube([(-0.075, 0, 0), (0.075, 0, 0)], 0.013, STEEL, 12)
    for x in (-1, 1):
        s.box((0.014, 0.09, 0.05), STEEL, 0.004, (x * 0.07, -0.035, 0))
    s.box((0.036, 0.014, 0.36), ("composite", (0.50, 0.26, 0.09)), 0.004, (0, 0, 0.17))
    s.lathe([(0.0, 0.004), (0.026, 0.008), (0.040, 0.022), (0.043, 0.022), (0.030, 0.0), (0.0, -0.006)],
            ("rubber", (0.75, 0.10, 0.10)), 20, place((0, 0.010, 0.29)))
    s.tube([(0, 0, 0.34), (0, 0, 0.43)], 0.015, ("rubber", INK), 12)
    s.ball(0.020, ("paint", (0.8, 0.1, 0.1)), (0, 0, 0.435), 10, 16)
    return _thing(s)


def wheel(r, n, pays):
    """(its body, the mesh of its face, the picture on that)."""
    from andopy_gui.hub.place import lettered
    s, gold = Solid(), ("metal", (0.72, 0.50, 0.14))
    m = place((0, 0, 0), pitch=90)                       # +y to +z
    s.lathe([(0.0, 0.012), (r - 0.03, 0.012), (r - 0.03, 0.028), (r, 0.030), (r + 0.012, 0.012), (r + 0.012, -0.03),
             (0.0, -0.03)], gold, 64, m)
    s.lathe([(0.0, 0.050), (0.05, 0.045), (0.075, 0.020), (0.075, 0.0)], gold, 28, m)
    for i in range(n):
        a = 2 * math.pi * i / n
        s.tube([(m @ (math.cos(a) * (r - 0.014), 0.028, -math.sin(a) * (r - 0.014), 1.0))[:3],
                (m @ (math.cos(a) * (r - 0.014), 0.062, -math.sin(a) * (r - 0.014), 1.0))[:3]], 0.008, STEEL, 8)
    size = 1024
    y, x = (np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1
    far, a = np.hypot(x, y), np.arctan2(-y, x) % (2 * math.pi)
    part = np.minimum((a / (2 * math.pi / n)).astype(int), n - 1)
    col = np.array([[int(255 * (0.10 + 0.62 * c)) for c in NEON[i % 5]] for i in range(n)])
    col[int(np.argmax(pays))] = 245, 200, 60
    out = col[part].astype(float)
    line = np.abs((a / (2 * math.pi / n) + 0.5) % 1.0 - 0.5) * far * (2 * math.pi / n)
    out[line < 0.006] = 30, 20, 12
    out[(far > 0.40) & (far < 0.412)] = 30, 20, 12
    out[far < 0.40] = out[far < 0.40] * 0.55
    for i, p in enumerate(pays):
        turn = 2 * math.pi * (i + 0.5) / n               # each number upright when it's at the top
        q = lettered(str(p), 190, 120, (255, 255, 255) if p != max(pays) else (60, 20, 10), "rounded", 84)
        u, v = (x * math.sin(turn) + y * math.cos(turn)) * size / 2, (x * math.cos(turn) - y * math.sin(turn) -
                                                                      0.78) * size / 2
        k = (np.abs(u) < 94) & (np.abs(v) < 59)
        got = q[(60 - v[k]).astype(int).clip(0, 119), (95 + u[k]).astype(int).clip(0, 189)].astype(float)
        al = got[:, 3:] / 255.0
        out[k] = out[k] * (1 - al) + got[:, :3] * al
    t = np.linspace(0, 2 * math.pi, 65)
    e = r - 0.03
    mesh = scene.Mesh([(0, 0, 0)] + [(e * math.cos(q), e * math.sin(q), 0) for q in t], None,
                      [(0.5, 0.5)] + [(0.5 + 0.5 * math.cos(q), 0.5 + 0.5 * math.sin(q)) for q in t], None,
                      [k for i in range(64) for k in (0, i + 1, i + 2)])
    return _thing(s), mesh, scene.Texture(out.clip(0, 255).astype(np.uint8), repeat=False)


def lamp(c):
    s = Solid()
    s.lathe([(0.0, 0.014), (0.016, 0.011), (0.024, 0.003), (0.024, 0.0)], ("lit", c, 3.0), 14)
    return _thing(s)


def ribbon():
    """A metre of tickets, hanging from 0 down: a wide strip with holes between them."""
    s = Solid()
    for i in range(10):
        y = -(i + 0.5) / 10
        c = ("cloth", (0.95, 0.52, 0.10) if i % 2 else (0.95, 0.60, 0.16))
        for z, e in ((0.004, 1), (0.003, -1)):
            q = [(-0.026, y - 0.047, z), (0.026, y - 0.047, z), (0.026, y + 0.047, z), (-0.026, y + 0.047, z)]
            s.quads([q if e > 0 else q[::-1]], c)
        s.quads([[(-0.018, y - 0.028, 0.0045), (0.018, y - 0.028, 0.0045), (0.018, y + 0.028, 0.0045),
                  (-0.018, y + 0.028, 0.0045)]], ("cloth", (0.70, 0.16, 0.06)))
    return _thing(s)


def dial():
    s = Solid()
    s.box((0.045, 0.32, 0.02), DARK, 0.006, (0, 0.14, -0.012))
    for i in range(6):
        s.box((0.040, 0.002, 0.002), ("paint", CREAM), 0, (0, 0.28 * i / 5, 0.0))
    return _thing(s)


def meter():
    """How strong: 1 high is as strong as it gets."""
    s = Solid()
    s.box((0.022, 0.28, 0.008), ("lit", (1.0, 0.62, 0.12), 2.6), 0, (0, 0.14, 0.004))
    return _thing(s)


class Signs:
    """Words that shine; those that have been seen are kept."""

    def __init__(self):
        self.kept, self.boards = {}, {}

    def draw(self, glow, m, text, w, h, hue, shade=1.0):
        from andopy_gui.hub.place import lettered, quad
        key = text, round(w / h, 2), hue
        t = self.kept.pop(key, None)
        if t is None:
            high = 72
            c = tuple(int(255 * min(1.0, 0.3 + 0.8 * q)) for q in hue)
            t = scene.Texture(lettered(text, int(high * w / h), high, c, "rounded"), repeat=False)
            while len(self.kept) > 90:                   # (the one that's been out of use longest)
                self.kept.pop(next(iter(self.kept))).delete()
        self.kept[key] = t
        if (w, h) not in self.boards:
            self.boards[w, h] = quad(w, h, -h / 2)
        glow.draw("sign", self.boards[w, h], m, t, clear=True, colour=(shade, shade, shade))
