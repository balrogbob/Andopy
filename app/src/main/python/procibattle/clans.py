"""Pirate clans, for procibattle.universe and procibattle.skirmish: the Reavers have homes, so they can be got rid of.

A clan begins small, with FULL[1] ships or so that lie in a belt in some lawless system, and sends them out to rob the
systems round about. What they take goes into the hoard, and a clan that's as big as it can be and has a hoard builds:

    1  a small clan        50 ships, small ones; 5 of those it has lost are made good in a week (WEEK)
    2  an asteroid base   100, some of medium size; 10
    3  a large dock       200, and big ones; 20
    4  a factory          400; 40
    5  a shipyard         800, as fast as what it has robbed will make them

    u.clans                                  # {id: {"name", "home", "stage", "ships", "hoard", "base", ...}}
    u.clans_near(system)                     # those that reach a system, the nearest first
    u.clan_fleet(i)                          # (ships at home, ships out)
    u.reward(i)                              # once it has none left: {"bounty": credits, "base": a Place or None}
    u.take_reward(i, "bounty")               # or "base": its station's yours then, in the rock it stands on

Every ship of theirs that you shoot down is one fewer; others get some of them too, but never the last. With none left
before the next is made the clan's gone, and there's a bounty, or what it had built instead, as you like. A clan whose
base is shot to bits or taken is a small one again, and loses half of what was at home.

Without the feature "clans", and in a universe made by hand, Reavers come from nowhere, as many as there's danger.
Clans is what a Universe has of it, Dens a Scene. Standard library only, but for what a rock's shape is asked of."""
import math
import random

from . import anchorage, deepspace as ds, hideout, rockwork
from .names import Names

WEEK = 4200.0                                            # seconds: seven paydays
FULL = (0, 50, 100, 200, 400, 800)                       # ships, by stage
MADE = (0, 5, 10, 20, 40, 400)                           # of them a week
HOARD = (0, 0, 500, 1600, 4000, 9000)                      # tonnes: what it takes to get that far
BOUNTY = (0, 25e3, 60e3, 140e3, 300e3, 700e3)
CALLED = ("", "a small clan", "an asteroid base", "a base with a large dock", "a base with a factory",
          "a base with a shipyard")
AWAY = 0.06                                              # of a band that's beaten by others than you is really lost
LAST = 10                                                # and nobody else ever gets the last of them
LOSSES = {1: 0.0, 2: 0.5, 3: 0.5, 4: 0.5, 5: 0.5}        # of those at home, when the base goes
TAKE = {"S": 6.0, "M": 20.0, "L": 70.0, "XL": 200.0, "XXL": 400.0}   # tonnes of the hoard to a ship, of a yard's own
ROBBED = 0.35                                            # of a ship's room is in it, as a rule
LIVING = 0.006                                           # tonnes a minute that each ship brings in besides
REACH = 2                                                # jumps from home
TOUR = 1500.0                                            # seconds a band's out
REST = 0.35                                              # of its ships: with fewer it keeps quiet at home
AGAIN = 3 * WEEK                                         # till somebody new tries it, where there's room for a clan
BIG = (230.0, 620.0)                                     # metres: the rocks they'll have
WINGS = {
    1: [["interceptor", "interceptor"], ["fighter", "interceptor"], ["fighter", "fighter", "bomber"],
        ["interceptor"] * 3],
    2: [["corvette", "fighter"], ["gunship", "fighter", "fighter"], ["corvette", "interceptor", "interceptor"]],
    3: [["frigate", "fighter", "fighter"], ["frigate", "corvette", "interceptor"], ["gunship", "gunship", "bomber"]],
    4: [["destroyer", "fighter", "fighter", "bomber"], ["frigate", "frigate", "gunship"]],
    5: [["cruiser", "frigate", "fighter", "fighter", "fighter"], ["destroyer", "destroyer", "corvette", "corvette"]]
}
PARTS = {  # what there is of their station at each stage: (part, how many)
    2: [("dock", 1), ("turret", 2), ("quarters", 1)], 3: [("capital", 1), ("turret", 4), ("stores", 1)],
    4: [("factory", 1), ("solar", 1)], 5: [("yard", 1), ("turret", 6)]
}
SALLY = 14.0                                             # seconds between those that come out of a base that's fought
GUARDS = 8                                               # and how many are about at most
SAYS = ("Somebody's at the door!", "Everybody out! All of you!", "You came to the wrong rock.",
        "Get them off our roof!")


def wing_of(r, stage):
    """A band of theirs: mostly the newest of what they have."""
    return list(r.choice(WINGS[max(1, min(5, stage - (r.random() < 0.55) - (stage > 2 and r.random() < 0.3)))]))


class Clans:
    """What a Universe has of it."""

    @property
    def clans(self):
        """{id: what there is to know of it}."""
        return self.you.more.get("clans") or {} if hasattr(self, "you") and self.allows("clans") else {}

    @property
    def has_clans(self):
        """Whether Reavers come of clans here, or from nowhere."""
        return hasattr(self, "you") and self.allows("clans") and "clans" in self.you.more

    def _first_clans(self):
        r = random.Random(f"clans-{self.seed}")
        self.you.more["clans"] = {}
        for _ in range(max(1, round(len(self.systems) * 0.25))):
            self.new_clan(r, round(r.uniform(0.7, 1.0) * FULL[1]))

    def new_clan(self, r=None, ships=12, home=None):
        """One more: its id, or None if there's nowhere for it."""
        r, all_ = r or self.rng, self.you.more.setdefault("clans", {})
        taken = {c["home"] for c in all_.values() if not c.get("gone")}
        some = [s for s in self.systems if not s.inside and s.id not in self.capital.values() and s.id not in taken and
                s.id != 0 and s.owner not in ("you", "grey")]
        belts = [s for s in some if any(p.body < 0 for p in self.spots(s.id, "belt"))]
        some = belts or some
        if home is None and not some:
            return None
        s = self.systems[home] if home is not None else max(some, key=lambda s: s.danger + r.uniform(0.0, 0.5))
        n = self.you.more["clans_made"] = self.you.more.get("clans_made", 0) + 1
        have = {c["name"] for c in all_.values()}
        names = Names(r.randrange(1 << 30), "hard")
        name = next((w for w in (names.word() for _ in range(30)) if 3 < len(w) < 10 and w not in have), f"Band {n}")
        all_[str(n)] = {"name": name, "home": s.id, "stage": 1, "ships": int(ships), "hoard": 0.0, "base": "",
                        "next": 0.0, "lost": 0, "yours": 0, "seed": r.randrange(1 << 20), "since": self.time}
        return str(n)

    # ------------------------------------------------------------------ who's where
    def clan_out(self, i):
        """The Agents it has out."""
        return [a for a in self.agents.values() if a.plan.get("clan") == i]

    def clan_fleet(self, i):
        """(how many of its ships are at home, how many are out)."""
        out = sum(len(a.wing) for a in self.clan_out(i))
        n = self.clans[i]["ships"]
        return max(0, n - out), min(n, out)

    def clans_near(self, system, reach=REACH):
        """The ids of those that are to be met with in a system, the nearest first."""
        near, line = {system: 0}, [system]
        for s in line:
            if near[s] < reach:
                for g in self.systems[s].gates:
                    if g not in near:
                        near[g] = near[s] + 1
                        line.append(g)
        return [i for _, _, i in sorted((near[c["home"]], int(i), i) for i, c in self.clans.items()
                                        if c["home"] in near and not c.get("gone") and c["ships"] > 0)]

    def clan_of(self, p):
        """The id of the clan whose base a Place is, or None."""
        return next((i for i, c in self.clans.items() if c["base"] == p.id and not c.get("gone")), None) if p else None

    def clan_base(self, i):
        """Its Place, as long as it's theirs."""
        p = self.places.get(self.clans[i]["base"])
        return p if p is not None and p.owner == "reavers" and p.kind == anchorage.KIND else None

    def bounty_on(self, i):
        """What's paid for it, whole."""
        return BOUNTY[self.clans[i]["stage"]]

    # ------------------------------------------------------------------ fewer of them
    def clan_lost(self, i, n=1, by=""):
        """Ships of theirs are gone. by: whose doing it was."""
        c = self.clans.get(i)
        if c is None or c.get("gone"):
            return
        if by == "you":
            c["yours"] += n
        else:
            n = sum(self.rng.random() < AWAY for _ in range(n))
            n = min(n, max(0, c["ships"] - LAST))
        c["ships"] = max(0, c["ships"] - n)
        c["lost"] += n
        if c["ships"] <= 0:
            self._clan_done(i)

    def _clan_done(self, i):
        c, p = self.clans[i], self.clan_base(i)
        c["ships"] = 0
        for a in self.clan_out(i):
            self.agents.pop(a.id, None)
            self.live.discard(a.id)
        where = self.systems[c["home"]].name
        self.say(f"There's nobody left of the {c['name']} clan, in {where}.")
        c["until"] = self.time + AGAIN
        if c["yours"] and self.leads:
            c["gone"] = "won"                            # (till you've said what you'd like for it)
            self.note("clan", c["name"])
            self.you.more.setdefault("clans_beaten", []).append(c["name"])
            if p is None:
                self.take_reward(i, "bounty")
        else:
            c["gone"] = "over"
            if p is not None:
                self._left_empty(p)

    def _left_empty(self, p):
        """A base that nobody has any more goes to whoever's system it is, or to bits."""
        s = self.systems[p.system]
        if s.owner and s.owner not in ("you", "grey"):
            p.style, p.owner = p.looks, s.owner
            self.boards.pop(p.id, None)
        else:
            self.ruin(p)

    def rewards(self):
        """The ids of clans you've yet to say about what you want for them."""
        return [i for i, c in self.clans.items() if c.get("gone") == "won"]

    def reward(self, i):
        """What's to be had for a clan that's gone: {"bounty": credits, "base": the Place or None}; None: nothing."""
        c = self.clans.get(i)
        if c is None or c.get("gone") != "won":
            return None
        p = self.clan_base(i)
        return {"bounty": BOUNTY[c["stage"]] * min(1.0, 0.25 + c["yours"] / max(1.0, 0.5 * c["lost"])), "base": p}

    def take_reward(self, i, what="bounty"):
        """One or the other. Whether it was to be had."""
        got = self.reward(i)
        if got is None or what not in got or what == "base" and got["base"] is None:
            return False
        c, p = self.clans[i], got["base"]
        c["gone"] = "over"
        if what == "base":
            self.seize(p, told=True)
        else:
            self._comes_in(got["bounty"])
            self.say(f"The bounty on the {c['name']} clan: {got['bounty']:,.0f} credits.".replace(",", " "))
            if p is not None:
                self._left_empty(p)
        return True

    # ------------------------------------------------------------------ what they do
    def clan_robs(self, a):
        """One of their bands has had an Agent's ships, or whoever's near enough has."""
        near = self.clans_near(a.system)
        who = next((b.plan["clan"] for b in self.agents.values() if b.plan.get("clan") in self.clans and
                    b.system == a.system and a.here in (b.here, b.to)), near[0] if near else None)
        if who is not None:
            self.clans[who]["hoard"] += sum(a.cargo.values()) + ROBBED * a.hold * 0.5

    def _clans_step(self, dt):
        for i, c in list(self.clans.items()):
            if c.get("gone"):
                if c["gone"] == "over" and self.time > c["until"]:
                    del self.clans[i]
                    self.new_clan()
                continue
            self._clan_base_step(i, c)
            self._clan_grows(i, c, dt)

    def _clan_base_step(self, i, c):
        """Whether its base is there yet, and what's to be built there."""
        p = self.clan_base(i)
        if c["base"] and p is None:
            at_home, _ = self.clan_fleet(i)
            c["ships"] -= round(at_home * LOSSES[c["stage"]])
            q = self.places.get(c["base"])
            if q is not None and q.owner == "you":
                c["yours"] += 1
            c["stage"], c["base"], c["hoard"] = 1, "", 0.0
            self.say(f"The {c['name']} clan has lost its base in {self.systems[c['home']].name}.")
            if c["ships"] <= 0:
                self._clan_done(i)
            return
        if p is not None and p.hull > 0.5:
            self._clan_builds(p, c)

    def _clan_builds(self, p, c):
        """The next part of their station, if there's one to come."""
        for stage in range(2, c["stage"] + 1):
            for kind, n in PARTS[stage]:
                if sum(r[0] == kind for r in anchorage.rows(p)) < n:
                    some = self.free_slots(p, kind)
                    random.Random(c["seed"] + len(anchorage.rows(p))).shuffle(some)
                    if any(self._joins_on(p, kind, slot) for slot in some):
                        self._anchor_works(p)
                        self._stores(p)
                        return

    def _joins_on(self, p, kind, slot):
        """A part's put there, if there's room for the big ones yet to come. Whether it was."""
        was = p.has["parts"]
        p.has["parts"] = now = [*was, [kind, *slot, 1.0]]
        have = {r[0] for r in now}
        for big in [k for k in ("capital", "yard", "factory") if k not in have]:
            some = self.free_slots(p, big)
            if not some:
                p.has["parts"] = was
                return False
            p.has["parts"] = [*p.has["parts"], [big, *some[0], 1.0]]
        p.has["parts"] = now
        return True

    def _clan_grows(self, i, c, dt):
        """What it has lost is made good, and it builds when it can."""
        stage = c["stage"]
        c["hoard"] = min(HOARD[5] * 1.5, c["hoard"] + LIVING * c["ships"] * dt / 60.0)
        if c["ships"] < FULL[stage]:
            c["next"] += dt * MADE[stage] / WEEK
            while c["next"] >= 1.0 and c["ships"] < FULL[stage]:
                if stage == 5:                           # (its yard has to have something to make them of)
                    takes = TAKE[ds.CLASSES[wing_of(self.rng, 5)[0]]["size"]] * 0.3
                    if c["hoard"] < takes:
                        c["next"] = 1.0
                        break
                    c["hoard"] -= takes
                c["next"] -= 1.0
                c["ships"] += 1
        else:
            c["next"] = 0.0
            if c["ships"] > FULL[stage]:                 # (there's nothing for so many to live on)
                c["ships"] -= self.rng.random() < dt / 60.0
        if stage < 5 and c["hoard"] >= HOARD[stage + 1] and c["ships"] >= 0.9 * FULL[stage]:
            self._clan_expands(i, c)

    def _clan_expands(self, i, c):
        stage, home = c["stage"] + 1, self.systems[c["home"]]
        if stage == 2:
            p = self._clan_settles(c)
            if p is None:                                # (no rock in its belts that would do)
                c["hoard"] = 0.0
                return
            c["base"] = p.id
        c["hoard"] -= HOARD[stage]
        c["stage"] = stage
        self.say({
            2: f"Pirates: the {c['name']} clan has dug itself into an asteroid in {home.name}.",
            3: f"Pirates: big ships have been seen at the {c['name']} clan's new dock, in {home.name}.",
            4: f"Pirates: the {c['name']} clan has a factory now, in {home.name}. It had better be seen to.",
            5: f"Pirates: the {c['name']} clan is building ships of its own in {home.name}, out of everybody else's."
        }[stage])

    def _clan_settles(self, c):
        """A dock on a big rock in one of its belts, and rooms in the rock: its Place, or None."""
        r, s = random.Random(c["seed"]), self.systems[c["home"]]
        for belt in [p for p in self.spots(s.id, "belt") if p.body < 0]:
            got = _big_rock(self, belt, r)
            if got is None:
                continue
            k = got
            w = rockwork.Work(k.seed, k.size, k.good, belt.has)
            foot, high, q, den = _stands(w, k, r)
            turn = r.uniform(0.0, 2 * math.pi)
            t = rockwork.turned_by(k.seed, turn)
            out = ds.add(foot, ds.qturn(q, (0.0, 1.0, 0.0)), high)
            p = self.found_on(s.id, ds.add(k.at, ds.qturn(t, out)), ds.qunit(ds.qmul(t, q)), "dock", high, k.key,
                              "reavers", f"{c['name']} Hold", 1.0)
            p.has.update(turn=turn, den=den)
            p.known = s.seen
            return p
        return None

    # ------------------------------------------------------------------ their bands
    def _clans_crew(self, s):
        """For _crew: whoever sets out to rob a system."""
        for i, c in self.clans.items():                  # (somebody's always at home)
            if c["home"] == s.id and not c.get("gone") and not any(a.job == "den" for a in self.clan_out(i)):
                self._new_den(i, c)
        near = self.clans_near(s.id)
        if not near:
            return
        r = self.rng
        i = near[0] if r.random() < 0.6 else r.choice(near)
        c = self.clans[i]
        here = sum(a.job == "raid" and a.system == s.id for a in self.agents.values())
        bold = self.reaving(s) * (0.7 + 0.25 * c["stage"])
        if r.random() > s.danger * 0.8 * bold or here >= 1 + round(3 * s.danger * bold):
            return
        home, _ = self.clan_fleet(i)
        if c["ships"] < REST * FULL[c["stage"]]:
            return
        wing = wing_of(r, c["stage"])
        if c["stage"] >= 2 and s.danger > 0.5 and self.allows("works") and r.random() < 0.15:
            from . import workships
            wing = [workships.POCKET]
        if home < len(wing) + 4:
            return
        p = self.clan_base(i) or r.choice(self._lurks(c["home"]))
        a = self._new("raid", "reavers", wing, p.id, name=f"{c['name']} band",
                      plan={"home": s.id, "clan": i, "till": self.time + TOUR * r.uniform(0.7, 1.3)})
        if p.system != s.id:
            spots = self.spots(s.id, "belt", "gate") or self.spots(s.id)
            self._send(a, r.choice(spots).id)
        return a

    def _new_den(self, i, c):
        """Those who keep an eye on things at home."""
        home, _ = self.clan_fleet(i)
        r = self.rng
        wing = []
        while len(wing) < min(home, 3 + 2 * c["stage"]):
            wing += wing_of(r, c["stage"])
        wing = sorted(wing[:home], key=lambda k: -ds.CLASSES[k]["long"])[:10]
        if not wing or self.time < c.get("quiet", 0.0):
            return
        c["quiet"] = self.time + 60.0
        belt = [p for p in self.spots(c["home"], "belt") if p.body < 0]
        p = self.places.get(anchorage.rows(self.clan_base(i)) and self.clan_base(i).has["rock"][0]) \
            if self.clan_base(i) else None
        self._new("den", "reavers", wing, (p or (belt or self._lurks(c["home"]))[0]).id, name=f"{c['name']} clan",
                  plan={"home": c["home"], "clan": i})

    def _job_den(self, a):
        """It stays where it is, and mends."""
        a.hull = min(1.0, a.hull + 0.2)
        self._wait(a, 60.0)

    def _clan_home(self, a):
        """Whether a band has had enough, and is on its way home, or back there."""
        i = a.plan.get("clan")
        if i not in self.clans or self.time < a.plan.get("till", 1e18) or a.id in self.live:
            return False
        home = self.clans[i]["home"]
        if a.system == home:
            del self.agents[a.id]
            return True
        p = self.clan_base(i) or self.rng.choice(self._lurks(home))
        if self._send(a, p.id):
            self._wait(a, 30.0)
        else:
            del self.agents[a.id]
        return True


def _big_rock(u, belt, r):
    """A Rock of a belt that's big enough, and not too far out."""
    from .skirmish import rocks
    best, taken = None, {tuple(p.has["rock"]) for p in u.places.values()
                                                if anchorage.is_one(p) and p.has.get("rock")}
    for _ in range(240):
        cell = (r.randrange(-8, 9), r.randrange(-2, 3), r.randrange(-8, 9))
        for k in rocks(belt, cell):
            if BIG[0] <= k.size <= BIG[1] and k.key not in taken and (best is None or k.size > best.size):
                best = k
    return best


def _stands(w, k, r):
    """(a dock's foot, how high it stands, how it's turned, [where the rooms are, how they're turned])."""
    P = w.P.reshape(-1, 3)
    best = None
    for _ in range(12):
        v = ds.unit((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)))
        out = w._out(v)
        why, high, q = anchorage.stand(P, k.size, "capital", ds.mul(v, out), ds.cross(v, (v[1], v[2], v[0])))
        if not why and (best is None or high < best[1]):
            best = ds.mul(v, out), high, q
    if best is None:
        v = max(map(tuple, P.tolist()), key=ds.size)
        q = ds.facing(ds.unit(ds.cross(v, (v[1], v[2], v[0]))), ds.unit(v))
        best = v, 120.0, q
    foot, high, q = best
    up, side = ds.unit(foot), ds.qturn(q, (0.0, 0.0, 1.0))
    way = ds.unit(ds.add(up, side, 62.0 / max(60.0, ds.size(foot))))
    at = ds.mul(way, w._out(way) - 1.2)
    ahead = ds.cross(way, ds.cross(side, way))
    return foot, high, q, [[float(x) for x in at], [float(x) for x in ds.facing(ds.unit(ahead), way)]]


def rooms(name, seed=0):
    """What a clan digs for itself: an airlock, a hall, somewhere to sleep, and a store further down."""
    b, r = hideout.plot(name), random.Random(f"den-{seed}")
    a, e = ("hull", "inside") if r.random() < 0.5 else ("steel", "concrete")
    wide = r.choice((7, 8, 9))
    b.chamber((0, 0, 0), (wide, 3.2, 6), a, e)
    b.airlock((wide / 2 + 1.7, 0, 0), (3.4, 2.8, 2.4), a, e)
    b.chamber((-(wide / 2 + 3), 0, 0), (6, 2.9, 8), a, e)
    b.hatch((-wide / 2, 0.2, 0), (1.2, 2.1, 0.3), e, "black", turn=90)
    b.shaft((-1.5, -5.4, 0), (1.2, 5.8, 1.2), a, "black")
    b.chamber((-1.5, -8.2, 0), (10, 3, 8), a, e)
    for k in range(4):
        b.bunk((-(wide / 2 + 3) + (k % 2 * 2 - 1) * 1.9, 0.2, (k // 2 * 2 - 1) * 2.4), (1.0, 2.0, 2.1), "steel",
               "cloth")
    b.console((1.0, 0.2, -2.2), (1.8, 1.3, 0.9), "steel", "black")
    for k in range(3):
        b.locker((-5.0 + 1.3 * k, -8.0, -3.4), (1.0, 2.0, 0.6), "steel", "black")
    return b


class Dens:
    """What a Scene has of it."""

    def _start_dens(self):
        self._sally, self._seen_dens = 0.0, {}

    def _dens(self):
        """The rocks about that clans live in: kept turned as they were, and dug out."""
        for p in self.near:
            if p.has and "den" in p.has and anchorage.is_one(p):
                k = self.rock_of(p)
                if k is None:
                    continue
                d = (self.rock_kept(k) or {}).get("base")
                whose = "" if p.owner == "you" else p.name if p.owner == "reavers" else p.owner or "nobody"
                if d is None and ds.size(self.rel(k.at)) < 15000.0:
                    self._dig_den(p, k, whose)
                elif d is not None and (d["by"] == "") != (whose == "") and "den" in d:
                    d["by"] = whose
                    self._bases.pop(k.key, None)
                    self.send_base(k.key)

    def _dig_den(self, p, k, whose):
        r = self._worked().setdefault(rockwork.name_of(k.key), {"key": list(k.key), "mined": 0.0})
        r["turn"] = p.has["turn"]
        at, q = p.has["den"]
        made = rooms("hold", p.seed)
        self._keep_rock(k, self.work_on(k))["base"] = {
            "name": p.name, "at": list(at), "q": list(q), "of": hideout.joinery.strip(made), "by": whose, "den": 1,
            "spot": list(ds.sub(k.at, self.u.places[k.key[0]].at)), "system": self.system}
        self.base_done(k)

    def den_near(self, far=20000.0):
        """(the id of the clan whose base you're at, its Place), or (None, None)."""
        for p in self.near:
            i = self.u.clan_of(p) if p.owner == "reavers" else None
            if i is not None and ds.size(self.rel(p.at)) < far:
                return i, p
        return None, None

    def _sallies(self, dt):
        """A base of theirs that's fought sends out what it has."""
        m = next((m for m in self.movers.values() if m.fort and m.side == "reavers" and m.angry), None)
        if m is None or ds.size(m.last) > 25000.0 or self.u.shared is not None and not self.u.shared.leads():
            return
        i = self.u.clan_of(self.u.places.get(m.fort))
        self._sally -= dt
        if i is None or self._sally > 0:
            return
        self._sally = SALLY
        about = sum(o.side == "reavers" and not o.fort and not o.empty for o in self.movers.values())
        wing = wing_of(self.rng, self.u.clans[i]["stage"])
        if about + len(wing) > GUARDS or self.u.clan_fleet(i)[0] - about < len(wing):
            return
        p = self.u.places[m.fort]
        for n, kind in enumerate(wing):
            at = self.space.move(self.out(p, 200.0), (n * 70.0, 40.0 * n, 0.0))
            self._mover(kind, "reavers", at, ds.unit(ds.mul(ds.sub(at, self.ship.at), -1.0)), self.u.clans[i]["name"],
                        mode="fight", quarry=0, angry=True)
        if self.rng.random() < 0.3:
            self.say(p.name, self.rng.choice(SAYS))

    def _reaver_gone(self, m, side, a):
        """A ship of theirs is shot down: the clan it was of has one fewer. a: its Agent, if it had one (the last of its
        wing goes with the Agent: Universe.lost)."""
        u = self.u
        if m.side != "reavers" or not u.has_clans or m.host >= 0 or m.fort or m.name == "Warden":
            return
        if a is not None:
            u.clan_lost(a.plan.get("clan"), 1, side)
        else:
            near = u.clans_near(self.system)
            if near:
                u.clan_lost(near[0], 1, side)


__all__ = ["BOUNTY", "CALLED", "Clans", "Dens", "FULL", "HOARD", "MADE", "WEEK", "rooms", "wing_of"]
