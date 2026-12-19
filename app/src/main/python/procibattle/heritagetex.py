"""Atlas tiles of the heritage layout (the classical and gothic kits) that no
other atlas has. For the classical world: pitted travertine, a mosaic of
small tesserae, a fresco's painted panels, a carved inscription, a pot's
painted figure band, laurel, olive leaves and bark, a stone pine's crown,
arena sand, a galley's painted hull with its eye, purple porphyry, a grape
vine and a round bronze shield. For the gothic one: a weathered gravestone,
grave soil, wrought iron, a pointed lancet window and a warm lit one, ivy,
rotted shingles, dark manor siding, a ghostly glow, a carved lantern gourd and
a plain one, an old oil portrait of a made-up sitter and dark cemetery grass.
Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). The kits lay their models' UVs on
face by face, so these are patterns that repeat, not pictures, except the
signs, windows and the portrait.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, rgb, shade, speckle, worley
from .sitetex import _rand, _wear
from .urbantex import _cov, _fill, _xy

C = atlas.HERITAGE_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _leaves(n, rng, colour, k=7, dark=0.55, vein=None):
    """Overlapping pointed leaves in two or three shades on a dark ground."""
    x, y = _xy(n)
    out = shade(_fill(n, colour), dark + 0.1 * fbm(n, rng, 4, 3))
    for _ in range(k * k // 2):
        cx, cy = rng.random(2)
        a = rng.uniform(0, np.pi)
        dx = np.minimum(np.abs(x - cx), 1 - np.abs(x - cx)) * np.sign(0.5 - np.abs(x - cx))
        dy = np.minimum(np.abs(y - cy), 1 - np.abs(y - cy)) * np.sign(0.5 - np.abs(y - cy))
        u = dx * np.cos(a) + dy * np.sin(a)
        v = -dx * np.sin(a) + dy * np.cos(a)
        L = 0.7 / k
        inside = (np.abs(v) < (L * 0.35) * np.clip(1 - (u / L) ** 2, 0, 1)) & (np.abs(u) < L)
        out[inside] = shade(_fill(n, colour), 0.8 + 0.4 * rng.random())[inside]
        if vein is not None:
            out[inside & (np.abs(v) < 0.006)] = rgb(vein)[0, 0]
    return out + speckle(n, rng, 5)[:, :, None]


# --------------------------------------------------------------------------- classical stone and paint

def travertine(n, rng):
    """Warm cream stone in faint bands, pitted with little holes."""
    x, y = _xy(n)
    out = shade(_fill(n, C["travertine"]), 0.92 + 0.06 * np.sin((y * 9 + fbm(n, rng, 2, 3) * 2) * np.pi)
                + 0.06 * fbm(n, rng, 5, 3))
    pits = fbm(n, rng, 12, 2) > 0.7
    out[pits] = shade(_fill(n, C["travertine"]), 0.65)[pits]
    return out + speckle(n, rng, 5)[:, :, None]


def mosaic(n, rng):
    """A floor of small square tesserae: a cream field, a border of waves and a
    knot of colour in the middle."""
    x, y = _xy(n)
    k = 24
    i, j = np.floor(x * k), np.floor(y * k)
    tone = _rand(i * 13 + j * 7)
    cream = rgb((214, 200, 170))[0, 0]
    red, black, blue = rgb((160, 70, 50))[0, 0], rgb((40, 36, 34))[0, 0], rgb((60, 90, 120))[0, 0]
    out = np.ones((n, n, 3)) * cream
    cx, cy = (i + 0.5) / k - 0.5, (j + 0.5) / k - 0.5
    border = (np.abs(cx) > 0.4) | (np.abs(cy) > 0.4)
    wave = border & (np.sin((cx + cy) * 40) > 0.2)
    out[wave] = black
    r = np.hypot(cx, cy)
    knot = (r < 0.28) & (np.abs(np.sin(np.arctan2(cy, cx) * 4 + r * 20)) > 0.6)
    out[knot] = red
    out[(r < 0.1)] = blue
    out = shade(out, 0.85 + 0.25 * tone)
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    grout = (np.minimum(fx, 1 - fx) < 0.08) | (np.minimum(fy, 1 - fy) < 0.08)
    out[grout] = rgb((120, 110, 96))[0, 0]
    return out


def fresco(n, rng):
    """A painted wall: a deep red panel framed in ochre and black over a dado."""
    x, y = _xy(n)
    out = _tone(n, rng, C["fresco"], 0.85, 1.05, 3, 5)
    frame = ((np.abs(x - 0.5) > 0.38) & (np.abs(x - 0.5) < 0.42)) | ((np.abs(y - 0.42) > 0.3) & (np.abs(y - 0.42) < 0.34))
    frame &= (np.abs(x - 0.5) < 0.42) & (np.abs(y - 0.42) < 0.34)
    out[frame] = rgb((200, 160, 70))[0, 0]
    dado = y > 0.8
    out[dado] = _tone(n, rng, (40, 36, 34), 0.9, 1.1, 3, 4)[dado]
    out[np.abs(y - 0.8) < 0.012] = rgb((200, 160, 70))[0, 0]
    swag = (np.abs(y - 0.2 - 0.08 * np.sin((x - 0.12) / 0.76 * np.pi * 2) ** 2) < 0.01) & (np.abs(x - 0.5) < 0.38)
    out[swag] = rgb((90, 130, 80))[0, 0]                                 # a painted garland
    vase = np.hypot((x - 0.5) / 0.06, (y - 0.48) / 0.09) < 1
    out[vase] = rgb((230, 210, 160))[0, 0]
    return _wear(out, rng, (190, 170, 140), 0.3, bottom=False)


def inscription(n, rng):
    """Square capitals cut into pale stone in two lines (made-up words)."""
    x, y = _xy(n)
    out = _tone(n, rng, C["inscription"], 0.88, 1.06, 4, 6)
    for row, (y0, y1) in enumerate(((0.28, 0.44), (0.56, 0.72))):
        k = 7 + row
        for c in range(k):
            x0 = 0.08 + c * 0.84 / k
            w = 0.84 / k * 0.7
            cell = (x > x0) & (x < x0 + w) & (y > y0) & (y < y1)
            kind = int(rng.integers(0, 5))
            u, v = (x - x0) / w, (y - y0) / (y1 - y0)
            stroke = np.zeros_like(cell)
            if kind == 0:
                stroke = (u < 0.25) | (v < 0.2) | (v > 0.8)                     # a squared C or E
            elif kind == 1:
                stroke = (np.abs(u - 0.5) < 0.15) | (v < 0.2)                    # a T
            elif kind == 2:
                stroke = (u < 0.22) | (u > 0.78) | (np.abs(v - 0.5) < 0.12)      # an H
            elif kind == 3:
                stroke = np.abs(u - np.where(u > 0.5, 1 - v * 0.5, v * 0.5)) < 0.15   # a V
            else:
                stroke = (u < 0.22) | (np.abs(v - 0.5) < 0.12) | (v < 0.18)       # an F
            out[cell & stroke] = shade(_fill(n, C["inscription"]), 0.5)[cell & stroke]
    out[np.abs(y - 0.5) < 0.006] *= 0.85
    return out


def pottery_figure(n, rng):
    """A painted pot's band: black figures (a runner and a horse, roughly) on
    orange clay between key-pattern borders."""
    x, y = _xy(n)
    out = _tone(n, rng, C["pottery_figure"], 0.9, 1.05, 3, 4)
    black = rgb((30, 24, 20))[0, 0]
    for b in (0.12, 0.88):
        band = np.abs(y - b) < 0.06
        key = (((x * 12) % 1.0) < 0.5) ^ (np.abs(y - b) < 0.02)
        out[band & key] = black
    body = np.hypot((x - 0.35) / 0.05, (y - 0.45) / 0.12) < 1
    head = np.hypot(x - 0.36, y - 0.29) < 0.04
    legs = (np.abs(x - 0.35 - (y - 0.55) * 0.6) < 0.015) & (y > 0.55) & (y < 0.72)
    legs |= (np.abs(x - 0.35 + (y - 0.55) * 0.6) < 0.015) & (y > 0.55) & (y < 0.72)
    arm = (np.abs(y - 0.42 + (x - 0.35) * 0.5) < 0.012) & (x > 0.35) & (x < 0.5)
    horse = np.hypot((x - 0.72) / 0.12, (y - 0.48) / 0.07) < 1
    horse |= (np.abs(x - 0.84 - (0.45 - y) * 0.4) < 0.025) & (y > 0.3) & (y < 0.48)
    for lx in (0.64, 0.68, 0.76, 0.8):
        horse |= (np.abs(x - lx) < 0.012) & (y > 0.5) & (y < 0.72)
    out[body | head | legs | arm | horse] = black
    return out


def laurel(n, rng):
    """Glossy dark laurel leaves."""
    return _leaves(n, rng, C["laurel"], 6, 0.5, (90, 120, 60))


def olive_leaf(n, rng):
    """Narrow silver-green olive leaves, pale beneath."""
    out = _leaves(n, rng, C["olive_leaf"], 9, 0.6)
    return mix(out, rgb((200, 210, 190)), np.clip(fbm(n, rng, 6, 2) - 0.62, 0, 1) * 1.5)


def olive_bark(n, rng):
    """Twisted grey olive bark: deep fissures that spiral."""
    x, y = _xy(n)
    t = (x * 6 + y * 1.5 + 1.2 * fbm(n, rng, 3, 4)) % 1.0
    out = shade(_fill(n, C["olive_bark"]), 0.7 + 0.45 * np.abs(np.sin(t * np.pi)))
    return out + speckle(n, rng, 8)[:, :, None]


def stone_pine(n, rng):
    """A stone pine's flat crown: tufts of needles in dark and light green."""
    f1, f2, ids = worley(n, 7, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, C["stone_pine"]), 0.6 + 0.4 * tone + 0.3 * np.clip(0.2 - f1, 0, 1) * 4)
    out[(f2 - f1) < 0.02] *= 0.6
    return out + speckle(n, rng, 10)[:, :, None]


def arena_sand(n, rng):
    """Raked arena sand, pale and fine, with drag marks."""
    x, y = _xy(n)
    out = _tone(n, rng, C["arena_sand"], 0.9, 1.08, 4, 10)
    rake = np.abs(((y * 10 + 0.3 * fbm(n, rng, 2, 3)) % 1.0) - 0.5) < 0.04
    out[rake] *= 0.93
    return out


def galley_paint(n, rng):
    """A galley's bow: dark tarred planks, a red band and a painted eye."""
    x, y = _xy(n)
    out = _tone(n, rng, C["galley_paint"], 0.8, 1.05, 3, 6)
    seams = np.abs(((y * 8) % 1.0) - 0.5) > 0.46
    out[seams] *= 0.6
    out[np.abs(y - 0.25) < 0.06] = shade(_fill(n, (160, 50, 40)), 0.95)[np.abs(y - 0.25) < 0.06]
    d = np.hypot((x - 0.5) / 0.22, (y - 0.6) / 0.12)
    out[d < 1.0] = rgb((236, 230, 214))[0, 0]
    out[np.hypot(x - 0.5, y - 0.6) < 0.07] = rgb((40, 90, 140))[0, 0]
    out[np.hypot(x - 0.5, y - 0.6) < 0.035] = rgb((10, 10, 12))[0, 0]
    out[(np.abs(d - 1.0) < 0.08)] = rgb((20, 16, 14))[0, 0]
    return out


def porphyry(n, rng):
    """Polished purple stone speckled with pale crystals."""
    out = _tone(n, rng, C["porphyry"], 0.85, 1.1, 5, 4)
    spots = rng.random((n, n)) > 0.97
    out[spots] = rgb((210, 180, 190))[0, 0]
    return out


def grape_vine(n, rng):
    """Vine leaves with bunches of dark grapes among them."""
    x, y = _xy(n)
    out = _leaves(n, rng, C["grape_vine"], 5, 0.5, (150, 170, 90))
    for _ in range(3):
        cx, cy = rng.random(2)
        for k in range(9):
            gx = cx + (k % 3 - 1) * 0.035 + (k // 3) * 0.0
            gy = cy + (k // 3) * 0.035
            d = np.hypot(x - gx, y - gy)
            out = mix(out, rgb((70, 40, 90)), _cov(d - 0.02, n))
    return out


def bronze_shield(n, rng):
    """A round bronze shield face: a raised rim and a beaten boss."""
    x, y = _xy(n)
    d = np.hypot(x - 0.5, y - 0.5)
    out = _tone(n, rng, (60, 50, 40), 0.9, 1.05, 3, 4)
    face = d < 0.47
    metal = shade(_fill(n, C["bronze_shield"]), 0.8 + 0.35 * np.clip(0.6 - d, 0, 1) + 0.12 * fbm(n, rng, 8, 3))
    out[face] = metal[face]
    out[np.abs(d - 0.44) < 0.025] *= 1.2
    out[d < 0.1] *= 1.25
    return np.minimum(out, 255)


# --------------------------------------------------------------------------- gothic

def gravestone(n, rng):
    """Grey weathered stone, darker at the foot, freckled with lichen."""
    x, y = _xy(n)
    out = _tone(n, rng, C["gravestone"], 0.78, 1.08, 5, 10)
    out = mix(out, rgb((60, 64, 56)), np.clip(y - 0.6, 0, 1) * 0.8 * fbm(n, rng, 4, 3))
    lichen = fbm(n, rng, 9, 3) > 0.66
    out[lichen] = mix(out[lichen], rgb((170, 170, 110))[0, 0], 0.6)
    return out


def grave_soil(n, rng):
    """Dark turned earth with roots and pebbles."""
    out = _tone(n, rng, C["grave_soil"], 0.7, 1.15, 5, 14)
    roots = np.abs(fbm(n, rng, 4, 3) - 0.5) < 0.01
    out[roots] = rgb((90, 70, 50))[0, 0]
    return out


def wrought_iron(n, rng):
    """Black hammered iron, rust blooming through the paint."""
    out = _tone(n, rng, C["wrought_iron"], 0.8, 1.15, 6, 6)
    rust = fbm(n, rng, 5, 4) > 0.64
    out[rust] = mix(out[rust], rgb((110, 60, 36))[0, 0], 0.7)
    return out


def _lancet(n, rng, glass, lead=(30, 28, 30)):
    x, y = _xy(n)
    out = _tone(n, rng, (90, 88, 86), 0.85, 1.05, 4, 6)                 # stone round the window
    w = 0.32
    arch = np.where(y < 0.4, np.hypot(np.abs(x - 0.5) + w * 0.6, y - 0.4) < w * 1.6, True)
    inside = (np.abs(x - 0.5) < w) & (y > 0.08) & (y < 0.94) & arch
    panes = glass
    out[inside] = panes[inside]
    bars = inside & ((np.abs(x - 0.5) < 0.012) | (np.abs(((y * 6) % 1.0) - 0.5) > 0.47))
    out[bars] = rgb(lead)[0, 0]
    tracery = (np.abs(np.hypot(x - 0.5, y - 0.26) - 0.1) < 0.012) & inside
    out[tracery] = rgb(lead)[0, 0]
    return out


def lancet_window(n, rng):
    """A pointed gothic window: dark leaded glass in a stone frame, by day."""
    glass = shade(_fill(n, C["lancet_window"]), 0.7 + 0.4 * fbm(n, rng, 6, 3))
    return _lancet(n, rng, glass)


def window_glow(n, rng):
    """The same window lit from within by candles: warm amber panes."""
    glass = shade(_fill(n, C["window_glow"]), 0.8 + 0.3 * fbm(n, rng, 3, 3))
    return _lancet(n, rng, glass)


def ivy(n, rng):
    """Ivy: dark, many-pointed leaves crowded together."""
    return _leaves(n, rng, C["ivy"], 8, 0.35, (120, 150, 90))


def rotted_shingle(n, rng):
    """Old wooden shingles, grey and mossy, some slipped or missing."""
    x, y = _xy(n)
    rows = 6
    r = np.floor(y * rows)
    off = (r % 2) * 0.5
    i = np.floor(x * 5 + off)
    tone = _rand(i * 11 + r * 7)
    out = shade(_fill(n, C["rotted_shingle"]), 0.7 + 0.4 * tone)
    fy = (y * rows) % 1.0
    out[fy > 0.9] *= 0.5
    fx = (x * 5 + off) % 1.0
    out[np.minimum(fx, 1 - fx) < 0.03] *= 0.6
    gone = tone > 0.92
    out[gone] = rgb((30, 26, 24))[0, 0]
    moss = fbm(n, rng, 5, 3) > 0.62
    out[moss & ~gone] = mix(out[moss & ~gone], rgb((80, 96, 50))[0, 0], 0.6)
    return out


def manor_siding(n, rng):
    """Dark painted clapboard, peeling to grey wood."""
    x, y = _xy(n)
    f = (y * 8) % 1.0
    out = shade(_fill(n, C["manor_siding"]), 0.75 + 0.35 * f)
    peel = fbm(n, rng, 6, 4) > 0.64
    out[peel] = rgb((140, 130, 120))[0, 0]
    return out + speckle(n, rng, 5)[:, :, None]


def ghost_glow(n, rng):
    """A pale, cold, wavering glow."""
    x, y = _xy(n)
    t = fbm(n, rng, 3, 4, stretch=(1, 3))
    return mix(shade(_fill(n, C["ghost_glow"]), 0.7), rgb((240, 255, 250)), t * 0.7)


def jack_lantern(n, rng):
    """A carved gourd's face: triangle eyes and a jagged grin, lit from inside."""
    x, y = _xy(n)
    out = shade(_fill(n, C["pumpkin"]), 0.75 + 0.3 * np.abs(np.sin(x * np.pi * 5)))
    lit = rgb(C["jack_lantern"])[0, 0]
    for ex in (0.33, 0.67):
        eye = (y > 0.25) & (y < 0.42) & (np.abs(x - ex) < (y - 0.25) * 0.7)
        out[eye] = lit
    mouth = (np.abs(x - 0.5) < 0.28) & (y > 0.58) & (y < 0.72 - 0.06 * (np.abs(((x * 8) % 1.0) - 0.5) < 0.25))
    mouth &= y > 0.58 + 0.08 * (np.abs(x - 0.5) / 0.28) ** 2
    out[mouth] = lit
    return out


def pumpkin(n, rng):
    """Orange ribbed gourd skin."""
    x, y = _xy(n)
    out = shade(_fill(n, C["pumpkin"]), 0.7 + 0.35 * np.abs(np.sin(x * np.pi * 6)) + 0.08 * fbm(n, rng, 4, 3))
    return out + speckle(n, rng, 4)[:, :, None]


def portrait(n, rng):
    """An old oil portrait in a gilt frame: a dim made-up sitter on a dark ground."""
    x, y = _xy(n)
    out = shade(_fill(n, C["portrait"]), 0.7 + 0.4 * fbm(n, rng, 2, 4))
    face = np.hypot((x - 0.5) / 0.11, (y - 0.36) / 0.15) < 1
    out[face] = shade(_fill(n, (196, 160, 130)), 0.8 + 0.2 * (0.5 - (x - 0.5)))[face]
    hair = (np.hypot((x - 0.5) / 0.14, (y - 0.3) / 0.16) < 1) & ~face & (y < 0.4)
    out[hair] = rgb((40, 30, 24))[0, 0]
    coat = (y > 0.52) & (np.abs(x - 0.5) < 0.12 + (y - 0.52) * 0.9)
    out[coat] = shade(_fill(n, (30, 30, 40)), 1.0)[coat]
    collar = coat & (np.abs(x - 0.5) < 0.05) & (y < 0.66)
    out[collar] = rgb((210, 200, 180))[0, 0]
    for ex in (0.46, 0.54):
        out[np.hypot(x - ex, y - 0.35) < 0.012] = rgb((30, 24, 20))[0, 0]
    frame = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.08
    out[frame] = shade(_fill(n, (190, 150, 70)), 0.75 + 0.4 * fbm(n, rng, 8, 2))[frame]
    out = mix(out, rgb((60, 50, 30)), 0.15)                              # yellowed varnish
    return out


def cemetery_grass(n, rng):
    """Dark, long, damp grass gone to seed."""
    x, y = _xy(n)
    out = _tone(n, rng, C["cemetery_grass"], 0.6, 1.1, 4, 12)
    blades = np.abs(((x * 28 + 2 * fbm(n, rng, 3, 3)) % 1.0) - 0.5) < 0.12
    out[blades] *= 1.2
    return np.minimum(out, 255)


PAINTERS = {k: v for k, v in globals().items() if k in C}
