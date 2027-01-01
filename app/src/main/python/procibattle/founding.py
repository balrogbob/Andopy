"""Building stations, and losing them, for procibattle.universe and procibattle.skirmish.

A construction ship (the "constructor" class) builds a station where she is, out of what's in her hold: construction
supplies, manufacturing supplies and energy modules (see PLANS). It takes minutes, and stops when anything runs out;
her engineers and construction drones hurry it along.

    u.may_found(c, "port")                 # "" when it could be, or why not
    p = u.found(c, "factory", at, makes=["food", "energy"], name="Lantern Works")    # a site: p.kind == "site"
    u.order(c, "build")                    # she sees to it herself, and fetches what she runs out of
    u.salvage(c, ruin)                     # a ruin, built up again for less

A station that's shot to pieces is a ruin: a Place still, of the kind "ruin", and `was` says of which kind. Every people
has a construction ship at least, which builds its ruins up again, and builds in systems it has taken.

Ships are built aboard too, out of the same supplies: small and medium ones and drones by a construction ship, small
ones and drones by a carrier, drones by any other capital ship. Those that carry cargo for a living can put a drone
together as well, one an hour.

    u.may_make(c, "fighter")               # "" when she could, or why not; u.can_make(c): all that she ever could
    u.make(c, "fighter")                   # the new Craft, or True for a drone

Founders is what a Universe has of it, and Sites what a Scene has. Standard library only."""
import math
import random

from . import anchorage, arcology, deepspace as ds, features, holdings, hollow, workships
from .deepspace import add, size
from .names import Names

BUILDER = "constructor"
# tonnes of (construction, manufacture, energy), and seconds, with nobody aboard to help
PLANS = {
    "outpost": (240, 120, 80, 150), "refinery": (520, 260, 160, 240), "factory": (640, 320, 320, 270),
    "port": (900, 460, 220, 330), "yard": (1250, 700, 260, 400), "citadel": (2500, 1400, 500, 600),
    "genome": arcology.PLAN
}
WORD = {
    "port": "Port", "yard": "Yards", "refinery": "Refinery", "outpost": "Station", "citadel": "Citadel",
    "factory": "Works", "genome": "Arcology",
    anchorage.KIND: "Station"
}
REUSED = 0.4  # how much of a ruin will still do
NEAR = 20000.0  # how close she stays to what she's building (m)
CLEAR = 40000.0  # how far a station keeps from anything else that's there (m)
HIGH = 1.0e6  # and how high over a world (m, on the chart)
MOST = 10  # stations to a system
WELCOME = 0.1  # what a people has to think of you before you may build in its space
FEW = {"capital": 4, "taken": 3, "": 2}  # with fewer stations than this in a system, its people build another
HAULERS = ("courier", *workships.FREIGHT, *workships.SALVAGERS)  # they can make a drone
HOUR = 3600.0  # seconds, but no more than one in this time
HURRY = 0.5, 0.04, 0.6  # quicker by: the best engineers, each construction drone, and drones at most


def needs(kind, share=1.0):
    """What (a share of) a station takes: tonnes of each."""
    if kind == anchorage.KIND:
        return {g: anchorage.PARTS["dock"][g] * share for g in ("construction", "manufacture", "energy")}
    return {g: n * share for g, n in zip(("construction", "manufacture", "energy"), PLANS.get(kind) or
                                         holdings.OUTWORKS[kind])}


class Founders:
    """The part of a Universe that has to do with it."""

    # ------------------------------------------------------------------ yours
    def may_found(self, c, kind=None, at=None):
        """Why a ship can't build a station (at a place on the chart; None: where she is), or "" if she can."""
        if c is None or c.kind != BUILDER:
            return "That takes a construction ship"
        if c.place:
            return "She's docked"
        if kind is not None and kind not in PLANS and kind not in holdings.OUTWORKS:
            return "Nobody knows how"
        if kind == arcology.KIND and not self.knows_genome():
            return "Nobody but Genome Corp ever knew how"
        return self.no_room(c.system, kind, at or c.at)

    def no_room(self, system, kind=None, at=None):
        """Why nothing of yours can be built in a system (at a place on the chart), or ""."""
        if not self.allows(what := "outworks" if kind in holdings.OUTWORKS else "building"):
            return features.SAYS[what]
        from .universe import FACTIONS
        s, small = self.systems[system], kind in holdings.OUTWORKS
        if s.owner not in ("", "you") and not self.hostile("you", s.owner) and self.regard(s.owner) < WELCOME:
            return f"{FACTIONS[s.owner]['name']} won't have strangers building here"
        spots = self.spots(s.id)
        if small and sum((p.was or p.kind) in holdings.OUTWORKS for p in spots) >= holdings.MOST_OUT:
            return "There's enough of that here"
        if not small and sum(p.dock or p.kind == "site" and p.was in (*PLANS, anchorage.KIND) for p in spots) >= (
                hollow.ROOM if s.inside else MOST):
            return "There are enough stations here"
        for p in spots if at is not None else ():
            if small or (p.was or p.kind) in holdings.OUTWORKS:
                if math.dist(p.at, at) < holdings.APART:
                    return f"Too near {p.name}"
            elif math.dist(p.at, at) < CLEAR * (2.0 if p.kind == "belt" else 1.0):
                return f"Too near {p.name}: {CLEAR * (2.0 if p.kind == 'belt' else 1.0) / 1000:.0f} km at least"
        for b in s.bodies if at is not None and not small else ():
            if math.dist(b["at"], at) < b["true"] / ds.SHRINK + HIGH:
                return f"Too low over {b['name']}"
        return ""

    def found(self, c, kind, at=None, name="", makes=()):
        """The first beams of a station of yours: its Place, or None."""
        at = tuple(at or c.at)
        if self.may_found(c, kind, at):
            return None
        s = self.systems[c.system]
        p = self._site(s, kind, "you", at, name, makes)
        p.known = True
        c.builds = p.id
        self.say(f"Work has begun on {p.name}.")
        return p

    def salvage(self, c, p):
        """Has a ship build up a ruin, for you, or go on with a site of yours. Whether she will."""
        if c is None or c.kind != BUILDER or p.kind not in ("ruin", "site") or p.system != c.system or \
                p.kind == "site" and p.owner != "you":
            return False
        if p.kind == "ruin":
            self._clear(p, "you")
        c.builds = p.id
        return True

    def lacks(self, p, cargo):
        """What's still to come before a site can be finished: tonnes of each, beyond what a hold has."""
        need = needs(p.was, 1.0 - p.built) if p.kind == "site" else {}
        if p.kind == "site" and p.was == anchorage.KIND:
            need = self.cost_of_part(anchorage.parts_of(p)[0].kind, 1.0 - p.built)
        return {g: n - cargo.get(g, 0.0) for g, n in need.items() if n - cargo.get(g, 0.0) > 0.01}

    def hurry(self, c):
        """How much quicker a ship of yours builds than one with nobody aboard."""
        drones = min(HURRY[2], HURRY[1] * c.drones.get("construction drone", 0))
        return 1.0 + HURRY[0] * c.skill("engineer") + drones + 0.1 * self.you.tech.get("building", 0)

    # ------------------------------------------------------------------ what's built aboard
    def can_make(self, c):
        """The classes, and drones, a ship has the room and the tools to build."""
        from .universe import DRONES
        size, carrier = ds.spec_of(c.kind)["size"], ds.base(c.kind) in ("carrier", "supercarrier")
        sizes = "SM" if c.kind == BUILDER else "S" if carrier else ""
        ships = [d["kind"] for d in self.you.designs if ds.CLASSES[d["kind"]]["size"] in sizes] if sizes else []
        ships = sorted(set(ships), key=lambda k: ds.CLASSES[k]["mass"])
        some = [k for k in DRONES if k != workships.DRONE or workships.salvages(c.kind)]
        return ships + (some if size in ("XL", "XXL") or ds.base(c.kind) in HAULERS else [])

    def wait_to_make(self, c):
        """Seconds until a ship can build another drone."""
        return max(0.0, c.made + HOUR - self.time) if ds.base(c.kind) in HAULERS else 0.0

    def may_make(self, c, kind):
        """Why a ship can't build something just now, or ""."""
        from .universe import DRONES, GOODS
        if kind not in self.can_make(c) or c.hired:
            return "She can't build that"
        if c.agent:
            return "She's away"
        if kind in DRONES:
            if sum(c.drones.values()) >= c.bays:
                return "Her bays are full"
            if self.wait_to_make(c) > 0:
                return f"Another in {math.ceil(self.wait_to_make(c) / 60)} minutes"
        elif c.kind != BUILDER and self.hangar(c)[0] >= self.hangar(c)[1]:
            return "Her hangar is full"
        lack = {g: math.ceil(n - c.cargo.get(g, 0.0)) for g, n in self.to_build(kind).items()
                if n > c.cargo.get(g, 0.0) + 1e-6}
        return "Short of " + " and ".join(f"{n} t {GOODS[g][0].lower()}" for g, n in lack.items()) if lack else ""

    def make(self, c, kind):
        """Builds something aboard a ship, out of her hold: the new Craft (in her hangar, or beside her), True for a
        drone, or None."""
        from .universe import DRONES, Craft
        if self.may_make(c, kind):
            return None
        for g, n in self.to_build(kind).items():
            c.cargo[g] -= n
            if c.cargo[g] < 0.01:
                del c.cargo[g]
        if kind in DRONES:
            self._new_drone(c, kind)
            c.made = self.time
            self.note("made", kind)
            return True
        i, self.next = self.next, self.next + 1
        d = self.design(kind, c.style) or self.design(kind)
        o = Craft(i, kind, d["style"], Names(self.rng.randrange(1 << 30), "grand").word(), c.system, c.place, c.at,
                  paint=c.paint, order="stay" if c.place else "follow")
        self.you.ships.append(o)
        if self.hangar(c)[1]:
            self.stow(o, c)
        self.note("made", kind)
        return o

    # ------------------------------------------------------------------ anybody's
    def _site(self, s, kind, owner, at, name="", makes=()):
        from .universe import FACTIONS, MOST_LINES
        if not name:
            nm = self._namer()(FACTIONS[owner]["names"])
            name = f"Port {nm}" if kind == "port" else f"{nm} {WORD.get(kind) or holdings.OUTWORKS[kind][5].lower()}"
        i = min(range(len(s.bodies)), key=lambda i: math.dist(s.bodies[i]["at"], at)) if s.bodies else -1
        p = self._place(s, "site", name, at, owner, i, was=kind, built=0.0)
        p.works = [["line_" + g, 0.0, ""] for g in makes[:MOST_LINES]] if kind == "factory" else []
        return p

    def _clear(self, p, owner):
        """A ruin becomes a site."""
        p.kind, p.owner, p.style, p.built = "site", owner, "", REUSED
        if p.was == anchorage.KIND:
            self._anchor_falls(p, REUSED)

    def raise_site(self, p, cargo, dt, quick=1.0):
        """Some seconds' work on a site, out of a hold: whether there was anything to do it with."""
        if p.kind != "site":
            return False
        if p.was == anchorage.KIND:
            return self.raise_part(p, [cargo], dt, quick)
        k = min(dt / self.plan_of(p.was)[3] * quick * self.peace(p), 1.0 - p.built)
        need = needs(p.was)
        most = min(cargo.get(g, 0.0) / n for g, n in need.items())
        if most < k and most < 1e-4:
            return False
        k = min(k, most)
        for g, n in need.items():
            cargo[g] -= n * k
            if cargo[g] < 0.01:
                del cargo[g]
        p.built += k
        if p.built > 0.9995:
            self._opens(p)
        return True

    def _opens(self, p):
        """A station's finished."""
        p.kind, p.was, p.built, p.hull = p.was, "", 1.0, 1.0
        self._fit_out(p)
        if p.owner == "you" and p.kind not in holdings.OUTWORKS:
            for g in p.stock:
                p.stock[g] = p.room[g] * 0.1 if g in ("energy", "food", "water") else 0.0
            self.note("built", p.kind)
        done = "done" if p.kind in holdings.OUTWORKS else "open"
        if p.owner != "reavers":
            self.say(f"{p.name} is {done}, in {self.systems[p.system].name}.")

    def ruin(self, p, by=""):
        """A station's destroyed. by: whose doing it was ("you", a people)."""
        from .universe import FACTIONS, PEOPLES
        if not p.dock or self.you.place == p.id:
            return False
        old = p.owner
        p.style, p.was, p.kind, p.owner = p.looks, p.kind, "ruin", ""
        p.built, p.hull, p.works, p.wants, p.stock, p.room = REUSED, 0.0, [], [], {}, {}
        self.boards.pop(p.id, None)
        for j in list(self.you.jobs):
            g = j["goal"]
            if j["from"] == p.id or g["type"] in ("visit", "bring") and str(g["key"]).split(":")[0] == p.id:
                self.drop(j, f"{p.name} is gone")
                self.liked(j["owner"], 0.03)  # (nobody blames you for that)
        for c in self.you.ships:
            if c.place == p.id:  # (they got out)
                c.place, c.at = "", p.at
        if by == "you":
            self.liked(old, -0.5)
        elif by in PEOPLES and old in PEOPLES:
            self._shift(by, old, -0.05)
        who = "you" if by == "you" else FACTIONS[by]["name"] if by in FACTIONS else ""
        self.say(f"{p.name}, in {self.systems[p.system].name}, is destroyed" + (f" by {who}." if who else "."))
        return True

    def _shelled(self, p, who, dt):
        """A fleet's at a station whose guns are silent."""
        f = next((a.faction for a in who if a.job == "fleet" and self.hostile(p.owner, a.faction)), None)
        s = self.systems[p.system]
        if f and p.owner == "you" and s.owner == f:  # (it was theirs: they'd sooner have it back)
            if self.you.place != p.id and self.rng.random() < dt / 300.0:
                self._taken_back(p, f)
            return
        if f and s.id != self.you.system and s.id not in self.capital.values() and \
                sum(q.dock for q in self.spots(s.id)) > 1 and self.rng.random() < dt / 300.0:
            self.ruin(p, f)

    # ------------------------------------------------------------------ the ships that build
    def _builders(self, s, jobs, at):
        """Every people has one."""
        if self.capital.get(s.owner) == s.id and "build" not in jobs and self.rng.random() < 0.4:
            self._new("build", s.owner, [BUILDER], at, plan={"home": s.id})
            return True
        return False

    def _next_site(self, a):
        """What a people's construction ship should see to."""
        busy = {b.plan.get("site") for b in self.agents.values() if b.job == "build" and b is not a}
        mine = [s for s in self.systems if s.owner == a.faction]
        for kind in ("site", "ruin"):
            for s in mine:
                for p in self.spots(s.id, kind):
                    if p.id not in busy and (kind == "ruin" and p.was in PLANS and p.was != arcology.KIND or
                                             p.owner == a.faction):
                        return p
        if not self.politics or a.faction == "you" or self.rng.random() > 0.25:  # (yours are built where you say)
            return None
        for s in mine:
            n = sum(p.dock or p.kind == "site" for p in self.spots(s.id))
            why = "capital" if s.id in self.capital.values() else "taken" if s.taken else ""
            if s.bodies and n < FEW[why] and (self.grows or s.taken):  # (a universe made by hand stays as it is)
                have = {p.kind for q in mine for p in self.spots(q.id)}
                kind = next((k for k in ("yard", "port", "factory", "refinery") if k not in have), None) or \
                    self.rng.choice(["outpost", "refinery", "port", "factory"])
                lines = ["construction", "manufacture", "energy", self.rng.choice(["food", "parts", "plates"])]
                p = self._site(s, kind, a.faction, self._berth_for(s), makes=lines)
                p.known = s.seen
                return p
        return None

    def _berth_for(self, s):
        """Room for a station in a system, over one of its worlds."""
        r = self.rng
        for _ in range(40):
            b = r.choice(s.bodies)
            w = ds.unit((r.uniform(-1, 1), r.uniform(-0.3, 0.3), r.uniform(-1, 1)))
            at = add(b["at"], w, b["true"] / ds.SHRINK + r.uniform(1.2e6, 3.4e6))
            if all(math.dist(at, p.at) > 2 * CLEAR for p in self.spots(s.id)):
                break
        return at

    def _job_build(self, a):
        """A construction ship's: to the site with what it takes, and more when that's used up."""
        c = self.craft(a.own) if a.own else None
        side = "you" if a.own else a.faction
        p = self.places.get(c.builds if c is not None else a.plan.get("site", ""))
        if p is None or p.kind not in ("site", "ruin") or p.kind == "site" and p.owner != side:
            if c is not None:
                p = self.next_work(c)
                c.builds = p.id if p is not None else ""
                if p is None:
                    a.job, c.order = "wait", "stay"
                    self._berth(a)
                    self.settle(c)
                return self._wait(a, 5.0)
            p = self._next_site(a)
            a.plan["site"] = p.id if p is not None else ""
            if p is None:
                home = self.capital.get(a.faction)
                spots = self.spots(home, "yard", "port", "citadel") if home is not None else []
                if spots and a.here not in [q.id for q in spots]:
                    self._send(a, spots[0].id)
                return self._wait(a, 90.0)
        share = 1.0 - (REUSED if p.kind == "ruin" else p.built)
        need = needs(p.was, share)
        lack = {g: n - a.cargo.get(g, 0.0) for g, n in need.items() if n - a.cargo.get(g, 0.0) > 0.01}
        here = self.places[a.here]
        if here is p:
            if p.kind == "ruin":
                self._clear(p, side)
            if self.raise_site(p, a.cargo, 10.0, self.hurry(c) if c is not None else 1.25):
                return self._wait(a, 10.0)
        elif here.market and lack:
            self._stock_up(a, here, lack, side)
            lack = {g: n - a.cargo.get(g, 0.0) for g, n in need.items() if n - a.cargo.get(g, 0.0) > 0.01}
        if all(a.cargo.get(g, 0.0) >= min(n * 0.999, max(8.0, n * 0.4)) for g, n in need.items()):
            self._send(a, p.id)
            return self._wait(a, 5.0)
        best = [(sum(min(n, q.stock.get(g, 0.0) * 0.9) for g, n in lack.items()), -i, q)
                for i, q in enumerate(self.markets(a.system, 4, side)) if q is not here
                and (side == "you" or q.owner == side)]
        best = max((e for e in best if e[0] >= min(20.0, sum(lack.values()) * 0.5)), default=None,
                   key=lambda e: min(e[0], 400.0) + e[1] * 25.0)
        if best is None:
            return self._wait(a, 60.0)
        self._send(a, best[2].id)
        self._wait(a, 15.0)

    def _stock_up(self, a, p, lack, side):
        """What a place can spare of it: a people's own give it, and you pay."""
        for g, n in lack.items():
            n = min(n, p.stock.get(g, 0.0) * 0.9, a.hold - sum(a.cargo.values()))
            if n < 1:
                continue
            if side == "you" and p.owner != "you":
                n, _ = self.take_on(p, g, n)
            else:
                p.stock[g] -= n
            if n > 0:
                a.cargo[g] = a.cargo.get(g, 0.0) + n


class Sites:
    """The part of a Scene that has to do with it."""

    def builder(self):
        """The construction ship that's here to do as you say: yours to fly, or one that follows you. Or None."""
        if self.u.ship.kind == BUILDER:
            return self.u.ship
        near = [(size(m.last), m) for m in self.movers.values() if m.craft and m.kind == BUILDER]
        return self.u.craft(min(near, key=lambda e: e[0])[1].craft) if near else None

    def ground_for(self, kind):
        """Where a station would go: ahead of you, clear of everybody."""
        long = ds.FORTS[kind]["long"] if kind in ds.FORTS else holdings.OUTWORKS[kind][4]
        far = long * 0.8 + self.ship.spec["long"] + 400.0
        return self.space.move(self.ship.at, ds.mul(self.ship.ahead, far))

    def may_build(self, kind=None):
        """Why nothing can be built here, or ""."""
        c = self.builder()
        if c is None:
            return "That takes a construction ship, with you"
        if self.docked or self.ship.stride:
            return "Not from here"
        if self.ship.body is not None and self.ship.height < 2.0e5:
            return "Too low"
        return self.u.may_found(c, kind, self.ground_for(kind or "outpost"))

    def build(self, kind, name="", makes=()):
        """Begins a station ahead of you: its Place, or None."""
        if self.may_build(kind):
            return None
        c = self.builder()
        p = self.u.found(c, kind, self.ground_for(kind), name, makes)
        self._sent(c, p)
        return p

    def make(self, c, kind):
        """Builds something aboard one of your ships (Universe.make), and has it fly with you."""
        got = self.u.make(c, kind)
        if got and got is not True and not got.aboard and not got.place and not self.docked:
            host = next((m for m in self.movers.values() if m.craft == c.id), None)
            at, long = (host.ship.at, host.long) if host is not None else (self.ship.at, self.ship.spec["long"])
            m = self._join(got)
            self._form_up()
            m.ship.at = self.space.move(at, (0.0, -long * 0.2 - m.long * 2, 0.0))
        return got

    def rebuild(self, p):
        """Has the construction ship see to a ruin, or a site of yours, that's near."""
        c = self.builder()
        if c is None or size(self.rel(p.at)) > 3 * NEAR or not self.u.salvage(c, p):
            return False
        self._sent(c, p)
        return True

    def _sent(self, c, p):
        self.near = [p] + [q for q in self.near if q is not p]
        if c is not self.u.ship:
            self.u.order(c, "build")

    def ruin_near(self):
        """The nearest ruin, or site of yours that nobody's at, that a construction ship could see to."""
        if self.builder() is None:
            return None
        busy = {c.builds for c in self.u.you.ships if c.builds}
        near = [(size(self.rel(p.at)), p) for p in self.near
                if p.kind == "ruin" or p.kind == "site" and p.owner == "you" and p.id not in busy]
        far, p = min(near, default=(1e9, None), key=lambda e: e[0])
        return p if far < 3 * NEAR else None

    def _sites(self, dt):
        """You're building, if it's a construction ship you fly. (And what's by a battle suffers for it.)"""
        if self.combat > 5.0:
            for p in self.near:
                if (p.dock or p.kind in ("site", "town")) and size(self.rel(p.at)) < 4.0e4:
                    self.u.fought(p, dt / 90.0)
        c = self.u.ship
        p = self.u.places.get(c.builds) if c.builds else None
        self.building = ""
        if p is None:
            return
        if p.kind != "site" or p.owner != "you":
            c.builds = ""
            return
        if p.system != self.u.you.system or self.ship.stride or size(self.rel(p.at)) > NEAR:
            self.building = "far"
        elif self.u.raise_site(p, c.cargo, dt, self.u.hurry(c)):
            self.building = "on"
            if p.kind != "site":
                c.builds, self.building = "", ""
                self.events.append(("built", p.name, p.id))
        else:
            self.building = "short"

    def _ruined(self, m, side):
        """A station goes up."""
        p, r = self.u.places[m.fort], random.Random(m.id)
        left = sorted(p.stock.items(), key=lambda e: -e[1])[:6]
        for i in range(5):
            out = (r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1))
            self.events.append(("boom", add(self.rel(p.at), out, m.long * 0.3 * (i > 0)), m.long * r.uniform(0.3, 0.8)))
        for g, n in left:
            if n >= 2:
                way = ds.unit((r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1)))
                at = self.space.move(p.at, ds.mul(way, m.long * 0.4))
                self.drop(at, ds.mul(way, 60.0), g, max(1, round(min(80, n * 0.2))))
        self.u.ruin(p, side)
        self.events.append(("ruined", p.name, p.id))


__all__ = ["BUILDER", "Founders", "MOST", "PLANS", "REUSED", "Sites", "needs"]
