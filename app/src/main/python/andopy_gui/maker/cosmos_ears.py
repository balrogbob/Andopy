"""Where sounds are in the space game (andopy_gui.ears): shots, engines, footsteps and voices come from whoever makes
them, in space, on the ground and in rooms alike.

    self.sound("explosion", 0.5, at=self.afar(e[1]))          # metres from your ship, on the chart's axes
    self.sound("laser", 0.2, at=self.ashore(mob))             # on the planet you're on foot on (its own axes)
    self.sound("lever", 0.3, at=self.aboard(thing.p))         # in the room you're in (its own axes)

Each gives a function that says where that is from the eye, whenever it's asked; and the eye is at (0, 0, 0).
"""

import math

import numpy as np

from andopy_gui import ears, procgen
from procibattle import citycars
from procibattle.deepspace import size

FAR = 1.0e7                                              # (how loud things are far off is the game's own say)
OVER = 110.0                                             # metres: the flying cars that are heard
INDOORS = ("deck", "aboard", "raid")


class _Eye:
    """The picture's camera, whichever it is by now."""

    position = (0.0, 0.0, 0.0)

    def __init__(self, pic):
        self.pic = pic

    target = property(lambda self: self.pic.look.camera.target)
    up = property(lambda self: self.pic.look.camera.up)


class Ears:
    """The part of a cosmos_game.Voyage that places its sounds."""

    hums = tread = None

    # ------------------------------------------------------------------ places
    def afar(self, p):
        """p: from your ship as it is now, or a skirmish.Mover (it's followed)."""
        sc = self.sc
        if hasattr(p, "ship"):
            return lambda: sc.space.look(self.eye_at, p.ship.at)
        at = sc.space.move(sc.ship.at, tuple(map(float, p)))
        return lambda: sc.space.look(self.eye_at, at)

    def ashore(self, p):
        """p: on the axes of the planet you walk on, or an outland.Mob (it's followed)."""
        def now():
            if self.pic.on is None:
                return None
            T, eye, _ = self.pic.on
            return T[:3, :3] @ (np.asarray(p.p if hasattr(p, "p") else p, float) - eye)
        return now

    def aboard(self, p):
        """p: in the room you're in, or an outland.Folk (they're followed)."""
        def now():
            B = self.pic.stood
            if B is None:
                return None
            x, y, z = (p.at[0], p.y + 1.5, p.at[1]) if hasattr(p, "at") else p
            return B[:3, :3] @ np.array([x, y, z], float) + B[:3, 3]
        return now

    def ear(self):
        """The camera to hear by, or None before there's been a picture."""
        return _Eye(self.pic) if self.pic.look is not None else None

    def sound(self, name, volume=0.5, pitch=1.0, pan=0.0, at=None):
        """at: afar(), ashore() or aboard() a place; else it's right here."""
        ear = self.ear() if at is not None else None
        if ear is None:
            procgen.play(name, volume, pitch, pan)
        else:
            procgen.play(name, volume, pitch, at=at, camera=ear, reach=FAR)

    def mouth(self, who):
        """Where somebody who speaks is, if they're here: else it comes over the radio."""
        if self.mode in INDOORS and self.deck is not None:
            for f in self.deck.folk:
                if f.name and (who == f.name or who.startswith(f.name + ",")):
                    return self.aboard(f)
        elif self.mode == "foot" and self.land is not None:
            m = self.land.mobs.get(self.facing)
            if m is not None and m.mode != "down":
                return self.ashore(m)
        return None

    # ------------------------------------------------------------------ what goes on
    def hear(self, dt, on):
        """Each frame: the engines of what's near, and everybody's footsteps."""
        ear = self.ear()
        if ear is None:
            return
        if self.hums is None:
            self.hums = ears.Hums(ear, reach=FAR, most=6)
            self.tread = ears.Steps(ear, reach=14.0, volume=0.35)
        self.hums.update(self._engines() if on else (), dt)
        if on:
            self._treads()

    def hush(self):
        if self.hums is not None:
            self.hums.stop()
            self.tread.clear()

    def _engines(self):
        sc, L, out = self.sc, self.land, []
        foot = self.mode == "foot" and L is not None
        if not foot and (self.mode != "fly" or self.parked) or foot and L.cave is not None:
            return out
        for m in sc.movers.values():
            long = m.ship.spec["long"]
            far = size(sc.rel(m.ship.at))
            loud = 0.30 / (1.0 + (far / (40.0 + 2.0 * long)) ** 2)
            if loud > 0.01:
                out.append((m.id, "engine_jet", self.afar(m), loud, 0.35 + 0.6 / (1.0 + long / 60.0)))
        if foot and L.city is not None:
            here = L.city.inn(L.p)
            for q in L.autos:
                far = math.hypot(q.x - here[0], q.z - here[2])
                if far < 45.0:
                    hover = q.kind in citycars.HOVER
                    out.append((id(q), "engine_jet" if hover else "engine_truck",
                                self.ashore(L.city.out(q.x, 0.8, q.z)), 0.22 / (1.0 + (far / 9.0) ** 2),
                                1.5 if hover else 1.1))
            for kind, _, x, y, z, _, which in L.air_cars(OVER, 3):           # (those over the streets hum by)
                far = math.dist((x, y, z), here)
                out.append((("over", *which), "engine_jet", self.ashore(L.city.out(x, y, z)),
                            0.2 / (1.0 + (far / 24.0) ** 2), 0.9 if kind == "lifter" else 1.25))
        return out

    def _treads(self):
        if self.mode in INDOORS and self.deck is not None:
            for f in self.deck.folk:
                if f.speed > 0.2:
                    self.tread.step(id(f), (f.at[0], f.y, f.at[1]), "footstep_stone", seen=self.aboard)
        elif self.mode == "foot" and self.land is not None:
            L = self.land
            name = "footstep_grass" if L.kind in ("terran", "jungle", "ocean") else "footstep_gravel"
            for m in L.mobs.values():
                if m.speed > 0.2 and m.mode != "down" and not m.lift:
                    self.tread.step(m.id, m.p, "footstep_stone" if L.city is not None else name,
                                    max(0.5, m.size / 1.8), seen=self.ashore)
