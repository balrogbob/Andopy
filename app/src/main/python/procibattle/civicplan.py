"""Plans of hospitals and of fire, ambulance and police stations:
procibattle.plan plans that kits/walkable.py (and kits/emergency.py) build.
Cells are 2 m.

Like a school (schoolplan.py), each is a long block round a corridor two
cells wide, west to east, with a band of rooms four cells deep either side
(north and south); the way in is on the south.

Hospitals (generate_hospital):

  clinic      one storey: a lobby and waiting room, exam rooms, a
              treatment room, a lab, a pharmacy, a staff room
  community   two storeys: the emergency department at the west end (an
              ambulance entrance, treatment bays, resus, triage), imaging,
              a lab, exam and consulting rooms, the lobby, a waiting room
              and a pharmacy; upstairs, operating theatres over the
              emergency department with recovery beside them, wards,
              single rooms, a nurse station and intensive care
  general     three storeys: the same ground floor; a surgical floor
              (theatres, recovery, intensive care, a sterile store); a
              ward floor (wards, single rooms, a nurse station, a day room)
  abandoned   the community hospital gone to ruin (kits/emergency.py adds
              the debris, the dead lights, the broken glass)

Stations (generate_station):

  fire_volunteer     one storey: two apparatus bays, a turnout room, a
                     watch office, a lobby, a training room, a day room
  fire_station       two storeys: three bays; upstairs bunk rooms, a day
                     room, a kitchen, a fitness room, the captain's office
                     and a fire pole down into the bays
  fire_hq            the same with four drive-through bays
  ambulance_station  one storey: two bays, a supply room, a crew room, a
                     bunk room
  police_post        one storey: a lobby with the front desk, two holding
                     cells behind bars, an interview room, offices
  police_station     two storeys: a sally port (a garage for the van) into
                     booking, three holding cells, interview rooms,
                     evidence, records, the duty office; upstairs the
                     squad room, a briefing room, the chief's office,
                     locker rooms

    p = civicplan.generate_hospital("general", seed=2)
    print(p.ascii(0))
    p.meta["wards"]          # [[room id, kind, storey], ...]
    s = civicplan.generate_station("fire_station", seed=1)
    s.meta["bays"]           # [[first column, last column + 1], ...]

`decay` (0 to 1) runs any of them down (-1: the variant's own). Standard
library only.
"""

import random

from . import plan as P
from .megaplan import _Plate

D = 4                 # each band's depth, in cells
ROWS = 2 * D + 2      # the two bands and the corridor
BAY = 3               # an apparatus bay's width, in cells (6 m)

HOSPITALS = {
    "clinic": dict(kind="clinic", floors=["clinic"], er=0, mid=(18, 22), decay=0.0),
    "community": dict(kind="community", floors=["ground", "mixed"], er=9, mid=(26, 30), decay=0.0),
    "general": dict(kind="general", floors=["ground", "surgical", "ward"], er=10, mid=(30, 36), decay=0.0),
    "abandoned": dict(kind="community", floors=["ground", "mixed"], er=9, mid=(26, 30), decay=0.8),
}
HOSPITAL_KINDS = list(HOSPITALS)
HOSPITAL_HEIGHTS = {"clinic": [4.0], "community": [4.2, 4.0], "general": [4.4, 4.0, 4.0]}

STATIONS = {
    "fire_volunteer": dict(service="fire", floors=1, bays=2, east=(9, 10), heights=[4.8], decay=0.0),
    "fire_station": dict(service="fire", floors=2, bays=3, east=(10, 12), heights=[4.8, 3.6], decay=0.0),
    "fire_hq": dict(service="fire", floors=2, bays=4, east=(12, 14), heights=[5.0, 3.6], through=True,
                    decay=0.0),
    "ambulance_station": dict(service="ambulance", floors=1, bays=2, east=(9, 10), heights=[4.4], decay=0.0),
    "police_post": dict(service="police", floors=1, east=(16, 18), heights=[4.0], decay=0.0),
    "police_station": dict(service="police", floors=2, east=(22, 26), heights=[4.0, 3.8], sally=True,
                           decay=0.0),
}
STATION_KINDS = list(STATIONS)

# each room kind's width along its band, in cells
WIDTHS = {
    "exam_room": (2, 3), "consult": (2, 2), "treatment": (3, 4), "imaging": (4, 5), "lab": (3, 4),
    "pharmacy": (3, 4), "staff_room": (3, 3), "ward": (4, 5), "single_room": (2, 2), "icu": (5, 6),
    "nurse_station": (2, 3), "sterile_store": (2, 3), "day_room": (4, 5), "storeroom": (2, 2),
    "waiting_room": (4, 5), "office": (3, 3), "bunk_room": (3, 4), "kitchen": (3, 4), "fitness_room": (4, 5),
    "training_room": (4, 5), "crew_room": (4, 5), "captain_office": (3, 3), "washroom": (2, 2),
    "workshop": (3, 3), "decon_room": (2, 2), "hose_store": (2, 3), "supply_room": (3, 3),
    "interview_room": (2, 2), "records": (3, 3), "duty_office": (3, 4), "evidence_room": (3, 3),
    "locker_room": (3, 4), "squad_room": (6, 8), "briefing_room": (4, 5), "chief_office": (3, 3),
    "break_room": (3, 4), "police_lobby": (4, 4),
}
WARDS = {"ward", "single_room", "icu", "recovery", "emergency"}       # rooms with beds
NO_WINDOWS = {"stairwell", "lift", "utility", "washroom", "storeroom", "imaging", "operating_theatre",
              "sterile_store", "resus", "holding_cell", "cell_corridor", "evidence_room", "interview_room",
              "pole_hole", "hose_store", "decon_room", "station_hall", "hospital_hall"}
GLASS = {"lab", "pharmacy", "icu", "watch_office", "training_room", "briefing_room", "squad_room",
         "duty_office"}
OPEN_FRONT = {"nurse_station"}                                      # a counter onto the corridor, no wall


def _core(pl, s, f, top, lift, toilets="washroom"):
    """A fire stair at columns s, s+1 of the north band (its foot and head in
    the corridor), toilets east of it and, with `lift`, a lift by the
    corridor with a cupboard behind it; on one storey a store in place of
    the stair. Returns the columns it takes."""
    if top == 0:
        stair = pl.room("storeroom", s, 0, s + 2, D)
        pl.door(stair, (s, D - 1), "s", "door")
    else:
        stair = pl.room("stairwell", s, 0, s + 2, D)
    if f < top:
        pl.door(stair, (s, D - 1), "s", "open")
    if f > 0:
        pl.door(stair, (s + 1, D - 1), "s", "open")
    at = s + 2
    if lift:
        car = pl.room("lift", at, D - 1, at + 1, D)
        cupboard = pl.room("utility", at, 0, at + 1, D - 1)
        pl.door(car, (at, D - 1), "s", "lift")
        at += 1
    wc = pl.room(toilets, at, 0, at + 2, D)
    pl.door(wc, (at, D - 1), "s", "door")
    if lift:
        pl.door(cupboard, (at - 1, 0), "e", "door")
    return (s, at + 2)


def _band(pl, i0, i1, j0, j1, front, kinds, filler, rng, out, f, skip=()):
    """Rooms along a band from i0 to i1 (not over the `skip` spans), each
    through the band's depth with its door on the corridor (`front`):
    `kinds` first, in order, then `filler`."""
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
            room_left = a1 - x
            if room_left < lo:
                kind, w = ("storeroom" if room_left >= 2 else "utility"), room_left
            else:
                if kinds:
                    kinds.pop(0)
                w = min(w, room_left)
                if 0 < room_left - w < 2:    # no sliver left over
                    w = room_left
            r = pl.room(kind, x, j0, x + w, j1)
            if kind in OPEN_FRONT:
                for i in range(x, x + w):
                    pl.door(r, (i, row), front, "open")
            else:
                door = "glass" if kind in GLASS else "door"
                pl.door(r, (x + (1 if w > 2 else 0), row), front, door)
                if w >= 5:
                    pl.door(r, (x + w - 2, row), front, door)
            out.append((kind, r, f))
            x += w


def _stairs(p, cores, lift_cells=()):
    for f in range(len(p.floors) - 1):
        for s in cores:
            cells = [(i, j) for j in range(D) for i in range(s, s + 2)]
            p.links.append(P.Link("switchback", f, cells, cells, [(s, D)], [(s + 1, D)], "s", "s"))
        for c in lift_cells:
            p.voids[f + 1].add(c)


# --------------------------------------------------------------------------- hospitals

def _hospital(p, rng, prog, tag):
    ew = prog["er"]
    floors = prog["floors"]
    top = len(floors) - 1
    mid = rng.randint(*prog["mid"])
    mid += mid % 2
    cols = ew + mid
    p.cols, p.rows = cols, ROWS
    west_core = ew
    lift = top > 0
    core_w = 5 if lift else 4
    east_core = cols - 4
    cx = ew + mid // 2                       # the lobby's middle
    lobby = (cx - 2, cx + 2)
    waiting = (lobby[0] - 5, lobby[0])
    pharmacy = (lobby[1], lobby[1] + 4)
    meta = {"kind": prog["kind"], "wards": [], "er": None, "theatres": [], "lobby": None, "rooms": [],
            "cores": [west_core] + ([east_core] if top > 0 else []), "nurse_stations": []}
    for f, plan in enumerate(floors):
        pl = _Plate(p, f)
        frng = random.Random(f"hospital-{tag}-{f}")
        out = []
        west = ew if f == 0 else 0
        hall = pl.room("hospital_hall", west, D, cols, D + 2)
        if f == 0:
            pl.door(hall, (cols - 1, D), "e", "door")             # the back way out
        # the west block: the emergency department below, theatres or wards above
        if ew and f == 0:
            er = pl.room("emergency", 0, D, ew, ROWS)
            resus = pl.room("resus", 0, 0, 4, D)
            triage = pl.room("triage", 4, 0, ew, D)
            for j in (D + 2, D + 3):
                pl.door(er, (0, j), "w", "glass")                  # the ambulance entrance
            pl.door(resus, (1, D - 1), "s", "door")
            pl.door(resus, (2, D - 1), "s", "door")
            pl.door(triage, (5, D - 1), "s", "door")
            pl.door(hall, (ew, D), "w", "glass")
            pl.door(hall, (ew, D + 1), "w", "glass")
            meta["er"] = er.id
            meta["wards"].append([er.id, "emergency", f])
            meta["rooms"] += [[resus.id, "resus", f], [triage.id, "triage", f]]
        elif ew:
            if plan in ("surgical", "mixed"):
                at = 0
                for w in ((4, ew - 4) if plan == "mixed" or ew < 10 else (5, ew - 5)):
                    t = pl.room("operating_theatre", at, 0, at + w, D)
                    pl.door(t, (at + 1, D - 1), "s", "door")
                    meta["theatres"].append([t.id, "operating_theatre", f])
                    at += w
                rec = pl.room("recovery", 0, D + 2, ew, ROWS)
                pl.door(rec, (1, D + 2), "n", "door")
                pl.door(rec, (ew - 2, D + 2), "n", "door")
                meta["wards"].append([rec.id, "recovery", f])
            else:
                for j0, j1, front in ((0, D, "s"), (D + 2, ROWS, "n")):
                    r = pl.room("ward", 0, j0, ew, j1)
                    row = j1 - 1 if front == "s" else j0
                    pl.door(r, (1, row), front, "door")
                    pl.door(r, (ew - 2, row), front, "door")
                    meta["wards"].append([r.id, "ward", f])
        # the cores
        _core(pl, west_core, f, top, lift)
        skip_n = [(west_core, west_core + core_w)]
        if top > 0:
            _core(pl, east_core, f, top, False)
            skip_n.append((east_core, east_core + 4))
        # the bands
        skip_s = []
        if plan in ("ground", "clinic"):
            lb = pl.room("hospital_lobby", lobby[0], D + 2, lobby[1], ROWS)
            for i in range(lobby[0], lobby[1]):
                pl.door(lb, (i, D + 2), "n", "open")
            pl.door(lb, (lobby[0] + 1, ROWS - 1), "s", "glass")
            pl.door(lb, (lobby[0] + 2, ROWS - 1), "s", "glass")
            wr = pl.room("waiting_room", waiting[0], D + 2, waiting[1], ROWS)
            for j in (D + 3, D + 4):
                pl.door(wr, (waiting[1] - 1, j), "e", "open")
            ph = pl.room("pharmacy", pharmacy[0], D + 2, pharmacy[1], ROWS)
            pl.door(ph, (pharmacy[0] + 1, D + 2), "n", "glass")
            pl.door(ph, (pharmacy[0], ROWS - 2), "w", "open")
            meta["lobby"] = lb.id
            meta["rooms"] += [[wr.id, "waiting_room", f], [ph.id, "pharmacy", f]]
            skip_s.append((waiting[0], pharmacy[1]))
            if plan == "clinic":
                north, nfill = ["treatment", "lab", "staff_room"], "exam_room"
                south, sfill = ["exam_room", "consult"], "exam_room"
            else:
                north, nfill = ["imaging", "lab", "staff_room", "treatment"], "exam_room"
                south, sfill = ["consult", "exam_room"], "consult"
        elif plan == "surgical":
            north, nfill = ["sterile_store", "nurse_station", "staff_room"], "single_room"
            south, sfill = ["icu", "icu", "storeroom"], "single_room"
        else:                       # ward floors (and the bands of a mixed one)
            north, nfill = ["nurse_station", "ward", "single_room", "single_room", "ward"], "single_room"
            south, sfill = (["icu", "day_room", "ward"] if plan == "mixed" else ["day_room", "ward"]), "ward"
        _band(pl, ew, cols, 0, D, "s", list(north), nfill, frng, out, f, skip_n)
        _band(pl, ew, cols, D + 2, ROWS, "n", list(south), sfill, frng, out, f, skip_s)
        for kind, r, g in out:
            if kind in WARDS:
                meta["wards"].append([r.id, kind, g])
            elif kind == "nurse_station":
                meta["nurse_stations"].append([r.id, kind, g])
            else:
                meta["rooms"].append([r.id, kind, g])
    _stairs(p, meta["cores"], [(west_core + 2, D - 1)] if lift else [])
    return meta


def generate_hospital(variant="community", seed=0, decay=-1.0):
    """A plan of a hospital (see the module docstring), the same for the same seed."""
    if variant not in HOSPITALS:
        raise ValueError(f"unknown hospital {variant!r}: use one of {HOSPITAL_KINDS}")
    prog = HOSPITALS[variant]
    decay = prog["decay"] if decay is None or decay < 0 else min(1.0, float(decay))
    rng = random.Random(f"hospital-{variant}-{seed}")
    p = P.Plan(1, 1, list(HOSPITAL_HEIGHTS[prog["kind"]]), f"hospital_{variant}", base=0)
    meta = _hospital(p, rng, prog, f"{variant}-{seed}")
    return _finish(p, meta, variant, seed, decay, ("hospital_lobby",))


# --------------------------------------------------------------------------- stations

def _bays(p, pl, prog, meta):
    """The apparatus bays at the west end, the whole depth: each bay's front
    open to the apron (kits/emergency.py hangs the doors), its back too on a
    drive-through station."""
    bw = BAY * prog["bays"]
    bay = pl.room("apparatus_bay", 0, 0, bw, ROWS)
    for b in range(prog["bays"]):
        for i in range(b * BAY, (b + 1) * BAY):
            pl.door(bay, (i, ROWS - 1), "s", "open")
            if prog.get("through"):
                pl.door(bay, (i, 0), "n", "open")
        meta["bays"].append([b * BAY, (b + 1) * BAY])
    meta["bay_room"] = bay.id
    return bay, bw


def _fire(p, rng, prog, tag, meta):
    service = prog["service"]
    top = prog["floors"] - 1
    east = rng.randint(*prog["east"])
    bw = BAY * prog["bays"]
    cols = bw + east
    p.cols, p.rows = cols, ROWS
    _bays(p, _Plate(p, 0), prog, meta)
    core = cols - 4
    meta["cores"] = [core] if top else []
    for f in range(prog["floors"]):
        pl = _Plate(p, f)
        frng = random.Random(f"station-{tag}-{f}")
        out = []
        if f == 0:
            hall = pl.room("station_hall", bw, D, cols, D + 2)
            _core(pl, core, f, top, False)
            pl.door(hall, (bw, D), "w", "door")
            pl.door(hall, (cols - 1, D + 1), "e", "door")
            gear = pl.room("turnout_room" if service == "fire" else "supply_room", bw, 0, bw + 3, D)
            pl.door(gear, (bw, 1), "w", "door")
            pl.door(gear, (bw + 1, D - 1), "s", "door")
            watch = pl.room("watch_office", bw, D + 2, bw + 3, ROWS)
            pl.door(watch, (bw, D + 3), "w", "glass")
            pl.door(watch, (bw + 1, D + 2), "n", "door")
            lobby = pl.room("station_lobby", bw + 3, D + 2, bw + 6, ROWS)
            pl.door(lobby, (bw + 4, ROWS - 1), "s", "glass")
            pl.door(lobby, (bw + 4, D + 2), "n", "door")
            meta["lobby"] = lobby.id
            meta["rooms"] += [[gear.id, gear.kind, f], [watch.id, "watch_office", f]]
            if service == "ambulance":
                north, south = ["decon_room", "washroom"], ["crew_room", "bunk_room", "kitchen"]
            elif top:
                north, south = ["hose_store", "workshop", "decon_room"], ["office", "training_room"]
            else:
                north, south = ["hose_store", "decon_room"], ["training_room", "day_room"]
            _band(pl, bw + 3, core, 0, D, "s", north, "storeroom", frng, out, f)
            _band(pl, bw + 6, cols, D + 2, ROWS, "n", south, "office", frng, out, f)
        else:
            pl.room("station_hall", 0, D, cols, D + 2)
            _core(pl, core, f, top, False)
            pole = pl.room("pole_hole", bw - 1, D - 1, bw, D)
            pl.door(pole, (bw - 1, D - 1), "s", "open")
            meta["pole"] = [bw - 1, D - 1]
            p.voids[f].add((bw - 1, D - 1))
            store = pl.room("storeroom", bw - 1, 0, bw, D - 1)
            _band(pl, 0, bw - 1, 0, D, "s", [], "bunk_room", frng, out, f)
            pl.door(store, (bw - 1, D - 2), "w", "door")
            _band(pl, bw, core, 0, D, "s", ["washroom", "captain_office"], "bunk_room", frng, out, f)
            _band(pl, 0, cols, D + 2, ROWS, "n", ["day_room", "kitchen", "fitness_room"], "office", frng, out,
                  f)
        meta["rooms"] += [[r.id, kind, g] for kind, r, g in out]
    _stairs(p, meta["cores"])


def _cells(pl, x0, n, meta, f):
    """A cell block in the north band from column x0: `n` holding cells two
    cells wide behind bars, a passage along their fronts, a door from the
    passage onto the corridor. Returns the columns it takes."""
    x1 = x0 + 2 * n
    walk = pl.room("cell_corridor", x0, 2, x1, D)
    pl.door(walk, (x0, D - 1), "s", "door")
    for k in range(n):
        c = pl.room("holding_cell", x0 + 2 * k, 0, x0 + 2 * k + 2, 2)
        pl.door(c, (x0 + 2 * k, 1), "s", "bars")
        meta["cells"].append([c.id, "holding_cell", f])
    meta["rooms"].append([walk.id, "cell_corridor", f])
    return walk, (x0, x1)


def _police(p, rng, prog, tag, meta):
    top = prog["floors"] - 1
    east = rng.randint(*prog["east"])
    sally = 4 if prog.get("sally") else 0
    cols = sally + east
    p.cols, p.rows = cols, ROWS
    core = cols - 4
    meta["cores"] = [core] if top else []
    for f in range(prog["floors"]):
        pl = _Plate(p, f)
        frng = random.Random(f"station-{tag}-{f}")
        out = []
        if f == 0:
            hall = pl.room("station_hall", sally, D, cols, D + 2)
            _core(pl, core, f, top, False)
            pl.door(hall, (cols - 1, D + 1), "e", "door")
            at = sally
            if sally:
                port = pl.room("sally_port", 0, 0, sally, ROWS)
                for i in range(1, sally):
                    pl.door(port, (i, ROWS - 1), "s", "open")
                meta["bays"].append([1, sally])
                meta["bay_room"] = port.id
                booking = pl.room("booking", sally, 0, sally + 3, D)
                pl.door(booking, (sally, 1), "w", "door")
                pl.door(booking, (sally + 1, D - 1), "s", "door")
                meta["rooms"].append([booking.id, "booking", f])
                at = sally + 3
            walk, (c0, c1) = _cells(pl, at, 3 if sally else 2, meta, f)
            if sally:
                pl.door(walk, (c0, 3), "w", "door")
            north = ["evidence_room", "locker_room"] if sally else ["evidence_room"]
            _band(pl, c1, core, 0, D, "s", north, "office", frng, out, f)
            south = (["interview_room", "interview_room", "police_lobby", "duty_office", "records"] if sally else
                     ["interview_room", "police_lobby", "duty_office"])
            _band(pl, sally, cols, D + 2, ROWS, "n", south, "office", frng, out, f)
            for kind, r, g in out:
                if kind == "police_lobby":
                    x0 = r.rect[0]
                    pl.door(r, (x0 + 1, ROWS - 1), "s", "glass")
                    pl.door(r, (x0 + 2, ROWS - 1), "s", "glass")
                    meta["lobby"] = r.id
        else:
            pl.room("station_hall", 0, D, cols, D + 2)
            _core(pl, core, f, top, False)
            _band(pl, 0, core, 0, D, "s", ["squad_room", "briefing_room", "break_room"], "office", frng, out, f)
            _band(pl, 0, cols, D + 2, ROWS, "n", ["chief_office", "locker_room", "squad_room"], "office", frng,
                  out, f)
        meta["rooms"] += [[r.id, kind, g] for kind, r, g in out]
    _stairs(p, meta["cores"])


def generate_station(variant="fire_station", seed=0, decay=-1.0):
    """A plan of a fire, ambulance or police station (see the module
    docstring), the same for the same seed."""
    if variant not in STATIONS:
        raise ValueError(f"unknown station {variant!r}: use one of {STATION_KINDS}")
    prog = STATIONS[variant]
    decay = prog["decay"] if decay is None or decay < 0 else min(1.0, float(decay))
    rng = random.Random(f"station-{variant}-{seed}")
    p = P.Plan(1, 1, list(prog["heights"]), f"station_{variant}", base=0)
    meta = {"service": prog["service"], "bays": [], "bay_room": None, "cells": [], "lobby": None, "rooms": [],
            "cores": [], "pole": None, "through": bool(prog.get("through"))}
    tag = f"{variant}-{seed}"
    if prog["service"] == "police":
        _police(p, rng, prog, tag, meta)
    else:
        _fire(p, rng, prog, tag, meta)
    return _finish(p, meta, variant, seed, decay, ("station_lobby", "police_lobby"))


# --------------------------------------------------------------------------- both

def _windows(p):
    rng = random.Random(f"{p.name}-windows")
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in p.doors}
    out = []
    for f in range(len(p.floors)):
        for c, s in p.outer_edges():
            r = p.room_at(f, c)
            if (f, c, s) in doors or r is None or r.kind in NO_WINDOWS:
                continue
            if r.kind in ("apparatus_bay", "sally_port") and s == "s":
                continue
            chance = 0.85 if r.kind in WARDS or r.kind in ("bunk_room", "day_room", "squad_room") else 0.6
            if rng.random() < chance:
                out.append((f, c, s))
    return out


def _finish(p, meta, variant, seed, decay, lobbies):
    first = [d for d in p.doors if d["rooms"][1] is None and p.rooms[d["rooms"][0]].kind in lobbies]
    p.doors = first + [d for d in p.doors if d not in first]   # the main way in first
    p.windows = _windows(p)
    p.meta = dict(meta, variant=variant, decay=round(decay, 3), seed=seed)
    return p
