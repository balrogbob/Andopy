"""Suburbs kit: houses, garages, sheds, garden fences and gates, yard props
and 8 m lot tiles (atlas layout "urban", shared with roads, city and
construction, so a street of houses, cars and road tiles is one texture).

Houses stand on y = 0 on the 2 m grid, centred on x, their front door facing
+z; the seed picks siding colour, roof, shutters, porch and chimney. meta:
footprint [w, d], floors, height, entrance (the front door's foot). Lot
tiles are 8 x 8 m centred on the origin like the road tiles, their street
edge at +z. Fences run along +x from x = 0 with end_a / end_b sockets.
Standard library only.
"""

import math

from .. import assembly as asm
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, flat_poly, sphere, translate, uv_density, wall
from ..registry import Param, register
from . import houses as H
from .kitbash import strut

LAYOUT = "urban"
SIDINGS = ["siding", "siding_blue", "siding_cream", "siding_sage", "white_paint", "brick", "brick_buff"]
ROOFS = ["shingle", "shingle_dark", "shingle_dark", "roof_tile"]
FLOOR_H = 2.8
PLINTH = 0.45


def _rng(*key):
    return H.rng_for("suburbs", *key)


def _cell(mat):
    return 1.0 if mat.startswith("brick") else 2.0


def _windows(m, rng, x0, x1, z, n, ys, count, shutters, skip=(), w=1.0, h=1.3, side=False):
    """`count` windows evenly along a wall (x0..x1 at z, facing n; side walls
    pass side=True and run along z) on every floor height in ys."""
    for y in ys:
        for k in range(count):
            s = x0 + (x1 - x0) * (k + 0.5) / count
            if any(abs(s - q) < w for q in skip):
                continue
            c = (z, y, s) if side else (s, y, z)
            H.window(m, c, n, w, h, "house_window", "white_paint", shutters)


def _box_house(m, rng, x0, z0, x1, z1, floors, wall_mat, y0=PLINTH):
    H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, y0, "concrete")
    top = y0 + floors * FLOOR_H
    H.walls(m, x0, z0, x1, z1, y0, top, wall_mat, _cell(wall_mat))
    return top


HOUSES = ["ranch", "two_storey", "cape", "split_level", "bungalow", "farmhouse", "townhouse", "modern"]


def house(variant="ranch", seed=0):
    """A detached house (townhouse: one terraced unit with party_a / party_b sockets)."""
    rng = _rng("house", variant, seed)
    wall_mat = rng.pick(SIDINGS)
    roof = rng.pick(ROOFS)
    shutters = "shutter" if rng.random() < 0.6 and not wall_mat.startswith("brick") else None
    m = Mesh()
    ent = (0.0, PLINTH, 0.0)
    with uv_density(1.0):
        if variant == "ranch":
            w, d = 14.0, 8.0
            x0, x1, z0, z1 = -w / 2, w / 2, -d / 2, d / 2
            top = _box_house(m, rng, x0, z0, x1, z1, 1, wall_mat)
            if rng.random() < 0.5:
                H.hip_roof(m, x0, z0, x1, z1, top, 1.6, roof)
            else:
                H.gable_roof(m, x0, z0, x1, z1, top, 1.6, roof, wall_mat)
            gx = x1 - 2.6                                   # garage door on the right
            H.decal(m, (gx, 1.15, z1), (0.0, 1.0), 4.2, 2.3, "garage_door")
            H.floor_slab(m, gx - 2.3, z1, gx + 2.3, z1 + 0.6, 0.0, 0.08, "concrete")
            door_x = -1.0
            H.door(m, (door_x, PLINTH, z1), (0.0, 1.0), 1.0, 2.1)
            _windows(m, rng, x0, gx - 2.4, z1, (0.0, 1.0), [PLINTH + 1.5], 3, shutters, skip=[door_x])
            _windows(m, rng, x0, x1, z0, (0.0, -1.0), [PLINTH + 1.5], 5, None)
            for xs, nx in ((x0, -1.0), (x1, 1.0)):
                _windows(m, rng, z0, z1, xs, (nx, 0.0), [PLINTH + 1.5], 2, None, side=True)
            ent = (door_x, PLINTH, z1)
        elif variant in ("two_storey", "farmhouse"):
            w, d = (10.0, 8.0) if variant == "two_storey" else (10.0, 7.0)
            x0, x1, z0, z1 = -w / 2, w / 2, -d / 2, d / 2
            if variant == "farmhouse":
                wall_mat = rng.pick(["white_paint", "siding_cream", "siding"])
                roof = rng.pick(["roof_metal", "shingle_dark"])
            top = _box_house(m, rng, x0, z0, x1, z1, 2, wall_mat)
            H.gable_roof(m, x0, z0, x1, z1, top, 2.6 if variant == "farmhouse" else 2.0, roof, wall_mat,
                         end_cell=_cell(wall_mat))
            H.door(m, (0.0, PLINTH, z1), (0.0, 1.0), 1.0, 2.1)
            ys = [PLINTH + 1.5, PLINTH + FLOOR_H + 1.4]
            _windows(m, rng, x0, x1, z1, (0.0, 1.0), ys[:1], 4, shutters, skip=[0.0])
            _windows(m, rng, x0, x1, z1, (0.0, 1.0), ys[1:], 3, shutters)
            _windows(m, rng, x0, x1, z0, (0.0, -1.0), ys, 3, None)
            for xs, nx in ((x0, -1.0), (x1, 1.0)):
                _windows(m, rng, z0, z1, xs, (nx, 0.0), ys, 2, None, side=True)
            if variant == "farmhouse" or rng.random() < 0.5:
                H.porch(m, x0, x1, z1, 2.4, PLINTH, 2.5, roof)
            H.chimney(m, x0 + 1.2, 0.0, top, top + 3.0, mat="brick")
            ent = (0.0, PLINTH, z1)
        elif variant == "cape":
            w, d = 10.0, 8.0
            x0, x1, z0, z1 = -w / 2, w / 2, -d / 2, d / 2
            top = _box_house(m, rng, x0, z0, x1, z1, 1, wall_mat)
            rise = 3.6
            H.gable_roof(m, x0, z0, x1, z1, top, rise, roof, wall_mat, end_cell=_cell(wall_mat))
            slope = rise / (d / 2)
            for dx in (-2.8, 2.8):                           # dormers on the front slope
                zf = z1 - 1.4
                yb = top + (z1 - zf) * slope - 0.3
                body = Mesh()
                H.walls(body, dx - 0.8, 0.0, dx + 0.8, zf, yb, yb + 1.5, wall_mat, _cell(wall_mat), sides="flr")
                H.gable_roof(body, dx - 0.8, 0.0, dx + 0.8, zf, yb + 1.5, 0.7, roof, wall_mat, ridge="z",
                             overhang=0.15, rake=0.1)
                H.window(body, (dx, yb + 0.8, zf), (0.0, 1.0), 0.8, 1.0, "house_window", "white_paint")
                m.merge(body)
            H.door(m, (0.0, PLINTH, z1), (0.0, 1.0), 1.0, 2.1)
            _windows(m, rng, x0, x1, z1, (0.0, 1.0), [PLINTH + 1.5], 4, shutters, skip=[0.0])
            _windows(m, rng, x0, x1, z0, (0.0, -1.0), [PLINTH + 1.5], 3, None)
            for xs, nx in ((x0, -1.0), (x1, 1.0)):
                _windows(m, rng, z0, z1, xs, (nx, 0.0), [PLINTH + 1.5, PLINTH + 3.8], 1, None, side=True)
            H.chimney(m, x1 - 1.0, 0.0, top, top + rise + 1.0)
            ent = (0.0, PLINTH, z1)
        elif variant == "split_level":
            # a one-storey wing on the left, a two-storey block on the right half a storey up
            top_a = _box_house(m, rng, -7.0, -4.0, 0.0, 4.0, 1, wall_mat)
            H.floor_slab(m, -0.1, -4.6, 6.1, 3.6, 0.0, PLINTH, "concrete")
            top_b = PLINTH + 2 * FLOOR_H
            H.walls(m, 0.0, -4.5, 6.0, 3.5, PLINTH, top_b, wall_mat, _cell(wall_mat), sides="fbr")
            H.walls(m, 0.0, -4.5, 6.0, -4.0, PLINTH, top_b, wall_mat, _cell(wall_mat), sides="l")
            H.walls(m, 0.0, 3.5, 6.0, 4.0, PLINTH, top_b, wall_mat, _cell(wall_mat), sides="l")
            H.walls(m, -0.01, -4.0, 0.0, 4.0, top_a, top_b, wall_mat, _cell(wall_mat), sides="l")
            H.gable_roof(m, -7.0, -4.0, 0.0, 4.0, top_a, 1.5, roof, wall_mat, rake=0.0)
            H.gable_roof(m, 0.0, -4.5, 6.0, 3.5, top_b, 1.6, roof, wall_mat, ridge="z")
            H.decal(m, (3.0, 1.15, 3.5), (0.0, 1.0), 4.2, 2.3, "garage_door")
            H.door(m, (-1.0, PLINTH, 4.0), (0.0, 1.0), 1.0, 2.1)
            _windows(m, rng, -7.0, -1.6, 4.0, (0.0, 1.0), [PLINTH + 1.5], 2, shutters)
            _windows(m, rng, 0.0, 6.0, 3.5, (0.0, 1.0), [PLINTH + FLOOR_H + 1.4], 2, shutters)
            _windows(m, rng, -7.0, 6.0, -4.0, (0.0, -1.0), [PLINTH + 1.5], 4, None)
            ent = (-1.0, PLINTH, 4.0)
        elif variant == "bungalow":
            w, d = 8.0, 10.0
            x0, x1, z0, z1 = -w / 2, w / 2, -d / 2, d / 2
            top = _box_house(m, rng, x0, z0, x1, z1, 1, wall_mat)
            H.gable_roof(m, x0, z0, x1, z1, top, 1.8, roof, wall_mat, ridge="z", overhang=0.6, rake=0.6,
                         end_cell=_cell(wall_mat))
            # a deep front porch under its own low gable, stone-footed posts
            H.floor_slab(m, x0, z1, x1, z1 + 2.6, 0.0, PLINTH, "stone", "planks")
            for x in (x0 + 0.3, x1 - 0.3):
                m.merge(box(0.5, 1.0, 0.5, "stone", center=(x, PLINTH + 0.5, z1 + 2.3)))
                m.merge(box(0.28, 1.4, 0.28, "white_paint", center=(x, PLINTH + 1.7, z1 + 2.3)))
            H.gable_roof(m, x0, z1, x1, z1 + 2.6, PLINTH + 2.4, 1.2, roof, "white_paint", ridge="z", overhang=0.4,
                         rake=0.1)
            H.door(m, (1.2, PLINTH, z1), (0.0, 1.0), 1.0, 2.1)
            _windows(m, rng, x0, x1 - 1.0, z1, (0.0, 1.0), [PLINTH + 1.5], 2, shutters, skip=[1.2])
            for xs, nx in ((x0, -1.0), (x1, 1.0)):
                _windows(m, rng, z0, z1, xs, (nx, 0.0), [PLINTH + 1.5], 3, None, side=True)
            H.chimney(m, x0, -1.0, 0.0, top + 2.6, w=0.8, d=1.2, mat="stone")
            ent = (1.2, PLINTH, z1)
        elif variant == "townhouse":
            w, d = 6.0, 10.0
            wall_mat = rng.pick(["brick", "brick_buff", "brick", "siding_cream"])
            x0, x1, z0, z1 = -w / 2, w / 2, -d / 2, d / 2
            top = _box_house(m, rng, x0, z0, x1, z1, 3, wall_mat)
            H.flat_roof(m, x0, z0, x1, z1, top, "roof_tar", 0.6, wall_mat)
            H.floor_slab(m, -1.0, z1, 1.8, z1 + 1.2, 0.0, PLINTH + 0.3, "stone")       # stoop
            H.door(m, (0.4, PLINTH + 0.3, z1), (0.0, 1.0), 1.0, 2.2, trim="stone")
            ys = [PLINTH + FLOOR_H + 1.4, PLINTH + 2 * FLOOR_H + 1.4]
            _windows(m, rng, x0, x1, z1, (0.0, 1.0), ys, 2, None)
            H.window(m, (-1.8, PLINTH + 1.5, z1), (0.0, 1.0), 1.4, 1.4, "house_window", "stone")
            _windows(m, rng, x0, x1, z0, (0.0, -1.0), [PLINTH + 1.5] + ys, 2, None)
            m.merge(box(w + 0.2, 0.25, 0.3, "stone", center=(0.0, top - 0.1, z1 + 0.1)))  # cornice
            ent = (0.4, PLINTH + 0.3, z1)
        elif variant == "modern":
            wall_mat = rng.pick(["white_paint", "plaster", "siding_sage"])
            top = _box_house(m, rng, -6.0, -4.0, 2.0, 4.0, 1, wall_mat)
            H.flat_roof(m, -6.0, -4.0, 2.0, 4.0, top, "roof_tar", 0.25, wall_mat)
            H.floor_slab(m, 1.9, -4.1, 6.1, 4.1, 0.0, PLINTH, "concrete")
            top2 = PLINTH + 2 * FLOOR_H
            H.walls(m, 2.0, -4.0, 6.0, 4.0, PLINTH, top2, "planks", 2.0)
            H.shed_roof(m, 2.0, -4.0, 6.0, 4.0, top2, 1.2, "roof_metal", "planks", trim="gunmetal")
            m.merge(box(6.0, 2.2, 0.05, "office_glass", center=(-3.0, PLINTH + 1.25, 4.0)))  # glass front
            m.merge(box(2.4, 2.6, 0.05, "office_glass", center=(4.0, PLINTH + FLOOR_H + 1.4, 4.0)))
            H.door(m, (1.2, PLINTH, 4.0), (0.0, 1.0), 1.0, 2.2, "door", "gunmetal")
            H.decal(m, (4.0, 1.15, 4.0), (0.0, 1.0), 3.0, 2.3, "garage_door")
            m.merge(box(4.0, 0.1, 1.6, "white_paint", center=(4.0, PLINTH + 2.5, 4.8)))   # canopy
            ent = (1.2, PLINTH, 4.0)
        else:
            raise ValueError(variant)
    b = m.bounds()
    mod = H.one(f"house_{variant}_{seed}", m, "building", LAYOUT,
                footprint=[round(b[1][0] - b[0][0], 2), round(b[1][2] - b[0][2], 2)],
                height=round(b[1][1], 2), entrance=list(ent))
    if variant == "townhouse":
        asm.add_socket(mod, "party_a", (-3.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.5)
        asm.add_socket(mod, "party_b", (3.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.5)
    return mod


GARAGES = ["single", "double", "carport", "workshop"]


def garage(variant="double", seed=0):
    rng = _rng("garage", variant, seed)
    wall_mat = rng.pick(SIDINGS)
    roof = rng.pick(ROOFS)
    m = Mesh()
    with uv_density(1.0):
        if variant == "carport":
            H.floor_slab(m, -3.0, -3.0, 3.0, 3.0, 0.0, 0.1, "concrete")
            H.posts(m, (-2.8, 2.8), 2.8, 0.1, 2.5, 0.08)
            H.posts(m, (-2.8, 2.8), -2.8, 0.1, 2.5, 0.08)
            H.gable_roof(m, -3.0, -3.0, 3.0, 3.0, 2.5, 0.8, roof, "white_paint", ridge="z", overhang=0.3)
        else:
            w = {"single": 4.0, "double": 6.0, "workshop": 8.0}[variant]
            x0, x1, z0, z1 = -w / 2, w / 2, -3.0, 3.0
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.15, "concrete")
            H.walls(m, x0, z0, x1, z1, 0.15, 2.8, wall_mat, _cell(wall_mat))
            H.gable_roof(m, x0, z0, x1, z1, 2.8, 1.2 if w < 7 else 1.8, roof, wall_mat, ridge="z",
                         end_cell=_cell(wall_mat))
            doors = 1 if variant == "single" else 2 if variant == "workshop" else 1
            dw = 2.6 if variant == "single" else 4.8 if variant == "double" else 2.8
            for k in range(doors):
                cx = 0.0 if doors == 1 else (k - 0.5) * 3.6
                H.decal(m, (cx, 1.25, z1), (0.0, 1.0), dw, 2.2, "garage_door")
            H.door(m, (x1, 0.15, 0.0), (1.0, 0.0), 0.9, 2.0, "door")
            H.window(m, (x0, 1.6, 0.0), (-1.0, 0.0), 0.8, 0.9, "house_window", "white_paint")
    return H.one(f"garage_{variant}_{seed}", m, "building", LAYOUT)


SHEDS = ["garden", "barn", "metal", "greenhouse", "playhouse"]


def shed(variant="garden", seed=0):
    rng = _rng("shed", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        if variant == "greenhouse":
            H.floor_slab(m, -1.6, -1.2, 1.6, 1.2, 0.0, 0.3, "brick")
            m.merge(box(3.1, 1.6, 2.3, "glass", center=(0.0, 1.1, 0.0)))
            for x in (-1.55, 0.0, 1.55):
                for z in (-1.15, 1.15):
                    m.merge(box(0.05, 1.6, 0.05, "white_paint", center=(x, 1.1, z)))
            H.gable_roof(m, -1.55, -1.15, 1.55, 1.15, 1.9, 0.8, "glass", "glass", overhang=0.05, rake=0.02,
                         thick=0.04, trim="white_paint", under="glass")
            m.merge(box(3.2, 0.06, 0.06, "white_paint", center=(0.0, 2.72, 0.0)))     # ridge bar
            H.decal(m, (0.0, 1.05, 1.15), (0.0, 1.0), 0.8, 1.8, "glass")
        else:
            w, d = {"garden": (2.4, 1.8), "barn": (3.0, 2.4), "metal": (2.4, 2.0), "playhouse": (1.8, 1.6)}[variant]
            x0, x1, z0, z1 = -w / 2, w / 2, -d / 2, d / 2
            wall_mat = {"garden": "planks", "barn": "barn_red", "metal": "roof_metal",
                        "playhouse": rng.pick(["siding_blue", "siding_cream", "white_paint"])}[variant]
            H.floor_slab(m, x0 - 0.05, z0 - 0.05, x1 + 0.05, z1 + 0.05, 0.0, 0.12, "planks")
            wh = 1.9 if variant != "playhouse" else 1.4
            H.walls(m, x0, z0, x1, z1, 0.12, wh, wall_mat, 1.0)
            roof = {"garden": "shingle_dark", "barn": "shingle", "metal": "roof_metal", "playhouse": "roof_tile"}[
                variant]
            if variant == "barn":
                H.gambrel_roof(m, x0, z0, x1, z1, wh, 1.4, roof, wall_mat, overhang=0.15, end_cell=1.0)
            else:
                H.gable_roof(m, x0, z0, x1, z1, wh, 0.9 if variant != "metal" else 0.4, roof, wall_mat,
                             ridge="z" if variant != "metal" else "x", overhang=0.15, rake=0.1, end_cell=1.0,
                             trim="white_paint" if variant != "metal" else "galvanised")
            dw = 1.2 if variant == "barn" else 0.8
            H.door(m, (0.0, 0.12, z1), (0.0, 1.0), dw, 1.7 if variant != "playhouse" else 1.2,
                   "planks" if variant != "metal" else "roof_metal", "white_paint")
            if variant in ("garden", "playhouse"):
                H.window(m, (x1, 1.1, 0.0), (1.0, 0.0), 0.6, 0.6, "house_window", "white_paint",
                         shutters="shutter" if variant == "playhouse" else None)
    return H.one(f"shed_{variant}_{seed}", m, "building", LAYOUT)


FENCES = ["picket", "privacy", "hedge", "low_wall", "post_rail", "picket_gate"]


def fence(variant="picket", seed=0, length=0.0):
    """A run along +x from x = 0, its face to +z. picket_gate: a 1 m gate between two posts that swings open."""
    rng = _rng("fence", variant, seed)
    L = length or {"picket": 4.0, "privacy": 4.0, "hedge": 4.0, "low_wall": 4.0, "post_rail": 6.0,
                   "picket_gate": 1.4}[variant]
    m = H.model(f"fence_{variant}_{seed}", "fence", LAYOUT, length=L)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        if variant in ("picket", "picket_gate"):
            hgt = 1.0
            posts = [0.0, L] if variant == "picket_gate" else [L * k / max(1, round(L / 2.0)) for k in
                                                               range(max(1, round(L / 2.0)) + 1)]
            for x in posts:
                body.merge(box(0.1, hgt + 0.15, 0.1, "white_paint", center=(x, (hgt + 0.15) / 2, 0.0)))
                body.merge(box(0.14, 0.05, 0.14, "white_paint", center=(x, hgt + 0.17, 0.0)))
            if variant == "picket":
                _pickets(body, 0.05, L - 0.05, hgt)
            else:
                leaf = Mesh()
                _pickets(leaf, 0.0, L - 0.16, hgt)
                leaf.merge(box(0.03, 0.03, 0.03, "metal", center=(L - 0.25, 0.75, 0.04)))
                m.add("leaf", leaf, offset=(0.08, 0.0, 0.0), parent="body")
                H.joint(m, "leaf", "y", -1.4, 0.0)
        elif variant == "privacy":
            hgt = 1.8
            n = max(1, round(L / 2.0))
            for k in range(n + 1):
                x = L * k / n
                body.merge(box(0.12, hgt + 0.1, 0.12, "planks", center=(x, (hgt + 0.1) / 2, -0.06)))
            for y in (0.3, hgt - 0.3):
                body.merge(box(L, 0.08, 0.04, "planks", center=(L / 2, y, -0.03)))
            boards = max(1, int(L / 0.15))
            for k in range(boards):
                x = (k + 0.5) * L / boards
                tone = rng.uniform(0.95, 1.0)
                body.merge(box(L / boards - 0.008, hgt * tone, 0.02, "planks", center=(x, hgt * tone / 2 + 0.05, 0.01)))
        elif variant == "hedge":
            hgt = rng.uniform(1.0, 1.6)
            body.merge(S.bevel_box(L, hgt, 0.9, 0.15, "hedge", (L / 2, hgt / 2, 0.0)))
        elif variant == "low_wall":
            hgt = 0.7
            H.walls(body, 0.0, -0.15, L, 0.15, 0.0, hgt, "brick", 1.0)
            body.merge(box(L + 0.06, 0.08, 0.38, "concrete", center=(L / 2, hgt + 0.04, 0.0)))
        elif variant == "post_rail":
            n = max(1, round(L / 2.5))
            for k in range(n + 1):
                x = L * k / n
                body.merge(box(0.14, 1.3, 0.14, "planks", center=(x, 0.65, 0.0)))
            for y in (0.45, 0.85, 1.2):
                body.merge(box(L, 0.1, 0.05, "planks", center=(L / 2, y, 0.08)))
        else:
            raise ValueError(variant)
    H.run_sockets(m, L)
    return m


def _pickets(mesh, x0, x1, hgt, z=0.0):
    for y in (0.25, hgt - 0.25):
        mesh.merge(box(x1 - x0, 0.07, 0.03, "white_paint", center=((x0 + x1) / 2, y, z - 0.03)))
    count = max(1, int((x1 - x0) / 0.14))
    for k in range(count):
        x = x0 + (k + 0.5) * (x1 - x0) / count
        mesh.merge(box(0.08, hgt - 0.12, 0.02, "white_paint", center=(x, (hgt - 0.12) / 2 + 0.04, z)))


def fence_clips(variant, seed):
    if variant == "picket_gate":
        return asm.joint_clips(lambda: fence(variant, seed), 8, 4, "open")
    return H.idle(lambda: fence(variant, seed))


YARD = ["mailbox", "pool", "above_ground_pool", "playset", "trampoline", "bbq", "patio_set", "doghouse",
        "basketball_hoop", "garden_bed", "birdbath", "lawn_mower"]


def yard_prop(variant="mailbox", seed=0):
    rng = _rng("yard", variant, seed)
    m = H.model(f"yard_{variant}_{seed}", "prop", LAYOUT)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        if variant == "mailbox":
            body.merge(box(0.1, 1.05, 0.1, "planks", center=(0.0, 0.52, 0.0)))
            body.merge(S.bevel_box(0.22, 0.22, 0.5, 0.06, rng.pick(["metal", "car_black", "white_paint"]),
                                   (0.0, 1.15, 0.05)))
            body.merge(box(0.02, 0.2, 0.06, "car_red", center=(0.12, 1.25, -0.05)))
        elif variant == "pool":
            # an inground pool 4 x 8 m: coping, tiled walls, water a little below the deck
            for x0, z0, x1, z1 in ((-2.8, -4.8, 2.8, -4.0), (-2.8, 4.0, 2.8, 4.8), (-2.8, -4.0, -2.0, 4.0),
                                   (2.0, -4.0, 2.8, 4.0)):
                flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], 0.06, "paving", cell=1.0, mesh=body)
            H.walls(body, -2.8, -4.8, 2.8, 4.8, 0.0, 0.06, "paving", 1.0)
            for (ax, az), (bx, bz), out in (((-2.0, -4.0), (2.0, -4.0), (0.0, -3.0)), ((2.0, 4.0), (-2.0, 4.0),
                                                                                         (0.0, 3.0)),
                                            ((-2.0, 4.0), (-2.0, -4.0), (-1.0, 0.0)), ((2.0, -4.0), (2.0, 4.0),
                                                                                        (1.0, 0.0))):
                wall((ax, az), (bx, bz), -1.4, 0.06, "pool_tile", cell=(1.0, 1.46), outside=out, mesh=body,
                     v_origin=-1.4)
            flat_poly([(-2.0, -4.0), (2.0, -4.0), (2.0, 4.0), (-2.0, 4.0)], -0.12, "water", cell=2.0, mesh=body)
            body.merge(box(0.5, 0.02, 0.06, "metal", center=(1.5, 0.5, -3.95)))       # ladder rails
            for sx in (1.3, 1.7):
                body.merge(cylinder(0.025, 0.025, 1.0, "metal", 6, "y", (sx, 0.4, -3.9)))
        elif variant == "above_ground_pool":
            r = 2.2
            body.merge(S.lathe([(r, 0.0), (r, 1.2), (r - 0.06, 1.2), (r - 0.06, 0.05)], 20, "plastic_blue",
                               caps=False))
            body.merge(S.lathe([(r + 0.05, 1.15), (r + 0.12, 1.2), (r + 0.12, 1.25), (r - 0.1, 1.25)], 20,
                               "white_paint", caps=False))
            body.merge(cylinder(r - 0.06, r - 0.06, 0.02, "water", 20, "y", (0.0, 1.05, 0.0)))
        elif variant == "playset":
            # an A-frame swing set with two swings (parts on joints) and a slide off a deck
            for x in (-2.0, 2.0):
                for sz in (-1, 1):
                    body.merge(strut((x, 0.0, sz * 0.9), (x, 2.3, 0.0), 0.1, "planks"))
            body.merge(cylinder(0.06, 0.06, 4.3, "metal", 8, "x", (0.0, 2.3, 0.0)))
            for k, x in enumerate((-1.0, 0.6)):
                seat = Mesh()
                for sx in (-0.2, 0.2):
                    seat.merge(box(0.015, 1.75, 0.015, "metal", center=(sx, -0.9, 0.0)))
                seat.merge(box(0.5, 0.04, 0.2, rng.pick(["plastic_green", "plastic_blue", "car_red"]),
                               center=(0.0, -1.8, 0.0)))
                m.add(f"swing_{k}", seat, offset=(x, 2.3, 0.0), parent="body")
                H.joint(m, f"swing_{k}", "x", -0.5, 0.5)
            H.floor_slab(body, 2.4, -0.8, 3.9, 0.8, 1.2, 1.3, "planks")
            H.posts(body, (2.5, 3.8), 0.7, 0.0, 1.2, 0.06, "planks")
            H.posts(body, (2.5, 3.8), -0.7, 0.0, 1.2, 0.06, "planks")
            body.merge(strut((3.9, 1.25, 0.0), (5.6, 0.25, 0.0), 0.5, "plastic_green"))
        elif variant == "trampoline":
            r = 1.8
            body.merge(S.lathe([(r, 0.85), (r + 0.1, 0.9), (r, 0.95), (0.0, 0.92)], 20, "plastic_blue",
                               seg_mats=["plastic_blue", "plastic_blue", "rubber"], caps=False))
            for k in range(6):
                a = 2 * math.pi * k / 6
                x, z = (r + 0.05) * math.cos(a), (r + 0.05) * math.sin(a)
                body.merge(cylinder(0.03, 0.03, 0.9, "galvanised", 6, "y", (x, 0.45, z)))
                body.merge(cylinder(0.02, 0.02, 1.6, "galvanised", 6, "y", (x, 1.7, z)))
            body.merge(S.lathe([(r + 0.05, 0.95), (r + 0.05, 2.5)], 20, "netting", caps=False))
            body.merge(S.lathe([(r + 0.05, 2.5), (r + 0.05, 0.95)], 20, "netting", caps=False))
        elif variant == "bbq":
            body.merge(sphere(0.35, "car_black", 5, 10, (0.0, 0.85, 0.0)))
            body.merge(cylinder(0.36, 0.36, 0.02, "metal", 12, "y", (0.0, 0.85, 0.0)))
            for k in range(3):
                a = 2 * math.pi * k / 3
                body.merge(strut((0.0, 0.7, 0.0), (0.4 * math.cos(a), 0.0, 0.4 * math.sin(a)), 0.03, "metal"))
            body.merge(cylinder(0.05, 0.05, 0.06, "metal", 6, "y", (0.0, 1.22, 0.0)))
        elif variant == "patio_set":
            body.merge(cylinder(0.55, 0.55, 0.04, "white_paint", 12, "y", (0.0, 0.74, 0.0)))
            body.merge(cylinder(0.03, 0.03, 0.74, "metal", 6, "y", (0.0, 0.37, 0.0)))
            body.merge(cylinder(0.025, 0.025, 2.3, "metal", 6, "y", (0.0, 1.15, 0.0)))
            canopy = rng.pick(["awning_red", "awning_green", "awning_blue"])
            body.merge(S.lathe([(1.3, 1.95), (0.0, 2.3)], 8, canopy, caps=False))
            body.merge(S.lathe([(0.0, 2.29), (1.3, 1.94)], 8, canopy, caps=False))
            for k in range(4):
                a = 2 * math.pi * k / 4 + 0.4
                cx, cz = 0.95 * math.cos(a), 0.95 * math.sin(a)
                body.merge(box(0.45, 0.05, 0.45, "white_paint", center=(cx, 0.45, cz)))
                body.merge(box(0.45, 0.45, 0.05, "white_paint", center=(cx * 1.2, 0.7, cz * 1.2)))
        elif variant == "doghouse":
            H.walls(body, -0.5, -0.6, 0.5, 0.6, 0.0, 0.7, "planks", 1.0)
            H.gable_roof(body, -0.5, -0.6, 0.5, 0.6, 0.7, 0.45, "shingle", "planks", ridge="z", overhang=0.1,
                         rake=0.08, end_cell=1.0)
            H.decal(body, (0.0, 0.3, 0.6), (0.0, 1.0), 0.4, 0.5, "char")
        elif variant == "basketball_hoop":
            body.merge(cylinder(0.3, 0.3, 0.6, "plastic_grey", 10, "y", (0.0, 0.3, -0.5)))
            body.merge(cylinder(0.05, 0.05, 3.1, "metal", 8, "y", (0.0, 1.85, -0.5)))
            body.merge(box(1.1, 0.75, 0.04, "white_paint", center=(0.0, 3.2, -0.3)))
            body.merge(S.lathe([(0.23, 3.05), (0.25, 3.05), (0.25, 3.07), (0.23, 3.07)], 12, "orange",
                               center=(0.0, 0.0, -0.05), caps=False))
            body.merge(S.lathe([(0.23, 3.04), (0.15, 2.7)], 12, "netting", center=(0.0, 0.0, -0.05), caps=False))
        elif variant == "garden_bed":
            H.walls(body, -1.0, -0.5, 1.0, 0.5, 0.0, 0.35, "planks", 1.0)
            flat_poly([(-1.0, -0.5), (1.0, -0.5), (1.0, 0.5), (-1.0, 0.5)], 0.3, "flowers", cell=1.0, mesh=body)
            for k in range(6):
                body.merge(sphere(0.14, "hedge", 3, 5, (rng.uniform(-0.8, 0.8), 0.38, rng.uniform(-0.3, 0.3))))
        elif variant == "birdbath":
            body.merge(S.lathe([(0.2, 0.0), (0.12, 0.08), (0.07, 0.7), (0.35, 0.85), (0.38, 0.92), (0.0, 0.9)],
                               12, "concrete"))
            body.merge(cylinder(0.32, 0.32, 0.01, "water", 12, "y", (0.0, 0.89, 0.0)))
        elif variant == "lawn_mower":
            body.merge(S.bevel_box(0.5, 0.25, 0.6, 0.05, "car_red", (0.0, 0.25, 0.0)))
            body.merge(cylinder(0.1, 0.1, 0.2, "gunmetal", 8, "y", (0.0, 0.45, 0.05)))
            for sx in (-0.27, 0.27):
                for sz in (-0.22, 0.22):
                    body.merge(H.wheel(0.09, 0.05), translate(sx, 0.09, sz))
            body.merge(strut((-0.2, 0.3, -0.25), (-0.2, 0.95, -0.75), 0.025, "metal"))
            body.merge(strut((0.2, 0.3, -0.25), (0.2, 0.95, -0.75), 0.025, "metal"))
            body.merge(cylinder(0.02, 0.02, 0.45, "rubber", 6, "x", (0.0, 0.95, -0.75)))
        else:
            raise ValueError(variant)
    return m


def yard_clips(variant, seed):
    if variant == "playset":
        return asm.joint_clips(lambda: yard_prop(variant, seed), 8, 6, "swing")
    return H.idle(lambda: yard_prop(variant, seed))


LOTS = ["lawn", "driveway", "front_walk", "garden", "patio", "corner"]


def lot(variant="lawn", seed=0):
    """An 8 x 8 m tile of yard, its street edge at +z, top surface at y = 0.05."""
    rng = _rng("lot", variant, seed)
    m = Mesh()
    top = 0.05
    with uv_density(1.0):
        H.walls(m, -4.0, -4.0, 4.0, 4.0, 0.0, top, "dirt", 1.0)
        holes = []
        if variant == "driveway":
            holes.append((-1.6, -4.0, 1.6, 4.0, "concrete"))
        elif variant == "front_walk":
            holes.append((-0.6, -4.0, 0.6, 4.0, "paving"))
        elif variant == "patio":
            holes.append((-3.0, -3.0, 3.0, 1.0, "paving"))
        elif variant == "corner":
            holes.append((-4.0, 2.0, 4.0, 4.0, "paving"))
            holes.append((2.0, -4.0, 4.0, 2.0, "paving"))
        _ground_with(m, holes, top)
        if variant == "garden":
            for x0, z0, x1, z1 in ((-3.5, -3.5, 3.5, -2.3), (-3.5, -2.3, -2.3, 2.0)):
                flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], top + 0.06, "flowers", cell=1.0, mesh=m)
                H.walls(m, x0, z0, x1, z1, top, top + 0.06, "mulch", 1.0)
            for k in range(4):
                m.merge(sphere(0.4, "hedge", 4, 6, (rng.uniform(-3, 3), top + 0.4, -2.9)))
        if variant == "patio":
            H.walls(m, -3.0, -3.0, 3.0, 1.0, top, top + 0.03, "paving", 1.0)
    return H.one(f"lot_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


def _ground_with(m, rects, top):
    """Lawn over the tile except the given rectangles, which get their own surface."""
    xs = sorted({-4.0, 4.0} | {r[0] for r in rects} | {r[2] for r in rects})
    zs = sorted({-4.0, 4.0} | {r[1] for r in rects} | {r[3] for r in rects})
    for i in range(len(xs) - 1):
        for j in range(len(zs) - 1):
            cx, cz = (xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
            mat = "lawn"
            for r in rects:
                if r[0] <= cx <= r[2] and r[1] <= cz <= r[3]:
                    mat = r[4]
            flat_poly([(xs[i], zs[j]), (xs[i + 1], zs[j]), (xs[i + 1], zs[j + 1]), (xs[i], zs[j + 1])], top, mat,
                      cell=2.0 if mat == "lawn" else 1.0, mesh=m)


_YARD = ("suburbs", "prop")
register("suburbs", "house", house, HOUSES, ("suburbs", "building", "house"), LAYOUT,
         doc="ranch, two-storey, cape, split-level, bungalow, farmhouse, townhouse and modern houses")
register("suburbs", "garage", garage, GARAGES, ("suburbs", "building"), LAYOUT)
register("suburbs", "shed", shed, SHEDS, ("suburbs", "building"), LAYOUT)
register("suburbs", "fence", fence, FENCES, ("suburbs", "fence"), LAYOUT, clips=fence_clips,
         params={"length": Param(0.0, 0.0, 30.0, "run length in metres (0: one panel)")})
register("suburbs", "yard_prop", yard_prop, YARD, _YARD, LAYOUT, clips=yard_clips)
register("suburbs", "lot", lot, LOTS, ("suburbs", "tile"), LAYOUT)
