"""Your other ships, for procibattle.universe and procibattle.skirmish: wings and formations, what a ship on her
autopilot can be told and what one with a pilot can, ships carried aboard others and launched from them, and
mercenaries. Standard library only.

    sc = skirmish.Scene(u)
    u.put(c, 2)                            # a ship into the second wing (0: no wing, with you)
    u.form(2, "wall")                      # how that wing keeps together
    sc.command("follow")                   # everybody, on their autopilots or not
    sc.command("attack", 2, target)        # the second wing: a mover's id
    sc.command("dock", c, place.id)        # one ship
    sc.command("screen", 2)                # and what takes a pilot: see TASKS
    u.stow(fighter, carrier); sc.launch(); sc.recover(); sc.switch(fighter)
    u.hire_ship(u.mercenaries(p)[0])

A ship with no pilot does as it's told and shoots back. One with a pilot (procibattle.crew) looks for trouble itself,
keeps to its task, picks its targets with the rest of its wing, dodges, and aims better the better its pilot is.
"""
import math
import random

from . import colossus, crew, deepspace as ds, genome, genomeships, prometheus, prototypes, workships
from .names import Names

add, sub, mul, dot, size, unit = ds.add, ds.sub, ds.mul, ds.dot, ds.size, ds.unit
# what a ship can be told: the words for it, what it means, and whether it takes a pilot
TASKS = {
    "follow": ("Follow me", "Keep in formation, and shoot back", False),
    "hold": ("Hold here", "Stay where they are", False),
    "dock": ("Dock", "Go into the nearest harbour, or the one you've marked", False),
    "attack": ("Attack my target", "Until it's gone", False),
    "salvage": ("Salvage", "Take what's dead out here into her dock: to rebuild, or else for scrap", False),
    "land": ("Back aboard", "Return to the ship they fly from", False),
    "protect": ("Protect me", "Go for whoever's after you, and stay close", True),
    "intercept": ("Intercept", "Meet whoever comes, up to 30 km out", True),
    "screen": ("Fighter screen", "Keep fighters and drones off you", True),
    "missiles": ("Missile screen", "Shoot down whatever's fired at you", True),
    "hunt": ("Attack all enemies", "Anybody hostile, as far as can be seen", True),
    "scout": ("Scout this system", "Look for places we don't know", True),
    "explore": ("Explore", "Go through the gates to systems we haven't seen", True)
}
AWAY = ("scout", "explore")  # those that leave you
FORMS = {"wedge": "Wedge", "line": "Line abreast", "column": "Column", "wall": "Wall", "ring": "Ring", "loose": "Loose"}
WINGS = 6
NAMES = ("With you", "First wing", "Second wing", "Third wing", "Fourth wing", "Fifth wing", "Sixth wing")
CLOSE, OUT = 9000.0, 30000.0  # metres: how near an enemy is before it's gone for, and how far an interceptor goes
FLAK = 3000.0  # how near a missile is shot down
THEIRS = {"carrier": 4, "supercarrier": 7, "greyship": 8}  # fighters other people's launch
HIRED = 1800.0  # seconds a mercenary stays


def place_in(form, i, gap):
    """Where the i-th ship of a formation goes, from its middle: right, up, ahead. gap: metres between ships."""
    side, row = (1 if i % 2 else -1), (i + 1) // 2
    if form == "line":
        return side * row * gap, 0.0, 0.0
    if form == "column":
        return 0.0, 0.0, -i * gap
    if form == "wall":
        n = i % 9
        return (n % 3 - 1) * gap, (n // 3 - 1) * gap, -(i // 9) * gap
    if form == "ring":
        a = 2 * math.pi * (i % 8) / 8 + i // 8 * 0.4
        return math.cos(a) * gap * (1.4 + i // 8), math.sin(a) * gap * (1.4 + i // 8), 0.0
    if form == "loose":
        r = random.Random(i)
        return r.uniform(-2, 2) * gap, r.uniform(-1, 1) * gap, r.uniform(-2, 1) * gap
    return side * row * gap, 0.15 * gap * (row % 2), -row * gap


class Wings:
    """The part of a Universe that has to do with them."""

    def put(self, c, wing):
        c.wing = max(0, min(WINGS, int(wing)))

    def wings(self):
        """{wing: its ships}, those with any, not the one you fly."""
        out = {}
        for c in sorted(self.you.ships, key=lambda c: (c.wing, -ds.spec_of(c.kind)["long"], c.id)):
            if c.id != self.you.ship:
                out.setdefault(c.wing, []).append(c)
        return out

    def form(self, wing, shape=None):
        """The formation a wing keeps, changed if one is given."""
        forms = self.you.more.setdefault("forms", {})
        if shape in FORMS:
            forms[str(wing)] = shape
        return forms.get(str(wing), "wedge")

    def piloted(self, c):
        return any(h.job == "pilot" for h in c.crew)

    def can(self, c, task):
        """Whether a ship could do a thing: its autopilot only knows the simple ones."""
        if task == "land":
            return (h := self.craft(c.home)) is not None and self.fits(c, h)
        if task == "salvage" and not workships.salvages(c.kind):
            return False
        if task == "attack" and not sum(c.guns):
            return False
        if task in ("protect", "intercept", "screen", "missiles", "hunt") and not sum(c.guns):
            return False
        return task in TASKS and (not TASKS[task][2] or self.piloted(c))

    # ------------------------------------------------------------------ ships within ships
    def hangar(self, c):
        """(how many ships a ship carries, how many she can)."""
        from .universe import BERTHS
        if c.kind == prometheus.KIND:  # (what's on her deck takes no room in her pocket)
            return self.pocket(c)
        if ds.base(c.kind) in colossus.CLAMPS or genomeships.suit(c.kind):
            return len(self.aboard(c)), colossus.CLAMPS.get(ds.base(c.kind), ("", 1))[1]
        units = prototypes.UNITS
        return (sum(units[ds.spec_of(o.kind)["size"]] for o in self.aboard(c)),
                prototypes.room(c.kind, BERTHS.get(ds.base(c.kind), 0))[1])

    def fits(self, c, host):
        """Whether there's room for a ship aboard another."""
        from .universe import BERTHS
        if host.kind == prometheus.KIND:
            return self._held_by_her(c, host)
        if (held := self._clamps(c, host)) is not None:
            return held
        z = ds.spec_of(c.kind)["size"]
        some, most = prototypes.room(host.kind, BERTHS.get(ds.base(host.kind), 0))
        if c is host or not some.get(z) or self.aboard(c):
            return False
        return (sum(ds.spec_of(o.kind)["size"] == z for o in self.aboard(host)) < some[z]
                and self.hangar(host)[0] + prototypes.UNITS[z] <= most)

    def aboard(self, c):
        return [o for o in self.you.ships if o.aboard == c.id]

    def stow(self, c, host):
        """A small ship goes aboard a carrier."""
        if not self.fits(c, host) or c.id == self.you.ship:
            return False
        if c.agent or host.agent:
            return False
        if c.system != host.system or c.place != host.place:
            return False
        c.pad = self.free_pad(host, c) if host.kind == prometheus.KIND else 0
        c.aboard = c.home = host.id
        c.order, c.task = "aboard", ""
        return True

    def unstow(self, c):
        """Out again, in harbour."""
        if not c.aboard or not c.place:
            return False
        c.aboard, c.home, c.order = 0, 0, "stay"
        return True

    def _with_her(self, c):
        """Those aboard a ship are where she is."""
        for o in self.aboard(c):
            o.system, o.place = c.system, c.place

    def _gone(self, c):
        """A ship of yours is lost, and those aboard her."""
        if genome.is_ship(c.kind):  # (not that one)
            self.lay_up(c)
            return
        for o in [c, *self.aboard(c)]:
            if genome.is_ship(o.kind):  # (she was aboard)
                self.lay_up(o)
            elif o in self.you.ships:
                self.you.ships.remove(o)
                if o.kind not in ("suit", "boarding pod"):
                    self.say(f"The {o.name} has been lost.")
        for o in self.you.ships:
            if o.home == c.id:
                o.home = 0

    # ------------------------------------------------------------------ mercenaries
    def mercenaries(self, p):
        """Ships for hire at a place, with a pilot and a crew: dicts of kind, name, level, price. They come along for
        half an hour."""
        if p.kind not in ("port", "citadel", "outpost") or self.hostile("you", p.owner) or \
                not self.allows("mercenaries"):
            return []
        from .universe import FACTIONS, SHIPS
        when = int(self.time // HIRED)
        r = random.Random(f"mercs-{self.seed}-{p.id}-{when}")
        names, out = Names(r.randrange(1 << 30), "grand"), []
        gone = self.you.more.get("mercs", {}).get(p.id, [when])
        for i in range(r.randint(2, 4)):
            kind = r.choices(("interceptor", "fighter", "bomber", "corvette", "gunship", "frigate"),
                             (5, 6, 3, 4, 3, 1))[0]
            level = r.choices((1, 2, 3, 4, 5), (2, 4, 4, 2, 1))[0]
            price = round(SHIPS[kind][1]**0.8 * 0.05 * (0.7 + 0.3 * level) / 10) * 10
            m = dict(id=i, kind=kind, name=names.word(), level=level, price=price, place=p.id,
                     style=FACTIONS[p.owner or "league"]["style"], people=FACTIONS[p.owner or "league"]["people"])
            if gone[0] != when or i not in gone[1:]:
                out.append(m)
        return out

    def hire_ship(self, m):
        """One of them, from mercenaries(): the Craft, or None."""
        from .universe import Craft
        if self.you.place != m["place"] or m["price"] > self.you.money:
            return None
        when, taken = int(self.time // HIRED), self.you.more.setdefault("mercs", {})
        if taken.get(m["place"], [None])[0] != when:
            taken[m["place"]] = [when]
        if m["id"] in taken[m["place"]][1:]:
            return None
        taken[m["place"]].append(m["id"])
        self.you.money -= m["price"]
        i, self.next = self.next, self.next + 1
        c = Craft(i, m["kind"], m["style"], m["name"], self.you.system, m["place"], order="follow",
                  hired=self.time + HIRED)
        for job, n in crew.wanted(m["kind"]).items():
            for k in range(n if job != "marine" else 0):
                c.crew.append(crew.Hand(-1 - len(c.crew), m["name"], job, m["level"], crew.RISE[m["level"] - 1],
                                        m["people"], k % 8 + 1))
        self.you.ships.append(c)
        self.note("merc", m["kind"])
        return c

    def _fleet_watch(self, dt):
        """Ships aboard others are looked after, and those hired for a while leave."""
        for c in list(self.you.ships):
            if c.hired and self.time >= c.hired and c.id != self.you.ship:
                self.you.ships.remove(c)
                self.say(f"The {c.name}'s time is up. She has gone her own way.")
            host = self.craft(c.aboard) if c.aboard else None
            if host is not None:
                whole = 60 if prototypes.gift(host.kind) == "dock" else 300
                c.hull = min(1.0, c.hull + dt / whole * (0.3 + crew.skill(host, "engineer")))
                c.missiles = max(c.missiles, 8)

    # ------------------------------------------------------------------ away by themselves
    def _job_scout(self, a):
        """Round the places of a system you don't know yet."""
        new = [p for p in self.spots(a.system) if not p.known]
        here = self.places[a.here]
        for p in new:
            if p is here or math.dist(p.at, here.at) < 4.0e7:
                p.known = True
                self.say(f"The {a.name} has found {p.name}.")
        self._been(a, 6)
        new = [p for p in new if not p.known]
        if new:
            self._send(a, min(new, key=lambda p: math.dist(p.at, here.at)).id)
            return self._wait(a, 15.0)
        self._over(a, f"The {a.name} has seen all there is in {self.systems[a.system].name}.")

    def _job_explore(self, a):
        """The nearest system nobody of yours has seen, and the next."""
        s = self.systems[a.system]
        if not s.seen:
            self._know(a.system)
            self.say(f"The {a.name} has reached {s.name}.")
            self._been(a, 25)
        ways = [w for q in self.systems if not q.seen and (w := self.route(a.system, q.id, "you"))]
        if not ways:
            return self._over(a, f"The {a.name} has nowhere new to go.")
        way = min(ways, key=len)
        self._send(a, self.gate(way[-1], way[-2]).id)
        self._wait(a, 10.0)

    def _been(self, a, n):
        c = self.craft(a.own)
        if c is not None:
            self.learn(c, "pilot", n)

    def _over(self, a, words):
        """It's done, and goes to wait in the nearest harbour."""
        self.say(words)
        c = self.craft(a.own)
        if c is not None:
            c.order = "stay"
        self._berth(a)
        if c is not None:
            self.settle(c)

    def _berth(self, a):
        """An agent of yours off to a harbour, to wait there."""
        a.job = "wait"
        docks = [p for p in self.spots(a.system) if p.dock and not self.hostile("you", p.owner)]
        if docks:
            at = self.where(a)
            self._send(a, min(docks, key=lambda p: math.dist(p.at, at)).id)
        a.plan["until"] = 0.0


class Fleets:
    """The part of a skirmish.Scene that has to do with them."""

    def _start_fleet(self):
        self.tubes, self._tube, self._flak, self._wave = [], 0.0, 0.0, 0
        for c in self.u.you.ships:
            if c.task == "attack":  # (whoever that was)
                c.task = "follow"

    # ------------------------------------------------------------------ orders
    def _who(self, who):
        u = self.u
        if who is None or who == "all":
            return u.followers()
        return [c for c in u.followers() if c is who or c.wing == who]

    def command(self, task, who=None, arg=None):
        """Tells your ships what to do: all of those with you, a wing (its number), or one Craft. arg: a mover's id to
        attack (your target, if none's given), or the id of the place to dock at. Gives those that can and will."""
        u, out = self.u, []
        if task not in TASKS:
            raise ValueError(f"unknown task {task!r}: use one of {list(TASKS)}")
        if task == "attack" and (arg is None or arg not in self.movers):
            arg = self.target
            if arg not in self.movers or self.movers[arg].side == "you":
                return out
        if task == "dock":
            docks = [p for p in u.spots() if p.dock and not u.hostile("you", p.owner)]
            arg = arg or min(docks, key=lambda p: math.dist(p.at, self.ship.at)).id if arg or docks else None
            if arg is None or not u.places[arg].dock or u.places[arg].system != u.you.system:
                return out
        for c in self._who(who):
            if not u.can(c, task):
                continue
            m = next((m for m in self.movers.values() if m.craft == c.id), None)
            if task in AWAY:
                if not u.order(c, task):
                    continue
                if m is not None:
                    self.in_bays(m.id)
                    self.movers.pop(m.id)
            else:
                c.task, c.to = task, arg if task in ("attack", "dock") else None
                if task == "hold":
                    c.to = list(m.ship.at if m is not None else self.ship.at)
                if m is not None:
                    m.think, m.quarry = 0.0, -1
                    m.mode = "follow"
            out.append(c)
        self._form_up()
        return out

    # ------------------------------------------------------------------ keeping together
    def _form_up(self):
        """Everybody's place: each wing in its own formation, the wings about you."""
        mine = {m.craft: m for m in self.movers.values() if m.craft}
        long = self.ship.spec["long"]
        for w, ships in self.u.wings().items():
            there = [(c, mine[c.id]) for c in ships if c.id in mine]
            if not there:
                continue
            gap = 70.0 + max(m.long for _, m in there) * 1.6
            far = long * 0.6 + gap
            middle = (0.0, 0.0, -long * 0.3) if not w else (
                (1 if w % 2 else -1) * far * 1.6 * ((w + 1) // 2), (0.0, 0.4, -0.4)[w % 3] * far, -far * 0.8)
            for i, (c, m) in enumerate(there):
                n = i + 1 if not w else i
                slot = add(middle, place_in(self.u.form(w), n, gap if w else far))
                ahead = {"screen": 900.0, "intercept": 1600.0, "protect": 150.0}.get(c.task, 0.0)
                if ahead:
                    slot = slot[0] * 1.4, slot[1] + 0.2 * abs(slot[0]), long * 0.6 + ahead + 0.3 * slot[2]
                m.slot = slot

    def _join(self, c, at=None, q=None, vel=None):
        """One of yours becomes a real ship, beside you or where she is."""
        self.u._lend()
        side = self.ship.spec["long"] * 0.7 + ds.spec_of(c.kind)["long"] + 80.0
        at = at or self.space.move(self.ship.at, ds.qturn(self.ship.q, (side, 0.0, -side)))
        m = self._mover(c.kind, "you", at, self.ship.ahead, c.name, craft=c.id, mode="follow", changes=c.spec())
        m.hull, m.hurts, m.crewed = m.spec["hull"] * c.hull, c.hurts, 1 + c.skill("engineer")
        m.skill = max((h.level for h in c.crew if h.job == "pilot"), default=0) / crew.TOP
        m.ship.vel = vel or self.ship.vel
        if q is not None:
            m.ship.q = q
        return m

    # ------------------------------------------------------------------ what they do about it
    def _wingman(self, m, far):
        """What one of yours does next: her pilot's idea of her orders, or her autopilot's."""
        u, c = self.u, self.u.craft(m.craft)
        if c is None:  # (sold, or gone her own way)
            m.craft, m.side, m.mode = 0, "league", "go"
            m.goal, m.into = add(m.ship.at, m.ship.ahead, 2.0e5), ""
            return
        task = c.task or "follow"
        if not u.can(c, task):
            task = c.task = "follow"
        rest = {"hold": "hold", "land": "land", "dock": "go", "salvage": "salvage"}.get(task, "follow")
        pick = None
        if task == "attack":
            pick = self.movers.get(c.to)
            if pick is None:
                c.task, c.to, task = "follow", None, "follow"
                self.say(f"The {c.name}", "That's done. Coming back to you.")
        elif task in ("land", "dock"):
            pass
        elif m.armed:
            pick = self._prey(m, c, task)
        if pick is None:
            m.quarry, m.mode = -1, rest
            if task == "dock":
                p = u.places[c.to]
                if m.into != p.id:
                    m.into, m.goal = p.id, self.out(p)
        else:
            m.quarry, m.mode = pick.id, "fight"

    def _prey(self, m, c, task):
        """Who she goes for, if anybody."""
        here = tuple(c.to) if task == "hold" and c.to else m.ship.at
        best = None
        for o in self.movers.values():
            if o is m or not self._foes(m, o) or o.mode == "drift" or self._spared(o):
                continue
            away = size(sub(o.last, m.last))  # from her, and from you
            you = size(o.last)
            small = o.host >= 0 or o.spec["size"] == "S"
            if not m.skill:
                ok = o.quarry in (0, m.id) and away < CLOSE * 0.7 or m.calm < 4 and o.id == m.struck
            elif task == "protect":
                ok = you < CLOSE or o.quarry == 0 and you < OUT / 2
            elif task == "intercept":
                ok = you < OUT
            elif task == "screen":
                ok = small and you < OUT / 2
            elif task == "missiles":
                ok = away < CLOSE / 3
            elif task == "hunt":
                ok = you < 2 * OUT
            elif task == "hold":
                ok = size(self.space.look(here, o.ship.at)) < CLOSE
            else:
                ok = away < CLOSE and you < 1.5 * CLOSE
            if not ok:
                continue
            by = you if task in ("protect", "intercept") else away
            by *= 0.7 if o.quarry == 0 else 1.0
            by *= 0.75 if o.id == m.quarry else 1.0
            if m.skill:  # small ones share them out; big ones all fire at one
                on = sum(x.quarry == o.id and x.craft and x is not m for x in self.movers.values())
                by *= 1 + 0.4 * on if m.spec["size"] in "SM" else 1 / (1 + 0.5 * on)
            if best is None or by < best[0]:
                best = by, o
        return best[1] if best else None

    def _wing_fly(self, m, dt):
        """The ways of flying that only yours have: holding a place, and coming home to a carrier."""
        c, pl = self.u.craft(m.craft), m.pilot
        if m.mode == "salvage":
            return self._salvage_fly(m, dt)
        if m.mode == "hold":
            to = tuple(c.to) if c is not None and c.to and len(c.to) == 3 else m.ship.at
            return pl.fly_to(to, 80.0) if size(self.space.look(m.ship.at, to)) > 300 else pl.hold()
        home = self._home_of(c)
        if home is None:
            if c is not None:
                c.task = "follow"
            m.mode = "follow"
            return pl.hold()
        to = add(self.space.look(m.ship.at, home.at), ds.qturn(home.q, (0.0, -home.spec["long"] * 0.12, 0.0)))
        d = size(to)
        if d < home.spec["long"] * 0.4 + 120:
            if d < 25000 and self._settle(m, c, home):
                return pl.hold()
        v = add(home.vel, to, min(1.0, (120.0 + 0.1 * d) / max(1.0, d)))
        return dict(pl.go(v, pl.aim(to, home.top)), boost=d > 4000)

    def _home_of(self, c):
        """The ds.Ship a small one flies from, if she's here."""
        if c is None or not c.home:
            return None
        if c.home == self.u.you.ship:
            return self.ship
        return next((o.ship for o in self.movers.values() if o.craft == c.home), None)

    def _settle(self, m, c, home):
        """In she goes."""
        host = self.u.craft(c.home)
        if not self.u.stow(c, host):
            c.task, m.mode = "follow", "follow"
            return False
        self.movers.pop(m.id, None)
        if self.target == m.id:
            self.target = None
        self.events.append(("landed-on", c.name, host.name))
        return True

    def _berthed(self, m, p):
        """One of yours has come into the harbour she was sent to."""
        c = self.u.craft(m.craft)
        self.in_bays(m.id)
        self.movers.pop(m.id, None)
        if self.target == m.id:
            self.target = None
        if c is not None:
            c.order, c.task, c.to, c.place, c.at = "stay", "", None, p.id, ()
            self.u._with_her(c)
            self.say(f"The {c.name}", f"In at {p.name}, and tied up.")

    # ------------------------------------------------------------------ carriers
    def launch(self, who=None):
        """Sends off the ships aboard yours, and aboard any that follow you (or only one Craft): how many will go."""
        if self.docked or self.landed or self.ship.stride > 2000:
            return 0
        hosts = [self.u.ship, *self.u.followers()]
        some = [c for h in hosts for c in self.u.aboard(h) if (who is None or c is who) and c.id not in self.tubes]
        some.sort(key=lambda c: (not self.u.piloted(c), c.id))
        self.tubes += [c.id for c in some]
        return len(some)

    def recover(self):
        """Has everybody who flies from a carrier come home to her."""
        n = 0
        self.tubes = []
        for c in self.u.followers():
            if c.home and self.u.can(c, "land"):
                c.task, n = "land", n + 1
        return n

    def _tubes(self, dt):
        """One at a time, from the bay."""
        self._tube -= dt
        if not self.tubes or self._tube > 0:
            return
        self._wave += 1
        self._tube = 0.9 if self._wave % prototypes.WAVE else prototypes.PAUSE  # (the pads are cleared)
        c = self.u.craft(self.tubes.pop(0))
        if c is None or not c.aboard:
            return
        home = self._home_of(c)
        if home is None or home.stride > 2000:
            return
        i = self.u.clamp_of(self.u.craft(c.aboard), c)
        c.aboard, c.order, c.task, c.place = 0, "follow", "", ""
        long = home.spec["long"]
        way = 1 if len(self.tubes) % 2 else -1
        at = self.space.move(home.at, ds.qturn(home.q, (way * long * 0.16, -long * 0.12 - 8.0, long * 0.1)))
        q, off = home.q, (way * 30.0, -12.0, 60.0)
        if i >= 0:  # (let go of, where it's held)
            p, turn = colossus.hold_of(home.kind, i)
            at, q = self.space.move(home.at, ds.qturn(home.q, p)), ds.qmul(home.q, turn)
            off = (math.copysign(14.0, p[0]), 0.0, 0.0) if p[0] and home.kind != prometheus.KIND else \
                (0.0, 14.0 if p[1] > 0 or home.kind == prometheus.KIND else -14.0, 0.0)
        m = self._join(c, at, q, add(home.vel, ds.qturn(home.q, off)))
        self.events.append(("launch", self.rel(m.ship.at), c.name))
        self._form_up()

    def switch(self, c):
        """You go, in space, from a carrier to a ship aboard her, or land on a carrier of yours in the small one you
        fly: whether you did."""
        u, old, s = self.u, self.u.ship, self.ship
        if self.docked or self.landed or c is old or s.stride > 2000 or self.suited or self.podded:
            return False
        if c.aboard == old.id:
            long, i = s.spec["long"], u.clamp_of(old, c)
            at = self.space.move(s.at, ds.qturn(s.q, colossus.clear_of(s.kind, i) if i >= 0 else
                                                (0.0, -long * 0.12 - 12.0, long * 0.1)))
            c.aboard, c.order, c.task, old.order, old.task = 0, "stay", "", "follow", ""
            c.home, was = old.id, (s.at, s.q, s.vel)
            vel = add(s.vel, ds.qturn(s.q, (0.0, -14.0, 50.0)))
            self._change(old, c, at, vel)
            self._join(old, *was)
        else:
            m = next((m for m in self.movers.values() if m.craft == c.id), None)
            if m is None or not u.fits(old, c) or size(m.last) > self.landing(m):
                return False
            self.in_bays(0)
            self.in_bays(m.id)
            self.movers.pop(m.id)
            c.order = "stay"
            self._change(old, c, m.ship.at, m.ship.vel, m.ship.q)
            old.system = c.system
            u.stow(old, c)
        self._form_up()
        self.events.append(("switched", c.name))
        return True

    def landing(self, m):
        """How near a carrier has to be to be landed on."""
        return m.long * 0.6 + 400.0

    def lands_on(self):
        """The Craft of a carrier near enough to land on, in a small ship, or None."""
        if self.docked or self.suited or self.podded:
            return None
        for m in self.movers.values():
            c = self.u.craft(m.craft) if m.craft else None
            if c is not None and size(m.last) < self.landing(m):
                if self.u.fits(self.u.ship, c):
                    return c
        return None

    def _change(self, old, new, at, vel, q=None):
        """You're at another ship's controls, out here."""
        old.hull = self.hull
        self.in_bays(0)
        self.u.you.ship = new.id
        self.u._change_over(old, new)
        self.u._lend()
        s = ds.Ship(new.kind, self.space, at=at, ahead=self.ship.ahead, **new.spec())
        s.vel, s.q = vel, q or self.ship.q
        self.ship, self.pilot, self.tow, self.setting, self.rising = s, ds.Pilot(s), None, None, None
        self.hull, self.shield, self.auto = new.hull, 1.0, None
        s.sense()
        for m in self.movers.values():
            m.last = self.rel(m.ship.at)

    # ------------------------------------------------------------------ now and then
    def _flak_step(self, dt):
        """Ships told to be a missile screen shoot missiles down: the better their gunners, the more often."""
        for m in self.movers.values():
            if not m.craft or not m.skill:
                continue
            c = self.u.craft(m.craft)
            if c is None or c.task != "missiles":
                continue
            m.watch -= dt
            if m.watch <= 0:
                b = self._incoming(m, FLAK)
                m.watch = 0.2
                if b is not None:
                    m.watch = 1.4 / (1 + c.skill("gunner") + m.skill) / (1 + 0.15 * sum(m.guns))
                    self.events.append(("zap", m.last, b.at, "you"))
                    self._burst(b)

    def _their_wings(self):
        """Other people's carriers send out fighters when it comes to it."""
        flying = sum(m.lead > 0 and not m.agent for m in self.movers.values())
        for m in list(self.movers.values()):
            if m.side == "you" or m.mode != "fight" or flying > 20 or m.ghost or m.whose >= 0:
                continue
            most = THEIRS.get(ds.base(m.kind), 0) if m.host < 0 and not m.fort else 0
            if prototypes.has(m.kind, "hangar"):
                most = max(4, most * 2)
            if m.sent >= most or size(m.last) > OUT:
                continue
            m.sent += 1
            flying += 1
            at = self.space.move(m.ship.at, ds.qturn(m.ship.q, (m.long * 0.16 * (-1)**m.sent, -m.long * 0.14, 0.0)))
            f = self._mover("greydart" if m.kind == "greyship" else "fighter", m.side, at, m.ship.ahead,
                            f"{m.name}'s fighter", lead=m.id, mode="fight",
                            slot=((-1)**m.sent * (m.long * 0.5 + 90.0 * m.sent), 60.0, 0.0), angry=m.angry)
            f.quarry, f.ship.vel = m.quarry, m.ship.vel
