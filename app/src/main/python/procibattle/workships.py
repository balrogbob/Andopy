"""Ships that work for a living, for procibattle.universe and procibattle.skirmish: miners, freighters and salvagers in
every size, as each people wants them, and pocket carriers, which take four small ships about in open clamps.

    kind_of("league", "mine")                 # "strip miner": what a people sends (WORKS)
    u.dock_work(c, "rebuild")                 # what's to be done with what a salvager has in her dock: or "scrap"
    sc.salvage(); sc.take_in(sc.salvage())    # the nearest dead ship she can take, and into the dock with it
    u.wanted("league"); u.crime("league"); u.fine("league")
    sc.settle("league")                      # pays it, and calls their police off
    m = sc.police(); sc.bribe(m, 1.0)         # a police carrier with a pirate's ship in her clamps, and an offer for it

A salvager has a dock open to space under her, for a ship of her own size or smaller. What's cut up in it is worth
more than what drones get out of a wreck; what's rebuilt is a whole ship again, though everything about her is REBUILT
of what it was. The peoples' own salvagers fetch their lost warships and send them out again. Every system that's
somebody's has a police carrier: three fighters, and one empty clamp or a pirate's ship that was caught in it.

Workers is what a Universe has of it, Workings a Scene. Standard library only.
"""
import math
import random

from . import deepspace as ds
from . import genome

add, sub, mul, size, unit = ds.add, ds.sub, ds.mul, ds.size, ds.unit
ZERO = (0.0, 0.0, 0.0)
POCKET = "pocket carrier"
DRONE = "salvage drone"  # only salvagers have the racks for it
MINERS = ("prospector", "miner", "ore barge", "strip miner")  # small to very large
FREIGHT = ("lighter", "freighter", "hauler", "bulk hauler")
SALVAGERS = ("wrecker", "salvager", "breaker", "reclaimer")
SIZES = ("S", "M", "L", "XL", "XXL")
ALL = ("prospector", "ore barge", "strip miner", "lighter", "bulk hauler", *SALVAGERS, POCKET)  # what's new of these
# what each people has for the work: whoever cares about something builds it big
WORKS = {
    "league": ("strip miner", "hauler", "salvager"), "combine": ("miner", "bulk hauler", "breaker"),
    "aumbrel": ("prospector", "freighter", "salvager"), "grown": ("ore barge", "freighter", "salvager"),
    "cut": ("miner", "lighter", "wrecker"), "engine": ("ore barge", "hauler", "reclaimer"),
    "reavers": ("prospector", "lighter", "salvager")
}
JOBS = ("mine", "freight", "salvage")
CONVOY = 3  # small ones go in threes
MOST_HOLD = {"mine": 1400.0, "trade": 5000.0}  # tonnes: more of it than that is empty when they're about by themselves
REBUILT = 0.8  # how good a rebuilt ship is
SHARE = 0.4  # of what a new one's built of goes into rebuilding her
TONNES = {"S": 9.0, "M": 34.0, "L": 150.0, "XL": 420.0, "XXL": 800.0}  # out of one that's cut up in a dock
SORTS = (("scrap", 0.62), ("metal", 0.14), ("parts", 0.14), ("plates", 0.07), ("circuits", 0.03))
FIGHTERS = ("fighter", "fighter", "interceptor")  # what a police carrier has in its first three clamps
CELL = 3  # and the clamp that's kept for somebody else
CAUGHT = 0.6  # how often a pirate that's beaten ends up in it, when there's a carrier near
NEAR = 25000.0  # metres
TALK = 6000.0  # how near you have to be to talk about it
ASKS = 0.22  # what they take for one, of what it cost new
WANTED = ds.DAY / 3  # how long you're looked for
FINES = {"S": 4000, "M": 12000, "L": 60000, "XL": 200000, "XXL": 500000}
LOST_FOR = ds.DAY  # and how long a wreck's worth fetching


def kind_of(people, job):
    """What a people sends to do a job (JOBS)."""
    return WORKS.get(people, WORKS["league"])[JOBS.index(job)]


def digs(kind):
    """How many times as fast as others of her size a ship mines."""
    return 5.0 if ds.base(kind) in MINERS else 1.0


def salvages(kind):
    return ds.base(kind) in SALVAGERS


def hold_of(i=0):
    """Where the i-th clamp of a pocket carrier holds a ship: two a side, nose out."""
    way = 1 if i % 2 else -1
    return (way * 14.0, -1.5, 12.6 if i < 2 else -13.4), ds.qabout((0.0, 1.0, 0.0), way * math.pi / 2)


def dock_of(kind, held):
    """Where what's in a salvager's dock is, from her middle: under her, along her."""
    a, b = ds.spec_of(kind)["long"], ds.spec_of(held)["long"]
    return 0.0, -(0.115 * a + 0.13 * b), -0.03 * a


def fits_dock(kind, held):
    """Whether a salvager could take a ship: none bigger than she is."""
    return salvages(kind) and SIZES.index(ds.spec_of(held)["size"]) <= SIZES.index(ds.spec_of(kind)["size"]) and \
        ds.spec_of(held)["long"] <= ds.spec_of(kind)["long"] * 1.25


class Workers:
    """What a Universe has of it."""

    raised = None  # [a ship that's just come out of a dock in space]: for a Scene

    # ------------------------------------------------------------------ the dock
    def dock_take(self, c, kind, style, seed=0, name="", whole=False):
        """Something dead goes into a salvager's dock (whole: only empty, and not wrecked). Whether it did."""
        if c.dock or not fits_dock(c.kind, kind) or genome.is_ship(kind):
            return False
        c.dock = dict(kind=kind, style=style, seed=seed, name=name, whole=bool(whole), work="", done=0.0)
        return True

    def dock_needs(self, c):
        """What rebuilding what's in her dock takes: {goods: tonnes}."""
        from .universe import build_cost
        if not c.dock:
            return {}
        k = SHARE * (0.4 if c.dock["whole"] else 1.0)
        return {g: max(1, round(n * k)) for g, n in build_cost(c.dock["kind"]).items()}

    def dock_lacks(self, c):
        """And what of it she hasn't got in her hold."""
        out = {g: math.ceil(n - c.cargo.get(g, 0.0)) for g, n in self.dock_needs(c).items()}
        return {g: n for g, n in out.items() if n > 0}

    def dock_work(self, c, what):
        """"scrap" or "rebuild": they get on with it, wherever she goes. Why not, or ""."""
        d = c.dock
        if what not in ("scrap", "rebuild"):
            raise ValueError(f"unknown work {what!r}: use 'scrap' or 'rebuild'")
        if not d:
            return "There's nothing in her dock"
        if d["work"]:
            return "They're at it already"
        if what == "rebuild":
            if self.dock_lacks(c):
                return "She hasn't the supplies"
            for g, n in self.dock_needs(c).items():
                c.cargo[g] -= n
                if c.cargo[g] < 0.01:
                    del c.cargo[g]
        d["work"], d["done"] = what, 0.0
        return ""

    def dock_time(self, c):
        """Seconds till they've done, or 0."""
        d = c.dock
        return (1.0 - d["done"]) * self._dock_long(c) if d and d["work"] else 0.0

    def dock_clear(self, c):
        """Whatever's in it is pushed out, and gone."""
        c.dock = {}

    def _dock_long(self, c):
        from .designing import SLIP
        d = c.dock
        t = SLIP[ds.spec_of(d["kind"])["size"]] * (0.5 if d["work"] == "scrap" else 0.6 if d["whole"] else 1.0)
        return t / (1.0 + 0.6 * c.skill("engineer"))

    def _docks_step(self, dt):
        for c in list(self.you.ships):
            d = c.dock
            if not d or not d["work"]:
                continue
            part = min(1.0 - d["done"], dt / self._dock_long(c))
            if d["work"] == "scrap":
                n = part * TONNES[ds.spec_of(d["kind"])["size"]] * (1.25 if d["whole"] else 1.0)
                if c.room - c.load < n:
                    continue  # (till there's room for it)
                for g, share in SORTS:
                    c.cargo[g] = c.cargo.get(g, 0.0) + n * share
            d["done"] += part
            if d["done"] < 1.0 - 1e-9:
                continue
            c.dock = {}
            if d["work"] == "scrap":
                self.say(f"The {c.name} has cut up what she had in her dock.")
                self.note("scrapped", d["kind"])
            else:
                self._raise(c, d)

    def _raise(self, c, d):
        """There's a ship again."""
        from .bailing import PRIZES
        have = {o.name for o in self.you.ships}
        r = random.Random(f"raised-{self.seed}-{self.next}")
        name = d["name"] if d["name"] and d["name"] not in have else r.choice([n for n in PRIZES if n not in have] or
                                                                             PRIZES)
        o = self._craft(d["kind"], d["style"], name, paint=d["seed"], prize=True)
        o.worn, o.hull = 1.0 if d["whole"] else REBUILT, 1.0
        o.system, o.place, o.at = self.system_of(c), c.place, c.at
        o.order = "stay" if c.place else "follow"
        if not c.place and c.agent:  # (she's somewhere by herself)
            a = self.agents.get(c.agent)
            o.place, o.order = self._berth_near(a.system if a else c.system), "stay"
        elif not c.place:
            self.raised = (self.raised or []) + [(o.id, c.id)]
        self.say(f"The {c.name} has rebuilt a {ds.called(d['kind'])}: the {o.name}.")
        self.note("rebuilt", d["kind"])
        return o

    def _berth_near(self, system):
        some = [p for p in self.spots(system) if p.dock and not self.hostile("you", p.owner)]
        return some[0].id if some else ""

    # ------------------------------------------------------------------ the law
    def wanted(self, f):
        """Whether a people's police are looking for you."""
        w = self.you.more.get("wanted", {}).get(f)
        return bool(w) and self.time < w[0]

    def crime(self, f, fine=4000, long=WANTED):
        """You've done something a people's police will come after you for."""
        if f in ("you", "reavers") or f not in WORKS or not self.allows("police"):
            return
        w = self.you.more.setdefault("wanted", {})
        was = w[f][1] if self.wanted(f) else 0
        w[f] = [self.time + long, was + fine]
        self.note("crime", f)

    def fine(self, f):
        """What it would take to be left alone."""
        return self.you.more["wanted"][f][1] if self.wanted(f) else 0

    def pay_fine(self, f):
        if not self.wanted(f) or self.you.money < self.fine(f):
            return False
        self.you.money -= self.fine(f)
        self.you.more["wanted"].pop(f)
        return True

    # ------------------------------------------------------------------ the peoples' own
    def _work_wing(self, s, what):
        """What sets out from a system to mine or to trade."""
        r, k, capital = self.rng, kind_of(s.owner, "mine" if what == "mine" else "freight"), \
            self.capital.get(s.owner) == s.id
        if not self.allows("works"):  # (any yard's)
            k = "miner" if what == "mine" else "freighter" if capital else "hauler"
        big = ds.spec_of(k)["size"] in ("L", "XL")
        if what != "mine" and r.random() < 0.3:
            return ["courier"]
        if big and not capital and r.random() < 0.65:
            k = "miner" if what == "mine" else "freighter"
        elif what != "mine" and capital and not big and r.random() < 0.3:
            k = "hauler"
        return [k] * (CONVOY if ds.spec_of(k)["size"] == "S" else 1)

    def _police(self, s, jobs, at):
        """For _crew: whether a police carrier set out."""
        if s.owner not in WORKS or "police" in jobs or not self.allows("police"):
            return False
        r = self.rng
        held = r.choice(("interceptor", "fighter", "fighter", "bomber")) if r.random() < 0.35 else ""
        self._new("police", s.owner, [POCKET], at, name=f"{s.name} Police", plan={"home": s.id, "held": held})
        return True

    def _workers(self, s, jobs, at):
        """And whether somebody went to fetch what was lost."""
        if s.owner not in WORKS or not self.allows("works"):
            return False
        if self._wrecks(s.owner) and sum(a.job == "salvage" and a.faction == s.owner for a in self.agents.values()) < 2:
            self._new("salvage", s.owner, [kind_of(s.owner, "salvage")], at, plan={"home": s.id})
            return True
        return False

    def _wrecks(self, f=None):
        """[[whose, class, system, place, when]]: warships that were lost, and could be fetched."""
        w = self.you.more.get("wrecked", [])
        w[:] = [e for e in w if self.time - e[4] < LOST_FOR][-24:]
        return [e for e in w if f in (None, e[0])]

    def _was_lost(self, a, kind=None):
        """For lost(), and for one ship of a wing: a people's warships are worth fetching."""
        if a.plan.get("taken") or a.own or a.faction not in WORKS or a.faction == "reavers" or a.job not in ("patrol",
                                                                                                             "fleet",
                                                                                                             "police"):
            return
        for k in [kind] if kind else a.wing[:3]:
            self.you.more.setdefault("wrecked", []).append([a.faction, k, a.system, a.here, self.time])

    def _job_police(self, a):
        """Round the system like a patrol; to wherever you are, if you're wanted; and what's been caught is taken in."""
        p = self.places[a.here]
        if a.plan.get("held") and p.dock and self.rng.random() < 0.12:
            a.plan["held"] = ""
        if self.wanted(a.faction) and self.you.system == a.system and self.you.at:
            q = min(self.spots(a.system), key=lambda q: math.dist(q.at, self.you.at))
            if q.id != a.here:
                self._send(a, q.id)
                return self._wait(a, 20.0)
        self._job_patrol(a)

    def _job_salvage(self, a):
        """To where one of theirs was lost, and home with it; there it's made whole, and goes out again."""
        p, has = self.places[a.here], a.plan.get("has")
        home = a.plan.get("home", a.system)
        if has:
            if p.system == home and p.market and p.dock:
                a.plan.pop("has")
                b = self._new("patrol", a.faction, [has], p.id, plan={"home": home, "worn": REBUILT})
                self.say(f"The {a.name} brought back a {has} of {self.faction_name(a.faction)}: it's out again as the "
                         f"{b.name}.")
                return self._wait(a, 60.0)
            goal = next((q for q in self.spots(home) if q.market and q.dock), None)
            if goal is None or goal.id == a.here:
                a.plan.pop("has")
            else:
                self._send(a, goal.id)
            return self._wait(a, 15.0)
        mine = [e for e in self._wrecks(a.faction) if fits_dock(a.kind, e[1])]
        here = next((e for e in mine if e[3] == a.here), None)
        if here is not None:
            self.you.more["wrecked"].remove(here)
            a.plan["has"] = here[1]
            return self._wait(a, 90.0)
        if mine:
            e = min(mine, key=lambda e: len(self.route(a.system, e[2], a.faction) or range(99)))
            if e[3] in self.places and self._send(a, e[3]):
                return self._wait(a, 10.0)
            self.you.more["wrecked"].remove(e)
        elif a.system != home:
            self._send(a, self.rng.choice(self.spots(home)).id)
        else:
            self._send(a, self.rng.choice(self.spots(a.system)).id)
        self._wait(a, 60.0)

    @staticmethod
    def faction_name(f):
        from .universe import FACTIONS
        return FACTIONS[f]["name"]


class Workings:
    """What a Scene has of it."""

    # ------------------------------------------------------------------ the dock
    def _dock_near(self, c, at, vel):
        """[(how far, a hulk or an empty Mover)] that a salvager could take, the nearest first."""
        some = [(size(self.space.look(at, h.at)), h, h.kind) for h in self.hulks]
        some += [(size(self.space.look(at, m.ship.at)), m, m.kind) for m in self.movers.values()
                 if m.empty and m.whole is None and not m.fort]
        out = [(d, x) for d, x, k in some if fits_dock(c.kind, k) and not genome.is_ship(k)]
        return sorted(out, key=lambda e: e[0])

    def salvage(self):
        """The nearest dead ship that the salvager you fly could take into her dock, or None."""
        c = self.u.ship
        if not salvages(c.kind) or c.dock or self.docked:
            return None
        some = self._dock_near(c, self.ship.at, self.ship.vel)
        return some[0][1] if some and some[0][0] < 9000 else None

    def may_take(self, x):
        """Why what salvage() gives can't be taken in yet, or ""."""
        at, vel = (x.at, x.vel) if x in self.hulks else (x.ship.at, x.ship.vel)
        if size(self.rel(at)) > self.ship.spec["long"] * 0.5 + ds.spec_of(x.kind)["long"] * 0.5 + 350:
            return "Closer"
        if size(sub(vel, self.ship.vel)) > 60:
            return "Slower"
        return ""

    def take_in(self, x, c=None):
        """Into a salvager's dock: yours, or that of one of your ships. Whether it's in."""
        mine, c = c is None, c or self.u.ship
        if x is None or mine and self.may_take(x):
            return False
        if x in self.hulks:
            if not self.u.dock_take(c, x.kind, x.style, x.seed):
                return False
            self.hulks.remove(x)
            at = self.rel(x.at)
        else:
            style, seed = self.style_of(x)
            if not self.u.dock_take(c, x.kind, style, seed, whole=True):
                return False
            at = self.rel(x.ship.at)
            self.movers.pop(x.id, None)
            self.target = None if self.target == x.id else self.target
        self.events.append(("taken in", c.name, x.kind, at))
        return True

    def _salvage_fly(self, m, dt):
        """For _wing_fly: one of yours that's been told to salvage."""
        c, s = self.u.craft(m.craft), m.ship
        some = self._dock_near(c, s.at, s.vel) if c is not None and not c.dock else []
        if not some or some[0][0] > 60000:
            to = add(self.space.look(s.at, self.ship.at), ds.qturn(self.ship.q, m.slot))
            return self._chase(m, to, self.ship.vel, 0.0, self.ship.ahead)
        far, x = some[0]
        at, vel = (x.at, x.vel) if x in self.hulks else (x.ship.at, x.ship.vel)
        near = m.long * 0.5 + ds.spec_of(x.kind)["long"] * 0.5
        if far < near + 250 and size(sub(vel, s.vel)) < 80:
            if self.take_in(x, c):
                self.u.dock_work(c, "scrap" if self.u.dock_lacks(c) else "rebuild")
        return self._chase(m, self.space.look(s.at, at), vel, near)

    # ------------------------------------------------------------------ now and then
    def _work_step(self):
        """Twice a second."""
        for new, by in self.u.raised or ():
            c = self.u.craft(new)
            if c is None or c.order != "follow" or c.system != self.u.you.system:
                continue
            m = next((m for m in self.movers.values() if m.craft == new), None)
            if m is not None:  # (they were all brought out again, just then)
                self.events.append(("raised", c.name, c.kind, self.rel(m.ship.at)))
                continue
            o = next((m for m in self.movers.values() if m.craft == by), None)
            s = o.ship if o is not None else self.ship
            at = self.space.move(s.at, ds.qturn(s.q, dock_of(s.kind, c.kind) if salvages(s.kind) else ZERO))
            m = self._join(c, at, s.q, add(s.vel, s.top, -12.0))
            self._form_up()
            self.events.append(("raised", c.name, c.kind, self.rel(m.ship.at)))
        self.u.raised = None
        for m in list(self.movers.values()):
            if m.empty or m.craft or m.host >= 0 or m.whose >= 0:
                continue
            if m.kind == POCKET:
                self._taxi(m)
            elif salvages(m.kind) and not m.lead:
                self._their_salvage(m)

    def _their_salvage(self, m):
        """Somebody else's salvager, with a wreck near: over to it, and away with it."""
        a = self.u.agents.get(m.agent)
        if a is None or a.plan.get("has") or m.mode in ("fight", "flee"):
            return
        near = [(size(self.space.look(m.ship.at, h.at)), h) for h in self.hulks if fits_dock(m.kind, h.kind)]
        far, h = min(near, key=lambda e: e[0], default=(1e9, None))
        if far > 40000:
            return
        m.mode, m.goal = "park", h.at
        if far < m.long * 0.5 + h.long * 0.5 + 500:
            self.hulks.remove(h)
            if self.u.shared is not None:
                self.u.shared.put("took", h.id)
            m.rack = [(h.kind, h.style, h.seed)]
            a.plan["has"] = h.kind
            self.events.append(("taken in", m.name, h.kind, self.rel(h.at)))
            self._errand(m, a)

    # ------------------------------------------------------------------ clamps
    def _rack_up(self, m, a):
        """What's in the clamps of somebody's pocket carrier, as she comes into sight; and she may be the law."""
        style = m.style or self.style_of(m)[0]
        r = random.Random(f"rack-{a.id if a else m.seed}")
        m.rack = [(k, style, r.randrange(9999)) for k in FIGHTERS]
        m.law = a is not None and a.job == "police"
        held = a.plan.get("held") if a is not None else ""
        m.rack.append((held, "patched", r.randrange(9999)) if held else None if m.law else
                      ("fighter", style, r.randrange(9999)))

    def _taxi(self, m):
        """Out of the clamps when it comes to a fight, and back to them after it."""
        if not m.rack:
            self._rack_up(m, self.u.agents.get(m.agent))
        mine = [f for f in self.movers.values() if f.berth >= 0 and f.lead == m.id]
        if m.mode == "fight":
            quarry = self if m.quarry == 0 else self.movers.get(m.quarry)
            i = next((i for i, e in enumerate(m.rack) if e and not (m.law and i == CELL)), None)
            if i is None or quarry is None or size(m.last) > 30000 or len(mine) > 3:
                return
            kind, style, seed = m.rack[i]
            m.rack[i] = None
            p, q = hold_of(i)
            f = self._mover(kind, m.side, self.space.move(m.ship.at, ds.qturn(m.ship.q, p)), m.ship.ahead,
                            f"{m.name}'s {kind}", lead=m.id, mode="fight", angry=m.angry, berth=i, law=m.law)
            f.style, f.seed, f.quarry = style, seed, m.quarry
            f.slot = (math.copysign(90.0 + 40.0 * (i // 2), p[0]), 20.0, -60.0 * (i // 2))
            f.ship.q = ds.qmul(m.ship.q, q)
            f.ship.vel = add(m.ship.vel, f.ship.ahead, 30.0)
            self.events.append(("unclamped", f.last, m.name))
            return
        for f in mine:
            if f.mode != "fight" and f.calm > 4 and not f.empty and \
                    size(self.space.look(m.ship.at, f.ship.at)) < 260 + size(f.slot):
                self.movers.pop(f.id)
                self.target = None if self.target == f.id else self.target
                m.rack[f.berth] = (f.kind, f.style, f.seed)

    def _caught(self, m, side):
        """For _dies: a pirate that the police beat isn't always blown up. Whether it's in their clamps instead."""
        if m.side != "reavers" or m.spec["size"] != "S" or m.host >= 0 or m.craft or side in ("you", "reavers"):
            return False
        for o in self.movers.values():
            if o.law and o.kind == POCKET and o.side == side and len(o.rack) > CELL and o.rack[CELL] is None and \
                    not o.empty and size(self.space.look(o.ship.at, m.ship.at)) < NEAR:
                if self.rng.random() >= CAUGHT:
                    return False
                o.rack[CELL] = (m.kind, self.style_of(m)[0], m.seed)
                a = self.u.agents.get(o.agent)
                if a is not None:
                    a.plan["held"] = m.kind
                self._struck_off(m, side)
                self.say(o.name, "Got one!")
                self.events.append(("caught", self.rel(m.ship.at), o.name, m.kind))
                return True
        return False

    def _spills(self, m):
        """For _dies: what a pocket carrier was holding for somebody drifts off."""
        if m.kind == POCKET and m.law and len(m.rack) > CELL and m.rack[CELL]:
            kind, style, seed = m.rack[CELL]
            o = self._empty(kind, "reavers", m.ship.at, 0.3, style=style)
            o.seed, o.ship.vel, o.ship.q = seed, mul(m.ship.vel, 0.6), m.ship.q

    # ------------------------------------------------------------------ a word with the police
    def police(self, far=TALK):
        """The police carrier near you that has a pirate's ship in her clamps, or None."""
        some = [m for m in self.movers.values() if m.law and m.kind == POCKET and not m.empty and len(m.rack) > CELL
                and m.rack[CELL] and m.mode != "fight" and size(m.last) < far and not self._foe(m)]
        return min(some, key=lambda m: size(m.last), default=None)

    def settle(self, f):
        """You pay your fine to a people, and their police leave it at that. Whether you could."""
        if not self.u.pay_fine(f):
            return False
        for m in self.movers.values():
            if m.law and m.side == f:
                m.angry = False
                if m.quarry == 0:
                    m.quarry, m.mode = -1, "follow" if m.lead else "park"
                    m.goal = m.goal or m.ship.at
        return True

    def bribe_price(self, m, share=1.0):
        from .universe import SHIPS
        return round(SHIPS[m.rack[CELL][0]][1] * ASKS * share, -2)

    def bribe_chance(self, m, share=1.0):
        """0 to 1. share: of what they'd usually take."""
        from .universe import FACTIONS
        f = FACTIONS[m.side]
        return max(0.05, min(0.95, 0.5 + 0.3 * (f["trade"] - 0.9) - 0.25 * f["warlike"] + 0.25 * self.u.regard(m.side) +
                             0.45 * (share - 1.0)))

    def bribe(self, m, share=1.0):
        """You offer her captain money for the pirate's ship: it's yours, as it is; or that was a crime. Gives the
        Craft, "" if they wouldn't hear of it, or None if there's nothing to be had or no money to offer."""
        u = self.u
        if m.id not in self.movers or not m.law or len(m.rack) <= CELL or not m.rack[CELL] or self._foe(m) or \
                size(m.last) > TALK * 1.5:
            return None
        price = self.bribe_price(m, share)
        if u.you.money < price:
            return None
        if self.rng.random() >= self.bribe_chance(m, share):
            kind = m.rack[CELL][0]
            u.crime(m.side, FINES[ds.spec_of(kind)["size"]])
            u.liked(m.side, -0.08)
            m.angry = True
            self.say(m.name, self.rng.choice(["You're recorded. Hold where you are.",
                                              "Wrong ship, wrong day. Heave to.",
                                              "Did you hear that, Control? So did I."]))
            self.events.append(("crime", m.side))
            return ""
        kind, style, seed = m.rack[CELL]
        u.you.money -= price
        m.rack[CELL] = None
        a = u.agents.get(m.agent)
        if a is not None:
            a.plan["held"] = ""
        c = u.claim(kind, style, seed, self.rng.uniform(0.25, 0.45))
        p, q = hold_of(CELL)
        out = self.space.move(m.ship.at, ds.qturn(m.ship.q, mul(p, 3.0)))
        self._join(c, out, ds.qmul(m.ship.q, q), m.ship.vel)
        self._form_up()
        self.say(m.name, self.rng.choice(["It fell off. These clamps, you know.", "What ship? I don't see a ship.",
                                          "Paperwork's a terrible thing to lose."]))
        self.events.append(("bribed", c.name, c.kind))
        u.note("bribe", kind)
        return c


__all__ = ["ALL", "CELL", "DRONE", "FREIGHT", "JOBS", "MINERS", "POCKET", "REBUILT", "SALVAGERS", "WORKS", "Workers",
           "Workings", "digs", "dock_of", "fits_dock", "hold_of", "kind_of", "salvages"]
