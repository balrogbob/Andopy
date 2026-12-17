"""Icons for procibattle.work: every skill, resource and tool as a small drawn glyph (signed distances, as
ui.py draws its icons), in the thing's own colour with a dark outline and top-lit shading. Skills sit on
a round badge. work.icon(name, size) and work.icon_sheet(size) are the way in."""

import math

import numpy as np

from .ui import _cov, _done, _grid, _new, _over, _over_rgb, sd_box, sd_circle, sd_polygon, sd_segment

DARK = (18, 16, 14)


class _Pen:
    """Draws filled shapes onto one icon in a 32-unit space (u: pixels per unit, c: the middle)."""

    def __init__(self, size):
        self.size = size
        self.img = _new(size, size)
        self.x, self.y = _grid(size, size)
        self.u = size / 32.0
        self.c = size / 2.0

    def p(self, ux, uy):
        """Pixel coordinates of a point in units from the middle."""
        return self.c + ux * self.u, self.c + uy * self.u

    # shapes as signed distances, in units from the middle
    def circle(self, ux, uy, r):
        return sd_circle(self.x, self.y, *self.p(ux, uy), r * self.u)

    def ellipse(self, ux, uy, rx, ry, rot=0.0):
        cx, cy = self.p(ux, uy)
        dx, dy = self.x - cx, self.y - cy
        ca, sa = math.cos(rot), math.sin(rot)
        lx, ly = dx * ca + dy * sa, -dx * sa + dy * ca
        k = np.hypot(lx / (rx * self.u), ly / (ry * self.u))
        return (k - 1.0) * min(rx, ry) * self.u

    def box(self, ux, uy, hw, hh, r=0.0):
        return sd_box(self.x, self.y, *self.p(ux, uy), hw * self.u, hh * self.u, r * self.u)

    def poly(self, pts):
        return sd_polygon(self.x, self.y, [self.p(a, b) for a, b in pts])

    def line(self, ax, ay, bx, by, w=1.0):
        return sd_segment(self.x, self.y, *self.p(ax, ay), *self.p(bx, by)) - w * self.u

    def ring(self, ux, uy, r, w):
        return np.abs(np.hypot(self.x - self.p(ux, uy)[0], self.y - self.p(ux, uy)[1]) - r * self.u) - w * self.u

    # painting
    def fill(self, d, colour, outline=1.4, shade=0.5):
        """A shape: outlined dark, filled in colour lit from the top left."""
        if outline:
            _over(self.img, DARK, _cov(d - outline * self.u))
        light = (1.0 + shade * 0.5) - shade * (self.y / self.size) + 0.12 * shade * (self.x < self.c)
        rgb = np.clip(np.asarray(colour, float) * light[:, :, None], 0, 255)
        _over_rgb(self.img, rgb, _cov(d))

    def flat(self, d, colour, alpha=1.0):
        _over(self.img, colour, _cov(d) * alpha)

    def shine(self, ux, uy, r=1.6, alpha=0.6):
        _over(self.img, (255, 255, 255), _cov(self.circle(ux, uy, r)) * alpha)

    def done(self):
        return _done(self.img)


def _darker(c, k=0.6):
    return tuple(int(v * k) for v in c)


def _lighter(c, k=0.45):
    return tuple(int(v + (255 - v) * k) for v in c)


# --------------------------------------------------------------------------- glyphs by kind

def _chunks(pen, colour, fleck=None, seed=0):
    rng = np.random.default_rng(seed)
    for cx, cy, r in ((-5, 4, 8), (6, 5, 6.5), (1, -5, 7)):
        pts = [(cx + math.cos(a) * r * (0.78 + 0.22 * math.sin(a * 3 + cx)), cy + math.sin(a) * r * 0.85)
               for a in np.linspace(0, 2 * math.pi, 8)[:-1]]
        pen.fill(pen.poly(pts), colour)
    if fleck is not None:
        for _ in range(7):
            a, b = rng.uniform(-9, 10), rng.uniform(-9, 9)
            pen.fill(pen.circle(a, b, rng.uniform(1.0, 1.8)), fleck, outline=0.5, shade=0.3)


def _ore(pen, colour, seed):
    _chunks(pen, (112, 106, 100), colour, seed)


def _bar(pen, colour):
    pen.fill(pen.poly([(-12, 6), (12, 6), (8, -4), (-8, -4)]), colour)
    pen.flat(pen.poly([(-8, -4), (8, -4), (6, -1), (-6, -1)]), _lighter(colour), 0.6)


def _gem(pen, colour, cut):
    if cut:
        pts = [(-10, -3), (-5, -9), (5, -9), (10, -3), (0, 11)]
        pen.fill(pen.poly(pts), colour)
        pen.flat(pen.poly([(-10, -3), (10, -3), (5, -9), (-5, -9)]), _lighter(colour), 0.5)
        pen.flat(pen.line(-10, -3, 10, -3, 0.4), _darker(colour), 0.8)
    else:
        _chunks(pen, (120, 112, 104))
        for dx, h in ((-3, 9), (3, 7), (0, 12)):
            pen.fill(pen.poly([(dx - 2.5, 4), (dx, 4 - h), (dx + 2.5, 4)]), colour, outline=1.0)
    pen.shine(-3, -5, 1.4)


def _seed(pen, colour):
    pen.fill(pen.box(0, 2, 9, 11, 2), (214, 196, 150))                       # a packet
    pen.flat(pen.box(0, -9, 9, 1.2), (150, 120, 80), 0.9)
    for dx, dy in ((-4, 1), (3, 3), (-1, 8), (4, -3)):
        pen.fill(pen.ellipse(dx, dy, 2.2, 1.4, 0.6), colour, outline=0.8)


def _crop(pen, name, colour):
    if name == "wheat":
        for dx in (-5, 0, 5):
            pen.fill(pen.line(dx * 0.6, 13, dx, -4, 0.7), (180, 150, 70), outline=0.6)
            for k in range(4):
                pen.fill(pen.ellipse(dx, -12 + k * 3.2, 1.6, 2.2, 0.0), colour, outline=0.7)
        pen.fill(pen.box(0, 7, 6, 1.4), (160, 100, 50), outline=0.8)
    elif name == "carrot":
        pen.fill(pen.poly([(-5, -5), (5, -5), (1, 13), (-1, 13)]), colour)
        for a in (-0.5, 0.0, 0.5):
            pen.fill(pen.line(0, -5, math.sin(a) * 9, -5 - math.cos(a) * 9, 1.3), (70, 150, 50), outline=0.8)
    elif name == "potato":
        pen.fill(pen.ellipse(0, 1, 11, 8, 0.3), colour)
        for dx, dy in ((-4, -1), (3, 3), (5, -3)):
            pen.flat(pen.circle(dx, dy, 0.9), _darker(colour), 0.9)
    elif name == "gourd":
        pen.fill(pen.ellipse(0, 2, 12, 10), colour)
        for dx in (-6, 0, 6):
            pen.flat(pen.ellipse(dx, 2, 1.0, 9), _darker(colour, 0.75), 0.6)
        pen.fill(pen.line(0, -8, 2, -12, 1.4), (90, 110, 50), outline=0.8)
    else:  # flax
        pen.fill(pen.line(0, 13, 0, -6, 0.8), colour, outline=0.6)
        for a in range(5):
            ang = a * 2 * math.pi / 5
            pen.fill(pen.circle(math.cos(ang) * 3.5, -9 + math.sin(ang) * 3.5, 2.4), (110, 140, 230), outline=0.7)
        pen.fill(pen.circle(0, -9, 1.5), (250, 220, 90), outline=0.0)


def _sack(pen, colour, mark=None):
    pen.fill(pen.poly([(-9, 12), (9, 12), (11, 0), (6, -8), (-6, -8), (-11, 0)]), colour)
    pen.fill(pen.poly([(-4, -8), (4, -8), (5, -13), (-5, -13)]), _darker(colour, 0.85), outline=1.0)
    pen.flat(pen.box(0, -8, 6, 1.0), (120, 90, 60), 0.9)
    if mark is not None:
        pen.flat(pen.circle(0, 3, 3.5), mark, 0.85)


def _bread(pen, colour):
    pen.fill(pen.ellipse(0, 3, 13, 8), colour)
    for dx in (-6, 0, 6):
        pen.flat(pen.line(dx - 2, 0, dx + 2, -3, 0.6), _lighter(colour, 0.5), 0.9)


def _wedge(pen, colour):
    pen.fill(pen.poly([(-12, 8), (12, 8), (12, -2), (-12, -8)]), colour)
    for dx, dy in ((-5, 2), (4, 4), (7, -1)):
        pen.flat(pen.circle(dx, dy, 1.5), _darker(colour, 0.8), 0.8)


def _cloth(pen, colour, kind):
    if kind == "yarn":
        pen.fill(pen.circle(0, 1, 11), colour)
        for a in (-0.7, 0.0, 0.7):
            pen.flat(pen.ellipse(0, 1, 10, 4, a), _darker(colour, 0.8), 0.25)
        pen.fill(pen.line(8, 6, 13, 12, 0.6), colour, outline=0.5)
    else:  # folded linen or leather
        pen.fill(pen.box(0, 4, 12, 7, 2), colour)
        pen.fill(pen.box(0, -5, 10, 4, 2), _lighter(colour, 0.15))
        pen.flat(pen.line(-10, 4, 10, 4, 0.4), _darker(colour), 0.6)


def _milk(pen, colour):
    pen.fill(pen.poly([(-8, 12), (8, 12), (8, -2), (4, -7), (4, -12), (-4, -12), (-4, -7), (-8, -2)]), (150, 170, 190))
    pen.fill(pen.box(0, 4, 7, 7, 1), colour, outline=0.0)
    pen.fill(pen.box(0, -12, 4.6, 1.4), (120, 80, 50), outline=0.6)


def _egg(pen, colour):
    pen.fill(pen.ellipse(0, 1, 8.5, 11), colour)
    for dx, dy in ((-3, -2), (2, 3), (4, -5), (-2, 6)):
        pen.flat(pen.circle(dx, dy, 0.8), _darker(colour, 0.7), 0.7)
    pen.shine(-3, -5, 1.6, 0.5)


def _wool(pen, colour):
    for dx, dy, r in ((-6, 3, 6), (6, 3, 6), (0, -3, 7), (0, 6, 6), (-8, -3, 4.5), (8, -3, 4.5)):
        pen.fill(pen.circle(dx, dy, r), colour, outline=1.0, shade=0.3)


def _hide(pen, colour):
    pts = [(-11, -8), (-5, -11), (5, -11), (11, -8), (9, 0), (12, 9), (4, 11), (-4, 11), (-12, 9), (-9, 0)]
    pen.fill(pen.poly(pts), colour)


def _herb(pen, colour):
    pen.fill(pen.line(0, 13, 0, -2, 0.7), (80, 120, 50), outline=0.5)
    for dx, dy, a in ((-5, -1, -0.8), (5, -3, 0.8), (0, -9, 0.0), (-4, 6, -1.0), (4, 5, 1.0)):
        pen.fill(pen.ellipse(dx, dy, 2.6, 5.0, a), colour, outline=0.9)


def _flask(pen, colour):
    pen.fill(pen.circle(0, 4, 9), (170, 200, 214))
    pen.fill(pen.circle(0, 5, 7.5), colour, outline=0.0)
    pen.fill(pen.box(0, -8, 3, 4), (170, 200, 214), outline=1.0)
    pen.fill(pen.box(0, -12.5, 3.6, 1.6, 0.5), (140, 96, 60), outline=0.8)
    pen.shine(-3.5, 1, 1.8, 0.55)


def _medical(pen, name, colour):
    if name == "bandage":
        pen.fill(pen.circle(-2, 0, 9), colour)
        pen.flat(pen.ring(-2, 0, 4, 0.5), _darker(colour, 0.8), 0.7)
        pen.fill(pen.box(8, 6, 5, 3), colour, outline=1.0)
    elif name == "salve":
        pen.fill(pen.box(0, 4, 10, 7, 2), colour)
        pen.fill(pen.box(0, -5, 11, 2.6, 1), (150, 120, 80), outline=1.0)
    elif name == "splint":
        for dx in (-5, 5):
            pen.fill(pen.box(dx, 0, 2.2, 12, 0.6), colour, outline=1.0)
        for dy in (-6, 5):
            pen.fill(pen.box(0, dy, 8, 1.4), (236, 232, 220), outline=0.8)
    else:  # a healer's kit
        pen.fill(pen.box(0, 3, 12, 9, 2), colour)
        pen.fill(pen.box(0, -7, 4, 2, 1), _darker(colour), outline=1.0)
        pen.flat(np.minimum(pen.box(0, 3, 1.6, 5.5), pen.box(0, 3, 5.5, 1.6)), (250, 250, 246))


def _part(pen, name, colour):
    if name == "nails":
        for k, a in enumerate((-0.5, 0.0, 0.5)):
            x = (k - 1) * 6
            pen.fill(pen.line(x, -9, x + math.sin(a) * 4, 11, 0.9), colour, outline=0.6)
            pen.fill(pen.box(x, -10, 2.8, 1.0), colour, outline=0.6)
    elif name == "horseshoe":
        d = np.maximum(pen.ring(0, 1, 8, 2.6), -pen.box(0, 10, 6, 5))
        pen.fill(d, colour)
    elif name == "blade_blank":
        pen.fill(pen.poly([(-2, 13), (2, 13), (3, -6), (0, -13), (-3, -6)]), colour)
        pen.fill(pen.box(0, 10, 6, 1.4), _darker(colour), outline=0.8)
    elif name == "tool_head":
        pen.fill(pen.poly([(-14, 2), (-4, -6), (4, -6), (14, 2), (4, -1), (-4, -1)]), colour)
        pen.fill(pen.box(0, -3.5, 3, 4.5, 0.5), _darker(colour), outline=0.8)
    else:  # brick
        pen.fill(pen.poly([(-12, 2), (4, 2), (12, -3), (-4, -3)]), _lighter(colour, 0.2))
        pen.fill(pen.box(-4, 6, 8, 4), colour)
        pen.fill(pen.poly([(4, 2), (12, -3), (12, 5), (4, 10)]), _darker(colour, 0.75))


def _stone(pen, colour, name):
    if name == "clay":
        pen.fill(pen.ellipse(0, 3, 12, 8), colour)
        pen.flat(pen.ellipse(-3, 0, 4, 2, 0.4), _lighter(colour), 0.5)
    else:
        _chunks(pen, colour)


def _coal(pen, colour):
    _chunks(pen, colour)
    for dx, dy in ((-6, 2), (4, 4), (0, -6)):
        pen.shine(dx, dy, 1.1, 0.35)


# --------------------------------------------------------------------------- tools

def _tool(pen, name):
    wood, metal = (150, 104, 60), (170, 174, 182)
    if name == "pickaxe":
        pen.fill(pen.line(-9, 12, 6, -6, 1.3), wood)
        pen.fill(pen.poly([(-10, -5), (0, -12), (12, -12), (14, -9), (2, -9), (-8, -2)]), metal)
    elif name == "shovel":
        pen.fill(pen.line(-8, -12, 3, 3, 1.2), wood)
        pen.fill(pen.box(-9, -13, 3, 1.2), wood, outline=1.0)
        pen.fill(pen.poly([(1, 0), (8, -2), (13, 10), (8, 13), (-1, 6)]), metal)
    elif name == "smith_hammer":
        pen.fill(pen.line(-10, 12, 4, -2, 1.3), wood)
        pen.fill(pen.poly([(-2, -6), (6, -14), (13, -7), (5, 1)]), metal)
    elif name == "tongs":
        pen.fill(pen.line(-11, 12, 4, -6, 1.0), metal)
        pen.fill(pen.line(-6, 13, 6, -4, 1.0), metal)
        pen.fill(pen.line(4, -6, 10, -12, 1.4), metal)
        pen.fill(pen.line(6, -4, 12, -9, 1.4), metal)
        pen.fill(pen.circle(1, -1, 1.8), _darker(metal), outline=0.6)
    elif name == "hoe":
        pen.fill(pen.line(-10, 12, 6, -8, 1.2), wood)
        pen.fill(pen.poly([(3, -9), (12, -9), (12, -2), (8, -2), (8, -6), (3, -6)]), metal)
    elif name == "watering_can":
        pen.fill(pen.box(-2, 4, 8, 8, 1.5), (90, 140, 120))
        pen.fill(pen.line(6, 6, 13, -4, 1.3), (90, 140, 120))
        pen.fill(pen.ring(-3, -5, 5, 1.0), (70, 110, 96), outline=0.6)
        pen.fill(pen.box(13, -5, 2.2, 1.6), (70, 110, 96), outline=0.6)
    elif name == "sickle":
        d = np.maximum(pen.ring(2, -2, 9, 1.8), -pen.box(-6, 6, 8, 8))
        pen.fill(d, metal)
        pen.fill(pen.line(-6, 13, -4, 5, 1.6), wood)
    elif name == "pitchfork":
        pen.fill(pen.line(-9, 13, 5, -3, 1.1), wood)
        for k in (-1, 0, 1):
            pen.fill(pen.line(4 + k * 2.5, -2 + k * 2.5, 11 + k * 2.5, -9 + k * 2.5, 0.8), metal, outline=0.8)
        pen.fill(pen.line(2, 1, 8, -5, 1.0), metal, outline=0.8)
    elif name == "shears":
        pen.fill(pen.poly([(-1, 0), (11, -12), (13, -10), (2, 2)]), metal)
        pen.fill(pen.poly([(-1, 2), (9, -13), (11, -12), (2, 4)]), _lighter(metal, 0.2))
        pen.fill(pen.ring(-6, 7, 4.5, 1.2), (60, 50, 44), outline=0.6)
    elif name == "milk_pail":
        pen.fill(pen.poly([(-10, -5), (10, -5), (8, 12), (-8, 12)]), (150, 120, 90))
        pen.flat(pen.box(0, 2, 9, 1.0), (90, 90, 96), 0.9)
        pen.fill(pen.ring(0, -5, 9, 0.8), (90, 90, 96), outline=0.5)
        pen.fill(pen.box(0, -5, 9, 1.2), (240, 240, 232), outline=0.6)
    elif name == "mortar":
        pen.fill(np.maximum(pen.circle(0, 2, 11), -pen.box(0, -6, 12, 6)), (150, 150, 146))
        pen.fill(pen.line(1, 0, 9, -12, 1.8), (190, 186, 178))
    elif name == "herb_knife":
        pen.fill(pen.poly([(-3, -2), (11, -12), (8, -2), (0, 2)]), metal)
        pen.fill(pen.line(-3, 0, -11, 9, 1.8), wood)
    else:  # healer's bag
        pen.fill(pen.box(0, 4, 12, 8, 3), (130, 50, 50))
        pen.fill(pen.ring(0, -4, 5, 1.0), (90, 40, 40), outline=0.6)
        pen.flat(np.minimum(pen.box(0, 4, 1.5, 4.5), pen.box(0, 4, 4.5, 1.5)), (250, 250, 246))


# --------------------------------------------------------------------------- skills: a badge and a glyph

def _skill(pen, name, colour):
    pen.fill(pen.circle(0, 0, 14.5), _darker(colour, 0.75), shade=0.3)
    pen.flat(pen.ring(0, 0, 13, 0.8), _lighter(colour), 0.8)
    white = (246, 242, 232)
    if name == "mining":
        d = np.minimum(pen.line(-7, 9, 4, -4, 1.3),
                       pen.poly([(-8, -3), (0, -9), (9, -9), (10, -7), (1, -7), (-6, -1)]))
    elif name == "smithing":
        d = np.minimum(pen.poly([(-10, -4), (8, -4), (10, -1), (4, 0), (4, 4), (8, 8), (-6, 8), (-2, 4),
                                 (-2, 0), (-10, -1)]), pen.box(0, 9, 9, 1.2))
    elif name == "farming":
        d = pen.line(0, 10, 0, -2, 0.8)
        for k in range(4):
            d = np.minimum(d, pen.ellipse(-2.2, -9 + k * 3, 1.4, 2.0, 0.5))
            d = np.minimum(d, pen.ellipse(2.2, -9 + k * 3, 1.4, 2.0, -0.5))
    elif name == "husbandry":
        d = np.minimum(pen.ellipse(0, 1, 7, 8), pen.ellipse(-7, -5, 3, 2, -0.5))
        d = np.minimum(d, pen.ellipse(7, -5, 3, 2, 0.5))
        d = np.maximum(d, -np.minimum(pen.circle(-2.5, 5, 1.1), pen.circle(2.5, 5, 1.1)))
    elif name == "herbalism":
        d = np.minimum(pen.ellipse(-3, -2, 3.5, 7, -0.6), pen.ellipse(3, -2, 3.5, 7, 0.6))
        d = np.minimum(d, pen.line(0, 10, 0, 2, 0.8))
    else:  # healing
        d = np.minimum(pen.box(0, 0, 2.8, 9, 0.8), pen.box(0, 0, 9, 2.8, 0.8))
    pen.flat(d - 1.2 * pen.u, DARK, 0.6)
    pen.flat(d, white)


# --------------------------------------------------------------------------- the way in

def icon(name, size=32):
    from . import work
    pen = _Pen(size)
    if name in work.SKILLS:
        _skill(pen, name, work.SKILLS[name][1])
        return pen.done()
    if name in work.TOOLS:
        _tool(pen, name)
        return pen.done()
    if name not in work.RESOURCES:
        raise ValueError(f"no icon for {name!r}: a skill, resource or tool of procibattle.work")
    r = work.RESOURCES[name]
    kind, col = r["kind"], r["colour"]
    seed = sum(map(ord, name))
    if kind == "ore":
        _ore(pen, col, seed)
    elif kind == "bar":
        _bar(pen, col)
    elif kind == "gem":
        _gem(pen, col, name == "cut_gem")
    elif kind == "fuel":
        _coal(pen, col)
    elif kind == "stone":
        if name == "brick":
            _part(pen, name, col)
        else:
            _stone(pen, col, name)
    elif kind == "part":
        _part(pen, name, col)
    elif kind == "seed":
        _seed(pen, col)
    elif kind == "crop":
        _crop(pen, name, col)
    elif kind == "food":
        if name == "bread":
            _bread(pen, col)
        elif name == "cheese":
            _wedge(pen, col)
        elif name == "butter":
            pen.fill(pen.box(0, 3, 11, 6, 1.5), col)
            pen.flat(pen.box(-2, -1, 7, 1.5), (255, 255, 255), 0.3)
        else:  # flour, feed: sacks
            _sack(pen, (214, 200, 170) if name == "flour" else (180, 150, 100), col)
    elif kind == "cloth":
        _cloth(pen, col, name)
    elif kind == "animal":
        {"milk": _milk, "egg": _egg, "wool": _wool, "hide": _hide}[name](pen, col)
    elif kind == "herb":
        _herb(pen, col)
    elif kind == "potion":
        if name == "vial":
            pen.fill(pen.box(0, 3, 4.5, 10, 2), (180, 210, 220))
            pen.fill(pen.box(0, -9, 3.6, 1.6, 0.5), (140, 96, 60), outline=0.8)
            pen.shine(-1.5, 0, 1.2, 0.5)
        else:
            _flask(pen, col)
    else:  # medical
        _medical(pen, name, col)
    return pen.done()
