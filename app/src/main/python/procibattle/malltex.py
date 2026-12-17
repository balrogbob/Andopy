"""Atlas tiles of shopping malls (the "mall" layout) that no other layout
has: the concourse's polished floor and the food court's checks, boards of
invented brand names (four to a tile, one per band: see BRAND_BANDS), a
mall directory, a skylight seen from below, shelves of goods, crates of
produce, a rail of clothes, cinema carpet and a lit screen; and for a dead
mall a grimy floor, water-stained ceiling tiles with gaps, broken glass
(cut-out), a dead light panel and a stained wall. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 (or x 4, cut-out) float image (u right, v down). Brand names are
made up from syllables; no real names or logos.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, value_noise_aniso
from .urbantex import _fill, _text, _xy

M = atlas.MALL_COLOURS
BRAND_BANDS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]
SYLLABLES = ["ZO", "KA", "LU", "MI", "RO", "VEX", "NOR", "TA", "QUI", "BEL", "OX", "DY", "FIZ", "GRO", "SOL",
             "MAR", "PIX", "ELO", "VA", "TRI", "NU", "KEN", "ORA", "SIM"]
_BRAND_COLOURS = [((200, 30, 50), (255, 250, 240)), ((20, 40, 90), (250, 210, 60)), ((250, 248, 240), (30, 30, 36)),
                  ((30, 120, 90), (240, 250, 240)), ((240, 120, 30), (255, 255, 255)), ((70, 30, 110), (250, 200, 240)),
                  ((20, 20, 24), (120, 230, 255)), ((230, 200, 40), (40, 30, 20)), ((40, 140, 210), (255, 255, 255))]


def _base(n, name):
    return _fill(n, M[name])


def _rect(x, y, x0, y0, x1, y1):
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def _rgba(out, mask):
    return np.concatenate([out, np.where(mask, 255.0, 0.0)[..., None]], -1)


def brand_name(rng):
    """An invented brand name of two or three syllables."""
    k = int(rng.integers(2, 4))
    return "".join(SYLLABLES[int(rng.integers(len(SYLLABLES)))] for _ in range(k))[:7]


def mall_floor(n, rng):
    """Big polished stone-look tiles, two by two a tile, with a dark inlaid
    band and a soft sheen."""
    x, y = _xy(n)
    out = shade(_base(n, "mall_floor"), 0.92 + 0.1 * fbm(n, rng, 6, 4))
    vein = fbm(n, rng, 3, 4, stretch=(1, 3))
    out = mix(out, rgb((190, 180, 160))[0, 0], np.clip((vein - 0.55) * 2, 0, 0.5)[..., None])
    fx, fy = (x * 2) % 1, (y * 2) % 1
    out[(fx < 0.012) | (fy < 0.012)] *= 0.82
    band = (np.abs(fx - 0.5) < 0.03) | (np.abs(fy - 0.5) < 0.03)
    out[band & ((x * 2) % 2 < 1) & ((y * 2) % 2 < 1)] = (96, 84, 74)
    sheen = np.exp(-((x - 0.3) ** 2 + (y - 0.25) ** 2) * 6)
    return np.clip(out + 22 * sheen[..., None] + speckle(n, rng, 3)[:, :, None], 0, 255)


def food_court_tile(n, rng):
    """Checks of cream and terracotta, four by four, scuffed."""
    x, y = _xy(n)
    k = 4
    odd = (np.floor(x * k) + np.floor(y * k)) % 2 == 1
    out = _base(n, "food_court_tile")
    out[odd] = (196, 98, 64)
    out = shade(out, 0.92 + 0.1 * fbm(n, rng, 8, 3))
    out[((x * k) % 1 < 0.025) | ((y * k) % 1 < 0.025)] = (150, 140, 130)
    return out + speckle(n, rng, 5)[:, :, None]


def _brands(n, rng):
    x, y = _xy(n)
    out = _fill(n, (30, 30, 30))
    picks = rng.choice(len(_BRAND_COLOURS), 4, replace=False)
    for i, (u0, v0, u1, v1) in enumerate(BRAND_BANDS):
        bg, fg = _BRAND_COLOURS[int(picks[i])]
        region = (y >= v0) & (y < v1)
        out[region] = rgb(bg)[0, 0] * (0.92 + 0.08 * (1 - (y[region] - v0) / (v1 - v0)))[..., None]
        out[region & ((y - v0 < 0.012) | (v1 - y < 0.012))] = rgb(fg)[0, 0]
        cy = (v0 + v1) / 2
        shape = int(rng.integers(3))
        lx = 0.1
        if shape == 0:
            logo = np.hypot(x - lx, (y - cy) * 1.0) < 0.07
            logo &= ~(np.hypot(x - lx - 0.03, y - cy) < 0.045)
        elif shape == 1:
            logo = (np.abs(x - lx) + np.abs(y - cy)) < 0.08
        else:
            logo = (y - cy < 0.06) & (y - cy > -0.07) & (np.abs(x - lx) < (y - cy + 0.07) * 0.6)
        out[logo & region] = rgb(fg)[0, 0]
        _text(out, brand_name(rng), fg, 0.57, cy, 0.76, (v1 - v0) * 0.55)
    return out


def brand_sign(n, rng):
    """Four lit shop fascias of invented brands, one per band (BRAND_BANDS)."""
    return _brands(n, rng)


def brand_sign_2(n, rng):
    """Four more brands."""
    return _brands(n, rng)


def directory(n, rng):
    """A lit mall directory: a plan of coloured units round a concourse, a
    'you are here' dot, a key of colours down the side."""
    x, y = _xy(n)
    out = _fill(n, (230, 232, 236))
    out[(x < 0.03) | (x > 0.97) | (y < 0.03) | (y > 0.97)] = (40, 44, 52)
    cols = [(220, 90, 80), (90, 150, 220), (120, 190, 110), (230, 190, 70), (170, 120, 200)]
    plan = _rect(x, y, 0.08, 0.1, 0.68, 0.9)
    out[plan] = (200, 202, 206)
    for row, (v0, v1) in enumerate(((0.12, 0.42), (0.58, 0.88))):
        u = 0.1
        while u < 0.66:
            w = 0.06 + 0.08 * rng.random()
            out[_rect(x, y, u, v0, min(u + w, 0.66), v1)] = cols[int(rng.integers(len(cols)))]
            out[_rect(x, y, min(u + w, 0.66) - 0.006, v0, min(u + w, 0.66), v1)] = (90, 92, 96)
            u += w
    out[np.hypot(x - 0.38, y - 0.5) < 0.025] = (230, 30, 30)
    for k, c in enumerate(cols):
        out[_rect(x, y, 0.74, 0.14 + 0.15 * k, 0.79, 0.2 + 0.15 * k)] = c
        out[_rect(x, y, 0.82, 0.16 + 0.15 * k, 0.94, 0.18 + 0.15 * k)] = (90, 92, 100)
    return out


def skylight(n, rng):
    """A glazed roof seen from below: a grid of panes with sky and cloud
    through them, white steel between."""
    x, y = _xy(n)
    cloud = fbm(n, rng, 3, 5)
    sky = palette(np.clip(cloud * 1.2 - 0.1, 0, 1), [(0.0, (150, 196, 240)), (0.55, (190, 220, 248)),
                                                       (1.0, (250, 252, 255))])
    k = 2
    fx, fy = (x * k) % 1, (y * k) % 1
    frame = (fx < 0.05) | (fx > 0.95) | (fy < 0.05) | (fy > 0.95)
    sky[frame] = (236, 238, 240)
    sky[(np.abs(fx - 0.5) < 0.012) & ~frame] = (210, 214, 218)
    return sky


def goods_shelf(n, rng):
    """The front of a shelf unit: four shelves of boxes and packs in bright
    colours, price strips along each shelf edge."""
    x, y = _xy(n)
    out = _fill(n, (60, 62, 66))
    shelves = 4
    fy = (y * shelves) % 1
    row = np.floor(y * shelves).astype(int)
    out[fy > 0.9] = (230, 230, 226)
    out[(fy > 0.86) & (fy <= 0.9)] = (200, 60, 50)
    pal = [(220, 60, 50), (240, 190, 40), (60, 120, 210), (80, 170, 90), (240, 240, 236), (240, 130, 40),
           (150, 80, 160), (40, 40, 48)]
    for r in range(shelves):
        u = 0.0
        while u < 1.0:
            w = 0.04 + 0.07 * rng.random()
            h = 0.45 + 0.4 * rng.random()
            c = pal[int(rng.integers(len(pal)))]
            box = _rect(x, fy, u + 0.004, 0.86 - h * 0.86, min(u + w, 1.0) - 0.004, 0.86) & (row == r)
            out[box] = c
            label = box & (np.abs(fy - (0.86 - h * 0.43)) < 0.06)
            out[label] = mix(out[label], rgb((255, 255, 255))[0, 0], 0.5)
            u += w
    return shade(out, 0.9 + 0.12 * fbm(n, rng, 4, 2)) + speckle(n, rng, 4)[:, :, None]


def produce(n, rng):
    """Crates of fruit and vegetables seen from above: apples, oranges,
    greens, lemons, aubergines, each crate its own."""
    x, y = _xy(n)
    out = _fill(n, (120, 90, 60))
    k = 2
    fx, fy = (x * k) % 1, (y * k) % 1
    cell = (np.floor(x * k) + np.floor(y * k) * k).astype(int)
    kinds = [((200, 30, 30), 14), ((240, 140, 20), 13), ((80, 160, 50), 10), ((240, 220, 60), 15),
             ((90, 40, 100), 11), ((150, 200, 70), 12)]
    pick = rng.choice(len(kinds), k * k, replace=False)
    for c in range(k * k):
        colour, m = kinds[int(pick[c])]
        gx, gy = (x * k * m / 2) % 1, (y * k * m / 2) % 1
        fruit = np.hypot(gx - 0.5, gy - 0.5) < 0.42
        sel = (cell == c) & fruit
        tone = 0.75 + 0.35 * (1 - np.hypot(gx - 0.38, gy - 0.38))
        out[sel] = (rgb(colour)[0, 0] * tone[..., None])[sel]
    out[(fx < 0.04) | (fx > 0.96) | (fy < 0.04) | (fy > 0.96)] = (150, 112, 70)
    return np.clip(out + speckle(n, rng, 6)[:, :, None], 0, 255)


def clothes(n, rng):
    """A rail of garments seen from the side: hangers and coloured cloth of
    different lengths."""
    x, y = _xy(n)
    out = _fill(n, (235, 233, 228))
    out[np.abs(y - 0.06) < 0.012] = (170, 172, 176)
    pal = [(40, 50, 90), (180, 40, 50), (230, 230, 226), (40, 40, 44), (120, 150, 110), (210, 170, 120),
           (90, 120, 170), (200, 120, 150)]
    u = 0.0
    while u < 1.0:
        w = 0.05 + 0.05 * rng.random()
        length = 0.5 + 0.45 * rng.random()
        c = rgb(pal[int(rng.integers(len(pal)))])[0, 0]
        body = _rect(x, y, u + 0.003, 0.1, u + w - 0.003, 0.1 + length)
        out[body] = c * (0.85 + 0.15 * np.sin((x[body] - u) / w * np.pi))[..., None]
        out[_rect(x, y, u + w / 2 - 0.003, 0.05, u + w / 2 + 0.003, 0.1)] = (150, 152, 156)
        u += w
    return out + speckle(n, rng, 4)[:, :, None]


def cinema_carpet(n, rng):
    """A dark cinema carpet with scattered bright shapes (stars, rings, squiggles)."""
    x, y = _xy(n)
    out = shade(_base(n, "cinema_carpet"), 0.85 + 0.2 * fbm(n, rng, 16, 2))
    cols = [(240, 60, 120), (60, 200, 230), (250, 210, 60), (140, 90, 230)]
    for _ in range(14):
        cx, cy = rng.random(), rng.random()
        r = 0.03 + 0.04 * rng.random()
        c = cols[int(rng.integers(len(cols)))]
        d = np.hypot((x - cx + 0.5) % 1 - 0.5, (y - cy + 0.5) % 1 - 0.5)
        if rng.random() < 0.5:
            out[np.abs(d - r) < 0.008] = c
        else:
            ang = np.arctan2((y - cy + 0.5) % 1 - 0.5, (x - cx + 0.5) % 1 - 0.5)
            out[d < r * (0.55 + 0.45 * np.cos(ang * 5))] = c
    return out + speckle(n, rng, 6)[:, :, None]


def cinema_screen(n, rng):
    """A lit screen showing a soft, blurred picture (a sky over hills)."""
    x, y = _xy(n)
    out = palette(np.clip(y + 0.15 * fbm(n, rng, 2, 3), 0, 1),
                  [(0.0, (150, 180, 230)), (0.5, (240, 210, 170)), (0.62, (90, 120, 90)), (1.0, (40, 60, 50))])
    out = mix(out, rgb((250, 250, 250))[0, 0], 0.25)
    out[(x < 0.02) | (x > 0.98) | (y < 0.03) | (y > 0.97)] = (20, 20, 22)
    return out


def dirty_floor(n, rng):
    """The concourse floor years after: grime in the joints and patches,
    stains, cracks and a scatter of grit."""
    out = mall_floor(n, rng)
    grime = fbm(n, rng, 4, 4)
    out = mix(out, rgb((90, 80, 66))[0, 0], np.clip((grime - 0.35) * 1.4, 0, 0.75)[..., None])
    x, y = _xy(n)
    stain = fbm(n, rng, 2, 3)
    out[stain > 0.68] *= 0.7
    for _ in range(3):   # cracks
        x0, y0 = rng.random(), rng.random()
        ang = rng.random() * np.pi
        t = (x - x0) * np.cos(ang) + (y - y0) * np.sin(ang)
        d = np.abs(-(x - x0) * np.sin(ang) + (y - y0) * np.cos(ang) + 0.02 * np.sin(t * 40))
        out[(d < 0.004) & (np.abs(t) < 0.25)] = (50, 46, 40)
    return np.clip(out + speckle(n, rng, 18)[:, :, None], 0, 255)


def stained_ceiling(n, rng):
    """Ceiling tiles, four by four, brown rings of water stains, one or two
    gone (a black gap with a glimpse of ducts)."""
    x, y = _xy(n)
    k = 4
    out = shade(_base(n, "stained_ceiling"), 0.9 + 0.1 * fbm(n, rng, 12, 3))
    stain = fbm(n, rng, 3, 4)
    out = mix(out, rgb((150, 120, 80))[0, 0], np.clip((stain - 0.5) * 2.5, 0, 0.8)[..., None])
    ring = np.abs(stain - 0.62) < 0.012
    out[ring] = (120, 90, 60)
    cell = (np.floor(x * k) + np.floor(y * k) * k).astype(int)
    for c in rng.choice(k * k, int(rng.integers(1, 3)), replace=False):
        gap = cell == c
        out[gap] = (14, 14, 16)
        out[gap & (((y * k * 3) % 1) < 0.2)] = (60, 62, 66)
    out[((x * k) % 1 < 0.03) | ((y * k) % 1 < 0.03)] = (150, 150, 146)
    return out


def broken_glass(n, rng):
    """A shattered pane (cut-out): jagged holes where it has fallen out,
    cracks radiating from a hit, the rest dusty glass."""
    x, y = _xy(n)
    out = shade(_base(n, "broken_glass"), 0.85 + 0.25 * fbm(n, rng, 4, 3))
    cx, cy = 0.3 + 0.4 * rng.random(), 0.3 + 0.4 * rng.random()
    ang = np.arctan2(y - cy, x - cx)
    r = np.hypot(x - cx, y - cy)
    jag = 0.22 + 0.12 * value_noise_aniso(n, 24, 1, rng) + 0.05 * np.sin(ang * 9)
    hole = r < jag * (0.7 + 0.6 * np.abs(np.sin(ang * 2 + rng.random() * 3)))
    spokes = (np.abs(np.sin(ang * 7 + 0.3)) < 0.03) & (r < 0.7)
    rings = (np.abs((r * 9) % 1 - 0.5) > 0.47) & (r < 0.5)
    out[spokes | rings] = (240, 244, 246)
    return _rgba(out, ~hole)


def dead_panel(n, rng):
    """A light panel that has gone out: a grey diffuser, dead tubes behind,
    dust and a dead fly or two."""
    x, y = _xy(n)
    out = shade(_base(n, "dead_panel"), 0.9 + 0.1 * fbm(n, rng, 4, 3))
    for cx in (0.3, 0.7):
        out[np.abs(x - cx) < 0.04] *= 0.85
    out[(x < 0.04) | (x > 0.96) | (y < 0.04) | (y > 0.96)] = (150, 152, 154)
    out[rng.random((n, n)) > 0.997] = (30, 30, 30)
    return out


def grime_wall(n, rng):
    """A painted wall left to the damp: streaks down from the top, mould
    blooms at the bottom, flaking paint."""
    x, y = _xy(n)
    out = shade(_base(n, "grime_wall"), 0.9 + 0.1 * fbm(n, rng, 6, 3))
    streak = value_noise_aniso(n, 18, 1, rng)
    run = np.clip(streak * 1.2 - y * 0.9, 0, 1)
    out = mix(out, rgb((120, 104, 80))[0, 0], (run * 0.7)[..., None])
    mould = np.clip((fbm(n, rng, 5, 4) - 0.45) * 3 * np.clip(y * 2 - 1, 0, 1), 0, 0.8)
    out = mix(out, rgb((60, 70, 50))[0, 0], mould[..., None])
    flake = fbm(n, rng, 10, 3) > 0.7
    out[flake] = mix(out[flake], rgb((200, 196, 186))[0, 0], 0.6)
    return out + speckle(n, rng, 8)[:, :, None]


PAINTERS = {name: fn for name, fn in globals().items() if name in M and callable(fn)}
