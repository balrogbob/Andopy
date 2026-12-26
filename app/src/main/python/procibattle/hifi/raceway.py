"""What races in a space game, in high detail, and what it's raced on, for procibattle.raceways.

    s = raceway.ship(3, detail=1.0)             # the race ship, in paint job 3 of 16: .body (a geo.Solid), .lights,
    s = raceway.car(3)                          #   .size, .jets (where its flames are); its nose along +z. The car
    raceway.JOBS[3]                             #   stands on y = 0. A paint job: two colours, a third, and a pattern
    for middle, solid in raceway.parts(course): # the hoops, rocks, road, barriers and stands of a raceways.Course, in
        ...                                     #   pieces round their middles
    points, across = raceway.shell(course)      # the forcefield: (n, m, 3) round it, and (n, m, 2): how far along and
                                                #   round it is, for a picture

Designs and paint jobs are invented; there are no names, numbers or badges on them."""
import math

import numpy as np

from ..noise import rng_for
from .geo import Solid, place
from .traffic import Car
from .wild import _bumps

JOBS = (  # main, second, a line of a third, and how they're laid out
    ((0.62, 0.05, 0.05), (0.75, 0.73, 0.68), (0.95, 0.60, 0.10), "nose"),
    ((0.05, 0.16, 0.48), (0.08, 0.55, 0.62), (0.90, 0.92, 0.95), "bands"),
    ((0.78, 0.50, 0.04), (0.06, 0.06, 0.07), (0.85, 0.85, 0.82), "spine"),
    ((0.05, 0.34, 0.17), (0.72, 0.68, 0.30), (0.95, 0.95, 0.90), "tail"),
    ((0.72, 0.72, 0.70), (0.55, 0.05, 0.22), (0.10, 0.10, 0.12), "bands"),
    ((0.06, 0.06, 0.07), (0.10, 0.62, 0.35), (0.30, 0.95, 0.60), "spine"),
    ((0.36, 0.09, 0.46), (0.80, 0.42, 0.10), (0.95, 0.80, 0.30), "nose"),
    ((0.74, 0.26, 0.04), (0.08, 0.13, 0.30), (0.80, 0.85, 0.92), "tail"),
    ((0.06, 0.42, 0.50), (0.76, 0.74, 0.70), (0.95, 0.35, 0.25), "spine"),
    ((0.58, 0.30, 0.38), (0.24, 0.06, 0.14), (0.95, 0.75, 0.70), "bands"),
    ((0.25, 0.27, 0.30), (0.78, 0.68, 0.08), (0.95, 0.90, 0.40), "nose"),
    ((0.40, 0.55, 0.10), (0.10, 0.16, 0.08), (0.85, 0.95, 0.50), "bands"),
    ((0.10, 0.10, 0.28), (0.62, 0.16, 0.50), (0.60, 0.70, 0.98), "tail"),
    ((0.42, 0.22, 0.10), (0.70, 0.56, 0.38), (0.20, 0.75, 0.75), "spine"),
    ((0.68, 0.76, 0.80), (0.10, 0.36, 0.66), (0.98, 0.55, 0.15), "nose"),
    ((0.50, 0.03, 0.10), (0.05, 0.05, 0.06), (0.85, 0.20, 0.20), "tail"),
)
GLASS = ("paint", (0.02, 0.026, 0.034))
STEEL, DARK = ("metal", (0.42, 0.43, 0.46)), ("composite", (0.06, 0.06, 0.07))
FIELD = {"reef": (0.20, 0.75, 1.0), "flare": (1.0, 0.62, 0.22), "pipe": (0.45, 1.0, 0.62), "circuit": (1.0, 0.9, 0.7)}
CHUNK = 600.0  # metres of a course to a piece


class Racer(Car):
    """What ship() and car() give."""

    def __init__(self, paint, detail, size):
        super().__init__("saloon", 0, detail)
        a, b, c, self.lay = JOBS[int(paint) % len(JOBS)]
        self.kind, self.seed, self.long, self.size, self.jets = "racer", paint, size[0], size, []
        self.coat, self.other, self.line = ("paint", a), ("paint", b), ("paint", c)
        self.look = dict(self.look, main=a, second=b, glow=(0.45, 0.80, 1.0))

    def painted(self, p):
        """The second colour and the line, on a sheet of its hull, nose last."""
        if self.lay == "nose":
            self.patch(p, 0.74, 1.0, 0.25, 0.25, self.other)
            self.patch(p, 0.71, 0.74, 0.25, 0.25, self.line, 0.014)
        elif self.lay == "tail":
            self.patch(p, 0.0, 0.34, 0.25, 0.25, self.other)
            self.patch(p, 0.36, 0.40, 0.25, 0.25, self.line, 0.014)
        elif self.lay == "spine":
            self.patch(p, 0.0, 1.0, 0.25, 0.085, self.other)
            for e in (-1, 1):
                self.patch(p, 0.0, 1.0, 0.25 + e * 0.112, 0.012, self.line, 0.014)
        else:
            for a, b, c in ((0.20, 0.27, self.other), (0.30, 0.34, self.line), (0.62, 0.74, self.other)):
                self.patch(p, a, b, 0.25, 0.25, c)

    def patch(self, p, a, b, mid, half, look, off=0.010):
        """(However short: it's a row or two at the least.)"""
        n, m = p.shape[0], p.shape[1] - 1
        i = min(n - 2, round(a * (n - 1)))
        j, c, k = max(i + 1, round(b * (n - 1))) + 1, round(mid * m), max(1, round(half * m))
        q = p[i:j, c - k:c + k + 1]
        out = q - p[i:j].mean(1, keepdims=True)
        out[:, :, 2] = 0.0
        self.body.grid(q + out / np.maximum(np.linalg.norm(out, axis=2, keepdims=True), 1e-6) * off, look)

    def blade(self, a, b, thick, look):
        """A flat wing: from its root (two points, front and back) to its tip."""
        (a0, a1), (b0, b1) = np.asarray(a, float), np.asarray(b, float)
        up = np.cross(a0 - a1, b0 - a0)
        up = up / np.linalg.norm(up) * thick / 2
        q = []
        for s in (1, -1):
            face = [a0 + s * up, b0 + s * up * 0.4, b1 + s * up * 0.4, a1 + s * up]
            q.append(face if s > 0 else face[::-1])
        for i, j in ((0, 1), (1, 2), (2, 3), (3, 0)):
            q.append([q[0][j], q[0][i], q[1][3 - i], q[1][3 - j]])
        q = np.array(q)
        n = np.cross(q[0][2] - q[0][0], q[0][3] - q[0][1])
        self.body.quads(q if n @ up > 0 else q[:, ::-1], look)


def ship(paint=0, detail=1.0):
    """The race ship: two long engines, and somebody strapped between them."""
    s = Racer(paint, detail, (9.4, 5.2, 1.8))
    b = s.body
    p = s.shell([(-2.6, 0.30, 0.22, 0.22, 0.10), (-2.0, 0.62, 0.44, 0.36, 0.06), (-0.6, 0.66, 0.46, 0.40, 0.0),
                 (1.4, 0.50, 0.32, 0.34, -0.04), (3.6, 0.24, 0.16, 0.20, -0.10), (4.9, 0.05, 0.03, 0.05, -0.14)],
                s.coat, (2.6, 2.4), 40 if s.fine else 14)
    s.painted(p)
    s.shell([(-1.3, 0.20, 0.05, 0.1, 0.40), (-0.7, 0.36, 0.36, 0.1, 0.36), (0.2, 0.36, 0.32, 0.1, 0.32),
             (1.5, 0.16, 0.03, 0.1, 0.24)], GLASS, (2.2, 2.0))
    for e in (-1, 1):
        q = s.shell([(-3.9, 0.30, 0.30, 0.30, -0.10), (-3.2, 0.46, 0.46, 0.46, -0.10), (-0.4, 0.50, 0.50, 0.50, -0.10),
                     (1.6, 0.46, 0.46, 0.46, -0.10), (2.2, 0.40, 0.40, 0.40, -0.10)], s.coat, (2.2, 2.2),
                    30 if s.fine else 10)
        n = len(b.parts)  # (it's made in the middle, then moved to its side: with its paint)
        s.painted(q)
        first = n - 3  # the shell's own sheet and its two ends
        for i in range(first, len(b.parts)):
            part = list(b.parts[i])
            part[0] = part[0] + (e * 1.95, 0.0, 0.0)
            b.parts[i] = tuple(part)
        at = (e * 1.95, -0.10, 0.0)
        m = 30 if s.fine else 12
        # a mouth in front, a flame behind
        b.lathe([(0.40, 0), (0.46, 0.10), (0.42, 0.18), (0.34, 0.10), (0.30, -0.30)], STEEL, m,
                place((at[0], at[1], 2.16), pitch=90))
        b.lathe([(0.30, 0.02), (0.13, 0.12), (0.0, 0.42)], DARK, m, place((at[0], at[1], 1.92), pitch=90))
        b.lathe([(0.32, -0.1), (0.36, 0.30), (0.29, 0.44), (0.25, 0.30), (0.20, 0.0)], STEEL, m,
                place((at[0], at[1], -3.9), pitch=-90))
        b.disc(0.24, s.shine, (at[0], at[1], -4.1), (0, 0, -1), m)
        s.jets.append((at[0], at[1], -4.4))
        # what holds them on: a wing before, a wing behind
        s.blade([(e * 0.45, 0.02, 0.9), (e * 0.45, 0.02, -0.7)], [(e * 1.55, -0.06, 0.4), (e * 1.55, -0.06, -0.9)],
                0.13,
                s.other)
        s.blade([(e * 0.40, 0.10, -1.5), (e * 0.40, 0.10, -2.4)], [(e * 1.60, 0.0, -2.2), (e * 1.60, 0.0, -3.0)], 0.10,
                s.other)
        s.blade([(e * 2.38, 0.0, -1.2), (e * 2.38, 0.0, -2.9)], [(e * 2.66, 0.86, -2.9), (e * 2.66, 0.86, -3.7)], 0.09,
                s.other)
        s.blade([(e * 2.38, -0.2, -1.6), (e * 2.38, -0.2, -2.8)], [(e * 2.60, -0.72, -2.9), (e * 2.60, -0.72, -3.4)],
                0.08, s.coat)
        s.blade([(e * 0.18, -0.06, 4.0), (e * 0.18, -0.06, 3.3)], [(e * 0.95, -0.20, 3.2), (e * 0.95, -0.20, 2.8)],
                0.05,
                s.line)
        b.box((0.03, 0.05, 1.7), s.shine, 0.01, (e * 2.455, -0.10, 0.6))
        if s.fine:
            for z in (-2.6, -1.9, 0.9, 1.3):
                b.lathe([(0.492, -0.03), (0.515, -0.02), (0.515, 0.02), (0.492, 0.03)], STEEL, m,
                        place((at[0], at[1], z), pitch=90))
            for z in (-0.9, -0.3, 0.3):
                b.box((0.02, 0.18, 0.36), ("grille", (0.10, 0.10, 0.11)), 0.0, (e * 1.44, -0.05, z))
            b.tube([(e * 0.62, 0.02, -1.0), (e * 1.0, 0.16, -1.2), (e * 1.5, 0.02, -1.35)], 0.045, DARK, 8)
            b.tube([(e * 0.60, 0.0, -1.2), (e * 1.0, 0.10, -1.4), (e * 1.5, -0.04, -1.55)], 0.035, STEEL, 8)
        s.lights.append(((e * 1.95, -0.10, 2.4), (0.5, 0.8, 1.0)))
    b.lathe([(0.16, 0), (0.22, 0.24), (0.15, 0.30), (0.10, 0.05)], STEEL, 20, place((0, 0.10, -2.55), pitch=-90))
    b.disc(0.12, s.shine, (0, 0.10, -2.7), (0, 0, -1), 16)
    s.jets.append((0.0, 0.10, -2.9))
    return s


def car(paint=0, detail=1.0):
    """The race car: one seat, open wheels, wings."""
    s = Racer(paint, detail, (5.1, 2.0, 1.1))
    b = s.body
    s.shell([(-2.2, 0.16, 0.16, 0.12, 0.42), (-1.5, 0.30, 0.34, 0.22, 0.44), (-0.5, 0.40, 0.34, 0.26, 0.42),
             (0.6, 0.36, 0.24, 0.24, 0.40), (1.7, 0.20, 0.14, 0.14, 0.36), (2.5, 0.10, 0.05, 0.06, 0.28)], s.coat,
            (3.2, 2.8), 40 if s.fine else 14)
    p = b.parts[-3][0].reshape(40 if s.fine else 14, -1, 3)
    s.painted(p)
    for e in (-1, 1):  # what's beside the driver
        s.shell([(-1.5, 0.14, 0.10, 0.10, 0.30), (-1.0, 0.24, 0.20, 0.16, 0.32), (0.1, 0.26, 0.22, 0.17, 0.33),
                 (0.55, 0.22, 0.17, 0.14, 0.34)], s.other, (4.0, 3.2), 14 if s.fine else 6)
        for i in range(-3, 0):
            part = list(b.parts[i])
            part[0] = part[0] + (e * 0.58, 0.0, 0.0)
            b.parts[i] = tuple(part)
        b.box((0.30, 0.22, 0.03), ("grille", (0.05, 0.05, 0.06)), 0.005, (e * 0.58, 0.34, 0.56))
        for z, x, y in ((1.55, 0.78, 0.34), (-1.55, 0.74, 0.36)):  # its arms
            for a, c in ((0.22, 0.06), (-0.22, 0.06), (0.05, -0.08)):
                b.tube([(e * 0.18, y + c, z + a), (e * x, y + c * 0.6, z)], 0.018, STEEL, 6)
    s.wheel(0.84, 1.55, 0.33, 0.32)
    s.wheel(0.82, -1.55, 0.35, 0.40)
    b.box((1.90, 0.03, 0.42), s.other, 0.008, (0, 0.13, 2.42))
    b.box((1.80, 0.03, 0.20), s.line, 0.008, matrix=place((0, 0.21, 2.26), pitch=-14))
    b.box((0.98, 0.03, 0.36), s.other, 0.008, matrix=place((0, 0.98, -2.24), pitch=-10))
    b.box((0.98, 0.03, 0.18), s.line, 0.008, matrix=place((0, 1.06, -2.46), pitch=-24))
    for e in (-1, 1):
        b.box((0.03, 0.22, 0.50), s.coat, 0.008, (e * 0.95, 0.19, 2.38))
        b.box((0.03, 0.52, 0.56), s.coat, 0.008, (e * 0.50, 0.84, -2.30))
        b.box((0.03, 0.44, 0.10), DARK, 0.008, (e * 0.10, 0.72, -2.18))
    b.box((1.30, 0.04, 3.1), DARK, 0.01, (0, 0.13, -0.35))
    # the seat, and a helmet in it
    b.lathe([(0.24, 0), (0.28, 0.03), (0.24, 0.07), (0.20, 0.03)], DARK, 24, place((0, 0.72, 0.02), size=(1, 1, 1.5)))
    b.ball(0.15, s.line, (0, 0.84, 0.0), 12, 18)
    b.box((0.21, 0.07, 0.08), GLASS, 0.02, (0, 0.86, 0.11))
    b.tube([(-0.25, 0.70, -0.12), (-0.22, 0.98, 0.0), (0, 1.03, 0.10), (0.22, 0.98, 0.0), (0.25, 0.70, -0.12)], 0.03,
           DARK, 8)
    s.shell([(-1.6, 0.05, 0.05, 0.1, 0.66), (-0.9, 0.12, 0.26, 0.1, 0.70), (-0.42, 0.13, 0.34, 0.1, 0.70)], s.coat,
            (2.4, 2.0), 10)
    b.box((0.16, 0.12, 0.02), DARK, 0.0, (0, 0.92, -0.40))
    b.box((0.10, 0.05, 0.03), ("lit", (1.0, 0.05, 0.06), 2.6), 0.005, (0, 0.40, -2.33))
    s.lights.append(((0, 0.40, -2.4), (1.0, 0.05, 0.06)))
    s.jets.append((0.0, 0.46, -2.3))
    return s


# --------------------------------------------------------------------------- what they're raced on
def shell(c, sides=28, every=4):
    """The forcefield round a tube's course (see the module doc)."""
    a = np.linspace(0, 2 * math.pi, sides + 1)
    i = np.arange(0, c.n + every, every)
    i[-1] = c.n
    k = i % c.n
    p = c.p[k][:, None] + c.r * (np.sin(a)[None, :, None] * c.left[k][:, None] -
                                 np.cos(a)[None, :, None] * c.up[k][:, None])
    return p, np.stack(np.broadcast_arrays(i[:, None] * c.ds, a[None] / (2 * math.pi)), -1)


def _axes(c, i):
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = c.left[i], c.up[i], c.t[i], c.p[i]
    return m


def _rock(c, s, half, big, seed):
    """A rock the tube goes through: a bead on it."""
    out = Solid()
    n, m = 34, 40
    u = np.linspace(-1, 1, n)
    a = np.linspace(0, 2 * math.pi, m + 1)
    hole = c.r + 9.0
    rng = rng_for("raceway-rock", seed)
    squash = rng.uniform(0.75, 1.2, 2)
    axes = [c.at(s + v * half) for v in u]
    for inner in (False, True):
        d = np.stack([np.repeat(u[:, None], m + 1, 1), np.sin(a)[None] * np.ones((n, 1)),
                      -np.cos(a)[None] * np.ones((n, 1))], -1)
        if inner:
            r = hole + 3.0 * _bumps(d.reshape(-1, 3) * (6, 1, 1), seed + 1, 4).reshape(n, m + 1)
            r += np.abs(u[:, None])**8 * 14.0
        else:
            w = d * np.stack([np.ones((n, m + 1)), *[np.sqrt(np.maximum(1 - u**2, 0.0))[:, None] *
                                                     np.ones((1, m + 1))] * 2],
                             -1)
            r = big * np.sqrt(np.maximum(1 - u**2, 0.0))[:, None] * (
                1.0 + 0.24 * _bumps(w.reshape(-1, 3), seed, 5).reshape(n, m + 1))
            r = np.maximum(r, hole + 15.0)
            r[0] = r[-1] = hole + 14.0 + 3.0 * _bumps(d[0] * (6, 1, 1), seed + 1, 4)
        x, y = np.sin(a) * squash[0], -np.cos(a) * squash[1]
        if inner:
            x, y = np.sin(a), -np.cos(a)
        else:
            t = np.clip((r - hole - 14) / 60.0, 0, 1)
            x, y = np.sin(a) * (1 + (squash[0] - 1) * t), -np.cos(a) * (1 + (squash[1] - 1) * t)
        p = np.stack([q[0] + q[2] * (x[i] if x.ndim > 1 else x)[:, None] * r[i][:, None] +
                      q[3] * (y[i] if y.ndim > 1 else y)[:, None] * r[i][:, None] for i, q in enumerate(axes)])
        hue = np.clip(0.36 + 0.10 * _bumps(p.reshape(-1, 3) / 90.0 % 1000, seed + 3, 3), 0.18, 0.6)
        look = ("rock", (0.40, 0.36, 0.32) if seed % 3 else (0.44, 0.33, 0.25))
        out.grid(p, look, 0.45 if inner else np.clip(0.4 + hue, 0, 1), round_=True, flip=inner)
    return out


def _hoops(c, i, out, rng):
    """What holds the forcefield up: a hoop every so far, and lamps on it."""
    glow = ("lit", FIELD[c.kind], 2.4)
    m, n = _axes(c, i), 40
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    for r, w, look in ((c.r + 0.9, 0.55, STEEL), (c.r + 0.32, 0.12, glow)):
        p = np.stack([np.sin(a) * r, -np.cos(a) * r, np.zeros(n)], 1) @ m[:3, :3].T + m[:3, 3]
        out.tube(p, w, look, 7, closed=True)
    for q in range(4):  # its engines, and what drives the field
        b = math.pi / 4 + q * math.pi / 2
        out.box((3.2, 2.2, 5.0), ("plating", (0.42, 0.43, 0.46)), 0.25, matrix=m @ place(
            (math.sin(b) * (c.r + 2.2), -math.cos(b) * (c.r + 2.2), 0), roll=math.degrees(b)))
        out.box((1.2, 0.3, 3.4), glow, 0.05, matrix=m @ place(
            (math.sin(b) * (c.r + 3.4), -math.cos(b) * (c.r + 3.4), 0), roll=math.degrees(b)))


def _legs(c, i, out):
    """On a planet it stands on something."""
    x, y, z = c.p[i]
    low = c.high(x, z) - 6.0
    for e in (-1, 1):
        q = c.p[i] + c.left[i] * e * (c.r + 1.2)
        out.tube([(q[0], y, q[2]), (q[0] + c.left[i][0] * e * 5, low, q[2] + c.left[i][2] * e * 5)], [0.7, 1.1],
                 ("concrete", (0.50, 0.50, 0.48)), 10)


def _tube_parts(c):
    rng = rng_for("raceway", c.seed)
    gap = 90.0 if c.kind != "pipe" else 60.0
    n = max(8, round(c.length / gap))
    pieces = {}
    for k in range(n):
        s = k * c.length / n
        out = pieces.setdefault(int(s / CHUNK), Solid())
        i = int(s / c.ds) % c.n
        _hoops(c, i, out, rng)
        if c.kind == "pipe" and k % 2 == 0:
            _legs(c, i, out)
    for s, x, y in c.rings:
        i = int(s / c.ds) % c.n
        a = np.linspace(0, 2 * math.pi, 28, endpoint=False)
        p = c.p[i] + (x + 7.5 * np.sin(a))[:, None] * c.left[i] + (y + 7.5 * np.cos(a))[:, None] * c.up[i]
        pieces.setdefault(int(s / CHUNK), Solid()).tube(p, 0.30, ("lit", (1.0, 0.82, 0.30), 3.0), 7, closed=True)
    for s, a in c.strips:
        out = pieces.setdefault(int(s / CHUNK), Solid())
        for k in range(4):
            i = int((s - 4 + k * 3.2) / c.ds) % c.n
            m = _axes(c, i)
            for e in (-1, 1):
                b = a + e * 0.075
                out.box((2.6, 0.10, 0.75), ("lit", (1.0, 0.82, 0.30), 2.6), 0.02, matrix=m @ place(
                    (math.sin(b) * (c.r - 0.25), -math.cos(b) * (c.r - 0.25), (s - 4 + k * 3.2) % c.ds),
                    roll=math.degrees(b)) @ place(yaw=e * 30))
    for s, a, wide in c.blocks:
        out = pieces.setdefault(int(s / CHUNK), Solid())
        i = int(s / c.ds) % c.n
        m = _axes(c, i)
        t = np.linspace(a - wide, a + wide, max(4, round(wide * 14)))
        for b0, b1 in zip(t, t[1:]):
            b, w = (b0 + b1) / 2, (b1 - b0) * c.r
            out.box((w * 0.99, 4.2, 1.6), ("hazard", (0.95, 0.42, 0.08)), 0.10, matrix=m @ place(
                (math.sin(b) * (c.r - 2.0), -math.cos(b) * (c.r - 2.0), 0), roll=math.degrees(b)))
            out.box((w * 0.90, 0.25, 1.7), ("lit", (1.0, 0.25, 0.10), 3.0), 0.03, matrix=m @ place(
                (math.sin(b) * (c.r - 4.2), -math.cos(b) * (c.r - 4.2), 0), roll=math.degrees(b)))
    out = pieces.setdefault(0, Solid())  # the line
    m = _axes(c, 0)
    a = np.linspace(0, 2 * math.pi, 49)
    for j, (b0, b1) in enumerate(zip(a, a[1:])):
        b = (b0 + b1) / 2
        for z in range(3):
            v = 0.9 if (j + z) % 2 else 0.05
            out.box(((b1 - b0) * c.r, 0.2, 1.2), ("paint", (v, v, v)), 0.0, matrix=m @ place(
                (math.sin(b) * (c.r + 0.1), -math.cos(b) * (c.r + 0.1), z * 1.2 - 1.2), roll=math.degrees(b)))
    done = [pieces[k] for k in sorted(pieces)]
    done += [_rock(c, *r) for r in c.rocks]
    return done


def _road_parts(c):
    """The road, its edges, barriers and stands."""
    t, done = c.track, []
    out_n = t.normal
    n = t.n
    x = lambda i, lat, up=0.0: np.stack([  # noqa: E731
        t.xz[i, 0] + out_n[i, 0] * lat, t.y[i] + t.cant[i] * np.clip(lat, -t.width / 2, t.width / 2) + up,
        t.xz[i, 1] + out_n[i, 1] * lat], -1)
    dirt = t.surface == "dirt"
    road = ("rock", (0.40, 0.29, 0.20)) if dirt else ("concrete", (0.115, 0.115, 0.125))
    half = t.width / 2
    step = int(round(300.0 / t.ds))
    bl, br = np.asarray(t.barrier_l, float), np.asarray(t.barrier_r, float)
    wall = ("concrete", (0.58, 0.58, 0.56))
    for a in range(0, n, step):
        out = Solid()
        i = np.arange(a, min(n, a + step) + 1) % n
        rows = [(half * f) for f in (1.0, 0.5, 0.0, -0.5, -1.0)]
        out.grid(np.stack([x(i, np.full(len(i), r)) for r in rows], 1), road)
        for e, b in ((1, bl), (-1, br)):
            side = [np.full(len(i), e * half), np.full(len(i), e * (half + 1.2)), e * b[i]]
            kerb = t.kerb[i].any()
            p = [x(i, side[0], 0.0), x(i, side[1], 0.03), x(i, side[2], -0.02)]
            strip = np.stack(p[:2] if e < 0 else p[1::-1], 1)
            if kerb and not dirt:
                for j in range(len(i) - 1):
                    on = t.kerb[i[j]]
                    v = ((0.70, 0.07, 0.05) if (a + j) // 2 % 2 else (0.80, 0.80, 0.78)) if on else (0.115, 0.115,
                                                                                                     0.125)
                    out.grid(strip[j:j + 2], ("paint" if on else "concrete", v))
            else:
                out.grid(strip, ("paint", (0.75, 0.75, 0.73)) if not dirt else road)
            run = np.stack(p[1:] if e < 0 else p[:0:-1], 1)
            out.grid(run, ("rock", (0.46, 0.40, 0.31)) if not dirt else ("rock", (0.36, 0.30, 0.20)))
            top = 1.0 if t.barrier != "none" else 0.45
            w = [x(i, e * b[i], -0.1), x(i, e * b[i], top), x(i, e * (b[i] + 0.35), top)]
            down = x(i, e * (b[i] + 0.35), 0.0)
            if c.high is not None:  # (down to the ground, and into it)
                down[:, 1] = np.minimum(down[:, 1] - 1.0, [c.high(q[0], q[2]) - 2.5 for q in down])
            else:
                down[:, 1] -= 2.0
            w.append(down)
            for q0, q1, look in ((w[0], w[1], wall), (w[1], w[2], wall), (w[2], w[3], ("rock", (0.40, 0.37, 0.33)))):
                q = np.stack([q0, q1] if e < 0 else [q1, q0], 1)
                nor = np.cross(q[:, 1] - q[:, 0], np.gradient(q[:, 0], axis=0))
                nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
                out.grid(q, look, nor=np.repeat(nor[:, None], 2, 1))
            for j in range(0, len(i) - 1, 12):  # lamps along it
                q = x(i[j:j + 1], np.array([e * (b[i[j]] + 0.17)]), top + 0.08)[0]
                out.box((0.22, 0.12, 1.6), ("lit", FIELD["circuit"], 2.0), 0.02, matrix=place(q, yaw=math.degrees(
                    t.yaw(t.s[i[j]]))))
        done.append(out)
    out = Solid()  # the line, the lights over it, and somewhere to watch from
    q, yaw = np.array(t.point(0.0)), math.degrees(t.yaw(0.0))
    m = place(q, yaw=yaw)
    for j in range(int(t.width)):
        for z in range(3):
            v = 0.85 if (j + z) % 2 else 0.03
            out.box((1.0, 0.03, 1.0), ("paint", (v, v, v)), 0.0, matrix=m @ place(
                (j - int(t.width) / 2 + 0.5, 0.03 + t.cant[0] * 0, z - 1.0)))
    wide = half + 2.4
    for e in (-1, 1):
        out.box((0.7, 8.2, 0.7), STEEL, 0.08, matrix=m @ place((e * wide, 4.0, 0)))
    out.box((wide * 2 + 0.7, 1.1, 0.9), ("plating", (0.20, 0.21, 0.24)), 0.08, matrix=m @ place((0, 7.8, 0)))
    for j in range(4):
        out.ball(0.34, ("lit", (1.0, 0.72, 0.2), 1.4), tuple((m @ (-1.8 + 1.2 * j, 7.75, -0.5, 1))[:3]), 8, 14)
    done.append(out)
    side = -t.inside
    edge = (bl if side > 0 else br)
    for s in np.arange(-90.0, 91.0, 45.0):  # stands
        i = int((s % t.length) / t.ds) % n
        far = float(edge[i]) + 4.0
        q = x(np.array([i]), np.array([side * far]))[0]
        out = Solid()
        w = place((q[0], q[1], q[2]), yaw=math.degrees(t.yaw(t.s[i])) + 90 * side)
        if c.high is not None and max(c.high(*(w @ (u, 0, v, 1))[[0, 2]]) for u in (-18, 18)
                                      for v in (0, 14)) > q[1] + 1:
            continue
        rng = rng_for("raceway-stand", c.seed, int(s))
        for k in range(9):
            out.box((38, 0.5 + k * 0.62, 1.15), ("concrete", (0.52, 0.52, 0.50)), 0.0,
                    matrix=w @ place((0, (0.5 + k * 0.62) / 2, 1 + k * 1.15)))
            seats = np.arange(-18, 18.1, 0.75)
            on = rng.random(len(seats)) < 0.72
            at = np.stack([seats, np.full(len(seats), 0.95 + k * 0.62), np.full(len(seats), 1 + k * 1.15)], 1)[on]
            for look in range(4):  # those who've come, as dots of colour
                hue = tuple(rng.uniform(0.08, 0.6, 3))
                pick = np.arange(len(at)) % 4 == look
                out.boxes(at[pick], np.tile((0.42, 0.85, 0.34), (int(pick.sum()), 1)), ("cloth", hue), 0.08, matrix=w)
                out.boxes(at[pick] + (0, 0.56, 0), np.tile((0.20, 0.24, 0.22), (int(pick.sum()), 1)),
                          ("skin", tuple(np.array((0.55, 0.36, 0.25)) * rng.uniform(0.4, 1.2))), 0.06, matrix=w)
        out.box((38, 40, 0.6), wall, 0.0, matrix=w @ place((0, -14.0, 11.7)))
        out.box((40, 0.35, 13.0), ("plating", (0.62, 0.64, 0.68)), 0.05, matrix=w @ place((0, 10.4, 5.6), pitch=6))
        for u in (-18, -6, 6, 18):
            out.box((0.35, 10.5, 0.35), STEEL, 0.03, matrix=w @ place((u, 5.2, 11.4)))
        done.append(out)
    return done


def parts(c):
    """[(middle, Solid)]: see the module doc."""
    got = []
    for s in (_road_parts(c) if c.track is not None else _tube_parts(c)):
        if not len(s):
            continue
        low, high = s.bounds()
        mid = (low + high) / 2
        got.append((mid, Solid().merge(s, place(-mid))))
    return got


__all__ = ["JOBS", "car", "parts", "shell", "ship"]
