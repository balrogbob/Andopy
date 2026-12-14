"""Plans of cyber megablocks: towers of a hundred storeys or so, 48 m square,
each storey a procibattle.plan storey, so kits/walkable.py can build any of
them on their own (a game builds the storeys near the player, by seed).

Every storey has the same bones (cells of 2 m, 24 x 24):

  units      a band five cells deep round the outside (north, south, west,
             east), cut into units that open off a corridor
  corridors  a ring inside the units; the north and south ones run out to
             the facade (where skybridges join on a sky lobby storey)
  core       across the north of the middle: two switchback stairs (cols 6-7
             and 16-17), two express lifts (cols 8-9: the street, every sky
             lobby and the top storey), three local lifts (cols 10-12: every
             storey of their zone, from a sky lobby up to the next) and a
             service room
  gallery    the middle, open to the corridors; on atrium storeys its middle
             (8 x 4 cells) is a void with rails round it, sometimes crossed by
             a bridge, and up through the mall a pair of escalators climbs it

Storeys are stacked by kind, bottom to top: the street (an entrance hall
with security gates, shops on the street, a loading dock), the mall (shops,
bars and a food court round an atrium, escalators), then zones of about
twenty storeys, each starting at a sky lobby (bars, shops, an arcade): hab
floors (small flats round a light well), capsule dorms, clinics, server
farms, hydroponic farms, corporate offices; and on top a deck with a
landing pad, two stair heads and the lift plant.

    p = megaplan.generate("arcology", seed=4)
    p.meta["kinds"][37]      # 'hab'
    print(p.ascii(37))

Variants: arcology (a bit of everything), hab_stack (mostly homes),
corp_spire (offices, servers and an executive top) and vertical_slum
(capsules and habs, a black-market mall). Standard library only.
"""

import random

from . import plan as P

N = 24              # cells across (48 m)
U = 5               # the unit bands' depth
CN, CS = 5, 18      # the north and south corridors' rows
CW, CE = 5, 18      # the west and east corridors' columns
CORE = (6, 10)      # the core's rows
STAIRS = (6, 16)    # the first column of each stair
EXPRESS = (8, 9)    # columns of the express lifts
LOCAL = (10, 11, 12)
SERVICE = (13, 16)
GALLERY = (6, 10, 18, 18)
ATRIUM = (8, 12, 16, 16)
BRIDGE = (11, 13)   # the columns a bridge over the atrium keeps

HEIGHTS = {"street": 4.5, "mall": 4.0, "sky_lobby": 4.5}
STOREY_KINDS = ["street", "mall", "sky_lobby", "hab", "capsule", "clinic", "server", "hydro", "office", "penthouse"]

VARIANTS = {
    "arcology": dict(floors=(90, 110), mall=3, zone=(16, 22),
                     mix={"hab": 5, "capsule": 2, "clinic": 1, "server": 1, "hydro": 2, "office": 2},
                     top="penthouse"),
    "hab_stack": dict(floors=(80, 100), mall=2, zone=(18, 24),
                      mix={"hab": 8, "capsule": 3, "clinic": 1, "hydro": 1}, top="hab"),
    "corp_spire": dict(floors=(100, 120), mall=2, zone=(14, 20),
                       mix={"office": 6, "server": 3, "clinic": 1, "hab": 1}, top="penthouse"),
    "vertical_slum": dict(floors=(70, 95), mall=4, zone=(20, 26),
                          mix={"capsule": 5, "hab": 5, "clinic": 2, "hydro": 1, "server": 1}, top="capsule"),
}
KINDS = list(VARIANTS)
RUNS = {"hab": (3, 6), "capsule": (2, 4), "clinic": (1, 2), "server": (2, 3), "hydro": (1, 3), "office": (2, 5),
        "penthouse": (1, 1)}
ATRIUM_KINDS = {"mall", "hab", "capsule"}   # storeys that open round a void when stacked

# the room kind of each storey's gallery and corridors
GALLERIES = {"street": "concourse", "mall": "mall_gallery", "sky_lobby": "sky_lobby", "hab": "hab_gallery",
             "capsule": "hab_gallery", "clinic": "clinic_hall", "server": "cooling_hall", "hydro": "hydro_hall",
             "office": "office_hall", "penthouse": "penthouse_hall"}
CORRIDORS = {"street": "promenade", "mall": "promenade", "sky_lobby": "promenade", "hab": "walkway",
             "capsule": "walkway", "server": "walkway", "hydro": "walkway"}
SHOPS = ["noodle_bar", "tech_shop", "clothes_shop", "bar", "arcade", "pawn_shop", "street_clinic", "food_stall"]
SERVICES = {"street": "security", "mall": "mall_toilets", "sky_lobby": "security", "hab": "laundry",
            "capsule": "laundry", "clinic": "utility", "server": "utility", "hydro": "utility",
            "office": "office_toilets", "penthouse": "utility"}


SERVED_BY = {"s": "N", "n": "S", "e": "W", "w": "E"}   # a band's entry side: the corridor (N, S, W, E) it opens on


class _Plate:
    """Rooms and doors of one storey."""

    def __init__(self, p, f):
        self.p, self.f = p, f

    def room(self, kind, i0, j0, i1, j1):
        r = P.Room(len(self.p.rooms), self.f, kind, (i0, j0, i1, j1))
        self.p.rooms.append(r)
        return r

    def door(self, a, cell, side, kind=None):
        n = self.p.neighbour(cell, side)
        b = self.p.room_at(self.f, n) if self.p.inside(n) else None
        d = {"floor": self.f, "cell": tuple(cell), "side": side, "rooms": (a.id, b.id if b else None)}
        if kind:
            d["kind"] = kind
        self.p.doors.append(d)
        return d

    def edges(self, a, b):
        """(cell of a, side toward b) along their shared edge, middle first."""
        out = []
        for c in a.cells:
            for side in P.SIDES:
                n = self.p.neighbour(c, side)
                if self.p.inside(n) and self.p.room_at(self.f, n) is b:
                    out.append((c, side))
        mid = ((a.rect[0] + a.rect[2] - 1) / 2, (a.rect[1] + a.rect[3] - 1) / 2)
        out.sort(key=lambda e: (abs(e[0][0] - mid[0]) + abs(e[0][1] - mid[1]), e[0], e[1]))
        return out

    def join(self, a, b, kind=None, count=1):
        for c, s in self.edges(a, b)[:count]:
            self.door(a, c, s, kind)


class _Band:
    """A band of units along one side, in its own frame: `a` along the band,
    `b` in from the corridor (0 next to it)."""

    def __init__(self, rect, entry):
        self.rect, self.entry = rect, entry
        i0, j0, i1, j1 = rect
        self.length = (i1 - i0) if entry in "ns" else (j1 - j0)
        self.depth = (j1 - j0) if entry in "ns" else (i1 - i0)

    def cells(self, a0, a1, b0, b1):
        """The (i0, j0, i1, j1) of a block of the band."""
        i0, j0, i1, j1 = self.rect
        if self.entry == "s":      # the corridor is south of the band
            return i0 + a0, j1 - b1, i0 + a1, j1 - b0
        if self.entry == "n":
            return i0 + a0, j0 + b0, i0 + a1, j0 + b1
        if self.entry == "e":
            return i1 - b1, j0 + a0, i1 - b0, j0 + a1
        return i0 + b0, j0 + a0, i0 + b1, j0 + a1

    def cell(self, a, b):
        i0, j0, _, _ = self.cells(a, a + 1, b, b + 1)
        return i0, j0

    @property
    def outer(self):
        return P.OPPOSITE[self.entry]


def _bands():
    return [_Band((0, 0, N, U), "s"), _Band((0, N - U, N, N), "n"), _Band((0, CN + 1, U, CS), "e"),
            _Band((N - U, CN + 1, N, CS), "w")]


def _cut(length, sizes, rng):
    """Split a length into pieces whose sizes come from `sizes` (a range), none under its low end."""
    lo, hi = sizes
    out, at = [], 0
    while at < length:
        s = rng.randint(lo, hi)
        if length - at - s < lo:
            s = length - at
        out.append((at, at + s))
        at += s
    return out


# --------------------------------------------------------------------------- units

def _hab(pl, band, a0, a1, corridor, rng, kind="hab"):
    """A small flat: a shower room and a bed alcove down one side, the rest
    one room (a kitchenette, a sofa, a screen) with the door."""
    w = a1 - a0
    flip = rng.random() < 0.5
    side = (a1 - 1, a1) if flip else (a0, a0 + 1)
    main = (a0, a1 - 1) if flip else (a0 + 1, a1)
    bath = pl.room("hab_bath", *band.cells(side[0], side[1], 0, 2))
    bed = pl.room("hab_bed", *band.cells(side[0], side[1], 2, band.depth))
    living = pl.room(kind, *band.cells(main[0], main[1], 0, band.depth))
    pl.join(living, bath)
    pl.join(living, bed, "open")
    mid = main[0] + (main[1] - main[0]) // 2 if w > 3 else main[0]
    pl.door(living, band.cell(mid, 0), band.entry, "hab")
    return [living, bath, bed]


def _whole(pl, band, a0, a1, kind, corridor, door="door", count=1):
    """A unit that is one room, through the band's whole depth."""
    r = pl.room(kind, *band.cells(a0, a1, 0, band.depth))
    span = list(range(a0, a1))
    span.sort(key=lambda a: abs(a - (a0 + a1 - 1) / 2))
    for a in span[:count]:
        pl.door(r, band.cell(a, 0), band.entry, door)
    return r


def _band_units(pl, band, kind, corridor, rng, f):
    """Fill a band of units for a storey of this kind."""
    if kind == "hab":
        for a0, a1 in _cut(band.length, (3, 4), rng):
            _hab(pl, band, a0, a1, corridor, rng)
        return
    if kind == "capsule":
        pieces = _cut(band.length, (4, 6), rng)
        wash = rng.randrange(len(pieces))
        for k, (a0, a1) in enumerate(pieces):
            if k == wash:   # a shared washroom off the dorm next to it, the rest capsules
                _whole(pl, band, a0, a0 + 2, "washroom", corridor)
                if a1 - a0 > 2:
                    _whole(pl, band, a0 + 2, a1, "capsule_dorm", corridor)
            else:
                _whole(pl, band, a0, a1, "capsule_dorm", corridor)
        return
    if kind in ("mall", "sky_lobby"):
        pool = SHOPS if kind == "mall" else ["bar", "noodle_bar", "arcade", "tech_shop", "gym"]
        for a0, a1 in _cut(band.length, (3, 4), rng):
            _whole(pl, band, a0, a1, rng.choice(pool), corridor, "open", count=a1 - a0)
        return
    if kind == "clinic":
        pool = ["ward", "surgery", "clinic_lab", "pharmacy", "ward"]
        for k, (a0, a1) in enumerate(_cut(band.length, (3, 6), rng)):
            room = pool[(k + rng.randrange(len(pool))) % len(pool)]
            _whole(pl, band, a0, a1, room, corridor, "glass" if room == "pharmacy" else "door")
        return
    if kind == "server":
        for a0, a1 in _cut(band.length, (6, 8), rng):
            _whole(pl, band, a0, a1, "server_room", corridor, "door")
        return
    if kind == "hydro":
        for a0, a1 in _cut(band.length, (6, 8), rng):
            _whole(pl, band, a0, a1, "hydro_farm", corridor, "door")
        return
    if kind in ("office", "penthouse"):
        if kind == "penthouse":
            pieces = _cut(band.length, (5, 8), rng)
            for k, (a0, a1) in enumerate(pieces):
                _whole(pl, band, a0, a1, ["exec_suite", "boardroom", "exec_lounge"][k % 3], corridor, "glass")
            return
        for a0, a1 in _cut(band.length, (4, 6), rng):
            room = rng.choice(["open_office", "open_office", "meeting", "private_office"])
            _whole(pl, band, a0, a1, room, corridor, "glass", count=2 if room == "open_office" else 1)
        return
    raise ValueError(kind)


def _street(pl, bands, corridors, rng):
    """The street storey: the entrance hall in the middle of the south (front)
    band, shops opening on the street, a loading dock and security at the back."""
    north, south, west, east = bands
    hall = pl.room("entrance_hall", *south.cells(9, 15, 0, south.depth))
    for a in (11, 12):  # the main doors, first of the building's doors to the outside
        pl.door(hall, south.cell(a, south.depth - 1), "s", "glass")
    for c, s in pl.edges(hall, corridors["S"])[:4]:
        pl.door(hall, c, s, "open")
    for band, spans in ((south, [(0, 4), (4, 9), (15, 20), (20, 24)]), (west, _cut(west.length, (3, 4), rng)),
                        (east, _cut(east.length, (3, 4), rng))):
        for a0, a1 in spans:
            r = _whole(pl, band, a0, a1, rng.choice(SHOPS), corridors[SERVED_BY[band.entry]], "glass")
            pl.door(r, band.cell((a0 + a1) // 2, band.depth - 1), band.outer, "glass")
    dock = pl.room("loading_dock", *north.cells(8, 16, 0, north.depth))
    pl.join(dock, corridors["N"], "door", count=2)
    for a in (10, 13):
        pl.door(dock, north.cell(a, north.depth - 1), "n", "door")
    for a0, a1, kind in ((0, 4, "security"), (4, 8, "utility"), (16, 20, "utility"), (20, 24, "security")):
        _whole(pl, north, a0, a1, kind, corridors["N"])


def _roof(pl):
    """The top: two stair heads, a plant room over the lifts, decks and a landing pad."""
    p, f = pl.p, pl.f
    heads = [pl.room("stair_head", s, CORE[0], s + 2, CORE[1] + 1) for s in STAIRS]
    plant = pl.room("plant", EXPRESS[0], CORE[0], SERVICE[1], CORE[1])
    p.voids[f] |= {(i, j) for i in range(EXPRESS[0], LOCAL[-1] + 1) for j in range(*CORE)}
    decks = [pl.room("roof", 0, 0, N, CORE[0]), pl.room("roof", 0, CORE[0], STAIRS[0], N),
             pl.room("roof", STAIRS[1] + 2, CORE[0], N, N),
             pl.room("roof", EXPRESS[0], CORE[1], SERVICE[1], CORE[1] + 1),
             pl.room("helipad", STAIRS[0], CORE[1] + 1, STAIRS[1] + 2, N)]
    for i, r in enumerate(decks):
        for s in decks[i + 1:]:
            for c, side in pl.edges(r, s):
                pl.door(r, c, side, "open")
    for h, s in zip(heads, STAIRS):
        pl.door(h, (s, CORE[1]), "s")
    pl.door(plant, (SERVICE[0] + 1, CORE[1] - 1), "s")
    return decks[-1]


# --------------------------------------------------------------------------- the stack

def _programme(prog, n, rng):
    """The kind of each storey below the roof, and the sky lobbies."""
    kinds = [None] * n
    kinds[0] = "street"
    m = min(prog["mall"], max(0, n - 3))
    for f in range(1, m + 1):
        kinds[f] = "mall"
    lobbies = []
    s = max(m + 2, rng.randint(*prog["zone"]))
    while s < n - 2:
        lobbies.append(s)
        kinds[s] = "sky_lobby"
        s += rng.randint(*prog["zone"])
    names = list(prog["mix"])
    weights = [prog["mix"][k] for k in names]
    f = m + 1
    last = None
    while f < n:
        if kinds[f] is not None:
            f += 1
            continue
        kind = rng.choices(names, weights)[0]
        if kind == last and kind in ("clinic", "server", "hydro") and len(names) > 1:
            kind = rng.choices(names, weights)[0]
        lo, hi = RUNS[kind]
        run = rng.randint(lo, hi)
        while run and f < n and kinds[f] is None:
            kinds[f] = kind
            f += 1
            run -= 1
        last = kind
    if n - 1 > m and kinds[n - 1] != "sky_lobby":
        kinds[n - 1] = prog["top"]
    return kinds, lobbies


def _atriums(kinds):
    """Runs of storeys that open round a void: [first, last] (the first keeps its floor)."""
    out, f, n = [], 0, len(kinds)
    while f < n:
        g = f
        while g + 1 < n and kinds[g + 1] in ATRIUM_KINDS and (kinds[g + 1] == kinds[f] or
                                                              {kinds[f], kinds[g + 1]} <= {"hab", "capsule"}):
            g += 1
        if kinds[f] in ATRIUM_KINDS and g - f >= 2:
            out.append([f, g])
        f = g + 1
    return out


def generate(variant="arcology", seed=0, floors=0):
    """A plan of a megablock (see the module docstring), the same for the same
    seed. floors counts the storeys under the roof (0: the variant's own;
    at least 4)."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown megablock {variant!r}: use one of {KINDS}")
    prog = VARIANTS[variant]
    rng = random.Random(f"megablock-{variant}-{seed}")
    n = max(4, floors or rng.randint(*prog["floors"]))
    kinds, lobbies = _programme(prog, n, rng)
    heights = [HEIGHTS.get(k, 3.0) for k in kinds] + [3.0]
    p = P.Plan(N, N, heights, f"megablock_{variant}", base=0)
    atriums = _atriums(kinds)
    void_floors = {g for a, b in atriums for g in range(a + 1, b + 1)}
    stops = {0, n - 1} | set(lobbies)
    zones = [0] + lobbies + [n]
    bridges, skybridges = [], []
    for f in range(n):
        kind = kinds[f]
        frng = random.Random(f"megablock-{variant}-{seed}-{f}")   # each storey on its own: the same alone
        pl = _Plate(p, f)
        corridor = CORRIDORS.get(kind, "corridor")
        cors = {"N": pl.room(corridor, 0, CN, N, CN + 1), "S": pl.room(corridor, 0, CS, N, CS + 1),
                "W": pl.room(corridor, CW, CN + 1, CW + 1, CS), "E": pl.room(corridor, CE, CN + 1, CE + 1, CS)}
        for a, b in (("N", "W"), ("N", "E"), ("S", "W"), ("S", "E")):
            pl.join(cors[a], cors[b], "open")
        for s in STAIRS:
            pl.room("stairwell", s, CORE[0], s + 2, CORE[1])
        gallery = pl.room(GALLERIES[kind], *GALLERY)
        for c in EXPRESS:
            if f in stops:
                pl.room("lift", c, CORE[0], c + 1, CORE[1])
                pl.door(gallery, (c, CORE[1]), "n", "lift")
            else:
                pl.room("shaft", c, CORE[0], c + 1, CORE[1])
            if f > 0:
                p.voids[f] |= {(c, j) for j in range(*CORE)}
        zone = max(z for z in zones if z <= f)
        nxt = min(z for z in zones if z > f)
        for c in LOCAL:
            if nxt - zone >= 2:
                pl.room("lift", c, CORE[0], c + 1, CORE[1])
                pl.door(gallery, (c, CORE[1]), "n", "lift")
                if f > zone:
                    p.voids[f] |= {(c, j) for j in range(*CORE)}
            else:
                pl.room("utility", c, CORE[0], c + 1, CORE[1])
        service = pl.room(SERVICES[kind], SERVICE[0], CORE[0], SERVICE[1], CORE[1])
        pl.door(service, (SERVICE[0] + 1, CORE[1] - 1), "s")
        for s in STAIRS:
            pl.door(gallery, (s, CORE[1]), "n", "open")
            pl.door(gallery, (s + 1, CORE[1]), "n", "open")
        for side in ("W", "E"):   # the gallery opens on the corridors at the middle of each side
            for c, s in pl.edges(gallery, cors[side])[:2]:
                pl.door(gallery, c, s, "open")
        for c, s in pl.edges(gallery, cors["S"])[:4]:
            pl.door(gallery, c, s, "open")
        bands = _bands()
        if kind == "street":
            _street(pl, bands, cors, frng)
        else:
            for band in bands:
                _band_units(pl, band, kind, cors[SERVED_BY[band.entry]], frng, f)
        if f in void_floors:
            gone = {(i, j) for i in range(ATRIUM[0], ATRIUM[2]) for j in range(ATRIUM[1], ATRIUM[3])}
            if frng.random() < 0.5:
                gone -= {(i, j) for i in range(*BRIDGE) for j in range(ATRIUM[1], ATRIUM[3])}
                bridges.append(f)
            p.voids[f] |= gone
        if kind == "sky_lobby":   # skybridges off the ends of the corridors, to the blocks next door
            for row in (CN, CS):
                for i, side in ((0, "w"), (N - 1, "e")):
                    room = cors["N"] if row == CN else cors["S"]
                    pl.door(room, (i, row), side, "glass")
                    skybridges.append([f, [i, row], side])
    for f in range(n):  # the stairs, stacked all the way up
        for s in STAIRS:
            cells = [(i, j) for j in range(*CORE) for i in range(s, s + 2)]
            p.links.append(P.Link("switchback", f, cells, cells, [(s, CORE[1])], [(s + 1, CORE[1])], "s", "s"))
    escalators = []
    for f in range(n - 1):   # escalators up the mall (from the street), alternating sides
        if kinds[f] in ("street", "mall") and kinds[f + 1] == "mall":
            west = len(escalators) % 2 == 0
            link = P.straight_link(f, (6, 12), "s", 4) if west else P.straight_link(f, (17, 15), "n", 4)
            p.links.append(link)
            escalators.append(f)
    pad = _roof(_Plate(p, n))
    p.windows = _windows(p, kinds)
    p.meta = {"variant": variant, "storeys": n, "kinds": kinds, "sky_lobbies": lobbies,
              "zones": [[a, b - 1] for a, b in zip(zones, zones[1:])], "atriums": atriums, "bridges": bridges,
              "escalators": escalators, "skybridges": skybridges, "pad": list(pad.rect),
              "express": list(EXPRESS), "local": list(LOCAL), "express_stops": sorted(stops)}
    return p


NO_WINDOWS = {"stairwell", "lift", "shaft", "utility", "server_room", "security", "laundry", "washroom",
              "mall_toilets", "office_toilets", "hab_bath", "loading_dock"}


def _windows(p, kinds):
    rng = random.Random(f"{p.name}-windows")
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in p.doors}
    out = []
    for f in range(len(kinds)):
        for c, s in p.outer_edges():
            r = p.room_at(f, c)
            if (f, c, s) in doors or r is None or r.kind in NO_WINDOWS:
                continue
            chance = 0.45 if r.kind in ("hydro_farm", "capsule_dorm", "hab_bed") else 0.9
            if rng.random() < chance:
                out.append((f, c, s))
    return out


def kinds_of(variant="arcology", seed=0, floors=0):
    """Just the storey kinds of a megablock (cheap: no rooms)."""
    prog = VARIANTS[variant]
    rng = random.Random(f"megablock-{variant}-{seed}")
    n = max(4, floors or rng.randint(*prog["floors"]))
    return _programme(prog, n, rng)[0]
