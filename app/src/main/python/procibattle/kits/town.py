"""Town kit: a modern rural small town (atlas layout "urban", shared with
roads, city, construction and suburbs). Main-street buildings with painted
sign boards, farm buildings, a tractor and hay wagon, farm props, farm
fences and gates, and 8 m field tiles.

Buildings stand on y = 0 centred on x with their street front facing +z.
Sign boards show one of signs.TOWN_SIGNS. The tractor and wagon have wheel
parts and a "drive" clip; the windpump's rotor, the pump jack's beam and the
cattle gate move in their own clips. Field tiles are 8 x 8 m like the lot
and road tiles, top surface at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import shapes as S
from .. import signs
from ..mesh import Mesh, box, matmul, cylinder, flat_poly, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from .kitbash import strut

LAYOUT = "urban"
TAU = 2 * math.pi
FRONT = (0.0, 1.0)


def _rng(*key):
    return H.rng_for("town", *key)


def _cell(mat):
    return 1.0 if mat.startswith("brick") else 2.0


def _sign(m, word, x, y, z, w, h=0.8, board="gunmetal", n=FRONT):
    """A sign board on a wall facing n, showing `word` from TOWN_SIGNS."""
    ang = math.atan2(n[0], n[1])
    m.merge(box(w, h, 0.16, board), matmul(translate(x + n[0] * 0.08, y, z + n[1] * 0.08), rot_y(ang)))
    mat, uv = signs.sign_slot(word, signs.TOWN_SIGNS, "town_sign")
    H.decal(m, (x + n[0] * 0.16, y, z + n[1] * 0.16), n, w - 0.15, h - 0.15, mat, uv)


def _pole_sign(m, word, x, z, height, w=3.0, h=1.2):
    """A sign on two posts, readable from +z and -z."""
    for sx in (-w / 2 + 0.2, w / 2 - 0.2):
        m.merge(box(0.16, height, 0.16, "gunmetal", center=(x + sx, height / 2, z)))
    m.merge(box(w, h, 0.25, "gunmetal", center=(x, height + h / 2 - 0.2, z)))
    mat, uv = signs.sign_slot(word, signs.TOWN_SIGNS, "town_sign")
    for nz in (1.0, -1.0):
        H.decal(m, (x, height + h / 2 - 0.2, z + nz * 0.125), (0.0, nz), w - 0.2, h - 0.2, mat, uv)


def _storefront(m, rng, x0, x1, z0, z1, floors, wall_mat, word, floor_h=3.6, upper_h=3.0):
    """A main-street block: shop windows under an awning and a sign board,
    windows on the floors above and a flat roof behind a parapet."""
    H.floor_slab(m, x0 - 0.05, z0 - 0.05, x1 + 0.05, z1 + 0.05, 0.0, 0.15, "concrete")
    top = 0.15 + floor_h + (floors - 1) * upper_h
    H.walls(m, x0, z0, x1, z1, 0.15, top, wall_mat, _cell(wall_mat))
    bays = max(1, round((x1 - x0) / 3.0))
    bw = (x1 - x0) / bays
    for k in range(bays):
        H.decal(m, (x0 + (k + 0.5) * bw, 1.75, z1), FRONT, bw - 0.4, 2.9, "shopfront")
    _sign(m, word, (x0 + x1) / 2, 3.45, z1, min(x1 - x0 - 0.6, 6.0))
    if rng.random() < 0.7:
        H.awning(m, x0 + 0.3, x1 - 0.3, z1 + 0.02, 3.0, 1.3, 0.6, rng.pick(["awning_red", "awning_green",
                                                                             "awning_blue"]))
    for f in range(1, floors):
        y = 0.15 + floor_h + (f - 1) * upper_h + 1.5
        for k in range(bays):
            H.window(m, (x0 + (k + 0.5) * bw, y, z1), FRONT, 1.0, 1.5, "house_window", "stone")
    H.flat_roof(m, x0, z0, x1, z1, top, "roof_tar", 0.8, wall_mat, "stone", _cell(wall_mat))
    m.merge(box(x1 - x0 + 0.3, 0.3, 0.35, "stone", center=((x0 + x1) / 2, top + 0.55, z1 + 0.05)))  # cornice
    return top


BUILDINGS = ["diner", "motel", "grocery", "hardware", "feed_store", "town_hall", "fire_station", "post_office",
             "church", "gas_station"]


def building(variant="diner", seed=0):
    """A main-street building: its street front faces +z."""
    rng = _rng("building", variant, seed)
    m = Mesh()
    ent = (0.0, 0.15, 0.0)
    with uv_density(1.0):
        if variant == "diner":
            x0, x1, z0, z1 = -6.0, 6.0, -3.5, 3.5
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.4, "concrete")
            top = 3.6
            H.walls(m, x0, z0, x1, z1, 0.4, top, "galvanised", 1.0)
            for x in (x0, x1):                                   # rounded ends
                m.merge(cylinder(z1, z1, top - 0.4, "galvanised", 12, "y", (x, (top + 0.4) / 2, 0.0)))
            m.merge(box(x1 - x0 - 1.0, 1.2, 0.05, "office_glass", center=(0.4, 1.9, z1 + 0.01)))
            band = rng.pick(["car_red", "car_blue", "car_green"])
            for y in (1.15, 2.65):
                m.merge(box(x1 - x0, 0.22, 0.06, band, center=(0.0, y, z1 + 0.02)))
            H.flat_roof(m, x0, z0, x1, z1, top, "roof_tar", 0.3, "galvanised", "galvanised", 1.0)
            for x in (x0, x1):
                m.merge(cylinder(z1, z1, 0.02, "roof_tar", 12, "y", (x, top + 0.01, 0.0)))
            H.door(m, (-4.6, 0.4, z1), FRONT, 1.0, 2.1, "door", "galvanised")
            H.floor_slab(m, -5.4, z1, -3.8, z1 + 0.9, 0.0, 0.2, "concrete")
            _pole_sign(m, "DINER", 4.0, z1 + 1.6, 5.0, 3.2, 1.2)
            ent = (-4.6, 0.4, z1)
        elif variant == "motel":
            x0, x1, z0, z1 = -10.0, 10.0, -3.5, 3.5
            wall_mat = rng.pick(["siding_cream", "white_paint", "brick_buff", "plaster"])
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 2.4, 0.0, 0.15, "concrete")
            top = 3.0
            H.walls(m, x0, z0, x1, z1, 0.15, top, wall_mat, _cell(wall_mat))
            door = rng.pick(["front_door", "door"])
            for k in range(6):
                x = x0 + 4.0 + k * 2.7
                H.door(m, (x - 0.6, 0.15, z1), FRONT, 0.9, 2.1, door)
                H.window(m, (x + 0.6, 1.6, z1), FRONT, 1.0, 1.0, "house_window", "white_paint", sill=False)
            m.merge(box(3.0, 2.2, 0.05, "office_glass", center=(x0 + 1.8, 1.4, z1 + 0.01)))   # the office
            H.flat_roof(m, x0, z0, x1, z1 + 2.3, top, "roof_tar", 0.0)
            m.merge(box(x1 - x0, 0.35, 0.1, "white_paint", center=(0.0, top - 0.17, z1 + 2.3)))   # fascia
            H.posts(m, [x0 + 0.2 + k * (x1 - x0 - 0.4) / 6 for k in range(7)], z1 + 2.1, 0.15, top - 0.35, 0.08)
            _pole_sign(m, "MOTEL", x0 + 1.5, z1 + 4.0, 6.0, 3.0, 1.2)
            ent = (x0 + 1.8, 0.15, z1)
        elif variant == "grocery":
            wall_mat = rng.pick(["brick_buff", "brick", "plaster"])
            _storefront(m, rng, -7.0, 7.0, -6.0, 6.0, 1, wall_mat, "GROCERY", floor_h=4.4)
            m.merge(box(6.0, 1.2, 0.3, wall_mat, center=(0.0, 5.75, 5.85)))       # a raised parapet panel
            ent = (0.0, 0.15, 6.0)
        elif variant == "hardware":
            _storefront(m, rng, -4.0, 4.0, -6.0, 6.0, 2, rng.pick(["brick", "brick_buff"]), "HARDWARE")
            ent = (0.0, 0.15, 6.0)
        elif variant == "feed_store":
            x0, x1, z0, z1 = -6.0, 6.0, -4.0, 4.0
            wall_mat = rng.pick(["barn_red", "siding", "roof_metal"])
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 1.1, "concrete")
            H.walls(m, x0, z0, x1, z1, 1.1, 5.0, wall_mat, 2.0)
            H.gable_roof(m, x0, z0, x1, z1, 5.0, 2.0, "roof_metal", wall_mat, overhang=0.4, trim="white_paint")
            H.floor_slab(m, x0, z1, x1, z1 + 2.5, 0.0, 1.1, "concrete", "planks")       # loading dock
            for k in range(6):
                m.merge(box(1.3, 1.1 * (6 - k) / 6, 0.3, "concrete",
                            center=(x1 - 1.0, 0.55 * (6 - k) / 6, z1 + 2.65 + 0.3 * k)))
            H.door(m, (-2.0, 1.1, z1), FRONT, 2.8, 2.8, "planks", "white_paint")
            H.door(m, (2.2, 1.1, z1), FRONT, 1.0, 2.1, "door", "white_paint")
            _sign(m, "FEED+SEED", 0.0, 4.4, z1, 6.0, 0.9, "white_paint")
            H.shed_roof(m, x0, z1, x1, z1 + 2.5, 3.6, 0.5, "roof_metal", "white_paint", overhang=0.1)
            for x in (x0 + 0.15, 0.0, x1 - 0.15):
                m.merge(box(0.16, 2.5, 0.16, "planks", center=(x, 2.35, z1 + 2.35)))
            for k in range(5):                                       # feed sacks on the dock
                m.merge(S.bevel_box(0.6, 0.25, 0.4, 0.06, "bags",
                                    (3.4 + (k % 3) * 0.62, 1.23 + (k // 3) * 0.25, z1 + 1.0)))
            ent = (2.2, 1.1, z1)
        elif variant == "town_hall":
            x0, x1, z0, z1 = -7.0, 7.0, -5.0, 5.0
            wall_mat = rng.pick(["brick", "brick_buff"])
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.8, "stone")
            top = 0.8 + 2 * 3.4
            H.walls(m, x0, z0, x1, z1, 0.8, top, wall_mat, 1.0)
            H.hip_roof(m, x0, z0, x1, z1, top, 2.4, "shingle_dark", trim="white_paint")
            # a portico of four columns under a pediment, up a flight of steps
            H.floor_slab(m, -3.2, z1, 3.2, z1 + 2.6, 0.0, 0.8, "stone")
            for k in range(4):
                m.merge(box(5.0 + 0.6 * k, 0.8 * (4 - k) / 4, 0.35, "stone",
                            center=(0.0, 0.4 * (4 - k) / 4, z1 + 2.78 + 0.35 * k)))
            for x in (-2.7, -0.9, 0.9, 2.7):
                m.merge(cylinder(0.25, 0.22, 5.6, "white_paint", 10, "y", (x, 3.6, z1 + 2.2)))
            m.merge(box(6.6, 0.7, 2.9, "white_paint", center=(0.0, 6.75, z1 + 1.4)))
            H.gable_roof(m, -3.3, z1 - 0.2, 3.3, z1 + 2.9, 7.1, 1.3, "shingle_dark", "white_paint", ridge="z",
                         overhang=0.1, rake=0.05, end_cell=1.0)
            _sign(m, "TOWN HALL", 0.0, 6.75, z1 + 2.85, 4.4, 0.6, "white_paint")
            H.door(m, (0.0, 0.8, z1), FRONT, 1.6, 2.6, "front_door", "stone")
            for y in (2.4, 5.8):
                for x in (-5.4, -3.8, 3.8, 5.4):
                    H.window(m, (x, y, z1), FRONT, 1.0, 1.8, "house_window", "stone")
                for x in (-4.5, -1.5, 1.5, 4.5):
                    H.window(m, (x, y, z0), (0.0, -1.0), 1.0, 1.8, "house_window", "stone")
                for z in (-2.5, 0.0, 2.5):
                    for xs, nx in ((x0, -1.0), (x1, 1.0)):
                        H.window(m, (xs, y, z), (nx, 0.0), 1.0, 1.8, "house_window", "stone")
            # a clock cupola on the ridge
            cy = top + 1.6
            m.merge(box(2.2, 2.4, 2.2, "white_paint", center=(0.0, cy + 1.2, 0.0)))
            for n in ((0.0, 1.0), (0.0, -1.0), (1.0, 0.0), (-1.0, 0.0)):
                H.decal(m, (n[0] * 1.1, cy + 1.3, n[1] * 1.1), n, 1.5, 1.5, "clock")
            H.hip_roof(m, -1.1, -1.1, 1.1, 1.1, cy + 2.4, 1.0, "roof_metal", overhang=0.15, trim="white_paint")
            m.merge(cylinder(0.04, 0.02, 1.4, "metal", 6, "y", (0.0, cy + 4.0, 0.0)))
            ent = (0.0, 0.8, z1 + 2.6)
        elif variant == "fire_station":
            x0, x1, z0, z1 = -6.0, 6.0, -6.0, 6.0
            wall_mat = rng.pick(["brick", "brick_buff"])
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.15, "concrete")
            top = 0.15 + 4.6 + 3.2
            H.walls(m, x0, z0, x1, z1, 0.15, top, wall_mat, 1.0)
            for x in (-3.4, 1.0):
                H.door(m, (x, 0.15, z1), FRONT, 3.6, 3.9, "garage_door", "white_paint")
            H.door(m, (4.6, 0.15, z1), FRONT, 1.0, 2.2, "door", "white_paint")
            _sign(m, "FIRE DEPT", -1.2, 4.75, z1, 7.6, 0.7, "white_paint")
            for x in (-4.5, -1.5, 1.5, 4.5):
                H.window(m, (x, 6.6, z1), FRONT, 1.1, 1.5, "house_window", "stone")
            H.flat_roof(m, x0, z0, x1, z1, top, "roof_tar", 0.6, wall_mat, "stone", 1.0)
            # the hose-drying tower at the back
            H.walls(m, x0, z0, x0 + 3.0, z0 + 3.0, top, 15.0, wall_mat, 1.0)
            for n, c in (((0.0, 1.0), (x0 + 1.5, 13.6, z0 + 3.0)), ((1.0, 0.0), (x0 + 3.0, 13.6, z0 + 1.5))):
                H.window(m, c, n, 0.8, 1.4, "house_window", "stone")
            H.hip_roof(m, x0, z0, x0 + 3.0, z0 + 3.0, 15.0, 1.4, "roof_metal", overhang=0.2, trim="white_paint")
            ent = (4.6, 0.15, z1)
        elif variant == "post_office":
            x0, x1, z0, z1 = -5.0, 5.0, -5.0, 5.0
            wall_mat = rng.pick(["brick_buff", "brick", "plaster"])
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.6, "stone")
            top = 5.2
            H.walls(m, x0, z0, x1, z1, 0.6, top, wall_mat, _cell(wall_mat))
            H.flat_roof(m, x0, z0, x1, z1, top, "roof_tar", 0.7, wall_mat, "stone", _cell(wall_mat))
            m.merge(box(x1 - x0 + 0.3, 0.3, 0.35, "stone", center=(0.0, top + 0.6, z1 + 0.05)))
            for k in range(3):
                m.merge(box(3.0 + 0.6 * k, 0.6 * (3 - k) / 3, 0.35, "stone",
                            center=(0.0, 0.3 * (3 - k) / 3, z1 + 0.18 + 0.35 * k)))
            H.door(m, (0.0, 0.6, z1), FRONT, 1.6, 2.6, "front_door", "stone")
            _sign(m, "POST", 0.0, 4.2, z1, 3.2, 0.8, "stone")
            for x in (-3.4, 3.4):
                H.window(m, (x, 2.4, z1), FRONT, 1.2, 2.2, "house_window", "stone")
            for z in (-2.5, 2.5):
                for xs, nx in ((x0, -1.0), (x1, 1.0)):
                    H.window(m, (xs, 2.4, z), (nx, 0.0), 1.2, 2.2, "house_window", "stone")
            m.merge(cylinder(0.08, 0.05, 8.0, "white_paint", 8, "y", (x1 + 1.5, 4.0, z1 + 1.5)))   # flagpole
            m.merge(box(1.6, 1.0, 0.02, rng.pick(["car_red", "car_blue"]), center=(x1 + 2.35, 7.4, z1 + 1.5)))
            ent = (0.0, 0.6, z1)
        elif variant == "church":
            x0, x1, z0, z1 = -4.0, 4.0, -9.0, 4.0
            wall_mat = rng.pick(["white_paint", "white_paint", "siding_cream", "brick"])
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.5, "stone")
            top = 5.6
            H.walls(m, x0, z0, x1, z1, 0.5, top, wall_mat, _cell(wall_mat))
            H.gable_roof(m, x0, z0, x1, z1, top, 3.6, rng.pick(["shingle_dark", "roof_metal"]), wall_mat,
                         ridge="z", overhang=0.4, rake=0.2, end_cell=_cell(wall_mat))
            for z in (-7.0, -4.0, -1.0, 2.0):
                for xs, nx in ((x0, -1.0), (x1, 1.0)):
                    H.window(m, (xs, 3.0, z), (nx, 0.0), 1.2, 2.8, "church_window", "white_paint", sill=False)
            # the steeple: a square tower over the door, a belfry and a spire
            tx0, tx1, tz0, tz1 = -1.6, 1.6, z1 - 0.6, z1 + 2.6
            H.walls(m, tx0, tz0, tx1, tz1, 0.0, 12.0, wall_mat, _cell(wall_mat))
            H.floor_slab(m, tx0 - 0.2, tz0 - 0.2, tx1 + 0.2, tz1 + 0.2, 12.0, 12.3, "white_paint")
            for x in (tx0 + 0.15, tx1 - 0.15):
                for z in (tz0 + 0.15, tz1 - 0.15):
                    m.merge(box(0.3, 2.4, 0.3, "white_paint", center=(x, 13.5, z)))
            m.merge(box(1.6, 1.6, 1.6, "gunmetal", center=(0.0, 13.3, (tz0 + tz1) / 2)))      # the bell
            H.floor_slab(m, tx0 - 0.2, tz0 - 0.2, tx1 + 0.2, tz1 + 0.2, 14.7, 15.0, "white_paint")
            H.spire(m, 0.0, (tz0 + tz1) / 2, 15.0, 22.0, 3.4, rng.pick(["shingle_dark", "roof_metal"]))
            m.merge(box(0.12, 1.4, 0.12, "galvanised", center=(0.0, 22.5, (tz0 + tz1) / 2)))
            m.merge(box(0.8, 0.12, 0.12, "galvanised", center=(0.0, 22.7, (tz0 + tz1) / 2)))
            H.decal(m, (0.0, 10.4, tz1), FRONT, 1.6, 1.6, "clock")
            H.window(m, (0.0, 7.0, tz1), FRONT, 1.0, 2.0, "church_window", "white_paint", sill=False)
            for k in range(3):
                m.merge(box(2.6 + 0.6 * k, 0.5 * (3 - k) / 3, 0.3, "stone",
                            center=(0.0, 0.25 * (3 - k) / 3, tz1 + 0.15 + 0.3 * k)))
            H.door(m, (0.0, 0.5, tz1), FRONT, 1.6, 2.8, "front_door", "white_paint")
            ent = (0.0, 0.5, tz1)
        elif variant == "gas_station":
            # a shop at the back, a canopy over two pump islands in front
            H.floor_slab(m, -6.0, -7.0, 6.0, 9.0, 0.0, 0.05, "concrete")
            x0, x1, z0, z1 = -4.0, 4.0, -7.0, -1.0
            wall_mat = rng.pick(["white_paint", "brick_buff", "plaster"])
            H.walls(m, x0, z0, x1, z1, 0.05, 3.6, wall_mat, _cell(wall_mat))
            H.flat_roof(m, x0, z0, x1, z1, 3.6, "roof_tar", 0.5, wall_mat, "concrete", _cell(wall_mat))
            m.merge(box(5.0, 2.2, 0.05, "office_glass", center=(-1.0, 1.4, z1 + 0.01)))
            H.door(m, (2.6, 0.05, z1), FRONT, 1.0, 2.2, "door", "gunmetal")
            paint = rng.pick(["car_red", "car_blue", "car_green", "car_yellow"])
            m.merge(box(8.2, 0.6, 0.1, paint, center=(0.0, 3.6, z1 + 0.05)))
            cz0, cz1 = 1.0, 9.0
            for x in (-3.0, 3.0):
                for z in (3.0, 7.0):
                    m.merge(box(0.4, 4.6, 0.4, "white_paint", center=(x, 2.35, z)))
            m.merge(box(10.0, 0.9, cz1 - cz0, {"default": paint, "top": "roof_metal", "bottom": "white_paint"},
                        center=(0.0, 5.05, (cz0 + cz1) / 2)))
            for z in (3.0, 7.0):
                m.merge(box(1.2, 0.2, 2.8, "concrete", center=(-3.0, 0.15, z)))
                m.merge(box(1.2, 0.2, 2.8, "concrete", center=(3.0, 0.15, z)))
                for x in (-3.0, 3.0):
                    m.merge(box(0.9, 1.6, 0.5, {"default": "white_paint", "left": "fuel_pump", "right": "fuel_pump"},
                                center=(x, 1.05, z)))
            ent = (2.6, 0.05, z1)
        else:
            raise ValueError(variant)
    b = m.bounds()
    return H.one(f"town_{variant}_{seed}", m, "building", LAYOUT,
                 footprint=[round(b[1][0] - b[0][0], 2), round(b[1][2] - b[0][2], 2)],
                 height=round(b[1][1], 2), entrance=list(ent))


FARM = ["barn", "silo", "grain_bin", "grain_elevator", "water_tower", "windpump"]


def farm(variant="barn", seed=0):
    """Farm buildings and towers. windpump: its rotor turns in the "spin" clip."""
    rng = _rng("farm", variant, seed)
    m = H.model(f"farm_{variant}_{seed}", "building", LAYOUT)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        if variant == "barn":
            # built with the ridge along x, then turned so the big doors face +z
            b = Mesh()
            wall_mat = rng.pick(["barn_red", "barn_red", "white_paint", "planks"])
            trim = "white_paint" if wall_mat != "white_paint" else "barn_red"
            x0, x1, z0, z1 = -8.0, 8.0, -5.0, 5.0
            H.floor_slab(b, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.3, "concrete")
            H.walls(b, x0, z0, x1, z1, 0.3, 5.0, wall_mat, 2.0)
            H.gambrel_roof(b, x0, z0, x1, z1, 5.0, 5.0, rng.pick(["roof_metal", "shingle_dark"]), wall_mat,
                           overhang=0.4, trim=trim)
            for xs, nx in ((x1, 1.0), (x0, -1.0)):
                H.door(b, (xs, 0.3, 0.0), (nx, 0.0), 3.6, 3.8, "planks", trim, frame=0.18)
                for side in (-1, 1):                               # the X brace on each leaf
                    zc = side * 0.9
                    H._brace(b, (xs, 0.5, zc - side * 0.8), (xs, 3.9, zc + side * 0.8), (nx, 0.0), 0.14, trim)
                    H._brace(b, (xs, 0.5, zc + side * 0.8), (xs, 3.9, zc - side * 0.8), (nx, 0.0), 0.14, trim)
                H.door(b, (xs, 6.0, 0.0), (nx, 0.0), 1.6, 1.8, "hay", trim, frame=0.15)   # the hay loft
            for x in (-5.0, -1.7, 1.7, 5.0):
                for zs, nz in ((z1, 1.0), (z0, -1.0)):
                    H.window(b, (x, 2.8, zs), (0.0, nz), 0.9, 0.9, "house_window", trim, sill=False)
            m.parts["body"].mesh = b.transformed(rot_y(-math.pi / 2))
            m.meta["entrance"] = [0.0, 0.3, 8.0]
        elif variant == "silo":
            r, h = 2.4, 14.0 + rng.uniform(-2.0, 2.0)
            mat = rng.pick(["concrete", "galvanised", "cast_concrete"])
            body.merge(S.lathe([(r + 0.2, 0.0), (r + 0.2, 0.4), (r, 0.4), (r, h)], 16, mat, caps=False))
            body.merge(cylinder(r + 0.2, r + 0.2, 0.01, "concrete", 16, "y", (0.0, 0.005, 0.0)))
            body.merge(S.lathe([(r + 0.05, h), (r * 0.9, h + r * 0.45), (r * 0.6, h + r * 0.8), (0.0, h + r)], 16,
                               rng.pick(["galvanised", "roof_metal"])))
            for k in range(1, int(h / 1.5)):                              # hoops
                body.merge(S.lathe([(r + 0.03, k * 1.5), (r + 0.03, k * 1.5 + 0.06)], 16, "metal", caps=False))
            body.merge(box(0.6, h - 0.4, 0.12, "galvanised", center=(0.0, h / 2 + 0.2, r + 0.1)))   # ladder chute
        elif variant == "grain_bin":
            r = rng.pick([3.0, 3.5, 4.0])
            h = rng.uniform(4.0, 6.0)
            body.merge(cylinder(r + 0.2, r + 0.2, 0.3, "concrete", 18, "y", (0.0, 0.15, 0.0)))
            body.merge(S.lathe([(r, 0.3), (r, h)], 18, "roof_metal", caps=False))
            body.merge(S.lathe([(r + 0.15, h), (0.6, h + r * 0.55), (0.6, h + r * 0.55 + 0.4), (0.0, h + r * 0.55 + 0.4)],
                               18, "galvanised"))
            body.merge(box(0.9, 1.6, 0.05, "galvanised", center=(0.0, 1.1, r + 0.02)))
            for k in range(8):                                             # stair spiralling up
                a = -math.pi / 2 + k * 0.22
                body.merge(box(0.6, 0.05, 0.3, "galvanised",
                               center=((r + 0.35) * math.cos(a), 0.3 + (h - 0.3) * (k + 1) / 8, (r + 0.35) * math.sin(a))))
        elif variant == "grain_elevator":
            # a tall timber elevator clad in tin, a head house on top and an office annex
            wall_mat = rng.pick(["roof_metal", "barn_red", "galvanised"])
            H.floor_slab(body, -3.1, -3.1, 3.1, 3.1, 0.0, 0.3, "concrete")
            H.walls(body, -3.0, -3.0, 3.0, 3.0, 0.3, 18.0, wall_mat, 2.0)
            H.flat_roof(body, -3.0, -3.0, 3.0, 3.0, 18.0, "roof_metal", 0.0)
            H.walls(body, -1.5, -1.5, 1.5, 1.5, 18.0, 21.0, wall_mat, 2.0)
            H.gable_roof(body, -1.5, -1.5, 1.5, 1.5, 21.0, 1.2, "roof_metal", wall_mat, overhang=0.2)
            H.walls(body, 3.0, -2.0, 7.0, 1.5, 0.0, 3.5, wall_mat, 2.0, sides="fbr")
            H.shed_roof(body, 3.0, -2.0, 7.0, 1.5, 3.5, 0.6, "roof_metal", wall_mat, overhang=0.2)
            H.door(body, (5.0, 0.0, 1.5), FRONT, 1.0, 2.1, "door")
            H.door(body, (0.0, 0.3, 3.0), FRONT, 3.2, 3.6, "garage_door")
            H.window(body, (0.0, 16.0, 3.0), FRONT, 0.9, 1.0, "house_window", "white_paint", sill=False)
            body.merge(strut((-2.5, 19.0, -3.0), (-2.5, 4.0, -9.0), 0.35, "galvanised"))   # the spout
        elif variant == "water_tower":
            h = 15.0
            body.merge(H.lattice_tower(h, 7.0, 4.6, "white_paint", bays=3, leg=0.3, lace=0.08))
            body.merge(cylinder(0.4, 0.4, h, "white_paint", 8, "y", (0.0, h / 2, 0.0)))
            for x, z in ((-3.5, -3.5), (3.5, -3.5), (3.5, 3.5), (-3.5, 3.5)):
                body.merge(cylinder(0.4, 0.45, 0.4, "concrete", 8, "y", (x, 0.2, z)))
            r = 3.6
            body.merge(S.lathe([(r * 0.6, h - 1.0), (r, h + 0.4), (r, h + 4.6), (r * 0.6, h + 6.0), (0.0, h + 6.6)], 20,
                               rng.pick(["white_paint", "galvanised", "siding_blue"])))
            body.merge(S.lathe([(r + 0.9, h + 0.4), (r + 0.9, h + 0.5), (r, h + 0.5), (r, h + 0.4)], 20, "metal",
                               caps=False))
            body.merge(S.lathe([(r + 0.9, h + 0.4), (r, h + 0.4)], 20, "metal", caps=False))
            body.merge(S.lathe([(r + 0.85, h + 1.4), (r + 0.85, h + 1.45)], 20, "metal", caps=False))
            for k in range(20):
                a = TAU * k / 20
                body.merge(box(0.04, 1.0, 0.04, "metal", center=((r + 0.85) * math.cos(a), h + 0.95,
                                                                 (r + 0.85) * math.sin(a))))
            body.merge(box(0.5, h + 0.4, 0.06, "metal", center=(0.0, (h + 0.4) / 2, 2.5)))   # ladder
        elif variant == "windpump":
            h = 10.0
            body.merge(H.lattice_tower(h, 3.0, 0.6, "galvanised", bays=4, leg=0.1, lace=0.05))
            body.merge(box(0.8, 0.1, 0.8, "planks", center=(0.0, h - 1.0, 0.0)))
            body.merge(cylinder(0.04, 0.04, h, "metal", 6, "y", (0.0, h / 2, 0.0)))      # pump rod
            head = Mesh()
            head.merge(box(0.3, 0.3, 0.7, "gunmetal", center=(0.0, 0.0, 0.0)))
            head.merge(box(0.06, 0.06, 2.4, "galvanised", center=(0.0, 0.0, -1.4)))
            head.merge(box(0.03, 1.0, 1.4, "white_paint", center=(0.0, 0.1, -2.4)))   # tail vane
            m.add("head", head, offset=(0.0, h + 0.3, 0.0), parent="body")
            rotor = Mesh()
            blades = 18
            for k in range(blades):
                a = TAU * k / blades
                blade = box(0.28, 1.0, 0.02, "galvanised", center=(0.0, 0.85, 0.0)).transformed(rot_y(0.35))
                rotor.merge(blade, rot_z(a))
            for rr in (0.4, 1.3):
                rotor.merge(S.lathe([(rr, -0.02), (rr + 0.04, -0.02), (rr + 0.04, 0.02), (rr, 0.02)], 18, "metal",
                                    caps=False).transformed(rot_x(math.pi / 2)))
            rotor.merge(cylinder(0.12, 0.12, 0.3, "gunmetal", 8, "z"))
            m.add("rotor", rotor, offset=(0.0, 0.0, 0.5), parent="head")
            H.joint(m, "rotor", "z", 0.0, TAU, spin=TAU / blades)
            tank = S.lathe([(1.6, 0.0), (1.6, 0.8), (1.5, 0.8), (1.5, 0.1)], 16, "galvanised", caps=False, follow=True)
            tank.merge(cylinder(1.52, 1.52, 0.02, "water", 16, "y", (0.0, 0.65, 0.0)))
            tank.merge(cylinder(1.6, 1.6, 0.1, "galvanised", 16, "y", (0.0, 0.05, 0.0)))
            body.merge(tank, translate(3.0, 0.0, 1.0))
        else:
            raise ValueError(variant)
    return m


def farm_clips(variant, seed):
    if variant == "windpump":
        return asm.joint_clips(lambda: farm(variant, seed), 6, 12, "spin")
    return H.idle(lambda: farm(variant, seed))


VEHICLES = ["tractor", "hay_wagon"]


def vehicle(variant="tractor", seed=0):
    """A farm tractor or a hay wagon with wheel parts (wheel_*) for the drive clip."""
    rng = _rng("vehicle", variant, seed)
    m = H.model(f"vehicle_{variant}_{seed}", "vehicle", LAYOUT)
    body = Mesh()
    m.add("body", body)
    wheels = []
    with uv_density(1.0):
        if variant == "tractor":
            paint = rng.pick(["car_green", "car_red", "machine_yellow", "car_blue"])
            rim = rng.pick(["car_yellow", "white_paint", "car_red"])
            body.merge(box(0.7, 0.5, 3.2, "gunmetal", center=(0.0, 0.9, 0.3)))               # frame
            body.merge(S.bevel_box(0.85, 0.85, 1.9, 0.08, paint, (0.0, 1.45, 0.95)))         # hood
            H.decal(body, (0.0, 1.4, 1.9), FRONT, 0.6, 0.6, "grille")
            for sx in (-0.25, 0.25):
                body.merge(box(0.12, 0.08, 0.04, "lamp_white", center=(sx, 1.75, 1.91)))
            body.merge(cylinder(0.07, 0.07, 1.2, "gunmetal", 8, "y", (0.25, 2.3, 1.4)))     # exhaust
            # the cab over the rear axle
            body.merge(box(1.5, 0.15, 1.5, "gunmetal", center=(0.0, 1.55, -0.6)))
            body.merge(box(1.35, 1.35, 1.35, "glass", center=(0.0, 2.3, -0.6)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    body.merge(box(0.07, 1.4, 0.07, "gunmetal", center=(sx * 0.68, 2.3, -0.6 + sz * 0.68)))
            body.merge(S.bevel_box(1.6, 0.12, 1.6, 0.04, paint, (0.0, 3.04, -0.6)))
            body.merge(cylinder(0.06, 0.06, 0.1, "lamp_amber", 6, "y", (0.5, 3.15, -1.1)))
            for sx in (-1, 1):                                                               # fenders
                body.merge(box(0.6, 0.08, 1.9, paint, center=(sx * 0.98, 1.95, -0.7)))
                body.merge(box(0.6, 0.6, 0.08, paint, center=(sx * 0.98, 1.65, -1.65)))
            body.merge(box(0.3, 0.3, 0.3, "gunmetal", center=(0.0, 0.6, -1.75)))           # hitch
            for name, x, r, w, z in (("wheel_rl", 0.98, 0.85, 0.5, -0.7), ("wheel_rr", -0.98, 0.85, 0.5, -0.7),
                                     ("wheel_fl", 0.72, 0.48, 0.3, 1.45), ("wheel_fr", -0.72, 0.48, 0.3, 1.45)):
                m.add(name, H.wheel(r, w, hub=rim), offset=(x, r, z), parent="body")
                wheels.append(name)
        elif variant == "hay_wagon":
            H.floor_slab(body, -1.1, -2.4, 1.1, 2.4, 0.9, 1.05, "planks")
            body.merge(box(0.3, 0.2, 4.4, "gunmetal", center=(0.0, 0.75, 0.0)))
            for z in (-2.35, 2.35):                                                         # ladder racks
                for x in (-1.0, -0.33, 0.33, 1.0):
                    body.merge(box(0.08, 1.6, 0.08, "planks", center=(x, 1.85, z)))
                for y in (1.6, 2.2, 2.6):
                    body.merge(box(2.2, 0.08, 0.08, "planks", center=(0.0, y, z)))
            bales = rng.randrange(6, 13)
            for k in range(bales):
                layer, i = divmod(k, 6)
                x, z = (i % 2 - 0.5) * 0.95, (i // 2 - 1) * 1.4
                body.merge(S.bevel_box(0.9, 0.45, 1.3, 0.05, "hay", (x, 1.28 + layer * 0.46, z)))
            body.merge(strut((0.0, 0.7, 2.4), (0.0, 0.55, 4.0), 0.1, "gunmetal"))         # tongue
            for name, x, z in (("wheel_fl", 0.95, 1.6), ("wheel_fr", -0.95, 1.6),
                               ("wheel_rl", 0.95, -1.6), ("wheel_rr", -0.95, -1.6)):
                m.add(name, H.wheel(0.42, 0.25), offset=(x, 0.42, z), parent="body")
                wheels.append(name)
        else:
            raise ValueError(variant)
    m.meta["wheels"] = wheels
    return m


def vehicle_clips(variant, seed):
    """idle, and drive: the wheels turn (12-sided, so 30 degrees loops)."""
    return H.drive_clips(lambda: vehicle(variant, seed))


PROPS = ["hay_round", "hay_square", "hay_stack", "trough", "fuel_tank", "pump_jack", "picnic_table", "scarecrow",
         "mailbox", "feed_bunk"]


def farm_prop(variant="hay_round", seed=0):
    """Farm props. pump_jack: the beam nods and the crank turns in the "work" clip."""
    rng = _rng("prop", variant, seed)
    m = H.model(f"farm_prop_{variant}_{seed}", "prop", LAYOUT)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        if variant == "hay_round":
            r = rng.uniform(0.7, 0.8)
            body.merge(cylinder(r, r, 1.2, "hay", 14, "x", (0.0, r, 0.0)), rot_y(rng.uniform(0, TAU)))
        elif variant == "hay_square":
            body.merge(S.bevel_box(0.9, 0.45, 0.45, 0.04, "hay", (0.0, 0.225, 0.0)))
        elif variant == "hay_stack":
            for layer, count in enumerate((4, 3, 2)):
                for i in range(count):
                    x = (i - (count - 1) / 2) * 0.92
                    body.merge(S.bevel_box(0.9, 0.45, 1.3, 0.04, "hay", (x, 0.225 + layer * 0.46, 0.0)))
        elif variant == "trough":
            L, W = 2.4, 0.7
            body.merge(S.bevel_box(L, 0.6, W, 0.05, "galvanised", (0.0, 0.3, 0.0)))
            flat_poly([(-L / 2 + 0.05, -W / 2 + 0.05), (L / 2 - 0.05, -W / 2 + 0.05), (L / 2 - 0.05, W / 2 - 0.05),
                       (-L / 2 + 0.05, W / 2 - 0.05)], 0.61, "water", cell=1.0, mesh=body)
        elif variant == "fuel_tank":
            for x in (-0.8, 0.8):
                body.merge(strut((x, 0.0, -0.5), (x, 1.6, 0.0), 0.1, "gunmetal"))
                body.merge(strut((x, 0.0, 0.5), (x, 1.6, 0.0), 0.1, "gunmetal"))
            body.merge(cylinder(0.6, 0.6, 2.4, rng.pick(["white_paint", "galvanised", "car_red"]), 14, "x",
                                (0.0, 2.2, 0.0)))
            body.merge(cylinder(0.04, 0.04, 1.2, "rubber", 6, "y", (1.0, 1.1, 0.4)))
            body.merge(box(0.1, 0.25, 0.1, "gunmetal", center=(1.0, 1.75, 0.4)))
        elif variant == "pump_jack":
            body.merge(box(1.4, 0.3, 6.0, "gunmetal", center=(0.0, 0.15, 0.0)))
            for sx in (-1, 1):                                                    # samson post
                body.merge(strut((sx * 0.6, 0.3, -0.8), (0.0, 3.0, 0.0), 0.16, "machine_yellow"))
                body.merge(strut((sx * 0.6, 0.3, 0.8), (0.0, 3.0, 0.0), 0.16, "machine_yellow"))
            body.merge(box(0.9, 0.9, 1.2, "gunmetal", center=(0.0, 0.75, -2.6)))          # motor and gearbox
            body.merge(cylinder(0.15, 0.15, 0.6, "metal", 8, "y", (0.0, 0.6, 2.7)))      # wellhead
            beam = Mesh()
            beam.merge(box(0.35, 0.45, 5.0, "machine_yellow", center=(0.0, 0.0, 0.5)))
            beam.merge(box(0.4, 1.4, 0.5, "machine_yellow", center=(0.0, -0.35, 3.1)))    # horse head
            beam.merge(box(0.03, 2.2, 0.03, "metal", center=(0.0, -1.6, 3.35)))           # bridle
            m.add("beam", beam, offset=(0.0, 3.1, 0.0), parent="body")
            H.joint(m, "beam", "x", -0.22, 0.22)
            crank = Mesh()
            for sx in (-0.55, 0.55):
                crank.merge(box(0.12, 1.4, 0.4, "gunmetal", center=(sx, -0.35, 0.0)))
                crank.merge(box(0.18, 0.6, 0.9, "machine_yellow", center=(sx, -0.9, 0.0)))   # counterweights
            crank.merge(cylinder(0.12, 0.12, 1.3, "metal", 8, "x"))
            m.add("crank", crank, offset=(0.0, 1.35, -2.0), parent="body")
            H.joint(m, "crank", "x", 0.0, TAU, spin=TAU)
        elif variant == "picnic_table":
            body.merge(box(1.9, 0.06, 0.8, "planks", center=(0.0, 0.75, 0.0)))
            for sz in (-1, 1):
                body.merge(box(1.9, 0.05, 0.28, "planks", center=(0.0, 0.45, sz * 0.62)))
            for x in (-0.7, 0.7):
                for sz in (-1, 1):
                    body.merge(strut((x, 0.0, sz * 0.75), (x, 0.73, -sz * 0.1), 0.08, "planks"))
                body.merge(box(0.08, 0.08, 1.5, "planks", center=(x, 0.4, 0.0)))
        elif variant == "scarecrow":
            body.merge(box(0.1, 2.2, 0.1, "planks", center=(0.0, 1.1, 0.0)))
            body.merge(box(1.6, 0.08, 0.08, "planks", center=(0.0, 1.6, 0.0)))
            shirt = rng.pick(["car_blue", "car_red", "plastic_green"])
            body.merge(box(0.55, 0.6, 0.28, shirt, center=(0.0, 1.45, 0.0)))
            body.merge(box(1.3, 0.16, 0.18, shirt, center=(0.0, 1.62, 0.0)))
            body.merge(box(0.5, 0.5, 0.26, "car_blue", center=(0.0, 0.95, 0.0)))
            body.merge(sphere(0.18, "canvas", 4, 6, (0.0, 1.98, 0.0)))
            body.merge(cylinder(0.35, 0.35, 0.03, "hay", 10, "y", (0.0, 2.12, 0.0)))
            body.merge(cylinder(0.16, 0.14, 0.2, "hay", 10, "y", (0.0, 2.23, 0.0)))
            for sx in (-0.72, 0.72):
                body.merge(sphere(0.08, "hay", 3, 5, (sx, 1.58, 0.0)))
        elif variant == "mailbox":
            body.merge(box(0.12, 1.1, 0.12, "planks", center=(0.0, 0.55, 0.0)))
            body.merge(box(0.12, 0.08, 0.55, "planks", center=(0.0, 1.05, 0.15)))
            body.merge(S.bevel_box(0.25, 0.25, 0.55, 0.08, rng.pick(["galvanised", "white_paint", "car_black"]),
                                   (0.0, 1.22, 0.25)))
            body.merge(box(0.02, 0.25, 0.06, "car_red", center=(0.14, 1.32, 0.1)))
        elif variant == "feed_bunk":
            body.merge(box(3.0, 0.08, 0.9, "planks", center=(0.0, 0.5, 0.0)))
            for sz in (-1, 1):
                body.merge(box(3.0, 0.35, 0.06, "planks", center=(0.0, 0.7, sz * 0.42)))
            for x in (-1.4, 1.4):
                body.merge(box(0.1, 0.5, 0.9, "planks", center=(x, 0.25, 0.0)))
            flat_poly([(-1.45, -0.39), (1.45, -0.39), (1.45, 0.39), (-1.45, 0.39)], 0.7, "hay", cell=1.0, mesh=body)
        else:
            raise ValueError(variant)
    return m


def prop_clips(variant, seed):
    if variant == "pump_jack":
        return asm.joint_clips(lambda: farm_prop(variant, seed), 8, 6, "work")
    return H.idle(lambda: farm_prop(variant, seed))


FENCES = ["barbed", "board", "cattle_gate"]


def farm_fence(variant="barbed", seed=0, length=0.0):
    """A run along +x from x = 0. cattle_gate: a 3.6 m tube gate that swings open."""
    rng = _rng("fence", variant, seed)
    L = length or {"barbed": 8.0, "board": 6.0, "cattle_gate": 4.0}[variant]
    m = H.model(f"farm_fence_{variant}_{seed}", "fence", LAYOUT, length=L)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        if variant == "barbed":
            n = max(1, round(L / 3.0))
            for k in range(n + 1):
                x = L * k / n
                body.merge(cylinder(0.06, 0.06, 1.3, "planks", 6, "y", (x, 0.65, 0.0)),
                           rot_z(rng.uniform(-0.03, 0.03)) if k % n else None)
            for y in (0.45, 0.75, 1.05):
                body.merge(box(L, 0.015, 0.015, "metal", center=(L / 2, y, 0.07)))
        elif variant == "board":
            n = max(1, round(L / 2.4))
            paint = rng.pick(["white_paint", "planks", "car_black"])
            for k in range(n + 1):
                body.merge(box(0.14, 1.4, 0.14, paint, center=(L * k / n, 0.7, 0.0)))
            for y in (0.4, 0.8, 1.2):
                body.merge(box(L, 0.16, 0.04, paint, center=(L / 2, y, 0.09)))
        elif variant == "cattle_gate":
            for x in (0.0, L):
                body.merge(cylinder(0.1, 0.1, 1.6, "galvanised", 8, "y", (x, 0.8, 0.0)))
            leaf = Mesh()
            gw = L - 0.3
            for y in (0.15, 0.4, 0.65, 0.9, 1.15):
                leaf.merge(cylinder(0.03, 0.03, gw, "galvanised", 6, "x", (gw / 2, y, 0.0)))
            for x in (0.0, gw):
                leaf.merge(cylinder(0.035, 0.035, 1.1, "galvanised", 6, "y", (x, 0.65, 0.0)))
            leaf.merge(strut((0.0, 0.15, 0.0), (gw * 0.5, 1.15, 0.0), 0.04, "galvanised"))
            m.add("leaf", leaf, offset=(0.15, 0.0, 0.0), parent="body")
            H.joint(m, "leaf", "y", -1.5, 0.0)
        else:
            raise ValueError(variant)
    H.run_sockets(m, L)
    return m


def fence_clips(variant, seed):
    if variant == "cattle_gate":
        return asm.joint_clips(lambda: farm_fence(variant, seed), 8, 4, "open")
    return H.idle(lambda: farm_fence(variant, seed))


FIELDS = ["crops", "wheat", "plowed", "pasture", "farmyard"]


def field(variant="crops", seed=0):
    """An 8 x 8 m field tile, top surface at y = 0.05; rows run along z."""
    rng = _rng("field", variant, seed)
    m = Mesh()
    top = 0.05
    with uv_density(1.0):
        H.walls(m, -4.0, -4.0, 4.0, 4.0, 0.0, top, "dirt", 1.0)
        if variant in ("crops", "plowed"):
            flat_poly([(-4, -4), (4, -4), (4, 4), (-4, 4)], top, "dirt", cell=2.0, mesh=m)
            rows = 8
            for k in range(rows):
                x = -4.0 + (k + 0.5) * 8.0 / rows
                m.merge(box(0.5, 0.16, 7.9, "dirt", center=(x, top + 0.08, 0.0), top=(0.4, 1.0)))
                if variant == "crops":
                    for j in range(10):
                        z = -3.6 + j * 0.8 + rng.uniform(-0.1, 0.1)
                        m.merge(sphere(0.26, rng.pick(["hedge", "leaves"]), 3, 5, (x, top + 0.34, z),
                                       stretch=(1.0, 0.9, 1.0)))
        elif variant == "wheat":
            flat_poly([(-4, -4), (4, -4), (4, 4), (-4, 4)], top, "dirt", cell=2.0, mesh=m)
            h = rng.uniform(0.8, 1.0)
            H.floor_slab(m, -3.8, -3.8, 3.8, 3.8, top, top + h, "hay", cell=1.0)
        elif variant == "pasture":
            flat_poly([(-4, -4), (4, -4), (4, 4), (-4, 4)], top, "grass", cell=2.0, mesh=m)
            for k in range(rng.randrange(2, 5)):
                m.merge(sphere(rng.uniform(0.15, 0.4), "rock", 3, 5, (rng.uniform(-3.5, 3.5), top,
                                                                       rng.uniform(-3.5, 3.5)), hemisphere=True))
        elif variant == "farmyard":
            flat_poly([(-4, -4), (4, -4), (4, 4), (-4, 4)], top, "gravel", cell=2.0, mesh=m)
            for k in range(3):
                m.merge(sphere(rng.uniform(0.6, 1.2), "mud", 3, 6, (rng.uniform(-3, 3), top - 0.02,
                                                                    rng.uniform(-3, 3)),
                               stretch=(1.0, 0.03, 0.7), hemisphere=True))
        else:
            raise ValueError(variant)
    return H.one(f"field_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


register("town", "building", building, BUILDINGS, ("town", "building"), LAYOUT,
         doc="diner, motel, grocery, hardware, feed store, town hall, fire station, post office, church, gas station")
register("town", "farm", farm, FARM, ("town", "farm", "building"), LAYOUT, clips=farm_clips)
register("town", "vehicle", vehicle, VEHICLES, ("town", "vehicle"), LAYOUT, clips=vehicle_clips)
register("town", "farm_prop", farm_prop, PROPS, ("town", "prop"), LAYOUT, clips=prop_clips)
register("town", "farm_fence", farm_fence, FENCES, ("town", "fence"), LAYOUT, clips=fence_clips,
         params={"length": Param(0.0, 0.0, 30.0, "run length in metres (0: one panel)")})
register("town", "field", field, FIELDS, ("town", "tile"), LAYOUT)
