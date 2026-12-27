"""Cyber cities, for procibattle.universe and procibattle.outland: three to ten square kilometres of streets, towers,
markets, works, parks and megabuildings on a planet. Rules only: hifi.city has what they look like, and
procibattle.citylife who lives there.

    p = u.cities()[0]                                # a Place, kind "town": cybercity.is_one(p)
    c = cybercity.plan(p.seed, km2=5.0)              # its City, the same one each time
    c.cells[i, j]                                    # a Cell: .kind, .var, .turn, .at (its middle), .district
    b = cybercity.block(cell.kind, cell.var)         # what stands on it: a Block, not turned yet
    c.solids(x, z), c.floor(x, y, z)                 # what's in the way there, and what one stands on (metres up)
    c.slide((x, y, z), (dx, dz), r)                  # a step, kept out of the walls
    c.hit(a, b)                                      # how far along a shot from a to b a wall is, 0 to 1, or None
    c.doors                                          # [Door]: .what, .at, .yaw, .cell, .name
    c.near_street(x, z), c.way(a, b)                 # the nearest place to drive; the crossings from one to another

A city's axes are x east, y up and z south of its middle, in metres. Its streets are a grid of lines CELL apart, further
where there's an avenue; ROAD either side of a line is for cars, and WALK more for people. Standard library only.
"""
import bisect
import math
import random
from dataclasses import dataclass, field
from functools import lru_cache

CELL, ROAD, WALK, AVENUE = 144.0, 8.0, 5.0, 20.0
KERB = 0.15
LOT = CELL / 2 - ROAD - WALK  # half as wide as what's built on, in a cell
KINDS = {  # name on the map, how many variants there are
    "towers": ("Offices", 4), "flats": ("Flats", 4), "market": ("Market", 3), "works": ("Works", 3),
           "park": ("Park", 3),
    "plaza": ("Square", 2), "villas": ("Villas", 2), "clinic": ("Hospital", 1), "police": ("Police", 1),
    "mega": ("Megabuilding", 2), "port": ("Landing field", 2), "den": ("Condemned", 2)
}
DISTRICTS = {"core": "Midtown", "ring": "the Stacks", "works": "the Yards", "hill": "the Terraces"}
LEAST, MOST = 3.0, 10.0  # square kilometres
SHOPS = {  # what a door leads to: (which of habitat.OPEN's rooms, words for its sign)
    "guns": ("shop", ("Arms", "Second Thoughts", "Plain Answers", "Loud and Clear")),
    "outfit": ("shop", ("Outfitters", "Good Boots", "All Weathers", "The Long Coat")),
    "parts": ("workshop", ("Ship Parts", "Spares and Strakes", "Fit to Fly", "The Other Bulkhead")),
    "food": ("shop", ("Provisions", "Hot Bowls", "Open Late", "The Corner")),
    "bar": ("bar", ("Bar", "The Low Tide", "Six Lamps", "Nobody's Uncle", "The Last Tram", "Static")),
    "cars": ("workshop", ("Cars", "Wheels and Otherwise", "Four Corners Motors", "The Lift Off")),
    "gear": ("workshop", ("Workshop", "Tools and Ends", "The Bench")),
    "home": ("home", ("Flat",)), "villa": ("home", ("House",)), "clinic": ("clinic", ("Hospital",)),
    "police": ("guard", ("Police",)), "office": ("office", ("Offices",)), "mega": ("hall", ("Lobby",))
}


STOPS = (  # a megabuilding's floors, by its lift: name, how far up, what's there
    ("Lobby", 0.0, "lobby"), ("Market hall", 0.06, "market"), ("Food hall", 0.10, "food"),
    ("Workshops", 0.16, "works"), ("Clinic", 0.22, "clinic"), ("Police post", 0.26, "police"),
    ("Homes, low floors", 0.34, "homes"), ("Homes, middle floors", 0.46, "homes"), ("Offices", 0.54, "office"),
    ("The gardens", 0.62, "garden"), ("Homes, high floors", 0.72, "homes"), ("Homes, top floors", 0.84, "homes"),
    ("Sky bar", 0.93, "skybar"), ("Roof", 1.0, "roof"))


TALLEST = 330.0  # nothing in a city goes higher
TIERS = (1.0, 0.89, 0.78, 0.67, 0.56), (1.0, 0.82, 0.90, 0.70, 0.62)  # how wide a megabuilding is, going up


def is_one(p):
    """Whether a Place is a city of this kind."""
    return p is not None and p.kind == "town" and "city" in p.has


@dataclass
class Part:
    """A building, or some of one: a box to the rules, and to hifi.city what its kind says."""
    kind: str
    x: float
    z: float
    w: float
    d: float
    h: float
    y: float = 0.0
    seed: int = 0


@dataclass
class Block:
    """What stands on one cell, in the cell's own axes."""
    kind: str
    var: int
    parts: list = field(default_factory=list)
    doors: list = field(default_factory=list)  # [(what, x, z, yaw)]: yaw in degrees, the way out of it
    trees: list = field(default_factory=list)  # [(x, z, size)]
    ponds: list = field(default_factory=list)  # [(x, z, half as wide, half as deep)]
    lamps: list = field(default_factory=list)  # [(x, z)]
    parked: list = field(default_factory=list)  # [(x, z, yaw)]
    benches: list = field(default_factory=list)  # [(x, z, yaw)]
    pads: list = field(default_factory=list)  # [(x, z, r)]
    nooks: list = field(default_factory=list)  # [(x, z)]: where one can stand about, off the street

    def solids(self):
        """[(x0, y0, z0, x1, y1, z1)]: what's in the way."""
        out = []
        for q in self.parts:
            rows = [(q.w / 2, q.d / 2, q.y, q.y + q.h)]
            if q.kind == "mega":  # (it goes in, tier by tier, and has a spire)
                n = len(TIERS[self.var])
                rows = [(q.w / 2 if not i else (q.w - 6) * k / 2, ) * 2 + (q.h * i / n, q.h * (i + 1) / n)
                        for i, k in enumerate(TIERS[self.var])] + [(12.5, 12.5, q.h, q.h + 8),
                                                                 (3.0, 3.0, q.h, q.h + 40)]
            out += [(q.x - a, b, q.z - d, q.x + a, c, q.z + d) for a, d, b, c in rows]
        return out


@dataclass
class Cell:
    i: int
    j: int
    kind: str
    var: int
    turn: int  # quarters
    at: tuple
    district: str
    gang: int = -1  # whose street it is, or nobody's

    @property
    def key(self):
        return self.i, self.j


@dataclass
class Door:
    what: str
    at: tuple
    yaw: float  # degrees, out of it
    cell: tuple
    name: str
    seed: int
    index: int = 0


# ------------------------------------------------------------------------------------------------- blocks
@lru_cache(None)
def block(kind, var=0):
    """The Block of a kind: the same one each time, not to be changed."""
    b, r = Block(kind, var), random.Random(f"block-{kind}-{var}")
    {"towers": _towers, "flats": _flats, "market": _market, "works": _works, "park": _park, "plaza": _plaza,
     "villas": _villas, "clinic": _public, "police": _public, "mega": _mega, "port": _port, "den": _den}[kind](b, var,
                                                                                                               r)
    side = LOT + 1.6
    for k in range(4):  # lamps, a car's length from the road
        for t in (-48.0, -16.0, 16.0, 48.0):
            b.lamps.append(_turned(t, side + 1.6, k))
    return b


def _turned(x, z, k):
    """A place turned by quarters: the way a yaw of 90 k degrees turns it."""
    return ((x, z), (z, -x), (-x, -z), (-z, x))[k % 4]


def _part(b, kind, x, z, w, d, h, y=0.0):
    b.parts.append(Part(kind, float(x), float(z), float(w), float(d), float(h), float(y), 1 + len(b.parts)))
    return b.parts[-1]


def _door(b, what, q, side, along=0.0):
    """A door in the middle (or so far along) of one side of a Part: 0 faces +z (south), 1 +x, 2 -z and 3 -x."""
    x, z = ((q.x + along, q.z + q.d / 2), (q.x + q.w / 2, q.z + along), (q.x + along, q.z - q.d / 2),
            (q.x - q.w / 2, q.z + along))[side]
    b.doors.append((what, x, z, 90.0 * side))


def _clear_of(b, x, z, r):
    return all(abs(x - q.x) > q.w / 2 + r or abs(z - q.z) > q.d / 2 + r for q in b.parts if q.y < 3) and all(
        math.hypot((x - a) / (w + r), (z - c) / (d + r)) > 1 for a, c, w, d in b.ponds) and all(
            math.dist((x, z), d[1:3]) > 5 + r for d in b.doors)


def _plant(b, r, n, x0, z0, x1, z1, big=(0.7, 1.3), off=2.2):
    for _ in range(n * 6):
        if n <= 0:
            break
        x, z = r.uniform(x0, x1), r.uniform(z0, z1)
        if _clear_of(b, x, z, off) and all(math.dist((x, z), t[:2]) > 5.5 for t in b.trees):
            b.trees.append((x, z, r.uniform(*big)))
            n -= 1


def _towers(b, var, r):
    if var == 0:
        q = _part(b, "podium", 0, 0, 68, 68, 9)
        _part(b, "tower", 0, 0, 46, 46, 236, 9)
        for x, z, h in ((-47, 47, 74), (47, -47, 96)):
            w = _part(b, "tower", x, z, 24, 24, h)
            _door(b, "office" if x < 0 else "bar", w, 0 if z > 0 else 2)
        _door(b, "office", q, 0)
        _door(b, "guns", q, 1, 14)
    elif var == 1:
        for x, z, h in ((-31, -31, 152), (31, -31, 88), (31, 31, 196), (-31, 31, 112)):
            w = _part(b, "tower", x, z, 34, 34, h)
            if x == z:
                _door(b, "office" if x > 0 else "outfit", w, 0 if z > 0 else 2)
        b.benches += [(-6, 0, 90), (6, 0, 270)]
    elif var == 2:
        q = _part(b, "slab", 0, -36, 104, 26, 128)
        _door(b, "office", q, 2)
        for x, h, what in ((-38, 62, "parts"), (38, 86, "food")):
            w = _part(b, "tower", x, 28, 32, 46, h)
            _door(b, what, w, 0)
        b.ponds.append((0, 24, 13, 15))
    else:
        q = _part(b, "podium", 0, 0, 108, 60, 12)
        _part(b, "tower", -28, 0, 36, 36, 168, 12)
        _part(b, "tower", 30, 0, 30, 30, 118, 12)
        for k, what in enumerate(("outfit", "bar", "parts")):
            _door(b, what, q, 0, -34 + 34 * k)
        _door(b, "office", q, 2)
    _plant(b, r, 9, -54, -54, 54, 54, (0.6, 0.9))
    b.nooks += [(0, 52), (0, -52)] if var != 2 else [(0, 48), (-52, 4)]
    b.parked += [(x, z, 90.0) for x, z in ((-10, -56), (-2, -56), (8, -56)) if _clear_of(b, x, z, 2.5)]


def _flats(b, var, r):
    h = [r.choice((21, 27, 33, 42, 51)) for _ in range(6)]
    if var == 0:  # round a yard, with a way in
        s = [_part(b, "flats", -50, 0, 16, 116, h[0]), _part(b, "flats", 50, 0, 16, 116, h[1]),
             _part(b, "flats", -21, -50, 40, 16, h[2]), _part(b, "flats", 21, -50, 40, 16, h[3]),
             _part(b, "flats", -24, 50, 34, 16, h[4]), _part(b, "flats", 24, 50, 34, 16, h[5])]
        _door(b, "home", s[0], 3, 20)
        _door(b, "food", s[4], 0)
        _door(b, "home", s[5], 0)
        _door(b, "bar", s[1], 1, -30)
    elif var == 1:  # in rows
        for k, z in enumerate((-46, -10, 26)):
            q = _part(b, "flats", 0, z, 112, 15, h[k])
            _door(b, ("gear", "home", "home")[k], q, 0, (-30, 10, 34)[k])
        _part(b, "shed", 38, 50, 30, 12, 6)
    elif var == 2:  # tall ones, standing apart
        for k, (x, z) in enumerate(((-36, -36), (36, -30), (-30, 34), (34, 38))):
            q = _part(b, "stack", x, z, 28, 28, 45 + 1.2 * h[k])
            _door(b, ("home", "food", "home", "outfit")[k], q, (2, 1, 0, 0)[k])
    else:
        a = _part(b, "flats", -36, 0, 18, 112, h[0])
        c = _part(b, "stack", 34, -34, 34, 34, 84)
        d = _part(b, "flats", 26, 42, 60, 16, h[2])
        _door(b, "home", a, 3, -24)
        _door(b, "bar", c, 2)
        _door(b, "food", d, 0, -10)
        _door(b, "home", d, 0, 16)
    _plant(b, r, 10, -50, -50, 50, 50, (0.5, 0.9))
    b.parked += [q for q in ((-20.0, 8.0, 0.0), (-16.0, 8.0, 0.0), (6.0, 8.0, 0.0), (14.0, 4.0, 180.0))
                 if _clear_of(b, *q[:2], 2.4)]
    b.nooks += [q for q in ((0.0, 14.0), (12.0, 12.0), (-10.0, 14.0)) if _clear_of(b, *q, 1.0)]


def _market(b, var, r):
    what = ["guns", "food", "outfit", "bar", "parts", "gear", "cars", "food"]
    r.shuffle(what)
    k = 0
    for side in ((0, 2) if var == 0 else (0, 1, 2, 3) if var == 1 else (1, 3)):
        at = -56.0 if side in (0, 2) else -38.0
        end = -at
        while at < end - 9:
            w = min(end - at, r.choice((14, 16, 18, 22)))
            d, h = 17.0, r.choice((6.5, 9.0, 11.5, 15.0))
            m = at + w / 2
            x, z = ((m, 49.0), (49.0, m), (m, -49.0), (-49.0, m))[side]
            q = _part(b, "shops", x, z, *((w - 0.6, d) if side in (0, 2) else (d, w - 0.6)), h)
            if k < 8 and w > 14 and r.random() < 0.75:
                _door(b, what[k], q, side)
                k += 1
            at += w
    for x in (-24, 0, 24):  # stalls down the middle
        for z in (-18, 0, 18):
            if r.random() < 0.8:
                _part(b, "stall", x + r.uniform(-3, 3), z, 7, 3.4, 3.1)
    b.trees += [(x, z, 0.6) for x in (-36, 36) for z in (-12, 12) if _clear_of(b, x, z, 2)]
    b.nooks += [(-12, 9), (12, -9), (0, 27)]
    b.benches += [(-12, 27, 180), (12, -27, 0)]


def _works(b, var, r):
    if var == 0:
        q = _part(b, "shed", -28, 0, 48, 100, 15)
        _door(b, "gear", q, 3, 20)
        for z in (-38, -16, 6):
            _part(b, "tank", 26, z, 18, 18, 14)
        _part(b, "chimney", 46, 34, 9, 9, 62)
        q = _part(b, "shed", 24, 42, 30, 20, 9)
        _door(b, "parts", q, 0)
    elif var == 1:
        for x in (-38, 0, 38):
            _part(b, "shed", x, -24, 32, 58, 12)
        q = _part(b, "slab", 0, 42, 90, 18, 22)
        _door(b, "cars", q, 0, -20)
        _door(b, "gear", q, 0, 22)
    else:
        _part(b, "tank", -34, -34, 34, 34, 24)
        _part(b, "tank", 12, -38, 26, 26, 20)
        _part(b, "chimney", 44, -40, 10, 10, 74)
        _part(b, "chimney", 44, -18, 10, 10, 74)
        q = _part(b, "shed", -14, 30, 76, 40, 13)
        _door(b, "cars", q, 0)
    for _ in range(9):  # crates
        x, z = r.uniform(-52, 52), r.uniform(-52, 52)
        if _clear_of(b, x, z, 5):
            _part(b, "crates", x, z, 6.1, 2.5, r.choice((2.6, 5.2)))
    b.nooks += [q for q in ((8.0, 14.0), (52.0, 10.0), (0.0, 8.0), (-52.0, 52.0)) if _clear_of(b, *q, 1.5)]
    b.parked += [(x, z, 0.0) for x, z in ((40.0, 10.0), (44.0, 10.0), (54.0, 52.0)) if _clear_of(b, x, z, 2.5)]


def _park(b, var, r):
    b.ponds += [[(-14, 6, 26, 17)], [(20, -20, 21, 24), (-26, 26, 14, 11)], [(0, 0, 32, 22)]][var]
    if var == 1:
        q = _part(b, "pavilion", 34, 38, 12, 10, 4.4)
        _door(b, "food", q, 0)
    else:
        _part(b, "pavilion", 40, -40, 9, 9, 4.2)
    b.benches += [(x, z, yaw) for x, z, yaw in ((-50, 0, 90), (50, 0, 270), (0, 50, 180), (0, -50, 0), (46, 24, 270),
                                                (-46, -26, 90)) if _clear_of(b, x, z, 1.5)]
    _plant(b, r, 34, -56, -56, 56, 56, (0.8, 1.6), 2.5)
    b.nooks += [(48, 48), (-48, 48), (-48, -48)]


def _plaza(b, var, r):
    if var == 0:
        _part(b, "monument", 0, 0, 12, 12, 34)
        b.ponds += [(-28, 0, 9, 24), (28, 0, 9, 24)]
    else:
        b.ponds.append((0, 0, 18, 18))
        _part(b, "monument", 0, 0, 5, 5, 16)
        for x in (-46, 46):
            q = _part(b, "pavilion", x, 0, 11, 15, 4.6)
            _door(b, "food" if x < 0 else "bar", q, 3 if x < 0 else 1)
    for x in range(-48, 49, 16):
        for z in (-50, 50):
            b.trees.append((x, z, 0.7))
    b.benches += [(x, z, 0 if z < 0 else 180) for x in (-24, -8, 8, 24) for z in (-40, 40)]
    b.nooks += [(12, 34), (-12, -34), (0, 40)]


def _villas(b, var, r):
    spots = [(-36, 40), (0, 42), (36, 40), (-36, -40), (0, -42), (36, -40)] if var == 0 else [(-34, 36), (30, 38),
                                                                                              (0, -38)]
    for k, (x, z) in enumerate(spots):
        w, d = (17, 13) if var == 0 else (30, 17)
        q = _part(b, "villa", x, z, w, d, 7.4 if (k + var) % 2 else 4.2)
        if k in (0, 4, 1 + var):
            _door(b, "villa", q, 0 if z > 0 else 2)
    b.ponds += [(0, 0, 8, 5)] if var == 0 else [(-18, 2, 11, 7), (24, 0, 8, 6)]
    _plant(b, r, 24, -56, -56, 56, 56, (0.6, 1.2), 2.6)
    b.nooks.append((14, 6))
    b.parked += [(x, z, 90.0) for x, z in ((19.0, 52.0), (-18.0, 52.0), (18.0, -52.0)) if _clear_of(b, x, z, 2.5)]


def _public(b, var, r):
    """A hospital, or the police."""
    k = b.kind == "clinic"
    q = _part(b, b.kind, 0, -14, 88, 46, 13 if k else 11)
    _part(b, "slab" if k else "tower", 0, -18, *((64, 24, 34) if k else (24, 24, 40)), q.h)
    _door(b, b.kind, q, 0)
    for x in (-52, 52):
        _plant(b, r, 3, x - 5, -50, x + 5, 50, (0.6, 1.0))
    b.trees += [(x, 50, 0.7) for x in (-40, -28, 28, 40)]
    b.benches += [(-14, 30, 180), (14, 30, 180)]
    b.parked += [(x, 24.0, 0.0) for x in (-36.0, -31.0, -26.0, 26.0, 31.0, 36.0)]
    b.nooks += [(8, 34), (-8, 36)]


def _mega(b, var, r):
    q = _part(b, "mega", 0, 0, 106, 106, 258 if var else 214)
    for side in range(4):
        _door(b, "mega", q, side)
    b.nooks += [(20, 56), (-20, -56)]


def _port(b, var, r):
    if var == 0:
        b.pads += [(x, z, 21.0) for x in (-32, 32) for z in (-32, 32)]
    else:
        b.pads += [(0, -6, 44.0)]
    _part(b, "control", 0 if var == 0 else -48, 0 if var == 0 else 48, 9, 9, 24)
    b.nooks += [(54, 54), (-54, -54)]


def _den(b, var, r):
    """Nobody's mended these in years."""
    if var == 0:
        a = _part(b, "ruin", -38, -20, 28, 70, 24)
        _part(b, "ruin", 36, -34, 34, 40, 33)
        _part(b, "ruin", 30, 40, 48, 18, 12)
        _door(b, "bar", a, 3)
    else:
        a = _part(b, "ruin", 0, -44, 100, 22, 30)
        _part(b, "ruin", -44, 16, 20, 70, 18)
        _door(b, "gear", a, 2)
    for _ in range(12):
        x, z = r.uniform(-50, 50), r.uniform(-50, 50)
        if _clear_of(b, x, z, 4.5):
            _part(b, "crates", x, z, *r.choice(((6.1, 2.5), (2.5, 2.5))), 2.6)
    b.nooks += [q for q in ((0.0, 6.0), (6.0, 14.0), (-6.0, 20.0), (10.0, 0.0), (20.0, 16.0), (0.0, 34.0))
                if _clear_of(b, *q, 1.2)]
    b.parked += [q for q in ((-8.0, 46.0, 70.0),) if _clear_of(b, *q[:2], 3)]


# ------------------------------------------------------------------------------------------------- a whole city
class City:
    """What plan() gives (see the module doc)."""

    def __init__(self, seed, km2):
        self.seed, self.km2 = seed, km2
        r = random.Random(f"city-{seed}")
        self.n = n = max(9, int(math.sqrt(km2 / math.pi) * 2000 / (CELL + AVENUE / 4)) + 2)
        self.xs, self.zs = (self._lines(r, n) for _ in range(2))
        k = n / 2
        wob = [(r.uniform(0, 6.28), r.uniform(0.02, 0.07), q) for q in (2, 3, 5)]
        inside = []
        for i in range(n):
            for j in range(n):
                x, z = (i + 0.5 - k) / k, (j + 0.5 - k) / k
                a, d = math.atan2(z, x), math.hypot(x, z)
                if d < 1.0 + sum(s * math.sin(q * a + p) for p, s, q in wob) - 0.06:
                    inside.append((d, a, i, j))
        inside.sort()
        self.cells, turn = {}, r.uniform(0, 6.28)
        far = inside[-1][0]
        for d, a, i, j in inside:
            d, a = d / far, (a - turn) % (2 * math.pi)
            where = "core" if d < 0.36 else "works" if 0.0 < a < 1.7 and d > 0.5 else "hill" if 3.0 < a < 4.3 and \
                d > 0.5 else "ring"
            kinds = {
                "core": dict(towers=9, plaza=1.4, market=2, park=0.7), "works": dict(works=9, flats=2, den=2,
                                                                                     market=0.7),
                "hill": dict(villas=9, park=3, market=0.8, plaza=0.4),
                "ring": dict(flats=9, market=2.4, park=1.4, den=1.1, plaza=0.5, towers=0.6)
            }[where]
            self._set(r, i, j, r.choices(list(kinds), list(kinds.values()))[0], where)
        self._landmarks(r, [(i, j) for _, _, i, j in inside])
        self.reach = max(math.hypot(abs(c.at[0]) + CELL / 2, abs(c.at[1]) + CELL / 2) for c in self.cells.values()) + 14
        self._gangs(r)
        self._doors(r)
        self.lit = self.area = len(self.cells) * CELL * CELL / 1e6
        self.gangs = _gang_names(r)

    @staticmethod
    def _lines(r, n):
        """Where the lines between the cells are; the ones with an avenue are .5 of AVENUE wider each side."""
        wide = {n // 2} | {i for i in range(2, n - 1) if (i - n // 2) % 4 == 0}
        at, out = 0.0, []
        for i in range(n + 1):
            at += AVENUE / 2 if i in wide else 0.0
            out.append((at, AVENUE / 2 if i in wide else 0.0))
            at += (AVENUE / 2 if i in wide else 0.0) + CELL
        mid = (out[0][0] + out[-1][0]) / 2
        return [(x - mid, w) for x, w in out]

    def _set(self, r, i, j, kind, where):
        x, z = ((a[k][0] + a[k][1] + CELL / 2) for a, k in ((self.xs, i), (self.zs, j)))
        self.cells[i, j] = Cell(i, j, kind, r.randrange(KINDS[kind][1]), r.randrange(4), (x, z), where)

    def _landmarks(self, r, order):
        """There's always a hospital, police, a park, megabuildings, and somewhere to land."""
        n, used = len(order), set()

        def put(kind, a, b, var=None):
            some = [q for q in order[int(a * n):max(int(b * n), int(a * n) + 1)] if q not in used]
            if some:
                q = r.choice(some)
                used.add(q)
                self._set(r, *q, kind, self.cells[q].district)
                if var is not None:
                    self.cells[q].var = var
        # the landing field: two of them side by side, off the middle
        for q in order[int(0.30 * n):]:
            if (q[0] + 1, q[1]) in self.cells and r.random() < 0.08 + 0.92 * (q == order[int(0.6 * n)]):
                for k in (0, 1):
                    self._set(r, q[0] + k, q[1], "port", self.cells[q].district)
                    self.cells[q[0] + k, q[1]].var = k
                    used.add((q[0] + k, q[1]))
                break
        put("plaza", 0.0, 0.01, 0)
        many = max(1, round(self.km2 / 3))
        for k in range(many):
            put("clinic", 0.05, 0.8)
            put("police", 0.05, 0.8)
            put("park", 0.1, 0.7)
        for k in range(1 + many):
            put("mega", 0.02 if k == 0 else 0.1, 0.12 if k == 0 else 0.75, k % 2)
            put("market", 0.05, 0.5)
        for _ in range(2):
            put("den", 0.45, 1.0)

    def _gangs(self, r):
        """Each has the streets round one of the dens."""
        dens = [c for c in self.cells.values() if c.kind == "den"]
        r.shuffle(dens)
        self.dens = []
        for c in dens:
            if len(self.dens) < 3 and all(math.dist(c.at, q.at) > 500 for q in self.dens):
                self.dens.append(c)
        for c in dens:
            if len(self.dens) < 3 and c not in self.dens:
                self.dens.append(c)
        for c in self.cells.values():
            d, k = min((math.dist(c.at, q.at), k) for k, q in enumerate(self.dens))
            if d < 420 and c.kind not in ("police", "clinic", "port", "mega", "plaza") or c.kind == "den":
                c.gang = k

    def _doors(self, r):
        self.doors, self.by_cell = [], {}
        for c in self.cells.values():
            here = self.by_cell[c.key] = []
            for what, x, z, yaw in block(c.kind, c.var).doors:
                x, z = _turned(x, z, c.turn)
                d = Door(what, (c.at[0] + x, c.at[1] + z), (yaw + 90.0 * c.turn) % 360.0, c.key,
                         r.choice(SHOPS[what][1]), r.randrange(1, 9), len(self.doors))
                if what == "mega":
                    d.seed = 1 + (c.i * 7 + c.j) % 5
                self.doors.append(d)
                here.append(d)

    # ------------------------------------------------------------------ what's where
    def cell_at(self, x, z):
        """The Cell there; None on an avenue's strip, or outside."""
        i = bisect.bisect_right(self.xs, (x, 99.0)) - 1
        j = bisect.bisect_right(self.zs, (z, 99.0)) - 1
        c = self.cells.get((i, j))
        return c if c is not None and max(abs(x - c.at[0]), abs(z - c.at[1])) <= CELL / 2 else None

    def paved(self, x, z):
        """Whether it's in the city: on a cell, or an avenue between two."""
        w = AVENUE / 2 + 1.0
        return any(self.cell_at(x + a, z + b) is not None for a, b in (
            (0, 0), (w, 0), (-w, 0), (0, w), (0, -w), (w, w), (w, -w), (-w, w), (-w, -w)))

    @staticmethod
    def block_of(c):
        """What stands on a Cell: its Block, not turned."""
        return block(c.kind, c.var)

    @staticmethod
    def spot(c, q):
        """Where a place in a Cell's Block (x, z) is in the city."""
        x, z = _turned(q[0], q[1], c.turn)
        return c.at[0] + x, c.at[1] + z

    def main_door(self, door):
        """The one a building goes by, if it has several: the same for them all."""
        return next(q for q in self.by_cell[door.cell] if q.what == "mega") if door.what == "mega" else door

    def building(self, door):
        """(which of its block's parts a door is in, that Part)."""
        c = self.cells[door.cell]
        b = block(c.kind, c.var)
        _, x, z, _ = b.doors[self.by_cell[door.cell].index(door)]
        i = min(range(len(b.parts)), key=lambda i: math.hypot(
            max(0.0, abs(x - b.parts[i].x) - b.parts[i].w / 2), max(0.0, abs(z - b.parts[i].z) - b.parts[i].d / 2)) +
            b.parts[i].y)
        return i, b.parts[i]

    def high(self, door, level=0):
        """How far up what's behind it is (metres): a flat's on some floor or other, a megabuilding's by its lift."""
        top = self.building(door)[1].h
        if door.what == "mega":
            return round(STOPS[level][1] * top, 1)
        return 3.0 * (2 + door.index * 5 % max(1, int(top / 3.0) - 3)) if door.what == "home" else 0.0

    def roof(self, c):
        """(x, y, z) of where a megabuilding's lift lets you out on top."""
        x, z = c.at[0] + 21.0, c.at[1] + 9.0
        return x, self.floor(x, 900.0, z), z

    def crossing(self, x, z):
        """(i, j) of the nearest of the lines' crossings."""
        return (min(range(self.n + 1), key=lambda i: abs(self.xs[i][0] - x)),
                min(range(self.n + 1), key=lambda j: abs(self.zs[j][0] - z)))

    def near(self, x, z, far):
        """The cells within so far."""
        out = []
        a, b = (bisect.bisect_right(self.xs, (q, 99.0)) - 1 for q in (x - far, x + far))
        c, d = (bisect.bisect_right(self.zs, (q, 99.0)) - 1 for q in (z - far, z + far))
        for i in range(a, b + 1):
            for j in range(c, d + 1):
                q = self.cells.get((i, j))
                if q is not None and math.hypot(max(0.0, abs(q.at[0] - x) - CELL / 2),
                                                max(0.0, abs(q.at[1] - z) - CELL / 2)) <= far:
                    out.append(q)
        return out

    def _solids_of(self, c):
        return _boxes(c.kind, c.var, c.turn, *c.at)

    def solids(self, x, z):
        """[(x0, y0, z0, x1, y1, z1)] on the cell there."""
        c = self.cell_at(x, z)
        return self._solids_of(c) if c is not None else ()

    def floor(self, x, y, z):
        """How high above the ground what one stands on is, there, for feet at y."""
        c = self.cell_at(x, z)
        if c is None:
            return 0.0
        dx, dz = x - c.at[0], z - c.at[1]
        best = KERB if max(abs(dx), abs(dz)) < LOT + WALK else 0.0
        for a, b, e, f, g, h in self._solids_of(c):
            if best < g <= y + 0.6 and a <= x <= f and e <= z <= h:
                best = g
        if best <= KERB and c.kind == "port":
            px, pz = _turned(dx, dz, -c.turn)
            if any(math.dist((px, pz), q[:2]) < q[2] for q in block("port", c.var).pads):
                best = 0.6
        return best

    def slide(self, p, step, r=0.4, tall=1.8):
        """A step (dx, dz) from p, kept r out of walls."""
        x, y, z = p
        nx, nz = x + step[0], z + step[1]
        c = self.cell_at(nx, nz)
        for a, b, e, f, g, h in self._solids_of(c) if c is not None else ():
            if g <= y + 0.5 or b >= y + tall:
                continue
            if a - r < nx < f + r and e - r < nz < h + r:
                out = min((nx - (a - r), 0), ((f + r) - nx, 1), (nz - (e - r), 2), ((h + r) - nz, 3))[1]
                nx = (a - r, f + r, nx, nx)[out]
                nz = (nz, nz, e - r, h + r)[out]
        return nx - x, nz - z

    def free(self, x, z, r=0.5, y=0.2):
        c = self.cell_at(x, z)
        return c is None or not any(a - r < x < f + r and e - r < z < h + r and b < y + 1.8 and g > y + 0.4
                                    for a, b, e, f, g, h in self._solids_of(c))

    def hit(self, a, b):
        """How far along from a to b a wall is (0 to 1), or None."""
        d = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        n = max(1, int(math.hypot(d[0], d[2]) / (CELL * 0.3)) + 1)
        cells = {c.key: c for i in range(n + 1) if (c := self.cell_at(a[0] + d[0] * i / n, a[2] + d[2] * i / n))}
        best = None
        for c in cells.values():
            for q in self._solids_of(c):
                lo, hi = 0.0, 1.0 if best is None else best
                for k in range(3):
                    if abs(d[k]) < 1e-9:
                        if not q[k] <= a[k] <= q[k + 3]:
                            lo = 2.0
                            break
                        continue
                    s, t = (q[k] - a[k]) / d[k], (q[k + 3] - a[k]) / d[k]
                    lo, hi = max(lo, min(s, t)), min(hi, max(s, t))
                    if lo > hi:
                        break
                if lo <= hi and lo < 1.0:
                    best = lo
        return best

    # ------------------------------------------------------------------ streets
    def near_street(self, x, z, dx=0.0, dz=0.0):
        """(x, z, yaw in degrees): the nearest place on a road to stop at, on the right hand side."""
        best = None
        for lines, k in ((self.xs, 0), (self.zs, 1)):
            q = (x, z)[k]
            for at, w in lines:
                if best is None or abs(at - q) < best[0]:
                    if self.cell_at(*((at + w + 5, z) if k == 0 else (x, at + w + 5))) or \
                            self.cell_at(*((at - w - 5, z) if k == 0 else (x, at - w - 5))):
                        best = abs(at - q), k, at, w, 1 if q >= at else -1
        if best is None:
            return x, z, 0.0
        _, k, at, w, side = best
        off = at + side * (w + 5.6)
        # east of a road that runs north and south one goes north; south of one that runs east and west, east
        return (off, z, 180.0 if side > 0 else 0.0) if k == 0 else (x, off, 90.0 if side > 0 else 270.0)

    def cross(self, i, j):
        """Where two lines cross, and whether there are streets there."""
        return self.xs[i][0], self.zs[j][0]

    def is_street(self, a, b):
        """Whether there's a street between two crossings that are side by side."""
        (i, j), (k, m) = sorted((a, b))
        return any(q in self.cells for q in (((i, j), (i - 1, j)) if i == k else ((i, j), (i, j - 1))))

    def way(self, a, b):
        """The crossings to drive by, from near a to near b: [(x, z)]."""
        def at(q):
            return min(((i, j) for i in range(self.n + 1) for j in range(self.n + 1)
                        if any((i - s, j - t) in self.cells for s in (0, 1) for t in (0, 1))),
                       key=lambda k: math.dist(self.cross(*k), q))
        start, end = at(a), at(b)
        todo, came = [start], {start: None}
        for q in todo:
            if q == end:
                break
            some = [(q[0] + s, q[1] + t) for s, t in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            some.sort(key=lambda k: math.dist(self.cross(*k), b) if 0 <= k[0] <= self.n and 0 <= k[1] <= self.n
                      else 9e9)
            for k in some:
                if k not in came and 0 <= k[0] <= self.n and 0 <= k[1] <= self.n and self.is_street(q, k):
                    came[k] = q
                    todo.append(k)
        out, q = [], end if end in came else start
        while q is not None:
            out.append(self.cross(*q))
            q = came[q]
        return out[::-1]

    def pads(self):
        """[(x, z, r)]: where ships land."""
        out = []
        for c in self.cells.values():
            if c.kind == "port":
                for x, z, r in block("port", c.var).pads:
                    x, z = _turned(x, z, c.turn)
                    out.append((c.at[0] + x, c.at[1] + z, r))
        return out

    def where(self, x, z):
        """Its name for a place: a district, or outside."""
        c = self.cell_at(x, z)
        if c is None:
            return "the avenue" if math.hypot(x, z) < self.reach * 0.8 else "the edge of the city"
        return DISTRICTS[c.district]


@lru_cache(20000)
def _boxes(kind, var, turn, x, z):
    out = []
    for a, b, c, d, e, f in block(kind, var).solids():
        (p, q), (s, t) = _turned(a, c, turn), _turned(d, f, turn)
        out.append((x + min(p, s), b, z + min(q, t), x + max(p, s), e, z + max(q, t)))
    return tuple(out)


@lru_cache(12)
def plan(seed, km2=5.0):
    """A City."""
    if not 1.0 <= km2 <= 16.0:
        raise ValueError(f"a city has {LEAST:g} to {MOST:g} square kilometres, not {km2!r}")
    return City(seed, km2)


def _gang_names(r):
    a = ["Copper", "Nine", "Quiet", "Salt", "Broken", "Low", "Ashen", "Tin", "Night", "Glass", "Red", "Hollow"]
    b = ["Saints", "Dogs", "Street", "Teeth", "Cousins", "Lanterns", "Hands", "Kings", "Crows", "Tide", "Wires",
         "Nails"]
    r.shuffle(a)
    r.shuffle(b)
    return [f"{x} {y}" for x, y in zip(a[:3], b[:3])]


__all__ = ["CELL", "City", "KINDS", "SHOPS", "block", "is_one", "plan"]
