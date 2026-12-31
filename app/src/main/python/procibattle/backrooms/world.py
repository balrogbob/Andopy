"""A place without end, made in pieces round whoever walks in it, that shifts behind their backs.

    w = World("yellow", seed=7, clock=lambda: hours, period=3.0)
    w.walk([(x, z)])                    # where the players are: decides what stands and what's let go
    w.plan(cx, cz)                      # a standing chunk's plan: which cells are solid, its lamps, what's in it
    w.solid(x, z), w.floor(x, z)        # what's at a place, in metres

A chunk is N by N cells of CELL metres. What's in it follows from numbers alone: the level, the seed in force when it
was made (the seed, and one more for every period that has gone by on the clock: its shift), where it is, what it was
asked to hold (its recipe, a small dict: that's all a host has to send, or a base to save). Chunks farther than KEEP
from everybody are let go; made again after the clock has moved on, they're another place.

What two chunks share is an Edge: the line of cells between them, with its own shift. It stands for as long as either
of them does, so that a new chunk always meets an old one's openings; and inside a chunk every opening is joined to
every other. So nobody is ever sealed in, whatever was made when.

An anchor pins the chunks about it: they stay, whoever goes how far, until it's taken up again.
"""
import math
import threading
from collections import deque

import numpy as np

from ..noise import rng_for

CELL, N = 0.6, 32                       # metres, and cells a side of a chunk
MAKE, KEEP = 3, 5                       # plans are made this many chunks round a player, and kept this many
SOUTH, EAST = (0, 1), (1, 0)
SIDES = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPEN, WALL, GHOST = 0, 1, 2             # what a cell is: a GHOST looks like a wall and isn't


class Edge:
    """The line of cells between two chunks: on an x edge (axis 0) those with x = 0 of the one to the east, on a z edge
    those with z = 0 of the one to the south. open: which of them are; floor and top: how high they are there."""

    def __init__(self, level, key, seed):
        self.axis, self.cx, self.cz = key
        self.open = np.zeros(N, bool)
        self.floor, self.top = np.full(N, level.ground, np.float32), np.full(N, level.height, np.float32)
        self.data, self.seed = {}, seed
        rng = rng_for("backrooms-edge", level.name, seed, *key)
        level.edge(self, rng)
        self.open[0] = False
        if not self.open.any() and not self.data.get("shut"):
            self.open[N // 2 - 1:N // 2 + 1] = True


class Plan:
    """What's in a chunk. Arrays are [x, z]."""

    def __init__(self, world, at, recipe):
        self.world, self.level = world, world.level
        (self.cx, self.cz), self.recipe = at, recipe
        self.special, self.toward = recipe.get("special"), recipe.get("toward")
        self.what = np.zeros((N, N), np.uint8)          # OPEN, WALL or GHOST
        self.low = np.zeros((N, N), bool)               # something stands there that can be seen over
        self.shut = np.zeros((N, N), bool)              # a gate or the like bars the way, till it's opened
        self.blind = np.zeros((N, N), bool)             # and that's a door, which can't be seen through either
        self.floor = np.full((N, N), self.level.ground, np.float32)
        self.top = np.full((N, N), self.level.height, np.float32)
        self.look = np.zeros((N, N), np.uint8)          # a mark for the level's own use: which paper, which floor
        self.lamps = []                                 # (x, y, z, r, g, b, reach, flicker) in metres from its corner
        self.spots = []                                 # what's in it that can be used: dicts with kind, x, y, z, yaw
        self.marks = []                                 # what's laid on its walls and floors
        self.data = {}
        self.edges = {(-1, 0): world.edge(0, *at), (0, -1): world.edge(1, *at),
                      (1, 0): world.edge(0, self.cx + 1, self.cz), (0, 1): world.edge(1, self.cx, self.cz + 1)}
        seed = world.seed + recipe["shift"]
        rng = rng_for("backrooms-chunk", self.level.name, seed, *at)
        self.level.lay(self, rng)
        self._borders()
        self._join(rng)
        self.level.furnish(self, rng_for("backrooms-things", self.level.name, seed, *at, str(self.special)))

    @property
    def corner(self):
        """Where its corner is, in metres."""
        return self.cx * N * self.world.cell, self.cz * N * self.world.cell

    def _borders(self):
        w, n = self.edges[-1, 0], self.edges[0, -1]
        self.what[0, :], self.what[:, 0] = ~w.open, ~n.open
        self.floor[0, :], self.top[0, :] = w.floor, w.top
        self.floor[:, 0], self.top[:, 0] = n.floor, n.top
        self.what[0, 0] = WALL
        e, s = self.edges[1, 0], self.edges[0, 1]
        deep = 2                                         # what's behind an opening is open too, and level with it
        for edge, at in ((w, lambda k, i: (k + 1, i)), (e, lambda k, i: (N - 1 - k, i)),
                         (n, lambda k, i: (i, k + 1)), (s, lambda k, i: (i, N - 1 - k))):
            for i in np.flatnonzero(edge.open):
                for k in range(deep):
                    x, z = at(k, i)
                    self.what[x, z] = OPEN
                    if k == 0:
                        self.floor[x, z], self.top[x, z] = edge.floor[i], max(self.top[x, z], edge.top[i])

    def parts(self):
        """(which connected part each open cell is of (0: solid), how many there are)."""
        free, part, n = self.what == OPEN, np.zeros((N, N), np.int32), 0
        for x, z in zip(*np.nonzero(free)):
            if part[x, z]:
                continue
            n += 1
            part[x, z] = n
            todo = [(x, z)]
            while todo:
                a, b = todo.pop()
                for i, j in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                    if 0 <= i < N and 0 <= j < N and free[i, j] and not part[i, j]:
                        part[i, j] = n
                        todo.append((i, j))
        return part, n

    def _join(self, rng):
        """Cuts through until every open cell can be reached from every other; tiny pockets are filled in."""
        while True:
            part, n = self.parts()
            if n <= 1:
                return
            sizes = np.bincount(part.ravel(), minlength=n + 1)[1:]
            opens = np.zeros(n + 1, bool)
            for (dx, dz), e in self.edges.items():
                line = (part[0 if dx < 0 else N - 1, :] if dx else part[:, 0 if dz < 0 else N - 1])
                opens[line[e.open]] = True
            for k in range(1, n + 1):
                if sizes[k - 1] < 12 and not opens[k]:
                    self.what[part == k] = WALL
            keep = [k for k in range(1, n + 1) if sizes[k - 1] >= 12 or opens[k]]
            if len(keep) <= 1:
                return
            start = min(keep, key=lambda k: sizes[k - 1])
            came, todo, hit = {}, deque(), None
            for x, z in zip(*np.nonzero(part == start)):
                came[int(x), int(z)] = None
                todo.append((int(x), int(z)))
            while todo and hit is None:
                a, b = todo.popleft()
                for i, j in ((a + 1, b), (a, b + 1), (a - 1, b), (a, b - 1)):
                    if not (0 <= i < N and 0 <= j < N) or (i, j) in came:
                        continue
                    if (i == 0 or j == 0) and self.what[i, j] != OPEN:   # the shared lines aren't ours to cut
                        continue
                    came[i, j] = (a, b)
                    if part[i, j] and part[i, j] != start and part[i, j] in keep:
                        hit = (i, j)
                        break
                    todo.append((i, j))
            wide = self.level.lane
            floor = self.floor[hit]
            while hit is not None:
                a, b = hit
                for i in range(wide):
                    for j in range(wide):
                        x, z = min(N - 1, max(1, a + i)), min(N - 1, max(1, b + j))
                        if self.what[x, z] != OPEN and (a, b) == (x, z) or self.what[x, z] == WALL and x < N - 1 \
                                and z < N - 1:
                            self.what[x, z], self.floor[x, z] = OPEN, floor
                hit = came[hit]

    # -- what a level puts in -----------------------------------------------------------------------------------------
    def fill(self, x0, z0, x1, z1, what=WALL):
        """Cells x0 to x1 and z0 to z1, the last ones not."""
        self.what[max(0, x0):max(0, x1), max(0, z0):max(0, z1)] = what

    def free(self, x, z):
        return 0 <= x < N and 0 <= z < N and self.what[x, z] == OPEN and not self.low[x, z]

    def block(self, x, z):
        """Stands something in an open cell, if everybody can still get everywhere: True if it did."""
        if not (1 < x < N - 2 and 1 < z < N - 2) or not self.free(x, z):
            return False
        ring = [self.free(x + i, z + j) for i, j in ((-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1),
                                                     (-1, 0))]
        if sum(ring[k] != ring[k - 1] for k in range(8)) > 2:
            return False
        self.low[x, z] = True
        return True

    def bar(self, x0, z0, x1, z1):
        """Shuts a few open cells off, if there's another way round: True if it did."""
        part = np.s_[x0:x1, z0:z1]
        if (self.what[part] != OPEN).any() or self.low[part].any():
            return False
        was = self.what.copy()
        self.what[part] = WALL
        apart = self.parts()[1] > 1
        self.what[:] = was
        if not apart:
            self.shut[part] = True
        return not apart

    def walls(self, clear=1, high=None):
        """Open cells by a wall: [(x, z, dx, dz)], the wall being towards (dx, dz). clear: how many cells of wall there
        have to be to either side of it, and of floor before them."""
        out = []
        wall, free = self.what == WALL, (self.what == OPEN) & ~self.low
        for dx, dz in SIDES:
            for x in range(2, N - 2):
                for z in range(2, N - 2):
                    if free[x, z] and wall[x + dx, z + dz] and (high is None or self.top[x, z] >= high):
                        ok = True
                        for k in range(-clear, clear + 1):
                            i, j = x + k * abs(dz), z + k * abs(dx)
                            if not (0 < i < N - 1 and 0 < j < N - 1) or not free[i, j] or not wall[i + dx, j + dz]:
                                ok = False
                                break
                        if ok:
                            out.append((x, z, dx, dz))
        return out

    def middle(self, x, z):
        """The middle of a cell, in metres from the chunk's corner."""
        c = self.world.cell
        return (x + 0.5) * c, (z + 0.5) * c

    def spot(self, kind, x, y, z, yaw=0.0, **more):
        """Something that can be used, at a place in metres from the chunk's corner."""
        s = {"kind": kind, "id": len(self.spots), "x": float(x), "y": float(y), "z": float(z), "yaw": float(yaw),
             **more}
        self.spots.append(s)
        return s

    def lamp(self, x, y, z, colour, reach=7.0, flicker=0.0):
        self.lamps.append((x, y, z, *colour, reach, flicker))


class World:
    """See the module's doc."""

    def __init__(self, level, seed=1, clock=None, period=3.0, cell=CELL, luck=0.0, size=4,
                 ways=("funrooms", "poolrooms", "street"),
                 **tune):
        from . import level as find
        self.level = find(level)
        self.seed, self.cell = int(seed), float(cell)
        self.clock, self.period = clock or (lambda: 0.0), float(period)
        self.luck, self.size, self.ways = float(luck), int(size), tuple(ways)
        self.tune = {"light": 1.0, "items": 1.0, "power": False, **tune}
        self.recipes, self.edge_shifts = {}, {}          # what stands
        self.anchors = []                                # [{"x", "z", "reach"}]
        self.goals = []                                  # [{"kind", "at": (cx, cz)}]: what's been asked for
        self.walked = []                                 # the chunks the first player has been in, in turn
        self.version = {}                                # (cx, cz): how often it has been remade
        self.on_recipe = None                            # called with (at, recipe) for each decided: a host sends these
        self._plans, self._edges, self._lock = {}, {}, threading.RLock()

    # -- time ---------------------------------------------------------------------------------------------------------
    @property
    def shift(self):
        """How many whole periods have gone by."""
        return int(self.clock() // self.period) if self.period > 0 else 0

    # -- what stands --------------------------------------------------------------------------------------------------
    def at(self, x, z):
        """The chunk a place is in."""
        s = N * self.cell
        return math.floor(x / s), math.floor(z / s)

    def walk(self, players):
        """Tells it where everybody is. Gives the chunks that are new and those that are gone."""
        here = [self.at(x, z) for x, z in players]
        if not self.walked or self.walked[-1] != here[0]:
            self.walked = (self.walked + [here[0]])[-200:]
        near = sorted({(x + i, z + j) for x, z in here for i in range(-MAKE, MAKE + 1)
                       for j in range(-MAKE, MAKE + 1)} |
                      set(self.pinned()), key=lambda c: (min(max(abs(c[0] - x), abs(c[1] - z)) for x, z in here), c))
        new = [c for c in near if c not in self.recipes]
        for c in new:
            self.accept(c, self.decide(c))
        gone = [c for c in self.recipes if c not in near
                and all(max(abs(c[0] - x), abs(c[1] - z)) > KEEP for x, z in here)]
        for c in gone:
            self.drop(c)
        return new, gone

    def decide(self, at):
        """What a chunk will be: a small dict of numbers and words."""
        shift, special = self.shift, None
        for g in self.goals:
            if g["at"] == at:
                special = g["kind"]
        if special is None and self.ways and self.luck > 0 and max(map(abs, at)) > 1:
            rng = rng_for("backrooms-luck", self.level.name, self.seed + shift, *at)
            if rng.random() < self.luck * len(self.ways):         # (luck: how likely each of them is)
                special = self.ways[int(rng.integers(len(self.ways)))]
        r = {"shift": shift, "special": special, "toward": list(self.goals[0]["at"]) if self.goals else None}
        r["edges"] = [self.edge_shifts.get(k, shift) for k in self._keys(at)]
        return r

    @staticmethod
    def _keys(at):
        """The four edges of a chunk: west, north, east, south."""
        x, z = at
        return (0, x, z), (1, x, z), (0, x + 1, z), (1, x, z + 1)

    def accept(self, at, recipe):
        """Stands a chunk up from its recipe: one this world decided, one a host sent, or one a base has kept."""
        with self._lock:
            for key, shift in zip(self._keys(at), recipe["edges"]):
                self.edge_shifts.setdefault(key, shift)
            recipe["edges"] = [self.edge_shifts[k] for k in self._keys(at)]
            self.recipes[at] = recipe
            self.version[at] = self.version.get(at, 0) + 1
            self._plans.pop(at, None)
        if self.on_recipe:
            self.on_recipe(at, recipe)

    def drop(self, at):
        with self._lock:
            self.recipes.pop(at, None)
            self._plans.pop(at, None)
            self.version.pop(at, None)
            for (x, z), key in zip(((-1, 0), (0, -1), (1, 0), (0, 1)), self._keys(at)):
                if (at[0] + x, at[1] + z) not in self.recipes:
                    self.edge_shifts.pop(key, None)
                    self._edges.pop(key, None)

    def edge(self, axis, cx, cz):
        key = (axis, cx, cz)
        with self._lock:
            if key not in self._edges:
                self._edges[key] = Edge(self.level, key, self.seed + self.edge_shifts.get(key, self.shift))
            return self._edges[key]

    def plan(self, cx, cz):
        """A standing chunk's plan (None if it doesn't stand)."""
        with self._lock:
            p = self._plans.get((cx, cz))
            if p is None and (cx, cz) in self.recipes:
                p = self._plans[cx, cz] = Plan(self, (cx, cz), self.recipes[cx, cz])
            return p

    # -- what's asked for ---------------------------------------------------------------------------------------------
    def ask(self, kind, far=None, meshed=()):
        """Puts something (an exit, a valve) where it will be found: `far` chunks on, the way the player's been going.
        meshed: chunks that are being shown, which are never touched. Gives where, as a chunk."""
        far = self.size if far is None else far
        n = len(self.walked)
        rng = rng_for("backrooms-goal", self.level.name, self.seed + self.shift, kind, n,
                      *(self.walked[-1] if n else (0, 0)))
        here = self.walked[-1] if n else (0, 0)
        a = rng.uniform(0, 2 * math.pi)
        if n > 3:
            before = self.walked[max(0, n - 5)]
            if before != here:
                a = math.atan2(here[1] - before[1], here[0] - before[0]) + rng.uniform(-0.7, 0.7)
        held = {g["at"] for g in self.goals} | set(meshed) | set(self.pinned()) | {here}
        for k in range(200):
            r = max(1, far) + k * 0.25
            c = (here[0] + round(math.cos(a) * r), here[1] + round(math.sin(a) * r))
            a += 0.35
            if c not in held and not (c in self.recipes and max(abs(c[0] - here[0]), abs(c[1] - here[1])) < 3):
                break
        self.goals.append({"kind": kind, "at": c})
        if c in self.recipes:                            # it stands, out of sight: made again with that in it
            self.remake(c)
        return c

    def remake(self, at):
        old = self.recipes[at]
        self.accept(at, {**self.decide(at), "edges": old["edges"]})

    def done(self, kind, at):
        """Something asked for has been used, or isn't wanted any more."""
        self.goals = [g for g in self.goals if (g["kind"], g["at"]) != (kind, tuple(at))]

    def lost(self, far=None):
        """Lets go of what's been asked for and left far behind; gives what it was."""
        far = (self.size + 5) if far is None else far
        here = self.walked[-1]
        out = [g for g in self.goals if max(abs(g["at"][0] - here[0]), abs(g["at"][1] - here[1])) > far]
        self.goals = [g for g in self.goals if g not in out]
        return out

    # -- bases --------------------------------------------------------------------------------------------------------
    def pinned(self, anchor=None):
        out = set()
        for a in self.anchors if anchor is None else [anchor]:
            x, z = self.at(a["x"], a["z"])
            out |= {(x + i, z + j) for i in range(-a["reach"], a["reach"] + 1)
                    for j in range(-a["reach"], a["reach"] + 1)}
        return out

    def anchor(self, x, z, reach=1):
        """Makes what's round a place stay as it is."""
        a = {"x": float(x), "z": float(z), "reach": int(reach)}
        self.anchors.append(a)
        for c in sorted(self.pinned(a)):
            if c not in self.recipes:
                self.accept(c, self.decide(c))
        return a

    def lift(self, anchor):
        self.anchors.remove(anchor)

    def base(self, anchor):
        """What has to be kept to make a base again: plain numbers."""
        return {**anchor, "chunks": [[x, z, dict(self.recipes[x, z])] for x, z in sorted(self.pinned(anchor))]}

    def rebuild(self, base):
        """Stands a base up again from what base() gave."""
        for x, z, recipe in base["chunks"]:
            self.accept((x, z), dict(recipe))
        self.anchors.append({k: base[k] for k in ("x", "z", "reach")})
        return self.anchors[-1]

    # -- what's at a place --------------------------------------------------------------------------------------------
    def cell_at(self, x, z):
        """(plan, i, j) of the cell a place is in; the plan is None where nothing stands."""
        i, j = math.floor(x / self.cell), math.floor(z / self.cell)
        return self.plan(i // N, j // N), i % N, j % N

    def solid(self, x, z, low=True):
        """Whether a place can't be stood in (low: things that can be seen over count)."""
        p, i, j = self.cell_at(x, z)
        return p is None or p.what[i, j] == WALL or bool(low and (p.low[i, j] or p.shut[i, j]))

    def near(self, x, z, far):
        """[(the chunk, a spot, where it is in the world)] of what's within so many metres."""
        s, out = N * self.cell, []
        for a in range(math.floor((x - far) / s), math.floor((x + far) / s) + 1):
            for b in range(math.floor((z - far) / s), math.floor((z + far) / s) + 1):
                p = self.plan(a, b)
                for spot in p.spots if p is not None else ():
                    at = (a * s + spot["x"], spot["y"], b * s + spot["z"])
                    if (at[0] - x) ** 2 + (at[2] - z) ** 2 < far * far:
                        out.append(((a, b), spot, at))
        return out

    def bright(self, x, z, y=1.4, power=1.0):
        """How light it is somewhere: 0 (dark) to 1."""
        s, got = N * self.cell, max(self.level.ambient)
        a, b = self.at(x, z)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                p = self.plan(a + i, b + j)
                for lx, ly, lz, r, g, bl, reach, _ in p.lamps if p is not None else ():
                    d = math.dist((x, y, z), ((a + i) * s + lx, ly, (b + j) * s + lz))
                    if d < reach and self.clear(x, z, (a + i) * s + lx, (b + j) * s + lz, 0.35):
                        got += max(r, g, bl) * (1 - d / reach) ** 2 * power
        return 1 - math.exp(-1.6 * got * self.tune["light"])

    def floor(self, x, z):
        p, i, j = self.cell_at(x, z)
        return self.level.ground if p is None else float(p.floor[i, j])

    def top(self, x, z):
        p, i, j = self.cell_at(x, z)
        return self.level.height if p is None else float(p.top[i, j])

    def depth(self, x, z):
        """How deep the water is somewhere."""
        return 0.0 if self.level.water is None else max(0.0, self.level.water - self.floor(x, z))

    def push(self, x, z, r, y=None, climb=0.36, extra=()):
        """Where a round thing of radius r ends up that has walked to (x, z): out of the walls, and not up what's higher
        than it can step (y: where its feet are). extra: more boxes in its way, (x0, z0, x1, z1) each."""
        c = self.cell
        for _ in range(3):
            moved = False
            boxes = [b for b in extra if b[0] - r < x < b[2] + r and b[1] - r < z < b[3] + r]
            for i in range(math.floor((x - r) / c), math.floor((x + r) / c) + 1):
                for j in range(math.floor((z - r) / c), math.floor((z + r) / c) + 1):
                    mx, mz = (i + 0.5) * c, (j + 0.5) * c
                    if self.solid(mx, mz) or y is not None and self.floor(mx, mz) > y + climb:
                        boxes.append((i * c, j * c, (i + 1) * c, (j + 1) * c))
            boxes.sort(key=lambda b: (x - (b[0] + b[2]) / 2) ** 2 + (z - (b[1] + b[3]) / 2) ** 2)
            for x0, z0, x1, z1 in boxes:
                px, pz = min(max(x, x0), x1), min(max(z, z0), z1)
                dx, dz = x - px, z - pz
                d = math.hypot(dx, dz)
                if d >= r:
                    continue
                if d > 1e-9:
                    x, z = px + dx / d * r, pz + dz / d * r
                else:                                    # its middle's inside: out by the nearest side
                    k, _ = min(((0, x - x0), (1, x1 - x), (2, z - z0), (3, z1 - z)), key=lambda q: q[1])
                    x, z = (x0 - r, z) if k == 0 else (x1 + r, z) if k == 1 else (x, z0 - r) if k == 2 else (x, z1 + r)
                moved = True
            if not moved:
                break
        return x, z

    def clear(self, ax, az, bx, bz, step=0.2, low=False):
        """Whether one place can be seen from another."""
        n = max(1, int(math.hypot(bx - ax, bz - az) / step))
        for k in range(1, n):
            p, i, j = self.cell_at(ax + (bx - ax) * k / n, az + (bz - az) * k / n)
            if p is None or p.what[i, j] != OPEN or p.blind[i, j] and p.shut[i, j] or low and p.low[i, j]:
                return False
        return True

    def path(self, a, b, wide=1, most=4000, doors=False, partly=False, deep=0.0):
        """Places from a to b (metres) that can be walked, the first being the next to go to; [] if there's no way
        within `most` cells. wide=2 for what doesn't fit through a gap of one cell; doors: for somebody who opens them;
        partly: as near as one can get, if one can't get there; deep: only where the water's that deep. Nobody goes
        where they'd be in over their head (Level.over)."""
        c, over = self.cell, self.level.over
        cache = {}

        def ok(i, j):
            if (i, j) not in cache:
                p = self.plan(i // N, j // N)
                cache[i, j] = p is not None and p.what[i % N, j % N] == OPEN and \
                    not p.low[i % N, j % N] and (not p.shut[i % N, j % N] or doors and bool(p.blind[i % N, j % N])) \
                    and (deep <= 0 or self.level.water - p.floor[i % N, j % N] >= deep) \
                    and (over is None or p.floor[i % N, j % N] > over)
            return cache[i, j]

        def fits(i, j):
            if not ok(i, j):
                return False
            return wide < 2 or any(all(ok(i + p, j + q) for p in (0, u) for q in (0, v)) for u in (-1, 1)
                                   for v in (-1, 1))

        start, goal = (tuple(math.floor(q / c) for q in p) for p in (a, b))
        came, todo = {start: None}, [(0, 0, start)]
        import heapq
        cost, best, n = {start: 0}, (1e9, start), 0
        while todo and n < most:
            _, g, at = heapq.heappop(todo)
            if at == goal:
                break
            n += 1
            for i, j in SIDES:
                to = (at[0] + i, at[1] + j)
                if g + 1 < cost.get(to, 1e9) and (fits(*to) or to == goal and ok(*to)):
                    cost[to], came[to] = g + 1, at
                    h = abs(to[0] - goal[0]) + abs(to[1] - goal[1])
                    best = min(best, (h, to))
                    heapq.heappush(todo, (g + 1 + h, g + 1, to))
        at = goal if goal in came else best[1] if partly else None
        if at is None:
            return []
        out = []
        while at is not None and came[at] is not None:
            out.append(((at[0] + 0.5) * c, (at[1] + 0.5) * c))
            at = came[at]
        return out[::-1]
