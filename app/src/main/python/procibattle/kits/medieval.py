"""Medieval kit: a medieval village and market town (atlas layout "rustic",
shared with the western kit). Half-timbered cottages and jettied townhouses,
a tavern, smithy, chapel, longhouse, barn, market hall, watch tower and two
mills; town walls with towers and a gatehouse; carts, market stalls and
village props; wattle, dry-stone and palisade fences; ground tiles.

Buildings stand on y = 0 centred on x, their front door facing +z. Hanging
trade signs show one of signs.MEDIEVAL_SIGNS. The windmill's sails and the
watermill's wheel turn in a "spin" clip, the gatehouse portcullis rises in
"open", carts have wheel parts and a "drive" clip, the catapult and ram a "fire" one. Wall pieces, fences and
the gatehouse run along +x from x = 0 with end_a / end_b sockets (their
outer face is +z). Ground tiles are 8 x 8 m, top surface at y = 0.05.
Standard library only.
"""

import math

from .. import assembly as asm
from .. import shapes as S
from .. import signs
from ..mesh import Mesh, box, cylinder, flat_poly, matmul, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from .kitbash import strut

LAYOUT = "rustic"
TAU = 2 * math.pi
FRONT = (0.0, 1.0)
ROOFS = ["thatch", "thatch", "wood_shingle", "roof_tile", "slate"]
INFILL = ["daub", "daub", "plaster", "weathered"]
TIMBER = ["dark_wood", "dark_wood", "oak"]


def _rng(*key):
    return H.rng_for("medieval", *key)


def _roof(m, x0, z0, x1, z1, y, rise, mat, end_mat, ridge="x", hip=False):
    """A pitched roof; thatch comes thick, deep and hipped at will."""
    thatch = mat == "thatch"
    kw = dict(overhang=0.55 if thatch else 0.35, thick=0.35 if thatch else 0.15,
              trim="thatch" if thatch else "dark_wood", under="thatch" if thatch else "planks")
    if hip:
        return H.hip_roof(m, x0, z0, x1, z1, y, rise, mat, **kw)
    return H.gable_roof(m, x0, z0, x1, z1, y, rise, mat, end_mat, ridge=ridge, rake=0.25 if thatch else 0.15, **kw)


def _window(m, c, n=FRONT, w=0.8, h=1.0, shutters=None):
    H.window(m, c, n, w, h, "window_leaded", "dark_wood", shutters, sill=False)


def hanging_sign(trade, x, y, z, side=1.0):
    """A trade sign hung from an iron bracket off a +z wall at (x, y, z), poking out to the side."""
    m = Mesh()
    m.merge(box(0.06, 0.06, 1.1, "iron", center=(x, y + 0.6, z + 0.55)))
    m.merge(strut((x, y - 0.1, z), (x, y + 0.6, z + 0.9), 0.04, "iron"))
    m.merge(box(0.08, 0.95, 0.5, "dark_wood", center=(x, y - 0.05, z + 0.75)))
    u0, v0, u1, v1 = signs.medieval_cell(trade)
    for nx in (1.0, -1.0):
        H.decal(m, (x + nx * 0.04, y - 0.05, z + 0.75), (nx, 0.0), 0.44, 0.88, "sign_medieval",
                (u0, v0, u1, v1) if nx > 0 else (u1, v0, u0, v1))
    return m


def _timbered(m, rng, x0, z0, x1, z1, y0, y1, infill=None, timber=None, sides="fblr", braces=True):
    """Infill walls with a timber frame laid over them."""
    infill = infill or rng.pick(INFILL)
    timber = timber or rng.pick(TIMBER)
    H.walls(m, x0, z0, x1, z1, y0, y1, infill, 2.0, sides=sides)
    H.half_timber(m, x0, z0, x1, z1, y0, y1, timber, 1.1, braces, 0.16, sides)
    return infill, timber


BUILDINGS = ["cottage", "longhouse", "townhouse", "tavern", "smithy", "chapel", "barn", "market_hall", "watch_tower",
             "windmill", "watermill"]


def building(variant="cottage", seed=0):
    """A village or town building, its front facing +z. windmill / watermill:
    the sails / wheel turn in the "spin" clip."""
    rng = _rng("building", variant, seed)
    m = H.model(f"medieval_{variant}_{seed}", "building", LAYOUT)
    b = Mesh()
    m.add("body", b)
    ent = (0.0, 0.3, 0.0)
    with uv_density(1.0):
        if variant == "cottage":
            x0, x1, z0, z1 = -3.5, 3.5, -2.5, 2.5
            H.floor_slab(b, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.3, "fieldstone", cell=1.0)
            infill, _ = _timbered(b, rng, x0, z0, x1, z1, 0.3, 2.7)
            roof = rng.pick(ROOFS)
            _roof(b, x0, z0, x1, z1, 2.7, 2.6, roof, infill, hip=roof == "thatch" and rng.random() < 0.5)
            H.door(b, (-1.2, 0.3, z1), FRONT, 0.9, 1.9, "door_plank", "dark_wood")
            _window(b, (1.4, 1.6, z1), shutters="door_plank")
            _window(b, (0.0, 1.6, z0), (0.0, -1.0))
            H.chimney(b, x1 - 0.6, 0.0, 2.0, 6.0, 0.8, 0.8, "fieldstone", "fieldstone")
            ent = (-1.2, 0.3, z1)
        elif variant == "longhouse":
            x0, x1, z0, z1 = -7.0, 7.0, -3.0, 3.0
            H.walls(b, x0, z0, x1, z1, 0.0, 1.0, "fieldstone", 1.0)
            _timbered(b, rng, x0, z0, x1, z1, 1.0, 2.6, braces=False)
            _roof(b, x0, z0, x1, z1, 2.6, 3.2, "thatch", "daub", hip=True)
            for x in (-4.0, 3.0):
                H.door(b, (x, 0.0, z1), FRONT, 1.2, 2.0, "door_plank", "dark_wood")
            for x in (-1.5, 5.5):
                _window(b, (x, 1.8, z1), w=0.6, h=0.6, shutters="door_plank")
            b.merge(_woodpile(), translate(x0 - 0.6, 0.0, 1.0))
            ent = (-4.0, 0.0, z1)
        elif variant in ("townhouse", "tavern"):
            # a stone ground floor, timbered upper floors jettied out over the street
            w = 6.0 if variant == "townhouse" else 9.0
            floors = 2
            x0, x1, z0, z1 = -w / 2, w / 2, -4.0, 4.0
            stone = rng.pick(["fieldstone", "ashlar", "plaster"])
            H.floor_slab(b, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.3, "fieldstone", cell=1.0)
            H.walls(b, x0, z0, x1, z1, 0.3, 3.2, stone, 1.0 if stone != "plaster" else 2.0)
            y = 3.2
            infill, timber = rng.pick(INFILL), rng.pick(TIMBER)
            for f in range(floors):
                jut = 0.5 * (f + 1)
                b.merge(box(w + 0.1, 0.25, 8.0 + jut, timber, center=(0.0, y + 0.12, (z0 + z1 + jut) / 2)))
                for k in range(int(w / 0.75) + 1):                          # joist ends under the jetty
                    b.merge(box(0.14, 0.14, 0.2, timber, center=(x0 + 0.1 + k * (w - 0.2) / int(w / 0.75),
                                                                 y - 0.07, z1 + jut - 0.1)))
                _timbered(b, rng, x0, z0, x1, z1 + jut, y + 0.25, y + 2.9, infill, timber)
                for k in range(3 if w < 8 else 4):
                    cx = x0 + w * (k + 0.5) / (3 if w < 8 else 4)
                    _window(b, (cx, y + 1.6, z1 + jut), w=0.9, h=1.1)
                y += 2.9
            roof = rng.pick(["roof_tile", "slate", "wood_shingle", "thatch"])
            _roof(b, x0, z0, x1, z1 + 0.5 * floors, y, 3.4, roof, infill, ridge="z")
            H.chimney(b, x0 + 0.7, -1.5, y - 1.0, y + 3.6, 0.8, 0.8, "brick", "fieldstone")
            if variant == "townhouse":
                H.door(b, (-1.6, 0.3, z1), FRONT, 1.0, 2.1, "door_plank", "dark_wood")
                H.decal(b, (1.0, 1.6, z1), FRONT, 2.4, 1.3, "door_plank")            # a shop's shutter board
                b.merge(box(2.6, 0.1, 0.7, "planks", center=(1.0, 0.95, z1 + 0.35)))   # its counter, let down
                ent = (-1.6, 0.3, z1)
            else:
                H.door(b, (0.0, 0.3, z1), FRONT, 1.4, 2.3, "door_plank", "dark_wood")
                for x in (-3.0, 3.0):
                    _window(b, (x, 1.7, z1), w=1.3, h=1.2)
                b.merge(hanging_sign("tankard", x1 - 0.6, 2.9, z1))
                for k in range(2):
                    b.merge(_barrel(), translate(x0 + 0.6 + k * 0.65, 0.0, z1 + 0.5))
                ent = (0.0, 0.3, z1)
        elif variant == "smithy":
            x0, x1, z0, z1 = -4.0, 4.0, -3.0, 3.0
            H.floor_slab(b, x0 - 0.1, z0 - 0.1, x1 + 3.6, z1 + 0.1, 0.0, 0.2, "cobble", cell=1.0)
            H.walls(b, x0, z0, x1, z1, 0.2, 3.0, "fieldstone", 1.0)
            _roof(b, x0, z0, x1, z1, 3.0, 2.2, rng.pick(["slate", "wood_shingle", "thatch"]), "fieldstone")
            H.door(b, (-1.5, 0.2, z1), FRONT, 1.2, 2.1, "door_plank", "dark_wood")
            _window(b, (1.5, 1.7, z1), w=1.0, h=0.8, shutters="door_plank")
            # an open-sided forge shed on the right: hearth, chimney, anvil, quench tub
            H.posts(b, [x1 + 3.3], z1 - 0.2, 0.2, 2.6, 0.12, "dark_wood")
            H.posts(b, [x1 + 3.3], z0 + 0.2, 0.2, 2.6, 0.12, "dark_wood")
            H.shed_roof(b, x1, z0, x1 + 3.5, z1, 2.6, 0.0, "wood_shingle", "dark_wood", overhang=0.15,
                        trim="dark_wood")
            b.merge(box(1.6, 1.0, 1.4, "fieldstone", center=(x1 + 0.9, 0.7, -1.0)))
            b.merge(box(1.0, 0.1, 0.8, "fire", center=(x1 + 0.9, 1.25, -1.0)))
            H.chimney(b, x1 + 0.7, -1.4, 1.2, 5.6, 0.9, 0.8, "fieldstone", "fieldstone")
            b.merge(_anvil(), translate(x1 + 1.9, 0.2, 1.0))
            b.merge(S.lathe([(0.4, 0.0), (0.45, 0.55)], 10, "barrel"), translate(x1 + 2.8, 0.2, -1.8))
            b.merge(cylinder(0.42, 0.42, 0.02, "water", 10, "y", (x1 + 2.8, 0.7, -1.8)))
            b.merge(hanging_sign("anvil", x0 + 0.5, 2.5, z1))
            ent = (-1.5, 0.2, z1)
        elif variant == "chapel":
            x0, x1, z0, z1 = -3.5, 3.5, -6.0, 5.0
            H.floor_slab(b, x0 - 0.15, z0 - 0.15, x1 + 0.15, z1 + 0.15, 0.0, 0.4, "ashlar", cell=1.0)
            H.walls(b, x0, z0, x1, z1, 0.4, 5.0, "ashlar", 1.0)
            for x in (x0, x1):                                               # buttresses
                for z in (-3.5, -0.5, 2.5):
                    b.merge(box(0.5, 3.4, 0.6, "ashlar", center=(x + (0.25 if x == x1 else -0.25), 2.1, z),
                                top=(0.5, 1.0), shift=(-0.12 if x == x1 else 0.12, 0.0)))
            _roof(b, x0, z0, x1, z1, 5.0, 4.0, rng.pick(["slate", "roof_tile"]), "ashlar", ridge="z")
            for z in (-5.0, -2.0, 1.0, 4.0):
                for xs, nx in ((x0, -1.0), (x1, 1.0)):
                    H.window(b, (xs, 2.8, z - 0.5 if abs(z) > 3 else z), (nx, 0.0), 0.7, 2.0, "stained_glass",
                             "ashlar", sill=False)
            H.window(b, (0.0, 6.4, z1), FRONT, 1.4, 1.4, "stained_glass", "ashlar", sill=False)
            H.door(b, (0.0, 0.4, z1), FRONT, 1.5, 2.6, "door_plank", "ashlar", frame=0.25)
            # a bellcote on the front gable
            b.merge(box(1.6, 2.2, 0.6, "ashlar", center=(0.0, 9.9, z1 - 0.3)))
            H.decal(b, (0.0, 10.1, z1), FRONT, 0.7, 1.0, "gunmetal")
            b.merge(S.lathe([(0.25, 0.0), (0.3, 0.5), (0.05, 0.6)], 8, "brass"), translate(0.0, 9.7, z1 - 0.3))
            H.gable_roof(b, -0.8, z1 - 0.6, 0.8, z1, 11.0, 0.6, "slate", "ashlar", ridge="z", overhang=0.1, rake=0.05,
                         trim="ashlar")
            for k in range(2):
                b.merge(box(2.6 + 0.6 * k, 0.4 * (2 - k) / 2, 0.35, "ashlar",
                            center=(0.0, 0.2 * (2 - k) / 2, z1 + 0.32 + 0.35 * k)))
            ent = (0.0, 0.4, z1)
        elif variant == "barn":
            x0, x1, z0, z1 = -6.0, 6.0, -4.0, 4.0
            H.walls(b, x0, z0, x1, z1, 0.0, 0.6, "fieldstone", 1.0)
            wall_mat = rng.pick(["weathered", "planks"])
            H.walls(b, x0, z0, x1, z1, 0.6, 3.6, wall_mat, 2.0)
            _roof(b, x0, z0, x1, z1, 3.6, 4.0, rng.pick(["thatch", "wood_shingle"]), wall_mat)
            H.door(b, (0.0, 0.0, z1), FRONT, 3.4, 3.4, "door_plank", "oak", frame=0.2)
            H.door(b, (0.0, 0.0, z0), (0.0, -1.0), 3.4, 3.4, "door_plank", "oak", frame=0.2)
            b.merge(_haystack(), translate(x1 + 2.2, 0.0, 1.0))
            ent = (0.0, 0.0, z1)
        elif variant == "market_hall":
            # an open arcade of oak posts under a timbered hall
            x0, x1, z0, z1 = -5.0, 5.0, -3.0, 3.0
            H.floor_slab(b, x0 - 0.2, z0 - 0.2, x1 + 0.2, z1 + 0.2, 0.0, 0.3, "cobble", cell=1.0)
            for x in (x0 + 0.2, -1.65, 1.65, x1 - 0.2):
                for z in (z0 + 0.2, z1 - 0.2):
                    b.merge(box(0.35, 2.8, 0.35, "oak", center=(x, 1.7, z)))
                    for sx in (-1, 1):
                        if x0 < x + sx * 0.6 < x1:
                            b.merge(strut((x, 2.5, z), (x + sx * 0.7, 3.1, z), 0.14, "oak"))
            b.merge(box(10.4, 0.3, 6.4, "oak", center=(0.0, 3.25, 0.0)))
            _timbered(b, rng, x0, z0, x1, z1, 3.4, 6.0)
            for k in range(4):
                _window(b, (x0 + 10.0 * (k + 0.5) / 4, 4.8, z1), w=0.9, h=1.1)
            _roof(b, x0, z0, x1, z1, 6.0, 2.8, rng.pick(["roof_tile", "slate"]), "daub", hip=True)
            b.merge(box(1.0, 1.0, 1.0, "oak", center=(0.0, 9.3, 0.0)))               # a small lantern turret
            H.spire(b, 0.0, 0.0, 9.8, 11.3, 1.3, "slate")
            for k in range(3):
                b.merge(_crate(0.6), translate(-3.0 + k * 0.7, 0.3, 0.5))
            ent = (0.0, 0.3, z1)
        elif variant == "watch_tower":
            r, h = 2.6, 12.0
            stone = rng.pick(["ashlar", "fieldstone", "moss_stone"])
            b.merge(S.lathe([(r + 0.4, 0.0), (r, 1.2), (r, h)], 14, stone, caps=False))
            b.merge(cylinder(r, r, 0.1, "planks", 14, "y", (0.0, h - 0.05, 0.0)))
            b.merge(S.lathe([(r + 0.3, h), (r + 0.3, h + 0.5), (r - 0.2, h + 0.5)], 14, stone, caps=False))
            for k in range(10):                                              # merlons
                a = TAU * (k + 0.5) / 10
                c = ((r + 0.05) * math.cos(a), h + 1.0, (r + 0.05) * math.sin(a))
                b.merge(box(0.9, 1.0, 0.5, stone), matmul(translate(*c), rot_y(-(a + math.pi / 2))))
            H.door(b, (0.0, 0.0, r - 0.02), FRONT, 1.2, 2.2, "door_plank", stone)
            for y, a in ((4.0, 0.0), (7.0, 2.1), (10.0, 4.2)):
                n = (math.sin(a), math.cos(a))
                H.decal(b, (n[0] * r, y, n[1] * r), n, 0.18, 1.0, "gunmetal")    # arrow slits
            b.merge(box(0.1, 3.0, 0.1, "dark_wood", center=(0.0, h + 2.0, 0.0)))
            b.merge(box(1.0, 0.7, 0.02, rng.pick(["cloth_red", "cloth_blue", "cloth_green"]),
                        center=(0.55, h + 3.1, 0.0)))
            ent = (0.0, 0.0, r)
        elif variant == "windmill":
            # a tapering stone tower mill under a turning cap, sails on the front
            stone = rng.pick(["fieldstone", "plaster", "ashlar"])
            h = 9.0
            b.merge(S.lathe([(3.0, 0.0), (2.2, h)], 12, stone, caps=False))
            b.merge(cylinder(2.25, 2.25, 0.2, "dark_wood", 12, "y", (0.0, h + 0.1, 0.0)))
            b.merge(S.lathe([(2.4, h + 0.2), (2.0, h + 1.4), (1.0, h + 2.4), (0.0, h + 2.7)], 12,
                            rng.pick(["thatch", "wood_shingle"])))
            H.door(b, (0.0, 0.0, 2.98), FRONT, 1.1, 2.0, "door_plank", "dark_wood")
            for y in (3.5, 6.5):
                rr = 3.0 - 0.8 * y / h
                _window(b, (0.0, y, rr), w=0.6, h=0.8)
            b.merge(cylinder(0.25, 0.25, 1.6, "dark_wood", 8, "z", (0.0, h + 1.0, 2.0)))
            sails = windmill_sails()
            m.add("sails", sails, offset=(0.0, h + 1.0, 3.0), parent="body")
            H.joint(m, "sails", "z", 0.0, TAU, spin=TAU / 4)
            ent = (0.0, 0.0, 3.0)
        elif variant == "watermill":
            x0, x1, z0, z1 = -4.0, 3.0, -3.0, 3.0
            H.floor_slab(b, x0 - 0.1, z0 - 0.1, x1 + 0.1, z1 + 0.1, 0.0, 0.4, "fieldstone", cell=1.0)
            H.walls(b, x0, z0, x1, z1, 0.4, 3.0, "fieldstone", 1.0)
            infill, _ = _timbered(b, rng, x0, z0, x1, z1, 3.0, 5.4)
            _roof(b, x0, z0, x1, z1, 5.4, 2.6, rng.pick(["roof_tile", "slate", "thatch"]), infill)
            H.door(b, (-1.5, 0.4, z1), FRONT, 1.1, 2.1, "door_plank", "dark_wood")
            _window(b, (1.0, 4.2, z1))
            # the mill race along the right wall, and an undershot wheel turning in it
            H.walls(b, x1 + 1.9, z0 - 1.0, x1 + 2.3, z1 + 1.0, 0.0, 0.6, "fieldstone", 1.0)
            H.floor_slab(b, x1, z0 - 1.0, x1 + 1.9, z1 + 1.0, 0.0, 0.3, "fieldstone", "water", 1.0)
            b.merge(cylinder(0.12, 0.12, 2.2, "iron", 8, "x", (x1 + 0.8, 2.4, 0.0)))
            wheel = water_wheel()
            m.add("wheel", wheel, offset=(x1 + 1.1, 2.4, 0.0), parent="body")
            H.joint(m, "wheel", "x", 0.0, TAU, spin=-TAU / WHEEL_PADDLES)
            ent = (-1.5, 0.4, z1)
        else:
            raise ValueError(variant)
    bb = m.world_mesh().bounds()
    m.meta.update(footprint=[round(bb[1][0] - bb[0][0], 2), round(bb[1][2] - bb[0][2], 2)],
                  height=round(bb[1][1], 2), entrance=list(ent))
    return m


def windmill_sails():
    """Four sails round a hub on the z axis (they turn about z), the hub at the origin."""
    sails = Mesh()
    for k in range(4):
        arm = Mesh()
        arm.merge(box(0.2, 5.5, 0.2, "dark_wood", center=(0.0, 3.0, 0.0)))
        H.plane(arm, (0.12, 1.0, 0.05), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), [(0, 0), (1.3, 0), (1.3, 4.4),
                                                                            (0, 4.4)], "canvas", 1.1,
                inside=(0.6, 3.0, -1.0))
        H.plane(arm, (0.12, 1.0, 0.03), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), [(0, 0), (1.3, 0), (1.3, 4.4),
                                                                            (0, 4.4)], "canvas", 1.1,
                inside=(0.6, 3.0, 1.0))
        for y in (1.5, 3.0, 4.5):
            arm.merge(box(1.5, 0.06, 0.06, "dark_wood", center=(0.75, y, 0.08)))
        sails.merge(arm, rot_z(TAU * k / 4))
    sails.merge(cylinder(0.35, 0.35, 0.4, "dark_wood", 8, "z"))
    return sails


WHEEL_PADDLES = 12


def water_wheel(r=2.0):
    """An undershot wheel turning about the x axis, its hub at the origin."""
    wheel = Mesh()
    for side in (-0.4, 0.4):
        wheel.merge(S.lathe([(r * 0.9, -0.06), (r, -0.06), (r, 0.06), (r * 0.9, 0.06)], 16, "dark_wood",
                            caps=False, follow=True).transformed(rot_z(math.pi / 2)), translate(side, 0.0, 0.0))
    for k in range(WHEEL_PADDLES):
        a = TAU * k / WHEEL_PADDLES
        wheel.merge(box(0.9, 0.5, 0.06, "planks", center=(0.0, r - 0.1, 0.0)), rot_x(a))
        if k % 2 == 0:
            for side in (-0.4, 0.4):
                wheel.merge(box(0.08, r * 1.9, 0.1, "dark_wood", center=(side, 0.0, 0.0)), rot_x(a))
    wheel.merge(cylinder(0.3, 0.3, 1.0, "dark_wood", 8, "x"))
    return wheel


def building_clips(variant, seed):
    if variant in ("windmill", "watermill"):
        return asm.joint_clips(lambda: building(variant, seed), 6, 8, "spin")
    return H.idle(lambda: building(variant, seed))


def _barrel(r=0.3, h=0.85):
    m = S.lathe([(r * 0.85, 0.0), (r, h * 0.5), (r * 0.85, h)], 10, "barrel")
    for y in (0.12, h - 0.12):
        m.merge(S.lathe([(r * 0.92, y - 0.03), (r * 0.93, y + 0.03)], 10, "iron", caps=False))
    return m


def _crate(s=0.7):
    return box(s, s, s, "crate", center=(0.0, s / 2, 0.0))


def _woodpile(n=12):
    m = Mesh()
    for k in range(n):
        layer, i = divmod(k, 5)
        m.merge(cylinder(0.12, 0.12, 0.6, "logs", 6, "x", (0.0, 0.12 + layer * 0.21, (i - 2) * 0.24 + (layer % 2) * 0.12),
                         ("log_end", "log_end")))
    return m


def _haystack(r=1.4, h=2.4):
    m = S.lathe([(r, 0.0), (r * 1.05, h * 0.4), (r * 0.8, h * 0.75), (0.3, h), (0.0, h + 0.1)], 10, "hay")
    m.merge(box(0.08, 0.6, 0.08, "dark_wood", center=(0.0, h + 0.3, 0.0)))
    return m


def _anvil():
    m = box(0.35, 0.5, 0.35, "logs", center=(0.0, 0.25, 0.0))
    m.merge(box(0.22, 0.18, 0.4, "iron", center=(0.0, 0.59, 0.0), top=(1.4, 1.2)))
    m.merge(box(0.28, 0.1, 0.5, "iron", center=(0.0, 0.73, 0.0)))
    m.merge(box(0.14, 0.08, 0.2, "iron", center=(0.0, 0.74, 0.34), top=(0.4, 0.3)))
    return m


def _battlement(m, x0, x1, z, y, stone, depth=0.5, step=1.6):
    """A parapet along x from x0 to x1 standing on y, its outer face at z (+z out), crenellated."""
    m.merge(box(x1 - x0, 0.9, depth, stone, center=((x0 + x1) / 2, y + 0.45, z - depth / 2)))
    n = max(1, round((x1 - x0) / step))
    for k in range(n):
        cx = x0 + (k + 0.5) * (x1 - x0) / n
        m.merge(box((x1 - x0) / n * 0.55, 0.8, depth, stone, center=(cx, y + 1.3, z - depth / 2)))


WALLS = ["straight", "tower", "round_tower", "gate"]


def town_wall(variant="straight", seed=0, length=0.0):
    """Curtain wall pieces along +x from x = 0, their outer face at +z, a wall walk
    at y = 6 with end_a / end_b sockets on the wall's centre line. gate: a
    gatehouse whose portcullis rises in the "open" clip."""
    rng = _rng("wall", variant, seed)
    stone = rng.pick(["ashlar", "fieldstone", "moss_stone", "ashlar"])
    L = length or {"straight": 8.0, "tower": 5.0, "round_tower": 6.0, "gate": 9.0}[variant]
    m = H.model(f"town_wall_{variant}_{seed}", "wall", LAYOUT, length=L)
    b = Mesh()
    m.add("body", b)
    walk = 6.0
    with uv_density(1.0):
        if variant == "straight":
            H.walls(b, 0.0, -1.0, L, 1.0, 0.0, walk, stone, 1.0, sides="fb")
            flat_poly([(0, -1), (L, -1), (L, 1), (0, 1)], walk, "cobble", cell=1.0, mesh=b)
            _battlement(b, 0.0, L, 1.0, walk, stone)
            b.merge(box(L, 0.6, 0.3, stone, center=(L / 2, walk + 0.3, -0.85)))
        elif variant == "tower":
            h = walk + 4.0
            H.walls(b, 0.0, -2.5, L, 2.5, 0.0, h, stone, 1.0)
            flat_poly([(0, -2.5), (L, -2.5), (L, 2.5), (0, 2.5)], h, "planks", cell=1.0, mesh=b)
            _battlement(b, 0.0, L, 2.5, h, stone)
            _battlement(b, 0.0, L, -2.0, h, stone)
            for x in (0.25, L - 0.25):                                # low parapets on the sides
                b.merge(box(0.5, 0.9, 4.0, stone, center=(x, h + 0.45, 0.0)))
            for y in (3.0, 7.0):
                H.decal(b, (L / 2, y, 2.5), FRONT, 0.2, 1.0, "gunmetal")
            for x in (0.0, L):                                       # doors onto the wall walk
                H.door(b, (x, walk, 0.0), (-1.0 if x == 0.0 else 1.0, 0.0), 1.0, 2.0, "door_plank", stone)
        elif variant == "round_tower":
            r, h = L / 2, walk + 4.5
            cx = L / 2
            b.merge(S.lathe([(r + 0.5, 0.0), (r, 1.5), (r, h)], 16, stone, caps=False), translate(cx, 0.0, 0.6))
            b.merge(cylinder(r, r, 0.1, "planks", 16, "y", (cx, h - 0.05, 0.6)))
            b.merge(S.lathe([(r + 0.25, h), (r + 0.25, h + 0.9), (r - 0.3, h + 0.9)], 16, stone, caps=False),
                    translate(cx, 0.0, 0.6))
            for k in range(12):
                a = TAU * (k + 0.5) / 12
                c = (cx + (r + 0.0) * math.cos(a), h + 1.3, 0.6 + (r + 0.0) * math.sin(a))
                b.merge(box(0.8, 0.8, 0.5, stone), matmul(translate(*c), rot_y(-(a + math.pi / 2))))
            for y, a in ((3.5, 0.6), (7.5, -0.6), (5.0, 0.0)):
                n = (math.sin(a), math.cos(a))
                H.decal(b, (cx + n[0] * r, y, 0.6 + n[1] * r), n, 0.2, 1.0, "gunmetal")
            if rng.random() < 0.5:                                    # a conical roof over the battlements
                H.spire(b, cx, 0.6, h + 2.2, h + 5.5, 2 * r, rng.pick(["slate", "roof_tile"]), 12)
        elif variant == "gate":
            h = walk + 3.0
            gw, gh = 3.2, 4.2
            g0, g1 = (L - gw) / 2, (L + gw) / 2
            H.walls(b, 0.0, -2.5, g0, 2.5, 0.0, h, stone, 1.0, sides="fbl")
            H.walls(b, g1, -2.5, L, 2.5, 0.0, h, stone, 1.0, sides="fbr")
            H.walls(b, g0, -2.5, g1, 2.5, gh, h, stone, 1.0, sides="fb")
            H.walls(b, g0 - 0.001, -2.5, g0, 2.5, 0.0, gh, stone, 1.0, sides="r")   # the passage sides
            H.walls(b, g1, -2.5, g1 + 0.001, 2.5, 0.0, gh, stone, 1.0, sides="l")
            H.plane(b, (g0, gh, -2.5), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), [(0, 0), (gw, 0), (gw, 5.0), (0, 5.0)],
                    stone, 1.0, inside=(L / 2, gh + 1.0, 0.0))
            flat_poly([(g0, -2.5), (g1, -2.5), (g1, 2.5), (g0, 2.5)], 0.02, "cobble", cell=1.0, mesh=b)
            for zz, sz in ((2.5, 1), (-2.5, -1)):                     # stepped arch heads
                for x, w in ((g0 + 0.3, 0.6), (g1 - 0.3, 0.6)):
                    b.merge(box(w, 0.6, 0.3, stone, center=(x, gh - 0.3, zz - sz * 0.15)))
                for x in (g0 + 0.1, g1 - 0.1):
                    b.merge(box(0.2, 0.5, 0.3, stone, center=(x, gh - 0.85, zz - sz * 0.15)))
            flat_poly([(0, -2.5), (L, -2.5), (L, 2.5), (0, 2.5)], h, "planks", cell=1.0, mesh=b)
            _battlement(b, 0.0, L, 2.5, h, stone)
            _battlement(b, 0.0, L, -2.0, h, stone)
            for x in (1.2, L - 1.2):                                   # flanking turrets
                b.merge(S.lathe([(1.4, 0.0), (1.2, 1.0), (1.2, h + 1.6)], 10, stone), translate(x, 0.0, 2.4))
                H.spire(b, x, 2.4, h + 1.6, h + 4.0, 2.8, rng.pick(["slate", "roof_tile"]), 10)
            b.merge(box(1.6, 2.4, 0.05, rng.pick(["cloth_red", "cloth_blue", "cloth_green"]),
                        center=(L / 2, gh + 1.8, 2.53)))
            port = Mesh()
            for k in range(7):
                port.merge(box(0.1, gh, 0.1, "iron", center=(-gw / 2 + 0.2 + k * (gw - 0.4) / 6, gh / 2, 0.0)))
            for k in range(6):
                port.merge(box(gw - 0.2, 0.1, 0.1, "iron", center=(0.0, 0.5 + k * (gh - 0.8) / 5, 0.0)))
            for k in range(7):
                port.merge(box(0.06, 0.25, 0.06, "iron", center=(-gw / 2 + 0.2 + k * (gw - 0.4) / 6, -0.1, 0.0),
                               top=(0.1, 0.1)))
            m.add("portcullis", port, offset=(L / 2, 0.25, 1.6), parent="body")
            H.joint(m, "portcullis", "y", 0.0, gh - 0.6, kind="slide")
        else:
            raise ValueError(variant)
    H.run_sockets(m, L)
    return m


def wall_clips(variant, seed):
    if variant == "gate":
        return asm.joint_clips(lambda: town_wall(variant, seed), 8, 3, "open")
    return H.idle(lambda: town_wall(variant, seed))


CARTS = ["cart", "hay_cart", "handcart", "wagon", "water_cart", "cage_cart"]


def cart(variant="cart", seed=0):
    """Carts with spoked wheel parts (wheel_*) for the drive clip; shafts point +z.
    water_cart: the town's fire cart, a great cask on its side, a hand pump
    and a stack of leather buckets; cage_cart: a prisoner's cage of iron bars."""
    rng = _rng("cart", variant, seed)
    m = H.model(f"cart_{variant}_{seed}", "vehicle", LAYOUT)
    b = Mesh()
    m.add("body", b)
    wheels = []
    with uv_density(1.0):
        wood = rng.pick(["planks", "weathered", "oak"])
        if variant == "handcart":
            r, W, L, bed = 0.45, 1.0, 1.4, 0.55
        elif variant == "wagon":
            r, W, L, bed = 0.55, 1.4, 3.6, 0.85
        else:
            r, W, L, bed = 0.75, 1.4, 2.4, 0.85
        H.floor_slab(b, -W / 2, -L / 2, W / 2, L / 2, bed, bed + 0.12, wood, "planks", 1.0)
        for sx in (-1, 1) if variant != "cage_cart" else ():
            b.merge(box(0.06, 0.45, L, wood, center=(sx * (W / 2 - 0.03), bed + 0.35, 0.0)))
        for sz in (-1, 1) if variant != "cage_cart" else ():
            b.merge(box(W, 0.45, 0.06, wood, center=(0.0, bed + 0.35, sz * (L / 2 - 0.03))))
        if variant == "handcart":
            for sx in (-1, 1):
                b.merge(strut((sx * 0.4, bed + 0.1, -L / 2), (sx * 0.4, 0.9, -L / 2 - 1.0), 0.06, "dark_wood"))
                b.merge(strut((sx * 0.4, bed, L / 2 - 0.1), (sx * 0.4, 0.0, L / 2 - 0.1), 0.06, "dark_wood"))
        else:
            for sx in (-1, 1):                                            # shafts for a horse or ox
                b.merge(strut((sx * 0.5, bed, L / 2 - 0.3), (sx * 0.45, 0.9, L / 2 + 2.6), 0.08, "dark_wood"))
        if variant == "hay_cart":
            b.merge(box(W + 0.3, 0.9, L + 0.2, "hay", center=(0.0, bed + 0.75, 0.0), top=(0.8, 0.85)))
            b.merge(sphere(0.9, "hay", 3, 8, (0.0, bed + 1.2, 0.0), stretch=(0.85, 0.5, 1.3), hemisphere=True))
        elif variant == "water_cart":
            cask = S.lathe([(0.5, 0.0), (0.62, 0.8), (0.5, 1.6)], 12, "barrel")
            for y in (0.18, 0.8, 1.42):
                cask.merge(S.lathe([(0.57 if y != 0.8 else 0.63, y - 0.04), (0.58 if y != 0.8 else 0.64, y + 0.04)],
                                   12, "iron", caps=False))
            b.merge(cask.transformed(matmul(translate(0.0, bed + 0.72, 0.8), rot_x(-math.pi / 2))))
            b.merge(box(0.12, 0.6, 0.12, "dark_wood", center=(0.0, bed + 1.6, 0.2)))           # the pump
            b.merge(box(0.06, 0.06, 0.7, "dark_wood", center=(0.0, 0.0, -0.1)).transformed(
                matmul(translate(0.0, bed + 1.9, 0.2), rot_x(0.35))))
            for k in range(3):
                b.merge(cylinder(0.13, 0.11, 0.28, "leather", 8, "y", (0.45 - k * 0.12, bed + 0.26 + k * 0.05,
                                                                       -L / 2 + 0.3)))
        elif variant == "cage_cart":
            h = 1.5
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(box(0.1, h, 0.1, "iron", center=(sx * (W / 2 - 0.05), bed + h / 2, sz * (L / 2 - 0.05))))
                b.merge(box(0.03, h - 0.2, L - 0.2, "iron_bars", center=(sx * (W / 2 - 0.05), bed + h / 2, 0.0)))
            for sz in (-1, 1):
                b.merge(box(W - 0.2, h - 0.2, 0.03, "iron_bars", center=(0.0, bed + h / 2, sz * (L / 2 - 0.05))))
            b.merge(box(W, 0.1, L, {"default": "iron", "top": "planks"}, center=(0.0, bed + h, 0.0)))
            b.merge(box(0.2, 0.12, 0.12, "iron", center=(0.0, bed + 0.9, L / 2 + 0.02)))         # the lock
        elif variant == "wagon":
            cloth = rng.pick(["cloth_red", "cloth_blue", "cloth_green", "canvas"])
            b.merge(H.cover(L - 0.3, W / 2 + 0.02, bed + 0.55, 0.1, mat=cloth))
            b.merge(box(1.2, 0.1, 0.4, "planks", center=(0.0, bed + 0.75, L / 2 + 0.15)))
        else:
            for k in range(rng.randrange(1, 3)):
                b.merge(_barrel(0.22, 0.6) if k % 2 == 0 else _crate(0.5), translate(0.0, bed + 0.12, -0.4 + k * 0.7))
        axles = [0.0] if variant != "wagon" else [L / 2 - 0.6, -L / 2 + 0.6]
        for i, z in enumerate(axles):
            b.merge(box(W + 0.45, 0.1, 0.1, "dark_wood", center=(0.0, r, z)))
            for x, side in ((W / 2 + 0.17, "l"), (-W / 2 - 0.17, "r")):
                name = f"wheel_{'fr'[i] if len(axles) > 1 else 'm'}{side}"
                m.add(name, H.wheel(r, 0.08, hub="dark_wood", spokes=8, rim="iron"), offset=(x, r, z), parent="body")
                wheels.append(name)
        if variant == "handcart":
            b.merge(box(0.08, 0.08, 0.08, "dark_wood", center=(0.0, 0.04, 0.0)))
    m.meta["wheels"] = wheels
    return m


def cart_clips(variant, seed):
    """idle, and drive: 8 spokes, so 45 degrees loops."""
    return H.drive_clips(lambda: cart(variant, seed), TAU / 8)


SIEGE = ["catapult", "ballista", "ram"]


def siege(variant="catapult", seed=0):
    """Siege engines on wheels, pointing +z: a catapult (its arm a part, for the fire clip), a ballista with a bolt
    on the string, and a ram slung under a roof of hides."""
    rng = _rng("siege", variant, seed)
    m = H.model(f"siege_{variant}_{seed}", "vehicle", LAYOUT)
    b = Mesh()
    m.add("body", b)
    wood = rng.pick(["oak", "weathered"])
    with uv_density(1.0):
        W, L, r = (1.5, 2.8, 0.34) if variant != "ballista" else (1.1, 1.9, 0.42)
        bed = r + 0.16
        for sx in (-1, 1):                                                # the frame
            b.merge(box(0.18, 0.2, L, wood, center=(sx * (W / 2 - 0.09), bed, 0.0)))
        for z in (-L / 2 + 0.12, 0.0, L / 2 - 0.12):
            b.merge(box(W - 0.36, 0.16, 0.2, "dark_wood", center=(0.0, bed, z)))
        axles = (L / 2 - 0.45, -L / 2 + 0.45) if variant != "ballista" else (-0.1,)
        if variant == "catapult":
            for sx in (-1, 1):                                            # uprights, braced, and the padded bar
                b.merge(box(0.18, 1.5, 0.22, wood, center=(sx * (W / 2 - 0.09), bed + 0.85, 0.15)))
                b.merge(strut((sx * (W / 2 - 0.09), bed + 0.1, 1.15), (sx * (W / 2 - 0.09), bed + 1.35, 0.22), 0.12,
                              "dark_wood"))
            b.merge(box(W + 0.1, 0.2, 0.2, "dark_wood", center=(0.0, bed + 1.65, 0.15)))
            b.merge(cylinder(0.17, 0.17, 0.6, "leather", 8, "x", (0.0, bed + 1.65, 0.15)))
            b.merge(cylinder(0.17, 0.17, W - 0.4, "rope", 10, "x", (0.0, bed + 0.22, 0.0)))          # the skein
            b.merge(cylinder(0.09, 0.09, W + 0.3, "logs", 8, "x", (0.0, bed + 0.2, -L / 2 + 0.35),
                             ("log_end", "log_end")))                                                # the winch
            for k in range(3):
                b.merge(sphere(0.17, "fieldstone", 4, 7, (-0.35 + k * 0.34, bed + 0.24, 0.8)))
            arm = box(0.14, 1.75, 0.14, "oak", center=(0.0, 0.85, 0.0))
            arm.merge(S.lathe([(0.0, 0.0), (0.24, 0.06), (0.3, 0.2), (0.26, 0.2), (0.0, 0.1)], 8, "dark_wood"),
                      matmul(translate(0.0, 1.75, 0.02), rot_x(math.pi / 2)))
            arm.merge(sphere(0.2, "fieldstone", 4, 7, (0.0, 1.75, 0.2)))
            m.add("arm", arm, offset=(0.0, bed + 0.24, 0.0), rot=(-1.15, 0.0, 0.0), parent="body")
        elif variant == "ballista":
            b.merge(box(0.22, 0.95, 0.22, wood, center=(0.0, bed + 0.5, -0.1)))
            b.merge(strut((0.0, bed + 0.7, -0.2), (0.0, 0.05, -L / 2 - 0.75), 0.14, "dark_wood"))    # the trail
            y = bed + 1.05
            b.merge(box(0.22, 0.16, 2.0, "oak", center=(0.0, y, 0.1)))
            b.merge(box(1.0, 0.12, 0.2, "dark_wood", center=(0.0, y + 0.14, 0.85)))
            for sx in (-1, 1):
                b.merge(cylinder(0.09, 0.09, 0.42, "rope", 8, "y", (sx * 0.4, y + 0.1, 0.85)))
                b.merge(strut((sx * 0.4, y + 0.1, 0.85), (sx * 1.15, y + 0.1, 0.45), 0.09, "oak"))
                b.merge(strut((sx * 1.13, y + 0.1, 0.46), (0.0, y + 0.12, -0.55), 0.025, "rope"))
            b.merge(cylinder(0.035, 0.035, 1.7, "logs", 6, "z", (0.0, y + 0.13, 0.35)))
            b.merge(cylinder(0.075, 0.0, 0.26, "iron", 6, "z", (0.0, y + 0.13, 1.33)))
        else:
            for sx in (-1, 1):
                for z in (-L / 2 + 0.15, L / 2 - 0.15):
                    b.merge(strut((sx * (W / 2 - 0.09), bed, z), (sx * 0.12, bed + 1.75, z), 0.13, "dark_wood"))
            b.merge(box(0.16, 0.16, L + 0.3, wood, center=(0.0, bed + 1.75, 0.0)))
            b.merge(H.gable_roof(Mesh(), -W / 2 - 0.05, -L / 2, W / 2 + 0.05, L / 2, bed + 1.05, 0.85, "leather",
                                 "dark_wood", ridge="z", overhang=0.12, rake=0.1, trim="dark_wood", thick=0.09,
                                 under="planks"))
            log = cylinder(0.2, 0.2, L + 0.7, "logs", 10, "z", (0.0, -0.75, 0.2), ("log_end", "log_end"))
            log.merge(cylinder(0.25, 0.17, 0.4, "iron", 10, "z", (0.0, -0.75, 0.2 + L / 2 + 0.45)))
            for z in (-0.8, 0.8):
                log.merge(cylinder(0.21, 0.21, 0.1, "iron", 10, "z", (0.0, -0.75, z)))
                for sx in (-1, 1):
                    log.merge(strut((sx * 0.21, -0.75, z), (sx * 0.05, 0.0, z), 0.035, "rope"))
            m.add("arm", log, offset=(0.0, bed + 1.6, 0.0), parent="body")
        wheels = []
        for i, z in enumerate(axles):
            b.merge(box(W + 0.3, 0.1, 0.1, "dark_wood", center=(0.0, r, z)))
            b.merge(box(0.16, bed - r + 0.02, 0.16, "dark_wood", center=(0.0, (bed + r) / 2, z)))
            for x, side in ((W / 2 + 0.1, "l"), (-W / 2 - 0.1, "r")):
                name = f"wheel_{'fr'[i] if len(axles) > 1 else 'm'}{side}"
                m.add(name, H.wheel(r, 0.12, hub="dark_wood", spokes=6, rim="iron"), offset=(x, r, z), parent="body")
                wheels.append(name)
    m.meta["wheels"] = wheels
    return m


def siege_clips(variant, seed):
    """idle, and fire: the catapult's arm flies up and creeps back down; the ram swings."""
    out = H.idle(lambda: siege(variant, seed))
    if variant == "ballista":
        return out
    frames = []
    for k in range(16):
        m = siege(variant, seed)
        t = k / 16
        if variant == "catapult":
            m.parts["arm"].rot = (-1.15 + 1.2 * (min(1.0, t * 6) if t < 0.3 else 1 - (t - 0.3) / 0.7), 0.0, 0.0)
        else:
            m.parts["arm"].offset = (0.0, m.parts["arm"].offset[1], 0.45 * math.sin(TAU * t))
        frames.append(m)
    out["fire"] = {"models": frames, "fps": 12, "loop": variant == "ram", "rigid": True}
    return out


PROPS = ["well", "market_stall", "barrel", "crates", "woodpile", "haystack", "stocks", "hanging_sign", "trough",
         "signpost", "brazier", "beehives", "banner"]


def prop(variant="well", seed=0):
    """Village props. hanging_sign: a trade sign on its own post (the seed picks the trade)."""
    rng = _rng("prop", variant, seed)
    m = H.model(f"medieval_{variant}_{seed}", "prop", LAYOUT)
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "well":
            b.merge(S.lathe([(1.0, 0.0), (1.0, 0.9), (0.7, 0.9), (0.7, 0.1)], 12, "fieldstone", caps=False,
                            follow=True))
            b.merge(cylinder(0.71, 0.71, 0.02, "water", 12, "y", (0.0, 0.35, 0.0)))
            for x in (-0.95, 0.95):
                b.merge(box(0.16, 2.2, 0.16, "dark_wood", center=(x, 1.7, 0.0)))
            roof = rng.pick(["thatch", "wood_shingle", "roof_tile"])
            b.merge(H.gable_roof(Mesh(), -1.1, -0.7, 1.1, 0.7, 2.6, 0.8, roof, "dark_wood", overhang=0.2, rake=0.1,
                                 trim="dark_wood", thick=0.12, under="planks"))
            b.merge(cylinder(0.1, 0.1, 1.9, "logs", 6, "x", (0.0, 1.9, 0.0), ("log_end", "log_end")))
            b.merge(box(0.02, 0.8, 0.02, "rope", center=(0.0, 1.45, 0.0)))
            b.merge(cylinder(0.15, 0.13, 0.25, "barrel", 8, "y", (0.0, 0.95, 0.0)))
        elif variant == "market_stall":
            for x in (-1.2, 1.2):
                for z in (-0.6, 0.6):
                    b.merge(box(0.1, 2.3 if z < 0 else 2.0, 0.1, "dark_wood", center=(x, (2.3 if z < 0 else 2.0) / 2,
                                                                                    z)))
            b.merge(box(2.5, 0.9, 1.0, "planks", center=(0.0, 0.45, 0.0)))
            stripe = rng.pick(["stripes_red", "stripes_blue", "cloth_green"])
            H.plane(b, (-1.35, 1.95, 0.9), (1.0, 0.0, 0.0), (0.0, 0.42 / 1.64, -1.6 / 1.64),
                    [(0, 0), (2.7, 0), (2.7, 1.64), (0, 1.64)], stripe, (0.9, 1.64), inside=(0.0, 1.0, 0.0))
            H.plane(b, (-1.35, 1.95, 0.9), (1.0, 0.0, 0.0), (0.0, 0.42 / 1.64, -1.6 / 1.64),
                    [(0, 0), (2.7, 0), (2.7, 1.64), (0, 1.64)], stripe, (0.9, 1.64), inside=(0.0, 3.0, 0.0))
            H.sheet((-1.35, 0.9), (1.35, 0.9), 1.7, 1.95, stripe, (0.9, 0.25), b)
            goods = rng.pick(["cloth", "produce", "pots"])
            for k in range(5):
                x = -1.0 + k * 0.5
                if goods == "cloth":
                    b.merge(cylinder(0.1, 0.1, 0.6, rng.pick(["cloth_red", "cloth_blue", "cloth_green"]), 8, "z",
                                     (x, 1.0, 0.0)))
                elif goods == "produce":
                    b.merge(box(0.4, 0.15, 0.5, "planks", center=(x, 0.97, 0.0)))
                    b.merge(sphere(0.18, rng.pick(["leaves", "hay", "flowers"]), 3, 5, (x, 1.07, 0.0),
                                   stretch=(1.0, 0.6, 1.2)))
                else:
                    b.merge(S.lathe([(0.08, 0.0), (0.16, 0.12), (0.08, 0.3), (0.1, 0.34)], 8, "terracotta"),
                            translate(x, 0.9, rng.uniform(-0.2, 0.2)))
        elif variant == "barrel":
            for k in range(rng.randrange(1, 4)):
                b.merge(_barrel(), translate((k % 2) * 0.62, 0.0, (k // 2) * 0.6))
        elif variant == "crates":
            for k in range(rng.randrange(2, 5)):
                s = rng.uniform(0.55, 0.75)
                lay = 1 if k == 3 else 0
                b.merge(_crate(s), translate((k % 3) * 0.8 - 0.8 + lay * 0.4, lay * 0.7, 0.0))
            b.merge(S.bevel_box(0.6, 0.35, 0.45, 0.08, "sacks", (1.2, 0.18, 0.4)))
        elif variant == "woodpile":
            b.merge(_woodpile(rng.randrange(10, 16)))
            b.merge(cylinder(0.28, 0.28, 0.45, "bark", 8, "y", (1.0, 0.22, 0.2), ("log_end", "log_end")))
        elif variant == "haystack":
            b.merge(_haystack(rng.uniform(1.2, 1.6), rng.uniform(2.0, 2.8)))
        elif variant == "stocks":
            for x in (-0.9, 0.9):
                b.merge(box(0.16, 1.0, 0.16, "dark_wood", center=(x, 0.5, 0.0)))
            for y in (0.55, 0.75):
                b.merge(box(1.9, 0.18, 0.14, "oak", center=(0.0, y, 0.0)))
            for x in (-0.5, 0.0, 0.5):
                H.decal(b, (x, 0.65, 0.07), FRONT, 0.14, 0.14, "gunmetal")
            b.merge(box(1.6, 0.06, 0.3, "planks", center=(0.0, 0.3, -0.35)))
        elif variant == "hanging_sign":
            trade = rng.pick(signs.MEDIEVAL_SIGNS)
            b.merge(box(0.14, 2.6, 0.14, "dark_wood", center=(0.0, 1.3, 0.0)))
            b.merge(hanging_sign(trade, 0.0, 2.0, 0.07))
            m.meta["trade"] = trade
        elif variant == "trough":
            b.merge(box(2.0, 0.5, 0.6, "fieldstone", center=(0.0, 0.25, 0.0)))
            flat_poly([(-0.85, -0.2), (0.85, -0.2), (0.85, 0.2), (-0.85, 0.2)], 0.51, "water", mesh=b)
        elif variant == "signpost":
            b.merge(box(0.14, 2.6, 0.14, "dark_wood", center=(0.0, 1.3, 0.0)))
            for k in range(rng.randrange(2, 4)):
                a = rng.uniform(0, TAU)
                arm = box(1.0, 0.22, 0.05, "weathered", center=(0.55, 2.2 - k * 0.32, 0.0))
                arm.merge(box(0.2, 0.16, 0.05, "weathered", center=(1.12, 2.2 - k * 0.32, 0.0), top=(0.2, 1.0)))
                b.merge(arm, rot_y(a))
        elif variant == "brazier":
            b.merge(S.lathe([(0.25, 0.9), (0.4, 1.15), (0.42, 1.2)], 8, "iron", caps=False))
            b.merge(cylinder(0.38, 0.38, 0.02, "fire", 8, "y", (0.0, 1.15, 0.0)))
            b.merge(sphere(0.28, "fire", 3, 6, (0.0, 1.2, 0.0), stretch=(1.0, 1.4, 1.0), hemisphere=True))
            for k in range(3):
                a = TAU * k / 3
                b.merge(strut((0.0, 0.9, 0.0), (0.4 * math.cos(a), 0.0, 0.4 * math.sin(a)), 0.05, "iron"))
        elif variant == "beehives":
            b.merge(box(2.0, 0.08, 0.6, "planks", center=(0.0, 0.5, 0.0)))
            for x in (-0.8, 0.8):
                b.merge(box(0.1, 0.5, 0.5, "dark_wood", center=(x, 0.25, 0.0)))
            for x in (-0.6, 0.0, 0.6):                                 # straw skeps
                b.merge(S.lathe([(0.25, 0.0), (0.26, 0.2), (0.18, 0.42), (0.0, 0.5)], 8, "thatch"),
                        translate(x, 0.54, 0.0))
        elif variant == "banner":
            b.merge(cylinder(0.05, 0.05, 4.0, "dark_wood", 6, "y", (0.0, 2.0, 0.0)))
            b.merge(box(0.9, 0.05, 0.05, "dark_wood", center=(0.4, 3.9, 0.0)))
            cloth = rng.pick(["cloth_red", "cloth_blue", "cloth_green"])
            H.sheet((0.0, 0.0), (0.8, 0.0), 2.3, 3.85, cloth, (0.8, 1.55), b)
            b.merge(box(0.36, 0.36, 0.06, "gold"), matmul(translate(0.4, 3.2, 0.0), rot_z(math.pi / 4)))
        else:
            raise ValueError(variant)
    return m


FENCES = ["wattle", "stone_wall", "palisade", "hurdle_gate"]


def fence(variant="wattle", seed=0, length=0.0):
    """A run along +x from x = 0. hurdle_gate: a wattle hurdle hung as a gate, swinging open."""
    rng = _rng("fence", variant, seed)
    L = length or {"wattle": 4.0, "stone_wall": 6.0, "palisade": 4.0, "hurdle_gate": 1.8}[variant]
    m = H.model(f"medieval_fence_{variant}_{seed}", "fence", LAYOUT, length=L)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        if variant in ("wattle", "hurdle_gate"):
            panel = body if variant == "wattle" else Mesh()
            run = L if variant == "wattle" else L - 0.25
            n = max(2, round(run / 0.5))
            for k in range(n + 1):
                x = run * k / n
                panel.merge(cylinder(0.04, 0.04, 1.1, "bark", 5, "y", (x, 0.55, 0.0)))
            for r in range(9):                                     # withies woven in and out
                y = 0.12 + r * 0.1
                for k in range(n):
                    z = 0.035 * (1 if (k + r) % 2 else -1)
                    panel.merge(box(run / n + 0.04, 0.08, 0.03, "bark", center=(run * (k + 0.5) / n, y, z)))
            if variant == "hurdle_gate":
                for x in (0.0, L):
                    body.merge(cylinder(0.08, 0.08, 1.3, "bark", 6, "y", (x, 0.65, 0.0)))
                m.add("leaf", panel, offset=(0.12, 0.0, 0.0), parent="body")
                H.joint(m, "leaf", "y", -1.5, 0.0)
        elif variant == "stone_wall":
            body.merge(box(L, 0.9, 0.7, "fieldstone", center=(L / 2, 0.45, 0.0), top=(1.0, 0.75)))
            n = max(1, int(L / 0.35))
            for k in range(n):                                       # an upright coping
                hgt = rng.uniform(0.22, 0.32)
                body.merge(box(L / n - 0.04, hgt, 0.3, "fieldstone", center=((k + 0.5) * L / n, 0.9 + hgt / 2, 0.0)))
        elif variant == "palisade":
            n = max(1, int(L / 0.3))
            for k in range(n):
                x = (k + 0.5) * L / n
                hgt = 2.6 + rng.uniform(-0.15, 0.15)
                body.merge(cylinder(0.15, 0.15, hgt, "logs", 6, "y", (x, hgt / 2, 0.0)))
                body.merge(cylinder(0.15, 0.0, 0.4, "logs", 6, "y", (x, hgt + 0.2, 0.0)))
            for y in (0.8, 2.0):
                body.merge(box(L, 0.15, 0.1, "dark_wood", center=(L / 2, y, -0.2)))
        else:
            raise ValueError(variant)
    H.run_sockets(m, L)
    return m


def fence_clips(variant, seed):
    if variant == "hurdle_gate":
        return asm.joint_clips(lambda: fence(variant, seed), 8, 4, "open")
    return H.idle(lambda: fence(variant, seed))


GROUNDS = ["cobble", "path", "grass", "mud", "square"]


def ground(variant="cobble", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. path: a dirt track along z
    through grass; square: cobbles round a raised stone centre."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    top = 0.05
    with uv_density(1.0):
        H.walls(m, -4.0, -4.0, 4.0, 4.0, 0.0, top, "dirt", 1.0)
        if variant == "path":
            xs = [-4.0, -1.2, 1.2, 4.0]
            for i, mat in enumerate(("grass", "dirt", "grass")):
                flat_poly([(xs[i], -4), (xs[i + 1], -4), (xs[i + 1], 4), (xs[i], 4)], top, mat, cell=2.0, mesh=m)
        else:
            mat = {"cobble": "cobble", "grass": "grass", "mud": "mud", "square": "cobble"}[variant]
            flat_poly([(-4, -4), (4, -4), (4, 4), (-4, 4)], top, mat, cell=1.0 if mat == "cobble" else 2.0, mesh=m)
        if variant == "square":
            H.floor_slab(m, -1.5, -1.5, 1.5, 1.5, top, top + 0.2, "ashlar", cell=1.0)
        if variant in ("grass", "path"):
            for k in range(rng.randrange(2, 5)):
                m.merge(sphere(rng.uniform(0.2, 0.4), "leaves", 3, 5, (rng.choice((-3.2, 3.2)), top,
                                                                       rng.uniform(-3.5, 3.5)), hemisphere=True))
    return H.one(f"ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


_LEN = {"length": Param(0.0, 0.0, 30.0, "run length in metres (0: one section)")}
register("medieval", "building", building, BUILDINGS, ("medieval", "building"), LAYOUT, clips=building_clips,
         doc="cottage, longhouse, jettied townhouse, tavern, smithy, chapel, barn, market hall, watch tower, mills")
register("medieval", "town_wall", town_wall, WALLS, ("medieval", "wall"), LAYOUT, clips=wall_clips,
         params={"length": Param(0.0, 0.0, 30.0, "straight wall length in metres (0: 8 m)")})
register("medieval", "cart", cart, CARTS, ("medieval", "vehicle"), LAYOUT, clips=cart_clips)
register("medieval", "siege", siege, SIEGE, ("medieval", "vehicle"), LAYOUT, clips=siege_clips,
         doc="a catapult, a ballista and a ram, on wheels; the first and last have a fire clip")
register("medieval", "prop", prop, PROPS, ("medieval", "prop"), LAYOUT)
register("medieval", "fence", fence, FENCES, ("medieval", "fence"), LAYOUT, clips=fence_clips, params=_LEN)
register("medieval", "ground", ground, GROUNDS, ("medieval", "tile"), LAYOUT)
