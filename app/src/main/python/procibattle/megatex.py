"""Atlas tiles of the cyber megablock (the "mega" layout) that no other
layout has: server rack fronts with status lights, hydroponic trays under
grow lights, clinic tiles and vital-sign screens, sliding hab doors and
hab wall panels, escalator treads, a landing pad's markings, a lit zone
sign of storey numbers, planting soil and a painted mural. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). Numbers on signs are plain digits;
any lettering is invented glyphs.
"""

import numpy as np

from . import atlas
from .cybertex import NEONS, _glow, _glyph, _seg_d
from .noise import fbm, mix, palette, rgb, shade, speckle, value_noise_aniso
from .urbantex import _fill, _text, _xy

M = atlas.MEGA_COLOURS


def _base(n, name):
    return _fill(n, M[name])


def _rect(x, y, x0, y0, x1, y1):
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def server_rack(n, rng):
    """The front of a rack: 1U servers in a column, vents, drive bays and
    green, amber and blue status lights."""
    x, y = _xy(n)
    out = shade(_base(n, "server_rack"), 0.9 + 0.1 * fbm(n, rng, 4, 3)) * 1.8
    units = 16
    fy = (y * units) % 1
    row = np.floor(y * units)
    out[(fy < 0.08) | (x < 0.06) | (x > 0.94)] *= 0.5
    vent = _rect(x, fy, 0.1, 0.25, 0.55, 0.75) & ((x * 48) % 1 < 0.5)
    out[vent] *= 0.4
    bays = _rect(x, fy, 0.6, 0.2, 0.84, 0.8) & ((x * 20) % 1 > 0.15)
    out[bays] = mix(out[bays], rgb((90, 94, 100))[0, 0], 0.6)
    pick = np.random.default_rng(int(rng.integers(1 << 30))).random((units, 3))
    for k, cx in enumerate((0.87, 0.9)):
        led = (np.abs(x - cx) < 0.012) & (np.abs(fy - 0.5) < 0.2)
        on = pick[row.astype(int).clip(0, units - 1), k] > 0.3
        colour = [(80, 255, 140), (255, 180, 40), (80, 180, 255)]
        for j, c in enumerate(colour):
            sel = led & on & (np.floor(pick[row.astype(int).clip(0, units - 1), 2] * 3) == j)
            out[sel] = c
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def hydro_tray(n, rng):
    """Seen from above: troughs of leafy greens in rows, wet growing medium between."""
    x, y = _xy(n)
    out = shade(_base(n, "soil"), 0.8 + 0.3 * fbm(n, rng, 8, 3))
    trough = ((y * 4) % 1 > 0.12) & ((y * 4) % 1 < 0.88)
    out[~trough] = rgb((210, 214, 216))[0, 0] * (0.9 + 0.1 * fbm(n, rng, 4, 2))[~trough][..., None]
    leaf = fbm(n, rng, 16, 3)
    plants = trough & (leaf > 0.42)
    tone = palette(leaf, [(0.4, (40, 110, 40)), (0.7, (90, 180, 60)), (1.0, (170, 230, 110))])
    out[plants] = tone[plants]
    return out + speckle(n, rng, 6)[:, :, None]


def grow_light(n, rng):
    """A bar of red and blue LEDs giving the magenta light of a grow room."""
    x, y = _xy(n)
    band = np.abs(np.sin(y * np.pi))
    out = _fill(n, (220, 60, 230)) * (0.55 + 0.45 * band[..., None])
    dots = (np.hypot((x * 8) % 1 - 0.5, (y * 2) % 1 - 0.5) < 0.18)
    red = (np.floor(x * 8) % 2) == 0
    out[dots & red] = (255, 90, 120)
    out[dots & ~red] = (120, 120, 255)
    return np.clip(out + 70 * band[..., None] ** 8, 0, 255)


def clinic_tile(n, rng):
    """Small pale mint tiles, 8 x 8 a tile, with white grout: wipe-clean walls and floors."""
    x, y = _xy(n)
    k = 8
    out = shade(_base(n, "clinic_tile"), 0.96 + 0.05 * fbm(n, rng, 6, 3))
    tone = value_noise_aniso(n, k, k, rng)
    out = shade(out, 0.97 + 0.05 * tone)
    grout = ((x * k) % 1 < 0.06) | ((y * k) % 1 < 0.06)
    out[grout] = (236, 240, 238)
    return out + speckle(n, rng, 3)[:, :, None]


def med_screen(n, rng):
    """A vital-signs monitor: traces of a heartbeat and breathing, readouts in
    bars, on a dark screen."""
    x, y = _xy(n)
    out = _fill(n, (10, 18, 22))
    out[(x < 0.04) | (x > 0.96) | (y < 0.04) | (y > 0.96)] = (60, 64, 70)
    for k, (cy, colour) in enumerate(((0.25, (80, 255, 140)), (0.5, (255, 230, 70)), (0.75, (80, 220, 255)))):
        phase = rng.random()
        t = np.linspace(0.06, 0.7, 64)
        if k == 0:  # a heartbeat
            wave = np.where((t * 4 + phase) % 1 < 0.1, -0.08 * np.sin(((t * 4 + phase) % 1) / 0.1 * np.pi * 2), 0.0)
        else:
            wave = 0.05 * np.sin((t * (3 + k) + phase) * np.pi * 2)
        d = np.full(x.shape, 9.0)
        for a, b in zip(range(63), range(1, 64)):
            d = np.minimum(d, _seg_d(x, y, (t[a], cy + wave[a]), (t[b], cy + wave[b])))
        out = _glow(out, d, colour, 0.008, 2.5)
        out[_rect(x, y, 0.76, cy - 0.05, 0.76 + 0.16 * rng.random() + 0.04, cy + 0.03)] = colour
    return np.clip(out, 0, 255)


def hab_door(n, rng):
    """A sliding hab door: a steel slab with a hazard edge, a small window,
    a lit keypad and a number plate."""
    x, y = _xy(n)
    out = shade(_base(n, "hab_door"), 0.88 + 0.18 * fbm(n, rng, 4, 3))
    out[(x < 0.05) | (x > 0.95)] = (40, 42, 46)
    stripe = (y > 0.9) & (((x + y) * 10) % 1 < 0.5)
    out[(y > 0.9) & ~stripe] = (30, 30, 30)
    out[stripe] = (240, 200, 40)
    win = _rect(x, y, 0.35, 0.12, 0.65, 0.3)
    out[win] = mix(out[win], rgb((60, 90, 110))[0, 0], 0.85)
    out[_rect(x, y, 0.78, 0.45, 0.88, 0.58)] = (30, 34, 40)
    out[_rect(x, y, 0.8, 0.47, 0.86, 0.5)] = NEONS[1]
    plate = _rect(x, y, 0.3, 0.33, 0.7, 0.48)
    out[plate] = (220, 220, 210)
    digits = "".join(str(int(rng.integers(10))) for _ in range(3))
    _text(out, digits, (20, 20, 20), 0.5, 0.405, 0.3, 0.09)
    seam = np.abs(x - 0.5) < 0.006
    out[seam & ~win & ~plate] *= 0.6
    return out + speckle(n, rng, 5)[:, :, None]


def hab_panel(n, rng):
    """Moulded plastic wall panels of a hab: beige, with seams, a vent and scuffs."""
    x, y = _xy(n)
    out = shade(_base(n, "hab_panel"), 0.93 + 0.1 * fbm(n, rng, 4, 3))
    fx, fy = (x * 2) % 1, y
    out[(fx < 0.015) | (fx > 0.985)] *= 0.75
    out[(fy < 0.02) | (fy > 0.98)] *= 0.75
    vent = _rect(x, y, 0.62, 0.08, 0.86, 0.2) & ((y * 64) % 1 < 0.5)
    out[vent] *= 0.55
    scuff = (fbm(n, rng, 12, 3) > 0.7) & (y > 0.7)
    out[scuff] *= 0.85
    return out + speckle(n, rng, 4)[:, :, None]


def escalator(n, rng):
    """Escalator treads seen from above: ribbed aluminium with a yellow edge on each step."""
    x, y = _xy(n)
    out = shade(_base(n, "escalator"), 0.9 + 0.1 * fbm(n, rng, 4, 2))
    out[(x * 24) % 1 < 0.4] *= 0.7
    step = (y * 4) % 1
    out[step > 0.9] = (230, 190, 40)
    out[(x < 0.05) | (x > 0.95)] = (230, 190, 40)
    return out


def pad_marking(n, rng):
    """A landing pad seen from above: dark deck, a broken yellow ring, a
    target in the middle, chevrons on the approach and edge lights."""
    x, y = _xy(n)
    out = shade(_base(n, "pad_marking"), 0.85 + 0.2 * fbm(n, rng, 6, 3))
    r = np.hypot(x - 0.5, y - 0.5)
    ang = np.arctan2(y - 0.5, x - 0.5)
    ring = (np.abs(r - 0.38) < 0.03) & ((ang * 12 / np.pi) % 2 < 1.6)
    out[ring] = (240, 200, 40)
    out[np.abs(r - 0.12) < 0.02] = (240, 240, 236)
    out[r < 0.04] = (240, 240, 236)
    for k in range(3):
        cy = 0.9 - k * 0.04
        chev = np.abs(np.abs(x - 0.5) - (0.94 - y - k * 0.04) * 1.5) < 0.012
        out[chev & (np.abs(y - cy) < 0.03)] = (240, 240, 236)
    for cx, cy in ((0.05, 0.05), (0.95, 0.05), (0.05, 0.95), (0.95, 0.95), (0.5, 0.03), (0.5, 0.97),
                   (0.03, 0.5), (0.97, 0.5)):
        out[np.hypot(x - cx, y - cy) < 0.02] = (80, 230, 255)
    tyre = (fbm(n, rng, 10, 3) > 0.62) & (r < 0.34)
    out[tyre] *= 0.8
    return out + speckle(n, rng, 5)[:, :, None]


def zone_sign(n, rng):
    """A backlit storey sign: big digits over a glowing bar and a strip of glyphs."""
    x, y = _xy(n)
    out = _fill(n, M["zone_sign"])
    colour = NEONS[int(rng.integers(len(NEONS)))]
    _text(out, str(int(rng.integers(10, 99))), (240, 240, 236), 0.5, 0.36, 0.8, 0.46)
    out = _glow(out, np.abs(y - 0.7), colour, 0.012, 3.0)
    for k in range(4):
        _glyph(out, x, y, 0.2 + 0.2 * k, 0.86, 0.12, colour, rng)
    return np.clip(out, 0, 255)


def soil(n, rng):
    out = shade(_base(n, "soil"), 0.75 + 0.4 * fbm(n, rng, 10, 4))
    grit = rng.random((n, n)) > 0.93
    out[grit] = mix(out[grit], rgb((150, 140, 120))[0, 0], 0.5)
    return out


def mural(n, rng):
    """A painted mural: big soft shapes in neon colours over a dark wall, a sun
    disc, stripes and drips."""
    x, y = _xy(n)
    a, b = (NEONS[i] for i in rng.choice(len(NEONS), 2, replace=False))
    out = palette(np.clip(y + 0.2 * fbm(n, rng, 3, 3) - 0.1, 0, 1),
                  [(0.0, (30, 20, 60)), (0.6, tuple(c * 0.6 for c in a)), (1.0, (20, 20, 30))])
    cx, cy = 0.3 + 0.4 * rng.random(), 0.35 + 0.2 * rng.random()
    disc = np.hypot(x - cx, y - cy) < 0.22
    bands = (y * 14) % 1 < 0.75
    out[disc & (bands | (y < cy))] = b
    hills = y > 0.62 + 0.12 * np.sin(x * 9 + rng.random() * 6) * fbm(n, rng, 2, 2)
    out[hills] = mix(out[hills], rgb((16, 14, 30))[0, 0], 0.8)
    drips = ((x * 30) % 1 < 0.12) & (y > 0.62) & (y < 0.62 + 0.3 * value_noise_aniso(n, 30, 1, rng))
    out[drips] = mix(out[drips], rgb(a)[0, 0], 0.6)
    return out + speckle(n, rng, 8)[:, :, None]


PAINTERS = {name: fn for name, fn in globals().items() if name in M and callable(fn)}
