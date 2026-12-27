"""The hollow world, for procibattle.universe and procibattle.skirmish: one planet in each galaxy isn't one. Somebody
made it, shut it and went away. Standard library only.

    u.hollow                                     # what's known of it: {"system", "body", "well", "state", ...}, or None
    u.may_waken(); u.waken()                       # at the well over its pole, with WAKING in your holds: it's yours
    u.within_id                                  # the system that's inside it, from then on (System.inside)
    u.may_raise_base(c); u.may_arm(); u.arm_lance()    # a base on its ground, out of a ship's hold; the lance, stores
    and all
    u.lance_targets(); u.may_fire(what); u.fire(what)       # ("ship", id) or ("place", id), in the world's own system
    p = a Genome station in there; u.leap(p, system)        # the whole world goes

Its inside is a system like any other, but for having no worlds and a wall round it, and a small sun: whatever can be
done in a system can be done there. The well is a gate, in there and out.

The grey, whose enemies built it, come for it GRACE after it wakes: WAVES of them, each worse than the last. Lose all
that's yours in it and on it, and it's theirs, lance and all, and they go on to everybody else's. They're beaten when
the world's yours and there's none of them left. u.you.more["hollow"] keeps it all; SETTINGS can be changed by a plan.
"""
import math
import random

from . import deepspace as ds
from .deepspace import add, size, sub, unit

WELL, GREY = "well", "grey"
WALL = 5.4e6  # metres from the sun in its middle to the ground all round
HIGH = 2.4e5  # how high over the pole the well's ring is
TRUE = 6.7e6
WAKING = {"energy": 300, "circuits": 60}  # tonnes, out of the holds of your ships that are there
NEAR = 6.0e4  # how near the well they've to be
ROOM = 24  # stations inside
LANCE = {"construction": 2400, "manufacture": 1400, "energy": 1200, "circuits": 240}  # tonnes, from stations inside
CHARGE = 300  # tonnes of energy modules, a shot
LEAPS = 3.0  # times what a station's own leap takes
SETTINGS = {"grace": 7.0, "waves": 3, "gap": 0.5, "building": 1.0, "wait": 0.25, "spread": 1.0}  # days, but for waves
SHIP, DART = "greyship", "greydart"
MOST = 5  # of their big ships about at once, once it's theirs
SAYS = {"asleep": "Asleep", "awake": "Yours", "grey": "The grey have it"}


def wing(n=1):
    return [SHIP] * n + [DART] * (4 + 2 * n)


def problems(some):
    """What's wrong with changes to SETTINGS, in words."""
    out = []
    for k, v in some.items():
        if k not in SETTINGS:
            out.append(f"the hollow world has no setting {k!r}")
        elif isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1000:
            out.append(f"the hollow world's {k} must be a number from 0 to 1000")
    return out


class Hollows:
    """What a Universe has of it."""

    # ------------------------------------------------------------------ what there is
    @property
    def hollow(self):
        return self.you.more.get("hollow") if hasattr(self, "you") else None

    @property
    def within_id(self):
        """The system that's inside it, or -1."""
        h = self.hollow
        return h["inside"] if h else -1

    def well(self):
        """The Place over its pole, outside."""
        h = self.hollow
        return self.places.get(h["well"]) if h else None

    def _hide_hollow(self, at=None, name=""):
        """There's one, somewhere nobody lives. at: (system, body) if it's been said."""
        if self.hollow is not None or not self.allows("hollow"):
            return None
        r = random.Random(f"hollow-{self.seed}")
        if at is None:
            free = [s for s in self.systems if s.id and s.bodies and s.id not in self.capital.values()]
            free = [s for s in free if not s.owner] or free
            if not free:
                return None
            s = max(free, key=lambda s: len(self.route(0, s.id) or ()) + r.random())
            edge = max(size(b["at"]) for b in s.bodies)
            s.bodies.append(dict(name=name or f"{s.name} Null", kind="city", seed=r.randrange(1, 10000),
                                 at=self._clear_of(s, edge * 0.8, r), true=TRUE, gravity=9.1, air=8200.0, day=4200.0,
                                 axis=(0.0, 1.0, 0.0), moon=-1))
            at = s.id, len(s.bodies) - 1
        s, i = self.systems[at[0]], at[1]
        b = s.bodies[i]
        b["hollow"], b["axis"] = 1, (0.0, 1.0, 0.0)
        p = self._place(s, WELL, f"The Well of {b['name']}", add(b["at"], (0.0, 1.0, 0.0), b["true"] / ds.SHRINK +
                                                                 HIGH),
                        "", i, was=WELL)
        self.you.more["hollow"] = dict(system=s.id, body=i, well=p.id, inside=-1, state="asleep", since=0.0, waves=0,
                                       next=0.0, put={}, lance=0.0, ready=0.0, set={})
        return p

    def _clear_of(self, s, far, r):
        """Room for a world in a system, so far out."""
        best = None
        for _ in range(48):
            a = r.uniform(0, 2 * math.pi)
            d = far * r.uniform(0.75, 1.3)
            at = math.sin(a) * d, r.uniform(-0.05, 0.05) * d, math.cos(a) * d
            some = [math.dist(b["at"], at) - b["true"] / ds.SHRINK for b in s.bodies]
            some += [math.dist(self.places[p].at, at) for p in s.places if self.places[p].body < 0]
            gap = min(some, default=1e9)
            if best is None or gap > best[0]:
                best = gap, at
        return best[1]

    def hollow_set(self, k):
        h = self.hollow
        return (h["set"] if h else {}).get(k, SETTINGS[k])

    # ------------------------------------------------------------------ what's said of it
    def hollow_lines(self):
        """All that you've been told."""
        h = self.hollow
        if h is None:
            return []
        s = self.systems[h["system"]]
        n = len(self.route(0, s.id) or ()) - 1
        some = [
            "There's a planet that isn't one. A survey ship set a charge off on it, and it rang",
            f"The world that rings goes round a star nobody lives at, {n} jumps from {self.systems[0].name}",
            f"It's {s.bodies[h['body']]['name']}, in {s.name}. There's a ring over the pole of it, and it's shut"
        ]
        return some[:h.get("told", 0)]

    def hollow_clue(self):
        """Somebody tells you the next thing about it: a line, or "" if there's nothing more to tell."""
        h = self.hollow
        if h is None or h["state"] != "asleep" or h.get("told", 0) >= 3:
            return ""
        h["told"] = h.get("told", 0) + 1
        if h["told"] == 3:
            self.well().known = True
        return self.hollow_lines()[-1]

    # ------------------------------------------------------------------ waking it
    def at_the_well(self):
        """Your ships that are by it."""
        p, h = self.well(), self.hollow
        if p is None:
            return []
        out = [c for c in self.supplies_in(h["system"]) if not c.place and c.at and math.dist(c.at, p.at) < NEAR]
        if self.ship not in out and self.you.system == h["system"] and not self.you.place and self.you.at and \
                math.dist(self.you.at, p.at) < NEAR:
            out.insert(0, self.ship)
        return out

    def _short_of(self, need, have):
        from .universe import GOODS
        lack = {g: math.ceil(n - have(g)) for g, n in need.items() if n - have(g) > 1e-6}
        return "Short of " + " and ".join(f"{n} t {GOODS[g][0].lower()}" for g, n in lack.items()) if lack else ""

    def may_waken(self):
        """Why it can't be woken now, or ""."""
        h = self.hollow
        if h is None:
            return "There's no such world here"
        if h["state"] != "asleep":
            return "It's awake"
        ships = self.at_the_well()
        if not ships:
            return "Nobody of yours is at the well"
        return self._short_of(WAKING, lambda g: sum(c.cargo.get(g, 0.0) for c in ships))

    def _pay_from(self, ships, need):
        for g, n in need.items():
            for c in ships:
                got = min(n, c.cargo.get(g, 0.0))
                if got > 0:
                    c.cargo[g] -= got
                    n -= got
                    if c.cargo[g] < 0.01:
                        del c.cargo[g]

    def waken(self):
        """It's awake, open and yours. Whether it is."""
        if self.may_waken():
            return False
        self._pay_from(self.at_the_well(), WAKING)
        h, p = self.hollow, self.well()
        s = self.systems[h["system"]]
        name = s.bodies[h["body"]]["name"]
        from .universe import System
        i = len(self.systems)
        q = System(i, f"Inside {name}", "white_star", (s.xy[0] + 0.03, s.xy[1] + 0.03), "you" if self.realm else "",
                   0.0,
                   inside=True, seen=True)
        q.gates = [s.id]
        self.systems.append(q)
        s.gates.append(i)
        p.kind, p.to, p.owner, p.known = "gate", i, "you", True
        g = self._place(q, "gate", f"The Well of {name}", (0.0, WALL * 0.9, 0.0), "you", -1, to=s.id, was=WELL)
        g.known = True
        h.update(state="awake", inside=i, since=self.time, next=self.time + self.hollow_set("grace") * ds.DAY)
        if self.realm:
            self.realm["mood"][str(i)] = 0.7
        self.say(f"{name} is awake. The well's open, and there's a sun at the bottom of it.")
        self.note("wake", str(s.id))
        return True

    # ------------------------------------------------------------------ on its ground
    def may_raise_base(self, c, way=None):
        """Why a base of yours can't be put on its ground out of the ships there, or ""."""
        h = self.hollow
        if h is None or h["state"] != "awake":
            return "Only a world of your own will have it"
        if c is None or c.system != h["system"]:
            return "None of your ships is over it"
        if self.lacks_to_settle(h["system"]):
            from . import strongholds
            ships = self.supplies_in(h["system"])
            return self._short_of(strongholds.COST, lambda g: sum(q.cargo.get(g, 0.0) for q in ships))
        return "" if way is None or all(math.dist(p.way, way) > 0.004 for p in self.on_hollow() if p.way) else \
            "Too near what's there already"

    def on_hollow(self):
        """Your places on its ground, and over it."""
        h = self.hollow
        if h is None:
            return []
        return [p for p in self.spots(h["system"]) if p.body == h["body"] and p.owner == "you" and p.id != h["well"]]

    def raise_base(self, c, way, name=""):
        """A base there, in a direction of its own axes: the Place, or None."""
        if self.may_raise_base(c, way):
            return None
        h = self.hollow
        n = 1 + sum(1 for p in self.places.values() if p.has.get("frame"))
        return self.make_stronghold(h["system"], h["body"], unit(way), "league", name or f"Foothold {n}", 0.0)

    def in_hollow(self):
        """Your places inside it."""
        return [p for p in self.spots(self.within_id) if p.owner == "you" and p.kind != "gate"] \
            if self.within_id >= 0 else []

    # ------------------------------------------------------------------ the lance
    def _stores_inside(self):
        return [p for p in self.in_hollow() if p.dock]

    def may_arm(self):
        """Why its lance can't be built (or gone on with), or ""."""
        h = self.hollow
        if h is None or h["state"] != "awake":
            return "It isn't yours"
        if h["lance"] >= 1.0:
            return "It's built"
        if h["lance"] > 0:
            return "It's being built"
        some = self._stores_inside()
        if not some:
            return "There's no station of yours inside to build it from"
        left = self.lance_lacks()
        if all(sum(p.stock.get(g, 0.0) for p in some) < 1.0 for g in left):
            return "The stations inside have nothing it needs"
        return ""

    def lance_lacks(self):
        """{goods: tonnes} it still wants."""
        put = self.hollow["put"]
        return {g: n - put.get(g, 0.0) for g, n in LANCE.items() if n - put.get(g, 0.0) > 0.01}

    def arm_lance(self):
        """Puts in what the stations inside have of what it takes; once it has it all, it's a day's work. Whether
        anything went in."""
        if self.may_arm():
            return False
        h = self.hollow
        for g, n in self.lance_lacks().items():
            for p in self._stores_inside():
                got = min(n, p.stock.get(g, 0.0))
                if got > 0:
                    p.stock[g] -= got
                    h["put"][g] = h["put"].get(g, 0.0) + got
                    n -= got
        h["arming"] = True  # (and they go on with it as more comes in)
        if not self.lance_lacks():
            h["lance"] = 1e-6
            self.say("Everything the lance takes is there. They've begun on it.")
        return True

    def lance_targets(self, by="you"):
        """[(("ship" or "place", id), name, whose, what)]: all it could be pointed at, in the system it's in."""
        h = self.hollow
        if h is None:
            return []
        out = []
        for p in self.spots(h["system"]):
            if p.body == h["body"] or p.has.get("city") or not (p.dock or p.kind == "town") or p.owner == by:
                continue
            out.append((("place", p.id), p.name, p.owner, p.kind))
        for a in self.agents.values():
            if a.system == h["system"] and ("you" if a.own else a.faction) != by and (a.own or a.faction != "you"
                                                                                       or by != "you"):
                out.append((("ship", a.id), a.name, "you" if a.own else a.faction, a.kind))
        return out

    def may_fire(self, what, by="you"):
        """Why it can't be fired at something, or ""."""
        h = self.hollow
        if h is None or h["lance"] < 1.0 or h["state"] != ("awake" if by == "you" else "grey"):
            return "There's no lance"
        if h["ready"] > self.time:
            return f"Cooling: {math.ceil((h['ready'] - self.time) / 60)} min"
        p = self.places.get(what[1]) if what[0] == "place" else None
        if p is not None and p.has.get("city"):
            return "It would take the world with it"
        if p is not None and (self.you.place == p.id or self._you_on(p)):
            return "You're there"
        if not any(t[0] == tuple(what) for t in self.lance_targets(by)):
            return "It can't be pointed at that"
        if by == "you" and sum(p.stock.get("energy", 0.0) for p in self._stores_inside()) < CHARGE:
            return f"It takes {CHARGE} t of energy modules, in the stations inside"
        return ""

    def _you_on(self, p):
        """Whether you're on foot about a town."""
        at = self.you.more.get("foot", {}).get("at")
        return bool(at) and p.kind == "town" and list(at[:2]) == [p.system, p.body] and \
            math.dist(at[2:], p.way) < 0.002 and self.you.system == p.system

    def fire(self, what, by="you"):
        """And that's the end of it, whatever it was. Whether it was fired."""
        what = tuple(what)
        if self.may_fire(what, by):
            return False
        h, left = self.hollow, CHARGE
        for p in self._stores_inside() if by == "you" else ():
            got = min(left, p.stock.get("energy", 0.0))
            p.stock["energy"] -= got
            left -= got
        h["ready"] = self.time + self.hollow_set("wait") * ds.DAY
        if what[0] == "ship":
            a = self.agents[what[1]]
            at, whose, name = self.where(a), "you" if a.own else a.faction, a.name
            self.lost(a, by)
        else:
            p = self.places[what[1]]
            at, whose, name = p.at, p.owner, p.name
            self.raze_town(p, by) if p.kind == "town" else self.ruin(p, by)
        if by == "you" and whose not in (GREY, "reavers", "", "you"):
            self.liked(whose, -0.5 if what[0] == "ship" else -0.7)
            from .universe import PEOPLES
            for f in PEOPLES:
                if f != whose:
                    self.liked(f, -0.08)
            if what[0] == "place":
                self.start_war(whose, by=whose)
        self.you.more["lanced"] = [what[0], what[1], list(at), h["system"]]  # (for a Scene, and whoever draws it)
        self.say(f"The lance was fired. {name} isn't there any more.")
        self.note("lance", what[0])
        return True

    def raze_town(self, p, by=""):
        """A settlement's gone: there's nothing there but the ground."""
        if p.kind != "town" or p.has.get("city"):
            return False
        old, name = p.owner, p.name
        for j in list(self.you.jobs):
            g = j["goal"]
            if j["from"] == p.id or g["type"] in ("visit", "bring") and str(g["key"]).split(":")[0] == p.id:
                self.drop(j, f"{name} is gone")
        for c in self.you.ships:
            if c.place == p.id:
                c.place, c.at = "", add(p.at, unit(sub(p.at, self.systems[p.system].bodies[p.body]["at"])), 9000.0)
        if left := self.you.more.get("posted", {}).pop(p.id, None):
            self._strand(left, p.system)
        self.boards.pop(p.id, None)
        p.kind, p.owner, p.was, p.name = "razed", "", "", f"What was {name}"
        p.works, p.wants, p.stock, p.room, p.slips, p.has = [], [], {}, {}, [], {}
        if by == GREY:
            self.say(f"{name} is gone. The grey left nothing standing. ({self._called(old)})")
        return True

    # ------------------------------------------------------------------ the whole world goes
    def may_leap_world(self, p, system):
        """Why it can't, or "". p: the Genome station inside that would take it."""
        h = self.hollow
        if h["state"] != "awake":
            return "It isn't yours to move"
        if system in (h["system"], h["inside"]):
            return "It's there"
        if not self.systems[system].bodies:
            return "There's nothing there to go round"
        if self.you.system == h["system"]:
            b = self.systems[h["system"]].bodies[h["body"]]
            q = self.places.get(self.you.place)
            if q is not None and q.body == h["body"] or q is None and self.you.at and \
                    math.dist(self.you.at, b["at"]) < 2.0e7:
                return "Not while you're outside, and so near it. Come in, or stand off"
        return ""

    def _world_leaps(self, to):
        """The world, all that's on it and all that's over it are in another system."""
        h = self.hollow
        old, new, i, inside = self.systems[h["system"]], self.systems[to], h["body"], self.systems[h["inside"]]
        b = old.bodies.pop(i)  # (it's always the last of them)
        edge = max(size(o["at"]) for o in new.bodies)
        was, now = b["at"], self._clear_of(new, edge * 0.8, self.rng)
        k = len(new.bodies)
        b["at"], shift = now, sub(now, was)
        new.bodies.append(b)
        moved = {q for q in old.places if self.places[q].body == i}
        old.places = [q for q in old.places if q not in moved]
        new.places += sorted(moved)
        for q in moved:
            p = self.places[q]
            p.system, p.body, p.at = to, k, add(p.at, shift)
        self.boards = {q: v for q, v in self.boards.items() if q not in moved}
        old.gates.remove(inside.id)
        new.gates.append(inside.id)
        inside.gates, inside.xy = [to], (new.xy[0] + 0.03, new.xy[1] + 0.03)
        next(p for p in self.spots(inside.id, "gate")).to = to
        for a in list(self.agents.values()):
            if a.system != old.id:
                continue
            if a.here in moved and (not a.to or a.to in moved):
                a.system = to
                self.live.discard(a.id)
                continue
            if a.here in moved:
                a.here = old.places[0]
            if a.to in moved or a.goal in moved:
                a.to = a.goal = ""
        near = [c for c in self.you.ships if c.system == old.id and not c.agent and (
            c.place in moved or not c.place and c.at and math.dist(c.at, was) < 8.0e6)]
        for c in near:
            c.system = to
            c.at = add(c.at, shift) if c.at and not c.place else c.at
        self._readdress([old.id, i], [to, k])
        h.update(system=to, body=k)
        new.seen = True
        self.you.more["world_leapt"] = [old.id, to]  # (for a Scene)
        self.say(f"{b['name']} is in {new.name}, with everything on it, and in it.")
        self.note("warp", str(to))

    def _readdress(self, a, b):
        """What's kept by where it is on the ground: [system, body, *way]."""
        foot = self.you.more.get("foot", {})
        for some in ([m for m in self.mechs if m.get("at")], self.fallen, foot.get("pets", [])):
            for m in some:
                if list(m["at"][:2]) == a:
                    m["at"][:2] = b
        for d, k in ((self.you.more, "ship_way"), (foot, "at"), (foot, "bed")):
            if d.get(k) and list(d[k][:2]) == a:
                d[k][:2] = b
        for m in self.you.more.get("strays", ()):  # (what Genome Corp lost near it goes along)
            if m[1:3] == a:
                m[1:3] = b
        old, new = (":".join(map(str, w)) for w in (a, b))
        for j in self.you.jobs:
            if j["goal"]["type"] == "scan" and j["goal"]["key"] == old:
                j["goal"]["key"] = new
        v = self.you.more.get("vault")
        if v and v[0] and list(v[1:3]) == a:
            v[1:3] = b

    # ------------------------------------------------------------------ as time goes by
    def _hollow_step(self, dt):
        h = self.hollow
        if h is None or h["state"] == "asleep":
            return
        if 0 < h["lance"] < 1.0:
            h["lance"] = min(1.0, h["lance"] + dt / max(1.0, self.hollow_set("building") * ds.DAY))
            if h["lance"] >= 1.0:
                self.say("The lance is built." if h["state"] == "awake" else
                         "The grey have built something at the well, and it's pointed out.")
                self.note("armed")
        if h["state"] == "awake":
            if h.get("arming") and h["lance"] == 0.0:
                self.arm_lance()
            self._waves()
        else:
            self._spread(dt)

    def greys(self, *systems):
        """The Agents that are theirs, in some systems or anywhere."""
        return [a for a in self.agents.values() if a.faction == GREY and (not systems or a.system in systems)]

    def dents(self, a):
        """How much anybody else's guns do to somebody's ships while you're not there to see it."""
        return 1.0 if a.faction != GREY else 0.0 if self.hollow["state"] == "awake" else 0.15

    def beaten(self):
        """Whether they've been."""
        return bool(self.hollow and self.hollow.get("beaten"))

    def _waves(self):
        h = self.hollow
        if h.get("beaten") or not self.allows("grey"):
            return
        most = int(self.hollow_set("waves"))
        if h["waves"] < most and self.time >= h["next"]:
            h["waves"] += 1
            h["next"] = self.time + self.hollow_set("gap") * ds.DAY
            for _ in range(h["waves"]):
                self._grey_ship(h["system"])
            self.say("The grey are here. They know what this is, and they want it back." if h["waves"] == 1 else
                     f"More of the grey: {h['waves']} of the big ones this time." +
                     (" That may be all of them." if h["waves"] == most else ""))
            self.note("grey_came", str(h["waves"]))
        if h["waves"] >= most and not self.greys():
            self._win()

    def _grey_ship(self, system, target=""):
        w = self.well()
        here = w.id if w.system == system else self.rng.choice(self._lurks(system)).id
        out = [p for p in self.spots(system, "gate", "belt") if p.id != w.id]
        a = self._new(GREY, GREY, wing(), self.rng.choice(out).id if out else here, plan={"target": target})
        return a

    def _win(self):
        h = self.hollow
        h["beaten"], h["won"] = True, self.time
        for s in self.systems:
            if s.owner == GREY:
                s.owner, s.taken = "", False
                for p in self.spots(s.id):
                    if p.owner == GREY:
                        p.owner = "combine" if p.kind == "town" else ""
        self.say("The grey are gone. All of them. Nobody alive has ever been able to say that.")
        self.note("beat_grey")
        self._prize()

    def _grey_prey(self, a):
        """What one of their ships is after: a Place, or None."""
        h = self.hollow
        if h["state"] == "awake":
            some = [p for p in self.in_hollow() if p.dock or p.kind == "site"] + \
                [p for p in self.on_hollow() if p.dock or p.kind in ("town", "site")]
            return min(some, key=lambda p: (p.system != a.system, p.id), default=None)
        p = self.places.get(a.plan.get("target"))
        if p is not None and p.owner not in ("", GREY) and (p.dock or p.kind == "town") and not p.has.get("city"):
            return p
        theirs = {s.id for s in self.systems if s.owner == GREY} | {h["system"]}
        near = sorted((s for s in self.systems if s.id not in theirs and not s.inside), key=lambda s: (
            min(len(self.route(s.id, t) or range(99)) for t in theirs), s.id))
        for s in near:
            some = [q for q in self.spots(s.id) if q.owner not in ("", GREY) and q.dock]
            if some:
                a.plan["target"] = some[0].id
                return some[0]
        return None

    def _job_grey(self, a):
        """To whatever they're after, and to work on it."""
        h, p = self.hollow, self._grey_prey(a)
        a.hull = min(1.0, a.hull + 0.01)
        if h["state"] == GREY and a.id == min(g.id for g in self.greys()):  # somebody keeps the world
            p = None
        if p is None:
            w = self.well()
            if a.here != w.id:
                self._send(a, w.id)
            elif h["state"] == "awake" and self.you.system not in (h["system"], h["inside"]):
                self._grey_takes()  # (nobody's there to stop them)
            return self._wait(a, 30.0)
        if a.here != p.id:
            self._send(a, p.id)
            return self._wait(a, 5.0)
        big = sum(k == SHIP for k in a.wing) + 0.12 * sum(k == DART for k in a.wing)
        p.hull = max(0.0, p.hull - 0.09 * big * a.hull * self.shot_at(p) if p.dock else p.hull - 0.12 * big)
        self.fought(p, 0.2)
        if p.hull <= 0.0:
            if p.kind == "town":
                self.raze_town(p, GREY)
            elif p.kind == "site":
                p.kind, p.owner, p.built, p.hull = "ruin", "", 0.4, 0.0
            elif self.you.place == p.id:
                p.hull = 0.05  # (not with you in it: they'll have to come in)
            else:
                self.you.more["burst"] = [p.system, *p.at]
                self.ruin(p, GREY)
                self._grey_holds(p)
        return self._wait(a, 20.0)

    def _grey_holds(self, p):
        """A system with no harbour of its people's left is theirs."""
        s = self.systems[p.system]
        if s.owner in ("", GREY) or s.inside or s.id == self.hollow["system"]:
            return
        if not any(q.dock and q.owner not in ("", GREY) for q in self.spots(s.id)):
            old = s.owner
            towns = [q for q in self.spots(s.id) if q.has.get("city")]
            keep = {q.id: q.owner for q in towns}
            self._falls(s, GREY)
            for q in towns:  # (nobody takes a city, not even they)
                q.owner = keep[q.id]
            self.say(f"{s.name} has fallen to the grey. There's no harbour of {self._called(old)} left in it.")
            self.note("fell", str(s.id))

    def _grey_takes(self):
        """It's theirs, and what's in it."""
        h = self.hollow
        q = self.systems[h["inside"]]
        q.owner = GREY
        h.update(state=GREY, lance=1e-6, ready=0.0, next=self.time + self.hollow_set("spread") * ds.DAY)
        self.well().owner = GREY
        for g in self.spots(q.id, "gate"):
            g.owner = GREY
        self.say(f"The grey have {self.systems[h['system']].bodies[h['body']]['name']}. They won't stop at that.")
        self.note("lost_hollow")

    def _spread(self, dt):
        """The world's theirs."""
        h = self.hollow
        if self.time >= h["next"]:
            h["next"] = self.time + self.hollow_set("spread") * ds.DAY
            if len(self.greys()) < MOST:
                self._grey_ship(h["system"])  # (the first of them stays)
                self.say(f"Another of the grey has come out of {self.systems[h['system']].name}.")
            if h["lance"] >= 1.0:
                some = [t for t in self.lance_targets(GREY) if not self.may_fire(t[0], GREY)]
                if some:
                    self.fire(some[0][0], GREY)
        if not self.greys(h["system"], h["inside"]) and self.you.system in (h["system"], h["inside"]):
            h.update(state="awake", lance=1.0 if h["lance"] >= 1.0 else 0.0, waves=int(self.hollow_set("waves")))
            self.systems[h["inside"]].owner = "you" if self.realm else ""
            for g in [self.well(), *self.spots(h["inside"], "gate")]:
                g.owner = "you"
            self.say("There's none of the grey left there. The world's yours again.")
            self.note("retook")


class Insides:
    """What a Scene has of it."""

    def _hollow_scene(self):
        """Whatever's befallen the world, as you see it."""
        more, u = self.u.you.more, self.u
        if went := more.pop("world_leapt", None):
            if u.you.system in went:
                at, ahead, was = self.ship.at, self.ship.ahead, (self.shield, self.energy)
                self.enter(u.you.system, at=at, ahead=ahead)
                self.shield, self.energy = was
            self.events.append(("world", went[1]))
        if burst := more.pop("burst", None):
            if burst[0] == u.you.system:
                self.events.append(("boom", self.rel(tuple(burst[1:])), 2500.0))
        if shot := more.pop("lanced", None):
            what, i, at, system = shot
            if system == u.you.system:
                at, long = tuple(at), 900.0
                for m in [m for m in self.movers.values() if what == "ship" and m.agent == i or m.fort == i]:
                    self.movers.pop(m.id)
                    self.events.append(("boom", self.rel(m.ship.at), m.long * 1.5))
                    at, long = m.ship.at, m.long
                    if self.target == m.id:
                        self.target = None
                self.towns = [p for p in u.spots(system) if p.kind == "town"]
                self.events.append(("lance", self.rel(u.well().at), self.rel(at), long))
            else:
                self.events.append(("lance", None, None, 0.0))

    def _walled(self):
        """Inside, there's ground all round."""
        s = self.ship
        far = size(s.at)
        if far > WALL - 9000.0:
            out = unit(s.at)
            s.at = ds.mul(out, WALL - 9000.0)
            fast = ds.dot(s.vel, out)
            if fast > 0:
                s.vel = add(s.vel, out, -1.4 * fast)
            s.stride = 0.0
            s.sense()

    def well_near(self):
        """The well, if you're where it could be woken from."""
        p = self.u.well()
        return p if p is not None and p.system == self.u.you.system and not self.docked and \
            math.dist(p.at, self.ship.at) < NEAR else None


__all__ = ["CHARGE", "DART", "GREY", "Hollows", "Insides", "LANCE", "ROOM", "SETTINGS", "SHIP", "WAKING", "WALL",
           "WELL", "problems", "wing"]
