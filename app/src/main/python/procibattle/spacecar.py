"""Genome Corp's car, for procibattle.universe and procibattle.outland: it hovers over ground, roads and water, and it's
a ship as well, as small as they come, with a jump drive, shields and one laser in its nose.

    c = u.claim(spacecar.KIND, genomeships.STYLE)     # (for a game's own purposes: it's come upon, like their ships)
    land.walk_on(c); land.walk_off()                  # where it has landed: you're driving it; and it's a ship again

There's one in each galaxy, adrift (procibattle.genomeships.Lineage.strays), and like all that Genome Corp made it can't
be destroyed, bought or copied. On the ground it's a machine as mechs are (procibattle.mechs, kind "car"): where it
looks it goes; held up, it climbs, and a little way off the ground it flies on as a ship. Standard library only.
"""
import math

from . import deepspace as ds

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
KIND = "spacecar"
NAME = "Exon"
OVER = 0.55  # metres it rides above whatever's under it
TAKE_OFF = 32.0  # and how high it's a ship again
CLIMB = 24.0  # metres a second, going up
AHEAD = 0.22  # seconds ahead that it looks for the ground coming up


class Hover:
    """What an Outland has of it."""

    def _under_car(self, d):
        h = self.high(d)
        return max(0.0, h) if self.sea else h

    def _go_car(self, q, s, dt, move, run, jump):
        """For _go_mech: it turns to where you look, and slides a little doing it."""
        self.up = unit(self.p)
        self.ahead = self._flat(self.ahead)
        self.hips = self._flat(self.hips or self.ahead)
        if self.by_legs is not None:                        # (a wheel says, not where you look)
            self.ahead = ds.qturn(ds.qabout(self.up, -s.turn * 0.6 * dt * max(-1.0, min(1.0, self.by_legs))), self.hips)
        side = cross(self.hips, self.up)
        a = math.atan2(-dot(self.ahead, side), dot(self.ahead, self.hips))
        turn = max(-s.turn * dt, min(s.turn * dt, a * (min(1.0, dt * 7.0) if self.by_legs is None else 1.0)))
        self.hips = unit(ds.qturn(ds.qabout(self.up, turn), self.hips))
        self.twist, self.tilt = a - turn, getattr(self, "tilt", 0.0) * max(0.0, 1.0 - 5.0 * dt) + turn * 0.6
        self._guard_step(q, dt)
        self.water, self.jetting, self.capacitor = 0.0, bool(jump), 1.0
        x, z = move
        rise = dot(self.vel, self.up)
        flat = sub(self.vel, mul(self.up, rise))
        top = s.speed[1 if run else 0]
        right = cross(self.hips, self.up)
        want = add(mul(right, x * top * 0.35), self.hips, top * (z if z > 0 else z * 0.4))
        # quick to answer along itself, slower to give up going sideways
        gap = sub(want, flat)
        along = dot(gap, self.hips)
        push = max(-46.0 * dt, min(30.0 * dt, along)) if abs(along) > 1e-9 else 0.0
        flat = add(add(flat, self.hips, push), sub(gap, mul(self.hips, along)), min(1.0, s.grip * dt))
        step = self._clear(self.p, mul(flat, dt), 1.5)
        step = self._works_clear(self.p, step, 1.5)
        if size(step) < size(flat) * dt * 0.5 and size(flat) > 1.0:  # (up against something)
            flat = mul(step, 1.0 / max(dt, 1e-6))
        self.p = add(self.p, step)
        self.up = unit(self.p)
        front = unit(add(self.p, flat, AHEAD))
        low = self._under_car(self.up)
        ground = max(low, self._under_car(front) - 0.6)
        off = size(self.p) - self.R - ground
        if jump:
            rise += (CLIMB - rise) * min(1.0, dt * 2.2)
        elif off > OVER + 1.5:  # it settles; it doesn't fall
            rise += (max(-14.0, -1.2 * (off - OVER)) - rise) * min(1.0, dt * 2.0)
        else:
            rise = (OVER - off) * 7.0
        self.p = add(self.p, self.up, rise * dt)
        h = size(self.p)
        if h < self.R + low + 0.15:
            self.p, rise = mul(self.up, self.R + low + 0.15), max(0.0, rise)
        self.flying = off > 2.5
        self.on = not self.flying
        self.vel = add(flat, self.up, 0.0 if self.on and not jump else rise)
        self.speed = size(flat)
        self.clip = "sit"
        for m in list(self.mobs.values()):  # whoever's out to get you, and in the way
            if self.speed > 14 and self.on and m.mode != "down" and self.foe_of_yours(m) and \
                    m.size < 4 and math.dist(m.p, self.p) < 2.0 + m.size * 0.3:
                self.strike(m, self.speed * 9.0)
                self.events.append(("stomp", m.p, 1.5))
        q["at"] = [self.system, self.body, *map(float, self.up)]
        q["way"], self.f["at"] = list(map(float, self.hips)), list(q["at"])
        self._treads_step(q)


__all__ = ["KIND", "NAME", "OVER", "TAKE_OFF", "Hover"]
