"""Cyber cities in high detail, for procibattle.cybercity: what stands on each cell, and the city from far off.

    b = city.block("towers", 2, detail=1.0)      # a Built: .body (a geo.Solid), .lights, .lamps; a cell's own axes,
                                                 #   its half of the street included. detail: 1, 0.5 or 0.2
    s = city.quarter(c, 2, 3)                    # a Solid of 3 x 3 cells of a cybercity.City from far off, in its axes
    s = city.avenues(c)                          # what lies between the cells where the streets are wide
    city.quarters(c)                             # [(i, j)] there are

.lights: [(at, colour, how fast it blinks)], for glows; .lamps: [(at, colour, reach)], lamps for the ground by them.
Blocks are to be shared between the cells that have them, turned by quarters. Designs and signs are invented; no signs
have lettering or anything like it. Everything's in metres."""
import math
from functools import lru_cache

import numpy as np

from .. import cybercity as rules
from ..cybercity import TIERS
from ..noise import rng_for
from . import wild
from .geo import Solid, place

LOT, CELL, ROAD, WALK, KERB = rules.LOT, rules.CELL, rules.ROAD, rules.WALK, rules.KERB
NEON = {"rose": (1.0, 0.16, 0.42), "cyan": (0.10, 0.85, 1.0), "amber": (1.0, 0.55, 0.10), "lime": (0.45, 1.0, 0.25),
        "violet": (0.60, 0.25, 1.0), "white": (0.95, 0.97, 1.0), "red": (1.0, 0.10, 0.07), "blue": (0.12, 0.35, 1.0)}
SIGNS = {"guns": "red", "outfit": "violet", "parts": "cyan", "food": "amber", "bar": "rose", "cars": "lime",
         "gear": "white", "home": "amber", "villa": "amber", "clinic": "white", "police": "blue", "office": "cyan",
         "mega": "cyan"}  # each trade has its light, so one learns to read a street
ASPHALT, PAVING = ("rubber", (0.13, 0.132, 0.14)), ("concrete", (0.42, 0.42, 0.43))
STONE, STEEL = ("concrete", (0.46, 0.45, 0.43)), ("metal", (0.55, 0.57, 0.60))
DARK = "composite", (0.11, 0.115, 0.13)
WATER, LAWN = ("glass", (0.045, 0.12, 0.13)), ("plant", (0.13, 0.24, 0.07))
PAINTLINE = ("lit", (0.62, 0.62, 0.58), 0.05)
LEAVES = ((0.18, 0.33, 0.10), (0.30, 0.22, 0.15)), ((0.30, 0.40, 0.12), (0.36, 0.28, 0.20))


class Built:
    """What block() gives (see the module doc)."""

    def __init__(self, kind, var, detail):
        self.kind, self.var, self.detail = kind, var, detail
        self.body, self.lights, self.lamps = Solid(), [], []
        self.rng = rng_for("hifi-city", kind, var)

    def hue(self, *names):
        n = names or tuple(NEON)[:5]
        return NEON[n[int(self.rng.integers(len(n)))]]


# ------------------------------------------------------------------------------------------------- pieces
def _windows(colour=(0.20, 0.23, 0.28), glow=0.55):
    return "windows", tuple(min(1.0, 2.3 * c) for c in colour), glow  # (its walls are the darker part of it)


def _ring(b, x, z, w, d, y, h, out, look, bevel=0.0):
    """A ledge round a box, standing `out` from it."""
    b.boxes([(x, y, z + d / 2 + out / 2), (x, y, z - d / 2 - out / 2), (x + w / 2 + out / 2, y, z),
             (x - w / 2 - out / 2, y, z)],
            [(w + 2 * out, h, out), (w + 2 * out, h, out), (out, h, d), (out, h, d)], look, bevel)


def _posts(b, x, z, w, d, y0, y1, every, size, look, out=0.0):
    """Uprights down all four sides of a box."""
    at, sizes = [], []
    for n, a in ((w, 0), (d, 1)):
        k = max(1, round(n / every))
        for i in range(k + 1):
            t = -n / 2 + n * i / k
            for e in (-1, 1):
                q = (t, e * (d / 2 + out)) if a == 0 else (e * (w / 2 + out), t)
                at.append((x + q[0], (y0 + y1) / 2, z + q[1]))
                sizes.append((size, y1 - y0, size))
    b.boxes(at, sizes, look)


def _sign(s, x, y, z, w, h, side, hue, r):
    """A lit panel, with a pattern that says nothing: bars, rings, a wave."""
    m = place((x, y, z), yaw=90.0 * side)
    s.body.box((w + 0.5, h + 0.5, 0.35), DARK, 0.06, (0, 0, 0.10), matrix=m)
    s.body.box((w, h, 0.06), ("lit", tuple(0.16 * c for c in hue), 0.5), 0, (0, 0, 0.30), matrix=m)
    lit = ("lit", hue, 2.4)
    kind = int(r.integers(4))
    if kind == 0:  # a stack of bars, like a level
        n = max(3, int(max(w, h) / 1.1))
        for i in range(n):
            t = (i + 0.5) / n - 0.5
            q = 0.35 + 0.6 * abs(math.sin(i * 1.7 + 1.0))
            size, at = ((w * q, h / n * 0.5, 0.05), (0, t * h, 0.36)) if h >= w else (
                (w / n * 0.5, h * q, 0.05), (t * w, 0, 0.36))
            s.body.box(size, lit, 0, at, matrix=m)
    elif kind == 1:  # rings
        q = min(w, h) * 0.42
        for k in range(max(1, int(max(w, h) / (2.3 * q)))):
            t = (k + 0.5) * 2.3 * q - max(w, h) / 2 + (max(w, h) % (2.3 * q)) / 2
            c = m @ place((0, t, 0.33) if h >= w else (t, 0, 0.33), pitch=90)
            for a, e in ((q, q * 0.80), (q * 0.52, q * 0.30)):
                s.body.lathe([(e, 0.0), (e, 0.05), (a, 0.05), (a, 0.0)], lit, 24, c)
    elif kind == 2:  # a wave
        t = np.linspace(-0.46, 0.46, 28)
        p = np.stack([t * w, np.sin(t * 9) * h * 0.30, 0 * t + 0.36], -1) if w > h else \
            np.stack([np.sin(t * 9) * w * 0.30, t * h, 0 * t + 0.36], -1)
        s.body.tube(p @ m[:3, :3].T + m[:3, 3], min(w, h) * 0.05, lit, 6)
    else:  # a leaf of slanted strips
        for i in range(5):
            s.body.box((w * 0.12, h * (0.9 - 0.13 * abs(i - 2)), 0.05), lit, 0, ((i - 2) * w * 0.18, 0, 0.36),
                       matrix=m)


def _roof(s, x, z, w, d, y, r, big=True):
    """What's on a roof: a parapet, plant rooms, fans, pipes, tanks and masts."""
    b = s.body
    _ring(b, x, z, w - 0.8, d - 0.8, y + 0.45, 1.1, 0.4, DARK)
    if s.detail < 0.9:
        b.box((w * 0.4, 3.0, d * 0.4), STEEL, 0, (x, y + 1.5, z))
        return
    n = 2 if min(w, d) < 20 else 4
    for i in range(n):
        q = float(r.uniform(2.5, min(w, d) * 0.28)), float(r.uniform(1.6, 3.8)), float(r.uniform(2.5, min(w, d) * 0.28))
        at = x + float(r.uniform(-0.3, 0.3)) * w, y + q[1] / 2, z + float(r.uniform(-0.3, 0.3)) * d
        b.box(q, ("paint", (0.34, 0.35, 0.37)) if i % 2 else STEEL, 0.08, at)
        b.box((q[0] * 0.8, q[1] * 0.4, q[2] + 0.06), ("grille", (0.18, 0.18, 0.2)), 0, at)
        b.lathe([(q[0] * 0.22, 0), (q[0] * 0.24, 0.5), (q[0] * 0.18, 0.5), (q[0] * 0.17, 0.1), (0, 0.1)], DARK, 12,
                place((at[0], y + q[1], at[2])))
    p = [(x - w * 0.42, y + 0.5, z - d * 0.4), (x - w * 0.42, y + 0.5, z + d * 0.3),
         (x + w * 0.1, y + 0.5, z + d * 0.3)]
    b.tube(p, 0.22, ("metal", (0.45, 0.33, 0.22)), 8)
    if big:
        h = float(r.uniform(8, 20))
        at = x + w * 0.3, z - d * 0.3
        b.lathe([(0.35, y), (0.28, y + h * 0.5), (0.10, y + h), (0, y + h)], STEEL, 8, place((at[0], 0, at[1])))
        for k in (0.45, 0.7):
            b.box((2.2, 0.14, 0.14), STEEL, 0, (at[0], y + h * k, at[1]))
        s.lights.append(((at[0], y + h, at[1]), NEON["red"], 1.0))


def _entrance(s, what, x, z, yaw):
    """A way in: a lit frame, glass doors, a canopy, and the trade's light over it."""
    m, b, hue = place((x, 0, z), yaw=yaw), s.body, NEON[SIGNS[what]]
    big = what in ("mega", "clinic", "police", "office")
    w, h = (5.6, 4.2) if big else (2.6, 2.9)
    b.box((w + 0.8, h + 0.5, 0.5), DARK, 0.05, (0, h / 2 + 0.25, 0.10), matrix=m)
    b.box((w, h, 0.10), ("glass", (0.10, 0.16, 0.20)), 0, (0, h / 2, 0.38), matrix=m)
    b.box((w * 0.96, 0.10, 0.08), ("lit", (1.0, 0.86, 0.62), 1.6), 0, (0, h - 0.14, 0.44), matrix=m)
    for e in (-1, 1):
        b.box((0.12, h, 0.12), ("lit", hue, 2.6), 0.02, (e * (w / 2 + 0.16), h / 2, 0.40), matrix=m)
        b.box((0.06, h, 0.06), STEEL, 0, (e * 0.05, h / 2, 0.46), matrix=m)
    b.box((w + 2.0, 0.22, 2.2), STEEL, 0.05, (0, h + 0.62, 1.10), matrix=m)
    b.box((w + 1.8, 0.05, 0.10), ("lit", hue, 2.2), 0, (0, h + 0.55, 2.16), matrix=m)
    b.box((w + 1.6, 0.06, 2.0), ("concrete", (0.26, 0.26, 0.28)), 0, (0, KERB + 0.03, 1.2), matrix=m)
    p = m @ (0, h - 0.4, 1.8, 1)
    s.lamps.append((tuple(map(float, p[:3])), tuple(0.5 + 0.5 * c for c in hue), 9.0))
    if s.detail > 0.9 and not big:
        _sign(s, *(m @ (w / 2 + 1.2, h + 2.6, 0.3, 1))[:3], 1.1, 3.4, round(yaw / 90) % 4, hue, s.rng)


def _shopfront(s, x, z, w, side, hue, r):
    """Glass, goods behind it, an awning and a lit board."""
    m, b = place((x, 0, z), yaw=90.0 * side), s.body
    b.box((w, 3.6, 0.12), ("lit", (0.36, 0.30, 0.22), 0.45), 0, (0, 1.95, 0.05), matrix=m)
    b.box((w, 0.5, 0.3), DARK, 0.03, (0, 0.25, 0.08), matrix=m)
    n = max(1, int(w / 2.6))
    for i in range(n + 1):
        b.box((0.12, 3.6, 0.2), STEEL, 0, (-w / 2 + w * i / n, 1.95, 0.08), matrix=m)
    if s.detail > 0.9:
        for i in range(n):  # what's in the window, lit from below
            t = -w / 2 + w * (i + 0.5) / n
            at, size, tint = [], [], []
            for y in (0.62, 1.32, 2.02):  # shelves
                b.box((2.1, 0.05, 0.10), ("lit", (1.0, 0.85, 0.6), 1.0), 0, (t, y, 0.13), matrix=m)
                for j in range(7):
                    k = float(r.uniform(0.18, 0.52))
                    at.append((t - 0.9 + 0.3 * j, y + 0.03 + k / 2, 0.14))
                    size.append((float(r.uniform(0.12, 0.25)), k, 0.08))
                    c = 0.15 + 0.5 * float(r.random())
                    tint.append([c * (0.6 + 0.5 * h) for h in (hue if j % 3 else (0.7, 0.65, 0.55))])
            b.boxes(at, size, ("paint", (0.5, 0.5, 0.5)), 0.01, matrix=m, tint=tint)
    b.box((w, 0.9, 0.4), ("lit", tuple(0.10 + 0.25 * c for c in hue), 0.7), 0.03, (0, 4.2, 0.15), matrix=m)
    b.box((w * 0.9, 0.09, 0.08), ("lit", hue, 2.6), 0, (0, 4.52, 0.38), matrix=m)
    b.box((w * 0.9, 0.09, 0.08), ("lit", hue, 2.6), 0, (0, 3.88, 0.38), matrix=m)
    b.box((w, 0.08, 1.5), ("cloth", tuple(0.12 + 0.35 * c for c in hue)), 0, (0, 3.62, 0.80), (1.0, 1.0), matrix=m)


# ------------------------------------------------------------------------------------------------- buildings
def _tower(s, q, r):
    b, near = s.body, s.detail > 0.9
    x, z, w, d = q.x, q.z, q.w, q.d
    y0, y1 = q.y, q.y + q.h
    kind = int(r.integers(3)) if q.h > 60 else 0
    hue = s.hue("rose", "cyan", "amber", "violet", "white")
    tone = [(0.17, 0.20, 0.26), (0.24, 0.23, 0.24), (0.13, 0.19, 0.21), (0.27, 0.22, 0.18)][int(r.integers(4))]
    skin, ledge = _windows(tone), ("composite", tuple(1.1 * c for c in tone))
    steps = [(y0, 1.0), (y0 + q.h * 0.62, 0.84), (y0 + q.h * 0.86, 0.62)] if q.h > 60 else [(y0, 1.0)]
    for i, (y, k) in enumerate(steps):
        top = steps[i + 1][0] if i + 1 < len(steps) else y1
        a, c = w * k - 0.6, d * k - 0.6
        if kind == 1 and q.h > 60:  # with its corners cut off
            n = 8
            t = math.cos(math.pi / n)
            b.lathe([(a / 2 / t, y), (a / 2 / t, top)], skin, n, place((x, 0, z), yaw=180 / n), squash=(1.0, c / a))
            b.lathe([(a / 2 / t, top), (0, top + 0.05)], DARK, n, place((x, 0, z), yaw=180 / n), squash=(1.0, c / a))
            if s.detail > 0.4:
                for h in np.arange(y + 12, top - 2, 12.0 if near else 24.0):
                    b.lathe([(a / 2 / t, h - 0.3), (a / 2 / t + 0.6, h - 0.3), (a / 2 / t + 0.6, h + 0.3),
                             (a / 2 / t, h + 0.3)], ledge, n, place((x, 0, z), yaw=180 / n), squash=(1.0, c / a))
        else:
            b.box((a, top - y, c), skin, 0, (x, (y + top) / 2, z))
            if s.detail > 0.4:
                at = np.arange(y + 12, top - 2, 12.0 if near else 24.0)
                for h in at:
                    _ring(b, x, z, a, c, h, 0.7, 0.45, ledge)
                _posts(b, x, z, a, c, y, top, (6.0 if near else 15.0) if kind == 0 else a / 2, 0.55, ledge, 0.15)
            if kind == 2:  # a slot of light down each face
                for e in (-1, 1):
                    b.box((1.0, (top - y) * 0.94, 0.3), ("lit", hue, 1.5), 0, (x + a * 0.18, (y + top) / 2,
                                                                                z + e * (c / 2 + 0.2)))
                    b.box((0.3, (top - y) * 0.94, 1.0), ("lit", hue, 1.5), 0, (x + e * (a / 2 + 0.2), (y + top) / 2,
                                                                                z + c * 0.18))
        for h, tall, out, look in ((top, 1.6, 0.6, DARK), (y + 1.5, 0.35, 0.3, ("lit", hue, 2.0)))[:1 + (i > 0)]:
            if kind == 1 and q.h > 60:
                b.lathe([(a / 2 / t, h - tall / 2), (a / 2 / t + out, h - tall / 2), (a / 2 / t + out, h + tall / 2),
                         (a / 2 / t - 0.4, h + tall / 2), (a / 2 / t - 0.4, h - tall / 2)], look, n,
                        place((x, 0, z), yaw=180 / n), squash=(1.0, c / a))
            else:
                _ring(b, x, z, a, c, h, tall, out, look)
    k = steps[-1][1]
    _roof(s, x, z, w * k, d * k, y1, r, q.h > 60)
    if y0 < 3 and near:  # the ground floor: columns, and glass behind them
        _ring(b, x, z, w - 0.6, d - 0.6, 5.2, 0.7, 0.9, STEEL)
        _posts(b, x, z, w - 0.6, d - 0.6, 0, 5.0, 5.0, 0.7, STONE, 0.4)
    if near and q.h > 60:  # and signs up its corners
        side = int(r.integers(4))
        dx, dz = ((0, d / 2), (w / 2, 0), (0, -d / 2), (-w / 2, 0))[side]
        _sign(s, x + dx, y0 + 26 + float(r.uniform(0, 24)), z + dz, 5.0, 16.0, side, s.hue(), r)


def _podium(s, q, r):
    b = s.body
    b.box((q.w - 1, q.h, q.d - 1), _windows((0.22, 0.22, 0.25), 0.7), 0, (q.x, q.h / 2, q.z))
    _ring(b, q.x, q.z, q.w - 1, q.d - 1, q.h - 0.5, 1.2, 0.7, STEEL)
    _ring(b, q.x, q.z, q.w - 1, q.d - 1, 4.6, 0.5, 1.6, DARK)
    if s.detail > 0.4:
        _posts(b, q.x, q.z, q.w - 1, q.d - 1, 0, q.h - 1, 9.0, 0.8, STONE, 0.3)
    b.box((q.w - 1.2, 0.3, q.d - 1.2), ("concrete", (0.28, 0.28, 0.30)), 0, (q.x, q.h, q.z))
    if s.detail > 0.9:  # a garden on top of it
        for i in range(8):
            a = i * 0.785 + 0.4
            x, z = q.x + math.cos(a) * q.w * 0.42, q.z + math.sin(a) * q.d * 0.42
            b.box((4.0, 0.9, 2.0), STONE, 0.05, (x, q.h + 0.5, z))
            b.box((3.6, 0.5, 1.6), LAWN, 0.2, (x, q.h + 1.1, z))


def _flats(s, q, r):
    """Concrete, balconies, and what people hang on them."""
    b, near = s.body, s.detail > 0.9
    tone = [(0.36, 0.33, 0.30), (0.30, 0.32, 0.34), (0.40, 0.31, 0.24), (0.27, 0.30, 0.27)][int(r.integers(4))]
    wall, trim = ("concrete", tone), ("concrete", tuple(0.72 * c for c in tone))
    x, z, w, d, h = q.x, q.z, q.w - 2.4, q.d - 2.4, q.h
    if s.detail < 0.4:
        b.box((q.w - 1, h, q.d - 1), _windows(tone, 0.6), 0, (x, h / 2, z))
        b.box((w, 0.4, d), DARK, 0, (x, h, z))
        return
    b.box((w, h, d), _windows(tuple(0.8 * c for c in tone), 0.7), 0, (x, h / 2, z))
    b.box((w - 1, 0.5, d - 1), DARK, 0, (x, h, z))
    floors = int(h / 3)
    for f in range(1, floors + 1):  # slabs
        if near or f % 3 == 0:
            _ring(b, x, z, w, d, f * 3.0, 0.32, 0.55, trim)
    _posts(b, x, z, w, d, 0, h, 7.5, 0.7, wall, 0.2)
    out, hung, lit, units = ([], []), ([], []), ([], []), ([], [])
    long = w > d
    n = int((w if long else d) / 3.75)
    if near:
        for f in range(1, floors):
            for i in range(n):
                for e in (-1, 1):
                    t = -(w if long else d) / 2 + (i + 0.5) * (w if long else d) / n
                    u = float(r.random())
                    y = f * 3.0

                    def at(k, high, wide, tall, deep, to):
                        off = e * ((d if long else w) / 2 + k)
                        to[0].append((x + t, y + high, z + off) if long else (x + off, y + high, z + t))
                        to[1].append((wide, tall, deep) if long else (deep, tall, wide))
                    if u < 0.42:  # a balcony
                        at(0.75, 0.10, 3.0, 0.14, 1.3, out)
                        at(1.38, 0.62, 3.0, 0.95, 0.06, out)
                        if u < 0.14:
                            at(1.0, 0.9, 1.6, 0.9, 0.05, hung)
                    elif u < 0.60:
                        at(0.45, 0.6, 0.9, 0.7, 0.5, units)
                    elif u < 0.68:
                        at(0.12, 1.4, 1.5, 1.3, 0.08, lit)
        b.boxes(*out, trim)
        k = np.array([NEON[v] for v in ("rose", "amber", "cyan", "white")])
        b.boxes(*hung, ("cloth", (0.5, 0.4, 0.4)), tint=0.2 + 0.4 * k[r.integers(0, 4, len(hung[0]))])
        b.boxes(*units, ("grille", (0.42, 0.43, 0.42)), 0.04)
        b.boxes(*lit, ("lit", (1.0, 0.72, 0.38), 1.1))
        for e in (-1, 1):  # pipes up an end
            p = x + e * (w / 2 + 0.7), z + d * 0.3
            b.tube([(p[0], 0, p[1]), (p[0], h - 1, p[1])], 0.16, ("metal", (0.42, 0.30, 0.22)), 6)
    _roof(s, x, z, w, d, h, r, False)
    if near:
        b.lathe([(1.7, 0), (1.7, 3.2), (1.2, 3.9), (0, 4.2)], ("metal", (0.36, 0.26, 0.20)), 18,
                place((x + w * 0.3, h + 0.8, z)))
        side = int(r.integers(4))
        dx, dz = ((0, d / 2 + 1.0), (w / 2 + 1.0, 0), (0, -d / 2 - 1.0), (-w / 2 - 1.0, 0))[side]
        _sign(s, x + dx, h * 0.6, z + dz, 2.2, min(9.0, h * 0.3), side, s.hue(), r)


def _stack(s, q, r):
    """Flats that were put on one another, a boxful at a time."""
    if s.detail < 0.4:
        s.body.box((q.w - 2, q.h, q.d - 2), _windows((0.30, 0.27, 0.26), 0.7), 0, (q.x, q.h / 2, q.z))
        return
    b, y, i = s.body, 0.0, 0
    b.box((q.w * 0.5, q.h, q.d * 0.5), STONE, 0, (q.x, q.h / 2, q.z))
    tones = [(0.34, 0.36, 0.40), (0.42, 0.27, 0.20), (0.22, 0.32, 0.35), (0.42, 0.39, 0.33)]
    while y < q.h - 3:
        h = min(q.h - y, float(r.choice([6.0, 9.0, 12.0])))
        a, c = q.w * float(r.uniform(0.76, 0.97)), q.d * float(r.uniform(0.76, 0.97))
        dx, dz = (float(r.uniform(-0.5, 0.5)) * (n - k) for n, k in ((q.w, a), (q.d, c)))
        t = tones[int(r.integers(4))]
        x, z = q.x + dx, q.z + dz
        b.box((a, h - 0.5, c), _windows(t, 0.8), 0, (x, y + h / 2, z))
        b.box((a + 0.3, 0.5, c + 0.3), ("concrete", tuple(0.6 * v for v in t)), 0, (x, y + 0.25, z))
        if s.detail > 0.9:
            _posts(b, x, z, a, c, y, y + h, a / 3, 0.5, ("metal", tuple(0.55 * v for v in t)), 0.1)
            for k in range(3):
                side = int(r.integers(4))
                f = y + 3.0 * int(r.integers(0, int(h / 3)))
                w, u = (a, c) if side % 2 == 0 else (c, a)
                m = place((x, f, z), yaw=90.0 * side)
                p = float(r.uniform(-0.3, 0.3)) * w, 0.0, u / 2
                b.box((3.4, 0.14, 1.6), STEEL, 0, (p[0], 0.7, p[2] + 0.8), matrix=m)
                b.box((3.4, 0.9, 0.06), ("grille", (0.3, 0.3, 0.32)), 0, (p[0], 1.2, p[2] + 1.58), matrix=m)
            if i % 2:
                _ring(b, x, z, a, c, y + h - 0.6, 0.16, 0.16, ("lit", s.hue(), 1.8))
        y, i = y + h, i + 1
    _roof(s, q.x, q.z, q.w * 0.76, q.d * 0.76, q.h, r, True)
    if s.detail > 0.9:
        _sign(s, q.x, q.h * 0.55, q.z + q.d / 2 - 0.2, 3.4, 12.0, 0, s.hue(), r)


def _slab(s, q, r):
    b = s.body
    tone = (0.21, 0.24, 0.27) if s.kind != "clinic" else (0.50, 0.53, 0.54)
    b.box((q.w - 0.8, q.h, q.d - 0.8), _windows(tone, 0.7), 0, (q.x, q.y + q.h / 2, q.z))
    if s.detail > 0.4:
        for y in np.arange(q.y + 6, q.y + q.h, 6.0 if s.detail > 0.9 else 18.0):
            _ring(b, q.x, q.z, q.w - 0.8, q.d - 0.8, y, 0.5, 0.5, STEEL)
        for e in (-1, 1):
            b.box((1.2, q.h + 3, q.d + 0.4), STONE, 0.1, (q.x + e * (q.w / 2 - 0.4), q.y + q.h / 2 + 1.5, q.z))
    _roof(s, q.x, q.z, q.w - 3, q.d - 2, q.y + q.h, r, q.h > 40)


def _shops(s, q, r):
    b, near = s.body, s.detail > 0.9
    tone = [(0.33, 0.28, 0.25), (0.25, 0.27, 0.31), (0.36, 0.34, 0.31), (0.30, 0.22, 0.22)][int(r.integers(4))]
    if q.h > 7:
        b.box((q.w - 0.4, q.h - 5, q.d - 0.4), _windows(tone, 0.9), 0, (q.x, 5 + (q.h - 5) / 2, q.z))
    b.box((q.w, 5.0, q.d), ("concrete", tone), 0, (q.x, 2.5, q.z))
    b.box((q.w - 0.4, 0.3, q.d - 0.4), DARK, 0, (q.x, q.h, q.z))
    if s.detail > 0.4:
        side = max(range(4), key=lambda k: (q.z, q.x, -q.z, -q.x)[k] if (abs(q.z) > 40, abs(q.x) > 40)[k % 2] else -99)
        w = (q.w, q.d)[side % 2]
        off = ((0, q.d / 2), (q.w / 2, 0), (0, -q.d / 2), (-q.w / 2, 0))
        for k in ((side, (side + 2) % 4) if near else (side, )):
            _shopfront(s, q.x + off[k][0], q.z + off[k][1], w - 0.8, k, s.hue(), r)
        if near:
            _roof(s, q.x, q.z, q.w, q.d, q.h, r, False)
            if r.random() < 0.6:
                _sign(s, q.x + off[side][0], q.h + 3.0, q.z + off[side][1] * 0.8, w * 0.7, 4.0, side, s.hue(), r)


def _stall(s, q, r):
    b, hue = s.body, s.hue()
    if s.detail < 0.4:
        return
    b.box((q.w, 1.0, 0.9), ("paint", (0.30, 0.26, 0.22)), 0.04, (q.x, 0.65, q.z + q.d / 2 - 0.5))
    b.box((q.w, 2.4, 0.2), ("paint", (0.22, 0.22, 0.24)), 0, (q.x, 1.3, q.z - q.d / 2 + 0.1))
    b.box((q.w + 0.8, 0.12, q.d + 1.0), ("cloth", tuple(0.10 + 0.45 * c for c in hue)), 0, (q.x, 2.9, q.z), (1.0, 0.7))
    for e in (-1, 1):
        for f in (-1, 1):
            b.box((0.10, 2.8, 0.10), STEEL, 0, (q.x + e * q.w * 0.48, 1.45, q.z + f * q.d * 0.45))
    b.box((q.w * 0.9, 0.08, 0.08), ("lit", (1.0, 0.75, 0.42), 2.6), 0, (q.x, 2.6, q.z + 0.6))
    s.lamps.append(((q.x, 2.3, q.z + 0.8), (1.0, 0.72, 0.42), 7.0))
    if s.detail > 0.9:
        n = 14
        at = [(q.x + (i % 7 - 3) * 0.9, 1.25 + 0.05 * (i % 3), q.z + q.d / 2 - 0.7 + 0.36 * (i // 7)) for i in range(n)]
        k = np.array([(0.75, 0.25, 0.10), (0.80, 0.62, 0.15), (0.25, 0.45, 0.12), (0.45, 0.12, 0.25)])
        b.boxes(at, [(0.7, 0.24, 0.32)] * n, ("plant", (0.5, 0.5, 0.5)), 0.08, tint=k[r.integers(0, 4, n)])


def _shed(s, q, r):
    b = s.body
    tone = [(0.36, 0.38, 0.40), (0.42, 0.30, 0.20), (0.26, 0.34, 0.36)][int(r.integers(3))]
    b.box((q.w, q.h * 0.82, q.d), ("plating", tone), 0, (q.x, q.h * 0.41, q.z))
    n = max(2, round(q.d / 14))  # a roof like a saw
    for i in range(n):
        z0, z1 = (q.z - q.d / 2 + q.d * k / n for k in (i, i + 1))
        y0, y1, a, c = q.h * 0.82, q.h, q.x - q.w / 2, q.x + q.w / 2
        b.quads([[(a, y0, z0), (a, y1, z1), (c, y1, z1), (c, y0, z0)]], ("metal", tuple(0.6 * t for t in tone)))
        b.quads([[(a, y0, z1), (c, y0, z1), (c, y1, z1), (a, y1, z1)]], ("lit", (0.85, 0.80, 0.55), 0.5))
        b.quads([[(a, y0, z0), (a, y0, z1), (a, y1, z1), (a, y1, z1)], [(c, y0, z0), (c, y1, z1), (c, y1, z1),
                                                                          (c, y0, z1)]], ("plating", tone))
    if s.detail > 0.4:
        _posts(b, q.x, q.z, q.w, q.d, 0, q.h * 0.82, 8.0, 0.5, ("metal", tuple(0.5 * t for t in tone)), 0.1)
        for e in (-1, 1):  # great doors
            b.box((0.3, min(6.0, q.h * 0.6), 6.5), ("grille", (0.40, 0.40, 0.42)), 0,
                  (q.x + e * q.w / 2, min(6.0, q.h * 0.6) / 2, q.z))
            b.box((0.34, 0.5, 7.0), ("hazard", (1, 1, 1)), 0, (q.x + e * q.w / 2, min(6.0, q.h * 0.6) + 0.3, q.z))


def _tank(s, q, r):
    b, a = s.body, q.w / 2 - 0.6
    n = 32 if s.detail > 0.4 else 12
    m = place((q.x, 0, q.z))
    b.lathe([(a, 0), (a, q.h * 0.86), (a * 0.75, q.h * 0.96), (0, q.h)], ("paint", (0.50, 0.51, 0.50)), n, m, 40)
    if s.detail > 0.4:
        for y in np.arange(2.5, q.h * 0.86, 3.5):
            b.lathe([(a, y - 0.12), (a + 0.18, y - 0.12), (a + 0.18, y + 0.12), (a, y + 0.12)], STEEL, n, m)
        b.lathe([(a + 0.02, q.h * 0.60), (a + 0.05, q.h * 0.60), (a + 0.05, q.h * 0.70), (a + 0.02, q.h * 0.70)],
                ("paint", (0.75, 0.33, 0.08)), n, m)
        b.tube([(q.x + a, 1.0, q.z), (q.x + a + 1.0, 1.0, q.z), (q.x + a + 1.0, q.h * 0.9, q.z),
                (q.x + a * 0.6, q.h * 0.98, q.z)], 0.25, ("metal", (0.45, 0.33, 0.22)), 8)


def _chimney(s, q, r):
    n, m = 20 if s.detail > 0.4 else 8, place((q.x, 0, q.z))
    a = q.w / 2 - 0.4
    s.body.lathe([(a, 0), (a * 0.72, q.h * 0.4), (a * 0.62, q.h), (a * 0.5, q.h), (a * 0.5, q.h - 2), (0, q.h - 2)],
                 STONE, n, m)
    for k in (0.75, 0.88):
        s.body.lathe([(a * 0.66, q.h * k), (a * 0.70, q.h * k), (a * 0.69, q.h * (k + 0.05)),
                      (a * 0.64, q.h * (k + 0.05))],
                     ("paint", (0.62, 0.12, 0.08)), n, m)
    s.lights.append(((q.x + a * 0.7, q.h, q.z), NEON["red"], 0.8))


def _crates(s, q, r):
    if s.detail < 0.4:
        return
    for i in range(round(q.h / 2.6)):
        t = [(0.42, 0.18, 0.10), (0.12, 0.28, 0.36), (0.38, 0.36, 0.30), (0.34, 0.30, 0.08)][int(r.integers(4))]
        s.body.box((q.w, 2.56, q.d), ("plating", t), 0.05, (q.x, 2.6 * i + 1.3, q.z))
        if s.detail > 0.9:
            _posts(s.body, q.x, q.z, q.w, q.d, 2.6 * i, 2.6 * i + 2.56, 99, 0.2, ("metal", tuple(0.6 * c for c in t)))


def _pavilion(s, q, r):
    b = s.body
    b.box((q.w * 0.6, 3.0, q.d * 0.6), ("glass", (0.12, 0.18, 0.20)), 0, (q.x, 1.6, q.z))
    b.box((q.w * 0.6, 0.12, q.d * 0.6), ("lit", (1.0, 0.8, 0.55), 1.2), 0, (q.x, 3.12, q.z))
    b.box((q.w, 0.35, q.d), ("paint", (0.50, 0.36, 0.22)), 0.1, (q.x, 3.9, q.z), (0.92, 0.92))
    for e in (-1, 1):
        for f in (-1, 1):
            b.box((0.25, 3.8, 0.25), STEEL, 0, (q.x + e * q.w * 0.44, 1.9, q.z + f * q.d * 0.44))
    s.lamps.append(((q.x, 3.0, q.z), (1.0, 0.78, 0.5), 10.0))


def _villa(s, q, r):
    b = s.body
    pale = [(0.62, 0.60, 0.56), (0.50, 0.52, 0.55), (0.58, 0.47, 0.36)][int(r.integers(3))]
    wall, wood = ("concrete", pale), ("paint", (0.36, 0.23, 0.13))
    b.box((q.w - 1, 3.4, q.d - 1), wall, 0.05, (q.x, 1.8, q.z))
    b.box((q.w + 0.8, 0.35, q.d + 0.8), DARK, 0.06, (q.x, 3.7, q.z))
    for e in (-1, 1):
        b.box((q.w * 0.62, 2.5, 0.12), ("glass", (0.12, 0.17, 0.20)), 0,
              (q.x + q.w * 0.10, 1.75, q.z + e * (q.d / 2 - 0.45)))
        b.box((q.w * 0.60, 0.10, 0.10), ("lit", (1.0, 0.80, 0.52), 1.6), 0, (q.x + q.w * 0.10, 2.9,
                                                                             q.z + e * (q.d / 2 - 0.36)))
        b.box((q.w * 0.18, 3.0, 0.2), wood, 0, (q.x - q.w * 0.34, 1.7, q.z + e * (q.d / 2 - 0.42)))
    if q.h > 5:
        b.box((q.w * 0.62, 3.2, q.d * 0.82), ("concrete", tuple(0.85 * c for c in pale)), 0.05,
              (q.x + q.w * 0.12, 5.5, q.z))
        for e in (-1, 1):
            b.box((q.w * 0.5, 2.2, 0.1), ("glass", (0.12, 0.17, 0.20)), 0,
                  (q.x + q.w * 0.12, 5.5, q.z + e * q.d * 0.412))
        b.box((q.w * 0.70, 0.3, q.d * 0.92), DARK, 0.06, (q.x + q.w * 0.12, 7.25, q.z))
        if s.detail > 0.4:
            b.boxes([(q.x + q.w * (-0.08 + 0.13 * i), 7.5, q.z) for i in range(4)], [(q.w * 0.11, 0.08, q.d * 0.6)] * 4,
                    ("glass", (0.05, 0.08, 0.20)))


def _monument(s, q, r):
    """A thing that turns on itself, going up."""
    b, n = s.body, 26 if s.detail > 0.4 else 9
    for i in range(n):
        t = i / n
        w = q.w * (1.0 - 0.75 * t) * 0.72
        b.box((w, q.h / n * 0.72, w * 0.36), ("metal", (0.72, 0.52, 0.26)), 0.04,
              matrix=place((q.x, KERB + 0.6 + q.h * (i + 0.5) / n * 0.96, q.z), yaw=300 * t))
        if i % 2:
            b.box((w * 0.9, 0.12, w * 0.40), ("lit", NEON["cyan"], 1.6), 0,
                  matrix=place((q.x, KERB + 0.6 + q.h * (i + 1) / n * 0.96, q.z), yaw=300 * t))
    b.box((q.w, 0.8, q.d), STONE, 0.1, (q.x, 0.4, q.z))


def _public(s, q, r):
    b, k = s.body, q.kind == "clinic"
    tone, hue = ((0.62, 0.65, 0.66), (0.15, 0.95, 0.70)) if k else ((0.16, 0.19, 0.27), NEON["blue"])
    b.box((q.w - 1, q.h, q.d - 1), _windows(tone, 0.9), 0, (q.x, q.h / 2, q.z))
    b.box((q.w, 0.8, q.d), ("composite", tone), 0.1, (q.x, q.h, q.z))
    for y in (4.6, q.h - 0.9):
        _ring(b, q.x, q.z, q.w - 1, q.d - 1, y, 0.4, 0.6, ("composite", tuple(0.8 * c for c in tone)))
        _ring(b, q.x, q.z, q.w - 1, q.d - 1, y - 0.4, 0.14, 0.4, ("lit", hue, 2.2))
    _posts(b, q.x, q.z, q.w - 1, q.d - 1, 0, q.h, 11.0, 0.9, ("composite", tone), 0.3)
    for e in (-1, 1):  # a place to put down on the roof
        x, m = q.x + e * q.w * 0.37, place((q.x + e * q.w * 0.37, q.h + 0.5, q.z))
        b.lathe([(7.0, 0), (7.0, 0.4), (0, 0.4)], DARK, 28, m)
        b.lathe([(5.6, 0.41), (6.2, 0.41), (6.2, 0.44), (5.6, 0.44)], ("lit", hue, 1.8), 28, m)
        s.lights.append(((x, q.h + 1.2, q.z + 7.0), hue, 0.9))


def _ruin(s, q, r):
    b = s.body
    t = (0.25, 0.23, 0.21)
    floors = max(1, int(q.h / 3))
    b.box((q.w - 2, q.h - 1, q.d - 2), _windows((0.20, 0.18, 0.17), 0.12), 0, (q.x, q.h / 2 - 0.5, q.z))
    if s.detail < 0.4:
        return
    for f in range(1, floors + 1):
        if s.detail > 0.9 or f % 3 == 0:
            _ring(b, q.x, q.z, q.w - 2, q.d - 2, f * 3.0, 0.35, 0.6, ("concrete", t))
    _posts(b, q.x, q.z, q.w - 2, q.d - 2, 0, q.h, 6.0, 0.8, ("concrete", t), 0.2)
    if s.detail > 0.9:  # boards, holes, paint, and bars where somebody still lives
        for i in range(26):
            side = int(r.integers(4))
            w, d = (q.w, q.d) if side % 2 == 0 else (q.d, q.w)
            m = place((q.x, 3.0 * int(r.integers(0, floors)), q.z), yaw=90.0 * side)
            x = float(r.uniform(-0.45, 0.45)) * w
            look, tilt = (("paint", (0.34, 0.25, 0.16)), 8) if i % 3 else (("lit", (1.0, 0.45, 0.15), 1.0), 0)
            b.box((2.2, 1.6 if i % 3 else 1.1, 0.12), look, 0,
                  matrix=m @ place((x, 1.7, d / 2 - 0.7), roll=float(r.uniform(-tilt, tilt))))
        for i in range(12):
            x, z = (float(r.uniform(-0.5, 0.5)) * k for k in (q.w, q.d))
            k = float(r.uniform(0.8, 2.6))
            b.box((k, k * 0.7, k), ("concrete", t), 0.1, matrix=place((q.x + x, q.h + 0.1, q.z + z), i * 40, 14, 9))
        b.tube([(q.x, q.h - 1, q.z), (q.x + 1, q.h + 4, q.z), (q.x + 2.6, q.h + 6, q.z)], 0.09, STEEL, 5)


def _control(s, q, r):
    m, n = place((q.x, 0, q.z)), 24 if s.detail > 0.4 else 8
    s.body.lathe([(2.6, 0), (1.9, 3), (1.7, q.h * 0.72), (4.2, q.h * 0.80)], STONE, n, m)
    s.body.lathe([(4.2, q.h * 0.80), (4.6, q.h * 0.93)], ("glass", (0.10, 0.22, 0.24)), n, m)
    s.body.lathe([(4.6, q.h * 0.93), (4.8, q.h * 0.96), (0, q.h)], DARK, n, m)
    s.body.lathe([(4.25, q.h * 0.80), (4.45, q.h * 0.79), (4.45, q.h * 0.805), (4.25, q.h * 0.81)],
                 ("lit", NEON["cyan"], 2.0), n, m)
    s.lights.append(((q.x, q.h + 1.0, q.z), NEON["red"], 1.2))


def _mega(s, q, r):
    """A small town that's one building: terraces with gardens, streets round it in the air, and shafts of light."""
    b, near, mid = s.body, s.detail > 0.9, s.detail > 0.4
    tone = (0.23, 0.25, 0.29) if s.var == 0 else (0.31, 0.26, 0.23)
    hue = NEON["cyan"] if s.var == 0 else NEON["amber"]
    n = 5
    for i in range(n):
        y0, y1 = q.h * i / n, q.h * (i + 1) / n
        k = TIERS[s.var][i]
        w = (q.w - 6) * k
        for e in (-1, 1):  # four great legs, with streets between them
            for f in (-1, 1):
                x, z, a = q.x + e * w * 0.29, q.z + f * w * 0.29, w * 0.42
                b.box((a, y1 - y0 - 3, a), _windows(tone, 0.8), 0, (x, (y0 + y1) / 2 - 1.5, z))
                if mid:
                    for y in np.arange(y0 + 6, y1 - 4, 6.0 if near else 18.0):
                        _ring(b, x, z, a, a, y, 0.5, 0.7, ("concrete", tuple(0.7 * c for c in tone)))
                    _posts(b, x, z, a, a, y0, y1 - 3, a / 4 if near else a, 1.0, STEEL, 0.4)
        b.box((w * 0.72, y1 - y0 - 6, w * 0.72), _windows(tuple(0.6 * c for c in tone), 1.0), 0,
              (q.x, (y0 + y1) / 2, q.z))
        for e in (-1, 1):  # light, down the clefts
            for a in (0, 1):
                p = (0, w * 0.37 * e) if a else (w * 0.37 * e, 0)
                b.box((1.2, y1 - y0 - 8, 1.2), ("lit", hue, 2.0), 0, (q.x + p[0], (y0 + y1) / 2, q.z + p[1]))
        b.box((w, 3.0, w), ("concrete", tuple(0.8 * c for c in tone)), 0.4 if mid else 0, (q.x, y1 - 1.5, q.z))
        _ring(b, q.x, q.z, w, w, y1 - 1.5, 0.4, 0.3, ("lit", hue, 1.6))
        if i < n - 1 and mid:  # a terrace, planted
            inner = (q.w - 6) * TIERS[s.var][i + 1]
            if w - inner > 6:
                _ring(b, q.x, q.z, inner + 1, inner + 1, y1 + 0.5, 1.0, (w - inner) / 2 - 2.2, LAWN)
                _ring(b, q.x, q.z, w - 0.6, w - 0.6, y1 + 0.6, 1.2, 0.2, ("glass", (0.16, 0.24, 0.26)))
                if near:
                    for j in range(20):
                        side, t = j % 4, (j // 4 - 2) * w * 0.18
                        o = (w + inner) / 4
                        dx, dz = ((t, o), (o, t), (t, -o), (-o, t))[side]
                        b.merge(_tree(j % 6, j % 2, 0.2), place((q.x + dx, y1 + 0.9, q.z + dz), j * 50, size=0.55))
    if near:
        for i in range(10):  # rooms that were hung on it afterwards, and signs
            side, y = int(r.integers(4)), float(r.uniform(20, q.h * 0.75))
            lvl = min(n - 1, int(y / q.h * n))
            w = (q.w - 6) * TIERS[s.var][lvl]
            t = float(r.choice([-0.3, 0.3])) * w + float(r.uniform(-4, 4))
            m = place((q.x, y, q.z), yaw=90.0 * side)
            if i % 2:
                b.box((7, 5, 4), ("plating", (0.42, 0.30, 0.18)), 0.2, (t, 0, w / 2 + 1.6), matrix=m)
                b.box((5.6, 1.8, 0.2), ("lit", (1.0, 0.78, 0.45), 1.0), 0, (t, 0.4, w / 2 + 3.65), matrix=m)
            else:
                p = m @ (t, 0, w / 2 + 0.7, 1)
                _sign(s, *p[:3], 6.0, 18.0, side, s.hue(), r)
    m = place((q.x, q.h, q.z))
    b.lathe([(16, 0), (14, 6), (6, 9), (3, 30), (0.4, 46), (0, 46)], STEEL, 24 if mid else 8, m)
    b.lathe([(14.2, 4), (14.9, 4), (14.6, 5), (13.9, 5)], ("lit", hue, 2.4), 24 if mid else 8, m)
    s.lights.append(((q.x, q.h + 46.5, q.z), NEON["red"], 0.7))
    for e in (-1, 1):
        for f in (-1, 1):
            s.lights.append(((q.x + e * q.w * 0.47, q.h / n, q.z + f * q.w * 0.47), NEON["white"], 1.3))


PARTS = {"tower": _tower, "podium": _podium, "flats": _flats, "stack": _stack, "slab": _slab, "shops": _shops,
         "stall": _stall, "shed": _shed, "tank": _tank, "chimney": _chimney, "crates": _crates, "pavilion": _pavilion,
         "villa": _villa, "monument": _monument, "clinic": _public, "police": _public, "ruin": _ruin,
         "control": _control, "mega": _mega}


TREES = ("oak", "birch", "cherry", "pine")
BARK = {"oak": (0.27, 0.20, 0.14), "birch": (0.74, 0.72, 0.66), "cherry": (0.24, 0.15, 0.13),
        "pine": (0.30, 0.18, 0.11)}
LEAF = {"oak": (0.17, 0.32, 0.08), "birch": (0.36, 0.46, 0.13), "cherry": (0.78, 0.42, 0.52),
        "pine": (0.08, 0.22, 0.12)}


@lru_cache(64)
def _tree(seed, kind=0, detail=0.5):
    """A tree from Earth, 8 m high or so: detail 1, 0.2, or 0.1 for hardly more than its colour."""
    kind = TREES[kind]
    s, r = Solid(), rng_for("hifi-city-tree", seed, kind)
    green, bark = LEAF[kind], ("rock", BARK[kind])

    def leaf():
        return "plant", tuple(min(1.0, c * float(r.uniform(0.80, 1.22))) for c in green)
    if kind == "pine":
        n = 6 if detail > 0.3 else 3 if detail > 0.15 else 1
        if detail > 0.15:
            s.tube([(0, -0.1, 0), (0, 7.8, 0)], [0.24, 0.05], bark, 8 if detail > 0.3 else 4)
        for i in range(n):
            y, w = 1.3 + 6.6 * i / n, 2.4 * (1 - i / n) + 0.35
            h, sides = 9.4 / n if n > 1 else 7.2, 14 if detail > 0.3 else 5
            s.lathe([(w * 0.2, y + 0.3), (w, y), (w * 0.62, y + h * 0.33), (0.0, y + h)][n == 1:], leaf(), sides,
                    place((0, 0, 0), yaw=40 * i, pitch=float(r.uniform(-3, 3))), 60)
            if detail > 0.3:  # boughs, that make its edge a ragged one
                for k in range(16):
                    a = 2 * math.pi * (k + 0.5 * (i % 2)) / 16
                    way = np.array([math.sin(a), -0.28, math.cos(a)])
                    wild._leaf(s, way * w * 0.62 + (0, y + 0.45, 0), way, np.array([0, 1.0, 0]), w * 0.62, 0.42, leaf(),
                               0.3, 3)
        return s
    if detail < 0.15:
        return s.ball(2.7, leaf(), (0, 4.9, 0), 3, 5, (1.0, 1.0, 1.0) if kind != "birch" else (0.7, 1.15, 0.7))
    tall, wide = {"oak": (3.0, 2.5), "birch": (3.4, 1.55), "cherry": (2.4, 2.6)}[kind]
    top = np.array([float(r.uniform(-0.3, 0.3)), tall, float(r.uniform(-0.3, 0.3))])
    s.tube([(0, -0.1, 0), top * 0.5 + (0.1, 0, 0), top], [0.30, 0.22, 0.18] if kind != "birch" else [0.17, 0.14, 0.11],
           bark, 9 if detail > 0.3 else 4)
    lumps = (11 if detail > 0.3 else 3)
    for i in range(lumps):  # boughs, each with its head of leaves
        a, t = i * 2.4, (i + 0.5) / lumps
        up = {"oak": 1.0 + 3.6 * t, "birch": 0.2 + 4.8 * t, "cherry": 0.9 + 2.2 * t}[kind]
        out = math.sqrt(max(0.05, 1 - (2 * t - 0.8)**2 if kind != "cherry" else 1.1 - 0.8 * t))
        out *= wide * (0.35 + 0.4 * float(r.random()))
        c = top + (math.sin(a) * out, up, math.cos(a) * out)
        big = float(r.uniform(0.85, 1.2)) * wide * (0.50 if lumps > 5 else 0.78)
        if detail > 0.3:
            s.tube([top * 0.9, (top + c) / 2 + (0, 0.2, 0), c], [0.12, 0.08, 0.03], bark, 5)
            s.merge(wild.rock_like(big, (1.15, 0.85, 1.15), r, 0.6)(leaf()), place(c))
            for _ in range(20):
                w = r.normal(size=3)
                w /= np.linalg.norm(w)
                wild._leaf(s, c + w * big * (0.62, 0.45, 0.62), w, np.array([0.1, 1.0, 0.1]), big * 0.36, big * 0.2,
                           leaf(),
                           0.4, 3)
        else:
            s.ball(big, leaf(), c, 4, 6, (1.15, 0.85, 1.15))
    return s


# ------------------------------------------------------------------------------------------------- the ground
def _ground(s, b):
    """Half of each street round it, the pavement, and what the lot's laid with."""
    g, edge, walk = s.body, CELL / 2, LOT + WALK
    up = 0.05

    def flat(x0, z0, x1, z1, y, look):
        g.quads([[(x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)]], look)
    for k in range(4):
        for a, c, d, e in ((-edge, walk, edge, edge), ):  # (one side's road, turned)
            p = [rules._turned(x, z, k) for x, z in ((a, c), (a, e), (d, e), (d, c))] if k % 2 == 0 else \
                [rules._turned(x, z, k) for x, z in ((-walk, c), (-walk, e), (walk, e), (walk, c))]
            g.quads([[(x, up, z) for x, z in p]], ASPHALT)
    grass = b.kind in ("park", "villas")
    lay = LAWN if grass else ("concrete", (0.19, 0.18, 0.17)) if b.kind in ("works", "den") else \
        ("concrete", (0.24, 0.24, 0.26)) if b.kind == "port" else ("concrete", (0.29, 0.285, 0.29))
    _ring(g, 0, 0, 2 * LOT, 2 * LOT, KERB / 2, KERB, WALK, PAVING)
    flat(-LOT, -LOT, LOT, LOT, KERB, lay)
    if s.detail < 0.4:
        return
    dash = [(x, up + 0.012, edge - 0.1) for x in np.arange(-walk + 9, walk - 8, 7.0)]
    marks, sizes = [], []
    for k in range(4):
        for x, y, z in dash:  # the middle of the road, and its edge
            q = rules._turned(x, z, k)
            marks.append((q[0], y, q[1])), sizes.append((3.0, 0.01, 0.16) if k % 2 == 0 else (0.16, 0.01, 3.0))
        q = rules._turned(0, walk + 0.5, k)
        marks.append((q[0], up + 0.012, q[1]))
        sizes.append((2 * walk - 12, 0.01, 0.12) if k % 2 == 0 else (0.12, 0.01, 2 * walk - 12))
        for i in range(8):  # crossings
            for e in (-1, 1):
                q = rules._turned(e * (walk - 2.6), walk + 0.7 + i * 0.95, k)
                marks.append((q[0], up + 0.012, q[1]))
                sizes.append((3.4, 0.01, 0.5) if k % 2 == 0 else (0.5, 0.01, 3.4))
    g.boxes(marks, sizes, PAINTLINE)
    if s.detail > 0.9:  # joints in the paving, gratings, bins
        at, big = [], []
        for t in np.arange(-walk + 3, walk, 3.0):
            for k in range(4):
                q = rules._turned(float(t), LOT + WALK / 2, k)
                at.append((q[0], KERB + 0.001, q[1])), big.append((0.05, 0.012, WALK) if k % 2 == 0 else
                                                                 (WALK, 0.012, 0.05))
        g.boxes(at, big, ("concrete", (0.17, 0.17, 0.18)))
        for k in range(4):
            for t in (-30.0, 30.0):
                q = rules._turned(t, walk + 0.4, k)
                g.box((1.4, 0.02, 0.6) if k % 2 == 0 else (0.6, 0.02, 1.4), ("grille", (0.2, 0.2, 0.22)), 0,
                      (q[0], up + 0.012, q[1]))
                q = rules._turned(t + 4, LOT + 1.0, k)
                g.lathe([(0.30, 0), (0.34, 0.9), (0.28, 1.0), (0, 1.02)], ("metal", (0.20, 0.27, 0.25)), 12,
                        place((q[0], KERB, q[1])))
    if s.detail > 0.9 and not grass and b.kind not in ("works", "den", "port"):  # slabs, no two quite alike
        r, n, w = rng_for("hifi-city-slabs", b.kind, b.var), 20, 2 * LOT / 20
        at = [(-LOT + w * (i + 0.5), KERB + 0.004, -LOT + w * (j + 0.5)) for i in range(n) for j in range(n)]
        t = r.uniform(0.30, 0.42, len(at))[:, None] * np.array([1.0, 0.985, 0.96])
        g.quads([[(x - w / 2 + 0.05, y, z - w / 2 + 0.05), (x - w / 2 + 0.05, y, z + w / 2 - 0.05),
                  (x + w / 2 - 0.05, y, z + w / 2 - 0.05), (x + w / 2 - 0.05, y, z - w / 2 + 0.05)] for x, y, z in at],
                lay)
        g.parts[-1][3][:, :3] = np.repeat(t, 4, 0)
    if b.kind == "port":
        for x, z, r in b.pads:
            m = place((x, KERB, z))
            g.lathe([(r + 0.8, -0.1), (r, 0.44), (0, 0.45)], ("concrete", (0.32, 0.32, 0.34)), 40, m)
            g.lathe([(r * 0.86, 0.455), (r * 0.90, 0.455), (r * 0.90, 0.47), (r * 0.86, 0.47)],
                    ("lit", NEON["amber"], 1.4),
                    40, m)
            g.lathe([(r * 0.30, 0.455), (r * 0.36, 0.455), (r * 0.36, 0.47), (r * 0.30, 0.47)], PAINTLINE, 40, m)
            for i in range(8):
                a = i * math.pi / 4
                s.lights.append(((x + math.cos(a) * r * 0.97, KERB + 0.7, z + math.sin(a) * r * 0.97), NEON["amber"],
                                 0.0))
    if b.kind in ("park", "villas", "plaza"):  # paths
        path = ("concrete", (0.40, 0.37, 0.32))
        clear = [p for p in b.ponds]
        for k in range(4):
            t = np.linspace(-LOT + 1, LOT - 1, 40)
            for x in t:
                p = rules._turned(float(x), 47.0, k) if k < 2 or b.kind == "park" else rules._turned(float(x), 0.0, k)
                if b.kind == "plaza" or any(math.hypot((p[0] - a) / (c + 2), (p[1] - e) / (d + 2)) < 1
                                            for a, e, c, d in clear) or not rules._clear_of(b, *p, 1.6):
                    continue
                g.box((3.2, 0.04, 3.2), path, 0, (p[0], KERB + 0.012 + 0.004 * (k % 2), p[1]))


def _pond(s, x, z, w, d):
    n = 40 if s.detail > 0.4 else 14
    m = place((x, KERB, z))
    k = d / w
    s.body.lathe([(w + 0.8, -0.05), (w + 0.7, 0.32), (w, 0.32), (w - 0.1, 0.0)], ("rock", (0.40, 0.38, 0.35)), n, m, 40,
                 squash=(1.0, k))
    s.body.lathe([(w, 0.16), (0, 0.16)][::1], WATER, n, m, squash=(1.0, k))
    if s.detail > 0.9:
        for i in range(12):  # lilies, reeds
            a, r = i * 2.4, math.sqrt((i + 1) / 14)
            p = x + math.cos(a) * w * r * 0.9, z + math.sin(a) * d * r * 0.9
            s.body.disc(0.34 + 0.08 * (i % 4), ("plant", (0.16, 0.36, 0.12)), (p[0], KERB + 0.18, p[1]), sides=9)
        for i in range(9):
            a = i * 0.7 + 0.3
            s.body.merge(wild.plant("grass", i % 4, LEAVES[1], 1.4, 0.5),
                         place((x + math.cos(a) * w * 0.97, KERB, z + math.sin(a) * d * 0.97), i * 60))


def _bench(s, x, z, yaw):
    m = place((x, KERB, z), yaw=yaw)
    s.body.boxes([(0, 0.44, -0.16 + 0.17 * i) for i in range(3)] + [(0, 0.72, -0.32), (0, 0.92, -0.36)],
                 [(1.9, 0.05, 0.14)] * 3 + [(1.9, 0.13, 0.04)] * 2, ("paint", (0.42, 0.27, 0.15)), 0.01, matrix=m)
    for e in (-1, 1):
        s.body.box((0.08, 0.44, 0.5), STEEL, 0, (e * 0.75, 0.22, -0.02), matrix=m)


def _lamp(s, x, z):
    """A street's light: a mast, and an arm over the road."""
    a = (0.0, 1.0) if z > LOT else (0.0, -1.0) if z < -LOT else (1.0, 0.0) if x > 0 else (-1.0, 0.0)
    y, hue = 7.4, (1.0, 0.80, 0.56)
    s.body.tube([(x, 0, z), (x, y - 0.8, z), (x + a[0] * 0.5, y, z + a[1] * 0.5),
                 (x + a[0] * 2.4, y + 0.2, z + a[1] * 2.4)],
                [0.11, 0.08, 0.07, 0.05], DARK if s.detail > 0.9 else STEEL, 8 if s.detail > 0.9 else 4)
    w = (0.34, 0.12, 1.3) if a[0] == 0 else (1.3, 0.12, 0.34)
    s.body.box(w, DARK, 0, (x + a[0] * 2.4, y + 0.22, z + a[1] * 2.4))
    s.body.box([v * k for v, k in zip(w, (0.85, 0.3, 0.85))], ("lit", hue, 3.2), 0, (x + a[0] * 2.4, y + 0.14,
                                                                                    z + a[1] * 2.4))
    s.lamps.append(((x + a[0] * 2.4, y, z + a[1] * 2.4), hue, 15.0))


# ------------------------------------------------------------------------------------------------- whole cells
def block(kind, var=0, detail=1.0, without=None):
    """A Built (see the module doc). without: which of its parts to leave out, as the one you're in."""
    b, s = rules.block(kind, var), Built(kind, var, detail)
    _ground(s, b)
    for i, q in enumerate(b.parts):
        if i != without:
            PARTS[q.kind](s, q, rng_for("hifi-city", kind, var, q.seed))
    for x, z, w, d in b.ponds:
        _pond(s, x, z, w, d)
    for i, (x, z, size) in enumerate(b.trees):
        hue = 2 if kind == "plaza" or i % 11 == 4 else (0, 1, 0, 3, 0)[i % 5]
        s.body.merge(_tree(i % 6, hue, 1.0 if detail > 0.9 else 0.2 if detail > 0.4 else 0.1),
                     place((x, KERB, z), i * 67.0, size=size))
    if detail > 0.4:
        for what, x, z, yaw in b.doors:
            if without is None:
                _entrance(s, what, x, z, yaw)
        for q in b.benches:
            _bench(s, *q)
        for x, z in b.lamps:
            _lamp(s, x, z)
    if detail > 0.9 and kind == "park":  # long grass, and flowers
        r = s.rng
        for i in range(170):
            x, z = (float(v) for v in r.uniform(-LOT + 2, LOT - 2, 2))
            if rules._clear_of(b, x, z, 1.0) and abs(abs(x) - 47) > 3 and abs(abs(z) - 47) > 3:
                s.body.merge(wild.plant("grass" if i % 3 else "fern", i % 5, LEAVES[i % 2], 0.6, 0.4),
                             place((x, KERB, z), i * 50))
    return s


def quarters(c):
    return sorted({(i // 3, j // 3) for i, j in c.cells})


def quarter(c, i, j):
    """Three by three cells of a City, as they are from far off: a Solid in the city's axes."""
    out = Solid()
    for a in range(3 * i, 3 * i + 3):
        for b in range(3 * j, 3 * j + 3):
            q = c.cells.get((a, b))
            if q is not None:
                out.merge(_far(q.kind, q.var), place((q.at[0], 0.0, q.at[1]), yaw=90.0 * q.turn))
    return out


@lru_cache(None)
def _far(kind, var):
    return block(kind, var, 0.2).body


def avenues(c):
    """Between the cells where the streets are wide: more road, and trees down the middle of it."""
    s, r = Solid(), rng_for("hifi-city-avenues", c.seed)
    k = 0
    for lines, others, turned in ((c.xs, c.zs, False), (c.zs, c.xs, True)):
        for i, (at, w) in enumerate(lines):
            if not w:
                continue
            for j in range(len(others) - 1):
                a, b = others[j][0] + others[j][1], others[j + 1][0] - others[j + 1][1]
                some = [q for q in ((i - 1, j), (i, j)) if (q[::-1] if turned else q) in c.cells]
                if not some:
                    continue
                m = place((0, 0, 0), yaw=90) if turned else np.eye(4)  # (x, z) -> (z, -x): see at()

                def quad(x0, z0, x1, z1, y, look):
                    q = [(x0, z0), (x0, z1), (x1, z1), (x1, z0)]
                    q = [(z, x) for x, z in q][::-1] if turned else q
                    s.quads([[(x, y, z) for x, z in q]], look)
                quad(at - w, a, at + w, b, 0.05, ASPHALT)
                mid = (a + b) / 2, b - a - 26
                size = (5.0, 0.35, mid[1])
                s.box(size[::-1] if turned else size, PAVING, 0.05, (mid[0], 0.12, at) if turned
                      else (at, 0.12, mid[0]))
                size = (4.2, 0.2, mid[1] - 1)
                s.box(size[::-1] if turned else size, LAWN, 0.05, (mid[0], 0.28, at) if turned else (at, 0.28, mid[0]))
                for t in np.arange(a + 20, b - 18, 15.0):
                    p = (float(t), 0.3, at) if turned else (at, 0.3, float(t))
                    s.merge(_tree(k % 6, 1 if k % 3 == 0 else 0, 0.1),
                            place(p, k * 40.0, size=float(r.uniform(0.7, 0.95))))
                    k += 1
                del m
            for j, (o, v) in enumerate(others):  # and where they cross
                if any((q[::-1] if turned else q) in c.cells for q in ((i, j), (i - 1, j), (i, j - 1), (i - 1, j - 1))):
                    if v and not turned or not v and False:
                        s.quads([[(at - w, 0.05, o - v), (at - w, 0.05, o + v), (at + w, 0.05, o + v),
                                  (at + w, 0.05, o - v)]], ASPHALT)
    return s


__all__ = ["Built", "NEON", "PARTS", "SIGNS", "avenues", "block", "quarter", "quarters"]
