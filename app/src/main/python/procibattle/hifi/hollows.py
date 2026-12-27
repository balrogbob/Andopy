"""How the hollow world's things look (rules: procibattle.hollow): its well, its lance, and the ships of the grey.

    grey(s)                    # hulls.make("greyship", "engine") and "greydart" come here: a Ship to fill in
    well(s, open_), lance(s)   # afield.make("well"), "well shut" and "lance": pieces for a Solid

Whoever made the world made it out of something like stone that isn't, in big plain pieces with a cold line of light
where two of them meet. The grey don't make anything that isn't needed: slabs, an edge, and one eye.
"""
import math

import numpy as np

from .geo import place
from .hulls import STYLES

GREY = dict(STYLES["engine"], n=(3.4, 3.4), main=(0.50, 0.52, 0.54), second=(0.33, 0.345, 0.36),
            mark=(0.62, 0.64, 0.66),
            dark=(0.05, 0.052, 0.058), metal=(0.42, 0.44, 0.46), glow=(0.80, 0.93, 1.0), stuff="composite", plates=2.6,
            high=0.55, bits=0.0, windows=False)
STONE = ("composite", (0.45, 0.43, 0.39))
PALE = ("composite", (0.63, 0.60, 0.54))
DEEP = ("composite", (0.10, 0.10, 0.11))
METAL = ("metal", (0.55, 0.50, 0.42))
LINE = ("lit", (0.55, 1.0, 0.86), 2.6)


# ------------------------------------------------------------------------------------------------- the grey
def grey(s):
    s.look = GREY
    (_dart if s.kind == "greydart" else _ship)(s)


def _slab(s, rows, x, cell):
    """A tall narrow piece either side."""
    f = s.loft([(*r, x) for r in rows], mirrored=True)
    s.clad(f, cell, bits=0.0)
    return f


def _eye(s, at, r):
    """A dark socket with a ring of light in it."""
    b, m = s.body, place(at, pitch=90)
    b.lathe([(r * 1.35, -r * 1.2), (r * 1.35, r * 0.1), (r * 1.18, r * 0.28), (r * 1.0, r * 0.10), (r * 0.92, -r * 0.4),
             (0.0, -r * 0.4)], s.of("dark"), 48, m)
    b.lathe([(r * 0.78, -r * 0.39), (r * 0.80, -r * 0.30), (r * 0.70, -r * 0.30), (r * 0.70, -r * 0.39)], s.shine,
            48, m)
    b.ball(r * 0.34, s.shine, (at[0], at[1], at[2] - r * 0.38), 12, 20, (1.0, 1.0, 0.5))
    s.lights.append(((at[0], at[1], at[2] + r * 0.4), GREY["glow"], 0.0))


def _dart(s):
    """Three blades round an eye, and nobody could sit in it."""
    L = s.long
    s.macro = 0.0
    f = s.loft([(-0.40, 0.045, 0.040, 0.040), (-0.22, 0.085, 0.066, 0.066), (0.08, 0.095, 0.074, 0.074),
                (0.24, 0.060, 0.050, 0.050), (0.27, 0.048, 0.040, 0.040)], n=(2.2, 2.2))
    s.clad(f, L * 0.045, [(0.0, 1.0, 0.0, 1.0)], False, bits=0.0)
    _eye(s, (0.0, 0.0, 0.285 * L), 0.034 * L)
    for a in (0.0, 120.0, 240.0):
        t = math.radians(a)
        out = np.array([math.sin(t), math.cos(t), 0.0])
        side = np.array([math.cos(t), -math.sin(t), 0.0])
        q = []
        for w in (-1, 1):  # a blade that sweeps ahead of it
            q.append([out * 0.07 * L + side * w * 0.018 * L + (0, 0, -0.30 * L),
                      out * 0.07 * L + side * w * 0.018 * L + (0, 0, 0.10 * L),
                      out * 0.25 * L + side * w * 0.010 * L + (0, 0, 0.20 * L),
                      out * 0.30 * L + side * w * 0.001 * L + (0, 0, 0.50 * L),
                      out * 0.33 * L + side * w * 0.006 * L + (0, 0, 0.06 * L),
                      out * 0.21 * L + side * w * 0.012 * L + (0, 0, -0.34 * L)])
        _prism(s.body, np.array(q[0]), np.array(q[1]), s.of("main"))
        s.body.tube([out * 0.245 * L + (0, 0, 0.196 * L), out * 0.297 * L + (0, 0, 0.47 * L)], 0.0035 * L, s.shine, 6)
        s.nozzle(tuple(out * 0.12 * L + (0, 0, -0.33 * L)), 0.026 * L, both=False)
        s.guns.append(tuple(out * 0.30 * L + (0, 0, 0.50 * L)))
    s.airlock((0.0, -0.078 * L, -0.05 * L), (0.0, -1.0, 0.0), 0.03 * L)
    s.foot = -0.2 * L


def _prism(b, p, q, look):
    """Between two outlines that mirror each other: flat sides and an edge all round."""
    n = len(p)
    c, k = (p.mean(0) + q.mean(0)) / 2, np.arange(n)
    for ring in (p, q):
        m = ring.mean(0)
        for i in k:
            a, d = ring[i], ring[(i + 1) % n]
            _facing(b, np.array([m, a, d, (d + m) / 2]), c, look)
    for i in k:
        j = (i + 1) % n
        _facing(b, np.array([p[j], p[i], q[i], q[j]]), c, look)


def _facing(b, a, c, look):
    """A quad that looks away from c."""
    w = np.cross(a[1] - a[0], a[2] - a[0])
    b.quads((a if w @ (a.mean(0) - c) >= 0 else a[::-1])[None], look)


def _ship(s):
    """Two slabs as tall as a street's long, held apart; what's between them is where the darts come from."""
    L, b = s.long, s.body
    # the slabs: edges ahead, the lower corner reaching out furthest
    _slab(s, [(-0.42, 0.016, 0.115, 0.085, 0.010), (-0.30, 0.026, 0.165, 0.130, 0.010),
              (0.00, 0.030, 0.180, 0.150, 0.0),
              (0.24, 0.026, 0.130, 0.120, -0.030), (0.42, 0.014, 0.060, 0.070, -0.070), (0.50, 0.003, 0.014, 0.016,
                                                                                         -0.104)], 0.105,
          cell=L * 0.060)
    # what holds them apart: three bars, each longer than the last, and a keel behind
    for z, y, h, d in ((0.10, 0.055, 0.020, 0.150), (-0.02, -0.040, 0.026, 0.260), (-0.22, 0.020, 0.052, 0.230)):
        b.box((0.17 * L, 2 * h * L, d * L), s.of("second"), 0.006 * L, (0, y * L, z * L), (1.0, 0.94))
        for e in (-1, 1):
            b.box((0.150 * L, 0.0022 * L, 0.0022 * L), s.shine, 0,
                  (0, (y + e * h * 0.62) * L, (z + d / 2) * L + 0.0006 * L))
    _eye(s, (0.0, 0.055 * L, 0.180 * L), 0.027 * L)
    # one line of light down the inside of each, and seams across them outside
    for e in (-1, 1):
        b.tube([(e * 0.0775 * L, 0.10 * L, -0.30 * L), (e * 0.0750 * L, 0.105 * L, 0.0),
                (e * 0.0785 * L, 0.05 * L, 0.24 * L),
                (e * 0.0915 * L, -0.045 * L, 0.42 * L)], 0.0022 * L, s.shine, 6)
        for z, y0, y1 in ((-0.24, -0.100, 0.140), (-0.06, -0.130, 0.160), (0.13, -0.120, 0.130)):
            b.box((0.006 * L, (y1 - y0) * L, 0.0045 * L), s.of("dark"), 0, (e * 0.1335 * L, (y0 + y1) / 2 * L, z * L))
    # hangars: shut dark slots under the middle bar, open ahead
    b.box((0.146 * L, 0.030 * L, 0.004 * L), s.of("dark"), 0, (0, -0.040 * L, 0.1105 * L))
    for i in range(5):
        b.box((0.0016 * L, 0.030 * L, 0.006 * L), s.shine, 0, ((i - 2) * 0.029 * L, -0.040 * L, 0.1115 * L))
    s.docks.append(((0.0, -0.040 * L, 0.115 * L), (0.0, 0.0, 1.0)))
    # guns set in the slabs' edges, above and below
    for z in (-0.26, -0.12, 0.02, 0.15):
        k = float(np.interp(z, [-0.42, -0.30, 0.0, 0.24], [0.125, 0.175, 0.180, 0.100]))
        s.mount((0.105 * L, k * L, z * L), (0.0, 1.0, 0.0), 0.013 * L, True)
        k = float(np.interp(z, [-0.42, -0.30, 0.0, 0.24], [0.075, 0.120, 0.150, 0.150]))
        s.mount((0.105 * L, -k * L, z * L), (0.0, -1.0, 0.0), 0.013 * L, True)
    for y in (0.085, 0.0, -0.060):
        s.nozzle((0.105 * L, y * L, -0.425 * L), 0.017 * L)
    s.nozzle((0.0, 0.020 * L, -0.345 * L), 0.036 * L, both=False)
    s.guns.append((0.0, 0.055 * L, 0.20 * L))


# ------------------------------------------------------------------------------------------------- the world's own
def well(s, open_=True, R=420.0):
    """A ring as thick as a hill, its hole along Z; shut, eight leaves close it."""
    n = 16
    for i in range(n):
        a = 360.0 * (i + 0.5) / n
        m = place(roll=-a)
        w = 2 * math.pi * (R + 190) / n
        big = i % 2 == 0
        s.box((w * 0.985, 230.0 if big else 190.0, 330.0 if big else 270.0), STONE if big else PALE, 14.0,
              matrix=m @ place((0, R + 135 if big else R + 115, 0)), top=(1.10, 0.62))
        s.box((w * 0.80, 26.0, 200.0), DEEP, 4.0, matrix=m @ place((0, R + 10, 0)))
        s.boxes([(0, R - 3.4, z) for z in (-70, 0, 70)], [(w * 0.70, 1.6, 5.0)] * 3, LINE, matrix=m)
        for z in (-1, 1):
            deep = (165.0 if big else 135.0) * z
            s.boxes([(-w * 0.30, R + 90, deep), (w * 0.30, R + 90, deep)], [(20.0, 120.0, 10.0)] * 2, DEEP, 2.0,
                    matrix=m)
            s.box((w * 0.40, 2.6, 3.0), LINE, matrix=m @ place((0, R + 150, deep * 0.965)))
            s.boxes([(x, R + 60, deep) for x in np.linspace(-w * 0.18, w * 0.18, 4)], [(12.0, 34.0, 12.0)] * 4, METAL,
                    3.0, matrix=m)
        if i % 4 == 0:  # four piers that reach down to the world
            s.box((150.0, 210.0, 1500.0), PALE, 12.0, matrix=m @ place((0, R + 330, -500.0)), top=(0.72, 0.96))
            s.box((26.0, 230.0, 1340.0), DEEP, 3.0, matrix=m @ place((0, R + 335, -500.0)), top=(0.8, 0.98))
            s.boxes([(x, R + 420, -500.0) for x in (-40, 40)], [(3.0, 3.0, 1200.0)] * 2, LINE, matrix=m)
            s.box((210.0, 280.0, 120.0), STONE, 12.0, matrix=m @ place((0, R + 330, 190.0)), top=(0.8, 0.8))
    if open_:
        s.lathe([(R + 2, -26.0), (R + 2, 26.0)], ("lit", (0.35, 0.95, 0.78), 0.8), 96, place(pitch=90))
        return
    for i in range(8):  # the leaves, each over the next
        a0, a1 = math.radians(45.0 * i), math.radians(45.0 * (i + 1.14))
        p = [np.array([0.0, 0.0]), np.array([math.sin(a0), math.cos(a0)]) * (R + 8),
             np.array([math.sin((a0 + a1) / 2), math.cos((a0 + a1) / 2)]) * (R + 24),
             np.array([math.sin(a1), math.cos(a1)]) * (R + 8)]
        for z, way in ((30.0, 1), (-30.0, -1)):
            lift = np.array([16.0, 10.0, 0.0, -10.0]) * way
            q = np.array([[x, y, z + h] for (x, y), h in zip(p, lift)])
            s.quads((q[::-1] if way > 0 else q)[None], STONE if i % 2 else PALE)
        d = p[1] / np.linalg.norm(p[1])
        for z in (43.0, -43.0):
            s.tube([(*(d * 34.0), z), (*(d * (R - 14.0)), z)], 2.4, LINE, 6)
    s.ball(46.0, METAL, (0, 0, 0), 16, 32, (1.0, 1.0, 1.15))


def lance(s, R=420.0):
    """Four rails that stand on the ring and lean in to one point: it fires out along Z."""
    top = 2300.0
    for i in range(4):
        m = place(roll=-(90.0 * i + 45.0))
        for a, b, w in ((0.0, 0.34, 1.0), (0.35, 0.68, 0.82), (0.69, 1.0, 0.64)):
            p, q = (np.array([0.0, R + 210.0 - 150.0 * t * t, 120.0 + (top - 120.0) * t]) for t in (a, b))
            long = float(np.linalg.norm(q - p))
            tip = math.degrees(math.atan2(-(q - p)[1], (q - p)[2]))
            k = m @ place(tuple((p + q) / 2), pitch=tip)
            s.box((96.0 * w, 130.0 * w, long * 0.985), STONE, 9.0, matrix=k)
            s.box((30.0 * w, 20.0, long * 0.94), DEEP, 2.0, matrix=k @ place((0, -66.0 * w, 0)))
            s.box((7.0, 5.0, long * 0.90), LINE, matrix=k @ place((0, -77.0 * w, 0)))
            s.boxes([(0, 0, z) for z in np.linspace(-long * 0.40, long * 0.40, 7)], [(112.0 * w, 146.0 * w, 16.0)] * 7,
                    METAL, 3.0, matrix=k)
    for t in (0.345, 0.685, 0.99):  # rings that tie them
        r, z = R + 210.0 - 150.0 * t * t, 120.0 + (top - 120.0) * t
        s.lathe([(r - 26, -24), (r + 34, -24), (r + 40, 0), (r + 34, 24), (r - 26, 24), (r - 32, 0), (r - 26, -24)],
                PALE,
                96, place((0, 0, z), pitch=90))
        s.lathe([(r - 32.6, -3), (r - 34.0, 0), (r - 32.6, 3)][::-1], LINE, 96, place((0, 0, z), pitch=90))


__all__ = ["GREY", "grey", "lance", "well"]
