"""Atlas tiles of the pagoda layout (the East Asian-inspired temple, garden
and village kit) that no other atlas has: grey, green-glazed and ochre-
glazed roof tiles in curved rows, red and black lacquer, pale cypress
timber, beams painted in bands of green, blue and red (a geometric pattern,
no writing), paper screens in a wooden grid, a wooden lattice, white plaster,
a dressed stone plinth, cast bronze with a green patina, a glowing paper
lantern and a straw mat; raked gravel, garden moss, stepping stones, lotus
leaves and flowers, red and gold maple leaves, banded cherry bark, cloud-
pruned pine, azalea, bamboo leaves, a flooded rice paddy, rows of tea
bushes and fallen petals; and a deer's spotted coat, a macaque's grey-brown
fur and pink face, a red panda's rusty coat and a crane's white feathers.
Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down).
"""

import numpy as np

from . import atlas
from .naturetex import _foliage
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .uplandtex import _hair
from .urbantex import _fill, _xy

C = atlas.PAGODA_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _roof(n, rng, colour, glaze=0.0):
    """Rows of half-round tiles running down the roof (v), each row ending in a round cap."""
    x, y = _xy(n)
    u = (x * 6) % 1.0
    ridge = np.sin(u * np.pi)                                            # a round tile catching the light on top
    gap = u < 0.12
    out = shade(_fill(n, colour), 0.55 + 0.6 * ridge + 0.08 * fbm(n, rng, 4, 3))
    out[gap] *= 0.55
    course = ((y * 4) % 1.0) > 0.9                                      # the overlap of one tile on the next
    out[course] *= 0.75
    if glaze:
        hi = ridge > 0.92
        out[hi] = mix(out[hi], rgb((250, 250, 240))[0, 0], glaze)
    return out + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- roofs, timber and walls

def tile_grey(n, rng):
    """Unglazed grey roof tiles in curved rows."""
    return _roof(n, rng, C["tile_grey"])


def tile_green(n, rng):
    """Green-glazed roof tiles with a glassy highlight."""
    return _roof(n, rng, C["tile_green"], 0.35)


def tile_ochre(n, rng):
    """Golden ochre glazed roof tiles."""
    return _roof(n, rng, C["tile_ochre"], 0.4)


def lacquer_red(n, rng):
    """Glossy red lacquer, worn a little darker in streaks."""
    f = value_noise_aniso(n, 2, 14, rng)
    out = shade(_fill(n, C["lacquer_red"]), 0.85 + 0.25 * f)
    sheen = fbm(n, rng, 3, 3) > 0.7
    out[sheen] = mix(out[sheen], rgb((230, 120, 100))[0, 0], 0.25)
    return out + speckle(n, rng, 3)[:, :, None]


def lacquer_black(n, rng):
    """Deep black lacquer with a soft sheen."""
    f = value_noise_aniso(n, 2, 14, rng)
    out = shade(_fill(n, C["lacquer_black"]), 0.85 + 0.4 * f)
    sheen = fbm(n, rng, 3, 3) > 0.72
    out[sheen] = mix(out[sheen], rgb((90, 86, 90))[0, 0], 0.35)
    return out + speckle(n, rng, 2)[:, :, None]


def cypress_wood(n, rng):
    """Pale, fine, straight-grained timber."""
    f = value_noise_aniso(n, 40, 2, rng)
    out = shade(_fill(n, C["cypress_wood"]), 0.82 + 0.25 * f + 0.06 * fbm(n, rng, 3, 3))
    return out + speckle(n, rng, 3)[:, :, None]


def painted_beam(n, rng):
    """A beam end painted in bands: green and blue with red and white edging and a row of lozenges."""
    x, y = _xy(n)
    out = _fill(n, C["painted_beam"])
    for lo, hi, c in ((0.0, 0.08, (170, 40, 32)), (0.08, 0.12, (236, 230, 212)), (0.12, 0.3, (40, 80, 140)),
                      (0.7, 0.88, (40, 80, 140)), (0.88, 0.92, (236, 230, 212)), (0.92, 1.0, (170, 40, 32))):
        out[(y >= lo) & (y < hi)] = rgb(c)[0, 0]
    u = (x * 4) % 1.0
    lozenge = (np.abs(u - 0.5) + np.abs(y - 0.5) * 1.6) < 0.28
    out[lozenge] = rgb((220, 170, 50))[0, 0]
    inner = (np.abs(u - 0.5) + np.abs(y - 0.5) * 1.6) < 0.12
    out[inner] = rgb((170, 40, 32))[0, 0]
    out = shade(out, 0.9 + 0.12 * fbm(n, rng, 4, 3))
    return out + speckle(n, rng, 4)[:, :, None]


def paper_screen(n, rng):
    """Translucent paper panes in a fine wooden grid."""
    x, y = _xy(n)
    out = _tone(n, rng, C["paper_screen"], 0.95, 1.04, 5, 3)
    bars = (((x * 4) % 1.0) < 0.07) | (((y * 6) % 1.0) < 0.06)
    out[bars] = rgb((130, 90, 56))[0, 0]
    frame = (x < 0.04) | (x > 0.96) | (y < 0.04) | (y > 0.96)
    out[frame] = rgb((100, 64, 40))[0, 0]
    return out


def lattice(n, rng):
    """A wooden lattice of crossing laths, dark between."""
    x, y = _xy(n)
    a, b = ((x + y) * 5) % 1.0, ((x - y) * 5) % 1.0
    lath = (a < 0.2) | (b < 0.2)
    out = np.where(lath[..., None], shade(_fill(n, C["lattice"]), 0.9 + 0.2 * fbm(n, rng, 4, 3)),
                   _fill(n, (36, 26, 22)))
    return out + speckle(n, rng, 4)[:, :, None]


def plaster_white(n, rng):
    """Smooth white lime plaster, faintly stained low down."""
    _, y = _xy(n)
    out = _tone(n, rng, C["plaster_white"], 0.92, 1.03, 3, 3)
    stain = (fbm(n, rng, 5, 3) * y) > 0.45
    out[stain] = mix(out[stain], rgb((190, 184, 168))[0, 0], 0.4)
    return out


def stone_base(n, rng):
    """Dressed grey granite blocks for a plinth."""
    x, y = _xy(n)
    row = np.floor(y * 3)
    joint = (((y * 3) % 1.0) < 0.05) | ((((x * 2) + row * 0.5) % 1.0) < 0.03)
    out = shade(_fill(n, C["stone_base"]), 0.85 + 0.2 * fbm(n, rng, 6, 3)) + speckle(n, rng, 14)[:, :, None]
    out[joint] *= 0.6
    return out


def cast_bronze(n, rng):
    """Dark cast bronze turned green and blue-green, warmer where hands rub it."""
    f = fbm(n, rng, 4, 4)
    out = mix(_fill(n, C["cast_bronze"]), _fill(n, (120, 170, 140)), np.clip((f - 0.5) * 2.0, 0, 1)[..., None])
    rub = fbm(n, rng, 3, 3) > 0.72
    out[rub] = mix(out[rub], rgb((150, 110, 60))[0, 0], 0.6)
    return out + speckle(n, rng, 6)[:, :, None]


def lantern_paper(n, rng):
    """A paper lantern lit from within: warm glow, brighter at the middle, ribs across it."""
    x, y = _xy(n)
    out = shade(_fill(n, C["lantern_paper"]), 0.85 + 0.25 * np.sin(x * np.pi) + 0.05 * fbm(n, rng, 4, 3))
    ribs = ((y * 8) % 1.0) < 0.08
    out[ribs] = mix(out[ribs], rgb((200, 120, 60))[0, 0], 0.6)
    return np.clip(out, 0, 255)


def tatami(n, rng):
    """A woven straw mat with a dark cloth border along two edges."""
    x, y = _xy(n)
    weave = 0.8 + 0.3 * np.sin((x * 48) * np.pi) ** 2
    out = shade(_fill(n, C["tatami"]), weave * (0.92 + 0.1 * fbm(n, rng, 4, 3)))
    border = (y < 0.08) | (y > 0.92)
    out[border] = rgb((40, 50, 40))[0, 0]
    return out + speckle(n, rng, 3)[:, :, None]


# --------------------------------------------------------------------------- gardens and fields

def raked_gravel(n, rng):
    """Fine pale gravel raked into parallel furrows."""
    _, y = _xy(n)
    ridge = 0.5 + 0.5 * np.sin(y * 12 * 2 * np.pi)
    out = shade(_fill(n, C["raked_gravel"]), 0.78 + 0.3 * ridge)
    out += speckle(n, rng, 16)[:, :, None]
    return out


def moss_garden(n, rng):
    """A soft carpet of moss, clumps of brighter green."""
    return _foliage(n, rng, C["moss_garden"], 16, (140, 180, 80))


def stepping_stone(n, rng):
    """A flat grey stone, worn smooth on top, flecked."""
    out = _tone(n, rng, C["stepping_stone"], 0.82, 1.08, 3, 12)
    f1, _, _ = worley(n, 4, rng)
    out[f1 > 0.6] *= 0.85
    return out


def lotus_leaf(n, rng):
    """A broad round leaf with veins running out from the centre."""
    x, y = _xy(n)
    a = np.arctan2(y - 0.5, x - 0.5)
    vein = np.abs(((a / (2 * np.pi)) * 14) % 1.0 - 0.5) < 0.06
    out = shade(_fill(n, C["lotus_leaf"]), 0.85 + 0.2 * fbm(n, rng, 4, 3))
    out[vein] = mix(out[vein], rgb((150, 190, 110))[0, 0], 0.5)
    return out + speckle(n, rng, 4)[:, :, None]


def lotus_flower(n, rng):
    """Pink petals, paler at the base."""
    _, y = _xy(n)
    out = mix(_fill(n, C["lotus_flower"]), _fill(n, (250, 236, 230)), np.clip(y * 1.2 - 0.2, 0, 1)[..., None])
    vein = value_noise_aniso(n, 18, 2, rng) > 0.7
    out[vein] = mix(out[vein], rgb((220, 120, 150))[0, 0], 0.4)
    return out + speckle(n, rng, 3)[:, :, None]


def _leafy(n, rng, colour, light, dark):
    out = _foliage(n, rng, colour, 12, light)
    f1, _, ids = worley(n, 9, rng)
    sel = (f1 < 0.2) & (_rand(ids.astype(float)) > 0.6)
    out[sel] = mix(out[sel], rgb(dark)[0, 0], 0.5)
    return out


def maple_red(n, rng):
    """Autumn maple: clusters of red pointed leaves, some deeper crimson."""
    return _leafy(n, rng, C["maple_red"], (240, 110, 60), (120, 20, 20))


def maple_gold(n, rng):
    """Turning maple: gold and orange leaves."""
    return _leafy(n, rng, C["maple_gold"], (250, 210, 90), (200, 90, 30))


def cherry_bark(n, rng):
    """Smooth dark red-brown bark banded with pale horizontal lenticels."""
    _, y = _xy(n)
    out = _tone(n, rng, C["cherry_bark"], 0.85, 1.1, 3, 5)
    f = value_noise_aniso(n, 30, 3, rng)
    bands = (((y * 9) % 1.0) < 0.06) & (f > 0.4)
    out[bands] = mix(out[bands], rgb((170, 150, 140))[0, 0], 0.6)
    return out


def cloud_pine(n, rng):
    """Dense dark pine needles pruned into pads."""
    return _foliage(n, rng, C["cloud_pine"], 14, (90, 140, 90))


def azalea(n, rng):
    """A bush smothered in magenta-pink flowers over small green leaves."""
    out = _foliage(n, rng, (60, 100, 50), 14)
    f1, _, ids = worley(n, 12, rng)
    sel = (f1 < 0.3) & (_rand(ids.astype(float)) > 0.2)
    out[sel] = mix(out[sel], rgb(C["azalea"])[0, 0], 0.9)
    return out + speckle(n, rng, 5)[:, :, None]


def bamboo_leaf(n, rng):
    """Narrow pointed bamboo leaves in slanting fans, dark between."""
    x, y = _xy(n)
    out = _fill(n, (36, 64, 30))
    for k, a in enumerate((0.6, -0.5, 1.1)):
        ca, sa = np.cos(a), np.sin(a)
        u, v = x * ca + y * sa, -x * sa + y * ca
        lane = (v * 7 + k * 0.33) % 1.0
        along = (u * 3 + np.floor(v * 7) * 0.37) % 1.0
        width = 0.42 * np.sin(along * np.pi)                             # widest mid-leaf, pointed at both ends
        leaf = np.abs(lane - 0.5) < width * 0.5
        tone = 0.75 + 0.35 * along + 0.1 * k
        out[leaf] = (rgb(C["bamboo_leaf"])[0, 0] * tone[leaf][:, None])
    return out + speckle(n, rng, 5)[:, :, None]


def rice_paddy(n, rng):
    """Shallow water reflecting the sky, rows of young green rice standing in it."""
    x, y = _xy(n)
    out = shade(_fill(n, (120, 150, 150)), 0.9 + 0.15 * fbm(n, rng, 3, 3))
    clump = (((x * 6) % 1.0) < 0.35) & (((y * 6) % 1.0) < 0.35)
    blades = value_noise_aniso(n, 2, 30, rng) > 0.35
    out[clump & blades] = rgb(C["rice_paddy"])[0, 0] * 1.2
    out[clump & ~blades] = rgb((80, 130, 60))[0, 0]
    return out + speckle(n, rng, 4)[:, :, None]


def tea_bush(n, rng):
    """Small glossy dark leaves, packed tight as a clipped hedge."""
    return _foliage(n, rng, C["tea_bush"], 22, (120, 170, 80))


def fallen_petals(n, rng):
    """Fallen pale pink petals over earth and moss."""
    out = _tone(n, rng, (110, 100, 70), 0.85, 1.1, 4, 6)
    f1, _, ids = worley(n, 20, rng)
    sel = (f1 < 0.25) & (_rand(ids.astype(float)) > 0.3)
    out[sel] = mix(out[sel], rgb(C["fallen_petals"])[0, 0], 0.9)
    return out


# --------------------------------------------------------------------------- animals

def coat_deer(n, rng):
    """A warm brown summer coat with rows of white spots along the back."""
    out = _hair(n, rng, C["coat_deer"], 3, 32, 0.7)
    f1, _, ids = worley(n, 9, rng)
    spot = (f1 < 0.18) & (_rand(ids.astype(float)) > 0.35)
    out[spot] = mix(out[spot], rgb((240, 230, 210))[0, 0], 0.8)
    return out


def coat_macaque(n, rng):
    """Thick grey-brown fur, paler on the tips."""
    out = _hair(n, rng, C["coat_macaque"], 3, 28, 0.65)
    tips = value_noise_aniso(n, 36, 3, rng) > 0.78
    out[tips] = mix(out[tips], rgb((200, 190, 170))[0, 0], 0.4)
    return out


def face_pink(n, rng):
    """Bare pink skin, a little blotchy."""
    return _tone(n, rng, C["face_pink"], 0.88, 1.08, 3, 4)


def coat_red_panda(n, rng):
    """Rusty red fur, darker below, with pale tips."""
    _, y = _xy(n)
    out = _hair(n, rng, C["coat_red_panda"], 3, 30, 0.7)
    out = shade(out, 1.1 - 0.35 * y)
    return out


def feather_crane(n, rng):
    """White feathers overlapping like tiles, faintly grey at the edges."""
    x, y = _xy(n)
    row = np.floor(y * 7)
    fx = (x * 5 + (row % 2) * 0.5) % 1.0
    fy = (y * 7) % 1.0
    d = np.hypot(fx - 0.5, (fy - 0.15) * 0.9)
    out = shade(_fill(n, C["feather_crane"]), 0.9 + 0.12 * value_noise_aniso(n, 20, 3, rng))
    edge = (d > 0.42) & (d < 0.5)
    out[edge] = mix(out[edge], rgb((170, 170, 176))[0, 0], 0.5)
    return out + speckle(n, rng, 3)[:, :, None]


PAINTERS = {k: v for k, v in globals().items() if k in C}
