"""Atlas tiles for people of every age (in the "folk" layout): the faces of
children and elders, everyday cloth, the smooth and scaled cloth of hero
suits, chest emblems and the prints on children's shirts. Needs numpy.

Painters are like folktex's: (tile size, numpy Generator) -> an n x n x 3
float image, or n x n x 4 for the cut-out faces, emblems and prints, which
lie over skin or cloth. The emblems are plain original shapes (a wave, a
sunrise, a comet, a leaf, a peak, a hive, an orbit, a flame), no letters.
"""

import math

import numpy as np

from . import atlas
from .folktex import BROW, LINE, LIP, MOUTH, _brushed, _Decal, _eye, _grain, _leather, _weave
from .noise import fbm, shade, speckle, worley
from .urbantex import _fill, _xy

C = atlas.PEOPLE_COLOURS
GREY_BROW = (150, 146, 140)
WRINKLE = (112, 76, 60)         # a fold in the skin: dark enough for pale skin, light enough to show on deep
BLUSH = (232, 142, 134)


# --------------------------------------------------------------------------- faces

def _wrinkles(d, eye_x, eye_y, eye_r, mouth_y, w=0.011):
    """Lines an elder's face has: across the forehead, beside the eyes, under them, down to the mouth."""
    d.line([(0.34, 0.215), (0.5, 0.2), (0.66, 0.215)], w, WRINKLE)
    d.line([(0.38, 0.265), (0.5, 0.255), (0.62, 0.265)], w * 0.8, WRINKLE)
    for s in (-1, 1):
        x = 0.5 + s * eye_x
        out = x + s * eye_r * 1.25
        d.line([(out, eye_y), (out + s * 0.045, eye_y - 0.02)], w * 0.8, WRINKLE)
        d.line([(out, eye_y + 0.015), (out + s * 0.045, eye_y + 0.025)], w * 0.8, WRINKLE)
        d.arc(x, eye_y + eye_r * 0.55, eye_r * 0.85, eye_r * 0.5, 25, 155, w * 0.8, WRINKLE)
        d.line([(0.5 + s * 0.1, mouth_y - 0.13), (0.5 + s * 0.18, mouth_y - 0.05), (0.5 + s * 0.2, mouth_y + 0.02)],
               w, WRINKLE)


def _child(style, smile):
    """Big eyes set low, light short brows, a small nose and mouth, pink cheeks."""
    def paint(n, rng):
        d = _Decal(n)
        real = style == "realistic"
        cy = 0.5 if real else 0.53
        rx, ry, ir = (0.092, 0.062, 0.05) if real else (0.112, 0.108, 0.078)
        for s in (-1, 1):
            cx = 0.5 + s * 0.195
            d.ellipse(cx + s * 0.03, cy + 0.17, 0.065, 0.034, BLUSH)
            _eye(d, cx, cy, rx, ry, (92, 64, 40) if real else (70, 120, 90), ir, lid_w=0.015)
            y = cy - ry - (0.075 if real else 0.06)
            d.line([(cx - s * 0.07, y + 0.012), (cx, y), (cx + s * 0.075, y + 0.018)], 0.015, BROW)
        if real:
            d.line([(0.475, 0.665), (0.5, 0.675), (0.525, 0.665)], 0.011, LINE)
        if smile:
            m = d.ellipse(0.5, 0.775, 0.095, 0.05, MOUTH)
            d.paint(m & (d.y < 0.772), (244, 240, 232))
        else:
            d.arc(0.5, 0.755, 0.075, 0.03, 20, 160, 0.015, MOUTH)
        return d.tile()
    return paint


def _elder(style, smile):
    def paint(n, rng):
        d = _Decal(n)
        if style == "chibi":
            for s in (-1, 1):
                cx = 0.5 + s * 0.22
                if smile:
                    d.arc(cx, 0.6, 0.1, 0.07, 200, 340, 0.028, LINE)
                else:
                    inside = d.ellipse(cx, 0.58, 0.1, 0.115, LINE)
                    d.ellipse(cx, 0.61, 0.08, 0.085, (90, 110, 140), clip=inside)
                    d.ellipse(cx, 0.63, 0.05, 0.055, (44, 50, 80), clip=inside)
                    d.ellipse(cx - 0.035, 0.545, 0.03, 0.032, (255, 255, 255), clip=inside)
                d.line([(cx - 0.09, 0.385), (cx, 0.36), (cx + 0.09, 0.385)], 0.03, GREY_BROW)
                d.arc(cx, 0.68, 0.085, 0.045, 25, 155, 0.012, WRINKLE)
                d.line([(0.5 + s * 0.115, 0.735), (0.5 + s * 0.15, 0.81)], 0.012, WRINKLE)
            d.line([(0.38, 0.25), (0.5, 0.235), (0.62, 0.25)], 0.013, WRINKLE)
            d.arc(0.5, 0.775, 0.07 if smile else 0.05, 0.04, 20, 160, 0.018, MOUTH)
            return d.tile()
        real = style == "realistic"
        cy = 0.46 if real else 0.5
        rx, ry, ir, ex = (0.082, 0.036, 0.031, 0.19) if real else (0.1, 0.07, 0.054, 0.2)
        mouth = 0.785 if real else 0.77
        _wrinkles(d, ex, cy, rx, mouth)
        for s in (-1, 1):
            cx = 0.5 + s * ex
            _eye(d, cx, cy, rx, ry, (104, 116, 124), ir, lid_w=0.016)
            y = 0.35 if real else 0.36
            d.line([(cx - s * 0.1, y + 0.01), (cx, y - 0.018), (cx + s * 0.11, y + 0.014)], 0.024, GREY_BROW)
        if real:
            d.line([(0.465, 0.66), (0.5, 0.678), (0.535, 0.66)], 0.012, LINE)
        if smile:
            d.arc(0.5, mouth - 0.05, 0.14, 0.055, 15, 165, 0.017, MOUTH)
        else:
            d.line([(0.38, mouth), (0.5, mouth + 0.008), (0.62, mouth)], 0.016, MOUTH)
            if real:
                d.ellipse(0.5, mouth + 0.03, 0.07, 0.014, LIP)
        return d.tile()
    return paint


face_child = _child("realistic", False)
face_child_smile = _child("realistic", True)
face_child_stylized = _child("stylized", False)
face_child_stylized_smile = _child("stylized", True)
face_elder = _elder("realistic", False)
face_elder_smile = _elder("realistic", True)
face_elder_stylized = _elder("stylized", False)
face_elder_stylized_smile = _elder("stylized", True)
face_elder_chibi = _elder("chibi", False)
face_elder_chibi_happy = _elder("chibi", True)


# --------------------------------------------------------------------------- emblems and prints (cut-outs)

def _poly_mask(d, pts):
    """The inside of a polygon (tile units, any winding)."""
    m = np.zeros_like(d.a, bool)
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        cross = ((ay > d.y) != (by > d.y))
        with np.errstate(divide="ignore", invalid="ignore"):
            m ^= cross & (d.x < (bx - ax) * (d.y - ay) / (by - ay + 1e-12) + ax)
    return m


def _emblem(name, shape):
    def paint(n, rng):
        d = _Decal(n)
        shape(d, C[name])
        return d.tile()
    return paint


def _wave(d, c):
    """Three crests rolling to the right, one under another."""
    for k, y in enumerate((0.3, 0.5, 0.7)):
        off = 0.04 * k
        line = y + 0.075 * np.sin((d.x + off) * 4 * math.pi)
        d.paint((np.abs(d.y - line) < 0.052) & (np.abs(d.x - 0.5) < 0.4 - 0.07 * abs(k - 1)), c)


def _sunrise(d, c):
    """Half a sun over a horizon, seven rays."""
    d.paint((np.hypot(d.x - 0.5, d.y - 0.62) < 0.18) & (d.y < 0.62), c)
    a, r = np.arctan2(0.62 - d.y, d.x - 0.5), np.hypot(d.x - 0.5, d.y - 0.62)
    ray = np.abs((a / math.pi * 7) % 1.0 - 0.5) < 0.24
    d.paint(ray & (r > 0.24) & (r < 0.42) & (d.y < 0.62), c)
    d.paint((np.abs(d.y - 0.7) < 0.035) & (np.abs(d.x - 0.5) < 0.42), c)


def _comet(d, c):
    """A round head low on one side, three tails sweeping up and back."""
    d.ellipse(0.32, 0.68, 0.15, 0.15, c)
    for (ex, ey), w in (((0.9, 0.3), 0.036), ((0.72, 0.13), 0.036), ((0.86, 0.12), 0.05)):
        d.line([(0.36, 0.64), ((0.36 + ex) / 2 + 0.02, (0.64 + ey) / 2 + 0.02), (ex, ey)], w, c)


def _leaf(d, c):
    """One upright leaf with a cut-out rib."""
    body = (np.hypot(d.x - 0.2, d.y - 0.45) < 0.46) & (np.hypot(d.x - 0.8, d.y - 0.45) < 0.46)
    d.paint(body, c)
    d.line([(0.5, 0.74), (0.5, 0.92)], 0.032, c)
    rib = np.abs(d.x - 0.5) < 0.02
    for k in range(3):
        rib |= np.abs(d.y - (0.36 + 0.14 * k) + np.abs(d.x - 0.5) * 0.9) < 0.016
    d.a[body & rib & (d.y > 0.22)] = 0.0


def _peak(d, c):
    """Two mountains, the snow line cut out."""
    big = _poly_mask(d, [(0.08, 0.8), (0.42, 0.2), (0.74, 0.8)])
    small = _poly_mask(d, [(0.62, 0.8), (0.78, 0.46), (0.94, 0.8)]) | _poly_mask(d, [(0.6, 0.52), (0.7, 0.4),
                                                                                     (0.92, 0.8),
                                                                                    (0.79, 0.8)])
    d.paint(big | small, c)
    zig = 0.42 + 0.05 * np.abs(((d.x * 9) % 1.0) - 0.5) * 2
    d.a[big & (np.abs(d.y - zig) < 0.022)] = 0.0


def _hive(d, c):
    """Seven hexagons."""
    def hexagon(cx, cy, r):
        x, y = np.abs(d.x - cx), np.abs(d.y - cy)
        return (x * 0.866 + y * 0.5 < r * 0.866) & (y < r * 0.866)
    s = 0.27
    for cx, cy in [(0.5, 0.5)] + [(0.5 + s * math.cos(math.radians(30 + 60 * k)),
                                   0.5 + s * math.sin(math.radians(30 + 60 * k))) for k in range(6)]:
        d.paint(hexagon(cx, cy, 0.135), c)


def _orbit(d, c):
    """A planet with one tilted ring passing in front of it."""
    x, y = d.x - 0.5, d.y - 0.5
    u, v = x * math.cos(0.45) - y * math.sin(0.45), x * math.sin(0.45) + y * math.cos(0.45)
    r = np.hypot(u / 0.44, v / 0.13)
    ball = np.hypot(x, y) < 0.23
    d.paint(ball, c)
    d.a[ball & (np.abs(r - 1.0) < 0.42) & (v > 0)] = 0.0
    d.paint((np.abs(r - 1.0) < 0.17) & (~ball | (v > 0)), c)


def _flame(d, c):
    """Three tongues of flame, the middle one tallest, with a cut-out heart."""
    for tip, lean, half, top in ((0.5, 0.05, 0.2, 0.08), (0.27, -0.03, 0.13, 0.34), (0.74, 0.02, 0.13, 0.28)):
        t = np.clip((0.86 - d.y) / (0.86 - top), 0.0, 1.0)
        width = half * np.where(t < 0.3, 0.75 + 0.25 * np.sin(t / 0.3 * math.pi / 2), (1 - (t - 0.3) / 0.7) ** 0.85)
        mid = tip + lean * np.sin(t * 6.0)
        d.paint((np.abs(d.x - mid) < width) & (d.y > top) & (d.y < 0.86), c)
    t = np.clip((0.8 - d.y) / 0.28, 0.0, 1.0)
    d.a[(np.abs(d.x - 0.5) < 0.09 * np.sin(np.clip(t * 1.15, 0, 1) * math.pi) ** 0.7) & (t > 0) & (t < 1)] = 0.0


emblem_wave = _emblem("emblem_wave", _wave)
emblem_sunrise = _emblem("emblem_sunrise", _sunrise)
emblem_comet = _emblem("emblem_comet", _comet)
emblem_leaf = _emblem("emblem_leaf", _leaf)
emblem_peak = _emblem("emblem_peak", _peak)
emblem_hive = _emblem("emblem_hive", _hive)
emblem_orbit = _emblem("emblem_orbit", _orbit)
emblem_flame = _emblem("emblem_flame", _flame)


def print_rocket(n, rng):
    d = _Decal(n)
    d.paint(_poly_mask(d, [(0.34, 0.6), (0.2, 0.8), (0.8, 0.8), (0.66, 0.6)]), (60, 110, 190))
    d.paint(((d.x - 0.5) / 0.17) ** 2 + ((d.y - 0.46) / 0.36) ** 2 < 1.0, (236, 236, 236))
    d.paint((((d.x - 0.5) / 0.17) ** 2 + ((d.y - 0.46) / 0.36) ** 2 < 1.0) & (d.y < 0.28), C["print_rocket"])
    d.ellipse(0.5, 0.44, 0.075, 0.075, (60, 110, 190))
    d.paint(_poly_mask(d, [(0.41, 0.81), (0.59, 0.81), (0.5, 0.97)]), (250, 180, 50))
    return d.tile()


def print_flower(n, rng):
    d = _Decal(n)
    d.line([(0.5, 0.5), (0.5, 0.94)], 0.035, (70, 150, 80))
    d.ellipse(0.62, 0.76, 0.11, 0.05, (70, 150, 80))
    for k in range(6):
        a = k * math.pi / 3
        d.ellipse(0.5 + 0.2 * math.cos(a), 0.37 + 0.2 * math.sin(a), 0.125, 0.125, (240, 130, 160))
    d.ellipse(0.5, 0.37, 0.12, 0.12, C["print_flower"])
    return d.tile()


def print_dino(n, rng):
    """A friendly long-necked dinosaur, side on."""
    d = _Decal(n)
    c = C["print_dino"]
    d.line([(0.62, 0.6), (0.72, 0.38), (0.76, 0.24)], 0.06, c)
    d.ellipse(0.82, 0.21, 0.11, 0.07, c)
    d.line([(0.36, 0.62), (0.2, 0.62), (0.06, 0.74)], 0.045, c)
    d.ellipse(0.47, 0.6, 0.24, 0.17, c)
    for x in (0.32, 0.42, 0.55, 0.64):
        d.line([(x, 0.68), (x, 0.86)], 0.04, c)
    d.ellipse(0.85, 0.19, 0.022, 0.022, (30, 40, 30))
    for x in (0.34, 0.46, 0.58):
        d.ellipse(x, 0.53, 0.035, 0.03, (240, 200, 90))
    return d.tile()


def print_rainbow(n, rng):
    d = _Decal(n)
    r = np.hypot(d.x - 0.5, d.y - 0.68)
    for k, c in enumerate([(220, 70, 70), (240, 150, 60), (246, 212, 80), (90, 180, 100), (80, 130, 210)]):
        d.paint((r < 0.44 - 0.055 * k) & (r > 0.385 - 0.055 * k) & (d.y < 0.68), c)
    for cx in (0.2, 0.8):
        for dx, dy, q in ((-0.08, 0.0, 0.075), (0.02, -0.035, 0.09), (0.1, 0.01, 0.07)):
            d.ellipse(cx + dx, 0.7 + dy, q, q, (244, 246, 250))
    return d.tile()


# --------------------------------------------------------------------------- everyday cloth

def cloth_pink(n, rng):
    return _weave(n, rng, C["cloth_pink"])


def cloth_lilac(n, rng):
    return _weave(n, rng, C["cloth_lilac"])


def cloth_mint(n, rng):
    return _weave(n, rng, C["cloth_mint"])


def _stripes(n, rng, ground, ink, count=6, share=0.42):
    _, y = _xy(n)
    img = _weave(n, rng, ground, 0.08)
    band = (y * count % 1.0) < share
    img[band] = _weave(n, rng, ink, 0.08)[band]
    return img


def jersey_navy(n, rng):
    return _stripes(n, rng, (232, 230, 222), (38, 50, 92))


def jersey_red(n, rng):
    return _stripes(n, rng, (234, 228, 218), (184, 52, 52))


def polka(n, rng):
    """Cream dots in offset rows on blue."""
    x, y = _xy(n)
    img = _weave(n, rng, (52, 74, 140), 0.08)
    row = np.floor(y * 6)
    fx = (x * 6 + 0.5 * (row % 2)) % 1.0 - 0.5
    fy = (y * 6) % 1.0 - 0.5
    img[np.hypot(fx, fy) < 0.24] = (236, 230, 214)
    return img


def floral(n, rng):
    """Small flowers and leaves scattered on cream (wraps at the edges)."""
    x, y = _xy(n)
    img = _weave(n, rng, (238, 230, 214), 0.06)
    for k in range(9):
        cx, cy = (k % 3 + 0.5 + rng.uniform(-0.2, 0.2)) / 3, (k // 3 + 0.5 + rng.uniform(-0.2, 0.2)) / 3
        dx, dy = (x - cx + 0.5) % 1.0 - 0.5, (y - cy + 0.5) % 1.0 - 0.5
        r, a = np.hypot(dx, dy), np.arctan2(dy, dx) + rng.uniform(0, 6)
        img[(np.hypot(dx - 0.085, dy - 0.06) < 0.045) | (np.hypot(dx + 0.08, dy - 0.075) < 0.04)] = (98, 146, 92)
        img[r < 0.066 + 0.03 * np.cos(5 * a)] = ((206, 74, 96), (92, 110, 190), (222, 128, 60))[k % 3]
        img[r < 0.026] = (246, 212, 90)
    return img


def cloth_check(n, rng):
    x, y = _xy(n)
    k = 0.5 * ((x * 5 % 1.0) < 0.5) + 0.5 * ((y * 5 % 1.0) < 0.5)
    img = _fill(n, (240, 240, 236)) * (1 - k[..., None]) + _fill(n, (66, 116, 180)) * k[..., None]
    return _grain(img, rng, 0.04)


def _denim(n, rng, colour):
    x, y = _xy(n)
    twill = np.sin((x + y) * 48 * math.pi) * 0.5 + 0.5
    img = shade(_fill(n, colour), 0.86 + 0.12 * twill + 0.18 * (fbm(n, rng, 3, 4) - 0.5))
    return img + 36 * np.clip(fbm(n, rng, 2, 3) - 0.55, 0, 1)[..., None] + speckle(n, rng, 5)[:, :, None]


def denim_light(n, rng):
    return _denim(n, rng, C["denim_light"])


def denim_black(n, rng):
    return _denim(n, rng, C["denim_black"])


def puffer(n, rng):
    """A quilted jacket: soft rolls with a stitched line between."""
    _, y = _xy(n)
    f = y * 5 % 1.0
    roll = np.sin(f * math.pi) ** 0.6
    img = shade(_fill(n, C["puffer"]), 0.5 + 0.55 * roll + 0.14 * (fbm(n, rng, 5, 3) - 0.5))
    img[(f < 0.05) | (f > 0.95)] *= 0.75
    img[(np.abs(f - 0.3) < 0.07)] *= 1.12
    return img + speckle(n, rng, 3)[:, :, None]


def oilskin(n, rng):
    """Waterproof coat cloth: smooth, with broad soft shines."""
    sheen = np.clip(fbm(n, rng, 2, 3, stretch=(3, 1)) - 0.5, 0, 1)
    return shade(_fill(n, C["oilskin"]), 0.9 + 0.45 * sheen) + speckle(n, rng, 2)[:, :, None]


def fleece(n, rng):
    f1, _, _ = worley(n, 20, rng)
    img = shade(_fill(n, C["fleece"]), 0.82 + 0.24 * np.clip(1 - f1, 0, 1) + 0.08 * (fbm(n, rng, 3, 3) - 0.5))
    return img + speckle(n, rng, 5)[:, :, None]


def sequins(n, rng):
    """Overlapping round spangles, each catching the light differently."""
    x, y = _xy(n)
    k = 10
    row = np.floor(y * k)
    col = np.floor(x * k + 0.5 * (row % 2))
    fx, fy = (x * k + 0.5 * (row % 2)) % 1.0 - 0.5, y * k % 1.0 - 0.4
    lit = rng.uniform(0.6, 1.5, (k + 1, k + 2))[row.astype(int) % (k + 1), (col % k).astype(int)]
    img = shade(_fill(n, C["sequins"]), np.where(np.hypot(fx, fy) < 0.52, lit, 0.45))
    return np.clip(img, 0, 255)


def leather_tan(n, rng):
    return _leather(n, rng, C["leather_tan"])


# --------------------------------------------------------------------------- hero suits

def _suit(n, rng, colour):
    """Smooth stretch cloth: a fine close mesh and a soft sheen, no seams (it covers every limb)."""
    x, y = _xy(n)
    mesh_ = np.sin((x + y) * 40 * math.pi) * np.sin((x - y) * 40 * math.pi)
    img = shade(_fill(n, colour), 0.95 + 0.05 * mesh_ + 0.16 * (fbm(n, rng, 2, 2) - 0.5))
    return img + speckle(n, rng, 2)[:, :, None]


def _suit_painter(name):
    def paint(n, rng):
        return _suit(n, rng, C[name])
    paint.__name__ = name
    return paint


hero_red = _suit_painter("hero_red")
hero_blue = _suit_painter("hero_blue")
hero_green = _suit_painter("hero_green")
hero_purple = _suit_painter("hero_purple")
hero_black = _suit_painter("hero_black")
hero_white = _suit_painter("hero_white")
hero_orange = _suit_painter("hero_orange")
hero_teal = _suit_painter("hero_teal")


def hero_gold(n, rng):
    return _brushed(n, rng, C["hero_gold"], 0.1)


def hero_silver(n, rng):
    return _brushed(n, rng, C["hero_silver"], 0.12)


def hero_scale(n, rng):
    """Light armour of small overlapping plates."""
    x, y = _xy(n)
    k = 8
    row = np.floor(y * k)
    fx, fy = (x * k + 0.5 * (row % 2)) % 1.0 - 0.5, y * k % 1.0
    edge = fy > 1.0 - 1.6 * fx ** 2 - 0.14
    img = shade(_fill(n, C["hero_scale"]), 0.75 + 0.5 * (1 - fy))
    img[edge] *= 0.55
    return img + speckle(n, rng, 4)[:, :, None]


PAINTERS = {name: fn for name, fn in globals().items() if name in atlas.PEOPLE_COLOURS and callable(fn)}
