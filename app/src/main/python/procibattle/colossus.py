"""Mechs the size of ships, for procibattle.universe and procibattle.skirmish: each people's colossus, the Bearer that
carries them, and Genome Corp's Chimera.

    c = u.buy_ship("colossus")                   # from a yard of a people that thinks well of you; and a "bearer"
    u.stow(c, bearer)                            # into her arms: they've no stride drive of their own
    sc.launch(c)                                 # let go; sc.switch(c): and you're in it
    sc.fist(0)                                   # what's near enough to be hit by hand; fire does it
    m = u.set_foot(c); land.drop(m, way)         # onto a planet: it never comes up again, and breaks (m["ends"])

In flight they're ships like any other (deepspace.CLASSES has their lines, though it doesn't list them): they go where a
fight is, close in, and strike. The Chimera (procibattle.genome) flies by its own drive, lands and takes off; on the
ground land.walk_on() has it walk, and land.walk_off() gives it back to space. Its two shoulders fire by themselves, at
whatever u.turrets says (AIMS), and once a minute the cannon in its arm does. A small ship rides on its back.
"""
import math
import random
from types import SimpleNamespace

from . import deepspace as ds
from . import genome, genomeships, prometheus, spacecar, workships

add, sub, mul, dot, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.unit, ds.size
ZERO = (0.0, 0.0, 0.0)
WALKERS = ("colossus", "chimera")
# what's held outside a hull: what (a class, or a size), and how many
CLAMPS = {"bearer": ("colossus", 1), "chimera": ("S", 1), workships.POCKET: ("S", 4)}
NAMES = {"league": "Atlas Frame", "patched": "Iron Mother", "aumbrel": "Seraph", "grown": "Elderwood",
         "cut": "Monolith", "engine": "Unit Zero"}
TRAITS = {  # each people's: (times the usual hull, shield, speed, blow, guns), and in words
    "league": ((1.35, 1.0, 1.0, 1.0, 1.0), "The most armour of any"),
    "patched": ((1.0, 0.8, 1.1, 1.6, 1.0), "It hits hardest"),
    "aumbrel": ((0.9, 2.0, 1.1, 1.0, 1.0), "Twice the shields"),
    "grown": ((1.15, 1.0, 1.0, 1.0, 1.0), "It mends as it fights"),
    "cut": ((1.0, 1.1, 1.0, 1.0, 1.5), "Its guns do half as much again"),
    "engine": ((1.0, 1.0, 1.3, 1.1, 1.0), "The quickest")
}
BLOWS = {"colossus": (7000.0, 2.2), "chimera": (5200.0, 1.5)}  # damage, and seconds from one to the next
ENDS = 600.0, 1200.0  # seconds it stands up to a planet's pull
AIMS = {"hostiles": "Whoever's hostile", "target": "Your target", "missiles": "Missiles"}
ARM = (52000.0, 60.0, 16000.0, 7000.0)  # the Chimera's cannon: damage, seconds, reach, how fast
TAKE_OFF = 220.0  # metres up, and it's a ship again
# ships that are machines on the ground, and which (procibattle.mechs)
BOTH = {"chimera": "giant", spacecar.KIND: "car"}


def stands(kind):
    """Whether it's a mech: as long as it says from its feet up, and not from end to end."""
    return ds.base(kind) in WALKERS


def lain(v, kind):
    """A vector of its own axes, as if it lay along them like a ship."""
    return (v[0], -v[2], v[1]) if stands(kind) else v


def trait(style):
    return TRAITS.get(style, TRAITS["league"])[0]


def spec_with(kind, style, s):
    """What a deepspace.Ship of one is made with: its people's strengths on top."""
    if ds.base(kind) != "colossus":
        return s
    hull, shield, fast, _, _ = trait(style)
    return dict(s, hull=s["hull"] * hull, shield=s["shield"] * shield, fast=s["fast"] * fast,
                push=tuple(p * fast for p in s["push"]))


class Giants:
    """What a Universe has of them."""

    @property
    def turrets(self):
        """What the Chimera's shoulders fire at: one of AIMS."""
        return self.you.more.get("turrets", "hostiles")

    @turrets.setter
    def turrets(self, what):
        if what not in AIMS:
            raise ValueError(f"unknown aim {what!r}: use one of {list(AIMS)}")
        self.you.more["turrets"] = what

    def clamped_on(self, c):
        """Those of your ships that hang outside another."""
        if c.kind == prometheus.KIND:
            return [o for o in self.on_pads(c) if o is not None]
        return self.aboard(c) if ds.base(c.kind) in CLAMPS else self.outside(c)

    def clamp_of(self, c, o):
        """Which of its places (for hold_of) one of those is in, or -1."""
        held = self.clamped_on(c)
        return -1 if o not in held else o.pad - 1 if c.kind == prometheus.KIND else held.index(o)

    def _clamps(self, c, host):
        """For fits(): whether a ship can be held by another outside; None: it isn't that sort."""
        what = CLAMPS.get(ds.base(host.kind))
        if genomeships.suit(host.kind):
            return ds.base(c.kind) == ds.base(host.kind) and not genomeships.is_one(c.kind) and not self.aboard(host) \
                and not c.aboard and not self.aboard(c)
        if c.kind == "colossus" and what is None:
            return False
        if what is None:
            return None
        if c is host or self.aboard(c) or stands(c.kind) and what[0] != "colossus":
            return False
        return (c.kind == what[0] or ds.spec_of(c.kind)["size"] == what[0]) and len(self.aboard(host)) < what[1]

    def set_foot(self, c):
        """A colossus is let fall on a planet: it's a mech now (procibattle.mechs) and no ship. Gives it."""
        from .universe import FACTIONS
        who = next((f for f in FACTIONS if FACTIONS[f]["style"] == c.style and f not in ("you", "reavers")), "league")
        q = self.new_mech("colossus", who, name=c.name, health=c.hull)
        q["ends"] = self.time + random.Random(f"ends-{self.seed}-{c.id}").uniform(*ENDS)
        if c in self.you.ships:
            self.you.ships.remove(c)
        return q

    # ------------------------------------------------------------------ what can't be destroyed
    def lay_up(self, c):
        """What's left of one of Genome Corp's ships is brought in to a harbour, to be left alone for a day."""
        p = self.refuge(c.system)
        self.recall(c)
        for o in self.aboard(c):
            o.aboard, o.home, o.order, o.place, o.system = 0, 0, "stay", p.id, p.system
        c.hull = c.seen = genome.CORE
        c.hurt_at, c.place, c.system, c.at = self.time, p.id, p.system, ()
        c.order, c.task, c.aboard, c.home, c.agent = "stay", "", 0, 0, 0
        self.say(f"What's left of the {c.name} is brought in to {p.name}. Left alone for a day, she'll be whole.")
        return p

    def relieve(self):
        """Yours is a wreck where you stand: another of your ships is brought to you, or one that's lent. Gives it."""
        old = self.ship
        p = self.lay_up(old)
        mine = [o for o in self.you.ships if o is not old and not o.hired and not o.aboard and not genome.laid(o) and
                o.kind not in ("suit", "boarding pod") and ds.spec_of(o.kind)["lands"]]
        c = min(mine, key=lambda o: (o.system != self.you.system, bool(o.agent), o.id), default=None) or self.lend(p)
        self.recall(c)
        c.place, c.system, c.order, c.task, c.aboard, c.home = "", self.you.system, "stay", "", 0, 0
        self.you.ship = c.id
        return c

    def _heal_ships(self):
        """Genome Corp's grow back by themselves."""
        for c in self.you.ships:
            if not genome.is_ship(c.kind):
                continue
            if c.hull < c.seen - 1e-6:
                c.hurt_at = self.time
            if c.hull < 1.0 and self.time - c.hurt_at >= ds.DAY:
                c.hull = 1.0
                self.say(f"The {c.name} is whole again.")
            c.seen = c.hull


class Strides:
    """What a Scene has of them."""

    def _giants_start(self):
        self.swings, self._fist_wait = {}, 0.0  # {a mover's id, or 0: seconds since it began to strike}

    def in_reach(self, i):
        """The mover nearest in front that something standing could strike: of yours (0), or a mover's own quarry."""
        s, at = (self.ship, ZERO) if not i else (self.movers[i].ship, self.movers[i].last)
        far = s.spec["long"] * 0.62
        best = None
        for m in self.movers.values():
            if m.id == i or m.empty or m.ghost or i == 0 and not self._foe(m) and m.id != self.target:
                continue
            if i and m.id != self.movers[i].quarry:
                continue
            v = sub(m.last, at)
            d = size(v) - m.long * 0.34
            if d < far and (dot(unit(v), s.ahead) > 0.2 or d < 0) and (best is None or d < best[0]):
                best = d, m
        return best[1] if best else None

    def fist(self, i, style="genome"):
        """One strikes at whatever's in its reach: whether there was something. i: a mover, or 0: you."""
        kind = self.ship.kind if not i else self.movers[i].kind
        at_you = i and self.movers[i].quarry == 0 and not self.docked and \
            size(self.movers[i].last) < self.movers[i].long * 0.62 + self.ship.spec["long"] * 0.34
        o = None if at_you else self.in_reach(i)
        if o is None and not at_you or self.swings.get(i, 9.0) < BLOWS[kind][1]:
            return o is not None or at_you or self.swings.get(i, 9.0) < 1.0
        self.swings[i] = 0.0
        hurt = BLOWS[kind][0] * (trait(style)[3] if kind == "colossus" else 1.0)
        side = "you" if not i else self.movers[i].side
        if at_you:
            self.hurt_you(hurt * 0.6, by=i)
            p = ZERO
        else:
            if not i:
                self.loud = 8.0
            p = o.last
            self.hurt(o, hurt, side, i)
        self.events.append(("fist", i, p, kind))
        return True

    def _giants_step(self, dt, fire):
        for i in list(self.swings):
            self.swings[i] += dt
            if self.swings[i] > 9.0 or i and i not in self.movers:
                del self.swings[i]
        for m in list(self.movers.values()):
            if m.host < 0 and m.whose < 0 and stands(m.kind) and not m.empty:
                if m.mode == "fight" and m.id in self.movers:
                    self.fist(m.id, self.style_of(m)[0] if not m.craft else self.u.craft(m.craft).style)
                if m.hull < m.spec["hull"] and self._grows(m):
                    m.hull = min(m.spec["hull"], m.hull + dt * m.spec["hull"] / 240.0)
        if not stands(self.ship.kind) or self.docked:
            return
        c = self.u.ship
        if fire and not self.stunned:
            self.fist(0, c.style)
        if c.style == "grown" and self.hull < 1.0:
            self.hull = min(1.0, self.hull + dt / 240.0)

    def _grows(self, m):
        return m.kind == "colossus" and (self.u.craft(m.craft).style if m.craft and self.u.craft(m.craft) else
                                         self.style_of(m)[0]) == "grown"

    def _held(self, m, o):
        """A colossus keeps to the arms of the Bearer it flies with, till there's fighting: whether it's there."""
        if m.kind != "colossus" or o is None or o.kind != "bearer":
            return False
        s = m.ship
        to = add(self.space.look(s.at, o.ship.at), ds.qturn(o.ship.q, hold_of("bearer")[0]))
        s.at = self.space.move(s.at, to)
        s.q, s.vel = ds.qmul(o.ship.q, hold_of("bearer")[1]), o.ship.vel
        s.sense()
        return True

    # ------------------------------------------------------------------ the Chimera's
    def arm_in(self):
        """Seconds till its cannon can fire again."""
        return max(0.0, self.u.you.more.get("arm_at", -ARM[1]) + ARM[1] - self.u.time)

    def _arm(self):
        """The cannon in its arm."""
        if self.arm_in() or self.ship.stride or self.stunned:
            return False
        hurt, _, far, fast = ARM
        s, t = self.ship, self.movers.get(self.target)
        aim, a = s.ahead, ds.qturn(s.q, (0.22 * s.spec["long"], 0.05 * s.spec["long"], 0.30 * s.spec["long"]))
        if t is not None:
            p = self.lead(t, fast)
            if dot(unit(p), aim) > math.cos(math.radians(9.0)):
                aim = unit(sub(p, a))
        self.u.you.more["arm_at"], self.loud = self.u.time, 12.0
        from .skirmish import Shot
        self.shots.append(Shot(a, add(mul(aim, fast), s.vel), far / fast, hurt * self.u.ship.hurts, "you", 0, 7.0))
        self.events.append(("arm", a, aim))
        return True

    def _shoulders(self, dt):
        """And its two turrets, at what they've been told."""
        self.turrets -= dt
        if self.turrets > 0:
            return
        what, s, k = self.u.turrets, self.ship, 5.0 * self.u.ship.hurts
        if what == "missiles":
            b = self._incoming(SimpleNamespace(side="you", last=ZERO), 3600.0)
            self.turrets = 0.18
            if b is not None:
                self.events.append(("zap", ZERO, b.at, "you"))
                self._burst(b)
                self.turrets = 0.5
            return
        if what == "target":
            foes = [m for m in self.movers.values() if m.id == self.target and m.side != "you"]
        else:
            foes = [m for m in self.movers.values() if self._foe(m) and not self._spared(m) and not self.unseen(m.id)]
        self.turrets = self._turret(s, 6, foes, "you", 0, ZERO, k)


def hold_of(kind, i=0):
    """Where something's held outside a hull: (the place, how it's turned), the hull's own axes."""
    if kind == "bearer":  # (on its back, under her spine, its head to her bows)
        return (0.0, -68.0, 26.0), ds.qabout((1.0, 0.0, 0.0), math.pi / 2)
    if kind == "chimera":
        return (0.0, 26.0, -26.0), ds.qabout((1.0, 0.0, 0.0), -math.pi / 2)
    if kind == workships.POCKET:
        return workships.hold_of(i)
    if genomeships.is_one(kind):
        return genomeships.hold_of(kind, i)
    if kind == prometheus.KIND:
        return prometheus.hold_of(i)
    return ZERO, (1.0, 0.0, 0.0, 0.0)


def clear_of(kind, i=0):
    """And where it is once it's been let go of, and has room to turn."""
    p = hold_of(kind, i)[0]
    if kind == prometheus.KIND:
        return (p[0], p[1] + 70.0, p[2])
    if genomeships.suit(kind):
        return (p[0], p[1] * 4.5, p[2])
    if genomeships.is_one(kind) or kind == workships.POCKET:
        return (p[0] + math.copysign(28.0, p[0]), p[1], p[2])
    return (p[0], p[1] - 210.0, p[2]) if kind == "bearer" else (p[0], p[1] + 30.0, p[2] - 60.0)


class Treads:
    """What an Outland has of them."""

    def _treads_step(self, q):
        """For _go_mech. A colossus gives way in the end; the Chimera's a ship again when it's high enough."""
        if q.get("ends") and self.u.time >= q["ends"] and not self.dropping:
            self._lose_mech("its own weight")
        elif q.get("craft") and self.flying and not self.on:
            if size(self.p) - self.R - (max(0.0, self.high(self.up)) if self.sea else self.high(self.up)) > (
                    spacecar.TAKE_OFF if q["kind"] == "car" else TAKE_OFF):
                self.events.append(("lifts", q))

    def _treads_about(self):
        """For _mechs_about: those whose time is up, wherever they were left."""
        for q in list(self.u.mechs):
            if q is self.mech:
                continue
            if q.get("craft"):  # (it's a ship of yours that stands somewhere, and is in the save only as that)
                self.u.mechs.remove(q)
            elif q.get("ends") and self.u.time >= q["ends"]:
                self.u.mechs.remove(q)
                m = next((m for m in self.mobs.values() if m.look.get("own") == q["id"]), None)
                self._fell_here(q, m)
                if m is not None:
                    m.look.pop("own")
                    self._gives_way(m)
                self.events.append(("gave way", q["name"]))
        for m in self.mobs.values():
            if m.look.get("ends", self.u.time) < self.u.time and m.mode != "down":
                self._gives_way(m)

    def _gives_way(self, m):
        m.health, m.mode, m.clip, m.down, m.t = 0.0, "down", "down", 0.0, 0.0
        self.events.append(("boom", add(m.p, unit(m.p), m.size * 0.4), m.size * 0.5, "mech"))

    def _giant_guns(self, q, s, dt, fire, dig):
        """For _act_mech: the Chimera's shoulders fire by themselves, or where it looks (fire); dig is its arm."""
        eye, aim = self.eye(), self.aim()
        m, d = self.ray(eye, aim, 6000.0)
        goal, what, sees = add(eye, aim, d), self.u.turrets, 1800.0
        if dig and self.arm_in() <= 0 and "hand.r" in q["arms"]:
            self.u.you.more["arm_at"] = self.u.time
            a = self.mech_mount("hand.r")
            self.kicks["hand.r"] = 1.0
            self.events.append(("beam", a, goal, "great beam", 0))
            if d < 5999.0 or m is not None:
                if m is not None:
                    self.strike(m, 30000.0)
                self.burst(goal, 9000.0, 30.0, "you", 0)
                self.events.append(("boom", goal, 30.0, "orbital"))
            self._startle(900.0)
        if what == "missiles" and not fire:
            self.watching = getattr(self, "watching", 0.0) - dt
            near = [b for b in self.shells if b.who and math.dist(b.p, self.p) < 420.0]
            if near and self.watching <= 0:
                b = min(near, key=lambda b: math.dist(b.p, self.p))
                self.shells.remove(b)
                self.watching = 0.35
                self.events.append(("beam", self.mech_mount("shoulder.l"), b.p, "lance", 0))
            return
        if not fire:
            if what == "target":
                o = m if m is not None and self.foe_of_yours(m) else None
            else:
                some = [o for o in self.mobs.values() if self.foe_of_yours(o) and math.dist(o.p, self.p) < sees]
                o = min(some, key=lambda o: math.dist(o.p, self.p), default=None)
            if o is None:
                return
            m, goal = o, add(o.p, unit(o.p), o.size * 0.55)
        for mount, w in q["arms"].items():
            if mount.startswith("shoulder") and w and self.cool.get(mount, 0.0) <= 0 and \
                    genome.HOLDS.get(mount) not in q.get("lost", ()):
                self._fires(mount, w, s, self.mech_mount(mount), goal, m)

    def foe_of_yours(self, m):
        """Whether a mob is out to get you."""
        return m.mode != "down" and not m.pet and not m.look.get("own") and not m.look.get("empty") and \
            self.against(m, None)

    def arm_in(self):
        return max(0.0, self.u.you.more.get("arm_at", -ARM[1]) + ARM[1] - self.u.time)

    def walk_on(self, c):
        """The Chimera that stands here has its feet under it: you're walking (or it's their car, and you're driving).
        Gives the mech."""
        way = self.u.you.more.get("ship_way")
        if c.kind not in BOTH or not way or way[:2] != [self.system, self.body] or genome.laid(c):
            return None
        if self.riding:
            self.get_off()
        q = self.u.new_mech(BOTH[c.kind], "genome", name=c.name, health=c.hull)
        q["craft"], q["guard"] = c.id, 1.0
        q["at"], q["way"] = [self.system, self.body, *way[2:]], list(self.ahead)
        self.climb(q)
        return q

    def walk_off(self):
        """And it's a ship that stands here, or flies: (the Craft, how high)."""
        q = self.mech
        c = self.u.craft(q["craft"])
        high = size(self.p) - self.R - (max(0.0, self.high(self.up)) if self.sea else self.high(self.up))
        self.mech, self.riding, self.flying, self.jetting = None, False, False, False
        self.u.mechs.remove(q)
        if c is not None:
            c.hull = max(genome.CORE, q["health"])
            self.u.you.more["ship_way"] = [self.system, self.body, *map(float, self.up)]
        return c, high


__all__ = ["AIMS", "ARM", "BLOWS", "BOTH", "CLAMPS", "ENDS", "NAMES", "TRAITS", "WALKERS", "Giants", "Strides",
           "Treads",
           "clear_of", "hold_of", "lain", "spec_with", "stands", "trait"]
