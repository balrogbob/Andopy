"""Ships that fire on the ground from over it, for procibattle.outland: yours, wherever you point or at whatever they
see near you, and those of whoever's against you. Shells don't care whose side you're on.

    land.overhead = barrage.over(scene, land.body)     # now and then: the ships that are over it, dicts
    land.call_fire(p)                                  # on a place on the ground; "" or why not
    land.at_will = True                                # yours keep firing at any enemy they see, near you or not
    land.danger(p)                                     # whether you're too near a place for comfort

A dome (mechs.WORKS) stops every shell; an uplink has yours fire twice as often, and nearer the mark. Standard library
only.
"""
import math
import random

from . import deepspace as ds
from .mechs import Shell

add, sub, mul, dot, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.unit, ds.size
SHIPS = {  # by size: shells in a salvo, what each does, how wide it bursts, how far they stray, seconds to the next
    "S": (2, 160.0, 7.0, 7.0, 9.0),
    "M": (3, 420.0, 12.0, 13.0, 12.0),
    "L": (5, 900.0, 18.0, 20.0, 16.0),
    "XL": (7, 1400.0, 24.0, 28.0, 20.0),
    "XXL": (9, 2200.0, 32.0, 36.0, 26.0)
}
HIGH = 2600.0  # metres up a shell's first seen
FAST = 620.0  # metres a second
SEEN = 650.0  # how far from you your ships look for something to fire at


def over(sc, body):
    """The armed ships of a Scene that could fire on a body of its system: [{id, name, side, size}]. Yours is 0."""
    from .universe import SHIPS as SHIPS_OF
    if not sc.u.allows("bombardment"):
        return []
    b = sc.space.bodies[body + 1]
    out = []

    def near(ship):
        return math.dist(ship.at, b.at) - b.small < b.true * 1.6 and not ship.landed and ship.stride < 2000

    if near(sc.ship) and not sc.docked and not (sc.suited or sc.podded) and sum(SHIPS_OF[sc.ship.kind][2:4]):
        out.append(dict(id=0, name=sc.u.ship.name, side="you", size=sc.ship.spec["size"]))
    for m in sc.movers.values():
        if m.host < 0 and m.ship.kind in ds.CLASSES and near(m.ship) and m.armed and (
                m.craft or sc.u.hostile("you", m.side) and m.ship.spec["size"] not in "SM"):
            out.append(dict(id=m.id, name=m.name, side="you" if m.craft else m.side, size=m.ship.spec["size"]))
    return out


def where(sc, land, at):
    """Where something on a Scene's chart is for somebody on the ground: a place in the planet's own axes."""
    b = sc.space.bodies[land.body + 1]
    n, h = b.up(at)
    return mul(b.inside(n), land.R + h)


def skyward(sc, land, a, way, kills=True):
    """What a shot from the ground straight up at `way` meets: a mover of the Scene, "you" (your own ship), or None.
    kills: and it's the end of it, whatever it was."""
    best, hit = 4.0e5, None
    some = [("you", sc.ship)] if not (sc.docked or sc.ship.landed) else []
    for m, ship in some + [(m, m.ship) for m in sc.movers.values() if m.host < 0]:
        v = sub(where(sc, land, ship.at), a)
        d = size(v)
        if d < best and dot(v, way) > 0:
            off = size(sub(v, mul(way, dot(v, way))))
            if off < max(ship.spec["long"] * 0.42, d * 0.0035):
                best, hit = d, m
    if hit is not None and kills:
        if hit == "you":
            sc.hurt_you(1.0e9)
        else:
            sc.hurt(hit, 1.0e9)
    return hit


class Barrage:
    """What an Outland has of it."""

    def _barrage_start(self):
        self.overhead, self.coming, self.fired_last = [], [], {}
        self.at_will = bool(self.u.you.more.get("at_will"))

    def fire_at_will(self, on):
        self.at_will = self.u.you.more["at_will"] = bool(on)

    def yours_over(self):
        return [o for o in self.overhead if o["side"] == "you"]

    def _aided(self):
        """Whether there's an uplink of yours here."""
        return any(w["kind"] == "uplink" and w["done"] >= 1 and math.dist(self.work_at(w), self.p) < 6000
                   for w in self.works_here())

    def _ready(self, o):
        t = SHIPS[o["size"]][4] * (0.5 if self._aided() else 1.0)
        return self.u.time - self.fired_last.get(o["id"], -99.0) >= t

    def ready_in(self):
        """Seconds till one of yours can fire again (0: now), or None when there's none over you."""
        some = self.yours_over()
        k = 0.5 if self._aided() else 1.0
        return min((max(0.0, SHIPS[o["size"]][4] * k - self.u.time + self.fired_last.get(o["id"], -99.0))
                    for o in some),
                   default=None)

    def danger(self, p):
        some = self.yours_over()
        wide = max((SHIPS[o["size"]][2] + SHIPS[o["size"]][3] for o in some), default=0.0)
        return math.dist(p, self.p) < wide * 1.3 + 4.0

    def call_fire(self, p):
        """Every ship of yours that's ready fires on a place. "" or why not."""
        if self.cave is not None:
            return "They can't hear you down here"
        some = self.yours_over()
        if not some:
            return "There's no ship of yours over you with guns"
        some = [o for o in some if self._ready(o)]
        if not some:
            return "They're loading"
        for o in some:
            self._salvo(o, p)
        return ""

    def _salvo(self, o, p):
        """One ship's, on its way: it's a few seconds coming."""
        n, damage, wide, stray, _ = SHIPS[o["size"]]
        r = self.rng
        side = o["side"]
        if side == "you" and self._aided():
            stray *= 0.4
        self.fired_last[o["id"]] = self.u.time
        up = unit(p)
        e = unit(ds.cross(up, (0.31, 0.9, 0.2)))
        f = ds.cross(up, e)
        a = random.Random(f"{o['id']}{int(self.u.time // 300)}").uniform(0, 2 * math.pi)
        lean = add(add(mul(up, 1.0), e, 0.35 * math.cos(a)), f, 0.35 * math.sin(a))  # where it's coming from
        for i in range(n):
            at = add(add(p, e, r.gauss(0, stray * 0.6)), f, r.gauss(0, stray * 0.6))
            at = mul(unit(at), self.R + self.high(unit(at)))
            self.coming.append((1.6 + i * r.uniform(0.25, 0.5), at, unit(lean), damage, wide, side))
        self.events.append(("salvo", o["name"], side, p, n))

    def _barrage(self, dt):
        """For step(): what's been fired comes down, and ships at will look for more."""
        if self.coming:
            wait, self.coming = self.coming, []
            for t, at, lean, damage, wide, side in wait:
                if t - dt > 0:
                    self.coming.append((t - dt, at, lean, damage, wide, side))
                    continue
                self.shells.append(Shell(add(at, lean, HIGH), mul(lean, -FAST), "orbital", damage, wide, side, -1,
                                         HIGH / FAST + 2.0))
                self.events.append(("incoming", at, side))
        if self.cave is not None or not self.overhead or self.dead:
            return
        for o in self.overhead:
            if not self._ready(o) or o["side"] == "you" and not self.at_will:
                continue
            k = SHIPS[o["size"]]
            if o["side"] == "you":
                foes = [m for m in self.mobs.values() if m.mode != "down" and self._foe_of_yours(m)
                        and math.dist(m.p, self.p) < SEEN]
                if not foes:
                    continue
                m = max(foes, key=lambda m: m.most - math.dist(m.p, self.p) * 0.5)
                self._salvo(o, m.p)
            elif self.rng.random() < dt * 0.05:  # (they've other things to shoot at, and aren't sure where you are)
                off = k[3] * 2.5
                p = add(self.p, (self.rng.gauss(0, off), self.rng.gauss(0, off), self.rng.gauss(0, off)))
                self._salvo(o, mul(unit(p), self.R + self.high(unit(p))))

    def _foe_of_yours(self, m):
        if m.pet or m.look.get("own") or m.look.get("empty"):
            return False
        if m.kind == "mech":
            return self.against(m, None)
        return m.kind in ("raider", "warden") or m.kind == "beast" and m.mode == "fight" and m.size > 2.5
