"""What ships and bases are built of, for joinery: rooms and corridors that hold air, and what stands in them.

    b.chamber((0, 0, 0), (6, 3, 5), "hull", "inside")              # a room: its outside, and its walls within
    b.corridor((6, 0, 0), (7, 2.8, 2.4), "hull", "inside")         # along x; it's open wherever it runs into a room
    b.airlock((11, 0, 0), (3.4, 2.8, 2.4), "hull", "inside")       # a hatch at each end: one's shut while one's open
    b.hatch((0, 0.2, 2.5), (1.2, 2.1, 0.25), "inside", "dark")     # goes in a wall, or two that touch; slides
    b.hangar((0, 0.2, 9.9), (16, 7, 0.5), "hull", "dark")          # a big door, for ships (kind="shielded")
    b.porthole((0, 1, 2.5), (1.2, 1.2, 0.3), "glass", "inside")    # round, wide, or a wall of glass
    b.crawlway((0, 1, 5), (6, 1.2, 1.2), "hull", "dark")           # a round tube with rungs, along x
    b.shaft((0, 2.8, 0), (1.2, 4, 1.2), "hull", "dark")            # the same, upright: a ladder's in it
    b.lift((4, 0, 0), (2.4, 6, 2.4), "hull", "inside", storey=3)   # a car that goes up and down
    b.bulkhead, b.plating                                          # walls: one for inside, one for outside
    b.helm, b.console, b.screen, b.seat, b.sleeper, b.bunk, b.locker

Those that are hollow (HOLLOW) make room for each other: what's inside one is free of all the others' walls, and where
the end of a corridor meets another there's a way through. Everywhere else they're shut: what's built of them alone
holds air, all but its hatches and hangar doors that open outside. Put them on one height: their floors are FLOOR over
their foot.

The lights, screens and cushions have looks of their own (LOOKS), whatever else the building's of.
"""
import math

from . import csg

WALL, FLOOR, LINTEL = 0.15, 0.20, 0.15                   # metres: how thick they are; how high one stands in them
REACH = 0.35                                             # how far a corridor's end reaches for what's there
CAR = 0.05
FIRST = 1000                                             # (looks from there on are these)
_LOOKS = {
    "light": ("lit", (1.0, 0.95, 0.86), 2.4), "blue": ("lit", (0.10, 0.42, 0.75), 1.3),
    "amber": ("lit", (1.0, 0.55, 0.12), 1.8), "green": ("lit", (0.16, 0.85, 0.42), 1.5),
    "red": ("lit", (1.0, 0.13, 0.09), 1.6), "deck": ("grille", (0.34, 0.36, 0.40)),
    "dark": ("composite", (0.09, 0.10, 0.12)), "hazard": ("hazard", (0.92, 0.74, 0.18)),
    "metal": ("metal", (0.55, 0.57, 0.60)), "glass": ("glass", (0.38, 0.55, 0.64)),
    "cushion": ("cloth", (0.15, 0.20, 0.29)), "sheet": ("cloth", (0.62, 0.66, 0.70)),
}
LOOKS = {FIRST + k: v for k, v in enumerate(_LOOKS.values())}
NAMED = {FIRST + k: f"own {n}" for k, n in enumerate(_LOOKS)}
_N = {n: FIRST + k for k, n in enumerate(_LOOKS)}
LIGHT, DECK, DARK, HAZARD, METAL = (_N[n] for n in ("light", "deck", "dark", "hazard", "metal"))

HOLLOW = ("chamber", "corridor", "airlock", "crawlway", "shaft", "lift")
WALLS = ("bulkhead", "plating")
STAND = ("helm", "console", "screen", "seat", "sleeper", "bunk", "locker")
NAMES = (*HOLLOW, "hatch", *WALLS, *STAND, "hangar", "porthole")
HATCHES, PORTS = ("single", "double", "round"), ("round", "wide", "wall")
HANGARS = ("plain", "shielded")                          # (the second's field keeps the air in while it's open)
SETS = ("hatch", "hangar", "porthole")                   # these go in a wall
LEAF = 0.09                                              # how thick each part of a hangar's door is
LEAST = {"chamber": (1.2, 1.2, 1.2), "corridor": (0.8, 1.2, 1.2), "airlock": (1.6, 1.6, 1.4), "lift": (1.6, 2.6, 1.6),
         "crawlway": (0.6, 0.7, 0.7), "shaft": (0.7, 0.6, 0.7), "hatch": (0.4, 0.4, 0.05),
         "hangar": (2.0, 2.0, 0.05), "porthole": (0.25, 0.25, 0.02)}         # (and the rest: 0.1)


class Mouth:
    """Where one may be open to others: hole (what's cut out of its own shell, and of theirs), always: whether it's open
    to nothing, too; else only if near (places just outside it) are all in another's shell or inside, and far are
    inside it. own: whether its own shell has the hole."""
    __slots__ = ("hole", "always", "near", "far", "own")

    def __init__(self, hole, always=False, near=(), far=(), own=True):
        self.hole, self.always, self.near, self.far, self.own = hole, always, list(near), list(far), own

    def moved(self, m):
        def at(p):
            return tuple(sum(m[k][j] * p[j] for j in range(3)) + m[k][3] for k in range(3))
        return Mouth(self.hole.moved(m), self.always, map(at, self.near), map(at, self.far), self.own)


def _mouth(outline, a, b, always=False):
    """One through the end of what goes along x: from a (in it) to b (out of it), its own end being REACH before b."""
    e = 1 if b > a else -1
    u, v = (sum(p[k] for p in outline) / len(outline) for k in (0, 1))
    pts = [(u + (p - u) * 0.99, v + (q - v) * 0.99) for p, q in outline]
    return Mouth(_along(outline, min(a, b), max(a, b), None), always,
                 [(b - e * (REACH - 0.02), q, p) for p, q in pts], [(b, q, p) for p, q in pts])


class Part:
    """What one's made of, on its foot at 0, 0, 0: shells ([csg.Shape], that others make room in), void (a csg.Shape,
    or None: what's inside it), mouths ([Mouth]), rows (as joinery has them) that stay, that fit what's round them, and
    that move: [(hinge, how far, rows, the way, its kind, its group)]."""

    def __init__(self):
        self.shells, self.void, self.mouths, self.stay, self.fit, self.move = [], None, [], [], [], []


def _at(x=0.0, y=0.0, z=0.0):
    return ((1, 0, 0, x), (0, 1, 0, y), (0, 0, 1, z), (0, 0, 0, 1))


def _along(outline, a, b, look):
    """A convex outline [(z, y)], drawn along x from a to b."""
    n = len(outline)
    pts = [(e, v, u) for e in (a, b) for u, v in outline]
    return csg.convex(pts, [tuple(range(n)), tuple(range(n, 2 * n))] +
                      [(k, (k + 1) % n, (k + 1) % n + n, k + n) for k in range(n)], look)


def _ring(wide, low, high, sides=12):
    """A round outline [(z, y)]."""
    r, mid, up = wide / 2 / math.cos(math.pi / sides), (low + high) / 2, (high - low) / 2 / math.cos(math.pi / sides)
    return [(r * math.cos(2 * math.pi * (k + 0.5) / sides), mid + up * math.sin(2 * math.pi * (k + 0.5) / sides))
            for k in range(sides)]


def _bevelled(x, z, c):
    """A rectangle's outline [(x, z)] with its corners off."""
    a, b = x / 2, z / 2
    return [(a, c - b), (a, b - c), (a - c, b), (c - a, b), (-a, b - c), (-a, c - b), (c - a, -b), (a - c, -b)]


def _section(wide, low, high, top, foot):
    """A corridor's outline [(z, y)]: bevelled over your head, and a little at its foot."""
    a = wide / 2
    return [(a, low + foot), (a, high - top), (a - top, high), (top - a, high), (-a, high - top), (-a, low + foot),
            (foot - a, low), (a - foot, low)]


def part(s, inner, outer):
    """A step's Part. outer, inner: the numbers of its two looks."""
    q = Part()
    globals()["_" + s.name](q, s.fields, *s.fields["size"], outer, inner)
    return q


# ------------------------------------------------------------------ hollow
def _chamber(q, f, x, y, z, c, t):
    bevel = min(0.5, x / 5, z / 5)
    ix, iz, ib = x - 2 * WALL, z - 2 * WALL, max(0.02, bevel - WALL * 0.586)
    plan = _bevelled(ix, iz, ib)
    hull = csg.drawn(_bevelled(x, z, bevel), y, c)
    q.shells.append(csg.cut(hull, csg.drawn(plan, y - 2 * WALL, None, WALL), t))
    q.void = csg.drawn(plan, y - WALL - FLOOR, None, FLOOR)
    q.shells.append(csg.drawn(plan, FLOOR - WALL, DECK, WALL))
    top = y - WALL
    for e in (-1, 1):                                    # a dark foot and a line of light along the long sides
        long, off = (ix, iz) if x >= z else (iz, ix)
        for high, deep, tall, look in ((FLOOR, 0.05, 0.14, DARK), (top - 0.12, 0.16, 0.12, DARK),
                                       (top - 0.145, 0.10, 0.025, LIGHT)):
            size = (long - 2 * ib - 0.1, tall, deep)
            at = (0, high, e * (off - deep) / 2)
            if x < z:
                size, at = size[::-1], at[::-1]
            q.fit.append(("box", at, size, look, {}))
    n = max(1, int(max(x, z) / 3.2))                     # and lamps over your head
    for k in range(n):
        at = (max(x, z) - 2 * WALL) * ((k + 0.5) / n - 0.5)
        for size, high, look in ((0.9, 0.05, DARK), (0.74, 0.07, LIGHT)):
            size = (size, high, 0.34 if look == DARK else 0.2)
            at_ = (at, top - high, 0)
            q.fit.append(("box", at_ if x >= z else at_[::-1], size if x >= z else size[::-1], look, {}))


def _tunnel(q, x, y, z, c, t, always=False):
    """A corridor's shell, its inside and its ends."""
    top = min(0.45, z / 4, y / 5)
    outer = _section(z, 0.0, y, top + 0.09, 0.18)
    inner = _section(z - 2 * WALL, WALL, y - WALL, top, 0.0001 + 0.06)
    end = 0.10
    q.shells.append(csg.cut(_along(outer, -x / 2, x / 2, c), _along(inner, end - x / 2, x / 2 - end, None), t))
    free = _section(z - 2 * WALL, FLOOR, y - WALL, top, 0.01)
    q.void = _along(free, end - x / 2, x / 2 - end, None)
    q.shells.append(_along([(-z / 2 + WALL + 0.01, WALL), (z / 2 - WALL - 0.01, WALL),
                            (z / 2 - WALL - 0.001, FLOOR), (-z / 2 + WALL + 0.001, FLOOR)], end - x / 2, x / 2 - end,
                           DECK))
    if not always:
        for e in (-1, 1):
            q.mouths.append(_mouth(free, e * (x / 2 - end - 0.02), e * (x / 2 + REACH)))
    return end, top


def _ribs(q, x, y, z, top, t, many, edge=0.3):
    """Frames round a corridor, and its lights between them."""
    w = z / 2 - WALL
    for k in range(many + 1):
        at = (x - 2 * edge) * (k / many - 0.5)
        for e in (-1, 1):
            q.fit.append(("box", (at, FLOOR, e * (w - 0.04)), (0.14, y - WALL - FLOOR - top, 0.08), DARK, {}))
        q.fit.append(("box", (at, y - WALL - 0.08, 0), (0.14, 0.08, 2 * (w - top)), DARK, {}))
    for k in range(many):
        at, long = (x - 2 * edge) * ((k + 0.5) / many - 0.5), (x - 2 * edge) / many - 0.3
        if long > 0.1:
            q.fit.append(("box", (at, y - WALL - 0.03, 0), (long, 0.03, 0.22), LIGHT, {}))
            for e in (-1, 1):
                q.fit.append(("box", (at, FLOOR + 0.95, e * (w - 0.035)), (long, 0.05, 0.07), METAL, {}))


def _corridor(q, f, x, y, z, c, t):
    _, top = _tunnel(q, x, y, z, c, t)
    _ribs(q, x, y, z, top, t, max(1, round(x / 2.2)))


def _airlock(q, f, x, y, z, c, t):
    _, top = _tunnel(q, x, y, z, c, t, True)
    wide, high = min(1.3, z - 2 * WALL - 0.3), min(2.1, y - WALL - FLOOR - 0.12)
    _ribs(q, x, y, z, top, t, 1, 0.55)
    for g, e in enumerate((-1, 1)):
        at = e * (x / 2 - 0.05)
        q.mouths.append(_mouth([(-wide / 2, FLOOR), (wide / 2, FLOOR), (wide / 2, FLOOR + high),
                                (-wide / 2, FLOOR + high)], e * (x / 2 - 0.45), e * (x / 2 + REACH), True))
        _slides(q, at, 0.0, wide, high, t, g, turn=90)
        q.stay.append(("box", (e * (x / 2 - 0.42), FLOOR, 0), (0.28, 0.012, z - 2 * WALL - 0.1), HAZARD, {}))
        q.stay.append(("box", (e * (x / 2 - 0.16), FLOOR + high + 0.10, 0), (0.06, 0.07, 0.5), _N["amber"], {}))


def _slides(q, x, z, wide, high, look, group=0, turn=0, y=FLOOR, halves=2, thin=0.06):
    """A hatch's leaves, in two halves or one, that go into the wall on either side; and what's round it."""
    def put(at, size, look, of):
        a, b, d = at
        of.append(("box", (x + d if turn else x + a, y + b, z - a if turn else z + d),
                   size[::-1] if turn else size, look, {}))
    for e in (-1, 1) if halves == 2 else (1, ):
        rows, w = [], wide / halves + 0.03
        mid = e * (w / 2 - 0.001) if halves == 2 else 0.0
        put((mid, 0.0, 0), (w - 0.004, high + 0.02, thin), look, rows)
        put((mid, high * 0.44, 0), (w - 0.004, high * 0.10, thin + 0.02), DARK, rows)
        put((e * 0.05 if halves == 2 else 0.0, high * 0.2, 0), (0.03, high * 0.6, thin + 0.016), HAZARD, rows)
        far = (w - 0.06) * e
        way = (0.0, 0.0, -1.0) if turn else (1.0, 0.0, 0.0)
        q.move.append(((0.0, 0.0, 0.0), far, rows, way, "slide", group))
    for e in (-1, 1):
        for d in (-1, 1):
            put((e * (wide / 2 + 0.05), 0, d * (WALL / 2 + 0.02)), (0.10, high + 0.10, 0.05), DARK, q.stay)
    for d in (-1, 1):
        put((0, high, d * (WALL / 2 + 0.02)), (wide, 0.10, 0.05), DARK, q.stay)
        put((wide / 2 + 0.24, 1.05, d * (WALL / 2 + 0.01)), (0.13, 0.22, 0.05), DARK, q.stay)
        put((wide / 2 + 0.24, 1.17, d * (WALL / 2 + 0.03)), (0.08, 0.05, 0.03), _N["green"], q.stay)


def _hatch(q, f, x, y, z, c, t):
    deep = max(z, 0.25) + 0.25
    if f["kind"] == "round":
        r = min(x, y)
        ring = [(u, v) for u, v in _ring(r, 0.0, r, 16)]
        q.mouths.append(Mouth(_along(ring, -deep / 2, deep / 2, None).moved(_side), True, own=False))
        q.stay.append(("tube", (0, r / 2, -z / 2 - 0.03), (r + 0.16, z + 0.06, r + 0.16), t,
                       {"thick": 0.10, "sides": 24, "turn": (0, 90, 0)}))
        leaf = [("can", (0, r / 2, -0.04), (r - 0.05, 0.08, r - 0.05), c, {"sides": 24, "turn": (0, 90, 0)})]
        for e in (-1, 1):                                # (its wheel, on both sides)
            leaf.append(("torus", (0, r / 2, e * 0.10 - 0.015), (r * 0.42, 0.03, r * 0.42), METAL,
                         {"sides": 20, "turn": (0, 90, 0)}))
            leaf.append(("box", (0, r / 2 - 0.015, e * 0.07), (r * 0.40, 0.03, 0.09), METAL, {}))
        pin = -r / 2 + 0.02
        q.move.append(((pin, 0.0, 0.0), 105.0, leaf, (0, 1, 0), "turn", 0))
        return
    hole = [(-x / 2, 0.0), (x / 2, 0.0), (x / 2, y), (-x / 2, y)]
    q.mouths.append(Mouth(_along(hole, -deep / 2, deep / 2, None).moved(_side), True, own=False))
    _slides(q, 0.0, 0.0, x, y, c, 0, 0, 0.0, 1 if f["kind"] == "single" else 2)


def _through(q, outline, z):
    """What goes in a wall makes its hole: outline: [(x, y)]."""
    deep = max(z, 0.25) + 0.25
    q.mouths.append(Mouth(_along(outline, -deep / 2, deep / 2, None).moved(_side), True, own=False))


def sections(y):
    """How many parts a hangar's door that's so high is of: one stays over the opening, and the others go up to it."""
    return max(3, min(8, round(y / 1.5)))


def _hangar(q, f, x, y, z, c, t):
    n = sections(y)
    _through(q, [(-x / 2, 0.0), (x / 2, 0.0), (x / 2, y), (-x / 2, y)], z)
    deep = max(z, n * LEAF + 0.06, 0.34)
    put, high = q.stay.append, y / n
    for e in (-1, 1):                                    # posts, a beam, and a sill that's flush
        put(("box", (e * (x / 2 + 0.17), 0, 0), (0.36, y + 0.35, deep), t, {}))
        for d in (-1, 1):
            put(("box", (e * (x / 2 + 0.17), 0.1, d * deep / 2), (0.20, y * 0.9, 0.05), HAZARD, {}))
            put(("box", (e * x * 0.3, y + 0.10, d * deep / 2), (min(1.6, x * 0.12), 0.10, 0.06), _N["amber"], {}))
        put(("box", (e * x * 0.15, y + 0.12, deep / 2), (x * 0.14, 0.08, 0.10), LIGHT, {}))    # (and it's lit outside)
    put(("box", (0, y - 0.01, 0), (x, 0.34, deep), t, {}))
    put(("box", (0, -0.02, 0), (x, 0.03, deep), HAZARD, {}))
    for d in (-1, 1):                                    # (what opens it, by your hand, on both sides)
        put(("box", (x / 2 + 0.17, 1.00, d * (deep / 2 + 0.03)), (0.24, 0.36, 0.10), DARK, {}))
        put(("box", (x / 2 + 0.17, 1.18, d * (deep / 2 + 0.085)), (0.15, 0.10, 0.03), _N["green"], {}))
    ribs = max(2, round(x / 2.5))
    for k in range(n):
        off, up = (k - (n - 1) / 2) * LEAF, k * high
        tall = high + (0.05 if k < n - 1 else -0.01)
        rows = [("box", (0, up, off), (x - 0.01, tall, LEAF), c, {})]
        if k in (0, n - 1):                              # (only those at the ends have room for more than paint)
            d = -1 if k == 0 else 1
            for j in range(ribs):
                rows.append(("box", (x * ((j + 0.5) / ribs - 0.5), up + high * 0.2, off + d * (LEAF / 2 + 0.01)),
                             (x / ribs * 0.72, high * 0.6, 0.05), t, {}))
            if k == 0:
                rows.append(("box", (0, up, off - LEAF / 2 - 0.012), (x - 0.02, high * 0.12, 0.05), HAZARD, {}))
        if k == n - 1:
            q.stay += rows
        else:
            q.move.append(((0.0, 0.0, 0.0), (n - 1 - k) * high, rows, (0, 1, 0), "slide", 0))


def _porthole(q, f, x, y, z, c, t):
    glass, deep = _N["glass"], max(z, 0.2) + 0.08
    high, wide = (min(x, y) + 0.10, 0.3) if f["kind"] == "round" else (y + 0.08, min(1.6, x * 0.5))
    q.stay.append(("box", (0, high, deep / 2 + 0.02), (wide, 0.05, 0.10), LIGHT, {}))      # a lamp on what's outside
    if f["kind"] == "round":
        r = min(x, y)
        _through(q, _ring(r, 0.0, r, 20), z)
        q.stay.append(("tube", (0, r / 2, -deep / 2), (r + 0.18, deep, r + 0.18), t,
                       {"thick": 0.11, "sides": 32, "turn": (0, 90, 0)}))
        q.stay.append(("can", (0, r / 2, -0.03), (r + 0.01, 0.06, r + 0.01), glass, {"sides": 32, "turn": (0, 90, 0)}))
        for k in range(8):                               # (its bolts)
            a = math.pi * (k + 0.5) / 4
            for e in (-1, 1):
                q.stay.append(("box", ((r / 2 + 0.035) * math.cos(a), r / 2 + (r / 2 + 0.035) * math.sin(a) - 0.02,
                                       e * deep / 2), (0.04, 0.04, 0.02), DARK, {}))
        return
    put, rim = q.stay.append, 0.07
    _through(q, [(-x / 2, 0.0), (x / 2, 0.0), (x / 2, y), (-x / 2, y)], z)
    put(("box", (0, 0, 0), (x + 0.01, y + 0.005, 0.06), glass, {}))
    for e in (-1, 1):
        put(("box", (e * (x / 2 + 0.01), 0, 0), (2 * rim, y + rim, deep), t, {}))
        put(("box", (0, -rim if e < 0 else y - rim, 0), (x + 4 * rim - 0.02, 2 * rim, deep + 0.01), t, {}))
    if f["kind"] == "wall":                              # and a post every so often, with a rail at your hand's height
        n = max(1, round(x / 1.6))
        for k in range(1, n):
            put(("box", (x * (k / n - 0.5), 0, 0), (0.07, y, deep * 0.7), t, {}))
        if y > 1.6:
            put(("box", (0, 1.0, 0), (x, 0.05, deep * 0.6), t, {}))


_side = ((0, 0, 1, 0), (0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, 0, 1))      # (what's drawn along x, along z)
_up = ((0, 1, 0, 0), (1, 0, 0, 0), (0, 0, -1, 0), (0, 0, 0, 1))         # (and upwards)


def _tube(q, long, wide, high, c, t):
    """A round tube along x with its middle at y = 0, and its rungs."""
    wall = 0.08
    a, b = _ring(wide, -high / 2, high / 2), _ring(wide - 2 * wall, wall - high / 2, high / 2 - wall)
    q.shells.append(csg.cut(_along(a, -long / 2, long / 2, c), _along(b, 0.08 - long / 2, long / 2 - 0.08, None), t))
    q.void = _along(b, 0.08 - long / 2, long / 2 - 0.08, None)
    for e in (-1, 1):
        q.mouths.append(_mouth(b, e * (long / 2 - 0.10), e * (long / 2 + REACH)))
    return wall


def _crawlway(q, f, x, y, z, c, t):
    wall = _tube(q, x, z, y, c, t)
    q.shells = [s.moved(_at(y=y / 2)) for s in q.shells]
    q.void = q.void.moved(_at(y=y / 2))
    q.mouths = [h.moved(_at(y=y / 2)) for h in q.mouths]
    n = max(1, round(x / 0.6))
    for k in range(n):                                   # hoops to pull yourself along by, and lights between
        at = x * ((k + 0.5) / n - 0.5)
        for e in (-1, 1):
            q.fit.append(("box", (at, y * 0.5 - 0.02, e * (z / 2 - wall - 0.10)), (0.035, 0.04, 0.05), METAL, {}))
            q.fit.append(("box", (at, y * 0.5 - 0.16, e * (z / 2 - wall - 0.085)), (0.035, 0.32, 0.035), METAL, {}))
        if k % 2 == 0:
            q.fit.append(("box", (at, y - wall - 0.075, 0), (0.3, 0.04, 0.1), LIGHT, {}))
    q.fit.append(("box", (0, wall, 0), (x - 0.2, 0.05, z * 0.42), DECK, {}))


def _shaft(q, f, x, y, z, c, t):
    wall = _tube(q, y, z, x, c, t)
    m = [list(r) for r in _up]
    m[1][3] = y / 2
    q.shells = [s.moved(m) for s in q.shells]
    q.void = q.void.moved(m)
    q.mouths = [h.moved(m) for h in q.mouths]
    n = max(1, round((y - 0.3) / 0.3))
    for e in (-1, 1):                                    # (its ladder goes on down into a room it comes out in)
        q.stay.append(("box", (e * 0.2, 0.1, wall + 0.14 - z / 2), (0.04, y - 0.2, 0.04), METAL, {}))
    for k in range(n):
        up = 0.15 + (y - 0.3) * (k + 0.5) / n
        q.stay.append(("box", (0, up, wall + 0.14 - z / 2), (0.40, 0.035, 0.035), METAL, {}))
    for k in range(max(1, round(y / 1.5))):
        at = y * ((k + 0.5) / max(1, round(y / 1.5)))
        q.fit.append(("box", (0, at, z / 2 - wall - 0.05), (0.12, 0.3, 0.04), LIGHT, {}))


def stops(s):
    """How high a lift's floors are over its foot."""
    y, step = s["size"][1], s["storey"]
    return [k * step for k in range(max(1, int((y - 2.5) / step + 1e-6) + 1))]


def _lift(q, f, x, y, z, c, t):
    plan = _bevelled(x - 2 * WALL, z - 2 * WALL, 0.15)
    q.shells.append(csg.cut(csg.drawn(_bevelled(x, z, 0.24), y, c), csg.drawn(plan, y - 2 * WALL, None, WALL), t))
    q.void = csg.drawn(plan, y - WALL - FLOOR, None, FLOOR)
    step = f["storey"]
    floors = [k * step for k in range(max(1, int((y - 2.5) / step + 1e-6) + 1))]
    for up in floors:
        high = min(2.1, y - WALL - FLOOR - up - 0.05)
        for turn, off, wide in ((False, x / 2, z), (True, z / 2, x)):
            w = min(1.3, wide - 0.8) / 2
            for e in (-1, 1):
                hole = _mouth([(-w, up + FLOOR), (w, up + FLOOR), (w, up + FLOOR + high), (-w, up + FLOOR + high)],
                              e * (off - WALL - 0.1), e * (off + REACH))
                q.mouths.append(hole.moved(_side) if turn else hole)
    for a in (-1, 1):                                    # its rails, and a light up each corner
        for b in (-1, 1):
            q.fit.append(("box", (a * (x / 2 - WALL - 0.12), WALL, b * (z / 2 - WALL - 0.12)),
                          (0.06, y - 2 * WALL, 0.06), LIGHT if a == b else METAL, {}))
    w, d = x - 2 * WALL - 0.36, z - 2 * WALL - 0.36
    car = [("box", (0, FLOOR - CAR, 0), (w, CAR, d), DECK, {}),
           ("box", (w / 2 - 0.06, FLOOR, d / 2 - 0.06), (0.10, 1.05, 0.10), METAL, {}),
           ("box", (w / 2 - 0.10, FLOOR + 1.05, d / 2 - 0.10), (0.22, 0.05, 0.22), DARK, {}),
           ("box", (w / 2 - 0.10, FLOOR + 1.10, d / 2 - 0.10), (0.15, 0.015, 0.15), _N["blue"], {})]
    q.move.append(((0.0, 0.0, 0.0), max(floors[-1], 0.01), car, (0, 1, 0), "lift", 0))


# ------------------------------------------------------------------ walls
def _bulkhead(q, f, x, y, z, c, t):
    q.shells.append(csg.box((x, y, z), c))
    n = max(1, round(x / 1.5))
    for e in (-1, 1):
        off = e * (z / 2 + 0.02)
        q.fit.append(("box", (0, 0, off), (x, 0.14, 0.04), DARK, {}))
        q.fit.append(("box", (0, y * 0.42, off), (x, 0.06, 0.05), t, {}))
        for k in range(n + 1):
            q.fit.append(("box", ((x - 0.12) * (k / n - 0.5), 0.14, off), (0.12, y - 0.14, 0.05), t, {}))
        q.fit.append(("box", (0, y - 0.10, off), (x - 0.24, 0.03, 0.05), LIGHT, {}))


def _plating(q, f, x, y, z, c, t):
    """Armour outside: plates of several sizes, a vent or two and a line of pipe, the same each time."""
    q.shells.append(csg.box((x, y, z), c))
    nx, ny = max(1, round(x / 1.2)), max(1, round(y / 0.9))
    for i in range(nx):
        for j in range(ny):
            k = (i * 7 + j * 13 + i * j) % 6
            w, h = x / nx, y / ny
            at = (x * ((i + 0.5) / nx - 0.5), y * j / ny + 0.03)
            deep = (0.05, 0.08, 0.03, 0.06, 0.04, 0.10)[k]
            look = DECK if k == 5 else t if k in (1, 4) else c
            for e in (-1, 1):
                q.fit.append(("box", (*at, e * (z / 2 + deep / 2)), (w - 0.06, h - 0.06, deep), look, {}))
    for e in (-1, 1):
        q.fit.append(("can", (-x / 2 + 0.05, y * 0.5, e * (z / 2 + 0.12)), (0.07, x - 0.1, 0.07), METAL,
                      {"sides": 8, "turn": (0, 0, -90)}))


# ------------------------------------------------------------------ what stands in them
def _shared(x, y, z, usual):
    """What takes a row of something usual's size to this size."""
    k = x / usual[0], y / usual[1], z / usual[2]

    def row(name, at, size, look, **more):
        turn = more.get("turn", (0.0, 0.0, 0.0))
        size = tuple(v * k[a] for a, v in enumerate(size)) if not any(turn) else \
            tuple(v * min(k) for v in size)
        if "thick" in more:
            more["thick"] *= min(k)
        return name, tuple(v * k[a] for a, v in enumerate(at)), size, look, more
    return row


def _desk(q, row, c, t, wide):
    """A console's body, that one stands or sits behind at +z: a foot, a sloped board and a screen over it."""
    put = q.stay.append
    put(row("box", (0, 0, -0.10), (wide * 0.92, 0.70, 0.45), c, top=(1.0, 0.85)))
    put(row("box", (0, 0, -0.10), (wide * 0.94, 0.08, 0.50), DARK))
    put(row("box", (0, 0.70, 0), (wide, 0.06, 0.75), t))
    put(row("box", (0, 0.755, 0.10), (wide * 0.94, 0.05, 0.42), DARK, turn=(0, 8, 0)))
    n = max(3, int(wide / 0.16))
    for k in range(n):
        for j in range(2):
            look = (_N["blue"], _N["amber"], _N["green"], METAL, _N["blue"], _N["red"], METAL)[(k * 3 + j * 5) % 7]
            put(row("box", (wide * 0.86 * ((k + 0.5) / n - 0.5), 0.80 + 0.018 * (1 - j), 0.04 + 0.13 * j),
                    (0.09, 0.02, 0.07), look))


def _console(q, f, x, y, z, c, t):
    row = _shared(x, y, z, (1.6, 1.35, 0.8))
    _desk(q, row, c, t, 1.6)
    for a in (-1, 0, 1):
        q.stay.append(row("box", (a * 0.50, 0.90, -0.26), (0.47, 0.40, 0.04), DARK, turn=(-a * 14.0, -10, 0)))
        q.stay.append(row("box", (a * 0.50 - a * 0.007, 0.925, -0.234), (0.42, 0.35, 0.02),
                          _N["blue" if a else "green"], turn=(-a * 14.0, -10, 0)))


def _helm(q, f, x, y, z, c, t):
    row = _shared(x, y, z, (1.8, 1.45, 1.0))
    _desk(q, row, c, t, 1.8)
    put = q.stay.append
    for a in (-1, 1):
        put(row("box", (a * 0.58, 0.92, -0.28), (0.56, 0.46, 0.04), DARK, turn=(-a * 20.0, -10, 0)))
        put(row("box", (a * 0.573, 0.945, -0.252), (0.50, 0.40, 0.02), _N["blue"], turn=(-a * 20.0, -10, 0)))
    put(row("can", (0, 0.76, 0.30), (0.07, 0.24, 0.07), METAL, sides=10))             # the wheel, and a lever
    put(row("torus", (0, 1.12, 0.38), (0.40, 0.035, 0.40), DARK, arc=360.0, sides=24, turn=(0, 70, 0)))
    put(row("box", (0, 0.97, 0.33), (0.34, 0.05, 0.04), METAL))
    put(row("box", (0.42, 0.79, 0.24), (0.10, 0.05, 0.24), METAL))
    put(row("box", (0.42, 0.82, 0.22), (0.03, 0.17, 0.03), METAL))
    put(row("ball", (0.42, 0.97, 0.22), (0.07, 0.07, 0.07), _N["red"], sides=12))


def _screen(q, f, x, y, z, c, t):
    row = _shared(x, y, z, (1.4, 0.9, 0.1))
    put = q.stay.append
    put(row("box", (0, 0, 0), (1.4, 0.9, 0.07), c))
    put(row("box", (0, 0.16, 0.035), (1.28, 0.68, 0.02), _N["blue"]))
    for k in range(4):                                   # (a few lines of it that say how things are, in bars)
        put(row("box", (-0.42 + 0.14 * k, 0.24, 0.047), (0.09, 0.14 + 0.09 * ((k * 3 + 1) % 4), 0.008), _N["green"]))
    put(row("torus", (0.32, 0.50, 0.046), (0.42, 0.016, 0.42), _N["amber"], sides=24, turn=(0, 90, 0)))
    for k in range(7):
        put(row("box", (-0.55 + 0.16 * k, 0.05, 0.04), (0.10, 0.06, 0.03),
                (_N["amber"], METAL, _N["green"], METAL, _N["red"], METAL, METAL)[k]))


def _seat(q, f, x, y, z, c, t):
    row = _shared(x, y, z, (0.75, 1.35, 0.8))
    put = q.stay.append
    put(row("can", (0, 0, 0), (0.55, 0.05, 0.55), DARK, sides=16))
    put(row("can", (0, 0.05, 0), (0.12, 0.33, 0.12), METAL, sides=12))
    put(row("box", (0, 0.36, 0.02), (0.58, 0.08, 0.58), c))
    put(row("box", (0, 0.44, 0.04), (0.48, 0.07, 0.52), _N["cushion"], top=(0.94, 0.94)))
    put(row("box", (0, 0.42, -0.28), (0.58, 0.72, 0.09), c, turn=(0, -8, 0)))
    put(row("box", (0, 0.50, -0.22), (0.44, 0.58, 0.07), _N["cushion"], turn=(0, -8, 0)))
    put(row("box", (0, 1.15, -0.37), (0.30, 0.19, 0.10), _N["cushion"], turn=(0, -8, 0)))
    for e in (-1, 1):
        put(row("box", (e * 0.32, 0.38, -0.05), (0.05, 0.28, 0.07), METAL))
        put(row("box", (e * 0.32, 0.66, 0.02), (0.09, 0.045, 0.40), DARK))
        put(row("box", (e * 0.32, 0.705, 0.14), (0.05, 0.01, 0.08), _N["blue" if e > 0 else "amber"]))


def _sleeper(q, f, x, y, z, c, t):
    """A pod to lie in for a long way: its lid's glass, and lifts."""
    row = _shared(x, y, z, (1.05, 1.05, 2.3))
    put = q.stay.append
    put(row("box", (0, 0, 0), (0.80, 0.25, 1.9), DARK))
    put(row("box", (0, 0.25, 0), (1.05, 0.10, 2.3), c))
    for e in (-1, 1):
        put(row("box", (e * 0.475, 0.35, 0), (0.10, 0.30, 2.3), c))
        put(row("box", (0, 0.35, e * 1.09), (0.85, 0.30, 0.12), c))
        put(row("box", (e * 0.528, 0.45, 0), (0.012, 0.05, 2.0), _N["blue"]))
    put(row("box", (0, 0.35, 0), (0.85, 0.10, 2.06), _N["sheet"]))
    put(row("box", (0, 0.45, -0.80), (0.50, 0.08, 0.34), _N["sheet"], top=(0.8, 0.8)))
    put(row("box", (0, 0.35, 1.155), (0.40, 0.20, 0.02), DARK))
    put(row("box", (-0.08, 0.41, 1.165), (0.18, 0.09, 0.012), _N["green"]))
    put(row("box", (0.12, 0.43, 1.165), (0.06, 0.05, 0.012), _N["amber"]))
    lid = [row("box", (0, 0.65, e * 1.10), (1.05, 0.30, 0.10), c, top=(0.7, 1.0)) for e in (-1, 1)]
    lid += [row("box", (0, 0.65, 0), (1.03, 0.29, 2.1), _N["glass"], top=(0.7, 1.0)),
            row("box", (0, 0.94, 0), (0.10, 0.03, 2.1), c)]
    q.move.append((tuple(row("box", (-0.525, 0.65, 0), (1, 1, 1), 0)[1]), 70.0, lid, (0, 0, 1), "lid", 0))


def _bunk(q, f, x, y, z, c, t):
    row = _shared(x, y, z, (1.0, 2.1, 2.1))
    put = q.stay.append
    for up in (0.30, 1.35):
        put(row("box", (0, up, 0), (1.0, 0.10, 2.1), c))
        put(row("box", (0, up + 0.10, 0), (0.88, 0.14, 1.98), _N["sheet"]))
        put(row("box", (0, up + 0.24, 0.30), (0.90, 0.03, 1.35), _N["cushion"]))
        put(row("box", (0, up + 0.24, -0.78), (0.55, 0.09, 0.32), _N["sheet"], top=(0.85, 0.85)))
        put(row("box", (-0.45, up + 0.62, -0.85), (0.04, 0.05, 0.25), LIGHT))
    for a in (-1, 1):
        for b in (-1, 1):
            put(row("box", (a * 0.47, 0, b * 1.02), (0.06, 2.1, 0.06), METAL))
    for k in range(5):
        put(row("box", (0.47, 0.30 + 0.28 * k, 0.85), (0.035, 0.035, 0.32), METAL))


def _locker(q, f, x, y, z, c, t):
    row = _shared(x, y, z, (0.8, 2.0, 0.55))
    put = q.stay.append
    for e in (-1, 1):
        put(row("box", (e * 0.385, 0, 0), (0.03, 2.0, 0.55), c))
    put(row("box", (0, 0, -0.26), (0.74, 2.0, 0.03), c))
    for up in (0.0, 1.45, 1.97):
        put(row("box", (0, up, 0), (0.74, 0.03, 0.49), c))
    put(row("box", (0, 1.80, -0.20), (0.5, 0.03, 0.03), METAL))
    for e in (-1, 1):
        leaf = [row("box", (e * 0.196, 0.035, 0.262), (0.366, 1.93, 0.025), t),
                row("box", (e * 0.05, 0.95, 0.285), (0.025, 0.22, 0.03), METAL),
                row("box", (e * 0.20, 1.62, 0.277), (0.20, 0.10, 0.012), DARK)]
        pin = row("box", (e * 0.37, 0, 0.262), (1, 1, 1), 0)[1]
        q.move.append((tuple(pin), e * 105.0, leaf, (0, 1, 0), "turn", 0))
