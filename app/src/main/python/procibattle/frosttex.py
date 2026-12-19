"""Atlas tiles of the frost layout (the snow and ice kit and the Norse kit)
that no other atlas has: packed and drifted snow, slush, blue and glacier
ice, icicles, hoar frost, a frozen lake, snowy rock, permafrost, snow-laden
needles, snow blocks and tundra scrub; tent hide and a fur rug; and the
Norse settlement's turf roofs, wattle and daub, carved knotwork, tarred and
smoke-blackened timber, a studded door, a runestone, painted shield wood,
woven wool (plain and checked), a striped sail, hearth stones, bronze and
dried fish. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). The kits lay their models' UVs on
face by face, so these are patterns that repeat, not pictures.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .urbantex import _fill, _xy

C = atlas.FROST_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


# --------------------------------------------------------------------------- snow

def packed_snow(n, rng):
    """Trodden snow: soft dents and a few blue shadows."""
    f1, _, _ = worley(n, 7, rng)
    out = shade(_fill(n, C["packed_snow"]), 0.92 + 0.1 * np.clip(f1 * 1.5, 0, 1) + 0.04 * fbm(n, rng, 4, 3))
    out = mix(out, rgb((190, 206, 228))[0, 0], 0.25 * np.clip(0.25 - f1, 0, 1) * 4)
    return out + speckle(n, rng, 3)[:, :, None]


def snow_drift(n, rng):
    """Wind-carved snow: long soft ripples with sparkles."""
    x, y = _xy(n)
    t = fbm(n, rng, 3, 4)
    ripple = 0.5 + 0.5 * np.sin((y * 6 + t * 2.0) * np.pi * 2)
    out = shade(_fill(n, C["snow_drift"]), 0.9 + 0.08 * ripple)
    out = mix(out, rgb((200, 214, 236))[0, 0], 0.2 * (1 - ripple))
    out[rng.random((n, n)) > 0.995] = 255.0
    return out


def slush(n, rng):
    """Wet grey slush with puddles of meltwater."""
    t = fbm(n, rng, 5, 4)
    out = shade(_fill(n, C["slush"]), 0.85 + 0.3 * t)
    wet = t < 0.35
    out[wet] = mix(out[wet], rgb((110, 130, 146))[0, 0], 0.6)
    return out + speckle(n, rng, 6)[:, :, None]


def blue_ice(n, rng):
    """Clear blue ice: deep and pale streaks with white fractures."""
    t = fbm(n, rng, 3, 5, stretch=(3, 1))
    out = shade(_fill(n, C["blue_ice"]), 0.75 + 0.4 * t)
    f1, f2, _ = worley(n, 5, rng)
    out[(f2 - f1) < 0.02] = rgb((236, 246, 255))[0, 0]
    return out


def glacier(n, rng):
    """Layered glacier ice: pale bands with grit between them."""
    x, y = _xy(n)
    t = fbm(n, rng, 3, 4)
    band = 0.5 + 0.5 * np.sin((y * 5 + t * 0.8) * np.pi * 2)
    out = shade(_fill(n, C["glacier"]), 0.8 + 0.25 * band)
    grit = np.abs(np.sin((y * 5 + t * 0.8) * np.pi * 2)) < 0.06
    out[grit] = mix(out[grit], rgb((120, 120, 120))[0, 0], 0.5)
    return out + speckle(n, rng, 4)[:, :, None]


def icicle(n, rng):
    """Dripping ice: bright vertical runs."""
    runs = value_noise_aniso(n, 1, 24, rng)
    out = shade(_fill(n, C["icicle"]), 0.8 + 0.3 * runs)
    return out + speckle(n, rng, 3)[:, :, None]


def frozen_lake(n, rng):
    """Dark lake ice with white cracks and trapped bubbles."""
    out = shade(_fill(n, C["frozen_lake"]), 0.8 + 0.3 * fbm(n, rng, 3, 4))
    f1, f2, _ = worley(n, 4, rng)
    out[(f2 - f1) < 0.025] = rgb((226, 238, 248))[0, 0]
    bubbles = worley(n, 30, rng)[0] < 0.06
    out[bubbles] = mix(out[bubbles], rgb((210, 226, 240))[0, 0], 0.7)
    return out


def snow_rock(n, rng):
    """Grey rock with snow settled in its hollows."""
    t = fbm(n, rng, 4, 5)
    out = shade(_fill(n, (120, 118, 116)), 0.75 + 0.4 * t)
    snow = t > 0.55
    out[snow] = shade(rgb((236, 240, 246)) * np.ones((n, n, 3)), 0.92 + 0.08 * t)[snow]
    return out + speckle(n, rng, 6)[:, :, None]


def permafrost(n, rng):
    """Frozen earth: dark soil with ice crystals in it."""
    out = _tone(n, rng, C["permafrost"], 0.75, 1.1, 5, 10)
    out[rng.random((n, n)) > 0.985] = rgb((220, 232, 240))[0, 0]
    return out


def snow_pine(n, rng):
    """Needles under snow: dark green with white clumps."""
    needles = value_noise_aniso(n, 2, 18, rng)
    out = shade(_fill(n, C["snow_pine"]), 0.7 + 0.5 * needles)
    snow = fbm(n, rng, 5, 3) > 0.55
    out[snow] = shade(rgb((236, 240, 246)) * np.ones((n, n, 3)), 0.95)[snow]
    return out + speckle(n, rng, 5)[:, :, None]


def snow_block(n, rng):
    """Cut snow blocks laid in courses, with shaded joints."""
    x, y = _xy(n)
    row = np.floor(y * 3)
    off = (row % 2) * 0.25
    out = shade(_fill(n, C["snow_block"]), 0.92 + 0.08 * fbm(n, rng, 4, 3))
    joint = ((y * 3) % 1.0 < 0.06) | (((x + off) * 2) % 1.0 < 0.04)
    out[joint] = mix(out[joint], rgb((170, 190, 214))[0, 0], 0.7)
    return out + speckle(n, rng, 3)[:, :, None]


def tundra_scrub(n, rng):
    """Low brown and olive scrub with lichen."""
    t = fbm(n, rng, 6, 4)
    out = mix(_fill(n, C["tundra_scrub"]), rgb((110, 120, 70))[0, 0], np.clip(t * 1.2 - 0.2, 0, 1)[:, :, None])
    out[rng.random((n, n)) > 0.98] = rgb((210, 200, 150))[0, 0]
    return out + speckle(n, rng, 12)[:, :, None]


# --------------------------------------------------------------------------- hides

def fur_rug(n, rng):
    """Thick pale fur."""
    hair = fbm(n, rng, 3, 5, stretch=(1, 6))
    out = shade(_fill(n, C["fur_rug"]), 0.7 + 0.45 * hair)
    return out + speckle(n, rng, 10)[:, :, None]


# --------------------------------------------------------------------------- Norse building

def sod(n, rng):
    """Grass sod on a roof: tufted green over brown."""
    t = fbm(n, rng, 6, 4)
    out = mix(_fill(n, (90, 70, 46)), rgb(C["sod"])[0, 0], np.clip(t * 1.6 - 0.2, 0, 1)[:, :, None])
    blades = value_noise_aniso(n, 2, 30, rng)
    out = shade(out, 0.75 + 0.4 * blades)
    out[blades > 0.85] = rgb((140, 150, 80))[0, 0]
    return out + speckle(n, rng, 10)[:, :, None]


def wattle(n, rng):
    """Woven hurdle: rods over and under upright stakes."""
    x, y = _xy(n)
    k = 6
    rod = np.floor(y * k)
    weave = np.sin((x * 4 + rod * 0.5) * np.pi * 2) * 0.5 + 0.5
    out = shade(_fill(n, C["wattle"]), 0.6 + 0.5 * weave * (0.6 + 0.4 * np.sin((y * k % 1.0) * np.pi)))
    stakes = (x * 4 % 1.0) < 0.06
    out[stakes] *= 0.6
    return out + speckle(n, rng, 8)[:, :, None]


def knotwork(n, rng):
    """Carved interlace: two bands weaving over each other."""
    x, y = _xy(n)
    a = np.abs(np.sin((x + y) * np.pi * 3))
    b = np.abs(np.sin((x - y) * np.pi * 3))
    over = ((np.floor((x + y) * 3) + np.floor((x - y) * 3 + 10)) % 2) == 0
    band = np.where(over, np.maximum(a, b * 0.7), np.maximum(b, a * 0.7))
    out = shade(_fill(n, C["knotwork"]), 0.45 + 0.7 * np.clip(band * 1.3 - 0.3, 0, 1))
    return out + speckle(n, rng, 6)[:, :, None]


def tarred(n, rng):
    """Tarred planks: near black with a sticky sheen."""
    grain = fbm(n, rng, 2, 4, stretch=(8, 1))
    out = shade(_fill(n, C["tarred"]), 0.8 + 0.5 * grain)
    x, y = _xy(n)
    out[(y * 4) % 1.0 < 0.03] *= 0.5
    return out + speckle(n, rng, 4)[:, :, None]


def smoke_timber(n, rng):
    """Timber blackened by years of hearth smoke."""
    grain = fbm(n, rng, 2, 4, stretch=(1, 8))
    out = shade(_fill(n, C["smoke_timber"]), 0.7 + 0.5 * grain)
    return out + speckle(n, rng, 6)[:, :, None]


def studded_door(n, rng):
    """Vertical boards with rows of iron studs and a strap."""
    x, y = _xy(n)
    grain = fbm(n, rng, 2, 4, stretch=(1, 8))
    out = shade(_fill(n, C["studded_door"]), 0.7 + 0.45 * grain)
    out[(x * 4) % 1.0 < 0.03] *= 0.5
    strap = np.abs(y - 0.3) < 0.04
    out[strap] = rgb((60, 58, 56))[0, 0]
    studs = (np.hypot((x * 4) % 1.0 - 0.5, (y * 5) % 1.0 - 0.5) < 0.1)
    out[studs] = rgb((150, 146, 140))[0, 0]
    return out + speckle(n, rng, 5)[:, :, None]


def runestone(n, rng):
    """Grey stone carved with a winding band of invented glyphs, picked out in red."""
    x, y = _xy(n)
    out = shade(_fill(n, C["runestone"]), 0.75 + 0.35 * fbm(n, rng, 4, 4))
    path = np.abs(y - 0.5 - 0.25 * np.sin(x * np.pi * 2))
    band = path < 0.12
    edge = (np.abs(path - 0.12) < 0.012)
    out[edge] = rgb((150, 40, 30))[0, 0]
    k = 10                                                      # glyphs: a stem and a slanted twig in each cell
    cx, cy = (x * k) % 1.0, (y * 8) % 1.0
    ids = np.floor(x * k) * 7 + np.floor(y * 8) * 3
    slant = np.where(_rand(ids) > 0.5, cx - 0.5 - (cy - 0.5) * 0.6, cx - 0.5 + (cy - 0.5) * 0.6)
    glyph = band & ((np.abs(cx - 0.5) < 0.07) | ((np.abs(slant) < 0.06) & (cy < 0.6)))
    out[glyph] = rgb((170, 46, 36))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def _paint(colour):
    def paint(n, rng):
        """Painted boards, the paint worn at the board edges."""
        x, y = _xy(n)
        out = shade(_fill(n, colour), 0.85 + 0.2 * fbm(n, rng, 4, 3))
        worn = ((x * 3) % 1.0 < 0.04) | (fbm(n, rng, 6, 3) > 0.78)
        out[worn] = mix(out[worn], rgb((150, 110, 70))[0, 0], 0.7)
        return out + speckle(n, rng, 6)[:, :, None]
    return paint


def _wool(colour):
    def paint(n, rng):
        """Woven wool: a fine twill."""
        x, y = _xy(n)
        twill = 0.5 + 0.5 * np.sin(((x + y) * 24) * np.pi)
        out = shade(_fill(n, colour), 0.82 + 0.2 * twill + 0.06 * fbm(n, rng, 4, 3))
        return out + speckle(n, rng, 6)[:, :, None]
    return paint


def wool_check(n, rng):
    """Checked wool in brown, ochre and cream."""
    x, y = _xy(n)
    a = (np.floor(x * 4) % 2)
    b = (np.floor(y * 4) % 2)
    out = _fill(n, C["wool_check"])
    out[(a + b) == 2] = rgb((214, 180, 110))[0, 0]
    out[(a + b) == 0] = rgb((110, 70, 46))[0, 0]
    thin = ((x * 8) % 1.0 < 0.08) | ((y * 8) % 1.0 < 0.08)
    out[thin] = mix(out[thin], rgb((230, 220, 200))[0, 0], 0.6)
    return out * (0.85 + 0.2 * fbm(n, rng, 8, 2))[:, :, None] + speckle(n, rng, 5)[:, :, None]


def sail_stripes(n, rng):
    """Red and cream sail cloth in broad bands."""
    x, y = _xy(n)
    out = _fill(n, C["sail_stripes"])
    out[(np.floor(x * 4) % 2) == 1] = rgb((230, 220, 196))[0, 0]
    return shade(out, 0.88 + 0.15 * fbm(n, rng, 6, 3)) + speckle(n, rng, 5)[:, :, None]


def hearth(n, rng):
    """Flat hearth stones, sooted between."""
    f1, f2, ids = worley(n, 6, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, C["hearth"]), 0.75 + 0.35 * tone + 0.1 * fbm(n, rng, 6, 3))
    out[(f2 - f1) < 0.06] = rgb((40, 36, 34))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def fish_dried(n, rng):
    """Split dried fish: pale flesh with darker skin edges."""
    x, y = _xy(n)
    flakes = value_noise_aniso(n, 10, 3, rng)
    out = shade(_fill(n, C["fish_dried"]), 0.75 + 0.35 * flakes)
    out[(x * 3) % 1.0 < 0.08] = rgb((110, 96, 80))[0, 0]
    return out + speckle(n, rng, 5)[:, :, None]


PAINTERS = {
    "packed_snow": packed_snow, "snow_drift": snow_drift, "slush": slush, "blue_ice": blue_ice, "glacier": glacier,
    "icicle": icicle, "frozen_lake": frozen_lake, "snow_rock": snow_rock, "permafrost": permafrost,
    "snow_pine": snow_pine, "snow_block": snow_block, "tundra_scrub": tundra_scrub, "fur_rug": fur_rug,
    "sod": sod, "wattle": wattle, "knotwork": knotwork, "tarred": tarred, "smoke_timber": smoke_timber,
    "studded_door": studded_door, "runestone": runestone,
    "shield_red": _paint(C["shield_red"]), "shield_blue": _paint(C["shield_blue"]),
    "shield_yellow": _paint(C["shield_yellow"]),
    "wool_red": _wool(C["wool_red"]), "wool_blue": _wool(C["wool_blue"]), "wool_natural": _wool(C["wool_natural"]),
    "wool_check": wool_check, "sail_stripes": sail_stripes, "hearth": hearth,
    "fish_dried": fish_dried,
}
