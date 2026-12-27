"""Atlas tiles of the front layout (the warfront kit: the three peoples of the real-time strategy rules). The Compact's
painted plate, dark steel, tracks, vents, glass, lamps, piping, concrete and hatches; the skarn's hide, ridged shell,
bone, raw flesh, veins, glowing sacs, membrane, eyes and root; the lattice's pale ceramic, black stone, rose metal,
light, facets and heart; what's in the ground (ore crystals plain and rich, rock, gas); and four team tiles, which take
the side's own colour. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an n x n x 3 float image, u right and v down. The
ones in TEAMED take the team's colour as well.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, worley
from .urbantex import _cov, _fill, _xy

C = atlas.FRONT_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=5):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _paint(img, cov, colour):
    return mix(img, rgb(colour), np.clip(cov, 0, 1))


def _plates(n, rng, colour, k=2, seam=0.5, worn=0.7):
    """Plates k across: seams, a lit upper edge, bolts, and paint worn off at the corners."""
    x, y = _xy(n)
    out = _tone(n, rng, colour, 0.9, 1.06, 3)
    row = np.floor(y * k)
    fx, fy = (x * k + 0.5 * (row % 2)) % 1.0, (y * k) % 1.0
    out = shade(out, 0.93 + 0.12 * ((np.floor(x * k + 0.5 * (row % 2)) * 0.61 + row * 0.37) % 1.0))
    edge = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy)) / k
    out = shade(out, 1 + 0.25 * _cov(np.abs(fy / k - 0.03) - 0.012, n))
    out = shade(out, 1 - seam * _cov(edge - 0.012, n))
    for cx in (0.1, 0.9):
        for cy in (0.12, 0.88):
            out = shade(out, 1 - 0.35 * _cov(np.hypot(fx - cx, fy - cy) / k - 0.012, n))
    wear = np.clip((fbm(n, rng, 7, 4) - worn) * 8, 0, 1) * np.clip(1.4 - edge * k * 5, 0, 1)
    return _paint(out, wear, (128, 126, 122))


# --------------------------------------------------------------------------- the Compact

def fr_plate(n, rng):
    return _plates(n, rng, C["fr_plate"])


def fr_steel(n, rng):
    return _plates(n, rng, C["fr_steel"], 3, 0.45, 0.62)


def fr_dark(n, rng):
    return _tone(n, rng, C["fr_dark"], 0.8, 1.15, 5)


def fr_track(n, rng):
    x, y = _xy(n)
    f = (x * 8) % 1.0
    out = _tone(n, rng, C["fr_track"], 0.85, 1.1)
    out = shade(out, np.where(f < 0.22, 0.4, np.where((f > 0.45) & (f < 0.7), 1.5, 1.0)))
    return shade(out, np.where(np.abs(y - 0.5) < 0.06, 1.3, 1.0))


def fr_vent(n, rng):
    x, y = _xy(n)
    f = (y * 7) % 1.0
    out = shade(_tone(n, rng, C["fr_vent"]), 0.45 + 1.0 * f)
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    return _paint(out, _cov(edge - 0.06, n), C["fr_steel"])


def fr_glass(n, rng):
    x, y = _xy(n)
    out = palette(y, [(0.0, (190, 232, 240)), (0.45, C["fr_glass"]), (1.0, (18, 40, 56))])
    out = _paint(out, _cov(np.abs((x + y * 0.6) % 1.0 - 0.4) - 0.05, n) * 0.5, (240, 250, 255))
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    return _paint(out, _cov(edge - 0.05, n), (40, 44, 50))


def _lamp(n, colour):
    x, y = _xy(n)
    d = np.hypot(x - 0.5, y - 0.5) * 2
    return palette(d, [(0.0, (255, 255, 250)), (0.4, tuple(min(255, c + 40) for c in colour)), (1.1, colour)])


def fr_lamp(n, rng):
    return _lamp(n, C["fr_lamp"])


def fr_flame(n, rng):
    return _lamp(n, C["fr_flame"])


def fr_pad(n, rng):
    """Poured concrete with joints, stains and a worn yellow edge."""
    x, y = _xy(n)
    out = _tone(n, rng, C["fr_pad"], 0.8, 1.08, 4, 9)
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    out = shade(out, 1 - 0.4 * _cov(np.minimum(np.abs(x - 0.5), np.abs(y - 0.5)) - 0.007, n))
    line = _cov(np.abs(edge - 0.06) - 0.016, n) * (fbm(n, rng, 9, 3) < 0.62)
    return _paint(out, line, (214, 172, 60))


def fr_hatch(n, rng):
    """A ribbed door with a striped sill."""
    x, y = _xy(n)
    out = shade(_tone(n, rng, C["fr_hatch"]), 0.75 + 0.4 * np.abs(((y * 6) % 1.0) * 2 - 1))
    out = shade(out, 1 - 0.6 * _cov(np.abs(x - 0.5) - 0.012, n))
    sill = y > 0.84
    out[sill] = np.where((((x + y) * 6) % 1.0 < 0.5)[..., None], rgb((222, 178, 52)), rgb((36, 36, 40)))[sill]
    return out


def fr_stripe(n, rng):
    x, y = _xy(n)
    on = ((x + y) * 4) % 1.0 < 0.5
    out = np.where(on[..., None], rgb((222, 178, 52)), rgb((38, 38, 42))) * np.ones((n, n, 1))
    return shade(out, 0.85 + 0.2 * fbm(n, rng, 5, 4))


# --------------------------------------------------------------------------- the skarn

def sk_hide(n, rng):
    f1, f2, _ = worley(n, 9, rng)
    out = _tone(n, rng, C["sk_hide"], 0.8, 1.15, 3)
    out = shade(out, 0.72 + 0.6 * np.clip((f2 - f1) * 3, 0, 1))
    return _paint(out, np.clip(fbm(n, rng, 3, 4) - 0.55, 0, 1) * 1.8, (150, 124, 84))


def sk_shell(n, rng):
    """Overlapping ridged plates, dark at the root and pale at the lip."""
    x, y = _xy(n)
    wob = 0.06 * (fbm(n, rng, 4, 3) - 0.5)
    f = (y * 4 + wob * 4 + 0.35 * np.abs(x - 0.5)) % 1.0
    out = shade(_tone(n, rng, C["sk_shell"], 0.85, 1.15, 5), 0.6 + 0.75 * f ** 1.5)
    out = _paint(out, _cov(0.9 - f, n * 0.25) * 0.55, (196, 168, 118))
    return shade(out, 0.92 + 0.16 * (np.sin(x * 60 + fbm(n, rng, 4, 3) * 5) * 0.5 + 0.5))


def sk_bone(n, rng):
    x, _ = _xy(n)
    out = _tone(n, rng, C["sk_bone"], 0.82, 1.06, 4)
    return shade(out, 0.88 + 0.16 * fbm(n, rng, 3, 4, stretch=(1, 8)))


def sk_flesh(n, rng):
    f1, f2, _ = worley(n, 6, rng)
    out = _tone(n, rng, C["sk_flesh"], 0.75, 1.2, 4)
    return _paint(out, np.clip(0.12 - (f2 - f1), 0, 1) * 6, (96, 30, 36))


def sk_vein(n, rng):
    f1, f2, _ = worley(n, 5, rng)
    out = _tone(n, rng, C["sk_vein"], 0.75, 1.15, 4)
    line = np.clip(0.09 - (f2 - f1), 0, 1) * 11
    return _paint(out, line, (92, 226, 190))


def sk_sac(n, rng):
    x, y = _xy(n)
    f1, _, _ = worley(n, 5, rng)
    d = np.hypot(x - 0.5, y - 0.45)
    out = palette(d * 1.5, [(0.0, (226, 255, 236)), (0.4, C["sk_sac"]), (1.0, (18, 104, 96))])
    return shade(out, 0.75 + 0.4 * np.clip(f1 * 1.6, 0, 1))


def sk_membrane(n, rng):
    x, y = _xy(n)
    out = _tone(n, rng, C["sk_membrane"], 0.8, 1.15, 3)
    fan = np.abs(((np.arctan2(y + 0.05, x + 0.05)) * 5) % 1.0 - 0.5)
    return _paint(out, np.clip(0.1 - fan, 0, 1) * 8, (70, 40, 38))


def sk_eye(n, rng):
    return _lamp(n, C["sk_eye"])


def sk_root(n, rng):
    f = fbm(n, rng, 4, 5, stretch=(1, 7))
    return shade(_tone(n, rng, C["sk_root"], 0.8, 1.1), 0.6 + 0.8 * f)


# --------------------------------------------------------------------------- the lattice

def la_pale(n, rng):
    """Smooth ceramic, cut by a few long hairlines."""
    x, y = _xy(n)
    out = _tone(n, rng, C["la_pale"], 0.93, 1.05, 2, 2)
    for a, c in ((0.0, 0.5), (1.0, 1.0), (-1.0, 0.0)):
        out = shade(out, 1 - 0.35 * _cov(np.abs(y - a * x - c + (0.5 if a > 0 else 0.0)) - 0.007, n))
    return out


def la_stone(n, rng):
    x, y = _xy(n)
    out = _tone(n, rng, C["la_stone"], 0.8, 1.25, 3, 3)
    f = np.abs(((x + y) * 3) % 1.0 - 0.5)
    return _paint(out, _cov(f / 3 - 0.006, n) * 0.35, (150, 130, 190))


def la_rose(n, rng):
    f = fbm(n, rng, 2, 5, stretch=(1, 16))
    return shade(_fill(n, C["la_rose"]), 0.8 + 0.45 * f) + speckle(n, rng, 4)[:, :, None]


def la_light(n, rng):
    return _lamp(n, C["la_light"])


def la_core(n, rng):
    x, y = _xy(n)
    f1, f2, _ = worley(n, 4, rng)
    out = palette(np.hypot(x - 0.5, y - 0.5) * 1.5, [(0.0, (255, 250, 255)), (0.5, C["la_core"]), (1.0, (92, 40, 170))])
    return _paint(out, np.clip(0.14 - (f2 - f1), 0, 1) * 5, (255, 240, 255))


def la_facet(n, rng):
    x, y = _xy(n)
    a = np.floor((x + y) * 3) + np.floor((x - y) * 3) * 5
    out = shade(_fill(n, C["la_facet"]), 0.75 + 0.6 * ((a * 0.381) % 1.0))
    edge = np.minimum(np.abs(((x + y) * 3) % 1.0 - 0.5), np.abs(((x - y) * 3) % 1.0 - 0.5))
    return _paint(out, _cov(0.47 - edge, n * 0.4) * 0.6, (236, 220, 255))


# --------------------------------------------------------------------------- the ground's own

def _ore(n, rng, colour, light):
    x, y = _xy(n)
    f = (x * 2 + 0.3 * np.floor(y * 2)) % 1.0
    out = shade(_fill(n, colour), 0.7 + 0.55 * np.abs(f * 2 - 1) + 0.25 * (1 - y))
    out = _paint(out, _cov(np.abs(f - 0.5) - 0.02, n * 0.5) * 0.7, light)
    return _paint(out, np.clip(fbm(n, rng, 6, 3) - 0.62, 0, 1) * 3, light) + speckle(n, rng, 4)[:, :, None]


def ore_plain(n, rng):
    return _ore(n, rng, C["ore_plain"], (226, 252, 255))


def ore_rich(n, rng):
    return _ore(n, rng, C["ore_rich"], (255, 246, 206))


def ore_rock(n, rng):
    f1, _, _ = worley(n, 7, rng)
    return shade(_tone(n, rng, C["ore_rock"], 0.75, 1.15, 5, 9), 0.75 + 0.4 * np.clip(f1 * 2, 0, 1))


def ore_gas(n, rng):
    return _lamp(n, C["ore_gas"])


def fr_scorch(n, rng):
    out = _tone(n, rng, C["fr_scorch"], 0.6, 1.3, 5, 10)
    return _paint(out, np.clip(fbm(n, rng, 6, 4) - 0.68, 0, 1) * 6, (214, 96, 34))


# --------------------------------------------------------------------------- in the side's colour

def team_plate(n, rng, team):
    return _plates(n, rng, team, 2, 0.45, 0.76)


def team_hide(n, rng, team):
    f1, f2, _ = worley(n, 8, rng)
    out = _tone(n, rng, team, 0.75, 1.1, 3)
    return shade(out, 0.72 + 0.6 * np.clip((f2 - f1) * 3, 0, 1))


def team_enamel(n, rng, team):
    x, y = _xy(n)
    out = _tone(n, rng, team, 0.92, 1.08, 2, 2)
    out = _paint(out, _cov(np.abs((x + y) % 1.0 - 0.5) - 0.1, n) * 0.3, (255, 255, 255))
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    return shade(out, 1 - 0.3 * _cov(edge - 0.03, n))


def team_light(n, rng, team):
    return _lamp(n, tuple(int(70 + c * 0.73) for c in team))


TEAMED = {f.__name__: f for f in (team_plate, team_hide, team_enamel, team_light)}
PAINTERS = {name: globals()[name] for name in C if name not in TEAMED}
