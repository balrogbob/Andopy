"""Damage states: battle-damaged textures and wrecks.

    damaged = damage.damaged_atlas(texgen.atlas_image(), amount=0.6)   # numpy
    hulk = damage.wreck(units.tank("heavy", 2), seed=1)                # stdlib

A wreck keeps the model's parts (so pivots still work) but knocks them about
by unit kind: turrets are thrown askew and guns droop, planes lie crashed on
the ground, ships list and settle, soldiers fall. Burnable surfaces turn to
the "char" material in patches. Draw wrecks with the damaged atlas for soot,
scorch marks and bullet holes on what is left.
"""

import math
import random

from . import atlas
from .mesh import Mesh, Model, centroid

BURNABLE = {"paint", "panel", "team", "insignia", "cloth", "canvas", "deck", "planks", "leaves", "pine", "palm",
            "glass", "glow", "window", "crate", "plaster", "camo_net", "roof_tile", "skin"}
# other atlases name their materials by kind: these prefixes burn too (cloth_red, wood_oak, thatch, ...)
BURNABLE_PREFIXES = ("cloth", "paint", "plaster", "thatch", "wood", "plank", "roof", "canvas", "leaves", "timber",
                     "leather", "hair", "skin", "banner", "rug", "straw", "hay")
# what burnt patches become, for atlases without a "char" material
CHARRED = ("char", "paint_black", "dark_wood", "iron")


def burnt_material(layout_name):
    """The material burnt patches use in an atlas layout."""
    slots = atlas.layout(layout_name).slots
    return next(m for m in CHARRED if m in slots)


def burnable(mat):
    return mat in BURNABLE or mat.startswith(BURNABLE_PREFIXES)


def _burn(mesh, rng, amount, salt, char="char"):
    """Swap burnable materials for char in patches (decided per 1.2 m cell)."""
    if amount <= 0:
        return mesh
    out = Mesh()
    cells = {}
    for tri in mesh.tris:
        mat = tri[6]
        if burnable(mat):
            c = centroid(tri[:3])
            k = (int(c[0] // 1.2), int(c[1] // 1.2), int(c[2] // 1.2))
            if k not in cells:
                cells[k] = random.Random(f"{salt}-{k}").random()
            if cells[k] < amount or mat in ("glass", "glow", "window"):
                mat = char
        out.tris.append(tri[:6] + (mat,))
    return out


def wreck(model, seed=0, burn=0.65):
    """A wrecked copy of a unit, prop or building model."""
    rng = random.Random(f"wreck-{model.name}-{seed}")
    kind = model.meta.get("kind", "prop")
    char = burnt_material(model.meta.get("atlas", "rts"))
    out = Model(model.name + "_wreck", dict(model.meta, wreck=True, wreck_seed=seed))
    root_offset, root_rot = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    if kind == "plane":
        lo, _ = model.world_mesh().bounds()
        root_offset = (0.0, -lo[1] - 0.4, 0.0)  # belly in the dirt
        root_rot = (rng.uniform(0.05, 0.15), rng.uniform(-0.5, 0.5), rng.uniform(-0.3, 0.3))
    elif kind == "boat":
        _, hi = model.world_mesh().bounds()
        root_offset = (0.0, -hi[1] * rng.uniform(0.2, 0.35), 0.0)
        root_rot = (rng.uniform(-0.12, 0.12), 0.0, rng.choice([-1, 1]) * rng.uniform(0.12, 0.25))
    elif kind == "soldier":
        root_rot = (-math.pi / 2 + 0.1, rng.uniform(-1, 1), 0.0)  # fallen on their back
        burn = 0.0
    elif kind == "tank":
        root_rot = (rng.uniform(-0.04, 0.04), 0.0, rng.uniform(-0.06, 0.06))

    for name, part in model.parts.items():
        offset, rot = part.offset, part.rot
        if part.parent is None:
            offset = tuple(a + b for a, b in zip(offset, root_offset))
            if kind == "soldier":
                offset = (offset[0], 0.15, offset[2])
            rot = tuple(a + b for a, b in zip(rot, root_rot))
        elif name.startswith("turret"):
            rot = (rot[0] + rng.uniform(-0.06, 0.06), rot[1] + rng.uniform(-0.8, 0.8), rot[2] + rng.uniform(-0.12, 0.12))
            offset = (offset[0] + rng.uniform(-0.25, 0.25), offset[1] - 0.05, offset[2] + rng.uniform(-0.2, 0.2))
        elif name.startswith("gun"):
            rot = (rot[0] + rng.uniform(0.12, 0.25), rot[1], rot[2])  # barrel droops
        elif name.startswith("prop") or name == "radar":
            rot = (rot[0], rot[1], rot[2] + rng.uniform(0, 3))
        mesh = _burn(part.mesh, rng, burn, f"{model.name}-{seed}-{name}", char)
        out.add(name, mesh, offset, rot, part.parent)
    return out


# --------------------------------------------------------------------------- textures

def damaged_atlas(image, amount=0.6, seed=0):
    """Soot, scorch marks, scratches, rust and bullet holes over an atlas
    (any RGB/RGBA uint8 array). amount 0..1. Needs numpy."""
    import numpy as np

    from .noise import fbm, rng_for, stretch, worley

    img = np.asarray(image)[:, :, :3].astype(float)
    h, w = img.shape[:2]
    size = max(h, w)
    rng = rng_for("damage", seed)
    soot = stretch(fbm(size, rng, 6, 5))[:h, :w]
    scorch = stretch(fbm(size, rng, 10, 4))[:h, :w]
    rust = stretch(fbm(size, rng, 14, 4))[:h, :w]
    out = img * (1.0 - 0.55 * amount * soot)[:, :, None]
    burnt = scorch > 1.0 - 0.45 * amount
    out[burnt] = out[burnt] * 0.25 + np.array([30.0, 26.0, 24.0]) * 0.75
    rusty = (rust > 1.0 - 0.3 * amount) & ~burnt
    out[rusty] = out[rusty] * 0.5 + np.array([130.0, 70.0, 36.0]) * 0.5
    # scratches: thin bright streaks
    streaks = stretch(fbm(size, rng, 8, 2, stretch=(12, 1)))[:h, :w]
    patches = stretch(fbm(size, rng, 5, 3))[:h, :w] > 1.0 - 0.35 * amount
    scratch = (np.abs(streaks - 0.5) < 0.003 + 0.004 * amount) & patches & ~burnt
    out[scratch] = out[scratch] * 0.75 + 45
    # bullet holes: dark dots with a light rim
    count = int(size * 0.4 * amount)
    f1, _, _ = worley(size, max(4, int(np.sqrt(count))), rng)
    f1 = f1[:h, :w]
    hole = f1 < 0.04  # one hole at each (jittered) cell centre
    rim = (f1 >= 0.04) & (f1 < 0.075)
    out[rim] = out[rim] * 0.6 + 90
    out[hole] = 18
    return np.clip(out, 0, 255).astype(np.uint8)
