"""Genome Corp's station in high detail, for procibattle.arcology: its core, the modules that go onto it, and the decks
one walks about on.

    core = arcology.core(seed=1, detail=1.0)            # a stations.Station (stations.make("genome", ...) gives it too)
    m = arcology.module("factory", look=2)              # a Piece: .body, .lights, .turrets; its door's cell at 0,
    arcology.place_of(module)                           #   going off along -z. Where it goes, the core's axes
    arcology.joints(rows)                               # [("neck" or "cap", kind, matrix)]: what goes between them
    arcology.joint("neck", 5.0)                         # the Piece for one
    inn = arcology.deck(seed, 1.0, level=0, rows=p.has["modules"], home=p.has["home"])  # a rooms.Interior, built
    arcology.deck_frame(level)                          # the matrix from its axes to the core's
    arcology.HOME, arcology.home_clear()                # the apartment's rooms, on deck 0, for procibattle.homes

Every deck's Interior has the same x and z, so going up a deck changes nothing but the floor."""
import math

import numpy as np

from .. import arcology as rules
from ..noise import rng_for
from . import genomes, stations
from .geo import Loft, Solid, place
from .hulls import STYLES
from .rooms import Interior

CELL, DROP = rules.CELL, rules.DROP
FLOOR = -22.0  # the hangar's, and so everybody's
LOW = -10.0  # the same, from the middle of a cell
# modules one can walk in: what sort of room, half as wide as it is, how high, windows
ROOM = {"walkway": ("corridor", 5.0, 3.6, True), "concourse": ("hall", 17.0, 8.0, True),
        "turbolift": ("lift", 5.0, 3.8, 0),
        "mall": ("mall", 17.0, 6.0, True), "hab": ("corridor", 17.0, 3.6, 0), "garden": ("park", 17.0, 10.0, True),
        "lounge": ("bar", 11.0, 4.6, True), "clinic": ("medbay", 11.0, 3.6, True),
        "gallery": ("lookout", 11.0, 5.2, True),
        "stores": ("cargo", 17.0, 8.0, 0), "barracks": ("muster", 11.0, 4.0, 0)}
WAY = 2.0  # half as wide as the ways between
END = 152.05  # where the hangar opens
HOME = ((3.8, -34.0, 19.8, -17.0), (20.2, -34.0, 28.6, -23.6), (20.2, -23.2, 28.6, -17.0))  # (the core's axes, x and z)


def _wide(half):
    """How far out the shell of a square room reaches."""
    return half * 1.125 + 0.3


def _paint(s):
    genomes.paint(s)
    s.look = dict(s.look, mix=0.012, windows=True)  # (hardly a plate that isn't dark: the bones stand out against it)


class Piece(stations.Station):
    """A module, or a joint: a Station's ways of building, without the station."""

    def __init__(self, kind, seed, detail, long=40.0):
        self.kind, self.style, self.seed, self.detail = kind, "aumbrel", seed, detail
        self.long, self.bay, self.cell = long, (1.0, 1.0, 1.0), 2.2
        self.look = STYLES["aumbrel"]
        self.body, self.parts = Solid(), {}
        self.engines, self.guns, self.turrets, self.docks, self.bays, self.lights = [], [], [], [], [], []
        self.lofts, self.eye, self.foot, self.wheels = [], (0.0, 0.0, 0.0), 0.0, []
        self.rng = rng_for("hifi-arcology", kind, seed)
        self.macro = 1.2
        self._inside = None
        _paint(self)

    def cut(self, boxes, keep=(0, 0)):
        self.body.parts = stations.cut_out(self.body.parts, boxes, keep)

    def strip(self, path, r=0.16, glow=True):
        """A line of light, or a tendon."""
        self.body.tube(path, r, self.shine if glow else genomes.FIBRE, 8)

    def ribs(self, z0, z1, n, w, top, low, r=0.5, x=0.0, y=0.0, open_=0.0):
        """Ribs round something that lies along z: bone, open_ degrees of each left out below."""
        for i in range(n):
            z = z0 + (z1 - z0) * i / max(1, n - 1)
            a = np.radians(np.linspace(-180 + open_, 180 - open_, 25 if self.detail > 0.4 else 13,
                                       endpoint=bool(open_)))
            c = np.cos(a)
            p = np.stack([x + np.sin(a) * w, y + np.where(c > 0, c * top, c * low), np.full(len(a), z)], -1)
            t = r * (0.55 + 0.45 * np.cos(a / 2)) if open_ else r * 0.8
            self.body.tube(p, t, self.of("second", "composite"), 8, closed=not open_)

    def pod(self, half, high, top="dome", windows=0.0, glass=False):
        """The shell round a square room: its floor at LOW, with a hole in the middle of each side."""
        R, y1 = _wide(half), LOW + high + 0.7
        rows = [(LOW - 5.0, R * 0.30), (LOW - 4.2, R * 0.72), (LOW - 1.6, R * 0.97), (LOW - 0.6, R)]
        sill, lintel = LOW + high * 0.20, LOW + high * 0.86
        if glass:  # nothing but glass and posts all the way round
            self.tall(rows + [(sill, R)], n=(6, 6), windows=0)
            rows = [(lintel, R)]
            u = np.linspace(-1, 1, 33) * R * 0.86
            for yaw in range(0, 360, 90):
                P = np.stack([np.stack([u, np.full(33, y), np.full(33, R * 0.985)], -1) for y in np.linspace(sill,
                                                                                                             lintel,
                                                                                                             5)])
                g = Solid()
                g.grid(P[::-1], ("glass", (0.10, 0.09, 0.13), 0.05))
                for x in (-0.84, -0.56, -0.29, 0.29, 0.56, 0.84):
                    g.box((0.5, lintel - sill + 0.6, 0.7), self.of("second", "composite"), 0.12,
                          (x * R, (sill + lintel) / 2,
                                                                                                R * 0.985))
                self.body.merge(g, place(yaw=yaw))
        rows += [(y1 - 0.8, R), (y1 + 0.3, R * 0.95)]
        rows += [(y1 + 1.6, R * 0.80), (y1 + 2.4, R * 0.45)] if top == "dome" else \
            [(y1 + 0.7, R * 0.90)] if top == "open" else [(y1 + 1.2, R * 0.90), (y1 + 2.4, R * 0.84)]
        self.tall(rows, n=(6, 6), windows=windows, stripe=None)
        w = WAY + 0.2
        for x, z in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            lo = (min(-w * abs(z), x * 21, x * (half - 1)), LOW - 0.3, min(-w * abs(x), z * 21, z * (half - 1)))
            hi = (max(w * abs(z), x * 21, x * (half - 1)), LOW + 3.1, max(w * abs(x), z * 21, z * (half - 1)))
            self.cut([(lo, hi)])
        self.cut([((-half - .3, LOW - 0.1, -half - .3), (half + .3, LOW + high + 0.2, half + .3))])
        for x in (-1, 1):  # bone at the corners, and light under the eaves
            for z in (-1, 1):
                q = max(R * 0.90, half + 0.75)
                p = [(x * R * 0.42, LOW - 4.4, z * R * 0.42), (x * q * 0.93, LOW - 2.2, z * q * 0.93),
                     (x * q, LOW + high * 0.5, z * q), (x * q, y1 + 0.3, z * q), (x * q * 0.90, y1 + 1.2, z * q * 0.90),
                     (x * q * 0.6, y1 + 2.4, z * q * 0.6)]
                self.body.tube(p, [0.35, 0.55, 0.6, 0.55, 0.5, 0.2], self.of("second", "composite"), 10)
        a = np.linspace(0, 2 * math.pi, 65)
        c, s = np.cos(a), np.sin(a)
        e = 2 / 6
        ring = np.stack([np.sign(c) * np.abs(c)**e, np.zeros(65), np.sign(s) * np.abs(s)**e], -1)
        self.strip(ring * (R * 1.005) + (0, y1 - 0.4, 0), 0.10)
        self.light((0, LOW - 5.2, 0), self.look["glow"], 1.7, r=0.4)
        return R, y1


# --------------------------------------------------------------------------- what goes between
def _rect(w, h, n=65):
    """An oblong's edge, as many corners as an oval's (looking along z)."""
    a = np.linspace(0, 2 * math.pi, n)
    p = np.stack([np.sin(a), np.cos(a), 0 * a], -1)
    return p / np.maximum(np.abs(p[:, :1]) / w, np.abs(p[:, 1:2]) / h), p


def _collar(s, z, way=1.0):
    """A ring round a doorway, on a wall at z that faces +z."""
    inner, p = _rect(WAY + 0.15, 1.6)
    mid = np.array([0.0, LOW + 1.45, 0.0])
    outer = p * (5.4, 4.6, 0)
    lines = [outer * 0.96 + (0, 0, z - 0.62), outer + (0, 0, z - 0.3), outer * 0.97 + (0, 0, z + 0.2),
             outer * 0.80 + (0, 0, z + 0.45), inner * 1.12 + (0, 0, z + 0.35), inner + (0, 0, z + 0.1),
             inner + (0, 0, z - 0.62)]
    s.body.grid(np.stack(lines)[::-1] + mid, s.of("main", "composite"))
    s.body.tube(outer * 0.88 + mid + (0, 0, z + 0.42), 0.09, s.shine, 6)


def joint(what, long=0.0, seed=0, detail=1.0):
    """neck: a way `long` metres long, from its near end at z 0 along +z; cap: what shuts a doorway nobody uses. The
    floor's at LOW."""
    s = Piece(what, seed, detail, max(8.0, long))
    _collar(s, 0.0)
    y = LOW + 1.45
    if what == "cap":
        s.body.box((2 * WAY + 0.4, 3.3, 0.3), s.of("main", "composite"), 0.05, (0, y, -0.5))
        s.body.lathe([(1.15, 0), (1.15, 0.28), (0.9, 0.34), (0.82, 0.14), (0, 0.14)], s.of("second", "composite"), 32,
                     place((0, y, -0.4), pitch=90))
        s.body.disc(0.8, ("windows", s.look["second"], 0.5), (0, y, -0.24), (0, 0, 1), 28)
        for x in (-1, 1):
            s.body.box((0.12, 2.4, 0.06), s.shine, 0.02, (x * 1.7, y, -0.33))
        return s
    s.cell = 1.6
    f = Loft([(z, w, h, h * 1.12, y, 3.2, 3.2, 0.0) for z, w, h in
              ((0.0, 3.5, 2.7), (min(1.5, long * .2), 3.1, 2.45), (long - 0.05, 3.1, 2.45), (long, 3.1, 2.45))], False)
    s.lofts.append(f)
    s.clad(f, s.cell, [(0, 1, 0, 0.185), (0, 1, 0.295, 0.705), (0, 1, 0.815, 1)], False, 0.6)
    s.cut([((-WAY - .3, LOW - .15, -1.0), (WAY + .3, LOW + 3.3, long + 1.0))])
    n = max(2, int(long / 2.6))
    s.ribs(1.0, long - 0.4, n, 3.45, 2.8, 3.1, 0.20, y=y)
    for x in (-1, 1):  # windows all the way along, and tendons under
        q = np.array([[(x * 3.06, y + v, z) for z in (0.0, long)] for v in (-1.4, 1.4)])
        s.body.grid(q if x > 0 else q[::-1], ("glass", (0.10, 0.09, 0.13), 0.05))
        s.strip([(x * 1.5, y - 3.0, 0.4), (x * 1.9, y - 3.4, long / 2), (x * 1.5, y - 3.0, long)], 0.30, False)
    return s


def joints(rows):
    """[(what, long, matrix)] of what goes between a station's modules, those that are finished."""
    some = [m for m in (rules.Module(*r) for r in rows) if m.done]
    at = {m.at: m for m in some if m.walk}
    doors = {(rules._door_onto(None, m), m.turn) for m in some if not m.walk}
    out = []
    for c, m in at.items():
        R = _wide(ROOM[m.kind][1])
        x, y, z = rules.middle_of(c)
        for t, (dx, dz) in enumerate(rules.WAYS):
            M = place((x, y, z), yaw=(90 * t + 180) % 360) @ place((0, 0, R - 0.2))
            n = c[0] + dx, c[1], c[2] + dz
            if n in at or (c, t) in doors or rules.PORTS.get(c) == n:
                if 20.0 - R > 0.8:
                    out.append(("neck", round(20.2 - R, 2), M))
            else:
                out.append(("cap", 0.0, M))
    for c in rules.PORTS:  # the core's own, where nothing's been joined on
        if c not in at and not any(m.at == c for m in some):
            t = {(3, 0, 0): 90, (-3, 0, 0): -90, (0, 0, -2): 180}[c]
            x, y, z = rules.middle_of(rules.PORTS[c])
            out.append(("cap", 0.0, place((x, y, z), yaw=t) @ place((0, 0, 19.8))))
    return out


def place_of(m):
    """Where a rules.Module goes, the core's axes."""
    return place(rules.middle_of(m.at), yaw=90.0 * m.turn)


# --------------------------------------------------------------------------- the modules
def _neck_in(s, far=9.0):
    """The way into a machine: a room for whoever runs it, its door at z = +20."""
    s.cell = 2.0
    y = LOW + 1.6
    f = Loft([(z, w, h, h * 1.1, y, 5, 5, 0.0) for z, w, h in
              ((20 - far - 7, 4.4, 3.0), (20 - far - 5, 6.0, 3.6), (18.4, 6.0, 3.6), (19.6, 5.2, 3.2))], False)
    s.lofts.append(f)
    s.body.merge(s.caps(f, True))
    s.clad(f, s.cell, [(0, 1, 0, 1)], False, 0.8, stripe=(0.80, 0.84))
    s.cut([((-4.8, LOW - .1, 20 - far - 0.6), (4.8, LOW + 3.6, 21.0))])
    _collar(s, 19.55)


def _walk_in(s, kind):
    sort, half, high, windows = ROOM[kind]
    R, y1 = s.pod(half, high, {"garden": "open", "gallery": "open", "stores": "flat", "turbolift": "flat"}.get(kind,
                                                                                                               "dome"),
                  0.12, windows)
    b = s.body
    if kind == "garden":  # a glass roof on bones
        for i in range(6):
            t = (i + 0.5) / 6
            x = (t * 2 - 1) * R * 0.86
            h = 5.0 * math.sqrt(max(0.05, 1 - (x / R)**2))
            z = np.linspace(-1, 1, 17)
            b.tube(np.stack([np.full(17, x), y1 + 0.4 + h * np.sqrt(np.clip(1 - (z * 0.94)**2, 0, 1)), z * R * 0.88],
                            -1),
                   0.26, s.of("second", "composite"), 8)
        u, v = np.meshgrid(np.linspace(-0.9, 0.9, 19), np.linspace(-0.9, 0.9, 19), indexing="ij")
        h = 5.0 * np.sqrt(np.clip(1 - u**2, 0, 1)) * np.sqrt(np.clip(1 - (v * 0.98)**2, 0, 1))
        P = np.stack([u * R, y1 + 0.3 + h * 0.97, v * R], -1)
        b.grid(P[:, ::-1], ("glass", (0.10, 0.26, 0.16), 0.25))
    elif kind == "gallery":
        b.lathe([(R * 0.9, y1), (R * 0.8, y1 + 2.4), (R * 0.45, y1 + 4.6), (0, y1 + 5.2)],
                ("glass", (0.12, 0.10, 0.16), 0.15),
                40)
        for i in range(8):
            a = math.pi * i / 4
            b.tube([(math.sin(a) * q * R, y1 + h, math.cos(a) * q * R) for q, h in
                    ((0.92, 0), (0.82, 2.5), (0.46, 4.7), (0.0, 5.3))], 0.2, s.of("second", "composite"), 8)
    elif kind == "turbolift":  # the shaft, with a car in it
        for e in (-1, 1):
            p0, p1 = (y1 + 0.2, 20.0 + 12.0 - 12.0) if e > 0 else (LOW - 3.0, -20.0)
            for i in range(6):
                a = math.pi * i / 3
                q = 3.2
                b.tube([(math.sin(a) * q, p0, math.cos(a) * q), (math.sin(a) * q, p1, math.cos(a) * q)], 0.28,
                       s.of("second", "composite"), 8)
            b.lathe([(2.2, min(p0, p1)), (2.2, max(p0, p1))], ("glass", (0.30, 0.10, 0.16), 0.5), 28)
            for y in np.arange(min(p0, p1) + 1.5, max(p0, p1), 4.0):
                b.lathe([(3.0, y), (3.6, y + 0.2), (3.6, y + 0.6), (3.0, y + 0.8)], s.of("metal"), 28)
    elif kind == "concourse":
        b.lathe([(6.0, y1 + 2.0), (5.4, y1 + 4.2), (3.0, y1 + 5.6), (0, y1 + 6.0)], ("glass", (0.14, 0.12, 0.18), 0.5),
                40)
        for i in range(10):
            a = math.pi * i / 5
            b.tube([(math.sin(a) * q, y1 + h, math.cos(a) * q) for q, h in ((9.0, 1.7), (6.3, 3.0), (5.2, 4.7),
                                                                            (1.0, 6.2))],
                   0.24, s.of("second", "composite"), 8)
    elif kind == "stores":
        for x in (-1, 1):
            for z in (-0.5, 0.5):
                b.lathe([(3.6, 0), (4.4, 0.8), (4.4, 7.0), (3.4, 9.0), (0, 9.6)],
                        s.of("second" if x * z > 0 else "main"), 32,
                        place((x * R * 0.42, y1 + 0.4, z * R * 0.95)))
                b.lathe([(4.46, 4.0), (4.46, 5.0)], s.of("mark"), 32, place((x * R * 0.42, y1 + 0.4, z * R * 0.95)))
    elif kind == "mall":
        for i in range(4):
            a = math.radians(45 + 90 * i)
            c = ((1.0, 0.45, 0.55), (0.45, 0.8, 1.0), (1.0, 0.8, 0.4), (0.6, 1.0, 0.7))[i]
            b.lathe([(2.6, 0), (2.2, 1.8), (0.6, 2.6), (0, 2.7)], ("lit", c, 1.0), 28,
                    place((math.sin(a) * R * 0.62, y1 + 0.9, math.cos(a) * R * 0.62)))
    elif kind == "hab":  # rows of little windows, terraces
        for j in range(2):
            q = R * (0.80 - 0.16 * j)
            y = y1 + 1.0 + 2.6 * j
            s.tall([(y, q), (y + 2.2, q * 0.97), (y + 2.6, q * 0.88)], n=(6, 6), cell=1.8, windows=0.9)
    elif kind == "lounge":
        b.lathe([(6.0, y1 + 1.8), (6.2, y1 + 2.4), (5.6, y1 + 3.0), (0, y1 + 3.6)], s.of("second"), 44)
        b.lathe([(6.24, y1 + 2.3), (6.3, y1 + 2.6)], s.shine, 44)
    elif kind == "clinic":
        for w in ((5.0, 1.4), (1.4, 5.0)):
            b.box((w[0], 0.4, w[1]), ("lit", (0.7, 1.0, 0.9), 1.2), 0.1, (0, y1 + 2.4, 0))
    elif kind == "barracks":
        for x in (-1, 1):
            for z in (-1, 1):
                b.box((3.2, 1.6, 3.2), s.of("second", "plating"), 0.4, (x * 5, y1 + 1.8, z * 5), (0.7, 0.7))
        s.masts([(0, y1 + 2.0, 0)], 5.0)
    elif kind == "walkway":
        b.lathe([(2.6, y1 + 1.6), (2.2, y1 + 2.6), (0, y1 + 3.0)], ("glass", (0.12, 0.10, 0.16), 0.4), 28)


def _solar(s):
    _neck_in(s)
    b, far = s.body, -136.0
    s.body.tube([(0, -6, 8), (0, -5, -20), (0, -4, -70), (0, -5, far)], [2.4, 2.0, 1.6, 0.8], s.of("main", "composite"),
                16)
    s.strip([(0.0, -3.0, 0), (0.0, -2.2, -70), (0.0, -3.8, far)], 0.22)
    cells = ("crystal", (0.16, 0.05, 0.12))
    n = 5
    for i in range(n):  # leaves either side
        z = -8.0 - 25.4 * i
        long = 52.0 * (1.0 - 0.05 * abs(i - 1.5))
        for x in (-1, 1):
            root, tip = np.array([x * 1.6, -5.0, z - 4]), np.array([x * (long + 4), 1.0, z - 14])
            t = np.linspace(0, 1, 15 if s.detail > 0.4 else 8)
            mid = root + (tip - root) * t[:, None] + np.stack([0 * t, 2.6 * np.sin(t * math.pi), 0 * t], -1)
            w = 11.6 * np.sin(np.clip(t * 0.93 + 0.05, 0, 1) * math.pi)**0.55
            b.tube(mid, 0.55 * (1.1 - 0.8 * t), s.of("second", "composite"), 8)
            for e in (-1, 1):
                P = np.stack([mid + np.array([0, 0.45 + 0.9 * q, 0]) + np.outer(w * q, (0, 0, e))
                              for q in (0.05, 0.5, 1.0)])
                for flip in (False, True):
                    b.grid(P - (0, 0.12 * flip, 0), cells if flip == (e * x < 0) else s.of("dark", "composite"),
                           flip=flip)
                for j in range(2, len(t) - 1, 2):
                    b.tube([P[0, j] + (0, 0.1, 0), P[1, j] + (0, 0.12, 0), P[2, j] + (0, 0.12, 0)], 0.10, s.of("metal"),
                           5)
            genomes._joint(s, root, 1.3)
    s.light((0, -4, far), s.look["glow"], 1.6, r=0.8)


def _water(s):
    _neck_in(s)
    b = s.body
    for i, z in enumerate((-20.0, -52.0)):
        o = (0, -19.0, z)
        s.tall([(-15.0, 3.0), (-12.5, 9.0), (-8.0, 12.6), (8.0, 12.6), (12.0, 9.0), (14.0, 4.0)], o, (2, 2), cell=2.6,
               windows=0)
        b.lathe([(12.9, -3.0), (13.3, -2.6), (13.3, 2.6), (12.9, 3.0)], ("glass", (0.15, 0.42, 0.55), 0.7), 48,
                place(o))
        for k in range(8):
            a = math.pi * k / 4
            p = [(math.sin(a) * r, -19.0 + y, z + math.cos(a) * r) for r, y in ((5, -14), (13.4, -8), (14.0, 0),
                                                                                (13.4, 8), (5, 14))]
            b.tube(p, 0.6, s.of("second", "composite"), 8)
    b.tube([(0, LOW + 1.5, 8), (0, -8, -4), (0, -6.5, -20)], 1.5, s.of("metal"), 14)
    b.tube([(0, -19, -20), (0, -19, -52)], 4.0, s.of("main"), 18)
    for x in (-1, 1):  # what drinks: funnels out over nothing
        for z in (-36.0, -72.0):
            m = place((x * 9.0, -6.0, z), yaw=0, roll=-x * 40)
            b.lathe([(1.2, -12), (1.4, 0), (3.6, 6), (8.0, 9.6), (8.4, 10.0), (7.8, 9.6), (3.0, 5.6), (0, 4.6)],
                    s.of("second", "composite"), 36, m)
            b.lathe([(8.42, 9.7), (8.5, 10.0), (8.3, 10.2)], ("lit", (0.4, 0.8, 1.0), 1.8), 36, m)
    s.light((0, -36, -36), (0.4, 0.8, 1.0), 1.3, r=0.7)


def _turret_module(s):
    _neck_in(s, 9.0)
    b = s.body
    s.tall([(-19, 1.0), (-16, 6.0), (-11, 9.6), (-5.5, 10.0), (-2.0, 7.0), (1.0, 4.6)], (0, 0, -6.0), (2.2, 2.2),
           cell=2.2,
           windows=0)
    s.cut([((-4.8, LOW - .1, 10.4), (4.8, LOW + 3.6, 21.0))])
    for i in range(6):
        a = math.pi * i / 3
        b.tube([(math.sin(a) * r, y, -6 + math.cos(a) * r) for r, y in ((2, -18), (9.6, -13), (10.6, -7), (7.6, -1.6),
                                                                        (5, 1))],
               0.6, s.of("second", "composite"), 8)
    s.mount((0.0, 1.2, -6.0), (0, 1, 0), 7.0)
    s.light((0, -19.5, -6), s.look["glow"], 1.1, r=0.6)


def _shield(s):
    _neck_in(s)
    b, o = s.body, np.array([0.0, -12.0, -28.0])
    b.tube([(0, LOW + 1.6, 8), (0, -10, -4), tuple(o + (0, 0, 9))], [3.4, 2.6, 3.4], s.of("main"), 18)
    b.ball(8.5, ("lit", s.look["glow"], 1.7), tuple(o), 24, 40)
    for i in range(6):  # a cage of ribs round it
        a = math.pi * i / 6
        t = np.linspace(0, 2 * math.pi, 49)
        p = np.stack([np.sin(t) * math.cos(a), np.cos(t), np.sin(t) * math.sin(a)], -1) * 13.5 + o
        b.tube(p, 0.75, s.of("second", "composite"), 10, closed=True)
    for r, y in ((13.8, 0.0), (11.6, 7.0), (11.6, -7.0)):
        b.lathe([(r - 0.6, y - 0.9), (r + 0.8, y - 0.6), (r + 0.8, y + 0.6), (r - 0.6, y + 0.9)],
                s.of("main", "composite"),
                48, place(tuple(o)))
    for e in (-1, 1):  # spines up and down
        s.tall([(0, 4.6), (e * 6, 3.0), (e * 26, 1.2), (e * 34, 0.2)][::e], tuple(o + (0, e * 12.5, 0)), (2, 2),
               cell=2.0,
               windows=0)
        b.lathe([(2.6, 0), (3.2, 0.5), (2.6, 1.0)], s.shine, 28, place(tuple(o + (0, e * 27, 0))))
        s.light(tuple(o + (0, e * 47, 0)), s.look["glow"], 0.9, r=0.8)


def _gate(s):
    """A ring that ships go into and don't come out of behind: where they've gone is somebody else's pocket."""
    _neck_in(s)
    b, o = s.body, np.array([0.0, 0.0, -56.0])
    a = np.linspace(0, 2 * math.pi, 97)
    ring = np.stack([np.sin(a), np.cos(a), np.zeros(97)], -1)
    for r, k, look, dz in ((44.0, 3.4, "main", 0.0), (40.4, 0.7, None, 0.0), (44.0, 1.0, "metal", 4.4),
                           (44.0, 1.0, "metal", -4.4), (48.2, 0.9, "second", 0.0)):
        b.tube(ring * r + o + (0, 0, dz), k, s.shine if look is None else s.of(look), 14)
    for i in range(12):
        t = 30.0 * i
        m = place(tuple(o)) @ place(roll=-t)
        b.box((9.0, 9.0, 11.0), s.of("second" if i % 2 else "main", "composite"), 1.0, (0, 44.4, 0), (0.75, 0.8),
              matrix=m)
        b.box((3.4, 0.4, 7.0), s.shine, 0.0, (0, 49.1, 0), matrix=m)
        b.box((2.2, 3.0, 2.2), s.of("metal"), 0.3, (0, 39.4, 0), (0.4, 0.4), matrix=m)
    for x in (-1, 1):  # what holds it
        b.tube([(x * 4, LOW + 1.0, 6), (x * 26, -14, -6), (x * 40, -16, -34), (x * 42, -15, -52)], [2.6, 3.0, 3.0, 3.6],
               s.of("main"), 18)
        b.tube([(x * 3, LOW + 5.0, 4), (x * 15, 20, -10), (x * 24, 34, -36), (x * 24, 37.4, -52)], [1.8, 2.2, 2.2, 2.6],
               s.of("second", "composite"), 16)
    for i in range(7):  # and what feeds it
        z = -4.0 - 6.0 * i
        b.lathe([(3.0 - 0.1 * i, -1.6), (4.0 - 0.1 * i, -0.8), (4.0 - 0.1 * i, 0.8), (3.0 - 0.1 * i, 1.6)],
                s.of("metal"), 28, place((0, -30, z), pitch=90))
    b.tube([(0, LOW - 2, 6), (0, -28, 2), (0, -30, -6), (0, -30, -44), (0, -40, -52)], 2.6, s.of("dark", "metal"), 16)
    for t in (0, 90, 180, 270):
        c = math.radians(t)
        s.light(tuple(o + (math.sin(c) * 51, math.cos(c) * 51, 0)), s.look["glow"], 0.9, r=0.8)


def _factory(s, look):
    _neck_in(s)
    b, rng = s.body, s.rng
    if look == 0:  # foundry halls: three long backs with ribs, their mouths alight
        for x, w, h, z0, z1 in ((-36, 17, 14, -126, -14), (0, 17, 19, -134, -4), (36, 17, 14, -126, -14)):
            s.lying([(z0, w * 0.7, h * 0.6), (z0 + 8, w, h), (z1 - 10, w, h), (z1, w * 0.72, h * 0.66)],
                    place((x, -14, 0)), (3, 2.4), 3.6, windows=0.14)
            s.ribs(z0 + 12, z1 - 14, 8, w + 0.8, h + 0.8, h + 0.8, 0.9, x, -14)
            b.disc(h * 0.52, ("lit", (1.0, 0.42, 0.16), 1.7), (x, -14, z0 - 0.3), (0, 0, -1), 32)
            b.lathe([(h * 0.52, 0), (h * 0.62, 0.8), (h * 0.62, 3), (h * 0.5, 3.4)], s.of("dark", "metal"), 32,
                    place((x, -14, z0 + 1.2), pitch=-90))
            for i in range(4):
                z = z0 + 24 + 22 * i
                top = -14 + h
                b.lathe([(2.4, -2), (2.0, 6), (2.6, 9), (2.2, 9.4), (1.6, 8), (0, 8)], s.of("metal"), 24,
                        place((x, top, z)))
                b.disc(1.6, ("lit", (1.0, 0.4, 0.12), 1.6), (x, top + 8.1, z), (0, 1, 0), 20)
        for z in (-36, -70, -104):
            b.tube([(-36, -14, z), (36, -14, z)], 3.4, s.of("second"), 16)
    elif look == 1:  # a tank farm in a cradle of pipes
        b.tube([(0, -10, 8), (0, -12, -30), (0, -14, -132)], [4.0, 5.0, 3.2], s.of("main"), 20)
        for i in range(4):
            z = -14 - 34 * i
            for x in (-1, 1):
                r = float(rng.uniform(12.5, 15.0))
                o = (x * 38.0, -12.0 + 5 * (i % 2), z - 4)
                if (i + (x > 0)) % 2:
                    b.ball(r, s.of("main"), o, 26, 44)
                    for q in (-0.45, 0.0, 0.45):
                        rr = r * math.sqrt(1 - q * q)
                        b.lathe([(rr, -0.5), (rr + 0.5, -0.3), (rr + 0.5, 0.3), (rr, 0.5)],
                                s.of("mark" if not q else "second"), 44, place((o[0], o[1] + q * r, o[2])))
                else:
                    r *= 0.72
                    s.tall([(-r * 2.1, r * 0.4), (-r * 1.8, r * 0.85), (-r * 1.4, r), (r * 1.4, r), (r * 1.8, r * 0.85),
                            (r * 2.1, r * 0.4)], o, (2, 2), 3.0, "second" if i % 2 else "main", 0)
                for h in (-4, 3):
                    b.tube([(0, -13, z - 4), (x * 14, -13 + h, z - 4), (x * 26, o[1] + h, z - 4), o], 1.1,
                           s.of("metal"), 12)
                genomes._limb(s, (x * 4, -16, z + 6), (x * 32, o[1] - 6, z), 1.5)
            b.tube([(-3.5, -7, z), (-3.5, -7, z - 30)], 0.8, genomes.FIBRE, 10)
            b.tube([(3.5, -7, z), (3.5, -7, z - 30)], 0.8, s.of("mark"), 10)
        s.tall([(-8, 6), (0, 7), (16, 4.6), (30, 2.0), (34, 0.4)], (0, -10, -70), (2, 2), 2.6, windows=0.3)
        b.lathe([(5.4, 0), (6.4, 0.6), (5.4, 1.2)], ("lit", (1.0, 0.5, 0.2), 1.6), 32, place((0, 5, -70)))
    else:  # a spire, with galleries round it and claws that hold what's made
        o = (0, -12, -62)
        s.tall([(-46, 1.0), (-38, 9), (-20, 20), (-6, 26), (6, 26), (18, 17), (34, 10), (48, 5), (58, 0.6)], o,
               (2.3, 2.3), 3.6,
               windows=0.4, stripe=(0.47, 0.50))
        b.tube([(0, -9, 10), (0, -11, -20), (0, -12, -44)], [4.4, 5.0, 8.0], s.of("main"), 22)
        for r, y, t in ((42.0, 0, 3.0), (31.0, 15.0, 2.0), (31.0, -17.0, 2.0)):
            b.lathe([(r - t, y - t * 0.7), (r, y - t), (r + t, y - t * 0.4), (r + t, y + t * 0.4), (r, y + t),
                     (r - t, y + t * 0.7)],
                    s.of("second"), 72, place(o))
            b.lathe([(r + t + 0.1, y - 0.4), (r + t + 0.1, y + 0.4)], s.shine, 72, place(o))
            for i in range(6):
                a = math.pi * (i + 0.5) / 3
                genomes._limb(s, (math.sin(a) * 15, o[1] + y * 0.7, o[2] + math.cos(a) * 15),
                              (math.sin(a) * (r - t), o[1] + y, o[2] + math.cos(a) * (r - t)), 1.4)
        for i in range(6):
            a = math.pi * i / 3
            b.box((7, 5, 7), s.of("mark" if i % 2 else "main"), 0.8,
                  (math.sin(a) * 42, o[1] + 4.6, o[2] + math.cos(a) * 42))
            p = [(math.sin(a) * q, o[1] + y, o[2] + math.cos(a) * q) for q, y in ((4, 44), (17, 22), (28, 6), (21, -20),
                                                                                  (5, -44))]
            b.tube(p, [0.5, 1.2, 1.5, 1.2, 0.5], s.of("second", "composite"), 10)
        s.light((0, 48, -62), (1.0, 0.45, 0.2), 1.4, r=1.0)


def _skunkworks(s):
    """No windows, no name, nothing to see: slabs, with something looking out of a slit."""
    _neck_in(s)
    b = s.body
    dark = s.of("dark", "composite")
    f = s.lying([(-98, 34, 6), (-92, 44, 13), (-40, 50, 20), (0, 44, 15), (8, 30, 8)], place((0, 2, 0)), (7, 7), 5.0,
                main="dark",
                windows=0)
    del f
    s.lying([(-90, 20, 5), (-80, 27, 9), (-46, 27, 9), (-30, 16, 4)], place((0, 24, 0)), (6, 6), 4.0, main="dark",
            windows=0)
    for x in (-1, 1):
        for i in range(3):  # cradles with drones in them, tucked under the edge
            z = -18 - 26 * i
            o = np.array([x * 53.0, -1.0, z])
            genomes._limb(s, (x * 44, 4, z), tuple(o + (0, 3.4, 0)), 1.2)
            genomes._claw(s, tuple(o + (0, 3, 0)), (0, -1, 0), 4.0, 1.3)
            b.ball(1.9, dark, tuple(o), 12, 20, (1.0, 0.62, 1.5))
            b.ball(0.6, s.shine, tuple(o + (0, 0, 2.5)), 8, 12)
        b.box((0.5, 1.0, 60), s.shine, 0.1, (x * 49.6, 8.0, -46))
    b.box((26, 0.9, 0.6), s.shine, 0.1, (0, 25, -29.6))
    for i in range(5):
        b.box((46 - 4 * i, 1.0, 3.0), s.of("metal", "grille"), 0.2, (0, 21.4 + 0.2 * i, -4 - 5.0 * i))
    s.masts([(-10, 33, -60), (10, 33, -66), (0, 33, -74)], 14.0)


YARD = (0.0, -12.0, -128.0), 190.0, 66.0  # where a ship's built: its middle; how long and how wide the room there is


def _yard(s):
    _neck_in(s)
    b = s.body
    s.body.tube([(0, LOW + 1.6, 10), (0, -11, 4), (0, -12, -8)], [4.0, 5.0, 9.0], s.of("main"), 22)
    f = s.lying([(-26, 12, 10), (-22, 34, 19), (-12, 38, 22), (-4, 18, 14), (2, 8, 8)], place((0, -12, 0)), (2.6, 2.4),
                3.6, windows=0.5)
    del f
    n = 9
    for i in range(n):  # a rib cage, that something grows in
        z = -34.0 - 24.0 * i
        k = 1.0 - 0.32 * max(0.0, (i - 5) / 4)**1.5
        for x in (-1, 1):
            a = np.radians(np.linspace(8, 152, 21 if s.detail > 0.4 else 11))
            p = np.stack([x * np.sin(a) * 92 * k, -12 + np.cos(a) * 46 * k, np.full(len(a), z) - 6 * np.sin(a)], -1)
            b.tube(p, 2.4 * (1.05 - 0.5 * np.linspace(0, 1, len(a))), s.of("second", "composite"), 10)
            b.tube(p * (0.972, 1, 1) + (0, 0.2, 0), 0.42, s.shine, 6)
            j = len(a) * 3 // 5
            genomes._limb(s, tuple(p[j]), tuple(p[j] * (0.62, 1, 1) + (0, 5, 0)), 1.5)
            genomes._claw(s, tuple(p[j] * (0.62, 1, 1) + (0, 5, 0)), (-x, -0.2, 0), 7.0, 1.6)
            genomes._joint(s, tuple(p[j]), 2.4)
            if i % 2 == 0:
                s.light(tuple(p[len(a) // 3] * (0.95, 1, 1)), (1.0, 0.85, 0.75), 0.0, r=0.8)
    z = np.linspace(-20, -238, 24)
    y = 34.5 - 14 * np.clip((-z - 150) / 90, 0, 1)**1.5
    b.tube(np.stack([0 * z, y, z], -1), 4.2 * (1 - 0.6 * np.clip((-z - 120) / 120, 0, 1)), s.of("main"), 16)
    for i in range(18):
        q = -26 - 11.6 * i
        yy = float(np.interp(-q, -z, y))
        b.box((9, 3.2, 5), s.of("second", "composite"), 1.0, (0, yy + 2.6, q), (0.5, 0.6))
    for x in (-1, 1):
        b.tube(np.stack([0 * z + x * 90 * (1 - 0.3 * np.clip((-z - 150) / 90, 0, 1)), 0 * z - 14, z], -1), 1.5,
               genomes.FIBRE, 12)


def _drive(s):
    _neck_in(s)
    b = s.body
    s.tall([(-3, 13), (0, 16), (3, 13)], (0, -12, -2), (2, 2), 3.0, windows=0)
    s.cut([((-4.8, LOW - .1, 10.4), (4.8, LOW + 3.6, 21.0))])
    c = np.array([0.0, -12.0, -92.0])
    s.lying([(-52, 3, 3), (-46, 9, 9), (-28, 13, 13), (-4, 15, 15), (6, 6, 6)], place((0, -12, 0)), (2, 2), 3.0,
            windows=0)
    glow, white = s.look["glow"], (0.85, 0.80, 1.0)
    # three hoops round nothing at all
    for i, (z, r, t) in enumerate(((-44, 42, 4.2), (-92, 54, 6.0), (-140, 42, 4.2))):
        m = place((0, -12, z), pitch=90)
        b.lathe([(r - t, -t * 0.8), (r - t * 0.4, -t * 1.3), (r + t * 0.7, -t), (r + t, 0), (r + t * 0.7, t),
                 (r - t * 0.4, t * 1.3),
                 (r - t, t * 0.8)], s.of("main"), 96, m)
        b.lathe([(r - t, t * 0.8), (r - t - 0.3, 0), (r - t, -t * 0.8)], ("lit", glow if i % 2 else white, 2.2), 96, m)
        for k in range(16):
            a = 2 * math.pi * k / 16
            p = (math.sin(a) * (r + t), -12 + math.cos(a) * (r + t), z)
            b.box((t * 1.1, t * 1.3, t * 2.4), s.of("second", "composite"), t * 0.2,
                  matrix=place(p, roll=-math.degrees(a)),
                  top=(0.6, 0.7))
    b.ball(9.0, ("lit", white, 3.2), tuple(c), 24, 40)
    for k in range(6):  # claws that hold them, and close at the far end
        a = math.pi * (k + 0.5) / 3
        o = np.array([math.sin(a), math.cos(a), 0.0])
        q = [(9, -26), (34, -34), (49, -46), (62, -92), (49, -138), (28, -160), (9, -172)]
        p = np.array([o * r + (0, -12, z) for r, z in q])
        t = np.linspace(0, len(q) - 1, 31)
        p = np.stack([np.interp(t, np.arange(len(q)), p[:, j]) for j in range(3)], -1)
        p[1:-1] = (p[:-2] + p[1:-1] * 2 + p[2:]) / 4
        b.tube(p, 2.6 * np.sin(np.linspace(0.35, math.pi - 0.12, 31))**0.7, s.of("second", "composite"), 12)
        b.tube(p + o * -2.3, 0.5, ("lit", glow, 2.0), 6)
        for z in (-44, -92, -140):
            r = 47 if z != -92 else 61
            genomes._joint(s, tuple(o * r + (0, -12, z)), 3.2)
    b.tube([tuple(c + (0, 0, 14)), tuple(c + (0, 0, 40))], [0.6, 3.4], ("lit", white, 2.0), 12)
    s.light((0, -12, -174), glow, 0.7, r=1.6)


_MACHINES = {"solar": _solar, "water": _water, "turret": _turret_module, "shield": _shield, "skunkworks": _skunkworks,
             "yard": _yard, "drive": _drive, "gate": _gate}
_made = {}


def module(kind, look=0, seed=0, detail=1.0):
    """A Piece (see the module doc); the same one each time for the same words."""
    key = kind, look if kind == "factory" else 0, seed, round(detail, 2)
    if key not in _made:
        m = rules.MODULES[kind]
        s = Piece(kind, f"{seed}-{key[1]}", detail, 40.0 * max(m["long"], m["wide"]))
        if m["walk"]:
            s.long = 40.0
            _walk_in(s, kind)
        elif kind == "factory":
            _factory(s, key[1])
        else:
            _MACHINES[kind](s)
        _made[key] = s
    return _made[key]


# --------------------------------------------------------------------------- the core
def _arm(s, way, near, far):
    """A corridor's hull, out to a port."""
    y = FLOOR + 1.7
    M = place((0, y, 0), yaw=way)
    f = Loft([(z, w, h, h * 1.15, 0.0, 3.4, 3.0, 0.0) for z, w, h in
              ((near, 9.0, 9.0), (near + (far - near) * 0.5, 7.0, 5.6), (far - 4, 6.2, 4.6), (far - 0.6, 5.4, 4.2))],
             False, M)
    s.lofts.append(f)
    s.clad(f, 3.4, [(0, 1, 0, 1)], False, 0.8, windows=0.4, stripe=(0.92, 0.95))
    n = Piece("rim", 0, s.detail)
    n.look = s.look
    _collar(n, 0.0)
    s.body.merge(n.body, place((0, FLOOR - LOW, 0), yaw=way) @ place((0, 0, far - 0.6)))
    for i in range(4):  # bones, from the body out along it
        z = near + (far - near) * (0.25 + 0.18 * i)
        a = np.linspace(-math.pi * 0.8, math.pi * 0.8, 25)
        w = 9.4 - 2.6 * (i / 3)
        p = np.stack([np.sin(a) * w, np.cos(a) * w * 0.82, np.full(25, z)], -1) @ M[:3, :3].T + M[:3, 3]
        s.body.tube(p, 0.7, s.of("second", "composite"), 10)


def _cradle(s, root, at, wide, long, n=3):
    """What a ship lies in: an arm from root, a spine under her, and fingers either side."""
    at = np.asarray(at, float)
    genomes._limb(s, root, tuple(at - (0, 0, 0)), max(0.8, wide * 0.10))
    genomes._joint(s, tuple(at), max(0.9, wide * 0.12))
    s.body.box((wide * 0.22, wide * 0.10, long), s.of("main", "composite"), wide * 0.02,
               tuple(at + (0, wide * 0.06, 0)),
               (0.7, 0.9))
    s.body.box((wide * 0.06, wide * 0.03, long * 0.9), s.shine, 0.02, tuple(at + (0, wide * 0.12, 0)))
    for i in range(n):
        z = (i / max(1, n - 1) - 0.5) * long * 0.8
        for x in (-1, 1):
            p = [at + (x * wide * q, wide * y, z) for q, y in ((0.08, 0.06), (0.36, 0.10), (0.50, 0.30), (0.44, 0.44))]
            s.body.tube(p, [wide * 0.035, wide * 0.032, wide * 0.022, wide * 0.008], s.of("second", "composite"), 9)
    for z in (-1, 1):
        s.light(tuple(at + (0, wide * 0.10, z * long * 0.52)), s.look["glow"], 1.3, r=max(0.25, wide * 0.02))


def build(s):
    """The core, for stations.make."""
    _paint(s)
    s.wheels = []
    w, h, d = s.bay
    b = s.body
    end = stations._dock_block(s, max(w * 0.42, s.long * 0.085) * 0.55, face=1.30)
    for i, z in enumerate(np.linspace(46, end - 10, 5)):  # bones round the hangar, and light between them
        f = s.lofts[0]
        v = np.linspace(0, 1, 73)
        u = np.full(73, (z - f.s[0][0]) / (f.s[-1][0] - f.s[0][0]))
        p = f.at(u, v)
        out = p * (1, 1, 0)
        p = p + out / np.linalg.norm(out, axis=1, keepdims=True) * 1.2
        b.tube(p[:-1], 2.0 - 0.15 * i, s.of("second", "composite"), 12, closed=True)
        if i < 4:
            q = f.at(u + 15.0 / (f.s[-1][0] - f.s[0][0]), v)
            q = q + out / np.linalg.norm(out, axis=1, keepdims=True) * 0.6
            b.tube(q[:-1], 0.35, s.shine, 6, closed=True)
    # its body: a seed that opens towards the hangar, the ribs of it outside
    s.tall([(-62, 5), (-54, 22), (-40, 40), (-20, 50), (16, 51), (34, 42), (46, 26), (52, 10)], n=(2.2, 2.2), cell=6.0,
           windows=0.45, stripe=(0.60, 0.63))
    for i in range(14):
        a = 2 * math.pi * (i + 0.5) / 14
        if math.cos(a) > 0.55 or min(abs(math.sin(a)), abs(math.cos(a))) < 0.2 and math.cos(a) < 0.6:
            continue
        p = [(math.sin(a) * r, y, math.cos(a) * r) for r, y in
             ((6, -66), (28, -55), (46, -40), (54, -18), (54.5, 12), (46, 36), (28, 50), (8, 56))]
        t = np.linspace(0, 7, 33)
        p = np.stack([np.interp(t, np.arange(8), np.array(p)[:, j]) for j in range(3)], -1)
        p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
        b.tube(p, 2.3 * np.sin(np.linspace(0.25, math.pi - 0.25, 33))**0.6, s.of("second", "composite"), 12)
        b.tube(p * (1.03, 1, 1.03), 0.35, s.shine, 6)
    for way, near, far in ((90, 38, 100), (-90, 38, 100), (180, 36, 60)):
        _arm(s, way, near, far)
    # the strands that wind round each other, up from the middle
    n = 121 if s.detail > 0.4 else 61
    t = np.linspace(0, 1, n)
    a, r, z0 = t * math.pi * 7, 5.2 * (1.0 - 0.45 * t), -12.0
    y = 50 + t * 150
    one, two = (np.stack([e * np.cos(a) * r, y, z0 + e * np.sin(a) * r], -1) for e in (1, -1))
    b.tube(one, 1.15 * (1.1 - 0.7 * t), s.shine, 10)
    b.tube(two, 1.15 * (1.1 - 0.7 * t), s.of("second", "composite"), 10)
    for i in range(3, n - 2, 4):
        b.tube([one[i], two[i]], 0.42, s.of("metal"), 6)
    s.tall([(46, 13), (52, 9), (58, 7.5), (62, 3)], (0, 0, z0), (2, 2), 3.0)
    s.light((0, 203, z0), (1.0, 0.2, 0.12), 1.6, r=1.4)
    # where ships lie: small ones on a comb, medium ones held out over the hangar, a large one under the keel
    for size, (x, yy, z), *_ in rules.DOCKS:
        if size == "S":
            _cradle(s, (x * 0.8, 44 if abs(x) < 20 else 40, z * 0.9 + 2), (x, yy - 7.5, z), 12.0, 15.0, 2)
        elif size == "M":
            _cradle(s, (x * 0.80, 46.0 if z > 60 else 42.0, z), (x, yy - 15.0, z), 26.0, 46.0, 3)
    s.tall([(-104, 4), (-92, 8), (-70, 11), (-54, 16)], (0, 0, 12), (2.2, 2.2), 3.6, windows=0.4)
    for z in (-1, 1):
        at = np.array([0.0, -106.0, 40.0 + z * 46.0])
        genomes._limb(s, (0, -92, 14 + z * 6), tuple(at), 3.6)
        genomes._joint(s, tuple(at), 4.6)
        for x in (-1, 1):
            p = [tuple(at + (x * q, yy, 0)) for q, yy in ((2, 0), (24, 1), (34, -16), (30, -34))]
            b.tube(p, [2.6, 2.2, 1.6, 0.5], s.of("second", "composite"), 12)
            b.tube([(q[0] * 0.95, q[1] - 1.6, q[2]) for q in p], 0.35, s.shine, 6)
            s.light(p[-1], s.look["glow"], 1.1, r=1.0)
    s.airlock((0.0, -104.5, 12.0), (0.0, -1.0, 0.0), 3.2)
    b.tube([(0, -112, 12), (0, -122, 30), (0, -128, 40)], 1.4, genomes.FIBRE, 14)
    stations._hollow(s)
    assert abs(end - END) < 0.01
    return s


# --------------------------------------------------------------------------- the decks
def deck_frame(level=0):
    return place((0.0, FLOOR + CELL * level, END))


class Decks(Interior):
    """An Interior whose rooms called "home" are painted as whoever lives there likes."""
    home = None
    deep = True  # (with no windows of its own)

    def _shell(self, r):
        from .. import homes
        # (these are deep inside: they look out by cameras)
        self.screens = self.deep and (r.name.startswith("home") or r.name == "command")
        if r.kind != "home" or not self.home:
            return super()._shell(r)
        keep = self.kit
        wall = list(homes.WALLS.values())[self.home["wall"] % len(homes.WALLS)]
        name, floor = list(homes.FLOORS.items())[self.home["floor"] % len(homes.FLOORS)]
        stuff = "cloth" if "carpet" in name else "concrete" if "one" in name else "wood"
        self.kit = dict(keep, wall=("paint", wall), floor=(stuff if stuff in _stuffs() else "composite", floor),
                        light=(1.0, 0.90, 0.78))
        try:
            super()._shell(r)
        finally:
            self.kit = keep


def _stuffs():
    from .surfaces import INDEX
    return INDEX


def home_clear():
    """[(x, z, r)]: what has to stay free in the apartment, a deck's axes: its doors."""
    z = -END
    return [(3.8, -25.5 + z, 1.5), (19.9, -30.0 + z, 1.2), (24.4, -23.4 + z, 1.2)]


def home_rooms():
    return [(x0, z0 - END, x1, z1 - END) for x0, z0, x1, z1 in HOME]


def deck(seed=0, detail=1.0, level=0, rows=(), home=None):
    """One deck of a station, built: the core's on 0, and whatever modules there are."""
    inn = Decks("genome", f"genome-{seed}-{level}", detail)
    inn.home = home
    if level == 0:
        _core_rooms(inn)
    some = [m for m in (rules.Module(*r) for r in rows) if m.done and m.y == level]
    at = {m.at: m for m in some if m.walk}
    doors = {(rules._door_onto(None, m), m.turn): m for m in some if not m.walk}
    ways = {}
    for c, m in at.items():  # its room, and ways out to the edge of its cell
        sort, half, high, windows = ROOM[m.kind]
        x, z = c[0] * CELL, c[2] * CELL - END
        open_ = [t for t, (dx, dz) in enumerate(rules.WAYS)
                 if (c[0] + dx, c[1], c[2] + dz) in at or (c, t) in doors or rules.PORTS.get(c) == (c[0] + dx, c[1],
                                                                                                    c[2] + dz)]
        look = [q for t, q in enumerate("nwse") if t not in open_] if windows else ()
        name = f"{m.kind} {c[0]} {c[2]}"
        if m.kind == "hab":
            _homes(inn, x, z, half, high, open_, name)
        else:
            inn.room(sort, x - half, z - half, x + half, z + half, high, look, name)
        middle = inn.rooms[-1] if m.kind != "hab" else inn.room_of(name)
        for t in open_:
            dx, dz = rules.WAYS[t]
            if half > 15:
                ways[c, t] = middle
                if m.kind == "hab":
                    ways[c, t] = inn.room_of(f"{name} {t}")
                continue
            a, b, w = half + 0.5, 19.7, WAY
            r = (x - w, z + dz * a, x + w, z + dz * b) if dz else (x + dx * a, z - w, x + dx * b, z + w)
            ways[c, t] = inn.room("corridor", *r, 2.8, "we" if dz else "ns", f"{name} {t}")
            inn.door(middle, ways[c, t], 3.0, 2.5, open_=True)
    for (c, t), r in ways.items():
        dx, dz = rules.WAYS[t]
        n = c[0] + dx, c[1], c[2] + dz
        if t in (0, 1) and n in at:
            inn.door(r, ways[n, (t + 2) % 4], 3.0, 2.5, c[0] * CELL if dz else c[2] * CELL - END, open_=True)
        elif rules.PORTS.get(c) == n:
            inn.door(r, inn.room_of({(3, 0, 0): "starboard", (-3, 0, 0): "port", (0, 0, -2): "aft"}[c]), 3.0, 2.5,
                     c[0] * CELL if dz else c[2] * CELL - END, open_=True)
    for (c, t), m in doors.items():
        dx, dz = rules.WAYS[t]
        x, z = m.x * CELL, m.z * CELL - END
        a, b = -19.4, -11.0
        r = (x - 4.4, z + dz * a, x + 4.4, z + dz * b) if dz else (x + dx * a, z - 4.4, x + dx * b, z + 4.4)
        r = inn.room("control", *r, 3.2, (), f"{m.kind} {m.x} {m.z}")
        near = ways.get((c, t)) or inn.room_of({(2, 0, 0): "starboard", (-2, 0, 0): "port", (0, 0, -1): "aft"}[c])
        inn.door(near, r, 2.0, 2.4, m.x * CELL if dz else m.z * CELL - END)
    return inn.build()


def _homes(inn, x, z, half, high, open_, name):
    """Four flats round a crossing."""
    mid = inn.room("corridor", x - 3, z - 3, x + 3, z + 3, high, (), name)
    for t, (dx, dz) in enumerate(rules.WAYS):
        a, b, w = 3.4, half, 3.0
        r = (x - w, z + dz * a, x + w, z + dz * b) if dz else (x + dx * a, z - w, x + dx * b, z + w)
        side = "nwse"[t]
        arm = inn.room("corridor", *r, high, () if t in open_ else (side, ), f"{name} {t}")
        inn.door(mid, arm, 5.0, 2.9, open_=True)
        if not dx:  # (the flats' doors are off these two)
            for q in (-1, 1):
                f = inn.room("quarters", x + q * 3.4, z + dz * 3.4, x + q * half, z + dz * half, high - 0.4,
                             ("e" if q > 0 else "w", "s" if dz > 0 else "n"), f"{name} flat {t}{q}")
                inn.door(arm, f, 1.4, at=z + dz * 9.0)


def _core_rooms(inn):
    e = -END
    w, h, d = stations.KINDS["genome"][1]
    bay = inn.room("bay", -w / 2 + 1, -d, w / 2 - 1, -1.5, high=h, name="bay")
    hall = inn.room("hall", -14, 5.0 + e, 14, -d - 0.6, 9.0, name="hall")
    inn.door(bay, hall, *stations.GATE, at=0.0, open_=True)
    mid = inn.room("corridor", -14, -4 + e, 14, 4.4 + e, 5.0, (), "crossing")
    inn.door(hall, mid, 8.0, 4.4, 0.0, True)
    for x, name in ((1, "starboard"), (-1, "port")):
        r = inn.room("corridor", x * 14.6, -4 + e, x * 99.6, 4.4 + e, 4.0, (), name)
        inn.door(mid, r, 6.0, 3.6, e, True)
    aft = inn.room("corridor", -3, -59.6 + e, 3, -4.6 + e, 3.6, (), "aft")
    inn.door(mid, aft, 4.0, 3.2, 0.0, True)
    mall = inn.room("mall", 14.6, 12.0 + e, 43.0, 40.4 + e, 6.0, (), "mall")
    inn.door(hall, mall, 4.0, 3.4, 26.2 + e, True)
    bar = inn.room("bar", -34.0, 24.0 + e, -14.6, 40.4 + e, 4.6, (), "bar")
    inn.door(hall, bar, 2.8)
    office = inn.room("office", -26.0, 14.4 + e, -14.6, 23.4 + e, 3.4, (), "office")
    inn.door(hall, office)
    clinic = inn.room("medbay", -38.0, 5.2 + e, -26.6, 23.4 + e, 3.4, (), "clinic")
    inn.door(inn.room_of("port"), clinic, at=-32.0)
    shop = inn.room("workshop", 18.0, -14.0 + e, 32.0, -4.6 + e, 3.6, (), "workshop")
    inn.door(inn.room_of("starboard"), shop, at=25.0)
    lift = inn.room("lift", -13.0, -13.6 + e, -4.0, -4.6 + e, 3.8, (), "lift")
    inn.door(mid, lift, 2.6, at=-8.5, open_=True)
    # the apartment, and where it's all run from
    rooms = [inn.room("home", *r, 3.4, look, name) for r, look, name in
             zip(home_rooms(), ("n", "ne", "e"), ("home", "home bedroom", "home bathroom"))]
    inn.door(aft, rooms[0], 1.6, at=-25.5 + e)
    inn.door(rooms[0], rooms[1], 1.3, at=-30.0 + e)
    inn.door(rooms[1], rooms[2], 1.2, at=24.4)
    c = inn.room("bridge", -24.0, -36.0 + e, -3.8, -16.0 + e, 5.0, ("w", ), "command")
    inn.door(aft, c, 2.2, at=-25.5 + e)


__all__ = ["HOME", "ROOM", "YARD", "Piece", "build", "deck", "deck_frame", "home_clear", "home_rooms", "joint",
           "joints", "module",
           "place_of"]
