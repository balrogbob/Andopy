"""Road-sign shapes and designs shared by the sign geometry and the sign textures.

Each sign face is one tile of the "urban" atlas. SHAPES gives the outline of
the sign in tile coordinates (u right, v down, both 0..1); the geometry cuts
its plate to that outline and maps the same points to UVs, so the painted
design and the plate always match. Standard library only.
"""

import math


def _ngon(n, r=0.49, cx=0.5, cy=0.5, phase=0.0):
    return [(cx + r * math.cos(phase + 2 * math.pi * i / n), cy + r * math.sin(phase + 2 * math.pi * i / n))
            for i in range(n)]


def _rect(u0, v0, u1, v1):
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


# outline in tile space, listed clockwise on screen (u right, v down)
SHAPES = {
    "stop": _ngon(8, 0.49, phase=math.pi / 8),
    "yield": [(0.03, 0.08), (0.97, 0.08), (0.5, 0.92)],
    "speed": _ngon(16),
    "noentry": _ngon(16),
    "warning": [(0.5, 0.06), (0.97, 0.9), (0.03, 0.9)],
    "info": _ngon(16),
    "parking": _rect(0.04, 0.04, 0.96, 0.96),
    "crossing": _rect(0.04, 0.04, 0.96, 0.96),
    "noparking": _ngon(16),
    "street": _rect(0.0, 0.375, 1.0, 0.625),     # a 4:1 name plate across the middle of the tile
    "direction": _rect(0.0, 0.25, 1.0, 0.75),    # a 2:1 board
}

# real-world plate size (width, height) in metres
SIZES = {
    "stop": (0.75, 0.75), "yield": (0.9, 0.9), "speed": (0.6, 0.6), "noentry": (0.6, 0.6),
    "warning": (0.9, 0.9), "info": (0.6, 0.6), "parking": (0.6, 0.6), "crossing": (0.6, 0.6),
    "noparking": (0.6, 0.6), "street": (0.9, 0.225), "direction": (1.6, 0.8),
}

KINDS = list(SHAPES)

# Bands of the shop_sign tile (one shop name each), billboard and poster tiles:
# (u0, v0, u1, v1) regions a model picks from so one atlas offers several designs.
SHOP_SIGN_BANDS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]
BILLBOARD_HALVES = [(0.0, 0.0, 1.0, 0.5), (0.0, 0.5, 1.0, 1.0)]
POSTER_HALVES = [(0.0, 0.0, 0.5, 1.0), (0.5, 0.0, 1.0, 1.0)]

# Name boards with fixed words, four to a tile (row i is v from i/4 to (i+1)/4), so a
# building can show its own trade: urban "town_sign" / "town_sign_2" and rustic
# "sign_western" / "sign_western_2" hold the first and last four words of each list.
SIGN_ROWS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]
TOWN_SIGNS = ["DINER", "MOTEL", "GROCERY", "HARDWARE", "FEED+SEED", "TOWN HALL", "FIRE DEPT", "POST"]
WESTERN_SIGNS = ["SALOON", "HOTEL", "BANK", "SHERIFF", "GEN STORE", "LIVERY", "BARBER", "ASSAYER"]
# Hanging trade signs of the rustic "sign_medieval" tile: a 4 x 2 grid of pictures.
MEDIEVAL_SIGNS = ["tankard", "anvil", "loaf", "key", "boot", "fish", "horseshoe", "sword"]


def sign_slot(word, words, material):
    """(material, (u0, v0, u1, v1)) of `word`: its tile (`material` for the first
    four words, `material`_2 for the rest) and its row in that tile."""
    i = words.index(word)
    return (material if i < 4 else f"{material}_2"), SIGN_ROWS[i % 4]


def medieval_cell(name):
    """The (u0, v0, u1, v1) picture of a trade in the sign_medieval tile."""
    i = MEDIEVAL_SIGNS.index(name)
    c, r = i % 4, i // 4
    return c / 4, r / 2, (c + 1) / 4, (r + 1) / 2


def material(kind):
    return f"sign_{kind}"
