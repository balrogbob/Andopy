"""Atlas tiles of the bazaar layout (the walled market city kit) that no
other atlas has: whitewashed, pink and blue-washed lime walls, turquoise
glazed dome tiles, a star-and-cross tile mosaic, a pierced wooden screen, a
studded cedar door, arch stones in two colours, sandy cobbles, packed earth,
a flat plastered roof, blue-and-white striped awning cloth, black goat-hair
tent cloth; heaped red, yellow, green and brown spices, dates, oranges,
pomegranates and olives; a medallion carpet and a striped kilim, a hammered
brass tray, glowing coloured lamp glass and blue-glazed pottery; fig and
orange-tree leaves, oleander and bougainvillea in flower and prickly pear;
and a camel's and a donkey's coats and a pigeon's feathers. Every pattern is
geometric; nothing is writing. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down).
"""

import numpy as np

from . import atlas
from .naturetex import _foliage
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .uplandtex import _hair
from .urbantex import _fill, _xy

C = atlas.BAZAAR_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _lime(n, rng, colour):
    """A lime-washed wall: brush marks, blotches and a few chips to the earth beneath."""
    out = shade(_fill(n, colour), 0.9 + 0.08 * value_noise_aniso(n, 3, 10, rng) + 0.06 * fbm(n, rng, 3, 3))
    chips = fbm(n, rng, 7, 4) > 0.82
    out[chips] = mix(out[chips], rgb((196, 160, 120))[0, 0], 0.7)
    return out + speckle(n, rng, 3)[:, :, None]


def _heap(n, rng, colour, grain=14):
    """A heaped powder or a pile of small things: lit on top, rounded, speckled."""
    x, y = _xy(n)
    mound = np.clip(1.2 - np.hypot(x - 0.5, (y - 0.7) * 1.4) * 1.6, 0.5, 1.15)
    return shade(_fill(n, colour), mound * (0.9 + 0.15 * fbm(n, rng, 6, 3))) + speckle(n, rng, grain)[:, :, None]


def _fruit(n, rng, colour, cells, highlight, base=(60, 40, 30)):
    """Round fruit piled together: each a shaded disc with a glint, dark between."""
    f1, f2, ids = worley(n, cells, rng)
    tone = 0.85 + 0.25 * _rand(ids.astype(float))
    disc = np.clip(1.25 - f1 * 2.2, 0, 1)
    out = shade(_fill(n, colour), (0.55 + 0.6 * disc) * tone)
    glint = (f1 < 0.1)
    out[glint] = mix(out[glint], rgb(highlight)[0, 0], 0.5)
    out[(f2 - f1) < 0.04] = rgb(base)[0, 0]
    return out


# --------------------------------------------------------------------------- walls, roofs and woodwork

def whitewash_wall(n, rng):
    """Bright white lime wash over rendered mud brick."""
    return _lime(n, rng, C["whitewash_wall"])


def plaster_pink(n, rng):
    """A rose-pink lime-washed wall, faded unevenly."""
    return _lime(n, rng, C["plaster_pink"])


def plaster_blue(n, rng):
    """A wall washed indigo-blue, darker where it is fresh."""
    return _lime(n, rng, C["plaster_blue"])


def dome_tile(n, rng):
    """Turquoise glazed tiles laid in overlapping scales."""
    x, y = _xy(n)
    row = np.floor(y * 6)
    fx, fy = (x * 6 + (row % 2) * 0.5) % 1.0, (y * 6) % 1.0
    d = np.hypot(fx - 0.5, fy * 0.9)
    out = shade(_fill(n, C["dome_tile"]), 1.15 - 0.55 * np.clip(d, 0, 1))
    edge = (d > 0.48) & (d < 0.56)
    out[edge] = rgb((20, 60, 70))[0, 0]
    glint = (d < 0.18) & (fy < 0.25)
    out[glint] = mix(out[glint], rgb((230, 250, 250))[0, 0], 0.5)
    return out + speckle(n, rng, 3)[:, :, None]


def zellige(n, rng):
    """Cut glazed tiles in a star-and-cross pattern: an eight-pointed star in each cell, crosses between."""
    x, y = _xy(n)
    u, v = (x * 2) % 1.0 - 0.5, (y * 2) % 1.0 - 0.5
    square = np.maximum(np.abs(u), np.abs(v))
    diamond = (np.abs(u) + np.abs(v)) / np.sqrt(2)
    star = np.minimum(square, diamond) < 0.27                            # two squares, one turned: an eight-point star
    inner = np.maximum(square, diamond) < 0.14
    out = _fill(n, (230, 222, 200))
    out[star] = rgb(C["zellige"])[0, 0]
    out[inner] = rgb((220, 170, 50))[0, 0]
    cross = ~star & ((np.abs(u) > 0.42) | (np.abs(v) > 0.42)) & ((np.abs(u) < 0.12) | (np.abs(v) < 0.12))
    out[cross] = rgb((30, 80, 60))[0, 0]
    seam = (np.abs(square - 0.27) < 0.012) | (np.abs(diamond - 0.27) < 0.012)
    out[seam] *= 0.6
    out = shade(out, 0.93 + 0.1 * fbm(n, rng, 6, 3))
    return out + speckle(n, rng, 3)[:, :, None]


def lattice_screen(n, rng):
    """A pierced wooden screen: turned spindles in a close grid, dark gaps behind."""
    x, y = _xy(n)
    u, v = (x * 6) % 1.0, (y * 6) % 1.0
    bead = np.hypot(u - 0.5, v - 0.5) < 0.22
    bars = (np.abs(u - 0.5) < 0.1) | (np.abs(v - 0.5) < 0.1)
    wood = bead | bars
    out = np.where(wood[..., None], shade(_fill(n, C["lattice_screen"]), 0.85 + 0.25 * fbm(n, rng, 4, 3)),
                   _fill(n, (30, 22, 18)))
    return out + speckle(n, rng, 4)[:, :, None]


def cedar_door(n, rng):
    """Upright cedar planks studded with rows of brass nails."""
    x, y = _xy(n)
    out = shade(_fill(n, C["cedar_door"]), 0.8 + 0.25 * value_noise_aniso(n, 30, 2, rng))
    out[((x * 5) % 1.0) < 0.04] *= 0.55
    stud = (np.hypot(((x * 5) % 1.0) - 0.5, ((y * 6) % 1.0) - 0.5) < 0.09)
    out[stud] = rgb((210, 170, 80))[0, 0]
    return out + speckle(n, rng, 4)[:, :, None]


def arch_stone(n, rng):
    """Arch stones in alternating cream and red-brown courses."""
    x, y = _xy(n)
    band = np.floor(x * 4) % 2 == 0
    out = np.where(band[..., None], _fill(n, C["arch_stone"]), _fill(n, (160, 80, 56)))
    out = shade(out, 0.88 + 0.18 * fbm(n, rng, 5, 3)) + speckle(n, rng, 8)[:, :, None]
    out[((x * 4) % 1.0) < 0.03] *= 0.6
    return out


def cobble_sand(n, rng):
    """Rounded sandy cobbles, dust in the joints."""
    f1, f2, ids = worley(n, 8, rng)
    tone = 0.8 + 0.3 * _rand(ids.astype(float))
    out = shade(_fill(n, C["cobble_sand"]), tone * (1.15 - 0.5 * np.clip(f1 * 1.6, 0, 1)))
    out[(f2 - f1) < 0.06] = rgb((170, 150, 120))[0, 0]
    return out + speckle(n, rng, 8)[:, :, None]


def packed_earth(n, rng):
    """Hard-trodden earth, dusty and faintly rutted."""
    out = _tone(n, rng, C["packed_earth"], 0.85, 1.1, 5, 10)
    rut = value_noise_aniso(n, 2, 16, rng) < 0.18
    out[rut] *= 0.85
    return out


def roof_plaster(n, rng):
    """A flat roof of smoothed mud plaster, hairline cracks across it."""
    out = _tone(n, rng, C["roof_plaster"], 0.88, 1.06, 3, 6)
    f1, f2, _ = worley(n, 5, rng)
    out[(f2 - f1) < 0.015] *= 0.7
    return out


def tent_wool(n, rng):
    """Black goat-hair tent cloth woven in long strips."""
    _, y = _xy(n)
    out = shade(_fill(n, C["tent_wool"]), 0.8 + 0.4 * value_noise_aniso(n, 40, 3, rng))
    out[((y * 4) % 1.0) < 0.04] = rgb((90, 80, 70))[0, 0]
    return out + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- goods

def spice_red(n, rng):
    """A heap of red pepper powder."""
    return _heap(n, rng, C["spice_red"])


def spice_yellow(n, rng):
    """A heap of bright yellow root powder."""
    return _heap(n, rng, C["spice_yellow"])


def spice_green(n, rng):
    """A heap of dried green herbs."""
    return _heap(n, rng, C["spice_green"], 20)


def spice_brown(n, rng):
    """A heap of warm brown ground spice."""
    return _heap(n, rng, C["spice_brown"])


def dates(n, rng):
    """Glossy brown dates heaped together."""
    return _fruit(n, rng, C["dates"], 12, (200, 140, 90), (40, 20, 14))


def oranges(n, rng):
    """Oranges piled high."""
    return _fruit(n, rng, C["oranges"], 7, (255, 220, 140))


def pomegranate(n, rng):
    """Red pomegranates, a crown on each."""
    out = _fruit(n, rng, C["pomegranate"], 6, (240, 150, 140))
    f1, _, _ = worley(n, 6, rng)
    out[(f1 > 0.28) & (f1 < 0.33)] *= 0.7
    return out


def olives(n, rng):
    """Green and black olives in a heap."""
    out = _fruit(n, rng, C["olives"], 16, (200, 210, 140))
    f1, _, ids = worley(n, 16, rng)
    black = _rand(ids.astype(float)) > 0.6
    out[black] = shade(out[black][None], 0.35)[0]
    return out


def carpet_star(n, rng):
    """A knotted carpet: a deep red field, an indigo star medallion, borders of small diamonds."""
    x, y = _xy(n)
    u, v = np.abs(x - 0.5), np.abs(y - 0.5)
    out = shade(_fill(n, C["carpet_star"]), 0.9 + 0.12 * value_noise_aniso(n, 40, 40, rng))
    med = (u + v) < 0.22
    out[med] = rgb((40, 50, 110))[0, 0]
    out[(u + v) < 0.09] = rgb((220, 180, 90))[0, 0]
    border = np.maximum(u, v) > 0.4
    out[border] = rgb((40, 50, 110))[0, 0]
    d = border & ((np.abs((x * 10) % 1.0 - 0.5) + np.abs(((y * 10) % 1.0) - 0.5)) < 0.25)
    out[d] = rgb((230, 210, 170))[0, 0]
    return out + speckle(n, rng, 5)[:, :, None]


def kilim(n, rng):
    """A flat-woven rug in bands of stepped diamonds: red, ochre, indigo and cream."""
    x, y = _xy(n)
    band = np.floor(y * 5).astype(int) % 4
    cols = np.array([C["kilim"], (200, 150, 60), (50, 60, 120), (230, 220, 196)], float)
    out = cols[band]
    v = (y * 5) % 1.0
    u = (x * 6) % 1.0
    step = np.floor(np.abs(u - 0.5) * 8) / 8 + np.floor(np.abs(v - 0.5) * 8) / 8
    dia = step < 0.3
    out[dia] = cols[(band[dia] + 2) % 4]
    return shade(out, 0.9 + 0.12 * value_noise_aniso(n, 40, 40, rng)) + speckle(n, rng, 5)[:, :, None]


def brass_tray(n, rng):
    """Hammered brass worked in rings and dots."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    f1, _, _ = worley(n, 14, rng)
    out = shade(_fill(n, C["brass_tray"]), 0.75 + 0.45 * np.clip(f1 * 2, 0, 1))
    rings = (np.abs(((r * 8) % 1.0) - 0.5) < 0.06)
    out[rings] *= 0.6
    dots = (np.abs(((r * 8) % 1.0) - 0.0) < 0.08) & (((np.arctan2(y - 0.5, x - 0.5) / np.pi * 12) % 1.0) < 0.3)
    out[dots] = mix(out[dots], rgb((255, 240, 180))[0, 0], 0.5)
    return out


def lamp_glass(n, rng):
    """Coloured glass panes in a pierced brass frame, lit from within."""
    x, y = _xy(n)
    pane = (np.floor(x * 3) + np.floor(y * 3)).astype(int) % 3
    cols = np.array([C["lamp_glass"], (240, 120, 60), (90, 190, 170)], float)
    out = cols[pane] * (0.9 + 0.2 * fbm(n, rng, 4, 3))[..., None]
    frame = (((x * 3) % 1.0) < 0.1) | (((y * 3) % 1.0) < 0.1)
    out[frame] = rgb((170, 130, 60))[0, 0]
    return np.clip(out, 0, 255)


def pottery_blue(n, rng):
    """White-glazed pottery painted in cobalt bands and leaf scrolls."""
    x, y = _xy(n)
    out = _tone(n, rng, (236, 232, 222), 0.94, 1.04, 3, 3)
    for lo, hi in ((0.12, 0.18), (0.82, 0.88)):
        out[(y > lo) & (y < hi)] = rgb(C["pottery_blue"])[0, 0]
    wave = np.abs(y - 0.5 - 0.12 * np.sin(x * 4 * 2 * np.pi)) < 0.04
    out[wave] = rgb(C["pottery_blue"])[0, 0]
    leaf = (np.hypot(((x * 4) % 1.0) - 0.5, (y - 0.32) * 3) < 0.12) | \
        (np.hypot(((x * 4 + 0.5) % 1.0) - 0.5, (y - 0.68) * 3) < 0.12)
    out[leaf] = rgb((60, 90, 170))[0, 0]
    return out


# --------------------------------------------------------------------------- plants

def fig_leaf(n, rng):
    """Big lobed fig leaves, pale veins."""
    out = _foliage(n, rng, C["fig_leaf"], 6, (150, 190, 100))
    f1, f2, _ = worley(n, 6, rng)
    out[(np.abs(f2 - f1) < 0.03) & (f1 < 0.3)] = rgb((160, 190, 110))[0, 0]
    return out


def orange_leaf(n, rng):
    """Glossy dark orange-tree leaves hung with fruit."""
    out = _foliage(n, rng, C["orange_leaf"], 14, (90, 150, 70))
    f1, _, ids = worley(n, 7, rng)
    fruit = (f1 < 0.12) & (_rand(ids.astype(float)) > 0.45)
    out[fruit] = rgb((245, 150, 30))[0, 0]
    return out


def oleander(n, rng):
    """Narrow leaves under clusters of pink flowers."""
    out = shade(_fill(n, (60, 100, 60)), 0.6 + 0.6 * value_noise_aniso(n, 10, 3, rng))
    f1, _, ids = worley(n, 9, rng)
    sel = (f1 < 0.28) & (_rand(ids.astype(float)) > 0.3)
    out[sel] = mix(out[sel], rgb(C["oleander"])[0, 0], 0.85)
    return out + speckle(n, rng, 5)[:, :, None]


def bougainvillea(n, rng):
    """A tumble of papery magenta bracts over small leaves."""
    out = _foliage(n, rng, (60, 100, 50), 14)
    f1, _, ids = worley(n, 14, rng)
    sel = (f1 < 0.36) & (_rand(ids.astype(float)) > 0.15)
    out[sel] = mix(out[sel], rgb(C["bougainvillea"])[0, 0], 0.9)
    return out + speckle(n, rng, 6)[:, :, None]


def prickly_pear(n, rng):
    """Flat blue-green cactus pads dotted with spine clusters."""
    out = _tone(n, rng, C["prickly_pear"], 0.85, 1.1, 3, 4)
    x, y = _xy(n)
    row = np.floor(y * 5)
    spot = np.hypot(((x * 5 + row * 0.5) % 1.0) - 0.5, ((y * 5) % 1.0) - 0.5) < 0.07
    out[spot] = rgb((230, 220, 170))[0, 0]
    return out


# --------------------------------------------------------------------------- animals

def coat_camel(n, rng):
    """Short sandy camel hair, shaggier in places."""
    out = _hair(n, rng, C["coat_camel"], 3, 26, 0.75)
    shag = fbm(n, rng, 3, 3) > 0.65
    out[shag] = shade(out[shag][None], 0.85)[0]
    return out


def coat_donkey(n, rng):
    """Grey donkey hair."""
    return _hair(n, rng, C["coat_donkey"], 3, 30, 0.7)


def feather_pigeon(n, rng):
    """Blue-grey feathers with dark bars and a green-purple sheen."""
    x, y = _xy(n)
    out = shade(_fill(n, C["feather_pigeon"]), 0.85 + 0.2 * value_noise_aniso(n, 20, 3, rng))
    bars = (np.abs(y - 0.3) < 0.05) | (np.abs(y - 0.45) < 0.05)
    out[bars] = rgb((50, 50, 60))[0, 0]
    sheen = y > 0.8
    out[sheen] = mix(out[sheen], rgb((90, 140, 110))[0, 0], 0.5)
    return out + speckle(n, rng, 3)[:, :, None]


PAINTERS = {k: v for k, v in globals().items() if k in C}
