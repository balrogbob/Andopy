"""What asteroid stations (procibattle.anchorage) look like, part by part, in the six ways of building of hulls.STYLES.

    m = anchors.make("dock", "league", seed=1)                  # a Piece: .body, .lights, .turrets as a Station's
    anchors.place_of(part)                                       # the matrix from a part's own axes to its station's
    anchors.make("neck"), anchors.make("foot")                   # NECK metres of what it stands on, and the end of it
    inn = anchors.deck("league", 1, ("factory", "yard"))         # a rooms.Interior: the dock's halls, and a room for
    anchors.deck_frame()                                         # each kind of part; and where they are in the station
    anchors.GATES                                                # where one comes in from the arms: the inn's (x, z)

Parts go on along +Z from where they're joined; a dock's middle is at (0, 0, 0), its arms along x."""
import math

import numpy as np

from .. import anchorage as A
from ..noise import rng_for
from .geo import Solid, place
from .hulls import STYLES
from .rooms import Interior
from .stations import Station, _arms

KINDS = (*A.PARTS, "neck", "foot")
NECK = 40.0                                              # metres to a piece of it
YARD = (0.0, 62.0, 170.0), 262.0                         # where what's being built is, and how long it can be drawn
DECK = -7.0                                              # how high the floor is, in a dock
GATES = (25.6, 0.0), (-25.6, 0.0)
ROOMS = {"factory": ("workshop", 11, 9), "refinery": ("engine", 11, 9), "yard": ("yard", 15, 11),
         "stores": ("cargo", 13, 9), "quarters": ("quarters", 9, 9), "turret": ("guard", 8, 7),
         "solar": ("control", 8, 7), "capital": ("lookout", 13, 9)}


class Piece(Station):
    def __init__(self, kind, style, seed, detail):
        self.kind, self.style, self.seed, self.detail = kind, style, seed, detail
        self.long, self.bay, self.cell = 300.0, None, {"capital": 7.0, "yard": 7.0, "turret": 3.0}.get(kind, 5.0)
        self.look = STYLES[style]
        self.body, self.parts = Solid(), {}
        self.engines, self.guns, self.turrets, self.docks, self.bays, self.lights = [], [], [], [], [], []
        self.lofts, self.eye, self.foot, self.wheels = [], (0.0, 0.0, 0.0), 0.0, []
        self.rng = rng_for("hifi-anchor", kind, style, seed)
        self.macro, self._inside = 7.0, None

    def collar(self, z, way=1.0, r=11.0, y=0.0):
        """What the next part is joined to."""
        m = place((0.0, y, z), pitch=90.0 if way > 0 else -90.0)
        self.body.lathe([(r, -3.0), (r, 0.0), (r * 0.86, 0.5), (r * 0.5, 0.5), (r * 0.46, -0.5), (0, -0.5)],
                        self.of("metal"), 6 if self.style == "cut" else 36, m)
        self.body.lathe([(r * 1.02, -2.0), (r * 1.06, -1.8), (r * 1.06, -0.8), (r * 1.02, -0.6)], self.of("mark"),
                        6 if self.style == "cut" else 36, m)

    def spine(self, z0, z1, r, y=0.0):
        """What holds a part together."""
        self.body.tube([(0.0, y, z0), (0.0, y, z1)], r, self.of("second"), 6 if self.style == "cut" else 20)
        n = max(2, int((z1 - z0) / 14.0))
        self.body.boxes([(0.0, y, z0 + (i + 0.5) * (z1 - z0) / n) for i in range(n)], [(r * 2.5, r * 2.5, 2.4)] * n,
                        self.of("metal"), 0.5)

    def block(self, rows, at=(0.0, 0.0, 0.0), main="main", windows=0.3, stripe=None, n=None):
        """A hull along z: (z, half wide, half high), ..."""
        k = n or self.look["n"]
        return self.lying(rows, place(at), k if k[0] > 1.6 else (1.8, 1.8), main=main, windows=windows, stripe=stripe)


def _dock(s, half, high, long, arms):
    w, h, e = half * 0.84, high * 0.72, long / 2
    s.block([(-e + 2, w * 0.55, h * 0.55), (-e + 8, w * 0.8, h * 0.8), (-e * 0.55, w, h), (e * 0.55, w, h),
             (e - 8, w * 0.8, h * 0.8), (e - 2, w * 0.55, h * 0.55)], stripe=(0.46, 0.50))
    for z, way in ((e, 1.0), (-e, -1.0)):
        s.collar(z - 0.5 * way, way)
    s.body.lathe([(w * 0.50, h * 0.86), (w * 0.44, high - 3.0), (11.0, high - 1.0), (11.0, high), (0, high)],
                 s.of("second"), 6 if s.style == "cut" else 40)
    for x in (-1, 1):                                    # where the arms come out of it, and what they're held by
        s.body.boxes([(x * w * 1.0, 0, 0)], [(w * 0.34, h * 0.8, h * 1.3)], s.of("second", "plating"), 1.2)
        for z in (-1, 1):
            s.body.tube([(x * w * 0.9, 0, z * long * 0.24), (x * arms * 0.8, 0, z * 2.0)], 1.3, s.of("metal"), 10)
            colour = (0.2, 1.0, 0.4) if x > 0 else (1.0, 0.2, 0.1)
            s.light((x * (arms + 1.0), 4.5, z * 8.0), colour, 0.8 + 0.1 * z, r=0.35)
        s.body.boxes([(x * (arms - 5.0), y, 0.0) for y in (-4.6, 4.6)], [(7.0, 1.6, 26.0)] * 2, s.of("mark"), 0.5)
        s.body.boxes([(x * (arms - 1.0), y, z) for y in (-4.6, 4.6) for z in (-11.0, 11.0)], [(3.0, 2.6, 3.4)] * 4,
                     s.of("dark", "metal"), 0.5)
    _arms(s, 0.0, arms, 2)
    s.masts([(w * 0.5 * x, h * 0.9, z * e * 0.5) for x, z in ((-1, -1), (1, 1), (1, -1))], high * 0.28)
    for z in (-1, 1):
        s.light((0.0, -h - 0.6, z * e * 0.5), (1.0, 0.75, 0.3), 0.0, r=0.8)


def _factory(s):
    s.spine(0, 148, 7.5)
    for i, x in enumerate((-1, 1)):
        s.block([(8, 20, 15), (14, 26, 21), (128, 26, 21), (136, 19, 14)], (x * 36.0, 0.0, 0.0),
                main="main" if i else "second", windows=0.12, stripe=(0.84, 0.88))
        for z in (30.0, 72.0, 112.0):
            s.body.tube([(0, 0, z), (x * 16.0, 0, z)], 3.4, s.of("second"), 10)
        s.body.box((30.0, 16.0, 1.0), ("lit", s.look["glow"], 0.9), 0, (x * 36.0, 0.0, 136.6))
        for j in range(4):
            p = np.array([x * 36.0, 20.0, 28.0 + 26.0 * j])
            s.body.tube([p, p + (0, 13.0, 0)], 3.0, s.of("metal"), 14)
            s.light(tuple(p + (0, 13.4, 0)), (1.0, 0.45, 0.12), 0.0, r=0.8)
    for j in range(3):
        o = (0.0, 17.0, 36.0 + 36.0 * j)
        s.body.lathe([(0, -12), (5, -11), (7.5, -8), (7.5, 8), (5, 11), (0, 12)], s.of("main"), 28, place(o))
        s.body.lathe([(7.6, 2.0), (7.9, 2.2), (7.9, 4.0), (7.6, 4.2)], s.of("mark"), 28, place(o))
    s.collar(150)


def _refinery(s):
    s.spine(0, 128, 7.0)
    for i in range(6):
        x, z = (-1, 1)[i % 2], 24.0 + 39.0 * (i // 2)
        o = np.array([x * 36.0, 0.0, z])
        if (i + i // 2) % 2:
            s.body.ball(17.5, s.of("main"), tuple(o), 20, 36)
            s.body.lathe([(17.6, -1.8), (18.5, -1.5), (18.5, 1.5), (17.6, 1.8)], s.of("mark"), 36, place(o))
        else:
            s.body.lathe([(0, -33), (10, -31.5), (14, -27), (14, 27), (10, 31.5), (0, 33)], s.of("second"), 32,
                         place(o))
            s.body.lathe([(14.1, 14), (14.9, 14.3), (14.9, 17.5), (14.1, 17.8)], s.of("mark"), 32, place(o))
        for y in (-7.0, 7.0):
            s.body.tube([o + (0, y, 0), (x * 16.0, y * 1.3, z), (0, y * 0.6, z)], 1.6, s.of("metal"), 10)
    for z in (44.0, 84.0):
        s.body.tube([(0, 0, z), (0, 33.0, z)], 2.2, s.of("metal"), 12)
        s.light((0, 34.0, z), (1.0, 0.5, 0.15), 0.0, r=1.8)
    s.collar(130)


def _yard(s):
    """A cradle that's open over the top, with what's being built in it."""
    (_, up, mid), long = YARD
    s.spine(0, 328, 8.0)
    sides = 6 if s.style in ("cut", "engine") else 24
    for i in range(9):
        z = mid + (i / 8 - 0.5) * long
        a = np.linspace(math.radians(-142), math.radians(142), sides + 1)      # (from below, round both sides)
        p = np.stack([np.sin(a) * 74.0, up - np.cos(a) * 52.0, np.full(sides + 1, z)], -1)
        s.body.tube(p, 2.6, s.of("main" if i % 2 else "mark", "paint"), 8)
        s.body.tube([(0, 0, z), (0, up - 52.0, z)], 3.4, s.of("second"), 10)
        for e in (0, -1):
            s.light(tuple(p[e]), (1.0, 0.8, 0.4), 1.2 + 0.1 * i, r=1.4)
    for deg in (-142, -95, -48, 48, 95, 142):
        a = math.radians(deg)
        s.body.tube([(math.sin(a) * 74.0, up - math.cos(a) * 52.0, mid + q * long / 2) for q in (-1, 1)], 1.7,
                    s.of("metal"), 8)
    for x in (-1, 1):                                    # a gantry on each side, and where its people are
        s.block([(-16, 9, 8), (-12, 12, 11), (12, 12, 11), (16, 9, 8)], (x * 68.0, up, mid - 70.0), windows=0.5)
        s.block([(-16, 9, 8), (-12, 12, 11), (12, 12, 11), (16, 9, 8)], (x * 68.0, up, mid + 70.0), windows=0.5)
        s.body.boxes([(x * 50.0, up + 8.0, mid + q) for q in (-70.0, 70.0)], [(28.0, 2.4, 2.4)] * 2, s.of("mark"), 0.3)
    s.collar(330)


def _solar(s):
    s.body.tube([(0, 0, 0), (0, 0, 118)], 2.4, s.of("metal"), 16)
    s.body.lathe([(7, 0), (7, 3), (3, 7), (0, 7)], s.of("second"), 24, place(pitch=90))
    for i in range(3):
        m = place((0, 0, 30.0 + 34.0 * i))
        t = Solid()
        keep, s.body = s.body, t
        s.panels((3.0, 0, 0), 31.0, 64.0)
        s.body = keep
        s.body.merge(t, m)
    s.light((0, 0, 119), (1.0, 0.2, 0.12), 1.6, r=0.8)


def _stores(s):
    s.spine(0, 88, 7.0)
    rng = s.rng
    for j in range(4):
        for i in range(4):
            a = math.radians(45 + 90 * i)
            o = np.array([math.sin(a) * 23.0, math.cos(a) * 23.0, 12.0 + 21.0 * j])
            look = s.of(("main", "second", "mark", "dark")[int(rng.integers(0, 4))], "paint")
            s.body.box((17.0, 17.0, 18.0), look, 1.0, tuple(o))
            s.body.boxes([o + (0, 0, z) for z in (-6, 0, 6)], [(17.6, 17.6, 1.2)] * 3, s.of("metal"), 0.2)
            if i % 2 == 0:
                s.body.tube([(0, 0, o[2]), o], 2.0, s.of("metal"), 8)
                s.body.tube([(0, 0, o[2]), (-o[0], o[1], o[2])], 2.0, s.of("metal"), 8)
    s.collar(90)


def _quarters(s):
    s.spine(0, 69, 7.0)
    for z in (19.0, 50.0):
        s.block([(-12, 26, 26), (-9, 34, 33), (9, 34, 33), (12, 26, 26)], (0, 0, z), windows=0.9, stripe=(0.47, 0.53))
    s.collar(70)
    for a in range(4):
        s.light((math.sin(a * 1.57) * 34.6, math.cos(a * 1.57) * 33.6, 35.0), s.look["glow"], 1.5 + 0.2 * a, r=0.8)


def _turret(s):
    s.tall([(-9, 7.0), (-6, 11.0), (4, 10.0), (8, 6.5)], (0, 0, 14.0), n=(2, 2), windows=0.0, stripe=(0.55, 0.64))
    s.body.tube([(0, 0, 0), (0, 0, 10)], 6.0, s.of("second"), 20)
    s.mount((0, 8.5, 14.0), (0, 1, 0), 4.2)


def _neck(s):
    """A lift shaft in a lattice, from -NECK to 0."""
    s.body.tube([(0, -NECK, 0), (0, 0, 0)], 4.4, s.of("second"), 6 if s.style == "cut" else 20)
    q = 7.4
    for x, z in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
        s.body.tube([(x * q, -NECK, z * q), (x * q, 0, z * q)], 0.9, s.of("metal"), 8)
    for i in range(4):
        y = -NECK * (i + 0.5) / 4
        s.body.box((q * 2 + 2.4, 1.6, q * 2 + 2.4), s.of("main", "plating"), 0.4, (0, y, 0))
        for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
            s.body.tube([(a * q, y - 5, b * q), (-b * q, y + 5, a * q)], 0.45, s.of("metal"), 6)
    s.light((0, -NECK / 2, q + 1.0), (1.0, 0.75, 0.3), 1.4, r=0.6)


def _foot(s):
    """What it has hold of the rock with: the rock's face is at y 0."""
    s.body.lathe([(0, 9), (9, 9), (12, 6), (15, 0), (17, -12)], s.of("dark", "plating"),
                 8 if s.style != "grown" else 24)
    for i in range(4):
        a = math.radians(45 + 90 * i)
        o = np.array([math.sin(a), 0.0, math.cos(a)])
        s.body.tube([o * 9.0 + (0, 16, 0), o * 21.0 + (0, 4, 0), o * 25.0 + (0, -18, 0)], 1.8, s.of("metal"), 10)
        s.body.box((5.0, 6.0, 5.0), s.of("mark"), 0.8, tuple(o * 21.0 + (0, 4, 0)))
        s.light(tuple(o * 21.0 + (0, 8.0, 0)), (1.0, 0.75, 0.3), 0.0, r=0.6)


_made = {}


def make(kind, style="league", seed=0, detail=1.0):
    """A Piece; the same one each time for the same words."""
    if kind not in KINDS:
        raise ValueError(f"unknown part {kind!r}: use one of {KINDS}")
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}: use one of {list(STYLES)}")
    key = kind, style, seed, round(detail, 2)
    if key not in _made:
        s = Piece(kind, style, seed, detail)
        if kind in A.FIRST:
            q = A.PARTS[kind]
            _dock(s, q["half"], q["high"], q["long"], A.ARMS[kind])
        else:
            globals()["_" + kind](s)
        _made[key] = s
    return _made[key]


def place_of(part):
    """The matrix from a part's axes (an anchorage.Part's) to its station's."""
    m = np.eye(4)
    m[:3, :3] = np.array(part.turn, float).T
    m[:3, 3] = part.at
    return m


def deck_frame():
    return place((0.0, DECK, 0.0))


def deck(style="league", seed=0, parts=(), detail=1.0):
    """The halls of the first dock, and a room off the works' corridor for each kind of part there is."""
    inn = Interior(style, f"anchorage-{seed}", detail)
    inn.screens = True                                   # (they're deep inside: what's outside is shown)
    hall = inn.room("hall", -7, -26, 7, 26, high=7.0)
    for x in (-1, 1):                                    # from the arms
        way = inn.room("corridor", x * 7.4, -2.6, x * 27.4, 2.6, 3.2, name=f"lock {x}")
        inn.door(hall, way, 3.0, open_=True)
    for kind, x, z0, z1, wide, high in (("market", 1, -26, -3.2, 14, 4.5), ("office", 1, 3.2, 13, 9, 3.4),
                                        ("medbay", 1, 13.5, 26, 9, 3.4), ("bar", -1, -26, -3.2, 13, 4.0),
                                        ("quarters", -1, 3.2, 13, 9, 3.2), ("garden", -1, 13.5, 26, 12, 4.0)):
        r = inn.room(kind, x * 7.4, z0, x * (7.4 + wide), z1, high)
        inn.door(hall, r, 2.6 if kind in ("market", "bar") else 1.9, open_=kind in ("market", "garden"))
    top = inn.room("bridge", -7, -39, 7, -26.4, 4.5, ("n", ), "command")
    inn.door(hall, top)
    some = [k for k in ROOMS if k in parts]
    if some:
        z, out = 26.4, []
        for i in range(0, len(some), 2):
            row = [(x, ROOMS[k], k) for x, k in zip((-1, 1), some[i:i + 2])]
            deep = max(r[2] for _, r, _ in row)
            out += [(kind, x * 2.6, z + 0.3, x * (2.6 + wide), z + 0.3 + deep, k) for x, (kind, wide, _), k in row]
            z += deep + 0.8
        works = inn.room("corridor", -2.2, 26.4, 2.2, z, 3.0, name="works")
        inn.door(hall, works, 2.6, open_=True)
        for kind, x0, z0, x1, z1, k in out:
            inn.door(works, inn.room(kind, x0, z0, x1, z1, 3.4 if kind != "yard" else 5.0, name=k))
    return inn.build()


def site(kind, style="league", seed=0, stage=1, detail=0.5):
    """One that's being built, at stage 0 to 4: a Solid."""
    from . import stations
    return stations.part(make(kind, style, seed, detail), (0.06, 0.20, 0.38, 0.58, 0.82)[stage], seed, True)


def ruin(kind, style="league", seed=0, detail=0.5):
    from . import stations
    return stations.part(make(kind, style, seed, detail), 0.55, seed)


__all__ = ["DECK", "GATES", "KINDS", "NECK", "Piece", "ROOMS", "YARD", "deck", "deck_frame", "make", "place_of", "ruin",
           "site"]
