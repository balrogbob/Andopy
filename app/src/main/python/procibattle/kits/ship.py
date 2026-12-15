"""Ships you can walk through, from the plans of procibattle.shipplan (atlas
"ship"), furnished, under sail or steam.

  walkable/ship  cog: a medieval trader, one mast and a square sail, a hold
             under the deck, castles fore and aft (a cabin in each, a fighting
             deck on top); galleon: three masts, a hold (the magazine, the
             cable tier), a gun deck of cannons and hammocks, the gunroom and
             the galley, the great cabin and the chart room aft under the
             quarterdeck, the officers' cabin under the poop, a forecastle;
             trawler: an engine room and a fish hold, the deckhouse (mess,
             galley) and the wheelhouse over it, a gantry and a winch on the
             working deck aft; freighter: two decks of holds, the engine room
             and its control room, a workshop, five decks of accommodation
             aft (mess, galley, cabins, the bridge), containers on the hatches
             and deck cranes; yacht: guest cabins and the master cabin below,
             the saloon, dining room and galley on the main deck, a sky
             lounge and the bridge over them, a sun deck; patrol: berths, a
             mess, the armory and the engine room below, the operations room
             and the wardroom, the bridge, a deck gun forward and a boat aft.
  ship/furniture  each ship's piece on its own (cannon, hammock, ships_wheel,
             capstan, helm_console, ship_bunk, engine_block, winch, ...).
  ship/boat  small craft that are not walked through: rowboat, sailboat,
             lifeboat, speedboat.

The bow is toward +z. y = 0 is the main deck; the decks below it are
storeys b1_, b2_...; the water line is meta["ship"]["waterline"]:

    m = registry.build("walkable/ship", "galleon", 2)
    m.meta["ship"]["waterline"]     # the sea's height (place the model with it on the water)
    m.meta["ship"]["masts"]         # [[x, y_foot, z, height], ...]
    m.meta["spots"]["entrance"]     # the gangway, on the main deck
    walkable.cutaway(m, -1)         # the deck under the main deck, opened up

Names on the boards are invented (shiptex.py); flags and emblems made up.
"""

import functools
import math

from .. import assembly as asm
from .. import plan as P
from .. import shipplan as SP
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, rot_z, translate, uv_density
from ..registry import Param, register
from . import emergency as E
from . import houses as H
from . import interiors as I
from . import modern as M
from . import walkable as W

LAYOUT = "ship"
C = P.C
T = I.THICK
BT = 0.16          # the bulwark's thickness


def _one(name, m, kind="furniture"):
    return H.one(name, m, kind, LAYOUT)


# --------------------------------------------------------------------------- walls

FACES = dict(M.FACES, planks="planks", oak="oak", dark_wood="dark_wood", hull_planks="hull_planks",
             white_paint="white_paint", paint_slate="paint_slate", hull_white="hull_white", hull_grey="hull_grey",
             hull_navy="hull_navy", bulkhead="bulkhead", bulkhead_dark="bulkhead_dark", pipe_run="pipe_run",
             galvanised="galvanised", grime="grime_wall", rust="rust", wood_veneer="wood_veneer",
             hull_plate="hull_plate", hull_plate_dark="hull_plate_dark", hull_green="hull_green",
             hull_black="hull_black")
SOLID = ["hull_planks", "white_paint", "hull_white", "hull_grey", "hull_navy", "bulkhead", "bulkhead_dark", "oak",
         "hull_plate", "hull_plate_dark", "hull_green", "hull_black"]
WOOD = {"planks", "oak", "dark_wood", "hull_planks"}


def _wood_leaf():
    leaf = box(I.DOOR_W - 0.04, I.DOOR_H - 0.03, 0.06, "planks", center=(I.DOOR_W / 2, I.DOOR_H / 2, 0.0))
    for y in (0.4, 1.8):
        leaf.merge(box(I.DOOR_W - 0.1, 0.08, 0.08, "dark_wood", center=(I.DOOR_W / 2, y, 0.0)))
    leaf.merge(box(0.06, 0.18, 0.1, "iron", center=(I.DOOR_W - 0.18, 1.05, 0.0)))
    return leaf


def _hatch_leaf(mat="bulkhead_dark"):
    """A ship's door: rounded at the corners (in paint), dogs on the edge."""
    leaf = box(I.DOOR_W - 0.04, I.DOOR_H - 0.03, 0.07, {"front": mat, "back": mat, "default": "steel"},
               center=(I.DOOR_W / 2, I.DOOR_H / 2, 0.0))
    for y in (0.5, 1.1, 1.7):
        for z in (0.05, -0.05):
            leaf.merge(box(0.1, 0.05, 0.04, "steel", center=(I.DOOR_W - 0.12, y, z)))
    return leaf


def ship_wall(style="planks", opening="none", height=2.4, glass="glass"):
    """One 2 m wall facing +z (its back at z = -THICK): the modern kit's wall
    in ship finishes, with portholes (a solid wall with a port each side)
    and viewports (space: a window onto the stars, painted) as openings, and
    ship doors: planked, or steel with dogs. (mesh, leaf)."""
    front = style[0] if isinstance(style, tuple) else style
    if opening in ("porthole", "viewport"):
        m, _ = M.modern_wall(style, "none", height, glass, faces=FACES, solid=SOLID)
        mat = "porthole" if opening == "porthole" else "viewport"
        s = 0.6 if opening == "porthole" else 1.0
        y0 = 1.25 if opening == "porthole" else 0.9
        for z, out in ((0.012, 1.0), (-T - 0.012, -1.0)):
            pts = [(-s / 2, y0, z), (s / 2, y0, z), (s / 2, y0 + s, z), (-s / 2, y0 + s, z)]
            uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
            if out < 0:
                pts, uvs = pts[::-1], uvs[::-1]
            m.poly(pts, mat, uvs=uvs)
        return m, None
    m, leaf = M.modern_wall(style, opening, height, glass, faces=FACES, solid=SOLID)
    if leaf is not None and opening == "door":
        leaf = _wood_leaf() if front in WOOD else _hatch_leaf("bulkhead_dark" if front.startswith("bulk")
                                                              or front == "pipe_run" else "white_paint")
    return m, leaf


def steel_stairs(height, cells=2):
    """A steel stair one cell wide, rising toward -z over `cells` cells to
    `height`: treads of tread plate on two stringers, a rail on its +x side."""
    m = Mesh()
    run = cells * C
    n = max(int(height / 0.22), 4)
    for k in range(n):
        y = (k + 1) * height / n
        z = run / 2 - (k + 0.5) * run / n
        m.merge(box(1.4, 0.05, run / n + 0.04, {"top": "tread_plate", "default": "steel"},
                    center=(0.0, y - 0.025, z)))
    ang = math.atan2(height, run)
    ln = math.hypot(height, run)
    for x in (-0.72, 0.72):
        m.merge(box(0.06, 0.25, ln, "steel").transformed(compose(translate(x, height / 2 - 0.1, 0.0), rot_x(ang))))
    m.merge(box(0.05, 0.05, ln, "paint_yellow").transformed(compose(translate(0.72, height / 2 + 0.9, 0.0),
                                                                    rot_x(ang))))
    for t in (0.15, 0.5, 0.85):
        m.merge(box(0.04, 0.9, 0.04, "steel", center=(0.72, t * height + 0.45, run / 2 - t * run)))
    return m


def _flight(height, cells=2):
    return _one("flight", steel_stairs(height, cells), "stairs")


# --------------------------------------------------------------------------- furniture
# (wall pieces have their backs on z = 0 and face +z; the rest stand centred)

def cannon():
    """A cannon on its truck carriage, run out: the muzzle toward -z (a wall
    piece, out through the port behind it)."""
    m = Mesh()
    m.merge(box(0.7, 0.35, 1.3, "oak", center=(0.0, 0.32, 0.0)))
    m.merge(box(0.12, 0.3, 1.2, "dark_wood", center=(-0.3, 0.6, -0.05)))
    m.merge(box(0.12, 0.3, 1.2, "dark_wood", center=(0.3, 0.6, -0.05)))
    for z in (-0.45, 0.45):
        for x in (-0.38, 0.38):
            m.merge(cylinder(0.16, 0.16, 0.08, "dark_wood", 8, "x", (x, 0.16, z)))
    m.merge(cylinder(0.18, 0.13, 1.9, "iron", 10, "z", (0.0, 0.78, 0.35)))
    m.merge(cylinder(0.2, 0.2, 0.12, "iron", 10, "z", (0.0, 0.78, 1.28)))
    m.merge(cylinder(0.12, 0.1, 0.2, "iron", 8, "z", (0.0, 0.78, -0.68)))
    return m.transformed(rot_y(math.pi))


def hammock():
    """A hammock slung between two hooks under the deck beams (2.1 m up)."""
    m = Mesh()
    for z in (-1.0, 1.0):
        m.merge(box(0.08, 0.08, 0.08, "iron", center=(0.0, 2.05, z)))
    pts = [(-0.95, 1.95), (-0.6, 1.55), (0.0, 1.42), (0.6, 1.55), (0.95, 1.95)]
    for (z0, y0), (z1, y1) in zip(pts, pts[1:]):
        ang = math.atan2(y1 - y0, z1 - z0)
        ln = math.hypot(z1 - z0, y1 - y0)
        m.merge(box(0.7, 0.04, ln, "canvas").transformed(
            compose(translate(0.0, (y0 + y1) / 2, (z0 + z1) / 2), rot_x(-ang))))
    m.merge(box(0.5, 0.14, 0.9, "linen", center=(0.0, 1.5, 0.05)))
    return m


def sea_chest():
    m = Mesh()
    m.merge(box(1.0, 0.45, 0.5, "oak", center=(0.0, 0.225, 0.0)))
    m.merge(box(1.04, 0.1, 0.54, "dark_wood", center=(0.0, 0.5, 0.0)))
    for x in (-0.4, 0.4):
        m.merge(box(0.05, 0.47, 0.52, "iron", center=(x, 0.24, 0.0)))
    m.merge(box(0.1, 0.12, 0.04, "brass", center=(0.0, 0.4, 0.27)))
    return m


def ships_wheel():
    """The ship's wheel on its pedestal; the helmsman stands on its -z side."""
    m = Mesh()
    m.merge(box(0.5, 0.9, 0.4, "oak", center=(0.0, 0.45, 0.0)))
    m.merge(cylinder(0.08, 0.08, 0.5, "brass", 8, "z", (0.0, 1.15, -0.1)))
    for k in range(8):
        a = k * math.pi / 4
        spoke = box(0.05, 1.5, 0.05, "oak").transformed(compose(translate(0.0, 1.15, -0.32), rot_z(a)))
        m.merge(spoke)
    for k in range(16):
        a = k * math.pi / 8
        m.merge(box(0.08, 0.26, 0.07, "dark_wood").transformed(
            compose(translate(math.cos(a) * 0.52, 1.15 + math.sin(a) * 0.52, -0.32), rot_z(a))))
    return m


def capstan():
    m = Mesh()
    m.merge(cylinder(0.45, 0.35, 0.9, "oak", 10, "y", (0.0, 0.45, 0.0)))
    m.merge(cylinder(0.5, 0.5, 0.12, "dark_wood", 10, "y", (0.0, 0.95, 0.0)))
    for k in range(4):
        m.merge(box(2.2, 0.08, 0.08, "oak").transformed(compose(translate(0.0, 0.85, 0.0), rot_y(k * math.pi / 4))))
    return m


def chart_table():
    """A chart table, a sea chart spread on it, dividers, a lamp."""
    m = Mesh()
    m.merge(box(1.6, 0.8, 1.0, {"top": "sea_chart", "default": "oak"}, center=(0.0, 0.4, 0.0)))
    m.merge(box(0.4, 0.02, 0.04, "brass", center=(0.2, 0.81, 0.1)))
    m.merge(cylinder(0.07, 0.07, 0.25, "brass", 6, "y", (-0.6, 0.93, -0.35)))
    m.merge(box(0.1, 0.1, 0.1, "glow", center=(-0.6, 1.1, -0.35)))
    return m


def rope_coil():
    m = Mesh()
    for k in range(3):
        m.merge(cylinder(0.4 - k * 0.04, 0.4 - k * 0.04, 0.09, "rope", 12, "y", (0.0, 0.045 + k * 0.09, 0.0)))
    m.merge(cylinder(0.16, 0.16, 0.3, "planks", 8, "y", (0.0, 0.16, 0.0)))
    return m


def powder_keg():
    m = Mesh()
    m.merge(cylinder(0.24, 0.24, 0.5, "barrel", 10, "y", (0.0, 0.25, 0.0)))
    m.merge(cylinder(0.26, 0.26, 0.06, "iron", 10, "y", (0.0, 0.12, 0.0)))
    m.merge(cylinder(0.26, 0.26, 0.06, "iron", 10, "y", (0.0, 0.4, 0.0)))
    return m


def galley_stove():
    """A brick firebox with an iron range and a cauldron (wall piece)."""
    m = Mesh()
    m.merge(box(1.6, 0.9, 0.9, "fieldstone", center=(0.0, 0.45, 0.45)))
    m.merge(box(1.5, 0.08, 0.8, "iron", center=(0.0, 0.94, 0.45)))
    m.merge(cylinder(0.3, 0.25, 0.45, "iron", 10, "y", (0.3, 1.2, 0.45)))
    m.merge(box(0.4, 0.3, 0.05, "fire", center=(-0.3, 0.35, 0.91)))
    m.merge(cylinder(0.1, 0.1, 1.4, "iron", 6, "y", (-0.6, 1.6, 0.2)))
    return m


def helm_console():
    """A ship's bridge console (wall piece): radar and chart screens, the
    wheel or a small steering lever, throttles."""
    m = Mesh()
    m.merge(box(2.4, 0.95, 0.8, {"top": "gunmetal", "default": "white_paint"}, center=(0.0, 0.475, 0.4)))
    m.merge(box(2.4, 0.5, 0.2, {"front": "gunmetal", "default": "white_paint"}, center=(0.0, 1.2, 0.1)).transformed(
        rot_x(0.0)))
    for x, mat in ((-0.7, "radar_screen"), (0.0, "chart_screen"), (0.7, "monitor")):
        m.merge(box(0.55, 0.4, 0.03, {"front": mat, "default": "gunmetal"}, center=(x, 1.22, 0.215)))
    m.merge(cylinder(0.2, 0.2, 0.04, "chrome", 12, "z", (0.0, 1.0, 0.85)))
    for x in (0.9, 1.0):
        m.merge(box(0.04, 0.2, 0.04, "paint_red", center=(x, 1.05, 0.6)))
    return m


def radar_console():
    m = Mesh()
    m.merge(box(0.9, 1.0, 0.7, "gunmetal", center=(0.0, 0.5, 0.35)))
    m.merge(box(0.7, 0.6, 0.06, {"front": "radar_screen", "default": "gunmetal"}, center=(0.0, 1.35, 0.25)).transformed(
        compose(translate(0.0, 0.0, 0.0))))
    return m


def captain_chair():
    m = Mesh()
    m.merge(cylinder(0.08, 0.08, 0.5, "chrome", 8, "y", (0.0, 0.25, 0.0)))
    m.merge(box(0.6, 0.12, 0.6, "leather_dark", center=(0.0, 0.6, 0.0)))
    m.merge(box(0.6, 0.7, 0.12, "leather_dark", center=(0.0, 1.0, -0.28)))
    for x in (-0.32, 0.32):
        m.merge(box(0.08, 0.1, 0.5, "gunmetal", center=(x, 0.82, 0.0)))
    m.merge(cylinder(0.3, 0.3, 0.05, "gunmetal", 8, "y", (0.0, 0.03, 0.0)))
    return m


def ship_bunk():
    """Two steel bunks one over the other against a wall, curtains, a locker."""
    m = Mesh()
    for y in (0.35, 1.3):
        m.merge(box(0.9, 0.1, 2.0, "steel", center=(0.0, y, 1.0)).transformed(rot_y(0.0)))
        m.merge(box(0.84, 0.14, 1.94, "linen", center=(0.0, y + 0.12, 1.0)))
        m.merge(box(0.8, 0.12, 0.35, "fabric_blue", center=(0.0, y + 0.25, 0.25)))
    m.merge(box(0.05, 2.0, 0.05, "steel", center=(0.45, 1.0, 1.98)))
    m.merge(box(0.03, 0.8, 1.6, "fabric_blue", center=(0.47, 1.55, 1.0)))
    m.merge(box(0.6, 1.9, 0.05, "steel", center=(0.0, 0.95, 0.025)))
    return m


def mess_table():
    """A table bolted to the deck with fixed benches either side."""
    m = Mesh()
    m.merge(box(0.8, 0.05, 2.0, {"top": "laminate", "default": "steel"}, center=(0.0, 0.74, 0.0)))
    m.merge(box(0.1, 0.72, 0.1, "steel", center=(0.0, 0.36, 0.0)))
    for x in (-0.75, 0.75):
        m.merge(box(0.4, 0.06, 2.0, "fabric_blue", center=(x, 0.45, 0.0)))
        m.merge(box(0.08, 0.42, 0.08, "steel", center=(x, 0.21, 0.0)))
    return m


def engine_block():
    """A marine diesel: the block, the rocker covers, turbo, pipes, a guard."""
    m = Mesh()
    m.merge(box(1.4, 1.2, 3.2, {"default": "paint_slate", "top": "gunmetal"}, center=(0.0, 0.7, 0.0)))
    m.merge(box(1.6, 0.1, 3.4, "steel", center=(0.0, 0.05, 0.0)))
    for z in (-1.1, -0.35, 0.35, 1.1):
        m.merge(box(1.0, 0.25, 0.6, "paint_red", center=(0.0, 1.42, z)))
    m.merge(cylinder(0.3, 0.3, 0.5, "steel", 10, "x", (0.9, 1.1, -1.3)))
    m.merge(cylinder(0.12, 0.12, 2.6, "galvanised", 8, "z", (-0.85, 1.0, 0.0)))
    m.merge(box(0.6, 0.6, 0.4, "gunmetal", center=(0.0, 0.6, 1.8)))
    return m


def switchboard():
    m = Mesh()
    m.merge(box(2.0, 2.0, 0.5, {"front": "space_console", "default": "paint_slate"}, center=(0.0, 1.0, 0.25)))
    for x in (-0.6, 0.0, 0.6):
        m.merge(box(0.4, 0.3, 0.04, "monitor", center=(x, 1.6, 0.52)))
    return m


def fish_bin():
    m = Mesh()
    m.merge(box(1.2, 0.6, 1.2, {"default": "plastic_blue", "top": "water"}, center=(0.0, 0.3, 0.0)))
    return m


def net_pile():
    m = Mesh()
    for k in range(4):
        m.merge(box(1.8 - k * 0.3, 0.18, 1.4 - k * 0.2, "rope", center=(0.0, 0.09 + k * 0.16, 0.0)).transformed(
            rot_y(k * 0.4)))
    m.merge(box(0.3, 0.3, 0.3, "paint_orange", center=(0.6, 0.5, 0.3)))
    return m


def winch():
    """A trawl winch: two drums of wire on a frame, the motor between."""
    m = Mesh()
    m.merge(box(3.0, 0.3, 1.2, "paint_slate", center=(0.0, 0.15, 0.0)))
    for x in (-0.9, 0.9):
        m.merge(cylinder(0.5, 0.5, 0.9, "paint_red", 12, "x", (x, 0.9, 0.0)))
        m.merge(cylinder(0.42, 0.42, 0.8, "cable", 12, "x", (x, 0.9, 0.0)))
    m.merge(box(0.6, 0.8, 0.8, "paint_slate", center=(0.0, 0.7, 0.0)))
    return m


def life_ring():
    """A life ring on its bracket (wall piece)."""
    m = Mesh()
    for k in range(8):
        a = k * math.pi / 4
        m.merge(box(0.12, 0.25, 0.12, "paint_orange" if k % 2 else "white_paint").transformed(
            compose(translate(math.cos(a) * 0.3, 1.3 + math.sin(a) * 0.3, 0.1), rot_z(a))))
    m.merge(box(0.1, 0.4, 0.1, "steel", center=(0.0, 1.3, 0.05)))
    return m


def liferaft():
    """A life raft canister in its cradle."""
    m = Mesh()
    m.merge(box(1.4, 0.3, 0.8, "steel", center=(0.0, 0.15, 0.0)))
    m.merge(cylinder(0.38, 0.38, 1.3, "white_paint", 10, "x", (0.0, 0.62, 0.0)))
    m.merge(cylinder(0.39, 0.39, 0.1, "paint_orange", 10, "x", (0.0, 0.62, 0.0)))
    return m


def deck_gun():
    """A naval gun mount: a shielded turret and a long barrel toward +z."""
    m = Mesh()
    m.merge(cylinder(1.3, 1.3, 0.3, "hull_grey", 12, "y", (0.0, 0.15, 0.0)))
    m.merge(box(2.0, 1.4, 2.4, "hull_grey", center=(0.0, 1.0, 0.0)).transformed(rot_y(0.0)))
    m.merge(box(1.6, 0.5, 1.2, "hull_grey", center=(0.0, 1.9, -0.3)))
    m.merge(cylinder(0.14, 0.11, 3.6, "gunmetal", 10, "z", (0.0, 1.2, 2.8)))
    m.merge(cylinder(0.2, 0.2, 0.5, "gunmetal", 10, "z", (0.0, 1.2, 1.3)))
    return m


def gun_locker():
    """Racked rifles behind a steel mesh door (wall piece)."""
    m = Mesh()
    m.merge(box(1.6, 2.0, 0.5, {"front": "gunmetal", "default": "paint_slate"}, center=(0.0, 1.0, 0.25)))
    for k in range(8):
        m.merge(box(0.06, 1.0, 0.06, "dark_wood", center=(-0.6 + k * 0.17, 0.9, 0.4)))
    m.merge(box(1.5, 1.6, 0.02, "grate_floor", center=(0.0, 1.0, 0.51)))
    return m


def sun_lounger():
    m = Mesh()
    m.merge(box(0.7, 0.3, 1.9, "white_paint", center=(0.0, 0.15, 0.0)))
    m.merge(box(0.66, 0.1, 1.3, "fabric_blue", center=(0.0, 0.35, 0.25)))
    m.merge(box(0.66, 0.1, 0.7, "fabric_blue").transformed(compose(translate(0.0, 0.55, -0.6), rot_x(0.7))))
    return m


def container():
    """A shipping container (6 m), its doors toward +z."""
    m = Mesh()
    mat = "container_blue"
    m.merge(box(2.44, 2.6, 6.06, mat, center=(0.0, 1.3, 0.0)))
    return m


def bollard():
    m = Mesh()
    for x in (-0.25, 0.25):
        m.merge(cylinder(0.12, 0.12, 0.45, "gunmetal", 8, "y", (x, 0.3, 0.0)))
    m.merge(box(0.8, 0.08, 0.35, "gunmetal", center=(0.0, 0.04, 0.0)))
    return m


def anchor():
    m = Mesh()
    m.merge(box(0.12, 1.6, 0.12, "iron", center=(0.0, 0.8, 0.0)))
    m.merge(box(0.9, 0.1, 0.1, "iron", center=(0.0, 1.5, 0.0)))
    for s in (-1, 1):
        m.merge(box(0.1, 0.6, 0.12, "iron").transformed(compose(translate(s * 0.3, 0.22, 0.0), rot_z(s * 0.8))))
    m.merge(cylinder(0.1, 0.1, 0.04, "iron", 8, "z", (0.0, 1.62, 0.0)))
    return m.transformed(translate(0.0, 0.04, 0.0))


FURNITURE = {f.__name__: f for f in (
    cannon, hammock, sea_chest, ships_wheel, capstan, chart_table, rope_coil, powder_keg, galley_stove, helm_console,
    radar_console, captain_chair, ship_bunk, mess_table, engine_block, switchboard, fish_bin, net_pile, winch,
    life_ring, liferaft, deck_gun, gun_locker, sun_lounger, container, bollard, anchor)}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    if name in FURNITURE:
        return _one(f"ship_{name}", FURNITURE[name]())
    return E.piece(name)


def piece(name):
    """A piece by name: this kit's (PIECES), or the emergency, school, mall or modern kit's."""
    return _piece(name)


# --------------------------------------------------------------------------- rooms

OLD = set(I.FURN_BUILDERS)
from .dungeon import PROPS as _DPROPS  # noqa: E402  (the dungeon's props: barrels, crates, chests...)
OLD |= set(_DPROPS)


def _use(p, *names):
    for n in names:
        if n not in OLD and (n, 0) not in p.cache:
            p.register(n, _piece(n))


_spot, _seat_at = M._spot, M._seat_at


def _along(p, name, sides, w, d, step=2.0, margin=0.4):
    _use(p, name)
    k = 0
    for s in sides:
        length = w if s in "ns" else d
        for t in range(max(int((length - margin) // step), 1)):
            if p.wall(name, s, -length / 2 + step / 2 + margin / 2 + t * step, k=k % 3):
                k += 1
    return k


def _f_hold(p, w, d, rng):
    """Cargo: barrels, crates and sacks stacked along the sides."""
    things = ["barrel", "crate", "sacks", "barrel", "crate"]
    k = 0
    for side in ("w", "e"):
        length = d
        for t in range(int((length - 1.0) // 1.3)):
            p.wall(things[(t + k) % len(things)], side, -length / 2 + 0.9 + t * 1.3, k=k % 3)
            k += 1
    for t in range(int(d // 3)):
        p.free(rng.choice(["crate", "barrel"]), (rng.uniform(-w / 5, w / 5), -d / 2 + 1.5 + t * 3.0), k=t % 3)


def _f_magazine(p, w, d, rng):
    _use(p, "powder_keg")
    for t in range(int((w - 0.6) // 0.8)):
        p.wall("powder_keg", "n", -w / 2 + 0.7 + t * 0.8, k=t % 3)
    p.free("crate", (0.0, d / 4))


def _f_cable_tier(p, w, d, rng):
    _use(p, "rope_coil", "anchor")
    p.free("rope_coil", (-w / 5, 0.0))
    p.free("rope_coil", (w / 5, -d / 5), k=1)
    p.wall("anchor", "n", 0.0)


def _f_gun_deck(p, w, d, rng):
    """Cannons run out at the ports along both sides (their muzzles through
    the hull), hammocks slung over them, sea chests between: a gangway clear
    down the middle."""
    _use(p, "cannon", "hammock", "sea_chest")
    along = d > w
    sides = ("w", "e") if along else ("n", "s")
    length, across = (d, w) if along else (w, d)
    carriage = ((-0.4, 0.0, -0.7), (0.4, 1.0, 0.7))
    for s in sides:
        sgn = 1 if s in "es" else -1
        x = sgn * (across / 2 - 0.75)
        turn = I.SIDES[s][0]
        for t in range(int((length - 1.0) // 2.4)):
            at = -length / 2 + 1.4 + t * 2.4
            p.put("cannon", (x, 0.0, at) if along else (at, 0.0, x), turn, carriage, k=t % 3)
            if abs(at) < length / 2 - 2.2:   # clear of the doors in the end bulkheads
                hang = (x, 0.0, at) if along else (at, 0.0, x)
                p.put("hammock", hang, 0.0 if along else math.pi / 2, solid=False, k=t % 3)
            if t % 2:
                p.wall("sea_chest", s, at - 1.2, k=t % 3)


def _f_gunroom(p, w, d, rng):
    _use(p, "sea_chest")
    p.group("long_table", "bench", (0.0, 0.0), 0.0 if d > w else math.pi / 2)
    p.wall("sea_chest", "n", 0.0)
    p.wall("lantern", "e", 0.0)


def _f_galley_old(p, w, d, rng):
    _use(p, "galley_stove")
    p.wall("galley_stove", "n", 0.0)
    p.wall("barrel", "w", 0.0)
    p.free("table", (0.0, d / 5))
    p.wall("sacks", "e", 0.0)


def _f_great_cabin(p, w, d, rng):
    """The captain's table, a chart table, the bunk, a sea chest."""
    _use(p, "chart_table", "sea_chest")
    p.group("long_table", "chair", (0.0, -d / 8), math.pi / 2)
    p.wall("bed", "e", -d / 4)
    p.wall("sea_chest", "w", d / 4)
    p.free("chart_table", (w / 4, d / 4))
    p.wall("cupboard", "n", -w / 4)
    p.wall("lantern", "s", w / 3)


def _f_cabin(p, w, d, rng):
    _use(p, "sea_chest")
    p.wall("bed", "n", -w / 5)
    p.wall("sea_chest", "e", 0.0)
    p.free("table", (w / 5, d / 6))
    p.free("chair", (w / 5 - 0.9, d / 6))
    p.wall("lantern", "w", 0.0)


def _f_chart_room(p, w, d, rng):
    _use(p, "chart_table", "sea_chest")
    p.free("chart_table", (0.0, 0.0))
    p.wall("bookshelf", "n", 0.0)
    p.wall("sea_chest", "e", 0.0)


def _f_fore_cabin(p, w, d, rng):
    _use(p, "rope_coil")
    p.wall("barrel", "w", 0.0)
    p.free("rope_coil", (0.0, 0.0))
    p.wall("crate", "e", 0.0)


def _f_engine_room(p, w, d, rng):
    """The engine down the middle, a switchboard, a workbench, tanks."""
    _use(p, "engine_block", "switchboard", "storage_rack", "workbench", "extinguisher")
    turn = 0.0 if d >= w else math.pi / 2
    p.free("engine_block", (0.0, 0.0), turn)
    side = "n" if d >= w else "w"
    p.wall("switchboard", side, 0.0)
    p.wall("storage_rack", "e" if d >= w else "s", d / 5)
    p.wall("workbench", "w" if d >= w else "n", -d / 5)
    p.wall("extinguisher", "e" if d >= w else "s", -d / 3)


def _f_engine_control(p, w, d, rng):
    _use(p, "switchboard", "desk", "office_chair")
    p.wall("switchboard", "n", 0.0)
    got = p.wall("desk", "e", 0.0)
    _seat_at(p, got, 0.7)


def _f_workshop(p, w, d, rng):
    _use(p, "workbench", "storage_rack", "drill_press", "tool_wall")
    p.wall("workbench", "n", 0.0)
    p.wall("storage_rack", "e", 0.0)
    p.wall("drill_press", "w", 0.0)
    p.wall("tool_wall", "s", w / 4)


def _f_cargo_hold(p, w, d, rng):
    """Steel hold: pallets of crates and drums, lashed."""
    _use(p, "storage_rack")
    for side in ("w", "e"):
        for t in range(int((d - 1.0) // 2.2)):
            p.wall("crate" if t % 2 else "barrel", side, -d / 2 + 1.3 + t * 2.2, k=t % 3)
    p.free("crate", (0.0, -d / 4))
    p.free("crate", (0.0, d / 4), k=1)


def _f_fish_hold(p, w, d, rng):
    _use(p, "fish_bin")
    for t in range(int((d - 1.0) // 1.6)):
        p.free("fish_bin", (0.0, -d / 2 + 1.2 + t * 1.6), k=t % 3)


def _f_store(p, w, d, rng):
    _use(p, "storage_rack")
    p.wall("storage_rack", "n", 0.0)
    if d > 2.5:
        p.wall("storage_rack", "e", 0.0, k=1)
    p.free("crate", (0.0, d / 5))


def _f_mess(p, w, d, rng):
    _use(p, "mess_table", "wall_tv", "water_cooler")
    turn = 0.0 if d >= w else math.pi / 2
    n = max(1, int((max(w, d) - 1.0) // 2.6))
    for t in range(n):
        at = -max(w, d) / 2 + 1.6 + t * 2.6
        got = p.free("mess_table", (0.0, at) if d >= w else (at, 0.0), turn, k=t % 3)
        if got:
            (x, _, z), _ = got
            for s in (-1, 1):
                ox, oz = (s * 0.75, 0.0) if d >= w else (0.0, s * 0.75)
                _spot(p, "seats", x + ox, z + oz, turn + (math.pi / 2 if s < 0 else -math.pi / 2))
    p.wall("wall_tv", "n" if d >= w else "w", 0.0)
    p.wall("water_cooler", "e" if d >= w else "s", 0.0)


def _f_galley(p, w, d, rng):
    _use(p, "kitchen_run", "fridge")
    p.wall("kitchen_run", "n", 0.0)
    p.wall("fridge", "e", 0.0)
    if w > 3.5:
        p.wall("kitchen_run", "w", 0.0, k=1)


def _f_crew_cabin(p, w, d, rng):
    _use(p, "ship_bunk", "wardrobe", "desk", "chair", "life_ring")
    side = "n" if w >= d else "w"
    p.wall("ship_bunk", side, 0.0)
    p.wall("wardrobe", "e" if w >= d else "s", 0.0)
    got = p.wall("desk", "w" if w >= d else "n", 0.0)
    _seat_at(p, got, 0.7)
    p.spots["beds"].append([0.0, 0.5, 0.0, 0.0])


def _f_officer_cabin(p, w, d, rng):
    _use(p, "bed_single", "wardrobe", "desk", "office_chair", "armchair")
    p.wall("bed_single", "n", -w / 5)
    p.wall("wardrobe", "e", 0.0)
    got = p.wall("desk", "w", 0.0)
    _seat_at(p, got, 0.7)
    p.free("armchair", (w / 5, d / 5))


def _f_bridge(p, w, d, rng):
    """The helm console across the far wall from the door, the captain's
    chair behind it, a radar console and the chart table to one side."""
    _use(p, "helm_console", "captain_chair", "radar_console", "chart_table")
    got = p.wall("helm_console", "n", 0.0)
    if got:
        (x, _, z), turn = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z + 1.2, 3), round(turn + math.pi, 4)]
    p.free("captain_chair", (0.0, -d / 2 + 2.0), math.pi)
    p.wall("radar_console", "e", 0.0)
    p.free("chart_table", (-w / 4, d / 6))


def _f_wheelhouse(p, w, d, rng):
    _use(p, "helm_console", "captain_chair")
    p.wall("helm_console", "n", 0.0)
    p.free("captain_chair", (0.0, -d / 2 + 1.9), math.pi)


def _f_laundry(p, w, d, rng):
    _use(p, "washing_machine")
    p.wall("washing_machine", "n", -0.4)
    p.wall("washing_machine", "n", 0.4, k=1)


def _f_gym(p, w, d, rng):
    _use(p, "weight_bench", "treadmill")
    p.free("weight_bench", (-w / 5, 0.0))
    p.free("treadmill", (w / 5, 0.0))


def _f_saloon(p, w, d, rng):
    _use(p, "sofa_3", "coffee_table", "armchair", "tv_unit", "rug", "plant")
    p.wall("sofa_3", "w", 0.0)
    p.free("coffee_table", (0.0, 0.0))
    p.free("armchair", (w / 4, -d / 6), -math.pi / 2)
    p.wall("tv_unit", "e", 0.0)
    p.wall("plant", "n", w / 3)


def _f_dining(p, w, d, rng):
    _use(p, "dining_table", "dining_chair")
    p.group("dining_table", "dining_chair", (0.0, 0.0), 0.0 if d >= w else math.pi / 2)


def _f_guest_cabin(p, w, d, rng):
    _use(p, "bed_double", "nightstand", "wardrobe")
    p.wall("bed_double", "n", 0.0)
    p.wall("nightstand", "n", w / 2 - 0.5)
    p.wall("wardrobe", "e", 0.0)


def _f_master_cabin(p, w, d, rng):
    _use(p, "bed_double", "nightstand", "wardrobe", "sofa_2", "rug")
    p.wall("bed_double", "n", 0.0)
    p.wall("nightstand", "n", -w / 2 + 0.5)
    p.wall("nightstand", "n", w / 2 - 0.5, k=1)
    p.wall("wardrobe", "e", 0.0)
    p.wall("sofa_2", "w", 0.0)


def _f_sky_lounge(p, w, d, rng):
    _use(p, "sofa_3", "coffee_table", "bar_counter")
    p.wall("sofa_3", "w", 0.0)
    p.free("coffee_table", (0.0, 0.0))
    p.wall("bar_counter", "e", 0.0)


def _f_operations(p, w, d, rng):
    _use(p, "desk", "office_chair", "radar_console", "switchboard")
    for k, side in enumerate(("w", "e")):
        got = p.wall("desk", side, 0.0, k=k)
        _seat_at(p, got, 0.7)
    p.wall("radar_console", "n", 0.0)
    p.wall("switchboard", "s", w / 4)


def _f_wardroom(p, w, d, rng):
    _use(p, "dining_table", "dining_chair", "sofa_2")
    p.group("dining_table", "dining_chair", (0.0, -d / 8), 0.0 if d >= w else math.pi / 2)
    p.wall("sofa_2", "e", 0.0)


def _f_berth(p, w, d, rng):
    _use(p, "ship_bunk", "lockers")
    p.wall("ship_bunk", "n", -w / 4)
    p.wall("ship_bunk", "n", w / 4, k=1)
    p.wall("lockers", "e", 0.0)


def _f_armory(p, w, d, rng):
    _use(p, "gun_locker", "crate")
    p.wall("gun_locker", "n", 0.0)
    p.wall("gun_locker", "e", 0.0, k=1)
    p.free("crate", (0.0, d / 5))


def _f_radio_room(p, w, d, rng):
    _use(p, "switchboard", "desk", "office_chair")
    p.wall("switchboard", "n", 0.0)
    got = p.wall("desk", "e", 0.0)
    _seat_at(p, got, 0.7)


def _f_bosun_store(p, w, d, rng):
    _use(p, "rope_coil", "storage_rack")
    p.free("rope_coil", (0.0, 0.0))
    p.wall("storage_rack", "n", 0.0)


FILLS = {"hold": _f_hold, "magazine": _f_magazine, "cable_tier": _f_cable_tier, "gun_deck": _f_gun_deck,
         "gunroom": _f_gunroom, "great_cabin": _f_great_cabin, "cabin": _f_cabin, "chart_room": _f_chart_room,
         "fore_cabin": _f_fore_cabin, "officer_cabin": _f_officer_cabin, "engine_room": _f_engine_room,
         "engine_control": _f_engine_control, "workshop": _f_workshop, "fish_hold": _f_fish_hold, "store": _f_store,
         "mess": _f_mess, "galley": _f_galley, "crew_cabin": _f_crew_cabin, "bridge": _f_bridge,
         "wheelhouse": _f_wheelhouse, "laundry": _f_laundry, "gym": _f_gym, "saloon": _f_saloon,
         "dining": _f_dining, "guest_cabin": _f_guest_cabin, "master_cabin": _f_master_cabin,
         "sky_lounge": _f_sky_lounge, "operations": _f_operations, "wardroom": _f_wardroom, "berth": _f_berth,
         "armory": _f_armory, "radio_room": _f_radio_room, "bosun_store": _f_bosun_store}
OLD_FILLS = dict(FILLS, galley=_f_galley_old, officer_cabin=_f_cabin)


# --------------------------------------------------------------------------- styles

LOOKS = {   # outside walls, inside walls, floors (default, open deck, holds), hull above and below the water
    "cog": dict(outer="hull_planks", inner="planks", floor="planks", deck="planks", hold="planks",
                hull="hull_planks", bottom="hull_planks", boot="dark_wood", bulwark="hull_planks", rail="oak"),
    "galleon": dict(outer="hull_planks", inner="planks", floor="planks", deck="planks", hold="planks",
                    hull="hull_planks", bottom="antifoul", boot="dark_wood", bulwark="hull_planks", rail="oak"),
    "trawler": dict(outer="white_paint", inner="paint_cream", floor="tile_dark", deck="deck_green",
                    hold="tread_plate", hull="hull_navy", bottom="antifoul", boot="white_paint",
                    bulwark="hull_navy", rail="white_paint"),
    "freighter": dict(outer="white_paint", inner="paint_cream", floor="tile_dark", deck="deck_green",
                      hold="tread_plate", hull="hull_black", bottom="antifoul", boot="white_paint",
                      bulwark="hull_black", rail="white_paint"),
    "yacht": dict(outer="hull_white", inner="wood_veneer", floor="carpet_grey", deck="deck_teak", hold="tread_plate",
                  hull="hull_white", bottom="hull_navy", boot="hull_navy", bulwark="hull_white", rail="chrome"),
    "patrol": dict(outer="hull_grey", inner="paint_slate", floor="tile_dark", deck="deck_green", hold="tread_plate",
                   hull="hull_grey", bottom="antifoul", boot="hull_black", bulwark="hull_grey", rail="hull_grey"),
}
SERVICE = {"engine_room": "galvanised", "engine_control": "paint_slate", "workshop": "galvanised",
           "hold": "galvanised", "fish_hold": "galvanised", "store": "galvanised", "bosun_store": "galvanised",
           "stairwell": "paint_slate", "galley": "kitchen_tile", "laundry": "bath_tile", "corridor": None}
SERVICE_FLOOR = {"engine_room": "tread_plate", "engine_control": "tile_dark", "workshop": "tread_plate",
                 "store": "tread_plate", "bosun_store": "tread_plate", "galley": "kitchen_tile",
                 "laundry": "floor_tile", "stairwell": "tread_plate", "corridor": "tile_dark",
                 "crew_cabin": "carpet_grey", "officer_cabin": "carpet_grey", "guest_cabin": "carpet_grey",
                 "master_cabin": "carpet_grey", "bridge": "tile_dark", "wheelhouse": "tile_dark",
                 "saloon": "carpet_grey", "sky_lounge": "carpet_grey", "dining": "laminate", "mess": "laminate",
                 "gym": "tile_dark"}


def style_for(kind="cog", seed=0):
    """The walkable builder's style for a ship: planks and oak in the old
    ships; painted steel, tread plate and tiled decks in the modern ones;
    veneer and teak on the yacht."""
    lk = LOOKS[kind]
    old = kind in ("cog", "galleon")
    inner_by = {"deck": lk["outer"]}
    floor = {"default": lk["floor"], "deck": lk["deck"], "hold": lk["hold"], "fish_hold": lk["hold"],
             "magazine": lk["hold"], "cable_tier": lk["hold"]}
    if not old:
        for k, v in SERVICE.items():
            if v:
                inner_by[k] = v
        floor.update(SERVICE_FLOOR)
    st = dict(M.BASE)
    st.update(
        layout=LAYOUT, wall_fn=ship_wall, faces=FACES, fills=dict(OLD_FILLS if old else FILLS), inner=lk["inner"],
        inner_by=inner_by, floor=floor, frame="dark_wood" if old else "steel",
        slab_edge="dark_wood" if old else "steel",
        rail=lk["rail"], rail_top="dark_wood" if old else lk["rail"], tread="planks" if old else "tread_plate",
        post="oak" if old else "steel", lamp="lamp_white", ceiling="beamed" if old else "plaster",
        ceiling_mat="planks" if old else "ceiling_tile",
        ceiling_by={k: "galvanised" for k in SERVICE} if not old else {},
        light=None if old else "panels", light_by={"stairwell": None, "corridor": "strips"},
        glass="glass", two_faced=True, open_posts=False, hull=True, parapet="rail",
        window_below="porthole", window_kind="window", roof_slab="planks" if old else lk["deck"])
    if not old:
        st["straight_fn"] = _flight
    st["outer"] = [[lk["outer"]] for _ in range(12)]
    st["below"] = lk["inner"]
    st["looks"] = lk
    return st


# --------------------------------------------------------------------------- the hull

def _stations(h, extra=()):
    """z of the hull's stations: every half metre, more toward the bow, and
    the edges of openings."""
    L = h["L"]
    zs = {round(-L / 2 + k * 0.5, 4) for k in range(int(L / 0.5) + 1)} | {round(L / 2, 4)}
    for k in range(1, 9):
        zs.add(round(L / 2 - L * h.get("bow", 0.2) * (k / 9) ** 2, 4))
    zs |= {round(z, 4) for z in extra if -L / 2 < z < L / 2}
    return sorted(zs)


def _levels(h, z):
    """(y, band) up one side of a sea hull's section at z, keel to bulwark
    top; the same number of levels at every z."""
    k = SP.keel(h, z)
    w = max(-h["draft"], k + 0.05)
    b = min(w + 0.35, -0.05)
    out = [(k, "bottom")]
    for u in (0.25, 0.5, 0.75):
        out.append((k + (w - k) * u, "bottom"))
    out.append((w, "boot"))
    out.append((b, "hull"))
    for u in (0.33, 0.66):
        out.append((b + (0.0 - b) * u, "hull"))
    out.append((0.0, "bulwark"))
    out.append((SP.sheer(h, z), "top"))
    return out


def sea_hull(h, looks, gaps=(), ports=()):
    """The hull of a sea ship (procibattle.shipplan.half_width skinned): the
    bottom in antifouling, a boot-top stripe, the topsides, the bulwark (its
    inside face and a cap), the transom; `gaps` (side, z0, z1) open the
    bulwark (a gangway); `ports` (side, y, z) paint portholes on.
    Returns (below the deck, the bulwark above it inside and out) meshes."""
    zs = _stations(h, [z for g in gaps for z in g[1:3]])
    out, bul = Mesh(), Mesh()
    mats = {"bottom": looks["bottom"], "boot": looks["boot"], "hull": looks["hull"], "bulwark": looks["bulwark"]}
    secs = []
    for z in zs:
        lv = _levels(h, z)
        secs.append([(SP.half_width(h, z, y), y, band) for y, band in lv])

    def gap(side, za, zb):
        return any(g[0] == side and za >= g[1] - 1e-6 and zb <= g[2] + 1e-6 for g in gaps)

    with uv_density(2.0):
        for a in range(len(zs) - 1):
            za, zb = zs[a], zs[a + 1]
            sa, sb = secs[a], secs[a + 1]
            for i in range(len(sa) - 1):
                band = sa[i][2]
                mat = mats.get(band, looks["hull"])
                for sgn, side in ((1, "e"), (-1, "w")):
                    if band == "bulwark" and gap(side, za, zb):
                        continue
                    pts = [(sgn * sa[i][0], sa[i][1], za), (sgn * sb[i][0], sb[i][1], zb),
                           (sgn * sb[i + 1][0], sb[i + 1][1], zb), (sgn * sa[i + 1][0], sa[i + 1][1], za)]
                    inside = (0.0, (sa[i][1] + sa[i + 1][1]) / 2, (za + zb) / 2)
                    (bul if band == "bulwark" else out).poly(pts, mat, outward=inside)
            # the bulwark's inside face and its cap
            for sgn, side in ((1, "e"), (-1, "w")):
                if gap(side, za, zb):
                    continue
                xa0, xb0 = sa[-2][0] - BT, sb[-2][0] - BT
                xa1, xb1 = sa[-1][0] - BT, sb[-1][0] - BT
                if xa0 <= 0.05 and xb0 <= 0.05:
                    continue
                ya, yb = sa[-1][1], sb[-1][1]
                pts = [(sgn * max(xa0, 0), 0.0, za), (sgn * max(xb0, 0), 0.0, zb), (sgn * max(xb1, 0), yb, zb),
                       (sgn * max(xa1, 0), ya, za)]
                bul.poly(pts, looks["bulwark"], outward=(sgn * 50.0, 0.5, (za + zb) / 2))
                cap = [(sgn * max(xa1, 0), ya, za), (sgn * sa[-1][0], ya, za), (sgn * sb[-1][0], yb, zb),
                       (sgn * max(xb1, 0), yb, zb)]
                bul.poly(cap, looks["rail"] if looks["rail"] != "chrome" else "white_paint",
                         outward=(sgn * sa[-1][0] * 0.5, -5.0, (za + zb) / 2))
        # the transom
        s0 = secs[0]
        if s0[-1][0] > 0.05:
            ring = [(x, y) for x, y, _ in s0] + [(-x, y) for x, y, _ in reversed(s0)]
            pts = [(x, y, zs[0]) for x, y in ring]
            out.poly(pts, looks["hull"], outward=(0.0, -1.0, zs[0] + 5.0))
    with uv_density(0.7):
        for side, y, z in ports:
            sgn = 1 if side == "e" else -1
            x = SP.half_width(h, z, y) + 0.015
            x1 = SP.half_width(h, z, y + 0.5) + 0.015
            pts = [(sgn * x, y, z - 0.25), (sgn * x, y, z + 0.25), (sgn * x1, y + 0.5, z + 0.25),
                   (sgn * x1, y + 0.5, z - 0.25)]
            uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
            if sgn < 0:
                pts, uvs = pts[::-1], uvs[::-1]
            out.poly(pts, "porthole", uvs=uvs)
    return out, bul


def deck_margins(p, h, mat):
    """The main deck outside the plan's cells, out to the bulwark: strips
    along each row, so it meets the cells' floors exactly."""
    m = Mesh()
    f = p.base
    with uv_density(2.0):
        for j in range(p.rows):
            za, zb = p.z(j) - C / 2, p.z(j) + C / 2
            cells = [i for i in range(p.cols) if p.room_at(f, (i, j)) is not None]
            xa = p.x(min(cells)) - C / 2 if cells else 0.0
            xb = p.x(max(cells)) + C / 2 if cells else 0.0
            steps = 4
            for k in range(steps):
                z0 = za + (zb - za) * k / steps
                z1 = za + (zb - za) * (k + 1) / steps
                w0 = max(SP.half_width(h, z0, 0.0) - BT, 0.0)
                w1 = max(SP.half_width(h, z1, 0.0) - BT, 0.0)
                if w0 <= 0 and w1 <= 0:
                    continue
                for sgn, edge in ((1, xb), (-1, xa)):
                    e = abs(edge)
                    if w0 <= e + 1e-6 and w1 <= e + 1e-6:
                        continue
                    pts = [(sgn * e, 0.0, z0), (sgn * max(w0, e), 0.0, z0), (sgn * max(w1, e), 0.0, z1),
                           (sgn * e, 0.0, z1)]
                    m.poly(pts, mat, outward=(0.0, -1.0, (z0 + z1) / 2))
    return m


# --------------------------------------------------------------------------- rigging and gear

def _spar(a, b, r, mat="oak", sides=6):
    """A round spar from point a to point b."""
    ax, ay, az = a
    bx, by, bz = b
    ln = math.dist(a, b)
    m = cylinder(r, r * 0.8, ln, mat, sides, "y", (0.0, ln / 2, 0.0))
    yaw = math.atan2(bx - ax, bz - az)
    pitch = math.acos(max(-1.0, min(1.0, (by - ay) / max(ln, 1e-9))))
    return m.transformed(compose(translate(ax, ay, az), rot_y(yaw), rot_x(pitch)))


def _sail(m, cx, y0, y1, width, z, belly=0.5, mat="sailcloth"):
    """A square sail hanging from a yard: a 3 x 3 grid bellied toward +z."""
    rows, cols = 3, 4
    pts = [[(cx - width / 2 + width * c / cols, y1 - (y1 - y0) * r / rows,
             z + belly * math.sin(math.pi * c / cols) * math.sin(math.pi * (r + 0.4) / (rows + 0.4)))
            for c in range(cols + 1)] for r in range(rows + 1)]
    for r in range(rows):
        for c in range(cols):
            q = [pts[r][c], pts[r][c + 1], pts[r + 1][c + 1], pts[r + 1][c]]
            uv = [(c / cols, r / rows), ((c + 1) / cols, r / rows), ((c + 1) / cols, (r + 1) / rows),
                  (c / cols, (r + 1) / rows)]
            m.poly(q, mat, uvs=uv)
            m.poly(q[::-1], mat, uvs=uv[::-1])


def rig(p, h, kind, rng):
    """Masts, yards, square sails, shrouds and stays, a bowsprit; returns
    (mesh, masts as [x, y_foot, z, height])."""
    m = Mesh()
    masts = []
    L = h["L"]
    lowest = p.floors[0]["y"]
    for k, t in enumerate(p.meta["masts"]):
        z = -L / 2 + t * L
        height = (L * (0.95 if kind == "cog" else 0.78)) * (1.0 if k == 1 or len(p.meta["masts"]) == 1 else 0.82)
        r = 0.18 + L * 0.004
        m.merge(cylinder(r, r * 0.6, height - lowest, "oak", 8, "y", (0.0, lowest + (height - lowest) / 2, z)))
        masts.append([0.0, round(lowest, 3), round(z, 3), round(height, 3)])
        beam = h["B"] * (1.25 if kind == "cog" else 1.05)
        yards = [height * 0.88] if kind == "cog" else [height * 0.52, height * 0.74, height * 0.92]
        tops = [height * 0.45] if kind == "cog" else [height * 0.5, height * 0.72]
        if kind != "cog":
            for ty in tops[:1]:
                m.merge(cylinder(1.1, 1.1, 0.12, "planks", 10, "y", (0.0, ty, z)))   # the top
        for n, yy in enumerate(yards):
            w = beam * (1.0 - n * 0.22)
            m.merge(_spar((-w / 2, yy, z + 0.2), (w / 2, yy, z + 0.2), 0.12, "oak"))
            bottom = (yards[n - 1] + 0.4) if n else (2.6 if kind == "cog" else height * 0.32)
            if n == 0 and kind != "cog":
                bottom = max(bottom, 4.0)
            _sail(m, 0.0, bottom, yy - 0.1, w * 0.92, z + 0.3, belly=0.5 + 0.1 * w / 6)
        # shrouds to the sides, a little aft, from the rail of the highest deck there
        for sgn in (-1, 1):
            hw = SP.half_width(h, z - 1.0, 0.5)
            for dz in (-1.6, -0.6, 0.4):
                foot = max(SP.sheer(h, z) * 0.6, _deck_top(p, z + dz) + 1.0)
                m.merge(_spar((sgn * hw, foot, z + dz), (0.0, height * 0.7, z), 0.025, "rope", 4))
    # stays and the bowsprit
    if p.meta["masts"]:
        fore_z = -L / 2 + p.meta["masts"][-1] * L
        bow = (0.0, SP.sheer(h, L / 2 - 0.2), L / 2 - 0.2)
        tip = (0.0, bow[1] + L * 0.12, L / 2 + L * 0.22)
        m.merge(_spar(bow, tip, 0.16, "oak"))
        m.merge(_spar(tip, (0.0, masts[-1][3] * 0.8, fore_z), 0.03, "rope", 4))
        for a, b in zip(masts, masts[1:]):
            m.merge(_spar((0.0, a[3] * 0.9, a[2]), (0.0, b[3] * 0.6, b[2]), 0.03, "rope", 4))
    return m, masts


def _deck_top(p, z):
    """The floor of the highest storey with a room in the row at z."""
    j = min(max(int((z + p.rows * C / 2) // C), 0), p.rows - 1)
    tops = [p.floors[f]["y"] for f in range(len(p.floors))
            if any(p.room_at(f, (i, j)) is not None for i in range(p.cols))]
    return max(tops) if tops else 0.0


def _deck_cells(p, f, avoid=()):
    """Open deck cells on storey f, clear of the links, the way aboard and `avoid`."""
    bad = p.reserved(f) | set(avoid)
    for d in p.doors:
        if d["floor"] == f:
            bad.add(tuple(d["cell"]))
            bad.add(p.neighbour(tuple(d["cell"]), d["side"]))
    out = []
    for r in p.rooms_on(f):
        if r.kind in P.DECKS:
            out += [c for c in r.cells if c not in bad]
    return out


def _mast_cells(p, h):
    out = set()
    for t in p.meta["masts"]:
        z = -h["L"] / 2 + t * h["L"]
        j = int((z + p.rows * C / 2) // C)
        out |= {((p.cols - 1) // 2, j)}
    return out


def deck_gear(m, p, h, kind, rng, st):
    """What stands on the open decks: capstans, the wheel, cannons by the
    rails, winches and a gantry, containers and cranes, a gun, a boat, life
    rafts, lights; returns a list of [name, x, y, z, turn]."""
    placed = []
    f = p.base
    masts = _mast_cells(p, h)
    free = [c for c in _deck_cells(p, f) if c not in masts]
    used = set()

    def pieces(cells):
        left, n = set(cells), 0
        while left:
            n += 1
            todo = [left.pop()]
            while todo:
                c = todo.pop()
                for sd in P.SIDES:
                    nb = p.neighbour(c, sd)
                    if nb in left:
                        left.remove(nb)
                        todo.append(nb)
        return n

    def whole(fl, cell):
        """Would the open deck stay in as many pieces with `cell` taken?"""
        cells = {c for r in p.rooms_on(fl) if r.kind in P.DECKS for c in r.cells} - p.holes(fl) - \
            {c for g, c in used if g == fl} - (masts if fl == f else set())
        return cell not in cells or pieces(cells - {cell}) <= pieces(cells)

    def put(name, cell, turn=0.0, dy=0.0, fl=f, dx=0.0, dz=0.0):
        if not whole(fl, cell):
            return False
        x, y, z = p.centre(fl, cell)
        asm.place(m, _piece(name), (x + dx, y + dy, z + dz), turn, p.prefix(fl) + f"gear_{name}_{len(placed)}")
        placed.append([name, round(x + dx, 3), round(y + dy, 3), round(z + dz, 3), round(turn, 4)])
        used.add((fl, cell))
        return True

    def pick(cells, key):
        cells = [c for c in cells if (f, c) not in used and whole(f, c)]
        return min(cells, key=key) if cells else None

    mid = (p.cols - 1) / 2
    gear = p.meta["gear"]
    if "capstan" in gear:
        c = pick(free, lambda c: abs(c[0] - mid) + abs(c[1] - p.rows * 0.3))
        if c:
            put("capstan", c)
    if "wheel" in gear:
        near = {p.neighbour(c, sd) for c in p.reserved(f + 1) for sd in P.SIDES} | p.reserved(f + 1)
        top = [c for c in _deck_cells(p, f + 1) if c not in masts and c not in near]
        if top:
            c = min(top, key=lambda c: abs(c[0] - mid) + c[1] * 0.5)
            put("ships_wheel", c, 0.0, fl=f + 1)
    if kind in ("cog", "galleon"):
        for k, c in enumerate(sorted(free, key=lambda c: (c[1], c[0]))):
            span = SP.row_span({cc for cc in free}, c[1])
            if span and c[0] in (span[0], span[1] - 1) and k % 3 == 0 and kind == "galleon":
                side = "e" if c[0] > mid else "w"
                put("cannon", c, -math.pi / 2 if side == "e" else math.pi / 2)
        for c in rng.sample(free, min(len(free), 4)):
            if (f, c) not in used:
                put("rope_coil", c)
    if "winch" in gear:
        c = pick(free, lambda c: abs(c[0] - mid) + abs(c[1] - 2))
        if c:
            put("winch", c)
    if "nets" in gear:
        c = pick(free, lambda c: abs(c[0] - mid) + c[1])
        if c:
            put("net_pile", c)
    if "gantry" in gear:
        g = Mesh()
        z = p.z(0) - C / 2 + 0.6
        w = SP.half_width(h, z, 0.0) - 0.5
        for s in (-1, 1):
            g.merge(_spar((s * w, 0.0, z), (s * w * 0.6, 6.0, z - 0.8), 0.2, "paint_orange", 6))
        g.merge(box(w * 1.3, 0.4, 0.4, "paint_orange", center=(0.0, 6.0, z - 0.8)))
        m.add(p.prefix(f) + "gantry", g)
    if "deck_gun" in gear:
        fore = [c for c in free if c[1] > p.rows * 0.66]
        c = pick(fore, lambda c: abs(c[0] - mid) + abs(c[1] - p.rows * 0.75))
        if c:
            put("deck_gun", c)
    if "containers" in gear:
        rows = sorted({c[1] for c in free})
        hold_rows = [j for j in rows if 7 < j < p.rows - 3]
        z0 = p.z(hold_rows[0]) - C / 2 if hold_rows else 0.0
        z1 = p.z(hold_rows[-1]) + C / 2 if hold_rows else 0.0
        bays = int((z1 - z0) // 6.4)
        span = SP.row_span(set(free), hold_rows[len(hold_rows) // 2]) if hold_rows else None
        cranes = {bays // 3, (2 * bays) // 3} if "cranes" in gear and bays >= 4 else set()
        if span:
            width = (span[1] - span[0]) * C - 2 * C   # a walkway each side
            across = max(int(width // 2.5), 1)
            mats = ["container_blue", "container_red", "container_green"]
            box_m, cr = Mesh(), Mesh()
            for b in range(bays):
                zc = z0 + 3.2 + b * 6.4
                box_m.merge(box(across * 2.5 + 0.4, 0.3, 6.2, "deck_green", center=(0.0, 0.15, zc)))  # hatch
                if b in cranes:   # a deck crane between the stacks, its jib swung out over the side
                    sgn = 1 if len(cr.tris) else -1
                    cr.merge(cylinder(0.8, 0.7, 9.0, "paint_yellow", 10, "y", (0.0, 4.8, zc)))
                    cr.merge(box(2.0, 2.0, 2.4, "paint_yellow", center=(0.0, 10.0, zc)))
                    cr.merge(_spar((0.0, 9.6, zc), (sgn * (h["B"] / 2 + 3.0), 15.0, zc + 4.0), 0.35,
                                   "paint_yellow", 6))
                    asm.box_collider(m, p.prefix(f) + "cranes", (-0.8, 0.0, zc - 0.8), (0.8, 9.3, zc + 0.8))
                    asm.box_collider(m, p.prefix(f) + "containers", (-across * 1.25 - 0.2, 0.0, zc - 3.1),
                                     (across * 1.25 + 0.2, 0.3, zc + 3.1))
                    continue
                for a in range(across):
                    xc = (a - (across - 1) / 2) * 2.5
                    tiers = 1 + int(rng.random() * 3)
                    for t in range(tiers):
                        box_m.merge(box(2.44, 2.6, 6.06, mats[int(rng.random() * 3)],
                                        center=(xc, 0.3 + 1.3 + t * 2.6, zc)))
                asm.box_collider(m, p.prefix(f) + "containers", (-across * 1.25 - 0.2, 0.0, zc - 3.1),
                                 (across * 1.25 + 0.2, 0.3 + 2.6 * 3, zc + 3.1))
            m.add(p.prefix(f) + "containers", box_m)
            if cr.tris:
                m.add(p.prefix(f) + "cranes", cr)
    if "rib" in gear or "tender" in gear:
        aft = [c for c in free if c[1] <= 2]
        c = pick(aft, lambda c: abs(c[0] - mid) + c[1])
        if c:
            x, y, z = p.centre(f, c)
            asm.place(m, boat("speedboat" if "tender" in gear else "lifeboat", 0), (x, 0.4, z), 0.0,
                      p.prefix(f) + "gear_boat")
            placed.append(["boat", x, 0.4, z, 0.0])
            used.add((f, c))
    if "loungers" in gear:
        fl = len(p.floors) - 1
        n = 0
        for c in _deck_cells(p, fl):
            if n < 4 and put("sun_lounger", c, 0.0, fl=fl):
                n += 1
    if kind not in ("cog", "galleon"):
        for k, c in enumerate(sorted(free, key=lambda c: -c[1])[:2]):
            if (f, c) not in used:
                put("liferaft" if k == 0 else "bollard", c, math.pi / 2)
    return placed


def superstructure(m, p, h, kind, st, rng):
    """On top: a radar mast, a funnel, navigation lights."""
    top = len(p.floors) - 1
    y = p.floors[top]["y"]
    near = {p.neighbour(c, sd) for c in p.reserved(top) for sd in P.SIDES} | p.reserved(top)
    cells = [c for c in _deck_cells(p, top) if c not in near]
    if not cells or kind in ("cog", "galleon"):
        return
    mid = (p.cols - 1) / 2
    c = min(cells, key=lambda c: abs(c[0] - mid) - c[1] * 0.3)
    x, _, z = p.centre(top, c)
    g = Mesh()
    if kind != "yacht":
        g.merge(cylinder(0.12, 0.08, 6.0, "white_paint" if kind != "patrol" else "hull_grey", 6, "y", (x, y + 3.0, z)))
        g.merge(box(2.2, 0.08, 0.08, "steel", center=(x, y + 4.8, z)))
        g.merge(box(1.8, 0.15, 0.3, "gunmetal", center=(x, y + 5.6, z)))       # radar bar
        g.merge(box(0.12, 0.12, 0.12, "lamp_white", center=(x, y + 6.1, z)))
    else:   # a radar arch
        for s in (-1, 1):
            g.merge(box(0.3, 2.2, 1.2, "hull_white", center=(x + s * 2.6, y + 1.1, z)))
        g.merge(box(5.6, 0.4, 1.2, "hull_white", center=(x, y + 2.3, z)))
        g.merge(box(1.2, 0.12, 0.3, "gunmetal", center=(x, y + 2.6, z)))
    if kind in ("freighter", "trawler", "patrol"):
        aft = min(cells, key=lambda c: c[1] + abs(c[0] - mid) * 0.2)
        fx, _, fz = p.centre(top, aft)
        colour = "paint_red" if kind != "patrol" else "hull_grey"
        g.merge(box(2.2, 3.4, 2.6, {"default": colour, "top": "gunmetal"}, center=(fx, y + 1.7, fz)))
        g.merge(box(2.24, 0.5, 2.64, "hull_black", center=(fx, y + 3.2, fz)))
        asm.box_collider(m, p.prefix(top) + "radar_mast", (fx - 1.1, y, fz - 1.3), (fx + 1.1, y + 3.4, fz + 1.3))
    m.add(p.prefix(top) + "radar_mast", g)
    lights = Mesh()
    ys = 0.4 + p.floors[p.base + 1]["y"] if len(p.floors) > p.base + 1 else 1.0
    zl = p.z(max(cc[1] for cc in cells)) + C / 2
    for s, mat in ((-1, "lamp_red"), (1, "lamp_green")):
        lights.merge(box(0.15, 0.15, 0.25, mat, center=(s * (SP.half_width(h, zl, 0.0) * 0.5 + 1.0), ys + 1.0, zl)))
    m.add(p.prefix(top) + "nav_lights", lights)


# --------------------------------------------------------------------------- the ships

@functools.lru_cache(maxsize=8)
def ship_plan(variant="cog", seed=0):
    return SP.generate(variant, seed, space=False)


def _ports(p, h, rng):
    """Portholes on the hull outside the cabins below the main deck."""
    out = []
    for f, c, side in p.windows:
        if f >= p.base:
            continue
        if side not in ("e", "w"):
            continue
        y = p.floors[f]["y"] + 1.25
        if y < -h["draft"] + 0.2:
            continue
        out.append((side, y, p.z(c[1])))
    return out


def _sink_caps(m, p):
    """Lower the tops of the walls under each deck by a centimetre, out of
    the deck's way (the two would fight where the deck covers them)."""
    for f in range(len(p.floors) - 1):
        top = p.floors[f + 1]["y"]
        part = m.parts.get(p.prefix(f) + "walls")
        if part is None:
            continue
        oy = part.offset[1]
        part.mesh.tris = [tuple((v[0], v[1] - 0.01, v[2]) for v in t[:3]) + t[3:]
                          if all(abs(v[1] + oy - top) < 1e-4 for v in t[:3]) else t for t in part.mesh.tris]


def ship(variant="cog", seed=0, furnished=True, sails=True):
    """A walkable ship (see the module docstring)."""
    p = ship_plan(variant, seed)
    h = p.meta["hull"]
    st = style_for(variant, seed)
    rng = H.rng_for("ship", variant, seed)
    st["bare_decks"] = {p.base}
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_ship_{variant}_{seed}")
    _sink_caps(m, p)
    lk = st["looks"]
    entry = next(d for d in p.doors if d["rooms"][1] is None)
    ez = p.z(entry["cell"][1])
    gaps = [(entry["side"], ez - 0.9, ez + 0.9)]
    hull, bulwark = sea_hull(h, lk, gaps, _ports(p, h, rng))
    m.add("hull", hull)
    m.add(p.prefix(p.base) + "bulwark", bulwark)
    m.add(p.prefix(p.base) + "deck", deck_margins(p, h, st["floor"]["deck"]))
    for j in range(p.rows):
        z = p.z(j)
        w = SP.half_width(h, z, 0.0)
        if w > 0.3:
            asm.box_collider(m, p.prefix(p.base) + "deck", (-w, -0.12, z - C / 2), (w, 0.0, z + C / 2))
            top = SP.sheer(h, z)
            for s in (-1, 1):
                if not any(g[0] == ("e" if s > 0 else "w") and g[1] <= z <= g[2] for g in gaps):
                    asm.box_collider(m, p.prefix(p.base) + "bulwark", (min(s * w, s * (w - BT)), 0.0, z - C / 2),
                                     (max(s * w, s * (w - BT)), top, z + C / 2))
    masts = []
    if variant in ("cog", "galleon"):
        rg, masts = rig(p, h, variant, rng)
        if not sails:
            rg.tris = [t for t in rg.tris if t[6] != "sailcloth"]
        m.add(p.prefix(p.base) + "rigging", rg)
    gear = deck_gear(m, p, h, variant, rng, st)
    superstructure(m, p, h, variant, st, rng)
    # the name on the stern
    zt = -h["L"] / 2 - 0.02
    band = rng.randrange(4)
    yb = min(SP.sheer(h, -h["L"] / 2) * 0.5, 0.6)
    wn = SP.half_width(h, -h["L"] / 2, 0.0) * 0.8
    if wn > 0.5:
        nm = Mesh()
        v0, v1 = band / 4, (band + 1) / 4
        nm.poly([(wn, yb - 0.5, zt), (-wn, yb - 0.5, zt), (-wn, yb + 0.1, zt), (wn, yb + 0.1, zt)], "ship_names",
                uvs=[(0.0, v1), (1.0, v1), (1.0, v0), (0.0, v0)])
        m.add("name_board", nm)
    ex, ey, ez2 = p.edge(entry["floor"], tuple(entry["cell"]), entry["side"])
    dx = 1 if entry["side"] == "e" else -1
    xw = SP.half_width(h, ez2, 0.0)
    m.meta["spots"]["entrance"] = [[round(dx * (xw + 0.8), 3), 0.0, round(ez2, 3), round(-dx * math.pi / 2, 4)]]
    m.meta["spots"]["gangway"] = [[round(dx * (xw - 1.0), 3), 0.0, round(ez2, 3), round(-dx * math.pi / 2, 4)]]
    W._to_layout(m, LAYOUT)
    m.meta["variant"] = variant
    m.meta["ship"] = {"kind": variant, "era": p.meta["era"], "waterline": p.meta["waterline"],
                      "length": h["L"], "beam": h["B"], "main_deck": p.base, "masts": masts, "gear": gear,
                      "hull": {k: v for k, v in h.items() if isinstance(v, (int, float, bool))}}
    return m


# --------------------------------------------------------------------------- small craft

BOATS = ["rowboat", "sailboat", "lifeboat", "speedboat"]
_BOAT_HULLS = {
    "rowboat": dict(L=4.2, B=1.5, D=0.7, draft=0.25, bow=0.4, bow_p=1.6, stern=0.3, stern_p=2.0, transom=0.45,
                    full=2.2, keel_rise=0.4, bulwark=0.0, sheer=0.25, sheer_aft=0.15, flare=0.0),
    "sailboat": dict(L=7.0, B=2.4, D=1.0, draft=0.4, bow=0.45, bow_p=1.4, stern=0.2, stern_p=2.0, transom=0.6,
                     full=2.2, keel_rise=0.3, bulwark=0.0, sheer=0.3, sheer_aft=0.0, flare=0.0),
    "lifeboat": dict(L=6.0, B=2.4, D=1.0, draft=0.5, bow=0.35, bow_p=1.8, stern=0.35, stern_p=1.8, transom=0.0,
                     full=2.6, keel_rise=0.3, bulwark=0.0, sheer=0.2, sheer_aft=0.2, flare=0.0),
    "speedboat": dict(L=6.4, B=2.3, D=0.9, draft=0.35, bow=0.45, bow_p=1.2, stern=0.05, stern_p=3.0, transom=0.9,
                      full=1.6, keel_rise=0.2, bulwark=0.0, sheer=0.2, sheer_aft=0.0, flare=0.1),
}


def boat(variant="rowboat", seed=0):
    """A small boat (not walked through): a lofted hull, thwarts, oars or a
    mast and sail, a canopy, an outboard. y = 0 is the gunwale; the water
    line is meta["waterline"]."""
    h = dict(_BOAT_HULLS[variant], space=False)
    looks = {"rowboat": dict(hull="hull_planks", bottom="hull_planks", boot="dark_wood", bulwark="hull_planks",
                             rail="oak"),
             "sailboat": dict(hull="hull_white", bottom="hull_navy", boot="hull_navy", bulwark="hull_white",
                              rail="oak"),
             "lifeboat": dict(hull="paint_orange", bottom="paint_orange", boot="white_paint", bulwark="paint_orange",
                              rail="white_paint"),
             "speedboat": dict(hull="hull_white", bottom="hull_red", boot="hull_navy", bulwark="hull_white",
                               rail="chrome")}[variant]
    out, bw = sea_hull(h, looks)
    out.merge(bw)
    m = H.model(f"ship_boat_{variant}_{seed}", "boat", LAYOUT, variant=variant, waterline=-h["draft"])
    inner = Mesh()
    floor = -h["D"] * 0.55
    L = h["L"]
    with uv_density(1.0):
        inner.merge(box(h["B"] * 0.5, 0.04, L * 0.6, "planks", center=(0.0, floor, 0.0)))
    if variant in ("rowboat", "lifeboat"):
        for t in (-0.25, 0.05, 0.3):
            w = SP.half_width(h, t * L, -0.25) * 2 - 0.1
            inner.merge(box(w, 0.05, 0.25, "oak", center=(0.0, -0.25, t * L)))
    if variant == "rowboat":
        for s in (-1, 1):
            inner.merge(_spar((s * 0.5, -0.1, 0.1), (s * 2.0, -0.55, -0.4), 0.04, "oak", 5))
    if variant == "sailboat":
        inner.merge(cylinder(0.07, 0.05, 8.0, "steel", 6, "y", (0.0, 4.0, L * 0.12)))
        inner.merge(_spar((0.0, 1.0, L * 0.12), (0.0, 1.0, -L * 0.35), 0.05, "steel", 5))
        sail = Mesh()
        pts = [(0.0, 1.05, L * 0.1), (0.0, 1.05, -L * 0.34), (0.0, 7.6, L * 0.1)]
        sail.poly(pts, "sailcloth")
        sail.poly(pts[::-1], "sailcloth")
        jib = [(0.0, 0.3, L * 0.48), (0.0, 0.5, L * 0.14), (0.0, 7.0, L * 0.13)]
        sail.poly(jib, "sailcloth")
        sail.poly(jib[::-1], "sailcloth")
        inner.merge(sail)
    if variant == "lifeboat":
        inner.merge(box(h["B"] * 0.8, 0.9, L * 0.6, {"default": "paint_orange", "top": "white_paint"},
                        center=(0.0, 0.45, 0.0)))
    if variant == "speedboat":
        inner.merge(box(1.6, 0.5, 0.06, "glass", center=(0.0, 0.3, L * 0.12)))
        inner.merge(box(1.0, 0.6, 0.6, "white_paint", center=(0.0, -0.1, -L * 0.05)))
        inner.merge(box(0.4, 0.8, 0.5, "gunmetal", center=(0.0, -0.2, -L / 2 - 0.2)))
    m.add("hull", out)
    m.add("fittings", inner)
    return m


def furniture(variant="cannon", seed=0):
    m = _one(f"ship_{variant}_{seed}", FURNITURE[variant]())
    return m


def _clips(builder):
    def run(variant, seed, **params):
        from .dungeon import _joint_frames
        return _joint_frames(builder(variant, seed, **params))
    return run


register("walkable", "ship", ship, SP.SHIP_KINDS, ("walkable", "ship", "vehicle", "interior", "sea"), LAYOUT,
         clips=_clips(ship), params={"furnished": Param(True, doc="put the furniture in"),
                                     "sails": Param(True, doc="sails set on the yards")})
register("ship", "furniture", furniture, PIECES, ("furniture", "ship", "interior"), LAYOUT)
register("ship", "boat", boat, BOATS, ("vehicle", "boat", "sea"), LAYOUT)
