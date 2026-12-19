"""Atlas tiles of the leisure layout (the fishing and golf kits) that no
other atlas has. Fish skins for eight freshwater fish (a spotted trout
with its pink band, a bass's dark stripe, a pike's pale beans, a carp's
big bronze scales, a catfish's mottled hide, a perch's dark bars, a koi's
white with orange patches and a sunfish's wavy blue lines); tackle (a
hammered spoon, a painted lure, a red and white float, a green tackle box,
a worm); murky pond water, river water streaming past, weathered dock
boards, an orange life ring, a hand-painted bait sign and a dark hole in
the ice. For golf: a mown fairway in stripes, a fine putting green, the
long rough, raked bunker sand, a tee box mown in squares, a dimpled ball,
the flag, the cup, a cart's white body, a bag, a club head's grooves, a
grip's wrapping, a scorecard, a yardage post, minigolf felt, a painted
bumper rail, a windmill's lattice sail and a driving range mat. Needs
numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image, u right and v down. On a fish's body u runs round it
and v along it, tail to nose.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, rgb, shade, speckle, worley
from .sitetex import _wear
from .urbantex import _cov, _fill, _text, _xy

C = atlas.LEISURE_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _paint(img, cov, colour):
    return mix(img, rgb(colour), np.clip(cov, 0, 1))


def _scales(n, rng, colour, rows=10, depth=0.12):
    """A scaly skin: offset rows of arcs, darker toward the back (u = 0.5 is the back)."""
    x, y = _xy(n)
    out = _tone(n, rng, colour, 0.9, 1.06, 4, 4)
    yy = y * rows
    xx = x * rows * 2 + (np.floor(yy) % 2) * 0.5
    arc = np.hypot((xx % 1.0) - 0.5, (yy % 1.0)) - 0.55
    out = shade(out, 1 - depth * np.clip(1 - np.abs(arc) * 12, 0, 1))
    back = np.abs(x - 0.5)                                       # 0 on the back, 0.5 on the belly seam
    return shade(out, 0.72 + 0.55 * back)


def _spots(n, rng, count, r0, r1, colour, img, ring=None):
    x, y = _xy(n)
    for _ in range(count):
        cx, cy, r = rng.random(), rng.random(), rng.uniform(r0, r1)
        for ox in (-1, 0, 1):
            d = np.hypot(x - cx - ox, y - cy) - r
            if ring is not None:
                img = _paint(img, _cov(np.abs(d + r * 0.3) - r * 0.3, n), ring)
            img = _paint(img, _cov(d, n), colour)
    return img


# --------------------------------------------------------------------------- fish

def trout_skin(n, rng):
    """A trout: olive back, pink band along each side, black spots."""
    x, y = _xy(n)
    out = _scales(n, rng, C["trout_skin"], 14, 0.06)
    for cx in (0.25, 0.75):
        out = mix(out, rgb((214, 120, 130)), (np.exp(-((x - cx) / 0.07) ** 2) * 0.6)[..., None])
    return _spots(n, rng, 26, 0.012, 0.022, (30, 30, 30), out)


def bass_skin(n, rng):
    """A bass: green with a broken dark stripe down each side."""
    x, y = _xy(n)
    out = _scales(n, rng, C["bass_skin"], 12, 0.08)
    blotch = 0.55 + 0.45 * np.sin(y * 18 + fbm(n, rng, 4, 2) * 3)
    for cx in (0.25, 0.75):
        out = mix(out, rgb((40, 54, 30)), (np.exp(-((x - cx) / 0.05) ** 2) * blotch * 0.85)[..., None])
    return out


def pike_skin(n, rng):
    """A pike: dark green, rows of pale bean-shaped spots."""
    x, y = _xy(n)
    out = _scales(n, rng, C["pike_skin"], 16, 0.04)
    for i in range(7):
        for j in range(9):
            cx = (i + 0.5 + (j % 2) * 0.5) / 7 + rng.uniform(-0.02, 0.02)
            cy = (j + 0.5) / 9 + rng.uniform(-0.02, 0.02)
            d = np.hypot((x - cx) / 1.0, (y - cy) / 2.2) - 0.022
            out = _paint(out, _cov(d, n) * (np.abs(cx - 0.5) > 0.08), (214, 210, 150))
    return out


def carp_skin(n, rng):
    """A carp: big bronze scales, each with a dark edge."""
    x, y = _xy(n)
    out = _tone(n, rng, C["carp_skin"], 0.88, 1.08, 3, 4)
    rows = 6
    yy = y * rows
    xx = x * rows * 1.6 + (np.floor(yy) % 2) * 0.5
    d = np.hypot((xx % 1.0) - 0.5, (yy % 1.0) - 0.15)
    out = shade(out, 1.05 - 0.35 * np.clip((d - 0.42) * 6, 0, 1))
    out = shade(out, 0.75 + 0.5 * np.abs(x - 0.5))
    return out


def catfish_skin(n, rng):
    """A catfish: smooth grey-brown hide, mottled darker, no scales."""
    x, y = _xy(n)
    out = _tone(n, rng, C["catfish_skin"], 0.8, 1.1, 5, 3)
    mott = fbm(n, rng, 6, 3)
    out = mix(out, rgb((50, 46, 40)), (np.clip(mott - 0.55, 0, 1) * 2.5)[..., None])
    return shade(out, 0.7 + 0.6 * np.abs(x - 0.5))


def perch_stripes(n, rng):
    """A perch: yellow-green with dark bars across the back."""
    x, y = _xy(n)
    out = _scales(n, rng, C["perch_stripes"], 14, 0.05)
    bars = np.abs(((y * 6 + 0.05 * np.sin(x * 12)) % 1.0) - 0.5) < 0.16
    fade = np.clip(1.4 - np.abs(x - 0.5) * 3.2, 0, 1)
    return mix(out, rgb((50, 56, 30)), (bars * fade * 0.85)[..., None])


def koi_skin(n, rng):
    """A koi: pearly white with big orange-red patches and a few black ones."""
    x, y = _xy(n)
    out = _scales(n, rng, C["koi_skin"], 12, 0.05)
    f = fbm(n, rng, 3, 3)
    out = mix(out, rgb((236, 100, 30)), (np.clip((f - 0.42) * 8, 0, 1))[..., None])
    g = fbm(n, rng, 4, 3)
    return mix(out, rgb((30, 30, 34)), (np.clip((g - 0.68) * 8, 0, 1))[..., None])


def sunfish_skin(n, rng):
    """A sunfish: blue-green with wavy turquoise lines and an orange breast."""
    x, y = _xy(n)
    out = _scales(n, rng, C["sunfish_skin"], 12, 0.05)
    waves = np.abs(np.sin(y * 30 + np.sin(x * 20) * 1.5)) < 0.25
    out = mix(out, rgb((80, 190, 200)), (waves * 0.6)[..., None])
    breast = np.clip((np.abs(x - 0.5) - 0.4) * 10, 0, 1) * (y > 0.6)
    return mix(out, rgb((230, 140, 40)), breast[..., None])


# --------------------------------------------------------------------------- tackle and water

def lure_spoon(n, rng):
    """A spoon lure: hammered brass with a red stripe."""
    x, y = _xy(n)
    f1 = worley(n, 9, rng)[0]
    out = shade(_fill(n, C["lure_spoon"]), 0.8 + 0.6 * np.clip(f1 * 3, 0, 1) + 0.1 * fbm(n, rng, 3, 2))
    return _paint(out, _cov(np.abs(x - 0.5) - 0.08, n), (200, 40, 40))


def lure_paint(n, rng):
    """A painted lure: yellow, dark green bars, an orange belly and a staring eye."""
    x, y = _xy(n)
    out = _tone(n, rng, C["lure_paint"], 0.95, 1.05, 3, 2)
    bars = (np.abs(((x * 5) % 1.0) - 0.5) < 0.15) & (y < 0.55)
    out[bars] = rgb((50, 90, 40))[0, 0]
    out = _paint(out, _cov(0.72 - y, n), (236, 120, 30))
    out = _paint(out, _cov(np.hypot(x - 0.82, y - 0.4) - 0.09, n), (240, 240, 240))
    out = _paint(out, _cov(np.hypot(x - 0.83, y - 0.4) - 0.045, n), (20, 20, 20))
    return shade(out, 0.9 + 0.2 * (1 - y))


def bobber(n, rng):
    """A float: red over white, a dark band where they meet."""
    x, y = _xy(n)
    out = np.where((y < 0.5)[..., None], rgb(C["bobber"]), rgb((240, 240, 236)))
    out = _paint(out, _cov(np.abs(y - 0.5) - 0.03, n), (30, 30, 30))
    return shade(out, 0.85 + 0.25 * np.clip(1 - np.hypot(x - 0.35, y - 0.3) * 2, 0, 1))


def tackle_green(n, rng):
    """A tackle box's moulded green plastic, with a ribbed lid edge."""
    x, y = _xy(n)
    out = _tone(n, rng, C["tackle_green"], 0.92, 1.05, 3, 2)
    rib = np.abs(((y * 10) % 1.0) - 0.5) < 0.08
    return shade(out, np.where(rib & (y < 0.25), 0.8, 1.0))


def worm_pink(n, rng):
    """A worm: pink with darker rings and a pale saddle band."""
    x, y = _xy(n)
    out = _tone(n, rng, C["worm_pink"], 0.9, 1.1, 3, 3)
    out = shade(out, 1 - 0.18 * (np.abs(((y * 14) % 1.0) - 0.5) < 0.1))
    return _paint(out, _cov(np.abs(y - 0.35) - 0.05, n), (226, 170, 160))


def pond_water(n, rng):
    """A still pond: murky green with weed shadows and a few bright glints."""
    out = _tone(n, rng, C["pond_water"], 0.8, 1.1, 3, 2)
    out = mix(out, rgb((40, 60, 40)), (np.clip(fbm(n, rng, 5, 3) - 0.5, 0, 1) * 2)[..., None])
    glint = rng.random((n, n)) > 0.992
    out[glint] = rgb((210, 230, 220))[0, 0]
    return out


def river_water(n, rng):
    """River water streaming along v: blue-grey with pale flow streaks."""
    x, y = _xy(n)
    out = _tone(n, rng, C["river_water"], 0.85, 1.1, 3, 2)
    streak = fbm(n, rng, 8, 3, stretch=(1.0, 0.15))
    return mix(out, rgb((200, 220, 230)), (np.clip(streak - 0.62, 0, 1) * 3)[..., None])


def dock_boards(n, rng):
    """Weathered dock boards along u, silver-grey with gaps and nail heads."""
    x, y = _xy(n)
    out = _tone(n, rng, C["dock_boards"], 0.8, 1.1, 6, 6)
    k = 5
    board = np.floor(y * k)
    out = shade(out, 0.9 + 0.12 * ((board * 0.61) % 1.0))
    grain = fbm(n, rng, 10, 3, stretch=(0.1, 1.0))
    out = shade(out, 0.9 + 0.2 * grain)
    gap = ((y * k) % 1.0) < 0.06
    out[gap] = rgb((40, 36, 32))[0, 0]
    for cx in (0.1, 0.9):
        for j in range(k):
            out = _paint(out, _cov(np.hypot(x - cx, y - (j + 0.5) / k) - 0.012, n), (70, 70, 74))
    return _wear(out, rng, amount=0.2, bottom=False)


def life_ring(n, rng):
    """A life ring's cover: orange with white bands, along u."""
    x, y = _xy(n)
    out = _tone(n, rng, C["life_ring"], 0.95, 1.05, 3, 2)
    band = np.abs(((x * 4) % 1.0) - 0.5) > 0.38
    out[band] = rgb((240, 240, 236))[0, 0]
    return out


def bait_sign(n, rng):
    """A hand-painted board: LIVE BAIT over a little fish."""
    x, y = _xy(n)
    out = _tone(n, rng, C["bait_sign"], 0.85, 1.05, 4, 4)
    out = _paint(out, _cov(np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) - 0.04, n), (60, 90, 120))
    _text(out, "LIVE", (180, 40, 30), 0.5, 0.25, 0.8, 0.22)
    _text(out, "BAIT", (180, 40, 30), 0.5, 0.5, 0.8, 0.22)
    body = np.hypot((x - 0.47) / 0.2, (y - 0.78) / 0.07) - 1
    out = _paint(out, _cov(body * 0.05, n), (60, 90, 120))
    tail = (x > 0.64) & (x < 0.76) & (np.abs(y - 0.78) < (x - 0.64) * 0.8)
    out[tail] = rgb((60, 90, 120))[0, 0]
    return _wear(out, rng, amount=0.3, bottom=False)


def ice_hole(n, rng):
    """Open water in a hole in the ice: near black, slush at the edge."""
    x, y = _xy(n)
    d = np.hypot(x - 0.5, y - 0.5)
    out = _tone(n, rng, C["ice_hole"], 0.8, 1.2, 3, 2)
    slush = np.clip((d - 0.36) * 10, 0, 1) * (0.6 + 0.4 * fbm(n, rng, 6, 2))
    return mix(out, rgb((200, 220, 230)), slush[..., None])


# --------------------------------------------------------------------------- golf

def _mown(n, rng, colour, stripes=4, along="v", contrast=0.1):
    x, y = _xy(n)
    out = _tone(n, rng, colour, 0.92, 1.05, 6, 6)
    t = y if along == "v" else x
    return shade(out, 1 + contrast * np.where((np.floor(t * stripes) % 2) == 0, 1, -1))


def fairway(n, rng):
    """A fairway mown in light and dark stripes."""
    return _mown(n, rng, C["fairway"], 4, "v", 0.08)


def putting_green(n, rng):
    """A putting green: fine, even turf with the faintest stripes."""
    return _mown(n, rng, C["putting_green"], 8, "u", 0.03)


def rough(n, rng):
    """The rough: long, uneven grass in clumps."""
    out = _tone(n, rng, C["rough"], 0.75, 1.15, 8, 10)
    blades = fbm(n, rng, 16, 2, stretch=(0.3, 1.0))
    return shade(out, 0.85 + 0.3 * blades)


def bunker_sand(n, rng):
    """Bunker sand raked in soft parallel lines."""
    x, y = _xy(n)
    out = _tone(n, rng, C["bunker_sand"], 0.9, 1.05, 4, 8)
    rake = np.sin((y + 0.02 * np.sin(x * 9)) * 60)
    return shade(out, 1 + 0.05 * rake)


def tee_box(n, rng):
    """A tee box mown in a checkerboard."""
    x, y = _xy(n)
    out = _tone(n, rng, C["tee_box"], 0.92, 1.05, 6, 6)
    q = (np.floor(x * 4) + np.floor(y * 4)) % 2
    return shade(out, 0.94 + 0.12 * q)


def golf_ball(n, rng):
    """A golf ball's dimpled white cover."""
    x, y = _xy(n)
    out = _fill(n, C["golf_ball"])
    xx, yy = x * 8 + (np.floor(y * 8) % 2) * 0.5, y * 8
    d = np.hypot((xx % 1.0) - 0.5, (yy % 1.0) - 0.5)
    return shade(out, 0.9 + 0.1 * np.clip(d * 2.5, 0, 1))


def golf_flag(n, rng):
    """A pin flag: bright red cloth with a white stripe at the hoist and folds."""
    x, y = _xy(n)
    out = _tone(n, rng, C["golf_flag"], 0.92, 1.05, 3, 2)
    out = shade(out, 1 + 0.08 * np.sin(x * 14 + y * 3))
    return _paint(out, _cov(x - 0.08, n), (240, 240, 240))


def hole_cup(n, rng):
    """The cup seen from above: a dark hole with a white rim."""
    x, y = _xy(n)
    d = np.hypot(x - 0.5, y - 0.5)
    out = _fill(n, C["putting_green"])
    out = _paint(out, _cov(d - 0.46, n), (236, 236, 236))
    out = _paint(out, _cov(d - 0.4, n), C["hole_cup"])
    return mix(out, rgb((10, 10, 10)), np.clip(0.3 - d, 0, 1)[..., None] * 2)


def cart_body(n, rng):
    """A golf cart's white moulded plastic, faint panel lines."""
    x, y = _xy(n)
    out = _tone(n, rng, C["cart_body"], 0.95, 1.03, 3, 2)
    return _paint(out, _cov(np.abs(y - 0.7) - 0.006, n) * 0.5, (160, 160, 160))


def golf_bag(n, rng):
    """A golf bag: navy nylon, a white stripe and a zipped pocket."""
    x, y = _xy(n)
    out = _tone(n, rng, C["golf_bag"], 0.9, 1.05, 4, 4)
    out = _paint(out, _cov(np.abs(y - 0.25) - 0.05, n), (236, 236, 236))
    pocket = (np.abs(x - 0.5) < 0.22) & (y > 0.45) & (y < 0.85)
    out[pocket] = shade(out, 0.82)[pocket]
    return _paint(out, _cov(np.abs(y - 0.5) - 0.008, n) * (np.abs(x - 0.5) < 0.22), (200, 200, 200))


def club_head(n, rng):
    """A club face: brushed steel with grooves across it."""
    x, y = _xy(n)
    out = shade(_fill(n, C["club_head"]), 0.9 + 0.15 * fbm(n, rng, 12, 2, stretch=(1.0, 0.1)))
    groove = (np.abs(((y * 10) % 1.0) - 0.5) < 0.1) & (np.abs(x - 0.5) < 0.38) & (np.abs(y - 0.5) < 0.35)
    return shade(out, np.where(groove, 0.6, 1.0))


def grip_rubber(n, rng):
    """A club grip: black rubber wrapped in a spiral."""
    x, y = _xy(n)
    out = _tone(n, rng, C["grip_rubber"], 0.9, 1.1, 4, 6)
    return shade(out, 1 + 0.25 * (np.abs(((x + y * 2) * 4) % 1.0 - 0.5) < 0.08))


def scorecard(n, rng):
    """A scorecard: a grid of boxes with a title bar."""
    x, y = _xy(n)
    out = _tone(n, rng, C["scorecard"], 0.97, 1.02, 3, 2)
    out = _paint(out, _cov(0.18 - y, n), (40, 100, 60))
    grid = ((np.abs(((x * 9) % 1.0)) < 0.06) | (np.abs(((y * 7) % 1.0)) < 0.06)) & (y > 0.18)
    out[grid] = rgb((120, 140, 120))[0, 0]
    _text(out, "CARD", (240, 240, 230), 0.5, 0.09, 0.6, 0.12)
    return out


def yardage_post(n, rng):
    """A yardage marker's face: white with black numbers."""
    out = _tone(n, rng, C["yardage_post"], 0.95, 1.02, 3, 2)
    x, y = _xy(n)
    out = _paint(out, _cov(np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) - 0.05, n), (30, 30, 30))
    _text(out, "150", (20, 20, 20), 0.5, 0.5, 0.8, 0.4)
    return out


def minigolf_felt(n, rng):
    """Minigolf carpet: a short green pile."""
    return _tone(n, rng, C["minigolf_felt"], 0.9, 1.05, 10, 12)


def mini_bumper(n, rng):
    """A minigolf bumper rail: painted yellow with red diagonal bands."""
    x, y = _xy(n)
    out = _tone(n, rng, C["mini_bumper"], 0.95, 1.05, 3, 2)
    band = (((x + y) * 3) % 1.0) < 0.3
    out[band] = rgb((200, 50, 40))[0, 0]
    return _wear(out, rng, amount=0.2, bottom=False)


def windmill_sail(n, rng):
    """A windmill sail: a white lattice over dark gaps."""
    x, y = _xy(n)
    out = _fill(n, (60, 50, 44))
    lat = (np.abs(((x * 4) % 1.0) - 0.5) > 0.38) | (np.abs(((y * 6) % 1.0) - 0.5) > 0.38)
    out[lat] = _tone(n, rng, C["windmill_sail"], 0.9, 1.05, 3, 3)[lat]
    return out


def driving_mat(n, rng):
    """A driving range mat: artificial turf with a white border and a T."""
    x, y = _xy(n)
    out = _tone(n, rng, C["driving_mat"], 0.9, 1.05, 12, 12)
    border = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    out = _paint(out, _cov(np.abs(border - 0.06) - 0.02, n), (236, 236, 236))
    tee = ((np.abs(y - 0.35) < 0.03) & (np.abs(x - 0.5) < 0.15)) | ((np.abs(x - 0.5) < 0.03) & (y > 0.35) & (y < 0.6))
    out[tee] = rgb((236, 236, 236))[0, 0]
    return out


PAINTERS = {k: v for k, v in globals().items() if k in C}
