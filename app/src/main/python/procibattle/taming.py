"""Creatures of your own in procibattle.outland: feed one what it likes, come slowly, and in a while it's yours. It
follows you, goes for what goes for you, and the big ones carry you. They go where you go, planets and caves and all.

    land.likes(species)                     # an item of outland.ITEMS
    land.near()                             # a Thing "beast" (wild) or "pet" as well; land.use(t) feeds or rides
    for p in land.pets: p["name"], p["order"]        # "follow", "stay" (where p["at"] says) or "rest" (aboard)
    land.tell(pet, "stay"); land.free(pet); land.mount   # the Mob you ride, or None

They're kept in u.you.more["foot"]["pets"], so they're saved with the universe.
"""
import math

from . import deepspace as ds
from .names import Names

add, sub, mul, dot, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.unit, ds.size
LIKES = {
    "runner": "fibre", "brute": "meat", "hopper": "fibre", "strider": "timber", "crawler": "meat", "flyer": "meat",
    "floater": "silica"
}
MOST, WITH_YOU = 6, 3  # how many you can have, and how many come along
BIG = 1.35  # metres: one so big carries you
WELL_AGAIN = 420.0  # seconds before one that's been beaten comes back
WAYS = {"follow": "With you", "stay": "Waiting", "rest": "Aboard"}


class Tamer:
    """The part of outland.Outland that has to do with it."""

    mount = None

    @property
    def pets(self):
        return self.f.setdefault("pets", [])

    @staticmethod
    def likes(s):
        return LIKES[s.plan]

    def wants(self, s):
        """How many times it has to be fed."""
        return 2 + round(3 * s.bold + 0.4 * s.size)

    def tempted(self, m):
        """Whether a wild one would sooner see what you've got than run, or bite: you've what it likes, you're quiet."""
        return m.species is not None and m.kind == "beast" and self.speed < 4.0 and not self.riding and \
            self.calm > 4.0 and not m.site and self.u.allows("taming") and \
            self.u.you.pack.get(self.likes(m.species), 0) > 0

    def feed(self, m):
        """A wild one's given something. Whether it took it."""
        from .outland import spend
        s, u = m.species, self.u
        if m.whose >= 0 and not self.shared.take(m):
            return False
        if m.mode == "down" or not spend(u, {self.likes(s): 1}):
            from .outland import ITEMS
            self.events.append(("say", f"It'd like some {ITEMS[self.likes(s)][0].lower()}."))
            return False
        m.trust += 1
        m.mode, m.t, m.clip, m.health = "eat", 6.0, "eat", min(m.most, m.health + 15)
        for o in self.mobs.values():
            if o.herd and o.herd == m.herd and o.mode in ("fight", "flee"):
                o.mode, o.t = "idle", 5.0
        if m.trust < self.wants(s):
            self.events.append(("fed", m.id, m.trust / self.wants(s)))
            return True
        if len(self.pets) >= MOST:
            self.events.append(("say", "You've as many as you can look after."))
            return True
        n = self.f["next_pet"] = self.f.get("next_pet", 0) + 1
        p = dict(id=n, name=Names(self.rng.randrange(1 << 30), "clipped").word(), of=s.name, species=dict(vars(s)),
                 order="follow", hurt=0.0, health=1.0, at=[])
        if sum(q["order"] == "follow" for q in self.pets) >= WITH_YOU:
            p["order"] = "rest"
        self.pets.append(p)
        del self.mobs[m.id]
        if p["order"] == "follow":
            self._bring(p, m.p)
        u.note("tame", s.key)
        self.events.append(("tamed", p))
        return True

    # ------------------------------------------------------------------ yours
    def pet_mob(self, p):
        return next((m for m in self.mobs.values() if m.pet == p["id"]), None)

    def _bring(self, p, at=None):
        """It's there, by you (or where it was told to wait)."""
        from .outland import Species
        s = Species(**p["species"])
        if at is None:
            if self.cave is not None:
                at = self.p
            else:
                a = self.rng.uniform(0, 6.28)
                at = self.put(self.up, math.sin(a) * 4, math.cos(a) * 4)
        m = self._beast(s, at)
        m.pet, m.name = p["id"], p["name"]
        m.most *= 1.6
        m.health = m.most * max(0.3, p["health"])
        return m

    def _pets_about(self):
        """For _around: yours are there that should be, and only those."""
        for p in self.pets:
            m = self.pet_mob(p)
            here = p["order"] == "follow" or p["order"] == "stay" and p["at"][:2] == [self.system, self.body] and \
                self.cave is None and math.dist(p["at"][2:], self.up) * self.R < 300
            if m is not None and m.mode == "down":
                p["hurt"], p["health"] = self.u.time + WELL_AGAIN, 1.0
                if self.mount is m:
                    self.get_off()
            elif m is not None and not here and m is not self.mount:
                p["health"] = m.health / m.most
                del self.mobs[m.id]
            elif m is not None:
                p["health"] = m.health / m.most
                m.health = min(m.most, m.health + 0.5)
                if p["order"] == "follow" and math.dist(m.p, self.p) > 60 and m is not self.mount:
                    del self.mobs[m.id]  # (it's caught up, somehow)
                    self._bring(p)
            elif here and self.u.time >= p["hurt"]:
                d = tuple(p["at"][2:]) if p["order"] == "stay" else None
                self._bring(p, mul(d, self.R + self.high(d)) if d else None)

    def tell(self, p, order):
        """follow, stay (here) or rest (aboard your ship). Whether it will."""
        if order not in WAYS:
            raise ValueError(f"unknown order {order!r}: use one of {', '.join(WAYS)}")
        if order == "follow" and sum(q["order"] == "follow" for q in self.pets if q is not p) >= WITH_YOU:
            return False
        if order == "stay" and self.cave is not None:
            return False
        m = self.pet_mob(p)
        if m is not None and m is self.mount and order != "follow":
            self.get_off()
        p["order"], p["at"] = order, [self.system, self.body, *self.up] if order == "stay" else []
        if m is not None:
            m.home, m.goal = m.p, ()
        self._pets_about()
        return True

    def free(self, p):
        """Back to the wild."""
        m = self.pet_mob(p)
        if m is not None:
            if m is self.mount:
                self.get_off()
            m.pet, m.trust = 0, 0
        self.pets.remove(p)

    def carries(self, m):
        return m.species.size >= BIG and m.species.plan in ("runner", "brute", "strider", "hopper")

    def _beasts_near(self):
        """For near(): what can be fed, or is yours."""
        from .outland import ITEMS, Thing
        out = []
        for m in self.mobs.values():
            if m.kind != "beast" or m.mode in ("down", "fight") and not m.pet or m is self.mount:
                continue
            if m.lift > 3.0 and not m.trust and not m.pet or math.dist(m.p, self.p) > 7 + m.size:
                continue
            reach = 2.6 + 0.7 * m.size
            if m.pet:
                what = "ride" if self.carries(m) else "call to heel" if m.mode == "stay" else "pat"
                out.append(Thing(f"pet{m.pet}", "pet", m.p, f"{what} {m.name}", None, 1, reach, dict(mob=m.id)))
            elif self.u.you.pack.get(self.likes(m.species), 0) > 0 and not m.site:
                out.append(Thing(f"beast{m.id}", "beast", m.p,
                                 f"offer {ITEMS[self.likes(m.species)][0].lower()} to the {m.name}", None, 1, reach,
                                 dict(mob=m.id)))
        return out

    def _use_beast(self, t):
        m = self.mobs.get(t.more["mob"])
        if m is None:
            return ""
        if t.kind == "beast":
            return "fed" if self.feed(m) else ""
        if self.carries(m) and self.cave is None:
            self.riding, self.mount = True, m
            self.p = m.p
            return "mount"
        m.health = min(m.most, m.health + 10)
        self.events.append(("pat", m.id))
        return "pat"

    def _pet_goes(self, m, dt, d):
        """For _be_beast: one of yours."""
        from .outland import PLANS
        _, fast, _, hit = PLANS[m.species.plan]
        p = next((q for q in self.pets if q["id"] == m.pet), None)
        if m is self.mount:
            m.p, m.way, m.speed = self.p, self.ahead, self.speed
            m.clip = "run" if self.speed > 6 else "walk" if self.speed > 0.4 else "idle"
            return
        if p is None or p["order"] != "follow":
            m.clip, m.speed = "idle", 0.0
            return
        if m.t <= 0:  # who's giving trouble?
            m.t = 0.8
            foes = [o for o in self.mobs.values() if o.mode == "fight" and not o.pet and math.dist(o.p, self.p) < 40]
            foe = min(foes, key=lambda o: math.dist(o.p, m.p), default=None)
            m.prey = foe.id if foe is not None and hit else 0
        foe = self.mobs.get(m.prey)
        if foe is not None and foe.mode != "down":
            if math.dist(foe.p, m.p) > 1.0 + m.size * 0.6 + foe.size * 0.3:
                self._walk(m, foe.p, fast * 1.1, dt)
                m.clip = "run"
            else:
                m.speed = 0.0
                self._face_you(m, dt, foe.p)
                if m.wait <= 0:
                    m.wait, m.clip = 1.2, "attack"
                    self.strike(foe, hit * (0.8 + 0.5 * m.size), pet=True)
                    back = {"raider": 6.0, "warden": 13.0}.get(foe.kind) or PLANS[foe.species.plan][3] * 0.6
                    m.health -= back * self.rng.uniform(0.3, 1.1)
                    if m.health <= 0:
                        m.mode, m.clip, m.speed, m.down = "down", "down", 0.0, 0.0
                        self.events.append(("beaten", m.name))
            return
        far = 2.5 + m.size
        if d > far + 2 or m.clip in ("run", "walk") and d > far:
            self._walk(m, self.p, max(3.6, min(fast * 1.5, d)) if d > far + 1 else 2.0, dt)
            m.clip = "run" if m.speed > 4.4 else "walk"
        else:
            m.speed, m.clip = 0.0, "idle"
