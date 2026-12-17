"""Atlas tiles for characters and items (the "folk" layout): skin tones, faces,
hair, cloth weaves and patterns, leather and fur, armour, metals and blades,
gems, magic, potions, paper and books, food, coins, crests and badges. Needs
numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). Faces return n x n x 4: they are
see-through decals laid over the skin, so one face serves every skin tone.
A face tile spans the face from the top of the forehead (v = 0) to the chin
(v = 1) and from cheek to cheek, as characters map it; its features are drawn
4x oversampled and kept at least 3 px across on a 64 px tile.
"""

import math

import numpy as np

from . import atlas
from .noise import fbm, rgb, shade, speckle, value_noise_aniso, worley
from .urbantex import _fill, _xy

C = atlas.FOLK_COLOURS


def _grain(img, rng, amount=0.08, period=4):
    n = img.shape[0]
    return shade(img, 1.0 - amount + 2 * amount * fbm(n, rng, period, 4)) + speckle(n, rng, 4)[:, :, None]


def _weave(n, rng, colour, amount=0.10, k=16):
    """Cloth: a fine over-under weave with soft mottling."""
    x, y = _xy(n)
    warp_ = np.sin(x * k * 2 * math.pi) * np.sin(y * k * math.pi) * 0.5 + 0.5
    img = shade(_fill(n, colour), 0.9 + 0.2 * fbm(n, rng, 3, 3) - amount * 0.5 + amount * warp_)
    return img + speckle(n, rng, 5)[:, :, None]


def _brushed(n, rng, colour, contrast=0.18):
    streak = fbm(n, rng, 2, 4, stretch=(8, 1))
    return shade(_fill(n, colour), 1.0 - contrast + 2 * contrast * streak) + speckle(n, rng, 3)[:, :, None]


def _polished(n, rng, colour):
    """Armour plate: a broad soft highlight band, fine scratches."""
    x, y = _xy(n)
    band = np.exp(-((x - 0.35) / 0.18) ** 2) * 0.35 + np.exp(-((x - 0.8) / 0.08) ** 2) * 0.15
    img = shade(_fill(n, colour), 0.8 + band + 0.08 * fbm(n, rng, 3, 3))
    scratch = fbm(n, rng, 2, 5, stretch=(1, 12)) > 0.72
    img[scratch] *= 1.08
    return img


# --------------------------------------------------------------------------- skin and hair

def _skin(n, rng, colour):
    x, y = _xy(n)
    img = shade(_fill(n, colour), 0.95 + 0.08 * fbm(n, rng, 3, 4))
    warm = fbm(n, rng, 2, 3)
    img[..., 0] += (warm - 0.5) * 10
    return img + speckle(n, rng, 2)[:, :, None]


def skin_pale(n, rng):
    return _skin(n, rng, C["skin_pale"])


def skin_light(n, rng):
    return _skin(n, rng, C["skin_light"])


def skin_tan(n, rng):
    return _skin(n, rng, C["skin_tan"])


def skin_olive(n, rng):
    return _skin(n, rng, C["skin_olive"])


def skin_brown(n, rng):
    return _skin(n, rng, C["skin_brown"])


def skin_deep(n, rng):
    return _skin(n, rng, C["skin_deep"])


def skin_green(n, rng):
    return _skin(n, rng, C["skin_green"])


def skin_grey(n, rng):
    return _skin(n, rng, C["skin_grey"])


def _hair(n, rng, colour):
    """Strands running down the tile, with darker locks and a sheen."""
    strands = value_noise_aniso(n, 2, 24, rng) * 0.6 + value_noise_aniso(n, 3, 48, rng) * 0.4
    locks = fbm(n, rng, 2, 3, stretch=(1, 3))
    img = shade(_fill(n, colour), 0.65 + 0.45 * strands + 0.2 * (locks - 0.5))
    return img + speckle(n, rng, 3)[:, :, None]


def hair_black(n, rng):
    return _hair(n, rng, C["hair_black"])


def hair_brown(n, rng):
    return _hair(n, rng, C["hair_brown"])


def hair_auburn(n, rng):
    return _hair(n, rng, C["hair_auburn"])


def hair_blonde(n, rng):
    return _hair(n, rng, C["hair_blonde"])


def hair_red(n, rng):
    return _hair(n, rng, C["hair_red"])


def hair_grey(n, rng):
    return _hair(n, rng, C["hair_grey"])


def hair_white(n, rng):
    return _hair(n, rng, C["hair_white"])


def hair_blue(n, rng):
    return _hair(n, rng, C["hair_blue"])


def hair_pink(n, rng):
    return _hair(n, rng, C["hair_pink"])


# --------------------------------------------------------------------------- faces (see-through decals)

SS = 4  # oversampling for faces

BROW = (52, 36, 28)
LINE = (40, 26, 22)
WHITE = (242, 238, 230)
LIP = (150, 64, 60)
MOUTH = (90, 30, 34)


class _Decal:
    """Shapes painted one over another on an oversampled grid, then averaged
    down to an RGBA tile. Coordinates are tile units, u right and v down."""

    def __init__(self, n):
        self.n = n
        s = n * SS
        y, x = np.mgrid[0:s, 0:s]
        self.x, self.y = (x + 0.5) / s, (y + 0.5) / s
        self.rgb = np.zeros((s, s, 3))
        self.a = np.zeros((s, s))

    def paint(self, mask, colour):
        self.rgb[mask] = colour
        self.a[mask] = 1.0

    def ellipse(self, cx, cy, rx, ry, colour, clip=None):
        m = ((self.x - cx) / rx) ** 2 + ((self.y - cy) / ry) ** 2 <= 1.0
        self.paint(m if clip is None else m & clip, colour)
        return m

    def line(self, pts, width, colour):
        """A polyline of half-width `width` (tile units)."""
        m = np.zeros_like(self.a, bool)
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            dx, dy = bx - ax, by - ay
            t = np.clip(((self.x - ax) * dx + (self.y - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0, 1)
            m |= np.hypot(self.x - ax - t * dx, self.y - ay - t * dy) <= width
        self.paint(m, colour)

    def arc(self, cx, cy, rx, ry, a0, a1, width, colour, steps=12):
        pts = [(cx + rx * math.cos(a), cy + ry * math.sin(a))
               for a in np.linspace(math.radians(a0), math.radians(a1), steps)]
        self.line(pts, width, colour)

    def tile(self):
        n = self.n
        a = self.a.reshape(n, SS, n, SS).mean((1, 3))
        col = (self.rgb * self.a[..., None]).reshape(n, SS, n, SS, 3).sum((1, 3))
        cnt = self.a.reshape(n, SS, n, SS).sum((1, 3))[..., None]
        out = np.where(cnt > 0, col / np.maximum(cnt, 1e-9), np.array(BROW, float))
        alpha = np.where(a >= 0.4, 255.0, 0.0)  # crisp edges for alpha testing
        return np.concatenate([out, alpha[..., None]], -1)


def _eye(d, cx, cy, rx, ry, iris, iris_r, lid=LINE, lid_w=0.012, shine=True):
    inside = d.ellipse(cx, cy, rx, ry, WHITE)
    d.ellipse(cx, cy + ry * 0.05, iris_r, iris_r * 1.05, iris, clip=inside)
    d.ellipse(cx, cy + ry * 0.05, iris_r * 0.45, iris_r * 0.47, (20, 16, 18), clip=inside)
    if shine:
        d.ellipse(cx - iris_r * 0.35, cy - iris_r * 0.35, iris_r * 0.28, iris_r * 0.28, (255, 255, 255), clip=inside)
    d.arc(cx, cy, rx * 1.02, ry * 1.05, 190, 350, lid_w, lid)


def _realistic(stern):
    def paint(n, rng):
        d = _Decal(n)
        for s in (-1, 1):
            cx = 0.5 + s * 0.19
            _eye(d, cx, 0.46, 0.085, 0.042, (96, 66, 40), 0.034, lid_w=0.014)
            inner, outer = 0.5 + s * 0.08, 0.5 + s * 0.31
            if stern:  # brows pulled down towards the nose
                d.line([(inner, 0.37), (cx, 0.335), (outer, 0.345)], 0.022, BROW)
            else:
                d.line([(inner, 0.355), (cx, 0.325), (outer, 0.35)], 0.02, BROW)
        d.line([(0.47, 0.66), (0.5, 0.675), (0.53, 0.66)], 0.012, LINE)  # under the nose
        if stern:
            d.line([(0.38, 0.79), (0.5, 0.78), (0.62, 0.79)], 0.016, MOUTH)
        else:
            d.line([(0.37, 0.775), (0.5, 0.79), (0.63, 0.775)], 0.016, MOUTH)
            d.ellipse(0.5, 0.815, 0.08, 0.02, LIP)
        return d.tile()
    return paint


def _stylized(smile):
    def paint(n, rng):
        d = _Decal(n)
        for s in (-1, 1):
            cx = 0.5 + s * 0.2
            _eye(d, cx, 0.5, 0.1, 0.085, (60, 110, 170), 0.06, lid_w=0.02)
            d.line([(0.5 + s * 0.1, 0.355), (cx, 0.33), (0.5 + s * 0.31, 0.36)], 0.028, BROW)
        if smile:
            d.arc(0.5, 0.7, 0.15, 0.1, 15, 165, 0.022, MOUTH)
        else:
            d.line([(0.42, 0.78), (0.58, 0.78)], 0.02, MOUTH)
        return d.tile()
    return paint


def _chibi(happy):
    def paint(n, rng):
        d = _Decal(n)
        for s in (-1, 1):
            cx = 0.5 + s * 0.22
            if happy:  # closed, smiling eyes
                d.arc(cx, 0.6, 0.1, 0.08, 200, 340, 0.03, LINE)
            else:
                inside = d.ellipse(cx, 0.57, 0.105, 0.15, LINE)
                d.ellipse(cx, 0.6, 0.085, 0.12, (70, 90, 200), clip=inside)
                d.ellipse(cx, 0.63, 0.06, 0.08, (40, 40, 110), clip=inside)
                d.ellipse(cx - 0.035, 0.52, 0.035, 0.04, (255, 255, 255), clip=inside)
                d.ellipse(cx + 0.04, 0.66, 0.018, 0.02, (255, 255, 255), clip=inside)
            d.ellipse(cx + s * 0.06, 0.76, 0.06, 0.03, (236, 140, 150))  # blush
            d.line([(cx - 0.07, 0.36), (cx + 0.07, 0.355)], 0.022, BROW)
        if happy:
            mouth = d.ellipse(0.5, 0.79, 0.07, 0.06, MOUTH)
            d.ellipse(0.5, 0.83, 0.045, 0.03, (220, 100, 110), clip=mouth)
            d.paint(mouth & (d.y < 0.79), MOUTH)
        else:
            d.arc(0.5, 0.77, 0.05, 0.035, 20, 160, 0.018, MOUTH)
        return d.tile()
    return paint


face_real = _realistic(False)
face_real_stern = _realistic(True)
face_stylized = _stylized(False)
face_stylized_smile = _stylized(True)
face_chibi = _chibi(False)
face_chibi_happy = _chibi(True)


# --------------------------------------------------------------------------- cloth

def cloth_white(n, rng):
    return _weave(n, rng, C["cloth_white"])


def cloth_black(n, rng):
    return _weave(n, rng, C["cloth_black"], 0.2)


def cloth_grey(n, rng):
    return _weave(n, rng, C["cloth_grey"])


def cloth_brown(n, rng):
    return _weave(n, rng, C["cloth_brown"])


def cloth_tan(n, rng):
    return _weave(n, rng, C["cloth_tan"])


def cloth_yellow(n, rng):
    return _weave(n, rng, C["cloth_yellow"])


def cloth_orange(n, rng):
    return _weave(n, rng, C["cloth_orange"])


def cloth_teal(n, rng):
    return _weave(n, rng, C["cloth_teal"])


def cloth_navy(n, rng):
    return _weave(n, rng, C["cloth_navy"], 0.2)


def cloth_maroon(n, rng):
    return _weave(n, rng, C["cloth_maroon"])


def cloth_olive(n, rng):
    return _weave(n, rng, C["cloth_olive"])


def linen(n, rng):
    return _weave(n, rng, C["linen"], 0.16, 24)


def denim(n, rng):
    x, y = _xy(n)
    twill = (np.sin((x + y) * 48 * math.pi) * 0.5 + 0.5)
    img = shade(_fill(n, C["denim"]), 0.85 + 0.12 * twill + 0.18 * (fbm(n, rng, 3, 4) - 0.5))
    fade = fbm(n, rng, 2, 3)
    img = img + 40 * np.clip(fade - 0.55, 0, 1)[..., None]
    return img + speckle(n, rng, 6)[:, :, None]


def plaid(n, rng):
    """Red tartan: broad dark bands and thin light lines, both ways."""
    x, y = _xy(n)

    def bands(t):
        t = t * 2 % 1.0
        return ((t < 0.3).astype(float) * 0.55 + ((t > 0.62) & (t < 0.66)).astype(float) * -0.6)
    img = _fill(n, C["plaid"])
    img = shade(img, 1.0 - 0.25 * bands(x)[..., None] - 0.25 * bands(y)[..., None])
    return _grain(img, rng, 0.05)


def pinstripe(n, rng):
    x, y = _xy(n)
    img = _weave(n, rng, C["pinstripe"], 0.06)
    stripe = (x * 6 % 1.0) < 0.09
    img[stripe] = img[stripe] * 0.3 + 140
    return img


def camo_cloth(n, rng):
    f1 = fbm(n, rng, 3, 3)
    f2 = fbm(n, rng, 4, 3)
    img = _fill(n, (110, 112, 78))
    img[f1 > 0.55] = (70, 80, 50)
    img[f2 > 0.62] = (130, 108, 72)
    img[(f1 < 0.36) & (f2 < 0.45)] = (44, 46, 36)
    return _grain(img, rng, 0.05)


def knit(n, rng):
    """Rows of V-shaped stitches."""
    x, y = _xy(n)
    k = 12
    fx, fy = x * k % 1.0, y * k % 1.0
    v = np.abs(fx - 0.5) * 2 - fy
    img = shade(_fill(n, C["knit"]), 0.82 + 0.25 * np.clip(1 - np.abs(v) * 2, 0, 1))
    return _grain(img, rng, 0.05)


def hi_vis(n, rng):
    """Fluorescent yellow with two silver reflective bands across."""
    x, y = _xy(n)
    img = _weave(n, rng, C["hi_vis"], 0.06)
    band = ((y > 0.28) & (y < 0.38)) | ((y > 0.62) & (y < 0.72))
    img[band] = _brushed(n, rng, (200, 204, 210), 0.08)[band]
    return img


def tech_suit(n, rng):
    """Dark padded suit fabric with seams and a thin bright piping line."""
    x, y = _xy(n)
    img = _weave(n, rng, C["tech_suit"], 0.12, 20)
    seam = (np.abs(x - 0.5) < 0.012) | (np.abs(y - 0.25) < 0.012) | (np.abs(y - 0.75) < 0.012)
    img[seam] *= 0.5
    pipe = np.abs(x - 0.47) < 0.012
    img[pipe] = (70, 210, 240)
    return img


def _trim(n, rng, base, metal):
    """An embroidered band: metal thread edges and a row of diamonds."""
    x, y = _xy(n)
    img = _weave(n, rng, base, 0.1)
    edge = (np.abs(y - 0.12) < 0.05) | (np.abs(y - 0.88) < 0.05)
    diamond = (np.abs((x * 4 % 1.0) - 0.5) + np.abs(y - 0.5) * 1.2) < 0.3
    hole = (np.abs((x * 4 % 1.0) - 0.5) + np.abs(y - 0.5) * 1.2) < 0.13
    img[edge | (diamond & ~hole)] = _brushed(n, rng, metal, 0.15)[edge | (diamond & ~hole)]
    return img


def trim_gold(n, rng):
    return _trim(n, rng, (110, 30, 40), C["trim_gold"])


def trim_silver(n, rng):
    return _trim(n, rng, (30, 40, 80), C["trim_silver"])


# --------------------------------------------------------------------------- leather and fur

def _leather(n, rng, colour):
    f1, f2, _ = worley(n, 18, rng)
    img = shade(_fill(n, colour), 0.88 + 0.16 * np.clip(f2 - f1, 0, 1) + 0.12 * (fbm(n, rng, 3, 4) - 0.5))
    scuff = fbm(n, rng, 4, 4) > 0.7
    img[scuff] = img[scuff] * 1.15 + 8
    return img + speckle(n, rng, 4)[:, :, None]


def leather_dark(n, rng):
    return _leather(n, rng, C["leather_dark"])


def leather_red(n, rng):
    return _leather(n, rng, C["leather_red"])


def suede(n, rng):
    return shade(_fill(n, C["suede"]), 0.9 + 0.2 * fbm(n, rng, 5, 5)) + speckle(n, rng, 10)[:, :, None]


def fur(n, rng):
    tufts = value_noise_aniso(n, 6, 30, rng)
    img = shade(_fill(n, C["fur"]), 0.6 + 0.6 * tufts + 0.25 * (fbm(n, rng, 3, 3) - 0.5))
    return img + speckle(n, rng, 14)[:, :, None]


# --------------------------------------------------------------------------- armour and metal

def chainmail(n, rng):
    """Interlocking rings, rows offset by half a ring."""
    x, y = _xy(n)
    k = 10
    row = np.floor(y * k)
    fx = (x * k + row * 0.5) % 1.0 - 0.5
    fy = y * k % 1.0 - 0.5
    r = np.hypot(fx, fy * 1.2)
    ring_ = (r > 0.22) & (r < 0.42)
    img = _fill(n, (36, 36, 40))
    lit = shade(_fill(n, C["chainmail"]), 0.8 + 0.5 * np.clip(-fy, 0, 1))
    img[ring_] = lit[ring_]
    return img + speckle(n, rng, 4)[:, :, None]


def plate(n, rng):
    return _polished(n, rng, C["plate"])


def plate_dark(n, rng):
    return _polished(n, rng, C["plate_dark"])


def plate_gold(n, rng):
    return _polished(n, rng, C["plate_gold"])


def steel(n, rng):
    return _brushed(n, rng, C["steel"])


def silver(n, rng):
    return _brushed(n, rng, C["silver"], 0.12)


def blade(n, rng):
    """Bright steel with a polished bevel along every border, so an edge
    catches the light whichever way the blade's faces are mapped."""
    x, y = _xy(n)
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    img = _brushed(n, rng, C["blade"], 0.1)
    return shade(img, 0.85 + 0.35 * np.clip(1 - edge / 0.12, 0, 1))


def blade_glow(n, rng):
    x, y = _xy(n)
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    core = rgb(C["blade_glow"])[0, 0]
    t = np.clip(1 - edge / 0.3, 0, 1)
    img = core * (0.55 + 0.25 * fbm(n, rng, 2, 3, stretch=(6, 1)))[..., None]
    return np.clip(img + 255 * 0.5 * t[..., None] ** 2, 0, 255)


def wood_light(n, rng):
    grain = fbm(n, rng, 2, 5, stretch=(10, 1))
    rings = np.sin(grain * 30) * 0.5 + 0.5
    img = shade(_fill(n, C["wood_light"]), 0.82 + 0.16 * rings + 0.1 * grain)
    return img + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- gems, magic and potions

def _gem(n, rng, colour):
    """Facets: flat-shaded cells with a bright rim and a few glints."""
    f1, f2, cell = worley(n, 4, rng)
    tone = (cell % 7) / 6.0
    img = shade(_fill(n, colour), 0.55 + 0.7 * tone)
    rim = (f2 - f1) < 0.06
    img[rim] = img[rim] * 0.6 + 100
    glint = rng.random((n, n)) > 0.996
    img[glint] = 255
    return np.clip(img, 0, 255)


def gem_red(n, rng):
    return _gem(n, rng, C["gem_red"])


def gem_blue(n, rng):
    return _gem(n, rng, C["gem_blue"])


def gem_green(n, rng):
    return _gem(n, rng, C["gem_green"])


def gem_purple(n, rng):
    return _gem(n, rng, C["gem_purple"])


def gem_yellow(n, rng):
    return _gem(n, rng, C["gem_yellow"])


def _magic(n, rng, colour):
    swirl = fbm(n, rng, 3, 4)
    wisps = np.abs(np.sin(swirl * 14)) ** 6
    c = rgb(colour)[0, 0]
    return np.clip(c * (0.55 + 0.45 * swirl)[..., None] + 255 * 0.45 * wisps[..., None], 0, 255)


def magic_blue(n, rng):
    return _magic(n, rng, C["magic_blue"])


def magic_purple(n, rng):
    return _magic(n, rng, C["magic_purple"])


def magic_green(n, rng):
    return _magic(n, rng, C["magic_green"])


def _potion(n, rng, colour):
    """Liquid seen through glass: darker at the bottom, bubbles, a highlight."""
    x, y = _xy(n)
    img = shade(_fill(n, colour), 0.65 + 0.5 * (1 - y)[..., None] ** 1.5)
    f1, _, _ = worley(n, 7, rng)
    bubble = (f1 > 0.12) & (f1 < 0.2) & (fbm(n, rng, 3, 2) > 0.55)
    img[bubble] = img[bubble] * 0.5 + 120
    shine = np.abs(x - 0.25) < 0.05
    img[shine] = img[shine] * 0.5 + 125
    return img


def potion_red(n, rng):
    return _potion(n, rng, C["potion_red"])


def potion_blue(n, rng):
    return _potion(n, rng, C["potion_blue"])


def potion_green(n, rng):
    return _potion(n, rng, C["potion_green"])


def potion_purple(n, rng):
    return _potion(n, rng, C["potion_purple"])


# --------------------------------------------------------------------------- paper, books and food

def parchment(n, rng):
    x, y = _xy(n)
    img = shade(_fill(n, C["parchment"]), 0.9 + 0.15 * fbm(n, rng, 3, 5))
    stain = fbm(n, rng, 2, 4) > 0.64
    img[stain] *= 0.86
    lines = ((y * 10 % 1.0) < 0.06) & (x > 0.15) & (x < 0.85) & (y > 0.15) & (y < 0.85)
    img[lines] = img[lines] * 0.55
    return img


def pages(n, rng):
    """Page edges: many thin lines along u."""
    x, y = _xy(n)
    lines = value_noise_aniso(n, 40, 1, rng)
    return shade(_fill(n, C["pages"]), 0.8 + 0.25 * lines) + speckle(n, rng, 4)[:, :, None]


def _book(n, rng, colour):
    """A leather cover with a gilt frame and a centre lozenge."""
    x, y = _xy(n)
    img = _leather(n, rng, colour)
    frame = ((np.abs(x - 0.5) > 0.36) & (np.abs(x - 0.5) < 0.4) & (np.abs(y - 0.5) < 0.4)) | \
            ((np.abs(y - 0.5) > 0.36) & (np.abs(y - 0.5) < 0.4) & (np.abs(x - 0.5) < 0.4))
    loz = (np.abs(x - 0.5) + np.abs(y - 0.5) * 0.7) < 0.14
    gilt = _brushed(n, rng, C["trim_gold"], 0.15)
    img[frame | loz] = gilt[frame | loz]
    return img


def book_red(n, rng):
    return _book(n, rng, C["book_red"])


def book_blue(n, rng):
    return _book(n, rng, C["book_blue"])


def book_brown(n, rng):
    return _book(n, rng, C["book_brown"])


def bread(n, rng):
    x, y = _xy(n)
    img = shade(_fill(n, C["bread"]), 0.8 + 0.3 * fbm(n, rng, 4, 4))
    score = (np.abs((x + y * 0.3) * 3 % 1.0 - 0.5) < 0.05)
    img[score] = img[score] * 0.6 + 90
    return img + speckle(n, rng, 10)[:, :, None]


def cheese(n, rng):
    f1, _, _ = worley(n, 5, rng)
    img = shade(_fill(n, C["cheese"]), 0.92 + 0.1 * fbm(n, rng, 3, 3))
    hole = f1 < 0.18
    img[hole] *= 0.72
    return img


def apple(n, rng):
    x, y = _xy(n)
    img = shade(_fill(n, C["apple"]), 0.8 + 0.35 * value_noise_aniso(n, 2, 20, rng))
    blush = np.clip((fbm(n, rng, 3, 2) - 0.6) * 4, 0, 1)
    img = img * (1 - blush[..., None] * 0.5) + rgb((210, 170, 60))[0, 0] * blush[..., None] * 0.5
    dots = rng.random((n, n)) > 0.985
    img[dots] = img[dots] * 0.6 + 100
    return img


def meat(n, rng):
    fat = np.abs(np.sin(fbm(n, rng, 3, 4) * 10)) > 0.97
    img = shade(_fill(n, C["meat"]), 0.85 + 0.25 * fbm(n, rng, 4, 3))
    img[fat] = (236, 214, 196)
    return img


def coin(n, rng):
    """A stamped face: a raised rim and a crowned star in the middle."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    img = _brushed(n, rng, C["coin"], 0.08)
    img[(r > 0.36) & (r < 0.42)] *= 1.18
    a = np.arctan2(y - 0.5, x - 0.5)
    star = r < 0.17 + 0.09 * np.cos(5 * a)
    img[star] *= 1.2
    img[(r > 0.42)] *= 0.85
    return np.clip(img, 0, 255)


# --------------------------------------------------------------------------- insignia

def _crest(n, rng, field, device):
    """A heraldic field with a centred device (fills the whole tile, so a
    tabard or banner can use any part of it)."""
    x, y = _xy(n)
    img = _weave(n, rng, field, 0.08)
    gold = _brushed(n, rng, C["trim_gold"], 0.12)
    if device == "cross":
        m = (np.abs(x - 0.5) < 0.08) | (np.abs(y - 0.45) < 0.08)
        m &= (np.abs(x - 0.5) < 0.32) & (np.abs(y - 0.45) < 0.32)
    else:  # a chevron under a star
        m = (np.abs(np.abs(x - 0.5) * 0.9 - (0.7 - y)) < 0.07) & (y > 0.4) & (y < 0.78)
        r = np.hypot(x - 0.5, y - 0.26)
        a = np.arctan2(y - 0.26, x - 0.5)
        m |= r < 0.07 + 0.05 * np.cos(5 * a + math.pi / 2)
    img[m] = gold[m]
    return img


def crest_red(n, rng):
    return _crest(n, rng, C["crest_red"], "cross")


def crest_blue(n, rng):
    return _crest(n, rng, C["crest_blue"], "chevron")


def badge(n, rng):
    """A gold shield badge on dark uniform cloth."""
    x, y = _xy(n)
    img = _weave(n, rng, C["cloth_navy"], 0.15)
    shield = (np.abs(x - 0.5) < 0.3 - np.clip(y - 0.55, 0, 1) * 0.8) & (y > 0.18) & (y < 0.86)
    img[shield] = _brushed(n, rng, C["badge"], 0.12)[shield]
    inner = (np.abs(x - 0.5) < 0.16 - np.clip(y - 0.55, 0, 1) * 0.5) & (y > 0.3) & (y < 0.7)
    img[inner] *= 0.75
    return img


def star_badge(n, rng):
    """A six-pointed star with ball tips on leather."""
    x, y = _xy(n)
    img = _leather(n, rng, atlas.KITBASH_COLOURS["leather"])
    r = np.hypot(x - 0.5, y - 0.5)
    a = np.arctan2(y - 0.5, x - 0.5)
    star = r < 0.2 + 0.14 * np.abs(np.cos(3 * a)) ** 3
    for k in range(6):
        t = k * math.pi / 3
        star |= np.hypot(x - 0.5 - 0.35 * math.cos(t), y - 0.5 - 0.35 * math.sin(t)) < 0.05
    img[star] = _brushed(n, rng, C["star_badge"], 0.12)[star]
    return img


def medic_cross(n, rng):
    """First aid: a white cross on green."""
    x, y = _xy(n)
    img = _weave(n, rng, (30, 140, 80), 0.06)
    cross = ((np.abs(x - 0.5) < 0.1) & (np.abs(y - 0.5) < 0.3)) | ((np.abs(y - 0.5) < 0.1) & (np.abs(x - 0.5) < 0.3))
    img[cross] = (240, 240, 236)
    return img


def visor(n, rng):
    x, y = _xy(n)
    c = rgb(C["visor"])[0, 0]
    scan = 0.75 + 0.25 * (np.sin(y * n * math.pi * 0.5) > 0)
    hud = (np.abs(y - 0.5) < 0.04) & (np.abs(x - 0.5) > 0.12) & (np.abs(x - 0.5) < 0.42)
    img = c * (scan * (0.7 + 0.3 * fbm(n, rng, 2, 3)))[..., None]
    img[hud] = 255
    return np.clip(img, 0, 255)


def polymer(n, rng):
    return shade(_fill(n, C["polymer"]), 0.9 + 0.2 * fbm(n, rng, 6, 4)) + speckle(n, rng, 6)[:, :, None]


# --------------------------------------------------------------------------- work (procibattle.work)

def coal(n, rng):
    """Black lumps with glinting facets."""
    f1, f2, _ = worley(n, 6, rng)
    edge = np.clip((f2 - f1) * 3, 0, 1)
    img = shade(_fill(n, C["coal"]), 0.6 + 0.6 * edge + 0.1 * fbm(n, rng, 4, 3))
    img[(edge > 0.6) & (fbm(n, rng, 8, 2) > 0.6)] *= 1.9
    return img + speckle(n, rng, 4)[:, :, None]


def wheat(n, rng):
    """Upright stalks and grain heads."""
    x, y = _xy(n)
    stalk = np.abs(np.sin(x * 22 * math.pi + fbm(n, rng, 3, 2) * 3)) ** 6
    img = shade(_fill(n, C["wheat"]), 0.85 + 0.25 * stalk + 0.1 * fbm(n, rng, 2, 4, stretch=(1, 6)))
    return img + speckle(n, rng, 5)[:, :, None]


def wool(n, rng):
    """Soft curly fleece."""
    f1, _, _ = worley(n, 14, rng)
    img = shade(_fill(n, C["wool"]), 0.8 + 0.22 * np.clip(1 - f1, 0, 1) + 0.08 * fbm(n, rng, 3, 3))
    return img + speckle(n, rng, 3)[:, :, None]


def clay(n, rng):
    """Smooth wet clay, faint finger marks."""
    swirl = fbm(n, rng, 2, 4, stretch=(3, 1))
    return shade(_fill(n, C["clay"]), 0.88 + 0.2 * swirl) + speckle(n, rng, 3)[:, :, None]


PAINTERS = {name: fn for name, fn in globals().items() if name in atlas.FOLK_COLOURS and callable(fn)}
