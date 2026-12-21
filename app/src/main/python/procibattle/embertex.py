"""Atlas tiles of the ember layout (the volcanic kit and the step-pyramid
city kit) that no other atlas has: molten magma, ropy and clinker lava,
red scoria, pumice, pale tuff, black cinders, sulfur crusts, bleached vent
clay, a milky blue hot spring, cream sinter terraces, charred wood,
fireweed, ash-dusted grass, a silvery spiked rosette, a pioneer fern, hazard
stripes, steel grating and an observatory's white panels; and for the
step-pyramid city red, white, blue-green and ochre painted stucco, a
step-and-fret band, carved serpent scales, plaza plaster, a white causeway,
worn stair stone, a pierced roof comb, maize leaves, ridged field soil,
cacao pods, spiny silk-cotton bark, squash, agave, long green tail feathers,
a woven reed mat and painted pottery. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down).
"""

import numpy as np

from . import atlas
from .naturetex import _foliage, _furrows
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .urbantex import _fill, _xy

C = atlas.EMBER_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _grains(n, rng, colour, cells, light, dark, size=0.5):
    """Loose grains packed together, each its own shade, dark between."""
    f1, f2, ids = worley(n, cells, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, colour), dark + (light - dark) * tone * (1.1 - 0.5 * np.clip(f1 / size, 0, 1)))
    out[(f2 - f1) < 0.04] *= 0.5
    return out + speckle(n, rng, 10)[:, :, None]


def _plaster(n, rng, colour, wear=0.25):
    """Painted lime plaster: smooth, a little blotchy, chipped here and there to the pale coat beneath."""
    out = _tone(n, rng, colour, 0.9, 1.06, 3, 4)
    chips = fbm(n, rng, 6, 4) > 1.0 - wear * 0.6
    out[chips] = mix(out[chips], rgb((214, 206, 188))[0, 0], 0.75)
    return out


# --------------------------------------------------------------------------- volcanic

def magma(n, rng):
    """Molten rock: yellow-white veins in orange, a dark skin drifting on it."""
    f = fbm(n, rng, 4, 5)
    out = mix(_fill(n, (200, 60, 10)), _fill(n, (255, 220, 110)), np.clip((f - 0.35) * 2.2, 0, 1)[..., None])
    f1, f2, _ = worley(n, 5, rng)
    skin = (f2 - f1) > 0.22
    out[skin] = mix(out[skin], rgb((60, 24, 16))[0, 0], 0.55)
    return out


def pahoehoe(n, rng):
    """Smooth cooled lava wrinkled into ropes, with a faint sheen."""
    f = value_noise_aniso(n, 3, 14, rng)
    _, y = _xy(n)
    ropes = 0.5 + 0.5 * np.sin((y * 16 + f * 3) * np.pi)
    out = shade(_fill(n, C["pahoehoe"]), 0.7 + 0.45 * ropes + 0.1 * fbm(n, rng, 3, 3))
    out[ropes > 0.93] = mix(out[ropes > 0.93], rgb((150, 140, 150))[0, 0], 0.4)
    return out + speckle(n, rng, 5)[:, :, None]


def aa_lava(n, rng):
    """Clinker lava: a jumble of sharp dark blocks with rusty edges."""
    out = _grains(n, rng, C["aa_lava"], 9, 1.25, 0.55, 0.6)
    f1, f2, _ = worley(n, 9, rng)
    edge = ((f2 - f1) < 0.09) & ((f2 - f1) > 0.04)
    out[edge] = mix(out[edge], rgb((120, 60, 40))[0, 0], 0.4)
    return out


def scoria(n, rng):
    """Red cinder rock full of holes."""
    out = _tone(n, rng, C["scoria"], 0.75, 1.15, 5, 10)
    f1, _, _ = worley(n, 16, rng)
    out[f1 < 0.12] *= 0.35
    return out


def pumice(n, rng):
    """Pale frothy pumice, pitted all over."""
    out = _tone(n, rng, C["pumice"], 0.85, 1.08, 6, 6)
    f1, _, _ = worley(n, 22, rng)
    out[f1 < 0.09] *= 0.7
    return out


def tuff(n, rng):
    """Soft pale volcanic tuff in faint layers, with dark specks of rock."""
    _, y = _xy(n)
    out = shade(_fill(n, C["tuff"]), 0.88 + 0.1 * np.sin(y * 18 + fbm(n, rng, 3, 3) * 4) + 0.08 * fbm(n, rng, 5, 3))
    f1, _, _ = worley(n, 14, rng)
    out[f1 < 0.05] = rgb((70, 64, 60))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def cinder(n, rng):
    """Black cinders and grit, a red one here and there."""
    out = _grains(n, rng, C["cinder"], 18, 1.4, 0.5)
    f1, _, ids = worley(n, 18, rng)
    red = (_rand(ids.astype(float) + 3.0) > 0.88) & (f1 < 0.3)
    out[red] = mix(out[red], rgb((130, 50, 36))[0, 0], 0.6)
    return out


def sulfur_crust(n, rng):
    """Yellow and white crystal crusts round a vent, stained orange."""
    f = fbm(n, rng, 5, 5)
    out = mix(_fill(n, C["sulfur_crust"]), _fill(n, (246, 244, 210)), np.clip((f - 0.5) * 3, 0, 1)[..., None])
    f1, _, _ = worley(n, 12, rng)
    out = shade(out, 0.8 + 0.3 * np.clip(f1 * 2, 0, 1))
    stain = fbm(n, rng, 3, 3) > 0.62
    out[stain] = mix(out[stain], rgb((210, 120, 40))[0, 0], 0.45)
    return out + speckle(n, rng, 8)[:, :, None]


def fumarole_clay(n, rng):
    """Steam-bleached clay: white, cream and rusty orange in blotches."""
    f = fbm(n, rng, 4, 4)
    out = mix(_fill(n, C["fumarole_clay"]), _fill(n, (200, 110, 60)), np.clip((f - 0.55) * 3, 0, 1)[..., None])
    return out + speckle(n, rng, 6)[:, :, None]


def hot_spring(n, rng):
    """Milky turquoise water, paler where it is shallow, ringed with sinter."""
    f = fbm(n, rng, 3, 4)
    out = mix(_fill(n, C["hot_spring"]), _fill(n, (196, 236, 230)), np.clip(f - 0.3, 0, 1)[..., None])
    _, y = _xy(n)
    out = shade(out, 0.95 + 0.08 * np.sin((y + f) * 22))
    return out


def sinter(n, rng):
    """Cream sinter terraces: scalloped rims stepping down, stained with ochre."""
    _, y = _xy(n)
    f = fbm(n, rng, 4, 4)
    rims = ((y * 6 + f * 1.2) % 1.0)
    out = shade(_fill(n, C["sinter"]), 0.8 + 0.3 * rims)
    out[rims > 0.92] = mix(out[rims > 0.92], rgb((250, 246, 232))[0, 0], 0.7)
    stain = fbm(n, rng, 3, 3) > 0.6
    out[stain] = mix(out[stain], rgb((190, 140, 70))[0, 0], 0.35)
    return out + speckle(n, rng, 5)[:, :, None]


def charred_wood(n, rng):
    """Burnt timber cracked into black blocks, glinting silver."""
    out = _furrows(n, rng, C["charred_wood"], 0.4, 10)
    _, y = _xy(n)
    out[((y * 9 + fbm(n, rng, 3, 3)) % 1.0) < 0.06] *= 0.3
    glint = speckle(n, rng, 1.0) > 0.9
    out[glint] = rgb((120, 120, 126))[0, 0]
    return out


def fireweed(n, rng):
    """Spikes of pink-magenta flowers over green."""
    out = _foliage(n, rng, (70, 110, 60), 12)
    f1, _, ids = worley(n, 10, rng)
    sel = (f1 < 0.22) & (_rand(ids.astype(float)) > 0.25)
    out[sel] = mix(out[sel], rgb(C["fireweed"])[0, 0], 0.85)
    return out


def ash_grass(n, rng):
    """Thin grey-green grass dusted with ash."""
    f = value_noise_aniso(n, 2, 22, rng)
    out = shade(_fill(n, C["ash_grass"]), 0.6 + 0.6 * f)
    dust = fbm(n, rng, 4, 3) > 0.55
    out[dust] = mix(out[dust], rgb((150, 148, 144))[0, 0], 0.45)
    return out + speckle(n, rng, 6)[:, :, None]


def silver_rosette(n, rng):
    """Silvery, hair-covered spiky leaves fanning out."""
    x, y = _xy(n)
    f = value_noise_aniso(n, 2, 12, rng)
    out = shade(_fill(n, C["silver_rosette"]), 0.7 + 0.5 * f)
    out[f > 0.8] = mix(out[f > 0.8], rgb((240, 242, 236))[0, 0], 0.6)
    return out + speckle(n, rng, 10)[:, :, None]


def pioneer_fern(n, rng):
    """Fresh green fern fronds, a herringbone of leaflets."""
    x, y = _xy(n)
    vein = np.abs(((x * 4) % 1.0) - 0.5)
    leaf = ((y * 10 + vein * 3) % 1.0)
    out = shade(_fill(n, C["pioneer_fern"]), 0.7 + 0.5 * leaf)
    out[vein < 0.04] = mix(out[vein < 0.04], rgb((160, 190, 90))[0, 0], 0.6)
    return out + speckle(n, rng, 6)[:, :, None]


def hazard_stripe(n, rng):
    """Yellow and black diagonal stripes, scuffed."""
    x, y = _xy(n)
    band = ((x + y) * 3) % 1.0 < 0.5
    out = np.where(band[..., None], rgb(C["hazard_stripe"]), rgb((30, 30, 32))).astype(float)
    out = np.broadcast_to(out, (n, n, 3)).copy()
    scuff = fbm(n, rng, 6, 4) > 0.68
    out[scuff] = mix(out[scuff], rgb((120, 116, 106))[0, 0], 0.5)
    return out + speckle(n, rng, 5)[:, :, None]


def steel_grate(n, rng):
    """An open steel grating: bars both ways over a dark gap."""
    x, y = _xy(n)
    bars = (((x * 8) % 1.0) < 0.22) | (((y * 8) % 1.0) < 0.22)
    out = np.where(bars[..., None], _fill(n, C["steel_grate"]), _fill(n, (24, 22, 22)))
    out = shade(out, 0.9 + 0.15 * fbm(n, rng, 4, 3))
    return out + speckle(n, rng, 5)[:, :, None]


def observatory_white(n, rng):
    """White painted metal panels with fine seams and rivets."""
    x, y = _xy(n)
    out = _tone(n, rng, C["observatory_white"], 0.93, 1.04, 3, 3)
    seam = (((x * 2) % 1.0) < 0.02) | (((y * 2) % 1.0) < 0.02)
    out[seam] *= 0.7
    rivet = ((((x * 2) % 1.0) - 0.06) ** 2 + (((y * 8) % 1.0) - 0.5) ** 2) < 0.0016
    out[rivet] *= 0.8
    return out


# --------------------------------------------------------------------------- the step-pyramid city

def stucco_red(n, rng):
    """Red-painted plaster over stone."""
    return _plaster(n, rng, C["stucco_red"], 0.3)


def stucco_white(n, rng):
    """White lime plaster, a little worn."""
    return _plaster(n, rng, C["stucco_white"], 0.15)


def stucco_teal(n, rng):
    """Blue-green painted plaster."""
    return _plaster(n, rng, C["stucco_teal"], 0.3)


def stucco_ochre(n, rng):
    """Ochre-painted plaster."""
    return _plaster(n, rng, C["stucco_ochre"], 0.25)


def step_fret(n, rng):
    """A carved band of stepped frets: a geometric key pattern in relief, red over cream."""
    x, y = _xy(n)
    u, v = (x * 2) % 1.0, y
    # one stepped hook per half tile: a stair rising, a hook turning back
    step = np.floor(u * 4) / 4
    hook = (v > 0.2 + step * 0.5) & (v < 0.35 + step * 0.5)
    rise = (np.abs(u - 0.875) < 0.06) & (v > 0.2) & (v < 0.75)
    curl = (u > 0.62) & (u < 0.94) & (np.abs(v - 0.75) < 0.06)
    band = (v < 0.1) | (v > 0.9)
    relief = hook | rise | curl | band
    out = np.where(relief[..., None], _fill(n, C["step_fret"]), _fill(n, (214, 196, 160)))
    out = shade(out, 0.88 + 0.15 * fbm(n, rng, 4, 3))
    return out + speckle(n, rng, 6)[:, :, None]


def serpent_scales(n, rng):
    """Carved stone scales, painted green, rows overlapping like a snake's."""
    x, y = _xy(n)
    row = np.floor(y * 6)
    u = (x * 6 + 0.5 * (row % 2)) % 1.0
    v = (y * 6) % 1.0
    d = np.sqrt((u - 0.5) ** 2 + (v * 0.8) ** 2)
    out = shade(_fill(n, C["serpent_scales"]), 1.15 - 0.6 * np.clip(d, 0, 1))
    out[np.abs(d - 0.5) < 0.05] *= 0.5
    return out + speckle(n, rng, 6)[:, :, None]


def plaza_plaster(n, rng):
    """A plaza's floor of cream lime plaster, worn and patched."""
    out = _tone(n, rng, C["plaza_plaster"], 0.86, 1.06, 4, 5)
    f1, f2, _ = worley(n, 4, rng)
    out[(f2 - f1) < 0.012] *= 0.7
    return out


def causeway(n, rng):
    """A raised road of crushed white limestone, packed hard."""
    return _grains(n, rng, C["causeway"], 24, 1.15, 0.82)


def stair_stone(n, rng):
    """Worn limestone treads, the risers shadowed."""
    _, y = _xy(n)
    out = _tone(n, rng, C["stair_stone"], 0.85, 1.08, 4, 6)
    out[((y * 4) % 1.0) > 0.8] *= 0.62
    return out


def roof_comb(n, rng):
    """A pierced stone lattice: a grid of openings in plaster."""
    x, y = _xy(n)
    hole = (((x * 4) % 1.0) > 0.3) & (((x * 4) % 1.0) < 0.7) & (((y * 3) % 1.0) > 0.25) & (((y * 3) % 1.0) < 0.75)
    out = _tone(n, rng, C["roof_comb"], 0.85, 1.08, 4, 5)
    out[hole] = rgb((40, 34, 30))[0, 0]
    return out


def maize_leaf(n, rng):
    """Long maize leaves: green ribbons with a pale midrib."""
    x, _ = _xy(n)
    f = value_noise_aniso(n, 2, 10, rng)
    out = shade(_fill(n, C["maize_leaf"]), 0.7 + 0.45 * f)
    rib = np.abs(((x * 6) % 1.0) - 0.5) < 0.04
    out[rib] = mix(out[rib], rgb((200, 210, 140))[0, 0], 0.5)
    return out + speckle(n, rng, 5)[:, :, None]


def milpa_soil(n, rng):
    """Dark field soil hoed into mounds, a few green shoots."""
    _, y = _xy(n)
    out = _tone(n, rng, C["milpa_soil"], 0.75, 1.1, 5, 10)
    out = shade(out, 0.8 + 0.3 * (0.5 + 0.5 * np.sin(y * np.pi * 8)))
    f1, _, _ = worley(n, 10, rng)
    out[f1 < 0.04] = rgb((90, 140, 60))[0, 0]
    return out


def cacao_pod(n, rng):
    """Ribbed cacao pods, orange-red going to yellow."""
    x, _ = _xy(n)
    ribs = 0.5 + 0.5 * np.cos(x * np.pi * 12)
    out = shade(_fill(n, C["cacao_pod"]), 0.7 + 0.4 * ribs)
    ripe = fbm(n, rng, 3, 3) > 0.55
    out[ripe] = mix(out[ripe], rgb((220, 170, 50))[0, 0], 0.45)
    return out + speckle(n, rng, 5)[:, :, None]


def ceiba_bark(n, rng):
    """Smooth green-grey silk-cotton bark set with conical spines."""
    out = _tone(n, rng, C["ceiba_bark"], 0.85, 1.1, 3, 5)
    f1, _, _ = worley(n, 9, rng)
    out[f1 < 0.12] = shade(out[f1 < 0.12], 1.25)
    out[f1 < 0.05] *= 0.5
    return out


def squash(n, rng):
    """Orange squash skin with pale stripes."""
    x, _ = _xy(n)
    out = shade(_fill(n, C["squash"]), 0.85 + 0.2 * fbm(n, rng, 3, 3))
    out[((x * 8) % 1.0) < 0.12] = mix(out[((x * 8) % 1.0) < 0.12], rgb((240, 210, 140))[0, 0], 0.5)
    return out + speckle(n, rng, 5)[:, :, None]


def agave_leaf(n, rng):
    """Thick blue-green agave leaves with a waxy bloom and dark edges."""
    x, _ = _xy(n)
    f = value_noise_aniso(n, 2, 6, rng)
    out = shade(_fill(n, C["agave_leaf"]), 0.75 + 0.4 * f)
    out[np.abs(((x * 3) % 1.0) - 0.5) > 0.46] *= 0.55
    return out + speckle(n, rng, 5)[:, :, None]


def quetzal_feather(n, rng):
    """Long iridescent green feathers, a shaft down each."""
    x, y = _xy(n)
    u = (x * 4) % 1.0
    barbs = 0.5 + 0.5 * np.sin((y * 30 + np.abs(u - 0.5) * 12) * np.pi)
    out = shade(_fill(n, C["quetzal_feather"]), 0.7 + 0.45 * barbs)
    sheen = fbm(n, rng, 3, 3) > 0.55
    out[sheen] = mix(out[sheen], rgb((60, 200, 170))[0, 0], 0.4)
    out[np.abs(u - 0.5) < 0.03] = rgb((230, 220, 180))[0, 0]
    return out


def woven_mat(n, rng):
    """A mat of woven reed strips, over and under."""
    x, y = _xy(n)
    cx, cy = np.floor(x * 8), np.floor(y * 8)
    across = ((cx + cy) % 2) == 0
    u, v = (x * 8) % 1.0, (y * 8) % 1.0
    shade_ = np.where(across, 0.75 + 0.35 * np.sin(v * np.pi), 0.75 + 0.35 * np.sin(u * np.pi))
    out = shade(_fill(n, C["woven_mat"]), shade_)
    return out + speckle(n, rng, 6)[:, :, None]


def pottery_painted(n, rng):
    """Burnished red-brown pottery with cream and black painted bands."""
    _, y = _xy(n)
    out = _tone(n, rng, C["pottery_painted"], 0.9, 1.08, 3, 4)
    for lo, hi, c in ((0.15, 0.22, (230, 214, 180)), (0.24, 0.28, (30, 24, 20)), (0.72, 0.76, (30, 24, 20)),
                      (0.78, 0.85, (230, 214, 180))):
        sel = (y > lo) & (y < hi)
        out[sel] = rgb(c)[0, 0]
    x, _ = _xy(n)
    zig = (np.abs(y - 0.5 - 0.12 * (np.abs(((x * 6) % 1.0) - 0.5) * 4 - 1)) < 0.035)
    out[zig] = rgb((30, 24, 20))[0, 0]
    return out


def maize_cob(n, rng):
    """Rows of maize kernels, mostly yellow, some red, blue-black and white."""
    x, y = _xy(n)
    cols, rows = 8, 14
    u, v = (x * cols) % 1.0, (y * rows) % 1.0
    ids = np.floor(x * cols) * 31 + np.floor(y * rows)
    pick = _rand(ids)
    out = _fill(n, C["maize_cob"])
    for lo, c in ((0.8, (180, 50, 40)), (0.9, (50, 44, 70)), (0.96, (236, 228, 200))):
        sel = pick > lo
        out[sel] = rgb(c)[0, 0]
    d = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2)
    out = shade(out, 1.15 - 0.7 * d)
    return out + speckle(n, rng, 4)[:, :, None]


PAINTERS = {k: v for k, v in globals().items() if k in C}
