"""The house the hub is: a hall under a glass dome, a gallery with a portal for every world, a study with a computer, a
dressing room with a tall mirror, and two doorways of mist, that the armoury and the workshop are behind. Nothing is
drawn or loaded here.

    h = house.House(24)                       # for so many portals
    h.parts                                   # {"hall", "gallery", "study", "dressing", "games"}: a hifi Solid each
    h.lamps                                   # [(place, colour, reach)]
    h.arches                                  # [Arch]: where each portal is, and which way it faces
    h.walk((x, z), (dx, dz))                  # where feet get to: along walls and round furniture

Metres, +Y up, the floor at 0, the hall's middle at 0. The gallery is ahead (+z), the study on the left of somebody who
looks at it (+x), the dressing room on the right (-x), and the armoury behind them (-z). The game room, with its TV,
is through the study; and through that, the fun hall (playhall.py: parts["fun"], and house.fun).
"""
import math

import numpy as np

from procibattle.hifi import furnish
from procibattle.hifi.geo import Solid, place

from andopy_gui.hub import playhall, upright

R = 5.6                                                  # from the hall's middle to each of its eight walls
DOOR = (2.4, 2.9)                                        # how wide and high the ways out of it are
HIGH = 3.7                                               # the hall's walls; its dome's on top of them
GALLERY = (3.4, 4.0, 2.9)                                # half as wide, how high, how far from one portal to the next
STUDY = (R + 0.3, 11.7, 3.1, 3.1)                        # from x, to x, half as wide (z), high
PORTAL = (1.55, 2.45)                                    # a portal's opening
SIGN = (1.75, 0.30, 3.12)                                # the board over it: how wide and high, and its middle
HUNG = (2.64, 0.262)                                     # the study's, whose ceiling's low: its middle, how far out
MIRROR = (2.6, 2.35)                                     # the mirror: how wide and high
GLASS = -11.2                                            # and where (x)
DESK = (10.45, 0.0)                                      # the desk's middle (x, z): its user looks towards +x
GAME = (6.0, 11.7, -3.4, -9.9, 3.1)                      # the game room: x from and to, z from and to, how high
PASS = (8.85, 1.5, 2.45)                                 # the way into it: its middle (x), how wide and high
TV = (4.2, 1.72)                                         # its screen: how wide, and its middle's height
COUCH = (8.85, -6.45)                                    # and the couch before it (x, z)
ARCADES = (((6.45, 0, -4.00), 90, (0.16, 0.10, 0.42)), ((6.45, 0, -4.82), 90, (0.05, 0.30, 0.34)),
           ((6.45, 0, -5.64), 90, (0.45, 0.10, 0.10)), ((10.36, 0, -3.85), 180, (0.10, 0.20, 0.46)))     # and cabinets
SPARE = 0.28                                             # how near a wall you may come
CLOSE, NEXT = 0.22, 0.12                                 # a cabinet or the desk; and furniture, that's walked past
SLIDES = [math.radians(a * q) for a in (15, 30, 45, 60, 75, 85) for q in (1, -1)]       # how one goes round a thing

PLASTER, STONE = ("concrete", (0.72, 0.66, 0.57)), ("concrete", (0.46, 0.44, 0.43))
OAK, DARK = ("composite", (0.30, 0.18, 0.10)), ("composite", (0.13, 0.085, 0.06))
BRASS, SLATE = ("metal", (0.80, 0.60, 0.30)), ("concrete", (0.20, 0.23, 0.29))
WARM = ("lit", (1.0, 0.80, 0.52), 2.6)


class Arch:
    """A portal's place: the middle of its sill, the way it faces (the way out of it), and its number."""

    def __init__(self, at, yaw, n):
        self.at, self.yaw, self.n = np.array(at, float), yaw, n
        self.matrix = place(at, yaw)                     # its own +z comes out of it, +x to the left of who looks in

    def through(self, a, b):
        """Whether somebody who goes from a to b (x, z) walks into it."""
        back = np.linalg.inv(self.matrix)
        p, q = (back @ (x, 0.0, z, 1.0) for x, z in (a, b))
        return p[2] > 0.12 >= q[2] > -1.0 and abs(q[0]) < PORTAL[0] / 2


BELOW = Arch((playhall.X0 + 0.17, 0.0, -10.35), 90.0, -4)        # the fun hall's own, right by the way in
POOLS = Arch((playhall.X0 + 1.35, 2 * playhall.UP, playhall.Z0 + 0.17), 0.0, -7)     # and the one nobody tells you of
HOME = Arch(((R - 0.32) * math.sqrt(0.5), 0.0, (R - 0.32) * math.sqrt(0.5)), -135.0, -8)      # to your own home


def to_the_fun_hall(x, z):
    """Whether the fun hall's door can be seen from here: the game room, or the study, through its way there."""
    if x <= R:
        return False
    if z <= GAME[2] + 0.3:
        return True
    across = [x + (playhall.X0 - x) * (z - GAME[2]) / (z - q) for q in
              (playhall.DOOR[0] - playhall.DOOR[1] / 2, playhall.DOOR[0] + playhall.DOOR[1] / 2)]
    half = PASS[1] / 2 + 0.3                             # (and a little more: an eye's beside the head's middle)
    return min(across) < PASS[0] + half and max(across) > PASS[0] - half


def _wall(s, a, b, high, look, open_=None, thick=0.3, low=0.0):
    """A wall from a to b (x, z), with a skirting board and a rail, and a way through it: (how far along its middle is,
    0 to 1; how wide; how high)."""
    a, b = np.array(a, float), np.array(b, float)
    long = float(np.linalg.norm(b - a))
    yaw = math.degrees(math.atan2(-(b - a)[1], (b - a)[0]))
    m = place((a[0], low, a[1]), yaw)
    runs = [(0.0, long, 0.0)]
    if open_:
        mid, wide, tall = open_[0] * long, open_[1], open_[2]
        runs = [(0.0, mid - wide / 2, 0.0), (mid + wide / 2, long, 0.0)]
        s.box((wide, high - tall, thick), look, 0.0, (mid, (high + tall) / 2, 0), matrix=m)
    for x0, x1, _ in runs:
        if x1 - x0 > 0.02:
            w, x = x1 - x0, (x0 + x1) / 2
            s.box((w, high, thick), look, 0.0, (x, high / 2, 0), matrix=m)
            s.box((w, 0.16, thick + 0.05), OAK, 0.012, (x, 0.08, 0), matrix=m)
            s.box((w, 0.07, thick + 0.06), OAK, 0.012, (x, 1.02, 0), matrix=m)
    s.box((long, 0.12, thick + 0.10), OAK, 0.02, (long / 2, high - 0.06, 0), matrix=m)


def _doorway(s, m, wide, high, look=OAK, thick=0.42):
    """What's round a way through: posts and a lintel, brass at their joins."""
    for x in (-1, 1):
        s.box((0.20, high, thick), look, 0.02, (x * (wide / 2 + 0.08), high / 2, 0), matrix=m)
        s.box((0.26, 0.12, thick + 0.06), BRASS, 0.015, (x * (wide / 2 + 0.08), 0.06, 0), matrix=m)
    s.box((wide + 0.52, 0.24, thick + 0.04), look, 0.03, (0, high + 0.10, 0), matrix=m)
    s.box((wide + 0.40, 0.04, thick + 0.08), BRASS, 0.01, (0, high - 0.03, 0), matrix=m)


def _boards(s, x0, x1, z0, z1, look, along="z", wide=0.18, seed=1, ends=None):
    """A floor of boards, each its own shade. ends(u): where those at u (across them) begin and end, if that differs."""
    s.quads([[(x0, -0.026, z0), (x0, -0.026, z1), (x1, -0.026, z1), (x1, -0.026, z0)]], DARK)       # between them
    rng = np.random.default_rng(seed)
    at, sizes = [], []
    u0, u1, v0, v1 = (x0, x1, z0, z1) if along == "z" else (z0, z1, x0, x1)
    for i in range(int(math.ceil((u1 - u0) / wide))):
        u, v = u0 + (i + 0.5) * wide, v0 - rng.uniform(0, 1.8)
        lo, hi = ends(u) if ends else (v0, v1)
        while v < v1:
            long = rng.uniform(1.4, 2.4)
            a, b = max(v, lo), min(v + long, hi)
            if b - a > 0.02:
                at.append((u, -0.015, (a + b) / 2) if along == "z" else ((a + b) / 2, -0.015, u))
                sizes.append((wide - 0.006, 0.03, b - a - 0.006) if along == "z" else (b - a - 0.006, 0.03,
                                                                                        wide - 0.006))
            v += long
    shade = np.array(look[1])[None] * rng.uniform(0.78, 1.16, (len(at), 1))
    s.boxes(at, sizes, (look[0], (1, 1, 1)), 0.0, tint=np.clip(shade, 0, 1))


def _lantern(s, at, r=0.17):
    """A lamp on a chain."""
    x, y, z = at
    s.lathe([(0.0, -r * 1.1), (r * 0.7, -r * 0.8), (r, 0), (r * 0.72, r * 0.8), (0.0, r * 1.05)], WARM, 14,
            place((x, y, z)))
    s.lathe([(r * 0.8, r * 0.82), (r * 0.9, r * 0.9), (0.02, r * 1.6)], BRASS, 14, place((x, y, z)))
    s.tube([(x, y + r * 1.5, z), (x, y + r * 1.5 + 0.7, z)], 0.008, BRASS, 6)


def _sconce(s, m):
    """A lamp on a wall: m's +z comes out of it."""
    s.box((0.10, 0.26, 0.03), BRASS, 0.01, (0, 0, 0.015), matrix=m)
    s.tube([(m @ (0, -0.05, z, 1))[:3] for z in (0.02, 0.14)], 0.012, BRASS, 8)
    s.lathe([(0.03, -0.06), (0.075, 0.10), (0.068, 0.10), (0.0, 0.0)], WARM, 14, m @ place((0, 0, 0.15)))


def portal_frame(look=STONE, lamps=True):
    """An arch of stones round a portal: its sill's middle at 0, facing +z. lamps: one on the wall at each side."""
    s, (w, h) = Solid(), PORTAL
    r = w / 2
    for x in (-1, 1):
        for i in range(5):
            y0, y1 = (h - r) * i / 5, (h - r) * (i + 1) / 5
            s.box((0.30, y1 - y0 - 0.008, 0.34 + 0.03 * (i % 2)), look, 0.02, (x * (r + 0.13), (y0 + y1) / 2, 0.0))
    for i in range(9):
        a = math.radians(180 * (i + 0.5) / 9)
        m = place((math.cos(a) * (r + 0.13), h - r + math.sin(a) * (r + 0.13), 0), roll=math.degrees(a) - 90)
        s.box((0.33, 0.30, 0.42 if i == 4 else 0.34 + 0.03 * (i % 2)), look, 0.02, top=(1.12, 1.0), matrix=m)
    s.box((w + 0.9, 0.05, 0.62), look, 0.015, (0, 0.0, 0.10))
    s.box((w + 0.40, 0.04, 1.05), ("concrete", (0.05, 0.055, 0.08)), 0, (0, h + 0.055, -0.52))      # over its picture
    for x in (-1, 1) if lamps else ():
        _sconce(s, place((x * (r + 0.52), 1.75, 0.0)))
    return s


class House:
    """See the module's doc."""

    def __init__(self, portals=12):
        self.parts, self.lamps, self.arches, self._areas, self._things = {}, [], [], [], []
        self.portals = max(4, portals)
        self._hall()
        self._gallery()
        self._study()
        self._games()
        self._dressing()
        self.fun = playhall.Hall()
        self.parts["fun"] = self.fun.solid
        self.lamps += self.fun.lamps

    # ------------------------------------------------------------------ the rooms
    def _hall(self):
        s = self.parts["hall"] = Solid()
        half = R * math.tan(math.radians(22.5))
        corner = [(R * math.sin(math.radians(a)) + half * math.cos(math.radians(a)) * k,
                   R * math.cos(math.radians(a)) - half * math.sin(math.radians(a)) * k)
                  for a in range(0, 360, 45) for k in (-1, 1)]
        for i in range(8):
            a, b = corner[2 * i], corner[2 * i + 1]
            _wall(s, a, b, HIGH, PLASTER, (0.5, *DOOR) if i % 2 == 0 else None)
            angle = 45 * i
            m = place((R * math.sin(math.radians(angle)), 0, R * math.cos(math.radians(angle))), angle)
            if i % 2 == 0:
                _doorway(s, m, *DOOR)
            c = corner[2 * i + 1]                        # a post at each corner, up to the dome
            s.box((0.34, HIGH + 0.1, 0.34), OAK, 0.03, matrix=place((c[0], HIGH / 2, c[1]), angle + 22.5))
        slant = (R + 0.15) * math.sqrt(2)                # (cut to its eight sides, under their walls)
        _boards(s, -R, R, -R, R, OAK, ends=lambda u: (max(-R, abs(u) - slant), min(R, slant - abs(u))))
        s.disc(1.9, STONE, (0, 0.004, 0), sides=48, hole=1.75)              # a compass let into the floor
        for i in range(8):
            a, r = math.radians(45 * i), 1.7 if i % 2 == 0 else 1.0
            tip = np.array((math.sin(a) * r, 0.006, math.cos(a) * r))
            for q, look in ((-1, BRASS), (1, SLATE)):
                b = a + q * math.radians(22.5)
                side = np.array((math.sin(b) * 0.42, 0.006, math.cos(b) * 0.42))
                t = [(0, 0.006, 0), side, tip, tip] if q > 0 else [(0, 0.006, 0), tip, side, side]
                s.quads([t], look)
        # the dome: ribs, rings, and glass between
        far, top = R / math.cos(math.radians(22.5)) + 0.05, 3.1
        s.lathe([(far - 0.30, 0.0), (far + 0.1, 0.0), (far + 0.1, 0.22), (far - 0.30, 0.22), (far - 0.30, 0.0)], OAK, 8,
                place((0, HIGH, 0), 22.5), 10.0)
        bow = [(math.cos(t) * (far - 0.12), HIGH + 0.2 + math.sin(t) * top) for t in np.linspace(0, math.pi / 2, 11)]
        for i in range(16):
            a = math.radians(22.5 * i + 11.25)
            s.tube([(math.sin(a) * r, y, math.cos(a) * r) for r, y in bow[:-1]], 0.035 if i % 2 else 0.05, BRASS, 8)
        for k in (3, 6, 9):
            r, y = bow[k]
            s.lathe([(r + 0.03 * math.cos(q), y + 0.03 * math.sin(q)) for q in np.linspace(-math.pi, math.pi, 9)],
                    BRASS, 32, None, 90)
        self.dome = Solid()
        self.dome.lathe([*((r + 0.02, y) for r, y in bow), (0.0, bow[-1][1])], ("glass", (0.42, 0.52, 0.62)), 32,
                        None, 90)
        _lantern(s, (0, 4.1, 0), 0.30)
        s.tube([(0, 4.5, 0), (0, HIGH + 0.2 + top, 0)], 0.012, BRASS, 6)
        self.lamps += [((0, 3.9, 0), (1.0, 0.78, 0.52), 11.0)]
        self._areas.append(("round", R))
        for sx, sz in ((1, 1), (1, -1), (-1, 1), (-1, -1)):                  # and what stands in its four corners
            k = R * math.sqrt(0.5)
            turn = math.degrees(math.atan2(-sx, -sz))
            m = place((sx * (k - 0.62), 0, sz * (k - 0.62)), turn)
            if sz > 0 and sx > 0:                        # (the way home is between those)
                self.lamps.append((tuple((HOME.matrix @ (0, 2.1, 0.8, 1))[:3]), (0.95, 0.72, 0.48), 4.6))
                for q in (-1, 1):
                    self._stand(s, "fern", m @ place((q * 1.62, 0, -0.12)), (0.36, 0.37, 0.40))
            elif sz > 0:
                self._stand(s, "sofa", m, (0.40, 0.09, 0.14))
                for q in (-1, 1):
                    self._stand(s, "fern", m @ place((q * 1.45, 0, 0.05)), (0.36, 0.37, 0.40))
            elif sx > 0:
                self._stand(s, "bookcase", m @ place((0.66, 0, -0.30)), (0.30, 0.18, 0.10))
                self._stand(s, "bookcase", m @ place((-0.66, 0, -0.30)), (0.30, 0.18, 0.10))
                self._stand(s, "armchair", m @ place((0.0, 0, 0.85), 25), (0.12, 0.40, 0.42))
            else:
                self._stand(s, "fire", m @ place((0, 0, -0.22)), (0.36, 0.33, 0.31))
                self._stand(s, "armchair", m @ place((-1.0, 0, 1.35), 150), (0.12, 0.40, 0.42))
                p = m @ (0, 0.6, 0.6, 1)
                self.lamps.append((tuple(p[:3]), (1.3, 0.55, 0.20), 4.5))
                self.fire = tuple((m @ (0, 0.45, 0.0, 1))[:3])
                self.fire_turn = turn

    def _stand(self, s, kind, m, colour):
        """A piece of furniture there, that's walked round."""
        s.merge(furnish.make(kind, colour), m)
        w, d = furnish.CATALOGUE[kind][2:4]
        self._things.append((np.linalg.inv(m), w / 2, d / 2, NEXT))

    def _gallery(self):
        s = self.parts["gallery"] = Solid()
        wide, high, step = GALLERY
        z0, n = R + 0.15, math.ceil(self.portals / 2)
        self.end = z1 = z0 + n * step + 1.6
        _boards(s, -wide - 0.1, wide + 0.1, z0 - 0.2, z1 + 0.1, ("composite", (0.24, 0.15, 0.09)), seed=2)
        runner = [(-0.9, 0.008, z0), (-0.9, 0.008, z1 - 0.8), (0.9, 0.008, z1 - 0.8), (0.9, 0.008, z0)]
        s.quads([runner], ("cloth", (0.17, 0.27, 0.46)))
        for x in (-0.86, 0.86):
            s.box((0.05, 0.012, z1 - 0.8 - z0), ("cloth", (0.70, 0.55, 0.28)), 0, (x, 0.008, (z0 + z1 - 0.8) / 2))
        frame, back = portal_frame(), ("concrete", (0.17, 0.20, 0.27))
        for side in (-1, 1):
            x = side * wide
            w, h = PORTAL                                # its wall, with an opening for each portal
            zs = [z0 + 0.8 + (i + 0.5) * step for i in range(n)]
            ends = [z0, *(q for z in zs for q in (z - w / 2 - 0.02, z + w / 2 + 0.02)), z1]
            for a, b in zip(ends[::2], ends[1::2]):
                s.box((0.3, high, b - a), back, 0, (x + side * 0.15, high / 2, (a + b) / 2))
            for z in zs:
                s.box((0.3, high - h - 0.02, w + 0.04), back, 0, (x + side * 0.15, (high + h + 0.02) / 2, z))
            s.box((0.06, 0.16, z1 - z0), OAK, 0.01, (x - side * 0.02, 0.08, (z0 + z1) / 2))
            s.box((0.12, 0.14, z1 - z0), OAK, 0.02, (x - side * 0.05, high - 0.07, (z0 + z1) / 2))
            for i in range(n):
                z = z0 + 0.8 + (i + 0.5) * step
                arch = Arch((x - side * 0.17, 0.0, z), -90.0 * side, 2 * i + (side < 0))
                self.arches.append(arch)
                s.merge(frame, arch.matrix)
                s.box((SIGN[0] + 0.08, SIGN[1] + 0.07, 0.05), OAK, 0.015, (0, SIGN[2], 0.02), matrix=arch.matrix)
                self.lamps.append((tuple((arch.matrix @ (0, 2.1, 0.7, 1))[:3]), (0.95, 0.72, 0.48), 4.6))
        self.arches.sort(key=lambda a: a.n)
        # its ceiling: a barrel of dark panels, with a beam between each pair of portals
        t = np.linspace(0, math.pi, 13)
        row = np.stack([np.cos(t) * wide, high + np.sin(t) * 0.9], 1)
        zs = np.linspace(z0, z1, max(2, n * 2))
        s.grid([[(x, y, z) for x, y in row] for z in zs], ("composite", (0.36, 0.27, 0.20)),
               nor=[[(-math.cos(q) * 0.3, -1.0, 0.0) for q in t]] * len(zs))
        for i in range(n + 1):
            z = z0 + 0.8 + i * step
            s.tube([(x * 0.985, y - 0.03, z) for x, y in row], 0.07, OAK, 8)
        for i in range(0, n, 2):
            z = z0 + 0.8 + (i + 1) * step
            _lantern(s, (0, high - 0.35, z), 0.16)
            self.lamps.append(((0, high - 0.6, z), (1.5, 1.2, 0.85), 8.0))
        for z, turn in ((z0, 180), (z1, 180)):           # above the way in, and the wall at its end
            low = DOOR[1] + 0.2 if z == z0 else 0.0
            face = [(math.cos(q) * wide, high + math.sin(q) * 0.9, z) for q in t]
            hub = (0.0, high, z)
            flip = 1 if z == z0 else -1
            s.quads([[hub, *(face[k + 1], face[k])[::flip], (face[k] if flip > 0 else face[k + 1])]
                     for k in range(12)], PLASTER)
            k = 0.0 if z == z0 else PORTAL[0] / 2 + 0.02
            low = low or PORTAL[1] + 0.02
            for x0, x1, y0 in ((-wide, -k, low), (k, wide, low)) if z == z0 else \
                    ((-wide, -k, 0.0), (k, wide, 0.0), (-k, k, low)):
                q = [(x0, y0, z), (x1, y0, z), (x1, high, z), (x0, high, z)]
                s.quads([q if z == z0 else q[::-1]], PLASTER)
        for q in (-1, 1):                                # and beside the way in, past where the hall's own wall ends
            a, b = DOOR[0] / 2 + 0.1, wide + 0.1
            s.box((b - a, high, 0.10), PLASTER, 0, (q * (a + b) / 2, high / 2, z0 + 0.03))
            s.box((b - a, 0.16, 0.16), OAK, 0.012, (q * (a + b) / 2, 0.08, z0 + 0.03))
        s.merge(portal_frame(("concrete", (0.62, 0.55, 0.42))), place((0, 0, z1 - 0.17), 180))
        self.new = Arch((0.0, 0.0, z1 - 0.17), 180.0, -1)                    # for a world that isn't there yet
        self._areas += [("box", -DOOR[0] / 2 + 0.05, DOOR[0] / 2 - 0.05, R - 1.0, R + 1.5),
                        ("box", -wide + SPARE, wide - SPARE, z0 + SPARE, z1 - SPARE)]

    def _study(self):
        s = self.parts["study"] = Solid()
        x0, x1, w, h = STUDY
        look = ("concrete", (0.24, 0.32, 0.30))
        self._room(s, x0, x1, w, h, look, 3, portal=9.4, pass_=PASS)
        self._stand(s, "rug", place((9.0, 0.004, 0), 90), (0.40, 0.09, 0.14))
        self._things.pop()                               # (a rug's no trouble)
        self.desk(s)
        self._stand(s, "bookcase", place((x0 + 1.1, 0, w - 0.2), 180), (0.30, 0.18, 0.10))
        self._stand(s, "tree", place((x1 - 0.7, 0, w - 0.7)), (0.36, 0.37, 0.40))
        self._stand(s, "lamp", place((x1 - 0.6, 0, -w + 0.6)), (0.8, 0.6, 0.3))
        self._stand(s, "picture", place((x0 + 1.4, 0, -w + 0.06)), (0.34, 0.21, 0.12))
        self.lamps += [((x1 - 0.7, 1.6, -w + 0.7), (0.9, 0.66, 0.40), 5.5), ((8.4, h - 0.5, 0), (0.8, 0.62, 0.42), 7.0)]
        _lantern(s, (8.4, h - 0.55, 0), 0.15)
        self.here = Arch((9.4, 0.0, w - 0.17), 180.0, -2)                   # the one the computer opens
        s.merge(portal_frame(), self.here.matrix)
        s.box((SIGN[0] + 0.08, SIGN[1] + 0.07, 0.05), OAK, 0.015, (0, HUNG[0], HUNG[1] - 0.027),
              matrix=self.here.matrix)

    def _games(self):
        """The game room: a couch before a wide screen (hub.tv has what's on it)."""
        s = self.parts["games"] = Solid()
        x0, x1, z0, z1, h = GAME
        mid, look, dark = (x0 + x1) / 2, ("concrete", (0.15, 0.15, 0.21)), ("composite", (0.05, 0.05, 0.06))
        _boards(s, x0 - 0.1, x1 + 0.1, z1 - 0.1, z0 + 0.35, ("composite", (0.20, 0.13, 0.09)), "x", seed=6)
        _wall(s, (x0 - 0.15, z0), (x0 - 0.15, z1), h, look)
        z, wide, tall = playhall.DOOR                    # (the way to the fun hall)
        _wall(s, (x1 + 0.15, z0), (x1 + 0.15, z1), h, look, ((z0 - z) / (z0 - z1), wide, tall))
        _doorway(s, place((x1 + 0.10, 0, z), 90), wide, tall, thick=0.30)
        self._areas.append(("box", x1 - SPARE - 0.1, playhall.X0 + 0.4, z - wide / 2 + 0.12, z + wide / 2 - 0.12))
        _wall(s, (x0 - 0.3, z1 - 0.15), (x1 + 0.3, z1 - 0.15), h, look)
        _doorway(s, place((PASS[0], 0, z0 + 0.15)), PASS[1], PASS[2])
        s.quads([[(x0 - 0.3, h, z1 - 0.3), (x1 + 0.3, h, z1 - 0.3), (x1 + 0.3, h, z0), (x0 - 0.3, h, z0)]],
                ("composite", (0.16, 0.14, 0.17)))
        for i in range(1, 5):
            s.box((x1 - x0, 0.16, 0.14), OAK, 0.015, (mid, h - 0.08, z0 + (z1 - z0) * i / 5))
        w, y = TV                                        # the screen's frame, and what stands under it
        high = w * 9 / 16
        s.box((w + 0.10, high + 0.10, 0.08), dark, 0.012, (mid, y, z1 + 0.05))
        s.box((w * 0.9, 0.24, 0.42), OAK, 0.015, (mid, 0.12, z1 + 0.24))
        for i in range(4):
            s.box((w * 0.9 / 4 - 0.05, 0.16, 0.02), dark, 0.008, (mid + (i - 1.5) * w * 0.9 / 4, 0.12, z1 + 0.455))
        for q in (-1, 1):                                # loudspeakers
            m = place((mid + q * (w / 2 + 0.38), 0, z1 + 0.28), -q * 14)
            s.box((0.30, 1.25, 0.32), dark, 0.02, (0, 0.625, 0), matrix=m)
            for r, up in ((0.115, 0.42), (0.115, 0.72), (0.05, 1.02)):
                s.lathe([(0.0, 0.004), (r * 0.35, 0.02), (r * 0.9, 0.004), (r, 0.014), (r, -0.01)],
                        ("rubber", (0.10, 0.10, 0.11)), 20, m @ place((0, up, 0.165), pitch=90))
        self._things.append((np.linalg.inv(place((mid, 0, z1 + 0.2))), x1 - mid, 0.30, CLOSE))
        cx, cz = COUCH
        s.merge(furnish.make("rug", (0.17, 0.12, 0.30)), place((cx, 0.004, cz - 0.95)))
        self._stand(s, "sofa", place((cx, 0, cz), 180), (0.22, 0.17, 0.40))
        self._stand(s, "low table", place((cx, 0, cz - 1.25)), (0.30, 0.18, 0.10))
        for q in (-1, 1):
            self._stand(s, "armchair", place((cx + q * 2.28, 0, cz - 0.35), 180 + q * 18), (0.12, 0.40, 0.42))
        for at, turn, colour in ARCADES:                 # (hub.arcade has what's on them)
            m = place(at, turn)
            s.merge(upright.solid(colour), m)
            self._things.append((np.linalg.inv(m), upright.WIDE / 2, 0.45, CLOSE))
        self.lamps.append(((x0 + 1.05, 1.55, -4.8), (0.50, 0.34, 0.75), 3.4))
        self._stand(s, "fridge", place((x1 - 0.38, 0, z0 - 1.4), -90), (0.40, 0.09, 0.14))
        self._stand(s, "bookcase", place((x1 - 0.2, 0, z0 - 2.6), -90), (0.30, 0.18, 0.10))
        for q in (-1, 1):
            _sconce(s, place((x0 if q < 0 else x1, 1.9, cz + 0.2), -q * 90))
            self.lamps.append(((x0 + 0.5 if q < 0 else x1 - 0.5, 2.0, cz + 0.2), (1.15, 0.78, 0.50), 5.5))
        self.lit = len(self.lamps)                       # the TV's own light: which of the lamps it is
        self.lamps.append(((mid, y, z1 + 1.1), (0.0, 0.0, 0.0), 8.0))
        self._areas += [("box", PASS[0] - PASS[1] / 2 + 0.12, PASS[0] + PASS[1] / 2 - 0.12, z0 - 0.6, z0 + 0.9),
                        ("box", x0 + SPARE, x1 - SPARE, z1 + SPARE, z0 - SPARE)]

    def desk(self, s):
        """The desk, without what's on it: hub.desk has that."""
        x, z = DESK
        s.box((0.80, 0.045, 1.9), OAK, 0.012, (x, 0.735, z))
        for q in (-1, 1):
            s.box((0.70, 0.69, 0.42), DARK, 0.015, (x + 0.02, 0.36, z + q * 0.70))
            for i in range(3):
                s.box((0.02, 0.19, 0.36), OAK, 0.008, (x - 0.345, 0.17 + 0.215 * i, z + q * 0.70))
                s.box((0.02, 0.018, 0.12), BRASS, 0.006, (x - 0.365, 0.17 + 0.215 * i, z + q * 0.70))
        s.box((0.03, 0.5, 1.0), DARK, 0.0, (x + 0.33, 0.47, z))
        self._things.append((np.linalg.inv(place((x, 0, z))), 0.40, 0.95, CLOSE))

    def _room(self, s, x0, x1, w, h, look, seed, portal=None, pass_=None):
        """Four walls (the hall's is there already), a floor and a ceiling, off the hall along x. portal: the x of a way
        through its +z wall for one; pass_: (x, wide, high) of one through the other."""
        side = 1 if x0 > 0 else -1
        _boards(s, *sorted((x0 - side * 0.3, x1 + side * 0.1)), -w - 0.1, w + 0.1, OAK, "x", seed=seed)
        a = x0 - side * 0.15
        for q in (-1, 1):
            way = (abs(portal - a) / abs(x1 - a), PORTAL[0] + 0.04, PORTAL[1] + 0.02) if portal and q > 0 else None
            if pass_ and q < 0:
                way = abs(pass_[0] - a) / abs(x1 - a), *pass_[1:]
            _wall(s, (a, q * (w + 0.15)), (x1, q * (w + 0.15)), h, look, way)
            k = R * math.tan(math.radians(22.5))         # beside the way in: past where the hall's own wall ends
            s.box((0.12, h, w - DOOR[0] / 2), look, 0, (x0 - side * 0.02, h / 2, q * (w + DOOR[0] / 2) / 2))
            assert k > DOOR[0] / 2
        s.box((0.12, h - DOOR[1], DOOR[0]), look, 0, (x0 - side * 0.02, (h + DOOR[1]) / 2, 0))
        if side > 0:
            _wall(s, (x1 + 0.15, -w - 0.15), (x1 + 0.15, w + 0.15), h, look)
        t = [(min(a, x1) - 0.4, h, -w - 0.3), (max(a, x1) + 0.4, h, -w - 0.3), (max(a, x1) + 0.4, h, w + 0.3),
             (min(a, x1) - 0.4, h, w + 0.3)]
        s.quads([t], ("composite", (0.55, 0.48, 0.40)))
        for i in range(1, 5):
            x = a + (x1 - a) * i / 5
            s.box((0.14, 0.16, 2 * w), OAK, 0.015, (x, h - 0.08, 0))
        lo, hi = sorted((x0, x1))
        self._areas += [("box", *sorted((side * (R - 1.0), x0 + side * 0.6)), -DOOR[0] / 2 + 0.05, DOOR[0] / 2 - 0.05),
                        ("box", lo + SPARE, hi - SPARE, -w + SPARE, w - SPARE)]

    def _dressing(self):
        s = self.parts["dressing"] = Solid()
        x0, w, h = -R - 0.3, 3.1, 3.1
        look = ("concrete", (0.40, 0.27, 0.31))
        self._room(s, x0, GLASS, w, h, look, 4)
        wide, high = MIRROR                              # the wall the mirror's in: what's behind it is seen through it
        m = place((GLASS - 0.10, 0, 0), 90)
        for q in (-1, 1):
            s.box((w + 0.15 - wide / 2, h, 0.2), look, 0, (q * (w + 0.15 + wide / 2) / 2, h / 2, 0), matrix=m)
        s.box((wide, h - high - 0.12, 0.2), look, 0, (0, (h + high + 0.12) / 2, 0), matrix=m)
        s.box((wide, 0.12, 0.2), OAK, 0, (0, 0.06, 0), matrix=m)
        for q in (-1, 1):
            s.box((0.12, high + 0.24, 0.10), BRASS, 0.03, (q * (wide / 2 + 0.05), high / 2 + 0.12, 0.12), matrix=m)
            s.box((wide + 0.22, 0.12, 0.10), BRASS, 0.03, (0, 0.12 + (high if q > 0 else 0.0), 0.12), matrix=m)
        for i in range(5):                               # lamps up both its sides
            for q in (-1, 1):
                s.ball(0.055, WARM, (GLASS + 0.10, 0.45 + 0.46 * i, q * (wide / 2 + 0.24)), 8, 12)
        self._stand(s, "wardrobe", place((x0 - 1.3, 0, -w + 0.34)), (0.30, 0.18, 0.10))
        self._stand(s, "chest", place((x0 - 3.2, 0, -w + 0.28)), (0.30, 0.18, 0.10))
        self.shop = Arch((x0 - 1.6, 0.0, w - 0.05), 180.0, -5)            # the way to the workshop: mist, too
        _doorway(s, self.shop.matrix, *DOOR, thick=0.30)
        s.box((DOOR[0], DOOR[1], 0.01), ("lit", (0.62, 0.40, 0.26), 0.5), 0, (0, DOOR[1] / 2, -0.012),
              matrix=self.shop.matrix)                   # (that's what the mirror sees of it)
        self._stand(s, "fern", place((x0 - 3.4, 0, w - 0.5)), (0.36, 0.37, 0.40))
        s.merge(furnish.make("round rug", (0.12, 0.40, 0.42)), place((GLASS + 2.1, 0.004, 0)))
        for z in (-1.7, 1.7):
            self.lamps.append(((GLASS + 0.7, 1.7, z), (0.95, 0.80, 0.62), 5.0))
        _lantern(s, (x0 - 2.0, h - 0.55, 0), 0.15)
        self.lamps.append(((x0 - 2.0, h - 0.75, 0), (0.7, 0.56, 0.42), 6.0))
        # the way to the armoury: a doorway in the hall, full of mist
        self.mist = Arch((0.0, 0.0, -R + 0.05), 0.0, -3)

    # ------------------------------------------------------------------ on foot
    def _floor(self, x, z):
        for kind, *q in self._areas:
            if kind == "round":
                if all(x * math.sin(math.radians(a)) + z * math.cos(math.radians(a)) < q[0] - 0.15 - SPARE
                       for a in range(0, 360, 45)):
                    return True
            elif q[0] <= x <= q[1] and q[2] <= z <= q[3]:
                return True
        return False

    def _deep(self, x, z):
        """How far into the furniture that is, with what's kept clear round it: its corners are round."""
        most = 0.0
        for back, w, d, spare in self._things:
            a = abs(back[0, 0] * x + back[0, 2] * z + back[0, 3]) - w
            b = abs(back[2, 0] * x + back[2, 2] * z + back[2, 3]) - d
            if a < spare and b < spare:
                most = max(most, spare - math.hypot(max(a, 0.0), max(b, 0.0)) - min(max(a, b), 0.0))
        return most

    def inside(self, x, z):
        """Whether there's floor for somebody's feet there."""
        return self._floor(x, z) and self._deep(x, z) == 0.0

    def walk(self, at, by):
        """Where feet at (x, z) get to, that would go `by` so far: along what's in the way, whichever way it's turned.
        Who's in the furniture (they were put there) gets out of it."""
        x, z = at
        n = max(1, math.ceil(max(abs(by[0]), abs(by[1])) / 0.08))
        dx, dz = by[0] / n, by[1] / n
        ways = [(dx * (c := math.cos(a)) * c - dz * (q := math.sin(a)) * c, dx * q * c + dz * c * c) for a in SLIDES]
        ways = [(dx, dz), *sorted([(dx, 0.0), (0.0, dz), *ways], key=lambda w: -(w[0] * dx + w[1] * dz))]
        for _ in range(n):
            deep = self._deep(x, z)
            for a, b in ways:
                if (a or b) and self._floor(x + a, z + b) and (deep or not self._deep(x + a, z + b)):
                    x, z = x + a, z + b
                    break
            else:
                break
        return x, z
