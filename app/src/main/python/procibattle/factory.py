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

Rails and carts: `rail` tiles join the rails beside them into lines (straight, corners where a line
turns, ends where it stops). f.add_cart(x, z, dir) puts a Cart on a rail. A cart runs along its line
to the end and stops there. Stopped, it loads what belts and machines hand onto its tile (belts pointing
into a rail tile hand items to the cart standing on it) and unloads into the machines and outgoing belts
beside its tile. An `auto` cart sets off again by itself: when full, when it has emptied itself, or
when nothing has come or gone for a while with something aboard, or empty where nothing loads it, so a
line with a loading end and an unloading end runs as a shuttle. A ridden cart (rider = True) waits for
cart.push(). cart.position() gives where it is and which way it heads.

Belts can be stepped by another engine (a native one): Factory(belts=engine) hands it the belts' items.
An engine has attach(factory), changed() (pieces were placed or removed), items(belt) and
set_items(belt, items) (lists of [name, s], the front first), wants(belt), add(belt, name, s) and
step(dt), which moves every belt's items in the order Factory.belt_order() gives and hands a front item
on to a belt itself, or through belt._hand_on(name) when what's in front isn't a belt. It must behave as
the Python stepping here does; the factory works the same either way.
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
    "rail": ("Rail", (1, 1), {"stone": 2}, "a track for carts: they load and unload where it ends"),
}
MACHINES = [p for p in PIECES if p not in BELTS and p != "rail"]
CART_COST = {"stone": 2, "copper_bar": 2}
CART_SIZE = 16       # items a cart holds
CART_SPEED = 3.0     # tiles a second
CART_WAIT = 6.0      # seconds an auto cart with something aboard waits for more before it goes
CART_UNLOAD = 0.15   # seconds to unload an item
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
        self._items = []         # belts: [[name, s]] with s 0..1 along it, the front first (items)
        self.inbox, self.outbox, self.store = {}, [], {}
        self.recipe = opts.get("recipe")
        self.source = opts.get("source")
        self.progress, self.busy, self.turn_k = 0.0, False, 0
        self.capacity = int(opts.get("capacity", CRATE_SIZE))
        self.why = ""            # why a machine is idle ("needs ore", "full"...)
        self.rng = random.Random(f"{kind}:{x}:{z}")
        self.switch = 1          # rails: which way a cart turns at a junction (1 left, -1 right)

    @property
    def items(self):
        eng = self.factory.belts
        return eng.items(self) if eng is not None and self.belt else self._items

    @items.setter
    def items(self, value):
        eng = self.factory.belts
        if eng is not None and self.belt:
            eng.set_items(self, value)
        else:
            self._items = value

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
            eng = self.factory.belts
            if eng is not None:
                return eng.wants(self)
            return not self._items or self._items[-1][1] >= GAP
        if k == "rail":
            c = self.factory.cart_at(self.x, self.z)
            return c is not None and not c.moving and c.room() > 0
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
            eng = self.factory.belts
            if eng is not None:
                return eng.add(self, name, s)
            self._items.append([name, s])
        elif self.kind == "rail":
            self.factory.cart_at(self.x, self.z).load(name)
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
        for it in self._items:           # the front first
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
        self._items = kept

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

    def __init__(self, speed=1.0, belts=None):
        self.cells, self.pieces, self.deposits = {}, [], {}
        self.speed = float(speed)
        self.made, self.crafted = {}, []
        self.carts = []
        self.belts = belts           # an engine that steps the belts (see the module doc), or None
        if belts is not None:
            belts.attach(self)

    def _changed(self):
        self._depths = None
        if self.belts is not None:
            self.belts.changed()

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
        self._changed()
        return p

    def remove(self, x, z):
        """Takes away the piece on (x, z): returns {item: n} of what it held (its cost is the caller's)."""
        p = self.at(x, z)
        if p is None:
            return None
        held = [it[0] for it in p.items] if p.belt else []
        for t in p.tiles():
            self.cells.pop(t, None)
        self.pieces.remove(p)
        self._changed()
        back = {}
        for c in [c for c in self.carts if (c.x, c.z) in p.tiles()]:
            for k, n in self.remove_cart(c).items():
                back[k] = back.get(k, 0) + n
        for name in held + p.outbox:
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

    def belt_order(self):
        """The belts front to back along each line (the order they step in), then the other pieces."""
        cache = getattr(self, "_order", None)
        if cache is None or cache[0] is not getattr(self, "_depths", None):
            order = sorted(self.pieces, key=lambda p: (not p.belt, -self._depth(p)))
            cache = self._order = (self._depths, order)
        return cache[1]

    def step(self, dt):
        # belts front to back along each line, so an item a belt hands on isn't moved twice
        order = self.belt_order()
        if self.belts is not None:
            self.belts.step(dt)
            for p in order:
                if not p.belt:
                    p.step(dt)
        else:
            for p in order:
                p.step(dt)
        for c in list(self.carts):
            c.step(dt)

    # ---------------------------------------------------------------- rails and carts
    def rail_links(self, x, z):
        """The directions from rail tile (x, z) to the rails beside it."""
        out = []
        for d in range(4):
            q = self.cells.get(ahead(x, z, d))
            if q is not None and q.kind == "rail":
                out.append(d)
        return out

    def rail_shape(self, rail):
        """How to draw a rail: ("straight", dir) along dir's axis, or ("corner", dir) for a turn that
        joins the directions dir + 2 (behind) and dir + 1 (its left: east when dir is north)."""
        links = self.rail_links(rail.x, rail.z)
        if len(links) == 2 and (links[0] - links[1]) % 2:
            a, b = links
            for k in range(4):
                if {(SOUTH + k) % 4, (EAST + k) % 4} == {a, b}:
                    return "corner", k
        if len(links) >= 1 and not any(d % 2 == rail.dir % 2 for d in links):
            return "straight", links[0] % 2
        return "straight", rail.dir % 2

    def cart_at(self, x, z):
        return next((c for c in self.carts if (c.x, c.z) == (int(x), int(z))), None)

    def add_cart(self, x, z, d=NORTH, auto=True):
        """A cart on the rail at (x, z), heading d (it sets off that way, or the way the rail goes); None
        if there's no rail there or a cart's on it."""
        p = self.at(x, z)
        if p is None or p.kind != "rail" or self.cart_at(x, z) is not None:
            return None
        c = Cart(self, int(x), int(z), d, auto)
        self.carts.append(c)
        return c

    def remove_cart(self, cart):
        """Takes a cart off the rails: returns its load {item: n}."""
        if cart in self.carts:
            self.carts.remove(cart)
        return dict(cart.cargo)

    def _depth(self, p):
        """How far along a belt line a belt is (higher: nearer its end), cached until pieces change."""
        cache = getattr(self, "_depths", None)
        if cache is None:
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
                            "store": dict(p.store), "switch": p.switch} for p in self.pieces],
                "carts": [c.to_dict() for c in self.carts],
                "deposits": [[x, z, s] for (x, z), s in self.deposits.items()], "made": dict(self.made)}

    @classmethod
    def from_dict(cls, d, speed=1.0, belts=None):
        f = cls(speed, belts)
        for x, z, s in d.get("deposits", []):
            f.deposits[(x, z)] = s
        for e in d.get("pieces", []):
            p = f.place(e["kind"], e["x"], e["z"], e.get("dir", 0), recipe=e.get("recipe"))
            if p is not None:
                p.items = [list(it) for it in e.get("items", [])]
                p.inbox, p.outbox, p.store = dict(e.get("inbox", {})), list(e.get("outbox", [])), dict(
                    e.get("store", {}))
                p.switch = e.get("switch", 1)
        for e in d.get("carts", []):
            c = f.add_cart(e["x"], e["z"], e.get("d_in", 0), e.get("auto", True))
            if c is not None:
                c.from_dict(e)
        f.made = dict(d.get("made", {}))
        return f


def demo(lines=4, length=12, belts=None, speed=1.0):
    """A sample works for trying and timing engines: `lines` rows, each a copper drill feeding `length`
    belts to a splitter that shares the ore between a furnace (fed coal by a second drill) and two crates,
    the furnace's bars going on by belt to a third crate."""
    f = Factory(speed, belts)
    L = int(length)
    for k in range(int(lines)):
        z0 = k * 8
        for x in (0, 1):
            for z in (z0, z0 + 1):
                f.deposits[(x, z)] = "copper_vein"
        for x in (L + 3, L + 4):
            for z in (z0 + 3, z0 + 4):
                f.deposits[(x, z)] = "coal_seam"
        f.place("drill", 0, z0, EAST)
        f.belt_line("belt", 2, z0, EAST, L)
        f.place("splitter", L + 2, z0, EAST)
        f.place("furnace", L + 3, z0, EAST)
        f.belt_line("belt", L + 2, z0 + 1, NORTH, 3)
        f.place("crate", L + 2, z0 + 4)
        f.belt_line("fast_belt", L + 2, z0 - 1, SOUTH, 2)
        f.place("crate", L + 2, z0 - 3)
        f.place("drill", L + 3, z0 + 3, SOUTH)
        f.place("belt", L + 3, z0 + 2, SOUTH)
        f.belt_line("belt", L + 5, z0, EAST, 3)
        f.place("crate", L + 8, z0)
    return f


class Cart:
    """A cart on the rails: on tile (x, z), having come in heading d_in and leaving heading d_out (None at
    the end of its line), s (0..1) along its path over the tile; moving or stopped; cargo {item: n}.
    auto: it sets off by itself (see the module doc); rider: someone's aboard (it waits for push())."""

    def __init__(self, factory, x, z, d, auto=True):
        self.factory, self.x, self.z = factory, x, z
        self.auto, self.rider = bool(auto), False
        self.cargo, self.capacity = {}, CART_SIZE
        self.speed = CART_SPEED
        self.moving = False
        self.idle = self.tick = 0.0
        self.delivered = False      # it has unloaded since it last stopped
        links = factory.rail_links(x, z)
        self.d_in = d if d in links or not links else links[0]
        self.s = 0.5
        self.d_out = self._route()

    # ---------------------------------------------------------------- the load
    def load_count(self):
        return sum(self.cargo.values())

    def room(self):
        return self.capacity - self.load_count()

    def load(self, name, n=1):
        n = min(n, self.room())
        if n > 0:
            self.cargo[name] = self.cargo.get(name, 0) + n
            self.idle = 0.0
        return n

    def unload(self, name, n=1):
        n = min(n, self.cargo.get(name, 0))
        if n:
            self.cargo[name] -= n
            if not self.cargo[name]:
                del self.cargo[name]
        return n

    # ---------------------------------------------------------------- the way
    def _route(self):
        """Which way to leave the tile, having come in heading d_in: on ahead if the rail goes on, else
        the way it turns (at a junction, the rail's switch side first); None at an end."""
        f = self.factory
        links = [d for d in f.rail_links(self.x, self.z) if d != turn(self.d_in, 2)]
        if self.d_in in links:
            return self.d_in
        rail = f.at(self.x, self.z)
        sw = rail.switch if rail is not None else 1
        for d in (turn(self.d_in, sw), turn(self.d_in, -sw)):
            if d in links:
                return d
        return None

    def _length(self):
        return 1.0 if self.d_out in (None, self.d_in) else math.pi / 4

    def local(self, s=None):
        """(x, z) in the tile, centred on 0, at s along its path."""
        s = self.s if s is None else s
        ix, iz = DIRS[self.d_in]
        if self.d_out in (None, self.d_in):
            return ix * (s - 0.5), iz * (s - 0.5)
        ox, oz = DIRS[self.d_out]
        cx, cz = -ix * 0.5 + ox * 0.5, -iz * 0.5 + oz * 0.5
        a = s * math.pi / 2
        c, sn = math.cos(a), math.sin(a)
        return cx - ox * 0.5 * c + ix * 0.5 * sn, cz - oz * 0.5 * c + iz * 0.5 * sn

    def position(self):
        """(x, z, yaw): where the cart is in tile units (tile (x, z) spans x..x+1) and the way it heads in
        degrees (0 facing +z)."""
        lx, lz = self.local()
        ax, az = self.local(min(1.0, self.s + 0.02))
        bx, bz = self.local(max(0.0, self.s - 0.02))
        if (ax - bx) ** 2 + (az - bz) ** 2 < 1e-12:
            dx, dz = DIRS[self.d_in]
        else:
            dx, dz = ax - bx, az - bz
        return self.x + 0.5 + lx, self.z + 0.5 + lz, math.degrees(math.atan2(dx, dz)) % 360.0

    def push(self):
        """Sets it off along the line (back the way it came if it's at an end); False if it can't go."""
        if self.moving:
            return True
        if self.d_out is None:
            self.d_in = turn(self.d_in, 2)
            self.s = 0.5
            self.d_out = self._route()
            if self.d_out is None:           # a rail on its own, or a short spur
                self.d_in = turn(self.d_in, 2)
                return False
        nxt = ahead(self.x, self.z, self.d_out)
        if self.s >= 1.0 and self.factory.cart_at(*nxt) is not None:
            return False
        self.moving, self.idle, self.delivered = True, 0.0, False
        return True

    def stop(self):
        self.moving = False

    # ---------------------------------------------------------------- stepping
    def step(self, dt):
        if self.moving:
            self._run(dt)
        else:
            self._stopped(dt)

    def _run(self, dt):
        f = self.factory
        left = self.speed * dt
        while left > 1e-9 and self.moving:
            if f.at(self.x, self.z) is None:            # its rail was taken away
                self.moving = False
                return
            length = self._length()
            end = 0.5 if self.d_out is None else 1.0
            ds = left / length
            if self.s + ds < end:
                self.s += ds
                return
            left -= (end - self.s) * length
            self.s = end
            if self.d_out is None:                       # the end of the line
                self.moving = False
                self.idle = 0.0
                return
            nx, nz = ahead(self.x, self.z, self.d_out)
            q = f.at(nx, nz)
            if q is None or q.kind != "rail" or f.cart_at(nx, nz) is not None:
                return                                   # wait at the edge
            self.x, self.z, self.d_in, self.s = nx, nz, self.d_out, 0.0
            self.d_out = self._route()

    def targets(self):
        """What it unloads into from its tile: the machines beside it (not drills) and belts leading away."""
        f, out = self.factory, []
        for d in range(4):
            tx, tz = ahead(self.x, self.z, d)
            q = f.cells.get((tx, tz))
            if q is None or q.kind in ("rail", "drill"):
                continue
            if q.belt:
                if (q.x, q.z) == (tx, tz) and q.dir == d:   # it carries away from the cart
                    out.append(q)
            elif q not in out:
                out.append(q)
        return out

    def feeders(self):
        """What can load it where it stands: belts and machines that hand things onto its tile."""
        f, here, out = self.factory, (self.x, self.z), []
        for d in range(4):
            q = f.cells.get(ahead(self.x, self.z, d))
            if q is not None and q.kind != "rail" and q not in out and here in q.front():
                out.append(q)
        return out

    def _stopped(self, dt):
        self.idle += dt
        self.tick += dt
        if self.cargo and self.tick >= CART_UNLOAD:
            self.tick = 0.0
            for q in self.targets():
                name = next((k for k in sorted(self.cargo) if q.wants(k)), None)
                if name is not None and q.take(name):
                    self.unload(name)
                    self.idle, self.delivered = 0.0, True
                    break
        if not self.auto or self.rider:
            return
        empty_end = not self.cargo and self.idle >= 1.0 and not self.feeders()   # nothing to load here
        if self.room() <= 0 or (self.delivered and not self.cargo) or (self.cargo and self.idle >= CART_WAIT) \
                or empty_end:
            self.push()

    def to_dict(self):
        return {"x": self.x, "z": self.z, "d_in": self.d_in, "s": self.s, "moving": self.moving,
                "auto": self.auto, "cargo": dict(self.cargo)}

    def from_dict(self, e):
        self.d_in, self.s = e.get("d_in", self.d_in), e.get("s", 0.5)
        self.d_out = self._route()
        self.moving, self.cargo = e.get("moving", False), dict(e.get("cargo", {}))

    def __repr__(self):
        return f"<cart at {self.x},{self.z} heading {DIR_NAMES[self.d_out if self.d_out is not None else self.d_in]}>"


def path_point(shape, s):
    """Where an item at s (0..1) along a belt tile is: (x, z) in the tile's own frame, centred on 0, the
    belt carrying toward +z. Corners come in from the side ("left": from +x, the belt's left; "right":
    from -x) on a quarter circle round that front corner."""
    if shape == "straight":
        return 0.0, s - 0.5
    side = 1.0 if shape == "left" else -1.0
    a = s * math.pi / 2
    return side * 0.5 - side * 0.5 * math.sin(a), 0.5 - 0.5 * math.cos(a)
