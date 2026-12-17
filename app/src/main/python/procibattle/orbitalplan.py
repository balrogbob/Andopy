"""Plans of orbitals you can walk through and land in: space stations,
outposts, depots and habitats, each deck laid out as a procibattle.plan.Plan
(so kits/walkable.py builds the rooms, nav walks them and cutaway() opens
them up deck by deck).

The footprint is an octagon of 2 m cells (cols x rows with `chamfer` cells
cut off each corner), y = 0 the lowest deck. The front (+z, side "s") holds
the hangar: as wide as the octagon's front face and open to space across
it (doors of kind "open" along the whole edge), with the deck above it
a gallery round a void, so the bay stands two decks tall and a ship can
fly in through the mouth and set down on the hangar floor. Docking
airlocks open off the east and west faces.

Each deck is bands of rooms from the front to the back: (rows, [(kind,
cols)...]) with "*" sharing out the columns left (and a band's "*" rows
taking the rows left), "cabins:<kind>" a corridor down the middle with
cabins either side, "hangar" and "hangar_gallery" the bay. Cells of the
octagon left over (round its cut corners) become small "maintenance"
rooms, so the hull has no holes.

    p = orbitalplan.generate("station", seed=2)
    print(p.ascii(0))
    p.meta["hangar"]          # the bay: [i0, j0, i1, j1] in cells, its decks
    p.meta["docks"]           # the airlocks' outer doors

Standard library only.
"""

import random

from . import plan as P
from . import shipplan as SP

C = P.C

# room kinds that are ways through (doors open off them first)
HUBS = ["concourse", "corridor", "stairwell", "hangar", "hangar_gallery"]
# no windows in these (machinery, the bay, the closets round the corners)
BLIND = {"hangar", "hangar_gallery", "cargo_bay", "reactor", "store", "maintenance", "airlock", "stairwell",
         "corridor", "engineering", "life_support", "armory"}

PROGRAMS = {
    "outpost": dict(
        cols=9, rows=11, chamfer=2, era="space",
        decks=[(3.4, [(6, [("store", "*"), ("hangar", 5), ("store", "*")]),
                      (1, [("airlock", 1), ("corridor", "*"), ("airlock", 1)]),
                      ("*", [("engineering", "*"), ("stairwell", 2), ("life_support", "*")])]),
               (3.0, [(6, [("crew_cabin", "*"), ("hangar_gallery", 5), ("crew_cabin", "*")]),
                      (1, [("corridor", "*")]),
                      ("*", [("bridge", "*"), ("stairwell", 2), ("mess", "*")])])]),
    "station": dict(
        cols=17, rows=21, chamfer=4, era="space",
        decks=[(3.6, [(12, [("cargo_bay", "*"), ("hangar", 9), ("store", "*")]),
                      (1, [("corridor", "*")]),
                      (3, [("engineering", "*"), ("stairwell", 2), ("armory", "*")]),
                      ("*", [("life_support", "*"), ("reactor", 5), ("store", "*")])]),
               (3.0, [(12, [("lounge", "*"), ("hangar_gallery", 9), ("observation", "*")]),
                      (1, [("airlock", 1), ("concourse", "*"), ("airlock", 1)]),
                      (3, [("market", "*"), ("stairwell", 2), ("mess", "*")]),
                      ("*", [("medbay", "*"), ("galley", 3), ("lab", "*")])]),
               (2.8, [(12, [("officer_cabin", "*"), ("hangar_gallery", 9), ("crew_cabin", "*")]),
                      (1, [("corridor", "*")]),
                      (3, [("cic", "*"), ("stairwell", 2), ("store", "*")]),
                      ("*", [("cabins:crew_cabin", "*"), ("bridge", 5), ("cabins:crew_cabin", "*")])])]),
    "depot": dict(
        cols=19, rows=18, chamfer=4, era="space",
        decks=[(3.6, [(11, [("cargo_bay", "*"), ("hangar", 11), ("cargo_bay", "*")]),
                      (1, [("airlock", 1), ("corridor", "*"), ("airlock", 1)]),
                      (2, [("store", "*"), ("stairwell", 2), ("store", "*")]),
                      ("*", [("engineering", "*"), ("reactor", 5), ("fuel_store", "*")])]),
               (3.0, [(11, [("store", "*"), ("hangar_gallery", 11), ("store", "*")]),
                      (1, [("corridor", "*")]),
                      (2, [("crew_cabin", "*"), ("stairwell", 2), ("mess", "*")]),
                      ("*", [("bridge", "*"), ("cabins:crew_cabin", 5), ("medbay", "*")])])]),
    "habitat": dict(
        cols=13, rows=17, chamfer=3, era="space",
        decks=[(3.4, [(6, [("store", "*"), ("hangar", 7), ("store", "*")]),
                      (1, [("airlock", 1), ("concourse", "*"), ("airlock", 1)]),
                      (3, [("market", "*"), ("stairwell", 2), ("mess", "*")]),
                      ("*", [("hydroponics", "*"), ("reactor", 3), ("hydroponics", "*")])]),
               (3.0, [(6, [("lounge", "*"), ("hangar_gallery", 7), ("observation", "*")]),
                      (1, [("concourse", "*")]),
                      (3, [("medbay", "*"), ("stairwell", 2), ("lab", "*")]),
                      ("*", [("cabins:crew_cabin", "*"), ("park", 3), ("cabins:crew_cabin", "*")])]),
               (2.8, [(6, [("officer_cabin", "*"), ("cabins:crew_cabin", 7), ("officer_cabin", "*")]),
                      (1, [("corridor", "*")]),
                      (3, [("bridge", "*"), ("stairwell", 2), ("life_support", "*")]),
                      ("*", [("cabins:crew_cabin", "*"), ("hydroponics", 3), ("cabins:crew_cabin", "*")])])]),
}
PROGRAMS["derelict"] = PROGRAMS["station"]
ORBITAL_KINDS = ["outpost", "station", "depot", "habitat", "derelict"]


def footprint(prog):
    """The octagon's cells: (i, j) with the corners cut."""
    cols, rows, c = prog["cols"], prog["rows"], prog["chamfer"]
    return {(i, j) for i in range(cols) for j in range(rows)
            if min(i, cols - 1 - i) + min(j, rows - 1 - j) >= c}


def outline(prog, out=0.0):
    """The octagon round the footprint in world (x, z), `out` metres outside
    the cells' edges, in order round it from the east end of the front face
    (clockwise seen from above with +x to the right and +z down)."""
    X, Z = prog["cols"] * C / 2 + out, prog["rows"] * C / 2 + out
    d = prog["chamfer"] * C
    return [(X - d, Z), (X, Z - d), (X, -Z + d), (X - d, -Z), (-X + d, -Z), (-X, -Z + d), (-X, Z - d), (-X + d, Z)]


def _shares(total, specs):
    """Columns for each spec: the fixed ones as given, the "*" ones sharing
    what is left (the first ones taking any odd column)."""
    fixed = sum(n for _, n in specs if n != "*")
    stars = sum(1 for _, n in specs if n == "*")
    left = max(total - fixed, 0)
    out, k = [], 0
    for kind, n in specs:
        if n == "*":
            n = left // stars + (1 if k < left % stars else 0)
            k += 1
        out.append((kind, n))
    return out


def _layout(p, b, f, bands, mask):
    """Rooms of deck f from its bands, front to back; the hangar's rooms."""
    fixed = sum(n for n, _ in bands if n != "*")
    j1 = p.rows
    bay = []
    for n, specs in bands:
        n = p.rows - fixed if n == "*" else n
        j0 = max(j1 - n, 0)
        i = 0
        for kind, w in _shares(p.cols, specs):
            if w <= 0:
                continue
            rect = (i, j0, i + w, j1)
            i += w
            if kind in ("hangar", "hangar_gallery"):
                bay.append(b.room(f, kind, rect))    # the octagon's front face: whole
                continue
            cells = {(x, y) for x in range(rect[0], rect[2]) for y in range(j0, j1)} & mask
            r = SP.best_rect(cells, j0, j1) if cells else None
            if r is None:
                continue
            if kind.startswith("cabins:"):
                b.cabins(f, kind.split(":", 1)[1], r)
            else:
                b.room(f, kind, r)
        j1 = j0
    # the leftovers round the cut corners: closets
    taken = {c for r in p.rooms_on(f) for c in r.cells}
    b.open_deck(f, mask - taken, "maintenance")
    return bay


def _doors(p, f, rng):
    """Doors on deck f: a tree through each group of touching rooms, out from
    the hubs (concourse, corridors, the bay)."""
    for group in SP._components(p, f):
        ids = {r.id for r in group}
        group.sort(key=lambda r: (HUBS.index(r.kind) if r.kind in HUBS else len(HUBS), r.id))
        joined, todo = {group[0].id}, [group[0]]
        while todo:
            a = todo.pop(0)
            for b in group:
                if b.id in joined:
                    continue
                edges = P._door_cells(p, f, a, b)
                if not edges:
                    continue
                c, side = edges[min(len(edges) - 1, rng.randrange(min(2, len(edges))))]
                d = {"floor": f, "cell": c, "side": side, "rooms": (a.id, b.id)}
                if {a.kind, b.kind} <= {"hangar", "corridor", "concourse"} or \
                        "maintenance" not in (a.kind, b.kind) and a.kind in HUBS[:2] and b.kind in ("market", "park"):
                    d["kind"] = "open"
                p.doors.append(d)
                joined.add(b.id)
                todo.append(b)
        if joined != ids:
            return False
    return True


def _windows(p, rng):
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in p.doors}
    for f in range(len(p.floors)):
        for r in p.rooms_on(f):
            if r.kind in BLIND:
                continue
            for c in r.cells:
                for side in P.SIDES:
                    n = p.neighbour(c, side)
                    if (f, c, side) in doors or (p.inside(n) and p.room_at(f, n) is not None):
                        continue
                    if rng.random() < (0.85 if r.kind in ("observation", "lounge", "park") else 0.5):
                        p.windows.append((f, c, side))


def generate(kind="station", seed=0, tries=40):
    """The plan of an orbital (ORBITAL_KINDS); the same for the same seed.
    p.meta holds the hangar, the docks, the program's footprint (for the
    hull) and the era."""
    prog = PROGRAMS[kind]
    name = "orbital_" + kind
    for attempt in range(tries):
        rng = random.Random(f"{name}-{seed}-{attempt}")
        p = _try(prog, rng, name)
        if p is not None:
            return p
    raise ValueError(f"no plan for {name!r} (seed {seed}) after {tries} tries")


def _try(prog, rng, name):
    heights = [h for h, _ in prog["decks"]]
    p = P.Plan(prog["cols"], prog["rows"], heights, name)
    b = SP._Builder(p, rng)
    mask = footprint(prog)
    bays = []
    for f, (_, bands) in enumerate(prog["decks"]):
        bays.append(_layout(p, b, f, bands, mask))
    # the bay: open to space along the front face on every deck it spans; the
    # gallery's floor a void but for its back row
    hangar = next(r for r in bays[0] if r.kind == "hangar")
    tall = [0]
    for f in range(1, len(bays)):
        for r in bays[f]:
            if r.kind == "hangar_gallery":
                i0, j0, i1, j1 = r.rect
                p.voids[f] |= {(i, j) for i in range(i0, i1) for j in range(j0 + 1, j1)}
                tall.append(f)
    for f in tall:
        r = hangar if f == 0 else next(x for x in bays[f] if x.kind == "hangar_gallery")
        for i in range(r.rect[0], r.rect[2]):
            p.doors.append({"floor": f, "cell": (i, p.rows - 1), "side": "s", "rooms": (r.id, None), "kind": "open"})
    # docking airlocks: an outer hatch on whichever side face each reaches
    docks = []
    for f in range(len(p.floors)):
        for r in p.rooms_on(f):
            if r.kind != "airlock":
                continue
            for side, i in (("w", 0), ("e", p.cols - 1)):
                cells = [c for c in r.cells if c[0] == i]
                if cells:
                    c = cells[len(cells) // 2]
                    p.doors.append({"floor": f, "cell": c, "side": side, "rooms": (r.id, None)})
                    docks.append({"floor": f, "cell": list(c), "side": side})
    if not SP._join(p, rng, "straight", 0):
        return None
    for f in range(len(p.floors)):
        if not _doors(p, f, rng):
            return None
    if not p.all_reachable():
        return None
    _windows(p, rng)
    p.meta = dict(kind=name[len("orbital_"):], era=prog["era"], cols=prog["cols"], rows=prog["rows"],
                  chamfer=prog["chamfer"], hangar={"rect": list(hangar.rect), "decks": tall}, docks=docks)
    return p
