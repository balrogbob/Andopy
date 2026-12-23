"""Atlas tiles of the upland layout (the grassland kit and the mountain kit)
that no other atlas has: golden savanna grass, green-gold prairie grass,
red earth, termite-mound clay, acacia bark and its flat sprays of small
leaves, pale baobab bark, ribbed succulent green, thorn scrub, seed heads, a
mix of wildflowers in grass, aloe, thistle heads, a muddy waterhole, daub
walls and a thorn-branch kraal; the coats of the grassland animals (bold
stripes, a patchwork of brown blocks, a dark-barred grey, a tawny back over
a pale belly, wrinkled grey hide, a shaggy dark coat, a mane and a spotted
coat); and for the mountains granite, dark granite, limestone, banded cliff
strata, scree, slate, alpine turf, old crusted snow, crevassed blue glacier
ice, pine bark, larch and juniper sprays, flowering alpine meadow, deep blue
and white star-shaped flowers, heather, pink cushion plants, tussock grass,
wooden shingles, dark hut timbers, dry-stone walling and a painted trail
mark; and the coats of the mountain animals. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). The kits lay their models' UVs on
face by face, so these are patterns that repeat, not pictures.
"""

import numpy as np

from . import atlas
from .naturetex import _foliage, _furrows
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .urbantex import _fill, _xy

C = atlas.UPLAND_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _blades(n, rng, colour, tips=(230, 210, 150), count=26, dark=0.55):
    """Grass seen from the side and above: streaks of blades along v, pale at their tips."""
    _, y = _xy(n)
    f = value_noise_aniso(n, 2, count, rng)
    out = shade(_fill(n, colour), 0.65 + 0.6 * f + 0.1 * fbm(n, rng, 3, 3))
    out[f < 0.28] *= dark
    tip = (f > 0.72) & (((y * 3 + f * 2) % 1.0) < 0.25)
    out[tip] = mix(out[tip], rgb(tips)[0, 0], 0.5)
    return out + speckle(n, rng, 8)[:, :, None]


def _dots(out, n, rng, colours, cells=9, size=0.16):
    """Scatter flower heads: a dot of one of colours in some of the cells of a cell pattern."""
    f1, _, ids = worley(n, cells, rng)
    pick = _rand(ids.astype(float))
    for k, c in enumerate(colours):
        lo, hi = k / len(colours), (k + 1) / len(colours)
        sel = (f1 < size) & (pick >= lo) & (pick < hi) & (_rand(ids.astype(float) + 7.0) > 0.35)
        out[sel] = mix(out[sel], rgb(c)[0, 0], 0.85)
    return out


def _stones(n, rng, colour, cells=7, mortar=None, gap=0.06):
    """Rounded stones packed together; the gaps dark (or `mortar`)."""
    f1, f2, ids = worley(n, cells, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, colour), (0.78 + 0.35 * tone) * (1.15 - 0.4 * np.clip(f1, 0, 1)))
    gaps = (f2 - f1) < gap
    out[gaps] = rgb(mortar)[0, 0] if mortar else out[gaps] * 0.35
    return out + speckle(n, rng, 6)[:, :, None]


def _hair(n, rng, colour, length=3, lanes=30, low=0.6):
    """Fur or a shaggy coat: fine strands lying along v."""
    f = value_noise_aniso(n, lanes, length, rng)
    out = shade(_fill(n, colour), low + (1.25 - low) * f + 0.12 * fbm(n, rng, 3, 3))
    return out + speckle(n, rng, 6)[:, :, None]


# --------------------------------------------------------------------------- grassland

def savanna_grass(n, rng):
    """Tall golden grass, the seed tips paler."""
    return _blades(n, rng, C["savanna_grass"], (240, 226, 170))


def prairie_grass(n, rng):
    """Green grass going gold, thick and even."""
    out = _blades(n, rng, C["prairie_grass"], (214, 196, 120), 32, 0.82)
    out = shade(out, 0.9 + 0.2 * fbm(n, rng, 3, 3))
    gold = fbm(n, rng, 3, 3) > 0.58
    out[gold] = mix(out[gold], rgb((190, 170, 90))[0, 0], 0.35)
    return out


def red_earth(n, rng):
    """Bare red soil with darker scuffs and a few pebbles."""
    out = _tone(n, rng, C["red_earth"], 0.8, 1.12, 5, 8)
    f1, _, _ = worley(n, 14, rng)
    out[f1 < 0.06] = mix(out[f1 < 0.06], rgb((120, 110, 100))[0, 0], 0.6)
    return out


def termite_clay(n, rng):
    """Baked mound clay: lumpy, with fine channels and a dark pore here and there."""
    f1, f2, _ = worley(n, 11, rng)
    out = shade(_fill(n, C["termite_clay"]), 0.8 + 0.3 * np.clip(f1 * 2, 0, 1) + 0.1 * fbm(n, rng, 4, 3))
    out[(f2 - f1) < 0.03] *= 0.7
    f3, _, _ = worley(n, 5, rng)
    out[f3 < 0.04] = rgb((50, 34, 26))[0, 0]
    return out + speckle(n, rng, 10)[:, :, None]


def acacia_bark(n, rng):
    """Rough grey-brown bark in short broken ridges."""
    out = _furrows(n, rng, C["acacia_bark"], 0.55, 20)
    f1, f2, _ = worley(n, 8, rng)
    out[(f2 - f1) < 0.025] *= 0.6
    return out


def acacia_leaf(n, rng):
    """Flat sprays of tiny leaves: fine light dots on a dark ground, open in places."""
    out = _foliage(n, rng, C["acacia_leaf"], 20, (170, 190, 100))
    holes = fbm(n, rng, 6, 3) > 0.7
    out[holes] *= 0.4
    return out


def baobab_bark(n, rng):
    """Smooth pinkish-grey bark, folded and banded."""
    x, y = _xy(n)
    out = _tone(n, rng, C["baobab_bark"], 0.85, 1.1, 3, 4)
    fold = np.abs(((x * 5 + 0.4 * fbm(n, rng, 3, 3)) % 1.0) - 0.5) < 0.05
    out[fold] *= 0.75
    band = np.abs(((y * 4 + 0.2 * fbm(n, rng, 2, 3)) % 1.0) - 0.5) < 0.02
    out[band] *= 0.85
    return out


def euphorbia(n, rng):
    """Ribbed succulent green, the ribs pale, a row of thorns down each."""
    x, y = _xy(n)
    fx = (x * 6) % 1.0
    out = shade(_fill(n, C["euphorbia"]), 0.75 + 0.45 * np.sin(fx * np.pi) + 0.08 * fbm(n, rng, 3, 3))
    rib = np.abs(fx - 0.5) < 0.04
    out[rib] = mix(out[rib], rgb((170, 190, 130))[0, 0], 0.6)
    thorn = rib & (((y * 14) % 1.0) < 0.15)
    out[thorn] = rgb((60, 40, 30))[0, 0]
    return out


def thorn_scrub(n, rng):
    """Tangled grey twigs with a few dull leaves and pale thorns."""
    f = value_noise_aniso(n, 14, 14, rng)
    g = value_noise_aniso(n, 3, 18, rng)
    out = shade(_fill(n, C["thorn_scrub"]), 0.4 + 0.3 * fbm(n, rng, 4, 3))
    twig = (np.abs(f - 0.5) < 0.05) | (np.abs(g - 0.5) < 0.04)
    out[twig] = rgb((150, 136, 110))[0, 0]
    leaf = fbm(n, rng, 7, 3) > 0.66
    out[leaf] = mix(out[leaf], rgb((110, 120, 70))[0, 0], 0.7)
    out = _dots(out, n, rng, [(230, 222, 200)], 18, 0.05)
    return out + speckle(n, rng, 6)[:, :, None]


def seed_heads(n, rng):
    """Feathery seed heads of tall grass, pale against darker stems."""
    out = _blades(n, rng, C["seed_heads"], (246, 236, 200), 22, 0.65)
    f1, _, _ = worley(n, 12, rng)
    out[f1 < 0.12] = mix(out[f1 < 0.12], rgb((250, 244, 220))[0, 0], 0.5)
    return out


def wildflower_mix(n, rng):
    """Grass dotted with yellow, white, purple and orange flowers."""
    out = _blades(n, rng, C["wildflower_mix"], (200, 200, 130), 28)
    return _dots(out, n, rng, [(240, 210, 60), (240, 240, 236), (150, 90, 190), (230, 130, 50)], 10, 0.14)


def aloe(n, rng):
    """Thick blue-green leaf with pale flecks and toothed edges."""
    x, y = _xy(n)
    fx = (x * 3) % 1.0 - 0.5
    out = shade(_fill(n, C["aloe"]), 0.85 + 0.3 * np.cos(fx * np.pi) + 0.08 * fbm(n, rng, 3, 3))
    f1, _, _ = worley(n, 16, rng)
    out[f1 < 0.07] = mix(out[f1 < 0.07], rgb((220, 230, 210))[0, 0], 0.6)
    tooth = (np.abs(fx) > 0.45) & (((y * 12) % 1.0) < 0.3)
    out[tooth] = rgb((150, 90, 60))[0, 0]
    return out


def thistle(n, rng):
    """Spiky purple flower heads over a spiny green cup."""
    _, y = _xy(n)
    f1, f2, _ = worley(n, 6, rng)
    out = shade(_fill(n, C["thistle"]), 0.75 + 0.4 * np.clip(1 - f1 * 2, 0, 1))
    spine = value_noise_aniso(n, 40, 2, rng) > 0.7
    out[spine] = mix(out[spine], rgb((220, 180, 230))[0, 0], 0.5)
    cup = ((y * 2) % 1.0) > 0.6
    out[cup] = shade(_fill(n, (90, 120, 70)), 0.7 + 0.4 * value_noise_aniso(n, 20, 3, rng))[cup]
    out[(f2 - f1) < 0.03] *= 0.6
    return out + speckle(n, rng, 6)[:, :, None]


def waterhole(n, rng):
    """Brown-green standing water: a pale sky sheen, ripple rings, mud showing at the shallows."""
    x, y = _xy(n)
    out = _tone(n, rng, C["waterhole"], 0.8, 1.1, 3, 3)
    sky = fbm(n, rng, 2, 3)
    out = mix(out, rgb((150, 170, 170))[0, 0], np.clip(sky - 0.45, 0, 1)[:, :, None] * 0.6)
    f1, _, _ = worley(n, 4, rng)
    ring = np.abs(np.sin(f1 * 40)) > 0.94
    out[ring] = mix(out[ring], rgb((190, 200, 190))[0, 0], 0.35)
    mud = fbm(n, rng, 5, 3) > 0.7
    out[mud] = mix(out[mud], rgb((120, 96, 66))[0, 0], 0.5)
    return out


def daub(n, rng):
    """Mud plaster smoothed by hand, with finger swirls and a few cracks."""
    x, y = _xy(n)
    out = _tone(n, rng, C["daub"], 0.86, 1.1, 4, 6)
    swirl = np.abs(np.sin((x * 9 + np.sin(y * 12) * 0.4) * np.pi + fbm(n, rng, 3, 3) * 3)) > 0.93
    out[swirl] *= 0.9
    f1, f2, _ = worley(n, 5, rng)
    out[((f2 - f1) < 0.012) & (fbm(n, rng, 4, 3) > 0.55)] *= 0.6
    return out


def kraal_thorn(n, rng):
    """A fence of cut thorn branches: a dense criss-cross of grey sticks."""
    out = _fill(n, (60, 48, 36)) + 0.0
    for k in range(4):
        f = value_noise_aniso(n, 3 + k * 3, 10 + k * 4, rng) if k % 2 else value_noise_aniso(n, 10 + k * 4, 3 + k, rng)
        stick = np.abs(f - 0.5) < 0.05
        out[stick] = shade(_fill(n, C["kraal_thorn"]), 0.85 + 0.35 * fbm(n, rng, 4, 3))[stick]
    out = _dots(out, n, rng, [(220, 210, 190)], 22, 0.04)
    return out + speckle(n, rng, 6)[:, :, None]


# --------------------------------------------------------------------------- grassland coats

def coat_zebra(n, rng):
    """Bold black stripes on white, wavering and forking."""
    x, y = _xy(n)
    w = np.sin((x * 7 + 0.5 * np.sin(y * 6) + 0.5 * fbm(n, rng, 3, 3)) * np.pi * 2)
    out = _hair(n, rng, C["coat_zebra"], 3, 30, 0.85)
    out[w > 0.15] = _hair(n, rng, (30, 28, 30), 3, 30, 0.8)[w > 0.15]
    return out


def coat_giraffe(n, rng):
    """Brown blocks with ragged edges, parted by a net of cream lines."""
    f1, f2, ids = worley(n, 6, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, (150, 90, 44)), 0.8 + 0.3 * tone + 0.1 * fbm(n, rng, 5, 3))
    net = (f2 - f1) < 0.09 + 0.04 * fbm(n, rng, 6, 3)
    out[net] = shade(_fill(n, C["coat_giraffe"]), 1.0 + 0.1 * fbm(n, rng, 4, 3))[net]
    return out + speckle(n, rng, 4)[:, :, None]


def coat_wildebeest(n, rng):
    """Blue-grey hair with darker bars down the shoulders."""
    x, _ = _xy(n)
    out = _hair(n, rng, C["coat_wildebeest"], 3, 26)
    bar = np.abs(np.sin((x * 6 + 0.3 * fbm(n, rng, 3, 3)) * np.pi)) > 0.88
    out[bar] *= 0.6
    return out


def coat_antelope(n, rng):
    """A short tawny coat, darker along the back, a faint dark flank stripe."""
    _, y = _xy(n)
    out = _hair(n, rng, C["coat_antelope"], 4, 34, 0.8)
    out *= (1.05 - 0.2 * np.clip(0.35 - y, 0, 1))[:, :, None]
    stripe = np.abs(y - (0.7 + 0.03 * fbm(n, rng, 3, 3))) < 0.025
    out[stripe] *= 0.6
    return out


def hide_elephant(n, rng):
    """Thick grey hide: a mesh of wrinkles over slow folds."""
    f1, f2, _ = worley(n, 18, rng)
    _, y = _xy(n)
    out = _tone(n, rng, C["hide_elephant"], 0.82, 1.08, 3, 4)
    out[(f2 - f1) < 0.05] *= 0.72
    fold = np.abs(((y * 6 + 0.3 * fbm(n, rng, 3, 3)) % 1.0) - 0.5) < 0.04
    out[fold] *= 0.75
    return out


def coat_bison(n, rng):
    """Long shaggy dark-brown hair, woolly clumps lighter at their tips."""
    out = _hair(n, rng, C["coat_bison"], 2, 18, 0.5)
    f1, _, _ = worley(n, 9, rng)
    clump = f1 < 0.25
    out[clump] = mix(out[clump], rgb((130, 96, 64))[0, 0], 0.3)
    return out


def mane_lion(n, rng):
    """A thick mane: long locks, dark at the roots, gold at the ends."""
    _, y = _xy(n)
    out = _hair(n, rng, C["mane_lion"], 1, 22, 0.45)
    ends = ((y * 2 + value_noise_aniso(n, 22, 1, rng)) % 1.0) > 0.7
    out[ends] = mix(out[ends], rgb((210, 160, 90))[0, 0], 0.4)
    return out


def coat_hyena(n, rng):
    """Rough sandy coat with dark round spots."""
    f1, _, _ = worley(n, 9, rng)
    out = _hair(n, rng, C["coat_hyena"], 3, 30, 0.7)
    spot = f1 < 0.18 + 0.04 * fbm(n, rng, 5, 3)
    out[spot] = _hair(n, rng, (70, 54, 40), 3, 30, 0.8)[spot]
    return out


# --------------------------------------------------------------------------- mountain rock and ice

def granite(n, rng):
    """Speckled granite: grey with black, white and pink grains."""
    out = _tone(n, rng, C["granite"], 0.85, 1.1, 4, 4)
    for c, k, sz in (((30, 30, 32), 30, 0.12), ((236, 232, 226), 26, 0.1), ((190, 150, 140), 20, 0.1)):
        f1, _, _ = worley(n, k, rng)
        out[f1 < sz] = mix(out[f1 < sz], rgb(c)[0, 0], 0.7)
    f1, f2, _ = worley(n, 3, rng)
    out[(f2 - f1) < 0.015] *= 0.55                                        # a joint or two
    return out


def granite_dark(n, rng):
    """Dark weathered granite, streaked with water stains."""
    out = granite(n, rng)
    out = shade(out, 0.62)
    streak = value_noise_aniso(n, 26, 2, rng) < 0.25
    out[streak] *= 0.75
    return out


def limestone(n, rng):
    """Pale limestone: soft blotches, fine pits and a few cracks."""
    out = _tone(n, rng, C["limestone"], 0.88, 1.08, 5, 4)
    f1, _, _ = worley(n, 24, rng)
    out[f1 < 0.05] *= 0.75
    f1, f2, _ = worley(n, 4, rng)
    out[(f2 - f1) < 0.012] *= 0.6
    return out


def strata(n, rng):
    """Banded cliff rock: layers of different stones lying along u, wavering and cracked across."""
    x, y = _xy(n)
    t = y * 5 + 0.25 * fbm(n, rng, 3, 3) + 0.05 * np.sin(x * 9)
    band = np.floor(t)
    tone = _rand(band + 3.0)
    out = shade(_fill(n, C["strata"]), 0.7 + 0.45 * tone + 0.08 * fbm(n, rng, 6, 3))
    out[(t % 1.0) < 0.06] *= 0.55
    crack = (np.abs(((x * 7 + band * 0.37) % 1.0) - 0.5) < 0.015)
    out[crack] *= 0.6
    return out + speckle(n, rng, 6)[:, :, None]


def scree(n, rng):
    """Loose broken stones of every size."""
    out = _stones(n, rng, C["scree"], 12, None, 0.05)
    small = _stones(n, rng, C["scree"], 26, None, 0.08)
    mask = fbm(n, rng, 3, 3) > 0.5
    out[mask] = small[mask]
    return out


def slate(n, rng):
    """Dark slate in thin plates, their edges catching the light."""
    x, y = _xy(n)
    t = y * 9 + 0.15 * fbm(n, rng, 3, 3)
    out = shade(_fill(n, C["slate"]), 0.8 + 0.25 * _rand(np.floor(t) + 1.0) + 0.08 * fbm(n, rng, 5, 3))
    out[(t % 1.0) < 0.07] = mix(out[(t % 1.0) < 0.07], rgb((150, 156, 166))[0, 0], 0.5)
    return out + speckle(n, rng, 4)[:, :, None]


def alpine_turf(n, rng):
    """Short tough mountain grass with stones showing through."""
    out = _blades(n, rng, C["alpine_turf"], (170, 190, 110), 40, 0.6)
    f1, _, _ = worley(n, 8, rng)
    stone = f1 < 0.09
    out[stone] = shade(_fill(n, (150, 146, 140)), 0.9 + 0.2 * fbm(n, rng, 5, 3))[stone]
    return out


def firn(n, rng):
    """Old crusted snow: blue-white, wind-scalloped, glittering."""
    x, y = _xy(n)
    f1, _, _ = worley(n, 7, rng)
    out = shade(_fill(n, C["firn"]), 0.9 + 0.12 * np.clip(f1 * 2, 0, 1) + 0.05 * fbm(n, rng, 4, 3))
    sun = np.abs(np.sin((y * 8 + x * 2 + 0.3 * fbm(n, rng, 3, 3)) * np.pi)) > 0.94
    out[sun] = mix(out[sun], rgb((190, 210, 236))[0, 0], 0.4)
    out += (speckle(n, rng, 30)[:, :, None] > 25) * 20.0
    return out


def glacier(n, rng):
    """Blue glacier ice: deep cracks across it, white crust in the gaps."""
    x, y = _xy(n)
    out = _tone(n, rng, C["glacier"], 0.8, 1.15, 3, 3)
    crev = np.abs(((y * 4 + 0.35 * fbm(n, rng, 3, 3) + 0.1 * np.sin(x * 7)) % 1.0) - 0.5) < 0.05
    out[crev] = rgb((40, 90, 140))[0, 0]
    crust = fbm(n, rng, 5, 3) > 0.62
    out[crust & ~crev] = mix(out[crust & ~crev], rgb((240, 246, 250))[0, 0], 0.6)
    return out


# --------------------------------------------------------------------------- mountain plants

def pine_bark(n, rng):
    """Red-brown pine bark broken into flaking plates."""
    f1, f2, ids = worley(n, 9, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, C["pine_bark"]), 0.8 + 0.35 * tone)
    out[(f2 - f1) < 0.06] = rgb((40, 28, 22))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def larch_needles(n, rng):
    """Soft tufts of bright needles."""
    out = _foliage(n, rng, C["larch_needles"], 16, (200, 210, 110))
    tufts = value_noise_aniso(n, 30, 6, rng) > 0.7
    out[tufts] = mix(out[tufts], rgb((210, 214, 120))[0, 0], 0.3)
    return out


def juniper(n, rng):
    """Dense blue-green scale leaves with dusty blue berries."""
    out = _foliage(n, rng, C["juniper"], 18, (110, 140, 120))
    return _dots(out, n, rng, [(110, 130, 170)], 16, 0.08)


def alpine_flowers(n, rng):
    """A mountain meadow: short turf full of small yellow, blue, white and pink flowers."""
    out = _blades(n, rng, C["alpine_flowers"], (170, 190, 110), 36)
    return _dots(out, n, rng, [(240, 214, 50), (60, 90, 220), (246, 246, 240), (230, 130, 180)], 12, 0.12)


def gentian(n, rng):
    """Deep blue trumpet flowers, a pale throat in each."""
    f1, f2, _ = worley(n, 6, rng)
    out = shade(_fill(n, C["gentian"]), 0.7 + 0.5 * np.clip(1 - f1 * 1.8, 0, 1))
    out[f1 < 0.08] = rgb((220, 230, 200))[0, 0]
    out[(f2 - f1) < 0.03] *= 0.5
    return out + speckle(n, rng, 4)[:, :, None]


def star_flower(n, rng):
    """Woolly white star-shaped flowers with yellow hearts."""
    x, y = _xy(n)
    f1, _, ids = worley(n, 5, rng)
    out = shade(_fill(n, (110, 130, 90)), 0.8 + 0.2 * fbm(n, rng, 4, 3))
    ang = np.arctan2(y - 0.5, x - 0.5)
    star = f1 < 0.28 * (0.6 + 0.4 * np.cos(ang * 5 + _rand(ids.astype(float)) * 6))
    out[star] = shade(_fill(n, C["star_flower"]), 0.9 + 0.15 * fbm(n, rng, 6, 3))[star]
    out[f1 < 0.06] = rgb((230, 190, 60))[0, 0]
    return out + speckle(n, rng, 4)[:, :, None]


def heather(n, rng):
    """Low wiry heather in purple bloom."""
    out = _foliage(n, rng, (70, 80, 60), 22)
    bloom = fbm(n, rng, 6, 3) > 0.42
    out[bloom] = _foliage(n, rng, C["heather"], 30, (200, 130, 180))[bloom]
    return out


def cushion_plant(n, rng):
    """A tight cushion of tiny leaves studded with pink flowers."""
    f1, _, _ = worley(n, 26, rng)
    out = shade(_fill(n, (80, 110, 60)), 0.8 + 0.3 * np.clip(f1 * 3, 0, 1))
    return _dots(out, n, rng, [C["cushion_plant"]], 14, 0.12)


def tussock(n, rng):
    """Pale tufted grass, dead blades lying over the live ones."""
    out = _blades(n, rng, C["tussock"], (220, 210, 170), 20, 0.5)
    dead = value_noise_aniso(n, 4, 20, rng) > 0.68
    out[dead] = mix(out[dead], rgb((200, 186, 150))[0, 0], 0.5)
    return out


# --------------------------------------------------------------------------- mountain building

def shingles(n, rng):
    """Split-wood shingles in staggered rows, silvered and curling at the ends."""
    x, y = _xy(n)
    row = np.floor(y * 8)
    col = np.floor(x * 6 + (row % 2) * 0.5)
    tone = _rand(row * 13.0 + col)
    out = shade(_fill(n, C["shingles"]), 0.72 + 0.4 * tone)
    grain = value_noise_aniso(n, 26, 2, rng)
    out *= (0.85 + 0.25 * grain)[:, :, None]
    out[((y * 8) % 1.0) > 0.88] *= 0.45
    out[np.abs(((x * 6 + (row % 2) * 0.5) % 1.0)) < 0.04] *= 0.6
    return out + speckle(n, rng, 6)[:, :, None]


def hut_timber(n, rng):
    """Squared dark logs stacked along u, the joints chinked with moss."""
    _, y = _xy(n)
    t = y * 4
    out = shade(_fill(n, C["hut_timber"]), 0.8 + 0.3 * value_noise_aniso(n, 2, 24, rng) + 0.1 * _rand(np.floor(t)))
    chink = (t % 1.0) > 0.9
    out[chink] = shade(_fill(n, (120, 120, 80)), 0.8 + 0.3 * fbm(n, rng, 6, 3))[chink]
    out[(t % 1.0) < 0.04] *= 0.6
    return out + speckle(n, rng, 6)[:, :, None]


def drystone(n, rng):
    """Flat field stones laid without mortar in rough courses."""
    x, y = _xy(n)
    t = y * 6 + 0.15 * fbm(n, rng, 3, 3)
    row = np.floor(t)
    col = np.floor(x * (3 + (row % 3)) + _rand(row) * 3)
    tone = _rand(row * 7.0 + col)
    out = shade(_fill(n, C["drystone"]), 0.7 + 0.45 * tone + 0.08 * fbm(n, rng, 6, 3))
    out[(t % 1.0) < 0.12] *= 0.35
    out[((x * (3 + (row % 3)) + _rand(row) * 3) % 1.0) < 0.04] *= 0.4
    lich = fbm(n, rng, 7, 3) > 0.7
    out[lich] = mix(out[lich], rgb((190, 190, 120))[0, 0], 0.4)
    return out + speckle(n, rng, 6)[:, :, None]


def trail_marker(n, rng):
    """A trail blaze painted on rock: an upright red bar edged in white, over grey stone."""
    x, y = _xy(n)
    out = _tone(n, rng, (150, 148, 144), 0.85, 1.1, 5, 6)
    band = (np.abs(x - 0.5) < 0.24) & (np.abs(y - 0.5) < 0.42)
    out[band] = rgb((240, 240, 236))[0, 0]
    mid = (np.abs(x - 0.5) < 0.16) & (np.abs(y - 0.5) < 0.34)
    out[mid] = rgb(C["trail_marker"])[0, 0]
    worn = fbm(n, rng, 6, 3) > 0.68
    out[worn & band] = mix(out[worn & band], rgb((150, 148, 144))[0, 0], 0.6)
    return out + speckle(n, rng, 6)[:, :, None]


# --------------------------------------------------------------------------- mountain coats

def coat_goat(n, rng):
    """A long shaggy white coat, yellowed in places."""
    out = _hair(n, rng, C["coat_goat"], 2, 26, 0.75)
    stain = fbm(n, rng, 3, 3) > 0.6
    out[stain] = mix(out[stain], rgb((220, 206, 170))[0, 0], 0.4)
    return out


def coat_yak(n, rng):
    """Very long dark hair hanging in curtains."""
    return _hair(n, rng, C["coat_yak"], 1, 20, 0.45)


def coat_ibex(n, rng):
    """Short grey-brown coat, darker down the spine and legs."""
    x, _ = _xy(n)
    out = _hair(n, rng, C["coat_ibex"], 4, 36, 0.7)
    out[np.abs(x - 0.5) < 0.06] *= 0.7
    return out


def coat_marmot(n, rng):
    """Thick grizzled brown fur, the guard hairs tipped pale."""
    out = _hair(n, rng, C["coat_marmot"], 3, 30, 0.65)
    tips = value_noise_aniso(n, 40, 3, rng) > 0.75
    out[tips] = mix(out[tips], rgb((220, 200, 160))[0, 0], 0.5)
    return out


def coat_snow_leopard(n, rng):
    """Pale grey fur with open dark rosettes and spots."""
    f1, _, ids = worley(n, 7, rng)
    out = _hair(n, rng, C["coat_snow_leopard"], 3, 30, 0.8)
    ring = (f1 > 0.13) & (f1 < 0.2 + 0.03 * fbm(n, rng, 5, 3)) & (_rand(ids.astype(float)) > 0.25)
    out[ring] = rgb((60, 60, 64))[0, 0]
    f2, _, _ = worley(n, 16, rng)
    out[(f2 < 0.08) & ~ring] *= 0.45
    return out


def feather_eagle(n, rng):
    """Dark brown feathers, each edged paler, overlapping like tiles."""
    x, y = _xy(n)
    row = np.floor(y * 7)
    fx = (x * 5 + (row % 2) * 0.5) % 1.0
    fy = (y * 7) % 1.0
    d = np.hypot(fx - 0.5, (fy - 0.15) * 0.9)
    out = shade(_fill(n, C["feather_eagle"]), 0.85 + 0.25 * value_noise_aniso(n, 20, 3, rng))
    out[(d > 0.42) & (d < 0.5)] = mix(out[(d > 0.42) & (d < 0.5)], rgb((180, 150, 110))[0, 0], 0.5)
    out[np.abs(fx - 0.5) < 0.03] *= 0.75
    return out + speckle(n, rng, 4)[:, :, None]


PAINTERS = {k: v for k, v in globals().items() if k in C}
