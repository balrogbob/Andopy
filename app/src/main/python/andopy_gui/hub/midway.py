"""The fun hall's games of the hand, and the tickets they give. Every one is a real thing in its world of physics
(fun.py steps that): balls are rolled and thrown, darts stick where they strike, coins push coins.

    way = Midway(hall)                        # with the hall: puts them in it (nothing is drawn or loaded)
    way.make(world); way.paint()              # their moving parts; and those on the GPU
    way.step(dt, eye, ahead, tap, held, stick)       # each frame; way.near is the game you're at, way.busy: whether
                                              # it has the stick
    way.purse.tickets                         # what you've won, kept from one visit to the next

By hand in a headset: take a ball or a dart with the grip and throw it, take hold of a stick, a lever or the wheel, put
a finger on a button. Or with the controller, or at a desk: stand at a game and use A (E or Space): held down it takes
aim, let go it throws. The tickets are for fun: they can't be bought, and nothing here has to do with money.
"""
import json
import math
import os

import numpy as np

from andopy_gui import gamepad, physics
from andopy_gui.hub import midway_things as T
from procibattle.hifi.geo import place

UP = np.array((0.0, 1.0, 0.0))
SPENT = 2.6                                              # seconds a result's to be seen before the next go


class Purse:
    """The player's tickets, in a file of their own."""

    def __init__(self, path=None):
        self.path = path or os.path.join(os.path.dirname(gamepad._path()), "hub_tickets.json")
        self.tickets, self.best, self._at = 0, {}, 0.0
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.tickets = max(0, int(d["tickets"]))
            self.best = {str(k): int(v) for k, v in d.get("best", {}).items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass                                         # (there's none yet, or it's not ours)

    def add(self, n):
        self.tickets = max(0, self.tickets + int(n))
        self.save()

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".new", "w", encoding="utf-8") as f:
                json.dump({"tickets": self.tickets, "best": self.best}, f)
            os.replace(self.path + ".new", self.path)
        except OSError:
            pass


class Game:
    """One of them. Its own space: the middle of its front on the floor at 0, you at +z looking to -z."""
    NAME, HOW, HAND = "", "", ""                         # its sign; what to do with A; and by hand
    WIDE, DEEP = 0.6, 1.15                               # how far to its side you may stand, and before it
    SIGN, BOARD = None, (0.9, 0.2)                       # where its sign is (a matrix), how wide and high
    SLOT = (-0.25, 0.42, 0.012)                          # where the tickets come out

    def __init__(self, hall, x, y, z, yaw):
        self.M = place((x, y, z), yaw)
        self.back = np.linalg.inv(self.M)
        self.solid, self.hall, self.hard = hall.solid, hall, hall.hard
        self.time, self.said, self.shown, self.paid, self._paying = 0.0, self.NAME, None, -9.0, 0
        self.aim, self.over = None, None                 # how long A's been held; when this go ended
        self.build()
        self.solid = self.hall = self.hard = None

    # -- made with
    def box(self, size, look, at, bevel=0.0, m=None, seen=True):
        """A solid box."""
        m = self.M @ (np.eye(4) if m is None else m)
        if seen:
            self.solid.box(size, look, bevel, at, matrix=m)
        self.hard.append(physics.Box(size, m @ place(at)))

    def w(self, p):
        """A place of the game's own, in the world."""
        return (self.M @ (*p, 1.0))[:3]

    def way(self, v):
        return self.M[:3, :3] @ np.asarray(v, float)

    def own(self, p):
        return (self.back @ (*p, 1.0))[:3]

    # -- what each has
    def build(self):
        pass

    def make(self, world):
        pass

    def paint(self):
        pass

    def step(self, dt, me):
        pass

    def rows(self):
        return []

    def glows(self, glow, back, shade):
        pass

    # -- for all of them
    def at(self, eye, ahead):
        """Whether somebody's standing at it, looking at it."""
        x, y, z = self.own(eye)
        return abs(x) < self.WIDE and -0.25 < z < self.DEEP and 0.0 < y < 3.0 and \
            float((self.back[:3, :3] @ ahead)[2]) < -0.55

    def swing(self, me, dt, most=1.1):
        """A held: how strong it'll be goes up and down, 0 to 1. What it was, when it's let go; else None."""
        if me.game is self and me.held and self.over is None:
            self.aim = 0.0 if self.aim is None else self.aim + dt / most
        elif self.aim is not None:
            k, self.aim = self.strength, None
            return k if me.game is self else None
        return None

    @property
    def strength(self):
        k = (self.aim or 0.0) % 2.0
        return k if k < 1.0 else 2.0 - k

    def pay(self, n, me):
        """So many tickets, out of the slot."""
        self.over, n = self.time, int(n)
        if n > 0:
            self.paid, self._paying = self.time, n
            me.purse.add(n)
            me.sound("chips", 0.35)
            me.sound("level_up" if n >= 60 else "match_chime", 0.28)
        best = me.purse.best.get(self.NAME, 0)
        if n > best:
            me.purse.best[self.NAME] = n
            me.purse.save()
        self.said = f"{n} TICKETS" if n != 1 else "1 TICKET"

    def strip(self):
        """The tickets that hang out of it a while: how long they are."""
        t = self.time - self.paid
        if t > 9.0 or not self._paying:
            return 0.0
        return min(1.0, t / 0.9) * min(0.40, 0.05 + 0.012 * self._paying) * min(1.0, max(0.0, (9.0 - t) / 0.5))


class Me:
    """Who's playing: eyes, hands, and what's pressed."""

    def __init__(self, world, purse, sound):
        self.world, self.purse, self._play = world, purse, sound
        self.eye, self.ahead, self.tap, self.held, self.stick, self.game = np.zeros(3), np.array((0, 0, -1.)), \
            False, False, (0.0, 0.0), None
        self.rng = np.random.default_rng()
        self._were = {}

    def sound(self, name, volume=0.3, pitch=1.0):
        self._play(name, volume, pitch)

    @property
    def sides(self):
        return self.world.hands.sides if self.world.hands is not None else ()

    def holds(self, body):
        return any(s.held is body for s in self.sides)

    def let(self):
        """What's been let go of this frame."""
        return [s.let for s in self.sides if s.let is not None]

    def hand(self, at, r):
        """[(which hand, where in the world)] of those that take hold of what's there; till they open."""
        for i, s in enumerate(self.sides):
            h = s.hand
            if not h.here or s.held is not None:
                self._were.pop(i, None)
                continue
            p = (s._origin @ (*h.grip.p, 1.0))[:3]
            has = "grip" in h.held
            if not has:
                self._were.pop(i, None)
            elif self._were.get(i) is at or "grip" in h.pressed and not h.busy and np.linalg.norm(p - at.where()) < r:
                self._were[i] = at
                h.keeps, h.shape = True, "hold"
                yield i, p

    def pushes(self, m, r, deep=0.05):
        """Whether a finger's on a button: +y out of it at m, so big."""
        back = np.linalg.inv(m)
        for s in self.sides:
            if s.hand.here:
                x, y, z = (back @ (s._origin @ (*s.hand.tip, 1.0)))[:3]
                if math.hypot(x, z) < r + 0.012 and -deep < y < 0.012:
                    return True
        return False


class Balls:
    """Those of a game, that go back when they're lost."""

    def __init__(self, game, world, shape, homes, mass, **like):
        self.game, self.homes = game, [np.array(h, float) for h in homes]
        self.all = [world.free(shape, game.w(h), mass, **like) for h in homes]
        self.away = [0.0] * len(homes)

    def __iter__(self):
        return iter(self.all)

    def home(self, i):
        self.all[i].put(self.game.w(self.homes[i]))
        self.away[i] = 0.0

    def lost(self, dt, me, inside, most=2.5):
        """The numbers of those that have been out of it for so long, in nobody's hand."""
        out = []
        for i, b in enumerate(self.all):
            p = self.game.own(b.p)
            self.away[i] = 0.0 if inside(p) or me.holds(b) else self.away[i] + dt
            if self.away[i] > most or p[1] < -1.0:
                out.append(i)
        return out


# ---------------------------------------------------------------------------------------------- balls up a lane
class Roller(Game):
    """Balls rolled up a lane, over a hump and into rings: the smaller, the more."""
    NAME, HOW = "MOON ROLLER", "Hold {a} to swing, let go to roll it. Look where it's to go"
    HAND = "Take a ball with the grip, and roll it up the lane"
    HIGH, LONG, N, R = 0.60, 1.50, 6, 0.040
    LIKE = dict(friction=0.03, bounce=0.04, slow=0.02, turn_slow=0.25)
    SLOPE, FOOT = 40.0, -1.95
    RINGS = ((0.0, 0.36, 0.270, 20), (0.0, 0.28, 0.125, 30), (0.0, 0.745, 0.085, 40), (0.0, 0.95, 0.072, 50),
             (-0.235, 0.94, 0.062, 100), (0.235, 0.94, 0.062, 100))  # x, how far up the board, radius, what it's worth
    SIGN = place((0, 2.22, -2.105))
    SLOT = (-0.12, 0.36, 0.012)

    def build(self):
        s, H, w = self.solid, self.HIGH, 0.62
        wood, body = ("composite", (0.52, 0.30, 0.13)), ("paint", (0.10, 0.09, 0.30))
        self.box((w + 0.10, H, self.LONG), body, (0, H / 2 - 0.02, -self.LONG / 2), 0.012)
        self.box((w, 0.02, self.LONG), wood, (0, H - 0.01, -self.LONG / 2))
        s.boxes([(x, H + 0.0008, -self.LONG / 2) for x in (-0.2, -0.1, 0.0, 0.1, 0.2)],
                [(0.003, 0.001, self.LONG)] * 5, ("composite", (0.30, 0.16, 0.06)), matrix=self.M)
        # the hump: it curves up
        n, z, y = 5, -self.LONG, H
        self.hump = [(y + self.R, z + 0.36), (y + self.R, z + 0.02)]    # the way a ball's middle goes over it: (y, z)
        for i in range(n):
            a = math.radians(9.0 * (i + 0.6))
            d = 0.055
            m = place((0, y + math.sin(a) * d / 2, z - math.cos(a) * d / 2), pitch=math.degrees(a))
            self.box((w, 0.05, d + 0.012), None, (0, -0.025, 0), 0.0, m, seen=False)
            y, z = y + math.sin(a) * d, z - math.cos(a) * d
            a += math.radians(4.5)
            self.hump.append((y + math.cos(a) * self.R, z + math.sin(a) * self.R))
        self.lip = y, z
        top = [(H, -self.LONG)]
        for i in range(n * 3):
            a = math.radians(3.0 * i + 3.9)
            top.append((top[-1][0] + math.sin(a) * 0.055 / 3, top[-1][1] - math.cos(a) * 0.055 / 3))
        s.grid([[self.w((x, y_, z_)) for x in (-w / 2, w / 2)] for y_, z_ in top], wood)
        self.box((w, y - 0.03, 0.03), body, (0, (y - 0.03) / 2, z - 0.005))
        # the board with its rings
        e = math.radians(self.SLOPE)
        self.B = place((0, H - 0.04, self.FOOT), pitch=self.SLOPE)            # +y out of it, -z up it
        self.B_ = np.linalg.inv(self.B)
        self.box((w, 0.03, 1.10), ("paint", (0.05, 0.12, 0.34)), (0, -0.015, -0.55), 0.0, self.B)
        for k, (x, u, r, score) in enumerate(self.RINGS):
            n = 18
            m = self.B @ place((x, 0, -u))
            look = ("rubber", T.NEON[k % 5])
            a = np.linspace(0, 2 * math.pi, n, endpoint=False)
            for q in a:
                h = 0.055 if k < 2 else 0.028
                self.box((0.012, h, 2 * r * math.tan(math.pi / n) + 0.004), None, (r, h / 2, 0), 0.0,
                         m @ place((0, 0, 0), math.degrees(q)), seen=False)
            s.tube([(self.M @ m @ (r * math.cos(q), 0.030, r * math.sin(q), 1.0))[:3]
                    for q in np.linspace(0, 2 * math.pi, 37)], 0.0115, look, 8)
            s.lathe([(r + 0.006, 0.0), (r + 0.006, 0.030), (r - 0.006, 0.030), (r - 0.006, 0.0)], look, 36, self.M @ m)
            s.disc(min(0.052, r * 0.8), ("rubber", (0.008, 0.008, 0.012)),
                   (self.M @ m @ (0, 0.002, max(0.0, r - 0.06), 1.0))[:3], (self.M @ self.B)[:3, 1], 24)
            at = [(0, -0.20), (0, -0.06), (0.135, 0), (0.12, 0), (0, r + 0.035), (0, r + 0.035)][k]
            self.hall.labels.append((str(score), self.M @ m @ place(
                (at[0], 0.006, at[1]), 0, -90), 0.15, 0.058, T.NEON[k % 5]))
        top = math.sin(e) * 1.1 + H
        self.box((w, 0.02, 0.45), body, (0, H - 0.10, self.FOOT + 0.16))      # where what falls short lies
        for x in (-1, 1):                                # its sides: low by the lane, high by the rings
            self.box((0.04, 0.10, self.LONG), body, (x * (w / 2 + 0.02), H + 0.03, -self.LONG / 2), 0.01)
            self.box((0.04, 1.86, 1.34), body, (x * (w / 2 + 0.02), 0.93, -2.12), 0.01)
            self.box((0.02, 1.0, 1.0), None, (x * (w / 2 + 0.01), H + 0.58, -1.0), seen=False)
            s.tube([self.w((x * (w / 2 + 0.02), H + 0.088, -0.02)), self.w((x * (w / 2 + 0.02), H + 0.088, -1.45)),
                    self.w((x * (w / 2 + 0.02), 1.87, -1.45)), self.w((x * (w / 2 + 0.02), 1.87, -2.7))], 0.010,
                   ("lit", T.NEON[1], 2.0), 6)
        self.box((w + 0.08, 1.9, 0.04), body, (0, 0.95, -2.79))
        self.box((w + 0.08, 0.04, 0.70), body, (0, 2.08, -2.45), 0.01)
        self.box((0.92, 0.24, 0.04), body, (0, 2.22, -2.13), 0.01)
        self.box((w, 0.03, 1.5), None, (0, top + 0.85, -2.0), seen=False)
        self.box((0.04, 0.22, 0.66), body, (-(w / 2 + 0.02), 1.97, -2.46), 0.0)
        self.box((0.04, 0.22, 0.66), body, (w / 2 + 0.02, 1.97, -2.46), 0.0)
        # the trough the balls come back to
        x = w / 2 + 0.115
        self.box((0.13, 0.03, 0.66), body, (x, H - 0.08, -0.36), 0.0)
        self.box((0.02, 0.10, 0.66), body, (x + 0.065, H - 0.04, -0.36), 0.004)
        for z in (-0.03, -0.69):
            self.box((0.13, 0.10, 0.02), body, (x, H - 0.04, z), 0.004)
        self.trough = [(x, H - 0.02, -0.10 - 0.105 * i) for i in range(self.N)]

    def make(self, world):
        self.balls = Balls(self, world, physics.Ball(self.R), self.trough, 0.35, **self.LIKE)
        self.gone, self.score, self.settled, self.over_ = set(), 0, {}, {}

    def paint(self):
        self.look = T.ball(self.R, ("composite", (0.42, 0.20, 0.08)))

    def step(self, dt, me):
        if self.over is not None:
            if self.time - self.over > SPENT:
                self.over, self.gone, self.score, self.said = None, set(), 0, self.NAME
                for i in range(self.N):
                    if not me.holds(self.balls.all[i]):
                        self.balls.all[i].like(**self.LIKE)
                        self.balls.home(i)
            return
        k = self.swing(me, dt)
        if k is not None:
            i = next((i for i, b in enumerate(self.balls) if i not in self.gone and not me.holds(b) and
                      self.own(b.p)[0] > 0.33), None)
            if i is not None:
                d = self.back[:3, :3] @ me.ahead
                a = max(-0.16, min(0.16, math.atan2(d[0], -d[2])))
                x, v = max(-0.2, min(0.2, self.own(me.eye)[0] * 0.5)), 2.6 + 3.1 * k
                self.balls.all[i].put(self.w((x, self.HIGH + self.R + 0.002, -0.08)),
                                      self.way((math.sin(a) * v, 0, -math.cos(a) * v)),
                                      self.way((-v / self.R, 0, 0)))
                me.sound("ball_kick", 0.12, 0.7)
        for i, b in enumerate(self.balls):
            if i in self.gone or me.holds(b):
                continue
            p = self.own(b.p)
            if self._hump(i, b, p, dt):
                continue
            if p[2] > self.FOOT + 0.32 or abs(p[0]) > 0.33:
                self.settled.pop(i, None)
                continue
            q = (self.B_ @ (*p, 1.0))[:3]
            t = self.settled[i] = self.settled.get(i, 0.0) + dt
            if q[1] < self.R + 0.05 and any(
                    math.hypot(q[0] - x, q[2] + u) < r + 0.012 for x, u, r, n in self.RINGS[2:]):
                b.go(b.speed * 0.25)                     # (they're deep: what drops in one stays)
            if (float(np.linalg.norm(b.speed)) < 0.35 and t > 0.25) or t > 2.5:
                got = [n for x, u, r, n in self.RINGS if math.hypot(q[0] - x, q[2] + u) < r]
                self._in(i, max(got) if got else 10 if q[2] < 0.03 else 0, me)
        for i in self.balls.lost(dt, me, lambda p: abs(p[0]) < 0.5 and -2.9 < p[2] < 0.05 and p[1] > 0.3):
            if i in self.gone:
                self.balls.away[i] = 0.0
            else:                                        # (dropped on the floor: it's had back)
                self.balls.home(i)

    def _hump(self, i, b, p, dt):
        """Over the hump a ball's taken along by the curve itself: rolling over its joints would cost it its speed."""
        y0, z0 = self.hump[0]
        v = self.back[:3, :3] @ b.speed
        if i not in self.over_:
            if not (z0 > p[2] > z0 - 0.40 and p[1] < y0 + 0.04 and v[2] < -0.8 and abs(p[0]) < 0.30):
                return False
            self.over_[i] = [max(0.0, z0 - p[2]), -v[2], p[0], v[0]]
        q = self.over_[i]
        c = np.array(self.hump)
        d = np.diff(c, axis=0)
        long = np.concatenate([[0.0], np.cumsum(np.hypot(*d.T))])
        k = min(len(d) - 1, max(0, int(np.searchsorted(long, q[0])) - 1))
        w = d[k] / np.hypot(*d[k])                       # (up, along)
        q[1] -= 9.81 * w[0] * dt
        q[0] += q[1] * dt
        q[2] = max(-0.265, min(0.265, q[2] + q[3] * dt))
        s = max(0.0, min(long[-1], q[0]))
        at = q[2], np.interp(s, long, c[:, 0]), np.interp(s, long, c[:, 1])
        b.put(self.w(at), self.way((q[3], w[0] * q[1], w[1] * q[1])), self.way((-q[1] / self.R, 0, 0)))
        if not 0.0 <= q[0] < long[-1]:                   # off the end of it; or back down
            del self.over_[i]
        return True

    def _in(self, i, n, me):
        """Ball i is in: down the hole it goes."""
        self.gone.add(i)
        self.settled.pop(i, None)
        self.balls.all[i].put(self.w((0, -0.5, -2.2 - 0.09 * i)))
        self.balls.all[i].like(weight=0.0, hits=0)
        self.balls.all[i].rest()
        self.score += n
        self.said = f"{n}   {self.score}"
        me.sound("match_chime" if n >= 40 else "piece_tap", 0.25, 0.8 + n / 100)
        if len(self.gone) == self.N:
            self.pay(max(1, self.score // 5), me)

    def rows(self):
        return [(self.look, b.matrix) for i, b in enumerate(self.balls) if i not in self.gone]


# ---------------------------------------------------------------------------------------------- hoops
class Hoops(Game):
    """Half a minute of throwing balls through a ring; they roll back to you."""
    NAME, HOW = "RIM RUSH", "Hold {a} to swing, let go to throw"
    HAND = "Take a ball with the grip, and throw it through the ring"
    R, RING, TIME = 0.095, 0.165, 40.0
    HOOP = np.array((0.0, 2.16, -1.72))
    SIGN = place((0, 3.02, -1.98))

    def build(self):
        s, w = self.solid, 1.10
        red, dark = ("paint", (0.55, 0.05, 0.05)), ("composite", (0.05, 0.05, 0.07))
        slope = math.degrees(math.atan2(0.30, 2.2))
        m = place((0, 0.70, 0.0), pitch=slope)
        self.box((w, 0.05, 2.26), ("cloth", (0.04, 0.22, 0.12)), (0, -0.025, -1.13), 0.0, m)
        self.box((w + 0.1, 0.62, 0.06), red, (0, 0.33, 0.0), 0.01)
        self.box((w + 0.1, 0.10, 0.05), red, (0, 0.76, 0.03), 0.012)
        self.box((w + 0.1, 3.12, 0.05), dark, (0, 1.56, -2.22), 0.0)
        for x in (-1, 1):
            self.box((0.05, 0.95, 2.2), red, (x * (w / 2 + 0.025), 0.475, -1.1), 0.01)
            self.box((0.02, 2.4, 2.2), None, (x * (w / 2 + 0.02), 2.1, -1.1), seen=False)
            for z in (-0.02, -2.18):
                s.tube([self.w((x * (w / 2 + 0.025), 0.9, z)), self.w((x * (w / 2 + 0.025), 3.12, z))], 0.022,
                       ("metal", (0.5, 0.5, 0.54)), 10)
            T.net(s, self.M, (x * (w / 2 + 0.025), 2.02, -1.1), (0, 2.16, 2.16), 0.17)
            s.tube([self.w((x * (w / 2 + 0.025), 3.12, 0)), self.w((x * (w / 2 + 0.025), 3.12, -2.2))], 0.022,
                   ("lit", T.NEON[2], 1.8), 8)
        T.net(s, self.M, (0, 3.12, -1.1), (w, 0, 2.16), 0.17)
        x, y, z = self.HOOP
        self.box((0.86, 0.58, 0.03), ("paint", (0.86, 0.86, 0.84)), (0, y + 0.20, z - self.RING - 0.085), 0.006)
        s.boxes([(0, y + 0.32, z - self.RING - 0.068), (0, y + 0.06, z - self.RING - 0.068),
                 (-0.145, y + 0.19, z - self.RING - 0.068), (0.145, y + 0.19, z - self.RING - 0.068)],
                [(0.30, 0.018, 0.002), (0.30, 0.018, 0.002), (0.018, 0.26, 0.002), (0.018, 0.26, 0.002)],
                red,
                matrix=self.M)
        n = 14
        a = np.linspace(0, 2 * math.pi, n + 1)
        ring = [self.w((math.cos(q) * self.RING, y, z + math.sin(q) * self.RING)) for q in a]
        s.tube([
            self.w((math.cos(q) * self.RING, y, z + math.sin(q) * self.RING)) for q in np.linspace(0, 2 * math.pi, 41)
        ], 0.010, ("paint", (0.95, 0.30, 0.03)), 8)
        self.hard += [physics.Rod(p, q, 0.010) for p, q in zip(ring, ring[1:])]
        self.box((0.10, 0.03, 0.09), ("metal", (0.5, 0.5, 0.54)), (0, y - 0.01, z - self.RING - 0.045), 0.004)
        for q in a[:-1]:                                 # its net: strings only
            p = [(math.cos(q + t * 0.5) * self.RING * (1 - 0.42 * t), y - 0.36 * t,
                  z + math.sin(q + t * 0.5) * self.RING * (1 - 0.42 * t)) for t in np.linspace(0, 1, 5)]
            o = [(math.cos(q - t * 0.5) * self.RING * (1 - 0.42 * t), y - 0.36 * t,
                  z + math.sin(q - t * 0.5) * self.RING * (1 - 0.42 * t)) for t in np.linspace(0, 1, 5)]
            for line in (p, o):
                s.tube([self.w(e) for e in line], 0.0025, ("cloth", (0.9, 0.9, 0.9)), 4)

    def make(self, world):
        self.balls = Balls(self, world, physics.Ball(self.R), [(x, 0.90, -0.25) for x in (-0.3, 0.0, 0.3)], 0.35,
                           friction=0.5, bounce=0.62, slow=0.05, turn_slow=0.3)
        self.left, self.score, self.was = None, 0, {}

    def paint(self):
        self.look = T.basketball(self.R)

    def step(self, dt, me):
        if self.over is not None:
            if self.time - self.over > SPENT:
                self.over, self.left, self.score, self.said = None, None, 0, self.NAME
            return
        k = self.swing(me, dt)
        if k is not None:
            i = min((i for i, b in enumerate(self.balls) if not me.holds(b)),
                    key=lambda i: abs(self.own(self.balls.all[i].p)[2]), default=None)
            if i is not None:
                d, e = self.back[:3, :3] @ me.ahead, self.own(me.eye)
                p = np.array((max(-0.4, min(0.4, e[0])), 1.62, 0.05))
                a, v = math.atan2(d[0], -d[2]) + 0.0, 4.35 + 1.9 * k
                a, up = max(-0.5, min(0.5, a)), math.radians(54)
                self.balls.all[i].put(self.w(p), self.way((math.sin(a) * math.cos(up) * v, math.sin(up) * v,
                                                           -math.cos(a) * math.cos(up) * v)), self.way((9, 0, 0)))
                self._begin()
        if any(b in self.balls.all for b in me.let()):
            self._begin()
        for i, b in enumerate(self.balls):
            p = self.own(b.p)
            was = self.was.get(i, p)
            off = math.hypot(p[0] - self.HOOP[0], p[2] - self.HOOP[2])
            if was[1] > self.HOOP[1] >= p[1] and off < self.RING - 0.02 and \
                    not me.holds(b):
                n = 3 if self.left is not None and self.left < 10 else 2
                self._begin()
                self.score += n
                me.sound("net_swish", 0.35)
                me.sound("match_chime", 0.12, 1.0 + 0.02 * self.score)
                b.go(b.speed * (0.35, 0.8, 0.35))
            self.was[i] = p
        for i in self.balls.lost(dt, me, lambda p: abs(p[0]) < 0.62 and -2.3 < p[2] < 0.12 and p[1] > 0.4, 1.5):
            self.balls.home(i)
        if self.left is not None:
            self.left -= dt
            self.said = f"{max(0, math.ceil(self.left))}s   {self.score}"
            if self.left <= 0:
                me.sound("whistle", 0.25)
                self.pay(max(1, self.score * 3 // 2), me)

    def _begin(self):
        if self.left is None:
            self.left = self.TIME

    def rows(self):
        return [(self.look, b.matrix) for b in self.balls]


# ---------------------------------------------------------------------------------------------- darts
class Darts(Game):
    """Five darts at a round board; the lit part of it counts three times, and moves on after each."""
    NAME, HOW = "NIGHT DARTS", "Hold {a} to steady your aim, let go to throw"
    HAND = "Take a dart with the grip, and throw it"
    WIDE = 0.65
    N, FAR, HIGH, R, PARTS = 5, -2.28, 1.60, 0.40, 12
    RINGS = ((0.032, 100), (0.095, 50), (0.19, 25), (0.29, 10), (0.40, 5))
    SIGN = place((0, 2.30, -2.30))

    def build(self):
        s = self.solid
        dark = ("composite", (0.05, 0.05, 0.07))
        self.box((1.24, 2.4, 0.04), ("cloth", (0.10, 0.04, 0.16)), (0, 1.25, self.FAR - 0.05), 0.0)
        m = self.M @ place((0, self.HIGH, self.FAR), pitch=90)
        s.lathe([(0.0, 0.0), (0.44, 0.0), (0.45, -0.005), (0.45, -0.03), (0.0, -0.03)], dark, 48, m)
        for k, (r, _) in enumerate(self.RINGS):
            r0 = self.RINGS[k - 1][0] if k else 0.0
            for i in range(self.PARTS if k > 1 else 1):
                n = max(1, 48 // (self.PARTS if k > 1 else 1))
                a = np.linspace(0, 1, n + 1) * 2 * math.pi / (self.PARTS if k > 1 else 1) + i * 2 * math.pi / self.PARTS
                c = [(0.75, 0.06, 0.08), (0.03, 0.34, 0.42)][k] if k < 2 else \
                    ((0.62, 0.55, 0.40), (0.06, 0.05, 0.14))[(i + k) % 2]
                q = [[(math.cos(u) * r0, 0.0015, math.sin(u) * r0), (math.cos(v) * r0, 0.0015, math.sin(v) * r0),
                      (math.cos(v) * r, 0.0015, math.sin(v) * r), (math.cos(u) * r, 0.0015, math.sin(u) * r)]
                     for u, v in zip(a, a[1:])]
                s.quads([[(m @ (*p, 1.0))[:3] for p in e] for e in q], ("composite", c))
        for r, _ in self.RINGS:
            s.tube([(m @ (r * math.cos(q), 0.002, r * math.sin(q), 1.0))[:3] for q in np.linspace(0, 2 * math.pi, 49)],
                   0.0022, ("metal", (0.7, 0.7, 0.72)), 5)
        s.tube([(m @ (0.46 * math.cos(q), 0.0, 0.46 * math.sin(q), 1.0))[:3] for q in np.linspace(0, 2 * math.pi, 49)],
               0.012, ("lit", T.NEON[0], 1.8), 6)
        self.box((0.46, 0.03, 0.24), ("composite", (0.32, 0.17, 0.07)), (0.40, 0.95, 0.0), 0.008)      # their table
        self.box((0.06, 0.94, 0.06), dark, (0.40, 0.47, 0.0), 0.01)
        self.box((0.34, 0.03, 0.24), dark, (0.40, 0.015, 0.0), 0.01)
        s.box((1.2, 0.004, 0.05), ("lit", T.NEON[2], 1.4), 0, (0, 0.006, 0.02), matrix=self.M)
        self.homes = [(0.24 + 0.08 * i, 0.978, 0.0) for i in range(self.N)]
    SLOT = (0.40, 0.75, 0.032)

    def make(self, world):
        self.darts = Balls(self, world, physics.Rod((0, 0, -0.065), (0, 0, 0.065), 0.009), self.homes, 0.05,
                           friction=0.8, bounce=0.05, slow=0.05, turn_slow=1.0)
        for i in range(self.N):
            self.darts.all[i].put(self.M @ place(self.homes[i]))
        self.state, self.score, self.lit = ["table"] * self.N, 0, 3
        self.since = [0.0] * self.N

    def paint(self):
        self.look = [T.dart(T.NEON[i % 5]) for i in range(self.N)]
        self.beam = T.wedge(self.RINGS[1][0], self.R, self.PARTS)

    def _fly(self, i, v):
        b = self.darts.all[i]
        b.like(weight=0.30, friction=0.8, slow=0.0, turn_slow=0.0)
        b.go(v)
        self.state[i], self.since[i] = "flies", 0.0

    def step(self, dt, me):
        if self.over is not None:
            if self.time - self.over > SPENT:
                self.over, self.score, self.said = None, 0, self.NAME
                for i in range(self.N):
                    self._back(i)
            return
        was = self.aim
        if self.swing(me, dt, 1.0) is not None:
            i = next((i for i in range(self.N) if self.state[i] == "table" and not me.holds(self.darts.all[i])), None)
            if i is not None:                            # (the longer it's held, the steadier: up to a second)
                loose = 0.12 * (1.0 - min(1.0, was)) + 0.045
                p = np.array(self.own(me.eye)) + (0.10, -0.06, -0.25)
                d = self.back[:3, :3] @ me.ahead
                at = np.array(self.own(me.eye)) + d * ((self.FAR - self.own(me.eye)[2]) / min(-0.2, d[2]))
                d = at + (*(me.rng.normal(0, loose, 2)), 0) - p
                t = np.linalg.norm(d) / 9.0
                v = d / t + (0, 9.81 * 0.30 * t / 2, 0)
                self.darts.all[i].put(self.M @ T.along(v, p))
                self._fly(i, self.way(v))
                me.sound("sword_swing", 0.12, 1.5)
        let = me.let()
        for i, b in enumerate(self.darts):
            if b in let and self.state[i] in ("table", "floor"):
                v = self.back[:3, :3] @ b.speed
                if v[2] < -1.6:
                    self._fly(i, self.way(v * 1.35))
                    continue
            if self.state[i] != "flies":
                continue
            self.since[i] += dt
            v = b.speed
            p, u = self.own(b.p), self.back[:3, :3] @ v
            if p[2] < self.FAR + 0.09 + max(0.0, -u[2]) * dt and u[2] < -1.0:
                t = (self.FAR + 0.055 - p[2]) / u[2]
                p = p + u * t
                self._stick(i, p, u, me)
            elif self.since[i] > 1.2 or np.linalg.norm(v) < 0.8:
                self._missed(i, me)
            else:
                b.put(self.M @ T.along(u, p), v)
        for i in self.darts.lost(dt, me, lambda p: p[1] > 0.6 and abs(p[0]) < 0.75, 2.5):
            if self.state[i] == "table":
                self._back(i)

    def _stick(self, i, p, u, me):
        x, y = p[0], p[1] - self.HIGH
        r = math.hypot(x, y)
        if r > self.R + 0.05:
            return self._missed(i, me)
        b = self.darts.all[i]
        b.put(self.M @ T.along(u, p))
        b.like(weight=0.0, hits=0)
        b.carry = False
        n = next((n for q, n in self.RINGS if r < q), 0)
        part = int((math.atan2(-y, x) % (2 * math.pi)) / (2 * math.pi / self.PARTS))
        if part == self.lit and n and r > self.RINGS[1][0]:
            n *= 3
        self.state[i] = "stuck"
        me.sound("arrow_hit", 0.35)
        if n >= 50:
            me.sound("match_chime", 0.25, 1.2)
        self._count(n, me)

    def _missed(self, i, me):
        self.state[i] = "missed"
        self.darts.all[i].like(friction=0.8, bounce=0.05)
        self._count(0, me)

    def _count(self, n, me):
        self.score += n
        self.lit = int(me.rng.integers(self.PARTS))
        self.said = f"{n}   {self.score}"
        if all(q in ("stuck", "missed") for q in self.state):
            self.pay(max(1, self.score // 4), me)

    def _back(self, i):
        b = self.darts.all[i]
        b.like(friction=0.8, bounce=0.05, slow=0.05, turn_slow=1.0)
        b.carry = True
        b.put(self.M @ place(self.homes[i]))
        self.state[i], self.darts.away[i] = "table", 0.0

    def rows(self):
        a = 360.0 / self.PARTS * self.lit
        return [(t, b.matrix) for t, b in zip(self.look, self.darts)] + \
            [(self.beam, self.M @ place((0, self.HIGH, self.FAR + 0.004), pitch=90) @ place((0, 0, 0), -a))]


# ---------------------------------------------------------------------------------------------- the claw
class Claw(Game):
    """A claw over a heap of toys. How well it holds depends on how well it's put over one, and a little on luck."""
    NAME, HOW = "DEEP SEA CLAW", "{a} to begin; steer with the stick, {a} to let it down"
    HAND = "Take hold of the stick and steer; press the button to let it down"
    WIDE, SEEN = 0.55, (0.98, 1.0)
    FLOOR, TOP, Z0, Z1, N = 0.74, 1.88, -1.06, -0.06, 18
    HOLE = (-0.36, -0.19)                                # the way out for toys: its middle; it's as wide as
    GAP = 0.13                                           # this, each way
    STICK, BUTTON = (-0.16, 0.965, 0.13), (0.17, 0.958, 0.13)
    SIGN = place((0, 2.09, 0.032))
    SLOT = (0.30, 0.50, 0.012)

    def build(self):
        s, (w, _) = self.solid, self.SEEN
        hue = self.hue = T.NEON[int(abs(self.M[2, 3]) * 10) % 5]
        body, dark = ("paint", tuple(0.35 * c + 0.02 for c in hue)), ("composite", (0.05, 0.05, 0.07))
        zm, deep = (self.Z0 + self.Z1) / 2, self.Z1 - self.Z0
        x0, z0, g = *self.HOLE, self.GAP
        # its foot, with the hole in it
        self.box((w, 0.06, deep), None, (0, self.FLOOR - 0.03, zm), seen=False)
        for a, b, c, d in ((x0 + g, w / 2, self.Z0, self.Z1), (-w / 2, x0 + g, self.Z0, z0 - g)):
            s.box((b - a, 0.03, d - c), ("cloth", (0.02, 0.10, 0.20)),
                  0, ((a + b) / 2, self.FLOOR - 0.015, (c + d) / 2),
                  matrix=self.M)
        self.box((w + 0.08, self.FLOOR - 0.30, deep + 0.06),
                 body, (0, (self.FLOOR - 0.30) / 2 + 0.24, zm - 0.03),
                 0.012,
                 seen=False)
        for a, b in ((-w / 2 - 0.04, x0 - 0.13), (x0 + 0.13, w / 2 + 0.04)):
            s.box((b - a, self.FLOOR, 0.04), body, 0.006, ((a + b) / 2, self.FLOOR / 2, self.Z1 + 0.04), matrix=self.M)
        s.box((0.26, self.FLOOR - 0.46, 0.04),
              body,
              0, (x0, 0.46 + (self.FLOOR - 0.46) / 2, self.Z1 + 0.04),
              matrix=self.M)
        s.box((0.26, 0.20, 0.04), body, 0, (x0, 0.10, self.Z1 + 0.04), matrix=self.M)
        s.box((0.26, 0.26, 0.02), ("rubber", (0.01, 0.01, 0.012)), 0, (x0, 0.33, self.Z1 - 0.12), matrix=self.M)
        for x in (-1, 1):
            s.box((0.04, self.FLOOR, deep + 0.06),
                  body,
                  0.006, (x * (w / 2 + 0.02), self.FLOOR / 2, zm - 0.01),
                  matrix=self.M)
            self.box((0.03, 1.5, deep), None, (x * (w / 2 + 0.015), self.FLOOR + 0.75, zm), seen=False)
            for z in (self.Z0, self.Z1 + 0.03):
                s.box((0.045, self.TOP - self.FLOOR + 0.1, 0.045), ("metal", (0.6, 0.6, 0.64)), 0.008,
                      (x * (w / 2 + 0.018), (self.TOP + self.FLOOR) / 2, z), matrix=self.M)
            s.tube([self.w((x * (w / 2 + 0.044), self.FLOOR + 0.02, self.Z1 + 0.055)),
                    self.w((x * (w / 2 + 0.044), self.TOP + 0.02, self.Z1 + 0.055))], 0.009, ("lit", hue, 2.2), 6)
        self.box((w + 0.08, 2.24, 0.04), body, (0, 1.12, self.Z0 - 0.03), 0.0)
        T.reef(s, self.M @ place((0, self.FLOOR, self.Z0 - 0.008)), w, self.TOP - self.FLOOR)
        self.box((w, 1.6, 0.03), None, (0, self.FLOOR + 0.80, self.Z1 + 0.02), seen=False)
        self.box((w + 0.08, 0.36, deep + 0.10), body, (0, self.TOP + 0.21, zm + 0.01), 0.014)
        s.box((w - 0.1, 0.012, 0.06), ("lit", (0.9, 0.95, 1.0), 2.4),
              0, (0, self.TOP + 0.022, self.Z1 - 0.06),
              matrix=self.M)
        for a, b in (((x0 + g, self.Z1), (x0 + g, z0 - g)), ((x0 + g, z0 - g), (-w / 2,
                                                                                z0 - g))):  # low walls round the hole
            at, size = ((a[0] + b[0]) / 2, self.FLOOR + 0.07, (a[1] + b[1]) / 2), (abs(a[0] - b[0]) + 0.012, 0.14,
                                                                                   abs(a[1] - b[1]) + 0.012)
            self.box(size, ("lit", hue, 0.5), at)
        # the ledge with the stick and the button on it, and the bin
        self.box((w + 0.08, 0.05, 0.24), dark, (0, 0.93, 0.12), 0.012)
        self.box((w + 0.08, 0.20, 0.03), body, (0, 0.83, 0.015), 0.006)
        for x, z, sx, sz in ((x0, 0.17, 0.30, 0.02), (x0 - 0.14, 0.09, 0.02, 0.18), (x0 + 0.14, 0.09, 0.02, 0.18)):
            self.box((sx, 0.12, sz), body, (x, 0.29, z), 0.004)
        self.box((0.30, 0.02, 0.18), dark, (x0, 0.24, 0.09))
        m = self.M @ place((self.BUTTON[0], self.BUTTON[1] - 0.006, self.BUTTON[2]))
        s.lathe([(0.046, 0.0), (0.046, 0.008), (0.036, 0.008), (0.036, 0.0)], ("metal", (0.7, 0.7, 0.72)), 24, m)

    def make(self, world):
        rng = np.random.default_rng(int(abs(self.M[2, 3]) * 100))
        self.world, self.toys, self.kinds = world, [], []
        x0, z0, g = *self.HOLE, self.GAP
        for i in range(self.N):
            kind = int(rng.integers(len(T.TOYS)))
            while True:
                x, z = rng.uniform(-0.40, 0.40), rng.uniform(self.Z0 + 0.09, self.Z1 - 0.09)
                if x > x0 + g + 0.09 or z < z0 - g - 0.09:
                    break
            b = world.free(physics.Ball(T.TOY),
                           self.w((x, self.FLOOR + 0.08 + 0.02 * i, z)),
                           0.12,
                           friction=0.8,
                           bounce=0.1,
                           turn_slow=2.0,
                           slow=0.2)
            b.carry = False
            self.toys.append(b)
            self.kinds.append(kind)
        self.won = {}                                    # which are out, and for how long
        self.state, self.since, self.at_ = "rest", 0.0, np.array((*self.HOLE, ))
        self.y, self.open, self.has, self.slips, self.lean = self.TOP - 0.14, 1.0, None, None, np.zeros(2)
        self.pressed, self.by_hand = False, False

    def paint(self):
        self.look = [T.toy(k) for k in range(len(T.TOYS))]
        self.parts = T.claw()
        self.lever, self.button = T.lever(self.hue), T.button((0.95, 0.15, 0.12))

    def where(self):
        """The stick's ball, for a hand that's near."""
        return self.w(np.add(self.STICK, (0, 0.07, 0)))

    def _go_to(self, state):
        self.state, self.since = state, 0.0

    @property
    def busy(self):
        """Whether it has your stick."""
        return self.state == "steer" and not self.by_hand

    def _press(self, me):
        down = me.pushes(self.M @ place(self.BUTTON), 0.036)
        fresh, self.pressed = down and not self.pressed, down
        return fresh or me.game is self and me.tap

    def step(self, dt, me):
        self.since += dt
        lean = np.zeros(2)
        for _, p in me.hand(self, 0.10):
            d = (self.back[:3, :3] @ (p - self.where())) / 0.06
            lean, self.by_hand = np.clip((d[0], d[2]), -1, 1), True
            if self.state == "rest" and np.linalg.norm(lean) > 0.35 and self.over is None:
                self._go_to("steer")
        press = self._press(me)
        if self.over is not None and self.time - self.over > SPENT:
            self.over, self.said = None, self.NAME
        if self.state == "rest":
            if press and self.over is None:
                self.by_hand = me.game is not self or not me.tap
                self._go_to("steer")
                me.sound("ui_click", 0.3)
        elif self.state == "steer":
            if self.busy and me.game is self:
                lean = np.clip(me.stick, -1, 1)
            self.at_ += lean * dt * 0.34
            self.at_[0] = max(-0.42, min(0.42, self.at_[0]))
            self.at_[1] = max(self.Z0 + 0.07, min(self.Z1 - 0.07, self.at_[1]))
            left = 20.0 - self.since
            self.said = f"{max(0, math.ceil(left))}"
            if left <= 0 or press and self.since > 0.3:
                self._go_to("down")
                me.sound("ui_click", 0.3)
        elif self.state == "down":
            on = [self.own(b.p) for i, b in enumerate(self.toys) if i not in self.won]
            to = max([self.FLOOR + 0.05] +
                     [p[1] for p in on if math.hypot(p[0] - self.at_[0], p[2] - self.at_[1]) < 0.055])
            self.y = max(to + 0.050, self.y - dt * 0.55)
            if self.y <= to + 0.051:
                self._go_to("close")
        elif self.state == "close":
            self.open = max(0.0, 1.0 - self.since / 0.5)
            if self.since > 0.6:
                self._grab(me)
                self._go_to("up")
        elif self.state == "up":
            self.y = min(self.TOP - 0.14, self.y + dt * 0.40)
            if self.y >= self.TOP - 0.141:
                self._go_to("home")
        elif self.state == "home":
            d = np.array(self.HOLE) - self.at_
            far = np.linalg.norm(d)
            self.at_ += d * min(1.0, dt * 0.45 / max(far, 1e-6))
            if far < 0.01:
                self._go_to("open")
        elif self.state == "open":
            self.open = min(1.0, self.since / 0.3)
            if self.has is not None and self.open > 0.5:
                self._drop()
            if self.since > 1.4:
                self._go_to("rest")
                if self.over is None:
                    self.said = self.NAME
        if self.has is not None:
            if self.slips is not None and self.state in ("up", "home") and self._way() > self.slips:
                self._drop()
                me.sound("spring", 0.12, 0.7)
            else:
                self.toys[self.has].put(self.M @ place((self.at_[0], self.y - 0.050, self.at_[1])) @ self._hangs)
        self.lean += (lean - self.lean) * min(1.0, dt * 14)
        self._out(dt, me)

    def _way(self):
        """How far it's come with a toy, 0 to 1."""
        if self.state == "up":
            return 0.5 * min(1.0, self.since / 2.2)
        return 0.5 + 0.5 * min(1.0, self.since / 1.8)

    def _grab(self, me):
        best = None
        for i, b in enumerate(self.toys):
            p = self.own(b.p)
            d = math.hypot(p[0] - self.at_[0], p[2] - self.at_[1])
            if i not in self.won and d < 0.058 and abs(p[1] - (self.y - 0.05)) < 0.06 and (best is None or d < best[0]):
                best = d, i
        if best is None:
            return
        d, self.has = best
        b = self.toys[self.has]
        self.slips = me.rng.uniform(0.1, 0.95) if me.rng.random() < 0.12 + 0.75 * (d / 0.058) else None
        self._hangs = np.eye(4)
        self._hangs[:3, :3] = self.back[:3, :3] @ b.matrix[:3, :3]
        b.like(weight=0.0, hits=0)
        me.sound("bump", 0.15, 1.3)

    def _drop(self):
        b, self.has = self.toys[self.has], None
        b.like(friction=0.8, bounce=0.1, turn_slow=2.0, slow=0.2)
        b.go((0, 0, 0), (0, 0, 0))

    def _out(self, dt, me):
        """Toys down the hole are yours; one that's been left lying goes back in, some time."""
        x0, z0, g = *self.HOLE, self.GAP
        for i, b in enumerate(self.toys):
            if i in self.won:
                self.won[i] = 0.0 if me.holds(b) else self.won[i] + dt
                if self.won[i] > 90.0:
                    del self.won[i]
                    b.carry = False
                    b.put(self.w((0.2, self.TOP - 0.4, (self.Z0 + self.Z1) / 2)))
                continue
            if i == self.has:
                continue
            p = self.own(b.p)
            if p[0] < x0 + g and p[2] > z0 - g and p[1] < self.FLOOR + 0.10 and p[1] > 0.5:
                self.won[i] = 0.0
                b.carry = True
                b.put(self.w((x0, 0.40, 0.09)))
                me.sound("crowd_cheer", 0.20)
                self.pay(50, me)
            elif abs(p[0]) > 0.62 or not self.Z0 - 0.1 < p[2] < self.Z1 + 0.1 or p[1] < 0.4:
                b.put(self.w((0.2, self.TOP - 0.4, (self.Z0 + self.Z1) / 2)))

    def rows(self):
        out = [(self.look[k], b.matrix) for k, b in zip(self.kinds, self.toys)]
        head, prong, cable, rail = self.parts
        x, z = self.at_
        m = self.M @ place((x, self.y, z))
        out.append((head, m))
        out += [(prong, m @ place((0, 0, 0), 120 * i) @ place((0, 0, 0.018), pitch=-34 * self.open)) for i in range(3)]
        long = self.TOP - self.y
        out.append((cable, m @ np.diag((1.0, long, 1.0, 1.0))))
        out.append((rail, self.M @ place((0, self.TOP - 0.012, z))))
        lean = place((0, 0, 0), pitch=self.lean[1] * 20, roll=-self.lean[0] * 20)
        out.append((self.lever, self.M @ place(self.STICK) @ lean))
        out.append((self.button, self.M @ place(np.subtract(self.BUTTON, (0, 0.007 if self.pressed else 0.0, 0)))))
        return out


# ---------------------------------------------------------------------------------------------- coins
class Pusher(Game):
    """A shelf that goes to and fro, and pushes coins over an edge when you drop more on it."""
    NAME, HOW = "TIDE OF COINS", "{a}: let a coin fall. Wait for the shelf"
    HAND = "Press the button: a coin falls from the chute"
    WIDE = 0.55
    R, THICK, N = 0.027, 0.008, 64
    BED, EDGE, Z0, HALF, WALL = 0.86, -0.17, -0.98, 0.33, 0.40
    SHELF, SWING, PERIOD = 0.055, 0.085, 4.2
    BUTTON = (0.0, 0.958, 0.12)
    SIGN = place((0, 1.99, 0.032))

    def build(self):
        s, w = self.solid, 2 * self.WALL
        body, dark = ("paint", (0.05, 0.22, 0.30)), ("composite", (0.05, 0.05, 0.07))
        gold = ("metal", (0.70, 0.48, 0.12))
        deep = -self.Z0
        self.box((2 * self.HALF, 0.05, self.EDGE - self.Z0), gold, (0, self.BED - 0.025, (self.EDGE + self.Z0) / 2))
        self.box((w, 0.05, 0.22), dark, (0, 0.60, -0.10))        # where what's won falls to
        for x in (-1, 1):
            self.box((0.04, 1.80, deep + 0.06), body, (x * (self.WALL + 0.02), 0.90, self.Z0 / 2), 0.008)
            s.tube([self.w((x * (self.WALL + 0.02), 0.98, 0.034)),
                    self.w((x * (self.WALL + 0.02), 1.86, 0.034))], 0.011, ("lit", T.NEON[2], 2.0), 6)
            # by its edges there's a gap: what falls there is the house's
            self.box((0.02, 0.03, 0.40), gold, (x * (self.HALF + 0.004), self.BED + 0.0, self.Z0 + 0.42), 0.0)
        self.box((w + 0.08, 2.12, 0.04), body, (0, 1.06, self.Z0 - 0.03), 0.0)
        self.box((w, 0.55, 0.05), body, (0, self.BED + self.SHELF + 0.012 + 0.275, -0.78),
                 0.0)  # it's wiped off against this
        T.waves(s, self.M @ place((0, self.BED + self.SHELF + 0.03, -0.752)), w, 0.52)
        self.box((w + 0.08, 0.30, deep + 0.06), body, (0, 1.99, self.Z0 / 2), 0.012)
        s.box((w - 0.1, 0.012, 0.05), ("lit", (1.0, 0.9, 0.7), 2.2), 0, (0, 1.835, -0.12), matrix=self.M)
        self.box((w, 1.0, 0.02), None, (0, 1.42, 0.0), seen=False)
        self.box((w + 0.08, 0.05, 0.22), dark, (0, 0.93, 0.11), 0.012)
        self.box((w + 0.08, 0.92, 0.03), body, (0, 0.46, 0.015), 0.006)
        m = self.M @ place((self.BUTTON[0], self.BUTTON[1] - 0.006, self.BUTTON[2]))
        s.lathe([(0.046, 0.0), (0.046, 0.008), (0.036, 0.008), (0.036, 0.0)], ("metal", (0.7, 0.7, 0.72)), 24, m)

    def _shelf_at(self):
        return -0.79 + self.SWING * math.sin(self.phase)

    def make(self, world):
        self.phase, self.ready, self.pressed, self.got, self.quiet, self.world = 0.0, 0.0, False, 0, 0.0, world
        size = (2 * self.HALF - 0.004, self.SHELF, 0.56)
        self.shelf = world.moved(physics.Box(size),
                                 self.M @ place((0, self.BED + self.SHELF / 2 + 0.001, self._shelf_at())),
                                 friction=0.5)
        rng = np.random.default_rng(3)
        spots, step = [], 2 * self.R + 0.0015
        for layer in range(3):
            for j in range(6):
                for i in range(int(2 * self.HALF / step)):
                    x = (i - (int(2 * self.HALF / step) - 1) / 2) * step + (j % 2) * 0.008
                    z = self.EDGE - self.R - 0.004 - j * step * 0.88 - layer * 0.02
                    if z > -0.50 + self.SWING + self.R and rng.random() < (0.95, 0.55,
                                                                           0.2)[layer] and abs(x) < self.HALF - self.R:
                        spots.append((x, self.BED + 0.006 + layer * (self.THICK + 0.001), z))
        spots += [(rng.uniform(-0.27, 0.27), self.BED + self.SHELF + 0.01, z) for z in np.linspace(-0.70, -0.56, 6)]
        self.coins = [world.free(physics.Can(self.R, self.THICK), self.M @ place(p), 0.04, friction=0.30, bounce=0.05,
                                 slow=0.05, turn_slow=0.4) for p in spots[:self.N]]
        for b in self.coins:
            b.carry = False
        self.spare = []
        self.here = False
        self._still()

    def _still(self):
        for b in self.coins:
            b.rest()

    def paint(self):
        self.look, self.plate = T.coin(self.R, self.THICK), T.shelf(2 * self.HALF - 0.004, self.SHELF, 0.56)
        self.button, self.chute = T.button((1.0, 0.75, 0.1)), T.chute()

    def _x(self):
        """Where the chute is: it goes from side to side by itself."""
        return 0.24 * math.sin(self.time * 0.9)

    def step(self, dt, me):
        was, self.here = self.here, float(np.linalg.norm(self.own(me.eye)[[0, 2]])) < 1.7
        if was and not self.here:                        # (coins in a heap never quite lie still: it's seen to)
            self._still()
        down = me.pushes(self.M @ place(self.BUTTON), 0.036)
        press, self.pressed = down and not self.pressed or me.game is self and me.tap, down
        self.ready -= dt
        if self.here:
            self.phase += dt * 2 * math.pi / self.PERIOD
            self.shelf.go_to(self.M @ place((0, self.BED + self.SHELF / 2 + 0.001, self._shelf_at())))
        if press and self.ready <= 0:
            self.ready = 0.45
            at = self.M @ place((self._x(), 1.56, -0.62), pitch=0, roll=80)
            if self.spare:
                b = self.spare.pop()
                b.like(friction=0.30, bounce=0.05, slow=0.05, turn_slow=0.4)
            elif len(self.coins) < 96:
                b = self.world.free(physics.Can(self.R, self.THICK), at, 0.04, friction=0.30, bounce=0.05, slow=0.05,
                                    turn_slow=0.4)
                b.carry = False
                self.coins.append(b)
            else:
                return
            b.put(at)
            me.sound("coin", 0.2)
        if not self.here:
            return
        m = self.world.matrices(self.coins)[:, :3, 3]
        p = (self.back[:3, :3] @ m.T).T + self.back[:3, 3]
        for i in np.flatnonzero((p[:, 1] < self.BED - 0.05) | (np.abs(p[:, 0]) > self.WALL + 0.05) | (p[:, 2] > 0.05)):
            b = self.coins[i]
            if b in self.spare:
                continue
            if p[i, 2] > self.EDGE - 0.02 and abs(p[i, 0]) < self.HALF + 0.03:
                self.got, self.quiet = self.got + 1, 0.0
                self.said = f"{self.got} COINS" if self.got > 1 else "1 COIN"
                me.sound("coin", 0.3, 1.0 + 0.04 * min(8, self.got))
            self._put_by(b)
        self.quiet += dt
        if self.got and self.quiet > 1.6:
            n, self.got = self.got, 0
            self.pay(n * 3, me)
        elif self.over is not None and self.time - self.over > SPENT and not self.got:
            self.over, self.said = None, self.NAME

    def _put_by(self, b):
        b.like(weight=0.0, hits=0)
        b.put(self.w((0, 0.3, -0.5)))
        b.rest()
        self.spare.append(b)

    def rows(self):
        away = set(map(id, self.spare))
        out = [(self.look, m) for b, m in zip(self.coins, self.world.matrices(self.coins)) if id(b) not in away]
        return out + [(self.plate, self.shelf.matrix), (self.chute, self.M @ place((self._x(), 1.60, -0.62))),
                      (self.button, self.M @ place(np.subtract(self.BUTTON, (0, 0.007 if self.pressed else 0, 0))))]


# ---------------------------------------------------------------------------------------------- frogs
class Frogs(Game):
    """A lever that throws rubber frogs at lily pads going round a pond."""
    NAME, HOW = "FROG FLIGHT", "Hold {a} to bend the lever, let go to throw the frog"
    HAND = "Take hold of the lever, draw it down, and let go"
    WIDE, N = 0.7, 5
    POND, WATER, ROUND = np.array((0.0, 0.0, -1.32)), 0.74, 0.80
    PADS = ((0.52, 0.150, 10), (0.52, 0.105, 25), (0.52, 0.150, 10), (0.52, 0.085, 40), (0.52, 0.150, 10), (0.52, 0.105,
                                                                                                            25))
    MIDDLE = 0.062, 100
    LEVER, ARM = np.array((0.0, 0.90, -0.30)), 0.40
    SIGN = place((0, 2.05, -2.17))
    SLOT = (-0.40, 0.42, -0.29)

    def build(self):
        s = self.solid
        body, green = ("paint", (0.05, 0.20, 0.10)), ("paint", (0.10, 0.34, 0.12))
        m = self.M @ place(self.POND)
        R = self.ROUND
        s.lathe([(R + 0.05, 0.0), (R + 0.05, 0.84), (R, 0.86), (R - 0.03, 0.84), (R - 0.03, self.WATER)], body, 48, m)
        s.disc(R - 0.02, ("glass", (0.03, 0.20, 0.26)), (m @ (0, self.WATER, 0, 1))[:3], (0, 1, 0), 48)
        s.disc(R - 0.02, ("rubber", (0.01, 0.06, 0.09)), (m @ (0, self.WATER - 0.02, 0, 1))[:3], (0, 1, 0), 48)
        s.tube([(m @ (math.cos(a) * (R + 0.01), 0.865, math.sin(a) * (R + 0.01), 1))[:3]
                for a in np.linspace(0, 2 * math.pi, 49)], 0.016, ("lit", T.NEON[3], 1.8), 8)
        n = 20
        for q in np.linspace(0, 360, n, endpoint=False):
            self.box((0.05, 0.86, 2 * (R + 0.02) * math.tan(math.pi / n) + 0.01), None, (R + 0.02, 0.43, 0), 0.0,
                     place(self.POND) @ place((0, 0, 0), q), seen=False)
        self.box((2 * R, self.WATER - 0.2, 2 * R), None, (0, (self.WATER - 0.2) / 2, self.POND[2]), seen=False)
        self.box((1.7, 2.3, 0.05), green, (0, 1.15, -2.22), 0.01)
        T.reeds(s, self.M @ place((0, 0.86, -2.19)), 1.6)
        self.box((0.34, 0.80, 0.26), body, (0, 0.40, -0.16), 0.014)            # what the lever stands on
        self.box((0.30, 0.03, 0.22), green, (0, 0.82, -0.16), 0.01)

    def make(self, world):
        self.turn, self.back_, self.world = 0.0, 0.0, world
        self.pads = [
            world.moved(physics.Can(r, 0.03), self._pad(i), friction=1.0) for i, (_, r, _) in enumerate(self.PADS)
        ]
        self.top = world.moved(physics.Can(self.MIDDLE[0], 0.03), self._pad(None), friction=1.0)
        self.frogs = [
            world.free(physics.Ball(0.034),
                       self.w((0.3, 0.3, -1.3)),
                       0.05,
                       friction=1.0,
                       bounce=0.02,
                       slow=0.02,
                       turn_slow=9.0) for _ in range(self.N)
        ]
        for b in self.frogs:
            b.carry = False
            b.like(weight=0.0, hits=0)
        self.state, self.since, self.score, self.pull = ["waits"] * self.N, [0.0] * self.N, 0, 0.0

    def _pad(self, i):
        c = self.POND
        if i is None:
            return self.M @ place((c[0], self.WATER + 0.10 + 0.05 * math.sin(self.time * 1.3), c[2]))
        far, _, _ = self.PADS[i]
        a = self.turn + i * 2 * math.pi / len(self.PADS)
        return self.M @ place(
            (c[0] + math.cos(a) * far, self.WATER + 0.035, c[2] + math.sin(a) * far), -math.degrees(a))

    def paint(self):
        self.look = [T.frog(T.NEON[i % 5]) for i in range(self.N)]
        self.lily, self.gold = T.lily((0.08, 0.36, 0.10)), T.lily((0.85, 0.60, 0.08), True)
        self.arm = T.catapult()

    def where(self):
        return (self.M @ place(self.LEVER) @ place((0, 0, 0), pitch=self._bent()) @ (0, 0.0, self.ARM, 1.0))[:3]

    def _bent(self):
        """How far down the arm's end is, degrees."""
        return -40.0 + 55.0 * self.pull

    def step(self, dt, me):
        self.turn += dt * 0.42
        for i, b in enumerate(self.pads):
            b.go_to(self._pad(i))
        self.top.go_to(self._pad(None))
        if self.over is not None:
            self.pull = max(0.0, self.pull - dt * 9)
            if self.time - self.over > SPENT:
                self.over, self.score, self.said = None, 0, self.NAME
                for i in range(self.N):
                    self._sink(i)
                    self.state[i] = "waits"
            return
        k, holds = self.swing(me, dt, 1.0), False
        for _, p in me.hand(self, 0.13):
            q = self.own(p)
            self.pull, holds = max(0.0, min(1.0, (self.LEVER[1] + self.ARM * 0.643 - q[1]) / (self.ARM * 0.90))), True
        if holds:
            self._was = self.pull
        elif getattr(self, "_was", 0.0) > 0.0:
            k, self._was = self._was, 0.0
            k = k if k > 0.10 else None
        elif self.aim is not None:
            self.pull = self.strength
        else:
            self.pull = max(0.0, self.pull - dt * 9)
        if k is not None:
            i = next((i for i, q in enumerate(self.state) if q == "waits"), None)
            if i is not None:
                a, v = math.radians(57), 2.05 + 2.55 * k
                b = self.frogs[i]
                b.like(friction=1.0, bounce=0.02, slow=0.02, turn_slow=9.0)
                b.put(self.M @ place((0, 1.18, -0.16)), self.way((0, math.sin(a) * v, -math.cos(a) * v)))
                self.state[i], self.since[i] = "flies", 0.0
                me.sound("spring", 0.35, 0.9 + 0.4 * k)
        for i, b in enumerate(self.frogs):
            if self.state[i] != "flies":
                continue
            self.since[i] += dt
            p = self.own(b.p)
            if p[1] < self.WATER + 0.030 or self.since[i] > 3.5 or not -2.2 < p[2] < 0.1:
                self.state[i] = "sunk"
                self._sink(i)
                me.sound("splash", 0.25, 1.2)
                self._count(0, me)
                continue
            on = next((n
                       for q, n in [(q, n) for q, (_, _, n) in zip(self.pads, self.PADS)] + [(self.top, self.MIDDLE[1])]
                       if any(t is q for t, _ in b.touching())), None)
            if on is not None and self.since[i] > 0.75:
                self.state[i] = "sits"
                me.sound("match_chime", 0.25, 0.9 + on / 150)
                self._count(on, me)

    def _sink(self, i):
        b = self.frogs[i]
        b.like(weight=0.0, hits=0)
        b.put(self.w((0.3, 0.3, -1.3)))
        b.rest()

    def _count(self, n, me):
        self.score += n
        self.said = f"{n}   {self.score}"
        if not any(q in ("waits", "flies") for q in self.state):
            self.pay(max(1, self.score // 2), me)

    def rows(self):
        out = [(self.look[i], T.upright(b.matrix, self.M)) for i, b in enumerate(self.frogs)
               if self.state[i] in ("flies", "sits")]
        waits = [i for i, q in enumerate(self.state) if q == "waits"]
        arm = self.M @ place(self.LEVER) @ place((0, 0, 0), pitch=self._bent())
        out.append((self.arm, arm))
        for k, i in enumerate(waits):
            at = arm @ place((0, 0.045, 0.29)) if k == 0 else self.M @ place((-0.10 - 0.09 * k, 0.895, -0.42))
            out.append((self.look[i], at))
        for b, (_, r, _) in zip(self.pads, self.PADS):
            out.append((self.lily, b.matrix @ np.diag((r, 1.0, r, 1.0))))
        out.append((self.gold, self.top.matrix @ np.diag((self.MIDDLE[0], 1.0, self.MIDDLE[0], 1.0))))
        return out


# ---------------------------------------------------------------------------------------------- the wheel
class Wheel(Game):
    """Spin it, and it stops where it likes."""
    NAME, HOW = "THE BIG WHEEL", "Hold {a}, and let go to spin it"
    HAND = "Take hold of the rim, and give it a good pull"
    WIDE, R, AT = 0.8, 0.78, np.array((0.0, 1.36, -0.30))
    PAYS = (5, 20, 10, 40, 5, 15, 10, 100, 5, 20, 10, 30, 5, 15, 10, 60, 5, 20, 10, 500)
    SIGN = place((0, 2.52, -0.34))
    SLOT = (0.0, 0.30, -0.10)

    def build(self):
        s = self.solid
        dark, gold = ("composite", (0.05, 0.05, 0.07)), ("metal", (0.70, 0.48, 0.12))
        self.box((1.0, 0.10, 0.62), dark, (0, 0.05, -0.36), 0.02)
        self.box((0.16, 1.5, 0.08), dark, (0, 0.75, -0.44), 0.02)
        self.box((0.5, 0.34, 0.24), ("paint", (0.42, 0.05, 0.10)), (0, 0.26, -0.24), 0.02)
        s.box((1.7, 0.08, 0.06), gold, 0.02, (0, 2.36, -0.44), matrix=self.M)
        self.box((0.12, 1.0, 0.06), dark, (0, 1.9, -0.46), 0.01)
        self.box((2 * self.R * 0.72, 2 * self.R * 0.72, 0.06), None, tuple(self.AT - (0, 0, 0.03)), seen=False)
        s.box((0.045, 0.13, 0.02), ("paint", (0.9, 0.9, 0.88)),
              0.004, (0, self.AT[1] + self.R + 0.10, self.AT[2] + 0.012),
              matrix=self.M)
        for x in (-1, 1):
            s.ball(0.03, ("lit", T.NEON[2], 2.4), self.w((x * 0.85, 2.36, -0.40)), 8, 14)

    def make(self, world):
        self.turn, self.speed, self.state, self.click, self._from, self.was = 0.13, 0.0, "rest", 0, None, 0.0

    def paint(self):
        self.look, self.face, self.picture = T.wheel(self.R, len(self.PAYS), self.PAYS)

    def where(self):
        """(for hands: the rim's nearest place is found in step)"""
        return self._near

    def step(self, dt, me):
        if self.over is not None and self.time - self.over > SPENT:
            self.over, self.said, self.state = None, self.NAME, "rest"
        k = self.swing(me, dt, 0.9)
        if k is not None and self.state == "rest":
            self._spin(4.0 + 8.0 * k)
        if self.aim is not None and self.state == "rest":
            self.said = "PULL" if self.strength < 0.7 else "NOW"
        holds = False
        if self.state == "rest" and self.over is None:
            for s in me.sides:                           # the place on the rim nearest to a hand
                q = self.own((s._origin @ (*s.hand.grip.p, 1.0))[:3]) - self.AT
                r = max(1e-6, math.hypot(q[0], q[1]))
                self._near = self.w(self.AT + (q[0] / r * self.R, q[1] / r * self.R, 0.03))
                if self._from is None and np.linalg.norm(self._near - (s._origin @ (*s.hand.grip.p, 1.0))[:3]) < 0.12:
                    break
            else:
                self._near = self.w((0, -9, 0))
            for _, p in me.hand(self, 0.13):
                q = self.own(p) - self.AT
                a, holds = math.atan2(q[1], q[0]), True
                if self._from is not None:
                    d = (a - self._from + math.pi) % (2 * math.pi) - math.pi
                    self.turn += d
                    self.speed += (d / max(dt, 1e-3) - self.speed) * min(1.0, dt * 22)
                self._from = a
                break
        if not holds and self._from is not None:
            self._from = None
            if abs(self.speed) > 2.5:
                self._spin(math.copysign(max(4.0, min(13.0, abs(self.speed) * 1.3)), self.speed))
            else:
                self.speed = 0.0
        if self.state == "spins":
            self.turn += self.speed * dt
            slow = (0.55 + 0.085 * abs(self.speed)) * dt * self._drag
            self.speed = math.copysign(max(0.0, abs(self.speed) - slow), self.speed)
            if self.speed == 0.0:
                self.state = "over"
                self.pay(self.PAYS[self._part()], me)
        click = int(math.floor(self.turn / (2 * math.pi / len(self.PAYS))))
        if click != self.click:
            self.click = click
            me.sound("piece_tap", 0.22, 1.3)

    def _spin(self, v):
        self.speed, self.state, self._drag = v, "spins", np.random.default_rng().uniform(0.85, 1.2)
        self.said = "ROUND IT GOES"

    def _part(self):
        """Which is at the top."""
        n = len(self.PAYS)
        return int(((math.pi / 2 - self.turn) % (2 * math.pi)) / (2 * math.pi / n)) % n

    def _at(self):
        return self.M @ place(self.AT) @ place((0, 0, 0), roll=math.degrees(self.turn))

    def rows(self):
        return [(self.look, self._at())]

    def glows(self, glow, back, shade):
        glow.draw("picture", self.face, back @ self._at() @ place((0, 0, 0.018)), self.picture, shade=0.85 * shade)


# ---------------------------------------------------------------------------------------------- stop the light
class Comet(Game):
    """A light goes round and round: stop it on the star."""
    NAME, HOW = "CATCH THE COMET", "{a}: stop the light. On the star it pays everything"
    HAND = "Press the big button when the light's on the star"
    N, SPEED, BASE = 40, 34.0, 100
    PANEL = place((0, 1.02, -0.36), pitch=38)            # +y out of it
    BUTTON = place((0, 0.985, 0.06), pitch=14)
    SIGN = place((0, 1.72, -0.66))
    SLOT = (0.0, 0.50, 0.012)

    def build(self):
        s = self.solid
        body, dark = ("paint", (0.16, 0.05, 0.30)), ("composite", (0.03, 0.03, 0.05))
        m = self.M @ self.PANEL
        self.box((0.95, 0.80, 0.80), body, (0, 0.40, -0.41), 0.02)
        self.box((0.95, 0.06, 0.22), dark, (0, 0.94, 0.02), 0.012, place((0, 0, 0)))
        self.box((0.95, 0.10, 0.94), body, (0, -0.055, 0), 0.02, self.PANEL)
        s.box((0.88, 0.004, 0.86), dark, 0, (0, -0.002, 0), matrix=m)
        for i in range(self.N):
            x, z = self._lamp(i)
            s.lathe([(0.020, 0.0), (0.020, 0.006), (0.0, 0.009)], ("composite", (0.20, 0.20, 0.28) if i else
                                                                   (0.5, 0.36, 0.08)), 10, m @ place((x, 0, z)))
        s.quads([[(m @ (*p, 1.0))[:3] for p in q] for q in T.star(0.075, (0, 0.004, -0.27))],
                ("lit", (1.0, 0.75, 0.15), 1.6))
        s.lathe([(0.075, -0.02), (0.075, 0.010), (0.060, 0.012), (0.060, -0.01)], ("metal", (0.7, 0.7, 0.72)), 32,
                self.M @ self.BUTTON)
        self.box((0.95, 0.42, 0.05), body, (0, 1.72, -0.70), 0.02)
        for x in (-1, 1):
            s.tube([self.w((x * 0.44, 1.2, -0.72)), self.w((x * 0.44, 1.72, -0.72))], 0.02, ("metal", (0.6, 0.6, 0.64)),
                   10)

    def _lamp(self, i):
        a = 2 * math.pi * i / self.N
        return math.sin(a) * 0.38, -math.cos(a) * 0.38

    def make(self, world):
        self.where_, self.pot, self.pressed, self.stopped = 3.0, self.BASE, False, None

    def paint(self):
        self.lamp, self.star, self.button = T.lamp((0.5, 0.9, 1.0)), T.lamp((1.0, 0.8, 0.2)), T.button(
            (0.95, 0.15, 0.5), 0.058, 0.03)

    def step(self, dt, me):
        down = me.pushes(self.M @ self.BUTTON, 0.058, 0.08)
        press, self.pressed = down and not self.pressed or me.game is self and me.tap, down
        if self.over is not None:
            if self.time - self.over > SPENT:
                self.over, self.stopped = None, None
            return
        was = int(self.where_)
        self.where_ = (self.where_ + dt * self.SPEED) % self.N
        self.said = f"STAR: {self.pot}"
        if int(self.where_) != was and me.game is self and int(self.where_) % 5 == 0:
            me.sound("ui_hover", 0.07, 1.4)
        if press:
            i = self.stopped = int(self.where_)
            off = min(i, self.N - i)
            if off == 0:
                self.pay(self.pot, me)
                me.sound("crowd_cheer", 0.35)
                self.pot = self.BASE
            else:
                self.pot += 5
                self.pay({1: 25, 2: 12, 3: 6}.get(off, 2), me)

    def rows(self):
        m = self.M @ self.PANEL
        out = []
        for k in range(1 if self.stopped is not None else 4):
            i = (int(self.where_) - k) % self.N
            x, z = self._lamp(i)
            out.append((self.star if i == 0 else self.lamp, m @ place((x, 0.004, z)) @ np.diag(
                (*[1.0 - 0.22 * k] * 3, 1.0))))
        out.append((self.button, self.M @ self.BUTTON @ place((0, -0.012 if self.pressed else 0.0, 0))))
        return out


# ---------------------------------------------------------------------------------------------- all of them
class Midway:
    """See the module's doc."""
    WHERE = ((Roller, 18.15, -7.30, 180), (Roller, 19.40, -7.30, 180), (Hoops, 20.95, -7.30, 180),
             (Hoops, 23.40, -7.30, 180), (Frogs, 25.60, -7.05, 180), (Darts, 18.50, -17.95, 0),
             (Darts, 20.10, -17.95, 0), (Wheel, 22.10, -19.75, 0), (Comet, 24.30, -19.30, 0), (Comet, 25.60, -19.30, 0),
             (Claw, 13.50, -11.60, 90), (Claw, 13.50, -13.00, 90), (Pusher, 13.45, -14.60, 90), (Pusher, 13.45, -15.80,
                                                                                                 90))

    def __init__(self, hall):
        hall.labels = getattr(hall, "labels", [])
        from andopy_gui.hub import counter
        self.games = [kind(hall, x, 0.0, z, yaw) for kind, x, z, yaw in self.WHERE]
        self.counter = counter.Counter(hall, 14.60, 0.0, -6.10, 180)        # where the tickets go
        self.games.append(self.counter)
        self.labels, self.near, self.me, self.purse, self.time = hall.labels, None, None, None, 0.0

    def make(self, world, sound, purse=None):
        self.purse = purse or Purse()
        self.me = Me(world, self.purse, sound)
        for q in self.games:
            q.make(world)

    def paint(self):
        for q in self.games:
            q.paint()
        self.ribbon, self.meter, self.dial = T.ribbon(), T.meter(), T.dial()
        self.bunches, self._drawn, self._turn = [T.Bunch() for _ in self.games], -1.0, 0
        self.signs = self.counter.signs = T.Signs()

    busy = property(lambda self: self.near is not None and getattr(self.near, "busy", False),
                    doc="Whether the game you're at has your stick.")

    def step(self, dt, eye, ahead, tap=False, held=False, stick=(0.0, 0.0)):
        me, self.time = self.me, self.time + dt
        me.eye, me.ahead, me.tap, me.held, me.stick = np.asarray(eye, float), np.asarray(ahead, float), tap, held, stick
        if self.near is None or not self.near.at(me.eye, me.ahead):
            self.near = next((q for q in self.games if q.at(me.eye, me.ahead)), None)
        me.game = self.near
        for q in self.games:
            q.time += dt
            if np.linalg.norm(q.M[:3, 3] - me.eye) < 14.0:
                q.step(dt, me)

    def words(self, pad, headset):
        """What there's to be done at the game you're at."""
        q = self.near
        if q is None:
            return None
        return q.HAND if headset and q.time - q.paid > 9.0 and int(self.time / 5) % 2 == 0 else \
            q.HOW.format(a="A" if pad else "E")

    def rows(self, eye):
        """[(thing, matrix)]: one for each game, with all that moves in it."""
        if self._drawn != self.time:                     # (once for both eyes)
            self._drawn, self._turn = self.time, (self._turn + 1) % 4
            for i, (q, b) in enumerate(zip(self.games, self.bunches)):
                far = float(np.linalg.norm(q.M[:3, 3] - eye))
                b.near = far < 16.0
                if b.near and (far < 5.0 or b.vao is None or i % 4 == self._turn):       # (those far off, in turns)
                    b.put(self._parts(q))
        return [(b, b.at) for b in self.bunches if b.near and b.vao is not None]

    def _parts(self, q):
        out, long = list(q.rows()), q.strip()
        if long > 0.0:
            out.append((self.ribbon, q.M @ place(q.SLOT) @ np.diag((1.0, long, 1.0, 1.0))))
        if q.aim is not None and type(q) is not Darts:
            m = q.M @ place((0.42, 1.12, -0.10))
            out += [(self.dial, m), (self.meter, m @ np.diag((1.0, max(0.02, q.strength), 1.0, 1.0)))]
        return out

    def glows(self, glow, back, eye, shade=1.0):
        for q in self.games:
            if float(np.linalg.norm(q.M[:3, 3] - eye)) < 20.0:
                q.glows(glow, back, shade)
                hue = T.NEON[2] if q.over is not None else T.NEON[self.games.index(q) % 5]
                self.signs.draw(glow, back @ q.M @ q.SIGN, q.said, *q.BOARD, hue, shade)
        for text, m, w, h, hue in self.labels:
            if float(np.linalg.norm(m[:3, 3] - eye)) < 7.0:
                self.signs.draw(glow, back @ m, text, w, h, hue, shade)


__all__ = ["Midway", "Purse"]
