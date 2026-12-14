"""Plans of schools, procibattle.plan plans that kits/walkable.py (and
kits/school.py) build. Cells are 2 m.

Every school is a long block round a corridor two cells wide, west to
east, with a band of rooms four cells deep either side:

  west     the gym (two storeys high: a void room over it upstairs), or in
           an elementary school a multipurpose hall with a stage
  east     the cafeteria and its kitchen below; the library over them
  north    fire stairs (switchbacks) at both ends of the corridor, a lift
           and toilets by the west one, locker rooms by the gym; the rest
           classrooms and special rooms
  south    the main entrance in the middle (glass doors, the front office,
           the principal's office, the nurse) and classrooms either side;
           in a high school an auditorium with a stage, in a college a
           lecture hall (both two storeys high, like the gym)

  elementary  one storey: classrooms, kindergarten rooms, art, music, a
              computer lab and a library down the bands
  middle      two storeys: classrooms, science labs, art, music, computers,
              locker rooms, lockers down the corridors
  high        two storeys and bigger: labs, a workshop, a band room, an
              auditorium, locker rooms, lockers
  college     three storeys: seminar rooms, a lecture hall, labs, faculty
              offices, a student lounge, a cafe in place of the cafeteria
  abandoned   the high school gone to ruin (kits/school.py adds the
              debris, the dead lights, the broken glass)

    p = schoolplan.generate("high", seed=2)
    print(p.ascii(0))
    p.meta["classrooms"]      # [[room id, kind, storey], ...]

`decay` (0 to 1) runs any variant down (-1: the variant's own). Standard
library only.
"""

import random

from . import plan as P
from .megaplan import _cut, _Plate

VARIANTS = {
    "elementary": dict(level="elementary", floors=1, gym=(8, 9), east=(7, 8), rooms=(5, 7), decay=0.0),
    "middle": dict(level="middle", floors=2, gym=(10, 11), east=(8, 9), rooms=(5, 6), decay=0.0),
    "high": dict(level="high", floors=2, gym=(12, 13), east=(8, 10), rooms=(6, 7), decay=0.0),
    "college": dict(level="college", floors=3, gym=(11, 12), east=(8, 10), rooms=(6, 7), decay=0.0),
    "abandoned": dict(level="high", floors=2, gym=(12, 13), east=(8, 10), rooms=(6, 7), decay=0.8),
}
KINDS = list(VARIANTS)
LEVELS = ["elementary", "middle", "high", "college"]

D = 4                 # each band's depth, in cells
ROWS = 2 * D + 2      # the two bands and the corridor
HEIGHTS = {"elementary": [4.5], "middle": [4.0, 4.0], "high": [4.2, 4.2], "college": [4.0, 4.0, 4.0]}

# the rooms down the bands, per level: specials (each once, in order of need) then the plain room
SPECIALS = {
    "elementary": ["library", "art_room", "kinder_room", "music_room", "computer_lab", "kinder_room", "staff_room"],
    "middle": ["science_lab", "art_room", "music_room", "computer_lab", "science_lab", "staff_room"],
    "high": ["science_lab", "workshop", "band_room", "computer_lab", "science_lab", "art_room", "staff_room",
             "science_lab"],
    "college": ["seminar_room", "science_lab", "computer_lab", "student_lounge", "faculty_offices", "science_lab",
                "seminar_room", "faculty_offices"],
}
PLAIN = {"elementary": "classroom", "middle": "classroom", "high": "classroom", "college": "seminar_room"}
TEACHING = {"classroom", "kinder_room", "science_lab", "art_room", "music_room", "computer_lab", "workshop",
            "band_room", "seminar_room", "lecture_hall", "library"}
BIG = {"gym", "multipurpose_hall", "auditorium", "lecture_hall"}         # two storeys high (but the hall)
VOID_ROOMS = {"gym_void", "auditorium_void", "lecture_void"}             # the rooms over them: no floor
PUBLIC = {"school_hall", "entrance_hall"}
NO_WINDOWS = {"stairwell", "lift", "utility", "school_toilets", "locker_room", "kitchen", "storeroom",
              "school_hall"}


def _core(pl, s, f, top, lift):
    """A fire stair at columns s, s+1 (rows 0-3, its foot and head in the
    corridor), toilets east of it and, with `lift`, a lift by the corridor
    with a cleaner's cupboard behind it. Returns the toilets."""
    if top == 0:     # one storey: no stairs, a store
        stair = pl.room("storeroom", s, 0, s + 2, D)
        pl.door(stair, (s, D - 1), "s", "door")
    else:
        stair = pl.room("stairwell", s, 0, s + 2, D)
    if f < top:
        pl.door(stair, (s, D - 1), "s", "open")       # the foot of the flight up
    if f > 0:
        pl.door(stair, (s + 1, D - 1), "s", "open")   # the head of the flight from below
    at = s + 2
    if lift:
        car = pl.room("lift", at, D - 1, at + 1, D)
        cupboard = pl.room("utility", at, 0, at + 1, D - 1)
        pl.door(car, (at, D - 1), "s", "lift")
        at += 1
    toilets = pl.room("school_toilets", at, 0, at + 2, D)
    pl.door(toilets, (at, D - 1), "s", "door")
    if lift:
        pl.door(cupboard, (at - 1, 0), "e", "door")
    return toilets


def _band(pl, i0, i1, j0, j1, front, kinds, rng, out, f, skip=()):
    """Rooms along a band from i0 to i1 (not over `skip` spans), each
    through the band's depth with its door on the corridor (`front`)."""
    spans, at = [], i0
    for a, b in sorted(skip):
        if a > at:
            spans.append((at, a))
        at = max(at, b)
    if at < i1:
        spans.append((at, i1))
    row = j0 if front == "n" else j1 - 1
    for a0, a1 in spans:
        if a1 - a0 < 3:
            r = pl.room("storeroom", a0, j0, a1, j1)
            pl.door(r, (a0, row), front, "door")
            continue
        for b0, b1 in _cut(a1 - a0, (4, 5) if a1 - a0 >= 4 else (3, 3), rng):
            kind = kinds.pop(0) if kinds else "classroom"
            x0, x1 = a0 + b0, a0 + b1
            if kind == "faculty_offices":     # small offices off the corridor, two cells each
                for c0, c1 in _cut(x1 - x0, (2, 3) if x1 - x0 >= 2 else (1, 1), rng):
                    r = pl.room("faculty_office", x0 + c0, j0, x0 + c1, j1)
                    pl.door(r, (x0 + c0, row), front, "door")
                    out.append(("faculty_office", r, f))
                continue
            r = pl.room(kind, x0, j0, x1, j1)
            door = "glass" if kind in ("library", "computer_lab", "student_lounge") else "door"
            pl.door(r, (x0 + 1, row), front, door)
            if x1 - x0 >= 5 and kind not in ("staff_room",):
                pl.door(r, (x1 - 2, row), front, door)     # a second door at the back of the room
            out.append((kind, r, f))


def _school(p, rng, level, prog, tag):
    floors = prog["floors"]
    top = floors - 1
    gw = rng.randint(*prog["gym"])
    ew = rng.randint(*prog["east"])
    n_rooms = rng.randint(*prog["rooms"])
    widths = [rng.randint(4, 5) for _ in range(n_rooms)]
    big = None                         # (kind, width) of the auditorium or the lecture hall, south band
    if level in ("high", "college"):
        big = ("auditorium" if level == "high" else "lecture_hall", rng.randint(8, 9))
    need = 2 * (big[1] + 5) if big else 0          # the big room west of the entrance and the nurse
    mid = max(sum(widths), 28 if level == "elementary" else 26, need)
    mid += mid % 2
    cols = gw + mid + ew
    p.cols, p.rows = cols, ROWS
    e0 = gw + mid                      # the east block's first column
    cx = gw + mid // 2                 # the entrance's middle
    west_core, east_core = gw, e0 - 4
    sports = level != "elementary"
    core_w = 5 if floors > 1 else 4
    lockers = (gw + core_w, gw + core_w + 6) if sports else None    # locker rooms past the west core
    if big:
        big = (big[0], (gw, gw + big[1]))
    entrance = (cx - 2, cx + 1)
    office = (cx + 1, cx + 4)
    principal = (cx + 4, cx + 6)
    nurse = (cx - 4, cx - 2)
    meta = {"level": level, "classrooms": [], "gym": None, "cafeteria": None, "library": None, "big_room": None,
            "cores": [west_core, east_core], "entrance": [entrance[0], ROWS - 1], "offices": []}
    head, tail = SPECIALS[level][:1], SPECIALS[level][1:]
    rng.shuffle(tail)
    deck = head + tail                 # the specials (the first always), then plain rooms
    for f in range(floors):
        pl = _Plate(p, f)
        frng = random.Random(f"school-{tag}-{f}")
        hall = pl.room("school_hall", gw, D, e0, D + 2)
        # the gym (or the hall) at the west end; over it, its void (and a studio on a third storey)
        if f == 0:
            kind = "gym" if sports else "multipurpose_hall"
            gym = pl.room(kind, 0, 0, gw, ROWS)
            for j in (D, D + 1):
                pl.door(hall, (gw, j), "w", "door")
            pl.door(gym, (0, ROWS // 2), "w", "door")
            pl.door(gym, (gw // 2, ROWS - 1), "s", "door")
            meta["gym"] = gym.id
        elif f == 1 and sports:
            pl.room("gym_void", 0, 0, gw, ROWS)
        else:
            studio = pl.room("dance_studio" if level == "college" else "classroom", 0, 0, gw, ROWS)
            for j in (D, D + 1):
                pl.door(hall, (gw, j), "w", "glass")
            meta["classrooms"].append([studio.id, studio.kind, f])
        # the cafeteria and its kitchen at the east end; the library over them
        if f == 0:
            caf = pl.room("campus_cafe" if level == "college" else "cafeteria", e0, D, cols, ROWS)
            kit = pl.room("kitchen", e0, 0, cols, D)
            for j in (D, D + 1):
                pl.door(hall, (e0 - 1, j), "e", "open")
            pl.door(caf, (e0 + 2, D), "n", "open")           # the serving hatch
            pl.door(kit, (cols - 3, D - 1), "s", "door")
            pl.door(kit, (cols - 2, 0), "n", "door")        # deliveries
            pl.door(caf, (cols - 1, ROWS - 2), "e", "glass")
            meta["cafeteria"] = caf.id
        else:
            kind = "library" if f == 1 else "study_hall"
            lib = pl.room(kind, e0, 0, cols, ROWS)
            for j in (D, D + 1):
                pl.door(hall, (e0 - 1, j), "e", "glass")
            if f == 1:
                meta["library"] = lib.id
            meta["classrooms"].append([lib.id, kind, f])
        # the cores
        _core(pl, west_core, f, top, floors > 1)
        _core(pl, east_core, f, top, False)
        out = []
        skip_n = [(west_core, west_core + core_w), (east_core, east_core + 4)]
        if lockers and f == 0:
            for k, (a, b) in enumerate(((lockers[0], lockers[0] + 3), (lockers[0] + 3, lockers[1]))):
                r = pl.room("locker_room", a, 0, b, D)
                pl.door(r, (a + 1, D - 1), "s", "door")
                meta["offices"].append([r.id, "locker_room", f])
            skip_n.append(lockers)
        kinds = [deck.pop(0) for _ in range(min(len(deck), 3))] if deck else []
        kinds += [PLAIN[level]] * 12
        _band(pl, gw, e0, 0, D, "s", kinds, frng, out, f, skip_n)
        # the south band: the entrance and offices on the ground floor, the big room (two storeys)
        skip_s = []
        if f == 0:
            lobby = pl.room("entrance_hall", entrance[0], D + 2, entrance[1], ROWS)
            for i in (entrance[0], entrance[0] + 1, entrance[0] + 2):
                pl.door(lobby, (i, D + 2), "n", "open")
            pl.door(lobby, (entrance[0] + 1, ROWS - 1), "s", "glass")
            pl.door(lobby, (entrance[0] + 2, ROWS - 1), "s", "glass")
            front = pl.room("front_office", office[0], D + 2, office[1], ROWS)
            pl.door(front, (office[0], ROWS - 2), "w", "glass")
            pl.door(front, (office[0] + 1, D + 2), "n", "door")
            head = pl.room("principal_office", principal[0], D + 2, principal[1], ROWS)
            pl.door(head, (principal[0], ROWS - 2), "w", "door")
            sick = pl.room("nurse", nurse[0], D + 2, nurse[1], ROWS)
            pl.door(sick, (nurse[1] - 1, ROWS - 2), "e", "door")
            pl.door(sick, (nurse[0], D + 2), "n", "door")
            meta["offices"] += [[front.id, "front_office", f], [head.id, "principal_office", f],
                                [sick.id, "nurse", f]]
            skip_s += [nurse, entrance, office, principal]
        if big and f <= 1:
            kind, (a, b) = big
            if f == 0:
                r = pl.room(kind, a, D + 2, b, ROWS)
                pl.door(r, (a + 1, D + 2), "n", "door")
                pl.door(r, (b - 2, D + 2), "n", "door")
                pl.door(r, (b - 1, ROWS - 1), "s", "door")      # a fire exit
                meta["big_room"] = r.id
            else:
                pl.room("auditorium_void" if kind == "auditorium" else "lecture_void", a, D + 2, b, ROWS)
            skip_s.append((a, b))
        kinds = [deck.pop(0) for _ in range(min(len(deck), 3))] if deck else []
        kinds += [PLAIN[level]] * 12
        _band(pl, gw, e0, D + 2, ROWS, "n", kinds, frng, out, f, skip_s)
        meta["classrooms"] += [[r.id, kind, g] for kind, r, g in out if kind != "faculty_office"]
        meta["offices"] += [[r.id, kind, g] for kind, r, g in out if kind == "faculty_office"]
    # the stairs, a stack of switchbacks at each core, and the lift shaft
    for f in range(floors - 1):
        for s in (west_core, east_core):
            cells = [(i, j) for j in range(D) for i in range(s, s + 2)]
            p.links.append(P.Link("switchback", f, cells, cells, [(s, D)], [(s + 1, D)], "s", "s"))
        p.voids[f + 1].add((west_core + 2, D - 1))
    # the rooms over the big ones have no floor
    for r in p.rooms:
        if r.kind in VOID_ROOMS:
            p.voids[r.floor] |= set(r.cells)
    return meta


def _windows(p):
    rng = random.Random(f"{p.name}-windows")
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in p.doors}
    out = []
    for f in range(len(p.floors)):
        for c, s in p.outer_edges():
            r = p.room_at(f, c)
            if (f, c, s) in doors or r is None or r.kind in NO_WINDOWS:
                continue
            if r.kind in ("gym", "auditorium", "lecture_hall"):      # high windows only, in the void above
                continue
            chance = 0.9 if r.kind in TEACHING or r.kind in VOID_ROOMS else 0.6
            if rng.random() < chance:
                out.append((f, c, s))
    return out


def generate(variant="high", seed=0, decay=-1.0):
    """A plan of a school (see the module docstring), the same for the same seed."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown school {variant!r}: use one of {KINDS}")
    prog = VARIANTS[variant]
    decay = prog["decay"] if decay is None or decay < 0 else min(1.0, float(decay))
    level = prog["level"]
    rng = random.Random(f"school-{variant}-{seed}")
    p = P.Plan(1, 1, list(HEIGHTS[level]), f"school_{variant}", base=0)
    meta = _school(p, rng, level, prog, f"{variant}-{seed}")
    first = [d for d in p.doors if d["rooms"][1] is None and p.rooms[d["rooms"][0]].kind == "entrance_hall"]
    p.doors = first + [d for d in p.doors if d not in first]   # the main way in first
    p.windows = _windows(p)
    p.meta = dict(meta, variant=variant, decay=round(decay, 3), seed=seed)
    return p
