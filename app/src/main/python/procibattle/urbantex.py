"""Atlas tiles of the "urban" layout that the rts atlas does not have: road
surfaces and paint, sign faces, lamps, shopfronts, awnings, billboards, roofs,
facades, car paints and plastics. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down; vertical faces map "down" to the
bottom of the tile).
"""

import math

import numpy as np

from . import atlas, signs
from .noise import fbm, mix, palette, rgb, shade, speckle

SHOP_WORDS = ["CAFE", "BAKERY", "BOOKS", "DINER", "HOTEL", "PHARMACY", "BARBER", "GROCER", "TOYS", "FLOWERS",
              "BANK", "CINEMA", "PIZZA", "NOODLES", "RECORDS", "HARDWARE", "BAR", "LAUNDRY", "TAILOR", "MARKET"]
_SYL = ["ZO", "KA", "LU", "MI", "RO", "VEX", "NOR", "TA", "QUI", "BEL", "OX", "DY", "FIZ", "GRO", "SOL"]


def _xy(n):
    y, x = np.mgrid[0:n, 0:n]
    return (x + 0.5) / n, (y + 0.5) / n


def _cov(d, n, soft=0.7):
    """Anti-aliased coverage of the inside (d < 0) of a signed distance in tile units."""
    return np.clip(0.5 - d * n / soft, 0.0, 1.0)


def _fill(n, colour):
    return np.broadcast_to(rgb(colour), (n, n, 3)).copy()


def _paint(img, colour, cov):
    c = rgb(colour)[0, 0]
    img[:] = img * (1 - cov[..., None]) + c * cov[..., None]
    return img


def _text_mask(s, max_w, max_h, whole=True):
    """Boolean mask of `s` in the 5x7 pixel font, scaled to fit max_w x max_h pixels: by a whole
    number when it fits at 1:1 or more (whole=True), otherwise to the exact size."""
    from .ui import FONT_H, FONT_W, _glyph_bits

    w = len(s) * (FONT_W + 1) - 1
    m = np.zeros((FONT_H, w), bool)
    for i, ch in enumerate(s):
        m[:, i * (FONT_W + 1):i * (FONT_W + 1) + FONT_W] |= _glyph_bits(ch)
    scale = min(max_w / w, max_h / FONT_H)
    if scale >= 1 and whole:
        k = int(scale)
        return np.repeat(np.repeat(m, k, 0), k, 1)
    th, tw = max(1, int(FONT_H * scale + 1e-6)), max(1, int(w * scale + 1e-6))
    ys = (np.arange(th) / scale).astype(int).clip(0, FONT_H - 1)
    xs = (np.arange(tw) / scale).astype(int).clip(0, w - 1)
    return m[ys][:, xs]


def _small_text_mask(s):
    """Boolean mask of `s` in the 3 x 5 pixel font at 1:1 (one clear column between glyphs)."""
    from .ui import SMALL_FONT_H, _small_glyph_bits

    glyphs = [_small_glyph_bits(ch) for ch in s]
    w = sum(g.shape[1] for g in glyphs) + len(glyphs) - 1
    m = np.zeros((SMALL_FONT_H, max(w, 1)), bool)
    x = 0
    for g in glyphs:
        m[:, x:x + g.shape[1]] = g
        x += g.shape[1] + 1
    return m


TEXT_LOG = []      # while text_log() is on: one dict per string ("text") or block of small print ("pseudo")
_logging = [0]


class text_log:
    """Record every string the painters draw (with text_log() as log: ...; log is a list of dicts)."""

    def __enter__(self):
        _logging[0] += 1
        self.start = len(TEXT_LOG)
        self.entries = []
        return self.entries

    def __exit__(self, *exc):
        self.entries.extend(TEXT_LOG[self.start:])
        _logging[0] -= 1
        if not _logging[0]:
            TEXT_LOG.clear()
        return False


def _log_text(img, s, colour, x0, y0, w, h, cx, cy, max_w, max_h, dropped):
    """Note a string about to be drawn: its box in pixels and what lies under it."""
    n = img.shape[0]
    ys, xs = slice(max(y0, 0), min(y0 + h, n)), slice(max(x0, 0), min(x0 + w, n))
    under = img[ys, xs].reshape(-1, 3) if ys.stop > ys.start and xs.stop > xs.start else np.zeros((0, 3))
    busy = 0.0
    if len(under):
        from .lettering import contrast
        med = np.median(under, axis=0)
        lum = under @ np.array([0.2126, 0.7152, 0.0722])
        ml = float(med @ np.array([0.2126, 0.7152, 0.0722]))
        if contrast((ml,) * 3, (lum.min(),) * 3) > 1.6 or contrast((ml,) * 3, (lum.max(),) * 3) > 1.6:
            busy = float(np.mean([contrast((ml,) * 3, (v,) * 3) > 1.6 for v in lum]))
    crowd = 0.0                 # the share of the ring of pixels round the text that stands out from its ground
    if len(under):
        from .lettering import contrast
        ml = float(np.median(under, axis=0) @ np.array([0.2126, 0.7152, 0.0722]))
        lum = img @ np.array([0.2126, 0.7152, 0.0722])
        sides = []
        for (ya, yb, xa, xb) in ((y0 - 1, y0, x0, x0 + w), (y0 + h, y0 + h + 1, x0, x0 + w),
                                 (y0, y0 + h, x0 - 1, x0), (y0, y0 + h, x0 + w, x0 + w + 1)):
            ring = lum[max(ya, 0):min(yb, n), max(xa, 0):min(xb, n)].ravel()
            if len(ring):
                sides.append(np.mean([contrast((ml,) * 3, (v,) * 3) > 1.6 for v in ring]))
        crowd = float(max(sides)) if sides else 0.0
    TEXT_LOG.append({"kind": "text", "busy": busy, "crowd": crowd, "text": s, "colour": tuple(float(c) for c in rgb(colour)[0, 0]), "tile": n,
                     "box": (x0, y0, w, h), "cap_px": h, "max": (max_w * n, max_h * n),
                     "centre": (cx, cy), "clipped": x0 < 0 or y0 < 0 or x0 + w > n or y0 + h > n,
                     "under": np.median(under, axis=0) if len(under) else None, "dropped": dropped})


def _text(img, s, colour, cx, cy, max_w, max_h, ss=4):
    """Draw text centred at (cx, cy) (tile units), as large as fits max_w x max_h (tile units).
    At whole-number scales the 5 x 7 font is drawn crisp. Where that will not fit but 5 rows will,
    the 3 x 5 font is drawn crisp at 1:1. Smaller still, the 5 x 7 font is drawn ss times over size
    and averaged down (anti-aliased), so no row or column of a glyph is dropped."""
    n = img.shape[0]
    pw, ph = max(1, int(max_w * n)), max(1, int(max_h * n))
    m = _text_mask(s, pw, ph)
    small = _small_text_mask(s) if m.shape[0] < 7 else None
    if m.shape[0] >= 7:
        cov = m.astype(float)
    elif small.shape[0] <= ph and small.shape[1] <= pw:
        cov = small.astype(float)
    else:
        big = _text_mask(s, pw * ss, ph * ss, whole=False).astype(float)
        h, w = big.shape[0] // ss, big.shape[1] // ss
        cov = big[:h * ss, :w * ss].reshape(h, ss, w, ss).mean(axis=(1, 3))
    h, w = cov.shape
    y0, x0 = int(round(cy * n - h / 2)), int(round(cx * n - w / 2))
    if _logging[0]:
        _log_text(img, s, colour, x0, y0, w, h, cx, cy, max_w, max_h, False)
    ys, xs = slice(max(y0, 0), min(y0 + h, n)), slice(max(x0, 0), min(x0 + w, n))
    c = cov[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0, None]
    img[ys, xs] = img[ys, xs] * (1 - c) + rgb(colour)[0, 0] * c
    return img


def _sd_poly(x, y, pts):
    from .ui import sd_polygon
    return sd_polygon(x, y, pts)


def _grain(img, rng, amount=0.06):
    n = img.shape[0]
    return shade(img, 1.0 - amount + 2 * amount * fbm(n, rng, 4, 4)) + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- roads

def asphalt(n, rng):
    from .texgen import WORLD_TEXTURES
    return WORLD_TEXTURES["asphalt"](n, rng)[0]


def cobble(n, rng):
    from .texgen import WORLD_TEXTURES
    return WORLD_TEXTURES["cobble"](n, rng)[0]


def gravel(n, rng):
    from .texgen import WORLD_TEXTURES
    return WORLD_TEXTURES["gravel"](n, rng)[0]


def water(n, rng):
    from .texgen import WORLD_TEXTURES
    return WORLD_TEXTURES["water"](n, rng)[0]


def paving(n, rng):
    """Square slabs, 4 x 4 per tile (the roads kit maps a tile to 2 m, so 0.5 m slabs)."""
    x, y = _xy(n)
    k = 4
    cell = (np.floor(x * k) + 7 * np.floor(y * k)).astype(int)
    tone = (np.sin(cell * 12.9898) * 43758.5453) % 1.0
    out = shade(_fill(n, atlas.URBAN_COLOURS["paving"]), 0.9 + 0.12 * tone + 0.08 * fbm(n, rng, 4, 4))
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    joint = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy)) < 0.04
    out[joint] *= 0.72
    return out + speckle(n, rng, 8)[:, :, None]


def kerb(n, rng):
    x, y = _xy(n)
    out = shade(_fill(n, atlas.URBAN_COLOURS["kerb"]), 0.9 + 0.12 * fbm(n, rng, 4, 4))
    out[((x * 4) % 1.0) < 0.03] *= 0.8  # block joints
    out = shade(out, 1.0 - 0.25 * np.clip((y - 0.7) / 0.3, 0, 1))  # dirt at the gutter
    return out + speckle(n, rng, 6)[:, :, None]


def _road_paint(n, rng, colour):
    out = shade(_fill(n, colour), 0.94 + 0.08 * fbm(n, rng, 4, 4))
    worn = fbm(n, rng, 6, 4) > 0.72
    out[worn] = mix(out[worn], rgb(atlas.URBAN_COLOURS["asphalt"])[0, 0], 0.45)
    return out


def road_white(n, rng):
    return _road_paint(n, rng, atlas.URBAN_COLOURS["road_white"])


def road_yellow(n, rng):
    return _road_paint(n, rng, atlas.URBAN_COLOURS["road_yellow"])


def manhole(n, rng):
    x, y = _xy(n)
    out = asphalt(n, rng)
    r = np.hypot(x - 0.5, y - 0.5)
    lid = r < 0.46
    out[lid] = rgb((74, 72, 70))[0, 0] * (0.9 + 0.15 * fbm(n, rng, 4, 3)[lid][:, None])
    out[(r > 0.44) & (r < 0.48)] = rgb((48, 46, 44))[0, 0]
    grid = (((x * 10) % 1.0) < 0.25) ^ (((y * 10) % 1.0) < 0.25)
    out[lid & (r < 0.4) & grid] *= 0.75
    return out


# --------------------------------------------------------------------------- sign faces

def _sign(n, rng, kind):
    """Paint a sign face: background outside the shape is the plate's back grey."""
    x, y = _xy(n)
    out = _fill(n, (150, 152, 154))
    shape = signs.SHAPES[kind]
    d = _sd_poly(x, y, shape)
    red, white, blue, black = (196, 30, 36), (240, 240, 236), (34, 82, 170), (24, 24, 26)
    green = (30, 104, 64)
    if kind == "stop":
        _paint(out, white, _cov(d, n))
        _paint(out, red, _cov(d + 0.035, n))
        _text(out, "STOP", white, 0.5, 0.5, 0.74, 0.3)
    elif kind in ("yield", "warning"):
        _paint(out, red, _cov(d, n))
        _paint(out, white if kind == "yield" else (238, 230, 200), _cov(d + 0.09, n))
        if kind == "warning":
            _text(out, "!", black, 0.5, 0.6, 0.2, 0.4)
    elif kind == "speed":
        _paint(out, red, _cov(d, n))
        _paint(out, white, _cov(d + 0.08, n))
        _text(out, "50", black, 0.5, 0.5, 0.56, 0.4)
    elif kind == "noentry":
        _paint(out, red, _cov(d, n))
        from .ui import sd_box
        _paint(out, white, _cov(sd_box(x, y, 0.5, 0.5, 0.34, 0.09), n))
    elif kind == "info":
        _paint(out, blue, _cov(d, n))
        from .ui import sd_segment
        arrow = np.minimum(sd_segment(x, y, 0.5, 0.78, 0.5, 0.3) - 0.07,
                           _sd_poly(x, y, [(0.5, 0.16), (0.73, 0.42), (0.27, 0.42)]))
        _paint(out, white, _cov(arrow, n))
    elif kind == "parking":
        from .ui import sd_box
        _paint(out, white, _cov(sd_box(x, y, 0.5, 0.5, 0.46, 0.46, 0.06), n))
        _paint(out, blue, _cov(sd_box(x, y, 0.5, 0.5, 0.42, 0.42, 0.05), n))
        _text(out, "P", white, 0.5, 0.5, 0.5, 0.62)
    elif kind == "crossing":
        from .ui import sd_box, sd_circle, sd_segment
        _paint(out, blue, _cov(sd_box(x, y, 0.5, 0.5, 0.46, 0.46, 0.05), n))
        _paint(out, white, _cov(_sd_poly(x, y, [(0.5, 0.1), (0.9, 0.86), (0.1, 0.86)]), n))
        body = np.minimum.reduce([
            sd_circle(x, y, 0.53, 0.36, 0.05), sd_segment(x, y, 0.52, 0.42, 0.48, 0.6) - 0.035,
            sd_segment(x, y, 0.48, 0.6, 0.4, 0.78) - 0.03, sd_segment(x, y, 0.48, 0.6, 0.58, 0.78) - 0.03,
            sd_segment(x, y, 0.51, 0.47, 0.4, 0.56) - 0.025, sd_segment(x, y, 0.51, 0.47, 0.62, 0.53) - 0.025])
        _paint(out, black, _cov(body, n))
        _paint(out, black, _cov(sd_box(x, y, 0.5, 0.8, 0.3, 0.012), n))
    elif kind == "noparking":
        from .ui import sd_segment
        _paint(out, red, _cov(d, n))
        _paint(out, blue, _cov(d + 0.08, n))
        _paint(out, red, _cov(sd_segment(x, y, 0.24, 0.24, 0.76, 0.76) - 0.045, n))
    elif kind == "street":
        out[:] = rgb(green)[0, 0]
        from .ui import sd_box
        frame = sd_box(x, y, 0.5, 0.5, 0.48, 0.105, 0.02)
        _paint(out, white, _cov(np.abs(frame) - 0.008, n))
        _text(out, _street_name(rng), white, 0.5, 0.5, 0.86, 0.12)
    elif kind == "direction":
        out[:] = rgb(green)[0, 0]
        from .ui import sd_box
        frame = sd_box(x, y, 0.5, 0.5, 0.48, 0.23, 0.03)
        _paint(out, white, _cov(np.abs(frame) - 0.01, n))
        _text(out, "CENTRE", white, 0.42, 0.39, 0.6, 0.1)
        _text(out, "HARBOUR", white, 0.42, 0.61, 0.6, 0.1)
        for cy, pts in ((0.39, [(0.94, 0.39), (0.84, 0.32), (0.84, 0.46)]),
                        (0.61, [(0.89, 0.54), (0.82, 0.68), (0.96, 0.68)])):
            _paint(out, white, _cov(_sd_poly(x, y, pts), n))
    out = _grain(out, rng, 0.03)
    return out


def _street_name(rng):
    first = ["OAK", "ELM", "MAIN", "HIGH", "MILL", "PARK", "KING", "RIVER", "CHURCH", "STATION", "LAKE", "HILL"]
    return f"{first[int(rng.integers(len(first)))]} ST"


def sign_back(n, rng):
    x, y = _xy(n)
    out = shade(_fill(n, atlas.URBAN_COLOURS["sign_back"]), 0.9 + 0.15 * fbm(n, rng, 2, 3, stretch=(1, 6)))
    return out + speckle(n, rng, 5)[:, :, None]


# --------------------------------------------------------------------------- lamps

def _lamp(n, rng, colour):
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5) / 0.5
    c = rgb(colour)[0, 0]
    hot = np.clip(1.0 - r, 0, 1) ** 1.5
    out = c * (0.7 + 0.3 * hot[..., None]) + np.array([255.0, 255.0, 255.0]) * 0.45 * hot[..., None] ** 3
    return np.clip(out, 0, 255)


def lamp_red(n, rng):
    return _lamp(n, rng, atlas.URBAN_COLOURS["lamp_red"])


def lamp_amber(n, rng):
    return _lamp(n, rng, atlas.URBAN_COLOURS["lamp_amber"])


def lamp_green(n, rng):
    return _lamp(n, rng, atlas.URBAN_COLOURS["lamp_green"])


def lamp_white(n, rng):
    return _lamp(n, rng, atlas.URBAN_COLOURS["lamp_white"])


def _neon(n, rng, colour):
    x, y = _xy(n)
    c = rgb(colour)[0, 0]
    band = np.abs(np.sin(y * math.pi))  # a glowing tube runs along u
    return np.clip(c * (0.6 + 0.4 * band[..., None]) + 255 * 0.35 * band[..., None] ** 6, 0, 255)


def neon_pink(n, rng):
    return _neon(n, rng, atlas.URBAN_COLOURS["neon_pink"])


def neon_cyan(n, rng):
    return _neon(n, rng, atlas.URBAN_COLOURS["neon_cyan"])


# --------------------------------------------------------------------------- city

def shopfront(n, rng):
    """One shop bay: fascia band on top, big windows with a door, low stall riser."""
    x, y = _xy(n)
    frame = rgb((46, 48, 52))[0, 0]
    out = _fill(n, (46, 48, 52))
    glass = (y > 0.14) & (y < 0.86) & (np.abs(x - 0.5) < 0.46)
    sky = palette(np.clip(y * 1.4 - 0.2 + 0.2 * fbm(n, rng, 2, 3), 0, 1),
                  [(0.0, (150, 184, 206)), (0.5, (74, 104, 128)), (1.0, (40, 52, 66))])
    out[glass] = sky[glass]
    streak = (np.abs(((x - y * 0.6) * 5) % 1.0 - 0.5) < 0.05) & glass
    out[streak] = mix(out[streak], rgb((220, 230, 240))[0, 0], 0.5)
    out[(np.abs(x - 0.5) < 0.012) & glass] = frame  # mullion
    door = (np.abs(x - 0.7) < 0.11) & (y > 0.3) & (y < 0.86)
    out[door & (np.abs(np.abs(x - 0.7) - 0.11) < 0.012)] = frame
    out[(y > 0.86)] = rgb((110, 100, 92))[0, 0]  # riser
    out[(y < 0.14)] = rgb((60, 62, 68))[0, 0]  # fascia (a shop_sign board goes in front)
    return _grain(out, rng, 0.03)


def _awning(n, rng, colour):
    x, y = _xy(n)
    stripes = ((x * 8) % 1.0) < 0.5
    out = np.where(stripes[..., None], rgb(colour)[0, 0], rgb((236, 232, 220))[0, 0])
    out = shade(out, 0.9 + 0.12 * fbm(n, rng, 4, 3))
    out = shade(out, 1.0 - 0.18 * y)
    return out


def awning_red(n, rng):
    return _awning(n, rng, atlas.URBAN_COLOURS["awning_red"])


def awning_green(n, rng):
    return _awning(n, rng, atlas.URBAN_COLOURS["awning_green"])


def awning_blue(n, rng):
    return _awning(n, rng, atlas.URBAN_COLOURS["awning_blue"])


def _brand(rng):
    from .lettering import made_up_name
    return made_up_name(rng, 2, 7, pool=_SYL)


def billboard(n, rng):
    """Two adverts, one in each half (v 0-0.5 and 0.5-1)."""
    x, y = _xy(n)
    out = _fill(n, (230, 228, 220))
    schemes = [((214, 40, 40), (250, 230, 90)), ((30, 90, 190), (240, 240, 240)), ((40, 150, 80), (250, 250, 230)),
               ((250, 150, 30), (30, 30, 40)), ((120, 50, 160), (250, 210, 240))]
    for half, (u0, v0, u1, v1) in enumerate(signs.BILLBOARD_HALVES):
        bg, fg = schemes[int(rng.integers(len(schemes)))]
        region = (y >= v0) & (y < v1)
        out[region] = rgb(bg)[0, 0]
        cy = (v0 + v1) / 2
        # a big product shape on the right, the brand name on the left
        from .ui import sd_circle
        blob = sd_circle(x, y, 0.8, cy, 0.17)
        _paint(out, fg, _cov(blob, n) * region)
        _paint(out, bg, _cov(sd_circle(x, y, 0.8, cy, 0.09), n) * region)
        _text(out, _brand(rng), fg, 0.34, cy - 0.06, 0.56, 0.17)
        _text(out, ["NEW!", "SALE", "HOT!", "WOW!"][int(rng.integers(4))], fg, 0.34, cy + 0.13, 0.4, 0.12)
        out[region & ((np.abs(y - v0) < 0.012) | (np.abs(y - v1) < 0.012) | (x < 0.012) | (x > 0.988))] = 245
    return _grain(out, rng, 0.03)


def poster(n, rng):
    """Two portrait posters, side by side (u 0-0.5 and 0.5-1)."""
    x, y = _xy(n)
    out = _fill(n, (40, 40, 44))
    for u0, v0, u1, v1 in signs.POSTER_HALVES:
        region = (x >= u0) & (x < u1)
        top, bottom = [(220, 80, 60), (60, 120, 200), (240, 190, 60), (90, 170, 120)][int(rng.integers(4))], \
            (30, 30, 40)
        grad = palette(y, [(0.0, top), (1.0, bottom)])
        out[region] = grad[region]
        cx = (u0 + u1) / 2
        from .ui import sd_circle
        _paint(out, (250, 240, 220), _cov(sd_circle(x, y, cx, 0.38, 0.12), n) * region)
        _text(out, _SYL[int(rng.integers(len(_SYL)))], (250, 250, 250), cx, 0.72, 0.44, 0.12)
    return _grain(out, rng, 0.03)


def shop_sign(n, rng):
    """Four shop-name boards, one per horizontal band (see signs.SHOP_SIGN_BANDS)."""
    x, y = _xy(n)
    out = _fill(n, (30, 30, 30))
    words = list(SHOP_WORDS)
    rng.shuffle(words)
    colours = [((24, 60, 40), (236, 220, 170)), ((120, 30, 34), (250, 240, 220)), ((30, 40, 80), (240, 200, 80)),
               ((236, 230, 214), (40, 40, 46)), ((60, 40, 30), (230, 200, 140))]
    for i, (u0, v0, u1, v1) in enumerate(signs.SHOP_SIGN_BANDS):
        bg, fg = colours[int(rng.integers(len(colours)))]
        region = (y >= v0) & (y < v1)
        out[region] = rgb(bg)[0, 0]
        out[region & ((y - v0 < 0.015) | (v1 - y < 0.015))] = rgb(fg)[0, 0]
        _text(out, words[i], fg, 0.5, (v0 + v1) / 2, 0.86, (v1 - v0) * 0.55)
    return _grain(out, rng, 0.02)


def roof_tar(n, rng):
    out = shade(_fill(n, atlas.URBAN_COLOURS["roof_tar"]), 0.85 + 0.25 * fbm(n, rng, 4, 5))
    return out + speckle(n, rng, 14)[:, :, None]


def siding(n, rng):
    x, y = _xy(n)
    k = 10
    fy = (y * k) % 1.0
    out = shade(_fill(n, atlas.URBAN_COLOURS["siding"]), 0.88 + 0.16 * fy + 0.05 * fbm(n, rng, 2, 3, stretch=(1, 6)))
    out[fy < 0.07] *= 0.7
    return out


def shingle(n, rng):
    x, y = _xy(n)
    k = 8
    row = np.floor(y * k)
    fx = (x * k + 0.5 * (row % 2)) % 1.0
    tone = (np.sin((np.floor(x * k + 0.5 * (row % 2)) + 13 * row) * 12.9898) * 43758.5453) % 1.0
    out = shade(_fill(n, atlas.URBAN_COLOURS["shingle"]), 0.82 + 0.3 * tone)
    out[((y * k) % 1.0) > 0.88] *= 0.6
    out[fx < 0.05] *= 0.7
    return out + speckle(n, rng, 6)[:, :, None]


def office_glass(n, rng):
    """Curtain wall: 2 x 2 panes per tile (the city kit maps a tile to one 3 m bay and floor... x2)."""
    x, y = _xy(n)
    sky = palette(np.clip(y * 0.9 + 0.25 * fbm(n, rng, 2, 3), 0, 1),
                  [(0.0, (150, 190, 214)), (0.5, (86, 126, 156)), (1.0, (48, 70, 96))])
    out = sky.copy()
    k = 2
    cell = (np.floor(x * k) + 3 * np.floor(y * k)).astype(int)
    lit = ((np.sin(cell * 78.233 + rng.integers(1000)) * 43758.5453) % 1.0) > 0.75
    out[lit] = mix(out[lit], rgb((240, 220, 160))[0, 0], 0.35)
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    mull = (fx < 0.03) | (fx > 0.97) | (fy < 0.03) | (fy > 0.97)
    out[mull] = rgb((70, 76, 84))[0, 0]
    return out


def office_band(n, rng):
    out = shade(_fill(n, atlas.URBAN_COLOURS["office_band"]), 0.9 + 0.12 * fbm(n, rng, 2, 3, stretch=(1, 8)))
    return out + speckle(n, rng, 4)[:, :, None]


def _car_paint(n, rng, colour):
    x, y = _xy(n)
    out = shade(_fill(n, colour), 0.86 + 0.24 * (1 - y))
    out = out + 60 * np.clip(1 - np.abs(y - 0.3) * 14, 0, 1)[..., None] * 0.5  # a soft highlight band
    return np.clip(out + speckle(n, rng, 2)[:, :, None], 0, 255)


def _plastic(n, rng, colour):
    return shade(_fill(n, colour), 0.92 + 0.1 * fbm(n, rng, 3, 3)) + speckle(n, rng, 3)[:, :, None]


def white_paint(n, rng):
    return _grain(_fill(n, atlas.URBAN_COLOURS["white_paint"]), rng, 0.04)


PAINTERS = {
    "asphalt": asphalt, "paving": paving, "kerb": kerb, "road_white": road_white, "road_yellow": road_yellow,
    "cobble": cobble, "manhole": manhole, "gravel": gravel, "sign_back": sign_back,
    "lamp_red": lamp_red, "lamp_amber": lamp_amber, "lamp_green": lamp_green, "lamp_white": lamp_white,
    "shopfront": shopfront, "awning_red": awning_red, "awning_green": awning_green, "awning_blue": awning_blue,
    "billboard": billboard, "neon_pink": neon_pink, "neon_cyan": neon_cyan, "roof_tar": roof_tar,
    "siding": siding, "shingle": shingle, "office_glass": office_glass, "office_band": office_band,
    "shop_sign": shop_sign, "water": water, "poster": poster, "white_paint": white_paint,
}
for _kind in signs.KINDS:
    PAINTERS[signs.material(_kind)] = (lambda k: lambda n, rng: _sign(n, rng, k))(_kind)
for _c in ("red", "blue", "white", "black", "yellow", "silver", "green"):
    PAINTERS[f"car_{_c}"] = (lambda c: lambda n, rng: _car_paint(n, rng, atlas.URBAN_COLOURS[c]))(f"car_{_c}")
for _p in ("plastic_green", "plastic_grey", "plastic_blue", "orange"):
    PAINTERS[_p] = (lambda c: lambda n, rng: _plastic(n, rng, atlas.URBAN_COLOURS[c]))(_p)
