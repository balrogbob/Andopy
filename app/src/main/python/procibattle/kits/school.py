"""Schools you can walk through, from the plans of procibattle.schoolplan
(atlas "school"), furnished, with their grounds.

  walkable/school   elementary: one storey of classrooms with table groups,
             cubbies, reading rugs and alphabet friezes, kindergarten
             rooms, art, music, a computer lab, a library, a multipurpose
             hall with a stage, a cafeteria and kitchen, the front office,
             the principal and the nurse; a fenced playground (a climbing
             frame, a slide, swings, a sandpit, hopscotch) and a bus loop;
             middle and high: two storeys, rows of desks, science labs,
             a workshop, a band room, lockers down the corridors, a gym two
             storeys high (court lines, hoops, bleachers, a scoreboard),
             locker rooms, an auditorium with a stage (high), the library
             upstairs, an outdoor court, bike racks, a car park and a
             school bus; college: three storeys of seminar rooms, a raked
             lecture hall, faculty offices, labs, a student lounge, a cafe,
             a study hall, a dance studio over the sports hall, and a quad
             of lawns, paths, trees and benches; abandoned: the high school
             gone to ruin (dead lights, stained ceilings, broken glass,
             toppled desks, debris, puddles, weeds, graffiti outside).
             Param `decay` (0 to 1) runs any of them down. Middle, high
             and college schools have a sports field behind the lawn (a
             track round an American football field with soccer goals
             under the goal posts: sports/field school_field; league
             stands at a college); `fields=False` leaves it out and
             meta["school"]["field"] gives its extent.
  school/furniture  each piece on its own (student_desk, lab_bench,
             lockers, bleachers, climbing_frame, ...)

    m = registry.build("walkable/school", "high", 2)
    m.meta["school"]["classrooms"]     # [[room id, kind, storey], ...]
    m.meta["spots"]["seats"]           # where pupils sit

School names on the signs are invented (schooltex.py).
"""

import functools
import math

from .. import assembly as asm
from .. import plan as P
from .. import schoolplan as SP
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, rot_z, sphere, translate
from ..registry import Param, register
from . import houses as H
from . import interiors as I
from . import mall as ML
from . import modern as M
from . import walkable as W
from .city import car, decal

LAYOUT = "school"
C = P.C
T = I.THICK
BANDS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]    # schooltex.SIGN_BANDS (no numpy here)
TIER = 2.2      # a lecture hall tier's depth


def _one(name, m, kind="furniture"):
    return H.one(name, m, kind, LAYOUT)


# --------------------------------------------------------------------------- walls

FACES = dict(M.FACES, hall="paint_cream", hall_green="paint_sage", block="concrete", grime="grime_wall",
             graffiti="graffiti", gym="paint_slate", stage="panel_dark")
SOLID = M.SOLID_OUTER + ["graffiti"]


def school_wall(style="drywall", opening="none", height=3.0, glass="glass"):
    """One 2 m wall piece, the modern kit's wall in the school's finishes."""
    return M.modern_wall(style, opening, height, glass, faces=FACES, solid=SOLID)


# --------------------------------------------------------------------------- furniture
# (wall pieces have their backs on z = 0 and face +z; the rest stand centred)

def _legs(m, w, d, h, mat, r=0.03):
    for x in (-w / 2 + r, w / 2 - r):
        for z in (-d / 2 + r, d / 2 - r):
            m.merge(box(2 * r, h, 2 * r, mat, center=(x, h / 2, z)))


def _seat(m, x, z, h=0.44, colour="plastic_blue", turn_back=1.0):
    """A moulded school chair at (x, z), facing -z (its back toward +z when turn_back is 1)."""
    m.merge(box(0.4, 0.04, 0.38, colour, center=(x, h, z)))
    m.merge(box(0.4, 0.34, 0.04, colour, center=(x, h + 0.24, z + 0.19 * turn_back)))
    for dx in (-0.17, 0.17):
        for dz in (-0.16, 0.16):
            m.merge(box(0.025, h, 0.025, "steel", center=(x + dx, h / 2, z + dz)))


def student_desk():
    """A pupil's desk with its chair behind it (the pupil faces -z)."""
    m = Mesh()
    m.merge(box(0.66, 0.03, 0.5, {"top": "laminate", "default": "steel"}, center=(0.0, 0.72, 0.0)))
    m.merge(box(0.6, 0.12, 0.42, "plastic_grey", center=(0.0, 0.64, -0.02)))
    _legs(m, 0.62, 0.46, 0.58, "steel", 0.015)
    _seat(m, 0.0, 0.5)
    return _one("student_desk", m)


def teacher_desk():
    """The teacher's desk, a chair behind it (at -z), a mug and a stack of books."""
    m = Mesh()
    m.merge(box(1.4, 0.04, 0.7, "wood_veneer", center=(0.0, 0.74, 0.0)))
    m.merge(box(0.45, 0.7, 0.66, "wood_veneer", center=(0.45, 0.36, 0.0)))
    _legs(m, 1.36, 0.66, 0.72, "steel", 0.02)
    m.merge(box(0.25, 0.12, 0.3, "book_red", center=(-0.4, 0.82, 0.05)))
    m.merge(cylinder(0.04, 0.04, 0.1, "white_paint", 8, "y", (0.2, 0.81, -0.1)))
    m.merge(box(0.5, 0.08, 0.48, "fabric_blue", center=(0.0, 0.48, -0.65)))
    m.merge(box(0.5, 0.5, 0.06, "fabric_blue", center=(0.0, 0.8, -0.9)))
    m.merge(cylinder(0.03, 0.03, 0.44, "steel", 5, "y", (0.0, 0.22, -0.65)))
    return _one("teacher_desk", m)


def chalk_board():
    """A long chalkboard on the wall (back on z = 0) with a ledge."""
    m = box(3.6, 1.2, 0.04, {"front": "chalkboard", "default": "oak"}, center=(0.0, 1.5, 0.02))
    m.merge(box(3.6, 0.04, 0.1, "oak", center=(0.0, 0.9, 0.06)))
    return _one("chalk_board", m)


def white_board():
    """A long whiteboard on the wall (back on z = 0), a projector screen rolled above it."""
    m = box(3.6, 1.2, 0.03, {"front": "whiteboard", "default": "steel"}, center=(0.0, 1.5, 0.015))
    m.merge(box(3.6, 0.03, 0.08, "steel", center=(0.0, 0.9, 0.05)))
    m.merge(cylinder(0.06, 0.06, 2.6, "white_paint", 8, "x", (0.0, 2.3, 0.1)))
    return _one("white_board", m)


def kid_table():
    """A low table with four little chairs round it."""
    m = Mesh()
    m.merge(box(1.2, 0.04, 0.8, {"top": "paint_yellow", "default": "wood_light"}, center=(0.0, 0.56, 0.0)))
    _legs(m, 1.16, 0.76, 0.54, "steel", 0.02)
    for k, (x, z, t) in enumerate(((-0.3, 0.62, 1.0), (0.3, 0.62, 1.0), (-0.3, -0.62, -1.0), (0.3, -0.62, -1.0))):
        _seat(m, x, z, 0.32, ("plastic_blue", "plastic_green", "paint_red", "paint_yellow")[k], t)
    return _one("kid_table", m)


def cubbies():
    """A low unit of cubby holes with trays and bags (back on z = 0)."""
    m = box(1.8, 1.1, 0.4, {"front": "cubby_bins", "default": "wood_light"}, center=(0.0, 0.55, 0.2))
    return _one("cubbies", m)


def reading_rug():
    """A round rug with beanbags and a low book box."""
    m = Mesh()
    m.merge(cylinder(1.3, 1.3, 0.02, "rug", 16, "y", (0.0, 0.01, 0.0)))
    for k, a in enumerate((0.4, 1.9, 3.6, 5.0)):
        m.merge(sphere(0.32, ("cloth_red", "cloth_blue", "plastic_green", "paint_yellow")[k], 5, 8,
                       (math.cos(a) * 0.85, 0.2, math.sin(a) * 0.85), stretch=(1.0, 0.6, 1.0)))
    m.merge(box(0.6, 0.4, 0.4, {"top": "book_blue", "default": "wood_light"}, center=(0.0, 0.2, 0.0)))
    return _one("reading_rug", m)


def alphabet_frieze():
    """A frieze of the alphabet high on the wall (back on z = 0)."""
    return _one("alphabet_frieze", box(3.2, 0.5, 0.02, {"front": "alphabet_strip", "default": "white_paint"},
                                       center=(0.0, 2.45, 0.01)))


def art_board():
    """Children's drawings pinned on a board (back on z = 0)."""
    return _one("art_board", box(1.6, 1.1, 0.03, {"front": "kid_art", "default": "wood_light"},
                                 center=(0.0, 1.45, 0.015)))


def wall_map():
    """A pull-down map of the world on the wall (back on z = 0)."""
    m = box(1.6, 1.1, 0.02, {"front": "school_map", "default": "white_paint"}, center=(0.0, 1.55, 0.03))
    m.merge(cylinder(0.04, 0.04, 1.7, "oak", 8, "x", (0.0, 2.12, 0.04)))
    return _one("wall_map", m)


def element_chart():
    """A chart of the elements on the wall (back on z = 0)."""
    return _one("element_chart", box(1.6, 1.1, 0.02, {"front": "periodic_chart", "default": "white_paint"},
                                     center=(0.0, 1.6, 0.01)))


def globe():
    """A globe on a wooden stand."""
    m = Mesh()
    m.merge(cylinder(0.2, 0.25, 0.04, "oak", 10, "y", (0.0, 0.02, 0.0)))
    m.merge(cylinder(0.03, 0.03, 0.7, "oak", 6, "y", (0.0, 0.37, 0.0)))
    m.merge(sphere(0.25, "school_map", 8, 12, (0.0, 0.95, 0.0)))
    return _one("globe", m)


def easel():
    """A painting easel with a picture on it (facing +z)."""
    m = Mesh()
    for x in (-0.3, 0.3):
        m.merge(box(0.05, 1.7, 0.05, "wood_light", center=(x, 0.85, 0.0)))
    m.merge(box(0.05, 1.6, 0.05, "wood_light", center=(0.0, 0.8, -0.4)))
    m.merge(box(0.7, 0.05, 0.1, "wood_light", center=(0.0, 0.7, 0.05)))
    m.merge(box(0.66, 0.5, 0.02, {"front": "kid_art", "default": "white_paint"}, center=(0.0, 1.0, 0.06)))
    return _one("easel", m)


def art_table():
    """A big paint-splashed table with stools and pots of brushes."""
    m = Mesh()
    m.merge(box(1.8, 0.05, 1.0, {"top": "kid_art", "default": "wood_light"}, center=(0.0, 0.76, 0.0)))
    _legs(m, 1.74, 0.94, 0.74, "steel", 0.03)
    for x in (-0.55, 0.0, 0.55):
        for z in (-0.75, 0.75):
            m.merge(cylinder(0.16, 0.16, 0.04, "wood_light", 8, "y", (x, 0.55, z)))
            m.merge(cylinder(0.03, 0.03, 0.53, "steel", 5, "y", (x, 0.27, z)))
    for k, x in enumerate((-0.4, 0.1, 0.5)):
        m.merge(cylinder(0.06, 0.06, 0.12, ("paint_red", "plastic_blue", "paint_yellow")[k], 8, "y", (x, 0.84, 0.1)))
    return _one("art_table", m)


def sink_unit():
    """A counter with a deep sink and cupboards, against the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.8, 0.9, 0.6, {"top": "countertop", "default": "wood_veneer"}, center=(0.0, 0.45, 0.3)))
    m.merge(box(0.5, 0.06, 0.4, "steel", center=(-0.4, 0.88, 0.3)))
    m.merge(cylinder(0.02, 0.02, 0.3, "chrome", 5, "y", (-0.4, 1.05, 0.08)))
    m.merge(box(1.8, 0.6, 0.35, "wood_veneer", center=(0.0, 1.9, 0.18)))
    return _one("sink_unit", m)


def lab_bench():
    """A science bench: a black top, a sink and gas taps down the middle, a
    stool at each corner."""
    m = Mesh()
    m.merge(box(2.4, 0.05, 1.2, {"top": "tile_dark", "default": "wood_veneer"}, center=(0.0, 0.9, 0.0)))
    m.merge(box(2.3, 0.85, 1.1, "wood_veneer", center=(0.0, 0.43, 0.0)))
    m.merge(box(0.4, 0.04, 0.3, "steel", center=(0.0, 0.93, 0.0)))
    m.merge(cylinder(0.02, 0.02, 0.35, "chrome", 5, "y", (0.0, 1.1, -0.2)))
    for x in (-0.8, 0.8):
        m.merge(box(0.08, 0.1, 0.08, "metal", center=(x, 0.97, 0.0)))
    for x in (-0.8, 0.8):
        for z in (-0.85, 0.85):
            m.merge(cylinder(0.17, 0.17, 0.04, "plastic_blue", 8, "y", (x, 0.7, z)))
            m.merge(cylinder(0.03, 0.03, 0.68, "steel", 5, "y", (x, 0.34, z)))
    m.merge(box(0.08, 0.2, 0.08, "glass", center=(0.5, 1.02, 0.25)))
    return _one("lab_bench", m)


def fume_hood():
    """A fume cupboard against the wall (back on z = 0): a glass sash, a duct up."""
    m = Mesh()
    m.merge(box(1.5, 0.9, 0.8, {"top": "tile_dark", "default": "white_paint"}, center=(0.0, 0.45, 0.4)))
    m.merge(box(1.5, 1.2, 0.08, "white_paint", center=(0.0, 1.5, 0.04)))
    for x in (-0.72, 0.72):
        m.merge(box(0.06, 1.2, 0.8, "white_paint", center=(x, 1.5, 0.4)))
    m.merge(box(1.5, 0.3, 0.8, "white_paint", center=(0.0, 2.25, 0.4)))
    m.merge(box(1.38, 0.8, 0.02, "glass", center=(0.0, 1.5, 0.78)))
    m.merge(box(0.4, 1.2, 0.4, "galvanised", center=(0.0, 3.0, 0.3)))
    return _one("fume_hood", m)


def computer_row():
    """A long desk of three computers with chairs (you sit on its +z side)."""
    m = Mesh()
    m.merge(box(2.4, 0.04, 0.7, {"top": "white_paint", "default": "steel"}, center=(0.0, 0.72, 0.0)))
    _legs(m, 2.36, 0.66, 0.7, "steel", 0.02)
    for x in (-0.8, 0.0, 0.8):
        m.merge(box(0.5, 0.32, 0.03, {"front": "monitor", "default": "gunmetal"}, center=(x, 1.0, -0.15)))
        m.merge(box(0.06, 0.12, 0.06, "gunmetal", center=(x, 0.8, -0.2)))
        m.merge(box(0.42, 0.02, 0.14, "gunmetal", center=(x, 0.75, 0.1)))
        _seat(m, x, 0.55, 0.46, "fabric_grey")
    return _one("computer_row", m)


def piano():
    """An upright piano against the wall (back on z = 0) and its stool."""
    m = Mesh()
    m.merge(box(1.5, 1.25, 0.55, "dark_wood", center=(0.0, 0.62, 0.28)))
    m.merge(box(1.4, 0.06, 0.2, {"top": "white_paint", "default": "dark_wood"}, center=(0.0, 0.75, 0.62)))
    m.merge(box(0.7, 0.06, 0.35, "dark_wood", center=(0.0, 0.48, 1.05)))
    _legs(m, 0.66, 0.31, 0.46, "dark_wood")
    return _one("piano", m)


def music_stands():
    """An arc of five chairs, each with a music stand (the players face -z)."""
    m = Mesh()
    for k in range(5):
        a = -0.6 + 0.3 * k
        x, z = math.sin(a) * 2.2, math.cos(a) * 2.2 - 2.0
        _seat(m, x, z + 0.25, 0.46, "plastic_grey")
        m.merge(cylinder(0.015, 0.015, 1.1, "gunmetal", 4, "y", (x, 0.55, z - 0.25)))
        m.merge(box(0.45, 0.3, 0.02, "gunmetal", center=(x, 1.15, z - 0.25)))
    return _one("music_stands", m)


def drum_kit():
    """A drum kit: a bass drum, two toms, a snare, cymbals and a stool."""
    m = Mesh()
    m.merge(cylinder(0.3, 0.3, 0.4, "cloth_red", 12, "z", (0.0, 0.3, -0.2)))
    for x, h in ((-0.3, 0.65), (0.3, 0.65), (0.45, 0.5)):
        m.merge(cylinder(0.17, 0.17, 0.2, "cloth_red", 10, "y", (x, h, 0.1)))
    for x in (-0.65, 0.65):
        m.merge(cylinder(0.015, 0.015, 1.1, "chrome", 4, "y", (x, 0.55, 0.0)))
        m.merge(cylinder(0.22, 0.22, 0.01, "gold", 12, "y", (x, 1.1, 0.0)))
    m.merge(cylinder(0.17, 0.17, 0.05, "leather", 8, "y", (0.0, 0.5, 0.6)))
    m.merge(cylinder(0.03, 0.03, 0.48, "chrome", 5, "y", (0.0, 0.24, 0.6)))
    return _one("drum_kit", m)


def instrument_shelf():
    """Shelves of instrument cases (back on z = 0)."""
    m = Mesh()
    m.merge(box(2.0, 1.8, 0.5, "wood_veneer", center=(0.0, 0.9, 0.25)))
    for k, (x, y, w, h) in enumerate(((-0.6, 0.35, 0.7, 0.3), (0.3, 0.35, 0.9, 0.25), (-0.4, 1.0, 0.9, 0.35),
                                      (0.55, 1.0, 0.6, 0.3), (0.0, 1.55, 1.4, 0.2))):
        m.merge(box(w, h, 0.4, ("leather", "panel_dark", "cloth_blue")[k % 3], center=(x, y, 0.28)))
    return _one("instrument_shelf", m)


def workbench():
    """A heavy workbench with a vice and tools on it."""
    m = Mesh()
    m.merge(box(2.0, 0.08, 0.9, "oak", center=(0.0, 0.88, 0.0)))
    m.merge(box(1.9, 0.6, 0.8, "panel_dark", center=(0.0, 0.3, 0.0)))
    m.merge(box(0.25, 0.15, 0.2, "paint_red", center=(0.8, 1.0, 0.4)))
    m.merge(box(0.3, 0.05, 0.08, "metal", center=(-0.3, 0.94, 0.1)))
    m.merge(box(0.08, 0.04, 0.3, "oak", center=(0.2, 0.94, -0.2)))
    return _one("workbench", m)


def drill_press():
    """A pillar drill on a stand."""
    m = Mesh()
    m.merge(box(0.5, 0.06, 0.5, "metal", center=(0.0, 0.03, 0.0)))
    m.merge(cylinder(0.05, 0.05, 1.6, "steel", 8, "y", (0.0, 0.8, -0.15)))
    m.merge(box(0.35, 0.05, 0.35, "metal", center=(0.0, 0.9, 0.05)))
    m.merge(box(0.3, 0.35, 0.45, "paint_yellow", center=(0.0, 1.55, 0.0)))
    m.merge(cylinder(0.02, 0.02, 0.25, "chrome", 5, "y", (0.0, 1.25, 0.1)))
    return _one("drill_press", m)


def tool_wall():
    """A pegboard of hand tools (back on z = 0)."""
    m = box(2.0, 1.0, 0.03, "plywood", center=(0.0, 1.55, 0.015))
    for k in range(7):
        x = -0.8 + 0.27 * k
        m.merge(box(0.05, 0.3 + 0.1 * (k % 3), 0.03, ("metal", "paint_red", "oak")[k % 3], center=(x, 1.55, 0.05)))
    return _one("tool_wall", m)


def lockers():
    """A bank of four tall lockers (back on z = 0)."""
    return _one("lockers", box(1.6, 1.9, 0.45, {"front": "lockers", "default": "lockers", "top": "gunmetal"},
                               center=(0.0, 0.95, 0.225)))


def locker_bench():
    """A slatted changing bench."""
    m = Mesh()
    m.merge(box(1.8, 0.05, 0.35, "oak", center=(0.0, 0.45, 0.0)))
    for x in (-0.75, 0.75):
        m.merge(box(0.05, 0.43, 0.3, "steel", center=(x, 0.21, 0.0)))
    return _one("locker_bench", m)


def trophy_case():
    """A glass-fronted case of cups and shields against the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(2.0, 0.8, 0.5, "wood_veneer", center=(0.0, 0.4, 0.25)))
    m.merge(box(2.0, 1.2, 0.04, {"front": "pennant", "default": "wood_veneer"}, center=(0.0, 1.4, 0.02)))
    m.merge(box(2.0, 0.08, 0.5, "wood_veneer", center=(0.0, 2.04, 0.25)))
    for x in (-0.98, 0.98):
        m.merge(box(0.04, 1.2, 0.5, "wood_veneer", center=(x, 1.4, 0.25)))
    m.merge(box(1.92, 1.16, 0.02, "glass", center=(0.0, 1.4, 0.49)))
    m.merge(box(1.92, 0.02, 0.44, "glass", center=(0.0, 1.4, 0.26)))
    for k, x in enumerate((-0.65, -0.2, 0.25, 0.7)):
        y = 0.82 if k % 2 == 0 else 1.42
        m.merge(cylinder(0.05, 0.08, 0.06, "gold", 8, "y", (x, y + 0.03, 0.25)))
        m.merge(cylinder(0.02, 0.02, 0.1, "gold", 5, "y", (x, y + 0.11, 0.25)))
        m.merge(cylinder(0.1, 0.05, 0.14, "gold", 10, "y", (x, y + 0.23, 0.25)))
    return _one("trophy_case", m)


def water_fountain():
    """A drinking fountain on the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(0.45, 0.25, 0.35, "steel", center=(0.0, 0.85, 0.18)))
    m.merge(box(0.3, 0.02, 0.22, "chrome", center=(0.0, 0.98, 0.2)))
    m.merge(box(0.3, 0.6, 0.05, "steel", center=(0.0, 0.45, 0.03)))
    return _one("water_fountain", m)


def library_table():
    """A library table with four chairs and a green-shaded lamp."""
    m = Mesh()
    m.merge(box(1.6, 0.05, 0.9, "oak", center=(0.0, 0.74, 0.0)))
    _legs(m, 1.54, 0.84, 0.72, "oak", 0.04)
    for x in (-0.4, 0.4):
        for z, t in ((0.62, 1.0), (-0.62, -1.0)):
            _seat(m, x, z, 0.45, "oak", t)
    m.merge(cylinder(0.02, 0.02, 0.3, "gold", 5, "y", (0.0, 0.92, 0.0)))
    m.merge(cylinder(0.12, 0.04, 0.1, "plastic_green", 8, "y", (0.0, 1.08, 0.0)))
    return _one("library_table", m)


def book_stack():
    """A free-standing double-sided bookcase, 1.8 m long."""
    m = Mesh()
    m.merge(box(1.8, 1.6, 0.6, "wood_veneer", center=(0.0, 0.8, 0.0)))
    books = ["book_red", "book_blue", "book_brown"]
    for side in (-1, 1):
        for k in range(4):
            y = 0.25 + 0.38 * k
            x = -0.85
            n = 0
            while x < 0.8:
                bw = 0.05 + 0.03 * ((n * 7 + k) % 3)
                m.merge(box(bw - 0.005, 0.26 + 0.04 * (n % 2), 0.04, books[(n + k) % 3],
                            center=(x + bw / 2, y + 0.14, side * 0.3)))
                x += bw
                n += 1
    return _one("book_stack", m)


def checkout_desk():
    """The library's desk: a counter, a screen, a stamp and returns."""
    m = Mesh()
    m.merge(box(2.2, 1.0, 0.7, {"top": "wood_veneer", "default": "wood_veneer"}, center=(0.0, 0.5, 0.0)))
    m.merge(box(0.5, 0.32, 0.03, {"front": "monitor", "default": "gunmetal"}, center=(0.4, 1.2, -0.1)))
    m.merge(box(0.5, 0.2, 0.3, "book_blue", center=(-0.6, 1.1, 0.0)))
    return _one("checkout_desk", m)


def lunch_table():
    """A folding cafeteria table with its benches fixed either side."""
    m = Mesh()
    m.merge(box(2.4, 0.04, 0.76, {"top": "laminate", "default": "steel"}, center=(0.0, 0.74, 0.0)))
    for z in (-0.65, 0.65):
        m.merge(box(2.4, 0.04, 0.3, "plastic_blue", center=(0.0, 0.45, z)))
    for x in (-0.9, 0.9):
        m.merge(box(0.05, 0.72, 0.05, "steel", center=(x, 0.36, 0.0)))
        m.merge(box(0.05, 0.05, 1.5, "steel", center=(x, 0.05, 0.0)))
        for z in (-0.65, 0.65):
            m.merge(box(0.05, 0.43, 0.05, "steel", center=(x, 0.22, z)))
    for x in (-0.6, 0.5):
        m.merge(box(0.4, 0.02, 0.3, "plastic_green", center=(x, 0.77, 0.15)))
        m.merge(sphere(0.04, "apple", 4, 6, (x + 0.1, 0.81, 0.15)))
    return _one("lunch_table", m)


def serving_line():
    """The cafeteria's serving counter (back on z = 0): hot wells under a
    sneeze guard, a tray rail, a menu board on the wall."""
    m = Mesh()
    m.merge(box(3.0, 0.9, 0.8, {"top": "steel", "default": "steel"}, center=(0.0, 0.45, 0.4)))
    for k in range(4):
        m.merge(box(0.5, 0.04, 0.4, ("orange", "apple", "paint_yellow", "plastic_green")[k],
                    center=(-1.05 + 0.7 * k, 0.9, 0.4)))
    m.merge(box(3.0, 0.03, 0.4, "glass", center=(0.0, 1.35, 0.55)))
    for x in (-1.45, 1.45):
        m.merge(box(0.03, 0.45, 0.03, "chrome", center=(x, 1.12, 0.65)))
    m.merge(box(3.0, 0.04, 0.25, "chrome", center=(0.0, 0.8, 0.92)))
    m.merge(box(2.6, 0.9, 0.04, {"front": "menu_board", "default": "panel_dark"}, center=(0.0, 2.1, 0.02)))
    return _one("serving_line", m)


def tray_rack():
    """A trolley of trays."""
    m = Mesh()
    m.merge(box(0.6, 1.4, 0.5, "steel", center=(0.0, 0.75, 0.0)))
    for k in range(8):
        m.merge(box(0.56, 0.02, 0.46, "plastic_green", center=(0.0, 0.2 + 0.15 * k, 0.0)))
    for x in (-0.25, 0.25):
        for z in (-0.2, 0.2):
            m.merge(cylinder(0.04, 0.04, 0.03, "tyre", 6, "x", (x, 0.04, z)))
    return _one("tray_rack", m)


def basketball_hoop():
    """A wall-mounted backboard and hoop (back on z = 0), the rim at 3.05 m."""
    m = Mesh()
    m.merge(box(0.1, 0.1, 1.1, "steel", center=(0.0, 3.4, 0.55)))
    m.merge(box(1.8, 1.05, 0.04, {"front": "white_paint", "default": "white_paint"}, center=(0.0, 3.5, 1.1)))
    m.merge(box(0.6, 0.45, 0.01, "paint_red", center=(0.0, 3.3, 1.125)))
    m.merge(box(0.5, 0.35, 0.012, "white_paint", center=(0.0, 3.3, 1.128)))
    m.merge(cylinder(0.23, 0.23, 0.02, "paint_red", 12, "y", (0.0, 3.05, 1.38)))
    return _one("basketball_hoop", m)


def bleachers():
    """Wooden bleachers in four tiers against the wall (back on z = 0), 6 m long."""
    m = Mesh()
    for k in range(4):
        y = 0.42 * (k + 1)
        z = 0.5 + 0.7 * (3 - k)
        m.merge(box(6.0, 0.06, 0.7, "wood_light", center=(0.0, y, z)))
        m.merge(box(6.0, y, 0.04, "panel_dark", center=(0.0, y / 2, z + 0.33)))
    for x in (-2.98, 2.98):
        m.merge(box(0.04, 1.0, 2.9, "steel", center=(x, 0.9, 1.45)))
    return _one("bleachers", m)


def scoreboard_wall():
    """A scoreboard high on the wall (back on z = 0)."""
    return _one("scoreboard_wall", box(2.4, 1.2, 0.2, {"front": "scoreboard", "default": "panel_dark"},
                                       center=(0.0, 4.6, 0.1)))


def gym_mats():
    """A stack of folded blue mats."""
    m = Mesh()
    for k in range(3):
        m.merge(box(1.8, 0.1, 1.0, "plastic_blue", center=(0.0, 0.05 + 0.1 * k, 0.0)))
    return _one("gym_mats", m)


def ball_cart():
    """A wire cart of balls."""
    m = Mesh()
    m.merge(box(0.9, 0.5, 0.6, "chainlink", center=(0.0, 0.5, 0.0)))
    for x in (-0.4, 0.4):
        for z in (-0.25, 0.25):
            m.merge(box(0.03, 0.75, 0.03, "steel", center=(x, 0.38, z)))
    for k in range(6):
        m.merge(sphere(0.12, ("paint_red", "orange", "white_paint")[k % 3], 5, 8,
                       (-0.27 + 0.27 * (k % 3), 0.85, -0.12 + 0.24 * (k // 3))))
    return _one("ball_cart", m)


def stage():
    """A stage across the wall (back on z = 0), 7 m wide: a platform 1 m high, 3.6 m
    deep, curtains either side and a backdrop, steps down at each end."""
    m = Mesh()
    w = 7.0
    m.merge(box(w, 1.0, 3.6, {"top": "oak", "default": "panel_dark"}, center=(0.0, 0.5, 1.8)))
    for x in (-w / 2 + 0.6, w / 2 - 0.6):
        m.merge(box(1.2, 3.4, 0.4, "stage_curtain", center=(x, 2.7, 3.2)))
    m.merge(box(w, 0.6, 0.4, "stage_curtain", center=(0.0, 4.1, 3.4)))
    m.merge(box(w - 0.4, 3.0, 0.05, "stage_curtain", center=(0.0, 2.5, 0.05)))
    for x in (-w / 2 + 0.5, w / 2 - 0.5):
        for k in range(3):
            m.merge(box(0.9, 0.25 * (k + 1), 0.3, "oak", center=(x, 0.125 * (k + 1), 3.6 + 0.9 - 0.3 * k)))
    return _one("stage", m)


def theatre_seats():
    """A row of six tip-up seats (facing -z)."""
    m = Mesh()
    for k in range(6):
        x = -1.5 + 0.6 * k
        m.merge(box(0.52, 0.1, 0.5, "cloth_red", center=(x, 0.45, 0.0)))
        m.merge(box(0.52, 0.65, 0.1, "cloth_red", center=(x, 0.75, 0.25)))
    for k in range(7):
        m.merge(box(0.06, 0.65, 0.55, "panel_dark", center=(-1.8 + 0.6 * k, 0.33, 0.05)))
    return _one("theatre_seats", m)


def lecture_tier():
    """A tier of a raked lecture hall, 0.3 m high and 2.2 m deep (walkable),
    with a long desk and seven seats on it (facing -z) over x from -2.5 to
    2.5 and a clear aisle from 2.5 to 3.9: the aisle steps up the hall."""
    m = Mesh()
    m.merge(box(6.4, 0.3, TIER, {"top": "carpet_tile", "default": "wood_veneer"}, center=(0.7, 0.15, 0.0)))
    m.merge(box(5.0, 0.05, 0.4, "wood_veneer", center=(0.0, 1.05, -0.8)))
    m.merge(box(5.0, 0.75, 0.05, "wood_veneer", center=(0.0, 0.68, -0.98)))
    for k in range(7):
        _seat(m, -2.2 + 0.73 * k, -0.35, 0.75, "fabric_blue")
    return _one("lecture_tier", m)


def lectern():
    """A lectern with a sloped top and a microphone."""
    m = Mesh()
    m.merge(box(0.6, 1.0, 0.45, "wood_veneer", center=(0.0, 0.5, 0.0)))
    m.merge(box(0.66, 0.05, 0.5, "wood_veneer", center=(0.0, 1.05, 0.03)))
    m.merge(cylinder(0.01, 0.01, 0.3, "gunmetal", 4, "y", (0.2, 1.22, -0.1)))
    return _one("lectern", m)


def projector_wall():
    """A big projection screen on the wall (back on z = 0)."""
    m = box(4.4, 2.6, 0.05, {"front": "projector_screen", "default": "panel_dark"}, center=(0.0, 2.6, 0.03))
    return _one("projector_wall", m)


def nurse_cot():
    """A clinic cot with a pillow and a paper sheet."""
    m = Mesh()
    m.merge(box(0.75, 0.15, 1.9, "leather", center=(0.0, 0.62, 0.0)))
    m.merge(box(0.7, 0.02, 1.4, "white_paint", center=(0.0, 0.705, 0.2)))
    m.merge(box(0.5, 0.1, 0.3, "white_paint", center=(0.0, 0.75, -0.75)))
    _legs(m, 0.7, 1.85, 0.55, "chrome", 0.02)
    return _one("nurse_cot", m)


def med_cabinet():
    """A white wall cabinet with a red cross (back on z = 0)."""
    m = box(0.9, 0.8, 0.3, "white_paint", center=(0.0, 1.6, 0.15))
    m.merge(box(0.3, 0.08, 0.01, "paint_red", center=(0.0, 1.6, 0.305)))
    m.merge(box(0.08, 0.3, 0.01, "paint_red", center=(0.0, 1.6, 0.305)))
    return _one("med_cabinet", m)


def barre():
    """A ballet barre in front of a mirror wall (back on z = 0), 3 m long."""
    m = box(3.0, 1.9, 0.02, "mirror", center=(0.0, 1.25, 0.01))
    m.merge(cylinder(0.025, 0.025, 3.0, "oak", 8, "x", (0.0, 1.0, 0.25)))
    for x in (-1.3, 1.3):
        m.merge(box(0.04, 0.04, 0.25, "chrome", center=(x, 1.0, 0.13)))
    return _one("barre", m)


def toppled_desk():
    """A pupil's desk tipped over on its side, its chair beside it."""
    m = Mesh()
    m.merge(box(0.66, 0.5, 0.03, {"front": "laminate", "default": "steel"}, center=(0.0, 0.25, 0.0)))
    m.merge(box(0.6, 0.42, 0.12, "plastic_grey", center=(0.0, 0.25, 0.08)))
    m.merge(box(0.4, 0.04, 0.38, "plastic_blue", center=(0.5, 0.2, 0.4)))
    return _one("toppled_desk", m)


def school_bench():
    """A park bench of slats on steel ends (facing +z)."""
    m = Mesh()
    m.merge(box(1.8, 0.05, 0.45, "wood_light", center=(0.0, 0.45, 0.0)))
    m.merge(box(1.8, 0.4, 0.05, "wood_light", center=(0.0, 0.75, -0.22)))
    for x in (-0.8, 0.8):
        m.merge(box(0.06, 0.45, 0.45, "gunmetal", center=(x, 0.22, 0.0)))
    return _one("school_bench", m)


def picnic_table():
    """A picnic table with its benches."""
    m = Mesh()
    m.merge(box(1.8, 0.05, 0.8, "oak", center=(0.0, 0.74, 0.0)))
    for z in (-0.65, 0.65):
        m.merge(box(1.8, 0.05, 0.3, "oak", center=(0.0, 0.45, z)))
    for x in (-0.7, 0.7):
        m.merge(box(0.06, 0.74, 1.5, "oak", center=(x, 0.37, 0.0)))
    return _one("picnic_table", m)


def flagpole():
    """A flagpole with a pennant flag at the top."""
    m = Mesh()
    m.merge(cylinder(0.5, 0.5, 0.3, "concrete", 10, "y", (0.0, 0.15, 0.0)))
    m.merge(cylinder(0.05, 0.035, 8.0, "steel", 8, "y", (0.0, 4.3, 0.0)))
    m.merge(sphere(0.08, "gold", 4, 6, (0.0, 8.35, 0.0)))
    m.merge(box(1.6, 1.0, 0.02, "pennant", center=(0.85, 7.6, 0.0)))
    return _one("flagpole", m)


def monument_sign(band=2):
    """A low brick sign by the road with the school's name panel (facing +z)."""
    m = Mesh()
    m.merge(box(3.4, 1.4, 0.5, {"default": "brick", "top": "concrete"}, center=(0.0, 0.7, 0.0)))
    m.merge(box(3.6, 0.12, 0.6, "concrete", center=(0.0, 1.46, 0.0)))
    m.merge(box(3.0, 0.3, 1.0, "mulch", center=(0.0, 0.15, 0.8)))
    for x in (-1.0, 0.0, 1.0):
        m.merge(sphere(0.25, "flowers", 4, 6, (x, 0.35, 0.8)))
    decal(m, (0.0, 0.8, 0.26), (1.0, 0.0, 0.0), 3.0, 0.9, "school_sign", BANDS[band])
    return _one("monument_sign", m)


def bike_rack():
    """A row of five steel hoops."""
    m = Mesh()
    for k in range(5):
        x = -1.2 + 0.6 * k
        for dz in (-0.3, 0.3):
            m.merge(box(0.05, 0.8, 0.05, "galvanised", center=(x, 0.4, dz)))
        m.merge(box(0.05, 0.05, 0.65, "galvanised", center=(x, 0.8, 0.0)))
    return _one("bike_rack", m)


def climbing_frame():
    """A climbing frame: a deck on posts, a ladder, rails and a roof."""
    m = Mesh()
    for x in (-1.0, 1.0):
        for z in (-1.0, 1.0):
            m.merge(box(0.12, 2.8, 0.12, "plastic_green", center=(x, 1.4, z)))
    m.merge(box(2.1, 0.08, 2.1, "wood_light", center=(0.0, 1.2, 0.0)))
    for z in (-1.0, 1.0):
        m.merge(box(2.0, 0.06, 0.06, "paint_yellow", center=(0.0, 1.95, z)))
    m.merge(box(2.3, 0.1, 2.3, "paint_red", center=(0.0, 2.85, 0.0)))
    for k in range(4):
        m.merge(box(0.6, 0.05, 0.05, "paint_yellow", center=(-1.0 - 0.3, 0.3 + 0.3 * k, 0.0)))
    for z in (-0.3, 0.3):
        m.merge(box(0.05, 1.3, 0.05, "plastic_green", center=(-1.6, 0.65, z)))
    return _one("climbing_frame", m)


def slide():
    """A slide: steps up to a platform and a chute down (toward +z)."""
    m = Mesh()
    for k in range(5):
        m.merge(box(0.6, 0.05, 0.25, "steel", center=(0.0, 0.3 * (k + 1), -1.5 + 0.25 * k)))
    for x in (-0.32, 0.32):
        m.merge(box(0.05, 1.7, 0.05, "plastic_blue", center=(x, 0.85, -1.6)))
        m.merge(box(0.05, 1.6, 0.05, "plastic_blue", center=(x, 0.8, -0.3)))
    m.merge(box(0.7, 0.06, 0.6, "plastic_blue", center=(0.0, 1.6, -0.5)))
    run, drop = 2.6, 1.5          # from the platform's edge down to the ground, toward +z
    chute = box(0.6, 0.05, math.hypot(run, drop), "paint_yellow")
    m.merge(chute.transformed(compose(translate(0.0, 0.1 + drop / 2, -0.2 + run / 2), rot_x(math.atan2(drop, run)))))
    for x in (-0.3, 0.3):
        side = box(0.04, 0.2, math.hypot(run, drop), "paint_yellow")
        m.merge(side.transformed(compose(translate(x, 0.2 + drop / 2, -0.2 + run / 2), rot_x(math.atan2(drop, run)))))
    return _one("slide", m)


def swing_set():
    """A frame with two swings."""
    m = Mesh()
    for x in (-1.5, 1.5):
        for dz in (-0.7, 0.7):
            leg = box(0.08, 2.6, 0.08, "paint_red", center=(0.0, 0.0, 0.0))
            m.merge(leg.transformed(compose(translate(x, 1.28, dz * 0.5), rot_x(0.27 * (1 if dz > 0 else -1)))))
    m.merge(cylinder(0.05, 0.05, 3.1, "paint_red", 8, "x", (0.0, 2.45, 0.0)))
    for x in (-0.6, 0.6):
        for dx in (-0.2, 0.2):
            m.merge(box(0.015, 1.9, 0.015, "steel", center=(x + dx, 1.5, 0.0)))
        m.merge(box(0.5, 0.04, 0.2, "tyre", center=(x, 0.55, 0.0)))
    return _one("swing_set", m)


def sandpit():
    """A square sandpit in a timber edge, a bucket and spade."""
    m = Mesh()
    m.merge(box(2.6, 0.15, 2.6, "sand", center=(0.0, 0.08, 0.0)))
    for (w, d, x, z) in ((2.8, 0.15, 0.0, -1.35), (2.8, 0.15, 0.0, 1.35), (0.15, 2.6, -1.35, 0.0),
                         (0.15, 2.6, 1.35, 0.0)):
        m.merge(box(w, 0.3, d, "oak", center=(x, 0.15, z)))
    m.merge(cylinder(0.1, 0.08, 0.15, "paint_red", 8, "y", (0.4, 0.23, 0.3)))
    return _one("sandpit", m)


def hoop_post():
    """An outdoor basketball post: a pole, an arm, a backboard and a hoop (facing +z)."""
    m = Mesh()
    m.merge(cylinder(0.08, 0.08, 3.4, "gunmetal", 8, "y", (0.0, 1.7, -0.9)))
    m.merge(box(0.1, 0.1, 0.9, "gunmetal", center=(0.0, 3.35, -0.45)))
    m.merge(box(1.8, 1.05, 0.04, "white_paint", center=(0.0, 3.5, 0.0)))
    m.merge(cylinder(0.23, 0.23, 0.02, "paint_red", 12, "y", (0.0, 3.05, 0.28)))
    return _one("hoop_post", m)


def campus_tree():
    """A broad tree on a lawn: a trunk and a round crown."""
    m = Mesh()
    m.merge(cylinder(0.2, 0.28, 3.0, "bark", 8, "y", (0.0, 1.5, 0.0)))
    for (x, y, z, r) in ((0.0, 4.0, 0.0, 1.8), (0.9, 3.6, 0.4, 1.2), (-0.8, 3.7, -0.5, 1.3)):
        m.merge(sphere(r, "leaves", 6, 8, (x, y, z)))
    return _one("campus_tree", m)


def sculpture():
    """An abstract sculpture on a plinth: a twisted ring of steel."""
    m = Mesh()
    m.merge(box(1.2, 0.8, 1.2, "concrete", center=(0.0, 0.4, 0.0)))
    for k in range(6):
        a = k * math.pi / 3
        seg = box(0.2, 0.9, 0.2, "chrome", center=(0.0, 0.0, 0.0))
        m.merge(seg.transformed(compose(translate(math.cos(a) * 0.5, 1.6 + math.sin(a) * 0.5, 0.0),
                                          rot_z(a))))
    return _one("sculpture", m)


FURNITURE = {f.__name__: f for f in (
    student_desk, teacher_desk, chalk_board, white_board, kid_table, cubbies, reading_rug, alphabet_frieze,
    art_board, wall_map, element_chart, globe, easel, art_table, sink_unit, lab_bench, fume_hood, computer_row,
    piano, music_stands, drum_kit, instrument_shelf, workbench, drill_press, tool_wall, lockers, locker_bench,
    trophy_case, water_fountain, library_table, book_stack, checkout_desk, lunch_table, serving_line, tray_rack,
    basketball_hoop, bleachers, scoreboard_wall, gym_mats, ball_cart, stage, theatre_seats, lecture_tier, lectern,
    projector_wall, nurse_cot, med_cabinet, barre, toppled_desk, school_bench, picnic_table, flagpole,
    monument_sign, bike_rack, climbing_frame, slide, swing_set, sandpit, hoop_post, campus_tree, sculpture)}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    if name in FURNITURE:
        return FURNITURE[name]()
    if name in ML.FURNITURE:
        return ML.FURNITURE[name]()
    return M.piece(name)


def piece(name):
    """A piece by name: this kit's (PIECES), the mall's or the modern kit's."""
    return _piece(name)


# --------------------------------------------------------------------------- rooms

def _use(p, *names):
    for n in names:
        if (n, 0) not in p.cache:
            p.register(n, _piece(n))


_spot, _seat_at = M._spot, M._seat_at


def _walls(p, name, sides, w, d, step=2.1, at=None):
    _use(p, name)
    k = 0
    for s in sides:
        length = w if s in "ns" else d
        for t in range(int((length - 0.6) // step)):
            if p.wall(name, s, -length / 2 + step / 2 + 0.3 + t * step, k=k % 3):
                k += 1
    return k


def _desks(p, w, d, name="student_desk", dx=1.2, dz=1.45, front=2.6, back=1.3, side=1.1, seat=0.5):
    """Rows of a desk facing the front (-z), aisles between; a seat spot at each."""
    _use(p, name)
    n = 0
    cols = max(1, int((w - 2 * side) // dx) + 1)
    x0 = -(cols - 1) * dx / 2
    z = -d / 2 + front
    while z < d / 2 - back:
        for i in range(cols):
            x = x0 + i * dx
            if p.put(name, (x, 0.0, z), 0.0, k=n % 3):
                n += 1
                _spot(p, "seats", x, z + seat, math.pi)
        z += dz
    return n


def _board(p, w, chalk=False):
    _use(p, "chalk_board" if chalk else "white_board", "teacher_desk")
    p.wall("chalk_board" if chalk else "white_board", "n", 0.0)
    got = p.free("teacher_desk", (w / 4, -p.d / 2 + 1.6), math.pi)
    if got:
        (x, _, z), _ = got
        _spot(p, "work", x, z - 0.65, 0.0)


def _decor(p, rng, names, sides=("w", "e")):
    _use(p, *names)
    for k, s in enumerate(sides):
        p.wall(names[k % len(names)], s, rng.uniform(-1.0, 1.0), k=k % 3)


def _f_classroom(p, w, d, rng):
    """A board at the front, the teacher's desk, rows of desks; maps and
    notices on the side walls, books at the back."""
    _board(p, w, rng.random() < 0.4)
    _desks(p, w, d)
    _decor(p, rng, ["wall_map", "corkboard", "art"])
    _use(p, "bookshelf")
    p.wall("bookshelf", "s", -w / 3)


def _f_infant_class(p, w, d, rng):
    """Table groups, a reading rug, cubbies, a frieze of letters."""
    _board(p, w, True)
    _use(p, "kid_table", "reading_rug", "cubbies", "alphabet_frieze", "art_board", "easel")
    p.wall("alphabet_frieze", "e", 0.0)
    p.free("reading_rug", (-w / 2 + 1.8, d / 2 - 2.2))
    k = 0
    for j in range(2):
        for i in range(max(1, int((w - 2.0) // 2.6))):
            if p.free("kid_table", (-w / 2 + 2.2 + 2.6 * i + (j % 2) * 0.8, -d / 2 + 3.2 + 2.4 * j), 0.0, k=k % 3):
                k += 1
                _spot(p, "seats", -w / 2 + 2.2 + 2.6 * i, -d / 2 + 3.8 + 2.4 * j, math.pi)
    _walls(p, "cubbies", ["w"], w, d, step=2.0)
    p.wall("art_board", "s", w / 4)
    p.free("easel", (w / 2 - 1.2, d / 2 - 1.6), math.pi)


def _f_kinder_room(p, w, d, rng):
    _f_infant_class(p, w, d, rng)
    _use(p, "sandpit")


def _f_science_lab(p, w, d, rng):
    """Lab benches in rows, fume cupboards and sinks round the walls, a chart."""
    _board(p, w)
    _use(p, "lab_bench", "fume_hood", "sink_unit", "element_chart")
    k = 0
    for j in range(int((d - 4.0) // 2.6)):
        for i in range(max(1, int((w - 1.6) // 3.0))):
            x = -((max(1, int((w - 1.6) // 3.0))) - 1) * 1.5 + 3.0 * i
            z = -d / 2 + 3.2 + 2.6 * j
            if p.put("lab_bench", (x, 0.0, z), 0.0, k=k % 3):
                k += 1
                for sx in (-0.8, 0.8):
                    _spot(p, "seats", x + sx, z + 0.85, math.pi)
    p.wall("fume_hood", "e", -d / 4)
    p.wall("sink_unit", "w", 0.0)
    p.wall("element_chart", "w", d / 3)


def _f_art_room(p, w, d, rng):
    _use(p, "art_table", "easel", "sink_unit", "art_board")
    k = 0
    for j in range(int((d - 3.0) // 2.6)):
        for i in range(max(1, int((w - 1.0) // 2.8))):
            if p.free("art_table", (-w / 2 + 2.0 + 2.8 * i, -d / 2 + 2.4 + 2.6 * j), 0.0, k=k % 3):
                k += 1
    p.wall("sink_unit", "n", w / 4)
    _walls(p, "art_board", ["w", "e"], w, d, step=2.4)
    for k in range(2):
        p.free("easel", (-w / 2 + 1.0 + k * 1.2, d / 2 - 1.4), math.pi, k=k)


def _f_music_room(p, w, d, rng):
    _use(p, "piano", "music_stands", "instrument_shelf")
    got = p.wall("piano", "n", -w / 4)
    _seat_at(p, got, 1.05)
    p.free("music_stands", (0.0, 0.8), 0.0)
    _walls(p, "instrument_shelf", ["e"], w, d, step=2.4)


def _f_band_room(p, w, d, rng):
    _f_music_room(p, w, d, rng)
    _use(p, "drum_kit", "music_stands")
    p.free("drum_kit", (w / 3, -d / 2 + 1.6), 0.0)
    p.free("music_stands", (0.0, d / 2 - 2.4), 0.0, k=1)


def _f_computer_lab(p, w, d, rng):
    _board(p, w)
    _use(p, "computer_row")
    n = 0
    z = -d / 2 + 2.6
    while z < d / 2 - 1.8:
        for x in (-w / 4, w / 4) if w > 6.5 else (0.0,):
            if p.put("computer_row", (x, 0.0, z), 0.0, k=n % 3):
                n += 1
                for sx in (-0.8, 0.0, 0.8):
                    _spot(p, "seats", x + sx, z + 0.55, math.pi)
        z += 1.9


def _f_workshop(p, w, d, rng):
    _use(p, "workbench", "drill_press", "tool_wall", "storage_rack")
    _board(p, w)
    k = 0
    for j in range(int((d - 4.0) // 2.4)):
        for i in range(max(1, int((w - 1.6) // 3.0))):
            x = -((max(1, int((w - 1.6) // 3.0))) - 1) * 1.5 + 3.0 * i
            if p.put("workbench", (x, 0.0, -d / 2 + 3.2 + 2.4 * j), 0.0, k=k % 3):
                k += 1
                _spot(p, "work", x, -d / 2 + 3.2 + 2.4 * j + 0.75, math.pi)
    p.wall("tool_wall", "e", 0.0)
    p.wall("storage_rack", "w", 0.0)
    p.free("drill_press", (w / 2 - 1.0, d / 2 - 1.6), math.pi)


def _f_library(p, w, d, rng):
    """Stacks of books in rows on one side, tables on the other, the desk by
    the door, shelves round the walls."""
    _use(p, "book_stack", "library_table", "checkout_desk", "bookshelf", "globe")
    got = p.free("checkout_desk", (w / 3, d / 2 - 2.0), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.7, 3), 0.0]
    k = 0
    for j in range(int((d - 3.0) // 2.4)):
        for i in range(max(1, int((w / 2 - 1.5) // 2.4))):
            if p.put("book_stack", (-w / 2 + 2.0 + 2.4 * i, 0.0, -d / 2 + 2.0 + 2.4 * j), 0.0, k=k % 3):
                k += 1
    for j in range(int((d - 5.0) // 2.6)):
        for i in range(max(1, int((w / 2 - 2.0) // 2.6))):
            x, z = 1.6 + 2.6 * i, -d / 2 + 2.2 + 2.6 * j
            if p.put("library_table", (x, 0.0, z), 0.0, k=k % 3):
                k += 1
                _spot(p, "seats", x - 0.4, z + 0.62, math.pi)
    _walls(p, "bookshelf", ["n"], w, d, step=1.0)
    p.free("globe", (w / 2 - 1.0, -d / 2 + 1.0))


def _f_study_hall(p, w, d, rng):
    _f_library(p, w, d, rng)


def _f_staff_room(p, w, d, rng):
    _use(p, "kitchen_run", "sofa_3", "coffee_table", "dining_table", "dining_chair", "corkboard", "water_cooler")
    p.wall("kitchen_run", "n", -w / 4)
    p.wall("corkboard", "e", 0.0)
    got = p.wall("sofa_3", "w", 0.0)
    if got:
        _spot(p, "seats", got[0][0], got[0][2], got[1])
    p.free("coffee_table", (-w / 2 + 1.6, 0.0))
    p.group("dining_table", "dining_chair", (w / 5, d / 6))
    p.free("water_cooler", (w / 2 - 0.6, d / 2 - 1.4))


def _f_seminar_room(p, w, d, rng):
    """A long table of chairs round it, a screen on the wall."""
    _use(p, "meeting_table", "chair", "projector_wall")
    p.wall("projector_wall", "n", 0.0)
    for k, z in enumerate((-d / 6, d / 6) if d > 7 else (0.0,)):
        p.group("meeting_table", "chair", (0.0, z), math.pi / 2 if d > w else 0.0, k=k)
    _decor(p, rng, ["corkboard", "art"])


def _f_faculty_office(p, w, d, rng):
    M._f_private_office(p, w, d, rng)
    _use(p, "bookshelf")
    _walls(p, "bookshelf", ["e"], w, d, step=1.0)


def _f_student_lounge(p, w, d, rng):
    _use(p, "sofa_3", "coffee_table", "vending", "cafe_table", "chair", "corkboard")
    for k, (side, at) in enumerate((("w", 0.0), ("n", -w / 4))):
        got = p.wall("sofa_3", side, at, k=k)
        if got:
            _spot(p, "seats", got[0][0], got[0][2], got[1])
    p.free("coffee_table", (-w / 2 + 1.8, 0.0))
    _walls(p, "vending", ["e"], w, d, step=1.2)
    p.group("cafe_table", "chair", (w / 6, d / 5))
    p.wall("corkboard", "n", w / 4)


def _f_gym(p, w, d, rng):
    """Court lines across the floor, a hoop at each end, bleachers down one
    side, a scoreboard, mats and a ball cart."""
    name = f"court_{round(w, 1)}x{round(d, 1)}"
    if (name, 0) not in p.cache:
        lines = Mesh()
        cw, cd = w - 2.4, d - 2.4
        for (lw, ld, x, z) in ((cw, 0.08, 0.0, -cd / 2), (cw, 0.08, 0.0, cd / 2), (0.08, cd, -cw / 2, 0.0),
                               (0.08, cd, cw / 2, 0.0), (cw, 0.08, 0.0, 0.0)):
            lines.merge(box(lw, 0.01, ld, "paint_yellow", center=(x, 0.006, z)))
        for z in (-cd / 2, cd / 2):
            for k in range(24):
                a0, a1 = k * math.pi / 24, (k + 1) * math.pi / 24
                s = 1 if z < 0 else -1
                for r in (1.8, 6.0):
                    x0, z0 = math.cos(a0) * r, z + s * math.sin(a0) * r
                    x1, z1 = math.cos(a1) * r, z + s * math.sin(a1) * r
                    if abs(z1 - z) < cd / 2:
                        seg = math.hypot(x1 - x0, z1 - z0)
                        lines.merge(box(seg, 0.01, 0.07, "road_white", center=(0.0, 0.0, 0.0)).transformed(
                            compose(translate((x0 + x1) / 2, 0.007, (z0 + z1) / 2),
                                      rot_y(-math.atan2(z1 - z0, x1 - x0)))))
        r = 1.8
        for k in range(24):
            a0, a1 = k * 2 * math.pi / 24, (k + 1) * 2 * math.pi / 24
            x0, z0, x1, z1 = math.cos(a0) * r, math.sin(a0) * r, math.cos(a1) * r, math.sin(a1) * r
            lines.merge(box(math.hypot(x1 - x0, z1 - z0), 0.01, 0.07, "road_white").transformed(
                compose(translate((x0 + x1) / 2, 0.007, (z0 + z1) / 2), rot_y(-math.atan2(z1 - z0, x1 - x0)))))
        p.register(name, _one(name, lines))
    p.put(name, (0.0, 0.0, 0.0), 0.0, solid=False)
    _use(p, "basketball_hoop", "bleachers", "scoreboard_wall", "gym_mats", "ball_cart")
    p.put("basketball_hoop", (0.0, 0.0, -d / 2), 0.0, solid=False)
    p.put("basketball_hoop", (0.0, 0.0, d / 2), math.pi, solid=False)
    got = None
    for side, at in (("e", d / 4), ("e", -d / 4), ("w", d / 4), ("w", -d / 4), ("n", 0.0), ("s", w / 4)):
        got = p.wall("bleachers", side, at)
        if got:
            break
    if got:
        (x, _, z), t = got
        for s in range(-4, 5, 2):        # on the second tier, facing the court
            _spot(p, "seats", x + math.sin(t) * 1.9 + math.cos(t) * s * 0.6,
                  z + math.cos(t) * 1.9 - math.sin(t) * s * 0.6, t)
    p.put("scoreboard_wall", (-w / 2, 0.0, 0.0), math.pi / 2, solid=False)
    p.free("gym_mats", (-w / 2 + 1.4, -d / 2 + 1.6), 0.0)
    p.free("ball_cart", (-w / 2 + 1.2, d / 2 - 2.2), 0.0)


def _f_multipurpose_hall(p, w, d, rng):
    """A stage at the far end, stacks of chairs, lunch tables folded by the wall, a hoop."""
    _use(p, "stage", "chair", "lunch_table", "basketball_hoop", "piano")
    if w >= 8.0:
        p.wall("stage", "n", 0.0)
    p.put("basketball_hoop", (-w / 2, 0.0, 0.0), math.pi / 2, solid=False)
    k = 0
    for j in range(3):
        for i in range(max(1, int((w - 3.0) // 2.8))):
            if p.free("lunch_table", (-w / 2 + 2.6 + 2.8 * i, d / 2 - 2.0 - 2.2 * j), 0.0, k=k % 3):
                k += 1
    p.free("piano", (w / 2 - 1.2, -d / 2 + 5.0), -math.pi / 2)


def _f_auditorium(p, w, d, rng):
    """The stage across one end, rows of seats facing it (down the long way)."""
    _use(p, "stage", "theatre_seats")
    along = w > d + 2.0          # long and shallow: the stage on the west wall, the rows across
    if along:     # the stage fills the end wall: placed outright, kept clear of
        p.put("stage", (-w / 2, 0.0, 0.0), math.pi / 2, solid=False)
        p.keep_out(-w / 2, -d / 2, -w / 2 + 4.6, d / 2)
    else:
        p.put("stage", (0.0, 0.0, -d / 2), 0.0, solid=False)
        p.keep_out(-w / 2, -d / 2, w / 2, -d / 2 + 4.6)
    k = 0
    length, width = (w, d) if along else (d, w)
    a = -length / 2 + 6.0
    while a < length / 2 - 1.4:
        for b in (-width / 4 - 0.3, width / 4 + 0.3) if width > 9 else (0.0,):
            pos, turn = ((a, 0.0, b), math.pi / 2) if along else ((b, 0.0, a), 0.0)
            if p.put("theatre_seats", pos, turn, k=k % 3):
                k += 1
                for s in range(6):
                    off = -1.5 + 0.6 * s
                    if along:
                        _spot(p, "seats", a, b + off, -math.pi / 2)
                    else:
                        _spot(p, "seats", b + off, a, math.pi)
        a += 1.1


def _turned(pos, turn, x, z):
    """A point (x, z) in a piece's frame, placed at pos turned by turn, in the room's frame."""
    c, n = math.cos(turn), math.sin(turn)
    return pos[0] + x * c + z * n, pos[2] - x * n + z * c


def _f_lecture_hall(p, w, d, rng):
    """A lectern and a screen at the front, tiers rising to the back (each
    0.3 m, an aisle up one side: you walk up them), down the long way."""
    _use(p, "lectern", "projector_wall")
    along = w > d + 2.0
    p.wall("projector_wall", "w" if along else "n", 0.0)
    p.free("lectern", (-w / 2 + 2.0, d / 4) if along else (w / 4, -d / 2 + 2.0), -math.pi / 2 if along else math.pi)
    length = w if along else d
    k = 0
    for j in range(int((length - 5.0) // TIER)):
        a = -length / 2 + 4.6 + TIER * j
        name = f"tier_{j}"
        if (name, 0) not in p.cache:     # each tier on a riser as high as the ones before it
            tier = Mesh()
            tier.merge(_piece("lecture_tier").world_mesh(), translate(0.0, 0.3 * j, 0.0))
            if j:
                tier.merge(box(6.4, 0.3 * j, TIER, "wood_veneer", center=(0.7, 0.15 * j, 0.0)))
            p.register(name, _one(name, tier))
        pos, turn = ((a, 0.0, 0.7), math.pi / 2) if along else ((0.7, 0.0, a), 0.0)
        if p.put(name, pos, turn, k=k % 3, solid=False):     # you walk up the tiers: no obstacle
            k += 1
            for s in range(7):
                x, z = _turned(pos, turn, -2.2 + 0.73 * s, -0.35)
                _spot(p, "seats", x, z, turn + math.pi)


def _f_cafeteria(p, w, d, rng):
    """The serving line along the back wall, rows of lunch tables."""
    _use(p, "serving_line", "lunch_table", "tray_rack", "bin", "vending")
    got = p.wall("serving_line", "n", -w / 5)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.3, 3), 0.0]
    p.free("tray_rack", (-w / 2 + 0.8, -d / 2 + 2.2))
    k = 0
    for j in range(int((d - 4.0) // 2.2)):
        for i in range(max(1, int((w - 1.0) // 3.0))):
            x, z = -w / 2 + 2.0 + 3.0 * i, -d / 2 + 3.6 + 2.2 * j
            if p.put("lunch_table", (x, 0.0, z), 0.0, k=k % 3):
                k += 1
                _spot(p, "seats", x - 0.6, z + 0.65, math.pi)
                _spot(p, "seats", x + 0.6, z - 0.65, 0.0)
    _walls(p, "vending", ["e"], w, d, step=1.2)
    p.free("bin", (w / 2 - 0.6, d / 2 - 0.8))


def _f_kitchen(p, w, d, rng):
    _use(p, "kitchen_run", "fridge", "storage_rack", "workbench")
    _walls(p, "kitchen_run", ["n"], w, d, step=2.5)
    _walls(p, "fridge", ["e"], w, d, step=1.0)
    p.free("storage_rack", (-w / 2 + 1.0, 0.0), math.pi / 2)


def _f_locker_room(p, w, d, rng):
    _walls(p, "lockers", ["n", "w", "e"], w, d, step=1.7)
    _use(p, "locker_bench")
    for k in range(2):
        p.free("locker_bench", (0.0, -d / 6 + k * 1.6), 0.0, k=k)


def _f_school_hall(p, w, d, rng):
    """Lockers down both walls (middle and high), notices, a drinking fountain."""
    long_x = w >= d
    sides = ("n", "s") if long_x else ("w", "e")
    length = w if long_x else d
    _use(p, "lockers", "corkboard", "water_fountain", "trophy_case", "bin")
    k = 0
    for side in sides:
        at = -length / 2 + 1.2
        while at < length / 2 - 1.2:
            name = "corkboard" if (k % 7 == 3) else "lockers"
            if p.wall(name, side, at, k=k % 3):
                k += 1
            at += 1.7
    p.wall("water_fountain", sides[0], length / 4)


def _f_infant_hall(p, w, d, rng):
    """Cubbies and coat hooks, children's drawings on the walls."""
    long_x = w >= d
    sides = ("n", "s") if long_x else ("w", "e")
    length = w if long_x else d
    _use(p, "cubbies", "art_board", "water_fountain")
    k = 0
    for side in sides:
        at = -length / 2 + 2.0
        while at < length / 2 - 2.0:
            if p.wall("art_board" if k % 3 else "cubbies", side, at, k=k % 3):
                k += 1
            at += 3.0
    p.wall("water_fountain", sides[0], length / 4)


def _f_campus_hall(p, w, d, rng):
    """A college corridor: notice boards, benches, a vending machine."""
    long_x = w >= d
    sides = ("n", "s") if long_x else ("w", "e")
    length = w if long_x else d
    _use(p, "corkboard", "school_bench", "vending", "water_fountain")
    k = 0
    for side in sides:
        at = -length / 2 + 3.0
        while at < length / 2 - 3.0:
            name = ("corkboard", "school_bench", "corkboard", "school_bench", "corkboard", "vending")[k % 6]
            got = p.wall(name, side, at, k=k % 3)
            if got:
                k += 1
                if name == "school_bench":
                    _spot(p, "seats", got[0][0], got[0][2], got[1])
            at += 4.5
    p.wall("water_fountain", sides[0], length / 4)


def _f_entrance_hall(p, w, d, rng):
    _use(p, "trophy_case", "school_bench", "plant")
    p.wall("trophy_case", "w", 0.0)
    got = p.wall("school_bench", "e", 0.0)
    if got:
        _spot(p, "seats", got[0][0], got[0][2], got[1])
    p.free("plant", (w / 2 - 0.6, d / 2 - 1.4))


def _f_front_office(p, w, d, rng):
    _use(p, "reception_desk", "filing_cabinet", "desk", "office_chair", "copier", "corkboard")
    got = p.free("reception_desk", (0.0, -d / 6), math.pi / 2 if w < d else 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.7, 3), 0.0]
    _walls(p, "filing_cabinet", ["n"], w, d, step=0.6)
    p.free("copier", (w / 2 - 0.8, -d / 2 + 1.2))
    p.wall("corkboard", "e", d / 4)


def _f_principal_office(p, w, d, rng):
    M._f_private_office(p, w, d, rng)
    _use(p, "trophy_case")
    p.wall("trophy_case", "e", 0.0)


def _f_nurse(p, w, d, rng):
    _use(p, "nurse_cot", "med_cabinet", "desk", "office_chair", "basin")
    for k in range(2):
        p.wall("nurse_cot", "w", -d / 4 + k * 2.2, k=k)
    p.wall("med_cabinet", "e", 0.0)
    got = p.wall("desk", "n", w / 4)
    _seat_at(p, got, 0.7)
    p.wall("basin", "e", d / 3)


def _f_dance_studio(p, w, d, rng):
    _use(p, "barre", "piano")
    _walls(p, "barre", ["n", "e"], w, d, step=3.2)
    p.wall("piano", "w", 0.0)


def _f_storeroom(p, w, d, rng):
    _walls(p, "storage_rack", ["n", "e", "w"], w, d, step=2.0)


FILLS = dict(M.FILLS, classroom=_f_classroom, kinder_room=_f_kinder_room, science_lab=_f_science_lab,
             art_room=_f_art_room, music_room=_f_music_room, band_room=_f_band_room, computer_lab=_f_computer_lab,
             workshop=_f_workshop, library=_f_library, study_hall=_f_study_hall, staff_room=_f_staff_room,
             seminar_room=_f_seminar_room, faculty_office=_f_faculty_office, student_lounge=_f_student_lounge,
             gym=_f_gym, multipurpose_hall=_f_multipurpose_hall, auditorium=_f_auditorium,
             lecture_hall=_f_lecture_hall, cafeteria=_f_cafeteria, campus_cafe=M._f_cafe, kitchen=_f_kitchen,
             locker_room=_f_locker_room, school_hall=_f_school_hall, entrance_hall=_f_entrance_hall,
             front_office=_f_front_office, principal_office=_f_principal_office, nurse=_f_nurse,
             dance_studio=_f_dance_studio, storeroom=_f_storeroom, school_toilets=M._f_toilets,
             utility=_f_storeroom)


def _ruined(fill, decay):
    """A room's fill gone to ruin: its furniture thinned out, then debris,
    fallen ceiling tiles, toppled desks, puddles and weeds."""
    def run(p, w, d, rng):
        if fill is not None and rng.random() > decay * 0.6:
            fill(p, w, d, rng)
        _use(p, "debris", "fallen_tiles", "puddle", "weeds", "toppled_desk")
        for k in range(int(round(decay * (1 + w * d / 25)))):
            name = rng.choice(["debris", "fallen_tiles", "fallen_tiles", "puddle", "weeds", "toppled_desk"])
            p.free(name, (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)), rng.uniform(0, math.pi), k=k % 3)
    return run


# --------------------------------------------------------------------------- styles

PAINTS = ["paint_cream", "paint_sage", "paint_slate", "paint_accent", "drywall"]
SERVICE = {"stairwell": "block", "lift": "block", "utility": "block", "storeroom": "block",
           "school_toilets": "bath_tile", "locker_room": "wall_tile", "kitchen": "kitchen_tile", "gym": "gym",
           "gym_void": "gym", "auditorium": "stage", "auditorium_void": "stage", "lecture_hall": "wood_veneer",
           "lecture_void": "wood_veneer", "library": "wood_veneer", "entrance_hall": "brick_buff"}
LEVEL_BAND = {"elementary": 0, "middle": 1, "high": 2, "college": 3}


def style_for(variant="high", seed=0, decay=None):
    """The walkable builder's style for a school: painted classrooms,
    block walls in the stairs and stores, tiled toilets and kitchen, a maple
    gym, vinyl tile down the corridors; grime, dead lights and broken glass
    when it has run down."""
    rng = H.rng_for("school-style", variant, seed)
    prog = SP.VARIANTS[variant]
    level = prog["level"]
    decay = prog["decay"] if decay is None or decay < 0 else decay
    dead = decay >= 0.5
    inner_by = dict(SERVICE)
    rooms = set(SP.TEACHING) | {"staff_room", "faculty_office", "student_lounge", "front_office", "principal_office",
                                "nurse", "dance_studio", "cafeteria", "campus_cafe", "study_hall"}
    for k in sorted(rooms):
        if k not in inner_by:
            inner_by[k] = rng.pick(PAINTS)
    inner_by["school_hall"] = rng.pick(["hall", "hall_green", "block"])
    if dead:
        inner_by = {k: ("grime" if v not in ("bath_tile", "kitchen_tile") else v) for k, v in inner_by.items()}
    floor = {"default": "school_tile", "gym": "gym_floor", "dance_studio": "gym_floor", "stairwell": "concrete",
             "utility": "concrete", "storeroom": "concrete", "school_toilets": "floor_tile",
             "locker_room": "floor_tile",
             "kitchen": "kitchen_tile", "library": "carpet_tile", "study_hall": "carpet_tile",
             "auditorium": "carpet_grey", "lecture_hall": "carpet_tile", "staff_room": "carpet_grey",
             "principal_office": "carpet_grey", "faculty_office": "carpet_grey", "student_lounge": "carpet_tile",
             "entrance_hall": "terrazzo", "multipurpose_hall": "gym_floor", "campus_cafe": "laminate",
             "kinder_room": "carpet_tile", "seminar_room": "carpet_tile"}
    if level == "college":
        floor["school_hall"] = "terrazzo"
    if dead:
        floor = {k: ("dirty_floor" if v not in ("concrete",) else v) for k, v in floor.items()}
    ceiling_by = {"stairwell": "concrete", "utility": "concrete", "storeroom": "concrete", "gym_void": "panel_light",
                  "auditorium_void": "panel_dark", "lecture_void": "ceiling_tile"}
    light_by = {"stairwell": None, "lift": None, "utility": None, "school_hall": "strips", "library": "pendant",
                "gym_void": "panels", "auditorium_void": "panels"}
    lamp = "dead_panel" if dead else "light_panel"
    st = dict(M.BASE)
    st.update(
        layout=LAYOUT, wall_fn=school_wall, faces=FACES, fills=dict(FILLS), inner="drywall", inner_by=inner_by,
        floor=floor, frame="gunmetal", foundation="concrete", slab_edge="concrete", rail="steel", rail_top="steel",
        tread="concrete", post="concrete", lamp=lamp, ceiling_mat="stained_ceiling" if dead else "ceiling_tile",
        ceiling_by=ceiling_by, light="panels", light_by=light_by, shade="white_paint",
        glass="broken_glass" if dead else "glass", lift_wall="steel", lift_floor="tile_dark", lift_back="mirror",
        lift_panel="lift_panel", two_faced=True, open_posts=False)
    if level == "elementary":
        st["fills"].update(classroom=_f_infant_class, school_hall=_f_infant_hall)
    elif level == "college":
        st["fills"].update(school_hall=_f_campus_hall)
    if dead:
        st["fills"] = {k: _ruined(v, decay) for k, v in st["fills"].items()}
        st["fills"].update({k: _ruined(None, decay) for k in ("stairwell",)})
    elif decay > 0:
        st["fills"] = {k: (_ruined(v, decay) if H.rng_for("school-decay", k, seed).random() < decay else v)
                       for k, v in st["fills"].items()}
    outer = rng.pick(["brick", "brick_buff", "render"] if level != "college" else ["brick_buff", "cladding", "render"])
    if dead and rng.random() < 0.6:
        outer = "graffiti"
    st["outer"] = [[outer] for _ in range(prog["floors"])]
    st["decay"] = decay
    st["level"] = level
    return st


# --------------------------------------------------------------------------- the building

@functools.lru_cache(maxsize=8)
def plan_for(variant="high", seed=0, decay=-1.0):
    return SP.generate(variant, seed, decay)


def _roof(m, p, st, rng):
    """A flat roof over everything, a parapet round it, plant and vents."""
    top = len(p.floors) - 1
    y = p.floors[top]["y"] + p.floors[top]["height"]
    x0, z0, x1, z1 = p.extent
    face = st["outer"][0][0] if st["outer"][0][0] in ("brick", "brick_buff", "render", "cladding") else "render"
    roof = Mesh()
    roof.merge(box(x1 - x0, 0.244, z1 - z0, {"top": "roof_tar", "default": "concrete"},  # clear of the ceilings
                   center=((x0 + x1) / 2, y + 0.008, (z0 + z1) / 2)))
    for (a, b, c, d) in ((x0 - T, z0 - T, x1 + T, z0), (x0 - T, z1, x1 + T, z1 + T), (x0 - T, z0, x0, z1),
                         (x1, z0, x1 + T, z1)):
        roof.merge(box(c - a, 0.9, d - b, {"top": "metal", "default": face},
                       center=((a + c) / 2, y + 0.45, (b + d) / 2)))
    for k in range(max(3, int((x1 - x0) * (z1 - z0) / 300))):
        x, z = rng.uniform(x0 + 3, x1 - 3), rng.uniform(z0 + 3, z1 - 3)
        roof.merge(box(2.4, 1.2, 1.6, {"default": "galvanised", "top": "vent"}, center=(x, y + 0.73, z)))
    m.add("roof", roof)
    asm.box_collider(m, "roof", (x0 - T, y - 0.12, z0 - T), (x1 + T, y + 0.13, z1 + T))


def _entrance(m, p, st, band):
    """A canopy on posts over the main doors, the school's name over it, a
    cornice band round the building."""
    door = p.doors[0]
    ex, _, ez = p.edge(0, tuple(door["cell"]), door["side"])
    ex += 1.0           # the middle of the two glass doors
    g = p.floors[0]["height"]
    c = Mesh()
    c.merge(box(8.0, 0.3, 4.0, {"top": "roof_metal", "default": "panel_dark"}, center=(ex, g - 0.9, ez + 2.0)))
    for x in (-3.7, 3.7):
        c.merge(box(0.3, g - 1.05, 0.3, "brick", center=(ex + x, (g - 1.05) / 2, ez + 3.8)))
    c.merge(box(7.6, 1.3, 0.2, "panel_dark", center=(ex, g - 0.1, ez + 4.0)))
    decal(c, (ex, g - 0.1, ez + 4.11), (1.0, 0.0, 0.0), 7.4, 1.2, "school_sign", BANDS[band])
    m.add("canopy", c)
    for x in (-3.7, 3.7):
        asm.box_collider(m, "canopy", (ex + x - 0.15, 0.0, ez + 3.65), (ex + x + 0.15, g - 1.05, ez + 3.95))


def _grounds(m, p, st, rng, level, dead):
    """In front: a drop-off loop and a car park, the flag, the sign, a
    school bus; behind: a playground (elementary), an outdoor court and
    bike racks (middle, high) or a quad (college)."""
    x0, z0, x1, z1 = p.extent
    band = LEVEL_BAND[level]
    g = Mesh()
    depth = 18.0
    g.merge(box(x1 - x0 + 16.0, 0.1, 4.0, "paving", center=(0.0, -0.06, z1 + T + 2.0)))
    g.merge(box(x1 - x0 + 16.0, 0.1, depth, "asphalt", center=(0.0, -0.06, z1 + T + 4.0 + depth / 2)))
    g.merge(box(x1 - x0 + 2 * T, 0.15, 0.3, "kerb", center=(0.0, 0.0, z1 + T + 4.0)))
    for k in range(int((x1 - x0) // 2.6)):
        x = x0 + 1.3 + 2.6 * k
        g.merge(box(0.1, 0.012, 5.0, "road_white", center=(x, 0.0, z1 + T + 4.0 + depth - 3.0)))
    g.merge(box(x1 - x0, 0.012, 0.1, "road_white", center=(0.0, 0.0, z1 + T + 4.0 + depth - 5.5)))
    back = 22.0
    g.merge(box(x1 - x0 + 16.0, 0.1, back, "lawn", center=(0.0, -0.06, z0 - T - back / 2)))
    for k in range(int((x1 - x0) // 3) if dead else 0):
        g.merge(box(rng.uniform(0.4, 1.6), 0.02, rng.uniform(0.3, 1.0), "moss",
                    center=(rng.uniform(x0, x1), -0.005, rng.uniform(z1 + 5, z1 + depth))))
    m.add("grounds", g)
    asm.box_collider(m, "grounds", (x0 - 8.0, -0.11, z1 + T), (x1 + 8.0, -0.01, z1 + T + 4.0 + depth))
    asm.box_collider(m, "grounds", (x0 - 8.0, -0.11, z0 - T - back), (x1 + 8.0, -0.01, z0 - T))
    ex = p.edge(0, tuple(p.doors[0]["cell"]), "s")[0] + 1.0
    asm.place(m, piece("flagpole"), (ex - 7.0, 0.0, z1 + T + 2.0), 0.0, "flagpole")
    sign = monument_sign(band)
    asm.place(m, sign, (x0 + 6.0, 0.0, z1 + T + 4.0 + depth + 1.5), 0.0, "monument_sign")
    bus = car("school_bus", rng.randrange(1000))
    asm.place(m, bus, (ex + 10.0, 0.0, z1 + T + 7.0), math.pi / 2, "school_bus")
    lamp = "dead_lamp_post" if dead else "lamp_post"
    for k in range(max(2, int((x1 - x0) // 20))):
        asm.place(m, piece(lamp), (x0 + 8 + k * 20, 0.0, z1 + T + 4.0 + depth / 2), 0.0, f"lamp_{k + 1}")
    yard = Mesh()
    zc = z0 - T - back / 2
    if level == "elementary":
        cx = (x0 + x1) / 2 + 6.0
        yard.merge(box(22.0, 0.06, 14.0, "playground_mat", center=(cx, -0.02, zc)))
        for k in range(8):       # hopscotch
            yard.merge(box(0.6, 0.012, 0.6, "paint_yellow" if k % 2 else "white_paint",
                           center=(cx - 9.0 + (k % 2) * 0.7, 0.015, zc - 4.0 + k * 0.7)))
        fence = Mesh()
        for (a, b, c_, d) in ((cx - 11, zc - 7, cx + 11, zc - 6.95), (cx - 11, zc + 6.95, cx + 11, zc + 7),
                              (cx - 11, zc - 7, cx - 10.95, zc + 7), (cx + 10.95, zc - 7, cx + 11, zc + 7)):
            fence.merge(box(c_ - a, 1.2, d - b, "chainlink", center=((a + c_) / 2, 0.6, (b + d) / 2)))
        m.add("fence", fence)
        for name, pos in (("climbing_frame", (cx - 3.0, zc)), ("slide", (cx + 3.0, zc - 2.0)),
                          ("swing_set", (cx + 5.0, zc + 4.0)), ("sandpit", (cx - 6.0, zc + 4.0)),
                          ("school_bench", (cx - 8.0, zc - 5.5))):
            asm.place(m, piece(name), (pos[0], 0.0, pos[1]), 0.0, name)
    elif level in ("middle", "high"):
        cx = (x0 + x1) / 2 + 8.0
        yard.merge(box(28.0, 0.06, 15.0, "asphalt", center=(cx, -0.02, zc)))
        for (w, d, x, z) in ((26.0, 0.08, cx, zc - 7.0), (26.0, 0.08, cx, zc + 7.0), (0.08, 14.0, cx - 13.0, zc),
                             (0.08, 14.0, cx + 13.0, zc), (0.08, 14.0, cx, zc)):
            yard.merge(box(w, 0.012, d, "white_paint", center=(x, 0.015, z)))
        asm.place(m, piece("hoop_post"), (cx - 13.0, 0.0, zc), math.pi / 2, "hoop_west")
        asm.place(m, piece("hoop_post"), (cx + 13.0, 0.0, zc), -math.pi / 2, "hoop_east")
        for k in range(2):
            asm.place(m, piece("bike_rack"), (x0 + 6.0 + k * 4.0, 0.0, z0 - T - 3.0), 0.0, f"bike_rack_{k + 1}")
        for k in range(2):
            asm.place(m, piece("picnic_table"), (x0 + 6.0 + k * 3.5, 0.0, z0 - T - 9.0), 0.0, f"picnic_{k + 1}")
    else:
        cx = (x0 + x1) / 2
        yard.merge(box(3.0, 0.03, back - 2.0, "paving", center=(cx, 0.0, zc)))
        yard.merge(box(x1 - x0 - 10.0, 0.03, 3.0, "paving", center=(cx, 0.0, zc)))
        asm.place(m, piece("sculpture"), (cx, 0.0, zc), 0.0, "sculpture")
        for k, (dx, dz) in enumerate(((-12, -6), (12, -6), (-12, 6), (12, 6), (-24, 0), (24, 0))):
            asm.place(m, piece("campus_tree"), (cx + dx, 0.0, zc + dz), 0.0, f"tree_{k + 1}")
        for k, dx in enumerate((-6, 6)):
            asm.place(m, piece("school_bench"), (cx + dx, 0.0, zc + 2.6), math.pi, f"bench_{k + 1}")
            asm.place(m, piece("picnic_table"), (cx + dx * 2.6, 0.0, zc - 4.0), 0.0, f"picnic_{k + 1}")
    if yard.tris:
        m.add("yard", yard)


def _field(m, p, seed, level):
    """The sports field behind the lawn (middle, high and college): a track
    round an American football field with soccer goals under the goal
    posts (sports/field school_field); a college's has league stands."""
    from . import sports
    x0, z0, x1, z1 = p.extent
    size = "small_league" if level == "college" else "school"
    f = sports.field("school_field", seed, size=size, decals=False)
    fx0, fz0, fx1, fz1 = f.meta["extent"]
    pos = ((x0 + x1) / 2 - (fx0 + fx1) / 2, 0.0, z0 - T - 22.0 - fz1)
    asm.place(m, f, pos, 0.0, "field")
    return [round(pos[0] + fx0, 3), round(pos[2] + fz0, 3), round(pos[0] + fx1, 3), round(pos[2] + fz1, 3)]


def building(variant="high", seed=0, decay=-1.0, furnished=True, outside=True, fields=True):
    """A walkable school (see the module docstring)."""
    p = plan_for(variant, seed, decay)
    st = style_for(variant, seed, p.meta["decay"])
    dead = p.meta["decay"] >= 0.5
    level = SP.VARIANTS[variant]["level"]
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_school_{variant}_{seed}")
    rng = H.rng_for("school-outside", variant, seed)
    _roof(m, p, st, rng)
    _entrance(m, p, st, LEVEL_BAND[level])
    field = None
    if outside:
        _grounds(m, p, st, rng, level, dead)
        if fields and level != "elementary":
            field = _field(m, p, seed, level)
    W._to_layout(m, LAYOUT)
    m.meta["variant"] = variant
    m.meta["school"] = dict(p.meta, field=field)
    return m


def furniture(variant="student_desk", seed=0):
    m = FURNITURE[variant]()
    m.name = f"school_{variant}_{seed}"
    return m


def _clips(variant, seed, **params):
    from .dungeon import _joint_frames
    return _joint_frames(building(variant, seed, **params))


register("walkable", "school", building, SP.KINDS,
         ("walkable", "building", "modern", "school", "interior"), LAYOUT, clips=_clips,
         params={"decay": Param(-1.0, -1.0, 1.0, "how run down (0 to 1; -1: the variant's own)"),
                 "furnished": Param(True, doc="put the furniture in"),
                 "outside": Param(True, doc="the car park, the bus, the flag, the playground, court or quad"),
                 "fields": Param(True, doc="the track and football field behind (middle, high, college)")})
register("school", "furniture", furniture, PIECES, ("furniture", "modern", "school", "interior"), LAYOUT)
