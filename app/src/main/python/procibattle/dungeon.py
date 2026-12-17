"""Dungeon layouts: a grid of 2 m cells with rooms, corridors, doors,
stairs, props and traps, for the dungeon kit and for your own games.

    from procibattle import dungeon
    d = dungeon.generate("crypt", seed=3, size=32)
    print(d.ascii())
    json.dump(d.to_dict(), open("crypt.json", "w"))

Variants and how they are made:

  dungeon, crypt, prison   rooms joined by corridors (a spanning tree of the
                           rooms plus a few loops), 1 cell wide, with doors
  sewer                    rooms (cisterns, junctions) joined by 3 wide
                           tunnels with a channel of sludge down the middle
  cave                     cellular automata, the largest cave kept, split
                           into chambers; pools and chasms
  mine                     winding tunnels dug by walkers, with chambers

Cells are "#" solid rock, "." floor, "~" shallow water (walkable), "=" a
sludge channel, " " a chasm and "%" lava (neither walkable). x runs east and
y south; a cell's centre in metres is ((x + 0.5) * CELL, (y + 0.5) * CELL)
from the north-west corner. Directions are "n" (-y), "s", "e" (+x), "w".

Every room has a theme ("armory", "tomb", "lair"...) that decides its props.
Doors sit on the edge between a corridor cell and a room cell. Features are
props, traps, stairs and lights, each on a cell; wall features name the wall
they hang on. Blocking features are only placed where every walkable cell
stays reachable from the stairs, and never in front of a door.

Standard library only.
"""

import random
from collections import deque

CELL = 2.0
SOLID, FLOOR, WATER, CHANNEL, CHASM, LAVA = "#", ".", "~", "=", " ", "%"
WALKABLE = {FLOOR, WATER}
DIRS = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}
OPPOSITE = {"n": "s", "s": "n", "e": "w", "w": "e"}
VARIANTS = ["dungeon", "crypt", "prison", "sewer", "cave", "mine"]

# Room themes per variant (weights), and what each theme holds:
# [(feature, where, (lo, hi))], where is "wall" (hangs on a wall), "edge"
# (stands against a wall), "corner", "centre", "floor" (anywhere) or "grid"
# (rows across the room).
THEMES = {
    "dungeon": {"guard": 3, "storage": 3, "armory": 2, "barracks": 2, "prison": 1, "treasury": 1, "shrine": 1,
                "library": 1, "well": 1},
    "crypt": {"tomb": 4, "catacomb": 3, "ossuary": 2, "chapel": 2, "treasury": 1, "shrine": 1},
    "prison": {"cells": 4, "guard": 2, "interrogation": 1, "storage": 2, "barracks": 1, "warden": 1},
    "sewer": {"cistern": 3, "junction": 3, "storage": 1, "lair": 2},
    "cave": {"lair": 2, "grove": 2, "grotto": 2, "pool": 2, "camp": 1, "hoard": 1},
    "mine": {"chamber": 3, "vein": 3, "depot": 2, "collapse": 1, "camp": 1},
}
ROOM_FEATURES = {
    "throne": [("throne", "centre", (1, 1)), ("banner", "wall", (2, 4)), ("brazier", "corner", (2, 4)),
               ("pillar", "grid", (2, 4)), ("statue", "corner", (0, 2))],
    "guard": [("table", "centre", (1, 1)), ("chair", "floor", (1, 3)), ("weapon_rack", "edge", (0, 1)),
              ("barrel", "corner", (0, 2)), ("sconce", "wall", (1, 2))],
    "storage": [("crate", "corner", (2, 4)), ("barrel", "edge", (1, 4)), ("sacks", "edge", (1, 3)),
                ("cobweb", "corner", (0, 2)), ("sconce", "wall", (0, 1))],
    "armory": [("weapon_rack", "edge", (2, 4)), ("crate", "corner", (0, 2)), ("chest", "edge", (0, 1)),
               ("banner", "wall", (1, 2)), ("sconce", "wall", (1, 2))],
    "barracks": [("bed", "edge", (2, 5)), ("chest", "edge", (1, 2)), ("table", "centre", (0, 1)),
                 ("sconce", "wall", (1, 2))],
    "prison": [("cage", "corner", (1, 2)), ("chains", "wall", (2, 4)), ("bones", "floor", (1, 3)),
               ("bed", "edge", (0, 1))],
    "treasury": [("chest", "edge", (2, 4)), ("gold", "floor", (1, 3)), ("urn", "corner", (1, 3)),
                 ("statue", "corner", (0, 2)), ("pressure_plate", "floor", (0, 2)), ("brazier", "corner", (1, 2))],
    "shrine": [("altar", "centre", (1, 1)), ("candles", "floor", (2, 4)), ("statue", "corner", (0, 2)),
               ("rune", "centre", (0, 1)), ("banner", "wall", (0, 2))],
    "library": [("bookshelf", "edge", (3, 6)), ("table", "centre", (1, 1)), ("candles", "floor", (1, 2)),
                ("chair", "floor", (1, 2)), ("cobweb", "corner", (0, 2))],
    "well": [("well", "centre", (1, 1)), ("barrel", "edge", (1, 2)), ("sconce", "wall", (1, 2))],
    "tomb": [("sarcophagus", "grid", (1, 4)), ("candles", "floor", (1, 3)), ("cobweb", "corner", (1, 3)),
             ("urn", "corner", (0, 2))],
    "catacomb": [("coffin", "edge", (2, 5)), ("bones", "floor", (1, 3)), ("cobweb", "corner", (1, 3)),
                 ("candles", "floor", (0, 2))],
    "ossuary": [("bones", "floor", (2, 4)), ("urn", "edge", (1, 3)), ("cobweb", "corner", (1, 3)),
                ("skeleton", "edge", (0, 2))],
    "chapel": [("altar", "centre", (1, 1)), ("bench", "grid", (2, 4)), ("statue", "corner", (0, 2)),
               ("candles", "floor", (1, 3)), ("banner", "wall", (1, 2))],
    "cells": [("cell_bars", "grid", (1, 3)), ("bed", "edge", (1, 2)), ("chains", "wall", (1, 3)),
              ("bones", "floor", (0, 2))],
    "interrogation": [("table", "centre", (1, 1)), ("chains", "wall", (2, 3)), ("cage", "corner", (1, 1)),
                      ("brazier", "corner", (1, 1)), ("blood", "floor", (1, 2))],
    "warden": [("table", "centre", (1, 1)), ("chair", "floor", (1, 2)), ("bookshelf", "edge", (1, 2)),
               ("chest", "edge", (1, 1)), ("banner", "wall", (1, 1)), ("sconce", "wall", (1, 2))],
    "cistern": [("barrel", "corner", (0, 2)), ("grate", "floor", (1, 2)), ("sconce", "wall", (0, 1))],
    "junction": [("grate", "floor", (1, 2)), ("crate", "corner", (0, 2)), ("sconce", "wall", (0, 2))],
    "lair": [("bones", "floor", (2, 4)), ("nest", "centre", (1, 1)), ("chest", "corner", (0, 1)),
             ("blood", "floor", (0, 2))],
    "grove": [("mushrooms", "floor", (3, 6)), ("glowshrooms", "floor", (1, 3))],
    "grotto": [("crystals", "floor", (2, 5)), ("stalagmite", "floor", (1, 3))],
    "pool": [("stalagmite", "floor", (1, 2)), ("mushrooms", "floor", (0, 2))],  # and a pool in the middle
    "camp": [("campfire", "centre", (1, 1)), ("bedroll", "floor", (1, 3)), ("crate", "edge", (0, 2)),
             ("barrel", "edge", (0, 1))],
    "hoard": [("gold", "floor", (2, 4)), ("chest", "floor", (1, 2)), ("bones", "floor", (1, 2))],
    "chamber": [("crate", "corner", (1, 3)), ("barrel", "edge", (0, 2)), ("lantern", "floor", (1, 1))],
    "vein": [("crystals", "edge", (1, 3)), ("ore", "edge", (1, 3)), ("minecart", "floor", (0, 1))],
    "depot": [("minecart", "floor", (1, 2)), ("crate", "corner", (1, 3)), ("barrel", "edge", (1, 2)),
              ("table", "floor", (0, 1))],
    "collapse": [("rubble", "floor", (2, 4)), ("support", "floor", (0, 1))],
}
# features that stand in the way (the others can be walked over or hang on walls)
BLOCKING = {"table", "weapon_rack", "barrel", "crate", "sacks", "bed", "chest", "cage", "urn", "statue", "altar",
            "bookshelf", "well", "sarcophagus", "coffin", "bench", "cell_bars", "brazier", "skeleton", "nest",
            "campfire", "minecart", "stalagmite", "crystals", "ore", "rubble", "lantern", "chair", "throne",
            "pillar"}
WALL_FEATURES = {"sconce", "banner", "chains"}


class Room:
    def __init__(self, rid, x, y, w, h, theme=None, cells=None):
        self.id, self.x, self.y, self.w, self.h, self.theme = rid, x, y, w, h, theme
        self.cells = cells if cells is not None else [(i, j) for j in range(y, y + h) for i in range(x, x + w)]

    @property
    def centre(self):
        return min(self.cells, key=lambda c: (c[0] - self.x - (self.w - 1) / 2) ** 2 + (c[1] - self.y - (self.h - 1) / 2) ** 2)

    def to_dict(self):
        return {"id": self.id, "x": self.x, "y": self.y, "w": self.w, "h": self.h, "theme": self.theme,
                "cells": len(self.cells)}


class Dungeon:
    """A generated layout (see the module docstring)."""

    def __init__(self, variant, seed, width, height):
        self.variant, self.seed, self.width, self.height = variant, seed, width, height
        self.grid = [[SOLID] * width for _ in range(height)]
        self.region = [[-1] * width for _ in range(height)]  # room id, or -1 (corridor or rock)
        self.rooms = []
        self.doors = []  # {"cell": [x, y], "dir": side of the cell the door is on, "kind": ...}
        self.features = []  # {"cell": [x, y], "kind": ..., "wall": dir or None, "room": id or None}
        self.start = self.exit = None

    # ---- cells
    def inside(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def at(self, x, y):
        return self.grid[y][x] if self.inside(x, y) else SOLID

    def set(self, x, y, value):
        if 0 < x < self.width - 1 and 0 < y < self.height - 1:  # the border stays rock
            self.grid[y][x] = value

    def walkable(self, x, y):
        return self.at(x, y) in WALKABLE

    def open_cells(self):
        return [(x, y) for y in range(self.height) for x in range(self.width) if self.at(x, y) != SOLID]

    def blocked(self):
        return {tuple(f["cell"]) for f in self.features if f["kind"] in BLOCKING}

    def reachable(self, start, blocked=frozenset()):
        """Walkable cells reachable from start, around blocked cells."""
        seen = {start}
        todo = deque([start])
        while todo:
            x, y = todo.popleft()
            for dx, dy in DIRS.values():
                c = (x + dx, y + dy)
                if c not in seen and c not in blocked and self.walkable(*c):
                    seen.add(c)
                    todo.append(c)
        return seen

    def distances(self, start):
        dist = {start: 0}
        todo = deque([start])
        while todo:
            x, y = todo.popleft()
            for dx, dy in DIRS.values():
                c = (x + dx, y + dy)
                if c not in dist and self.walkable(*c):
                    dist[c] = dist[(x, y)] + 1
                    todo.append(c)
        return dist

    def walls(self, x, y):
        """Sides of an open cell that face solid rock."""
        return [d for d, (dx, dy) in DIRS.items() if self.at(x + dx, y + dy) == SOLID]

    def world(self, x, y):
        """A cell's centre in metres from the north-west corner: (x, z)."""
        return (x + 0.5) * CELL, (y + 0.5) * CELL

    # ---- output
    def ascii(self):
        """The map as text: rock, floors, water, doors (+), stairs (< >), blocking props (o), traps (^)."""
        rows = [list(r) for r in self.grid]
        for f in self.features:
            x, y = f["cell"]
            mark = {"stairs_up": "<", "stairs_down": ">", "spikes": "^", "pressure_plate": "^"}.get(f["kind"])
            if mark is None and f["kind"] in BLOCKING:
                mark = "o"
            if mark:
                rows[y][x] = mark
        for d in self.doors:
            x, y = d["cell"]
            rows[y][x] = "+" if d["kind"] != "secret" else "S"
        return "\n".join("".join(r) for r in rows)

    def to_dict(self):
        return {"format": "procibattle.dungeon/1", "variant": self.variant, "seed": self.seed,
                "cell": CELL, "width": self.width, "height": self.height,
                "grid": ["".join(r) for r in self.grid], "region": self.region,
                "rooms": [r.to_dict() for r in self.rooms], "doors": self.doors, "features": self.features,
                "start": list(self.start), "exit": list(self.exit)}


# --------------------------------------------------------------------------- generators

def _rooms_and_corridors(d, rng, room_min, room_max, tries, width, loops):
    """Rooms placed apart, joined by a spanning tree of L-shaped corridors plus loops."""
    W, H = d.width, d.height
    rects = []
    for _ in range(tries):
        w, h = rng.randint(room_min, room_max), rng.randint(room_min, room_max)
        if w + 4 > W or h + 4 > H:
            continue
        x, y = rng.randint(2, W - w - 2), rng.randint(2, H - h - 2)
        if all(x + w + 1 < ox or ox + ow + 1 < x or y + h + 1 < oy or oy + oh + 1 < y for ox, oy, ow, oh in rects):
            rects.append((x, y, w, h))
    for i, (x, y, w, h) in enumerate(rects):
        d.rooms.append(Room(i, x, y, w, h))
        for cx, cy in d.rooms[-1].cells:
            d.set(cx, cy, FLOOR)
            d.region[cy][cx] = i
    # a spanning tree (Prim) over the rooms, then some extra links for loops
    centres = [r.centre for r in d.rooms]
    if not centres:
        return [], []

    def dist(a, b):
        return abs(centres[a][0] - centres[b][0]) + abs(centres[a][1] - centres[b][1])

    linked = {0}
    edges = []
    while len(linked) < len(centres):
        a, b = min(((a, b) for a in linked for b in range(len(centres)) if b not in linked), key=lambda e: dist(*e))
        edges.append((a, b))
        linked.add(b)
    near = sorted((dist(a, b), a, b) for a in range(len(centres)) for b in range(a + 1, len(centres)))
    extra = [(a, b) for _, a, b in near[:len(centres) * 2] if (a, b) not in edges and (b, a) not in edges]
    rng.shuffle(extra)
    looped = extra[:int(round(len(centres) * loops))]
    middle = []
    for a, b in edges + looped:
        middle += _corridor(d, rng, centres[a], centres[b], width)
    return looped, middle


def _corridor(d, rng, a, b, width):
    (x0, y0), (x1, y1) = a, b
    path = []
    if rng.random() < 0.5:
        path += [(x, y0) for x in _span(x0, x1)] + [(x1, y) for y in _span(y0, y1)]
    else:
        path += [(x0, y) for y in _span(y0, y1)] + [(x, y1) for x in _span(x0, x1)]
    for x, y in path:
        for dx in range(width):
            for dy in range(width):
                if d.at(x + dx, y + dy) == SOLID:
                    d.set(x + dx, y + dy, FLOOR)
    return [(x + width // 2, y + width // 2) for x, y in path]  # the middle line


def _span(a, b):
    step = 1 if b >= a else -1
    return range(a, b + step, step)


def _doors(d, rng, kinds, looped_rooms=()):
    """A door wherever a 1-wide corridor meets a room: on the edge between them."""
    for y in range(d.height):
        for x in range(d.width):
            if d.region[y][x] != -1 or not d.walkable(x, y):
                continue
            for side, (dx, dy) in DIRS.items():
                room = d.region[y + dy][x + dx] if d.inside(x + dx, y + dy) else -1
                if room == -1 or d.at(x + dy, y + dx) != SOLID or d.at(x - dy, y - dx) != SOLID:
                    continue  # not a room, or not a narrow doorway (rock on both sides)
                kind = rng.choices(list(kinds), list(kinds.values()))[0]
                if room in looped_rooms and rng.random() < 0.35:
                    kind = "secret"
                d.doors.append({"cell": [x, y], "dir": side, "kind": kind, "room": room})
                break


def _cave(d, rng, fill, steps):
    """Cellular automata caves; the largest cave is kept."""
    W, H = d.width, d.height
    cells = [[SOLID if x in (0, W - 1) or y in (0, H - 1) or rng.random() < fill else FLOOR
              for x in range(W)] for y in range(H)]
    for step in range(steps):
        nxt = [row[:] for row in cells]
        for y in range(1, H - 1):
            for x in range(1, W - 1):
                walls = sum(cells[y + j][x + i] == SOLID for j in (-1, 0, 1) for i in (-1, 0, 1) if i or j)
                # the 4-5 rule; the first steps also fill wide open spaces with pillars of rock
                nxt[y][x] = SOLID if walls >= 5 or (step < 2 and walls <= 1) else FLOOR
        cells = nxt
    d.grid = cells
    _keep_largest(d)


def _keep_largest(d):
    open_ = set(d.open_cells())
    best = set()
    while open_:
        c = open_.pop()
        part = d.reachable(c)
        open_ -= part
        if len(part) > len(best):
            best = part
    for x, y in d.open_cells():
        if (x, y) not in best:
            d.grid[y][x] = SOLID


def _mine(d, rng, walkers, length):
    """Tunnels dug by walkers that keep their heading, opening chambers as they go."""
    W, H = d.width, d.height
    chambers = []
    start = (W // 2, H // 2)
    for k in range(walkers):
        x, y = start if k == 0 or not chambers else rng.choice(chambers)
        heading = rng.choice(list(DIRS.values()))
        for step in range(length):
            d.set(x, y, FLOOR)
            if rng.random() < 0.12:
                heading = rng.choice(list(DIRS.values()))
            nx, ny = x + heading[0], y + heading[1]
            if not (2 <= nx < W - 2 and 2 <= ny < H - 2):
                heading = (-heading[0], -heading[1])
                continue
            x, y = nx, ny
            if step and step % 15 == 0:
                w, h = rng.randint(3, 5), rng.randint(3, 5)
                cx, cy = min(max(x - w // 2, 2), W - w - 2), min(max(y - h // 2, 2), H - h - 2)
                chambers.append((x, y))
                for j in range(cy, cy + h):
                    for i in range(cx, cx + w):
                        d.set(i, j, FLOOR)


def _chambers(d, rng, count):
    """Split open ground into chambers: farthest-point seeds, each cell joining its nearest seed."""
    cells = d.open_cells()
    if not cells:
        return
    seeds = [rng.choice(cells)]
    dist = d.distances(seeds[0])
    while len(seeds) < count:
        far = max(cells, key=lambda c: dist.get(c, -1))
        if dist.get(far, 0) < 6:
            break
        seeds.append(far)
        for c, v in d.distances(far).items():
            dist[c] = min(dist.get(c, v), v)
    owner = {}
    todo = deque()
    for i, s in enumerate(seeds):
        owner[s] = i
        todo.append(s)
    while todo:
        x, y = todo.popleft()
        for dx, dy in DIRS.values():
            c = (x + dx, y + dy)
            if c not in owner and d.at(*c) != SOLID:
                owner[c] = owner[(x, y)]
                todo.append(c)
    for i in range(len(seeds)):
        mine = [c for c, o in owner.items() if o == i]
        xs, ys = [c[0] for c in mine], [c[1] for c in mine]
        room = Room(i, min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1, cells=mine)
        d.rooms.append(room)
        for x, y in mine:
            d.region[y][x] = i


def _blobs(d, rng, value, count, radius, keep_connected=True):
    """Pools of water, chasms or lava inside open ground, keeping it in one piece."""
    cells = d.open_cells()
    for _ in range(count):
        if not cells:
            return
        cx, cy = rng.choice(cells)
        r = rng.uniform(radius * 0.6, radius)
        blob = [(x, y) for x, y in cells if (x - cx) ** 2 + (y - cy) ** 2 <= r * r and d.at(x, y) == FLOOR
                and not any(s and abs(x - s[0]) <= 1 and abs(y - s[1]) <= 1 for s in (d.start, d.exit))]
        old = {c: d.at(*c) for c in blob}
        for x, y in blob:
            d.grid[y][x] = value
        if keep_connected and value not in WALKABLE:
            rest = [c for c in d.open_cells() if d.walkable(*c)]
            if not rest or len(d.reachable(rest[0])) != len(rest):
                for (x, y), v in old.items():
                    d.grid[y][x] = v


# --------------------------------------------------------------------------- features

def _place(d, rng, kind, cell, room=None, wall=None, reserved=()):
    """Add a feature unless it would cut the map apart or stand in a doorway."""
    if cell in reserved:
        return False
    if any(tuple(f["cell"]) == cell and (f["wall"] is None) == (wall is None) and
           (wall is None or f["wall"] == wall) for f in d.features):
        return False
    if kind in BLOCKING:
        blocked = d.blocked() | {cell}
        start = d.start if d.start not in blocked else None
        walk = [c for c in d.open_cells() if d.walkable(*c) and c not in blocked]
        if start is None or len(d.reachable(start, blocked)) != len(walk):
            return False
    d.features.append({"cell": list(cell), "kind": kind, "wall": wall, "room": room})
    return True


def _spots(d, room, where, rng):
    """Candidate (cell, wall) spots in a room for a placement rule."""
    cells = [c for c in room.cells if d.at(*c) == FLOOR]
    if where == "wall":
        out = [(c, w) for c in cells for w in d.walls(*c)]
    elif where == "edge":
        out = [(c, None) for c in cells if d.walls(*c)]
    elif where == "corner":
        out = [(c, None) for c in cells if len(d.walls(*c)) >= 2]
    elif where == "centre":
        cx, cy = room.centre
        out = [(c, None) for c in sorted(cells, key=lambda c: (c[0] - cx) ** 2 + (c[1] - cy) ** 2)[:3]]
        return out
    elif where == "grid":  # every other cell, in rows away from the walls
        out = [(c, None) for c in cells if not d.walls(*c) and (c[0] - room.x) % 2 == 1 and (c[1] - room.y) % 2 == 1]
    else:
        out = [(c, None) for c in cells]
    rng.shuffle(out)
    return out


def _furnish(d, rng, density, traps):
    reserved = set()
    for door in d.doors:  # keep doorways and the cells either side of them clear
        x, y = door["cell"]
        dx, dy = DIRS[door["dir"]]
        reserved |= {(x, y), (x + dx, y + dy), (x - dx, y - dy)}
    reserved |= {d.start, d.exit}
    for room in d.rooms:
        for kind, where, (lo, hi) in ROOM_FEATURES.get(room.theme, []):
            want = int(round(rng.randint(lo, hi) * density))
            placed = 0
            for cell, wall in _spots(d, room, where, rng):
                if placed >= want:
                    break
                if _place(d, rng, kind, cell, room.id, wall, reserved):
                    placed += 1
    # corridors: torches on the walls now and then, traps in the floor
    def tunnel(x, y):  # caves and mines are all chambers: their corridors are the 1 wide passages
        return set(d.walls(x, y)) in ({"n", "s"}, {"e", "w"}) if d.variant in ("cave", "mine") else d.region[y][x] == -1
    corridor = [(x, y) for y in range(d.height) for x in range(d.width)
                if tunnel(x, y) and d.at(x, y) == FLOOR and (x, y) not in reserved]
    rng.shuffle(corridor)
    lit = d.variant not in ("cave",)
    for i, c in enumerate(corridor):
        walls = d.walls(*c)
        if lit and walls and i % 5 == 0:
            _place(d, rng, "sconce", c, None, rng.choice(walls), reserved)
        elif d.variant == "mine" and len(walls) == 2 and set(walls) in ({"n", "s"}, {"e", "w"}) and i % 4 == 1:
            _place(d, rng, "support", c, None, None, reserved)
        elif rng.random() < traps:
            _place(d, rng, rng.choice(["spikes", "pressure_plate"]), c, None, None, reserved)
    if d.variant == "mine":  # rails down the tunnels
        for c in corridor:
            walls = set(d.walls(*c))
            if walls in ({"n", "s"}, {"e", "w"}) and not any(tuple(f["cell"]) == c for f in d.features):
                d.features.append({"cell": list(c), "kind": "rails", "wall": "n" if walls == {"e", "w"} else "e",
                                   "room": None})


def _themes(d, rng):
    weights = THEMES[d.variant]
    names, w = list(weights), list(weights.values())
    for room in d.rooms:
        room.theme = rng.choices(names, w)[0]
    if d.variant == "dungeon" and len(d.rooms) > 3:  # the biggest room is the throne room
        max(d.rooms, key=lambda r: len(r.cells)).theme = "throne"


def _stairs(d, rng):
    rooms = [r for r in d.rooms if r.cells]
    first = min(rooms, key=lambda r: (len(r.cells), rng.random()))
    d.start = first.centre
    dist = d.distances(d.start)
    far = max((r for r in rooms if r is not first), key=lambda r: dist.get(r.centre, -1), default=first)
    d.exit = max(far.cells, key=lambda c: dist.get(c, -1)) if far is first else far.centre
    d.features.append({"cell": list(d.start), "kind": "stairs_up", "wall": None, "room": first.id})
    d.features.append({"cell": list(d.exit), "kind": "stairs_down", "wall": None, "room": far.id})


# --------------------------------------------------------------------------- entry point

DOOR_KINDS = {
    "dungeon": {"wood": 5, "iron": 2, "portcullis": 1, "arch": 2},
    "crypt": {"arch": 4, "iron": 2, "bars": 1, "wood": 1},
    "prison": {"bars": 4, "iron": 3, "wood": 1},
}  # sewer tunnels are 3 wide and caves and mines have no narrow doorways: no doors there


def generate(variant="dungeon", seed=0, size=32, rooms=None, density=1.0, traps=0.04, loops=0.3):
    """A Dungeon of size x size cells (2 m each). rooms: how many rooms (or
    chambers) to aim for (by default from the size); density scales the
    props; traps is the chance of a trap on a corridor cell; loops the share
    of extra corridors that make circuits."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown dungeon variant {variant!r}: use one of {VARIANTS}")
    size = max(16, int(size))
    rng = random.Random(f"dungeon-{variant}-{seed}-{size}")
    d = Dungeon(variant, seed, size, size)
    target = rooms or max(4, size * size // 110)
    looped, middle = (), []
    if variant in ("dungeon", "crypt", "prison"):
        small, big = {"dungeon": (4, 8), "crypt": (3, 7), "prison": (3, 7)}[variant]
        looped, middle = _rooms_and_corridors(d, rng, small, big, target * 12, 1, loops)
    elif variant == "sewer":  # 3 wide: a walkway each side of the channel
        looped, middle = _rooms_and_corridors(d, rng, 4, 7, target * 10, 3, loops + 0.2)
    elif variant == "cave":
        _cave(d, rng, 0.47, 5)
    else:
        _mine(d, rng, 2 + size // 16, size * 2)
    if variant in ("cave", "mine"):
        _chambers(d, rng, target)
    if not d.rooms or len(d.open_cells()) < 8:  # nothing usable came out: try another seed
        return generate(variant, f"{seed}+", size, rooms, density, traps, loops)
    _themes(d, rng)
    if variant in DOOR_KINDS:
        _doors(d, rng, DOOR_KINDS[variant], {r for e in looped for r in e})
    _stairs(d, rng)
    if variant == "sewer":  # a sludge channel down the middle of the tunnels, bridged where needed
        for x, y in middle:
            if d.region[y][x] == -1 and d.at(x, y) == FLOOR and not d.walls(x, y):
                d.grid[y][x] = CHANNEL
        _reconnect(d)
    elif variant == "cave":
        _blobs(d, rng, WATER, max(1, size // 16), 2.5)
        _blobs(d, rng, CHASM, max(1, size // 20), 2.0)
    elif variant == "mine":
        _blobs(d, rng, CHASM, max(0, size // 32), 1.6)
    for room in d.rooms:  # pools in cisterns and pool rooms
        if room.theme in ("cistern", "pool"):
            cx, cy = room.centre
            for x, y in room.cells:
                if (x - cx) ** 2 + (y - cy) ** 2 <= 2 and (x, y) not in (d.start, d.exit) and not d.walls(x, y):
                    d.grid[y][x] = WATER
    _furnish(d, rng, density, traps)
    return d


def _reconnect(d):
    """Bridge channel cells until every walkable cell can be reached from the stairs."""
    while True:
        walk = {c for c in d.open_cells() if d.walkable(*c)}
        seen = d.reachable(d.start)
        if seen >= walk:
            return
        channel = sorted(c for c in d.open_cells() if d.at(*c) == CHANNEL)

        def touches(c, cells):
            return any((c[0] + dx, c[1] + dy) in cells for dx, dy in DIRS.values())
        # best a cell between the reached part and the rest; else one next to the reached part
        x, y = next((c for c in channel if touches(c, seen) and touches(c, walk - seen)),
                    next(c for c in channel if touches(c, seen)))
        d.grid[y][x] = FLOOR
        d.features.append({"cell": [x, y], "kind": "bridge", "wall": None, "room": None})


THEME_VARIANT = {t: v for v in VARIANTS for t in THEMES[v]}
THEME_VARIANT["throne"] = "dungeon"


def single_room(theme="guard", width=6, depth=5, seed=0, density=1.0):
    """One furnished room of a theme, width x depth cells, with rock round it,
    a doorway in the middle of its south wall and one cell of corridor outside."""
    if theme not in ROOM_FEATURES:
        raise ValueError(f"unknown room theme {theme!r}: use one of {sorted(ROOM_FEATURES)}")
    width, depth = max(2, int(width)), max(2, int(depth))
    d = Dungeon(THEME_VARIANT[theme], seed, width + 2, depth + 3)
    rng = random.Random(f"room-{theme}-{seed}-{width}-{depth}")
    room = Room(0, 1, 1, width, depth, theme)
    for x, y in room.cells:
        d.grid[y][x] = FLOOR
        d.region[y][x] = 0
    d.rooms.append(room)
    door = (1 + width // 2, depth)  # the room's middle cell on its south wall
    d.grid[depth + 1][door[0]] = FLOOR  # the corridor outside
    d.doors.append({"cell": [door[0], depth + 1], "dir": "n", "kind": "arch", "room": 0})
    d.start, d.exit = door, (door[0], depth + 1)
    if theme in ("cistern", "pool"):
        cx, cy = room.centre
        for x, y in room.cells:
            if (x - cx) ** 2 + (y - cy) ** 2 <= 2 and not d.walls(x, y):
                d.grid[y][x] = WATER
    _furnish(d, rng, density, 0.0)
    return d
