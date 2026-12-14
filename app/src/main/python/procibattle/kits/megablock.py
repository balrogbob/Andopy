"""Cyber megablocks: towers of about a hundred storeys you can walk through,
from the plans of procibattle.megaplan (atlas "mega"), built a few storeys
at a time: a game builds the storeys round the player, by seed, and shows
the shell (the whole tower's outside, cheap) for the rest.

  walkable/megablock  arcology, hab_stack, corp_spire, vertical_slum:
             storeys `level` to `level + span - 1` (the roof is storey
             meta["megablock"]["storeys"]), furnished: a street storey with
             security gates, shops, a loading dock; a mall round an atrium
             with escalators, bars, noodle counters, arcades and a food
             court; sky lobbies; habs (a room, a shower room and a bed
             alcove) round light wells with bridges over them; capsule dorms;
             clinics with wards and surgeries; server farms; hydroponic farms;
             offices and an executive top; a roof with a landing pad. Switchback
             stairs up every storey, express lifts (the street, each sky lobby
             and the top) and local lifts (each storey of a zone) that work:
             meta["lifts"], each with the storeys it serves
  megablock/shell      the same tower from outside, in a few thousand
             triangles and the cyber city kit's "neon" atlas: lit windows,
             neon, signs, ledges at the sky lobbies, skybridge stubs, the pad
             and masts on top; a part per run of storeys (meta["runs"]) so a
             game can hide the run the player is in and build those storeys
  megablock/furniture  each piece on its own (server_row, hydro_rack,
             capsule_stack, noodle_counter, arcade_cabinet, surgery_chair, ...)

    m = registry.build("walkable/megablock", "arcology", 3, level=40, span=2)
    m.meta["megablock"]["kinds"][40]       # what storey 40 is
"""

import functools
import math

from .. import assembly as asm
from .. import megaplan as MP
from .. import plan as P
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, sphere, translate
from ..registry import Param, register
from . import cyber as CY
from . import houses as H
from . import interiors as I
from . import modern as M
from . import walkable as W

LAYOUT = "mega"
SHELL_LAYOUT = "neon"
C = P.C
T = I.THICK
NEONS = ["neon_pink", "neon_cyan", "neon_green", "neon_yellow", "neon_purple", "neon_orange"]


def _one(name, m, kind="furniture"):
    return H.one(name, m, kind, LAYOUT)


# --------------------------------------------------------------------------- walls

FACES = dict(M.FACES, streaked_concrete="streaked_concrete", panel_cyber="panel_cyber", panel_dark="panel_dark",
             panel_light="panel_light", hab_panel="hab_panel", clinic_tile="clinic_tile", mural="mural",
             graffiti="graffiti", tile_dark="tile_dark", megablock="megablock")
SOLID = ["streaked_concrete", "panel_cyber", "panel_dark", "megablock"]


def mega_wall(style="panel_light", opening="none", height=3.0, glass="glass"):
    """One 2 m wall piece (see modern.modern_wall) in the megablock's finishes."""
    mesh, leaf = M.modern_wall(style, opening, height, glass, faces=FACES, solid=SOLID)
    swap = {"stone": "cast_concrete"}   # the modern kit's sills
    if any(t[6] in swap for t in mesh.tris):
        mesh.tris = [t[:6] + (swap.get(t[6], t[6]),) for t in mesh.tris]
    return mesh, leaf


# --------------------------------------------------------------------------- furniture

def _rack_body(m, x, w, front="server_rack"):
    m.merge(box(w, 2.1, 1.0, {"front": front, "back": front, "default": "panel_dark"}, center=(x, 1.05, 0.0)))


def server_rack():
    """A single rack, its front toward +z."""
    m = Mesh()
    _rack_body(m, 0.0, 0.6)
    return _one("server_rack", m)


def server_row():
    """Four racks in a row (both faces lit), a cable tray over them."""
    m = Mesh()
    for k in range(4):
        _rack_body(m, -0.9 + 0.6 * k, 0.58)
    m.merge(box(2.5, 0.08, 0.4, "galvanised", center=(0.0, 2.35, 0.0)))
    for x in (-1.1, 1.1):
        m.merge(box(0.04, 0.25, 0.04, "metal", center=(x, 2.22, 0.0)))
    m.merge(box(2.4, 0.06, 0.25, "cable_bundle", center=(0.0, 2.42, 0.0)))
    return _one("server_row", m)


def cooling_unit():
    """A computer-room air handler against a wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.8, 2.0, 0.9, {"front": "louvre", "default": "panel_light"}, center=(0.0, 1.0, 0.45)))
    m.merge(box(1.6, 0.06, 0.7, "vent", center=(0.0, 2.03, 0.45)))
    m.merge(box(0.3, 0.12, 0.02, "screen", center=(0.6, 1.7, 0.91)))
    for x in (-0.6, -0.3):
        m.merge(cylinder(0.06, 0.06, 0.5, "galvanised", 6, "y", (x, 2.3, 0.2)))
    return _one("cooling_unit", m)


def hydro_rack():
    """Three tiers of hydroponic trays under grow lights, open both sides."""
    m = Mesh()
    w, d = 2.4, 0.8
    for x in (-w / 2 + 0.03, w / 2 - 0.03):
        for z in (-d / 2 + 0.03, d / 2 - 0.03):
            m.merge(box(0.05, 2.3, 0.05, "galvanised", center=(x, 1.15, z)))
    for k, y in enumerate((0.35, 1.05, 1.75)):
        m.merge(box(w, 0.12, d, {"top": "hydro_tray", "default": "white_paint"}, center=(0.0, y, 0.0)))
        m.merge(box(w - 0.1, 0.04, 0.1, "grow_light", center=(0.0, y + 0.6, 0.0)))
        for x in (-0.7, 0.0, 0.7):  # leaves standing up out of the trays
            m.merge(sphere(0.16, "leaves", 3, 6, (x, y + 0.14, 0.0)))
    m.merge(cylinder(0.025, 0.025, w, "hose", 5, "x", (0.0, 2.2, -0.3)))
    return _one("hydro_rack", m)


def capsule_stack():
    """Two capsule pods one above the other against a wall (back on z = 0),
    their hatches toward +z, a ladder to the top one."""
    m = Mesh()
    for k in range(2):
        y = 0.1 + k * 1.15
        m.merge(box(1.3, 1.1, 2.1, {"front": "capsule", "default": "white_paint"}, center=(0.0, y + 0.55, 1.05)))
        m.merge(box(0.9, 0.04, 0.02, NEONS[(k * 3) % 6], center=(0.0, y + 1.0, 2.11)))
    m.merge(box(1.3, 0.1, 2.1, "gunmetal", center=(0.0, 0.05, 1.05)))
    for x in (0.5, 0.75):
        m.merge(box(0.04, 2.3, 0.04, "metal", center=(x, 1.15, 2.18)))
    for k in range(5):
        m.merge(box(0.29, 0.03, 0.03, "metal", center=(0.625, 0.4 + k * 0.42, 2.18)))
    return _one("capsule_stack", m)


def noodle_counter():
    """A noodle bar against the wall (back on z = 0): pots and a menu board
    behind, a counter in front with a neon edge."""
    m = Mesh()
    m.merge(box(2.4, 0.9, 0.6, "steel", center=(0.0, 0.45, 0.3)))
    for x in (-0.7, 0.0, 0.7):
        m.merge(cylinder(0.2, 0.2, 0.3, "metal", 10, "y", (x, 1.05, 0.3)))
    m.merge(box(2.2, 0.9, 0.05, "menu_board", center=(0.0, 1.85, 0.03)))
    m.merge(box(1.9, 1.05, 0.4, {"top": "countertop", "default": "panel_dark"}, center=(0.35, 0.525, 1.35)))
    m.merge(box(1.9, 0.04, 0.03, "neon_pink", center=(0.35, 0.95, 1.56)))
    m.merge(box(2.6, 0.3, 0.05, {"front": "glyph_bar", "default": "panel_dark"}, center=(0.0, 2.5, 0.6)))
    return _one("noodle_counter", m)


def bar_counter():
    """A bar against the wall (back on z = 0): bottles on lit shelves, a
    counter with a glowing lip, room for the keeper between."""
    m = Mesh()
    m.merge(box(2.8, 2.0, 0.35, "dark_wood", center=(0.0, 1.0, 0.17)))
    for k, y in enumerate((1.0, 1.45)):
        m.merge(box(2.6, 0.03, 0.3, "light_strip", center=(0.0, y, 0.25)))
        for j in range(9):
            m.merge(cylinder(0.04, 0.04, 0.28, ["glass", "neon_green", "neon_orange"][(j + k) % 3], 5, "y",
                             (-1.15 + 0.29 * j, y + 0.16, 0.25)))
    m.merge(box(2.0, 1.1, 0.5, {"top": "countertop", "default": "panel_cyber"}, center=(0.4, 0.55, 1.35)))
    m.merge(box(2.0, 0.03, 0.03, "neon_cyan", center=(0.4, 1.08, 1.61)))   # (a way in behind at the left end)
    return _one("bar_counter", m)


def stool():
    m = Mesh()
    m.merge(cylinder(0.18, 0.18, 0.06, "leather", 8, "y", (0.0, 0.76, 0.0)))
    m.merge(cylinder(0.03, 0.03, 0.73, "chrome", 5, "y", (0.0, 0.37, 0.0)))
    m.merge(cylinder(0.2, 0.2, 0.03, "chrome", 8, "y", (0.0, 0.015, 0.0)))
    return _one("stool", m)


def high_table():
    m = Mesh()
    m.merge(cylinder(0.4, 0.4, 0.04, "panel_dark", 10, "y", (0.0, 1.05, 0.0)))
    m.merge(cylinder(0.04, 0.04, 1.03, "chrome", 5, "y", (0.0, 0.52, 0.0)))
    m.merge(cylinder(0.25, 0.25, 0.03, "chrome", 8, "y", (0.0, 0.015, 0.0)))
    m.merge(cylinder(0.41, 0.41, 0.02, "neon_purple", 10, "y", (0.0, 1.02, 0.0)))
    return _one("high_table", m)


def food_stall():
    """A food court stall: a counter under a lit awning, a menu board and a griddle."""
    m = Mesh()
    m.merge(box(2.2, 1.0, 1.0, {"top": "countertop", "default": "panel_cyber"}, center=(0.0, 0.5, 0.0)))
    m.merge(box(2.0, 0.04, 0.6, "gunmetal", center=(0.0, 1.02, -0.1)))
    for x in (-1.05, 1.05):
        m.merge(box(0.08, 2.5, 0.08, "metal", center=(x, 1.25, -0.45)))
    m.merge(box(2.4, 0.08, 1.3, "panel_dark", center=(0.0, 2.5, 0.1)))
    m.merge(box(2.4, 0.4, 0.06, {"front": "menu_board", "back": "menu_board", "default": "panel_dark"},
                center=(0.0, 2.3, -0.45)))
    m.merge(box(2.4, 0.04, 0.04, "neon_orange", center=(0.0, 2.46, 0.75)))
    return _one("food_stall", m)


def arcade_cabinet():
    """An arcade cabinet (front toward +z, back on z = 0): a tilted screen,
    a lit marquee and a control deck."""
    m = Mesh()
    m.merge(box(0.7, 1.9, 0.7, "panel_dark", center=(0.0, 0.95, 0.35)))
    m.merge(box(0.6, 0.45, 0.02, "screen", center=(0.0, 1.35, 0.0)).transformed(
        compose(translate(0.0, 0.0, 0.72), rot_x(-0.25))))
    m.merge(box(0.66, 0.22, 0.04, "glyph_bar", center=(0.0, 1.78, 0.71)))
    m.merge(box(0.7, 0.08, 0.3, "panel_cyber", center=(0.0, 0.98, 0.85)))
    for x in (-0.15, 0.15):
        m.merge(cylinder(0.02, 0.02, 0.08, "paint_red", 5, "y", (x, 1.06, 0.85)))
    for x in (-0.36, 0.36):
        m.merge(box(0.02, 1.9, 0.02, NEONS[0 if x < 0 else 1], center=(x, 0.95, 0.71)))
    return _one("arcade_cabinet", m)


def tech_display():
    """A glass counter of gadgets with a hologram over it."""
    m = Mesh()
    m.merge(box(1.6, 0.9, 0.6, {"top": "glass", "default": "panel_dark"}, center=(0.0, 0.45, 0.0)))
    for x in (-0.45, 0.0, 0.45):
        m.merge(box(0.2, 0.04, 0.14, "screen", center=(x, 0.6, 0.0)))
    m.merge(cylinder(0.14, 0.14, 0.04, "holo", 10, "y", (0.0, 0.93, 0.0)))
    m.merge(cylinder(0.04, 0.22, 0.5, "holo", 8, "y", (0.0, 1.2, 0.0)))
    return _one("tech_display", m)


def clothes_rack():
    m = Mesh()
    m.merge(box(1.6, 0.04, 0.04, "chrome", center=(0.0, 1.55, 0.0)))
    for x in (-0.78, 0.78):
        m.merge(box(0.04, 1.55, 0.04, "chrome", center=(x, 0.78, 0.0)))
        m.merge(box(0.04, 0.04, 0.5, "chrome", center=(x, 0.02, 0.0)))
    for k in range(7):
        mat = ["cloth_red", "fabric_teal", "fabric_mustard", "leather", "fabric_grey"][k % 5]
        m.merge(box(0.06, 0.9, 0.5, mat, center=(-0.6 + 0.2 * k, 1.05, 0.0)))
    return _one("clothes_rack", m)


def surgery_chair():
    """A reclined surgery chair with an overhead lamp on an arm and a tool tray."""
    m = Mesh()
    m.merge(cylinder(0.25, 0.3, 0.5, "chrome", 10, "y", (0.0, 0.25, 0.0)))
    seat = Mesh()
    seat.merge(box(0.7, 0.12, 1.9, "leather", center=(0.0, 0.0, 0.0)))
    m.merge(seat.transformed(compose(translate(0.0, 0.65, 0.0), rot_x(0.12))))
    m.merge(box(0.06, 2.2, 0.06, "steel", center=(-0.7, 1.1, -0.9)))
    m.merge(box(0.06, 0.06, 1.0, "steel", center=(-0.7, 2.2, -0.4)))
    m.merge(cylinder(0.3, 0.15, 0.15, "white_paint", 10, "y", (-0.5, 2.1, 0.1)))
    m.merge(cylinder(0.25, 0.25, 0.02, "lamp_white", 10, "y", (-0.5, 2.02, 0.1)))
    m.merge(box(0.5, 0.04, 0.35, "steel", center=(0.65, 1.0, 0.3)))
    m.merge(cylinder(0.02, 0.02, 1.0, "steel", 5, "y", (0.65, 0.5, 0.3)))
    return _one("surgery_chair", m)


def med_bed():
    """A ward bed (head against the wall, back on z = 0) with rails, and a
    vital-signs monitor on a stand by it."""
    m = Mesh()
    m.merge(box(0.95, 0.5, 2.05, "steel", center=(0.0, 0.3, 1.05)))
    m.merge(box(0.9, 0.16, 1.95, "linen", center=(0.0, 0.62, 1.05)))
    m.merge(box(0.6, 0.1, 0.4, "linen", center=(0.0, 0.75, 0.3)))
    m.merge(box(0.95, 0.9, 0.06, "white_paint", center=(0.0, 0.6, 0.03)))
    for x in (-0.5, 0.5):
        m.merge(box(0.03, 0.25, 0.9, "chrome", center=(x, 0.85, 1.2)))
    m.merge(cylinder(0.02, 0.02, 1.6, "chrome", 5, "y", (0.75, 0.8, 0.3)))
    m.merge(box(0.4, 0.3, 0.06, {"front": "med_screen", "default": "white_paint"}, center=(0.75, 1.5, 0.35)))
    return _one("med_bed", m)


def med_cabinet():
    m = Mesh()
    m.merge(box(1.2, 1.9, 0.45, {"front": "white_paint", "default": "white_paint"}, center=(0.0, 0.95, 0.22)))
    m.merge(box(1.18, 0.02, 0.4, "glass", center=(0.0, 1.0, 0.24)))
    m.merge(box(0.3, 0.3, 0.02, "cross_sign", center=(0.0, 1.65, 0.46)))
    return _one("med_cabinet", m)


def lab_bench():
    """A lab bench against the wall: a worktop, screens and racks of glassware."""
    m = Mesh()
    m.merge(box(2.4, 0.9, 0.7, {"top": "white_paint", "default": "steel"}, center=(0.0, 0.45, 0.35)))
    for x in (-0.6, 0.5):
        m.merge(box(0.55, 0.35, 0.03, "med_screen", center=(x, 1.3, 0.12)))
    for k in range(5):
        m.merge(cylinder(0.04, 0.04, 0.22, "glass", 6, "y", (0.9 - 0.12 * k, 1.01, 0.4)))
    return _one("lab_bench", m)


def security_gate():
    """Two turnstile pods and a scanning arch over the way through (the way along z)."""
    m = Mesh()
    for x in (-0.65, 0.65):
        m.merge(box(0.3, 1.0, 1.2, {"top": "panel_cyber", "default": "steel"}, center=(x, 0.5, 0.0)))
        m.merge(box(0.18, 0.04, 0.2, "screen", center=(x, 1.02, 0.4)))
        m.merge(box(0.06, 2.5, 0.2, "panel_dark", center=(x * 1.4, 1.25, 0.0)))
    m.merge(box(1.9, 0.2, 0.2, "panel_dark", center=(0.0, 2.5, 0.0)))
    m.merge(box(1.6, 0.03, 0.12, "holo", center=(0.0, 2.38, 0.0)))
    return _one("security_gate", m)


def guard_desk():
    """A desk with a wall of camera screens behind it (back on z = 0)."""
    m = Mesh()
    m.merge(box(2.0, 1.2, 0.06, "screen", center=(0.0, 1.6, 0.04)))
    m.merge(box(2.1, 1.3, 0.04, "panel_dark", center=(0.0, 1.6, 0.0)))
    m.merge(box(2.0, 0.75, 0.6, {"top": "countertop", "default": "panel_dark"}, center=(0.0, 0.375, 1.0)))
    m.merge(box(0.5, 0.3, 0.03, "monitor", center=(0.3, 0.95, 0.85)))
    return _one("guard_desk", m)


def planter():
    """A long concrete planter of soil and shrubs."""
    m = Mesh()
    m.merge(box(1.8, 0.6, 0.7, {"top": "soil", "default": "cast_concrete"}, center=(0.0, 0.3, 0.0)))
    for x in (-0.55, 0.0, 0.55):
        m.merge(sphere(0.32, "leaves", 4, 6, (x, 0.85, 0.0)))
    m.merge(box(1.8, 0.03, 0.03, "light_strip", center=(0.0, 0.58, 0.36)))
    return _one("planter", m)


def bench():
    m = Mesh()
    m.merge(box(1.8, 0.06, 0.45, "galvanised", center=(0.0, 0.45, 0.0)))
    for x in (-0.75, 0.75):
        m.merge(box(0.06, 0.45, 0.4, "panel_dark", center=(x, 0.22, 0.0)))
    return _one("bench", m)


def waiting_seats():
    """A row of four joined seats (facing +z)."""
    m = Mesh()
    m.merge(box(2.4, 0.05, 0.1, "metal", center=(0.0, 0.3, 0.0)))
    for k in range(4):
        x = -0.9 + 0.6 * k
        m.merge(box(0.5, 0.06, 0.45, "plastic_grey", center=(x, 0.45, 0.02)))
        m.merge(box(0.5, 0.45, 0.05, "plastic_grey", center=(x, 0.7, -0.22)))
    for x in (-1.1, 1.1):
        m.merge(box(0.05, 0.42, 0.4, "metal", center=(x, 0.21, 0.0)))
    return _one("waiting_seats", m)


def neon_sign():
    """A glyph sign in a neon frame, flat on a wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.6, 0.6, 0.06, {"front": "glyph_bar", "default": "panel_dark"}, center=(0.0, 2.2, 0.03)))
    for y in (1.88, 2.52):
        m.merge(box(1.7, 0.03, 0.03, "neon_pink", center=(0.0, y, 0.08)))
    return _one("neon_sign", m)


def ad_panel():
    """A screen of adverts on a wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.4, 0.9, 0.05, {"front": "ad_screen", "default": "panel_dark"}, center=(0.0, 1.7, 0.03)))
    return _one("ad_panel", m)


def zone_sign():
    """A lit storey sign by the lifts (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.0, 0.9, 0.05, {"front": "zone_sign", "default": "panel_dark"}, center=(0.0, 1.9, 0.03)))
    return _one("zone_sign", m)


def weights():
    """A rack of dumbbells and a bench."""
    m = Mesh()
    m.merge(box(1.6, 0.8, 0.5, "gunmetal", center=(0.0, 0.4, 0.25)))
    for k in range(6):
        m.merge(cylinder(0.08, 0.08, 0.3, "rubber", 8, "x", (-0.6 + 0.24 * k, 0.9, 0.25)))
    m.merge(box(0.35, 0.4, 1.2, {"top": "leather", "default": "metal"}, center=(0.0, 0.2, 1.3)))
    return _one("weights", m)


def treadmill():
    m = Mesh()
    m.merge(box(0.8, 0.2, 1.8, {"top": "rubber", "default": "gunmetal"}, center=(0.0, 0.1, 0.0)))
    for x in (-0.38, 0.38):
        m.merge(box(0.05, 1.2, 0.05, "gunmetal", center=(x, 0.7, -0.8)))
    m.merge(box(0.8, 0.3, 0.12, {"front": "screen", "default": "gunmetal"}, center=(0.0, 1.3, -0.82)))
    return _one("treadmill", m)


def crate_stack():
    m = Mesh()
    m.merge(box(1.2, 1.0, 1.2, "crate", center=(0.0, 0.5, 0.0)))
    m.merge(box(1.0, 0.8, 1.0, "crate", center=(0.1, 1.4, -0.05)))
    m.merge(box(1.25, 0.12, 1.25, "dark_wood", center=(0.0, 0.06, 0.0)))
    return _one("crate_stack", m)


def landing_pad():
    """A landing pad's markings (12 x 12 m), on the deck, and its edge lights."""
    m = Mesh()
    s = 6.0
    m.poly([(-s, 0.03, s), (s, 0.03, s), (s, 0.03, -s), (-s, 0.03, -s)], "pad_marking",
           outward=(0.0, -1.0, 0.0), uvs=[(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])
    for k in range(8):
        a = k * math.pi / 4
        m.merge(cylinder(0.08, 0.1, 0.08, "lamp_green", 6, "y", (math.cos(a) * s * 0.95, 0.04, math.sin(a) * s * 0.95)))
    return _one("landing_pad", m)


def mast():
    """A lattice mast with a red light on top."""
    m = Mesh()
    for k in range(8):
        y = k * 1.5
        m.merge(box(0.6 - k * 0.05, 0.05, 0.6 - k * 0.05, "metal", center=(0.0, y + 0.75, 0.0)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.merge(cylinder(0.04, 0.03, 12.0, "metal", 4, "y", (sx * 0.25, 6.0, sz * 0.25)))
    m.merge(sphere(0.15, "lamp_red", 3, 6, (0.0, 12.15, 0.0)))
    return _one("mast", m)


def escalator(height=4.0, cells=2):
    """An escalator one cell wide rising toward -z over `cells` cells (from
    z = cells to -cells: two for a low storey, four keeps a tall one walkable)
    to `height`: steps, glass balustrades with rubber handrails and lit
    skirts (the walkable kit places it like a straight stair)."""
    m = Mesh()
    n = max(int(round(height / 0.2)), 2)
    half = cells * C / 2
    run = 2 * half - 0.8
    rise, step = height / n, run / n
    w = 1.0
    m.merge(box(w, 0.04, 0.4, "tread_plate", center=(0.0, 0.0, half - 0.2)))
    m.merge(box(w, 0.04, 0.4, "tread_plate", center=(0.0, height - 0.02, -half + 0.2)))
    for k in range(n):
        top = (k + 1) * rise
        z = half - 0.4 - step * (k + 0.5)
        m.merge(box(w, 0.06, step + 0.02, {"top": "escalator", "default": "metal"}, center=(0.0, top - 0.03, z)))
        m.merge(box(w, rise - 0.04, 0.03, "metal", center=(0.0, top - rise / 2 - 0.03, z + step / 2 - 0.015)))
    slope = math.atan2(height, run)
    length = math.hypot(height, run)
    for x in (-w / 2 - 0.06, w / 2 + 0.06):
        side = Mesh()
        side.merge(box(0.04, 0.9, length, "glass", center=(0.0, 0.55, 0.0)))
        side.merge(box(0.1, 0.06, length, "rubber", center=(0.0, 1.0, 0.0)))
        side.merge(box(0.08, 0.3, length, {"default": "steel", "front": "light_strip"}, center=(0.0, -0.05, 0.0)))
        m.merge(side.transformed(compose(translate(x, height / 2, 0.0), rot_x(slope))))
    m.merge(box(w + 0.3, 0.35, length * 0.98, "panel_cyber", center=(0.0, 0.0, 0.0)).transformed(
        compose(translate(0.0, height / 2 - 0.25, 0.0), rot_x(slope))))
    out = H.one("escalator", m, "stairs", LAYOUT, direction="up", height=height)
    return out


FURNITURE = {f.__name__: f for f in (
    server_rack, server_row, cooling_unit, hydro_rack, capsule_stack, noodle_counter, bar_counter, stool, high_table,
    food_stall, arcade_cabinet, tech_display, clothes_rack, surgery_chair, med_bed, med_cabinet, lab_bench,
    security_gate, guard_desk, planter, bench, waiting_seats, neon_sign, ad_panel, zone_sign, weights, treadmill,
    crate_stack, landing_pad, mast)}
FURNITURE["escalator"] = escalator
_CYBER = {"vending": "vending", "holo_kiosk": "holo_kiosk", "antenna": "antenna", "dish": "dish"}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    if name in FURNITURE:
        return FURNITURE[name]()
    if name in _CYBER:
        return CY.prop(_CYBER[name], 0)
    return M.piece(name)


def piece(name):
    """A piece by name: this kit's (PIECES), the cyber kit's vending, holo_kiosk,
    antenna and dish, or any of the modern kit's."""
    return _piece(name)


# --------------------------------------------------------------------------- rooms

def _use(p, *names):
    for n in names:
        if (n, 0) not in p.cache:
            p.register(n, _piece(n))


_spot, _seat_at, _first = M._spot, M._seat_at, M._first


def _f_hab(p, w, d, rng):
    """A kitchenette on the far wall, a sofa facing a screen, a small table."""
    _use(p, "kitchen_run", "fridge", "sofa_2", "tv_unit", "dining_table", "dining_chair", "ad_panel", "plant")
    got = _first(p, "kitchen_run", [("n", 0.0), ("w", -d / 4), ("e", -d / 4)])
    if got:
        _seat_at(p, got, 0.8)
    _first(p, "fridge", [("n", w / 2 - 0.5), ("e", -d / 2 + 0.6)])
    side = "w" if rng.random() < 0.5 else "e"
    other = "e" if side == "w" else "w"
    got = p.wall("sofa_2", side, d / 6)
    if got:
        p.spots["seats"].append([round(got[0][0], 3), 0.0, round(got[0][2], 3), round(got[1], 4)])
    p.wall("tv_unit", other, d / 6)
    p.group("dining_table", "dining_chair", (0.0, -d / 6))
    p.free("plant", (w / 2 - 0.5, d / 2 - 1.4))


def _f_hab_bath(p, w, d, rng):
    _use(p, "toilet", "basin", "shower")
    _first(p, "shower", [("n", 0.0), ("w", 0.0)])
    _first(p, "toilet", [("w", d / 4), ("e", d / 4), ("w", 0.0)])
    _first(p, "basin", [("e", -d / 4), ("w", -d / 4), ("e", 0.0)])


def _f_hab_bed(p, w, d, rng):
    _use(p, "bed_single", "wardrobe", "nightstand")
    got = _first(p, "bed_single", [("n", 0.0), ("w", 0.0), ("e", 0.0)])
    if got:
        (x, _, z), t = got
        p.spots["beds"].append([round(x, 3), 0.0, round(z, 3), round(t, 4)])
    _first(p, "wardrobe", [("e", d / 4), ("w", d / 4), ("e", 0.0)])


def _f_capsule_dorm(p, w, d, rng):
    """Capsule stacks down both long walls, lockers at the end."""
    _use(p, "capsule_stack", "storage_rack", "vending")
    walls = ["w", "e"] if d >= w else ["n"]
    span = d if d >= w else w
    k = 0
    for s in walls:
        at = -span / 2 + 0.8
        while at < span / 2 - 1.6:
            got = p.wall("capsule_stack", s, at, k=k)
            if got:
                (x, _, z), t = got
                for lv in (0.4, 1.55):
                    p.spots["beds"].append([round(x + math.sin(t) * 1.0, 3), lv, round(z + math.cos(t) * 1.0, 3),
                                            round(t, 4)])
                k += 1
            at += 1.45
    p.wall("vending", "n" if d >= w else "w", 0.0)


def _f_washroom(p, w, d, rng):
    _use(p, "cubicle", "basin", "shower")
    M._f_toilets(p, w, d, rng)
    p.wall("shower", "w" if w <= d else "n", d / 4)


def _f_ward(p, w, d, rng):
    _use(p, "med_bed", "med_cabinet", "waiting_seats", "plant")
    side = "n" if w >= d else "w"
    span = w if side == "n" else d
    k = 0
    for at in [(-span / 2 + 1.0 + 1.6 * i) for i in range(int((span - 1.0) // 1.6))]:
        got = p.wall("med_bed", side, at, k=k)
        if got:
            (x, _, z), t = got
            p.spots["beds"].append([round(x + math.sin(t) * 1.0, 3), 0.0, round(z + math.cos(t) * 1.0, 3),
                                    round(t, 4)])
            k += 1
    p.wall("med_cabinet", "e" if side == "n" else "n", 0.0)


def _f_surgery(p, w, d, rng):
    _use(p, "surgery_chair", "med_cabinet", "lab_bench", "med_bed")
    got = p.free("surgery_chair", (0.0, -0.3), math.pi / 2 if w > d else 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x - 0.9, 3), 0.0, round(z, 3), round(math.pi / 2, 4)]
        p.spots["beds"].append([round(x, 3), 0.7, round(z, 3), 0.0])
    p.wall("med_cabinet", "n", w / 2 - 0.8)
    _first(p, "lab_bench", [("w", 0.0), ("e", 0.0)])


def _f_clinic_lab(p, w, d, rng):
    _use(p, "lab_bench", "med_cabinet", "office_chair")
    for k, s in enumerate(["n", "w", "e"]):
        got = p.wall("lab_bench", s, 0.0, k=k)
        if got:
            _seat_at(p, got, 0.9)
    p.free("med_cabinet", (0.0, 0.0))


def _f_pharmacy(p, w, d, rng):
    _use(p, "med_cabinet", "shop_counter", "shop_shelf")
    for k, s in enumerate(["n", "n", "w", "e"]):
        p.wall("med_cabinet" if k < 2 else "shop_shelf", s, (k % 2 - 0.5) * 1.6, k=k)
    got = p.free("shop_counter", (0.0, d / 2 - 1.8), math.pi)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.6, 3), 0.0]


def _f_server_room(p, w, d, rng):
    """Rows of racks across the room (hot and cold aisles), coolers on the wall."""
    _use(p, "server_row", "cooling_unit")
    along_x = w >= d
    span, depth = (w, d) if along_x else (d, w)
    n = 0
    for b in [(-depth / 2 + 2.4 + 2.2 * i) for i in range(int((depth - 3.6) // 2.2) + 1)]:
        for a in [(-span / 2 + 1.8 + 2.8 * i) for i in range(int((span - 2.0) // 2.8))]:
            pos = (a, 0.0, b) if along_x else (b, 0.0, a)
            if p.put("server_row", pos, 0.0 if along_x else math.pi / 2, k=n % 3):
                n += 1
    for k, s in enumerate(["n", "w", "e"] if along_x else ["w", "n", "s"]):
        p.wall("cooling_unit", s, 0.0, k=k)
    if n:
        p.spots["work"].append([0.0, 0.0, round(d / 2 - 1.2, 3), math.pi])


def _f_hydro_farm(p, w, d, rng):
    _use(p, "hydro_rack", "storage_rack")
    along_x = w >= d
    span, depth = (w, d) if along_x else (d, w)
    n = 0
    for b in [(-depth / 2 + 1.4 + 1.9 * i) for i in range(int((depth - 2.4) // 1.9) + 1)]:
        for a in [(-span / 2 + 1.6 + 2.7 * i) for i in range(int((span - 1.8) // 2.7))]:
            pos = (a, 0.0, b) if along_x else (b, 0.0, a)
            if p.put("hydro_rack", pos, 0.0 if along_x else math.pi / 2, k=n % 3):
                n += 1
                if n % 3 == 1:
                    _spot(p, "work", pos[0], pos[2] + (0.75 if along_x else 0.0), math.pi if along_x else 0.0)
    p.wall("storage_rack", "e" if along_x else "n", 0.0)


def _shop_sign(p, rng):
    _use(p, "neon_sign", "ad_panel")
    p.wall("neon_sign", "n", 0.0, off=0.0)


def _f_noodle_bar(p, w, d, rng):
    _use(p, "noodle_counter", "stool", "high_table", "neon_sign")
    got = p.wall("noodle_counter", "n", 0.0)
    if got:
        (x, _, z), t = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z + 0.75, 3), 0.0]
        for k in range(3):
            sx = x - 0.8 + 0.8 * k
            if p.put("stool", (sx, 0.0, z + 2.0), 0.0, k=k):
                _spot(p, "seats", sx, z + 2.0, math.pi)
    for k, xz in enumerate([(-w / 4, d / 4), (w / 4, d / 4)]):
        p.free("high_table", xz, 0.0, k=k)
    p.wall("neon_sign", "w", 0.0)


def _f_bar(p, w, d, rng):
    _use(p, "bar_counter", "stool", "high_table", "sofa_2", "neon_sign", "arcade_cabinet")
    got = p.wall("bar_counter", "n", 0.0)
    if got:
        (x, _, z), t = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z + 0.6, 3), 0.0]
        for k in range(3):
            sx = x - 0.9 + 0.9 * k
            if p.put("stool", (sx, 0.0, z + 1.95), 0.0, k=k):
                _spot(p, "seats", sx, z + 1.95, math.pi)
    for k, xz in enumerate([(-w / 4, d / 4), (w / 4, d / 5)]):
        p.free("high_table", xz, 0.0, k=k)
    got = _first(p, "sofa_2", [("w", d / 5), ("e", d / 5)])
    if got:
        p.spots["seats"].append([round(got[0][0], 3), 0.0, round(got[0][2], 3), round(got[1], 4)])
    _first(p, "arcade_cabinet", [("e", -d / 4), ("w", -d / 4)])


def _f_arcade(p, w, d, rng):
    _use(p, "arcade_cabinet", "vending", "neon_sign")
    k = 0
    for s in ("n", "w", "e"):
        span = w if s == "n" else d
        for at in [(-span / 2 + 0.6 + 0.85 * i) for i in range(int((span - 1.8) // 0.85))]:
            got = p.wall("arcade_cabinet", s, at, k=k)
            if got:
                k += 1
                _seat_at(p, got, 1.1, "seats")
    p.free("vending", (0.0, 0.0))


def _f_tech_shop(p, w, d, rng):
    _use(p, "tech_display", "shop_shelf", "shop_counter", "holo_kiosk", "ad_panel")
    for k, s in enumerate(["n", "w", "e"]):
        p.wall("shop_shelf", s, 0.0, k=k)
    p.free("tech_display", (0.0, -0.4))
    got = p.free("shop_counter", (w / 4, d / 2 - 1.8), math.pi)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.6, 3), 0.0]
    p.wall("ad_panel", "n", w / 4)


def _f_clothes_shop(p, w, d, rng):
    _use(p, "clothes_rack", "shop_counter", "plant")
    for k, xz in enumerate([(-w / 4, -d / 4), (w / 4, -d / 4), (0.0, d / 8)]):
        p.free("clothes_rack", xz, 0.0 if w >= d else math.pi / 2, k=k)
    got = _first(p, "shop_counter", [("w", d / 4), ("e", d / 4)])
    if got:
        _seat_at(p, got, 0.7, "keeper")
        p.spots["keeper"] = p.spots.pop("keeper")[0]


def _f_pawn_shop(p, w, d, rng):
    _use(p, "shop_shelf", "storage_rack", "shop_counter", "crate_stack", "tech_display")
    for k, s in enumerate(["n", "w", "e", "n"]):
        p.wall("storage_rack" if k % 2 else "shop_shelf", s, (k // 3) * 1.6 - 0.8, k=k)
    got = p.free("shop_counter", (0.0, d / 2 - 2.2), math.pi)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.6, 3), 0.0]
    p.free("crate_stack", (-w / 3, -d / 4))


def _f_street_clinic(p, w, d, rng):
    _use(p, "surgery_chair", "med_cabinet", "waiting_seats", "neon_sign")
    _f_surgery(p, w, d, rng)
    p.wall("waiting_seats", "e" if w < d else "w", d / 4)


def _f_food_stall(p, w, d, rng):
    _use(p, "food_stall", "high_table", "stool")
    got = p.free("food_stall", (0.0, -d / 2 + 1.0), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.75, 3), 0.0]
    p.free("high_table", (0.0, d / 6), 0.0)


def _f_gym(p, w, d, rng):
    _use(p, "weights", "treadmill", "ad_panel")
    for k, s in enumerate(["n", "w"]):
        p.wall("weights", s, 0.0, k=k)
    for k in range(3):
        got = p.free("treadmill", (-w / 4 + k * 1.0, 0.2), 0.0, k=k)
        if got:
            _spot(p, "work", got[0][0], got[0][2], math.pi)


def _f_entrance_hall(p, w, d, rng):
    """Security gates across the hall, a guard desk, planters and screens."""
    _use(p, "security_gate", "guard_desk", "planter", "holo_kiosk", "zone_sign", "ad_panel")
    for k, x in enumerate((-2.0, 2.0)):
        p.put("security_gate", (x, 0.0, 0.0), 0.0, k=k)
    got = _first(p, "guard_desk", [("w", -d / 4), ("e", -d / 4)])
    if got:
        _seat_at(p, got, 0.7, "keeper")
        p.spots["keeper"] = p.spots.pop("keeper")[0]
    for k, xz in enumerate([(-w / 2 + 1.2, d / 2 - 1.8), (w / 2 - 1.2, d / 2 - 1.8)]):
        p.free("planter", xz, math.pi / 2, k=k)
    p.free("holo_kiosk", (w / 4, -d / 4))
    p.wall("ad_panel", "n", 0.0)


def _f_loading_dock(p, w, d, rng):
    _use(p, "crate_stack", "storage_rack")
    for k in range(4):
        p.free("crate_stack", (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, 0.0)), rng.uniform(0, 1.5), k=k)
    for k, s in enumerate(["w", "e"]):
        p.wall("storage_rack", s, 0.0, k=k)


def _f_security(p, w, d, rng):
    _use(p, "guard_desk", "storage_rack", "office_chair")
    got = p.wall("guard_desk", "n", 0.0)
    if got:
        _seat_at(p, got, 0.7, "keeper")
        p.spots["keeper"] = p.spots.pop("keeper")[0]
    p.wall("storage_rack", "w" if w < d else "e", 0.0)


def _f_utility(p, w, d, rng):
    _use(p, "storage_rack", "cooling_unit")
    p.wall("cooling_unit", "n", 0.0)
    p.wall("storage_rack", "w" if w < d else "e", 0.0)


def _f_laundry(p, w, d, rng):
    _use(p, "washing_machine", "bench")
    for k in range(int((w - 0.4) // 0.7)):
        p.wall("washing_machine", "n", -w / 2 + 0.5 + 0.7 * k, k=k)
    p.free("bench", (0.0, d / 4))


def _f_gallery(p, w, d, rng, things):
    """A gallery's furniture: kept to its walkways (the void is blocked already)."""
    names = [t for t, _ in things]
    _use(p, *names)
    for k, (name, near) in enumerate(things):
        p.free(name, (near[0] * w / 2, near[1] * d / 2), 0.0 if abs(near[0]) < 0.5 else math.pi / 2, k=k)


def _f_concourse(p, w, d, rng):
    _f_gallery(p, w, d, rng, [("planter", (-0.7, 0.4)), ("planter", (0.7, 0.4)), ("holo_kiosk", (0.0, 0.1)),
                              ("vending", (-0.85, -0.2)), ("bench", (0.0, 0.75)), ("zone_sign", (0.5, -0.9))])


def _f_mall_gallery(p, w, d, rng):
    _f_gallery(p, w, d, rng, [("food_stall", (-0.3, 0.3)), ("food_stall", (0.3, 0.3)), ("high_table", (0.0, 0.0)),
                              ("high_table", (-0.5, -0.1)), ("high_table", (0.5, -0.1)), ("planter", (0.0, 0.8)),
                              ("holo_kiosk", (-0.8, 0.8)), ("bench", (0.8, 0.8))])


def _f_sky_lobby(p, w, d, rng):
    _use(p, "bar_counter", "sofa_3", "coffee_table", "planter", "zone_sign", "holo_kiosk", "stool")
    _f_gallery(p, w, d, rng, [("sofa_3", (-0.5, 0.2)), ("sofa_3", (0.5, 0.2)), ("coffee_table", (0.0, 0.2)),
                              ("planter", (-0.8, 0.8)), ("planter", (0.8, 0.8)), ("holo_kiosk", (0.0, 0.7))])


def _f_hab_gallery(p, w, d, rng):
    _f_gallery(p, w, d, rng, [("bench", (-0.6, 0.85)), ("vending", (0.85, 0.85)), ("planter", (0.6, 0.85)),
                              ("zone_sign", (0.5, -0.9))])


def _f_clinic_hall(p, w, d, rng):
    _use(p, "reception_desk", "waiting_seats", "plant")
    got = p.free("reception_desk", (0.0, 0.3), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x + 0.4, 3), 0.0, round(z - 0.75, 3), 0.0]
    for k, xz in enumerate([(-w / 3, -d / 8), (w / 3, -d / 8), (-w / 3, d / 4), (w / 3, d / 4)]):
        got = p.free("waiting_seats", xz, 0.0, k=k)
        if got:
            _spot(p, "seats", got[0][0], got[0][2], 0.0)


def _f_cooling_hall(p, w, d, rng):
    _use(p, "cooling_unit", "server_row")
    for k, xz in enumerate([(-w / 3, d / 8), (w / 3, d / 8), (0.0, d / 3)]):
        p.free("server_row", xz, 0.0, k=k)


def _f_hydro_hall(p, w, d, rng):
    _use(p, "hydro_rack", "crate_stack")
    for k, xz in enumerate([(-w / 3, d / 8), (w / 3, d / 8), (0.0, d / 3)]):
        p.free("hydro_rack", xz, 0.0, k=k)
    p.free("crate_stack", (-w / 3, d / 3))


def _f_office_hall(p, w, d, rng):
    _use(p, "reception_desk", "lobby_sofa", "plant", "logo_panel", "coffee_table")
    got = p.free("reception_desk", (0.0, 0.2), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x + 0.4, 3), 0.0, round(z - 0.75, 3), 0.0]
    for k, xz in enumerate([(-w / 3, d / 4), (w / 3, d / 4)]):
        p.free("lobby_sofa", xz, 0.0, k=k)
    for k, xz in enumerate([(-w / 2 + 0.6, d / 2 - 0.6), (w / 2 - 0.6, d / 2 - 0.6)]):
        p.free("plant", xz, 0.0, k=k)


def _f_penthouse_hall(p, w, d, rng):
    _use(p, "sofa_3", "armchair", "coffee_table", "planter", "art", "bar_counter")
    _f_gallery(p, w, d, rng, [("sofa_3", (-0.4, 0.2)), ("armchair", (0.4, 0.2)), ("coffee_table", (0.0, 0.2)),
                              ("planter", (-0.8, 0.8)), ("planter", (0.8, 0.8))])


def _f_exec_suite(p, w, d, rng):
    M._f_private_office(p, w, d, rng)
    _use(p, "sofa_3", "coffee_table")
    p.free("sofa_3", (0.0, d / 4), math.pi)


def _f_boardroom(p, w, d, rng):
    M._f_meeting(p, w, d, rng)


def _f_exec_lounge(p, w, d, rng):
    _f_bar(p, w, d, rng)


def _f_roof(p, w, d, rng):
    _use(p, "hvac", "cooling_unit", "mast", "dish", "antenna")
    if w * d >= 20:
        p.free("hvac", (0.0, 0.0), 0.0 if w >= d else math.pi / 2)
    p.free("mast", (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)), 0.0)
    for k in range(2):
        p.free(["dish", "antenna"][k], (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)), 0.0, k=k)


FILLS = dict(M.FILLS, hab=_f_hab, hab_bath=_f_hab_bath, hab_bed=_f_hab_bed, capsule_dorm=_f_capsule_dorm,
             washroom=_f_washroom, ward=_f_ward, surgery=_f_surgery, clinic_lab=_f_clinic_lab, pharmacy=_f_pharmacy,
             server_room=_f_server_room, hydro_farm=_f_hydro_farm, noodle_bar=_f_noodle_bar, bar=_f_bar,
             arcade=_f_arcade, tech_shop=_f_tech_shop, clothes_shop=_f_clothes_shop, pawn_shop=_f_pawn_shop,
             street_clinic=_f_street_clinic, food_stall=_f_food_stall, gym=_f_gym, entrance_hall=_f_entrance_hall,
             loading_dock=_f_loading_dock, security=_f_security, utility=_f_utility, laundry=_f_laundry,
             mall_toilets=M._f_toilets, office_toilets=M._f_toilets, concourse=_f_concourse,
             mall_gallery=_f_mall_gallery, sky_lobby=_f_sky_lobby, hab_gallery=_f_hab_gallery,
             clinic_hall=_f_clinic_hall, cooling_hall=_f_cooling_hall, hydro_hall=_f_hydro_hall,
             office_hall=_f_office_hall, penthouse_hall=_f_penthouse_hall, exec_suite=_f_exec_suite,
             boardroom=_f_boardroom, exec_lounge=_f_exec_lounge, roof=_f_roof)


# --------------------------------------------------------------------------- styles

OUTER = {"street": "panel_cyber", "mall": "panel_cyber", "sky_lobby": "curtain", "hab": "streaked_concrete",
         "capsule": "streaked_concrete", "clinic": "panel_dark", "server": "panel_dark", "hydro": "streaked_concrete",
         "office": "curtain", "penthouse": "curtain"}
SHOP_KINDS = set(MP.SHOPS) | {"gym"}


def style_for(variant, seed=0, kinds=()):
    """The walkable builder's style for a megablock: its walls outside by
    storey kind, finishes, floors, ceilings and lights by room kind."""
    rng = H.rng_for("megablock-style", variant, seed)
    slum = variant == "vertical_slum"
    corridor_wall = "graffiti" if slum else rng.pick(["paint_slate", "panel_light"])
    shop_wall = "mural" if slum else "panel_cyber"
    inner_by = {"stairwell": "concrete", "stair_head": "concrete", "lift": "concrete", "shaft": "concrete",
                "plant": "concrete", "utility": "concrete", "loading_dock": "concrete", "security": "panel_dark",
                "laundry": "wall_tile", "washroom": "bath_tile", "mall_toilets": "bath_tile",
                "office_toilets": "bath_tile", "hab_bath": "bath_tile", "hab": "hab_panel", "hab_bed": "hab_panel",
                "capsule_dorm": "panel_light", "corridor": corridor_wall, "walkway": corridor_wall,
                "promenade": "panel_cyber", "concourse": "panel_cyber", "mall_gallery": "panel_cyber",
                "sky_lobby": "paint_slate", "hab_gallery": corridor_wall, "clinic_hall": "clinic_tile",
                "ward": "clinic_tile", "surgery": "clinic_tile", "clinic_lab": "clinic_tile",
                "pharmacy": "clinic_tile", "server_room": "panel_dark", "cooling_hall": "panel_dark",
                "hydro_farm": "panel_light", "hydro_hall": "panel_light", "entrance_hall": "panel_cyber",
                "office_hall": "logo_wall", "open_office": "drywall", "meeting": "glass_partition",
                "private_office": "drywall", "penthouse_hall": "wood_veneer", "exec_suite": "wood_veneer",
                "boardroom": "glass_partition", "exec_lounge": "wood_veneer", "street_clinic": "clinic_tile",
                "noodle_bar": "wall_tile", "bar": shop_wall, "arcade": shop_wall, "tech_shop": "panel_light",
                "clothes_shop": "paint_accent", "pawn_shop": "graffiti", "food_stall": "wall_tile", "gym": "tile_dark"}
    floor = {"default": "tile_dark", "corridor": "lino", "walkway": "grate", "promenade": "terrazzo",
             "concourse": "terrazzo", "mall_gallery": "terrazzo", "sky_lobby": "floor_tile",
             "hab_gallery": "tread_plate", "clinic_hall": "clinic_tile", "cooling_hall": "grate",
             "hydro_hall": "grate", "office_hall": "terrazzo", "penthouse_hall": "wood_light",
             "hab": rng.pick(["lino", "wood_light"]), "hab_bath": "floor_tile", "hab_bed": "carpet_tile",
             "capsule_dorm": "tread_plate", "washroom": "floor_tile", "laundry": "lino", "ward": "clinic_tile",
             "surgery": "clinic_tile", "clinic_lab": "clinic_tile", "pharmacy": "clinic_tile",
             "street_clinic": "clinic_tile", "server_room": "panel_light", "hydro_farm": "grate",
             "open_office": "carpet_tile", "meeting": "carpet_tile", "private_office": "carpet_tile",
             "exec_suite": "wood_light", "boardroom": "carpet_tile", "exec_lounge": "wood_light",
             "office_toilets": "floor_tile", "mall_toilets": "floor_tile", "bar": "dark_wood", "arcade": "carpet_tile",
             "entrance_hall": "terrazzo", "loading_dock": "concrete", "utility": "concrete", "security": "lino",
             "stairwell": "concrete", "stair_head": "concrete", "lift": "concrete", "shaft": "concrete",
             "plant": "concrete", "roof": "roof_tar", "helipad": "tread_plate", "gym": "rubber"}
    dark = {"corridor", "walkway", "promenade", "concourse", "mall_gallery", "hab_gallery", "cooling_hall",
            "hydro_hall", "server_room", "loading_dock", "utility", "bar", "arcade", "noodle_bar", "pawn_shop"}
    neon = rng.pick(NEONS)
    st = dict(M.BASE)
    st.update(
        layout=LAYOUT, wall_fn=mega_wall, faces=FACES, fills=FILLS, inner="panel_light", inner_by=inner_by,
        floor=floor, frame="panel_dark", foundation="concrete", slab_edge="panel_cyber", rail="steel",
        rail_top=neon, tread="concrete", post="concrete", lamp="light_panel", below="concrete",
        ceiling_mat="ceiling_tile", ceiling_by=dict({k: "panel_dark" for k in dark}, stairwell="concrete",
                                                    stair_head="concrete", plant="concrete", hab="plaster",
                                                    hab_bed="plaster"),
        light="panels", light_by={"corridor": "strips", "walkway": "strips", "promenade": "strips",
                                  "concourse": "strips", "mall_gallery": "strips", "hab_gallery": "strips",
                                  "sky_lobby": "strips", "noodle_bar": "pendant", "bar": "pendant",
                                  "exec_lounge": "pendant", "hab": "pendant", "stairwell": None, "stair_head": None,
                                  "plant": None, "shaft": None, "lift": None},
        lamp_by={"walkway": neon, "promenade": "neon_pink", "concourse": "neon_cyan", "mall_gallery": "neon_purple",
                 "hab_gallery": neon, "sky_lobby": "neon_cyan", "hydro_farm": "grow_light", "hydro_hall": "grow_light",
                 "corridor": "light_strip", "bar": "neon_pink", "noodle_bar": "lamp_amber"},
        shade="panel_dark", lift_wall="steel", lift_floor="tile_dark", lift_back="mirror", lift_panel="lift_panel",
        straight_fn=escalator)
    outer = [[OUTER.get(k, "streaked_concrete")] for k in kinds] + [["concrete"]]
    if slum:
        outer = [[o[0] if o[0] != "curtain" else "streaked_concrete"] for o in outer]
    st["outer"] = outer
    return st


# --------------------------------------------------------------------------- the building

@functools.lru_cache(maxsize=4)
def plan_for(variant="arcology", seed=0, floors=0):
    """The plan (cached: a game builds a megablock a few storeys at a time)."""
    return MP.generate(variant, seed, floors)


def _trim(plan_dict, want):
    """The plan's meta cut down to the storeys built (and those next to them)."""
    near = set(want) | {f + 1 for f in want} | {f - 1 for f in want}
    out = dict(plan_dict)
    out["rooms"] = [r for r in plan_dict["rooms"] if r["floor"] in near]
    out["doors"] = [d for d in plan_dict["doors"] if d["floor"] in near]
    out["windows"] = [w for w in plan_dict["windows"] if w[0] in near]
    out["links"] = [k for k in plan_dict["links"] if k["floor"] in near]
    out["voids"] = {f: v for f, v in plan_dict["voids"].items() if int(f) in near}
    return out


def _street_front(m, p, seed):
    """Outside the street storey: a lit canopy over the main doors with the
    block's sign, blade signs over the shops, a wet paved apron round it."""
    rng = H.rng_for("megablock-street", p.name, seed)
    x0, z0, x1, z1 = p.extent
    g = p.floors[0]["height"]
    ext = Mesh()
    ext.merge(box(10.0, 0.25, 3.0, {"top": "roof_tar", "default": "panel_dark"}, center=(0.0, g - 0.6, z1 + T + 1.5)))
    ext.merge(box(10.0, 0.05, 0.05, "neon_cyan", center=(0.0, g - 0.72, z1 + T + 3.0)))
    ext.merge(box(8.0, 1.0, 0.15, {"front": "glyph_bar", "default": "panel_dark"}, center=(0.0, g + 0.2, z1 + T + 0.1)))
    for d in p.doors_on(0):
        if d["rooms"][1] is not None:
            continue
        r = p.rooms[d["rooms"][0]]
        if r.kind not in SHOP_KINDS and r.kind != "street_clinic":
            continue
        ex, _, ez = p.edge(0, tuple(d["cell"]), d["side"])
        dx, dz = P.SIDES[d["side"]]
        if rng.random() < 0.7:
            CY.blade_sign(ext, rng, (ex + dz * 1.2, g - 0.3, ez + dx * 1.2), (dx, dz), 2.4, 0.8,
                          rng.pick(["glyph_sign", "cross_sign" if r.kind == "street_clinic" else "glyph_sign"]))
    ext.merge(box(x1 - x0 + 8.0, 0.1, z1 - z0 + 8.0, "wet_paving", center=(0.0, -0.06, 0.0)))
    m.add("outside", ext)
    asm.box_collider(m, "outside", (x0 - 4.0, -0.11, z0 - 4.0), (x1 + 4.0, -0.01, z1 + 4.0))


def _skybridges(m, p, want):
    """A stub of skybridge (a deck, glass sides) off each sky lobby's doors."""
    for f, c, side in p.meta["skybridges"]:
        if f not in want:
            continue
        ex, y, ez = p.edge(f, tuple(c), side)
        mat = compose(translate(ex, y, ez), rot_y(W.TURN[side]))
        piece_ = Mesh()
        piece_.merge(box(2.6, 0.3, 4.0, {"top": "grate", "default": "panel_dark"}, center=(0.0, -0.15, T + 2.0)))
        for x in (-1.25, 1.25):
            piece_.merge(box(0.05, 1.1, 4.0, "glass", center=(x, 0.55, T + 2.0)))
            piece_.merge(box(0.08, 0.05, 4.0, "neon_cyan", center=(x, 1.1, T + 2.0)))
        part = p.prefix(f) + "skybridges"
        if part in m.parts:
            m.parts[part].mesh.merge(piece_.transformed(mat))
        else:
            m.add(part, piece_.transformed(mat))
        dx, dz = P.SIDES[side]
        lo = (ex + (dx * T if dx else -1.3), y - 0.3, ez + (dz * T if dz else -1.3))
        hi = (ex + (dx * (T + 4.0) if dx else 1.3), y, ez + (dz * (T + 4.0) if dz else 1.3))
        asm.box_collider(m, part, tuple(min(a, b) for a, b in zip(lo, hi)), tuple(max(a, b) for a, b in zip(lo, hi)))


def building(variant="arcology", seed=0, floors=0, level=0, span=1, furnished=True, storeys=None):
    """Storeys of a walkable megablock (see the module docstring): `level` to
    `level + span - 1` (clamped to the roof), or the list `storeys`."""
    p = plan_for(variant, seed, floors)
    n = len(p.floors) - 1
    if storeys is None:
        level = max(0, min(level, n))
        want = list(range(level, min(level + max(1, span), n + 1)))
    else:
        want = sorted({max(0, min(int(f), n)) for f in storeys})
    st = style_for(variant, seed, p.meta["kinds"])
    m = W.build(p, st, seed, floors=want, furnished=furnished, roof=False,
                name=f"walkable_megablock_{variant}_{seed}_{want[0]}_{want[-1]}")
    if 0 in want:
        _street_front(m, p, seed)
    if n in want:   # the landing pad's markings and lights on the deck
        i0, j0, i1, j1 = p.meta["pad"]
        cx, cz = (p.x(i0) + p.x(i1 - 1)) / 2, (p.z(j0) + p.z(j1 - 1)) / 2 + 1.0
        m.add("pad", FURNITURE["landing_pad"]().parts["body"].mesh, (cx, p.floors[n]["y"], cz))
        m.meta["spots"]["pad"] = [[round(cx, 3), p.floors[n]["y"], round(cz, 3), 0.0]]
    _skybridges(m, p, set(want))
    m.meta["plan"] = _trim(m.meta["plan"], want)
    m.meta["variant"] = variant
    m.meta["megablock"] = dict(p.meta, heights=[fl["height"] for fl in p.floors], ys=[fl["y"] for fl in p.floors])
    return m


def storey_at(variant, seed, y, floors=0):
    """The storey whose floor is at or below height y (for a game choosing what to build)."""
    p = plan_for(variant, seed, floors)
    out = 0
    for f, fl in enumerate(p.floors):
        if fl["y"] <= y + 1e-6:
            out = f
    return out


# --------------------------------------------------------------------------- the shell

SHELL_FACE = {"street": "shopfront", "mall": "panel_cyber", "sky_lobby": "tower_glass", "hab": "megablock",
              "capsule": "megablock", "clinic": "night_windows", "server": "panel_cyber", "hydro": "mirror_glass",
              "office": "tower_glass", "penthouse": "mirror_glass"}
FACADE_CELL = CY.FACADE_CELL   # (8 m, 12 m): a facade tile holds 4 x 4 windows of 2 m by 3 m


def _runs(kinds):
    """Consecutive storeys of the same kind: (kind, first, last)."""
    out, f = [], 0
    while f < len(kinds):
        g = f
        while g + 1 < len(kinds) and kinds[g + 1] == kinds[f] and g - f < 9:
            g += 1
        out.append((kinds[f], f, g))
        f = g + 1
    return out


def shell(variant="arcology", seed=0, floors=0, signs=0.7):
    """The megablock from outside (see the module docstring), on the same
    footprint as its walkable storeys, in the "neon" atlas."""
    p = plan_for(variant, seed, floors)
    rng = H.rng_for("megablock-shell", variant, seed)
    kinds = p.meta["kinds"]
    n = len(kinds)
    ys = [fl["y"] for fl in p.floors]
    x0, z0, x1, z1 = p.extent
    x0, z0, x1, z1 = x0 - T - 0.02, z0 - T - 0.02, x1 + T + 0.02, z1 + T + 0.02
    out = H.model(f"megablock_shell_{variant}_{seed}", "building", SHELL_LAYOUT, variant=variant)
    edge = rng.pick(NEONS)
    runs = []
    for k, (kind, a, b) in enumerate(_runs(kinds)):
        y0, y1 = ys[a], ys[b + 1]
        m = Mesh()
        mat = SHELL_FACE.get(kind, "megablock")
        cw, ch = FACADE_CELL
        if kind in ("street", "mall", "sky_lobby"):
            ch = y1 - y0
        _facade(m, x0, z0, x1, z1, y0, y1, mat, cw, ch)
        m.merge(box(x1 - x0 + 0.5, 0.3, z1 - z0 + 0.5, "panel_dark", center=((x0 + x1) / 2, y0 + 0.05, (z0 + z1) / 2)))
        if kind in ("mall", "sky_lobby", "street"):
            for (ax, az, bx, bz) in ((x0, z1 + 0.3, x1, z1 + 0.3), (x0, z0 - 0.3, x1, z0 - 0.3),
                                     (x0 - 0.3, z0, x0 - 0.3, z1), (x1 + 0.3, z0, x1 + 0.3, z1)):
                CY.strip(m, (ax, y1 - 0.2, az), (bx, y1 - 0.2, bz), rng.pick(NEONS), 0.1)
        if kind == "mall" and rng.random() < signs:
            for face, (cx, cz, nx, nz) in enumerate(((0.0, z1, 0.0, 1.0), (x1, 0.0, 1.0, 0.0), (x0, 0.0, -1.0, 0.0))):
                CY.wall_sign(m, rng, (cx, (y0 + y1) / 2, cz), (nx, nz), 9.0, max(2.0, (y1 - y0) * 0.6))
        if kind in ("hab", "capsule") and rng.random() < signs * 0.6:
            cx = rng.uniform(x0 + 6, x1 - 6)
            CY.blade_sign(m, rng, (cx, y1 - 0.5, z1), (0.0, 1.0), min(8.0, (y1 - y0) * 0.8), 1.4)
        if kind in ("hab", "capsule", "hydro"):   # air conditioners hung under the windows
            for _ in range(int((b - a + 1) * 2)):
                face = rng.randrange(4)
                along = rng.uniform(-(x1 - x0) / 2 + 2, (x1 - x0) / 2 - 2)
                yy = ys[rng.randint(a, b)] + 0.5
                c, nrm = [((along, yy, z1), (0.0, 1.0)), ((along, yy, z0), (0.0, -1.0)),
                          ((x1, yy, along), (1.0, 0.0)), ((x0, yy, along), (-1.0, 0.0))][face]
                CY.ac_unit(m, c, nrm, 1.0)
        if kind in ("office", "sky_lobby", "clinic") and rng.random() < signs * 0.4:
            CY.wall_sign(m, rng, (rng.uniform(-10, 10), (y0 + y1) / 2, z1), (0.0, 1.0), 8.0,
                         min(6.0, (y1 - y0) * 0.7), rng.pick(["holo_ad", "led_ad", "ad_screen"]))
        part = f"storeys_{a}_{b}"
        out.add(part, m)
        asm.box_collider(out, part, (x0, y0, z0), (x1, y1, z1))
        runs.append({"part": part, "kind": kind, "first": a, "last": b, "y0": y0, "y1": y1})
    # corner neon strips up the whole height, ledges at the sky lobbies, skybridge stubs
    frame = Mesh()
    top = ys[n]
    for sx in (x0, x1):
        for sz in (z0, z1):
            CY.strip(frame, (sx, 0.5, sz), (sx, top, sz), edge, 0.2)
    for f in p.meta["sky_lobbies"]:
        frame.merge(box(x1 - x0 + 1.6, 0.5, z1 - z0 + 1.6, "panel_dark", center=((x0 + x1) / 2, ys[f] - 0.25, 0.0)))
        frame.merge(box(x1 - x0 + 1.7, 0.08, z1 - z0 + 1.7, edge, center=((x0 + x1) / 2, ys[f] - 0.3, 0.0)))
    for k in range(4):   # concrete fins up the middle of each face, from the street to the roof
        for t in (-0.32, 0.32):
            if k < 2:
                fx, fz = t * (x1 - x0), (z1 if k == 0 else z0) + (0.5 if k == 0 else -0.5)
                frame.merge(box(1.2, top - 4.5, 1.0, "streaked_concrete", center=(fx, 4.5 + (top - 4.5) / 2, fz)))
            else:
                fx, fz = (x1 if k == 2 else x0) + (0.5 if k == 2 else -0.5), t * (z1 - z0)
                frame.merge(box(1.0, top - 4.5, 1.2, "streaked_concrete", center=(fx, 4.5 + (top - 4.5) / 2, fz)))
    for f, c, side in p.meta["skybridges"]:
        ex, y, ez = p.edge(f, tuple(c), side)
        dx, dz = P.SIDES[side]
        frame.merge(box(4.0 if dx else 2.6, 0.3, 2.6 if dx else 4.0, "panel_dark",
                        center=(ex + dx * (T + 2.0), y - 0.15, ez + dz * (T + 2.0))))
    out.add("frame", frame)
    # the roof: a deck, the pad, the stair heads and plant, masts and gear
    roof = Mesh()
    roof.merge(box(x1 - x0, 0.3, z1 - z0, {"top": "roof_tar", "default": "panel_dark"}, center=(0.0, top - 0.15, 0.0)))
    for (ax, az, bx, bz) in ((x0, z0, x1, z0), (x0, z1, x1, z1), (x0, z0, x0, z1), (x1, z0, x1, z1)):
        roof.merge(box(max(abs(bx - ax), 0.3), 1.1, max(abs(bz - az), 0.3), "panel_dark",
                       center=((ax + bx) / 2, top + 0.55, (az + bz) / 2)))
    i0, j0, i1, j1 = p.meta["pad"]
    pcx, pcz = (p.x(i0) + p.x(i1 - 1)) / 2, (p.z(j0) + p.z(j1 - 1)) / 2
    CY.quad(roof, (pcx, top + 0.02, pcz), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0), 12.0, 12.0, "drone_pad")
    for s in MP.STAIRS:
        roof.merge(box(4.0, 3.0, 10.0, "streaked_concrete", center=(p.x(s) + 1.0, top + 1.5,
                                                                    p.z(MP.CORE[0]) + 4.0)))
    roof.merge(box(16.0, 3.0, 8.0, {"default": "panel_dark", "front": "louvre"},
                   center=(p.x(MP.EXPRESS[0]) + 7.0, top + 1.5, p.z(MP.CORE[0]) + 3.0)))
    CY.rooftop(roof, rng, x1 - x0, (z1 - z0) * 0.4, top, 5)
    for sx in (-1, 1):
        mx, mz = sx * (x1 - 3.0), z0 + 3.0
        roof.merge(cylinder(0.25, 0.08, 14.0, "metal", 6, "y", (mx, top + 7.0, mz)))
        roof.merge(sphere(0.25, "lamp_red", 3, 6, (mx, top + 14.1, mz)))
    if rng.random() < signs:   # a billboard on the roof
        bz = z1 - 3.0
        CY.quad(roof, (0.0, top + 6.0, bz), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 18.0, 6.0,
                rng.pick(["holo_ad", "led_ad", "ad_screen"]), both=True)
        for sx in (-7.0, 7.0):
            roof.merge(box(0.3, 6.0, 0.3, "metal", center=(sx, top + 3.0, bz - 0.2)))
    if variant == "corp_spire":   # a spire on the plant room, ringed with light
        sx, sz = p.x(MP.EXPRESS[0]) + 7.0, p.z(MP.CORE[0]) + 3.0
        roof.merge(cylinder(1.2, 0.15, 40.0, "mirror_glass", 8, "y", (sx, top + 23.0, sz)))
        for k in range(4):
            r = 1.0 - k * 0.2
            roof.merge(cylinder(r + 0.1, r + 0.1, 0.25, edge, 8, "y", (sx, top + 8.0 + k * 7.0, sz)))
    elif variant == "vertical_slum":   # shacks built on the roof
        for k in range(10):
            hx, hz = rng.uniform(x0 + 3, x1 - 3), rng.uniform(z0 + 3, z0 + 12)
            w, d = rng.uniform(2.5, 4.0), rng.uniform(2.5, 4.0)
            skin = {"default": rng.pick(["roll_shutter", "graffiti", "streaked_concrete"]), "top": "galvanised"}
            roof.merge(box(w, 2.4, d, skin,
                           center=(hx, top + 1.2, hz)))
    out.add("roof", roof)
    asm.box_collider(out, "roof", (x0, top - 0.3, z0), (x1, top, z1))
    out.meta.update(runs=runs, storeys=n, kinds=kinds, ys=ys, height=round(top, 3),
                    footprint=[round(x0, 3), round(z0, 3), round(x1, 3), round(z1, 3)],
                    sky_lobbies=p.meta["sky_lobbies"], skybridges=p.meta["skybridges"])
    asm.add_socket(out, "roof", (pcx, top, pcz), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "roof", 6.0)
    asm.add_socket(out, "door", (0.0, 0.0, z1), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "storeys_0_0", 3.0)
    return out


def _facade(m, x0, z0, x1, z1, y0, y1, mat, cw, ch):
    """Four walls of a box, one whole copy of the picture about every cw x ch metres."""
    rows = max(1, round((y1 - y0) / ch))
    for (ax, az, bx, bz) in ((x0, z1, x1, z1), (x1, z1, x1, z0), (x1, z0, x0, z0), (x0, z0, x0, z1)):
        length = math.hypot(bx - ax, bz - az)
        nx, nz = (bz - az) / length, -(bx - ax) / length   # toward the inside
        inside = ((ax + bx) / 2 + nx, (y0 + y1) / 2, (az + bz) / 2 + nz)
        cols = max(1, round(length / cw))
        for c in range(cols):
            ta, tb = c / cols, (c + 1) / cols
            pa, pb = (ax + (bx - ax) * ta, az + (bz - az) * ta), (ax + (bx - ax) * tb, az + (bz - az) * tb)
            for r in range(rows):
                ya, yb = y0 + (y1 - y0) * r / rows, y0 + (y1 - y0) * (r + 1) / rows
                m.poly([(pa[0], ya, pa[1]), (pb[0], ya, pb[1]), (pb[0], yb, pb[1]), (pa[0], yb, pa[1])],
                       mat, outward=inside, uvs=[(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])


# --------------------------------------------------------------------------- assets

def furniture(variant="server_row", seed=0):
    m = FURNITURE[variant]()
    m.name = f"megablock_{variant}_{seed}"
    return m


def _clips(variant, seed, **params):
    from .dungeon import _joint_frames
    return _joint_frames(building(variant, seed, **params))


register("walkable", "megablock", building, MP.KINDS,
         ("walkable", "building", "cyber", "megablock", "interior", "scifi"), LAYOUT, clips=_clips,
         params={"floors": Param(0, 0, 160, "storeys under the roof (0: the variant's own)"),
                 "level": Param(0, 0, 160, "the first storey to build (0: the street)"),
                 "span": Param(1, 1, 8, "how many storeys to build from there"),
                 "furnished": Param(True, doc="put the furniture in")})
register("megablock", "shell", shell, MP.KINDS, ("cyber", "building", "megablock", "tower", "scifi"),
         SHELL_LAYOUT, params={"floors": Param(0, 0, 160, "storeys under the roof (0: the variant's own)"),
                               "signs": Param(0.7, 0.0, 1.0, "how many signs")})
register("megablock", "furniture", furniture, PIECES, ("furniture", "cyber", "megablock", "interior"), LAYOUT)
