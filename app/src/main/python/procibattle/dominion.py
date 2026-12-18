"""Galactic Dominion: the rules of a real-time strategy game on a galactic scale, with no graphics, so a
game draws it however it likes (Andopy's galactic_dominion.py draws a galaxy view, a system view and a planet view).

    from procibattle import dominion
    w = dominion.new_game(seed=3, races=["human", "horror"])     # the player is faction 0
    me = w.factions[0]
    w.train(me.bases()[0], "frigate")             # a base's factory builds ships from its queue
    w.order(me.units(kind="frigate"), "move", system=2, pos=(100.0, -50.0))
    w.order([builder], "build", planet=w.systems[0].planets[1], building="mine")
    for _ in range(600):
        w.step(0.1)                               # ships fly, mine, build, fight; AIs think
    w.events                                      # [(kind, thing, ...)] since the last pop_events()
    w.research(me, "frigate")                     # paid now; ("researched", me, "frigate") when it's done
    name = w.add_design(me, design)               # a shipyard design it can fly; w.train(base, name)

The map: four star systems joined by warp lanes. Every system has a star, one asteroid field (alloy, mined
by miners and carried home), two habitable planets with four building slots each (mines make alloy, power
plants energy, defence batteries shoot at foes in orbit) and one Lagrange point, where a faction's base
stands: its factories build every ship, it has guns of its own and a small income. A faction starts with a
base in one system; a constructor can build a base at an empty Lagrange point to claim another. Gates lead
along the lanes: a ship ordered to another system flies to the gate, crosses the lane and comes out of the
far system's gate. Ships, bases and defence batteries carry shields that soak damage before the hull
and come back after SHIELD_DELAY quiet seconds ("shield_down" and "shield_up" events). A faction with no
base, and no constructor that can afford one, is out; the last one left wins.

Research (TECHS, World.research) unlocks the rest: a faction starts with miners, constructors, fighters and
gunships, and researches frigate and cruiser hulls, its race's own ship, more shipyard parts (railguns,
missiles, lances, afterburners, regenerating shields...) and better tiers of every part (Mk II, Mk III), one
tech at a time, paid up front. Its shipyard designs (procibattle.shipyard, World.add_design) then train like
any ship, by name: a design of a hull it can train, with parts it has researched, flies as that ship kind
with numbers scaled by how the design compares with the class's stock loadout. The AIs research their race's
way and refit their warships to each new tier.

Races (RACES) change how a faction's ships and economy work: humans, furrians (fast), robots (tough, quick
factories) and horrors (cheap hulls that mend themselves). Each has a ship and a planet building of its own
(human carrier and trade port, furrian prowler and lodge, robot mender and foundry, horror leech and hive);
surface_ref gives a building's model as it stands on the planet. Factions the player doesn't control are run
by AI (see the AI class): it mines, builds on planets, expands, trains a fleet and attacks, in its race's own
way; difficulty ("easy", "normal", "hard") sets the AIs' income and patience.

Coordinates: a system is a plane (x, z) about SYSTEM_RADIUS across, star at the middle; the galaxy has
its own plane (System.pos) the views can use. Everything is plain Python: deterministic for a seed.
"""

import math
import random

from . import fleet
from . import galaxy as G
from . import shipyard as SY

RESOURCES = ("alloy", "energy")
SYSTEM_RADIUS = 1000.0
SYSTEMS = 4
SLOTS = 4                       # building slots on a planet
GATE_RADIUS = 940.0
LANE_TIME = 14.0                # seconds to cross an average lane
FIELD_ALLOY = 15000             # alloy in an asteroid field
MINE_RATE = 9.0                 # alloy a second a miner digs
START = {"alloy": 600, "energy": 300}
SHIELD_DELAY = 5.0              # seconds without a hit before a shield starts to come back
SHIELD_REGEN = 0.1              # of its strength a second, once it does
UNIT_CAP = 60              # ships a faction may have, queued ones included (wings and lodge guards aside)
HABITABLE = ["terran", "ocean", "jungle", "desert", "arid", "tundra", "ice"]

RACES = {  # theme for procibattle.fleet.faction, a line about them, their multipliers, their own ship and
    # planet building, and how their AI plays (ai: seconds before it attacks, how strong a fleet it waits for,
    # constructors it keeps, the warships it trains and how often, raid: it hits the economy first, guard: it
    # fortifies its planets early)
    "human": dict(name="Humans", theme="human", about="Adaptable: no weakness and no edge. Balanced ships, "
                  "steady industry. Their carriers launch fighter wings; trade ports make alloy and energy.",
                  hp=1.0, damage=1.0, speed=1.0, cost=1.0, build=1.0, mining=1.0, income=1.0, regen=0.0,
                  shield=1.0, unit="carrier", building="trade_port",
                  ai=dict(grace=210.0, need=1.0, builders=2, raid=False, guard=False,
                          mix={"fighter": 1, "gunship": 2, "frigate": 2, "cruiser": 1, "carrier": 1})),
    "furrian": dict(name="Furrians", theme="furrian", about="Pack hunters: fast ships that strike hard, on "
                    "thinner hulls. Prowlers raid miners and buildings; hunting lodges raise fighters.",
                    hp=0.85, damage=1.12, speed=1.3, cost=1.0, build=1.0, mining=1.0, income=1.0, regen=0.0,
                    shield=0.9, unit="prowler", building="lodge",
                    ai=dict(grace=150.0, need=0.8, builders=1, raid=True, guard=False,
                            mix={"fighter": 2, "gunship": 2, "prowler": 3, "frigate": 1})),
    "robot": dict(name="Robots", theme="robotic", about="Machine patience: tough hulls, quick factories and "
                  "rich mines, on slow engines. Menders repair the fleet; foundries pour out alloy.",
                  hp=1.2, damage=1.0, speed=0.85, cost=1.0, build=0.8, mining=1.2, income=1.0, regen=0.0,
                  shield=1.25, unit="mender", building="foundry",
                  ai=dict(grace=270.0, need=1.3, builders=2, raid=False, guard=True,
                          mix={"gunship": 1, "frigate": 2, "cruiser": 2, "mender": 1})),
    "horror": dict(name="Horrors", theme="horror", about="Living fleets: cheap hulls that grow back, from a "
                   "slower economy. Leeches heal on what they bite; hives guard and regrow their worlds.",
                   hp=1.0, damage=1.0, speed=1.0, cost=0.85, build=1.0, mining=1.0, income=0.85, regen=0.012,
                   shield=0.5, unit="leech", building="hive",
                   ai=dict(grace=180.0, need=0.9, builders=2, raid=False, guard=False,
                           mix={"fighter": 3, "leech": 3, "gunship": 1})),
}
RACE_NAMES = list(RACES)
DIFFICULTY = {  # the AIs' income, and how strong a fleet they wait for before they attack
    "easy": dict(income=0.75, need=1.35), "normal": dict(income=1.0, need=1.0), "hard": dict(income=1.3, need=0.8)}

UNITS = {  # fleet class, role, cost (alloy, energy), seconds to build, shield, hull, damage/s, range, speed
    "miner": dict(ship="miner", role="miner", cost=(120, 0), time=18, shield=40, hp=320, dps=0, range=0, speed=55,
                  size=14, cargo=60, label="Miner", about="Digs alloy in the asteroid field and carries it home"),
    "constructor": dict(ship="shuttle", role="builder", cost=(200, 60), time=24, shield=40, hp=240, dps=0,
                        range=0, speed=70, size=11, label="Constructor",
                        about="Builds mines, power plants and defences on planets, and new bases"),
    "fighter": dict(ship="fighter", role="warship", cost=(70, 20), time=9, shield=30, hp=90, dps=9, range=110,
                    speed=150, size=8, label="Fighter", about="Quick and cheap"),
    "gunship": dict(ship="gunship", role="warship", cost=(160, 50), time=16, shield=90, hp=280, dps=18, range=160,
                    speed=110, size=11, label="Gunship", about="A fast escort with turrets"),
    "frigate": dict(ship="frigate", role="warship", cost=(330, 120), time=32, shield=320, hp=950, dps=34,
                    range=220, speed=80, size=18, label="Frigate", about="The line of battle"),
    "cruiser": dict(ship="cruiser", role="warship", cost=(800, 320), time=65, shield=900, hp=2700, dps=85,
                    range=300, speed=55, size=28, label="Cruiser", about="Slow, long-ranged and hard to kill"),
    # each race's own ship (race: who can build it)
    "carrier": dict(ship="carrier", role="warship", cost=(900, 400), time=75, shield=1100, hp=3400, dps=30,
                    range=260, speed=50, size=32, label="Carrier", race="human", wing=4, launch=10.0,
                    about="Launches a wing of four fighters and keeps it topped up"),
    "prowler": dict(ship="scout", role="warship", cost=(220, 90), time=18, shield=70, hp=260, dps=22, range=130,
                    speed=190, size=9, label="Prowler", race="furrian", raid=2.5,
                    about="A fast raider: hits ships and buildings without guns two and a half times as hard"),
    "mender": dict(ship="battleboat", role="warship", cost=(380, 180), time=34, shield=520, hp=1300, dps=10,
                   range=150, speed=70, size=16, label="Mender", race="robot", repair=16.0, reach=260.0,
                   about="Repairs the three most damaged ships near it"),
    "leech": dict(ship="courier", role="warship", cost=(240, 60), time=20, shield=90, hp=420, dps=24, range=140,
                  speed=120, size=10, label="Leech", race="horror", drain=0.6,
                  about="Heals itself by most of the damage it does"),
}
WARSHIPS = [k for k, u in UNITS.items() if u["role"] == "warship" and not u.get("race")]
BUILDINGS = {  # on a planet's slots: cost, seconds to build, shield, hull, what it makes a second (or its guns)
    "mine": dict(cost=(150, 0), time=20, hp=500, alloy=2.4, energy=0.0, dps=0, range=0, orbital="factory",
                 label="Mine", about="Alloy from the planet's crust"),
    "power": dict(cost=(120, 0), time=18, hp=420, alloy=0.0, energy=2.2, dps=0, range=0, orbital="solar_farm",
                  label="Power plant", about="Energy for the bigger ships"),
    "defense": dict(cost=(220, 100), time=26, shield=400, hp=1000, alloy=0.0, energy=0.0, dps=26, range=260,
                    orbital="defense", label="Defence battery", about="Fires on foes near the planet"),
    # each race's own building (race: who can build it)
    "trade_port": dict(cost=(260, 80), time=30, shield=150, hp=700, alloy=1.6, energy=1.6, dps=0, range=0,
                       orbital="station", race="human", label="Trade port", about="Alloy and energy from trade"),
    "lodge": dict(cost=(240, 60), time=28, hp=650, alloy=0.0, energy=0.0, dps=0, range=0, orbital="outpost",
                  race="furrian", spawn=45.0, keep=3, label="Hunting lodge",
                  about="Raises a fighter every 45 s, up to three at a time"),
    "foundry": dict(cost=(300, 0), time=30, hp=900, alloy=4.5, energy=-1.0, dps=0, range=0, orbital="depot",
                    race="robot", label="Foundry", about="Much alloy, for a little energy"),
    "hive": dict(cost=(200, 40), time=26, hp=800, alloy=1.4, energy=0.6, dps=14, range=220, orbital="habitat",
                 race="horror", regrow=0.02, label="Hive",
                 about="Alloy and energy; its tendrils sting foes in orbit and the planet's buildings grow back"),
}
# what the planet view draws for a building: humans build outposts (procibattle.kits.landing), the other
# races their settlements' space-age buildings (settlement/building in their race's style)
SURFACE = {"human": {"mine": ("landing/outpost", "drill_rig"), "power": ("landing/outpost", "solar_array"),
                     "defense": ("rts/building", "gun_turret"), "trade_port": ("rts/building", "depot")},
           "other": {"mine": "workshop", "power": "granary", "defense": "tower", "lodge": "hall",
                     "foundry": "landmark", "hive": "temple"}}
# research (World.research): what each tech costs (alloy, energy), its seconds, the techs it needs first, and what
# it unlocks: hulls (ship kinds a base can train; "own" is the race's own ship), parts (procibattle.shipyard
# families the shipyard may fit) or tier (the best Mk of every part)
TECHS = {
    "frigate": dict(label="Frigate hulls", cost=(250, 150), time=40, needs=[], hulls=["frigate"],
                    about="The line of battle: frigates at every base"),
    "cruiser": dict(label="Cruiser hulls", cost=(600, 350), time=70, needs=["frigate"], hulls=["cruiser"],
                    about="Slow, long-ranged, hard to kill"),
    "own": dict(label="Race ship", cost=(450, 250), time=55, needs=["frigate"], hulls=["own"],
                about="Your race's own ship"),
    "railgun": dict(label="Railguns", cost=(150, 100), time=30, needs=[], parts=["railgun"],
                    about="Slow, long-ranged slugs for weapon slots"),
    "missiles": dict(label="Missile racks", cost=(180, 120), time=35, needs=[], parts=["missiles"],
                     about="Guided missiles: hard-hitting and long-ranged"),
    "flak": dict(label="Flak turrets", cost=(120, 80), time=25, needs=[], parts=["flak"],
                 about="Short-ranged bursts that stop fighters"),
    "lance": dict(label="Lances", cost=(400, 300), time=60, needs=["railgun", "frigate"], parts=["lance"],
                  about="Heavy beam turrets for M and L hulls"),
    "afterburner": dict(label="Afterburners", cost=(140, 100), time=30, needs=[], parts=["afterburner"],
                        about="More push for much more power"),
    "ion_drive": dict(label="Ion drives", cost=(120, 80), time=25, needs=[], parts=["ion_drive"],
                      about="Light, frugal engines"),
    "regen_shield": dict(label="Regenerating shields", cost=(160, 120), time=35, needs=[], parts=["regen_shield"],
                         about="Shields that come back by themselves"),
    "ablative": dict(label="Ablative armour", cost=(100, 60), time=25, needs=[], parts=["ablative"],
                     about="Lighter armour plates"),
    "repair": dict(label="Repair bays", cost=(200, 150), time=40, needs=[], parts=["repair_bay", "tractor"],
                   about="Hulls that mend in flight, and tractor beams"),
    "hangar": dict(label="Hangars", cost=(350, 200), time=50, needs=["cruiser"], parts=["hangar", "drone_bay"],
                   about="Hangars and drone bays for big hulls"),
    "antimatter": dict(label="Antimatter cores", cost=(450, 350), time=70, needs=["mk2"], parts=["antimatter"],
                       about="Far more power for less weight"),
    "cloak": dict(label="Cloaks", cost=(500, 400), time=80, needs=["mk2"], parts=["cloak"],
                  about="Hides a ship while it holds its fire"),
    "mk2": dict(label="Mk II parts", cost=(500, 300), time=60, needs=[], tier=2,
                about="Every part you know, a tier better"),
    "mk3": dict(label="Mk III parts", cost=(1100, 700), time=100, needs=["mk2"], tier=3,
                about="The best of every part"),
}
START_HULLS = ["miner", "constructor", "fighter", "gunship"]
START_PARTS = ["blaster", "turret", "thruster", "fusion", "deflector", "plating", "sensor", "drill", "cargo_pod",
               "wings"]

BASE = dict(cost=(800, 300), time=55, shield=1500, hp=4500, dps=60, range=320, alloy=2.0, energy=1.4,
            orbital="shipyard", label="Base", queue=5)
COLOURS = [(70, 150, 240), (230, 80, 70), (90, 200, 110), (240, 190, 60)]


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _toward(a, b, step):
    d = _dist(a, b)
    if d <= step or d < 1e-6:
        return (b[0], b[1]), True
    return (a[0] + (b[0] - a[0]) * step / d, a[1] + (b[1] - a[1]) * step / d), False


def _polar(r, deg):
    a = math.radians(deg)
    return (r * math.cos(a), r * math.sin(a))


def surface_ref(race, kind, seed=0):
    """The model ref the planet view draws a building with: {"asset", "variant", "seed", "params"}."""
    if race == "human":
        asset, variant = SURFACE["human"][kind]
        return {"asset": asset, "variant": variant, "seed": seed, "params": {}}
    return {"asset": "settlement/building", "variant": SURFACE["other"][kind], "seed": seed,
            "params": {"race": RACES[race]["theme"], "era": "space"}}


# --------------------------------------------------------------------------- the map
class Planet:
    """A habitable world: SLOTS building slots; owner is whoever has buildings on it (None: nobody)."""
    kind = "planet"

    def __init__(self, system, index, name, variant, seed, pos, size):
        self.system, self.index, self.name = system, index, name
        self.variant, self.seed, self.pos, self.size = variant, seed, pos, size
        self.buildings = []

    @property
    def owner(self):
        return self.buildings[0].owner if self.buildings else None

    def free(self):
        return SLOTS - len(self.buildings)

    def slot_pos(self, k):
        """Where building slot k orbits (for drawing and for its guns' reach)."""
        x, z = _polar(self.size + 30.0, 45.0 + 90.0 * k)
        return (self.pos[0] + x, self.pos[1] + z)


class Field:
    """The system's asteroid field: alloy left to mine."""
    kind = "field"

    def __init__(self, system, name, seed, pos, size):
        self.system, self.name, self.seed, self.pos, self.size = system, name, seed, pos, size
        self.alloy = float(FIELD_ALLOY)


class Lagrange:
    """The Lagrange point where a base stands (or can be built)."""
    kind = "lagrange"

    def __init__(self, system, name, pos):
        self.system, self.name, self.pos = system, name, pos
        self.base = None


class Gate:
    kind = "gate"

    def __init__(self, system, to, name, pos, seed):
        self.system, self.to, self.name, self.pos, self.seed = system, to, name, pos, seed


class System:
    """A star system: star (space.STAR_CLASSES), planets (two), field, lagrange, gates ({to: Gate}), pos (on
    the galaxy's plane)."""

    def __init__(self, index, name, star, seed, pos):
        self.index, self.name, self.star, self.seed, self.pos = index, name, star, seed, pos
        self.planets, self.field, self.lagrange, self.gates = [], None, None, {}

    @property
    def owner(self):
        b = self.lagrange.base
        return b.owner if b is not None and b.built else None

    def bodies(self):
        return self.planets + [self.field, self.lagrange] + list(self.gates.values())


# --------------------------------------------------------------------------- what fights
class Thing:
    """Something with a hull: a Unit, a Base or a Building. Most have a shield too (shield, max_shield):
    it takes damage before the hull does, and comes back SHIELD_DELAY seconds after the last hit. soaked
    adds up what the shield took (a view reads and clears it to light the shield up), and calm counts the
    seconds since the last hit."""
    dps = 0.0
    range = 0.0
    target = None
    shield = max_shield = soaked = 0.0
    calm = 0.0

    def _shields(self, spec):
        self.max_shield = self.shield = spec.get("shield", 0) * self.owner.traits.get("shield", 1.0)
        self.soaked, self.calm = 0.0, SHIELD_DELAY

    def hurt(self, amount, by=None):
        if not self.alive:
            return
        self.calm = 0.0
        if self.shield > 0:
            took = min(self.shield, amount)
            self.shield -= took
            self.soaked += took
            amount -= took
            if self.shield <= 0:
                self.shield = 0.0
                self.world._event("shield_down", self, by)
        self.hit_by = by
        if amount <= 0:
            return
        self.hp -= amount
        if self.hp <= 0:
            self.hp = 0.0
            self.alive = False
            self.world._destroyed(self, by)


class Unit(Thing):
    """A ship: kind (UNITS), owner (a Faction), system, pos, hp; order (a dict or None); lane (while
    crossing one: {"a", "b", "t", "time"}); target (what it's firing at, or None); cargo (miners)."""

    def __init__(self, world, uid, kind, owner, system, pos, design=None):
        spec, race = owner.spec(design or kind), owner.traits
        self.design = design                  # the name of its design (Faction.designs), or None: stock
        self.world, self.id, self.kind, self.owner = world, uid, kind, owner
        self.system, self.pos = system, (float(pos[0]), float(pos[1]))
        self.max_hp = self.hp = spec["hp"] * race["hp"]
        self._shields(spec)
        self.dps, self.range = spec["dps"] * race["damage"], float(spec["range"])
        self.speed = spec["speed"] * race["speed"]
        self.size, self.role = spec["size"], spec["role"]
        self.heading = 0.0
        self.order, self.route, self.lane, self.target = None, [], None, None
        self.cargo, self.alive, self.hit_by = 0.0, True, None
        self.work = 0.0                       # seconds into the job (mining, building)
        self.parent = None                    # the carrier or lodge that launched it (a wing's fighter)
        self.timer = 0.0                      # a carrier's next launch

    @property
    def label(self):
        return UNITS[self.kind]["label"]

    def idle(self):
        return self.order is None


class Base(Thing):
    """A faction's base at a Lagrange point: guns, a factory queue ([kind, ...]; the first one is being
    built, progress seconds into it), a small income. Being built (built False), it has no guns and
    progress counts towards BASE["time"]."""

    def __init__(self, world, owner, site, built=True):
        self.world, self.owner, self.site = world, owner, site
        self.system, self.pos = site.system, site.pos
        self.max_hp = BASE["hp"] * owner.traits["hp"]
        self.built = built
        self.hp = self.max_hp if built else self.max_hp * 0.1
        self._shields(BASE)
        if not built:
            self.shield = 0.0
        self.dps, self.range = BASE["dps"] * owner.traits["damage"], float(BASE["range"])
        self.queue, self.progress, self.rally = [], 0.0, None
        self.alive, self.hit_by, self.size = True, None, 40.0
        self.kind = "base"

    @property
    def label(self):
        return f"{self.owner.name} base" if self.built else "Base (building)"


class Building(Thing):
    """A building on a planet: kind (BUILDINGS), owner, planet, slot; built once progress reaches its time."""

    def __init__(self, world, kind, owner, planet, slot):
        spec = BUILDINGS[kind]
        self.world, self.kind, self.owner, self.planet, self.slot = world, kind, owner, planet, slot
        self.system, self.pos = planet.system, planet.slot_pos(slot)
        self.max_hp = spec["hp"] * owner.traits["hp"]
        self.hp = self.max_hp * 0.1
        self._shields(spec)
        self.shield = 0.0                     # it comes up once the building is done
        self.dps, self.range = spec["dps"] * owner.traits["damage"], float(spec["range"])
        self.progress, self.built = 0.0, False
        self.alive, self.hit_by, self.size = True, None, 10.0
        self.timer = 0.0                      # a lodge's next fighter

    @property
    def label(self):
        return BUILDINGS[self.kind]["label"] + ("" if self.built else " (building)")


# --------------------------------------------------------------------------- the sides
class Faction:
    """A side: race (RACES), name, colour, alloy, energy, player (the human's side), out (eliminated);
    look (procibattle.fleet.faction: its ships' and orbitals' model refs, in its race's style)."""

    def __init__(self, world, index, race, player=False, seed=0):
        self.world, self.index, self.race = world, index, race
        self.traits = RACES[race]
        self.look = fleet.faction(self.traits["theme"], world=0, era="space", seed=seed)
        self.name = self.look["name"]
        self.colour = COLOURS[index % len(COLOURS)]
        self.alloy, self.energy = float(START["alloy"]), float(START["energy"])
        self.player, self.out = player, False
        self.ai = None if player else AI(world, self)
        self.mined = self.lost = self.killed = 0
        self.known = set()                    # techs researched (TECHS)
        self.research = None                  # [tech, seconds into it] while one is being researched
        self.hulls = set(START_HULLS)         # ship kinds its bases may train
        self.families = set(START_PARTS)      # shipyard part families it may fit
        if self.look["style"] == "grown":     # grown hulls carry regenerating shields from the start
            self.families.add("regen_shield")
        self.tier = 1                         # the best Mk of its parts
        self.designs = {}                     # name -> {"design", "kind", "spec", "stats"} (add_design)

    def units(self, kind=None, system=None):
        return [u for u in self.world.units if u.owner is self and (kind is None or u.kind == kind)
                and (system is None or u.system == system)]

    def bases(self, built=True):
        return [s.lagrange.base for s in self.world.systems if s.lagrange.base is not None
                and s.lagrange.base.owner is self and (s.lagrange.base.built or not built)]

    def buildings(self, kind=None):
        return [b for s in self.world.systems for p in s.planets for b in p.buildings
                if b.owner is self and (kind is None or b.kind == kind)]

    def can_build(self, kind):
        """Whether this race may build a ship or a planet building (each race has one of each of its own); a ship
        also needs its hull researched (hulls), a design its kind's."""
        if kind in self.designs:
            return self.can_build(self.designs[kind]["kind"])
        spec = UNITS.get(kind) or BUILDINGS.get(kind)
        if spec is None:
            return False
        if spec.get("race") and spec["race"] != self.race:
            return False
        return kind not in UNITS or kind in self.hulls

    def spec(self, entry):
        """The numbers of a ship kind (UNITS) or of one of its designs (by name)."""
        if entry in self.designs:
            return self.designs[entry]["spec"]
        return UNITS[entry]

    def kind_of(self, entry):
        """The ship kind a queue entry (a kind or a design's name) trains."""
        return self.designs[entry]["kind"] if entry in self.designs else entry

    def label_of(self, entry):
        return entry if entry in self.designs else UNITS[entry]["label"]

    # ------------------------------------------------------------------ research and designs
    def techs(self):
        """Techs it could research now: not known, not under way, with what they need known."""
        busy = self.research[0] if self.research else None
        return [t for t, spec in TECHS.items() if t not in self.known and t != busy
                and all(n in self.known for n in spec["needs"])]

    def parts(self):
        """The shipyard part ids it may fit: its families, in every size, up to its tier."""
        return {pid for pid, p in SY.PARTS.items() if p["family"] in self.families and p["tier"] <= self.tier}

    def classes(self):
        """The hull classes (procibattle.fleet) its shipyard may design: those of the ship kinds it can train."""
        return [UNITS[k]["ship"] for k in self.unit_kinds()]

    def kind_for(self, cls):
        """The ship kind a hull class flies as (a frigate design is a frigate), or None."""
        return next((k for k in self.unit_kinds() if UNITS[k]["ship"] == cls), None)

    def stock(self, kind, tier=1):
        """A shipyard design of a ship kind's own loadout, in the race's style."""
        return SY.stock(UNITS[kind]["ship"], style=self.look["style"], trim=self.look["trim"],
                        glow=self.look["glow"], seed=self.index, tier=tier, name=UNITS[kind]["label"])

    def problems(self, design):
        """Why a design can't be added (an empty list if it can): a hull it can't train, parts it hasn't
        researched, or whatever stops it flying (procibattle.shipyard.validate)."""
        out = []
        if self.kind_for(design.get("class")) is None:
            out.append(f"{design.get('class')} hulls aren't researched")
        allowed = self.parts()
        missing = sorted({p["id"] for _, p in SY.installed(design) if p["id"] not in allowed})
        if missing:
            out.append("not researched: " + ", ".join(SY.part(m)["name"] for m in missing))
        return out + SY.validate(design)

    def unit_kinds(self):
        return [k for k in UNITS if self.can_build(k)]

    def building_kinds(self):
        return [k for k in BUILDINGS if self.can_build(k)]

    def cost(self, alloy, energy):
        m = self.traits["cost"]
        return int(round(alloy * m)), int(round(energy * m))

    def can_pay(self, cost):
        return self.alloy >= cost[0] and self.energy >= cost[1]

    def pay(self, cost):
        if not self.can_pay(cost):
            return False
        self.alloy -= cost[0]
        self.energy -= cost[1]
        return True

    def income(self):
        """(alloy, energy) a second from bases and planet buildings (not counting miners)."""
        m = self.traits["income"] * (1.0 if self.player else DIFFICULTY[self.world.difficulty]["income"])
        a = sum(BASE["alloy"] for _ in self.bases()) + sum(BUILDINGS[b.kind]["alloy"] for b in self.buildings()
                                                           if b.built) * self.traits["mining"]
        e = sum(BASE["energy"] for _ in self.bases()) + sum(BUILDINGS[b.kind]["energy"] for b in self.buildings()
                                                            if b.built)
        return a * m, e * m

    def best(self, kind):
        """The design to train for a ship kind: the newest of its designs, or the kind itself."""
        names = [n for n, d in self.designs.items() if d["kind"] == kind]
        return names[-1] if names else kind

    def strength(self, system=None):
        return sum(u.dps * (u.hp + u.shield) for u in self.world.units if u.owner is self and u.dps > 0
                   and (system is None or u.system == system and u.lane is None))


# --------------------------------------------------------------------------- the world
class World:
    """A game of Galactic Dominion (see the module doc)."""

    def __init__(self, seed=0, difficulty="normal"):
        if difficulty not in DIFFICULTY:
            raise ValueError(f"unknown difficulty {difficulty!r}: use one of {list(DIFFICULTY)}")
        self.seed, self.difficulty = seed, difficulty
        self.rng = random.Random(seed)
        self.systems, self.lanes, self.factions, self.units = [], [], [], []
        self.time, self.events, self.over, self.winner = 0.0, [], False, None
        self._next_id = 1
        self._think = 0.0

    # ------------------------------------------------------------------ the map
    def neighbours(self, i):
        return sorted({b for a, b in self.lanes if a == i} | {a for a, b in self.lanes if b == i})

    def route(self, a, b):
        """The systems from a to b along the lanes (a not included); [] if a == b."""
        if a == b:
            return []
        prev, todo = {a: None}, [a]
        while todo:
            n = todo.pop(0)
            for m in self.neighbours(n):
                if m not in prev:
                    prev[m] = n
                    todo.append(m)
        if b not in prev:
            return []
        out = [b]
        while prev[out[-1]] != a:
            out.append(prev[out[-1]])
        return out[::-1]

    def lane_time(self, a, b):
        pa, pb = self.systems[a].pos, self.systems[b].pos
        mean = sum(_dist(self.systems[x].pos, self.systems[y].pos) for x, y in self.lanes) / len(self.lanes)
        return LANE_TIME * _dist(pa, pb) / max(1e-6, mean)

    @property
    def player(self):
        return next((f for f in self.factions if f.player), None)

    # ------------------------------------------------------------------ things
    def spawn(self, kind, owner, system, pos, design=None):
        u = Unit(self, self._next_id, kind, owner, system, pos, design)
        self._next_id += 1
        self.units.append(u)
        return u

    def things(self, system):
        """Everything with a hull in a system (not crossing a lane)."""
        s = self.systems[system]
        out = [u for u in self.units if u.system == system and u.lane is None]
        if s.lagrange.base is not None:
            out.append(s.lagrange.base)
        out += [b for p in s.planets for b in p.buildings]
        return out

    def foes(self, of, system, pos, within):
        return [t for t in self.things(system) if t.alive and t.owner is not of.owner and _dist(t.pos, pos) <= within]

    def nearest_foe(self, of, within):
        foes = self.foes(of, of.system, of.pos, within)
        return min(foes, key=lambda t: _dist(t.pos, of.pos)) if foes else None

    def pop_events(self):
        out, self.events = self.events, []
        return out

    def _event(self, *e):
        self.events.append(e)

    # ------------------------------------------------------------------ orders
    def order(self, units, kind, **kw):
        """Orders units: "move" (system, pos), "attack" (target), "mine" (field: miners), "build" (planet and
        building, or site: a Lagrange point for a base: constructors), "stop". A group moving together
        spreads out round the point. False for an order none of them can take."""
        units = [u for u in units if u.alive]
        if kind == "stop":
            for u in units:
                u.order, u.route, u.target = None, [], None
            return bool(units)
        if kind == "move":
            system, pos = int(kw["system"]), kw.get("pos") or (0.0, 0.0)
            n = len(units)
            for k, u in enumerate(units):
                off = (0.0, 0.0) if n == 1 else _polar(14.0 + 9.0 * math.sqrt(k), k * 137.5)
                u.order = {"kind": "move", "system": system, "pos": (pos[0] + off[0], pos[1] + off[1])}
                u.target = None
            return bool(units)
        if kind == "attack":
            t = kw["target"]
            ok = [u for u in units if u.dps > 0 and t.owner is not u.owner]
            for u in ok:
                u.order = {"kind": "attack", "target": t}
            return bool(ok)
        if kind == "mine":
            ok = [u for u in units if u.role == "miner"]
            for u in ok:
                u.order = {"kind": "mine", "field": kw["field"], "phase": "dig"}
                u.work = 0.0
            return bool(ok)
        if kind == "build":
            ok = [u for u in units if u.role == "builder"]
            if not ok:
                return False
            if kw.get("site") is not None:
                site = kw["site"]
                if site.base is not None and (site.base.built or site.base.owner is not ok[0].owner):
                    return False
                for u in ok:
                    u.order = {"kind": "build", "site": site}
                return True
            planet, what, slot = kw["planet"], kw["building"], kw.get("slot")
            if what not in BUILDINGS:
                raise ValueError(f"unknown building {what!r}: use one of {sorted(BUILDINGS)}")
            if not ok[0].owner.can_build(what):
                return False
            if planet.owner not in (None, ok[0].owner) or planet.free() <= 0:
                return False
            if slot is not None and (not 0 <= slot < SLOTS or any(b.slot == slot for b in planet.buildings)):
                return False
            for u in ok:
                u.order = {"kind": "build", "planet": planet, "building": what, "slot": slot}
            return True
        raise ValueError(f"unknown order {kind!r}")

    def train(self, base, kind):
        """Queues a ship at a base (paid now): a ship kind, or the name of one of the faction's designs. False if
        it can't be paid for, the queue is full, the hull isn't researched, the faction's race can't build it or
        the faction already has UNIT_CAP ships."""
        f = base.owner
        if kind not in UNITS and kind not in f.designs:
            raise ValueError(f"unknown ship {kind!r}: use one of {sorted(UNITS)} or a design's name")
        if not f.can_build(kind) or not base.alive or not base.built or len(base.queue) >= BASE["queue"]:
            return False
        own = sum(1 for u in f.units() if u.parent is None) + sum(len(b.queue) for b in f.bases(built=None))
        if own >= UNIT_CAP or not f.pay(f.cost(*f.spec(kind)["cost"])):
            return False
        base.queue.append(kind)
        return True

    def cancel(self, base, k=-1):
        """Takes a ship out of a base's queue and gives its cost back."""
        if not base.queue:
            return False
        kind = base.queue.pop(k)
        a, e = base.owner.cost(*base.owner.spec(kind)["cost"])
        base.owner.alloy += a
        base.owner.energy += e
        if k in (0, -len(base.queue) - 1):
            base.progress = 0.0
        return True

    def research(self, faction, tech):
        """Starts researching a tech (TECHS), paid now; False if it can't: already known or under way, another
        one under way, what it needs isn't known, or it can't be paid for."""
        if tech not in TECHS:
            raise ValueError(f"unknown tech {tech!r}: use one of {sorted(TECHS)}")
        f = faction
        if f.research is not None or tech not in f.techs() or not f.pay(f.cost(*TECHS[tech]["cost"])):
            return False
        f.research = [tech, 0.0]
        return True

    def stop_research(self, faction):
        """Stops the research under way and gives its cost back."""
        f = faction
        if f.research is None:
            return False
        a, e = f.cost(*TECHS[f.research[0]]["cost"])
        f.alloy += a
        f.energy += e
        f.research = None
        return True

    def learn(self, faction, tech):
        """Gives a faction a tech at once (research finishing, or a game's or a test's head start)."""
        f, spec = faction, TECHS[tech]
        f.known.add(tech)
        f.hulls.update(RACES[f.race]["unit"] if h == "own" else h for h in spec.get("hulls", ()))
        f.families.update(spec.get("parts", ()))
        f.tier = max(f.tier, spec.get("tier", 1))
        if f.research and f.research[0] == tech:
            f.research = None
        self._event("researched", f, tech)

    def add_design(self, faction, design, name=None):
        """Adds a shipyard design (procibattle.shipyard, standard or voxel) to what a faction's bases can train,
        under its name (made unique); returns the name, or None if the faction can't fly it (Faction.problems).
        Its numbers scale its kind's (UNITS) by how the design compares with the class's stock loadout: hull,
        shield, damage, range and speed; its cost and build time by its price."""
        f = faction
        if f.problems(design):
            return None
        kind = f.kind_for(design["class"])
        base = UNITS[kind]
        st = SY.stats(design)
        s0 = SY.stats(SY.stock(design["class"], style=design.get("style", f.look["style"])))

        def ratio(k):
            return st[k] / s0[k] if s0[k] else (1.0 if not st[k] else 1.5)
        rng = [w["range"] for w in st["weapons"]] or [0]
        rng0 = [w["range"] for w in s0["weapons"]] or [1]
        price = max(0.3, st["cost"] / max(1.0, s0["cost"]))
        spec = dict(base, hp=base["hp"] * ratio("hull"), shield=base.get("shield", 0) * ratio("shield"),
                    dps=base["dps"] * ratio("dps"), range=base["range"] * max(0.5, max(rng) / max(1, max(rng0))),
                    speed=base["speed"] * ratio("speed"),
                    cost=(int(base["cost"][0] * price), int(base["cost"][1] * price)),
                    time=round(base["time"] * price ** 0.5, 1))
        name = str(name or design.get("name") or base["label"])
        while name in UNITS or name in f.designs:
            head, _, tail = name.rpartition(" ")
            name = f"{head} {int(tail) + 1}" if head and tail.isdigit() else f"{name} 2"
        d = dict(design, name=name)
        f.designs[name] = {"design": d, "kind": kind, "spec": spec, "stats": st}
        self._event("designed", f, name)
        return name

    def demolish(self, building):
        """Pulls down a building (its owner gets half its cost back); False if it's gone already."""
        if not building.alive or building not in building.planet.buildings:
            return False
        f = building.owner
        a, e = f.cost(*BUILDINGS[building.kind]["cost"])
        f.alloy += a * 0.5
        f.energy += max(0, e) * 0.5
        building.alive = False
        building.planet.buildings = [b for b in building.planet.buildings if b is not building]
        self._event("demolished", building)
        return True

    # ------------------------------------------------------------------ a step
    def step(self, dt):
        """Moves the game on dt seconds."""
        if self.over:
            return
        self.time += dt
        for f in self.factions:
            if f.out:
                continue
            a, e = f.income()
            f.alloy += a * dt
            f.energy = max(0.0, f.energy + e * dt)
        for f in self.factions:
            if f.research is not None and not f.out:
                f.research[1] += dt
                if f.research[1] >= TECHS[f.research[0]]["time"]:
                    self.learn(f, f.research[0])
        for s in self.systems:
            b = s.lagrange.base
            if b is not None and b.alive and b.built:
                self._produce(b, dt)
        for u in list(self.units):
            if u.alive:
                self._unit(u, dt)
                self._special(u, dt)
        for s in self.systems:
            for p in s.planets:
                for b in list(p.buildings):
                    if b.alive and b.built:
                        self._special_building(b, dt)
        self._fire(dt)
        self._recharge(dt)
        self._separate(dt)
        self._think += dt
        if self._think >= 1.0:
            for f in self.factions:
                if f.ai is not None and not f.out:
                    f.ai.think(self._think)
            self._think = 0.0
            self._check_out()

    def _wing(self, parent):
        return [u for u in self.units if u.parent is parent and u.alive]

    def _special(self, u, dt):
        """What each race's own ship does besides fighting: carriers launch fighters, menders repair."""
        spec = UNITS[u.kind]
        if u.lane is not None:
            return
        if spec.get("wing"):
            u.timer -= dt
            if u.timer <= 0 and len(self._wing(u)) < spec["wing"]:
                u.timer = spec["launch"]
                x, z = _polar(u.size + 10.0, self.rng.uniform(0, 360))
                f = self.spawn("fighter", u.owner, u.system, (u.pos[0] + x, u.pos[1] + z))
                f.parent = u
                self._event("launched", f, u)
            for f in self._wing(u):            # an idle wing keeps close to its carrier
                if f.idle() and (f.system != u.system or _dist(f.pos, u.pos) > 160.0) and f.lane is None:
                    self.order([f], "move", system=u.system, pos=u.pos)
                elif f.idle() and u.order is not None and u.order.get("kind") == "attack":
                    self.order([f], "attack", target=u.order["target"])
        if spec.get("repair"):
            near = [x for x in self.units if x.owner is u.owner and x is not u and x.system == u.system
                    and x.lane is None and x.hp < x.max_hp and _dist(x.pos, u.pos) <= spec["reach"]]
            near.sort(key=lambda x: x.hp / x.max_hp)
            for x in near[:3]:
                x.hp = min(x.max_hp, x.hp + spec["repair"] * dt)
            u.mending = near[:3]

    def _special_building(self, b, dt):
        """Lodges raise fighters; hives regrow their planet's buildings."""
        spec = BUILDINGS[b.kind]
        if spec.get("spawn"):
            b.timer -= dt
            if b.timer <= 0:
                b.timer = spec["spawn"]
                if len(self._wing(b)) < spec["keep"]:
                    x, z = _polar(20.0, self.rng.uniform(0, 360))
                    f = self.spawn("fighter", b.owner, b.system, (b.pos[0] + x, b.pos[1] + z))
                    f.parent = b
                    self._event("trained", f)
        if spec.get("regrow"):
            for x in b.planet.buildings:
                if x.alive and x.built and x.hp < x.max_hp:
                    x.hp = min(x.max_hp, x.hp + x.max_hp * spec["regrow"] * dt)

    def _produce(self, b, dt):
        if not b.queue:
            b.progress = 0.0
            return
        entry = b.queue[0]
        f = b.owner
        b.progress += dt
        if b.progress >= f.spec(entry)["time"] * f.traits["build"]:
            b.queue.pop(0)
            b.progress = 0.0
            x, z = _polar(b.size + 20.0, self.rng.uniform(0, 360))
            design = entry if entry in f.designs else None
            u = self.spawn(f.kind_of(entry), f, b.system, (b.pos[0] + x, b.pos[1] + z), design)
            if b.rally is not None:
                self.order([u], "move", system=b.rally[0], pos=b.rally[1])
            elif u.role == "miner":
                self.order([u], "mine", field=self.systems[b.system].field)
            self._event("trained", u)

    # ------------------------------------------------------------------ units
    def _travel(self, u, system, pos, dt, near=6.0):
        """Flies u towards pos in system (through the gates); True once there."""
        if u.lane is not None:
            ln = u.lane
            ln["t"] += dt
            if ln["t"] >= ln["time"]:
                g = self.systems[ln["b"]].gates[ln["a"]]
                inward = _toward(g.pos, (0.0, 0.0), 40.0)[0]
                u.system, u.pos, u.lane = ln["b"], inward, None
                self._event("arrived", u, ln["b"])
            return False
        if u.system != system:
            if not u.route or u.route[-1] != system or u.route[0] not in self.neighbours(u.system):
                u.route = self.route(u.system, system)
                if not u.route:
                    return True                # no way there
            nxt = u.route[0]
            gate = self.systems[u.system].gates[nxt]
            u.pos, there = self._fly(u, gate.pos, dt)
            if there or _dist(u.pos, gate.pos) < 12.0:
                u.route = u.route[1:]
                u.lane = {"a": u.system, "b": nxt, "t": 0.0, "time": self.lane_time(u.system, nxt)}
                u.target = None
                self._event("jumped", u, nxt)
            return False
        if _dist(u.pos, pos) <= near:
            return True
        u.pos, there = self._fly(u, pos, dt)
        return there

    def _fly(self, u, goal, dt):
        if _dist(u.pos, goal) > 1e-3:
            u.heading = math.degrees(math.atan2(goal[0] - u.pos[0], goal[1] - u.pos[1]))
        return _toward(u.pos, goal, u.speed * dt)

    def _unit(self, u, dt):
        if u.owner.traits["regen"] and u.hp < u.max_hp:
            u.hp = min(u.max_hp, u.hp + u.max_hp * u.owner.traits["regen"] * dt)
        o = u.order
        if o is None:
            if u.dps > 0 and u.lane is None:         # idle warships close on foes that come near
                foe = self.nearest_foe(u, u.range + 220.0)
                if foe is not None and _dist(u.pos, foe.pos) > u.range * 0.9:
                    u.pos, _ = self._fly(u, foe.pos, dt)
            return
        kind = o["kind"]
        if kind == "move":
            if self._travel(u, o["system"], o["pos"], dt):
                u.order = None
        elif kind == "attack":
            t = o["target"]
            if not t.alive:
                u.order = None
                return
            if u.lane is None and u.system == t.system and _dist(u.pos, t.pos) <= u.range * 0.85:
                return                              # in range: _fire shoots it
            self._travel(u, t.system, t.pos, dt, near=u.range * 0.8)
        elif kind == "mine":
            self._mine(u, o, dt)
        elif kind == "build":
            self._build(u, o, dt)

    def _mine(self, u, o, dt):
        fld = o["field"]
        cap = UNITS[u.kind]["cargo"]
        if o["phase"] == "dig":
            if fld.alloy <= 0 and u.cargo <= 0:
                u.order = None
                return
            if fld.alloy <= 0 or u.cargo >= cap:
                o["phase"] = "home"
                return
            if self._travel(u, fld.system, fld.pos, dt, near=fld.size * 0.6):
                n = min(MINE_RATE * dt, cap - u.cargo, fld.alloy)
                u.cargo += n
                fld.alloy -= n
        else:
            homes = [b for b in u.owner.bases() if b.alive]
            if not homes:
                return
            home = min(homes, key=lambda b: (len(self.route(u.system, b.system)), _dist(u.pos, b.pos)))
            if self._travel(u, home.system, home.pos, dt, near=home.size + 10.0):
                got = u.cargo * u.owner.traits["mining"]
                u.owner.alloy += got
                u.owner.mined += got
                u.cargo = 0.0
                o["phase"] = "dig"

    def _build(self, u, o, dt):
        f = u.owner
        if "site" in o:
            site = o["site"]
            b = site.base
            if b is not None and (b.built or b.owner is not f):
                u.order = None
                return
            if not self._travel(u, site.system, site.pos, dt, near=60.0):
                return
            if b is None:
                if not f.pay(f.cost(*BASE["cost"])):
                    u.order = None
                    self._event("poor", u, "base")
                    return
                b = site.base = Base(self, f, site, built=False)
                b.progress = 0.0
                self._event("started", b)
            self._grow(b, BASE["time"], dt)
            if b.built:
                u.order = None
            return
        planet, what = o["planet"], o["building"]
        mine = [b for b in planet.buildings if b.owner is f and not b.built and b.kind == what]
        if not mine and (planet.owner not in (None, f) or planet.free() <= 0):
            u.order = None
            return
        if not self._travel(u, planet.system, planet.pos, dt, near=planet.size + 40.0):
            return
        if not mine:
            if not f.pay(f.cost(*BUILDINGS[what]["cost"])):
                u.order = None
                self._event("poor", u, what)
                return
            used = {b.slot for b in planet.buildings}
            slot = o.get("slot")
            if slot is None or slot in used:
                slot = next(k for k in range(SLOTS) if k not in used)
            b = Building(self, what, f, planet, slot)
            planet.buildings.append(b)
            self._event("started", b)
        else:
            b = mine[0]
        self._grow(b, BUILDINGS[what]["time"], dt)
        if b.built:
            u.order = None

    def _grow(self, b, seconds, dt):
        seconds *= b.owner.traits["build"]
        b.progress += dt
        b.hp = min(b.max_hp, b.hp + b.max_hp * 0.9 * dt / seconds)
        if b.progress >= seconds:
            b.built, b.hp = True, max(b.hp, b.max_hp * 0.98)
            self._event("built", b)

    # ------------------------------------------------------------------ fighting
    def _fire(self, dt):
        for s in self.systems:
            things = self.things(s.index)
            armed = [t for t in things if t.alive and t.dps > 0 and getattr(t, "built", True)]
            for a in armed:
                t = None
                o = getattr(a, "order", None)
                if o and o["kind"] == "attack" and o["target"].alive and o["target"].system == a.system \
                        and getattr(o["target"], "lane", None) is None and _dist(a.pos, o["target"].pos) <= a.range:
                    t = o["target"]
                if t is None and a.target is not None and a.target.alive and a.target.system == a.system \
                        and getattr(a.target, "lane", None) is None and _dist(a.pos, a.target.pos) <= a.range:
                    t = a.target
                spec = UNITS.get(a.kind, {}) if isinstance(a, Unit) else {}
                if t is None:
                    foes = [x for x in things if x.alive and x.owner is not a.owner
                            and _dist(x.pos, a.pos) <= a.range]
                    raider = bool(spec.get("raid"))      # raiders go for what can't shoot back
                    t = min(foes, key=lambda x: ((x.dps > 0) if raider else (x.dps <= 0),
                                                 _dist(x.pos, a.pos))) if foes else None
                a.target = t
                if t is not None:
                    hit = a.dps * dt * (spec.get("raid", 1.0) if t.dps <= 0 else 1.0)
                    before = t.hp
                    t.hurt(hit, a)
                    if spec.get("drain"):
                        a.hp = min(a.max_hp, a.hp + (before - max(0.0, t.hp)) * spec["drain"])

    def _recharge(self, dt):
        """Shields come back once a thing has gone SHIELD_DELAY seconds without a hit."""
        things = list(self.units) + [s.lagrange.base for s in self.systems if s.lagrange.base is not None]
        things += [b for s in self.systems for p in s.planets for b in p.buildings]
        for t in things:
            if not (t.alive and t.max_shield and getattr(t, "built", True)):
                continue
            t.calm += dt
            if t.calm >= SHIELD_DELAY and t.shield < t.max_shield:
                if t.shield <= 0:
                    self._event("shield_up", t)
                t.shield = min(t.max_shield, t.shield + t.max_shield * SHIELD_REGEN * dt)

    def _separate(self, dt):
        """Ships pushed apart a little so a fleet doesn't sit in one spot."""
        for s in self.systems:
            us = [u for u in self.units if u.system == s.index and u.lane is None and u.alive]
            for i, a in enumerate(us):
                for b in us[i + 1:]:
                    d = _dist(a.pos, b.pos)
                    gap = (a.size + b.size) * 0.6
                    if d < gap:
                        if d < 1e-3:
                            dx, dz = _polar(1.0, (a.id * 97 + b.id * 31) % 360)
                        else:
                            dx, dz = (a.pos[0] - b.pos[0]) / d, (a.pos[1] - b.pos[1]) / d
                        push = (gap - d) * min(1.0, dt * 4.0) * 0.5
                        a.pos = (a.pos[0] + dx * push, a.pos[1] + dz * push)
                        b.pos = (b.pos[0] - dx * push, b.pos[1] - dz * push)

    def _destroyed(self, thing, by):
        if isinstance(thing, Unit):
            self.units = [u for u in self.units if u is not thing]
            thing.owner.lost += 1
        elif isinstance(thing, Base):
            thing.site.base = None
            thing.queue = []
        elif isinstance(thing, Building):
            thing.planet.buildings = [b for b in thing.planet.buildings if b is not thing]
        if by is not None and by.owner is not thing.owner:
            by.owner.killed += 1
        self._event("destroyed", thing, by)

    def _check_out(self):
        for f in self.factions:
            if not f.out and not f.bases(built=False) and (not f.units(kind="constructor")
                                                         or not f.can_pay(f.cost(*BASE["cost"]))):
                f.out = True
                for u in f.units():
                    u.alive = False
                self.units = [u for u in self.units if u.owner is not f]
                self._event("out", f)
        left = [f for f in self.factions if not f.out]
        me = self.player
        if len(left) <= 1 or (me is not None and me.out):
            self.over = True
            self.winner = left[0] if len(left) == 1 else None
            self._event("over", self.winner)

    def summary(self):
        """A line of numbers a faction: for tests and debugging."""
        return [{"name": f.name, "race": f.race, "alloy": int(f.alloy), "energy": int(f.energy),
                 "units": len(f.units()), "bases": len(f.bases()), "buildings": len(f.buildings()),
                 "out": f.out} for f in self.factions]


# --------------------------------------------------------------------------- a new game
def new_game(seed=0, races=("human", "horror"), player=0, difficulty="normal"):
    """A World: four systems and len(races) factions (2 to 4), faction `player` the human's (None: all AI);
    difficulty ("easy", "normal", "hard") sets the AIs' income and how soon they attack."""
    races = list(races)
    if not 2 <= len(races) <= 4:
        raise ValueError("two to four factions")
    for r in races:
        if r not in RACES:
            raise ValueError(f"unknown race {r!r}: use one of {RACE_NAMES}")
    w = World(seed, difficulty)
    rng = random.Random(seed * 7919 + 13)
    g = G.generate("cluster", seed=seed, count=SYSTEMS)
    turn = rng.uniform(0, 360)
    for i in range(SYSTEMS):
        src = g.systems[i]
        pos = _polar(40.0 + rng.uniform(-5, 5), turn + 90.0 * i + rng.uniform(-14, 14))
        w.systems.append(System(i, src["name"], src["star"], int(src["seed"]) % 100000, pos))
    w.lanes = [(0, 1), (1, 2), (2, 3), (0, 3)] + [[(0, 2)], [(1, 3)]][seed % 2]
    for s in w.systems:
        srng = random.Random(s.seed)
        a0 = srng.uniform(0, 360)
        for k, (r, size) in enumerate([(360.0, srng.uniform(55, 70)), (620.0, srng.uniform(65, 85))]):
            ang = a0 + 140.0 * k + srng.uniform(-20, 20)
            s.planets.append(Planet(s.index, k, f"{s.name} {G.NUMERALS[k]}", srng.choice(HABITABLE),
                                    srng.randrange(1 << 16), _polar(r, ang), size))
        outer = s.planets[1]
        lag_ang = math.degrees(math.atan2(outer.pos[1], outer.pos[0])) + 60.0
        s.lagrange = Lagrange(s.index, f"{s.name} L4", _polar(620.0, lag_ang))
        fa = lag_ang + 130.0 + srng.uniform(-25, 25)
        s.field = Field(s.index, f"{s.name} belt", srng.randrange(1 << 16), _polar(800.0, fa), 110.0)
    for a, b in w.lanes:
        for x, y in ((a, b), (b, a)):
            sx, sy = w.systems[x], w.systems[y]
            ang = math.degrees(math.atan2(sy.pos[1] - sx.pos[1], sy.pos[0] - sx.pos[0]))
            sx.gates[y] = Gate(x, y, f"Gate to {sy.name}", _polar(GATE_RADIUS, ang), sx.seed + y)
    homes = {2: [0, 2], 3: [0, 1, 2], 4: [0, 1, 2, 3]}[len(races)]
    for k, race in enumerate(races):
        f = Faction(w, k, race, player=(k == player), seed=seed * 31 + k)
        w.factions.append(f)
        s = w.systems[homes[k]]
        base = s.lagrange.base = Base(w, f, s.lagrange)
        for kind, n in (("miner", 2), ("constructor", 1), ("fighter", 2), ("gunship", 1)):
            for _ in range(n):
                x, z = _polar(base.size + 30.0 + rng.uniform(0, 30), rng.uniform(0, 360))
                u = w.spawn(kind, f, s.index, (base.pos[0] + x, base.pos[1] + z))
                if kind == "miner":
                    w.order([u], "mine", field=s.field)
    return w


# --------------------------------------------------------------------------- the AI
def _free(u):
    """A ship its faction commands itself: not one of a living carrier's or lodge's wing."""
    return u.parent is None or not u.parent.alive


class AI:
    """Runs a faction: think(dt) once a second. Its race's personality (RACES[race]["ai"]) sets how long it
    waits before attacking (grace), how strong its fleet must be first (need, scaled by the difficulty), how
    many constructors it keeps, the mix of ships it trains, whether it raids economies (miners and buildings
    first) and whether it guards (defense early). It keeps two miners per base, builds mine, power, the race's
    own building and defense on its planets, claims empty Lagrange points nearby, defends its systems and,
    once its fleet is strong enough (more so as the game goes on), attacks the nearest foe."""

    GRACE = 180.0                   # default seconds before it first attacks

    def __init__(self, world, faction):
        self.w, self.f = world, faction
        self.rng = random.Random(world.seed * 101 + faction.index)
        self.attacking = None           # the system it's attacking
        self.style = dict(RACES[faction.race].get("ai", {}))
        hard = DIFFICULTY[world.difficulty]["need"]
        self.grace = self.style.get("grace", self.GRACE) * hard
        self.need = self.style.get("need", 1.0) * hard

    def think(self, dt):
        f = self.f
        bases = f.bases()
        if not bases:
            self._rebuild()
            return
        self._economy(bases)
        self._builders(bases)
        self._research()
        self._designs()
        self._fleet(bases)

    def _plan(self):
        """What it researches, in order: the hulls its mix needs, then better parts."""
        mix = self.style.get("mix") or {}
        own = RACES[self.f.race]["unit"]
        out = []
        if any(k in mix for k in ("frigate", "cruiser", own)):
            out += ["frigate", "own"] if own in mix else ["frigate"]
        if "cruiser" in mix:
            out.append("cruiser")
        out += ["mk2", "regen_shield", "railgun", "ablative", "missiles", "mk3"]
        if "cruiser" in mix:
            out.append("lance")
        return out

    def _research(self):
        """Starts the next tech in its plan after the first minute; it saves up for that one rather than skipping
        ahead, and, once it has a few warships, trains no more until it can pay for it."""
        w, f = self.w, self.f
        self.saving = None
        if f.research is not None or w.time < 60.0:
            return
        for t in self._plan():
            if t in f.known:
                continue
            if t in f.techs():
                cost = f.cost(*TECHS[t]["cost"])
                if not w.research(f, t):
                    self.saving = cost              # the fleet waits while it saves up (see _fleet)
            return

    def _designs(self):
        """With a better tier of parts, it refits each warship kind it trains to the new tier (a design)."""
        w, f = self.w, self.f
        done = getattr(self, "_designed", set())
        self._designed = done
        if f.tier < 2:
            return
        for k in f.unit_kinds():
            if UNITS[k]["role"] != "warship" or (k, f.tier) in done:
                continue
            done.add((k, f.tier))
            w.add_design(f, f.stock(k, tier=f.tier), f"{UNITS[k]['label']} {SY.TIER_NAMES[f.tier]}")

    def _economy(self, bases):
        f = self.f
        for b in bases:
            fld = self.w.systems[b.system].field
            miners = [u for u in f.units(kind="miner") if u.order and u.order.get("field") is fld]
            queued = b.queue.count("miner")
            if fld.alloy > 0 and len(miners) + queued < 2:
                self.w.train(b, "miner")
            for u in f.units(kind="miner"):
                if u.idle():
                    best = min((x for x in bases if self.w.systems[x.system].field.alloy > 0),
                               key=lambda x: len(self.w.route(u.system, x.system)), default=None)
                    if best is not None:
                        self.w.order([u], "mine", field=self.w.systems[best.system].field)
        builders = f.units(kind="constructor")
        queued = sum(b.queue.count("constructor") for b in bases)
        want = 1 if f.alloy < 1500 else self.style.get("builders", 2)
        if len(builders) + queued < want:
            self.w.train(bases[0], "constructor")

    def _what(self, p):
        """What to build next on planet p (None: nothing worth it)."""
        f = self.f
        a, e = f.income()
        have = [b.kind for b in p.buildings]
        own = RACES[f.race].get("building")
        if p.owner is f:
            if self.style.get("guard") and "defense" not in have and have:
                return "defense"
            if own and own not in have and "mine" in have and "power" in have:
                return own
            if "defense" not in have and len(have) >= 2:
                return "defense"
        return "power" if e < a * 0.6 else "mine"

    def _builders(self, bases):
        w, f = self.w, self.f
        for u in f.units(kind="constructor"):
            if not u.idle():
                continue
            mine = {b.system for b in bases}
            spots = [p for s in w.systems if s.index in mine for p in s.planets
                     if p.owner in (None, f) and p.free() > 0]
            if spots:
                p = min(spots, key=lambda p: (len(w.route(u.system, p.system)), -p.free()))
                what = self._what(p)
                if what and f.can_pay(f.cost(*BUILDINGS[what]["cost"])):
                    w.order([u], "build", planet=p, building=what)
                continue
            free = [s for s in w.systems if s.lagrange.base is None
                    and not any(t.owner is not f for t in w.things(s.index) if t.alive)]
            if free and f.can_pay(f.cost(*BASE["cost"])):
                s = min(free, key=lambda s: len(w.route(u.system, s.index)))
                w.order([u], "build", site=s.lagrange)

    def _pick(self):
        """The next ship kind to train, drawn from the race's weighted mix; it saves up for it rather than
        settling for something cheaper. None until it can pay."""
        f = self.f
        if getattr(self, "_next", None) is None:
            mix = self.style.get("mix") or {"fighter": 1, "gunship": 2, "frigate": 2, "cruiser": 1}
            kinds = [k for k in mix if f.can_build(k)]
            self._next = self.rng.choices(kinds, [mix[k] for k in kinds])[0]
        best = f.best(self._next)               # its newest design of that kind, if it has one
        if not f.can_pay(f.cost(*f.spec(best)["cost"])):
            return None
        self._next = None
        return best

    def _fleet(self, bases):
        w, f = self.w, self.f
        ships = [u for u in f.units() if u.dps > 0]
        saving = getattr(self, "saving", None) and len(ships) >= 4
        for b in bases:
            if len(b.queue) < 2 and not saving:
                kind = self._pick()
                if kind:
                    w.train(b, kind)
        ships = [u for u in f.units() if u.dps > 0]
        idle = [u for u in ships if u.idle() or u.order.get("kind") == "move"]
        for s in w.systems:                      # defend: foes in a system of ours
            if s.owner is not f and not any(p.owner is f for p in s.planets):
                continue
            foes = [t for t in w.things(s.index) if t.alive and t.owner is not f and isinstance(t, Unit)
                    and t.dps > 0]
            if foes:
                here = [u for u in idle if u.system == s.index or self.attacking is None]
                if here:
                    w.order(here, "attack", target=foes[0])
                return
        power = f.strength()
        need = 12000.0 * self.need * (1.0 + w.time / 300.0)
        if w.time < self.grace or power < need:
            home = bases[0]
            for u in idle:
                if u.idle() and _free(u) and (u.system != home.system or _dist(u.pos, home.pos) > 300):
                    w.order([u], "move", system=home.system, pos=home.pos)
            return
        targets = [(s, t) for s in w.systems for t in w.things(s.index)
                   if t.alive and t.owner is not f and (not isinstance(t, Unit) or
                                                        (self.style.get("raid") and t.kind == "miner"))]
        if not targets:
            return
        raid = self.style.get("raid")

        def rank(st):
            s, t = st
            hops = len(w.route(bases[0].system, s.index))
            if raid:                                  # economy first: miners, then planet buildings
                return (hops, isinstance(t, Base), not (isinstance(t, Unit) or isinstance(t, Building)))
            return (hops, not isinstance(t, Base))
        s, t = min(targets, key=rank)
        self.attacking = s.index
        for u in ships:
            if (u.idle() or u.order.get("kind") == "move") and _free(u):
                w.order([u], "attack", target=t)

    def _rebuild(self):
        w, f = self.w, self.f
        for u in f.units(kind="constructor"):
            if u.idle():
                free = [s for s in w.systems if s.lagrange.base is None]
                if free:
                    s = min(free, key=lambda s: len(w.route(u.system, s.index)))
                    w.order([u], "build", site=s.lagrange)
