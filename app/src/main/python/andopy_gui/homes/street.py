"""The street that players' homes are on: a level of the backrooms with houses on both sides, and no end either way. The
houses are all buildings (procibattle.joinery), each by its number and always the same; some plots have nothing on them,
and can be built on. Nobody's home.

    n = plot_at(x, z)                         # the plot a place is on, or None: on the road. Even ones face +z
    base(n)                                   # a 4x4 matrix: from a plot's own axes to the street's
    kind(n)                                   # "home" (number 0), "empty" or "house"
    house(n)                                  # a Building: the one that's there
    front(n)                                  # and what's before it: its drive, its hedge, a mailbox, a lamp post

A plot's own axes: the middle of where a house goes, +z out to the road, +Y up. Metres.
"""
import math

import numpy as np

from procibattle.joinery import Building

WIDE, BACK = 21.0, -13.0                                 # of a plot; and how far behind its house it goes
LAWN, WALK, VERGE, KERB = 11.0, 12.8, 14.6, 14.8         # where, from the house on: the pavement begins, ends...
ROAD, LOW = 8.4, 0.13                                    # how wide it is, and how far under the pavement
ACROSS = 2 * KERB + ROAD                                 # from the middle of one row's houses to the other's
PAINTS = ((0.93, 0.50, 0.42), (0.55, 0.83, 0.62), (0.96, 0.82, 0.36), (0.46, 0.72, 0.88), (0.95, 0.62, 0.72),
          (0.95, 0.68, 0.36), (0.72, 0.62, 0.88), (0.62, 0.86, 0.82), (0.95, 0.90, 0.70))
ROOFS = ((0.34, 0.29, 0.27), (0.45, 0.42, 0.40), (0.42, 0.22, 0.18), (0.26, 0.29, 0.34), (0.50, 0.40, 0.32))
DOORS = ((0.10, 0.40, 0.42), (0.55, 0.12, 0.12), (0.14, 0.20, 0.40), (0.90, 0.86, 0.78), (0.20, 0.32, 0.18))


def base(n):
    m = np.eye(4)
    if n % 2:
        m[0, 0] = m[2, 2] = -1.0
        m[2, 3] = ACROSS
    m[0, 3] = (n // 2) * WIDE
    return m


def plot_at(x, z):
    k = math.floor(x / WIDE + 0.5)
    if z < KERB:
        return 2 * k
    return 2 * k + 1 if z > KERB + ROAD else None


def near(x, far):
    """The plots with their middle within so far along the street, the nearest first."""
    lo, hi = math.ceil((x - far) / WIDE), math.floor((x + far) / WIDE)
    return sorted((2 * k + s for k in range(lo, hi + 1) for s in (0, 1)), key=lambda n: abs(n // 2 * WIDE - x))


def _rng(n, what=0):
    return np.random.default_rng([abs(n), n < 0, 91, what])


def kind(n):
    if n == 0:
        return "home"
    if n in (1, 2, -2, 3):                               # (yours has neighbours; and there's room for a second)
        return "empty" if n == 3 else "house"
    return "empty" if _rng(n).random() < 0.16 else "house"


def _tint(c, k):
    return tuple(round(max(0.0, min(1.0, v * k)), 4) for v in c)


def _colours(rng, n):
    wall = PAINTS[(n * 5 + int(rng.integers(3))) % len(PAINTS)]
    return {"wall": ("boards" if rng.random() < 0.6 else "paint", _tint(wall, rng.uniform(0.9, 1.03))),
            "foot": ("brick", (0.55, 0.28, 0.21)) if rng.random() < 0.5 else ("concrete", (0.80, 0.78, 0.74)),
            "trim": ("paint", (0.90, 0.89, 0.85)), "roof": ("shingles", ROOFS[int(rng.integers(len(ROOFS)))]),
            "door": ("paint", DOORS[int(rng.integers(len(DOORS)))]), "glass": ("glass", (0.30, 0.42, 0.50)),
            "garage": ("paint", _tint(wall, 1.12)), "mark": ("paint", _tint(wall, 0.55)),
            "inside": ("paint", (0.80, 0.77, 0.68)), "boards": ("boards", (0.55, 0.42, 0.28)),
            "chimney": ("brick", (0.52, 0.25, 0.18)), "lamp": ("lit", (1.0, 0.78, 0.46), 3.0)}


class _House:
    """What they're put together from."""

    def __init__(self, n):
        self.rng = _rng(n, 1)
        self.b = Building(f"number {abs(n) * 2 + 101}", _colours(self.rng, n))

    def block(self, x, z, w, d, high, foot=0.75, up=0.0):
        """Four walls and what's under them: a foot of brick to the sills, and boards over it."""
        b = self.b
        if not up:
            b.floor((x, 0, z), (w + 0.12, 0.2, d + 0.12), "foot")
        b.floor((x, 0.2 + up, z), (w - 0.1, 0.03, d - 0.1), "boards")
        corners = [(x - w / 2, z - d / 2), (x + w / 2, z - d / 2), (x + w / 2, z + d / 2), (x - w / 2, z + d / 2)]
        if foot and not up:
            b.walls(corners, foot, 0.24, "foot", base=0.2)
            b.walls(corners, high - foot, 0.2, "wall", base=0.2 + foot)
        else:
            b.walls(corners, high, 0.2, "wall", base=0.2 + up)

    def window(self, x, y, z, w=1.3, h=1.25, turn=0.0, **more):
        self.b.window((x, y, z), (w, h, 0.26), "glass", "trim", turn=turn, **more)

    def door(self, x, z, turn=0.0, porch=True):
        b = self.b
        s = math.sin(math.radians(turn)), math.cos(math.radians(turn))
        b.door((x, 0.2, z), (1.0, 2.1, 0.26), "door", "trim", turn=turn, kind="panelled" if self.rng.random() < 0.7 else
               "glazed")
        if porch:
            b.box((x + s[0] * 0.6, 0, z + s[1] * 0.6), (1.7, 0.18, 1.0), "foot", turn=turn)
            b.box((x + s[0] * 1.3, 0, z + s[1] * 1.3), (1.7, 0.09, 0.5), "foot", turn=turn)

    def gable(self, x, y, z, w, d, high, turn=0.0, **more):
        self.b.roof((x, y, z), (w, high, d), "roof", "wall", kind=more.pop("kind", "gable"), turn=turn,
                    **{"over": 0.45, **more})

    def garage(self, x, z, w, d, front):
        """It sticks out to the road, with a wide door of panels that nobody opens."""
        b, y = self.b, 2.6
        self.block(x, z, w, d, y - 0.2, 0.0)
        self.gable(x, y, z, d, w, w * 0.30, 90.0)
        dw, zf = w - 1.1, z + d / 2 + 0.09
        b.box((x, 0.2, zf), (dw + 0.24, 2.17, 0.06), "trim")
        style = int(self.rng.integers(3))
        for r in range(4):
            b.box((x, 0.22 + r * 0.515, zf + 0.04), (dw, 0.495, 0.05), "garage")
        for e in (-1, 1):
            if style == 0:                               # (two tall lozenges, a fan of bars, or little panes)
                b.box((x + e * dw / 4, 0.75, zf + 0.08), (0.5, 0.5, 0.02), "mark", turn=(0, 0, 45), scale=(1, 1.7, 1))
            elif style == 1:
                for k in range(4):
                    b.box((x + e * dw / 4 + (k - 1.5) * 0.22, 0.75, zf + 0.075), (0.06, 1.0, 0.02), "mark")
            else:
                b.box((x + e * dw / 4, 1.85, zf + 0.075), (dw * 0.36, 0.26, 0.02), "mark")
        return front

    def chimney(self, x, z, top):
        self.b.box((x, 0, z), (0.75, top, 0.55), "chimney")
        self.b.box((x, top, z), (0.9, 0.12, 0.7), "foot")

    def dormer(self, x, y, z):
        """A little window that looks out of the roof."""
        b = self.b
        b.box((x, y, z - 0.8), (1.15, 1.15, 1.9), "wall")
        self.gable(x, y + 1.15, z - 0.8, 1.9, 1.15, 0.5, 90.0, over=0.16, thick=0.08)
        b.box((x, y + 0.18, z + 0.15), (0.78, 0.86, 0.04), "trim")
        b.box((x, y + 0.24, z + 0.16), (0.66, 0.74, 0.05), "glass")

    def light(self, x, y, z):
        self.b.ball((x, y, z), (0.2, 0.2, 0.2), "lamp", sides=10)


def _ranch(h, r, e):
    """One storey, long and low, its garage before it."""
    w, d = r.uniform(11.0, 12.6), 7.0
    h.block(0, -0.5, w, d, 2.6)
    if r.random() < 0.5:
        h.gable(0, 2.8, -0.5, w, d, 1.9)
    else:
        h.gable(0, 2.8, -0.5, w, d, 1.8, kind="hip")
    gx = e * (w / 2 - 2.6)
    h.garage(gx, 5.0, 5.0, 4.2, 7.1)
    h.door(gx - e * 3.7, 3.0)
    h.light(gx - e * 2.95, 2.2, 3.22)
    for x in (-e * (w / 2 - 1.5), -e * (w / 2 - 3.4)):
        h.window(x, 1.0, 3.0)
    for x in (-3.5, 0.0, 3.5):
        h.window(x, 1.0, -4.0, turn=180.0)
    h.window(-e * w / 2, 1.0, -0.5, turn=-e * 90.0)
    h.b.wall((e * 0.6, 0.2, -0.5), (d - 0.2, 2.6, 0.12), "inside", turn=90)
    h.b.door((e * 0.6, 0.2, 0.8), (0.9, 2.05, 0.12), "trim", "trim", turn=90)
    return gx


def _cape(h, r, e):
    """A steep roof with little windows in it, over a neat front."""
    w, d = r.uniform(9.6, 10.6), 7.4
    h.block(0, -0.4, w, d, 2.6)
    h.gable(0, 2.8, -0.4, w, d, 3.9)
    h.door(0, 3.3)
    h.gable(0, 2.55, 3.95, 1.5, 2.3, 0.8, 90.0, over=0.2)
    for x in (-1.0, 1.0):
        h.b.column((x, 0.0, 4.55), (0.15, 2.55, 0.15), "trim")
    for x in (-3.6, -2.0, 2.0, 3.6):
        h.window(x, 1.0, 3.3, 0.95, 1.35)
        h.window(x, 1.0, -4.1, 0.95, 1.35, turn=180.0)
    for x in (-w * 0.27, w * 0.27):
        h.dormer(x, 3.7, 2.35)
    h.chimney(-e * (w / 2 + 0.42), -0.6, 7.6)
    h.b.wall((1.6, 0.2, -0.4), (d - 0.2, 2.6, 0.12), "inside", turn=90)
    h.b.door((1.6, 0.2, 1.2), (0.9, 2.05, 0.12), "trim", "trim", turn=90)
    return e * (w / 2 + 2.6)


def _porch(h, r, e):
    """Two storeys, its gable to the road, and a porch right across."""
    b, w, d, y = h.b, 7.4, 8.0, 0.2
    h.block(0, -1.0, w, d, 2.7, 0.0)
    h.block(0, -1.0, w, d, 2.6, up=2.7)
    h.gable(0, 5.5, -1.0, d, w, 3.3, 90.0)
    b.floor((0, 0, 4.1), (w, 0.2, 2.2), "boards")
    b.roof((0, 2.72, 4.05), (w, 0.55, 2.3), "roof", "wall", kind="shed", over=0.2, turn=180, thick=0.1)
    for x in (-w / 2 + 0.2, -1.3, 1.3, w / 2 - 0.2):
        b.column((x, y, 5.0), (0.16, 2.56, 0.16), "trim")
    for s in (-1, 1):
        b.rail((s * (w / 4 + 0.6), y, 5.0), (w / 2 - 1.55, 0.85, 0.07), "trim")
        b.rail((s * (w / 2 - 0.1), y, 4.0), (1.8, 0.85, 0.07), "trim", turn=90)
    b.box((0, 0, 5.45), (2.3, 0.1, 0.5), "boards")
    h.door(e * 1.6, 3.0, porch=False)
    h.light(e * 0.8, 2.25, 3.2)
    h.window(-e * 1.5, 0.9, 3.0, 1.9, 1.5, panes=(3, 2))
    h.window(0, 3.7, 3.0, 2.2, 1.4, panes=(3, 2))
    b.window((0, 6.5, 2.9), (0.8, 1.0, 0.5), "glass", "trim")
    for s in (-1, 1):
        for z in (-3.0, 0.8):
            h.window(s * w / 2, 1.0, z, 1.0, 1.3, turn=s * 90.0)
            h.window(s * w / 2, 3.7, z, 1.0, 1.3, turn=s * 90.0)
    b.box((-e * 3.05, 2.88, -2.2), (0.95, 0.08, 3.3), how="cut")
    b.stairs((-e * 3.05, 0.23, -2.2), (0.9, 2.67, 3.6), "boards", steps=14, turn=0)
    b.box((-e * 3.05, 2.85, -2.2), (0.95, 0.1, 3.3), how="cut")
    return e * (w / 2 + 2.6)


def _turret(h, r, e):
    """Tall and grand once, with a tower at one corner and a porch that goes round it."""
    b, w, d = h.b, 9.0, 8.0
    h.block(0, -1.0, w, d, 2.9, 0.0)
    h.block(0, -1.0, w, d, 2.7, up=2.9)
    h.gable(0, 5.8, -1.0, w, d, 2.9, kind="hip")
    tx, tz = e * (w / 2 - 0.8), 2.6
    b.prism((tx, 0, tz), (3.9, 6.6, 3.9), "wall", sides=8, turn=22.5)
    b.prism((tx, 0.23, tz), (3.5, 6.2, 3.5), sides=8, turn=22.5, how="cut")
    b.prism((tx, 0, tz), (3.8, 0.23, 3.8), "boards", sides=8, turn=22.5)
    b.prism((tx, 3.0, tz), (3.6, 0.12, 3.6), "boards", sides=8, turn=22.5)
    b.pyramid((tx, 6.6, tz), (4.9, 3.3, 4.9), "roof", sides=8, turn=22.5)
    for a in (-45, 0, 45):
        s, c = math.sin(math.radians(a)), math.cos(math.radians(a))
        b.window((tx + s * 1.72, 3.75, tz + c * 1.72), (0.95, 1.7, 0.4), "glass", "trim", turn=a)
    px, pw = -e * 1.5, w - 3.0
    b.floor((px, 0, 4.3), (pw, 0.2, 2.6), "boards")
    b.roof((px, 2.8, 4.25), (pw, 0.55, 2.7), "roof", "wall", kind="shed", over=0.2, turn=180, thick=0.1)
    for k in range(4):
        b.column((px + (k / 3 - 0.5) * (pw - 0.3), 0.2, 5.4), (0.18, 2.64, 0.18), "trim")
    b.rail((px - e * pw / 3, 0.2, 5.4), (pw / 3 - 0.3, 0.85, 0.07), "trim")
    b.box((px, 0, 5.85), (1.9, 0.1, 0.5), "boards")
    h.door(px, 3.0, porch=False)
    h.light(px + e * 0.8, 2.25, 3.2)
    h.window(px - e * 2.0, 0.95, 3.0, 1.1, 1.5)
    for x in (-e * 3.2, -e * 0.4):
        h.window(x, 3.95, 3.0, 1.1, 1.5)
    for y in (0.95, 3.95):
        h.window(-e * w / 2, y, -1.0, 1.1, 1.5, turn=-e * 90.0)
        for x in (-2.6, 2.6):
            h.window(x, y, -5.0, 1.1, 1.5, turn=180.0)
    h.chimney(-e * 2.0, -3.6, 9.3)
    return -e * (w / 2 + 2.2)


STYLES = (_ranch, _cape, _porch, _turret)


def _way(n):
    """(which style a plot's house is, and which side its drive's on)."""
    r = _rng(n)
    r.random()
    k = int(r.choice(4, p=(0.44, 0.26, 0.20, 0.10)))
    return {1: 3, 2: 0, -2: 1}.get(n, k), 1 if r.random() < 0.5 else -1


def house(n):
    k, e = _way(n)
    h = _House(n)
    h.drive = STYLES[k](h, h.rng, e)
    h.b.drive = h.drive
    return h.b


def front(n, drive=None):
    """drive: where along the plot it is, if there's a house for one to go to."""
    r = _rng(n, 2)
    b = Building("front", {
        "path": ("concrete", (0.74, 0.70, 0.66)), "hedge": ("plant", (0.13, 0.30, 0.10)),
        "wood": ("paint", (0.92, 0.91, 0.88)), "post": ("concrete", (0.66, 0.65, 0.62)),
        "box": ("paint", (0.86, 0.85, 0.80)), "flag": ("paint", (0.75, 0.12, 0.10)),
        "hydrant": ("paint", (0.82, 0.22, 0.13)), "lamp": ("lit", (1.0, 0.82, 0.58), 4.0),
        "bark": ("plant", (0.30, 0.21, 0.13)), "sign": ("paint", (0.90, 0.78, 0.30))})
    if drive is not None:
        k, e = _way(n)
        z0 = 7.3 if k == 0 else -2.0
        b.box((drive, 0, (z0 + KERB) / 2), (3.6 if k == 0 else 3.0, 0.03, KERB - z0), "path")
        b.box((drive, -LOW, KERB + 0.25), (3.6, LOW * 0.7, 0.5), "path")
        for z in np.arange(-3.0, 6.5, 1.3) if r.random() < 0.55 and k else ():
            x = -np.sign(drive) * (WIDE / 2 - 0.6)
            b.ball((float(x), -0.25, float(z)), (1.3, 1.5, 1.6), "hedge", sides=10)
        for _ in range(int(r.integers(2, 5))):           # (bushes along the front of the house)
            x = float(r.uniform(-4.4, 4.4))
            if abs(x - drive) > 3.4 and abs(x) > 1.6:
                s = float(r.uniform(0.8, 1.3))
                b.ball((x, -0.2, 4.1 if k < 2 else 6.1), (s * 1.2, s, s), "hedge", sides=10)
        if r.random() < 0.35:                            # a picket fence
            lo, hi = (-WIDE / 2 + 0.3, drive - 2.1) if drive > 0 else (drive + 2.1, WIDE / 2 - 0.3)
            for a, c in ((lo, -0.9), (0.9, hi)):
                if c - a > 1.0:
                    b.rail(((a + c) / 2, 0, LAWN - 0.4), (c - a, 0.9, 0.07), "wood", every=0.16)
        if r.random() < 0.5:                             # a tree, clipped into a ball
            x = -float(np.sign(drive)) * float(r.uniform(5.0, 8.0))
            tall = float(r.uniform(1.8, 2.8))
            b.can((x, 0, 8.4), (0.28, tall + 0.6, 0.28), "bark", sides=8)
            b.ball((x, tall, 8.4), (3.0, 2.8, 3.0), "hedge", sides=12)
            b.ball((x + 0.8, tall + 0.9, 8.1), (2.0, 1.9, 2.0), "hedge", sides=10)
        x = drive - math.copysign(2.4, drive)
    else:
        x = 2.0
        if n:                                            # a board on two legs, with nothing on it
            for q in (-0.5, 0.5):
                b.box((-6.0 + q, 0, LAWN - 1.2), (0.07, 1.5, 0.07), "wood")
            b.box((-6.0, 0.8, LAWN - 1.14), (1.3, 0.7, 0.04), "sign")
    b.box((x, 0, VERGE - 0.5), (0.09, 1.05, 0.09), "wood")
    b.box((x, 1.05, VERGE - 0.45), (0.2, 0.12, 0.46), "box")
    b.ball((x, 1.07, VERGE - 0.45), (0.2, 0.2, 0.46), "box", sides=12)
    b.box((x + 0.11, 1.12, VERGE - 0.5), (0.015, 0.2, 0.05), "flag")
    if n % 6 in (0, 3):                                  # a street lamp, on one side and then the other
        q = WIDE / 2 - 0.4
        b.can((q, 0, VERGE - 0.3), (0.20, 6.4, 0.20), "post", top=0.55, sides=10)
        b.box((q, 6.3, VERGE + 0.55), (0.08, 0.08, 1.8), "post", turn=(0, -8, 0))
        b.box((q, 6.40, VERGE + 1.45), (0.24, 0.10, 0.62), "post")
        b.box((q, 6.35, VERGE + 1.45), (0.18, 0.05, 0.50), "lamp", name="street lamp")
    if n % 10 == 4:
        q = -WIDE / 2 + 1.2
        b.can((q, 0, VERGE - 0.4), (0.26, 0.55, 0.26), "hydrant", sides=12)
        b.dome((q, 0.55, VERGE - 0.4), (0.28, 0.16, 0.28), "hydrant", sides=12)
        b.box((q, 0.34, VERGE - 0.4), (0.44, 0.12, 0.12), "hydrant")
        b.can((q, 0, VERGE - 0.4), (0.36, 0.06, 0.36), "hydrant", sides=12)
    return b
