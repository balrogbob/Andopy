"""How the Prometheus looks (rules: procibattle.prometheus): her hull, and the rooms aboard her.

    build(s)                 # hulls.make("prometheus") comes here: a Ship to fill in
    rooms(ship)              # habitat.aboard's way in: an Interior, the size and in the place her rooms have in the
    hull cabin(wall, floor)       # the walls of the captain's quarters, as they've been painted
    home_rooms(), home_clear()   # the captain's quarters, for procibattle.homes: (x0, z0, x1, z1), and what stays free
    deck_place(at), PAD_AT   # a spot of hers (the ship's axes) as a (x, z) of the rooms; where her pads are, there

Two prongs with a ring held between them, where things go into the pocket and come out; behind that a house with the
bridge in the middle of it, and behind the house a deck with no roof, sunk between two walls. All of it is on one
level: her deck's at y = 0, and so are the rooms' floors. In the rooms -z is ahead, and x is the other way about.
"""
import math

import numpy as np

from .. import homes
from .. import prometheus as rules
from . import furnish
from .geo import Solid, place
from .hulls import STYLES
from .rooms import KITS, Interior, Room

LOOK = dict(STYLES["aumbrel"], n=(3.4, 3.0), straight=False, main=(0.80, 0.78, 0.73), second=(0.17, 0.19, 0.23),
            mark=(0.80, 0.36, 0.13), dark=(0.07, 0.07, 0.085), metal=(0.80, 0.55, 0.34), glow=(1.0, 0.58, 0.22),
            stuff="paint", plates=1.7, high=0.5, bits=0.35, windows=True, mix=0.08)
KIT = dict(KITS["aumbrel"], wall=("paint", (0.74, 0.68, 0.58)), trim=("metal", (0.80, 0.57, 0.34)),
           dark=("composite", (0.17, 0.12, 0.09)), floor=("composite", (0.34, 0.21, 0.13)),
           seat=("cloth", (0.13, 0.29, 0.32)), light=(1.0, 0.87, 0.70))
EMBER = ("lit", (1.0, 0.52, 0.18), 2.6)
WOOD, STONE = ("composite", (0.30, 0.17, 0.10)), ("concrete", (0.80, 0.78, 0.74))
STEEL, BLACK = ("metal", (0.55, 0.56, 0.60)), ("composite", (0.06, 0.06, 0.07))
FRONT = 110.0  # the rooms' z = 0, along the ship
DECK = (30.6, -92.0, 30.0)  # half as wide as it is, and from where to where along the ship
WALL = 7.0  # how high the walls round the deck are
GUNS = {"port": (26.0, 9.2, 60.0), "starboard": (-26.0, 9.2, 60.0)}


# ------------------------------------------------------------------------------------------------- the hull
def _loft(s, rows, cell=5.0, both=False, matrix=None, main="main", second="second", n=None, windows=0.0, ranges=None,
          bits=1.0, stripe=None):
    """A hull through (z, half width, top, bottom, middle y, middle x), in metres."""
    L = s.long
    f = s.loft([tuple(v / L for v in (*r, *(0.0, ) * (6 - len(r)))) for r in rows], matrix, both, n)
    s.clad(f, cell, ranges, both, bits, main, second, windows, stripe)
    return f


def _sheet(s, f, u0, u1, v0, v1, look, out=0.12, n=(10, 14), both=True):
    """A strip of something else on a hull, a hand's breadth clear of it: glass, mostly."""
    U, V = np.meshgrid(np.linspace(u0, u1, n[0]), np.linspace(v0, v1, n[1]), indexing="ij")
    p, w = f.at(U, V), f.normal(U, V)
    a = Solid().grid(p + w * out, look, nor=w)
    s.body.merge(a)
    if both:
        s.body.merge(a.mirrored())


def build(s):
    s.look = LOOK
    b, metal, dark = s.body, s.of("metal"), s.of("dark")
    # what's under the deck, from end to end
    _loft(s, [(-112, 26, 6, 8, -10), (-102, 34, 7.4, 13, -9), (-60, 38, 7.8, 15.5, -9), (0, 38, 7.8, 16, -9),
              (44, 35, 7.6, 14, -9), (70, 24, 5.6, 9, -7.5), (86, 6, 1.2, 2.5, -5.0)], 6.2, stripe=(0.71, 0.735))
    _loft(s, [(-94, 4, 2, 3, -24), (-60, 11, 5, 6, -24), (10, 11, 5, 5.5, -23.5), (52, 6, 3, 3.6, -21),
              (66, 1.5, 1, 1.2, -18)], 4.2, main="second", second="main")  # a keel
    # the walls either side of the deck, and the tail they run into
    _loft(s, [(-116, 2.6, 4, 4, 0.5, 34.5), (-104, 5.2, 7.5, 7, 1.0, 35.5), (-60, 4.8, 6.6, 7, 0.8, 35.6),
              (20, 4.8, 6.6, 7, 0.8, 35.6), (52, 4.0, 6.2, 6, 0.8, 34.6), (70, 1.2, 2.2, 2.4, 0.2, 32.0)], 4.6, True,
          stripe=(0.30, 0.33), windows=0.16)
    _loft(s, [(-117, 25, 5, 5, 0), (-108, 32, 9.5, 7, 1), (-97, 32, 10.5, 7, 1), (-93.2, 31, 9.6, 7, 1)], 4.6)
    # the house: rooms, and the bridge ahead of them
    house = _loft(s, [(30.4, 31, 4.2, 5, 3.6), (36, 33, 4.9, 5, 3.6), (56, 32, 4.7, 5, 3.4), (64, 24, 3.4, 4, 2.6),
                      (69.5, 12.5, 2.4, 3, 1.8)], 4.4, windows=0.2)
    _sheet(s, house, 0.880, 0.990, 0.10, 0.40, ("glass", (0.05, 0.06, 0.08), 0.06), both=False, n=(8, 26))
    for i in range(7):
        q = house.at(np.linspace(0.875, 0.995, 5), np.full(5, 0.10 + 0.05 * i)) + (0, 0.10, 0.08)
        b.tube(q, 0.20, metal, 8)
    # the prongs, all glass at the ends
    prong = _loft(s, [(56, 7.0, 4.0, 6, 0.6, 24.6), (66, 9.4, 5.0, 7, 0.8, 24.4), (92, 9.4, 5.0, 6.4, 0.8, 24.2),
                      (106, 8.4, 4.4, 5.0, 0.8, 23.6), (114, 5.6, 3.0, 3.2, 0.8, 22.6),
                      (118, 1.6, 0.9, 1.0, 0.7, 21.6)],
                  4.0, True, windows=0.22)
    _sheet(s, prong, 0.565, 0.965, -0.055, 0.105, ("glass", (0.06, 0.06, 0.07), 0.10))
    _sheet(s, prong, 0.565, 0.965, 0.395, 0.555, ("glass", (0.06, 0.06, 0.07), 0.10))
    for v in (-0.055, 0.105, 0.395, 0.555):
        q = prong.at(np.linspace(0.565, 0.965, 24), np.full(24, v))
        w = prong.normal(np.linspace(0.565, 0.965, 24), np.full(24, v))
        for x in (1, -1):
            b.tube((q + w * 0.14) * (x, 1, 1), 0.16, metal, 6)
    _ring(s)
    _deck(s)
    # what drives her: four, and two small ones under the prongs to turn her with
    s.nozzle((25.0, 0.0, -112.5), 6.6, 13.0)
    s.nozzle((9.0, -6.5, -112.5), 5.2, 11.0)
    s.nozzle((25.0, -5.6, 53.0), 1.9, 7.0)
    # fins, swept back from the walls
    s.wing((39.0, 2.0, -52.0), (62.0, 8.0, -92.0), (52.0, 17.0), 3.0, 4.2, end="light")
    s.wing((30.0, -20.0, -56.0), (46.0, -33.0, -84.0), (34.0, 13.0), 2.4, 4.0)
    # her guns: two that somebody sits in, and ten that nobody does
    s.mount(GUNS["port"], (0.0, 1.0, 0.0), 5.4, True)
    for z in (-82.0, -34.0, 14.0):
        s.mount((36.0, 7.5, z), (0.0, 1.0, 0.0), 2.7, True)
    s.mount((27.0, -20.8, 22.0), (0.35, -1.0, 0.0), 2.7, True)
    s.mount((27.0, -21.6, -44.0), (0.35, -1.0, 0.0), 2.7, True)
    for x in (19.0, 29.0):
        for e in (-1, 1):
            s.gun((e * x, -5.4 if x < 20 else -4.8, 98.0), 17.0, 0.62)
    # drones go out of slots under the walls
    for x in (-1, 1):
        for i in range(4):
            c = (x * 38.6, -9.0, -66.0 + 26.0 * i)
            b.box((1.2, 3.4, 15.0), metal, 0.3, c)
            b.box((1.5, 2.5, 13.6), dark, 0.0, c)
            b.box((1.56, 0.16, 13.2), s.shine, 0.0, (c[0], c[1] + 1.05, c[2]))
        s.airlock((x * 38.8, -5.0, 28.0), (x, 0.0, 0.0), 2.6)
        s.light((x * 20.5, 0.8, 118.4), (1.0, 0.9, 0.75))
        s.light((x * 62.0, 8.0, -98.0), (0.1, 1.0, 0.2) if x < 0 else (1.0, 0.08, 0.05), 0.8)
    s.masts([(-6.0, 8.2, 44.0), (5.0, 8.2, 40.0), (9.0, 8.2, 47.0)], 8.0)
    s.light((0.0, 19.0, 44.0), (1.0, 1.0, 1.0), 1.0)
    s.airlock((0.0, -29.6, 0.0), (0.0, -1.0, 0.0), 3.4)
    s.foot = -31.0


def _ring(s):
    """Where the pocket opens: a ring held between the prongs, and coils on it."""
    b, (x0, y0, z0) = s.body, rules.RING
    y0 += 1.0
    a = np.linspace(0, 2 * math.pi, 73)
    for r, k, look, dz in ((11.6, 0.85, s.of("second"), 0.0), (10.75, 0.22, s.shine, 0.0),
                           (11.6, 0.30, s.of("metal"), 1.25), (11.6, 0.30, s.of("metal"), -1.25)):
        b.tube(np.stack([x0 + np.sin(a) * r, y0 + np.cos(a) * r, np.full(73, z0 + dz)], -1), k, look, 12, closed=False)
    for i in range(16):
        t = math.radians(i * 22.5 + 11.25)
        m = place((x0 + math.sin(t) * 11.7, y0 + math.cos(t) * 11.7, z0), yaw=0) @ place(roll=-math.degrees(t))
        b.box((1.9, 2.3, 2.1), s.of("main" if i % 2 else "metal"), 0.25, (0, 0, 0), (0.8, 0.85), matrix=m)
        b.box((1.0, 0.10, 1.2), s.shine, 0.0, (0, 1.17, 0), matrix=m)
    for x in (-1, 1):
        for y, z in ((3.6, 0.0), (-2.4, 0.0)):
            b.tube([(x * 10.9, y0 + y, z0 + z), (x * 13.4, y0 + y * 0.7, z0 - 1.0), (x * 16.0, y0 + y * 0.6, z0 - 3.0)],
                   [0.8, 1.0, 1.5], s.of("main"), 14)
    s.lights.append(((x0, y0, z0), LOOK["glow"], 0.0))


def _marks(b, y=0.0, at=lambda x, z: (x, z)):
    """What's painted on the deck."""
    pale, glow = ("paint", (0.86, 0.84, 0.78)), ("lit", (1.0, 0.66, 0.30), 1.6)
    for i, (x, _, z) in enumerate(rules.SPOTS):
        r = 25.0 if i == 0 else 10.5
        x, z = at(x, z)
        a = np.linspace(0, 2 * math.pi, 65)
        for r0, r1, look, up in ((r - 0.5, r, pale, 0.030), (r * 0.60, r * 0.60 + 0.25, pale, 0.030),
                                 (r + 0.35, r + 0.55, glow, 0.036)):
            p = np.stack([np.stack([x + np.sin(a) * q, np.full(65, y + up), z + np.cos(a) * q], -1) for q in (r0, r1)])
            b.grid(p, look, nor=np.broadcast_to((0.0, 1.0, 0.0), p.shape))
        for t in range(4):
            c, w = math.radians(45 + 90 * t), r * 0.09
            b.boxes([(x + math.sin(c) * r * 0.80, y + 0.015, z + math.cos(c) * r * 0.80)], [(w, 0.04, r * 0.3)],
                    ("paint", LOOK["mark"]), matrix=None)


def _deck(s):
    b, (w, z0, z1) = s.body, DECK
    mid, long = (z0 + z1) / 2, z1 - z0
    b.box((2 * w + 1.0, 0.8, long), s.of("dark", "tread"), 0.05, (0, -0.42, mid))
    n = 12
    for i in range(n):  # plates, with a gap to see the dark by
        z = z0 + (i + 0.5) * long / n
        b.boxes([(x * w * 2 / 5, -0.01, z) for x in range(-2, 3)], [(w * 2 / 5 - 0.12, 0.04, long / n - 0.12)] * 5,
                ("tread", (0.30, 0.31, 0.34)), 0.01)
    _marks(b, 0.01)
    for x in (-1, 1):  # the walls' inner faces, with lamps along them
        b.quads([[(x * w, -0.4, z0)[:3], (x * w, -0.4, z1), (x * w, WALL, z1), (x * w, WALL, z0)][::x]],
                s.of("second", "plating"), 0.8)
        m = 14
        zz = z0 + (np.arange(m) + 0.5) * long / m
        b.boxes([(x * (w - 0.25), WALL / 2, z) for z in zz], [(0.7, WALL, 0.9)] * m, s.of("main"), 0.10)
        b.boxes([(x * (w - 0.66), 1.4, z) for z in zz], [(0.10, 1.6, 0.22)] * m, ("lit", (1.0, 0.80, 0.55), 2.4))
        b.box((0.5, 0.35, long), s.of("metal"), 0.08, (x * (w - 0.1), WALL + 0.1, mid))
    for z, e in ((z1, -1), (z0, 1)):
        b.quads([[(-w, -0.4, z), (w, -0.4, z), (w, WALL, z), (-w, WALL, z)][::-e]], s.of("main", "plating"), 0.8)
        b.box((2 * w, 0.4, 0.5), s.of("metal"), 0.08, (0, WALL + 0.1, z + e * 0.1))
        b.box((2 * w, 0.4, 0.12), ("hazard", (1, 1, 1)), 0.0, (0, 0.3, z + e * 0.08))


# ------------------------------------------------------------------------------------------------- the rooms
CABIN = (20.0, 27.4, 32.0, 41.0)  # the captain's


def home_rooms():
    return [CABIN]


def home_clear():
    """What's to be kept free there: in front of the door."""
    return [(20.9, 34.2, 1.2)]


def deck_place(at):
    return -at[0], FRONT - at[2]


PAD_AT = [deck_place(p) for p in rules.SPOTS]


class Halls(Interior):
    """Her rooms, better kept than most, and some that no other ship has."""

    def __init__(self, seed=0, detail=1.0):
        super().__init__("aumbrel", seed, detail)
        self.kit = KIT
        self.sky, self.ground = (tuple(0.66 * q * c for c in KIT["light"]) for q in (1.0, 0.55))

    paint = None  # how the captain's quarters are to look: {"wall", "floor"}, for cabin(); None: they're left out

    def room(self, kind, x0, z0, x1, z1, high=3.0, windows=(), name="", y=0.0):
        r = Room(kind, min(x0, x1), min(z0, z1), max(x0, x1), max(z0, z1), y, high, tuple(windows), name or kind)
        self.rooms.append(r)
        return r

    def thing(self, kind, at, yaw=0.0, colour=(0.13, 0.29, 0.32), block=None, what=None):
        """Something out of hifi.furnish, and a seat with it."""
        w, d = furnish.CATALOGUE[kind][2:4]
        self.put(furnish.make(kind, colour), (at[0], 0.0, at[1]), yaw, block or (w / 2, d / 2))
        if what is not None:
            self.spot("sit", (at[0], 0.0, at[1]), yaw, what, self.where(*at) or "")

    def terminal(self, at, yaw, room):
        """An armchair with a desk of glass that swings over it."""
        s = furnish.make("armchair", KIT["seat"][1])
        t = Solid()
        t.merge(s)
        t.tube([(0.62, 0.0, 0.05), (0.62, 0.72, 0.05), (0.60, 0.80, 0.16), (0.30, 0.86, 0.58)], 0.022, KIT["trim"], 10)
        t.box((0.58, 0.022, 0.36), BLACK, 0.008, (0.04, 0.88, 0.70), matrix=None)
        t.box((0.54, 0.004, 0.32), ("lit", (0.95, 0.52, 0.20), 0.9), 0, (0.04, 0.893, 0.70))
        t.boxes([(0.04 + 0.12 * (i - 1.5), 0.897, 0.64 + 0.06 * (i % 2)) for i in range(4)], [(0.08, 0.003, 0.03)] * 4,
                ("lit", (1.0, 0.86, 0.6), 1.8))
        self.put(t, (at[0], 0.0, at[1]), yaw, (0.45, 0.45))
        self.spot("sit", (at[0], 0.0, at[1]), yaw, "terminal", room)

    # .............................................................. ahead
    def _embers(self, r):
        """The bar in her port bow: a long counter with a fire behind it, and everybody looking out ahead."""
        cx = r.x0 + 6.25  # (clear of the door)
        # the counter, bent round whoever keeps it
        a = np.radians(np.linspace(-62, 62, 25))
        z = r.z1 - 0.2
        rows = []
        for q, y in ((4.0, 0.0), (4.0, 1.02), (4.35, 1.06), (4.35, 1.12), (3.45, 1.12), (3.45, 0.0)):
            rows.append(np.stack([cx + np.sin(a) * q, np.full(25, y), z - np.cos(a) * q * 0.80], -1))
        for (p, q), look in zip(zip(rows, rows[1:]), (WOOD, KIT["trim"], STONE, STONE, WOOD)):
            c = np.stack([p, q])
            out = np.stack([np.sin(a), np.zeros(25), -np.cos(a)], -1)
            nor = np.stack([out, out]) if look is WOOD and p is rows[0] else -np.stack([out,
                                                                                        out]) if look is WOOD else \
                np.broadcast_to((0.0, 1.0, 0.0), c.shape)
            self.solid.grid(c, look, nor=nor)
        self.solid.tube(rows[0] * (1, 0, 1) + (0, 0.16, 0) + np.stack([np.sin(a), a * 0, -np.cos(a)], -1) * 0.14, 0.03,
                        KIT["trim"], 8)
        self.solid.tube(rows[0] * (1, 0, 1) + (0, 0.94, 0) + np.stack([np.sin(a), a * 0, -np.cos(a)], -1) * 0.03, 0.02,
                        EMBER, 6)
        for i in range(-3, 4):  # (feet keep off it)
            t = math.radians(i * 19)
            x, y = cx + math.sin(t) * 3.9, z - math.cos(t) * 3.12
            self.blocks.append((x - 0.75, y - 0.45, x + 0.75, y + 0.45))
        for i in range(8):
            t = math.radians(-56 + 16 * i)
            p = (cx + math.sin(t) * 5.0, 0.0, z - math.cos(t) * 4.05)
            s = Solid().lathe([(0.21, 0), (0.21, 0.03), (0.03, 0.06), (0.03, 0.70), (0.20, 0.73), (0.21, 0.81),
                               (0.17, 0.84),
                               (0, 0.84)], ("cloth", (0.45, 0.16, 0.08)), 24)
            self.put(s, p, loose="stool")
            if i % 2:
                self.spot("sit", p, math.degrees(t) * -1 + 0.0, "", r.name)
        self.spot("counter", (cx, 0.0, z - 1.3), 180.0, "bar", r.name)
        # behind it: bottles with a light under them, either side of a door's width
        for x in (-1, 1):
            c = cx + x * 3.6
            for y in (1.25, 1.75, 2.25, 2.75):
                self.solid.box((4.0, 0.05, 0.30), WOOD, 0.01, (c, y, r.z1 - 0.28))
                self.solid.box((3.9, 0.012, 0.05), EMBER, 0.0, (c, y + 0.03, r.z1 - 0.15))
                for i in range(17):
                    h, q = 0.20 + 0.12 * float(self.rng.random()), 0.035 + 0.015 * float(self.rng.random())
                    hue = [(0.55, 0.22, 0.05), (0.10, 0.30, 0.16), (0.65, 0.55, 0.30), (0.12, 0.22, 0.42),
                           (0.5, 0.06, 0.08)][int(self.rng.integers(5))]
                    one = Solid().lathe([(0, 0), (q, 0), (q, h * 0.6), (q * 0.35, h * 0.78), (q * 0.35, h), (0, h)],
                                        ("glass", hue, 0.25), 10)
                    self.solid.lay("bottle", one, place((c - 1.84 + 0.23 * i, y + 0.026, r.z1 - 0.30)))
        cx, _ = r.middle
        # tables down to the glass, in pairs, with a flame on each
        for j, z in enumerate((5.2, 9.4, 13.6)):
            for i, x in enumerate((cx - 4.9, cx, cx + 4.9)):
                self.solid.lathe([(0.32, 0), (0.30, 0.04), (0.05, 0.08), (0.05, 0.44), (0.52, 0.47), (0.52, 0.52),
                                  (0, 0.52)],
                                 STONE, 32, place((x, 0, z)))
                self.solid.lathe([(0.07, 0.52), (0.09, 0.62), (0.075, 0.66)], ("glass", (0.6, 0.3, 0.1), 0.6), 14,
                                 place((x, 0, z)))
                self.solid.ball(0.035, EMBER, (x, 0.60, z), 8, 10, (1, 1.7, 1))
                self.blocks.append((x - 0.45, z - 0.45, x + 0.45, z + 0.45))
                for e in (-1, 1):
                    at, yaw = (x + e * 1.15, z + 0.35), 180.0 + e * 24.0
                    if (i + j + e) % 4 == 0:
                        self.terminal(at, yaw, r.name)
                    else:
                        self.thing("armchair", at, yaw, ((0.45, 0.16, 0.08), KIT["seat"][1])[(i + j) % 2], None, "")
        for x in (r.x0 + 0.8, r.x1 - 0.8):
            self.thing("planter", (x, 17.6), 90.0, (0.17, 0.12, 0.09))
            self.thing("fern", (x, 3.2), 0.0, (0.17, 0.12, 0.09))
        self.solid.box((5.0, 0.02, 14.5), ("cloth", (0.32, 0.09, 0.07)), 0.0, (cx, 0.012, 9.6))

    def _view(self, r):
        """The observation room: the same glass, and nothing said."""
        self._lookout(r)
        cx, cz = r.middle
        for i, x in enumerate((cx - 4.4, cx - 1.5, cx + 1.5, cx + 4.4)):
            if i in (1, 2):
                self.thing("recliner", (x, 5.0), 180.0, KIT["seat"][1], None, "")
            else:
                self.terminal((x, 5.0), 180.0, r.name)
        self.thing("statue", (r.x0 + 0.9, 22.0), 90.0, (0.80, 0.57, 0.34))
        self.thing("model ship", (r.x1 - 0.8, 22.0), -90.0, (0.17, 0.12, 0.09))

    def _baths(self, r):
        """Stalls, basins, and a pool with steam on it."""
        cx, cz = r.middle
        for i in range(4):
            z = r.z0 + 1.0 + 1.25 * i
            self.thing("shower", (r.x0 + 0.62, z), 90.0, (0.80, 0.78, 0.74))
            self.solid.box((1.25, 2.1, 0.05), STONE, 0.01, (r.x0 + 0.62, 1.05, z + 0.62))
        for i in range(3):
            self.thing("basin", (cx + 0.6 + 1.5 * i, r.z0 + 0.34), 0.0, (0.80, 0.78, 0.74))
        x, z = r.x0 + 4.2, r.z1 - 3.4
        s = Solid()
        s.box((6.4, 0.55, 4.6), STONE, 0.06, (0, 0.275, 0))
        s.box((5.6, 0.02, 3.8), BLACK, 0.0, (0, 0.552, 0))
        s.box((5.5, 0.012, 3.7), ("glass", (0.10, 0.36, 0.40), 0.25), 0.0, (0, 0.572, 0))
        s.box((6.5, 0.03, 0.05), EMBER, 0.0, (0, 0.05, -2.33))
        s.box((1.6, 0.24, 0.5), STONE, 0.03, (0, 0.12, -2.6))
        self.put(s, (x, 0, z), 0, (3.2, 2.3))
        self.solid.box((2.6, 0.02, 1.2), ("cloth", (0.75, 0.70, 0.60)), 0.0, (cx + 3.0, 0.012, cz - 1.4))
        for i, z in enumerate((r.z1 - 1.0, r.z1 - 2.4, r.z1 - 3.8)):  # and doors that shut
            if self._clear(r.x1 - 0.8, z, 0.6):
                self.solid.box((1.5, 2.2, 0.06), WOOD, 0.01, (r.x1 - 0.76, 1.1, z - 0.66))
                self.solid.box((0.06, 2.0, 1.2), WOOD, 0.01, (r.x1 - 1.52, 1.12, z))
                self.solid.ball(0.03, KIT["trim"], (r.x1 - 1.57, 1.05, z + 0.4), 8, 10)
                self.blocks.append((r.x1 - 1.55, z - 0.68, r.x1, z + 0.6))

    def _gunroom(self, r):
        """Under one of her two big turrets: a seat that goes up into it."""
        cx, cz = r.middle
        port = r.name.startswith("port")
        s = Solid()
        s.lathe([(2.6, 0), (2.6, 0.10), (2.3, 0.22), (0, 0.22)], KIT["dark"], 48)
        s.lathe([(2.45, 0.225), (2.30, 0.235)], EMBER, 48)
        for i in range(4):
            t = math.radians(45 + 90 * i)
            x, z = math.sin(t) * 2.25, math.cos(t) * 2.25
            s.tube([(x, 0.2, z), (x, r.high, z)], 0.09, KIT["trim"], 14)
        s.lathe([(2.7, r.high - 0.05), (2.7, r.high - 0.5), (2.0, r.high - 0.7), (1.9, r.high - 0.05)], KIT["dark"], 48)
        self.put(s, (cx, 0, cz))
        self.put(self._chair(1.3), (cx, 0.22, cz), 180, (0.4, 0.4))
        c = Solid()
        for x in (-1, 1):
            c.tube([(x * 0.62, 0.0, 0.1), (x * 0.62, 0.85, 0.35), (x * 0.40, 1.02, 0.70)], 0.05, STEEL, 12)
            c.tube([(x * 0.40, 0.92, 0.70), (x * 0.40, 1.14, 0.72)], 0.028, BLACK, 10)
        c.box((0.62, 0.36, 0.05), BLACK, 0.02, (0, 1.12, 0.92), matrix=None)
        c.box((0.56, 0.30, 0.01), ("lit", (1.0, 0.45, 0.14), 1.0), 0, (0, 1.12, 0.892))
        self.put(c, (cx, 0.22, cz), 180)
        self.spot("console", (cx, 0.22, cz), 180.0, "gun port" if port else "gun starboard", r.name)
        # what it fires, along the inner wall: shells in a rack, or cells
        x = r.x1 - 0.55 if port else r.x0 + 0.55
        for i in range(7):
            z = r.z0 + 1.1 + 0.62 * i
            if not self._clear(x, z, 0.5):
                continue
            q = Solid()
            q.box((0.80, 0.10, 0.52), STEEL, 0.02, (0, 0.05, 0))
            for y in (0.30, 0.75, 1.20, 1.65):
                q.lathe([(0, -0.36), (0.17, -0.36), (0.17, 0.18), (0.10, 0.34), (0, 0.38)],
                        ("metal", (0.72, 0.46, 0.22)) if not port else ("paint", (0.20, 0.24, 0.28)), 18,
                        place((0, y, 0), roll=90))
                if port:
                    q.lathe([(0.175, -0.05), (0.18, 0.0), (0.175, 0.05)], EMBER, 18, place((0, y, 0), roll=90))
            q.boxes([(e * 0.34, 1.0, 0.27) for e in (-1, 1)], [(0.05, 2.0, 0.05)] * 2, KIT["dark"], 0.01)
            self.put(q, (x, 0, z), 0, (0.42, 0.28))

    def _bridge(self, r):
        super()._bridge(r)
        cx, _ = r.middle
        for x in (r.x0 + 1.3, r.x1 - 1.3):
            self.terminal((x, r.z1 - 1.6), 180.0, r.name)
        self.solid.box((2.2, 0.02, r.size[1] - 2.0), ("cloth", (0.32, 0.09, 0.07)), 0.0, (cx, 0.012, r.z0 + 7.6))

    # .............................................................. amidships
    def _foyer(self, r):
        """The way in from the deck: a globe of embers, over a well of light."""
        cx, cz = r.middle
        s = Solid()
        s.lathe([(1.7, 0), (1.7, 0.42), (1.5, 0.50), (1.38, 0.50), (1.34, 0.30), (0, 0.30)], STONE, 48)
        s.disc(1.34, ("glass", (0.30, 0.12, 0.04), 0.6), (0, 0.36, 0), sides=40)
        for i in range(140):
            y = 1 - 2 * (i + 0.5) / 140
            t, q = i * 2.39996, math.sqrt(max(0.0, 1 - y * y))
            s.ball(0.022 + 0.018 * (i % 3), EMBER if i % 4 else ("lit", (1.0, 0.86, 0.6), 3.0),
                   (math.sin(t) * q * 0.85, 1.95 + y * 0.85, math.cos(t) * q * 0.85), 5, 7)
        s.tube([(0, 0.3, 0), (0, 1.0, 0)], [0.10, 0.02], KIT["trim"], 14)
        s.tube([(0, 2.9, 0), (0, r.high, 0)], [0.02, 0.10], KIT["trim"], 14)
        self.put(s, (cx, 0, cz), 0, (1.7, 1.7))
        self.lamps.append(((cx, 1.9, cz), (3.4, 1.7, 0.6), 9.0))
        for x in (-1, 1):
            self.thing("sofa", (cx + x * (r.size[0] / 2 - 0.75), cz + 5.6), -90.0 * x, (0.45, 0.16, 0.08), None, "")
            self.thing("tree", (cx + x * (r.size[0] / 2 - 0.9), r.z0 + 1.1), 0.0, (0.17, 0.12, 0.09))
            self.thing("statue", (cx + x * (r.size[0] / 2 - 0.8), r.z1 - 1.1), -90.0 * x, (0.80, 0.57, 0.34))

    def _fitters(self, r):
        """Where small ships are put right: a cradle, a hoist, and one of them in pieces."""
        from . import hulls
        cx, cz = r.middle
        b = self.solid
        b.box((9.0, 0.16, 15.0), ("tread", (0.36, 0.36, 0.39)), 0.05, (cx - 2.0, 0.08, cz))
        b.box((9.3, 0.10, 15.3), ("hazard", (1, 1, 1)), 0.0, (cx - 2.0, 0.045, cz))
        ship = hulls.make("interceptor", "aumbrel", 7, 0.5)
        low = float(ship.body.bounds()[0][1])
        b.merge(ship.body, place((cx - 2.0, 1.1 - low, cz)))
        for z in (-3.6, 0.0, 3.6):
            for x in (-1, 1):
                b.tube([(cx - 2.0 + x * 1.7, 0.16, cz + z), (cx - 2.0 + x * 0.8, 1.25, cz + z)], 0.09, STEEL, 12)
        self.blocks.append((cx - 5.4, cz - 6.6, cx + 1.4, cz + 6.6))
        for z in (r.z0 + 3.0, r.z1 - 3.0):  # rails overhead, and what runs along them
            b.box((r.size[0] - 0.6, 0.34, 0.26), ("paint", LOOK["mark"]), 0.03, (cx, r.high - 0.6, z))
        b.box((0.4, 0.30, r.size[1] - 5.6), ("paint", LOOK["mark"]), 0.03, (cx + 1.0, r.high - 0.95, cz))
        b.box((0.9, 0.6, 1.0), KIT["dark"], 0.06, (cx + 1.0, r.high - 1.35, cz + 3.0))
        b.tube([(cx + 1.0, r.high - 1.6, cz + 3.0), (cx + 1.0, 2.6, cz + 3.0)], 0.025, STEEL, 8)
        b.tube([(cx + 1.0, 2.6, cz + 3.0), (cx + 1.15, 2.4, cz + 3.0), (cx + 1.0, 2.25, cz + 3.0)], 0.05, STEEL, 8)
        x = r.x0 + 0.9
        for i, z in enumerate((r.z0 + 3.4, r.z0 + 7.0, r.z0 + 10.6)):  # benches down the outer wall
            self.put(self._console(2.6, 2), (x, 0, z), 90, (1.3, 0.45))
            if i == 1:
                self.spot("console", (x + 1.0, 0, z), -90.0, "crafting", r.name)
            else:
                self.spot("stand", (x + 1.0, 0, z), -90.0, "", r.name)
        for i in range(4):
            z = r.z0 + 2.4 + 1.5 * i
            if self._clear(r.x1 - 0.9, z, 0.8):
                self.put(self._crate((1.2, 0.9 + 0.3 * (i % 2), 1.1)), (r.x1 - 0.9, 0, z), 90, (0.6, 0.6))

    def _charging(self, r):
        """Alcoves for those who run on something else, each with its light, and whoever's in them."""
        cx, cz = r.middle
        n = 5
        for side, x, yaw in (("w", r.x0, 90.0), ("e", r.x1, -90.0)):
            for i in range(n):
                z = r.z0 + 2.2 + i * (r.size[1] - 4.4) / (n - 1)
                if not self._clear(x + (0.7 if side == "w" else -0.7), z, 0.8):
                    continue
                s = Solid()
                s.box((1.7, 0.16, 1.1), KIT["dark"], 0.04, (0, 0.08, 0.55))
                s.lathe([(0.48, 0.165), (0.40, 0.175)], EMBER, 28, place((0, 0, 0.62)))
                for e in (-1, 1):
                    s.box((0.18, 2.5, 0.95), KIT["trim"], 0.05, (e * 0.80, 1.25, 0.48))
                    s.box((0.03, 1.9, 0.05), EMBER, 0.0, (e * 0.70, 1.25, 0.90))
                s.box((1.78, 0.22, 1.0), KIT["trim"], 0.05, (0, 2.58, 0.50))
                s.box((1.4, 2.3, 0.05), ("grille", (0.30, 0.30, 0.32)), 0.0, (0, 1.3, 0.05))
                for y in (1.0, 1.35, 1.7):
                    s.tube([(-0.55, y, 0.08), (-0.2, y - 0.12, 0.20), (0.2, y - 0.12, 0.20), (0.55, y, 0.08)], 0.03,
                           BLACK, 8)
                self.put(s, (x, 0, z), yaw, (0.9, 0.9))
                if i % 2 == 0:
                    q = place((x, 0, z), yaw=yaw) @ np.array([0.0, 0.17, 0.62, 1.0])
                    self.spot("stand", tuple(q[:3]), yaw, "charge", r.name)
        s = Solid()
        s.lathe([(0.7, 0), (0.62, 0.12), (0.42, 0.2), (0.42, r.high - 0.3), (0.62, r.high - 0.15), (0.7, r.high)],
                KIT["dark"], 36)
        for i in range(9):
            y = 0.45 + 0.30 * i
            s.lathe([(0.425, y), (0.47, y + 0.03), (0.47, y + 0.10), (0.425, y + 0.13)],
                    EMBER if i % 2 else KIT["trim"],
                    36)
        self.put(s, (cx, 0, cz), 0, (0.6, 0.6))
        self.lamps.append(((cx, 1.6, cz), (2.6, 1.2, 0.4), 7.0))

    # .............................................................. the deck
    def _quarters_shell(self, r):
        """The captain's: walls in the way, but not to be seen (see cabin); or as whoever lives there likes."""
        kit, solid = self.kit, self.solid
        if self.paint is None:
            self.solid = Solid()
        else:
            wall = list(homes.WALLS.values())[self.paint["wall"] % len(homes.WALLS)]
            name, floor = list(homes.FLOORS.items())[self.paint["floor"] % len(homes.FLOORS)]
            stuff = "cloth" if "carpet" in name else "concrete" if "one" in name else "composite"
            self.kit = dict(kit, wall=("paint", wall), floor=(stuff, floor))
        try:
            super()._shell(r)
        finally:
            self.kit, self.solid = kit, solid

    def _shell(self, r):
        if r.kind == "home":
            return self._quarters_shell(r)
        if r.kind != "flightdeck":
            return super()._shell(r)
        b = self.solid
        w, d = r.size
        cx, cz = r.middle
        b.quads([[(r.x0, -0.03, r.z1), (r.x1, -0.03, r.z1), (r.x1, -0.03, r.z0), (r.x0, -0.03, r.z0)]],
                ("tread", (0.10, 0.10, 0.12)), 0.9)
        n, m = 15, 30
        at = [(r.x0 + (i + 0.5) * w / n, -0.02, r.z0 + (j + 0.5) * d / m) for i in range(n) for j in range(m)]
        b.boxes(at, [(w / n - 0.05, 0.04, d / m - 0.05)] * len(at), ("tread", (0.30, 0.31, 0.34)), 0.01)
        _marks(b, 0.004, lambda x, z: deck_place((x, 0, z)))
        for side in "nsew":
            self._wall(r, side, False)
        for x, e in ((r.x0, 1), (r.x1, -1)):
            for j in range(14):
                z = r.z0 + (j + 0.5) * d / 14
                b.box((0.7, r.high, 0.9), ("paint", LOOK["main"]), 0.10, (x + e * 0.25, r.high / 2, z))
                b.box((0.10, 1.6, 0.22), ("lit", (1.0, 0.80, 0.55), 2.4), 0.0, (x + e * 0.66, 1.4, z))
                if j % 2 == 0:
                    self.lamps.append(((x + e * 1.6, 2.4, z), (5.0, 4.0, 2.8), 26.0))
            b.box((0.5, 0.35, d), KIT["trim"], 0.08, (x + e * 0.1, r.high + 0.1, cz))
            b.box((0.12, 0.08, d), ("lit", (0.45, 0.75, 1.0), 1.4), 0.0, (x + e * 0.38, r.high + 0.12, cz))
        for z, e in ((r.z0, 1), (r.z1, -1)):
            b.box((w, 0.4, 0.5), KIT["trim"], 0.08, (cx, r.high + 0.1, z + e * 0.1))
        for j in range(5):  # trolleys and drums, out of the way
            for x, e in ((r.x0 + 2.0, 1), (r.x1 - 2.0, -1)):
                z = r.z0 + 6.0 + 23.0 * j + 3.0 * e
                q = Solid()
                q.box((1.3, 0.14, 2.4), ("paint", LOOK["mark"]), 0.04, (0, 0.42, 0))
                q.merge(self._crate((1.0, 0.8, 0.9)), place((0, 0.49, -0.6)))
                for a in (-0.5, 0.5):
                    q.lathe([(0, 0), (0.25, 0), (0.25, 0.9), (0, 0.9)], STEEL if j % 2 else ("paint", (0.2, 0.3, 0.34)),
                            20, place((a * 0.6, 0.49, 0.7)))
                    for c in (-0.9, 0.9):
                        q.lathe([(0, -0.06), (0.19, -0.06), (0.19, 0.06), (0, 0.06)], ("rubber", (0.06, 0.06, 0.06)),
                                16,
                                place((a, 0.19, c), roll=90))
                self.put(q, (x, 0, z), 0, (0.7, 1.25))
        self.spot("stand", (cx - 6.0, 0.0, r.z0 + 7.0), 200.0, "", r.name)
        self.spot("stand", (cx + 13.0, 0.0, r.z0 + 44.0), 40.0, "", r.name)


def cabin(wall=0, floor=0, detail=0.2):
    """The walls, floor and ceiling of the captain's quarters, in the place they have among rooms(): a Halls with
    nothing else in it. wall, floor: which of homes.WALLS and homes.FLOORS."""
    n = _laid("cabin", detail)
    n.paint = {"wall": wall, "floor": floor}
    n._shell(next(r for r in n.rooms if r.kind == "home"))
    return n


def rooms(ship):
    """The rooms aboard her, but for how the captain's look: that's cabin()'s."""
    n = _laid(f"aboard-{ship.kind}-{ship.seed}", ship.detail)
    n.build()
    n.way_out = (7.0, 84.0)
    n.frame = place((0, 0, FRONT), yaw=180)
    helm = next(q for q in n.spots if q.what == "helm").at
    n.eye = tuple(float(v) for v in (n.frame @ (helm[0], helm[1] + 1.42, helm[2], 1.0))[:3])
    return n


def _laid(seed, detail):
    """Which rooms there are, and the doors between them."""
    n = Halls(seed, detail)
    bar = n.room("embers", -32, 2, -16, 27, 4.4, "nwe", "ember bar")
    view = n.room("view", 16, 2, 32, 27, 4.4, "nwe", "observation room")
    ways = {}
    for e in (-1, 1):
        ways[e] = n.room("corridor", e * 16, 27.4, e * 19.6, 55.6, 3.2, name="passage")
    baths = n.room("baths", -32, 27.4, -20, 41, 3.2, name="baths")
    port = n.room("gunroom", -32, 41.4, -20, 55.6, 4.2, name="port gun")
    home = n.room("home", *CABIN, 3.4, "e", "home")
    star = n.room("gunroom", 20, 41.4, 32, 55.6, 4.2, name="starboard gun")
    bridge = n.room("bridge", -12, 42, 12, 55.6, 4.6, "n", "bridge")
    across = n.room("corridor", -32, 56, 32, 59.6, 3.2, name="gallery")
    foyer = n.room("foyer", -7, 60, 7, 79.6, 5.2, name="foyer")
    shop = n.room("fitters", -32, 60, -7.4, 79.6, 6.4, name="fighter shop")
    charge = n.room("charging", 7.4, 60, 19, 79.6, 3.6, name="charging room")
    crew = n.room("quarters", 19.4, 60, 32, 79.6, 3.2, name="crew quarters")
    deck = n.room("flightdeck", -DECK[0], 80, DECK[0], FRONT - DECK[1], WALL, name="flight deck")
    engine = n.room("engine", -16, FRONT - DECK[1] + 0.4, 16, 219, 6.0, name="engine room")
    n.door(bar, ways[-1], 2.6, 2.6)
    n.door(view, ways[1], 2.6, 2.6)
    n.door(baths, ways[-1], 1.4)
    n.door(port, ways[-1], 1.6)
    n.door(home, ways[1], 1.6, at=34.2)
    n.door(star, ways[1], 1.6)
    for w in ways.values():
        n.door(w, across, 2.6, 2.6, open_=True)
    n.door(bridge, across, 2.6, 2.8)
    n.door(across, foyer, 4.0, 2.9, open_=True)
    n.door(across, shop, 2.4, at=-20.0)
    n.door(across, charge, 1.8)
    n.door(across, crew, 1.8)
    n.door(foyer, deck, 5.0, 3.6)
    n.door(shop, deck, 13.0, 5.6, at=-21.6)
    n.door(deck, engine, 3.6, 3.2)
    return n


__all__ = ["CABIN", "DECK", "FRONT", "GUNS", "PAD_AT", "Halls", "build", "cabin", "deck_place", "home_clear",
           "home_rooms", "rooms"]
