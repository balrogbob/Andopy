"""Galactic Dominion: the rules of a real-time strategy game on a galactic scale, with no graphics, so a
game draws it however it likes (Andopy's galactic_dominion.py draws a galaxy view and a system view).

    from procibattle import dominion
    w = dominion.new_game(seed=3, races=["human", "horror"])     # the player is faction 0
    me = w.factions[0]
    w.train(me.bases()[0], "frigate")             # a base's factory builds ships from its queue
    w.order(me.units(kind="frigate"), "move", system=2, pos=(100.0, -50.0))
    w.order([builder], "build", planet=w.systems[0].planets[1], building="mine")
    for _ in range(600):
        w.step(0.1)                               # ships fly, mine, build, fight; AIs think
    w.events                                      # [(kind, thing, ...)] since the last pop_events()

The map: four star systems joined by warp lanes. Every system has a star, one asteroid field (alloy, mined
by miners and carried home), two habitable planets with four building slots each (mines make alloy, power
plants energy, defence batteries shoot at foes in orbit) and one Lagrange point, where a faction's base
stands: its factories build every ship, it has guns of its own and a small income. A faction starts with a
base in one system; a constructor can build a base at an empty Lagrange point to claim another. Gates lead
along the lanes: a ship ordered to another system flies to the gate, crosses the lane and comes out of the
far system's gate. A faction with no base, and no constructor that can afford one, is out; the last one
left wins.

Races (RACES) change how a faction's ships and economy work: humans, furrians (fast), robots (tough, quick
factories) and horrors (cheap hulls that mend themselves). Factions the player doesn't control are run by
AI (see the AI class): it mines, builds on planets, expands, trains a fleet and attacks.

Coordinates: a system is a plane (x, z) about SYSTEM_RADIUS across, star at the middle; the galaxy has
its own plane (System.pos) the views can use. Everything is plain Python: deterministic for a seed.
"""

import math
import random

from . import fleet
from . import galaxy as G

RESOURCES = ("alloy", "energy")
SYSTEM_RADIUS = 1000.0
SYSTEMS = 4
SLOTS = 4                       # building slots on a planet
GATE_RADIUS = 940.0
LANE_TIME = 14.0                # seconds to cross an average lane
FIELD_ALLOY = 15000             # alloy in an asteroid field
MINE_RATE = 9.0                 # alloy a second a miner digs
START = {"alloy": 600, "energy": 300}
HABITABLE = ["terran", "ocean", "jungle", "desert", "arid", "tundra", "ice"]

RACES = {  # theme for procibattle.fleet.faction, a line about them, and their multipliers
    "human": dict(name="Humans", theme="human", about="Adaptable: no weakness and no edge. Balanced ships, "
                  "steady industry.", hp=1.0, damage=1.0, speed=1.0, cost=1.0, build=1.0, mining=1.0,
                  income=1.0, regen=0.0),
    "furrian": dict(name="Furrians", theme="furrian", about="Pack hunters: fast ships that strike hard, on "
                    "thinner hulls.", hp=0.85, damage=1.12, speed=1.3, cost=1.0, build=1.0, mining=1.0,
                    income=1.0, regen=0.0),
    "robot": dict(name="Robots", theme="robotic", about="Machine patience: tough hulls, quick factories and "
                  "rich mines, on slow engines.", hp=1.2, damage=1.0, speed=0.85, cost=1.0, build=0.8,
                  mining=1.2, income=1.0, regen=0.0),
    "horror": dict(name="Horrors", theme="horror", about="Living fleets: cheap hulls that grow back, from a "
                   "slower economy.", hp=1.0, damage=1.0, speed=1.0, cost=0.85, build=1.0, mining=1.0,
                   income=0.85, regen=0.012),
}
RACE_NAMES = list(RACES)

UNITS = {  # fleet class to draw, role, cost (alloy, energy), seconds to build, hull, damage/s, range, speed
    "miner": dict(ship="miner", role="miner", cost=(120, 0), time=18, hp=320, dps=0, range=0, speed=55,
                  size=14, cargo=60, label="Miner", about="Digs alloy in the asteroid field and carries it home"),
    "constructor": dict(ship="shuttle", role="builder", cost=(200, 60), time=24, hp=240, dps=0, range=0,
                        speed=70, size=11, label="Constructor",
                        about="Builds mines, power plants and defences on planets, and new bases"),
    "fighter": dict(ship="fighter", role="warship", cost=(70, 20), time=9, hp=90, dps=9, range=110, speed=150,
                    size=8, label="Fighter", about="Quick and cheap"),
    "gunship": dict(ship="gunship", role="warship", cost=(160, 50), time=16, hp=280, dps=18, range=160,
                    speed=110, size=11, label="Gunship", about="A fast escort with turrets"),
    "frigate": dict(ship="frigate", role="warship", cost=(330, 120), time=32, hp=950, dps=34, range=220,
                    speed=80, size=18, label="Frigate", about="The line of battle"),
    "cruiser": dict(ship="cruiser", role="warship", cost=(800, 320), time=65, hp=2700, dps=85, range=300,
                    speed=55, size=28, label="Cruiser", about="Slow, long-ranged and hard to kill"),
}
WARSHIPS = [k for k, u in UNITS.items() if u["role"] == "warship"]
BUILDINGS = {  # on a planet's slots: cost, seconds to build, hull, what it makes a second (or its guns)
    "mine": dict(cost=(150, 0), time=20, hp=500, alloy=2.4, energy=0.0, dps=0, range=0, orbital="factory",
                 label="Mine", about="Alloy from the planet's crust"),
    "power": dict(cost=(120, 0), time=18, hp=420, alloy=0.0, energy=2.2, dps=0, range=0, orbital="solar_farm",
                  label="Power plant", about="Energy for the bigger ships"),
    "defense": dict(cost=(220, 100), time=26, hp=1000, alloy=0.0, energy=0.0, dps=26, range=260,
                    orbital="defense", label="Defence battery", about="Fires on foes near the planet"),
}
BASE = dict(cost=(800, 300), time=55, hp=4500, dps=60, range=320, alloy=2.0, energy=1.4, orbital="shipyard",
            label="Base", queue=5)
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
    """Something with a hull: a Unit, a Base or a Building."""
    dps = 0.0
    range = 0.0
    target = None

    def hurt(self, amount, by=None):
        if not self.alive:
            return
        self.hp -= amount
        self.hit_by = by
        if self.hp <= 0:
            self.hp = 0.0
            self.alive = False
            self.world._destroyed(self, by)


class Unit(Thing):
    """A ship: kind (UNITS), owner (a Faction), system, pos, hp; order (a dict or None); lane (while
    crossing one: {"a", "b", "t", "time"}); target (what it's firing at, or None); cargo (miners)."""

    def __init__(self, world, uid, kind, owner, system, pos):
        spec, race = UNITS[kind], owner.traits
        self.world, self.id, self.kind, self.owner = world, uid, kind, owner
        self.system, self.pos = system, (float(pos[0]), float(pos[1]))
        self.max_hp = self.hp = spec["hp"] * race["hp"]
        self.dps, self.range = spec["dps"] * race["damage"], float(spec["range"])
        self.speed = spec["speed"] * race["speed"]
        self.size, self.role = spec["size"], spec["role"]
        self.heading = 0.0
        self.order, self.route, self.lane, self.target = None, [], None, None
        self.cargo, self.alive, self.hit_by = 0.0, True, None
        self.work = 0.0                       # seconds into the job (mining, building)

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
        self.dps, self.range = spec["dps"] * owner.traits["damage"], float(spec["range"])
        self.progress, self.built = 0.0, False
        self.alive, self.hit_by, self.size = True, None, 10.0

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

    def units(self, kind=None, system=None):
        return [u for u in self.world.units if u.owner is self and (kind is None or u.kind == kind)
                and (system is None or u.system == system)]

    def bases(self, built=True):
        return [s.lagrange.base for s in self.world.systems if s.lagrange.base is not None
                and s.lagrange.base.owner is self and (s.lagrange.base.built or not built)]

    def buildings(self, kind=None):
        return [b for s in self.world.systems for p in s.planets for b in p.buildings
                if b.owner is self and (kind is None or b.kind == kind)]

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
        m = self.traits["income"]
        a = sum(BASE["alloy"] for _ in self.bases()) + sum(BUILDINGS[b.kind]["alloy"] for b in self.buildings()
                                                           if b.built) * self.traits["mining"]
        e = sum(BASE["energy"] for _ in self.bases()) + sum(BUILDINGS[b.kind]["energy"] for b in self.buildings()
                                                            if b.built)
        return a * m, e * m

    def strength(self, system=None):
        return sum(u.dps * u.hp for u in self.world.units if u.owner is self and u.dps > 0
                   and (system is None or u.system == system and u.lane is None))


# --------------------------------------------------------------------------- the world
class World:
    """A game of Galactic Dominion (see the module doc)."""

    def __init__(self, seed=0):
        self.seed = seed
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
    def spawn(self, kind, owner, system, pos):
        u = Unit(self, self._next_id, kind, owner, system, pos)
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
            planet, what = kw["planet"], kw["building"]
            if what not in BUILDINGS:
                raise ValueError(f"unknown building {what!r}: use one of {sorted(BUILDINGS)}")
            if planet.owner not in (None, ok[0].owner) or planet.free() <= 0:
                return False
            for u in ok:
                u.order = {"kind": "build", "planet": planet, "building": what}
            return True
        raise ValueError(f"unknown order {kind!r}")

    def train(self, base, kind):
        """Queues a ship at a base (paid now); False if it can't be paid for or the queue is full."""
        if kind not in UNITS:
            raise ValueError(f"unknown ship {kind!r}: use one of {sorted(UNITS)}")
        f = base.owner
        if not base.alive or not base.built or len(base.queue) >= BASE["queue"]:
            return False
        if not f.pay(f.cost(*UNITS[kind]["cost"])):
            return False
        base.queue.append(kind)
        return True

    def cancel(self, base, k=-1):
        """Takes a ship out of a base's queue and gives its cost back."""
        if not base.queue:
            return False
        kind = base.queue.pop(k)
        a, e = base.owner.cost(*UNITS[kind]["cost"])
        base.owner.alloy += a
        base.owner.energy += e
        if k in (0, -len(base.queue) - 1):
            base.progress = 0.0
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
            f.energy += e * dt
        for s in self.systems:
            b = s.lagrange.base
            if b is not None and b.alive and b.built:
                self._produce(b, dt)
        for u in list(self.units):
            if u.alive:
                self._unit(u, dt)
        self._fire(dt)
        self._separate(dt)
        self._think += dt
        if self._think >= 1.0:
            for f in self.factions:
                if f.ai is not None and not f.out:
                    f.ai.think(self._think)
            self._think = 0.0
            self._check_out()

    def _produce(self, b, dt):
        if not b.queue:
            b.progress = 0.0
            return
        kind = b.queue[0]
        b.progress += dt
        if b.progress >= UNITS[kind]["time"] * b.owner.traits["build"]:
            b.queue.pop(0)
            b.progress = 0.0
            x, z = _polar(b.size + 20.0, self.rng.uniform(0, 360))
            u = self.spawn(kind, b.owner, b.system, (b.pos[0] + x, b.pos[1] + z))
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
                if t is None:
                    foes = [x for x in things if x.alive and x.owner is not a.owner
                            and _dist(x.pos, a.pos) <= a.range]
                    t = min(foes, key=lambda x: (x.dps <= 0, _dist(x.pos, a.pos))) if foes else None
                a.target = t
                if t is not None:
                    t.hurt(a.dps * dt, a)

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
def new_game(seed=0, races=("human", "horror"), player=0):
    """A World: four systems and len(races) factions (2 to 4), faction `player` the human's (None: all AI)."""
    races = list(races)
    if not 2 <= len(races) <= 4:
        raise ValueError("two to four factions")
    for r in races:
        if r not in RACES:
            raise ValueError(f"unknown race {r!r}: use one of {RACE_NAMES}")
    w = World(seed)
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
class AI:
    """Runs a faction: think(dt) once a second. It keeps two miners per base, a constructor building on its
    planets and claiming empty Lagrange points nearby, a fleet in training, sends ships to defend its systems
    and, once its fleet is strong enough (more so as the game goes on), attacks the nearest foe."""

    GRACE = 180.0                   # seconds before it first attacks

    def __init__(self, world, faction):
        self.w, self.f = world, faction
        self.rng = random.Random(world.seed * 101 + faction.index)
        self.attacking = None           # the system it's attacking

    def think(self, dt):
        f = self.f
        bases = f.bases()
        if not bases:
            self._rebuild()
            return
        self._economy(bases)
        self._builders(bases)
        self._fleet(bases)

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
        want = 1 if f.alloy < 1500 else 2
        if len(builders) + queued < want:
            self.w.train(bases[0], "constructor")

    def _builders(self, bases):
        w, f = self.w, self.f
        for u in f.units(kind="constructor"):
            if not u.idle():
                continue
            mine = {b.system for b in bases}
            a, e = f.income()
            spots = [p for s in w.systems if s.index in mine for p in s.planets
                     if p.owner in (None, f) and p.free() > 0]
            if spots:
                p = min(spots, key=lambda p: (len(w.route(u.system, p.system)), -p.free()))
                if p.owner is f and not any(b.kind == "defense" for b in p.buildings) and len(p.buildings) >= 2:
                    what = "defense"
                else:
                    what = "power" if e < a * 0.6 else "mine"
                if f.can_pay(f.cost(*BUILDINGS[what]["cost"])):
                    w.order([u], "build", planet=p, building=what)
                continue
            free = [s for s in w.systems if s.lagrange.base is None
                    and not any(t.owner is not f for t in w.things(s.index) if t.alive)]
            if free and f.can_pay(f.cost(*BASE["cost"])):
                s = min(free, key=lambda s: len(w.route(u.system, s.index)))
                w.order([u], "build", site=s.lagrange)

    def _fleet(self, bases):
        w, f = self.w, self.f
        for b in bases:
            if len(b.queue) < 2:
                if f.alloy > 1400 and f.energy > 500:
                    kind = "cruiser"
                elif f.alloy > 500 and f.energy > 180:
                    kind = "frigate"
                else:
                    kind = self.rng.choice(["fighter", "gunship", "gunship"])
                if f.alloy > 250 or kind == "fighter":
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
        need = 12000.0 * (1.0 + w.time / 300.0)
        if w.time < self.GRACE or power < need:
            home = bases[0]
            for u in idle:
                if u.idle() and (u.system != home.system or _dist(u.pos, home.pos) > 300):
                    w.order([u], "move", system=home.system, pos=home.pos)
            return
        targets = [(s, t) for s in w.systems for t in w.things(s.index)
                   if t.alive and t.owner is not f and not isinstance(t, Unit)]
        if not targets:
            return
        s, t = min(targets, key=lambda st: (len(w.route(bases[0].system, st[0].index)),
                                            not isinstance(st[1], Base)))
        self.attacking = s.index
        for u in ships:
            if u.idle() or u.order.get("kind") == "move":
                w.order([u], "attack", target=t)

    def _rebuild(self):
        w, f = self.w, self.f
        for u in f.units(kind="constructor"):
            if u.idle():
                free = [s for s in w.systems if s.lagrange.base is None]
                if free:
                    s = min(free, key=lambda s: len(w.route(u.system, s.index)))
                    w.order([u], "build", site=s.lagrange)
