"""Prisons, museums, labs, churches, warehouses, office and hotel lobbies and
taverns you can walk through, from the plans of procibattle.venueplan
(atlas "civic"), furnished, with their grounds.

  walkable/prison     jail: one storey, a row of cells behind bars (a steel
             bunk and a toilet in each), showers, a laundry, the lobby, a
             guard office of monitors, a visiting room of booths behind
             glass, an interview room, a mess hall of bolted tables and a
             serving counter, a kitchen; prison: two storeys of cells, an
             intake room, a control room, an infirmary, a library and a
             classroom; outside, the exercise yard behind a high wire fence
             with a watchtower, pull-up bars and benches.
  walkable/museum     gallery: one tall storey of art galleries hung with
             framed paintings, a sculpture hall of plinths, rope barriers,
             benches, a ticket lobby, a cafe and a gift shop; history: two
             storeys, a fossil hall round a mounted skeleton, mineral rooms
             of crystal cases, artefact cases, a conservation lab, an
             archive; a plaza with a sculpture out front.
  walkable/lab        research: two storeys of wet labs (benches, sinks,
             microscopes), fume-hood labs, a cold room, a specimen store of
             jars, a server room, offices, meeting rooms; biolab: an airlock
             into a clean room of flow cabinets, a changing room.
  walkable/church     parish: a narthex with a font, a long nave of pews to
             a chancel with the altar, a pulpit, a lectern, an organ and
             choir stalls, tall stained-glass windows, a vestry, a side
             chapel of candles; a slate roof and a bell tower (its bell
             swings: the "ring" clip); chapel: the same, smaller.
  walkable/warehouse  distribution: one tall floor of pallet racking in
             aisles, wrapped pallets, forklifts (their forks rise: "lift"),
             pallet jacks, loading docks along the north (roll shutters,
             bumpers, trailers backed up), the offices at the east end;
             storage: two storeys of storage units behind roll-up doors.
  walkable/lobby      office: a tall lobby with the reception desk, security
             turnstiles, a slatted timber feature wall, sofas, a cafe, a
             mail room; open-plan offices above; hotel: the lobby with a
             concierge desk and luggage trolleys, a restaurant, a bar, guest
             rooms above.
  walkable/tavern     pub: the bar room (a long bar with taps and a
             back-bar of bottles, stools, tables, booths), a snug with a
             fireplace, a dartboard, a pool table, the kitchen, the cellar of
             kegs; inn: the same with guest rooms upstairs; a hanging sign
             (a blank board) and a beer garden.
  venues/furniture    each piece on its own (pew, altar, organ, pulpit,
             fossil_skeleton, display_plinth, pallet_rack, forklift,
             mess_table, visiting_booth, bar_counter, pool_table, ...)

    m = registry.build("walkable/prison", "prison", 2)
    m.meta["venue"]["cells"]          # [[room id, kind, storey], ...]
    m.meta["spots"]["seats"]          # where people sit

Paintings are landscapes and abstract colour blocks; the dartboard has no
numbers, the signs no writing.
"""

import functools
import math

from .. import assembly as asm
from .. import plan as P
from .. import venueplan as VP
from ..mesh import Mesh, box, cylinder, rot_y, translate
from ..registry import Param, register
from . import emergency as E
from . import houses as H
from . import interiors as I
from . import modern as M
from . import school as SC
from . import walkable as W
from .city import car

LAYOUT = "civic"
C = P.C
T = I.THICK
TAU = 2 * math.pi


def _one(name, m, kind="furniture"):
    return H.one(name, m, kind, LAYOUT)


# --------------------------------------------------------------------------- walls

FACES = dict(E.FACES, prison="prison_paint", cleanroom="cleanroom_wall", stone_wall="nave_stone",
             slats="wood_slats", block="concrete")
SOLID = E.SOLID + ["nave_stone"]
FACES["nave_stone"] = "nave_stone"


def _lancet(m, height, glass, outer):
    """A tall window for a church: sill at 1.4 m, its head stepped to a
    point near the top, stone reveals."""
    hw, b = 0.42, 1.4
    t = height - 1.4
    face = "nave_stone"
    for x0, x1, y0, y1 in ((-1.0, -hw, 0.0, height), (hw, 1.0, 0.0, height), (-hw, hw, 0.0, b),
                           (-hw, hw, t + 0.5, height)):
        M._run(m, x0, x1, y0, y1, face, face, "nave_stone")
    for k, frac in enumerate((0.75, 0.45, 0.15)):          # the stepped point
        w = hw * frac
        M._run(m, -hw, -w, t + 0.12 * k, t + 0.12 * (k + 1), face, face, "nave_stone")
        M._run(m, w, hw, t + 0.12 * k, t + 0.12 * (k + 1), face, face, "nave_stone")
    M._run(m, -hw, hw, t + 0.36, t + 0.5, face, face, "nave_stone")
    M._glass(m, -hw, hw, b, t + 0.36, -T / 2, glass, glass)
    m.merge(box(0.05, t - b, 0.06, "stone", center=(0.0, (b + t) / 2, -T / 2)))
    m.merge(box(2 * hw + 0.2, 0.08, T + 0.14, "stone", center=(0.0, b - 0.04, -T / 2)))
    return m, None


def venue_wall(style="drywall", opening="none", height=3.0, glass="glass"):
    """One 2 m wall piece, the modern kit's wall in the venues' finishes; a
    church's windows are tall stained-glass lancets."""
    if opening == "window" and glass == "stained_glass" and height > 5.0:
        return _lancet(Mesh(), height, glass, True)
    return M.modern_wall(style, opening, height, glass, faces=FACES, solid=SOLID)


# --------------------------------------------------------------------------- furniture
# (wall pieces have their backs on z = 0 and face +z; the rest stand centred)

def _stool(m, x, z, h=0.46, top="steel", leg="steel"):
    m.merge(cylinder(0.17, 0.17, 0.05, top, 10, "y", (x, h, z)))
    m.merge(cylinder(0.03, 0.03, h - 0.02, leg, 6, "y", (x, (h - 0.02) / 2, z)))


# prison

def mess_table():
    """A steel table with four round stools fixed to it."""
    m = Mesh()
    m.merge(box(1.8, 0.05, 0.8, "steel", center=(0.0, 0.74, 0.0)))
    m.merge(box(0.12, 0.72, 0.12, "gunmetal", center=(0.0, 0.36, 0.0)))
    m.merge(box(1.6, 0.04, 0.08, "gunmetal", center=(0.0, 0.25, 0.0)))
    for x in (-0.5, 0.5):
        for z in (-0.65, 0.65):
            m.merge(box(0.05, 0.04, abs(z), "gunmetal", center=(x, 0.25, z / 2)))
            _stool(m, x, z)
    return _one("mess_table", m)


def serving_counter():
    """A steel servery against the wall: hot wells, a tray rail, a sneeze screen."""
    m = Mesh()
    m.merge(box(3.0, 0.9, 0.75, {"default": "steel", "top": "chrome"}, center=(0.0, 0.45, 0.375)))
    for k in range(4):
        m.merge(box(0.55, 0.02, 0.4, "gunmetal", center=(-1.05 + 0.7 * k, 0.905, 0.35)))
    m.merge(box(3.0, 0.03, 0.3, "chrome", center=(0.0, 0.82, 0.9)))
    for x in (-1.45, 1.45):
        m.merge(box(0.03, 0.4, 0.03, "chrome", center=(x, 1.1, 0.6)))
    m.merge(box(2.9, 0.02, 0.45, "glass", center=(0.0, 1.3, 0.5)))
    return _one("serving_counter", m)


def visiting_booth():
    """A row of three visiting booths (back on z = 0): a counter, a glass
    screen down the middle, side panels, a handset each side, stools."""
    m = Mesh()
    m.merge(box(3.0, 0.8, 0.6, {"default": "steel_door", "top": "laminate"}, center=(0.0, 0.4, 0.9)))
    m.merge(box(3.0, 1.0, 0.04, "glass", center=(0.0, 1.3, 0.9)))
    m.merge(box(3.0, 0.08, 0.1, "gunmetal", center=(0.0, 1.84, 0.9)))
    for x in (-1.5, -0.5, 0.5, 1.5):
        m.merge(box(0.05, 1.1, 1.4, "steel_door", center=(x, 1.35, 0.9)))
    for k in range(3):
        x = -1.0 + k
        for z, s in ((0.35, -1), (1.45, 1)):
            m.merge(box(0.08, 0.2, 0.06, "panel_dark", center=(x + 0.35, 1.2, z + s * 0.15)))
        _stool(m, x, 1.7)
    return _one("visiting_booth", m)


def guard_console():
    """A guard's desk (back on z = 0): a bank of camera monitors over it,
    a control panel, a chair."""
    m = Mesh()
    m.merge(box(2.4, 0.75, 0.8, {"default": "gunmetal", "top": "laminate"}, center=(0.0, 0.375, 0.4)))
    for row, y in enumerate((1.25, 1.75)):
        for k in range(4):
            m.merge(box(0.55, 0.42, 0.06, {"front": "monitor", "default": "panel_dark"},
                        center=(-0.87 + 0.58 * k, y, 0.08)))
    m.merge(box(0.9, 0.08, 0.35, {"top": "panel_dark", "default": "gunmetal"}, center=(0.0, 0.79, 0.55)))
    m.merge(box(0.5, 0.08, 0.48, "fabric_grey", center=(0.0, 0.48, 1.15)))
    m.merge(box(0.48, 0.5, 0.06, "fabric_grey", center=(0.0, 0.8, 1.38)))
    m.merge(cylinder(0.03, 0.03, 0.44, "steel", 5, "y", (0.0, 0.22, 1.15)))
    return _one("guard_console", m)


def shower_stall():
    """A tiled shower stall (back on z = 0): side walls, a head, a drain."""
    m = Mesh()
    for x in (-0.5, 0.5):
        m.merge(box(0.08, 1.9, 1.0, "bath_tile", center=(x, 0.95, 0.5)))
    m.merge(cylinder(0.08, 0.04, 0.08, "chrome", 8, "y", (0.0, 2.0, 0.25)))
    m.merge(box(0.04, 0.04, 0.25, "chrome", center=(0.0, 2.06, 0.12)))
    m.merge(cylinder(0.06, 0.06, 0.012, "steel", 8, "y", (0.0, 0.006, 0.55)))
    return _one("shower_stall", m)


def washing_machine():
    """A big front-loading machine (back on z = 0): a steel cabinet, a round door."""
    m = Mesh()
    m.merge(box(0.8, 1.1, 0.8, {"default": "appliance", "top": "steel"}, center=(0.0, 0.55, 0.4)))
    m.merge(cylinder(0.26, 0.26, 0.04, "glass", 16, "z", (0.0, 0.55, 0.81)))
    m.merge(cylinder(0.3, 0.3, 0.02, "chrome", 16, "z", (0.0, 0.55, 0.805)))
    m.merge(box(0.7, 0.12, 0.02, "panel_dark", center=(0.0, 1.0, 0.805)))
    return _one("washing_machine", m)


def steel_bunk():
    """A two-tier steel bunk for a prison cell (back on z = 0)."""
    m = Mesh()
    for y in (0.4, 1.4):
        m.merge(box(1.9, 0.06, 0.75, "steel", center=(0.0, y, 0.4)))
        m.merge(box(1.85, 0.1, 0.7, "linen", center=(0.0, y + 0.08, 0.4)))
    for x in (-0.95, 0.95):
        m.merge(box(0.05, 1.7, 0.05, "steel", center=(x, 0.85, 0.75)))
    m.merge(box(0.05, 0.9, 0.04, "steel", center=(0.7, 1.2, 0.78)))
    return _one("steel_bunk", m)


def watchtower():
    """A guard tower for a yard: four steel legs, a ladder, a glazed cab, a lamp."""
    m = Mesh()
    h = 6.0
    for x in (-1.1, 1.1):
        for z in (-1.1, 1.1):
            m.merge(box(0.16, h, 0.16, "gunmetal", center=(x, h / 2, z)))
    for y in (1.6, 3.4):
        for s in (-1.1, 1.1):
            m.merge(box(2.2, 0.08, 0.08, "steel", center=(0.0, y, s)))
            m.merge(box(0.08, 0.08, 2.2, "steel", center=(s, y, 0.0)))
    m.merge(box(3.0, 0.2, 3.0, "concrete", center=(0.0, h + 0.1, 0.0)))
    for x0, x1, z0, z1 in ((-1.5, 1.5, -1.5, -1.42), (-1.5, 1.5, 1.42, 1.5), (-1.5, -1.42, -1.42, 1.42),
                           (1.42, 1.5, -1.42, 1.42)):
        m.merge(box(x1 - x0, 1.0, z1 - z0, "steel_door", center=((x0 + x1) / 2, h + 0.7, (z0 + z1) / 2)))
        m.merge(box(x1 - x0, 1.0, z1 - z0, "glass", center=((x0 + x1) / 2, h + 1.7, (z0 + z1) / 2)))
    m.merge(box(3.3, 0.15, 3.3, {"top": "roof_metal", "default": "gunmetal"}, center=(0.0, h + 2.3, 0.0)))
    for y in range(int(h / 0.3)):
        m.merge(box(0.5, 0.04, 0.04, "steel", center=(0.0, 0.3 + y * 0.3, 1.25)))
    for x in (-0.25, 0.25):
        m.merge(box(0.04, h, 0.04, "steel", center=(x, h / 2, 1.25)))
    m.merge(cylinder(0.18, 0.22, 0.3, "lamp_white", 8, "z", (1.2, h + 2.0, 1.6)))
    return _one("watchtower", m, "prop")


def pullup_bars():
    m = Mesh()
    for x in (-1.2, 0.0, 1.2):
        m.merge(cylinder(0.05, 0.05, 2.4, "gunmetal", 6, "y", (x, 1.2, 0.0)))
    for x0, y in ((-0.6, 2.2), (0.6, 1.8)):
        m.merge(cylinder(0.025, 0.025, 1.2, "steel", 6, "x", (x0, y, 0.0)))
    return _one("pullup_bars", m, "prop")


# museum

def picture(variant="painting_land", w=1.4, h=1.0):
    """A framed painting on the wall (back on z = 0), a picture light over it."""
    m = Mesh()
    m.merge(box(w, h, 0.05, {"front": variant, "default": "gold"}, center=(0.0, 1.55, 0.025)))
    m.merge(box(0.3, 0.04, 0.12, "brass", center=(0.0, 1.55 + h / 2 + 0.1, 0.08)))
    return m


def painting_land():
    return _one("painting_land", picture("painting_land", 1.6, 1.1))


def painting_abstract():
    return _one("painting_abstract", picture("painting_abstract", 1.2, 1.2))


def display_plinth():
    """A white plinth with a bronze-coloured figure under a glass hood."""
    m = Mesh()
    m.merge(box(0.6, 1.0, 0.6, "white_paint", center=(0.0, 0.5, 0.0)))
    m.merge(box(0.5, 0.5, 0.5, "glass", center=(0.0, 1.25, 0.0)))
    m.merge(cylinder(0.08, 0.12, 0.08, "brass", 8, "y", (0.0, 1.04, 0.0)))
    m.merge(cylinder(0.05, 0.07, 0.28, "brass", 8, "y", (0.0, 1.22, 0.0)))
    m.merge(cylinder(0.06, 0.06, 0.1, "brass", 8, "y", (0.0, 1.41, 0.0)))
    return _one("display_plinth", m)


def artefact_case():
    """A tall glass case on a wooden base: three shelves of pots and bowls."""
    m = Mesh()
    m.merge(box(1.4, 0.8, 0.6, "dark_wood", center=(0.0, 0.4, 0.0)))
    m.merge(box(1.4, 1.2, 0.6, "glass", center=(0.0, 1.4, 0.0)))
    m.merge(box(1.44, 0.06, 0.64, "dark_wood", center=(0.0, 2.03, 0.0)))
    for k, y in enumerate((0.8, 1.2, 1.6)):
        m.merge(box(1.3, 0.02, 0.5, "glass", center=(0.0, y, 0.0)))
        for j, x in enumerate((-0.4, 0.0, 0.4)):
            mat = ("brick_buff", "stone", "brass")[(j + k) % 3]
            r = 0.08 + 0.03 * ((j * 2 + k) % 3)
            m.merge(cylinder(r * 0.7, r, 0.22, mat, 10, "y", (x, y + 0.12, 0.0)))
    return _one("artefact_case", m)


def mineral_case():
    """A sloped glass-topped case of crystals and rocks on felt."""
    m = Mesh()
    m.merge(box(1.6, 0.85, 0.8, "dark_wood", center=(0.0, 0.425, 0.0)))
    m.merge(box(1.5, 0.04, 0.7, "felt_green", center=(0.0, 0.87, 0.0)))
    cols = ("glass", "stained_glass", "gold", "stone", "marble", "chrome")
    for k in range(6):
        x, z = -0.55 + (k % 3) * 0.55, -0.15 + (k // 3) * 0.3
        h = 0.12 + 0.05 * (k % 3)
        m.merge(cylinder(0.0, 0.06, h, cols[k], 5, "y", (x, 0.89 + h / 2, z)))
        m.merge(box(0.12, 0.06, 0.1, "stone", center=(x + 0.08, 0.92, z + 0.05)))
    m.merge(box(1.6, 0.3, 0.8, "glass", center=(0.0, 1.04, 0.0)))
    return _one("mineral_case", m)


def fossil_skeleton():
    """A mounted skeleton of a long-tailed beast on a low plinth: vertebrae,
    ribs, four legs, a long skull, steel supports."""
    m = Mesh()
    m.merge(box(7.0, 0.4, 2.0, {"default": "stone", "top": "marble"}, center=(0.0, 0.2, 0.0)))
    spine = []
    for k in range(28):
        t = k / 27
        x = -3.2 + 6.4 * t
        y = 1.8 + 0.7 * math.sin(math.pi * min(1.0, t * 1.4)) - (0.9 * (t - 0.7) / 0.3 if t > 0.7 else 0.0)
        if t < 0.25:
            y = 0.9 + 2.4 * t / 0.25 * 0.5 + 0.3
        spine.append((x, y))
        s = 0.16 if 0.25 < t < 0.75 else 0.1
        m.merge(box(0.18, s, s, "bone", center=(x, y, 0.0)))
    for k in range(9, 19):                       # the ribs
        x, y = spine[k]
        for zs in (-1, 1):
            m.merge(box(0.06, 0.7, 0.05, "bone", center=(x, y - 0.4, zs * 0.3)))
    hx, hy = spine[-1]
    m.merge(box(0.9, 0.35, 0.35, "bone", center=(hx + 0.45, hy + 0.05, 0.0)))     # the skull
    m.merge(box(0.7, 0.1, 0.28, "bone", center=(hx + 0.4, hy - 0.18, 0.0)))      # the jaw
    for x, top in ((spine[17][0], spine[17][1]), (spine[11][0], spine[11][1])):
        for zs in (-1, 1):
            m.merge(box(0.16, top * 0.5, 0.16, "bone", center=(x, 0.4 + top * 0.75, zs * 0.35)))
            m.merge(box(0.14, top * 0.5 - 0.2, 0.14, "bone", center=(x + 0.15, 0.4 + top * 0.25, zs * 0.35)))
            m.merge(box(0.35, 0.08, 0.2, "bone", center=(x + 0.25, 0.44, zs * 0.35)))
    for x in (-1.0, 1.4):
        y = spine[min(27, int((x + 3.2) / 6.4 * 27))][1]
        m.merge(box(0.05, y - 0.4, 0.05, "steel", center=(x, 0.4 + (y - 0.4) / 2, 0.0)))
    return _one("fossil_skeleton", m)


def rope_barrier():
    """Two brass stanchions and a velvet rope between them."""
    m = Mesh()
    for x in (-0.9, 0.9):
        m.merge(cylinder(0.16, 0.16, 0.04, "brass", 10, "y", (x, 0.02, 0.0)))
        m.merge(cylinder(0.025, 0.025, 0.9, "brass", 6, "y", (x, 0.47, 0.0)))
        m.merge(cylinder(0.04, 0.04, 0.06, "brass", 6, "y", (x, 0.95, 0.0)))
    for k in range(6):
        x0, x1 = -0.9 + 0.3 * k, -0.6 + 0.3 * k
        y = 0.86 - 0.12 * math.sin(math.pi * (k + 0.5) / 6)
        m.merge(box(0.3, 0.04, 0.04, "velvet", center=((x0 + x1) / 2, y, 0.0)))
    return _one("rope_barrier", m)


def museum_bench():
    """A long backless leather bench on a steel frame."""
    m = Mesh()
    m.merge(box(1.8, 0.12, 0.5, "leather", center=(0.0, 0.45, 0.0)))
    for x in (-0.75, 0.75):
        m.merge(box(0.06, 0.39, 0.45, "chrome", center=(x, 0.195, 0.0)))
    return _one("museum_bench", m)


def gift_shelf():
    """A gift shop's shelf unit (back on z = 0): books, boxes, small things."""
    m = Mesh()
    m.merge(box(1.8, 1.8, 0.04, "wood_light", center=(0.0, 0.9, 0.02)))
    for x in (-0.88, 0.88):
        m.merge(box(0.04, 1.8, 0.45, "wood_light", center=(x, 0.9, 0.225)))
    for y in (0.05, 0.35, 0.8, 1.25, 1.78):
        m.merge(box(1.72, 0.04, 0.41, "wood_light", center=(0.0, y - 0.02 if y > 0.05 else y, 0.245)))
    for k, y in enumerate((0.35, 0.8, 1.25)):
        for j in range(5):
            mat = ("book_red", "book_brown", "cardboard", "brass", "canvas")[(j + k) % 5]
            m.merge(box(0.28, 0.24, 0.3, mat, center=(-0.68 + 0.34 * j, y + 0.13, 0.27)))
    return _one("gift_shelf", m)


# lab

def microscope_bench():
    """A lab bench along the wall (back on z = 0): two microscopes, racks of tubes."""
    m = Mesh()
    m.merge(box(2.4, 0.9, 0.75, {"default": "white_paint", "top": "countertop"}, center=(0.0, 0.45, 0.375)))
    for x in (-0.6, 0.6):
        m.merge(box(0.25, 0.04, 0.3, "panel_dark", center=(x, 0.92, 0.4)))
        m.merge(box(0.06, 0.4, 0.06, "panel_dark", center=(x, 1.12, 0.3)))
        m.merge(cylinder(0.04, 0.04, 0.25, "plastic_grey", 8, "z", (x, 1.32, 0.38)))
        m.merge(box(0.12, 0.03, 0.12, "chrome", center=(x, 1.02, 0.42)))
    m.merge(box(0.4, 0.12, 0.15, "plastic_grey", center=(0.0, 0.96, 0.25)))
    for k in range(6):
        m.merge(cylinder(0.012, 0.012, 0.14, "specimen_jar", 5, "y", (-0.15 + k * 0.06, 1.05, 0.25)))
    for x in (-0.6, 0.6):
        _stool(m, x, 1.05, 0.62, "plastic_grey")
    return _one("microscope_bench", m)


def specimen_shelf():
    """Steel shelving of specimen jars (back on z = 0)."""
    m = box(1.8, 2.0, 0.45, {"front": "specimen_jar", "default": "steel"}, center=(0.0, 1.0, 0.225))
    return _one("specimen_shelf", m)


def server_cabinet():
    """Two server racks side by side (back on z = 0), blinking fronts."""
    m = Mesh()
    for x in (-0.32, 0.32):
        m.merge(box(0.6, 2.1, 1.0, {"front": "server_rack", "default": "panel_dark"}, center=(x, 1.05, 0.5)))
    return _one("server_cabinet", m)


def flow_cabinet():
    """A laminar-flow cabinet for a clean room (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.6, 0.85, 0.75, "white_paint", center=(0.0, 0.425, 0.375)))
    m.merge(box(1.6, 0.04, 0.75, "steel", center=(0.0, 0.87, 0.375)))
    m.merge(box(1.6, 0.9, 0.06, "cleanroom_wall", center=(0.0, 1.34, 0.03)))
    for x in (-0.78, 0.78):
        m.merge(box(0.04, 0.9, 0.75, "white_paint", center=(x, 1.34, 0.375)))
    m.merge(box(1.6, 0.3, 0.75, {"default": "white_paint", "bottom": "light_panel"}, center=(0.0, 1.94, 0.375)))
    m.merge(box(1.52, 0.6, 0.02, "glass", center=(0.0, 1.4, 0.74)))
    return _one("flow_cabinet", m)


def safety_shower():
    """An emergency shower and eyewash on the wall (back on z = 0)."""
    m = Mesh()
    m.merge(cylinder(0.03, 0.03, 2.3, "paint_yellow", 6, "y", (0.0, 1.15, 0.1)))
    m.merge(box(0.04, 0.04, 0.4, "paint_yellow", center=(0.0, 2.3, 0.3)))
    m.merge(cylinder(0.18, 0.08, 0.1, "paint_yellow", 10, "y", (0.0, 2.22, 0.5)))
    m.merge(cylinder(0.14, 0.1, 0.08, "paint_yellow", 10, "y", (0.0, 1.0, 0.3)))
    m.merge(box(0.3, 0.3, 0.02, "hazard", center=(0.35, 1.7, 0.01)))
    return _one("safety_shower", m)


def periodic_board():
    """A table of the elements on the wall (back on z = 0)."""
    return _one("periodic_board", box(1.8, 1.1, 0.03, {"front": "periodic_chart", "default": "white_paint"},
                                      center=(0.0, 1.6, 0.015)))


def centrifuge():
    """A benchtop centrifuge on a steel trolley."""
    m = Mesh()
    m.merge(box(0.7, 0.7, 0.6, {"default": "steel", "top": "steel"}, center=(0.0, 0.35, 0.0)))
    m.merge(box(0.6, 0.35, 0.5, "appliance", center=(0.0, 0.88, 0.0)))
    m.merge(cylinder(0.2, 0.2, 0.04, "plastic_grey", 14, "y", (0.0, 1.07, 0.0)))
    m.merge(box(0.3, 0.1, 0.02, "monitor", center=(0.0, 0.95, 0.26)))
    return _one("centrifuge", m)


# church

def pew(length=3.0):
    """An oak pew facing +z: a seat, a high back, carved ends, a book ledge behind."""
    m = Mesh()
    m.merge(box(length, 0.06, 0.42, "oak", center=(0.0, 0.45, 0.0)))
    m.merge(box(length, 0.55, 0.05, "oak", center=(0.0, 0.78, -0.22)))
    m.merge(box(length, 0.04, 0.16, "oak", center=(0.0, 0.85, -0.33)))
    for x in (-length / 2, length / 2):
        m.merge(box(0.06, 0.95, 0.6, "dark_wood", center=(x, 0.475, -0.08)))
        m.merge(box(0.08, 0.1, 0.62, "dark_wood", center=(x, 0.98, -0.08)))
    m.merge(box(length - 0.1, 0.1, 0.12, "velvet", center=(0.0, 0.12, 0.12)))    # the kneeler
    return _one("pew", m)


def altar():
    """A stone altar under a white cloth, candlesticks on it, a step in front."""
    m = Mesh()
    m.merge(box(2.4, 0.15, 1.6, "marble", center=(0.0, 0.075, 0.2)))
    m.merge(box(2.0, 0.95, 0.9, "nave_stone", center=(0.0, 0.62, 0.0)))
    m.merge(box(2.1, 0.03, 1.0, "altar_cloth", center=(0.0, 1.11, 0.0)))
    m.merge(box(2.1, 0.6, 0.02, "altar_cloth", center=(0.0, 0.83, 0.51)))
    for x in (-0.7, 0.7):
        m.merge(cylinder(0.08, 0.06, 0.04, "brass", 8, "y", (x, 1.14, -0.2)))
        m.merge(cylinder(0.02, 0.02, 0.35, "brass", 6, "y", (x, 1.33, -0.2)))
        m.merge(cylinder(0.025, 0.025, 0.2, "candle_wax", 6, "y", (x, 1.6, -0.2)))
    m.merge(box(0.6, 0.04, 0.4, "book_red", center=(0.2, 1.14, 0.05)))
    return _one("altar", m)


def pulpit():
    """A raised octagonal oak pulpit with steps up its side."""
    m = Mesh()
    m.merge(cylinder(0.6, 0.6, 1.0, "nave_stone", 8, "y", (0.0, 0.5, 0.0)))
    m.merge(cylinder(0.62, 0.62, 1.1, "oak", 8, "y", (0.0, 1.55, 0.0), cap_mats=("oak", "oak")))
    m.merge(box(0.6, 0.06, 0.35, "oak", center=(0.0, 2.1, 0.45)))
    for k in range(5):
        m.merge(box(0.6, 0.2, 0.28, "oak", center=(-0.95, 0.1 + k * 0.2, 0.55 - k * 0.28)))
    return _one("pulpit", m)


def organ():
    """A pipe organ (back on z = 0): a case of pipes, the console with its manuals, a bench."""
    m = Mesh()
    m.merge(box(3.0, 3.6, 0.6, {"front": "organ_pipes", "default": "dark_wood"}, center=(0.0, 2.6, 0.3)))
    m.merge(box(3.2, 0.2, 0.7, "dark_wood", center=(0.0, 4.5, 0.32)))
    m.merge(box(1.6, 1.0, 0.7, "dark_wood", center=(0.0, 0.5, 0.95)))
    for k in range(3):
        m.merge(box(1.3, 0.04, 0.16, {"top": "porcelain", "default": "dark_wood"},
                    center=(0.0, 0.85 + k * 0.1, 1.2 + 0.08 * k)).transformed(translate(0.0, 0.0, -0.2 * k)))
    m.merge(box(1.3, 0.06, 0.35, "dark_wood", center=(0.0, 0.48, 1.8)))
    for x in (-0.6, 0.6):
        m.merge(box(0.06, 0.45, 0.3, "dark_wood", center=(x, 0.225, 1.8)))
    return _one("organ", m)


def font():
    """A stone font: a basin on a pedestal, an oak lid."""
    m = Mesh()
    m.merge(cylinder(0.4, 0.45, 0.15, "nave_stone", 8, "y", (0.0, 0.075, 0.0)))
    m.merge(cylinder(0.18, 0.22, 0.7, "nave_stone", 8, "y", (0.0, 0.5, 0.0)))
    m.merge(cylinder(0.45, 0.3, 0.3, "marble", 8, "y", (0.0, 1.0, 0.0)))
    m.merge(cylinder(0.46, 0.46, 0.06, "oak", 8, "y", (0.0, 1.18, 0.0)))
    m.merge(cylinder(0.04, 0.04, 0.12, "brass", 6, "y", (0.0, 1.27, 0.0)))
    return _one("font", m)


def candle_stand():
    """A brass stand of votive candles on three tiers."""
    m = Mesh()
    m.merge(box(1.0, 0.8, 0.4, "brass", center=(0.0, 0.4, 0.0)))
    for k, (y, z) in enumerate(((0.82, 0.1), (0.95, -0.02), (1.08, -0.14))):
        m.merge(box(1.0, 0.05, 0.14, "brass", center=(0.0, y - 0.02, z)))
        for j in range(6):
            m.merge(cylinder(0.025, 0.025, 0.07, "candle_wax", 6, "y", (-0.4 + j * 0.16, y + 0.04, z)))
            m.merge(box(0.015, 0.03, 0.015, "glow", center=(-0.4 + j * 0.16, y + 0.1, z)))
    return _one("candle_stand", m)


def choir_stall():
    """A row of choir stalls (back on z = 0): a panelled back, seats, a desk in front."""
    m = Mesh()
    m.merge(box(3.0, 1.6, 0.08, "dark_wood", center=(0.0, 0.8, 0.04)))
    m.merge(box(3.0, 0.06, 0.45, "oak", center=(0.0, 0.45, 0.3)))
    for x in (-1.5, -0.5, 0.5, 1.5):
        m.merge(box(0.06, 0.9, 0.5, "dark_wood", center=(x, 0.45, 0.3)))
    m.merge(box(3.0, 0.95, 0.06, "dark_wood", center=(0.0, 0.475, 0.95)))
    m.merge(box(3.0, 0.04, 0.3, "oak", center=(0.0, 0.97, 0.85)))
    return _one("choir_stall", m)


def bell():
    """A bronze-coloured bell on its headstock (hangs from y = 0)."""
    m = Mesh()
    m.merge(box(1.3, 0.2, 0.2, "dark_wood", center=(0.0, 0.0, 0.0)))
    m.merge(cylinder(0.2, 0.42, 0.65, "brass", 14, "y", (0.0, -0.45, 0.0)))
    m.merge(cylinder(0.42, 0.48, 0.1, "brass", 14, "y", (0.0, -0.82, 0.0)))
    m.merge(cylinder(0.05, 0.05, 0.4, "gunmetal", 6, "y", (0.0, -0.75, 0.0)))
    return _one("bell", m, "prop")


# warehouse

def pallet_rack(levels=3, wrap=True):
    """A bay of pallet racking (back on z = 0): blue uprights, orange beams,
    a pallet of cartons on each level."""
    m = Mesh()
    w, d, lh = 2.8, 1.1, 1.6
    h = levels * lh + 0.6
    for x in (-w / 2, w / 2):
        for z in (0.05, d - 0.05):
            m.merge(box(0.09, h, 0.09, "racking", center=(x, h / 2, z)))
        for y in range(int(h // 0.9)):
            m.merge(box(0.04, 0.04, d - 0.1, "racking", center=(x, 0.4 + y * 0.9, d / 2)))
    for k in range(levels + 1):
        y = 0.15 + k * lh
        if k:
            for z in (0.08, d - 0.08):
                m.merge(box(w, 0.12, 0.06, "paint_red", center=(0.0, y, z)))
        if k < levels:
            for x in (-0.65, 0.65):
                m.merge(box(1.2, 0.14, 1.0, "wood_slats", center=(x, y + 0.13, d / 2)))
                load = "pallet_wrap" if wrap and (k + int(x > 0)) % 2 else "cardboard"
                lh2 = 0.7 + 0.15 * ((k * 3 + int(x > 0)) % 3)
                m.merge(box(1.1, lh2, 0.95, load, center=(x, y + 0.2 + lh2 / 2, d / 2)))
    return _one("pallet_rack", m)


def wrapped_pallet():
    """A pallet of cartons in stretch wrap."""
    m = Mesh()
    m.merge(box(1.2, 0.14, 1.0, "wood_slats", center=(0.0, 0.07, 0.0)))
    m.merge(box(1.1, 1.0, 0.95, "pallet_wrap", center=(0.0, 0.64, 0.0)))
    return _one("wrapped_pallet", m)


def carton_stack():
    """A loose stack of cartons."""
    m = Mesh()
    for k, (x, y, z, s) in enumerate(((0.0, 0.0, 0.0, 0.6), (0.62, 0.0, 0.05, 0.5), (0.1, 0.6, 0.0, 0.5),
                                      (0.3, 0.0, 0.6, 0.55))):
        m.merge(box(s, s * 0.9, s, "cardboard", center=(x - 0.3, y + s * 0.45, z - 0.3)))
    return _one("carton_stack", m)


def forklift():
    """A counterbalance forklift: a yellow body, a cage over the seat, the
    mast and forks (a part, "forks": the "lift" clip raises them)."""
    m = H.model("forklift", "vehicle", LAYOUT)
    b = Mesh()
    b.merge(box(1.1, 0.7, 1.9, "paint_yellow", center=(0.0, 0.65, 0.0)))
    b.merge(box(1.1, 0.6, 0.5, "gunmetal", center=(0.0, 0.9, -0.85)))             # the counterweight
    b.merge(box(0.5, 0.1, 0.5, "fabric_grey", center=(0.0, 1.05, -0.2)))
    b.merge(box(0.5, 0.5, 0.08, "fabric_grey", center=(0.0, 1.3, -0.45)))
    for x in (-0.5, 0.5):
        for z in (-0.6, 0.55):
            b.merge(box(0.06, 1.3, 0.06, "gunmetal", center=(x, 1.65, z)))
    b.merge(box(1.1, 0.06, 1.25, "gunmetal", center=(0.0, 2.3, -0.02)))
    b.merge(cylinder(0.12, 0.12, 0.2, "gunmetal", 8, "x", (0.0, 1.35, 0.35)))     # the wheel
    for x in (-0.36, 0.36):
        b.merge(box(0.08, 2.4, 0.1, "gunmetal", center=(x, 1.3, 1.05)))
    b.merge(box(0.8, 0.08, 0.1, "gunmetal", center=(0.0, 2.45, 1.05)))
    for x, z, r in ((-0.55, 0.6, 0.3), (0.55, 0.6, 0.3), (-0.55, -0.65, 0.25), (0.55, -0.65, 0.25)):
        b.merge(cylinder(r, r, 0.22, "tyre", 10, "x", (x, r, z)))
    m.add("body", b)
    f = Mesh()
    f.merge(box(0.9, 0.5, 0.06, "gunmetal", center=(0.0, 0.3, 0.0)))
    for x in (-0.3, 0.3):
        f.merge(box(0.12, 0.05, 1.0, "gunmetal", center=(x, 0.06, 0.53)))
    m.add("forks", f, (0.0, 0.05, 1.13), parent="body")
    H.joint(m, "forks", "y", 0.0, 1.8, "slide")
    return m


def pallet_jack():
    m = Mesh()
    for x in (-0.25, 0.25):
        m.merge(box(0.16, 0.08, 1.15, "paint_red", center=(x, 0.06, 0.4)))
    m.merge(box(0.6, 0.3, 0.2, "paint_red", center=(0.0, 0.2, -0.25)))
    m.merge(cylinder(0.025, 0.025, 1.0, "gunmetal", 6, "y", (0.0, 0.8, -0.35)))
    m.merge(box(0.4, 0.05, 0.05, "rubber", center=(0.0, 1.3, -0.38)))
    m.merge(cylinder(0.08, 0.08, 0.1, "tyre", 8, "x", (0.0, 0.08, -0.25)))
    return _one("pallet_jack", m, "prop")


def packing_table():
    """A packing bench (back on z = 0): a roll of wrap, tape, a shelf of flat cartons."""
    m = Mesh()
    m.merge(box(2.0, 0.06, 0.8, "wood_light", center=(0.0, 0.88, 0.4)))
    SC_legs = ((-0.95, 0.05), (0.95, 0.05), (-0.95, 0.75), (0.95, 0.75))
    for x, z in SC_legs:
        m.merge(box(0.05, 0.85, 0.05, "steel", center=(x, 0.425, z)))
    m.merge(box(1.9, 0.04, 0.7, "steel", center=(0.0, 0.25, 0.4)))
    m.merge(box(1.8, 0.15, 0.6, "cardboard", center=(0.0, 0.35, 0.4)))
    m.merge(cylinder(0.12, 0.12, 0.5, "pallet_wrap", 10, "x", (-0.6, 1.03, 0.3)))
    m.merge(box(0.5, 0.35, 0.4, "cardboard", center=(0.4, 1.09, 0.4)))
    return _one("packing_table", m)


# lobby

def turnstiles():
    """A line of three security gates with glass flaps."""
    m = Mesh()
    for x in (-1.5, -0.5, 0.5, 1.5):
        m.merge(box(0.22, 1.0, 1.4, {"default": "chrome", "top": "panel_dark"}, center=(x, 0.5, 0.0)))
        m.merge(box(0.12, 0.02, 0.2, "glow", center=(x, 1.01, 0.5)))
    for x in (-1.0, 0.0, 1.0):
        for s in (-1, 1):
            m.merge(box(0.36, 0.7, 0.02, "glass", center=(x + s * 0.2, 0.75, 0.0)))
    return _one("turnstiles", m)


def slat_wall():
    """A slatted timber feature wall (back on z = 0), a bench along its foot."""
    m = Mesh()
    m.merge(box(3.6, 3.0, 0.04, "panel_dark", center=(0.0, 1.5, 0.02)))
    for k in range(24):
        m.merge(box(0.08, 3.0, 0.06, "wood_slats", center=(-1.75 + k * 0.152, 1.5, 0.07)))
    m.merge(box(3.0, 0.1, 0.45, "oak", center=(0.0, 0.45, 0.33)))
    m.merge(box(2.8, 0.4, 0.38, "panel_dark", center=(0.0, 0.2, 0.3)))
    return _one("slat_wall", m)


def luggage_trolley():
    """A brass hotel luggage trolley with a case on it."""
    m = Mesh()
    m.merge(box(1.0, 0.06, 0.6, "carpet_grey", center=(0.0, 0.25, 0.0)))
    for x in (-0.45, 0.45):
        m.merge(cylinder(0.025, 0.025, 1.6, "brass", 6, "y", (x, 1.05, 0.0)))
    m.merge(cylinder(0.025, 0.025, 0.95, "brass", 6, "x", (0.0, 1.85, 0.0)))
    for x in (-0.4, 0.4):
        for z in (-0.25, 0.25):
            m.merge(cylinder(0.08, 0.08, 0.05, "rubber", 8, "x", (x, 0.08, z)))
    m.merge(box(0.7, 0.45, 0.25, "leather", center=(0.0, 0.5, 0.05)))
    m.merge(box(0.45, 0.3, 0.2, "cloth_red", center=(-0.1, 0.88, 0.05)))
    return _one("luggage_trolley", m)


def dining_table():
    """A restaurant table for four, laid: a cloth, plates, glasses, chairs."""
    m = Mesh()
    m.merge(box(1.0, 0.04, 1.0, "linen", center=(0.0, 0.76, 0.0)))
    m.merge(box(1.02, 0.22, 1.02, "linen", center=(0.0, 0.65, 0.0)))
    m.merge(cylinder(0.05, 0.05, 0.54, "dark_wood", 6, "y", (0.0, 0.27, 0.0)))
    for a in range(4):
        x, z = math.sin(a * math.pi / 2), math.cos(a * math.pi / 2)
        m.merge(cylinder(0.11, 0.11, 0.015, "porcelain", 10, "y", (x * 0.3, 0.79, z * 0.3)))
        m.merge(cylinder(0.03, 0.03, 0.14, "glass", 6, "y", (x * 0.3 + z * 0.18, 0.85, z * 0.3 - x * 0.18)))
        cx, cz = x * 0.75, z * 0.75
        m.merge(box(0.42, 0.05, 0.42, "velvet", center=(cx, 0.46, cz)))
        back = box(0.42, 0.5, 0.05, "dark_wood", center=(0.0, 0.73, 0.2))
        m.merge(back.transformed(translate(cx, 0.0, cz), rot_y(a * math.pi / 2)))
        for lx in (-0.18, 0.18):
            for lz in (-0.18, 0.18):
                leg = box(0.04, 0.44, 0.04, "dark_wood", center=(lx, 0.22, lz))
                m.merge(leg.transformed(translate(cx, 0.0, cz), rot_y(a * math.pi / 2)))
    return _one("dining_table", m)


# tavern

def bar_counter():
    """A pub's bar (back on z = 0): the back-bar of bottles and a mirror
    against the wall, the counter in front with brass taps, a foot rail."""
    m = Mesh()
    w = 4.0
    m.merge(box(w, 0.9, 0.5, {"default": "bar_wood", "top": "countertop"}, center=(0.0, 0.45, 0.25)))
    m.merge(box(w, 1.3, 0.25, {"front": "bottles", "default": "bar_wood"}, center=(0.0, 1.65, 0.13)))
    m.merge(box(w, 0.1, 0.35, "bar_wood", center=(0.0, 2.35, 0.17)))
    m.merge(box(w, 1.05, 0.65, {"default": "bar_wood", "top": "bar_wood"}, center=(0.0, 0.525, 1.55)))
    m.merge(box(w + 0.1, 0.06, 0.8, "bar_wood", center=(0.0, 1.08, 1.55)))
    m.merge(cylinder(0.03, 0.03, w, "brass", 6, "x", (0.0, 0.2, 1.95)))
    for k in range(4):
        x = -0.9 + k * 0.6
        m.merge(box(0.08, 0.3, 0.08, "brass", center=(x, 1.25, 1.45)))
        m.merge(box(0.05, 0.12, 0.12, "dark_wood", center=(x, 1.45, 1.47)))
    for x in (-1.6, 1.3):
        m.merge(cylinder(0.035, 0.03, 0.15, "glass", 6, "y", (x, 1.19, 1.6)))
    return _one("bar_counter", m)


def bar_stool():
    m = Mesh()
    m.merge(cylinder(0.19, 0.19, 0.08, "leather", 10, "y", (0.0, 0.76, 0.0)))
    m.merge(cylinder(0.035, 0.035, 0.72, "brass", 6, "y", (0.0, 0.36, 0.0)))
    m.merge(cylinder(0.2, 0.2, 0.03, "brass", 10, "y", (0.0, 0.015, 0.0)))
    m.merge(cylinder(0.16, 0.16, 0.02, "brass", 10, "y", (0.0, 0.3, 0.0)))
    return _one("bar_stool", m)


def pub_table():
    """A round dark table with three stools."""
    m = Mesh()
    m.merge(cylinder(0.38, 0.38, 0.05, "bar_wood", 12, "y", (0.0, 0.74, 0.0)))
    m.merge(cylinder(0.05, 0.05, 0.7, "dark_wood", 6, "y", (0.0, 0.36, 0.0)))
    m.merge(cylinder(0.25, 0.25, 0.04, "dark_wood", 10, "y", (0.0, 0.02, 0.0)))
    for a in range(3):
        x, z = math.sin(a * TAU / 3) * 0.62, math.cos(a * TAU / 3) * 0.62
        m.merge(cylinder(0.17, 0.17, 0.05, "pub_carpet", 10, "y", (x, 0.46, z)))
        for k in range(3):
            lx, lz = x + math.sin(k * TAU / 3) * 0.12, z + math.cos(k * TAU / 3) * 0.12
            m.merge(box(0.035, 0.44, 0.035, "dark_wood", center=(lx, 0.22, lz)))
    m.merge(cylinder(0.04, 0.035, 0.16, "bottle_green", 6, "y", (0.1, 0.85, -0.05)))
    return _one("pub_table", m)


def booth():
    """A booth (back on z = 0, against the wall end-on): two high-backed
    benches facing each other across a table."""
    m = Mesh()
    for z, back in ((0.3, 0.06), (1.9, 2.14)):
        m.merge(box(1.4, 0.45, 0.5, "dark_wood", center=(0.0, 0.225, z)))
        m.merge(box(1.4, 0.1, 0.5, "leather", center=(0.0, 0.5, z)))
        m.merge(box(1.4, 1.2, 0.1, {"default": "dark_wood", "front": "leather", "back": "leather"},
                    center=(0.0, 0.85, back if back < 1 else back - 0.04)))
    m.merge(box(1.2, 0.05, 0.75, "bar_wood", center=(0.0, 0.74, 1.1)))
    m.merge(box(0.1, 0.72, 0.1, "dark_wood", center=(0.0, 0.36, 1.1)))
    return _one("booth", m)


def dartboard():
    """A dartboard on a dark cabinet (back on z = 0), a throw line on the floor."""
    m = Mesh()
    m.merge(box(0.8, 0.8, 0.06, "dark_wood", center=(0.0, 1.73, 0.03)))
    m.merge(cylinder(0.23, 0.23, 0.05, "dartboard", 20, "z", (0.0, 1.73, 0.085),
                     cap_mats=("dartboard", "dark_wood")))
    m.merge(box(0.6, 0.008, 0.04, "brass", center=(0.0, 0.004, 2.37)))
    return _one("dartboard", m)


def pool_table():
    """A pool table: green felt, cushions, pockets, turned legs, two cues on it."""
    m = Mesh()
    w, d = 2.2, 1.2
    m.merge(box(w, 0.2, d, {"default": "bar_wood", "top": "felt_green"}, center=(0.0, 0.72, 0.0)))
    for x0, x1, z0, z1 in ((-w / 2, w / 2, -d / 2, -d / 2 + 0.1), (-w / 2, w / 2, d / 2 - 0.1, d / 2),
                           (-w / 2, -w / 2 + 0.1, -d / 2, d / 2), (w / 2 - 0.1, w / 2, -d / 2, d / 2)):
        m.merge(box(x1 - x0, 0.07, z1 - z0, "bar_wood", center=((x0 + x1) / 2, 0.855, (z0 + z1) / 2)))
    for x in (-w / 2 + 0.12, 0.0, w / 2 - 0.12):
        for z in (-d / 2 + 0.12, d / 2 - 0.12):
            m.merge(cylinder(0.06, 0.06, 0.01, "rubber", 8, "y", (x, 0.826, z)))
    for x in (-w / 2 + 0.2, w / 2 - 0.2):
        for z in (-d / 2 + 0.2, d / 2 - 0.2):
            m.merge(cylinder(0.08, 0.06, 0.62, "dark_wood", 8, "y", (x, 0.31, z)))
    for k, (x, z) in enumerate(((0.3, 0.1), (0.4, -0.15), (0.5, 0.05), (-0.6, 0.0))):
        m.merge(cylinder(0.03, 0.03, 0.06, ("paint_red", "paint_yellow", "car_blue", "white_paint")[k], 8, "y",
                         (x, 0.85, z)))
    m.merge(cylinder(0.012, 0.012, 1.45, "oak", 6, "x", (0.0, 0.84, 0.35)))
    return _one("pool_table", m)


def fireplace():
    """A brick fireplace (back on z = 0): the hearth, a glowing fire, an oak mantel."""
    m = Mesh()
    for x in (-0.7, 0.7):
        m.merge(box(0.4, 1.2, 0.5, "brick", center=(x, 0.6, 0.25)))
    m.merge(box(1.8, 0.4, 0.5, "brick", center=(0.0, 1.4, 0.25)))
    m.merge(box(1.0, 1.2, 0.05, "panel_dark", center=(0.0, 0.6, 0.03)))
    m.merge(box(2.0, 0.12, 0.6, "oak", center=(0.0, 1.66, 0.3)))
    m.merge(box(2.0, 0.08, 0.7, "stone", center=(0.0, 0.04, 0.55)))
    for k in range(3):
        m.merge(cylinder(0.07, 0.07, 0.6, "bark", 6, "x", (0.0, 0.17 + 0.1 * k, 0.25 - 0.06 * k)))
    m.merge(box(0.5, 0.25, 0.15, "glow", center=(0.0, 0.3, 0.25)))
    return _one("fireplace", m)


def keg_stack():
    """Steel kegs in the cellar, a crate of bottles on top."""
    m = Mesh()
    for k, (x, z) in enumerate(((-0.25, -0.25), (0.25, -0.25), (-0.25, 0.25), (0.25, 0.25))):
        m.merge(cylinder(0.2, 0.2, 0.6, "steel", 10, "y", (x, 0.3, z)))
        m.merge(cylinder(0.21, 0.21, 0.04, "chrome", 10, "y", (x, 0.15, z)))
    m.merge(box(0.5, 0.3, 0.35, "crate", center=(0.0, 0.75, 0.0)))
    return _one("keg_stack", m)


def inn_sign():
    """A blank hanging sign on an iron bracket (bracket on z = 0, hanging out along +z)."""
    m = Mesh()
    m.merge(box(0.06, 0.06, 1.2, "gunmetal", center=(0.0, 0.0, 0.6)))
    m.merge(box(0.04, 0.5, 0.04, "gunmetal", center=(0.0, -0.25, 0.08)))
    m.merge(box(0.05, 0.75, 0.9, {"default": "dark_wood", "left": "painting_land", "right": "painting_land"},
                center=(0.0, -0.5, 0.65)))
    return _one("inn_sign", m, "prop")


FURNITURE = {f.__name__: f for f in (
    mess_table, serving_counter, visiting_booth, guard_console, shower_stall, washing_machine, steel_bunk,
    watchtower, pullup_bars, painting_land, painting_abstract, display_plinth, artefact_case, mineral_case,
    fossil_skeleton, rope_barrier, museum_bench, gift_shelf, microscope_bench, specimen_shelf, server_cabinet,
    flow_cabinet, safety_shower, periodic_board, centrifuge, pew, altar, pulpit, organ, font, candle_stand,
    choir_stall, bell, pallet_rack, wrapped_pallet, carton_stack, forklift, pallet_jack, packing_table,
    turnstiles, slat_wall, luggage_trolley, dining_table, bar_counter, bar_stool, pub_table, booth, dartboard,
    pool_table, fireplace, keg_stack, inn_sign)}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    if name in FURNITURE:
        return FURNITURE[name]()
    return E.piece(name)


def piece(name):
    """A piece by name: this kit's (PIECES), or the emergency, school, mall or modern kit's."""
    return _piece(name)


# --------------------------------------------------------------------------- rooms

def _use(p, *names):
    for n in names:
        if (n, 0) not in p.cache:
            p.register(n, _piece(n))


_spot, _seat_at = M._spot, M._seat_at


def _walls(p, name, sides, w, d, step=2.1, margin=0.3):
    _use(p, name)
    k = 0
    for s in sides:
        length = w if s in "ns" else d
        for t in range(int((length - 2 * margin) // step)):
            if p.wall(name, s, -length / 2 + step / 2 + margin + t * step, k=k % 3):
                k += 1
    return k


def _grid(p, name, w, d, sx, sz, turn=0.0, margin=1.2, seats=None):
    """`name` in rows across the room, `sx` by `sz` apart."""
    _use(p, name)
    k = 0
    z = -d / 2 + margin + sz / 2
    while z <= d / 2 - margin:
        x = -w / 2 + margin + sx / 2
        while x <= w / 2 - margin:
            if p.put(name, (x, 0.0, z), turn, k=k % 3):
                k += 1
                for ox, oz in seats or ():
                    _spot(p, "seats", x + ox, z + oz, turn)
            x += sx
        z += sz
    return k


def _keeper(p, got, back=0.8):
    if got:
        (x, _, z), t = got
        p.spots["keeper"] = [round(x - math.sin(t) * back, 3), 0.0, round(z - math.cos(t) * back, 3), round(t, 4)]


# prison

def _f_prison_cell(p, w, d, rng):
    _use(p, "steel_bunk", "cell_toilet")
    got = p.wall("steel_bunk", "n" if d >= w else "w", 0.0)
    if got:
        (x, _, z), turn = got
        p.spots["beds"].append([round(x + math.sin(turn) * 0.4, 3), 0.56, round(z + math.cos(turn) * 0.4, 3),
                                round(turn, 4)])
    p.wall("cell_toilet", "e", 0.3)


def _f_cell_corridor(p, w, d, rng):
    _use(p, "extinguisher")
    p.wall("extinguisher", "e" if w > d else "n", 0.0)


def _f_mess_hall(p, w, d, rng):
    _use(p, "serving_counter")
    got = p.wall("serving_counter", "n" if w >= d else "w", 0.0)
    _keeper(p, got, -0.2)
    seats = [(sx, sz) for sx in (-0.5, 0.5) for sz in (-0.65, 0.65)]
    _grid(p, "mess_table", w, d - 1.2, 2.6, 2.2, 0.0, 1.0, seats)


def _f_visiting_room(p, w, d, rng):
    _use(p, "visiting_booth", "holding_bench", "vending")
    got = p.wall("visiting_booth", "n", 0.0)
    if got:
        (x, _, z), t = got
        for k in range(3):
            _spot(p, "seats", x - 1.0 + k, z + 1.7, t + math.pi)
    p.wall("holding_bench", "s", w / 4)
    p.wall("vending", "w", 0.0)


def _f_guard_office(p, w, d, rng):
    _use(p, "guard_console", "filing_cabinet", "lockers", "corkboard")
    got = p.wall("guard_console", "n", 0.0)
    _seat_at(p, got, 1.15)
    p.wall("lockers", "e", 0.0)
    p.wall("filing_cabinet", "w", -d / 4)
    p.wall("corkboard", "s", w / 4)


def _f_shower_room(p, w, d, rng):
    _walls(p, "shower_stall", ["n"], w, d, step=1.1, margin=0.2)
    _use(p, "holding_bench")
    p.wall("holding_bench", "s", 0.0)


def _f_laundry(p, w, d, rng):
    _walls(p, "washing_machine", ["n"], w, d, step=0.95, margin=0.2)
    _use(p, "packing_table", "carton_stack")
    p.wall("packing_table", "e" if d > 3 else "s", 0.0)


def _f_prison_lobby(p, w, d, rng):
    _use(p, "front_counter", "holding_bench", "turnstiles", "plant")
    got = p.free("front_counter", (0.0, -d / 2 + 1.4), 0.0)
    _keeper(p, got)
    got = p.wall("holding_bench", "w", d / 6)
    if got:
        _spot(p, "seats", got[0][0], got[0][2], got[1])


def _f_intake(p, w, d, rng):
    _use(p, "front_counter", "height_wall", "holding_bench", "lockers")
    p.wall("height_wall", "n", -w / 4)
    got = p.free("front_counter", (w / 6, d / 6), math.pi / 2)
    _keeper(p, got)
    p.wall("holding_bench", "w", d / 4)
    p.wall("lockers", "e", -d / 3)


def _f_control_room(p, w, d, rng):
    _use(p, "guard_console", "server_cabinet")
    for k, s in enumerate(("n", "w")):
        got = p.wall("guard_console", s, 0.0, k=k)
        _seat_at(p, got, 1.15)
    p.wall("server_cabinet", "e", 0.0)


def _f_infirmary(p, w, d, rng):
    _use(p, "hospital_bed", "med_cart", "basin", "desk", "office_chair")
    for k, at in enumerate((-w / 4, w / 4)):
        got = p.wall("hospital_bed", "n", at, k=k)
        if got:
            (x, _, z), t = got
            p.spots["beds"].append([round(x, 3), 0.65, round(z + 1.1, 3), round(t, 4)])
    p.wall("basin", "e", 0.0)
    got = p.wall("desk", "s", -w / 4)
    _seat_at(p, got, 0.7)


# museum

def _hang(p, w, d, sides, names=("painting_land", "painting_abstract"), step=2.6):
    _use(p, *names)
    k = 0
    for s in sides:
        length = w if s in "ns" else d
        for t in range(int((length - 0.8) // step)):
            name = names[(k + t) % len(names)]
            if p.wall(name, s, -length / 2 + step / 2 + 0.4 + t * step, k=k % 3):
                k += 1


def _f_art_gallery(p, w, d, rng):
    """Paintings round the walls, a bench or two down the middle."""
    _hang(p, w, d, ("n", "e", "w") if d < w else ("n", "s"))
    _use(p, "museum_bench", "rope_barrier")
    for k, x in enumerate((-w / 5, w / 5) if w > 8 else (0.0,)):
        got = p.free("museum_bench", (x, 0.0), 0.0, k=k)
        if got:
            _spot(p, "seats", got[0][0], got[0][2], math.pi)


def _f_sculpture_hall(p, w, d, rng):
    _use(p, "display_plinth", "sculpture", "rope_barrier", "museum_bench")
    p.free("sculpture", (0.0, -d / 8))
    _grid(p, "display_plinth", w, d, 2.4, 2.4, 0.0, 1.0)
    _hang(p, w, d, ("n",), ("painting_abstract",), 3.2)


def _f_fossil_hall(p, w, d, rng):
    _use(p, "fossil_skeleton", "rope_barrier", "artefact_case", "museum_bench")
    p.free("fossil_skeleton", (0.0, -0.2), 0.0 if w >= d else math.pi / 2)
    for k, x in enumerate((-w / 2 + 1.0, w / 2 - 1.0)):
        p.free("rope_barrier", (x * 0.6, d / 2 - 1.2), 0.0, k=k)
    _walls(p, "artefact_case", ["n"], w, d, step=2.4)


def _f_mineral_room(p, w, d, rng):
    _use(p, "mineral_case", "artefact_case")
    _grid(p, "mineral_case", w, d, 2.4, 2.0, 0.0, 1.1)
    _walls(p, "artefact_case", ["n"], w, d, step=2.4)


def _f_artefact_room(p, w, d, rng):
    _walls(p, "artefact_case", ["n", "e", "w"], w, d, step=2.2)
    _use(p, "display_plinth", "museum_bench")
    p.free("display_plinth", (0.0, 0.0))
    p.free("museum_bench", (0.0, d / 4))


def _f_print_room(p, w, d, rng):
    _hang(p, w, d, ("n", "e", "w"), ("painting_land",), 2.0)
    _use(p, "mineral_case")
    p.free("mineral_case", (0.0, 0.0))


def _f_museum_lobby(p, w, d, rng):
    _use(p, "ticket_counter", "rope_barrier", "plant", "museum_bench")
    got = p.free("ticket_counter", (-w / 4, -d / 2 + 1.5), 0.0)
    _keeper(p, got)
    for k in range(2):
        p.free("rope_barrier", (w / 6, -0.5 + 1.3 * k), 0.0, k=k)
    p.free("plant", (w / 2 - 0.6, d / 2 - 0.7))


def _f_gift_shop(p, w, d, rng):
    _walls(p, "gift_shelf", ["n", "w"], w, d, step=2.0)
    _use(p, "display_table", "counter")
    got = p.wall("counter", "e", 0.0)
    _keeper(p, got, -0.5)
    p.free("display_table", (-w / 6, d / 6))


def _f_conservation_lab(p, w, d, rng):
    _use(p, "workbench", "microscope_bench", "artefact_case", "flow_cabinet")
    got = p.wall("microscope_bench", "n", 0.0)
    _seat_at(p, got, 1.0)
    p.free("workbench", (0.0, d / 6))
    p.wall("artefact_case", "e", 0.0)


def _f_archive(p, w, d, rng):
    _walls(p, "storage_rack", ["n", "e", "w"], w, d, step=1.9)
    _use(p, "library_table")
    p.free("library_table", (0.0, 0.4))


# lab

def _f_wet_lab(p, w, d, rng):
    """Island benches, sinks at the walls, microscopes, a safety shower."""
    _use(p, "lab_bench", "sink_unit", "microscope_bench", "safety_shower", "periodic_board", "centrifuge")
    k = 0
    for x in ((-w / 4, w / 4) if w > 7 else (0.0,)):
        got = p.free("lab_bench", (x, 0.3), 0.0, k=k)
        if got:
            k += 1
            _spot(p, "work", got[0][0], got[0][2] + 0.75, math.pi)
    got = p.wall("microscope_bench", "n", -w / 5)
    _seat_at(p, got, 1.05)
    p.wall("sink_unit", "n", w / 3)
    p.wall("safety_shower", "e", d / 4)
    p.wall("periodic_board", "w", 0.0)
    p.free("centrifuge", (w / 2 - 0.8, -d / 2 + 1.5))


def _f_fume_lab(p, w, d, rng):
    _walls(p, "fume_hood", ["n"], w, d, step=1.9, margin=0.4)
    _use(p, "lab_bench", "safety_shower", "sink_unit")
    got = p.free("lab_bench", (0.0, d / 6), 0.0)
    if got:
        _spot(p, "work", got[0][0], got[0][2] + 0.75, math.pi)
    p.wall("safety_shower", "e", 0.0)
    p.wall("sink_unit", "w", 0.0)


def _f_cold_room(p, w, d, rng):
    _walls(p, "fridge", ["n", "e", "w"], w, d, step=0.9, margin=0.2)


def _f_specimen_store(p, w, d, rng):
    _walls(p, "specimen_shelf", ["n", "e", "w"], w, d, step=1.95)


def _f_server_room(p, w, d, rng):
    _use(p, "server_cabinet")
    _grid(p, "server_cabinet", w, d, 1.5, 2.4, 0.0, 0.8)


def _f_clean_room(p, w, d, rng):
    _walls(p, "flow_cabinet", ["n"], w, d, step=1.8, margin=0.3)
    _use(p, "lab_bench", "centrifuge")
    got = p.free("lab_bench", (0.0, d / 5), 0.0)
    if got:
        _spot(p, "work", got[0][0], got[0][2] + 0.75, math.pi)
    p.free("centrifuge", (w / 2 - 0.7, d / 2 - 0.7))


def _f_airlock(p, w, d, rng):
    _use(p, "holding_bench", "lockers")
    p.wall("holding_bench", "w", 0.0)


def _f_changing_room(p, w, d, rng):
    _walls(p, "lockers", ["n"], w, d, step=1.0, margin=0.2)
    _use(p, "holding_bench")
    p.free("holding_bench", (0.0, d / 6))


def _f_lab_lobby(p, w, d, rng):
    _use(p, "reception_desk", "turnstiles", "plant", "lobby_sofa")
    got = p.free("reception_desk", (0.0, -d / 2 + 1.6), 0.0)
    _keeper(p, got, 0.75)
    p.free("plant", (w / 2 - 0.6, d / 2 - 0.7))
    got = p.wall("lobby_sofa", "w", d / 6)
    if got:
        _spot(p, "seats", got[0][0], got[0][2], got[1])


# church

def _f_nave(p, w, d, rng):
    """Two blocks of pews facing east either side of the aisle, a pulpit and
    a lectern at the east end."""
    _use(p, "pew", "pulpit", "lectern", "candle_stand")
    turn = math.pi / 2                       # facing +x, the chancel
    aisle = 1.6
    k = 0
    x = -w / 2 + 1.6
    while x < w / 2 - 2.6:
        for side in (-1, 1):
            z = side * (aisle / 2 + 1.5)
            if p.put("pew", (x, 0.0, z), turn, k=k % 3):
                k += 1
                for s in (-1.0, 0.0, 1.0):
                    _spot(p, "seats", x + 0.1, z + s, turn)
        x += 1.15
    p.free("pulpit", (w / 2 - 1.2, -d / 2 + 1.2), turn)
    p.free("lectern", (w / 2 - 1.0, d / 2 - 1.2), -turn)
    p.wall("candle_stand", "w", d / 2 - 1.0)


def _f_chancel(p, w, d, rng):
    _use(p, "altar", "choir_stall", "organ")
    got = p.wall("altar", "e", 0.0)
    _keeper(p, got, -0.6)
    p.wall("choir_stall", "n", 0.0)
    p.wall("choir_stall", "s", 0.0, k=1)


def _f_narthex(p, w, d, rng):
    _use(p, "font", "corkboard", "holding_bench")
    p.free("font", (0.0, d / 2 - 1.2))
    p.wall("corkboard", "e", -d / 3)


def _f_vestry(p, w, d, rng):
    _use(p, "wardrobe", "desk", "chair")
    p.wall("wardrobe", "e", 0.0)
    got = p.wall("desk", "n", -w / 4)
    _seat_at(p, got, 0.7)


def _f_side_chapel(p, w, d, rng):
    _use(p, "candle_stand", "organ", "pew")
    p.wall("organ", "e", 0.0)
    p.wall("candle_stand", "s", w / 4)


# warehouse

def _f_warehouse_hall(p, w, d, rng):
    """Aisles of racking north to south across the floor (clear of the docks
    along the north wall and the drive-in), forklifts and pallets in the
    gaps."""
    _use(p, "pallet_rack", "wrapped_pallet", "forklift", "pallet_jack", "carton_stack")
    p.keep_out(-w / 2, -d / 2, w / 2, -d / 2 + 4.0)            # the dock apron inside
    p.keep_out(-w / 2, -1.5, -w / 2 + 3.0, 1.5)                 # the drive-in
    k = 0
    x = -w / 2 + 4.0
    while x < w / 2 - 1.5:
        z = -d / 2 + 5.6
        while z < d / 2 - 1.0:
            for turn, dx in ((-math.pi / 2, -0.0), (math.pi / 2, 0.0)):
                if p.put("pallet_rack", (x + (-0.0 if turn < 0 else 2.3), 0.0, z), turn, k=k % 3):
                    k += 1
            z += 3.0
        x += 5.8
    for j, name in enumerate(("forklift", "wrapped_pallet", "pallet_jack", "wrapped_pallet", "carton_stack")):
        p.free(name, (-w / 2 + 2.5 + j * 2.6, -d / 2 + 2.0), rng.uniform(-0.3, 0.3), k=j % 3)


def _f_dock_office(p, w, d, rng):
    _use(p, "desk", "office_chair", "filing_cabinet", "corkboard", "packing_table")
    got = p.wall("desk", "e", 0.0)
    _seat_at(p, got, 0.7)
    p.wall("filing_cabinet", "n", 0.0)
    p.wall("packing_table", "s", 0.0)


def _f_storage_unit(p, w, d, rng):
    _use(p, "carton_stack", "wrapped_pallet", "storage_rack", "bookshelf")
    n = rng.randint(0, 3)
    for k in range(n):
        p.free(rng.choice(["carton_stack", "carton_stack", "wrapped_pallet"]),
               (rng.uniform(-w / 4, w / 4), rng.uniform(-d / 3, 0.0)), rng.uniform(0, 1), k=k)
    if rng.random() < 0.5:
        p.wall("storage_rack", "n", 0.0)


def _f_storage_office(p, w, d, rng):
    _use(p, "counter", "storage_rack", "carton_stack", "plant")
    got = p.wall("counter", "e", 0.0)
    _keeper(p, got, -0.5)
    p.wall("storage_rack", "w", 0.0)


# lobby

def _f_grand_lobby(p, w, d, rng, hotel=False):
    _use(p, "reception_desk", "security_desk", "turnstiles", "slat_wall", "lobby_sofa", "coffee_table", "plant",
         "luggage_trolley", "armchair")
    got = p.free("reception_desk", (-w / 4, -d / 2 + 1.8), 0.0)
    _keeper(p, got, 0.75)
    if hotel:
        p.free("luggage_trolley", (-w / 4 + 2.2, -d / 2 + 1.4), 0.3)
        p.free("luggage_trolley", (-w / 4 - 2.2, -d / 2 + 1.4), -0.3, k=1)
    else:
        p.free("turnstiles", (w / 5, -d / 2 + 1.0), 0.0)
        p.free("security_desk", (w / 3, 0.4), math.pi / 2)
    p.wall("slat_wall", "w", 0.0)
    p.wall("slat_wall", "e", 0.0, k=1)
    got = p.free("lobby_sofa", (w / 6 if hotel else -w / 6, d / 6), math.pi)
    if got:
        _spot(p, "seats", got[0][0], got[0][2], 0.0)
    p.free("coffee_table", (w / 6 if hotel else -w / 6, d / 6 - 1.0))
    for k, (x, z) in enumerate(((-w / 2 + 0.7, d / 2 - 0.8), (w / 2 - 0.7, d / 2 - 0.8))):
        p.put("plant", (x, 0.0, z), 0.0, k=k)


def _f_office_lobby(p, w, d, rng):
    _f_grand_lobby(p, w, d, rng, False)


def _f_hotel_lobby(p, w, d, rng):
    _f_grand_lobby(p, w, d, rng, True)


def _f_restaurant(p, w, d, rng):
    _use(p, "dining_table", "plant", "cafe_counter")
    seats = [(math.sin(a * math.pi / 2) * 0.75, math.cos(a * math.pi / 2) * 0.75) for a in range(4)]
    _grid(p, "dining_table", w, d, 2.6, 2.6, 0.0, 0.9, seats)
    p.wall("plant", "w", 0.0)


def _bar(p, w, d):
    """The bar against the first wall it fits (the back wall first), the
    keeper behind it, stools along its front. Returns the wall's side."""
    for side, at in (("n", -w / 5), ("n", w / 5), ("n", 0.0), ("w", 0.0), ("e", 0.0), ("s", 0.0)):
        got = p.wall("bar_counter", side, at)
        if got:
            break
    else:
        return None
    (x, _, z), t = got
    fx, fz = math.sin(t), math.cos(t)          # out from the wall
    rx, rz = fz, -fx                           # along it
    p.spots["keeper"] = [round(x + fx * 0.75, 3), 0.0, round(z + fz * 0.75, 3), round(t + math.pi, 4)]
    for k in range(4):
        a = -1.35 + 0.9 * k
        sx, sz = x + rx * a + fx * 2.3, z + rz * a + fz * 2.3
        if p.put("bar_stool", (sx, 0.0, sz), 0.0, k=k % 3):
            _spot(p, "seats", sx, sz, t + math.pi)
    return side


def _f_hotel_bar(p, w, d, rng):
    _use(p, "bar_counter", "bar_stool", "armchair", "coffee_table", "pub_table")
    _bar(p, w, d)
    p.free("pub_table", (w / 4, d / 4))
    p.free("pub_table", (-w / 4, d / 4), 0.0, k=1)


def _f_guest_room(p, w, d, rng):
    _use(p, "bed_double", "wardrobe", "desk", "chair", "wall_tv", "armchair", "plant")
    got = p.wall("bed_double", "n", 0.0)
    if got:
        (x, _, z), t = got
        p.spots["beds"].append([round(x, 3), 0.55, round(z + 1.0, 3), round(t, 4)])
    p.wall("wardrobe", "w", d / 4)
    got = p.wall("desk", "e", d / 6)
    _seat_at(p, got, 0.7)
    p.wall("wall_tv", "e", -d / 4)
    p.free("armchair", (-w / 4, d / 3), math.pi * 0.75)


def _f_linen_room(p, w, d, rng):
    _walls(p, "storage_rack", ["n", "e", "w"], w, d, step=1.9)


def _f_luggage_room(p, w, d, rng):
    _use(p, "luggage_trolley", "storage_rack")
    p.free("luggage_trolley", (0.0, 0.0))
    p.wall("storage_rack", "n", 0.0)


# tavern

def _f_bar_room(p, w, d, rng):
    """The bar along the back wall with stools at it, tables and booths, a
    dartboard and a pool table."""
    _use(p, "bar_counter", "bar_stool", "pub_table", "booth", "dartboard", "pool_table", "piano")
    side = _bar(p, w, d)
    for k, at in enumerate((-d / 6, d / 4)):
        got = p.wall("booth", "e" if side == "w" else "w", at, k=k)
        if got:
            (x, _, z), t = got
            _spot(p, "seats", x + 0.3, z - 0.8, t)
    p.wall("dartboard", "e", -d / 4 if w > 10 else 0.0)
    p.free("pool_table", (w / 5, d / 6), 0.0)
    for k, (x, z) in enumerate(((-w / 6, d / 4), (w / 8, -d / 8), (0.0, d / 3))):
        got = p.free("pub_table", (x, z), 0.0, k=k)
        if got:
            gx, _, gz = got[0]
            for a in range(3):
                _spot(p, "seats", gx + math.sin(a * TAU / 3) * 0.62, gz + math.cos(a * TAU / 3) * 0.62,
                      a * TAU / 3 + math.pi)


def _f_snug(p, w, d, rng):
    _use(p, "fireplace", "armchair", "pub_table", "booth", "bookshelf")
    p.wall("fireplace", "e", 0.0)
    for k, z in enumerate((-d / 5, d / 5)):
        got = p.free("armchair", (w / 6, z), math.pi / 2 + (0.4 if z < 0 else -0.4), k=k)
        if got:
            _spot(p, "seats", got[0][0], got[0][2], got[1])
    p.free("pub_table", (-w / 8, d / 3))


def _f_cellar(p, w, d, rng):
    _use(p, "keg_stack", "storage_rack")
    k = 0
    for z in (-d / 4, d / 6):
        if p.free("keg_stack", (0.0, z), 0.0, k=k):
            k += 1
    p.wall("storage_rack", "w", 0.0)


FILLS = dict(E.FILLS, prison_cell=_f_prison_cell, cell_corridor=_f_cell_corridor, mess_hall=_f_mess_hall,
             visiting_room=_f_visiting_room, guard_office=_f_guard_office, shower_room=_f_shower_room,
             laundry=_f_laundry, prison_lobby=_f_prison_lobby, intake=_f_intake, control_room=_f_control_room,
             infirmary=_f_infirmary, library=SC._f_library, classroom=SC._f_classroom,
             art_gallery=_f_art_gallery, sculpture_hall=_f_sculpture_hall, fossil_hall=_f_fossil_hall,
             mineral_room=_f_mineral_room, artefact_room=_f_artefact_room, print_room=_f_print_room,
             museum_lobby=_f_museum_lobby, gift_shop=_f_gift_shop, cafe=M._f_cafe,
             conservation_lab=_f_conservation_lab, archive=_f_archive,
             wet_lab=_f_wet_lab, fume_lab=_f_fume_lab, cold_room=_f_cold_room, specimen_store=_f_specimen_store,
             server_room=_f_server_room, clean_room=_f_clean_room, airlock=_f_airlock,
             changing_room=_f_changing_room, lab_lobby=_f_lab_lobby, meeting_room=M._f_meeting,
             nave=_f_nave, chancel=_f_chancel, narthex=_f_narthex, vestry=_f_vestry, side_chapel=_f_side_chapel,
             warehouse_hall=_f_warehouse_hall, dock_office=_f_dock_office, warehouse_lobby=_f_storage_office,
             storage_unit=_f_storage_unit, storage_office=_f_storage_office,
             office_lobby=_f_office_lobby, hotel_lobby=_f_hotel_lobby, mail_room=M._f_mail_room,
             open_office=M._f_open_office, private_office=M._f_private_office, restaurant=_f_restaurant,
             hotel_bar=_f_hotel_bar, guest_room=_f_guest_room, linen_room=_f_linen_room,
             luggage_room=_f_luggage_room, bar_room=_f_bar_room, snug=_f_snug, cellar=_f_cellar)
for _hall in ("prison_hall", "museum_hall", "lab_hall", "storage_hall", "office_hall", "hotel_hall", "inn_hall"):
    FILLS[_hall] = E._f_hospital_hall


# --------------------------------------------------------------------------- styles

FLOORS = {
    "default": "floor_tile", "stairwell": "concrete", "utility": "concrete", "storeroom": "concrete",
    "washroom": "floor_tile", "kitchen": "kitchen_tile",
    "prison_cell": "prison_floor", "cell_corridor": "prison_floor", "prison_hall": "prison_floor",
    "mess_hall": "prison_floor", "shower_room": "bath_tile", "laundry": "prison_floor", "intake": "prison_floor",
    "visiting_room": "lino", "guard_office": "tile_dark", "control_room": "tile_dark", "prison_lobby": "terrazzo",
    "infirmary": "lino", "library": "carpet_tile", "classroom": "lino",
    "museum_hall": "terrazzo", "museum_lobby": "marble", "art_gallery": "parquet", "sculpture_hall": "terrazzo",
    "fossil_hall": "terrazzo", "mineral_room": "parquet", "artefact_room": "parquet", "print_room": "parquet",
    "gift_shop": "laminate", "cafe": "tile_dark", "conservation_lab": "lino", "archive": "carpet_grey",
    "lab_hall": "lino", "lab_lobby": "terrazzo", "wet_lab": "lino", "fume_lab": "lino", "cold_room": "tile_dark",
    "specimen_store": "lino", "server_room": "tile_dark", "clean_room": "lino", "airlock": "lino",
    "changing_room": "floor_tile", "office": "carpet_grey", "meeting_room": "carpet_tile",
    "break_room": "laminate",
    "narthex": "stone", "nave": "stone", "chancel": "marble", "vestry": "oak", "side_chapel": "stone",
    "warehouse_hall": "warehouse_floor", "dock_office": "tile_dark", "warehouse_lobby": "tile_dark",
    "storage_hall": "warehouse_floor", "storage_unit": "concrete", "storage_office": "tile_dark",
    "office_hall": "terrazzo", "office_lobby": "marble", "hotel_hall": "carpet_grey", "hotel_lobby": "marble",
    "open_office": "carpet_tile", "private_office": "carpet_grey", "mail_room": "tile_dark",
    "restaurant": "parquet", "hotel_bar": "parquet", "guest_room": "carpet_grey", "linen_room": "concrete",
    "luggage_room": "tile_dark",
    "bar_room": "pub_carpet", "snug": "pub_carpet", "cellar": "concrete", "inn_hall": "oak",
}
WALLS = {
    "stairwell": "block", "lift": "block", "utility": "block", "storeroom": "block", "washroom": "bath_tile",
    "kitchen": "kitchen_tile", "shower_room": "bath_tile", "cold_room": "wall_tile", "server_room": "paint_slate",
    "prison_cell": "prison", "cell_corridor": "prison", "prison_hall": "prison", "mess_hall": "prison",
    "laundry": "prison", "intake": "prison", "visiting_room": "prison", "control_room": "paint_slate",
    "clean_room": "cleanroom", "airlock": "cleanroom", "changing_room": "wall_tile",
    "narthex": "stone_wall", "nave": "stone_wall", "chancel": "stone_wall", "vestry": "wood_veneer",
    "side_chapel": "stone_wall",
    "warehouse_hall": "block", "storage_hall": "block", "storage_unit": "block", "cellar": "block",
    "office_lobby": "wood_veneer", "hotel_lobby": "wood_veneer", "bar_room": "wood_veneer", "snug": "wood_veneer",
    "inn_hall": "paint_cream", "art_gallery": "drywall", "sculpture_hall": "drywall", "print_room": "paint_slate",
}
PAINTS = ["paint_cream", "paint_sage", "paint_slate", "drywall"]
OUTER = {"prison": ["concrete", "brick"], "museum": ["render", "brick_buff"], "lab": ["cladding", "render"],
         "church": ["nave_stone"], "warehouse": ["cladding"], "lobby": ["cladding", "render", "brick"],
         "tavern": ["brick", "render"]}
LIGHT = {"prison": "strips", "museum": "panels", "lab": "panels", "church": "pendant", "warehouse": "strips",
         "lobby": "panels", "tavern": "pendant"}


def style_for(kind="prison", variant=None, seed=0, decay=None):
    """The walkable builder's style for one of the venues: painted block and
    polished concrete in a prison, parquet and white walls in a gallery,
    lino and clean-room panels in a lab, stone and stained glass in a
    church, block and power-floated concrete in a warehouse, marble and
    timber in a lobby, carpet and panelling in a pub."""
    variant = variant or VP.KINDS[kind][0]
    rng = H.rng_for(f"{kind}-style", variant, seed)
    prog = VP.VENUES[kind][variant]
    decay = prog.get("decay", 0.0) if decay is None or decay < 0 else decay
    inner_by = dict(WALLS)
    for k in sorted(set(VP.WIDTHS) | set(FILLS)):
        if k not in inner_by:
            inner_by[k] = rng.pick(PAINTS)
    floor = dict(FLOORS)
    st = dict(M.BASE)
    church = kind == "church"
    st.update(
        layout=LAYOUT, wall_fn=venue_wall, faces=FACES, fills=dict(FILLS), inner="drywall", inner_by=inner_by,
        floor=floor, frame="gunmetal", foundation="concrete", slab_edge="concrete", rail="steel", rail_top="steel",
        tread="concrete", post="concrete", lamp="light_panel", ceiling_mat="ceiling_tile",
        ceiling_by={k: "concrete" for k in ("stairwell", "utility", "storeroom", "warehouse_hall", "storage_hall",
                                            "storage_unit", "cellar", "prison_cell", "cell_corridor")},
        light=LIGHT[kind], light_by={"stairwell": None, "lift": None, "utility": None, "warehouse_hall": "strips",
                                     "storage_unit": None},
        shade="white_paint", glass="stained_glass" if church else "glass", lift_wall="steel",
        lift_floor="tile_dark", lift_back="mirror", lift_panel="lift_panel", two_faced=True, open_posts=False)
    if church:
        st["ceiling_mat"] = "oak"
        st["ceiling_by"] = {}
        st["lamp"] = "lamp_amber"
    if kind == "tavern":
        st["ceiling_mat"] = "plaster"
        st["lamp"] = "lamp_amber"
    if kind == "museum":
        st["ceiling_mat"] = "white_paint"
    if decay > 0:
        st["fills"] = {k: (E._ruined(v, decay) if H.rng_for("venue-decay", k, seed).random() < decay else v)
                       for k, v in st["fills"].items()}
    st["outer"] = [[rng.pick(OUTER[kind])] for _ in prog["heights"]]
    st["decay"] = decay
    return st


# --------------------------------------------------------------------------- outside

@functools.lru_cache(maxsize=16)
def venue_plan(kind="prison", variant=None, seed=0, decay=-1.0):
    return VP.generate(kind, variant, seed, decay)


def _pad(g, m, x0, z0, x1, z1, mat="paving"):
    g.merge(box(x1 - x0, 0.1, z1 - z0, mat, center=((x0 + x1) / 2, -0.06, (z0 + z1) / 2)))
    asm.box_collider(m, "grounds", (x0, -0.11, z0), (x1, -0.01, z1))


def _parking(g, m, x0, x1, z, depth, rng, cars=True, name="car"):
    _pad(g, m, x0, z, x1, z + depth, "asphalt")
    every = 2.6
    for k in range(int((x1 - x0) // every) + 1):
        g.merge(box(0.1, 0.012, 5.0, "road_white", center=(x0 + k * every, 0.0, z + depth - 3.0)))
    out = []
    if cars:
        for k in range(int((x1 - x0) // 9)):
            v = car(rng.pick(["sedan", "hatchback", "van", "sedan", "pickup"]), rng.randrange(1000))
            nm = f"{name}_{k + 1}"
            asm.place(m, v, (x0 + 2.6 * (1 + 3 * k) + 1.3, 0.0, z + depth - 3.0), math.pi, nm)
            out.append(nm)
    return out


def _fence(g, m, pts, h=4.0, name="fence"):
    """A wire fence on steel posts along the polyline `pts` (x, z)."""
    f = Mesh()
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        length = math.hypot(bx - ax, bz - az)
        ang = math.atan2(bx - ax, bz - az)
        seg = Mesh()
        seg.merge(box(0.02, h, length, "chainlink", center=(0.0, h / 2, length / 2)))
        for k in range(int(length // 3.0) + 1):
            seg.merge(cylinder(0.05, 0.05, h + 0.4, "gunmetal", 6, "y", (0.0, (h + 0.4) / 2, k * 3.0)))
        seg.merge(cylinder(0.03, 0.03, length, "steel", 5, "z", (0.0, h, length / 2)))
        for k in range(3):                    # strands of wire leaning in along the top
            seg.merge(cylinder(0.012, 0.012, length, "steel", 4, "z", (0.12 + 0.1 * k, h + 0.1 + 0.1 * k, length / 2)))
        f.merge(seg.transformed(translate(ax, 0.0, az), rot_y(ang)))
        lo_x, hi_x = min(ax, bx) - 0.05, max(ax, bx) + 0.05
        lo_z, hi_z = min(az, bz) - 0.05, max(az, bz) + 0.05
        asm.box_collider(m, name, (lo_x, 0.0, lo_z), (hi_x, h, hi_z))
    m.add(name, f)


def _trees(m, rng, spots, name="tree"):
    for k, (x, z) in enumerate(spots):
        asm.place(m, piece("campus_tree"), (x, 0.0, z), rng.uniform(0, TAU), f"{name}_{k + 1}")


def _prison_grounds(m, p, st, rng):
    x0, z0, x1, z1 = p.extent
    g = Mesh()
    yd = 22.0
    _pad(g, m, x1 + T, z0 - 6.0, x1 + T + yd, z1 + 6.0, "asphalt")                 # the yard
    for k in range(2):
        g.merge(box(0.1, 0.012, z1 - z0 + 8, "road_white", center=(x1 + T + 7 + 8 * k, 0.0, (z0 + z1) / 2)))
    _fence(g, m, [(x1 + T, z0 - 6.0), (x1 + T + yd, z0 - 6.0), (x1 + T + yd, z1 + 6.0), (x1 + T, z1 + 6.0)],
           4.5, "yard_fence")
    asm.place(m, piece("watchtower"), (x1 + T + yd - 2.5, 0.0, z0 - 3.5), math.pi * 1.25, "watchtower")
    asm.place(m, piece("pullup_bars"), (x1 + T + 6.0, 0.0, z1 + 3.5), 0.0, "pullup_bars")
    for k in range(2):
        asm.place(m, piece("mall_bench"), (x1 + T + 12 + k * 4.0, 0.0, z1 + 4.6), math.pi, f"yard_bench_{k + 1}")
    _pad(g, m, x0 - 6.0, z1 + T, x1 + T, z1 + T + 4.0)
    cars = _parking(g, m, x0 - 6.0, x1 + T, z1 + T + 4.0, 18.0, rng)
    _fence(g, m, [(x0 - 8.0, z1 + T + 22.5), (x1 + T + yd, z1 + T + 22.5)], 3.0, "front_fence")
    m.add("grounds", g)
    for k in range(3):
        asm.place(m, piece("lamp_post"), (x0 + 4 + k * (x1 - x0 - 8) / 2, 0.0, z1 + T + 3.0), 0.0, f"lamp_{k + 1}")
    return {"yard": [round(x1 + T, 3), round(z0 - 6.0, 3), round(x1 + T + yd, 3), round(z1 + 6.0, 3)],
            "cars": cars}


def _plaza(m, p, st, rng, trees=True, sculpture=False):
    x0, z0, x1, z1 = p.extent
    g = Mesh()
    _pad(g, m, x0 - 6.0, z1 + T, x1 + 6.0, z1 + T + 10.0)
    for x in (x0 - 4.0, x1 + 4.0):
        g.merge(box(3.0, 0.5, 10.0, {"top": "flowers", "default": "concrete"}, center=(x, 0.25, z1 + T + 5.0)))
    cars = _parking(g, m, x0 - 6.0, x1 + 6.0, z1 + T + 10.0, 18.0, rng)
    _pad(g, m, x0 - 6.0, z0 - T - 12.0, x1 + 6.0, z0 - T, "lawn")
    m.add("grounds", g)
    if trees:
        _trees(m, rng, [(x0 + 4 + k * 10, z0 - T - 6.0) for k in range(max(2, int((x1 - x0) // 10)))])
    if sculpture:
        asm.place(m, piece("sculpture"), ((x0 + x1) / 2 - 7.0, 0.0, z1 + T + 6.0), 0.0, "sculpture")
    for k in range(3):
        asm.place(m, piece("mall_bench"), ((x0 + x1) / 2 + 4.0 + k * 3.0, 0.0, z1 + T + 8.0), math.pi,
                  f"bench_{k + 1}")
    for k in range(2):
        asm.place(m, piece("lamp_post"), (x0 + 2 + k * (x1 - x0 - 4), 0.0, z1 + T + 9.0), 0.0, f"lamp_{k + 1}")
    return {"cars": cars}


def _canopy(m, p, depth=3.0, width=8.0, mat="panel_dark"):
    door = p.doors[0]
    ex, _, ez = p.edge(0, tuple(door["cell"]), door["side"])
    g = min(p.floors[0]["height"], 4.2)
    c = Mesh()
    c.merge(box(width, 0.3, depth, {"top": "roof_metal", "default": mat}, center=(ex + 1.0, g - 0.6, ez + depth / 2)))
    for x in (-width / 2 + 0.3, width / 2 - 0.3):
        c.merge(box(0.2, g - 0.75, 0.2, "steel", center=(ex + 1.0 + x, (g - 0.75) / 2, ez + depth - 0.3)))
        asm.box_collider(m, "canopy", (ex + 1.0 + x - 0.1, 0.0, ez + depth - 0.4), (ex + 1.0 + x + 0.1, g - 0.75,
                                                                                     ez + depth - 0.2))
    m.add("canopy", c)


def _church_outside(m, p, st, rng, grounds=True):
    """A steep slate roof, a bell tower at the west end (its bell a part,
    "bell"; the "ring" clip swings it), a path to the doors, a lawn with
    plain headstones, trees."""
    x0, z0, x1, z1 = p.extent
    y = p.floors[0]["height"]
    r = Mesh()
    H.gable_roof(r, x0 - T, z0 - T, x1 + T, z1 + T, y, (z1 - z0) * 0.55, "slate", "nave_stone", ridge="x",
                 overhang=0.5, rake=0.3, trim="dark_wood", under="oak")
    m.add("roof", r)
    asm.box_collider(m, "roof", (x0 - T, y - 0.1, z0 - T), (x1 + T, y + 0.1, z1 + T))
    tw = 4.4 if p.rows >= 8 else 3.4
    tx, tz = x0 - T - tw / 2, z1 - tw / 2                 # at the west end, south of the doors
    th = y + 6.0
    t = Mesh()
    belfry = th - 3.0                                 # solid up to here, then four piers round the bell
    t.merge(box(tw, belfry, tw, "nave_stone", center=(tx, belfry / 2, tz)))
    pier = 0.9
    for sx in (-1, 1):
        for sz in (-1, 1):
            t.merge(box(pier, 3.0, pier, "nave_stone",
                        center=(tx + sx * (tw - pier) / 2, belfry + 1.5, tz + sz * (tw - pier) / 2)))
    for s in (-1, 1):                                 # the parapets between the piers
        t.merge(box(tw - 2 * pier, 0.9, 0.3, "nave_stone", center=(tx, belfry + 0.45, tz + s * (tw - 0.3) / 2)))
        t.merge(box(0.3, 0.9, tw - 2 * pier, "nave_stone", center=(tx + s * (tw - 0.3) / 2, belfry + 0.45, tz)))
    t.merge(box(tw + 0.3, 0.3, tw + 0.3, "stone", center=(tx, th + 0.15, tz)))
    t.merge(cylinder(tw * 0.72, 0.0, 6.0, "slate", 4, "y", (0.0, th + 3.3, 0.0)).transformed(
        translate(tx, 0.0, tz), rot_y(math.pi / 4)))
    t.merge(cylinder(0.05, 0.05, 1.2, "brass", 5, "y", (tx, th + 6.8, tz)))
    m.add("tower", t)
    asm.box_collider(m, "tower", (tx - tw / 2, 0.0, tz - tw / 2), (tx + tw / 2, th, tz + tw / 2))
    m.add("bell", piece("bell").parts["body"].mesh, (tx, th - 0.35, tz))
    H.joint(m, "bell", "x", -0.7, 0.7)
    out = {"tower": [round(tx, 3), round(tz, 3), round(th, 3)], "cars": []}
    if not grounds:
        return out
    g = Mesh()
    _pad(g, m, x0 - 8.0, z0 - 10.0, x1 + 8.0, z1 + 12.0, "lawn")
    door = p.doors[0]
    ex, _, ez = p.edge(0, tuple(door["cell"]), door["side"])
    g.merge(box(ex - (x0 - 8.0), 0.02, 2.4, "gravel", center=((ex + x0 - 8.0) / 2, -0.005, ez)))   # the path west
    m.add("grounds", g)
    stones = Mesh()
    for k in range(int((x1 - x0) // 2.0)):
        for row in range(2):
            if rng.random() < 0.7:
                x, z = x0 + 2.0 + k * 2.0, z1 + 4.0 + row * 3.0
                hgt = rng.uniform(0.6, 1.0)
                stones.merge(box(0.6, hgt, 0.12, "stone", center=(x, hgt / 2, z)))
    m.add("headstones", stones)
    _trees(m, rng, [(x1 + 5.0, z0 - 5.0), (x1 + 5.0, z1 + 8.0), (x0 - 6.0, z1 + 9.0)])
    return out


def _warehouse_outside(m, p, st, rng, grounds=True):
    """A shallow metal roof; along the north the dock apron, a roll shutter
    rolled up over each dock, bumpers, trailers backed up; a car park by the
    office; a fence round the yard."""
    x0, z0, x1, z1 = p.extent
    y = p.floors[-1]["y"] + p.floors[-1]["height"]
    if p.meta["docks"]:
        r = Mesh()
        H.gable_roof(r, x0 - T, z0 - T, x1 + T, z1 + T, y, 1.6, "roof_metal", "cladding", ridge="x",
                     overhang=0.4, rake=0.3, trim="gunmetal", under="concrete")
        m.add("roof", r)
        asm.box_collider(m, "roof", (x0 - T, y - 0.1, z0 - T), (x1 + T, y + 0.1, z1 + T))
    else:
        SC._roof(m, p, st, rng)
    g = Mesh()
    trailers = []
    shutters = []
    if p.meta["docks"]:
        if grounds:
            _pad(g, m, x0 - 4.0, z0 - T - 24.0, x1 + T + 4.0, z0 - T, "asphalt")
        front = Mesh()
        open_h = 3.2
        for k, (i0, i1) in enumerate(p.meta["docks"]):
            bx0, bx1 = p.x(i0) - C / 2, p.x(i1 - 1) + C / 2
            cx = (bx0 + bx1) / 2
            front.merge(box(bx1 - bx0, y - open_h, T, "cladding", center=(cx, open_h + (y - open_h) / 2,
                                                                           z0 - T / 2)))
            sh = Mesh()
            sh.merge(box(bx1 - bx0 - 0.2, 0.6, 0.1, "roll_shutter", center=(0.0, -0.3, 0.0)))
            nm = f"shutter_{k + 1}"
            m.add(nm, sh, (cx, open_h, z0 - T - 0.08))
            shutters.append(nm)
            for s in (-1, 1):
                front.merge(box(0.3, 0.4, 0.3, "rubber", center=(cx + s * 1.5, 1.0, z0 - T - 0.15)))
            if grounds:
                g.merge(box(bx1 - bx0, 0.012, 0.15, "paint_yellow", center=(cx, 0.0, z0 - T - 18.0)))
            if grounds and k % 2 == 0:
                v = car("truck", rng.randrange(1000))
                nm = f"truck_{k // 2 + 1}"
                asm.place(m, v, (cx, 0.0, z0 - T - 5.0), math.pi, nm)
                trailers.append(nm)
        m.add("dock_front", front)
        if grounds:
            lo = p.meta["drive_in"]
            _pad(g, m, x0 - 10.0, p.z(lo[0]) - C, x0 - T, p.z(lo[1] - 1) + C, "concrete")
    if not grounds:
        return {"trucks": [], "shutters": shutters, "cars": []}
    cars = _parking(g, m, x0 - 4.0, x1 + T + 4.0, z1 + T, 18.0, rng)
    m.add("grounds", g)
    for k in range(2):
        asm.place(m, piece("lamp_post"), (x0 + 4 + k * (x1 - x0 - 8), 0.0, z1 + T + 1.0), 0.0, f"lamp_{k + 1}")
    return {"trucks": trailers, "shutters": shutters, "cars": cars}


def _tavern_outside(m, p, st, rng, grounds=True):
    """A pitched tiled roof, the hanging sign over the door, a beer garden of
    picnic tables and kegs by the door."""
    x0, z0, x1, z1 = p.extent
    y = p.floors[-1]["y"] + p.floors[-1]["height"]
    r = Mesh()
    H.gable_roof(r, x0 - T, z0 - T, x1 + T, z1 + T, y, (z1 - z0) * 0.35, "slate", st["outer"][0][0]
                 if st["outer"][0][0] in ("brick", "render") else "brick", ridge="x", overhang=0.4, rake=0.3,
                 trim="dark_wood", under="oak")
    m.add("roof", r)
    asm.box_collider(m, "roof", (x0 - T, y - 0.1, z0 - T), (x1 + T, y + 0.1, z1 + T))
    door = p.doors[0]
    ex, _, ez = p.edge(0, tuple(door["cell"]), door["side"])
    asm.place(m, piece("inn_sign"), (ex - 1.6, 3.0, ez + 0.05), 0.0, "sign")
    if not grounds:
        return {"cars": []}
    g = Mesh()
    _pad(g, m, x0 - 2.0, z1 + T, x1 + 2.0, z1 + T + 3.0)
    _pad(g, m, x1 + T, z0 - 2.0, x1 + T + 12.0, z1 + T + 3.0, "lawn")
    m.add("grounds", g)
    for k in range(4):
        asm.place(m, piece("picnic_table"), (x1 + T + 3.5 + (k % 2) * 5.0, 0.0, z0 + 3.0 + (k // 2) * 6.0),
                  math.pi / 2, f"picnic_{k + 1}")
    asm.place(m, piece("keg_stack"), (ex + 3.5, 0.0, ez + 1.2), 0.0, "kegs")
    asm.place(m, piece("lamp_post"), (x0 - 1.0, 0.0, z1 + T + 2.0), 0.0, "lamp_1")
    return {"cars": []}


# --------------------------------------------------------------------------- the buildings

ROOF = {"prison": "flat", "museum": "flat", "lab": "flat", "lobby": "flat", "church": "church",
        "warehouse": "warehouse", "tavern": "tavern"}


def venue(kind="prison", variant=None, seed=0, decay=-1.0, furnished=True, outside=True):
    """A walkable venue of `kind` (see the module docstring)."""
    variant = variant or VP.KINDS[kind][0]
    p = venue_plan(kind, variant, seed, decay)
    st = style_for(kind, variant, seed, p.meta["decay"])
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_{kind}_{variant}_{seed}")
    rng = H.rng_for(f"{kind}-outside", variant, seed)
    extra = {}
    if ROOF[kind] == "flat":
        SC._roof(m, p, st, rng)
        if kind != "prison":
            _canopy(m, p)
    if kind == "church":
        extra = _church_outside(m, p, st, rng, outside)
    elif kind == "warehouse":
        extra = _warehouse_outside(m, p, st, rng, outside)
    elif kind == "tavern":
        extra = _tavern_outside(m, p, st, rng, outside)
    elif outside:
        if kind == "prison":
            extra = _prison_grounds(m, p, st, rng)
        else:
            extra = _plaza(m, p, st, rng, sculpture=kind == "museum")
    W._to_layout(m, LAYOUT)
    m.meta["variant"] = variant
    m.meta["venue"] = dict(p.meta, **extra)
    return m


def _builder(kind):
    def build(variant=None, seed=0, decay=-1.0, furnished=True, outside=True):
        return venue(kind, variant, seed, decay, furnished, outside)
    build.__name__ = kind
    build.__doc__ = f"A walkable {kind} (see the module docstring)."
    return build


prison, museum, lab, church, warehouse, lobby, tavern = (_builder(k) for k in VP.VENUES)


def furniture(variant="pew", seed=0):
    m = FURNITURE[variant]()
    W._to_layout(m, LAYOUT)
    m.name = f"venues_{variant}_{seed}"
    return m


def _clips(builder, named=None):
    """idle, "open" (every joint through its range and back) and, for the
    parts in `named` ({clip: part}), a clip of that part alone."""
    def run(variant, seed, **params):
        from .dungeon import _joint_frames
        m = builder(variant, seed, **params)
        out = _joint_frames(m)
        for clip, part in (named or {}).items():
            joints = [j for j in m.meta.get("joints", []) if j["part"] == part]
            if joints:
                solo = H.model(m.name, "building", LAYOUT)
                solo.parts, solo.meta = m.parts, dict(m.meta, joints=joints)
                out[clip] = _joint_frames(solo, name=clip)[clip]
        return out
    return run


_PARAMS = {"decay": Param(-1.0, -1.0, 1.0, "how run down (0 to 1; -1: the variant's own)"),
           "furnished": Param(True, doc="put the furniture in"),
           "outside": Param(True, doc="the grounds: car parks, the yard, the docks, the garden")}
_TAGS = {"prison": ("prison", "jail"), "museum": ("museum", "gallery"), "lab": ("lab", "science"),
         "church": ("church", "chapel"), "warehouse": ("warehouse", "storage"), "lobby": ("office", "hotel"),
         "tavern": ("tavern", "pub", "inn")}
for _kind, _build in zip(VP.VENUES, (prison, museum, lab, church, warehouse, lobby, tavern)):
    register("walkable", _kind, _build, VP.KINDS[_kind],
             ("walkable", "building", "modern", "interior") + _TAGS[_kind], LAYOUT,
             clips=_clips(_build, {"ring": "bell"} if _kind == "church" else None),
             params=dict(_PARAMS))
register("venues", "furniture", furniture, PIECES, ("furniture", "modern", "venues", "interior"), LAYOUT,
         clips=_clips(lambda v, s, **k: furniture(v, s), {"lift": "forks"}))
