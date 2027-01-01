"""On foot in procibattle.universe: walking whole planets, their creatures, landmarks, camps and homesteads, errands,
mining, crafting, a base of your own, and the people in stations and towns. Rules only: a game gives it the controls and
draws what it says. Needs numpy (for procibattle.worldground).

    from procibattle import outland, universe
    u = universe.Universe(seed=7)
    town = next(p for p in u.spots() if p.kind == "town")
    land = outland.Outland(u, town.body, at=town)          # makes the planet's Ground, its towns' places cleared
    land.step(1 / 60, move=(0, 1), run=True, jump=False, look=(0.0, 0.0), fire=False, dig=False, scan=False)
    land.p, land.up, land.ahead                            # you: metres from the planet's middle, its own axes
    for m in land.mobs.values(): m.kind, m.p, m.way, m.clip, m.look    # creatures, raiders, machines, people
    land.nodes, land.things, land.sites                    # what can be mined, what can be used, and what's about
    t = land.near(); land.use(t)                           # a crate, a relic, a door, somebody to talk to...
    for e in land.take(): ...                              # ("got", item, n), ("hurt", how), ("site", site), ...

Caves and digging are procibattle.underground's (land.cave, land.go_under(site), land.pit(direction)), and creatures of
your own procibattle.taming's (land.pets, land.feed(mob), land.mount): both are parts of an Outland.

What you own on foot is in u.you.pack (ITEMS), and all else in u.you.more["foot"], so it's saved with the universe. It
steps nothing of the universe's: skirmish.Scene.step() (or Universe.step) goes on beside it.

    deck = outland.Deck(interior, "league", seed=3)        # the people in a hifi.rooms.Interior: .folk
    deck.step(dt); deck.walk((dx, dz)); deck.near()        # you among them: .at, .y
"""
import contextlib
import itertools
import math
import random
from dataclasses import dataclass, field, replace

import numpy as np

from . import citylife, citywork, cybercity, cybernetics, features, robots, touching
from . import deepspace as ds
from . import genome
from . import landing as L
from . import mechs
from . import space as S
from . import worldground
from . import strongholds
from .barrage import Barrage
from .groundwork import Groundworks, ores_of
from .mechs import Pilots
from .names import Names
from .taming import Tamer
from .underground import Delver
from .warding import Warded
from .universe import CLIMATE, FACTIONS

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
ZERO = (0.0, 0.0, 0.0)

# what's carried on foot: name, what one is worth, how many go in a slot
ITEMS = {
    "stone": ("Stone", 3, 100), "ore": ("Ore", 9, 100), "silica": ("Silica", 8, 100), "ice": ("Ice", 5, 100),
    "timber": ("Timber", 6, 100), "fibre": ("Fibre", 4, 100), "resin": ("Resin", 14, 50),
    "crystal": ("Crystal", 45, 50), "scrap": ("Scrap", 12, 50), "metal": ("Metal", 24, 50), "glass": ("Glass", 20, 50),
    "circuit": ("Circuit", 60, 20), "meat": ("Meat", 11, 20), "pelt": ("Pelt", 30, 20), "meal": ("Meal", 26, 10),
    "medkit": ("Medkit", 90, 10), "filter": ("Filter", 55, 10), "cell": ("Cell", 2, 200), "relic": ("Relic", 420, 5),
    "parcel": ("Parcel", 0, 1), "grenade": ("Grenade", 70, 10), "copper": ("Copper ore", 11, 100),
    "nickel": ("Nickel ore", 13, 100), "titan": ("Titanium ore", 21, 100), "gold": ("Gold", 58, 50),
    "gem": ("Gemstone", 95, 50)
}
RECIPES = {  # {what: (how many, what it takes)}
    "metal": (1, {"ore": 3}), "glass": (1, {"silica": 3}), "meal": (1, {"meat": 1, "fibre": 2}),
    "cell": (20, {"ore": 2, "resin": 1}), "filter": (1, {"fibre": 6, "resin": 1}),
    "medkit": (1, {"fibre": 4, "resin": 2}), "circuit": (1, {"metal": 1, "glass": 1, "crystal": 1}),
    "grenade": (2, {"metal": 1, "resin": 1})
}
GEAR = {  # tracks of upgrades: name, what a step does
    "suit": ("Suit", "+35 shield, and lasts longer out there"), "pack": ("Pack", "+4 slots"),
    "jet": ("Jet pack", "Burns longer"), "cutter": ("Cutter", "Cuts half as fast again"),
    "gun": ("Guns", "+25% damage"), "scanner": ("Scanner", "Sees half as far again")
}
GEAR_COST = [(400, {"metal": 4, "fibre": 6}), (1100, {"metal": 8, "circuit": 1}), (2600, {"metal": 14, "circuit": 3}),
             (6000, {"metal": 24, "circuit": 6, "relic": 1})]
GUNS = {  # damage, shots a second, how far, spread, cells a shot, pellets, price
    "pistol": (17, 3.6, 90, 0.010, 1, 1, 0), "rifle": (15, 9.0, 220, 0.013, 1, 1, 1400),
    "scatter": (11, 1.4, 40, 0.060, 4, 8, 1800), "lance": (130, 0.8, 500, 0.001, 8, 1, 4200),
    "needler": (9, 16.0, 110, 0.024, 1, 1, 2600), "marksman": (64, 1.5, 420, 0.002, 3, 1, 3600),
    "thumper": (90, 0.9, 150, 0.010, 10, 1, 7800)  # (what it throws bursts: BURST metres wide)
}
GUN_NAMES = {"pistol": "Pistol", "rifle": "Rifle", "scatter": "Scatter gun", "lance": "Lance", "needler": "Needler",
             "marksman": "Marksman's rifle", "thumper": "Thumper"}
BURST = 5.0
GRENADE = (110, 5.5, 2.2)  # what one does, how many metres wide, and how long it takes when it doesn't hit anybody
KNIFE = (34, 1.1)  # what a blow does, and how far a knife reaches from the hand
SKIFF = 2600
PIECES = {  # a base's: name, what it takes. They stand on a grid of 4 m, 3.2 m a floor
    "floor": ("Floor", {"stone": 6}), "wall": ("Wall", {"stone": 5}), "window": ("Window", {"stone": 3, "glass": 1}),
    "doorway": ("Doorway", {"stone": 4}), "roof": ("Roof", {"timber": 4, "fibre": 4}),
    "stair": ("Stair", {"stone": 6, "timber": 2}), "lamp": ("Lamp", {"glass": 1, "metal": 1}),
    "crate": ("Crate", {"timber": 8}), "bench": ("Workbench", {"timber": 6,
                                                               "metal": 3}), "bed": ("Bed", {"timber": 4, "fibre": 10}),
    "extractor": ("Extractor", {"metal": 8,
                                "circuit": 1}), "planter": ("Planter", {"timber": 4, "glass": 2, "fibre": 6}),
    "beacon": ("Beacon", {"metal": 2, "crystal": 1}), "turret": ("Turret", {"metal": 10, "circuit": 2}),
    "pad": ("Landing pad", {"stone": 60, "metal": 10}), "fire": ("Heater", {"stone": 4, "resin": 1})
}
GRID, STOREY, REACH = 4.0, 3.2, 40.0
SIDES = ("wall", "window", "doorway")  # they stand on an edge: r 0 north, 1 east, 2 south, 3 west
# each kind of planet's ground: what's in it (weights), and what a storm there's called
VEINS = {
    "terran": dict(stone=3, ore=3, silica=1, tree=6,
                   crystal=.2), "ocean": dict(stone=3, ore=2, silica=2, tree=5,
                                              crystal=.3), "jungle": dict(stone=2, ore=2, tree=9, crystal=.3),
    "city": dict(stone=2, ore=3, scrap=5, tree=2,
                 crystal=.2), "desert": dict(stone=3, ore=3, silica=5, tree=1,
                                             crystal=.4), "arid": dict(stone=4, ore=5, silica=3, tree=.6, crystal=.6),
    "ice": dict(stone=2, ore=3, ice=6, tree=.6,
                crystal=.8), "tundra": dict(stone=3, ore=3, ice=3, tree=3,
                                            crystal=.3), "lava": dict(stone=5, ore=6, crystal=1.2),
    "toxic": dict(stone=2, ore=3, tree=5, crystal=.8,
                  silica=1), "barren": dict(stone=5, ore=5, silica=3, ice=1,
                                            crystal=.7), "crystal": dict(stone=2, ore=3, silica=2, crystal=4, tree=1)
}
STORMS = {
    "terran": "rain", "ocean": "rain", "jungle": "rain", "city": "rain", "desert": "dust", "arid": "dust",
    "ice": "snow", "tundra": "snow", "lava": "ash", "toxic": "acid", "barren": "", "crystal": "glitter"
}
HARSH = {
    "lava": 1.5, "toxic": 1.3, "ice": 0.9, "arid": 0.5, "crystal": 0.6, "barren": 0.7, "desert": 0.15, "tundra": 0.2
}
PLANS = {  # each way creatures are built: height (m), how fast it runs, how bold it's likely to be, how it hits
    "runner": (1.1, 7.0, 0.2, 9), "brute": (2.1, 5.6, 0.7, 26), "hopper": (0.8, 5.0, 0.1, 6),
    "strider": (3.6, 5.5, 0.2, 22), "crawler": (0.6, 4.8, 0.7, 12), "flyer": (0.9, 8.0, 0.4, 9),
    "floater": (1.4, 1.6, 0.0, 0)
}
SITES = {  # what's come upon out there: names, how likely, how far round it's level
    "camp": (["Reaver camp", "Bandit hollow",
              "Smugglers' cache"], 2.0, 22), "ruin": (["Old foundations", "Silent court", "Broken ring"], 1.6, 26),
    "wreck": (["Downed freighter", "Crashed lander", "Old wreck"], 1.6, 0), "homestead": (["Homestead"], 2.2, 34),
    "nest": (["Nest", "Den"], 1.3, 0), "stone": (["Standing stone",
                                                  "Black slab"], 0.8, 8), "lost": (["Distress call"], 1.0, 0),
    "vein": (["Crystal field", "Rich vein"], 1.0, 0), "bones": (["Great bones", "Giant's ribs"], 0.7, 0),
    "vault": (["Genome Corp vault"], 0.0, 46),  # (one in each game, or none: procibattle.genome)
    "front": (["Front line", "Torn ground"], 0.0, 0)  # (where two peoples fight: it's in place of something else)
}
CELL_NODE, CELL_HERD, CELL_SITE = 110.0, 420.0, 2400.0
EYE = 1.68


@dataclass
class Species:
    key: str
    name: str
    plan: str
    seed: int
    size: float
    bold: float
    herd: int
    climate: str
    night: bool


@dataclass
class Node:
    key: str
    kind: str  # stone, ore, silica, ice, crystal, scrap or tree
    p: tuple
    seed: int
    size: float
    left: float


@dataclass
class Site:
    key: str
    kind: str
    name: str
    d: tuple  # its direction from the planet's middle
    seed: int
    p: tuple = ()
    owner: str = ""
    style: str = ""
    buildings: list = field(default_factory=list)  # [(kind, seed, (x, z) from its middle: east and south, yaw)]


@dataclass
class Thing:
    """Something to walk up to and use."""
    key: str
    kind: str  # crate, relic, tablet, stone, lost, bones, door, folk, skiff, ship, or a base's piece
    p: tuple
    name: str
    site: object = None
    seed: int = 0
    reach: float = 3.0
    more: dict = field(default_factory=dict)


@dataclass
class Mob:
    id: int
    kind: str  # beast, raider, warden, folk
    p: tuple
    way: tuple  # where it faces, along the ground
    seed: int
    health: float
    most: float
    species: object = None
    size: float = 1.8
    clip: str = "idle"
    speed: float = 0.0
    mode: str = "idle"  # idle, roam, flee, fight, down
    home: tuple = ZERO
    goal: tuple = ()
    t: float = 0.0  # till it thinks again
    wait: float = 0.0  # till it can hit
    lift: float = 0.0  # how high it flies
    look: dict = field(default_factory=dict)  # for whoever draws it: people, role, style
    site: str = ""
    name: str = ""
    herd: str = ""
    down: float = 0.0
    phase: float = 0.0
    trust: int = 0  # how often you've fed it
    pet: int = 0  # which of your creatures it is
    prey: int = 0  # whom it's after, for you
    whose: int = -1  # whose program has it: a friend's seat (procibattle.caravan), or this one
    friend: int = 0  # it is a friend: their seat + 1
    aside: tuple = ()  # it's going round something: (which way, for how long so far)
    grip: object = None  # a hand has it (procibattle.touching.Hold)


def foot(u):
    """How you are on foot (kept in the universe's save)."""
    f = u.you.more.setdefault("foot", {})
    for k, v in dict(health=100.0, shield=60.0, suit=1.0, jet=1.0, gear={}, guns=["pistol"], gun="pistol", taken={},
                     known=[], skiff=None, bases=[], bed=None, at=None, slots=17, errands=[]).items():
        f.setdefault(k, v)
    if not u.you.pack and not f.get("begun"):
        u.you.pack.update(cell=120, medkit=2, filter=2, meal=2, grenade=2)
    f["begun"] = True
    return f


def slots(pack):
    return sum(math.ceil(n / ITEMS[g][2]) for g, n in pack.items() if n > 0)


def give(u, item, n):
    """Into your pack: gives how many fitted."""
    f, pack, got = foot(u), u.you.pack, 0
    most = f["slots"] + 4 * f["gear"].get("pack", 0)
    step = ITEMS[item][2]
    n = int(n)
    while got < n:
        have = pack.get(item, 0)
        free = (step - have % step) % step + (most - slots(pack)) * step
        k = min(n - got, free)
        if k <= 0:
            break
        pack[item] = have + k
        got += k
    return got


def spend(u, what, really=True):
    """Whether you have all of {item: n}; and it's gone, if really."""
    pack = u.you.pack
    if any(pack.get(g, 0) < n for g, n in what.items()):
        return False
    if really:
        for g, n in what.items():
            pack[g] -= n
            if pack[g] <= 0:
                del pack[g]
    return True


def craft(u, item):
    """At a bench: gives how many were made (0: something's missing, or there's no room)."""
    n, what = RECIPES[item]
    if not spend(u, what, False):
        return 0
    spend(u, what)
    got = give(u, item, n)
    if not got:
        for g, k in what.items():
            give(u, g, k)
    else:
        u.note("craft", item, got)
    return got


def upgrade_cost(u, track):
    """(credits, {item: n}) of a track's next step, or None at the top."""
    k = foot(u)["gear"].get(track, 0)
    return GEAR_COST[k] if k < len(GEAR_COST) else None


def upgrade(u, track):
    """A step up a track of gear, for credits and what it takes. Gives whether."""
    c = upgrade_cost(u, track)
    if c is None or u.you.money < c[0] or not spend(u, c[1]):
        return False
    u.you.money -= c[0]
    g = foot(u)["gear"]
    g[track] = g.get(track, 0) + 1
    u.note("gear", track)
    return True


def price(item, side="buy", like=0.0):
    """What one costs you, or brings."""
    p = ITEMS[item][1]
    return max(1, round(p * (1.25 - 0.1 * like))) if side == "buy" else max(1 if p else 0, round(p *
                                                                                                 (0.8 + 0.1 * like)))


FOR_SALE = {  # what counters have for somebody on foot
    "goods": ("medkit", "filter", "meal", "cell", "metal", "glass", "circuit", "timber", "stone"), "bar": ("meal", ),
    "arms": ("cell", "medkit", "grenade"), "healing": ("medkit", "filter"),
    "crafting": ("metal", "glass", "circuit", "resin")
}


def buy(u, item, n=1):
    """Gives how many you got."""
    cost = price(item)
    n = min(int(n), int(u.you.money // cost))
    got = give(u, item, n) if n > 0 else 0
    u.you.money -= got * cost
    return got


def sell(u, item, n=1):
    n = min(int(n), int(u.you.pack.get(item, 0)))
    if n <= 0 or not ITEMS[item][1]:
        return 0
    spend(u, {item: n})
    u.you.money += n * price(item, "sell")
    return n


def buy_gun(u, gun):
    f = foot(u)
    if gun in f["guns"] or u.you.money < GUNS[gun][6]:
        return False
    u.you.money -= GUNS[gun][6]
    f["guns"].append(gun)
    f["gun"] = gun
    return True


def eat(u, item):
    """A medkit, a meal or a filter: gives whether it did anything."""
    f, well = foot(u), cybernetics.most(u)
    what = {"medkit": ("health", 60.0, well), "meal": ("health", 25.0, well), "filter": ("suit", 0.6, 1.0)}[item]
    if what[0] == "health" and cybernetics.trades(u):  # (there's nobody in there to feed)
        return False
    if f[what[0]] >= what[2] * 0.97 or not spend(u, {item: 1}):
        return False
    f[what[0]] = min(what[2], f[what[0]] + what[1])
    return True


def species_of(u, system, body):
    """What lives on a planet: [Species], the same each time."""
    b = u.systems[system].bodies[body]
    climate = CLIMATE.get(b["kind"])
    if climate is None:
        return []
    on = "hollow" if b.get("hollow") else body
    r = random.Random(f"species-{u.seed}-{b['seed']}-{on}")
    names = Names(r.randrange(1 << 30), "frost")
    plans = ["runner", "brute", "hopper", "strider", "crawler", "flyer", "floater"]
    r.shuffle(plans)
    out = []
    for i, plan in enumerate(plans[:r.randrange(5, 8)]):
        tall, _, bold, _ = PLANS[plan]
        bold = max(0.0, min(1.0, bold + r.uniform(-0.2, 0.3)))
        herd = {"brute": 2, "strider": 3, "crawler": 5, "floater": 3}.get(plan, 6)
        out.append(
            Species(f"{system}:{body}:{i}" if on == body else f"hollow:{i}", names.word(), plan, r.randrange(1, 9),
                    round(tall * r.uniform(0.75, 1.4), 2), bold, max(1, herd + r.randrange(-1, 3)), climate,
                    r.random() < 0.3))
    return out


class Outland(Delver, Groundworks, Tamer, Pilots, Barrage, strongholds.Footholds, citywork.Fixers, citylife.Townsfolk,
              robots.Impostors, touching.Handled, Warded):
    """See the module doc. at: where you stand: a town, or a direction from the planet's middle (its own axes)."""

    def __init__(self, u, body, at=None, ground=None, system=None):
        self.u, self.system = u, u.you.system if system is None else system
        self.body, self.info = body, u.systems[self.system].bodies[body]
        self.kind = self.info["kind"]
        self.ground = ground if ground is not None else make_ground(u, self.system, body)
        self.R, self.sea = float(self.ground.R), self.ground.sea
        self.gravity = self.info["gravity"]
        self.f = foot(u)
        self.key = f"{self.system}:{body}" if not self.info.get("hollow") else "hollow"  # (it may go elsewhere)
        self.rng = random.Random(f"land-{u.seed}-{self.key}-{u.time}")
        self.species = species_of(u, self.system, body)
        self.tiles, self.mobs, self.nodes, self.things, self.sites = {}, {}, {}, {}, {}
        self.shared, self.whom = None, None  # friends on this ground; and which of them a mob's going for
        if u.shared is not None:
            from .caravan import Caravan
            if u.shared.land is not None:
                u.shared.land.leave()
            self.shared = u.shared.land = Caravan(self, u.shared)
        self.cells, self.events, self.next, self.marks = {}, [], 1, {}
        self.towns = [p for p in u.spots(self.system) if p.kind == "town" and p.body == body]
        self.vel, self.pitch, self.on, self.riding, self.water = ZERO, 0.0, True, False, 0.0
        self.calm, self.wait, self.kick, self.scan_t, self.dig_t, self.slow = 9.0, 0.0, 0.0, 0.0, 0.0, 0.0
        self._stand_in = {}  # (where buildings are, for whoever goes round them)
        self.sheltered, self.walls, self.beam, self.clip, self.speed, self.dead = False, None, None, "idle", 0.0, False
        self.town_layouts, self.town_mobs, self.jetting = {}, {}, False
        self._city_start()
        self._mech_start()
        self._barrage_start()
        for b in self.bases():
            self._level(b)
        self._dig_all()
        self._start_delfs()
        at = getattr(at, "way", None) or (at if at is not None else self._start())
        d = tuple(map(float, worldground.unit(at)))
        self._find_city(d)
        self.p, self.up = mul(d, self.R + self.high(d)), d
        self.ahead = self._flat(tuple(worldground.north(np.array(d))))
        self._around()

    def _start(self):
        if self.towns:
            return self.towns[0].way
        return self.ground.dry(S.direction(12.0, 40.0))

    # ------------------------------------------------------------------ the ground
    def _face(self, d):
        """(face, a, b): where a direction is on the cube, a and b from -1 to 1."""
        k = max(range(6), key=lambda i: dot(d, L.FACES[i][0]))
        n, a, b = L.FACES[k]
        m = dot(d, n)
        return k, dot(d, a) / m, dot(d, b) / m

    def _tile(self, key):
        """17 x 17 heights over 32 m or so of the ground."""
        t = self.tiles.get(key)
        if t is None:
            f, i, j, n = key
            N, U, V = (np.array(x, float) for x in L.FACES[f])
            x = (np.arange(18) / 16.0)
            a, b = (i + x) * 2 / n - 1, (j + x) * 2 / n - 1
            d = N + a[None, :, None] * U + b[:, None, None] * V
            d = d / np.linalg.norm(d, axis=-1, keepdims=True)
            # (pits are finer than this: they're added after)
            t = self.ground.elevation(d, dug=False).tolist(), self._digs_by(key)
            if len(self.tiles) > 900:
                for k in list(self.tiles)[:300]:
                    del self.tiles[k]
            self.tiles[key] = t
        return t

    def _digs_by(self, key):
        mid = self._in(key, 0.5, 0.5)
        return [(tuple(at.tolist()), *q) for at, *q in self.ground.digs if math.dist(at, mid) * self.R < 45 + q[2] *
                1.5]

    def high(self, d):
        """The ground's height at a direction (quick: from tiles), or the floor's of the cave you're in."""
        if self.cave is not None:
            return self._cave_high(d)
        top = self._face_high(d)
        return self._dug_floor(d, top) if self.delfs else top

    def _face_high(self, d):
        """The same, of the ground's own face, whatever has been dug in it."""
        f, a, b = self._face(d)
        n = int(self.R * math.pi / 2 / 36.0)
        x, y = (a + 1) / 2 * n, (b + 1) / 2 * n
        i, j = min(n - 1, max(0, int(x))), min(n - 1, max(0, int(y)))
        t, pits = self._tile((f, i, j, n))
        low = 0.0
        for at, deep, a, b, lip in pits:
            far = math.dist(at, d) * self.R
            v = (far - a) / (b - a)
            if lip:
                low -= lip * math.exp(-((far / b - 1.0) / worldground.RIM) ** 2)
            if v < 1.0:
                v = max(0.0, v)
                low += deep * (1.0 - v * v * (3 - 2 * v))
        x, y = (x - i) * 16, (y - j) * 16
        i, j = min(16, int(x)), min(16, int(y))
        x, y = x - i, y - j
        low -= self._on_pad(d) if self.city is None else self._street(d)
        return (t[j][i] * (1 - x) + t[j][i + 1] * x) * (1 - y) + (t[j + 1][i] * (1 - x) + t[j + 1][i + 1] * x) * y - low

    def _on_pad(self, d):
        """How far a town's landing pad stands out of the ground there."""
        for p in self.towns:
            if p.id in self.town_layouts and math.dist(p.way, d) * self.R < 400 and not cybercity.is_one(p):
                for b in self.town_layouts[p.id].places:
                    if b.kind.startswith("pad") and math.dist(self.put_flat(p.way, *b.at), d) * self.R < b.r - 1.5:
                        return strongholds.PAD
        return 0.0

    def slope(self, d, step=1.2):
        """The way straight off the ground there."""
        e = unit((d[2], 0.0, -d[0]), (1.0, 0.0, 0.0))
        n = cross(d, e)
        k = step / self.R
        dx = self.high(unit(add(d, e, k))) - self.high(unit(add(d, e, -k)))
        dy = self.high(unit(add(d, n, k))) - self.high(unit(add(d, n, -k)))
        return unit(add(add(d, e, -dx / (2 * step)), n, -dy / (2 * step)))

    def _flat(self, v, up=None):
        up = up or self.up
        return unit(sub(v, mul(up, dot(v, up))), unit(cross(up, (0.31, 0.2, 0.93))))

    def put(self, d, east=0.0, south=0.0, lift=0.0):
        """The place so many metres east and south of a direction, on the ground."""
        e = unit((d[2], 0.0, -d[0]), (1.0, 0.0, 0.0))
        n = cross(d, e)
        d = unit(add(add(d, e, east / self.R), n, -south / self.R))
        return mul(d, self.R + self.high(d) + lift)

    def _keys(self, across):
        """The cells round you."""
        n = max(4, int(self.R * math.pi / 2 / across))
        e = unit((self.up[2], 0.0, -self.up[0]), (1.0, 0.0, 0.0))
        m, out = cross(self.up, e), {}
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                f, a, b = self._face(unit(add(add(self.up, e, i * across * 0.9 / self.R), m,
                                              j * across * 0.9 / self.R)))
                out[(f, int((a + 1) / 2 * n), int((b + 1) / 2 * n), n)] = 1
        return list(out)

    def _in(self, key, x, y):
        f, i, j, n = key
        a, b = (i + x) * 2 / n - 1, (j + y) * 2 / n - 1
        N, U, V = L.FACES[f]
        return unit(add(add(N, U, a), V, b))

    # ------------------------------------------------------------------ the day and the weather
    def sun(self, scene=None):
        """How high the sun stands: 1 overhead, 0 at the edge of the world."""
        at = self.info["at"]
        if scene is not None:
            b = scene.space.bodies[self.body + 1]
            return dot(self.up, b.inside(unit(mul(b.at, -1.0))))
        a = self.u.time * 2 * math.pi / self.info["day"]
        q = ds.qabout(unit(self.info["axis"]), -a)
        return dot(self.up, ds.qturn(q, unit(mul(at, -1.0))))

    def weather(self):
        """(what kind of storm, how hard it's blowing: 0 to 1), the same everywhere within some way of you."""
        kind = STORMS.get(self.kind, "")
        if not kind or self.cave is not None:
            return "", 0.0
        t = self.u.time / 420.0 + self.info["seed"] % 97 + 3.0 * self.up[0] + 2.0 * self.up[2]
        v = math.sin(t) + 0.6 * math.sin(t * 2.17 + 1.3) + 0.4 * math.sin(t * 4.3)
        return kind, max(0.0, min(1.0, (v - 0.75) * 1.6))

    def harsh(self):
        """How fast being out here wears your suit down (1: ten minutes of it)."""
        if self.cave is not None or self.delfs and self.covered():
            return 0.0
        kind, storm = self.weather()
        h = HARSH.get(self.kind, 0.0)
        if storm:
            h += storm * {"rain": 0.0, "dust": 0.7, "snow": 0.8, "ash": 1.2, "acid": 1.5, "glitter": 0.5}[kind]
        if self.sun() < -0.1 and self.kind in ("desert", "arid", "ice", "tundra", "barren"):
            h += 0.4
        if self.water > EYE:
            h = max(h, 4.0)
        return h

    # ------------------------------------------------------------------ what's about
    def _around(self):
        """What's near you is made real, and what's far off is let go."""
        keep, u = set(), self.u
        self._pets_about()
        if self.cave is not None:  # (it's all there from the start)
            for m in [m for m in self.mobs.values() if m.mode == "down" and m.down > 40]:
                del self.mobs[m.id]
            return
        self._find_city()
        self._city_about()
        self._mechs_about()
        self._fallen_about()
        self._find_vault()
        self._find_caves(keep)
        self._delfs_about()
        for k in self._keys(CELL_SITE):
            keep.add(("s", *k))
            if ("s", *k) not in self.cells:
                self.cells["s", *k] = 1
                s = site_in(self, k)
                if s is not None:
                    self._found_ground(s)
                    self.sites[s.key] = s
        for k in self._keys(CELL_NODE):
            c = ("n", *k)
            keep.add(c)
            if c not in self.cells:
                self.cells[c] = self._nodes_of(k)
        if all(math.acos(min(1.0, dot(self.up, p.way))) * self.R > 460 + 0.5 * citylife.reach(p) for p in self.towns):
            for k in self._keys(CELL_HERD):
                c = ("h", *k)
                keep.add(c)
                if c not in self.cells:
                    self.cells[c] = 1
                    with self._of(f"{self.key}/h{k}", lambda c=c: c in self.cells):
                        self._herd(k)
        for c in [c for c in self.cells if c not in keep]:
            v = self.cells.pop(c)
            if c[0] == "n":
                for n in v:
                    self.nodes.pop(n, None)
        for s in list(self.sites.values()):
            d = math.dist(s.p, self.p)
            if d > CELL_SITE * 3:
                self._close(s)
                del self.sites[s.key]
            elif d < (1000 if s.kind == "front" else 420) and s.key not in self.marks:
                self._open(s)
            elif d > (1300 if s.kind == "front" else 700) and s.key in self.marks:
                self._close(s)
            if d < 90 and s.key not in self.f["known"] or d < 90 and self.marks.get(s.key) == 1:
                if s.key not in self.f["known"]:
                    self.f["known"].append(s.key)
                    if len(self.f["known"]) > 3000:
                        del self.f["known"][:500]
                    self.events.append(("site", s))
                    u.note("landmark", s.kind)
                self.marks[s.key] = 2
                u.note("site", s.key)
                if s.kind == "homestead":
                    u.note("visit", s.key)
        for p in self.towns:
            if cybercity.is_one(p):
                self._visit_city(p)
                continue
            q = mul(p.way, self.R +
                    self.high(p.way)) if math.acos(min(1.0, dot(self.up, p.way))) * self.R < 900 else None
            if q is not None and strongholds.is_one(p):
                self.layout(p)
            if q is not None and p.id not in self.town_mobs:
                with self._of(p.id, lambda p=p: p.id in self.town_mobs):
                    self._people_of(p)
            elif q is None and p.id in self.town_mobs:
                for i in self.town_mobs.pop(p.id):
                    self.mobs.pop(i, None)
                self.things = {k: t for k, t in self.things.items() if t.more.get("town") != p.id}
            if q is not None and math.dist(q, self.p) < 60 + 40 * p.size and self.marks.get(p.id) != 1:
                self.marks[p.id] = 1
                p.known = True
                u.note("visit", p.id)
                self.events.append(("town", p))
            elif q is None:
                self.marks.pop(p.id, None)
        for m in list(self.mobs.values()):
            if m.kind == "beast" and math.dist(m.p, self.p) > 700 and not m.pet or m.mode == "down" and \
                    m.down > (400 if m.kind == "mech" else 40):
                del self.mobs[m.id]
        for b in self.bases():
            self._show(b)

    def _nodes_of(self, k):
        r, keys = random.Random(f"n-{self.u.seed}-{self.info['seed']}-{k}"), []
        veins = dict(VEINS[self.kind])
        for g, many in zip(ores_of(self.kind, self.info["seed"]), (1.6, 0.9, 0.5)):  # (its own sorts of ore)
            veins[g] = veins.get(g, 0.0) + many
        taken, now = self.f["taken"], self.u.time
        for i in range(r.randrange(3, 8)):
            x, y, kind = r.random(), r.random(), r.choices(list(veins), list(veins.values()))[0]
            seed, big = r.randrange(1, 9), r.uniform(0.7, 1.5)
            key = f"{self.key}/n{'.'.join(map(str, k))}.{i}"
            if key in taken and now - taken[key] < 2400:
                continue
            d = self._in(k, x, y)
            h = self.high(d)
            if self.sea and h < 0.6 or self.built(d, 6.0):
                continue
            taken.pop(key, None)
            self.nodes[key] = Node(key, kind, mul(d, self.R + h), seed, big,
                                   {"tree": 14, "crystal": 6}.get(kind, 12) * big)
            keys.append(key)
        return keys

    def built(self, d, off=0.0):
        """Whether somewhere's in a town, a homestead or your base."""
        for at, r, blend, _ in self.ground.flats:
            if math.dist(d, at) * self.R < r + off:
                return True
        return False

    def _herd(self, k):
        r = random.Random(f"h-{self.u.seed}-{self.info['seed']}-{k}-{int(self.u.time // 1800)}")
        if not self.species or r.random() > 0.55 or len([m for m in self.mobs.values() if m.kind == "beast"]) > 26:
            return
        s, d = r.choice(self.species), self._in(k, r.random(), r.random())
        if s.night and self.sun() > 0.15 or self.built(d, 60.0) or math.dist(mul(d, self.R + self.high(d)),
                                                                             self.p) < 45:
            return
        if self.sea and self.high(d) < 1.0:
            return
        for _ in range(s.herd):
            self._beast(s, self.put(d, r.uniform(-14, 14), r.uniform(-14, 14)), str(k))

    @contextlib.contextmanager
    def _of(self, src, still):
        """While what a place has is made: its friends may have it already (procibattle.caravan)."""
        if self.shared is not None:
            self.shared.begins(src, still)
        yield
        if self.shared is not None:
            self.shared.ends()

    def _mob(self, kind, p, seed, health, **more):
        i, self.next = self.next, self.next + 1
        if self.shared is not None:
            i = self.shared.new_id()
        a = self.rng.uniform(0, 2 * math.pi)
        up = unit(p)
        e = self._flat((1.0, 0.0, 0.0), up)
        m = Mob(i, kind, p, add(mul(e, math.cos(a)), cross(up, e), math.sin(a)), seed, health, health, home=p,
                phase=self.rng.uniform(0, 9), **more)
        if self.shared is None or i not in self.mobs and not self.shared.has():
            self.mobs[i] = m
        return m

    def _beast(self, s, p, herd=""):
        m = self._mob("beast", p, s.seed, 22 + 34 * s.size**1.3, species=s, size=s.size, herd=herd, name=s.name)
        if s.plan in ("flyer", "floater"):
            m.lift = self.rng.uniform(2.0, 9.0) if s.plan == "flyer" else self.rng.uniform(0.6, 2.0)
        return m

    # ------------------------------------------------------------------ landmarks
    def _found_ground(self, s):
        r = SITES[s.kind][2]
        if r and not any(math.dist(s.d, f[0]) * self.R < 5 for f in self.ground.flats):
            self.ground.flat(np.array(s.d), radius=r, blend=r * 0.9)
            self._forget(s.d, r * 2)
        s.p = mul(s.d, self.R + self.high(s.d))

    def _forget(self, d, r):
        """The heights near a place have changed."""
        for (f, i, j, n) in [k for k in self.tiles]:
            if math.dist(self._in((f, i, j, n), 0.5, 0.5), d) * self.R < r + 60:
                del self.tiles[f, i, j, n]
        self.changed = (d, r)

    def _open(self, s):
        """A landmark's people, beasts and things are there now."""
        self.marks[s.key] = 1
        with self._of(s.key, lambda: s.key in self.marks):
            self._fill(s)

    def _fill(self, s):
        r, taken, u = random.Random(f"o-{s.seed}"), self.f["taken"], self.u
        gone = taken.get(s.key + "!") is not None and u.time - taken[s.key + "!"] < 7200

        def thing(kind, x, z, name, reach=3.0, **more):
            key = f"{s.key}/{kind}{x:.0f}.{z:.0f}"
            if key not in taken:
                self.things[key] = Thing(key, kind, self.put(s.d, x, z), name, s, r.randrange(1 << 20), reach, more)

        def ring(a, b):
            t, q = r.uniform(0, 2 * math.pi), r.uniform(a, b)
            return math.sin(t) * q, math.cos(t) * q

        if s.kind == "vault":
            self._open_vault(s)
        if s.kind == "camp" and not gone:
            for _ in range(r.randrange(3, 7)):
                self._chrome(self._mob(
                    "raider", self.put(s.d, *ring(4, 16)), r.randrange(1, 7), 70.0, site=s.key, name="Reaver",
                    look=dict(people=r.choice(["patched", "patched", "human"]), role="guard", style="patched")))
            odds = r.random()
            if odds < 0.45 and self.u.allows("mechs"):  # (as often as not, nobody's in it)
                who, kind = "reavers", "heavy" if odds < 0.07 else "tank" if odds < 0.2 else "light"
                self.add_mech(kind, who, self.put_flat(s.d, *ring(24, 34)), s.key, empty=r.random() < 0.55, spoils=True)
        if s.kind == "front" and not gone:
            self._front_of(s, s.owner)
            self._front_of(s, s.style, True)
        if s.kind == "ruin" and not gone:
            for _ in range(r.randrange(1, 4)):
                self._mob("warden", self.put(s.d, *ring(5, 14)), r.randrange(1, 5), 150.0, site=s.key, name="Warden",
                          size=2.1, look=dict(people="engine", role="guard", style="engine"))
        if s.kind == "nest" and self.species and not gone:
            sp = max(self.species, key=lambda x: x.bold + 0.2 * r.random())
            for _ in range(r.randrange(4, 7)):
                m = self._beast(sp, self.put(s.d, *ring(3, 14)))
                m.site = s.key
        if s.kind in ("camp", "wreck"):
            for _ in range(r.randrange(1, 4)):
                thing("crate", *ring(2, 9), "Crate")
        if s.kind == "ruin":
            thing("relic", 0.0, 0.0, "Something old")
            thing("tablet", *ring(5, 9), "Carved wall")
        if s.kind == "nest":
            thing("clutch", *ring(1, 4), "Shed pelts")
        if s.kind == "cave":
            thing("mouth", 0.0, 0.0, s.name, 5.0)
        if s.kind == "stone":
            thing("stone", 0.0, 0.0, s.name, 4.5)
        if s.kind == "bones":
            thing("bones", 0.0, 0.0, s.name, 9.0)
        if s.kind == "lost":
            thing("lost", 0.0, 0.0,
                  Names(s.seed, "clipped").word(), look=dict(people="human", role="pilot", seed=s.seed % 7))
        if s.kind == "vein":
            for i in range(r.randrange(7, 13)):
                key = f"{s.key}/v{i}"
                if key not in taken:
                    self.nodes[key] = Node(key, r.choice(["crystal", "crystal", "ore"]), self.put(s.d, *ring(2, 30)),
                                           r.randrange(1, 9), 1.4, 14.0)
        if s.kind == "homestead":
            who = Names(s.seed, FACTIONS[s.owner]["names"])
            for i in range(3):
                look = dict(people=FACTIONS[s.owner]["people"], role=["trader", "civilian", "engineer"][i],
                            style=s.style)
                m = self._mob("folk", self.put(s.d, *ring(5, 11)), r.randrange(1, 9), 80.0, site=s.key, name=who.word(),
                              look=look)
                if i == 0:
                    m.name += ", who keeps it"
                key = f"{s.key}/folk{i}"
                self.things[key] = Thing(key, "folk", m.p, m.name, s, m.seed, 3.2,
                                         dict(mob=m.id, trade=i == 0, jobs=i == 0))

    def _close(self, s):
        self.marks.pop(s.key, None)
        for m in [m for m in self.mobs.values() if m.site == s.key]:
            del self.mobs[m.id]
        self.things = {k: t for k, t in self.things.items() if t.site is not s}
        for k in [k for k in self.nodes if k.startswith(s.key + "/v")]:
            del self.nodes[k]

    def layout(self, p):
        """A town's hifi.habitat.Town, the same as is drawn."""
        from .hifi import habitat
        if strongholds.is_one(p):  # (it's going up yet)
            done = p.built >= 1.0
            if p.id not in self.town_layouts or self.town_layouts[p.id].done != done:
                if p.id in self.town_layouts and p.id in self.town_mobs:  # (its people come when there are doors)
                    for i in self.town_mobs.pop(p.id):
                        self.mobs.pop(i, None)
                    self.things = {k: t for k, t in self.things.items() if t.more.get("town") != p.id}
                self.town_layouts[p.id] = habitat.stronghold(p.looks, p.seed, done)
        elif cybercity.is_one(p):
            if p.id not in self.town_layouts:
                self.town_layouts[p.id] = citylife.Layout(cybercity.plan(p.seed, p.has["city"]["km2"]), p.looks)
        elif p.id not in self.town_layouts:
            self.town_layouts[p.id] = habitat.town(p.looks, p.seed, p.size)
        return self.town_layouts[p.id]

    def _people_of(self, p):
        """A town's: those in its streets, and its doors."""
        t, r, ids = self.layout(p), random.Random(f"t-{p.seed}"), []
        self.town_mobs[p.id] = ids
        doors = []
        for i, b in enumerate(t.places):
            if b.kind in OPEN:
                a = math.radians(b.yaw)
                off = b.r * 0.72 + 1.5
                x, z = b.at[0] + math.sin(a) * off, b.at[1] + math.cos(a) * off
                doors.append((x, z))
                q = self.put(p.way, x, z)
                key = f"{p.id}/door{i}"
                self.things[key] = Thing(key, "door", q, OPEN[b.kind], None, b.seed, 4.0,
                                         dict(town=p.id, index=i, building=b.kind))
        names = Names(p.seed, FACTIONS[p.owner]["names"])
        for i in range((4 + 5 * p.size) * bool(doors)):
            x, z = r.choice(doors)
            m = self._mob(
                "folk", self._outside(self.put(p.way, x + r.uniform(-3, 3), z + r.uniform(-3, 3)), 0.6),
                r.randrange(1, 9), 80.0, site=p.id, name=names.word(),
                look=dict(people=FACTIONS[p.owner]["people"],
                          role=r.choice(["civilian", "civilian", "engineer", "trader", "guard",
                                         "crew"]), style=p.looks))
            m.look["doors"] = doors
            m.look["town"] = p.id
            ids.append(m.id)
            key = f"{p.id}/folk{i}"
            self.things[key] = Thing(key, "folk", m.p, m.name, None, m.seed, 2.6, dict(town=p.id, mob=m.id))
        self._plant(p, ids)
        self._garrison(p, ids)

    # ------------------------------------------------------------------ time
    def step(self, dt, move=(0.0, 0.0), run=False, jump=False, look=(0.0, 0.0), fire=False, dig=False, scan=False):
        """dt seconds. move: right and ahead, -1 to 1; look: how far you've turned right and up (radians)."""
        self._turn(look)
        if self.hung is not None and self.mech is None and not self.riding:
            self._hang(dt, *self.hung)
        else:
            self._go(dt, move, run, jump)
        self.slow += dt
        if self.slow > 0.5:
            self.slow = 0.0
            self._around()
            self._works()
        self._works_step(dt)
        self._wear(dt)
        self._act(dt, fire, dig, scan)
        self._come(dt)
        self._mobs(dt)
        self._city_step(dt)
        self._barrage(dt)
        if self.shells:
            self._fly_shells(dt)
        if self.shared is not None:
            self.shared.step(dt)

    def take(self):
        if self.shared is not None:
            self.shared.tell()
        e, self.events = self.events, []
        return e

    def eye(self):
        if self.mech is not None:
            s = mechs.spec(self.mech["kind"], self.mech["who"])
            return add(self.p, self.up, s.tall * (0.95 if s.kind == "tank" else 0.72))
        tall = EYE if self.mount is None else 0.55 + self.mount.size * 0.95
        return add(self.p, self.up, tall + (0.35 if self.riding and self.mount is None else 0.0))

    # How you hold yourself, if the game can tell (in a headset): how far your eyes are below where they'd be if you
    # stood up straight, how far to a side your head is (in the planet's axes), and what it knows to hide behind:
    # cover(a, b) says where a shot from a to b would be stopped, or None.
    low, lean, cover = 0.0, ZERO, None

    def sights(self):
        """Where your eyes really are."""
        return add(add(self.eye(), self.lean), self.up, -self.low) if self.low or self.lean != ZERO else self.eye()

    def meant(self, a):
        """What somebody at a can shoot at of you: (a place, how easy that is, whether it's in the open), or None if
        you're out of sight: your chest, or your head if that's all there is round a corner."""
        b, easy = add(self.p, self.up, 1.1 - 0.8 * min(1.0, self.low)), 1.0 - 0.45 * min(1.0, self.low / 0.6)
        if self.hidden(a, b):
            if size(self.lean) < 0.15:
                return None
            b, easy = add(self.sights(), self.up, -0.05), 0.5 * easy
            if self.hidden(a, b):
                return None
        stop = self.cover(a, b) if self.cover is not None else None
        return (b, easy, True) if stop is None else (stop, 0.0, False)

    def _hushed(self):
        """How much nearer they must be to notice you: less than 1, down low."""
        return 0.6 if self.low > 0.35 and self.mech is None and not self.riding else 1.0

    def aim(self):
        """Where you look."""
        return unit(add(mul(self.ahead, math.cos(self.pitch)), self.up, math.sin(self.pitch)))

    def _turn(self, look):
        if look[0]:
            q = ds.qabout(self.up, -look[0])
            self.ahead = ds.qturn(q, self.ahead)
        self.pitch = max(-1.45, min(1.45, self.pitch + look[1]))

    def right(self):
        return cross(self.ahead, self.up)

    pull = ZERO  # m/s that your own arms add, in water, if the game says (swimming)
    hung = None  # (p, vel, whether you stand): where your own hands or feet have you, if the game says (climbing)

    def _hang(self, dt, p, vel, on):
        """Your hands have you: up a rock, or on a roof."""
        f = self.f
        self.p, self.vel, self.on, self.jetting = tuple(p), tuple(vel), on, False
        self.up = unit(self.p)
        self.ahead = self._flat(self.ahead)
        self.water = max(0.0, self.R - size(self.p)) if self.sea and self.cave is None else 0.0
        self.speed = size(sub(self.vel, mul(self.up, dot(self.vel, self.up)))) if on else 0.0
        f["jet"] = min(1.0, f["jet"] + dt / 1.8)
        self.clip = "idle" if self.speed < 0.3 or not on else "run" if self.speed > 4.4 else "walk"
        f["at"] = [self.system, self.body, *self.up]

    def _go(self, dt, move, run, jump):
        if self.mech is not None:
            self._go_mech(dt, move, run, jump)
            return
        self.look_high = size(self.p) - self.R + 0.6 if self.delfs else None
        try:
            self._go_afoot(dt, move, run, jump)
        finally:
            self.look_high = None

    def _go_afoot(self, dt, move, run, jump):
        f = self.f
        suit, b = mechs.ARMOUR if self.armoured else dict(run=1.0, jump=1.0, jet=1.0), cybernetics.body(self.u)
        suit = dict(run=suit["run"] * b["run"], jump=suit["jump"] * b["jump"], jet=suit["jet"])
        self.up = unit(self.p)
        self.ahead = self._flat(self.ahead)
        x, z = move
        n = math.hypot(x, z)
        if n > 1:
            x, z = x / n, z / n
        ground = self.R + self.high(self.up)
        off = size(self.p) - ground
        self.water = max(0.0, self.R - size(self.p)) if self.sea and self.cave is None else 0.0
        skiff = self.riding and self.mount is None
        top = (30.0 if run else 19.0) if skiff else (6.4 if run else 3.4) * suit["run"]
        if self.mount is not None:
            top = PLANS[self.mount.species.plan][1] * (2.3 if run else 1.0)
        if self.water > 1.1 and not skiff:
            top = 2.4
        want = add(mul(self.right(), x * top), self.ahead, z * top)
        pull = self.pull if self.water > 0.9 and not self.riding else ZERO
        deep = dot(pull, self.up)
        want = add(want, sub(pull, mul(self.up, deep)))
        rise = dot(self.vel, self.up)
        flat = sub(self.vel, mul(self.up, rise))
        grip = (1.8 if skiff else 5.0 if self.riding else 10.0) if off < 0.3 or skiff else 2.5
        flat = add(flat, sub(want, flat), min(1.0, grip * dt))
        rise -= self.gravity * dt
        jet = self.riding is False and jump and f["jet"] > 0.02
        if skiff:
            lift = 1.0 - (min(off, size(self.p) - self.R) if self.sea else off)
            rise = rise + (lift * 26.0 - rise * 7.0 + self.gravity) * dt
            if jump and off < 2.5:
                rise = max(rise, 7.0)
        elif jet:
            if self.on:
                rise = max(rise, 4.2 * suit["jump"])
            rise += (self.gravity + 9.0) * dt
            rise = min(rise, 7.5 * suit["jump"])
            f["jet"] = max(0.0, f["jet"] - dt / (2.4 + 1.1 * f["gear"].get("jet", 0)) / suit["jet"])
        elif self.mount is not None and jump and off < 0.15 and self.on:
            rise = 6.0 if self.gravity < 14 else 7.5
        elif self.water > 1.1:
            light = (self.water - 1.35) * 5.0
            light = min(light, 0.5) if size(pull) > 0.3 else light  # (you stay down while you mean to)
            rise += (self.gravity + light - (rise - deep) * 3.0) * dt
        self.jetting = jet
        if off < 0.1 and not jet:
            f["jet"] = min(1.0, f["jet"] + dt / 1.8)
        # steep ground slides
        if off < 0.3 and not self.riding and self.cave is None:
            s = self.slope(self.up)
            lean = dot(s, self.up)
            if lean < 0.66:
                flat = add(flat, sub(s, mul(self.up, lean)), self.gravity * dt * 1.6)
            else:
                k = dot(unit(flat, self.ahead), sub(s, mul(self.up, lean)))
                flat = mul(flat, 1.0 + max(-0.45, min(0.1, k)) * min(1.0, dt * 6)) if size(flat) > 0.2 else flat
        self.vel = add(flat, self.up, rise)
        step = self._clear(self.p, mul(flat, dt), 0.4)
        if self._roof(add(self.p, step), rise) or self._delf_roof(add(self.p, step), rise):
            rise = 0.0
            self.vel = flat
        self.p = add(add(self.p, step), self.up, rise * dt)
        self.up = unit(self.p)
        ground = self.R + self.high(self.up)
        deck = self._floor(self.p)
        if deck is not None and deck > ground - 0.2:
            ground = deck
        h = size(self.p)
        self.on = False
        if h <= ground + (0.35 if rise <= 0.01 and not skiff and off < 0.4 else 0.0):
            if rise < -18 and self.armoured:
                self.events.append(("stomp", self.p, 2.4))
            elif rise < -11 and not skiff:
                self.hurt((-rise - 11) * 7, "fall")
            self.p = mul(self.up, ground)
            self.vel = sub(self.vel, mul(self.up, min(0.0, rise)))
            self.on = True
        self.speed = size(sub(self.vel, mul(self.up, dot(self.vel, self.up))))
        self.clip = "sit" if self.riding else (
            "fly" if jet or self.water > 1.1 else "fall"
            if not self.on and off > 0.6 else "idle" if self.speed < 0.3 else "run" if self.speed > 4.4 else "walk")
        if skiff:
            f["skiff"]["way"] = list(self.up)
        f["at"] = [self.system, self.body, *self.up]

    def _clear(self, p, step, r):
        """A step, kept out of buildings and walls: slid along them."""
        if self.cave is not None:
            return self._cave_step(p, step)
        if self.delfs:
            step = self._delf_step(p, step)
        if self.walls is not None and self.walls(add(p, step), r):
            for v in (self.ahead, self.right()):
                s = mul(v, dot(step, v))
                if not self.walls(add(p, s), r):
                    return s
            return ZERO
        if self.city is not None:
            step = self._city_clear(p, step, r)
        q = add(p, step)
        for t in self.towns:
            if t.id in self.town_mobs and not cybercity.is_one(t):
                for b in self.town_layouts[t.id].places:
                    if b.kind.startswith("pad"):
                        continue
                    step, q = self._round(p, step, self.put_flat(t.way, *b.at),
                                          b.r * (0.62 if b.kind in OPEN else 0.7) + r)
        for s in self.sites.values():
            for kind, _, at, _ in s.buildings:
                if s.key in self.marks and kind != "pad":
                    step, q = self._round(p, step, self.put_flat(s.d, *at), 4.0 + r)
        for b in self.bases():
            if math.dist(p, self.base_at(b)) < 80:
                step = self._walls_of(b, p, step, r)
        return self._works_clear(p, step, r) if self.works_here() else step

    # (how wide and deep buildings are, of how far round each is taken; and so far round on a site of its own)
    WIDE = {"hall": (0.52, 0.87), "home": (0.72, 0.69), "power": (0.65, 0.38), "silo": (0.82, 0.38),
            "tower": (0.65, 0.67), "dome": (0.74, 0.74), "mast": (0.6, 0.6), "wall": (0.0, 0.0)}
    ROOM = {"home": 6.8, "silo": 10.0, "power": 8.4, "mast": 3.8, "dome": 15.2}

    def _houses(self):
        """The buildings of the towns and sites about you: [(which way it is, how far round, [(where on it, how far
        round that is taken, half its width and depth, the cosine and sine of how it's turned)])]."""
        for t in self.towns:
            if t.id in self.town_mobs and not cybercity.is_one(t):
                town = self.town_layouts[t.id]
                key = t.id, len(town.places)
                if key not in self._stand_in:
                    self._stand_in[key] = [self._box(b.kind, b.at, b.yaw, b.r) for b in town.places
                                           if not b.kind.startswith(("pad", "giant"))]
                yield t.way, town.radius, self._stand_in[key]
        for s in self.sites.values():
            if s.buildings and s.key in self.marks:
                if s.key not in self._stand_in:
                    self._stand_in[s.key] = [self._box(kind, at, yaw, self.ROOM.get(kind, 7.0))
                                             for kind, _, at, yaw in s.buildings if kind != "pad"]
                yield s.d, 60.0, self._stand_in[s.key]

    def _box(self, kind, at, yaw, r):
        (a, c), yaw = self.WIDE.get(kind, (0.63, 0.76)), math.radians(yaw)
        return *at, r, a * r, c * r, math.cos(yaw), math.sin(yaw)

    def _outside(self, q, r=0.4):
        """A place on the ground, or the nearest to it that's not in a building."""
        for way, far, some in self._houses():
            k = dot(q, way)
            if k <= 0.0:
                continue
            e, k = unit((way[2], 0.0, -way[0]), (1.0, 0.0, 0.0)), self.R / k
            x, z = dot(q, e) * k, -dot(q, cross(way, e)) * k
            if x * x + z * z > (far + 5.0)**2:
                continue
            moved = False
            for i, j, most, wide, deep, c, s in some:
                dx, dz = x - i, z - j
                if dx * dx + dz * dz > (most + r)**2:
                    continue
                a, b, wide, deep = dx * c - dz * s, dx * s + dz * c, wide + r, deep + r  # (its front's towards +b)
                if abs(a) < wide and abs(b) < deep:
                    if wide - abs(a) < deep - abs(b):
                        a = math.copysign(wide, a)
                    else:
                        b = math.copysign(deep, b)
                    x, z, moved = i + a * c + b * s, j - a * s + b * c, True
            if moved:
                q = mul(self.put_flat(way, x, z), size(q))
        return q

    def _goes(self, m, step, dt):
        """A step of somebody's, kept out of buildings: they go round what's in their way."""
        def kept(v):
            return self._city_clear(m.p, v, 0.35) if self.city is not None else \
                sub(self._outside(add(m.p, v)), m.p)

        n, got = size(step), kept(step)
        if n < 1e-6:
            return got
        if size(sub(got, step)) < 0.05 * n:  # nothing in the way
            m.aside = ()
            return got
        side, t = m.aside or (1 if m.id % 2 else -1, 0.0)
        if not m.aside:
            slid = dot(got, cross(unit(m.p), unit(step)))
            side = side if abs(slid) < 0.05 * n else 1 if slid > 0 else -1
        m.aside = (side, t + dt) if t < 9.0 else (-side, 0.0)  # (no way round there: the other, then)
        v = mul(cross(unit(m.p), unit(step)), side * n)
        got = kept(v)
        if size(got) > 1.5 * n:  # (it was in there to begin with: out, at a run and no faster)
            got = mul(got, 1.5 * n / size(got))
        m.way = unit(add(m.way, unit(got, m.way), min(1.0, dt * 8.0)), m.way)
        return got

    def put_flat(self, d, east, south):
        e = unit((d[2], 0.0, -d[0]), (1.0, 0.0, 0.0))
        return unit(add(add(d, e, east / self.R), cross(d, e), -south / self.R))

    def _round(self, p, step, d, r):
        q = add(p, step)
        mid = mul(d, size(q))
        v = sub(q, mid)
        n = size(v)
        if n < r:
            step = add(step, unit(v, self.ahead), min(r - n, size(step) + 0.05))
        return step, add(p, step)

    # ------------------------------------------------------------------ how you are
    def _wear(self, dt):
        f = self.f
        self.calm += dt
        most, b = cybernetics.shield(self.u), cybernetics.body(self.u)
        plate = f.get("armour")
        if plate and plate["on"]:
            hard = mechs.ARMOUR["suit"]
            if self.calm > 5.0:
                plate["plate"] = min(1.0, plate["plate"] + dt * mechs.ARMOUR["mend"] / mechs.ARMOUR["plate"])
        else:
            hard = 1.0
        if self.calm > 4.0:
            f["shield"] = min(most, f["shield"] + dt * most / 7.0 * b["regen"])
        self.sheltered = self.in_shelter()
        if self.sheltered:
            f["suit"] = min(1.0, f["suit"] + dt / 12.0)
        else:
            hard *= b["suit"]
            f["suit"] = max(0.0, f["suit"] - dt * hard * self.harsh() / (600.0 * (1 + 0.5 * f["gear"].get("suit", 0))))
            if f["suit"] <= 0.0 and self.harsh() * hard > 0:
                f["health"] -= dt * 2.5
                if f["health"] <= 0:
                    self.u.end(lambda: self._die("the weather"), self._reprieved, self)
        well = 40.0 if b["heal"] <= 1 else cybernetics.most(self.u) * min(1.0, 0.3 + 0.35 * b["heal"])
        if self.calm > 12.0 and f["health"] < well:
            f["health"] = min(well, f["health"] + dt * 1.2 * b["heal"])
        if low := cybernetics.run(self.u, dt, self.sheltered):
            self.events.append(("power", low))

    def in_shelter(self):
        if self.whom is not None:
            return bool(self.sheltered)
        if self.cave is not None:
            return False
        if self.mech is not None or self.delfs and self.covered():
            return True
        ship = self.u.you.more.get("ship_way")
        if ship and ship[0] == self.system and ship[1] == self.body and math.dist(ship[2:], self.up) * self.R < 14:
            return True
        for p in self.towns:
            if math.dist(p.way, self.up) * self.R < citylife.reach(p):
                return True
        for s in self.sites.values():
            if s.kind == "homestead" and math.dist(s.p, self.p) < 34:
                return True
        for b in self.bases():
            x, y, z = self.in_base(b, self.p)
            i, j = round(x / GRID), round(z / GRID)
            if abs(x) < REACH and abs(z) < REACH:
                if any(q["kind"] == "fire" and math.hypot(q["x"] * GRID - x, q["z"] * GRID - z) < 9
                       for q in b["pieces"]):
                    return True
                if any(q["kind"] == "roof" and q["x"] == i and q["z"] == j and q["y"] * STOREY + 3 > y
                       for q in b["pieces"]):
                    return True
        return False

    def hurt(self, n, by=""):
        """You're hit."""
        f = self.f
        if self.whom is not None:  # (it's a friend that is)
            self.shared.hurt(self.whom, n, by)
            return
        if self.dead or n <= 0:
            return
        if self.mech is not None:
            self._hurt_mech(n, by)
            return
        self.calm = 0.0
        n = n * cybernetics.body(self.u)["fall"] if by == "fall" else cybernetics.soak(self.u, n, self.rng)
        plate = f.get("armour")
        if plate and plate["on"] and plate["plate"] > 0:
            t = min(n * 0.8, plate["plate"] * mechs.ARMOUR["plate"])
            plate["plate"] -= t / mechs.ARMOUR["plate"]
            n -= t
        if by not in ("fall", ):
            t = min(n, f["shield"])
            f["shield"] -= t
            n -= t
        f["health"] -= n
        self.events.append(("hurt", by, n))
        if f["health"] <= 0 and cybernetics.spared(self.u):
            self.events.append(("spared", ))
        elif f["health"] <= 0:
            self.u.end(lambda: self._die(by), self._reprieved, self)

    doomed = False  # (whether it's being asked if this is the end of you: Universe.ask)

    def _reprieved(self):
        f = self.f
        f["health"], f["suit"] = 100.0, 1.0

    def _die(self, by):
        """You wake where you last slept, or in the nearest town, with what you wore and most of what you had."""
        f, u = self.f, self.u
        f["health"], f["suit"], f["shield"] = 70.0, 1.0, 40.0
        lost = {
            g: n // 3 for g, n in u.you.pack.items()
            if g in ("ore", "metal", "crystal", "circuit", "relic", "scrap", "silica", "copper", "nickel", "titan",
                     "gold", "gem")
        }
        for g, n in lost.items():
            if n:
                spend(u, {g: n})
        self.events.append(("died", by))
        bed, woke = f["bed"], self._city_dies(by)
        if woke is not None:
            d = woke
        elif bed and bed[0] == self.system and bed[1] == self.body:
            d = tuple(bed[2:])
        elif self.towns:
            d = min(self.towns, key=lambda p: math.dist(p.way, self.up)).way
            d = self.put_flat(d, 3.0, 5.0)
        else:
            d = tuple(u.you.more.get("ship_way", [0, 0, *self.up])[2:])
        self.riding = False
        if self.cave is not None:
            self.cave = self.under = None
        self.go_to(d)

    def go_to(self, d):
        """You're somewhere else on the planet."""
        d = unit(tuple(map(float, d)))
        self._find_city(d)
        self.cave = self.under = self.look_from = None
        if self.mech is not None:
            self._leave_mech()
            self.riding = False
        self.shells = []
        if self.mount is not None:
            self.riding, self.mount = False, None
        if self.shared is not None:
            self.shared.leave()
        for s in list(self.sites.values()):
            self._close(s)
        self.mobs, self.nodes, self.things, self.sites, self.cells, self.town_mobs = {}, {}, {}, {}, {}, {}
        self.up, self.vel, self.p = d, ZERO, mul(d, self.R + self.high(d))
        self._around()
        self.p = mul(d, self.R + self.high(d))  # (somewhere may have been levelled)
        self.ahead = self._flat(self.ahead)

    # ------------------------------------------------------------------ what you do
    def _act(self, dt, fire, dig, scan):
        f, u, gear, b = self.f, self.u, self.f["gear"], cybernetics.body(self.u)
        cut = (1 + 0.5 * gear.get("cutter", 0)) * b["hurt"]
        self.wait -= dt
        self.beam = None
        eye, aim = self.sights(), self.aim()
        if self.mech is not None:
            self._act_mech(dt, fire, dig)
        if dig and not self.riding:
            best = None
            for n in self.nodes.values():
                v = sub(add(n.p, self.up, 0.7), eye)
                d = size(v)
                if d < 5.0 + n.size and dot(unit(v), aim) > 0.80 and (best is None or d < best[0]):
                    best = d, n
            for m in self.mobs.values():
                v = sub(add(m.p, self.up, m.lift + m.size * 0.5), eye)
                if m.mode == "down" or m.kind == "folk" or m.pet or m.friend:
                    continue
                if size(v) < 3.2 + m.size * 0.4 and dot(unit(v), aim) > 0.8:
                    self.strike(m, 34 * dt * cut)
                    self.beam = m.p
                    best = None
                    break
            into = self._dig_at(eye, aim) if best is None and self.beam is None else None
            if into is not None:
                self.beam = into
                self.dig_t += dt * 2.0 * cut
                if self.dig_t >= 1.0:
                    self.dig_t = 0.0
                    if self.delve(into):
                        self.events.append(("dug", into))
            if best is not None:
                n = best[1]
                self.beam = add(n.p, self.up, 0.7)
                self.dig_t += dt * 2.2 * cut
                if self.dig_t >= 1.0:
                    k = min(n.left, 2)
                    self.dig_t = 0.0
                    n.left -= k
                    for g, many in self._yield(n, k):
                        self._get(g, many)
                    if n.left <= 0.5:
                        self.nodes.pop(n.key, None)
                        f["taken"][n.key] = u.time
                        self._tidy()
                        self.events.append(("broke", n))
        if fire and self.wait <= 0 and not self.riding:
            hurt, rate, far, spread, cells, pellets, _ = GUNS[f["gun"]]
            if u.you.pack.get("cell", 0) < cells:
                self.wait = 0.4
                self.events.append(("empty", ))
            else:
                self.wait = 1.0 / (rate * b["rate"])
                spend(u, {"cell": cells})
                self.heard()
                hurt *= (1 + 0.25 * gear.get("gun", 0)) * (mechs.ARMOUR["gun"] if self.armoured else 1.0) * b["hurt"]
                for _ in range(pellets):
                    r = self.rng
                    way = unit(
                        add(aim, (r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)),
                            spread * b["spread"] * (1.6 if self.speed > 4 else 1.0)))
                    if f["gun"] == "thumper":  # (it's thrown, and bursts)
                        a = add(eye, way, 0.8)
                        self._shell(mechs.Shell(a, mul(way, 75.0), "cannon", hurt, BURST, "you", 0, 4.0, heavy=9.0))
                        self.events.append(("shot", eye, add(eye, way, 3.0), f["gun"], 0))
                        continue
                    m, d = self.ray(eye, way, far)
                    self.events.append(("shot", eye, add(eye, way, d), f["gun"], m.id if m else 0))
                    if m is not None:
                        self.strike(m, hurt)
        if scan or self.scan_t > 0:                      # (asked for once, it goes on to its end)
            self.scan_t += dt / 1.2
            if self.scan_t >= 1.0:
                self.scan_t = 0.0
                self._scan(eye, aim)

    def _tidy(self):
        t = self.f["taken"]
        if len(t) > 1500:
            for k in [k for k, v in t.items() if self.u.time - v > 7200 and "/n" in k]:
                del t[k]

    def _yield(self, n, k):
        r = self.rng
        k = max(1, round(k))
        if n.kind == "tree":
            return [("timber", k)] if r.random() < 0.6 else [("fibre", k * 2)] if r.random() < 0.75 else [("resin", 1)]
        if n.kind == "scrap":
            return [("scrap", k)] if r.random() < 0.8 else [("circuit", 1)]
        if n.kind == "ore" and r.random() < 0.3 or n.kind == "silica" and r.random() < 0.2:
            return [("stone", k)]
        if n.kind == "stone" and r.random() < 0.06:
            return [("resin", 1)]
        return [(n.kind, k)]

    def _get(self, item, n):
        got = give(self.u, item, n)
        self.events.append(("got", item, got) if got else ("full", item))
        if got:
            self.u.note("gather", item, got)
        return got

    def over(self, d):
        """You're above a direction, in a ship: what's down there is made real (towns' people, landmarks)."""
        self.up, self.vel = unit(d), ZERO
        self._find_city(self.up)
        self.p = mul(self.up, self.R + self.high(self.up))
        self.ahead = self._flat(self.ahead)
        self._around()

    def ray(self, a, way, far):
        """The first mob a shot meets, and how far it goes (the ground stops it too)."""
        best, stop = None, far
        for i in range(13):  # (what's begun under the ground goes nowhere)
            d = far * (i / 12.0)**1.6
            q = add(a, way, d)
            u = unit(q)
            if self.cave is None and size(q) < self.R + self._face_high(u) and (not self.delfs or self.solid(q)):
                stop = d
                break
        if self.city is not None and self.cave is None:
            stop = self._city_hit(a, way, stop)
        if self.cave is not None:
            rock = (i * 0.6 for i in range(min(170, int(far / 0.6) + 1))
                    if self.cave.air(*self.in_cave(add(a, way, i * 0.6))) <= 0)
            stop = min(far, next(rock, far))
        for m in self.mobs.values():
            if m.mode == "down" or m.pet or m.id == self._skip or m.friend and not (self._skip or self.shared.c.duel):
                continue
            tall = m.size * (1.1 if m.kind == "beast" else 1.0)
            c = add(m.p, unit(m.p), m.lift + tall * 0.5)
            v = sub(c, a)
            t = dot(v, way)
            if 0 < t < stop + 2:
                off = sub(v, mul(way, t))
                up = unit(m.p)
                y = dot(off, up)
                x = math.sqrt(max(0.0, dot(off, off) - y * y))
                if x < (m.size * 0.24 if m.kind == "mech" else 0.42 if m.kind != "beast"
                        else max(0.4, m.size * 0.45)) and abs(y) < tall * 0.55:
                    stop, best = t, m
        return best, stop

    def throw(self, at=None, vel=None):
        """A grenade out of your pack: from a place, that fast (else as far as an arm throws, the way you look).
        Whether you had one."""
        if self.riding or self.mech is not None or not spend(self.u, {"grenade": 1}):
            return False
        if at is None:
            at = add(self.sights(), self.aim(), 0.6)
        if vel is None:
            vel = add(add(self.vel, self.aim(), 15.0), self.up, 3.0)
        self._shell(mechs.Shell(tuple(at), tuple(vel), "grenade", GRENADE[0], GRENADE[1], "you", 0, 6.0,
                                heavy=self.gravity))
        return True

    def stab(self, at, way, hard=1.0):
        """A blow with a knife, from a hand at a place: the mob it meets, or None. hard: how hard, 1 as a rule."""
        m, _ = self.ray(add(at, way, -0.3), way, KNIFE[1] + 0.3)
        if m is not None:
            better = (1 + 0.25 * self.f["gear"].get("gun", 0)) * cybernetics.body(self.u)["hurt"]
            self.strike(m, KNIFE[0] * hard * better)
        return m

    def heard(self):
        """A shot of yours: everything round about hears it."""
        self._startle_city()
        for m in self.mobs.values():
            if m.kind == "beast" and m.species.bold < 0.6 and not m.pet and m.mode != "fight" and \
                    math.dist(m.p, self.p) < 90:
                m.mode, m.t = "flee", 6.0

    def bolt(self, at, way, far, hurt):
        """Something flies that isn't out of your own guns (what's brought from another world), or a blade's swung: how
        far off it hits, within far, or None. hurt: what it does to a mob."""
        m, d = self.ray(at, way, far)
        if m is not None and d < far + 0.4:
            self.strike(m, hurt)
            return min(d, far)
        return d if m is None and d < far else None

    def strike(self, m, n, pet=False, by=None, whose="you"):
        """You've hit a mob (or a creature of yours has, or by: another mob, or whose: somebody's guns)."""
        u = self.u
        if m.mode == "down" or m.pet:
            return
        others = by is not None or whose != "you"
        pet = pet or others
        if m.whose >= 0:
            self.shared.strike(m, n, by, whose)
            if not pet and (not m.friend or self.shared.c.duel):
                self.events.append(("hit", m.id, n))
            return
        if m.kind == "mech":
            self._mech_struck(m, n, by, whose)
            if not pet:
                self.events.append(("hit", m.id, n))
            if m.health <= 0:
                self._falls(m, not others)
            return
        m.health -= n
        if not pet:
            self.events.append(("hit", m.id, n))
        if m.kind == "folk":
            town = u.places.get(m.site)
            owner = town.owner if town else self.sites[m.site].owner if m.site in self.sites else ""
            if owner and not others:
                u.liked(owner, -0.02)
                if m.look.get("street"):
                    self.crime(1.0, m.p)
            m.health = max(m.health, 10.0)
            m.mode, m.t = "flee", 8.0
            return
        if m.kind == "police" and not others:
            self.crime(1.2, m.p, True)
        if m.kind in ("raider", "warden", "ganger") and m.mode != "fight":
            self.events.append(("alarm", m.id))
        for o in self.mobs.values():
            if o is m or o.herd and o.herd == m.herd or m.site and o.site == m.site:
                if o.mode != "down":
                    o.mode = "fight" if o.kind != "beast" or o.species.bold > 0.45 else "flee"
                    o.t = 9.0
        if m.health <= 0:
            self._falls(m, not others)

    def _falls(self, m, yours=True):
        u, r = self.u, self.rng
        if self.shared is not None and m.whose < 0:
            yours = self.shared.fell(m, yours)
        m.mode, m.clip, m.speed, m.down = "down", "down", 0.0, 0.0
        if m.kind == "mech":
            self._mech_falls(m, yours)
        if yours or m.kind != "mech":
            self.events.append(("fell", m.id))
        if not yours:
            return
        if m.kind == "beast":
            self._get("meat", max(1, round(m.size * 1.4)))
            if r.random() < 0.6:
                self._get("pelt", 1)
            if r.random() < 0.25:
                self._get("resin", 1)
            u.note("beast", m.species.key)
        elif m.kind != "mech":
            self._get("cell", r.randrange(8, 26))
            if r.random() < 0.6:
                self._get("scrap", r.randrange(1, 5))
            if r.random() < 0.18 or m.kind == "warden":
                self._get("circuit", 1)
            self._city_fell(m)
            if m.look.get("make"):
                q = u.wolf_stopped(u.places.get(m.site)) if m.kind == "wolf" else cybernetics.salvage(
                    u, f"{self.key}-{m.id}-{u.time:.0f}")
                self.events.append(("part", q))
            if m.kind == "raider":
                u.you.money += 60
                u.note("raider", self.key)
        self._cleared(m)

    def _cleared(self, m, yours=True):
        """One's down: whether a landmark has no more of them. (yours: or a friend's doing.)"""
        u = self.u
        if m.site and self.sites.get(m.site, m).kind not in (m.kind, "front") and not any(
                o.site == m.site and o.mode != "down" and not o.look.get("empty") for o in self.mobs.values()):
            s = self.sites[m.site]
            self.f["taken"][s.key + "!"] = u.time
            self.events.append(("cleared", s))
            u.note("clear", s.key)
            owner = u.systems[self.system].owner
            if s.kind == "camp" and owner and yours:
                u.liked(owner, 0.03)

    def _scan(self, eye, aim):
        u, f = self.u, self.f
        best = None
        for m in self.mobs.values():
            v = sub(add(m.p, self.up, m.size * 0.5 + m.lift), eye)
            if m.kind == "beast" and size(v) < 140 and dot(unit(v), aim) > 0.985 and (best is None or
                                                                                      size(v) < best[0]):
                best = size(v), m
        if best is not None:
            s = best[1].species
            if s.key not in u.you.found:
                u.you.found.append(s.key)
                u.you.money += 220
                u.note("species", self.key)
                self.events.append(("species", s, 220))
            else:
                self.events.append(("seen", s))
            return
        far = 3200.0 * (1 + 0.5 * f["gear"].get("scanner", 0))
        got = [s for s in self.sites.values() if math.dist(s.p, self.p) < far]
        pinned = f.setdefault("pinned", [])
        new = [s for s in got if s.key not in f["known"] and s.key not in pinned]
        pinned.extend(s.key for s in new)
        del pinned[:-400]
        self.events.append(("scan", got, len(new)))

    def markers(self):
        """What to point at: [(kind, name, place, how far)], nearest first: towns, landmarks you know
        of, jobs, your ship, skiff and bases."""
        out, f = [], self.f
        if self.cave is not None:
            return [("ship", t.name, t.p, math.dist(t.p, self.p)) for t in self.things.values() if t.kind == "up"]
        for p in self.towns:
            out.append(("town", p.name, mul(p.way, self.R + 10)))
        for s in self.sites.values():
            if s.key in f["known"] or s.key in f.get("pinned", []):
                out.append((s.kind, s.name, s.p))
        for b in self.bases():
            out.append(("base", b["name"], self.base_at(b)))
        k = f["skiff"]
        if k and k["on"] == self.key and not self.riding:
            out.append(("skiff", "Skiff", mul(tuple(k["way"]), self.R + self.high(tuple(k["way"])))))
        for q in self.u.mechs:
            if q is not self.mech and q["at"][:2] == [self.system, self.body]:
                out.append(("mech", q["name"], mul(tuple(q["at"][2:]), self.R + self.high(tuple(q["at"][2:])))))
        ship = self.u.you.more.get("ship_way")
        if ship and ship[0] == self.system and ship[1] == self.body and \
                not (self.mech is not None and self.mech.get("craft")):  # (you're in her)
            out.append(("ship", self.u.ship.name, mul(tuple(ship[2:]), self.R + self.high(tuple(ship[2:])))))
        v = self.u.vault_at() if self.u.vault_known() >= genome.CLUES else None
        if v and v[1:3] == (self.system, self.body):
            out.append(("job", "Genome Corp vault", mul(v[3], self.R + self.high(v[3]))))
        for j in self.u.you.jobs:
            m = j.get("mark")
            if m and m["on"] == self.key:
                out.append(("job", j["title"], mul(tuple(m["way"]), self.R + self.high(tuple(m["way"])))))
        return sorted(((k, n, p, math.dist(p, self.p)) for k, n, p in out), key=lambda e: e[3])

    # ------------------------------------------------------------------ using things
    def near(self):
        """The thing in reach, nearest the middle of your view, or None."""
        if self.mech is not None:
            return None
        best, eye, aim = None, self.eye(), self.aim()
        things = list(self.things.values()) + self._beasts_near() + self._mechs_near() + self._works_near() + \
            self._city_near() + \
            self._fallen_thing()
        k = self.f["skiff"]
        if self.cave is None and k and k["on"] == self.key and not self.riding:
            things.append(
                Thing("skiff", "skiff", mul(tuple(k["way"]), self.R + self.high(tuple(k["way"]))), "Skiff", reach=3.5))
        for t in things:
            m = self.mobs.get(t.more.get("mob"))
            if m is not None:
                t.p = m.p
            v = sub(add(t.p, self.up, 1.0), eye)
            d = size(v)
            if d < t.reach + 0.6:
                s = d - 2.5 * dot(unit(v), aim)
                if best is None or s < best[0]:
                    best = s, t
        return best[1] if best else None

    def use(self, t):
        """Use a thing. Most are over with an event or two; a door, folk, bench, bed or crate of yours is the game's."""
        u, f, r = self.u, self.f, random.Random(t.seed if t else 0)
        if t is None:
            return ""
        if t.kind == "skiff":
            self.riding = True
            return "skiff"
        if t.kind in ("beast", "pet"):
            return self._use_beast(t)
        if t.kind == "mech":
            return self._use_mech(t)
        if t.kind == "auto":
            return self._use_auto(t)
        if t.kind == "leg":
            return self._use_leg(t)
        if t.kind == "drill":
            return self._empty_drill(t)
        if t.kind == "mouth":
            self.go_under(t.site)
            return "mouth"
        if t.kind == "up":
            self.come_up()
            return "up"
        if t.kind == "crate" and t.site is not None:
            if any(m.site == t.site.key and m.mode != "down" and m.kind == "raider" for m in self.mobs.values()):
                self.events.append(("say", "Not while they're about."))
                return ""
            for _ in range(r.randrange(2, 4)):
                g = r.choice(["scrap", "metal", "cell", "medkit", "filter", "circuit", "meal", "glass"])
                self._get(g, r.randrange(1, 4) * {"cell": 20, "scrap": 3, "metal": 2}.get(g, 1))
            money = r.randrange(4, 26) * 10
            u.you.money += money
            self.events.append(("money", money))
        elif t.kind == "clutch":
            self._get("pelt", r.randrange(2, 5))
            self._get("resin", r.randrange(1, 4))
        elif t.kind == "relic":
            if any(m.site == t.site.key and m.mode != "down" for m in self.mobs.values()):
                for m in self.mobs.values():
                    if m.site == t.site.key and m.mode != "down":
                        m.mode, m.t = "fight", 20.0
                self.events.append(("say", "It's guarded."))
                return ""
            if not self._get("relic", r.randrange(1, 3)):
                return ""
        elif t.kind in ("tablet", "stone", "bones"):
            money = {"tablet": 350, "stone": 600, "bones": 450}[t.kind]
            u.you.money += money
            u.you.found.append(t.key)
            self.events.append(("lore", t.kind, r.choice(LORE[t.kind]), money))
            k = random.Random(f"clue-{u.seed}-{t.key}").random()
            if k < 0.35 and (told := u.genome_clue()) or k > 0.75 and (told := u.hollow_clue()):
                self.events.append(("clue", told))
        elif t.kind == "lost":
            if not (spend(u, {"medkit": 1}) or spend(u, {"meal": 1})):
                self.events.append(("say", "They need a medkit, or a meal at least."))
                return ""
            money = r.randrange(5, 12) * 100
            u.you.money += money
            owner = u.systems[self.system].owner
            if owner:
                u.liked(owner, 0.04)
            u.note("rescue", t.site.key)
            self.events.append(("rescued", t.name, money))
        else:
            return t.kind
        f["taken"][t.key] = u.time
        self.things.pop(t.key, None)
        return t.kind

    def get_off(self):
        """Off the skiff, or your creature, or out of your mech."""
        if self.mech is not None:
            self._leave_mech()
            self.riding = False
        if self.riding:
            self.riding, self.mount = False, None
            self.p = add(self.p, self.right(), 1.6)

    def buy_skiff(self, at=None):
        """A skiff of your own, standing by you."""
        if self.f["skiff"] is None:
            if self.u.you.money < SKIFF:
                return False
            self.u.you.money -= SKIFF
        d = at or self.put_flat(self.up, 5.0, 2.0)
        self.f["skiff"] = {"on": self.key, "way": list(d)}
        return True

    # ------------------------------------------------------------------ errands
    def board(self, giver):
        """The errands to be had from a town (its Place) or a homestead (its Site): new ones now and then."""
        u = self.u
        if isinstance(giver, citywork.Desk):
            return self._desk_board(giver)
        key = giver.id if hasattr(giver, "id") else giver.key
        owner = giver.owner or "league"
        turn = int(u.time // 900)
        r = random.Random(f"errands-{u.seed}-{key}-{turn}")
        d = tuple(giver.way) if hasattr(giver, "way") else giver.d
        have = {j["id"] for j in u.you.jobs} | set(self.f["errands"])
        out, sites = [], self.sites_near(d)
        kinds = ["gather", "gather", "clear", "find", "rescue", "species", "hunt", "carry", "raiders"]
        r.shuffle(kinds)
        for i, kind in enumerate(kinds):
            j = self._errand(kind, r, sites, d, key, giver)
            if j is not None and len(out) < 4:
                j.update(id=f"e-{key}-{turn}-{i}", owner=owner, like=0.02, back=False, until=0.0, foot=True)
                j["from"] = key
                if j["id"] not in have:
                    out.append(j)
        return out

    def _errand(self, kind, r, sites, d, key, giver):
        u = self.u
        mark = lambda s: {"on": self.key, "way": list(s.d if isinstance(s, Site) else s.way)}

        def far(q):
            m = math.dist(q, d) * self.R / 1000
            return f"{m:.1f} km {heading(d, q)}"

        def first(*kinds):
            return next((s for s in sites
                         if s.kind in kinds and self.f["taken"].get(s.key + "!") is None and s.key != key and not any(
                             j["goal"]["key"] == s.key for j in u.you.jobs)), None)

        name = giver.name
        if kind == "gather":
            v = [g for g in VEINS[self.kind] if g not in ("tree", "crystal")
                 ] + (["timber", "fibre"] if VEINS[self.kind].get("tree", 0) > 1 else [])
            g = r.choice(v + ["metal"])
            n = {"metal": 6}.get(g, r.randrange(2, 6) * 10)
            return dict(
                kind="gather", title=f"{n} {ITEMS[g][0].lower()} for {name}", text=r.choice([
                    "We're short, and the next hauler's a week off.",
                    "The old wall's coming down. We mean to have a new one up first.",
                    "Whatever you can dig out. We pay fair."
                ]), goal=u._goal("hand", f"{key}:{g}", n), item=g, pay=float(round(n * ITEMS[g][1] * 1.9 + 120)),
                mark=mark(giver))
        if kind == "clear" and (s := first("camp")):
            return dict(kind="clear", title=f"Clear the camp {heading(d, s.d)}",
                        text=f"Reavers have dug in {far(s.d)} from here. Everyone's afraid to go "
                        "out after dark.", goal=u._goal("clear",
                                                        s.key), pay=float(r.randrange(14, 22) * 100), mark=mark(s))
        if kind == "clear" and (s := first("nest")):
            return dict(kind="clear", title="A nest too near",
                        text=f"Something's nested {far(s.d)} from here, and it doesn't like us.",
                        goal=u._goal("clear", s.key), pay=float(r.randrange(10, 16) * 100), mark=mark(s))
        if kind == "find" and (s := first("ruin", "stone", "bones", "wreck")):
            what = {
                "ruin": "walls that aren't ours", "stone": "a stone nobody put there", "bones": "bones, big ones",
                "wreck": "a wreck"
            }[s.kind]
            return dict(kind="find", title=f"What's out there, {heading(d, s.d)}?",
                        text=f"Somebody saw {what} {far(s.d)} from here. Go and look, "
                        "would you?", goal=u._goal("site", s.key), pay=float(r.randrange(5, 9) * 100), mark=mark(s))
        if kind == "rescue" and (s := first("lost")):
            return dict(kind="rescue", title="Somebody's overdue",
                        text=f"One of ours went down {far(s.d)} from here. They'll be hurt: take a medkit.",
                        goal=u._goal("rescue", s.key), pay=float(r.randrange(9, 14) * 100), mark=mark(s))
        if kind == "species" and len(self.species) > 3:
            left = [s for s in self.species if s.key not in u.you.found]
            if len(left) >= 2:
                return dict(kind="species", title="Two for the book",
                            text="The school wants a list of what lives here. Scan two kinds nobody's told us of.",
                            goal=u._goal("species", self.key, 2), pay=700.0)
        if kind == "hunt" and self.species:
            s, n = r.choice(self.species), r.randrange(3, 6)
            return dict(
                kind="hunt", title=f"{n} {s.name}", text=r.choice(
                    [f"{s.name} are in the crops again.", f"Winter's coming. {n} {s.name} would see us through."]),
                goal=u._goal("beast", s.key, n), pay=float(round(n * (60 + 40 * s.size))))
        if kind == "carry":
            to = [t for t in self.towns if t.id != key] + [s for s in sites if s.kind == "homestead" and s.key != key]
            if to:
                t = min(to, key=lambda t: math.dist(t.way if hasattr(t, "way") else t.d, d) * r.uniform(0.7, 1.4))
                q = t.way if hasattr(t, "way") else t.d
                km = math.dist(q, d) * self.R / 1000
                if km < 60:
                    return dict(kind="carry", title=f"A parcel for {t.name}",
                                text=f"It's {far(q)} from here. Don't drop it.",
                                goal=u._goal("visit", t.id if hasattr(t, "id") else t.key),
                                pay=float(round(200 + km * 90)), mark=mark(t))
        if kind == "raiders":
            n = r.randrange(4, 9)
            return dict(kind="raiders", title=f"{n} reavers",
                        text="There's a price on every one of them, and no questions.",
                        goal=u._goal("raider", self.key, n), pay=float(n * 170))
        return None

    def accept(self, j):
        """Take an errand on. Gives "" or why not."""
        if len(self.u.you.jobs) >= 12:
            return "You have enough to do"
        self.u.you.jobs.append(dict(j, goal=dict(j["goal"])))
        self.f["errands"].append(j["id"])
        del self.f["errands"][:-60]
        if j["goal"]["type"] == "site" and j["goal"]["key"] in self.marks:
            self.marks[j["goal"]["key"]] = 1
        return ""

    def hand(self, giver):
        """Give a town or homestead what its errands asked for. Gives how many things went over."""
        key, n = giver.id if hasattr(giver, "id") else giver.key, 0
        for j in list(self.u.you.jobs):
            g = j["goal"]
            if g["type"] == "hand" and g["key"].startswith(key + ":"):
                k = min(g["n"] - g["got"], self.u.you.pack.get(j["item"], 0))
                if k > 0:
                    spend(self.u, {j["item"]: k})
                    self.u.note("hand", g["key"], k)
                    n += k
        return n

    def sites_near(self, d, rings=2):
        """The landmarks within some kilometres of a place, nearest first (whether they've been seen or not)."""
        n = max(4, int(self.R * math.pi / 2 / CELL_SITE))
        out = {}
        for i in range(-rings, rings + 1):
            for j in range(-rings, rings + 1):
                f, a, b = self._face(self.put_flat(d, i * CELL_SITE * 0.95, j * CELL_SITE * 0.95))
                k = (f, int((a + 1) / 2 * n), int((b + 1) / 2 * n), n)
                s = site_in(self, k)
                if s is not None:
                    out[s.key] = self.sites.get(s.key, s)
        return sorted(out.values(), key=lambda s: math.dist(s.d, d))

    # ------------------------------------------------------------------ the others
    def _mobs(self, dt):
        for m in list(self.mobs.values()):
            d, friend = math.dist(m.p, self.p), None
            if m.whose >= 0:
                self.shared.goes(m, dt)
                continue
            if m.grip is not None:
                self._in_hand(m, dt)
                continue
            if m.mode == "down":
                m.down += dt
                continue
            if self.shared is not None and not m.pet:
                friend, d = self.shared.nearest(m, d)
            if d > (1000 if m.kind == "mech" else 260) and m.kind != "folk" or d > 160 and m.kind == "folk":
                m.speed, m.clip = 0.0, "idle"
                continue
            m.t -= dt
            m.wait -= dt
            does = {"beast": self._be_beast, "folk": self._be_folk, "mech": self._be_mech, "ganger": self._be_ganger,
                    "police": self._be_police, "wolf": self._be_wolf}.get(m.kind, self._be_foe)
            if friend is None or m.kind in ("mech", "police"):
                does(m, dt, d)
                continue
            with self.shared.about(friend):
                does(m, dt, d)
        # nobody stands in anybody
        near = [m for m in self.mobs.values() if m.mode != "down" and m.whose < 0 and m.grip is None and
                math.dist(m.p, self.p) < (300 if m.kind == "mech" else 40)]
        for i, a in enumerate(near):
            for b in near[i + 1:]:
                v = sub(a.p, b.p)
                n, r = size(v), 0.35 * (min(a.size, 9 if a.kind == b.kind == "mech" else 3) +
                                          min(b.size, 9 if a.kind == b.kind == "mech" else 3))
                if n < r:
                    push = mul(unit(v, a.way), (r - n) * min(1.0, dt * 4))
                    a.p, b.p = add(a.p, push, 0.5), add(b.p, push, -0.5)

    def _walk(self, m, to, speed, dt):
        """It goes towards a place. Gives how far that still is."""
        up = unit(m.p)
        v = sub(to, m.p)
        v = sub(v, mul(up, dot(v, up)))
        far = size(v)
        if far > 0.1:
            want = mul(v, 1 / far)
            m.way = unit(add(mul(m.way, 1.0), want, min(1.0, dt * 5.0)), want)
            m.way = unit(sub(m.way, mul(up, dot(m.way, up))), want)
        s = min(speed, far / max(dt, 1e-3))
        d = unit(add(m.p, m.way, s * dt))
        if self.cave is not None:
            self.look_from = self.in_cave(m.p)[1]
            h = self.high(d)
            self.look_from = None
            x, _, z = self.in_cave(d)
            y = h + self.R - self.cave_low
            if abs(y - self.in_cave(m.p)[1]) > 1.3 or not self.cave.open(x, y, z, min(1.7, m.size), 0.3):
                m.speed, m.t = 0.0, min(m.t, 0.4)
                return far
            m.p, m.speed = mul(d, self.R + h), s
            return far
        if not m.lift:
            d = unit(add(m.p, self._goes(m, mul(want if far > 0.1 else m.way, s * dt) if m.aside else
                                         mul(m.way, s * dt), dt)))
        h = self.footing(mul(d, size(m.p) + 0.3)) if self.delfs else self.high(d)
        if self.delfs and abs(h + self.R - size(m.p)) > 1.6 and not m.lift and h < self._face_high(d) - 0.5:
            m.speed, m.t = 0.0, min(m.t, 0.4)            # (not over the edge of a pit)
            return far
        if self.sea and h < -0.4 and not m.lift:
            m.speed, m.t = 0.0, 0.0  # (not into the sea)
            return far
        m.p = mul(d, self.R + max(h, 0.0 if self.sea else h))
        m.speed = s
        return far

    def _stand(self, m, dt):
        m.speed = 0.0

    def _be_beast(self, m, dt, d):
        s, r = m.species, self.rng
        _, fast, _, hit = PLANS[s.plan]
        if m.pet:
            self._pet_goes(m, dt, d)
            return
        if m.t <= 0 and d < 30 and m.mode != "fight" and self.tempted(m):  # it's seen what you've got
            m.t, m.mode, m.goal = r.uniform(1.0, 2.0), "roam", add(self.p, unit(sub(m.p, self.p), self.ahead), 1.6)
        if m.t <= 0:
            m.t = r.uniform(2.5, 8.0)
            if m.mode != "fight" and s.bold > 0.55 and not self.in_shelter() and \
                    d < (26 + 10 * s.bold) * self._hushed():
                m.mode, m.t = "fight", 12.0
                self.events.append(("growl", m.id))
            elif s.bold < 0.35 and d < (12 + 14 * (0.35 - s.bold) + (6 if self.speed > 4 else 0)) * self._hushed():
                m.mode, m.t = "flee", r.uniform(3, 6)
            else:
                m.mode = r.choice(["idle", "idle", "roam", "roam", "eat"])
                a = r.uniform(0, 2 * math.pi)
                m.goal = self.put(unit(m.home), math.sin(a) * 28, math.cos(a) * 28)
        if m.mode == "fight":
            if d > 75:
                m.mode = "idle"
            elif d > 1.1 + s.size * 0.7:
                self._walk(m, self.p, fast, dt)
                m.clip = "run"
            else:
                self._face_you(m, dt)
                m.speed = 0.0
                if m.wait <= 0:
                    m.wait, m.clip = 1.3, "attack"
                    if size(self.p) - self.R - self.high(self.up) < 2.5 + m.lift + s.size:
                        self.hurt(hit * (0.7 + 0.4 * s.size), s.name)
                elif m.wait < 0.7:
                    m.clip = "idle"
            if m.lift:
                m.lift = max(0.4, m.lift - dt * 4)
            return
        if m.lift and s.plan == "flyer" and m.lift < 5:
            m.lift += dt * 2
        if m.mode == "flee":
            self._walk(m, add(m.p, sub(m.p, self.p), 5.0), fast, dt)
            m.clip = "run"
        elif m.mode == "roam" and m.goal:
            if self._walk(m, m.goal, fast * 0.22, dt) < 1.0:
                m.mode = "eat"
            m.clip = "walk"
        else:
            m.speed, m.clip = 0.0, "eat" if m.mode == "eat" else "idle"

    def _face_you(self, m, dt, at=None):
        up = unit(m.p)
        v = sub(at or self.p, m.p)
        v = unit(sub(v, mul(up, dot(v, up))), m.way)
        m.way = unit(add(m.way, v, min(1.0, dt * 6.0)), v)

    def _be_foe(self, m, dt, d):
        """Raiders and wardens: they keep a camp, and shoot."""
        r = self.rng
        if m.mode != "fight":
            if d < 48 * self._hushed() and not self.dead or m.health < m.most:
                for o in self.mobs.values():
                    if o.site == m.site and o.mode not in ("down", "fight"):
                        o.mode, o.t = "fight", 0.0
                self.events.append(("alarm", m.id))
            elif m.t <= 0:
                m.t = r.uniform(3, 9)
                a = r.uniform(0, 2 * math.pi)
                m.goal = self.put(unit(m.home), math.sin(a) * 9, math.cos(a) * 9)
            if m.goal and m.mode != "fight":
                m.clip = "walk" if self._walk(m, m.goal, 1.3, dt) > 0.6 else "idle"
                if m.clip == "idle":
                    m.speed = 0.0
            return
        if d > 130:
            m.mode, m.goal = "idle", m.home
            return
        far = 95.0 if m.kind != "warden" else 60.0
        if m.t <= 0:  # somewhere else to shoot from
            m.t = r.uniform(1.6, 3.6)
            a, q = r.uniform(-1.0, 1.0), r.uniform(12, 30) if m.kind != "warden" else r.uniform(4, 12)
            up = unit(self.p)
            back = unit(sub(m.p, self.p), self.ahead)
            side = cross(up, back)
            q = add(self.p, add(mul(back, math.cos(a)), side, math.sin(a)), q)
            m.goal = mul(unit(q), self.R + self.high(unit(q)))
        if self._walk(m, m.goal or m.home, 4.6 if m.kind != "warden" else 3.0, dt) > 1.0:
            m.clip = "run"
        else:
            m.clip, m.speed = "aim", 0.0
            self._face_you(m, dt)
        if m.wait <= 0 and d < far:
            m.wait = r.uniform(0.35, 0.9) if m.kind != "warden" else r.uniform(1.0, 1.7)
            a = add(m.p, unit(m.p), 1.4)
            seen = self.meant(a)
            if seen is None:
                return
            b, easy, clear = seen
            odds = 0.62 * easy * (1 - d / (far * 1.3)) * (0.55 if self.speed > 4 else 1.0) * \
                (0.8 if not self.on else 1.0)
            hit = r.random() < odds
            miss = add(b, (r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1)), 1.6) if clear else b
            self._face_you(m, 1.0)
            made = m.look.get("make")
            m.wait *= 0.5 if made else 1.0
            n = (1.8 if made else 1.0) * 5.0 if m.kind != "warden" else 15.0
            if self.whom is None and self.mech is None and self._looses(a, b if hit else miss, hit, n, m.name, m.id,
                                                                        m.kind, not clear):
                return
            self.events.append(("shot", a, b if hit else miss, m.kind, -1 if hit else 0))
            if hit:
                self.hurt(n, m.name)

    def _middles(self):
        return add(add(self.p, self.up, 1.1 - 0.8 * min(1.0, self.low)), self.lean, 0.7), add(self.sights(), self.up,
                                                                                            -0.05)

    def _stands(self, by):
        m = self.mobs.get(by)
        return add(m.p, unit(m.p), 1.1) if m is not None and m.mode != "down" else None

    def _paid(self, by):
        self.strike(self.mobs[by], KNIFE[0])

    def hidden(self, a, b):
        """Whether the ground (or your base's walls) is in the way from a to b."""
        if self.cave is not None:
            n = max(2, int(math.dist(a, b) / 0.8))
            return any(self.cave.air(*self.in_cave(add(a, sub(b, a), i / n))) <= 0.0 for i in range(1, n))
        for i in range(1, 6):
            q = add(a, sub(b, a), i / 6)
            if size(q) < self.R + self._face_high(unit(q)) and (not self.delfs or self.solid(q)):
                return True
        if self.works_here() and self._walled(a, b):
            return True
        if self.city is not None and self.city.c.hit(self.city.inn(a), self.city.inn(b)) is not None:
            return True
        for base in self.bases():
            if math.dist(self.p, self.base_at(base)) < 90:
                p, q = self.in_base(base, a), self.in_base(base, b)
                for w in base["pieces"]:
                    if w["kind"] == "wall" and _crosses(w, p, q):
                        return True
        return self.walls is not None and any(self.walls(add(a, sub(b, a), i / 16), 0.1) for i in range(1, 16))

    def _be_folk(self, m, dt, d):
        if "wolf" in m.look and self._wolf_waits(m, dt, d):
            return
        (self._be_citizen if m.look.get("street") else self._stroll)(m, dt, d)

    def _stroll(self, m, dt, d):
        r = self.rng
        if m.mode == "flee":
            if m.t <= 0:
                m.mode = "idle"
            self._walk(m, add(m.p, sub(m.p, self.p), 5.0), 4.6, dt)
            m.clip = "run"
            return
        if d < 3.4 and self.speed < 2.5:
            self._face_you(m, dt)
            m.speed, m.clip = 0.0, "talk" if m.look.get("talking") else "idle"
            return
        if m.t <= 0:
            m.t = r.uniform(6, 24)
            m.mode = r.choice(["idle", "roam", "roam"])
            doors = m.look.get("doors")
            town = self.u.places.get(m.site)
            if doors and town:
                x, z = r.choice(doors)
                m.goal = self._outside(self.put(town.way, x + r.uniform(-2, 2), z + r.uniform(-2, 2)), 0.6)
                back = self.put(town.way, r.uniform(-9, 9), r.uniform(-9, 9))
                if math.dist(m.p, back) > 14:  # by way of the square
                    m.look["then"], m.goal = m.goal, back
            else:
                m.goal = self._outside(self.put(unit(m.home), r.uniform(-9, 9), r.uniform(-9, 9)), 0.6)
        if m.mode == "roam" and m.goal:
            m.t = max(m.t, 0.5)
            m.clip = "walk"
            if self._walk(m, m.goal, 1.35, dt) < 0.8:
                then = m.look.pop("then", None)
                m.goal = then or ()
                m.mode = "roam" if then else "idle"
                m.t = r.uniform(5, 15)
        else:
            m.speed, m.clip = 0.0, "idle"

    # ------------------------------------------------------------------ a base of your own
    def bases(self):
        out = [b for b in self.f["bases"] if b["on"] == self.key]
        return out if self.shared is None else out + [b for some in self.shared.bases.values() for b in some]

    def base_at(self, b):
        return mul(tuple(b["way"]), self.R + b["high"])

    def base_near(self, far=60.0):
        return next((b for b in self.bases() if math.dist(self.base_at(b), self.p) < far), None)

    def found(self, name=""):
        """Start a base where you stand. Gives it, or why not."""
        if not self.u.allows("bases"):
            return features.SAYS["bases"]
        if any(math.dist(p.way, self.up) * self.R < 350 for p in self.towns):
            return "Too near the town"
        if any(math.dist(s.p, self.p) < 120 for s in self.sites.values()):
            return "Somebody else's place"
        if self.base_near(200):
            return "You have one here"
        if self.sea and size(self.p) - self.R < 1.5:
            return "Too wet"
        under = bool(self.delfs) and self.covered()
        if not spend(self.u, {"stone": 20}, False):
            return "It takes 20 stone to level the ground"
        if under:
            why = self.hall()
            if why:
                return why
        spend(self.u, {"stone": 20})
        e = unit((self.up[2], 0.0, -self.up[0]), (1.0, 0.0, 0.0))
        yaw = round(math.degrees(math.atan2(dot(self.ahead, e), dot(self.ahead, cross(self.up, e)))) / 15) * 15
        b = dict(on=self.key, way=list(self.up), yaw=yaw, high=0.0, name=name or f"Base {len(self.f['bases']) + 1}",
                 pieces=[], store={}, t=self.u.time)
        if under:
            b.update(under=True, high=size(self.p) - self.R)
        self._level(b)
        self.f["bases"].append(b)
        if not under:
            self.p = mul(self.up, self.R + self.high(self.up))
        for k in [k for k, n in self.nodes.items() if math.dist(n.p, self.p) < 28]:
            del self.nodes[k]
        self.u.note("base", self.key)
        self.events.append(("base", b))
        return b

    def _level(self, b):
        if b.get("under"):                               # (in a hall of its own: what's over it is let be)
            return
        b["high"] = self.ground.flat(np.array(b["way"]), radius=26, blend=30, height=b["high"] or None)
        self._forget(tuple(b["way"]), 60)

    def axes(self, b):
        """(its x, up, its z) of a base, planet axes: z is ahead of you when you founded it."""
        d = tuple(b["way"])
        e = unit((d[2], 0.0, -d[0]), (1.0, 0.0, 0.0))
        n = cross(d, e)
        a = math.radians(b["yaw"])
        z = add(mul(e, math.sin(a)), n, math.cos(a))
        return cross(d, z), d, z

    def in_base(self, b, p):
        """A place in a base's own axes: x, height over its floor, z."""
        x, y, z = self.axes(b)
        v = sub(p, self.base_at(b))
        return dot(v, x), dot(v, y), dot(v, z)

    def of_base(self, b, x, y, z):
        i, j, k = self.axes(b)
        return add(add(add(self.base_at(b), i, x), j, y), k, z)

    def aimed(self, b, kind):
        """Where a piece would go from how you stand and look: dict(kind, x, y, z, r)."""
        far = 5.0 if kind not in ("pad", ) else 14.0
        x, y, z = self.in_base(b, add(self.eye(), self.aim(), far))
        a = self.in_base(b, add(self.p, self.ahead, 1.0))
        c = self.in_base(b, self.p)
        turn = math.atan2(a[0] - c[0], a[2] - c[2])
        i, j = round(x / GRID), round(z / GRID)
        level = max(0, min(5, int((y + (0.4 if kind != "roof" else -1.2)) // STOREY)))
        r = int(round(turn / (math.pi / 2))) % 4
        if kind in SIDES:
            fx, fz = x - i * GRID, z - j * GRID
            r = (1 if fx > 0 else 3) if abs(fx) > abs(fz) else (0 if fz > 0 else 2)
        return dict(kind=kind, x=i, y=level, z=j, r=r)

    def fits(self, b, q):
        """"" or why a piece can't go there."""
        k, x, y, z = q["kind"], q["x"], q["y"], q["z"]
        if max(abs(x), abs(z)) * GRID > 24:
            return "Too far out"
        have = {(p["kind"], p["x"], p["y"], p["z"], p["r"] if p["kind"] in SIDES else 0) for p in b["pieces"]}
        cells = {(a, i, j, m) for a, i, j, m, _ in have}
        if k in SIDES:
            i, j, r = x, z, q["r"]
            other = {0: (i, j + 1, 2), 1: (i + 1, j, 3), 2: (i, j - 1, 0), 3: (i - 1, j, 1)}[r]
            if any((s, i, y, j, r) in have or (s, other[0], y, other[1], other[2]) in have for s in SIDES):
                return "There's one there"
        elif k in ("floor", "roof", "stair"):
            if (k, x, y, z) in cells or k == "stair" and any(
                    c[1:] == (x, y, z) and c[0] not in ("floor", "roof", "lamp", *SIDES) for c in cells):
                return "There's one there"
        elif any(c[1:] == (x, y, z) and c[0] not in ("floor", "roof", *SIDES) for c in cells):
            return "There's something there"
        if y and k != "roof" and k in ("floor", ):
            held = any(c[0] in ("roof", *SIDES, "stair") and c[2] == y - 1 and abs(c[1] - x) + abs(c[3] - z) <= 1
                       for c in cells)
            if not held:
                return "Nothing's holding it up"
        elif y and k != "roof" and ("floor", x, y, z) not in cells and ("roof", x, y - 1, z) not in cells:
            return "It needs a floor"
        if k == "roof" and not any(c[0] in SIDES and c[2] == y and abs(c[1] - x) + abs(c[3] - z) <= 1 for c in cells):
            return "It needs a wall"
        if k == "pad" and any(abs(c[1] - x) < 3 and abs(c[3] - z) < 3 for c in cells):
            return "It needs room: five squares by five"
        if k != "pad" and any(p["kind"] == "pad" and abs(p["x"] - x) < 3 and abs(p["z"] - z) < 3 for p in b["pieces"]):
            return "That's the landing pad"
        return "" if spend(self.u, PIECES[k][1], False) else "You haven't got what it takes"

    def build(self, b, q):
        """Put a piece up. Gives "" or why not."""
        why = self.fits(b, q)
        if not why:
            spend(self.u, PIECES[q["kind"]][1])
            b["pieces"].append(dict(q))
            if "by" in b:
                self.shared.builds(b, q, True)
            self.u.note("build", q["kind"])
            self.events.append(("built", q))
            self._show(b)
        return why

    def unbuild(self, b, q):
        """Take a piece down: half of it's got back."""
        if q in b["pieces"]:
            b["pieces"].remove(q)
            if "by" in b:
                self.shared.builds(b, q, False)
            for g, n in PIECES[q["kind"]][1].items():
                self._get(g, max(1, n // 2))
            for k in [k for k, t in self.things.items() if t.more.get("piece") is q]:
                del self.things[k]

    def _show(self, b):
        """What can be used in a base."""
        if math.dist(self.base_at(b), self.p) > 300:
            return
        for q in b["pieces"]:
            if q["kind"] in ("crate", "bench", "bed", "extractor", "planter"):
                key = f"base{b['way'][0]:.6f}/{q['kind']}{q['x']}.{q['y']}.{q['z']}"
                if key not in self.things:
                    p = self.of_base(b, q["x"] * GRID, q["y"] * STOREY + 0.2, q["z"] * GRID)
                    self.things[key] = Thing(key, "box" if q["kind"] == "crate" else q["kind"], p, PIECES[q["kind"]][0],
                                             None, 0, 2.6, dict(base=b, piece=q))

    def _works(self):
        """What bases make, and their turrets."""
        now = self.u.time
        self._drills()
        for b in self.f["bases"]:
            gone = now - b["t"]
            if gone < 20:
                continue
            b["t"] = now
            n = sum(q["kind"] == "extractor" for q in b["pieces"])
            m = sum(q["kind"] == "planter" for q in b["pieces"])
            for g, k in (("ore", n * gone / 9), ("stone", n * gone / 20), ("meal", m * gone / 240), ("fibre",
                                                                                                     m * gone / 24)):
                if k:
                    b["store"][g] = min(ITEMS[g][2] * 6, b["store"].get(g, 0) + k)
        b = self.base_near(90)
        if b is not None and "by" not in b:  # (a friend's are the friend's to fire)
            for q in b["pieces"]:
                if q["kind"] == "turret":
                    p = self.of_base(b, q["x"] * GRID, q["y"] * STOREY + 1.6, q["z"] * GRID)
                    foes = [m for m in self.mobs.values() if m.mode == "fight" and math.dist(m.p, p) < 55 and
                            (m.kind != "mech" or self.against(m, None))]
                    if foes:
                        m = min(foes, key=lambda m: math.dist(m.p, p))
                        self.events.append(("shot", p, add(m.p, self.up, 1.0), "turret", m.id))
                        if m.whose >= 0:
                            self.strike(m, 14, whose="turret")
                            continue
                        m.health -= 14
                        if m.health <= 0:
                            self._falls(m, yours=False)

    def store(self, b, item, n):
        """Into (n over 0) or out of a base's store. Gives how many moved."""
        s = b["store"]
        if n > 0:
            n = min(n, self.u.you.pack.get(item, 0))
            if n:
                spend(self.u, {item: n})
                s[item] = s.get(item, 0) + n
                if "by" in b:
                    self.shared.stores(b, item, n)
            return n
        n = give(self.u, item, min(-n, int(s.get(item, 0))))
        if n:
            s[item] -= n
            if "by" in b:
                self.shared.stores(b, item, -n)
            if s[item] < 1:
                s.pop(item)
        return n

    def sleep(self, thing=None):
        """In a bed: you're well again, and wake here if anything happens. The game passes the time."""
        f = self.f
        f["health"], f["suit"] = f["health"] if cybernetics.trades(self.u) else cybernetics.most(self.u), 1.0
        f["bed"] = [self.system, self.body, *self.up]
        self.u.note("sleep", self.key)

    def _floor(self, p):
        """How high (from the planet's middle) what you stand on in a base is, or None."""
        if self.city is not None and (h := self._city_floor(p)) is not None:
            return h
        for b in self.bases():
            x, y, z = self.in_base(b, p)
            if abs(x) > REACH or abs(z) > REACH:
                continue
            i, j, best = round(x / GRID), round(z / GRID), None
            for q in b["pieces"]:
                h = None
                if q["x"] == i and q["z"] == j:
                    if q["kind"] == "floor":
                        h = q["y"] * STOREY + 0.2
                    elif q["kind"] == "roof":
                        h = (q["y"] + 1) * STOREY + 0.1
                    elif q["kind"] == "stair":
                        u, v = x - i * GRID, z - j * GRID
                        along = {0: v, 1: u, 2: -v, 3: -u}[q["r"]]
                        h = q["y"] * STOREY + 0.2 + (along / GRID + 0.5) * STOREY
                elif q["kind"] == "pad" and abs(q["x"] - i) < 3 and abs(q["z"] - j) < 3:
                    h = 0.3
                if h is not None and h < y + 0.75 and (best is None or h > best):
                    best = h
            if best is not None:
                return size(p) - y + best
        return None

    def _walls_of(self, b, p, step, r):
        x, y, z = self.in_base(b, p)
        ax, ay, az = self.axes(b)
        dx, dz = dot(step, ax), dot(step, az)
        for q in b["pieces"]:
            if abs(q["y"] * STOREY - y) > STOREY * 0.8 or y - q["y"] * STOREY > 2.6:
                continue
            cx, cz = q["x"] * GRID, q["z"] * GRID
            if q["kind"] in SIDES:
                s = GRID / 2 * (1 if q["r"] in (0, 1) else -1)
                if q["r"] in (0, 2):
                    if abs(x + dx - cx) < GRID / 2 + r and abs(z + dz - cz - s) < r + 0.15 and not (
                            q["kind"] == "doorway" and abs(x + dx - cx) < 0.75):
                        dz = 0.0 if abs(z - cz - s) >= r + 0.1 else math.copysign(0.05, z - cz - s)
                elif abs(z + dz - cz) < GRID / 2 + r and abs(x + dx - cx - s) < r + 0.15 and not (
                        q["kind"] == "doorway" and abs(z + dz - cz) < 0.75):
                    dx = 0.0 if abs(x - cx - s) >= r + 0.1 else math.copysign(0.05, x - cx - s)
            elif q["kind"] in ("crate", "bench", "bed", "extractor", "planter", "turret", "fire"):
                e = {"crate": 0.7, "extractor": 1.2}.get(q["kind"], 0.9) + r
                vx, vz = x + dx - cx, z + dz - cz
                n = math.hypot(vx, vz)
                if 1e-6 < n < e:
                    dx, dz = dx + vx / n * (e - n), dz + vz / n * (e - n)
        return add(mul(ax, dx), az, dz)


def _crosses(w, p, q):
    """Whether the way from p to q (a base's axes) goes through a wall."""
    s = GRID / 2 * (1 if w["r"] in (0, 1) else -1)
    a, b = (2, 0) if w["r"] in (0, 2) else (0, 2)
    at, mid = (w["z"], w["x"]) if a == 2 else (w["x"], w["z"])
    plane = at * GRID + s
    if (p[a] - plane) * (q[a] - plane) >= 0:
        return False
    t = (plane - p[a]) / (q[a] - p[a])
    h = p[1] + (q[1] - p[1]) * t - w["y"] * STOREY
    return abs(p[b] + (q[b] - p[b]) * t - mid * GRID) < GRID / 2 and 0 < h < STOREY


OPEN = {
    "home": "Home", "bar": "Bar", "shop": "Shop", "office": "Office", "clinic": "Clinic", "workshop": "Workshop",
    "yard": "Shipyard", "guard": "Watch house", "hall": "Hall"
}
LORE = {
    "tablet": [
        "Rows of marks, each a little fainter than the last. Somebody counted down.",
        "A map of these hills, and a sea where there isn't one.", "Two tall figures give something small to a third.",
        "The same face, forty times over. The last has been scratched out.", "It's a list of stars. Yours isn't on it."
    ], "stone": [
        "It's warm, on the side away from the sun.", "You can see yourself in it, a moment late.",
        "It hums when you walk away from it, and stops when you turn round.", "Nothing grows within nine paces of it."
    ], "bones": [
        "Ribs like a ship's. Whatever it was, it died facing the sea.", "The skull alone would fill a hangar bay.",
        "Something ate it. That's what you keep coming back to."
    ]
}


def heading(a, b):
    """Which way b lies from a: "north-east"."""
    e = unit((a[2], 0.0, -a[0]), (1.0, 0.0, 0.0))
    v = sub(b, a)
    t = math.atan2(dot(v, e), dot(v, cross(a, e)))
    return ("north", "north-east", "east", "south-east", "south", "south-west", "west",
            "north-west")[round(t / (math.pi / 4)) % 8]


def site_in(land, k):
    """The landmark in a cell of CELL_SITE, or None: the same each time."""
    u, info = land.u, land.info
    memo = land.__dict__.setdefault("_memo", {})
    if k in memo:
        return memo[k]
    r, s = random.Random(f"s-{u.seed}-{info['seed']}-{k}"), None
    if r.random() < 0.72:
        kinds = {n: v[1] for n, v in SITES.items()}
        owner = u.systems[land.system].owner
        if not owner:
            kinds["homestead"] = 0.5
        if not land.species:
            kinds["nest"] = kinds["bones"] = 0.0
        if not land.towns:
            kinds["homestead"] *= 0.8
        kind = r.choices(list(kinds), list(kinds.values()))[0]
        near = r.random(), r.random()
        for _ in range(6):  # not in the sea, nor on a cliff
            d = land._in(k, 0.1 + 0.8 * near[0], 0.1 + 0.8 * near[1])
            near = r.random(), r.random()
            wet = land.sea and float(land.ground.height(np.array([d]))[0]) < 4.0
            if not wet:
                break
        towns = any(math.dist(p.way, d) * land.R < (600 if not cybercity.is_one(p) else citylife.reach(p) + 260)
                    for p in land.towns)
        if not wet and not towns:
            key = f"{land.key}/s{'.'.join(map(str, k))}"
            owner = owner or r.choice(["league", "combine"])
            seed = r.randrange(1 << 20)
            name = r.choice(SITES[kind][0])
            style = FACTIONS[owner]["style"]
            q = random.Random(f"front-{u.seed}-{info['seed']}-{k}")
            if kind in ("camp", "nest", "bones", "wreck") and q.random() < 0.16 and u.allows("mechs"):  # a battle
                foes = [f for f in FACTIONS if f not in ("you", "reavers", owner) and u.at_war(owner, f)]
                kind, name = "front", q.choice(SITES["front"][0])
                style = q.choice(foes or ["reavers"])  # (the other side)
            if kind == "homestead":
                name = f"{Names(seed, FACTIONS[owner]['names']).word()}'s Hold"
            s = Site(key, kind, name, d, seed, owner=owner, style=style)
            s.p = mul(d, land.R + float(land.ground.height(np.array([d]))[0]))
            if kind == "homestead":
                s.buildings = [("home", r.randrange(4), (0.0, -17.0), 0.0),
                               ("home", r.randrange(4), (-18.0, 2.0), 90.0),
                               (r.choice(["silo", "power"]), 0, (18.0, -4.0), 0.0), ("mast", 0, (13.0, -17.0), 0.0)]
    memo[k] = s
    return s


def settle(g, d, seed=0):
    """Where near d a town would really be: on land, with land to walk on round it, and flat enough."""
    d, rng, spread = worldground.unit(np.array(d, float)), np.random.default_rng(seed), 4.0e4
    if not g.sea:
        return g.dry(d, seed=seed)
    ring = [(q * math.cos(a), q * math.sin(a)) for q in (700.0, 2200.0, 4500.0) for a in np.arange(5) * 1.257 + q]
    best = None
    while spread < g.R * 3:
        q, a = spread * np.sqrt(np.linspace(0.0, 1.0, 60)), rng.uniform(0, 2 * math.pi, 60)
        at = g.along(d, np.cos(a) * q, np.sin(a) * q)
        at = at[g.height(at) > 8.0]
        if len(at):
            one = np.ones(len(at))
            land = sum((g.height(g.along(at, x * one, y * one)) > 2.0).astype(int) for x, y in ring)
            k = int(np.argmax(land))
            if best is None or land[k] > best[0]:
                best = land[k], at[k]
            if best[0] >= 13:
                break
        spread *= 3.0
    return g.dry(best[1] if best else d, spread=900.0, seed=seed)


def make_ground(u, system, body):
    """A planet's Ground, with its towns' places cleared. The first time, its towns find out where they really are."""
    b = u.systems[system].bodies[body]
    g = worldground.Ground(S.planet(b["kind"], seed=b["seed"], radius_km=b["true"] / 1000.0))
    for p in u.spots(system):
        if p.kind == "town" and p.body == body:
            if not p.has.get("settled"):
                p.has["settled"] = 1
                p.way = tuple(map(float, settle(g, p.way, p.seed)))
            if strongholds.is_one(p):
                p.has["high"] = g.flat(np.array(p.way), strongholds.FLAT, strongholds.BLEND, p.has["high"] or None)
            else:
                p.has["high"] = g.flat(np.array(p.way), citylife.reach(p) + 40.0, 600.0) if cybercity.is_one(p) else \
                    g.flat(np.array(p.way), radius={1: 80, 2: 110, 3: 150, 4: 190}[p.size], blend=160)
            p.at = add(b["at"], p.way, b["true"] / ds.SHRINK + p.has["high"])
    return g


# ------------------------------------------------------------------------------------------------- indoors
@dataclass
class Folk:
    """Somebody in a station, a building or a ship."""
    name: str
    role: str
    people: str
    seed: int
    at: tuple  # (x, z)
    yaw: float  # radians, 0 looking along +Z
    clip: str
    y: float = 0.0
    what: str = ""  # what they're there for: goods, bar, missions, ships, crafting, healing, arms, or ""
    path: list = field(default_factory=list)
    t: float = 0.0
    speed: float = 0.0
    stays: bool = True
    hand: int = 0  # one of your own crew (procibattle.crew.Hand)
    make: str = ""  # and what they're made of (procibattle.robots)
    grip: object = None  # a hand has them (procibattle.touching.Hold)
    heed: float = 0.0  # seconds they've still eyes for you, who touched them


HOP = 3.6  # m/s, a jump indoors: about 0.66 m


class Deck(touching.Greeted):
    """The people in an Interior, and you among them. style: a faction's; crowd: how full it is; crew: who they are
    (procibattle.crew.Hands), if it's a ship of yours: nobody else is aboard."""
    low, lean, cover = 0.0, (0.0, 0.0), None  # how you hold yourself, as Outland's (lean: x, z)

    def __init__(self, inn, faction="league", seed=0, crowd=1.0, at=None, yaw=0.0, crew=None):
        self.inn, self.faction = inn, faction
        r = self.rng = random.Random(f"deck-{seed}")
        f = FACTIONS[faction]
        names = Names(r.randrange(1 << 30), f["names"])
        self.folk, self.taken = [], set()
        self.spots = [_flat_spot(s) for s in inn.spots]
        for i, s in enumerate(self.spots):
            y = inn.floor(*s.at) or 0.0
            role = {
                "goods": "trader", "bar": "civilian", "missions": "officer", "ships": "engineer",
                "crafting": "engineer", "healing": "crew", "arms": "guard"
            }.get(s.what)
            if s.kind == "counter":
                self.taken.add(i)
                self.folk.append(
                    Folk(names.word(), role or "trader", f["people"], r.randrange(1, 9), s.at, math.radians(s.yaw),
                         "idle", y, s.what))
            elif r.random() < {"sit": 0.35, "console": 0.4, "stand": 0.35}.get(
                    s.kind, 0.0) * crowd and (s.kind != "console" or s.what in ("", "crew")) and len(self.folk) < 34:
                self.taken.add(i)
                self.folk.append(
                    Folk(names.word(), role or r.choice(["crew", "engineer", "civilian", "trader", "pilot"]),
                         f["people"], r.randrange(1, 9), s.at, math.radians(s.yaw),
                         {"sit": "sit", "console": "work"}.get(s.kind, r.choice(["idle", "talk"])), y, stays=s.kind
                         != "stand", t=r.uniform(5, 40)))
        rooms = [q for q in inn.rooms if q.kind in ("hall", "corridor", "market", "garden", "bay") and q.name != "out"]
        for q in rooms * 2:
            if r.random() < 0.6 * crowd and len(self.folk) < 40:
                x, z = q.middle
                if inn.floor(x, z, 0.3) is not None:
                    self.folk.append(
                        Folk(names.word(), r.choice(["crew", "civilian", "trader", "engineer", "guard"]), f["people"],
                             r.randrange(1, 9), (x, z), r.uniform(0, 6), "idle", inn.floor(x, z), stays=False,
                             t=r.uniform(0, 9)))
        if crew is not None:
            self._muster(crew)
        self.at = at or self._door()
        self.yaw, self.pitch, self.speed = yaw, 0.0, 0.0
        self.y = self.under = inn.floor(*self.at) or 0.0  # your feet; the floor under them
        self.lift = self.rise = 0.0  # how far off it you've jumped, and how fast you're going up

    def _muster(self, crew):
        """The crew at their places, as many as are up and about: the best of each job first."""
        r, ranks = self.rng, {}
        for h in sorted(crew, key=lambda h: -h.level):
            ranks.setdefault(h.job, []).append(h)
        turn = [h for row in itertools.zip_longest(*ranks.values()) for h in row if h is not None]
        self.folk, self.taken = [], set()
        work = [(i, s) for i, s in enumerate(self.spots) if s.kind in ("console", "stand", "sit") and s.what != "helm"]
        work.sort(key=lambda e: ("console", "stand", "sit").index(e[1].kind))
        rooms = [q for q in self.inn.rooms if q.name != "out" and min(q.x1 - q.x0, q.z1 - q.z0) > 1.2]
        for h in turn[:max(4, min(34, len(work) + 2 * len(rooms)))]:
            role = {"gunner": "crew", "purser": "trader", "marine": "guard"}.get(h.job, h.job)
            if work and (r.random() < 0.65 or not rooms):
                i, s = work.pop(0)
                self.taken.add(i)
                at, yaw = s.at, math.radians(s.yaw)
                clip, stays = {"sit": "sit", "console": "work"}.get(s.kind, "idle"), s.kind != "stand"
            elif rooms:
                yaw, clip, stays = r.uniform(0, 6), r.choice(("idle", "talk")), False
                for _ in range(12):
                    q = r.choice(rooms)
                    at = r.uniform(q.x0 + 0.5, q.x1 - 0.5), r.uniform(q.z0 + 0.5, q.z1 - 0.5)
                    if self.inn.floor(*at, 0.35) is not None and all(math.dist(at, f.at) > 0.9 for f in self.folk):
                        break
                else:
                    continue
            else:
                break
            self.folk.append(Folk(h.name, role, h.people, h.seed, tuple(at), yaw, clip, self.inn.floor(*at) or 0.0,
                                  stays=stays, t=r.uniform(3, 20), hand=h.id, make=h.make))

    def _door(self):
        for name in ("out", "bay", "hall"):
            q = next((q for q in self.inn.rooms if q.name == name), None)
            if q is not None:
                x, z = q.middle
                if self.inn.floor(x, z, 0.3) is not None:
                    return x, z
        way = getattr(self.inn, "way_out", None)
        return tuple(way) if way else self.inn.rooms[0].middle

    def walk(self, move, dt, run=False, jump=0.0):
        """You: move is right and ahead, as Outland's; jump: off the floor, as hard as that (1: most people)."""
        x, z = move
        if abs(self.y - self.lift - self.under) > 1e-6:  # (something else has put your feet there)
            self.under, self.lift, self.rise = self.y, 0.0, 0.0
        if jump and not self.lift and not self.rise:
            self.rise = HOP * float(jump)
        n = max(1.0, math.hypot(x, z))
        top = (5.2 if run else 2.9) * dt / n
        s, c = math.sin(self.yaw), math.cos(self.yaw)
        d = (-x * c + z * s) * top, (x * s + z * c) * top
        for f in self.folk:  # not through people
            if math.dist(f.at,
                         (self.at[0] + d[0], self.at[1] + d[1])) < 0.55 < math.dist(f.at, self.at) and not f.speed:
                d = (0.0, 0.0)
        was = self.at
        self.at = self.inn.move(self.at, d, 0.3)
        self.speed = math.dist(was, self.at) / max(dt, 1e-6)
        y = self.inn.floor(*self.at)
        if y is not None:
            self.under += (y - self.under) * min(1.0, dt * 12)
        if self.lift or self.rise:
            self.lift += self.rise * dt - 4.9 * dt * dt
            self.rise -= 9.8 * dt
            q = self.inn.where(*self.at)
            top = max(0.0, (q.high if q is not None else 2.35) - 1.85)
            if self.lift > top:
                self.lift, self.rise = top, min(0.0, self.rise)
            if self.lift <= 0 and self.rise <= 0:
                self.lift = self.rise = 0.0
        self.y = self.under + self.lift

    def step(self, dt):
        r = self.rng
        for f in self.folk:
            if self._in_hand(f, dt) or f.stays:
                continue
            f.t -= dt
            if f.path:
                x, z = f.path[0]
                dx, dz = x - f.at[0], z - f.at[1]
                n = math.hypot(dx, dz)
                if n < 0.15:
                    f.path.pop(0)
                elif math.dist(f.at, self.at) < 0.9 and (dx * (self.at[0] - f.at[0]) + dz * (self.at[1] - f.at[1])) > 0:
                    f.speed, f.clip = 0.0, "idle"  # you're in the way
                else:
                    want = math.atan2(dx, dz)
                    f.yaw += math.remainder(want - f.yaw, 2 * math.pi) * min(1.0, dt * 7)
                    f.speed, f.clip = 1.3, "walk"
                    k = min(n, 1.3 * dt) / n
                    f.at = f.at[0] + dx * k, f.at[1] + dz * k
                    f.y = self.inn.floor(*f.at) or f.y
                if not f.path:
                    f.speed, f.clip, f.t = 0.0, "idle", r.uniform(4, 22)
            elif f.t <= 0:
                f.t = 5.0
                rooms = [
                    q for q in self.inn.rooms
                    if q.kind in ("hall", "corridor", "market", "bar", "garden", "bay") and q.name != "out"
                ]
                if rooms:
                    q = r.choice(rooms)
                    to = r.uniform(q.x0 + 1, q.x1 - 1), r.uniform(q.z0 + 1, q.z1 - 1)
                    if self.inn.floor(*to, 0.4) is not None:
                        path = self.inn.way(f.at, to)
                        f.path = clear_path(self.inn, f.at, path) if path else []

    def near(self, reach=2.7, seats=False):
        """Whoever you could talk to, or a spot to use (a console, a bed, the helm; any free seat too), or None."""
        best = None
        s, c = math.sin(self.yaw), math.cos(self.yaw)
        spots = [
            q for i, q in enumerate(self.spots)
            if i not in self.taken and q.kind in ("console", "bed", "sit") and (q.kind != "sit" or q.what or seats)
        ]
        for f in self.folk + spots:
            dx, dz = f.at[0] - self.at[0], f.at[1] - self.at[1]
            d = math.hypot(dx, dz)
            if d < reach + (0.8 if getattr(f, "what", "") else 0.0) and (dx * s + dz * c) > d * 0.3 or d < 0.8:
                if best is None or d < best[0]:
                    best = d, f
        return best[1] if best else None


def _flat_spot(s):
    return replace(s, at=(s.at[0], s.at[-1]))


def clear_path(inn, at, path):
    """A path, if it's clear all the way (furniture isn't walked through); else none."""
    p = at
    for q in path:
        n = max(1, int(math.dist(p, q) / 0.4))
        for i in range(1, n + 1):
            x, z = p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n
            if inn.floor(x, z, 0.22) is None:
                return []
        p = q
    return list(path)


CHAT = {
    "league": [
        "Everything through the locks gets written down. Everything.",
        "The dues went up again. For the convoys, they say.",
        "My brother flies with the watch. He says the lanes are worse than they tell us."
    ], "combine": [
        "We've a cousin on that ship, whichever ship you mean.", "Ask me what it costs. Then ask again tomorrow.",
        "Paid is paid. We don't look in crates."
    ], "aumbrel": [
        "You are very quick. We mean it kindly.", "This garden is older than your alphabet.",
        "We remember the sun before this one."
    ], "grown": [
        "The hull is hungry today. Stand a little back.", "You smell of metal. It will pass.",
        "We didn't build this. We asked it."
    ], "cut": [
        "That question has four sides. Choose one.", "We disagreed about you. It was brief: eleven years.",
        "Mind the light. It's thinking."
    ], "engine": [
        "ROOM IS BEING MADE. YOU ARE STANDING IN IT.", "THIS UNIT IS PERMITTED TO CONVERSE.",
        "STATE PURPOSE. PURPOSE NOTED."
    ], "you": [
        "Good to see you about, Captain.", "Better than the last lot, if you ask me.",
        "Is it true we're getting new water filters?", "My wages came on time. I wrote it down."
    ], "reavers": ["You're new. That's a bad thing to be.", "Hands where I can count them."],
    "grey": ["It says nothing.", "It turns its head as if you'd said something a long time ago."]
}


def chat(u, who, faction, rng=random):
    """Something somebody says: about themselves, a price, a war or the news."""
    k, here = rng.random(), u.systems[u.you.system]
    if rng.random() < 0.03 and (told := u.alley_clue(rng)):
        return f"You didn't hear it from me. {told}."
    if rng.random() < 0.05 and (told := u.genome_clue(rng, 3)):  # (what's exact is on the stones)
        return f"You'll laugh. {told}."
    if rng.random() < 0.03 and (told := u.hollow_clue()):
        return f"My mother told me this one. {told}."
    if k < 0.25 and (wars := [f for f in FACTIONS if f not in (faction, "you") and u.at_war(faction, f)]):
        return f"We're at war with {FACTIONS[rng.choice(wars)]['name'].replace('The ', 'the ')}, or hadn't you heard?"
    if k < 0.5:
        out = [(p, g) for p in u.markets(here.id, 1) for g in p.room if p.fill(g) < 0.15]
        if out:
            p, g = rng.choice(out)
            return f"They're crying out for {g} at {p.name}."
    if k < 0.62 and u.news:
        return f"Did you hear? {u.news[-1 - rng.randrange(min(4, len(u.news)))][1]}"
    if k < 0.7 and here.danger > 0.2:
        return "Keep your shields up out there. This system isn't what it was."
    return rng.choice(CHAT[faction])


__all__ = [
    "CHAT", "FOR_SALE", "GEAR", "GUNS", "ITEMS", "LORE", "OPEN", "PIECES", "RECIPES", "SITES", "Deck", "Folk", "Mob",
    "Node", "Outland", "Site", "Species", "Thing", "buy", "buy_gun", "chat", "craft", "eat", "foot", "give", "heading",
    "make_ground", "price", "sell", "site_in", "slots", "species_of", "spend", "upgrade", "upgrade_cost"
]
