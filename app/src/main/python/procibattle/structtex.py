"""Atlas tiles for structures, props and resources (the slots after "grille").

Each painter takes the tile size and a numpy Generator and returns an n x n x 3
float image. Vertical faces map "down" to the bottom of the tile, so wall
textures put dirt and stains at the bottom.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, stretch, value_noise_aniso, worley


def _base(n, name):
    return np.broadcast_to(rgb(atlas.FIXED_COLOURS[name]), (n, n, 3)).copy()


def _grime(n, rng, out, bottom=0.25):
    """Darken towards the bottom of a wall plus some noise."""
    yy = np.linspace(0, 1, n)[:, None]
    g = 1.0 - bottom * np.clip((yy - 0.6) / 0.4, 0, 1) * (0.6 + 0.4 * fbm(n, rng, 4, 3))
    return shade(out, g * (0.92 + 0.14 * fbm(n, rng, 3, 4)))


def concrete(n, rng):
    out = shade(_base(n, "concrete"), 0.85 + 0.25 * fbm(n, rng, 4, 6))
    yy, xx = np.mgrid[0:n, 0:n]
    lift = n // 4
    out[(yy % lift) == 0] *= 0.7
    holes = ((yy % lift) - lift // 2) ** 2 + ((xx % (n // 4)) - n // 8) ** 2 <= max(1, n // 64) ** 2
    out[holes] *= 0.5
    return _grime(n, rng, out) + speckle(n, rng, 10)[:, :, None]


def _courses(n, rng, rows, cols, mortar, colour_fn, gap=None):
    """Brick-like running bond: returns (image, mask of mortar)."""
    yy, xx = np.mgrid[0:n, 0:n]
    h, w = n // rows, n // cols
    row = yy // h
    off = (row % 2) * (w // 2)
    col = (xx + off) // w
    ly, lx = yy % h, (xx + off) % w
    g = gap or max(1, n // 64)
    joint = (ly < g) | (lx < g)
    ids = (row * 131 + col * 31) % 997
    tones = rng.uniform(0.8, 1.15, 997)[ids]
    out = colour_fn(n) * tones[:, :, None]
    out[joint] = mortar
    return out, joint


def brick(n, rng):
    out, _ = _courses(n, rng, 8, 4, rgb((176, 168, 152))[0, 0],
                      lambda n: shade(_base(n, "brick"), 0.9 + 0.2 * fbm(n, rng, 8, 3)))
    return _grime(n, rng, out) + speckle(n, rng, 12)[:, :, None]


def stone(n, rng):
    out, _ = _courses(n, rng, 4, 3, rgb((90, 86, 80))[0, 0],
                      lambda n: shade(_base(n, "stone"), 0.8 + 0.35 * fbm(n, rng, 6, 4)), gap=max(2, n // 40))
    return _grime(n, rng, out) + speckle(n, rng, 10)[:, :, None]


def roof_tile(n, rng):
    rows = 8
    h = n // rows
    yy, xx = np.mgrid[0:n, 0:n]
    ly = (yy % h) / h
    row = yy // h
    lx = ((xx + (row % 2) * (n // 16)) % (n // 8)) / (n // 8)
    curve = 0.75 + 0.35 * np.sin(lx * np.pi) * (0.6 + 0.4 * ly)
    out = shade(_base(n, "roof_tile"), curve * (0.85 + 0.25 * fbm(n, rng, 4, 4)))
    out[(yy % h) < max(1, n // 64)] *= 0.45
    return out + speckle(n, rng, 10)[:, :, None]


def roof_metal(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    ribs = 0.75 + 0.3 * np.sin(xx * 2 * np.pi * 10 / n)
    out = shade(_base(n, "roof_metal"), ribs * (0.9 + 0.15 * fbm(n, rng, 2, 4, stretch=(1, 6))))
    streak = stretch(value_noise_aniso(n, 2, 24, rng)) * np.linspace(0.3, 1, n)[:, None]
    out = mix(out, rgb(atlas.FIXED_COLOURS["rust"]), np.clip(streak - 0.55, 0, 1) * 1.6)
    return out + speckle(n, rng, 8)[:, :, None]


def plaster(n, rng):
    out = shade(_base(n, "plaster"), 0.9 + 0.15 * fbm(n, rng, 4, 6))
    f1, f2, _ = worley(n, 5, rng)
    crack = ((f2 - f1) < 0.03) & (fbm(n, rng, 3, 3) > 0.55)
    out[crack] *= 0.6
    return _grime(n, rng, out, 0.4) + speckle(n, rng, 8)[:, :, None]


def planks(n, rng):
    count = 6
    w = n // count
    yy, xx = np.mgrid[0:n, 0:n]
    idx = xx // w
    tone = rng.uniform(0.8, 1.15, count)[idx % count]
    grain = value_noise_aniso(n, 2, 24, rng).T * 0.6 + fbm(n, rng, 4, 3) * 0.4
    out = shade(_base(n, "planks"), tone * (0.8 + 0.35 * grain))
    out[(xx % w) < max(1, n // 64)] *= 0.4
    return _grime(n, rng, out) + speckle(n, rng, 8)[:, :, None]


def window(n, rng):
    """One window: frame, cross mullions, and glass that is dark or lit."""
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n
    lit = rng.random() < 0.5
    glass = palette(yy, [(0, (90, 130, 170)), (1, (30, 50, 80))]) if not lit else \
        palette(yy, [(0, (255, 230, 150)), (1, (220, 160, 70))])
    out = glass.copy()
    streak = np.abs((xx + yy * 0.7) % 1.0 - 0.3) < 0.05
    out[streak] = out[streak] * 0.6 + 90
    frame = (xx < 0.1) | (xx > 0.9) | (yy < 0.1) | (yy > 0.9) | (np.abs(xx - 0.5) < 0.03) | (np.abs(yy - 0.45) < 0.03)
    out[frame] = rgb((210, 206, 196))[0, 0]
    sill = yy > 0.9
    out[sill] = rgb((150, 146, 140))[0, 0]
    return out


def door(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    out = shade(_base(n, "door"), 0.85 + 0.2 * fbm(n, rng, 3, 4))
    rib = (yy % (n // 12)) < max(1, n // 48)
    out[rib] *= 0.65
    frame = (xx < n // 16) | (xx >= n - n // 16) | (yy < n // 16)
    out[frame] = rgb((60, 62, 66))[0, 0]
    stripe = (yy > n * 0.9) & (((xx + yy) // max(2, n // 16)) % 2 == 0)
    out[stripe] = rgb(atlas.FIXED_COLOURS["hazard"])[0, 0]
    return _grime(n, rng, out) + speckle(n, rng, 6)[:, :, None]


def hazard(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    stripe = ((xx + yy) // (n // 4)) % 2 == 0
    out = np.where(stripe[:, :, None], rgb(atlas.FIXED_COLOURS["hazard"]), rgb((30, 30, 30)))
    wear = fbm(n, rng, 6, 4) > 0.68
    out[wear] = out[wear] * 0.5 + 60
    return shade(out, 0.9 + 0.15 * fbm(n, rng, 4, 3))


def sandbag(n, rng):
    rows = 5
    h = n // rows
    yy, xx = np.mgrid[0:n, 0:n]
    row = yy // h
    w = n // 3
    lx = ((xx + (row % 2) * (w // 2)) % w) / w
    ly = (yy % h) / h
    bulge = np.sqrt(np.clip(1 - ((lx - 0.5) * 2) ** 2, 0, 1)) * np.sqrt(np.clip(1 - ((ly - 0.5) * 2) ** 2, 0, 1))
    out = shade(_base(n, "sandbag"), (0.45 + 0.65 * bulge) * (0.9 + 0.15 * fbm(n, rng, 8, 3)))
    return out + speckle(n, rng, 10)[:, :, None]


def camo_net(n, rng, scheme):
    camo = [rgb(c) for c in scheme["camo"]]
    out = np.broadcast_to(camo[0], (n, n, 3)).copy()
    for col in camo[1:]:
        m = stretch(fbm(n, rng, 6, 3)) > 0.55
        out[m] = col[0, 0]
    yy, xx = np.mgrid[0:n, 0:n]
    mesh = (((xx + yy) % (n // 8)) < 1) | (((xx - yy) % (n // 8)) < 1)
    holes = rng.random((n, n)) > 0.9
    out[mesh | holes] *= 0.35
    return out


def canvas(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    weave = ((xx % 2) ^ (yy % 2)) * 0.05
    out = shade(_base(n, "canvas"), 0.88 + 0.15 * fbm(n, rng, 3, 4) + weave)
    out[(yy % (n // 2)) < max(1, n // 64)] *= 0.7  # seams
    return out + speckle(n, rng, 6)[:, :, None]


def pad(n, rng):
    out = shade(_base(n, "pad"), 0.85 + 0.3 * fbm(n, rng, 8, 4))
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n - 0.5
    border = (np.maximum(np.abs(xx), np.abs(yy)) > 0.42) & (np.maximum(np.abs(xx), np.abs(yy)) < 0.46)
    d = np.sqrt(xx ** 2 + yy ** 2)
    circle = (d > 0.3) & (d < 0.34)
    out[border | circle] = rgb((220, 220, 210))[0, 0]
    return out + speckle(n, rng, 10)[:, :, None]


def bark(n, rng):
    f = value_noise_aniso(n, 3, 32, rng)
    out = shade(_base(n, "bark"), 0.6 + 0.6 * f * (0.7 + 0.3 * fbm(n, rng, 4, 3)))
    out[f < 0.25] *= 0.5
    return out + speckle(n, rng, 8)[:, :, None]


def _foliage(n, rng, name, cells):
    f1, f2, cell = worley(n, cells, rng)
    tone = ((cell * 7919) % 101) / 101.0
    base = rgb(atlas.FIXED_COLOURS[name])
    out = base * (0.7 + 0.5 * tone[:, :, None]) * (1.15 - 0.6 * np.clip(f1, 0, 1)[:, :, None])
    gaps = (f2 - f1) < 0.05
    out[gaps] *= 0.45
    return out + speckle(n, rng, 10)[:, :, None]


def leaves(n, rng):
    return _foliage(n, rng, "leaves", 10)


def pine(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    needles = ((xx + yy // 2) % 4 < 2) * 0.15 + ((xx - yy // 2) % 5 < 2) * 0.1
    out = shade(_base(n, "pine"), 0.75 + needles + 0.3 * fbm(n, rng, 6, 3))
    return out + speckle(n, rng, 8)[:, :, None]


def palm(n, rng):
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n
    rib = np.abs(xx - 0.5) < 0.02
    lines = (np.abs(((np.abs(xx - 0.5) * 1.0 + yy * 0.6) * 14) % 1.0 - 0.5) < 0.12)
    out = shade(_base(n, "palm"), 0.85 + 0.2 * fbm(n, rng, 4, 3))
    out[lines] *= 0.7
    out[rib] = rgb((150, 160, 90))[0, 0]
    return out


def char(n, rng):
    out = shade(_base(n, "char"), 0.7 + 0.8 * fbm(n, rng, 4, 5))
    ash = fbm(n, rng, 6, 3) > 0.62
    out[ash] = out[ash] * 0.4 + rgb((110, 106, 100))[0, 0] * 0.6
    ember = rng.random((n, n)) > 0.997
    out[ember] = rgb((240, 120, 30))[0, 0]
    return out


def rubble(n, rng):
    f1, f2, cell = worley(n, 9, rng, jitter=0.9)
    tone = ((cell * 2654435761) % 1000) / 1000.0
    brick_bits = (cell % 5) == 0
    out = palette(tone, [(0, (96, 92, 86)), (1, (176, 170, 160))])
    out[brick_bits] = out[brick_bits] * 0.4 + rgb(atlas.FIXED_COLOURS["brick"])[0, 0] * 0.6
    out = shade(out, 0.6 + 0.5 * np.clip(1 - f1, 0, 1))
    out[(f2 - f1) < 0.06] = rgb((40, 36, 32))[0, 0]
    return out + speckle(n, rng, 14)[:, :, None]


def rust(n, rng):
    out = palette(fbm(n, rng, 4, 6), [(0, (80, 40, 22)), (0.5, (140, 74, 36)), (1, (190, 110, 50))])
    pits = rng.random((n, n)) > 0.98
    out[pits] *= 0.5
    return out + speckle(n, rng, 10)[:, :, None]


def crate(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    out = shade(_base(n, "crate"), 0.8 + 0.3 * value_noise_aniso(n, 4, 24, rng))
    out[(yy % (n // 4)) < max(1, n // 64)] *= 0.55
    f = n // 8
    frame = (xx < f) | (xx >= n - f) | (yy < f) | (yy >= n - f)
    brace = np.abs(xx - yy) < f // 2
    out[frame | brace] *= 0.75
    edge = ((xx == f) | (yy == f) | (xx == n - f) | (yy == n - f))
    out[edge] *= 0.5
    return out + speckle(n, rng, 8)[:, :, None]


def drum(n, rng):
    yy = np.mgrid[0:n, 0:n][0] / n
    out = shade(_base(n, "drum"), 0.85 + 0.2 * fbm(n, rng, 3, 4))
    for r in (0.33, 0.66):
        out[np.abs(yy - r) < 0.025] *= 1.35
        out[np.abs(yy - r - 0.03) < 0.01] *= 0.6
    band = np.abs(yy - 0.15) < 0.05
    out[band] = rgb((220, 210, 60))[0, 0]
    scratches = fbm(n, rng, 8, 3) > 0.72
    out[scratches] = rgb(atlas.FIXED_COLOURS["rust"])[0, 0]
    return out


def rock(n, rng):
    """Weathered stone: soft strata, mottling and a few sparse cracks."""
    yy = np.mgrid[0:n, 0:n][0] / n
    strata = value_noise_aniso(n, 6, 1, rng)
    t = fbm(n, rng, 3, 6) * 0.7 + strata * 0.3
    out = palette(t, [(0, (92, 88, 82)), (0.5, (128, 122, 114)), (1, (168, 162, 150))])
    f1, f2, _ = worley(n, 4, rng)
    crack = ((f2 - f1) < 0.025) & (fbm(n, rng, 2, 3) > 0.5)
    out[crack] *= 0.55
    lichen = fbm(n, rng, 6, 3) > 0.7
    out[lichen] = out[lichen] * 0.6 + rgb((110, 120, 70))[0, 0] * 0.4
    return out + speckle(n, rng, 10)[:, :, None]


def _crystals(n, rng, colour, rock=(60, 56, 52)):
    f1, f2, cell = worley(n, 7, rng)
    is_crystal = (cell % 3) != 0
    facet = np.clip((f2 - f1) * 3, 0, 1)
    tone = ((cell * 40503) % 97) / 97.0
    c = rgb(colour) * (0.6 + 0.6 * tone[:, :, None]) * (0.7 + 0.5 * facet[:, :, None])
    out = np.where(is_crystal[:, :, None], c, rgb(rock) * (0.8 + 0.3 * fbm(n, rng, 6, 3))[:, :, None])
    shine = is_crystal & (facet > 0.85)
    out[shine] = out[shine] * 0.4 + 160
    return out


def ore(n, rng):
    return _crystals(n, rng, atlas.FIXED_COLOURS["ore"])


def crystal(n, rng):
    return _crystals(n, rng, atlas.FIXED_COLOURS["crystal"], rock=(40, 44, 60))


def oil(n, rng):
    f = fbm(n, rng, 3, 5)
    out = palette(f, [(0, (8, 8, 10)), (0.7, (24, 22, 26)), (1, (50, 46, 54))])
    sheen = np.abs(f - 0.62) < 0.015
    out[sheen] = rgb((90, 60, 120))[0, 0]
    out[np.abs(f - 0.66) < 0.012] = rgb((60, 110, 100))[0, 0]
    return out


def solar(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    cell = n // 6
    out = shade(_base(n, "solar"), 0.85 + 0.35 * (yy / n))
    grid = ((xx % cell) < max(1, n // 64)) | ((yy % cell) < max(1, n // 64))
    out[grid] = rgb((180, 190, 200))[0, 0]
    return out


PAINTERS = {
    "concrete": concrete, "brick": brick, "roof_tile": roof_tile, "roof_metal": roof_metal,
    "plaster": plaster, "stone": stone, "planks": planks, "window": window, "door": door,
    "hazard": hazard, "sandbag": sandbag, "canvas": canvas, "pad": pad, "bark": bark,
    "leaves": leaves, "pine": pine, "palm": palm, "char": char, "rubble": rubble, "rust": rust,
    "crate": crate, "drum": drum, "rock": rock, "ore": ore, "crystal": crystal, "oil": oil, "solar": solar,
}


def structure_tiles(n, scheme, rng_for_name, world_texture):
    """Paint every structure slot. `world_texture(name, n, rng)` supplies dirt/grass."""
    tiles = {name: fn(n, rng_for_name(name)) for name, fn in PAINTERS.items()}
    tiles["camo_net"] = camo_net(n, rng_for_name("camo_net"), scheme)
    for name in ("dirt", "grass"):
        tiles[name] = world_texture(name, n, rng_for_name(name))
    return tiles
