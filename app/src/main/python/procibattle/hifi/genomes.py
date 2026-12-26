"""How Genome Corp's ships look (rules: procibattle.genomeships): hulls.make("fighter!genome", "aumbrel") comes here.

    paint(s)         # dark plates with a red light in every seam, before the hull is built
    dress(s)         # and after it: a double helix along the spine, and four docks for small ships, out on arms
    car(s)           # and the car, whole
    suit(s)          # a scout's, an interceptor's or a fighter's, whole: a cockpit, beams, engines and four long arms
"""
import math

import numpy as np

from .. import genomeships
from .geo import Solid, place
from .strange import _Skin

FIBRE = ("rubber", (0.20, 0.055, 0.075))


def paint(s):
    from .mechs import GENOME
    s.look = GENOME


def _joint(s, p, r):
    s.body.ball(r, s.of("metal"), p, 12, 18)
    s.body.ball(r * 0.62, s.shine, p, 8, 14, (1.0, 1.0, 1.75))


def _limb(s, p, q, r, thin=0.72):
    """A length of arm: fibre inside, plates round it, a line of light."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    s.body.tube([p, q], [r * 0.62, r * 0.62 * thin], FIBRE, 14)
    for a, b, k in ((0.10, 0.46, 1.0), (0.52, 0.90, thin)):
        s.body.tube([p + (q - p) * a, p + (q - p) * (a + 0.05), p + (q - p) * (b - 0.05), p + (q - p) * b],
                    [r * 0.7 * k, r * k, r * 0.94 * k, r * 0.62 * k], s.of("main", "composite"), 8)
    s.body.tube([p + (q - p) * 0.465, p + (q - p) * 0.515], r * 0.80, s.shine, 12)


def _claw(s, at, way, long, r, n=3):
    """Fingers that close on something: from at, along way."""
    way = np.asarray(way, float) / np.linalg.norm(way)
    side = np.cross(way, (0.0, 0.0, 1.0))
    side /= max(1e-6, np.linalg.norm(side))
    for i in range(n):
        a = 2 * math.pi * i / n + math.pi / 6
        out = side * math.cos(a) + np.cross(way, side) * math.sin(a)
        p = [np.asarray(at) + out * r * 0.8, np.asarray(at) + way * long * 0.5 + out * r * 2.4,
             np.asarray(at) + way * long + out * r * 1.3]
        s.body.tube(p, [r * 0.62, r * 0.5, r * 0.18], s.of("second", "composite"), 10)


def suit(s):
    """A cockpit under glass, not much behind it but engines, and four arms that hang from its shoulders."""
    L, b = s.long, s.body
    s.macro = 0.0
    f = s.loft([(-0.36, 0.030, 0.030, 0.022, 0.012), (-0.30, 0.066, 0.052, 0.040, 0.008), (-0.10, 0.082, 0.060, 0.050),
                (0.12, 0.076, 0.055, 0.048), (0.28, 0.050, 0.036, 0.034, -0.004), (0.40, 0.014, 0.010, 0.010, -0.010)])
    s.clad(f, L * 0.055, stripe=(0.30, 0.34))
    s.canopy(0.12 * L, 0.040 * L, 0.120 * L, 0.055 * L, 0.27 * L, 2)
    for e in (-1, 1):  # what fires ahead: a long emitter either side, in rings
        x = e * 0.085 * L
        m = place((x, -0.012 * L, 0.12 * L), pitch=90)
        b.lathe([(0, -0.15 * L), (0.016 * L, -0.14 * L), (0.020 * L, -0.02 * L), (0.013 * L, 0.02 * L),
                 (0.010 * L, 0.17 * L), (0.014 * L, 0.18 * L), (0.014 * L, 0.20 * L), (0.006 * L, 0.20 * L),
                 (0.006 * L, 0.17 * L)], s.of("metal"), 20, m)
        for i in range(4):
            b.lathe([(0.012 * L, 0.0), (0.0175 * L, 0.003 * L), (0.0175 * L, 0.009 * L), (0.012 * L, 0.012 * L)],
                    s.shine if i % 2 else s.of("mark"), 20, m @ place((0, (0.04 + 0.03 * i) * L, 0)))
        s.guns.append((x, -0.012 * L, 0.32 * L))
        # a mount on each shoulder, for whatever's wanted
        b.box((0.050 * L, 0.018 * L, 0.10 * L), s.of("main", "composite"), 0.006 * L,
              (e * 0.095 * L, 0.052 * L, -0.12 * L), (0.8, 0.8))
        s.gun((e * 0.112 * L, 0.066 * L, -0.06 * L), 0.16 * L, 0.0085 * L)
    s.nozzle((0.058 * L, 0.012 * L, -0.345 * L), 0.034 * L)
    s.nozzle((0.0, 0.052 * L, -0.30 * L), 0.022 * L, both=False)
    for z, reach, foot in ((0.13, 0.20, 0.17), (-0.19, -0.27, -0.24)):  # the arms: closed on what's under it
        for e in (-1, 1):
            a = (e * 0.080 * L, -0.004 * L, z * L)
            q = (e * 0.255 * L, 0.050 * L, reach * L)
            w = (e * 0.165 * L, -0.130 * L, (reach + foot) / 2 * L)
            t = (e * 0.075 * L, -0.185 * L, foot * L)
            _limb(s, a, q, 0.022 * L, 0.85)
            _limb(s, q, w, 0.019 * L)
            for p, r in ((a, 0.026), (q, 0.023), (w, 0.018)):
                _joint(s, p, r * L)
            b.tube([w, t], [0.012 * L, 0.009 * L], s.of("metal"), 12)
            _claw(s, t, (-e * 0.6, -1.0, 0.0), 0.05 * L, 0.0085 * L)
    _helix(s, _Skin(s), -0.28, -0.04, 0.006 * L)
    s.light((0.255 * L, 0.078 * L, 0.20 * L), (0.1, 1.0, 0.2), 0.0, both=True, r=0.012 * L)
    s.light((0.0, 0.085 * L, -0.26 * L), s.look["glow"], 1.1, r=0.012 * L)
    s.airlock((0.0, -0.050 * L, -0.02 * L), (0.0, -1.0, 0.0), 0.022 * L)
    s.legs([(0.055 * L, -0.03 * L, 0.16 * L), (0.055 * L, -0.03 * L, -0.20 * L)], -0.25 * L, 0.009 * L)


def car(s):
    """The car: low, long in the nose, glass from door to door, and a pod that hovers at each corner."""
    L, b = s.long, s.body
    s.macro = 0.0
    f = s.loft([(-0.485, 0.090, 0.020, 0.014, 0.020), (-0.44, 0.128, 0.044, 0.034, 0.012),
                (-0.20, 0.140, 0.056, 0.046, 0.004), (0.10, 0.134, 0.046, 0.046, 0.0),
                (0.34, 0.112, 0.030, 0.038, -0.006), (0.45, 0.080, 0.018, 0.026, -0.012),
                (0.495, 0.040, 0.008, 0.012, -0.018)], n=(3.0, 2.6))
    s.clad(f, L * 0.09, bits=0.0)
    s.canopy(-0.03 * L, 0.036 * L, 0.225 * L, 0.090 * L, 0.46 * L, 2)
    for e in (-1, 1):
        # arches over the pods, one long blade from nose to tail between them
        for z, r in ((0.27, 0.070), (-0.29, 0.080)):
            m = place((e * 0.148 * L, -0.030 * L, z * L))
            b.lathe([(r * 0.62 * L, -0.026 * L), (r * L, -0.020 * L), (r * 1.04 * L, 0.002 * L),
                     (r * 0.86 * L, 0.026 * L),
                     (r * 0.30 * L, 0.038 * L), (0, 0.040 * L)], s.of("main", "composite"), 32, m)
            b.lathe([(0, -0.012 * L), (r * 0.60 * L, -0.014 * L), (r * 0.62 * L, -0.026 * L)], s.of("dark", "metal"),
                    32, m)
            b.lathe([(r * 0.34 * L, -0.0165 * L), (r * 0.42 * L, -0.0165 * L), (r * 0.42 * L, -0.0135 * L)], s.shine,
                    32, m)
            b.lathe([(r * 0.70 * L, 0.0315 * L), (r * 0.76 * L, 0.0320 * L), (r * 0.80 * L, 0.0290 * L)], s.shine, 32,
                    m)
            for i in range(9):
                a = 2 * math.pi * i / 9
                b.box((r * 0.05 * L, 0.004 * L, r * 0.50 * L), s.of("metal"), 0, matrix=m @ place(
                    (0, -0.019 * L, 0), yaw=math.degrees(a)) @ place((0, 0, r * 0.33 * L)))
            s.lights.append(((e * 0.148 * L, -0.065 * L, z * L), s.look["glow"], 0.0))
        b.box((0.012 * L, 0.030 * L, 0.36 * L), s.of("second", "composite"), 0.004 * L,
              (e * 0.150 * L, -0.020 * L, -0.01 * L),
              (1.0, 0.92))
        b.box((0.004 * L, 0.004 * L, 0.34 * L), s.shine, 0.001 * L, (e * 0.1572 * L, -0.014 * L, -0.01 * L))
        # lamps: a line ahead, a line behind
        b.tube([(e * 0.036 * L, 0.000 * L, 0.478 * L), (e * 0.078 * L, 0.005 * L, 0.448 * L),
                (e * 0.108 * L, 0.012 * L, 0.385 * L)], 0.0045 * L, ("lit", (1.0, 0.97, 0.92), 3.0), 8)
        s.lights.append(((e * 0.08 * L, 0.004 * L, 0.46 * L), (1.0, 0.97, 0.92), 0.0))
        b.box((0.075 * L, 0.006 * L, 0.006 * L), ("lit", (1.0, 0.06, 0.10), 3.0), 0.001 * L,
              (e * 0.068 * L, 0.052 * L, -0.462 * L))
        # a fin each side of the tail
        b.box((0.008 * L, 0.075 * L, 0.115 * L), s.of("main", "composite"), 0.003 * L,
              (e * 0.110 * L, 0.082 * L, -0.42 * L),
              (0.7, 0.45), (0.0, -0.030 * L))
        b.box((0.003 * L, 0.004 * L, 0.060 * L), s.shine, 0, (e * 0.110 * L, 0.1215 * L, -0.45 * L))
        for i in range(3):  # louvres behind the glass
            b.box((0.050 * L, 0.004 * L, 0.014 * L), s.of("dark", "metal"), 0.001 * L,
                  (e * 0.050 * L, (0.061 - 0.003 * i) * L, (-0.315 - 0.028 * i) * L))
    b.box((0.232 * L, 0.006 * L, 0.036 * L), s.of("second", "composite"), 0.002 * L, (0, 0.122 * L, -0.462 * L))
    s.nozzle((0.056 * L, 0.018 * L, -0.462 * L), 0.026 * L)
    # the laser: in the nose, where a badge would be
    b.lathe([(0.016 * L, -0.05 * L), (0.016 * L, 0.004 * L), (0.011 * L, 0.010 * L), (0.008 * L, 0.010 * L),
             (0.007 * L, -0.004 * L), (0, -0.004 * L)], s.of("metal"), 20, place((0, -0.020 * L, 0.485 * L), pitch=90))
    b.ball(0.0065 * L, s.shine, (0, -0.020 * L, 0.484 * L), 8, 12)
    s.guns.append((0.0, -0.020 * L, 0.50 * L))
    s.docks.append(((-0.16 * L, 0.0, -0.02 * L), (-1.0, 0.0, 0.0)))
    s.parts["gear"], s.foot = Solid(), -0.150 * L  # (it doesn't touch the ground)


def _helix(s, f, z0, z1, r, off=0.0):
    """Two strands that wind round each other along the top of it, with rungs."""
    n = 72 if s.detail > 0.45 else 36
    zs = np.linspace(z0, z1, n)
    top = np.array([f.top(z, off) for z in np.linspace(z0, z1, 15)])
    y = np.interp(zs, np.linspace(z0, z1, 15), np.convolve(np.pad(top, 2, "edge"), np.ones(5) / 5, "valid"))
    y = np.maximum(y, np.interp(zs, np.linspace(z0, z1, 15), top)) + r * 2.3
    a = np.linspace(0, 2 * math.pi * max(2, round((z1 - z0) * s.long / (r * 15))), n)
    one, two = (np.stack([e * np.cos(a) * r * 1.9 + off * s.long, y + e * np.sin(a) * r * 1.9, zs * s.long], 1)
                for e in (1, -1))
    s.body.tube(one, r * 0.62, s.shine, 8)
    s.body.tube(two, r * 0.62, s.of("second", "composite"), 8)
    for i in range(3, n - 2, 4):
        s.body.tube([one[i], two[i]], r * 0.26, s.of("metal"), 6)


def dress(s):
    f, long = _Skin(s), s.long
    _helix(s, f, -0.30, 0.02, max(0.10, long * (0.0055 if long < 100 else 0.0036)))
    for i in range(genomeships.OUTSIDE):
        (x, y, z), _ = genomeships.hold_of(s.kind, i)
        e = 1 if x > 0 else -1
        k = max(-0.36, min(0.30, z / long))
        root = np.array([e * (f.side(k) * 0.90 if long < 100 else abs(x) - 15.0), 0.0, k * long])
        elbow = np.array([e * (abs(root[0]) + (abs(x) - abs(root[0])) * 0.5), 7.5, (root[2] + z) / 2])
        hand = np.array([x, 6.2, z])
        thick = 0.62 if long < 100 else 0.95
        _limb(s, root, elbow, thick, 0.9)
        _limb(s, elbow, hand, thick * 0.9, 0.85)
        for p in (root, elbow, hand):
            _joint(s, p, thick * 1.15)
        s.body.box((1.5, 0.55, 8.5), s.of("main", "composite"), 0.16, (x, 5.6, z), (0.7, 0.85))  # what holds her
        s.body.box((0.5, 0.16, 7.0), s.shine, 0.04, (x, 5.32, z))
        for q in (-3.4, 3.4):
            for w in (-1, 1):
                p = [(x + w * 0.6, 5.6, z + q), (x + w * 2.1, 4.6, z + q), (x + w * 1.5, 2.9, z + q)]
                s.body.tube(p, [0.24, 0.20, 0.10], s.of("second", "composite"), 10)
        s.light((x, 6.5, z), s.look["glow"], 1.3, r=0.22)
