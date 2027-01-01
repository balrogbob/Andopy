"""All that's yours, from one end of the galaxy to the other, for procibattle.universe and procibattle.skirmish: what
belongs to what, orders to ships that are nowhere near, pods that carry you and your people about, and the small things
that watch and guard a system.

    for o in u.holdings(kind="war", text="ghost", sort="far"): ...    # Owns: .what, .it, .under (more of them), .hit
    u.doing(c)                                  # "Trading: on her way to Port Ansel"
    u.send(c, place, then="patrol")             # off she goes, however far it is, and then does that
    c.habit = "trade"                           # what she goes back to when she's nothing else to do
    u.transfer(hands, a, b)                     # by pod, from a ship or a station to another
    u.hire_from(place, hand, c)                 # and so do those who sign on
    u.commission("platform", system, by=place)  # a construction ship of yours sees to it
    u.set_lines(factory, ["food", "energy"])
    scene.change(c)                             # you go yourself, and fly her

Pods are far too quick to be shot at, and always arrive. A scout or an interceptor has no room for one; a harbour has
them for whoever asks.

OUTWORKS are built like stations, for less, beside something: a survey satellite tells you all that goes on in its
system, mines and a defence platform hurt whoever's no friend of yours and comes near. Holdings is what a Universe has
of it, and Outworks what a Scene has. Standard library only."""
import math
import random
from dataclasses import asdict, dataclass, field, replace

from . import anchorage, arcology, crew, deepspace as ds, strongholds
from .deepspace import add, size

# tonnes of (construction, manufacture, energy), seconds, how wide (m), and what it's called
OUTWORKS = {
    "satellite": (18, 14, 8, 40, 16, "Survey satellite"), "mines": (40, 36, 20, 70, 900, "Minefield"),
    "platform": (170, 90, 70, 120, 74, "Defence platform")
}
MOST_OUT = 12  # of them to a system
APART = 2500.0  # metres between them, and from whatever they're beside
BESIDE = 5200.0  # how far from it they're put
NO_POD = ("scout", "interceptor", "suit", "boarding pod")
POD = 12.0, 8.0  # seconds a pod takes, and for each gate on its way
POSTED = 60  # people a station of yours has beds for
REACH = 9000.0  # how far a platform's guns carry
FIELD = 1500.0  # how near its middle mines are
MINES = 24  # to a field
WARN = 150.0  # seconds before a satellite speaks up again
HABITS = {
    "stay": "Wait in harbour", "follow": "Come to me", "trade": "Trade", "mine": "Mine", "patrol": "Patrol there",
    "scout": "Scout"
}
WAR = ("interceptor", "fighter", "bomber", "corvette", "gunship", "frigate", "destroyer", "cruiser", "battleship",
       "dreadnought", "carrier", "supercarrier", "marauder",
       "colossus", "chimera")


@dataclass
class Own:
    """Something of yours, and what goes with it."""
    what: str  # ship, place
    it: object  # a Craft or a Place
    system: int
    under: list = field(default_factory=list)
    hit: bool = True  # it's what was asked for (or else something under it is)


class Holdings:
    """The part of a Universe that has to do with it."""

    # ------------------------------------------------------------------ what there is
    def system_of(self, c):
        a = self.agents.get(c.agent) if c.agent else None
        return a.system if a is not None else c.system

    def holdings(self, system=None, kind="", text="", sort="name"):
        """Everything that's yours as a tree: stations, with the ships that belong to them; wings under whoever leads
        them; ships aboard others under those. system: only what's there. kind: "" for all, or ships, war, work,
        stations, sites, outworks. sort: name, class, far, hull or doing. Whatever's asked for has its `hit` set."""
        flown = self.you.ship
        own = {c.id: Own("ship", c, self.system_of(c)) for c in self.you.ships if c.kind != "boarding pod"}
        spots = {p.id: Own("place", p, p.system) for p in self.places.values()
                 if p.owner == "you" and (p.dock or p.kind == "site" or p.kind in OUTWORKS or
                                           strongholds.is_one(p))}
        lead = {}
        for w, ships in self.wings().items():
            if w:
                some = [c for c in ships if not c.aboard]
                if some:
                    lead[w] = some[0].id
        top = []
        for c in self.you.ships:
            o = own.get(c.id)
            if o is None:
                continue
            if c.aboard in own:
                own[c.aboard].under.append(o)
            elif c.wing and lead.get(c.wing) not in (None, c.id) and c.id != flown:
                own[lead[c.wing]].under.append(o)
            elif c.base in spots:
                spots[c.base].under.append(o)
            elif c.place in spots and c.id != flown:
                spots[c.place].under.append(o)
            else:
                top.append(o)
        text = text.strip().lower()

        def hit(o):
            it = o.it
            if system is not None and o.system != system:
                return False
            if o.what == "place":
                if not {"": True, "stations": it.dock or strongholds.is_one(it), "sites": it.kind == "site",
                        "outworks": (it.was or it.kind) in OUTWORKS}.get(kind, False):
                    return False
            else:
                base = ds.base(it.kind)
                if kind in ("stations", "sites", "outworks") or kind == "war" and base not in WAR or \
                        kind == "work" and base in WAR:
                    return False
            words = f"{it.name} {it.was or it.kind if o.what == 'place' else ds.called(it.kind)} " \
                    f"{self.systems[o.system].name}"
            if o.what == "ship":
                words += " " + " ".join(h.name for h in it.crew if h.job == "pilot")
            return text in words.lower()

        far = {s.id: len(self.route(self.you.system, s.id) or range(99)) for s in self.systems} if sort == "far" else {}

        def key(o):
            it, ship = o.it, o.what == "ship"
            first = {"name": 0, "far": far.get(o.system, 0), "hull": it.hull if ship or it.kind != "site" else it.built,
                     "class": -(ds.spec_of(it.kind)["long"] if ship else 1e5),
                     "doing": self.doing(it) if ship else ""}[sort]
            return first, ship, it.name

        def sift(some):
            out = []
            for o in some:
                o.under = sift(o.under)
                o.hit = hit(o)
                if o.hit or o.under:
                    out.append(o)
            return sorted(out, key=key)

        return sift(list(spots.values()) + top)

    def machines(self, system=None, text=""):
        """[(a mech of yours, which system it's in, where in a few words)], by name."""
        out = []
        for q in self.mechs:
            c = self.craft(q["ship"]) if q["ship"] else None
            if q.get("craft") or c is None and not q["at"]:  # (that one's a ship)
                continue
            s = self.system_of(c) if c is not None else q["at"][0]
            where = f"aboard the {c.name}" if c is not None else f"on {self.systems[s].bodies[q['at'][1]]['name']}"
            if system in (None, s) and text.strip().lower() in f"{q['name']} {q['kind']} {where} " \
                    f"{self.systems[s].name}".lower():
                out.append((q, s, where))
        return sorted(out, key=lambda o: o[0]["name"])

    def doing(self, c):
        """What a ship of yours is about, in a few words."""
        if c.id == self.you.ship:
            return "You fly her"
        host = self.craft(c.aboard) if c.aboard else None
        if host is not None:
            return f"Aboard the {host.name}"
        a = self.agents.get(c.agent) if c.agent else None
        if a is None:
            if c.order == "follow" and c.system == self.you.system:
                return "With you"
            return f"In harbour at {self.places[c.place].name}" if c.place in self.places else "Waiting"
        word = {
            "trade": "Trading", "mine": "Mining", "patrol": "On patrol", "scout": "Scouting", "explore": "Exploring",
            "build": "Building", "come": "Coming to you", "go": "Under way", "wait": "Going in"
        }.get(a.job, "Busy")
        if a.job == "build" and c.builds in self.places:
            word += " " + self.places[c.builds].name
        end = self.places.get(a.goal or a.to)
        if a.to and end is not None:
            word += f": on her way to {end.name}"
            if end.system != a.system:
                word += f", {self.systems[end.system].name}"
        elif a.job in ("trade", "mine", "wait"):
            word += f": at {self.places[a.here].name}"
        return word

    # ------------------------------------------------------------------ orders, however far off they are
    def send(self, c, place, then="stay"):
        """Off to a place, to do something there: "stay" (in harbour, or by it), "patrol" its system, "trade" or "mine"
        from there. Whether she goes."""
        p = self.places.get(place)
        if p is None or c.id == self.you.ship or c.hired or then == "patrol" and not self.piloted(c) or \
                then in ("trade", "mine") and c.room < 10 or then not in ("stay", "patrol", "trade", "mine"):
            return False
        if c.aboard and not c.place:
            return False
        if p.system != self.system_of(c) and not self.route(self.system_of(c), p.system, "you"):
            return False
        if not self.order(c, "go"):
            return False
        a = self.agents[c.agent]
        a.plan.update(aim=p.id, then=then, until=0.0)
        a.goal = a.to = ""
        self._send(a, p.id)
        return True

    def order_wing(self, wing, what, place=None):
        """The same order to every ship of a wing: how many took it. what: as order(), or "go" to a place."""
        some = [c for c in self.you.ships if c.wing == wing and c.id != self.you.ship and not c.aboard]
        return sum(bool(self.send(c, place) if what == "go" else self.order(c, what)) for c in some)

    def settle(self, c):
        """She's nothing to do, and does what she does then. Whether that's anything."""
        what = c.habit or self.you.more.get("habit", "")
        return bool(what and what != "stay" and c.id != self.you.ship and self.order(c, what))

    def _job_go(self, a):
        c, p = self.craft(a.own), self.places.get(a.plan.get("aim", ""))
        if c is None or p is None:
            return self._berth(a)
        if a.here != p.id:
            if not self._send(a, p.id):
                self.say(f"The {a.name} can't get to {p.name}.")
                c.order = "stay"
                return self._berth(a)
            return self._wait(a, 5.0)
        then = a.plan.get("then", "stay")
        a.plan["home"], a.plan["until"] = a.system, 0.0
        self.say(f"The {a.name} is at {p.name}.")
        c.order = then
        if then == "stay":
            return self.recall(c) if p.dock and not self.hostile("you", p.owner) else self._berth(a)
        a.job = then

    def _job_come(self, a):
        """To wherever you are."""
        c = self.craft(a.own)
        if c is None:
            return self._berth(a)
        if a.system == self.you.system:
            self.recall(c)
            c.order = "follow"
            if self.you.place:
                c.place = self.you.place
                self._with_her(c)
            return self.say(f"The {c.name} is with you.")
        way = self.route(a.system, self.you.system, "you")
        if not way or not self._send(a, self.gate(way[-1], way[-2]).id):
            self.say(f"The {c.name} can't get to you.")
            c.order = "stay"
            return self._berth(a)
        self._wait(a, 3.0)

    # ------------------------------------------------------------------ pods
    def pod_time(self, a, b):
        """Seconds a pod takes from one system to another."""
        return POD[0] + POD[1] * (len(self.route(a, b) or [0]) - 1)

    def coming(self, c=None, place=None):
        """Those on their way in pods, to a ship, a place, or anywhere: [(Hand as a dict, seconds left, to)]."""
        out = []
        for q in self.you.more.get("pods", ()):
            if c is None and place is None or q["to"] == (["ship", c.id] if c is not None else ["place", place.id]):
                out += [(h, max(0.0, q["when"] - self.time), q["to"]) for h in q["hands"]]
        return out

    def posted(self, p):
        """Those who live at a station of yours: Hands."""
        return [crew.Hand(**h) for h in self.you.more.get("posted", {}).get(p.id, ())]

    def staff(self, p, job):
        """How much help they are: their levels, added up."""
        return sum(h["level"] for h in self.you.more.get("posted", {}).get(p.id, ()) if h["job"] == job)

    def beds(self, b, job="pilot"):
        """How many more would find room, those on their way counted."""
        if hasattr(b, "crew"):
            marine = job == "marine"
            return max(0, self.berths(b, job) - sum((h["job"] == "marine") == marine for h, _, _ in self.coming(b)))
        if b.owner != "you" or not b.dock:
            return 0
        return max(0, POSTED - len(self.you.more.get("posted", {}).get(b.id, ())) - len(self.coming(place=b)))

    def transfer(self, hands, a, b):
        """Some of your people go from a ship or a station to another, by pod if it isn't the same harbour: how many
        went."""
        n = 0
        if a is b or getattr(a, "hired", 0) or getattr(b, "hired", 0):
            return 0
        if hasattr(b, "crew") and b.kind in ("suit", "boarding pod"):
            return 0
        hands, go, ship = list(hands), [], hasattr(a, "crew")
        lot = None if ship else self.you.more.setdefault("posted", {}).setdefault(a.id, [])
        for h in hands:
            if self.beds(b, h.job) <= sum((g["job"] == "marine") == (h.job == "marine") or not hasattr(b, "crew")
                                          for g in go):
                continue
            if ship:
                if h not in a.crew:
                    continue
                a.crew.remove(h)
            else:
                k = next((k for k, g in enumerate(lot) if g["id"] == h.id), None)
                if k is None:
                    continue
                lot.pop(k)
            go.append(asdict(h))
            n += 1
        if go:
            self._pod(go, self._system_at(a), b, self._same(a, b))
        return n

    def _system_at(self, q):
        return self.system_of(q) if hasattr(q, "crew") else q.system

    @staticmethod
    def _same(a, b):
        """Whether two are in the same harbour, and one can walk."""
        x, y = (q.place if hasattr(q, "crew") else q.id for q in (a, b))
        return bool(x) and x == y

    def _pod(self, hands, system, b, walk=False):
        ship = hasattr(b, "crew")
        q = {"hands": hands, "to": ["ship" if ship else "place", b.id], "system": self._system_at(b),
             "when": self.time + (0.0 if walk else self.pod_time(system, self._system_at(b)))}
        if walk:
            self._lands(q)
        else:
            self.you.more.setdefault("pods", []).append(q)

    def _lands(self, q):
        """A pod's there. If what it was for isn't, they wait in a harbour near by."""
        what, i = q["to"]
        b = self.craft(i) if what == "ship" else self.places.get(i)
        if what == "ship" and b is not None:
            for h in q["hands"]:
                if self.berths(b, h["job"]):
                    b.crew.append(crew.Hand(**h))
                else:
                    self._strand([h], self.system_of(b))
        elif b is not None and b.owner == "you" and b.dock:
            self.you.more.setdefault("posted", {}).setdefault(b.id, []).extend(q["hands"])
        else:
            self._strand(q["hands"], q["system"])

    def _strand(self, hands, system):
        p = self.refuge(system)
        self.you.more.setdefault("adrift", []).append({"place": p.id, "time": self.time, "crew": hands})
        self.say(f"{len(hands)} of your people are at {p.name}, waiting for a ship.")

    def agencies(self):
        """Harbours you know that would let you sign people on, the nearest first."""
        near = [(len(self.route(self.you.system, p.system) or range(99)), p.name, p.id) for p in self.places.values()
                if p.known and (p.kind in crew.SEEKING or p.dock) and not self.hostile("you", p.owner)]
        return [self.places[i] for _, _, i in sorted(near)]

    def hire_from(self, p, h, c):
        """Signs somebody on at a harbour for a ship or a station of yours, wherever that is: they come by pod."""
        if getattr(c, "hired", 0) or not any(h.id == o.id for o in self.recruits(p)) or not self.beds(c, h.job) or \
                self.hostile("you", p.owner):
            return False
        if h.yours:
            self._back(h)
        elif not self._takes(p, h):
            return False
        i, self.next = self.next, self.next + 1
        self.note("hire", h.job)
        self._pod([asdict(replace(h, id=i, owed=0, yours=False))], p.system, c,
                  self._same(p, c))
        return True

    def hire_some(self, p, job, n, c, level=1):
        """Up to so many for a job from a harbour, the cheapest first: how many are coming."""
        some = sorted((h for h in self.recruits(p) if h.job == job and h.level >= level), key=lambda h: h.fee)
        got = 0
        for h in some:
            if got >= n or not self.hire_from(p, h, c):
                break
            got += 1
        return got

    # ------------------------------------------------------------------ you, too
    def may_change(self, c):
        """Why you can't go and fly a ship of yours, wherever she is, or ""."""
        old = self.ship
        if c is old:
            return "You're in her"
        if c.hired:
            return "She's only hired"
        if c.kind in ("suit", "boarding pod"):
            return "Nobody flies that"
        if c.aboard:
            host = self.craft(c.aboard)
            return f"She's in the {host.name}'s hangar: go there first" if host is not None else "She's stowed away"
        if ds.base(old.kind) in NO_POD and not self.you.place:
            return "There's no pod in so small a ship"
        if not self.route(self.you.system, self.system_of(c)):
            return "There's no way there"
        return ""

    def change_ship(self, c):
        """You go by pod to another ship of yours and fly her. The one you leave does as she does when she's nothing to
        do, and so do those that were with you if you go to another system. Gives the seconds it took, or None."""
        if self.may_change(c):
            return None
        old, came = self.ship, self.you.system
        long = 0.0 if self._same(old, c) else self.pod_time(came, self.system_of(c))
        old.at, old.place = tuple(self.you.at or old.at), self.you.place
        with_you = self.followers()
        self.recall(c)
        self.you.ship, c.order, c.task, c.home = c.id, "stay", "", 0
        self._change_over(old, c)
        self.you.system, self.you.place, self.you.at = c.system, c.place, c.at
        old.order = "stay"
        gone = c.system != came
        for o in [old] + with_you * gone:
            if o is c:
                continue
            o.order, o.task = "stay", ""
            if not o.hired and not self.settle(o) and not o.place:
                self.order(o, "stay")  # (into harbour)
        self._know(c.system)
        self.live.clear()
        self.step(long)
        if c.place:
            self.docked(c.place)
        self.note("pod", c.kind)
        return long

    # ------------------------------------------------------------------ work to be done
    def plan_of(self, kind):
        from .founding import PLANS
        if kind == anchorage.KIND:
            return tuple(anchorage.PARTS["dock"][k] for k in ("construction", "manufacture", "energy", "time"))
        return PLANS.get(kind) or OUTWORKS[kind]

    def workers(self):
        """Your construction ships that could be sent, the idle ones first."""
        out = [c for c in self.you.ships if c.kind == "constructor" and not c.hired and c.id != self.you.ship
               and not c.aboard]
        return sorted(out, key=lambda c: (bool(c.builds), c.id))

    def beside(self, p):
        """Room for an outwork by a place."""
        r, near = self.rng, [q.at for q in self.spots(p.system)]
        for _ in range(60):
            way = ds.unit((r.uniform(-1, 1), r.uniform(-0.5, 0.5), r.uniform(-1, 1)))
            at = add(p.at, way, (BESIDE + self.reach_of(p)) * r.uniform(1.0, 1.4))
            if all(math.dist(at, q) > APART for q in near):
                return at
        return None

    @staticmethod
    def reach_of(p):
        if anchorage.is_one(p):
            return anchorage.reach_of(p)
        long = ds.FORTS.get(p.was or p.kind)
        return long["long"] * 0.6 if long else 0.0

    def may_commission(self, kind, system, by=""):
        """Why something can't be ordered, or ""."""
        if not self.workers():
            return "That takes a construction ship, and somebody besides you to fly her"
        p = self.places.get(by)
        if kind in OUTWORKS and (p is None or p.system != system):
            return "Beside what?"
        if not self.systems[system].seen:
            return "Nobody's been there"
        if kind == arcology.KIND and not self.knows_genome():
            return "Nobody but Genome Corp ever knew how"
        return self.no_room(system, kind)

    def commission(self, kind, system, by="", c=None, name="", makes=()):
        """Orders a station (over some world of a system) or an outwork (beside a place) to be built by a construction
        ship: the one that's named, or the nearest with nothing to do. If they're all at work, the first that's done
        goes. Gives the site, or None."""
        if self.may_commission(kind, system, by):
            return None
        s = self.systems[system]
        if kind in OUTWORKS:
            at = self.beside(self.places[by])
        else:
            at = self._berth_for(s) if s.bodies else add(self.spots(system)[0].at, (0.0, 3.0e6, 2.0e6))
        if at is None or self.no_room(system, kind, at):
            return None
        near = self.places.get(by)
        if not name and kind in OUTWORKS:
            name = f"{near.name} {OUTWORKS[kind][5].lower()}"
        p = self._site(s, kind, "you", at, name, makes)
        p.known = True
        if kind in OUTWORKS:
            p.has = {"by": near.id}
        idle = [o for o in self.workers() if not o.builds]
        c = c or min(idle, key=lambda o: len(self.route(self.system_of(o), system) or range(99)), default=None)
        if c is not None:
            c.builds = p.id
            self.order(c, "build")
            self.say(f"The {c.name} is off to build {p.name}.")
        else:
            self.say(f"{p.name} is next, when a construction ship has the time.")
        return p

    def next_work(self, c):
        """A site of yours nobody's at, for a ship that's just done with another: its Place, or None."""
        busy = {o.builds for o in self.you.ships if o.builds and o is not c}
        some = [p for p in self.places.values() if p.kind == "site" and p.owner == "you" and p.id not in busy]
        at = self.system_of(c)
        return min(some, key=lambda p: len(self.route(at, p.system) or range(99)), default=None)

    def call_off(self, p):
        """A site of yours isn't wanted any more."""
        if p.kind != "site" or p.owner != "you":
            return False
        for c in self.you.ships:
            if c.builds == p.id:
                c.builds = ""
        p.kind, p.owner, p.built = "ruin", "", min(p.built, 0.4)
        return True

    def most_lines(self, p):
        """How many things a place can make at once, as its owner says."""
        from .universe import MOST_LINES
        if p.kind == anchorage.KIND:
            return anchorage.LINES * anchorage.count(p, "factory")
        return MOST_LINES if p.kind == "factory" else self.has_module(p, "factory")

    def set_lines(self, p, goods):
        """What a factory of yours makes: up to four goods. What's half done of the others is lost."""
        from .universe import WORKS
        goods = [g for g in dict.fromkeys(goods) if "line_" + g in WORKS][:self.most_lines(p)]
        if p.owner != "you" or not goods:
            return False
        old = {w[0]: w for w in p.works}
        p.works = [old.get("line_" + g, ["line_" + g, 0.0, ""]) for g in goods] + \
            [w for w in p.works if p.kind == anchorage.KIND and not w[0].startswith("line_")]
        self._stores(p)
        return True

    # ------------------------------------------------------------------ satellites, mines and platforms
    def outworks(self, system=None, kind=None):
        """Those of yours that work."""
        return [p for p in self.places.values() if p.kind in OUTWORKS and p.owner == "you"
                and (system is None or p.system == system) and (kind is None or p.kind == kind)]

    def watched(self, system):
        """Whether you know what goes on in a system now: you're there, or a ship or a satellite of yours is."""
        return system == self.you.system or bool(self.outworks(system, "satellite")) or \
            any(self.system_of(c) == system for c in self.you.ships)

    def strangers(self, system):
        """Those in a system who'd fight you."""
        return [a for a in self.agents.values() if a.system == system and not a.own and self.hostile("you", a.faction)]

    def _holdings_step(self, dt):
        """Every few seconds: pods land, satellites look about, and what's armed goes off (where you aren't)."""
        more = self.you.more
        some = more.get("pods")
        if some:
            more["pods"] = [q for q in some if q["when"] > self.time]
            for q in some:
                if q["when"] <= self.time:
                    self._lands(q)
        out = [p for p in self.outworks()]
        if not out or not self.leads:
            return
        eyes = {p.system for p in out if p.kind == "satellite"}
        warned = more.setdefault("warned", {})
        for i in eyes:
            s = self.systems[i]
            for p in self.spots(i):
                p.known = True
            foes = self.strangers(i)
            if foes and i != self.you.system and self.time - warned.get(str(i), -1e9) > WARN:
                warned[str(i)] = self.time
                n = sum(len(a.wing) for a in foes)
                self.say(f"The satellite at {s.name} sees {n} hostile ship{'s' * (n > 1)}.")
        for p in out:
            if p.kind == "satellite":
                continue
            at = p.has.get("by", "")
            for a in self.strangers(p.system):
                if a.id in self.live or at not in (a.here if not a.to else a.to, a.here):
                    continue
                if a.to and a.to == at and self.time < a.t1 - 20 or a.to and a.to != at and self.time > a.t0 + 40:
                    continue  # (it isn't there yet, or it's away again)
                hurt = dt * (45.0 if p.kind == "platform" else 30.0) / 240.0
                a.hull -= hurt / max(0.3, a.strength() / max(0.05, a.hull))
                a.plan["hit"] = "you"
                p.hull -= dt * (a.strength() / 9000.0 if p.kind == "platform" else 1.0 / MINES / 5.0)
                if a.hull <= 0:
                    self.say(f"{p.name} has destroyed {a.name}.")
                    self.lost(a, "you")
            if p.hull <= 0:
                self._spent(p)
                self.say(f"{p.name} is used up." if p.was == "mines" else f"{p.name} has been destroyed.")
            elif p.kind == "platform":
                p.hull = min(1.0, p.hull + dt / 900.0 * self.peace(p))

    @staticmethod
    def _spent(p):
        """An outwork's gone, or its mines are."""
        p.was, p.kind, p.owner, p.style, p.built, p.hull = p.kind, "ruin", "", p.looks, 0.4, 0.0


class Outworks:
    """The part of a Scene that has to do with it."""

    def _start_outworks(self):
        self._out_wait, self._late, self._arms = {}, 2.0, []

    def mines_of(self, p):
        """Where a field's mines are, from its middle: as many as are left."""
        r = random.Random(p.seed)
        way = [(r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1)) for _ in range(MINES)]
        n = math.ceil(max(0.0, p.hull if p.kind == "mines" else 0.15) * MINES)
        return [ds.mul(ds.unit(w), FIELD * (0.15 + 0.85 * (i * 0.618 % 1.0))) for i, w in enumerate(way[:n])]

    def _outworks_step(self, dt):
        """What's yours and armed looks after itself, near you."""
        u = self.u
        self._late += dt
        if self._late > 2.0:  # ships that have come to you since
            self._late = 0.0
            here = {m.craft for m in self.movers.values() if m.craft}
            new = [c for c in u.followers() if c.id not in here and not c.aboard and c.id not in self.tubes]
            for c in new:
                m = self._join(c)
                m.ship.at = self.space.move(self.ship.at, ds.qturn(self.ship.q, (0.0, 200.0, -2500.0 - 2 * m.long)))
            if new:
                self._form_up()
            self._arms = [p for p in u.outworks(u.you.system) if p.kind != "satellite"]
        for p in self._arms:
            if p.owner != "you":
                continue
            at = self.rel(p.at)
            if size(at) > 60000:
                continue
            foes = [m for m in self.movers.values() if self._foe(m) and not self.unseen(m.id) and not self._spared(m)]
            if p.kind == "platform":
                wait, load = self._out_wait.get(p.id, (0.0, 2.0))
                wait, load = wait - dt, load - dt
                if wait <= 0:
                    wait = self._turret(_Stand(ds.CLASSES["cruiser"], self.turned(p)), 6, foes, "you", -9, at)
                near = min(foes, key=lambda m: math.dist(m.last, at), default=None)
                if load <= 0 and near is not None and math.dist(near.last, at) < REACH:
                    load = 5.0
                    self._loose(near, at)
                self._out_wait[p.id] = wait, load
                continue
            for m in foes:
                if size(ds.sub(m.last, at)) > FIELD + 400 + m.long or p.kind != "mines":
                    continue
                for q in self.mines_of(p):
                    if math.dist(add(at, q), m.last) < 170.0 + m.long * 0.4:
                        self.events.append(("hit", add(at, q), 9.0, False))
                        p.hull -= 1.0 / MINES
                        self.hurt(m, 420.0, "you", -9)
                        break
                if p.hull <= 1e-6:
                    u._spent(p)
                    break

    def _loose(self, m, at):
        """A platform's missile."""
        from .skirmish import MISSILE, Shot
        hurt, speed, reach = MISSILE
        way = ds.unit(ds.sub(m.last, at))
        self.shots.append(Shot(add(at, way, 45.0), ds.mul(way, speed), reach / speed, hurt * 0.7, "you", -9, 1.0, m.id,
                               speed, "you"))
        self.events.append(("missile", at, -9))

    def may_leave(self):
        """Why you can't get into a pod just now, or ""."""
        if self.suited or self.podded:
            return "You're in no ship"
        if self.raid is not None or self.clamped is not None or self.stormed:
            return "Not while your marines are over there"
        return ""

    def change(self, c):
        """You go by pod to a ship of yours, wherever she is, and take her controls: the seconds it took, or None."""
        u, s = self.u, self.ship
        if self.may_leave() or u.may_change(c):
            return None
        m = next((m for m in self.movers.values()
                  if m.craft == c.id or c.agent and m.agent == c.agent and not m.part), None)
        u.ship.hull, u.you.at, u.ship.at = self.hull, s.at, s.at
        where = (m.ship.at, m.ship.vel, m.ship.ahead) if m is not None else None
        if m is not None and m.craft:
            c.at, c.hull = m.ship.at, max(0.05, min(1.0, m.hull / m.spec["hull"]))
        long = u.change_ship(c)
        self.in_bays()
        self.movers, self.docked, self.landed, self.asked, self.auto, self.target = {}, "", "", None, None, None
        if where is not None and not c.place:
            u.you.at = where[0]
        self.enter(u.you.system, ahead=where[2] if where else None)
        self.hull, self.shield = c.hull, 1.0
        if where is not None and not c.place:
            self.ship.vel = where[1]
        self.ship.sense()
        self.events.append(("changed", c.name, long))
        return long


class _Stand:
    """What a platform's guns stand on."""
    kind = ""
    vel = (0.0, 0.0, 0.0)

    def __init__(self, spec, q):
        self.spec, self.q = dict(spec, long=60), q


__all__ = ["HABITS", "Holdings", "MINES", "OUTWORKS", "Outworks", "Own", "POSTED"]
