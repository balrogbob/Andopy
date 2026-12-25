"""Plans of undersea bases you can walk through: modules of rooms on a grid,
joined by glass tunnels, each storey laid out as a procibattle.plan.Plan (so
kits/walkable.py builds the rooms, nav walks them and cutaway() opens them up).

A module fills a slot SLOT cells across (10 m) or stands in the middle of it;
slots are PITCH cells apart and the gap is bridged by tunnels one cell wide,
always along the middle row or column. The hub is in the middle with a stair
up to the command deck; the others grow out from it, ends (airlocks, docks,
observation rooms) last, so they sit on the rim with their outer hatch or
their windows to the sea:

    p = seabaseplan.generate("research", seed=2)
    print(p.ascii(0))
    p.meta["modules"]     # [{"module", "slot", "rect", "floors"}...]
    p.meta["hatches"]     # the ways out: airlocks and docks, with their side

Standard library only.
"""

import random

from . import plan as P

C = P.C
SLOT = 5
GAP = 2
PITCH = SLOT + GAP
HEIGHTS = [3.0, 3.0]

# rooms of each module in its own cells: (kind, i0, j0, i1, j1); ends have one way in
MODULES = {
    "hub": [("concourse", 0, 0, 5, 5)],
    "quarters": [("corridor", 0, 2, 5, 3), ("crew_cabin", 0, 0, 2, 2), ("crew_cabin", 2, 0, 5, 2),
                 ("crew_cabin", 0, 3, 3, 5), ("officer_cabin", 3, 3, 5, 5)],
    "mess": [("mess", 0, 0, 5, 3), ("galley", 0, 3, 5, 5)],
    "laboratory": [("lab", 0, 0, 5, 3), ("medbay", 0, 3, 5, 5)],
    "farm": [("hydroponics", 0, 0, 5, 5)],
    "garden": [("park", 0, 0, 5, 5)],
    "plant": [("reactor", 0, 0, 5, 3), ("engineering", 0, 3, 5, 5)],
    "stores": [("store", 0, 0, 5, 3), ("life_support", 0, 3, 5, 5)],
    "workshop": [("cargo_bay", 0, 0, 5, 3), ("engineering", 0, 3, 5, 5)],
    "pool": [("pool_room", 0, 0, 5, 5)],
    "airlock": [("airlock", 1, 1, 4, 4)],
    "dock": [("airlock", 1, 1, 4, 4)],
    "observation": [("observation", 1, 1, 4, 4)],
}
ENDS = ("airlock", "dock", "observation")
GLASS = ("park", "hydroponics", "observation")        # rooms under a glass roof
BLIND = {"airlock", "reactor", "store", "corridor", "engineering", "cargo_bay", "life_support"}

PROGRAMS = {
    "outpost": ["quarters", "plant", "airlock", "observation"],
    "research": ["laboratory", "pool", "quarters", "mess", "farm", "plant", "airlock", "dock", "observation"],
    "mine": ["workshop", "plant", "stores", "quarters", "mess", "airlock", "dock"],
    "colony": ["garden", "mess", "quarters", "quarters", "farm", "laboratory", "stores", "plant", "pool", "airlock",
               "dock", "observation", "observation"],
}
PROGRAMS["derelict"] = PROGRAMS["research"]
SEABASE_KINDS = list(PROGRAMS)


def _grow(kinds, rng):
    """Slots for the modules, each next to one already there: {slot: module}, [(slot, slot)...]."""
    placed, links = {(0, 0): "hub"}, []
    axis = {}                           # quarters have ways in at the two ends of their corridor only
    for kind in sorted(kinds, key=lambda k: k in ENDS):
        spots = []
        for c, k in placed.items():
            if k in ENDS:
                continue
            for side, (dx, dz) in P.SIDES.items():
                n = (c[0] + dx, c[1] + dz)
                if n in placed or k == "quarters" and axis[c] != (dx != 0):
                    continue
                if kind in ("airlock", "dock") and (n[0] + dx, n[1] + dz) in placed:
                    continue            # its hatch must give onto the sea
                spots.append((abs(n[0]) + abs(n[1]) + rng.random() * 1.4, n, c, dx != 0, side))
        if not spots:
            return None
        _, n, c, along, _ = min(spots)
        placed[n] = kind
        if kind == "quarters":
            axis[n] = along
        links.append((c, n))
    return placed, links, axis


def _rects(kind, turned):
    """A module's rooms; turned: along z instead of x."""
    return [(k, a[1], a[0], a[3], a[2]) if turned else (k, *a) for k, *a in MODULES[kind]]


def generate(kind="research", seed=0, tries=40):
    """The plan of a base (SEABASE_KINDS); the same for the same seed."""
    if kind not in PROGRAMS:
        raise KeyError(f"no undersea base {kind!r} (one of: {', '.join(PROGRAMS)})")
    for attempt in range(tries):
        rng = random.Random(f"seabase-{kind}-{seed}-{attempt}")
        p = _try(kind, rng)
        if p is not None:
            return p
    raise ValueError(f"no plan for a {kind!r} base (seed {seed}) after {tries} tries")


def _try(kind, rng):
    grown = _grow(PROGRAMS[kind], rng)
    if grown is None:
        return None
    placed, links, axis = grown
    lo = (min(c[0] for c in placed), min(c[1] for c in placed))
    hi = (max(c[0] for c in placed), max(c[1] for c in placed))
    p = P.Plan((hi[0] - lo[0] + 1) * PITCH - GAP, (hi[1] - lo[1] + 1) * PITCH - GAP, HEIGHTS, f"seabase_{kind}")

    def room(f, k, rect):
        p.rooms.append(P.Room(len(p.rooms), f, k, rect))
        return p.rooms[-1]

    modules, at = [], {}
    for c, k in placed.items():
        ox, oz = (c[0] - lo[0]) * PITCH, (c[1] - lo[1]) * PITCH
        own = [room(0, r, (ox + a, oz + b, ox + a1, oz + b1)) for r, a, b, a1, b1 in _rects(k, not axis.get(c, True))]
        rect = [min(r.rect[0] for r in own), min(r.rect[1] for r in own), max(r.rect[2] for r in own),
                max(r.rect[3] for r in own)]
        at[c] = (own, rect)
        modules.append({"module": k, "slot": list(c), "rect": rect, "floors": 1, "rooms": [r.id for r in own]})
        for a, b in zip(own, own[1:]) if k != "quarters" else [(own[0], r) for r in own[1:]]:
            edges = P._door_cells(p, 0, a, b)
            cell, side = edges[rng.randrange(len(edges))]
            p.doors.append({"floor": 0, "cell": cell, "side": side, "rooms": (a.id, b.id)})
    # the hub's stair and the command deck over it
    hub = modules[0]
    i0, j0, _, _ = hub["rect"]
    top = room(1, "bridge", tuple(hub["rect"]))
    hub["floors"] = 2
    hub["rooms"].append(top.id)
    p.links.append(P.straight_link(0, (i0 + 1, j0 + 3), "n"))
    # tunnels along the middle row or column of the two slots
    for a, b in links:
        if a > b:
            a, b = b, a
        ra, rb = at[a][1], at[b][1]
        if a[0] != b[0]:
            j = (a[1] - lo[1]) * PITCH + SLOT // 2
            rect, side = (ra[2], j, rb[0], j + 1), "e"
            ends = ((ra[2] - 1, j), (rb[0] - 1, j))
        else:
            i = (a[0] - lo[0]) * PITCH + SLOT // 2
            rect, side = (i, ra[3], i + 1, rb[1]), "s"
            ends = ((i, ra[3] - 1), (i, rb[1] - 1))
        t = room(0, "tunnel", rect)
        p.doors.append({"floor": 0, "cell": ends[0], "side": side, "rooms": (p.room_at(0, ends[0]).id, t.id)})
        p.doors.append({"floor": 0, "cell": ends[1], "side": side,
                        "rooms": (t.id, p.room_at(0, p.neighbour(ends[1], side)).id)})
    # hatches onto the sea, straight across from the tunnel
    hatches = []
    for a, b in links:
        k = placed[b]
        if k not in ("airlock", "dock"):
            continue
        side = next(s for s, d in P.SIDES.items() if d == (b[0] - a[0], b[1] - a[1]))
        r = at[b][1]
        mid = ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
        cell = {"e": (r[2] - 1, mid[1]), "w": (r[0], mid[1]), "s": (mid[0], r[3] - 1), "n": (mid[0], r[1])}[side]
        d = {"floor": 0, "cell": cell, "side": side, "rooms": (at[b][0][0].id, None)}
        hatches.append({"kind": k, "cell": list(cell), "side": side})
        p.doors.insert(0, d) if k == "airlock" else p.doors.append(d)
    if not p.all_reachable():
        return None
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in p.doors}
    doors |= {(d["floor"], p.neighbour(tuple(d["cell"]), d["side"]), P.OPPOSITE[d["side"]]) for d in p.doors}
    for r in p.rooms:
        if r.kind in BLIND or r.kind == "tunnel":
            continue
        chance = {"observation": 1.0, "bridge": 1.0, "park": 0.8, "concourse": 0.6}.get(r.kind, 0.45)
        for c in r.cells:
            for side in P.SIDES:
                if p.room_at(r.floor, p.neighbour(c, side)) is None and (r.floor, c, side) not in doors and \
                        rng.random() < chance:
                    p.windows.append((r.floor, c, side))
    p.meta = {"kind": kind, "modules": modules, "hatches": hatches}
    return p
