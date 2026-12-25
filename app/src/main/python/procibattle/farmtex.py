"""Atlas tiles of the farm layout (the farming kit) that no other atlas has.
Paint for machines (deep greens, reds, blues and a cream, sun-faded, with
dust settled low down), a lugged tractor tyre and a rubber track, worked
steel (a harrow disc, a mouldboard scoured bright by soil, sprung tines, an
auger's flights, a combine's sieve), sheets (ribbed grain bin steel, a
milk tank's polish, a polytunnel's film, bale wrap), what farms make
(straw bales from the side and the end, heaps of grain, maize and silage,
slurry), crops (wheat from above and from the side, maize, sunflowers,
rape, beet, cabbage) and ground (ploughed, ridged, drilled, stubble, ley,
mud with wheel ruts, a straw bed, a slatted floor). Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image, u right and v down. Round parts have u running
round them.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, worley
from .urbantex import _fill, _xy

C = atlas.FARM_COLOURS


def _tone(n, rng, colour, low=0.9, high=1.06, period=4, grain=4):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _done(img):
    return np.clip(img, 0, 255)


# --------------------------------------------------------------------------- paint

def _machine(name):
    def paint(n, rng):
        """Machine enamel: lighter where it faces the sky, dust in the low half, a few chips."""
        x, y = _xy(n)
        out = shade(_tone(n, rng, C[name], 0.93, 1.05, 3, 3), 1.07 - 0.13 * y)
        dust = np.clip(fbm(n, rng, 5, 4) - 0.62 + 0.18 * y, 0, 1)
        out = mix(out, rgb((166, 142, 104)), dust * 0.8)
        chip = fbm(n, rng, 14, 3) > 0.79
        out[chip] = out[chip] * 0.55 + 30
        return _done(out)
    paint.__name__ = name
    return paint


farm_green = _machine("farm_green")
farm_red = _machine("farm_red")
farm_blue = _machine("farm_blue")
farm_yellow = _machine("farm_yellow")
farm_cream = _machine("farm_cream")
farm_grey = _machine("farm_grey")


def cab_glass(n, rng):
    """A cab's tinted glass: sky at the top, a slanting glint."""
    x, y = _xy(n)
    out = palette(y, [(0.0, (150, 178, 190)), (0.55, (84, 108, 116)), (1.0, (58, 74, 80))])
    glint = np.abs(x + y * 0.5 - 0.62) < 0.06
    out[glint] = out[glint] * 1.18 + 12
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.04
    out[edge] = (30, 32, 34)
    return _done(out + speckle(n, rng, 3)[:, :, None])


def slow_triangle(n, rng):
    """The orange triangle with a red rim that slow vehicles carry behind."""
    x, y = _xy(n)
    out = _tone(n, rng, (60, 62, 60), 0.95, 1.04, 4, 3)
    d = np.maximum(np.abs(x - 0.5) * 1.8 - (y - 0.1), y - 0.9)
    out[d < 0.0] = (190, 30, 34)
    out[d < -0.16] = (250, 130, 36)
    return _done(out)


# --------------------------------------------------------------------------- tyres and worked steel

def tyre_lug(n, rng):
    """A tractor tyre's crown: slanting bars from each side that meet staggered in the middle."""
    x, y = _xy(n)
    out = _tone(n, rng, C["tyre_lug"], 0.85, 1.05, 6, 5) * 0.5
    d = np.abs(y - 0.5)
    phase = (x * 10 + np.where(y < 0.5, 0.0, 0.5) - d * 1.6) % 1
    bar = (np.abs(phase - 0.5) < 0.2) & (d < 0.47)
    lit = 1.0 + 0.35 * (0.5 - np.abs(phase - 0.5))
    out = np.where(bar[..., None], _fill(n, C["tyre_lug"]) * lit[..., None], out)
    mud = bar & (fbm(n, rng, 8, 3) > 0.62)
    out[mud] = mix(out[mud], rgb((120, 96, 68))[0, 0], 0.45)
    return _done(out + speckle(n, rng, 5)[:, :, None])


def track_belt(n, rng):
    """A rubber crawler track: chevron grousers across it."""
    x, y = _xy(n)
    out = _tone(n, rng, C["track_belt"], 0.85, 1.05, 6, 4) * 0.6
    phase = (x * 8 + np.abs(y - 0.5) * 1.2) % 1
    bar = (np.abs(phase - 0.5) < 0.2) & (np.abs(y - 0.5) < 0.44)
    out[bar] = _fill(n, C["track_belt"])[bar] * 1.15
    return _done(out + speckle(n, rng, 5)[:, :, None])


def disc_steel(n, rng):
    """A harrow's disc: bright rings worn round it, a rusty middle."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5) * 2
    out = _fill(n, C["disc_steel"]) * (0.9 + 0.16 * fbm(n, rng, 4, 3) + 0.05 * np.sin(r * 60))[..., None]
    out = np.where((r < 0.34)[..., None], _fill(n, (120, 84, 60)) * (0.8 + 0.4 * fbm(n, rng, 8, 3))[..., None], out)
    return _done(out)


def share_steel(n, rng):
    """A plough's mouldboard, scoured to a shine along the way the soil turns."""
    x, y = _xy(n)
    streak = fbm(n, rng, 4, 4, stretch=(9, 1))
    out = shade(_fill(n, C["share_steel"]), 0.78 + 0.4 * streak + 0.12 * (1 - y))
    earth = np.clip(fbm(n, rng, 4, 4) - 0.6, 0, 1) * 2.2
    return _done(mix(out, rgb((108, 82, 58)), np.clip(earth, 0, 0.8)) + speckle(n, rng, 4)[:, :, None])


def tine_steel(n, rng):
    """Dark spring steel, rust brown in its pits."""
    out = _tone(n, rng, C["tine_steel"], 0.85, 1.1, 6, 6)
    pit = fbm(n, rng, 10, 4) > 0.58
    out[pit] = mix(out[pit], rgb((122, 78, 52))[0, 0], 0.55)
    return _done(out)


def auger_flight(n, rng):
    """An auger from the side: bright flights winding round a dark core."""
    x, y = _xy(n)
    p = (y * 4 + x) % 1
    out = palette(np.abs(p - 0.5) * 2, [(0.0, (206, 208, 206)), (0.35, (150, 152, 150)), (0.6, (66, 66, 66)),
                                        (1.0, (40, 40, 40))])
    return _done(shade(out, 0.75 + 0.45 * np.sin(np.pi * x)) + speckle(n, rng, 4)[:, :, None])


def sieve_plate(n, rng):
    """Punched steel: rows of round holes."""
    x, y = _xy(n)
    row = np.floor(y * 12)
    d = np.hypot((x * 12 + 0.5 * (row % 2)) % 1 - 0.5, (y * 12) % 1 - 0.5)
    out = _tone(n, rng, C["sieve_plate"], 0.92, 1.06, 5, 4)
    out[d < 0.3] = (46, 44, 42)
    return _done(out)


# --------------------------------------------------------------------------- sheets

def bin_ribbed(n, rng):
    """A grain bin's wall: ribs lying round it, bolts where the sheets lap."""
    x, y = _xy(n)
    rib = np.cos(y * 2 * np.pi * 8)
    out = shade(_tone(n, rng, C["bin_ribbed"], 0.94, 1.05, 3, 3), 0.92 + 0.14 * rib)
    seam = np.abs(x - 0.5) < 0.012
    out[seam] *= 0.72
    bolt = (np.hypot(((x - 0.5) * 16) % 1 - 0.5, (y * 8) % 1 - 0.5) < 0.22) & (np.abs(x - 0.5) < 0.09)
    out[bolt] = (108, 110, 112)
    return _done(out)


def milk_steel(n, rng):
    """Dairy stainless: a soft polish, a weld line."""
    x, y = _xy(n)
    out = shade(_fill(n, C["milk_steel"]), 0.9 + 0.14 * np.exp(-((y - 0.3) / 0.2) ** 2) + 0.06 * fbm(n, rng, 3, 3))
    out[np.abs(y - 0.8) < 0.008] *= 0.86
    return _done(out + speckle(n, rng, 2)[:, :, None])


def poly_film(n, rng):
    """A polytunnel's film: milky, with folds between the hoops and green showing through low down."""
    x, y = _xy(n)
    fold = fbm(n, rng, 5, 4, stretch=(1, 6))
    out = shade(_fill(n, C["poly_film"]), 0.9 + 0.16 * fold)
    return _done(mix(out, rgb((150, 184, 140)), np.clip(y * 0.45 + 0.3 * (fbm(n, rng, 4, 3) - 0.5), 0, 0.4)))


def bale_wrap(n, rng):
    """Stretch wrap round a silage bale: a pale green film in shining bands."""
    x, y = _xy(n)
    band = (y * 9 + 0.15 * fbm(n, rng, 3, 2)) % 1
    base = _tone(n, rng, C["bale_wrap"], 0.95, 1.05, 3, 2)
    return _done(shade(base, 0.9 + 0.2 * np.exp(-((band - 0.4) / 0.16) ** 2)))


def shade_net(n, rng):
    """Green shade netting on wires."""
    x, y = _xy(n)
    k = 0.8 + 0.2 * (((x * 40) % 1 < 0.5) ^ ((y * 40) % 1 < 0.5))
    return _done(shade(_tone(n, rng, C["shade_net"], 0.9, 1.08, 4, 5), k))


# --------------------------------------------------------------------------- produce

def _straws(n, rng, colour, lie=(10, 1), low=0.7, high=1.2):
    out = shade(_fill(n, colour), low + (high - low) * fbm(n, rng, 6, 5, stretch=lie))
    bright = fbm(n, rng, 10, 3, stretch=lie) > 0.62
    out[bright] = out[bright] * 1.1 + 8
    return out + speckle(n, rng, 14)[:, :, None]


def straw_side(n, rng):
    """A bale's side: straw lying along it, two strings."""
    x, y = _xy(n)
    out = _straws(n, rng, C["straw_side"])
    for g in (0.3, 0.7):
        out[np.abs(y - g) < 0.014] = (70, 110, 150)
        out[np.abs(y - g - 0.026) < 0.012] *= 0.7
    return _done(out)


def straw_end(n, rng):
    """A round bale's end: straw wound in a spiral."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    a = np.arctan2(y - 0.5, x - 0.5) / (2 * np.pi)
    turn = (r * 18 - a) % 1
    out = _fill(n, C["straw_end"]) * (0.72 + 0.4 * turn * (0.7 + 0.5 * fbm(n, rng, 10, 3)))[..., None]
    return _done(out + speckle(n, rng, 16)[:, :, None])


def _grains(n, rng, colour, cells, dark=0.55):
    f1, f2, ids = worley(n, cells, rng)
    tone = 0.85 + 0.3 * ((ids * 37) % 11) / 11
    out = _fill(n, colour) * (tone * (dark + (1 - dark) * np.clip((f2 - f1) * 3.0, 0, 1)))[..., None]
    return shade(out, 0.88 + 0.22 * fbm(n, rng, 3, 3))


def grain_heap(n, rng):
    """A heap of threshed wheat."""
    return _done(_grains(n, rng, C["grain_heap"], 34))


def maize_heap(n, rng):
    """Shelled maize: fat yellow kernels."""
    return _done(_grains(n, rng, C["maize_heap"], 22))


def root_heap(n, rng):
    """Beet or potatoes, earthy and lumpy."""
    out = _grains(n, rng, C["root_heap"], 9, 0.35)
    earth = fbm(n, rng, 7, 4) > 0.56
    out[earth] = mix(out[earth], rgb((92, 68, 48))[0, 0], 0.6)
    return _done(out)


def silage(n, rng):
    """Chopped maize silage: olive, in short bits."""
    out = _straws(n, rng, C["silage"], (5, 2), 0.6, 1.25)
    return _done(out)


def slurry(n, rng):
    """Slurry in a lagoon: dark, with paler scum in curls."""
    out = _tone(n, rng, C["slurry"], 0.8, 1.1, 4, 4)
    scum = np.abs(fbm(n, rng, 4, 4) - 0.5) < 0.03
    out[scum] = mix(out[scum], rgb((128, 112, 84))[0, 0], 0.6)
    return _done(out)


# --------------------------------------------------------------------------- crops

def wheat_top(n, rng):
    """Ripe wheat from above: ears in a thick nap, bowed one way."""
    f1, _, ids = worley(n, 26, rng)
    out = _straws(n, rng, C["wheat_top"], (2, 9), 0.72, 1.15)
    ear = f1 < 0.24
    out[ear] = np.array(C["wheat_top"], float) * (1.05 + 0.12 * ((ids[ear] * 7) % 5) / 5)[:, None] + 14
    return _done(out)


def wheat_side(n, rng):
    """Standing wheat from the side: stalks, ears along the top third."""
    x, y = _xy(n)
    out = shade(palette(y, [(0.0, (232, 200, 112)), (0.35, (214, 178, 90)), (1.0, (150, 124, 64))]),
                0.6 + 0.7 * fbm(n, rng, 8, 4, stretch=(1, 4)) * (0.7 + 0.6 * fbm(n, rng, 12, 2, stretch=(1, 4))))
    ear = (y < 0.38) & (np.abs(((x * 22 + np.floor(y * 9) * 0.37) % 1) - 0.5) < 0.2)
    out[ear] = out[ear] * 1.12 + 14
    return _done(out + speckle(n, rng, 10)[:, :, None])


def green_corn(n, rng):
    """A young cereal crop: upright blades, close together."""
    x, y = _xy(n)
    blades = fbm(n, rng, 6, 4, stretch=(1, 8))
    out = shade(_fill(n, C["green_corn"]), 0.55 + 0.8 * blades)
    return _done(shade(out, 1.1 - 0.35 * y) + speckle(n, rng, 8)[:, :, None])


def corn_blade(n, rng):
    """A maize leaf: long veins and a pale midrib (along u)."""
    x, y = _xy(n)
    out = shade(_fill(n, C["corn_blade"]), 0.85 + 0.25 * fbm(n, rng, 5, 4, stretch=(10, 1)) + 0.05 * np.sin(y * 90))
    out[np.abs(y - 0.5) < 0.035] = (176, 196, 120)
    return _done(out)


def corn_kernels_row(n, rng):
    """A cob in its kernels: rows of them, tight."""
    x, y = _xy(n)
    d = np.maximum(np.abs((x * 12) % 1 - 0.5), np.abs((y * 16) % 1 - 0.5))
    out = _fill(n, C["corn_kernels_row"]) * (1.1 - 0.9 * np.clip(d - 0.3, 0, 1) * 2)[..., None]
    return _done(shade(out, 0.92 + 0.14 * fbm(n, rng, 6, 3)))


def sunflower(n, rng):
    """A sunflower's face: a ring of petals round a dark seedy middle, leaf green behind."""
    x, y = _xy(n)
    r, a = np.hypot(x - 0.5, y - 0.5) * 2, np.arctan2(y - 0.5, x - 0.5)
    out = _tone(n, rng, (74, 112, 48), 0.8, 1.1, 5, 6)
    for k, turn, tone in ((0.98, 0.0, 0.88), (0.86, 0.5, 1.0)):
        petal = r < k * (0.72 + 0.28 * np.abs(np.cos((a * 9) + turn * np.pi)))
        out[petal] = np.array(C["sunflower"], float) * tone
        out[petal] *= (0.82 + 0.25 * r[petal])[:, None]
    seed = r < 0.46
    dots = ((r * 14 + a * 5 / np.pi) % 1 < 0.5) ^ ((r * 14 - a * 5 / np.pi) % 1 < 0.5)
    out[seed] = (74, 46, 26)
    out[seed & dots] = (112, 74, 38)
    return _done(out)


def rape_bloom(n, rng):
    """Oilseed rape in flower: yellow heads crowding over green."""
    f1, _, ids = worley(n, 24, rng)
    out = _tone(n, rng, (104, 128, 50), 0.75, 1.1, 5, 8)
    head = f1 < 0.36
    out[head] = np.array(C["rape_bloom"], float) * (0.92 + 0.14 * ((ids[head] * 5) % 7) / 7)[:, None]
    return _done(out)


def _leafy(n, rng, colour, cells, rib=(190, 206, 170)):
    f1, f2, ids = worley(n, cells, rng)
    out = _fill(n, colour) * (0.72 + 0.5 * ((ids * 31) % 13) / 13)[..., None]
    out = shade(out, 0.6 + 0.55 * np.clip((f2 - f1) * 2.4, 0, 1))
    vein = f1 < 0.07
    out[vein] = rib
    return shade(out, 0.88 + 0.2 * fbm(n, rng, 4, 3)) + speckle(n, rng, 6)[:, :, None]


def beet_leaf(n, rng):
    """Beet tops: glossy leaves with red ribs."""
    return _done(_leafy(n, rng, C["beet_leaf"], 8, (166, 60, 76)))


def cabbage_crop(n, rng):
    """A cabbage's outer leaves: blue-green, pale ribs."""
    return _done(_leafy(n, rng, C["cabbage_crop"], 5))


def vine_leaf(n, rng):
    """A row of vines or hops: small leaves, light between them."""
    out = _leafy(n, rng, C["vine_leaf"], 16, (120, 150, 80))
    gap = fbm(n, rng, 9, 3) > 0.66
    out[gap] *= 0.45
    return _done(out)


# --------------------------------------------------------------------------- ground

def soil_ploughed(n, rng):
    """Fresh ploughing: slices turned over in lines along u, shining where the board pressed them."""
    x, y = _xy(n)
    p = (y * 6 + 0.12 * fbm(n, rng, 6, 3)) % 1
    out = shade(_tone(n, rng, C["soil_ploughed"], 0.8, 1.12, 8, 8), 0.62 + 0.62 * np.sin(np.pi * p) ** 0.7)
    clod = fbm(n, rng, 16, 3) > 0.64
    out[clod] = out[clod] * 1.2 + 6
    return _done(out)


def soil_ridged(n, rng):
    """Potato ridges, rounded and even, along u."""
    x, y = _xy(n)
    ridge = 0.5 - 0.5 * np.cos(y * 2 * np.pi * 3)
    return _done(shade(_tone(n, rng, C["soil_ridged"], 0.85, 1.1, 10, 9), 0.6 + 0.5 * ridge))


def soil_drilled(n, rng):
    """A seedbed after the drill: fine tilth with thin lines, the first green in them."""
    x, y = _xy(n)
    out = _tone(n, rng, C["soil_drilled"], 0.86, 1.08, 12, 9)
    line = np.abs((y * 12) % 1 - 0.5) < 0.1
    out[line] *= 0.78
    shoot = line & (rng.random((n, n)) > 0.55)
    out[shoot] = (118, 150, 66)
    return _done(out)


def stubble(n, rng):
    """After the combine: rows of cut straw over dry soil."""
    x, y = _xy(n)
    out = _tone(n, rng, (150, 122, 82), 0.8, 1.1, 8, 10)
    row = np.abs((y * 10) % 1 - 0.5) < 0.26
    cut = row & (rng.random((n, n)) > 0.35)
    out[cut] = np.array(C["stubble"], float) * (0.8 + 0.4 * rng.random(int(cut.sum())))[:, None]
    chaff = rng.random((n, n)) > 0.93
    out[chaff] = (228, 204, 142)
    return _done(out)


def ley_grass(n, rng):
    """A mown ley: short thick grass in lighter and darker stripes."""
    x, y = _xy(n)
    out = shade(_fill(n, C["ley_grass"]), 0.72 + 0.5 * fbm(n, rng, 14, 4, stretch=(1, 2)))
    clover = fbm(n, rng, 9, 3) > 0.7
    out[clover] = out[clover] * 0.85 + rgb((40, 60, 40))[0, 0] * 0.3
    return _done(out + speckle(n, rng, 8)[:, :, None])


def yard_mud(n, rng):
    """A yard after rain: packed mud, bar marks of tyres, a wet gleam."""
    x, y = _xy(n)
    out = _tone(n, rng, C["yard_mud"], 0.78, 1.1, 5, 7)
    for c in (0.28, 0.72):
        rut = np.abs(y - c + 0.03 * np.sin(x * 2 * np.pi)) < 0.1
        out[rut] *= 0.82
        out[rut & (((x * 12 + np.abs(y - c) * 8) % 1) < 0.4)] *= 0.8
    wet = fbm(n, rng, 4, 4) > 0.64
    out[wet] = mix(out[wet], rgb((140, 142, 140))[0, 0], 0.3)
    return _done(out)


def straw_bed(n, rng):
    """Loose straw on a barn floor, lying every way."""
    a = _straws(n, rng, C["straw_bed"], (1, 9))
    b = _straws(n, rng, C["straw_bed"], (9, 1))
    return _done(np.where((fbm(n, rng, 5, 3) > 0.5)[..., None], a, b))


def slat_floor(n, rng):
    """A slatted concrete floor: gaps across it."""
    x, y = _xy(n)
    out = _tone(n, rng, C["slat_floor"], 0.85, 1.06, 5, 6)
    out[np.abs((y * 8) % 1 - 0.5) < 0.12] = (40, 38, 34)
    return _done(out)


def cow_mat(n, rng):
    """A cow mat: black rubber with raised studs."""
    x, y = _xy(n)
    d = np.hypot((x * 14) % 1 - 0.5, (y * 14) % 1 - 0.5)
    return _done(shade(_tone(n, rng, C["cow_mat"], 0.9, 1.08, 4, 4), 0.9 + 0.45 * (d < 0.28)))


def puddle(n, rng):
    """Standing water on mud: brown at its bed, the sky lying on it."""
    sky = fbm(n, rng, 3, 3, stretch=(1, 2))
    out = mix(_fill(n, (88, 78, 62)), rgb((150, 164, 170)), np.clip(sky * 1.5 - 0.3, 0, 1) * 0.75)
    return _done(out + speckle(n, rng, 2)[:, :, None])


PAINTERS = {k: v for k, v in globals().items() if k in C}
