"""The fun hall, through the hub's game room: an arcade on three floors round an open middle, with a bouncy castle in
it, and a tower of nets, ladders and tubes to crawl through, with slides, and a pit full of balls. Nothing is drawn or
loaded here, and nobody walks (fun.py has them do that).

    h = Hall()
    h.solid, h.lamps                          # as house.House has them
    h.hard                                    # [physics.Box]: what's solid in it
    h.ladders, h.slides, h.nets               # what's climbed by walking at it, gone down, and held on to
    h.signs                                   # [(words, matrix, wide, high, colour)]: what shines

Metres, +Y up, in the house's own axes: the way in is at DOOR, on the hall's west (-x) side.
"""
import math

import numpy as np

from andopy_gui import physics
from andopy_gui.hub import midway, upright
from procibattle.hifi.geo import Solid, place

X0, X1, Z0, Z1 = 12.3, 36.3, -20.4, -4.4                 # its walls
UP, ROOF = 3.6, 10.8                                     # from one floor to the next, and to the roof
WEST, NORTH, SOUTH, EAST = 17.0, -16.0, -8.0, 27.3       # the open middle: its sides, and where the balconies end
DOOR = (-8.4, 1.6, 2.45)                                 # the way in: its middle (z), how wide and high
STAIRS = ((22.6, 0.0, NORTH, NORTH + 1.8), (22.6, UP, SOUTH, SOUTH + 1.8))   # each goes up to WEST: x, y, z from, to
STEPS = 20

CELL, LEVEL = 1.35, 1.3                                  # the tower's cages: how wide, how high
TOWER = (X1 - 6 * CELL, -12.3)                           # its corner, at the front: columns go +x, rows -z
PIT = (29.3, 32.7, -11.6, -8.4)                          # the balls': x from, to, z from, to
RIM = 0.70                                               # how high its sides are
BED = 0.30                                               # and the balls that are only there to be seen
BALL = 0.10                                              # one's radius
CASTLE = (23.2, 27.4, -12.9, -8.7)                       # the bouncy one
FLAT = 0.45                                              # how high it's bounced on
NOOK = (15.1, -17.55, 2.6)                               # a corner of the top floor, behind a partition: it ends at
                                                         # that x and stands at that z; and how high it is
SCREEN = (4.8, 2.7)                                      # the big one on the wall
CABINETS = tuple(((X0 + 0.45, UP, -6.9 - 1.15 * i), 90, c) for i, c in enumerate((      # hub.arcade's, up the stairs
    (0.42, 0.24, 0.05), (0.09, 0.22, 0.44), (0.05, 0.32, 0.16), (0.34, 0.08, 0.34), (0.46, 0.10, 0.14),
    (0.14, 0.10, 0.46), (0.04, 0.32, 0.36), (0.44, 0.18, 0.04), (0.10, 0.36, 0.10), (0.36, 0.30, 0.04))))

CARPET, WALL, TRIM = ("cloth", (0.095, 0.065, 0.210)), ("paint", (0.24, 0.15, 0.40)), ("paint", (0.20, 0.12, 0.34))
DARK, STEEL = ("composite", (0.06, 0.05, 0.09)), ("metal", (0.62, 0.64, 0.70))
NEON = ((1.0, 0.16, 0.62), (0.10, 0.85, 1.0), (1.0, 0.80, 0.10), (0.35, 1.0, 0.30), (0.62, 0.30, 1.0))
FOAM = ((0.80, 0.08, 0.10), (0.05, 0.28, 0.72), (0.90, 0.66, 0.05), (0.06, 0.50, 0.18), (0.42, 0.12, 0.60))
WHITE = (0.86, 0.86, 0.84)


def _foam(i):
    return "rubber", FOAM[i % len(FOAM)]


def _lit(i, much=1.6):
    return "lit", NEON[i % len(NEON)], much


class Ladder:
    """Rungs from y0 to y1, at (x, z); way: the way you face, going up it (x, z)."""

    def __init__(self, x, z, way, y0, y1):
        self.x, self.z, self.way, self.y0, self.y1 = x, z, np.array(way, float), y0, y1

    def at(self, p):
        """Whether feet there are on it, or could step on to it."""
        d = np.array((p[0] - self.x, p[2] - self.z))
        far, aside = float(-d @ self.way), abs(float(d @ (self.way[1], -self.way[0])))
        return -0.12 < far < 0.62 and aside < 0.58 and self.y0 - 0.15 < p[1] < self.y1 + 0.05


class Slide:
    """The way down one: points along the middle of its floor. long: how far each is from the top."""

    def __init__(self, path):
        self.path = np.asarray(path, float)
        self.long = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(self.path, axis=0), axis=1))])

    def at(self, s):
        """(the place so far down it, the way it goes there)."""
        s = min(max(s, 0.0), self.long[-1])
        p = np.array([np.interp(s, self.long, self.path[:, k]) for k in range(3)])
        i = min(max(int(np.searchsorted(self.long, s)), 1), len(self.long) - 1)
        way = self.path[i] - self.path[i - 1]
        return p, way / np.linalg.norm(way)


class Hall:
    """See the module's doc."""

    def __init__(self):
        self.solid, self.hard, self.lamps, self.signs = Solid(), [], [], []
        self.ladders, self.slides, self.nets = [], [], []
        self.rng = np.random.default_rng(11)
        self._shell()
        self._floors()
        self._stairs()
        self._tower()
        self._pit()
        self._castle()
        self._cabinets()
        self._nook()
        self.midway = midway.Midway(self)                # the games

    # ------------------------------------------------------------------ what it's made with
    def box(self, size, look, at, bevel=0.0, matrix=None, seen=True):
        """A box that's solid."""
        if seen:
            self.solid.box(size, look, bevel, at, matrix=matrix)
        m = place(at) if matrix is None else matrix @ place(at)
        self.hard.append(physics.Box(size, m))

    def span(self, x0, x1, y0, y1, z0, z1, look, bevel=0.0, seen=True):
        self.box((x1 - x0, y1 - y0, z1 - z0), look, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), bevel, None, seen)

    def rail(self, a, b, y):
        """A rail to lean on from a to b (x, z), on a floor at y: posts, and rods between."""
        s, (a, b) = self.solid, (np.array(a, float), np.array(b, float))
        long = float(np.linalg.norm(b - a))
        m = place((a[0], y, a[1]), math.degrees(math.atan2(-(b - a)[1], (b - a)[0])))
        n = max(1, round(long / 1.5))
        s.boxes([(long * i / n, 0.52, 0) for i in range(n + 1)], [(0.05, 1.04, 0.05)] * (n + 1), STEEL, 0.008, matrix=m)
        for y in (0.22, 0.38, 0.54, 0.70, 0.86):
            s.tube([(m @ (x, y, 0, 1))[:3] for x in (0, long)], 0.009, STEEL, 6)
        s.tube([(m @ (x, 1.06, 0, 1))[:3] for x in (0, long)], 0.032, STEEL, 12)
        s.tube([(m @ (x, 0.06, 0.03, 1))[:3] for x in (0.03, long - 0.03)], 0.012, _lit(1), 6)
        self.box((long, 1.09, 0.06), None, (long / 2, 0.545, 0), matrix=m, seen=False)

    def _patterned(self, x0, x1, z0, z1, y):
        """A carpet's bright squiggles, as every arcade's has."""
        s, rng = self.solid, self.rng
        for _ in range(int((x1 - x0) * (z1 - z0) * 0.75)):
            p, i = np.array((rng.uniform(x0 + 0.4, x1 - 0.4), rng.uniform(z0 + 0.4, z1 - 0.4))), int(rng.integers(5))
            look, kind = ("cloth", tuple(0.75 * c for c in NEON[i])), rng.integers(4)
            turn = rng.uniform(0, 2 * math.pi)
            c, k = math.cos(turn), math.sin(turn)

            def at(u, v):
                return p[0] + c * u - k * v, y + 0.004, p[1] + k * u + c * v
            if kind == 0:                                # a squiggle
                t, w = np.linspace(-0.28, 0.28, 9), 0.022
                a = [(u, 0.075 * math.sin(u * 22)) for u in t]
                s.quads([[at(u0, v0 - w), at(u1, v1 - w), at(u1, v1 + w), at(u0, v0 + w)]
                         for (u0, v0), (u1, v1) in zip(a, a[1:])], look)
            elif kind == 1:
                s.disc(0.11, look, at(0, 0), sides=14, hole=0.07)
            elif kind == 2:
                s.quads([[at(-0.10, -0.06), at(0.10, -0.06), at(0, 0.12), at(0, 0.12)]], look)
            else:
                s.quads([[at(x - 0.03, -0.03), at(x + 0.03, -0.03), at(x + 0.03, 0.03), at(x - 0.03, 0.03)]
                         for x in (-0.12, 0.0, 0.12)], look)

    # ------------------------------------------------------------------ the building
    def _shell(self):
        s = self.solid
        z, w, h = DOOR
        for a, b, y in ((Z0 - 0.3, z - w / 2, -0.1), (z + w / 2, Z1 + 0.3, -0.1), (z - w / 2, z + w / 2, h)):
            self.span(X0 - 0.36, X0, y, ROOF, a, b, WALL)     # (into the game room's: no crack)
        self.span(X1, X1 + 0.3, 0.0, ROOF, Z0 - 0.3, Z1 + 0.3, WALL)
        self.span(X0, X1, 0.0, ROOF, Z0 - 0.3, Z0, WALL)
        self.span(X0, X1, 0.0, ROOF, Z1, Z1 + 0.3, WALL)
        self.span(X0 - 0.3, X1 + 0.3, ROOF, ROOF + 0.2, Z0 - 0.3, Z1 + 0.3, DARK)
        for i in range(1, 6):                            # beams under the roof, each with a line of light
            x = X0 + (X1 - X0) * i / 6
            s.box((0.22, 0.34, Z1 - Z0), TRIM, 0.02, (x, ROOF - 0.17, (Z0 + Z1) / 2))
            s.box((0.06, 0.03, Z1 - Z0 - 1.0), _lit(i, 2.2), 0, (x, ROOF - 0.35, (Z0 + Z1) / 2))
        for f in range(3):                               # neon round the walls
            for k, y in enumerate((2.75, 2.9)):
                at, d = f * UP + y, 0.05
                look = _lit(f * 2 + k)
                s.tube([(X0 + d, at, z + w / 2 + 0.3 if f == 0 else Z1 - d), (X0 + d, at, Z1 - d), (X1 - d, at, Z1 - d),
                        (X1 - d, at, Z0 + d), (X0 + d, at, Z0 + d),
                        (X0 + d, at, z - w / 2 - 0.3 if f == 0 else Z1 - d)], 0.022, look, 6)
        s.box((X1 - X0, 0.18, 0.05), TRIM, 0.01, ((X0 + X1) / 2, 0.09, Z1 - 0.02))
        s.box((X1 - X0, 0.18, 0.05), TRIM, 0.01, ((X0 + X1) / 2, 0.09, Z0 + 0.02))
        w, h = SCREEN                                    # and a screen as wide as a car, seen from every floor
        self.screen = place((X1 - 0.12, 7.6, SOUTH - 0.2), -90)
        self.box((w + 0.24, h + 0.24, 0.12), DARK, (0, 0, -0.06), 0.03, matrix=self.screen)
        self.signs += [("THE FUN HALL", place((X0 + 0.09, 3.05, DOOR[0]), 90), 2.05, 0.29, NEON[0]),
                       ("THE FUN HALL", place((11.68, 2.76, DOOR[0]), -90), 1.9, 0.27, NEON[0])]

    def _floors(self):
        s = self.solid
        self.span(X0 - 0.48, X1 + 0.1, -0.12, 0.0, Z0 - 0.1, Z1 + 0.1, CARPET)
        self._patterned(X0, X1, Z0, Z1, 0.0)
        self.solid.box((0.5, 0.08, DOOR[1] + 0.3), DARK, 0, (X0 - 0.55, -0.05, DOOR[0]))      # (where two floors meet)
        for f in (1, 2):
            y = f * UP
            strips = [(X0, WEST, Z0, Z1), (WEST, EAST, Z0, NORTH)] + ([(WEST, EAST, SOUTH, Z1)] if f == 1 else [])
            for x0, x1, z0, z1 in strips:
                self.span(x0, x1, y - 0.25, y, z0, z1, CARPET)
                self._patterned(x0, x1, z0, z1, y)
                s.box((x1 - x0, 0.02, z1 - z0), ("composite", (0.20, 0.16, 0.28)), 0,
                      ((x0 + x1) / 2, y - 0.262, (z0 + z1) / 2))
                n, k = max(1, round((x1 - x0) / 3)), max(1, round((z1 - z0) / 3))
                for i in range(n):                       # lamps let into the ceiling under it
                    for j in range(k):
                        at = x0 + (x1 - x0) * (i + 0.5) / n, y - 0.275, z0 + (z1 - z0) * (j + 0.5) / k
                        s.disc(0.15, ("lit", (1.0, 0.86, 0.66), 2.4), at, (0, -1, 0), 18)
        edge = [(1, (WEST, NORTH + 1.8), (WEST, SOUTH)), (1, (WEST, NORTH), (EAST, NORTH)),
                (1, (WEST, SOUTH), (EAST, SOUTH)), (1, (EAST, SOUTH), (EAST, Z1)),
                (1, (EAST, Z0), (EAST, -19.05)), (1, (EAST, -17.70), (EAST, NORTH)),
                (2, (WEST, NORTH), (WEST, SOUTH)), (2, (WEST, SOUTH + 1.8), (WEST, Z1)),
                (2, (WEST, NORTH), (EAST, NORTH)), (2, (EAST, Z0), (EAST, NORTH))]
        for f, a, b in edge:
            self.rail(a, b, f * UP)
            a, b = np.array(a), np.array(b)
            s.tube([(a[0], f * UP - 0.13, a[1]), (b[0], f * UP - 0.13, b[1])], 0.03, _lit(f + 1, 2.0), 6)
        for x, z, top in ((WEST, NORTH, 2), (WEST, SOUTH, 2), (EAST, NORTH, 2), (EAST, SOUTH, 1), (22.1, NORTH, 2),
                          (22.1, SOUTH, 1)):             # what holds them up
            self.span(x - 0.16, x + 0.16, 0.0, top * UP - 0.25, z - 0.16, z + 0.16, TRIM, 0.03)
            for f in range(top):
                s.box((0.35, 0.05, 0.35), _lit(f), 0.01, (x, f * UP + 1.2, z))
        warm = (1.0, 0.82, 0.62)
        for f in (0, 1, 2):
            y = f * UP + 2.7
            for i, (x, z) in enumerate(((14.6, -18.2), (14.6, -12.4), (14.6, -6.4), (20.4, -18.2), (25.0, -18.2))):
                colour = tuple(4.6 * c * (0.75 + 0.35 * k) for c, k in zip(warm, NEON[(i + f) % 5]))
                self.lamps.append(((x, y, z), colour, 7.5))
            if f < 2:
                for i, x in enumerate((19.6, 24.6)):
                    colour = tuple(4.4 * c * (0.75 + 0.35 * k) for c, k in zip(warm, NEON[(i + 3) % 5]))
                    self.lamps.append(((x, y, -6.0), colour, 7.5))
        for x in (19.5, 24.5):                           # over the middle
            self.lamps.append(((x, 9.4, -12.0), (8.4, 7.8, 9.2), 14.0))
        for x, z in ((29.6, -6.4), (34.2, -7.2)):
            self.lamps.append(((x, 5.2, z), (6.0, 5.4, 5.8), 10.5))

    def _stairs(self):
        s = self.solid
        for x, y, z0, z1 in STAIRS:
            run, rise, zm = (x - WEST) / STEPS, UP / STEPS, (z0 + z1) / 2
            for i in range(STEPS):
                at, top = x - (i + 0.5) * run, y + (i + 1) * rise
                self.box((run + 0.02, 0.20, z1 - z0), TRIM, (at, top - 0.10, zm))
                s.box((0.03, 0.02, z1 - z0 - 0.1), _lit(i // 4), 0, (at + run / 2, top - 0.02, zm))
            slope = math.degrees(math.atan2(UP, x - WEST))
            long = math.hypot(UP, x - WEST)
            for z in (z0 + 0.03, z1 - 0.03):
                m = place(((x + WEST) / 2, y + UP / 2, z), roll=-slope)
                s.box((long, 0.30, 0.05), DARK, 0.01, (0, 0.0, 0), matrix=m)
                self.box((long, 0.06, 0.06), STEEL, (0, 1.05, 0), 0.02, matrix=m)
                self.box((long, 0.80, 0.03), None, (0, 0.60, 0), matrix=m, seen=False)
                s.boxes([(long * (i / 6 - 0.5) * 0.98, 0.55, 0) for i in range(7)], [(0.04, 1.0, 0.04)] * 7, STEEL,
                        0.006, matrix=m)

    # ------------------------------------------------------------------ the tower
    def cell(self, i, j, k):
        """A cage's middle, on its floor."""
        return TOWER[0] + (i + 0.5) * CELL, k * LEVEL, TOWER[1] - (j + 0.5) * CELL

    def _tower(self):
        """Cages, by column, row and level. Where two are next to each other you can go from one to the other."""
        cells = {(0, 0, 0), (0, 1, 0), (1, 1, 0), (2, 1, 0), (2, 2, 0), (2, 3, 0), (1, 2, 0),
                 (2, 3, 1), (2, 4, 1), (3, 4, 1), (4, 4, 1), (4, 3, 1), (5, 3, 1), (5, 2, 1), (5, 1, 1), (5, 0, 1),
                 (4, 2, 1),
                 (4, 1, 2), (4, 2, 2), (3, 1, 2), (3, 2, 2), (2, 2, 2), (1, 2, 2), (0, 2, 2), (0, 0, 2), (1, 0, 2),
                 (0, 4, 3), (1, 4, 3), (2, 4, 3), (2, 3, 3), (3, 3, 3), (4, 3, 3), (4, 2, 3), (4, 1, 3), (4, 0, 3),
                 (1, 5, 3)}
        # each ladder: the cage it starts in, and the way up it faces (column, row): the one over it has half a floor
        up = {(2, 3, 0): (0, 1), (4, 2, 1): (0, -1), (1, 0, 2): (1, 0)}
        cells |= {(i, j, k + 1) for i, j, k in up} | {(2, 0, 3), (3, 0, 3)}
        doors = {((0, 0, 0), (0, -1)): "in", ((5, 0, 1), (0, -1)): "slide", ((4, 0, 3), (0, -1)): "slide",
                 ((0, 0, 2), (-1, 0)): "tube", ((0, 2, 2), (-1, 0)): "tube", ((0, 4, 3), (-1, 0)): "tube"}
        s, half, thick = self.solid, CELL / 2, 0.08
        posts = {}
        for i, j, k in sorted(cells):
            x, y, z = self.cell(i, j, k)
            below = (i, j, k - 1)
            look = _foam(i + 2 * j + k)
            if below in up:                              # a floor with a hole in it, that a ladder comes up through
                dx, dz = up[below][0], -up[below][1]
                at = x + dx * half * 0.68, z + dz * half * 0.68
                size = (CELL * (0.32 if dx else 1.0), thick, CELL * (0.32 if dz else 1.0))
                self.box(size, look, (at[0], y - thick / 2, at[1]), 0.02)
                edge = x + dx * half * 0.36, z + dz * half * 0.36
                self._ladder(edge, (dx, dz), y - LEVEL, y)
            elif k:
                self.box((CELL, thick, CELL), look, (x, y - thick / 2, z), 0.0)
                s.box((CELL - 0.1, 0.012, CELL - 0.1), _foam(i + 2 * j + k + 1), 0.004, (x, y + 0.002, z))
            else:
                s.box((CELL - 0.02, 0.03, CELL - 0.02), look, 0.008, (x, 0.012, z))
            if (i, j, k + 1) not in cells:               # a net over its top
                self._net((x, y + LEVEL - 0.04, z), (CELL, 0, CELL))
            for dx, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                side, dz = (i + dx, j + dj, k), -dj
                at = (x + dx * half, y + LEVEL / 2, z + dz * half)
                kind = doors.get(((i, j, k), (dx, dj)))
                if side in cells:
                    continue
                if kind == "tube":
                    self._gate(at, dx, dz)
                elif kind is None:
                    self._net(at, (0, LEVEL, CELL) if dx else (CELL, LEVEL, 0))
            for a in (0, 1):
                for b in (0, 1):
                    key = i + a, j + b
                    lo, hi = posts.get(key, (k, k + 1))
                    posts[key] = min(lo, k), max(hi, k + 1)
            for q in (0, 1):                             # pads along its edges
                e = y + (LEVEL if q else 0.0) - 0.04
                for a in (-1, 1):
                    s.tube([(x - half, e, z + a * half), (x + half, e, z + a * half)], 0.045, _foam(k + q), 8)
                    s.tube([(x + a * half, e, z - half), (x + a * half, e, z + half)], 0.045, _foam(k + q), 8)
        for (i, j), (lo, hi) in posts.items():
            x, z = TOWER[0] + i * CELL, TOWER[1] - j * CELL
            x, z = min(x, X1 - 0.07), max(z, Z0 + 0.07)
            s.tube([(x, 0, z), (x, hi * LEVEL, z)], 0.065, _foam(i + j), 12)
            s.ball(0.085, _foam(i + j + 1), (x, hi * LEVEL, z), 6, 12)
            self.box((0.10, hi * LEVEL, 0.10), None, (x, hi * LEVEL / 2, z), seen=False)
        # the tubes: one outside its west side, from cage to cage; and one from the balcony into its top
        x, y, z = self.cell(0, 0, 2)
        z2 = self.cell(0, 2, 2)[2]
        out, r = TOWER[0], 0.54
        mid = y + r
        self._tube([(out, mid, z), (out - 0.5, mid, z), (out - 1.05, mid, z - 0.42), (out - 1.2, mid, z - 1.0),
                    (out - 1.2, mid, z2 + 1.0), (out - 1.05, mid, z2 + 0.42), (out - 0.5, mid, z2),
                    (out, mid, z2)], r, 0)
        x, y, z = self.cell(0, 4, 3)
        self._tube([(EAST - 1.3, UP + r, z), (EAST - 0.6, UP + r + 0.09, z), (EAST + 0.3, UP + r + 0.20, z),
                    (out, y + r, z)], r, 2)
        # and the slides: one straight down to a mat, and one that winds down into the balls
        x, y, z = self.cell(5, 0, 1)
        z = TOWER[1]
        self._slide([(x, y, z), (x, y - 0.02, z + 0.35), (x, 0.32, z + 2.55), (x, 0.14, z + 3.1), (x, 0.12, z + 3.5)],
                    3, 0.40)
        self.span(x - 0.62, min(x + 0.62, X1), 0.0, 0.10, z + 3.45, z + 5.0, _foam(1), 0.03)
        x, y, z = self.cell(4, 0, 3)
        r, zc, xc = 1.15, -10.60, x - 1.15
        path = [(x, y, TOWER[1]), (x, y - 0.03, TOWER[1] + 0.4)]
        a = np.radians(np.linspace(0, 450, 46))
        low = 0.86
        for q in a:
            t = q / a[-1]
            path.append((xc + r * math.cos(q), y - 0.40 + (low - y + 0.40) * t, zc + r * math.sin(q)))
        path += [(xc - 0.35, low - 0.05, zc + r), (xc - 0.75, low - 0.08, zc + r)]
        self._slide(path, 0, 0.42)
        self.span(xc - 0.07, xc + 0.07, 0.0, y - 0.3, zc - 0.07, zc + 0.07, STEEL, 0.02)
        s.lathe([(0.0, 0.42), (0.34, 0.10), (0.36, 0.0), (0.0, 0.0)], _foam(2), 20, place((xc, y - 0.3, zc)))
        for i, j, k, c in ((1, 1, 0, 0), (3, 4, 1, 1), (3, 2, 2, 2), (2, 3, 3, 3), (5, 2, 1, 4), (4, 1, 3, 0)):
            x, y, z = self.cell(i, j, k)
            self.lamps.append(((x, y + 1.05, z), tuple(1.4 + 1.1 * q for q in NEON[c]), 4.6))
        x, _, z = self.cell(0, 0, 0)
        self.signs += [("CLIMB IN", place((x, LEVEL + 0.24, TOWER[1] + 0.10)), 1.25, 0.24, NEON[3]),
                       ("BALL PIT", place(((PIT[0] + PIT[1]) / 2, 0.36, PIT[3] + 0.262)), 1.5, 0.36, NEON[2])]

    def _net(self, at, size):
        """A net: strings, that hands can hold on to."""
        at, size = np.array(at, float), np.array(size, float)
        flat = int(np.argmin(size))
        u, v = [k for k in range(3) if k != flat]
        q, thin = [], 0.005
        for a, b in ((u, v), (v, u)):
            n = max(1, round(size[a] / 0.115))
            for i in range(n + 1):
                c = at.copy()
                c[a] += size[a] * (i / n - 0.5)
                e, w = np.zeros(3), np.zeros(3)
                e[b], w[a] = size[b] / 2, thin
                q.append([c - e - w, c + e - w, c + e + w, c - e + w])
        self.solid.quads(q, ("cloth", (0.10, 0.10, 0.13)))
        size[flat] = 0.03
        self.box(tuple(size), None, tuple(at), seen=False)
        self.nets.append((at - size / 2, at + size / 2))

    def _gate(self, at, dx, dz):
        """A panel with a round way through it, for a tube."""
        m = place((at[0], at[1] - LEVEL / 2, at[2]), 90 if dx else 0)
        r, k = 0.54, 16
        a = np.linspace(0, 2 * math.pi, 4 * k + 1)
        ring = [(math.cos(q) * r, r + math.sin(q) * r) for q in a]
        edge = []
        for q in a:
            c, e = math.cos(q), math.sin(q)
            t = min((CELL / 2) / max(abs(c), 1e-6), ((LEVEL - r) if e > 0 else r) / max(abs(e), 1e-6))
            edge.append((c * t, r + e * t))
        look = _foam(4)
        self.solid.quads([[(m @ (*p, 0.0, 1.0))[:3] for p in (edge[i], edge[i + 1], ring[i + 1], ring[i])]
                          for i in range(4 * k)], look)
        for e in (-1, 1):
            self.box((CELL / 2 - 0.50, LEVEL, 0.05), None, (e * (CELL / 4 + 0.25), LEVEL / 2, 0), matrix=m, seen=False)
        self.box((CELL, LEVEL - 2 * r, 0.05), None, (0, r + LEVEL / 2, 0), matrix=m, seen=False)

    def _ladder(self, at, way, y0, y1):
        """Rungs before the edge of the floor it goes up to. way: (x, z), facing it."""
        x, z = at
        side = np.array((way[1], 0.0, -way[0]), float)
        out = np.array((-way[0], 0.0, -way[1]), float) * 0.07
        mid = np.array((x, 0.0, z)) + out
        for e in (-1, 1):
            p = mid + side * 0.40 * e
            self.solid.tube([p + (0, y0, 0), p + (0, y1 + 0.02, 0)], 0.028, _foam(2), 10)
        n = 4
        for i in range(n):
            y = y0 + (i + 1) * (y1 - y0) / n - 0.05
            self.solid.tube([mid + side * -0.40 + (0, y, 0), mid + side * 0.40 + (0, y, 0)], 0.024, _foam(0), 10)
            c = mid + (0, y, 0)
            size = np.abs(side) * 0.80 + 0.042 * (1 - np.abs(side))
            self.box(tuple(size), None, tuple(c), seen=False)
        self.ladders.append(Ladder(x, z, way, y0, y1))

    def _tube(self, path, r, colour):
        """A tube to crawl through: its floor's flat enough to go along. Every third piece of it is a net."""
        path = np.asarray(path, float)
        for n, (a, b) in enumerate(zip(path, path[1:])):
            d = b - a
            long, flat = float(np.linalg.norm(d)), math.hypot(d[0], d[2])
            if n % 3 == 1:
                self._sleeve(a, b, r)
            else:
                self.solid.tube([a, b], r, ("composite", FOAM[(colour + n) % 5]), 24)
            m = place((a + b) / 2, math.degrees(math.atan2(d[0], d[2])), -math.degrees(math.atan2(d[1], flat)))
            wide = 2 * r * math.tan(math.pi / 8)
            for i in range(8):
                q = m @ place(roll=45 * i) @ place((0, -r - 0.02, 0))
                self.hard.append(physics.Box((wide + 0.04, 0.05, long + 0.05), q))
        for b, way in zip(path, np.gradient(path, axis=0)):       # and a ring round each joint
            way /= np.linalg.norm(way)
            u = np.cross((0, 1, 0), way)
            u /= np.linalg.norm(u)
            v = np.cross(way, u)
            t = np.linspace(0, 2 * math.pi, 25)[:-1]
            self.solid.tube([np.array(b) + (u * math.cos(q) + v * math.sin(q)) * (r + 0.02) for q in t], 0.035,
                            _foam(2), 8, closed=True)

    def _sleeve(self, a, b, r):
        """A piece of tube that's a net, but for its floor."""
        s, d = self.solid, b - a
        long = float(np.linalg.norm(d))
        d = d / long
        u = np.cross((0, 1, 0), d)
        u /= np.linalg.norm(u)
        v = np.cross(d, u)
        look = "cloth", (0.10, 0.10, 0.13)
        for q in np.linspace(0, 2 * math.pi, 21)[:-1]:
            k = u * math.cos(q) + v * math.sin(q)
            s.tube([a + k * r, b + k * r], 0.007, look, 5)
        n = max(2, round(long / 0.13))
        t = np.linspace(0, 2 * math.pi, 21)[:-1]
        for i in range(1, n):
            s.tube([a + d * long * i / n + (u * math.cos(q) + v * math.sin(q)) * r for q in t], 0.007, look, 5,
                   closed=True)
        t = np.linspace(-2.30, -0.84, 9)                 # (its foot, that you crawl on)
        s.grid(np.array([[e + (u * math.cos(q) + v * math.sin(q)) * (r - 0.004) for q in t] for e in (a, b)]),
               _foam(1))
        s.grid(np.array([[e + (u * math.cos(q) + v * math.sin(q)) * (r + 0.004) for q in t[::-1]] for e in (a, b)]),
               _foam(1))

    def _slide(self, path, colour, half):
        """A trough down along a path."""
        path = np.asarray(path, float)
        way = np.gradient(path, axis=0)
        side = np.stack([way[:, 2], np.zeros(len(way)), -way[:, 0]], 1)
        side /= np.linalg.norm(side, axis=1)[:, None]
        up = np.array((0.0, 1.0, 0.0))
        shape = [(1.0, 0.34), (0.98, 0.20), (0.86, 0.06), (0.60, 0.0), (0.0, -0.01), (-0.60, 0.0), (-0.86, 0.06),
                 (-0.98, 0.20), (-1.0, 0.34)]
        look = ("composite", FOAM[colour % 5])
        rows = np.array([[p + e * half * u + up * v for u, v in shape] for p, e in zip(path, side)])
        self.solid.grid(rows, look, round_=False)
        self.solid.grid(rows - up * 0.03, look)
        for k in (0, -1):
            self.solid.tube(rows[:, k], 0.028, _foam(colour + 2), 8)
        for a, b in zip(path, path[1:]):                 # (balls roll down it, and hands find its edges)
            d = b - a
            long = float(np.linalg.norm(d))
            m = place((a + b) / 2, math.degrees(math.atan2(d[0], d[2])), -math.degrees(math.asin(d[1] / long)))
            self.hard.append(physics.Box((2 * half, 0.05, long + 0.04), m @ place((0, -0.04, 0))))
            for e in (-1, 1):
                self.hard.append(physics.Box((0.05, 0.34, long + 0.04), m @ place((e * half, 0.15, 0))))
        self.slides.append(Slide(path))

    def _pit(self):
        x0, x1, z0, z1 = PIT
        t = 0.25
        for n, (a, b, c, d) in enumerate(((x0 - t, x1 + t, z1, z1 + t), (x0 - t, x1 + t, z0 - t, z0),
                                          (x0 - t, x0, z0, z1), (x1, x1 + t, z0, z1))):
            self.span(a, b, 0.0, RIM, c, d, _foam(n), 0.06)
        for x, k in ((x0 - t - 0.42, 0), (x0, 1)):       # a step up to it, and one out of it
            self.span(x, x + 0.42, 0.0, 0.35, z1 - 1.3, z1 - 0.2, _foam(2 + k), 0.05)
        self.solid.box((x1 - x0, 0.02, z1 - z0), ("rubber", (0.05, 0.14, 0.34)), 0,
                       ((x0 + x1) / 2, 0.012, (z0 + z1) / 2))
        self.lamps.append((((x0 + x1) / 2 - 0.6, 3.0, z1 - 0.3), (4.4, 4.2, 4.0), 6.5))

    def _castle(self):
        """All but its floor, which gives: fun.py has that. Its way in is on the west."""
        s = self.solid
        x0, x1, z0, z1 = CASTLE
        r, red, gold = 0.17, ("rubber", FOAM[0]), ("rubber", FOAM[2])
        blue = "rubber", FOAM[1]
        self.span(x0, x1, 0.0, FLAT - 0.16, z0, z1, blue, 0.10)
        for i in range(4):                               # its walls: one long bolster on another
            y = FLAT + 0.12 + i * r * 1.75
            look = red if i % 2 else gold
            s.tube([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], r, look, 14)
        top = FLAT + 0.12 + 3 * r * 1.75 + r
        for a, b, c, d in ((x0, x1, z0 - r, z0 + r), (x0, x1, z1 - r, z1 + r), (x1 - r, x1 + r, z0, z1)):
            self.span(a, b, 0.0, top, c, d, None, seen=False)
        for (x, z), look in zip(((x0, z0), (x1, z0), (x1, z1), (x0, z1)), (red, gold, red, gold)):
            s.lathe([(0.0, 0.0), (0.36, 0.0), (0.42, 0.15), (0.42, 0.45), (0.38, 0.55), (0.42, 0.65), (0.42, 1.05),
                     (0.38, 1.15), (0.42, 1.25), (0.42, 1.65), (0.38, 1.75), (0.42, 1.85), (0.42, 2.25), (0.34, 2.4),
                     (0.0, 2.4)], look, 24, place((x, 0, z)), 60)
            s.lathe([(0.50, 2.36), (0.54, 2.44), (0.46, 2.52), (0.0, 3.45)], blue, 24, place((x, 0, z)), 60)
            s.ball(0.09, gold, (x, 3.47, z), 8, 12)
            self.box((0.66, 2.5, 0.66), None, (x, 1.25, z), seen=False)
        t = np.linspace(0, math.pi, 15)                  # an arch over the way in
        zm, wide = (z0 + z1) / 2, (z1 - z0) / 2 - 0.30
        s.tube([(x0, 2.05 + math.sin(q) * 0.95, zm - math.cos(q) * wide) for q in t], 0.24, gold, 16)
        for z in (z0, z1):                               # nets from its walls to over your head
            self._net(((x0 + x1) / 2, (top + 2.3) / 2, z), (x1 - x0 - 0.8, 2.3 - top, 0))
        self._net((x1, (top + 2.3) / 2, zm), (0, 2.3 - top, z1 - z0 - 0.8))
        self.span(x0 - 0.75, x0 - 0.02, 0.0, 0.24, zm - 1.1, zm + 1.1, red, 0.09)       # a step up to it
        self.lamps.append((((x0 + x1) / 2 - 0.6, 3.3, zm), (4.6, 4.2, 3.9), 6.5))
        self.signs.append(("BOUNCE", place((x0 - 0.262, 2.99, zm), -90), 0.95, 0.27, NEON[1]))

    def _cabinets(self):
        """A row of screen games along the first floor's wall."""
        for at, turn, colour in CABINETS:
            m = place(at, turn)
            self.solid.merge(upright.solid(colour), m)
            for y0, y1, z0, z1 in upright.HARD:
                self.box((upright.WIDE, y1 - y0, z1 - z0), None, (0, (y0 + y1) / 2, (z0 + z1) / 2), matrix=m,
                         seen=False)
        x, y, _ = CABINETS[0][0]
        z = (CABINETS[0][0][2] + CABINETS[-1][0][2]) / 2
        self.solid.box((0.10, 0.62, 3.5), DARK, 0.02, (X0 + 0.06, y + 2.42, z))
        self.signs.append(("SCREEN GAMES", place((X0 + 0.125, y + 2.42, z), 90), 3.1, 0.42, NEON[2]))

    def _nook(self):
        """The top floor's far corner, where nobody has put any games. It's damp in there."""
        s, (x, z, high), y = self.solid, NOOK, 2 * UP
        self.span(X0, x, y, y + high, z - 0.08, z + 0.08, WALL)
        s.box((x - X0 + 0.05, 0.09, 0.22), TRIM, 0.015, ((X0 + x) / 2 + 0.025, y + high, z))
        s.box((x - X0, 0.18, 0.20), TRIM, 0.01, ((X0 + x) / 2, y + 0.09, z))
        rng, n, side = np.random.default_rng(3), 0, 0.30
        at, tint = [], []
        for i in range(int((x + 0.6 - X0) / side)):      # tiles, that somebody has begun to lay
            for j in range(int((z - 0.10 - Z0) / side)):
                far = i * side - 1.9 + 0.5 * (j % 3)
                if far < 0 or rng.random() > far * 0.8:
                    at.append((X0 + (i + 0.5) * side, y + 0.004, Z0 + (j + 0.5) * side))
                    tint.append(np.array((0.55, 0.78, 0.76)) * rng.uniform(0.82, 1.08))
                    n += 1
        s.boxes(at, [(side - 0.012, 0.012, side - 0.012)] * n, ("shell", (1, 1, 1)), 0.0,
                tint=np.clip(np.array(tint), 0, 1))
        s.disc(0.42, ("glass", (0.20, 0.42, 0.42)), (X0 + 2.5, y + 0.013, Z0 + 1.6), sides=24)       # a puddle
        self.lamps.append(((X0 + 1.4, y + 1.5, Z0 + 0.9), (0.8, 4.2, 3.9), 6.0))

    # ------------------------------------------------------------------ on foot
    @staticmethod
    def through(x, z):
        """Whether that's in the hall, and not in the way to it."""
        return x > X0 - 0.15 and Z0 < z < Z1

    def spots(self, step):
        """Where eyes can be: over each of its floors."""
        out = [(x, 1.6, z) for x in np.arange(X0 + 0.4, X1 - 0.3, step) for z in np.arange(Z0 + 0.4, Z1 - 0.3, step)]
        for f in (1, 2):
            for x0, x1, z0, z1 in ((X0, WEST, Z0, Z1), (WEST, EAST, Z0, NORTH), (WEST, EAST, SOUTH, Z1))[:4 - f]:
                out += [(x, f * UP + 1.6, z) for x in np.arange(x0 + 0.4, x1 - 0.3, step)
                        for z in np.arange(z0 + 0.4, z1 - 0.3, step)]
        return out
