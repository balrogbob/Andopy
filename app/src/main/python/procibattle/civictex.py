"""Atlas tiles of the civic layout (kits/venues.py: prisons, museums, labs,
churches, warehouses, office lobbies and taverns) that no other atlas has:
an embroidered altar frontal, a rank of organ pipes, dressed nave stone; a
framed landscape and a framed abstract painting; a shelf of specimen jars
and a clean-room wall panel; two-tone prison paint, polished prison
concrete and a riveted cell door; blue-and-orange pallet racking, cardboard
cartons, stretch-wrapped pallet loads and a warehouse floor with lane
lines; timber slats for a lobby's feature wall; and a back-bar of bottles,
a dartboard, a patterned pub carpet and a polished bar top. Every pattern
is geometric or noise: nothing is writing, and the dartboard has no
numbers. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down).
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso
from .urbantex import _fill, _xy

C = atlas.CIVIC_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _paint(out, mask, colour, amount=1.0):
    out[mask] = out[mask] * (1 - amount) + rgb(colour)[0, 0] * amount
    return out


def _grain(n, rng, colour, streaks=24, low=0.8, high=1.1):
    """Wood grain running along u."""
    g = value_noise_aniso(n, streaks, 2, rng)
    return shade(_fill(n, colour), low + (high - low) * g) + speckle(n, rng, 4)[:, :, None]


def _frame(out, x, y, width=0.07, colour=(150, 116, 52)):
    """A gilt picture frame round the tile's edge."""
    edge = (x < width) | (x > 1 - width) | (y < width) | (y > 1 - width)
    out = _paint(out, edge, colour)
    inner = ((x < width * 0.45) | (x > 1 - width * 0.45) | (y < width * 0.45) | (y > 1 - width * 0.45))
    return _paint(out, inner & edge, (200, 166, 80), 0.6)


# --------------------------------------------------------------------------- church

def altar_cloth(n, rng):
    """White linen with a band of gold embroidery and a fringe: diamonds, no lettering."""
    x, y = _xy(n)
    out = _tone(n, rng, C["altar_cloth"], 0.92, 1.04, 6, 3)
    band = (y > 0.15) & (y < 0.3)
    out = _paint(out, band, (190, 150, 60))
    diamond = band & (np.abs(((x * 8) % 1.0) - 0.5) + np.abs((y - 0.225) / 0.075 * 0.5) < 0.35)
    out = _paint(out, diamond, (150, 30, 40))
    fringe = (y > 0.92) & (((x * 40) % 1.0) < 0.5)
    return _paint(out, fringe, (190, 150, 60))


def organ_pipes(n, rng):
    """A rank of burnished pipes with their mouths, tallest in the middle."""
    x, y = _xy(n)
    out = _fill(n, (40, 30, 24)).copy()
    k = np.floor(x * 10)
    fx = (x * 10) % 1.0
    top = 0.1 + 0.25 * np.abs(k - 4.5) / 4.5
    pipe = (fx > 0.12) & (fx < 0.88) & (y > top)
    shine = 0.7 + 0.5 * np.sin(fx * np.pi) ** 2
    metal = shade(_fill(n, C["organ_pipes"]), shine)
    out[pipe] = metal[pipe]
    mouth = pipe & (y > 0.78) & (y < 0.84) & (fx > 0.3) & (fx < 0.7)
    out = _paint(out, mouth, (30, 24, 20))
    return out + speckle(n, rng, 4)[:, :, None]


def nave_stone(n, rng):
    """Ashlar courses of pale dressed stone with fine joints."""
    x, y = _xy(n)
    out = _tone(n, rng, C["nave_stone"], 0.86, 1.08, 5, 5)
    row = np.floor(y * 4)
    fx = (x * 2 + 0.5 * (row % 2)) % 1.0
    joint = ((y * 4) % 1.0 < 0.04) | (fx < 0.025)
    out = _paint(out, joint, (150, 142, 128))
    per_block = 0.94 + 0.08 * np.sin(row * 2.3 + np.floor(x * 2 + 0.5 * (row % 2)) * 1.7)
    return shade(out, per_block)


# --------------------------------------------------------------------------- museum

def painting_land(n, rng):
    """A framed landscape: sky, distant hills, a field; no figures."""
    x, y = _xy(n)
    sky = mix(rgb((150, 180, 210)), rgb((230, 210, 170)), np.clip(y * 2, 0, 1)[..., None])
    out = sky + 0 * _fill(n, (0, 0, 0))
    hills = y > 0.5 + 0.08 * np.sin(x * 7 + 1) + 0.04 * np.sin(x * 17)
    out = _paint(out, hills, (100, 120, 140))
    field = y > 0.62 + 0.05 * np.sin(x * 5 + 2)
    out[field] = shade(_fill(n, C["painting_land"]), 0.8 + 0.3 * fbm(n, rng, 4, 3))[field]
    out = out + 0.08 * 255 * (fbm(n, rng, 8, 3)[..., None] - 0.5)          # brushwork
    return _frame(out, x, y)


def painting_abstract(n, rng):
    """A framed abstract of colour blocks and a circle."""
    x, y = _xy(n)
    out = _fill(n, (236, 228, 210)).copy()
    out = _paint(out, (x > 0.12) & (x < 0.55) & (y > 0.12) & (y < 0.6), C["painting_abstract"])
    out = _paint(out, (x > 0.5) & (x < 0.88) & (y > 0.45) & (y < 0.88), (40, 70, 130))
    out = _paint(out, (x > 0.15) & (x < 0.45) & (y > 0.68) & (y < 0.85), (230, 190, 60))
    out = _paint(out, np.hypot(x - 0.68, y - 0.28) < 0.12, (30, 30, 34))
    out = out + 0.05 * 255 * (fbm(n, rng, 10, 3)[..., None] - 0.5)
    return _frame(out, x, y, colour=(40, 40, 42))


# --------------------------------------------------------------------------- lab

def specimen_jar(n, rng):
    """Two shelves of glass jars of tinted liquid with pale shapes in them."""
    x, y = _xy(n)
    out = _fill(n, (60, 64, 66)).copy()
    for row in (0, 1):
        y0 = row * 0.5
        shelf = (y > y0 + 0.44) & (y < y0 + 0.5)
        out = _paint(out, shelf, (170, 172, 168))
        fx = (x * 4) % 1.0
        jar = (fx > 0.15) & (fx < 0.85) & (y > y0 + 0.1) & (y < y0 + 0.44)
        tint = [(170, 200, 160), (200, 190, 130), (160, 190, 200), (190, 170, 150)]
        k = np.floor(x * 4).astype(int) % 4
        for t in range(4):
            out = _paint(out, jar & (k == t), tint[t], 0.9)
        blob = jar & (np.hypot(fx - 0.5, (y - y0 - 0.3) * 1.6) < 0.18)
        out = _paint(out, blob, (230, 220, 200), 0.7)
        lid = (fx > 0.12) & (fx < 0.88) & (y > y0 + 0.06) & (y < y0 + 0.1)
        out = _paint(out, lid, (40, 40, 40))
    return out + speckle(n, rng, 3)[:, :, None]


def cleanroom_wall(n, rng):
    """Seamless white panels with a coved joint and a grille."""
    x, y = _xy(n)
    out = _tone(n, rng, C["cleanroom_wall"], 0.96, 1.02, 3, 2)
    seam = ((x * 2) % 1.0 < 0.012)
    out = _paint(out, seam, (200, 206, 210))
    grille = (np.abs(x - 0.75) < 0.12) & (np.abs(y - 0.2) < 0.06) & (((y * 80) % 1.0) < 0.5)
    return _paint(out, grille, (170, 176, 180))


# --------------------------------------------------------------------------- prison

def prison_paint(n, rng):
    """Institutional two-tone gloss paint over block: dark dado, pale above."""
    x, y = _xy(n)
    out = _tone(n, rng, C["prison_paint"], 0.92, 1.05, 4, 4)
    out = _paint(out, y > 0.6, (90, 110, 100))
    out = _paint(out, np.abs(y - 0.6) < 0.012, (60, 70, 66))
    joint = ((y * 6) % 1.0 < 0.03) | (((x * 3 + 0.5 * (np.floor(y * 6) % 2)) % 1.0) < 0.015)
    return shade(out, np.where(joint, 0.86, 1.0))


def prison_floor(n, rng):
    """Polished grey concrete with a sheen and scuffs."""
    out = _tone(n, rng, C["prison_floor"], 0.86, 1.1, 3, 5)
    scuff = fbm(n, rng, 12, 3) > 0.7
    return _paint(out, scuff, (110, 110, 108), 0.4)


def steel_door(n, rng):
    """A heavy riveted steel door with a hatch and a vision slot."""
    x, y = _xy(n)
    out = _tone(n, rng, C["steel_door"], 0.9, 1.05, 4, 4)
    frame = (x < 0.06) | (x > 0.94) | (y < 0.04) | (y > 0.96)
    out = _paint(out, frame, (90, 94, 96))
    slot = (np.abs(x - 0.5) < 0.18) & (np.abs(y - 0.25) < 0.04)
    out = _paint(out, slot, (20, 22, 24))
    hatch = (np.abs(x - 0.5) < 0.16) & (np.abs(y - 0.55) < 0.06)
    out = _paint(out, hatch, (100, 104, 106))
    rivet = (((x * 10) % 1.0 - 0.5) ** 2 + ((y * 14) % 1.0 - 0.5) ** 2 < 0.03) & ((x < 0.12) | (x > 0.88))
    return _paint(out, rivet, (170, 174, 176))


# --------------------------------------------------------------------------- warehouse

def racking(n, rng):
    """Blue uprights with punched holes and orange beams."""
    x, y = _xy(n)
    out = _fill(n, (30, 32, 34)).copy()
    upright = ((x % 0.5) < 0.08)
    out = _paint(out, upright, C["racking"])
    holes = upright & (((y * 24) % 1.0) < 0.35) & (np.abs((x % 0.5) - 0.04) < 0.015)
    out = _paint(out, holes, (20, 30, 50))
    beam = ((y % 0.5) < 0.07)
    out = _paint(out, beam, (230, 110, 30))
    return out + speckle(n, rng, 4)[:, :, None]


def cardboard(n, rng):
    """Corrugated board cartons with taped seams and a printed square."""
    x, y = _xy(n)
    out = _tone(n, rng, C["cardboard"], 0.88, 1.05, 4, 4)
    seam = np.abs(y - 0.5) < 0.008
    out = _paint(out, seam, (130, 96, 60))
    tape = np.abs(x - 0.5) < 0.06
    out = _paint(out, tape, (200, 176, 130), 0.7)
    box_ = (np.abs(x - 0.22) < 0.08) & (np.abs(y - 0.78) < 0.06)
    return _paint(out, box_, (60, 50, 40))


def pallet_wrap(n, rng):
    """Glossy stretch film over cartons, with bands of highlight."""
    x, y = _xy(n)
    base = _tone(n, rng, (170, 140, 100), 0.85, 1.05, 3, 3)
    film = mix(base, rgb(C["pallet_wrap"]), 0.45 + 0.25 * np.sin(y * 30 + 2 * fbm(n, rng, 4, 2))[..., None])
    return film + speckle(n, rng, 3)[:, :, None]


def warehouse_floor(n, rng):
    """Power-floated concrete with saw cuts and a yellow lane line."""
    x, y = _xy(n)
    out = _tone(n, rng, C["warehouse_floor"], 0.88, 1.08, 3, 5)
    cut = ((x % 0.5) < 0.006) | ((y % 0.5) < 0.006)
    out = _paint(out, cut, (110, 110, 106))
    lane = np.abs(x - 0.25) < 0.03
    return _paint(out, lane, (220, 180, 40), 0.85)


# --------------------------------------------------------------------------- lobby

def wood_slats(n, rng):
    """Vertical timber slats with dark shadow gaps."""
    x, y = _xy(n)
    out = _grain(n, rng, C["wood_slats"], 30, 0.82, 1.08)
    out = np.transpose(out, (1, 0, 2)).copy()
    gap = ((x * 12) % 1.0) < 0.18
    return _paint(out, gap, (40, 30, 24))


# --------------------------------------------------------------------------- tavern

def bottles(n, rng):
    """A back-bar: two shelves of bottles in greens, ambers and clear glass."""
    x, y = _xy(n)
    out = _fill(n, (50, 34, 24)).copy()
    tints = [(60, 110, 60), (150, 90, 30), (190, 200, 196), (90, 40, 40), (40, 70, 50)]
    for row in (0, 1):
        y0 = row * 0.5
        out = _paint(out, (y > y0 + 0.45) & (y < y0 + 0.5), (90, 60, 36))
        fx = (x * 7) % 1.0
        k = (np.floor(x * 7).astype(int) * 3 + row) % len(tints)
        body = (np.abs(fx - 0.5) < 0.3) & (y > y0 + 0.22) & (y < y0 + 0.45)
        neck = (np.abs(fx - 0.5) < 0.09) & (y > y0 + 0.08) & (y < y0 + 0.22)
        for t, colour in enumerate(tints):
            out = _paint(out, (body | neck) & (k == t), colour)
        out = _paint(out, body & (np.abs(fx - 0.35) < 0.04), (230, 230, 220), 0.5)   # glint
    return out + speckle(n, rng, 3)[:, :, None]


def dartboard(n, rng):
    """A dartboard on a dark backing: black and cream segments, red and green rings; no numbers."""
    x, y = _xy(n)
    out = _fill(n, (30, 24, 20)).copy()
    r = np.hypot(x - 0.5, y - 0.5) / 0.42
    a = (np.arctan2(y - 0.5, x - 0.5) / (2 * np.pi) * 20 + 0.5) % 20
    seg = np.floor(a).astype(int) % 2
    board = r < 1.0
    out = _paint(out, board & (seg == 0), (30, 30, 28))
    out = _paint(out, board & (seg == 1), (230, 214, 170))
    ring = board & (((r > 0.58) & (r < 0.64)) | ((r > 0.94) & (r < 1.0)))
    out = _paint(out, ring & (seg == 0), (190, 40, 40))
    out = _paint(out, ring & (seg == 1), (40, 130, 60))
    out = _paint(out, r < 0.1, (40, 130, 60))
    out = _paint(out, r < 0.045, (190, 40, 40))
    out = _paint(out, (r > 1.0) & (r < 1.06), (150, 150, 150))
    return out + speckle(n, rng, 3)[:, :, None]


def pub_carpet(n, rng):
    """A busy wine-red carpet: gold rosettes in a lattice, worn in patches."""
    x, y = _xy(n)
    out = _tone(n, rng, C["pub_carpet"], 0.85, 1.05, 6, 6)
    fx, fy = (x * 4) % 1.0 - 0.5, (y * 4) % 1.0 - 0.5
    r = np.hypot(fx, fy)
    rose = (r < 0.22) & (np.cos(np.arctan2(fy, fx) * 6) > -0.2)
    out = _paint(out, rose, (190, 150, 70))
    out = _paint(out, r < 0.07, (40, 60, 50))
    lattice = (np.abs(np.abs(fx) - np.abs(fy)) < 0.03) & (r > 0.3)
    out = _paint(out, lattice, (40, 60, 50))
    wear = fbm(n, rng, 3, 3) > 0.62
    return shade(out, np.where(wear, 0.85, 1.0))


def bar_wood(n, rng):
    """A polished dark bar top: long grain and a varnish sheen."""
    x, y = _xy(n)
    out = _grain(n, rng, C["bar_wood"], 28, 0.78, 1.12)
    sheen = 1.0 + 0.18 * np.exp(-((y - 0.3) / 0.12) ** 2)
    return shade(out, sheen)


PAINTERS = {k: v for k, v in globals().items() if k in C}
