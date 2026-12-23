"""Shopping malls you can walk through, from the plans of
procibattle.mallplan (atlas "mall"), furnished, with their car parks.

  walkable/mall   strip: a row of shops along a covered walkway on posts,
             an anchor supermarket or discount hall, a fascia of lit brand
             signs, a service corridor behind, a car park in front with
             bays, lamps and a pylon sign; indoor: two storeys round a
             concourse under skylights, a centre court with a fountain and
             a void over it, escalators, fire stairs and working lifts,
             shops of every kind (fashion, shoes, electronics, toys, books,
             a jeweller, sports, phones, a cafe, gifts, a salon, an
             amusement arcade), a food court, anchor stores (a department
             store, a supermarket), a cinema upstairs with its screens,
             toilets, a security office, service corridors and a dock;
             abandoned and dead_strip: the same gone to ruin (shutters,
             boarded fronts, empty units, broken glass, dead lights, stained
             ceilings, grime, debris, puddles, weeds and dumped trolleys).
             Param `decay` (0 to 1) runs any of them down.
  mall/furniture  each piece on its own (gondola, checkout, clothes_rail,
             fountain, food_counter, cinema_seats, kiosk, ...)

    m = registry.build("walkable/mall", "indoor", 2)
    m.meta["mall"]["shops"]          # [[room id, kind, storey], ...]
    m.meta["spots"]["entrance"]      # outside the main doors

Brand names on the signs are invented (malltex.py).
"""

import functools
import math

from .. import assembly as asm
from .. import mallplan as MP
from .. import plan as P
from ..mesh import Mesh, box, cylinder, sphere, translate
from ..registry import Param, register
from . import houses as H
from . import interiors as I
from . import modern as M
from . import walkable as W
from .city import decal
from .megablock import escalator

LAYOUT = "mall"
C = P.C
T = I.THICK
BANDS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]    # malltex.BRAND_BANDS (no numpy here)
CLOSED = {"vacant", "shuttered", "boarded", "dead_anchor"}
MAIN_SIGN = ("brand_sign_2", 3)       # the mall's own name; the shops take the other seven
SHOP_SIGNS = [(t, b) for t in ("brand_sign", "brand_sign_2") for b in range(4) if (t, b) != MAIN_SIGN]


def _one(name, m, kind="furniture"):
    return H.one(name, m, kind, LAYOUT)


# --------------------------------------------------------------------------- walls

FACES = dict(M.FACES, mall_public="paint_cream", grime_public="grime_wall", grime_shop="grime_wall",
             grime="grime_wall", service="paint_slate", shutter="roll_shutter", boarded="plywood",
             graffiti="graffiti", concrete="concrete")
SOLID = M.SOLID_OUTER + ["graffiti"]
PUBLIC_FACES = {"mall_public", "grime_public"}
SHOPFRONTS = {"drywall", "paint_cream", "paint_sage", "paint_slate", "paint_accent", "wood_veneer", "wall_tile",
              "grime_shop"}
SHUT = {"shutter", "boarded"}
FASCIA = 3.0    # storefronts are glazed to here; the fascia (and the signs) above


def storefront(opening="none", height=4.0, glass="glass"):
    """A 2 m shopfront from x = -1 to 1, facing +z (its back at z = -T):
    glazing on a low riser to FASCIA, a dark fascia above, and a glass door
    (or an open doorway) in the middle when there is one."""
    m = Mesh()
    top = min(FASCIA, height - 0.4)
    M._run(m, -1.0, 1.0, top, height, "panel_dark", "panel_dark", "gunmetal")
    doorway = opening in ("door", "glass_door", "arch")
    leaf = None
    for x in (-0.985, 0.985):
        m.merge(box(0.06, top, T, "chrome", center=(x, top / 2, -T / 2)))
    m.merge(box(2.0, 0.06, T, "chrome", center=(0.0, top - 0.03, -T / 2)))
    if doorway:
        hw = M.DOOR_W / 2
        for x0, x1 in ((-0.955, -hw - 0.03), (hw + 0.03, 0.955)):
            m.merge(box(x1 - x0, 0.35, T, "panel_dark", center=((x0 + x1) / 2, 0.175, -T / 2)))
            M._glass(m, x0, x1, 0.35, top - 0.06, -T / 2, glass, glass)
        M._glass(m, -hw, hw, M.DOOR_H + 0.06, top - 0.06, -T / 2, glass, glass)
        m.merge(box(2 * hw + 0.12, 0.06, T, "chrome", center=(0.0, M.DOOR_H + 0.03, -T / 2)))
        for s in (-1, 1):
            m.merge(box(0.06, M.DOOR_H, T, "chrome", center=(s * (hw + 0.03), M.DOOR_H / 2, -T / 2)))
        if opening != "arch":
            leaf = M._leaf("door_glass")
    else:
        m.merge(box(1.94, 0.35, T, "panel_dark", center=(0.0, 0.175, -T / 2)))
        M._glass(m, -0.955, 0.955, 0.35, top - 0.06, -T / 2, glass, glass)
    return m, leaf


def mall_wall(style="mall_public", opening="none", height=3.0, glass="glass"):
    """One 2 m wall piece: a storefront between a shop and the concourse (or
    the strip's walkway), a roller shutter or boards across a closed shop's
    front, else the modern kit's wall in the mall's finishes."""
    front, back = style if isinstance(style, tuple) else (style, style)
    public = front in PUBLIC_FACES or back in PUBLIC_FACES
    other = back if front in PUBLIC_FACES else front
    if public and other in SHOPFRONTS:
        return storefront(opening, height, glass)
    if public and other in SHUT:
        front = back = other
    else:
        front, back = ("grime" if s in SHUT else s for s in (front, back))
    mesh, leaf = M.modern_wall((front, back), opening, height, glass, faces=FACES, solid=SOLID)
    return mesh, leaf


# --------------------------------------------------------------------------- furniture
# (wall pieces have their backs on z = 0 and face +z; the rest stand centred)

def gondola():
    """A double-sided shelf unit of goods, 2.4 m long, with end caps."""
    m = Mesh()
    m.merge(box(2.4, 0.1, 0.9, "panel_dark", center=(0.0, 0.05, 0.0)))
    m.merge(box(2.4, 1.5, 0.84, {"front": "goods_shelf", "back": "goods_shelf", "default": "white_paint"},
                center=(0.0, 0.85, 0.0)))
    m.merge(box(2.44, 0.06, 0.9, "white_paint", center=(0.0, 1.63, 0.0)))
    return _one("gondola", m)


def wall_shelf():
    """Shelves of goods against a wall, 2 m long."""
    m = Mesh()
    m.merge(box(2.0, 2.0, 0.45, {"front": "goods_shelf", "default": "white_paint"}, center=(0.0, 1.0, 0.225)))
    m.merge(box(2.0, 0.25, 0.48, {"front": "paint_red", "default": "white_paint"}, center=(0.0, 2.12, 0.24)))
    return _one("wall_shelf", m)


def chiller():
    """A row of glass-fronted fridges against a wall, lit inside."""
    m = Mesh()
    m.merge(box(2.4, 2.1, 0.8, "appliance", center=(0.0, 1.05, 0.4)))
    m.merge(box(2.3, 1.7, 0.02, {"front": "goods_shelf", "default": "glass"}, center=(0.0, 1.05, 0.81)))
    for x in (-0.77, 0.0, 0.77):
        m.merge(box(0.04, 1.75, 0.04, "chrome", center=(x, 1.05, 0.83)))
    m.merge(box(2.3, 0.04, 0.05, "light_strip", center=(0.0, 1.95, 0.8)))
    return _one("chiller", m)


def produce_stand():
    """A tilted stand of fruit and vegetable crates."""
    m = Mesh()
    m.merge(box(1.8, 0.7, 1.0, "oak", center=(0.0, 0.35, 0.0)))
    m.merge(box(1.7, 0.2, 0.9, {"top": "produce", "default": "oak"}, center=(0.0, 0.8, 0.0)))
    m.merge(box(1.8, 0.3, 0.05, {"front": "menu_board", "default": "oak"}, center=(0.0, 1.2, -0.48)))
    return _one("produce_stand", m)


def checkout():
    """A checkout: a belt, a till on a post, a bagging shelf and a lit lane number."""
    m = Mesh()
    m.merge(box(0.8, 0.85, 2.2, {"top": "rubber", "default": "panel_light"}, center=(0.0, 0.425, 0.0)))
    m.merge(box(0.5, 0.75, 0.7, {"top": "countertop", "default": "panel_light"}, center=(0.65, 0.375, 0.6)))
    m.merge(box(0.35, 0.25, 0.3, {"front": "screen", "default": "plastic_grey"}, center=(0.15, 1.0, 0.6)))
    m.merge(cylinder(0.03, 0.03, 1.4, "chrome", 5, "y", (-0.35, 1.55, -0.9)))
    m.merge(box(0.3, 0.3, 0.06, {"front": "glow", "back": "glow", "default": "panel_dark"},
                center=(-0.35, 2.3, -0.9)))
    return _one("checkout", m)


def trolley():
    """A shopping trolley (facing +z)."""
    m = Mesh()
    m.merge(box(0.55, 0.45, 0.85, "chrome", center=(0.0, 0.75, 0.0), top=(1.15, 1.1)))
    m.merge(box(0.5, 0.04, 0.8, "galvanised", center=(0.0, 0.3, 0.0)))
    m.merge(box(0.6, 0.05, 0.05, "paint_red", center=(0.0, 1.0, -0.5)))
    for x in (-0.22, 0.22):
        for z in (-0.35, 0.35):
            m.merge(cylinder(0.05, 0.05, 0.04, "rubber", 6, "x", (x, 0.05, z)))
            m.merge(box(0.03, 0.22, 0.03, "chrome", center=(x, 0.17, z)))
    return _one("trolley", m)


def trolley_bay():
    """A row of trolleys nested in a corral (facing +z)."""
    m = Mesh()
    t = trolley().parts["body"].mesh
    for k in range(4):
        m.merge(t.transformed(translate(0.0, 0.0, -0.9 + 0.3 * k)))
    for x in (-0.4, 0.4):
        m.merge(box(0.05, 1.0, 2.4, "galvanised", center=(x, 0.5, 0.0)))
    return _one("trolley_bay", m)


def clothes_rail():
    """A round-ended rail of garments on a chrome stand."""
    m = Mesh()
    m.merge(box(1.6, 0.03, 0.03, "chrome", center=(0.0, 1.5, 0.0)))
    for x in (-0.78, 0.78):
        m.merge(box(0.03, 1.5, 0.03, "chrome", center=(x, 0.75, 0.0)))
        m.merge(box(0.06, 0.03, 0.5, "chrome", center=(x, 0.02, 0.0)))
    m.merge(box(1.5, 1.0, 0.45, {"front": "clothes", "back": "clothes", "default": "cloth_blue"},
                center=(0.0, 0.98, 0.0)))
    return _one("clothes_rail", m)


def wall_rack():
    """Garments on a wall: two tiers of rails and folded shelves above."""
    m = Mesh()
    m.merge(box(2.0, 2.3, 0.05, "wood_light", center=(0.0, 1.15, 0.025)))
    for y in (0.45, 1.35):
        m.merge(box(1.9, 0.8, 0.4, {"front": "clothes", "default": "cloth_red"}, center=(0.0, y + 0.4, 0.25)))
    m.merge(box(1.9, 0.3, 0.35, {"front": "goods_shelf", "default": "wood_light"}, center=(0.0, 2.1, 0.2)))
    return _one("wall_rack", m)


def mannequin():
    """A dressed mannequin on a round base."""
    m = Mesh()
    m.merge(cylinder(0.22, 0.22, 0.04, "chrome", 10, "y", (0.0, 0.02, 0.0)))
    m.merge(cylinder(0.02, 0.02, 0.7, "chrome", 5, "y", (0.0, 0.4, 0.0)))
    m.merge(box(0.36, 0.75, 0.22, {"default": "clothes"}, center=(0.0, 1.15, 0.0), top=(1.15, 1.0)))
    m.merge(box(0.3, 0.3, 0.2, "cloth_blue", center=(0.0, 0.7, 0.0)))
    m.merge(sphere(0.11, "white_paint", 5, 8, (0.0, 1.66, 0.0)))
    return _one("mannequin", m)


def display_table():
    """A low table of folded goods or gadgets."""
    m = Mesh()
    m.merge(box(1.4, 0.75, 0.8, {"top": "goods_shelf", "default": "wood_light"}, center=(0.0, 0.375, 0.0)))
    m.merge(box(1.2, 0.12, 0.6, {"top": "clothes", "default": "cloth_blue"}, center=(0.0, 0.81, 0.0)))
    return _one("display_table", m)


def jewel_case():
    """A glass counter of lit trays."""
    m = Mesh()
    m.merge(box(1.6, 0.6, 0.6, "dark_wood", center=(0.0, 0.3, 0.0)))
    m.merge(box(1.56, 0.04, 0.56, {"top": "rug", "default": "cloth_red"}, center=(0.0, 0.62, 0.0)))
    m.merge(box(1.6, 0.35, 0.6, "glass", center=(0.0, 0.82, 0.0)))
    m.merge(box(1.5, 0.02, 0.02, "light_strip", center=(0.0, 0.98, 0.25)))
    return _one("jewel_case", m)


def tv_wall():
    """Screens on a wall in a grid (back on z = 0)."""
    m = Mesh()
    m.merge(box(2.2, 2.0, 0.08, "panel_dark", center=(0.0, 1.4, 0.04)))
    for x in (-0.55, 0.55):
        for y in (0.85, 1.4, 1.95):
            m.merge(box(1.0, 0.5, 0.05, {"front": "screen", "default": "tv_screen"}, center=(x, y, 0.1)))
    return _one("tv_wall", m)


def counter():
    """A shop counter with a till and a screen (the keeper stands behind, at -z)."""
    m = Mesh()
    m.merge(box(1.8, 1.0, 0.6, {"top": "countertop", "default": "panel_light"}, center=(0.0, 0.5, 0.0)))
    m.merge(box(0.4, 0.25, 0.35, {"front": "screen", "default": "plastic_grey"}, center=(-0.4, 1.15, -0.05)))
    m.merge(box(0.3, 0.1, 0.3, "plastic_grey", center=(0.4, 1.05, 0.0)))
    return _one("counter", m)


def salon_chair():
    """A salon chair in front of a mirror on the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.0, 1.2, 0.04, "mirror", center=(0.0, 1.5, 0.02)))
    m.merge(box(1.0, 0.06, 0.3, "countertop", center=(0.0, 0.85, 0.17)))
    m.merge(cylinder(0.25, 0.25, 0.05, "chrome", 10, "y", (0.0, 0.03, 0.9)))
    m.merge(cylinder(0.05, 0.05, 0.4, "chrome", 6, "y", (0.0, 0.25, 0.9)))
    m.merge(box(0.55, 0.12, 0.5, "leather", center=(0.0, 0.5, 0.9)))
    m.merge(box(0.55, 0.6, 0.1, "leather", center=(0.0, 0.85, 1.12)))
    return _one("salon_chair", m)


def game_cabinet():
    """An amusement machine (back on z = 0): a lit screen, buttons, a marquee."""
    m = Mesh()
    m.merge(box(0.75, 1.8, 0.8, {"default": "paint_red", "top": "panel_dark"}, center=(0.0, 0.9, 0.4)))
    m.merge(box(0.6, 0.5, 0.05, {"front": "screen", "default": "panel_dark"}, center=(0.0, 1.35, 0.79)))
    m.merge(box(0.7, 0.08, 0.3, "panel_dark", center=(0.0, 1.0, 0.92)))
    m.merge(box(0.75, 0.25, 0.1, {"front": "brand_sign", "default": "panel_dark"}, center=(0.0, 1.95, 0.76)))
    return _one("game_cabinet", m)


def washer():
    """A row of three coin washers on a wall (back on z = 0)."""
    m = Mesh()
    for x in (-0.7, 0.0, 0.7):
        m.merge(box(0.66, 0.95, 0.7, "appliance", center=(x, 0.475, 0.35)))
        m.merge(cylinder(0.2, 0.2, 0.04, "glass", 12, "z", (x, 0.5, 0.71)))
    return _one("washer", m)


def food_counter():
    """A food court or takeaway counter (back on z = 0): a kitchen line
    behind, a brand sign and menu over the front."""
    m = Mesh()
    m.merge(box(2.6, 0.9, 0.6, "appliance", center=(0.0, 0.45, 0.3)))
    m.merge(box(2.6, 0.05, 0.6, "steel", center=(0.0, 0.92, 0.3)))
    m.merge(box(2.6, 0.9, 0.05, {"front": "menu_board", "default": "panel_dark"}, center=(0.0, 2.1, 0.03)))
    m.merge(box(2.4, 1.05, 0.5, {"top": "countertop", "front": "wall_tile", "default": "panel_light"},
                center=(0.0, 0.525, 1.55)))
    m.merge(box(2.6, 0.4, 0.08, {"front": "brand_sign", "default": "panel_dark"}, center=(0.0, 2.75, 1.7)))
    return _one("food_counter", m)


def food_table():
    """A food court table bolted to four stools."""
    m = Mesh()
    m.merge(box(1.2, 0.04, 0.8, "laminate", center=(0.0, 0.75, 0.0)))
    m.merge(cylinder(0.05, 0.05, 0.73, "chrome", 6, "y", (0.0, 0.37, 0.0)))
    for x in (-0.45, 0.45):
        for z in (-0.65, 0.65):
            m.merge(cylinder(0.17, 0.17, 0.05, "plastic_blue", 8, "y", (x, 0.45, z)))
            m.merge(cylinder(0.03, 0.03, 0.43, "chrome", 5, "y", (x, 0.22, z)))
    return _one("food_table", m)


def cinema_seats():
    """A row of five tip-up cinema seats (facing -z)."""
    m = Mesh()
    for k in range(5):
        x = -1.2 + 0.6 * k
        m.merge(box(0.52, 0.1, 0.5, "cloth_red", center=(x, 0.45, 0.0)))
        m.merge(box(0.52, 0.65, 0.1, "cloth_red", center=(x, 0.75, 0.25)))
    for k in range(6):
        m.merge(box(0.06, 0.65, 0.55, "panel_dark", center=(-1.5 + 0.6 * k, 0.33, 0.05)))
    return _one("cinema_seats", m)


def cinema_screen_wall():
    """A big screen on the wall (back on z = 0), with black masking round it."""
    m = Mesh()
    m.merge(box(7.0, 3.2, 0.06, "panel_dark", center=(0.0, 2.2, 0.03)))
    m.merge(box(6.4, 2.7, 0.04, {"front": "cinema_screen", "default": "panel_dark"}, center=(0.0, 2.2, 0.08)))
    return _one("cinema_screen_wall", m)


def ticket_counter():
    """A cinema box office (back on z = 0): a counter, screens, posters over it."""
    m = Mesh()
    m.merge(box(3.0, 1.1, 0.6, {"top": "countertop", "default": "panel_dark"}, center=(0.0, 0.55, 1.2)))
    for x in (-0.8, 0.8):
        m.merge(box(0.4, 0.3, 0.05, {"front": "screen", "default": "plastic_grey"}, center=(x, 1.3, 1.1)))
    for x in (-1.0, 0.0, 1.0):
        m.merge(box(0.8, 1.2, 0.04, {"front": "poster", "default": "panel_dark"}, center=(x, 2.0, 0.03)))
    return _one("ticket_counter", m)


def kiosk():
    """A concourse kiosk: a cart under a canopy with a lit brand sign."""
    m = Mesh()
    m.merge(box(1.8, 0.95, 1.0, {"top": "countertop", "default": "wood_veneer"}, center=(0.0, 0.475, 0.0)))
    for x in (-0.85, 0.85):
        for z in (-0.45, 0.45):
            m.merge(box(0.05, 1.4, 0.05, "chrome", center=(x, 1.65, z)))
    m.merge(box(2.0, 0.08, 1.2, "awning_blue", center=(0.0, 2.38, 0.0)))
    m.merge(box(1.8, 0.3, 0.06, {"front": "brand_sign", "back": "brand_sign", "default": "panel_dark"},
                center=(0.0, 2.6, 0.0)))
    m.merge(box(1.4, 0.2, 0.6, {"top": "goods_shelf", "default": "wood_veneer"}, center=(0.0, 1.05, 0.0)))
    return _one("kiosk", m)


def fountain():
    """A round fountain: a stone rim you can sit on, water, a tiered jet."""
    m = Mesh()
    seg = 16
    m.merge(cylinder(2.4, 2.4, 0.5, "marble", seg, "y", (0.0, 0.25, 0.0)))
    m.merge(cylinder(2.15, 2.15, 0.06, "pool_tile", seg, "y", (0.0, 0.48, 0.0)))
    m.merge(cylinder(2.1, 2.1, 0.04, "water", seg, "y", (0.0, 0.52, 0.0)))
    m.merge(cylinder(0.5, 0.6, 0.8, "marble", 10, "y", (0.0, 0.9, 0.0)))
    m.merge(cylinder(1.0, 0.8, 0.15, "marble", 12, "y", (0.0, 1.35, 0.0)))
    m.merge(cylinder(0.9, 0.9, 0.04, "water", 12, "y", (0.0, 1.43, 0.0)))
    m.merge(cylinder(0.12, 0.04, 1.0, "water", 8, "y", (0.0, 1.95, 0.0)))
    return _one("fountain", m)


def dry_fountain():
    """The fountain run dry: a stained pool of grit and a puddle."""
    m = Mesh()
    m.merge(cylinder(2.4, 2.4, 0.5, "marble", 16, "y", (0.0, 0.25, 0.0)))
    m.merge(cylinder(2.15, 2.15, 0.06, "rubble", 16, "y", (0.0, 0.48, 0.0)))
    m.merge(cylinder(0.7, 0.9, 0.02, "water", 10, "y", (0.6, 0.52, 0.4)))
    m.merge(cylinder(0.5, 0.6, 0.8, "marble", 10, "y", (0.0, 0.9, 0.0)))
    m.merge(cylinder(1.0, 0.8, 0.15, "marble", 12, "y", (0.0, 1.35, 0.0)))
    return _one("dry_fountain", m)


def mall_bench():
    m = Mesh()
    m.merge(box(2.0, 0.08, 0.5, "wood_light", center=(0.0, 0.45, 0.0)))
    m.merge(box(2.0, 0.4, 0.06, "wood_light", center=(0.0, 0.7, -0.24)))
    for x in (-0.85, 0.85):
        m.merge(box(0.08, 0.45, 0.5, "chrome", center=(x, 0.22, 0.0)))
    return _one("mall_bench", m)


def round_planter():
    m = Mesh()
    m.merge(cylinder(0.7, 0.6, 0.7, "terracotta", 12, "y", (0.0, 0.35, 0.0), cap_mats=("terracotta", "mulch")))
    m.merge(cylinder(0.1, 0.12, 1.4, "bark", 6, "y", (0.0, 1.3, 0.0)))
    m.merge(sphere(0.7, "leaves", 5, 8, (0.0, 2.3, 0.0)))
    return _one("round_planter", m)


def directory_board():
    """A free-standing lit directory of the mall."""
    m = Mesh()
    m.merge(box(1.0, 1.8, 0.3, {"front": "directory", "back": "directory", "default": "panel_dark"},
                center=(0.0, 1.2, 0.0)))
    m.merge(box(0.8, 0.3, 0.4, "panel_dark", center=(0.0, 0.15, 0.0)))
    return _one("directory_board", m)


def bin_():
    m = Mesh()
    m.merge(cylinder(0.25, 0.25, 0.9, "steel", 10, "y", (0.0, 0.45, 0.0), cap_mats=("steel", "panel_dark")))
    return _one("bin", m)


def security_desk():
    """A desk of CCTV monitors (back on z = 0)."""
    m = Mesh()
    m.merge(box(2.2, 0.75, 0.8, {"top": "countertop", "default": "panel_dark"}, center=(0.0, 0.375, 0.6)))
    m.merge(box(2.2, 1.0, 0.3, "panel_dark", center=(0.0, 1.45, 0.15)))
    for x in (-0.7, 0.0, 0.7):
        for y in (1.2, 1.7):
            m.merge(box(0.6, 0.4, 0.04, {"front": "monitor", "default": "panel_dark"}, center=(x, y, 0.32)))
    return _one("security_desk", m)


def pallet():
    """A pallet of boxed stock."""
    m = Mesh()
    m.merge(box(1.2, 0.15, 1.0, "oak", center=(0.0, 0.075, 0.0)))
    m.merge(box(1.1, 1.1, 0.9, {"default": "crate", "top": "canvas"}, center=(0.0, 0.7, 0.0)))
    return _one("pallet", m)


def dumpster():
    m = Mesh()
    m.merge(box(1.9, 1.2, 1.1, "plastic_green", center=(0.0, 0.7, 0.0),
                top=(1.0, 1.1)))
    m.merge(box(2.0, 0.08, 1.25, "plastic_grey", center=(0.0, 1.34, 0.0)))
    for x in (-0.8, 0.8):
        for z in (-0.4, 0.4):
            m.merge(cylinder(0.08, 0.08, 0.06, "rubber", 6, "x", (x, 0.08, z)))
    return _one("dumpster", m)


def lamp_post():
    """A car park light: a tall pole with two heads."""
    m = Mesh()
    m.merge(cylinder(0.25, 0.25, 0.5, "concrete", 8, "y", (0.0, 0.25, 0.0)))
    m.merge(cylinder(0.08, 0.06, 7.5, "galvanised", 8, "y", (0.0, 4.25, 0.0)))
    m.merge(box(2.2, 0.1, 0.12, "galvanised", center=(0.0, 7.95, 0.0)))
    for x in (-1.0, 1.0):
        m.merge(box(0.6, 0.15, 0.35, {"bottom": "lamp_white", "default": "galvanised"}, center=(x, 7.85, 0.0)))
    return _one("lamp_post", m)


def dead_lamp_post():
    m = Mesh()
    m.merge(cylinder(0.25, 0.25, 0.5, "concrete", 8, "y", (0.0, 0.25, 0.0)))
    m.merge(cylinder(0.08, 0.06, 7.5, "rubble", 8, "y", (0.0, 4.25, 0.0)))
    m.merge(box(2.2, 0.1, 0.12, "galvanised", center=(0.0, 7.95, 0.0)))
    m.merge(box(0.6, 0.15, 0.35, "galvanised", center=(-1.0, 7.85, 0.0)))
    return _one("dead_lamp_post", m)


def pylon_sign():
    """A roadside pylon of brand panels under the mall's own sign (facing +z)."""
    m = Mesh()
    for x in (-1.3, 1.3):
        m.merge(box(0.4, 9.0, 0.4, "brick_buff", center=(x, 4.5, 0.0)))
    m.merge(box(3.0, 1.6, 0.6, "panel_dark", center=(0.0, 8.6, 0.0)))
    out = _one("pylon_sign", m)
    body = out.parts["body"].mesh
    for k in range(4):
        y = 3.0 + 1.1 * k
        for nz in (1, -1):
            decal(body, (0.0, y, 0.31 * nz), (nz, 0.0, 0.0), 2.4, 0.9, "brand_sign_2" if k % 2 else "brand_sign",
                  BANDS[k])
    for nz in (1, -1):
        decal(body, (0.0, 8.6, 0.31 * nz), (nz, 0.0, 0.0), 2.8, 1.3, "brand_sign", BANDS[(k + 1) % 4])
    m2 = Mesh()
    m2.merge(box(2.6, 4.4, 0.5, "panel_dark", center=(0.0, 4.65, 0.0)))
    body.merge(m2)
    return out


def debris():
    """A heap of broken ceiling tiles, plaster and rubbish."""
    m = Mesh()
    m.merge(box(1.6, 0.25, 1.2, "rubble", center=(0.0, 0.12, 0.0), top=(0.6, 0.6)))
    for k, (x, z, a) in enumerate(((-0.5, 0.3, 0.3), (0.4, -0.2, -0.4), (0.1, 0.5, 0.9))):
        tile = box(0.6, 0.02, 0.6, "stained_ceiling", center=(x, 0.28 + 0.03 * k, z))
        m.merge(tile)
    m.merge(box(0.5, 0.35, 0.4, "crate", center=(0.55, 0.2, 0.4)))
    return _one("debris", m)


def fallen_tiles():
    """Ceiling tiles fallen flat on the floor."""
    m = Mesh()
    for x, z in ((-0.4, -0.2), (0.3, 0.1), (-0.1, 0.45)):
        m.merge(box(0.6, 0.02, 0.6, "stained_ceiling", center=(x, 0.01, z)))
    return _one("fallen_tiles", m)


def puddle():
    m = Mesh()
    m.merge(cylinder(0.9, 0.9, 0.01, "water", 10, "y", (0.0, 0.005, 0.0)))
    m.merge(cylinder(0.5, 0.5, 0.01, "water", 8, "y", (0.8, 0.006, 0.5)))
    return _one("puddle", m)


def weeds():
    """A clump of weeds pushing up through the floor."""
    m = Mesh()
    for x, z, r in ((0.0, 0.0, 0.35), (0.35, 0.2, 0.25), (-0.3, 0.25, 0.22)):
        m.merge(sphere(r, "leaves", 3, 6, (x, r, z)))
    m.merge(box(0.9, 0.02, 0.7, "moss", center=(0.0, 0.01, 0.1)))
    return _one("weeds", m)


def toppled_gondola():
    """A shelf unit fallen on its side, its goods spilled."""
    m = Mesh()
    m.merge(box(2.4, 0.84, 1.5, {"top": "goods_shelf", "default": "white_paint"}, center=(0.0, 0.42, 0.0)))
    m.merge(box(1.5, 0.08, 0.8, "goods_shelf", center=(0.3, 0.04, 1.2)))
    return _one("toppled_gondola", m)


FURNITURE = {f.__name__.rstrip("_"): f for f in (
    gondola, wall_shelf, chiller, produce_stand, checkout, trolley, trolley_bay, clothes_rail, wall_rack, mannequin,
    display_table, jewel_case, tv_wall, counter, salon_chair, game_cabinet, washer, food_counter, food_table,
    cinema_seats, cinema_screen_wall, ticket_counter, kiosk, fountain, dry_fountain, mall_bench, round_planter,
    directory_board, bin_, security_desk, pallet, dumpster, lamp_post, dead_lamp_post, pylon_sign, debris,
    fallen_tiles, puddle, weeds, toppled_gondola)}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    if name in FURNITURE:
        return FURNITURE[name]()
    if name == "escalator":
        return escalator()
    return M.piece(name)


def piece(name):
    """A piece by name: this kit's (PIECES) or any of the modern kit's."""
    return _piece(name)


# --------------------------------------------------------------------------- rooms

def _use(p, *names):
    for n in names:
        if (n, 0) not in p.cache:
            p.register(n, _piece(n))


_spot, _seat_at = M._spot, M._seat_at


def _keeper(p, name="counter", where=None, w=4.0, d=4.0):
    """A counter near the back, the keeper behind it (at the back)."""
    _use(p, name)
    got = p.free(name, where or (w / 4, -d / 2 + 1.4), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.7, 3), 0.0]
    return got


def _walls(p, name, sides, w, d, step=2.1):
    """Along each of `sides` as many as fit."""
    _use(p, name)
    k = 0
    for s in sides:
        length = w if s in "ns" else d
        for t in range(int((length - 0.6) // step)):
            if p.wall(name, s, -length / 2 + step / 2 + 0.3 + t * step, k=k % 3):
                k += 1


def _rows(p, name, w, d, gap=2.3, front=1.8, back=1.6, turn=math.pi / 2, k0=0):
    """Rows of a free-standing piece across the room, leaving aisles."""
    _use(p, name)
    n = 0
    xs = [-w / 2 + 1.7 + gap * i for i in range(int((w - 3.0) // gap) + 1)]
    for x in xs:
        z = (-d / 2 + back + d / 2 - front) / 2
        if p.put(name, (x, 0.0, z), turn, k=(k0 + n) % 3):
            n += 1
    return n


def _f_fashion(p, w, d, rng):
    _walls(p, "wall_rack", ["n", "w", "e"], w, d)
    _use(p, "clothes_rail", "mannequin")
    for k, (x, z) in enumerate([(-w / 4, 0.0), (w / 4, 0.0), (0.0, -d / 5)]):
        p.free("clothes_rail", (x, z), 0.0 if k < 2 else math.pi / 2, k=k)
    for k, x in enumerate((-w / 2 + 0.8, w / 2 - 0.8)):
        p.free("mannequin", (x, d / 2 - 1.5), math.pi, k=k)
    _keeper(p, "counter", (w / 2 - 1.4, -d / 2 + 1.6), w, d)


def _f_shoe_shop(p, w, d, rng):
    _walls(p, "wall_shelf", ["n", "w", "e"], w, d)
    _use(p, "mall_bench", "display_table")
    p.free("mall_bench", (0.0, 0.0), 0.0)
    p.free("display_table", (0.0, d / 2 - 1.8), 0.0)
    _keeper(p, "counter", None, w, d)


def _f_electronics(p, w, d, rng):
    _use(p, "tv_wall", "display_table", "wall_shelf")
    p.wall("tv_wall", "n", 0.0)
    _walls(p, "wall_shelf", ["w", "e"], w, d)
    for k, x in enumerate((-w / 5, w / 5)):
        p.free("display_table", (x, 0.3), 0.0, k=k)
    _keeper(p, "counter", (w / 2 - 1.5, d / 2 - 2.0), w, d)


def _f_phone_shop(p, w, d, rng):
    _use(p, "display_table", "tv_wall", "mall_bench")
    p.wall("tv_wall", "n", 0.0)
    for k, x in enumerate((-w / 5, w / 5)):
        p.free("display_table", (x, 0.0), 0.0, k=k)
    _keeper(p, "counter", (0.0, -d / 2 + 1.8), w, d)


def _f_toy_shop(p, w, d, rng):
    _walls(p, "wall_shelf", ["n", "w", "e"], w, d)
    _rows(p, "gondola", w, d, gap=2.6, front=2.4, back=2.0)
    _keeper(p, "counter", (w / 2 - 1.4, d / 2 - 1.8), w, d)


def _f_book_shop(p, w, d, rng):
    _walls(p, "bookshelf", ["n", "w", "e"], w, d, step=1.4)
    _use(p, "display_table", "armchair")
    p.free("display_table", (0.0, d / 2 - 2.0), 0.0)
    p.free("armchair", (-w / 2 + 1.2, -d / 2 + 1.4), math.pi / 4)
    _keeper(p, "counter", (w / 2 - 1.4, 0.0), w, d)


def _f_jeweller(p, w, d, rng):
    _use(p, "jewel_case")
    for k, (x, z, t) in enumerate([(0.0, -d / 2 + 1.4, 0.0), (-w / 2 + 0.9, 0.0, math.pi / 2),
                                   (w / 2 - 0.9, 0.0, -math.pi / 2)]):
        p.put("jewel_case", (x, 0.0, z), t, k=k)
    p.spots["keeper"] = [0.0, 0.0, round(-d / 2 + 0.7, 3), 0.0]
    _use(p, "plant")
    p.free("plant", (w / 2 - 0.6, d / 2 - 1.4))


def _f_sports_shop(p, w, d, rng):
    _walls(p, "wall_shelf", ["n"], w, d)
    _walls(p, "wall_rack", ["w", "e"], w, d)
    _use(p, "clothes_rail", "display_table")
    p.free("clothes_rail", (-w / 5, 0.0), 0.0)
    p.free("display_table", (w / 5, 0.0), 0.0)
    _keeper(p, "counter", (w / 2 - 1.4, d / 2 - 1.8), w, d)


def _f_gift_shop(p, w, d, rng):
    _walls(p, "wall_shelf", ["n", "w", "e"], w, d)
    _use(p, "display_table")
    for k, x in enumerate((-w / 5, w / 5)):
        p.free("display_table", (x, 0.0), 0.0, k=k)
    _keeper(p, "counter", (0.0, -d / 2 + 1.8), w, d)


def _f_salon(p, w, d, rng):
    _walls(p, "salon_chair", ["w", "e"], w, d, step=1.4)
    _use(p, "mall_bench")
    p.free("mall_bench", (0.0, d / 2 - 1.5), math.pi)
    _keeper(p, "counter", (0.0, -d / 2 + 1.2), w, d)


def _f_game_arcade(p, w, d, rng):
    _walls(p, "game_cabinet", ["n", "w", "e"], w, d, step=0.9)
    _use(p, "game_cabinet")
    for k, x in enumerate((-w / 6, w / 6)):
        p.free("game_cabinet", (x, 0.0), math.pi if k else 0.0, k=k)
    _keeper(p, "counter", (w / 2 - 1.4, d / 2 - 1.8), w, d)


def _f_takeaway(p, w, d, rng):
    _use(p, "food_counter", "food_table")
    got = p.wall("food_counter", "n", 0.0)
    if got:
        (x, _, z), t = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z + 0.7, 3), 0.0]
    p.free("food_table", (-w / 4, d / 4), 0.0)
    p.free("food_table", (w / 4, d / 4), 0.0, k=1)


def _f_laundromat(p, w, d, rng):
    _walls(p, "washer", ["n", "w"], w, d, step=2.15)
    _use(p, "mall_bench", "vending")
    p.wall("mall_bench", "e", 0.0)
    p.wall("vending", "e", d / 3)


def _f_bargain_shop(p, w, d, rng):
    _walls(p, "wall_shelf", ["n", "w", "e"], w, d)
    _rows(p, "gondola", w, d, gap=2.5, front=2.6, back=2.0)
    _keeper(p, "checkout", (w / 2 - 1.2, d / 2 - 2.2), w, d)


def _f_pharmacy(p, w, d, rng):
    _walls(p, "wall_shelf", ["w", "e"], w, d)
    _keeper(p, "counter", (0.0, -d / 2 + 1.4), w, d)
    _rows(p, "gondola", w, d, gap=3.0, front=2.4, back=3.0)


def _f_video_rental(p, w, d, rng):
    _walls(p, "bookshelf", ["n", "w", "e"], w, d, step=1.4)
    _rows(p, "gondola", w, d, gap=2.8, front=2.6, back=2.2)
    _keeper(p, "counter", (w / 2 - 1.4, d / 2 - 1.8), w, d)


def _f_pet_shop(p, w, d, rng):
    _walls(p, "wall_shelf", ["n", "e"], w, d)
    _use(p, "chiller")
    p.wall("chiller", "w", 0.0)
    _keeper(p, "counter", (0.0, d / 2 - 2.0), w, d)


def _f_nail_bar(p, w, d, rng):
    _walls(p, "salon_chair", ["n", "w"], w, d, step=1.4)
    _keeper(p, "counter", (w / 4, d / 2 - 1.8), w, d)


def _f_supermarket(p, w, d, rng):
    """Checkouts by the doors, aisles of gondolas, produce, chillers at the back."""
    _use(p, "checkout", "trolley_bay", "produce_stand", "chiller", "gondola")
    _walls(p, "chiller", ["n"], w, d, step=2.5)
    n = 0
    for k in range(int((w - 2.0) // 2.2)):
        if p.put("checkout", (-w / 2 + 1.4 + 2.2 * k, 0.0, d / 2 - 2.6), 0.0, k=k % 3):
            _spot(p, "work", -w / 2 + 1.4 + 2.2 * k + 0.75, d / 2 - 2.0, -math.pi / 2)
            n += 1
        if n >= 4:
            break
    p.free("trolley_bay", (w / 2 - 1.2, d / 2 - 1.5), 0.0)
    for k in range(int((w - 3) // 2.6)):
        x = -w / 2 + 2.0 + 2.6 * k
        for z in (-d / 6, -d / 3 - 0.3):
            p.put("gondola", (x, 0.0, z), math.pi / 2, k=k % 3)
    for k in range(2):
        p.free("produce_stand", (-w / 2 + 2.0 + 2.6 * k, d / 2 - 5.5), 0.0, k=k)
    _walls(p, "wall_shelf", ["w", "e"], w, d)


def _f_discount_hall(p, w, d, rng):
    _f_supermarket(p, w, d, rng)


def _f_department_store(p, w, d, rng):
    """Rails of clothes in rows, mannequins, cosmetics cases, tills."""
    _walls(p, "wall_rack", ["n", "w", "e"], w, d)
    _use(p, "clothes_rail", "mannequin", "jewel_case", "display_table", "counter")
    k = 0
    for i in range(int((w - 3) // 3.0)):
        for j in range(int((d - 4) // 3.0)):
            x, z = -w / 2 + 2.2 + 3.0 * i, -d / 2 + 2.4 + 3.0 * j
            name = ["clothes_rail", "display_table", "clothes_rail", "jewel_case"][(i + j) % 4]
            if p.put(name, (x, 0.0, z), (i % 2) * math.pi / 2, k=k % 3):
                k += 1
    for t, x in enumerate((-w / 2 + 1.5, w / 2 - 1.5)):
        p.free("mannequin", (x, d / 2 - 1.8), math.pi, k=t)
    _keeper(p, "counter", (0.0, d / 2 - 3.5), w, d)


def _f_dead_anchor(p, w, d, rng):
    _use(p, "toppled_gondola", "trolley", "gondola", "checkout")
    for k in range(int(w * d / 40)):
        name = ["toppled_gondola", "gondola", "trolley", "checkout"][k % 4]
        p.free(name, (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)), rng.uniform(0, math.pi), k=k % 3)


def _f_cinema_lobby(p, w, d, rng):
    _use(p, "ticket_counter", "food_counter", "mall_bench", "round_planter")
    got = p.wall("ticket_counter", "n", -w / 5)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z + 0.6, 3), 0.0]
    p.wall("food_counter", "n", w / 4)
    for k, x in enumerate((-w / 4, w / 4)):
        p.free("mall_bench", (x, d / 4), 0.0, k=k)
    p.free("round_planter", (0.0, d / 2 - 1.2))


def _f_screen_room(p, w, d, rng):
    """The screen on the far wall, rows of seats facing it."""
    _use(p, "cinema_screen_wall", "cinema_seats")
    p.wall("cinema_screen_wall", "n", 0.0)
    k = 0
    for j in range(int((d - 5.0) // 1.2)):
        z = -d / 2 + 4.5 + 1.2 * j
        for i in range(max(1, int((w - 3.0) // 3.2))):
            x = -((max(1, int((w - 3.0) // 3.2))) - 1) * 1.6 + 3.2 * i - 0.6
            if p.put("cinema_seats", (x, 0.0, z), 0.0, k=k % 3):
                k += 1
                for s in range(5):
                    _spot(p, "seats", x - 1.2 + 0.6 * s, z, math.pi)


def _f_stock(p, w, d, rng):
    _walls(p, "storage_rack", ["n", "w", "e"], w, d, step=2.2)
    _use(p, "pallet")
    for k in range(max(1, int(w * d / 30))):
        p.free("pallet", (rng.uniform(-w / 4, w / 4), rng.uniform(-d / 4, d / 4)), 0.0, k=k % 3)


def _f_food_court(p, w, d, rng):
    """Counters along the back wall, tables in a grid in front."""
    _walls(p, "food_counter", ["n"], w, d, step=2.9)
    _use(p, "food_table", "round_planter", "bin")
    k = 0
    for i in range(int((w - 2) // 2.6)):
        for j in range(int((d - 4.0) // 2.2)):
            x, z = -w / 2 + 1.8 + 2.6 * i, -d / 2 + 3.4 + 2.2 * j
            if p.put("food_table", (x, 0.0, z), 0.0, k=k % 3):
                k += 1
                _spot(p, "seats", x - 0.45, z - 0.65, 0.0)
    p.free("bin", (w / 2 - 0.6, d / 2 - 0.8))


def _f_centre_court(p, w, d, rng):
    _use(p, "fountain", "mall_bench", "round_planter", "directory_board")
    p.free("fountain", (0.0, 0.0))
    for k, (x, z, t) in enumerate([(-w / 2 + 1.2, 0.0, math.pi / 2), (w / 2 - 1.2, 0.0, -math.pi / 2)]):
        got = p.free("mall_bench", (x, z), t, k=k)
        if got:
            _spot(p, "seats", got[0][0], got[0][2], t)
    for k, (x, z) in enumerate([(-w / 2 + 1.0, -d / 2 + 1.0), (w / 2 - 1.0, -d / 2 + 1.0)]):
        p.free("round_planter", (x, z), 0.0, k=k)
    p.free("directory_board", (w / 2 - 1.2, d / 2 - 1.2), 0.0)


def _f_concourse(p, w, d, rng):
    """Down the middle: kiosks, benches back to back with planters, bins;
    the sides kept clear for the shop fronts."""
    _use(p, "kiosk", "mall_bench", "round_planter", "bin", "directory_board")
    long_x = w >= d
    length = w if long_x else d
    k = 0
    for t in range(int((length - 4.0) // 6.0)):
        a = -length / 2 + 4.0 + 6.0 * t
        pos = (a, 0.0) if long_x else (0.0, a)
        name = ["kiosk", "round_planter", "mall_bench", "directory_board"][(t + rng.randrange(4)) % 4]
        turn = 0.0 if long_x else math.pi / 2
        if p.put(name, (pos[0], 0.0, pos[1]), turn, k=k % 3):
            k += 1
            if name == "kiosk":
                _spot(p, "work", pos[0], pos[1] - 0.8 if long_x else pos[1], 0.0)
            if name == "mall_bench":
                _spot(p, "seats", pos[0], pos[1], turn)
    p.free("bin", (length / 2 - 2.0, 0.0) if long_x else (0.0, length / 2 - 2.0))


def _f_court_gallery(p, w, d, rng):
    _use(p, "mall_bench", "round_planter")
    for k, (x, z) in enumerate([(-w / 2 + 1.0, -d / 2 + 0.9), (w / 2 - 1.0, d / 2 - 0.9)]):
        p.put("round_planter", (x, 0.0, z), 0.0, k=k)


def _f_mall_entrance(p, w, d, rng):
    _use(p, "directory_board", "round_planter", "trolley_bay")
    p.free("directory_board", (-w / 2 + 1.0, -d / 4), math.pi / 2)
    for k, x in enumerate((-w / 2 + 0.9, w / 2 - 0.9)):
        p.free("round_planter", (x, d / 2 - 1.8), 0.0, k=k)


def _f_security_office(p, w, d, rng):
    _use(p, "security_desk", "office_chair", "storage_rack")
    got = p.wall("security_desk", "n", 0.0)
    if got:
        _seat_at(p, got, 1.0, "keeper")
        p.spots["keeper"] = p.spots.pop("keeper")[0]
    p.wall("storage_rack", "w", 0.0)


def _f_arcade(p, w, d, rng):
    """The strip's covered walkway: benches, bins, a trolley bay, kept to the posts' side."""
    _use(p, "mall_bench", "bin", "trolley_bay", "vending")
    long_x = w >= d
    length = w if long_x else d
    for t in range(int((length - 4.0) // 7.0)):
        a = -length / 2 + 3.0 + 7.0 * t
        name = ["mall_bench", "bin", "vending", "bin"][t % 4]
        z = d / 2 - 0.6 if long_x else 0.0
        p.put(name, (a, 0.0, z) if long_x else (w / 2 - 0.6, 0.0, a), math.pi if long_x else -math.pi / 2,
              k=t % 3)


def _f_vacant(p, w, d, rng):
    """An empty unit: a ladder of crates, a dust sheet, leftover shelves."""
    _use(p, "pallet", "wall_shelf")
    if rng.random() < 0.5:
        p.wall("wall_shelf", "n", rng.uniform(-w / 4, w / 4))
    p.free("pallet", (rng.uniform(-w / 4, w / 4), rng.uniform(-d / 4, d / 4)), rng.uniform(0, 1.5))


FILLS = dict(M.FILLS, fashion=_f_fashion, shoe_shop=_f_shoe_shop, electronics=_f_electronics,
             phone_shop=_f_phone_shop, toy_shop=_f_toy_shop, book_shop=_f_book_shop, jeweller=_f_jeweller,
             sports_shop=_f_sports_shop, gift_shop=_f_gift_shop, salon=_f_salon, game_arcade=_f_game_arcade,
             cafe=M._f_cafe, takeaway=_f_takeaway, laundromat=_f_laundromat, bargain_shop=_f_bargain_shop,
             pharmacy=_f_pharmacy, video_rental=_f_video_rental, pet_shop=_f_pet_shop, nail_bar=_f_nail_bar,
             supermarket=_f_supermarket, discount_hall=_f_discount_hall, department_store=_f_department_store,
             dead_anchor=_f_dead_anchor, cinema_lobby=_f_cinema_lobby, screen_room=_f_screen_room,
             stockroom=_f_stock, anchor_stock=_f_stock, food_court=_f_food_court, centre_court=_f_centre_court,
             concourse=_f_concourse, upper_concourse=_f_concourse, court_gallery=_f_court_gallery,
             mall_entrance=_f_mall_entrance, security_office=_f_security_office, mall_toilets=M._f_toilets,
             arcade=_f_arcade, vacant=_f_vacant, shuttered=_f_vacant, boarded=_f_vacant)


def _ruined(fill, decay):
    """A room's fill gone to ruin: its furniture thinned out (most of it gone
    when the decay is high), then debris, fallen tiles, puddles and weeds."""
    def run(p, w, d, rng):
        if fill is not None and rng.random() > decay * 0.6:
            fill(p, w, d, rng)
        _use(p, "debris", "fallen_tiles", "puddle", "weeds", "trolley")
        area = w * d
        for k in range(int(round(decay * (1 + area / 25)))):
            name = rng.choice(["debris", "fallen_tiles", "fallen_tiles", "puddle", "weeds", "trolley"])
            p.free(name, (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)), rng.uniform(0, math.pi),
                   k=k % 3)
    return run


# --------------------------------------------------------------------------- styles

PAINTS = ["paint_cream", "paint_sage", "paint_slate", "paint_accent", "drywall", "wood_veneer"]
SERVICE = {"stairwell": "concrete", "fire_lobby": "concrete", "lift": "concrete", "utility": "concrete",
           "service_hall": "concrete", "stockroom": "concrete", "anchor_stock": "concrete",
           "mall_toilets": "bath_tile", "security_office": "service", "screen_room": "service",
           "takeaway": "wall_tile", "laundromat": "wall_tile"}


def style_for(variant="indoor", seed=0, decay=None):
    """The walkable builder's style for a mall: storefronts on the
    concourse, finishes by room kind, skylights over the upper concourse
    and the dead mall's grime, broken glass and dead lights."""
    rng = H.rng_for("mall-style", variant, seed)
    decay = MP.VARIANTS[variant]["decay"] if decay is None or decay < 0 else decay
    dead = decay >= 0.5
    strip = MP.VARIANTS[variant]["kind"] == "strip"
    inner_by = dict(SERVICE)
    for k in sorted(MP.SHOP_KINDS | MP.ANCHOR_KINDS):
        if k not in inner_by:
            inner_by[k] = "grime_shop" if dead else rng.pick(PAINTS)
    inner_by.update(shuttered="shutter", boarded="boarded", vacant="grime_shop" if decay > 0 else "drywall",
                    dead_anchor="grime_shop", cinema_lobby="grime_shop" if dead else "paint_accent")
    for k in MP.PUBLIC:
        inner_by[k] = "grime_public" if dead else "mall_public"
    public_floor = "dirty_floor" if dead else rng.pick(["mall_floor", "terrazzo"])
    floor = {"default": "floor_tile", "fashion": "laminate", "shoe_shop": "carpet_tile", "book_shop": "carpet_tile",
             "jeweller": "carpet_grey", "electronics": "tile_dark", "phone_shop": "tile_dark",
             "game_arcade": "cinema_carpet", "cinema_lobby": "cinema_carpet", "screen_room": "cinema_carpet",
             "food_court": "food_court_tile", "department_store": "terrazzo", "salon": "laminate",
             "video_rental": "carpet_tile", "arcade": "paving"}
    floor.update({k: "concrete" for k, v in SERVICE.items() if v == "concrete"})
    floor.update({k: public_floor for k in MP.PUBLIC if k not in ("food_court", "arcade")})
    if dead:
        floor = {k: ("dirty_floor" if v not in ("concrete", "paving") else v) for k, v in floor.items()}
    ceiling_by = {"stairwell": "concrete", "service_hall": "concrete", "stockroom": "concrete",
                  "anchor_stock": "concrete", "utility": "concrete", "screen_room": "panel_dark",
                  "arcade": "panel_light"}
    if not strip:
        ceiling_by.update(upper_concourse="skylight", court_gallery="skylight", food_court="skylight")
    light_by = {"stairwell": None, "lift": None, "utility": None, "fire_lobby": "panels", "screen_room": None,
                "concourse": "strips", "upper_concourse": "strips", "centre_court": "strips", "court_gallery": None,
                "arcade": "strips", "cafe": "pendant", "jeweller": "pendant", "food_court": "pendant",
                "cinema_lobby": "pendant"}
    lamp = "dead_panel" if dead else "light_panel"
    st = dict(M.BASE)
    st.update(
        layout=LAYOUT, wall_fn=mall_wall, faces=FACES, fills=FILLS, inner="drywall", inner_by=inner_by,
        floor=floor, frame="gunmetal", foundation="concrete", slab_edge="white_paint", rail="chrome",
        rail_top="chrome", tread="concrete", post="brick_buff" if strip else "concrete", lamp=lamp,
        lamp_by={"arcade": "dead_panel" if dead else "lamp_white"}, ceiling_mat="stained_ceiling" if dead else
        "ceiling_tile", ceiling_by=ceiling_by, light="panels", light_by=light_by, shade="white_paint",
        glass="broken_glass" if dead else "glass", lift_wall="steel", lift_floor="tile_dark", lift_back="mirror",
        lift_panel="lift_panel", straight_fn=escalator, two_faced=True, open_posts=False)
    if dead:
        st["fills"] = {k: _ruined(v, decay) for k, v in FILLS.items()}
        st["fills"].update({k: _ruined(None, decay) for k in ("fire_lobby", "service_hall")})
    elif decay > 0:
        st["fills"] = dict(FILLS, vacant=_ruined(_f_vacant, decay), shuttered=_ruined(_f_vacant, decay),
                           boarded=_ruined(_f_vacant, decay))
    outer = rng.pick(["brick_buff", "render", "cladding"])
    if dead:
        outer = "graffiti" if rng.random() < 0.6 else outer
    st["outer"] = [[outer], [outer]]
    st["decay"] = decay
    return st


# --------------------------------------------------------------------------- the building

@functools.lru_cache(maxsize=8)
def plan_for(variant="indoor", seed=0, decay=-1.0):
    return MP.generate(variant, seed, decay)


def _box(m, part, mesh, lo, hi, collide=True):
    if part in m.parts:
        m.parts[part].mesh.merge(mesh)
    else:
        m.add(part, mesh)
    if collide:
        asm.box_collider(m, part, lo, hi)


def _roof(m, p, st):
    """A flat roof over the top storey, a parapet round it and glazed
    lanterns over the skylit rooms; plant on the roof."""
    top = len(p.floors) - 1
    y = p.floors[top]["y"] + p.floors[top]["height"]
    x0, z0, x1, z1 = p.extent
    roof = Mesh()
    lit = {"upper_concourse", "court_gallery", "food_court"}
    skylit = [r for r in p.rooms_on(top) if r.kind in lit]
    for r in p.rooms_on(top):
        i0, j0, i1, j1 = r.rect
        a, b, c, d = p.x(i0) - C / 2, p.z(j0) - C / 2, p.x(i1 - 1) + C / 2, p.z(j1 - 1) + C / 2
        if r in skylit:
            roof.merge(box(c - a, 0.06, d - b, "glass", center=((a + c) / 2, y + 1.0, (b + d) / 2)))
            for (u0, v0, u1, v1) in ((a, b, c, b + 0.05), (a, d - 0.05, c, d), (a, b, a + 0.05, d),
                                     (c - 0.05, b, c, d)):
                roof.merge(box(u1 - u0, 1.0, v1 - v0, "glass", center=((u0 + u1) / 2, y + 0.5, (v0 + v1) / 2)))
            roof.merge(box(c - a, 0.114, d - b, "glass", center=((a + c) / 2, y - 0.057, (b + d) / 2)))
        else:
            roof.merge(box(c - a, 0.244, d - b, {"top": "roof_tar", "default": "concrete"},  # clear of the ceiling
                           center=((a + c) / 2, y + 0.008, (b + d) / 2)))
    for (a, b, c, d) in ((x0 - T, z0 - T, x1 + T, z0), (x0 - T, z1, x1 + T, z1 + T), (x0 - T, z0, x0, z1),
                         (x1, z0, x1 + T, z1)):
        roof.merge(box(c - a, 0.9, d - b, {"top": "metal", "default": st["outer"][0][0] if
                                           st["outer"][0][0] in ("brick_buff", "render", "cladding") else "render"},
                       center=((a + c) / 2, y + 0.45, (b + d) / 2)))
    rng = H.rng_for("mall-roof", p.name, len(p.rooms))
    for k in range(max(2, int((x1 - x0) * (z1 - z0) / 400))):
        x, z = rng.uniform(x0 + 4, x1 - 4), rng.uniform(z0 + 3, z1 - 3)
        if not any(p.x(r.rect[0]) - 3 < x < p.x(r.rect[2] - 1) + 3 and p.z(r.rect[1]) - 3 < z < p.z(r.rect[3] - 1) + 3
                   for r in skylit):
            roof.merge(box(2.4, 1.2, 1.6, {"default": "galvanised", "top": "vent"}, center=(x, y + 0.73, z)))
    m.add("roof", roof)
    asm.box_collider(m, "roof", (x0 - T, y - 0.12, z0 - T), (x1 + T, y + 0.13, z1 + T))


def _store_signs(m, p, st, dead):
    """A lit brand sign on the fascia over each open shop's way in, and a
    header over the open shopfronts (a gap in the wall)."""
    signs, heads = Mesh(), Mesh()
    k = 0
    for d in p.doors:
        a, b = d["rooms"]
        if b is None:
            continue
        ra, rb = p.rooms[a], p.rooms[b]
        if ra.kind in MP.PUBLIC and rb.kind not in MP.PUBLIC:
            shop, side, cell = rb, P.OPPOSITE[d["side"]], p.neighbour(tuple(d["cell"]), d["side"])
        elif rb.kind in MP.PUBLIC and ra.kind not in MP.PUBLIC:
            shop, side, cell = ra, d["side"], tuple(d["cell"])
        else:
            continue
        if shop.kind not in MP.SHOP_KINDS | MP.ANCHOR_KINDS | {"cinema_lobby"}:
            continue
        f = d["floor"]
        y, h = p.floors[f]["y"], p.floors[f]["height"] - W.SLAB
        ex, _, ez = p.edge(f, cell, side)
        dx, dz = P.SIDES[side]
        right = (dz, 0.0, -dx)
        top = min(FASCIA, h - 0.4)
        if d.get("kind") == "open":
            heads.merge(box(2.0 if dx == 0 else T, h - top, T if dx == 0 else 2.0, "panel_dark",
                            center=(ex - dx * T / 2, y + (top + h) / 2, ez - dz * T / 2)))
        if shop.kind in CLOSED:
            continue
        mat, band = SHOP_SIGNS[k % len(SHOP_SIGNS)]
        k += 1
        decal(signs, (ex + dx * 0.03, y + (top + h) / 2, ez + dz * 0.03), right, 1.9, min(0.8, h - top - 0.1),
              mat, BANDS[band])
    if signs.tris:
        m.add("signs", signs)
    if heads.tris:
        m.add("headers", heads)


def _strip_front(m, p, st, dead):
    """The strip's fascia over the walkway, a brand sign over each unit."""
    y = p.floors[0]["height"]
    x0, z0, x1, z1 = p.extent
    face = st["outer"][0][0]
    face = face if face in ("brick_buff", "render", "cladding") else "render"
    fr = Mesh()
    fr.merge(box(x1 - x0 + 2 * T, 1.6, 0.4, {"default": face, "top": "metal"}, center=(0.0, y + 0.55, z1 + 0.2)))
    k = 0
    for sid, kind, f in p.meta["shops"]:
        if kind in ("vacant", "dead_anchor", "shuttered"):
            continue
        r = p.rooms[sid]
        i0, _, i1, _ = r.rect
        cx = (p.x(i0) + p.x(i1 - 1)) / 2
        width = min((i1 - i0) * C - 0.8, 7.0)
        if kind == "boarded":    # the sign gone, a board over the hole
            decal(fr, (cx, y + 0.6, z1 + 0.41), (1.0, 0.0, 0.0), width, 1.0, "plywood")
            continue
        mat, band = SHOP_SIGNS[k % len(SHOP_SIGNS)]
        k += 1
        decal(fr, (cx, y + 0.6, z1 + 0.41), (1.0, 0.0, 0.0), width, 1.0, mat, BANDS[band])
    m.add("fascia", fr)


def _car_park(m, p, st, dead, rng):
    """Asphalt in front (south) with marked bays, lamps, trolley bays, a
    pylon sign by the road; a service apron behind with dumpsters."""
    x0, z0, x1, z1 = p.extent
    depth = 26.0
    lot = Mesh()
    lot.merge(box(x1 - x0 + 12.0, 0.1, depth, "asphalt", center=(0.0, -0.06, z1 + T + depth / 2)))
    lot.merge(box(x1 - x0 + 12.0, 0.1, 8.0, "concrete", center=(0.0, -0.06, z0 - T - 4.0)))
    lot.merge(box(x1 - x0 + 2 * T, 0.15, 0.3, "kerb", center=(0.0, 0.0, z1 + T + 0.15)))
    for row, zc in enumerate((z1 + 7.0, z1 + 19.0)):
        for k in range(int((x1 - x0) // 2.6)):
            x = x0 + 1.3 + 2.6 * k
            lot.merge(box(0.1, 0.012, 5.0, "road_white", center=(x, 0.0, zc)))
        lot.merge(box(x1 - x0, 0.012, 0.1, "road_white", center=(0.0, 0.0, zc + (2.5 if row == 0 else -2.5))))
    for k in range(int((x1 - x0) // 2.6) // 2):   # weeds in the cracks, a few parked cars' oil
        if dead and rng.random() < 0.7:
            lot.merge(box(rng.uniform(0.4, 1.6), 0.02, rng.uniform(0.3, 1.0), "moss",
                          center=(rng.uniform(x0, x1), -0.005, rng.uniform(z1 + 2, z1 + depth - 1))))
    m.add("car_park", lot)
    asm.box_collider(m, "car_park", (x0 - 6.0, -0.11, z1 + T), (x1 + 6.0, -0.01, z1 + T + depth))
    asm.box_collider(m, "car_park", (x0 - 6.0, -0.11, z0 - T - 8.0), (x1 + 6.0, -0.01, z0 - T))
    lamp = "dead_lamp_post" if dead else "lamp_post"
    for k in range(max(2, int((x1 - x0) // 18))):
        x = x0 + 6 + k * 18
        if x < x1:
            asm.place(m, piece(lamp), (x, 0.0, z1 + 13.0), 0.0, f"lamp_{k + 1}")
    asm.place(m, piece("pylon_sign"), (x1 + 3.0, 0.0, z1 + depth - 2.0), 0.0, "pylon_sign")
    for k in range(2):
        asm.place(m, piece("trolley_bay"), (x0 + 10 + k * (x1 - x0 - 20), 0.0, z1 + 13.0), 0.0, f"trolley_bay_{k + 1}")
    for k in range(3):
        asm.place(m, piece("dumpster"), (x0 + 4 + k * 3.0, 0.0, z0 - T - 2.0), 0.0, f"dumpster_{k + 1}")
    if dead:
        for k in range(4):
            asm.place(m, piece("trolley"), (rng.uniform(x0, x1), 0.0, rng.uniform(z1 + 3, z1 + depth - 2)),
                      rng.uniform(0, 6.28), f"dumped_trolley_{k + 1}")


def _entrance(m, p, st):
    """A canopy over the indoor mall's main doors with the mall's sign."""
    door = p.doors[0]
    ex, _, ez = p.edge(0, tuple(door["cell"]), door["side"])
    g = p.floors[0]["height"]
    c = Mesh()
    c.merge(box(10.0, 0.3, 4.0, {"top": "roof_metal", "default": "panel_dark"}, center=(ex - 1.0, g - 0.6, ez + 2.0)))
    for x in (-5.5, 3.5):
        c.merge(box(0.3, g - 0.75, 0.3, "chrome", center=(ex + x, (g - 0.75) / 2, ez + 3.8)))
    c.merge(box(8.0, 1.6, 0.2, "panel_dark", center=(ex - 1.0, g + 0.4, ez + 0.15)))
    decal(c, (ex - 1.0, g + 0.4, ez + 0.26), (1.0, 0.0, 0.0), 7.6, 1.4, MAIN_SIGN[0], BANDS[MAIN_SIGN[1]])
    x0, z0, x1, z1 = p.extent
    for (a, b, cc, d) in ((x0 - T - 0.15, z0 - T - 0.15, x1 + T + 0.15, z0 - T), (x0 - T - 0.15, z1 + T,
                                                                               x1 + T + 0.15, z1 + T + 0.15),
                          (x0 - T - 0.15, z0 - T, x0 - T, z1 + T), (x1 + T, z0 - T, x1 + T + 0.15, z1 + T)):
        c.merge(box(cc - a, 0.35, d - b, "panel_dark", center=((a + cc) / 2, g + 0.05, (b + d) / 2)))
    by_room = {}
    for d in p.doors_on(0):    # each anchor's name over its own doors to the car park
        r = p.rooms[d["rooms"][0]]
        if d["rooms"][1] is None and d["side"] == "s" and r.kind in MP.ANCHOR_KINDS:
            by_room.setdefault(r.id, []).append(p.edge(0, tuple(d["cell"]), "s"))
    for k, (rid, pts) in enumerate(sorted(by_room.items())):
        x = sum(q[0] for q in pts) / len(pts)
        dead = p.rooms[rid].kind == "dead_anchor"
        c.merge(box(6.4, 1.4, 0.2, "panel_dark", center=(x, g + 1.3, z1 + T + 0.1)))
        if not dead:
            mat, band = SHOP_SIGNS[(k * 3 + 1) % len(SHOP_SIGNS)]
            decal(c, (x, g + 1.3, z1 + T + 0.21), (1.0, 0.0, 0.0), 6.0, 1.2, mat, BANDS[band])
    m.add("canopy", c)
    for x in (-5.5, 3.5):
        asm.box_collider(m, "canopy", (ex + x - 0.15, 0.0, ez + 3.65), (ex + x + 0.15, g - 0.75, ez + 3.95))


def building(variant="indoor", seed=0, decay=-1.0, furnished=True, outside=True):
    """A walkable mall (see the module docstring)."""
    p = plan_for(variant, seed, decay)
    st = style_for(variant, seed, p.meta["decay"])
    dead = p.meta["decay"] >= 0.5
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_mall_{variant}_{seed}")
    _roof(m, p, st)
    _store_signs(m, p, st, dead)
    if p.meta["kind"] == "strip":
        _strip_front(m, p, st, dead)
    else:
        _entrance(m, p, st)
    if outside:
        _car_park(m, p, st, dead, H.rng_for("mall-outside", variant, seed))
    W._to_layout(m, LAYOUT)
    m.meta["variant"] = variant
    m.meta["mall"] = dict(p.meta)
    return m


def furniture(variant="gondola", seed=0):
    m = FURNITURE[variant]()
    m.name = f"mall_{variant}_{seed}"
    return m


def _clips(variant, seed, **params):
    from .dungeon import _joint_frames
    return _joint_frames(building(variant, seed, **params))


register("walkable", "mall", building, MP.KINDS,
         ("walkable", "building", "modern", "mall", "shops", "interior"), LAYOUT, clips=_clips,
         params={"decay": Param(-1.0, -1.0, 1.0, "how run down (0 to 1; -1: the variant's own)"),
                 "furnished": Param(True, doc="put the furniture in"),
                 "outside": Param(True, doc="the car park, lamps, pylon sign and dumpsters")})
register("mall", "furniture", furniture, PIECES, ("furniture", "modern", "mall", "interior"), LAYOUT)
