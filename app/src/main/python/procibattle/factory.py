"""Factories: belts that carry items and machines that make them, on a grid of 1 m tiles, for factory
games and the factory corners of other games. Engine-agnostic: a game draws it and moves its player;
this module keeps the state and steps it.

    from procibattle import factory
    f = factory.Factory()
    f.deposits[(0, 0)] = "copper_vein"            # ore in the ground (a drill on it mines it)
    f.place("drill", 0, 0, factory.NORTH)         # 2 x 2 tiles from (0, 0), facing +z
    for z in range(2, 6):
        f.place("belt", 0, z, factory.NORTH)      # a belt from the drill's front
    f.place("crate", 0, 6)
    f.step(1 / 30)                                # each frame
    f.at(0, 6).store                              # {"copper_ore": 3, "stone": 1}

Directions are 0 north (+z), 1 east (+x), 2 south (-z), 3 west (-x); a piece's yaw is dir * 90 degrees.
Items are procibattle.work resource names (and tools). The pieces (PIECES: label, size, cost):

    belt, fast_belt   carry items forward (BELTS: tiles a second); a belt fed from one side only is a
                      corner (shape()); belts hand items on to the belt or machine in front of them
    drill             mines the ore its 2 x 2 tiles stand on (deposits): the source's yields, every
                      few seconds; puts them out its front
    furnace           smelter recipes, chosen by what comes in (ore and coal: bars)
    assembler         one recipe, set by the player (recipe): anvil, workbench, mill, loom, oven...
                      (a furnace or assembler passes on what it can't use, so a line doesn't jam)
    crate             keeps what comes in (store), up to its capacity
    hopper            the player puts things in (put()); it feeds them out its front one by one
    splitter          passes each item on to the front, left or right in turn

A machine takes items from belts (or machines) pointing into any of its tiles, and puts what it makes
onto a belt (or into a machine) in front of its front edge. Factory.made counts what machines made.
"""

import math
import random

from . import work as W

NORTH, EAST, SOUTH, WEST = 0, 1, 2, 3
DIRS = ((0, 1), (1, 0), (0, -1), (-1, 0))
DIR_NAMES = ("north", "east", "south", "west")
GAP = 0.3            # the least gap between items on a belt (in tiles)
TILE = 1.0           # metres

BELTS = {"belt": 1.2, "fast_belt": 2.4}      # tiles a second
_STATIONS = {"furnace": ("smelter",),
             "assembler": ("anvil", "workbench", "mill", "loom", "spinning_wheel", "churn", "cheese_press",
                           "tanning_rack", "oven", "apothecary_bench", "drying_rack", "healer_table")}
PIECES = {  # piece: (label, (width, depth) in tiles, cost {resource: n}, what it does)
    "belt": ("Belt", (1, 1), {"stone": 1}, "carries items forward"),
    "fast_belt": ("Fast belt", (1, 1), {"copper_bar": 1}, "carries items twice as fast"),
    "drill": ("Drill", (2, 2), {"stone": 6, "copper_bar": 2}, "mines the ore it stands on"),
    "furnace": ("Furnace", (2, 2), {"stone": 10}, "smelts ore and coal into bars"),
    "assembler": ("Assembler", (2, 2), {"stone": 4, "copper_bar": 3}, "makes one recipe over and over"),
    "crate": ("Crate", (1, 1), {"stone": 2}, "keeps what comes in"),
    "hopper": ("Hopper", (1, 1), {"stone": 3}, "feeds what you put in onto a belt"),
    "splitter": ("Splitter", (1, 1), {"stone": 2, "copper_bar": 1}, "sends items front, left and right in turn"),
}
MACHINES = [p for p in PIECES if p not in BELTS]
CRATE_SIZE = 400
BUFFER = 10          # what a machine holds of its output before it stops
DRILL_TIME = 1.5     # seconds a drill takes per hit of its source (work.SOURCES hits)


def turn(d, by=1):
    return (d + by) % 4


def ahead(x, z, d, n=1):
    dx, dz = DIRS[d]
    return x + dx * n, z + dz * n


def dir_of(yaw):
    """The direction (0..3) nearest a yaw in degrees (0 faces +z)."""
    return int(round((yaw % 360) / 90.0)) % 4


def recipes_for(piece):
    """The work recipes a furnace or assembler can run."""
    return [n for s in _STATIONS.get(piece, ()) for n in W.recipes(station=s)]


def cost(piece):
    return dict(PIECES[piece][2])


class Piece:
    """A belt or machine on the grid: kind, x, z (its first tile), dir, and its state."""

    def __init__(self, factory, kind, x, z, d=NORTH, **opts):
        self.factory, self.kind, self.x, self.z, self.dir = factory, kind, int(x), int(z), int(d) % 4
        w, dpt = PIECES[kind][1]
        self.size = (w, dpt) if self.dir % 2 == 0 else (dpt, w)      # in world tiles (x, z)
        self.items = []          # belts: [[name, s]] with s 0..1 along it, the front first
        self.inbox, self.outbox, self.store = {}, [], {}
        self.recipe = opts.get("recipe")
        self.source = opts.get("source")
        self.progress, self.busy, self.turn_k = 0.0, False, 0
        self.capacity = int(opts.get("capacity", CRATE_SIZE))
        self.why = ""            # why a machine is idle ("needs ore", "full"...)
        self.rng = random.Random(f"{kind}:{x}:{z}")

    @property
    def belt(self):
        return self.kind in BELTS

    @property
    def speed(self):
        return BELTS.get(self.kind, 0.0)

    def tiles(self):
        return [(self.x + i, self.z + j) for i in range(self.size[0]) for j in range(self.size[1])]

    def centre(self):
        """The centre of its footprint in tile units (tile (x, z) spans x..x+1)."""
        return self.x + self.size[0] / 2.0, self.z + self.size[1] / 2.0

    def front(self):
        """The tiles just in front of its front edge."""
        d = self.dir
        dx, dz = DIRS[d]
        out = []
        for (x, z) in self.tiles():
            t = (x + dx, z + dz)
            if self.factory.cells.get(t) is not self:
                out.append(t)
        return out

    def label(self):
        return PIECES[self.kind][0]

    # ---------------------------------------------------------------- what comes in
    def wants(self, name):
        """Whether this piece would take an item now."""
        k = self.kind
        if self.belt:
            return not self.items or self.items[-1][1] >= GAP
        if k == "crate":
            return sum(self.store.values()) < self.capacity
        if k in ("hopper", "splitter"):
            return len(self.outbox) < (BUFFER if k == "hopper" else 1)
        if k == "drill":
            return False
        if k in ("furnace", "assembler"):
            if self.uses(name):
                names = [self.recipe] if k == "assembler" else recipes_for(k)
                return any(self.inbox.get(name, 0) < W.recipe(r)["inputs"].get(name, 0) * 2 for r in names if r)
            if k == "assembler" and not self.recipe:
                return False                           # set up first
            return len(self.outbox) < BUFFER          # what it can't use, it passes on
        return False

    def uses(self, name):
        """Whether a furnace or assembler has a recipe that takes name."""
        names = [self.recipe] if self.kind == "assembler" else recipes_for(self.kind)
        return any(name in W.recipe(r)["inputs"] for r in names if r)

    def take(self, name, s=0.0):
        """Puts an item in (False if it won't take it)."""
        if not self.wants(name):
            return False
        if self.belt:
            self.items.append([name, s])
        elif self.kind == "crate":
            self.store[name] = self.store.get(name, 0) + 1
        elif self.kind in ("hopper", "splitter"):
            self.outbox.append(name)
        elif self.uses(name):
            self.inbox[name] = self.inbox.get(name, 0) + 1
        else:
            self.outbox.append(name)
        return True

    # ---------------------------------------------------------------- stepping
    def _hand_on(self, name):
        """Gives an item to what's in front (a belt or a machine); True if it took it."""
        f = self.factory
        if self.kind == "splitter":
            order = [self.dir, turn(self.dir, 1), turn(self.dir, -1)]
            for k in range(3):
                d = order[(self.turn_k + k) % 3]
                p = f.cells.get(ahead(self.x, self.z, d))
                if p is not None and p is not self and (not p.belt or p.dir != turn(d, 2)) and p.take(name):
                    self.turn_k = (self.turn_k + k + 1) % 3
                    return True
            return False
        targets = self.front()
        if not self.belt and len(targets) > 1:
            k = self.turn_k % len(targets)
            targets = targets[k:] + targets[:k]
            self.turn_k += 1
        for t in targets:
            p = f.cells.get(t)
            if p is None or p is self:
                continue
            if p.belt and p.dir == turn(self.dir, 2):
                continue       # a belt coming at us
            if p.take(name):
                return True
        return False

    def step(self, dt):
        if self.belt:
            self._step_belt(dt)
        elif self.kind == "drill":
            self._step_drill(dt)
        elif self.kind in ("furnace", "assembler"):
            self._step_maker(dt)
        if self.outbox and self._hand_on(self.outbox[0]):
            self.outbox.pop(0)

    def _step_belt(self, dt):
        move = self.speed * dt
        limit, kept = None, []
        for it in self.items:            # the front first
            s = it[1] + move
            if limit is None:
                if s >= 1.0:
                    if self._hand_on(it[0]):
                        continue
                    s = 1.0
            else:
                s = min(s, limit)
            it[1] = s
            kept.append(it)
            limit = s - GAP
        self.items = kept

    def _step_drill(self, dt):
        src = self.source or next((self.factory.deposits[t] for t in self.tiles() if t in self.factory.deposits),
                                  None)
        if src is None or src not in W.SOURCES:
            self.busy, self.why = False, "no ore under it"
            return
        if len(self.outbox) >= BUFFER:
            self.busy, self.why = False, "its output is full"
            return
        self.busy, self.why = True, ""
        self.progress += dt * self.factory.speed
        need = DRILL_TIME * W.SOURCES[src]["hits"]
        if self.progress >= need:
            self.progress = 0.0
            for k, (lo, hi) in W.SOURCES[src]["yields"].items():
                for _ in range(self.rng.randint(lo, hi)):
                    self.outbox.append(k)
                    self.factory.made[k] = self.factory.made.get(k, 0) + 1

    def _ready(self):
        names = [self.recipe] if self.kind == "assembler" else recipes_for(self.kind)
        for r in names:
            if r and all(self.inbox.get(k, 0) >= n for k, n in W.recipe(r)["inputs"].items()):
                return r
        return None

    def _step_maker(self, dt):
        if self.kind == "assembler" and not self.recipe:
            self.busy, self.why = False, "no recipe set"
            return
        if len(self.outbox) >= BUFFER:
            self.busy, self.why = False, "its output is full"
            return
        r = self._ready()
        if r is None:
            self.busy, self.progress = False, 0.0
            self.why = "waiting for " + (", ".join(W.label(k).lower() for k in W.recipe(self.recipe)["inputs"])
                                         if self.recipe else "ore and coal")
            return
        self.busy, self.why = True, ""
        self.progress += dt * self.factory.speed
        if self.progress >= W.recipe(r)["time"]:
            self.progress = 0.0
            rec = W.recipe(r)
            for k, n in rec["inputs"].items():
                self.inbox[k] -= n
                if not self.inbox[k]:
                    del self.inbox[k]
            for k, n in rec["outputs"].items():
                self.outbox += [k] * n
                self.factory.made[k] = self.factory.made.get(k, 0) + n
            self.factory.crafted.append(r)

    def __repr__(self):
        return f"<{self.kind} at {self.x},{self.z} facing {DIR_NAMES[self.dir]}>"


class Factory:
    """A grid of belts and machines. cells: {(x, z): piece}; deposits: {(x, z): work source}; speed:
    how fast machines work (belts keep their speed); made: {item: count} machines have made."""

    def __init__(self, speed=1.0):
        self.cells, self.pieces, self.deposits = {}, [], {}
        self.speed = float(speed)
        self.made, self.crafted = {}, []

    def at(self, x, z):
        return self.cells.get((int(x), int(z)))

    def fits(self, kind, x, z, d=NORTH):
        w, dpt = PIECES[kind][1]
        sx, sz = (w, dpt) if d % 2 == 0 else (dpt, w)
        return all((x + i, z + j) not in self.cells for i in range(sx) for j in range(sz))

    def place(self, kind, x, z, d=NORTH, **opts):
        """Puts a piece down with its first tile at (x, z), facing d; None if something's in the way."""
        if kind not in PIECES:
            raise ValueError(f"unknown piece {kind!r}: use one of {sorted(PIECES)}")
        if not self.fits(kind, int(x), int(z), d):
            return None
        p = Piece(self, kind, x, z, d, **opts)
        for t in p.tiles():
            self.cells[t] = p
        self.pieces.append(p)
        return p

    def remove(self, x, z):
        """Takes away the piece on (x, z): returns {item: n} of what it held (its cost is the caller's)."""
        p = self.at(x, z)
        if p is None:
            return None
        for t in p.tiles():
            self.cells.pop(t, None)
        self.pieces.remove(p)
        back = {}
        for name in [it[0] for it in p.items] + p.outbox:
            back[name] = back.get(name, 0) + 1
        for d in (p.inbox, p.store):
            for k, n in d.items():
                back[k] = back.get(k, 0) + n
        return back

    def belt_line(self, kind, x, z, d, n):
        """n belts in a row from (x, z) toward d; returns those placed."""
        out = []
        for k in range(n):
            bx, bz = ahead(x, z, d, k)
            p = self.place(kind, bx, bz, d)
            if p is not None:
                out.append(p)
        return out

    def feeders(self, p):
        """Belts that point into p's tiles."""
        out = []
        for (x, z) in p.tiles():
            for d in range(4):
                q = self.cells.get(ahead(x, z, d))
                if q is not None and q is not p and q.belt and ahead(q.x, q.z, q.dir) == (x, z):
                    out.append(q)
        return out

    def shape(self, belt):
        """"straight", "left" or "right": a belt fed from one side only (and not from behind) turns."""
        back = ahead(belt.x, belt.z, belt.dir, -1)
        fed = {(q.x, q.z) for q in self.feeders(belt)}
        if back in fed or not fed or len(fed) > 1:
            return "straight"
        (fx, fz), = fed
        lx, lz = ahead(belt.x, belt.z, turn(belt.dir, 1))      # its left: facing +z, that's +x
        return "left" if (fx, fz) == (lx, lz) else "right"

    def step(self, dt):
        # belts front to back along each line, so an item a belt hands on isn't moved twice
        order = sorted(self.pieces, key=lambda p: (not p.belt, -self._depth(p)))
        for p in order:
            p.step(dt)

    def _depth(self, p):
        """How far along a belt line a belt is (higher: nearer its end), cached until pieces change."""
        cache = getattr(self, "_depths", None)
        if cache is None or cache[0] != len(self.pieces):
            cache = self._depths = (len(self.pieces), {})
        d = cache[1]
        if p in d:
            return d[p]
        n, q, seen = 0, p, set()
        while q is not None and q.belt and id(q) not in seen:
            seen.add(id(q))
            q = self.cells.get(ahead(q.x, q.z, q.dir))
            n += 1
        d[p] = -n
        return d[p]

    def items(self):
        """Every item on a belt: (name, belt, s)."""
        return [(it[0], p, it[1]) for p in self.pieces if p.belt for it in p.items]

    def to_dict(self):
        return {"pieces": [{"kind": p.kind, "x": p.x, "z": p.z, "dir": p.dir, "recipe": p.recipe,
                            "items": [list(it) for it in p.items], "inbox": dict(p.inbox), "outbox": list(p.outbox),
                            "store": dict(p.store)} for p in self.pieces],
                "deposits": [[x, z, s] for (x, z), s in self.deposits.items()], "made": dict(self.made)}

    @classmethod
    def from_dict(cls, d, speed=1.0):
        f = cls(speed)
        for x, z, s in d.get("deposits", []):
            f.deposits[(x, z)] = s
        for e in d.get("pieces", []):
            p = f.place(e["kind"], e["x"], e["z"], e.get("dir", 0), recipe=e.get("recipe"))
            if p is not None:
                p.items = [list(it) for it in e.get("items", [])]
                p.inbox, p.outbox, p.store = dict(e.get("inbox", {})), list(e.get("outbox", [])), dict(
                    e.get("store", {}))
        f.made = dict(d.get("made", {}))
        return f


def path_point(shape, s):
    """Where an item at s (0..1) along a belt tile is: (x, z) in the tile's own frame, centred on 0, the
    belt carrying toward +z. Corners come in from the side ("left": from +x, the belt's left; "right":
    from -x) on a quarter circle round that front corner."""
    if shape == "straight":
        return 0.0, s - 0.5
    side = 1.0 if shape == "left" else -1.0
    a = s * math.pi / 2
    return side * 0.5 - side * 0.5 * math.sin(a), 0.5 - 0.5 * math.cos(a)
