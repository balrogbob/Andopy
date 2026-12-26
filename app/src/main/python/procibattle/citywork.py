"""Work in a cyber city (procibattle.cybercity): what's to be had over its counters, and the people worth knowing, whose
stories go on from one favour to the next (procibattle.citytales). A part of every outland.Outland.

    desk = land.desk(door)                       # who to ask for work behind a door of the city: give it to
    land.board()
    land.board(desk), land.accept(job)           # like any other errands; .drop() and paying are the Universe's
    land.contacts()                              # [Contact]: .key .name .trade .door .step (of 5) .known .ready
    land.talk_to("doctor")                       # (what they say, a job they have for you or None)
    land.job_leg(job)                            # (its words, (x, z) in the city or None, seconds left or None)
    land.near()                                  # things of kind "leg": something to pick up, somebody to talk to
    for e in land.take(): ...                    # ("leg", job, words), ("words", who, text), ("friend", contact, text)

A job of a city's is one of u.you.jobs with "legs" (see citytales) and "leg", which of them it's at: so it's saved with
everything else. PERKS are what those who've become friends do for you. Standard library only.
"""
import math
import random
from dataclasses import dataclass

from . import citycars, cybercity, deepspace as ds
from .citytales import FIRST, TALES
from .names import Names

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
PEOPLES = ("human", "human", "patched", "aumbrel", "cut", "human")
NEAR, STAY = 9.0, 26.0  # metres: having got somewhere, and being about it still
DESKS = {  # which doors have work, and of what kinds
    "police": ("bounty", "bounty", "repossess", "den"), "office": ("courier", "fare", "guard", "courier"),
    "bar": ("bounty", "collect", "getaway", "guard"), "mega": ("courier", "fare", "bounty", "errand"),
    "clinic": ("medicine", "fare", "medicine"), "parts": ("courier", "collect"), "cars": ("repossess", "getaway"),
    "guns": ("bounty", "guard"), "food": ("courier", "errand"), "outfit": ("courier",), "gear": ("collect", "errand")
}
ANY = ("market", "park", "plaza", "flats", "towers", "works", "villas")


@dataclass
class Desk:
    """Somebody behind a counter who has work: a giver for Outland.board()."""
    id: str
    name: str
    way: tuple
    owner: str
    door: cybercity.Door
    place: object
    kind: str = "desk"


@dataclass
class Contact:
    key: str
    name: str
    trade: str
    people: str
    role: str
    seed: int
    door: cybercity.Door
    step: int  # how many chapters are done
    known: bool
    busy: bool  # you have a job of theirs
    met: bool = False

    @property
    def ready(self):
        return self.known and not self.busy and self.step < len(TALES[self.key].chapters)


class Fixers:
    """What an Outland has of it."""

    # ------------------------------------------------------------------ who's who
    def contacts(self):
        w = self.city
        if w is None:
            return []
        memo = self.__dict__.setdefault("_people", {})
        if w.p.id not in memo:
            r, some, used = random.Random(f"contacts-{w.p.seed}"), [], set()
            names = Names(r.randrange(1 << 30), "grand")
            for key, t in TALES.items():
                doors = [q for q in w.c.doors if q.what == t.door and q.index not in used] or \
                    [q for q in w.c.doors if q.index not in used]
                doors.sort(key=lambda q: math.hypot(*q.at))
                q = r.choice(doors[:max(1, len(doors) // 2)])
                used.add(q.index)
                some.append((key, names.word(), t.trade, r.choice(PEOPLES), t.role, r.randrange(1, 9), q))
            memo[w.p.id] = some
        ties = self.city_state()["ties"]
        busy = {j.get("tale") for j in self.u.you.jobs if j.get("city") == w.p.id}
        out = []
        for row in memo[w.p.id]:
            t = ties.get(row[0], {})
            out.append(Contact(*row, t.get("step", 0), row[0] in FIRST or bool(t), row[0] in busy, bool(t.get("met"))))
        return out

    def contact(self, key):
        return next((q for q in self.contacts() if q.key == key), None)

    def contact_at(self, index):
        """Whoever's to be found behind a door."""
        return next((q for q in self.contacts() if q.door.index == index), None)

    def _say(self, text, key=""):
        w = self.city
        g = w.c.gangs
        return text.replace("{gang0}", f"the {g[0]}").replace("{gang1}", f"the {g[1]}").replace(
            "{gang2}", f"the {g[2]}").replace("{city}", w.p.name)

    def talk_to(self, key):
        """(what they say, the job they have for you, or None)."""
        q, t = self.contact(key), TALES[key]
        tie = self.city_state()["ties"].setdefault(key, {"step": 0})
        first, tie["met"] = not tie.get("met"), True
        if q.busy:
            return "You're still here? Then it isn't done.", None
        if q.step >= len(t.chapters):
            return self._say(t.friend), None
        c = t.chapters[q.step]
        words = self._say(c.text)
        words = words[0].upper() + words[1:]
        r = random.Random(f"tale-{self.city.p.seed}-{key}-{q.step}")
        j = self._city_job(f"t-{self.city.p.id}-{key}-{q.step}", c.title, words, c.legs, c.pay, r, q.door, tale=key,
                           who=q.name)
        return (self._say(t.hello) + " " if first else "") + words, j

    # ------------------------------------------------------------------ making jobs of legs
    def spot_for(self, where, r, home=None, off=None):
        """((x, z), words) of a place in the city, by citytales' words for one. off: not too near this."""
        c = self.city.c
        if where == "home" and home is not None:
            return _before(home), home.name
        kind, _, more = where.partition(":")
        if kind == "door":
            some = [q for q in c.doors if q.what == more and (home is None or q.index != home.index)] or c.doors
            off = off or (0.0, 0.0)
            some = sorted(some, key=lambda q: math.dist(q.at, off))
            q = r.choice(some[:max(1, len(some) * 2 // 3)])
            return _before(q), q.name
        if kind == "den" and more:
            cells = [c.dens[int(more) % len(c.dens)]]
        else:
            cells = [q for q in c.cells.values() if q.kind == kind and c.block_of(q).nooks]
        cells = cells or [q for q in c.cells.values() if c.block_of(q).nooks]
        if off is not None and len(cells) > 2:
            cells = [q for q in cells if math.dist(q.at, off) > 180] or cells
        if home is not None:  # (not the far end of the city, as a rule)
            cells = sorted(cells, key=lambda q: math.dist(q.at, home.at))[:max(3, len(cells) // 2)]
        q = r.choice(cells)
        name = f"{cybercity.KINDS[q.kind][0]}, {cybercity.DISTRICTS[q.district]}"
        return c.spot(q, r.choice(c.block_of(q).nooks)), name

    def _city_job(self, i, title, text, legs, pay, r, door, **more):
        """One of a city's jobs, its places picked."""
        w, out, last = self.city, [], tuple(door.at)
        at = {}
        for leg in legs:
            leg = list(leg)
            also = leg.pop() if isinstance(leg[-1], dict) else {}
            do = leg.pop(0)
            q = {"do": do, **also}
            if do == "lose":
                q["say"], q["heat"] = leg
            else:
                where = leg.pop(0)
                if where not in at or do in ("go", "drive") and where not in ("home",) and math.dist(at[where][0],
                                                                                                     last) \
                        < 60 and where.partition(":")[0] != "den":
                    at[where] = self.spot_for(where, r, door, last)
                q["at"], q["by"] = list(at[where][0]), at[where][1]
                last = tuple(q["at"])
                if do == "meet":
                    q["who"], q["say"], q["words"] = leg[0], leg[1], self._say(leg[2])
                else:
                    q["say"] = leg.pop(0)
                    if do == "take":
                        q["n"] = leg[0] if leg else 0
                    elif do == "clear":
                        q["n"] = leg[0]
                    elif do == "car":
                        q["kind"] = leg[0]
                    elif do == "hold":
                        q["secs"], q["waves"] = leg
            q["say"] = self._say(q["say"])
            out.append(q)
        u = self.u
        return dict(id=i, kind="city", title=title, text=text, goal=u._goal("cityjob", i), pay=float(pay), like=0.01,
                    owner=w.p.owner or "league", back=False, until=0.0, foot=True, city=w.p.id, legs=out, leg=0,
                    seed=r.randrange(1 << 20), mark={"on": self.key, "way": list(w.way(*out[0].get("at", door.at)))},
                    **{"from": w.p.id}, **more)

    # ------------------------------------------------------------------ over the counter
    def desk(self, door):
        w = self.city
        return Desk(f"{w.p.id}/d{door.index}", door.name, tuple(w.way(*door.at)), w.p.owner, door, w.p)

    def _desk_board(self, desk):
        """Three or four things to do, other ones each quarter of an hour."""
        w, u = self.city, self.u
        if w is None:
            return []
        turn = int(u.time // 900)
        r = random.Random(f"desk-{desk.id}-{turn}")
        have = {j["id"] for j in u.you.jobs} | set(self.f["errands"])
        out = []
        for i in range(3 + (desk.door.what in ("police", "mega", "office"))):
            kind = r.choice(DESKS.get(desk.door.what, ("courier", "errand")))
            j = self._odd_job(kind, r, desk, f"c-{desk.id}-{turn}-{i}")
            if j["id"] not in have:
                out.append(j)
        return out

    def _odd_job(self, kind, r, desk, i):
        c, q = self.city.c, desk.door
        g = r.randrange(len(c.dens))
        gang = f"the {c.gangs[g]}"
        n = r.randrange(3, 7)
        a, b = r.sample(ANY, 2)
        if kind == "courier":
            what = r.choice(("a sealed case", "a hat box, and don't shake it", "soup, for somebody's father",
                             "two keys and a note", "a violin", "somebody's teeth", "a very small engine"))
            to = r.choice(("door:office", "door:bar", "door:home", "door:clinic", "door:villa", "door:food",
                           "door:gear"))
            title, text = "By hand", f"It's {what}. They've been waiting, and they've started ringing up."
            legs, pay = [("go", to, "Deliver it", {"time": 60})], 260
        elif kind == "errand":
            who = r.choice(("my brother", "an old colleague", "the woman who has my umbrella", "my landlord"))
            title = "A word with somebody"
            text = f"Would you go and ask {who} something for me? I'd go, but we aren't speaking."
            legs = [("meet", a, who.replace("my ", "the ").replace("woman who has the ", "woman with the "),
                     "Have a word",
                     r.choice(("Tell them yes. No, tell them perhaps. ... Tell them yes.",
                               "After eleven years? Tell them it's under the mat, where it's always been.",
                               "I'll say it to their face. Tell them Thursday."))),
                    ("go", "home", "Go back with the answer")]
            pay = 340
        elif kind == "fare":
            title = "Somebody to be driven"
            text = r.choice(("They've missed the last tram, and they tip.",
                             "It's a wedding, and they're the one getting "
                             "married.", "They'd like to go round by the park, if you've time. They haven't."))
            legs, pay = [("ride", a, "Pick them up (you need a car)"),
                         ("drive", b, "Drive them there", {"time": 100})], 520
        elif kind == "guard":
            title = "Till the shutters are down"
            text = f"Somebody told {gang} that we've had a good week. Stand out there while we lock up."
            legs, pay = [("hold", "home", "Keep them out", 45 + 10 * r.randrange(3), 2 + (n > 4), {"gang": g})], 1250
        elif kind == "bounty":
            title = f"{n} of {gang}"
            text = r.choice((f"They've taken a corner that isn't theirs. {n} of them."
                                "Nobody'll ask you anything after.",
                             "There's a price on it, and it's per head. I don't write the notices."))
            legs, pay = [("clear", a, "Clear the corner", n, {"gang": g})], 210 * n + 100
        elif kind == "den":
            title = f"The house of {gang}"
            text = "Everyone knows where it is. That's what makes it embarrassing. Go in, and be thorough."
            legs = [("clear", f"den:{g}", "Clear them out", 8, {"gang": g}),
                    ("take", f"den:{g}", "Take the ledger"), ("go", "home", "Bring it back")]
            pay = 2900
        elif kind == "repossess":
            car = r.choice(("saloon", "van", "skimmer", "runabout"))
            title = f"One {citycars.CARS[car][0].lower()}, unpaid for"
            text = "Three letters, and never a reply. It's ours, on paper. Get it back here off paper."
            legs, pay = [("car", a, "Find it and get in", car), ("bring", "home", "Bring it back")], 780
        elif kind == "getaway":
            car = r.choice(("saloon", "glider", "skimmer"))
            title = "It's only driving"
            text = "The car's hot, and it has to cool. You'll have company. Lose them, and leave it where I say."
            legs = [("car", a, "Get into the car", car), ("lose", "Lose the police", 2.0 + r.randrange(2)),
                    ("bring", b, "Leave it there")]
            pay = 1700
        elif kind == "collect":
            title = "Something they won't miss"
            text = f"{gang.capitalize()} have a crate of ours. They'll say it's theirs. It has our name on the bottom."
            legs, pay = [("take", a, "Get the crate", n, {"gang": g}), ("go", "home", "Bring it back")], 260 * n + 200
        else:  # medicine
            title = "It can't wait for the morning"
            text = r.choice(("There's a woman in the flats who can't come in, and this keeps for four minutes.",
                             "They're out of it at the other end of town. We've one left. Run."))
            legs, pay = [("go", r.choice(("flats", "villas", "door:clinic", "door:home")), "Get it there",
                          {"time": 60})], 480
        far, last = 0.0, q.at
        j = self._city_job(i, title, text, legs, pay, r, q)
        for leg in j["legs"]:
            if "at" in leg:
                far += math.dist(leg["at"], last)
                last = leg["at"]
        j["pay"] = float(round((pay + far * 0.35) / 10) * 10)
        return j

    # ------------------------------------------------------------------ doing them
    def city_jobs(self):
        w = self.city
        return [j for j in self.u.you.jobs if j.get("legs") and j.get("city") == w.p.id] if w is not None else []

    def job_leg(self, j):
        """(its words, where in the city or None, seconds left or None) of what's next in a job."""
        leg = j["legs"][min(j["leg"], len(j["legs"]) - 1)]
        s = self.legs.get(j["id"], {})
        left = j.get("left")
        if leg["do"] == "hold" and s.get("held") is not None:
            left = max(0.0, leg["secs"] - s["held"])
        words = leg["say"]
        if leg["do"] == "lose" and self.heat <= 0 and not s.get("on"):
            words = leg["say"]
        return words, tuple(leg["at"]) if "at" in leg else None, left

    def _leg_begins(self, j, leg, x, z):
        """You're near enough that whatever's there ought to be there."""
        w, r = self.city, random.Random(f"{j['seed']}-{j['leg']}")
        s = self.legs[j["id"]]
        s["on"] = True
        do, at, key = leg["do"], leg.get("at"), f"job{j['id']}/{j['leg']}"
        gang = leg.get("gang")
        if gang is None:
            c = w.c.cell_at(*at) if at else None
            gang = c.gang if c is not None and c.gang >= 0 else r.randrange(len(w.c.dens))
        s["key"], s["gang"] = key, gang
        if do in ("take", "clear") and leg.get("n"):
            self.gangers(gang, at, leg["n"], key, r)
        if do in ("meet", "ride"):
            look, seed = self._looks(w, r.randrange(12))
            m = self._mob("folk", w.out(at[0], cybercity.KERB, at[1]), seed, 80.0, site=w.p.id,
                          name=leg.get("who", "your passenger"),
                          look=dict(look, town=w.p.id, street=True, stays=True, block=(0, 0), job=j["id"]))
            s["mob"] = m.id
        if do == "car":
            s["yaw"] = r.randrange(4) * math.pi / 2
        if do == "lose":
            st = self.city_state()
            st["heat"] = max(st["heat"], float(leg["heat"]))
            self._police_t, self._quiet = 0.0, 0.0
            self.events.append(("heat", st["heat"]))

    def _leg_done(self, j):
        s = self.legs.pop(j["id"], {})
        for m in self.mobs.values():
            if m.look.get("job") == j["id"]:
                m.look.pop("stays", None)
                m.look.pop("job")
                c = self.city.c.cell_at(*self.city.xz(unit(m.p)))
                m.look.update(block=c.key if c else (0, 0), on=1, corner=0)
        j["leg"] += 1
        j.pop("left", None)
        if j["leg"] >= len(j["legs"]):
            self._city_job_done(j)
            return s
        leg = j["legs"][j["leg"]]
        if "at" in leg:
            j["mark"]["way"] = list(self.city.way(*leg["at"]))
        self.events.append(("leg", j, leg["say"]))
        return s

    def _city_job_done(self, j):
        u, st = self.u, self.city_state()
        self.legs.pop(j["id"], None)
        u.note("cityjob", j["id"])
        st["done"] += 1
        key = j.get("tale")
        if not key:
            return
        t, tie = TALES[key], st["ties"].setdefault(key, {"step": 0})
        after = self._say(t.chapters[tie["step"]].after)
        tie["step"] += 1
        u.note("tale", key)
        self.events.append(("words", j.get("who", ""), after[0].upper() + after[1:]))
        if tie["step"] == 2 and t.then and t.then not in st["ties"]:  # they tell somebody about you
            st["ties"][t.then] = {"step": 0}
            q = self.contact(t.then)
            self.events.append(("friend", q, f"{q.name}, a {q.trade.lower()} at {q.door.name}, has heard of you"))
        if tie["step"] >= len(t.chapters) and t.perk[0] not in st["perks"]:
            st["perks"].append(t.perk[0])
            self.events.append(("friend", self.contact(key), t.perk[1]))
            u.note("friend", key)
            if all(q in st["perks"] for q in (o.perk[0] for o in TALES.values())):
                u.note("citizen", self.city.p.id)

    def _leg_fails(self, j, why):
        self.legs.pop(j["id"], None)
        self.u.drop(j, why)
        self.events.append(("failed", j, why))

    def _legs_step(self, dt):
        """How your jobs here are coming on."""
        w = self.city
        for i in [i for i in self.legs if not any(j["id"] == i for j in self.u.you.jobs)]:
            self.legs.pop(i)
        jobs = self.city_jobs()
        if not jobs:
            return
        x, y, z = w.inn(self.p)
        car = self.mech if self.mech is not None and self.mech["kind"] in citycars.CARS else None
        for j in jobs:
            leg = j["legs"][j["leg"]]
            s = self.legs.setdefault(j["id"], {})
            at = leg.get("at")
            far = math.dist((x, z), at) if at else 0.0
            if leg.get("time") and "left" not in j:
                last = j["legs"][j["leg"] - 1].get("at") if j["leg"] else (x, z)
                j["left"] = max(float(leg["time"]), 45.0 + math.dist(last or (x, z), at) * 1.3 / 9.0)
            if "left" in j:
                j["left"] -= dt
                if j["left"] <= 0:
                    self._leg_fails(j, "Too late")
                    continue
            if not s.get("on"):
                if far < 105 and y < 40:
                    self._leg_begins(j, leg, x, z)
                continue
            do, low = leg["do"], y < 5.0
            if do in ("go", "drive"):
                still = do == "go" or car is not None and self.speed < 2.0
                if do == "drive" and not j.get("rider"):
                    still = False
                if far < NEAR and low and still:
                    if do == "drive":
                        self._sets_down(j)
                    self._leg_done(j)
            elif do == "ride":
                m = self.mobs.get(s.get("mob"))
                if m is None and far < 60:
                    s["on"] = False
                elif car is not None and far < NEAR and self.speed < 1.5 and low:
                    if m is not None:
                        del self.mobs[m.id]
                    j["rider"] = dict(m.look, seed=m.seed) if m is not None else {"seed": 1}
                    for k in ("job", "stays", "block"):
                        j["rider"].pop(k, None)
                    self._leg_done(j)
            elif do == "bring":
                if car is None or car.get("job") != j["id"]:
                    if not any(q.get("job") == j["id"] for q in self.u.mechs):
                        self._leg_fails(j, "The car's lost")
                elif far < NEAR and low and self.speed < 2.0:
                    self.get_off()
                    if car in self.u.mechs:
                        self.u.mechs.remove(car)
                    self._mechs_about()
                    self._leg_done(j)
            elif do == "clear":
                if far > 150:  # (they're left behind, and will be there again when you are)
                    s["on"] = False
                    for m in [m for m in self.mobs.values() if m.site == s["key"]]:
                        del self.mobs[m.id]
                elif not any(m.site == s["key"] and m.mode != "down" for m in self.mobs.values()):
                    self._leg_done(j)
            elif do == "hold":
                self._hold(j, leg, s, far, dt)
            elif do == "lose" and self.heat <= 0:
                self._leg_done(j)
            elif far > 180 and do in ("take", "meet"):
                s["on"] = False

    def _hold(self, j, leg, s, far, dt):
        if far > 80:
            s.update(on=False, held=None)
            for m in [m for m in self.mobs.values() if m.site == s["key"]]:
                del self.mobs[m.id]
            return
        if far < STAY:
            s["held"] = (s.get("held") or 0.0) + dt
        held = s.get("held") or 0.0
        every = leg["secs"] / leg["waves"]
        if held >= s.get("wave", 0) * every and s.get("wave", 0) < leg["waves"] and far < STAY:
            s["wave"] = s.get("wave", 0) + 1
            a = self.rng.uniform(0, 6.283)
            for _ in range(12):
                q = leg["at"][0] + math.sin(a) * 42, leg["at"][1] + math.cos(a) * 42
                if self.city.c.free(*q, 1.0):
                    break
                a += 0.55
            for m in self.gangers(s["gang"], q, 2 + s["wave"] // 2 + (leg["waves"] > 3), s["key"], self.rng, True):
                m.home = self.p
            self.events.append(("alarm", 0))
        if held >= leg["secs"] and not any(m.site == s["key"] and m.mode != "down" and math.dist(m.p, self.p) < 90
                                           for m in self.mobs.values()):
            self._leg_done(j)

    def _sets_down(self, j):
        k, w = j.pop("rider"), self.city
        x, _, z = w.inn(add(self.p, self.right(), 2.6))
        c = w.c.cell_at(x, z)
        self._mob("folk", w.out(x, 0.1, z), k.pop("seed", 1), 80.0, site=w.p.id, name="your passenger",
                  look=dict(k, town=w.p.id, street=True, block=c.key if c else (0, 0), on=1))

    def _leg_things(self):
        """For near(): what your jobs have for you to pick up, get into or talk to."""
        from .outland import Thing
        w, out = self.city, []
        for j in self.city_jobs():
            leg, s = j["legs"][j["leg"]], self.legs.get(j["id"], {})
            if not s.get("on") or leg["do"] not in ("take", "meet", "car"):
                continue
            at = leg["at"]
            p = w.out(at[0], 0.3, at[1])
            if math.dist(p, self.p) > 7:
                continue
            word = {"take": "pick it up", "meet": f"talk to {leg.get('who')}",
                    "car": f"get into the {citycars.CARS.get(leg.get('kind'), ('car',))[0].lower()}"}[leg["do"]]
            out.append(Thing(f"leg{j['id']}", "leg", p, word, None, 1, 4.6 if leg["do"] == "car" else 3.4, dict(job=j)))
        return out

    def leg_marks(self):
        """[(what, x, z, yaw in radians, kind)] for whoever draws it: "case" to pick up, and "car" to get into."""
        out = []
        for j in self.city_jobs():
            leg, s = j["legs"][j["leg"]], self.legs.get(j["id"], {})
            if s.get("on") and leg["do"] in ("take", "car"):
                out.append(("case" if leg["do"] == "take" else "car", *leg["at"], s.get("yaw", 0.0),
                            leg.get("kind", "")))
        return out

    def _use_leg(self, t):
        j = t.more["job"]
        if j not in self.u.you.jobs:
            return ""
        leg, s, w = j["legs"][j["leg"]], self.legs.get(j["id"], {}), self.city
        if leg["do"] == "meet":
            self.events.append(("words", leg["who"][0].upper() + leg["who"][1:], leg["words"]))
        elif leg["do"] == "take":
            for m in self.mobs.values():
                if m.site == s.get("key") and m.mode not in ("down", "fight"):
                    m.mode, m.t = "fight", 0.0
        else:
            m = self.u.new_mech(leg["kind"], "city", {}, stolen=True)
            m.update(paint=j["seed"] % citycars.PAINTS, job=j["id"], at=[self.system, self.body, *w.way(*leg["at"])],
                     way=list(w.turn(s.get("yaw", 0.0))))
            self._leg_done(j)
            self.climb(m)
            return "mech"
        self._leg_done(j)
        return "leg"

    def _startle_city(self):
        """A shot's been fired in the street."""
        if self.city is None:
            return
        fight = any(m.kind in ("ganger", "raider") and m.mode == "fight" for m in self.mobs.values())
        for m in self.mobs.values():
            if m.kind == "folk" and m.mode != "flee" and math.dist(m.p, self.p) < 55:
                m.mode, m.t = "flee", self.rng.uniform(5.0, 9.0)
            elif m.kind == "police" and not fight and m.mode != "down" and self.heat <= 0 and \
                    math.dist(m.p, self.p) < 60:
                self.crime(0.8, sure=True)

    def _visit_city(self, p):
        """For _around: it's marked as seen, once you're in it."""
        far = math.dist(p.way, self.up) * self.R
        edge = cybercity.plan(p.seed, p.has["city"]["km2"]).reach
        if far < edge + 420:
            self.layout(p)
            self.town_mobs.setdefault(p.id, [])
            if far < edge and self.marks.get(p.id) != 1:
                self.marks[p.id] = 1
                p.known = True
                self.u.note("visit", p.id)
                self.u.note("city", p.id)
                self.events.append(("town", p))
        elif p.id in self.town_mobs:
            self.town_mobs.pop(p.id)
            self.marks.pop(p.id, None)


def _before(door, off=4.0):
    a = math.radians(door.yaw)
    return door.at[0] + math.sin(a) * off, door.at[1] + math.cos(a) * off


__all__ = ["Contact", "DESKS", "Desk", "Fixers"]
