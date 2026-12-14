"""Plans of modern buildings: office blocks and towers, apartment blocks,
walk-ups and shops with flats over them. Each is a procibattle.plan.Plan
(so kits/walkable.py builds it, nav walks it and cutaway() opens it up),
laid out the way such buildings are rather than at random:

  a core   at the back of the middle: a switchback stair (two flights and a
           half landing, stacked up every storey: it is a link of kind
           "switchback"), lift shafts (rooms of kind "lift", their doors of
           kind "lift"; above the ground floor a shaft has no floor, the car
           is a moving part) and, in offices, the toilets
  a corridor  across the whole building in front of the core
  units    behind and in front of the corridor: on office floors an open
           office (open to the corridor), meeting rooms, private offices and
           a break room; on apartment floors flats, each with its own door
           off the corridor and its living room, bedrooms, bathroom and
           (when it is big enough) a kitchen
  a ground floor  with a lobby behind glass doors on the front (+z), and
           shops, a cafe, a mail room or flats
  a roof   (a deck storey) with a parapet, the stair head (a covered room
           with a door out) and a plant room over the lift shafts

    p = floorplan.generate("office_tower", seed=2)
    print(p.ascii(1))

Standard library only.
"""

import random

from . import plan as P

# kinds: (cols range, rows range, storeys range, ground height, upper height, lifts, toilets, units)
PROGRAMS = {
    "office_block": dict(cols=(12, 14), rows=(9, 10), floors=(2, 3), ground=4.0, height=3.5, lifts=1,
                         toilets=True, units="office", ground_units="office"),
    "office_tower": dict(cols=(13, 15), rows=(10, 11), floors=(5, 8), ground=4.0, height=3.5, lifts=2,
                         toilets=True, units="office", ground_units="office"),
    "apartment_block": dict(cols=(12, 15), rows=(9, 10), floors=(3, 5), ground=3.0, height=3.0, lifts=1,
                            toilets=False, units="flats", ground_units="flats"),
    "walkup": dict(cols=(8, 9), rows=(8, 9), floors=(3, 4), ground=3.0, height=3.0, lifts=0,
                   toilets=False, units="flats", ground_units="flats"),
    "mixed_use": dict(cols=(12, 14), rows=(9, 10), floors=(3, 5), ground=3.5, height=3.0, lifts=1,
                      toilets=False, units="flats", ground_units="shops"),
}
KINDS = list(PROGRAMS)

# room kinds (walkable furnishes them; corridor and lobby-like ones are passages)
OFFICE_ROOMS = ["open_office", "meeting", "private_office", "break_room", "toilets", "reception", "cafe",
                "shop", "mail_room", "store"]
FLAT_ROOMS = ["studio", "living_kitchen", "living", "flat_bedroom", "bathroom", "flat_kitchen", "flat_store"]
SHAFTS = {"lift"}            # rooms with no floor above the ground floor
COVERED = {"stair_head", "plant"}
DECKS = {"deck", "roof"}


class _Plate:
    """Rooms and doors of one storey, by rectangles of cells."""

    def __init__(self, p, f):
        self.p, self.f = p, f

    def room(self, kind, i0, j0, i1, j1):
        r = P.Room(len(self.p.rooms), self.f, kind, (i0, j0, i1, j1))
        self.p.rooms.append(r)
        return r

    def door(self, a, cell, side, kind=None):
        n = self.p.neighbour(cell, side)
        b = self.p.room_at(self.f, n) if self.p.inside(n) else None
        d = {"floor": self.f, "cell": cell, "side": side, "rooms": (a.id, b.id if b else None)}
        if kind:
            d["kind"] = kind
        self.p.doors.append(d)
        return d

    def shared(self, a, b):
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

    def join(self, a, b, kind=None, pick=0, avoid=()):
        edges = [e for e in self.shared(a, b) if e[0] not in avoid and self.p.neighbour(*e) not in avoid]
        if not edges:
            return None
        c, s = edges[min(pick, len(edges) - 1)]
        return self.door(a, c, s, kind)

    def open_all(self, a, b):
        for c, s in self.shared(a, b):
            self.door(a, c, s, "open")


def _cuts(span, sizes, rng):
    """Split a span of cells into pieces of the given sizes (the last takes what is left)."""
    out, at = [], 0
    for k, s in enumerate(sizes):
        if at >= span:
            break
        size = span - at if k == len(sizes) - 1 else min(s, span - at)
        if span - at - size < 2 and k < len(sizes) - 1:
            size = span - at
        out.append((at, at + size))
        at += size
    return out


# --------------------------------------------------------------------------- units

def _flat(pl, i0, j0, i1, j1, entry, corridor, rng, avoid=()):
    """A flat in the rectangle, its door on the `entry` side (toward the
    corridor). Returns its rooms."""
    w, d = i1 - i0, j1 - j0
    near = (j1 - 2, j1) if entry == "s" else (j0, j0 + 2)        # the two rows by the corridor
    far = (j0, j1 - 2) if entry == "s" else (j0 + 2, j1)
    flip = rng.random() < 0.5
    rooms = []

    def cols(a, b):  # columns a..b counted from the flat's left, or its right when flipped
        return (i1 - b, i1 - a) if flip else (i0 + a, i0 + b)

    if w <= 3 or d < 4:   # a studio: a bathroom and a store down one side, the rest one room
        ba, bb = cols(0, 1)
        bath = pl.room("bathroom", ba, near[0], bb, near[1])
        store = pl.room("flat_store", ba, far[0], bb, far[1]) if far[1] > far[0] else None
        la, lb = cols(1, w)
        living = pl.room("studio", la, j0, lb, j1)
        rooms = [living, bath] + ([store] if store else [])
        pl.join(living, bath)
        if store:
            pl.join(living, store)
    else:
        ba, bb = cols(0, 2)
        bath = pl.room("bathroom", ba, near[0], bb, near[1])
        bed = pl.room("flat_bedroom", ba, far[0], bb, far[1])
        rooms = [bath, bed]
        if w >= 7:        # two bedrooms, a kitchen by the door
            ka, kb = cols(w - 2, w)
            kitchen = pl.room("flat_kitchen", ka, near[0], kb, near[1])
            bed2 = pl.room("flat_bedroom", ka, far[0], kb, far[1])
            la, lb = cols(2, w - 2)
            living = pl.room("living", la, j0, lb, j1)
            rooms += [kitchen, bed2]
            pl.join(living, kitchen, "open")
            pl.join(living, bed2)
        else:
            la, lb = cols(2, w)
            living = pl.room("living_kitchen", la, j0, lb, j1)
        pl.join(living, bath)
        pl.join(living, bed)
        rooms.insert(0, living)
    pl.join(living, corridor, avoid=avoid)
    return rooms


def _office_side(pl, i0, j0, i1, j1, corridor, rng, kinds, avoid=()):
    """Rooms of an office floor behind the corridor (or beside the core)."""
    span = i1 - i0
    if span <= 0:
        return []
    if span == 1:
        r = pl.room("store", i0, j0, i1, j1)
        pl.join(r, corridor, avoid=avoid)
        return [r]
    sizes = [rng.choice([2, 3]) for _ in range(span)]
    out = []
    for k, (a, b) in enumerate(_cuts(span, sizes, rng)):
        kind = kinds[k % len(kinds)]
        r = pl.room(kind, i0 + a, j0, i0 + b, j1)
        pl.join(r, corridor, "glass" if kind == "meeting" else None, avoid=avoid)
        out.append(r)
    return out


# --------------------------------------------------------------------------- whole buildings

def _layout(kind, rng, cols=0, rows=0, floors=0):
    prog = PROGRAMS[kind]
    w = cols or rng.randint(*prog["cols"])
    d = rows or rng.randint(*prog["rows"])
    n = floors or rng.randint(*prog["floors"])
    a = 3 if d <= 9 else 4                  # the corridor's row (the core is behind it)
    lifts = prog["lifts"]
    core_w = 2 + lifts + (2 if prog["toilets"] else 0)
    cs = (w - core_w) // 2
    return prog, w, d, n, a, lifts, core_w, cs


def generate(kind="office_block", seed=0, floors=0, cols=0, rows=0):
    """A plan of a modern building (see the module docstring), the same for the same seed.
    floors counts the storeys above ground (0: the kind's own range)."""
    if kind not in PROGRAMS:
        raise ValueError(f"unknown building {kind!r}: use one of {KINDS}")
    rng = random.Random(f"floorplan-{kind}-{seed}")
    prog, w, d, n, a, lifts, core_w, cs = _layout(kind, rng, cols, rows, floors)
    if w < core_w + 4 or d < a + 4:
        raise ValueError(f"{w} x {d} cells is too small for a {kind}")
    heights = [prog["ground"]] + [prog["height"]] * (n - 1) + [3.0]
    p = P.Plan(w, d, heights, f"modern_{kind}", base=0)
    stair = (cs, cs + 2)
    lift_cols = list(range(cs + 2, cs + 2 + lifts))
    wc = (cs + 2 + lifts, cs + core_w) if prog["toilets"] else None
    approach, landing = (cs, a), (cs + 1, a)
    for f in range(n + 1):
        pl = _Plate(p, f)
        roof = f == n
        if roof:
            _roof(pl, w, d, a, stair, lift_cols)
            continue
        corridor = pl.room("corridor", 0, a, w, a + 1)
        pl.room("stairwell", stair[0], 0, stair[1], a)
        pl.door(corridor, approach, "n", "open")
        pl.door(corridor, landing, "n", "open")
        for c in lift_cols:
            shaft = pl.room("lift", c, 0, c + 1, a)
            pl.door(corridor, (c, a), "n", "lift")
            if f > 0:
                p.voids[f] |= set(shaft.cells)
        if wc:
            t = pl.room("toilets", wc[0], 0, wc[1], a)
            pl.join(t, corridor)
        units = prog["ground_units"] if f == 0 else prog["units"]
        keep = {approach, landing} | {(c, a) for c in lift_cols}
        _floor(pl, units, f, w, d, a, cs, core_w, corridor, rng, keep)
    for f in range(n):  # the stairs, stacked: up the left flight, round the half landing, up the right
        cells = [(i, j) for j in range(a) for i in range(stair[0], stair[1])]
        p.links.append(P.Link("switchback", f, cells, cells, [approach], [landing], "s", "s"))
    balconies = []
    if prog["units"] == "flats" and rng.random() < 0.75:  # a balcony off each living room
        for f in range(1, n):
            pl = _Plate(p, f)
            for r in p.rooms_on(f):
                if r.kind not in ("living", "living_kitchen", "studio"):
                    continue
                edges = [(c, s) for c, s in p.outer_edges() if s in "ns" and p.room_at(f, c) is r]
                if edges:
                    c, s = edges[len(edges) // 2]
                    pl.door(r, c, s, "glass")
                    balconies.append([f, list(c), s])
    p.windows = _windows(p, prog, rng)
    p.meta = {"kind": kind, "storeys": n, "corridor_row": a, "core": [cs, cs + core_w],
              "lifts": [[c, a - 1] for c in lift_cols], "balconies": balconies}
    return p


def _floor(pl, units, f, w, d, a, cs, core_w, corridor, rng, keep):
    """The rooms of one storey round the core and corridor."""
    left, right = (0, cs), (cs + core_w, w)
    south = (a + 1, d)
    if units == "office":
        if f == 0:
            back, back2 = ["meeting", "store", "private_office"], ["mail_room", "store"]
        else:
            back = rng.choice([["private_office", "meeting"], ["meeting", "private_office", "private_office"]])
            back2 = ["break_room", "meeting"]
        _office_side(pl, left[0], 0, left[1], a, corridor, rng, back, keep)
        _office_side(pl, right[0], 0, right[1], a, corridor, rng, back2, keep)
        if f == 0:
            _ground_front(pl, w, south, corridor, rng, ["cafe", "shop"])
        else:
            if w >= 14 and rng.random() < 0.6:   # a glass meeting room at one end of the open office
                end = rng.choice([0, 1])
                mi = (0, 3) if end == 0 else (w - 3, w)
                m = pl.room("meeting", mi[0], south[0], mi[1], south[1])
                o = pl.room("open_office", mi[1] if end == 0 else 0, south[0], w if end == 0 else mi[0], south[1])
                pl.join(m, o, "glass")
                pl.join(m, corridor, "glass", avoid=keep)
            else:
                o = pl.room("open_office", 0, south[0], w, south[1])
            for c, s in pl.shared(corridor, o):
                if c not in keep:
                    pl.door(corridor, c, s, "open")
        return
    # flats
    for (i0, i1) in (left, right):
        if i1 - i0 >= 2:
            if f == 0 and units == "shops":
                r = pl.room("store", i0, 0, i1, a)
                pl.join(r, corridor, avoid=keep)
            else:
                _flat(pl, i0, 0, i1, a, "s", corridor, rng, keep)
        elif i1 > i0:
            r = pl.room("flat_store" if units != "office" else "store", i0, 0, i1, a)
            pl.join(r, corridor, avoid=keep)
    if f == 0:
        _ground_front(pl, w, south, corridor, rng, ["shop", "cafe"] if units == "shops" else None)
        return
    n = 2 if w < 15 else 3
    sizes = [w // n + (1 if k < w % n else 0) for k in range(n)]
    at = 0
    for s in sizes:
        _flat(pl, at, south[0], at + s, south[1], "n", corridor, rng, keep)
        at += s


def _ground_front(pl, w, south, corridor, rng, sides):
    """The front of the ground floor: a lobby in the middle behind glass doors,
    and on each side a shop, a cafe or (sides None) a flat."""
    lob = 4 if w >= 12 else 2
    if w - lob < 4:
        lob = w - 4
    l0 = (w - lob) // 2
    lobby = pl.room("lobby", l0, south[0], l0 + lob, south[1])
    pl.open_all(corridor, lobby)
    mid = l0 + lob // 2
    pl.door(lobby, (mid - 1, south[1] - 1), "s", "glass")
    if lob >= 4:
        pl.door(lobby, (mid, south[1] - 1), "s", "glass")
    for k, (i0, i1) in enumerate(((0, l0), (l0 + lob, w))):
        if i1 - i0 < 2:
            if i1 > i0:
                r = pl.room("store", i0, south[0], i1, south[1])
                pl.join(r, corridor)
            continue
        if sides is None:
            _flat(pl, i0, south[0], i1, south[1], "n", corridor, rng)
            continue
        kind = sides[k % len(sides)]
        r = pl.room(kind, i0, south[0], i1, south[1])
        pl.join(r, corridor)
        # its own door on the street, away from the lobby's
        cells = [(i, south[1] - 1) for i in range(i0, i1)]
        cells.sort(key=lambda c: -abs(c[0] - mid))
        pl.door(r, cells[min(1, len(cells) - 1)], "s", "glass")


def _roof(pl, w, d, a, stair, lift_cols):
    """The roof storey: the stair head and a plant room over the lifts, the rest open deck."""
    p = pl.p
    head = pl.room("stair_head", stair[0], 0, stair[1], a + 1)
    covered = [head]
    if lift_cols:
        plant = pl.room("plant", lift_cols[0], 0, lift_cols[-1] + 1, a)
        p.voids[pl.f] |= set(plant.cells)
        covered.append(plant)
    x0 = stair[0]
    x1 = (lift_cols[-1] + 1) if lift_cols else stair[1]
    decks = [pl.room("roof", 0, 0, x0, d), pl.room("roof", x1, 0, w, d)]
    if lift_cols:
        decks.append(pl.room("roof", lift_cols[0], a, x1, d))
    decks.append(pl.room("roof", stair[0], a + 1, stair[1], d))
    decks = [r for r in decks if r.rect[2] > r.rect[0] and r.rect[3] > r.rect[1]]
    for i, r in enumerate(decks):
        for s in decks[i + 1:]:
            pl.open_all(r, s)
    pl.door(head, (stair[0], a), "s")


def _windows(p, prog, rng):
    """Every outer edge of an office has glass (curtain walls); flats get
    windows in most rooms, fewer in bathrooms and stores."""
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in p.doors}
    out = []
    for f in range(len(p.floors)):
        for c, s in p.outer_edges():
            r = p.room_at(f, c)
            if (f, c, s) in doors or r is None or r.kind in DECKS or r.kind in COVERED or r.kind in SHAFTS:
                continue
            if r.kind in ("stairwell", "toilets"):
                chance = 0.5 if prog["units"] == "office" else 0.3
            elif r.kind in ("bathroom", "flat_store", "store"):
                chance = 0.35
            else:
                chance = 1.0 if prog["units"] == "office" else 0.85
            if rng.random() < chance:
                out.append((f, c, s))
    return out
