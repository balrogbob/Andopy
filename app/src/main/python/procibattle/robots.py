"""Robots, cyborgs and borgs among the crews, for a Universe and an Outland, and what goes wrong with them.

    h.make                             # a crew.Hand's: "" (as they were born), "robot", "cyborg" or "borg"
    strength(h)                        # how many marines they're worth aboard: 1, 5, 10 or 20, and their level
    u.bonus(craft)                     # wages again for everybody aboard: they don't forget it
    u.mutiny                           # a robot that's had enough, aboard a ship of yours: a dict, or None
    u.impostor(place)                  # whether somebody there isn't what they look like (small places, at the edge)

(procibattle.automata has what you do about them aboard.)

Some robots could turn on you. Nothing tells you which. One that's paid and looked after never does; unpaid wages,
deaths aboard and a ship that's falling to pieces are what it takes. Then it goes for the crew, or for the ship's
systems. Standard library only.
"""
import math
import random
from dataclasses import asdict

from . import cybernetics
from .deepspace import add, mul, unit

MAKES = {  # name, how many marines it's worth, how many times the wages
    "": ("", 1, 1.0), "robot": ("Robot", 5, 1.3), "cyborg": ("Cyborg", 10, 3.0), "borg": ("Full conversion", 20, 6.0)
}
MOOD = 0.6  # how somebody feels about you to begin with, 0 to 1
SNAPS = 0.25  # under this, one that could turn may
PAID, UNPAID, BONUS, LOSS, WRECK = 0.05, -0.25, 0.3, -0.05, -0.004  # what changes it (the last by the second)
LONG = 95.0  # seconds, before a robot that's snapped has burnt itself out
HACKS = ("shields", "engines")
WOLF = 20  # an impostor's strength aboard a station,
TOUGH = 900.0  # and in a town
WAITS = 12.5, 25.0  # seconds: five to ten minutes by the game's clock
REWARD = 9000.0
EDGE = 0.6  # the share of the systems that aren't on the outer rim
MOODS = [(0.25, "At the end of its tether"), (0.45, "Restless"), (0.7, "Steady"), (1.1, "Loyal")]


def strength(h):
    return h.level + MAKES[h.make][1] - 1


def kind_of(n):
    """What somebody of so many hits, among the other side's, must be."""
    return "borg" if n >= 20 else "cyborg" if n >= 6 else ""


def mood(h):
    return next(says for k, says in MOODS if h.mood < k)


def chromed(u, foes, r):
    """The other side's marines, with the odd cyborg and borg among them."""
    odds = cybernetics.settings(u)["chance"] if cybernetics.settings(u)["on"] else 0.0
    return [(20 if r.random() < 0.3 else 10) if r.random() < odds else n for n in foes]


def among(u, p, hands, r):
    """Some of those looking for work at a place turn out to be robots, and a few have machines in them."""
    s = cybernetics.settings(u)
    if not s["on"]:
        return
    city = bool(p.has.get("city"))
    robots = min(0.9, (0.24 if city else 0.2 if p.kind == "factory" else 0.06) * s["robots"])
    more = 3.0 if city else 1.0
    for h in hands:
        k = r.random()
        if k < robots:
            h.make, h.name = "robot", f"{h.name}-{r.randrange(10, 100)}"
            h.rogue = r.random() < s["rogue"]
        elif k > 1 - 0.004 * more:
            h.make = "borg"
        elif k > 1 - 0.02 * more:
            h.make = "cyborg"


class Robots:
    """What a Universe has of it."""

    @property
    def mutiny(self):
        return self.you.more.get("mutiny")

    def bonus(self, c):
        """Everybody aboard gets their wages again: what it cost, or 0 if you haven't got it."""
        cost = sum(h.wage for h in c.crew)
        if not cost or c.hired or cost > self.you.money:
            return 0
        self.you.money -= cost
        for h in c.crew:
            h.mood = min(1.0, h.mood + BONUS)
        self.note("bonus", c.kind)
        return cost

    def _robots_step(self, dt):
        self._plugged(dt)
        if self.mutiny is not None:
            self._mutiny_step(dt)
            return
        for c in self.you.ships:
            if c.hired:
                continue
            for h in c.crew:
                if c.hull < 0.35:
                    h.mood = max(0.0, h.mood + WRECK * dt)
                if h.rogue and h.mood < SNAPS and self.rng.random() < dt / 90:
                    self.snap(c, h)
                    return
        for i, some in self.you.more.get("posted", {}).items():
            for h in some:
                if h.get("rogue") and h.get("mood", MOOD) < SNAPS and self.rng.random() < dt / 90:
                    self._snaps_ashore(i, some, h)
                    return

    def snap(self, c, h):
        """A robot of yours has had enough: the mutiny."""
        c.crew.remove(h)
        how = self.rng.choice(("attack", "hack"))
        self.you.more["mutiny"] = q = dict(ship=c.id, hand=asdict(h), how=how, t=0.0, next=8.0, hacked=[], dead=0,
                                           faced=False, left=strength(h))
        self.say(f"{h.name} has turned on the crew of the {c.name}." if how == "attack" else
                 f"Something aboard the {c.name} has got into her systems. {h.name} isn't answering.")
        self.note("snap", c.kind)
        return q

    def _mutiny_step(self, dt):
        q, r = self.mutiny, self.rng
        c = self.craft(q["ship"])
        if c is None:
            self.you.more.pop("mutiny")
            return
        if q["faced"]:
            return
        q["t"] += dt
        guard = sum(strength(h) for h in c.crew if h.job == "marine") + (30 if c.place else 0)
        odds = 0.55 * guard / (guard + q["left"] + 5) + 0.004 * min(20, len(c.crew))
        if r.random() < odds * dt / 5:
            self.quelled(f"{q['hand']['name']} has been stopped, aboard the {c.name}.")
            return
        if q["t"] >= q["next"]:
            q["next"] = q["t"] + r.uniform(9, 15)
            whole = [k for k in HACKS if k not in q["hacked"]]
            if whole and (q["how"] == "hack" or r.random() < 0.3):
                q["hacked"].append(whole[0])
                self.say(f"The {c.name}'s {whole[0]} are off, and won't come back on.")
            elif c.crew and q["how"] == "attack":
                h = r.choice(c.crew)
                c.crew.remove(h)
                q["dead"] += 1
                self.say(f"{h.name} is dead, aboard the {c.name}.")
            else:
                c.hull = max(0.15, c.hull - 0.05)
        if q["t"] > LONG:
            self.quelled(f"{q['hand']['name']} has burnt itself out, aboard the {c.name}.")

    def quelled(self, told=""):
        """It's over."""
        q = self.you.more.pop("mutiny", None)
        if q is not None and told:
            self.say(told)
            self.note("quell", q["how"])
        return q

    def _snaps_ashore(self, i, some, h):
        some.remove(h)
        p = self.places.get(i)
        if p is None:
            return
        p.hull = max(0.2, p.hull * 0.8)
        for g in list(p.stock)[:4]:
            p.stock[g] *= 0.6
        self.say(f"{h['name']} has turned on {p.name}: her systems are damaged, and stores are spoilt. "
                 "It's been stopped.")

    # ------------------------------------------------------------------ the one that isn't what it looks like
    def on_the_rim(self, i):
        """Whether a system's at the edge of the map."""
        far = sorted(math.hypot(*s.xy) for s in self.systems)
        return math.hypot(*self.systems[i].xy) >= far[int(len(far) * EDGE)]

    def impostor(self, p):
        """Whether there's one at a place just now."""
        s = cybernetics.settings(self)
        if not s["on"] or p is None or p.owner == "you" or p.has.get("city") or not self.on_the_rim(p.system):
            return False
        if p.kind not in ("outpost", "refinery") and not (p.kind == "town" and p.size <= 2):
            return False
        when = int(self.time // cybernetics.STAYS)
        if s.get("met", {}).get(p.id) == when:
            return False
        return random.Random(f"wolf-{self.seed}-{p.id}-{when}").random() < s["impostor"]

    def met_impostor(self, p):
        cybernetics.settings(self).setdefault("met", {})[p.id] = int(self.time // cybernetics.STAYS)

    def wolf_waits(self, r):
        return r.uniform(*WAITS) * cybernetics.settings(self)["loiter"]

    def suspects(self):
        """Whether you'd see that somebody has no pulse: a good scanner or a good pair of eyes does it."""
        eyes = cybernetics.augments(self).get("eyes")
        return cybernetics._foot(self)["gear"].get("scanner", 0) >= 3 or bool(
            eyes and eyes["rarity"] in ("epic", "legendary"))

    def wolf_stopped(self, p):
        """You did it: what it's worth to them."""
        self.you.money += REWARD
        if p is not None and p.owner:
            self.liked(p.owner, 0.12)
        q = cybernetics.salvage(self, f"wolf{self.time:.0f}", 1.5)
        self.note("impostor", p.id if p is not None else "")
        return q


class Impostors:
    """What an Outland has of it: the same in a small town, and raiders with machines in them."""

    def _plant(self, p, ids):
        """Among a town's people, perhaps, one that isn't."""
        some = [self.mobs[i] for i in ids if i in self.mobs and self.mobs[i].kind == "folk"]
        if some and self.u.impostor(p):
            m = self.rng.choice(some)
            m.look["wolf"] = self.u.wolf_waits(self.rng)

    def _chrome(self, m):
        """One in a hundred of those who'd shoot at you has had work done."""
        s = cybernetics.settings(self.u)
        if s["on"] and self.rng.random() < s["chance"]:
            borg = self.rng.random() < 0.3
            m.look["make"] = "borg" if borg else "cyborg"
            m.name = f"{m.name}, {'full conversion' if borg else 'cyborg'}"
            m.health = m.most = m.health * (11.0 if borg else 6.0)

    def _wolf_waits(self, m, dt, d):
        """An impostor biding its time: whether that's over."""
        if d < 70 and not self.dead:
            m.look["wolf"] -= dt
        if m.look["wolf"] > 0:
            return False
        self.unmask(m)
        return True

    def unmask(self, m):
        m.look.pop("wolf", None)
        m.look["make"] = "wolf"
        m.kind, m.mode, m.health, m.most, m.wait, m.t = "wolf", "fight", TOUGH, TOUGH, 0.4, 0.0
        for k in [k for k, t in self.things.items() if t.kind == "folk" and t.more.get("mob") == m.id]:
            self.things.pop(k)
        if p := self.u.places.get(m.site):
            self.u.met_impostor(p)
        self.events.append(("unmasked", m.id))

    def _be_wolf(self, m, dt, d):
        """It goes for whatever's alive, the nearest first."""
        r = self.rng
        prey = min((o for o in self.mobs.values() if o.kind in ("folk", "police", "beast") and o.mode != "down" and
                    math.dist(o.p, m.p) < 60), key=lambda o: math.dist(o.p, m.p), default=None)
        far = math.dist(prey.p, m.p) if prey else 1e9
        you = not self.dead and d < 90 and (d < far * 1.6 or m.health < m.most)
        if not you and prey is None:
            m.speed, m.clip = 0.0, "idle"
            return
        at, gap = (self.p, d) if you else (prey.p, far)
        for o in self.mobs.values():
            if o.kind == "folk" and o.mode not in ("down", "flee") and math.dist(o.p, m.p) < 45:
                o.mode, o.t = "flee", 9.0
        if gap > 16:
            self._walk(m, at, 7.2, dt)
            m.clip = "run"
        else:
            m.speed, m.clip = 0.0, "aim"
            m.way = self._flat(add(at, mul(m.p, -1.0)), unit(m.p))
        if m.wait > 0 or gap > 55:
            return
        m.wait = r.uniform(0.3, 0.55)
        a, b, easy, clear = add(m.p, unit(m.p), 1.4), add(at, unit(at), 1.1), 1.0, True
        if you:
            seen = self.meant(a)
            if seen is None:
                return
            b, easy, clear = seen
        elif self.hidden(a, b):
            return
        hit = r.random() < 0.7 * easy * (1 - gap / 80) * (0.55 if you and self.speed > 4 else 1.0)
        miss = add(b, (r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1)), 1.5) if clear else b
        self.events.append(("shot", a, b if hit else miss, "wolf", (-1 if you else prey.id) if hit else 0))
        if hit and you:
            self.hurt(12.0, m.name)
        elif hit:
            prey.health -= 45.0
            if prey.health <= 0:
                self._falls(prey, False)


__all__ = ["MAKES", "Impostors", "Robots", "among", "chromed", "kind_of", "mood", "strength"]
