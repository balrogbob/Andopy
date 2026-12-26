"""What stands about out in the open, in high detail: the pieces a base is built from, a skiff, landmarks of old and
new, and the big and small things of space that aren't ships: gates, cargo adrift, missiles, probes.

    wall = afield.make("wall", "league")                         # a geo.Solid, kept: don't change it
    court = afield.make("ruin", seed=3)

PIECES stand on a grid of 4 m, 3.2 m a floor, with their floor's top at 0.2 (wall, window and doorway are on the +Z
edge; turn them for the others): procibattle.outland builds with them. SITES are whole landmarks, middle at (0, 0):
ruin, camp, stone, bones, lost, wreck, nest, cave (its mouth), front (where there's been fighting). BIG: what a
builder mech puts up (procibattle.mechs.WORKS). SMALL: skiff, relic, tablet, clutch,
pod, probe, missile, lifeboat. OUT, what guards a system (procibattle.holdings): satellite, mine, platform. And the
gate, its hole along Z, afield.GATE metres from its middle to its rim; the hollow world's well, open and well_shut,
as wide; and the lance that's built onto it.
"""
import math

import numpy as np

from ..noise import rng_for
from .geo import Solid, place
from .rooms import KITS
from .wild import rock

PIECES = ("floor", "wall", "window", "doorway", "roof", "stair", "lamp", "crate", "bench", "bed", "extractor",
          "planter", "beacon", "turret", "pad", "fire")
SITES = ("ruin", "camp", "stone", "bones", "lost", "wreck", "nest", "cave", "front", "vault")
BIG = ("big_wall", "big_tower", "big_bay", "big_drill", "big_dome", "big_uplink")
SMALL = ("crater", "skiff", "relic", "tablet", "clutch", "pod", "probe", "missile", "lifeboat")
OUT = ("satellite", "mine", "platform")
KINDS = PIECES + SITES + BIG + SMALL + OUT + ("gate", "well", "well_shut", "lance")
GATE = 420.0
GLOW = {
    "league": (0.35, 0.7, 1.0), "aumbrel": (0.3, 1.0, 0.95), "grown": (0.5, 1.0, 0.35), "cut": (0.8, 0.45, 1.0),
    "engine": (1.0, 0.3, 0.15), "patched": (1.0, 0.6, 0.2)
}
STONES = [(0.42, 0.39, 0.35), (0.34, 0.35, 0.38), (0.50, 0.42, 0.32), (0.30, 0.33, 0.30)]
DARK, STEEL, BLACK = ("composite", (0.15, 0.15, 0.17)), ("metal", (0.55, 0.56, 0.60)), ("rubber", (0.06, 0.06, 0.07))
_made = {}


class _Look:

    def __init__(self, style):
        k = KITS[style]
        self.wall, self.trim, self.glow = k["wall"], k["trim"], ("lit", GLOW[style], 2.0)
        self.soft = ("lit", GLOW[style], 0.7)


def make(kind, style="league", seed=0):
    """A Solid: see the module doc."""
    key = kind, style, seed
    if key not in _made:
        if kind not in KINDS:
            raise ValueError(f"unknown thing {kind!r}")
        s = Solid()
        globals()["_" + kind](s, _Look(style), rng_for("afield", kind, style, seed))
        _made[key] = s
    return _made[key]


# ---------------------------------------------------------------------- a base
def _floor(s, k, r):
    s.box((4.0, 0.5, 4.0), ("concrete", (0.42, 0.42, 0.44)), 0.03, (0, -0.06, 0))
    c = [(x, 0.195, z) for x in (-0.985, 0.985) for z in (-0.985, 0.985)]
    s.boxes(c, [(1.92, 0.05, 1.92)] * 4, ("plating", (0.50, 0.51, 0.54)), 0.02)
    s.boxes([(x, 0.2, z) for x in (-1.88, 1.88) for z in (-1.88, 1.88)], [(0.09, 0.06, 0.09)] * 4, STEEL, 0.01)


def _posts(s, k, high=3.2):
    s.boxes([(x, high / 2 + 0.2, 2.0) for x in (-1.94, 1.94)], [(0.14, high, 0.24)] * 2, k.trim, 0.02)
    s.box((3.9, 0.16, 0.26), k.trim, 0.02, (0, 3.32, 2.0))
    s.box((3.9, 0.14, 0.26), DARK, 0.02, (0, 0.27, 2.0))


def _wall(s, k, r):
    _posts(s, k)
    s.box((3.76, 2.95, 0.10), DARK, 0, (0, 1.78, 2.0))
    for z, side in ((2.075, 1), (1.925, -1)):
        s.boxes([(x, y, z) for x in (-1.25, 0, 1.25) for y in (0.97, 2.52)],
                [(1.20, h, 0.07) for _ in range(3) for h in (1.2, 1.38)], k.wall, 0.02)
        s.box((3.7, 0.05, 0.05), k.soft, 0, (0, 1.70, z + side * 0.005))
    s.boxes([(x, 1.70, z) for x in (-1.7, 1.7) for z in (1.87, 2.13)], [(0.07, 0.10, 0.03)] * 4, STEEL, 0.01)


def _window(s, k, r):
    _posts(s, k)
    for z in (1.93, 2.07):
        s.boxes([(-1.58, 1.78, z), (1.58, 1.78, z), (0, 0.72, z), (0, 2.98, z)], [(0.6, 2.95, 0.09), (0.6, 2.95, 0.09),
                                                                                  (2.56, 0.84, 0.09),
                                                                                  (2.56, 0.56, 0.09)], k.wall, 0.02)
    s.boxes([(0, 1.13, 2.0), (0, 2.71, 2.0), (-1.29, 1.92, 2.0), (1.29, 1.92, 2.0), (0, 1.92, 2.0)],
            [(2.6, 0.07, 0.27)] * 2 + [(0.07, 1.62, 0.27)] * 2 + [(0.05, 1.55, 0.10)], k.trim, 0.012)
    s.box((2.55, 1.55, 0.03), ("glass", (0.30, 0.42, 0.48)), 0, (0, 1.92, 2.0))


def _doorway(s, k, r):
    _posts(s, k)
    for z in (1.93, 2.07):
        s.boxes([(-1.40, 1.78, z), (1.40, 1.78, z), (0, 2.94, z)], [(0.96, 2.95, 0.09)] * 2 + [(1.86, 0.62, 0.09)],
                k.wall, 0.02)
    s.boxes([(-0.92, 1.45, 2.0), (0.92, 1.45, 2.0), (0, 2.66, 2.0)], [(0.10, 2.45, 0.30)] * 2 + [(1.94, 0.10, 0.30)],
            k.trim, 0.02)
    s.boxes([(-0.855, 1.45, 2.0), (0.855, 1.45, 2.0), (0, 2.60, 2.0)], [(0.02, 2.2, 0.05)] * 2 + [(1.7, 0.02, 0.05)],
            k.glow)
    s.box((1.8, 0.05, 0.6), ("tread", (0.4, 0.4, 0.42)), 0.01, (0, 0.215, 2.0))


def _roof(s, k, r):
    s.box((4.0, 0.12, 4.0), DARK, 0.02, (0, 3.24, 0))
    s.boxes([(x, 3.15, 0) for x in (-1.3, 0, 1.3)], [(0.14, 0.16, 3.9)] * 3, k.trim, 0.02)
    s.boxes([(x, 3.34, 0) for x in (-1.5, -0.5, 0.5, 1.5)], [(0.95, 0.10, 3.96)] * 4, k.wall, 0.03, top=(0.92, 1.0))
    s.box((1.6, 0.03, 0.10), ("lit", (1.0, 0.95, 0.85), 1.6), 0, (0, 3.16, 1.1))


def _stair(s, k, r):
    n = 14
    s.boxes([(0, 0.2 + 3.2 * (i + 0.5) / n, 4.0 * ((i + 0.5) / n - 0.5)) for i in range(n)], [(1.7, 0.06, 0.34)] * n,
            ("tread", (0.45, 0.46, 0.48)), 0.01)
    long, tip = math.hypot(4.0, 3.2), -math.degrees(math.atan2(3.2, 4.0))
    for x in (-0.9, 0.9):
        s.box((0.08, 0.26, long), k.trim, 0.02, matrix=place((x, 1.76, 0), pitch=tip))
        s.tube([(x, 1.15, -1.95), (x, 4.35, 2.05)], 0.028, STEEL, 10)
        for i in range(5):
            y, z = 0.2 + 3.2 * (i + 0.5) / 5, 4.0 * ((i + 0.5) / 5 - 0.5)
            s.tube([(x, y, z), (x, y + 0.98, z)], 0.02, STEEL, 8)


def _lamp(s, k, r):
    s.lathe([(0.0, 0.2), (0.26, 0.2), (0.26, 0.25), (0.10, 0.32), (0.055, 0.40), (0.045, 2.35), (0.09, 2.42),
             (0.09, 2.50), (0, 2.50)], k.trim, 20)
    s.lathe([(0.10, 2.50), (0.15, 2.62), (0.15, 2.80), (0.10, 2.90)], ("lit", (1.0, 0.92, 0.76), 3.0), 20)
    s.lathe([(0.17, 2.88), (0.20, 2.93), (0.0, 3.0)], k.wall, 20)


def _crate(s, k, r):
    s.box((1.1, 0.72, 0.8), k.wall, 0.04, (0, 0.62, 0))
    s.box((1.14, 0.14, 0.84), k.trim, 0.03, (0, 1.02, 0))
    s.boxes([(x, 0.62, z) for x in (-0.53, 0.53) for z in (-0.38, 0.38)], [(0.10, 0.84, 0.10)] * 4, DARK, 0.02)
    s.boxes([(x, 0.24, 0) for x in (-0.4, 0.4)], [(0.12, 0.09, 0.78)] * 2, BLACK, 0.01)
    s.box((0.26, 0.10, 0.03), STEEL, 0.01, (0, 0.90, 0.41))
    s.box((0.16, 0.03, 0.02), k.glow, 0, (0, 0.99, 0.425))


def _bench(s, k, r):
    s.box((2.1, 0.09, 0.85), ("metal", (0.42, 0.43, 0.46)), 0.02, (0, 1.10, 0))
    s.boxes([(x, 0.63, 0) for x in (-0.85, 0.85)], [(0.32, 0.86, 0.72)] * 2, k.wall, 0.03)
    s.boxes([(x, y, 0.37) for x in (-0.85, 0.85) for y in (0.42, 0.66, 0.90)], [(0.24, 0.18, 0.02)] * 6, DARK, 0.01)
    s.box((2.1, 0.9, 0.05), DARK, 0.02, (0, 1.65, -0.40))
    s.box((0.7, 0.42, 0.02), ("lit", (0.12, 0.42, 0.55), 1.0), 0, (-0.6, 1.72, -0.365))
    for i in range(5):
        x = 0.05 + i * 0.2
        s.box((0.035, 0.30 + 0.05 * (i % 3), 0.03), STEEL, 0.006, (x, 1.72, -0.355))
        s.box((0.06, 0.09, 0.05), [k.trim, k.wall, BLACK][i % 3], 0.012, (x, 1.90, -0.35))
    s.box((0.26, 0.16, 0.22), k.trim, 0.02, (0.72, 1.23, 0.12))
    s.lathe([(0.03, 0), (0.03, 0.34), (0.05, 0.36), (0.0, 0.40)], STEEL, 14, place((0.72, 1.30, 0.12), pitch=70,
                                                                                   yaw=200))
    s.lathe([(0.0, 0), (0.09, 0), (0.09, 0.16), (0.0, 0.16)], ("foil", (0.75, 0.60, 0.35)), 18,
            place((0.25, 1.145, 0.15)))


def _bed(s, k, r):
    s.box((1.05, 0.22, 2.15), k.wall, 0.04, (0, 0.40, 0))
    s.box((0.94, 0.20, 2.0), ("cloth", (0.70, 0.70, 0.68)), 0.07, (0, 0.60, 0))
    s.box((1.0, 0.13, 1.35), ("cloth", tuple(0.55 * c + 0.1 for c in k.glow[1])), 0.055, (0, 0.68, 0.32))
    s.box((0.66, 0.14, 0.36), ("cloth", (0.86, 0.86, 0.84)), 0.065, (0, 0.76, -0.76))
    s.box((1.05, 0.75, 0.09), k.trim, 0.03, (0, 0.68, -1.09))
    s.box((0.7, 0.03, 0.02), k.soft, 0, (0, 0.95, -1.04))


def _extractor(s, k, r):
    s.lathe([(1.15, 0.2), (1.15, 0.45), (0.95, 0.60), (0.95, 0.75), (0.35, 0.80)], k.wall, 32)
    s.lathe([(0.34, 0.2), (0.34, 2.7), (0.28, 2.85), (0.0, 2.85)], STEEL, 24)
    s.lathe([(0.46, 1.5), (0.52, 1.56), (0.52, 2.2), (0.46, 2.26)], k.trim, 24)
    for a in range(4):
        m = place(yaw=90 * a + 45)
        s.box((0.12, 0.12, 1.5), k.trim, 0.02, matrix=m @ place((0, 1.15, 0.85), pitch=52))
        s.box((0.5, 0.18, 0.5), DARK, 0.04, matrix=m @ place((0, 0.29, 1.35)))
        s.tube([tuple((m @ np.array([0.1, y, z, 1]))[:3]) for y, z in ((0.5, 0.9), (0.9, 0.7), (1.6, 0.5))], 0.03,
               BLACK, 8)
    s.lathe([(0.525, 1.80), (0.535, 1.82), (0.535, 1.90), (0.525, 1.92)], k.glow, 24)
    s.box((0.7, 0.8, 0.6), k.wall, 0.04, (0.0, 1.05, -0.98))


def _planter(s, k, r):
    s.box((2.4, 0.5, 1.2), k.wall, 0.04, (0, 0.45, 0))
    s.box((2.24, 0.06, 1.04), ("rock", (0.16, 0.11, 0.08)), 0, (0, 0.70, 0))
    from .wild import plant
    for i in range(4):
        for j in (-1, 1):
            s.merge(plant("fern", int(r.integers(1, 5)), ((0.22, 0.48, 0.18), (0.5, 0.6, 0.2)), 0.55, 0.25),
                    place((-0.85 + i * 0.56, 0.70, j * 0.26), yaw=float(r.uniform(0, 360))))
    for x in (-1.12, 1.12):
        s.tube([(x, 0.7, 0), (x, 1.75, 0)], 0.025, STEEL, 8)
    s.box((2.3, 0.07, 0.24), k.trim, 0.02, (0, 1.78, 0))
    s.box((2.1, 0.02, 0.14), ("lit", (0.95, 0.7, 1.0), 2.0), 0, (0, 1.74, 0))


def _beacon(s, k, r):
    s.lathe([(0.7, 0.2), (0.7, 0.34), (0.3, 0.5), (0.16, 0.7), (0.10, 3.6), (0.22, 3.7), (0.22, 3.86), (0, 3.9)],
            k.trim, 24)
    for a in range(3):
        s.box((0.05, 0.9, 0.5), k.wall, 0.015, matrix=place((0, 0.75, 0), yaw=120 * a) @ place((0, 0, 0.4), pitch=-28))
    s.ball(0.17, ("lit", k.glow[1], 4.0), (0, 4.05, 0), 10, 18)
    for y in (2.2, 2.6, 3.0):
        s.lathe([(0.11, y), (0.24, y + 0.03), (0.24, y + 0.07), (0.11, y + 0.1)], STEEL, 20)


def _turret(s, k, r):
    s.lathe([(0.7, 0.2), (0.7, 0.4), (0.45, 0.55), (0.32, 0.9), (0.32, 1.25), (0.42, 1.3), (0.42, 1.4), (0, 1.4)],
            k.trim, 24)
    s.box((0.75, 0.5, 0.95), k.wall, 0.06, (0, 1.65, 0), (0.8, 0.85))
    for x in (-0.2, 0.2):
        s.lathe([(0.055, 0), (0.055, 0.9), (0.08, 0.92), (0.08, 1.08), (0.04, 1.08), (0.04, 0.95)], STEEL, 16,
                place((x, 1.65, 0.4), pitch=90))
    s.box((0.34, 0.10, 0.04), k.glow, 0, (0, 1.80, 0.455))


def _pad(s, k, r):
    s.lathe([(10.0, -1.2), (10.0, 0.16), (9.8, 0.26), (0.0, 0.26)], ("concrete", (0.36, 0.36, 0.38)), 48)
    s.lathe([(9.0, 0.262), (9.0, 0.29), (8.6, 0.29), (8.6, 0.262)], ("hazard", (0.85, 0.62, 0.15)), 64)
    s.lathe([(3.4, 0.262), (3.4, 0.285), (3.1, 0.285), (3.1, 0.262)], k.wall, 48)
    for a in range(12):
        s.lathe([(0.16, 0.26), (0.16, 0.36), (0.08, 0.42), (0, 0.42)], k.glow, 12,
                place((math.sin(a * math.pi / 6) * 9.45, 0, math.cos(a * math.pi / 6) * 9.45)))
    s.box((1.2, 0.5, 1.2), ("tread", (0.42, 0.42, 0.45)), 0.03, (0, -0.02, 10.1))


def _fire(s, k, r):
    s.lathe([(0.45, 0.2), (0.45, 0.3), (0.30, 0.36), (0.30, 0.9), (0.40, 0.95), (0.40, 1.02), (0.0, 1.05)], k.trim, 24)
    s.lathe([(0.31, 0.42), (0.315, 0.44), (0.315, 0.84), (0.31, 0.86)], ("lit", (1.0, 0.45, 0.12), 2.4), 24)
    s.boxes([(math.sin(a) * 0.33, 0.64, math.cos(a) * 0.33) for a in np.arange(10) * 0.628], [(0.03, 0.56, 0.03)] * 10,
            STEEL)


# ---------------------------------------------------------------------- landmarks
def _stone_of(s, r, size, at, tall=1.0, tone=None, detail=0.35, yaw=None):
    c = tone or STONES[int(r.integers(4))]
    m = place(at, yaw=float(r.uniform(0, 360)) if yaw is None else yaw)
    m[:3, :3] = m[:3, :3] @ np.diag([1.0, tall, 1.0])
    s.merge(rock(int(r.integers(1, 7)), size, detail, c), m)


def _ruin(s, k, r):
    tone = STONES[int(r.integers(4))]
    look, lit = ("concrete", tone), ("lit", (0.35, 0.95, 0.85), 1.4)
    n = int(r.integers(9, 14))
    s.lathe([(13.0, -2.0), (13.0, 0.10), (12.7, 0.20), (0, 0.20)], ("concrete", tuple(0.8 * c for c in tone)), 60)
    s.lathe([(4.2, 0.2), (4.2, 0.45), (4.0, 0.5), (0.0, 0.5)], look, 48)
    s.lathe([(1.0, 0.5), (0.9, 0.6), (0.55, 0.9), (0.55, 1.1), (0.8, 1.25), (0.8, 1.32), (0, 1.32)], look, 8)
    for ring in (5.6, 8.4, 11.6):
        s.lathe([(ring, 0.205), (ring + 0.02, 0.215), (ring + 0.14, 0.215), (ring + 0.16, 0.205)], ("lit", lit[1], 0.5),
                64)
    tops = []
    for i in range(n):
        a = 2 * math.pi * i / n
        h = 6.5 if r.random() < 0.45 else float(r.uniform(1.2, 5.0))
        x, z = math.sin(a) * 10.4, math.cos(a) * 10.4
        m = place((x, 0.2, z), yaw=math.degrees(a), roll=float(r.uniform(-3, 3)) if h < 6 else 0.0)
        s.lathe([(0.95, 0), (0.95, 0.35), (0.72, 0.5), (0.66, h * 0.5), (0.62, h), (0.5, h + 0.02),
                 (0, h + (0.06 if h > 6 else -0.12))], look, 10, m)
        for j in range(int(h / 0.9)):
            s.boxes([(0, 0.8 + 0.9 * j, -0.665 + 0.012 * j)], [(0.10, 0.5 * float(r.uniform(0.3, 1.0)), 0.03)],
                    lit if r.random() < 0.5 else look, 0, matrix=m)
        if h > 6:
            s.box((1.9, 0.5, 1.9), look, 0.08, matrix=m @ place((0, h + 0.25, 0)))
            tops.append(i)
        else:  # the rest of it lies by
            b = a + float(r.uniform(-0.2, 0.2))
            s.lathe([(0.62, 0), (0.60, 6.0 - h), (0, 6.0 - h)], look, 10,
                    place((math.sin(b) * 13, 0.45, math.cos(b) * 13), yaw=float(r.uniform(0, 360)), pitch=88))
    for i in tops:
        if (i + 1) % n in tops:
            a, b = (2 * math.pi * (i + e) / n for e in (0, 1))
            p, q = (np.array([math.sin(t) * 10.4, 7.55, math.cos(t) * 10.4]) for t in (a, b))
            d = q - p
            s.box((1.3, 0.8, float(np.linalg.norm(d)) + 1.2), look, 0.08,
                  matrix=place(tuple((p + q) / 2), yaw=math.degrees(math.atan2(d[0], d[2]))))
    for _ in range(9):
        a, d = r.uniform(0, 2 * math.pi), r.uniform(5, 17)
        s.box(tuple(r.uniform(0.5, 1.6, 3)), look, 0.09, matrix=place((math.sin(a) * d, 0.25, math.cos(a) * d),
                                                                      *map(float, r.uniform(-30, 30, 3))))


def _camp(s, k, r):
    cloth = [(0.38, 0.33, 0.26), (0.30, 0.34, 0.28), (0.42, 0.28, 0.22)]
    for i in range(int(r.integers(3, 6))):
        a = i * 1.7 + float(r.uniform(-0.2, 0.2))
        m = place((math.sin(a) * 11, 0, math.cos(a) * 11), yaw=math.degrees(a) + 180)
        c = ("cloth", cloth[int(r.integers(3))])
        pts = np.array([[(x * (1 - 0.25 * t * t), 2.3 * math.cos(math.radians(x * 38)) - 0.55 * abs(t) * 0.4, z)
                         for x in np.linspace(-2.35, 2.35, 17)]
                        for t, z in zip(np.linspace(-1, 1, 9), np.linspace(-2.4, 2.4, 9))])
        pts[..., 1] = np.maximum(pts[..., 1], -0.05)
        for f in (False, True):
            sheet = Solid().grid(pts + (0, -0.02 * f, 0), c, flip=f, open_=0.5 if f else 1.0)
            s.merge(sheet, m)
        for z in (-2.3, 2.3):
            s.merge(
                Solid().tube([(-2.3, 0, z), (-1.2, 1.7, z), (0, 2.15, z), (1.2, 1.7, z), (2.3, 0, z)], 0.035, STEEL, 8),
                m)
        s.box((0.8, 0.14, 1.9), ("cloth", (0.24, 0.26, 0.30)), 0.06, matrix=m @ place((-0.9, 0.12, -0.3)))
        s.box((0.7, 0.5, 0.5), DARK, 0.04, matrix=m @ place((1.2, 0.25, -1.2)))
    for i in range(12):  # the fire
        a = i * 0.524
        _stone_of(s, r, 0.35, (math.sin(a) * 1.05, 0.05, math.cos(a) * 1.05), detail=0.15)
    for i in range(5):
        s.lathe([(0.09, 0), (0.08, 1.2), (0, 1.2)], ("plant", (0.14, 0.09, 0.06)), 9,
                place((0, 0.12, 0), yaw=72 * i) @ place((0, 0, 0.1), pitch=66))
    s.ball(0.42, ("lit", (1.0, 0.42, 0.10), 2.6), (0, 0.16, 0), 8, 14, (1, 0.5, 1))
    for i in range(int(r.integers(4, 7))):  # walls of scrap
        a = 0.6 + i * 0.9
        m = place((math.sin(a) * 17, 0.6, math.cos(a) * 17), yaw=math.degrees(a), pitch=float(r.uniform(-12, 4)))
        s.box((3.6, 1.7, 0.16), ("plating", (0.40, 0.33, 0.28)), 0.03, matrix=m)
        s.box((1.3, 1.1, 0.10), ("hazard", (0.6, 0.45, 0.15)), 0.02, matrix=m @ place((0.7, 0.1, 0.14), roll=4))
        s.boxes([(x, -0.2, -0.3) for x in (-1.5, 1.5)], [(0.14, 2.2, 0.14)] * 2, STEEL, 0.02, matrix=m)
    m = place((6.5, 0, -7.5))
    s.merge(Solid().tube([(0, 0, 0), (0, 6.5, 0)], 0.07, STEEL, 10), m)
    s.ball(0.12, ("lit", (1.0, 0.25, 0.12), 4.0), (6.5, 6.6, -7.5))
    s.box((1.6, 1.0, 1.0), ("paint", (0.42, 0.34, 0.26)), 0.06, (7.6, 0.5, -7.6))


def _stone(s, k, r):
    if r.random() < 0.5:
        m = place((0, -0.6, 0), yaw=float(r.uniform(0, 360)), roll=float(r.uniform(-4, 4)))
        s.box((2.0, 10.0, 0.9), ("crystal", (0.035, 0.035, 0.045)), 0.05, matrix=m @ place((0, 5, 0)))
        s.boxes([(0, 3.0 + i * 1.1, 0.452) for i in range(5)], [(1.3 - 0.2 * i, 0.03, 0.01) for i in range(5)],
                ("lit", (0.5, 0.75, 1.0), 1.2), 0, matrix=m)
    else:
        _stone_of(s, r, 4.6, (0, 1.6, 0), 1.9, detail=1.0)
        s.lathe([(3.4, 0.03), (3.42, 0.06), (3.6, 0.06), (3.62, 0.03)], ("lit", (0.5, 0.75, 1.0), 0.9), 64)
    for i in range(7):
        a = i * 0.9
        _stone_of(s, r, float(r.uniform(0.5, 1.1)), (math.sin(a) * 6.5, 0.1, math.cos(a) * 6.5), 1.3)


def _bones(s, k, r):
    bone, n = ("shell", (0.80, 0.75, 0.64)), 15
    zs = np.linspace(-13, 11, n)
    spine = [(1.2 * math.sin(z * 0.16), 0.8 + 3.6 * math.exp(-((z - 1) / 8.0)**2), z) for z in zs]
    for i, p in enumerate(spine):
        big = 0.35 + 0.55 * math.exp(-((zs[i] - 1) / 9.0)**2)
        s.ball(big, bone, p, 10, 14, (1.0, 0.9, 1.05))
        s.box((0.22 * big, 1.5 * big, 0.7 * big), bone, 0.05, (p[0], p[1] + 1.1 * big, p[2]), (0.5, 0.6),
              (0, -0.3 * big))
        if 3 < i < 13:
            w = 2.0 + 2.8 * big
            for x in (-1, 1):
                if r.random() < 0.16:
                    continue
                path = [(p[0] + x * w * math.sin(t) * 1.05,
                         p[1] * (0.45 + 0.55 * math.cos(t * 0.95)) - 0.75 * max(0, t - 1.9), p[2] + 0.5 * t)
                        for t in np.linspace(0.05, 2.5, 14)]
                s.tube(path, [0.26 * big + 0.05 - 0.013 * j for j in range(14)], bone, 10)
    h = place((spine[-1][0], 1.3, 14.0), pitch=8)
    s.merge(Solid().ball(1.7, bone, (0, 0.5, 0), 16, 24, (0.95, 0.85, 1.3)), h)
    s.merge(Solid().ball(1.1, bone, (0, 0.0, 2.2), 12, 20, (0.8, 0.65, 1.5)), h)
    for x in (-1, 1):
        s.merge(Solid().ball(0.42, ("rubber", (0.03, 0.03, 0.03)), (x * 1.15, 0.75, 0.9), 8, 14), h)
        s.merge(
            Solid().tube([(x * 1.0, 1.4, -0.8), (x * 2.2, 2.4, -1.5), (x * 2.7, 3.6, -1.0), (x * 2.5, 4.4, 0.1)],
                         [0.36, 0.28, 0.17, 0.03], bone, 12), h)
        s.merge(
            Solid().tube([(x * 1.0, -0.6, -0.4), (x * 0.9, -1.0, 1.4), (x * 0.4, -0.95, 3.3)], [0.2, 0.22, 0.12], bone,
                         10), h)
        for i in range(6):
            s.merge(
                Solid().lathe([(0.10, 0), (0.06, 0.28), (0, 0.45)], bone, 8,
                              place((x * (0.72 - 0.06 * i), -0.5, 1.3 + i * 0.4), pitch=180)), h)


def _lost(s, k, r):
    m = place((2.6, 0.9, -1.2), yaw=float(r.uniform(0, 360)), pitch=62)
    s.lathe([(0.0, -1.3), (0.8, -1.25), (1.05, -0.9), (1.05, 0.7), (0.75, 1.35), (0.3, 1.6), (0, 1.62)],
            ("paint", (0.80, 0.42, 0.16)), 28, m)
    s.lathe([(1.06, -0.5), (1.09, -0.46), (1.09, -0.30), (1.06, -0.26)], DARK, 28, m)
    s.lathe([(0.5, 1.30), (0.2, 1.68), (0, 1.70)], ("glass", (0.2, 0.3, 0.36)), 20, m)
    for i in range(4):
        s.box((0.08, 0.5, 0.9), STEEL, 0.02, matrix=m @ place(yaw=90 * i) @ place((0, -1.25, 0.9)))
    s.box((0.2, 0.2, 0.2), ("lit", (1.0, 0.3, 0.15), 3.0), 0.04, (2.6, 2.15, -1.2))
    pts = np.array([[(x, 0.06 + 0.12 * math.sin(x * 2 + z) + 0.1 * math.sin(z * 3), z)
                     for x in np.linspace(3.5, 8.0, 14)] for z in np.linspace(-4, 0.5, 12)])
    for f in (False, True):
        s.grid(pts, ("cloth", (0.75, 0.40, 0.18)), flip=f)
    for i in range(3):
        s.box((0.5, 0.3, 0.35), k.wall, 0.04, matrix=place((0.9 + i * 0.7, 0.15, 1.6), yaw=float(r.uniform(0, 90))))


def _wreck(s, k, r):
    from . import hulls
    kind = ["shuttle", "courier", "corvette"][int(r.integers(3))]
    ship = hulls.make(kind, ["league", "patched", "aumbrel"][int(r.integers(3))], int(r.integers(1, 5)), 0.4)
    m = place((0, ship.long * 0.035, 0), yaw=float(r.uniform(0, 360)), pitch=9, roll=float(r.uniform(-16, 16)))
    burnt = Solid()
    for pos, nor, uv, col, mat, idx in ship.body.parts:
        c = col.copy()
        c[:, :3] = c[:, :3] * 0.42 + (0.03, 0.025, 0.02)
        q = mat.copy()
        q[:, 1] = 0.0
        burnt.parts.append((pos, nor, uv, c, q, idx))
    burnt.n = ship.body.n
    s.merge(burnt, m)
    for _ in range(12):
        a, d = r.uniform(0, 2 * math.pi), ship.long * r.uniform(0.35, 0.9)
        s.box((float(r.uniform(0.6, 2.4)), float(r.uniform(0.1, 0.3)), float(r.uniform(0.6, 2.0))),
              ("plating", (0.22, 0.21, 0.20)), 0.03, matrix=place((math.sin(a) * d, 0.12, math.cos(a) * d),
                                                                  *map(float, r.uniform(-28, 28, 3))))


def _nest(s, k, r):
    for i in range(11):
        a, d = i * 0.571, 4.6 + float(r.uniform(-0.6, 0.9))
        _stone_of(s, r, float(r.uniform(1.0, 2.4)), (math.sin(a) * d, 0.2, math.cos(a) * d), 0.9)
    for i in range(46):
        a, d = float(r.uniform(0, 6.28)), 2.3 + 1.5 * float(r.random())
        b = a + float(r.uniform(0.5, 0.9))
        s.tube([(math.sin(a) * d, 0.1 + 0.5 * float(r.random()), math.cos(a) * d),
                (math.sin(b) * d, 0.2 + 0.6 * float(r.random()), math.cos(b) * d)], [0.07, 0.03],
               ("plant", (0.24, 0.17, 0.11)), 6)


def _cave(s, k, r):
    """A way down between great stones, dark inside. You go in from +Z."""
    tone = STONES[int(r.integers(4))]
    for x, y, z, big, tall in ((-2.7, 0.9, -0.2, 3.4, 1.25), (2.7, 0.8, 0.0, 3.2, 1.3), (0.2, 3.5, -0.4, 4.6, 0.62),
                               (-1.7, 2.6, -1.5, 3.2, 0.9), (1.8, 2.7, -1.4, 3.0, 0.9), (0.0, 1.2, -5.0, 5.0, 0.9),
                               (-3.9, 0.3, 1.8, 1.7, 0.8), (3.7, 0.2, 2.1, 1.4, 0.8)):
        _stone_of(s, r, big, (x, y, z), tall, tone, 0.8 if big > 3 else 0.4)
    n = 24  # the dark itself: a throat that goes in and down
    rings = []
    for z, w, h, y in ((0.1, 1.45, 2.5, -0.15), (-1.2, 1.4, 2.4, -0.3), (-2.6, 1.3, 2.3, -0.6)):
        a = np.linspace(0, 2 * math.pi, n + 1)
        rings.append(np.stack([np.sin(a) * w, y + h / 2 - np.cos(a) * h / 2, np.full(n + 1, z)], -1))
    for (a, b), c in zip(zip(rings, rings[1:]), (0.05, 0.015)):
        s.grid(np.stack([a, b]), ("rock", (c, c, c)), 0.1, flip=True)
    s.disc(1.5, ("rubber", (0.0, 0.0, 0.0)), (0, 0.5, -2.5), (0, 0, 1), 20, open_=0.0)


# ---------------------------------------------------------------------- small things
def _front(s, k, r):
    """Banks thrown up, traps, a burnt hull, and holes."""
    burnt = ("metal", (0.13, 0.11, 0.10))
    earth = ("concrete", (0.24, 0.20, 0.16))
    for i in range(7):  # banks of earth, curved
        a, q = i * 0.9 + r.uniform(-0.2, 0.2), r.uniform(16, 34)
        m = place((math.sin(a) * q, -0.4, math.cos(a) * q), yaw=math.degrees(a) + r.uniform(-25, 25))
        for j in range(5):
            s.ball(1.0, earth, (m @ ((j - 2) * 2.0, 0.0, 0.25 * (j - 2)**2 * 0.6, 1.0))[:3], 8, 14,
                   (1.7, r.uniform(1.1, 1.6), 1.2))
    for i in range(9):  # traps: three beams crossed
        a, q = r.uniform(0, 6.28), r.uniform(8, 38)
        at, yaw = (math.sin(a) * q, 0.62, math.cos(a) * q), r.uniform(0, 180)
        for t in ((45, 0), (-45, 0), (0, 90)):
            s.box((0.16, 2.1, 0.16), ("metal", (0.35, 0.27, 0.20)), 0.02,
                  matrix=place(at, yaw=yaw + t[1]) @ place(roll=t[0], pitch=35 if t[1] else 0))
    for i in range(6):  # holes, with what came out of them round the edge
        a, q, w = r.uniform(0, 6.28), r.uniform(6, 40), r.uniform(1.6, 3.6)
        at = (math.sin(a) * q, 0, math.cos(a) * q)
        s.lathe([(0, 0.05), (w * 0.62, 0.07), (w * 0.9, 0.34), (w * 1.05, 0.38), (w * 1.6, -0.1)],
                ("concrete", (0.15, 0.13, 0.11)), 18, place(at), 60.0)
        for _ in range(6):
            b = r.uniform(0, 6.28)
            _stone_of(s, r, r.uniform(0.2, 0.5), (at[0] + math.sin(b) * w * 1.3, 0.15, at[2] + math.cos(b) * w * 1.3))
    m = place((3.0, -0.1, -2.0), yaw=r.uniform(0, 360), roll=11, pitch=-5)  # what's left of a tank
    s.box((2.4, 1.0, 5.4), burnt, 0.12, (0, 1.0, 0), (0.8, 0.86), matrix=m)
    s.boxes([(x, 0.62, 0) for x in (-1.45, 1.45)], [(0.7, 1.1, 5.8)] * 2, ("rubber", (0.07, 0.06, 0.06)), 0.25,
            matrix=m)
    s.box((2.0, 0.8, 2.4), burnt, 0.14, (0.5, 1.8, -0.3), (0.72, 0.8), matrix=m @ place((0, 0, 0), yaw=24, roll=8))
    s.tube([(m @ (0.9, 1.9, 0.8, 1))[:3], (m @ (1.6, 1.4, 3.6, 1))[:3]], 0.12, burnt, 12)


def _vault(s, k, r):
    """A hall sunk in the ground with its roof gone, a cradle in the middle, and a ramp down."""
    wall, dark = ("concrete", (0.30, 0.31, 0.33)), ("plating", (0.075, 0.08, 0.10))
    bone, red = ("paint", (0.66, 0.64, 0.60)), ("lit", (1.0, 0.28, 0.48), 1.6)
    s.lathe([(0, 0.06), (19.5, 0.06), (20.0, 0.0)], ("plating", (0.17, 0.18, 0.20)), 12, None, 5.0)
    for i in range(12):
        if i == 0:  # (the way in)
            continue
        m = place(yaw=i * 30)
        high = r.uniform(5.5, 11.0) if i % 3 else 13.0
        s.box((10.0, high, 1.6), wall, 0.2, (0, high / 2 - 0.5, 20.4), (1, 0.7), (0, 0.3), m)
        s.box((8.2, 0.5, 0.4), dark, 0.08, (0, 2.6, 19.45), matrix=m)
        s.box((7.6, 0.07, 0.1), red, 0, (0, 2.6, 19.22), matrix=m)
        s.box((1.5, high + 2.4, 2.6), dark, 0.18, (5.4, high / 2 + 0.6, 20.0), (0.8, 0.6), (0, 0.5), matrix=m)
        for _ in range(2):  # what's come down
            a, q = math.radians(i * 30 + r.uniform(-14, 14)), r.uniform(13, 18)
            _stone_of(s, r, r.uniform(0.5, 1.4), (math.sin(a) * q, 0.2, math.cos(a) * q))
    for i in range(3):  # rings in the floor
        w = 6.0 + 3.6 * i
        s.lathe([(w, 0.05), (w + 0.1, 0.13), (w + 0.45, 0.13), (w + 0.55, 0.05)], bone if i % 2 else dark, 48)
    s.lathe([(5.6, 0.10), (5.7, 0.14), (5.8, 0.10)], red, 48)
    for i in range(4):  # the cradle's four arms, open now
        m = place(yaw=45 + i * 90)
        s.tube([(m @ (0, 0, 9.4, 1))[:3], (m @ (0, 6.5, 9.0, 1))[:3], (m @ (0, 11.5, 7.0, 1))[:3],
                (m @ (0, 13.6, 4.6, 1))[:3]], [0.75, 0.62, 0.46, 0.2], dark, 14)
        for y, z in ((3.0, 9.25), (6.5, 9.0), (10.0, 7.7)):
            s.ball(0.72, bone, (m @ (0, y, z, 1))[:3], 10, 14)
        s.tube([(m @ (0.5, 0.3, 9.6, 1))[:3], (m @ (1.0, 5.0, 9.6, 1))[:3], (m @ (0.3, 11.0, 7.5, 1))[:3]], 0.12,
               ("rubber", (0.20, 0.055, 0.075)), 8)
        s.box((1.9, 1.0, 1.9), wall, 0.12, (0, 0.4, 9.4), (0.8, 0.8), matrix=m)
    for i in range(5):  # what they grew them in: some whole, one with somebody's work still lit
        a = math.radians(70 + i * 50)
        at = (math.sin(a) * 14.6, 0, math.cos(a) * 14.6)
        s.lathe([(1.25, 0), (1.35, 0.1), (1.35, 0.7), (1.05, 0.95), (0, 0.95)], dark, 24, place(at))
        if i != 2:
            s.lathe([(0.98, 0.9), (0.98, 3.4)], ("glass", (0.30, 0.12, 0.17)), 24, place(at))
        s.lathe([(1.2, 3.3), (1.3, 3.4), (1.2, 4.0), (0, 4.1)] if i != 2 else [(0.7, 0.94), (0.72, 1.0), (0, 1.02)],
                bone, 24, place(at))
        s.tube([(at[0], 1.0, at[2]), (at[0], 3.2 if i != 2 else 1.3, at[2])], 0.10, red, 8)


def _crater(s, k, r):
    """A hole a metre across its floor, burnt, with what came out of it thrown up round it. (For any size.)"""
    burnt, earth = ("concrete", (0.075, 0.065, 0.06)), ("concrete", (0.30, 0.27, 0.235))
    s.lathe([(0, 0.03), (0.42, 0.035), (0.66, 0.07)], burnt, 26, None, 60.0)
    s.lathe([(0.66, 0.07), (0.84, 0.13), (0.93, 0.13), (1.06, 0.06), (1.26, -0.05)], earth, 26, None, 60.0)
    for i in range(22):
        a, q = r.uniform(0, 6.28), r.uniform(0.8, 1.5)
        w = r.uniform(0.04, 0.13)
        s.box((w, w * 0.7, w * 1.2), earth, w * 0.15, matrix=place((math.sin(a) * q, 0.10 if q < 1.1 else 0.01,
                                                                    math.cos(a) * q),
                                                                  yaw=r.uniform(0, 360), roll=r.uniform(-30, 30)))


def _legs_of(s, k, high, wide, thick=0.45, n=4):
    """Four raking legs with braces, up to a platform."""
    top = wide * 0.55
    feet = [(math.cos(a) * wide, math.sin(a) * wide) for a in np.arange(n) * 2 * math.pi / n + math.pi / n]
    for i, (x, z) in enumerate(feet):
        u = top / wide
        s.box((thick * 3, 0.7, thick * 3), ("concrete", (0.44, 0.43, 0.41)), 0.1, (x, 0.05, z), (0.8, 0.8))
        s.tube([(x, 0.2, z), (x * u, high, z * u)], [thick * 0.55, thick * 0.42], k.trim, 8, smooth=False)
        x2, z2 = feet[(i + 1) % n]
        for a, b in ((0.12, 0.52), (0.52, 0.92)):
            p = [1 - (1 - u) * q for q in (a, b)]
            s.tube([(x * p[0], high * a, z * p[0]), (x2 * p[1], high * b, z2 * p[1])], thick * 0.16, STEEL, 8)
            s.tube([(x2 * p[0], high * a, z2 * p[0]), (x * p[1], high * b, z * p[1])], thick * 0.16, STEEL, 8)


def _big_wall(s, k, r):
    n = 5
    for i in range(n):
        x = (i - (n - 1) / 2) * 3.2
        s.box((3.12, 5.0, 1.5), ("concrete", (0.50, 0.49, 0.47)), 0.12, (x, 2.3, 0), (0.97, 0.52))
        s.box((2.3, 1.5, 0.2), k.wall, 0.05, (x, 2.6, 0.62), (0.96, 1), matrix=None)
        s.box((2.3, 1.5, 0.2), k.wall, 0.05, (x, 2.6, -0.62), (0.96, 1))
        s.box((2.0, 0.07, 0.08), k.soft, 0, (x, 3.75, 0.54))
        s.boxes([(x + e * 1.25, 4.95, 0) for e in (-1, 1)], [(0.5, 0.5, 0.7)] * 2, k.trim, 0.05)
    s.boxes([(x, 1.3, e * 1.0) for x in (-6.4, -3.2, 0, 3.2, 6.4) for e in (-1, 1)], [(0.4, 2.6, 1.2)] * 10,
            ("concrete", (0.42, 0.41, 0.40)), 0.05, (1, 0.25))


def _big_tower(s, k, r):
    _legs_of(s, k, 10.0, 3.1)
    s.lathe([(0, 9.8), (2.3, 9.8), (2.7, 10.2), (2.7, 10.7), (2.4, 10.9), (0, 10.9)], k.wall, 8, None, 5.0)
    s.lathe([(2.72, 10.3), (2.78, 10.35), (2.78, 10.5), (2.72, 10.55)], k.glow, 8, None, 5.0)
    s.lathe([(1.2, 10.9), (1.2, 11.5), (0.8, 11.8), (0, 11.8)], k.trim, 24)
    s.ball(1.0, k.wall, (0, 12.6, 0), 18, 28, (1.25, 0.95, 1.25))
    for a in range(4):  # it can fire any way at all
        m = place((0, 12.6, 0), yaw=90 * a)
        s.lathe([(0.30, 1.0), (0.24, 1.2), (0.24, 2.3), (0.34, 2.4), (0.34, 2.7), (0.2, 2.7), (0.2, 2.0), (0, 2.0)],
                STEEL, 18,
                m @ place(pitch=90))
        s.disc(0.19, k.glow, (m @ (0, 0, 2.55, 1))[:3], (m @ (0, 0, 1, 0))[:3], 18)
    s.lathe([(0.3, 13.4), (0.06, 13.9), (0, 15.0)], STEEL, 12)
    s.ball(0.11, ("lit", (1.0, 0.3, 0.2), 3.0), (0, 15.0, 0), 8, 12)
    s.boxes([(1.9, 0.4 + 0.45 * i, 0) for i in range(21)], [(0.05, 0.05, 0.5)] * 21, STEEL, 0.01)
    s.boxes([(1.9, 5.0, z) for z in (-0.27, 0.27)], [(0.06, 9.8, 0.06)] * 2, STEEL, 0.01)


def _big_bay(s, k, r):
    s.box((14.0, 0.5, 14.0), ("concrete", (0.42, 0.42, 0.43)), 0.1, (0, -0.05, 0))
    s.boxes([(x, 0.22, z) for x in (-3.4, 3.4) for z in (-3.4, 3.4)], [(6.4, 0.06, 6.4)] * 4,
            ("plating", (0.46, 0.47, 0.49)),
            0.02)
    s.lathe([(4.0, 0.25), (4.0, 0.29), (4.3, 0.29), (4.3, 0.25)], ("paint", (0.85, 0.62, 0.1)), 48)
    for e in (-1, 1):  # two frames, with arms that reach in
        for z in (-4.6, 4.6):
            s.box((0.9, 14.0, 0.9), k.trim, 0.08, (e * 6.2, 7.0, z), (0.8, 0.8))
            s.box((1.5, 1.2, 1.5), ("concrete", (0.44, 0.43, 0.41)), 0.1, (e * 6.2, 0.6, z), (0.8, 0.8))
        s.box((0.8, 0.9, 9.6), k.wall, 0.08, (e * 6.2, 13.6, 0))
        for y in (4.6, 8.6):
            s.box((0.5, 0.35, 9.2), STEEL, 0.04, (e * 6.2, y, 0))
            s.box((1.7, 0.14, 8.6), ("tread", (0.42, 0.42, 0.44)), 0.02, (e * 5.4, y + 0.24, 0))
            s.tube([(e * 4.6, y + 1.2, -4.2), (e * 4.6, y + 1.2, 4.2)], 0.035, STEEL, 8)
            for z in (-2.4, 2.4):
                s.box((0.6, 0.6, 0.6), k.wall, 0.06, (e * 5.7, y + 1.4, z))
                s.tube([(e * 5.6, y + 1.4, z), (e * 4.6, y + 2.3, z * 0.8), (e * 3.6, y + 1.2, z * 0.5)], 0.15, k.trim,
                       10)
                s.ball(0.24, DARK, (e * 4.6, y + 2.3, z * 0.8), 10, 14)
                s.lathe([(0.16, 0), (0.05, 0.5), (0, 0.5)], k.glow, 12,
                        place((e * 3.6, y + 1.2, z * 0.5), roll=e * 115))
        s.boxes([(e * 5.72, 2.0 + 3.6 * i, z) for i in range(4) for z in (-4.6, 4.6)], [(0.1, 1.4, 0.24)] * 8, k.soft)
    s.box((13.2, 0.7, 1.0), k.wall, 0.08, (0, 14.2, -4.6))
    s.box((13.2, 0.7, 1.0), k.wall, 0.08, (0, 14.2, 4.6))
    s.box((2.2, 0.8, 9.0), k.trim, 0.08, (0, 14.7, 0))
    s.boxes([(x, 13.8, z) for x in (-4, 0, 4) for z in (-4.6, 4.6)], [(1.6, 0.1, 0.5)] * 6,
            ("lit", (1.0, 0.95, 0.85), 2.4))


def _big_drill(s, k, r):
    _legs_of(s, k, 13.0, 4.0, 0.5)
    s.box((4.6, 0.6, 4.6), k.trim, 0.1, (0, 13.0, 0))
    s.box((2.6, 1.6, 2.2), k.wall, 0.12, (0, 14.0, 0), (0.85, 0.85))
    s.lathe([(0, -0.6), (0.42, 0.5), (0.36, 0.7), (0.36, 12.8), (0, 12.8)], STEEL, 16)
    n = 40
    a = np.linspace(0, 9 * 2 * math.pi, n * 9)
    p = np.stack([np.cos(a) * 0.52, 0.2 + 5.2 * a / a[-1], np.sin(a) * 0.52], 1)
    s.tube(p, 0.10, ("metal", (0.48, 0.42, 0.34)), 6)
    s.lathe([(1.5, -0.1), (2.1, 0.0), (2.1, 0.7), (1.5, 0.8), (1.5, 0.3), (1.0, 0.1)], ("concrete", (0.42, 0.41, 0.4)),
            28)
    s.box((2.6, 2.4, 3.0), ("paint", (0.80, 0.58, 0.12)), 0.12, (3.4, 1.3, 0), (1.0, 1.0))  # its box
    s.box((2.7, 0.2, 3.1), DARK, 0.04, (3.4, 2.55, 0))
    s.box((1.2, 0.9, 0.1), k.soft, 0, (4.75, 1.6, 0), matrix=None)
    s.tube([(0.9, 5.4, 0), (2.2, 4.6, 0), (3.2, 2.6, 0)], 0.34, STEEL, 14)
    for e in (-1, 1):
        s.lathe([(0.7, 0), (0.7, 2.2), (0.4, 2.5), (0, 2.5)], STEEL, 24, place((-3.2, 0.1, e * 1.3)))
        s.tube([(-3.2, 2.4, e * 1.3), (-2.4, 3.6, e * 0.9), (-0.8, 2.2, e * 0.3)], 0.12, BLACK, 10)
    s.ball(0.14, ("lit", (1.0, 0.6, 0.1), 3.0), (0, 15.0, 0), 8, 12)


def _big_dome(s, k, r):
    s.lathe([(0, -0.1), (3.6, -0.1), (3.9, 0.3), (3.4, 0.9), (2.6, 1.1), (0, 1.1)], ("concrete", (0.46, 0.46, 0.47)),
            12, None, 5.0)
    s.lathe([(2.3, 1.1), (2.3, 1.7), (1.6, 2.4), (1.2, 3.0), (0, 3.0)], k.wall, 32)
    s.lathe([(2.31, 1.3), (2.36, 1.34), (2.36, 1.52), (2.31, 1.56)], k.glow, 32)
    for i in range(3):
        a = i * 2 * math.pi / 3
        x, z = math.cos(a), math.sin(a)
        s.tube([(x * 2.9, 0.8, z * 2.9), (x * 3.1, 3.6, z * 3.1), (x * 2.2, 6.4, z * 2.2), (x * 1.0, 7.4, z * 1.0)],
               [0.34, 0.28, 0.2, 0.1], k.trim, 12)
        s.ball(0.26, k.glow, (x * 1.0, 7.4, z * 1.0), 10, 14)
    s.lathe([(0.5, 3.0), (0.35, 3.6), (0.35, 4.3), (0, 4.3)], STEEL, 20)
    s.ball(1.15, ("lit", tuple(k.glow[1]), 1.6), (0, 5.4, 0), 22, 32)
    for y, t in ((5.4, 12), (5.4, -34)):
        s.lathe([(1.5, -0.05), (1.62, 0), (1.5, 0.05), (1.42, 0)], STEEL, 48, place((0, y, 0), roll=t, pitch=t * 0.6))


def _big_uplink(s, k, r):
    s.lathe([(0, -0.1), (2.8, -0.1), (2.8, 0.5), (2.4, 0.8), (0, 0.8)], ("concrete", (0.46, 0.46, 0.47)), 8, None, 5.0)
    s.lathe([(1.1, 0.8), (0.8, 1.4), (0.7, 5.2), (1.0, 5.6), (1.0, 6.2), (0, 6.2)], k.trim, 20)
    m = place((0, 7.0, 0), pitch=-38)
    a = np.linspace(0, 1, 10)
    rim = 3.9
    s.lathe([(rim * q, 1.5 * q * q) for q in a] + [(rim, 1.58)] + [(rim * q, 1.5 * q * q - 0.14) for q in a[::-1]],
            k.wall, 48,
            m @ place(pitch=90), 60.0)
    s.lathe([(rim * 0.98, 1.5), (rim * 1.03, 1.55), (rim * 0.98, 1.62)], k.soft, 48, m @ place(pitch=90))
    for i in range(3):
        b = i * 2 * math.pi / 3
        s.tube([(m @ (math.cos(b) * rim * 0.9, math.sin(b) * rim * 0.9, 1.3, 1))[:3], (m @ (0, 0, 3.6, 1))[:3]], 0.06,
               STEEL, 8)
    s.lathe([(0.3, 3.3), (0.42, 3.6), (0.2, 4.0), (0, 4.0)], k.glow, 16, m @ place(pitch=90))
    s.box((1.6, 1.4, 1.2), k.wall, 0.1, (0, 6.7, -0.5))
    for x in (-3.3, 3.3):
        s.box((1.5, 2.0, 2.0), k.wall, 0.1, (x, 0.9, 0), (0.95, 0.9))
        s.box((1.0, 0.1, 0.08), k.glow, 0, (x, 1.4, 1.0))
        s.tube([(x * 0.75, 0.6, 0), (x * 0.4, 0.95, 0)], 0.12, BLACK, 10)


def _relic(s, k, r):
    c = ("foil", (0.80, 0.66, 0.34))
    s.lathe([(0.0, 0.0), (0.16, 0.0), (0.05, 0.10), (0.05, 0.16), (0.0, 0.2)], c, 24)
    for a in (0, 60, 120):
        m = place((0, 0.38, 0), yaw=a, pitch=90 if a else 62)
        t = np.linspace(0, 2 * math.pi, 33)
        p = [tuple((m @ np.array([math.sin(x) * 0.22, 0, math.cos(x) * 0.22, 1]))[:3]) for x in t]
        s.tube(p, 0.014, c, 8)
    s.ball(0.10, ("lit", (0.4, 1.0, 0.85), 2.5), (0, 0.38, 0), 10, 16)


def _tablet(s, k, r):
    tone = ("concrete", STONES[int(r.integers(4))])
    s.box((3.2, 2.6, 0.45), tone, 0.10, (0, 1.2, 0), (0.94, 0.8))
    for i in range(5):  # tall figures in a row, and what's over them
        x, h = -1.1 + i * 0.55, 0.75 + 0.18 * (i % 3)
        s.box((0.16, h, 0.05), tone, 0.02, (x, 0.75 + h / 2, 0.215), (0.6, 1.0))
        s.disc(0.085, tone, (x, 0.88 + h, 0.232), (0, 0, 1), 14)
    s.lathe([(0.22, 0), (0.24, 0.02), (0.29, 0.02), (0.31, 0)], ("lit", (0.35, 0.95, 0.85), 1.0), 28,
            place((0, 2.13, 0.205), pitch=90))


def _clutch(s, k, r):
    for i in range(6):
        a = i * 1.05
        s.box((0.7, 0.05, 0.9), ("hair", (0.34, 0.26, 0.18)), 0.02, matrix=place(
            (math.sin(a) * 0.4, 0.05 + 0.02 * i, math.cos(a) * 0.4), yaw=60 * i, pitch=6, roll=7))


def _pod(s, k, r):
    s.lathe([(0.0, -1.2), (0.7, -1.2), (0.8, -1.1), (0.8, 1.1), (0.7, 1.2), (0, 1.2)], k.wall, 8)
    for y in (-0.75, 0.0, 0.75):
        s.lathe([(0.81, y - 0.1), (0.88, y - 0.07), (0.88, y + 0.07), (0.81, y + 0.1)], k.trim, 8)
    s.lathe([(0.3, 1.2), (0.3, 1.32), (0.2, 1.36), (0, 1.36)], ("lit", (1.0, 0.7, 0.25), 2.5), 16)


def _probe(s, k, r):
    s.lathe([(0, -1.0), (0.5, -0.9), (0.65, -0.3), (0.65, 0.5), (0.35, 0.8), (0, 0.85)], ("foil", (0.80, 0.68, 0.42)),
            12)
    s.lathe([(0.0, 0.95), (0.6, 1.05), (1.25, 1.4), (1.28, 1.42), (1.2, 1.44), (0.58, 1.13), (0, 1.03)], STEEL, 28)
    s.tube([(0, 1.0, 0), (0, 1.75, 0)], 0.03, STEEL, 8)
    for x in (-1, 1):
        s.box((2.6, 0.04, 0.95), ("crystal", (0.05, 0.08, 0.20)), 0.01, (x * 2.1, 0, 0))
        s.boxes([(x * (1.0 + 0.44 * i), 0.0, 0) for i in range(6)], [(0.03, 0.06, 0.97)] * 6, STEEL)
        s.tube([(x * 0.6, 0, 0), (x * 0.85, 0, 0)], 0.05, STEEL, 8)
    s.ball(0.1, ("lit", (1.0, 0.35, 0.2), 4.0), (0, -1.05, 0))


def _missile(s, k, r):
    m = place(pitch=90)
    s.lathe([(0.0, -1.6), (0.14, -1.6), (0.18, -1.5), (0.18, 1.2), (0.10, 1.55), (0, 1.7)], k.wall, 18, m)
    for i in range(4):
        s.box((0.03, 0.42, 0.55), k.trim, 0.01, matrix=place(roll=90 * i + 45) @ place((0, 0.32, -1.25)))
    s.lathe([(0.12, -1.61), (0.11, -1.68), (0, -1.70)], ("lit", (1.0, 0.75, 0.4), 5.0), 16, m)


def _satellite(s, k, r):
    """Dish ahead, wings of cells to the sides, 16 m from tip to tip."""
    foil, cells = ("foil", (0.80, 0.68, 0.42)), ("crystal", (0.05, 0.08, 0.20))
    s.box((1.8, 1.8, 2.6), foil, 0.12)
    s.boxes([(0, 0, -1.36), (0, 0.98, 0), (0, -0.98, 0)], [(1.5, 1.5, 0.16), (1.3, 0.16, 2.0), (1.3, 0.16, 2.0)],
            k.wall, 0.03)
    m = place((0, 0, 1.35), pitch=90)
    s.lathe([(0, 0.25), (0.6, 0.32), (1.5, 0.78), (2.05, 1.30), (2.10, 1.32), (2.0, 1.22), (1.4, 0.64), (0.5, 0.18),
             (0, 0.12)], STEEL, 40, m)
    for i in range(3):
        a = math.radians(120 * i + 30)
        s.tube([(1.7 * math.cos(a), 1.7 * math.sin(a), 2.4), (0, 0, 3.5)], 0.035, STEEL, 8)
    s.lathe([(0, 2.0), (0.16, 2.0), (0.20, 2.3), (0, 2.34)], DARK, 16, m)
    for x in (-1, 1):
        s.tube([(x * 0.9, 0, 0), (x * 2.2, 0, 0)], 0.10, STEEL, 12)
        for i in range(3):
            at = x * (3.25 + 2.05 * i)
            s.box((1.92, 0.06, 2.9), cells, 0.01, (at, 0, 0))
            s.boxes([(at, 0, z) for z in (-1.48, 0, 1.48)] + [(at + q, 0, 0) for q in (-0.98, 0.98)],
                    [(2.0, 0.10, 0.05)] * 3 + [(0.05, 0.10, 3.0)] * 2, STEEL)
    s.tube([(0.5, 1.0, -0.6), (0.5, 3.0, -0.8)], 0.03, STEEL, 8)
    s.tube([(-0.5, -1.0, -0.6), (-0.5, -2.6, -0.8)], 0.03, STEEL, 8)
    s.ball(0.12, ("lit", (1.0, 0.35, 0.2), 4.0), (0.5, 3.05, -0.8))
    s.box((1.0, 0.03, 1.2), k.soft, 0.0, (0, 1.07, 0))


def _mine(s, k, r):
    """A shell with a lit seam round its middle, and horns all over it: 5 m."""
    s.lathe([(0, -1.6), (0.7, -1.5), (1.3, -1.05), (1.62, -0.42), (1.62, -0.14), (1.45, -0.10), (1.45, 0.10),
             (1.62, 0.14), (1.62, 0.42), (1.3, 1.05), (0.7, 1.5), (0, 1.6)], DARK, 40)
    s.lathe([(1.47, -0.09), (1.50, 0.0), (1.47, 0.09)], ("lit", (1.0, 0.3, 0.12), 3.0), 40)
    ways = [(90 * i, 0.0) for i in range(4)] + [(90 * i + 45, e) for i in range(4) for e in (48.0, -48.0)]
    for turn, up in ways:
        a, b = math.radians(turn), math.radians(up)
        d = np.array([math.cos(b) * math.sin(a), math.sin(b), math.cos(b) * math.cos(a)])
        s.tube([tuple(d * 1.45), tuple(d * 2.0)], 0.17, STEEL, 14)
        s.tube([tuple(d * 2.0), tuple(d * 2.45)], 0.07, BLACK, 10)
        s.ball(0.10, k.glow, tuple(d * 2.47))
    for y in (-1, 1):
        s.lathe([(0, y * 1.55), (0.34, y * 1.55), (0.30, y * 1.85), (0, y * 1.88)][::y], k.trim, 20)


def _platform(s, k, r):
    """A drum with four arms of guns, its radiators above and below: 74 m across."""

    def rod(m, wide, *ends):
        s.tube([tuple((m @ np.array([*e, 1.0]))[:3]) for e in ends], wide, STEEL, 10)

    s.lathe([(0, -9), (6, -9), (9, -6.5), (9.6, -2.2), (8.8, -1.8), (8.8, 1.8), (9.6, 2.2), (9, 6.5), (6, 9), (0, 9)],
            k.wall, 12)
    s.lathe([(8.9, -1.5), (9.05, 0), (8.9, 1.5)], k.soft, 12)
    for y in (-1, 1):
        s.lathe([(3.4, y * 8.9), (3.6, y * 12), (2.2, y * 13.5), (0, y * 13.5)][::y], k.trim, 24)
        s.tube([(0, y * 13, 0), (0, y * 24, 0)], 0.30, STEEL, 10)
        s.ball(0.55, ("lit", (1.0, 0.35, 0.2), 4.0), (0, y * 24.2, 0))
        for i in range(4):  # what the guns' heat goes out by
            a = 90 * i + 45
            m = place((0, y * 15.5, 0), yaw=a)
            s.box((0.35, 7.0, 9.0), DARK, 0.05, matrix=m @ place((0, 0, 6.6)))
            s.boxes([(0, q, 6.6) for q in (-2.8, -1.4, 0, 1.4, 2.8)], [(0.6, 0.18, 9.1)] * 5, STEEL, matrix=m)
            rod(m, 0.35, (0, 0, 0), (0, 0, 2.4))
    for i in range(4):
        m = place(yaw=90 * i)
        for x, y in ((-1.8, 1.6), (1.8, 1.6), (-1.8, -1.6), (1.8, -1.6)):  # a truss
            rod(m, 0.32, (x, y, 8.4), (x * 0.8, y * 0.8, 27))
        for j in range(5):
            z = 11 + 3.7 * j
            rod(m, 0.16, (-1.7, 1.5, z), (1.7, -1.5, z + 1.8))
            rod(m, 0.16, (1.7, 1.5, z), (-1.7, -1.5, z + 1.8))
        s.box((5.4, 5.0, 6.4), k.trim, 0.5, matrix=m @ place((0, 0, 28.6)))
        s.box((5.6, 0.5, 4.4), k.soft, 0.05, matrix=m @ place((0, 0, 28.6)))
        for y in (-1, 1):  # a turret above, and one below
            q = m @ place((0, y * 2.4, 29), roll=0 if y > 0 else 180)
            s.lathe([(0, 0), (2.6, 0), (2.5, 0.6), (2.1, 0.8), (0, 0.8)], DARK, 28, q)
            s.box((3.2, 1.9, 3.8), k.wall, 0.35, matrix=q @ place((0, 1.7, 0.2)))
            for x in (-0.85, 0.85):
                w = q @ place((x, 1.8, 2.0), pitch=90)
                s.lathe([(0, 0), (0.42, 0), (0.42, 1.2), (0.26, 1.4), (0.26, 5.6), (0.36, 5.7), (0.36, 6.3), (0.2, 6.3),
                         (0.18, 5.9), (0, 5.9)], STEEL, 18, w)
        s.boxes([(-2.0, 0, 32.0), (2.0, 0, 32.0)], [(0.5, 0.5, 0.5)] * 2, k.glow, matrix=m)


def _lifeboat(s, k, r):
    m = place(pitch=90)
    s.lathe([(0.0, -2.2), (0.9, -2.1), (1.2, -1.6), (1.2, 1.2), (0.8, 2.0), (0, 2.2)], ("paint", (0.82, 0.44, 0.16)),
            28, m)
    s.boxes([(0, 1.0, 0.9)], [(1.1, 0.5, 0.8)], ("glass", (0.2, 0.3, 0.36)), 0.1)
    for x in (-1.1, 1.1):
        s.lathe([(0.2, -0.5), (0.26, -0.45), (0.26, 0.3), (0.14, 0.5), (0, 0.5)], STEEL, 16,
                place((x, -0.3, -1.5), pitch=90))
    s.box((0.2, 0.2, 0.2), ("lit", (1.0, 0.3, 0.15), 4.0), 0.04, (0, 1.25, -0.7))


def _skiff(s, k, r):
    """Its rider sits astride at (0, 0.95, -0.2), looking along +Z."""
    s.box((0.62, 0.42, 3.0), k.wall, 0.12, (0, 0.62, 0.15), (0.72, 0.9))
    s.box((0.46, 0.30, 1.2), k.trim, 0.10, (0, 0.78, 1.35), (0.7, 0.4), (0, -0.2))
    s.box((0.36, 0.13, 1.1), ("rubber", (0.10, 0.09, 0.09)), 0.05, (0, 0.89, -0.35))
    s.box((0.34, 0.24, 0.12), ("rubber", (0.10, 0.09, 0.09)), 0.05, (0, 1.02, -0.92))
    for x in (-1, 1):
        s.box((0.30, 0.22, 2.3), k.trim, 0.08, (x * 0.62, 0.34, 0.1), (0.7, 0.85))
        s.box((0.20, 0.03, 1.9), ("lit", k.glow[1], 2.0), 0, (x * 0.62, 0.22, 0.1))
        s.boxes([(x * 0.42, 0.45, z) for z in (-0.7, 0.8)], [(0.36, 0.09, 0.26)] * 2, DARK, 0.03)
        s.tube([(0, 1.02, 0.72), (x * 0.18, 1.16, 0.66), (x * 0.40, 1.14, 0.52)], 0.022, BLACK, 10)
        s.lathe([(0.10, -0.25), (0.15, -0.2), (0.15, 0.35), (0.10, 0.4)], STEEL, 18,
                place((x * 0.25, 0.62, -1.45), pitch=-90))
        s.disc(0.10, ("lit", (1.0, 0.7, 0.35), 2.5), (x * 0.25, 0.62, -1.80), (0, 0, -1), 16)
    s.box((0.34, 0.07, 0.05), ("lit", (1.0, 0.97, 0.9), 4.0), 0.01, (0, 0.72, 1.93))
    s.box((0.40, 0.26, 0.02), ("glass", (0.30, 0.40, 0.45)), 0, matrix=place((0, 1.16, 0.86), pitch=-38))


# ---------------------------------------------------------------------- big things
def _well(s, k, r):
    from .hollows import well
    well(s, True, GATE)


def _well_shut(s, k, r):
    from .hollows import well
    well(s, False, GATE)


def _lance(s, k, r):
    from .hollows import lance
    lance(s, GATE)


def _gate(s, k, r):
    n, R = 24, GATE
    pale, dark = ("plating", (0.52, 0.54, 0.58)), ("composite", (0.13, 0.14, 0.17))
    for i in range(n):
        a = 360.0 * (i + 0.5) / n
        m = place(roll=-a)
        w = 2 * math.pi * (R + 60) / n
        s.box((w * 0.96, 74.0, 96.0), pale, 5.0, matrix=m @ place((0, R + 42, 0)), top=(1.08, 0.82))
        s.box((w * 0.90, 12.0, 60.0), dark, 1.5, matrix=m @ place((0, R + 3, 0)))
        s.boxes([(0, R - 3.6, z) for z in (-14, 14)], [(w * 0.84, 1.2, 5.0)] * 2, ("lit", (0.55, 0.85, 1.0), 3.0),
                matrix=m)
        s.boxes([(x, R + 84, 0) for x in (-w * 0.28, w * 0.28)], [(16.0, 16.0, 60.0)] * 2, dark, 2.0, matrix=m)
        s.boxes([(x, R + 45, z) for x in np.linspace(-w * 0.38, w * 0.38, 6) for z in (-49, 49)],
                [(8.0, 44.0, 3.0)] * 12, dark, 0.8, matrix=m)
        s.boxes([(x, R + 60 - 7 * j, z) for x in np.linspace(-w * 0.31, w * 0.31, 5) for j in range(4)
                 for z in (-50.8, 50.8)], [(5.0, 1.6, 0.8)] * 40, ("lit", (1.0, 0.86, 0.62), 1.6), matrix=m)
        if i % 6 == 0:  # four great vanes
            s.box((60.0, 260.0, 40.0), pale, 6.0, matrix=m @ place((0, R + 200, 0)), top=(0.35, 0.5))
            s.box((14.0, 300.0, 52.0), dark, 3.0, matrix=m @ place((0, R + 190, 0)), top=(0.6, 0.6))
            s.ball(7.0, ("lit", (1.0, 0.35, 0.2), 5.0), tuple((m @ np.array([0, R + 345, 0, 1]))[:3]), 8, 14)
