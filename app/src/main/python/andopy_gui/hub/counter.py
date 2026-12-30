"""The fun hall's prize counter: what the tickets are for. Everything on it is there to be picked up and looked at; ring
the bell with it in your hand, and it's yours. It's one of midway.Midway's games, as far as standing at it goes.

In the middle, on their own lit plinths: the nickel, that buys you back from one death in any game, and the rainbow
cube of doom, that clears a level for each of its 27 little cubes (andopy_gui.prizes has what they do). What's been won
is kept from one visit to the next: the toys lie in the crate at the counter's end, to be thrown about.
"""
import math

import numpy as np

from andopy_gui import physics, prizes
from andopy_gui.hub import midway_things as T
from andopy_gui.hub.midway import Game
from procibattle.hifi.geo import Solid, place

FRONT = ("paint", (0.36, 0.05, 0.30))
TOP = ("composite", (0.05, 0.05, 0.08))
WOOD = ("paint", (0.62, 0.36, 0.14))
Y1, Y2 = 1.00, 1.17                                      # the counter's top, and the step on it
PLATES = [place((x, Y1 + 0.036, -0.15), 0.0, -35.0) for x in (-0.38, 0.38)]
SURE = 7.0                                               # seconds a prize stays chosen, once it's looked at


class Prize:
    """name; what it costs; how it's made (into a Solid); its physics; where it stands (own space)."""

    def __init__(self, name, cost, model, shape, at, mass=0.12, what=None, **like):
        self.name, self.cost, self.model, self.shape, self.at = name, cost, model, shape, np.array(at, float)
        self.mass, self.what, self.like = mass, what or name, like


def _bouncer(s):
    s.ball(0.032, ("rubber", (0.95, 0.20, 0.55)), (0, 0, 0), 12, 20)
    for a in (0, 60, 120):
        s.tube([(0.0322 * math.cos(t) * math.cos(math.radians(a)), 0.0322 * math.sin(t),
                 0.0322 * math.cos(t) * math.sin(math.radians(a))) for t in np.linspace(0, 2 * math.pi, 25)],
               0.0016, ("rubber", (1.0, 0.90, 0.20)), 6)


def _wand(s):
    s.tube([(0, -0.07, 0), (0, 0.07, 0)], 0.009, ("lit", (0.25, 1.0, 0.45), 2.2), 12)
    for y in (-0.072, 0.072):
        s.ball(0.011, ("rubber", (0.08, 0.08, 0.10)), (0, y, 0), 8, 12)


def _robot(s):
    tin, red, k = ("metal", (0.58, 0.62, 0.68)), ("paint", (0.80, 0.10, 0.08)), 0.004
    s.box((0.058, 0.060, 0.040), tin, k, (0, 0.006, 0))
    s.box((0.044, 0.036, 0.036), red, k, (0, 0.058, 0))
    s.box((0.036, 0.022, 0.003), ("composite", (0.03, 0.04, 0.05)), 0.001, (0, 0.008, 0.021))
    for x in (-1, 1):
        s.box((0.020, 0.040, 0.026), red, k, (x * 0.016, -0.044, 0))
        s.box((0.024, 0.012, 0.038), tin, k, (x * 0.016, -0.066, 0.004))
        s.box((0.012, 0.050, 0.018), red, k, (x * 0.037, 0.000, 0))
        s.ball(0.009, tin, (x * 0.037, -0.030, 0), 8, 12)
        s.ball(0.0062, ("lit", (1.0, 0.75, 0.20), 1.8), (x * 0.011, 0.062, 0.018), 6, 12)
        s.disc(0.0045, ("lit", T.NEON[0 if x < 0 else 3], 1.4), (x * 0.010, 0.008, 0.0235), (0, 0, 1), 12)
    s.tube([(0, 0.076, 0), (0, 0.090, 0)], 0.0018, tin, 6)
    s.ball(0.005, red, (0, 0.092, 0), 6, 10)


def _rocket(s):
    white, red = ("shell", (0.88, 0.88, 0.84)), ("shell", (0.85, 0.12, 0.10))
    s.lathe([(0.019, 0.044), (0.011, 0.064), (0.0, 0.082)], red, 20)
    s.lathe([(0.0, -0.050), (0.018, -0.050), (0.026, -0.020), (0.026, 0.012), (0.019, 0.044)], white, 20)
    s.lathe([(0.0, -0.062), (0.016, -0.062), (0.012, -0.050), (0.0, -0.050)], T.DARK, 16)
    s.ball(0.009, ("glass", (0.20, 0.55, 0.85)), (0, 0.016, 0.022), 8, 14)
    for i in range(3):
        a = 2 * math.pi * i / 3 + math.pi / 2
        d = np.array((math.cos(a), 0, math.sin(a)))
        s.tube([d * 0.020 + (0, -0.020, 0), d * 0.038 + (0, -0.044, 0), d * 0.040 + (0, -0.070, 0)], 0.0055, red, 8)


def _crown(s):
    gold = ("metal", (0.92, 0.64, 0.16))
    s.lathe([(0.052, -0.030), (0.056, -0.030), (0.057, 0.004), (0.053, 0.004), (0.052, -0.030)], gold, 32)
    for i in range(8):
        a = 2 * math.pi * i / 8
        d = np.array((math.cos(a), 0, math.sin(a)))
        s.tube([d * 0.055 + (0, 0.000, 0), d * 0.060 + (0, 0.036, 0)], 0.0055, gold, 8)
        s.ball(0.0085, gold, d * 0.060 + (0, 0.040, 0), 8, 12)
        s.ball(0.0070, ("crystal", T.NEON[i % 5]), d * 0.056 + (0, -0.012, 0), 8, 12)


def nickel(s):
    """The coin, its face to +z: a plain one of nobody's mint."""
    bright, dull = ("metal", (0.78, 0.79, 0.82)), ("metal", (0.50, 0.51, 0.55))
    r, t = 0.046, 0.006
    turned = place((0, 0, 0), 0.0, 90.0)
    s.lathe([(0.0, -t * 0.55), (r * 0.86, -t * 0.55), (r * 0.90, -t), (r * 0.98, -t), (r, -t * 0.6), (r, t * 0.6),
             (r * 0.98, t), (r * 0.90, t), (r * 0.86, t * 0.55), (0.0, t * 0.55)], bright, 48, matrix=turned)
    u, w = 0.0115, 0.0042                                # 1UP, in bars
    bars = [(-2.0, 0, w, 2.6 * u), (-2.35, 0.95, w * 1.1, w), (-2.0, -1.2, 2.4 * w, w),
            (-0.85, 0.15, w, 2.3 * u), (0.45, 0.15, w, 2.3 * u), (-0.2, -1.1, 1.3 * u + w, w),
            (1.25, 0, w, 2.6 * u), (1.85, 1.12, 1.2 * u, w), (1.85, 0.0, 1.2 * u, w), (2.42, 0.56, w, 1.1 * u)]
    for side in (0, 180):
        m = place((0, 0, 0), side)
        for x, y, wide, high in bars:
            s.box((wide, high, 0.003), dull, 0.0008, (x * u * 0.92, y * u, t * 0.55 + 0.001), matrix=m)


def cube(s, uses=prizes.CUBES, size=0.036):
    """The rainbow cube of doom, with the little cubes it still has."""
    for c in prizes.LEFT(uses):
        s.box((size * 0.94, ) * 3, ("paint", tuple(0.85 * v for v in prizes.colour(c)), 0.12), size * 0.10,
              tuple(size * v for v in c))


def _plush(k, scale=1.7):
    def make(s):
        q = Solid()
        T.TOYS[k](q)
        s.merge(q, np.diag((scale, scale, scale, 1.0)))
    return make


_box = physics.Box
SEA = ("PUFFER", "OCTOPUS", "TURTLE", "JELLYFISH", "STARFISH", "SUBMARINE")
PRIZES = [
    Prize("BOUNCY BALL", 40, _bouncer, physics.Ball(0.033), (-1.62, Y1 + 0.034, -0.17), 0.05,
          friction=0.5, bounce=0.88),
    Prize("GLOW STICK", 80, _wand, _box((0.022, 0.166, 0.022)), (-1.22, Y1 + 0.084, -0.17), 0.04, friction=0.6),
    Prize("TIN ROBOT", 1200, _robot, _box((0.084, 0.170, 0.046)), (-0.82, Y1 + 0.074, -0.17), friction=0.6, bounce=0.1),
    Prize("ROCKET", 2500, _rocket, _box((0.060, 0.152, 0.060)), (0.82, Y1 + 0.072, -0.17), friction=0.6, bounce=0.1),
    Prize("CROWN", 10000, _crown, _box((0.120, 0.078, 0.120)), (1.22, Y1 + 0.032, -0.17), friction=0.6),
    *(Prize(n, cost, _plush(i), _box((0.150, 0.125, 0.150)), (x, Y2 + 0.066, -0.44), 0.10, friction=0.9, bounce=0.2)
      for i, (n, cost, x) in enumerate(zip(SEA, (150, 200, 250, 300, 400, 500),
                                           (-1.55, -1.12, -0.69, 0.69, 1.12, 1.55)))),
    Prize("1UP NICKEL", 100000, nickel, _box((0.092, 0.092, 0.014)), (-0.20, Y2 + 0.138, -0.42), 0.03, "nickel"),
    Prize("RAINBOW CUBE OF DOOM", 1000000, cube, _box((0.106, 0.106, 0.106)), (0.20, Y2 + 0.146, -0.42), 0.2, "cube",
          friction=0.6)]
CRATE = np.array((-2.52, 0.0, -0.36))                    # where what you've won lies: its middle, on the floor
OUT = 14                                                 # that many of them, at most
UP3 = np.array((0.0, 1.0, 0.0))


class Counter(Game):
    """See the module's doc."""
    NAME, HOW = "PRIZES", "Look at a prize, and {a} picks it.  {a} once more rings the bell: it's yours"
    HAND = "Pick one up, and ring the bell to buy it"
    WIDE, DEEP = 2.1, 1.35
    SIGN, BOARD = place((0.1, 2.80, -1.52)), (3.2, 0.40)
    SLOT = (0.0, -9.0, 0.0)                              # (it takes them, and gives none)
    BELL = np.array((0.0, Y1, -0.13))

    def build(self):
        s, M = self.solid, self.M
        a, b, wall = -2.10, 2.30, -1.70                  # its ends, and the hall's wall behind it
        mid = (a + b) / 2
        self.box((b - a, 0.94, 0.62), FRONT, (mid, 0.47, -0.31), 0.01)
        self.box((b - a + 0.04, 0.06, 0.68), TOP, (mid, Y1 - 0.03, -0.31), 0.012)
        self.box((3.6, Y2 - Y1, 0.30), TOP, (0, (Y1 + Y2) / 2, -0.47), 0.01)
        self.box((0.12, Y1, -wall - 0.6), FRONT, (a + 0.06, Y1 / 2, (wall - 0.6) / 2), 0.01)      # nobody gets behind
        self.box((b - a, 2.2, 0.03), None, (mid, 2.1, -0.66), seen=False)
        for i in range(11):                              # stripes down its front, as a circus tent has
            s.box((0.19, 0.80, 0.012), ("paint", (0.90, 0.72, 0.28)), 0.003, (a + 0.24 + 0.393 * i, 0.47, 0.004),
                  matrix=M)
        for y, hue in ((0.055, 1), (0.905, 0)):
            s.tube([self.w((x, y, 0.018)) for x in (a, b)], 0.011, ("lit", T.NEON[hue], 2.0), 8)
        s.box((b - a, 0.10, 0.06), WOOD, 0.01, (mid, 2.72, -0.10), matrix=M)
        for i in range(12):                              # an awning over it
            c = ("cloth", (0.80, 0.10, 0.14) if i % 2 else (0.88, 0.84, 0.74))
            x0, x1 = a + (b - a) * i / 12, a + (b - a) * (i + 1) / 12
            s.quads([[self.w(p) for p in ((x0, 2.70, -0.06), (x1, 2.70, -0.06), (x1, 3.02, -0.62), (x0, 3.02, -0.62))],
                     [self.w(p) for p in ((x0, 3.02, -0.63), (x1, 3.02, -0.63), (x1, 2.69, -0.07),
                                          (x0, 2.69, -0.07))]], c)
            s.disc((x1 - x0) / 2, c, self.w(((x0 + x1) / 2, 2.70, -0.05)), self.way((0, 0, 1)), 18)
        for x in (a + 0.05, b - 0.05):
            s.tube([self.w((x, Y1, -0.10)), self.w((x, 2.74, -0.10))], 0.022, T.STEEL, 12)
        for k, y in enumerate((0.55, 1.05, 1.55, 2.02)):       # behind it, more than anybody could carry
            s.box((b - a - 0.2, 0.03, 0.30), WOOD, 0.004, (mid, y, wall + 0.16), matrix=M)
            for i in range(9):
                q, n = Solid(), (i * 2 + k * 5) % 6
                T.TOYS[n](q)
                big = 2.1 + 0.35 * ((i * 7 + k * 3) % 4)
                m = place((a + 0.42 + 0.44 * i, y + 0.02 + 0.045 * big, wall + 0.17), 10.0 * ((i * 5 + k) % 5 - 2))
                s.merge(q, M @ m @ np.diag((big, big, big, 1.0)))
        s.box((3.5, 0.50, 0.04), TOP, 0.01, (0.1, 2.80, wall + 0.14), matrix=M)
        for m in PLATES:                                 # and by the bell, for who looks down
            s.box((0.54, 0.075, 0.014), T.DARK, 0.004, (0, 0, -0.009), matrix=M @ m)
        for x, hue in ((-0.20, 1), (0.20, 0)):           # the two that matter, on plinths of their own
            s.box((0.17, 0.075, 0.17), TOP, 0.008, (x, Y2 + 0.0375, -0.42), matrix=M)
            s.box((0.172, 0.012, 0.172), ("lit", T.NEON[hue], 2.6), 0.0, (x, Y2 + 0.066, -0.42), matrix=M)
            self.hard.append(_box((0.17, 0.085, 0.17), M @ place((x, Y2 + 0.0425, -0.42))))
        s.lathe([(0.050, 0.0), (0.052, 0.010), (0.044, 0.014), (0.0, 0.014)], T.DARK, 24,
                matrix=M @ place(self.BELL))
        for p in PRIZES:                                 # what each costs
            wide = 0.21 if p.cost < 100000 else 0.24
            z = -0.318 if p.at[1] > Y2 else 0.036
            y = (Y1 + Y2) / 2 if p.at[1] > Y2 else Y1 - 0.03
            self.hall.labels.append((f"{p.cost:,}", M @ place((p.at[0] * (1.28 if p.cost >= 100000 else 1.0), y, z)),
                                     wide, 0.052, T.NEON[2]))
        c, k = CRATE, 0.03                               # and a crate for what's been won
        for x, z, w, d in ((0, 0.34, 0.74, k), (0, -0.34, 0.74, k), (0.355, 0, k, 0.65), (-0.355, 0, k, 0.65)):
            self.box((w, 0.13, d), WOOD, (c[0] + x, 0.09, c[2] + z), 0.004)
            self.box((w, 0.13, d), WOOD, (c[0] + x, 0.245, c[2] + z), 0.004)
        self.box((0.70, 0.03, 0.64), WOOD, (c[0], 0.045, c[2]))
        self.hall.labels.append(("YOURS", M @ place((c[0], 0.245, c[2] + 0.358)), 0.40, 0.095, T.NEON[3]))

    # ------------------------------------------------------------------ what moves
    def make(self, world):
        self.world, self.shelf = world, prizes.shelf().read()
        self.here = [self._new(p, self.w(p.at)) for p in PRIZES]
        self.away, self.pick, self.seen, self.rung, self.down = [0.0] * len(PRIZES), None, -9.0, -9.0, True
        self.yours = []                                  # [(which, its body)]
        for k, p in enumerate(PRIZES):
            for _ in range(min(3, self.shelf.toys.get(p.what, 0))):
                self._keep(k, None)

    def _new(self, p, at):
        b = self.world.free(p.shape, self.M @ place(self.own(at)), p.mass, **p.like)
        b.rest()
        return b

    def _keep(self, k, body):
        """One that's yours: the body, or a new one in the crate."""
        if body is None:
            n = len(self.yours)
            at = CRATE + (0.20 * (n % 3 - 1), 0.16 + 0.13 * (n // 6), 0.15 * (1 - 2 * (n // 3 % 2)))
            body = self.world.free(PRIZES[k].shape, self.M @ place(at), PRIZES[k].mass, **PRIZES[k].like)
        self.yours.append((k, body))
        if len(self.yours) > OUT:                        # (the oldest is put away)
            _, old = next(((q, b) for q, b in self.yours if all(s.held is not b for s in self._sides)), self.yours[0])
            self.yours = [(q, b) for q, b in self.yours if b is not old]
            old.remove()

    _sides = property(lambda self: self.world.hands.sides if self.world.hands is not None else ())

    def paint(self):
        def made(model):
            s = Solid()
            model(s)
            return T._thing(s)
        self.models = [made(p.model) for p in PRIZES]
        self.bell = made(lambda s: s.lathe([(0.038, 0.0), (0.036, 0.004), (0.030, 0.020), (0.016, 0.031), (0.0, 0.034)],
                                           ("metal", (0.92, 0.70, 0.24)), 28))
        self.knob = made(lambda s: s.lathe([(0.007, 0.0), (0.007, 0.012), (0.0, 0.014)], T.STEEL, 14))
        self.ring = made(lambda s: s.tube([(0.075 * math.cos(a), 0.0, 0.075 * math.sin(a))
                                           for a in np.linspace(0, 2 * math.pi, 33)], 0.004,
                                          ("lit", (1.0, 0.95, 0.6), 3.0), 8))

    # ------------------------------------------------------------------ how it goes
    def _facing(self, me):
        """The prize that's looked at, or None."""
        eye, ahead = self.own(me.eye), self.back[:3, :3] @ me.ahead
        d = np.array([p.at for p in PRIZES]) - eye
        k = d @ ahead / np.linalg.norm(d, axis=1)
        i = int(np.argmax(k))
        return i if k[i] > 0.955 else None

    def _back(self, i):
        self.here[i].put(self.M @ place(PRIZES[i].at))
        self.here[i].rest()
        self.away[i] = 0.0

    def step(self, dt, me):
        if self.over is not None and self.time - self.over > 2.6:
            self.over = None
        for s in me.sides:
            if s.took in self.here:
                self.pick, self.seen = self.here.index(s.took), self.time
                me.sound("ui_hover", 0.25)
        press = me.sides and me.pushes(self.M @ place(self.BELL + (0, 0.046, 0)), 0.045, 0.045)
        for s in me.sides:                               # (or with what's in the hand, or the fist round it)
            if s.held is not None and np.linalg.norm(self.own(s.held.p) - self.BELL - (0, 0.05, 0)) < 0.11:
                press = True
        if press and not self.down:
            self._ring(me)
        self.down = bool(press)
        if me.game is self and me.tap:
            i = self._facing(me)
            if i is not None and i != self.pick:
                self.pick, self.seen = i, self.time
                me.sound("ui_hover", 0.25)
            elif self.pick is not None:
                self._ring(me)
        for i, b in enumerate(self.here):                # what's been put down somewhere else goes back
            if me.holds(b):
                self.away[i], self.seen = 0.0, self.time if i == self.pick else self.seen
            elif np.linalg.norm(self.own(b.p) - PRIZES[i].at) > 0.05:
                self.away[i] += dt
                if self.away[i] > 2.5:
                    self._back(i)
        if self.pick is not None and self.time - self.seen > SURE:
            self.pick = None
        for k, b in self.yours:
            if b.p[1] < -2.0:
                b.put(self.w(CRATE + UP3 * 0.6))
        self._say(me)

    def _say(self, me):
        if self.over is not None:
            return
        if self.pick is None:
            self.said = self.NAME
            return
        p, have = PRIZES[self.pick], me.purse.tickets
        self.said = f"{p.name}  {p.cost:,}" if int(self.time / 1.6) % 2 == 0 or have < p.cost else "RING THE BELL"
        if have < p.cost and int(self.time / 1.6) % 2:
            self.said = f"{p.cost - have:,} MORE TO GO"

    def _ring(self, me):
        """The bell: what's been picked is bought, if there's enough for it."""
        self.rung = self.time
        me.sound("match_chime", 0.35, 1.25)
        if self.pick is None:
            self._tell("PICK A PRIZE FIRST")
            return
        i, p = self.pick, PRIZES[self.pick]
        if me.purse.tickets < p.cost:
            self._tell(f"{p.cost - me.purse.tickets:,} MORE TO GO")
            me.sound("ui_error", 0.25)
            return
        if p.what == "cube" and self.shelf.read().cube >= prizes.CUBES:
            self._tell("YOURS IS STILL WHOLE")
            return
        if not self.shelf.win(p.what):                   # (it couldn't be kept: then it isn't paid for, either)
            self._tell("TRY AGAIN LATER")
            return
        me.purse.add(-p.cost)
        self.pick = None
        me.sound("quest_complete" if p.cost >= 100000 else "level_up", 0.35)
        for s in me.sides:
            s.hand.buzz(0.6, 0.15)
        if p.what in ("nickel", "cube"):                 # those go with you, wherever you go
            for s in me.sides:
                if s.held is self.here[i]:
                    s.grip.drop()
            self._back(i)
            self._tell("IT'S IN YOUR POCKET")
            return
        mine, self.here[i] = self.here[i], self._new(p, self.w(p.at))
        self.away[i] = 0.0
        self._keep(i, mine)
        if not me.holds(mine):                           # over the counter to you
            mine.put(self.M @ place(p.at * (1, 0, 0) + (0, Y1 + 0.20, 0.02)), self.way((0, 1.2, 1.0)))
        self._tell("IT'S YOURS")

    def _tell(self, said):
        self.said, self.over = said, self.time

    # ------------------------------------------------------------------ seen
    def _pocket(self):
        """What of the two that go with you you have, in words."""
        n, c = self.shelf.nickels, self.shelf.cube
        words = f"{n} NICKEL{'S' if n > 1 else ''}" if n else "", f"CUBE {c} OF {prizes.CUBES}" if c else ""
        return "   ".join(q for q in words if q)

    def rows(self):
        out, turn = [], self.time * 40.0 % 360.0
        for i, (t, b) in enumerate(zip(self.models, self.here)):
            m = b.matrix
            if PRIZES[i].cost >= 100000 and self.away[i] == 0.0 and all(s.held is not b for s in self._sides):
                m = self.M @ place(PRIZES[i].at + (0, 0.02 + 0.008 * math.sin(self.time * 1.7 + i), 0), turn,
                                   0.0 if i == len(PRIZES) - 2 else 24.0)       # (they turn, for all to see)
            out.append((t, m))
        out += [(self.models[k], b.matrix) for k, b in self.yours]
        t = self.time - self.rung
        shake = 5.0 * math.sin(t * 60) * math.exp(-t * 5) if t < 1.2 else 0.0
        m = self.M @ place(self.BELL + (0, 0.014, 0), roll=shake)
        out += [(self.bell, m), (self.knob, m @ place((0, 0.034 - (0.006 if self.down and self._sides else 0.0), 0)))]
        if self.pick is not None:
            p = PRIZES[self.pick].at
            y = Y2 + 0.08 if PRIZES[self.pick].cost >= 100000 else Y2 if p[1] > Y2 else Y1
            out.append((self.ring, self.M @ place((p[0], y + 0.006, p[2]))))
        return out

    def glows(self, glow, back, shade):
        self.signs.draw(glow, back @ self.M @ PLATES[0], self.said, 0.52, 0.062, T.NEON[2], shade)
        if said := self._pocket():
            self.signs.draw(glow, back @ self.M @ PLATES[1], said, 0.52, 0.062, T.NEON[1], shade)


__all__ = ["Counter", "PRIZES"]
