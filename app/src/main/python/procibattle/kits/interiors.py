"""House interiors and dungeon entrances, in the "dungeon" atlas (so they
share a texture with the dungeons they lead down to).

Pieces (on the 2 m grid, floors at y = 0, walls facing +z with their
thickness behind z = 0, like the dungeon kit's):

  floor      a 2 x 2 m floor tile: planks, oak, flagstone, fieldstone,
             cobble, dirt, checker, hay
  wall       a 2 m length of wall: plaster, timber (daub between beams),
             stone, log, panelled, brick; `opening` puts a window, a door
             (with an "open" clip) or an open arch in it
  ceiling    a 2 x 2 m ceiling at `height`: beamed, plaster, planks
  stairs     a wooden flight up one storey, a ladder, or a flight down
  fireplace  hearth, cooking (a pot on a crane) and grand (a mantel)
  furniture  bar counter, bottle shelf, tables, stools, pews, lectern,
             anvil, forge, cupboard, wardrobe, rug, chandelier, keg rack,
             display counter, dresser, workbench, goods shelf, grindstone,
             quench tub, cradle
  room       a furnished room: tavern, cottage, shop, smithy, chapel,
             bedroom, with its door in the south (+z) wall; meta["spots"]
             says where people go (the keeper, seats, beds, work)
  entrance   the way down into a dungeon: cave, crypt, barrow, mine,
             cellar, ruins, culvert, tower; a flight from the "mouth"
             socket on the ground down to the "inside" socket at the bottom,
             where a dungeon's start goes

Wall furniture has its back on z = 0; floor furniture stands round the
origin, front toward +z.
"""

import math

from .. import assembly as asm
from ..mesh import Mesh, apply, box, cylinder, flat_poly, loft, ring, rot_x, rot_y, rot_z, sphere, translate
from ..mesh import compose, wall
from ..registry import Param, register
from . import dungeon as D
from . import houses as H
from . import items

LAYOUT = "dungeon"
C = D.C
THICK = 0.3
HEIGHT = 3.0
CUT_H = 1.2
DOOR_W, DOOR_H = 1.2, 2.2
WIN_W, SILL, WIN_TOP = 1.0, 0.9, 2.1


def rng_for(*key):
    return H.rng_for("interior", *key)


def model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- floors, walls, ceilings

FLOORS = ["planks", "oak", "flagstone", "fieldstone", "cobble", "dirt", "checker", "hay"]
_FLOOR_MAT = {"checker": "floor_checker"}


def _floor_mat(variant):
    return _FLOOR_MAT.get(variant, variant)


def floor_asset(variant="planks", seed=0):
    """One 2 x 2 m floor tile, centred on the origin."""
    m = Mesh()
    D.floor_cell(m, 0.0, 0.0, _floor_mat(variant))
    m.merge(box(C, 0.2, C, "stone", center=(0.0, -0.106, 0.0)))
    out = H.one(f"floor_{variant}_{seed}", m, "floor", LAYOUT)
    asm.add_socket(out, "top", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "body", 1.0)
    return out


WALLS = ["plaster", "timber", "stone", "log", "panelled", "brick"]
_WALL_FACE = {"plaster": "plaster", "timber": "daub", "stone": "fieldstone", "log": "logs", "panelled": "plaster",
              "brick": "brick",
              # castles (walkable kit): dressed stone, and the rough walls of cellars and cells
              "ashlar": "ashlar", "rough": "dungeon_wall", "brickwork": "dungeon_brick"}
_STONE = {"stone", "ashlar", "rough", "brickwork"}
OPENINGS = ["none", "window", "door", "arch"]


def _run(m, x0, x1, y0, y1, face, back=True):
    """A slab of wall from x0 to x1 along z = 0 (THICK behind), y0 to y1."""
    if x1 - x0 < 1e-6 or y1 - y0 < 1e-6:
        return
    D.wall_run(m, (x0, 0.0), (x1, 0.0), (0.0, 1.0), y0, y1, face, "dark_wood", back=False)
    if back:
        wall((x1, -THICK), (x0, -THICK), y0, y1, face, cell=C, outside=((x0 + x1) / 2, -THICK - 1.0), mesh=m)
    if y0 > 0:  # the underside (a lintel's)
        m.poly([(x0, y0, 0.0), (x1, y0, 0.0), (x1, y0, -THICK), (x0, y0, -THICK)], face,
               outward=((x0 + x1) / 2, y0 - 1.0, -THICK / 2))


def _hole(opening, height):
    """(half width, bottom, top) of the opening in a wall of this height, or None."""
    if opening == "window" and height >= WIN_TOP + 0.2:
        return WIN_W / 2, SILL, WIN_TOP
    if opening in ("door", "arch") and height >= DOOR_H:
        return DOOR_W / 2, 0.0, min(DOOR_H, height)
    if opening in ("door", "arch"):  # a cut-down wall: just the gap
        return DOOR_W / 2, 0.0, height
    return None


def wall_mesh(style="plaster", opening="none", height=HEIGHT, glass="window_leaded"):
    """One 2 m wall from x = -1 to 1, facing +z: its mesh, and the door leaf
    (or None) hinged at x = -DOOR_W / 2."""
    m = Mesh()
    face = _WALL_FACE[style]
    hole = _hole(opening, height)
    lower = "planks" if style == "panelled" else None
    if hole is None:
        spans = [(-1.0, 1.0, 0.0, height)]
    else:
        hw, b, t = hole
        spans = [(-1.0, -hw, 0.0, height), (hw, 1.0, 0.0, height), (-hw, hw, 0.0, b), (-hw, hw, t, height)]
    for x0, x1, y0, y1 in spans:
        if lower and y0 < 1.0 < y1:
            _run(m, x0, x1, y0, 1.0, lower)
            _run(m, x0, x1, 1.0, y1, face)
        else:
            _run(m, x0, x1, y0, y1, lower if lower and y1 <= 1.0 else face)
    if lower:
        m.merge(box(2.0, 0.06, 0.05, "dark_wood", center=(0.0, 1.0, 0.025)))
    if style == "timber":
        _beams(m, hole, height)
    leaf = None
    if hole is not None:
        hw, b, t = hole
        trim = "ashlar" if style in _STONE else "dark_wood"
        for s in (-1, 1):
            # 6 mm proud of the reveals, so the trim's faces never lie in the wall's
            m.merge(box(0.12, t - b, THICK + 0.06, trim, center=(s * (hw + 0.054), (b + t) / 2, -THICK / 2)))
        if t < height:
            m.merge(box(2 * hw + 0.36, 0.16, THICK + 0.06, trim, center=(0.0, t + 0.074, -THICK / 2)))
        if opening == "window":
            m.merge(box(2 * hw + 0.2, 0.06, THICK + 0.14, trim, center=(0.0, b - 0.03, -THICK / 2 + 0.04)))
            for sgn in (1, -1):  # the glass, seen from both sides
                pts = [(-hw, b, -THICK / 2), (hw, b, -THICK / 2), (hw, t, -THICK / 2), (-hw, t, -THICK / 2)]
                uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
                m.poly(pts if sgn > 0 else pts[::-1], glass, outward=(0.0, (b + t) / 2, -THICK / 2 - sgn),
                       uvs=uvs if sgn > 0 else uvs[::-1])
        if opening == "door" and t >= DOOR_H:
            leaf = box(DOOR_W - 0.04, DOOR_H - 0.03, 0.06, {"front": "door_plank", "back": "door_plank",
                                                             "default": "dark_wood"},
                       center=(DOOR_W / 2, DOOR_H / 2, 0.0))
            leaf.merge(box(0.06, 0.05, 0.08, "iron", center=(DOOR_W - 0.15, 1.0, 0.05)))
    return m, leaf


def _beams(m, hole, height):
    """Timber framing proud of the face: posts, a wall plate, a rail and a brace."""
    mat = "dark_wood"
    for x in (-0.94, 0.94):
        m.merge(box(0.12, height, 0.05, mat, center=(x, height / 2, 0.02)))
    m.merge(box(2.0, 0.14, 0.05, mat, center=(0.0, height - 0.07, 0.02)))
    if hole is None:
        m.merge(box(1.76, 0.1, 0.05, mat, center=(0.0, 1.1, 0.02)))
        dx, dy = 1.6, height - 1.4
        brace = box(math.hypot(dx, dy), 0.1, 0.04, mat, center=(0.0, 0.0, -0.005))  # behind the rail and posts
        m.merge(brace.transformed(compose(translate(0.0, 1.15 + dy / 2, 0.02), rot_z(math.atan2(dy, dx)))))
    else:
        hw, b, t = hole
        if b > 0.2:
            m.merge(box(1.76, 0.1, 0.05, mat, center=(0.0, b - 0.05, 0.02)))


def wall_asset(variant="plaster", seed=0, height=HEIGHT, opening="none"):
    """A 2 m wall piece from x = -1 to 1 facing +z, THICK deep behind it."""
    glass = "stained_glass" if rng_for("glass", seed).random() < 0.15 else "window_leaded"
    body, leaf = wall_mesh(variant, opening, height, glass)
    m = model(f"wall_{variant}_{opening}_{seed}", "wall", style=variant, opening=opening, height=height)
    m.add("body", body)
    if leaf is not None:
        m.add("leaf", leaf, (-DOOR_W / 2 + 0.02, 0.0, -0.05))
        H.joint(m, "leaf", "y", 0.0, -1.6)
    asm.add_socket(m, "left", (-1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 1.0)
    asm.add_socket(m, "right", (1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 1.0)
    return m


CEILINGS = ["beamed", "plaster", "planks"]


def ceiling_mesh(variant, height, x0=-1.0, x1=1.0, z0=-1.0, z1=1.0):
    m = Mesh()
    under = {"beamed": "planks", "plaster": "plaster", "planks": "planks"}[variant]
    flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], height, under, cell=C, up=False, mesh=m)
    flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], height + 0.1, "planks", cell=C, mesh=m)
    if variant == "beamed":  # a beam across each 2 m, along x
        z = math.ceil(z0 / C) * C
        while z <= z1 + 1e-6:
            zc = min(max(z, z0 + 0.1), z1 - 0.1)
            m.merge(box(x1 - x0, 0.22, 0.2, "dark_wood", center=((x0 + x1) / 2, height - 0.11, zc)))
            z += C
    return m


def ceiling_asset(variant="beamed", seed=0, height=HEIGHT):
    """A 2 x 2 m ceiling, its underside at `height`, centred over the origin."""
    return H.one(f"ceiling_{variant}_{seed}", ceiling_mesh(variant, height), "ceiling", LAYOUT, height=height)


# --------------------------------------------------------------------------- stairs

STAIRS = ["straight", "ladder", "down"]


def stairs(variant="straight", seed=0, height=HEIGHT):
    """straight: a wooden flight one cell wide rising toward -z over two
    cells (from z = 2 to -2) to `height`, a rail on its +x side; ladder:
    against a wall at z = 0; down: a flight dropping toward -z."""
    m = Mesh()
    if variant == "ladder":
        rungs = max(int(height / 0.3), 2)
        lean = 0.25
        for x in (-0.25, 0.25):
            m.merge(items.tube([(x, 0.0, 0.12 + lean * height / 3), (x, height + 0.5, 0.1)], 0.03, "oak", 5))
        for k in range(1, rungs + 1):
            y = k * 0.3
            z = 0.1 + lean * (height - y) / 3 + 0.02
            m.merge(cylinder(0.02, 0.02, 0.5, "wood_light", 5, "x", (0.0, y, z)))
        out = H.one(f"stairs_ladder_{seed}", m, "stairs", LAYOUT, direction="up", height=height)
        asm.add_socket(out, "base", (0.0, 0.0, 0.6), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.5)
        asm.add_socket(out, "top", (0.0, height, -0.2), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0), "body", 0.5)
        return out
    n = max(int(round(height / 0.25)), 2)
    rise, run = height / n, 2 * C / n
    sign = 1.0 if variant == "straight" else -1.0
    for k in range(n):
        top = sign * (k + 1) * rise
        z = C - run * (k + 0.5)
        if variant == "straight":
            m.merge(box(1.4, 0.06, run + 0.02, "planks", center=(0.0, top - 0.03, z)))
            m.merge(box(1.4, rise - 0.06, 0.03, "oak", center=(0.0, top - rise / 2 - 0.03, z + run / 2 - 0.015)))
        else:
            m.merge(box(1.4, 0.3, run, {"top": "planks", "default": "oak"}, center=(0.0, top + 0.15 - 0.3, z)))
    if variant == "straight":
        slope = math.atan2(height, 2 * C)
        length = math.hypot(height, 2 * C)
        for x in (-0.72, 0.72):  # stringers
            s = box(0.06, 0.3, length, "dark_wood").transformed(rot_x(slope))
            m.merge(s.transformed(translate(x, height / 2 - 0.1, 0.0)))
        for k in range(0, n + 1, 3):  # balusters and a handrail on +x
            z = C - run * k
            y = k * rise
            m.merge(box(0.05, 0.9, 0.05, "oak", center=(0.72, y + 0.45, z)))
        m.merge(items.tube([(0.72, 0.95, C), (0.72, height + 0.95, -C)], 0.035, "dark_wood", 5))
    else:
        m.merge(box(1.6, 0.06, 0.06, "dark_wood", center=(0.0, 0.03, C)))
    out = H.one(f"stairs_{variant}_{seed}", m, "stairs", LAYOUT, direction="up" if sign > 0 else "down",
                height=height)
    asm.add_socket(out, "base", (0.0, 0.0, C + 0.5), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 1.0)
    asm.add_socket(out, "top", (0.0, sign * height, -C - 0.5), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0), "body", 1.0)
    return out


# --------------------------------------------------------------------------- fireplaces

FIREPLACES = ["hearth", "cooking", "grand"]


def _fire(b, x, z, w):
    for k in range(3):
        a = (k - 1) * 0.5
        b.merge(cylinder(0.05, 0.05, w * 0.5, "logs", 5, "x").transformed(
            compose(translate(x, 0.08 + 0.04 * (k == 1), z), rot_y(a))))
    for k in range(3):
        b.merge(D._flame(0.1, 0.1 - 0.02 * abs(k - 1), x + (k - 1) * 0.12, z))


def fireplace(variant="hearth", seed=0, height=HEIGHT):
    """A fireplace against a wall (its back on z = 0), the chimney breast up
    to `height`; a "light" socket at the fire."""
    rng = rng_for("fireplace", variant, seed)
    w = 2.4 if variant == "grand" else 1.7
    d = 0.7
    stone = "ashlar" if variant == "grand" else rng.pick(["fieldstone", "fieldstone", "brick"])
    ow, oh = w - 0.6, 1.0 if variant != "grand" else 1.3
    b = Mesh()
    for s in (-1, 1):  # cheeks
        b.merge(box((w - ow) / 2, oh, d, stone, center=(s * (w + ow) / 4, oh / 2, d / 2)))
    b.merge(box(w, height - oh, d, stone, center=(0.0, oh + (height - oh) / 2, d / 2), top=(0.8, 0.85),
                shift=(0.0, -0.05)))
    b.merge(box(ow, oh, 0.02, "char", center=(0.0, oh / 2, 0.02)))  # the sooty back
    b.merge(box(ow + 0.04, 0.02, d, "char", center=(0.0, 0.005, d / 2)))
    b.merge(box(w + 0.3, 0.12, 0.4, stone, center=(0.0, 0.06, d + 0.2)))  # the hearthstone
    beam = "oak" if variant != "grand" else "marble"
    b.merge(box(w + 0.1, 0.2, d + 0.08, beam, center=(0.0, oh + 0.1, d / 2 + 0.04)))
    _fire(b, 0.0, d * 0.5, ow)
    if variant == "cooking":
        b.merge(box(0.05, oh - 0.1, 0.05, "iron", center=(-ow / 2 + 0.1, oh / 2, d * 0.7)))
        b.merge(box(ow * 0.5, 0.04, 0.04, "iron", center=(-ow / 2 + 0.1 + ow * 0.25, oh - 0.15, d * 0.7)))
        b.merge(items.rod(0.008, 0.008, 0.6, oh - 0.15, "iron", 4, 0.0, d * 0.7))
        b.merge(sphere(0.2, "iron", 5, 8, (0.0, 0.48, d * 0.7), stretch=(1.0, 0.8, 1.0)))
    if variant == "grand":
        b.merge(box(w + 0.4, 0.1, d + 0.25, "marble", center=(0.0, oh + 0.25, d / 2 + 0.13)))
        for x in (-w / 2, w / 2):
            b.merge(items.rod(0.035, 0.035, oh + 0.3, oh + 0.55, "candle_wax", 6, x, d + 0.1))
            b.merge(D._flame(oh + 0.55, 0.03, x, d + 0.1))
        b.merge(box(0.8, 0.5, 0.04, "crest_red", center=(0.0, oh + 0.9, d + 0.01)))
    m = model(f"fireplace_{variant}_{seed}", "fireplace", place="wall")
    m.add("body", b)
    D._light(m, (0.0, 0.5, d * 0.5), 0.5)
    asm.add_socket(m, "front", (0.0, 0.0, d + 0.7), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.5)
    return m


# --------------------------------------------------------------------------- furniture

def _legs(b, w, d, h, mat="dark_wood", inset=0.06, t=0.07, cz=0.0):
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.merge(box(t, h, t, mat, center=(sx * (w / 2 - inset), h / 2, cz + sz * (d / 2 - inset))))


def _bottle(b, x, y, z, rng, scale_=1.0):
    mat = rng.pick(["glass", "potion_green", "potion_red", "glass", "dark_wood"])
    r, h = 0.04 * scale_, 0.2 * scale_
    b.merge(items.rod(r, r, y, y + h, mat, 6, x, z))
    b.merge(items.rod(r * 0.35, r * 0.35, y + h, y + h * 1.45, mat, 5, x, z))


def _f_bar_counter(m, rng):
    w, d, h = rng.pick([3.0, 3.6, 4.0]), 0.65, 1.1
    b = box(w, h - 0.06, d, {"front": "planks", "default": "dark_wood"}, center=(0.0, (h - 0.06) / 2, 0.0))
    b.merge(box(w + 0.1, 0.06, d + 0.12, "oak", center=(0.0, h - 0.03, 0.02)))
    b.merge(box(w, 0.1, 0.04, "dark_wood", center=(0.0, 0.05, d / 2 + 0.02)))
    for k in range(rng.randint(2, 5)):
        x = rng.uniform(-w / 2 + 0.2, w / 2 - 0.2)
        b.merge(items.rod(0.05, 0.05, h, h + 0.13, "wood_light", 6, x, rng.uniform(-0.15, 0.2)))
    m.add("body", b)


def _f_bottle_shelf(m, rng):
    w, d = 1.8, 0.3
    b = Mesh()
    for s in (-1, 1):
        b.merge(box(0.05, 2.1, d, "dark_wood", center=(s * (w / 2 - 0.025), 1.05, d / 2)))
    b.merge(box(w, 0.4, 0.04, "dark_wood", center=(0.0, 0.2, d - 0.02)))  # a kick board
    for y in (0.5, 1.0, 1.5, 2.0):
        b.merge(box(w, 0.04, d, "oak", center=(0.0, y, d / 2)))
        for k in range(rng.randint(4, 9)):
            _bottle(b, rng.uniform(-w / 2 + 0.1, w / 2 - 0.1), y + 0.02, rng.uniform(0.08, d - 0.08), rng)
    m.add("body", b)


def _f_long_table(m, rng):
    w, d = rng.pick([(2.4, 0.9), (3.0, 1.0)])
    b = box(w, 0.08, d, "planks", center=(0.0, 0.76, 0.0))
    for s in (-1, 1):  # trestles
        b.merge(box(0.08, 0.72, d - 0.2, "dark_wood", center=(s * (w / 2 - 0.3), 0.36, 0.0)))
        b.merge(box(0.12, 0.06, d - 0.1, "dark_wood", center=(s * (w / 2 - 0.3), 0.03, 0.0)))
    b.merge(box(w - 0.6, 0.08, 0.06, "dark_wood", center=(0.0, 0.3, 0.0)))
    for k in range(rng.randint(1, 4)):
        x, z = rng.uniform(-w / 2 + 0.2, w / 2 - 0.2), rng.uniform(-d / 2 + 0.15, d / 2 - 0.15)
        if rng.random() < 0.5:
            b.merge(items.rod(0.05, 0.05, 0.8, 0.92, "wood_light", 6, x, z))
        else:
            b.merge(cylinder(0.14, 0.12, 0.04, "wood_light", 8, "y", (x, 0.82, z)))
    m.add("body", b)


def _f_round_table(m, rng):
    r = rng.uniform(0.5, 0.65)
    b = cylinder(r, r, 0.07, "planks", 10, "y", (0.0, 0.76, 0.0), cap_mats=("oak", "planks"))
    b.merge(items.rod(0.07, 0.07, 0.1, 0.73, "dark_wood", 6))
    for a in (0.0, math.pi / 2):
        b.merge(box(r * 1.3, 0.08, 0.1, "dark_wood", center=(0.0, 0.04, 0.0)).transformed(rot_y(a)))
    if rng.random() < 0.7:
        b.merge(items.rod(0.03, 0.03, 0.8, 0.96, "candle_wax", 6, 0.0, 0.0))
        b.merge(D._flame(0.96, 0.025))
    for k in range(rng.randint(0, 3)):
        a = rng.uniform(0, 2 * math.pi)
        b.merge(items.rod(0.05, 0.05, 0.8, 0.92, "wood_light", 6, math.cos(a) * r * 0.6, math.sin(a) * r * 0.6))
    m.add("body", b)


def _f_stool(m, rng):
    b = cylinder(0.2, 0.2, 0.05, "planks", 8, "y", (0.0, 0.47, 0.0), cap_mats=("oak", "planks"))
    for k in range(3):
        a = k * 2 * math.pi / 3
        b.merge(items.tube([(math.cos(a) * 0.1, 0.45, math.sin(a) * 0.1),
                            (math.cos(a) * 0.2, 0.0, math.sin(a) * 0.2)], 0.025, "dark_wood", 5))
    m.add("body", b)


def _f_pew(m, rng):
    w = rng.pick([2.4, 3.0])
    b = box(w, 0.07, 0.45, "oak", center=(0.0, 0.46, 0.0))
    b.merge(box(w, 0.55, 0.05, "oak", center=(0.0, 0.78, -0.22)))
    for s in (-1, 1):
        b.merge(box(0.07, 1.0, 0.55, "dark_wood", center=(s * w / 2, 0.5, -0.02), top=(1.0, 0.7), shift=(0.0, -0.06)))
    b.merge(box(w, 0.05, 0.12, "dark_wood", center=(0.0, 0.7, -0.5)))  # the book ledge for the row behind
    m.add("body", b)


def _f_lectern(m, rng):
    b = box(0.5, 0.05, 0.5, "dark_wood", center=(0.0, 0.025, 0.0))
    b.merge(items.rod(0.06, 0.05, 0.05, 1.05, "oak", 6))
    top = box(0.6, 0.05, 0.45, "oak", center=(0.0, 0.0, 0.0))
    top.merge(box(0.5, 0.03, 0.34, {"top": "pages", "default": "book_red"}, center=(0.0, 0.04, 0.02)))
    m.add("body", b)
    m.add("top", top.transformed(compose(translate(0.0, 1.1, 0.0), rot_x(0.35))), parent="body")


def _f_anvil(m, rng):
    b = cylinder(0.25, 0.22, 0.5, "logs", 8, "y", (0.0, 0.25, 0.0), cap_mats=("logs", "dark_wood"))
    b.merge(box(0.22, 0.12, 0.2, "iron", center=(0.0, 0.56, 0.0), top=(0.7, 0.8)))
    b.merge(box(0.6, 0.14, 0.22, "steel", center=(0.04, 0.69, 0.0)))
    b.merge(box(0.22, 0.1, 0.16, "steel", center=(0.44, 0.71, 0.0), top=(0.1, 0.4)))  # the horn
    b.merge(box(0.3, 0.04, 0.05, "iron", center=(-0.1, 0.78, 0.06)))  # a hammer on it
    m.add("body", b)
    asm.add_socket(m, "work", (0.0, 0.0, 0.7), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.4)


def _f_forge(m, rng):
    w, d = 1.6, 1.1
    b = box(w, 0.8, d, {"top": "char", "default": "fieldstone"}, center=(0.0, 0.4, d / 2))
    b.merge(box(w - 0.3, 0.06, d - 0.3, "char", center=(0.0, 0.83, d / 2)))
    for k in range(5):
        b.merge(sphere(0.08, "lava", 3, 5, (rng.uniform(-0.4, 0.4), 0.86, d / 2 + rng.uniform(-0.25, 0.25))))
    b.merge(box(w + 0.1, 0.8, d - 0.1, "fieldstone", center=(0.0, 2.0, d / 2 - 0.05), top=(0.45, 0.5)))  # hood
    b.merge(box(0.6, 0.8, 0.5, "brick", center=(0.0, 2.8, 0.3)))
    b.merge(box(0.4, 0.5, 0.6, "leather", center=(w / 2 + 0.35, 0.7, d / 2), top=(1.0, 0.3)))  # bellows
    m.add("body", b)
    D._light(m, (0.0, 1.1, d / 2), 0.5)


def _doors(m, w, h, y0, d, mat):
    """Two cupboard doors on the front (z = d), joints that swing them out."""
    for s, name in ((-1, "door_l"), (1, "door_r")):
        leaf = box(w / 2 - 0.02, h, 0.03, {"front": mat, "default": "dark_wood"},
                   center=(-s * (w / 4 - 0.01), h / 2, 0.015))
        leaf.merge(box(0.03, 0.12, 0.03, "iron", center=(-s * (w / 2 - 0.08), h / 2, 0.04)))
        m.add(name, leaf, (s * (w / 2 - 0.01), y0, d), parent="body")
        H.joint(m, name, "y", 0.0, s * 1.7)


def _f_cupboard(m, rng):
    w, h, d = 1.2, 1.9, 0.5
    from .modern import carcass
    b = carcass(w, h, d, "oak", t=0.04, inside="planks")
    for y in (0.085, h - 0.085):
        b.merge(box(w, 0.13, 0.03, "dark_wood", center=(0.0, y, d - 0.015)))
    for y in (0.72, 1.24):
        b.merge(box(w - 0.08, 0.03, d - 0.08, "planks", center=(0.0, y, d / 2)))
    b.merge(box(w + 0.08, 0.06, d + 0.06, "dark_wood", center=(0.0, h + 0.03, d / 2 + 0.03)))
    for k in range(rng.randint(2, 5)):  # crocks on top
        b.merge(items.rod(0.07, 0.06, h + 0.06, h + 0.26, rng.pick(["wood_light", "stone", "bone"]), 6,
                          rng.uniform(-0.45, 0.45), rng.uniform(0.1, 0.4)))
    m.add("body", b)
    _doors(m, w - 0.1, h - 0.3, 0.15, d, "planks")


def _f_wardrobe(m, rng):
    w, h, d = 1.3, 2.2, 0.6
    from .modern import carcass
    b = carcass(w, h, d, "dark_wood", t=0.04, inside="planks")
    b.merge(box(w, 0.13, 0.03, "dark_wood", center=(0.0, h - 0.085, d - 0.015)))
    for k, mat in enumerate(("cloth_red", "leather", "cloth_red")):  # what hangs in it
        b.merge(box(0.06, 1.1, 0.4, mat, center=(-0.3 + 0.28 * k, 1.35, d / 2), top=(0.6, 0.7)))
    b.merge(box(w + 0.1, 0.1, d + 0.08, "oak", center=(0.0, h + 0.05, d / 2 + 0.04)))
    b.merge(box(w, 0.1, 0.04, "oak", center=(0.0, 0.05, d + 0.02)))
    m.add("body", b)
    _doors(m, w - 0.08, h - 0.3, 0.15, d, "door_plank")


def _f_rug(m, rng):
    w, d = rng.pick([(2.0, 1.4), (2.6, 1.8), (1.6, 1.0)])
    b = box(w, 0.015, d, {"top": "rug", "default": "cloth_red"}, center=(0.0, 0.008, 0.0))
    m.add("body", b)


def _f_chandelier(m, rng):
    """Hangs from a ceiling at HEIGHT."""
    r = rng.uniform(0.5, 0.7)
    y = HEIGHT - 1.0
    b = items.hoop(r, 0.035, "iron" if rng.random() < 0.6 else "logs", 0.0, 12, "y", (0.0, y, 0.0))
    n = 6
    for k in range(n):
        a = 2 * math.pi * k / n
        x, z = math.cos(a) * r, math.sin(a) * r
        b.merge(items.rod(0.03, 0.03, y + 0.03, y + 0.18, "candle_wax", 5, x, z))
        b.merge(D._flame(y + 0.18, 0.025, x, z))
        b.merge(items.tube([(x, y, z), (0.0, HEIGHT - 0.35, 0.0)], 0.008, "iron", 4))
    b.merge(items.rod(0.01, 0.01, HEIGHT - 0.35, HEIGHT, "iron", 4))
    m.add("body", b)
    D._light(m, (0.0, y + 0.2, 0.0), 0.6)


def _f_keg_rack(m, rng):
    w = 1.8
    b = Mesh()
    for s in (-1, 1):
        b.merge(box(w, 0.08, 0.08, "dark_wood", center=(0.0, 0.3, s * 0.25)))
        for x in (-w / 2 + 0.05, w / 2 - 0.05):
            b.merge(box(0.08, 0.34, 0.08, "dark_wood", center=(x, 0.17, s * 0.25)))
    for k in range(3):
        x = (k - 1) * 0.6
        keg = cylinder(0.25, 0.25, 0.55, "barrel", 10, "z", (x, 0.58, 0.0), cap_mats=("dark_wood", "dark_wood"))
        for z in (-0.18, 0.18):
            keg.merge(items.hoop(0.26, 0.015, "iron", 0.0, 10, "z", (x, 0.58, z)))
        keg.merge(cylinder(0.02, 0.02, 0.1, "brass", 5, "z", (x, 0.5, 0.31)))
        b.merge(keg)
    m.add("body", b)


def _f_display_counter(m, rng):
    w, d, h = 2.2, 0.7, 0.95
    b = box(w, h - 0.25, d, {"front": "planks", "default": "dark_wood"}, center=(0.0, (h - 0.25) / 2, 0.0))
    b.merge(box(w, 0.04, d, "rug", center=(0.0, h - 0.23, 0.0)))
    for k in range(rng.randint(4, 8)):  # wares under the glass
        x, z = rng.uniform(-w / 2 + 0.15, w / 2 - 0.15), rng.uniform(-0.2, 0.2)
        what = rng.pick(["coin", "gem_red", "gem_blue", "gem_green", "potion_blue", "blade"])
        if what == "blade":
            b.merge(box(0.5, 0.02, 0.06, "blade", center=(x, h - 0.2, z)))
        elif what.startswith("potion"):
            _bottle(b, x, h - 0.21, z, rng, 0.6)
        else:
            b.merge(sphere(0.04, what, 3, 5, (x, h - 0.18, z)))
    for x in (-w / 2, 0.0, w / 2):  # the case's frame (open, so the wares show)
        b.merge(box(0.04, 0.25, d, "dark_wood", center=(x, h - 0.125, 0.0)))
    for z in (-d / 2, d / 2):
        b.merge(box(w, 0.04, 0.04, "dark_wood", center=(0.0, h - 0.02, z)))
    b.merge(box(w, 0.08, 0.02, "glass", center=(0.0, h - 0.21, d / 2)))
    m.add("body", b)


def _f_dresser(m, rng):
    w, h, d = 1.2, 0.9, 0.5
    from .modern import carcass, drawer
    b = carcass(w, h, d, "dark_wood", t=0.03)
    b.merge(box(0.03, h - 0.06, d - 0.03, "dark_wood", center=(0.0, h / 2, d / 2 + 0.015)))
    b.merge(box(0.5, 0.6, 0.04, "silver", center=(0.0, h + 0.35, 0.06)))  # a mirror
    b.merge(box(0.58, 0.68, 0.03, "dark_wood", center=(0.0, h + 0.35, 0.03)))
    b.merge(items.rod(0.12, 0.1, h, h + 0.12, "stone", 8, 0.35, 0.28))  # a wash bowl
    m.add("body", b)
    for k in range(6):
        drawer(m, f"drawer_{k}", 0.54, 0.265, d - 0.06, ((k % 2 - 0.5) * 0.57, 0.04 + 0.275 * (k // 2), d), "oak",
               "brass", inside="planks")


def _f_workbench(m, rng):
    w, d = 2.0, 0.8
    b = box(w, 0.1, d, "planks", center=(0.0, 0.85, d / 2))
    _legs(b, w, d, 0.8, "dark_wood", cz=d / 2)
    b.merge(box(w - 0.1, 0.04, d - 0.1, "planks", center=(0.0, 0.25, d / 2)))
    b.merge(box(w, 0.9, 0.04, "planks", center=(0.0, 1.35, 0.02)))  # a tool board
    for k in range(4):
        x = -0.7 + k * 0.45
        b.merge(box(0.04, 0.35, 0.03, "dark_wood", center=(x, 1.4, 0.06)))
        b.merge(box(0.14, 0.08, 0.04, rng.pick(["iron", "steel"]), center=(x, 1.6, 0.07)))
    b.merge(box(0.25, 0.12, 0.15, "iron", center=(0.7, 0.96, d - 0.1)))  # a vice
    m.add("body", b)


def _f_goods_shelf(m, rng):
    w, d = 1.8, 0.45
    b = Mesh()
    for s in (-1, 1):
        b.merge(box(0.06, 2.0, d, "dark_wood", center=(s * (w / 2 - 0.03), 1.0, d / 2)))
    for y in (0.1, 0.7, 1.3, 1.9):
        b.merge(box(w, 0.05, d, "planks", center=(0.0, y, d / 2)))
        x = -w / 2 + 0.12
        while x < w / 2 - 0.2:
            what = rng.pick(["crate", "sacks", "jar", "jar", "cloth", "book"])
            if what == "crate":
                s_ = rng.uniform(0.25, 0.35)
                b.merge(box(s_, s_, s_, "crate", center=(x + s_ / 2, y + 0.025 + s_ / 2, d / 2)))
                x += s_ + 0.05
            elif what == "sacks":
                b.merge(sphere(0.16, "sacks", 4, 6, (x + 0.16, y + 0.17, d / 2), stretch=(1.0, 0.9, 0.9)))
                x += 0.36
            elif what == "cloth":
                b.merge(box(0.3, 0.2, 0.3, rng.pick(["cloth_red", "cloth_blue", "cloth_green", "cloth_purple"]),
                            center=(x + 0.15, y + 0.125, d / 2)))
                x += 0.35
            elif what == "book":
                for k in range(rng.randint(2, 5)):
                    b.merge(box(0.05, 0.24, 0.18, rng.pick(["book_red", "book_blue", "book_brown"]),
                                center=(x + 0.03, y + 0.145, d / 2)))
                    x += 0.06
                x += 0.05
            else:
                _bottle(b, x + 0.06, y + 0.025, d / 2, rng, 0.9)
                x += 0.14
    m.add("body", b)


def _f_grindstone(m, rng):
    b = Mesh()
    for s in (-1, 1):
        b.merge(box(0.08, 0.7, 0.5, "dark_wood", center=(s * 0.2, 0.35, 0.0), top=(1.0, 0.4)))
    b.merge(cylinder(0.02, 0.02, 0.6, "iron", 5, "x", (0.0, 0.62, 0.0)))
    b.merge(box(0.05, 0.25, 0.04, "iron", center=(0.32, 0.55, 0.0)))
    m.add("body", b)
    m.add("wheel", cylinder(0.3, 0.3, 0.12, "stone", 12, "x", cap_mats=("cobble", "cobble")), (0.0, 0.62, 0.0),
          parent="body")
    H.joint(m, "wheel", "x", 0.0, 2 * math.pi)


def _f_quench_tub(m, rng):
    rings = []
    for k in range(5):
        y = 0.6 * k / 4
        r = 0.45 + 0.04 * math.sin(math.pi * k / 4)
        rings.append([(math.cos(t * math.pi / 6) * r, y, math.sin(t * math.pi / 6) * r) for t in range(12)])
    b = loft(rings, "barrel", caps=(True, False))
    b.merge(cylinder(0.43, 0.43, 0.02, "water", 12, "y", (0.0, 0.5, 0.0)))
    for y in (0.1, 0.5):
        b.merge(items.hoop(0.48, 0.015, "iron", 0.0, 12, "y", (0.0, y, 0.0)))
    b.merge(box(0.6, 0.02, 0.04, "iron", center=(0.2, 0.62, 0.0)).transformed(rot_y(0.4)))  # tongs
    m.add("body", b)


def _f_cradle(m, rng):
    b = Mesh()
    for s in (-1, 1):  # rockers: arcs under the cot, and posts up to it
        arc = [(s * 0.34, 0.53 - 0.5 * math.cos(t), 0.5 * math.sin(t)) for t in (-0.75, -0.4, 0.0, 0.4, 0.75)]
        b.merge(items.tube(arc, 0.03, "oak", 5))
        for z in (-0.2, 0.2):
            b.merge(box(0.04, 0.32, 0.04, "oak", center=(s * 0.34, 0.16 + 0.05, z)))
    m.add("body", b)
    cot = box(0.8, 0.3, 0.5, "oak", center=(0.0, 0.0, 0.0))
    cot.merge(box(0.74, 0.04, 0.44, {"top": "cloth_blue", "default": "canvas"}, center=(0.0, 0.16, 0.0)))
    m.add("cot", cot, (0.0, 0.42, 0.0), parent="body")
    H.joint(m, "cot", "x", -0.2, 0.2)


FURN_BUILDERS = {k[3:]: v for k, v in globals().items() if k.startswith("_f_")}
FURNITURE = sorted(FURN_BUILDERS)
WALL_FURNITURE = {"bottle_shelf", "cupboard", "wardrobe", "dresser", "workbench", "goods_shelf", "forge"}
FURN_CLASS = {k: ("wall" if k in WALL_FURNITURE else "ceiling" if k == "chandelier" else "floor")
              for k in FURNITURE}


def furniture(variant="round_table", seed=0):
    """One piece of furniture (see FURNITURE)."""
    m = model(f"{variant}_{seed}", "furniture", place=FURN_CLASS[variant])
    FURN_BUILDERS[variant](m, rng_for("furniture", variant, seed))
    return m


def _thing(name, seed):
    """Furniture, a fireplace ("fireplace:hearth") or a dungeon prop, by name."""
    if name.startswith("fireplace:"):
        return fireplace(name.split(":")[1], seed)
    if name in FURN_BUILDERS:
        return furniture(name, seed)
    return D.prop(name, seed)


# --------------------------------------------------------------------------- rooms

ROOMS = {
    # size in cells, wall, floor, ceiling, glass
    "tavern": dict(size=(5, 4), wall="timber", floor="planks", ceiling="beamed", glass="window_leaded"),
    "cottage": dict(size=(4, 3), wall="plaster", floor="planks", ceiling="beamed", glass="window_leaded"),
    "shop": dict(size=(4, 3), wall="panelled", floor="oak", ceiling="plaster", glass="window_leaded"),
    "smithy": dict(size=(4, 3), wall="stone", floor="dirt", ceiling="beamed", glass="window_leaded"),
    "chapel": dict(size=(4, 6), wall="stone", floor="flagstone", ceiling="beamed", glass="stained_glass"),
    "bedroom": dict(size=(3, 3), wall="plaster", floor="planks", ceiling="plaster", glass="window_leaded"),
}
ROOM_TYPES = list(ROOMS)
SIDES = {"n": (0.0, 0.0), "s": (math.pi, 0.0), "w": (math.pi / 2, 0.0), "e": (-math.pi / 2, 0.0)}


WALK_CELL, WALKER = 0.25, 0.5  # the placer's walk mask: its cell, and how far to keep clear of furniture
# (a walker of radius 0.3 on a 0.25 m nav grid needs about a metre between two pieces)


class _Placer:
    """Puts things into a room without overlaps: each placed thing's
    footprint (a box on the floor) is kept, with keep-out boxes (the
    doorway, the front of a hearth). It also keeps the floor in one piece:
    a coarse walk mask (furniture grown by a walker's radius) must leave
    every open patch reachable from the door, or the spot is refused."""

    def __init__(self, out, w, d, seed, door=(0.0, 0.0)):
        self.out, self.w, self.d, self.seed = out, w, d, seed
        self.taken = []
        self.cache = {}
        self.count = {}
        self.spots = {"seats": [], "beds": [], "work": []}
        self.nx, self.nz = int(round(w / WALK_CELL)), int(round(d / WALK_CELL))
        self.blocked = {(i, j) for i in range(self.nx) for j in range(self.nz)
                        if abs(self._x(i)) > w / 2 - WALKER or abs(self._z(j)) > d / 2 - WALKER}
        self.door = (int((door[0] + w / 2) / WALK_CELL), int((door[1] + d / 2) / WALK_CELL))

    def register(self, name, model):
        """Use `model` for `name` (a piece no kit builds under that name)."""
        if (name, 0) not in self.cache:
            b = model.world_mesh().bounds()
            for k in range(3):
                self.cache[(name, k)] = model, b

    def _x(self, i):
        return -self.w / 2 + (i + 0.5) * WALK_CELL

    def _z(self, j):
        return -self.d / 2 + (j + 0.5) * WALK_CELL

    def _cells(self, r):
        """The mask cells a footprint blocks, grown by the walker's radius."""
        x0, z0, x1, z1 = r[0] - WALKER, r[1] - WALKER, r[2] + WALKER, r[3] + WALKER
        i0, i1 = max(int((x0 + self.w / 2) / WALK_CELL), 0), min(int((x1 + self.w / 2) / WALK_CELL), self.nx - 1)
        j0, j1 = max(int((z0 + self.d / 2) / WALK_CELL), 0), min(int((z1 + self.d / 2) / WALK_CELL), self.nz - 1)
        return {(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)
                if x0 < self._x(i) < x1 and z0 < self._z(j) < z1}

    def connected(self, extra):
        """Would the open floor still be one piece (bar a few stray cells) with `extra` blocked?"""
        blocked = self.blocked | extra
        if self.door in blocked:
            return False
        seen, todo = {self.door}, [self.door]
        while todo:
            i, j = todo.pop()
            for c in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if c not in seen and c not in blocked and 0 <= c[0] < self.nx and 0 <= c[1] < self.nz:
                    seen.add(c)
                    todo.append(c)
        return self.nx * self.nz - len(blocked) - len(seen) <= 4

    def model(self, name, k=0):
        key = (name, (self.seed + k) % 3)
        if key not in self.cache:
            mm = _thing(name, key[1])
            self.cache[key] = mm, mm.world_mesh().bounds()
        return self.cache[key]

    def rect(self, bounds, pos, turn, pad=0.05):
        lo, hi = bounds
        pts = [apply(rot_y(turn), (x, 0.0, z)) for x in (lo[0], hi[0]) for z in (lo[2], hi[2])]
        xs, zs = [p[0] + pos[0] for p in pts], [p[2] + pos[2] for p in pts]
        return min(xs) - pad, min(zs) - pad, max(xs) + pad, max(zs) + pad

    def fits(self, r):
        hw, hd = self.w / 2 + 0.06, self.d / 2 + 0.06
        if r[0] < -hw or r[1] < -hd or r[2] > hw or r[3] > hd:
            return False
        return not any(r[0] < t[2] and t[0] < r[2] and r[1] < t[3] and t[1] < r[3] for t in self.taken)

    def keep_out(self, x0, z0, x1, z1):
        self.taken.append((x0, z0, x1, z1))

    def put(self, name, pos, turn, bounds=None, k=0, solid=True):
        mm, b = self.model(name, k)
        r = self.rect(bounds or b, pos, turn)
        if solid:
            cells = self._cells(r)
            if not self.fits(r) or not self.connected(cells):
                return None
            self.taken.append(r)
            self.blocked |= cells
        self.count[name] = self.count.get(name, 0) + 1
        nm = f"{name.replace(':', '_')}_{self.count[name]}"
        asm.place(self.out, mm, pos, turn, nm)
        return pos

    def wall(self, name, side, at=0.0, k=0, off=0.0):
        """Against a wall (n, s, e, w), as near to `at` along it as it fits;
        `off` stands it that far out from the wall."""
        mm, b = self.model(name, k)
        turn = SIDES[side][0]
        back = -b[0][2] + off  # how far its origin stands out from the wall
        half = self.w / 2 if side in "ns" else self.d / 2
        cands = sorted((k_ * 0.25 - half for k_ in range(int(2 * half / 0.25) + 1)), key=lambda v: abs(v - at))
        for t in cands:
            if side == "n":
                pos = (t, 0.0, -self.d / 2 + back)
            elif side == "s":
                pos = (t, 0.0, self.d / 2 - back)
            elif side == "w":
                pos = (-self.w / 2 + back, 0.0, t)
            else:
                pos = (self.w / 2 - back, 0.0, t)
            if self.put(name, pos, turn, b, k):
                return pos, turn
        return None

    def free(self, name, near=(0.0, 0.0), turn=0.0, k=0):
        mm, b = self.model(name, k)
        cands = [(near[0] + i * 0.25, near[1] + j * 0.25) for i in range(-24, 25) for j in range(-24, 25)]
        cands.sort(key=lambda p: (p[0] - near[0]) ** 2 + (p[1] - near[1]) ** 2)
        for x, z in cands:
            if self.put(name, (x, 0.0, z), turn, b, k):
                return (x, 0.0, z), turn
        return None

    def group(self, table, seat, near, turn=0.0, k=0):
        """A table with seats round it (each facing the table)."""
        got = self.free(table, near, turn, k)
        if not got:
            return None
        (x, _, z), _ = got
        own = self.taken.pop()  # the seats tuck in under their own table
        lo, hi = self.model(table, k)[1]
        slo, shi = self.model(seat, k)[1]
        gap = max(-slo[0], shi[0], -slo[2], shi[2]) * (1.3 if seat == "chair" else 1.0) + 0.12  # rotated chairs
        if table == "round_table":
            r = hi[0] + gap
            ways = [(math.cos(a) * r, math.sin(a) * r) for a in (0.3, 1.9, 3.4, 5.0)]
        elif seat == "bench":
            ways = [(0.0, s * (hi[2] + (shi[2] - slo[2]) / 2 + 0.12)) for s in (-1, 1)]
        else:
            hx, hz = hi[0] + gap, hi[2] + gap
            ways = [(sx * hi[0] * 0.5, sz * hz) for sx in (-1, 1) for sz in (-1, 1)] + [(-hx, 0.0), (hx, 0.0)]
        ways = [apply(rot_y(turn), (a, 0.0, c)) for a, c in ways]
        ways = [(q[0], q[2]) for q in ways]
        for i, (dx, dz) in enumerate(ways):
            face = math.atan2(-dx, -dz)  # its front (+z) toward the table
            pos = (x + dx, 0.0, z + dz)
            if self.put(seat, pos, face, k=k + i):
                self.spots["seats"].append([round(pos[0], 3), 0.0, round(pos[2], 3), round(face, 4)])
        self.taken.append(own)
        return got


def _room_shell(out, cfg, w, d, cutaway, door_t, windows):
    """door_t: where the door is along the south wall, from its east end."""
    height = HEIGHT
    low = {"none": (), "low": ("n", "s", "e", "w"), "front": ("s", "e")}[cutaway]
    floor = Mesh()
    flat_poly([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)], 0.0, _floor_mat(cfg["floor"]),
              cell=C, mesh=floor)
    floor.merge(box(w + 2 * THICK, 0.2, d + 2 * THICK, "stone", center=(0.0, -0.106, 0.0)))
    out.add("floor", floor)
    walls = Mesh()
    leaf_at = None
    for side, (turn, _) in SIDES.items():
        length = w if side in "ns" else d
        h = CUT_H if side in low else height
        n = int(round(length / C))
        for i in range(n):
            t = -length / 2 + C * (i + 0.5)
            opening = "none"
            if side == "s" and abs(t - door_t) < 0.01:
                opening = "door"
            elif (side, i) in windows:
                opening = "window"
            piece, leaf = wall_mesh(cfg["wall"], opening, h, cfg["glass"])
            # local +z into the room: the piece's x runs along the wall
            if side == "n":
                at = (t, 0.0, -d / 2)
            elif side == "s":
                at = (-t, 0.0, d / 2)
            elif side == "w":
                at = (-w / 2, 0.0, -t)
            else:
                at = (w / 2, 0.0, t)
            mat = compose(translate(*at), rot_y(turn))
            walls.merge(piece.transformed(mat))
            if leaf is not None:
                leaf_at = apply(mat, (-DOOR_W / 2 + 0.02, 0.0, -0.05)), turn, leaf
        lo_, hi_ = -length / 2, length / 2
        segs = [(lo_, hi_)] if side != "s" else [(lo_, door_t - DOOR_W / 2), (door_t + DOOR_W / 2, hi_)]
        for a, b in segs:
            if b - a < 0.01:
                continue
            p0 = apply(rot_y(turn), (a, 0.0, -THICK))
            p1 = apply(rot_y(turn), (b, h, 0.0))
            base = {"n": (0.0, 0.0, -d / 2), "s": (0.0, 0.0, d / 2), "w": (-w / 2, 0.0, 0.0),
                    "e": (w / 2, 0.0, 0.0)}[side]
            lo = [min(p0[i], p1[i]) + base[i] for i in range(3)]
            hi = [max(p0[i], p1[i]) + base[i] for i in range(3)]
            asm.box_collider(out, "walls", lo, hi)
    for sx in (-1, 1):  # outer corner posts close the notch between the walls' backs
        for sz in (-1, 1):
            hc = CUT_H if ("e" if sx > 0 else "w") in low or ("s" if sz > 0 else "n") in low else height
            mat = "dark_wood" if cfg["wall"] == "timber" else _WALL_FACE[cfg["wall"]]
            walls.merge(box(THICK, hc, THICK, mat, center=(sx * (w / 2 + THICK / 2), hc / 2, sz * (d / 2 + THICK / 2))))
    out.add("walls", walls)
    asm.box_collider(out, "floor", (-w / 2 - THICK, -0.2, -d / 2 - THICK), (w / 2 + THICK, 0.0, d / 2 + THICK))
    if cutaway == "none":
        out.add("ceiling", ceiling_mesh(cfg["ceiling"], height, -w / 2 - THICK, w / 2 + THICK, -d / 2 - THICK,
                                        d / 2 + THICK))
    if leaf_at is not None:
        pos, turn, leaf = leaf_at
        out.add("door", leaf, pos, (0.0, turn, 0.0))
        H.joint(out, "door", "y", 0.0, -1.6)


def _fill(p, variant, w, d, rng, hearth_side):
    """The furniture of each kind of room."""
    hw, hd = w / 2, d / 2
    if variant in ("tavern", "cottage"):
        got = p.wall("fireplace:" + ("hearth" if variant == "tavern" else "cooking"), hearth_side)
        if got:  # keep the hearth's front clear
            z = got[0][2]
            p.keep_out(-hw, z - 1.2, -hw + 1.9, z + 1.2)
            p.spots["hearth"] = [round(-hw + 1.4, 3), 0.0, round(z, 3), -math.pi / 2]
    if variant == "tavern":
        bar_x = hw * 0.35
        p.wall("bottle_shelf", "n", bar_x)
        got = p.wall("bar_counter", "n", bar_x, off=1.4)  # 1.1 m clear behind it, past the shelf
        if got:
            (x, _, z), _ = got
            p.spots["keeper"] = [round(x, 3), 0.0, round(-hd + 0.85, 3), 0.0]
            p.keep_out(x - 1.6, -hd, x + 1.6, z)  # behind the bar
        p.wall("keg_rack", "n", -hw + 1.2, off=0.0)
        for k, near in enumerate([(-hw * 0.4, 0.3), (hw * 0.35, hd * 0.35), (-hw * 0.05, -0.6), (hw * 0.7, -0.2)]):
            p.group("round_table", "stool", near, k=k)
        p.group("long_table", "bench", (-hw * 0.55, hd * 0.45))
        for k in range(2):
            p.wall("barrel", "e", hd - 1.0 - 1.0 * k, k=k)
    elif variant == "cottage":
        p.wall("bed", "n", hw - 0.8)
        p.spots["beds"].append([round(hw - 0.8, 3), 0.0, round(-hd + 1.0, 3), 0.0])
        p.wall("cupboard", "e", 0.0)
        p.wall("chest", "n", hw - 2.2)
        p.group("table", "chair", (-0.2, 0.6))
        p.wall("barrel", "w", hd - 1.4)
        p.wall("cradle", "n", -hw + 1.8)
    elif variant == "shop":
        for side in ("n", "w", "e"):  # the back wall, else a side one (a stair may be on the back)
            got = p.wall("display_counter", side, 0.0, off=1.5)
            if got:
                (x, _, z), _ = got
                if side == "n":
                    p.spots["keeper"] = [round(x, 3), 0.0, round(-hd + 0.97, 3), 0.0]
                    p.wall("goods_shelf", "n", x)
                    p.keep_out(x - 1.6, -hd, x + 1.6, -hd + 1.5)
                else:
                    sx = -1.0 if side == "w" else 1.0
                    p.spots["keeper"] = [round(sx * (hw - 0.97), 3), 0.0, round(z, 3), round(-sx * math.pi / 2, 4)]
                    p.wall("goods_shelf", side, z)
                    p.keep_out(min(sx * hw, sx * (hw - 1.5)), z - 1.6, max(sx * hw, sx * (hw - 1.5)), z + 1.6)
                break
        for side in ("w", "e"):
            for t in (-hd + 1.2, -hd + 3.2):
                p.wall("goods_shelf", side, t)
        for k, (name, near) in enumerate([("crate", (hw - 1.0, hd - 1.2)), ("sacks", (-hw + 0.8, hd - 1.0)),
                                          ("barrel", (hw - 0.6, -0.2)), ("crate", (-hw + 1.6, 0.4))]):
            p.free(name, near, rng.uniform(-0.3, 0.3), k=k)
    elif variant == "smithy":
        p.wall("forge", "n", -hw * 0.3)
        got = p.free("anvil", (-hw * 0.3, -hd + 2.3), 0.0)
        if got:
            (x, _, z), _ = got
            p.spots["work"].append([round(x, 3), 0.0, round(z + 0.7, 3), math.pi])
        p.free("quench_tub", (-hw * 0.3 + 1.4, -hd + 2.0))
        p.wall("workbench", "e", -0.6)
        p.wall("weapon_rack", "w", -0.4)
        p.free("grindstone", (hw - 1.2, hd - 1.4), math.pi / 2)
        p.wall("barrel", "w", hd - 1.2)
        p.free("crate", (-hw + 0.8, hd - 1.0), 0.3)
    elif variant == "chapel":
        got = p.free("altar", (0.0, -hd + 1.4), 0.0)
        p.free("candles", (-1.4, -hd + 1.0), 0.0)
        p.free("candles", (1.4, -hd + 1.0), 0.0, k=1)
        p.free("lectern", (1.6, -hd + 2.6), -0.6)
        if got:
            p.spots["keeper"] = [0.0, 0.0, round(got[0][2] - 0.9, 3), 0.0]
        p.keep_out(-0.7, -hd + 2.0, 0.7, hd)  # the aisle
        half = p.model("pew")[1][1][0]
        z = -hd + 3.6
        while z < hd - 1.6:  # rows either side of the aisle, facing the altar
            for sx in (-1, 1):
                x = sx * (0.8 + half)
                if p.put("pew", (x, 0.0, z), math.pi):
                    for k in (-1, 0, 1):
                        p.spots["seats"].append([round(x + k * 0.7, 3), 0.0, round(z, 3), math.pi])
            z += 1.4
        for side in ("w", "e"):
            p.wall("banner", side, -hd + 1.2)
    elif variant == "bedroom":
        for k, x in enumerate((-hw + 0.8, hw - 0.8) if w >= 6 else (-hw + 0.8,)):
            if p.wall("bed", "n", x, k=k):
                p.spots["beds"].append([round(x, 3), 0.0, round(-hd + 1.0, 3), 0.0])
        p.wall("wardrobe", "e", 0.4)
        p.wall("dresser", "w", 0.6)
        p.free("chest", (-hw + 0.8, -hd + 2.6), math.pi)
        p.free("candles", (hw - 0.6, -hd + 2.4), 0.0)


def room(variant="tavern", seed=0, width=0, depth=0, cutaway="front", furnished=True):
    """A furnished room centred on the origin, its door in the south (+z)
    wall. The ceiling is there when cutaway is "none"."""
    cfg = ROOMS[variant]
    cw, cd = cfg["size"]
    cw, cd = width or cw, depth or cd
    w, d = cw * C, cd * C
    rng = rng_for("room", variant, seed)
    door_i = cw // 2
    door_x = -w / 2 + C * (door_i + 0.5)
    hearth_side = "w"
    windows = set()
    for side, n in (("w", cd), ("e", cd)):
        for i in range(n):
            if (i % 2 == 1 or n <= 2 and i == n - 1) and not (side == hearth_side and variant in ("tavern", "cottage")):
                windows.add((side, i))
    out = asm.scene(f"room_{variant}_{seed}", LAYOUT, variant=variant, seed=seed, cutaway=cutaway, size=[w, d])
    out.meta["kind"] = "room"
    _room_shell(out, cfg, w, d, cutaway, -door_x, windows)
    door_world = (door_x, 0.0, d / 2)
    p = _Placer(out, w, d, seed, (door_world[0], d / 2 - 1.0))
    p.keep_out(door_world[0] - 1.0, d / 2 - 1.6, door_world[0] + 1.0, d / 2)  # the way in
    if furnished:
        _fill(p, variant, w, d, rng, hearth_side)
        if cutaway == "none" and variant in ("tavern", "chapel"):
            p.put("chandelier", (0.0, 0.0, 0.0 if variant == "tavern" else -1.0), 0.0, solid=False)
        if variant in ("cottage", "bedroom", "tavern"):
            p.put("rug", (0.0, 0.0, 0.3), 0.0, solid=False)
    spots = p.spots
    spots["door"] = [round(door_world[0], 3), 0.0, round(d / 2 - 0.8, 3), math.pi]
    out.meta["spots"] = spots
    asm.add_socket(out, "door", (door_world[0], 0.0, d / 2 + THICK), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "floor", 1.2)
    asm.add_socket(out, "centre", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "floor", 1.0)
    return out


# --------------------------------------------------------------------------- dungeon entrances

ENTRANCES = {
    # passage wall, passage floor, ground, roughness, passage width, step (rise, run), steps
    "cave": dict(wall="cave_wall", floor="cave_floor", ground="grass", rough=0.35, width=2.0, step=(0.25, 0.5), n=12),
    "crypt": dict(wall="crypt_wall", floor="flagstone", ground="grass", rough=0.0, width=2.0, step=(0.25, 0.5), n=12),
    "barrow": dict(wall="dungeon_wall_mossy", floor="flagstone_dark", ground="grass", rough=0.1, width=2.0,
                   step=(0.25, 0.5), n=12),
    "mine": dict(wall="mine_wall", floor="cave_floor", ground="dirt", rough=0.25, width=2.0, step=(0.25, 0.5), n=12),
    "cellar": dict(wall="dungeon_brick", floor="flagstone", ground="planks", rough=0.0, width=1.2, step=(0.3, 0.3),
                   n=10),
    "ruins": dict(wall="dungeon_wall_cracked", floor="floor_cracked", ground="grass", rough=0.0, width=2.0,
                  step=(0.25, 0.5), n=12),
    "culvert": dict(wall="sewer_brick", floor="wet_stone", ground="mud", rough=0.0, width=2.0, step=(0.25, 0.5), n=12),
    "tower": dict(wall="dungeon_wall", floor="flagstone", ground="grass", rough=0.0, width=2.0, step=(0.25, 0.5),
                  n=12),
}
ENTRANCE_TYPES = list(ENTRANCES)
HEADROOM = 2.1


def _passage(cfg):
    """The flight down: (mesh, z of the top step's edge, z where the ground
    roof starts, z of the end, depth, colliders [(lo, hi)])."""
    m = Mesh()
    rise, run = cfg["step"]
    n = cfg["n"]
    hw = cfg["width"] / 2
    depth = rise * n
    z0 = run * n / 2  # the flight is centred about z = 0
    zb = z0 - run * n  # its foot
    zend = zb - C  # a landing one cell long
    roof = -0.3
    # where the roof can start: the first step with headroom under it
    k = next(k for k in range(n) if -(k + 1) * rise + HEADROOM <= roof)
    zc = z0 - run * k
    cols = []
    for k in range(n):
        top = -(k + 1) * rise
        z = z0 - run * (k + 0.5)
        m.merge(box(2 * hw, top + depth + 0.2, run, {"top": cfg["floor"], "default": cfg["wall"]},
                    center=(0.0, (top - depth - 0.2) / 2, z)))
        cols.append(((-hw, -depth - 0.2, z - run / 2), (hw, top, z + run / 2)))
    flat_poly([(-hw, zend), (hw, zend), (hw, zb), (-hw, zb)], -depth, cfg["floor"], cell=C, mesh=m)
    cols.append(((-hw, -depth - 0.2, zend), (hw, -depth, zb)))
    for s in (-1, 1):  # the sides: up to the ground by the opening, to the roof under it
        x = s * hw
        D.wall_run(m, (x, zc), (x, z0), (-s, 0.0), -depth, 0.0, cfg["wall"], cfg["wall"], cfg["rough"])
        D.wall_run(m, (x, zend), (x, zc), (-s, 0.0), -depth, roof, cfg["wall"], cfg["wall"], cfg["rough"])
        cols.append(((min(x, x + s * D.THICK), -depth, zend), (max(x, x + s * D.THICK), 0.0, z0)))
    wall((hw, z0), (-hw, z0), -rise, 0.0, cfg["wall"], cell=C, outside=(0.0, z0 - 1.0), mesh=m)  # the top riser
    m.poly([(-hw, roof, zend), (hw, roof, zend), (hw, roof, zc), (-hw, roof, zc)], cfg["wall"],
           outward=(0.0, roof + 1.0, (zend + zc) / 2))
    wall((-hw, zc), (hw, zc), roof, 0.0, cfg["wall"], cell=C, outside=(0.0, zc + 1.0), mesh=m)  # the lintel
    return m, z0, zc, zend, depth, cols


def _ground(cfg, hole, extent=(-6.0, 6.0, -11.0, 5.0)):
    """The ground round the opening: four rectangles round `hole` (x0, x1, z0, z1)."""
    x0, x1, z0, z1 = extent
    hx0, hx1, hz0, hz1 = hole
    g = Mesh()
    mat = cfg["ground"]
    for r in ((x0, hx0, z0, z1), (hx1, x1, z0, z1), (hx0, hx1, z0, hz0), (hx0, hx1, hz1, z1)):
        if r[1] - r[0] > 1e-6 and r[3] - r[2] > 1e-6:
            flat_poly([(r[0], r[2]), (r[1], r[2]), (r[1], r[3]), (r[0], r[3])], 0.0, mat, cell=C, mesh=g)
    for a, b, o in (((x0, z1), (x1, z1), (0.0, z1 + 1)), ((x1, z0), (x0, z0), (0.0, z0 - 1)),
                    ((x0, z0), (x0, z1), (x0 - 1, 0.0)), ((x1, z1), (x1, z0), (x1 + 1, 0.0))):
        wall(a, b, -0.3, 0.0, "dirt" if mat != "planks" else "dark_wood", cell=C, outside=o, mesh=g)  # a skirt
    return g


def _rock(b, x, z, r, h, rng, mat="rock"):
    """A boulder h high, its foot on the ground (so none pokes into a tunnel under it)."""
    b.merge(sphere(r, mat, 4, 7, (x, h / 2, z), stretch=(rng.uniform(0.8, 1.3), h / 2 / r, rng.uniform(0.8, 1.2))))


def _dress(m, variant, cfg, z0, zc, zend, rng, seed):
    """What stands round the opening above ground."""
    hw = cfg["width"] / 2 + D.THICK
    b = Mesh()
    if variant == "cave":  # a rocky hill the passage runs into, boulders by the mouth
        for k in range(14):
            x = rng.uniform(-5.0, 5.0)
            z = rng.uniform(-10.0, zc - 0.6)
            _rock(b, x, z, rng.uniform(1.4, 2.6), rng.uniform(1.8, 3.6), rng)
        for s in (-1, 1):
            _rock(b, s * (hw + 0.9), (z0 + zc) / 2, 0.9, 1.4, rng)
            _rock(b, s * (hw + 1.0), zc - 0.2, 1.3, 2.6, rng)
        b.merge(box(2 * hw + 1.2, 1.2, 1.6, "rock", center=(0.0, 2.4, zc - 0.5), top=(0.8, 0.8)))  # over the mouth
        for k in range(5):
            b.merge(sphere(0.25, "moss", 3, 5, (rng.uniform(-3, 3), rng.uniform(0.0, 0.2), rng.uniform(-3, zc)),
                           stretch=(2.0, 0.3, 1.6)))
    elif variant == "crypt":  # a small mausoleum over the stair, a gate in front
        x = hw + 0.2
        top = 2.8
        for s in (-1, 1):
            b.merge(box(0.6, top, z0 - zc + 1.2, "crypt_wall", center=(s * (x + 0.1), top / 2, (z0 + zc) / 2 - 0.4)))
            b.merge(items.rod(0.16, 0.14, 0.0, top, "marble", 8, s * (x - 0.05), z0 + 0.3))
        b.merge(box(2 * x + 0.8, top, 0.6, "crypt_wall", center=(0.0, top / 2, zc - 1.0)))
        b.merge(box(2 * x + 1.0, 0.3, z0 - zc + 2.0, "marble", center=(0.0, top + 0.15, (z0 + zc) / 2 - 0.4)))
        for s in (-1, 1):  # the roof
            r = box(x + 0.7, 0.15, z0 - zc + 2.2, "slate", center=(0.0, 0.0, 0.0))
            m_ = compose(translate(s * (x + 0.5) / 2, top + 0.55, (z0 + zc) / 2 - 0.4), rot_z(-s * 0.5))
            b.merge(r.transformed(m_))
        for zz, o in ((z0 + 0.6, 1.0), (zc - 1.3, -1.0)):  # the gables
            g = Mesh()
            g.poly([(-x - 0.5, top + 0.3, zz), (x + 0.5, top + 0.3, zz), (0.0, top + 1.0, zz)], "marble",
                   outward=(0.0, top + 0.5, zz - o))
            b.merge(g)
        b.merge(box(0.6, 0.5, 0.05, "crest_blue", center=(0.0, top + 0.55, z0 + 0.62)))
        for s in (-1, 1):
            b.merge(box(0.9, 0.04, 0.6, "cobweb", center=(s * (x - 0.4), top - 0.1, zc - 0.5)))
        gate = Mesh()
        gw = 2 * x - 0.2
        for sgn in (1, -1):
            pts = [(0.0, 0.0, 0.0), (gw, 0.0, 0.0), (gw, 2.4, 0.0), (0.0, 2.4, 0.0)]
            uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
            gate.poly(pts if sgn > 0 else pts[::-1], "iron_bars", outward=(gw / 2, 1.2, sgn),
                      uvs=uvs if sgn > 0 else uvs[::-1])
        for y in (0.05, 2.35):
            gate.merge(box(gw, 0.06, 0.05, "iron", center=(gw / 2, y, 0.0)))
        m.add("gate", gate, (-gw / 2, 0.0, z0 + 0.3))
        H.joint(m, "gate", "y", 0.0, -1.5)
    elif variant == "barrow":  # a grassed mound, the passage between standing stones
        cz, rx, rz, h = zc - 4.2, 5.0, 4.2, 2.6
        rings = []
        for k in range(6):
            t = k / 5
            s = math.cos(t * math.pi / 2)
            rings.append(ring((0.0, h * math.sin(t * math.pi / 2), cz), rx * max(s, 0.08), rz * max(s, 0.08), 14,
                              "y"))
        b.merge(loft(rings, "grass", caps=(False, True)))
        for s in (-1, 1):
            b.merge(box(0.6, 2.4, 0.7, "fieldstone", center=(s * (hw + 0.05), 1.2, zc - 0.2), top=(0.85, 0.9)))
        b.merge(box(2 * hw + 1.2, 0.5, 0.9, "fieldstone", center=(0.0, 2.65, zc - 0.2)))
        for k in range(9):  # a ring of standing stones round the sides and back of the mound
            a = math.pi * (-0.25 + 1.5 * k / 8)
            x, z = math.cos(a) * 5.6, cz - math.sin(a) * 4.8
            if z < -10.7 or abs(x) > 5.7 or z > zc - 0.6:
                continue
            hh = rng.uniform(1.0, 2.0)
            b.merge(box(0.5, hh, 0.35, "stone", center=(x, hh / 2, z), top=(0.7, 0.8)))
    elif variant == "mine":  # a rock face, a timber portal, props down the tunnel
        b.merge(box(12.0, 3.4, zc + 11.0, "rock", center=(0.0, 1.7, (zc - 11.0) / 2), top=(1.0, 0.7),
                    shift=(0.0, -1.0)))
        for s in (-1, 1):
            b.merge(box(0.22, 2.5, 0.22, "oak", center=(s * (hw - 0.1), 1.25, zc + 0.12)))
        b.merge(box(2 * hw + 0.4, 0.26, 0.3, "oak", center=(0.0, 2.6, zc + 0.12)))
        b.merge(box(0.6, 0.4, 0.04, "planks", center=(0.0, 3.0, zc + 0.3)))
        b.merge(items.rod(0.01, 0.01, 2.1, 2.47, "iron", 4, 0.6, zc + 0.3))
        b.merge(box(0.14, 0.2, 0.14, "glow", center=(0.6, 2.0, zc + 0.3)))
        asm.add_socket(m, "light", (0.6, 2.0, zc + 0.3), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "dressing", 0.3)
        rise, run = cfg["step"]
        for k in range(3):  # supports in the tunnel
            z = zc - 0.4 - 1.6 * k
            y0 = -rise * min(cfg["n"], math.ceil((z0 - z) / run))
            for s in (-1, 1):
                b.merge(box(0.16, -0.3 - y0, 0.16, "oak", center=(s * (cfg["width"] / 2 - 0.1), (y0 - 0.3) / 2, z)))
            b.merge(box(cfg["width"], 0.18, 0.2, "oak", center=(0.0, -0.39, z)))
    elif variant == "cellar":  # a hatch in a plank floor
        for s in (-1, 1):
            b.merge(box(0.1, 0.04, z0 - zc + 0.2, "dark_wood", center=(s * (hw - D.THICK - 0.05), 0.02, (z0 + zc) / 2)))
        b.merge(box(2 * hw - 2 * D.THICK + 0.2, 0.04, 0.1, "dark_wood", center=(0.0, 0.02, z0 + 0.05)))
        hatch = box(cfg["width"], 0.06, z0 - zc, "trapdoor", center=(0.0, 0.03, (z0 - zc) / 2))
        hatch.merge(box(0.06, 0.04, 0.2, "iron", center=(0.0, 0.08, z0 - zc - 0.2)))
        m.add("hatch", hatch, (0.0, 0.0, zc))
        H.joint(m, "hatch", "x", 0.0, -1.9)
        for k, (x, z) in enumerate(((-1.6, -1.6), (1.8, 1.2), (-1.8, 2.0))):
            b.merge(D.prop("barrel" if k else "crate", seed + k).world_mesh().transformed(translate(x, 0.0, z)))
    elif variant == "ruins":  # broken walls, a fallen column, rubble
        for s in (-1, 1):
            for k in range(4):
                z = z0 - 0.6 - 1.4 * k
                h = rng.uniform(0.6, 2.6)
                b.merge(box(0.6, h, 1.4, "ashlar", center=(s * (hw + 0.6), h / 2, z), top=(0.9, 0.8),
                            shift=(0.0, rng.uniform(-0.2, 0.2))))
        b.merge(box(2 * hw + 1.8, 1.4, 0.6, "ashlar", center=(0.0, 0.7, zc - 1.6), top=(0.8, 1.0),
                    shift=(0.5, 0.0)))
        b.merge(items.rod(0.3, 0.28, 0.0, 1.6, "marble", 8, hw + 2.2, z0 + 0.8))
        b.merge(cylinder(0.28, 0.28, 2.2, "marble", 8, "x", (-hw - 2.4, 0.28, z0 - 0.5)))
        for k in range(10):
            x, z = rng.uniform(-5, 5), rng.uniform(-9, 4)
            if abs(x) < hw + 0.3 and zc - 0.5 < z < z0 + 0.5:
                continue
            s_ = rng.uniform(0.25, 0.6)
            stone = box(s_, s_ * 0.7, s_, rng.pick(["ashlar", "rubble", "stone"]), center=(0.0, s_ * 0.35, 0.0))
            b.merge(stone.transformed(compose(translate(x, 0.0, z), rot_y(rng.uniform(0, 3)))))
    elif variant == "culvert":  # a bank of earth, a brick arch, a grate that lifts
        b.merge(box(12.0, 2.8, zc + 11.0, "grass", center=(0.0, 1.4, (zc - 11.0) / 2), top=(1.0, 0.75),
                    shift=(0.0, -1.2)))
        for s in (-1, 1):
            b.merge(box(0.6, 2.4, 0.5, "sewer_brick", center=(s * (hw + 0.1), 1.2, zc + 0.25)))
            b.merge(box(0.6, 0.6, 0.5, "sewer_brick", center=(s * (hw - 0.4), 2.1, zc + 0.25), top=(0.3, 1.0),
                        shift=(s * 0.2, 0.0)))
        b.merge(box(2 * hw + 1.4, 0.5, 0.6, "sewer_brick", center=(0.0, 2.65, zc + 0.25)))
        grate = Mesh()
        gw = 2 * hw - 0.2
        for sgn in (1, -1):
            pts = [(-gw / 2, 0.0, 0.0), (gw / 2, 0.0, 0.0), (gw / 2, 2.4, 0.0), (-gw / 2, 2.4, 0.0)]
            uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
            grate.poly(pts if sgn > 0 else pts[::-1], "portcullis", outward=(0.0, 1.2, sgn),
                       uvs=uvs if sgn > 0 else uvs[::-1])
        m.add("grate", grate, (0.0, 0.0, zc + 0.55))
        H.joint(m, "grate", "y", 0.0, 2.2, kind="slide")
        b.merge(box(cfg["width"], 0.04, C, "sludge", center=(0.0, -cfg["step"][0] * cfg["n"] + 0.02, zend + C / 2)))
    elif variant == "tower":  # a broken round tower over the stair
        cz = (z0 + zc) / 2 - 0.4
        r = 3.6
        n = 18
        for k in range(n):
            a = 2 * math.pi * (k + 0.5) / n
            if abs(math.atan2(math.cos(a), math.sin(a))) < 0.4:  # the doorway, three stones wide, toward +z
                continue
            h = max(0.4, 2.0 + 3.0 * math.sin(a * 2 + rng.uniform(0, 1)) + rng.uniform(-0.8, 0.8))
            seg = box(2 * math.pi * r / n + 0.05, h, 0.7, "fieldstone", center=(0.0, h / 2, 0.0))
            b.merge(seg.transformed(compose(translate(math.cos(a) * r, 0.0, cz + math.sin(a) * r),
                                            rot_y(math.pi / 2 - a))))
        for k in range(6):
            a = rng.uniform(0, 2 * math.pi)
            rr = r + rng.uniform(0.8, 2.0)
            s_ = rng.uniform(0.3, 0.6)
            b.merge(box(s_, s_ * 0.6, s_ * 1.2, "fieldstone",
                        center=(math.cos(a) * rr, s_ * 0.3, cz + math.sin(a) * rr)))
        b.merge(box(1.4, 0.3, 0.9, "fieldstone", center=(0.0, 0.15, z0 + 1.2)))  # a doorstep
    m.add("dressing", b)


def entrance(variant="cave", seed=0):
    """The way down into a dungeon. The flight goes down toward -z from the
    "mouth" socket (on the ground, facing +z) to the "inside" socket at its
    foot (facing -z, where a dungeon's start goes); meta["path"] is the line
    to walk, meta["depth"] how far down."""
    cfg = ENTRANCES[variant]
    rng = rng_for("entrance", variant, seed)
    m = model(f"entrance_{variant}_{seed}", "entrance", variant=variant)
    passage, z0, zc, zend, depth, cols = _passage(cfg)
    hw = cfg["width"] / 2 + D.THICK
    extent = {"cellar": (-4.0, 4.0, -4.0, 4.0), "tower": (-6.0, 6.0, -11.0, 7.0)}.get(variant, (-6.0, 6.0, -11.0, 5.0))
    m.add("ground", _ground(cfg, (-hw, hw, zc, z0), extent))
    m.add("passage", passage)
    _dress(m, variant, cfg, z0, zc, zend, rng, seed)
    x0, x1, ez0, ez1 = extent
    for r in ((x0, -hw, ez0, ez1), (hw, x1, ez0, ez1), (-hw, hw, ez0, zc), (-hw, hw, z0, ez1)):
        asm.box_collider(m, "ground", (r[0], -0.3, r[2]), (r[1], 0.0, r[3]))
    for lo, hi in cols:
        asm.box_collider(m, "passage", lo, hi)
    mouth = (0.0, 0.0, z0 + {"crypt": 1.0, "tower": 2.0}.get(variant, 1.2))
    asm.add_socket(m, "mouth", mouth, (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "ground", 1.0)
    asm.add_socket(m, "inside", (0.0, -depth, zend), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "passage", 1.0)
    foot = z0 - cfg["step"][1] * cfg["n"]
    path = [list(mouth), [0.0, 0.0, round(z0, 3)], [0.0, round(-depth, 3), round(foot, 3)],
            [0.0, round(-depth, 3), round(zend, 3)]]
    m.meta.update(depth=depth, path=path, pairs_with="dungeon/dungeon")
    return m


# --------------------------------------------------------------------------- clips

def _clips(build):
    def clips(variant, seed, **params):
        return D._joint_frames(build(variant, seed, **params))
    return clips


# --------------------------------------------------------------------------- registry

_T = ("interior", "fantasy")
_H = Param(HEIGHT, 1.0, 6.0, "wall height in metres")
register("interior", "floor", floor_asset, FLOORS, _T + ("tile", "floor"), LAYOUT)
register("interior", "wall", wall_asset, WALLS, _T + ("wall", "modular"), LAYOUT, clips=_clips(wall_asset),
         params={"height": _H, "opening": Param("none", choices=OPENINGS, doc="a window, door or arch in it")})
register("interior", "ceiling", ceiling_asset, CEILINGS, _T + ("ceiling", "modular"), LAYOUT, params={"height": _H})
register("interior", "stairs", stairs, STAIRS, _T + ("stairs", "modular"), LAYOUT,
         params={"height": Param(HEIGHT, 1.0, 6.0, "the storey height")})
register("interior", "fireplace", fireplace, FIREPLACES, _T + ("prop", "light"), LAYOUT, params={"height": _H})
register("interior", "furniture", furniture, FURNITURE, _T + ("prop", "furniture"), LAYOUT,
         clips=_clips(furniture))
register("interior", "room", room, ROOM_TYPES, _T + ("room", "prefab"), LAYOUT, clips=_clips(room),
         params={"width": Param(0, 0, 12, "cells across (0: the room's own)"),
                 "depth": Param(0, 0, 12, "cells deep (0: the room's own)"),
                 "cutaway": Param("front", choices=D.CUTAWAYS, doc="lower walls to see in (none: with a ceiling)"),
                 "furnished": Param(True, doc="put the furniture in")})
register("interior", "entrance", entrance, ENTRANCE_TYPES, _T + ("dungeon", "prefab"), LAYOUT, clips=_clips(entrance))
