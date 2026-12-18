"""Plans of ships and spaceships you can walk through: the hull's shape, and
each deck laid out inside it as a procibattle.plan.Plan (so kits/walkable.py
builds the rooms, nav walks them and cutaway() opens them up deck by deck).

The ship lies along z with its bow toward +z (like the cars), its beam
along x, on the plan's 2 m cells. The hull is a function, half_width(z, y),
the same one the kit skins (kits/ship.py): each deck gets the cells whose
walls (and a wall's thickness) fit inside the hull at that deck's height,
so decks low in a hull or near the bow are narrower. Rooms are rectangles
of those cells; the cells left over stay empty (the builder walls a room in
wherever its neighbour is empty: see the "hull" style flag).

Sea ships: y = 0 is the main (weather) deck. The decks below it are the
plan's basements (b1_, b2_...); the main deck is an open deck (rooms of
kind "deck" over every cell, the hull's bulwark round it) with covered rooms
on it (castles, a deckhouse); each storey above holds the covered rooms of
the superstructure and, over the covered rooms below that it does not
cover, more open deck (a castle deck, the roof of a wheelhouse) with rails.
The water line is at meta["waterline"] (negative: below the deck).

Spaceships: y = 0 is the lowest deck; every deck is inside the hull, the
landing gear reaches down to meta["ground"].

    p = shipplan.generate("galleon", seed=2)
    print(p.ascii(p.base))           # the main deck
    p.meta["hull"]                   # the hull's dimensions (for half_width)
    shipplan.half_width(p.meta["hull"], 0.0, -1.0)

Standard library only.
"""

import random

from . import plan as P

C = P.C
T = 0.3          # a wall's thickness (interiors.THICK)
MARGIN = 0.06    # air between a wall's outer face and the hull

# ---------------------------------------------------------------------------- hulls
# Sea hull: length, beam, keel depth below the main deck (D), draft (the
# water line below the deck), bow and stern lengths (fractions of the
# length) and how blunt they are, the transom's width (fraction of the beam;
# 0 a pointed stern), section fullness (a superellipse's power: 2 a round
# bilge, 5 nearly a box), how far the keel
# rises toward the ends, the bulwark's height and the sheer (how much it
# rises at the bow).
#
# Space hull: length, beam, the decks' height, the nose (fraction of the
# length) and how blunt it is, the stern taper, chamfers top and bottom.

SEA = {
    "cog": dict(L=22.0, B=8.8, D=3.4, draft=1.9, bow=0.3, bow_p=1.8, stern=0.28, stern_p=1.8, transom=0.5,
                full=2.4, keel_rise=0.45, bulwark=1.1, sheer=1.6, sheer_aft=1.2, flare=0.06),
    "galleon": dict(L=38.0, B=11.6, D=5.6, draft=3.3, bow=0.28, bow_p=1.6, stern=0.2, stern_p=2.2, transom=0.62,
                    full=2.6, keel_rise=0.4, bulwark=1.2, sheer=1.8, sheer_aft=1.4, flare=-0.05),
    "trawler": dict(L=26.0, B=8.8, D=4.0, draft=2.6, bow=0.34, bow_p=1.5, stern=0.14, stern_p=2.5, transom=0.78,
                    full=2.5, keel_rise=0.35, bulwark=1.1, sheer=1.4, sheer_aft=0.0, flare=0.08),
    "freighter": dict(L=64.0, B=14.8, D=7.2, draft=5.0, bow=0.2, bow_p=1.4, stern=0.12, stern_p=2.6, transom=0.8,
                      full=5.0, keel_rise=0.25, bulwark=1.2, sheer=1.6, sheer_aft=0.0, flare=0.05),
    "yacht": dict(L=32.0, B=10.9, D=3.4, draft=2.0, bow=0.36, bow_p=1.3, stern=0.08, stern_p=3.0, transom=0.86,
                  full=2.2, keel_rise=0.3, bulwark=1.0, sheer=0.8, sheer_aft=0.0, flare=0.1),
    "patrol": dict(L=42.0, B=10.9, D=4.2, draft=2.8, bow=0.34, bow_p=1.3, stern=0.1, stern_p=3.0, transom=0.84,
                   full=2.3, keel_rise=0.3, bulwark=1.0, sheer=1.2, sheer_aft=0.0, flare=0.12),
}
SPACE = {
    "shuttle": dict(L=19.0, B=7.0, nose=0.3, nose_p=1.6, tail=0.1, tail_w=0.82, chamfer=1.0, gear=1.5),
    "freighter": dict(L=47.0, B=14.9, nose=0.16, nose_p=1.8, tail=0.06, tail_w=0.92, chamfer=1.6, gear=2.2),
    "corvette": dict(L=56.0, B=11.0, nose=0.24, nose_p=1.3, tail=0.08, tail_w=0.8, chamfer=1.4, gear=2.0),
    "explorer": dict(L=43.0, B=11.0, nose=0.22, nose_p=2.0, tail=0.1, tail_w=0.86, chamfer=2.0, gear=2.6),
    "superfreighter": dict(L=84.0, B=19.0, nose=0.14, nose_p=1.8, tail=0.05, tail_w=0.95, chamfer=2.0, gear=3.0),
}
SPACE["derelict"] = SPACE["freighter"]


def _ends(h, z):
    """(u_bow, u_stern) of a z: 0 in the parallel middle, 1 at the very end."""
    t = (z + h["L"] / 2) / h["L"]
    ub = (t - (1 - h["bow"])) / h["bow"] if t > 1 - h["bow"] else 0.0
    us = (h["stern"] - t) / h["stern"] if t < h["stern"] else 0.0
    return min(max(ub, 0.0), 1.0), min(max(us, 0.0), 1.0), t


def plan_factor(h, z):
    """The hull's width at z as a fraction of its beam (sea hulls), at the deck."""
    if abs(z) > h["L"] / 2 + 1e-9:
        return 0.0
    ub, us, _ = _ends(h, z)
    f = (1 - ub ** h["bow_p"]) ** 0.5
    if us > 0:
        f = min(f, h["transom"] + (1 - h["transom"]) * (1 - us ** h["stern_p"]) ** 0.5)
    return max(f, 0.0)


def keel(h, z):
    """The keel's height at z (negative): it rises toward the bow and stern."""
    ub, us, _ = _ends(h, z)
    return -h["D"] * (1 - h["keel_rise"] * ub ** 2 - 0.5 * h["keel_rise"] * us ** 2)


def sheer(h, z):
    """The bulwark's top at z."""
    ub, us, _ = _ends(h, z)
    return h["bulwark"] + h["sheer"] * ub ** 2 + h.get("sheer_aft", 0.0) * us ** 2


def half_width(h, z, y):
    """The hull's half-width (outside) at (z, y), 0 outside it."""
    if h.get("space"):
        return _space_half(h, z, y)
    k = keel(h, z)
    if y < k:
        return 0.0
    w = h["B"] / 2 * plan_factor(h, z)
    if y <= 0:
        s = (y - k) / max(-k, 1e-6)
        q = h["full"]
        return w * max(1 - (1 - s) ** q, 0.0) ** (1 / q)
    return w * (1 + h["flare"] * y / max(h["bulwark"], 1.0))


# ---- space hulls

def space_frame(h, z):
    """(half-width, bottom, top) of a spaceship's section at z."""
    L = h["L"]
    t = (z + L / 2) / L
    if t < 0 or t > 1:
        return 0.0, 0.0, 0.0
    w = h["B"] / 2
    yb, yt = h["bottom"], h["top"]
    mid = (yb + yt) / 2
    if t > 1 - h["nose"]:
        u = (t - (1 - h["nose"])) / h["nose"]
        f = max((1 - u ** h["nose_p"]), 0.0) ** 0.5
        w *= f
        g = max(1 - u ** (h["nose_p"] * 1.4), 0.0) ** 0.5
        yb, yt = mid - (mid - yb) * (0.35 + 0.65 * g), yt - (yt - mid) * (1 - g) * 0.55
        if f <= 0:
            return 0.0, mid, mid
    elif t < h["tail"]:
        u = (h["tail"] - t) / h["tail"]
        f = 1 - (1 - h["tail_w"]) * u
        w *= f
        yb, yt = mid - (mid - yb) * f, mid + (yt - mid) * f
    return w, yb, yt


def _space_half(h, z, y):
    w, yb, yt = space_frame(h, z)
    if w <= 0 or y < yb or y > yt:
        return 0.0
    c = min(h["chamfer"], (yt - yb) / 2 - 0.01, w * 0.9)
    cut = max(0.0, c - (y - yb), c - (yt - y))
    return max(w - cut, 0.0)


# ---------------------------------------------------------------------------- programs
# Each ship: its plan's cells (cols x rows), the decks below the main deck
# (deepest first) or, in space, every deck from the lowest; each deck is
# (height, [compartments from stern to bow]). A compartment is (kind, rows)
# with one "*" taking the rows left; a kind "cabins:<cabin kind>" is a
# corridor down the middle with cabins either side. The main deck and up
# are given as covered blocks: (storey above the main deck, kind or
# [(kind, area)...] split, (i0, j0, i1, j1) in cells, j from the stern; a
# negative j counts from the bow).

PROGRAMS = {
    "cog": dict(
        sea=True, cols=5, rows=11, link="ladder", era="medieval", entry="w",
        below=[(2.3, [("hold", "*")])],
        deck_h=2.4, up_h=2.3,
        blocks=[(0, "cabin", (1, 0, 4, 3)), (0, "fore_cabin", (1, -4, 4, -2))],
        masts=[0.52], gear=["capstan"]),
    "galleon": dict(
        sea=True, cols=7, rows=19, link="ladder", era="medieval", entry="w",
        below=[(2.2, [("magazine", 2), ("hold", "*"), ("cable_tier", 2)]),
               (2.3, [("gunroom", 3), ("gun_deck", "*"), ("galley", 3)])],
        deck_h=2.5, up_h=2.3,
        blocks=[(0, [("great_cabin", 3), ("chart_room", 1)], (1, 0, 6, 4)), (0, "fore_cabin", (2, -4, 5, -1)),
                (1, "officer_cabin", (1, 0, 6, 2))],
        masts=[0.2, 0.47, 0.72], gear=["capstan", "wheel"]),
    "trawler": dict(
        sea=True, cols=5, rows=13, link="straight", era="modern", entry="w",
        below=[(2.5, [("engine_room", 3), ("stairwell", 2), ("fish_hold", "*"), ("store", 2)])],
        deck_h=2.5, up_h=2.5,
        blocks=[(0, [("mess", 3), ("galley", 2), ("stairwell", 1)], (1, 3, 4, 8)),
                (1, "wheelhouse", (1, 5, 4, 8))],
        masts=[0.62], gear=["winch", "gantry", "nets"]),
    "freighter": dict(
        sea=True, cols=7, rows=32, link="straight", era="modern", entry="w",
        below=[(3.0, [("engine_room", 5), ("stairwell", 2), ("hold", 8), ("hold", 8), ("hold", "*"),
                      ("store", 2)]),
               (3.0, [("workshop", 3), ("engine_control", 2), ("stairwell", 2), ("hold", 8), ("hold", 8),
                      ("hold", "*"), ("bosun_store", 2)])],
        deck_h=2.8, up_h=2.8,
        blocks=[(0, [("mess", 4), ("galley", 2), ("laundry", 1), ("stairwell", 2), ("gym", 2), ("store", 1)],
                 (1, 1, 6, 6)),
                (1, "cabins:crew_cabin", (1, 1, 6, 6)),
                (2, "cabins:officer_cabin", (1, 1, 6, 6)),
                (3, [("bridge", 4), ("stairwell", 1)], (1, 2, 6, 6))],
        masts=[0.82], gear=["containers", "cranes"]),
    "yacht": dict(
        sea=True, cols=5, rows=16, link="straight", era="modern", entry="w",
        below=[(2.5, [("engine_room", 3), ("crew_cabin", 2), ("stairwell", 2), ("cabins:guest_cabin", 4),
                      ("master_cabin", "*"), ("store", 2)])],
        deck_h=2.7, up_h=2.6,
        blocks=[(0, [("saloon", 3), ("dining", 2), ("galley", 2), ("stairwell", 1)], (1, 3, 4, 11)),
                (1, [("sky_lounge", 2), ("bridge", 2), ("stairwell", 1)], (1, 6, 4, 11))],
        masts=[], gear=["tender", "loungers"]),
    "patrol": dict(
        sea=True, cols=5, rows=21, link="straight", era="modern", entry="w",
        below=[(2.5, [("engine_room", 5), ("stairwell", 2), ("mess", 3), ("cabins:berth", 5), ("armory", 2),
                      ("store", "*")])],
        deck_h=2.6, up_h=2.6,
        blocks=[(0, [("operations", 3), ("wardroom", 2), ("galley", 2), ("stairwell", 1)], (1, 5, 4, 13)),
                (1, [("bridge", 3), ("radio_room", 1), ("stairwell", 1)], (1, 8, 4, 13))],
        masts=[0.6], gear=["deck_gun", "rib", "helipad"]),
    # space: every deck, the lowest first
    "shuttle": dict(
        sea=False, cols=3, rows=9, link="straight", era="space", entry="e",
        decks=[(2.6, [("engine_bay", 2), ("airlock", 1), ("cabin", "*"), ("cockpit", 2)])],
        doors={"airlock": "e"}),
    "freighter_space": dict(
        sea=False, cols=7, rows=23, link="straight", era="space", entry="n",
        decks=[(3.4, [("cargo_bay", 8), ("engineering", 4), ("stairwell", 2), ("store", 3), ("airlock", 1),
                      ("store", "*")]),
               (2.8, [("lounge", 3), ("life_support", 1), ("stairwell", 2), ("cabins:crew_cabin", 6),
                      ("mess", 3), ("medbay", 2), ("bridge", "*")])],
        doors={"cargo_bay": "n"}),
    "corvette": dict(
        sea=False, cols=5, rows=26, link="straight", era="space", entry="e",
        decks=[(3.0, [("reactor", 4), ("engineering", 3), ("stairwell", 2), ("hangar", 5), ("airlock", 1),
                      ("armory", 3), ("store", "*")]),
               (2.8, [("life_support", 3), ("engineering", 3), ("stairwell", 2), ("cabins:barracks", 6),
                      ("mess", 3), ("medbay", "*")]),
               (2.8, [("officer_cabin", 3), ("store", 3), ("stairwell", 2), ("cabins:officer_cabin", 4),
                      ("cic", 3), ("bridge", "*")])],
        doors={"airlock": "e"}),
    "explorer": dict(
        sea=False, cols=5, rows=20, link="straight", era="space", entry="e",
        decks=[(3.0, [("engineering", 3), ("cryo_bay", 3), ("stairwell", 2), ("airlock", 1), ("lab", 3),
                      ("lab", 2), ("store", "*")]),
               (2.8, [("observation", 3), ("store", 3), ("stairwell", 2), ("cabins:crew_cabin", 4),
                      ("galley", 2), ("bridge", "*")])],
        doors={"airlock": "e"}),
    "superfreighter": dict(
        sea=False, cols=9, rows=41, link="straight", era="space", entry="n",
        decks=[(3.6, [("landing_bay", 11), ("drone_bay", 5), ("stairwell", 2), ("cargo_bay", 8), ("engineering", 4),
                      ("airlock", 1), ("reactor", "*")]),
               (3.0, [("cargo_bay", 8), ("store", 4), ("stairwell", 2), ("cabins:crew_cabin", 10), ("mess", 4),
                      ("medbay", 3), ("armory", 3), ("galley", "*")]),
               (2.8, [("life_support", 4), ("lounge", 4), ("stairwell", 2), ("cabins:officer_cabin", 6),
                      ("cic", 4), ("observation", 4), ("bridge", "*")])],
        doors={"landing_bay": "n"}),
}
PROGRAMS["derelict"] = dict(PROGRAMS["freighter_space"])
SHIP_KINDS = ["cog", "galleon", "trawler", "freighter", "yacht", "patrol"]
SPACESHIP_KINDS = ["shuttle", "freighter", "corvette", "explorer", "derelict", "superfreighter"]

# room kinds that are ways through, not places to furnish
CORRIDORS = {"corridor", "stairwell", "airlock"}


def hull_spec(kind, space=False):
    """The hull of a ship (or, space=True, a spaceship) with the plan's cells
    and the decks' heights filled in: everything half_width needs."""
    if not space:
        h = dict(SEA[kind])
        prog = PROGRAMS[kind]
        h.update(space=False, cols=prog["cols"], rows=prog["rows"])
        return h
    prog = PROGRAMS["freighter_space" if kind in ("freighter", "derelict") else kind]
    h = dict(SPACE[kind])
    top = sum(dh for dh, _ in prog["decks"])
    c = h["chamfer"]
    h.update(space=True, cols=prog["cols"], rows=prog["rows"], bottom=-0.45 - 0.75 * c, top=top + 0.45 + 0.75 * c)
    return h


def _program(kind, space):
    if space:
        return PROGRAMS["freighter_space" if kind in ("freighter", "derelict") else kind]
    return PROGRAMS[kind]


# ---------------------------------------------------------------------------- the cells of each deck

def deck_mask(p, h, y0, y1):
    """The cells whose walls fit inside the hull between heights y0 and y1."""
    out = set()
    for j in range(p.rows):
        za, zb = p.z(j) - C / 2, p.z(j) + C / 2
        zs = (za, (za + zb) / 2, zb)
        room = min(half_width(h, z, y) for z in zs for y in (y0, (y0 + y1) / 2, y1))
        for i in range(p.cols):
            edge = max(abs(p.x(i) - C / 2), abs(p.x(i) + C / 2))
            if edge + T + MARGIN <= room:
                out.add((i, j))
    return out


def row_span(mask, j):
    """(i0, i1) of the cells of row j in the mask (contiguous: hulls are convex)."""
    xs = [i for (i, jj) in mask if jj == j]
    return (min(xs), max(xs) + 1) if xs else None


def common_span(mask, j0, j1):
    spans = [row_span(mask, j) for j in range(j0, j1)]
    if not spans or any(s is None for s in spans):
        return None
    i0, i1 = max(s[0] for s in spans), min(s[1] for s in spans)
    return (i0, i1) if i1 > i0 else None


def best_rect(cells, j0, j1, trim_start=True, trim_end=True):
    """The biggest rectangle of `cells` over rows j0..j1 (all of them unless
    an end may be trimmed), as (i0, j0, i1, j1), or None."""
    best, area = None, 0
    starts = range(j0, j1) if trim_start else [j0]
    for a in starts:
        ends = range(a + 1, j1 + 1) if trim_end else [j1]
        for b in ends:
            span = common_span(cells, a, b)
            if span is None:
                continue
            ar = (span[1] - span[0]) * (b - a)
            if ar > area:
                best, area = (span[0], a, span[1], b), ar
    return best


# ---------------------------------------------------------------------------- laying out

class _Builder:
    def __init__(self, p, rng):
        self.p, self.rng = p, rng

    def room(self, f, kind, rect):
        r = P.Room(len(self.p.rooms), f, kind, rect)
        self.p.rooms.append(r)
        return r

    def cabins(self, f, kind, rect):
        """A corridor down the middle of rect (along z), cabins either side."""
        i0, j0, i1, j1 = rect
        w = i1 - i0
        if w < 3 or j1 - j0 < 2:
            return [self.room(f, kind, rect)]
        mid = i0 + w // 2
        out = [self.room(f, "corridor", (mid, j0, mid + 1, j1))]
        for a, b in ((i0, mid), (mid + 1, i1)):
            if b <= a:
                continue
            j = j0
            while j < j1:
                n = min(2, j1 - j)
                if j1 - (j + n) == 1:
                    n += 1
                out.append(self.room(f, kind, (a, j, b, j + n)))
                j += n
        return out

    def split(self, f, specs, rect):
        """Rooms of the given kinds across rect, in order along z (each spec:
        (kind, rows)); the last takes what is left."""
        i0, j0, i1, j1 = rect
        j = j0
        out = []
        for k, (kind, n) in enumerate(specs):
            n = (j1 - j) if k == len(specs) - 1 else min(n, j1 - j)
            if n <= 0:
                break
            out.append(self.room(f, kind, (i0, j, i1, j + n)))
            j += n
        return out

    def compartments(self, f, mask, specs):
        """Rooms down the length of a deck from the stern, each as wide as the
        hull lets every row of it be; the first and last may leave out their
        narrowest end rows for a bigger room."""
        rows = sorted({j for (_, j) in mask})
        if not rows:
            return []
        ja, jb = rows[0], rows[-1] + 1
        fixed = sum(n for _, n in specs if n != "*")
        rest = max(jb - ja - fixed, 0)
        plan = []
        j = ja
        for kind, n in specs:
            n = rest if n == "*" else n
            if n <= 0 or j >= jb:
                continue
            plan.append((kind, j, min(j + n, jb)))
            j += n
        out = []
        for k, (kind, a, b) in enumerate(plan):
            rect = best_rect(mask, a, b, trim_start=(k == 0), trim_end=(k == len(plan) - 1))
            if rect is None:
                continue
            if kind.startswith("cabins:"):
                out += self.cabins(f, kind.split(":", 1)[1], rect)
            else:
                out.append(self.room(f, kind, rect))
        return out

    def open_deck(self, f, cells, kind="deck"):
        """Open deck over `cells`, as rectangles: runs along each row merged
        down the rows they share."""
        left = set(cells)
        out = []
        for j in range(self.p.rows):
            for i in range(self.p.cols):
                if (i, j) not in left:
                    continue
                i1 = i
                while (i1 + 1, j) in left:
                    i1 += 1
                j1 = j
                while all((x, j1 + 1) in left for x in range(i, i1 + 1)):
                    j1 += 1
                for x in range(i, i1 + 1):
                    for y in range(j, j1 + 1):
                        left.discard((x, y))
                out.append(self.room(f, kind, (i, j, i1 + 1, j1 + 1)))
        return out


def _components(p, f):
    """The rooms of storey f in groups that touch (so doors can join them)."""
    rooms = p.rooms_on(f)
    at = {c: r for r in rooms for c in r.cells}
    seen, out = set(), []
    for r in rooms:
        if r.id in seen:
            continue
        group, todo = [], [r]
        seen.add(r.id)
        while todo:
            a = todo.pop()
            group.append(a)
            for c in a.cells:
                for side in P.SIDES:
                    b = at.get(p.neighbour(c, side))
                    if b is not None and b.id not in seen:
                        seen.add(b.id)
                        todo.append(b)
        out.append(group)
    return out


def _doors(p, f, rng, extra=0.15):
    """Doors on storey f: a tree through every group of touching rooms (open
    deck to open deck needs none built: the builder leaves no wall), then a
    few more between rooms off a corridor."""
    for group in _components(p, f):
        ids = {r.id for r in group}
        joined, todo = {group[0].id}, [group[0]]
        # corridors and open deck first, so cabins open off them
        group.sort(key=lambda r: (r.kind not in ("corridor", "deck", "stairwell"), r.id))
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
                if a.kind in P.DECKS and b.kind in P.DECKS:
                    d["kind"] = "open"
                p.doors.append(d)
                joined.add(b.id)
                todo.append(b)
        if joined != ids:
            return False
    return True


def _link_ok(p, k, groups_below, groups_above):
    bottom = k.cells + k.approach
    top = k.holes + k.landing
    if not all(p.inside(c) for c in bottom + top):
        return False
    if any(p.room_at(k.floor, c) is None for c in bottom) or any(p.room_at(k.floor + 1, c) is None for c in top):
        return False
    if groups_below is not None and p.room_at(k.floor, k.approach[0]).id not in groups_below:
        return False
    if groups_above is not None and p.room_at(k.floor + 1, k.landing[0]).id not in groups_above:
        return False
    if not P._link_fits(p, k):
        return False
    p.links.append(k)
    try:
        return _doorable(p, k.floor) and _doorable(p, k.floor + 1)
    finally:
        p.links.pop()


def _doorable(p, f):
    """Can doors still join each group of touching rooms on storey f (the
    links' cells and holes taken out)?"""
    for group in _components(p, f):
        joined, todo = {group[0].id}, [group[0]]
        while todo:
            a = todo.pop()
            for b in group:
                if b.id not in joined and P._door_cells(p, f, a, b):
                    joined.add(b.id)
                    todo.append(b)
        if len(joined) != len(group):
            return False
    return True


def _link(p, f, kind, rng, below=None, above=None, prefer=()):
    """The best link from storey f to f + 1 whose foot is in a room of `below`
    (ids) and whose head is in one of `above` (None: any)."""
    best, best_s = None, None
    kinds = [kind] if kind == "ladder" else [kind, "ladder"]
    for kk in kinds:
        for k in P._candidates(p, f, kk, rng):
            if not _link_ok(p, k, below, above):
                continue
            s = P._link_score(p, k) + rng.random() * 0.5
            for g, cells in ((f, k.approach), (f + 1, k.landing)):
                if p.room_at(g, cells[0]).kind in prefer:
                    s += 8.0
            if p.room_at(f, k.cells[0]).kind in ("stairwell",):
                s += 12.0
            if best is None or s > best_s:
                best, best_s = k, s
        if best is not None:
            break
    if best is not None:
        p.links.append(best)
    return best


def _join(p, rng, kind, entry_floor):
    """Links until every group of rooms on every storey can be reached from
    the entry storey's: each group gets a way to a reached group above or
    below it."""
    n = len(p.floors)
    groups = {f: _components(p, f) for f in range(n)}
    reached = {f: set() for f in range(n)}
    # the entry storey: its first group (the one with the way in) and every group joined to it
    for g in groups[entry_floor]:
        if any(d["rooms"][1] is None and d["floor"] == entry_floor and d["rooms"][0] in {r.id for r in g}
               for d in p.doors):
            reached[entry_floor] |= {r.id for r in g}
    if not reached[entry_floor]:
        reached[entry_floor] = {r.id for r in groups[entry_floor][0]}
    for _ in range(4 * sum(len(v) for v in groups.values())):
        todo = [(f, g) for f in range(n) for g in groups[f] if not ({r.id for r in g} & reached[f])]
        if not todo:
            return True
        todo.sort(key=lambda fg: abs(fg[0] - entry_floor))
        done = False
        for f, g in todo:
            ids = {r.id for r in g}
            prefer = ("stairwell", "corridor")
            if f > 0 and reached[f - 1]:       # up from a reached group below
                k = _link(p, f - 1, kind, rng, reached[f - 1], ids, prefer)
                if k is not None:
                    reached[f] |= ids
                    done = True
                    break
            if f < n - 1 and reached[f + 1]:   # or down from one above
                k = _link(p, f, kind, rng, ids, reached[f + 1], prefer)
                if k is not None:
                    reached[f] |= ids
                    done = True
                    break
        if not done:
            return False
    return False


def _entry(p, f, rng, side, kinds=None):
    """The way aboard: a door on the hull side `side` of storey f (from a room
    of `kinds` if one reaches that side), clear of the links."""
    bad = p.reserved(f)
    dx, dz = P.SIDES[side]
    cands = []
    for r in p.rooms_on(f):
        if kinds and r.kind not in kinds:
            continue
        for c in r.cells:
            n = (c[0] + dx, c[1] + dz)
            if c in bad or (p.inside(n) and p.room_at(f, n) is not None):
                continue
            cands.append((c, r))
    if not cands and kinds:
        return _entry(p, f, rng, side)
    if not cands:
        return None
    mid = ((p.cols - 1) / 2, (p.rows - 1) / 2)
    if side in "ew":    # amidships, toward the stern a little
        cands.sort(key=lambda cr: abs(cr[0][1] - mid[1] + 1.5) + rng.random())
    else:
        cands.sort(key=lambda cr: abs(cr[0][0] - mid[0]) + rng.random() * 0.5)
    c, r = cands[0]
    d = {"floor": f, "cell": c, "side": side, "rooms": (r.id, None)}
    if r.kind in P.DECKS:
        d["kind"] = "open"
    p.doors.append(d)
    return d


def _windows(p, rng, sea):
    """Windows on the outside walls: portholes below the main deck (the
    builder draws them as round ports), real windows in the superstructure,
    viewports in space."""
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in p.doors}
    for f in range(len(p.floors)):
        for r in p.rooms_on(f):
            if r.kind in P.DECKS or r.kind in CORRIDORS or r.kind in ("hold", "fish_hold", "cargo_bay", "hangar",
                                                                       "magazine", "cable_tier", "reactor"):
                continue
            for c in r.cells:
                for side in P.SIDES:
                    n = p.neighbour(c, side)
                    if (f, c, side) in doors or (p.inside(n) and p.room_at(f, n) is not None):
                        continue
                    if sea and f < p.base and side in "ns":
                        continue       # no ports through bulkheads
                    chance = 0.7 if (not sea or f >= p.base) else 0.45
                    if rng.random() < chance:
                        p.windows.append((f, c, side))


# ---------------------------------------------------------------------------- whole ships

def generate(kind="cog", seed=0, space=False, tries=30):
    """The plan of a ship (SHIP_KINDS) or, space=True, a spaceship
    (SPACESHIP_KINDS); the same for the same seed. p.meta holds the hull
    (for half_width), the masts, the deck gear and where the water line is."""
    prog = _program(kind, space)
    h = hull_spec(kind, space)
    name = ("spaceship_" if space else "ship_") + kind
    for attempt in range(tries):
        rng = random.Random(f"{name}-{seed}-{attempt}")
        p = _try(prog, h, rng, name, attempt)
        if p is not None:
            p.meta = dict(kind=kind, space=space, hull=h, era=prog["era"], seed=seed,
                          masts=list(prog.get("masts", [])), gear=list(prog.get("gear", [])))
            if space:
                p.meta.update(ground=-h["gear"], decks=len(p.floors))
            else:
                p.meta.update(waterline=-h["draft"], main_deck=p.base)
            return p
    raise ValueError(f"no plan for {name!r} (seed {seed}) after {tries} tries")


def _try(prog, h, rng, name, attempt):
    if prog["sea"]:
        below = list(prog["below"])
        n_up = 1 + max([b[0] for b in prog["blocks"]] + [0]) + 1
        heights = [hh for hh, _ in below] + [prog["deck_h"]] + [prog["up_h"]] * (n_up - 1)
        base = len(below)
    else:
        heights = [hh for hh, _ in prog["decks"]]
        base = 0
    p = P.Plan(prog["cols"], prog["rows"], heights, name, base=base)
    b = _Builder(p, rng)
    jit = attempt % 3      # later tries shift the compartments a little
    if prog["sea"]:
        for f, (hh, specs) in enumerate(below):
            y0 = p.floors[f]["y"]
            mask = deck_mask(p, h, y0 + 0.02, y0 + hh)
            b.compartments(f, mask, _jitter(specs, jit))
        main = deck_mask(p, h, 0.0, 0.0)
        covered = {}
        for up, kinds, rect in prog["blocks"]:
            f = base + up
            r = _rect(p, rect)
            cells = {(i, j) for i in range(r[0], r[2]) for j in range(r[1], r[3])}
            if not cells <= main:
                r = best_rect(cells & main, r[1], r[3])
                if r is None or (r[2] - r[0]) * (r[3] - r[1]) < 2:
                    continue
                cells = {(i, j) for i in range(r[0], r[2]) for j in range(r[1], r[3])}
            if up > 0 and not cells <= covered.get(f - 1, set()):
                continue        # nothing stands in the air
            covered.setdefault(f, set()).update(cells)
            if isinstance(kinds, str):
                if kinds.startswith("cabins:"):
                    rr = (r[0], r[1], r[2], r[3])
                    rs = b.cabins(f, kinds.split(":", 1)[1], rr)
                    if len(rs) > 1:    # the cabins' corridor opens at both ends: fore and aft
                        pass
                else:
                    b.room(f, kinds, r)
            else:
                b.split(f, kinds, r)
        # open deck: the main deck round the covered rooms, and over each covered
        # block the storey above leaves bare
        b.open_deck(base, main - covered.get(base, set()))
        for f in range(base + 1, len(heights)):
            bare = covered.get(f - 1, set()) - covered.get(f, set())
            if bare:
                b.open_deck(f, bare)
        # storeys with nothing on them are dropped
        while not p.rooms_on(len(p.floors) - 1):
            p.floors.pop()
        entry_floor = base
        _entry(p, base, rng, prog.get("entry", "w"))
    else:
        for f, (hh, specs) in enumerate(prog["decks"]):
            y0 = p.floors[f]["y"]
            mask = deck_mask(p, h, y0 - 0.15, y0 + hh)
            b.compartments(f, mask, _jitter(specs, jit))
        entry_floor = 0
        doors = prog.get("doors", {})
        for kind_, side in doors.items():
            if any(r.kind == kind_ for r in p.rooms_on(0)):
                _entry(p, 0, rng, side, {kind_})
                break
        else:
            _entry(p, 0, rng, prog.get("entry", "e"))
    for f in range(len(p.floors)):
        if not p.rooms_on(f):
            return _fail("an empty storey", f)
    if not _join(p, rng, prog["link"], entry_floor):
        return _fail("no links", [(k.kind, k.floor) for k in p.links])
    for f in range(len(p.floors)):
        if not _doors(p, f, rng):
            return _fail("no doors", f)
    if not p.all_reachable():
        return _fail("unreachable")
    _windows(p, rng, prog["sea"])
    return p


FAILS = []


def _fail(*why):
    FAILS.append(why)
    return None


def _jitter(specs, k):
    """The compartments with the fixed ones nudged by a row (k: 0 as given)."""
    if k == 0:
        return specs
    out = []
    for kind, n in specs:
        if n != "*" and n >= 3 and kind not in ("stairwell", "airlock"):
            n += (1 if k == 1 else -1)
        out.append((kind, n))
    return out


def _rect(p, r):
    i0, j0, i1, j1 = r
    if j0 < 0:
        j0 += p.rows
    if j1 < 0 or (j1 == 0 and r[1] < 0):
        j1 += p.rows
    return (i0, j0, i1, j1)
