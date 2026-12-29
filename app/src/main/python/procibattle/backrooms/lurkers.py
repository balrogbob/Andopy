"""Who lives in the backrooms: what they're made of, how they move, and what goes on in them.

    k = KINDS["hushabout"]                      # how big and how quick it is, how well it sees and hears, its sounds
    shape = body("hushabout", index)            # corners whose sort is the part they're of (shape.Shape)
    parts = pose("hushabout", t, gait, state)   # a matrix for each part, round where it stands, facing -Z
    one = Lurker(world, "hushabout", x, z, rng, keen=1.0)
    for word, *more in one.step(dt, prey, noises): ...

prey: {"x", "z", "seen": how well it can be seen, 0 to 1, "hidden": in a locker, "beam": whether its torch shines this
way}; noises: [(x, z, how far it carries)]. Words: ("sound", name, how loud), ("state", new), ("caught", ).
They go by what they hear and see, never by where somebody is; and they don't fit through the narrowest gaps.
"""
import math

import numpy as np

from .shape import Shape, place

KINDS = {
    "hushabout": {"name": "the Hushabout", "tall": 2.35, "r": 0.42, "walk": 0.9, "run": 3.3, "hears": 1.0, "sees": 13.0,
                  "wide": 0.1, "still": 0.55, "step": "chair_leg", "every": 0.55, "call": "hum_wrong",
                  "hunt": "paper_tear"},
    "castor": {"name": "Old Castor", "tall": 1.45, "r": 0.50, "walk": 1.0, "run": 3.7, "hears": 1.15, "sees": 11.0,
               "wide": 0.2, "still": 0.25, "step": "castor_squeak", "every": 0.9, "call": "wet_breath",
               "hunt": "castor_rush"},
    "tappet": {"name": "the Tappet", "tall": 0.75, "r": 0.40, "walk": 1.1, "run": 3.6, "hears": 1.6, "sees": 5.0,
               "wide": 0.3, "still": 0.35, "step": "pipe_tap", "every": 0.42, "call": "pipe_knock",
               "hunt": "steam_shriek"},
    "turnkey": {"name": "the Turnkey", "tall": 2.25, "r": 0.40, "walk": 1.15, "run": 3.5, "hears": 0.85, "sees": 19.0,
                "wide": 0.86, "still": 0.2, "step": "iron_step", "every": 0.72, "call": "keys_jangle",
                "hunt": "gate_slam"},
    "clerk": {"name": "the Late Clerk", "tall": 1.75, "r": 0.42, "walk": 1.3, "run": 3.9, "hears": 1.35, "sees": 9.0,
              "wide": 0.3, "still": 0.6, "step": "chair_roll", "every": 1.1, "call": "typing", "hunt": "drawer_slam"},
    "porter": {"name": "the Night Porter", "tall": 1.95, "r": 0.42, "walk": 1.25, "run": 3.2, "hears": 1.2,
               "sees": 15.0,
               "wide": 0.35, "still": 0.15, "step": "trolley_squeak", "every": 1.0, "call": "far_bell",
               "hunt": "brass_cough"},
    "bather": {"name": "the Bather", "tall": 0.5, "r": 0.44, "walk": 0.55, "run": 2.3, "hears": 1.3, "sees": 9.0,
               "wide": 0.0, "still": 1.0, "step": "swim_stroke", "every": 1.7, "call": "reed_sigh",
               "hunt": "pool_splash", "swims": 0.6},
}


# -- what they're made of ---------------------------------------------------------------------------------------------
class _Body(Shape):
    """A shape whose corners know which part they're of: part() starts the next."""

    def part(self):
        self.sort = 0.0 if not self.parts else self.sort + 1.0
        return self

    def limb(self, long, r0, r1, look, tint, sides=8):
        """Hangs down from the part's origin."""
        self.ball((0, 0, 0), r0 * 1.12, look, tint, rows=6, sides=sides)
        return self.tube((0, 0, 0), (0, -long, 0), r0, look, sides, tint, r2=r1)


def _hand(s, y, tint, long=0.16, look="plain"):
    for k in range(4):
        a = (k - 1.5) * 0.22
        s.tube((0.018 * (k - 1.5), y, 0), (0.018 * (k - 1.5) + math.sin(a) * long, y - long * math.cos(a), -0.02),
               0.011, look, 5,
               tint, r2=0.004)


def _hushabout(s):
    paper = "wallpaper" if "wallpaper" in s.index else "cloth"
    wood = (0.20, 0.13, 0.08)
    for _ in range(4):                                   # turned legs, from four different chairs
        s.part().lathe([(0.004, -1.02), (0.030, -0.94), (0.020, -0.80), (0.040, -0.62), (0.024, -0.45), (0.042, -0.20),
                        (0.040, 0.05), (0.0, 0.06)], "plain", 8, tint=wood)
    for k in range(3):                                   # three leaves of a folding screen, papered long ago
        s.part()
        m = place((0, 0.62, 0))
        s.box((0.26, 0, 0), (0.52, 1.28, 0.028), paper, (0.80, 0.78, 0.70), matrix=m)
        for x in (0.0, 0.52):
            s.box((x, 0, 0), (0.035, 1.34, 0.045), "plain", wood, matrix=m)
        for i in range(4):
            s.quad(m[:3, :3] @ (0.06 + 0.1 * i, -0.66, 0.018) + m[:3, 3], (0.07, 0, 0),
                   (0, -0.16 - 0.06 * ((i + k) % 3), 0), paper,
                   (0.7, 0.68, 0.58))
    s.part()                                             # and a dead lamp to look with
    turn = place((0, 0, 0), 0, -math.pi / 2)
    s.lathe([(0.0, -0.06), (0.20, -0.05), (0.21, 0.03), (0.18, 0.05)], "metal", 16, turn, (0.45, 0.42, 0.32))
    s.lathe([(0.18, 0.045), (0.0, 0.06)], "lamp", 16, turn, (0.10, 0.09, 0.05), 0.25)
    s.ball((0, 0, -0.055), 0.035, "lamp", (1.0, 0.72, 0.25), 1.1, rows=6, sides=10)


def _castor(s):
    tarp, wet = (0.085, 0.105, 0.085), (0.05, 0.06, 0.055)
    s.part()                                             # a heap of wet tarpaulin
    for x, y, z, r, q in ((0, 0.42, 0.0, 0.46, (1, 0.72, 1.1)), (0.20, 0.62, 0.14, 0.34, (1, 0.8, 1)),
                          (-0.22, 0.58, 0.10, 0.36, (1, 0.8, 1)),
                          (0.02, 0.36, 0.38, 0.33, (1.1, 0.7, 1)), (0.0, 0.30, -0.33, 0.30, (1.2, 0.7, 1))):
        s.ball((x, y, z), r, "cloth", tarp, squash=q, rows=8, sides=12)
    for k in range(9):
        a = k * 0.7
        s.box((0, 0.24, 0.45), (0.30, 0.34, 0.012), "cloth", wet, matrix=place((0, 0, 0), a))
    for x, z, r in ((0.33, 0.30, 0.07), (-0.34, 0.27, 0.05), (0.30, -0.30, 0.055), (-0.28, -0.33, 0.075),
                    (0.0, 0.46, 0.045)):
        s.tube((x - 0.014, r, z), (x + 0.014, r, z), r, "plain", 10, (0.05, 0.05, 0.05), caps=True)
        s.tube((x, r, z), (x, 0.24, z), 0.012, "metal", 6, (0.4, 0.4, 0.38))
    s.part()                                             # what's under it, when it looks up
    s.ball((0, 0, 0), 0.23, "cloth", tarp, squash=(1, 1.1, 1), rows=8, sides=12)
    s.ball((0, -0.02, -0.12), 0.15, "plain", (0.012, 0.012, 0.012), rows=7, sides=10)
    for x in (-0.05, 0.05):
        s.ball((x, 0.0, -0.265), 0.012, "lamp", (0.75, 0.95, 0.85), 1.6, rows=5, sides=6)
    for _ in range(2):                                   # arms: an umbrella's worth of joints
        s.part().limb(0.62, 0.040, 0.030, "cloth", wet)
        s.part().limb(0.60, 0.032, 0.020, "plain", (0.22, 0.24, 0.22))
        _hand(s, -0.60, (0.26, 0.28, 0.25), 0.22)


def _tappet(s):
    lag = "lagging" if "lagging" in s.index else "metal"
    rust = "rust" if "rust" in s.index else "metal"
    for k in range(4):                                   # four lengths of lagged pipe
        s.part()
        r = (0.15, 0.17, 0.16, 0.12)[k]
        s.tube((0, 0, -0.17), (0, 0, 0.17), r, lag, 12, (0.8, 0.8, 0.8), caps=True)
        s.tube((0, 0, 0.10), (0, 0, 0.13), r + 0.02, rust, 12, caps=True)
    for _ in range(6):                                   # legs of thin pipe, with a knee
        s.part()
        s.tube((0, 0, 0), (0.30, 0.20, 0), 0.020, rust, 6)
        s.ball((0.30, 0.20, 0), 0.032, rust, rows=5, sides=7)
        s.tube((0.30, 0.20, 0), (0.46, -0.34, 0), 0.018, rust, 6, r2=0.010)
    s.part()                                             # and a gauge that has nothing to say
    turn = place((0, 0, 0), 0, -math.pi / 2)
    s.lathe([(0.0, -0.05), (0.13, -0.05), (0.14, 0.02), (0.12, 0.03)], "metal", 16, turn, (0.70, 0.50, 0.22))
    s.lathe([(0.12, 0.022), (0.0, 0.022)], "plain", 16, turn, (0.78, 0.75, 0.64), 0.10)
    s.box((0.02, 0.035, -0.028), (0.008, 0.09, 0.004), "plain", (0.45, 0.03, 0.02), matrix=place((0, 0, 0), 0, 0, -0.5))
    s.ball((0, 0, -0.026), 0.012, "plain", (0.02, 0.02, 0.02), rows=5, sides=8)


def _figure(s, look, tint, leg, torso, wide, hand):
    """Two legs, a trunk, two arms of two lengths: parts 0 to 6."""
    for _ in range(2):
        s.part().limb(leg, 0.075, 0.055, look, tint)
        s.box((0, -leg, -0.05), (0.11, 0.07, 0.27), "plain", (0.02, 0.02, 0.02))
    s.part()
    s.lathe([(0.0, 0.0), (wide * 0.62, 0.0), (wide * 0.55, torso * 0.4), (wide * 0.95, torso * 0.92),
             (wide * 0.4, torso),
             (0.0, torso)], look, 10, np.diag((1.0, 1.0, 0.58, 1.0)), tint)
    for _ in range(2):
        s.part().limb(0.40, 0.058, 0.048, look, tint)
        s.part().limb(0.40, 0.050, 0.040, look, tint)
        _hand(s, -0.40, hand, 0.17)


def _turnkey(s):
    iron = "enamel" if "enamel" in s.index else "metal"
    black = (0.8, 0.8, 0.8) if iron == "enamel" else (0.07, 0.07, 0.075)
    _figure(s, iron, black, 1.02, 0.78, 0.25, (0.10, 0.10, 0.10))
    s.part()                                             # a lamp in a cage
    s.lathe([(0.0, -0.10), (0.07, -0.09), (0.12, 0.0), (0.11, 0.12), (0.0, 0.17)], "lamp", 12, tint=(1.0, 0.72, 0.36),
            glow=2.6)
    for k in range(6):
        a = k * math.pi / 3
        s.pipe([(0.05 * math.sin(a), -0.15, 0.05 * math.cos(a)), (0.155 * math.sin(a), -0.04, 0.155 * math.cos(a)),
                (0.15 * math.sin(a), 0.13, 0.15 * math.cos(a)), (0, 0.21, 0)], 0.009, "metal", 5, (0.12, 0.12, 0.12))
    s.lathe([(0.152, 0.03), (0.152, 0.05)], "metal", 12, tint=(0.12, 0.12, 0.12))
    s.part()                                             # and everybody's keys
    s.pipe([(0.10 * math.sin(k * math.pi / 8), -0.10 + 0.10 * math.cos(k * math.pi / 8), 0) for k in range(17)],
           0.006, "metal", 5,
           (0.5, 0.5, 0.48))
    for k in range(9):
        a = math.pi * (0.55 + 0.9 * k / 8)
        x, y = 0.10 * math.sin(a), -0.10 + 0.10 * math.cos(a)
        s.box((x, y - 0.07, 0.01 * (k % 3 - 1)), (0.014, 0.13, 0.006), "metal",
              ((0.8, 0.58, 0.26), (0.5, 0.5, 0.48))[k % 2])


def _clerk(s):
    grey, dark = (0.16, 0.17, 0.20), (0.04, 0.04, 0.045)
    s.part()                                             # a chair on five wheels
    for k in range(5):
        a = k * 2 * math.pi / 5
        x, z = 0.30 * math.sin(a), 0.30 * math.cos(a)
        s.tube((0, 0.12, 0), (x, 0.09, z), 0.020, "plain", 6, dark)
        s.ball((x, 0.035, z), 0.035, "plain", dark, rows=5, sides=8)
    s.tube((0, 0.10, 0), (0, 0.46, 0), 0.028, "metal", 8, (0.4, 0.4, 0.4))
    s.part()
    s.box((0, 0.0, 0), (0.48, 0.09, 0.46), "cloth", (0.10, 0.13, 0.20))
    s.box((0, 0.46, 0.24), (0.44, 0.52, 0.07), "cloth", (0.10, 0.13, 0.20))
    s.part()                                             # a jacket somebody left on the back of it
    s.lathe([(0.20, 0.0), (0.17, 0.32), (0.27, 0.64), (0.10, 0.74), (0.0, 0.74)], "cloth", 12,
            np.diag((1.0, 1.0, 0.55, 1.0)), grey)
    s.box((0, 0.42, -0.135), (0.07, 0.44, 0.012), "plain", (0.72, 0.70, 0.66))
    s.box((0, 0.44, -0.146), (0.045, 0.36, 0.010), "cloth", (0.35, 0.05, 0.05))
    for _ in range(2):
        s.part().limb(0.46, 0.060, 0.050, "cloth", grey)
        s.part().limb(0.52, 0.050, 0.036, "cloth", grey)
        _hand(s, -0.52, (0.70, 0.66, 0.58), 0.26)
    s.part()                                             # a desk lamp, bent to see
    s.tube((0, -0.14, 0.03), (0, 0.06, 0.05), 0.012, "metal", 6, (0.4, 0.4, 0.4))
    m = place((0, 0.08, 0), 0, -math.pi / 2 - 0.35)
    s.lathe([(0.05, -0.05), (0.06, 0.02), (0.15, 0.15)], "metal", 14, m, (0.10, 0.22, 0.17))
    s.lathe([(0.148, 0.145), (0.058, 0.022), (0.0, 0.02)], "plain", 14, m, (0.75, 0.74, 0.68), 0.05)
    s.ball(m[:3, :3] @ (0, 0.07, 0) + m[:3, 3], 0.040, "lamp", (0.75, 0.95, 1.0), 1.4, rows=6, sides=8)


def _porter(s):
    red, black, brass = (0.36, 0.02, 0.03), (0.025, 0.022, 0.025), (0.80, 0.58, 0.26)
    _figure(s, "cloth", red, 0.88, 0.66, 0.24, (0.75, 0.73, 0.68))
    s.part()                                             # a cap, and nothing under it but a collar
    s.lathe([(0.115, 0.10), (0.125, 0.13), (0.12, 0.21), (0.0, 0.22)], "cloth", 14, tint=red)
    s.lathe([(0.128, 0.115), (0.128, 0.145)], "metal", 14, tint=brass)
    s.box((0, 0.105, -0.14), (0.19, 0.012, 0.09), "plain", black)
    s.lathe([(0.085, -0.10), (0.095, -0.03), (0.080, -0.03), (0.0, -0.09)], "cloth", 12, tint=(0.70, 0.68, 0.62))
    for x in (-0.035, 0.035):
        s.ball((x, 0.055, -0.05), 0.009, "lamp", (1.0, 0.80, 0.45), 2.4, rows=5, sides=6)
    s.part()                                             # his trolley: two hoops of brass, and luggage
    s.box((0, 0.20, 0), (0.62, 0.05, 1.05), "cloth", (0.20, 0.02, 0.03))
    for x in (-0.25, 0.25):
        for z in (-0.42, 0.42):
            s.tube((x - 0.015, 0.09, z), (x + 0.015, 0.09, z), 0.09, "plain", 12, black, caps=True)
    for z in (-0.48, 0.48):
        s.pipe([(-0.27, 0.2, z), (-0.27, 1.35, z), (-0.14, 1.60, z), (0.14, 1.60, z), (0.27, 1.35, z),
                (0.27, 0.2, z)], 0.016, "metal", 7,
               brass)
    s.tube((0, 1.60, -0.48), (0, 1.60, 0.48), 0.016, "metal", 7, brass)
    for (x, y, z), size, tint in (((0.02, 0.36, 0.20), (0.46, 0.27, 0.40), (0.16, 0.08, 0.04)),
                                  ((-0.04, 0.34, -0.26), (0.40, 0.23, 0.36), (0.05, 0.08, 0.06)),
                                  ((0.03, 0.57, 0.16), (0.38, 0.15, 0.32), (0.22, 0.15, 0.08))):
        s.box((x, y, z), size, "cloth", tint)
        s.box((x, y, z - size[2] / 2 - 0.008), (0.09, 0.03, 0.02), "metal", brass)


def _bather(s):
    """A toy, for as long as one looks at what's above the water."""
    n, pale, red = 20, (0.86, 0.80, 0.68), (0.62, 0.17, 0.13)
    s.part()                                             # a swimming ring
    ring = [(0.36 * math.sin(k * 2 * math.pi / n), 0.02, 0.36 * math.cos(k * 2 * math.pi / n)) for k in range(n + 1)]
    for k in range(n):
        s.tube(ring[k], ring[k + 1], 0.115, "plain", 9, (pale, red)[k // 5 % 2])
    s.part()                                             # a rubber cap with goggles on, and nobody
    s.ball((0, 0.10, 0), 0.135, "plain", (0.80, 0.84, 0.80), squash=(0.92, 1.1, 1.05), rows=9, sides=14)
    s.tube((0, 0.085, 0.0), (0, 0.105, 0.0), 0.139, "plain", 14, (0.03, 0.03, 0.03))
    for x in (-0.050, 0.050):
        m = place((x, 0.095, -0.118), 0, -math.pi / 2)
        s.lathe([(0.040, 0.0), (0.042, 0.026), (0.030, 0.032)], "plain", 12, m, (0.02, 0.02, 0.02))
        s.lathe([(0.030, 0.024), (0.0, 0.024)], "lamp", 12, m, (0.20, 0.95, 0.80), 1.0)
    # and what hangs down from it, which is longer than it should be
    for k in range(5):
        s.part()
        for j in range(5):
            r = 0.034 - 0.005 * j
            s.tube((0, -0.42 * j, 0), (0, -0.42 * (j + 1), 0), r, "cloth", 7, (0.10, 0.17, 0.13), r2=r - 0.005)
        _hand(s, -2.08, (0.42, 0.52, 0.44), 0.30)


BODIES = {"bather": _bather, "hushabout": _hushabout, "castor": _castor, "tappet": _tappet, "turnkey": _turnkey,
          "clerk": _clerk,
          "porter": _porter}


def body(kind, index):
    """See the module's doc."""
    s = _Body(index)
    BODIES[kind](s)
    return s


def _walk(gait, k, leg, torso, wide, run, reach, sway):
    """The seven parts of _figure, walking. gait: how far it has walked, in steps of pi."""
    swing = 0.55 * k
    up = leg + 0.03 + 0.025 * math.cos(2 * gait) * k
    base = place((0.02 * math.sin(gait) * k, up, 0), 0.0, -0.10 * k - 0.16 * run, sway)
    out = [place((side * wide * 0.45, up, 0), 0, side * swing * math.sin(gait)) for side in (-1, 1)]
    out.append(base)
    for side in (-1, 1):
        a = side * swing * 0.7 * math.sin(gait + math.pi) * (1 - reach)
        top = base @ place((side * wide * 0.98, torso * 0.88, 0), 0, a + 1.25 * reach, side * 0.10)
        out += [top, top @ place((0, -0.40, 0), 0, 0.22 + 0.25 * reach)]
    return out, base


def pose(kind, t, gait=0.0, state="drift", k=1.0):
    """See the module's doc. k: how much it's moving, 0 to 1; gait: how far it has gone, in metres."""
    hunt = state == "hunt"
    if kind == "hushabout":
        g = gait * 5.2
        sway = 0.02 * math.sin(t * 0.7) + 0.05 * math.sin(g) * k
        lean = -0.10 * k - (0.20 if hunt else 0.0)
        base = place((0, 1.02, 0), 0, lean, sway)
        out = []
        for i, (x, z) in enumerate(((-0.30, -0.20), (0.30, -0.20), (-0.30, 0.22), (0.30, 0.22))):
            a = g + (0, math.pi, math.pi, 0)[i]
            out.append(place((x, 1.02 + 0.07 * max(0.0, math.sin(a)) * k, z), 0, 0.42 * math.cos(a) * k,
                             0.05 * (1 if x < 0 else -1)))
        fold = 0.55 + (0.35 if hunt else 0.0) + 0.05 * math.sin(t * 1.1)
        mid = base @ place((-0.26, 0.0, 0.05))
        out.append(mid)
        out.append(base @ place((-0.26, 0.0, 0.05), math.pi + fold))
        out.append(base @ place((0.26, 0.0, 0.05), -fold))
        out.append(base @ place((0, 1.16 + 0.03 * math.sin(t * 0.9), -0.16), 0.35 * math.sin(t * 0.45) * (1 - k), -0.12,
                                0.25 * math.sin(t * 0.31)))
        return out
    if kind == "castor":
        g, reach = gait * 3.4, 1.0 if hunt else 0.0
        shake = 0.02 * math.sin(gait * 21) * k
        out = [place((0, 0.015 * math.sin(t * 1.7), 0), 0.10 * math.sin(g) * k, 0, shake),
               place((0, 0.98 + 0.05 * math.sin(t * 1.7) + 0.16 * reach, -0.20), 0.4 * math.sin(t * 0.6) * (1 - k),
                     -0.05)]
        for side in (-1, 1):
            a = g + (math.pi if side > 0 else 0)
            top = place((side * 0.36, 0.86 + 0.1 * reach, -0.14), side * -0.2,
                        0.75 + 0.45 * math.sin(a) * k + 0.45 * reach, side * 0.35)
            out += [top, top @ place((0, -0.62, 0), 0, 0.15 + 0.5 * max(0.0, math.cos(a)) * k, 0)]
        return out
    if kind == "tappet":
        g, out, spine = gait * 9.0, [], []
        for i in range(4):
            z = -0.52 + 0.35 * i
            spine.append((0.05 * math.sin(g * 0.5 - i * 0.9) * k,
                          0.40 + 0.03 * math.sin(t * 2 + i) + (0.16 if hunt and i == 0 else 0), z))
        for i in range(4):
            a, b = spine[max(0, i - 1)], spine[min(3, i + 1)]
            out.append(place(spine[i], math.atan2(b[0] - a[0], b[2] - a[2]), -math.atan2(b[1] - a[1], b[2] - a[2])))
        for i in range(6):
            side, row = (-1 if i % 2 else 1), i // 2
            a = g + math.pi * ((row + i % 2) % 2)
            m = place((side * 0.12, 0.38 + 0.05 * max(0.0, math.sin(a)) * k, -0.42 + 0.36 * row),
                      0.45 * math.cos(a) * k * side)
            out.append(m if side > 0 else m @ place((0, 0, 0), math.pi))
        out.append(out[0] @ place((0, 0.02, -0.22), 0.5 * math.sin(t * 0.8) * (1 - k), 0.25 if hunt else 0.1))
        return out
    if kind == "turnkey":
        out, base = _walk(gait * 2.1, k, 1.02, 0.78, 0.25, hunt, 0.9 if hunt else 0.0, 0.0)
        head = base @ place((0, 0.95, -0.03), (0.0 if hunt else 0.75 * math.sin(t * 0.55)), 0.14 if not hunt else 0.0)
        return out + [head, base @ place((0.24, 0.02, 0.02), 0, 0.25 * math.sin(gait * 4.2) * k)]
    if kind == "clerk":
        roll = place((0, 0, 0), gait * 0.9)
        lean = -0.12 - 0.30 * hunt
        seat = place((0, 0.50, 0), 0.12 * math.sin(t * 0.8) * (1 - k), 0.05 * k)
        trunk = seat @ place((0, 0.05, 0.04), 0, lean + 0.03 * math.sin(t * 1.3))
        out = [roll, seat, trunk]
        for side in (-1, 1):
            tap = 0.10 * math.sin(t * 13 + side) * (1 - k)
            a = gait * 3.0 + (math.pi if side > 0 else 0)
            pull = 0.55 * math.sin(a) * k
            top = trunk @ place((side * 0.27, 0.60, 0), side * -0.1, 0.55 + pull + 0.75 * hunt, side * 0.22)
            out += [top, top @ place((0, -0.46, 0), 0, 0.75 + tap - 0.35 * pull - 0.5 * hunt)]
        return out + [trunk @ place((0, 0.88, -0.02), 0.5 * math.sin(t * 0.9) * (1 - k), 0.1 - lean)]
    if kind == "porter":
        out, base = _walk(gait * 2.4, k, 0.88, 0.66, 0.24, hunt * 0.5, 0.62, 0.0)
        return out + [base @ place((0, 0.77 + 0.02 * math.sin(t * 1.1), 0), 0.25 * math.sin(t * 0.5) * (1 - k), 0.12),
                      place((0, 0, -0.98))]
    if kind == "bather":
        bob = place((0, 0.03 * math.sin(t * 1.3), 0), 0.25 * math.sin(t * 0.21), 0.05 * math.sin(t * 1.1) - 0.10 * hunt,
                    0.05 * math.sin(t * 0.9))
        out = [bob, bob @ place((0, 0.06 + 0.05 * hunt, 0), 0.5 * math.sin(t * 0.33) * (1 - k), 0.12 * hunt)]
        for i in range(5):
            a = (i + 0.5) * 2 * math.pi / 5
            sway = 0.16 * math.sin(t * 0.8 + i * 1.7)
            reach = 1.05 if hunt and i in (1, 2, 3) else 0.0
            back = -0.55 * k * (1 - 0.5 * hunt)          # (they trail behind it, until they don't)
            out.append(bob @ place((0.20 * math.sin(a), -0.05, 0.20 * math.cos(a)), 0.0, back + sway + reach * 1.25,
                                   0.7 * sway - 0.12 * math.sin(a)))
        return out
    raise ValueError(f"no lurker {kind!r}")


# -- what goes on in them ---------------------------------------------------------------------------------------------
class Lurker:
    """See the module's doc. States: drift (about its business), listen (heard something), seek (goes to look), hunt
    (has seen somebody) and lost (looks about where they last were)."""

    def __init__(self, world, kind, x, z, rng, keen=1.0):
        self.heard, self.yaw_to = None, 0.0
        self.world, self.kind, self.k, self.rng = world, kind, KINDS[kind], rng
        self.x, self.z, self.yaw, self.keen = float(x), float(z), rng.uniform(0, 6.28), float(keen)
        self.state, self.wait, self.goal, self.way = "drift", rng.uniform(0, 3), None, []
        self.speed = self.gait = self.sure = self.since = 0.0
        self.think, self.call, self.trod = 0.0, rng.uniform(2, 9), 0.0
        self.t = rng.uniform(0, 50)
        self.stun = 0.0

    @property
    def floor(self):
        """How high what it's on is: the water, for one that swims."""
        return self.world.level.water if self.swims else self.world.floor(self.x, self.z)

    @property
    def swims(self):
        """How deep the water has to be for it, if it can't leave it."""
        return self.k.get("swims", 0.0) if self.world.level.water is not None else 0.0

    def matrix(self):
        return place((self.x, self.floor, self.z), self.yaw)

    def parts(self):
        return pose(self.kind, self.t, self.gait, self.state, min(1.0, self.speed / max(0.1, self.k["walk"])))

    def sees(self, prey):
        """How plainly it sees somebody, 0 to 1."""
        if prey.get("hidden"):
            return 0.0
        dx, dz = prey["x"] - self.x, prey["z"] - self.z
        far = math.hypot(dx, dz)
        reach = self.k["sees"] * (0.75 + 0.25 * self.keen) * (0.35 + 0.65 * prey["seen"])
        reach *= 1.35 if self.state == "hunt" else 1.0
        if far > reach:
            return 0.0
        ahead = (-math.sin(self.yaw) * dx - math.cos(self.yaw) * dz) / max(far, 1e-6)
        if ahead < self.k["wide"] and far > 1.3:
            return 0.0
        if not self.world.clear(self.x, self.z, prey["x"], prey["z"]):
            return 0.0
        return (1 - far / reach) ** 0.5 * (0.4 + 0.6 * prey["seen"])

    def become(self, state, out):
        if state != self.state:
            self.state, self.since = state, 0.0
            out.append(("state", state))
            if state == "hunt":
                out.append(("sound", self.k["hunt"], 1.0))

    def go(self, to):
        self.goal, self.way, self.think = to, [], 0.0

    def step(self, dt, prey, noises=()):
        """See the module's doc."""
        out, k = [], self.k
        self.t += dt
        self.since += dt
        self.stun = max(0.0, self.stun - dt)
        far = math.hypot(prey["x"] - self.x, prey["z"] - self.z)
        seen = self.sees(prey)
        self.sure = min(1.0, self.sure + seen * dt * 2.6 * self.keen) if seen else max(0.0, self.sure - dt * 0.35)
        heard = None
        for x, z, carry in noises:
            d = math.hypot(x - self.x, z - self.z)
            if d < carry * k["hears"] * (0.8 + 0.2 * self.keen) * (1.0 if self.world.clear(self.x, self.z, x, z)
                                                                   else 0.65):
                if heard is None or d < heard[2]:
                    heard = (x, z, d)
        if self.sure > 0.55 and seen:
            self.become("hunt", out)
            if self.goal is None or math.hypot(self.goal[0] - prey["x"], self.goal[1] - prey["z"]) > 0.6:
                self.go((prey["x"], prey["z"]))
        elif self.state == "hunt":
            if not seen and self.goal is None:
                self.become("lost", out)
                self.wait = 2.0
        elif heard is not None and self.state != "seek":
            if self.state in ("drift", "lost"):
                self.become("listen", out)
                self.wait = max(0.25, 1.1 - 0.4 * self.keen)
                self.heard = heard[:2]
                self.yaw_to = math.atan2(self.x - heard[0], self.z - heard[1])
            else:
                self.heard = heard[:2]
        elif heard is not None and self.goal is not None:
            self.go(heard[:2])
        if self.state == "listen":
            self.yaw = _turned(self.yaw, self.yaw_to, dt * 3.0)
            self.wait -= dt
            if self.wait <= 0:
                self.become("seek", out)
                self.go(self.heard)
        elif self.goal is None:
            self.wait -= dt
            if self.wait <= 0:
                if self.state in ("seek", "lost") and self.since > (9.0 if self.state == "lost" else 3.0):
                    self.become("drift", out)
                elif self.state == "seek":
                    self.become("lost", out)
                self._wander(4.0 if self.state != "drift" else 13.0)
        want = 0.0
        if self.goal is not None and self.state != "listen" and not self.stun:
            fast = k["walk"] * (1.5 if self.state == "seek" else 1.0)
            want = k["run"] * (0.82 + 0.18 * self.keen) if self.state == "hunt" else fast
        self.speed += (want - self.speed) * min(1.0, dt * (3.0 if want > self.speed else 6.0))
        if self.goal is not None and self.state != "listen":
            self._move(dt)
        for name, at in (("trod", "step"), ("call", "call")):
            setattr(self, name, getattr(self, name) - dt * (max(0.15, self.speed) if name == "trod" else 1.0))
            if getattr(self, name) <= 0:
                if name == "call" or self.speed > 0.2:
                    out.append(("sound", k[at], 0.75 if name == "trod" else 0.9))
                self.trod, self.call = (k["every"], self.call) if name == "trod" else (self.trod,
                                                                                       self.rng.uniform(5, 14))
        if self.state == "hunt" and far < k["r"] + 0.42 and not prey.get("hidden") and not self.stun:
            out.append(("caught", ))
        return out

    def _wander(self, far):
        for _ in range(6):
            a, d = self.rng.uniform(0, 6.28), self.rng.uniform(0.35, 1.0) * far
            to = (self.x + math.cos(a) * d, self.z + math.sin(a) * d)
            if not self.world.solid(*to) and self.world.depth(*to) >= self.swims:
                self.go(to)
                break
        self.wait = self.rng.uniform(0.5, 7.0) * self.k["still"] * 2

    def _move(self, dt):
        self.think -= dt
        if self.think <= 0:
            self.think = 0.45 if self.state == "hunt" else 1.5
            self.way = self.world.path((self.x, self.z), self.goal, 2, 1500, deep=self.swims)
            if not self.way and math.hypot(self.goal[0] - self.x, self.goal[1] - self.z) > 0.9:
                self.goal = None
                return
        while self.way and math.hypot(self.way[0][0] - self.x, self.way[0][1] - self.z) < 0.35:
            self.way.pop(0)
        to = self.way[0] if self.way else self.goal
        if len(self.way) > 2 and not self.swims and self.world.clear(
                self.x, self.z, *self.way[2], low=True):
            to = self.way[2]
        dx, dz = to[0] - self.x, to[1] - self.z
        d = math.hypot(dx, dz)
        if d < 0.25 and not self.way:
            self.goal = None
            self.wait = max(self.wait, 0.4)
            return
        self.yaw = _turned(self.yaw, math.atan2(-dx, -dz), dt * (4.5 if self.state == "hunt" else 2.6))
        s = min(d, self.speed * dt)
        x, z = self.world.push(self.x + dx / max(d, 1e-6) * s, self.z + dz / max(d, 1e-6) * s, min(0.29, self.k["r"]))
        if self.world.depth(x, z) < self.swims:          # (not out of the deep)
            self.way, self.think = [], 0.0
            return
        gone = math.hypot(x - self.x, z - self.z)
        self.gait += gone
        self.x, self.z = x, z

    def beam(self):
        """Where the Turnkey's light comes from and goes: (at, which way), or None."""
        if self.kind != "turnkey":
            return None
        m = self.matrix() @ self.parts()[7]
        way = -m[:3, 2]
        way = way + np.array((0.0, -0.22, 0.0))
        return m[:3, 3] + way * 0.2, way / np.linalg.norm(way)


def _turned(a, b, most):
    d = (b - a + math.pi) % (2 * math.pi) - math.pi
    return a + max(-most, min(most, d))
