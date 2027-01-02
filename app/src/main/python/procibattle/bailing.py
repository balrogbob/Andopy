"""Getting out of ships, for procibattle.universe and procibattle.skirmish.

When yours is shot to pieces you're not in her: out of a small or middling one you go in a **suit**, with little jets,
some air and nothing to shoot with, and from a big one in the **captain's yacht**, a fighter, while her crew take to
escape pods and make for the nearest harbour, where they'll sign on again for nothing. In a suit you can go aboard any
ship of yours that's near, or one that nobody's in, reach a harbour, or call to be picked up.

You can also leave a ship on purpose, for a walk outside (Scene.walk_out) or, from a big one, in the yacht: nobody takes
to the pods then. She's still yours, with her crew aboard, and holds quite still till you're back (Scene.walk_in). If
you go into a harbour without her, her pilot sees to her, and takes orders from wherever you are. A game that knows the
shape of hulls can move whoever's in the suit itself, by Scene.strolls, along with whatever they're beside.

The only way to give a ship up is to somebody who's beating you and asks for her: "your ship or your life"
(Scene.demand). They hold their fire for a little. Hand her over (Scene.give_up) and you and her people get away: they
and their friends leave you be (Scene.truce) till you dock, go aboard another ship or shoot at them. But if it's a yacht
you leave in, half the time they'd like that too. Refuse, shoot, or say nothing, and it goes on.

Those you fight sometimes do the same, though the bigger the ship the seldomer, and what they leave is yours to claim.
Now and then there's one adrift that nobody has seen for years.

Lifeboats is what a Universe has of it, Bails a Scene. Standard library only."""
import math
import random
from dataclasses import asdict, dataclass

from . import crew, cybernetics, deepspace as ds, genome, genomeships, prototypes
from .deepspace import add, mul, size, unit

AIR = 600.0  # seconds, in a suit
SLOW = 60.0  # m/s: nobody goes out of a ship that's faster
AFLOAT = 6.0  # metres over the water: lower than that somebody can get out of a ship, and dive
SAFE = 15000.0  # nobody comes for you with somebody's guns this near,
BRAVE = 60.0  # or not for so many seconds
PICKUP = 400  # what they want for it
NERVE = 0.35  # the hull left when people think of getting out,
BAILS = {"S": 0.14, "M": 0.09, "L": 0.02, "XL": 0.008, "XXL": 0.004}  # and how many do
LOSING = 0.5  # the hull you've left when they think of asking for the ship,
ASKS = 0.6  # how many of them do,
TERMS = 20.0  # and seconds to think it over,
GREED = 0.5  # and how often they go back on it, if you leave in a yacht
PRIZE = 0.3  # what's paid for a claimed ship, times what she's worth
ADRIFT = 1500.0  # seconds an empty ship is about
WAITS = 7200.0  # and a crew without a ship in harbour
PODS = 40  # people to an escape pod
YACHT = "fighter"
PRIZES = ("Second Chance", "Windfall", "Foundling", "Loose End", "No Questions", "Leftover", "Finders Keepers", "Stray",
          "Other Foot", "Good As New")
LEFT = {"scout": 4, "shuttle": 5, "courier": 5, "freighter": 3, "miner": 3, "fighter": 3, "corvette": 2, "gunship": 1,
        "marauder": 1}


@dataclass
class Float:
    """Somebody in a suit, or an escape pod on its way."""
    id: int
    at: tuple  # on the chart
    vel: tuple
    kind: str  # "suit", or the class of the pod
    style: str
    seed: int = 0
    left: float = 90.0  # seconds
    goal: tuple = ()


class Lifeboats:
    """For Universe."""

    def refuge(self, system):
        """The harbour a pod makes for, from a system."""
        spots = [p for p in self.markets(system, 99, "you") if p.dock or p.kind == "town"]
        return next((p for p in spots if p.dock), spots[0] if spots else self.places[self.systems[0].places[0]])

    def cast_off(self, c, system=None):
        """A ship's crew take to the pods: they'll be at the nearest harbour in a few minutes (see recruits). Gives
        how many they are, and the place."""
        system = c.system if system is None else system
        p = self.refuge(system)
        if not c.crew or c.hired:
            c.crew = []
            return 0, p
        when = self.time + 60.0 + 90.0 * len(self.route(system, p.system) or ())
        n = len(c.crew)
        lots = self.you.more.setdefault("adrift", [])
        lots.append({"place": p.id, "time": when, "crew": [asdict(h) for h in c.crew]})
        c.crew = []
        return n, p

    def old_hands(self, p):
        """Those of yours who got out of a ship and wait here for another: Hands who ask nothing for signing on."""
        out = []
        for lot in self.you.more.get("adrift", []):
            if lot["place"] == p.id and lot["time"] <= self.time < lot["time"] + WAITS:
                out += [crew.Hand(**dict(h, yours=True)) for h in lot["crew"]]
        return out

    def _back(self, h):
        """One of them has signed on again."""
        lots = self.you.more.get("adrift", [])
        for lot in lots:
            lot["crew"] = [o for o in lot["crew"] if o["id"] != h.id]
        self.you.more["adrift"] = [lot for lot in lots if lot["crew"] and self.time < lot["time"] + WAITS]

    def _craft(self, kind, style, name, **more):
        from .universe import Craft
        i, self.next = self.next, self.next + 1
        c = Craft(i, kind, style, name, self.you.system, missiles=0, **more)
        self.you.ships.append(c)
        return c

    def lifeboat(self, c):
        """What you get out of a ship in: a new Craft."""
        if ds.spec_of(c.kind)["size"] in "SM":
            self.you.more["air"] = AIR
            return self._craft("suit", c.style, "Suit", lent=True)
        return self._craft(YACHT, c.style, "Captain's Yacht", paint=c.paint)

    def claim(self, kind, style, seed=0, hull=1.0, cargo=None):
        """A ship nobody's in becomes yours."""
        have = {c.name for c in self.you.ships}
        r = random.Random(f"prize-{self.seed}-{self.next}")
        if genomeships.theirs(kind):
            self._found_stray(kind)
        name = genomeships.name_of(kind) if genomeships.theirs(kind) else \
            prototypes.PROTOTYPES[kind]["name"] if prototypes.is_one(kind) else r.choice(
            [n for n in PRIZES if n not in have] or PRIZES)
        c = self._craft(kind, style, name, paint=seed, prize=True,
                        order="follow")
        c.hull = max(0.1, min(1.0, hull))
        for g, n in (cargo or {}).items():
            if (n := min(n, c.room - c.load)) >= 1:
                c.cargo[g] = float(int(n))
        self.note("claim", kind)
        return c

    def doff(self, p=None):
        """You're out of your suit, at a place: in a ship of yours that's there, or one that's brought round, or one
        that's lent."""
        self.you.ships = [c for c in self.you.ships if c.kind not in ("suit", "boarding pod")]
        self.you.more.pop("air", None)
        left = self.craft(self.you.more.pop("walk", 0))
        if p is None:
            return
        mine = [c for c in self.you.ships if not c.hired and not genome.laid(c) and c is not left]
        c = min(mine, key=lambda c: (c.place != p.id, bool(c.agent), c.system != p.system, c.id), default=None)
        if c is None:
            c = self.lend(p)
        elif c.place != p.id:
            self.recall(c)
        c.place, c.system, c.order, c.aboard, c.home, c.task = p.id, p.system, "stay", 0, 0, ""
        self.you.ship = c.id
        if left is not None and not left.place:  # (she's still out there, and her crew can be told what to do)
            left.order, left.task = "stay", ""
            if not self.settle(left):
                self.order(left, "stay")

    def fetched(self):
        """You're picked up in your suit, for a little: gives the place."""
        self.you.money -= min(self.you.money, PICKUP)
        self.doff()
        return self.wake()


def derelict(f):
    """(class, style, hull, how it lies) of the empty ship at a Find."""
    from .universe import FACTIONS, PEOPLES
    r = random.Random(f.seed)
    kind = r.choices(list(LEFT), list(LEFT.values()))[0]
    style = FACTIONS[r.choice(PEOPLES)]["style"]
    return kind, style, r.uniform(0.25, 0.7), ds.qabout(unit((r.uniform(-1, 1), 1.0, r.uniform(-1, 1))),
                                                        r.uniform(0, 6))


class Bails:
    """For Scene."""

    stroll = None  # in a suit that the game moves: what strolls() was told
    beside = ()  # and what else, by that
    hugs = None  # what the game keeps you out of itself, by its true shape: a Mover, a Place, a Rock

    demand = None  # (the Mover who wants your ship, seconds left to say)

    def _start_bailing(self):
        self.floats, self.demand, self._asked = [], None, set()

    @property
    def suited(self):
        """Whether you're out there in a suit."""
        return self.ship.kind == "suit"

    @property
    def air(self):
        """Seconds of it, in a suit."""
        return self.u.you.more.get("air", AIR)

    # ------------------------------------------------------------------ yours
    def bail(self, lost=False, by="", to=None):
        """You get out of your ship, because you must (lost) or because you'd rather: then her people stay in her, and
        she's still yours. to: the Mover she's given up to. Whether you did."""
        u, s, old = self.u, self.ship, self.u.ship
        if not lost:
            return self.walk_out() if s.spec["size"] in "SM" else self._take_the_yacht()
        if self.docked or self.suited:
            return False
        if self.podded:
            self._pod_lost()
        long, was, q = s.spec["long"], s.at, s.q
        n, home = u.cast_off(old, u.you.system)
        if not old.lent:
            self._pods_away(old, n, home)
        out = [o for o in u.aboard(old) if u.piloted(o)]  # those with somebody at the controls get away too
        for o in out:
            o.aboard, o.home, o.order, o.task = 0, 0, "follow", "protect"
        new = u.lifeboat(old)
        r = self.rng
        way = ds.qturn(s.q, unit((r.choice((-0.6, 0.6)), 0.5, -0.5)))
        self._change(old, new, self.space.move(s.at, mul(way, long * 0.75 + 12.0)), add(s.vel, way, 25.0), s.q)
        self.landed = ""
        if to is None:
            old.hull = 0.0
        spec, hull = old.spec(), self.hull
        u._gone(old)
        for j in [j for j in u.you.jobs if j["goal"]["type"] == "escort" or j.get("cargo")]:
            u.drop(j, "Lost")
        if to is None:
            self.events.append(("boom", self.rel(was), long))
        else:  # (somebody of theirs takes her away)
            m = self._mover(old.kind, to.side, was, ds.qturn(q, (0.0, 0.0, 1.0)), old.name, changes=spec, mode="go",
                            goal=self.space.move(was, ds.qturn(q, (0.0, 0.0, 3.0e5))))
            m.ship.q, m.hull, m.shield, m.style, m.seed = q, m.spec["hull"] * hull, 0.0, old.style, old.paint
        for o in out:
            self._join(o)
        self._form_up()
        if self.suited:
            for m in self.movers.values():  # nobody shoots at somebody in a suit
                if m.quarry == 0:
                    m.quarry, m.think = -1, 0.0
            for b in self.shots:
                if b.aim == 0:
                    b.aim = -1
        self.events.append(("bailed", new.kind, old.name, n, home.name, lost, by))
        return True

    # ------------------------------------------------------------------ a walk outside
    @property
    def walked(self):
        """The Mover of the ship you've left for a walk, or None."""
        i = self.u.you.more.get("walk") if self.suited else None
        return next((m for m in self.movers.values() if m.craft == i), None) if i else None

    def may_walk(self):
        """Why you can't go for a walk outside just now, or ""."""
        s = self.ship
        why = self.may_leave()
        if why:
            return why
        if self.docked or self.landed or s.landed or self.tow or self.setting or self.rising:
            return "Not in here"
        if s.stride or self.auto and self.auto[0] == "match":
            return "Not while she's striding"
        if self.held or self.stunned or self.seat:
            return "Not now"
        if self.combat:
            return "Not while they're shooting"
        if size(s.vel) > SLOW:
            return "Bring her to a stop first"
        if s.spec["size"] in "SM" and (self.perched is not None and self.perched.sea or
                                       s.sea is not None and s.height < AFLOAT and s.below < s.sea):
            return ""                                    # (for a dive, or on a deck at sea)
        if s.deep or s.body is not None and s.body.pull(s.height) > 0.6 and s.height < s.body.small * 0.25:
            return "Too near the ground"
        if s.body is not None and s.body.thick(s.height) > 1e-6:
            return "There's air out there, and a wind"
        return ""

    def walk_out(self, side=1.0):
        """Out through the lock in a suit; the ship's still yours, with everybody aboard, and holds still. side: which
        side of her, 1 the left. Whether you did."""
        if self.may_walk():
            return False
        u, s, old = self.u, self.ship, self.u.ship
        s.vel = (0.0, 0.0, 0.0)
        was, spec = (s.at, s.q, s.vel), s.spec
        u.you.more["air"] = AIR
        new = u._craft("suit", old.style, "Suit", lent=True)
        way = ds.qturn(s.q, (side, 0.0, 0.0))
        out = max(3.0, spec["long"] * {"S": 0.24, "M": 0.20}.get(spec["size"], 0.15)) + 3.0
        at = self._beside_her() or self.space.move(s.at, mul(way, out))
        self._change(old, new, at, s.vel, s.q)
        self.stroll, self.hugs, self.beside = None, None, ()
        old.order, old.task, old.system = "follow", "", u.you.system
        self._join(old, *was)
        u.you.more["walk"] = old.id
        self._form_up()
        self.events.append(("walk", old.name))
        return True

    def walk_in(self, anywhere=False):
        """Back aboard the ship you left for it, if she's near (or anywhere about: she comes for you): whether you
        are."""
        m = self.walked
        return m is not None and self.over(self.u.craft(m.craft), anywhere)

    def _take_the_yacht(self):
        """Out of a big ship in her captain's yacht: she waits here, with everybody aboard."""
        why = self.may_walk()
        if why:
            return False
        u, s, old = self.u, self.ship, self.u.ship
        s.vel = (0.0, 0.0, 0.0)
        was, long = (s.at, s.q, s.vel), s.spec["long"]
        new = u.lifeboat(old)
        way = ds.qturn(s.q, unit((self.rng.choice((-0.6, 0.6)), 0.5, -0.5)))
        self._change(old, new, self.space.move(s.at, mul(way, long * 0.75 + 12.0)), mul(way, 25.0), s.q)
        old.order, old.task, old.to, old.system = "follow", "hold", s.at, u.you.system
        self._join(old, *was)
        self._form_up()
        self.events.append(("bailed", new.kind, old.name, 0, "", False, ""))
        return True

    def strolls(self, hugs, at, vel, q, too=()):
        """Where the game has whoever's in the suit, till it says otherwise. hugs: what they go along with (a Mover or a
        Place), `at` from its middle and `vel` against it in its own axes; or None, with `at` left out and both in the
        chart's. q: how they're turned, on the chart. too: what else the game keeps them out of (a ship on a rock)."""
        self.stroll = (hugs, at, vel, q) if self.suited else None
        self.hugs, self.beside = (hugs, too) if self.suited else (None, ())

    def _strolled(self, dt):
        s = self.ship
        hugs, at, vel, s.q = self.stroll
        s.stride, s.push, s.spin = 0.0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        if hugs is None:
            s.vel = vel
            s.at = self.space.move(s.at, mul(vel, dt))
        else:
            ship = getattr(hugs, "ship", None)
            mid, q, v = (ship.at, ship.q, ship.vel) if ship is not None else (hugs.at, self.turned(hugs), (0.0, ) * 3)
            s.at, s.vel = self.space.move(mid, ds.qturn(q, at)), add(v, ds.qturn(q, vel))
        s.sense()

    # ------------------------------------------------------------------ your ship or your life
    def _demands(self, dt, fired):
        """Whether somebody who's winning asks for your ship, and how long they'll wait for an answer."""
        if self.demand is not None:
            m, left = self.demand
            if self.movers.get(m.id) is not m or m.empty or m.out or self.suited or self.docked:
                self.demand = None
            elif fired or left <= dt:
                self.refuse()
            else:
                self.demand = m, left - dt
            return
        if self.hull > LOSING or self.suited or self.podded or self.docked or self.doomed or self.raid is not None or \
                self.u.shared is not None or self.u.ship.lent or genome.is_ship(self.u.ship.kind) or \
                not self.u.allows("demands"):
            return
        for m in self.movers.values():
            if m.quarry != 0 or m.mode != "fight" or m.id in self._asked or m.host >= 0 or m.fort or m.law or \
                    m.side == "grey" or m.ghost or m.whose >= 0 or m.hull < m.spec["hull"] * 0.6 or size(m.last) > 6000:
                continue
            self._asked.add(m.id)
            if self.rng.random() < ASKS:
                self._asked |= {o.id for o in self.movers.values() if o.quarry == 0}  # (once is enough from a wing)
                self.demand = m, TERMS
                self.shots = [b for b in self.shots if b.aim != 0]
                self.say(m.name, self.rng.choice(["Your ship or your life. Choose.",
                                                  "You're beaten. Step out of her, and you can all go home.",
                                                  "That's a nice ship. Leave her to us, and nobody has to die."]))
                self.events.append(("demand", m.name, m.id))
            return

    def give_up(self):
        """She's theirs: you and her people get out, and they've got what they came for. Whether you did."""
        if self.demand is None:
            return False
        m, self.demand = self.demand[0], None
        name = self.u.ship.name
        sides = {m.side} | {o.side for o in self.movers.values() if o.quarry == 0 and o.side != "grey"}
        if not self.bail(True, m.name, to=m):
            return False
        them = [o for o in self.movers.values() if o.side in sides and not o.craft]
        if not self.suited and self.rng.random() < GREED:
            for o in them:
                if o.armed and o.name != name:
                    o.mode, o.quarry, o.think, o.angry = "fight", 0, 0.0, True
            self.say(m.name, self.rng.choice(["On second thoughts, we'll have the yacht as well.",
                                              "Nice little yacht, that. Get after it."]))
            self.events.append(("given up", name, m.name, False))
            return True
        self.u.you.more["truce"] = {"sides": sorted(sides), "ship": self.u.ship.id}
        for o in them:
            o.quarry, o.think, o.angry = -1, 2.0, False
            if o.mode == "fight":
                o.mode, o.goal = "go", self.space.move(o.ship.at, mul(o.ship.ahead, 3.0e5))
        self.shots = [b for b in self.shots if b.aim != 0]
        self.say(m.name, self.rng.choice(["A pleasure. Mind how you go.", "Sensible. We'll look after her."]))
        self.events.append(("given up", name, m.name, True))
        return True

    @property
    def truce(self):
        """The sides that let you go for your ship, and leave you be: till you dock or go aboard another."""
        t = self.u.you.more.get("truce")
        if t is None:
            return ()
        if self.docked or self.landed or t["ship"] != self.u.ship.id:
            self.u.you.more.pop("truce")
            return ()
        return t["sides"]

    def refuse(self):
        """You'd rather fight."""
        if self.demand is not None:
            m, self.demand = self.demand[0], None
            self.say(m.name, self.rng.choice(["Have it your way.", "Then we'll take what's left of her."]))
            self.events.append(("refused", m.name))

    def _pods_away(self, c, n, home):
        """The pods, off to a harbour. (Out of a small ship they go in suits.)"""
        if not n:
            return
        at = self.ship.at
        m = next((m for m in self.movers.values() if m.craft == c.id), None)
        vel, q, long = (m.ship.vel, m.ship.q, m.long) if m else (self.ship.vel, self.ship.q, self.ship.spec["long"])
        at = m.ship.at if m else at
        pods = ds.spec_of(c.kind)["size"] not in "SM"
        for i in range(min(8, math.ceil(n / PODS)) if pods else min(3, n)):
            way = ds.qturn(q, unit((1.0 if i % 2 else -1.0, 0.3, 0.5 - 0.3 * i)))
            self._float(self.space.move(at, mul(way, long * 0.3 + 15)), add(vel, way, 45.0 if pods else 6.0),
                        "scout" if pods else "suit", c.style, home.at if pods else ())

    def _float(self, at, vel, kind, style, goal=()):
        self.floats = (self.floats + [Float(self.next, at, vel, kind, style, self.next, goal=goal)])[-16:]
        self.next += 1

    def boards(self):
        """The mover you could go aboard of or claim, where you are: one nobody's in, or, in a suit, one of yours."""
        if self.docked or self.ship.stride > 2000:
            return None
        near = [m for m in self.movers.values()
                if (m.empty or (self.suited or self.podded) and m.craft and not self._hired(m))
                and size(m.last) < self.landing(m)]
        return min(near, key=lambda m: size(m.last), default=None)

    def _hired(self, m):
        c = self.u.craft(m.craft)
        return c is None or bool(c.hired)

    def claim(self, m, anywhere=False):
        """An empty ship is yours: in a suit you go aboard, and otherwise she comes along on her autopilot. Gives the
        Craft."""
        if not m.empty or size(m.last) > self.landing(m) and not anywhere:
            return None
        u = self.u
        if u.shared is not None and not u.shared.take(m):
            return None
        if m.whole is not None:
            c = m.whole
            c.order, c.system, c.place = "follow", u.you.system, ""
            u.you.ships.append(c)
            from .universe import Craft
            u.you.ships += [Craft(**dict(o, crew=[crew.Hand(**h) for h in o["crew"]])) for o in c.left]
            c.left = []
        else:
            style = self.style_of(m)
            c = u.claim(m.kind, style[0], style[1], m.hull / m.spec["hull"], m.hold)
        at, q, vel = m.ship.at, m.ship.q, m.ship.vel
        self.movers.pop(m.id)
        self.target = None if self.target == m.id else self.target
        self._join(c, at, q, vel).last = self.rel(at)
        self._form_up()
        self.events.append(("claimed", c.name, c.kind))
        if self.suited:
            self.over(c)
        return c

    def style_of(self, m):
        """(style, seed) of how a mover is built."""
        from .universe import FACTIONS
        return m.style or FACTIONS.get(m.side, FACTIONS["league"])["style"], m.seed

    def over(self, c, anywhere=False):
        """You go over to another ship of yours that's near, out here; the one you were in comes along, or if it was
        only a suit you're out of it."""
        u, old, s = self.u, self.u.ship, self.ship
        m = next((m for m in self.movers.values() if m.craft == c.id), None)
        if m is None or c.hired or self.docked or s.stride > 2000 or \
                size(self.rel(m.ship.at)) > self.landing(m) and not anywhere:
            return False
        if self.podded and self.raid is not None and self.raid.you:
            self.recall_marines("Standing down, then.")
        was, suit = (s.at, s.q, s.vel), self.suited or self.podded
        self.in_bays(m.id)
        self.movers.pop(m.id)
        c.order, c.task = "stay", ""
        self._change(old, c, m.ship.at, m.ship.vel, m.ship.q)
        if suit:
            u.doff()
        else:
            old.order, old.task, old.system = "follow", "", c.system
            self._join(old, *was)
        self._form_up()
        self.events.append(("switched", c.name))
        return True

    def pickup(self):
        """You call for somebody to come, in a suit: the place they bring you to, or None if nobody will yet."""
        if not self.suited or self.docked:
            return None
        guns = any(m.armed and self._foe(m) and size(self.rel(m.ship.at)) < SAFE for m in self.movers.values())
        if guns and self.air > AIR - BRAVE:
            return None
        p = self.u.fetched()
        self.auto = None
        self.enter(p.system)
        self.hull, self.shield = self.u.ship.hull, 1.0
        self.events.append(("fetched", p.name))
        return p

    # ------------------------------------------------------------------ theirs
    def _nerve(self, m):
        """Somebody you're winning against thinks of getting out: whether they did."""
        if m.nerve or m.craft or m.host >= 0 or m.hull > m.spec["hull"] * NERVE:
            return False
        m.nerve = True
        if m.side == "grey":
            return False
        if self.rng.random() >= BAILS[m.spec["size"]] * (2.5 if prototypes.is_one(m.kind) else 1.0) or m.ghost:
            return False
        self.abandon(m)
        return True

    def abandon(self, m, quiet=False):
        """A ship's people leave her (quiet: they aren't there to do it)."""
        u = self.u
        if m.agent in u.agents:
            u.agents[m.agent].plan["taken"] = True  # (there's no wreck to fetch)
        a = self._struck_off(m, "you")
        if a is not None:
            a.plan.pop("taken")
        if a is not None and not a.wing[1:]:
            m.hold = dict(a.cargo)
        for o in self.movers.values():
            if o.host == m.id:
                o.mode = "drift"
            if o.quarry == m.id:
                o.quarry, o.think = -1, 0.0
        if a is not None and not any(o.agent == a.id for o in self.movers.values() if o is not m):
            u.live.discard(a.id)
        m.agent, m.lead, m.shield = 0, 0, 0.0
        m.empty, m.mode, m.quarry, m.angry = ADRIFT, "empty", -1, False
        if quiet:
            return
        style, big = self.style_of(m)[0], m.spec["size"] not in "SM"
        for i in range({"S": 1, "M": 2}.get(m.spec["size"], 5)):
            way = ds.qturn(m.ship.q, unit((1.0 if i % 2 else -1.0, 0.6, 0.4 - 0.3 * i)))
            self._float(self.space.move(m.ship.at, mul(way, m.long * 0.3 + 6)), add(m.ship.vel, way, 40 if big else 5),
                        "scout" if big else "suit", style, self.space.move(m.ship.at, mul(way, 1e7)) if big else ())
        self.events.append(("abandoned", m.name, m.kind, m.id))

    def _empty(self, kind, side, at, hull, whole=None, style=""):
        m = self._mover(kind, side, at, (0.0, 0.0, 1.0), whole.name if whole else "Nobody aboard", mode="empty",
                        empty=ADRIFT, whole=whole, changes=whole.spec() if whole else None)
        m.hull, m.shield, m.style = m.spec["hull"] * hull, 0.0, whole.style if whole else style
        if whole is not None:
            m.seed = whole.paint
        return m

    def _derelict(self, f):
        """An old one, that's come upon."""
        kind, style, hull, q = derelict(f)
        m = self._empty(kind, "league", f.at, hull, style=style)
        m.ship.q, m.seed = q, f.seed % 9999
        return m

    def _drifting(self, dt):
        """Suits, pods and empty ships."""
        for f in list(self.floats):
            f.left -= dt
            if f.goal:
                v = self.space.look(f.at, f.goal)
                f.vel = add(f.vel, unit(v), 60.0 * dt)
            f.at = self.space.move(f.at, mul(f.vel, dt))
            if f.left < 0:
                self.floats.remove(f)
        for m in [m for m in self.movers.values() if m.empty and m.whose < 0]:
            m.empty = max(0.01, m.empty - dt)
            if m.empty <= 0.01 or size(m.last) > 9e4:
                self.movers.pop(m.id)
                self.target = None if self.target == m.id else self.target
        if self.suited and (self.indoors or self.moorings and self.breathes()):  # (in a base with air, or at sea)
            self.u.you.more["air"] = min(AIR, self.air + dt * 20.0)
        elif self.suited and not cybernetics.airless(self.u):
            was = self.air
            self.u.you.more["air"] = now = was - dt
            for t in (300, 120, 30):
                if now <= t < was:
                    self.events.append(("air", t))
            if now <= 0 and not self.walk_in(True):
                self.pickup()


__all__ = ["AIR", "BAILS", "Bails", "Float", "Lifeboats", "NERVE", "PICKUP", "PRIZE", "YACHT", "derelict"]
