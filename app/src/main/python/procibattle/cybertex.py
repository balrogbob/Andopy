"""Atlas tiles for the cyber city kit (the "neon" layout): neon tubes, glyph
signs in an invented script, holograms, LED and video adverts, code walls,
glowing lane lines and thrusters, vending machines; night windows, curtain
glass, mirror glass, megablock panels, glowing composite panels, rain-streaked
concrete, wall tiles, roll shutters, capsule pods, graffiti, menu boards and
cable bundles; wet asphalt and paving, floor grates, drone pads and a taxi
stripe. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). Signs never use a real script: their
glyphs are random strokes on a 3 x 3 grid, drawn at least 14 px tall with 2 px
strokes on a 64 px tile so they stay crisp (like the town signs' 7 px words).
"""

import math

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, value_noise_aniso
from .urbantex import _cov, _fill, _grain, _neon, _paint, _xy

C = atlas.NEON_COLOURS
NEONS = [(255, 60, 170), (60, 230, 255), (80, 255, 140), (255, 230, 70), (170, 90, 255), (255, 140, 40)]


def _rect(x, y, x0, y0, x1, y1):
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def _seg_d(x, y, a, b):
    """Distance from each pixel to the segment a-b (tile units)."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    t = np.clip(((x - ax) * dx + (y - ay) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
    return np.hypot(x - ax - t * dx, y - ay - t * dy)


def _glow(img, d, colour, width, halo=3.0):
    """A glowing line: a hot core where d < width, fading over halo widths."""
    c = rgb(colour)[0, 0]
    core = np.clip(1 - d / width, 0, 1)
    soft = np.clip(1 - d / (width * halo), 0, 1) ** 2
    img[:] = img * (1 - soft[..., None] * 0.7) + c * soft[..., None] * 0.7
    img[:] = img + (c * 0.5 + 128) * core[..., None]
    return img


# strokes between the points of a 3 x 3 grid make up an invented glyph
_GRID = [(i % 3 / 2, i // 3 / 2) for i in range(9)]
_STROKES = [(0, 2), (3, 5), (6, 8), (0, 6), (1, 7), (2, 8), (0, 4), (2, 4), (4, 6), (4, 8), (1, 4), (3, 4),
            (4, 5), (4, 7), (0, 1), (7, 8)]


GLYPH_MIN = 0.22  # glyph size (tile units): 14 px on a 64 px tile
STROKE = 0.026  # glyph stroke half-width: about 2 px wide lines at 64 px


def _glyph(img, x, y, cx, cy, size, colour, rng):
    """An invented glyph of size x size (at least GLYPH_MIN) centred on (cx, cy)."""
    size = max(size, GLYPH_MIN)
    width = max(STROKE, size * 0.1)
    d = np.full(x.shape, 9.0)
    for k in rng.choice(len(_STROKES), int(rng.integers(3, 6)), replace=False):
        a, b = (_GRID[i] for i in _STROKES[k])
        pa = (cx + (a[0] - 0.5) * size, cy + (a[1] - 0.5) * size)
        pb = (cx + (b[0] - 0.5) * size, cy + (b[1] - 0.5) * size)
        d = np.minimum(d, _seg_d(x, y, pa, pb))
    return _glow(img, d, colour, width)


def _night(n, rng, base, lit_frac, cols, rows, frame=0.18):
    """A grid of windows, some lit in warm or cool light, the rest dark."""
    x, y = _xy(n)
    out = _fill(n, base)
    out = shade(out, 0.85 + 0.25 * fbm(n, rng, 4, 3))
    gx, gy = x * cols, y * rows
    fx, fy = gx % 1.0, gy % 1.0
    pane = (fx > frame / 2) & (fx < 1 - frame / 2) & (fy > frame) & (fy < 1 - frame * 0.4)
    cell = (np.floor(gx) + np.floor(gy) * 97).astype(int)
    pick = np.random.default_rng(int(rng.integers(1 << 30))).random(cols * rows * 97 + 97)
    lit = pick[cell] < lit_frac
    warmth = pick[(cell * 7 + 3) % len(pick)]
    warm = palette(warmth, [(0.0, (120, 200, 255)), (0.4, (255, 236, 200)), (1.0, (255, 180, 90))])
    dark = rgb((24, 30, 40))[0, 0] + 30 * fbm(n, rng, 2, 2)[..., None]
    glass = np.where(lit[..., None], warm * (0.75 + 0.25 * fy[..., None]), dark)
    out[pane] = glass[pane]
    return out


# --------------------------------------------------------------------------- neon and signs

def neon_green(n, rng):
    return _neon(n, rng, C["neon_green"])


def neon_yellow(n, rng):
    return _neon(n, rng, C["neon_yellow"])


def neon_purple(n, rng):
    return _neon(n, rng, C["neon_purple"])


def neon_orange(n, rng):
    return _neon(n, rng, C["neon_orange"])


def glyph_sign(n, rng):
    """Two vertical blade signs, one in each half (u 0-0.5 and 0.5-1): three
    glowing glyphs each on a dark board with a neon border."""
    x, y = _xy(n)
    out = _fill(n, (26, 18, 30))
    for u0, colour in zip((0.0, 0.5), (NEONS[i] for i in rng.choice(len(NEONS), 2, replace=False))):
        for k in range(3):
            _glyph(out, x, y, u0 + 0.25, 0.18 + k * 0.32, 0.24, colour, rng)
        border = np.minimum.reduce([np.abs(x - u0 - 0.03), np.abs(x - u0 - 0.47), np.abs(y - 0.02),
                                    np.abs(y - 0.98)])
        _glow(out, np.where((x >= u0) & (x < u0 + 0.5), border, 9.0), colour, 0.012, 2.0)
    return np.clip(out, 0, 255)

def glyph_bar(n, rng):
    """Two horizontal signs, one in each half (v 0-0.5 and 0.5-1): two to
    four glyphs on a coloured board each."""
    x, y = _xy(n)
    out = _fill(n, (20, 16, 26))
    for v0 in (0.0, 0.5):
        colour = NEONS[int(rng.integers(len(NEONS)))]
        out[_rect(x, y, 0, v0 + 0.04, 1, v0 + 0.46)] = np.array(colour) * 0.18
        count = int(rng.integers(2, 5))
        for k in range(count):
            _glyph(out, x, y, (k + 0.5) / count, v0 + 0.25, 0.24, colour, rng)
    return np.clip(out, 0, 255)

def arrow_sign(n, rng):
    """Neon chevrons pointing right, with a bar of dots."""
    x, y = _xy(n)
    out = _fill(n, (22, 22, 30))
    colour = NEONS[int(rng.integers(len(NEONS)))]
    d = np.full(x.shape, 9.0)
    for k in range(3):
        cx = 0.25 + k * 0.22
        d = np.minimum(d, _seg_d(x, y, (cx, 0.25), (cx + 0.15, 0.5)))
        d = np.minimum(d, _seg_d(x, y, (cx + 0.15, 0.5), (cx, 0.75)))
    _glow(out, d, colour, 0.025)
    dots = np.hypot((x * 10) % 1 - 0.5, (y - 0.9) * 10) < 0.25
    out[dots] = rgb(colour)[0, 0]
    return np.clip(out, 0, 255)


def cross_sign(n, rng):
    """A glowing clinic cross in a ring."""
    x, y = _xy(n)
    out = _fill(n, (16, 30, 26))
    c = C["cross_sign"]
    arm = np.minimum(np.maximum(np.abs(x - 0.5) - 0.09, np.abs(y - 0.5) - 0.3),
                     np.maximum(np.abs(x - 0.5) - 0.3, np.abs(y - 0.5) - 0.09))
    _paint(out, c, _cov(arm, n))
    out[arm < -0.03] = mix(out[arm < -0.03], rgb((230, 255, 240))[0, 0], 0.6)
    _glow(out, np.abs(np.hypot(x - 0.5, y - 0.5) - 0.44), c, 0.012)
    return np.clip(out, 0, 255)


def holo(n, rng):
    """Hologram light: pale blue with scan lines and drifting bands."""
    x, y = _xy(n)
    c = rgb(C["holo"])[0, 0]
    scan = 0.65 + 0.35 * (np.floor(y * n / 2) % 2)
    band = 0.8 + 0.2 * np.sin(y * math.tau * 3 + fbm(n, rng, 2, 2) * 4)
    return np.clip(c * (scan * band)[..., None] + 25 * fbm(n, rng, 4, 3)[..., None], 0, 255)


def holo_ad(n, rng):
    """A holographic advert: a glowing abstract figure (rings round a
    lozenge) and a strip of glyphs, in scan lines."""
    x, y = _xy(n)
    out = holo(n, rng) * 0.25
    colour = NEONS[int(rng.integers(len(NEONS)))]
    body = np.hypot((x - 0.5) / 0.14, (y - 0.36) / 0.24) - 1
    _paint(out, colour, _cov(body * 0.14, n) * 0.85)
    for r in (0.28, 0.36):
        _glow(out, np.abs(np.hypot(x - 0.5, (y - 0.36) * 2.2) - r), C["holo"], 0.012)
    for k in range(3):
        _glyph(out, x, y, 0.22 + k * 0.28, 0.82, 0.22, C["holo"], rng)
    scan = 0.75 + 0.25 * (np.floor(y * n / 2) % 2)
    return np.clip(out * scan[..., None], 0, 255)


def led_ad(n, rng):
    """A pixel-matrix advert: big blocky shapes and colour bands in LEDs."""
    x, y = _xy(n)
    k = 24
    cx, cy = (np.floor(x * k) + 0.5) / k, (np.floor(y * k) + 0.5) / k
    a, b, c = (rgb(NEONS[i])[0, 0] for i in rng.choice(len(NEONS), 3, replace=False))
    t = np.clip(cy + 0.2 * np.sin(cx * 6 + rng.random() * 6), 0, 1)
    img = a * (1 - t[..., None]) * 0.6 + b * t[..., None] * 0.6
    shape = np.hypot(cx - 0.32, cy - 0.45) < 0.22
    img[shape] = c
    bars = (cx > 0.6) & (cx < 0.92) & (np.abs(((cy - 0.2) * 6) % 1 - 0.5) < 0.22) & (cy > 0.2) & (cy < 0.8)
    img[bars] = rgb((250, 250, 250))[0, 0]
    led = np.hypot((x * k) % 1 - 0.5, (y * k) % 1 - 0.5) < 0.42
    return np.clip(img * np.where(led, 1.0, 0.25)[..., None], 0, 255)


def ad_screen(n, rng):
    """A video advert in two halves (v 0-0.5 and 0.5-1): a gradient sky, a
    big shape and a glyph slogan each."""
    x, y = _xy(n)
    out = np.zeros((n, n, 3))
    for half in range(2):
        v0 = half / 2
        a, b, c = (NEONS[i] for i in rng.choice(len(NEONS), 3, replace=False))
        region = (y >= v0) & (y < v0 + 0.5)
        t = np.clip((y - v0) * 2, 0, 1)
        grad = palette(t, [(0.0, tuple(v * 0.25 for v in a)), (1.0, tuple(v * 0.7 for v in b))])
        out[region] = grad[region]
        disc = np.hypot(x - 0.76, y - v0 - 0.25) - 0.16
        _paint(out, c, _cov(disc, n) * region)
        for k in range(2):
            _glyph(out, x, y, 0.17 + k * 0.29, v0 + 0.25, 0.22, (250, 250, 250), rng)
        out[region & ((np.abs(y - v0) < 0.01) | (x < 0.01) | (x > 0.99))] = 10
    return np.clip(out, 0, 255)


def data_wall(n, rng):
    """Code rain: columns of glyph dashes fading down."""
    x, y = _xy(n)
    out = _fill(n, (4, 16, 10))
    cols = 16
    col = np.floor(x * cols).astype(int)
    heads = rng.random(cols)
    lengths = 0.3 + 0.5 * rng.random(cols)
    t = (heads[col] - y) % 1.0
    trail = np.clip(1 - t / lengths[col], 0, 1)
    cell = ((y * 32) % 1 < 0.7) & ((x * cols) % 1 > 0.2) & ((x * cols) % 1 < 0.8)
    bits = value_noise_aniso(n, 32, cols, rng) > 0.4
    glow = trail * cell * bits
    c = rgb(C["data_wall"])[0, 0] * 2.0
    out += c * glow[..., None]
    out[(t < 0.02) & cell] = rgb((200, 255, 220))[0, 0]
    return np.clip(out, 0, 255)


def lane_glow(n, rng):
    """A glowing lane line along u (tile v 0.35-0.65), dark either side."""
    x, y = _xy(n)
    out = _fill(n, (30, 32, 38))
    return np.clip(_glow(out, np.abs(y - 0.5), C["lane_glow"], 0.12, 2.0), 0, 255)


def thruster(n, rng):
    """A thruster or underglow: white-hot centre fading to blue at the rim."""
    x, y = _xy(n)
    r = np.clip(np.hypot(x - 0.5, y - 0.5) * 2, 0, 1)
    out = palette(r, [(0.0, (240, 250, 255)), (0.4, C["thruster"]), (1.0, (30, 60, 140))])
    return np.clip(out + 15 * fbm(n, rng, 4, 3)[..., None], 0, 255)


def vending(n, rng):
    """A vending machine front: lit rows of drinks, a panel and a slot."""
    x, y = _xy(n)
    out = _fill(n, (40, 44, 52))
    window = _rect(x, y, 0.06, 0.06, 0.7, 0.72)
    out[window] = (220, 230, 240)
    for row in range(4):
        for k in range(5):
            colour = NEONS[int(rng.integers(len(NEONS)))]
            cx, cy = 0.12 + k * 0.125, 0.14 + row * 0.16
            can = _rect(x, y, cx - 0.035, cy - 0.05, cx + 0.035, cy + 0.06)
            out[can] = colour
            out[can & (y < cy - 0.03)] = (200, 200, 210)
    out[_rect(x, y, 0.76, 0.1, 0.94, 0.3)] = (30, 200, 255)  # screen
    for k in range(6):
        out[_rect(x, y, 0.77 + (k % 2) * 0.09, 0.36 + (k // 2) * 0.07, 0.84 + (k % 2) * 0.09, 0.41 + (k // 2) * 0.07)] \
            = (200, 200, 60)
    out[_rect(x, y, 0.1, 0.8, 0.66, 0.9)] = (10, 10, 14)  # slot
    return _grain(out, rng, 0.02)


# --------------------------------------------------------------------------- facades

def night_windows(n, rng):
    """Apartment windows at night: a 4 x 4 grid, about half lit."""
    return _grain(_night(n, rng, (70, 70, 78), 0.5, 4, 4), rng, 0.03)


def tower_glass(n, rng):
    """Curtain wall: tall dark glass panes in thin mullions, a few floors lit."""
    x, y = _xy(n)
    out = _night(n, rng, (50, 60, 76), 0.35, 4, 4, frame=0.06)
    out[(x * 4) % 1 < 0.03] = (90, 100, 116)
    return out + speckle(n, rng, 3)[:, :, None]


def mirror_glass(n, rng):
    """Dark mirrored glass reflecting a streak of sky and neon."""
    x, y = _xy(n)
    t = np.clip(y + 0.15 * fbm(n, rng, 2, 3), 0, 1)
    out = palette(t, [(0.0, (60, 70, 100)), (0.5, (30, 34, 48)), (1.0, (60, 30, 60))])
    streak = np.abs(((x + y * 0.5) * 2) % 1.0 - 0.5) < 0.04
    out[streak] = mix(out[streak], rgb((200, 220, 255))[0, 0], 0.3)
    out[(x * 2) % 1 < 0.015] = (20, 22, 28)
    out[(y * 2) % 1 < 0.015] = (20, 22, 28)
    return out


def megablock(n, rng):
    """Precast concrete panels with small square windows (a few lit), AC boxes
    and rust stains under the sills."""
    x, y = _xy(n)
    out = shade(_fill(n, C["megablock"]), 0.85 + 0.25 * fbm(n, rng, 4, 4))
    gx, gy = x * 4, y * 4
    fx, fy = gx % 1, gy % 1
    win = (np.abs(fx - 0.5) < 0.2) & (np.abs(fy - 0.45) < 0.2)
    lit = (value_noise_aniso(n, 4, 4, rng) > 0.55)
    out[win] = np.where(lit[win][..., None], rgb((250, 210, 150))[0, 0], rgb((30, 34, 40))[0, 0])
    stain = (np.abs(fx - 0.5) < 0.18) & (fy > 0.65) & (fbm(n, rng, 8, 3) > 0.45)
    out[stain] = mix(out[stain], rgb((90, 70, 50))[0, 0], 0.5)
    ac = (np.abs(fx - 0.85) < 0.1) & (np.abs(fy - 0.6) < 0.08) & (value_noise_aniso(n, 4, 4, rng) > 0.5)
    out[ac] = (170, 170, 166)
    out[(fy < 0.03) | (fx < 0.02)] *= 0.6  # panel joints
    return out + speckle(n, rng, 6)[:, :, None]


def panel_cyber(n, rng):
    """Dark composite panels with glowing seams and small status lights."""
    x, y = _xy(n)
    out = shade(_fill(n, C["panel_cyber"]), 0.9 + 0.15 * fbm(n, rng, 4, 3))
    colour = NEONS[int(rng.integers(2))]
    fx, fy = (x * 2) % 1, (y * 2) % 1
    seam = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy)) / 2
    out = _glow(out, seam, colour, 0.012, 2.0)
    lights = (np.hypot((x * 8) % 1 - 0.5, (y * 8) % 1 - 0.5) < 0.12) & (value_noise_aniso(n, 8, 8, rng) > 0.75)
    out[lights] = colour
    return np.clip(out, 0, 255)


def streaked_concrete(n, rng):
    """Concrete with vertical rain streaks and grime."""
    x, y = _xy(n)
    out = shade(_fill(n, C["streaked_concrete"]), 0.85 + 0.25 * fbm(n, rng, 4, 4))
    streaks = value_noise_aniso(n, 2, 40, rng)
    out *= (0.75 + 0.3 * streaks)[..., None]
    grime = np.clip(fbm(n, rng, 3, 3) - 0.4, 0, 1) * 1.2
    out = mix(out, rgb((50, 52, 50))[0, 0], grime[..., None] * 0.6)
    return out + speckle(n, rng, 6)[:, :, None]


def wall_tile(n, rng):
    """Small white tiles, greyed with grime toward the bottom."""
    x, y = _xy(n)
    out = shade(_fill(n, C["wall_tile"]), 0.92 + 0.1 * fbm(n, rng, 8, 2))
    grout = ((x * 12) % 1 < 0.08) | ((y * 12) % 1 < 0.08)
    out[grout] = (120, 118, 112)
    grime = np.clip(y * 0.8 + 0.4 * fbm(n, rng, 3, 3) - 0.4, 0, 1)
    return mix(out, rgb((90, 88, 80))[0, 0], grime[..., None] * 0.5) + speckle(n, rng, 4)[:, :, None]


def roll_shutter(n, rng):
    """A roll-up metal shutter: ribbed slats, a bottom bar and graffiti."""
    x, y = _xy(n)
    rib = np.abs(np.sin(y * math.pi * 16))
    out = shade(_fill(n, C["roll_shutter"]), 0.65 + 0.4 * rib)
    out = shade(out, 0.9 + 0.15 * fbm(n, rng, 4, 3))
    out[y > 0.93] = (80, 82, 86)
    tag = (fbm(n, rng, 6, 3) > 0.62) & (y > 0.3) & (y < 0.85)
    out[tag] = mix(out[tag], rgb(NEONS[int(rng.integers(len(NEONS)))])[0, 0], 0.6)
    return out + speckle(n, rng, 5)[:, :, None]


def capsule(n, rng):
    """A capsule hotel wall: 2 x 2 pods with round lit hatches."""
    x, y = _xy(n)
    out = shade(_fill(n, C["capsule"]), 0.92 + 0.1 * fbm(n, rng, 4, 2))
    fx, fy = (x * 2) % 1, (y * 2) % 1
    out[(fx < 0.04) | (fy < 0.04)] = (110, 110, 108)
    ring = np.hypot(fx - 0.5, fy - 0.5)
    hatch = ring < 0.33
    lit = value_noise_aniso(n, 2, 2, rng) > 0.4
    out[hatch] = np.where(lit[hatch][..., None], rgb((250, 220, 170))[0, 0], rgb((40, 44, 52))[0, 0])
    out[np.abs(ring - 0.35) < 0.025] = (150, 150, 150)
    return out


def graffiti(n, rng):
    """Concrete covered in invented tags: fat coloured strokes with dark outlines."""
    x, y = _xy(n)
    out = streaked_concrete(n, rng)
    for _ in range(2):
        colour = NEONS[int(rng.integers(len(NEONS)))]
        cx, cy = 0.2 + 0.6 * rng.random(), 0.3 + 0.4 * rng.random()
        d = np.full(x.shape, 9.0)
        for k in range(4):
            a = (cx - 0.3 + k * 0.16, cy + (rng.random() - 0.5) * 0.2)
            b = (a[0] + (rng.random() - 0.3) * 0.2, a[1] + (rng.random() - 0.5) * 0.4)
            d = np.minimum(d, _seg_d(x, y, a, b))
        _paint(out, (20, 20, 20), _cov(d - 0.06, n))
        _paint(out, colour, _cov(d - 0.045, n))
    return out


def menu_board(n, rng):
    """A street-food menu: three rows of a bowl picture, a two-glyph dish name
    and a price in dots."""
    x, y = _xy(n)
    out = _fill(n, C["menu_board"])
    for row in range(3):
        cy = 0.18 + row * 0.32
        bowl = (np.hypot(x - 0.14, y - cy + 0.02) < 0.1) & (y > cy - 0.02)
        out[bowl] = (230, 200, 150)
        out[(np.abs(x - 0.14) < 0.12) & (np.abs(y - cy + 0.03) < 0.015)] = (250, 240, 220)
        for k in range(2):
            _glyph(out, x, y, 0.4 + k * 0.25, cy, 0.22, (250, 230, 190), rng)
        dots = (np.hypot((x * 16) % 1 - 0.5, (y - cy) * 16) < 0.32) & (x > 0.75) & (x < 0.94)
        out[dots] = (255, 200, 80)
    out[(x < 0.02) | (x > 0.98) | (y < 0.02) | (y > 0.98)] = (180, 120, 60)
    return np.clip(out, 0, 255)

def cable_bundle(n, rng):
    """A bundle of coloured cables running along u."""
    x, y = _xy(n)
    out = _fill(n, (20, 20, 24))
    k = 10
    lane = np.floor(y * k).astype(int)
    colours = np.array([(40, 40, 44), (180, 40, 40), (40, 40, 44), (220, 200, 60), (50, 50, 54), (40, 100, 200),
                        (60, 60, 64), (40, 40, 44), (220, 120, 40), (40, 40, 44)], float)
    sag = 0.03 * np.sin(x * math.tau + lane * 1.3)
    t = ((y + sag) * k) % 1
    tube = np.abs(np.sin(t * math.pi))
    out = colours[lane % len(colours)] * (0.4 + 0.7 * tube)[..., None]
    return out + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- ground and vehicles

def wet_asphalt(n, rng):
    """Dark wet asphalt with puddles that reflect neon smears."""
    out = shade(_fill(n, C["wet_asphalt"]), 0.8 + 0.35 * fbm(n, rng, 8, 4))
    puddle = fbm(n, rng, 3, 4) > 0.56
    colour = rgb([NEONS[0], NEONS[1], NEONS[4]][int(rng.integers(3))])[0, 0]  # pink, cyan or purple light
    smear = value_noise_aniso(n, 2, 12, rng)
    t = smear[puddle][:, None] * 0.3
    out[puddle] = rgb((20, 22, 28))[0, 0] * (1 - t) + colour * t
    return out + speckle(n, rng, 8)[:, :, None]


def wet_paving(n, rng):
    """Square pavers, wet, with neon reflections in the joints."""
    x, y = _xy(n)
    out = shade(_fill(n, C["wet_paving"]), 0.85 + 0.25 * fbm(n, rng, 4, 3))
    joint = ((x * 4) % 1 < 0.04) | ((y * 4) % 1 < 0.04)
    out[joint] = (40, 40, 46)
    sheen = fbm(n, rng, 3, 3) > 0.6
    out[sheen] = mix(out[sheen], rgb(NEONS[1])[0, 0], 0.18)
    return out + speckle(n, rng, 6)[:, :, None]


def grate(n, rng):
    """A floor grate: steel bars over a dark drop."""
    x, y = _xy(n)
    out = _fill(n, (14, 14, 18))
    bars = ((x * 10) % 1 < 0.35) | ((y * 2) % 1 < 0.06)
    out[bars] = shade(_fill(n, C["grate"]), 0.8 + 0.4 * fbm(n, rng, 4, 3))[bars]
    return out + speckle(n, rng, 4)[:, :, None]


def drone_pad(n, rng):
    """A landing pad: a ring, a cross of hazard stripes and corner lights."""
    x, y = _xy(n)
    out = shade(_fill(n, C["drone_pad"]), 0.9 + 0.15 * fbm(n, rng, 4, 3))
    r = np.hypot(x - 0.5, y - 0.5)
    out[np.abs(r - 0.4) < 0.025] = (240, 200, 40)
    stripes = ((x + y) * 10 % 1 < 0.5)
    cross = ((np.abs(x - 0.5) < 0.05) | (np.abs(y - 0.5) < 0.05)) & (r < 0.3)
    out[cross] = np.where(stripes[cross][..., None], rgb((240, 200, 40))[0, 0], rgb((30, 30, 30))[0, 0])
    for cx in (0.08, 0.92):
        for cy in (0.08, 0.92):
            out[np.hypot(x - cx, y - cy) < 0.03] = (80, 230, 255)
    return out


def taxi(n, rng):
    """Taxi paint: yellow with a black checker band across the middle."""
    x, y = _xy(n)
    out = shade(_fill(n, C["taxi"]), 0.92 + 0.1 * fbm(n, rng, 4, 2))
    band = np.abs(y - 0.5) < 0.1
    check = ((np.floor(x * 16) + np.floor((y - 0.4) * 10)) % 2) == 0
    out[band & check] = (20, 20, 20)
    return out + speckle(n, rng, 3)[:, :, None]


PAINTERS = {name: fn for name, fn in globals().items() if name in atlas.NEON_COLOURS and callable(fn)}
