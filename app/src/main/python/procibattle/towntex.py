"""Atlas tiles for suburbs and small towns (the "urban" layout) and for the
old west and medieval eras (the "rustic" layout): house siding, shingles,
garage and front doors, windows and shutters, lawns and gardens, barn boards,
weathered and painted boards, adobe, daub, thatch, logs, stonework, small-pane
and leaded windows, plank doors, barrels, sacks, rope, trade signs and
striped cloth. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down; walls put the ground at the bottom).
"""

import math

import numpy as np

from . import atlas, signs
from .noise import fbm, mix, palette, rgb, shade, speckle, worley
from .structtex import _courses, _grime
from .urbantex import _cov, _fill, _sd_poly, _text_mask, _xy
from .sitetex import _rand, _wear
from .ui import sd_box, sd_circle, sd_segment

U = atlas.URBAN_COLOURS
R = atlas.RUSTIC_COLOURS


def _hash2(a, b):
    return _rand(a * 157.0 + b * 311.0)


# --------------------------------------------------------------------------- walls and roofs (urban)

def _lap(n, rng, colour, boards=10):
    """Lap siding: horizontal boards, each lit at the bottom edge and shadowed under the one above."""
    x, y = _xy(n)
    fy = (y * boards) % 1.0
    out = shade(_fill(n, colour), 0.88 + 0.16 * fy + 0.05 * fbm(n, rng, 2, 3, stretch=(1, 6)))
    out[fy < 0.07] *= 0.7
    return out + speckle(n, rng, 3)[:, :, None]


def siding_blue(n, rng):
    return _lap(n, rng, U["siding_blue"])


def siding_cream(n, rng):
    return _lap(n, rng, U["siding_cream"])


def siding_sage(n, rng):
    return _lap(n, rng, U["siding_sage"])


def barn_red(n, rng):
    """Board and batten, faded and dirty towards the ground."""
    x, y = _xy(n)
    boards = 6
    fx = (x * boards) % 1.0
    board = np.floor(x * boards)
    out = shade(_fill(n, U["barn_red"]), 0.86 + 0.14 * _rand(board)[:, :] + 0.12 * fbm(n, rng, 3, 5, stretch=(6, 1)))
    batten = (fx < 0.1) | (fx > 0.94)
    out[batten] *= 1.12
    out[(fx > 0.1) & (fx < 0.13)] *= 0.6
    fade = np.clip(fbm(n, rng, 4, 4) - 0.5, 0, 1) * 0.8
    out = mix(out, rgb((150, 128, 110)), fade)
    return _grime(n, rng, out, 0.35) + speckle(n, rng, 8)[:, :, None]


def _shingles(n, rng, colour, rows=8):
    x, y = _xy(n)
    row = np.floor(y * rows)
    sx = x * rows + 0.5 * (row % 2)
    tone = _hash2(np.floor(sx), row)
    out = shade(_fill(n, colour), 0.8 + 0.32 * tone)
    out[((y * rows) % 1.0) > 0.86] *= 0.55
    out[(sx % 1.0) < 0.05] *= 0.7
    return out + speckle(n, rng, 10)[:, :, None]


def shingle_dark(n, rng):
    return _shingles(n, rng, U["shingle_dark"])


def brick_buff(n, rng):
    out, _ = _courses(n, rng, 8, 4, rgb((210, 204, 190))[0, 0],
                      lambda n: shade(_fill(n, U["brick_buff"]), 0.9 + 0.2 * fbm(n, rng, 8, 3)))
    return _grime(n, rng, out) + speckle(n, rng, 10)[:, :, None]


def garage_door(n, rng):
    """A sectional door: four ribbed panels, a row of small windows in the top one."""
    x, y = _xy(n)
    out = shade(_fill(n, U["garage_door"]), 0.95 + 0.05 * fbm(n, rng, 2, 3))
    fy = (y * 4) % 1.0
    out[fy < 0.04] *= 0.62
    out[(fy > 0.96)] *= 1.04
    for k in range(4):                                   # recessed panel outlines
        cx = (k + 0.5) / 4
        d = np.maximum(np.abs(x - cx) - 0.1, np.abs(fy - 0.5) - 0.3)
        out[(d < 0.0) & (d > -0.012)] *= 0.8
        win = (np.abs(x - cx) < 0.085) & (y > 0.05) & (y < 0.18)
        out[win] = palette(y[win] * 5, [(0.0, (60, 80, 100)), (1.0, (120, 150, 170))])
    out[(x < 0.02) | (x > 0.98)] *= 0.7
    return _wear(out, rng, amount=0.15)


def house_window(n, rng):
    """A double-hung window: white frame, two sashes of 2 x 2 panes, sky in the glass."""
    x, y = _xy(n)
    sky = palette(np.clip(y * 0.8 + 0.3 * fbm(n, rng, 2, 3), 0, 1),
                  [(0.0, (180, 206, 222)), (0.45, (110, 140, 162)), (1.0, (50, 64, 82))])
    out = sky.copy()
    glint = (np.abs((x - y * 0.6) - 0.15) < 0.05) | (np.abs((x - y * 0.6) - 0.3) < 0.02)
    out[glint] = mix(out[glint], rgb((230, 240, 244))[0, 0], 0.4)
    frame = (x < 0.08) | (x > 0.92) | (y < 0.06) | (y > 0.94) | (np.abs(y - 0.5) < 0.035)
    mull = (np.abs(x - 0.5) < 0.018) | (np.abs(y - 0.28) < 0.016) | (np.abs(y - 0.72) < 0.016)
    out[frame | mull] = rgb((236, 234, 226))[0, 0]
    out[(np.abs(y - 0.5) < 0.035) & (np.abs(y - 0.5) > 0.03)] *= 0.8
    return out + speckle(n, rng, 3)[:, :, None]


def shutter(n, rng):
    """A louvred shutter: a stile on each side, slats between."""
    x, y = _xy(n)
    out = shade(_fill(n, U["shutter"]), 0.92 + 0.1 * fbm(n, rng, 3, 4))
    fy = (y * 14) % 1.0
    out[fy < 0.25] *= 0.62
    out[fy > 0.8] *= 1.15
    stile = (x < 0.14) | (x > 0.86) | (y < 0.05) | (y > 0.95) | (np.abs(y - 0.5) < 0.04)
    out[stile] = rgb(U["shutter"])[0, 0] * 1.05
    return _wear(out, rng, amount=0.12)


def front_door(n, rng):
    """A six-panel door with a fan light, brass knob."""
    x, y = _xy(n)
    out = shade(_fill(n, U["front_door"]), 0.92 + 0.1 * fbm(n, rng, 3, 5, stretch=(4, 1)))
    fan = (y < 0.16) & (x > 0.1) & (x < 0.9)
    out[fan] = palette(y[fan] * 6, [(0.0, (160, 190, 210)), (1.0, (80, 100, 120))])
    out[fan & (np.abs((x - 0.5) * 3) % 0.5 < 0.04)] = rgb((236, 232, 220))[0, 0]
    out[(np.abs(y - 0.17) < 0.012) | ((x < 0.1) | (x > 0.9)) & (y < 0.17)] = rgb((236, 232, 220))[0, 0]
    for cx in (0.31, 0.69):
        for cy, hh in ((0.3, 0.09), (0.55, 0.12), (0.83, 0.09)):
            d = np.maximum(np.abs(x - cx) - 0.13, np.abs(y - cy) - hh)
            out[(d < 0.0) & (d > -0.02)] *= 0.72
            out[(d < -0.02) & (d > -0.03)] *= 1.12
    knob = (x - 0.84) ** 2 + (y - 0.6) ** 2 < 0.028 ** 2
    out[knob] = rgb((210, 170, 70))[0, 0]
    return out + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- gardens (both layouts)

def lawn(n, rng):
    """Mown grass in two-tone stripes."""
    x, y = _xy(n)
    stripe = (np.floor(x * 4) % 2) * 0.1
    out = shade(_fill(n, U["lawn"]), 0.9 + stripe + 0.16 * fbm(n, rng, 8, 4))
    blades = rng.random((n, n))
    out[blades > 0.93] *= 1.2
    out[blades < 0.05] *= 0.8
    return out


def mulch(n, rng):
    _, _, ids = worley(n, 16, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, U["mulch"]), 0.6 + 0.6 * tone)
    return out + speckle(n, rng, 16)[:, :, None]


def flowers(n, rng):
    """A bed of soil and leaves dotted with blooms."""
    f1, _, ids = worley(n, 12, rng)
    out = shade(_fill(n, (70, 54, 40)), 0.8 + 0.3 * fbm(n, rng, 6, 3))
    leaf = fbm(n, rng, 10, 3) > 0.42
    out[leaf] = shade(rgb((60, 110, 50)), 0.8 + 0.4 * _rand(ids[leaf].astype(float))[:, None])[0]
    cols = np.array([(230, 70, 90), (250, 210, 70), (250, 250, 240), (180, 90, 200), (250, 140, 60)], float)
    bloom = f1 < 0.22
    out[bloom] = cols[(ids[bloom] % len(cols))] * (0.85 + 0.3 * (0.22 - f1[bloom])[:, None] / 0.22)
    return out


def hedge(n, rng):
    f1, _, ids = worley(n, 18, rng)
    out = shade(_fill(n, U["hedge"]), 0.7 + 0.45 * _rand(ids.astype(float)) * (1.1 - f1))
    out[f1 > 0.7] *= 0.55
    return out + speckle(n, rng, 10)[:, :, None]


def pool_tile(n, rng):
    """Pool lining: small blue tiles with a dark border band at the top (the waterline)."""
    x, y = _xy(n)
    k = 8
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    tone = _hash2(np.floor(x * k), np.floor(y * k))
    out = shade(_fill(n, U["pool_tile"]), 0.92 + 0.12 * tone)
    band = y < 0.25
    out[band] = shade(rgb((30, 70, 120)), 0.9 + 0.15 * tone[band][:, None])[0]
    out[(fx < 0.06) | (fy < 0.06)] = rgb((220, 230, 232))[0, 0]
    return out


def hay(n, rng):
    """Straw: fine streaks along u."""
    out = shade(_fill(n, U["hay"]), 0.75 + 0.45 * fbm(n, rng, 6, 4, stretch=(1, 10)))
    straws = rng.random((n, n)) > 0.9
    out[straws] *= 1.15
    return out + speckle(n, rng, 14)[:, :, None]


# --------------------------------------------------------------------------- signs and fittings (urban)

def _text(img, s, colour, cx, cy, max_w, max_h, ss=4):
    """Draw text centred at (cx, cy) (tile units), as large as fits max_w x max_h,
    anti-aliased: the 5 x 7 font is drawn ss times over size and averaged down,
    so it scales to any height without dropping rows of the glyphs."""
    n = img.shape[0]
    big = _text_mask(s, max(1, int(max_w * n * ss)), max(1, int(max_h * n * ss))).astype(float)
    h, w = big.shape[0] // ss, big.shape[1] // ss
    cov = big[:h * ss, :w * ss].reshape(h, ss, w, ss).mean(axis=(1, 3))
    y0, x0 = int(round(cy * n - h / 2)), int(round(cx * n - w / 2))
    ys, xs = slice(max(y0, 0), min(y0 + h, n)), slice(max(x0, 0), min(x0 + w, n))
    c = cov[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0, None]
    img[ys, xs] = img[ys, xs] * (1 - c) + rgb(colour)[0, 0] * c
    return img


def _rows_of_words(n, rng, words, schemes, wood=False):
    """Four name boards stacked down the tile (signs.SIGN_ROWS), one word each."""
    x, y = _xy(n)
    out = _fill(n, (30, 30, 30))
    grain = 0.9 + 0.14 * fbm(n, rng, 3, 4, stretch=(1, 8)) if wood else None
    for i, (u0, v0, u1, v1) in enumerate(signs.SIGN_ROWS):
        bg, fg = schemes[i % len(schemes)]
        region = (y >= v0) & (y < v1)
        base = rgb(bg)[0, 0]
        out[region] = base * grain[region][:, None] if wood else base
        edge = region & ((y - v0 < 0.012) | (v1 - y < 0.012) | (x < 0.012) | (x > 0.988))
        out[edge] = rgb(fg)[0, 0] * 0.9
        _text(out, words[i], fg, 0.5, (v0 + v1) / 2, 0.9, (v1 - v0) * 0.66)
    return out + speckle(n, rng, 3)[:, :, None]


_TOWN_SCHEMES = [((236, 230, 214), (150, 30, 34)), ((30, 60, 110), (240, 230, 200)), ((40, 80, 50), (244, 236, 210)),
                 ((150, 30, 34), (250, 240, 220))]
_WESTERN_SCHEMES = [((60, 44, 32), (236, 220, 170)), ((226, 214, 186), (40, 30, 26)),
                    ((120, 34, 30), (240, 226, 190)), ((40, 50, 40), (230, 200, 110))]


def town_sign(n, rng):
    """Main-street name boards: the first four of signs.TOWN_SIGNS, one per quarter."""
    return _rows_of_words(n, rng, signs.TOWN_SIGNS[:4], _TOWN_SCHEMES)


def town_sign_2(n, rng):
    """The last four of signs.TOWN_SIGNS."""
    return _rows_of_words(n, rng, signs.TOWN_SIGNS[4:], _TOWN_SCHEMES[2:] + _TOWN_SCHEMES[:2])


def clock(n, rng):
    """A clock face: white dial, hour marks, hands at ten past ten, a dark rim."""
    x, y = _xy(n)
    out = _fill(n, (60, 60, 64))
    r = np.hypot(x - 0.5, y - 0.5)
    out[r < 0.46] = rgb((236, 232, 220))[0, 0]
    a = np.arctan2(y - 0.5, x - 0.5)
    tick = (r > 0.36) & (r < 0.43) & (np.abs(((a / (2 * math.pi)) * 12) % 1.0 - 0.5) > 0.45)
    out[tick] = rgb((30, 30, 34))[0, 0]
    for clockwise, length, wid in ((300, 0.22, 0.022), (60, 0.32, 0.014)):  # hour hand at 10, minutes at 2
        t = math.radians(clockwise)
        hand = _cov(sd_segment(x, y, 0.5, 0.5, 0.5 + length * math.sin(t), 0.5 - length * math.cos(t)) - wid, n)
        out[:] = out * (1 - hand[..., None]) + rgb((24, 24, 28))[0, 0] * hand[..., None]
    return out


def church_window(n, rng):
    """A pointed (lancet) window of coloured glass in a stone surround."""
    x, y = _xy(n)
    out = shade(_fill(n, (200, 196, 186)), 0.9 + 0.12 * fbm(n, rng, 4, 4))
    # lancet: two circle arcs meeting at a point, over a rectangle
    w, top = 0.28, 0.06
    rr = 2 * w                                           # an equilateral arch: radius = span
    spring = top + math.sqrt(3) * w                      # its point is sqrt(3) * w above the springing
    inside = ((y > spring) & (np.abs(x - 0.5) < w)) | (
        (y <= spring) & (y > top) & (np.hypot(x - (0.5 - w + rr), y - spring) < rr)
        & (np.hypot(x - (0.5 + w - rr), y - spring) < rr))
    inside &= y < 0.95
    _, _, ids = worley(n, 7, rng)
    glass = np.array([(170, 40, 50), (40, 70, 160), (220, 170, 50), (60, 130, 70), (120, 60, 150)], float)
    out[inside] = glass[ids[inside] % len(glass)] * (0.8 + 0.3 * fbm(n, rng, 4, 3)[inside])[:, None]
    f1, _, _ = worley(n, 7, rng)
    out[inside & (f1 > 0.82)] = rgb((40, 40, 44))[0, 0]
    out[inside & (np.abs(x - 0.5) < 0.012)] = rgb((40, 40, 44))[0, 0]
    return out


def fuel_pump(n, rng):
    """A pump's face: red body, a lit price window, a white band and the hose holster."""
    x, y = _xy(n)
    out = shade(_fill(n, U["fuel_pump"]), 0.92 + 0.1 * fbm(n, rng, 3, 4))
    out[(y > 0.07) & (y < 0.31) & (np.abs(x - 0.5) < 0.4)] = rgb((30, 34, 36))[0, 0]
    _text(out, "1.99", (120, 240, 140), 0.5, 0.19, 0.7, 0.16)
    out[(y > 0.37) & (y < 0.53)] = rgb((240, 240, 236))[0, 0]
    _text(out, "FUEL", (180, 30, 30), 0.5, 0.45, 0.8, 0.13)
    holster = (np.abs(x - 0.5) < 0.12) & (y > 0.58) & (y < 0.78)
    out[holster] = rgb((40, 40, 44))[0, 0]
    out[(x < 0.04) | (x > 0.96)] *= 0.7
    return _wear(out, rng, amount=0.15)


# --------------------------------------------------------------------------- timber and earth (rustic)

def _boards(n, rng, colour, boards=6, paint=None, peel=0.0):
    """Horizontal clapboards, grain along u; `paint` over the wood, peeling."""
    x, y = _xy(n)
    fy = (y * boards) % 1.0
    row = np.floor(y * boards)
    grain = 0.78 + 0.3 * fbm(n, rng, 3, 5, stretch=(1, 10)) + 0.1 * _rand(row)
    wood = shade(_fill(n, colour), grain)
    out = wood
    if paint is not None:
        painted = shade(_fill(n, paint), 0.9 + 0.12 * fbm(n, rng, 2, 4))
        bare = (fbm(n, rng, 6, 4) - (1.0 - peel)) > 0
        out = np.where(bare[..., None], wood, painted)
    out[fy < 0.06] *= 0.55
    out[fy > 0.94] *= 1.12
    knots = rng.random((n, n)) > 0.9985
    out[knots] *= 0.6
    return _grime(n, rng, out, 0.3) + speckle(n, rng, 6)[:, :, None]


def weathered(n, rng):
    return _boards(n, rng, R["weathered"])


def boards_red(n, rng):
    return _boards(n, rng, (120, 100, 84), paint=R["boards_red"], peel=0.3)


def boards_white(n, rng):
    return _boards(n, rng, (130, 116, 100), paint=R["boards_white"], peel=0.28)


def boards_blue(n, rng):
    return _boards(n, rng, (130, 116, 100), paint=R["boards_blue"], peel=0.3)


def boards_green(n, rng):
    return _boards(n, rng, (130, 116, 100), paint=R["boards_green"], peel=0.3)


def adobe(n, rng):
    """Mud plaster, rubbed through to the bricks here and there."""
    out = shade(_fill(n, R["adobe"]), 0.86 + 0.2 * fbm(n, rng, 5, 5))
    bricks, joint = _courses(n, rng, 6, 3, rgb((150, 112, 80))[0, 0],
                             lambda n: shade(_fill(n, (186, 138, 96)), 0.9 + 0.15 * fbm(n, rng, 6, 3)))
    worn = fbm(n, rng, 3, 5) > 0.68
    out[worn] = bricks[worn]
    return _grime(n, rng, out, 0.3) + speckle(n, rng, 8)[:, :, None]


def daub(n, rng):
    out = shade(_fill(n, R["daub"]), 0.88 + 0.16 * fbm(n, rng, 4, 5))
    stains = np.clip(fbm(n, rng, 3, 4) - 0.6, 0, 1) * 1.2
    out = mix(out, rgb((170, 150, 110)), stains)
    return _grime(n, rng, out, 0.35) + speckle(n, rng, 6)[:, :, None]


def thatch(n, rng):
    """Straw laid in courses that run along u, strands down the slope."""
    x, y = _xy(n)
    rows = 5
    fy = (y * rows) % 1.0
    strands = fbm(n, rng, 24, 3, stretch=(12, 1))
    out = shade(_fill(n, R["thatch"]), 0.65 + 0.5 * strands)
    out *= (0.75 + 0.3 * fy)[..., None]
    out = mix(out, rgb((110, 100, 70)), np.clip(fbm(n, rng, 3, 4) - 0.55, 0, 1) * 1.5)
    return out + speckle(n, rng, 12)[:, :, None]


def wood_shingle(n, rng):
    x, y = _xy(n)
    rows = 6
    row = np.floor(y * rows)
    sx = x * 5 + 0.37 * (row % 3)
    tone = _hash2(np.floor(sx), row)
    grain = fbm(n, rng, 4, 4, stretch=(8, 1))
    out = shade(_fill(n, R["wood_shingle"]), 0.7 + 0.35 * tone + 0.15 * grain)
    out[((y * rows) % 1.0) > 0.84] *= 0.5
    out[(sx % 1.0) < 0.04] *= 0.6
    return out + speckle(n, rng, 10)[:, :, None]


def fieldstone(n, rng):
    """Rounded stones of mixed tone in mortar."""
    f1, f2, ids = worley(n, 6, rng)
    edge = f2 - f1
    tone = _rand(ids.astype(float))
    stone_c = palette(tone, [(0.0, (110, 104, 96)), (0.5, (150, 144, 132)), (1.0, (176, 160, 138))])
    out = shade(stone_c, 0.85 + 0.25 * fbm(n, rng, 8, 3) + 0.25 * np.clip(edge * 2, 0, 0.6))
    out[edge < 0.08] = rgb((96, 90, 80))[0, 0] * 0.8
    return _grime(n, rng, out, 0.25) + speckle(n, rng, 10)[:, :, None]


def logs(n, rng):
    """Horizontal logs, round in section, with pale chinking between them."""
    x, y = _xy(n)
    k = 4
    fy = (y * k) % 1.0
    roundness = np.sin(fy * math.pi) ** 0.6
    grain = fbm(n, rng, 3, 5, stretch=(1, 12))
    out = shade(_fill(n, R["logs"]), (0.55 + 0.5 * roundness) * (0.85 + 0.25 * grain))
    chink = (fy < 0.07) | (fy > 0.93)
    out[chink] = rgb((196, 184, 160))[0, 0] * (0.9 + 0.1 * rng.random((n, n))[chink])[:, None]
    return _grime(n, rng, out, 0.2) + speckle(n, rng, 8)[:, :, None]


def log_end(n, rng):
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5) * (1 + 0.05 * fbm(n, rng, 3, 3))
    rings = 0.85 + 0.15 * np.sin(r * 90)
    out = shade(_fill(n, R["log_end"]), rings * (0.9 + 0.15 * fbm(n, rng, 4, 3)))
    out[r > 0.46] = rgb((90, 64, 42))[0, 0]
    crack = (np.abs(np.arctan2(y - 0.5, x - 0.5) - 0.7) < 0.03) & (r < 0.4)
    out[crack] *= 0.5
    return out + speckle(n, rng, 6)[:, :, None]


# --------------------------------------------------------------------------- fittings (rustic)

def _dark_glass(n, rng):
    x, y = _xy(n)
    return palette(np.clip(y * 0.7 + 0.35 * fbm(n, rng, 2, 3), 0, 1),
                   [(0.0, (120, 140, 150)), (0.5, (60, 76, 86)), (1.0, (30, 36, 42))])


def window_old(n, rng):
    """Six small panes in a wooden sash and frame."""
    x, y = _xy(n)
    out = _dark_glass(n, rng)
    wood = shade(_fill(n, (118, 92, 64)), 0.85 + 0.2 * fbm(n, rng, 3, 4, stretch=(1, 6)))
    bars = (x < 0.1) | (x > 0.9) | (y < 0.08) | (y > 0.92) | (np.abs(x - 0.5) < 0.025) \
        | (np.abs(y - 0.36) < 0.02) | (np.abs(y - 0.64) < 0.02)
    out[bars] = wood[bars]
    return out + speckle(n, rng, 4)[:, :, None]


def window_leaded(n, rng):
    """Diamond-leaded glass in a dark oak frame."""
    x, y = _xy(n)
    out = _dark_glass(n, rng)
    out = mix(out, rgb((150, 160, 130)), 0.25 * fbm(n, rng, 6, 3))
    k = 5
    d1, d2 = ((x + y) * k) % 1.0, ((x - y) * k) % 1.0
    lead = (d1 < 0.06) | (d2 < 0.06)
    out[lead] = rgb((50, 50, 52))[0, 0]
    frame = (x < 0.09) | (x > 0.91) | (y < 0.07) | (y > 0.93) | (np.abs(x - 0.5) < 0.03)
    out[frame] = shade(_fill(n, (70, 48, 32)), 0.9 + 0.15 * fbm(n, rng, 3, 4))[frame]
    return out


def door_plank(n, rng):
    """Vertical planks, two iron strap hinges and a ring pull."""
    x, y = _xy(n)
    k = 5
    fx = (x * k) % 1.0
    grain = fbm(n, rng, 3, 5, stretch=(10, 1))
    out = shade(_fill(n, R["door_plank"]), 0.8 + 0.25 * grain + 0.1 * _rand(np.floor(x * k)))
    out[fx < 0.05] *= 0.55
    iron = rgb((44, 42, 42))[0, 0]
    for cy in (0.2, 0.78):
        strap = (np.abs(y - cy) < 0.03) & (x < 0.8)
        out[strap] = iron
        out[strap & ((np.abs(x - 0.1) < 0.02) | (np.abs(x - 0.4) < 0.02) | (np.abs(x - 0.7) < 0.02))] *= 1.8
    ring = np.abs(np.hypot(x - 0.8, y - 0.55) - 0.05) < 0.012
    out[ring] = iron * 1.4
    return _grime(n, rng, out, 0.3)


def barrel(n, rng):
    """Staves round u (the barrel's circumference), two dark iron hoops near each end."""
    x, y = _xy(n)
    k = 12
    fx = (x * k) % 1.0
    grain = fbm(n, rng, 4, 4, stretch=(8, 1))
    out = shade(_fill(n, R["barrel"]), 0.8 + 0.2 * grain + 0.14 * _rand(np.floor(x * k)))
    out[fx < 0.05] *= 0.55
    for cy in (0.1, 0.24, 0.76, 0.9):
        out[np.abs(y - cy) < 0.035] = rgb((52, 50, 50))[0, 0] * (0.9 + 0.2 * fbm(n, rng, 6, 2))[
            np.abs(y - cy) < 0.035][:, None]
    return out + speckle(n, rng, 6)[:, :, None]


def sacks(n, rng):
    """Burlap weave."""
    x, y = _xy(n)
    k = 40
    weave = 0.85 + 0.15 * (np.sin(x * k * math.pi) * np.sin(y * k * math.pi))
    out = shade(_fill(n, R["sacks"]), weave * (0.85 + 0.2 * fbm(n, rng, 4, 4)))
    seam = np.abs(y - 0.5) < 0.01
    out[seam] *= 0.7
    return out + speckle(n, rng, 10)[:, :, None]


def rope(n, rng):
    """Twisted strands along u."""
    x, y = _xy(n)
    twist = ((x * 6 + y * 3) % 1.0)
    out = shade(_fill(n, R["rope"]), 0.65 + 0.45 * np.sin(twist * math.pi) * (0.9 + 0.15 * fbm(n, rng, 8, 3)))
    return out + speckle(n, rng, 12)[:, :, None]


def sign_western(n, rng):
    """Painted name boards: the first four of signs.WESTERN_SIGNS, one per quarter."""
    return _rows_of_words(n, rng, signs.WESTERN_SIGNS[:4], _WESTERN_SCHEMES, wood=True)


def sign_western_2(n, rng):
    """The last four of signs.WESTERN_SIGNS."""
    return _rows_of_words(n, rng, signs.WESTERN_SIGNS[4:], _WESTERN_SCHEMES[2:] + _WESTERN_SCHEMES[:2], wood=True)


def _icon(name, x, y):
    """Signed distance of a trade picture in a unit cell (x, y in 0..1, y down)."""
    if name == "tankard":
        body = sd_box(x, y, 0.45, 0.55, 0.18, 0.25, 0.03)
        handle = np.abs(sd_circle(x, y, 0.66, 0.53, 0.12)) - 0.035
        foam = sd_circle(x, y, 0.45, 0.3, 0.13)
        return np.minimum(np.minimum(body, np.maximum(handle, 0.6 - x)), foam)
    if name == "anvil":
        return np.minimum(_sd_poly(x, y, [(0.15, 0.35), (0.85, 0.35), (0.7, 0.5), (0.58, 0.5), (0.58, 0.62),
                                           (0.72, 0.78), (0.28, 0.78), (0.42, 0.62), (0.42, 0.5), (0.28, 0.5)]),
                          sd_box(x, y, 0.5, 0.82, 0.25, 0.04))
    if name == "loaf":
        return np.maximum(sd_circle(x, y, 0.5, 0.62, 0.32), y - 0.75)
    if name == "key":
        return np.minimum(np.minimum(np.abs(sd_circle(x, y, 0.28, 0.5, 0.13)) - 0.04,
                                     sd_box(x, y, 0.6, 0.5, 0.22, 0.035)),
                          np.minimum(sd_box(x, y, 0.72, 0.58, 0.035, 0.06), sd_box(x, y, 0.8, 0.58, 0.03, 0.05)))
    if name == "boot":
        return _sd_poly(x, y, [(0.3, 0.18), (0.55, 0.18), (0.55, 0.6), (0.82, 0.66), (0.84, 0.8), (0.3, 0.8)])
    if name == "fish":
        body = sd_circle((x - 0.45) / 1.0, (y - 0.5) * 1.9, 0.0, 0.0, 0.28)
        tail = _sd_poly(x, y, [(0.68, 0.5), (0.88, 0.32), (0.88, 0.68)])
        return np.minimum(body, tail)
    if name == "horseshoe":
        ring = np.abs(sd_circle(x, y, 0.5, 0.46, 0.24)) - 0.07
        return np.maximum(ring, y - 0.72)                # open at the bottom
    if name == "sword":
        return np.minimum(np.minimum(sd_segment(x, y, 0.5, 0.12, 0.5, 0.7) - 0.04, sd_box(x, y, 0.5, 0.7, 0.16, 0.03)),
                          sd_box(x, y, 0.5, 0.8, 0.035, 0.08))
    raise ValueError(name)


def sign_medieval(n, rng):
    """Hanging trade signs: a 4 x 2 grid of pictures (signs.MEDIEVAL_SIGNS) on painted boards."""
    x, y = _xy(n)
    grain = 0.85 + 0.25 * fbm(n, rng, 3, 4, stretch=(1, 8))
    out = np.empty((n, n, 3))
    bgs = [(70, 46, 30), (40, 60, 90), (110, 34, 30), (46, 70, 44)]
    for i, name in enumerate(signs.MEDIEVAL_SIGNS):
        u0, v0, u1, v1 = signs.medieval_cell(name)
        region = (x >= u0) & (x < u1) & (y >= v0) & (y < v1)
        out[region] = rgb(bgs[i % 4])[0, 0] * grain[region][:, None]
        lx, ly = (x - u0) / (u1 - u0), (y - v0) / (v1 - v0)
        d = _icon(name, lx, ly)
        cov = _cov(d * (u1 - u0), n) * region
        out[:] = out * (1 - cov[..., None]) + rgb((226, 196, 110))[0, 0] * cov[..., None]
        border = region & ((lx < 0.04) | (lx > 0.96) | (ly < 0.03) | (ly > 0.97))
        out[border] = rgb((200, 170, 100))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def wanted(n, rng):
    """A notice board's poster: header, a blank portrait frame, a reward line."""
    x, y = _xy(n)
    out = shade(_fill(n, R["wanted"]), 0.88 + 0.16 * fbm(n, rng, 4, 4))
    out = mix(out, rgb((170, 140, 90)), np.clip(np.hypot(x - 0.5, y - 0.5) - 0.4, 0, 1) * 2)
    _text(out, "WANTED", (40, 30, 26), 0.5, 0.12, 0.9, 0.17)
    frame = (np.abs(x - 0.5) < 0.22) & (y > 0.25) & (y < 0.6)
    out[frame] = rgb((120, 100, 76))[0, 0]
    head = _cov(np.minimum(sd_circle(x, y, 0.5, 0.38, 0.07), np.maximum(sd_circle(x, y, 0.5, 0.62, 0.15), y - 0.6)),
                n) * frame
    out[:] = out * (1 - head[..., None]) + rgb((60, 48, 38))[0, 0] * head[..., None]
    _text(out, "REWARD", (120, 30, 26), 0.5, 0.71, 0.9, 0.15)
    _text(out, "$500", (40, 30, 26), 0.5, 0.88, 0.8, 0.15)
    return out + speckle(n, rng, 6)[:, :, None]


def _stripes(n, rng, colour, k=6):
    x, y = _xy(n)
    on = (np.floor(x * k) % 2) == 0
    out = np.where(on[..., None], rgb(colour), rgb((236, 230, 214)))
    out = shade(out, 0.88 + 0.16 * fbm(n, rng, 3, 4))
    return out + speckle(n, rng, 4)[:, :, None]


def stripes_red(n, rng):
    return _stripes(n, rng, (180, 40, 40))


def stripes_blue(n, rng):
    return _stripes(n, rng, (50, 80, 160))


def cloth_green(n, rng):
    x, y = _xy(n)
    weave = 0.9 + 0.1 * (np.sin(x * 60 * math.pi) * np.sin(y * 60 * math.pi))
    out = shade(_fill(n, R["cloth_green"]), weave * (0.82 + 0.25 * fbm(n, rng, 3, 4)))
    return out + speckle(n, rng, 4)[:, :, None]


PAINTERS = {
    "siding_blue": siding_blue, "siding_cream": siding_cream, "siding_sage": siding_sage, "barn_red": barn_red,
    "shingle_dark": shingle_dark, "brick_buff": brick_buff, "garage_door": garage_door,
    "house_window": house_window, "shutter": shutter, "front_door": front_door, "lawn": lawn, "mulch": mulch,
    "flowers": flowers, "hedge": hedge, "pool_tile": pool_tile, "hay": hay, "town_sign": town_sign, "town_sign_2": town_sign_2, "clock": clock,
    "church_window": church_window, "fuel_pump": fuel_pump,
    "weathered": weathered, "boards_red": boards_red, "boards_white": boards_white, "boards_blue": boards_blue,
    "boards_green": boards_green, "adobe": adobe, "daub": daub, "thatch": thatch, "wood_shingle": wood_shingle,
    "fieldstone": fieldstone, "logs": logs, "log_end": log_end, "window_old": window_old,
    "window_leaded": window_leaded, "door_plank": door_plank, "barrel": barrel, "sacks": sacks, "rope": rope,
    "sign_western": sign_western, "sign_western_2": sign_western_2, "sign_medieval": sign_medieval, "wanted": wanted, "stripes_red": stripes_red,
    "stripes_blue": stripes_blue, "cloth_green": cloth_green,
}
