"""Dungeons: modular 2 m pieces and whole generated dungeons, in the
"dungeon" atlas.

Pieces (each 2 m cell wide, floors at y = 0):

  floor    tiles: flagstones, checker, cave, wet stone, a grate, a rune
           circle, a pressure plate, a trapdoor, water, sludge, lava, a chasm
  wall     a 2 m length of wall (face toward +z, 0.4 m thick behind it):
           stone, mossy, cracked, brick, crypt, ossuary, carving, alcove,
           cave, mine and sewer; `height` sets it (a low cutaway wall too)
  corner   pillars for corners and halls
  door     a doorway the width of a cell: wood, iron, bars, portcullis (it
           slides up), arch and secret (a wall that turns); "open" clip
  stairs   up (a flight against a wall) and down (a stairwell)
  prop     furniture, storage, tombs, light, clutter, traps (spikes come up)
           and cave and mine things
  room     one furnished room of a theme (armory, tomb, cells, lair...)
  dungeon  a whole dungeon from procibattle.dungeon (dungeon, crypt,
           prison, sewer, cave, mine) as a prefab: floors, walls and wall
           tops as merged meshes, doors and props placed; the layout (rooms,
           doors, features, the grid) is in meta["map"]

`cutaway` lowers walls for top-down and isometric views: "low" lowers them
all, "front" only the south and east walls of each room, the ones in front
of a camera in the south-east (the iso view, azimuth 45), so you see in.
"""

import copy
import math
from collections import deque

from .. import assembly as asm
from .. import dungeon as gen
from ..mesh import Mesh, Model, box, cylinder, loft, prism, rot_x, rot_y, rot_z, scale, sphere, translate, wall
from ..registry import Param, register
from . import houses as H
from . import items

LAYOUT = "dungeon"
C = gen.CELL
THICK = 0.4
CUT_H = 1.2
DOOR_W, DOOR_H = 1.2, 2.4

STYLES = {
    "dungeon": dict(walls=["dungeon_wall"] * 5 + ["dungeon_wall_mossy", "dungeon_wall_cracked"],
                    floors=["flagstone"] * 4 + ["floor_cracked", "floor_mossy"], cap="slate", trim="ashlar",
                    height=4.0, rough=0.0, accents=["alcove", "pillars", "plain"]),
    "crypt": dict(walls=["crypt_wall"] * 4 + ["ossuary", "wall_carving"], floors=["flagstone"] * 3 + ["floor_cracked"],
                  cap="crypt_wall", trim="marble", height=3.5, rough=0.0, accents=["alcove", "alcove", "pillars"]),
    "prison": dict(walls=["dungeon_brick"] * 5 + ["dungeon_wall_cracked"], floors=["flagstone_dark"] * 3 + ["floor_cracked"],
                   cap="slate", trim="stone", height=3.5, rough=0.0, accents=["plain", "pillars"]),
    "sewer": dict(walls=["sewer_brick"], floors=["wet_stone"] * 3 + ["flagstone_dark"], cap="dungeon_brick",
                  trim="stone", height=3.5, rough=0.0, accents=["plain", "pillars"]),
    "cave": dict(walls=["cave_wall"], floors=["cave_floor"], cap="rock", trim="rock", height=4.5, rough=0.45,
                 accents=["plain"]),
    "mine": dict(walls=["mine_wall"] * 3 + ["cave_wall"], floors=["cave_floor"] * 3 + ["gravel"], cap="rock",
                 trim="oak", height=3.2, rough=0.3, accents=["timber", "plain"]),
}
THEME_FLOORS = {"chapel": "floor_checker", "throne": "floor_checker", "lair": "cave_floor", "cistern": "wet_stone",
                "shrine": "flagstone_dark", "interrogation": "flagstone_dark", "warden": "flagstone"}
# levels of what is under foot: (surface height, surface material, side material)
LEVELS = {gen.WATER: (-0.15, "water", "wet_stone"), gen.CHANNEL: (-0.5, "sludge", "sewer_brick"),
          gen.LAVA: (-0.3, "lava", "lava_crust"), gen.CHASM: (-4.0, "pit", "pit")}


def rng_for(*key):
    return H.rng_for("dungeon", *key)


def model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _hash(x, y, z):
    """A stable value in [0, 1) for a point (on a 5 cm lattice)."""
    h = (round(x * 20) * 73856093) ^ (round(y * 20) * 19349663) ^ (round(z * 20) * 83492791)
    return ((h * 2654435761) & 0xFFFFFFFF) / 2 ** 32


# --------------------------------------------------------------------------- walls

def wall_run(m, a, b, normal, y0, y1, face, cap, rough=0.0, back=False):
    """A wall from a to b ((x, z) on the floor line) facing `normal` ((x, z)),
    THICK deep behind its face: the face tiled one tile per 2 m, a top of
    `cap`. rough pushes the face's inner vertices out by up to that much (the
    same at the same place, so neighbouring runs meet)."""
    nx, nz = normal
    bx, bz = -nx * THICK, -nz * THICK
    ab, bb = (a[0] + bx, a[1] + bz), (b[0] + bx, b[1] + bz)
    inside = ((a[0] + b[0]) / 2 + bx, (a[1] + b[1]) / 2 + bz)
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    ux, uz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    if rough <= 0:
        wall(a, b, y0, y1, face, cell=C, outside=((a[0] + b[0]) / 2 + nx, (a[1] + b[1]) / 2 + nz), mesh=m)
    else:
        # a grid in 0.5 m steps (so no cell straddles two texture tiles), its inner points pushed out
        def steps(lo, hi):
            return [lo + 0.5 * k for k in range(math.ceil((hi - lo) / 0.5 - 1e-6))] + [hi]
        ss, ys = steps(0.0, length), steps(y0, y1)
        cols, rows = len(ss) - 1, len(ys) - 1

        def point(i, j):
            s, y = ss[i], ys[j]
            x, z = a[0] + ux * s, a[1] + uz * s
            push = 0.0 if i in (0, cols) or j in (0, rows) else rough * _hash(x, y, z)
            return (x + nx * push, y, z + nz * push), s, y

        for i in range(cols):
            for j in range(rows):
                quad = [point(i, j), point(i + 1, j), point(i + 1, j + 1), point(i, j + 1)]
                tu = math.floor((quad[0][1] + quad[1][1]) / 2 / C)
                tv = math.floor((quad[0][2] + quad[3][2]) / 2 / C)
                uvs = [(q[1] / C - tu, 1.0 - (q[2] / C - tv)) for q in quad]
                m.poly([q[0] for q in quad], face, outward=(inside[0], (y0 + y1) / 2, inside[1]), uvs=uvs)
    top = [(a[0], y1, a[1]), (b[0], y1, b[1]), (bb[0], y1, bb[1]), (ab[0], y1, ab[1])]
    m.poly(top, cap, outward=(inside[0], y1 - 1.0, inside[1]))
    wall(a, ab, y0, y1, face, cell=C, outside=(a[0] - ux, a[1] - uz), mesh=m)  # the ends
    wall(b, bb, y0, y1, face, cell=C, outside=(b[0] + ux, b[1] + uz), mesh=m)
    if back:
        wall(ab, bb, y0, y1, face, cell=C, outside=(inside[0] + bx, inside[1] + bz), mesh=m)
    return m


def wall_piece(m, rng, st, kind, a, b, normal, height, rough=None):
    """One 2 m wall with its accent: alcove (a niche), pillars (half columns at
    its ends), timber (mine props), or plain."""
    face = rng.pick(st["walls"])
    rough = st["rough"] if rough is None else rough
    nx, nz = normal
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    ux, uz = (b[0] - a[0]) / C, (b[1] - a[1]) / C
    turn = math.atan2(nx, nz)
    if kind == "alcove" and height >= 2.4 and not rough:
        # the face in three parts round a niche 0.9 wide, 1.6 high, 0.3 deep
        w, y0, y1 = 0.45, 0.5, 2.1
        l_, r_ = (mid[0] - ux * w, mid[1] - uz * w), (mid[0] + ux * w, mid[1] + uz * w)
        wall_run(m, a, l_, normal, 0.0, height, face, st["cap"])
        wall_run(m, r_, b, normal, 0.0, height, face, st["cap"])
        wall_run(m, l_, r_, normal, 0.0, y0, face, st["cap"])
        wall_run(m, l_, r_, normal, y1, height, face, st["cap"])
        niche = box(0.9, y1 - y0, 0.3, face, center=(0.0, (y0 + y1) / 2, -0.15))
        inner = Mesh()  # only the niche's inside faces: back, floor, roof, sides (seen from the front)
        for t in niche.tris:
            nrm = _tri_normal(t)
            if nrm[2] < 0.5:
                inner.tris.append((t[0], t[2], t[1], t[3], t[5], t[4], t[6]))
        m.merge(inner.transformed(translate(mid[0], 0.0, mid[1]), rot_y(turn)))
        return m
    wall_run(m, a, b, normal, 0.0, height, face, st["cap"], rough)
    if kind == "pillars" and height >= 2.0:
        for p in (a, b):
            col = cylinder(0.22, 0.22, height - 0.5, st["trim"], 8, "y", (0.0, height / 2, 0.0))
            col.merge(box(0.55, 0.25, 0.3, st["trim"], center=(0.0, 0.125, 0.0)))
            col.merge(box(0.55, 0.25, 0.3, st["trim"], center=(0.0, height - 0.125, 0.0)))
            m.merge(col.transformed(translate(p[0], 0.0, p[1]), rot_y(turn)))
    elif kind == "timber":
        for p in (a, b):
            m.merge(box(0.22, height, 0.22, st["trim"], center=(0.0, height / 2, 0.11)).transformed(
                translate(p[0], 0.0, p[1]), rot_y(turn)))
    return m


def _tri_normal(t):
    a, b, c = t[0], t[1], t[2]
    u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    s = math.sqrt(sum(k * k for k in n)) or 1.0
    return (n[0] / s, n[1] / s, n[2] / s)


WALLS = ["stone", "mossy", "cracked", "brick", "crypt", "ossuary", "carving", "alcove", "cave", "mine", "sewer"]
_WALL_STYLE = {"stone": ("dungeon", "dungeon_wall", "plain"), "mossy": ("dungeon", "dungeon_wall_mossy", "plain"),
               "cracked": ("dungeon", "dungeon_wall_cracked", "plain"), "brick": ("prison", "dungeon_brick", "plain"),
               "crypt": ("crypt", "crypt_wall", "pillars"), "ossuary": ("crypt", "ossuary", "plain"),
               "carving": ("crypt", "wall_carving", "plain"), "alcove": ("dungeon", "dungeon_wall", "alcove"),
               "cave": ("cave", "cave_wall", "plain"), "mine": ("mine", "mine_wall", "timber"),
               "sewer": ("sewer", "sewer_brick", "plain")}


def wall_asset(variant="stone", seed=0, height=0.0):
    """A 2 m length of wall: its face on z = 0 toward +z, x from -1 to 1."""
    style, face, kind = _WALL_STYLE[variant]
    st = dict(STYLES[style], walls=[face])
    height = height or st["height"]
    m = Mesh()
    wall_piece(m, rng_for("wall", variant, seed), st, kind, (-1.0, 0.0), (1.0, 0.0), (0.0, 1.0), height)
    out = H.one(f"wall_{variant}_{seed}", m, "wall", LAYOUT, height=height)
    asm.add_socket(out, "end_a", (-1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.3)
    asm.add_socket(out, "end_b", (1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.3)
    asm.add_socket(out, "top", (0.0, height, -THICK / 2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.5)
    for k, y in (("low", 1.2), ("high", min(2.4, height - 0.3))):
        asm.add_socket(out, f"face_{k}", (0.0, y, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.5)
    return out


# --------------------------------------------------------------------------- floors

FLOORS = ["flagstone", "flagstone_dark", "cracked", "mossy", "checker", "cave", "wet", "grate", "rune",
          "pressure_plate", "trapdoor", "water", "sludge", "lava", "chasm"]
_FLOOR_MAT = {"flagstone": "flagstone", "flagstone_dark": "flagstone_dark", "cracked": "floor_cracked",
              "mossy": "floor_mossy", "checker": "floor_checker", "cave": "cave_floor", "wet": "wet_stone",
              "grate": "grate_floor", "rune": "rune_floor", "pressure_plate": "pressure_plate",
              "trapdoor": "trapdoor", "water": gen.WATER, "sludge": gen.CHANNEL, "lava": gen.LAVA, "chasm": gen.CHASM}


def floor_cell(m, x, z, mat, level=None, sides=()):
    """One cell's floor centred at (x, z): a tile at y = 0, or for water,
    sludge, lava and chasms a lower surface with its sides down from the
    neighbours (`sides`: [(dir, top)] of the edges to close, top their height)."""
    h = C / 2
    if level is None:
        pts = [(x - h, 0.0, z - h), (x + h, 0.0, z - h), (x + h, 0.0, z + h), (x - h, 0.0, z + h)]
        return m.poly(pts, mat, outward=(x, -1.0, z))
    y, surface, side = LEVELS[level]
    pts = [(x - h, y, z - h), (x + h, y, z - h), (x + h, y, z + h), (x - h, y, z + h)]
    m.poly(pts, surface, outward=(x, y - 1.0, z))
    for d, top in sides:
        dx, dz = gen.DIRS[d]
        ex, ez = x + dx * h, z + dz * h
        a, b = (ex - dz * h, ez - dx * h), (ex + dz * h, ez + dx * h)
        wall(a, b, y, top, side, cell=C, outside=(x, z), mesh=m)
    return m


def floor_asset(variant="flagstone", seed=0):
    """One 2 x 2 m floor tile, centred on the origin."""
    m = Mesh()
    mat = _FLOOR_MAT[variant]
    if mat in LEVELS:
        floor_cell(m, 0.0, 0.0, mat, mat, [(d, 0.0) for d in gen.DIRS])
    else:
        floor_cell(m, 0.0, 0.0, mat)
        m.merge(box(C, 0.2, C, "stone", center=(0.0, -0.106, 0.0)))
    out = H.one(f"floor_{variant}_{seed}", m, "floor", LAYOUT)
    asm.add_socket(out, "top", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "body", 1.0)
    return out


# --------------------------------------------------------------------------- doors

DOORS = ["wood", "iron", "bars", "portcullis", "arch", "secret"]


def door(variant="wood", seed=0, height=0.0, style="dungeon"):
    """A doorway one cell wide on the edge between two cells: the frame fills
    the wall (THICK deep, behind z = 0), the door opens into +z."""
    st = STYLES[style]
    height = height or st["height"]
    rng = rng_for("door", variant, seed)
    m = model(f"door_{variant}_{seed}", "door", door=variant, height=height)
    frame = Mesh()
    hw = DOOR_W / 2
    if variant == "secret":  # a whole wall that turns about its middle
        leaf = Mesh()
        wall_run(leaf, (-1.0, THICK / 2), (1.0, THICK / 2), (0.0, 1.0), 0.0, height - 0.01, rng.pick(st["walls"]),
                 st["cap"], back=True)
        m.add("frame", frame)
        m.add("leaf", leaf, (0.0, 0.0, -THICK / 2))
        H.joint(m, "leaf", "y", 0.0, math.pi / 2)
        return m
    trim = st["trim"]
    for s in (-1, 1):
        x0, x1 = (-1.0, -hw) if s < 0 else (hw, 1.0)
        wall_run(frame, (x0, 0.0), (x1, 0.0), (0.0, 1.0), 0.0, height, rng.pick(st["walls"]), st["cap"])
        frame.merge(box(0.16, DOOR_H, THICK + 0.1, trim, center=(s * (hw + 0.08), DOOR_H / 2, -THICK / 2)))
    wall_run(frame, (-hw, 0.0), (hw, 0.0), (0.0, 1.0), DOOR_H, height, rng.pick(st["walls"]), st["cap"])
    frame.merge(box(DOOR_W + 0.32, 0.22, THICK + 0.1, trim, center=(0.0, DOOR_H + 0.11, -THICK / 2)))
    frame.merge(box(DOOR_W, 0.04, THICK, "stone", center=(0.0, 0.02, -THICK / 2)))  # the sill
    m.add("frame", frame)
    if variant == "arch":
        for s in (-1, 1):  # corbels that round the top corners
            frame.merge(box(0.3, 0.3, THICK, trim, center=(s * (hw - 0.15), DOOR_H - 0.15, -THICK / 2),
                            top=(0.2, 1.0), shift=(s * 0.12, 0.0)))
        return m
    leaf = Mesh()
    if variant == "portcullis":
        grid = Mesh()
        for sgn in (1, -1):
            pts = [(-hw, 0.0, -THICK / 2), (hw, 0.0, -THICK / 2), (hw, DOOR_H, -THICK / 2), (-hw, DOOR_H, -THICK / 2)]
            uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
            grid.poly(pts if sgn > 0 else pts[::-1], "portcullis", outward=(0.0, DOOR_H / 2, -THICK / 2 - sgn),
                      uvs=uvs if sgn > 0 else uvs[::-1])
        m.add("leaf", grid)
        H.joint(m, "leaf", "y", 0.0, DOOR_H - 0.2, kind="slide")
        return m
    if variant == "bars":
        for sgn in (1, -1):
            pts = [(0.0, 0.0, 0.0), (DOOR_W, 0.0, 0.0), (DOOR_W, DOOR_H, 0.0), (0.0, DOOR_H, 0.0)]
            uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
            leaf.poly(pts if sgn > 0 else pts[::-1], "iron_bars", outward=(DOOR_W / 2, DOOR_H / 2, -sgn),
                      uvs=uvs if sgn > 0 else uvs[::-1])
        for y in (0.04, DOOR_H - 0.04):
            leaf.merge(box(DOOR_W, 0.06, 0.05, "iron", center=(DOOR_W / 2, y, 0.0)))
        for x in (0.03, DOOR_W - 0.03):
            leaf.merge(box(0.06, DOOR_H, 0.05, "iron", center=(x, DOOR_H / 2, 0.0)))
    else:
        mat = "door_dungeon" if variant == "wood" else "door_iron"
        leaf.merge(box(DOOR_W, DOOR_H, 0.08, {"front": mat, "back": mat, "default": "dark_wood" if variant == "wood"
                                              else "iron"}, center=(DOOR_W / 2, DOOR_H / 2, 0.0)))
    m.add("leaf", leaf, (-hw, 0.0, -0.05))
    H.joint(m, "leaf", "y", 0.0, -1.6)
    return m


# --------------------------------------------------------------------------- stairs and corners

STAIRS = ["up", "down"]


def stairs(variant="up", seed=0, style="dungeon"):
    """A flight in one cell, centred on the origin: up rises toward -z (put a
    wall behind it), down drops into a stairwell toward -z."""
    st = STYLES[style]
    mat, side = rng_for("stairs", seed).pick(st["floors"]), st["trim"]
    m = Mesh()
    n, run = 8, C / 8
    h = C / 2
    if variant == "up":
        for k in range(n):
            y = (k + 1) * 0.25
            m.merge(box(1.4, y, run, {"top": mat, "default": side}, center=(0.0, y / 2, h - run * (k + 0.5))))
        for s in (-1, 1):  # cheeks
            m.merge(box(0.3, 2.2, C, side, center=(s * 0.85, 1.1, 0.0), top=(1.0, 0.1), shift=(0.0, -0.9)))
    else:
        for k in range(n):
            y = -(k + 1) * 0.3
            m.merge(box(1.6, 0.3, run, {"top": mat, "default": side}, center=(0.0, y + 0.15, h - run * (k + 0.5))))
        for d in ("w", "e", "n"):  # the well's sides (the flight comes in from +z)
            dx, dz = gen.DIRS[d]
            a, b = (dx * h - dz * h, dz * h - dx * h), (dx * h + dz * h, dz * h + dx * h)
            wall(a, b, -2.6, 0.0, "pit", cell=C, outside=(0.0, 0.0), mesh=m)
        m.poly([(-h, -2.6, -h), (h, -2.6, -h), (h, -2.6, h), (-h, -2.6, h)], "pit", outward=(0.0, -3.0, 0.0))
        for s in (-1, 1):  # a low rail each side
            m.merge(box(0.18, 0.6, C, side, center=(s * (h - 0.09), 0.3, 0.0)))
    out = H.one(f"stairs_{variant}_{seed}", m, "stairs", LAYOUT, direction=variant)
    asm.add_socket(out, "base", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 1.0)
    return out


CORNERS = ["square", "round", "cave", "timber"]


def corner(variant="square", seed=0, height=4.0):
    """A pillar for corners and halls, standing on the origin."""
    rng = rng_for("corner", variant, seed)
    m = Mesh()
    if variant == "square":
        m.merge(box(0.6, height, 0.6, "ashlar", center=(0.0, height / 2, 0.0)))
        for y in (0.15, height - 0.15):
            m.merge(box(0.8, 0.3, 0.8, "stone", center=(0.0, y, 0.0)))
    elif variant == "round":
        m.merge(cylinder(0.3, 0.27, height - 0.6, "marble", 10, "y", (0.0, height / 2, 0.0)))
        for y in (0.15, height - 0.15):
            m.merge(cylinder(0.42, 0.42, 0.3, "marble", 10, "y", (0.0, y, 0.0)))
    elif variant == "cave":
        rings = []
        for k in range(6):
            y = height * k / 5
            r = 0.55 - 0.25 * math.sin(math.pi * k / 5) + 0.08 * rng.random()
            rings.append([(math.cos(t * math.pi / 3.5) * r, y, math.sin(t * math.pi / 3.5) * r) for t in range(7)])
        m.merge(loft(rings, "cave_wall"))
    else:
        m.merge(box(0.25, height, 0.25, "oak", center=(0.0, height / 2, 0.0)))
        m.merge(box(0.25, 0.25, 1.2, "oak", center=(0.0, height - 0.125, 0.0)))
    out = H.one(f"corner_{variant}_{seed}", m, "pillar", LAYOUT, height=height)
    asm.add_socket(out, "top", (0.0, height, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.3)
    return out


# --------------------------------------------------------------------------- props
# Each prop stands on y = 0 around the origin, its front toward +z. Wall props
# (sconce, banner, chains) have their back on z = 0, the wall face. Corner
# props sit in the corner of -x and -z. Props that give light have a "light"
# socket at the flame.

def _light(m, pos, size=0.3):
    asm.add_socket(m, "light", pos, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "body", size)


def _flame(y, r=0.09, x=0.0, z=0.0):
    return sphere(r, "fire", 4, 6, (x, y + r, z), stretch=(1.0, 1.8, 1.0))


def _p_sconce(m, rng):
    b = Mesh()
    b.merge(box(0.12, 0.25, 0.04, "iron", center=(0.0, 1.9, 0.02)))
    b.merge(box(0.04, 0.04, 0.22, "iron", center=(0.0, 1.85, 0.13)))
    b.merge(items.rod(0.035, 0.05, 1.75, 2.15, "dark_wood", 6, 0.0, 0.24))
    b.merge(items.hoop(0.06, 0.015, "iron", 1.9, 8, "y", (0.0, 0.0, 0.24)))
    b.merge(_flame(2.15, 0.08, 0.0, 0.24))
    m.add("body", b)
    _light(m, (0.0, 2.3, 0.24))


def _p_banner(m, rng):
    b = Mesh()
    mat = rng.pick(["banner_red", "banner_blue", "banner_green", "tapestry"])
    w, h = (1.0, 2.0) if mat == "tapestry" else (0.8, 1.8)
    b.merge(items.bar_z(0.03, 0.0, 0.12, "iron", 3.0, 4, -w / 2 - 0.05))
    b.merge(items.bar_z(0.03, 0.0, 0.12, "iron", 3.0, 4, w / 2 + 0.05))
    b.merge(cylinder(0.03, 0.03, w + 0.2, "brass", 6, "x", (0.0, 3.0, 0.1)))
    pts = [(-w / 2, 3.0 - h, 0.08), (w / 2, 3.0 - h, 0.08), (w / 2, 3.0, 0.08), (-w / 2, 3.0, 0.08)]
    b.poly(pts, mat, outward=(0.0, 2.0, -1.0), uvs=[(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])
    b.poly(pts[::-1], "cloth_red" if mat != "banner_red" else "canvas", outward=(0.0, 2.0, 1.0))
    m.add("body", b)


def _chain(b, x, y0, y1, z):
    n = max(2, int((y0 - y1) / 0.09))
    for k in range(n):
        y = y0 - k * (y0 - y1) / n
        b.merge(items.hoop(0.035, 0.01, "iron", 0.0, 6, "z" if k % 2 else "x", (x, y, z), 1.6))


def _p_chains(m, rng):
    b = Mesh()
    for x in (-0.45, 0.45):
        b.merge(box(0.1, 0.1, 0.06, "iron", center=(x, 2.1, 0.03)))
        _chain(b, x, 2.05, 1.3, 0.08)
        b.merge(items.hoop(0.07, 0.02, "rust", 0.0, 8, "z", (x, 1.22, 0.08)))
    m.add("body", b)


def _p_barrel(m, rng):
    rings = []
    for k in range(7):
        y = 1.0 * k / 6
        r = 0.36 + 0.06 * math.sin(math.pi * k / 6)
        rings.append([(math.cos(t * math.pi / 5) * r, y, math.sin(t * math.pi / 5) * r) for t in range(10)])
    b = loft(rings, "barrel", cap_mats=("dark_wood", "dark_wood"))
    for y in (0.15, 0.85):
        b.merge(items.hoop(0.4, 0.02, "iron", 0.0, 10, "y", (0.0, y, 0.0)))
    m.add("body", b)


def _p_crate(m, rng):
    s = rng.uniform(0.7, 0.95)
    b = box(s, s, s, "crate", center=(0.0, s / 2, 0.0))
    if rng.random() < 0.5:
        t = s * 0.7
        b.merge(box(t, t, t, "crate", center=(0.05, s + t / 2, 0.0)).transformed(rot_y(rng.uniform(-0.5, 0.5))))
    m.add("body", b)


def _p_sacks(m, rng):
    b = Mesh()
    for k in range(rng.randint(2, 4)):
        x, z = (k % 2 - 0.5) * 0.45, (k // 2 - 0.5) * 0.4
        b.merge(sphere(0.3, "sacks", 4, 7, (x, 0.28 + 0.4 * (k // 3), z), stretch=(1.0, 0.9, 0.75)))
    m.add("body", b)


def _p_chest(m, rng):
    w, d, h = 0.9, 0.55, 0.45
    mat = rng.pick(["dark_wood", "oak"])
    b = box(w, h, d, mat, center=(0.0, h / 2, 0.0))
    for x in (-w / 2 + 0.06, w / 2 - 0.06):
        b.merge(box(0.06, h + 0.01, d + 0.02, "iron", center=(x, h / 2, 0.0)))
    b.merge(box(0.12, 0.14, 0.04, "gold", center=(0.0, h - 0.05, d / 2 + 0.02)))
    lid = Mesh()
    lid.merge(cylinder(d / 2, d / 2, w, mat, 8, "x", (0.0, 0.0, d / 2)).transformed(scale(1.0, 0.6, 1.0)))
    lid.merge(box(0.06, 0.06, 0.06, "iron", center=(0.0, 0.0, d - 0.03)))
    m.add("body", b)
    m.add("lid", lid, (0.0, h, -d / 2), parent="body")
    H.joint(m, "lid", "x", 0.0, -1.7)


def _p_table(m, rng):
    w, d = rng.pick([(1.6, 0.9), (1.2, 1.2), (1.8, 0.8)])
    b = box(w, 0.08, d, "planks", center=(0.0, 0.78, 0.0))
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.merge(box(0.08, 0.74, 0.08, "dark_wood", center=(sx * (w / 2 - 0.1), 0.37, sz * (d / 2 - 0.1))))
    for k in range(rng.randint(0, 3)):  # mugs, a candle, a book
        x, z = rng.uniform(-w / 2 + 0.2, w / 2 - 0.2), rng.uniform(-d / 2 + 0.15, d / 2 - 0.15)
        what = rng.pick(["mug", "candle", "book"])
        if what == "mug":
            b.merge(items.rod(0.05, 0.05, 0.82, 0.94, "wood_light", 6, x, z))
        elif what == "candle":
            b.merge(items.rod(0.03, 0.03, 0.82, 0.98, "candle_wax", 6, x, z))
            b.merge(_flame(0.98, 0.025, x, z))
        else:
            b.merge(box(0.25, 0.05, 0.18, {"top": "book_red", "default": "pages"}, center=(x, 0.845, z)))
    m.add("body", b)


def _p_chair(m, rng):
    b = box(0.45, 0.06, 0.45, "planks", center=(0.0, 0.45, 0.0))
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.merge(box(0.05, 0.45, 0.05, "dark_wood", center=(sx * 0.19, 0.225, sz * 0.19)))
        b.merge(box(0.05, 0.55, 0.05, "dark_wood", center=(sx * 0.19, 0.75, -0.19)))
    b.merge(box(0.43, 0.15, 0.04, "dark_wood", center=(0.0, 0.92, -0.19)))
    m.add("body", b.transformed(rot_y(rng.uniform(-0.6, 0.6))))


def _p_bench(m, rng):
    b = box(1.6, 0.08, 0.4, "planks", center=(0.0, 0.45, 0.0))
    for x in (-0.65, 0.65):
        b.merge(box(0.08, 0.41, 0.34, "dark_wood", center=(x, 0.205, 0.0)))
    m.add("body", b)


def _p_bed(m, rng):
    b = box(0.9, 0.3, 1.9, "dark_wood", center=(0.0, 0.25, 0.0))
    b.merge(box(0.85, 0.12, 1.85, {"top": "hay", "default": "canvas"}, center=(0.0, 0.46, 0.0)))
    b.merge(box(0.9, 0.5, 0.08, "dark_wood", center=(0.0, 0.5, -0.95)))
    b.merge(box(0.6, 0.1, 0.3, "canvas", center=(0.0, 0.57, -0.7)))
    b.merge(box(0.86, 0.04, 1.0, rng.pick(["cloth_red", "cloth_blue", "cloth_green", "leather"]),
                center=(0.0, 0.54, 0.35)))
    m.add("body", b)


def _p_bedroll(m, rng):
    b = box(0.7, 0.08, 1.7, rng.pick(["cloth_red", "cloth_green", "leather"]), center=(0.0, 0.04, 0.0))
    b.merge(cylinder(0.12, 0.12, 0.7, "canvas", 8, "x", (0.0, 0.12, -0.75)))
    m.add("body", b.transformed(rot_y(rng.uniform(-0.4, 0.4))))


def _p_bookshelf(m, rng):
    w, h, d = 1.6, 2.2, 0.4
    b = Mesh()
    for x in (-w / 2 + 0.04, w / 2 - 0.04):
        b.merge(box(0.08, h, d, "dark_wood", center=(x, h / 2, 0.0)))
    b.merge(box(w, h, 0.04, "dark_wood", center=(0.0, h / 2, -d / 2 + 0.02)))
    for k in range(5):
        y = 0.05 + k * (h - 0.1) / 4
        b.merge(box(w - 0.1, 0.05, d, "dark_wood", center=(0.0, y, 0.0)))
        if k < 4:  # a row of books
            x = -w / 2 + 0.12
            while x < w / 2 - 0.2:
                bw, bh = rng.uniform(0.05, 0.1), rng.uniform(0.25, 0.4)
                if rng.random() < 0.85:
                    b.merge(box(bw, bh, 0.26, {"front": rng.pick(["book_red", "book_blue", "book_brown"]),
                                               "default": "pages"}, center=(x + bw / 2, y + 0.025 + bh / 2, 0.02)))
                x += bw + 0.01
    m.add("body", b)


def _p_weapon_rack(m, rng):
    b = Mesh()
    for x in (-0.7, 0.7):
        b.merge(box(0.08, 1.6, 0.25, "dark_wood", center=(x, 0.8, 0.0)))
    for y in (0.3, 1.4):
        b.merge(box(1.48, 0.08, 0.08, "dark_wood", center=(0.0, y, -0.05)))
    for k in range(rng.randint(3, 5)):
        x = -0.55 + k * 0.27
        if rng.random() < 0.5:  # a spear
            b.merge(items.rod(0.02, 0.02, 0.05, 2.0, "dark_wood", 5, x, 0.04))
            b.merge(items.rod(0.04, 0.0, 2.0, 2.25, "blade", 4, x, 0.04))
        else:  # a sword, point down
            b.merge(box(0.06, 0.9, 0.015, "blade", center=(x, 0.5, 0.04)))
            b.merge(box(0.22, 0.04, 0.04, "iron", center=(x, 0.97, 0.04)))
            b.merge(items.rod(0.02, 0.02, 0.99, 1.2, "leather", 5, x, 0.04))
    m.add("body", b)


def _p_altar(m, rng):
    b = box(1.8, 1.0, 0.9, {"top": "marble", "front": "carved", "default": "stone"}, center=(0.0, 0.5, 0.0))
    b.merge(box(2.0, 0.15, 1.1, "stone", center=(0.0, 0.075, 0.0)))
    b.merge(box(1.6, 0.02, 0.7, "cloth_red", center=(0.0, 1.01, 0.0)))
    for x in (-0.6, 0.6):
        b.merge(items.rod(0.04, 0.04, 1.0, 1.25, "candle_wax", 6, x, -0.2))
        b.merge(_flame(1.25, 0.03, x, -0.2))
    b.merge(sphere(0.14, "crystal", 4, 6, (0.0, 1.16, 0.0), stretch=(1.0, 1.1, 1.0)))
    m.add("body", b)
    _light(m, (0.0, 1.4, -0.2))


def _p_throne(m, rng):
    mat = rng.pick(["gold", "carved", "dark_wood"])
    b = box(2.2, 0.3, 2.0, "marble", center=(0.0, 0.15, 0.0))
    b.merge(box(1.6, 0.15, 1.6, "marble", center=(0.0, 0.375, 0.0)))
    b.merge(box(0.9, 0.5, 0.8, mat, center=(0.0, 0.7, 0.0)))
    b.merge(box(0.8, 0.08, 0.7, "cloth_red", center=(0.0, 0.99, 0.05)))
    b.merge(box(0.9, 1.9, 0.15, mat, center=(0.0, 1.9, -0.35), top=(0.6, 1.0)))
    for x in (-0.5, 0.5):
        b.merge(box(0.12, 0.35, 0.8, mat, center=(x, 1.13, 0.0)))
        b.merge(sphere(0.08, "gold", 4, 6, (x * 0.7, 2.9, -0.35)))
    m.add("body", b)


def _p_pillar(m, rng):
    m.add("body", corner(rng.pick(["square", "round"]), rng.randrange(99), 3.0).parts["body"].mesh)


def _p_statue(m, rng):
    b = box(0.8, 0.6, 0.8, {"front": "carved", "default": "ashlar"}, center=(0.0, 0.3, 0.0))
    mat = rng.pick(["marble", "stone", "bronze"])
    b.merge(box(0.4, 0.8, 0.28, mat, center=(0.0, 1.0, 0.0), top=(1.3, 1.0)))
    b.merge(box(0.55, 0.6, 0.3, mat, center=(0.0, 1.7, 0.0), top=(1.2, 1.0)))
    b.merge(sphere(0.17, mat, 4, 7, (0.0, 2.2, 0.02)))
    b.merge(box(0.1, 0.55, 0.1, mat, center=(-0.38, 1.65, 0.05)))
    b.merge(box(0.1, 0.55, 0.1, mat, center=(0.38, 1.65, 0.05)))
    if rng.random() < 0.6:  # a sword held point down
        b.merge(box(0.06, 1.0, 0.02, mat, center=(0.0, 1.2, 0.25)))
        b.merge(box(0.3, 0.05, 0.05, mat, center=(0.0, 1.72, 0.25)))
    m.add("body", b)


def _p_urn(m, rng):
    b = Mesh()
    for k in range(rng.randint(1, 3)):
        x, z, s = (k - 1) * 0.35, (k % 2) * 0.2, rng.uniform(0.7, 1.0)
        prof = [(0.12, 0.0), (0.22, 0.12), (0.25, 0.3), (0.16, 0.5), (0.1, 0.56), (0.14, 0.62)]
        rings = [[(x + math.cos(t * math.pi / 4) * r * s, y * s, z + math.sin(t * math.pi / 4) * r * s)
                  for t in range(8)] for r, y in prof]
        b.merge(loft(rings, rng.pick(["bronze", "carved", "marble"])))
    m.add("body", b)


def _p_coffin(m, rng):
    outline = [(-0.25, -1.0), (0.25, -1.0), (0.38, -0.45), (0.28, 0.95), (-0.28, 0.95), (-0.38, -0.45)]
    mat = rng.pick(["dark_wood", "oak"])
    b = prism(outline, 0.0, 0.45, mat, bottom=True)
    lid = prism([(x * 1.04, z * 1.02) for x, z in outline], 0.0, 0.08, mat, bottom=True)
    lid.merge(box(0.06, 0.02, 0.5, "iron", center=(0.0, 0.09, -0.1)))
    lid.merge(box(0.3, 0.02, 0.06, "iron", center=(0.0, 0.09, -0.25)))
    m.add("body", b)
    m.add("lid", lid, (0.0, 0.45, 0.0), parent="body")
    H.joint(m, "lid", "x", 0.0, 0.6, kind="slide")


def _p_sarcophagus(m, rng):
    mat = rng.pick(["marble", "carved", "stone"])
    b = box(1.0, 0.8, 2.2, {"front": "carved", "back": "carved", "default": mat}, center=(0.0, 0.4, 0.0))
    b.merge(box(1.15, 0.12, 2.35, "stone", center=(0.0, 0.06, 0.0)))
    lid = box(1.1, 0.14, 2.3, mat, center=(0.0, 0.07, 0.0))
    lid.merge(sphere(0.16, mat, 4, 6, (0.0, 0.2, -0.75)))  # the effigy
    lid.merge(box(0.4, 0.14, 1.2, mat, center=(0.0, 0.2, 0.05), top=(0.7, 0.95)))
    m.add("body", b)
    m.add("lid", lid, (0.0, 0.8, 0.0), parent="body")
    H.joint(m, "lid", "x", 0.0, 0.7, kind="slide")


def _p_skeleton(m, rng):
    b = Mesh()
    b.merge(sphere(0.11, "bone", 4, 6, (0.0, 0.62, 0.1)))  # slumped against the wall
    b.merge(items.rod(0.025, 0.025, 0.25, 0.55, "bone", 4, 0.0, -0.02).transformed(rot_x(-0.2)))
    for k in range(4):
        b.merge(items.hoop(0.1 - k * 0.008, 0.012, "bone", 0.0, 8, "y", (0.0, 0.5 - k * 0.06, 0.02), 0.7))
    for sx in (-1, 1):
        b.merge(items.bar_z(0.025, 0.0, 0.6, "bone", 0.06, 4, sx * 0.12))
        b.merge(items.rod(0.02, 0.02, 0.1, 0.45, "bone", 4, sx * 0.2, 0.05).transformed(rot_z(sx * 0.25)))
    m.add("body", b)


def _p_cell_bars(m, rng):
    b = Mesh()
    for sgn in (1, -1):
        pts = [(-C / 2, 0.0, 0.0), (C / 2, 0.0, 0.0), (C / 2, 2.6, 0.0), (-C / 2, 2.6, 0.0)]
        uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
        b.poly(pts if sgn > 0 else pts[::-1], "iron_bars", outward=(0.0, 1.3, -sgn), uvs=uvs if sgn > 0 else uvs[::-1])
    b.merge(box(C, 0.08, 0.08, "iron", center=(0.0, 2.6, 0.0)))
    b.merge(box(C, 0.08, 0.08, "iron", center=(0.0, 0.04, 0.0)))
    m.add("body", b)


def _p_cage(m, rng):
    b = Mesh()
    r, h = 0.5, 1.7
    b.merge(cylinder(r, r, 0.06, "iron", 8, "y", (0.0, 0.03, 0.0)))
    b.merge(cylinder(r, r * 0.6, 0.15, "iron", 8, "y", (0.0, h, 0.0)))
    b.merge(items.rod(0.02, 0.02, h, 3.2, "iron", 4))
    for k in range(8):
        a = k * math.pi / 4
        if k != 2:
            b.merge(items.rod(0.02, 0.02, 0.0, h, "iron", 4, math.sin(a) * r, math.cos(a) * r))
    door = Mesh()
    for k in range(3):
        door.merge(items.rod(0.02, 0.02, 0.05, h - 0.05, "iron", 4, 0.0, k * 0.17))
    if rng.random() < 0.5:
        b.merge(sphere(0.1, "bone", 4, 6, (0.0, 0.14, 0.05)))
    m.add("body", b)
    m.add("door", door, (r, 0.0, 0.0), rot=(0.0, math.pi / 2, 0.0), parent="body")
    H.joint(m, "door", "y", 0.0, 1.4)


def _p_brazier(m, rng):
    b = items.rod(0.05, 0.05, 0.0, 0.8, "iron", 6)
    for k in range(3):
        a = k * 2 * math.pi / 3
        b.merge(box(0.04, 0.04, 0.5, "iron", center=(math.sin(a) * 0.2, 0.08, math.cos(a) * 0.2)).transformed(
            rot_y(a)))
    b.merge(cylinder(0.35, 0.2, 0.25, "iron", 8, "y", (0.0, 0.9, 0.0), cap_mats=("char", "iron")))
    b.merge(sphere(0.25, "fire", 4, 6, (0.0, 1.05, 0.0), stretch=(1.0, 1.6, 1.0)))
    m.add("body", b)
    _light(m, (0.0, 1.4, 0.0), 0.5)


def _p_campfire(m, rng):
    b = Mesh()
    for k in range(8):
        a = k * math.pi / 4
        b.merge(sphere(0.12, "rock", 3, 5, (math.sin(a) * 0.5, 0.06, math.cos(a) * 0.5)))
    for k in range(4):
        b.merge(items.bar_z(0.05, -0.35, 0.35, "logs", 0.1, 6).transformed(rot_y(k * math.pi / 4)))
    b.merge(sphere(0.22, "fire", 4, 6, (0.0, 0.25, 0.0), stretch=(1.0, 1.7, 1.0)))
    b.merge(cylinder(0.4, 0.4, 0.01, "ash", 8, "y", (0.0, 0.005, 0.0)))
    m.add("body", b)
    _light(m, (0.0, 0.7, 0.0), 0.5)


def _p_lantern(m, rng):
    b = items.rod(0.03, 0.03, 0.0, 1.8, "iron", 5)
    b.merge(box(0.35, 0.04, 0.04, "iron", center=(0.15, 1.78, 0.0)))
    b.merge(box(0.16, 0.22, 0.16, "glow", center=(0.3, 1.5, 0.0)))
    b.merge(cylinder(0.12, 0.02, 0.1, "iron", 4, "y", (0.3, 1.66, 0.0)))
    m.add("body", b)
    _light(m, (0.3, 1.5, 0.0))


def _p_candles(m, rng):
    b = Mesh()
    for k in range(rng.randint(3, 7)):
        x, z, h = rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), rng.uniform(0.08, 0.3)
        b.merge(items.rod(0.03, 0.03, 0.0, h, "candle_wax", 6, x, z))
        b.merge(_flame(h, 0.025, x, z))
    m.add("body", b)
    _light(m, (0.0, 0.4, 0.0), 0.2)


def _decal(m, mat, size=1.8, turn=0.0):
    b = Mesh()
    h = size / 2
    b.poly([(-h, 0.012, -h), (h, 0.012, -h), (h, 0.012, h), (-h, 0.012, h)], mat, outward=(0.0, -1.0, 0.0),
           uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
    m.add("body", b.transformed(rot_y(turn)))


def _p_bones(m, rng):
    _decal(m, "bones_decal", rng.uniform(1.0, 1.6), rng.uniform(0, 2 * math.pi))
    x, z = rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3)  # a skull and a long bone on the scatter
    m.parts["body"].mesh.merge(sphere(0.1, "bone", 4, 6, (x, 0.08, z), stretch=(0.9, 1.0, 1.15)))
    m.parts["body"].mesh.merge(items.bar_z(0.025, -0.25, 0.25, "bone", 0.03, 4, -x).transformed(
        rot_y(rng.uniform(0, math.pi))))


def _p_blood(m, rng):
    _decal(m, "blood_decal", rng.uniform(1.0, 1.6), rng.uniform(0, 2 * math.pi))
    for k in range(2):  # spatters round the pool
        h, a, r = rng.uniform(0.12, 0.25), rng.uniform(0, 2 * math.pi), rng.uniform(0.6, 0.85)
        x, z = math.sin(a) * r, math.cos(a) * r
        m.parts["body"].mesh.poly([(x - h, 0.013, z - h), (x + h, 0.013, z - h), (x + h, 0.013, z + h),
                                   (x - h, 0.013, z + h)], "blood_decal", outward=(x, -1.0, z),
                                  uvs=[(0.3, 0.3), (0.7, 0.3), (0.7, 0.7), (0.3, 0.7)])


def _p_rune(m, rng):
    _decal(m, "rune_floor", C * 0.95)
    for k in range(4):  # a candle at each quarter of the circle
        a = k * math.pi / 2 + math.pi / 4
        x, z = math.sin(a) * 0.8, math.cos(a) * 0.8
        m.parts["body"].mesh.merge(items.rod(0.035, 0.035, 0.0, 0.18, "candle_wax", 6, x, z))
        m.parts["body"].mesh.merge(_flame(0.18, 0.03, x, z))
    _light(m, (0.0, 0.2, 0.0), 1.0)


def _p_grate(m, rng):
    _decal(m, "grate_floor", 1.2)
    for k in range(4):  # an iron frame round the drain
        frame = box(1.3, 0.03, 0.06, "iron", center=(0.0, 0.015, 0.62))
        m.parts["body"].mesh.merge(frame.transformed(rot_y(k * math.pi / 2)))


def _p_pressure_plate(m, rng):
    plate = box(0.9, 0.04, 0.9, {"top": "pressure_plate", "default": "stone"}, center=(0.0, 0.02, 0.0))
    m.add("body", Mesh())
    m.add("plate", plate, parent="body")
    H.joint(m, "plate", "y", 0.0, -0.035, kind="slide")


def _p_spikes(m, rng):
    b = Mesh()
    b.poly([(-0.9, 0.01, -0.9), (0.9, 0.01, -0.9), (0.9, 0.01, 0.9), (-0.9, 0.01, 0.9)], "grate_floor",
           outward=(0.0, -1.0, 0.0), uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
    spikes = Mesh()
    for i in range(4):
        for j in range(4):
            spikes.merge(cylinder(0.05, 0.0, 0.55, "steel", 4, "y", (-0.6 + i * 0.4, 0.275, -0.6 + j * 0.4)))
    m.add("body", b)
    m.add("spikes", spikes, (0.0, -0.5, 0.0), parent="body")
    H.joint(m, "spikes", "y", 0.0, 0.5, kind="slide")


def _p_lever(m, rng):
    b = box(0.3, 0.45, 0.08, "iron", center=(0.0, 1.2, 0.04))
    arm = items.rod(0.025, 0.025, 0.0, 0.45, "iron", 5)
    arm.merge(sphere(0.05, "dark_wood", 4, 6, (0.0, 0.47, 0.0)))
    m.add("body", b)
    m.add("arm", arm, (0.0, 1.2, 0.1), rot=(0.25, 0.0, 0.0), parent="body")
    H.joint(m, "arm", "x", 0.0, 2.2)                     # (down, and out from the wall it's on)


def _p_well(m, rng):
    b = Mesh()
    rings = [[(math.cos(t * math.pi / 6) * r, y, math.sin(t * math.pi / 6) * r) for t in range(12)]
             for r, y in ((0.75, 0.0), (0.75, 0.8))]
    b.merge(loft(rings, "ashlar", caps=(False, False)))
    b.merge(items.hoop(0.7, 0.07, "stone", 0.8, 12))
    b.poly([(math.cos(t * math.pi / 6) * 0.68, 0.3, math.sin(t * math.pi / 6) * 0.68) for t in range(12)], "water",
           outward=(0.0, -1.0, 0.0))
    for x in (-0.7, 0.7):
        b.merge(box(0.12, 1.8, 0.12, "dark_wood", center=(x, 1.1, 0.0)))
    b.merge(box(1.7, 0.12, 0.12, "dark_wood", center=(0.0, 2.0, 0.0)))
    b.merge(cylinder(0.08, 0.08, 1.3, "logs", 6, "x", (0.0, 1.6, 0.0)))
    bucket = items.rod(0.12, 0.1, -0.25, 0.0, "barrel", 8)
    bucket.merge(items.rod(0.01, 0.01, 0.0, 1.2, "rope", 3))
    m.add("body", b)
    m.add("bucket", bucket, (0.0, 0.4, 0.0), parent="body")
    H.joint(m, "bucket", "y", 0.0, 1.1, kind="slide")


def _p_cobweb(m, rng):
    b = Mesh()
    # a big web across the top of the corner and a small one lower down, both seen from either side
    for s, top in ((rng.uniform(1.0, 1.4), 2.6), (rng.uniform(0.4, 0.6), rng.uniform(0.6, 1.2))):
        pts = [(-1.0 + s, top, -1.0), (-1.0, top, -1.0 + s), (-1.0, top - s, -1.0)]
        b.poly(pts, "cobweb", outward=(-2.0, top, -2.0), uvs=[(1.0, 0.0), (0.0, 0.0), (0.0, 1.0)])
        b.poly(pts[::-1], "cobweb", outward=(0.0, top, 0.0), uvs=[(0.0, 1.0), (0.0, 0.0), (1.0, 0.0)])
    m.add("body", b)


def _p_mushrooms(m, rng):
    b = Mesh()
    for k in range(rng.randint(3, 6)):
        x, z, h = rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), rng.uniform(0.1, 0.4)
        b.merge(items.rod(0.03, 0.04, 0.0, h, "bone", 5, x, z))
        b.merge(sphere(h * 0.45, rng.pick(["mushroom_red", "mushroom_brown"]), 3, 6, (x, h, z), hemisphere=True))
    m.add("body", b)


def _p_glowshrooms(m, rng):
    b = Mesh()
    for k in range(rng.randint(4, 8)):
        x, z, h = rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7), rng.uniform(0.1, 0.5)
        b.merge(items.rod(0.025, 0.035, 0.0, h, "fungus", 5, x, z))
        b.merge(sphere(h * 0.4, "glowshroom", 3, 6, (x, h, z), hemisphere=True))
    m.add("body", b)
    _light(m, (0.0, 0.4, 0.0), 0.6)


def _crystal(b, x, z, h, lean, mat):
    c = cylinder(h * 0.18, 0.0, h, mat, 5, "y", (0.0, h / 2, 0.0))
    b.merge(c.transformed(translate(x, 0.0, z), rot_z(lean[0]), rot_x(lean[1])))


def _p_crystals(m, rng):
    b = Mesh()
    mat = rng.pick(["crystal", "magic_blue", "magic_purple", "magic_green"])
    for k in range(rng.randint(3, 6)):
        _crystal(b, rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), rng.uniform(0.4, 1.4),
                 (rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4)), mat)
    b.merge(sphere(0.35, "rock", 3, 6, (0.0, 0.0, 0.0), hemisphere=True))
    m.add("body", b)
    _light(m, (0.0, 0.8, 0.0), 0.5)


def _p_ore(m, rng):
    b = Mesh()
    for k in range(3):
        b.merge(sphere(rng.uniform(0.3, 0.5), rng.pick(["ore", "rock", "ore"]), 3, 6,
                       (rng.uniform(-0.4, 0.4), 0.15, rng.uniform(-0.3, 0.2)), stretch=(1.0, 0.8, 1.0)))
    m.add("body", b)


def _p_rubble(m, rng):
    b = Mesh()
    for k in range(rng.randint(5, 9)):
        s = rng.uniform(0.15, 0.4)
        b.merge(box(s, s * 0.7, s, rng.pick(["rubble", "stone", "rock"]),
                    center=(rng.uniform(-0.6, 0.6), s * 0.3, rng.uniform(-0.6, 0.6))).transformed(
            rot_y(rng.uniform(0, math.pi))))
    m.add("body", b)


def _p_stalagmite(m, rng):
    b = Mesh()
    for k in range(rng.randint(1, 3)):
        h = rng.uniform(0.8, 2.4)
        r, x0, z0 = h * 0.2, k * 0.3, -k * 0.2
        rings = [[(math.cos(t * math.pi / 3) * rr + x0, y, math.sin(t * math.pi / 3) * rr + z0) for t in range(6)]
                 for rr, y in ((r, 0.0), (r * 0.6, h * 0.5), (0.02, h))]
        b.merge(loft(rings, "cave_wall", caps=(False, True)))
    m.add("body", b)


def _p_nest(m, rng):
    b = items.hoop(0.6, 0.18, "hay", 0.15, 10, "y", squash=0.8)
    b.merge(cylinder(0.6, 0.6, 0.05, "hay", 10, "y", (0.0, 0.03, 0.0)))
    for k in range(rng.randint(2, 4)):
        a = k * 2.1
        b.merge(sphere(0.12, rng.pick(["bone", "marble"]), 4, 6, (math.sin(a) * 0.2, 0.15, math.cos(a) * 0.2),
                       stretch=(1.0, 1.3, 1.0)))
    m.add("body", b)


def _p_gold(m, rng):
    b = sphere(0.6, "gold_pile", 3, 8, (0.0, 0.0, 0.0), stretch=(1.0, 0.45, 1.0), hemisphere=True)
    for k in range(rng.randint(3, 6)):
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(0.5, 0.8)
        b.merge(cylinder(0.05, 0.05, 0.01, "coin", 6, "y", (math.sin(a) * r, 0.01, math.cos(a) * r)))
    if rng.random() < 0.5:
        b.merge(sphere(0.08, rng.pick(["gem_red", "gem_blue", "gem_green"]), 3, 5, (0.1, 0.28, 0.1)))
    m.add("body", b)


def _p_minecart(m, rng):
    b = box(0.8, 0.55, 1.2, {"top": "ore", "default": "rust"}, center=(0.0, 0.5, 0.0), top=(1.2, 1.15))
    b.merge(box(0.85, 0.05, 1.25, "iron", center=(0.0, 0.8, 0.0)))
    wheels = Mesh()
    for z in (-0.4, 0.4):
        wheels.merge(cylinder(0.15, 0.15, 0.9, "iron", 8, "x", (0.0, 0.15, z)))
    m.add("body", b)
    m.add("wheels", wheels, parent="body")


def _p_rails(m, rng):
    b = Mesh()
    for x in (-0.4, 0.4):
        b.merge(box(0.06, 0.06, C, "iron", center=(x, 0.11, 0.0)))
    for k in range(4):
        b.merge(box(1.1, 0.08, 0.2, "oak", center=(0.0, 0.04, -0.75 + k * 0.5)))
    m.add("body", b)


def _p_support(m, rng):
    b = Mesh()
    for x in (-0.85, 0.85):
        b.merge(box(0.22, 2.9, 0.22, "oak", center=(x, 1.45, 0.0), top=(0.9, 0.9)))
    b.merge(box(2.0, 0.25, 0.25, "oak", center=(0.0, 3.0, 0.0)))
    if rng.random() < 0.5:
        _light(m, (0.0, 2.6, 0.2))
        b.merge(box(0.14, 0.2, 0.14, "glow", center=(0.0, 2.75, 0.18)))
    m.add("body", b)


def _p_bridge(m, rng):
    b = box(C, 0.12, 1.4, {"top": "grate_floor", "default": "iron"}, center=(0.0, -0.06, 0.0))
    for z in (-0.7, 0.7):
        b.merge(box(C, 0.06, 0.06, "rust", center=(0.0, 0.9, z)))
        for x in (-0.9, 0.0, 0.9):
            b.merge(box(0.05, 0.9, 0.05, "rust", center=(x, 0.45, z)))
    m.add("body", b)


PROP_BUILDERS = {k[3:]: v for k, v in globals().items() if k.startswith("_p_")}
PROPS = sorted(PROP_BUILDERS)
PROP_CLASS = {k: ("wall" if k in gen.WALL_FEATURES else "corner" if k == "cobweb" else "floor") for k in PROPS}


def prop(variant="barrel", seed=0):
    """One dungeon prop (see PROPS)."""
    m = model(f"{variant}_{seed}", "prop", place=PROP_CLASS[variant])
    PROP_BUILDERS[variant](m, rng_for("prop", variant, seed))
    return m


# --------------------------------------------------------------------------- whole rooms and dungeons

CUTAWAYS = ["none", "low", "front"]


def _wall_heights(height, cutaway):
    """The height of a wall by the side of its cell it is on."""
    low = {"none": (), "low": tuple(gen.DIRS), "front": ("s", "e")}[cutaway]
    return {side: min(CUT_H, height) if side in low else height for side in gen.DIRS}


def build(d, name, cutaway="none", caps=True, style=None):
    """A Dungeon (from procibattle.dungeon) as a prefab: the floors, walls and
    wall tops merged by kind, doors, stairs and props placed into it. The
    north-west corner of the map is at the origin, x east, z south."""
    st = STYLES[style or d.variant]
    rng = rng_for("build", d.variant, d.seed, name)
    height = st["height"]
    wall_h = _wall_heights(height, cutaway)
    out = asm.scene(name, LAYOUT, variant=d.variant, seed=d.seed, cutaway=cutaway, map=d.to_dict(),
                    size=[d.width * C, d.height * C])
    floors, walls, sinks = Mesh(), Mesh(), Mesh()
    stairs_at = {tuple(f["cell"]): f["kind"] for f in d.features if f["kind"] in ("stairs_up", "stairs_down")}
    themes = {r.id: r.theme for r in d.rooms}
    bridges = {tuple(f["cell"]) for f in d.features if f["kind"] == "bridge"}
    room_floor = {r.id: THEME_FLOORS.get(r.theme) for r in d.rooms}
    for (x, y) in d.open_cells():
        cx, cz = d.world(x, y)
        cell = gen.CHANNEL if (x, y) in bridges else d.at(x, y)  # a bridge spans a sunk channel
        rid = d.region[y][x]
        if cell in LEVELS:  # sunken: sides up to each higher neighbour (rock walls come down below)
            sides = []
            for side, (dx, dy) in gen.DIRS.items():
                n = gen.CHANNEL if (x + dx, y + dy) in bridges else d.at(x + dx, y + dy)
                top = LEVELS[n][0] if n in LEVELS else 0.0
                if n != gen.SOLID and top > LEVELS[cell][0]:
                    sides.append((side, top))
            floor_cell(sinks, cx, cz, cell, cell, sides)
        elif stairs_at.get((x, y)) != "stairs_down":  # a stairwell brings its own floor
            mat = (rid >= 0 and room_floor.get(rid)) or rng.pick(st["floors"])
            floor_cell(floors, cx, cz, mat)
        for side in gen.DIRS:
            dx, dy = gen.DIRS[side]
            if d.at(x + dx, y + dy) != gen.SOLID:
                continue
            h = wall_h[side]
            ex, ez = cx + dx * C / 2, cz + dy * C / 2
            a, b = (ex - dy * C / 2, ez - dx * C / 2), (ex + dy * C / 2, ez + dx * C / 2)
            if cell in LEVELS:  # the rock face goes down to the sunken surface
                wall(a, b, LEVELS[cell][0], 0.0, rng.pick(st["walls"]), cell=C, outside=(cx, cz), mesh=walls)
            kind = rng.pick(st["accents"]) if h >= height and rid >= 0 else "plain"
            if kind == "pillars" and rng.random() < 0.7:
                kind = "plain"
            wall_piece(walls, rng, st, kind, a, b, (-dx, -dy), h)
    if caps:  # tops over the rock round the open map and enclosed by it, so it reads from above
        cap = Mesh()
        tops = _cap_tops(d, wall_h)
        for (x, y), top in tops.items():
            top -= 0.01  # just under the wall tops, which then show where they are higher
            cx, cz = d.world(x, y)
            pts = [(cx - C / 2, top, cz - C / 2), (cx + C / 2, top, cz - C / 2),
                   (cx + C / 2, top, cz + C / 2), (cx - C / 2, top, cz + C / 2)]
            cap.poly(pts, st["cap"], outward=(cx, top - 1.0, cz))
            for dx, dy in gen.DIRS.values():  # a skirt down the outside, so the block reads as solid
                if (x + dx, y + dy) not in tops and d.at(x + dx, y + dy) == gen.SOLID:
                    ex, ez = cx + dx * C / 2, cz + dy * C / 2
                    wall((ex - dy * C / 2, ez - dx * C / 2), (ex + dy * C / 2, ez + dx * C / 2), 0.0, top,
                         st["walls"][0], cell=C, outside=(ex + dx, ez + dy), mesh=cap)
        out.add("caps", cap)
        out.meta["not_floor"] = ["caps"]  # over solid rock: nothing walks up there
    out.add("floors", floors)
    out.add("walls", walls)
    if sinks.tris:
        out.add("water", sinks)
    cache = {}

    def put(key, make, pos, turn, nm=None):
        if key not in cache:
            cache[key] = make()
        return asm.place(out, cache[key], pos, turn, nm)

    for dr in d.doors:  # in the room's wall: the cell is the corridor's, dir points into the room
        x, y = dr["cell"]
        dx, dy = gen.DIRS[dr["dir"]]
        cx, cz = d.world(x, y)
        if wall_h[gen.OPPOSITE[dr["dir"]]] < height:  # that wall is cut away: leave the doorway open
            continue
        pos = (cx + dx * C / 2, 0.0, cz + dy * C / 2)
        put(("door", dr["kind"]), lambda k=dr["kind"]: door(k, d.seed, height, style or d.variant), pos,
            math.atan2(dx, dy), f"door_{x}_{y}")
    for f in d.features:
        x, y = f["cell"]
        cx, cz = d.world(x, y)
        kind = f["kind"]
        nm = f"{kind}_{x}_{y}" + (f"_{f['wall']}" if f["wall"] else "")
        if kind in ("stairs_up", "stairs_down"):
            walls_here = d.walls(x, y)
            back = walls_here[0] if walls_here else "n"
            dx, dy = gen.DIRS[back]
            v = "up" if kind == "stairs_up" else "down"
            put(("stairs", v), lambda v=v: stairs(v, d.seed, style or d.variant), (cx, 0.0, cz),
                math.atan2(-dx, -dy), nm)
            continue
        if kind not in PROP_BUILDERS:
            continue
        seed = (x * 31 + y * 17) % 4
        if ("prop", kind, seed) not in cache:
            pm = prop(kind, seed)
            cache[("prop", kind, seed)] = pm, pm.world_mesh().bounds()
        pm, bounds = cache[("prop", kind, seed)]
        if f["wall"]:  # on the wall, facing into the cell
            dx, dy = gen.DIRS[f["wall"]]
            if wall_h[f["wall"]] < 2.4:
                continue  # its wall was cut away
            asm.place(out, pm, (cx + dx * C / 2, 0.0, cz + dy * C / 2), math.atan2(-dx, -dy), nm)
            continue
        turn, pos = _floor_spot(d, x, y, kind, bounds, rng)
        asm.place(out, pm, (cx + pos[0], 0.0, cz + pos[1]), turn, nm)
    for r in d.rooms:
        cx, cz = d.world(*r.centre)
        asm.add_socket(out, f"room_{r.id}", (cx, 0.0, cz), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "floors", 1.0)
        out.meta.setdefault("rooms", []).append({"id": r.id, "theme": themes[r.id], "centre": [cx, cz]})
    for k, c in (("start", d.start), ("exit", d.exit)):
        cx, cz = d.world(*c)
        asm.add_socket(out, k, (cx, 0.0, cz), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "floors", 1.0)
    return out


def _cap_tops(d, wall_h):
    """{rock cell: height} for the rock that touches the open map and the rock
    it encloses. Rock beside an open cell is as high as the wall it makes
    there (a cut-away wall is low); rock that only touches open cells at a
    corner is as high as the lower wall meeting there; enclosed rock takes the
    lowest height round it."""
    tops = {}
    for y in range(d.height):
        for x in range(d.width):
            if d.at(x, y) != gen.SOLID:
                continue
            hs = [wall_h[gen.OPPOSITE[side]] for side, (dx, dy) in gen.DIRS.items()
                  if d.at(x + dx, y + dy) != gen.SOLID]
            hs = hs or [wall_h[side] for ox in (-1, 1) for oy in (-1, 1)
                        if d.inside(x + ox, y + oy) and d.at(x + ox, y + oy) != gen.SOLID
                        for side in ({-1: "e", 1: "w"}[ox], {-1: "s", 1: "n"}[oy])]
            if hs:
                tops[(x, y)] = min(hs)
    # the rest of the rock in regions: one that reaches the map's border is outside,
    # the others are enclosed and take the lowest height round them
    seen = set(tops)
    for y in range(d.height):
        for x in range(d.width):
            if (x, y) in seen or d.at(x, y) != gen.SOLID:
                continue
            region, todo, edge, rim = [], deque([(x, y)]), False, []
            seen.add((x, y))
            while todo:
                cx, cy = todo.popleft()
                region.append((cx, cy))
                edge = edge or cx in (0, d.width - 1) or cy in (0, d.height - 1)
                for dx, dy in gen.DIRS.values():
                    c = (cx + dx, cy + dy)
                    if c in tops:
                        rim.append(tops[c])
                    elif c not in seen and d.inside(*c) and d.at(*c) == gen.SOLID:
                        seen.add(c)
                        todo.append(c)
            if not edge and rim:
                tops.update((c, min(rim)) for c in region)
    return tops


EDGE = {"bed", "bookshelf", "weapon_rack", "coffin", "skeleton", "sacks", "ore", "crystals", "chest", "urn",
        "barrel", "crate", "bench", "altar", "throne", "statue", "cage", "brazier"}


def _floor_spot(d, x, y, kind, bounds, rng):
    """Where a floor prop goes in its cell and which way it faces: against a
    wall (or into a corner) when the cell has one, else in the middle at
    random; mine rails along the tunnel."""
    walls = d.walls(x, y)
    if kind == "rails":
        return (0.0 if walls and set(walls) == {"e", "w"} else math.pi / 2), (0.0, 0.0)
    if kind == "support":  # its posts against the tunnel's walls
        return (0.0 if set(walls) == {"e", "w"} else math.pi / 2), (0.0, 0.0)
    if kind == "bridge":  # the deck (along local x) across the channel
        across_x = d.at(x - 1, y) != gen.CHANNEL and d.at(x + 1, y) != gen.CHANNEL
        return (0.0 if across_x else math.pi / 2), (0.0, 0.0)
    if kind == "cobweb":  # into a corner: local -z against one wall, -x against the next
        back = next((a for a in walls if _left_of(a) in walls), None)
        if back:
            dx, dy = gen.DIRS[back]
            return math.atan2(-dx, -dy), (0.0, 0.0)
    if kind in EDGE and walls:
        side = rng.choice(walls)
        dx, dy = gen.DIRS[side]
        lo, hi = bounds
        back = -lo[2]
        push = C / 2 - back - 0.02
        if len(walls) >= 2:  # into the corner: slide along the wall too
            other = next((w for w in walls if w != side and w != gen.OPPOSITE[side]), None)
            if other:
                ox, oy = gen.DIRS[other]
                along = C / 2 - max(abs(lo[0]), abs(hi[0])) - 0.02
                if along > 0:
                    return math.atan2(-dx, -dy), (dx * push + ox * along, dy * push + oy * along)
        return math.atan2(-dx, -dy), (dx * max(push, 0.0), dy * max(push, 0.0))
    if kind in ("table", "sarcophagus", "throne", "altar", "well"):  # square to the room
        return rng.choice([0.0, math.pi / 2, math.pi, -math.pi / 2]), (0.0, 0.0)
    return rng.uniform(0, 2 * math.pi), (0.0, 0.0)


def _left_of(side):
    """Where local -x points when a prop is turned with local -z toward `side`."""
    return {"n": "w", "w": "s", "s": "e", "e": "n"}[side]


THEMES = sorted(gen.ROOM_FEATURES)


def room(variant="guard", seed=0, width=6, depth=5, density=1.0, cutaway="front", style=""):
    """One furnished room of a theme, centred on the origin, its doorway on
    the south (+z) wall."""
    d = gen.single_room(variant, width, depth, seed, density)
    out = build(d, f"room_{variant}_{seed}", cutaway, True, style or None)
    _recentre(out, d)
    out.meta["kind"] = "room"
    return out


def _recentre(m, d):
    """Move a built prefab so the middle of the map is at the origin."""
    ox, oz = d.width * C / 2, d.height * C / 2
    for p in m.parts.values():
        if p.parent is None:
            p.offset = (p.offset[0] - ox, p.offset[1], p.offset[2] - oz)
    for inst in m.meta.get("instances", []):
        inst["pos"] = [round(inst["pos"][0] - ox, 4), inst["pos"][1], round(inst["pos"][2] - oz, 4)]
    m.meta["origin"] = [-ox, 0.0, -oz]


def dungeon(variant="dungeon", seed=0, size=24, rooms=0, density=1.0, traps=0.04, loops=0.3, cutaway="none",
            caps=True):
    """A whole generated dungeon as a prefab, centred on the origin; the
    layout it was built from is in meta["map"]."""
    d = gen.generate(variant, seed, size, rooms or None, density, traps, loops)
    out = build(d, f"dungeon_{variant}_{seed}", cutaway, caps)
    _recentre(out, d)
    return out


# --------------------------------------------------------------------------- clips

def _joint_frames(m, frames=8, fps=8, name="open"):
    """Every joint swings through its range and back: frames share meshes."""
    models = []
    for i in range(frames):
        f = Model(m.name, m.meta)
        for pname, part in m.parts.items():
            f.parts[pname] = copy.copy(part)
        t = 0.5 - 0.5 * math.cos(2 * math.pi * i / frames)
        asm.pose(f, {j["part"]: j["range"][0] + (j["range"][1] - j["range"][0]) * t for j in m.meta.get("joints", [])})
        models.append(f)
    return {"idle": {"models": [m], "fps": 1, "loop": True, "rigid": True},
            name: {"models": models, "fps": fps, "loop": True, "rigid": True}}


def door_clips(variant, seed, **params):
    return _joint_frames(door(variant, seed, **params))


def prop_clips(variant, seed):
    return _joint_frames(prop(variant, seed), name="work")


def room_clips(variant, seed, **params):
    return _joint_frames(room(variant, seed, **params))


def dungeon_clips(variant, seed, **params):
    return _joint_frames(dungeon(variant, seed, **params))


# --------------------------------------------------------------------------- registry

_T = ("dungeon", "fantasy")
_HEIGHT = Param(0.0, 0.0, 8.0, "wall height in metres (0: the style's)")
register("dungeon", "floor", floor_asset, FLOORS, _T + ("tile", "floor"), LAYOUT)
register("dungeon", "wall", wall_asset, WALLS, _T + ("wall", "modular"), LAYOUT, params={"height": _HEIGHT})
register("dungeon", "corner", corner, CORNERS, _T + ("pillar", "modular"),
         LAYOUT, params={"height": Param(4.0, 1.0, 8.0, "pillar height")})
register("dungeon", "door", door, DOORS, _T + ("door", "modular"), LAYOUT, clips=door_clips,
         params={"height": _HEIGHT, "style": Param("dungeon", choices=gen.VARIANTS, doc="wall style")})
register("dungeon", "stairs", stairs, STAIRS, _T + ("stairs", "modular"), LAYOUT,
         params={"style": Param("dungeon", choices=gen.VARIANTS, doc="stone style")})
register("dungeon", "prop", prop, PROPS, _T + ("prop",), LAYOUT, clips=prop_clips)
register("dungeon", "room", room, THEMES, _T + ("room", "prefab"), LAYOUT, clips=room_clips,
         params={"width": Param(6, 2, 16, "cells across"), "depth": Param(5, 2, 16, "cells deep"),
                 "density": Param(1.0, 0.0, 3.0, "how many props"),
                 "cutaway": Param("front", choices=CUTAWAYS, doc="lower walls to see in"),
                 "style": Param("", choices=[""] + gen.VARIANTS, doc="wall style (default: the theme's)")})
register("dungeon", "dungeon", dungeon, gen.VARIANTS, _T + ("prefab", "level"), LAYOUT, clips=dungeon_clips,
         params={"size": Param(24, 16, 64, "cells across"), "rooms": Param(0, 0, 40, "rooms to aim for (0: auto)"),
                 "density": Param(1.0, 0.0, 3.0, "how many props"), "traps": Param(0.04, 0.0, 0.5, "trap chance"),
                 "loops": Param(0.3, 0.0, 1.0, "extra corridors"),
                 "cutaway": Param("none", choices=CUTAWAYS, doc="lower walls to see in"),
                 "caps": Param(True, doc="cover the rock between rooms")})
