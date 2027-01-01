"""Crews and marines for the ships of a procibattle.universe: people hired in harbours and towns, each with a name, a
job, a level from 1 to 5, experience, and a wage. They learn by doing, are promoted by you (and paid more), and walk off
if they aren't paid. A fighter has a seat for one; a dreadnought sails with hundreds. Standard library only.

    p = u.places[u.you.place]
    u.recruits(p)                          # who's looking for work here: Hands, with .name, .job, .level, .wage, .fee
    u.hire(u.recruits(p)[0], c)            # one of them, or as many as there are and she has room for:
    u.hire_many("gunner", 20, c); u.hire_many("marine", 10, c)
    c.skill("gunner")                      # 0 to 1: how well that's done aboard
    for h in u.risers(c): u.promote(h)     # those who've learnt enough for the next level
    u.move(h, a, b); u.dismiss(h, c); u.payroll()

What they do: pilots fly a ship you're not in, and handle her better when you are; gunners make every shot tell;
engineers bring shields up sooner and mend the hull under way; pursers get better prices; marines guard a ship, and
board others.
"""
import random
from dataclasses import dataclass, replace

from . import deepspace as ds, prototypes, robots
from .names import Names

# each job: what it's called, the wage at level 1 (each payday), and what it's for
JOBS = {
    "pilot": ("Pilots", 40, "Fly her when you don't; handle her better when you do"),
    "gunner": ("Gunners", 24, "Up to 40% more from every gun and turret"),
    "engineer": ("Engineers", 28, "Shields back up to twice as soon, and the hull mended under way"),
    "purser": ("Pursers", 30, "Up to 3% better prices, bought and sold"),
    "marine": ("Marines", 34, "Guard her, and board others")
}
ONE = {"pilot": "Pilot", "gunner": "Gunner", "engineer": "Engineer", "purser": "Purser", "marine": "Marine"}
RISE = (0, 100, 300, 700, 1500)  # the experience each level takes
PAY = (1.0, 1.6, 2.5, 3.8, 5.5)  # and how many times the first wage it's paid
TOP = len(RISE)
PAYDAY = 600.0  # seconds
FEE = 10  # wages, times the level, to sign somebody on
PATIENCE = 3  # paydays missed before they walk off
# berths for crew (yours is one of them) and bunks for marines
BERTHS = {
    "scout": (1, 0), "interceptor": (1, 0), "shuttle": (2, 2), "fighter": (1, 0), "bomber": (2, 0), "courier": (3, 2),
    "corvette": (8, 6), "gunship": (12, 12), "marauder": (10, 30), "colossus": (6, 0),
    "chimera": (4, 0), "spacecar": (1, 0), "prospector": (2, 0), "lighter": (2, 0),
    "wrecker": (3, 0), "salvager": (14, 4), "pocket carrier": (10, 6), "ore barge": (30, 6), "breaker": (60, 14),
    "strip miner": (140, 20), "bulk hauler": (60, 12), "reclaimer": (180, 40), "bearer": (90, 20), "greyship": (60, 80),
          "greydart": (1, 0),
    "prometheus": (24, 20),
    "freighter": (8, 4),
          "miner": (8, 4),
    "frigate": (40, 30),
    "destroyer": (90, 60), "hauler": (30, 10), "cruiser": (180, 120), "carrier": (260, 160),
    "constructor": (140, 30), "supercarrier": (420, 300), "dreadnought": (500, 240)
}
# who's looking for work, by the kind of place: how many, and the share that are marines
SEEKING = {
    "port": (120, 0.2), "citadel": (160, 0.6), "town": (80, 0.15), "yard": (60, 0.1), "factory": (30, 0.0),
    "refinery": (30, 0.0), "outpost": (20, 0.2), "genome": (100, 0.25),
    "anchorage": (30, 0.2)
}
STAYS = 1800.0  # seconds before there are other faces
MENDING = 1.0 / 600  # of the hull a second, with the best engineers


@dataclass
class Hand:
    """Somebody aboard."""
    id: int
    name: str
    job: str
    level: int = 1
    xp: float = 0.0
    people: str = "human"
    seed: int = 1
    knack: float = 1.0  # how quickly they learn
    owed: int = 0  # paydays missed
    yours: bool = False  # they were in a ship of yours, and got out (procibattle.bailing)
    make: str = ""  # or "robot", "cyborg", "borg" (procibattle.robots)
    rogue: bool = False  # a robot that could turn on you: nothing tells you
    mood: float = robots.MOOD  # how they feel about you, 0 to 1

    @property
    def wage(self):
        return round(JOBS[self.job][1] * PAY[self.level - 1] * robots.MAKES[self.make][2])

    @property
    def fee(self):
        return 0 if self.yours else self.wage * FEE * self.level

    @property
    def ready(self):
        """Whether they've learnt enough for the next level."""
        return self.level < TOP and self.xp >= RISE[self.level]

    @property
    def title(self):
        return f"{('', 'Second ', 'First ', 'Senior ', 'Chief ')[self.level - 1]}{ONE[self.job]}".capitalize()


def wanted(kind, guns=True):
    """How many of each job a ship has work for: {job: number}, her berths all filled."""
    n, bunks = prototypes.berths(kind)
    out = {"pilot": max(1, round(n * 0.08)), "gunner": 0, "engineer": 0, "purser": 0, "marine": bunks}
    left = n - out["pilot"]
    if left > 1:
        out["purser"] = max(1, round(n * 0.06))
        left -= out["purser"]
    if guns and left:
        out["gunner"] = max(1, round(left * 0.55))
        left -= out["gunner"]
    out["engineer"] = left
    return out


def skill(craft, job):
    """How well a job's done aboard, 0 to 1: every place filled by somebody of the top level is 1."""
    n = wanted(craft.kind)[job]
    levels = sorted((h.level for h in craft.crew if h.job == job), reverse=True)
    return min(1.0, sum(levels[:n]) / (n * TOP)) if n else 0.0


class Crews:
    """The part of a Universe that has to do with them."""

    # ------------------------------------------------------------------ room
    def berths(self, c, job="pilot"):
        """How many more a ship has room for: of her crew, or marines."""
        crew, bunks = prototypes.berths(c.kind)
        marines = sum(h.job == "marine" for h in c.crew)
        if job == "marine":
            return max(0, bunks - marines)
        return max(0, crew - (c.id == self.you.ship) - (len(c.crew) - marines))

    # ------------------------------------------------------------------ looking for work
    def recruits(self, p):
        """Those looking for work at a place: the same few score for half an hour, less whoever you've taken."""
        old = self.old_hands(p)
        many, marines = SEEKING.get(p.kind, (0, 0.0))
        if not many or self.hostile("you", p.owner):
            return old
        when = int(self.time // STAYS)
        key = p.id, when
        pool = self.__dict__.setdefault("_pool", {})
        if key not in pool:
            from .universe import FACTIONS
            pool.clear()
            r = random.Random(f"hands-{self.seed}-{p.id}-{when}")
            f = FACTIONS[p.owner or "league"]
            names = Names(r.randrange(1 << 30), f["names"])
            out = pool[key] = []
            for i in range(round(many * r.uniform(0.7, 1.1))):
                job = "marine" if r.random() < marines else r.choices(("pilot", "gunner", "engineer", "purser"),
                                                                      (20, 40, 34, 8))[0]
                level = r.choices((1, 2, 3, 4, 5), (70, 18, 8, 3, 1))[0]
                xp = RISE[level - 1] + (r.uniform(0, 0.8) * (RISE[level] - RISE[level - 1]) if level < TOP else 0)
                out.append(Hand(-1 - i, names.word(), job, level, round(xp, 1), f["people"], r.randrange(1, 9),
                                round(r.uniform(0.7, 1.4), 2)))
            robots.among(self, p, out, random.Random(f"made-{self.seed}-{p.id}-{when}"))
        gone = self.you.more.get("hired", {}).get(p.id, [when])
        gone = set(gone[1:]) if gone[0] == when else ()
        return old + [h for h in pool[key] if h.id not in gone]

    def hire(self, h, c=None):
        """Signs somebody on for a ship that's docked with you, for their fee: whether they came."""
        p, c = self.places.get(self.you.place), c or self.ship
        if p is None or c.place != p.id or h.fee > self.you.money or not self.berths(c, h.job):
            return False
        if h.yours:
            if not any(h.id == o.id for o in self.old_hands(p)):
                return False
            self._back(h)
            self._sign(h, c)
            return True
        if not any(h is o for o in self.recruits(p)):
            return False
        self._takes(p, h)
        self._sign(h, c)
        return True

    def _takes(self, p, h):
        """Somebody at a place takes your money: whether you had it."""
        if h.fee > self.you.money:
            return False
        when, taken = int(self.time // STAYS), self.you.more.setdefault("hired", {})
        if taken.get(p.id, [None])[0] != when:
            taken[p.id] = [when]
        taken[p.id].append(h.id)
        self.you.money -= h.fee
        return True

    def _sign(self, h, c):
        """Aboard, with a number of their own."""
        i, self.next = self.next, self.next + 1
        c.crew.append(replace(h, id=i, owed=0, yours=False))
        self.note("hire", h.job)

    def hire_many(self, job, n, c=None, level=1):
        """Up to so many for a job, of a level or better, the cheapest first: how many came."""
        p = self.places.get(self.you.place)
        some = [h for h in self.recruits(p) if h.job == job and h.level >= level] if p else []
        some.sort(key=lambda h: h.fee)
        got = 0
        for h in some[:n]:
            if not self.hire(h, c):
                break
            got += 1
        return got

    def dismiss(self, h, c):
        """Paid off, in a harbour."""
        if not c.place or h not in c.crew or c.hired:
            return False
        c.crew.remove(h)
        return True

    def move(self, h, a, b):
        """From one ship to another that's docked with her, if there's room."""
        if a.hired or b.hired:
            return False
        if h not in a.crew or a is b or not a.place or a.place != b.place or not self.berths(b, h.job):
            return False
        a.crew.remove(h)
        b.crew.append(h)
        return True

    def _change_over(self, old, new):
        """You go from one ship to another. If there's no berth for you both, her pilot takes the old one."""
        crew = [h for h in new.crew if h.job != "marine"]
        if len(crew) >= prototypes.berths(new.kind)[0] and self.berths(old):
            h = next((h for h in crew if h.job == "pilot"), crew[-1])
            new.crew.remove(h)
            old.crew.append(h)

    # ------------------------------------------------------------------ learning, and being paid for it
    def learn(self, c, job, n):
        """Experience for all those of a job aboard ("" for everybody)."""
        for h in c.crew:
            if not job or h.job == job:
                h.xp = min(RISE[-1] * 1.5, h.xp + n * h.knack)
        if self.you.more.get("promote"):
            for h in self.risers(c):
                while self.promote(h):
                    pass

    def risers(self, c=None):
        """Those who could be promoted, aboard one ship or all of them."""
        return [h for o in ([c] if c else self.you.ships) if not o.hired
                for h in o.crew if h.ready]

    def promote(self, h):
        """The next level, and its wage."""
        if not h.ready:
            return False
        h.level += 1
        self.note("promote", h.job)
        return True

    def payroll(self, c=None):
        """What a payday comes to, for one ship or all."""
        more = 0 if c else sum(Hand(**h).wage for h in self._ashore())
        return more + sum(h.wage for o in ([c] if c else self.you.ships) if not o.hired for h in o.crew)

    def _ashore(self):
        """Those posted at your stations, and those in pods, as dicts."""
        for some in self.you.more.get("posted", {}).values():
            yield from some
        for q in self.you.more.get("pods", ()):
            yield from q["hands"]

    def _fought(self, kind):
        """A ship of a class is destroyed by you or yours: those who were there have learnt from it."""
        size = {"S": 1.0, "M": 1.6, "L": 3.0, "XL": 5.0, "XXL": 8.0}[ds.spec_of(kind)["size"]]
        for c in [self.ship, *self.followers()]:
            self.learn(c, "", 4 * size)
            self.learn(c, "gunner", 8 * size)

    def _watch(self, dt):
        """Now and then, by the clock: they learn, mend, and are paid."""
        more = self.you.more
        if any(c.crew for c in self.you.ships):
            for c in self.you.ships:
                if not c.crew:
                    continue
                busy = not c.place or c.agent
                self.learn(c, "marine", dt / 40)  # (they drill)
                if busy:
                    self.learn(c, "", dt / 60)
                    self.learn(c, "pilot", dt / 60)
                    self.learn(c, "engineer", dt / 60)
                a = self.agents.get(c.agent)
                if a is not None and a.hull < 1:
                    a.hull = min(1.0, a.hull + dt * MENDING * skill(c, "engineer"))
                elif c.id != self.you.ship and c.hull < 1:
                    c.hull = min(1.0, c.hull + dt * MENDING * skill(c, "engineer"))
        if self.time >= more.setdefault("payday", self.time + PAYDAY):
            more["payday"] = self.time + PAYDAY
            self._pay()

    def _pay(self):
        paid = short = 0
        for c in self.you.ships:
            for h in c.crew if not c.hired else ():
                due = h.wage * (1 + h.owed)
                if due <= self.you.money:
                    self.you.money -= due
                    paid, h.owed = paid + due, 0
                    h.mood = min(1.0, h.mood + robots.PAID)
                else:
                    h.owed += 1
                    h.mood = max(0.0, h.mood + robots.UNPAID)
                    short += 1
        for h in self._ashore():
            due = Hand(**h).wage
            if due <= self.you.money:
                self.you.money -= due
                paid += due
                h["mood"] = min(1.0, h.get("mood", robots.MOOD) + robots.PAID)
            else:
                h["mood"] = max(0.0, h.get("mood", robots.MOOD) + robots.UNPAID)
        if short:
            self.say(f"There's no money for {short} of your crew's wages. They won't wait for ever.")
        elif paid:
            self.you.tally["wages"] = self.you.tally.get("wages", 0) + paid

    def _walk_off(self):
        """Those who've waited too long for their money leave at the first harbour."""
        for c in self.you.ships:
            if c.place:
                left = [h for h in c.crew if h.owed >= PATIENCE]
                if left:
                    c.crew = [h for h in c.crew if h.owed < PATIENCE]
                    self.say(f"{len(left)} of the {c.name}'s crew have walked off, unpaid.")
