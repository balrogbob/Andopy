"""Genome Corp's ships, for procibattle.universe and procibattle.skirmish: one of each class that fights. Two of them
are left in any one galaxy (its seed says which), adrift where nobody goes, and so is a car (procibattle.spacecar).

    u.strays()                                   # [(kind, system, body, place)] of those nobody has found yet
    u.genome_clue(r)                             # somebody lets something slip: a line, or ""
    u.stray_lines(i)                             # all you've been told about one of them
    c = u.claim("fighter!genome", "aumbrel")     # (for a game's own purposes: they're come upon, never sold)
    u.stow(fighter, c); u.rider(c)               # a suit's arms round a ship of its own sort

They're kinds of ship like prototypes ("class!genome"): several times what their class is, and like Genome Corp's mechs
(procibattle.genome) they can't be destroyed, bought, copied, sold or taken apart. What's left of one is whole again
after a day left alone.

A scout, an interceptor or a fighter of theirs is a **suit**: a cockpit, two beams that fire ahead, engines, and four
long arms that close round a ship of the same class. Held like that she lends the suit her guns, her thrusters and her
shields. All the others have four docks outside, for small ships, on top of whatever hangar there is.

Lineage is what a Universe has of it, Suits a Scene. Standard library only.
"""
import math
import random
from functools import lru_cache

from . import deepspace as ds
from . import arcology, genome, spacecar

add, sub, mul, dot, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.unit, ds.size
ZERO = (0.0, 0.0, 0.0)
MARK = "!genome"
STYLE = "aumbrel"  # whose curves theirs are nearest to (hifi.strange paints them)
NAMES = {
    "scout": "Axon", "interceptor": "Codon", "fighter": "Allele", "bomber": "Plasmid", "corvette": "Ribosome",
    "gunship": "Centromere", "frigate": "Nucleus", "destroyer": "Chromatin", "cruiser": "Epistasis",
    "carrier": "Phylum", "supercarrier": "Kingdom", "dreadnought": "Apoptosis"
}
KINDS = tuple(k + MARK for k in NAMES)
CAR = spacecar.KIND  # and a car, which is a ship as well: there's one everywhere, besides those two
WORN = ("scout", "interceptor", "fighter")  # those that are suits
FEW = 2  # how many there are in a galaxy
OUTSIDE = 4  # docks on the hull of the others
TIMES = {"S": 5.0, "M": 5.0, "L": 5.0, "XL": 4.0, "XXL": 3.5}  # hull and shields, times their class's
HURTS = 4.0  # and what their guns do
BEAM = (46.0, 0.1, 3200.0, 0.022)  # each of a suit's two beams: damage, seconds between, reach, what it takes
LENDS = 0.6  # how much of a held ship's thrust comes on top
CLUES = 4
GUARDS = {  # what's still there to look after one
    "S": ["fighter", "interceptor", "interceptor"], "M": ["corvette", "fighter", "fighter"],
    "L": ["gunship", "corvette", "corvette", "fighter", "fighter"],
    "XL": ["frigate", "gunship", "corvette", "corvette", "fighter", "fighter"],
    "XXL": ["frigate", "frigate", "gunship", "gunship", "corvette", "fighter", "fighter"]
}


def is_one(kind):
    return isinstance(kind, str) and kind.endswith(MARK)


def theirs(kind):
    """Whether it's one of these, or their car."""
    return kind == CAR or is_one(kind)


def name_of(kind):
    return spacecar.NAME if kind == CAR else NAMES[ds.base(kind)]


def beams(kind):
    """The beams it has that fire ahead: where they are (x and z, in lengths of the hull), and how hard for a suit's."""
    return ((-0.085, 0.085), 0.30, 1.0) if suit(kind) else ((0.0, ), 0.47, 2.0) if kind == CAR else ((), 0.0, 0.0)


def suit(kind):
    """Whether it's one that holds a ship of its own class in its arms."""
    return is_one(kind) and ds.base(kind) in WORN


@lru_cache(None)
def _spec(kind):
    if kind not in KINDS:
        raise KeyError(kind)
    s = ds.CLASSES[ds.base(kind)]
    k = TIMES[s["size"]]
    return dict(s, push=tuple(p * 1.4 for p in s["push"]), agile=s["agile"] * 1.35, turn=s["turn"] * 1.25,
                fast=round(s["fast"] * 1.3), stride=s["stride"] * 1.8, hull=s["hull"] * k, shield=s["shield"] * k)


def spec(kind):
    """Its line in deepspace.CLASSES."""
    return dict(_spec(kind))


def row(kind):
    """And in universe.SHIPS."""
    from .universe import SHIPS
    if kind not in KINDS:
        raise KeyError(kind)
    hold, price, guns, turrets = SHIPS[ds.base(kind)]
    if suit(kind):
        return 0, price * 10.0, 2, 0
    return hold * 2, price * 10.0, guns, turrets


def hold_of(kind, i=0):
    """Where the i-th ship's held outside a hull: (the place, how it's turned), the hull's own axes."""
    long = ds.spec_of(kind)["long"]
    if suit(kind):  # (under it, in its arms)
        return (0.0, -0.27 * long, 0.0), (1.0, 0.0, 0.0, 0.0)
    e, z = (1, -1)[i % 2], (1, -1)[i // 2 % 2] * max(15.0, 0.13 * long) - 0.03 * long
    return (e * reach(kind), 0.0, z), (1.0, 0.0, 0.0, 0.0)

SIDES = {"bomber": 6.0, "corvette": 8.5, "gunship": 11.0, "frigate": 32.0, "destroyer": 54.0, "cruiser": 96.0,
         "carrier": 131.0, "supercarrier": 494.0, "dreadnought": 468.0}  # how far out a hull goes there, metres


def reach(kind):
    """How far out from its middle those docks are."""
    return SIDES[ds.base(kind)] + 14.0


class Lineage:
    """What a Universe has of them."""

    def _strays(self):
        """[kind, system, body, x, y, z, how much you've been told] of each; kind "": it's been found."""
        more = self.you.more
        got = more.get("strays")
        if got is None or len(got) <= FEW + 1:  # (none yet, or a save from before there was a car, or a station)
            old, got = got or [], []
            r = random.Random(f"genome-ships-{self.seed}")
            v = self.vault_at()
            some = [s.id for s in self.systems if s.bodies]
            far = [i for i in some if i and self.systems[i].danger > 0.2 and (v is None or i != v[1])]
            far = far or some[1:] or some
            r.shuffle(far)
            for i, k in enumerate((*r.sample(KINDS, FEW), CAR, arcology.KIND) if far else ()):
                s = self.systems[far[i % len(far)]]
                n = r.randrange(len(s.bodies))
                way = unit((r.uniform(-1, 1), r.uniform(-0.7, 0.7), r.uniform(-1, 1)))
                got.append([k, s.id, n, *mul(way, s.bodies[n]["true"] / ds.SHRINK + r.uniform(1.1e7, 2.2e7)), 0])
            more["strays"] = got = old + got[len(old):]
        return got

    def _stray_on(self):
        return self.you.more.get("genome", {}).get("on", True)

    def strays(self):
        """[(kind, system, body, place on the chart, its number)] of those that nobody has found."""
        if not self._stray_on():
            return []
        return [(k, s, b, add(self.systems[s].bodies[b]["at"], (x, y, z)), i)
                for i, (k, s, b, x, y, z, _) in enumerate(self._strays()) if k]

    def stray_known(self, i):
        return self._strays()[i][6]

    def stray_lines(self, i):
        """All that you've been told about one."""
        k, s, b, *_, n = self._strays()[i]
        if not k:
            return []
        s, what = self.systems[s], ds.base(k)
        if k == CAR:
            return ["Genome Corp built a car, for the only customer who ever asked. It hovers, and it also flies to "
                    "the stars",
                    f"Its owner drove it to {s.name}, got out to look at the view, and was never seen again",
                    f"It's still up there, a long way out from {s.bodies[b]['name']}, with its lights off",
                    f"Just where it drifts, near {s.bodies[b]['name']}: it's marked for you now"][:n]
        if k == arcology.KIND:
            return ["Genome Corp lived aboard its own station. When people came to ask questions, it left",
                    f"It stopped in {s.name}, and it has never answered a call since",
                    f"It's a long way out from {s.bodies[b]['name']}: whole, dark, and big enough to live in",
                    f"Just where it drifts, near {s.bodies[b]['name']}: it's marked for you now"][:n]
        a = "an" if what[0] in "aeiou" else "a"
        return [f"Genome Corp built {a} {what} of its own. It was never sold, and it was never scrapped",
                f"It was heard from for the last time in {s.name}, and nobody went to look",
                f"It's adrift a long way out from {s.bodies[b]['name']}, with its lights off and something guarding it",
                f"Just where it drifts, near {s.bodies[b]['name']}: it's marked for you now"][:n]

    def _tell_stray(self, i):
        q = self._strays()[i]
        q[6] += 1
        if q[6] >= CLUES:
            signals = self.you.more.setdefault("signals", [])
            if f"genome-{i}" not in signals:
                signals.append(f"genome-{i}")
        return self.stray_lines(i)[-1]

    def genome_clue(self, r=random, most=CLUES):
        """You're told the next thing about one of Genome Corp's machines, whichever comes up: a line, or "" when
        there's nothing more to know. most: how much the likes of these can know."""
        some = []
        if self.vault_at() is not None and self.vault_known() < min(most, genome.CLUES):
            some.append(-1)
        some += [i for *_, i in self.strays() if self.stray_known(i) < most]
        if not some:
            return ""
        i = r.choice(some)
        return self.vault_clue() if i < 0 else self._tell_stray(i)

    def _found_stray(self, kind):
        for q in self._strays():
            if q[0] == kind:
                q[0] = ""
                self.note("genome", "ship" if is_one(kind) else "car" if kind == CAR else "station")

    # ------------------------------------------------------------------ what they hold
    def outside(self, c):
        """Those of your ships that a ship has in her clamps, in their order: they fill before her hangar does."""
        if not is_one(c.kind):
            return []
        some = [o for o in self.aboard(c) if ds.spec_of(o.kind)["size"] == "S"]
        return some[:1 if suit(c.kind) else OUTSIDE]

    def rider(self, c):
        """The ship a suit has its arms round, or None."""
        return next(iter(self.aboard(c)), None) if suit(c.kind) else None

    def _lend(self):
        """Suits have the use of what they hold (Craft.held)."""
        for c in self.you.ships:
            if suit(c.kind):
                c.held = self.rider(c)


def with_held(c, s):
    """What a suit's deepspace.Ship is made with, if there's a ship in its arms."""
    o = c.held
    if o is None:
        return s
    t = o.spec()
    return dict(s, push=tuple(a + b * LENDS for a, b in zip(s["push"], t["push"])), fast=s["fast"] + t["fast"] * 0.3,
                stride=max(s["stride"], t["stride"]) * 1.15, shield=s["shield"] + t["shield"])


class Suits:
    """What a Scene has of them."""

    def _suits_start(self):
        self._beam_wait, self._grip = 0.0, None

    def _suits_step(self):
        """What a suit holds has changed: it flies differently."""
        c = self.u.ship
        self.u._lend()
        now = (c.id, c.held.id if c.held else 0) if suit(c.kind) else None
        if now != self._grip:
            self._grip = now
            if now:
                self.ship.spec.update(c.spec())
        for m in self.movers.values():
            if m.craft and suit(m.kind) and (o := self.u.craft(m.craft)) is not None:
                hurts, was = o.hurts * _with(o), m.spec["shield"]
                if abs(m.hurts - hurts) > 1e-6:
                    m.hurts = hurts
                    m.spec.update(o.spec())
                    m.shield *= m.spec["shield"] / was

    def _suit_beams(self, dt, fire):
        """The beams a suit has of its own (or their car), straight ahead: they hit what's there at once."""
        self._beam_wait -= dt
        s = self.ship
        hurt, every, far, takes = BEAM
        if not fire or self._beam_wait > 0 or self.energy < 0.03 or s.stride:
            return
        self._beam_wait = every
        self.energy -= takes
        t, aim, long = self.movers.get(self.target), s.ahead, s.spec["long"]
        if t is not None:
            p = self.rel(t.ship.at)
            if size(p) < far * 1.1 and dot(unit(p), aim) > math.cos(math.radians(6.0)):
                aim = unit(p)
        some, z, k_ = beams(self.u.ship.kind)
        for x in some:
            a = ds.qturn(s.q, (x * long, 0.0, z * long))
            hit, d = None, far
            for m in self.movers.values():
                if m.side == "you":
                    continue
                p = self.rel(m.ship.at)
                along = dot(sub(p, a), aim)
                if -m.long < along < d + m.long and self._in_hull(m, a, 0.4, add(a, aim, d)):
                    k = max(0.0, along - m.long * 0.2)
                    if k < d:
                        hit, d = m, k
            self.events.append(("beams", a, add(a, aim, d), hit is not None))
            if hit is not None:
                self.hurt(hit, hurt * k_ * self.u.ship.hurts, "you", 0)

    def stray_near(self, f):
        """You've come on one: there it is, with nobody aboard, and what still guards it wakes."""
        i = int(f.key.rsplit("-", 1)[1])
        got = next((q for q in self.u.strays() if q[4] == i), None)
        if got is None:
            return
        kind, r = got[0], random.Random(f.seed)
        if kind == arcology.KIND:
            p = self.u._come_on_it(got[1], got[2], f.at)
            for n, k in enumerate(GUARDS["L"]):
                off = unit((r.uniform(-1, 1), r.uniform(-0.5, 0.5), r.uniform(-1, 1)))
                g = self._mover(k, "reavers", self.space.move(f.at, mul(off, 1500.0 + 200.0 * n)), mul(off, -1), "Warden",
                                mode="fight", quarry=0, angry=True)
                g.style, g.nerve = "engine", True
            self.near = sorted(self.u.spots(), key=lambda q: math.dist(q.at, self.ship.at))[:4]
            self.events.append(("karyon", p.id))
            return
        m = self._empty(kind, "league", f.at, 1.0, style=STYLE)
        m.empty = 1.0e9
        m.ship.q = ds.qabout(unit((r.uniform(-1, 1), 1.0, r.uniform(-1, 1))), r.uniform(0, 6))
        way = unit(self.rel(f.at), self.ship.ahead)
        for n, k in enumerate(GUARDS[ds.spec_of(kind)["size"]]):
            off = unit((r.uniform(-1, 1), r.uniform(-0.5, 0.5), r.uniform(-1, 1)))
            at = self.space.move(f.at, add(mul(way, 900.0 + m.long), off, 500.0 + 160.0 * n + m.long * 0.6))
            g = self._mover(k, "reavers", at, mul(way, -1), "Warden", mode="fight", quarry=0, angry=True)
            g.style, g.nerve = "engine", True
        self.events.append(("contact", g.id))


def _with(c):
    """How many times more guns a suit has with what it holds."""
    o = c.held
    return 1.0 if o is None else 1.0 + o.guns[0] * o.hurts / max(1.0, 2.0 * c.hurts)


__all__ = ["BEAM", "CLUES", "FEW", "GUARDS", "KINDS", "MARK", "NAMES", "OUTSIDE", "STYLE", "WORN", "Lineage", "Suits",
           "beams", "hold_of", "is_one", "name_of", "reach", "row",
           "spec", "suit", "theirs", "with_held"]
