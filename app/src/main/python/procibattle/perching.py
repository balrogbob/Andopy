"""Landing on asteroids, for procibattle.skirmish. The big ones (BIG metres and up) have a faint pull of their own, and
small and medium ships can stand on them: the ship finds somewhere flat, stops over it, turns upright and lets herself
down. A rock that has a ship on it doesn't turn any more.

    why, rock = scene.may_alight()           # "" and the rock she'd land on, or why not (and None if there's none near)
    scene.alight(rock)                       # she takes herself down: scene.setting is a Setting till she stands
    scene.perched                            # the rock she stands on, or None; to push up (thrust) is to lift off
    pull_of(rock), up_at(rock, work, p)      # m/s2, and which way is up at a place in the rock's own axes

Flown down by hand, gently and the right way up, she stands just as well. Events: ("settling", key), ("perched", key),
("lifted", key). Standard library only, but for what a rock's shape is asked of."""
import math
from dataclasses import dataclass

from . import deepspace as ds
from .berthing import _between, _curve, smooth
from .deepspace import add, dot, mul, size, sub, unit

ZERO = 0.0, 0.0, 0.0
BIG = 200.0                                              # metres: what there is to land on, and pulls
PULL = 0.0024, 1.2                                       # m/s2 for each metre of it, and the most
FELT = 45.0                                              # metres from its face: as far as that's to be noticed
FROM, FAST = 700.0, 90.0                                 # metres and m/s: where and how she can begin to land
STEEP, ROUGH = math.radians(27.0), 0.10                  # the most slope to stand on; lumps, for her length
SOFT = 9.0                                               # m/s: flown down by hand, no faster than this


@dataclass
class Setting:
    """A ship letting herself down, in the rock's own axes."""
    key: tuple
    at: tuple
    vel: tuple
    q: tuple
    hover: tuple
    down: tuple
    stand: tuple                                         # how she'll be turned
    times: tuple                                         # seconds: over there, and down
    t: float = 0.0

    @property
    def share(self):
        return min(1.0, self.t / sum(self.times))


def pull_of(k):
    """How hard a rock pulls, by its face (m/s2): 0 for the small ones."""
    return min(PULL[1], k.size * PULL[0]) if k.size >= BIG and not k.sea else 0.0


def up_at(k, work, p):
    """Which way is up over a place in a rock's own axes."""
    if k.sea:
        return 0.0, 1.0, 0.0
    return unit(tuple(float(v) / (float(s) * k.size / 2)**2 for v, s in zip(p, work.shape)), (0.0, 1.0, 0.0))


def _turn_in(t, q):
    """How something's turned, as a rock that's turned so has it."""
    return ds.qunit(ds.qmul((t[0], -t[1], -t[2], -t[3]), q))


def _tall(s):
    """From a ship's middle down to her feet."""
    return getattr(s, "tall", s.spec["long"] * 0.09 + 1.5)


class Perches:
    """The part of a Scene that has to do with it."""
    setting = None
    _why = ""

    # ------------------------------------------------------------------ where
    def _perch(self):
        """What's kept of it: {"craft", "rock"}, or None."""
        d = self.u.you.more.get("perch")
        return d if d and d["craft"] == self.u.ship.id and not self.docked else None

    @property
    def perched(self):
        """The rock your ship stands on (with you in her), or None."""
        d = self._perch()
        return self._stones.get(tuple(d["rock"])) if d else None

    def off_face(self, k, at=None):
        """How far from a rock's face you are (or a place on the chart is): metres, and where that is in its axes."""
        p = ds.qback(self.rock_turned(k), self.space.look(k.at, at or self.ship.at))
        return float(self.work_on(k).at([p])[0]), p

    def big_rock(self, far=FROM):
        """The big rock that's nearest, its face within so far of you, or None."""
        some = [(size(self.rel(k.at)) - k.size * 0.45, i, k) for i, k in enumerate(self.rocks) if k.size >= BIG]
        best = min(some, default=None)
        return best[2] if best is not None and best[0] < far else None

    def may_alight(self, k=None):
        """(why you can't land on it or "", the rock: the nearest big one if it's not said)."""
        s = self.ship
        k = k or self.deck_near(FROM) or self.big_rock()
        if k is None or self.docked or self.suited or self.podded or self.tow is not None or self.setting is not None \
                or self.clamped is not None or self.perched is not None:
            return "There's nothing to land on", None
        if not s.spec["lands"] or s.spec["size"] not in "SM":
            return "She's too big to land on that", k
        if s.stride or size(s.vel) > FAST:
            return "Slower, to land on it", k
        return "", k

    def find_spot(self, k, near):
        """Somewhere flat for your ship, as near as can be to a place in the rock's axes: (where the ground is, which
        way she stands up, how rough it is), or None."""
        import numpy as np
        if k.sea:
            return self.deck_spot(k, near)
        w, s = self.work_on(k), self.ship
        long = s.spec["long"]
        wide = long * 0.3
        first = unit(tuple(map(float, near)), (0.0, 1.0, 0.0))
        side = unit(ds.cross(first, (0.0, 1.0, 0.0) if abs(first[1]) < 0.9 else (1.0, 0.0, 0.0)))
        over = ds.cross(first, side)
        ways, r = [first], k.size * 0.4
        for ring in range(1, 8):
            a = min(1.45, ring * max(14.0, long * 0.6) / r)
            ways += [add(mul(first, math.cos(a)), add(mul(side, math.cos(b)), over, math.sin(b)), math.sin(a))
                     for b in (2 * math.pi * i / (4 + 2 * ring) for i in range(4 + 2 * ring))]
        ahead = ds.qback(self.rock_turned(k), s.ahead)
        taken, base = self._spoken_for(k), self.base_on(k)
        best = None
        for way in ways:
            p = mul(way, w._out(way))
            if any(size(sub(p, q)) < far + long for q, far in taken) or base is not None and base.building.steps and \
                    base.far(p) < long * 0.6 + 8.0:
                continue
            up = up_at(k, w, p)
            x = unit(ds.cross(up, ahead), side)
            z = ds.cross(x, up)
            feet = [(a * wide, b * long * 0.4) for a in (-1, 0, 1) for b in (-1, 0, 1)]
            highs = self._heights(w, p, x, up, z, feet, long)
            if highs is None:
                continue
            A = np.array([(a, b, 1.0) for a, b in feet])
            (kx, kz, c), *_ = np.linalg.lstsq(A, highs, rcond=None)
            rough = float(np.abs(A @ (kx, kz, c) - highs).max())
            steep = math.atan(math.hypot(kx, kz))
            score = rough / long * 6.0 + steep + size(sub(way, first)) * 0.25
            if steep < STEEP and rough < max(1.0, long * ROUGH) and (best is None or score < best[0]):
                n = unit(add(add(up, x, -float(kx)), z, -float(kz)))
                lift = float(c) + rough * 0.7
                best = score, add(p, up, lift), n, rough
        return best[1:] if best is not None else None

    def _spoken_for(self, k):
        """Where on a rock there's a station over it, or other ships stand: [(place, how far that reaches)]."""
        t, out = self.rock_turned(k), []
        here = self.station_on(k)
        if here is not None:
            out.append((ds.qback(t, self.space.look(k.at, here.at)), 150.0))
        for o in self.rocks:
            if o is not k and size(at := self.space.look(k.at, o.at)) < (k.size + o.size) * 0.7:
                out.append((ds.qback(t, at), o.size * 0.55))
        for m in self.movers.values():
            if not m.fort and size(m.ship.vel) < 2.0:
                out.append((ds.qback(t, self.space.look(k.at, m.ship.at)), m.long * 0.7 + 4.0))
        return out

    @staticmethod
    def _heights(w, p, x, up, z, feet, long):
        """How high the ground is under each of those, against p, or None if it drops away."""
        import numpy as np
        reach, step = max(8.0, long * 0.45), 0.5
        t = np.arange(reach, -reach, -step)
        P = np.array([add(add(p, x, a), z, b) for a, b in feet])
        v = w.at((P[:, None] + np.asarray(up) * t[None, :, None]).reshape(-1, 3)).reshape(len(P), -1)
        if (v[:, 0] < 0).any():                          # (there's rock higher than that)
            return None
        i = (v < 0).argmax(1)
        n = np.arange(len(P))
        if (v[n, i] >= 0).any():
            return None
        a, b = v[n, i - 1], v[n, i]
        return t[i - 1] - step * a / (a - b)

    # ------------------------------------------------------------------ down
    def alight(self, k=None):
        """She lands on it by herself: whether she's begun to."""
        why, k = self.may_alight(k)
        if why:
            return False
        s, t = self.ship, self._stilled(k)
        at = ds.qback(t, self.space.look(k.at, s.at))
        spot = self.find_spot(k, at)
        if spot is None:
            return False
        ground, up, way = spot
        tall, long = _tall(s), s.spec["long"]
        down = add(ground, up, tall)
        hover = add(down, up, 8.0 + long * 0.5)
        if k.sea:
            hover = self.over_deck(k, hover, tall)
        ahead = ds.qback(t, s.ahead) if not k.sea else way
        flat = add(ahead, up, -dot(ahead, up))
        stand = ds.facing(unit(flat, unit(ds.cross(up, (0.3, 0.2, 1.0)))), up)
        vel = ds.qback(t, s.vel)
        far = size(sub(hover, at))
        long_ = min(26.0, max(3.0, far / 24.0))
        vel = mul(vel, min(1.0, 2.0 * far / long_ / max(1e-6, size(vel))))
        self.setting = Setting(k.key, at, vel, _turn_in(t, s.q), hover, down, stand,
                               (long_, size(sub(hover, down)) * 1.5 / 3.2))
        self.auto, s.stride, self.target = None, 0.0, None
        self.events.append(("settling", k.key))
        return True

    def _stilled(self, k):
        """The rock's turned no more: how it's turned (a quaternion)."""
        new = self.rock_kept(k) is None
        r = self._record(k)
        if new and self.u.shared is not None:
            self.u.shared.put("dug", list(k.key), r["turn"], [])
        return self.rock_turned(k)

    def _setting_step(self, dt, hands):
        """A while of it. hands: somebody has hold of the controls: then she's theirs."""
        w, s = self.setting, self.ship
        if not isinstance(w, Setting):                   # (into a hangar: hangaring.Stow)
            return self._stow_step(dt, hands)
        k = self._stones.get(w.key)
        if k is None or hands and w.t > 1.5 or self.suited or self.podded:
            self.setting = None
            self.events.append(("lifted", w.key))
            return
        t = self.rock_turned(k)
        was = ds.qback(t, self.space.look(k.at, s.at))
        w.t += dt
        one, two = w.times
        q = w.stand
        if w.t < one:
            a = _curve(w.at, w.vel, w.hover, ZERO, w.t / one, one)
            at, q = self._off_it(k, a, s.spec["long"] * 0.6), _between(w.q, w.stand, smooth(w.t / one * 1.15))
        else:
            at = add(w.hover, sub(w.down, w.hover), smooth((w.t - one) / two))
        s.at, s.q = self.space.move(k.at, ds.qturn(t, at)), ds.qunit(ds.qmul(t, q))
        s.vel = ds.qturn(t, mul(sub(at, was), 1.0 / dt)) if dt > 0 else ZERO
        s.spin, s.stride = ZERO, 0.0
        s.sense()
        if w.share >= 1.0:
            self._stand_on(k)

    def _off_it(self, k, p, r):
        """A place of a rock's, out of it far enough for her hull."""
        if k.sea:
            return self.over_deck(k, p, _tall(self.ship))
        w = self.work_on(k)
        deep = r - float(w.whole([p])[0])
        return add(p, up_at(k, w, p), deep) if deep > 0 else p

    def _stand_on(self, k):
        s = self.ship
        self.setting = None
        s.vel, s.spin, s.stride, s.push = ZERO, ZERO, 0.0, ZERO
        self.auto = None
        t = self._stilled(k)
        self.u.you.more["perch"] = {"craft": self.u.ship.id, "rock": list(k.key),
                                    "at": list(ds.qback(t, self.space.look(k.at, s.at))), "q": list(_turn_in(t, s.q))}
        self.events.append(("perched", k.key))

    def _perch_step(self, thrust):
        """She stands there: whether she still does."""
        k = self.perched
        if k is None:
            return False
        s, d, t = self.ship, self._perch(), self.rock_turned(k)
        at = self.space.move(k.at, ds.qturn(t, tuple(d["at"])))
        if size(self.rel(at)) > (200.0 if k.sea else 5.0):  # (she's been somewhere else since)
            del self.u.you.more["perch"]
            return False
        s.at, s.q = at, ds.qunit(ds.qmul(t, tuple(d["q"])))
        s.vel, s.spin, s.stride, s.push, s.held = ZERO, ZERO, 0.0, ZERO, "Standing on a deck" if k.sea else "Standing on a rock"
        s.sense()
        self._why = "" if thrust[1] <= 0.3 else self._why
        if thrust[1] <= 0.3 and (not self.auto or self.auto[0] in ("hold", "match")):
            return True
        if d.get("hall"):                                # (not through the roof)
            why = self.unhouse()
            if why and self._why != why:
                self.events.append(("kept", why))
            self._why = why
            return True
        self._lift(k)
        return False

    def _lift(self, k):
        del self.u.you.more["perch"]
        s = self.ship
        s.vel = mul(s.top, 3.0)
        s.at = self.space.move(s.at, mul(s.top, 0.3))
        self.events.append(("lifted", k.key))

    def _on_rock(self, k, dt):
        """Your ship by a big rock: its face is hard, and she can be set down on it by hand."""
        s, w = self.ship, self.work_on(k)
        far, p = self.off_face(k)
        t, g = self.rock_turned(k), pull_of(k)
        up = ds.qturn(t, up_at(k, w, p))
        if not s.assist and not s.stride and far < k.size * 0.5:
            s.vel = add(s.vel, up, -g * dt)
        low = _tall(s)
        r = s.spec["long"] * 0.3
        if far > max(low, r) + 1.0:
            return
        if self.suited or self.podded:
            if far < max(1.0, r):
                self._knock(self.space.move(s.at, mul(up, -10.0)), 0.0, mul(up, -1.0))
            return
        foot = add(p, ds.qback(t, s.top), -low)
        down = -dot(s.vel, up)
        if s.spec["lands"] and s.spec["size"] in "SM" and dot(s.top, up) > 0.8 and 0 <= down < SOFT and \
                size(s.vel) < SOFT * 1.3 and float(w.at([foot])[0]) < 0.15:
            self._stand_on(k)
        elif far < (min(low * 0.6, r * 0.7) if dot(s.top, up) > 0.8 and down < SOFT else r * 0.7):
            self._knock(self.space.move(s.at, mul(up, -10.0)), max(0.0, down), mul(up, -1.0))


__all__ = ["BIG", "FELT", "Perches", "Setting", "pull_of", "up_at"]
