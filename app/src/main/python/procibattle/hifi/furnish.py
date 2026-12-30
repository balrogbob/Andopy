"""Furniture in high detail, for procibattle.homes: each on the floor (y 0) with its middle at 0, facing +z.

    furnish.make("sofa", homes.COLOURS["Teal"], detail=1.0)      # a geo.Solid, the size homes.CATALOGUE says"""
import math

import numpy as np

from ..homes import CATALOGUE
from ..noise import rng_for
from .geo import Solid, place

WOOD, DARK, STEEL, BRASS = ("composite", (0.34, 0.21, 0.12)), ("composite", (0.10, 0.10, 0.12)), \
    ("metal", (0.62, 0.62, 0.65)), ("metal", (0.80, 0.62, 0.32))
WHITE, PORCELAIN = ("paint", (0.82, 0.81, 0.78)), ("paint", (0.90, 0.90, 0.88))
WARM = ("lit", (1.0, 0.80, 0.52), 2.2)


def _pad(s, size, look, at, r=0.07, top=(0.96, 0.96)):
    """A cushion."""
    s.box(size, look, min(r, min(size) * 0.42), at, top)


def _legs(s, w, d, h, look=STEEL, r=0.022, splay=0.0):
    for x in (-1, 1):
        for z in (-1, 1):
            s.tube([(x * w, h, z * d), (x * (w + splay), 0.0, z * (d + splay))], [r, r * 0.8], look, 10)


def _pale(c, k=0.5):
    return tuple(v + (0.9 - v) * k for v in c)


def _seats(s, k, w, d, h, c, n):
    a = ("cloth", c)
    arm = 0.17 if k != "chair" else 0
    _pad(s, (w - 0.04, 0.24, d - 0.10), a, (0, 0.24, 0.0), 0.05)
    m = (w - 2 * arm) / n
    for i in range(n):
        x = -w / 2 + arm + m * (i + 0.5)
        _pad(s, (m - 0.02, 0.17, d - 0.26), a, (x, 0.42, 0.07), 0.07)
        _pad(s, (m - 0.03, 0.42, 0.20), a, (x, 0.66, -d / 2 + 0.24), 0.08, (0.96, 0.7))
    _pad(s, (w, h - 0.12, 0.17), a, (0, 0.12 + (h - 0.12) / 2, -d / 2 + 0.10), 0.07)
    for x in (-1, 1):
        _pad(s, (arm, 0.50, d - 0.06), a, (x * (w / 2 - arm / 2), 0.37, 0.0), 0.07)
    s.boxes([(x * (w / 2 - 0.10), 0.06, z * (d / 2 - 0.12)) for x in (-1, 1) for z in (-1, 1)], [(0.05, 0.12, 0.05)] *
            4,
            WOOD, 0.01)


def _sofa(s, w, d, h, c, rng):
    _seats(s, "sofa", w, d, h, c, 2)
    for x, y in ((-0.62, 14), (0.66, -18)):
        s.merge(Solid().box((0.42, 0.40, 0.13), ("cloth", _pale(c, 0.55)), 0.055),
                place((x, 0.68, 0.0), yaw=y, pitch=-18))


def _armchair(s, w, d, h, c, rng):
    _seats(s, "armchair", w, d, h, c, 1)


def _chair(s, w, d, h, c, rng):
    _pad(s, (w - 0.06, 0.06, d - 0.08), ("cloth", c), (0, 0.46, 0.02), 0.025)
    s.merge(Solid().box((w - 0.08, 0.40, 0.035), WOOD, 0.015, (0, 0.22, 0), (0.92, 1)),
            place((0, 0.52, -d / 2 + 0.06), pitch=-9))
    _legs(s, w / 2 - 0.06, d / 2 - 0.07, 0.44, WOOD, 0.02, 0.02)


def _stool(s, w, d, h, c, rng):
    s.lathe([(0.19, 0), (0.19, 0.02), (0.03, 0.05), (0.025, h - 0.10)], STEEL, 28)
    s.lathe([(0, h - 0.10), (0.18, h - 0.10), (0.20, h - 0.06), (0.19, h - 0.01), (0, h)], ("cloth", c), 28)
    s.lathe([(0.12, 0.24), (0.13, 0.25), (0.12, 0.26)], STEEL, 24)


def _recliner(s, w, d, h, c, rng):
    a = ("cloth", c)
    for at, size, pitch in (((0, 0.40, 0.18), (w - 0.22, 0.16, 0.62), 8), ((0, 0.72, -0.40), (w - 0.22, 0.16, 0.86),
                                                                           52),
                            ((0, 0.33, 0.62), (w - 0.26, 0.13, 0.42), -14)):
        s.merge(Solid().box(size, a, 0.065), place(at, pitch=pitch))
    s.merge(Solid().box((0.42, 0.12, 0.24), a, 0.05), place((0, 1.0, -0.58), pitch=52))
    for x in (-1, 1):
        _pad(s, (0.10, 0.07, 0.62), WOOD, (x * (w / 2 - 0.06), 0.58, 0.02), 0.03)
        s.tube([(x * (w / 2 - 0.06), 0.55, 0.22), (x * (w / 2 - 0.10), 0.05, 0.40)], 0.022, STEEL, 10)
        s.tube([(x * (w / 2 - 0.06), 0.55, -0.20), (x * (w / 2 - 0.10), 0.05, -0.42)], 0.022, STEEL, 10)
        s.tube([(x * (w / 2 - 0.10), 0.025, -0.60), (x * (w / 2 - 0.10), 0.025, 0.70)], 0.025, STEEL, 10)


def _bench(s, w, d, h, c, rng):
    _pad(s, (w, 0.11, d), ("cloth", c), (0, h - 0.055, 0), 0.045)
    s.box((w - 0.06, 0.05, d - 0.06), WOOD, 0.01, (0, h - 0.13, 0))
    _legs(s, w / 2 - 0.12, d / 2 - 0.08, h - 0.14, WOOD, 0.025)


def _bedding(s, w, d, y, c, n):
    _pad(s, (w - 0.06, 0.22, d - 0.12), ("cloth", (0.86, 0.85, 0.82)), (0, y, 0.03), 0.07)
    _pad(s, (w + 0.01, 0.15, d * 0.64), ("cloth", c), (0, y + 0.075, d * 0.165), 0.06)
    _pad(s, (w + 0.015, 0.16, 0.26), ("cloth", _pale(c, 0.6)), (0, y + 0.078, -d * 0.145), 0.06)
    for i in range(n):
        x = ((i + 0.5) / n - 0.5) * (w - 0.12)
        s.merge(Solid().box((min(0.68, w / n - 0.16), 0.15, 0.40), ("cloth", (0.92, 0.91, 0.88)), 0.065),
                place((x, y + 0.17, -d / 2 + 0.32), pitch=-14))


def _bed(s, w, d, h, c, rng):
    s.box((w, 0.20, d - 0.04), WOOD, 0.03, (0, 0.22, 0.02))
    _pad(s, (w, h - 0.10, 0.09), ("cloth", c) if w > 1.5 else WOOD, (0, 0.10 + (h - 0.10) / 2, -d / 2 + 0.05), 0.035)
    _bedding(s, w - 0.04, d - 0.10, 0.42, c, 2 if w > 1.5 else 1)
    s.boxes([(x * (w / 2 - 0.08), 0.07, z * (d / 2 - 0.12)) for x in (-1, 1) for z in (-1, 1)], [(0.07, 0.14, 0.07)] *
            4,
            DARK, 0.01)


def _bunk(s, w, d, h, c, rng):
    for y in (0.36, 1.36):
        s.box((w, 0.12, d - 0.04), WOOD, 0.02, (0, y, 0))
        _bedding(s, w - 0.08, d - 0.16, y + 0.15, c, 1)
        s.tube([(w / 2 - 0.03, y + 0.42, -d / 2 + 0.05), (w / 2 - 0.03, y + 0.42, d * 0.10)], 0.018, STEEL, 8)
    s.boxes([(x * (w / 2 - 0.035), h / 2, z * (d / 2 - 0.035)) for x in (-1, 1) for z in (-1, 1)], [(0.07, h, 0.07)] *
            4,
            WOOD, 0.012)
    s.boxes([(w / 2 - 0.02, y, d / 2 - 0.36) for y in (0.55, 0.82, 1.09)], [(0.035, 0.035, 0.42)] * 3, WOOD, 0.01)
    s.box((0.03, 0.9, 0.03), WOOD, 0.008, (w / 2 - 0.02, 0.85, d / 2 - 0.56))


def _cups(s, y, spots, rng):
    for x, z in spots:
        c = _pale(tuple(rng.uniform(0.1, 0.6, 3)), 0.2)
        s.lay("cup", Solid().lathe([(0.030, 0), (0.038, 0.09), (0.034, 0.09), (0.028, 0.012), (0, 0.012)],
                                   ("paint", c), 18), place((x, y, z)))


def _table(s, w, d, h, c, rng):
    s.box((w, 0.045, d), WOOD, 0.015, (0, h - 0.022, 0))
    s.box((w - 0.22, 0.07, d - 0.22), DARK, 0.01, (0, h - 0.08, 0))
    _legs(s, w / 2 - 0.10, d / 2 - 0.10, h - 0.05, WOOD, 0.032)
    s.lathe([(0, 0), (0.16, 0.005), (0.20, 0.07), (0.19, 0.072), (0.15, 0.02), (0, 0.02)], ("paint", c), 32,
            place((0, h, 0)))
    for i in range(4):
        a = i * 1.6
        s.ball(0.045, ("paint", ((0.7, 0.2, 0.1), (0.75, 0.55, 0.12), (0.35, 0.5, 0.15))[i % 3]),
               (0.07 * math.sin(a), h + 0.055, 0.07 * math.cos(a)), 10, 16)
    _cups(s, h, ((-0.55, 0.22), (0.6, -0.2)), rng)


def _round_table(s, w, d, h, c, rng):
    r = w / 2
    s.lathe([(0.30, 0), (0.30, 0.025), (0.06, 0.07), (0.05, h - 0.09), (0.18, h - 0.045), (r - 0.02, h - 0.045),
             (r, h - 0.03),
             (r, h - 0.01), (r - 0.01, h), (0, h)], ("composite", c), 52)
    s.lathe([(0.05, 0), (0.07, 0.08), (0.035, 0.17), (0.045, 0.20), (0.03, 0.19), (0, 0.10)], PORCELAIN, 24,
            place((0, h, 0)))
    _cups(s, h, ((0.3, 0.16), (-0.26, -0.24)), rng)


def _low_table(s, w, d, h, c, rng):
    s.box((w, 0.03, d), ("glass", (0.20, 0.26, 0.28), 0.1), 0.01, (0, h - 0.015, 0))
    s.box((w - 0.16, 0.03, d - 0.16), WOOD, 0.01, (0, 0.13, 0))
    for x in (-1, 1):
        q = [(x * (w / 2 - 0.05), 0.02, z * (d / 2 - 0.05)) for z in (-1, 1)]
        t = [(a[0], h - 0.04, a[2]) for a in q]
        s.tube([q[0], q[1], t[1], t[0]], 0.018, BRASS, 8, closed=True, smooth=False)
    for i in range(3):
        s.box((0.24, 0.028, 0.32), ("paint", _pale(c, 0.15 + 0.25 * i)), 0.004,
              matrix=place((0.24, h + 0.014 + 0.029 * i, 0.02),
                                                                                              yaw=11 * i - 8))


def _desk(s, w, d, h, c, rng):
    s.box((w, 0.04, d), WOOD, 0.012, (0, h - 0.02, 0))
    s.box((0.42, h - 0.10, d - 0.10), ("paint", c), 0.015, (w / 2 - 0.25, (h - 0.04) / 2 + 0.02, 0))
    for i in range(3):
        y = 0.16 + 0.21 * i
        s.box((0.37, 0.18, 0.02), ("paint", _pale(c, 0.2)), 0.008, (w / 2 - 0.25, y, d / 2 - 0.045))
        s.box((0.13, 0.018, 0.022), BRASS, 0.004, (w / 2 - 0.25, y + 0.03, d / 2 - 0.028))
    _legs(s, w / 2 - 0.06, d / 2 - 0.08, h - 0.04, STEEL, 0.022)
    m = place((-0.16, h, -0.14), yaw=8)
    s.box((0.58, 0.36, 0.025), DARK, 0.008, (0, 0.30, 0), matrix=m)
    s.box((0.54, 0.32, 0.004), ("lit", (0.12, 0.30, 0.42), 0.9), 0, (0, 0.30, 0.014), matrix=m)
    s.box((0.05, 0.14, 0.03), DARK, 0.008, (0, 0.07, -0.01), matrix=m)
    s.box((0.20, 0.012, 0.13), DARK, 0.004, (0, 0.006, 0), matrix=m)
    s.box((0.42, 0.016, 0.14), DARK, 0.005, (-0.16, h + 0.008, 0.16))
    s.tube([(0.46, h, -0.2), (0.46, h + 0.30, -0.24), (0.32, h + 0.44, -0.12)], 0.011, BRASS, 8)
    s.lathe([(0.065, 0), (0.03, 0.10), (0, 0.11)], ("paint", c), 20, place((0.31, h + 0.37, -0.10)))
    s.disc(0.055, WARM, (0.31, h + 0.372, -0.10), (0, -1, 0), 16)


def _bar(s, w, d, h, c, rng):
    s.box((w - 0.06, h - 0.06, d * 0.62), WOOD, 0.02, (0, (h - 0.06) / 2, -0.08))
    s.box((w, 0.06, d), ("composite", c), 0.02, (0, h - 0.03, 0))
    for i in range(6):
        s.box((w / 6 - 0.10, h - 0.34, 0.02), DARK, 0.01, (((i + 0.5) / 6 - 0.5) * (w - 0.1), h / 2, d * 0.31 - 0.07))
    s.tube([(-w / 2 + 0.08, 0.18, d / 2 - 0.08), (w / 2 - 0.08, 0.18, d / 2 - 0.08)], 0.02, BRASS, 10)
    s.box((w - 0.12, 0.02, 0.02), WARM, 0.004, (0, h - 0.09, d / 2 - 0.13))
    for i in range(9):
        t = ("glass", tuple(rng.uniform(0.08, 0.5, 3)), 0.1)
        s.lathe([(0.036, 0), (0.038, 0.19), (0.014, 0.26), (0.014, 0.32), (0, 0.32)], t, 14,
                place((-w / 2 + 0.25 + 0.115 * i, h, -d / 2 + 0.12 + 0.05 * (i % 2))))
    _cups(s, h, ((0.5, 0.05), (0.66, 0.1), (0.85, 0.0)), rng)


def _kitchen(s, w, d, h, c, rng):
    a = ("paint", c)
    s.box((w, 0.10, d - 0.10), DARK, 0.01, (0, 0.05, -0.05))
    s.box((w, 0.76, d - 0.03), a, 0.01, (0, 0.48, -0.015))
    s.box((w + 0.01, 0.045, d), ("rock", (0.30, 0.30, 0.31)), 0.01, (0, 0.882, 0))
    n = 5
    for i in range(n):
        x = ((i + 0.5) / n - 0.5) * w
        if i == 3:  # the oven
            s.box((w / n - 0.05, 0.66, 0.025), STEEL, 0.01, (x, 0.48, d / 2 - 0.02))
            s.box((w / n - 0.14, 0.34, 0.012), ("glass", (0.12, 0.06, 0.03), 0.5), 0.005, (x, 0.44, d / 2 - 0.004))
            s.tube([(x - 0.2, 0.70, d / 2 + 0.03), (x + 0.2, 0.70, d / 2 + 0.03)], 0.011, STEEL, 8)
            for q in range(4):
                p = (x + (q % 2 - 0.5) * 0.26, 0.907, (q // 2 - 0.5) * 0.24 - 0.02)
                s.disc(0.09, DARK, p, sides=24)
                s.disc(0.075, ("lit", (1.0, 0.25, 0.08), 1.2 if q == 1 else 0.02), (p[0], p[1] + 0.002, p[2]), sides=24,
                       hole=0.06)
        else:
            s.box((w / n - 0.03, 0.70, 0.02), ("paint", _pale(c, 0.12)), 0.008, (x, 0.48, d / 2 - 0.018))
            s.box((0.16, 0.016, 0.022), BRASS, 0.004, (x, 0.78, d / 2 - 0.002))
        s.box((w / n - 0.02, 0.62, 0.34), ("paint", _pale(c, 0.12)), 0.012, (x, h - 0.33, -d / 2 + 0.17))
        s.box((0.016, 0.16, 0.02), BRASS, 0.004, (x + w / n / 2 - 0.06, h - 0.50, -d / 2 + 0.35))
    s.box((w, 0.56, 0.02), PORCELAIN, 0.005, (0, 1.18, -d / 2 + 0.012))
    s.box((w - 0.1, 0.02, 0.05), WARM, 0.004, (0, h - 0.66, -d / 2 + 0.26))
    x = -w * 0.2
    s.box((0.50, 0.012, 0.36), STEEL, 0.004, (x, 0.908, 0.0))
    s.box((0.42, 0.006, 0.28), DARK, 0.002, (x, 0.916, 0.0))
    s.tube([(x, 0.90, -0.2), (x, 1.16, -0.2), (x, 1.22, -0.12), (x, 1.15, -0.03)], 0.014, STEEL, 10)
    s.lathe([(0.10, 0), (0.12, 0.13), (0.115, 0.13), (0.10, 0.02), (0, 0.02)], STEEL, 26,
            place((w * 0.2 + 0.13, 0.91, 0.1)))
    for i in range(3):
        s.lathe([(0.05, 0), (0.05, 0.15), (0.03, 0.17), (0, 0.17)], ("paint", _pale((0.6, 0.3, 0.2), 0.2 * i)), 18,
                place((-w / 2 + 0.16 + 0.13 * i, 0.905, -0.2)))


def _fridge(s, w, d, h, c, rng):
    s.box((w, h - 0.05, d - 0.04), ("paint", c), 0.03, (0, 0.05 + (h - 0.05) / 2, -0.02))
    for y0, y1 in ((0.10, 0.66), (0.69, h - 0.04)):
        s.box((w - 0.03, y1 - y0, 0.05), ("paint", _pale(c, 0.15)), 0.02, (0, (y0 + y1) / 2, d / 2 - 0.02))
        s.tube([(-w / 2 + 0.08, (y0 + y1) / 2 - 0.15, d / 2 + 0.04), (-w / 2 + 0.08, (y0 + y1) / 2 + 0.15,
                                                                      d / 2 + 0.04)], 0.012,
               STEEL, 8)
    s.box((0.18, 0.11, 0.01), ("lit", (0.4, 0.8, 1.0), 0.8), 0.003, (0.12, 1.35, d / 2 + 0.006))


def _wardrobe(s, w, d, h, c, rng):
    s.box((w, h, d - 0.03), WOOD, 0.02, (0, h / 2, -0.015))
    for i in range(3):
        x = ((i + 0.5) / 3 - 0.5) * (w - 0.06)
        if i == 1:
            s.box((w / 3 - 0.04, h - 0.16, 0.02), ("glass", (0.42, 0.46, 0.50), 0.0), 0.006,
                  (x, h / 2 + 0.02, d / 2 - 0.02))
        else:
            s.box((w / 3 - 0.04, h - 0.16, 0.02), ("paint", c), 0.008, (x, h / 2 + 0.02, d / 2 - 0.02))
        s.box((0.016, 0.30, 0.025), BRASS, 0.005, (x + (w / 6 - 0.06) * (1 if i == 0 else -1), h * 0.48, d / 2 + 0.0))
    s.box((w + 0.03, 0.05, d + 0.0), WOOD, 0.012, (0, h - 0.025, 0))


def _chest(s, w, d, h, c, rng):
    s.box((w, h - 0.12, d - 0.03), WOOD, 0.015, (0, 0.10 + (h - 0.12) / 2, -0.015))
    s.box((w + 0.02, 0.035, d), WOOD, 0.01, (0, h - 0.018, 0))
    for i in range(3):
        for x in (-1, 1):
            y = 0.24 + 0.245 * i
            s.box((w / 2 - 0.05, 0.215, 0.02), ("paint", c), 0.008, (x * (w / 4 - 0.005), y, d / 2 - 0.022))
            s.ball(0.016, BRASS, (x * w / 4, y, d / 2), 8, 12)
    _legs(s, w / 2 - 0.08, d / 2 - 0.08, 0.12, WOOD, 0.025)
    s.lathe([(0.045, 0), (0.075, 0.09), (0.03, 0.20), (0.04, 0.23), (0, 0.20)], ("paint", _pale(c, 0.6)), 24,
            place((-0.3, h, 0)))
    s.merge(Solid().box((0.20, 0.26, 0.015), BRASS, 0.005, (0, 0.13, 0)).box((0.16, 0.22, 0.004),
                                                                             ("lit", (0.5, 0.6, 0.7), 0.15), 0,
                                                                             (0, 0.13, 0.009)),
            place((0.28, h, -0.05), pitch=-10))


def _bookcase(s, w, d, h, c, rng):
    s.boxes([(x * (w / 2 - 0.018), h / 2, 0) for x in (-1, 1)], [(0.036, h, d)] * 2, WOOD, 0.006)
    s.box((w - 0.04, h, 0.015), DARK, 0, (0, h / 2, -d / 2 + 0.01))
    n = 5
    for j in range(n + 1):
        y = 0.05 + (h - 0.07) * j / n
        s.box((w - 0.05, 0.03, d), WOOD, 0.006, (0, y, 0))
        if j == n:
            break
        x = -w / 2 + 0.05
        while x < w / 2 - 0.09:
            q = rng.random()
            if q < 0.12:
                s.ball(0.055, BRASS if q < 0.05 else ("paint", c), (x + 0.07, y + 0.07, 0.02), 12, 18)
                x += 0.17
                continue
            t, b = float(rng.uniform(0.022, 0.05)), float(rng.uniform(0.22, 0.32))
            hue = _pale(tuple(np.asarray(c) * 0.5 + rng.uniform(0.03, 0.40, 3) * 0.6), 0.1)
            s.box((t, b, d * 0.62), ("cloth", hue), 0.004, (x + t / 2, y + 0.015 + b / 2, 0.01))
            x += t + 0.003 + (0.10 if rng.random() < 0.06 else 0)


def _locker(s, w, d, h, c, rng):
    s.box((w, h, d - 0.02), ("paint", c), 0.015, (0, h / 2, -0.01))
    s.box((w - 0.05, h - 0.12, 0.02), ("paint", _pale(c, 0.15)), 0.008, (0, h / 2, d / 2 - 0.015))
    s.boxes([(0, h - 0.24 - 0.04 * i, d / 2) for i in range(4)], [(w * 0.5, 0.012, 0.014)] * 4, DARK, 0.002)
    s.box((0.03, 0.14, 0.03), STEEL, 0.006, (w / 2 - 0.08, h * 0.52, d / 2 + 0.005))


def _shower(s, w, d, h, c, rng):
    s.box((w, 0.08, d), PORCELAIN, 0.02, (0, 0.04, 0))
    s.disc(0.05, STEEL, (0, 0.083, 0), sides=18)
    s.box((w, h - 0.08, 0.04), ("paint", c), 0.005, (0, h / 2 + 0.04, -d / 2 + 0.02))
    for x in (-1, 1):
        s.box((0.012, h - 0.12, d - 0.06), ("glass", (0.45, 0.60, 0.62), 0.05), 0,
              (x * (w / 2 - 0.02), h / 2 + 0.04, 0))
        s.box((0.03, h - 0.08, 0.03), STEEL, 0.005, (x * (w / 2 - 0.02), h / 2 + 0.04, d / 2 - 0.02))
    s.tube([(0, 1.0, -d / 2 + 0.06), (0, 2.0, -d / 2 + 0.06), (0, 2.08, -d / 2 + 0.16), (0, 2.06, -0.1)], 0.012, STEEL,
           10)
    s.lathe([(0.02, 0.03), (0.11, 0.0), (0, 0.0)], STEEL, 26, place((0, 2.03, -0.1)))
    s.lathe([(0.03, 0), (0.03, 0.04), (0, 0.04)], STEEL, 16, place((0.10, 1.05, -d / 2 + 0.04), pitch=90))


def _basin(s, w, d, h, c, rng):
    s.box((w, 0.46, d - 0.06), ("paint", c), 0.015, (0, 0.55, -0.03))
    s.box((w, 0.10, d), PORCELAIN, 0.03, (0, 0.83, 0))
    s.lathe([(0.20, 0.0), (0.17, -0.07), (0, -0.085)], ("paint", (0.70, 0.71, 0.71)), 32, place((0, 0.884, 0.03)),
            squash=(1.2, 0.8))
    s.disc(0.19, ("paint", (0.66, 0.68, 0.69)), (0, 0.882, 0.03), sides=32)
    s.tube([(0, 0.88, -d / 2 + 0.07), (0, 1.02, -d / 2 + 0.08), (0, 1.00, -0.02)], 0.013, STEEL, 10)
    s.box((w - 0.08, 0.80, 0.03), STEEL, 0.01, (0, h - 0.42, -d / 2 + 0.016))
    s.box((w - 0.14, 0.74, 0.006), ("glass", (0.50, 0.54, 0.57), 0.05), 0, (0, h - 0.42, -d / 2 + 0.034))
    s.box((w - 0.2, 0.04, 0.05), WARM, 0.01, (0, h - 0.02, -d / 2 + 0.05))


def _terminal(s, w, d, h, c, rng):
    s.box((w, 0.70, d * 0.55), DARK, 0.03, (0, 0.35, -0.10), (0.95, 0.8))
    s.box((w, 0.05, d * 0.8), ("paint", c), 0.015, (0, 0.73, 0.0))
    for i in range(3):
        m = place(((i - 1) * w * 0.31, 1.06, -0.16 + 0.05 * abs(i - 1)), yaw=-(i - 1) * 24, pitch=-6)
        s.box((w * 0.31, 0.46, 0.03), DARK, 0.01, matrix=m)
        hue = ((0.10, 0.30, 0.42), (0.36, 0.14, 0.20), (0.10, 0.34, 0.24))[i]
        s.box((w * 0.29, 0.42, 0.005), ("lit", hue, 0.9), 0, (0, 0, 0.017), matrix=m)
        x = np.linspace(-0.17, 0.17, 18)
        p = np.stack([x, 0.09 * np.sin(x * (18 + 9 * i)) * np.cos(x * 31), np.full(18, 0.022)], -1)
        s.tube(p @ m[:3, :3].T + m[:3, 3], 0.004, ("lit", _pale(hue, 0.7), 1.8), 5)
    s.boxes([(0.055 * (i % 9 - 4), 0.762, 0.10 + 0.05 * (i // 9)) for i in range(27)], [(0.045, 0.012, 0.038)] * 27,
            ("composite", (0.35, 0.35, 0.38)), 0.004)


def _screen(s, w, d, h, c, rng):
    y = h - 0.62
    s.box((w, 1.22, 0.07), DARK, 0.02, (0, y, -d / 2 + 0.04))
    s.box((w - 0.08, 1.14, 0.006), ("lit", (0.04, 0.07, 0.13), 0.9), 0, (0, y, -d / 2 + 0.078))
    z = -d / 2 + 0.084  # a planet, and its ring
    s.ball(0.36, ("lit", _pale(c, 0.25), 0.7), (0.32, y + 0.03, z), 16, 30, (1, 1, 0.02))
    s.lathe([(0.48, 0), (0.60, 0)], ("lit", (0.75, 0.68, 0.55), 0.8), 48, place((0.32, y + 0.03, z + 0.01), pitch=90,
                                                                                roll=18), squash=(1, 0.22))
    for i in range(34):
        s.box((0.012, 0.012, 0.002), ("lit", (0.9, 0.9, 1.0), 1.4), 0, (float(rng.uniform(-1, 1)) * w * 0.45,
                                                                        y + float(rng.uniform(-0.52, 0.52)), z))


def _holo(s, w, d, h, c, rng):
    r = w / 2
    s.lathe([(r * 0.8, 0), (r * 0.62, 0.25), (r * 0.62, 0.52), (r, 0.68), (r, 0.76), (r * 0.94, 0.79), (r * 0.86, 0.75),
             (0, 0.75)], DARK, 52)
    s.lathe([(r * 0.90, 0.795), (r * 0.95, 0.793)], ("lit", _pale(c, 0.5), 2.0), 52)
    s.disc(r * 0.84, ("lit", (0.06, 0.14, 0.24), 0.8), (0, 0.755, 0), sides=44)
    s.ball(0.075, ("lit", (1.0, 0.82, 0.45), 3.0), (0, 1.22, 0), 14, 22)
    for i, q in enumerate((0.17, 0.27, 0.39, 0.52)):
        m = place((0, 1.22, 0), pitch=8, roll=5)
        s.lathe([(q, 0), (q + 0.004, 0.002), (q + 0.008, 0)], ("lit", (0.35, 0.60, 0.85), 1.1), 52, m)
        a = i * 2.2
        p = (m @ (math.sin(a) * q, 0, math.cos(a) * q, 1))[:3]
        s.ball(0.020 + 0.010 * (i % 3), ("lit", ((0.8, 0.5, 0.4), (0.4, 0.7, 1.0), (0.9, 0.8, 0.5), (0.5, 0.9, 0.7))[i],
                                         1.6), tuple(p), 10, 14)


def _music(s, w, d, h, c, rng):
    s.box((w, h - 0.28, d - 0.03), WOOD, 0.03, (0, (h - 0.28) / 2, -0.015))
    s.box((w - 0.08, h - 0.40, 0.02), ("cloth", _pale(c, 0.1)), 0.006, (0, (h - 0.28) / 2, d / 2 - 0.02))
    for x in (-1, 1):
        for r, y in ((0.17, 0.34), (0.07, 0.68)):
            s.lathe([(r, 0), (r * 0.9, 0.015), (r * 0.3, -0.02), (0, 0.01)], DARK, 30,
                    place((x * w * 0.28, y, d / 2 - 0.005), pitch=90))
            s.lathe([(r, 0.0), (r + 0.015, 0.012), (r + 0.02, 0)], BRASS, 30, place((x * w * 0.28, y, d / 2 - 0.006),
                                                                                    pitch=90))
    y = h - 0.28
    s.lathe([(0.17, 0), (0.17, 0.02), (0, 0.022)], DARK, 40, place((-0.18, y + 0.03, 0)))
    s.lathe([(0.055, 0.022), (0, 0.024)], ("paint", c), 24, place((-0.18, y + 0.031, 0)))
    s.box((w * 0.8, 0.03, d * 0.8), DARK, 0.01, (0, y + 0.012, 0))
    s.tube([(0.10, y + 0.02, -0.12), (0.10, y + 0.08, -0.12), (-0.10, y + 0.065, 0.02)], 0.007, STEEL, 8)
    s.tube([(0.34, y, -0.05), (0.34, y + 0.10, -0.05)], 0.02, BRASS, 10)
    s.lathe([(0.02, 0), (0.05, 0.08), (0.15, 0.19), (0.17, 0.20)], BRASS, 32, place((0.34, y + 0.08, -0.05), pitch=25))


def _runner(s, w, d, h, c, rng):
    s.box((w - 0.14, 0.12, d), DARK, 0.03, (0, 0.10, 0))
    s.box((w - 0.32, 0.01, d - 0.24), ("rubber", (0.05, 0.05, 0.06)), 0.002, (0, 0.166, 0.06))
    for x in (-1, 1):
        s.box((0.07, 0.03, d - 0.12), STEEL, 0.01, (x * (w / 2 - 0.12), 0.17, 0.04))
        s.tube([(x * (w / 2 - 0.06), 0.10, -d / 2 + 0.22), (x * (w / 2 - 0.06), 1.12, -d / 2 + 0.10),
                (x * (w / 2 - 0.06), 1.0, 0.0)], 0.026, ("paint", c), 12)
    m = place((0, 1.18, -d / 2 + 0.12), pitch=28)
    s.box((w - 0.06, 0.04, 0.24), DARK, 0.015, matrix=m)
    s.box((w * 0.5, 0.006, 0.14), ("lit", (0.3, 0.9, 0.6), 0.9), 0, (0, 0.023, 0), matrix=m)


def _weights(s, w, d, h, c, rng):
    _pad(s, (0.30, 0.09, 1.15), ("cloth", c), (0, 0.46, 0.12), 0.035)
    for z in (-0.30, 0.56):
        s.box((0.36, 0.05, 0.06), STEEL, 0.01, (0, 0.03, z))
        s.box((0.06, 0.40, 0.06), STEEL, 0.01, (0, 0.23, z))
    for x in (-1, 1):
        s.tube([(x * 0.42, 0.0, -0.52), (x * 0.42, 1.05, -0.52), (x * 0.42, 1.09, -0.44)], 0.028, STEEL, 12)
        for i, r in enumerate((0.21, 0.19, 0.15)):
            s.lathe([(0, -0.02), (r, -0.02), (r, 0.02), (0, 0.02)], ("rubber", (0.07, 0.07, 0.08)) if i
                    else ("paint", c), 32,
                    place((x * (0.52 + 0.05 * i), 1.09, -0.45), roll=90))
    s.tube([(-w / 2, 1.09, -0.45), (w / 2, 1.09, -0.45)], 0.014, STEEL, 10)
    s.tube([(-0.42, 0.03, -0.52), (0.42, 0.03, -0.52)], 0.022, STEEL, 10)


def _arcade(s, w, d, h, c, rng):
    side = np.array([(-0.42, 0), (0.30, 0), (0.36, 0.85), (0.42, 0.98), (0.14, 1.12), (0.02, 1.55), (0.24, 1.62),
                     (0.24, 1.80), (-0.42, 1.80)])
    for x in (-1, 1):
        for q, look in ((0.0, ("paint", c)), (0.03, ("paint", c))):
            X = x * (w / 2 - q)
            m = side.mean(0)
            tri = [[(X, m[1], m[0]), (X, a[1], a[0]), (X, b[1], b[0])] for a, b in zip(side, np.roll(side, -1, 0))]
            if (x > 0) != (q > 0):
                tri = [t[::-1] for t in tri]
            for t in tri:
                n = np.cross(np.subtract(t[1], t[0]), np.subtract(t[2], t[0]))
                want = x * (1 if q == 0 else -1)
                t = t if n[0] * want > 0 else t[::-1]
                s.add(t, [(want, 0, 0)] * 3, look, [[0, 1, 2]])
    k = w / 2 - 0.03
    for (z0, y0), (z1, y1), look in zip(side, np.roll(side, -1, 0), (DARK, DARK, DARK, ("composite", (0.2, 0.2, 0.23)),
                                                                     DARK, DARK,
                                                                   ("lit", _pale(c, 0.4), 1.4), DARK, DARK)):
        s.quads([[(-k, y0, z0), (k, y0, z0), (k, y1, z1), (-k, y1, z1)]], look)
        s.quads([[(k, y0, z0), (-k, y0, z0), (-k, y1, z1), (k, y1, z1)]], look)
    m = place((0, 1.335, 0.088), pitch=-15.6)
    s.box((w - 0.16, 0.36, 0.006), ("lit", (0.05, 0.05, 0.12), 0.9), 0, matrix=m)
    for i in range(12):
        s.box((0.035, 0.028, 0.004), ("lit", ((1, 0.3, 0.4), (0.3, 1, 0.5), (0.4, 0.6, 1))[i // 4], 1.6), 0,
              ((i % 4 - 1.5) * 0.10, 0.12 - 0.07 * (i // 4), 0.005), matrix=m)
    s.box((0.06, 0.02, 0.004), ("lit", (1, 1, 1), 1.6), 0, (0.06, -0.14, 0.005), matrix=m)
    s.tube([(-0.16, 1.03, 0.30), (-0.16, 1.14, 0.32)], 0.008, STEEL, 8)
    s.ball(0.022, ("paint", (0.8, 0.1, 0.1)), (-0.16, 1.15, 0.32), 10, 14)
    for i in range(3):
        s.lathe([(0.020, 0), (0.020, 0.014), (0, 0.016)], ("lit", ((1, 0.8, 0.2), (0.3, 0.8, 1), (1, 0.3, 0.4))[i],
                                                           1.0), 14,
                place((0.04 + 0.07 * i, 1.052, 0.28), pitch=25))


def _lamp(s, w, d, h, c, rng):
    s.lathe([(0.17, 0), (0.17, 0.02), (0.03, 0.045), (0.012, 0.07), (0.012, h - 0.34)], BRASS, 28)
    s.lathe([(0.19, h - 0.36), (0.13, h - 0.02)], ("lit", _pale(c, 0.65), 1.3), 32)
    s.lathe([(0.13, h - 0.02), (0.19, h - 0.36)], WARM, 32)
    s.disc(0.13, WARM, (0, h - 0.025, 0), sides=28)


def _globe(s, w, d, h, c, rng):
    s.lathe([(0.13, 0), (0.14, 0.02), (0.08, 0.05), (0, 0.05)], WOOD, 28)
    s.ball(0.20, ("lit", _pale(c, 0.7), 1.6), (0, 0.24, 0), 20, 32)


def _fire(s, w, d, h, c, rng):
    st = ("rock", (0.44, 0.42, 0.40))
    for x in (-1, 1):
        s.box((0.38, h - 0.12, d), st, 0.03, (x * (w / 2 - 0.19), (h - 0.12) / 2, 0))
    s.box((w - 0.7, 0.42, d), st, 0.03, (0, h - 0.33, 0))
    s.box((w + 0.10, 0.10, d + 0.06), WOOD, 0.02, (0, h - 0.05, 0.02))
    s.box((w - 0.7, h - 0.5, 0.04), DARK, 0, (0, (h - 0.5) / 2, -d / 2 + 0.03))
    s.box((w - 0.7, 0.05, d - 0.04), DARK, 0.01, (0, 0.025, 0))
    for i in range(4):
        s.merge(Solid().lathe([(0, -0.28), (0.045, -0.28), (0.05, 0.28), (0, 0.28)], ("rock", (0.14, 0.09, 0.06)), 12),
                place((0.0, 0.09 + 0.05 * (i // 2), -0.06 + 0.10 * (i % 2)), yaw=-14 + 28 * (i % 2), roll=90))
    for i in range(9):
        x, q = (i - 4) * 0.075, 0.34 - 0.045 * abs(i - 4) + 0.06 * math.sin(i * 2.3)
        s.lathe([(0.02, 0), (0.05, q * 0.25), (0.03, q * 0.6), (0.0, q)], ("lit", (1.0, 0.36 + 0.06 * (i % 3), 0.08),
                                                                           2.6), 10,
                place((x, 0.12, -0.02 + 0.03 * (i % 2))))
    s.lathe([(0.05, 0), (0.07, 0.10), (0.03, 0.2), (0, 0.19)], ("paint", c), 22, place((-0.6, h, 0)))
    s.ball(0.07, BRASS, (0.55, h + 0.07, 0), 14, 20)


def _tub(s, r, h, c):
    s.lathe([(r * 0.72, 0), (r * 0.98, h * 0.9), (r, h), (r * 0.9, h), (r * 0.86, h * 0.86), (0, h * 0.86)],
            ("paint", _pale(c, 0.35)), 36)
    s.disc(r * 0.86, ("rock", (0.17, 0.12, 0.08)), (0, h * 0.87, 0), sides=30)


def _green(s, kind, seed, size, at, yaw=0.0):
    from . import wild
    s.merge(wild.plant(kind, seed, ((0.17, 0.38, 0.14), (0.30, 0.22, 0.15)), size, 0.8), place(at, yaw=yaw))


def _fern(s, w, d, h, c, rng):
    _tub(s, 0.21, 0.36, c)
    _green(s, "fern", 3, 0.70, (0, 0.31, 0))


def _tree(s, w, d, h, c, rng):
    _tub(s, 0.32, 0.50, c)
    _green(s, "tree", 5, 1.90, (0, 0.42, 0))


def _planter(s, w, d, h, c, rng):
    s.box((w, 0.45, d), ("paint", _pale(c, 0.35)), 0.03, (0, 0.225, 0))
    s.box((w - 0.08, 0.02, d - 0.08), ("rock", (0.17, 0.12, 0.08)), 0, (0, 0.452, 0))
    for i in range(7):
        _green(s, ("fern", "grass", "bulb")[i % 3], i, 0.42 + 0.05 * (i % 3),
               ((i - 3) * w * 0.13, 0.44, 0.05 * (i % 2) - 0.03), 50 * i)


def _tank(s, w, d, h, c, rng, low=0.62):
    s.box((w, low, d), WOOD if low > 0.3 else DARK, 0.02, (0, low / 2, 0))
    s.box((w, 0.07, d), DARK, 0.01, (0, h - 0.035, 0))
    s.box((w - 0.08, 0.02, d - 0.06), ("lit", (0.75, 0.92, 1.0), 2.2), 0, (0, h - 0.08, 0))
    s.box((w - 0.05, 0.05, d - 0.05), ("rock", (0.66, 0.58, 0.42)), 0.01, (0, low + 0.025, 0))
    s.box((w - 0.03, h - low - 0.08, d * 0.03), ("lit", (0.05, 0.22, 0.34), 0.8), 0,
          (0, (h + low) / 2 - 0.03, -d / 2 + 0.03))
    big = h - low - 0.2
    for i in range(int(w * 5)):
        x = (float(rng.random()) - 0.5) * (w - 0.2)
        if i % 3 == 0:
            s.ball(float(rng.uniform(0.04, 0.09)), ("rock", (0.36, 0.32, 0.34)), (x, low + 0.06, 0.0), 8, 12,
                   (1.2, 0.8, 1))
        else:
            t = np.linspace(0, 1, 8)
            q = big * float(rng.uniform(0.4, 0.9))
            s.tube(np.stack([x + 0.04 * np.sin(t * 5 + i), low + 0.04 + t * q, 0 * t - d * 0.12], -1),
                   0.014 * (1.1 - t),
                   ("plant", (0.16, 0.44, 0.20)), 6)
    for i in range(int(w * 6)):
        hue = ((1.0, 0.45, 0.10), (0.95, 0.80, 0.25), (0.35, 0.55, 1.0), (0.9, 0.3, 0.5))[i % 4]
        e = 1 if i % 2 else -1
        p = np.array([(float(rng.random()) - 0.5) * (w - 0.4), low + 0.16 + float(rng.random()) * big * 0.85,
                      (float(rng.random()) - 0.5) * d * 0.4])
        s.ball(0.045, ("lit", hue, 0.7), tuple(p), 8, 12, (1.5, 0.75, 0.4))
        s.quads([[tuple(p + (-e * 0.055, 0, 0)), tuple(p + (-e * 0.11, 0.035, 0)), tuple(p + (-e * 0.095, 0, 0)),
                  tuple(p + (-e * 0.11, -0.035, 0))]],
                ("lit", hue, 0.7))
        s.quads([[tuple(p + (-e * 0.055, 0, 0)), tuple(p + (-e * 0.11, -0.035, 0)), tuple(p + (-e * 0.095, 0, 0)),
                  tuple(p + (-e * 0.11, 0.035, 0))]],
                ("lit", hue, 0.7))
    y0, y1 = low, h - 0.07
    X, Z = w / 2 - 0.01, d / 2 - 0.01
    g = ("glass", (0.25, 0.50, 0.60), 0.08)
    s.quads([[(-X, y0, Z), (X, y0, Z), (X, y1, Z), (-X, y1, Z)], [(X, y0, Z), (X, y0, -Z), (X, y1, -Z), (X, y1, Z)],
             [(-X, y0, -Z), (-X, y0, Z), (-X, y1, Z), (-X, y1, -Z)], [(X, y0, -Z), (-X, y0, -Z), (-X, y1, -Z),
                                                                      (X, y1, -Z)]], g)
    s.boxes([(x * X, (y0 + y1) / 2, z * Z) for x in (-1, 1) for z in (-1, 1)], [(0.03, y1 - y0, 0.03)] * 4, DARK, 0.004)


def _water_wall(s, w, d, h, c, rng):
    _tank(s, w, d, h, c, rng, 0.22)


def _rug(s, w, d, h, c, rng):
    for k, look in ((1.0, _pale(c, 0.05)), (0.90, _pale(c, 0.55)), (0.84, c)):
        s.box((w * k, 0.012 + 0.004 * (k < 1) + 0.004 * (k < 0.9), d - w * (1 - k)), ("cloth", look), 0.003,
              (0, 0.008, 0))
    for i in range(5):
        m = place(((i - 2) * w * 0.15, 0.0205, 0), yaw=45)
        s.box((w * 0.07, 0.003, w * 0.07), ("cloth", _pale(c, 0.55)), 0, matrix=m)


def _round_rug(s, w, d, h, c, rng):
    for i, k in enumerate((1.0, 0.82, 0.74, 0.40, 0.32)):
        s.lathe([(w / 2 * k, 0), (w / 2 * k, 0.012 + 0.002 * i), (0, 0.012 + 0.002 * i)],
                ("cloth", _pale(c, 0.5) if i % 2 else c), 56)


def _picture(s, w, d, h, c, rng):
    y = h - 0.45
    s.box((w, 0.90, 0.04), WOOD, 0.012, (0, y, -d / 2 + 0.02))
    z = -d / 2 + 0.042
    s.box((w - 0.10, 0.80, 0.004), ("paint", _pale(c, 0.55)), 0, (0, y, z))
    s.ball(0.12, ("paint", (0.86, 0.50, 0.22)), (0.24, y + 0.16, z + 0.003), 8, 28, (1, 1, 0.01))  # a sun, over hills
    for i in range(3):
        x = np.linspace(-1, 1, 25)
        top = y - 0.02 - 0.12 * i + 0.09 * np.sin(x * (2.4 + i) + i * 2) + 0.03 * np.sin(x * 7 + i)
        P = np.stack([np.stack([x * (w / 2 - 0.05), v, np.full(25, z + 0.004 + 0.001 * i)], -1)
                      for v in (top, np.full(25, y - 0.40))])
        s.grid(P, ("paint", tuple(v * (0.9 - 0.25 * i) for v in c)))
        s.grid(P[:, ::-1], ("paint", tuple(v * (0.9 - 0.25 * i) for v in c)))


def _statue(s, w, d, h, c, rng):
    s.box((w - 0.04, 0.55, d - 0.04), ("rock", (0.20, 0.20, 0.22)), 0.03, (0, 0.275, 0))
    look = ("rock", (0.80, 0.78, 0.73))
    t = np.linspace(0, 1, 40)
    for k in range(3):  # three strands that climb round one another
        a = t * math.pi * 2.6 + k * 2.094
        r = 0.20 * np.sin(np.clip(t * 0.92 + 0.10, 0, 1) * math.pi)**0.8
        s.tube(np.stack([np.sin(a) * r, 0.55 + t * (h - 0.62), np.cos(a) * r], -1), 0.055 * (1.15 - 0.75 * t), look, 14)
    s.ball(0.07, BRASS, (0, h - 0.40, 0), 16, 24)


def _model_ship(s, w, d, h, c, rng):
    from . import hulls
    s.box((w - 0.1, 0.75, d - 0.06), WOOD, 0.02, (0, 0.375, 0))
    s.box((w, 0.04, d), WOOD, 0.012, (0, 0.77, 0))
    m = hulls.make("cruiser", "league", 2, 0.2)
    s.merge(m.body, place((0, 1.12, 0), yaw=90, roll=0, pitch=-5, size=(w - 0.08) / m.long))
    s.tube([(0, 0.79, 0), (0, 1.09, 0)], 0.010, BRASS, 8)
    s.box((0.24, 0.06, 0.008), BRASS, 0.002, (0, 0.62, d / 2 - 0.025))


def _relic(s, w, d, h, c, rng):
    from . import wild
    s.box((w - 0.04, 0.85, d - 0.04), DARK, 0.03, (0, 0.425, 0))
    s.box((w, 0.05, d), BRASS, 0.012, (0, 0.875, 0))
    s.disc(0.24, ("lit", _pale(c, 0.6), 1.8), (0, 0.903, 0), sides=32)
    s.merge(wild.plant("crystal", 4, (_pale(c, 0.3), (0.3, 0.3, 0.35)), 0.46, 0.8), place((0, 0.91, 0)))
    X, y0, y1 = w / 2 - 0.05, 0.90, h - 0.04
    g = ("glass", (0.45, 0.55, 0.58), 0.05)
    s.quads([[(-X, y0, X), (X, y0, X), (X, y1, X), (-X, y1, X)], [(X, y0, X), (X, y0, -X), (X, y1, -X), (X, y1, X)],
             [(-X, y0, -X), (-X, y0, X), (-X, y1, X), (-X, y1, -X)], [(X, y0, -X), (-X, y0, -X), (-X, y1, -X),
                                                                      (X, y1, -X)]], g)
    s.box((w - 0.06, 0.04, d - 0.06), BRASS, 0.01, (0, h - 0.02, 0))


_HOW = {"double bed": _bed, "aquarium wall": _water_wall}
_made = {}


def make(kind, colour=(0.36, 0.37, 0.40), detail=1.0):
    """See the module doc; the same one each time for the same words."""
    if kind not in CATALOGUE:
        raise ValueError(f"unknown furniture {kind!r}: use one of {list(CATALOGUE)}")
    key = kind, tuple(round(float(v), 3) for v in colour)
    if key not in _made:
        s = Solid()
        w, d, h = CATALOGUE[kind][2:5]
        (_HOW.get(kind) or globals()["_" + kind.replace(" ", "_")])(s, w, d, h, key[1], rng_for("hifi-furnish", kind))
        _made[key] = s
    return _made[key]


__all__ = ["make"]
