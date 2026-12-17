"""Atlas tiles for creatures (in the "folk" layout): fur in six colours, bare
hide and pink skin, overlapping scales, glossy chitin, slime, bat-wing
membrane, horn, claw and the inside of a mouth, eyes (one of them glowing),
ghostly ectoplasm and feathers. Golems use the shared rock, moss and ice.
Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image, u right, v down. Fur and feathers run down the tile,
so a limb or a body lofted along it gets its hair lying the right way.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, value_noise_aniso, worley
from .urbantex import _fill, _xy

B = atlas.BEAST_COLOURS


# --------------------------------------------------------------------------- fur, hide and skin

def _fur(n, rng, colour, guard=0.6):
    """Tufts of hair lying down the tile, with darker roots between them."""
    tufts = value_noise_aniso(n, 6, 30, rng) * 0.7 + value_noise_aniso(n, 3, 60, rng) * 0.3
    clumps = fbm(n, rng, 3, 3, stretch=(1, 3))
    img = shade(_fill(n, colour), 0.55 + guard * tufts + 0.3 * (clumps - 0.5))
    return img + speckle(n, rng, 12)[:, :, None]


def fur_grey(n, rng):
    return _fur(n, rng, B["fur_grey"])


def fur_black(n, rng):
    return _fur(n, rng, B["fur_black"], 0.8)


def fur_white(n, rng):
    return _fur(n, rng, B["fur_white"], 0.35)


def fur_tawny(n, rng):
    return _fur(n, rng, B["fur_tawny"])


def fur_dark(n, rng):
    return _fur(n, rng, B["fur_dark"], 0.7)


def _hide(n, rng, colour):
    """Thick, creased skin: a wrinkle network over mottling."""
    f1, f2, _ = worley(n, 9, rng)
    creases = np.clip((f2 - f1) * 9, 0, 1)
    img = shade(_fill(n, colour), (0.72 + 0.28 * creases) * (0.88 + 0.24 * fbm(n, rng, 4, 4)))
    return img + speckle(n, rng, 8)[:, :, None]


def hide(n, rng):
    return _hide(n, rng, B["hide"])


def hide_grey(n, rng):
    return _hide(n, rng, B["hide_grey"])


def skin_pink(n, rng):
    img = shade(_fill(n, B["skin_pink"]), 0.9 + 0.2 * fbm(n, rng, 5, 4))
    return img + speckle(n, rng, 5)[:, :, None]


# --------------------------------------------------------------------------- scales, chitin and slime

def _scales(n, rng, colour, rows=8):
    """Rounded scales in offset rows, each overlapping the one below, lit at the top."""
    x, y = _xy(n)
    row = np.floor(y * rows)
    lx = (x * rows / 2 + 0.5 * (row % 2)) % 1.0 - 0.5
    ly = (y * rows) % 1.0
    d = np.sqrt(lx ** 2 + (ly - 0.15) ** 2 * 0.6)  # distance from the scale's top centre
    body = np.clip(1.0 - d * 1.5, 0, 1)
    edge = d > 0.55
    tone = 0.92 + 0.16 * fbm(n, rng, 6, 3)
    img = shade(_fill(n, colour), (0.6 + 0.55 * body) * tone)
    img[edge] *= 0.55
    return img + speckle(n, rng, 6)[:, :, None]


def scales_green(n, rng):
    return _scales(n, rng, B["scales_green"])


def scales_red(n, rng):
    return _scales(n, rng, B["scales_red"])


def scales_black(n, rng):
    return _scales(n, rng, B["scales_black"])


def scales_gold(n, rng):
    return _scales(n, rng, B["scales_gold"], 6)


def _chitin(n, rng, colour, marks=None):
    """Hard, glossy plates: dark seams between segments and a sheen across each."""
    x, y = _xy(n)
    seg = (y * 5) % 1.0
    seam = seg > 0.92
    sheen = np.exp(-((seg - 0.3) ** 2) / 0.02) * (0.6 + 0.4 * fbm(n, rng, 2, 2))
    img = shade(_fill(n, colour), 0.8 + 0.15 * fbm(n, rng, 4, 3)) + 90.0 * sheen[..., None] * 0.5
    img[seam] *= 0.4
    if marks is not None:  # a bold warning pattern (an hourglass of colour)
        mark = np.abs(x - 0.5) < 0.12 + 0.25 * np.abs(((y * 2) % 1.0) - 0.5)
        img = np.where(mark[..., None], shade(_fill(n, marks), 0.9 + 0.2 * fbm(n, rng, 4, 2)), img)
    return img + speckle(n, rng, 5)[:, :, None]


def chitin_black(n, rng):
    return _chitin(n, rng, B["chitin_black"])


def chitin_brown(n, rng):
    return _chitin(n, rng, B["chitin_brown"])


def chitin_red(n, rng):
    return _chitin(n, rng, B["chitin_black"], marks=B["chitin_red"])


def _slime(n, rng, dark, mid, light):
    t = fbm(n, rng, 3, 5)
    out = palette(t, [(0.0, dark), (0.6, mid), (1.0, light)])
    bubbles = worley(n, 10, rng)[0] < 0.05
    out[bubbles] = mix(out[bubbles], rgb(light)[0, 0], 0.7)
    hi = np.clip((fbm(n, rng, 8, 2) - 0.7) * 6, 0, 1)
    return mix(out, rgb((240, 255, 240)), hi * 0.6)


def slime_green(n, rng):
    return _slime(n, rng, (40, 90, 20), B["slime_green"], (200, 250, 120))


def slime_blue(n, rng):
    return _slime(n, rng, (20, 50, 110), B["slime_blue"], (160, 220, 255))


def slime_purple(n, rng):
    return _slime(n, rng, (60, 20, 90), B["slime_purple"], (230, 160, 255))


# --------------------------------------------------------------------------- wings, horn, claws and mouths

def membrane(n, rng):
    """Thin leathery wing skin with veins running out from the arm."""
    x, y = _xy(n)
    veins = np.abs(np.sin((x * 3 + 0.4 * fbm(n, rng, 2, 3)) * np.pi)) < 0.06
    img = shade(_fill(n, B["membrane"]), 0.85 + 0.3 * fbm(n, rng, 5, 4))
    img[veins] *= 0.65
    return img + speckle(n, rng, 6)[:, :, None]


def horn(n, rng):
    """Ridged horn, darker at the base (the bottom of the tile)."""
    x, y = _xy(n)
    ridges = 0.85 + 0.15 * np.sin(y * 40 + 2 * fbm(n, rng, 3, 2))
    img = shade(_fill(n, B["horn"]), ridges * (1.15 - 0.45 * y))
    return img + speckle(n, rng, 6)[:, :, None]


def claw(n, rng):
    """Ivory claws and teeth: pale, smooth, a little stained."""
    img = shade(_fill(n, B["claw"]), 0.9 + 0.15 * fbm(n, rng, 3, 3, stretch=(1, 4)))
    return img + speckle(n, rng, 4)[:, :, None]


def maw(n, rng):
    """The inside of a mouth: dark gums and a wet sheen."""
    t = fbm(n, rng, 4, 4)
    out = palette(t, [(0.0, (60, 14, 18)), (1.0, B["maw"])])
    hi = np.clip((fbm(n, rng, 10, 2) - 0.75) * 6, 0, 1)
    return mix(out, rgb((230, 150, 150)), hi * 0.5)


def _eye(n, rng, iris, pupil=(10, 8, 8), slit=True):
    """A whole tile of eye: an iris with a (slit) pupil and a highlight, so
    any small face of eye material shows it."""
    x, y = _xy(n)
    dx, dy = x - 0.5, y - 0.5
    r = np.sqrt(dx ** 2 + dy ** 2)
    out = palette(np.clip(r * 2, 0, 1), [(0.0, tuple(min(255, c * 1.3) for c in iris)), (0.8, iris),
                                         (1.0, tuple(c * 0.4 for c in iris))])
    out = shade(out, 0.9 + 0.2 * fbm(n, rng, 8, 2))
    black = (np.abs(dx) < 0.07) & (np.abs(dy) < 0.32) if slit else r < 0.16
    out[black] = rgb(pupil)[0, 0]
    shine = (dx + 0.18) ** 2 + (dy + 0.18) ** 2 < 0.006
    out[shine] = rgb((255, 255, 250))[0, 0]
    return out


def eye_red(n, rng):
    return _eye(n, rng, B["eye_red"])


def eye_yellow(n, rng):
    return _eye(n, rng, B["eye_yellow"])


def eye_glow(n, rng):
    """A glowing eye with no pupil (drawn unlit)."""
    x, y = _xy(n)
    r = np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2)
    return palette(np.clip(r * 2, 0, 1), [(0.0, (255, 255, 230)), (0.5, B["eye_glow"]), (1.0, (40, 120, 140))])


# --------------------------------------------------------------------------- ghosts and birds

def ecto(n, rng):
    """Ghostly glow in wisps running up the tile (drawn unlit)."""
    wisps = value_noise_aniso(n, 3, 12, rng) * 0.6 + fbm(n, rng, 2, 3, stretch=(1, 3)) * 0.4
    return palette(wisps, [(0.0, (60, 120, 130)), (0.6, B["ecto"]), (1.0, (235, 255, 250))])


def feathers(n, rng):
    """Overlapping feathers in rows, each with a pale shaft."""
    x, y = _xy(n)
    rows = 6
    row = np.floor(y * rows)
    lx = (x * rows / 1.5 + 0.5 * (row % 2)) % 1.0 - 0.5
    ly = (y * rows) % 1.0
    vane = np.clip(1.0 - np.abs(lx) * 2.2 - ly * 0.3, 0, 1)
    img = shade(_fill(n, B["feathers"]), (0.55 + 0.6 * vane) * (0.9 + 0.2 * fbm(n, rng, 6, 2)))
    img[np.abs(lx) < 0.03] = mix(img[np.abs(lx) < 0.03], rgb((180, 180, 190))[0, 0], 0.5)
    return img + speckle(n, rng, 6)[:, :, None]


PAINTERS = {name: fn for name, fn in globals().items()
            if callable(fn) and not name.startswith("_") and name in atlas.BEAST_COLOURS}
