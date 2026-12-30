"""Hands on people and creatures: what somebody makes of a touch, and of being held, on a planet (outland.Outland) and in
rooms (outland.Deck, storming.Melee). For a game whose player has hands: it says who's touched, held and let go of, and
where the hand would have them; the rules do the rest.

    L.touch(who)                   # a hand's on them: "turns", "likes", "stays", "flees", "angry", or "" (nothing)
    L.hold(who)                    # it closes: "carry" (small creatures come along), "limb", or "" (it can't)
    L.drag(who, place)             # each frame: where their feet would be, if it were up to the hand
    L.let(who, speed)              # it opens, that fast (m/s, a vector): what was carried is thrown

Whoever's held by a limb doesn't shoot, bite or walk off, comes along a slow step at a time, and gets loose before long:
the event is ("loose", id). Nobody's hurt by any of it, but for a player who picks up something with teeth.
"""
import math
from dataclasses import dataclass

from .deepspace import add, dot, mul, size, sub, unit

ZERO = (0.0, 0.0, 0.0)
SMALL = 1.0  # metres high: a creature no bigger can be picked up
HARD = 9.0  # m/s: as fast as one can be thrown
PULL = 1.1  # m/s: how fast somebody comes along
FIGHTS = ("raider", "warden", "ganger", "police", "wolf")
LASTS = {"warden": 1.5, "wolf": 1.2, "beast": 3.0, "folk": 5.0}  # seconds till they're loose
LOOSE = 2.5  # and any others who'd fight you


@dataclass
class Hold:
    """What a hand has of somebody."""
    how: str  # carry, limb, or, once it's let go of: flies, swims
    to: tuple  # where it would have their feet
    start: tuple  # where they stood
    t: float = 0.0
    vel: tuple = ZERO
    bite: float = 0.8


class Handled:
    """For Outland."""

    def _tame(self, m):
        return bool(m.pet or m.trust)

    def can_hold(self, m):
        """What a hand could do with it: "carry", "limb" or ""."""
        if m.kind == "mech" or m.friend or m.whose >= 0 or m.mode == "down" or m is self.mount or self.dead or \
                m.grip is not None and m.grip.how != "carry" and m.grip.how != "limb":
            return ""
        return "carry" if m.kind == "beast" and m.size <= SMALL else "limb"

    def touch(self, m):
        if m.kind == "mech" or m.friend or m.whose >= 0 or m.mode == "down" or m.grip is not None:
            return ""
        if m.kind == "beast":
            if self._tame(m) or self.tempted(m) and m.mode != "fight":
                if not m.pet:
                    m.mode, m.t = "idle", 3.0
                return "likes"
            if m.mode in ("fight", "flee"):
                return ""
            if m.species.bold > 0.55:
                m.mode, m.t = "fight", 12.0
                self.events.append(("growl", m.id))
                return "angry"
            if m.species.bold < 0.35:
                m.mode, m.t = "flee", self.rng.uniform(3, 5)
                return "flees"
            m.mode, m.t = "idle", 2.0
            return "stays"
        if m.mode in ("fight", "flee"):
            return ""
        if m.kind in ("raider", "warden"):
            self._roused(m)
            return "angry"
        return "turns"

    def _roused(self, m):
        for o in self.mobs.values():
            if o is m or m.site and o.site == m.site and o.kind == m.kind:
                if o.mode not in ("down", "fight"):
                    o.mode, o.t = "fight", 0.0
        self.events.append(("alarm", m.id))

    def hold(self, m):
        how = self.can_hold(m)
        if how and m.grip is None:
            m.grip = Hold(how, m.p, m.p)
            m.speed, m.goal = 0.0, ()
            if m.kind == "police":
                self.crime(0.6, m.p, True)
        return how

    def drag(self, m, to):
        if m.grip is not None and m.grip.how in ("carry", "limb"):
            m.grip.to = tuple(map(float, to))

    def let(self, m, vel=ZERO):
        h = m.grip
        if h is None or h.how not in ("carry", "limb"):
            return
        if h.how == "limb":
            m.grip = None
            if m.kind == "beast" and not self._tame(m) or m.kind in FIGHTS:
                self._minds(m)
            return
        n = size(vel)
        h.how, h.vel = "flies", mul(vel, min(1.0, HARD / n)) if n > 0 else ZERO
        if self.cave is not None and not self.cave.open(*self.in_cave(m.p), min(1.7, m.size), 0.2):
            m.p = self.p  # (your hand was in the rock)

    def _minds(self, m):
        """It's free, and hasn't liked it."""
        if m.kind == "beast":
            m.mode = "fight" if m.species.bold > 0.55 else "flee"
            m.t = 9.0 if m.mode == "fight" else 4.0
        elif m.kind == "folk":
            m.mode, m.t = "flee", 3.0
        elif m.kind == "raider" or m.kind == "warden" or m.kind == "wolf" or m.mode == "fight":
            m.mode, m.t = "fight", 0.0
        m.wait = max(m.wait, 0.8)

    def _bed(self, p):
        """(how far from the planet's middle one stands under p, whether that's in the sea)."""
        d = unit(p)
        if self.cave is None:
            h = self.high(d)
            return self.R + (max(h, 0.0) if self.sea else h), bool(self.sea) and h < -0.4
        self.look_from = self.in_cave(p)[1]
        h = self.high(d)
        self.look_from = None
        return self.R + h, False

    def _in_hand(self, m, dt):
        """For _mobs: one that's held, or on its way down."""
        h, tame = m.grip, m.kind == "beast" and self._tame(m)
        h.t += dt
        m.wait -= dt
        if m.mode == "down":
            m.grip = None
        elif h.how == "carry":
            m.p, m.lift, m.speed, m.clip = h.to, 0.0, 0.0, "idle" if tame else "run"
            m.way = self._flat(m.way, unit(m.p))
            h.bite -= dt
            if not tame and m.species.bold > 0.55 and h.bite <= 0:
                h.bite = 1.4
                self.events.append(("growl", m.id))
                self.hurt(4.0 + 3.0 * m.size, m.name)
        elif h.how == "limb":
            up = unit(m.p)
            v = sub(h.to, m.p)
            far = size(sub(v, mul(up, dot(v, up))))
            m.lift = max(0.0, m.lift - dt * 2.0)
            if far > 0.25:
                self._walk(m, h.to, PULL / max(1.0, m.size / 1.8), dt)
                m.clip = "walk"
            else:
                m.speed, m.clip = 0.0, "idle"
            if not tame and h.t > LASTS.get(m.kind, LOOSE) * (0.5 if m.look.get("make") else 1.0):
                m.grip = None
                self._minds(m)
                self.events.append(("loose", m.id))
        elif h.how == "flies":
            self._falls_free(m, h, dt)
        else:  # it paddles back to where you had it from
            d = unit(m.p)
            v = sub(h.start, m.p)
            v = sub(v, mul(d, dot(v, d)))
            q = add(m.p, unit(v, m.way), 1.8 * dt)
            m.way, m.clip, m.speed = self._flat(v if size(v) > 0.1 else m.way, d), "run", 1.8
            bed, wet = self._bed(q)
            m.p = mul(unit(q), bed)
            if not wet or h.t > 60 or size(v) < 1.0:
                m.grip = None
                self._freed(m)

    def _falls_free(self, m, h, dt):
        up = unit(m.p)
        h.vel = add(h.vel, up, -self.gravity * dt)
        q = add(m.p, h.vel, dt)
        if self.cave is not None and not self.cave.open(*self.in_cave(q), min(1.0, m.size), 0.2):
            h.vel = mul(up, min(0.0, dot(h.vel, up)))  # (off the wall, and down)
            q = add(m.p, h.vel, dt)
        bed, wet = self._bed(q)
        m.clip, m.speed = "run", 0.0
        if m.species.plan in ("flyer", "floater") and not m.pet:  # that's no way to fall
            m.lift, m.p, m.grip = max(0.3, size(q) - bed), mul(unit(q), bed), None
            self._freed(m)
        elif size(q) > bed:
            m.p = q
        else:
            m.p = mul(unit(q), bed)
            if wet:
                h.how, h.t = "swims", 0.0
            else:
                m.p, m.grip = self._outside(m.p, 0.4), None
                self._freed(m)

    def _freed(self, m):
        m.speed, m.clip = 0.0, "idle"
        if not self._tame(m):
            self._minds(m)
        elif not m.pet:
            m.mode, m.t = "idle", 3.0


class Greeted:
    """For Deck, and Melee: the same, but nobody's carried. Places are (x, y, z) in the rooms' axes."""

    def can_hold(self, f):
        return "limb" if getattr(f, "down", -1.0) < 0 else ""

    def touch(self, f):
        if not self.can_hold(f) or f.grip is not None:
            return ""
        if getattr(f, "side", "") == "theirs" and not f.given:
            f.holds, f.think = False, 0.0  # (they know you're there)
            return "angry"
        if not f.stays:
            f.heed = 2.0
        return "turns"

    def hold(self, f):
        how = self.can_hold(f)
        if how and f.grip is None:
            f.grip = Hold(how, (f.at[0], f.y, f.at[1]), f.at)
            f.speed, f.path = 0.0, []
        return how

    def drag(self, f, to):
        if f.grip is not None:
            f.grip.to = tuple(map(float, to))

    def let(self, f, vel=ZERO):
        if f.grip is not None:
            f.grip = None
            f.speed, f.t = 0.0, min(f.t, 1.5)
            if getattr(f, "side", "") == "theirs":
                f.cool = max(f.cool, 0.8)

    def _in_hand(self, f, dt, lasts=5.0):
        """For step: whether a hand has them, or their attention."""
        h = f.grip
        if h is None:
            if f.heed <= 0:
                return False
            f.heed -= dt
            f.speed, f.clip = 0.0, "idle"
            self._faces(f, dt)
            return True
        h.t += dt
        if not f.stays or hasattr(f, "side"):
            dx, dz = h.to[0] - f.at[0], h.to[2] - f.at[1]
            n = math.hypot(dx, dz)
            was, f.speed, f.clip = f.at, 0.0, "idle"
            if n > 0.25:
                k = min(n, PULL * dt) / n
                f.at = self.inn.move(f.at, (dx * k, dz * k), 0.25)
                f.speed = math.dist(was, f.at) / max(dt, 1e-6)
                f.clip = "walk" if f.speed > 0.3 else "idle"
                f.y = self.inn.floor(*f.at) or f.y
            self._faces(f, dt)
        if h.t > lasts:
            self.let(f)
            f.heed = 0.0
            if hasattr(self, "events"):
                self.events.append(("loose", f.id))
        return True

    def _faces(self, f, dt):
        want = math.atan2(self.at[0] - f.at[0], self.at[1] - f.at[1])
        f.yaw += math.remainder(want - f.yaw, 2 * math.pi) * min(1.0, dt * 7)
