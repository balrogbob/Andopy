"""How ships that work for a living look (rules: procibattle.workships): hulls.make("breaker", "grown") comes here. Each
is the same trade in every people's hands, built the way that people builds: hulls.STYLES has what of, and how square.

    build(s)         # a miner, a freighter, a salvager or a pocket carrier, whole
"""
import math

import numpy as np

from .. import workships
from .geo import Loft, place

ROUND = {"cut": 6, "engine": 8}  # how many sides they make a drum with


def build(s):
    {"prospector": _prospector, "ore barge": _barge, "strip miner": _strip, "lighter": _lighter, "bulk hauler": _bulk,
     "wrecker": _wrecker, workships.POCKET: _pocket}.get(s.kind, _salvager)(s)


# ---------------------------------------------------------------------- what they're made of
def _drum(s, at, r, long, look="main", solid=True):
    """A tank along the ship, in bands: what's soft or grown is rounder."""
    n = ROUND.get(s.style, 36)
    if s.style in ("aumbrel", "grown"):
        t = np.linspace(-1, 1, 15)
        rows = [(r * max(0.0, 1 - abs(q)**3.2)**0.5, q * long / 2) for q in t]
    else:
        rows = [(0, -long * 0.5), (r * 0.62, -long * 0.485), (r, -long * 0.40), (r, long * 0.40),
                (r * 0.62, long * 0.485), (0, long * 0.5)]
    s.body.lathe(rows, s.of(look), n, place(at, pitch=90), 30.0)
    e = max(0.05, r * 0.035)
    for q in (-0.28, 0.0, 0.28):
        k = 1.0 if s.style not in ("aumbrel", "grown") else max(0.0, 1 - abs(2 * q)**3.2)**0.5
        s.body.lathe([(r * k * 0.98, -e * 2), (r * k * 1.045, -e), (r * k * 1.045, e), (r * k * 0.98, e * 2)],
                     s.of("mark" if q == 0 else "metal"), n, place((at[0], at[1], at[2] + q * long), pitch=90))
    if solid:
        s.lofts.append(Loft([(at[2] - long * 0.46, r, r, r, at[1], 2, 2, at[0]),
                             (at[2] + long * 0.46, r, r, r, at[1], 2, 2, at[0])]))


def _crates(s, at, size, solid=True):
    """Containers: ribbed boxes, each its own colour."""
    hues = [s.of("mark"), s.of("main"), s.of("second"), ("paint", (0.25, 0.42, 0.45)), ("paint", (0.5, 0.18, 0.14))]
    size = np.asarray(size, float)
    for c in at:
        hue = hues[int(s.rng.integers(len(hues)))]
        s.body.box(tuple(size), hue, float(size.min()) * 0.05, c)
        zz = np.linspace(-0.44, 0.44, 7) * size[2]
        s.body.boxes([(c[0], c[1], c[2] + q) for q in zz], [(size[0] * 1.025, size[1] * 1.025, size[2] * 0.02)] * 7,
                     hue)
        if solid:
            s.lofts.append(Loft([(c[2] - size[2] / 2, size[0] / 2, size[1] / 2, size[1] / 2, c[1], 12, 12, c[0]),
                                 (c[2] + size[2] / 2, size[0] / 2, size[1] / 2, size[1] / 2, c[1], 12, 12, c[0])]))


def _arm(s, points, r, hand=True):
    """Lengths of bar with a joint between each and the next; points: from the ship out."""
    p = [np.asarray(q, float) for q in points]
    for i, (a, b) in enumerate(zip(p, p[1:])):
        k = r * 0.82**i
        s.body.tube([a, b], k, s.of("second", "metal") if i % 2 else s.of("metal"), 12)
        s.body.ball(k * 1.75, s.of("mark"), a, 10, 16)
        d = b - a
        up = np.array([0.0, k * 1.5, 0.0])
        s.body.tube([a + d * 0.12 + up, a + d * 0.88 + up * 0.9], k * 0.32, s.of("dark", "metal"), 8)  # (its ram)
    if hand:
        s.body.ball(r * 1.1, s.of("dark", "metal"), p[-1], 10, 14)


def _drill(s, at, r, long):
    """What bites: a cone in steps, with teeth round each."""
    m = place(at, pitch=90)
    rows, n = [(0, -long * 0.1), (r * 0.8, -long * 0.1)], 5
    for i in range(n):
        k = 1 - i / n
        rows += [(r * k, long * i / n), (r * k * 0.86, long * (i + 0.86) / n)]
    s.body.lathe(rows + [(0, long * 1.08)], s.of("metal"), 18, m, 10.0)
    for i in range(n - 1):
        k, c = 1 - i / n, 9 - i
        turn = [2 * math.pi * (j + i * 0.4) / c for j in range(c)]
        s.body.boxes([(math.cos(a) * r * k, long * (i + 0.12) / n, math.sin(a) * r * k) for a in turn],
                     [(r * 0.14, long * 0.09, r * 0.14)] * c, s.of("dark", "metal"), r * 0.02, matrix=m)


def _wheel(s, at, r, wide, teeth=22):
    """A cutter's wheel, on an axle across the ship, with buckets round it."""
    n = 40
    m = place(at, roll=90)
    s.body.lathe([(r * 0.70, -wide / 2), (r * 0.94, -wide / 2), (r, -wide * 0.36), (r, wide * 0.36),
                  (r * 0.94, wide / 2),
                  (r * 0.70, wide / 2), (r * 0.66, wide * 0.3), (r * 0.66, -wide * 0.3), (r * 0.70, -wide / 2)],
                 s.of("second", "metal"), n, m)
    s.body.lathe([(0, -wide * 0.8), (r * 0.17, -wide * 0.8), (r * 0.2, -wide * 0.66), (r * 0.2, wide * 0.66),
                  (r * 0.17, wide * 0.8), (0, wide * 0.8)], s.of("mark"), 24, m)
    for j in range(8):
        a = 2 * math.pi * j / 8
        c, d = math.cos(a), math.sin(a)
        p = np.asarray(at, float)
        for x in (-0.26, 0.26):
            s.body.tube([p + (x * wide, c * r * 0.16, d * r * 0.16), p + (x * wide, c * r * 0.72, d * r * 0.72)],
                        r * 0.028, s.of("metal"), 8)
    at_, size, ways = [], [], []
    for j in range(teeth):
        a = 2 * math.pi * j / teeth
        out = np.array([0.0, math.cos(a), math.sin(a)])
        at_.append(np.asarray(at, float) + out * r * 1.05), size.append((wide * 0.94, r * 0.17, r * 0.12))
        ways.append(np.stack([(1.0, 0, 0), out, np.cross((1.0, 0, 0), out)], 1))
    s.body.boxes(at_, size, s.of("dark", "metal"), r * 0.012, (0.92, 0.35), frames=np.array(ways))


def _truss(s, x, y, z0, z1, high, n, r):
    """A girder along the ship, either side: two bars and what's between them."""
    zz = np.linspace(z0, z1, n)
    for e in (-1, 1):
        for q in (y, y - high):
            s.body.tube([(e * x, q, z0), (e * x, q, z1)], r, s.of("metal"), 8)
        for i, z in enumerate(zz):
            s.body.tube([(e * x, y, z), (e * x, y - high, z)], r * 0.7, s.of("metal"), 6)
            if i + 1 < n:
                a, b = (y, y - high) if i % 2 else (y - high, y)
                s.body.tube([(e * x, a, z), (e * x, b, zz[i + 1])], r * 0.5, s.of("metal"), 6)
    for z in zz[::2]:
        s.body.box((2 * x, r * 1.4, r * 1.4), s.of("metal"), 0.0, (0, y - high, z))


def _lamps(s, spots, r):
    """Working lights: a lens in a hood, looking down and in."""
    for p in spots:
        s.body.box((r * 2.6, r * 1.8, r * 2.6), s.of("dark", "metal"), r * 0.2, p)
        s.body.box((r * 2.0, r * 0.5, r * 2.0), ("lit", (1.0, 0.90, 0.70), 2.6), 0.0, (p[0], p[1] - r * 1.05, p[2]))


def _finish(s, w, h, z=0.0):
    """Lights where they all have them."""
    L = s.long
    s.light((w * L, 0.0, z * L), (0.1, 1.0, 0.2), both=True, r=max(0.07, L * 0.003))
    s.light((0.0, h * L, -0.40 * L), (1.0, 1.0, 1.0), 1.3, r=max(0.07, L * 0.003))
    s.light((0.0, h * 0.68 * L, 0.30 * L), (1.0, 0.62, 0.15), 0.9, r=max(0.07, L * 0.003))


# ---------------------------------------------------------------------- small ones
def _cab(s, w, h, z0=0.10, y=0.0):
    """The front of a small one: mostly glass, with a chin."""
    L = s.long
    f = s.loft([(z0, w * 0.88, h * 0.95, h * 0.9, y), (z0 + 0.05, w, h * 1.05, h, y),
                (z0 + 0.18, w * 0.94, h * 0.9, h, y),
                (z0 + 0.29, w * 0.68, h * 0.42, h * 0.8, y - 0.01), (z0 + 0.34, w * 0.36, h * 0.12, h * 0.4, y - 0.02)])
    s.clad(f, L * 0.05, stripe=(0.12, 0.24), windows=0.2)
    s.canopy((z0 + 0.19) * L, (y + h * 0.40) * L, w * L * 1.25, h * L * 1.05, 0.23 * L, 3)
    return f


def _tail(s, w, h, z0=-0.47, z1=-0.24, y=0.0):
    f = s.loft([(z0, w * 0.75, h * 0.8, h * 0.8, y), (z0 + 0.05, w, h, h, y), (z1 - 0.05, w, h, h, y),
                (z1, w * 0.72, h * 0.75, h * 0.75, y)])
    s.clad(f, s.long * 0.05, stripe=(0.55, 0.68))
    return f


def _keel(s, z0, z1, w, h, y=0.0):
    g = s.loft([(z0, w, h, h, y), (z1, w, h, h, y)], n=(6, 6))
    s.clad(g, s.long * 0.05, bits=1.4, main="dark", second="metal")


def _small_end(s, foot, w, h):
    L = s.long
    s.airlock((0, -h * L, 0.16 * L), (0, -1, 0), 0.026 * L)
    s.legs([(w * 0.7 * L, -h * 0.5 * L, 0.24 * L), (w * 0.8 * L, -h * 0.5 * L, -0.34 * L)], foot * L, L * 0.007)
    _finish(s, w * 1.02, h * 1.35, -0.34)


def _prospector(s):
    L, w, h = s.long, 0.105, 0.10
    _cab(s, w, h)
    _keel(s, -0.28, 0.13, w * 0.46, h * 0.46)
    _tail(s, w * 1.02, h * 1.05)
    for x in (-1, 1):
        _drum(s, (x * 0.125 * L, 0.0, -0.075 * L), 0.072 * L, 0.29 * L)
        _arm(s, [(x * 0.09 * L, -0.07 * L, 0.17 * L), (x * 0.20 * L, -0.105 * L, 0.29 * L),
                 (x * 0.115 * L, -0.115 * L, 0.42 * L)], 0.014 * L)
        _drill(s, (x * 0.115 * L, -0.115 * L, 0.435 * L), 0.030 * L, 0.10 * L)
    s.nozzle((w * 0.62 * L, 0.035 * L, -0.45 * L), 0.036 * L, 0.08 * L)
    s.nozzle((w * 0.62 * L, -0.05 * L, -0.45 * L), 0.030 * L, 0.07 * L)
    s.gun((0.0, -0.125 * L, 0.28 * L), 0.20 * L, 0.012 * L)
    s.wing((w * 0.8 * L, 0.05 * L, -0.34 * L), (0.24 * L, 0.10 * L, -0.40 * L), (0.13 * L, 0.07 * L), 0.022 * L)
    _lamps(s, [(x * 0.055 * L, 0.115 * L, 0.20 * L) for x in (-1, 1)], 0.011 * L)
    _small_end(s, -0.19, w, h)


def _lighter(s):
    L, w, h = s.long, 0.095, 0.085
    _cab(s, w, h, 0.14)
    _keel(s, -0.36, 0.17, w * 0.40, h * 0.34)
    _tail(s, w * 0.95, h * 0.9, -0.47, -0.33)
    size = np.array([0.098, 0.092, 0.150]) * L
    _crates(s, [(x * 0.095 * L, y * 0.053 * L, (-0.245 + 0.155 * i) * L) for i in range(3) for x in (-1, 1)
                for y in (-1, 1)], size)
    for i in range(4):  # the frames they're held in
        z = (-0.3235 + 0.155 * i) * L
        for y in (-1, 1):
            s.body.box((0.31 * L, 0.010 * L, 0.010 * L), s.of("metal"), 0.001 * L, (0, y * 0.106 * L, z))
        for x in (-1, 1):
            s.body.box((0.010 * L, 0.22 * L, 0.010 * L), s.of("metal"), 0.001 * L, (x * 0.151 * L, 0, z))
    s.nozzle((0.06 * L, 0.045 * L, -0.45 * L), 0.034 * L, 0.07 * L)
    s.nozzle((0.06 * L, -0.045 * L, -0.45 * L), 0.034 * L, 0.07 * L)
    s.gun((0.04 * L, -0.085 * L, 0.36 * L), 0.12 * L, 0.007 * L)
    s.wing((0.05 * L, 0.06 * L, -0.40 * L), (0.10 * L, 0.20 * L, -0.45 * L), (0.10 * L, 0.055 * L), 0.018 * L)
    _small_end(s, -0.185, w, h)


def _grapples(s, z, reach, r, y0, down):
    """A pair of long arms that close under her on what's in the dock."""
    for x in (-1, 1):
        _arm(s, [(x * reach * 0.42, y0, z), (x * reach * 1.08, y0 - down * 0.34, z),
                 (x * reach * 0.92, y0 - down * 0.78, z),
                 (x * reach * 0.46, y0 - down, z)], r)
        p = (x * reach * 0.46, y0 - down, z)
        s.body.box((r * 1.2, r * 5, r * 6), s.of("second", "plating"), r * 0.2, p)
        s.body.box((r * 0.7, r * 4.2, r * 5.2), ("rubber", (0.06, 0.06, 0.07)), r * 0.1, (p[0] - x * r * 0.8, p[1], z))


def _torch(s, root, reach, r, side):
    """A crane with a cutter's light at the end of it."""
    root = np.asarray(root, float)
    tip = root + (side * reach * 0.35, -reach * 0.72, reach * 0.55)
    _arm(s, [root, root + (side * reach * 0.62, reach * 0.12, reach * 0.18), tip], r, hand=False)
    s.body.lathe([(0, 0), (r * 1.3, 0), (r * 1.3, r * 2.0), (r * 0.6, r * 4.0), (0, r * 4.0)], s.of("dark", "metal"),
                 14,
                 place(tip, pitch=180))
    s.body.ball(r * 0.62, ("lit", (1.0, 0.62, 0.22), 4.0), tuple(tip + (0, -r * 4.1, 0)), 8, 12)


def _wrecker(s):
    L, w, h = s.long, 0.105, 0.080
    y = 0.035
    _cab(s, w, h, 0.12, y)
    _keel(s, -0.30, 0.15, w * 0.62, h * 0.62, y)
    _tail(s, w * 1.25, h * 1.1, -0.47, -0.27, y)
    for z in (-0.17, 0.03):
        _grapples(s, z * L, 0.115 * L, 0.0105 * L, (y - 0.03) * L, 0.150 * L)
    for x in (-1, 1):
        _drum(s, (x * 0.105 * L, (y + 0.030) * L, -0.10 * L), 0.036 * L, 0.24 * L, "second")
    _torch(s, (0.075 * L, (y + 0.02) * L, 0.10 * L), 0.13 * L, 0.0085 * L, 1)
    s.nozzle((0.095 * L, (y + 0.03) * L, -0.45 * L), 0.040 * L, 0.09 * L)
    s.nozzle((0.0, (y - 0.02) * L, -0.455 * L), 0.034 * L, 0.08 * L, both=False)
    s.gun((-0.07 * L, (y + 0.045) * L, 0.30 * L), 0.14 * L, 0.0085 * L)
    s.wing((0.11 * L, (y + 0.05) * L, -0.36 * L), (0.22 * L, (y + 0.10) * L, -0.42 * L), (0.12 * L, 0.06 * L), 0.02 * L)
    _lamps(s, [(x * 0.05 * L, (y - 0.062) * L, z * L) for x in (-1, 1) for z in (-0.22, 0.09)], 0.010 * L)
    s.airlock((-w * 1.0 * L, y * L, 0.19 * L), (-1, 0, 0), 0.026 * L)
    s.legs([(0.075 * L, 0.0, 0.25 * L), (0.115 * L, 0.0, -0.36 * L)], -0.185 * L, L * 0.007)
    _finish(s, w * 1.27, y + h * 1.6, -0.36)


# ---------------------------------------------------------------------- those with a crew
def _salvager(s):
    """All crane and clamps, and a dock open to space beneath her."""
    from .hulls import _ramp, _tower, _trench
    L, k = s.long, s.kind
    big = k != "salvager"
    cell = {"salvager": 2.2, "breaker": 5.5, "reclaimer": 12.0}[k]
    w, h, y = 0.092 if not big else 0.080, 0.062 if not big else 0.055, 0.045
    f = s.loft([(0.20, w * 0.9, h * 0.9, h * 0.8, y), (0.25, w * 1.1, h * 1.05, h, y),
                (0.38, w * 1.0, h * 0.95, h * 0.9, y),
                (0.46, w * 0.66, h * 0.55, h * 0.7, y - 0.004), (0.5, w * 0.36, h * 0.22, h * 0.4, y - 0.008)])
    s.clad(f, cell, stripe=(0.22, 0.34), windows=0.32)
    g = s.loft([(-0.34, w * 0.62, h * 0.72, h * 0.60, y), (0.23, w * 0.62, h * 0.72, h * 0.60, y)], n=(6, 6))
    s.clad(g, cell * 0.9, bits=1.5, main="second", second="metal", windows=0.12)
    t = s.loft([(-0.49, w * 1.0, h * 0.85, h * 0.8, y), (-0.46, w * 1.45, h * 1.1, h, y),
                (-0.34, w * 1.45, h * 1.1, h, y), (-0.29, w * 0.95, h * 0.85, h * 0.8, y)])
    s.clad(t, cell, stripe=(0.62, 0.74), windows=0.08)
    _truss(s, w * 0.80 * L, (y - h * 0.10) * L, -0.30 * L, 0.21 * L, h * 0.95 * L, 11, 0.0042 * L)
    under = (y - h * 1.0) * L
    n = {"salvager": 3, "breaker": 4, "reclaimer": 5}[k]
    for z in np.linspace(-0.22, 0.14, n):
        _grapples(s, z * L, 0.135 * L, 0.0072 * L, under, 0.155 * L)
    for z, e in ((-0.13, 1), (0.10, -1)) if not big else ((-0.18, 1), (-0.05, -1), (0.08, 1), (0.18, -1)):
        _torch(s, (e * w * 0.80 * L, (y + h * 0.4) * L, z * L), 0.105 * L, 0.0052 * L, e)
    # sorted into tanks along her back
    for i, z in enumerate(np.linspace(-0.22, 0.13, 3 if not big else 5)):
        for x in (-1, 1):
            _drum(s, (x * w * 0.48 * L, (y + h * 1.02) * L, z * L), h * 0.44 * L, (0.105 if not big else 0.066) * L,
                  "main" if i % 2 else "second", solid=False)
    s.lofts.append(Loft([(-0.27 * L, w * 0.8 * L, h * 0.5 * L, h * 0.5 * L, (y + h) * L, 4, 4, 0),
                         (0.18 * L, w * 0.8 * L, h * 0.5 * L, h * 0.5 * L, (y + h) * L, 4, 4, 0)]))
    _lamps(s, [(x * w * 0.45 * L, under - 0.003 * L, z * L) for x in (-1, 1) for z in (-0.26, -0.13, 0.0, 0.13)],
           0.006 * L)
    for a, b in ((0.72, 0.42), (0.72, -0.42)):
        s.nozzle((a * w * L, (y + b * h) * L, -0.485 * L), 0.026 * L, 0.05 * L)
    if big:
        s.nozzle((0.0, y * L, -0.485 * L), 0.022 * L, 0.05 * L, both=False)
        _tower(s, 0.31 * L, (y + h * 0.98) * L, 0.046 * L, cell)
        _trench(s, t, 0.30, (-0.45, -0.32), cell)
        s.eye = (0.0, (y + h) * L + 0.042 * L, 0.325 * L)
    else:
        s.canopy(0.385 * L, (y + h * 0.45) * L, w * L * 1.0, h * L * 0.95, 0.13 * L, 5)
    m = {"salvager": 1, "breaker": 3, "reclaimer": 7}[k]
    for i in range(m):  # guns: at her shoulders and hips
        q, z = ((f, 0.29), (t, -0.40), (g, 0.02), (t, -0.36), (f, 0.36), (g, -0.18), (g, 0.12))[i]
        u = (z * L - q.z0) / q.length
        s.mount(tuple(q.at(u, 0.10)), tuple(q.normal(u, 0.10)), (0.022 if not big else 0.011) * L, True)
    if not big:
        s.gun((w * 0.7 * L, (y - h * 0.7) * L, 0.42 * L), 0.10 * L, 0.005 * L)
        s.legs([(w * 0.8 * L, (y - h * 0.6) * L, 0.29 * L), (w * 1.1 * L, (y - h * 0.6) * L, -0.40 * L)], -0.150 * L,
               L * 0.0058)
        _ramp(s, 0.24 * L, (y - h * 0.9) * L, -0.150 * L)
    s.airlock((-w * 1.08 * L, y * L, 0.29 * L), (-1.0, 0.0, 0.0), 1.7 if not big else 2.4)
    s.docks.append(((0.0, under, 0.0), (0.0, -1.0, 0.0)))
    s.masts([(w * 0.5 * L, (y + h) * L, 0.24 * L), (-w * 0.6 * L, (y + h) * L, -0.37 * L), (0, (y + h) * L, -0.40 * L)],
            0.05 * L)
    _finish(s, w * 1.46, y + h * 1.6, -0.40)


def _barge(s):
    """A hopper with its ore heaped in the open, and two long booms that bite ahead of her."""
    from .hulls import _tower, _trench
    L, cell, w, h = s.long, 5.0, 0.105, 0.070
    t = s.loft([(-0.49, w * 0.85, h * 0.9, h * 0.85), (-0.46, w * 1.1, h * 1.2, h), (-0.34, w * 1.1, h * 1.2, h),
                (-0.30, w * 0.95, h * 0.9, h * 0.9)])
    s.clad(t, cell, stripe=(0.55, 0.66), windows=0.15)
    f = s.loft([(0.17, w * 0.9, h * 0.7, h * 0.9), (0.21, w * 1.0, h * 0.8, h), (0.31, w * 0.86, h * 0.6, h * 0.9),
                (0.36, w * 0.5, h * 0.25, h * 0.5)])
    s.clad(f, cell, stripe=(0.2, 0.32), windows=0.2)
    keel = s.loft([(-0.32, w * 0.92, -h * 0.30, h * 0.95), (0.19, w * 0.92, -h * 0.30, h * 0.95)], n=(5, 5))
    s.clad(keel, cell, main="second", second="metal")
    s.lofts.append(Loft([(-0.32 * L, w * L, h * 0.8 * L, h * 0.5 * L, 0, 8, 8, 0),
                         (0.19 * L, w * L, h * 0.8 * L, h * 0.5 * L,
                                                                              0, 8, 8, 0)]))
    n = 5
    for i in range(n):  # each hold: walls, and a heap in it
        z0, step = -0.305, 0.485 / n
        z = (z0 + step * (i + 0.5)) * L
        for x in (-1, 1):
            s.body.box((0.010 * L, h * 1.15 * L, step * 0.985 * L), s.of("main"), 0.002 * L,
                       (x * w * 0.97 * L, h * 0.18 * L, z), (2.2, 1.0), (x * 0.012 * L, 0.0))
            for q in (-0.3, 0.0, 0.3):
                s.body.box((0.008 * L, h * 1.0 * L, 0.006 * L), s.of("metal"), 0.0005 * L,
                           (x * (w * 1.05) * L, h * 0.10 * L, z + q * step * L))
        s.body.box((w * 1.98 * L, h * 1.05 * L, 0.008 * L), s.of("mark" if i % 2 else "second"), 0.001 * L,
                   (0, h * 0.16 * L, z - step * 0.5 * L))
        ore = [(0.30, 0.19, 0.14), (0.24, 0.24, 0.26), (0.20, 0.30, 0.27), (0.36, 0.31, 0.26)][i % 4]
        r = np.random.default_rng(s.seed + i)
        m = 90 if s.detail > 0.45 else 30
        p = r.uniform(-1, 1, (m, 2))
        high = h * L * (0.15 + 0.55 * np.clip(1 - np.maximum(abs(p[:, 0]), abs(p[:, 1])), 0, 1))
        d = r.uniform(0.010, 0.026, (m, 3)) * L
        a = r.uniform(0, 6.28, m)
        ways = np.stack([np.stack([np.cos(a), 0 * a + 0.2, np.sin(a)], 1), np.stack([0 * a, 0 * a + 1, 0 * a], 1),
                         np.stack([-np.sin(a), 0 * a, np.cos(a)], 1)], 2)
        s.body.boxes(np.stack([p[:, 0] * w * 0.80 * L, high, z + p[:, 1] * step * 0.38 * L], 1), d, ("rock", ore),
                     0.0022 * L, (0.6, 0.6), frames=ways)
        s.body.box((w * 1.86 * L, h * 0.30 * L, step * 0.94 * L), ("rock", ore), 0.002 * L, (0, 0.02 * h * L, z),
                   (0.9, 0.9))
    for x in (-1, 1):  # the booms
        root = np.array([x * w * 0.86 * L, 0.0, 0.25 * L])
        e, q = root + (x * 0.075 * L, 0.012 * L, 0.09 * L), root + (x * 0.012 * L, -0.012 * L, 0.18 * L)
        _arm(s, [root, e, q], 0.0125 * L)
        _drill(s, tuple(q + (0, 0, 0.006 * L)), 0.027 * L, 0.055 * L)
    _drill(s, (0.0, -h * 0.35 * L, 0.36 * L), 0.036 * L, 0.10 * L)
    _tower(s, -0.385 * L, h * 1.18 * L, 0.050 * L, cell)
    _trench(s, t, 0.30, (-0.45, -0.33), cell)
    for a in (0.32, 0.9):
        s.nozzle((a * w * L, 0.0, -0.485 * L), 0.026 * L, 0.05 * L)
    for q, z, v in ((t, -0.40, 0.12), (f, 0.24, 0.12)):
        u = (z * L - q.z0) / q.length
        s.mount(tuple(q.at(u, v)), tuple(q.normal(u, v)), 0.012 * L, True)
    s.airlock((-w * 1.09 * L, 0.0, -0.40 * L), (-1.0, 0.0, 0.0), 2.4)
    _finish(s, w * 1.11, h * 1.7, -0.36)
    s.eye = (0.0, h * 1.18 * L + 0.046 * L, -0.36 * L)


def _strip(s):
    """She eats asteroids whole: a wheel between two jaws, a mill behind it, and drums for what comes out."""
    from .hulls import _tower, _trench
    L, cell, w, h = s.long, 12.0, 0.098, 0.074
    f = s.loft([(-0.49, w * 0.8, h * 0.85, h * 0.8), (-0.46, w * 1.12, h * 1.1, h), (-0.30, w * 1.12, h * 1.1, h),
                (-0.26, w * 0.9, h * 0.8, h * 0.85), (0.02, w * 0.9, h * 0.8, h * 0.85),
                (0.06, w * 1.16, h * 1.15, h * 1.1),
                (0.17, w * 1.16, h * 1.15, h * 1.1), (0.21, w * 0.9, h * 0.8, h * 0.8)])
    s.clad(f, cell, windows=0.22, stripe=(0.84, 0.90))
    for x in (-1, 1):  # the jaws
        j = s.loft([(0.10, w * 0.26, h * 0.85, h * 0.85, 0, x * w * 0.92), (0.24, w * 0.32, h * 1.05, h * 1.05, 0,
                                                                            x * w * 1.12),
                    (0.38, w * 0.24, h * 0.80, h * 0.80, 0, x * w * 1.18), (0.47, w * 0.12, h * 0.4, h * 0.4, 0,
                                                                            x * w * 1.10)])
        s.clad(j, cell * 0.8, mirror=False, bits=1.3, stripe=(0.80, 0.94))
        for i in range(6):
            z = 0.27 + 0.032 * i
            s.body.box((w * 0.18 * L, h * 0.22 * L, 0.018 * L), s.of("metal"), 0.002 * L,
                       (x * (w * 0.90 - 0.002 * i) * L, (0.45 if i % 2 else -0.45) * h * L, z * L), (0.5, 0.4))
    _wheel(s, (0.0, 0.0, 0.335 * L), 0.092 * L, w * 1.30 * L, 26)
    n = 5
    for i in range(n):  # drums, two rows either side of the waist
        z = (-0.235 + 0.053 * i) * L
        for x in (-1, 1):
            for y in (0.52, -0.52):
                _drum(s, (x * w * 1.16 * L, y * h * L * 0.92, z), h * 0.46 * L, 0.050 * L, ("main", "second")[i % 2],
                      solid=False)
    s.lofts += [Loft([(-0.265 * L, h * 0.5 * L, h * L, h * L, 0, 4, 4, x * w * 1.16 * L),
                      (0.005 * L, h * 0.5 * L, h * L, h * L, 0, 4, 4, x * w * 1.16 * L)]) for x in (-1, 1)]
    for i in range(3):  # the mill's stacks
        z = (-0.20 + 0.055 * i) * L
        s.body.lathe([(0.020 * L, 0), (0.017 * L, 0.02 * L), (0.014 * L, 0.055 * L), (0.017 * L, 0.060 * L),
                      (0.017 * L, 0.068 * L), (0.012 * L, 0.068 * L), (0.012 * L, 0.05 * L)], s.of("second", "metal"),
                     ROUND.get(s.style, 28), place((0, h * 0.72 * L, z)))
        s.body.ball(0.011 * L, ("lit", (1.0, 0.5, 0.18), 2.0), (0, h * 0.72 * L + 0.054 * L, z), 8, 14, (1, 0.4, 1))
    _tower(s, 0.115 * L, h * 1.12 * L, 0.050 * L, cell)
    _trench(s, f, 0.27, (-0.45, 0.20), cell)
    for a in (0.36, 0.98):
        for b in (0.5, -0.5):
            s.nozzle((a * w * L, b * h * L, -0.485 * L), 0.020 * L, 0.045 * L)
    for z, v in ((-0.40, 0.12), (-0.40, -0.12 % 1), (0.10, 0.12), (0.12, -0.12 % 1), (-0.34, 0.12)):
        u = (z * L - f.z0) / f.length
        s.mount(tuple(f.at(u, v)), tuple(f.normal(u, v)), 0.0095 * L, True)
    s.airlock((-w * 1.17 * L, 0.0, 0.09 * L), (-1.0, 0.0, 0.0), 2.6)
    _finish(s, w * 1.18, h * 1.6, -0.36)
    s.eye = (0.0, h * 1.12 * L + 0.046 * L, 0.135 * L)


def _bulk(s):
    """A small town's worth of engines behind ten great holds in a row."""
    from .hulls import _tower, _trench
    L, cell, w, h = s.long, 14.0, 0.066, 0.054
    t = s.loft([(-0.49, w * 0.9, h * 0.95, h * 0.9), (-0.47, w * 1.25, h * 1.3, h * 1.15),
                (-0.37, w * 1.25, h * 1.3, h * 1.15),
                (-0.34, w * 0.9, h * 0.9, h * 0.9)])
    s.clad(t, cell, windows=0.25, stripe=(0.62, 0.74))
    f = s.loft([(0.36, w * 0.8, h * 0.8, h * 0.8), (0.385, w * 1.15, h * 1.05, h * 1.05),
                (0.45, w * 1.0, h * 0.85, h * 0.95),
                (0.5, w * 0.45, h * 0.3, h * 0.5)])
    s.clad(f, cell * 0.8, windows=0.3, stripe=(0.3, 0.44))
    g = s.loft([(-0.36, w * 0.24, h * 0.4, h * 0.4), (0.38, w * 0.24, h * 0.4, h * 0.4)], n=(6, 6))
    s.clad(g, cell * 0.7, main="dark", second="metal")
    n = 5
    step = 0.70 / n
    for i in range(n):
        z = (-0.335 + step * (i + 0.5)) * L
        for x in (-1, 1):
            c = (x * w * 1.02 * L, 0.0, z)
            _drum(s, c, w * 0.98 * L, step * 0.93 * L, ("main", "second")[(i + (x > 0)) % 2])
            top = w * 0.98 * L
            s.body.box((w * 0.34 * L, 0.004 * L, step * 0.66 * L), s.of("metal", "grille"), 0.0006 * L,
                       (c[0], top + 0.001 * L, z))
            for q in (-0.22, 0.0, 0.22):  # hatches, and the pipes between them
                s.body.lathe([(0.010 * L, 0), (0.010 * L, 0.006 * L), (0.007 * L, 0.0085 * L), (0, 0.0085 * L)],
                             s.of("mark"), 18, place((c[0], top + 0.002 * L, z + q * step * L)))
        for y in (-1, 1):
            s.body.box((w * 3.2 * L, 0.006 * L, 0.010 * L), s.of("metal"), 0.001 * L,
                       (0, y * w * 0.86 * L, z - step * 0.5 * L))
    for x in (-1, 1):
        for y in (0.70, -0.70):
            s.body.tube([(x * w * 0.26 * L, y * w * L, -0.36 * L), (x * w * 0.26 * L, y * w * L, 0.38 * L)], 0.0042 * L,
                        s.of("metal"), 10)
    _tower(s, -0.41 * L, h * 1.27 * L, 0.050 * L, cell)
    _trench(s, t, 0.30, (-0.46, -0.355), cell)
    for a, b in ((0.42, 0.55), (0.42, -0.55), (1.0, 0.0)):
        s.nozzle((a * w * L, b * h * L, -0.485 * L), 0.0185 * L, 0.04 * L)
    for q, z, v in ((t, -0.44, 0.12), (t, -0.40, -0.12 % 1), (f, 0.41, 0.12), (f, 0.41, -0.12 % 1)):
        u = (z * L - q.z0) / q.length
        s.mount(tuple(q.at(u, v)), tuple(q.normal(u, v)), 0.0075 * L, True)
    s.airlock((-w * 1.14 * L, 0.0, 0.40 * L), (-1.0, 0.0, 0.0), 2.6)
    _finish(s, w * 1.27, h * 2.2, -0.42)
    s.eye = (0.0, h * 1.27 * L + 0.046 * L, -0.39 * L)


def _pocket(s):
    """Bow, engines, a roof between them and nothing under it but clamps: four small ships hang there, two a side, nose
    out."""
    L, cell, w, h = s.long, 2.3, 0.078, 0.074
    f = s.loft([(0.285, w * 0.86, h * 0.95, h * 0.95), (0.31, w * 1.04, h * 1.1, h * 1.08),
                (0.39, w * 1.0, h * 0.98, h),
                (0.455, w * 0.72, h * 0.58, h * 0.8, -0.004), (0.5, w * 0.40, h * 0.24, h * 0.5, -0.010)])
    s.clad(f, cell, windows=0.35, stripe=(0.10, 0.20))
    t = s.loft([(-0.48, w * 0.95, h * 0.95, h * 0.9), (-0.45, w * 1.28, h * 1.2, h * 1.12),
                (-0.34, w * 1.28, h * 1.2, h * 1.12),
                (-0.292, w * 0.90, h * 0.95, h * 0.95)])
    s.clad(t, cell, windows=0.10, stripe=(0.60, 0.72))
    top = 0.074  # the roof she's hung from
    g = s.loft([(-0.33, w * 0.62, h * 0.34, h * 0.20, top), (0.32, w * 0.62, h * 0.34, h * 0.20, top)], n=(6, 6))
    s.clad(g, cell * 0.8, main="second", second="main", windows=0.22)
    metal, dark, mark = s.of("metal"), s.of("dark", "metal"), s.of("mark")
    y0, y1 = (top - h * 0.20) * L, -0.092 * L
    x0, x1 = w * 0.50 * L, 0.030 * L
    for x in (-1, 1):  # two rails under it all, close together, and one along each eave
        s.body.box((0.013 * L, 0.013 * L, 0.64 * L), metal, 0.002 * L, (x * x1, y1, -0.005 * L))
        s.body.box((0.010 * L, 0.016 * L, 0.60 * L), mark, 0.002 * L, (x * w * 0.64 * L, y0 + 0.004 * L, -0.005 * L))
    ribs = [-0.27, -0.145, -0.005, 0.135, 0.26]
    for z in ribs:
        for x in (-1, 1):  # down from the roof, in to the rails: bowed, with a web
            p = [(x * x0, y0 + 0.01 * L, z * L), (x * x0 * 0.80, (y0 * 0.55 + y1 * 0.45), z * L), (x * x1, y1, z * L)]
            s.body.tube(p, 0.0062 * L, metal, 10)
            s.body.tube([(x * x0 * 0.45, y0, z * L), p[2]], 0.0036 * L, metal, 8)
        s.body.box((2 * x1, 0.009 * L, 0.009 * L), metal, 0.001 * L, (0, y1, z * L))
    s.body.box((0.034 * L, 0.004 * L, 0.56 * L), s.of("metal", "grille"), 0.0, (0, y1 + 0.007 * L, -0.005 * L))
    for i in range(4):  # the clamps: a post from the roof, and two jaws that shut on a ship's back
        (cx, cy, cz), _ = workships.hold_of(i)
        e = 1 if cx > 0 else -1
        root = np.array([e * x0 * 0.7, y0, cz])
        knee = np.array([cx * 0.72, y0 + 0.030 * L, cz])
        hand = np.array([cx * 0.86, cy + 2.6, cz])
        for dz in (-0.022, 0.022):
            d = np.array([0.0, 0.0, dz * L])
            s.body.tube([root + d, knee + d, hand + d * 0.7], 0.0056 * L, dark, 10)
            s.body.ball(0.0092 * L, mark, tuple(knee + d), 10, 14)
        s.body.box((0.050 * L, 0.010 * L, 0.056 * L), s.of("second", "plating"), 0.002 * L, tuple(hand))
        for dz in (-1, 1):
            s.body.box((0.040 * L, 0.030 * L, 0.0065 * L), mark, 0.0015 * L,
                       (hand[0], hand[1] - 0.012 * L, hand[2] + dz * 0.027 * L))
        s.body.box((0.030 * L, 0.004 * L, 0.030 * L), ("rubber", (0.06, 0.06, 0.07)), 0.0,
                   (hand[0], hand[1] - 0.006 * L, hand[2]))
        _lamps(s, [(cx * 0.95, y0 + 0.030 * L, cz + q * 0.05 * L) for q in (-1, 1)], 0.0052 * L)
        # and a gangway out to it
        s.body.box((abs(cx) * 0.62, 0.0035 * L, 0.014 * L), s.of("metal", "grille"), 0.0,
                   (cx * 0.36, y0 - 0.020 * L, cz + 0.055 * L))
    s.lofts.append(Loft([(-0.30 * L, 0.035 * L, 0.08 * L, 0.09 * L, 0, 6, 6, 0),
                         (0.29 * L, 0.035 * L, 0.08 * L, 0.09 * L, 0,
                                                                                6, 6, 0)]))
    s.canopy(0.395 * L, h * 0.46 * L, w * L * 0.98, h * L * 0.86, 0.13 * L, 5)
    s.nozzle((w * 0.55 * L, h * 0.55 * L, -0.475 * L), 0.028 * L, 0.06 * L)
    s.nozzle((w * 0.55 * L, -h * 0.5 * L, -0.475 * L), 0.028 * L, 0.06 * L)
    s.nozzle((w * 1.5 * L, 0.0, -0.40 * L), 0.026 * L, 0.15 * L)
    s.wing((w * 1.1 * L, h * 0.7 * L, -0.38 * L), (0.18 * L, 0.13 * L, -0.45 * L), (0.12 * L, 0.06 * L), 0.018 * L,
           end="light")
    for x in (-1, 1):
        s.body.box((0.030 * L, 0.012 * L, 0.012 * L), ("lit", (1.0, 0.93, 0.8), 3.0), 0.001 * L,  # (her headlamps)
                   (x * w * 0.36 * L, -h * 0.56 * L, 0.478 * L))
    s.gun((w * 0.86 * L, -h * 0.55 * L, 0.42 * L), 0.10 * L, 0.0045 * L)
    s.mount((0.0, (top + h * 0.33) * L, 0.10 * L), (0, 1, 0), 0.022 * L)
    s.mount((0.0, (top + h * 0.33) * L, -0.14 * L), (0, 1, 0), 0.022 * L)
    s.mount((0.0, -h * 1.05 * L, 0.35 * L), (0, -1, 0), 0.020 * L)
    s.airlock((-w * 1.03 * L, 0.0, 0.345 * L), (-1.0, 0.0, 0.0), 1.7)
    s.docks.append(((0.0, -h * 1.1 * L, -0.40 * L), (0.0, -1.0, 0.0)))
    s.masts([(0.02 * L, h * 1.15 * L, -0.36 * L), (-0.03 * L, h * 1.15 * L, -0.38 * L), (0, h * 1.15 * L, -0.42 * L)],
            0.055 * L)
    _finish(s, w * 1.30, h * 1.5, -0.37)


__all__ = ["build"]
