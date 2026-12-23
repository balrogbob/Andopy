"""Atlas tiles of the pennant layout (the age of sail and carnival kits) that
no other atlas has. For the sea: a black hull band with a row of gun ports,
copper sheathing gone green, a patched sail, a black flag with a skull and
bones, a made-up naval ensign, signal flags, a sea chart, a tavern sign,
pitch, a coconut's husk, fort stone, gilded carving, a stern's windows and a
powder keg. For the fair: big top stripes, gold stars on navy, carousel
enamel with gold scrolls, strings of bulbs, a marquee's bulb border, a
ticket sign, popcorn, candy floss, a toffee apple's glaze, sawdust, painted
midway boards, a plush prize's fur, a game booth's sign, ride enamel, a
fortune teller's glow, a painted backdrop, a chequerboard, confetti, bunting
(cut out), a harlequin's diamonds, a target and a candy stripe. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (n x n x 4 for cut-outs), u right and v down.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, rgb, shade, speckle, worley
from .sitetex import _wear
from .urbantex import _cov, _fill, _text, _xy

C = atlas.PENNANT_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _disc(img, x, y, cx, cy, r, colour, n):
    cov = _cov(np.hypot(x - cx, y - cy) - r, n)
    return mix(img, rgb(colour), cov)


def _boards(n, rng, colour, k=4, gap=0.012, vertical=False):
    x, y = _xy(n)
    t = x if vertical else y
    i = np.floor(t * k)
    tone = 0.85 + 0.25 * ((i * 0.37 + rng.uniform(0, 1)) % 1.0)
    grain = fbm(n, rng, 3, 4, stretch=(1, 8) if vertical else (8, 1))
    out = shade(_fill(n, colour), tone * (0.85 + 0.25 * grain))
    f = (t * k) % 1.0
    out[np.minimum(f, 1 - f) < gap * k] *= 0.5
    return out


# --------------------------------------------------------------------------- the sea

def gunport_row(n, rng):
    """A ship's black side with a band of ochre and a row of square gun ports, lids raised (red inside)."""
    x, y = _xy(n)
    out = _boards(n, rng, C["gunport_row"], 8)
    band = (y > 0.12) & (y < 0.88)
    out[band] = shade(_fill(n, (196, 150, 70)), 0.85 + 0.2 * fbm(n, rng, 4, 3))[band]
    for k in range(2):
        cx = 0.25 + 0.5 * k
        port = (np.abs(x - cx) < 0.15) & (np.abs(y - 0.55) < 0.16)
        out[port] = rgb((20, 16, 14))[0, 0]
        lid = (np.abs(x - cx) < 0.15) & (y > 0.2) & (y < 0.37)
        out[lid] = shade(_fill(n, (170, 40, 30)), 0.9 + 0.15 * fbm(n, rng, 6, 2))[lid]
        muzzle = np.hypot(x - cx, y - 0.56) < 0.06
        out[muzzle] = rgb((60, 60, 62))[0, 0]
        out[np.hypot(x - cx, y - 0.56) < 0.03] = rgb((10, 10, 10))[0, 0]
    return out + speckle(n, rng, 5)[:, :, None]


def copper_sheathing(n, rng):
    """Overlapping copper plates below the waterline, gone green in streaks."""
    x, y = _xy(n)
    k = 4
    fx, fy = (x * k + np.floor(y * k) * 0.5) % 1.0, (y * k) % 1.0
    out = shade(_fill(n, C["copper_sheathing"]), 0.8 + 0.3 * fbm(n, rng, 5, 3) - 0.15 * fy)
    out[(fx < 0.03) | (fy < 0.04)] *= 0.6
    green = np.clip((fbm(n, rng, 3, 4, stretch=(1, 6)) - 0.45) * 3, 0, 1)
    out = mix(out, rgb((80, 150, 120)), green * 0.8)
    nails = ((fx * 8) % 1 < 0.12) & (fy < 0.09) & (fy > 0.05)
    out[nails] *= 0.5
    return out + speckle(n, rng, 5)[:, :, None]


def sail_patched(n, rng):
    """Weathered sailcloth in panels, with darker patches stitched on."""
    x, y = _xy(n)
    out = _tone(n, rng, C["sail_patched"], 0.82, 1.05, 3, 4)
    f = (x * 4) % 1.0
    out[np.minimum(f, 1 - f) < 0.012] *= 0.82
    for _ in range(int(rng.integers(2, 4))):
        cx, cy, w, h = rng.uniform(0.15, 0.85), rng.uniform(0.15, 0.85), rng.uniform(0.08, 0.18), rng.uniform(0.08, 0.2)
        patch = (np.abs(x - cx) < w) & (np.abs(y - cy) < h)
        out[patch] = shade(_fill(n, (190, 170, 140)), 0.85 + 0.1 * fbm(n, rng, 6, 2))[patch]
        edge = patch & ((np.abs(np.abs(x - cx) - w) < 0.012) | (np.abs(np.abs(y - cy) - h) < 0.012))
        out[edge & (((x + y) * 40) % 1 < 0.5)] *= 0.6
    return out


def black_flag(n, rng):
    """A ragged black flag with a white skull over crossed bones."""
    x, y = _xy(n)
    out = _tone(n, rng, C["black_flag"], 0.8, 1.2, 4, 4)
    for s in (-1, 1):
        d = np.abs((x - 0.5) * s + (y - 0.62) * 1.0) / 1.414
        along = np.abs((x - 0.5) - (y - 0.62) * s)
        bone = (d < 0.035) & (along < 0.5) & (np.abs(x - 0.5) < 0.3) & (np.abs(y - 0.62) < 0.25)
        out[bone] = rgb((235, 230, 215))[0, 0]
        for e in (-1, 1):
            for o in (-0.03, 0.03):
                cx, cy = 0.5 + e * 0.24, 0.62 + e * s * 0.24
                out = _disc(out, x, y, cx + o, cy - o * s, 0.04, (235, 230, 215), n)
    out = _disc(out, x, y, 0.5, 0.36, 0.16, (235, 230, 215), n)
    jaw = (np.abs(x - 0.5) < 0.09) & (y > 0.42) & (y < 0.55)
    out[jaw] = rgb((235, 230, 215))[0, 0]
    for ex in (0.44, 0.56):
        out = _disc(out, x, y, ex, 0.37, 0.04, (20, 20, 22), n)
    out[(np.abs(x - 0.5) < 0.015) & (y > 0.42) & (y < 0.46)] = rgb((20, 20, 22))[0, 0]
    rag = fbm(n, rng, 8, 3) > 0.72
    out[rag & (x > 0.85)] *= 0.5
    return out


def ensign(n, rng):
    """A made-up naval ensign: teal with a gold diagonal band and a white sun."""
    x, y = _xy(n)
    out = _tone(n, rng, C["ensign"], 0.9, 1.05, 3, 3)
    band = np.abs((x - y)) < 0.14
    out[band] = rgb((220, 180, 60))[0, 0]
    out[np.abs(np.abs(x - y) - 0.14) < 0.02] = rgb((240, 236, 220))[0, 0]
    out = _disc(out, x, y, 0.27, 0.27, 0.13, (240, 236, 220), n)
    for k in range(12):
        a = np.pi * 2 * k / 12
        ray = (np.abs((x - 0.27) * np.sin(a) - (y - 0.27) * np.cos(a)) < 0.012) & \
              ((x - 0.27) * np.cos(a) + (y - 0.27) * np.sin(a) > 0.13) & (np.hypot(x - 0.27, y - 0.27) < 0.21)
        out[ray] = rgb((240, 236, 220))[0, 0]
    return out


def signal_flags(n, rng):
    """Four signal flags in a two by two block: crosses, halves, borders and diamonds."""
    x, y = _xy(n)
    out = np.zeros((n, n, 3))
    cols = [(200, 40, 40), (240, 210, 40), (30, 60, 150), (240, 240, 235), (20, 20, 22)]
    for i in range(2):
        for j in range(2):
            u, v = x * 2 - i, y * 2 - j
            cell = (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
            a, b = rng.choice(len(cols), 2, replace=False)
            kind = int(rng.integers(0, 4))
            if kind == 0:
                m = (np.abs(u - 0.5) < 0.12) | (np.abs(v - 0.5) < 0.12)
            elif kind == 1:
                m = u > v
            elif kind == 2:
                m = (np.abs(u - 0.5) < 0.3) & (np.abs(v - 0.5) < 0.3)
            else:
                m = np.abs(u - 0.5) + np.abs(v - 0.5) < 0.35
            out[cell] = rgb(cols[a])[0, 0]
            out[cell & m] = rgb(cols[b])[0, 0]
            out[cell & ((u < 0.03) | (u > 0.97) | (v < 0.03) | (v > 0.97))] = rgb((60, 60, 60))[0, 0]
    return shade(out, 0.9 + 0.12 * fbm(n, rng, 4, 3))




def tavern_sign(n, rng):
    """A hanging board: an anchor on a blue field under a made-up name."""
    x, y = _xy(n)
    out = _boards(n, rng, (120, 80, 45), 3, vertical=True)
    field = (np.abs(x - 0.5) < 0.42) & (np.abs(y - 0.55) < 0.38)
    out[field] = shade(_fill(n, C["tavern_sign"]), 0.85 + 0.2 * fbm(n, rng, 4, 3))[field]
    gold = (220, 180, 70)
    out[(np.abs(x - 0.5) < 0.025) & (y > 0.42) & (y < 0.82)] = rgb(gold)[0, 0]          # shank
    out[(np.abs(y - 0.48) < 0.02) & (np.abs(x - 0.5) < 0.12)] = rgb(gold)[0, 0]          # stock
    ring = np.abs(np.hypot(x - 0.5, y - 0.4) - 0.035) < 0.012
    out[ring] = rgb(gold)[0, 0]
    arm = (np.abs(np.hypot(x - 0.5, y - 0.64) - 0.17) < 0.022) & (y > 0.68)
    out[arm] = rgb(gold)[0, 0]
    first, second = rng.choice(["SALT", "BRINE", "GULL", "KEEL", "TIDE", "ROPE"], 2, replace=False)
    name = f"{first} {second}"
    _text(out, name, (235, 225, 200), 0.5, 0.25, 0.8, 0.12)
    return _wear(out, rng, amount=0.3)


def pitch(n, rng):
    """Black pitch and tar, glossy where it ran."""
    out = _tone(n, rng, C["pitch"], 0.7, 1.4, 5, 3)
    run = np.clip(fbm(n, rng, 2, 4, stretch=(1, 8)) - 0.55, 0, 1) * 2
    return mix(out, rgb((70, 64, 58)), run)


def coconut(n, rng):
    """A coconut's hairy brown husk."""
    out = _tone(n, rng, C["coconut"], 0.7, 1.15, 6, 10)
    fib = fbm(n, rng, 2, 4, stretch=(1, 14))
    return shade(out, 0.75 + 0.5 * fib)


def fort_stone(n, rng):
    """Big pale limestone blocks of a sea fort, salt-stained and mossy low down."""
    x, y = _xy(n)
    k = 3
    row = np.floor(y * k)
    fx = (x * 2 + row * 0.5) % 1.0
    fy = (y * k) % 1.0
    out = shade(_fill(n, C["fort_stone"]), 0.82 + 0.22 * fbm(n, rng, 5, 4))
    out[(fx < 0.02) | (fx > 0.98) | (fy < 0.03) | (fy > 0.97)] *= 0.6
    out = mix(out, rgb((96, 110, 70)), np.clip((y - 0.7) * 3, 0, 1) * np.clip(fbm(n, rng, 6, 3) - 0.3, 0, 1))
    return out + speckle(n, rng, 8)[:, :, None]


def gilded_carving(n, rng):
    """Gilt scrollwork on a stern or a carousel: curls in relief."""
    x, y = _xy(n)
    out = shade(_fill(n, C["gilded_carving"]), 0.75 + 0.2 * fbm(n, rng, 6, 3))
    for cx, cy, s in ((0.3, 0.5, 1), (0.7, 0.5, -1)):
        r = np.hypot(x - cx, y - cy)
        a = np.arctan2(y - cy, (x - cx) * s)
        spiral = np.abs(((r * 30 - a * 1.2) % (2 * np.pi)) - np.pi) < 0.9
        lit = spiral & (r < 0.24)
        out[lit] = shade(_fill(n, (250, 220, 120)), 0.9 + 0.2 * fbm(n, rng, 8, 2))[lit]
    out[(y < 0.06) | (y > 0.94)] = rgb((150, 110, 40))[0, 0]
    return out + speckle(n, rng, 5)[:, :, None]


def stern_windows(n, rng):
    """A row of small-paned stern windows in gilt frames, dark glass catching the light."""
    x, y = _xy(n)
    out = shade(_fill(n, (120, 30, 30)), 0.85 + 0.2 * fbm(n, rng, 4, 3))
    for k in range(3):
        cx = 0.18 + k * 0.32
        win = (np.abs(x - cx) < 0.12) & (y > 0.18) & (y < 0.86)
        glass = shade(_fill(n, C["stern_windows"]), 0.6 + 0.6 * np.clip(1.0 - (y - 0.18) * 1.4 + (x - cx) * 2, 0, 1))
        out[win] = glass[win]
        bars = win & ((np.abs(x - cx) < 0.01) | (np.abs(((y - 0.18) * 4) % 1) < 0.05))
        out[bars] = rgb((200, 160, 70))[0, 0]
        frame = (np.abs(np.abs(x - cx) - 0.13) < 0.015) & (y > 0.15) & (y < 0.89)
        out[frame] = rgb((210, 170, 70))[0, 0]
    out[(y < 0.1) | (y > 0.93)] = rgb((200, 160, 70))[0, 0]
    return out


def powder_keg(n, rng):
    """Dark staves with iron hoops and a painted warning mark."""
    x, y = _xy(n)
    out = _boards(n, rng, C["powder_keg"], 6, vertical=True)
    for h in (0.12, 0.88):
        out[np.abs(y - h) < 0.04] = shade(_fill(n, (60, 60, 62)), 0.9)[np.abs(y - h) < 0.04]
    out = _disc(out, x, y, 0.5, 0.5, 0.18, (220, 210, 180), n)
    flame = (np.abs(x - 0.5) < 0.1 * (1 - (0.62 - y) / 0.25)) & (y < 0.62) & (y > 0.37)
    out[flame] = rgb((180, 40, 30))[0, 0]
    return out


# --------------------------------------------------------------------------- the fair

def big_top(n, rng):
    """Red and cream canvas stripes with a scalloped gold band."""
    x, y = _xy(n)
    stripe = (x * 4) % 1.0 < 0.5
    out = np.where(stripe[..., None], _fill(n, C["big_top"]), _fill(n, (240, 228, 200)))
    out = shade(out, 0.88 + 0.14 * fbm(n, rng, 3, 4))
    scallop = y < 0.12 + 0.05 * np.abs(np.sin(x * np.pi * 8))
    out[scallop] = rgb((210, 170, 60))[0, 0]
    return out + speckle(n, rng, 3)[:, :, None]


def circus_star(n, rng):
    """Gold five-pointed stars on deep navy."""
    x, y = _xy(n)
    out = _tone(n, rng, C["circus_star"], 0.85, 1.1, 3, 3)
    for cx, cy, r in ((0.25, 0.25, 0.16), (0.75, 0.75, 0.16), (0.75, 0.25, 0.08), (0.25, 0.75, 0.08)):
        a = np.arctan2(y - cy, x - cx) + np.pi / 2
        d = np.hypot(x - cx, y - cy)
        k = np.cos(np.pi / 5) / np.cos((a % (2 * np.pi / 5)) - np.pi / 5)
        star = d < r * (0.45 + 0.55 * (k - np.cos(np.pi / 5)) / (1 - np.cos(np.pi / 5)))
        out[star] = rgb((235, 190, 60))[0, 0]
    return out


def carousel_paint(n, rng):
    """Cream enamel with gold piping and a painted rose."""
    x, y = _xy(n)
    out = _tone(n, rng, C["carousel_paint"], 0.9, 1.05, 3, 3)
    out[(np.abs(x - 0.08) < 0.02) | (np.abs(x - 0.92) < 0.02) | (np.abs(y - 0.08) < 0.02) | (np.abs(y - 0.92) < 0.02)] = \
        rgb((210, 170, 60))[0, 0]
    for k in range(5):
        a = np.pi * 2 * k / 5
        out = _disc(out, x, y, 0.5 + np.cos(a) * 0.08, 0.5 + np.sin(a) * 0.08, 0.08, (200, 60, 90), n)
    out = _disc(out, x, y, 0.5, 0.5, 0.06, (240, 200, 90), n)
    for s in (-1, 1):
        leaf = np.hypot((x - 0.5 - s * 0.2) * 1.0, (y - 0.62) * 2.2) < 0.08
        out[leaf] = rgb((70, 130, 70))[0, 0]
    return out


def bulb_string(n, rng):
    """Warm bulbs on a dark cable, glowing."""
    x, y = _xy(n)
    out = shade(_fill(n, (40, 30, 30)), 0.8 + 0.4 * fbm(n, rng, 3, 3))
    cols = [(255, 230, 150), (255, 200, 120), (255, 240, 200)]
    for row in (0.25, 0.75):
        out[np.abs(y - row + 0.07) < 0.008] = rgb((20, 20, 20))[0, 0]
        for k in range(4):
            cx = (k + 0.5) / 4 + (0.125 if row > 0.5 else 0.0)
            cx %= 1.0
            d = np.hypot(x - cx, (y - row) * 0.8)
            glow = np.clip(1.0 - d / 0.14, 0, 1) ** 2
            out = mix(out, rgb(cols[k % 3]), glow * 0.9)
            out[d < 0.045] = rgb((255, 250, 230))[0, 0]
    return out


def marquee_lights(n, rng):
    """A red board edged with round bulbs, lit."""
    x, y = _xy(n)
    out = _tone(n, rng, C["marquee_lights"], 0.85, 1.05, 3, 3)
    for t in np.linspace(0.08, 0.92, 7):
        for cx, cy in ((t, 0.08), (t, 0.92), (0.08, t), (0.92, t)):
            d = np.hypot(x - cx, y - cy)
            out = mix(out, rgb((255, 220, 120)), np.clip(1.0 - d / 0.08, 0, 1) ** 2)
            out[d < 0.03] = rgb((255, 250, 220))[0, 0]
    return out


def ticket_sign(n, rng):
    """A yellow board with red letters and an arrow."""
    x, y = _xy(n)
    out = _tone(n, rng, C["ticket_sign"], 0.9, 1.05, 3, 3)
    out[(x < 0.05) | (x > 0.95) | (y < 0.05) | (y > 0.95)] = rgb((180, 40, 30))[0, 0]
    _text(out, "TICKETS", (180, 40, 30), 0.5, 0.36, 0.84, 0.2)
    arrow = ((np.abs(y - 0.7) < 0.05) & (x > 0.25) & (x < 0.62)) | ((x > 0.6) & (x < 0.78) & (np.abs(y - 0.7) < 0.14 - (x - 0.6) * 0.8))
    out[arrow] = rgb((180, 40, 30))[0, 0]
    return out


def popcorn(n, rng):
    """Puffed corn: lumpy cream with buttery gold."""
    f1 = worley(n, 9, rng)[0]
    out = shade(_fill(n, C["popcorn"]), 0.75 + 0.35 * np.clip(f1 * 3, 0, 1))
    out = mix(out, rgb((230, 190, 90)), np.clip(fbm(n, rng, 6, 3) - 0.55, 0, 1) * 2)
    return out + speckle(n, rng, 5)[:, :, None]


def candy_floss(n, rng):
    """Spun sugar: soft pink wisps."""
    out = shade(_fill(n, C["candy_floss"]), 0.85 + 0.3 * fbm(n, rng, 5, 5))
    wisp = fbm(n, rng, 3, 4, stretch=(4, 1))
    return mix(out, rgb((255, 230, 240)), np.clip(wisp - 0.5, 0, 1) * 1.6)


def toffee_apple(n, rng):
    """A red sugar glaze with a bright highlight."""
    x, y = _xy(n)
    out = _tone(n, rng, C["toffee_apple"], 0.75, 1.15, 3, 3)
    hi = np.clip(1.0 - np.hypot(x - 0.32, y - 0.3) / 0.22, 0, 1) ** 2
    return mix(out, rgb((255, 200, 190)), hi * 0.8)


def sawdust(n, rng):
    """Sawdust strewn over the ground of the midway and the ring."""
    out = _tone(n, rng, C["sawdust"], 0.82, 1.12, 6, 18)
    chips = fbm(n, rng, 16, 2) > 0.62
    out[chips] = shade(_fill(n, (230, 200, 140)), 1.0)[chips]
    return out


def midway_paint(n, rng):
    """Boards painted in bright bands, scuffed by feet."""
    x, y = _xy(n)
    out = _boards(n, rng, C["midway_paint"], 4)
    cols = [(200, 60, 60), (240, 190, 60), (70, 140, 200), (240, 236, 220)]
    i = np.floor(y * 4).astype(int) % 4
    paint = np.stack([np.choose(i, [c[ch] for c in cols]) for ch in range(3)], -1).astype(float)
    out = mix(out, paint, 0.6)
    return _wear(out, rng, amount=0.4)


def prize_plush(n, rng):
    """A plush toy's soft pastel fur."""
    out = _tone(n, rng, C["prize_plush"], 0.85, 1.12, 8, 14)
    return shade(out, 0.9 + 0.2 * fbm(n, rng, 12, 2))


def booth_sign(n, rng):
    """A cream board with a red border, a star and a game's made-up name."""
    x, y = _xy(n)
    out = _tone(n, rng, C["booth_sign"], 0.9, 1.05, 3, 3)
    out[(x < 0.06) | (x > 0.94) | (y < 0.06) | (y > 0.94)] = rgb((40, 90, 170))[0, 0]
    name = rng.choice(["LUCKY", "GRABBO", "TOSSA", "HOOPLA", "DUNKO", "WINNA"])
    _text(out, str(name), (200, 40, 40), 0.5, 0.32, 0.8, 0.2)
    _text(out, "WIN!", (40, 90, 170), 0.5, 0.7, 0.5, 0.2)
    return out


def ferris_paint(n, rng):
    """Pastel ride enamel with rivet rows."""
    x, y = _xy(n)
    out = _tone(n, rng, C["ferris_paint"], 0.88, 1.06, 4, 4)
    for t in np.linspace(0.1, 0.9, 6):
        for cy in (0.08, 0.92):
            out = _disc(out, x, y, t, cy, 0.02, (220, 230, 235), n)
    return out


def fortune_glow(n, rng):
    """A crystal ball's swirling violet glow."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    swirl = fbm(n, rng, 3, 4)
    out = shade(_fill(n, C["fortune_glow"]), 0.6 + 0.6 * swirl)
    return mix(out, rgb((250, 230, 255)), np.clip(0.4 - r, 0, 1) * 2)


def painted_backdrop(n, rng):
    """A painted scene: a sunset over rolling hills with a striped tent."""
    x, y = _xy(n)
    out = mix(_fill(n, (250, 180, 110)), rgb((120, 90, 170)), np.clip(1.0 - y * 1.6, 0, 1))
    out = _disc(out, x, y, 0.7, 0.45, 0.12, (255, 230, 150), n)
    hill = y > 0.6 + 0.08 * np.sin(x * 7 + 1)
    out[hill] = shade(_fill(n, (90, 150, 80)), 0.85 + 0.2 * fbm(n, rng, 4, 3))[hill]
    tent = (np.abs(x - 0.3) < 0.15 * (y - 0.42) / 0.25) & (y > 0.42) & (y < 0.67)
    stripe = ((x - 0.3) * 20) % 2 < 1
    out[tent & stripe] = rgb((200, 50, 50))[0, 0]
    out[tent & ~stripe] = rgb((240, 230, 210))[0, 0]
    return out


def checker(n, rng):
    """A black and white chequerboard, worn."""
    x, y = _xy(n)
    c = ((np.floor(x * 4) + np.floor(y * 4)) % 2).astype(bool)
    out = np.where(c[..., None], _fill(n, (240, 236, 228)), _fill(n, C["checker"]))
    return shade(out, 0.9 + 0.12 * fbm(n, rng, 4, 3))


def confetti(n, rng):
    """Bright confetti flecks on white."""
    x, y = _xy(n)
    out = _tone(n, rng, C["confetti"], 0.95, 1.02, 3, 2)
    cols = [(220, 50, 60), (250, 200, 40), (60, 150, 220), (90, 190, 90), (200, 90, 200)]
    for _ in range(40):
        cx, cy = rng.uniform(0, 1, 2)
        a = rng.uniform(0, np.pi)
        m = (np.abs((x - cx) * np.cos(a) + (y - cy) * np.sin(a)) < 0.03) & \
            (np.abs(-(x - cx) * np.sin(a) + (y - cy) * np.cos(a)) < 0.012)
        out[m] = rgb(cols[int(rng.integers(0, 5))])[0, 0]
    return out


def bunting(n, rng):
    """Triangular flags in turn along a cord (cut out between them)."""
    x, y = _xy(n)
    out = np.zeros((n, n, 4))
    cols = [(220, 50, 60), (250, 200, 40), (60, 150, 220), (240, 236, 220), (90, 180, 90)]
    k = 4
    for i in range(k):
        x0 = i / k
        u = (x - x0) * k
        tri = (u >= 0.06) & (u <= 0.94) & (y > 0.12) & (y < 0.12 + 0.75 * (1 - np.abs(u - 0.5) * 2))
        c = rgb(cols[i % len(cols)])[0, 0] * (0.9 + 0.12 * fbm(n, rng, 4, 2))[..., None]
        out[tri, :3] = c[tri]
        out[tri, 3] = 255
    cord = np.abs(y - 0.11) < 0.015
    out[cord, :3] = (240, 236, 220)
    out[cord, 3] = 255
    return out


def harlequin(n, rng):
    """Red, gold and black diamonds."""
    x, y = _xy(n)
    u, v = (x + y) * 2, (x - y) * 2
    i = (np.floor(u) + np.floor(v)).astype(int) % 3
    cols = [C["harlequin"], (230, 180, 50), (30, 28, 30)]
    out = np.stack([np.choose(i, [c[ch] for c in cols]) for ch in range(3)], -1).astype(float)
    return shade(out, 0.9 + 0.12 * fbm(n, rng, 4, 3))


def target(n, rng):
    """A painted bullseye: red and white rings."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    ring = np.floor(r / 0.09).astype(int) % 2 == 0
    out = np.where(ring[..., None], _fill(n, C["target"]), _fill(n, (240, 236, 228)))
    out[r > 0.46] = rgb((90, 70, 50))[0, 0]
    return shade(out, 0.9 + 0.1 * fbm(n, rng, 4, 3))


def candy_stripe(n, rng):
    """Bold red and white diagonal stripes, like a helter skelter or a pole."""
    x, y = _xy(n)
    s = ((x + y) * 3) % 1.0 < 0.5
    out = np.where(s[..., None], _fill(n, C["candy_stripe"]), _fill(n, (245, 240, 232)))
    return shade(out, 0.9 + 0.12 * fbm(n, rng, 4, 3))


PAINTERS = {k: v for k, v in globals().items() if k in C}
