"""Prototypes: ships there's only one of. Each people of procibattle.universe has built one of every class, several
times better than the class it began as, and each can do something no other of its class can. The Reavers have one ship
like that, and live in it: a hollowed asteroid that jumps.

    from procibattle import prototypes
    prototypes.PROTOTYPES["cruiser!league"]        # {"name": "Small Mercies", "gift": "hangar"}
    prototypes.GIFTS["hangar"]                     # its name, what it does, how long it lasts and what it waits
    u.exists("cruiser!league")                     # who has it: "you", a people, or "" while it isn't about
    c = u.grant("cruiser!league")                  # yours, where you are (for a game's own purposes)
    scene.use(); scene.gift_wait()                 # what a ship can do when it's asked to, and when it can again

A prototype is a kind of ship like any other, called "class!people", so it saves, flies, fights, is priced and is drawn
(hifi.strange) like the rest; deepspace.CLASSES and universe.SHIPS have a line for each, though they don't list them.
Hull, shields, firepower, hold and drone bays are three times those of its class, or what's in the middle of the next
size of ship up, whichever is less (and never less than its class has). It handles a little better too.

They're seen on trial, with an escort, and it's in the news. To have one: buy it from a people that honours you, when
their yards will part with it; take it (the small ones' pilots may bail out, the large have to be boarded); or come on
one adrift. What's lost, sold or taken to pieces is built again by its people in time, and there's never a second.
Taking one apart teaches a great deal, but not how to build another.

Gifts are in two sorts: those that always work, and those that wait to be used (their "lasts" and "wait" are seconds).
"""
import math
import random
from functools import lru_cache

from . import crew, genomeships, spacecar
from . import deepspace as ds
from .deepspace import add, dot, mul, size, sub, unit

ZERO = (0.0, 0.0, 0.0)
SIZES = ("S", "M", "L", "XL", "XXL")
# title, what it does, how long it lasts, how long till it can be used again (0, 0: it's always at work)
GIFTS = {
    "gunner": ("Manned turret", "Take the gun yourself and aim it anywhere, while the ship flies on or her pilot "
               "fights", 0, 0.5),
    "veil": ("Veil", "Nobody can see her or hold a lock, till she fires", 25, 60),
    "blink": ("Blink drive", "Four kilometres ahead, at once", 0, 8),
    "jump": ("Jump drive", "To another system, up to three away, without a gate", 0, 180),
    "lance": ("Lance", "One beam, straight ahead, through whatever's there", 0, 20),
    "decoy": ("Decoys", "Three images of her that foes go after", 20, 50),
    "mines": ("Minelayer", "Six mines behind her", 0, 15),
    "salvo": ("Missile storm", "Twelve missiles at whoever's near, and none of them from the racks", 0, 25),
    "bubble": ("Dome", "Nothing gets through to her, nor to friends within two kilometres", 10, 60),
    "pulse": ("Silencer", "Shields down and engines out, for every foe within seven kilometres", 0, 60),
    "mender": ("Mending field", "Her hull heals by itself, and so do friends' within six kilometres", 0, 0),
    "flak": ("Clear sky", "Missiles and mines near her don't last", 0, 0),
    "arc": ("Arc coils", "Lightning, at the three nearest foes", 0, 0),
    "leech": ("Shield leech", "Half of what she takes from their shields goes to hers", 0, 0),
    "well": ("Gravity well", "Foes within fifteen kilometres can't run: their drives won't start, and they're slowed",
             0, 0),
    "prow": ("Ram", "What she runs into comes off worse, and she's none the worse", 0, 0),
    "hangar": ("Hangar", "Small ships travel aboard, where no other of her class has room", 0, 0),
    "dock": ("Repair dock", "Two large ships and six medium aboard, or a hundred small, launched in waves of twenty; "
             "and anything larger is mended alongside", 0, 0),
    "lands": ("Landing gear", "She comes down on planets", 0, 0),
    "swarm": ("Drone hive", "Three times the drones, and she makes a new one every minute", 0, 0),
    "boarders": ("Assault pods", "Marines go over while the other's engines still run, and go in armoured", 0, 0),
    "eyes": ("Deep eyes", "She sees everything there is in a system as she comes into it", 0, 0),
    "foundry": ("Foundry", "Mines four times as fast, and makes supplies in flight out of energy and ores in her hold",
                0, 0),
    "quiet": ("Quiet running", "Foes don't notice her further off than two and a half kilometres, unless she fires",
              0, 0),
    "colony": ("Reaver colony", "A hollowed asteroid with a town in it: jumps without gates, carries a hundred small "
               "ships, and makes supplies in flight", 0, 180),
}
WITH = {"colony": ("jump", "hangar", "foundry"), "dock": ("hangar", )}  # what else comes with it
PEOPLE = ("league", "combine", "aumbrel", "grown", "cut", "engine")
_LIST = {
    "interceptor": "Short Notice:blink, Unpaid Debt:veil, Heron at Dusk:decoy, Nettle:arc, Splinter Oath:prow, "
                   "Interval Zero:pulse",
    "fighter": "Second Pair of Hands:gunner, Sharp Practice:salvo, Long Patience:bubble, Hornet Gall:swarm, "
               "Facet of Anger:lance, Constant Fire:leech",
    "bomber": "Heavy Weather:salvo, Final Notice:veil, Quiet Rain:mines, Burr:prow, Plumb Line:lance, "
              "Null Argument:pulse",
    "scout": "Far Lamp:eyes, No Fixed Address:jump, Breath on Glass:veil, Drifting Seed:mender, Clear Edge:blink, "
             "Survey of One:quiet",
    "shuttle": "Old Faithful:bubble, Side Door:quiet, Gentle Crossing:jump, Pod and Stem:swarm, Echo Chamber:decoy, "
               "Unit of Transfer:blink",
    "courier": "Straight Through:jump, Discreet Parcel:veil, Swift Letter:blink, Windblown:quiet, Mirror Post:decoy, "
               "Signal Carrier:eyes",
    "corvette": "Rope and Ladder:boarders, Fine Print:mines, Evening Tide:mender, Strangler Fig:well, Spark Gap:arc, "
                "Cold Restart:pulse",
    "gunship": "Broad Shoulders:gunner, Paid in Full:salvo, Still Water:bubble, Leech Vine:leech, Carving Knife:lance, "
               "Exclusion:flak",
    "freighter": "Armed Neutral:hangar, Rainy Day:foundry, Slow River:jump, Hollow Log:swarm, Still Life:veil, "
                 "Bulk Constant:prow",
    "miner": "Deep Shift:foundry, Rich Seam:eyes, Stone Garden:mender, Root and Branch:swarm, Fault Line:lance, "
             "Grinding Order:prow",
    "frigate": "Picket Fence:flak, Hostile Bid:boarders, Harbour of Grace:lands, Thornback:prow, Slow Thunder:arc, "
               "Closed Interval:well",
    "destroyer": "Boots on the Ground:lands, Market Crash:pulse, White Silence:veil, Briar Nest:hangar, "
                 "Long Division:lance, Sum of Fires:salvo",
    "hauler": "Whole Town:lands, Moving Market:foundry, Caravan of Light:jump, Great Gourd:swarm, "
              "Patient Cargo:bubble, Supply Line:mender",
    "cruiser": "Small Mercies:hangar, Controlling Interest:boarders, Walking Garden:lands, Bramble King:leech, "
               "Storm in Amber:arc, Boundary Condition:well",
    "carrier": "Field Hospital:dock, Assembly Line:foundry, Flock of Dawn:bubble, Mother Hive:swarm, "
               "Hall of Echoes:decoy, Distributed Answer:flak",
    "constructor": "Cornerstone:lands, Turnkey:jump, Patient Hand:mender, Living Scaffold:swarm, Lattice:bubble, "
                   "Second Instance:foundry",
    "supercarrier": "Open Harbour:dock, Free Port:foundry, Sky Full of Wings:jump, Canopy:mender, Prism Choir:pulse, "
                    "Full Mobilisation:swarm",
    "dreadnought": "Last Word:lance, Unfriendly Takeover:boarders, Descending Moon:lands, World Tree:mender, "
                   "Cathedral of Knives:arc, Proof by Force:salvo",
}
PROTOTYPES = {f"{k}!{f}": dict(zip(("name", "gift"), e.strip().split(":"))) for k, row_ in _LIST.items()
              for f, e in zip(PEOPLE, row_.split(","))}
COLONY = "supercarrier!reavers"
PROTOTYPES[COLONY] = dict(name="Old Hunger", gift="colony")
TIMES = 3.0  # as good as its class, unless the next size up is less
PRICE = 4.0  # what one costs, times its class
AGAIN = 3600.0  # seconds before one that's gone is built again
TRIAL = 1500.0  # and how long it's out on trial
EVERY = 900.0  # between one trial and the next, about
OUT = 2  # as many on trial at once
OFFER = 1800.0  # how long one's for sale
TRUST = {"S": 0.5, "M": 0.6, "L": 0.7, "XL": 0.8, "XXL": 0.85}  # what a people has to think of you to sell one
STAY = 700.0  # how long the Reavers' colony is in one place
FLEES = 0.4  # the hull left when a ship that can jump thinks of it,
SPOOL = 15.0  # and how long that takes, in seconds
UNITS = {"S": 1, "M": 8, "L": 26}  # room in a repair dock: six medium and two large are its hundred
MOST = {"M": 6, "L": 2}
WAVE, PAUSE = 20, 12.0  # ships to a wave, and seconds while the pads are cleared for the next
LANCE = {"S": 1500.0, "M": 9000.0, "L": 42000.0, "XL": 120000.0, "XXL": 260000.0}
FAR = {"S": 5000.0, "M": 7000.0, "L": 10000.0, "XL": 14000.0, "XXL": 18000.0}  # how far a lance reaches
ARC = {"S": (45.0, 1500.0), "M": (260.0, 2400.0), "L": (1100.0, 4500.0), "XL": (3200.0, 7000.0),
       "XXL": (6500.0, 9500.0)}
HEAD = {"S": 0.6, "M": 1.0, "L": 4.0, "XL": 9.0, "XXL": 16.0}  # what a storm's missiles and mines do, times a missile
RAM = {"S": 600.0, "M": 5000.0, "L": 40000.0, "XL": 150000.0, "XXL": 400000.0}  # and running into something, at 100 m/s


def is_one(kind):
    return isinstance(kind, str) and "!" in kind and not genomeships.is_one(kind)


def gift(kind):
    """What a kind of ship can do, "" if it's no prototype."""
    return PROTOTYPES[kind]["gift"] if kind in PROTOTYPES else "jump" if kind == spacecar.KIND else ""


def has(kind, what):
    """Whether it can do a certain thing."""
    g = gift(kind)
    return bool(g) and (g == what or what in WITH.get(g, ()))


def _next(size_):
    """The next size of ship up, or None."""
    i = SIZES.index(size_) + 1
    return SIZES[i] if i < len(SIZES) else None


def _better(have, others):
    """Three times as much, or the middle of the next size up if that's less; never less than it was."""
    best = have * TIMES
    if others:
        best = min(best, sorted(others)[len(others) // 2] if len(others) % 2 else sum(
            sorted(others)[len(others) // 2 - 1:len(others) // 2 + 1]) / 2)
    return max(have, best)


def _above(kind):
    up = _next(ds.CLASSES[ds.base(kind)]["size"])
    return [k for k in list(ds.CLASSES) if ds.CLASSES[k]["size"] == up]


@lru_cache(None)
def _spec(kind):
    if kind not in PROTOTYPES:
        raise KeyError(kind)
    s, up = ds.CLASSES[ds.base(kind)], _above(kind)
    out = dict(s, push=tuple(p * 1.2 for p in s["push"]), agile=s["agile"] * 1.25, turn=s["turn"] * 1.2,
               fast=round(s["fast"] * 1.15), stride=s["stride"] * 1.5, lands=s["lands"] or has(kind, "lands"))
    for k in ("hull", "shield"):
        out[k] = round(_better(s[k], [ds.CLASSES[o][k] for o in up]))
    if kind == COLONY:
        out.update(long=5200, mass=9e7, hull=2400000, shield=600000, push=(1.6, 1.0, 1.0), agile=0.008, turn=0.016,
                   fast=70)
    return out


def spec(kind):
    """How one flies: its line in deepspace.CLASSES."""
    if genomeships.is_one(kind):
        return genomeships.spec(kind)
    return dict(_spec(kind))


def row(kind):
    """Its line in universe.SHIPS: what it holds, costs, its guns and turrets."""
    from .universe import SHIPS
    if genomeships.is_one(kind):
        return genomeships.row(kind)
    if kind not in PROTOTYPES:
        raise KeyError(kind)
    hold, price, guns, turrets = SHIPS[ds.base(kind)]
    more = {"gunner": 2, "colony": 30}.get(gift(kind), 0)
    return round(_better(hold, [SHIPS[k][0] for k in _above(kind)])), price * PRICE, guns, turrets + more


def _power(kind):
    """What all her guns do in a second."""
    from .skirmish import GUNS, TURRET
    from .universe import SHIPS
    z = ds.CLASSES[kind]["size"]
    return SHIPS[kind][2] * GUNS[z][0] * GUNS[z][1] + SHIPS[kind][3] * TURRET[z][0] * TURRET[z][1] / 2


@lru_cache(None)
def hurts(kind):
    """How many times what its class's guns do one's guns do."""
    if genomeships.is_one(kind):
        return genomeships.HURTS
    if kind not in PROTOTYPES:
        return 1.0
    have = _power(ds.base(kind))
    return _better(have, [_power(k) for k in _above(kind)]) / have if have else 1.0


def bays(kind, usual):
    """How many drones, where its class has so many bays."""
    from .universe import BAYS
    if has(kind, "swarm"):
        return max(4, round(usual * TIMES))
    up = _next(ds.CLASSES[ds.base(kind)]["size"])
    return round(_better(usual, [BAYS[up]] if up else [])) if usual else 0


def room(kind, usual):
    """{size: how many} of the ships that may be aboard, and the room for them all (UNITS)."""
    if genomeships.is_one(kind):  # (some of them outside)
        usual = usual * 2 + genomeships.OUTSIDE
        return {"S": usual}, usual
    if gift(kind) in ("dock", "colony"):
        return dict(MOST, S=100) if gift(kind) == "dock" else {"S": 100}, 100
    if has(kind, "hangar"):
        usual = max(usual, {"M": 2, "L": 3, "XL": 4, "XXL": 20}.get(ds.CLASSES[ds.base(kind)]["size"], 0))
    elif is_one(kind):
        usual *= 2
    return {"S": usual}, usual


def berths(kind):
    """(crew, bunks for marines)."""
    n, bunks = crew.BERTHS.get(ds.base(kind), (1, 0))
    if kind == COLONY:
        return 800, 600
    if gift(kind) == "gunner":
        n = max(2, n)
    return (n, round(bunks * (2 if gift(kind) == "boarders" else 1.25))) if is_one(kind) else (n, bunks)


class Provers:
    """The part of a Universe that has to do with them."""

    def _rare(self):
        return self.you.more.setdefault("prototypes", {"on": True, "gone": {}, "next": self.time + 240.0, "live": []})

    def exists(self, kind):
        """Who has a prototype: "you", its people, or "" while it isn't about."""
        if any(c.kind == kind for c in self.you.ships):
            return "you"
        return next((a.faction for a in self.agents.values() if kind in a.wing), "")

    def missing(self, faction=None):
        """The prototypes that could be brought out now."""
        gone = self._rare()["gone"]
        live = set(self._live_ones())
        return [k for k in PROTOTYPES if k not in live and gone.get(k, 0.0) <= self.time
                and faction in (None, k.split("!")[1])]

    def _live_ones(self):
        out = [c.kind for c in self.you.ships if is_one(c.kind)]
        return out + [k for a in self.agents.values() for k in a.wing if is_one(k)]

    def grant(self, kind, place=None):
        """One is yours, at a place (where you are): the Craft."""
        from .universe import FACTIONS, Craft
        if kind not in PROTOTYPES:
            raise ValueError(f"unknown prototype {kind!r}: use one of prototypes.PROTOTYPES")
        i, self.next = self.next, self.next + 1
        p = self.places.get(place or self.you.place)
        c = Craft(i, kind, FACTIONS[kind.split("!")[1]]["style"], PROTOTYPES[kind]["name"],
                  p.system if p else self.you.system, p.id if p else "")
        self.you.ships.append(c)
        self.note("prototype", kind)
        return c

    # ------------------------------------------------------------------ for sale
    def prototype_for_sale(self, p):
        """(kind, price) of the one a people would part with at a place now, or None."""
        from .universe import PEOPLES, SHIPS
        if p.owner not in PEOPLES or p.kind not in ("yard", "citadel") or not self._rare()["on"]:
            return None
        mine = [q.id for q in self.places.values() if q.owner == p.owner and q.kind in ("yard", "citadel")]
        r = random.Random(f"prototype-{self.seed}-{p.owner}-{int(self.time // OFFER)}")
        if r.choice(mine) != p.id:
            return None
        some = [k for k in PROTOTYPES if k.endswith("!" + p.owner)]
        kind = r.choice(some)
        if self.regard(p.owner) < TRUST[ds.CLASSES[kind]["size"]] or kind not in self.missing(p.owner):
            return None
        return kind, SHIPS[kind][1]

    # ------------------------------------------------------------------ on trial
    def _prove(self, dt):
        """Every few seconds: who has one out, what's been lost, and where the Reavers' colony is."""
        if not self.leads:  # (a friend's program sees to the rest)
            return self._ship_works(dt)
        rare = self._rare()
        live = sorted(self._live_ones())
        for k in set(rare["live"]) - set(live):
            rare["gone"][k] = self.time + AGAIN * (3 if k == COLONY else 1)
        rare["live"] = live
        self._ship_works(dt)
        if not (rare["on"] and self.grows):
            return
        if COLONY not in live and rare["gone"].get(COLONY, 0.0) <= self.time:
            self._found_colony()
        if self.time < rare["next"]:
            return
        rare["next"] = self.time + self.rng.uniform(0.6, 1.4) * EVERY
        if sum(a.job == "trial" for a in self.agents.values()) < OUT:
            self.try_out()

    def try_out(self, kind=None):
        """A people takes one out to see what it does: the Agent, or None."""
        from .universe import FACTIONS, PEOPLES
        r = self.rng
        some = [kind] if kind else [k for k in self.missing() if k.split("!")[1] in PEOPLES]
        r.shuffle(some)
        for k in some:
            f = k.split("!")[1]
            homes = [p for p in self.places.values() if p.owner == f and p.kind in ("yard", "citadel", "port")]
            if not homes:
                continue
            p = r.choice(homes)
            guard = {"S": ["fighter"] * 2, "M": ["fighter"] * 3, "L": ["corvette", "fighter", "fighter"],
                     "XL": ["frigate", "corvette", "fighter"], "XXL": ["destroyer", "frigate"]}[ds.CLASSES[k]["size"]]
            a = self._new("trial", f, [k, *guard], p.id, name=PROTOTYPES[k]["name"],
                          plan={"home": p.system, "ends": self.time + TRIAL})
            self.say(f"{FACTIONS[f]['name']} is trying out something new in {self.systems[p.system].name}: the "
                     f"{a.name}, a {ds.base(k)} nobody else has the like of.")
            return a
        return None

    def _job_trial(self, a):
        if self.time > a.plan.get("ends", 0.0) and a.id not in self.live:
            self.agents.pop(a.id, None)  # (back in her shed)
            for k in a.wing:
                if is_one(k):
                    rare = self._rare()
                    rare["gone"][k], rare["live"] = self.time + AGAIN / 4, [o for o in rare["live"] if o != k]
            return
        self._send(a, self.rng.choice(self.spots(a.plan.get("home", a.system))).id)
        self._wait(a, 90.0)
        a.hull = min(1.0, a.hull + 0.1)

    # ------------------------------------------------------------------ the Reavers' own
    def colony(self):
        """The Agent that is the Reavers' colony, or None."""
        return next((a for a in self.agents.values() if COLONY in a.wing), None)

    def _found_colony(self):
        free = [s for s in self.systems if not s.owner and not s.inside] or [
            s for s in self.systems if s.id not in self.capital.values() and s.id != self.you.system and not s.inside]
        if not free:
            return None
        s = self.rng.choice(free)
        a = self._new("roam", "reavers", [COLONY, "frigate", "corvette", "gunship", "fighter", "fighter"],
                      self.rng.choice(self._lurks(s.id)).id, name=PROTOTYPES[COLONY]["name"])
        a.plan["till"] = self.time + STAY
        return a

    def _job_roam(self, a):
        """It sits where it is, and then it's somewhere else."""
        if self.time >= a.plan.get("till", 0.0) and a.id not in self.live:
            ways = self.systems[a.system].gates
            if ways:
                self.move_on(a, self.rng.choice(ways))
        a.hull = min(1.0, a.hull + 0.03)
        self._wait(a, 60.0)

    def move_on(self, a, to):
        """An agent jumps to another system, without a gate."""
        a.system, a.to, a.goal = to, "", ""
        a.here = self.rng.choice(self._lurks(to)).id
        a.plan["till"] = self.time + STAY
        self.live.discard(a.id)
        if to == self.you.system or any(p.owner == "you" and p.system == to for p in self.places.values()):
            self.say(f"Something the size of a mountain has jumped into {self.systems[to].name}."
                     if COLONY in a.wing else f"The {a.name} has jumped into {self.systems[to].name}.")

    def reaving(self, s):
        """How many more Reavers there are about in a system, for where their colony is: more near it, and few when
        they've lost it."""
        rare = self.you.more.get("prototypes") if hasattr(self, "you") else None
        a = self.colony()
        if a is not None:
            return 1.8 if a.system == s.id else 1.3 if a.system in s.gates else 0.9
        return 0.4 if rare and COLONY in rare["gone"] else 1.0

    # ------------------------------------------------------------------ what they do aboard yours
    def _ship_works(self, dt):
        """Hives make drones, and foundries supplies."""
        from .universe import WORKS
        minute = int(self.time // 60) - int((self.time - dt) // 60)
        for c in self.you.ships:
            if not is_one(c.kind):
                continue
            if minute and has(c.kind, "swarm"):
                n = sum(c.drones.values())
                if n < c.bays:
                    want = min(("combat drone", "cargo drone"), key=lambda k: c.drones.get(k, 0))
                    c.drones[want] = c.drones.get(want, 0) + 1
            if has(c.kind, "foundry"):
                for line in ("line_construction", "line_manufacture"):
                    takes, gives, long = WORKS[line]
                    k = dt / long * (1 + SIZES.index(ds.CLASSES[c.kind]["size"]))
                    if all(c.cargo.get(g, 0.0) >= n * k for g, n in takes.items()):
                        for g, n in takes.items():
                            c.cargo[g] -= n * k
                            if c.cargo[g] < 0.01:
                                del c.cargo[g]
                        for g, n in gives.items():
                            c.cargo[g] = c.cargo.get(g, 0.0) + n * k
        self._forge()


class Gifts:
    """The part of a skirmish.Scene that has to do with them. Ships are told by their mover's id, yours is 0."""

    def _start_gifts(self):
        self.gifts = {}  # id: {"on", "wait", "tick", "spool"}
        self.manned, self.gun, self.loud, self.held = False, (0.0, 0.0, 1.0), 0.0, False
        self.stunned = 0.0
        self.safe, self.caught = set(), set()
        self.hers = ""  # (the ship of yours that gifts[0] is about)

    # ------------------------------------------------------------------ who's who
    def _kind(self, i):
        return (self.u.ship.kind if not self.suited else "suit") if i == 0 else self.movers[i].kind

    def _is(self, i, what):
        """Whether a ship has a certain gift, now."""
        return (i == 0 or i in self.movers) and has(self._kind(i), what)

    def _state(self, i):
        if i == 0 and self.hers != self.u.you.ship:
            self.hers = self.u.you.ship
            self.gifts.pop(0, None)
        return self.gifts.setdefault(i, {"on": 0.0, "wait": 0.0, "tick": 0.0, "spool": 0.0})

    def _of(self, i):
        """(her ds.Ship, whose she is, where from you, what her guns do)."""
        if i == 0:
            return self.ship, "you", ZERO, self.u.ship.hurts
        m = self.movers[i]
        return m.ship, m.side, self.rel(m.ship.at), m.hurts

    def _against(self, i, far):
        """[(how far, id, where from you)] of a ship's foes, nearest first."""
        _, side, at, _ = self._of(i)
        out = []
        for m in self.movers.values():
            if m.id == i or m.empty or not (self._foe(m) and not self._spared(m) if side == "you" else
                                            self._foes(self.movers[i], m)):
                continue
            p = self.rel(m.ship.at)
            d = size(sub(p, at)) - m.long * 0.3
            if d < far:
                out.append((d, m.id, p))
        if i and side != "you" and self._foe(self.movers[i]) and not self.docked and not self.suited:
            if (d := size(at)) < far:
                out.append((d, 0, ZERO))
        return sorted(out)

    def _strike(self, i, to, n):
        if to == 0:
            self.hurt_you(n, by=i)
        elif to in self.movers:
            self.hurt(self.movers[to], n, self._of(i)[1], i)

    def unseen(self, i, far=0.0):
        """Whether a ship can't be made out from so far off."""
        if self._is(i, "veil") and i in self.gifts and self._state(i)["on"] > 0:
            return True
        return self._is(i, "quiet") and far > 2500.0 and (self.loud <= 0 if i == 0 else self.movers[i].calm > 6)

    # ------------------------------------------------------------------ yours to use
    def gift_wait(self):
        """Seconds till what your ship can do can be done again, or None if she's nothing to be used."""
        g = gift(self.u.ship.kind)
        if not g or self.suited or not GIFTS[g][3]:
            return None
        return max(0.0, self._state(0)["wait"])

    def in_use(self):
        """How long what you've used goes on."""
        return self._state(0)["on"]

    def use(self, to=None):
        """Has your ship do what only she can. to: the system to jump to. Gives "" or why not."""
        g = gift(self.u.ship.kind)
        if self.gift_wait() is None:
            return "She's no trick like that" if not g else f"{GIFTS[g][0]}: it's always at work"
        if self.docked or self.landed:
            return "Not here"
        if self.gift_wait():
            return f"{GIFTS[g][0]}: {self.gift_wait():.0f} seconds"
        if self._is(0, "jump"):
            return self._jump_away(to)
        if g == "gunner":
            self.manned = not self.manned
            self.gun = self.ship.ahead
            self.auto = ("fight", 0) if self.manned and self.u.piloted(self.u.ship) else None
            return ""
        return "" if self._use(0) else "Nothing in reach"

    def jumps(self):
        """The systems a jump would reach from here."""
        out, line = [], [self.u.you.system]
        for _ in range(3):
            line = [g for s in line for g in self.u.systems[s].gates if g != self.u.you.system and g not in out]
            out += dict.fromkeys(line)
        return out

    def _jump_away(self, to):
        u, some = self.u, self.jumps()
        if to not in some:
            if to is not None or not some:
                return "That's too far"
            to = some[0]
        if self.held:
            return "Something's holding her here"
        way = u.route(u.you.system, to)
        for c in [u.ship, *u.followers()]:  # (as if by the last gate of them)
            c.system = way[-2]
        u.you.system = way[-2]
        g = u.jump(to)
        ahead = unit(mul(g.at, -1.0), (0.0, 0.0, 1.0))
        keep = self.shield, self.energy
        self.enter(to, at=add(g.at, ahead, 30000.0), ahead=ahead)
        self.shield, self.energy = keep
        s = self._state(0)
        s["wait"] = GIFTS[gift(u.ship.kind)][3]
        self.events.append(("jump", to))
        return ""

    # ------------------------------------------------------------------ using them
    def _use(self, i):
        """What a ship's gift does when it's used: whether it did anything."""
        g = gift(self._kind(i))
        ship, side, at, k = self._of(i)
        z, long, r, state = ship.spec["size"], ship.spec["long"], self.rng, self._state(i)
        done = True
        if g == "veil":
            for o in self.movers.values():
                if o.quarry == i and self._foes_with(o, i):
                    o.quarry, o.think, o.mode = -1, r.uniform(0.5, 2.0), "loop" if o.goal else "park"
                    o.goal = o.goal or o.ship.at
            for b in self.shots:
                if b.aim == i:
                    b.aim = -1
            self.events.append(("veil", at, long))
        elif g == "blink":
            if ship.stride:
                return False
            way = ship.ahead
            if i:
                near = self._against(i, 60000.0)
                way = unit(sub(near[0][2], at), way) if near else way
            far = 4000.0
            if ship.body is not None:  # (not into the ground)
                far = max(0.0, min(far, (ship.height - 1500.0) / max(0.05, -dot(way, ship.n)) if dot(way, ship.n) < 0
                                   else far))
            if i:
                far = min(far, max(0.0, near[0][0] - 900.0 - long)) if near else far
            ship.at = self.space.move(ship.at, mul(way, far))
            self.events.append(("blink", at, mul(way, far), long, i))
            if i == 0:
                gone = mul(way, far)
                for b in self.shots:
                    b.at = sub(b.at, gone)
                for m in self.movers.values():
                    m.last = self.rel(m.ship.at)
        elif g == "lance":
            far = FAR[z]
            end = add(at, ship.ahead, far)
            hit = [t for d, t, p in self._against(i, far)
                   if self._through_hull(t, at, end) or i and dot(unit(sub(p, at)), ship.ahead) > 0.97]
            t = self.movers.get(self.target) if i == 0 else None
            if t is not None and t.id not in hit and not t.empty:
                p = self.rel(t.ship.at)
                if size(p) < far and dot(unit(p), ship.ahead) > math.cos(math.radians(6)):
                    hit.append(t.id)
                    end = mul(unit(p), far)
            if i and not hit:
                return False
            self.events.append(("lance", add(at, ship.ahead, long * 0.5), end, side, long))
            for t in hit[:4]:
                self._strike(i, t, LANCE[z] * (0.35 if t == 0 else 1.0))
        elif g == "salvo":
            near = self._against(i, 9500.0)[:6]
            if not near:
                return False
            from .skirmish import MISSILE, Shot
            for n in range(12):
                t = near[n % len(near)][1]
                way = ds.qturn(ship.q, unit((math.sin(n * 0.52), math.cos(n * 0.52), 0.9)))
                self.shots.append(Shot(add(at, way, long * 0.4), add(ship.vel, way, 260.0), 20.0,
                                       MISSILE[0] * HEAD[z] * k * (0.3 if t == 0 else 1.0), side, i, 1.2, t, MISSILE[1],
                                       "" if side == "you" else side))
            self.events.append(("missile", at, i))
            if any(t == 0 for _, t, _ in near):
                self.events.append(("locked", i))
        elif g == "mines":
            from .drones import MINE
            from .skirmish import Shot
            for n in range(6):
                a = n * math.pi / 3
                p = add(at, ds.qturn(ship.q, (math.sin(a) * long, math.cos(a) * long, -long * 1.2)))
                self.shots.append(Shot(p, mul(ship.vel, 0.02), MINE[2], MINE[0] * max(1.0, HEAD[z]) * k, side, i, 1.0,
                                       -2, paint="" if side == "you" else side, mine=True))
            self.events.append(("mine", at, i))
        elif g == "pulse":
            near = self._against(i, 7000.0)
            if not near:
                return False
            for _, t, p in near:
                if t == 0:
                    self.shield *= 0.4
                    self.energy, self.ship.juice, self.calm, self.ship.stride = 0.0, 0.0, 0.0, 0.0
                    self.stunned = 3.0
                    continue
                m = self.movers[t]
                if m.fort:
                    m.shield *= 0.5
                    continue
                m.shield, m.calm = 0.0, 0.0
                m.engine, m.out, m.ship.assist, m.ship.stride = 0.0, {"XL": 9.0, "XXL": 6.0}.get(
                    m.spec["size"], 14.0), False, 0.0
                m.angry = m.angry or side == "you"
            self.events.append(("pulse", at, 7000.0, side))
        elif g == "decoy":
            fooled = [o for o in self.movers.values() if o.quarry == i and self._foes_with(o, i)]
            for n in range(3):
                off = ds.qturn(ship.q, unit((math.sin(n * 2.1), 0.4 * math.cos(n * 2.1), 1.0)))
                m = self._mover(ship.kind, side, self.space.move(ship.at, mul(off, long * 1.5 + 120)), off,
                                self.movers[i].name if i else self.u.ship.name, ghost=20.0, mode="go",
                                goal=self.space.move(ship.at, mul(off, 60000.0)))
                c = self.u.ship if i == 0 else self.u.craft(self.movers[i].craft)
                m.style = c.style if c else self.movers[i].style if i else ""
                m.ship.q, m.ship.vel, m.hurts, m.missiles = ship.q, ship.vel, 0.0, 0
                m.angry = i > 0 and self.movers[i].angry
                for o in fooled[n::3]:
                    o.quarry, o.struck = m.id, m.id
                if i and self.target == i:
                    self.target = m.id
            for b in self.shots:
                if b.aim == i:
                    b.aim = m.id
            self.events.append(("veil", at, long))
        elif g == "bubble":
            self.events.append(("dome", at, long, i))
        else:
            done = False
        if done:
            state["on"], state["wait"] = GIFTS[g][2], GIFTS[g][2] + GIFTS[g][3] * (1.0 if side == "you" else 1.5)
            self.events.append(("gift", i, g))
        return done

    def _foes_with(self, o, i):
        """Whether a mover is a foe of a ship's (yours is 0)."""
        return self._foe(o) if i == 0 else i in self.movers and self._foes(o, self.movers[i])

    def _through_hull(self, t, a, b):
        return t != 0 and self._in_hull(self.movers[t], a, 6.0, b)

    # ------------------------------------------------------------------ as time goes by
    def _gifts(self, dt):
        self._pocket_step(dt)
        self.loud = max(0.0, self.loud - dt)
        self.stunned = max(0.0, self.stunned - dt)
        was, self.safe, self.caught, held = self.held, set(), set(), False
        for m in [m for m in self.movers.values() if m.ghost]:
            m.ghost -= dt
            if m.ghost <= 0:
                self._vanish(m)
        mine = [0] if gift(self.u.ship.kind) and not self.suited else []
        some = mine + [m.id for m in self.movers.values() if is_one(m.kind) and not m.empty and not m.ghost and
                       m.whose < 0]
        for i in [i for i in self.gifts if i not in some]:
            del self.gifts[i]
        if not self.seat and (not mine or gift(self.u.ship.kind) != "gunner"):
            self.manned = False
        for i in some:
            if i and i not in self.movers:
                continue
            g, s = gift(self._kind(i)), self._state(i)
            s["on"], s["wait"] = max(0.0, s["on"] - dt), max(0.0, s["wait"] - dt)
            ship, side, at, _ = self._of(i)
            if g == "veil" and s["on"] and (self.loud > 7.5 if i == 0 else self.movers[i].mode == "fight"
                                            and self.movers[i].calm < 0.5 and s["on"] < 20):
                s["on"] = 0.0
            elif g == "bubble" and s["on"]:
                self.safe.add(i)
                for m in self.movers.values():
                    if m.side == side and size(sub(self.rel(m.ship.at), at)) < 2000 + ship.spec["long"]:
                        self.safe.add(m.id)
                if side == "you" and size(at) < 2000 + ship.spec["long"]:
                    self.safe.add(0)
            elif g == "well":
                near = self._against(i, 15000.0)
                self.caught |= {t for _, t, _ in near}
                held = held or 0 in self.caught
            s["tick"] -= dt
            if s["tick"] <= 0:
                s["tick"] = self._tick(i, g, ship, side, at)
            if i and i in self.movers:
                self._wits(self.movers[i], g, s, dt)
        self.held = held
        if held and not was:
            self.events.append(("held", ))
        for t in self.caught:
            q = self.ship if t == 0 else self.movers[t].ship if t in self.movers else None
            if q is not None:
                q.stride, q.juice = 0.0, 0.0
                if size(q.vel) > q.spec["fast"] * 0.5:
                    q.vel = mul(q.vel, max(0.0, 1.0 - 0.9 * dt))

    def _tick(self, i, g, ship, side, at):
        """What always works, now and then: gives how long till the next."""
        z, long = ship.spec["size"], ship.spec["long"]
        if g == "flak":
            b = self._incoming(self.movers[i] if i else _Me(), 2600.0 + long)
            if b is None:
                return 0.1
            self.events.append(("zap", at, b.at, side))
            self._burst(b)
            return 0.22
        if g == "arc":
            n, far = ARC[z]
            near = self._against(i, far + long * 0.5)[:3]
            for _, t, p in near:
                self.events.append(("arc", at, p, side))
                self._strike(i, t, n * (0.5 if t == 0 else 1.0))
            return 1.5 if near else 0.4
        if g in ("mender", "dock"):
            self._mends(i, 120.0, 0.5)
            for m in list(self.movers.values()):
                if m.id == i or m.side != side or m.host >= 0 or m.empty or m.ghost:
                    continue
                d = size(sub(self.rel(m.ship.at), at))
                if g == "mender" and d < 6000 or m.spec["size"] not in "SM" and d < 1500 + long + m.long:
                    self._mends(m.id, 240.0 if g == "mender" else 80.0, 0.5)
            if i and side == "you" and size(at) < (6000 if g == "mender" else 1500 + long + self.ship.spec["long"]):
                self._mends(0, 240.0 if g == "mender" else 80.0, 0.5)
            return 0.5
        if g == "eyes" and i == 0 or g == "eyes" and side == "you":
            u = self.u
            for p in u.spots():
                p.known = True
            heard = u.you.more.setdefault("signals", [])
            heard += [f.key for f in self.finds if not f.done and f.key not in heard]
            return 5.0
        return 1.0

    def _mends(self, i, whole, dt):
        """So much of a ship is mended as would do all of her in so many seconds."""
        if i == 0:
            self.hull = min(1.0, self.hull + dt / whole)
            return
        m = self.movers[i]
        m.hull = min(m.spec["hull"], m.hull + m.spec["hull"] * dt / whole)
        c = self.u.craft(m.craft)
        if c is not None:
            c.hull = m.hull / m.spec["hull"]

    def _wits(self, m, g, s, dt):
        """When somebody else's captain (or one of yours) thinks of using it."""
        if m.mode != "fight" or m.out:
            s["spool"] = 0.0
            return
        if has(m.kind, "jump"):
            if m.side != "you" and m.hull < m.spec["hull"] * FLEES and not self._raided(m) and m.agent:
                if not s["spool"]:
                    self.say(m.name, "That's enough. Warm up the drive, we're leaving.")
                    self.events.append(("spool", m.id, m.name))
                s["spool"] += dt
                if s["spool"] >= SPOOL and m.id not in self.caught:
                    self._leaves(m)
            return
        if not GIFTS[g][3] or s["wait"] or g == "gunner" or self.rng.random() > dt * 0.6:
            return
        hard = m.shield < m.spec["shield"] * 0.4 or m.hull < m.spec["hull"] * 0.7
        near = self._against(m.id, 9000.0)
        if not near or g in ("bubble", "veil", "decoy") and not hard or g == "blink" and near[0][0] < 3500:
            return
        self._use(m.id)

    def _leaves(self, m):
        """A ship of somebody else's jumps out from under your guns, and all that are with her."""
        a = self.u.agents.get(m.agent)
        self.events.append(("away", self.rel(m.ship.at), m.long, m.name))
        for o in [o for o in self.movers.values() if o.agent == m.agent or o.lead == m.id or o.host == m.id]:
            self.movers.pop(o.id, None)
            if self.target == o.id:
                self.target = None
        if a is not None:
            self.u.move_on(a, self.rng.choice(self.u.systems[a.system].gates or [a.system]))

    def _vanish(self, m):
        """There was nobody there."""
        self.movers.pop(m.id, None)
        self.target = None if self.target == m.id else self.target
        for o in self.movers.values():
            if o.quarry == m.id:
                o.quarry, o.think = -1, 0.0
        self.events.append(("veil", self.rel(m.ship.at), m.long))

    def _rams(self, m, fast):
        """You've run into somebody: whether your bows were made for it."""
        yours, theirs = self._is(0, "prow"), "!" in m.kind and has(m.kind, "prow")
        if yours and not m.empty and m.side != "you":
            if fast > 15 and self.u.time > getattr(self, "_rammed", 0.0):
                self._rammed = self.u.time + 0.6
                self.hurt(m, RAM[self.ship.spec["size"]] * min(2.5, fast / 100.0), "you", 0)
                self.events.append(("rammed", self.rel(m.ship.at), fast))
        elif theirs and self._foe(m) and not yours:
            self.hurt_you(min(self.ship.spec["hull"] * 0.35, RAM[m.spec["size"]] * fast / 100.0), by=m.id)
        return yours

    def _leeched(self, by, n):
        """So much has been taken from a shield by somebody: if she can use it, she does."""
        if self._is(by, "leech"):
            if by == 0:
                self.shield = min(1.0, self.shield + 0.5 * n / self.ship.spec["shield"])
            else:
                m = self.movers[by]
                m.shield = min(m.spec["shield"], m.shield + 0.5 * n)


class _Me:
    """You, as drones._incoming asks after a mover."""
    side, last = "you", ZERO


__all__ = ["COLONY", "GIFTS", "PROTOTYPES", "Gifts", "Provers", "bays", "berths", "gift", "has", "hurts", "is_one",
           "room", "row", "spec"]
