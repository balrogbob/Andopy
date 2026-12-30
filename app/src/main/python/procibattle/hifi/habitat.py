"""Settlements on the ground in high detail, in the six ways of building of hulls.STYLES, and the rooms in ships.

    inn = habitat.make("bar", "league", seed=1)                  # a Building: .body, .lights, .size (x, z), .high
    inn.inside()                                                 # its rooms.Interior, built, or None: same axes as it
    town = habitat.town("league", seed=5, size=2)                # size 1 to 4: .places [Place(building, at, yaw)]
    base = habitat.stronghold("league", seed=5)                  # the same, round a colossus that stays where it fell
    deck = habitat.aboard(hulls.make("freighter", "league"))     # the rooms in a ship; deck.frame: to the ship's axes

KINDS: home, bar, shop, office, clinic, workshop, yard, guard and hall can be walked into: their way in is ahead (+Z),
and the ground outside it is a room of the Interior too ("out"). tower, dome, silo, mast, power, pad, pad dock, giant
and wall can't. Buildings stand at y 0 and reach a few metres into the ground, for slopes.
"""
import math
from dataclasses import dataclass, field

import numpy as np

from .. import deepspace, prometheus, workships
from ..noise import rng_for
from ..strongholds import PAD
from .geo import Solid, place
from .hulls import STYLES
from .rooms import Interior
from .stations import Station, cut_out

# those one can go into: their first room, how big it is (across, deep, high), and what's behind it
OPEN = {
    "home": ("quarters", (7.0, 6.0, 2.9), None), "bar": ("bar", (13.0, 11.0, 3.6), "cargo"),
    "shop": ("shop", (9.0, 9.0, 3.4), "cargo"), "office": ("office", (9.0, 8.0, 3.4), "bridge"),
    "clinic": ("medbay", (10.0, 8.0, 3.2), "quarters"), "workshop": ("workshop", (12.0, 10.0, 4.6), "engine"),
    "yard": ("yard", (14.0, 11.0, 5.0), "office"), "guard": ("guard", (9.0, 8.0, 3.2), "quarters"),
    "hall": ("hall", (18.0, 26.0, 7.0), "office")
}
KINDS = (*OPEN, "tower", "dome", "silo", "mast", "power", "pad", "pad dock", "giant", "wall")
HOLDS = ("courier", "shuttle", *workships.FREIGHT, *workships.MINERS, *workships.SALVAGERS)  # more hold than cabin
DEPTH = 5.0
# how square their walls stand (a superellipse's power)
ROUND = {"league": 9.0, "aumbrel": 2.8, "grown": 2.3, "cut": 2.3, "engine": 12.0, "patched": 9.0}


class Building(Station):
    """What make() gives (see the module doc)."""

    def __init__(self, kind, style, seed, detail):
        self.kind, self.style, self.seed, self.detail = kind, style, seed, detail
        self.look, self.cell = STYLES[style], 2.6
        self.body, self.parts = Solid(), {}
        self.engines, self.guns, self.turrets, self.docks, self.bays, self.lights = [], [], [], [], [], []
        self.lofts, self.eye, self.foot, self.wheels = [], (0.0, 0.0, 0.0), 0.0, []
        self.rng = rng_for("hifi-habitat", kind, style, seed)
        self.long, self.macro, self._inside, self.frame = 20.0, 0.5, None, np.eye(4)

    def shell(self, x, z, high):
        """The outside round rooms x by z metres and so high, as its people make them; gives the height of its top."""
        s, h, n = self.style, high, ROUND[self.style]
        x, z, k = x / 2 + 0.3, z / 2 + 0.3, 2.0**(1.0 / n)  # (so that the corners of the rooms are inside it)
        rows = {
            "aumbrel": [(-DEPTH, 0.97), (0, 1.0), (h, 1.0), (h * 1.22, 0.80),
                        (h * 1.42, 0.45), (h * 1.52, 0.04)], "grown": [(-DEPTH, 1.12), (0, 1.04), (h * 0.5, 1.06),
                                                                       (h, 1.0), (h * 1.3, 0.74), (h * 1.6, 0.36),
                                                                       (h * 1.85, 0.05)], "cut": [(-DEPTH, 1.06),
                                                                                                  (0, 1.0), (h, 1.0),
                                                                                                  (h * 1.4, 0.5),
                                                                                                  (h * 1.9, 0.02)],
            "engine": [(-DEPTH, 1.04), (0, 1.04), (h, 1.0), (h * 1.05, 0.94), (h * 1.22, 0.90)]
        }.get(s, [(-DEPTH, 1.0), (0, 1.0), (h, 1.0), (h * 1.14, 0.95)])
        self.look = dict(self.look, dark=tuple(0.6 * c for c in self.look["main"]))
        self.tall([(y, x * q * k, z * q * k) for y, q in rows], n=(n, n), windows=0.0,
                  stripe=(0.80, 0.86) if s in ("league", "patched") else None)
        self.look = STYLES[s]
        self.size = 2 * x * k * 1.05, 2 * z * k * 1.05
        return rows[-1][0]

    def roof(self, x, z, y):
        """What stands on a flat roof."""
        if self.style in ("aumbrel", "cut", "grown"):
            return
        b, rng = self.body, self.rng
        for _ in range(int(3 + x * z / 40)):
            w = rng.uniform((0.8, 0.5, 0.8), (2.2, 1.4, 2.0))
            p = (float(rng.uniform(-0.36, 0.36)) * x, y + w[1] / 2 - 0.05, float(rng.uniform(-0.36, 0.36)) * z)
            b.box(w, self.of(str(rng.choice(["second", "metal", "dark"]))), 0.05, p)
            b.lathe([(0.0, 0.03), (min(w[0], w[2]) * 0.36, 0.03), (min(w[0], w[2]) * 0.40, 0.0)],
                    self.of("dark", "grille"), 20, place((p[0], y + w[1], p[2])))
        self.masts([(x * 0.36, y, -z * 0.30), (x * 0.40, y, -z * 0.22)], 4.0)

    def ground(self):
        """How far round it must be kept clear (metres)."""
        return math.hypot(*self.size) / 2

    def inside(self):
        return self._inside


def _enterable(s):
    kind, (w, d, h), back = OPEN[s.kind]
    w, d = w * float(s.rng.uniform(0.95, 1.15)), d * float(s.rng.uniform(0.95, 1.15))
    deep = 5.0 if back else 0.0
    inn = Interior(s.style, f"{s.kind}-{s.seed}", s.detail)
    front = (d + deep) / 2
    thick = ((d + deep) / 2 + 0.3) * 2.0**(1.0 / ROUND[s.style]) * 1.03 - front + 0.35
    out = inn.room("bay", -3.0, front + thick, 3.0, front + thick + 3.0, name="out")
    r = inn.room(kind, -w / 2, front - d, w / 2, front, h)
    inn.door(out, r, 2.0, at=0.0, open_=True)
    if back:
        b = inn.room(back, -w / 2, front - d - 0.4 - deep, w / 2, front - d - 0.4, min(h, 3.4))
        inn.door(r, b)
    s._inside = inn.build()
    top = s.shell(w, d + deep, h + 0.5)
    s.body.parts = cut_out(s.body.parts, [((-1.25, -0.6, front - 0.5), (1.25, 2.75, front + thick + 6))])
    s.high = top
    z = front + thick  # the way in: a porch, its step and its lights
    k, b = s.look, s.body
    q, m = min(3.7, w / 2), (front + 0.2 + z) / 2  # (it fills what's been cut round the way in)
    b.boxes([(x * (1.1 + q) / 2, 1.4, m) for x in (-1, 1)] + [(0, 3.2, m)],
            [(q - 1.1, 4.4, z - front - 0.2)] * 2 + [(2 * q, 0.86, z - front - 0.2)], s.of("second"), 0.08)
    b.boxes([(x * (1.55 + q) / 2, 1.75, z + 0.02) for x in (-1, 1)], [(q - 1.75, 1.3, 0.2)] * 2, s.of("dark"), 0.04)
    b.boxes([(x * (1.55 + q) / 2, 1.75, z + 0.10) for x in (-1, 1)], [(q - 2.0, 1.05, 0.08)] * 2,
            ("lit", tuple(0.8 * c for c in k["glow"]), 0.25), 0.02)
    b.box((3.2, 0.5, 3.2), s.of("dark", "tread"), 0.05, (0, -0.255, z + 0.2))
    b.boxes([(x * 1.22, 1.35, z + 0.02) for x in (-1, 1)], [(0.10, 2.1, 0.06)] * 2, s.shine)
    b.box((2 * q + 0.3, 0.12, 2.6), s.of("mark"), 0.04, (0, 3.67, z + 0.1))
    s.lamps = [((0, 2.6, z + 1.0), tuple(2.2 * c for c in inn.kit["light"]), 9.0)]
    s.roof(*s.size, top)
    s.light((0, top + (2.0 if s.style in ("league", "patched", "engine") else 0.1), 0), (1.0, 0.45, 0.2), 1.6, r=0.25)


def _closed(s):
    k, rng, b = s.kind, s.rng, s.body
    cut = s.style == "cut"
    n = 6 if cut else 40
    s.lamps = []
    if k == "tower":
        w = float(rng.uniform(11, 16))
        h = float(rng.uniform(34, 70))
        s.size, s.high, s.cell, s.macro = (w * 1.2, w * 1.2), h, 3.6, 1.0
        r = w / 2
        if s.style == "aumbrel":
            rows = [(-DEPTH, r * 0.9), (0, r * 0.9), (h * 0.3, r * 0.62), (h * 0.62, r * 0.72), (h * 0.8, r),
                    (h * 0.92, r * 0.5), (h, 0.1)]
        elif s.style == "grown":
            rows = [(-DEPTH, r * 1.2), (0, r * 1.1), (h * 0.25, r * 0.8), (h * 0.5, r * 0.95), (h * 0.8, r * 0.6),
                    (h, 0.4)]
        elif cut:
            rows = [(-DEPTH, r * 0.8), (0, r * 0.9), (h * 0.35, r * 1.05), (h, 0.05)]
        else:
            rows = [(-DEPTH, r), (0, r), (h * 0.45, r), (h * 0.47, r * 0.84), (h * 0.82, r * 0.84), (h * 0.84, r * 0.6),
                    (h, r * 0.56)]
        s.tall(rows, windows=0.45, stripe=(0.90, 0.92) if not cut else None)
        s.masts([(0, h * 0.985, 0), (r * 0.2, h * 0.98, 0)], h * 0.10)
        s.light((0, h * 1.03, 0), (1.0, 0.2, 0.12), float(rng.uniform(1.2, 2.0)), r=0.4)
        return
    if k == "dome":  # a garden under glass
        from . import wild
        r = float(rng.uniform(9, 13))
        s.size, s.high = (2 * r + 2, 2 * r + 2), r * 0.8
        b.lathe([(0, -DEPTH), (r + 0.8, -DEPTH), (r + 0.8, 1.0), (r + 0.3, 1.3), (r - 0.4, 1.3), (r - 0.4, 0.6),
                 (0, 0.6)], s.of("main"), n)
        b.disc(r - 0.4, ("rock", (0.22, 0.17, 0.12)), (0, 0.62, 0), sides=n)
        hues = ((0.20, 0.42, 0.18) if s.style in ("league", "patched", "aumbrel") else s.look["mark"], (0.36, 0.27,
                                                                                                        0.2))
        for i in range(26):
            t, q = i * 2.4, (r - 1.6) * math.sqrt((i + 0.5) / 26)
            kind = ("tree", "fern", "palm", "fern", "grass", "bulb")[i % 6]
            b.merge(
                wild.plant(kind, i % 7, hues, {"tree": 4.0, "palm": 3.6, "fern": 1.3, "grass": 0.8, "bulb": 1.6}[kind],
                           0.7), place((math.sin(t) * q, 0.6, math.cos(t) * q), yaw=i * 77))
        for i in range(8):
            t = np.linspace(0, math.pi, 19)
            a = i * math.pi / 8
            b.tube(np.stack([np.cos(t) * math.sin(a) * r, 1.2 + np.sin(t) * r * 0.72,
                             np.cos(t) * math.cos(a) * r], -1), 0.10, s.of("metal"), 8)
        for q in (0.35, 0.7):
            a = np.linspace(0, 2 * math.pi, 49)
            c = math.sqrt(1 - q * q)
            b.tube(np.stack([np.sin(a) * r * c, np.full(49, 1.2 + r * 0.72 * q),
                             np.cos(a) * r * c], -1), 0.08, s.of("metal"), 8)
        t = np.linspace(0, math.pi / 2, 13)
        s.glass = Solid().lathe([(max(0.001,
                                      math.cos(v) * r * 0.99), 1.2 + math.sin(v) * r * 0.71)
                                 for v in t], ("glass", (0.55, 0.72, 0.75)), 48)
        s.lamps = [((0, r * 0.55, 0), (3.0, 2.6, 2.9), r * 1.3)]
        return
    if k == "silo":
        r, h = float(rng.uniform(2.4, 3.6)), float(rng.uniform(9, 14))
        s.size, s.high = (r * 5.0, r * 2.4), h
        for x in (-r * 1.25, r * 1.25):
            b.lathe([(0, -DEPTH), (r, -DEPTH), (r, h * 0.8), (r * 0.92, h * 0.9), (r * 0.5, h * 0.98), (0, h)],
                    s.of("main"), n, place((x, 0, 0)))
            for y in (0.12, 0.4, 0.68):
                b.lathe([(r * 1.0, h * y - 0.25), (r * 1.05, h * y - 0.2), (r * 1.05, h * y + 0.2),
                         (r * 1.0, h * y + 0.25)], s.of("mark" if y == 0.68 else "metal"), n, place((x, 0, 0)))
            b.boxes([(x + 0.3 * q, h * 0.4, r + 0.18) for q in (-1, 1)], [(0.07, h * 0.8, 0.07)] * 2, s.of("metal"))
            m = int(h * 0.8 / 0.4)
            b.boxes([(x, 0.3 + 0.4 * i, r + 0.18) for i in range(m)], [(0.6, 0.05, 0.05)] * m, s.of("metal"))
        b.tube([(-r * 1.25, h, 0), (-r * 1.25, h + 0.8, 0), (r * 1.25, h + 0.8, 0), (r * 1.25, h, 0)], 0.22,
               s.of("metal"), 12)
        return
    if k == "mast":
        h = float(rng.uniform(18, 30))
        s.size, s.high = (5, 5), h
        b.box((4, DEPTH + 0.5, 4), s.of("dark", "concrete"), 0.1, (0, 0.5 - (DEPTH + 0.5) / 2, 0))
        for x in (-1, 1):
            for z in (-1, 1):
                b.tube([(x * 1.5, 0.4, z * 1.5), (x * 0.3, h, z * 0.3)], 0.10, s.of("metal"), 8)
        m = int(h / 2)
        for i in range(m):
            y, q = 0.4 + (h - 0.4) * i / m, 1.5 - 1.2 * i / m
            y1, q1 = 0.4 + (h - 0.4) * (i + 1) / m, 1.5 - 1.2 * (i + 1) / m
            for a, c in (((-1, 1), (1, 1)), ((1, 1), (1, -1)), ((1, -1), (-1, -1)), ((-1, -1), (-1, 1))):
                b.tube([(a[0] * q, y, a[1] * q), (c[0] * q1, y1, c[1] * q1)], 0.045, s.of("metal"), 6)
        m4 = place((0, h, 0), pitch=-35, yaw=float(rng.uniform(0, 360)))
        rr = np.linspace(0, 2.6, 9)
        b.lathe([(float(v), 0.10 * float(v)**2) for v in rr] + [(float(v), 0.10 * float(v)**2 - 0.06)
                                                                for v in rr[::-1]], s.of("main"), 32,
                m4 @ place(pitch=90))
        s.light((0, h + 1.5, 0), (1.0, 0.2, 0.12), 1.4, r=0.3)
        return
    if k == "power":
        s.size, s.high = (12, 10), 7.0
        b.box((11, DEPTH + 0.4, 9), s.of("dark", "concrete"), 0.1, (0, 0.4 - (DEPTH + 0.4) / 2, 0))
        b.lathe([(3.0, 0.4), (3.0, 1.4), (2.3, 2.0), (2.1, 2.1)], s.of("main"), n)
        b.lathe([(1.9, 2.0), (1.9, 5.4)], ("lit", s.look["glow"], 2.0), n)
        b.lathe([(2.1, 5.3), (2.5, 5.6), (2.7, 6.4), (1.2, 7.0), (0, 7.0)], s.of("main"), n)
        for i in range(6):
            a = i * math.pi / 3
            x, z = math.sin(a), math.cos(a)
            b.tube([(x * 2.9, 0.6, z * 2.9), (x * 2.35, 2.6, z * 2.35), (x * 2.35, 5.2, z * 2.35)], 0.16, s.of("metal"),
                   10)
        for x in (-1, 1):
            b.box((1.6, 2.2, 3.4), s.of("second"), 0.06, (x * 4.4, 1.5, 0))
            b.tube([(x * 3.7, 1.0, 0.6), (x * 2.6, 1.0, 0.3)], 0.2, s.of("metal"), 10)
            b.box((0.05, 0.4, 1.0), ("lit", (0.4, 1.0, 0.5), 1.0), 0, (x * 5.21, 1.8, 0.6))
        s.lamps = [((0, 3.6, 3.0), tuple(3.0 * c for c in s.look["glow"]), 14.0)]
        return
    if k in ("pad", "pad dock"):
        _pad(s, n)
        old, s.body = s.body, Solid()  # (out of the ground a little, to be seen)
        s.body.merge(old, place((0.0, PAD, 0.0)))
        s.lights = [((p[0], p[1] + PAD, p[2]), c, v) for p, c, v in s.lights]
        return
    if k == "giant":
        _giant(s)
        return
    s.size, s.high = (8.0, 1.4), 3.4  # wall: 8 m of it, along x
    b.box((8.0, DEPTH + 3.0, 0.7), s.of("main"), 0.06, (0, 3.0 - (DEPTH + 3.0) / 2, 0))
    b.boxes([(x, 1.2, 0) for x in (-4.0, 4.0)], [(0.8, 4.4 + DEPTH / 2, 1.2)] * 2, s.of("second"), 0.08)
    b.box((8.0, 0.25, 0.9), s.of("mark"), 0.04, (0, 3.1, 0))
    b.boxes([(x, 1.6, z * 0.36) for x in (-2, 0, 2) for z in (-1, 1)], [(1.7, 2.2, 0.06)] * 6, s.of("second"), 0.02)


def _pad(s, n):
    k, b, cut = s.kind, s.body, s.style == "cut"
    if k == "pad":  # to land on: its middle is where a ship stands
        r = 26.0
        s.size, s.high, s.pad = (2 * r, 2 * r), 0.0, (0.0, 0.0, 0.0, 2 * r - 6)
        b.lathe([(0, -DEPTH), (r - 1, -DEPTH), (r, -0.5), (r, 0.0), (0, 0.0)], s.of("dark", "concrete"),
                6 if cut else 8 if s.style == "engine" else 64, None, 5.0)
        b.disc(r * 0.80, s.of("mark"), (0, 0.02, 0), sides=64, hole=r * 0.76)
        b.disc(r * 0.40, s.of("mark"), (0, 0.02, 0), sides=48, hole=r * 0.37)
        for i in range(12):
            a = 2 * math.pi * i / 12
            p = (math.sin(a) * r * 0.93, 0.0, math.cos(a) * r * 0.93)
            b.lathe([(0.35, 0), (0.30, 0.25), (0.12, 0.30)], s.of("metal"), 14, place(p))
            s.light((p[0], 0.34, p[2]), s.look["glow"], 1.0 + 0.1 * (i % 2), r=0.14)
        b.boxes([(math.sin(a) * r * 0.58, 0.02, math.cos(a) * r * 0.58) for a in (0.0, math.pi)],
                [(0.9, 0.03, r * 0.24)] * 2, s.of("mark"))
    else:  # and a bigger one, that holds what stands on it
        _dock(s, n)


def _dock(s, n):
    """A pad for a ship of medium size, with arms either side to hold her, and a gantry over her tail."""
    b, r = s.body, 46.0
    s.size, s.high, s.pad = (2 * r, 2 * r), 0.0, (0.0, 0.0, 0.0, 2 * r - 6)
    b.lathe([(0, -DEPTH), (r - 1, -DEPTH), (r, -0.5), (r, 0.0), (0, 0.0)], s.of("dark", "concrete"),
            n if n < 9 else 8 if s.style == "engine" else 72, None, 5.0)
    b.disc(r * 0.86, s.of("mark"), (0, 0.02, 0), sides=72, hole=r * 0.83)
    b.boxes([(0, 0.02, z) for z in np.arange(-30.0, 31.0, 7.5)], [(0.8, 0.03, 4.0)] * 9, s.of("mark"))
    for x in (-1, 1):
        for z in (-20.0, 0.0, 20.0):  # what holds her
            at = x * 21.0
            b.box((7.0, 3.4, 5.0), s.of("second"), 0.2, (at + x * 4.0, 1.7, z))
            b.box((5.0, 1.6, 6.2), s.of("main"), 0.2, (at + x * 4.0, 4.0, z))
            b.tube([(at + x * 3.0, 4.2, z), (at - x * 1.0, 6.4, z), (at - x * 5.0, 5.2, z)], 0.75, s.of("metal"), 14)
            b.box((1.0, 3.0, 4.6), s.of("dark", "tread"), 0.15, (at - x * 5.4, 4.9, z))
            b.box((0.16, 0.5, 2.6), ("lit", s.look["glow"], 1.4), 0, (at + x * 7.55, 2.0, z))
            s.light((at + x * 4.0, 5.1, z), s.look["glow"], 1.2, r=0.25)
        b.box((4.4, 21.0, 5.5), s.of("main"), 0.25, (x * 27.0, 10.5, -34.0))
        b.box((3.0, 19.0, 0.3), s.of("second"), 0.05, (x * 27.0, 10.5, -31.2))
        b.boxes([(x * 27.0, y, -30.98) for y in (5.0, 9.0, 13.0, 17.0)], [(1.8, 0.9, 0.08)] * 4,
                ("lit", (1.0, 0.86, 0.6), 1.0), 0.02)
        b.tube([(x * 25.2, 2.0, -31.0), (x * 16.0, 0.6, -24.0), (x * 9.0, 2.6, -20.0)], 0.35, s.of("metal"), 12)
        s.light((x * 27.0, 24.2, -34.0), (1.0, 0.25, 0.12), 1.3, r=0.35)
    b.box((60.0, 3.0, 6.4), s.of("second"), 0.3, (0, 22.0, -34.0))
    b.box((61.0, 0.7, 7.0), s.of("mark"), 0.1, (0, 23.7, -34.0))
    b.box((6.0, 3.2, 8.0), s.of("main"), 0.3, (7.0, 19.0, -33.0))
    b.tube([(7.0, 18.0, -33.0), (7.0, 11.0, -33.0)], 0.12, s.of("metal"), 8)
    b.box((2.2, 0.9, 2.2), s.of("mark"), 0.1, (7.0, 10.6, -33.0))
    s.lamps = [((x * 14.0, 19.0, -30.0), (3.4, 3.0, 2.4), 46.0) for x in (-1, 1)]


def _giant(s):
    """A people's colossus, down on one knee for good, and what's been built onto it."""
    from . import giants
    b, look = s.body, s.look
    m, _ = giants.mech("colossus", s.style, min(0.8, s.detail))
    pose = m.pose(kneel=1.0, arms=0.0, pitch=-0.12)
    a = m.arrays
    i = a["bones"][:, 0].astype(int)
    pos = np.einsum("nij,nj->ni", pose[i][:, :, :3], a["pos"]) + pose[i][:, :, 3]
    nor = np.einsum("nij,nj->ni", pose[i][:, :, :3], a["nor"])
    pos[:, 1] -= max(0.0, float(np.percentile(pos[:, 1], 0.05)))
    lo, hi = pos.min(0), pos.max(0)
    mid = (lo + hi) / 2 * (0.0, 0.0, 1.0)
    pos -= mid
    lo, hi = lo - mid, hi - mid
    b.parts.append((pos, nor, a["uv"], a["col"], a["mat"], a["idx"].astype(np.int64)))
    b.n = sum(len(q[0]) for q in b.parts)
    H, w, d = float(hi[1]), float(max(-lo[0], hi[0])), float(hi[2])
    s.size, s.high, s.macro, s.cell = (2 * w, 2 * d), H, 0.0, 3.6
    r = max(w, d) * 1.03
    b.lathe([(0, -DEPTH), (r, -DEPTH), (r, 0.5), (r - 1.2, 1.1), (r - 9.0, 1.1), (r - 9.0, 0.12), (0, 0.12)],
            s.of("dark", "concrete"), 6 if s.style == "cut" else 8 if s.style == "engine" else 72, None, 6.0)
    b.disc(r - 2.6, s.of("mark"), (0, 1.13, 0), sides=72, hole=r - 3.6)
    # two towers of scaffolding up to its shoulders, with decks and lifts
    top = H * 0.80
    for x in (-1, 1):
        cx, cz, q = x * (w + 9.0), -d * 0.10, 6.5
        for px in (-q, q):
            for pz in (-q, q):
                b.tube([(cx + px, -DEPTH, cz + pz), (cx + px, top, cz + pz)], 0.55, s.of("metal"), 10)
        floors = int(top / 13)
        for f in range(floors + 1):
            y = 1.2 + f * (top - 2.0) / floors
            b.box((2 * q + 2, 0.5, 2 * q + 2), s.of("dark", "tread"), 0.06, (cx, y, cz))
            if f < floors:
                y1 = 1.2 + (f + 1) * (top - 2.0) / floors
                for pz in (-q, q):
                    e = 1 if f % 2 else -1
                    b.tube([(cx - q * e, y, cz + pz), (cx + q * e, y1, cz + pz)], 0.26, s.of("metal"), 7)
                b.box((5.0, (y1 - y) * 0.62, 6.0), s.of("main" if f % 3 else "second"), 0.2,
                      (cx + x * 1.5, y + (y1 - y) * 0.36, cz))
                b.boxes([(cx + x * 1.5, y + (y1 - y) * 0.42, cz + e * 3.03) for e in (-1, 1)],
                        [(3.6, (y1 - y) * 0.20, 0.08)] * 2, ("lit", (1.0, 0.86, 0.6), 1.1), 0.02)
            if f % 2 == 0 and f:
                s.light((cx + x * (q + 1), y + 0.8, cz + q), look["glow"], 1.1, r=0.4)
            if f in (floors // 2, floors):  # a bridge over to it
                b.box((w * 0.55, 0.6, 4.0), s.of("dark", "tread"), 0.08, (cx - x * (q + w * 0.25), y, cz))
                for e in (-1, 1):
                    b.box((w * 0.55, 0.18, 0.18), s.of("mark"), 0.02, (cx - x * (q + w * 0.25), y + 1.5, cz + e * 1.9))
        b.box((2 * q + 5, 1.6, 4.0), s.of("mark"), 0.2, (cx, top + 1.4, cz))  # and a crane on top
        b.tube([(cx, top, cz), (cx, top + 16, cz)], 1.1, s.of("second"), 14)
        b.box((5.0, 4.0, 6.0), s.of("main"), 0.3, (cx, top + 15, cz))
        b.box((2.2, 2.2, 44.0), s.of("metal"), 0.2, (cx, top + 18, cz + 15.0))
        b.tube([(cx, top + 17, cz + 33), (cx, top - 26, cz + 33)], 0.16, s.of("metal"), 6)
        b.box((4.0, 3.0, 4.0), s.of("second"), 0.2, (cx, top - 27, cz + 33))
        s.light((cx, top + 20.4, cz + 36), (1.0, 0.2, 0.12), 1.6, r=0.6)
    # houses against its heel, and pipes up into its back
    for j, (x, z, wide, high) in enumerate(((-0.45, -1.05, 11.0, 34.0), (0.0, -1.18, 14.0, 52.0),
                                            (0.48, -1.05, 11.0, 27.0))):
        x, z, n = x * w * 1.5, z * d, ROUND[s.style]
        s.tall([(-DEPTH, wide, wide), (0, wide, wide), (high, wide * 0.94, wide * 0.94),
                (high + 3, wide * 0.7, wide * 0.7)], at=(x, 0.0, z), n=(n, n), windows=0.5)
        b.tube([(x, high + 1, z), (x * 0.8, high + 14, z + 6), (x * 0.4, H * 0.52, z * 0.32)], 1.5, s.of("metal"), 14)
    s.light((0.0, H + 2.0, 0.0), (1.0, 0.2, 0.12), 2.0, r=0.9)
    s.lamps = [((0.0, 30.0, d + 16.0), (5.0, 4.4, 3.4), 90.0)] + [
        ((x * (w + 9.0), 14.0, 14.0), (3.6, 3.2, 2.6), 60.0) for x in (-1, 1)]


_made = {}


def make(kind, style="league", seed=0, detail=1.0):
    """A Building (see the module doc); the same one each time for the same words."""
    if kind not in KINDS:
        raise ValueError(f"unknown building {kind!r}: use one of {KINDS}")
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}: use one of {list(STYLES)}")
    key = kind, style, seed, round(detail, 2)
    if key not in _made:
        s = Building(kind, style, seed, detail)
        (_enterable if kind in OPEN else _closed)(s)
        _made[key] = s
    return _made[key]


@dataclass
class Place:
    kind: str
    seed: int
    at: tuple  # (x, z)
    yaw: float
    r: float  # how far round it is taken


@dataclass
class Town:
    style: str
    size: int
    radius: float
    places: list = field(default_factory=list)
    done: bool = True

    def building(self, p, detail=1.0):
        return make(p.kind, self.style, p.seed, detail)


def town(style="league", seed=0, size=2):
    """Where a settlement's buildings stand, round a square at (0, 0): size 1 (an outpost) to 4 (a small city)."""
    rng = rng_for("hifi-town", style, seed, size)
    size = max(1, min(4, int(size)))
    t = Town(style, size, 0.0)
    first = {
        1: ["shop", "bar", "power", "mast", "home", "dome"],
        2: ["office", "shop", "bar", "clinic", "workshop", "power", "mast", "dome", "silo", "guard"] + ["home"] * 6,
        3: [
            "hall", "office", "shop", "bar", "clinic", "workshop", "yard", "guard", "power", "mast", "tower", "tower",
            "dome", "dome", "silo", "shop", "bar"
        ] + ["home"] * 12, 4: [
            "hall", "office", "shop", "bar", "clinic", "workshop", "yard", "guard", "power", "power", "mast", "dome",
            "dome", "dome", "silo", "silo", "shop", "bar", "shop", "bar", "office", "clinic"
        ] + ["tower"] * 9 + ["home"] * 22
    }[size]
    pads = {1: 1, 2: 2, 3: 3, 4: 4}[size]
    square = {1: 12.0, 2: 16.0, 3: 22.0, 4: 28.0}[size]

    def free(x, z, r):
        if math.hypot(x, z) < square + r:
            return False
        a = math.atan2(x, z)  # four roads out of the square stay clear
        road = min(abs((a - q * math.pi / 2 + math.pi) % (2 * math.pi) - math.pi) for q in range(4))
        if road < math.pi / 4 and abs(math.sin(road)) * math.hypot(x, z) < r + 3.5:
            return False
        return all(math.hypot(x - p.at[0], z - p.at[1]) > r + p.r + 2.5 for p in t.places)

    for kind in first + ["pad"] * pads:
        n = {"home": 4, "tower": 3}.get(kind, 2)
        k = int(rng.integers(n))
        r = {
            "home": 6.5, "bar": 13.0, "hall": 21.0, "yard": 13.5, "workshop": 12.5, "tower": 11.0, "dome": 14.5,
            "silo": 9.5, "mast": 3.6, "power": 8.0, "pad": 27.0, "clinic": 11.5, "office": 11.0, "shop": 12.0,
            "guard": 11.0
        }[kind]
        r *= 1.3 if ROUND[style] < 5 and kind in OPEN else 1.05
        for i in range(4000):
            a, d = float(rng.uniform(0, 2 * math.pi)), square + r + i * 0.05 * float(rng.uniform(0.2, 1.0))
            x, z = math.sin(a) * d, math.cos(a) * d
            if free(x, z, r):
                yaw = math.degrees(math.atan2(-x, -z))  # facing the square, squarely
                t.places.append(Place(kind, k, (x, z), round(yaw / 90.0) * 90.0 if kind != "pad" else 0.0, r))
                t.radius = max(t.radius, d + r)
                break
    return t


def stronghold(style="league", seed=0, done=True):
    """The same for a base made of a colossus (procibattle.strongholds): the giant in the middle, and before it, when
    it's done, its works, two shops and what else there is, with a dock on one side and two pads on the other."""
    t = Town(style, 1, 200.0, done=done)
    t.places.append(Place("giant", 0, (0.0, 0.0), 0.0, 92.0))
    t.places.append(Place("power", 0, (-104.0, -84.0), 90.0, 8.4))
    if not done:
        return t
    k = int(seed) % 2
    for kind, x, z, yaw in (("yard", 0.0, 132.0, 0.0), ("workshop", 31.0, 130.0, 0.0), ("shop", -30.0, 130.0, 0.0),
                            ("shop", -58.0, 118.0, 0.0), ("bar", 62.0, 118.0, 0.0), ("guard", 110.0, 96.0, 90.0),
                            ("home", 96.0, -92.0, 180.0), ("home", 78.0, -106.0, 180.0), ("silo", -84.0, -108.0, 0.0),
                            ("mast", 108.0, -72.0, 0.0)):
        r = {"home": 6.5, "bar": 13.0, "yard": 13.5, "workshop": 12.5, "silo": 9.5, "mast": 3.6, "shop": 12.0,
             "guard": 11.0}[kind] * (1.3 if ROUND[style] < 5 and kind in OPEN else 1.05)
        n = 1 if x == -58.0 else 0
        t.places.append(Place(kind, (k + n) % 2, (x, z), yaw, r))
    t.places.append(Place("pad dock", 0, (-158.0, 14.0), 0.0, 48.0))
    t.places.append(Place("pad", 0, (158.0, -18.0), 0.0, 27.0))
    t.places.append(Place("pad", 1, (158.0, 44.0), 0.0, 27.0))
    return t


# ---------------------------------------------------------------------- the rooms in ships
def aboard(ship):
    """The rooms of a ship a person can walk about (a rooms.Interior, built). The smallest ships have them too, though
    there's more room in there than there is ship.

    Its cockpit's windows look ahead (or are screens, .screens, where it's deep in the hull or the hull has no glass);
    .frame is the matrix from its axes to the ship's, .eye where the pilot looks from (the ship's axes), .way_out where
    the way outside is, on its floor (x, z). The seats are spots: `helm` is the pilot's.
    """
    if getattr(ship, "_aboard", None) is None:
        ship._aboard = _aboard(ship)
    return ship._aboard


def _aboard(ship):
    if ship.kind == prometheus.KIND:
        from . import flagship
        return flagship.rooms(ship)
    lo, hi = ship.body.bounds()
    long, high = float(hi[2] - lo[2]), float(hi[1] - lo[1])
    big, small = long > 180, ship.long < 20
    inn = Interior(ship.style, f"aboard-{ship.kind}-{ship.seed}", ship.detail)
    inn.screens = big or ship.style == "engine"
    long_in = min(max(17.0, long * 0.62), 26.0 if not big else 44.0)
    w = min(max(3.4, float(hi[0] - lo[0]) * 0.22), 6.0 if not big else 14.0)
    h = 2.6 if not big else 4.0
    z = 0.0
    cock = inn.room("bridge" if big else "cockpit", -min(w, 14) / 2, z,
                    min(w, 14) / 2, z + (3.6 if not big else 11.0), h, ("n", ), "helm")
    z = cock.z1 + 0.4
    rest = long_in - (cock.z1 - cock.z0) - 1.6
    if big:
        hall = inn.room("corridor", -1.6, z, 1.6, z + rest * 0.66, 3.0, name="passage")
        inn.door(cock, hall)
        for side, kinds in ((-1, ("quarters", "medbay")), (1, ("bar", "guard"))):
            for i, kind in enumerate(kinds):
                a = z + 0.4 + i * (rest * 0.33)
                r = inn.room(kind, side * 2.0, a, side * 10.5, a + rest * 0.33 - 0.8, 3.2)
                inn.door(hall, r)
        eng = inn.room("engine", -7, hall.z1 + 0.4, 7, hall.z1 + 0.4 + rest * 0.34, 6.0)
        inn.door(hall, eng)
        out = 0.0, hall.z1 - 1.4
    elif small:  # the cockpit, a bunk and a locker, and what drives it
        live = inn.room("quarters", -1.7, z, 1.7, z + 3.6, h, name="cabin")
        inn.door(cock, live, 1.0)
        eng = inn.room("engine", -1.5, live.z1 + 0.4, 1.5, live.z1 + 3.6, h)
        inn.door(live, eng, 1.0)
        out = 0.0, (live.z0 + live.z1) / 2
    else:
        hold = deepspace.base(ship.kind) in HOLDS
        live = inn.room("quarters", -w / 2, z, w / 2, z + rest * (0.28 if hold else 0.42), h)
        inn.door(cock, live, 1.2)
        mid = inn.room("cargo", -w / 2, live.z1 + 0.4, w / 2, live.z1 + 0.4 + rest * (0.42 if hold else 0.28),
                       h + (0.6 if hold else 0), name="hold")
        inn.door(live, mid, 1.4)
        eng = inn.room("engine", -w / 2, mid.z1 + 0.4, w / 2, mid.z1 + 0.4 + rest * 0.30, h)
        inn.door(mid, eng, 1.2)
        out = 0.0, (mid.z0 + mid.z1) / 2
    inn.build()
    inn.way_out = out
    # the helm where the ship's own seat is, looking along +Z
    y = ship.eye[1] - 1.6 if not big else (lo[1] + high * 0.6)
    front = ship.eye[2] + 1.5 if not big else float(lo[2] + hi[2]) / 2 + long_in / 2
    inn.frame = place((0, y, front), yaw=180)
    helm = next(q for q in inn.spots if q.what == "helm").at
    # (in the pilot's own seat: of two, the left one)
    inn.eye = tuple(float(v) for v in (inn.frame @ (helm[0], helm[1] + 1.42, helm[2], 1.0))[:3])
    return inn


__all__ = ["KINDS", "OPEN", "Building", "Place", "Town", "aboard", "make", "stronghold", "town"]
