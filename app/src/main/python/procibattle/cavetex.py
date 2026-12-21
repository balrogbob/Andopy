"""Atlas tiles of the cave layout (the cave kit) that no other atlas has:
banded flowstone, dripstone, sparkling calcite, layered shale, wet cave mud,
guano, cave sand, rimstone pool edges, ochre cave paintings and chalk
arrows; a dark underground lake, a clear turquoise pool, a waterfall's
foam and molten magma; glowing green and violet mushroom caps, glowing
moss and glowworm threads; amethyst and citrine, a geode's rind, and iron,
copper, gold and silver ore in the rock; mine timber and dynamite; and the
pale skins of a cave salamander, a blind cave fish, a cave cricket, a cave
spider and a crayfish. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). The kits lay their models' UVs on
face by face, so these are patterns that repeat, not pictures.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .urbantex import _fill, _xy

C = atlas.CAVE_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _bands(n, rng, colour, k=10, wobble=0.25, depth=0.25, vertical=False):
    """Soft parallel mineral bands that wander a little."""
    x, y = _xy(n)
    t = (x if vertical else y) * k + wobble * k * 0.1 * fbm(n, rng, 3, 3) * 10
    out = shade(_fill(n, colour), 1.0 - depth * 0.5 + depth * np.sin(t * np.pi) ** 2 + 0.1 * fbm(n, rng, 5, 3))
    return out + speckle(n, rng, 5)[:, :, None]


def _glow_dots(n, rng, base, dot, count=18, size=0.06):
    """Bright soft spots on a darker ground: things that glow."""
    out = _fill(n, base) * (0.8 + 0.3 * fbm(n, rng, 4, 3))[:, :, None]
    x, y = _xy(n)
    for _ in range(count):
        cx, cy, r = rng.random(), rng.random(), size * (0.5 + rng.random())
        dx = np.minimum(np.abs(x - cx), 1 - np.abs(x - cx))
        dy = np.minimum(np.abs(y - cy), 1 - np.abs(y - cy))
        d = np.sqrt(dx * dx + dy * dy) / r
        out = mix(out, rgb(dot)[0, 0], np.clip(1.0 - d, 0, 1)[:, :, None] ** 1.5)
    return out


def _crystal(n, rng, colour, cells=5, light=(255, 255, 255)):
    """Faceted crystal faces: flat-tinted cells with bright edges and a dark core."""
    f1, f2, ids = worley(n, cells, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, colour), 0.7 + 0.5 * tone)
    out = mix(out, rgb(light)[0, 0], np.clip(0.06 - (f2 - f1), 0, 1)[:, :, None] * 10)
    return out + speckle(n, rng, 4)[:, :, None]


def _vein(n, rng, rock, ore, width=0.07, sparkle=0):
    """Rock crossed by a wandering vein of ore."""
    x, y = _xy(n)
    out = _tone(n, rng, rock, 0.75, 1.05, 4, 8)
    for k in range(2):
        line = np.abs(((y + 0.35 * fbm(n, rng, 2, 3) + 0.5 * k + 0.3 * x) % 1.0) - 0.5)
        hit = line < width * (0.6 + 0.6 * fbm(n, rng, 4, 2))
        out[hit] = shade(_fill(n, ore), 0.8 + 0.4 * fbm(n, rng, 8, 2))[hit]
    if sparkle:
        spots = rng.random((n, n)) < sparkle
        out[spots] = rgb((255, 240, 180))[0, 0]
    return out


# --------------------------------------------------------------------------- rock and dripstone

def flowstone(n, rng):
    """Wet sheets of calcite poured down the wall: cream and orange bands."""
    out = _bands(n, rng, C["flowstone"], 14, 0.4, 0.35)
    gloss = fbm(n, rng, 6, 3) > 0.62
    out[gloss] = mix(out[gloss], rgb((250, 236, 210))[0, 0], 0.4)
    return out


def dripstone(n, rng):
    """Stalactite skin: tan growth rings and dark drip streaks running down."""
    x, y = _xy(n)
    out = _bands(n, rng, C["dripstone"], 18, 0.2, 0.2)
    streak = value_noise_aniso(n, 1, 12, rng) > 0.66
    out[streak] *= 0.78
    return out


def calcite(n, rng):
    """White crystalline crust that sparkles."""
    out = _tone(n, rng, C["calcite"], 0.85, 1.05, 6, 6)
    f1, _, _ = worley(n, 14, rng)
    out *= (0.9 + 0.2 * np.clip(f1 * 3, 0, 1))[:, :, None]
    spots = rng.random((n, n)) < 0.02
    out[spots] = rgb((255, 255, 255))[0, 0]
    return out


def shale(n, rng):
    """Dark rock in thin flaking layers."""
    out = _bands(n, rng, C["shale"], 24, 0.1, 0.3)
    flake = worley(n, 9, rng)[1] - worley(n, 9, rng)[0] < 0.03
    out[flake] *= 0.65
    return out


def cave_mud(n, rng):
    """Sticky wet mud with a sheen and boot-sucking hollows."""
    out = _tone(n, rng, C["cave_mud"], 0.7, 1.15, 5, 6)
    wet = fbm(n, rng, 4, 3) > 0.6
    out[wet] = mix(out[wet], rgb((140, 120, 100))[0, 0], 0.35)
    return out


def guano(n, rng):
    """Bat droppings: grey-brown crust, speckled pale and dark."""
    out = _tone(n, rng, C["guano"], 0.8, 1.15, 6, 18)
    pale = rng.random((n, n)) < 0.05
    out[pale] = rgb((210, 200, 180))[0, 0]
    return out


def cave_sand(n, rng):
    """Fine dry sand washed in by an old stream, with faint ripples."""
    x, y = _xy(n)
    out = _tone(n, rng, C["cave_sand"], 0.85, 1.08, 5, 10)
    out *= (0.95 + 0.06 * np.sin((y * 9 + 0.6 * fbm(n, rng, 3, 2)) * np.pi * 2))[:, :, None]
    return out


def rimstone(n, rng):
    """Terraced pool rims: scalloped cream ridges round pale water."""
    f1, f2, _ = worley(n, 5, rng)
    out = mix(_fill(n, (150, 200, 196)), _fill(n, C["rimstone"]), np.clip((f2 - f1) * -12 + 1.2, 0, 1)[:, :, None])
    return out + speckle(n, rng, 5)[:, :, None]


def cave_paint(n, rng):
    """Rock wall with old ochre and charcoal paintings: hand prints and dots."""
    out = _tone(n, rng, C["cave_paint"], 0.8, 1.1, 4, 6)
    x, y = _xy(n)
    for k in range(3):                                  # hand stencils
        cx, cy = 0.2 + 0.3 * k + 0.05 * rng.random(), 0.3 + 0.4 * rng.random()
        d = np.hypot(x - cx, (y - cy) * 1.2)
        palm = d < 0.07
        for f in range(5):
            a = -0.9 + f * 0.45
            fx, fy = cx + np.sin(a) * 0.1, cy - np.cos(a) * 0.1
            palm |= np.hypot((x - fx) * 2.2, y - fy) < 0.06
        colour = (170, 70, 40) if k != 1 else (40, 34, 30)
        out[palm] = mix(out[palm], rgb(colour)[0, 0], 0.75)
    dots = (np.hypot((x * 8) % 1 - 0.5, (y * 3 + 0.5) % 1 - 0.5) < 0.12) & (y > 0.82)
    out[dots] = rgb((180, 90, 50))[0, 0]
    return out


def chalk_mark(n, rng):
    """A wall with chalked arrows and tally marks left by explorers."""
    out = _tone(n, rng, C["chalk_mark"], 0.8, 1.1, 4, 6)
    x, y = _xy(n)
    shaft = (np.abs(y - 0.35) < 0.025) & (x > 0.15) & (x < 0.75)
    head = (np.abs(np.abs(y - 0.35) - (0.85 - x) * 0.7) < 0.03) & (x > 0.62) & (x < 0.86)
    tally = (np.abs((x * 10) % 1 - 0.5) < 0.08) & (y > 0.6) & (y < 0.85) & (x > 0.2) & (x < 0.65)
    out[shaft | head | tally] = rgb((226, 224, 214))[0, 0]
    return out


# --------------------------------------------------------------------------- water and fire

def cave_lake(n, rng):
    """Black-green still water with faint pale reflections."""
    x, y = _xy(n)
    out = _tone(n, rng, C["cave_lake"], 0.75, 1.15, 3, 3)
    glint = np.abs(((x * 3 + y * 7 + fbm(n, rng, 3, 2)) % 1.0) - 0.5) < 0.012
    out[glint] = mix(out[glint], rgb((120, 180, 190))[0, 0], 0.6)
    return out


def cave_pool(n, rng):
    """Clear turquoise water over pale stone: caustic light in a net."""
    f1, f2, _ = worley(n, 7, rng)
    out = shade(_fill(n, C["cave_pool"]), 0.85 + 0.25 * fbm(n, rng, 3, 3))
    out = mix(out, rgb((200, 250, 246))[0, 0], np.clip(0.05 - (f2 - f1), 0, 1)[:, :, None] * 10)
    return out


def waterfall(n, rng):
    """Falling water: white foam streaks running down a blue-grey sheet."""
    out = shade(_fill(n, (120, 160, 176)), 0.9 + 0.2 * fbm(n, rng, 3, 2))
    streak = value_noise_aniso(n, 1, 16, rng)
    out = mix(out, rgb(C["waterfall"])[0, 0], np.clip((streak - 0.45) * 3, 0, 1)[:, :, None])
    return out + speckle(n, rng, 6)[:, :, None]


def magma(n, rng):
    """Molten rock: yellow-hot veins in orange, crusting dark at the edges."""
    f1, f2, _ = worley(n, 6, rng)
    edge = np.clip((f2 - f1) * 8, 0, 1)
    hot = mix(_fill(n, (255, 230, 120)), _fill(n, C["magma"]), edge[:, :, None])
    crust = fbm(n, rng, 4, 3) > 0.66
    hot[crust] = mix(hot[crust], rgb((90, 40, 24))[0, 0], 0.7)
    return hot


# --------------------------------------------------------------------------- glowing life

def glowcap_green(n, rng):
    """Luminous green mushroom caps, brightest at the gills' edge."""
    return _glow_dots(n, rng, (60, 140, 60), (210, 255, 170), 14, 0.09)


def glowcap_violet(n, rng):
    """Violet glowing caps with paler spots."""
    return _glow_dots(n, rng, (110, 60, 160), (240, 200, 255), 14, 0.09)


def glow_moss(n, rng):
    """A cushion of moss lit up with tiny teal points."""
    out = _tone(n, rng, (40, 110, 90), 0.75, 1.2, 6, 10)
    spots = rng.random((n, n)) < 0.06
    out[spots] = rgb((180, 255, 230))[0, 0]
    return out


def glowworm(n, rng):
    """Dark ceiling hung with sticky threads, each with a blue light."""
    x, y = _xy(n)
    out = _fill(n, (20, 26, 40)) * (0.8 + 0.3 * fbm(n, rng, 4, 2))[:, :, None]
    cols = rng.random(12)
    for c in cols:
        thread = (np.abs(x - c) < 0.008)
        out[thread] = rgb((90, 110, 140))[0, 0]
        cy = 0.3 + 0.6 * rng.random()
        d = np.hypot(x - c, y - cy) / 0.04
        out = mix(out, rgb((170, 230, 255))[0, 0], np.clip(1 - d, 0, 1)[:, :, None])
    return out


# --------------------------------------------------------------------------- crystals and ore

def amethyst(n, rng):
    """Purple crystal points, deep at the root and clear at the tips."""
    return _crystal(n, rng, C["amethyst"], 5, (230, 200, 255))


def citrine(n, rng):
    """Golden yellow crystal facets."""
    return _crystal(n, rng, C["citrine"], 5, (255, 246, 200))


def geode_rind(n, rng):
    """A geode's knobbly grey outside, with a pale agate band at the break."""
    x, y = _xy(n)
    out = _tone(n, rng, C["geode_rind"], 0.75, 1.1, 8, 10)
    band = np.abs(((y * 6 + fbm(n, rng, 3, 2)) % 1.0) - 0.5) < 0.06
    out[band] = mix(out[band], rgb((200, 190, 200))[0, 0], 0.6)
    return out


def vein_iron(n, rng):
    """Rusty red-brown iron ore streaking dark rock."""
    return _vein(n, rng, (80, 74, 70), (160, 80, 50), 0.08)


def vein_copper(n, rng):
    """Green malachite and blue staining in grey rock."""
    return _vein(n, rng, (90, 88, 86), (60, 170, 120), 0.07)


def vein_gold(n, rng):
    """Quartz veins flecked with gold."""
    return _vein(n, rng, C["vein_gold"], (226, 220, 206), 0.06, sparkle=0.03)


def vein_silver(n, rng):
    """Bright grey silver ore in dark rock."""
    return _vein(n, rng, (64, 62, 66), (200, 204, 212), 0.06)


# --------------------------------------------------------------------------- mines

def mine_timber(n, rng):
    """Rough-hewn props: axe-dressed grain, black with damp at the knots."""
    x, y = _xy(n)
    out = _tone(n, rng, C["mine_timber"], 0.75, 1.05, 3, 6)
    grain = np.abs(((x * 14 + 0.6 * fbm(n, rng, 2, 3)) % 1.0) - 0.5) < 0.06
    out[grain] *= 0.75
    adze = np.abs(((y * 5 + 0.2 * x) % 1.0) - 0.5) < 0.02
    out[adze] *= 0.7
    return out


def dynamite(n, rng):
    """Red paper sticks with a printed band, packed side by side."""
    x, y = _xy(n)
    fx = (x * 4) % 1.0
    out = shade(_fill(n, C["dynamite"]), 0.75 + 0.35 * np.sin(fx * np.pi))
    band = (y > 0.42) & (y < 0.58)
    out[band] = rgb((230, 210, 170))[0, 0]
    letters = band & (np.abs(((x * 16) % 1.0) - 0.5) < 0.12) & (np.abs(y - 0.5) < 0.04)
    out[letters] = rgb((40, 30, 30))[0, 0]
    return out + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- cave animals

def olm_skin(n, rng):
    """Pale pink salamander skin, translucent, with faint blood vessels."""
    out = _tone(n, rng, C["olm_skin"], 0.9, 1.06, 4, 3)
    vein = np.abs(fbm(n, rng, 6, 3) - 0.5) < 0.015
    out[vein] = mix(out[vein], rgb((220, 130, 130))[0, 0], 0.5)
    return out


def cavefish(n, rng):
    """Eyeless white fish scales with a pink flush."""
    f1, f2, _ = worley(n, 12, rng)
    out = shade(_fill(n, C["cavefish"]), 0.9 + 0.2 * np.clip(f1 * 3, 0, 1))
    out[(f2 - f1) < 0.025] *= 0.85
    x, y = _xy(n)
    out = mix(out, rgb((230, 170, 170))[0, 0], np.clip(y - 0.6, 0, 1)[:, :, None] * 0.8)
    return out


def cricket(n, rng):
    """Banded tan cricket shell, thin and see-through."""
    return _bands(n, rng, C["cricket"], 8, 0.05, 0.35)


def spider_cave(n, rng):
    """Dark hairy spider: brown with paler chevrons."""
    x, y = _xy(n)
    out = _tone(n, rng, C["spider_cave"], 0.8, 1.1, 6, 14)
    chev = np.abs(((y * 5 + np.abs(x - 0.5) * 2.5) % 1.0) - 0.5) < 0.08
    out[chev] = mix(out[chev], rgb((150, 126, 96))[0, 0], 0.6)
    return out


def crayfish(n, rng):
    """Pale ghostly crayfish shell in segments."""
    return _bands(n, rng, C["crayfish"], 7, 0.05, 0.3)


PAINTERS = {k: v for k, v in globals().items() if k in C}
