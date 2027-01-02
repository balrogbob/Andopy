"""Genome Corp's station, for procibattle.universe and procibattle.skirmish: one that's put together out of modules, and
that can leave.

There's one adrift in every galaxy, and it's told of like their ships are (procibattle.genomeships.Lineage.strays).
Whoever comes on it finds a ruin, of the kind "genome", that a construction ship can put right; or a yard can take it
apart to find out how it's made, which costs a good deal more, and then it can be built, whole, as often as you like.

    u.salvage(constructor, ruin)               # put right: three quarters of what it was, and it stays put
    u.may_unravel(ruin), u.unravel(ruin, yard) # or studied: when the yard's done, u.knows_genome(), and you've plans
    u.found(constructor, "genome")             # then, as any other station

What there is to begin with is its core: a hangar, a hall, a mall, an apartment (procibattle.homes), a command room;
outside, a dock for one large ship, four medium and eight small; and room inside for a hundred more of those. The rest
is up to you. Modules stand on a grid of cells, CELL metres wide and high: (x, level, z), the core's middle at 0, its
hangar opening towards +z.

    u.may_raise(p, "walkway", (3, 0, 0))                   # "" or why not. turn: which way it goes off (see WAYS)
    u.raise_module(p, "factory", (4, 0, 0), turn=3, look=1)  # a Module; it's built out of the station's own stores
    u.modules(p); u.raze(p, module)
    u.docks(p)                                             # [(size, place, craft or None)]: who's in the docks outside
    u.may_leap(p, system), u.leap(p, system)               # a whitehole drive takes the whole station to another system
    u.may_spy(p), u.spy(p, kind, style)                    # skunkworks: drones study a capital ship that's about
    u.lift_stops(p)                                        # the turbolifts, to go between

Modules one can walk in (MODULES' "walk") join up with whatever's next to them; the others have a door at one end, and
stick out from it. Arcologies is what a Universe has of it, Batteries a Scene. Standard library only."""
import math
import random
from dataclasses import dataclass

from . import anchorage, deepspace as ds
from . import hollow, homes

KIND = "genome"
NAME = "the Karyon"
STYLE = "aumbrel"  # whose curves its rooms are nearest to
CELL = 40.0
DROP = 12.0  # a cell's middle is so much lower than its level times CELL: the floor's 10 m under that
OLD = 0.75  # what one that was put right is worth of a new one
PLAN = (3600, 2000, 700, 780)  # tonnes of construction, manufacture and energy, and seconds
PLAN_OF = ("construction", "manufacture", "energy")  # what it builds with, and so doesn't sell to whoever comes by
STUDY = {"manufacture": 700, "circuits": 60}, 1500.0  # what finding out how it's made takes, of a yard's; and seconds
SHIPS = 100  # room inside, for small and medium ships
MORE_SHIPS = 40  # and a store's
CORE = ((-2, 2), (-1, 1), (-1, 4))  # the cells it takes up
PORTS = {(3, 0, 0): (2, 0, 0), (-3, 0, 0): (-2, 0, 0), (0, 0, -2): (0, 0, -1)}  # where its corridors come out
FAR, LEVELS, BACK, FRONT = 14, 4, -16, 4  # how far out it can go
WAYS = ((0, -1), (-1, 0), (0, 1), (1, 0))  # a module's turn: which way it goes off, in x and z
MOST = 80  # modules
LEAP = 260, 90  # tonnes of energy modules it takes to go anywhere, and for each gate on the way there
SPOOL = 45.0  # seconds
GUARD, DRILL = 20, 150.0  # marines to a barracks, and seconds to train one
SPY = 2.5  # a study by drones takes so many times as long as taking her apart
RENT = 26.0  # credits a minute from a block of homes
LOOKS = ("Foundry halls", "Tank farm", "Spire")  # a factory's

# (cells wide, down, up and long; whether one walks about in it; tonnes of construction, manufacture and energy;
# seconds; how many there can be; name; what it does)
_ROWS = {
    "walkway": (1, 0, 0, 1, True, 14, 4, 2, 14, 0, "Walkway", "A corridor, with a view both sides"),
    "concourse": (1, 0, 0, 1, True, 40, 14, 6, 30, 0, "Concourse", "A great hall to meet in"),
    "turbolift": (1, 0, 0, 1, True, 24, 26, 8, 25, 0, "Turbolift",
                  "From any of them to any other in no time. One on top "
                  "of another opens up the next deck"),
    "mall": (1, 0, 0, 1, True, 46, 26, 8, 40, 0, "Mall", "More shops"),
    "hab": (1, 0, 0, 1, True, 44, 22, 8, 40, 0, "Homes", "People live here, and pay for it"),
    "garden": (1, 0, 0, 1, True, 34, 10, 8, 30, 0, "Garden", "Trees, under a glass roof"),
    "lounge": (1, 0, 0, 1, True, 36, 18, 6, 30, 0, "Lounge", "A bar with a view"),
    "clinic": (1, 0, 0, 1, True, 34, 30, 8, 35, 0, "Clinic", "Sees to whoever's hurt"),
    "gallery": (1, 0, 0, 1, True, 26, 10, 4, 25, 0, "Observation room", "Glass on every side"),
    "stores": (1, 0, 0, 1, True, 60, 24, 6, 40, 0, "Stores", "Room for more goods, and for 40 more small ships"),
    "barracks": (1, 0, 0, 1, True, 48, 36, 10, 45, 4, "Barracks",
                 "Trains marines, twenty at most, who see boarders off"),
    "solar": (3, 0, 0, 4, False, 40, 46, 0, 40, 8, "Solar panels", "Fills energy modules"),
    "water": (1, 1, 0, 3, False, 60, 40, 14, 45, 4, "Water extractor", "Water, out of next to nothing"),
    "turret": (1, 0, 0, 1, False, 26, 44, 12, 30, 16, "Turret",
               "Shoots at whoever means harm, by itself or, a good deal "
               "straighter, with somebody in it"),
    "shield": (1, 1, 1, 2, False, 60, 90, 40, 60, 4, "Shield generator", "Whatever's thrown at the station does less"),
    "factory": (3, 1, 1, 4, False, 170, 90, 50, 80, 6, "Factory", "One line, making what you say"),
    "skunkworks": (3, 0, 1, 3, False, 150, 160, 60, 90, 1, "Skunkworks",
                   "Takes ships apart to find out how they're made, "
                   "and sends drones to look into capital ships"),
    "yard": (5, 1, 1, 7, False, 420, 240, 90, 140, 1, "Shipyard", "Builds any ship you've a design for"),
    "gate": (3, 1, 1, 3, False, 160, 240, 130, 90, 1, "Dimension gate",
             "Sends ships from her docks to the pocket of the Prometheus, wherever she is, and has them back"),
    "drive": (3, 1, 1, 5, False, 380, 420, 220, 180, 1, "Whitehole drive", "Takes the whole station to another system"),
}
MODULES = {k: dict(zip(("wide", "down", "up", "long", "walk", "construction", "manufacture", "energy", "time", "most",
                        "name", "about"), r)) for k, r in _ROWS.items()}
ENERGY, WATER = 7.0, 9.0  # tonnes a minute, from each of those
# where ships lie outside: (size, (x, y, z), the core's axes)
DOCKS = [("L", (0.0, -150.0, 40.0))] + [("M", (x * 62.0, 92.0, z)) for z in (118.0, 28.0) for x in (-1, 1)] + \
    [("S", (x, 84.0, z)) for z in (10.0, -34.0) for x in (-30.0, -10.0, 10.0, 30.0)]


@dataclass
class Module:
    """One of a station's, as it's kept in Place.has["modules"]."""
    kind: str
    x: int
    y: int
    z: int
    turn: int = 0
    look: int = 0
    left: float = 0.0  # seconds till it's finished
    crew: bool = False  # somebody's in it (a turret)

    at = property(lambda self: (self.x, self.y, self.z))
    done = property(lambda self: self.left <= 0)
    walk = property(lambda self: MODULES[self.kind]["walk"])

    def row(self):
        return [self.kind, self.x, self.y, self.z, self.turn, self.look, round(self.left, 2), self.crew]


def cells(kind, at, turn=0):
    """The cells a module takes up; at: the one with its door."""
    m, (dx, dz) = MODULES[kind], WAYS[turn % 4]
    half = m["wide"] // 2
    return {(at[0] + dx * i - dz * j, at[1] + y, at[2] + dz * i + dx * j)
            for i in range(m["long"]) for j in range(-half, half + 1) for y in range(-m["down"], m["up"] + 1)}


def middle_of(c):
    """A cell's middle, the core's axes, in metres."""
    return c[0] * CELL, c[1] * CELL - DROP, c[2] * CELL


def in_core(c):
    return all(lo <= v <= hi for v, (lo, hi) in zip(c, CORE))


def _barred(c):
    """Whether nothing can be built in a cell: the core, and where ships come and go."""
    x, y, z = c
    if abs(x) > FAR or abs(y) > LEVELS or not BACK <= z <= FRONT:
        return "That's as far out as it goes"
    if CORE[0][0] <= x <= CORE[0][1] and CORE[2][0] <= z <= CORE[2][1]:
        return "That's where the ships come and go" if not CORE[1][0] <= y <= CORE[1][1] else "The core's in the way"
    return ""


def joined(modules, c):
    """The cells next to c that open onto it: those of modules one can walk in, and the core's."""
    walks = {m.at: m for m in modules if m.walk}
    out = [n for dx, dz in WAYS if (n := (c[0] + dx, c[1], c[2] + dz)) in walks]
    if c in PORTS:
        out.append(PORTS[c])
    if c in walks and walks[c].kind == "turbolift":
        out += [n for d in (-1, 1) if (n := (c[0], c[1] + d, c[2])) in walks and walks[n].kind == "turbolift"]
    return out


def reached(modules):
    """Those of the modules one can get to from the core."""
    walks = {m.at: m for m in modules if m.walk}
    line = [c for c in PORTS if c in walks]
    seen = set(line)
    for c in line:
        for n in joined(modules, c):
            if n in walks and n not in seen:
                seen.add(n)
                line.append(n)
    return [m for m in modules if (m.at in seen if m.walk else _door_onto(modules, m) in seen or _at_port(m))]


def _door_onto(modules, m):
    dx, dz = WAYS[m.turn % 4]
    return m.x - dx, m.y, m.z - dz


def _at_port(m):
    return PORTS.get(m.at) == _door_onto(None, m)


def reach_of(p):
    """How far a station of this kind reaches from its middle, in metres."""
    far = 190.0
    for m in modules_of(p):
        for c in cells(m.kind, m.at, m.turn):
            far = max(far, math.dist((0, 0, 0), middle_of(c)) + CELL * 0.8)
    return far


def modules_of(p):
    return [Module(*r) for r in p.has.get("modules", ())] if p.has else []


def quality(p):
    """What it's worth of a new one: 1 for any other station."""
    return p.has.get("quality", 1.0) if p.kind == KIND or p.was == KIND else 1.0


def boxes(p):
    """What's solid of its modules, near enough: [(low corner, high corner)], the core's axes."""
    out = []
    for m in modules_of(p):
        c = list(cells(m.kind, m.at, m.turn))
        flat = 0.12 if m.kind == "solar" else 0.40 if m.walk else 0.46
        lo = [min(q[i] for q in c) * CELL - CELL * (flat if i == 1 else 0.46) - DROP * (i == 1) for i in range(3)]
        hi = [max(q[i] for q in c) * CELL + CELL * (flat if i == 1 else 0.46) - DROP * (i == 1) for i in range(3)]
        out.append((tuple(lo), tuple(hi)))
    return out


class Arcologies:
    """What a Universe has of them."""

    # ------------------------------------------------------------------ the one adrift, and its plans
    def knows_genome(self):
        return bool(self.you.more.get("genome_plans"))

    def karyon(self):
        """The one that was adrift, as a Place, once it's been found (and while it's there); or None."""
        return self.places.get(self.you.more.get("karyon", ""))

    def _come_on_it(self, system, body, at):
        """Somebody's found it: it's on the chart from now on."""
        p = self._place(self.systems[system], "ruin", NAME[0].upper() + NAME[1:], at, "", body, was=KIND, built=0.4,
                        style=STYLE, known=True, has={"quality": OLD, "modules": []})
        p.hull = 0.0
        self.you.more["karyon"] = p.id
        self._found_stray(KIND)
        self.say(f"{p.name}: a whole station, adrift, in {self.systems[system].name}. A construction ship could put it "
                 "right. A yard of yours could find out how it's made.")
        self.note("karyon")
        return p

    def can_unravel(self):
        """Yards of yours that could find out how it's made."""
        return [p for p in self.places.values() if p.owner == "you" and not self._yard(p)]

    def may_unravel(self, p, yard=None):
        """Why a yard of yours can't take it apart to see how it's made, or ""."""
        from .universe import GOODS
        if p is None or p.kind != "ruin" or p.was != KIND:
            return "There's nothing of that kind here"
        if self.knows_genome():
            return "You know how it's made"
        if yard is None:
            some = self.can_unravel()
            if not some:
                return "That takes a yard of your own with nothing else to do"
            yard = min(some, key=lambda q: len(self.short(q, STUDY[0])))
        if why := self._yard(yard):
            return why
        lack = self.short(yard, STUDY[0])
        return f"{yard.name} is short of " + " and ".join(
            f"{n} t {GOODS[g][0].lower()}" for g, n in lack.items()) if lack else ""

    def unravel(self, p, yard=None):
        """Has a yard do it: there's nothing left of it afterwards but the plans. Whether it's begun."""
        if self.may_unravel(p, yard):
            return False
        yard = yard or min(self.can_unravel(), key=lambda q: len(self.short(q, STUDY[0])))
        self._use(yard, STUDY[0])
        yard.slips.append(["study", KIND, STYLE, STUDY[1], STUDY[1], 0])
        self.systems[p.system].places.remove(p.id)
        del self.places[p.id]
        for c in self.you.ships:
            if c.builds == p.id:
                c.builds = ""
        self.you.more.pop("karyon", None)
        self.say(f"{p.name} is on its way to {yard.name}, a piece at a time.")
        return True

    def _unravelled(self, yard):
        self.you.more["genome_plans"] = 1
        self.you.lore += 60
        self.say(f"{yard.name} has it: how Genome Corp built a station. A construction ship can build one now.")
        self.note("genome_plans")

    # ------------------------------------------------------------------ modules
    def modules(self, p):
        return modules_of(p) if p is not None else []

    def _keep_modules(self, p, some):
        p.has["modules"] = [m.row() for m in some]

    def has_module(self, p, kind):
        """How many of a kind work there."""
        if p is None or p.kind != KIND:
            return 0
        return sum(r[0] == kind and r[6] <= 0 for r in p.has.get("modules", ()))

    def cost_of_module(self, kind):
        less = 1.0 - 0.06 * self.you.tech.get("building", 0)
        return {g: round(MODULES[kind][g] * less, 1) for g in ("construction", "manufacture", "energy")
                if MODULES[kind][g]}

    def fits_there(self, p, kind, at, turn=0):
        """Why a module can't go somewhere, whatever it costs, or ""."""
        m, some, at = MODULES[kind], self.modules(p), tuple(at)
        if len(some) >= MOST:
            return "There's no more to be built onto it"
        if m["most"] and sum(o.kind == kind for o in some) >= m["most"]:
            return "One's all it can take" if m["most"] == 1 else f"It has {m['most']}, and can't take more"
        taken = {c for o in some for c in cells(o.kind, o.at, o.turn)}
        for c in cells(kind, at, turn):
            if why := _barred(c):
                return why
            if c in taken:
                return "There's something there"
        new = Module(kind, *at, turn=turn % 4)
        if new not in reached(some + [new]):
            return "It has to join on to somewhere one can walk" if m["walk"] else \
                "Its door has to open onto somewhere one can walk"
        return ""

    def turns_for(self, p, kind, at):
        """The ways round it could go there."""
        return [t for t in range(1 if MODULES[kind]["walk"] else 4) if not self.fits_there(p, kind, at, t)]

    def may_raise(self, p, kind, at, turn=0):
        """Why a module can't be built there, or ""."""
        from .universe import GOODS
        if p is None or p.kind != KIND or p.owner != "you":
            return "That takes a Genome station of your own"
        if kind == "drive" and quality(p) < 1.0:
            return "Too much of her is patched. She'd come out in pieces: only one built from new can leave"
        if why := self.fits_there(p, kind, at, turn):
            return why
        lack = self.short(p, self.cost_of_module(kind))
        return "Short of " + " and ".join(f"{n} t {GOODS[g][0].lower()}" for g, n in lack.items()) if lack else ""

    def raise_module(self, p, kind, at, turn=0, look=0):
        """Begins one: the Module, or None."""
        if self.may_raise(p, kind, at, turn):
            return None
        self._use(p, self.cost_of_module(kind))
        m = Module(kind, *map(int, at), turn=turn % 4, look=look, left=float(MODULES[kind]["time"]))
        p.has.setdefault("modules", []).append(m.row())
        return m

    def may_raze(self, p, m):
        """Why a module can't be taken away, or ""."""
        some = [o for o in self.modules(p) if o.at != m.at]
        if len(reached(some)) < len(some):
            return "There's something beyond it"
        if m.kind == "yard" and p.slips:
            return "It's busy"
        return ""

    def raze(self, p, m):
        """Takes one away again. Half of what it was made of is left."""
        if self.may_raze(p, m):
            return False
        self._keep_modules(p, [o for o in self.modules(p) if o.at != m.at])
        for g, n in self.cost_of_module(m.kind).items():
            p.stock[g] = min(p.room.get(g, 0.0), p.stock.get(g, 0.0) + n * 0.5)
        self._lines_there(p)
        self._stores(p)
        return True

    def man(self, p, m, crewed):
        """Puts somebody into a turret, or has it look after itself."""
        some = self.modules(p)
        for o in some:
            if o.at == m.at and o.kind == "turret":
                o.crew = bool(crewed) and (o.crew or self.gunners(p) > sum(q.crew for q in some))
        self._keep_modules(p, some)

    def gunners(self, p):
        """How many turrets could have somebody in them: whoever's posted there and can shoot, and two of its own."""
        own = sum(h["job"] in ("gunner", "marine") for h in self.you.more.get("posted", {}).get(p.id, ()))
        return 2 + own + int(p.has.get("guard", 0))

    def _lines_there(self, p):
        """As many lines as it has factories."""
        n = self.has_module(p, "factory")
        while len(p.works) < n:
            have = {w[0] for w in p.works}
            p.works.append([next(k for k in ("line_construction", "line_manufacture", "line_food", "line_parts",
                                             "line_plates", "line_circuits", "line_energy") if k not in have), 0.0, ""])
        if len(p.works) > n:
            p.works = p.works[:n]

    def _arc_opens(self, p):
        """It's been put right, or built."""
        p.has.setdefault("quality", 1.0)
        p.has.setdefault("modules", [])
        p.has.setdefault("home", homes.new())
        if p.owner == "you" and p.id == self.you.more.get("karyon"):
            self.note("karyon_open")

    # ------------------------------------------------------------------ ships
    def docks(self, p):
        """[(size, place in the core's axes, craft or None)]: the docks outside, and your ships that lie there."""
        here = [c for c in self.you.ships if c.place == p.id and not c.aboard and c.id != self.you.ship]
        out = []
        for z, at in DOCKS:
            c = next((c for c in here if ds.spec_of(c.kind)["size"] == z), None)
            if c is not None:
                here.remove(c)
            out.append((z, at, c))
        return out

    def ship_room(self, p):
        """(how many small and medium ships it holds, how many are in)."""
        n = round((SHIPS + MORE_SHIPS * self.has_module(p, "stores")) * quality(p))
        n += sum(z in "SM" for z, _ in DOCKS)
        return n, sum(c.place == p.id and not c.aboard and ds.spec_of(c.kind)["size"] in "SM" for c in self.you.ships)

    # ------------------------------------------------------------------ what its modules do
    def lift_stops(self, p):
        """[(name, cell)]: the core's own turbolift, and the others."""
        out = [("The core", (0, 0, 0))]
        for m in self.modules(p):
            if m.kind == "turbolift" and m.done:
                near = next((o for n in joined(self.modules(p), m.at) for o in self.modules(p)
                             if o.at == n and o.kind not in ("turbolift", "walkway")), None)
                deck = f"Deck {m.y:+d}" if m.y else "Main deck"
                out.append((f"{deck}, " + (MODULES[near.kind]["name"].lower() if near else self._whereabouts(m)), m.at))
        return out

    @staticmethod
    def _whereabouts(m):
        side = "port side" if m.x < 0 else "starboard side" if m.x > 0 else "aft"
        return f"{side} {abs(m.x) or -m.z}"

    def shot_at(self, p):
        """How much of what's thrown at a station gets through."""
        return 1.0 / (1.0 + 0.8 * self.has_module(p, "shield") * quality(p))

    def battery(self, p):
        """How many times a common station's guns it has, for fights nobody watches."""
        if p.kind != KIND:
            return 1.0
        n = sum((2.0 if r[7] else 1.0) for r in p.has.get("modules", ()) if r[0] == "turret" and r[6] <= 0)
        return (1.0 + n) * quality(p)

    def _arcology_step(self, dt):
        """Some seconds of it."""
        for p in [q for q in self.places.values() if q.kind == KIND]:
            q, some = quality(p), self.modules(p)
            raising = next((m for m in some if not m.done), None)
            if raising is not None:
                raising.left -= dt * q * self.peace(p) * (1.0 + 0.02 * min(25, self.staff(p, "engineer")))
                if raising.left <= 0:
                    raising.left = 0.0
                    if p.owner == "you":
                        self.say(f"{p.name}: {MODULES[raising.kind]['name'].lower()} finished.")
                        self.note("module", raising.kind)
                self._keep_modules(p, some)
                if raising.done:
                    self._lines_there(p)
                    self._stores(p)
            for kind, g, n in (("solar", "energy", ENERGY), ("water", "water", WATER)):
                k = self.has_module(p, kind)
                if k and g in p.room:
                    p.stock[g] = min(p.room[g], p.stock.get(g, 0.0) + n * k * q * dt / 60.0)
            if p.owner != "you":
                continue
            if k := self.has_module(p, "barracks"):
                p.has["guard"] = min(float(round(GUARD * k * q)), p.has.get("guard", 0.0) + k * dt / DRILL)
            if k := self.has_module(p, "hab"):
                self._comes_in(RENT * k * q * dt / 60.0 * max(0.2, p.hull))
            if p.has.get("leap"):
                self._leaping(p, dt)

    def _repelled(self, p, by):
        """Somebody's trying to storm it: whether the barracks see them off."""
        n = p.has.get("guard", 0.0) if p.kind == KIND else 0.0
        if n < 5:
            return False
        lost = max(2, round(n * self.rng.uniform(0.15, 0.4)))
        p.has["guard"], p.hull = max(0.0, n - lost), max(p.hull, 0.35)
        self.say(f"{self._called(by)} tried to storm {p.name}. The barracks threw them out, and lost {lost}.")
        return True

    # ------------------------------------------------------------------ skunkworks
    def may_spy(self, p):
        """[(kind, style, whose)] of the capital ships in its system that drones could look into."""
        if not self.has_module(p, "skunkworks") or p.owner != "you":
            return []
        from .universe import FACTIONS
        out = []
        for a in self.agents.values():
            if a.system != p.system or a.own:
                continue
            style = FACTIONS[a.faction]["style"]
            for k in a.wing:
                k = ds.base(k) if "!" in k else k
                if ds.spec_of(k)["size"] in ("XL", "XXL") and self.design(k, style) is None and \
                        (k, style, a.faction) not in out and k not in ("chimera", ):
                    out.append((k, style, a.faction))
        return out

    def spy(self, p, kind, style):
        """Sends them. Whether they've gone."""
        from .designing import QUEUE, SLIP
        if not any(o[:2] == (kind, style) for o in self.may_spy(p)) or len(p.slips) >= QUEUE or \
                any(s[0] == "spy" for s in p.slips):
            return False
        long = SPY * SLIP[ds.spec_of(kind)["size"]]
        p.slips.append(["spy", kind, style, long, long, 0])
        self.say(f"Drones are away from {p.name}. The {ds.called(kind)} won't know they were there.")
        return True

    # ------------------------------------------------------------------ the drive
    def leap_cost(self, p, system):
        way = self.route(p.system, system) or range(12)
        k = hollow.LEAPS if self.systems[p.system].inside else 1.0  # (a whole world with her)
        return round(k * (LEAP[0] + LEAP[1] * (len(way) - 1)))

    def may_leap(self, p, system):
        """Why the station can't go to another system, or ""."""
        if p is None or p.kind != KIND or p.owner != "you" or not self.has_module(p, "drive"):
            return "That takes a whitehole drive"
        if quality(p) < 1.0:
            return "She'd come out in pieces"
        if p.has.get("leap"):
            return "She's going already"
        if system == p.system:
            return "She's there"
        if not self.systems[system].seen:
            return "Nobody's been there"
        if any(not m.done for m in self.modules(p)):
            return "Not while there's building going on"
        if self.systems[p.system].inside:
            if why := self.may_leap_world(p, system):
                return why
        elif why := self.no_room(system):
            return why
        n = self.leap_cost(p, system)
        return f"It takes {n} t of energy modules" if p.stock.get("energy", 0.0) < n else ""

    def leap(self, p, system):
        """She goes, when the drive's wound up. Whether she will."""
        if self.may_leap(p, system):
            return False
        p.stock["energy"] -= self.leap_cost(p, system)
        p.has["leap"] = [system, SPOOL]
        self.say(f"{p.name}: the drive's winding up. {SPOOL:.0f} seconds to {self.systems[system].name}.")
        return True

    def _leaping(self, p, dt):
        to, left = p.has["leap"]
        p.has["leap"][1] = left = left - dt
        if left > 0:
            return
        del p.has["leap"]
        if self.systems[p.system].inside:
            if why := self.may_leap_world(p, to):
                return self.say(f"{p.name}: the drive's run down. {why}.")
            return self._world_leaps(to)
        old, new = self.systems[p.system], self.systems[to]
        at = self._berth_for(new) if new.bodies else ds.add(self.spots(to)[0].at, (0.0, 3.0e6, 2.0e6))
        if at is None:
            return self.say(f"{p.name}: there's no room at the other end. The drive's run down.")
        old.places.remove(p.id)
        new.places.append(p.id)
        p.system, p.at = to, tuple(at)
        p.body = min(range(len(new.bodies)), key=lambda i: math.dist(new.bodies[i]["at"], at)) if new.bodies else -1
        for a in self.agents.values():  # (whoever was on their way there isn't any more)
            if a.to == p.id or a.here == p.id:
                a.t1 = min(a.t1, self.time)
                if not a.own:
                    a.to = a.here = old.places[0]
        for c in self.you.ships:
            if c.place == p.id:
                c.system = to
        mine = self.you.place == p.id
        if mine:
            self.you.system, new.seen = to, True
        self.you.more["leapt"] = [p.id, old.id, to, mine]  # (for a Scene, and whoever draws it)
        self.say(f"{p.name} is in {new.name}.")
        self.note("leap", str(to))


class Batteries:
    """What a Scene has of them."""

    def _start_batteries(self):
        self._batteries = {}

    def _batteries_step(self, dt):
        """Your stations' turrets."""
        for p in self.near:
            if p.owner != "you":
                continue
            foes = None
            for i, at, good, stray in self._mounts(p):
                key = p.id, i
                wait = self._batteries.get(key, 0.3 * i) - dt
                if wait <= 0:
                    if foes is None:
                        foes = [o for o in self.movers.values()
                                if self._foe(o) and not self.unseen(o.id) and not self._spared(o)]
                    at = ds.add(self.rel(p.at), ds.qturn(self.turned(p), at))
                    wait = self._turret(_Mount(self.turned(p), stray), 4, foes, "you", -9, at, good) if foes else 1.0
                self._batteries[key] = wait

    @staticmethod
    def _mounts(p):
        """[(which, where: the station's axes, how good, how far off it shoots)] of its turrets."""
        if p.kind == KIND:
            return [(i, ds.add(middle_of(m.at), (0.0, 12.0, 0.0)), quality(p), 0.006 if m.crew else 0.022)
                    for i, m in enumerate(modules_of(p)) if m.kind == "turret" and m.done]
        if p.kind == "anchorage":  # (procibattle.anchorage)
            return [(i, m.out((0.0, 18.0, 14.0)), 1.0, 0.016)
                    for i, m in enumerate(anchorage.parts_of(p)) if m.kind == "turret" and m.done]
        return []

    def _has_leapt(self, i, old, to, mine):
        u = self.u
        if mine:
            self.docked, self.landed, self.asked, self.auto, self.target = i, "", None, None, None
            self.movers, self.shots = {}, []
            u.you.place = i
            self.enter(to)
        elif old == u.you.system or to == u.you.system:
            self.near = [p for p in self.near if p.id != i]
            self._slow = 1.0
        self.events.append(("leapt", i, to, mine))


class _Mount:
    """What a turret stands on."""
    kind = ""
    vel = (0.0, 0.0, 0.0)

    def __init__(self, q, stray):
        self.spec, self.q, self.stray = dict(ds.CLASSES["cruiser"], long=30), q, stray  # (stray: how far off it shoots)


def some_modules(seed=0):
    """What one that's somebody else's (a made universe's) has."""
    r = random.Random(f"arcology-{seed}")
    out = [Module("concourse", 3, 0, 0), Module("walkway", 4, 0, 0), Module("walkway", 5, 0, 0),
           Module("factory", 6, 0, 0, 3, r.randrange(3)), Module("solar", 4, 0, 1, 2), Module("turret", 5, 0, -1, 0),
           Module("concourse", -3, 0, 0), Module("walkway", -4, 0, 0), Module("hab", -5, 0, 0),
           Module("turret", -6, 0, 0, 1), Module("solar", -4, 0, -1, 0), Module("water", -4, 0, 1, 2),
           Module("walkway", 0, 0, -2), Module("shield", 0, 0, -3, 0)]
    return [m.row() for m in out]


__all__ = ["CELL", "DOCKS", "KIND", "LOOKS", "MODULES", "OLD", "PORTS", "STUDY", "WAYS", "Arcologies", "Batteries",
           "Module",
           "boxes", "cells", "joined", "middle_of", "modules_of", "quality", "reach_of", "reached", "some_modules"]
