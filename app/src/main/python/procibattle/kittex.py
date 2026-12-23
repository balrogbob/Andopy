"""Atlas tiles of the "kitbash" layout: hard-surface panels and metals,
paints, vents and screens; stone, marble and carved trims; and fantasy
materials (runes, crystal, fire, stained glass, cloth, bone). Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). The kitbash parts map one tile to
about half a metre (see mesh.uv_density), so panel seams, bolts and blocks
come out the same size on every part.
"""

import math

import numpy as np

from .atlas import KITBASH_COLOURS
from .noise import fbm, mix, palette, rgb, shade, speckle, worley

C = KITBASH_COLOURS


def _xy(n):
    y, x = np.mgrid[0:n, 0:n]
    return (x + 0.5) / n, (y + 0.5) / n


def _base(n, rng, colour, var=0.08, period=4, spk=5.0):
    out = np.broadcast_to(rgb(colour), (n, n, 3)).copy()
    out = shade(out, 1.0 - var + 2 * var * fbm(n, rng, period, 4))
    return out + speckle(n, rng, spk)[:, :, None]


def _seam_lines(n, rects, width=1):
    """Masks (dark, light) of bevelled seams around rectangles (tile units)."""
    dark = np.zeros((n, n), bool)
    light = np.zeros((n, n), bool)
    for x0, y0, x1, y1 in rects:
        a, b = int(round(x0 * n)), int(round(x1 * n))
        c, d = int(round(y0 * n)), int(round(y1 * n))
        dark[c:c + width, a:b] = True
        dark[c:d, a:a + width] = True
        light[min(d - 1, n - 1):d, a:b] = True
        light[c:d, min(b - 1, n - 1):b] = True
    return dark, light


def _split(rng, rect, depth, min_size=0.2):
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    if depth == 0 or max(w, h) < 2 * min_size:
        return [rect]
    if w >= h:
        t = x0 + w * rng.choice([0.5, 0.25, 0.75, 1 / 3, 2 / 3])
        return _split(rng, (x0, y0, t, y1), depth - 1, min_size) + _split(rng, (t, y0, x1, y1), depth - 1, min_size)
    t = y0 + h * rng.choice([0.5, 0.25, 0.75, 1 / 3, 2 / 3])
    return _split(rng, (x0, y0, x1, t), depth - 1, min_size) + _split(rng, (x0, t, x1, y1), depth - 1, min_size)


def _bolt(img, cx, cy, r, colour=None):
    n = img.shape[0]
    x, y = _xy(n)
    d = np.hypot(x - cx, y - cy)
    head = d < r
    if not head.any():  # too small to show at this tile size
        return img
    base = img[head].mean(0) if colour is None else np.asarray(colour, float)
    shade_ = 1.0 + 0.5 * np.clip((cy - y) - (x - cx), -r, r)[head] / max(r, 1e-6)
    img[head] = base * shade_[:, None] * 0.9
    img[(d >= r) & (d < r * 1.5)] *= 0.75
    return img


def _seam(img, rects, amount=0.55, bevel=1.18):
    n = img.shape[0]
    dark, light = _seam_lines(n, rects)
    img[dark] *= amount
    img[light & ~dark] *= bevel
    return img


def _wear(img, rng, colour=(170, 172, 176), amount=0.12):
    """Scratches and chipped edges showing bare metal."""
    n = img.shape[0]
    chips = fbm(n, rng, 8, 3) > 1 - amount
    img[chips] = mix(img[chips], rgb(colour)[0, 0], 0.7)
    return img


# --------------------------------------------------------------------------- hard surface

def _panels(n, rng, colour, depth=3, bolts=True):
    out = _base(n, rng, colour)
    rects = _split(rng, (0.0, 0.0, 1.0, 1.0), depth)
    _seam(out, rects)
    if bolts:
        for x0, y0, x1, y1 in rects:
            if (x1 - x0) > 0.3 and (y1 - y0) > 0.3 and rng.random() < 0.6:
                for bx, by in ((x0 + 0.05, y0 + 0.05), (x1 - 0.05, y0 + 0.05), (x0 + 0.05, y1 - 0.05),
                               (x1 - 0.05, y1 - 0.05)):
                    _bolt(out, bx, by, 0.018)
    return out


def panel_light(n, rng):
    return _wear(_panels(n, rng, C["panel_light"]), rng, (210, 212, 214), 0.05)


def panel_dark(n, rng):
    return _wear(_panels(n, rng, C["panel_dark"]), rng, (130, 134, 140), 0.06)


def panel_lines(n, rng):
    out = _base(n, rng, C["panel_lines"])
    _seam(out, [(i / 2, j / 2, (i + 1) / 2, (j + 1) / 2) for i in range(2) for j in range(2)])
    for k in range(8):  # rivet rows along the seams
        t = (k + 0.5) / 8
        for x, y in ((t, 0.04), (t, 0.54), (0.04, t), (0.54, t)):
            _bolt(out, x, y, 0.009)
    return out


def plate_bolted(n, rng):
    out = _base(n, rng, C["plate_bolted"], 0.1)
    _seam(out, [(0.0, 0.0, 1.0, 1.0)], 0.45, 1.25)
    for k in range(6):
        t = 0.08 + 0.84 * k / 5
        for x, y in ((t, 0.07), (t, 0.93), (0.07, t), (0.93, t)):
            _bolt(out, x, y, 0.022)
    return _wear(out, rng, (176, 178, 182), 0.08)


def tread_plate(n, rng):
    x, y = _xy(n)
    out = _base(n, rng, C["tread_plate"], 0.06)
    k = 6
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    odd = (np.floor(x * k) + np.floor(y * k)) % 2 == 1
    ax = np.where(odd, (fx - 0.5) + (fy - 0.5), (fx - 0.5) - (fy - 0.5))
    bx = np.where(odd, (fx - 0.5) - (fy - 0.5), (fx - 0.5) + (fy - 0.5))
    raised = (np.abs(ax) < 0.34) & (np.abs(bx) < 0.09)
    out[raised] *= 1.22
    edge = (np.abs(ax) < 0.36) & (np.abs(bx) < 0.12) & ~raised
    out[edge] *= 0.7
    return out


def vent(n, rng):
    x, y = _xy(n)
    out = _base(n, rng, (96, 100, 104), 0.05)
    k = 8
    fy = (y * k) % 1.0
    slot = (fy > 0.25) & (fy < 0.75) & (x > 0.08) & (x < 0.92)
    out[slot] = rgb((18, 18, 20))[0, 0] + 30 * (fy[slot] - 0.25)[:, None]
    out[(np.abs(fy - 0.22) < 0.04) & (x > 0.08) & (x < 0.92)] *= 1.3
    _seam(out, [(0.0, 0.0, 1.0, 1.0)])
    return out


def louvre(n, rng):
    x, y = _xy(n)
    k = 6
    fy = (y * k) % 1.0
    out = _base(n, rng, C["louvre"], 0.05)
    out = shade(out, 0.55 + 0.75 * fy)  # each slat lit at the top, shadowed below
    out[fy < 0.08] *= 0.35
    _seam(out, [(0.0, 0.0, 1.0, 1.0)])
    return out


def hex_mesh(n, rng):
    x, y = _xy(n)
    out = _base(n, rng, (120, 124, 128), 0.05)
    k = 6
    # hexagonal lattice: distance to the nearest of two offset rectangular grids
    sx, sy = x * k, y * k * 2 / math.sqrt(3)
    best = np.full(x.shape, 9.0)
    for ox, oy in ((0.0, 0.0), (0.5, 0.5)):
        dx = (sx + ox) % 1.0 - 0.5
        dy = ((sy + oy) % 1.0 - 0.5) * math.sqrt(3) / 2
        best = np.minimum(best, np.maximum(np.abs(dx) * 0.866 + np.abs(dy) * 0.5, np.abs(dy)))
    hole = best < 0.3
    out[hole] = rgb((14, 14, 16))[0, 0]
    out[(best >= 0.3) & (best < 0.34)] *= 0.7
    return out


def carbon(n, rng):
    x, y = _xy(n)
    k = 16
    cx, cy = np.floor(x * k), np.floor(y * k)
    weave = ((cx + cy) % 2 == 0)
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    t = np.where(weave, np.sin(fx * math.pi), np.sin(fy * math.pi))
    out = np.broadcast_to(rgb(C["carbon"]), (n, n, 3)) * (0.7 + 0.6 * t[..., None])
    return out + speckle(n, rng, 3)[:, :, None]


def _metal(n, rng, colour, streak=0.18, spk=6):
    brushed = fbm(n, rng, 2, 4, stretch=(1, 12))
    out = np.broadcast_to(rgb(colour), (n, n, 3)) * (1 - streak + 2 * streak * brushed[..., None])
    return out + speckle(n, rng, spk)[:, :, None]


def chrome(n, rng):
    x, y = _xy(n)
    t = np.clip(y + 0.08 * fbm(n, rng, 2, 3), 0, 1)
    sky = palette(t, [(0.0, (236, 242, 248)), (0.42, (170, 186, 204)), (0.5, (70, 72, 76)),
                      (0.62, (130, 120, 108)), (1.0, (200, 196, 190))])
    return sky + speckle(n, rng, 3)[:, :, None]


def brass(n, rng):
    return _metal(n, rng, C["brass"])


def copper(n, rng):
    out = _metal(n, rng, C["copper"])
    patina = fbm(n, rng, 5, 4) > 0.68
    out[patina] = mix(out[patina], rgb((90, 160, 130))[0, 0], 0.6)
    return out


def gold(n, rng):
    x, y = _xy(n)
    out = _metal(n, rng, C["gold"], 0.12)
    return shade(out, 0.85 + 0.3 * np.abs(np.sin((x + y) * math.pi * 2)))


def bronze(n, rng):
    return _metal(n, rng, C["bronze"], 0.2)


def iron(n, rng):
    out = _base(n, rng, C["iron"], 0.18, 6, 10)
    pits = worley(n, 12, rng)[0] < 0.08
    out[pits] *= 0.6
    return out


def _paint(n, rng, colour):
    out = _base(n, rng, colour, 0.05)
    _seam(out, [(0.0, 0.0, 1.0, 1.0), (0.0, 0.0, 0.5, 1.0)], 0.6, 1.12)
    return _wear(out, rng, (150, 152, 156), 0.05)


def decal_marks(n, rng):
    from .urbantex import _text
    out = _base(n, rng, C["decal_marks"], 0.05)
    _seam(out, [(0.0, 0.0, 1.0, 1.0)])
    code = f"{rng.choice(list('ABCDEFHKMRX'))}{rng.integers(1, 99):02d}"
    _text(out, code, (26, 26, 30), 0.34, 0.28, 0.5, 0.26)       # stencilled black: it shows on grey
    x, y = _xy(n)
    stripe = (np.abs(y - 0.72) < 0.1) & (((x - y) * 6) % 1.0 < 0.5)  # hazard band
    out[stripe] = rgb((230, 186, 30))[0, 0]
    out[(np.abs(y - 0.72) < 0.1) & ~stripe] = rgb((30, 30, 32))[0, 0]
    arrow = (np.abs(x - 0.8) < 0.06) & (y > 0.16) & (y < 0.44) | \
            ((y < 0.24) & (np.abs(x - 0.8) < (0.24 - y) * 1.3) & (y > 0.06))
    out[arrow] = rgb((238, 238, 232))[0, 0]
    return out


def screen(n, rng):
    x, y = _xy(n)
    out = np.broadcast_to(rgb((8, 26, 30)), (n, n, 3)).copy()
    c = rgb(C["screen"])[0, 0]
    for k in range(7):  # lines of "text"
        y0 = 0.1 + k * 0.07
        w = 0.2 + 0.6 * rng.random()
        out[(np.abs(y - y0) < 0.018) & (x > 0.08) & (x < 0.08 + w)] = c * 0.85
    wave = 0.78 + 0.1 * np.sin(x * 18 + rng.random() * 6) * np.sin(x * 5)
    out[np.abs(y - wave) < 0.012] = c
    out[(np.abs(y - 0.78) < 0.004)] = c * 0.5
    frame = (x < 0.04) | (x > 0.96) | (y < 0.04) | (y > 0.96)
    out[frame] = c * 0.6
    scan = 0.9 + 0.1 * (np.floor(y * n) % 2)
    return out * scan[..., None]


def light_strip(n, rng):
    x, y = _xy(n)
    c = rgb(C["light_strip"])[0, 0]
    band = np.clip(1 - np.abs(y - 0.5) / 0.22, 0, 1)
    out = np.broadcast_to(rgb((30, 40, 50)), (n, n, 3)) * (1 - band[..., None]) + c * band[..., None]
    out += 255 * 0.4 * (band ** 4)[..., None]
    return np.clip(out, 0, 255)


def hose(n, rng):
    x, y = _xy(n)
    rib = np.abs(np.sin(x * math.pi * 10))  # ribs run around the hose (u is along it)
    out = np.broadcast_to(rgb(C["hose"]), (n, n, 3)) * (0.6 + 0.7 * rib[..., None])
    return out + speckle(n, rng, 4)[:, :, None]


def cable(n, rng):
    x, y = _xy(n)
    out = _base(n, rng, C["cable"], 0.1, 3, 3)
    out[(np.abs(y - 0.5) < 0.06)] = rgb((180, 50, 40))[0, 0]  # a tracer stripe along u
    return out


def heat(n, rng):
    x, y = _xy(n)
    t = np.clip(x + 0.1 * fbm(n, rng, 3, 3), 0, 1)
    return palette(t, [(0.0, (160, 160, 164)), (0.35, (200, 170, 100)), (0.6, (130, 80, 120)),
                       (0.8, (70, 80, 160)), (1.0, (60, 60, 70))]) + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- stone and wood

def marble(n, rng):
    x, y = _xy(n)
    f = fbm(n, rng, 3, 5)
    vein = np.abs(np.sin((x * 3 + y * 1.5 + f * 4) * math.pi))
    out = np.broadcast_to(rgb(C["marble"]), (n, n, 3)) * (0.9 + 0.1 * f[..., None])
    dark = (vein < 0.06)[..., None]
    return np.where(dark, out * 0.72, out) + speckle(n, rng, 3)[:, :, None]


def sandstone(n, rng):
    x, y = _xy(n)
    strata = fbm(n, rng, 2, 4, stretch=(1, 8))
    out = palette(np.clip(strata * 0.8 + 0.2 * np.sin(y * 20), 0, 1),
                  [(0.0, (178, 140, 96)), (0.5, (208, 172, 122)), (1.0, (226, 196, 150))])
    return out + speckle(n, rng, 8)[:, :, None]


def _blocks(n, rng, colour, rows=4, cols=2, mortar=(88, 84, 78), var=0.14):
    x, y = _xy(n)
    r = np.floor(y * rows)
    xs = x * cols + 0.5 * (r % 2)
    c = np.floor(xs)
    tone = ((np.sin((c * 7.1 + r * 13.7) * 12.9898) * 43758.5453) % 1.0)
    out = _base(n, rng, colour, 0.08)
    out = shade(out, 1 - var + 2 * var * tone)
    fx, fy = xs % 1.0, (y * rows) % 1.0
    joint = (fx < 0.03) | (fy < 0.05)
    out[joint] = rgb(mortar)[0, 0]
    out[(fy > 0.05) & (fy < 0.1) & ~joint] *= 1.12  # lit top edge of each block
    out[(fy > 0.92)] *= 0.85
    return out


def ashlar(n, rng):
    return _blocks(n, rng, C["ashlar"])


def carved(n, rng):
    """Stone with a raised geometric relief: a lozenge lattice in a border."""
    x, y = _xy(n)
    out = _base(n, rng, C["carved"], 0.08)
    d = np.abs(((x + y) * 3) % 1.0 - 0.5) + np.abs(((x - y) * 3) % 1.0 - 0.5)
    ridge = np.abs(d - 0.5) < 0.07
    out[ridge] *= 1.2
    out[(np.abs(d - 0.5) >= 0.07) & (np.abs(d - 0.5) < 0.11) & (d > 0.5)] *= 0.7
    border = (np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.08)
    out[border] = shade(_base(n, rng, C["carved"], 0.05), 1.08)[border]
    out[np.abs(np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) - 0.085) < 0.012] *= 0.65
    return out


def slate(n, rng):
    x, y = _xy(n)
    rows = 5
    r = np.floor(y * rows)
    xs = x * 4 + 0.5 * (r % 2)
    out = _base(n, rng, C["slate"], 0.12, 6)
    tone = (np.sin((np.floor(xs) * 3.1 + r * 7.7) * 12.9898) * 43758.5453) % 1.0
    out = shade(out, 0.85 + 0.25 * tone)
    fy = (y * rows) % 1.0
    out = shade(out, 0.75 + 0.35 * fy)  # each row's lower edge overlaps the next
    out[(xs % 1.0) < 0.04] *= 0.6
    return out


def moss_stone(n, rng):
    out = _blocks(n, rng, (128, 124, 114), 3, 2)
    moss = fbm(n, rng, 4, 5)
    x, y = _xy(n)
    m = (moss + (1 - y) * 0.25) > 0.68
    out[m] = mix(out[m], rgb((70, 108, 46))[0, 0] * (0.8 + 0.4 * moss[m][:, None]), 0.85)
    return out


def terracotta(n, rng):
    return _base(n, rng, C["terracotta"], 0.12, 5, 10)


def _wood(n, rng, colour):
    x, y = _xy(n)
    grain = fbm(n, rng, 2, 5, stretch=(10, 1))  # grain runs along v (up the post)
    rings = np.abs(np.sin((grain * 6 + x * 3) * math.pi))
    out = np.broadcast_to(rgb(colour), (n, n, 3)) * (0.78 + 0.3 * rings[..., None])
    return out + speckle(n, rng, 5)[:, :, None]


def dark_wood(n, rng):
    return _wood(n, rng, C["dark_wood"])


def oak(n, rng):
    return _wood(n, rng, C["oak"])


# --------------------------------------------------------------------------- fantasy

def rune_glow(n, rng):
    x, y = _xy(n)
    out = _blocks(n, rng, (52, 54, 62), 2, 1, (24, 24, 28), 0.06)
    glow = np.zeros((n, n))
    for k in range(3):  # three glyphs of random strokes
        cx, cy = 0.2 + 0.3 * k, 0.5 + 0.15 * (rng.random() - 0.5)
        for _ in range(3):
            a = rng.random() * math.pi
            l = 0.08 + 0.06 * rng.random()
            px, py = cx + 0.05 * (rng.random() - 0.5), cy + 0.08 * (rng.random() - 0.5)
            dx, dy = math.cos(a) * l, math.sin(a) * l
            t = np.clip(((x - px) * dx + (y - py) * dy) / (dx * dx + dy * dy), -1, 1)
            d = np.hypot(x - px - t * dx, y - py - t * dy)
            glow = np.maximum(glow, np.clip(1 - d / 0.02, 0, 1))
        ring_d = np.abs(np.hypot(x - cx, y - cy) - 0.13)
        glow = np.maximum(glow, np.clip(1 - ring_d / 0.012, 0, 1) * (rng.random() < 0.5))
    c = rgb(C["rune_glow"])[0, 0]
    halo = np.clip(glow * 1.0, 0, 1)
    return np.clip(out * (1 - halo[..., None]) + c * halo[..., None] + 120 * (glow ** 3)[..., None], 0, 255)


def crystal(n, rng):
    f1, f2, _ = worley(n, 5, rng)
    facet = np.clip((f2 - f1) * 4, 0, 1)
    x, y = _xy(n)
    out = palette(np.clip(1 - y * 0.7 + 0.3 * facet, 0, 1),
                  [(0.0, (60, 40, 130)), (0.5, (130, 100, 230)), (1.0, (220, 210, 255))])
    out[facet < 0.06] = mix(out[facet < 0.06], rgb((255, 255, 255))[0, 0], 0.5)
    return out


def fire(n, rng):
    x, y = _xy(n)
    f = fbm(n, rng, 3, 5, stretch=(3, 1))
    t = np.clip((1 - y) * 0.9 + f * 0.6 - 0.25, 0, 1)
    return palette(t, [(0.0, (255, 250, 200)), (0.35, (255, 200, 60)), (0.7, (240, 90, 20)),
                       (1.0, (120, 20, 10))])


def stained_glass(n, rng):
    f1, f2, cell = worley(n, 5, rng)
    jewels = np.array([(170, 30, 40), (40, 70, 170), (220, 170, 40), (40, 130, 70), (120, 40, 140),
                       (220, 110, 40)], float)
    out = jewels[(cell.astype(int) * 7 + 3) % len(jewels)]
    out = out * (0.8 + 0.3 * fbm(n, rng, 4, 3))[..., None]
    lead = (f2 - f1) < 0.05
    out[lead] = rgb((30, 30, 34))[0, 0]
    return out


def leather(n, rng):
    out = _base(n, rng, C["leather"], 0.12, 8, 8)
    f1 = worley(n, 16, rng)[0]
    out[f1 < 0.12] *= 0.85
    return out


def _cloth(n, rng, colour):
    x, y = _xy(n)
    weave = 0.92 + 0.08 * ((np.floor(x * n / 2) + np.floor(y * n / 2)) % 2)
    folds = 0.8 + 0.3 * fbm(n, rng, 2, 3, stretch=(1, 3))
    out = np.broadcast_to(rgb(colour), (n, n, 3)) * (weave * folds)[..., None]
    return out + speckle(n, rng, 3)[:, :, None]


def bone(n, rng):
    out = _base(n, rng, C["bone"], 0.1, 4, 6)
    pores = worley(n, 18, rng)[0] < 0.07
    out[pores] *= 0.8
    return out


def obsidian(n, rng):
    x, y = _xy(n)
    f = fbm(n, rng, 3, 4)
    sheen = np.clip(1 - np.abs(x + y - 1 + (f - 0.5) * 0.6) * 4, 0, 1)
    out = np.broadcast_to(rgb(C["obsidian"]), (n, n, 3)) + rgb((90, 60, 140))[0, 0] * sheen[..., None] * 0.6
    return out + speckle(n, rng, 3)[:, :, None]


PAINTERS = {
    "panel_light": panel_light, "panel_dark": panel_dark, "panel_lines": panel_lines, "plate_bolted": plate_bolted,
    "tread_plate": tread_plate, "vent": vent, "louvre": louvre, "hex_mesh": hex_mesh, "carbon": carbon,
    "chrome": chrome, "brass": brass, "copper": copper, "gold": gold, "bronze": bronze, "iron": iron,
    "decal_marks": decal_marks, "screen": screen, "light_strip": light_strip, "hose": hose, "cable": cable,
    "heat": heat, "marble": marble, "sandstone": sandstone, "ashlar": ashlar, "carved": carved, "slate": slate,
    "moss_stone": moss_stone, "terracotta": terracotta, "dark_wood": dark_wood, "oak": oak,
    "rune_glow": rune_glow, "crystal": crystal, "fire": fire, "stained_glass": stained_glass,
    "leather": leather, "bone": bone, "obsidian": obsidian,
}
for _name in ("paint_red", "paint_yellow", "paint_blue", "paint_white", "paint_green", "paint_orange", "paint_black"):
    PAINTERS[_name] = (lambda c: lambda n, rng: _paint(n, rng, c))(C[_name])
for _name in ("cloth_red", "cloth_blue", "cloth_purple"):
    PAINTERS[_name] = (lambda c: lambda n, rng: _cloth(n, rng, c))(C[_name])
