"""Hospitals and fire, ambulance and police stations you can walk through,
from the plans of procibattle.civicplan (atlas "emergency"), furnished,
with their grounds and their vehicles.

  walkable/hospital  clinic: one storey of exam rooms round a lobby and a
             waiting room, a treatment room, a lab, a pharmacy; community:
             two storeys, the emergency department at the west end (an
             ambulance bay under a canopy, treatment bays behind curtains,
             resus with a crash cart, triage), imaging (a scanner, an X-ray
             table, light boxes), a lab, consulting rooms, the lobby with
             reception, a waiting room, a pharmacy; upstairs operating
             theatres with recovery beside them, wards of curtained beds,
             single rooms, intensive care and a nurse station; general:
             three storeys (a surgical floor, a ward floor) and a helipad
             on the roof; abandoned: the community hospital gone to ruin
             (dead lights, stained ceilings, broken glass, overturned
             gurneys, debris, puddles, weeds, graffiti outside). Param
             `decay` (0 to 1) runs any of them down.
  walkable/station   fire_volunteer, fire_station and fire_hq: apparatus
             bays (fire engines and a ladder truck parked in them, the
             doors rolled up), a turnout room of gear racks, hose stores, a
             watch office with the dispatch screen, a lobby; upstairs bunk
             rooms, a day room, a kitchen, a fitness room, the captain's
             office and a fire pole down into the bays; ambulance_station:
             two bays of ambulances, a supply room, a crew room;
             police_post and police_station: a lobby with the front
             counter, holding cells behind bars (steel bunks and toilets),
             interview rooms, booking (a height chart), evidence shelves,
             the duty office, records; at a station the sally port (the van
             inside) and upstairs the squad room, a briefing room and the
             chief's office; police cars parked out front.
  emergency/furniture  each piece on its own (hospital_bed, gurney,
             operating_table, scanner, turnout_rack, bunk_bed, cell_bunk,
             front_counter, ...)

    m = registry.build("walkable/hospital", "general", 2)
    m.meta["hospital"]["wards"]       # [[room id, kind, storey], ...]
    m.meta["spots"]["beds"]           # where patients lie
    s = registry.build("walkable/station", "fire_station", 1)
    s.meta["station"]["vehicles"]     # [[part name, vehicle variant], ...]

Vehicles are city/car's emergency ones (ambulance, fire_engine,
ladder_truck, police_car, police_van). Names on the signs are invented and
the service badges made up (emergencytex.py): no red cross, red crescent,
Star of Life or real badge.
"""

import functools
import math

from .. import assembly as asm
from .. import civicplan as CP
from .. import plan as P
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, rot_z, translate
from ..registry import Param, register
from . import houses as H
from . import interiors as I
from . import modern as M
from . import school as SC
from . import walkable as W
from .city import car, decal

LAYOUT = "emergency"
C = P.C
T = I.THICK
QUADS = [(0.0, 0.0, 0.5, 0.5), (0.5, 0.0, 1.0, 0.5), (0.0, 0.5, 0.5, 1.0), (0.5, 0.5, 1.0, 1.0)]   # EMBLEM_QUADS
BANDS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]     # HOSPITAL_BANDS and STATION_BANDS
MEDICAL, FIRE, POLICE, RESCUE = range(4)                        # the emblems' quarters


def _one(name, m, kind="furniture"):
    return H.one(name, m, kind, LAYOUT)


# --------------------------------------------------------------------------- walls

FACES = dict(SC.FACES, clinic="white_paint", theatre="wall_tile", cell="concrete", bay="concrete")
SOLID = SC.SOLID


def emergency_wall(style="drywall", opening="none", height=3.0, glass="glass"):
    """One 2 m wall piece, the modern kit's wall in hospital and station finishes."""
    return M.modern_wall(style, opening, height, glass, faces=FACES, solid=SOLID)


# --------------------------------------------------------------------------- furniture
# (wall pieces have their backs on z = 0 and face +z; the rest stand centred)

def _castors(m, w, d, y=0.06):
    y = max(y, 0.05)      # the wheels sit on the floor
    for x in (-w / 2, w / 2):
        for z in (-d / 2, d / 2):
            m.merge(cylinder(0.05, 0.05, 0.04, "rubber", 6, "x", (x, y, z)))


def _bed_frame(m, z0, ln=2.1, w=0.95):
    """A hospital bed from z0 (its head) to z0 + ln: a steel frame on castors,
    a mattress in linen, rails, a raised head end."""
    zc = z0 + ln / 2
    m.merge(box(w, 0.08, ln, "steel", center=(0.0, 0.42, zc)))
    for z in (z0 + 0.15, z0 + ln - 0.15):
        m.merge(box(0.08, 0.36, 0.08, "steel", center=(0.0, 0.24, z)))
        m.merge(box(w - 0.1, 0.05, 0.08, "steel", center=(0.0, 0.08, z)))
    _castors(m, w - 0.15, ln - 0.3)
    m.merge(box(w - 0.06, 0.16, ln * 0.62, "linen", center=(0.0, 0.54, z0 + ln * 0.69)))
    raise_ = Mesh()
    raise_.merge(box(w - 0.06, 0.16, ln * 0.4, "linen", center=(0.0, 0.0, ln * 0.2)))
    raise_.merge(box(w * 0.6, 0.12, 0.35, "linen", center=(0.0, 0.13, 0.25)))
    m.merge(raise_.transformed(compose(translate(0.0, 0.56, z0 + 0.05), rot_x(-0.35))))
    m.merge(box(w + 0.04, 0.75, 0.06, "plastic_grey", center=(0.0, 0.62, z0 + 0.03)))
    m.merge(box(w + 0.04, 0.45, 0.05, "plastic_grey", center=(0.0, 0.55, z0 + ln - 0.03)))
    for x in (-w / 2 - 0.02, w / 2 + 0.02):
        m.merge(box(0.04, 0.22, ln * 0.45, "plastic_grey", center=(x, 0.7, z0 + ln * 0.3)))
    m.merge(box(w - 0.1, 0.03, 0.5, "fabric_blue", center=(0.0, 0.63, z0 + ln - 0.4)))


def hospital_bed():
    """A hospital bed, its head against the wall (z = 0)."""
    m = Mesh()
    _bed_frame(m, 0.05)
    return _one("hospital_bed", m)


def bed_bay():
    """A curtained bay: a bed with its head to the wall, a cabinet and a
    monitor beside it, curtains on a ceiling track down both sides."""
    m = Mesh()
    _bed_frame(m, 0.1)
    m.merge(box(0.45, 0.8, 0.45, {"default": "white_paint", "top": "laminate"}, center=(0.85, 0.4, 0.35)))
    m.merge(box(0.4, 0.3, 0.06, {"front": "vitals_screen", "default": "plastic_grey"}, center=(-0.8, 1.55, 0.08)))
    m.merge(box(0.05, 0.6, 0.05, "steel", center=(-0.8, 1.15, 0.05)))
    for x in (-1.2, 1.2):
        m.merge(box(0.03, 1.9, 2.0, "privacy_curtain", center=(x, 1.2, 1.15)))
        m.merge(box(0.05, 0.04, 2.5, "steel", center=(x, 2.2, 1.25)))
    m.merge(box(0.6, 1.9, 0.03, "privacy_curtain", center=(-0.95, 1.2, 2.45)))
    return _one("bed_bay", m)


def bedside_cabinet():
    m = box(0.45, 0.8, 0.45, {"default": "white_paint", "top": "laminate", "front": "plastic_grey"},
            center=(0.0, 0.4, 0.23))
    m.merge(cylinder(0.04, 0.04, 0.12, "glass", 8, "y", (0.1, 0.86, 0.2)))
    return _one("bedside_cabinet", m)


def iv_stand():
    m = Mesh()
    m.merge(cylinder(0.015, 0.015, 1.9, "chrome", 6, "y", (0.0, 0.95, 0.0)))
    for a in range(5):
        t = a * 2 * math.pi / 5
        m.merge(box(0.03, 0.03, 0.3, "chrome", center=(0.0, 0.08, 0.15)).transformed(rot_y(t)))
    m.merge(box(0.3, 0.02, 0.02, "chrome", center=(0.0, 1.88, 0.0)))
    m.merge(box(0.1, 0.18, 0.04, "glass", center=(0.12, 1.72, 0.0)))
    _castors(m, 0.3, 0.3, 0.04)
    return _one("iv_stand", m)


def vitals_monitor():
    """A patient monitor on a wheeled stand, its screen facing +z."""
    m = Mesh()
    m.merge(cylinder(0.025, 0.025, 1.2, "steel", 6, "y", (0.0, 0.62, 0.0)))
    m.merge(box(0.45, 0.35, 0.15, {"front": "vitals_screen", "default": "plastic_grey"}, center=(0.0, 1.38, 0.0)))
    m.merge(box(0.5, 0.04, 0.5, "plastic_grey", center=(0.0, 0.08, 0.0)))
    _castors(m, 0.45, 0.45, 0.04)
    return _one("vitals_monitor", m)


def exam_table():
    """A padded examination couch, a roll of paper down it, a step."""
    m = Mesh()
    m.merge(box(0.7, 0.7, 1.9, {"default": "white_paint", "top": "fabric_teal"}, center=(0.0, 0.35, 0.0)))
    m.merge(box(0.68, 0.12, 0.55, "fabric_teal", center=(0.0, 0.0, 0.27)).transformed(
        compose(translate(0.0, 0.76, -0.95), rot_x(-0.4))))
    m.merge(box(0.5, 0.01, 1.85, "linen", center=(0.0, 0.705, 0.02)))
    m.merge(box(0.5, 0.2, 0.3, "steel", center=(0.0, 0.1, 1.15)))
    return _one("exam_table", m)


def gurney():
    """A wheeled stretcher (centred, long along z)."""
    m = Mesh()
    m.merge(box(0.6, 0.08, 1.95, "steel", center=(0.0, 0.75, 0.0)))
    m.merge(box(0.56, 0.1, 1.9, "linen", center=(0.0, 0.84, 0.0)))
    m.merge(box(0.4, 0.1, 0.35, "linen", center=(0.0, 0.94, -0.75)))
    for z in (-0.8, 0.8):
        m.merge(box(0.05, 0.7, 0.05, "steel", center=(0.0, 0.4, z)))
        m.merge(box(0.55, 0.04, 0.05, "steel", center=(0.0, 0.08, z)))
    for x in (-0.31, 0.31):
        m.merge(box(0.03, 0.15, 1.2, "steel", center=(x, 0.92, 0.0)))
    _castors(m, 0.5, 1.6)
    return _one("gurney", m)


def wheelchair():
    m = Mesh()
    m.merge(box(0.45, 0.05, 0.45, "fabric_grey", center=(0.0, 0.48, 0.0)))
    m.merge(box(0.45, 0.45, 0.04, "fabric_grey", center=(0.0, 0.75, -0.22)))
    for x in (-0.28, 0.28):
        m.merge(cylinder(0.3, 0.3, 0.03, "rubber", 12, "x", (x, 0.3, -0.05)))
        m.merge(cylinder(0.24, 0.24, 0.035, "chrome", 12, "x", (x, 0.3, -0.05)))
        m.merge(box(0.03, 0.03, 0.4, "chrome", center=(x * 0.85, 0.65, 0.0)))
        m.merge(cylinder(0.06, 0.06, 0.03, "rubber", 6, "x", (x * 0.7, 0.06, 0.3)))
        m.merge(box(0.03, 0.4, 0.03, "chrome", center=(x * 0.85, 0.9, -0.24)))
    m.merge(box(0.3, 0.03, 0.15, "steel", center=(0.0, 0.12, 0.38)))
    return _one("wheelchair", m)


def _cart(m, colour, w=0.7, d=0.5, h=1.0):
    m.merge(box(w, h - 0.12, d, {"default": colour, "top": "plastic_grey"}, center=(0.0, (h - 0.12) / 2 + 0.12, 0.0)))
    for k in range(4):
        m.merge(box(w - 0.08, 0.015, 0.01, "plastic_grey", center=(0.0, 0.3 + k * 0.18, d / 2 + 0.005)))
    m.merge(box(w + 0.06, 0.03, 0.03, "chrome", center=(0.0, h - 0.15, d / 2 + 0.06)))
    _castors(m, w - 0.1, d - 0.1, 0.05)


def crash_cart():
    """The red resuscitation trolley, a defibrillator on top."""
    m = Mesh()
    _cart(m, "paint_red")
    m.merge(box(0.35, 0.18, 0.3, {"front": "vitals_screen", "default": "paint_yellow"}, center=(0.0, 1.09, -0.05)))
    return _one("crash_cart", m)


def med_cart():
    """A medicine trolley: blue drawers, a sharps bin on top."""
    m = Mesh()
    _cart(m, "plastic_blue", 0.6, 0.45, 0.95)
    m.merge(box(0.18, 0.22, 0.18, "paint_yellow", center=(0.18, 1.06, 0.0)))
    return _one("med_cart", m)


def operating_table():
    """The operating table on its column, centred, long along z."""
    m = Mesh()
    m.merge(box(0.55, 0.06, 2.0, "fabric_teal", center=(0.0, 0.92, 0.0)))
    m.merge(box(0.5, 0.06, 1.9, "steel", center=(0.0, 0.86, 0.0)))
    m.merge(cylinder(0.12, 0.12, 0.78, "steel", 10, "y", (0.0, 0.44, 0.0)))
    m.merge(box(0.6, 0.06, 0.9, "steel", center=(0.0, 0.03, 0.0)))
    m.merge(box(0.12, 0.08, 0.3, "steel", center=(0.32, 0.88, 0.6)))      # a rail clamp
    return _one("operating_table", m)


def surgical_lamp():
    """Two dish lamps on arms from a wheeled column (lit underneath)."""
    m = Mesh()
    m.merge(cylinder(0.05, 0.05, 2.2, "white_paint", 8, "y", (0.0, 1.12, 0.0)))
    m.merge(box(0.6, 0.06, 0.6, "white_paint", center=(0.0, 0.05, 0.0)))
    for s in (-1, 1):
        m.merge(box(0.7, 0.05, 0.05, "white_paint", center=(s * 0.35, 2.15, 0.0)))
        m.merge(cylinder(0.32, 0.2, 0.14, "white_paint", 12, "y", (s * 0.75, 2.02, 0.0),
                         cap_mats=("glow", "white_paint")))
    return _one("surgical_lamp", m)


def anaesthesia_machine():
    """The anaesthetic machine: a cabinet on castors, gauges, a screen, cylinders."""
    m = Mesh()
    _cart(m, "white_paint", 0.7, 0.55, 1.05)
    m.merge(box(0.6, 0.45, 0.12, {"front": "vitals_screen", "default": "plastic_grey"}, center=(0.0, 1.35, 0.0)))
    for x in (-0.25, 0.25):
        m.merge(cylinder(0.07, 0.07, 0.7, "paint_sage" if x < 0 else "white_paint", 8, "y", (x, 0.5, -0.35)))
    return _one("anaesthesia_machine", m)


def instrument_table():
    m = Mesh()
    m.merge(box(0.9, 0.03, 0.5, "chrome", center=(0.0, 0.9, 0.0)))
    for k in range(5):
        m.merge(box(0.02, 0.01, 0.18, "steel", center=(-0.3 + k * 0.15, 0.92, 0.0)))
    for x in (-0.4, 0.4):
        for z in (-0.2, 0.2):
            m.merge(box(0.03, 0.88, 0.03, "chrome", center=(x, 0.44, z)))
    return _one("instrument_table", m)


def scanner():
    """A scanner: the ring (its hole dark), its patient table out along +z."""
    m = Mesh()
    m.merge(box(2.0, 2.0, 0.9, "white_paint", center=(0.0, 1.0, 0.0)))
    for z in (0.455, -0.455):
        decal(m, (0.0, 1.05, z), (1.0 if z > 0 else -1.0, 0.0, 0.0), 0.9, 0.9, "panel_dark")
    m.merge(box(0.6, 0.65, 1.6, "white_paint", center=(0.0, 0.33, 1.3)))
    m.merge(box(0.5, 0.08, 2.3, "fabric_blue", center=(0.0, 0.7, 1.0)))
    return _one("scanner", m)


def xray_unit():
    """An X-ray table, the tube on an arm from a pillar over it."""
    m = Mesh()
    m.merge(box(0.8, 0.7, 2.0, {"default": "white_paint", "top": "fabric_blue"}, center=(0.0, 0.35, 0.0)))
    m.merge(box(0.25, 2.3, 0.25, "white_paint", center=(-0.75, 1.15, 0.0)))
    m.merge(box(0.9, 0.15, 0.2, "white_paint", center=(-0.35, 2.0, 0.0)))
    m.merge(box(0.35, 0.3, 0.35, "plastic_grey", center=(0.0, 1.8, 0.0)))
    return _one("xray_unit", m)


def lightbox_wall():
    """X-ray light boxes on the wall (back on z = 0)."""
    m = box(1.2, 0.6, 0.08, {"front": "lightbox", "default": "plastic_grey"}, center=(0.0, 1.5, 0.04))
    return _one("lightbox_wall", m)


def pharmacy_shelf():
    """Shelves of medicines against the wall (back on z = 0)."""
    m = box(1.9, 2.1, 0.4, {"front": "med_shelf", "default": "white_paint"}, center=(0.0, 1.05, 0.2))
    return _one("pharmacy_shelf", m)


def pharmacy_counter():
    """A dispensing counter, a glass screen on it, the medical badge on its front (+z)."""
    m = Mesh()
    m.merge(box(2.4, 1.05, 0.6, {"default": "white_paint", "top": "countertop"}, center=(0.0, 0.53, 0.0)))
    m.merge(box(2.3, 0.6, 0.02, "glass", center=(0.0, 1.36, 0.05)))
    decal(m, (0.0, 0.6, 0.31), (1.0, 0.0, 0.0), 0.45, 0.45, "emblem", QUADS[MEDICAL])
    return _one("pharmacy_counter", m)


def waiting_seats():
    """Four seats on a beam, facing +z."""
    m = Mesh()
    m.merge(box(2.3, 0.06, 0.06, "steel", center=(0.0, 0.35, 0.0)))
    for x in (-0.9, 0.9):
        m.merge(box(0.06, 0.35, 0.5, "steel", center=(x, 0.18, 0.0)))
    for k in range(4):
        x = -0.825 + k * 0.55
        m.merge(box(0.5, 0.06, 0.45, "fabric_teal", center=(x, 0.44, 0.02)))
        m.merge(box(0.5, 0.45, 0.06, "fabric_teal", center=(x, 0.72, -0.21)))
    return _one("waiting_seats", m)


def nurse_counter():
    """A nurse station's counter (open toward +z), monitors and files on the
    desk behind it."""
    m = Mesh()
    m.merge(box(2.6, 1.1, 0.35, {"default": "wood_veneer", "top": "countertop"}, center=(0.0, 0.55, 0.25)))
    m.merge(box(2.6, 0.04, 0.6, "laminate", center=(0.0, 0.74, -0.2)))
    for x in (-1.25, 1.25):
        m.merge(box(0.06, 0.74, 0.6, "white_paint", center=(x, 0.37, -0.2)))
    for x in (-0.6, 0.6):
        m.merge(box(0.5, 0.32, 0.04, {"back": "monitor", "default": "plastic_grey"}, center=(x, 0.98, -0.25)))
    m.merge(box(0.3, 0.2, 0.25, "book_blue", center=(0.0, 0.86, -0.2)))
    return _one("nurse_counter", m)


# fire

def turnout_rack():
    """Turnout gear on an open rack against the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.9, 2.0, 0.05, {"front": "turnout_gear", "default": "gunmetal"}, center=(0.0, 1.0, 0.03)))
    for x in (-0.95, 0.95):
        m.merge(box(0.05, 2.0, 0.55, "gunmetal", center=(x, 1.0, 0.28)))
    m.merge(box(1.9, 0.04, 0.55, "gunmetal", center=(0.0, 1.55, 0.28)))
    for k in range(2):
        m.merge(box(0.35, 0.12, 0.3, "rubber", center=(-0.45 + k * 0.9, 0.06, 0.3)))
    return _one("turnout_rack", m)


def hose_rack():
    """Rolled hoses on a wall rack (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.8, 0.05, 0.5, "gunmetal", center=(0.0, 0.9, 0.25)))
    m.merge(box(1.8, 0.05, 0.5, "gunmetal", center=(0.0, 1.6, 0.25)))
    for y in (0.93, 1.63):
        for k in range(4):
            m.merge(cylinder(0.2, 0.2, 0.1, "hose", 10, "z", (-0.66 + k * 0.44, y + 0.2, 0.25),
                             cap_mats=("hose", "hose")))
    for x in (-0.88, 0.88):
        m.merge(box(0.05, 1.9, 0.05, "gunmetal", center=(x, 0.95, 0.47)))
    return _one("hose_rack", m)


def scba_rack():
    """Breathing apparatus on a wall rack: yellow cylinders and masks."""
    m = Mesh()
    m.merge(box(1.6, 1.4, 0.05, "gunmetal", center=(0.0, 1.0, 0.03)))
    for k in range(4):
        x = -0.6 + k * 0.4
        m.merge(cylinder(0.09, 0.09, 0.6, "paint_yellow", 8, "y", (x, 1.15, 0.15)))
        m.merge(box(0.25, 0.08, 0.06, "rubber", center=(x, 0.75, 0.15)))
    return _one("scba_rack", m)


def bunk_bed():
    """A bunk bed, its head (z = 0) to the wall, a ladder at the foot."""
    m = Mesh()
    for x in (-0.47, 0.47):
        for z in (0.04, 2.0):
            m.merge(box(0.06, 1.75, 0.06, "steel", center=(x, 0.875, z)))
    for y in (0.35, 1.35):
        m.merge(box(1.0, 0.06, 2.0, "steel", center=(0.0, y, 1.02)))
        m.merge(box(0.9, 0.14, 1.9, "fabric_blue", center=(0.0, y + 0.1, 1.02)))
        m.merge(box(0.5, 0.1, 0.3, "linen", center=(0.0, y + 0.22, 0.25)))
    for k in range(4):
        m.merge(box(0.04, 0.04, 0.4, "steel", center=(0.49, 0.5 + k * 0.3, 1.8)))
    return _one("bunk_bed", m)


def weight_bench():
    m = Mesh()
    m.merge(box(0.3, 0.08, 1.2, "leather", center=(0.0, 0.45, 0.0)))
    m.merge(box(0.08, 0.41, 0.08, "steel", center=(0.0, 0.2, -0.45)))
    m.merge(box(0.08, 0.41, 0.08, "steel", center=(0.0, 0.2, 0.45)))
    for x in (-0.5, 0.5):
        m.merge(box(0.05, 1.2, 0.05, "steel", center=(x, 0.6, -0.45)))
    m.merge(cylinder(0.015, 0.015, 1.6, "chrome", 6, "x", (0.0, 1.05, -0.45)))
    for x in (-0.65, 0.65):
        m.merge(cylinder(0.2, 0.2, 0.05, "rubber", 10, "x", (x, 1.05, -0.45)))
    return _one("weight_bench", m)


def treadmill():
    m = Mesh()
    m.merge(box(0.8, 0.2, 1.8, {"default": "plastic_grey", "top": "rubber"}, center=(0.0, 0.1, 0.0)))
    for x in (-0.37, 0.37):
        m.merge(box(0.05, 1.1, 0.05, "plastic_grey", center=(x, 0.65, -0.8)))
    m.merge(box(0.8, 0.3, 0.12, {"back": "monitor", "default": "plastic_grey"}, center=(0.0, 1.25, -0.82)))
    return _one("treadmill", m)


def dispatch_desk():
    """A watch desk: three screens (the dispatch map), a radio, a chair in front."""
    m = Mesh()
    m.merge(box(2.0, 0.05, 0.8, "laminate", center=(0.0, 0.74, 0.4)))
    for x in (-0.95, 0.95):
        m.merge(box(0.05, 0.72, 0.75, "gunmetal", center=(x, 0.36, 0.4)))
    for k, x in enumerate((-0.6, 0.0, 0.6)):
        m.merge(box(0.55, 0.35, 0.04, {"front": "dispatch_map" if k != 1 else "monitor", "default": "plastic_grey"},
                    center=(x, 1.0, 0.12)).transformed(compose(translate(x, 0.0, 0.12), rot_y(-0.25 * (k - 1)),
                                                                translate(-x, 0.0, -0.12))))
    m.merge(box(0.3, 0.1, 0.2, "panel_dark", center=(0.75, 0.81, 0.5)))
    m.merge(box(0.5, 0.08, 0.48, "fabric_grey", center=(0.0, 0.48, 1.2)))
    m.merge(box(0.5, 0.5, 0.06, "fabric_grey", center=(0.0, 0.8, 1.45)))
    m.merge(cylinder(0.03, 0.03, 0.44, "steel", 5, "y", (0.0, 0.22, 1.2)))
    return _one("dispatch_desk", m)


def extinguisher():
    m = Mesh()
    m.merge(cylinder(0.08, 0.08, 0.5, "paint_red", 8, "y", (0.0, 0.85, 0.12)))
    m.merge(box(0.1, 0.08, 0.06, "gunmetal", center=(0.0, 1.14, 0.12)))
    m.merge(box(0.2, 0.06, 0.08, "gunmetal", center=(0.0, 0.6, 0.04)))
    return _one("extinguisher", m)


def hose_reel():
    m = Mesh()
    m.merge(cylinder(0.45, 0.45, 0.6, "hose", 12, "x", (0.0, 0.6, 0.0), cap_mats=("paint_red", "paint_red")))
    for x in (-0.33, 0.33):
        m.merge(box(0.05, 0.6, 0.5, "paint_red", center=(x, 0.3, 0.0)))
    return _one("hose_reel", m)


def fire_pole(height=8.4):
    """A brass-bright pole from the floor up `height`, a padded ring at its foot."""
    m = Mesh()
    m.merge(cylinder(0.04, 0.04, height, "chrome", 10, "y", (0.0, height / 2, 0.0)))
    m.merge(cylinder(0.6, 0.6, 0.12, "rubber", 14, "y", (0.0, 0.06, 0.0)))
    return _one("fire_pole", m)


# police

def front_counter():
    """The front desk: a counter, a glass screen to the ceiling-ish, the
    police badge on its front (+z), a screen and a chair behind."""
    m = Mesh()
    m.merge(box(3.0, 1.1, 0.5, {"default": "wood_veneer", "top": "countertop"}, center=(0.0, 0.55, 0.0)))
    m.merge(box(3.0, 1.1, 0.03, "glass", center=(0.0, 1.65, 0.0)))
    for x in (-1.5, 1.5):
        m.merge(box(0.06, 1.1, 0.06, "steel", center=(x, 1.65, 0.0)))
    decal(m, (0.0, 0.6, 0.255), (1.0, 0.0, 0.0), 0.5, 0.5, "emblem", QUADS[POLICE])
    m.merge(box(0.5, 0.32, 0.04, {"back": "monitor", "default": "plastic_grey"}, center=(0.4, 1.28, -0.12)))
    m.merge(box(0.5, 0.08, 0.48, "fabric_grey", center=(0.0, 0.62, -0.8)))
    m.merge(cylinder(0.03, 0.03, 0.58, "steel", 5, "y", (0.0, 0.29, -0.8)))
    return _one("front_counter", m)


def cell_bunk():
    """A steel bunk on brackets along the wall (back on z = 0), a thin mattress."""
    m = Mesh()
    m.merge(box(2.0, 0.06, 0.75, "steel", center=(0.0, 0.45, 0.38)))
    m.merge(box(1.9, 0.08, 0.7, "fabric_blue", center=(0.0, 0.52, 0.38)))
    for x in (-0.8, 0.8):
        m.merge(box(0.05, 0.42, 0.7, "steel", center=(x, 0.21, 0.38)))
    return _one("cell_bunk", m)


def cell_toilet():
    """A steel toilet and basin in one, against the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(0.55, 1.0, 0.3, "chrome", center=(0.0, 0.5, 0.15)))
    m.merge(box(0.45, 0.42, 0.5, "chrome", center=(0.0, 0.21, 0.5)))
    m.merge(box(0.35, 0.02, 0.35, "gunmetal", center=(0.0, 0.43, 0.52)))
    m.merge(box(0.35, 0.06, 0.2, "steel", center=(0.0, 1.02, 0.2)))
    return _one("cell_toilet", m)


def interview_table():
    """A table bolted down, two chairs one side (+z) and one the other."""
    m = Mesh()
    m.merge(box(1.4, 0.05, 0.8, "laminate", center=(0.0, 0.74, 0.0)))
    m.merge(box(0.1, 0.72, 0.1, "steel", center=(0.0, 0.36, 0.0)))
    m.merge(box(0.08, 0.04, 0.08, "chrome", center=(0.0, 0.78, 0.0)))
    for x, z, t in ((-0.35, 0.65, 1), (0.35, 0.65, 1), (0.0, -0.65, -1)):
        m.merge(box(0.42, 0.05, 0.42, "plastic_grey", center=(x, 0.46, z)))
        m.merge(box(0.42, 0.4, 0.04, "plastic_grey", center=(x, 0.7, z + t * 0.21)))
        for dx in (-0.18, 0.18):
            for dz in (-0.18, 0.18):
                m.merge(box(0.025, 0.44, 0.025, "steel", center=(x + dx, 0.22, z + dz)))
    return _one("interview_table", m)


def height_wall():
    """A line-up height chart on the wall (back on z = 0)."""
    m = box(2.0, 2.2, 0.03, {"front": "height_chart", "default": "white_paint"}, center=(0.0, 1.1, 0.015))
    return _one("height_wall", m)


def evidence_shelf():
    """Steel shelves of boxed evidence behind a mesh front (back on z = 0)."""
    m = Mesh()
    for y in (0.1, 0.75, 1.4, 2.0):
        m.merge(box(1.9, 0.04, 0.55, "galvanised", center=(0.0, y, 0.28)))
        if y < 1.9:
            for k in range(4):
                m.merge(box(0.4, 0.35, 0.4, "crate" if k % 2 else "plywood", center=(-0.7 + k * 0.47, y + 0.2, 0.28)))
    for x in (-0.95, 0.95):
        m.merge(box(0.04, 2.05, 0.55, "galvanised", center=(x, 1.02, 0.28)))
    m.merge(box(1.9, 1.9, 0.02, "chainlink", center=(0.0, 1.05, 0.57)))
    return _one("evidence_shelf", m)


def duty_desk():
    """The duty officer's desk against the wall (back on z = 0): a screen,
    a radio, a chair."""
    m = Mesh()
    m.merge(box(1.6, 0.04, 0.75, "laminate", center=(0.0, 0.74, 0.38)))
    for x in (-0.76, 0.76):
        m.merge(box(0.05, 0.72, 0.7, "gunmetal", center=(x, 0.36, 0.38)))
    m.merge(box(0.55, 0.35, 0.04, {"front": "dispatch_map", "default": "plastic_grey"}, center=(-0.3, 1.0, 0.12)))
    m.merge(box(0.3, 0.12, 0.2, "panel_dark", center=(0.45, 0.82, 0.25)))
    m.merge(box(0.5, 0.08, 0.48, "fabric_grey", center=(0.0, 0.48, 1.05)))
    m.merge(cylinder(0.03, 0.03, 0.44, "steel", 5, "y", (0.0, 0.22, 1.05)))
    return _one("duty_desk", m)


def holding_bench():
    """A steel bench along the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.8, 0.05, 0.45, "steel", center=(0.0, 0.45, 0.23)))
    for x in (-0.8, 0.8):
        m.merge(box(0.05, 0.43, 0.4, "steel", center=(x, 0.22, 0.23)))
    m.merge(box(1.6, 0.04, 0.04, "chrome", center=(0.0, 0.6, 0.04)))
    return _one("holding_bench", m)


def mirror_wall():
    """A long mirror on the wall (back on z = 0): a fitness room's, or an
    interview room's one-way window."""
    m = box(2.0, 1.2, 0.05, {"front": "mirror", "default": "gunmetal"}, center=(0.0, 1.5, 0.025))
    return _one("mirror_wall", m)


# ruin

def overturned_gurney():
    m = gurney().parts["body"].mesh.transformed(compose(translate(0.0, 0.45, 0.0), rot_z(1.4),
                                                       translate(0.0, -0.45, 0.0)))
    lo, _ = m.bounds()
    return _one("overturned_gurney", m.transformed(translate(0.0, -lo[1], 0.0)))


FURNITURE = {f.__name__: f for f in (
    hospital_bed, bed_bay, bedside_cabinet, iv_stand, vitals_monitor, exam_table, gurney, wheelchair, crash_cart,
    med_cart, operating_table, surgical_lamp, anaesthesia_machine, instrument_table, scanner, xray_unit,
    lightbox_wall, pharmacy_shelf, pharmacy_counter, waiting_seats, nurse_counter, turnout_rack, hose_rack,
    scba_rack, bunk_bed, weight_bench, treadmill, dispatch_desk, extinguisher, hose_reel, fire_pole,
    front_counter, cell_bunk, cell_toilet, interview_table, height_wall, evidence_shelf, duty_desk, holding_bench,
    mirror_wall, overturned_gurney)}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    if name in FURNITURE:
        return FURNITURE[name]()
    return SC.piece(name)


def piece(name):
    """A piece by name: this kit's (PIECES), the school's, the mall's or the modern kit's."""
    return _piece(name)


# --------------------------------------------------------------------------- rooms

def _use(p, *names):
    for n in names:
        if (n, 0) not in p.cache:
            p.register(n, _piece(n))


_spot, _seat_at = M._spot, M._seat_at


def _walls(p, name, sides, w, d, step=2.1):
    _use(p, name)
    k = 0
    for s in sides:
        length = w if s in "ns" else d
        for t in range(int((length - 0.6) // step)):
            if p.wall(name, s, -length / 2 + step / 2 + 0.3 + t * step, k=k % 3):
                k += 1
    return k


def _beds(p, w, d, name="bed_bay", sides=("n", "s"), step=2.5, monitors=False):
    """Beds (or curtained bays) along walls, a patient's spot on each."""
    _use(p, name, "vitals_monitor", "iv_stand")
    k = 0
    for s in sides:
        length = w if s in "ns" else d
        for t in range(int((length - 0.4) // step)):
            got = p.wall(name, s, -length / 2 + step / 2 + 0.2 + t * step, k=k % 3)
            if got:
                k += 1
                (x, _, z), turn = got
                fx, fz = math.sin(turn), math.cos(turn)
                p.spots["beds"].append([round(x + fx * 1.1, 3), 0.65, round(z + fz * 1.1, 3), round(turn, 4)])
                if monitors:
                    p.free("vitals_monitor", (x - fz * 0.8 + fx * 0.4, z + fx * 0.8 + fz * 0.4), turn + math.pi,
                           k=k % 3)
    return k


def _f_emergency(p, w, d, rng):
    """Treatment bays down both long walls, a gurney or two, a crash cart, the
    staff desk in the middle."""
    sides = ("n", "s") if w >= d else ("w", "e")
    _beds(p, w, d, "bed_bay", sides)
    _use(p, "nurse_counter", "crash_cart", "gurney", "wheelchair", "iv_stand")
    got = p.free("nurse_counter", (0.0, 0.0), 0.0 if w >= d else math.pi / 2)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.6, 3), 0.0]
    p.free("crash_cart", (w / 3, 0.0))
    p.free("gurney", (-w / 3, 0.0), math.pi / 2)
    p.free("wheelchair", (-w / 4, d / 5))


def _f_resus(p, w, d, rng):
    _use(p, "hospital_bed", "crash_cart", "vitals_monitor", "anaesthesia_machine", "med_cart", "surgical_lamp")
    _beds(p, w, d, "hospital_bed", ("n",), step=3.2, monitors=True)
    p.free("crash_cart", (0.0, d / 5))
    p.wall("med_cart", "e", 0.0)
    p.free("surgical_lamp", (w / 4, -d / 8))


def _f_triage(p, w, d, rng):
    _use(p, "exam_table", "desk", "office_chair", "chair", "vitals_monitor", "basin")
    p.free("exam_table", (-w / 4, -d / 8))
    got = p.wall("desk", "n", w / 4)
    _seat_at(p, got, 0.7)
    p.free("chair", (w / 4, 0.4), math.pi)
    p.free("vitals_monitor", (-w / 4 + 0.9, -d / 3))
    p.wall("basin", "e", d / 4)


def _f_exam_room(p, w, d, rng):
    """An examination couch, a desk, a sink, a monitor."""
    _use(p, "exam_table", "desk", "office_chair", "chair", "basin", "med_cart", "lightbox_wall")
    p.free("exam_table", (-w / 4, -d / 6))
    got = p.wall("desk", "e", -d / 4)
    _seat_at(p, got, 0.7)
    p.wall("basin", "w", d / 4)
    p.free("chair", (w / 5, d / 6), math.pi)
    if rng.random() < 0.5:
        p.wall("lightbox_wall", "n", w / 4)
    else:
        p.free("med_cart", (w / 4, -d / 3))


def _f_consult(p, w, d, rng):
    _use(p, "desk", "office_chair", "chair", "exam_table", "bookshelf", "basin")
    got = p.wall("desk", "n", 0.0)
    _seat_at(p, got, 0.7)
    for k in range(2):
        p.free("chair", ((-0.4 + 0.8 * k), -d / 2 + 1.8), math.pi, k=k)
    p.free("exam_table", (0.0, d / 5), math.pi / 2)
    p.wall("bookshelf", "e", 0.0)
    p.wall("basin", "s", w / 4)


def _f_treatment(p, w, d, rng):
    _beds(p, w, d, "bed_bay", ("n",), step=2.6)
    _use(p, "med_cart", "iv_stand", "crash_cart", "basin")
    p.free("med_cart", (0.0, d / 4))
    p.wall("basin", "e", 0.0)


def _f_imaging(p, w, d, rng):
    """A scanner, an X-ray table, light boxes, the operator's desk."""
    _use(p, "scanner", "xray_unit", "lightbox_wall", "desk", "office_chair", "gurney")
    p.free("scanner", (-w / 4, -d / 5), 0.0)
    p.free("xray_unit", (w / 4, -d / 8), 0.0)
    for k in range(2):
        p.wall("lightbox_wall", "e", -d / 4 + k * 1.5, k=k)
    got = p.wall("desk", "s", w / 4)
    _seat_at(p, got, 0.7)
    p.free("gurney", (-w / 4, d / 3), math.pi / 2)


def _f_lab(p, w, d, rng):
    _use(p, "lab_bench", "fume_hood", "sink_unit", "fridge", "storage_rack")
    k = 0
    for j in range(max(1, int((d - 3.0) // 2.6))):
        for i in range(max(1, int((w - 1.6) // 3.0))):
            x = -((max(1, int((w - 1.6) // 3.0))) - 1) * 1.5 + 3.0 * i
            if p.put("lab_bench", (x, 0.0, -d / 2 + 2.2 + 2.6 * j), 0.0, k=k % 3):
                k += 1
                _spot(p, "work", x, -d / 2 + 3.05 + 2.6 * j, math.pi)
    p.wall("fume_hood", "e", -d / 4)
    p.wall("sink_unit", "w", 0.0)
    p.wall("fridge", "e", d / 4)


def _f_pharmacy(p, w, d, rng):
    """Shelves of medicines round the back, the dispensing counter across."""
    _walls(p, "pharmacy_shelf", ["n"], w, d, step=2.0)
    _walls(p, "pharmacy_shelf", ["e"], w, d, step=2.0)
    _use(p, "pharmacy_counter")
    got = p.free("pharmacy_counter", (0.0, d / 2 - 2.0), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.7, 3), 0.0]


def _f_ward(p, w, d, rng):
    """Curtained beds down the walls, a cabinet and a chair by each."""
    sides = ("w", "e") if d > w else ("n", "s")
    _beds(p, w, d, "bed_bay", sides, step=2.5)
    _use(p, "med_cart", "wheelchair")
    p.free("med_cart", (0.0, 0.0))
    p.free("wheelchair", (0.0, d / 3))


def _f_single_room(p, w, d, rng):
    _beds(p, w, d, "hospital_bed", ("n",), step=3.0, monitors=True)
    _use(p, "bedside_cabinet", "armchair", "iv_stand", "wall_tv")
    p.wall("bedside_cabinet", "n", w / 3)
    p.free("armchair", (0.0, d / 4), math.pi)
    p.free("iv_stand", (-w / 3, -d / 6))
    p.wall("wall_tv", "s", 0.0)


def _f_icu(p, w, d, rng):
    """Beds with monitors and drips, a nurse's desk in the middle."""
    _beds(p, w, d, "bed_bay", ("n",), step=2.6, monitors=True)
    _use(p, "nurse_counter", "crash_cart", "iv_stand")
    p.free("nurse_counter", (0.0, d / 4), math.pi)
    p.free("crash_cart", (w / 3, d / 3))
    for k in range(2):
        p.free("iv_stand", (-w / 3 + k * 1.2, 0.0), k=k)


def _f_recovery(p, w, d, rng):
    _beds(p, w, d, "bed_bay", ("n", "s"), step=2.5, monitors=False)
    _use(p, "nurse_counter")
    p.free("nurse_counter", (0.0, 0.0), 0.0)


def _f_theatre(p, w, d, rng):
    """The operating table under its lamps, the anaesthetic machine at the
    head, instrument tables, carts, a scrub sink."""
    _use(p, "operating_table", "surgical_lamp", "anaesthesia_machine", "instrument_table", "med_cart",
         "vitals_monitor", "sink_unit")
    p.free("operating_table", (0.0, 0.0), 0.0)
    p.free("anaesthesia_machine", (0.0, -d / 2 + 1.0), 0.0)
    p.free("surgical_lamp", (w / 4, -0.3))
    p.free("instrument_table", (-w / 4, 0.4), math.pi / 2)
    p.free("vitals_monitor", (w / 4, -d / 4), math.pi)
    p.wall("sink_unit", "w", -d / 4)
    p.wall("med_cart", "e", d / 4)


def _f_nurse_station(p, w, d, rng):
    _use(p, "nurse_counter", "filing_cabinet", "med_cart", "corkboard")
    got = p.free("nurse_counter", (0.0, d / 6), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.6, 3), 0.0]
    p.wall("filing_cabinet", "n", -w / 4)
    p.wall("corkboard", "n", w / 4)
    p.free("med_cart", (-w / 3, -d / 6))


def _f_sterile_store(p, w, d, rng):
    _walls(p, "storage_rack", ["n", "e", "w"], w, d, step=2.0)
    _use(p, "med_cart")
    p.free("med_cart", (0.0, d / 4))


def _f_day_room(p, w, d, rng):
    _use(p, "sofa_3", "armchair", "coffee_table", "wall_tv", "dining_table", "dining_chair", "plant", "bookshelf")
    got = p.wall("sofa_3", "s", -w / 4)
    if got:
        _spot(p, "seats", got[0][0], got[0][2], got[1])
    p.wall("wall_tv", "n", -w / 4)
    p.free("coffee_table", (-w / 4, 0.4))
    p.group("dining_table", "dining_chair", (w / 4, 0.0))
    p.free("plant", (w / 2 - 0.6, d / 2 - 0.6))
    p.wall("bookshelf", "e", 0.0)


def _f_waiting_room(p, w, d, rng):
    """Rows of seats facing the screen, vending machines, a water cooler."""
    _use(p, "waiting_seats", "wall_tv", "vending", "water_cooler", "plant", "corkboard")
    p.wall("wall_tv", "n", 0.0)
    k = 0
    z = -d / 2 + 2.2
    while z < d / 2 - 1.2:
        for x in (-w / 4, w / 4) if w > 6 else (0.0,):
            if p.put("waiting_seats", (x, 0.0, z), math.pi, k=k % 3):
                k += 1
                for sx in (-0.825, -0.275, 0.275, 0.825):
                    _spot(p, "seats", x + sx, z, 0.0)
        z += 1.7
    p.wall("vending", "w", -d / 4)
    p.wall("water_cooler", "w", d / 4)
    p.wall("corkboard", "s", w / 4)


def _f_hospital_lobby(p, w, d, rng):
    _use(p, "reception_desk", "plant", "waiting_seats", "wheelchair")
    got = p.free("reception_desk", (0.0, -d / 2 + 1.6), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.75, 3), 0.0]
    for k, (x, z) in enumerate(((-w / 2 + 0.6, d / 2 - 1.2), (w / 2 - 0.6, d / 2 - 1.2))):
        p.put("plant", (x, 0.0, z), 0.0, k=k)
    p.free("wheelchair", (w / 2 - 1.0, 0.0), -math.pi / 2)


def _f_hospital_hall(p, w, d, rng):
    """An extinguisher now and then along the corridor, a gurney or a wheelchair parked by the wall."""
    _use(p, "gurney", "wheelchair", "extinguisher", "corkboard")
    long_x = w >= d
    side = "n" if long_x else "w"
    length = w if long_x else d
    for k in range(int(length // 12)):
        at = -length / 2 + 6 + k * 12
        p.wall("extinguisher", side, at, k=k % 3)
        if rng.random() < 0.4:
            p.wall("gurney" if rng.random() < 0.5 else "wheelchair", "s" if long_x else "e", at + 3, k=k % 3)


# stations

def _f_apparatus_bay(p, w, d, rng):
    """Along the back and side walls: hose racks, turnout gear, breathing
    sets, a hose reel; the floor clear for the vehicles."""
    p.keep_out(-w / 2 + 0.9, -d / 2 + 1.0, w / 2 - 0.9, d / 2)      # where the vehicles stand
    _use(p, "hose_rack", "turnout_rack", "scba_rack", "extinguisher", "hose_reel")
    k = 0
    for t in range(int((w - 1.0) // 2.2)):
        name = ("hose_rack", "scba_rack", "turnout_rack")[t % 3]
        if p.wall(name, "n", -w / 2 + 1.4 + t * 2.2, k=k % 3):
            k += 1
    p.wall("extinguisher", "w", 0.0)


def _f_turnout_room(p, w, d, rng):
    _walls(p, "turnout_rack", ["n", "e"], w, d, step=2.0)
    _use(p, "locker_bench", "scba_rack")
    p.free("locker_bench", (0.0, d / 6), 0.0)
    p.wall("scba_rack", "s", w / 4)


def _f_supply_room(p, w, d, rng):
    _walls(p, "storage_rack", ["n", "e"], w, d, step=2.0)
    _use(p, "med_cart", "gurney")
    p.free("med_cart", (0.0, d / 6))
    p.free("gurney", (-w / 6, d / 4), math.pi / 2)


def _f_watch_office(p, w, d, rng):
    _use(p, "dispatch_desk", "filing_cabinet", "corkboard")
    got = p.wall("dispatch_desk", "n", 0.0)
    if got:
        (x, _, z), turn = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z + 1.2, 3), round(turn + math.pi, 4)]
    p.wall("filing_cabinet", "e", 0.0)
    p.wall("corkboard", "w", 0.0)


def _f_station_lobby(p, w, d, rng):
    _use(p, "school_bench", "trophy_case", "plant")
    p.wall("trophy_case", "e", 0.0)
    got = p.wall("school_bench", "w", 0.0)
    if got:
        _spot(p, "seats", got[0][0], got[0][2], got[1])
    p.free("plant", (w / 2 - 0.6, -d / 2 + 0.6))


def _f_training_room(p, w, d, rng):
    _use(p, "white_board", "teacher_desk")
    p.wall("white_board", "n", 0.0)
    p.free("teacher_desk", (w / 4, -d / 2 + 1.6), math.pi)
    SC._desks(p, w, d)


def _f_bunk_room(p, w, d, rng):
    _use(p, "bunk_bed", "lockers")
    n = 0
    for t in range(max(1, int((w - 0.4) // 1.5))):
        got = p.wall("bunk_bed", "n", -w / 2 + 0.9 + t * 1.5, k=n % 3)
        if got:
            n += 1
            (x, _, z), turn = got
            for y in (0.55, 1.55):
                p.spots["beds"].append([round(x, 3), y, round(z + 1.0, 3), round(turn, 4)])
    _walls(p, "lockers", ["s"], w, d, step=1.7)


def _f_fitness_room(p, w, d, rng):
    _use(p, "weight_bench", "treadmill", "gym_mats", "mirror_wall")
    p.free("weight_bench", (-w / 4, 0.0))
    for k in range(2):
        p.free("treadmill", (w / 4 + (k - 0.5) * 1.2, -d / 6), 0.0, k=k)
    p.free("gym_mats", (0.0, d / 4))


def _f_crew_room(p, w, d, rng):
    _f_day_room(p, w, d, rng)
    _use(p, "kitchen_run")
    p.wall("kitchen_run", "e", 0.0)


def _f_decon_room(p, w, d, rng):
    _use(p, "shower", "basin", "locker_bench")
    p.wall("shower", "n", 0.0)
    p.wall("basin", "e", d / 4)
    p.free("locker_bench", (0.0, d / 4), math.pi / 2)


def _f_hose_store(p, w, d, rng):
    _walls(p, "hose_rack", ["n", "e", "w"], w, d, step=2.0)
    _use(p, "hose_reel")
    p.free("hose_reel", (0.0, d / 4))


# police

def _f_police_lobby(p, w, d, rng):
    """The front counter across the room, seats along a wall, the badge."""
    _use(p, "front_counter", "holding_bench", "corkboard", "plant")
    got = p.free("front_counter", (0.0, -d / 2 + 1.4), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.8, 3), 0.0]
    got = p.wall("holding_bench", "w", d / 6)
    if got:
        _spot(p, "seats", got[0][0], got[0][2], got[1])
    p.wall("corkboard", "e", d / 6)
    p.free("plant", (w / 2 - 0.6, d / 2 - 0.6))


def _f_holding_cell(p, w, d, rng):
    _use(p, "cell_bunk", "cell_toilet")
    got = p.wall("cell_bunk", "n", 0.0)
    if got:
        (x, _, z), turn = got
        p.spots["beds"].append([round(x, 3), 0.56, round(z + 0.38, 3), round(turn, 4)])
    p.wall("cell_toilet", "e", 0.3)


def _f_booking(p, w, d, rng):
    _use(p, "height_wall", "front_counter", "holding_bench", "filing_cabinet")
    p.wall("height_wall", "n", -w / 4)
    p.free("front_counter", (w / 6, d / 6), math.pi / 2)
    p.wall("holding_bench", "w", d / 4)
    p.wall("filing_cabinet", "e", -d / 3)


def _f_interview_room(p, w, d, rng):
    _use(p, "interview_table", "mirror_wall")
    p.free("interview_table", (0.0, 0.0), 0.0)
    for k, (x, z) in enumerate(((-0.35, 0.65), (0.35, 0.65), (0.0, -0.65))):
        _spot(p, "seats", x, z, 0.0 if z < 0 else math.pi)
    p.wall("mirror_wall", "e", 0.0)


def _f_evidence_room(p, w, d, rng):
    _walls(p, "evidence_shelf", ["n", "e", "w"], w, d, step=2.0)


def _f_duty_office(p, w, d, rng):
    _use(p, "duty_desk", "filing_cabinet", "corkboard", "copier")
    got = p.wall("duty_desk", "n", 0.0)
    if got:
        (x, _, z), turn = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z + 1.05, 3), round(turn + math.pi, 4)]
    _walls(p, "filing_cabinet", ["e"], w, d, step=0.6)
    p.wall("corkboard", "w", 0.0)
    p.free("copier", (-w / 3, d / 3))


def _f_records(p, w, d, rng):
    _walls(p, "filing_cabinet", ["n", "e", "w"], w, d, step=0.6)
    _use(p, "desk", "office_chair")
    got = p.free("desk", (0.0, d / 6), math.pi)
    _seat_at(p, got, 0.7)


def _f_briefing_room(p, w, d, rng):
    _use(p, "white_board", "corkboard", "teacher_desk")
    p.wall("white_board", "n", 0.0)
    p.wall("corkboard", "e", 0.0)
    SC._desks(p, w, d)


FILLS = dict(SC.FILLS, emergency=_f_emergency, resus=_f_resus, triage=_f_triage, exam_room=_f_exam_room,
             consult=_f_consult, treatment=_f_treatment, imaging=_f_imaging, lab=_f_lab, pharmacy=_f_pharmacy,
             ward=_f_ward, single_room=_f_single_room, icu=_f_icu, recovery=_f_recovery,
             operating_theatre=_f_theatre, nurse_station=_f_nurse_station, sterile_store=_f_sterile_store,
             day_room=_f_day_room, waiting_room=_f_waiting_room, hospital_lobby=_f_hospital_lobby,
             hospital_hall=_f_hospital_hall, staff_room=SC._f_staff_room, washroom=M._f_toilets,
             apparatus_bay=_f_apparatus_bay, turnout_room=_f_turnout_room, supply_room=_f_supply_room,
             watch_office=_f_watch_office, station_lobby=_f_station_lobby, training_room=_f_training_room,
             bunk_room=_f_bunk_room, fitness_room=_f_fitness_room, crew_room=_f_crew_room,
             decon_room=_f_decon_room, hose_store=_f_hose_store, workshop=SC._f_workshop, kitchen=SC._f_kitchen,
             office=M._f_private_office, captain_office=M._f_private_office, chief_office=M._f_private_office,
             police_lobby=_f_police_lobby, holding_cell=_f_holding_cell, booking=_f_booking,
             interview_room=_f_interview_room, evidence_room=_f_evidence_room, duty_office=_f_duty_office,
             records=_f_records, squad_room=M._f_open_office, briefing_room=_f_briefing_room,
             break_room=M._f_break_room, locker_room=SC._f_locker_room, storeroom=SC._f_storeroom,
             utility=SC._f_storeroom)


def _ruined(fill, decay):
    """A room's fill gone to ruin: thinned out, then debris, fallen ceiling
    tiles, overturned gurneys, puddles and weeds."""
    def run(p, w, d, rng):
        if fill is not None and rng.random() > decay * 0.6:
            fill(p, w, d, rng)
        names = ["debris", "fallen_tiles", "fallen_tiles", "puddle", "weeds", "overturned_gurney"]
        _use(p, *set(names))
        for k in range(int(round(decay * (1 + w * d / 25)))):
            p.free(rng.choice(names), (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)),
                   rng.uniform(0, math.pi), k=k % 3)
    return run


# --------------------------------------------------------------------------- styles

PAINTS = ["paint_cream", "paint_sage", "paint_slate", "drywall", "clinic"]
SERVICE = {"stairwell": "block", "lift": "block", "utility": "block", "storeroom": "block", "washroom": "bath_tile",
           "kitchen": "kitchen_tile", "operating_theatre": "theatre", "sterile_store": "theatre", "resus": "theatre",
           "imaging": "paint_slate", "holding_cell": "cell", "cell_corridor": "cell", "sally_port": "bay",
           "apparatus_bay": "bay", "decon_room": "bath_tile", "hose_store": "block", "evidence_room": "block",
           "interview_room": "paint_slate", "pole_hole": "block", "locker_room": "wall_tile"}
FLOORS = {"default": "hospital_floor", "stairwell": "concrete", "utility": "concrete", "storeroom": "concrete",
          "washroom": "floor_tile", "kitchen": "kitchen_tile", "hospital_lobby": "terrazzo",
          "waiting_room": "hospital_floor", "day_room": "carpet_tile", "staff_room": "carpet_grey",
          "apparatus_bay": "apparatus_floor", "sally_port": "concrete", "turnout_room": "apparatus_floor",
          "hose_store": "concrete", "workshop": "concrete", "decon_room": "floor_tile", "holding_cell": "concrete",
          "cell_corridor": "concrete", "evidence_room": "concrete", "bunk_room": "carpet_tile",
          "fitness_room": "rubber", "office": "carpet_grey", "captain_office": "carpet_grey",
          "chief_office": "carpet_grey", "squad_room": "carpet_tile", "briefing_room": "carpet_tile",
          "training_room": "carpet_tile", "break_room": "laminate", "crew_room": "laminate",
          "station_hall": "tile_dark", "station_lobby": "terrazzo", "police_lobby": "terrazzo",
          "watch_office": "tile_dark", "duty_office": "carpet_grey", "records": "carpet_grey",
          "locker_room": "floor_tile", "supply_room": "tile_dark", "pole_hole": "concrete"}


def style_for(kind="hospital", variant="community", seed=0, decay=None):
    """The walkable builder's style for a hospital or a station: painted and
    clinical white walls, tiled theatres, block stairs and stores, concrete
    bays and cells; vinyl in the hospital, epoxy in the bays; grime, dead
    lights and broken glass when it has run down."""
    rng = H.rng_for(f"{kind}-style", variant, seed)
    prog = CP.HOSPITALS[variant] if kind == "hospital" else CP.STATIONS[variant]
    decay = prog["decay"] if decay is None or decay < 0 else decay
    dead = decay >= 0.5
    inner_by = dict(SERVICE)
    for k in sorted(set(CP.WIDTHS) | set(FILLS)):
        if k not in inner_by:
            inner_by[k] = "clinic" if kind == "hospital" and rng.random() < 0.5 else rng.pick(PAINTS)
    inner_by["hospital_hall"] = rng.pick(["clinic", "paint_sage", "paint_cream"])
    inner_by["station_hall"] = rng.pick(["hall", "block", "paint_cream"])
    if dead:
        inner_by = {k: ("grime" if v not in ("bath_tile", "kitchen_tile") else v) for k, v in inner_by.items()}
    floor = dict(FLOORS)
    if kind != "hospital":
        floor["default"] = "tile_dark"
    if dead:
        floor = {k: ("dirty_floor" if v not in ("concrete", "apparatus_floor") else v) for k, v in floor.items()}
    lamp = "dead_panel" if dead else "light_panel"
    st = dict(M.BASE)
    st.update(
        layout=LAYOUT, wall_fn=emergency_wall, faces=FACES, fills=dict(FILLS), inner="drywall", inner_by=inner_by,
        floor=floor, frame="gunmetal", foundation="concrete", slab_edge="concrete", rail="steel", rail_top="steel",
        tread="concrete", post="concrete", lamp=lamp, ceiling_mat="stained_ceiling" if dead else "ceiling_tile",
        ceiling_by={"stairwell": "concrete", "utility": "concrete", "storeroom": "concrete",
                    "apparatus_bay": "concrete", "sally_port": "concrete", "holding_cell": "concrete"},
        light="panels", light_by={"stairwell": None, "lift": None, "utility": None, "pole_hole": None,
                                  "hospital_hall": "strips", "station_hall": "strips"},
        shade="white_paint", glass="broken_glass" if dead else "glass", lift_wall="steel", lift_floor="tile_dark",
        lift_back="mirror", lift_panel="lift_panel", two_faced=True, open_posts=False)
    if dead:
        st["fills"] = {k: _ruined(v, decay) for k, v in st["fills"].items()}
    elif decay > 0:
        st["fills"] = {k: (_ruined(v, decay) if H.rng_for("emergency-decay", k, seed).random() < decay else v)
                       for k, v in st["fills"].items()}
    if kind == "hospital":
        outer = rng.pick(["render", "brick_buff", "cladding"])
    elif prog["service"] == "police":
        outer = rng.pick(["brick", "render", "cladding"])
    else:
        outer = rng.pick(["brick", "brick_buff"])
    if dead and rng.random() < 0.6:
        outer = "graffiti"
    st["outer"] = [[outer] for _ in range(len(prog["heights"]) if kind != "hospital" else len(prog["floors"]))]
    st["decay"] = decay
    return st


# --------------------------------------------------------------------------- outside

@functools.lru_cache(maxsize=8)
def hospital_plan(variant="community", seed=0, decay=-1.0):
    return CP.generate_hospital(variant, seed, decay)


@functools.lru_cache(maxsize=8)
def station_plan(variant="fire_station", seed=0, decay=-1.0):
    return CP.generate_station(variant, seed, decay)


def _canopy(m, name, x, z, g, width, depth, band, sign="hospital_sign", facing=(0.0, 1.0)):
    """A flat canopy on two posts out from the wall at (x, z) toward `facing`,
    a name board along its front edge (band of `sign`)."""
    fx, fz = facing
    rx, rz = fz, -fx                                     # along the wall (to the right, seen from outside)
    c = Mesh()
    cx, cz = x + fx * depth / 2, z + fz * depth / 2
    turn = math.atan2(fx, fz)
    c.merge(box(width, 0.3, depth, {"top": "roof_metal", "default": "panel_dark"}).transformed(
        compose(translate(cx, g - 0.9, cz), rot_y(turn))))
    for s in (-1, 1):
        along = s * (width / 2 - 0.3)
        px, pz = x + fx * (depth - 0.2) + rx * along, z + fz * (depth - 0.2) + rz * along
        c.merge(box(0.3, g - 1.05, 0.3, "concrete", center=(px, (g - 1.05) / 2, pz)))
        asm.box_collider(m, name, (px - 0.15, 0.0, pz - 0.15), (px + 0.15, g - 1.05, pz + 0.15))
    fxp, fzp = x + fx * (depth + 0.01), z + fz * (depth + 0.01)
    c.merge(box(width - 0.4, 1.1, 0.16, "panel_dark").transformed(compose(translate(fxp - fx * 0.09, g - 0.2,
                                                                                   fzp - fz * 0.09), rot_y(turn))))
    decal(c, (fxp, g - 0.2, fzp), (fz, 0.0, -fx), width - 0.6, 1.0, sign, BANDS[band])
    m.add(name, c)


def _helipad(m, p):
    """A helipad on the roof's east end: the pad, its lights, a rail round it."""
    top = len(p.floors) - 1
    y = p.floors[top]["y"] + p.floors[top]["height"] + 0.15
    x0, z0, x1, z1 = p.extent
    cx, cz = x1 - 10.0, (z0 + z1) / 2
    pad = Mesh()
    pad.merge(box(16.0, 0.3, 16.0, {"default": "concrete", "top": "asphalt"}, center=(cx, y + 0.15, cz)))
    decal(pad, (cx, y + 0.31, cz), (1.0, 0.0, 0.0), 12.0, 12.0, "helipad", up=(0.0, 0.0, -1.0))
    for k in range(12):
        a = k * math.pi / 6
        pad.merge(box(0.2, 0.12, 0.2, "lamp_green" if k % 2 else "lamp_white",
                      center=(cx + 7.3 * math.cos(a), y + 0.36, cz + 7.3 * math.sin(a))))
    m.add("helipad", pad)
    asm.box_collider(m, "helipad", (cx - 8.0, y, cz - 8.0), (cx + 8.0, y + 0.3, cz + 8.0))
    return [round(cx, 3), round(y + 0.3, 3), round(cz, 3)]


def _parking(g, x0, x1, z, depth, bays_every=2.6):
    g.merge(box(x1 - x0, 0.1, depth, "asphalt", center=((x0 + x1) / 2, -0.06, z + depth / 2)))
    for k in range(int((x1 - x0) // bays_every) + 1):
        g.merge(box(0.1, 0.012, 5.0, "road_white", center=(x0 + k * bays_every, 0.0, z + depth - 3.0)))


def _hospital_grounds(m, p, st, rng, variant, dead):
    """In front: a drop-off by the doors, a car park; at the west end, the
    ambulance bay under its canopy with ambulances parked; a lawn behind."""
    x0, z0, x1, z1 = p.extent
    g = Mesh()
    g.merge(box(x1 - x0 + 16.0, 0.1, 4.0, "paving", center=((x0 + x1) / 2, -0.06, z1 + T + 2.0)))
    _parking(g, x0 - 8.0, x1 + 8.0, z1 + T + 4.0, 20.0)
    g.merge(box(x1 - x0 + 16.0, 0.1, 20.0, "lawn", center=((x0 + x1) / 2, -0.06, z0 - T - 10.0)))
    vehicles = []
    if p.meta["er"] is not None:
        g.merge(box(16.0, 0.1, z1 - z0 + 2 * T, "asphalt", center=(x0 - T - 8.0, -0.06, (z0 + z1) / 2)))
        for k in range(3):
            g.merge(box(4.0, 0.012, 0.12, "road_yellow", center=(x0 - T - 8.0, 0.0, z0 + 4.0 + k * 4.0)))
        n = 1 if dead else 2
        for k in range(n):
            v = car("ambulance", rng.randrange(1000))
            name = f"ambulance_{k + 1}"
            asm.place(m, v, (x0 - T - 6.0 - k * 4.0, 0.0, (z0 + z1) / 2 + 3.0), math.pi / 2, name)
            vehicles.append([name, "ambulance"])
        asm.box_collider(m, "grounds", (x0 - T - 16.0, -0.11, z0 - T), (x0 - T, -0.01, z1 + T))
    for k in range(int((x1 - x0) // 20) * (0 if dead else 1)):
        v = car(rng.pick(["sedan", "hatchback", "van", "sedan"]), rng.randrange(1000))
        asm.place(m, v, (x0 + 4.0 + k * 20 + rng.uniform(0, 4), 0.0, z1 + T + 21.0), math.pi, f"car_{k + 1}")
    for k in range(int((x1 - x0) // 3) if dead else 0):
        g.merge(box(rng.uniform(0.4, 1.6), 0.02, rng.uniform(0.3, 1.0), "moss",
                    center=(rng.uniform(x0, x1), -0.005, rng.uniform(z1 + 5, z1 + 22))))
    m.add("grounds", g)
    asm.box_collider(m, "grounds", (x0 - 8.0, -0.11, z1 + T), (x1 + 8.0, -0.01, z1 + T + 24.0))
    asm.box_collider(m, "grounds", (x0 - 8.0, -0.11, z0 - T - 20.0), (x1 + 8.0, -0.01, z0 - T))
    lamp = "dead_lamp_post" if dead else "lamp_post"
    for k in range(max(2, int((x1 - x0) // 20))):
        asm.place(m, piece(lamp), (x0 + 8 + k * 20, 0.0, z1 + T + 14.0), 0.0, f"lamp_{k + 1}")
    asm.place(m, piece("flagpole"), (x1 - 4.0, 0.0, z1 + T + 2.0), 0.0, "flagpole")
    return vehicles


SERVICE_VEHICLES = {"fire_volunteer": ["fire_engine", "fire_engine"],
                    "fire_station": ["fire_engine", "ladder_truck", "fire_engine"],
                    "fire_hq": ["fire_engine", "ladder_truck", "fire_engine", "ambulance"],
                    "ambulance_station": ["ambulance", "ambulance"],
                    "police_post": [], "police_station": ["police_van"]}


def _bay_fronts(m, p, st, meta, dead):
    """The bays' fronts: piers between the openings, a lintel over them, each
    door rolled up under the lintel (a part, bay_door_<k>; closed by the
    "close" clip, see station_clips); on a drive-through station the back
    too."""
    g = p.floors[0]["height"]
    open_h = min(4.2, g - 0.5)
    x0, z0, x1, z1 = p.extent
    face = st["outer"][0][0] if st["outer"][0][0] in FACES else "brick"
    fronts = [(z1, 1.0)] + ([(z0, -1.0)] if meta.get("through") else [])
    out = []
    for zf, s in fronts:
        mesh = Mesh()
        for k, (i0, i1) in enumerate(meta["bays"]):
            bx0, bx1 = p.x(i0) - C / 2, p.x(i1 - 1) + C / 2
            mesh.merge(box(bx1 - bx0, g - open_h, T, FACES.get(face, face),
                           center=((bx0 + bx1) / 2, open_h + (g - open_h) / 2, zf + s * T / 2)))
            for xp in (bx0, bx1):
                if k and xp == bx0 and abs(bx0 - (p.x(meta["bays"][k - 1][1] - 1) + C / 2)) < 1e-6:
                    continue  # the pier between two bays is already up
                mesh.merge(box(0.6, open_h, T, FACES.get(face, face), center=(xp, open_h / 2, zf + s * T / 2)))
                asm.box_collider(m, "bay_fronts", (xp - 0.3, 0.0, min(zf, zf + s * T)), (xp + 0.3, open_h,
                                                                                           max(zf, zf + s * T)))
            door = Mesh()
            w = bx1 - bx0 - 0.6
            shut = dead and k == 0
            dh = open_h if shut else 0.6
            door.merge(box(w, dh, 0.06, {"default": "bay_door"}, center=(0.0, -dh / 2, 0.0)))
            name = f"bay_door_{len(out) + 1}"
            m.add(name, door, ((bx0 + bx1) / 2, open_h, zf - s * 0.1))
            out.append(name)
        m.add(f"bay_front_{'s' if s > 0 else 'n'}", mesh)
    return out


def _station_grounds(m, p, st, rng, variant, dead):
    """The apron in front of the bays and the lot by the lobby; the
    vehicles parked in the bays (or the sally port), police cars out front;
    the flag."""
    x0, z0, x1, z1 = p.extent
    meta = p.meta
    g = Mesh()
    g.merge(box(x1 - x0 + 16.0, 0.1, 16.0, "concrete", center=((x0 + x1) / 2, -0.06, z1 + T + 8.0)))
    if meta.get("through"):
        g.merge(box(x1 - x0 + 16.0, 0.1, 12.0, "concrete", center=((x0 + x1) / 2, -0.06, z0 - T - 6.0)))
        asm.box_collider(m, "grounds", (x0 - 8.0, -0.11, z0 - T - 12.0), (x1 + 8.0, -0.01, z0 - T))
    for i0, i1 in meta["bays"]:
        g.merge(box(0.15, 0.012, 12.0, "road_yellow", center=(p.x(i1 - 1) + C / 2, 0.0, z1 + T + 7.0)))
    m.add("grounds", g)
    asm.box_collider(m, "grounds", (x0 - 8.0, -0.11, z1 + T), (x1 + 8.0, -0.01, z1 + T + 16.0))
    vehicles = []
    want = list(SERVICE_VEHICLES[variant])
    if dead:
        want = want[:1]
    for k, (i0, i1) in enumerate(meta["bays"]):
        if k >= len(want):
            break
        v = want[k]
        cx = (p.x(i0) + p.x(i1 - 1)) / 2
        length = {"fire_engine": 8.6, "ladder_truck": 10.8, "ambulance": 6.2, "police_van": 5.2}[v]
        cz = z1 - length / 2 - 1.2
        name = f"{v}_{k + 1}"
        asm.place(m, car(v, rng.randrange(1000)), (cx, 0.0, cz), 0.0, name)
        vehicles.append([name, v])
    if meta["service"] == "police" and not dead:
        for k in range(3 if variant == "police_station" else 2):
            name = f"police_car_{k + 1}"
            asm.place(m, car("police_car", rng.randrange(1000)), (x1 - 4.0 - k * 3.0, 0.0, z1 + T + 8.0), 0.0, name)
            vehicles.append([name, "police_car"])
    asm.place(m, piece("flagpole"), (x1 + 2.0, 0.0, z1 + T + 2.0), 0.0, "flagpole")
    asm.place(m, piece("dead_lamp_post" if dead else "lamp_post"), (x0 - 2.0, 0.0, z1 + T + 6.0), 0.0, "lamp_1")
    return vehicles


# --------------------------------------------------------------------------- the buildings

def hospital(variant="community", seed=0, decay=-1.0, furnished=True, outside=True):
    """A walkable hospital (see the module docstring)."""
    p = hospital_plan(variant, seed, decay)
    st = style_for("hospital", variant, seed, p.meta["decay"])
    dead = p.meta["decay"] >= 0.5
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_hospital_{variant}_{seed}")
    rng = H.rng_for("hospital-outside", variant, seed)
    SC._roof(m, p, st, rng)
    g = p.floors[0]["height"]
    door = p.doors[0]
    ex, _, ez = p.edge(0, tuple(door["cell"]), door["side"])
    band = {"clinic": 0, "community": 1, "general": 2}[CP.HOSPITALS[variant]["kind"]]
    _canopy(m, "canopy", ex + 1.0, ez, g, 9.0, 4.0, band)
    helipad = None
    vehicles = []
    if p.meta["er"] is not None:
        x0, z0, x1, z1 = p.extent
        _canopy(m, "er_canopy", x0 - T, p.z(CP.D + 2) + C / 2, g, 10.0, 8.0, 3, facing=(-1.0, 0.0))
    if variant == "general":
        helipad = _helipad(m, p)
    if outside:
        vehicles = _hospital_grounds(m, p, st, rng, variant, dead)
    W._to_layout(m, LAYOUT)
    m.meta["variant"] = variant
    m.meta["hospital"] = dict(p.meta, helipad=helipad, vehicles=vehicles)
    return m


def station(variant="fire_station", seed=0, decay=-1.0, furnished=True, outside=True):
    """A walkable fire, ambulance or police station (see the module docstring)."""
    p = station_plan(variant, seed, decay)
    st = style_for("station", variant, seed, p.meta["decay"])
    dead = p.meta["decay"] >= 0.5
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_station_{variant}_{seed}")
    rng = H.rng_for("station-outside", variant, seed)
    SC._roof(m, p, st, rng)
    g = p.floors[0]["height"]
    service = p.meta["service"]
    doors = []
    if p.meta["bays"]:
        doors = _bay_fronts(m, p, st, p.meta, dead)
    door = p.doors[0]
    ex, _, ez = p.edge(0, tuple(door["cell"]), door["side"])
    band = {"fire": 3 if variant == "fire_hq" else 0, "ambulance": 1, "police": 2}[service]
    _canopy(m, "canopy", ex + (1.0 if service == "police" else 0.0), ez, min(g, 4.2), 6.0, 2.5, band,
            sign="station_sign")
    pole = None
    if p.meta.get("pole"):
        i, j = p.meta["pole"]
        pole = [round(p.x(i), 3), 0.0, round(p.z(j), 3)]
        h = sum(fl["height"] for fl in p.floors)
        asm.place(m, fire_pole(h - 0.05), tuple(pole), 0.0, "fire_pole")
    vehicles = []
    if outside:
        vehicles = _station_grounds(m, p, st, rng, variant, dead)
    W._to_layout(m, LAYOUT)
    m.meta["variant"] = variant
    m.meta["station"] = dict(p.meta, vehicles=vehicles, bay_doors=doors, pole_at=pole)
    return m


def furniture(variant="hospital_bed", seed=0):
    m = FURNITURE[variant]()
    m.name = f"emergency_{variant}_{seed}"
    return m


def _clips(builder):
    def run(variant, seed, **params):
        from .dungeon import _joint_frames
        return _joint_frames(builder(variant, seed, **params))
    return run


_PARAMS = {"decay": Param(-1.0, -1.0, 1.0, "how run down (0 to 1; -1: the variant's own)"),
           "furnished": Param(True, doc="put the furniture in"),
           "outside": Param(True, doc="the car park, the apron, the vehicles, the flag")}
register("walkable", "hospital", hospital, CP.HOSPITAL_KINDS,
         ("walkable", "building", "modern", "hospital", "emergency", "interior"), LAYOUT, clips=_clips(hospital),
         params=dict(_PARAMS))
register("walkable", "station", station, CP.STATION_KINDS,
         ("walkable", "building", "modern", "station", "emergency", "interior"), LAYOUT, clips=_clips(station),
         params=dict(_PARAMS))
register("emergency", "furniture", furniture, PIECES, ("furniture", "modern", "emergency", "interior"), LAYOUT)
