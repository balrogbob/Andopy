"""Atlas tiles for the forest and desert kits (the "wilds" layout): birch,
dark and red bark, foliage in four seasons, blossom, willow, snow and ice,
moss, ferns, leaf and needle litter, mushrooms, lichen, reeds, lily pads,
berries, trails and ash; cactus, agave, sage, dry grass, twigs, palm trunks,
dunes, cracked earth, banded red rock, red sand, salt, blooms and a woven
rug. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down).
"""

import math

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .urbantex import _cov, _fill, _xy

W = atlas.WILDS_COLOURS


# --------------------------------------------------------------------------- bark

def bark_birch(n, rng):
    """White papery bark ringed with dark horizontal scars."""
    x, y = _xy(n)
    out = shade(_fill(n, W["bark_birch"]), 0.9 + 0.12 * fbm(n, rng, 3, 4, stretch=(4, 1)))
    lenticel = value_noise_aniso(n, 24, 3, rng)
    out[lenticel > 0.78] *= 0.35
    patches = fbm(n, rng, 4, 3) > 0.66
    out[patches] = mix(out[patches], rgb((60, 56, 50))[0, 0], 0.7)
    return out + speckle(n, rng, 6)[:, :, None]


def _furrows(n, rng, colour, depth=0.55, ridges=24):
    f = value_noise_aniso(n, 3, ridges, rng)
    out = shade(_fill(n, colour), 0.55 + 0.7 * f * (0.75 + 0.25 * fbm(n, rng, 4, 3)))
    out[f < 0.3] *= depth
    return out + speckle(n, rng, 8)[:, :, None]


def bark_dark(n, rng):
    """Deeply furrowed old bark."""
    return _furrows(n, rng, W["bark_dark"], 0.5, 16)


def bark_red(n, rng):
    """Fibrous red bark in long ridges."""
    return _furrows(n, rng, W["bark_red"], 0.6, 32)


def palm_trunk(n, rng):
    """Overlapping leaf-base scales in a diamond pattern."""
    x, y = _xy(n)
    k = 6
    u, v = x * k + (np.floor(y * k) % 2) * 0.5, y * k
    fu, fv = u % 1.0, v % 1.0
    d = np.abs(fu - 0.5) * 1.2 + fv
    out = shade(_fill(n, W["palm_trunk"]), 0.65 + 0.4 * np.clip(d / 1.4, 0, 1) + 0.1 * fbm(n, rng, 4, 3))
    out[fv > 0.9] *= 0.55
    return out + speckle(n, rng, 8)[:, :, None]


# --------------------------------------------------------------------------- foliage

def _foliage(n, rng, colour, cells=10, light=None):
    """Clumps of leaves: each cell its own tone, lit at the centre, dark in the gaps."""
    f1, f2, ids = worley(n, cells, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, colour), (0.7 + 0.45 * tone) * (1.2 - 0.6 * np.clip(f1, 0, 1)))
    if light is not None:
        bright = (tone > 0.75) & (f1 < 0.35)
        out[bright] = mix(out[bright], rgb(light)[0, 0], 0.5)
    out[(f2 - f1) < 0.05] *= 0.45
    return out + speckle(n, rng, 10)[:, :, None]


def leaves_dark(n, rng):
    return _foliage(n, rng, W["leaves_dark"], 12)


def leaves_light(n, rng):
    return _foliage(n, rng, W["leaves_light"], 9, (190, 220, 100))


def leaves_autumn(n, rng):
    """Mixed reds, oranges and yellows."""
    f1, f2, ids = worley(n, 10, rng)
    tone = _rand(ids.astype(float))
    out = palette(tone, [(0.0, (150, 40, 26)), (0.4, (200, 90, 36)), (0.75, (220, 150, 40)), (1.0, (230, 190, 70))])
    out = shade(out, 1.2 - 0.6 * np.clip(f1, 0, 1))
    out[(f2 - f1) < 0.05] *= 0.45
    return out + speckle(n, rng, 10)[:, :, None]


def leaves_gold(n, rng):
    return _foliage(n, rng, W["leaves_gold"], 10, (250, 220, 120))


def blossom(n, rng):
    """Pink and white blossom over a few green leaves."""
    f1, f2, ids = worley(n, 16, rng)
    tone = _rand(ids.astype(float))
    out = palette(tone, [(0.0, (200, 110, 140)), (0.6, (236, 170, 190)), (1.0, (250, 236, 240))])
    out = shade(out, 1.15 - 0.4 * np.clip(f1, 0, 1))
    leaf = fbm(n, rng, 5, 3) > 0.62
    out[leaf] = shade(rgb((90, 130, 60)), 0.8 + 0.3 * tone[leaf][:, None])[0]
    out[(f2 - f1) < 0.04] *= 0.6
    return out + speckle(n, rng, 8)[:, :, None]


def willow(n, rng):
    """Long hanging strands of narrow leaves (along v)."""
    x, y = _xy(n)
    strands = value_noise_aniso(n, 2, 40, rng)
    out = shade(_fill(n, W["willow"]), 0.55 + 0.7 * strands)
    out[strands < 0.25] *= 0.5
    return out + speckle(n, rng, 8)[:, :, None]


def pine_dark(n, rng):
    """Dense dark needles in tiers."""
    x, y = _xy(n)
    yy, xx = np.mgrid[0:n, 0:n]
    needles = ((xx + yy // 2) % 4 < 2) * 0.12 + ((xx - yy // 2) % 5 < 2) * 0.08
    tiers = 0.8 + 0.25 * ((y * 4) % 1.0)
    out = shade(_fill(n, W["pine_dark"]), tiers * (0.75 + needles + 0.25 * fbm(n, rng, 6, 3)))
    return out + speckle(n, rng, 6)[:, :, None]


def fern(n, rng):
    """Fronds: a midrib with leaflets slanting off it (along v)."""
    x, y = _xy(n)
    k = 4
    fx = (x * k) % 1.0 - 0.5
    slant = ((y * 18 + np.abs(fx) * 6) % 1.0) < 0.55
    out = shade(_fill(n, W["fern"]), 0.75 + 0.35 * fbm(n, rng, 4, 3))
    out[~slant] *= 0.7
    out[np.abs(fx) < 0.03] = rgb((140, 170, 80))[0, 0]
    out[np.abs(fx) > 0.45] *= 0.5
    return out + speckle(n, rng, 6)[:, :, None]


def reeds(n, rng):
    """Upright stalks, green at the foot and straw at the tips."""
    x, y = _xy(n)
    stalks = value_noise_aniso(n, 1, 48, rng)
    base = palette(y, [(0.0, (180, 160, 100)), (0.6, (130, 140, 70)), (1.0, (80, 110, 50))])
    out = shade(base, 0.55 + 0.6 * stalks)
    out[stalks < 0.3] *= 0.55
    return out + speckle(n, rng, 6)[:, :, None]


def berries(n, rng):
    """A leafy bush dotted with red and dark berries."""
    out = _foliage(n, rng, W["berries"], 10)
    f1, _, ids = worley(n, 14, rng)
    dot = f1 < 0.16
    cols = np.array([(180, 30, 40), (120, 30, 80), (60, 40, 110)], float)
    out[dot] = cols[ids[dot] % 3] * (1.3 - 2.0 * f1[dot])[:, None]
    return out


# --------------------------------------------------------------------------- ground

def snow(n, rng):
    t = fbm(n, rng, 5, 4)
    out = shade(_fill(n, W["snow"]), 0.88 + 0.12 * t)
    out = mix(out, rgb((200, 214, 236))[0, 0], np.clip(0.55 - t, 0, 1))
    sparkle = rng.random((n, n)) > 0.985
    out[sparkle] = 255.0
    return out


def ice(n, rng):
    """Clear blue ice with white cracks."""
    f1, f2, _ = worley(n, 5, rng)
    t = fbm(n, rng, 3, 4)
    out = palette(t, [(0.0, (130, 180, 214)), (1.0, (210, 232, 246))])
    out[(f2 - f1) < 0.03] = rgb((240, 248, 252))[0, 0]
    return out + speckle(n, rng, 4)[:, :, None]


def moss(n, rng):
    """A soft, lumpy carpet of moss."""
    f1, _, ids = worley(n, 24, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, W["moss"]), (0.75 + 0.4 * tone) * (1.15 - 0.5 * f1) * (0.85 + 0.25 * fbm(n, rng, 4, 3)))
    return out + speckle(n, rng, 12)[:, :, None]


def forest_floor(n, rng):
    """Leaf litter on dark soil."""
    out = shade(_fill(n, (70, 54, 38)), 0.75 + 0.35 * fbm(n, rng, 6, 4))
    f1, f2, ids = worley(n, 14, rng, 0.9)
    tone = _rand(ids.astype(float))
    leaf = (f1 < 0.42) & (tone > 0.25)
    cols = palette(tone, [(0.0, (110, 70, 36)), (0.5, (150, 96, 46)), (0.8, (176, 130, 60)), (1.0, (100, 110, 50))])
    out[leaf] = cols[leaf] * (1.1 - 0.6 * f1[leaf])[:, None]
    vein = leaf & (np.abs(f2 - f1 - 0.2) < 0.02)
    out[vein] *= 0.75
    return out + speckle(n, rng, 10)[:, :, None]


def needles(n, rng):
    """Brown pine-needle litter: short crossing strokes."""
    out = shade(_fill(n, W["needles"]), 0.6 + 0.3 * fbm(n, rng, 5, 3))
    for _ in range(int(n * 1.2)):
        x0, y0 = rng.random(2) * n
        a = rng.uniform(0, math.pi)
        length = n * rng.uniform(0.05, 0.12)
        tone = rng.uniform(0.8, 1.35)
        for t in np.linspace(0, 1, max(2, int(length))):
            px, py = int(x0 + math.cos(a) * t * length) % n, int(y0 + math.sin(a) * t * length) % n
            out[py, px] = rgb(W["needles"])[0, 0] * tone
    return out + speckle(n, rng, 8)[:, :, None]


def trail(n, rng):
    """Packed earth with small stones and a worn, paler middle (along v)."""
    x, y = _xy(n)
    worn = np.clip(1 - np.abs(x - 0.5) * 2.4, 0, 1)
    out = shade(_fill(n, W["trail"]), 0.75 + 0.2 * worn + 0.2 * fbm(n, rng, 5, 4))
    f1, _, ids = worley(n, 20, rng)
    pebble = (f1 < 0.15) & (_rand(ids.astype(float)) > 0.6)
    out[pebble] = rgb((160, 150, 136))[0, 0] * (1.2 - 2 * f1[pebble])[:, None]
    return out + speckle(n, rng, 12)[:, :, None]


def ash(n, rng):
    """Grey ash with charred bits and a few embers."""
    t = fbm(n, rng, 6, 4)
    out = palette(t, [(0.0, (40, 38, 36)), (0.5, (96, 94, 92)), (1.0, (150, 148, 144))])
    ember = rng.random((n, n)) > 0.992
    out[ember] = rgb((250, 120, 40))[0, 0]
    return out + speckle(n, rng, 10)[:, :, None]


def lichen(n, rng):
    """Grey stone blotched with pale green and orange lichen."""
    t = fbm(n, rng, 4, 5)
    out = palette(t, [(0.0, (90, 92, 88)), (0.6, (128, 132, 124)), (1.0, (160, 160, 150))])
    f1, _, ids = worley(n, 10, rng)
    tone = _rand(ids.astype(float))
    blot = f1 < 0.35 * (0.6 + 0.6 * fbm(n, rng, 8, 2))
    cols = np.where(tone[..., None] > 0.7, rgb((200, 150, 60))[0, 0], rgb((170, 186, 120))[0, 0])
    out[blot] = cols[blot] * (0.85 + 0.2 * tone[blot])[:, None]
    return out + speckle(n, rng, 10)[:, :, None]


def lily_pad(n, rng):
    """Floating pads with a notch, on dark water."""
    x, y = _xy(n)
    out = shade(_fill(n, (40, 64, 70)), 0.8 + 0.3 * fbm(n, rng, 3, 3))
    f1, _, ids = worley(n, 4, rng, 0.6)
    tone = _rand(ids.astype(float))
    pad = f1 < 0.42
    ang = np.arctan2(y * 4 % 1 - 0.5, x * 4 % 1 - 0.5)
    notch = np.abs(((ang - tone * 6.28) + math.pi) % (2 * math.pi) - math.pi) < 0.25
    pad &= ~notch
    out[pad] = shade(rgb(W["lily_pad"]), 0.8 + 0.4 * tone[pad][:, None] * (1.1 - f1[pad][:, None]))[0]
    flower = (f1 < 0.08) & (tone > 0.6)
    out[flower] = rgb((240, 200, 220))[0, 0]
    return out


# --------------------------------------------------------------------------- mushrooms

def mushroom_red(n, rng):
    """A red cap with white spots."""
    f1, _, ids = worley(n, 6, rng)
    out = shade(_fill(n, W["mushroom_red"]), 0.85 + 0.25 * fbm(n, rng, 3, 3))
    spot = f1 < 0.22 * (0.7 + 0.6 * _rand(ids.astype(float)))
    out[spot] = rgb((246, 240, 226))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def mushroom_brown(n, rng):
    """A brown cap, darker at the crown, with fine radial streaks."""
    x, y = _xy(n)
    out = shade(_fill(n, W["mushroom_brown"]), 0.8 + 0.3 * y + 0.15 * fbm(n, rng, 6, 3, stretch=(6, 1)))
    return out + speckle(n, rng, 8)[:, :, None]


def fungus(n, rng):
    """Cream stems and gills: fine vertical lines."""
    x, y = _xy(n)
    gills = 0.9 + 0.1 * np.sin(x * n * 1.2)
    out = shade(_fill(n, W["fungus"]), gills * (0.9 + 0.12 * fbm(n, rng, 4, 3)))
    return out + speckle(n, rng, 5)[:, :, None]


# --------------------------------------------------------------------------- desert plants

def cactus(n, rng):
    """Ribs along v with rows of pale spines."""
    x, y = _xy(n)
    k = 6
    fx = (x * k) % 1.0
    rib = np.sin(fx * math.pi)
    out = shade(_fill(n, W["cactus"]), (0.6 + 0.5 * rib) * (0.9 + 0.15 * fbm(n, rng, 4, 3, stretch=(1, 4))))
    areole = (np.abs(fx - 0.5) < 0.06) & (((y * 14) % 1.0) < 0.14)
    out[areole] = rgb((236, 228, 200))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def agave(n, rng):
    """Blue-green succulent leaf with a pale edge (edges at u = 0 and 1)."""
    x, y = _xy(n)
    edge = np.minimum(x, 1 - x)
    out = shade(_fill(n, W["agave"]), 0.8 + 0.4 * np.clip(edge * 3, 0, 1) + 0.1 * fbm(n, rng, 3, 4, stretch=(1, 4)))
    out[edge < 0.06] = rgb((210, 200, 140))[0, 0]
    return out + speckle(n, rng, 5)[:, :, None]


def sage(n, rng):
    """Silvery grey-green scrub."""
    return _foliage(n, rng, W["sage"], 16, (200, 206, 186))


def dry_grass(n, rng):
    """Tufts of straw-coloured grass blades."""
    x, y = _xy(n)
    blades = value_noise_aniso(n, 2, 56, rng)
    out = shade(_fill(n, W["dry_grass"]), (0.55 + 0.6 * blades) * (0.85 + 0.2 * fbm(n, rng, 4, 3)))
    out = mix(out, rgb((120, 100, 70))[0, 0], np.clip(y - 0.6, 0, 1))
    return out + speckle(n, rng, 8)[:, :, None]


def twigs(n, rng):
    """A tangle of dry twigs (tumbleweed, brush): light strokes on dark gaps."""
    out = shade(_fill(n, (70, 56, 40)), 0.7 + 0.3 * fbm(n, rng, 4, 3))
    col = rgb(W["twigs"])[0, 0]
    for _ in range(n // 2):
        x0, y0 = rng.random(2) * n
        a = rng.uniform(0, 2 * math.pi)
        length = n * rng.uniform(0.15, 0.4)
        tone = rng.uniform(0.8, 1.25)
        for t in np.linspace(0, 1, max(2, int(length))):
            px, py = int(x0 + math.cos(a) * t * length) % n, int(y0 + math.sin(a) * t * length) % n
            out[py, px] = col * tone
    return out + speckle(n, rng, 6)[:, :, None]


def bloom(n, rng):
    """Desert flowers: magenta and yellow petals round a dark centre."""
    x, y = _xy(n)
    f1, _, ids = worley(n, 5, rng)
    tone = _rand(ids.astype(float))
    petals = np.where(tone[..., None] > 0.5, rgb(W["bloom"])[0, 0], rgb((250, 200, 60))[0, 0])
    out = petals * (1.15 - 0.5 * f1)[..., None]
    out[f1 < 0.1] = rgb((90, 60, 30))[0, 0]
    out[f1 > 0.48] = rgb((90, 120, 60))[0, 0] * 0.9
    return out + speckle(n, rng, 6)[:, :, None]


# --------------------------------------------------------------------------- desert ground and rock

def dune(n, rng):
    """Wind ripples across v."""
    x, y = _xy(n)
    wob = fbm(n, rng, 3, 3)
    ripple = np.sin((y * 14 + wob * 1.6) * 2 * math.pi)
    out = shade(_fill(n, W["dune"]), 0.9 + 0.1 * ripple + 0.08 * fbm(n, rng, 6, 3))
    return out + speckle(n, rng, 10)[:, :, None]


def cracked_earth(n, rng):
    """Dried mud plates split by dark cracks."""
    f1, f2, ids = worley(n, 7, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, W["cracked_earth"]), (0.85 + 0.2 * tone) * (0.9 + 0.2 * np.clip(f2 - f1, 0, 0.5)))
    out[(f2 - f1) < 0.05] = rgb((90, 66, 48))[0, 0]
    return out + speckle(n, rng, 10)[:, :, None]


def red_rock(n, rng):
    """Sandstone in horizontal strata of red, orange and cream (along u)."""
    x, y = _xy(n)
    t = (y * 3 + 0.15 * fbm(n, rng, 3, 3)) % 1.0
    out = palette(t, [(0.0, (150, 72, 46)), (0.3, (190, 106, 66)), (0.5, (214, 150, 100)), (0.62, (226, 190, 150)),
                      (0.75, (176, 96, 62)), (1.0, (150, 72, 46))])
    out = shade(out, 0.85 + 0.25 * fbm(n, rng, 6, 4))
    f1, f2, _ = worley(n, 5, rng)
    out[(f2 - f1) < 0.025] *= 0.6
    return out + speckle(n, rng, 10)[:, :, None]


def red_sand(n, rng):
    t = fbm(n, rng, 6, 5)
    out = palette(t, [(0.0, (170, 96, 60)), (0.5, (200, 120, 78)), (1.0, (222, 150, 104))])
    return out + speckle(n, rng, 16)[:, :, None]


def salt(n, rng):
    """A white salt pan in hexagonal ridged plates."""
    f1, f2, _ = worley(n, 6, rng)
    out = shade(_fill(n, W["salt"]), 0.88 + 0.1 * fbm(n, rng, 4, 3))
    ridge = _cov(np.abs(f2 - f1) - 0.04, n, 2.0)
    out = mix(out, rgb((250, 250, 246))[0, 0], ridge)
    out[(f2 - f1) < 0.015] *= 0.85
    return out + speckle(n, rng, 5)[:, :, None]


def rug(n, rng):
    """A woven rug: bands of diamonds and stripes in red, cream and indigo."""
    x, y = _xy(n)
    out = shade(_fill(n, W["rug"]), 0.9 + 0.08 * fbm(n, rng, 4, 3))
    band = (y * 4) % 1.0
    stripe = (band < 0.12) | (band > 0.88)
    out[stripe] = rgb((230, 214, 180))[0, 0]
    d = np.abs(((x * 6) % 1.0) - 0.5) + np.abs(band - 0.5)
    out[(d < 0.3) & ~stripe] = rgb((40, 50, 100))[0, 0]
    out[(d < 0.14) & ~stripe] = rgb((230, 170, 60))[0, 0]
    weave = 0.94 + 0.06 * ((np.floor(x * n / 2) + np.floor(y * n / 2)) % 2)
    return shade(out, weave) + speckle(n, rng, 4)[:, :, None]


PAINTERS = {
    "bark_birch": bark_birch, "bark_dark": bark_dark, "bark_red": bark_red, "palm_trunk": palm_trunk,
    "leaves_dark": leaves_dark, "leaves_light": leaves_light, "leaves_autumn": leaves_autumn,
    "leaves_gold": leaves_gold, "blossom": blossom, "willow": willow, "pine_dark": pine_dark, "fern": fern,
    "reeds": reeds, "berries": berries, "snow": snow, "ice": ice, "moss": moss, "forest_floor": forest_floor,
    "needles": needles, "trail": trail, "ash": ash, "lichen": lichen, "lily_pad": lily_pad,
    "mushroom_red": mushroom_red, "mushroom_brown": mushroom_brown, "fungus": fungus, "cactus": cactus,
    "agave": agave, "sage": sage, "dry_grass": dry_grass, "twigs": twigs, "bloom": bloom, "dune": dune,
    "cracked_earth": cracked_earth, "red_rock": red_rock, "red_sand": red_sand, "salt": salt, "rug": rug,
}
