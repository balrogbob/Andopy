"""What happens round your ship in procibattle.universe: other ships made real, dogfights and fleets, docking, gates,
asteroids to mine, wrecks and signals to find, and an autopilot for all of it. Standard library only: a game gives it
the controls and draws what it says.

    from procibattle import skirmish, universe
    u = universe.Universe(seed=7)
    sc = skirmish.Scene(u)                       # docked, or wherever u says you are
    sc.leave()                                   # out of the hangar
    sc.step(1 / 60, thrust=(0, 0, 1), turn=(0, 0.2, 0), fire=True)    # steps the universe too
    sc.ship                                      # yours (a deepspace.Ship); sc.hull, sc.shield, sc.energy: 0 to 1
    for m in sc.movers.values(): sc.rel(m.ship.at), m.kind, m.ship.q       # the others, metres from you
    sc.shots, sc.pods, sc.rocks                  # the same way
    sc.target = m.id; sc.auto = ("dock", place)  # or ("go", place), ("land", place), ("follow", mover id), None
    for e in sc.take(): ...                      # events: ("boom", rel, size), ("docked", id), ("jump", system), ...

Places "rel" are true metres from your ship along the chart's axes: what a camera at (0, 0, 0) sees. Hooks a game sets:
sc.solid(place, p) says whether a station has hull at a point of its own axes; sc.ground(body, way) gives (height,
normal) of a planet's ground in a direction of the planet's own axes, and the height of its sea after those if there's
one that ships can go into (deepspace.WATER, SPLASH: how fast; events: ("splash", how hard, speed), ("surfaced",
speed)).
"""
import math
import random
from dataclasses import dataclass, field

from . import anchorage, arcology, automata
from . import citylife, cybercity
from . import bailing, berthing, clans
from . import boarding, colossus, crew, deepspace as ds, drones, fleets, founding, genome, genomeships
from . import hangaring, hideout, holdings, hollow, liftoff, perching, prometheus, prototypes, radar, rockwork
from . import seaholds, storming, workships
from .rockwork import Rock
from .universe import DRONES, FACTIONS, GOODS, SHIPS

add, sub, mul, dot, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.unit, ds.size
ZERO = (0.0, 0.0, 0.0)
# guns by the size of ship: damage, shots a second, how fast (m/s), how far (m), how big it's drawn
GUNS = {
    "S": (15.0, 5.0, 1900.0, 2600.0, 0.5), "M": (38.0, 3.0, 1700.0, 3400.0, 0.9),
    "L": (120.0, 1.2, 1600.0, 5200.0, 1.8), "XL": (260.0, 0.8, 1700.0, 8000.0, 2.8),
    "XXL": (420.0, 0.7, 1800.0, 10000.0, 3.6)
}
TURRET = {
    "S": (9.0, 4.0, 1700.0, 1800.0, 0.4), "M": (18.0, 3.0, 1600.0, 2400.0, 0.6), "L": (44.0, 1.5, 1500.0, 4500.0, 1.2),
    "XL": (90.0, 1.0, 1600.0, 7000.0, 1.8), "XXL": (130.0, 0.9, 1700.0, 9000.0, 2.4)
}
DRONE = (8.0, 4.0, 1900.0, 2200.0, 0.35)  # a drone's blaster
MISSILE = (420.0, 620.0, 9000.0)  # damage, speed, reach
WIDE = {"S": 0.24, "M": 0.20, "L": 0.15, "XL": 0.15, "XXL": 0.15}  # half as wide as this share of its length
SEEN, GONE = 60000.0, 95000.0  # agents are made real nearer than this, and let go beyond that
CELL = 9000.0  # asteroids: one cell of a belt
BELT = 130000.0  # how far a belt reaches
HOLD = 14000.0  # a foe nearer than this holds the stride drive down
# stations: how long, their hangar (wide, high, deep): the same as hifi.stations.KINDS
PORTS = {
    "outpost": (260.0, (84.0, 26.0, 70.0)), "refinery": (720.0, (110.0, 34.0, 90.0)),
    "port": (900.0, (190.0, 52.0, 120.0)), "yard": (1400.0, (170.0, 48.0, 110.0)),
    "citadel": (2200.0, (230.0, 64.0, 140.0)), "factory": (1000.0, (150.0, 44.0, 110.0)),
    "genome": (600.0, (120.0, 44.0, 110.0))
}
TURRETS = {"outpost": 6, "refinery": 8, "factory": 8, "port": 18, "yard": 20, "citadel": 56, "genome": 16,
           anchorage.KIND: 6}
GATE = 420.0  # half as wide as a gate's hole


def port_shape(kind):
    """{"mouth": how far ahead of its middle the hangar opens, "bay": (wide, high, deep), "pads": [(x, y, z, size)],
    "arms": how far out the airlocks are}, a station's own axes."""
    long, (w, h, d) = PORTS[kind]
    core = max(w * 0.42, long * 0.085)
    end = core * 0.55 + d + 14.0
    big = min(d * 0.68, w * 0.44)
    pads = [(s * w * 0.26, -h / 2 + 0.03, end - d * 0.42, big) for s in (-1, 1)]
    return {
        "mouth": end, "bay": (w, h, d), "pads": pads, "arms": max(long * 0.21, core * 1.9), "long": long, "core": core
    }


SHAPES = {k: port_shape(k) for k in PORTS}


def through(kind, spec):
    """How far in from a station's mouth the middle of a ship is once all of it's through the field that's there."""
    deep = PORTS[kind][1][2]
    return max(deep * 0.15, min(spec["long"] * 0.55 + 3.0, deep - spec["long"] * WIDE[spec["size"]] - 4.0))


@dataclass
class Shot:
    at: tuple  # from you
    vel: tuple
    left: float  # seconds
    hurt: float
    side: str  # whose: "you" or a people
    by: int = 0  # the mover it came from (0: you)
    big: float = 0.5
    aim: int = -1  # a missile's quarry (0: you)
    speed: float = 0.0
    paint: str = ""
    mine: bool = False  # it waits for somebody
    sham: bool = False  # it's a friend's (procibattle.convoy): only to be seen
    told: bool = False  # and whether yours have been shown to them
    key: int = 0


@dataclass
class Pod:
    """Something adrift: cargo, or somebody in a lifeboat."""
    id: int
    at: tuple  # on the chart
    vel: tuple
    good: str
    n: float
    left: float = 600.0


@dataclass
class Find:
    """Something to come upon: a wreck, a beacon, a signal."""
    key: str
    kind: str
    name: str
    at: tuple
    seed: int
    done: bool = False
    near: float = 900.0  # how close one has to come


@dataclass
class Mover:
    """A ship near you."""
    id: int
    ship: object
    pilot: object
    side: str  # its people, or "you"
    name: str
    agent: int = 0
    part: int = 0  # its place in its wing (0 leads)
    lead: int = 0  # the mover it keeps with
    craft: int = 0  # one of your own ships
    hull: float = 0.0
    shield: float = 0.0
    mode: str = "go"  # go, fight, follow, park, loop, flee
    goal: tuple = ()  # where it's going (the chart)
    quarry: int = -1  # who it fights: a mover's id, 0 for you, -1 nobody
    angry: bool = False  # with you
    wait: float = 0.0  # for its guns
    turrets: float = 0.0
    calm: float = 9.0  # seconds since it was hit
    jink: float = 0.0
    seed: int = 0
    slot: tuple = ZERO
    last: tuple = ZERO  # where it was from you
    think: float = 0.0
    into: str = ""  # the station it's going into
    late: float = 0.0  # seconds it's been at its mouth
    keep: float = 0.0  # simulated so many seconds late (for what's far off)
    missiles: int = 0
    talk: float = 0.0
    host: int = -1  # a drone's ship: 0 yours, or a mover's id; -1: it's no drone
    drone: str = ""  # a drone's job (procibattle.drones)
    hold: dict = field(default_factory=dict)  # what it carries
    task: object = None  # what it's at: a pod, a wreck, a missile, an order
    recalled: bool = False
    beam: tuple = None  # what it's cutting or mending (from you)
    hurts: float = 1.0  # times what its guns do, and how quickly its shields come back: one of yours, by her crew
    crewed: float = 1.0
    skill: float = 0.0  # her pilot's, 0 to 1: one of yours (0: she's on her autopilot)
    struck: int = -1  # who hit it last
    watch: float = 0.0  # till it shoots at missiles again
    sent: int = 0  # fighters a carrier has launched
    empty: float = 0.0  # nobody's in it, and won't be for so many seconds (procibattle.bailing)
    nerve: bool = False  # its people have thought about getting out
    whole: object = None  # the Craft it was, if it was yours
    fort: str = ""  # the station it is (procibattle.boarding)
    engine: float = 1.0  # what its engines can still take,
    out: float = 0.0  # and seconds till they run again
    style: str = ""  # how it's built, if not as its side builds
    drones: int = -1  # how many it can still send out (-1: it hasn't thought about it)
    rack: list = field(default_factory=list)  # what's in its clamps: (class, style, seed), or None for an empty one
    berth: int = -1  # the clamp it came out of
    law: bool = False  # it's the police
    ghost: float = 0.0  # it's only the image of one, for so many seconds (procibattle.prototypes)
    whose: int = -1  # the friend whose program flies it (procibattle.convoy), or -1: it's flown here
    friend: int = 0  # it's a friend's own ship: their seat, and 1
    kept: bool = False  # it goes where that friend goes
    mark: int = 0  # what we've been told of it, and where it is
    turned: tuple = (1.0, 0.0, 0.0, 0.0)
    off: tuple = ZERO
    reach: float = 0.0

    @property
    def kind(self):
        return self.ship.kind

    @property
    def guns(self):
        """How many fixed guns and turrets."""
        if self.fort:
            return 0, TURRETS[self.kind]
        return (DRONES[self.kind][2], 0) if self.kind in DRONES else SHIPS[self.kind][2:4]

    @property
    def armed(self):
        return sum(self.guns) > 0

    @property
    def spec(self):
        return self.ship.spec

    @property
    def long(self):
        return self.ship.spec["long"]


class Scene(berthing.Docks, drones.Drones, fleets.Fleets, bailing.Bails, boarding.Raids, founding.Sites,
            prototypes.Gifts, storming.Stormers, automata.Rampages, holdings.Outworks, colossus.Strides,
            genomeships.Suits, workships.Workings, radar.Radar, arcology.Batteries, hollow.Insides, prometheus.Pocketry,
            rockwork.Rocks, hideout.Bases, anchorage.Moorings, perching.Perches, liftoff.Rises, hangaring.Hangars,
            clans.Dens, seaholds.Seaholds):
    """See the module doc."""

    def __init__(self, u, seed=0):
        self.u, self.rng = u, random.Random(f"scene-{u.seed}-{seed}-{u.time}")
        self.movers, self.shots, self.pods, self.events = {}, [], [], []
        self.next, self.shown, self.credit = 1, 0, None
        if u.shared is not None:  # (friends are about: procibattle.convoy)
            u.shared.begin(self)
        self.solid, self.ground = None, None
        self.target, self.auto, self.docked, self.landed = None, None, u.you.place, ""
        self.asked = None  # the station that expects you
        self.shield, self.energy, self.calm, self.wait, self.lock = 1.0, 1.0, 9.0, 0.0, 0.0
        self.locked = None  # who your turrets keep to (turret_lock())
        self.turrets, self.heat, self.scanning, self.combat = 0.0, 0.0, 0.0, 0.0
        self.mined, self.gone, self.scold, self.beam, self.trouble = {}, set(), {}, None, 240.0
        self._start_rocks()
        self._start_dens()
        self._start_drones()
        self._start_fleet()
        self._start_bailing()
        self._start_raids()
        self._start_storm()
        self._start_rampage()
        self._start_gifts()
        self._pocket_start()
        self._start_outworks()
        self._start_batteries()
        self.enter(u.you.system)

    # ------------------------------------------------------------------ where
    def enter(self, system, at=None, ahead=None):
        """A system is entered (or a game starts in it)."""
        u = self.u
        self.space = u.systems[system].space()
        self.space.turn(u.time)
        self.towns = [p for p in u.spots(system) if p.kind == "town"]
        self._spin()
        self.in_bays()
        for m in list(self.movers.values()):
            if m.whose < 0:
                self._let_go(m)
        self.system = system
        self.movers, self.shots, self.pods, self.rocks, self.hulks, self.orders = {}, [], [], [], [], []
        self.moorings = []
        self._giants_start()
        self.floats, self.raid, self.storm, self.clamped, self.stormed = [], None, None, None, ""
        self.target, self.near, self.tow, self.setting, self.rising = None, [], None, None, None
        self._suits_start()
        u._lend()
        self.finds = finds(u, system)
        c = u.ship
        if u.you.place:
            p = u.places[u.you.place]
            at = self.out(p) if p.dock else p.at
            self.docked = p.id
        elif at is None:
            at = u.you.at or add(u.places[u.systems[system].places[0]].at, (0.0, 4000.0, 9000.0))
        self.ship = ds.Ship(c.kind, self.space, at=at, ahead=ahead, **c.spec())
        self.pilot = ds.Pilot(self.ship)
        self.hull = c.hull
        self._follow()

    def _spin(self):
        """Towns go round with their planets."""
        for p in self.towns:
            b = self.space.bodies[p.body + 1]
            p.at = b.above(b.outside(p.way), p.has.get("high", 0.0))

    def rest(self, seconds):
        """Time goes by while you're docked, landed or asleep."""
        while seconds > 0:
            dt = min(5.0, seconds)
            seconds -= dt
            self.u.step(dt)
            self.space.turn(dt)
            if self.ship.landed or self.docked:
                self.ship.carry(dt)
        self._spin()

    def set_down(self, body, way, high, tall):
        """Your ship stands on the ground of a body (its index in the system), in a direction of its own axes, the
        ground so high there: it's flown itself to where you called it."""
        s, b = self.ship, self.space.bodies[body + 1]
        s.at, s.vel, s.spin, s.stride = b.above(b.outside(way), high + tall), ZERO, ZERO, 0.0
        s.sense()
        s.q = ds.facing(ds.unit(ds.cross(s.n, (0.3, 1.0, 0.2))), s.n)
        s.landed, self.landed, self.docked, self.u.you.place, self.u.ship.place = True, b.name, "", "", ""
        self.u.you.at = s.at

    def new_ship(self):
        """You've taken another of your ships."""
        c = self.u.ship
        old = self.ship
        self.in_bays()
        self.ship = ds.Ship(c.kind, self.space, at=old.at, ahead=old.ahead, **c.spec())
        self.pilot = ds.Pilot(self.ship)
        self.hull, self.shield, self.tow, self.setting, self.rising = c.hull, 1.0, None, None, None
        self._follow()

    def rel(self, at):
        """Where a place of the chart is from you: true metres."""
        return self.space.look(self.ship.at, at)

    def turned(self, p):
        """How a station, a gate or a rock is turned (a quaternion)."""
        if isinstance(p, Rock):
            return self.rock_turned(p)
        if anchorage.is_one(p):
            return tuple(p.has["q"])
        if p.was == hollow.WELL:  # (it lies flat over the way in)
            return ds.facing((0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
        if p.kind == "gate":
            return ds.facing(unit((p.at[0], 0.0, p.at[2])))
        return ds.qabout((0.0, 1.0, 0.0), (p.seed * 0.61803 % 1.0) * 2 * math.pi)

    def spot(self, p, local):
        """The chart's place of a point in a station's own axes."""
        return self.space.move(p.at, ds.qturn(self.turned(p), local))

    def inside(self, p, at=None):
        """Where you (or a place) are in a station's own axes."""
        return ds.qback(self.turned(p), self.space.look(p.at, at or self.ship.at))

    def out(self, p, far=1100.0):
        """In front of a station's hangar."""
        return self.spot(p, (0.0, 0.0, self.shape_of(p)["mouth"] + far))

    def take(self):
        e, self.events, self.shown = self.events, [], 0
        return e

    def say(self, who, text):
        self.events.append(("say", who, text))

    # ------------------------------------------------------------------ coming and going
    def shape_of(self, p):
        """What docks there are: see SHAPES."""
        return anchorage.shape_of(p, self.ship.spec["size"]) if p.kind == anchorage.KIND else SHAPES[p.kind]

    def leave(self, led=False):
        """Out of the hangar, or off the ground of a town. led: the dock lifts her, and takes her out (see berthing)."""
        u = self.u
        p = u.places.get(u.you.place)
        u.undocked()
        self.docked, self.asked, self.auto = "", None, None
        if p is not None and p.dock and led:
            self.send_out(p)
        elif p is not None and p.dock:
            s = self.shape_of(p)
            q = self.turned(p)
            small = not self.alongside(p)
            at = self.spot(p, (0.0, 0.0, s["mouth"] - through(p.kind, self.ship.spec))) if small else self.spot(
                p, ds.add(self.quay(p), (0.0, 0.0, s["mouth"] * 0.6 + self.ship.spec["long"])))
            self.ship.at, self.ship.q = at, q
            self.ship.vel = ds.qturn(q, (0.0, 0.0, 24.0 if small else 45.0))
            self.ship.spin, self.ship.stride = ZERO, 0.0
        self.ship.sense()
        self._follow()
        self.events.append(("left", p.id if p else ""))

    def ask(self, p):
        """May you dock? Gives whether you may."""
        if self.u.hostile("you", p.owner):
            self.say(p.name, "You're not welcome here. Turn about.")
            return False
        far = size(self.rel(p.at))
        if far > 60000:
            self.say(p.name, "Call again when you're closer.")
            return False
        if p.kind == anchorage.KIND and anchorage.dock_for(p, self.ship.spec["size"]) is None:
            self.say(p.name, "Our arms won't hold a ship that size. That takes a capital dock.")
            return False
        self.asked = p.id
        self.say(
            p.name, "You're expected. Follow the lights in."
            if not self.alongside(p) else "Come alongside; we'll take your lines.")
        return True

    def _berths(self, p):
        """A dock has hold of you: it does the rest (but a suit, or a pod, is just let in)."""
        if p.kind == anchorage.KIND and self.suited and self.back_up(p):
            return
        self._arrive(p) if self.suited or self.podded else self.reel_in(p)

    def _arrive(self, p):
        self.docked, self.auto, self.asked = p.id, None, None
        self.recall_marines()
        self.ship.vel, self.ship.spin, self.ship.stride = ZERO, ZERO, 0.0
        self.u.ship.hull = self.hull
        self.shots = [s for s in self.shots if s.aim != 0]
        self.shield = 1.0
        self.in_bays()
        if self.u.shared is not None:
            self.u.shared.hand_all()
        for m in [m for m in self.movers.values() if m.craft]:
            self.movers.pop(m.id)
        self.orders, self.tubes = [], []
        self.u.docked(p.id)
        if self.u.ship.kind != self.ship.kind:  # (you came in a suit)
            self.new_ship()
        self.events.append(("docked", p.id))

    def _follow(self):
        """Your other ships, those that come along."""
        for m in [m for m in self.movers.values() if m.craft]:
            self.in_bays(m.id)
            self.movers.pop(m.id)
        if self.docked:
            return
        new = [self._join(c) for c in self.u.followers()]
        self._form_up()
        for m in new:
            m.ship.at = self.space.move(self.ship.at, ds.qturn(self.ship.q, m.slot))

    # ------------------------------------------------------------------ making them real
    def _mover(self, kind, side, at, ahead, name, changes=None, **more):
        i, self.next = self.next, self.next + 1
        s = ds.Ship(kind, self.space, at=at, ahead=ahead, **(changes or {}))
        m = Mover(i, s, ds.Pilot(s), side, name, seed=self.rng.randrange(1, 9999), **more)
        m.hull, m.shield = m.spec["hull"], m.spec["shield"]
        if "!" in kind:
            m.hurts = prototypes.hurts(kind)
        m.missiles = {"S": 1, "M": 4, "L": 10, "XL": 20, "XXL": 30}[m.spec["size"]]
        m.missiles *= 3 if ds.base(kind) == "bomber" else 1
        m.last = self.rel(at)
        self.movers[i] = m
        return m

    def _realise(self):
        u, r = self.u, self.rng
        live = {m.agent for m in self.movers.values() if m.agent}
        if u.shared is not None:
            live |= u.shared.elsewhere
        for far, a in u.about(self.ship.at, SEEN * 1.6):
            if a.id in live or sum(m.host < 0 for m in self.movers.values()) > 46:
                continue
            here = u.places[a.here]
            leader = ds.CLASSES[a.kind]
            if not a.to and (here.dock or here.kind == "town") and leader["size"] in "SM":
                continue  # (it's in the hangar)
            at = u.where(a)
            q = u.places[a.to] if a.to else here
            for p in (here, q):
                if p.kind == "town" and math.dist(at, p.at) < 9000:
                    at = add(p.at, unit(sub(at, self.space.near(at)[0].at)), 9000.0)
                elif p.dock and size(self.space.look(p.at, at)) < p_reach(p) * 1.5:
                    b = random.Random(a.id)
                    at = self.out(p) if leader["size"] in "SM" else self.spot(p, (b.choice(
                        (-1, 1)) * (p_reach(p) + 900 + leader["long"]), b.uniform(-300, 500), b.uniform(-1500, 1500)))
                elif math.dist(at, p.at) < 3000:
                    b = random.Random(a.id)
                    d = b.uniform(9000, 40000) if p.kind == "belt" else b.uniform(1500, 6000)
                    at = add(p.at, unit((b.uniform(-1, 1), b.uniform(-0.3, 0.3), b.uniform(-1, 1))), d)
            if size(self.rel(at)) > SEEN:
                continue
            ahead = unit(sub(q.at, at), self.ship.ahead)
            lead = None
            for i, k in enumerate(a.wing):
                gap = 60.0 + ds.CLASSES[k]["long"] * 0.8 + (leader["long"] * 0.6 if i else 0)
                slot = ((i % 2 * 2 - 1) * gap * ((i + 1) // 2), 0.2 * gap * (i % 3 - 1),
                        -gap * ((i + 1) // 2)) if i else ZERO
                w = at if lead is None else self.space.move(at, ds.qturn(lead.ship.q, slot))
                m = self._mover(k, "you" if a.own else a.faction, w, ahead, a.name if not i else f"{a.name}'s {k}",
                                agent=a.id, part=i, slot=slot, changes=self._worn(k, a))
                if k == workships.POCKET and not a.own:
                    self._rack_up(m, a)
                elif a.plan.get("has") and workships.salvages(k):
                    m.rack = [(a.plan["has"], self.style_of(m)[0], a.id)]
                m.hull *= max(0.1, a.hull)
                if lead is None:
                    lead = m
                else:
                    m.lead, m.mode = lead.id, "follow"
            self._errand(lead, a)
            u.live.add(a.id)
            if a.job == "raid" and r.random() < 0.5 or a.job in ("mark", "den"):
                self.events.append(("contact", lead.id))
        for m in list(self.movers.values()):
            if m.agent and m.agent not in u.agents:
                self.movers.pop(m.id)  # (gone, or recalled)
            elif m.host >= 0 or m.whose >= 0:
                pass
            elif not m.craft and size(self.rel(m.ship.at)) > GONE:
                self._let_go(m)
        self._hangars()
        self._their_wings()
        self._work_step()
        self._locals()

    @staticmethod
    def _worn(kind, a):
        """What's different about somebody's ship that's been rebuilt."""
        k = a.plan.get("worn")
        s = ds.spec_of(kind)
        return dict(hull=s["hull"] * k, shield=s["shield"] * k, fast=s["fast"] * k) if k else None

    def _let_go(self, m):
        a = self.u.agents.get(m.agent)
        if self.u.shared is not None and self.u.shared.hand(m):  # (a friend who's near flies it from now on)
            set.discard(self.u.live, m.agent)
            a = None
        if a is not None:
            rest = [o for o in self.movers.values() if o.agent == a.id and o.id != m.id]
            if not rest:
                self.u.live.discard(a.id)
                a.plan.pop("busy", None)
                if a.to:
                    self.u._send(a, a.goal or a.to)
        self.movers.pop(m.id, None)
        if self.target == m.id:
            self.target = None

    def _errand(self, m, a):
        """Where a wing's leader is going."""
        if a.to:
            p = self.u.places[a.to]
            m.mode, m.into = "go", p.id
            m.goal = self.out(p, 700.0) if p.dock else p.at
        else:
            m.mode, m.goal = "park", m.ship.at

    def _locals(self):
        """Small traffic round a station you're near: shuttles about its business, and a guard or two."""
        for p in self.near:
            if not p.dock:
                continue
            mine = [m for m in self.movers.values() if m.into == "+" + p.id]
            want = {"outpost": 2, "refinery": 3, "port": 7, "yard": 6, "citadel": 9, "factory": 5, "genome": 4,
                    anchorage.KIND: 3}[p.kind]
            if size(self.rel(p.at)) < 25000 and len(mine) < want and sum(m.host < 0 for m in
                                                                                     self.movers.values()) < 40:
                r = self.rng
                guard = len(mine) < 2
                kind = r.choice(["fighter", "interceptor"]) if guard else r.choice(
                    ["shuttle", "shuttle", "courier", "miner"])
                m = self._mover(kind, p.owner, self._round(p), None, "Watch" if guard else "Tender", into="+" + p.id,
                                mode="loop")
                m.goal = self._round(p)

    def _round(self, p):
        r, reach = self.rng, p_reach(p)
        if r.random() < 0.3:
            return self.out(p, r.uniform(80, 900))
        a = r.uniform(0, 2 * math.pi)
        d = reach * r.uniform(1.25, 2.6)
        high = r.uniform(0.3, 1.0) if p.kind == anchorage.KIND else r.uniform(-0.5, 0.6)
        return self.spot(p, (math.sin(a) * d, high * reach, math.cos(a) * d))

    # ------------------------------------------------------------------ time
    def step(self, dt, thrust=ZERO, turn=ZERO, boost=False, stride=False, fire=False, missile=False, beam=False,
             scan=False):
        """dt seconds (up to a tenth), the universe's too."""
        u, with_you = self.u, self.u.shared
        if with_you is not None:
            world = with_you.world(dt)
            u.step(world)
            with_you.sign(u.you.more)
        else:
            world = dt
            u.step(dt)
        if went := u.you.more.pop("leapt", None):  # (a station with a drive of its own)
            self._has_leapt(*went)
        self._hollow_scene()
        self.space.turn(world)
        self._spin()
        if with_you is not None:
            with_you.before(self, dt)
        self._slow = getattr(self, "_slow", 1.0) + dt
        if self.docked:
            self.calm += dt
            s = self.ship
            if u.places[self.docked].kind == "town":
                s.carry(world)
            if self.stormed:
                self._from_inside()
            return
        for s in [self.ship] + [m.ship for m in self.movers.values()]:  # everybody at once, before they look about
            s.carry(world)
        if self._slow >= 0.5:
            self._slow = 0.0
            self.near = sorted(u.spots(), key=lambda p: math.dist(p.at, self.ship.at))[:4]
            self._realise()
            self._belts()
            self._dens()
            self._look_out()
        hands = any(abs(v) > 0.2 for v in (*thrust, *turn))
        if self.tow is not None:
            thrust, turn, hands, self.auto = ZERO, ZERO, False, None
        down = self.setting is not None
        if down:
            held = any(abs(v) > 0.5 for v in (*thrust, *turn))
            thrust, turn, hands, stride = ZERO, ZERO, False, False
        if self.auto and hands and self.auto[0] != "match":
            self.auto = None
            self.events.append(("auto", ""))
        s = self.ship
        if self.held or self.stunned:
            stride = boost = False
        if self.podded:
            stride = False
        if self.suited:
            stride = False
            self.auto = self.auto if self.auto and self.auto[0] in ("dock", "match") else None
        want = dict(thrust=thrust, turn=turn, boost=boost, stride=stride)
        if self.auto:
            want = self._autopilot(dt) or want
        if self.suited or self.podded:
            want = dict(want, stride=False)
        foes = [m for m in self.movers.values() if self._foe(m) and size(self.rel(m.ship.at)) < HOLD and m.quarry == 0]
        self.combat = max(0.0, self.combat - dt) if not foes else 6.0
        was, rose = s.at, False
        strolls = self.stroll is not None and self.suited
        if self.tow is not None:
            self._tow_step(dt)
        elif down:
            self._setting_step(dt, held)
        elif self.perched is not None and self._perch_step(thrust):
            pass
        elif self.rising is not None and (rose := self._rise_step(dt, hands)):
            pass
        elif self.clamped is None and not strolls:
            self._levels(want, dt)
            s.step(dt, busy=bool(foes), carry=False, **(self._eased(want, dt) if self._way_on else want))
            if self.space.wall:
                self._walled()
        moved = self.space.look(was, s.at)
        self.moved = moved
        if self.clamped is None and not strolls and not self.docked and self.tow is None and not rose:
            self._bumps(dt)
        if self.docked:
            return
        self._mine_guns(dt, fire, missile, beam)
        self._demands(dt, fire or missile)
        self._scan(dt, scan)
        self._radar_step(dt)
        self._others(dt)
        if self.clamped is not None:
            self._cling()
        elif strolls:
            self._strolled(dt)
            moved = self.moved = self.space.look(was, s.at)
            self._bumps(dt)
            if self.docked:
                return
        self._points(dt)
        self._flak_step(dt)
        self._tubes(dt)
        self._gifts(dt)
        self._giants_step(dt, fire)
        self._suits_step()
        self._fly_shots(dt, moved)
        self._pods(dt)
        self._drifting(dt)
        self._raids(dt)
        self._sallies(dt)
        self._hacked()
        self._sites(dt)
        self._outworks_step(dt)
        self._batteries_step(dt)
        self._doors_step(dt)
        self._seas_step(dt)
        if self.docked:
            return
        self.calm += dt
        if self.calm > 5.0:
            self.shield = min(1.0, self.shield + dt / 14.0 * (1 + self.u.ship.skill("engineer")))
        if self.hull < 1.0 and u.ship.crew:
            self.hull = min(1.0, self.hull + dt * crew.MENDING * u.ship.skill("engineer"))
        self.energy = min(1.0, self.energy + dt * 0.24)
        if s.heat > 0.55 and s.body is not None:
            self.hurt_you(dt * s.spec["hull"] * 0.02 * s.heat, shield=False)
        u.you.at, u.ship.at, u.ship.hull = s.at, s.at, self.hull
        if with_you is not None:
            with_you.after(self)
        self._gates(moved)

    def _look_out(self):
        """Places passed close by, for jobs that ask it."""
        for p in self.near:
            if size(self.rel(p.at)) < 1.0e5 and ("pass", p.id) not in self.gone:
                self.gone.add(("pass", p.id))
                p.known = True
                self.u.note("pass", p.id)
        for f in self.finds:
            if not f.done and size(self.rel(f.at)) < f.near and size(self.ship.vel) < 400 and not self.ship.stride:
                self._found(f)
        self.trouble -= 0.5
        if self.trouble <= 0 and not self.suited and not self.truce:  # somebody's lying in wait
            self.trouble = self.rng.uniform(260, 700)
            if (self.u.shared is None or self.u.shared.leads()) and \
                    self.rng.random() < self.u.system.danger and not self.combat and self.ship.height > 3.0e5:
                self.ambush()

    def ambush(self, wing=None, far=9000.0, name="Reaver", side="reavers", says=None):
        """Reavers (or another people's ships) come out of nowhere."""
        r, big = self.rng, self.ship.spec["size"]
        if wing is None and side == "reavers" and self.u.has_clans:
            near = self.u.clans_near(self.system)
            if not near:
                return []
            c = self.u.clans[near[0]]
            wing, name = clans.wing_of(r, c["stage"]), c["name"]
            while len(wing) < {"S": 2, "M": 3}.get(big, 5):
                wing += clans.wing_of(r, 1)[:1]
        wing = wing or r.choice({
            "S": [["interceptor", "interceptor"], ["fighter", "interceptor"]],
            "M": [["fighter", "fighter", "interceptor"], ["corvette", "interceptor"]]
        }.get(big, [["gunship", "fighter", "fighter", "bomber"], ["frigate", "fighter"]]))
        way = unit((r.uniform(-1, 1), r.uniform(-0.3, 0.3), r.uniform(-1, 1)))
        out = []
        for i, k in enumerate(wing):
            at = self.space.move(self.ship.at, add(mul(way, far), (i * 90.0 + ds.CLASSES[k]["long"], i * 40.0, 0.0)))
            m = self._mover(k, side, at, mul(way, -1), name, mode="fight", quarry=0, angry=True)
            out.append(m)
        self.say(
            name, says or r.choice([
                "Cut your engines and open your hold.", "Nice ship. Ours now.", "Nobody's coming. Drop your cargo.",
                "There you are."
            ]))
        self.events.append(("contact", out[0].id))
        return out

    def _gates(self, moved):
        for p in self.near:
            if p.kind == "gate":
                q = self.inside(p)
                was = sub(q, ds.qback(self.turned(p), moved))
                if math.hypot(q[0], q[1]) < GATE and (was[2] * q[2] <= 0 or abs(q[2]) < 60) and size(moved) < 5000:
                    to = p.to
                    g = self.u.jump(to)
                    ahead = unit(mul(g.at, -1.0)) if g.was != hollow.WELL else (
                        0.0, -1.0 if self.u.systems[to].inside else 1.0, 0.0)
                    self.docked = ""
                    keep = self.shield, self.energy, self.ship.vel
                    self.enter(to, at=add(g.at, ahead, 1500.0), ahead=ahead)
                    self.shield, self.energy = keep[:2]
                    self.ship.vel = mul(ahead, min(250.0, size(keep[2])))
                    if self.auto and self.auto[:2] == ("go", p.id):  # (that was as far as it was told: not back again)
                        self.auto = None
                    self.events.append(("jump", to))
                    return

    # ------------------------------------------------------------------ hulls and hard places
    def _bumps(self, dt):
        s = self.ship
        r = s.spec["long"] * WIDE[s.spec["size"]]
        if isinstance(self.setting, hangaring.Stow):     # (a base has her)
            return
        let = self._by_hand(dt)
        if self.setting is not None or self.perched is not None and self._perch().get("hall"):
            return
        for p in self.near:
            if p.dock:
                q = self.inside(p)
                shape, beside = self.shape_of(p), self.alongside(p)
                w, h, d = shape["bay"] or (0.0, 0.0, 0.0)
                x, y, z = q
                bay = abs(x) < w / 2 and abs(y) < h / 2 and shape["mouth"] - d < z < shape["mouth"] + 4.0
                if self.asked == p.id:
                    slow = size(s.vel) < 38.0
                    if not beside:
                        if bay and slow and z < shape["mouth"] - through(p.kind, s.spec):
                            return self._berths(p)
                    elif slow and size(q) < p_reach(p) + s.spec["long"] * 0.8 + 700 and self.may_come_in(p, q):
                        return self._berths(p)
                if bay:
                    edge = h / 2 - max(2.0, s.foot if hasattr(s, "foot") else r * 0.8)
                    if y < -edge:
                        s.at = self.spot(p, (x, -edge, z))
                        s.vel = add(s.vel, (0.0, 1.0, 0.0), -min(0.0, s.vel[1]))
                    if z < shape["mouth"] - d + r:
                        self._knock(p.at, 6.0)
                elif self.solid is not None and size(q) < p_reach(p) * 1.4 and not self._meets(p) and \
                        self.solid(p, q):
                    n = unit(sub(self.rel(p.at), ZERO))
                    self._knock(p.at, size(s.vel), n)
        self._sea_bumps(let)
        if self.perched is not None and self.perched.sea:
            return
        on = self.perched
        for k in self.rocks:
            if k is let:
                continue
            v = self.rel(k.at)
            if k.size >= perching.BIG:
                if size(v) < k.size * 0.75 + r + 10.0 and k is not on and k is not self.hugs and self.setting is None:
                    self._on_rock(k, dt)
            elif size(v) < k.size * 0.42 + r and k is not self.hugs:
                self._knock(k.at, max(0.0, dot(s.vel, unit(v))), unit(v))
        for m in self.movers.values():
            v = self.rel(m.ship.at)
            if self._meets(m):
                continue
            if not m.fort and not m.ghost and size(v) < (m.long + s.spec["long"]) and self._in_hull(m, ZERO, r):
                fast = max(0.0, dot(sub(s.vel, m.ship.vel), unit(v)))
                if self._rams(m, fast):  # (straight through what's left of it)
                    s.vel = mul(s.vel, 0.94)
                    continue
                self._knock(m.ship.at, fast, unit(v))
        s.below, s.sea = None, None
        if s.body is not None and s.height < 150000 and self.ground is not None and not s.body.star:
            s.below, normal, *sea = self.ground(s.body, s.body.inside(s.n))
            floor = self._water(sea[0] if sea else None)
            if self.walked is not None and s.sea is not None and s.below < s.sea or self.dry:
                self._over = None                        # (somebody who swims, or is in a room down there)
                if s.height < s.below + 1.0:
                    s.at = s.body.above(s.n, s.below + 1.0)
                    s.vel = add(s.vel, s.n, max(0.0, -dot(s.vel, s.n)))
            elif s.height < s.below + 4000:
                self._towers()
                self._down(floor, normal)
            else:
                self._over = None
        elif s.body is not None and s.height < (s.body.small * 0.15 if s.body.star else 0.0):
            self.hurt_you(dt * s.spec["hull"] * 0.3, shield=False)
            if s.height < 0:
                s.at = s.body.above(s.n, 10.0)
                s.vel = mul(s.n, 100.0)

    _swims = None  # whether your ship was under water, when that was last asked

    def _water(self, sea):
        """The sea under your ship, or over it: she goes into it, and it hurts if that's fast. (A suit and a pod stay on
        top.) sea: its height, or None where there's none, or none to go into. Gives the height of what she'd
        stand on."""
        s, floor = self.ship, self.ship.below
        if sea is None or floor >= sea:
            self._swims = False
            return floor
        if self.dry:
            self._swims = None
            return floor
        if self.walked is None and self.suited or s.kind == "boarding pod":
            s.below = max(floor, sea)
            return s.below
        s.sea, under = sea, s.height < sea
        if not under and not self.suited:  # (what's under her is the water)
            s.below = max(floor, sea)
        was, self._swims = self._swims, under
        if was is None or was == under or s.landed:
            return floor
        fast = size(s.vel)
        if not under:
            self.events.append(("surfaced", fast))
            return floor
        s.stride = 0.0
        down = max(0.0, -dot(s.vel, s.n))
        blow = down + 0.5 * size(add(s.vel, s.n, down))
        self.events.append(("splash", blow, fast))
        much = ds.splash(blow)
        if much:
            self.hurt_you(much * (s.spec["hull"] + s.spec["shield"]))
        return floor

    _over = None  # the city you're flying in, and where in it you were

    def _towers(self):
        """In a city, buildings are hard: a ship that meets one is thrown back; an autopilot climbs."""
        s = self.ship
        p = next((p for p in self.near if cybercity.is_one(p) and self.space.bodies[p.body + 1] is s.body and
                  size(self.rel(p.at)) < 9000.0), None) if not (s.landed or self.docked) else None
        if p is None:
            self._over = None
            return
        w = self._over[0] if self._over and self._over[0].p is p else citylife.Here(p, s.body.true)
        now = w.inn(mul(tuple(map(float, s.body.inside(s.n))), s.body.true + s.height))
        was = self._over[1] if self._over and self._over[0] is w else None
        self._over = w, now
        if was is None or now[1] > cybercity.TALLEST or was == now or not w.c.free(was[0], was[2], 0.1, was[1]):
            return
        way, r = unit(sub(now, was)), s.spec["long"] * WIDE[s.spec["size"]]
        if w.c.hit(was, add(now, way, r)) is None:
            return
        self._over = w, was
        fast = size(s.vel)
        s.at = s.body.above(s.body.outside(unit(w.out(*was))), was[1] + w.high)
        s.stride = 0.0
        if self.auto:
            s.vel = mul(s.n, 45.0)
            return
        s.vel = mul(s.vel, -0.35)
        if fast > 25:
            self.hurt_you((fast - 20) * s.spec["mass"]**0.5 * 1.2)
        self.events.append(("bump", fast))

    def _down(self, high, normal):
        """Near the ground: landing, and towns."""
        s = self.ship
        tall = getattr(s, "tall", s.spec["long"] * 0.09 + 1.5)
        got = s.touch(high, s.body.outside(normal), tall)
        if got:
            s.stride = 0.0
        if got == "hit" and s.blow > 14:
            self.hurt_you((s.blow - 10)**2 * 0.4 * s.spec["mass"]**0.4)
            self.events.append(("bump", s.blow))
        elif got == "landed":
            self.auto = None
            p = next((p for p in self.near
                      if p.kind == "town" and size(self.rel(p.at)) < 900.0 and not self.u.hostile("you", p.owner)),
                     None)
            if p is not None:
                self.docked = p.id
                self.u.ship.hull = self.hull
                self.shield = 1.0
                self.u.docked(p.id)
                self.events.append(("docked", p.id))
            else:
                self.landed = s.body.name
                self.events.append(("landed", s.body.name))

    def _knock(self, at, blow, n=None):
        s = self.ship
        n = n or unit(self.rel(at))
        v = dot(s.vel, n)
        if v > 0:
            s.vel = add(s.vel, n, -1.5 * v)
        s.at = self.space.move(s.at, mul(n, -max(2.0, v * 0.03)))
        s.stride = 0.0
        if blow > 25 and not self._is(0, "prow"):
            self.hurt_you((blow - 20) * s.spec["mass"]**0.5 * 1.2)
            self.events.append(("bump", blow))

    # ------------------------------------------------------------------ who's whose foe
    def _foe(self, m):
        """Whether somebody would shoot at you."""
        if m.side == "you" or m.empty or m.side in self.truce:
            return False
        return m.angry or m.quarry == 0 or self.u.hostile("you", m.side) or m.law and self.u.wanted(m.side)

    def _foes(self, a, b):
        if a.side == b.side or a.empty or b.empty:
            return False
        if "you" in (a.side, b.side):
            o = b if a.side == "you" else a
            return self._foe(o)
        return self.u.hostile(a.side, b.side)

    def _in_hull(self, m, p, r=0.0, q=None):
        """Whether the way from p to q (from you; q None: just p) meets a ship's hull, as an egg round it."""
        if m.fort:
            return self._in_fort(m, q or p)
        c = self.rel(m.ship.at)
        a = colossus.lain(ds.qback(m.ship.q, sub(p, c)), m.kind)
        b = colossus.lain(ds.qback(m.ship.q, sub(q, c)), m.kind) if q else a
        return egg(a, b, m.long, WIDE[m.spec["size"]], r)

    # ------------------------------------------------------------------ your guns
    def _mine_guns(self, dt, fire, missile, beam):
        s, c = self.ship, self.u.ship
        n, k = c.guns[0], c.hurts
        if genomeships.beams(c.kind)[0]:  # (two beams of its own, and the guns of what it holds)
            self._suit_beams(dt, fire and not self.stunned)
            n, k = (c.held.guns[0], c.held.hurts) if c.held else (0, 1.0)
        self.wait -= dt
        self.lock = max(0.0, self.lock - dt)
        t = self.movers.get(self.target)
        self.beam = None
        if self.stunned:
            fire = missile = False
        if fire and n or missile:
            self.loud = 8.0
        if fire and n and self.wait <= 0 and self.energy > 0.03 and not s.stride:
            hurt, rate, speed, far, big = prometheus.guns_of(s.kind, GUNS[s.spec["size"]])
            self.wait = 1.0 / rate
            self.energy -= 0.035
            aim = s.ahead
            if self.manned:  # (the gun, not the bows, is where you're looking)
                aim, hurt = unit(self.gun), hurt * 1.6
            if t is not None:  # a little help: within five degrees of where it will be
                p = self.lead(t, speed)
                if dot(unit(p), aim) > math.cos(math.radians(5.0)) and size(p) < far * 1.2:
                    aim = unit(p)
            wide = s.spec["long"] * 0.22
            if self.seat == "starboard":
                self.wait, n = prometheus.FLAK[1], 0
                self._your_flak()
            for i in range(n):
                x = (i - (n - 1) / 2) * wide / max(1, n - 1) * 2 if n > 1 else 0.0
                at = ds.qturn(s.q, (x, -s.spec["long"] * 0.03, s.spec["long"] * 0.4))
                if self.manned:
                    at = add(mul(s.top, s.spec["long"] * 0.13), aim, s.spec["long"] * 0.1)
                way = unit(sub(mul(aim, max(600.0, size(self.rel(t.ship.at)) if t else 1500.0)), at)) if n > 1 else aim
                self.shots.append(
                    Shot(at, add(mul(way, speed), s.vel), far / speed, hurt * k, "you", 0,
                         big))
            self.events.append(("fire", ZERO, s.spec["size"], 0))
        if missile and c.missiles > 0 and self.lock <= 0 and t is not None and size(self.rel(t.ship.at)) < MISSILE[2]:
            self.lock = 0.7
            c.missiles -= 1
            self.shots.append(
                Shot(ds.qturn(s.q, (0.0, -s.spec["long"] * 0.12, 0.0)), add(s.vel, s.ahead, 120.0), 18.0,
                     MISSILE[0] * c.hurts * (2.2 if ds.base(c.kind) == "bomber" else 1.0), "you", 0, 1.0,
                     t.id, MISSILE[1]))
            self.events.append(("missile", ZERO, 0))
        if s.kind == "chimera":
            if (beam or fire and not self.fist(0)) and not self.docked:
                self._arm()
            self._shoulders(dt)
            return
        if beam and not s.stride:
            self._dig(dt)
        if c.guns[1] and self.demand is None:
            self.turrets -= dt
            if self.turrets <= 0:
                foes = [
                    m for m in self.movers.values()
                    if self._foe(m) and not self._spared(m) and not self.unseen(m.id) and
                    (m.angry or m.quarry == 0 or m.id == self.target or m.side == "reavers")
                ]
                if self.locked is not None:
                    only = [m for m in foes if m.id == self.locked]
                    if only and size(self.rel(only[0].ship.at)) < 12000:
                        foes = only
                    elif self.locked not in self.movers:
                        self.locked = None
                self.turrets = self._turret(s, c.guns[1], foes, "you", 0, ZERO, c.hurts)

    def lead(self, t, speed, at=ZERO, vel=None):
        """Where to aim (from you) to hit a mover with shots so fast, from a place (from you) that moves."""
        p = sub(self.rel(t.ship.at), at)
        v = sub(t.ship.vel, vel if vel is not None else self.ship.vel)
        k = size(p) / speed
        k = size(add(p, v, k)) / speed
        return add(p, v, k)

    def _turret(self, s, n, foes, side, by, at, k=1.0):
        """A ship's turrets: a few of them fire at whoever's nearest. Gives how long till the next."""
        hurt, rate, speed, far, big = prometheus.turrets_of(s.kind, TURRET[s.spec["size"]])
        near = []
        for m in foes:
            p = sub(self.rel(m.ship.at) if m is not self else ZERO, at)
            d = size(p)
            if d < far + s.spec["long"]:
                near.append((d, m, p))
        if not near:
            return 0.4
        near.sort(key=lambda e: e[0])
        shots = min(6, max(1, n // 3))
        for i in range(shots):
            d, m, p = near[i % min(len(near), 3)]
            v = self.ship.vel if m is self else m.ship.vel
            p = add(p, sub(v, s.vel), d / speed)
            r = self.rng
            miss = d * getattr(s, "stray", 0.012)
            p = add(p, (r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1)), miss)
            start = add(
                at,
                ds.qturn(s.q, (r.uniform(-0.1, 0.1) * s.spec["long"], r.choice(
                    (-1, 1)) * 0.08 * s.spec["long"], r.uniform(-0.35, 0.35) * s.spec["long"])))
            self.shots.append(
                Shot(start, add(mul(unit(sub(add(at, p), start)), speed), s.vel), far * 1.2 / speed,
                     hurt * k * n / shots / 2.0, side, by, big, paint=side))
        if d < 9000:
            self.events.append(("fire", at, s.spec["size"], by))
        return 1.0 / rate * self.rng.uniform(0.8, 1.2)

    # ------------------------------------------------------------------ the others
    def _others(self, dt):
        waits = self.u.you.more.get("walk") if self.suited else None
        for m in list(self.movers.values()):
            if m.id not in self.movers:
                continue
            if m.whose >= 0:
                self.u.shared.fly(m, dt)
                continue
            p = m.last = self.rel(m.ship.at)
            far = size(p)
            m.keep += dt
            if far > 30000 and m.keep < 0.12 or far > 12000 and m.keep < 0.05:
                continue
            d, m.keep = m.keep, 0.0
            m.calm += d
            m.talk -= d
            if m.out:
                self._dark(m, d)
            if m.calm > (6 if not m.fort else 15) and not m.empty and not m.out and m.shield < m.spec["shield"]:
                m.shield = min(m.spec["shield"], m.shield + d * m.spec["shield"] / 18 * m.crewed)
            if m.fort:
                self._fort(m, d, far)
                continue
            if m.crewed > 1 and m.hull < m.spec["hull"]:
                m.hull = min(m.spec["hull"], m.hull + d * crew.MENDING * (m.crewed - 1) * m.spec["hull"])
            m.think -= d
            if m.think <= 0:
                m.think = self.rng.uniform(0.5, 0.9)
                (self._drone_mind if m.host >= 0 else self._mind)(m, far)
                if m.id not in self.movers:
                    continue
            want = self._drone_fly(m, d) if m.host >= 0 and m.mode != "fight" else self._fly(m, d, p, far)
            if m.id not in self.movers:
                continue
            if m.craft and m.craft == waits:
                want = m.pilot.hold()  # (she waits for whoever's outside, quite still)
            elif m.mode not in ("fight", "land", "empty") and m.host < 0 and m.long < 200 and not self.docked and \
                    not self.suited:
                # (it keeps out of your way)
                v = sub(m.ship.vel, self.ship.vel)
                t = max(0.0, min(5.0, -dot(p, v) / max(1.0, dot(v, v))))
                by = add(p, v, t)
                if size(by) < 60.0 + m.long + self.ship.spec["long"] and size(p) < 2500:
                    off = unit(ds.qback(m.ship.q, by), (0.0, 1.0, 0.0))
                    want = dict(want, thrust=(off[0], off[1], 0.0), stride=False)
            if m.craft and m.craft == waits and m.ship.body is not None and m.ship.height < 4000.0:
                m.ship.vel = m.ship.spin = ZERO          # (and doesn't drift, where there's ground or sea)
                continue
            m.ship.step(d, carry=False, **want)
            if m.ship.body is not None and m.ship.height < 60:
                m.ship.at = m.ship.body.above(m.ship.n, 60.0)
            if m.mode == "fight":
                self._shoot(m, d, p)

    def _mind(self, m, far):
        """What it does next."""
        if m.empty:
            return None
        if m.craft:
            return self._wingman(m, far)
        u = self.u
        a = u.agents.get(m.agent)
        armed = m.armed and not (a is not None and a.job in ("trade", "mine", "salvage")) and m.name != "Tender"
        if m.mode == "fight":
            q = self.movers.get(m.quarry)
            if m.quarry != 0 and (q is None or size(self.space.look(m.ship.at, q.ship.at))
                                  > 30000) or m.quarry == 0 and (far > 32000 or self.docked):
                m.quarry, m.mode = -1, "follow" if m.lead or m.craft else "go" if m.goal else "loop"
                m.goal = m.goal or m.ship.at
        if m.mode != "fight" and armed:
            reach = 14000.0 if m.side != "you" else 9000.0
            best = None
            if m.side != "you" and self._foe(m) and far < reach and not self.suited and not self.unseen(0, far):
                best = far, 0
            for o in self.movers.values():
                if o is not m and self._foes(m, o):
                    d = size(self.space.look(m.ship.at, o.ship.at))
                    if d < reach and (best is None or d < best[0]) and not self.unseen(o.id, d):
                        best = d, o.id
            if best is not None:
                m.quarry, m.mode = best[1], "fight"
                if best[1] == 0 and m.side == "reavers" and m.talk <= 0:
                    m.talk = 60.0
                    self.say(m.name, self.rng.choice(["That one. Go.", "Easy money.", "Take the engines first."]))
        elif not armed and m.calm < 3 and m.mode != "flee":
            m.mode = "flee"
            if m.talk <= 0:
                m.talk = 40.0
                self.say(m.name,
                         self.rng.choice(["We're under fire! Anyone?", "We've nothing worth this!", "Mayday, mayday."]))
        elif m.mode == "flee" and m.calm > 25:
            m.mode = "go"
        if m.lead and (m.lead not in self.movers or self.movers[m.lead].empty):
            rest = [o for o in self.movers.values() if o.agent == m.agent]
            m.lead = 0
            if a is not None and rest:
                for o in rest[1:]:
                    o.lead = rest[0].id
                rest[0].lead = 0
                rest[0].slot = ZERO
                self._errand(rest[0], a)
        if a is not None and not m.lead:
            if a.to and m.into != a.to and m.mode in ("go", "park"):
                self._errand(m, a)
            elif not a.to and m.mode == "go":
                self._errand(m, a)

    def _fly(self, m, dt, p, far):
        s, u = m.ship, self.u
        pl = m.pilot
        if m.empty or m.out:
            return {}
        if m.mode == "fight":
            if m.quarry == 0:
                q, v, long = mul(p, -1.0), self.ship.vel, self.ship.spec["long"]
            else:
                o = self.movers.get(m.quarry)
                if o is None:
                    return pl.hold()
                q, v, long = self.space.look(s.at, o.ship.at), o.ship.vel, o.long
            d = size(q)
            big = s.spec["size"]
            speed = GUNS[big][2]
            aim = add(q, sub(v, s.vel), d / speed)
            m.jink -= dt
            if big in "SM":
                stand = 260.0 + long + s.spec["long"] * 3
                if m.jink > 0:  # it breaks off, and comes round again
                    away = add(ds.qturn(s.q, (0.3, 0.8, 1.0)), unit(q), -0.8)
                    return dict(thrust=(0.4 * math.sin(m.seed), 0.5, 1.0), turn=pl.aim(away), boost=big == "S" and
                                m.jink > 1.5)
                if d < stand and (m.skill or not m.craft):
                    m.jink = self.rng.uniform(1.8, 3.4)
                ahead = 1.0 if d > stand * 3 else 0.72
                sway = math.sin(u.time * 1.3 + m.seed) * (0.6 if d < 2500 else 0.15)
                return dict(thrust=(sway, 0.5 * math.cos(u.time * 0.9 + m.seed), ahead), turn=pl.aim(aim),
                            boost=d > 5000 and big == "S", stride=False)
            stand = TURRET[big][3] * 0.6 if not colossus.stands(m.kind) else long * 0.3 + s.spec["long"] * 0.5
            v = add(v, unit(q), max(-1.0, min(1.0, (d - stand) / 1500.0)) * s.spec["fast"])
            return pl.go(v, pl.aim(aim, (0.0, 1.0, 0.0)))
        if m.mode == "follow":
            o = self.movers.get(m.lead)
            lead = o.ship if o is not None else self.ship if m.craft else None
            if lead is None:
                return pl.hold()
            if self._held(m, o):
                return dict(pace=o.ship.vel)
            to = add(self.space.look(s.at, lead.at), ds.qturn(lead.q, m.slot))
            d = size(to)
            if d > 25000 or lead.stride and d < 25000:  # it keeps up, however fast that is
                s.at = self.space.move(s.at, mul(to, min(1.0, 3.0 * dt) if d < 25000 else 1.0))
                s.vel, s.q = lead.vel, lead.q
                return dict(pace=lead.vel)
            v = add(lead.vel, to, min(1.2, 260.0 / max(1.0, d)))
            return pl.go(v, pl.aim(lead.ahead if d < 900 else to, lead.top))
        if m.mode in ("hold", "land", "salvage"):
            return self._wing_fly(m, dt)
        if m.mode == "flee":
            p0 = next((p for p in self.near if p.dock), None)
            if p0 is not None:
                return dict(pl.fly_to(self.out(p0), 200.0), boost=True)
            return dict(thrust=(0.0, 0.2, 1.0), turn=pl.aim(p), boost=True)
        if m.mode == "loop":
            if size(self.space.look(s.at, m.goal)) < 260:
                place = u.places.get(m.into[1:])
                if place is not None:
                    m.goal = self._round(place)
            return pl.fly_to(m.goal, 100.0, fast=s.spec["fast"] * 0.35)
        if m.mode == "park":
            return pl.hold((0.0, 1.0, 0.0))
        want = pl.fly_to(m.goal, 60.0 if m.spec["size"] in "SM" else 500.0 + m.long)
        if pl.left < 260 + m.long * 1.5:  # it's there
            place = u.places.get(m.into)
            a = u.agents.get(m.agent)
            if place is not None and place.dock and not self.alongside(place, m.spec["size"]):
                shape = SHAPES[place.kind]
                if m.goal != (inner := self.spot(place, (0.0, 0.0, shape["mouth"] - 25.0))):
                    m.goal = inner
                    return want
                m.late += dt                             # (all of her goes in, or as much as does in a while)
                if self.inside(place, s.at)[2] > shape["mouth"] - through(place.kind, m.spec) and m.late < 25.0:
                    deep = self.spot(place, (0.0, 0.0, shape["mouth"] - shape["bay"][2] * 0.7))
                    return pl.fly_to(deep, 2.0, fast=30.0)
            if a is not None and a.to:
                a.plan["there"] = True
                a.t1 = min(a.t1, u.time)
            if m.craft and place is not None:
                self._berthed(m, place)
                return want
            if place is not None and (place.dock and not self.alongside(place, m.spec["size"]) or
                                      place.kind in ("town", "gate")):
                for o in [o for o in self.movers.values() if o.agent == m.agent]:
                    self.movers.pop(o.id)
                    if self.target == o.id:
                        self.target = None
                if a is not None:
                    u.live.discard(a.id)
            else:
                m.mode = "park"
        return want

    def _shoot(self, m, dt, p):
        """Its guns, while it fights."""
        m.wait -= dt
        m.turrets -= dt
        if self.demand is not None and m.quarry == 0:  # (they've asked for your ship, and wait to hear)
            return
        s, spec = m.ship, (0, 0, *m.guns)
        o = self if m.quarry == 0 else self.movers.get(m.quarry)
        if o is None:
            return
        q = sub(self.rel(o.ship.at) if o is not self else ZERO, p)
        d = size(q)
        r = self.rng
        hurt, rate, speed, far, big = prometheus.guns_of(m.kind, GUNS[s.spec["size"]]) if m.host < 0 else DRONE
        if spec[2] and m.wait <= 0 and d < far:
            aim = add(q, sub(o.ship.vel, s.vel), d / speed)
            if dot(unit(aim), s.ahead) > (0.985 if s.spec["size"] in "SM" else 0.95):
                m.wait = 1.0 / rate * r.uniform(1.0, 1.5)
                k = 0.8 if m.quarry == 0 else 1.0 if m.side == "you" else 0.7
                skill = 0.018 - 0.014 * m.skill if m.craft else 0.012 if m.side == "reavers" else 0.010
                w = unit(add(unit(aim), (r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)), skill))
                x = s.spec["long"] * 0.2 * (1 if r.random() < 0.5 else -1)
                self.shots.append(
                    Shot(add(p, ds.qturn(s.q, (x, 0.0, s.spec["long"] * 0.4))), add(mul(w, speed), s.vel), far / speed,
                         hurt * spec[2] * k * m.hurts, m.side, m.id, big, paint=m.side))
                self.events.append(("fire", p, s.spec["size"], m.id))
        base = ds.base(m.kind)
        if m.missiles > 0 and 1200 < d < 7000 and r.random() < dt * (0.03 if base != "bomber" else 0.12):
            m.missiles -= 1
            self.shots.append(
                Shot(add(p, s.ahead, 4.0), add(s.vel, s.ahead, 100.0), 16.0,
                     MISSILE[0] * (0.6 if m.quarry == 0 else 1.0) * (2.0 if base == "bomber" else 1.0), m.side, m.id,
                     1.0, m.quarry, MISSILE[1], m.side))
            self.events.append(("missile", p, m.id))
            if m.quarry == 0:
                self.events.append(("locked", m.id))
        if base in ("gunship", "bomber", "corvette") and m.missiles > 0 and d < 3000 and r.random() < dt * 0.03:
            m.missiles -= 1  # and something left behind for whoever follows
            self.shots.append(
                Shot(add(p, s.ahead, -m.long), mul(s.vel, 0.02), drones.MINE[2], drones.MINE[0], m.side, m.id, 1.0, -2,
                     paint=m.side, mine=True))
            self.events.append(("mine", p, m.id))
        if spec[3] and m.turrets <= 0:
            foes = [x for x in self.movers.values() if self._foes(m, x) and not (m.side == "you" and self._spared(x))
                    and not self.unseen(x.id)]
            if m.side != "you" and self._foe(m) and not self.suited and not self.unseen(0):
                foes.append(self)
            m.turrets = self._turret(s, spec[3], foes, m.side, m.id, p, 1.2 * m.hurts)

    # ------------------------------------------------------------------ shots
    def _fly_shots(self, dt, moved):
        keep = []
        for b in self.shots:
            b.left -= dt
            if b.aim >= 0:  # a missile comes round to it
                o = self.movers.get(b.aim) if b.aim else self
                if o is not None and (b.aim or not self.docked):
                    to = self.rel(o.ship.at) if b.aim else ZERO
                    v = o.ship.vel
                    d = sub(to, b.at)
                    want = add(mul(unit(add(d, sub(v, b.vel), 0.25 * size(d) / b.speed)), b.speed), v, 0.6)
                    b.vel = add(b.vel, sub(want, b.vel), min(1.0, dt * 2.6))
            a = b.at
            q = add(a, sub(mul(b.vel, dt), moved))
            # (you've moved on, and so has what's compared with you)
            b.at = q
            hit = self._near_mine(b) if b.mine else None
            if b.mine:
                if hit is None:
                    if b.left > 0:
                        keep.append(b)
                    continue
                b.big = 6.0
            elif b.side != "you" or b.by:
                if b.by and not self.docked:
                    s = self.ship
                    if (b.side != "you") and egg(
                            colossus.lain(ds.qback(s.q, a), s.kind), colossus.lain(ds.qback(s.q, q), s.kind),
                            s.spec["long"],
                                                 WIDE[s.spec["size"]], b.big):
                        hit = self
            if hit is None:
                for m in self.movers.values():
                    if m.id == b.by or m.side == b.side and not (m.friend and b.by == 0 and self.u.shared.duel):
                        continue
                    if math.dist(m.last, q) < m.long + 200 and self._in_hull(m, a, b.big, q):
                        hit = m
                        break
            if hit is None:
                for k in self.rocks:
                    if math.dist(self.rel(k.at), q) < k.size * 0.45:
                        hit = k
                        break
            if hit is None:
                if b.left > 0:
                    keep.append(b)
                continue
            self.events.append(("hit", q, b.big, isinstance(hit, Rock)))
            if isinstance(hit, Rock) and not b.sham:
                self._scar(hit, q, b.hurt)
            if b.sham:  # (whoever fired it says what it did)
                pass
            elif hit is self:
                self.hurt_you(b.hurt, by=b.by)
            elif isinstance(hit, Mover):
                self.hurt(hit, b.hurt, b.side, b.by)
        self.shots = keep[-700:]

    doomed = False  # (whether it's being asked if this is the end of you: Universe.ask)

    def _reprieved(self):
        """Not yet, after all: she holds together."""
        self.hull, self.shield = 0.5, 1.0

    away = False  # (whether you've left her in orbit, and are on the ground)

    def hurt_you(self, n, by=0, shield=True):
        """Your ship is hit."""
        if self.docked or n <= 0 or self.within:
            return
        s = self.ship.spec
        if shield and 0 in self.safe:
            return
        self.calm = 0.0 if shield else self.calm
        if shield:
            t = min(n, self.shield * s["shield"])
            self.shield -= t / s["shield"]
            n -= t
            self._leeched(by, t)
        if n > 0:
            self.hull -= n / s["hull"]
            self.events.append(("hull", n))
        else:
            self.events.append(("shield", n))
        m = self.movers.get(by)
        if m is not None:
            for o in self.movers.values():  # yours come to help
                if o.craft and o.mode == "follow":
                    o.think = 0.0
        if self.away:  # (with you on the ground, she keeps out of the worst of it)
            self.hull = max(self.hull, 0.12)
        if self.hull <= 0:
            self.hull = 0.0
            if self.doomed or self.bail(True, m.name if m else ""):
                return
            self.u.end(lambda: self._perish(m.name if m else ""), self._reprieved, self)

    def _perish(self, by):
        """Your ship's gone, and you with her, as far as anybody can tell: you wake in a harbour."""
        self.events.append(("died", by))
        self.events.append(("boom", ZERO, self.ship.spec["long"]))
        if self.u.shared is not None:
            self.u.shared.after(self)
        for o in self.out_drones(0):  # (they go with her)
            self.movers.pop(o.id)
        p = self.u.die()
        self.auto = None
        self.enter(p.system)
        self.hull, self.shield = self.u.ship.hull, 1.0

    def hurt(self, m, n, side="you", by=0):
        """A mover is hit, by a side (and the mover it came from)."""
        if m.whose >= 0:
            return self.u.shared.hit(m, n, side, by)
        if m.id in self.safe:
            return
        if m.ghost:
            return self._vanish(m)
        m.calm = 0.0
        t = min(n, max(0.0, m.shield))
        m.shield -= t
        self._leeched(by, t)
        yours = side == "you"
        if yours and by == 0 and m.side in self.truce:  # (so much for that)
            self.u.you.more.pop("truce")
        rest = self._engines(m, n - t) if n > t else 0.0
        floor = boarding.HELD if yours and (self._raided(m) or m.fort and self.low) or \
            self.clamped is not None and self.clamped[0] == m.id else 0.0
        m.hull = max(m.hull - rest, min(m.hull, floor * m.spec["hull"])) if floor else m.hull - rest
        if yours and not self._foe(m) and m.side != "you" and not m.empty:
            if self.scold.get(m.id, 0) < self.u.time:
                self.scold[m.id] = self.u.time + 8.0
                self.u.shot(m.side, m.kind, died=False)
                m.jink += 0.1
                n = self.scold[-m.id] = self.scold.get(-m.id, 0) + 1
                if n >= 2 or m.shield <= 0:  # that was no accident
                    for o in self.movers.values():
                        if o.side == m.side:
                            o.angry = True
                    self.say(m.name, "You'll answer for that.")
                    if m.fort:
                        self.u.liked(m.side, -0.35)
                else:
                    self.say(m.name, "Watch where you're shooting!")
        if yours and 0 < m.hull and self._nerve(m):
            return
        if m.empty or m.fort:
            pass
        elif m.mode != "fight" and m.host < 0 and m.hull > 0 and (by in self.movers or by == 0 and m.angry):
            m.struck = by
            if m.armed and (by != 0 or yours) and not m.craft:
                m.mode, m.quarry = "fight", by
        a = self.u.agents.get(m.agent)
        if a is not None:
            whole = sum(ds.CLASSES[k]["hull"] for k in a.wing)
            a.hull = max(0.02, sum(max(0.0, o.hull) for o in self.movers.values() if o.agent == a.id) / whole)
        c = self.u.craft(m.craft)
        if c is not None:
            c.hull = max(0.0, m.hull / m.spec["hull"])
        if m.hull <= 0:
            self._dies(m, side)

    def _dies(self, m, side):
        u, r = self.u, self.rng
        self.movers.pop(m.id, None)
        if self.target == m.id:
            self.target = None
        if m.fort:
            return self._ruined(m, side)
        if self._caught(m, side):
            return
        self._spills(m)
        if m.host >= 0:
            _, c = self._host(m)
            self.events.append(("pop", self.rel(m.ship.at), m.long))
            if c is not None:
                c.drones[m.kind] = max(0, c.drones.get(m.kind, 0) - 1)
                self.events.append(("drone", "lost", m.kind, m.drone))
            elif side == "you" and r.random() < 0.3:
                self.drop(m.ship.at, m.ship.vel, "parts", 1)
            return
        for o in [o for o in self.movers.values() if o.host == m.id]:
            o.mode = "drift"
        c = u.craft(m.craft)
        theirs = side == "you" and self.credit is not None  # (a friend's shot)
        self.events.append(("boom", self.rel(m.ship.at), m.long, *(["friend"] if theirs else [])))
        if c is None or not genome.is_ship(c.kind):
            self._wreck(m, c.style if c is not None else m.style or None)
        if m.empty:
            return
        a = u.agents.get(m.agent)
        if a is not None and len(a.wing) > 1:
            u._was_lost(a, m.kind)
        a = self._struck_off(m, side)
        if c is not None:
            n, home = u.cast_off(c, u.you.system)
            self.movers[m.id] = m  # (just while they're counted)
            self._pods_away(c, n, home)
            self.movers.pop(m.id)
            if n:
                self.events.append(("pods", c.name, n, home.name))
            u._gone(c)
        what = dict(a.cargo) if a is not None and not a.wing[1:] else {}
        for g, n in list(what.items())[:3] or [
            (r.choice(["parts", "metal", "arms", "circuits", "construction", "relics"]),
             r.randint(1, 3) * {"S": 1, "M": 3}.get(m.spec["size"], 9))
        ]:
            if what or r.random() < 0.6:
                n = min(n * 0.3 if what else n, 60.0)
                self.drop(m.ship.at, add(m.ship.vel, (r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1)), 12.0), g,
                          max(1, round(n)))

    def _struck_off(self, m, side):
        """A ship's no longer anybody's: what comes of it for whoever did it. Gives its Agent, if it had one."""
        u, last = self.u, False
        a = u.agents.get(m.agent)
        mark = a.name if a is not None and a.job == "mark" and m.kind == a.wing[0] else ""
        if side == "you" and self.credit is not None:  # (a friend's shot)
            u.shared.won(self.credit, m.side, m.kind, mark)
        elif side == "you":
            for j in u.shot(m.side, m.kind, a):
                self.events.append(("paid", j["title"], j["pay"]))
            if mark and u.shared is not None:
                u.shared.send(["mark", mark])
        if a is not None:
            if m.kind in a.wing:
                a.wing.remove(m.kind)
            if not a.wing:
                a.wing = [m.kind]
                last = True
                u.lost(a, side)
        if not last:
            self._reaver_gone(m, side, a)
        return a

    # ------------------------------------------------------------------ what's adrift
    def drop(self, at, vel, good, n):
        p = Pod(self.next, at, mul(vel, 0.25), good, n)
        self.pods.append(p)
        self.next += 1
        if self.u.shared is not None:
            self.u.shared.put("pod", p.id, p.at, p.vel, good, n)

    def _pods(self, dt):
        for p in list(self.pods):
            p.left -= dt
            v = self.rel(p.at)
            d = size(v)
            pull = add(self.ship.vel, unit(v), -min(140.0, d)) if d < 900 and not self.ship.stride else p.vel
            p.at = self.space.move(p.at, mul(pull, dt))
            if d < 30 + self.ship.spec["long"] * 0.6 and not self.ship.stride:
                got = self.u.gain(p.good, p.n)
                self.pods.remove(p)
                if got and self.u.shared is not None:
                    self.u.shared.put("took", p.id)
                self.events.append(("got", p.good, got) if got else ("full", p.good, p.n))
                if got:
                    self.u.note("salvage", p.good, got)
            elif p.left < 0 or d > 80000:
                self.pods.remove(p)

    def _belts(self):
        """The rocks near you."""
        new, worked = [], {tuple(r["key"]) for r in self._worked().values()}
        for p in self.near:
            if p.kind != "belt" or p.body >= 0:
                continue
            v = sub(self.ship.at, p.at)
            if size(v) > BELT * 1.3:
                continue
            i, j, k = (math.floor(c / CELL) for c in v)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        new += rocks(p, (i + dx, j + dy, k + dz), self.mined, worked)
        self.rocks = self._same_rocks(new)

    def _dig(self, dt):
        """The mining beam: at whatever rock is ahead, near enough."""
        s, best = self.ship, None
        for k in self.rocks:
            v = self.rel(k.at)
            along = dot(v, s.ahead)
            off = math.sqrt(max(0.0, dot(v, v) - along * along))
            d = along - k.size * 0.45
            if off < k.size * 0.5 + 6 and 0 < along and d < 1600 and (best is None or d < best[0]):
                best = d, k
        for h in self.hulks:
            v = self.rel(h.at)
            along = dot(v, s.ahead)
            off = math.sqrt(max(0.0, dot(v, v) - along * along))
            if off < h.long * 0.3 + 6 and 0 < along and along - h.long * 0.3 < 1600 and (
                    best is None or along < best[0]):
                best = along - h.long * 0.3, h
        skim = next((p for p in self.near if p.kind == "belt" and p.body >= 0 and size(self.rel(p.at)) < 4.0e5), None)
        rate = {"S": 0.10, "M": 0.35, "L": 1.2, "XL": 2.0, "XXL": 2.0
                }[s.spec["size"]] * workships.digs(self.u.ship.kind)
        rate *= 4.0 if self._is(0, "foundry") else 1.0
        if best is not None:
            k = best[1]
            self.beam = max(10.0, best[0])
            good = getattr(k, "good", "scrap")  # (a wreck's nothing but)
            got = self.u.gain(good, min(k.left, rate * dt))
            k.left -= got
            if good != "scrap":
                self.mined[k.key] = self.mined.get(k.key, 0.0) + got
                self._bored(k, got, dt)
        elif skim is not None:  # a giant's gas, scooped
            self.beam = 0.0
            r = self.rng.random()
            good = "gas" if r < skim.has.get("gas", 0) else "ice"
            got = self.u.gain(good, rate * dt)
        else:
            return
        self._dug = getattr(self, "_dug", 0.0) + got
        if self._dug >= 1.0:
            self.events.append(("mined", good, self._dug))
            self.u.note("mine", good, self._dug)
            self._dug = 0.0
        if not got:
            self.events.append(("full", "", 0))

    # ------------------------------------------------------------------ finding things
    def _scan(self, dt, on):
        """Held on: what's ahead is looked at closely."""
        if not on:
            self.scanning = 0.0
            return
        s, u = self.ship, self.u
        reach = 1 + 0.6 * u.ship.step("scanner")
        b = s.body
        if b is not None and not b.star and s.height < 3.0e6 * reach and dot(s.ahead, mul(s.n, -1)) > 0.4:
            i = next((i for i, x in enumerate(u.system.bodies) if x["name"] == b.name), -1)
            key = f"{u.you.system}:{i}"
            self.scanning += dt / 3.0
            if self.scanning >= 1.0:
                self.scanning = 0.0
                self.ping()
                if key not in u.you.found:
                    u.you.found.append(key)
                    u.you.money += 300
                    for p in u.spots():
                        if p.body == i:
                            p.known = True
                    self.events.append(("scanned", key, b.name))
                u.note("scan", key)
            return
        m = self.movers.get(self.target)
        if m is not None and size(self.rel(m.ship.at)) < 6000 * reach:
            self.scanning += dt / 2.0
            if self.scanning >= 1.0:
                self.scanning = 0.0
                self.ping()
                a = u.agents.get(m.agent)
                self.events.append(("looked", m.id, dict(a.cargo) if a else {}))
            return
        k = self.rock_ahead(3000.0 * reach)
        if k is not None:
            self.scanning += dt / 2.0
            if self.scanning >= 1.0:
                self.scanning = 0.0
                self.ping()
                self.events.append(("lodes", k, self.lodes_of(k)))
            return
        self.scanning += dt / 4.0  # or a wide sweep, for signals and ships far off
        if self.scanning >= 1.0:
            self.scanning = 0.0
            self.ping()
            got = [f for f in self.finds if not f.done and math.dist(f.at, s.at) < 2.5e7 * reach]
            for f in got:
                if f.key not in u.you.more.setdefault("signals", []):
                    u.you.more["signals"].append(f.key)
            self.events.append(("sweep", len(got)))

    def _found(self, f):
        u, r = self.u, random.Random(f.seed)
        f.done = True
        if f.kind == "genome":  # (it's there again next time, till somebody takes it)
            self.stray_near(f)
            u.note("find", f.kind)
            self.events.append(("found", f.key, f.name, "Its lights come on as you get close. It isn't alone."))
            return
        u.you.found.append(f.key)
        u.note("find", f.kind)
        text = ""
        if f.kind == "empty":
            self._derelict(f)
            text = "Nobody's aboard, and nobody has been for years. Go in close and she's yours."
        elif f.kind == "wreck":
            for _ in range(r.randint(2, 4)):
                self.drop(f.at, (r.uniform(-9, 9), r.uniform(-9, 9), r.uniform(-9, 9)),
                          r.choice(["parts", "circuits", "relics", "arms", "luxuries"]), r.randint(1, 5))
            text = "Its holds are open. There's something left."
        elif f.kind == "beacon":
            money = r.randrange(6, 30) * 100
            u.you.money += money
            text = f"Its log has buyers: {money:,} credits."
        elif f.kind == "lifeboat":
            u.liked(u.system.owner or "league", 0.05)
            u.you.money += 1500
            text = "Somebody's alive in it. Their people won't forget this."
        else:
            u.you.money += 800
            text = "Nobody living made this. The survey offices will argue for years."
            u.gain("relics", 1)
        self.events.append(("found", f.key, f.name, text))
        if f.kind in ("beacon", "stone") and r.random() < 0.4 and (told := u.genome_clue(r)):
            self.events.append(("clue", told))
        if f.kind != "stone" and r.random() < 0.35:
            self.ambush(far=7000.0)

    # ------------------------------------------------------------------ the autopilot
    def _autopilot(self, dt):
        """What it does with the controls, or None when it's done."""
        u, s, pl = self.u, self.ship, self.pilot
        what, to = self.auto[0], self.auto[1]
        if what == "hold":
            return pl.hold()
        if what == "pod":  # to her hull, gently
            m = self.movers.get(to)
            if m is None:
                self.auto = None
                return None
            slow = size(m.last) < m.long * (0.7 if not m.fort else 1.2) + 250.0
            return pl.fly_to(m.ship.at, 0.0, pace=m.ship.vel, fast=storming.GENTLE * 0.7 if slow else None)
        if what == "fight":  # (you're at the turret, and somebody has to fly)
            m = self.movers.get(self.target)
            if m is None:
                return pl.hold()
            return pl.fly_to(m.ship.at, 500.0 + m.long * 1.5 + s.spec["long"] * 3, pace=m.ship.vel)
        if what == "follow":
            m = self.movers.get(to)
            if m is None:
                self.auto = None
                return None
            return pl.fly_to(m.ship.at, m.long * 1.5 + s.spec["long"] * 2 + 60, pace=m.ship.vel)
        if what == "at":  # anywhere on the chart
            want = pl.fly_to(to, 600.0)
            if pl.left < 700:
                self.auto = None
                self.events.append(("there", ""))
            return want
        p = u.places[to]
        if p.system != u.you.system:  # by way of the gates
            way = u.route(u.you.system, p.system)
            if not way:
                self.auto = None
                return None
            return self._through(u.gate(u.you.system, way[1]))
        if p.kind == "gate":
            return self._through(p) if what == "go" and len(self.auto) > 2 else self._near(p, 4000.0)
        if p.kind == "belt" or p.kind == "town" and what != "land":
            return self._near(p, 20000.0 if p.kind == "belt" else 12000.0)
        if p.kind == "town":
            b, n, high = self.space.bodies[p.body + 1], *self.space.near(p.at)[1:]
            if s.body is not b or s.height > high + 1500 or size(self.rel(p.at)) > 4000:
                return pl.fly_to(add(p.at, n, 900.0), 200.0)
            way = self.auto[2] if len(self.auto) > 2 else b.inside(n)  # (a pad, in the planet's own axes: it turns)
            high = self.ground(b, way)[0] if self.ground else high
            return pl.set_down(b.above(b.outside(way), high), high,
                               getattr(s, "tall", s.spec["long"] * 0.09 + 1.5))
        if what != "dock" or not p.dock:
            return self._near(p, p_reach(p) + 2500.0)
        # a station: to in front of it, then in along the lights
        shape, small = self.shape_of(p), not self.alongside(p)
        q = self.inside(p)
        if self.asked != p.id and size(q) < 30000 and not self.ask(p):
            self.auto = None
            return None
        if p.kind == anchorage.KIND:
            return pl.fly_to(self.spot(p, self.way_in(p, q)), 60.0)
        if not small:
            return pl.fly_to(self.spot(p, (p_reach(p) + s.spec["long"] * 0.6 + 300, 0.0, shape["mouth"])), 200.0)
        w, h, d = shape["bay"]
        off = math.hypot(q[0], q[1])
        ahead = q[2] - shape["mouth"]
        lined = -d < ahead < 4000 and off < (h * 0.25 if ahead < 250 else 60 + ahead * 0.12)
        if not lined:
            goal = shape["mouth"] + 1500.0
            if q[2] < shape["mouth"] + 200 and off < p_reach(p) * 1.3:  # behind or beside it: round it, not through
                side = unit((q[0], q[1], 0.0), (1.0, 0.0, 0.0))
                return pl.fly_to(self.spot(p, add(mul(side,
                                                      p_reach(p) * 1.7), (0.0, 0.0, 1.0), goal)), 150.0, fast=160.0)
            return pl.fly_to(self.spot(p, (0.0, 0.0, goal)), 40.0)
        ahead = ds.qturn(self.turned(p), (0.0, 0.0, -1.0))
        speed = min(120.0, max(14.0, (q[2] - shape["mouth"]) * 0.12))
        v = add(mul(ahead, speed), ds.qturn(self.turned(p), (-q[0], -q[1], 0.0)), 0.5)
        return pl.go(v, pl.aim(ahead, (0.0, 1.0, 0.0)))

    def _near(self, p, far):
        want = self.pilot.fly_to(p.at, far)
        if self.pilot.left < far + 300 and size(self.ship.vel) < 60:
            self.auto = None
            self.events.append(("there", p.id))
        return want

    def _through(self, g):
        """Line up with a gate, and go through."""
        q, pl = self.inside(g), self.pilot
        side = 1.0 if q[2] >= 0 else -1.0
        off = math.hypot(q[0], q[1])
        if size(q) > 9000 or off > 150 + abs(q[2]) * 0.1:
            return pl.fly_to(self.spot(g, (0.0, 0.0, side * 4000.0)), 100.0)
        ahead = ds.qturn(self.turned(g), (0.0, 0.0, -side))
        v = add(mul(ahead, self.ship.spec["fast"] * 0.9), ds.qturn(self.turned(g), (-q[0], -q[1], 0.0)), 0.4)
        return pl.go(v, pl.aim(ahead))

    # ------------------------------------------------------------------ for whoever draws it
    def closest(self, foes=True):
        """The nearest ship (a foe, unless foes is False), to aim at: its id or None."""
        best = [(size(self.rel(m.ship.at)), m.id) for m in self.movers.values()
                if (self._foe(m) if foes else m.side != "you")]
        return min(best)[1] if best else None

    def turret_lock(self):
        """Your turrets keep to your target, while it's anywhere near; or, asked again, go for whoever's nearest. Whom
        they're set on now (an id), or None."""
        if not self.u.ship.guns[1]:
            return None
        self.locked = self.target if self.target is not None and self.locked != self.target else None
        return self.locked

    def ahead_of_you(self):
        """The ship nearest the middle of the view, or None."""
        best = None
        for m in self.movers.values():
            v = unit(self.rel(m.ship.at))
            d = dot(v, self.ship.ahead)
            if d > 0.9 and (best is None or d > best[0]):
                best = d, m.id
        return best[1] if best else None

    def signals(self):
        """The finds you've had a sign of, and haven't been to."""
        known = self.u.you.more.get("signals", [])
        return [f for f in self.finds if f.key in known and not f.done]


def egg(a, b, long, wide, r=0.0):
    """Whether the way from a to b, in a ship's own axes, meets the egg round its hull."""
    kx, kz = 1.0 / max(3.0, long * wide + r), 1.0 / (long * 0.52 + r)
    ax, ay, az = a[0] * kx, a[1] * kx * 1.4, a[2] * kz
    dx, dy, dz = b[0] * kx - ax, b[1] * kx * 1.4 - ay, b[2] * kz - az
    n = dx * dx + dy * dy + dz * dz
    t = max(0.0, min(1.0, -(ax * dx + ay * dy + az * dz) / n)) if n > 1e-12 else 0.0
    x, y, z = ax + dx * t, ay + dy * t, az + dz * t
    return x * x + y * y + z * z < 1.0


def p_reach(p):
    """How far a station reaches from its middle."""
    kind = p.kind if p.dock else p.was or p.kind
    if kind == arcology.KIND:
        return arcology.reach_of(p)
    if kind == anchorage.KIND:
        return anchorage.reach_of(p)
    return PORTS[kind][0] * 0.42 if kind in PORTS else holdings.OUTWORKS[kind][4] * 0.5


def rocks(p, cell, mined=None, keep=()):
    """The asteroids of one cell of a belt: the same ones each time. keep: those that are there though they're empty."""
    r = random.Random(f"{p.seed}-{cell}")
    mid = tuple((c + 0.5) * CELL for c in cell)
    d = size((mid[0], mid[1] * 4, mid[2]))
    if d > BELT:
        return []
    out = []
    for i in range(r.randrange(0, 4) if d > BELT * 0.7 else r.randrange(1, 6)):
        at = tuple(p.at[j] + (cell[j] + r.random()) * CELL for j in range(3))
        big = 26.0 * (1 / max(0.012, r.random()))**0.72
        x = r.random() * sum(p.has.values())
        for g, w in p.has.items():
            x -= w
            if x <= 0:
                break
        key = (p.id, *cell, i)
        left = big**1.6 / 14.0 - (mined or {}).get(key, 0.0)
        if left > 0.05 or key in keep:
            out.append(Rock(key, at, big, r.randrange(1 << 20), g, max(0.0, left)))
    return out


NAMES = {
    "wreck": ["a dead freighter", "a hulk with its lights on", "half a frigate", "a drifting tug"],
    "beacon": ["a survey beacon", "a lost probe", "a courier's drop"], "lifeboat": ["a lifeboat", "a cold sleep pod"],
    "empty": ["a ship with nobody in it", "a ship that doesn't answer"],
    "stone": ["a black slab", "a ring that turns by itself", "a cairn, in vacuum", "a door with nothing behind it"]
}


def finds(u, system):
    """What there is to come upon in a system: [Find], the same ones each time."""
    r = random.Random(f"finds-{u.seed}-{system}")
    s, out = u.systems[system], []
    if s.inside:
        return out
    for i in range(r.randrange(4, 8)):
        kind = r.choice(["wreck", "wreck", "beacon", "beacon", "lifeboat", "stone"])
        if r.random() < 0.6:
            b = r.choice(s.bodies)
            at = add(b["at"], unit((r.uniform(-1, 1), r.uniform(-0.6, 0.6), r.uniform(-1, 1))),
                     b["true"] / ds.SHRINK + r.uniform(1.2e6, 5e6))
        else:
            p = u.places[r.choice(s.places)]
            at = add(p.at, unit((r.uniform(-1, 1), r.uniform(-0.4, 0.4), r.uniform(-1, 1))), r.uniform(2e6, 9e6))
        key = f"find-{system}-{i}"
        out.append(Find(key, kind, r.choice(NAMES[kind]), at, r.randrange(1 << 20), key in u.you.found))
    if r.random() < 0.5:
        b = r.choice(s.bodies)
        at = add(b["at"], unit((r.uniform(-1, 1), r.uniform(-0.6, 0.6), r.uniform(-1, 1))),
                 b["true"] / ds.SHRINK + r.uniform(1.2e6, 5e6))
        key = f"find-{system}-empty"
        out.append(Find(key, "empty", r.choice(NAMES["empty"]), at, r.randrange(1 << 20), key in u.you.found))
    for k, where, _, at, i in u.strays():
        if where == system:
            big = k == arcology.KIND
            what = "Something very big, with its lights off" if big else "Something with its lights off"
            out.append(Find(f"genome-{i}", "genome", what, at, u.seed % 9973 + i,
                            near=4000.0 if big else 900.0))
    return out


__all__ = [
    "BELT", "FACTIONS", "GATE", "GOODS", "GUNS", "PORTS", "SHAPES", "Find", "Mover", "Pod", "Rock", "Scene", "Shot",
    "egg", "finds", "p_reach", "port_shape", "rocks"
]
