"""Building plans: the layout of a walkable building, floor by floor, as data.

A plan is a footprint of 2 m cells (cols x rows, centred on the origin, row j
growing toward +z, the front), a list of storeys, and on each storey:

  rooms    rectangles of cells, each of a kind ("tavern", "bedroom", "store"...)
  doors    on a cell's edge: between two rooms, or (rooms[1] None) to the outside
  windows  on the footprint's outer edges
  links    the ways up: a straight flight (1 x 2 cells, an approach cell in front
           and a landing cell past its top), a spiral stair (2 x 2 cells, two
           approach cells on its entry side and two landing cells on its exit
           side, 90 degrees round), a ladder (1 cell, climbed: the landing is
           the cell it leans toward) or a switchback (2 cells wide: up one
           column away from the entry side, round a half landing, back up the
           other; procibattle.floorplan stacks them). Each cuts `holes` in the
           floor above.
  voids    extra holes in a floor (atriums, galleries), with rails round them

Sides are "n" (-z), "s" (+z, the front), "w" (-x) and "e" (+x). Cells are
(i, j) pairs. Builders (kits/walkable.py) turn a plan into a model; the
plan alone is enough for maps, room lists and checks:

    p = plan.generate(PROGRAM, seed=3)
    print(p.ascii(0))
    p.reachable()            # every room cell, from the front door

generate() takes a program: a dict of the footprint size range, storey
heights, the kind of link, and each storey's layout, e.g.

    {"size": ((6, 7), (5, 6)), "height": 3.0, "link": "straight",
     "floors": [("split", [("tavern", 3), ("kitchen", 1)]),
                ("corridor", [("bedroom", 1)] * 4)],
     "entry": ["tavern"]}

"split" cuts the storey into rooms by area (largest first, each at least two
cells across); "corridor" runs a corridor down the long side (two cells wide
when the short side is six or more, else one) and splits each side of it;
"single" is one room. Standard library only.
"""

import random

C = 2.0
SIDES = {"n": (0, -1), "s": (0, 1), "w": (-1, 0), "e": (1, 0)}
OPPOSITE = {"n": "s", "s": "n", "w": "e", "e": "w"}
TURN_LEFT = {"n": "w", "w": "s", "s": "e", "e": "n"}   # seen from above, +z toward the viewer
TURN_RIGHT = {v: k for k, v in TURN_LEFT.items()}
LINKS = ["straight", "spiral", "ladder"]
# only for getting about
PASSAGES = {"corridor", "landing", "hall", "deck", "stairwell", "stair_head", "lift", "plant", "shaft"}
PRIVATE = {"bedroom", "store", "kitchen", "cells"}             # rooms the stairs had better not come up in
SECRET = {"treasury", "hideout"}   # rooms behind a secret door (and no other)
NO_STAIRS = SECRET | {"passage"}   # never a link's foot or head (a gate passage is a way through)
OPEN = {"deck", "arcade", "roof", "helipad"}  # storeys or rooms with no walls round them (battlements, posts)
DECKS = {"deck", "roof", "helipad"}           # open-air rooms on top: a storey with one is a deck
DOOR_KINDS = ["door", "arch", "open", "gate", "secret", "bars"]
BARRED = {"cell"}                  # rooms shut by a door of iron bars


class Room:
    def __init__(self, id_, floor, kind, rect):
        self.id, self.floor, self.kind = id_, floor, kind
        self.rect = tuple(rect)  # i0, j0, i1, j1: cells i0 <= i < i1, j0 <= j < j1

    @property
    def cells(self):
        i0, j0, i1, j1 = self.rect
        return [(i, j) for j in range(j0, j1) for i in range(i0, i1)]

    @property
    def size(self):
        return self.rect[2] - self.rect[0], self.rect[3] - self.rect[1]

    def to_dict(self):
        return {"id": self.id, "floor": self.floor, "kind": self.kind, "rect": list(self.rect)}


class Link:
    """A way from storey `floor` up to the next."""

    def __init__(self, kind, floor, cells, holes, approach, landing, entry, exit_, climb=False):
        self.kind, self.floor = kind, floor
        self.cells, self.holes = list(cells), list(holes)
        self.approach, self.landing = list(approach), list(landing)
        self.entry, self.exit = entry, exit_  # the sides walked in from (bottom) and out of (top)
        self.climb = climb

    def to_dict(self):
        return {"kind": self.kind, "floor": self.floor, "cells": [list(c) for c in self.cells],
                "holes": [list(c) for c in self.holes], "approach": [list(c) for c in self.approach],
                "landing": [list(c) for c in self.landing], "entry": self.entry, "exit": self.exit,
                "climb": self.climb}


class Plan:
    """Storeys are numbered from the lowest; `base` of them are basements, so
    storey `base` is the ground floor (y = 0)."""

    def __init__(self, cols, rows, heights, name="plan", cell=C, base=0):
        self.cols, self.rows, self.cell, self.name, self.base = cols, rows, cell, name, base
        self.floors = []
        y = -sum(heights[:base])
        for h in heights:
            self.floors.append({"y": y, "height": h})
            y += h
        self.rooms, self.doors, self.windows, self.links = [], [], [], []
        self.voids = {f: set() for f in range(len(heights))}

    # ---- geometry

    def x(self, i):
        """The world x of the middle of column i."""
        return (i - self.cols / 2 + 0.5) * self.cell

    def z(self, j):
        return (j - self.rows / 2 + 0.5) * self.cell

    def centre(self, f, cell):
        return (self.x(cell[0]), self.floors[f]["y"], self.z(cell[1]))

    def edge(self, f, cell, side):
        """The world point in the middle of a cell's edge."""
        dx, dz = SIDES[side]
        return (self.x(cell[0]) + dx * self.cell / 2, self.floors[f]["y"], self.z(cell[1]) + dz * self.cell / 2)

    def inside(self, cell):
        return 0 <= cell[0] < self.cols and 0 <= cell[1] < self.rows

    def level(self, f):
        """Storey f counted from the ground floor (basements below zero)."""
        return f - self.base

    def prefix(self, f):
        """The part-name prefix of storey f: "f0_", "f1_"... and "b1_", "b2_" below ground."""
        lv = self.level(f)
        return f"f{lv}_" if lv >= 0 else f"b{-lv}_"

    def is_deck(self, f):
        """An open storey on top (a roof walk with battlements, a flat roof), which
        may still have covered rooms on it (a stair head, a plant room)."""
        return any(r.kind in DECKS for r in self.rooms_on(f))

    @property
    def extent(self):
        """(x0, z0, x1, z1) of the footprint in metres."""
        return (-self.cols * self.cell / 2, -self.rows * self.cell / 2, self.cols * self.cell / 2,
                self.rows * self.cell / 2)

    # ---- queries

    def _index(self):
        """Rooms by storey and by cell, rebuilt when rooms are added (tall plans
        have thousands of rooms)."""
        key = (id(self.rooms), len(self.rooms))
        if getattr(self, "_ix_key", None) != key:
            by = {}
            for r in self.rooms:
                by.setdefault(r.floor, []).append(r)
            self._by_floor, self._at, self._ix_key = by, {}, key
        return self._by_floor

    def rooms_on(self, f):
        return list(self._index().get(f, ()))

    def room_at(self, f, cell):
        by = self._index()
        at = self._at.get(f)
        if at is None:
            at = self._at[f] = {}
            for r in by.get(f, ()):
                for c in r.cells:
                    at.setdefault(c, r)
        return at.get((cell[0], cell[1]))

    def links_from(self, f):
        """The links up from storey f."""
        key = (id(self.links), tuple(map(id, self.links)))  # a link swapped for another changes it too
        if getattr(self, "_lk_key", None) != key:
            by = {}
            for k in self.links:
                by.setdefault(k.floor, []).append(k)
            self._lk_by, self._lk_key = by, key
        return self._lk_by.get(f, [])

    def holes(self, f):
        """Cells with no floor on storey f: under a link from below, or voids."""
        out = set(self.voids.get(f, ()))
        for k in self.links_from(f - 1):
            out |= set(k.holes)
        return out

    def stairs(self, f):
        """Cells taken by a link's flight on storey f."""
        out = set()
        for k in self.links_from(f):
            out |= set(k.cells)
        return out

    def reserved(self, f):
        """Cells on storey f that furniture must keep clear of."""
        out = self.holes(f) | self.stairs(f)
        for k in self.links_from(f):
            out |= set(k.approach)
        for k in self.links_from(f - 1):
            out |= set(k.landing)
        return out

    def doors_on(self, f):
        key = (id(self.doors), len(self.doors))
        if getattr(self, "_dr_key", None) != key:
            by = {}
            for d in self.doors:
                by.setdefault(d["floor"], []).append(d)
            self._dr_by, self._dr_key = by, key
        return self._dr_by.get(f, [])

    def doors_of(self, room):
        return [d for d in self.doors_on(room.floor) if room.id in d["rooms"]]

    def neighbour(self, cell, side):
        dx, dz = SIDES[side]
        return (cell[0] + dx, cell[1] + dz)

    def outer_edges(self):
        """Every (cell, side) on the footprint's boundary, front first."""
        out = []
        for side in ("s", "e", "n", "w"):
            for j in range(self.rows):
                for i in range(self.cols):
                    if not self.inside(self.neighbour((i, j), side)):
                        out.append(((i, j), side))
        return out

    def floor_cells(self, f):
        """Cells you can stand on on storey f (rooms, less holes and flights)."""
        gone = self.holes(f) | self.stairs(f)
        return {c for r in self.rooms_on(f) for c in r.cells if c not in gone}

    def reachable(self, start=None):
        """The (floor, cell)s you can walk to from the front door (or `start`),
        through doors and up and down the links (ladders too)."""
        door = start or next(((d["floor"], tuple(d["cell"])) for d in self.doors if d["rooms"][1] is None), None)
        if door is None:
            return set()
        floor = {f: self.floor_cells(f) for f in range(len(self.floors))}
        passes = {}
        for d in self.doors:
            if d["rooms"][1] is None:
                continue
            a, b = (d["floor"], tuple(d["cell"])), (d["floor"], self.neighbour(tuple(d["cell"]), d["side"]))
            passes.setdefault(a, []).append(b)
            passes.setdefault(b, []).append(a)
        for k in self.links:
            for a in k.approach:
                for b in k.landing:
                    passes.setdefault((k.floor, a), []).append((k.floor + 1, b))
                    passes.setdefault((k.floor + 1, b), []).append((k.floor, a))
        seen, todo = {door}, [door]
        while todo:
            f, c = todo.pop()
            room = self.room_at(f, c)
            nxt = list(passes.get((f, c), []))
            for side in SIDES:
                n = self.neighbour(c, side)
                if n in floor[f] and self.room_at(f, n) is room:
                    nxt.append((f, n))
            for q in nxt:
                if q not in seen and q[1] in floor[q[0]]:
                    seen.add(q)
                    todo.append(q)
        return seen

    def all_reachable(self):
        want = {(f, c) for f in range(len(self.floors)) for c in self.floor_cells(f)}
        return want <= self.reachable()

    # ---- output

    def to_dict(self):
        return {"name": self.name, "cols": self.cols, "rows": self.rows, "cell": self.cell, "base": self.base,
                "floors": [dict(f) for f in self.floors], "rooms": [r.to_dict() for r in self.rooms],
                "doors": [dict(d, cell=list(d["cell"]), rooms=list(d["rooms"])) for d in self.doors],
                "windows": [[f, list(c), s] for f, c, s in self.windows],
                "links": [k.to_dict() for k in self.links],
                "voids": {str(f): sorted(list(c) for c in v) for f, v in self.voids.items() if v}}

    def ascii(self, f):
        """Storey f as text: one letter per room (by order), '#' flights, 'o' holes, '+' doors."""
        letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        own = {r.id: letters[k % 26] for k, r in enumerate(self.rooms_on(f))}
        holes, stairs = self.holes(f), self.stairs(f)
        rows = []
        for j in range(self.rows):
            line = []
            for i in range(self.cols):
                c = (i, j)
                r = self.room_at(f, c)
                ch = "o" if c in holes else "#" if c in stairs else own.get(r.id, ".") if r else " "
                if any(d["floor"] == f and tuple(d["cell"]) == c for d in self.doors):
                    ch = ch.lower() if ch.isalpha() else "+"
                line.append(ch)
            rows.append("".join(line))
        return "\n".join(rows)


# --------------------------------------------------------------------------- rooms

def split(rect, specs, rng, floor, rooms, min_side=2):
    """Cut rect into one room per spec (kind, weight), by area, each at least
    min_side cells across where it can be."""
    i0, j0, i1, j1 = rect
    if len(specs) == 1:
        rooms.append(Room(len(rooms), floor, specs[0][0], rect))
        return
    total = sum(w for _, w in specs)
    order = sorted(specs, key=lambda s: -s[1])
    # the biggest on one side, the rest on the other, cut across the longer side
    first, rest = [order[0]], order[1:]
    share = first[0][1] / total
    w, d = i1 - i0, j1 - j0
    along_x = w >= d if abs(w - d) > 0 else rng.random() < 0.5
    span = w if along_x else d
    if span < 2 * min_side and (d if along_x else w) >= 2 * min_side:
        along_x, span = not along_x, (d if along_x else w)
    cut = max(min(round(span * share), span - min_side), min_side) if span >= 2 * min_side else max(1, span // 2)
    if rng.random() < 0.5:  # the big room on either side
        a_rect = (i0, j0, i0 + cut, j1) if along_x else (i0, j0, i1, j0 + cut)
        b_rect = (i0 + cut, j0, i1, j1) if along_x else (i0, j0 + cut, i1, j1)
    else:
        b_rect = (i0, j0, i1 - cut, j1) if along_x else (i0, j0, i1, j1 - cut)
        a_rect = (i1 - cut, j0, i1, j1) if along_x else (i0, j1 - cut, i1, j1)
    split(a_rect, first, rng, floor, rooms, min_side)
    split(b_rect, rest, rng, floor, rooms, min_side)


def corridor(rect, specs, rng, floor, rooms, kind="corridor"):
    """A corridor down the middle of the long side (two cells wide when the
    short side is six or more, so stairs can come up in it), the rooms split
    either side of it."""
    i0, j0, i1, j1 = rect
    w, d = i1 - i0, j1 - j0
    wide = 2 if min(w, d) >= 6 else 1
    if w >= d:
        mid = j0 + (d - wide) // 2
        sides = [(i0, j0, i1, mid), (i0, mid + wide, i1, j1)]
        hall = (i0, mid, i1, mid + wide)
    else:
        mid = i0 + (w - wide) // 2
        sides = [(i0, j0, mid, j1), (mid + wide, j0, i1, j1)]
        hall = (mid, j0, mid + wide, j1)
    rooms.append(Room(len(rooms), floor, kind, hall))
    half = (len(specs) + 1) // 2
    for r, sp in zip(sides, (specs[:half], specs[half:])):
        if r[2] > r[0] and r[3] > r[1] and sp:
            split(r, sp, rng, floor, rooms, min_side=2)


# --------------------------------------------------------------------------- links

def _line(cell, side, n):
    dx, dz = SIDES[side]
    return [(cell[0] + dx * k, cell[1] + dz * k) for k in range(n)]


def straight_link(f, start, travel, length=2):
    """A straight flight whose bottom cell is `start`, rising toward `travel`
    over `length` cells (2: a stair; an escalator up a tall storey takes 4)."""
    cells = _line(start, travel, length)
    back = OPPOSITE[travel]
    approach = [_line(start, back, 2)[1]]
    landing = [_line(cells[-1], travel, 2)[1]]
    return Link("straight", f, cells, cells, approach, landing, back, travel)


def spiral_link(f, corner, entry, hand):
    """A spiral in the 2 x 2 block whose top-left cell is `corner`, walked into
    from the `entry` side and out of a side next to it, three quarters of a turn
    round (hand +1: out to the right of the way you walked in; -1: the left)."""
    i, j = corner
    block = [(i, j), (i + 1, j), (i, j + 1), (i + 1, j + 1)]
    exit_ = TURN_RIGHT[OPPOSITE[entry]] if hand > 0 else TURN_LEFT[OPPOSITE[entry]]

    def beyond(side):
        dx, dz = SIDES[side]
        edge = [c for c in block if not ((c[0] + dx, c[1] + dz) in block)]
        return [(c[0] + dx, c[1] + dz) for c in edge]

    return Link("spiral", f, block, block, beyond(entry), beyond(exit_), entry, exit_)


def ladder_link(f, cell, toward):
    """A ladder in `cell` leaning toward the edge it shares with the landing cell."""
    landing = [_line(cell, toward, 2)[1]]
    approach = [_line(cell, OPPOSITE[toward], 2)[1]]  # where you stand to climb it
    return Link("ladder", f, [cell], [cell], approach, landing, OPPOSITE[toward], toward, climb=True)


def _connected_without(cells, gone):
    cells = [c for c in cells if c not in gone]
    if not cells:
        return True
    seen, todo = {cells[0]}, [cells[0]]
    left = set(cells)
    while todo:
        c = todo.pop()
        for dx, dz in SIDES.values():
            n = (c[0] + dx, c[1] + dz)
            if n in left and n not in seen:
                seen.add(n)
                todo.append(n)
    return len(seen) == len(cells)


def _candidates(plan, f, kind, rng, previous=None):
    out = []
    if kind == "spiral" and previous is not None and previous.kind == "spiral":
        # a stair tower: the next turn goes on up the same well, from the same side
        hand = 1 if previous.exit == TURN_RIGHT[OPPOSITE[previous.entry]] else -1
        i0 = min(c[0] for c in previous.cells)
        j0 = min(c[1] for c in previous.cells)
        return [spiral_link(f, (i0, j0), previous.entry, hand)]
    for j in range(plan.rows):
        for i in range(plan.cols):
            for side in SIDES:
                if kind == "straight":
                    out.append(straight_link(f, (i, j), side))
                elif kind == "spiral":
                    for hand in (1, -1):
                        out.append(spiral_link(f, (i, j), side, hand))
                else:
                    out.append(ladder_link(f, (i, j), side))
    rng.shuffle(out)
    return out


def _link_fits(plan, k, previous_stack=False):
    f = k.floor
    below, above = plan.reserved(f), plan.reserved(f + 1)
    bottom = k.cells + k.approach
    top = k.holes + k.landing
    if not all(plan.inside(c) for c in bottom + top):
        return False
    if not previous_stack and any(c in below for c in bottom):
        return False
    if previous_stack and any(c in below for c in k.approach):
        return False
    if any(c in above for c in top):
        return False
    rb = {id(plan.room_at(f, c)) for c in bottom}
    rt = {id(plan.room_at(f + 1, c)) for c in top}
    if len(rb) != 1 or len(rt) != 1:
        return False
    room_top = plan.room_at(f + 1, k.landing[0])
    if not _connected_without(room_top.cells, plan.holes(f + 1) | set(k.holes) | plan.stairs(f + 1)):
        return False
    room_bottom = plan.room_at(f, k.approach[0])
    return _connected_without(room_bottom.cells, plan.holes(f) | plan.stairs(f) | set(k.cells))


def _link_score(plan, k):
    """Flights along a wall, in passages, and away from doors score higher."""
    score = 0.0
    f = k.floor
    for c in k.cells:
        for side in SIDES:
            n = plan.neighbour(c, side)
            if n not in k.cells and (not plan.inside(n) or plan.room_at(f, n) is not plan.room_at(f, c)):
                score += 1.0
    for g, cells in ((f, k.approach), (f + 1, k.landing)):
        kind = plan.room_at(g, cells[0]).kind
        if kind in PASSAGES:
            score += 6.0
        elif kind in PRIVATE:
            score -= 6.0
        elif kind in NO_STAIRS:
            score -= 50.0
    return score


def add_link(plan, f, kind, rng):
    """Puts a link from storey f to f + 1 (the best of the places it fits), or returns None."""
    previous = next((k for k in plan.links if k.floor == f - 1), None)
    best, best_score = None, None
    for k in _candidates(plan, f, kind, rng, previous):
        stack = previous is not None and kind == "spiral" and previous.kind == "spiral"
        if not _link_fits(plan, k, stack):
            continue
        s = _link_score(plan, k) + rng.random() * 0.5
        if best is None or s > best_score:
            best, best_score = k, s
    if best is not None:
        plan.links.append(best)
    return best


# --------------------------------------------------------------------------- doors and windows

def _door_cells(plan, f, a, b):
    """(cell in a, side toward b) along the edge rooms a and b share, middle first."""
    out = []
    bad = plan.holes(f) | plan.stairs(f)
    for c in a.cells:
        for side in SIDES:
            n = plan.neighbour(c, side)
            if plan.room_at(f, n) is b and c not in bad and n not in bad:
                out.append((c, side))
    mid = ((a.rect[0] + a.rect[2]) / 2, (a.rect[1] + a.rect[3]) / 2)
    out.sort(key=lambda e: abs(e[0][0] + 0.5 - mid[0]) + abs(e[0][1] + 0.5 - mid[1]))
    return out


def connect(plan, f, rng, root, extra=0.25):
    """Doors on storey f: a tree from the root room to every other, then a few more."""
    rooms = plan.rooms_on(f)
    joined, todo = {root.id}, [root]
    pairs = []
    while todo:
        a = todo.pop(0)
        for b in rooms:
            if b.id in joined:
                continue
            edges = _door_cells(plan, f, a, b)
            if edges:
                pairs.append((a, b, edges))
                joined.add(b.id)
                todo.append(b)
    for a in rooms:
        for b in rooms:
            if a.id < b.id and not any({a, b} == {x, y} for x, y, _ in pairs) and rng.random() < extra:
                edges = _door_cells(plan, f, a, b)
                quiet = ("bedroom", "store") + tuple(SECRET | BARRED)
                if edges and a.kind not in quiet and b.kind not in quiet:
                    pairs.append((a, b, edges))
    for a, b, edges in pairs:
        c, side = edges[min(len(edges) - 1, rng.randrange(min(2, len(edges))))]
        door = {"floor": f, "cell": c, "side": side, "rooms": (a.id, b.id)}
        if a.kind in SECRET or b.kind in SECRET:
            door["kind"] = "secret"
        elif a.kind in BARRED or b.kind in BARRED:
            door["kind"] = "bars"
        plan.doors.append(door)
    return len(joined) == len(rooms)


def front_door(plan, rng, kinds=None, side="s"):
    """The way in: on the front (+z, or `side`) wall of the ground storey, in a
    room of one of `kinds` if it can, clear of the stairs."""
    f = plan.base
    bad = plan.reserved(f)
    edges = [(c, s) for c, s in plan.outer_edges() if s == side and c not in bad
             and plan.room_at(f, c).kind not in SECRET]
    if kinds:
        own = [e for e in edges if plan.room_at(f, e[0]).kind in kinds]
        edges = own or edges
    if not edges:
        edges = [(c, s) for c, s in plan.outer_edges() if c not in bad]
    mid = (plan.cols - 1) / 2 if side in "ns" else (plan.rows - 1) / 2
    edges.sort(key=lambda e: abs(e[0][0 if side in "ns" else 1] - mid) + rng.random() * 1.5)
    c, s = edges[0]
    room = plan.room_at(f, c)
    door = {"floor": f, "cell": c, "side": s, "rooms": (room.id, None)}
    if room.kind == "arcade":
        door["kind"] = "open"
    plan.doors.append(door)
    return room


def add_windows(plan, rng, chance=0.55, ground=0.45):
    """Windows on the outer walls (none below ground, on decks or in arcades)."""
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in plan.doors}
    for f in range(plan.base, len(plan.floors)):
        for c, s in plan.outer_edges():
            r = plan.room_at(f, c)
            if (f, c, s) in doors or r is None or r.kind in OPEN:
                continue
            if rng.random() < (ground if f == plan.base else chance):
                plan.windows.append((f, c, s))


# --------------------------------------------------------------------------- whole plans

def _rooms_for(layout, rect, rng, f, rooms):
    how, specs = layout
    if how == "single":
        rooms.append(Room(len(rooms), f, specs[0][0], rect))
    elif how == "corridor":
        corridor(rect, specs, rng, f, rooms)
    else:
        split(rect, specs, rng, f, rooms)


def storeys(program, floors=0):
    """(layouts, heights, base) of a program: its basements (deepest first), the
    storeys above ground (`floors` of them if given) and a deck on top."""
    layouts = list(program["floors"])
    n = floors or len(layouts)
    layouts = (layouts + [layouts[-1]] * n)[:n]
    heights = program.get("heights") or [program.get("height", 3.0)] * n
    heights = (list(heights) + [heights[-1]] * n)[:n]
    below = list(program.get("basements", ()))[::-1]
    deck = [("single", [("deck", 1)])] if program.get("deck") else []
    hb = program.get("basement_height", heights[0])
    return below + layouts + deck, [hb] * len(below) + heights + [2.0] * len(deck), len(below)


def generate(program, seed=0, name="plan", cols=0, rows=0, floors=0, tries=40):
    """A plan for a program (see the module docstring), the same for the same seed.
    cols, rows, floors override the program's (0: its own)."""
    for attempt in range(tries):
        rng = random.Random(f"plan-{name}-{seed}-{attempt}")
        (c0, c1), (r0, r1) = program["size"]
        w = cols or rng.randint(c0, c1)
        d = rows or rng.randint(r0, r1)
        layouts, heights, base = storeys(program, floors)
        p = Plan(w, d, heights, name, base=base)
        rooms = []
        for f, layout in enumerate(layouts):
            _rooms_for(layout, (0, 0, w, d), rng, f, rooms)
        p.rooms = rooms
        if fill(p, program, rng):
            return p
    raise ValueError(f"no plan for {name!r} (seed {seed}) after {tries} tries")


def fill(p, program, rng, entry=None):
    """Links, doors and windows for a plan whose rooms are laid out: True if
    every room can then be reached (an `entry` room skips the front door)."""
    n = len(p.floors)
    for f in range(n - 1):
        if add_link(p, f, program.get("link", "straight"), rng) is None:
            return False
    if entry is None:
        entry = front_door(p, rng, program.get("entry"), program.get("front", "s"))
    if not connect(p, p.base, rng, entry):
        return False
    for f in list(range(p.base + 1, n)) + list(range(p.base - 1, -1, -1)):
        if f > p.base:  # up from the ground: from where the stairs land
            root = p.room_at(f, next(k for k in p.links if k.floor == f - 1).landing[0])
        else:           # down: from the foot of the stairs up
            root = p.room_at(f, next(k for k in p.links if k.floor == f).approach[0])
        if not connect(p, f, rng, root):
            return False
    if not p.all_reachable():
        return False
    add_windows(p, rng, program.get("windows", 0.55), program.get("ground_windows", 0.45))
    return True
