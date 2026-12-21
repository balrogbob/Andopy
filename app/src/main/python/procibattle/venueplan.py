"""Plans of prisons, museums, labs, churches, warehouses, office and hotel
lobbies and taverns: procibattle.plan plans that kits/walkable.py (and
kits/venues.py) build. Cells are 2 m.

Most are a long block round a corridor two cells wide, west to east, with a
band of rooms four cells deep either side, the way in on the south (as in
civicplan.py); a church is a nave, a warehouse one big floor, a tavern a bar
room with the back rooms behind it.

  prison     jail      one storey: a row of cells behind bars, showers, a
                       laundry; the lobby, a guard office, a visiting room,
                       an interview room, a mess hall and a kitchen
             prison    two storeys: an intake room, cells on both floors
                       (both bands upstairs), a control room, an infirmary,
                       a library and a classroom; a door at the east end
                       out to the exercise yard (kits/venues.py fences it)
  museum     gallery   one tall storey: art galleries and a sculpture hall
                       opening off the corridor under arches, a ticket
                       lobby, a cafe and a gift shop
             history   two storeys: a fossil hall, mineral and artefact
                       rooms; upstairs more rooms, a conservation lab, an
                       archive; a lift
  lab        research  two storeys: wet labs, fume-hood labs, a cold room,
                       a specimen store, a server room, offices, meeting
                       rooms; a lift
             biolab    one storey: an airlock into a clean room, labs, a
                       specimen store, a changing room
  church     parish    one storey 8 m high: a narthex, a long nave, a
                       chancel up two steps (kits/venues.py), a vestry
                       and a side chapel
             chapel    the same, smaller and lower
  warehouse  distribution  one storey 8 m high: the warehouse floor with
                       loading docks along the north (meta["docks"]), the
                       office strip at the east end
             storage   two storeys of storage units off corridors, an
                       office at the door, a goods lift
  lobby      office    three storeys: a tall lobby with the reception desk
                       and the lift core across from it, a cafe, a mail
                       room; open-plan offices above
             hotel     three storeys: the lobby, a restaurant, a bar, the
                       kitchen; guest rooms above
  tavern     pub       one storey: the bar room, a snug, the kitchen, the
                       cellar, toilets
             inn       two storeys: the same with guest rooms upstairs

    p = venueplan.generate("prison", "prison", seed=2)
    print(p.ascii(0))
    p.meta["cells"]           # [[room id, kind, storey], ...]

`decay` (0 to 1) runs any of them down (-1: the variant's own). Standard
library only.
"""

import random

from . import plan as P
from .civicplan import D, ROWS, _core, _stairs
from .megaplan import _Plate

VENUES = {
    "prison": {
        "jail": dict(floors=1, heights=[3.6], cols=(24, 26), cells=4),
        "prison": dict(floors=2, heights=[4.0, 3.6], cols=(28, 30), cells=6),
    },
    "museum": {
        "gallery": dict(floors=1, heights=[5.0], cols=(26, 30)),
        "history": dict(floors=2, heights=[5.5, 4.5], cols=(30, 34), lift=True),
    },
    "lab": {
        "research": dict(floors=2, heights=[4.0, 4.0], cols=(26, 30), lift=True),
        "biolab": dict(floors=1, heights=[4.2], cols=(24, 28)),
    },
    "church": {
        "parish": dict(floors=1, heights=[8.0], cols=(16, 18), rows=8),
        "chapel": dict(floors=1, heights=[6.0], cols=(11, 12), rows=6),
    },
    "warehouse": {
        "distribution": dict(floors=1, heights=[8.0], cols=(20, 24), rows=12),
        "storage": dict(floors=2, heights=[3.4, 3.4], cols=(20, 24), lift=True),
    },
    "lobby": {
        "office": dict(floors=3, heights=[5.5, 3.6, 3.6], cols=(24, 28), lift=True),
        "hotel": dict(floors=3, heights=[5.0, 3.2, 3.2], cols=(24, 28), lift=True),
    },
    "tavern": {
        "pub": dict(floors=1, heights=[3.4], cols=(12, 13)),
        "inn": dict(floors=2, heights=[3.4, 3.0], cols=(12, 13)),
    },
}
KINDS = {k: list(v) for k, v in VENUES.items()}
LOBBIES = ("prison_lobby", "museum_lobby", "lab_lobby", "narthex", "warehouse_lobby", "storage_office",
           "office_lobby", "hotel_lobby", "bar_room")

# each room kind's width along its band, in cells
WIDTHS = {
    "shower_room": (2, 3), "laundry": (3, 3), "infirmary": (4, 4), "guard_office": (3, 3), "control_room": (3, 4),
    "visiting_room": (4, 5), "interview_room": (2, 2), "mess_hall": (6, 7), "kitchen": (3, 4), "intake": (3, 4),
    "library": (4, 4), "classroom": (4, 4), "prison_lobby": (4, 4), "storeroom": (2, 2), "office": (3, 3),
    "art_gallery": (5, 6), "sculpture_hall": (5, 6), "fossil_hall": (8, 9), "mineral_room": (4, 5),
    "artefact_room": (4, 5), "print_room": (3, 4), "gift_shop": (4, 4), "cafe": (4, 5),
    "conservation_lab": (3, 4), "archive": (3, 3),
    "wet_lab": (4, 5), "fume_lab": (4, 5), "cold_room": (2, 2), "specimen_store": (3, 3), "server_room": (3, 4),
    "meeting_room": (3, 4), "break_room": (3, 4), "changing_room": (2, 3),
    "storage_unit": (2, 3),
    "open_office": (5, 7), "private_office": (2, 3), "mail_room": (2, 3), "restaurant": (6, 7),
    "hotel_bar": (4, 5), "luggage_room": (2, 2), "guest_room": (3, 3), "linen_room": (2, 2),
}
ARCHES = {"art_gallery", "sculpture_hall", "fossil_hall", "mineral_room", "artefact_room", "print_room"}
GLASS = {"wet_lab", "fume_lab", "server_room", "meeting_room", "gift_shop", "cafe", "conservation_lab",
         "guard_office", "control_room", "visiting_room", "restaurant", "hotel_bar"}
NO_WINDOWS = {"stairwell", "lift", "utility", "washroom", "storeroom", "prison_cell", "cell_corridor",
              "shower_room", "control_room", "cold_room", "server_room", "clean_room", "airlock",
              "specimen_store", "storage_unit", "archive", "luggage_room", "linen_room", "cellar",
              "interview_room", "prison_hall", "museum_hall", "lab_hall", "storage_hall", "office_hall",
              "hotel_hall", "inn_hall", "vestry"}
BRIGHT = {"nave", "chancel", "narthex", "side_chapel", "guest_room", "open_office", "art_gallery",
          "restaurant", "bar_room", "snug", "office_lobby", "hotel_lobby", "mess_hall", "library"}


def _band(pl, i0, i1, j0, j1, front, kinds, filler, rng, out, f, skip=()):
    """Rooms along a band from i0 to i1 (not over the `skip` spans), each
    through the band's depth with its door (or two arches) on the
    corridor (`front`): `kinds` first, in order, then `filler`."""
    spans, at = [], i0
    for a, b in sorted(skip):
        if a > at:
            spans.append((at, a))
        at = max(at, b)
    if at < i1:
        spans.append((at, i1))
    row = j0 if front == "n" else j1 - 1
    for a0, a1 in spans:
        x = a0
        while x < a1:
            kind = kinds[0] if kinds else filler
            lo, hi = WIDTHS.get(kind, (3, 4))
            w = rng.randint(lo, hi)
            left = a1 - x
            if left < lo:
                kind, w = ("storeroom" if left >= 2 else "utility"), left
            else:
                if kinds:
                    kinds.pop(0)
                w = min(w, left)
                if 0 < left - w < 2:      # no sliver left over
                    w = left
            r = pl.room(kind, x, j0, x + w, j1)
            if kind in ARCHES:
                pl.door(r, (x + 1, row), front, "arch")
                if w >= 4:
                    pl.door(r, (x + w - 2, row), front, "arch")
            else:
                door = "glass" if kind in GLASS else "door"
                pl.door(r, (x + (1 if w > 2 else 0), row), front, door)
                if w >= 6:
                    pl.door(r, (x + w - 2, row), front, door)
            out.append((kind, r, f))
            x += w


def _front(pl, r, x0, n=2, kind="glass"):
    """The way in: `n` doors in the south wall of `r` from column x0."""
    for i in range(x0, x0 + n):
        pl.door(r, (i, ROWS - 1), "s", kind)


def _open_to_hall(pl, r, i0, i1):
    for i in range(i0, i1):
        pl.door(r, (i, D + 2), "n", "open")


def _cell_row(pl, x0, n, meta, f, side="n"):
    """`n` cells two wide behind bars along the outer edge of a band, a
    walk along their fronts and a door from the walk onto the corridor.
    Returns the columns it takes."""
    x1 = x0 + 2 * n
    if side == "n":
        walk = pl.room("cell_corridor", x0, 2, x1, D)
        pl.door(walk, (x0 + n, D - 1), "s", "door")
        cj, face, row = (0, 2), "s", 1
    else:
        walk = pl.room("cell_corridor", x0, D + 2, x1, D + 4)
        pl.door(walk, (x0 + n, D + 2), "n", "door")
        cj, face, row = (D + 4, ROWS), "n", D + 4
    for k in range(n):
        c = pl.room("prison_cell", x0 + 2 * k, cj[0], x0 + 2 * k + 2, cj[1])
        pl.door(c, (x0 + 2 * k, row), face, "bars")
        meta["cells"].append([c.id, "prison_cell", f])
    meta["rooms"].append([walk.id, "cell_corridor", f])
    return (x0, x1)


def _collect(meta, out):
    meta["rooms"] += [[r.id, kind, g] for kind, r, g in out]


# --------------------------------------------------------------------------- the corridor buildings

def _prison(p, rng, prog, tag, meta):
    top = prog["floors"] - 1
    cols = rng.randint(*prog["cols"])
    p.cols, p.rows = cols, ROWS
    n = prog["cells"]
    core = cols - 4
    meta["cores"] = [core] if top else []
    for f in range(prog["floors"]):
        pl = _Plate(p, f)
        frng = random.Random(f"venue-{tag}-{f}")
        out = []
        hall = pl.room("prison_hall", 0, D, cols, D + 2)
        skip_n = [_cell_row(pl, 0, n, meta, f, "n")]
        if top:
            _core(pl, core, f, top, False)
            skip_n.append((core, cols))
        if f == 0:
            pl.door(hall, (cols - 1, D + 1), "e", "door")          # out to the yard
            meta["yard_door"] = [cols - 1, D + 1]
            north = ["shower_room", "laundry"] + (["infirmary"] if top else [])
            south = (["intake", "guard_office", "prison_lobby", "visiting_room", "mess_hall", "kitchen"] if top else
                     ["guard_office", "prison_lobby", "visiting_room", "interview_room", "mess_hall", "kitchen"])
            _band(pl, 0, cols, 0, D, "s", north, "storeroom", frng, out, f, skip_n)
            _band(pl, 0, cols, D + 2, ROWS, "n", south, "office", frng, out, f)
            for kind, r, g in out:
                if kind == "prison_lobby":
                    _front(pl, r, r.rect[0] + 1)
                    meta["lobby"] = r.id
        else:
            skip_s = [_cell_row(pl, 0, n, meta, f, "s")]
            _band(pl, 0, cols, 0, D, "s", ["shower_room", "control_room"], "storeroom", frng, out, f, skip_n)
            _band(pl, 0, cols, D + 2, ROWS, "n", ["guard_office", "library", "classroom"], "storeroom", frng,
                  out, f, skip_s)
        _collect(meta, out)
    _stairs(p, meta["cores"])


def _lobby_span(cols, w, at=None):
    cx = at if at is not None else cols // 2
    return (cx - w // 2, cx - w // 2 + w)


def _museum(p, rng, prog, tag, meta, variant):
    top = prog["floors"] - 1
    lift = bool(prog.get("lift"))
    cols = rng.randint(*prog["cols"])
    cols += cols % 2
    p.cols, p.rows = cols, ROWS
    core_w = 5 if lift else 4
    core = cols - core_w
    meta["cores"] = [core] if top else []
    lob = _lobby_span(cols, 6)
    for f in range(prog["floors"]):
        pl = _Plate(p, f)
        frng = random.Random(f"venue-{tag}-{f}")
        out = []
        hall = pl.room("museum_hall", 0, D, cols, D + 2)
        _core(pl, core, f, top, lift and top > 0)
        skip_s = []
        if f == 0:
            pl.door(hall, (0, D), "w", "door")
            lb = pl.room("museum_lobby", lob[0], D + 2, lob[1], ROWS)
            _open_to_hall(pl, lb, lob[0], lob[1])
            _front(pl, lb, lob[0] + 2)
            meta["lobby"] = lb.id
            skip_s.append(lob)
            if variant == "gallery":
                north, south = ["art_gallery", "sculpture_hall", "art_gallery"], ["cafe", "gift_shop", "print_room"]
                nfill = sfill = "art_gallery"
            else:
                north, south = ["fossil_hall", "mineral_room"], ["cafe", "gift_shop", "artefact_room"]
                nfill = sfill = "artefact_room"
        else:
            north, south = ["artefact_room", "conservation_lab", "archive"], ["art_gallery", "office"]
            nfill = sfill = "artefact_room"
        _band(pl, 0, cols, 0, D, "s", north, nfill, frng, out, f, [(core, cols)])
        _band(pl, 0, cols, D + 2, ROWS, "n", south, sfill, frng, out, f, skip_s)
        _collect(meta, out)
        meta["galleries"] += [[r.id, kind, g] for kind, r, g in out if kind in ARCHES]
    _stairs(p, meta["cores"], [(core + 2, D - 1)] if lift and top else [])


def _cleanroom(pl, x0, meta, f):
    """An airlock off the corridor into a clean room behind it (east)."""
    air = pl.room("airlock", x0, 0, x0 + 2, D)
    clean = pl.room("clean_room", x0 + 2, 0, x0 + 7, D)
    pl.door(air, (x0, D - 1), "s", "glass")
    pl.door(air, (x0 + 1, 1), "e", "glass")
    meta["rooms"] += [[air.id, "airlock", f], [clean.id, "clean_room", f]]
    meta["clean_room"] = clean.id
    return (x0, x0 + 7)


def _lab(p, rng, prog, tag, meta, variant):
    top = prog["floors"] - 1
    lift = bool(prog.get("lift"))
    cols = rng.randint(*prog["cols"])
    cols += cols % 2
    p.cols, p.rows = cols, ROWS
    core_w = 5 if lift else 4
    core = cols - core_w
    meta["cores"] = [core] if top else []
    lob = _lobby_span(cols, 4, cols // 2 + 2)
    for f in range(prog["floors"]):
        pl = _Plate(p, f)
        frng = random.Random(f"venue-{tag}-{f}")
        out = []
        hall = pl.room("lab_hall", 0, D, cols, D + 2)
        _core(pl, core, f, top, lift and top > 0)
        skip_n, skip_s = [(core, cols)], []
        if f == 0:
            pl.door(hall, (0, D + 1), "w", "door")
            lb = pl.room("lab_lobby", lob[0], D + 2, lob[1], ROWS)
            _open_to_hall(pl, lb, lob[0], lob[1])
            _front(pl, lb, lob[0] + 1)
            meta["lobby"] = lb.id
            skip_s.append(lob)
        if variant == "biolab":
            skip_n.append(_cleanroom(pl, 0, meta, f))
            north, south = ["fume_lab", "specimen_store", "cold_room"], ["changing_room", "office", "break_room"]
            nfill, sfill = "wet_lab", "wet_lab"
        elif f == 0:
            north, south = ["wet_lab", "fume_lab", "cold_room", "specimen_store"], ["meeting_room", "office",
                                                                                     "break_room"]
            nfill, sfill = "wet_lab", "office"
        else:
            north, south = ["server_room", "wet_lab", "fume_lab"], ["office", "meeting_room", "office"]
            nfill, sfill = "wet_lab", "office"
        _band(pl, 0, cols, 0, D, "s", north, nfill, frng, out, f, skip_n)
        _band(pl, 0, cols, D + 2, ROWS, "n", south, sfill, frng, out, f, skip_s)
        _collect(meta, out)
        meta["labs"] += [[r.id, kind, g] for kind, r, g in out if kind in ("wet_lab", "fume_lab")]
    _stairs(p, meta["cores"], [(core + 2, D - 1)] if lift and top else [])


def _storage(p, rng, prog, tag, meta):
    top = prog["floors"] - 1
    cols = rng.randint(*prog["cols"])
    p.cols, p.rows = cols, ROWS
    meta["cores"] = [0]
    for f in range(prog["floors"]):
        pl = _Plate(p, f)
        frng = random.Random(f"venue-{tag}-{f}")
        out = []
        hall = pl.room("storage_hall", 0, D, cols, D + 2)
        _core(pl, 0, f, top, True)
        skip_s = []
        if f == 0:
            pl.door(hall, (0, D + 1), "w", "door")
            office = pl.room("storage_office", cols - 4, D + 2, cols, ROWS)
            pl.door(office, (cols - 3, D + 2), "n", "glass")
            _front(pl, office, cols - 3)
            meta["lobby"] = office.id
            skip_s.append((cols - 4, cols))
        _band(pl, 0, cols, 0, D, "s", [], "storage_unit", frng, out, f, [(0, 5)])
        _band(pl, 0, cols, D + 2, ROWS, "n", [], "storage_unit", frng, out, f, skip_s)
        meta["units"] += [[r.id, kind, g] for kind, r, g in out if kind == "storage_unit"]
        _collect(meta, [o for o in out if o[0] != "storage_unit"])
    _stairs(p, meta["cores"], [(2, D - 1)])


def _lobby(p, rng, prog, tag, meta, variant):
    top = prog["floors"] - 1
    cols = rng.randint(*prog["cols"])
    cols += cols % 2
    p.cols, p.rows = cols, ROWS
    lift_core = cols // 2 - 2
    fire = cols - 4
    meta["cores"] = [lift_core, fire]
    lob = _lobby_span(cols, 8)
    hall_kind = "office_hall" if variant == "office" else "hotel_hall"
    for f in range(prog["floors"]):
        pl = _Plate(p, f)
        frng = random.Random(f"venue-{tag}-{f}")
        out = []
        hall = pl.room(hall_kind, 0, D, cols, D + 2)
        _core(pl, lift_core, f, top, True)
        _core(pl, fire, f, top, False)
        skip_n, skip_s = [(lift_core, lift_core + 5), (fire, cols)], []
        if f == 0:
            pl.door(hall, (0, D + 1), "w", "door")
            kind = "office_lobby" if variant == "office" else "hotel_lobby"
            lb = pl.room(kind, lob[0], D + 2, lob[1], ROWS)
            _open_to_hall(pl, lb, lob[0], lob[1])
            _front(pl, lb, lob[0] + 3)
            meta["lobby"] = lb.id
            skip_s.append(lob)
            if variant == "office":
                north, south = ["mail_room", "meeting_room"], ["cafe", "meeting_room"]
                nfill, sfill = "office", "meeting_room"
            else:
                north, south = ["kitchen", "luggage_room", "office"], ["restaurant", "hotel_bar"]
                nfill, sfill = "meeting_room", "meeting_room"
        elif variant == "office":
            north, south = ["meeting_room", "break_room", "private_office"], ["open_office", "meeting_room"]
            nfill, sfill = "private_office", "open_office"
        else:
            north, south = ["linen_room"], []
            nfill, sfill = "guest_room", "guest_room"
        _band(pl, 0, cols, 0, D, "s", north, nfill, frng, out, f, skip_n)
        _band(pl, 0, cols, D + 2, ROWS, "n", south, sfill, frng, out, f, skip_s)
        _collect(meta, out)
        meta["guest_rooms"] += [[r.id, kind, g] for kind, r, g in out if kind == "guest_room"]
    meta["lifts"] = [[lift_core + 2, D - 1]]
    _stairs(p, meta["cores"], [(lift_core + 2, D - 1)])


# --------------------------------------------------------------------------- the open buildings

def _church(p, rng, prog, tag, meta):
    cols = rng.randint(*prog["cols"])
    rows = prog["rows"]
    p.cols, p.rows = cols, rows
    pl = _Plate(p, 0)
    mid = rows // 2
    e = cols - 4
    narthex = pl.room("narthex", 0, 0, 2, rows)
    nave = pl.room("nave", 2, 0, e, rows)
    chancel = pl.room("chancel", e, 2, cols, rows - 2)
    vestry = pl.room("vestry", e, 0, cols, 2)
    side = pl.room("side_chapel", e, rows - 2, cols, rows)
    pl.door(narthex, (0, mid - 1), "w", "door")              # the west doors
    pl.door(narthex, (0, mid), "w", "door")
    for j in (mid - 1, mid):
        pl.door(narthex, (1, j), "e", "arch")
    for j in range(2, rows - 2):
        pl.door(chancel, (e, j), "w", "open")
    pl.door(vestry, (e, 1), "w", "door")
    pl.door(vestry, (cols - 1, 0), "n", "door")               # the priest's door
    pl.door(side, (e, rows - 2), "w", "arch")
    meta.update(lobby=narthex.id, nave=nave.id, chancel=chancel.id, aisle=[mid - 1, mid],
                altar=[cols - 2, mid])
    meta["rooms"] += [[r.id, r.kind, 0] for r in (narthex, nave, chancel, vestry, side)]


def _warehouse(p, rng, prog, tag, meta):
    cols = rng.randint(*prog["cols"])
    rows = prog["rows"]
    p.cols, p.rows = cols, rows
    pl = _Plate(p, 0)
    e = cols - 4
    floor = pl.room("warehouse_hall", 0, 0, e, rows)
    rooms = [("dock_office", 0, 4), ("washroom", 4, 6), ("break_room", 6, 9), ("warehouse_lobby", 9, rows)]
    for kind, j0, j1 in rooms:
        r = pl.room(kind, e, j0, cols, j1)
        pl.door(r, (e, j0 + (1 if j1 - j0 > 2 else 0)), "w", "glass" if kind == "dock_office" else "door")
        meta["rooms"].append([r.id, kind, 0])
        if kind == "warehouse_lobby":
            pl.door(r, (e + 1, rows - 1), "s", "glass")
            pl.door(r, (e + 2, rows - 1), "s", "glass")
            meta["lobby"] = r.id
    for b in range(e // 4):                                   # the docks along the north
        x0 = b * 4 + 1
        for i in (x0, x0 + 1):
            pl.door(floor, (i, 0), "n", "open")
        meta["docks"].append([x0, x0 + 2])
    for j in (rows // 2 - 1, rows // 2):                      # a drive-in door at the west end
        pl.door(floor, (0, j), "w", "open")
    meta["drive_in"] = [rows // 2 - 1, rows // 2 + 1]
    meta["floor_room"] = floor.id


def _tavern(p, rng, prog, tag, meta):
    top = prog["floors"] - 1
    cols = rng.randint(*prog["cols"])
    p.cols, p.rows = cols, ROWS
    meta["cores"] = [6] if top else []
    for f in range(prog["floors"]):
        pl = _Plate(p, f)
        frng = random.Random(f"venue-{tag}-{f}")
        out = []
        if f == 0:
            bar = pl.room("bar_room", 0, D, cols - 3, ROWS)
            snug = pl.room("snug", cols - 3, D, cols, ROWS)
            for j in (D + 1, D + 2):
                pl.door(snug, (cols - 3, j), "w", "arch")
            _front(pl, bar, 2, 2, "door")
            pl.door(snug, (cols - 2, ROWS - 1), "s", "door")
            kitchen = pl.room("kitchen", 0, 0, 4, D)
            pl.door(kitchen, (2, D - 1), "s", "door")
            cellar = pl.room("cellar", 4, 0, 6, D)
            pl.door(cellar, (4, D - 1), "s", "door")
            _core(pl, 6, f, top, False)
            back = pl.room("office" if top else "storeroom", 10, 0, cols, D)
            pl.door(back, (10, D - 1), "s", "door")
            meta.update(lobby=bar.id, bar=bar.id, snug=snug.id)
            out += [("kitchen", kitchen, f), ("cellar", cellar, f), (back.kind, back, f), ("snug", snug, f)]
        else:
            pl.room("inn_hall", 0, D, cols, D + 2)
            _core(pl, 6, f, top, False)
            _band(pl, 0, 6, 0, D, "s", [], "guest_room", frng, out, f)
            _band(pl, 10, cols, 0, D, "s", ["linen_room"], "storeroom", frng, out, f)
            _band(pl, 0, cols, D + 2, ROWS, "n", [], "guest_room", frng, out, f)
            meta["guest_rooms"] += [[r.id, kind, g] for kind, r, g in out if kind == "guest_room"]
        _collect(meta, out)
    _stairs(p, meta["cores"])


# --------------------------------------------------------------------------- all of them

def _windows(p):
    rng = random.Random(f"{p.name}-windows")
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in p.doors}
    out = []
    for f in range(len(p.floors)):
        for c, s in p.outer_edges():
            r = p.room_at(f, c)
            if (f, c, s) in doors or r is None or r.kind in NO_WINDOWS:
                continue
            if r.kind == "warehouse_hall" and s == "n":
                continue
            if r.kind == "nave":
                chance = 0.0 if s == "w" else (1.0 if c[0] % 2 == 0 else 0.0)
            else:
                chance = 0.85 if r.kind in BRIGHT else 0.55
            if rng.random() < chance:
                out.append((f, c, s))
    return out


def generate(kind="prison", variant=None, seed=0, decay=-1.0):
    """A plan of a `kind` of building (see the module docstring) in one of
    its `variant`s (default the first), the same for the same seed."""
    if kind not in VENUES:
        raise ValueError(f"unknown venue {kind!r}: use one of {list(VENUES)}")
    variant = variant or KINDS[kind][0]
    if variant not in VENUES[kind]:
        raise ValueError(f"unknown {kind} {variant!r}: use one of {KINDS[kind]}")
    prog = VENUES[kind][variant]
    decay = prog.get("decay", 0.0) if decay is None or decay < 0 else min(1.0, float(decay))
    tag = f"{kind}-{variant}-{seed}"
    rng = random.Random(f"venue-{tag}")
    p = P.Plan(1, 1, list(prog["heights"]), f"{kind}_{variant}", base=0)
    meta = {"kind": kind, "lobby": None, "rooms": [], "cores": [], "cells": [], "galleries": [], "labs": [],
            "units": [], "guest_rooms": [], "docks": []}
    if kind == "prison":
        _prison(p, rng, prog, tag, meta)
    elif kind == "museum":
        _museum(p, rng, prog, tag, meta, variant)
    elif kind == "lab":
        _lab(p, rng, prog, tag, meta, variant)
    elif kind == "church":
        _church(p, rng, prog, tag, meta)
    elif kind == "warehouse":
        (_warehouse if variant == "distribution" else _storage)(p, rng, prog, tag, meta)
    elif kind == "lobby":
        _lobby(p, rng, prog, tag, meta, variant)
    else:
        _tavern(p, rng, prog, tag, meta)
    first = [d for d in p.doors if d["rooms"][1] is None and p.rooms[d["rooms"][0]].kind in LOBBIES]
    p.doors = first + [d for d in p.doors if d not in first]   # the main way in first
    p.windows = _windows(p)
    p.meta = dict(meta, variant=variant, decay=round(decay, 3), seed=seed)
    return p
