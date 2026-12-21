"""Atlas tiles of the "alien" layout for dinosaurs and companion pets
(kits/dinosaurs.py and kits/pets.py): mottled, striped and dusky dinosaur
skins, a bright crest, fossil bone; golden, merle, calico, chocolate,
pointed and silver fur; green, yellow, blue and grey feathers; a
tortoise's shell; and pet gear: fleece bedding, kibble, a
scratching post's carpet, coloured plastic and aquarium gravel (sawdust
is pennanttex's). Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image, u right, v down. Skins and fur run down the tile.
"""

import numpy as np

from . import atlas
from .beasttex import _fur, _hide, _scales
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .urbantex import _fill, _xy

A = atlas.ALIEN_COLOURS


def _col(c):
    return rgb(c)[0, 0]


# --------------------------------------------------------------------------- dinosaur skins

def dino_mottle(n, rng):
    """Small scales, blotched darker olive and brown across the back."""
    img = _scales(n, rng, A["dino_mottle"], 14)
    blot = fbm(n, rng, 4, 4) > 0.55
    img[blot] = shade(mix(img[blot], _col((90, 70, 40)), 0.5), 0.8)
    return img


def dino_stripe(n, rng):
    """Tan skin with dark bands wrapping round the body (across the tile)."""
    img = _hide(n, rng, A["dino_stripe"])
    x, y = _xy(n)
    wave = np.sin((y * 5 + 0.3 * fbm(n, rng, 3, 3) + 0.06 * np.sin(x * 2 * np.pi)) * 2 * np.pi)
    band = wave > 0.5
    img[band] = shade(mix(img[band], _col((60, 44, 30)), 0.6), 0.8)
    return img


def dino_dusk(n, rng):
    """Dark blue-grey pebbly skin with pale freckles."""
    img = _scales(n, rng, A["dino_dusk"], 16)
    f1, _, _ = worley(n, 18, rng, 0.8)
    dots = f1 < 0.16
    img[dots] = mix(img[dots], _col((190, 196, 200)), 0.5)
    return img


def dino_crest(n, rng):
    """Bright crest skin: red fading to orange, with fine ridges."""
    x, y = _xy(n)
    base = mix(np.broadcast_to(_col(A["dino_crest"]), (n, n, 3)), np.broadcast_to(_col((236, 150, 50)), (n, n, 3)),
               np.clip(y, 0, 1)[..., None] * 0.6)
    ridge = 0.85 + 0.15 * np.sin(x * n * 0.6)
    return shade(base, ridge * (0.9 + 0.2 * fbm(n, rng, 5, 3))) + speckle(n, rng, 5)[:, :, None]


def fossil(n, rng):
    """Old, stained bone: brown with darker pores and cracks."""
    img = shade(_fill(n, A["fossil"]), 0.8 + 0.3 * fbm(n, rng, 5, 4))
    f1, f2, _ = worley(n, 7, rng)
    img[(f2 - f1) < 0.05] *= 0.6
    img[fbm(n, rng, 20, 2) > 0.7] *= 0.75
    return img + speckle(n, rng, 8)[:, :, None]


# --------------------------------------------------------------------------- pet fur

def fur_golden(n, rng):
    return _fur(n, rng, A["fur_golden"], 0.45)


def fur_chocolate(n, rng):
    return _fur(n, rng, A["fur_chocolate"], 0.65)


def fur_silver(n, rng):
    return _fur(n, rng, A["fur_silver"], 0.4)


def fur_merle(n, rng):
    """Blue-grey fur marbled with ragged black patches."""
    img = _fur(n, rng, A["fur_merle"], 0.45)
    dark = _fur(n, rng, (36, 34, 38), 0.6)
    patch = fbm(n, rng, 5, 4) > 0.58
    img[patch] = dark[patch]
    return img


def fur_calico(n, rng):
    """White fur with patches of ginger and black."""
    img = _fur(n, rng, A["fur_calico"], 0.35)
    ginger = _fur(n, rng, (200, 110, 50), 0.5)
    black = _fur(n, rng, (40, 36, 34), 0.6)
    a, b = fbm(n, rng, 3, 4), fbm(n, rng, 3, 4)
    img[a > 0.58] = ginger[a > 0.58]
    img[(b > 0.62) & (a <= 0.58)] = black[(b > 0.62) & (a <= 0.58)]
    return img


def fur_points(n, rng):
    """Cream fur shading to dark brown at one end (the points: face, ears, paws, tail)."""
    _, y = _xy(n)
    img = _fur(n, rng, A["fur_points"], 0.35)
    dark = _fur(n, rng, (70, 50, 40), 0.55)
    t = np.clip((y - 0.55) * 2.5, 0, 1)[..., None]
    return img * (1 - t) + dark * t


# --------------------------------------------------------------------------- feathers and shell

def _feathers(n, rng, colour, tip=None):
    """Overlapping feathers in rows with a pale shaft; tip: a colour along each feather's end."""
    x, y = _xy(n)
    rows = 6
    row = np.floor(y * rows)
    lx = (x * rows / 1.5 + 0.5 * (row % 2)) % 1.0 - 0.5
    ly = (y * rows) % 1.0
    vane = np.clip(1.0 - np.abs(lx) * 2.2 - ly * 0.3, 0, 1)
    img = shade(_fill(n, colour), (0.6 + 0.55 * vane) * (0.9 + 0.2 * fbm(n, rng, 6, 2)))
    if tip is not None:
        end = ly > 0.72
        img[end] = mix(img[end], _col(tip), 0.6)
    shaft = np.abs(lx) < 0.03
    img[shaft] = mix(img[shaft], _col((230, 230, 220)), 0.4)
    return img + speckle(n, rng, 6)[:, :, None]


def feathers_green(n, rng):
    return _feathers(n, rng, A["feathers_green"], (40, 110, 160))


def feathers_yellow(n, rng):
    return _feathers(n, rng, A["feathers_yellow"])


def feathers_blue(n, rng):
    return _feathers(n, rng, A["feathers_blue"], (30, 50, 110))


def feathers_grey(n, rng):
    return _feathers(n, rng, A["feathers_grey"], (220, 220, 224))


def tortoise_shell(n, rng):
    """Domed scutes: brown plates with pale growth rings round a darker centre."""
    f1, f2, _ = worley(n, 4, rng, 0.5)
    rings = 0.5 + 0.5 * np.sin(f1 * 28)
    img = shade(_fill(n, A["tortoise_shell"]), (0.75 + 0.2 * rings) * (0.9 + 0.2 * fbm(n, rng, 5, 3)))
    centre = f1 < 0.15
    img[centre] = shade(img[centre], 0.7)
    img[(f2 - f1) < 0.06] = _col((50, 40, 28))
    return img + speckle(n, rng, 5)[:, :, None]


# --------------------------------------------------------------------------- pet gear

def pet_fleece(n, rng):
    """Soft blue fleece with a faint paler check."""
    x, y = _xy(n)
    check = ((np.floor(x * 4) + np.floor(y * 4)) % 2)
    img = shade(_fill(n, A["pet_fleece"]), 0.9 + 0.08 * check + 0.12 * fbm(n, rng, 24, 2))
    return img + speckle(n, rng, 10)[:, :, None]


def kibble(n, rng):
    """A bowlful of round brown biscuits."""
    f1, f2, _ = worley(n, 10, rng, 0.7)
    img = shade(_fill(n, A["kibble"]), np.clip(1.3 - f1 * 1.4, 0.35, 1.2) * (0.9 + 0.2 * fbm(n, rng, 8, 2)))
    img[f1 > 0.42] = _col((60, 40, 26))
    return img + speckle(n, rng, 6)[:, :, None]


def carpet_post(n, rng):
    """Looped carpet, a little worn and scratched."""
    x, y = _xy(n)
    loops = 0.85 + 0.15 * np.sin(x * n * 0.9) * np.sin(y * n * 0.9)
    img = shade(_fill(n, A["carpet_post"]), loops * (0.9 + 0.2 * fbm(n, rng, 6, 3)))
    scratch = value_noise_aniso(n, 2, 30, rng) > 0.75
    img[scratch] *= 0.8
    return img + speckle(n, rng, 8)[:, :, None]


def plastic_teal(n, rng):
    img = shade(_fill(n, A["plastic_teal"]), 0.94 + 0.08 * fbm(n, rng, 3, 2))
    return img + speckle(n, rng, 3)[:, :, None]


def gravel_tank(n, rng):
    """Aquarium gravel: rounded pebbles in blue-grey, white and a few tinted ones."""
    f1, f2, idx = worley(n, 14, rng, 0.8)
    cols = np.array([A["gravel_tank"], (210, 214, 216), (90, 110, 130), (160, 120, 140), (110, 150, 120)], float)
    pick = (idx * 7) % len(cols)
    img = cols[pick]
    img = shade(img, np.clip(1.25 - f1 * 1.3, 0.4, 1.2))
    img[(f2 - f1) < 0.06] = _col((40, 44, 50))
    return img + speckle(n, rng, 5)[:, :, None]


PAINTERS = {name: fn for name, fn in globals().items()
            if callable(fn) and not name.startswith("_") and name in A}
