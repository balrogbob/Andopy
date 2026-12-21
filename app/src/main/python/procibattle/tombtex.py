"""Atlas tiles of pyramids and tombs (the "tomb" layout) that no other
layout has: fine limestone casing and coursed core blocks, red and black
granite, alabaster and basalt, columns of carved glyphs and a painted frieze
of figures, a ceiling of stars, ochre plaster, mud brick, a lotus column, a
painted coffin, faience, gold leaf and lapis, a grooved ramp floor, chiselled
bedrock, a stamped plaster seal, a carved false door, a border of feathers
and wrappings of linen. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down: walls put the ground at the bottom of
the tile). The glyphs and figures are invented shapes, not a real script.
"""

import numpy as np

from . import atlas
from .dungeontex import _blocks, _cracks
from .noise import blur, fbm, mix, palette, rgb, shade, speckle
from .ui import sd_box, sd_circle, sd_segment
from .urbantex import _cov, _fill, _paint, _xy

T = atlas.TOMB_COLOURS


def _base(n, name):
    return _fill(n, T[name])


def _stone(n, rng, name, grain=0.25, period=6):
    return shade(_base(n, name), 1.0 - grain / 2 + grain * fbm(n, rng, period, 4)) + speckle(n, rng, 6)[..., None]


def _mottle(n, rng, img, colours, scale=24, amount=0.5):
    """Grains of other colours (granite's crystals)."""
    pick = rng.random((n, n))
    for k, c in enumerate(colours):
        sel = (pick > 1 - amount * (k + 1) / len(colours) / 2) & (pick <= 1 - amount * k / len(colours) / 2)
        sel &= blur(rng.random((n, n)), 1) > 0.5
        img[sel] = mix(img[sel], rgb(c)[0, 0], 0.7)
    return img


# --------------------------------------------------------------------------- stone

def limestone(n, rng):
    """Fine white casing stones, dressed smooth, with hairline joints."""
    out = _stone(n, rng, "limestone", 0.12, 4)
    x, y = _xy(n)
    rows = 3
    fy = (y * rows) % 1
    row = np.floor(y * rows)
    fx = (x * 2 + (row % 2) * 0.5 + 0.17 * row) % 1
    joint = (fy < 0.015) | (fx < 0.008)
    out[joint] *= 0.78
    out = shade(out, 0.96 + 0.06 * (1 - fy))
    return out


def limestone_blocks(n, rng):
    """Rough core blocks of yellow limestone in courses, weathered at the edges."""
    out, joint = _blocks(n, rng, T["limestone_blocks"], 4, 2, (150, 128, 96), bevel=0.9, tone=0.35)
    out = shade(out, 0.85 + 0.25 * fbm(n, rng, 10, 3))
    return out + speckle(n, rng, 12)[..., None]


def granite_red(n, rng):
    """Pink granite: pale feldspar, dark mica, polished."""
    out = _stone(n, rng, "granite_red", 0.18, 8)
    return _mottle(n, rng, out, [(60, 50, 52), (236, 210, 200), (140, 70, 64)], amount=0.55)


def granite_dark(n, rng):
    out = _stone(n, rng, "granite_dark", 0.15, 8)
    return _mottle(n, rng, out, [(150, 150, 150), (20, 20, 24)], amount=0.4)


def alabaster(n, rng):
    """Translucent white stone with soft honey bands."""
    x, y = _xy(n)
    f = fbm(n, rng, 3, 4)
    band = 0.5 + 0.5 * np.sin((y * 3 + f * 2.5) * np.pi * 2)
    return palette(band * 0.8 + f * 0.2, [(0.0, (236, 228, 210)), (0.7, (244, 238, 224)), (1.0, (214, 190, 150))])


def basalt(n, rng):
    out = _stone(n, rng, "basalt", 0.2, 10)
    out[rng.random((n, n)) > 0.985] *= 1.6
    return out


def bedrock(n, rng):
    """Living rock cut back with a chisel: diagonal tool marks, a few cracks."""
    x, y = _xy(n)
    out = _stone(n, rng, "bedrock", 0.35, 5)
    marks = np.sin((x + y * 0.6 + fbm(n, rng, 6, 2) * 0.1) * np.pi * 26)
    out = shade(out, 0.9 + 0.1 * marks)
    return _cracks(n, rng, out, 2, 0.4)


def ramp_floor(n, rng):
    """A sloping floor dressed with cross grooves for the feet (v runs up the slope)."""
    x, y = _xy(n)
    out = _stone(n, rng, "ramp_floor", 0.18, 5)
    fy = (y * 5) % 1
    groove = fy < 0.12
    out[groove] *= 0.62
    out[(fy >= 0.12) & (fy < 0.2)] *= 1.12
    return out


# --------------------------------------------------------------------------- carving and paint

def _pictogram(d, x, y, cx, cy, s, kind):
    """An invented carved sign, size s, centred on (cx, cy): its distance field."""
    if kind == 0:   # a bird-like hook
        d = np.minimum(d, sd_circle(x, y, cx - s * 0.1, cy - s * 0.25, s * 0.12))
        d = np.minimum(d, sd_segment(x, y, cx - s * 0.15, cy - s * 0.1, cx + s * 0.25, cy + s * 0.3) - s * 0.06)
        d = np.minimum(d, sd_segment(x, y, cx - s * 0.1, cy + s * 0.3, cx + s * 0.2, cy + s * 0.3) - s * 0.03)
    elif kind == 1:  # zigzag water
        for k in range(4):
            a = cx - s * 0.4 + k * s * 0.2
            d = np.minimum(d, sd_segment(x, y, a, cy - s * 0.08 * (-1) ** k, a + s * 0.2,
                                         cy + s * 0.08 * (-1) ** k) - s * 0.03)
    elif kind == 2:  # a looped cross
        d = np.minimum(d, np.abs(sd_circle(x, y, cx, cy - s * 0.25, s * 0.14)) - s * 0.04)
        d = np.minimum(d, sd_segment(x, y, cx, cy - s * 0.1, cx, cy + s * 0.4) - s * 0.045)
        d = np.minimum(d, sd_segment(x, y, cx - s * 0.22, cy + s * 0.02, cx + s * 0.22, cy + s * 0.02) - s * 0.04)
    elif kind == 3:  # an eye
        d = np.minimum(d, np.abs(sd_box(x, y, cx, cy, s * 0.3, s * 0.1)) - s * 0.03)
        d = np.minimum(d, sd_circle(x, y, cx, cy, s * 0.07))
        d = np.minimum(d, sd_segment(x, y, cx - s * 0.1, cy + s * 0.12, cx - s * 0.2, cy + s * 0.35) - s * 0.03)
    elif kind == 4:  # a feather
        d = np.minimum(d, sd_box(x, y, cx, cy, s * 0.08, s * 0.38) - s * 0.03)
    elif kind == 5:  # a disc on a stand
        d = np.minimum(d, sd_circle(x, y, cx, cy - s * 0.15, s * 0.2))
        d = np.minimum(d, sd_box(x, y, cx, cy + s * 0.3, s * 0.25, s * 0.05))
    elif kind == 6:  # three strokes
        for k in (-1, 0, 1):
            d = np.minimum(d, sd_box(x, y, cx + k * s * 0.2, cy, s * 0.04, s * 0.3))
    elif kind == 7:  # a reed hut
        d = np.minimum(d, np.abs(sd_box(x, y, cx, cy + s * 0.05, s * 0.28, s * 0.25)) - s * 0.04)
        d = np.minimum(d, sd_segment(x, y, cx, cy - s * 0.2, cx, cy + s * 0.3) - s * 0.03)
    elif kind == 8:  # a coil
        d = np.minimum(d, np.abs(sd_circle(x, y, cx, cy, s * 0.25)) - s * 0.04)
        d = np.minimum(d, sd_segment(x, y, cx + s * 0.25, cy, cx + s * 0.4, cy - s * 0.3) - s * 0.04)
    else:           # a sitting figure, much simplified
        d = np.minimum(d, sd_circle(x, y, cx - s * 0.05, cy - s * 0.3, s * 0.1))
        d = np.minimum(d, sd_box(x, y, cx - s * 0.05, cy - s * 0.02, s * 0.1, s * 0.18))
        d = np.minimum(d, sd_box(x, y, cx + s * 0.1, cy + s * 0.25, s * 0.2, s * 0.07))
    return d


def _glyph_columns(n, rng, img, colour, cols=4, rows=5, cut=True, margin=0.06, box=(0.0, 0.0, 1.0, 1.0),
                   rules=True):
    """Columns of signs between ruled lines in `box` (u0, v0, u1, v1); cut ones are shaded as if sunk
    into the stone."""
    x, y = _xy(n)
    u0, v0, u1, v1 = box
    inside = (x >= u0) & (x < u1) & (y >= v0) & (y < v1)
    w = (u1 - u0 - 2 * margin) / cols
    if rules:
        for c in range(cols + 1):
            line = inside & (np.abs(x - (u0 + margin + c * w)) < 0.006)
            img[line] = mix(img[line], rgb(colour)[0, 0], 0.6)
    d = np.full(x.shape, 9.0)
    h = (v1 - v0 - 2 * margin) / rows
    for c in range(cols):
        for r in range(rows):
            if rng.random() < 0.12:
                continue
            d = _pictogram(d, x, y, u0 + margin + (c + 0.5) * w, v0 + margin + (r + 0.5) * h, min(w, h) * 0.85,
                           int(rng.integers(10)))
    d = np.where(inside, d, 9.0)
    cov = _cov(d, n, 0.9)
    if cut:
        shadow = _cov(_pictogram_shift(d, n), n, 0.9)
        img = shade(img, 1 - 0.18 * shadow)
    return _paint(img, colour, cov * 0.85)


def _pictogram_shift(d, n):
    k = max(1, n // 64)
    return np.roll(np.roll(d, -k, 0), -k, 1)


def hieroglyphs(n, rng):
    """Columns of carved signs on fine limestone, picked out in faded paint."""
    out = _stone(n, rng, "hieroglyphs", 0.1, 4)
    return _glyph_columns(n, rng, out, (60, 70, 110) if rng.random() < 0.5 else (120, 60, 40))


def _figure(d, x, y, cx, base, h, facing):
    """A striding figure in profile, h tall, feet on `base`."""
    s = h
    d = np.minimum(d, sd_circle(x, y, cx + facing * s * 0.03, base - s * 0.88, s * 0.07))      # head
    d = np.minimum(d, sd_box(x, y, cx, base - s * 0.62, s * 0.09, s * 0.18))                    # body
    d = np.minimum(d, sd_box(x, y, cx, base - s * 0.36, s * 0.11, s * 0.1))                     # kilt
    d = np.minimum(d, sd_segment(x, y, cx, base - s * 0.28, cx - s * 0.1, base) - s * 0.03)     # legs
    d = np.minimum(d, sd_segment(x, y, cx, base - s * 0.28, cx + s * 0.12, base) - s * 0.03)
    d = np.minimum(d, sd_segment(x, y, cx, base - s * 0.72, cx + facing * s * 0.25, base - s * 0.6) - s * 0.025)
    return d


def tomb_paint(n, rng):
    """A painted wall: registers of striding figures on ochre, a band of glyphs, a border."""
    x, y = _xy(n)
    out = _stone(n, rng, "tomb_paint", 0.12, 4)
    for b in (0.08, 0.5, 0.92):
        band = np.abs(y - b) < 0.012
        out[band] = (40, 60, 120)
    colours = [(150, 50, 36), (40, 110, 110), (30, 30, 36), (210, 170, 60)]
    for top, bottom in ((0.1, 0.48), (0.52, 0.9)):
        d = np.full(x.shape, 9.0)
        facing = 1 if rng.random() < 0.5 else -1
        k = int(rng.integers(3, 5))
        for i in range(k):
            d = _figure(d, x, y, (i + 0.5) / k, bottom - 0.02, (bottom - top) * 0.7, facing)
        skin = colours[int(rng.integers(2))]
        out = _paint(out, skin, _cov(d, n, 0.9))
        edge = _cov(np.abs(d) - 0.003, n, 0.9)
        out = _paint(out, (30, 24, 20), edge * 0.7)
        out = _glyph_columns(n, rng, out, (30, 30, 36), cols=8, rows=1, cut=False, margin=0.01,
                             box=(0.02, top + 0.005, 0.98, top + 0.1), rules=False)      # the band of signs
    return shade(out, 0.92 + 0.12 * fbm(n, rng, 3, 3))


def star_ceiling(n, rng):
    """Deep blue with rows of yellow five-pointed stars."""
    x, y = _xy(n)
    out = shade(_base(n, "star_ceiling"), 0.85 + 0.25 * fbm(n, rng, 4, 3))
    d = np.full(x.shape, 9.0)
    for r in range(4):
        for c in range(4):
            cx, cy = (c + 0.5 + 0.5 * (r % 2)) / 4 % 1, (r + 0.5) / 4
            for k in range(5):
                a = np.pi * 2 * k / 5 - np.pi / 2
                d = np.minimum(d, sd_segment(x, y, cx, cy, cx + np.cos(a) * 0.06, cy + np.sin(a) * 0.06) - 0.012)
    return _paint(out, (232, 196, 80), _cov(d, n, 0.9))


def ochre_plaster(n, rng):
    out = _stone(n, rng, "ochre_plaster", 0.2, 5)
    return shade(out, 0.94 + 0.08 * fbm(n, rng, 12, 2))


def mud_brick(n, rng):
    out, _ = _blocks(n, rng, T["mud_brick"], 8, 4, (120, 96, 70), bevel=0.3, tone=0.2)
    return out + speckle(n, rng, 14)[..., None]


def column_lotus(n, rng):
    """A column shaft: bundled stems, bands of colour near the top (u round, v up)."""
    x, y = _xy(n)
    out = _stone(n, rng, "column_lotus", 0.1, 4)
    ribs = 0.5 + 0.5 * np.cos(x * np.pi * 2 * 8)
    out = shade(out, 0.85 + 0.2 * ribs)
    for k, c in enumerate([(40, 60, 130), (180, 60, 40), (40, 110, 90), (210, 170, 60)]):
        band = np.abs(y - (0.08 + k * 0.05)) < 0.018
        out[band] = c
    return out


def coffin_paint(n, rng):
    """A painted coffin lid: gold with blue stripes and a band of glyphs."""
    x, y = _xy(n)
    out = palette(fbm(n, rng, 4, 3), [(0.0, (190, 140, 40)), (1.0, (236, 196, 90))])
    stripe = ((x * 10) % 1 < 0.45) & (y < 0.55)
    out[stripe] = mix(out[stripe], rgb((30, 50, 130))[0, 0], 0.85)
    band = (np.abs(x - 0.5) < 0.12) & (y > 0.58)
    out[band] = (236, 224, 196)
    return _glyph_columns(n, rng, out, (30, 50, 130), cols=1, rows=4, cut=False, margin=0.01,
                          box=(0.38, 0.6, 0.62, 0.99), rules=False)


def faience(n, rng):
    """Turquoise glaze, crazed, darker in the hollows."""
    out = shade(_base(n, "faience"), 0.85 + 0.25 * fbm(n, rng, 6, 3))
    craze = np.abs(fbm(n, rng, 12, 2) - 0.5) < 0.012
    out[craze] *= 0.7
    return out


def gold_leaf(n, rng):
    """Beaten gold: bright, a little uneven, with tiny flecks of red."""
    out = palette(fbm(n, rng, 5, 4), [(0.0, (176, 120, 30)), (0.6, (236, 190, 70)), (1.0, (255, 230, 140))])
    out[rng.random((n, n)) > 0.995] = (180, 70, 40)
    return out


def lapis(n, rng):
    out = shade(_base(n, "lapis"), 0.8 + 0.35 * fbm(n, rng, 6, 4))
    out[rng.random((n, n)) > 0.985] = (230, 200, 90)
    return out


def seal_plaster(n, rng):
    """A plastered blocking wall stamped all over with oval seals."""
    x, y = _xy(n)
    out = _stone(n, rng, "seal_plaster", 0.2, 5)
    d = np.full(x.shape, 9.0)
    for r in range(4):
        for c in range(3):
            cx, cy = (c + 0.5 + 0.3 * (r % 2)) / 3 % 1, (r + 0.5) / 4
            d = np.minimum(d, np.abs(sd_box(x, y, cx, cy, 0.06, 0.08) - 0.03) - 0.008)
            d = np.minimum(d, sd_box(x, y, cx, cy, 0.012, 0.04))
    return _paint(shade(out, 1 - 0.1 * _cov(d + 0.006, n)), (150, 120, 90), _cov(d, n) * 0.8)


def false_door(n, rng):
    """A carved false door: nested jambs, a drum over the doorway, a panel of glyphs."""
    x, y = _xy(n)
    out = _stone(n, rng, "false_door", 0.12, 4)
    for k, w in enumerate((0.42, 0.32, 0.2)):
        r = (np.abs(x - 0.5) < w) & (y > 0.08 + k * 0.08)
        out[r] = shade(out[r], 0.88)
        edge = r & ((np.abs(np.abs(x - 0.5) - w) < 0.01) | (np.abs(y - 0.08 - k * 0.08) < 0.01))
        out[edge] *= 0.6
    drum = (np.abs(y - 0.34) < 0.025) & (np.abs(x - 0.5) < 0.2)
    out[drum] *= 0.7
    door = (np.abs(x - 0.5) < 0.1) & (y > 0.38)
    out[door] *= 0.55
    return _glyph_columns(n, rng, out, (70, 60, 50), cols=3, rows=1, margin=0.0, box=(0.32, 0.12, 0.68, 0.3))


def frieze(n, rng):
    """A border of upright feathers in turns of colour over a band of blue."""
    x, y = _xy(n)
    out = _base(n, "frieze").copy()
    k = np.floor(x * 8).astype(int)
    colours = np.array([(40, 60, 130), (180, 60, 40), (40, 110, 90), (210, 170, 60)], float)
    fx = (x * 8) % 1
    shape = (np.abs(fx - 0.5) < 0.38 - 0.2 * np.clip(0.25 - y, 0, 1) * 4) & (y < 0.7)
    out[shape] = colours[k[shape] % 4]
    out[(y > 0.74) & (y < 0.9)] = (40, 60, 130)
    out[np.abs(fx - 0.5) < 0.03] *= 0.7
    return shade(out, 0.9 + 0.15 * fbm(n, rng, 4, 3))


def linen_wrap(n, rng):
    """Strips of old linen wound across each other, browned with resin."""
    x, y = _xy(n)
    out = _stone(n, rng, "linen_wrap", 0.15, 5)
    a = np.sin((x * 0.6 + y) * np.pi * 14)
    b = np.sin((x * -0.6 + y) * np.pi * 11)
    out = shade(out, 0.85 + 0.1 * (a > 0.6) + 0.08 * (b > 0.7))
    out = mix(out, rgb((120, 90, 50)), np.clip(fbm(n, rng, 4, 3) - 0.55, 0, 1) * 1.5)
    return out


PAINTERS = {name: fn for name, fn in globals().items() if name in T and callable(fn)}
