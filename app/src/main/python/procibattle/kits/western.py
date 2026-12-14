"""Western kit: an old west frontier town (atlas layout "rustic", shared with
the medieval kit). False-front stores along a boardwalk, a saloon and hotel
with balconies, a bank, sheriff's office, livery, church, log cabin and adobe;
wagons, a mine with carts, street props, fences and dirt street tiles.

Buildings stand on y = 0 centred on x with their street front facing +z;
store fronts carry one of signs.WESTERN_SIGNS. Wagons and the mine cart have
wheel parts and a "drive" clip; the corral gate swings in an "open" clip.
Boardwalk sections and fences run along +x from x = 0 with end_a / end_b
sockets. Street tiles are 8 x 8 m, top surface at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import shapes as S
from .. import signs
from ..mesh import Mesh, box, cylinder, flat_poly, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from .kitbash import strut

LAYOUT = "rustic"
TAU = 2 * math.pi
FRONT = (0.0, 1.0)
BOARDS = ["weathered", "boards_red", "boards_white", "boards_blue", "boards_green", "weathered"]
ROOFS = ["wood_shingle", "wood_shingle", "roof_metal"]
FLOOR = 0.5          # store floors sit level with the boardwalk


def _rng(*key):
    return H.rng_for("western", *key)


def _sign(m, word, x, y, z, w, h=0.9):
    """A board on a wall facing +z showing `word` from WESTERN_SIGNS."""
    m.merge(box(w, h, 0.1, "dark_wood", center=(x, y, z + 0.05)))
    mat, uv = signs.sign_slot(word, signs.WESTERN_SIGNS, "sign_western")
    H.decal(m, (x, y, z + 0.1), FRONT, w - 0.15, h - 0.15, mat, uv)


def _window(m, x, y, z, w=1.1, h=1.5, n=FRONT, shutters=None):
    H.window(m, (x, y, z), n, w, h, "window_old", "dark_wood", shutters)


def _boardwalk(m, x0, x1, z, depth=2.4, roof_y=None, roof=None, balcony_y=None, post="dark_wood"):
    """A plank walk along a +z front, posts at its edge carrying a shed roof or a balcony."""
    z1 = z + depth
    H.floor_slab(m, x0, z, x1, z1, 0.0, FLOOR, "planks")
    n = max(1, round((x1 - x0) / 3.0))
    xs = [x0 + 0.12 + (x1 - x0 - 0.24) * k / n for k in range(n + 1)]
    top = balcony_y if balcony_y else roof_y
    H.posts(m, xs, z1 - 0.12, FLOOR, top, 0.08, post)
    if balcony_y:
        H.floor_slab(m, x0, z, x1, z1, balcony_y, balcony_y + 0.2, "planks")
        H.railing(m, x0 + 0.1, x1 - 0.1, z1 - 0.08, balcony_y + 0.2, 0.9, post, 0.25)
    elif roof_y:
        H.shed_roof(m, x0, z, x1, z1, roof_y, 0.4, roof, "dark_wood", overhang=0.15, trim="dark_wood")


def _frontier(m, rng, w, d, floors, word, wall_mat=None, roof=None, balcony=False):
    """A false-front store: a gabled building behind a tall square front with
    its sign, over a boardwalk. Returns the entrance."""
    wall_mat = wall_mat or rng.pick(BOARDS)
    roof = roof or rng.pick(ROOFS)
    x0, x1, z0, z1 = -w / 2, w / 2, -d / 2, d / 2
    H.floor_slab(m, x0, z0, x1, z1, 0.0, FLOOR, "fieldstone", "planks", 1.0)
    top = FLOOR + 3.2 * floors
    H.walls(m, x0, z0, x1, z1 - 0.15, FLOOR, top, wall_mat, 2.0, sides="blr")
    H.gable_roof(m, x0, z0, x1, z1 - 0.15, top, 1.6, roof, wall_mat, ridge="z", overhang=0.3, rake=0.0,
                 trim="dark_wood")
    front = top + 2.2
    H.false_front(m, x0, x1, z1, FLOOR, front, wall_mat, 2.0, "dark_wood", stepped=rng.random() < 0.5)
    _sign(m, word, 0.0, top + 1.0, z1, min(w - 0.8, 6.0), 1.0)
    H.door(m, (0.0, FLOOR, z1), FRONT, 1.3, 2.3, "door_plank", "dark_wood")
    for x in (x0 + (w / 2 - 0.65) / 2, x1 - (w / 2 - 0.65) / 2):
        _window(m, x, FLOOR + 1.5, z1, min(1.6, w / 2 - 1.6), 1.8)
    for f in range(1, floors):
        y = FLOOR + 3.2 * f + 1.5
        for k in range(3):
            _window(m, x0 + w * (k + 0.5) / 3, y, z1, 0.9, 1.4, shutters="weathered" if wall_mat != "weathered"
                    else None)
    for zs in (z0 + d / 3, z0 + 2 * d / 3):
        for xs, nx in ((x0, -1.0), (x1, 1.0)):
            _window(m, xs, FLOOR + 1.5, zs, 0.9, 1.3, (nx, 0.0))
    if balcony and floors > 1:
        _boardwalk(m, x0, x1, z1, 2.4, balcony_y=FLOOR + 3.2)
        H.shed_roof(m, x0, z1, x1, z1 + 2.4, top - 0.2, 0.3, roof, "dark_wood", overhang=0.1, trim="dark_wood")
        H.posts(m, [x0 + 0.12, x1 - 0.12], z1 + 2.28, FLOOR + 3.4, top - 0.2, 0.07, "dark_wood")
    else:
        _boardwalk(m, x0, x1, z1, 2.4, roof_y=FLOOR + 3.0, roof=roof)
    return (0.0, FLOOR, z1)


BUILDINGS = ["saloon", "hotel", "bank", "sheriff", "general_store", "livery", "barber", "assayer", "church", "cabin",
             "adobe"]


def building(variant="saloon", seed=0):
    """A frontier building, its street front facing +z."""
    rng = _rng("building", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        if variant == "saloon":
            ent = _frontier(m, rng, 10.0, 14.0, 2, "SALOON", balcony=True)
            for x in (-0.33, 0.33):                                     # swinging half doors
                m.merge(box(0.6, 1.1, 0.04, "boards_red", center=(x, FLOOR + 1.3, 7.12)))
            m.merge(box(0.3, 0.4, 0.3, "lamp_amber", center=(-2.2, FLOOR + 2.9, 7.4)))
        elif variant == "hotel":
            ent = _frontier(m, rng, 12.0, 14.0, 3, "HOTEL", balcony=True)
        elif variant in ("general_store", "barber", "assayer"):
            w = {"general_store": 10.0, "barber": 6.0, "assayer": 7.0}[variant]
            word = {"general_store": "GEN STORE", "barber": "BARBER", "assayer": "ASSAYER"}[variant]
            ent = _frontier(m, rng, w, 10.0, 1, word)
            if variant == "barber":                                     # the striped pole
                m.merge(cylinder(0.1, 0.1, 1.6, "stripes_red", 8, "y", (2.2, FLOOR + 1.6, 7.6)))
                m.merge(sphere(0.12, "white_paint", 3, 6, (2.2, FLOOR + 2.5, 7.6)))
            if variant == "general_store":
                for k in range(4):
                    m.merge(S.bevel_box(0.6, 0.35, 0.4, 0.08, "sacks", (3.2 + (k % 2) * 0.62, FLOOR + 0.18 +
                                                                       (k // 2) * 0.35, 6.2)))
                m.merge(_barrel(), translate(-3.4, FLOOR, 6.4))
        elif variant == "bank":
            x0, x1, z0, z1 = -5.0, 5.0, -6.0, 6.0
            wall_mat = rng.pick(["brick", "ashlar"])
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, FLOOR, "ashlar", cell=1.0)
            top = FLOOR + 6.4
            H.walls(m, x0, z0, x1, z1, FLOOR, top, wall_mat, 1.0)
            H.flat_roof(m, x0, z0, x1, z1, top, "planks", 0.9, wall_mat, "ashlar", 1.0)
            m.merge(box(x1 - x0 + 0.3, 0.35, 0.4, "ashlar", center=(0.0, top + 0.9, z1 + 0.05)))
            m.merge(box(3.4, 1.0, 0.3, wall_mat, center=(0.0, top + 1.5, z1 - 0.15)))       # pediment block
            _sign(m, "BANK", 0.0, top - 0.6, z1, 4.0, 0.8)
            H.door(m, (0.0, FLOOR, z1), FRONT, 1.6, 2.6, "door_plank", "ashlar")
            for y in (FLOOR + 1.6, FLOOR + 4.6):
                for x in (-3.0, 3.0):
                    _window(m, x, y, z1, 1.1, 1.8)
                    for b in range(4):                                  # bars
                        m.merge(box(0.04, 1.8, 0.04, "iron", center=(x - 0.45 + b * 0.3, y, z1 + 0.06)))
            for k in range(2):
                m.merge(box(2.6 + 0.6 * k, FLOOR * (2 - k) / 2, 0.35, "ashlar",
                            center=(0.0, FLOOR * (2 - k) / 4, z1 + 0.18 + 0.35 * k)))
            ent = (0.0, FLOOR, z1)
        elif variant == "sheriff":
            x0, x1, z0, z1 = -4.0, 4.0, -5.0, 5.0
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, FLOOR, "fieldstone", cell=1.0)
            top = FLOOR + 3.4
            H.walls(m, x0, z0, x1, z1, FLOOR, top, "fieldstone", 1.0)
            H.flat_roof(m, x0, z0, x1, z1, top, "planks", 0.5, "fieldstone", "dark_wood", 1.0)
            _sign(m, "SHERIFF", 0.0, top - 0.3, z1, 4.4, 0.7)
            H.door(m, (-1.4, FLOOR, z1), FRONT, 1.1, 2.2, "door_plank", "dark_wood")
            _window(m, 1.6, FLOOR + 1.5, z1, 1.4, 1.3)
            for xs, nx in ((x0, -1.0), (x1, 1.0)):                    # the cells' barred windows
                for zz in (-2.5, 0.0):
                    H.decal(m, (xs, FLOOR + 2.2, zz), (nx, 0.0), 0.6, 0.5, "gunmetal")
                    for b in range(3):
                        m.merge(box(0.04, 0.5, 0.04, "iron", center=(xs + nx * 0.04, FLOOR + 2.2, zz - 0.2 + b * 0.2)))
            _boardwalk(m, x0, x1, z1, 2.0, roof_y=FLOOR + 2.8, roof="wood_shingle")
            ent = (-1.4, FLOOR, z1)
        elif variant == "livery":
            x0, x1, z0, z1 = -6.0, 6.0, -8.0, 8.0
            wall_mat = rng.pick(["weathered", "boards_red"])
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.2, "dirt")
            H.walls(m, x0, z0, x1, z1, 0.2, 4.6, wall_mat, 2.0)
            H.gable_roof(m, x0, z0, x1, z1, 4.6, 3.4, rng.pick(ROOFS), wall_mat, ridge="z", overhang=0.4, rake=0.0,
                         trim="dark_wood")
            H.door(m, (0.0, 0.2, z1), FRONT, 3.6, 3.6, "door_plank", "dark_wood", frame=0.16)
            H.door(m, (0.0, 5.0, z1), FRONT, 1.6, 1.6, "hay", "dark_wood", frame=0.12)
            m.merge(box(0.2, 0.2, 1.6, "dark_wood", center=(0.0, 7.2, z1 + 0.7)))              # hay hoist beam
            _sign(m, "LIVERY", 0.0, 4.4, z1, 3.2, 0.7)
            for zz in (-5.0, -1.5, 2.0, 5.5):
                for xs, nx in ((x0, -1.0), (x1, 1.0)):
                    H.door(m, (xs, 1.4, zz), (nx, 0.0), 1.0, 0.8, "door_plank", "dark_wood", frame=0.08)
            # a corral at the side
            for k in range(5):
                z = z1 - k * 3.0
                m.merge(box(0.16, 1.6, 0.16, "dark_wood", center=(x1 + 5.0, 0.8, z)))
            for y in (0.6, 1.2):
                m.merge(box(0.08, 0.14, 12.0, "planks", center=(x1 + 5.0, y, z1 - 6.0)))
                for z in (z1, z1 - 12.0):
                    m.merge(box(5.0, 0.14, 0.08, "planks", center=(x1 + 2.5, y, z)))
            ent = (0.0, 0.2, z1)
        elif variant == "church":
            x0, x1, z0, z1 = -4.0, 4.0, -6.0, 6.0
            wall_mat = rng.pick(["boards_white", "boards_white", "adobe"])
            H.floor_slab(m, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, FLOOR, "fieldstone", cell=1.0)
            top = FLOOR + 4.4
            H.walls(m, x0, z0, x1, z1, FLOOR, top, wall_mat, 2.0)
            H.gable_roof(m, x0, z0, x1, z1, top, 3.0, rng.pick(ROOFS), wall_mat, ridge="z", overhang=0.3, rake=0.0,
                         trim="white_paint")
            for zz in (-3.5, 0.0, 3.5):
                for xs, nx in ((x0, -1.0), (x1, 1.0)):
                    H.window(m, (xs, FLOOR + 2.4, zz), (nx, 0.0), 1.0, 2.2,
                             rng.pick(["window_old", "stained_glass"]), "white_paint", sill=False)
            # a belfry on the front of the ridge
            bz = z1 - 1.2
            H.walls(m, -1.0, bz - 1.0, 1.0, bz + 1.0, top + 2.0, top + 4.6, wall_mat, 2.0)
            for x in (-0.9, 0.9):
                for z in (bz - 0.9, bz + 0.9):
                    m.merge(box(0.2, 1.6, 0.2, "white_paint", center=(x, top + 5.4, z)))
            m.merge(box(0.8, 0.8, 0.8, "brass", center=(0.0, top + 5.3, bz)))
            H.spire(m, 0.0, bz, top + 6.2, top + 8.8, 2.4, rng.pick(ROOFS))
            m.merge(box(0.14, 1.4, 0.14, "dark_wood", center=(0.0, top + 9.4, bz)))
            m.merge(box(0.8, 0.14, 0.14, "dark_wood", center=(0.0, top + 9.6, bz)))
            H.door(m, (0.0, FLOOR, z1), FRONT, 1.6, 2.6, "door_plank", "white_paint")
            H.window(m, (0.0, top + 1.4, z1), FRONT, 0.9, 0.9, "stained_glass", "white_paint", sill=False)
            for k in range(2):
                m.merge(box(2.4 + 0.6 * k, FLOOR * (2 - k) / 2, 0.35, "planks",
                            center=(0.0, FLOOR * (2 - k) / 4, z1 + 0.18 + 0.35 * k)))
            ent = (0.0, FLOOR, z1)
        elif variant == "cabin":
            x0, x1, z0, z1 = -3.5, 3.5, -2.5, 2.5
            H.floor_slab(m, x0, z0, x1, z1, 0.0, 0.3, "fieldstone", "planks", 1.0)
            top = 2.7
            H.walls(m, x0, z0, x1, z1, 0.3, top, "logs", 2.0)
            _log_corners(m, x0, z0, x1, z1, 0.3, top)
            H.gable_roof(m, x0, z0, x1, z1 + 1.8, top, 1.8, "wood_shingle", "logs", overhang=0.4, rake=0.4,
                         trim="dark_wood")
            H.posts(m, [x0 + 0.3, 0.0, x1 - 0.3], z1 + 1.6, 0.3, top - 0.15, 0.1, "bark", square=False)
            H.floor_slab(m, x0, z1, x1, z1 + 1.9, 0.0, 0.3, "planks")
            H.door(m, (-1.0, 0.3, z1), FRONT, 1.0, 2.0, "door_plank", "dark_wood")
            _window(m, 1.4, 1.6, z1, 1.0, 1.0)
            H.chimney(m, x1 + 0.4, 0.0, 0.0, top + 2.6, 0.9, 1.2, "fieldstone", "fieldstone")
            m.merge(_woodpile(), translate(x0 - 0.8, 0.0, 0.0))
            ent = (-1.0, 0.3, z1)
        elif variant == "adobe":
            x0, x1, z0, z1 = -4.0, 4.0, -3.0, 3.0
            H.walls(m, x0, z0, x1, z1, 0.0, 3.2, "adobe", 2.0)
            H.flat_roof(m, x0, z0, x1, z1, 3.0, "mud", 0.5, "adobe", "adobe", 2.0)
            for x in (-3.0, -1.5, 0.0, 1.5, 3.0):                        # vigas through the front wall
                m.merge(cylinder(0.1, 0.1, 0.6, "dark_wood", 6, "z", (x, 2.75, z1 + 0.2), cap_mats=("log_end",
                                                                                                  "log_end")))
            H.door(m, (-1.6, 0.0, z1), FRONT, 1.0, 2.0, "door_plank", "dark_wood")
            m.merge(box(1.4, 0.15, 0.15, "dark_wood", center=(-1.6, 2.15, z1 + 0.07)))   # lintel
            for x in (0.6, 2.6):
                H.window(m, (x, 1.5, z1), FRONT, 0.7, 0.8, "window_old", "dark_wood", sill=False)
            for k in range(2):                                           # a ladder to the roof
                m.merge(box(0.06, 3.8, 0.06, "bark", center=(x1 - 0.8 + k * 0.5, 1.9, z1 + 0.35)))
            for r in range(8):
                m.merge(box(0.5, 0.04, 0.04, "bark", center=(x1 - 0.55, 0.3 + r * 0.45, z1 + 0.35)))
            m.merge(S.lathe([(0.8, 0.0), (1.0, 0.4), (0.7, 1.1), (0.2, 1.4), (0.0, 1.45)], 10, "adobe"),
                    translate(x0 - 1.4, 0.0, z1 - 0.8))                  # a beehive oven
            ent = (-1.6, 0.0, z1)
        else:
            raise ValueError(variant)
    b = m.bounds()
    return H.one(f"western_{variant}_{seed}", m, "building", LAYOUT,
                 footprint=[round(b[1][0] - b[0][0], 2), round(b[1][2] - b[0][2], 2)],
                 height=round(b[1][1], 2), entrance=list(ent))


def _log_corners(m, x0, z0, x1, z1, y0, y1, r=0.15):
    """Log ends crossing past each corner, alternating direction course by course."""
    n = max(1, round((y1 - y0) / (2 * r)))
    step = (y1 - y0) / n
    for k in range(n):
        y = y0 + step * (k + 0.5)
        for x in (x0, x1):
            for z in (z0, z1):
                sx, sz = (1 if x == x1 else -1), (1 if z == z1 else -1)
                if k % 2:
                    m.merge(cylinder(r, r, 0.5, "logs", 6, "x", (x + sx * 0.1, y, z), ("log_end", "log_end")))
                else:
                    m.merge(cylinder(r, r, 0.5, "logs", 6, "z", (x, y, z + sz * 0.1), ("log_end", "log_end")))


def _barrel(r=0.3, h=0.85):
    m = S.lathe([(r * 0.85, 0.0), (r, h * 0.5), (r * 0.85, h)], 10, "barrel", caps=True)
    for y in (0.12, h - 0.12):
        m.merge(S.lathe([(r * 0.92, y - 0.03), (r * 0.93, y + 0.03)], 10, "iron", caps=False))
    return m


def _woodpile(n=12):
    """Split logs stacked along z, their cut ends facing +-x."""
    m = Mesh()
    for k in range(n):
        layer, i = divmod(k, 5)
        m.merge(cylinder(0.12, 0.12, 0.6, "logs", 6, "x", (0.0, 0.12 + layer * 0.21, (i - 2) * 0.24 + (layer % 2) * 0.12),
                         ("log_end", "log_end")))
    return m


WAGONS = ["covered_wagon", "buckboard", "stagecoach", "mine_cart", "fire_wagon", "prison_wagon", "doctor_buggy"]


def wagon(variant="covered_wagon", seed=0):
    """Horse-drawn wagons and a mine cart, with wheel parts (wheel_*) for the drive clip.
    fire_wagon: a hand pumper (a brass air chamber, pump beams, a hose reel,
    buckets); prison_wagon: a barred box with an iron-bound door; doctor_buggy:
    a light buggy with a folding hood and the doctor's bag."""
    rng = _rng("wagon", variant, seed)
    m = H.model(f"wagon_{variant}_{seed}", "vehicle", LAYOUT)
    body = Mesh()
    m.add("body", body)
    wheels = []
    with uv_density(1.0):
        if variant == "mine_cart":
            body.merge(box(0.9, 0.7, 1.3, "iron", center=(0.0, 0.65, 0.0), top=(1.15, 1.12)))
            body.merge(sphere(0.5, "rock", 3, 6, (0.0, 0.95, 0.0), stretch=(1.0, 0.45, 1.3), hemisphere=True))
            body.merge(box(0.12, 0.12, 0.3, "iron", center=(0.0, 0.45, 0.78)))
            for name, x, z in (("wheel_fl", 0.38, 0.4), ("wheel_fr", -0.38, 0.4), ("wheel_rl", 0.38, -0.4),
                               ("wheel_rr", -0.38, -0.4)):
                w = cylinder(0.17, 0.17, 0.08, "iron", 8, "x")
                w.merge(cylinder(0.2, 0.2, 0.02, "iron", 8, "x", (0.05 if x < 0 else -0.05, 0.0, 0.0)))
                m.add(name, w, offset=(x, 0.17, z), parent="body")
                wheels.append(name)
            m.meta["wheels"] = wheels
            return m
        paint = rng.pick(["boards_blue", "boards_green", "boards_red", "weathered"])
        if variant == "covered_wagon":
            L, W, bed, r_back, r_front = 4.0, 1.4, 1.0, 0.75, 0.55
            H.floor_slab(body, -W / 2, -L / 2, W / 2, L / 2, bed, bed + 0.6, paint, "planks", 1.0)
            body.merge(H.cover(L - 0.2, 0.95, bed + 0.6))
            body.merge(box(1.4, 0.1, 0.4, "planks", center=(0.0, bed + 0.9, L / 2 + 0.1)))      # seat
        elif variant == "buckboard":
            L, W, bed, r_back, r_front = 3.2, 1.3, 0.9, 0.65, 0.5
            H.floor_slab(body, -W / 2, -L / 2, W / 2, L / 2, bed, bed + 0.3, paint, "planks", 1.0)
            body.merge(box(1.3, 0.5, 0.08, paint, center=(0.0, bed + 0.55, L / 2 - 0.6)))
            body.merge(box(1.2, 0.1, 0.45, "leather", center=(0.0, bed + 0.75, L / 2 - 0.35)))
            body.merge(box(1.2, 0.4, 0.06, "leather", center=(0.0, bed + 0.95, L / 2 - 0.58)))
            for k in range(rng.randrange(1, 4)):
                body.merge(_barrel(0.22, 0.6), translate(0.3 - k * 0.3, bed + 0.3, -0.8 + (k % 2) * 0.5))
        elif variant == "stagecoach":
            L, W, bed, r_back, r_front = 3.6, 1.5, 1.1, 0.8, 0.6
            body.merge(S.bevel_box(1.5, 1.6, 2.2, 0.15, {"default": paint, "top": "leather"}, (0.0, bed + 1.0, 0.0)))
            for sx in (-1, 1):
                H.window(body, (sx * 0.75, bed + 1.3, 0.0), (sx, 0.0), 0.7, 0.6, "window_old", "brass", sill=False)
                H.door(body, (sx * 0.75, bed + 0.3, 0.0), (sx, 0.0), 0.8, 1.4, paint, "brass")
            body.merge(box(1.4, 0.2, 0.9, "leather", center=(0.0, bed + 1.9, 0.0)))           # luggage
            body.merge(box(1.4, 0.12, 0.5, "dark_wood", center=(0.0, bed + 1.45, 1.4)))       # driver's box
            body.merge(box(1.4, 0.7, 0.6, "leather", center=(0.0, bed + 0.5, -1.4)))           # boot
            body.merge(box(0.3, 0.3, 3.4, "dark_wood", center=(0.0, 0.75, 0.0)))
        elif variant == "fire_wagon":
            L, W, bed, r_back, r_front = 3.4, 1.3, 0.95, 0.75, 0.55
            H.floor_slab(body, -W / 2, -L / 2, W / 2, L / 2, bed, bed + 0.45, "boards_red", "planks", 1.0)
            body.merge(S.lathe([(0.0, 0.0), (0.28, 0.05), (0.3, 0.7), (0.22, 0.95), (0.08, 1.1), (0.0, 1.12)], 10,
                               "brass", caps=False), translate(0.0, bed + 0.45, -0.2))      # the air chamber
            for sx in (-1, 1):   # pump beams along both sides, on posts
                body.merge(box(0.08, 0.08, L + 0.8, "dark_wood", center=(sx * (W / 2 + 0.25), bed + 0.95, 0.0)))
                body.merge(box(0.1, 0.55, 0.1, "iron", center=(sx * (W / 2 + 0.1), bed + 0.7, -0.2)))
                for z in (-0.9, 0.5):
                    body.merge(cylinder(0.12, 0.12, 0.25, "leather", 8, "y", (sx * (W / 2 + 0.08), bed + 0.3, z)))
            body.merge(cylinder(0.35, 0.35, 0.9, "canvas", 10, "x", (0.0, bed + 0.8, -L / 2 + 0.25),
                                cap_mats=("boards_red", "boards_red")))          # the hose reel
            body.merge(box(1.2, 0.1, 0.4, "leather", center=(0.0, bed + 0.7, L / 2 - 0.3)))
            body.merge(cylinder(0.12, 0.12, 0.2, "lamp_amber", 8, "y", (0.5, bed + 0.95, L / 2 - 0.1)))
        elif variant == "prison_wagon":
            L, W, bed, r_back, r_front = 3.6, 1.6, 0.95, 0.75, 0.6
            H.floor_slab(body, -W / 2, -L / 2, W / 2, L / 2, bed, bed + 0.15, "dark_wood", "planks", 1.0)
            body.merge(box(W, 1.7, L - 0.9, {"default": "weathered", "back": "door_plank"},
                           center=(0.0, bed + 1.0, -0.45)))
            for sx in (-1, 1):
                for z in (-1.3, -0.3):
                    body.merge(box(0.04, 0.5, 0.7, "iron_bars", center=(sx * (W / 2 + 0.02), bed + 1.35, z)))
                for y in (bed + 0.3, bed + 1.75):
                    body.merge(box(0.03, 0.08, L - 0.9, "iron", center=(sx * (W / 2 + 0.02), y, -0.45)))
            body.merge(box(W + 0.1, 0.1, L - 0.8, "iron", center=(0.0, bed + 1.9, -0.45)))
            body.merge(box(1.4, 0.1, 0.45, "planks", center=(0.0, bed + 0.9, L / 2 - 0.35)))
        elif variant == "doctor_buggy":
            L, W, bed, r_back, r_front = 2.4, 1.1, 0.8, 0.7, 0.6
            H.floor_slab(body, -W / 2, -L / 2 + 0.3, W / 2, L / 2 - 0.2, bed, bed + 0.35, "dark_wood", "planks", 1.0)
            body.merge(box(1.0, 0.12, 0.5, "leather", center=(0.0, bed + 0.55, -0.15)))
            body.merge(box(1.0, 0.45, 0.08, "leather", center=(0.0, bed + 0.8, -0.42)))
            for k in range(4):     # the folding hood, in hoops
                a = 0.25 + k * 0.32
                body.merge(box(1.06, 0.04, 0.05, "iron", center=(0.0, bed + 0.6 + 0.85 * math.sin(a),
                                                                  -0.4 - 0.4 * math.cos(a) + 0.4)))
            body.merge(box(1.06, 0.04, 0.7, "canvas", center=(0.0, bed + 1.45, -0.2)))
            body.merge(box(1.06, 0.8, 0.04, "canvas", center=(0.0, bed + 1.05, -0.58)))
            body.merge(box(0.35, 0.22, 0.2, "leather", center=(0.3, bed + 0.72, -0.1)))        # the bag
            body.merge(box(0.12, 0.04, 0.04, "brass", center=(0.3, bed + 0.85, -0.1)))
        else:
            raise ValueError(variant)
        body.merge(box(0.2, 0.2, L, "dark_wood", center=(0.0, min(r_back, r_front) + 0.05, 0.0)))   # reach
        body.merge(strut((0.0, r_front, L / 2 - 0.3), (0.0, 0.6, L / 2 + 2.6), 0.1, "dark_wood"))       # tongue
        body.merge(box(1.0, 0.08, 0.08, "dark_wood", center=(0.0, 0.62, L / 2 + 2.3)))                 # singletree
        for z, r, ax in ((L / 2 - 0.55, r_front, "f"), (-L / 2 + 0.6, r_back, "r")):
            body.merge(box(W + 0.5, 0.12, 0.12, "iron", center=(0.0, r, z)))
            for x, side in ((W / 2 + 0.2, "l"), (-W / 2 - 0.2, "r")):
                name = f"wheel_{ax}{side}"
                m.add(name, H.wheel(r, 0.08, hub="dark_wood", spokes=8, rim="iron"), offset=(x, r, z),
                      parent="body")
                wheels.append(name)
    m.meta["wheels"] = wheels
    return m


def wagon_clips(variant, seed):
    """idle, and drive (8 spokes: 45 degrees loops; the cart's wheels 8-sided)."""
    return H.drive_clips(lambda: wagon(variant, seed), TAU / 8)


PROPS = ["water_tower", "hitching_post", "trough", "barrel", "crates", "wanted_board", "well", "outhouse",
         "mine_entrance", "street_lamp", "bench", "woodpile", "rails"]


def prop(variant="barrel", seed=0):
    """Street and town props. rails: a 4 m track section with end_a / end_b sockets."""
    rng = _rng("prop", variant, seed)
    m = H.model(f"western_{variant}_{seed}", "prop", LAYOUT)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        if variant == "water_tower":
            h = 6.0
            for x in (-1.6, 1.6):
                for z in (-1.6, 1.6):
                    body.merge(box(0.25, h, 0.25, "dark_wood", center=(x, h / 2, z)))
            for y in (1.5, 4.0):
                for (ax, az), (bx, bz) in (((-1.6, -1.6), (1.6, -1.6)), ((1.6, -1.6), (1.6, 1.6)),
                                           ((1.6, 1.6), (-1.6, 1.6)), ((-1.6, 1.6), (-1.6, -1.6))):
                    body.merge(strut((ax, y, az), (bx, y, bz), 0.12, "dark_wood"))
                    body.merge(strut((ax, y - 1.4, az), (bx, y + 1.0, bz), 0.08, "dark_wood"))
            body.merge(box(4.0, 0.2, 4.0, "planks", center=(0.0, h + 0.1, 0.0)))
            body.merge(S.lathe([(1.9, h + 0.2), (2.0, h + 3.2)], 14, "planks", caps=True))
            for y in (h + 0.6, h + 1.7, h + 2.8):
                body.merge(S.lathe([(1.95, y), (1.97, y + 0.08)], 14, "iron", caps=False))
            H.spire(body, 0.0, 0.0, h + 3.2, h + 4.6, 4.4, "wood_shingle", 14)
            body.merge(strut((1.9, h + 0.8, 0.0), (2.9, h - 0.6, 0.0), 0.2, "dark_wood"))      # spout
        elif variant == "hitching_post":
            for x in (-1.2, 1.2):
                body.merge(box(0.14, 1.1, 0.14, "dark_wood", center=(x, 0.55, 0.0)))
            body.merge(cylinder(0.06, 0.06, 2.7, "bark", 6, "x", (0.0, 1.0, 0.0)))
        elif variant == "trough":
            body.merge(box(2.2, 0.5, 0.7, "planks", center=(0.0, 0.35, 0.0)))
            for x in (-0.9, 0.9):
                body.merge(box(0.12, 0.1, 0.8, "dark_wood", center=(x, 0.05, 0.0)))
            flat_poly([(-1.0, -0.27), (1.0, -0.27), (1.0, 0.27), (-1.0, 0.27)], 0.6, "water", mesh=body)
            body.merge(box(2.3, 0.08, 0.08, "dark_wood", center=(0.0, 0.62, 0.36)))
        elif variant == "barrel":
            for k in range(rng.randrange(1, 4)):
                body.merge(_barrel(), translate((k % 2) * 0.62, 0.0, (k // 2) * 0.6))
        elif variant == "crates":
            for k in range(rng.randrange(2, 5)):
                s = rng.uniform(0.6, 0.8)
                lay = 1 if k == 3 else 0
                body.merge(box(s, s, s, "crate", center=((k % 3) * 0.85 - 0.8 + lay * 0.4, s / 2 + lay * 0.75, 0.0)))
            body.merge(S.bevel_box(0.6, 0.35, 0.45, 0.08, "sacks", (1.2, 0.18, 0.4)))
        elif variant == "wanted_board":
            for x in (-0.8, 0.8):
                body.merge(box(0.12, 2.2, 0.12, "dark_wood", center=(x, 1.1, 0.0)))
            body.merge(box(1.9, 1.1, 0.06, "weathered", center=(0.0, 1.55, 0.04)))
            body.merge(H.gable_roof(Mesh(), -1.05, -0.2, 1.05, 0.3, 2.15, 0.25, "wood_shingle", "dark_wood",
                                    overhang=0.1, rake=0.05, trim="dark_wood"))
            for k in range(rng.randrange(2, 4)):
                H.decal(body, (-0.55 + k * 0.55, 1.55 + rng.uniform(-0.1, 0.1), 0.07), FRONT, 0.45, 0.6, "wanted")
        elif variant == "well":
            body.merge(S.lathe([(0.9, 0.0), (0.9, 0.8), (0.65, 0.8), (0.65, 0.1)], 12, "fieldstone", caps=False,
                               follow=True))
            body.merge(cylinder(0.66, 0.66, 0.02, "water", 12, "y", (0.0, 0.3, 0.0)))
            for x in (-0.85, 0.85):
                body.merge(box(0.14, 2.0, 0.14, "dark_wood", center=(x, 1.6, 0.0)))
            body.merge(H.gable_roof(Mesh(), -1.0, -0.6, 1.0, 0.6, 2.4, 0.6, "wood_shingle", "dark_wood",
                                    overhang=0.15, rake=0.1, trim="dark_wood"))
            body.merge(cylinder(0.09, 0.09, 1.7, "bark", 6, "x", (0.0, 1.8, 0.0)))
            body.merge(box(0.02, 0.7, 0.02, "rope", center=(0.0, 1.4, 0.0)))
            body.merge(cylinder(0.14, 0.12, 0.25, "barrel", 8, "y", (0.0, 0.95, 0.0)))
        elif variant == "outhouse":
            wall_mat = rng.pick(["weathered", "boards_red", "boards_green"])
            H.walls(body, -0.6, -0.6, 0.6, 0.6, 0.0, 2.1, wall_mat, 1.0)
            H.shed_roof(body, -0.6, -0.6, 0.6, 0.6, 2.1, 0.3, "wood_shingle", wall_mat, overhang=0.1, trim="dark_wood")
            H.door(body, (0.0, 0.0, 0.6), FRONT, 0.8, 1.9, "door_plank", "dark_wood", frame=0.06)
            H.decal(body, (0.0, 1.65, 0.63), FRONT, 0.16, 0.16, "gunmetal")            # the vent hole
        elif variant == "mine_entrance":
            # a timbered adit into a rock hillside, rails running out
            body.merge(sphere(4.5, "rock", 4, 9, (0.0, 0.0, -3.5), stretch=(1.3, 0.8, 1.0), hemisphere=True))
            body.merge(box(2.0, 2.5, 2.3, "gunmetal", center=(0.0, 1.25, 0.1)))        # the dark mouth
            for x in (-1.15, 1.15):
                body.merge(box(0.3, 2.8, 0.3, "dark_wood", center=(x, 1.4, 1.3)))
            body.merge(box(2.9, 0.35, 0.4, "dark_wood", center=(0.0, 2.95, 1.3)))
            body.merge(box(1.8, 0.45, 0.06, "weathered", center=(0.0, 3.4, 1.45)))
            body.merge(_rails(5.0).transformed(rot_y(-math.pi / 2)), translate(0.0, 0.0, -0.5))
            for k in range(2):
                body.merge(_barrel(0.25, 0.7), translate(1.9, 0.0, 2.0 + k * 0.6))
        elif variant == "street_lamp":
            body.merge(box(0.14, 3.0, 0.14, "dark_wood", center=(0.0, 1.5, 0.0)))
            body.merge(box(0.08, 0.08, 0.6, "dark_wood", center=(0.0, 2.8, 0.3)))
            body.merge(box(0.25, 0.35, 0.25, "lamp_amber", center=(0.0, 2.55, 0.5)))
            body.merge(box(0.32, 0.06, 0.32, "iron", center=(0.0, 2.75, 0.5)))
        elif variant == "bench":
            body.merge(box(1.8, 0.07, 0.4, "planks", center=(0.0, 0.45, 0.0)))
            body.merge(box(1.8, 0.35, 0.05, "planks", center=(0.0, 0.75, -0.18)))
            for x in (-0.8, 0.8):
                body.merge(box(0.08, 0.45, 0.35, "dark_wood", center=(x, 0.22, 0.0)))
        elif variant == "woodpile":
            body.merge(_woodpile(rng.randrange(10, 16)))
            body.merge(cylinder(0.28, 0.28, 0.45, "bark", 8, "y", (1.0, 0.22, 0.2), ("log_end", "log_end")))
        elif variant == "rails":
            body.merge(_rails(4.0))
            H.run_sockets(m, 4.0)
        else:
            raise ValueError(variant)
    return m


def _rails(length, gauge=0.6):
    """Narrow mine track along +x from x = 0: sleepers and two iron rails."""
    m = Mesh()
    n = max(1, round(length / 0.6))
    for k in range(n):
        m.merge(box(0.18, 0.08, gauge + 0.5, "dark_wood", center=((k + 0.5) * length / n, 0.04, 0.0)))
    for z in (-gauge / 2, gauge / 2):
        m.merge(box(length, 0.08, 0.05, "iron", center=(length / 2, 0.12, z)))
    return m


FENCES = ["split_rail", "picket", "corral", "corral_gate"]


def fence(variant="split_rail", seed=0, length=0.0):
    """A run along +x from x = 0. corral_gate: a 3 m plank gate that swings open."""
    rng = _rng("fence", variant, seed)
    L = length or {"split_rail": 6.0, "picket": 4.0, "corral": 6.0, "corral_gate": 3.4}[variant]
    m = H.model(f"western_fence_{variant}_{seed}", "fence", LAYOUT, length=L)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        if variant == "split_rail":
            # a worm fence: rails zig-zag between crossings 2 m apart
            n = max(1, round(L / 2.0))
            pts = [(L * k / n, 0.35 * (1 if k % 2 else -1)) for k in range(n + 1)]
            for (xa, za), (xb, zb) in zip(pts, pts[1:]):
                for r in range(4):
                    y = 0.06 + r * 0.28 + (0.14 if za > 0 else 0.0)
                    body.merge(strut((xa - 0.1, y, za), (xb + 0.1, y + 0.02, zb), 0.1, "bark"))
        elif variant == "picket":
            wood = rng.pick(["weathered", "boards_white"])
            for x in [L * k / max(1, round(L / 2.0)) for k in range(max(1, round(L / 2.0)) + 1)]:
                body.merge(box(0.1, 1.1, 0.1, "dark_wood", center=(x, 0.55, 0.0)))
            for y in (0.3, 0.8):
                body.merge(box(L, 0.07, 0.04, "dark_wood", center=(L / 2, y, -0.04)))
            count = max(1, int(L / 0.16))
            for k in range(count):
                hgt = 1.0 + rng.uniform(-0.06, 0.02)
                body.merge(box(0.09, hgt, 0.02, wood, center=((k + 0.5) * L / count, hgt / 2 + 0.03, 0.0)))
        elif variant in ("corral", "corral_gate"):
            posts = [0.0, L] if variant == "corral_gate" else [L * k / max(1, round(L / 3.0))
                                                               for k in range(max(1, round(L / 3.0)) + 1)]
            for x in posts:
                body.merge(cylinder(0.12, 0.12, 1.8, "bark", 7, "y", (x, 0.9, 0.0), ("log_end", "log_end")))
            if variant == "corral":
                for y in (0.5, 1.0, 1.5):
                    body.merge(cylinder(0.07, 0.07, L, "bark", 6, "x", (L / 2, y, 0.12), ("log_end", "log_end")))
            else:
                leaf = Mesh()
                gw = L - 0.3
                for y in (0.4, 0.85, 1.3):
                    leaf.merge(box(gw, 0.18, 0.05, "planks", center=(gw / 2, y, 0.0)))
                for x in (0.05, gw - 0.05):
                    leaf.merge(box(0.12, 1.2, 0.06, "planks", center=(x, 0.85, 0.05)))
                leaf.merge(strut((0.1, 0.4, 0.06), (gw - 0.1, 1.3, 0.06), 0.12, "planks", 0.04))
                m.add("leaf", leaf, offset=(0.15, 0.0, 0.0), parent="body")
                H.joint(m, "leaf", "y", -1.5, 0.0)
        else:
            raise ValueError(variant)
    H.run_sockets(m, L)
    return m


def fence_clips(variant, seed):
    if variant == "corral_gate":
        return asm.joint_clips(lambda: fence(variant, seed), 8, 4, "open")
    return H.idle(lambda: fence(variant, seed))


def boardwalk(variant="plain", seed=0, length=0.0):
    """A raised plank walk along +x from x = 0, 2.4 m deep (street edge at +z),
    with end_a / end_b sockets. roofed: posts and a shed roof; steps: steps down to the street."""
    rng = _rng("boardwalk", variant, seed)
    L = length or 4.0
    m = H.model(f"boardwalk_{variant}_{seed}", "walk", LAYOUT, length=L)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        H.floor_slab(body, 0.0, 0.0, L, 2.4, 0.0, FLOOR, "planks")
        if variant == "roofed":
            n = max(1, round(L / 3.0))
            H.posts(body, [0.12 + (L - 0.24) * k / n for k in range(n + 1)], 2.28, FLOOR, FLOOR + 2.8, 0.08,
                    "dark_wood")
            H.shed_roof(body, 0.0, 0.0, L, 2.4, FLOOR + 2.8, 0.4, rng.pick(ROOFS), "dark_wood", overhang=0.0,
                        trim="dark_wood")
        elif variant == "steps":
            for k in range(3):
                hgt = FLOOR * (3 - k) / 3
                body.merge(box(1.6, hgt, 0.3, "planks", center=(L / 2, hgt / 2, 2.55 + 0.3 * k)))
        elif variant == "rail":
            H.railing(body, 0.1, L - 0.1, 2.3, FLOOR, 0.9, "dark_wood", 0.4)
            body.merge(cylinder(0.06, 0.06, L - 0.4, "bark", 6, "x", (L / 2, FLOOR + 0.75, 2.6)))
        elif variant != "plain":
            raise ValueError(variant)
    H.run_sockets(m, L)
    return m


WALKS = ["plain", "roofed", "steps", "rail"]
STREETS = ["dirt", "ruts", "crossing", "sand"]


def street(variant="dirt", seed=0):
    """An 8 x 8 m dirt street tile, top surface at y = 0.05. ruts run along z;
    crossing: ruts both ways."""
    rng = _rng("street", variant, seed)
    m = Mesh()
    top = 0.05
    with uv_density(1.0):
        H.walls(m, -4.0, -4.0, 4.0, 4.0, 0.0, top, "dirt", 1.0)
        flat_poly([(-4, -4), (4, -4), (4, 4), (-4, 4)], top, "sand" if variant == "sand" else "dirt", cell=2.0,
                  mesh=m)
        if variant in ("ruts", "crossing"):
            for x in (-1.6, -0.2, 0.8, 2.2):
                flat_poly([(x - 0.15, -4.0), (x + 0.15, -4.0), (x + 0.15, 4.0), (x - 0.15, 4.0)], top + 0.004, "mud",
                          cell=1.0, mesh=m)
        if variant == "crossing":
            for z in (-1.6, -0.2, 0.8, 2.2):
                flat_poly([(-4.0, z - 0.15), (4.0, z - 0.15), (4.0, z + 0.15), (-4.0, z + 0.15)], top + 0.008, "mud",
                          cell=1.0, mesh=m)
        for k in range(rng.randrange(1, 4)):
            m.merge(sphere(rng.uniform(0.1, 0.25), "rock", 3, 5, (rng.uniform(-3.6, 3.6), top,
                                                                  rng.uniform(-3.6, 3.6)), hemisphere=True))
    return H.one(f"street_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


_LEN = {"length": Param(0.0, 0.0, 30.0, "run length in metres (0: one section)")}
register("western", "building", building, BUILDINGS, ("western", "building"), LAYOUT,
         doc="saloon, hotel, bank, sheriff, general store, livery, barber, assayer, church, log cabin, adobe")
register("western", "wagon", wagon, WAGONS, ("western", "vehicle"), LAYOUT, clips=wagon_clips)
register("western", "prop", prop, PROPS, ("western", "prop"), LAYOUT)
register("western", "fence", fence, FENCES, ("western", "fence"), LAYOUT, clips=fence_clips, params=_LEN)
register("western", "boardwalk", boardwalk, WALKS, ("western", "walk"), LAYOUT, params=_LEN)
register("western", "street", street, STREETS, ("western", "tile"), LAYOUT)
