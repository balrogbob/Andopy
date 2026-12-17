"""Atlas tiles of the "alien" layout (procibattle.alien's creatures and the
plants, rocks and minerals of prehistoric worlds): scales in eight colours,
banded, spotted and striped skins, hides, bony armour, down and quills,
shells, eyes (amber, green, glossy black, compound), egg shell, fronds and
fern-tree bark, cycads, horsetails, giant leaves, mud, and ores, amber,
sulfur and quartz. Tiles the layout shares (fern, moss, horn, claw, the
first eyes, rock...) are painted by the modules that already have them.
Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image, u right, v down. Skins and leaves run down the tile.
"""

import numpy as np

from . import atlas
from .beasttex import _chitin, _eye, _fur, _hide, _scales
from .folktex import BROW, LINE, MOUTH, _Decal
from .folktex import _eye as _face_eye
from .noise import fbm, mix, palette, rgb, shade, speckle, value_noise_aniso, worley
from .urbantex import _fill, _xy

A = atlas.ALIEN_COLOURS


# --------------------------------------------------------------------------- scales and patterns

def scales_olive(n, rng):
    return _scales(n, rng, A["scales_olive"])


def scales_teal(n, rng):
    return _scales(n, rng, A["scales_teal"])


def scales_ochre(n, rng):
    return _scales(n, rng, A["scales_ochre"], 6)


def scales_rust(n, rng):
    return _scales(n, rng, A["scales_rust"])


def scales_slate(n, rng):
    return _scales(n, rng, A["scales_slate"], 10)


def scales_violet(n, rng):
    return _scales(n, rng, A["scales_violet"])


def scales_sand(n, rng):
    return _scales(n, rng, A["scales_sand"], 10)


def scales_crimson(n, rng):
    return _scales(n, rng, A["scales_crimson"], 6)


def _banded(n, rng, colour, dark, bands=5):
    """Scales crossed by bold bands round the body (across the tile, which runs along it)."""
    img = _scales(n, rng, colour, 10)
    x, y = _xy(n)
    wave = np.sin((y * bands + 0.15 * fbm(n, rng, 3, 3)) * 2 * np.pi)
    band = wave > 0.35
    img[band] = mix(img[band], rgb(dark)[0, 0], 0.75)
    return img


def banded_green(n, rng):
    return _banded(n, rng, A["banded_green"], (30, 40, 26))


def banded_orange(n, rng):
    return _banded(n, rng, A["banded_orange"], (40, 30, 24), 4)


def banded_blue(n, rng):
    return _banded(n, rng, A["banded_blue"], (230, 226, 210), 6)


def _spotted(n, rng, colour, spot, cells=7):
    """Hide with ringed spots: dark rims round a lighter centre."""
    img = _hide(n, rng, colour)
    f1, _, _ = worley(n, cells, rng, 0.8)
    rim = (f1 > 0.12) & (f1 < 0.2)
    inner = f1 <= 0.12
    img[rim] = mix(img[rim], rgb(spot)[0, 0], 0.8)
    img[inner] = mix(img[inner], rgb(spot)[0, 0], 0.35)
    return img


def spotted_tan(n, rng):
    return _spotted(n, rng, A["spotted_tan"], (60, 40, 28))


def spotted_grey(n, rng):
    return _spotted(n, rng, A["spotted_grey"], (40, 42, 46), 9)


def striped_dark(n, rng):
    """Dark hide with pale, wavy stripes across it."""
    img = _hide(n, rng, A["striped_dark"])
    x, y = _xy(n)
    s = np.sin((y * 7 + 0.6 * fbm(n, rng, 2, 3) + 0.2 * np.sin(x * 6.3)) * 2 * np.pi)
    stripe = s > 0.55
    img[stripe] = mix(img[stripe], rgb((190, 170, 120))[0, 0], 0.7)
    return img


# --------------------------------------------------------------------------- hides, armour and bellies

def hide_olive(n, rng):
    return _hide(n, rng, A["hide_olive"])


def hide_brown(n, rng):
    return _hide(n, rng, A["hide_brown"])


def hide_ash(n, rng):
    return _hide(n, rng, A["hide_ash"])


def hide_ochre(n, rng):
    return _hide(n, rng, A["hide_ochre"])


def osteoderm(n, rng):
    """Bony scutes: raised rounded plates set in creased hide."""
    f1, f2, _ = worley(n, 6, rng, 0.7)
    plate = np.clip(1.0 - f1 * 3.2, 0, 1)
    seam = (f2 - f1) < 0.04
    img = shade(_fill(n, A["osteoderm"]), (0.55 + 0.6 * plate) * (0.9 + 0.2 * fbm(n, rng, 6, 3)))
    img[seam] *= 0.45
    return img + speckle(n, rng, 8)[:, :, None]


def _belly(n, rng, colour):
    """Smooth belly scales: wide plates in rows."""
    x, y = _xy(n)
    seg = (y * 9) % 1.0
    img = shade(_fill(n, colour), (0.82 + 0.2 * np.sin(seg * np.pi)) * (0.94 + 0.1 * fbm(n, rng, 4, 3)))
    img[seg > 0.9] *= 0.7
    return img + speckle(n, rng, 5)[:, :, None]


def belly_cream(n, rng):
    return _belly(n, rng, A["belly_cream"])


def belly_pale(n, rng):
    return _belly(n, rng, A["belly_pale"])


# --------------------------------------------------------------------------- down, quills, shells

def down_red(n, rng):
    return _fur(n, rng, A["down_red"], 0.45)


def down_blue(n, rng):
    return _fur(n, rng, A["down_blue"], 0.45)


def down_brown(n, rng):
    return _fur(n, rng, A["down_brown"], 0.5)


def quills(n, rng):
    """Long stiff quills down the tile, banded dark and pale."""
    x, y = _xy(n)
    streak = value_noise_aniso(n, 4, 40, rng)
    band = np.sin(y * 18 + streak * 4) > 0.2
    img = shade(_fill(n, A["quills"]), 0.6 + 0.7 * streak)
    img[band] = mix(img[band], rgb((214, 200, 170))[0, 0], 0.55)
    return img + speckle(n, rng, 6)[:, :, None]


def chitin_green(n, rng):
    img = _chitin(n, rng, A["chitin_green"])
    sheen = fbm(n, rng, 2, 2)  # an oily shimmer toward blue
    return mix(img, rgb((60, 90, 180)), (sheen * 0.35)[..., None])


def chitin_amber(n, rng):
    return _chitin(n, rng, A["chitin_amber"])


def chitin_blue(n, rng):
    return _chitin(n, rng, A["chitin_blue"])


def chitin_dark(n, rng):
    return _chitin(n, rng, A["chitin_dark"], marks=(200, 170, 40))


def membrane_pale(n, rng):
    x, y = _xy(n)
    veins = np.abs(np.sin((x * 3 + 0.4 * fbm(n, rng, 2, 3)) * np.pi)) < 0.05
    img = shade(_fill(n, A["membrane_pale"]), 0.85 + 0.3 * fbm(n, rng, 5, 4))
    img[veins] = mix(img[veins], rgb((150, 60, 60))[0, 0], 0.5)
    return img + speckle(n, rng, 5)[:, :, None]


# --------------------------------------------------------------------------- eyes and eggs

def eye_amber(n, rng):
    return _eye(n, rng, A["eye_amber"])


def eye_green(n, rng):
    return _eye(n, rng, A["eye_green"], slit=False)


def eye_black(n, rng):
    """A glossy black eye with a bright highlight."""
    x, y = _xy(n)
    r = np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2)
    out = palette(np.clip(r * 2, 0, 1), [(0.0, (34, 34, 44)), (0.85, A["eye_black"]), (1.0, (6, 6, 8))])
    shine = (x - 0.34) ** 2 + (y - 0.34) ** 2 < 0.01
    out[shine] = rgb((250, 250, 255))[0, 0]
    return out


def eye_compound(n, rng):
    """A bug's compound eye: a honeycomb of small facets with a sheen."""
    f1, f2, _ = worley(n, 14, rng, 0.25)
    facet = np.clip(1.0 - f1 * 6.0, 0, 1)
    img = shade(_fill(n, A["eye_compound"]), 0.55 + 0.7 * facet)
    img[(f2 - f1) < 0.02] *= 0.35
    x, y = _xy(n)
    sheen = np.exp(-((x - 0.35) ** 2 + (y - 0.3) ** 2) / 0.03)
    return mix(img, rgb((200, 230, 210)), (sheen * 0.6)[..., None])


def egg_shell(n, rng):
    """A pale, speckled egg shell."""
    img = shade(_fill(n, A["egg_shell"]), 0.92 + 0.1 * fbm(n, rng, 4, 3))
    dots = worley(n, 18, rng)[0] < 0.035
    img[dots] = mix(img[dots], rgb((120, 90, 60))[0, 0], 0.7)
    return img


# --------------------------------------------------------------------------- plants

def frond_dark(n, rng):
    """A dark fern frond: leaflets either side of a rib running down the tile."""
    x, y = _xy(n)
    leaflet = np.abs(np.sin((y * 14 + np.abs(x - 0.5) * 3) * np.pi))
    rib = np.abs(x - 0.5) < 0.025
    img = shade(_fill(n, A["frond_dark"]), (0.55 + 0.55 * leaflet) * (0.9 + 0.2 * fbm(n, rng, 4, 3)))
    img[rib] = mix(img[rib], rgb((140, 150, 80))[0, 0], 0.6)
    return img + speckle(n, rng, 5)[:, :, None]


def cycad_trunk(n, rng):
    """A cycad's stout trunk: a diamond lattice of old leaf bases."""
    x, y = _xy(n)
    a = (x * 6 + y * 8) % 1.0
    b = (x * 6 - y * 8) % 1.0
    ridge = np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b))
    img = shade(_fill(n, A["cycad_trunk"]), (0.5 + 1.4 * ridge) * (0.9 + 0.2 * fbm(n, rng, 4, 3)))
    return img + speckle(n, rng, 8)[:, :, None]


def cycad_leaf(n, rng):
    """Stiff, glossy leaflets in a comb down the tile."""
    x, y = _xy(n)
    comb = (np.abs(np.sin(y * 24 * np.pi)) ** 0.5)
    img = shade(_fill(n, A["cycad_leaf"]), (0.5 + 0.6 * comb) * (0.9 + 0.2 * fbm(n, rng, 3, 3)))
    img[np.abs(x - 0.5) < 0.03] *= 0.75
    return img + speckle(n, rng, 4)[:, :, None]


def treefern_bark(n, rng):
    """A tree fern's trunk: shaggy, matted root fibre."""
    fib = value_noise_aniso(n, 5, 50, rng)
    img = shade(_fill(n, A["treefern_bark"]), 0.55 + 0.75 * fib)
    return img + speckle(n, rng, 10)[:, :, None]


def scale_bark(n, rng):
    """Scale-tree bark: diamond leaf scars in tight spiral rows."""
    x, y = _xy(n)
    row = np.floor(y * 12)
    lx = (x * 8 + 0.5 * (row % 2)) % 1.0 - 0.5
    ly = (y * 12) % 1.0 - 0.5
    d = np.abs(lx) + np.abs(ly) * 0.8
    scar = d < 0.18
    img = shade(_fill(n, A["scale_bark"]), (0.65 + 0.5 * np.clip(0.5 - d, 0, 1)) * (0.9 + 0.2 * fbm(n, rng, 4, 3)))
    img[scar] *= 0.6
    return img + speckle(n, rng, 6)[:, :, None]


def horsetail(n, rng):
    """Jointed green stems: ridges down the tile, dark rings at the joints."""
    x, y = _xy(n)
    ridge = 0.8 + 0.2 * np.sin(x * 40)
    img = shade(_fill(n, A["horsetail"]), ridge * (0.9 + 0.15 * fbm(n, rng, 3, 3)))
    joint = (y * 5) % 1.0 > 0.93
    img[joint] = mix(img[joint], rgb((40, 40, 30))[0, 0], 0.7)
    return img + speckle(n, rng, 4)[:, :, None]


def giant_leaf(n, rng):
    """A broad leaf: a midrib down the tile and veins branching off it."""
    x, y = _xy(n)
    vein = np.abs(np.sin((y * 6 - np.abs(x - 0.5) * 2.5) * np.pi)) < 0.06
    img = shade(_fill(n, A["giant_leaf"]), 0.85 + 0.25 * fbm(n, rng, 4, 4))
    img[vein] = mix(img[vein], rgb((150, 190, 100))[0, 0], 0.4)
    img[np.abs(x - 0.5) < 0.03] = mix(img[np.abs(x - 0.5) < 0.03], rgb((170, 200, 110))[0, 0], 0.6)
    return img + speckle(n, rng, 4)[:, :, None]


def mud(n, rng):
    """Wet mud: dark, with glossy puddles and cracks."""
    t = fbm(n, rng, 5, 5)
    img = shade(_fill(n, A["mud"]), 0.7 + 0.5 * t)
    wet = fbm(n, rng, 3, 3) > 0.62
    img[wet] = mix(img[wet], rgb((140, 130, 120))[0, 0], 0.3)
    f1, f2, _ = worley(n, 8, rng)
    img[(f2 - f1) < 0.02] *= 0.6
    return img + speckle(n, rng, 8)[:, :, None]


# --------------------------------------------------------------------------- minerals

def _ore(n, rng, host, vein, width=0.05, glint=0.0):
    """Rock crossed by veins of a mineral (veins along the cracks between cells)."""
    t = fbm(n, rng, 4, 5)
    img = shade(_fill(n, host), 0.7 + 0.5 * t)
    f1, f2, _ = worley(n, 5, rng)
    v = (f2 - f1) < width * (0.6 + fbm(n, rng, 3, 2))
    img[v] = shade(_fill(n, vein), 0.8 + 0.4 * fbm(n, rng, 8, 2))[v]
    if glint:
        sparks = speckle(n, rng, 1.0) > 0.9
        img[v & sparks] = rgb((255, 250, 220))[0, 0]
    return img + speckle(n, rng, 8)[:, :, None]


def ore_iron(n, rng):
    return _ore(n, rng, (90, 80, 76), A["ore_iron"], 0.08)


def ore_copper(n, rng):
    return _ore(n, rng, (96, 90, 84), A["ore_copper"], 0.07)


def ore_gold(n, rng):
    return _ore(n, rng, (200, 196, 186), A["ore_gold"], 0.04, glint=1.0)


def amber(n, rng):
    """Clear amber: warm, glossy, with a few dark specks caught inside."""
    t = fbm(n, rng, 3, 4)
    out = palette(t, [(0.0, (150, 70, 10)), (0.5, A["amber"]), (1.0, (255, 210, 110))])
    specks = worley(n, 12, rng)[0] < 0.025
    out[specks] = rgb((60, 30, 10))[0, 0]
    return out


def sulfur(n, rng):
    """Crusted sulfur: bright yellow crystals over pale rock."""
    f1, _, _ = worley(n, 12, rng)
    img = shade(_fill(n, A["sulfur"]), 0.7 + 0.5 * np.clip(1 - f1 * 4, 0, 1))
    pale = fbm(n, rng, 3, 3) > 0.65
    img[pale] = mix(img[pale], rgb((200, 196, 170))[0, 0], 0.6)
    return img + speckle(n, rng, 8)[:, :, None]


def quartz(n, rng):
    """Milky quartz: facets with a pale sheen."""
    f1, f2, _ = worley(n, 6, rng, 0.6)
    img = shade(_fill(n, A["quartz"]), 0.75 + 0.3 * np.clip(f1 * 3, 0, 1))
    img[(f2 - f1) < 0.03] *= 0.8
    return img + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- furrian folk

def fur_red(n, rng):
    return _fur(n, rng, A["fur_red"])


def fur_cream(n, rng):
    return _fur(n, rng, A["fur_cream"], 0.4)


def fur_brown(n, rng):
    return _fur(n, rng, A["fur_brown"], 0.7)


def fur_sand(n, rng):
    return _fur(n, rng, A["fur_sand"], 0.45)


def fur_tabby(n, rng):
    """Fur with dark stripes wrapping round the body (across the tile)."""
    img = _fur(n, rng, A["fur_tabby"])
    x, y = _xy(n)
    wave = np.sin((y * 6 + 0.25 * fbm(n, rng, 3, 3) + 0.08 * np.sin(x * 2 * np.pi)) * 2 * np.pi)
    stripe = wave > 0.45
    img[stripe] = shade(img[stripe], 0.4)
    return img


def fur_spotted(n, rng):
    """Golden fur with broken dark rosettes."""
    img = _fur(n, rng, A["fur_spotted"], 0.45)
    f1, _, _ = worley(n, 6, rng, 0.9)
    broken = fbm(n, rng, 12, 2) > 0.42
    rim = (f1 > 0.1) & (f1 < 0.17) & broken
    img[rim] = shade(img[rim], 0.25)
    img[f1 <= 0.1] = shade(img[f1 <= 0.1], 0.8)
    return img


def fur_brindle(n, rng):
    """Brown fur streaked with fine, wavy dark stripes."""
    img = _fur(n, rng, A["fur_brindle"])
    streak = value_noise_aniso(n, 14, 2, rng) > 0.58
    img[streak] = shade(img[streak], 0.5)
    return img


def fur_patched(n, rng):
    """Pale fur with large dark patches (piebald)."""
    img = _fur(n, rng, A["fur_patched"], 0.35)
    dark = _fur(n, rng, (70, 52, 40), 0.7)
    patch = fbm(n, rng, 2, 4) > 0.56
    img[patch] = dark[patch]
    return img


def cloth_woven(n, rng):
    """Hand-woven cloth: bands of zigzags and stripes in three dyes."""
    x, y = _xy(n)
    base = rgb(A["cloth_woven"])[0, 0]
    img = _fill(n, A["cloth_woven"])
    band = (y * 4) % 1.0
    zig = np.abs(((x * 8 + band * 2) % 1.0) - 0.5) * 2
    img[(band > 0.35) & (band < 0.65) & (np.abs(zig - (band - 0.35) / 0.3) < 0.25)] = rgb((230, 200, 120))[0, 0]
    img[(band < 0.08) | (band > 0.92)] = rgb((40, 50, 70))[0, 0]
    img[(band > 0.15) & (band < 0.2)] = mix(base, rgb((230, 220, 200))[0, 0], 0.7)
    weave = 0.9 + 0.1 * np.sin(x * n * np.pi) * np.sin(y * n * np.pi)
    return shade(img, weave) + speckle(n, rng, 6)[:, :, None]


def beads(n, rng):
    """Strings of round beads in turquoise, red, cream and black."""
    x, y = _xy(n)
    rows, per = 8, 8
    cy, cx = (y * rows) % 1.0 - 0.5, (x * per + (np.floor(y * rows) % 2) * 0.5) % 1.0 - 0.5
    d = np.sqrt(cx * cx + cy * cy)
    pick = (np.floor(x * per + (np.floor(y * rows) % 2) * 0.5) * 7 + np.floor(y * rows) * 3).astype(int) % 4
    cols = np.array([A["beads"], (170, 50, 40), (230, 220, 190), (30, 30, 34)], float) / 255.0
    img = cols[pick]
    img = shade(img, np.clip(1.15 - d * 1.4, 0.3, 1.2))
    img[d > 0.45] = rgb((90, 70, 50))[0, 0]
    return img + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- later eras: uniforms, armour, energy

def _twill(n, rng, colour, contrast=0.08):
    """Woven uniform cloth: fine diagonal ribs, a little mottling."""
    x, y = _xy(n)
    rib = np.sin((x + y) * n * 0.5 * np.pi)
    img = shade(_fill(n, colour), 0.92 + contrast * rib + 0.08 * fbm(n, rng, 4, 3))
    return img + speckle(n, rng, 5)[:, :, None]


def uniform_khaki(n, rng):
    return _twill(n, rng, A["uniform_khaki"])


def uniform_navy(n, rng):
    return _twill(n, rng, A["uniform_navy"], 0.12)


def uniform_grey(n, rng):
    return _twill(n, rng, A["uniform_grey"])


def kevlar(n, rng):
    """Heavy woven armour cloth: a coarse basket weave."""
    x, y = _xy(n)
    k = 10
    cell = (np.floor(x * k) + np.floor(y * k)) % 2
    along = np.where(cell > 0, np.sin(x * k * np.pi * 2), np.sin(y * k * np.pi * 2))
    img = shade(_fill(n, A["kevlar"]), 0.85 + 0.12 * along)
    return img + speckle(n, rng, 6)[:, :, None]


def _suit(n, rng, colour, seams=True):
    """A pressure suit's smooth fabric with quilted seams."""
    x, y = _xy(n)
    img = shade(_fill(n, colour), 0.9 + 0.1 * fbm(n, rng, 3, 3))
    if seams:
        seam = ((y * 4) % 1.0 < 0.04) | ((x * 2) % 1.0 < 0.03)
        img[seam] = shade(img[seam], 0.7)
    return img + speckle(n, rng, 3)[:, :, None]


def suit_white(n, rng):
    return _suit(n, rng, A["suit_white"])


def suit_orange(n, rng):
    return _suit(n, rng, A["suit_orange"])


def _armour(n, rng, colour):
    """Moulded armour plates: smooth, edged with dark seams, a sheen across the top."""
    x, y = _xy(n)
    f1, f2, _ = worley(n, 3, rng, 0.2)
    edge = (f2 - f1) < 0.03
    img = shade(_fill(n, colour), 0.88 + 0.22 * (1 - y) * 0.6 + 0.05 * fbm(n, rng, 3, 2))
    img[edge] = shade(img[edge], 0.45)
    return img + speckle(n, rng, 2)[:, :, None]


def armour_white(n, rng):
    return _armour(n, rng, A["armour_white"])


def armour_black(n, rng):
    return _armour(n, rng, A["armour_black"])


def armour_red(n, rng):
    return _armour(n, rng, A["armour_red"])


def armour_blue(n, rng):
    return _armour(n, rng, A["armour_blue"])


def panel_tech(n, rng):
    """Machined panels: a grid of plates, rivets, vents and a few lit strips."""
    x, y = _xy(n)
    img = shade(_fill(n, A["panel_tech"]), 0.9 + 0.08 * fbm(n, rng, 3, 2))
    gx, gy = (x * 4) % 1.0, (y * 4) % 1.0
    img[(gx < 0.03) | (gy < 0.03)] = rgb((60, 64, 70))[0, 0]
    rivet = ((np.abs(gx - 0.1) < 0.03) | (np.abs(gx - 0.9) < 0.03)) & ((np.abs(gy - 0.1) < 0.03) |
                                                                    (np.abs(gy - 0.9) < 0.03))
    img[rivet] = rgb((200, 204, 210))[0, 0]
    vent = (np.floor(x * 4) % 3 == 1) & (np.floor(y * 4) % 2 == 0) & ((gy * 8) % 1.0 < 0.4) & (gx > 0.2) & (gx < 0.8)
    img[vent] = rgb((40, 42, 46))[0, 0]
    lit = ((np.floor(x * 4) % 3 == 2) & (np.floor(y * 4) % 2 == 1) & (np.abs(gy - 0.5) < 0.05)
           & (gx > 0.15) & (gx < 0.85))
    img[lit] = rgb((120, 220, 255))[0, 0]
    return img


def _energy(n, rng, colour):
    """Glowing energy: a bright core with brighter streaks (draw unlit)."""
    x, y = _xy(n)
    streak = value_noise_aniso(n, 3, 20, rng)
    img = _fill(n, colour) * (0.8 + 0.3 * streak[:, :, None])
    return np.clip(mix(img, np.full(3, 255.0), np.clip(streak - 0.6, 0, 1)[:, :, None] * 1.6), 0, 255)


def energy_blue(n, rng):
    return _energy(n, rng, A["energy_blue"])


def energy_red(n, rng):
    return _energy(n, rng, A["energy_red"])


def energy_green(n, rng):
    return _energy(n, rng, A["energy_green"])


def energy_violet(n, rng):
    return _energy(n, rng, A["energy_violet"])


def helmet_glass(n, rng):
    """A tinted helmet dome: dark glass with a bright reflection across the top."""
    x, y = _xy(n)
    img = shade(_fill(n, A["helmet_glass"]), 0.7 + 0.4 * (1 - y))
    glint = (np.abs(y - 0.25 - 0.1 * np.sin(x * 3)) < 0.04) & (x > 0.2) & (x < 0.7)
    img[glint] = mix(img[glint], np.full(3, 255.0), 0.7)
    return img


# --------------------------------------------------------------------------- horror worlds

def _flesh(n, rng, colour, wet=0.35):
    """Bare muscle: fibres running down the tile, darker clefts, wet highlights."""
    fibre = value_noise_aniso(n, 3, 28, rng)
    f1, f2, _ = worley(n, 5, rng, 0.8)
    img = shade(_fill(n, colour), (0.7 + 0.45 * fibre) * (0.85 + 0.25 * fbm(n, rng, 4, 3)))
    img[(f2 - f1) < 0.03] *= 0.55
    glint = np.clip(fbm(n, rng, 6, 3) - (1 - wet * 0.6), 0, 1) * 3
    return np.clip(mix(img, np.full(3, 255.0), np.clip(glint, 0, 0.6)) + speckle(n, rng, 6)[:, :, None], 0, 255)


def flesh_red(n, rng):
    return _flesh(n, rng, A["flesh_red"])


def flesh_pale(n, rng):
    return _flesh(n, rng, A["flesh_pale"], 0.25)


def flesh_grey(n, rng):
    return _flesh(n, rng, A["flesh_grey"], 0.2)


def flesh_bruise(n, rng):
    img = _flesh(n, rng, A["flesh_bruise"], 0.3)
    blot = np.clip(fbm(n, rng, 3, 4) - 0.45, 0, 1)[:, :, None] * 1.5
    return mix(img, rgb((150, 110, 60)), np.clip(blot, 0, 0.5))


def sinew(n, rng):
    """Taut, stringy tendon: pale fibres with dark gaps between them."""
    fibre = value_noise_aniso(n, 2, 40, rng)
    img = shade(_fill(n, A["sinew"]), 0.55 + 0.6 * fibre)
    img[fibre < 0.3] *= 0.6
    return img + speckle(n, rng, 5)[:, :, None]


def veined(n, rng):
    """Pallid skin with a web of dark veins showing through."""
    warp = fbm(n, rng, 4, 3)
    f1, f2, _ = worley(n, 6, rng, 0.9)
    edge = np.abs((f2 - f1) - 0.05 * warp)
    img = shade(_fill(n, A["veined"]), 0.85 + 0.2 * warp)
    vein = np.clip(1 - edge * 22, 0, 1)
    img = mix(img, rgb((90, 40, 70)), (vein * 0.8)[:, :, None])
    return img + speckle(n, rng, 5)[:, :, None]


def _biomech(n, rng, colour, ribs=10, sheen=(170, 170, 190)):
    """Biomechanical hide: ribbed like a hose and grooved like bone, glossy."""
    x, y = _xy(n)
    rib = 0.5 + 0.5 * np.sin(y * ribs * 2 * np.pi + 1.6 * fbm(n, rng, 3, 2))
    groove = np.abs(((x * 3 + 0.15 * fbm(n, rng, 4, 3)) % 1.0) - 0.5) < 0.04
    img = shade(_fill(n, colour), (0.68 + 0.4 * rib) * (0.85 + 0.25 * fbm(n, rng, 5, 3)))
    img[groove] *= 0.6
    hi = np.clip(rib - 0.85, 0, 1) * 4
    return np.clip(mix(img, rgb(sheen), (hi * 0.55)[:, :, None]), 0, 255)


def biomech_black(n, rng):
    return _biomech(n, rng, A["biomech_black"])


def biomech_bone(n, rng):
    return _biomech(n, rng, A["biomech_bone"], 7, (250, 246, 230))


def biomech_oil(n, rng):
    """Oily, dark carapace with a sheen that shifts from violet to green."""
    t = fbm(n, rng, 3, 4)
    img = shade(_fill(n, A["biomech_oil"]), 0.6 + 0.6 * fbm(n, rng, 6, 3))
    tint = palette(t, [(0.0, (90, 40, 130)), (0.5, (40, 40, 50)), (1.0, (40, 120, 90))])
    return mix(img, tint, 0.35)


def ribbed_tube(n, rng):
    """A segmented pipe of gristle and black metal: close rings round it."""
    return _biomech(n, rng, A["ribbed_tube"], 18, (190, 180, 200))


def _ichor(n, rng, colour):
    """Glowing fluid in blobs and runnels (draw unlit)."""
    f1, _, _ = worley(n, 5, rng, 0.9)
    pool = np.clip(1 - f1 * 2.2, 0, 1)
    img = _fill(n, colour) * (0.55 + 0.5 * pool[:, :, None])
    return np.clip(mix(img, np.full(3, 255.0), np.clip(pool - 0.7, 0, 1)[:, :, None] * 2), 0, 255)


def ichor_green(n, rng):
    return _ichor(n, rng, A["ichor_green"])


def ichor_violet(n, rng):
    return _ichor(n, rng, A["ichor_violet"])


def eye_cluster(n, rng):
    """Dozens of eyes of every size crowded into folds of skin, each looking its own way."""
    f1, f2, ids = worley(n, 6, rng, 0.75)
    img = shade(_fill(n, A["flesh_pale"]), 0.6 + 0.3 * fbm(n, rng, 5, 3))
    size = 0.22 + 0.2 * ((ids * 37) % 7) / 6.0
    ball = f1 < size
    img[ball] = rgb((236, 230, 214))[0, 0]
    irises = [(200, 60, 30), (230, 190, 40), (90, 160, 70), (60, 90, 170), (150, 40, 150)]
    iris = np.array(irises)[(ids * 13) % len(irises)]
    ring = f1 < size * 0.6
    img[ring] = iris[ring]
    img[f1 < size * 0.28] = (10, 8, 8)
    img[(f1 > size) & (f1 < size + 0.05)] *= 0.4  # the lids
    img[(f2 - f1) < 0.02] *= 0.5
    return img


def eye_milky(n, rng):
    return _eye(n, rng, A["eye_milky"], (150, 150, 146), slit=False)


def eye_void(n, rng):
    """A black eye with a violet ring and pinpoint stars in it."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    img = _fill(n, A["eye_void"])
    img[(r > 0.33) & (r < 0.4)] = (150, 60, 200)
    stars = (rng.random((n, n)) > 0.985) & (r < 0.33)
    img[stars] = (220, 210, 255)
    return img


def pustule(n, rng):
    """Swollen yellow-green blisters on inflamed skin."""
    f1, _, _ = worley(n, 7, rng, 0.8)
    blister = np.clip(1 - f1 * 3.0, 0, 1)
    img = shade(_fill(n, A["flesh_red"]), 0.8 + 0.2 * fbm(n, rng, 5, 3))
    img = mix(img, rgb(A["pustule"]), np.clip(blister * 2, 0, 1)[:, :, None])
    return np.clip(mix(img, np.full(3, 255.0), (np.clip(blister - 0.75, 0, 1) * 2.5)[:, :, None]), 0, 255)


def teeth(n, rng):
    """Rows of needle teeth in dark gums."""
    x, y = _xy(n)
    img = _fill(n, (60, 20, 26))
    for row, off in ((0.0, 0.0), (0.5, 0.5)):
        u = (x * 8 + off) % 1.0
        v = ((y - row) * 2) % 1.0
        tooth = (np.abs(u - 0.5) < (1 - v) * 0.4) & (v < 0.9)
        img[tooth] = shade(_fill(n, A["teeth"]), 0.75 + 0.25 * (1 - v))[tooth]
    return img + speckle(n, rng, 6)[:, :, None]


def tendril(n, rng):
    """Slick, dark tentacle skin with rows of pale suckers."""
    x, y = _xy(n)
    img = shade(_fill(n, A["tendril"]), 0.7 + 0.4 * value_noise_aniso(n, 3, 16, rng))
    u, v = (x * 4) % 1.0, (y * 8) % 1.0
    sucker = np.hypot(u - 0.5, v - 0.5) < 0.22
    img[sucker] = mix(img[sucker], rgb((200, 170, 180))[0, 0], 0.7)
    img[np.hypot(u - 0.5, v - 0.5) < 0.09] *= 0.4
    return img


def void_skin(n, rng):
    """Near-black skin that seems to have a night sky under it."""
    img = shade(_fill(n, A["void_skin"]), 0.8 + 0.4 * fbm(n, rng, 4, 3))
    glow = np.clip(fbm(n, rng, 3, 4) - 0.55, 0, 1) * 2
    img = mix(img, rgb((80, 40, 120)), glow[:, :, None])
    stars = rng.random((n, n)) > 0.992
    img[stars] = (220, 220, 255)
    return img


def spore_cap(n, rng):
    """A fungal cap, bruise-purple with pale scabby spots."""
    f1, _, _ = worley(n, 8, rng, 0.8)
    img = shade(_fill(n, A["spore_cap"]), 0.75 + 0.35 * fbm(n, rng, 5, 3))
    img[f1 < 0.18] = mix(img[f1 < 0.18], rgb((220, 210, 180))[0, 0], 0.8)
    return img


def membrane_dark(n, rng):
    """A thin dark wing of skin, veined."""
    f1, f2, _ = worley(n, 4, rng, 0.9)
    img = shade(_fill(n, A["membrane_dark"]), 0.8 + 0.3 * fbm(n, rng, 4, 3))
    img[(f2 - f1) < 0.03] = mix(img[(f2 - f1) < 0.03], rgb((140, 60, 80))[0, 0], 0.7)
    return img


# --------------------------------------------------------------------------- ships and orbitals

def _hull(n, rng, colour):
    """Hull plating: panels of slightly different shades, dark seams, a few hatches."""
    x, y = _xy(n)
    px, py = np.floor(x * 4), np.floor(y * 6)
    tone = ((px * 7 + py * 13) % 5) / 5.0
    img = shade(_fill(n, colour), (0.88 + 0.1 * tone) * (0.95 + 0.08 * fbm(n, rng, 6, 3)))
    seam = ((x * 4) % 1.0 < 0.03) | ((y * 6) % 1.0 < 0.03)
    img[seam] *= 0.6
    hatch = (np.abs(x - 0.62) < 0.07) & (np.abs(y - 0.41) < 0.05)
    img[hatch] *= 0.8
    return img + speckle(n, rng, 4)[:, :, None]


def hull_light(n, rng):
    return _hull(n, rng, A["hull_light"])


def hull_grey(n, rng):
    return _hull(n, rng, A["hull_grey"])


def hull_dark(n, rng):
    return _hull(n, rng, A["hull_dark"])


def solar_panel(n, rng):
    """Blue photovoltaic cells in a grid, a sheen across them."""
    x, y = _xy(n)
    img = shade(_fill(n, A["solar_panel"]), 0.85 + 0.25 * (1 - y))
    grid = ((x * 6) % 1.0 < 0.06) | ((y * 6) % 1.0 < 0.06)
    img[grid] = (190, 196, 206)
    img = mix(img, rgb((140, 180, 240)), (np.exp(-((x - y) ** 2) / 0.02) * 0.35)[:, :, None])
    return img


def window_lights(n, rng):
    """Rows of lit windows in a dark hull, some dark (draw unlit)."""
    x, y = _xy(n)
    img = _fill(n, (30, 32, 38)).astype(float) * np.ones((n, n, 1))
    cx, cy = np.floor(x * 8), np.floor(y * 4)
    on = ((cx * 31 + cy * 17 + 3) % 7) > 1
    win = ((x * 8) % 1.0 > 0.25) & ((x * 8) % 1.0 < 0.75) & ((y * 4) % 1.0 > 0.3) & ((y * 4) % 1.0 < 0.7)
    lit = win & on
    img[lit] = rgb(A["window_lights"])[0, 0] * (0.8 + 0.2 * ((cx * 5) % 3 / 2.0))[lit][:, None]
    return np.clip(img, 0, 255)


# --------------------------------------------------------------------------- cybernetic

def _traces(n, rng, density=5):
    """A mask of circuit traces: straight runs with right-angle turns and pads."""
    x, y = _xy(n)
    gx, gy = x * density, y * density
    cell = (np.floor(gx) * 7 + np.floor(gy) * 13) % 4
    fx, fy = gx % 1.0, gy % 1.0
    run = np.where(cell < 2, np.abs(fy - 0.5) < 0.05, np.abs(fx - 0.5) < 0.05)
    turn = (cell == 3) & (((np.abs(fy - 0.5) < 0.05) & (fx > 0.5)) | ((np.abs(fx - 0.5) < 0.05) & (fy < 0.5)))
    pad = ((fx - 0.5) ** 2 + (fy - 0.5) ** 2 < 0.012) & (cell == 1)
    return run | turn | pad


def _cyber_skin(n, rng, colour):
    """Skin with surgical seams and fine circuit traces showing through."""
    img = shade(_fill(n, colour), 0.92 + 0.12 * fbm(n, rng, 5, 3))
    lines = _traces(n, rng, 4)
    img[lines] = mix(img[lines], rgb((90, 200, 220))[0, 0], 0.3)
    x, y = _xy(n)
    seam = np.abs(y - 0.3 - 0.05 * np.sin(x * 12)) < 0.012
    img[seam] *= 0.55
    stitch = seam | ((np.abs(y - 0.3) < 0.04) & ((x * 20) % 1.0 < 0.12))
    img[stitch & ~seam] *= 0.75
    return img + speckle(n, rng, 3)[:, :, None]


def cyber_skin(n, rng):
    return _cyber_skin(n, rng, A["cyber_skin"])


def cyber_skin_dark(n, rng):
    return _cyber_skin(n, rng, A["cyber_skin_dark"])


def circuit(n, rng):
    """A green circuit board: copper traces, pads and black chips."""
    img = shade(_fill(n, A["circuit"]), 0.9 + 0.1 * fbm(n, rng, 6, 2))
    img[_traces(n, rng, 6)] = (200, 160, 80)
    x, y = _xy(n)
    chip = (((np.abs(x - 0.3) < 0.12) & (np.abs(y - 0.68) < 0.08)) |
            ((np.abs(x - 0.75) < 0.07) & (np.abs(y - 0.25) < 0.07)))
    img[chip] = (26, 26, 30)
    return img


def optic(n, rng):
    """A glowing lens: a bright core in rings (draw unlit)."""
    x, y = _xy(n)
    d = np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2)
    img = _fill(n, A["optic"]).astype(float) * (0.5 + 0.5 * np.clip(1 - d * 1.6, 0, 1))[:, :, None]
    img[(d * 10) % 1.0 < 0.15] *= 0.7
    img[d < 0.1] = (255, 230, 200)
    return np.clip(img, 0, 255)


def cyber_plate(n, rng):
    """Scratched metal plate with a border of rivets."""
    x, y = _xy(n)
    img = shade(_fill(n, A["cyber_plate"]), 0.9 + 0.12 * value_noise_aniso(n, 40, 2, rng))
    edge = (np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.04)
    img[edge] *= 0.7
    rivet = ((((x * 8) % 1.0 - 0.5) ** 2 + (np.minimum(y, 1 - y) - 0.09) ** 2) < 0.0025) | \
        ((((y * 8) % 1.0 - 0.5) ** 2 + (np.minimum(x, 1 - x) - 0.09) ** 2) < 0.0025)
    img[rivet] = (205, 208, 212)
    ring = rivet ^ (((((x * 8) % 1.0 - 0.5) ** 2 + (np.minimum(y, 1 - y) - 0.09) ** 2) < 0.006) |
                    ((((y * 8) % 1.0 - 0.5) ** 2 + (np.minimum(x, 1 - x) - 0.09) ** 2) < 0.006))
    img[ring & ~rivet] *= 0.55
    return img + speckle(n, rng, 5)[:, :, None]


def synth_muscle(n, rng):
    """Synthetic muscle: bundled red fibres with pale tendon bands."""
    fibre = value_noise_aniso(n, 2, 48, rng)
    img = shade(_fill(n, A["synth_muscle"]), 0.7 + 0.5 * fibre)
    x, y = _xy(n)
    band = np.abs((y * 3) % 1.0 - 0.5) < 0.05
    img[band] = mix(img[band], rgb((220, 210, 200))[0, 0], 0.7)
    return img


def cable(n, rng):
    """A bundle of black cables, one or two coloured."""
    x, y = _xy(n)
    k = np.floor(y * 6)
    f = (y * 6) % 1.0
    img = _fill(n, A["cable"]).astype(float) * (0.6 + 0.6 * np.sin(f * np.pi))[:, :, None]
    for lane, col in ((2, (200, 60, 40)), (4, (60, 120, 200))):
        sel = k == lane
        img[sel] = rgb(col)[0, 0] * (0.5 + 0.5 * np.sin(f[sel] * np.pi))[:, None]
    return np.clip(img, 0, 255)


# --------------------------------------------------------------------------- robotic

def _robo(n, rng, colour):
    """Painted robot panels: big plates with seams, a screw at each corner,
    the paint chipped to bare metal at the edges."""
    x, y = _xy(n)
    img = shade(_fill(n, colour), 0.93 + 0.08 * fbm(n, rng, 4, 3) + 0.06 * (1 - y))
    seam = (np.abs(x - 0.5) < 0.012) | (np.abs(y - 0.55) < 0.012) | (x < 0.012) | (y < 0.012)
    img[seam] *= 0.5
    fx, fy = (x * 2) % 1.0, (y * 2) % 1.0
    screw = ((np.minimum(fx, 1 - fx) - 0.06) ** 2 + (np.minimum(fy, 1 - fy) - 0.06) ** 2) < 0.0006
    img[screw] = (90, 92, 96)
    chip = (fbm(n, rng, 9, 3) > 0.72) & (np.minimum(np.abs(x - 0.5), np.abs(y - 0.55)) < 0.06)
    img[chip] = mix(img[chip], rgb((160, 162, 166))[0, 0], 0.8)
    return img + speckle(n, rng, 3)[:, :, None]


def robo_white(n, rng):
    return _robo(n, rng, A["robo_white"])


def robo_yellow(n, rng):
    return _robo(n, rng, A["robo_yellow"])


def robo_red(n, rng):
    return _robo(n, rng, A["robo_red"])


def robo_blue(n, rng):
    return _robo(n, rng, A["robo_blue"])


def robo_black(n, rng):
    return _robo(n, rng, A["robo_black"])


def servo(n, rng):
    """Joints and mechanism: dark ribbed rubber over gears."""
    x, y = _xy(n)
    img = shade(_fill(n, A["servo"]), 0.75 + 0.35 * (0.5 + 0.5 * np.sin(y * 2 * np.pi * 8)))
    teeth = np.abs(np.sin(x * 2 * np.pi * 12)) > 0.85
    img[teeth & (np.abs(y - 0.5) < 0.1)] *= 1.4
    return np.clip(img + speckle(n, rng, 3)[:, :, None], 0, 255)


# --------------------------------------------------------------------------- humanoid worlds

def _alien_skin(n, rng, colour):
    """Smooth skin with a faint mottle and a cool sheen down the tile."""
    x, y = _xy(n)
    img = shade(_fill(n, colour), 0.92 + 0.1 * fbm(n, rng, 3, 4) + 0.04 * (1 - y))
    return img + speckle(n, rng, 2)[:, :, None]


def skin_blue(n, rng):
    return _alien_skin(n, rng, A["skin_blue"])


def skin_teal(n, rng):
    return _alien_skin(n, rng, A["skin_teal"])


def skin_violet(n, rng):
    return _alien_skin(n, rng, A["skin_violet"])


def skin_ash(n, rng):
    return _alien_skin(n, rng, A["skin_ash"])


def skin_jade(n, rng):
    return _alien_skin(n, rng, A["skin_jade"])


def skin_rose(n, rng):
    return _alien_skin(n, rng, A["skin_rose"])


def skin_gold(n, rng):
    return _alien_skin(n, rng, A["skin_gold"])


def skin_slate(n, rng):
    return _alien_skin(n, rng, A["skin_slate"])


def skin_freckled(n, rng):
    """Warm skin scattered with dark freckles, thickest down the middle."""
    x, y = _xy(n)
    img = _alien_skin(n, rng, A["skin_freckled"])
    f1, _, _ = worley(n, 14, rng)
    spots = (f1 < 0.22) & (fbm(n, rng, 3, 3) > 0.55 + 0.3 * np.abs(x - 0.5))
    img[spots] = mix(img[spots], rgb((110, 70, 50))[0, 0], 0.7)
    return img


def skin_marked(n, rng):
    """Blue-grey skin with darker wavy bands across it, like a pattern grown in."""
    x, y = _xy(n)
    img = _alien_skin(n, rng, A["skin_marked"])
    band = np.sin((y * 5 + 0.12 * np.sin(x * 2 * np.pi * 2)) * 2 * np.pi) > 0.55
    img[band] = mix(img[band], rgb((40, 56, 96))[0, 0], 0.65)
    return img


# faces: see-through decals over any skin (the folk atlas's faces, drawn for aliens)

def _almond(d, cx, cy, rx, ry, tilt, colour):
    """A slanted almond eye: an ellipse turned by tilt (radians, outer end up)."""
    c, s = np.cos(tilt), np.sin(tilt)
    u, v = (d.x - cx) * c + (d.y - cy) * s, -(d.x - cx) * s + (d.y - cy) * c
    m = (u / rx) ** 2 + (v / ry) ** 2 <= 1.0
    d.paint(m, colour)
    return m


def face_almond(n, rng):
    """Two great black almond eyes slanting up, a shine in each; a slit mouth, no nose."""
    d = _Decal(n)
    for s in (-1, 1):
        inside = _almond(d, 0.5 + s * 0.21, 0.44, 0.17, 0.085, -s * 0.45, (14, 14, 20))
        d.ellipse(0.5 + s * 0.23, 0.41, 0.03, 0.022, (140, 150, 170), clip=inside)
    d.ellipse(0.47, 0.64, 0.008, 0.012, (40, 40, 46))
    d.ellipse(0.53, 0.64, 0.008, 0.012, (40, 40, 46))
    d.line([(0.43, 0.76), (0.57, 0.76)], 0.008, (50, 40, 46))
    return d.tile()


def face_slit(n, rng):
    """Yellow eyes with upright slit pupils under a heavy brow, nostril slits, a wide lipless mouth."""
    d = _Decal(n)
    for s in (-1, 1):
        cx = 0.5 + s * 0.2
        inside = d.ellipse(cx, 0.46, 0.085, 0.05, (220, 196, 60))
        d.ellipse(cx, 0.46, 0.014, 0.048, (14, 12, 10), clip=inside)
        d.line([(0.5 + s * 0.07, 0.39), (cx, 0.385), (0.5 + s * 0.32, 0.41)], 0.022, (50, 40, 30))
    for s in (-1, 1):
        d.line([(0.5 + s * 0.03, 0.6), (0.5 + s * 0.045, 0.66)], 0.008, (40, 30, 26))
    d.line([(0.3, 0.77), (0.4, 0.79), (0.6, 0.79), (0.7, 0.77)], 0.011, (60, 30, 30))
    return d.tile()


def face_tri(n, rng):
    """Two eyes and a third on the brow, all with violet irises; a small mouth."""
    d = _Decal(n)
    iris = (140, 80, 200)
    for cx, cy, r in ((0.3, 0.48, 1.0), (0.7, 0.48, 1.0), (0.5, 0.27, 0.8)):
        _face_eye(d, cx, cy, 0.075 * r, 0.045 * r, iris, 0.034 * r, lid_w=0.012)
    d.line([(0.47, 0.66), (0.5, 0.675), (0.53, 0.66)], 0.01, LINE)
    d.line([(0.4, 0.78), (0.5, 0.79), (0.6, 0.78)], 0.014, MOUTH)
    return d.tile()


def face_wide(n, rng):
    """Big round eyes set wide apart, dark and glossy, and a broad thin mouth (amphibious folk)."""
    d = _Decal(n)
    for s in (-1, 1):
        cx = 0.5 + s * 0.29
        inside = d.ellipse(cx, 0.46, 0.11, 0.1, (226, 220, 170))
        d.ellipse(cx, 0.47, 0.085, 0.08, (20, 30, 34), clip=inside)
        d.ellipse(cx - 0.03, 0.43, 0.022, 0.02, (255, 255, 255), clip=inside)
    d.arc(0.5, 0.66, 0.24, 0.1, 20, 160, 0.011, (40, 50, 50))
    return d.tile()


def face_marked(n, rng):
    """Calm eyes with pale markings: lines from the eyes down the cheeks and dots on the brow."""
    d = _Decal(n)
    mark = (226, 196, 90)
    for s in (-1, 1):
        cx = 0.5 + s * 0.19
        d.line([(cx + s * 0.02, 0.52), (cx + s * 0.05, 0.65), (cx + s * 0.03, 0.78)], 0.014, mark)
        _face_eye(d, cx, 0.46, 0.08, 0.04, (90, 170, 200), 0.032, lid_w=0.013)
        d.line([(0.5 + s * 0.08, 0.36), (cx, 0.335), (0.5 + s * 0.3, 0.35)], 0.016, BROW)
    for k, y in enumerate((0.12, 0.19, 0.26)):
        d.ellipse(0.5, y, 0.02 - k * 0.003, 0.02 - k * 0.003, mark)
    d.line([(0.42, 0.79), (0.5, 0.8), (0.58, 0.79)], 0.013, MOUTH)
    return d.tile()


def face_four(n, rng):
    """Four small black eyes in two pairs, the upper pair wider apart; a narrow mouth."""
    d = _Decal(n)
    for cx, cy, r in ((0.27, 0.4, 0.06), (0.73, 0.4, 0.06), (0.38, 0.53, 0.045), (0.62, 0.53, 0.045)):
        inside = d.ellipse(cx, cy, r, r * 0.8, (16, 14, 20))
        d.ellipse(cx - r * 0.3, cy - r * 0.3, r * 0.25, r * 0.25, (200, 210, 230), clip=inside)
    d.line([(0.44, 0.78), (0.56, 0.78)], 0.01, (40, 30, 36))
    return d.tile()


def _leaf(n, rng, colour, vein):
    x, y = _xy(n)
    veins = np.abs(np.sin((y * 7 - np.abs(x - 0.5) * 3) * np.pi)) < 0.05
    img = shade(_fill(n, colour), 0.82 + 0.28 * fbm(n, rng, 4, 4))
    img[veins] = mix(img[veins], rgb(vein)[0, 0], 0.45)
    mid = np.abs(x - 0.5) < 0.025
    img[mid] = mix(img[mid], rgb(vein)[0, 0], 0.6)
    return img + speckle(n, rng, 4)[:, :, None]


def leaf_violet(n, rng):
    return _leaf(n, rng, A["leaf_violet"], (200, 150, 220))


def leaf_teal(n, rng):
    return _leaf(n, rng, A["leaf_teal"], (150, 220, 200))


def bark_pale(n, rng):
    """Smooth silvery bark with dark lenticels across it and soft vertical streaks."""
    x, y = _xy(n)
    img = shade(_fill(n, A["bark_pale"]), 0.85 + 0.2 * fbm(n, rng, 2, 4, stretch=(6, 1)))
    marks = (np.abs(np.sin(y * 2 * np.pi * 9)) < 0.08) & (fbm(n, rng, 6, 2) > 0.55)
    img[marks] = mix(img[marks], rgb((70, 64, 60))[0, 0], 0.7)
    return img + speckle(n, rng, 3)[:, :, None]


def petals(n, rng):
    """Petals: pink to orange from base to tip, fine streaks running out along them."""
    x, y = _xy(n)
    base, tip = rgb((240, 150, 170))[0, 0], rgb((250, 190, 110))[0, 0]
    img = mix(np.broadcast_to(base, (n, n, 3)).copy(), np.broadcast_to(tip, (n, n, 3)).copy(), y)
    img = shade(img, 0.9 + 0.12 * fbm(n, rng, 2, 3, stretch=(1, 10)))
    return img + speckle(n, rng, 3)[:, :, None]


def glow_pod(n, rng):
    """A lit seed pod: a warm glow brightest in the middle, seeds dark inside."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    img = shade(_fill(n, A["glow_pod"]), 1.15 - 0.6 * r)
    f1, _, _ = worley(n, 5, rng)
    img[f1 < 0.12] *= 0.75
    return np.clip(img, 0, 255)


def stone_carved(n, rng):
    """Dressed stone carved with rows of invented glyphs: rings, bars, chevrons and dots."""
    x, y = _xy(n)
    img = shade(_fill(n, A["stone_carved"]), 0.85 + 0.2 * fbm(n, rng, 4, 4))
    cut = np.zeros((n, n), bool)
    rows, cols = 4, 4
    for j in range(rows):
        for i in range(cols):
            cx, cy, r = (i + 0.5) / cols, (j + 0.5) / rows, 0.36 / cols
            gx, gy = x - cx, y - cy
            kind = int(rng.integers(5))
            if kind == 0:  # a ring
                cut |= np.abs(np.hypot(gx, gy) - r * 0.7) < 0.012
            elif kind == 1:  # three bars
                cut |= (np.abs(gx) < r * 0.8) & (np.abs(np.abs(gy) - r * 0.5) < 0.012)
                cut |= (np.abs(gx) < r * 0.8) & (np.abs(gy) < 0.012)
            elif kind == 2:  # a chevron
                cut |= (np.abs(gy + r * 0.3 - np.abs(gx) * 0.9) < 0.014) & (np.abs(gx) < r * 0.8)
            elif kind == 3:  # a dot in a square
                cut |= (np.maximum(np.abs(gx), np.abs(gy)) < r * 0.75) & (np.maximum(np.abs(gx), np.abs(gy))
                                                                          > r * 0.75 - 0.022)
                cut |= np.hypot(gx, gy) < r * 0.2
            else:  # an upright with a crossbar and a hook
                cut |= (np.abs(gx) < 0.012) & (np.abs(gy) < r * 0.85)
                cut |= (np.abs(gy + r * 0.3) < 0.012) & (np.abs(gx) < r * 0.6)
                cut |= (np.abs(np.hypot(gx - r * 0.3, gy - r * 0.5) - r * 0.3) < 0.012) & (gx > r * 0.3)
    groove = (np.abs(y * rows - np.round(y * rows)) < 0.03)
    img[cut] *= 0.55
    img[groove] *= 0.75
    return img + speckle(n, rng, 4)[:, :, None]


PAINTERS = {name: fn for name, fn in globals().items()
            if callable(fn) and not name.startswith("_") and name in A}
