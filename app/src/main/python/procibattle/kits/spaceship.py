"""Spaceships you can walk through, from the plans of procibattle.shipplan
(atlas "ship"), standing on their landing gear.

  walkable/spaceship  shuttle: one deck (the engine bay, the airlock, a
             cabin of passenger seats, the cockpit), stub wings, a fin;
             freighter: a cargo bay aft with a ramp down from the stern,
             engineering, stores and the airlock; up the stairs a lounge, life
             support, crew cabins down a corridor, the mess, the medbay and the
             bridge; engine pods on pylons; corvette: three decks (the reactor,
             a hangar, the armory; barracks, the mess and the medbay; officers'
             cabins, the combat information centre, the bridge), turrets,
             fins; explorer: engineering, a cryo bay, labs; an observation
             lounge, crew cabins, a galley, the bridge, a sensor dish;
             derelict: the freighter adrift for years (dead lights, rust,
             grime, debris, the hull holed, the engines cold);
             superfreighter: a trader's mobile base, three decks (a landing
             bay with pads for the small ships that dock aboard, opening on a
             ramp at the stern, a drone bay of cradles, holds, engineering
             and the reactor; holds, stores, crew cabins, the mess, the
             medbay, an armory, the galley; life support, a lounge, officers'
             cabins, the combat information centre, an observation deck and
             the bridge), eight turrets on the spine and the belly.
  spaceship/furniture  each piece on its own (pilot_seat, flight_console,
             holo_table, cryo_pod, bunk_pod, reactor_core, drone_cradle,
             landing_pad, ...).
  spaceship/craft  small craft not walked through: fighter, interceptor,
             pod, drone.

y = 0 is the lowest deck; the ground under the gear is
meta["spaceship"]["ground"]; the bow is toward +z:

    m = registry.build("walkable/spaceship", "freighter", 1)
    m.meta["spaceship"]["ground"]     # where the landing gear stands
    m.meta["spots"]["entrance"]       # the foot of the ramp or the airlock steps
    walkable.cutaway(m, 0)            # the lower deck, the decks above taken off

Registry marks and codes on the hull are invented (shiptex.py).
"""

import functools
import math

from .. import assembly as asm
from .. import plan as P
from .. import shipplan as SP
from ..mesh import Mesh, _clip, box, compose, cylinder, rot_x, rot_y, rot_z, translate, uv_density, wing
from ..registry import Param, register
from . import houses as H
from . import interiors as I
from . import modern as M
from . import ship as S
from . import walkable as W

LAYOUT = "ship"
C = P.C
T = I.THICK
_one = S._one


# --------------------------------------------------------------------------- furniture

def pilot_seat():
    """A pilot's seat on a pedestal, a headrest, armrest controls."""
    m = Mesh()
    m.merge(cylinder(0.12, 0.12, 0.4, "gunmetal", 8, "y", (0.0, 0.2, 0.0)))
    m.merge(box(0.62, 0.14, 0.62, "leather_dark", center=(0.0, 0.5, 0.0)))
    m.merge(box(0.62, 0.9, 0.14, "leather_dark", center=(0.0, 1.0, -0.3)))
    m.merge(box(0.36, 0.22, 0.12, "leather_dark", center=(0.0, 1.55, -0.3)))
    for x in (-0.36, 0.36):
        m.merge(box(0.1, 0.12, 0.5, "gunmetal", center=(x, 0.72, 0.0)))
        m.merge(box(0.08, 0.14, 0.08, "paint_red" if x > 0 else "gunmetal", center=(x, 0.84, 0.18)))
    return m


def flight_console():
    """The flight console (wall piece): a sloped desk of screens, the star chart."""
    m = Mesh()
    m.merge(box(2.6, 0.9, 0.9, {"top": "space_console", "default": "hull_plate_dark"}, center=(0.0, 0.45, 0.45)))
    for x, mat in ((-0.85, "space_console"), (0.0, "star_chart"), (0.85, "radar_screen")):
        m.merge(box(0.75, 0.5, 0.05, {"front": mat, "default": "gunmetal"}).transformed(
            compose(translate(x, 1.2, 0.2), rot_x(-0.35))))
    m.merge(box(0.1, 0.25, 0.1, "chrome", center=(-0.25, 1.0, 0.7)))
    m.merge(box(0.1, 0.25, 0.1, "chrome", center=(0.25, 1.0, 0.7)))
    return m


def holo_table():
    """A round table projecting a map of the stars."""
    m = Mesh()
    m.merge(cylinder(0.8, 0.7, 0.9, "hull_plate_dark", 12, "y", (0.0, 0.45, 0.0)))
    m.merge(cylinder(0.75, 0.75, 0.04, "holo", 12, "y", (0.0, 0.92, 0.0)))
    m.merge(cylinder(0.5, 0.05, 0.7, "holo", 8, "y", (0.0, 1.3, 0.0)))
    return m


def cryo_pod():
    """A cryo pod standing against a wall, frosted glass, lights."""
    m = Mesh()
    m.merge(box(1.0, 2.1, 0.9, {"front": "cryo_glass", "default": "hull_plate"}, center=(0.0, 1.05, 0.45)))
    m.merge(box(1.1, 0.2, 1.0, "hull_plate_dark", center=(0.0, 0.1, 0.5)))
    m.merge(box(1.1, 0.2, 1.0, "hull_plate_dark", center=(0.0, 2.15, 0.5)))
    m.merge(box(0.3, 0.06, 0.02, "lamp_green", center=(0.0, 1.95, 0.91)))
    return m


def bunk_pod():
    """Two bunks recessed into the wall, each a capsule with a light."""
    m = Mesh()
    m.merge(box(2.1, 2.2, 1.0, {"front": "hull_plate_dark", "default": "hull_plate"}, center=(0.0, 1.1, 0.5)))
    for y in (0.35, 1.3):
        m.merge(box(1.9, 0.7, 0.04, "gunmetal", center=(0.0, y + 0.35, 1.0)))
        m.merge(box(1.85, 0.16, 0.85, "linen", center=(0.0, y + 0.1, 0.55)))
        m.merge(box(0.4, 0.12, 0.7, "fabric_grey", center=(-0.7, y + 0.24, 0.55)))
        m.merge(box(0.6, 0.04, 0.04, "light_panel", center=(0.0, y + 0.62, 0.95)))
    for y in (0.3, 1.25):
        m.merge(box(2.0, 0.1, 0.08, "hull_plate_dark", center=(0.0, y, 1.0)))
    return m


def reactor_core():
    """A reactor: a glowing core in a cage of coolant pipes on a plinth."""
    m = Mesh()
    m.merge(cylinder(1.5, 1.5, 0.4, "hazard", 12, "y", (0.0, 0.2, 0.0)))
    m.merge(cylinder(0.8, 0.8, 2.4, "reactor_glow", 12, "y", (0.0, 1.6, 0.0)))
    m.merge(cylinder(1.1, 1.1, 0.3, "gunmetal", 12, "y", (0.0, 2.9, 0.0)))
    for k in range(6):
        a = k * math.pi / 3
        m.merge(cylinder(0.1, 0.1, 2.6, "pipe_run", 6, "y", (math.cos(a) * 1.05, 1.6, math.sin(a) * 1.05)))
    return m


def fuel_tank():
    m = Mesh()
    m.merge(cylinder(0.7, 0.7, 2.4, "hull_plate", 10, "y", (0.0, 1.2, 0.0)))
    m.merge(cylinder(0.72, 0.72, 0.2, "hazard", 10, "y", (0.0, 1.9, 0.0)))
    m.merge(cylinder(0.08, 0.08, 1.0, "pipe_run", 6, "x", (0.6, 0.4, 0.0)))
    return m


def space_crate():
    m = Mesh()
    m.merge(box(1.2, 1.0, 1.2, {"default": "hull_plate_dark", "top": "hull_plate"}, center=(0.0, 0.5, 0.0)))
    for y in (0.15, 0.85):
        m.merge(box(1.24, 0.08, 1.24, "hazard", center=(0.0, y, 0.0)))
    return m


def med_pod():
    """A medical pod: a padded bed under a glass lid, a scanner arm."""
    m = Mesh()
    m.merge(box(0.9, 0.7, 2.1, "hull_plate", center=(0.0, 0.35, 0.0)))
    m.merge(box(0.8, 0.12, 1.9, "linen", center=(0.0, 0.76, 0.0)))
    m.merge(box(0.85, 0.35, 1.8, "cryo_glass", center=(0.0, 1.0, 0.0)))
    m.merge(box(0.1, 1.5, 0.1, "gunmetal", center=(0.5, 1.05, -0.95)))
    m.merge(box(0.7, 0.1, 0.3, "light_panel", center=(0.2, 1.75, -0.8)))
    return m


def lab_station():
    """A lab bench against a wall: sample racks, a scope, a screen."""
    m = Mesh()
    m.merge(box(2.0, 0.9, 0.8, {"top": "white_paint", "default": "hull_plate"}, center=(0.0, 0.45, 0.4)))
    m.merge(box(1.9, 0.8, 0.05, {"front": "space_console", "default": "gunmetal"}, center=(0.0, 1.55, 0.03)))
    m.merge(cylinder(0.08, 0.1, 0.45, "gunmetal", 8, "y", (0.5, 1.12, 0.4)))
    for k in range(5):
        m.merge(cylinder(0.04, 0.04, 0.18, "cryo_glass", 6, "y", (-0.7 + k * 0.1, 1.0, 0.5)))
    return m


def ops_console():
    """An operations console (wall piece): a desk and three screens."""
    m = Mesh()
    m.merge(box(1.8, 0.8, 0.8, {"top": "space_console", "default": "hull_plate_dark"}, center=(0.0, 0.4, 0.4)))
    for x in (-0.6, 0.0, 0.6):
        m.merge(box(0.55, 0.4, 0.04, {"front": "monitor", "default": "gunmetal"}, center=(x, 1.15, 0.12)))
    return m


def cargo_rack():
    """Steel racking (wall piece) of crates and canisters."""
    m = Mesh()
    for x in (-0.95, 0.95):
        m.merge(box(0.08, 2.4, 0.9, "hazard", center=(x, 1.2, 0.45)))
    for y in (0.1, 1.2, 2.3):
        m.merge(box(2.0, 0.06, 0.9, "grate_floor", center=(0.0, y, 0.45)))
    for x in (-0.5, 0.45):
        m.merge(box(0.8, 0.8, 0.7, "hull_plate_dark", center=(x, 0.53, 0.45)))
    m.merge(cylinder(0.25, 0.25, 0.7, "paint_orange", 8, "y", (-0.3, 1.6, 0.45)))
    m.merge(cylinder(0.25, 0.25, 0.7, "paint_orange", 8, "y", (0.3, 1.6, 0.45)))
    return m


def passenger_seat():
    """A row of two passenger seats with harnesses, toward +z."""
    m = Mesh()
    for x in (-0.33, 0.33):
        m.merge(box(0.58, 0.12, 0.55, "fabric_grey", center=(x, 0.5, 0.0)))
        m.merge(box(0.58, 0.8, 0.12, "fabric_grey", center=(x, 0.95, -0.27)))
        m.merge(box(0.06, 0.55, 0.02, "hazard", center=(x - 0.12, 1.0, -0.2)))
        m.merge(box(0.06, 0.55, 0.02, "hazard", center=(x + 0.12, 1.0, -0.2)))
    m.merge(box(1.2, 0.44, 0.4, "gunmetal", center=(0.0, 0.22, -0.05)))
    return m


def engine_unit():
    """A drive unit: a long housing, coils, a hot vent, conduits."""
    m = Mesh()
    m.merge(box(1.6, 1.8, 3.0, {"default": "hull_plate_dark", "top": "vent"}, center=(0.0, 0.9, 0.0)))
    for z in (-0.9, 0.0, 0.9):
        m.merge(cylinder(0.95, 0.95, 0.25, "brass", 12, "z", (0.0, 1.0, z)))
    m.merge(box(0.6, 0.3, 0.05, "engine_glow", center=(0.0, 1.2, 1.53)))
    m.merge(cylinder(0.1, 0.1, 3.0, "pipe_run", 6, "z", (0.9, 0.4, 0.0)))
    return m


def life_support_unit():
    """Air scrubbers and a water recycler (wall piece)."""
    m = Mesh()
    m.merge(box(2.0, 2.2, 0.8, {"front": "vent", "default": "hull_plate"}, center=(0.0, 1.1, 0.4)))
    m.merge(box(0.6, 0.3, 0.04, "space_console", center=(0.6, 1.5, 0.82)))
    m.merge(cylinder(0.08, 0.08, 2.2, "pipe_run", 6, "y", (-0.85, 1.1, 0.85)))
    return m


def galley_unit():
    """A ship's galley wall (wall piece): dispensers, a hob, a cooler."""
    m = Mesh()
    m.merge(box(2.4, 0.9, 0.7, {"top": "countertop", "default": "hull_plate"}, center=(0.0, 0.45, 0.35)))
    m.merge(box(2.4, 0.7, 0.4, {"front": "hull_plate_dark", "default": "hull_plate"}, center=(0.0, 1.85, 0.2)))
    m.merge(box(0.7, 0.35, 0.04, "space_console", center=(-0.7, 1.25, 0.05)))
    m.merge(box(0.6, 0.02, 0.5, "gunmetal", center=(0.6, 0.91, 0.35)))
    return m


def mess_bench():
    """A table bolted to the deck, a bench each side."""
    m = Mesh()
    m.merge(box(0.9, 0.05, 2.0, {"top": "hull_plate", "default": "gunmetal"}, center=(0.0, 0.74, 0.0)))
    m.merge(box(0.12, 0.72, 0.5, "gunmetal", center=(0.0, 0.36, 0.0)))
    for x in (-0.8, 0.8):
        m.merge(box(0.4, 0.06, 2.0, "fabric_grey", center=(x, 0.45, 0.0)))
        m.merge(box(0.1, 0.42, 0.3, "gunmetal", center=(x, 0.21, 0.0)))
    return m


def weapon_locker():
    """Rifles racked behind glass (wall piece)."""
    m = Mesh()
    m.merge(box(1.6, 2.0, 0.5, {"front": "hull_plate_dark", "default": "hull_plate"}, center=(0.0, 1.0, 0.25)))
    for k in range(6):
        m.merge(box(0.08, 1.0, 0.08, "carbon", center=(-0.6 + k * 0.24, 1.0, 0.42)))
    m.merge(box(1.5, 1.6, 0.02, "cryo_glass", center=(0.0, 1.0, 0.51)))
    return m


def suit_rack():
    """Pressure suits on a rack (wall piece), helmets above."""
    m = Mesh()
    m.merge(box(2.0, 0.06, 0.5, "gunmetal", center=(0.0, 2.0, 0.3)))
    for x in (-0.6, 0.0, 0.6):
        m.merge(box(0.5, 1.2, 0.3, "paint_orange", center=(x, 1.2, 0.3)))
        m.merge(cylinder(0.18, 0.18, 0.3, "cryo_glass", 8, "y", (x, 2.2, 0.3)))
    return m


def drone_cradle():
    """A combat drone docked in its cradle: a frame, charging arms, the drone on top."""
    m = Mesh()
    m.merge(box(1.6, 0.5, 1.6, "hull_plate_dark", center=(0.0, 0.25, 0.0)))
    m.merge(box(1.64, 0.06, 1.64, "hazard", center=(0.0, 0.52, 0.0)))
    for x in (-0.7, 0.7):
        m.merge(box(0.12, 1.3, 0.12, "gunmetal", center=(x, 1.1, -0.6)))
    m.merge(box(1.52, 0.12, 0.12, "gunmetal", center=(0.0, 1.75, -0.6)))
    m.merge(box(0.9, 0.3, 0.9, {"default": "hull_plate_dark", "top": "hull_plate"}, center=(0.0, 0.85, 0.0)))
    m.merge(box(0.26, 0.16, 0.26, "monitor", center=(0.0, 0.7, 0.32)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.merge(cylinder(0.32, 0.32, 0.04, "carbon", 10, "y", (sx * 0.62, 1.04, sz * 0.62)))
    m.merge(box(0.3, 0.5, 0.06, "light_panel", center=(0.0, 1.45, -0.58)))
    return m


def landing_pad():
    """A pad marked on the deck for a small ship to set down on: hazard edges, a ring, lights."""
    m = Mesh()
    m.merge(box(7.0, 0.04, 7.0, "tread_plate", center=(0.0, 0.02, 0.0)))
    for s in (-1, 1):
        m.merge(box(7.0, 0.05, 0.3, "hazard", center=(0.0, 0.03, s * 3.35)))
        m.merge(box(0.3, 0.05, 7.0, "hazard", center=(s * 3.35, 0.03, 0.0)))
        for t in (-1, 1):
            m.merge(box(0.2, 0.12, 0.2, "lamp_green", center=(s * 3.3, 0.08, t * 3.3)))
    m.merge(cylinder(2.2, 2.2, 0.05, "white_paint", 24, "y", (0.0, 0.03, 0.0)))
    m.merge(cylinder(1.9, 1.9, 0.06, "tread_plate", 24, "y", (0.0, 0.035, 0.0)))
    return m


FURNITURE = {f.__name__: f for f in (
    pilot_seat, flight_console, holo_table, cryo_pod, bunk_pod, reactor_core, fuel_tank, space_crate, med_pod,
    lab_station, ops_console, cargo_rack, passenger_seat, engine_unit, life_support_unit, galley_unit, mess_bench,
    weapon_locker, suit_rack, drone_cradle, landing_pad)}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    if name in FURNITURE:
        return _one(f"spaceship_{name}", FURNITURE[name]())
    return S._piece(name)


def piece(name):
    """A piece by name: this kit's (PIECES), the sea ships', or the emergency, school, mall or modern kit's."""
    return _piece(name)


# --------------------------------------------------------------------------- rooms

def _use(p, *names):
    for n in names:
        if n not in S.OLD and (n, 0) not in p.cache:
            p.register(n, _piece(n))


_spot, _seat_at = M._spot, M._seat_at


def _long(w, d):
    return d >= w


def _f_cockpit(p, w, d, rng):
    """The flight console across the far wall from the door, two pilots'
    seats before it."""
    _use(p, "flight_console", "pilot_seat")
    p.wall("flight_console", "n", 0.0)
    for k, x in enumerate((-0.7, 0.7) if w > 2.5 else (0.0,)):
        got = p.free("pilot_seat", (x, -d / 2 + 1.6), math.pi, k=k)
        if got:
            (sx, _, sz), t = got
            _spot(p, "seats", sx, sz, t)
    p.spots["keeper"] = [0.0, 0.0, round(-d / 2 + 1.6, 3), round(math.pi, 4)]


def _f_bridge(p, w, d, rng):
    _use(p, "flight_console", "pilot_seat", "holo_table", "ops_console")
    p.wall("flight_console", "n", 0.0)
    for k, x in enumerate((-0.9, 0.9)):
        p.free("pilot_seat", (x, -d / 2 + 1.6), math.pi, k=k)
    p.free("holo_table", (0.0, d / 6))
    for k, side in enumerate(("w", "e")):
        got = p.wall("ops_console", side, -d / 5, k=k)
        _seat_at(p, got, 0.7)
    p.spots["keeper"] = [0.0, 0.0, round(d / 6 - 1.2, 3), 0.0]


def _f_cic(p, w, d, rng):
    _use(p, "holo_table", "ops_console")
    p.free("holo_table", (0.0, 0.0))
    for k, side in enumerate(("n", "w", "e")):
        got = p.wall("ops_console", side, 0.0, k=k)
        _seat_at(p, got, 0.7)


def _f_cabin(p, w, d, rng):
    """Passenger seats in rows, facing the bow."""
    _use(p, "passenger_seat", "suit_rack")
    rows = int((d - 1.0) // 1.1)
    for r in range(rows):
        for k, x in enumerate((-w / 4, w / 4) if w > 3.5 else (0.0,)):
            got = p.free("passenger_seat", (x, -d / 2 + 1.0 + r * 1.1), 0.0, k=(r + k) % 3)
            if got:
                (sx, _, sz), t = got
                _spot(p, "seats", sx, sz, t)


def _f_engine_bay(p, w, d, rng):
    _use(p, "engine_unit", "life_support_unit", "cargo_rack")
    p.free("engine_unit", (0.0, 0.0), 0.0 if _long(w, d) else math.pi / 2)
    p.wall("cargo_rack", "n" if w > d else "w", 0.0)


def _f_engineering(p, w, d, rng):
    _use(p, "engine_unit", "ops_console", "fuel_tank", "cargo_rack")
    p.free("engine_unit", (0.0, 0.0), 0.0 if _long(w, d) else math.pi / 2)
    got = p.wall("ops_console", "n", 0.0)
    _seat_at(p, got, 0.7)
    p.free("fuel_tank", (w / 2 - 1.0, -d / 2 + 1.0))
    p.free("fuel_tank", (-w / 2 + 1.0, -d / 2 + 1.0), k=1)
    p.wall("cargo_rack", "s", w / 4)


def _f_reactor(p, w, d, rng):
    _use(p, "reactor_core", "ops_console", "fuel_tank")
    p.free("reactor_core", (0.0, 0.0))
    got = p.wall("ops_console", "s", 0.0)
    _seat_at(p, got, 0.7)
    p.free("fuel_tank", (w / 2 - 1.0, d / 2 - 1.0))


def _f_cargo_bay(p, w, d, rng):
    """Racks along the walls, crates stacked down the middle, clear of the ramp."""
    _use(p, "cargo_rack", "space_crate")
    for side in ("w", "e"):
        for t in range(int((d - 2.0) // 2.4)):
            p.wall("cargo_rack", side, -d / 2 + 2.2 + t * 2.4, k=t % 3)
    for t in range(int((d - 4.0) // 2.0)):
        for k, x in enumerate((-1.0, 1.0)):
            if rng.random() < 0.7:
                p.free("space_crate", (x, -d / 2 + 4.0 + t * 2.0), rng.uniform(-0.2, 0.2), k=(t + k) % 3)


def _f_hangar(p, w, d, rng):
    _use(p, "space_crate", "cargo_rack", "suit_rack")
    p.wall("cargo_rack", "n" if w > d else "w", 0.0)
    p.wall("suit_rack", "s" if w > d else "e", 0.0)
    p.free("space_crate", (w / 4, d / 4))


def _f_landing_bay(p, w, d, rng):
    """Pads down the middle for the ships that dock aboard, fuel and racks along the walls."""
    _use(p, "landing_pad", "fuel_tank", "cargo_rack", "suit_rack")
    n = max(1, int((d - 2.0) // 8.0)) if _long(w, d) else max(1, int((w - 2.0) // 8.0))
    for k in range(n):
        t = (k + 0.5) / n - 0.5
        p.free("landing_pad", (0.0, t * (d - 2.0)) if _long(w, d) else (t * (w - 2.0), 0.0), 0.0, k=k % 3)
    p.wall("fuel_tank", "w" if _long(w, d) else "n", 0.0)
    p.wall("cargo_rack", "e" if _long(w, d) else "s", -1.5, k=1)
    p.wall("suit_rack", "e" if _long(w, d) else "s", 1.5)


def _f_drone_bay(p, w, d, rng):
    """Drone cradles in rows, a control console, spares."""
    _use(p, "drone_cradle", "ops_console", "cargo_rack")
    p.wall("ops_console", "s" if _long(w, d) else "w", 0.0)
    rows = [(-1.6, z) for z in (-d / 2 + 1.6, 0.0, d / 2 - 1.6)] + [(1.6, z) for z in (-d / 2 + 1.6, 0.0, d / 2 - 1.6)]
    if not _long(w, d):
        rows = [(z, x) for x, z in rows]
    for k, (x, z) in enumerate(rows[:8]):
        if abs(x) < w / 2 - 0.9 and abs(z) < d / 2 - 0.9:
            p.free("drone_cradle", (x, z), 0.0, k=k % 3)
    p.wall("cargo_rack", "n" if _long(w, d) else "e", 0.0, k=2)


def _f_store(p, w, d, rng):
    _use(p, "cargo_rack", "space_crate")
    p.wall("cargo_rack", "n", 0.0)
    if d > 3:
        p.wall("cargo_rack", "e", 0.0, k=1)
    p.free("space_crate", (0.0, d / 5))


def _f_airlock(p, w, d, rng):
    _use(p, "suit_rack")
    p.wall("suit_rack", "w" if w > 2.5 else "n", 0.0)


def _f_lounge(p, w, d, rng):
    _use(p, "sofa_3", "coffee_table", "armchair", "plant", "wall_tv")
    p.wall("sofa_3", "w", 0.0)
    p.free("coffee_table", (0.0, 0.0))
    p.free("armchair", (w / 4, 0.0), -math.pi / 2)
    p.wall("wall_tv", "e", 0.0)
    p.wall("plant", "n", w / 3)


def _f_observation(p, w, d, rng):
    _use(p, "sofa_3", "armchair", "holo_table")
    p.wall("sofa_3", "w", 0.0)
    p.wall("sofa_3", "e", 0.0, k=1)
    p.free("holo_table", (0.0, 0.0))


def _f_life_support(p, w, d, rng):
    _use(p, "life_support_unit", "fuel_tank")
    p.wall("life_support_unit", "n" if w >= d else "w", 0.0)
    p.free("fuel_tank", (0.0, 0.0))


def _f_crew_cabin(p, w, d, rng):
    _use(p, "bunk_pod", "lockers", "desk", "office_chair")
    side = "n" if w >= d else "w"
    p.wall("bunk_pod", side, 0.0)
    p.wall("lockers", "e" if w >= d else "s", 0.0)
    p.spots["beds"].append([0.0, 0.5, 0.0, 0.0])


def _f_barracks(p, w, d, rng):
    _use(p, "bunk_pod", "lockers")
    p.wall("bunk_pod", "n", -w / 4)
    p.wall("bunk_pod", "n", w / 4, k=1)
    p.wall("lockers", "e", 0.0)


def _f_officer_cabin(p, w, d, rng):
    _use(p, "bed_single", "desk", "office_chair", "wardrobe")
    p.wall("bed_single", "n", 0.0)
    got = p.wall("desk", "w", 0.0)
    _seat_at(p, got, 0.7)
    p.wall("wardrobe", "e", 0.0)


def _f_mess(p, w, d, rng):
    _use(p, "mess_bench", "galley_unit")
    p.wall("galley_unit", "n" if d >= w else "w", 0.0)
    for t in range(max(1, int((max(w, d) - 2.0) // 2.8))):
        at = -max(w, d) / 2 + 2.6 + t * 2.8
        p.free("mess_bench", (0.0, at) if d >= w else (at, 0.0), 0.0 if d >= w else math.pi / 2, k=t % 3)


def _f_galley(p, w, d, rng):
    _use(p, "galley_unit", "fridge")
    p.wall("galley_unit", "n", 0.0)
    p.wall("fridge", "e", 0.0)


def _f_medbay(p, w, d, rng):
    _use(p, "med_pod", "med_cart", "vitals_monitor")
    p.free("med_pod", (-w / 5, 0.0))
    p.wall("med_cart", "e", 0.0)
    p.wall("vitals_monitor", "n", 0.0)


def _f_cryo_bay(p, w, d, rng):
    _use(p, "cryo_pod")
    for k, side in enumerate(("w", "e")):
        for t in range(int((d - 0.6) // 1.2)):
            p.wall("cryo_pod", side, -d / 2 + 0.9 + t * 1.2, k=(t + k) % 3)


def _f_lab(p, w, d, rng):
    _use(p, "lab_station", "office_chair", "cryo_pod")
    for k, side in enumerate(("w", "e")):
        got = p.wall("lab_station", side, 0.0, k=k)
        _seat_at(p, got, 0.7)
    p.wall("cryo_pod", "n", 0.0)


def _f_armory(p, w, d, rng):
    _use(p, "weapon_locker", "space_crate", "suit_rack")
    p.wall("weapon_locker", "n", 0.0)
    p.wall("weapon_locker", "e", 0.0, k=1)
    p.wall("suit_rack", "w", 0.0)
    p.free("space_crate", (0.0, d / 5))


FILLS = {"cockpit": _f_cockpit, "bridge": _f_bridge, "cic": _f_cic, "cabin": _f_cabin, "engine_bay": _f_engine_bay,
         "engineering": _f_engineering, "reactor": _f_reactor, "cargo_bay": _f_cargo_bay, "hangar": _f_hangar,
         "landing_bay": _f_landing_bay, "drone_bay": _f_drone_bay,
         "store": _f_store, "airlock": _f_airlock, "lounge": _f_lounge, "observation": _f_observation,
         "life_support": _f_life_support, "crew_cabin": _f_crew_cabin, "barracks": _f_barracks,
         "officer_cabin": _f_officer_cabin, "mess": _f_mess, "galley": _f_galley, "medbay": _f_medbay,
         "cryo_bay": _f_cryo_bay, "lab": _f_lab, "armory": _f_armory}


def _ruined(fill, decay):
    """A room's fill after years adrift: thinned out, then debris, fallen
    panels, spilt coolant and burst crates."""
    def run(p, w, d, rng):
        if fill is not None and rng.random() > decay * 0.6:
            fill(p, w, d, rng)
        names = ["debris", "fallen_tiles", "fallen_tiles", "puddle", "space_crate"]
        _use(p, *set(names))
        for k in range(int(round(decay * (1 + w * d / 25)))):
            p.free(rng.choice(names), (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)),
                   rng.uniform(0, math.pi), k=k % 3)
    return run


# --------------------------------------------------------------------------- styles

INNER = {"engine_bay": "bulkhead_dark", "engineering": "bulkhead_dark", "reactor": "bulkhead_dark",
         "cargo_bay": "bulkhead_dark", "hangar": "bulkhead_dark", "store": "bulkhead_dark",
         "landing_bay": "bulkhead_dark", "drone_bay": "bulkhead_dark",
         "airlock": "bulkhead_dark", "life_support": "pipe_run", "stairwell": "pipe_run", "corridor": "pipe_run",
         "armory": "bulkhead_dark"}
FLOOR = {"default": "space_floor", "engine_bay": "grate_floor", "engineering": "grate_floor",
         "reactor": "grate_floor", "cargo_bay": "tread_plate", "hangar": "tread_plate", "store": "tread_plate",
         "landing_bay": "tread_plate", "drone_bay": "grate_floor",
         "airlock": "tread_plate", "life_support": "grate_floor", "stairwell": "grate_floor",
         "lounge": "carpet_grey", "observation": "carpet_grey", "officer_cabin": "carpet_grey",
         "crew_cabin": "space_floor", "medbay": "floor_tile", "lab": "floor_tile", "cryo_bay": "floor_tile"}


def style_for(kind="shuttle", seed=0, decay=None):
    """The walkable builder's style for a spaceship: panelled bulkheads,
    pipe runs in the passages, grating over the machinery, light strips;
    rust, grime and dead lights in a derelict."""
    decay = (0.85 if kind == "derelict" else 0.0) if decay is None or decay < 0 else decay
    dead = decay >= 0.5
    inner_by = dict(INNER)
    floor = dict(FLOOR)
    if dead:
        inner_by = {k: ("rust" if v == "bulkhead_dark" else "grime") for k, v in inner_by.items()}
        floor = {k: ("dirty_floor" if v not in ("grate_floor", "tread_plate") else v) for k, v in floor.items()}
    st = dict(M.BASE)
    st.update(
        layout=LAYOUT, wall_fn=S.ship_wall, faces=S.FACES, fills=dict(FILLS), inner="grime" if dead else "bulkhead",
        inner_by=inner_by, floor=floor, frame="gunmetal", slab_edge="gunmetal", rail="steel", rail_top="steel",
        tread="tread_plate", post="gunmetal", lamp="dead_panel" if dead else "light_panel",
        ceiling_mat="dead_panel" if dead else "hull_plate", ceiling_by={k: "pipe_run" for k in INNER},
        light="strips", light_by={"stairwell": None, "airlock": None}, glass="broken_glass" if dead else "glass",
        two_faced=True, open_posts=False, hull=True, parapet="rail", window_below="viewport",
        window_kind="viewport", roof_slab="hull_plate", straight_fn=S._flight)
    if dead:
        st["fills"] = {k: _ruined(v, decay) for k, v in st["fills"].items()}
    elif decay > 0:
        st["fills"] = {k: (_ruined(v, decay) if H.rng_for("spaceship-decay", k, seed).random() < decay else v)
                       for k, v in st["fills"].items()}
    st["outer"] = [["rust" if dead else "bulkhead"] for _ in range(6)]
    st["decay"] = decay
    return st


# --------------------------------------------------------------------------- the hull

def _ring(h, z, levels):
    """The right half of a section at z, from the keel line up over the side
    to the spine: [(x, y, band)], the band naming the face above each point."""
    w, yb, yt = SP.space_frame(h, z)
    c = min(h["chamfer"], (yt - yb) / 2 - 0.01, w * 0.9) if w > 0 else 0.0
    lo, hi = yb + c, yt - c
    out = [(0.0, yb, "bottom"), (max(w - c, 0.0), yb, "chine"), (w, lo, "side")]
    for y in levels:
        out.append((w, min(max(y, lo), hi), "side"))
    out += [(w, hi, "shoulder"), (max(w - c, 0.0), yt, "top"), (0.0, yt, None)]
    return out


def space_hull(p, h, looks, openings=(), canopy=(), rng=None, decay=0.0):
    """The skin of a spaceship's hull: heat tiles underneath, plating on the
    sides and top, darker chamfers, a glazed canopy over `canopy` (z0, z1)
    ranges, `openings` cut through ({"side": "e"/"w", "z0", "z1", "y0",
    "y1"} on a side; "n" on the stern) with their reveals back to the
    rooms' walls. Returns (belly, reveals, {deck: its flanks, "roof": the
    top}) so a cutaway can lift the decks above off."""
    L = h["L"]
    levels = sorted({round(fl["y"], 4) for fl in p.floors} |
                    {round(o[k], 4) for o in openings for k in ("y0", "y1") if o["side"] in "ew"})
    extra = [o[k] for o in openings for k in ("z0", "z1") if o["side"] in "ew"] + [z for c in canopy for z in c]
    zs = sorted({round(-L / 2 + k * 0.5, 4) for k in range(int(L / 0.5) + 1)} | {round(L / 2, 4)} |
                {round(z, 4) for z in extra if -L / 2 < z < L / 2})
    secs = [_ring(h, z, levels) for z in zs]
    tops = [fl["y"] for fl in p.floors]

    def deck_of(y):
        """The deck whose storey holds height y (-1: the belly, under the lowest)."""
        k = -1
        for f, fy in enumerate(tops):
            if y >= fy - 1e-6:
                k = f
        return k
    mats = {"bottom": "heat_tiles", "chine": "hull_plate_dark", "side": looks["side"],
            "shoulder": "hull_plate_dark", "top": looks["top"]}
    skin, rev = Mesh(), Mesh()
    by_deck = {}
    patches = {}

    def cut(side, za, zb, ya, yb):
        for o in openings:
            if o["side"] == side and za >= o["z0"] - 1e-6 and zb <= o["z1"] + 1e-6 and \
                    min(ya, yb) >= o["y0"] - 1e-6 and max(ya, yb) <= o["y1"] + 1e-6:
                return True
        return False

    with uv_density(2.0):
        for a in range(len(zs) - 1):
            za, zb = zs[a], zs[a + 1]
            sa, sb = secs[a], secs[a + 1]
            glazed = any(c0 - 1e-6 <= za and zb <= c1 + 1e-6 for c0, c1 in canopy)
            for i in range(len(sa) - 1):
                band = sa[i][2]
                mat = mats[band]
                if glazed and band in ("shoulder",):
                    mat = "glass"
                if decay > 0 and rng is not None and band in ("side", "top", "shoulder"):
                    key = (int((za + L) // 3.0), int(sa[i][1] // 1.5), band)
                    if key not in patches:
                        patches[key] = rng.random()
                    r = patches[key]
                    if r < decay * 0.06 and band == "top" and abs(za) < L * 0.3:
                        continue                                  # holed
                    if r < decay * 0.4:
                        mat = "rust"
                for sgn, side in ((1, "e"), (-1, "w")):
                    if band == "side" and cut(side, za, zb, sa[i][1], sa[i + 1][1]):
                        continue
                    pts = [(sgn * sa[i][0], sa[i][1], za), (sgn * sb[i][0], sb[i][1], zb),
                           (sgn * sb[i + 1][0], sb[i + 1][1], zb), (sgn * sa[i + 1][0], sa[i + 1][1], za)]
                    mid = ((sa[i][1] + sa[i + 1][1]) / 2 + (sa[0][1] + sa[-1][1]) / 2) / 2
                    if band in ("shoulder", "top"):
                        dest = by_deck.setdefault("roof", Mesh())
                    elif band == "side":
                        dest = by_deck.setdefault(deck_of((sa[i][1] + sa[i + 1][1]) / 2), Mesh())
                    else:
                        dest = skin
                    dest.poly(pts, mat, outward=(0.0, mid, (za + zb) / 2))
        # the stern cap, round any opening in it
        s0 = secs[0]
        ring2 = [(x, y) for x, y, _ in s0] + [(-x, y) for x, y, _ in reversed(s0)]
        ring2 = [q for k, q in enumerate(ring2) if k == 0 or math.dist(q, ring2[k - 1]) > 1e-6]
        holes = [o for o in openings if o["side"] == "n"]
        pieces = [ring2]
        for o in holes:
            nxt = []
            for poly in pieces:
                nxt.append(_clip(poly, 1, o["y0"], False))
                nxt.append(_clip(poly, 1, o["y1"], True))
                mid = _clip(_clip(poly, 1, o["y0"], True), 1, o["y1"], False)
                nxt.append(_clip(mid, 0, o["x0"], False))
                nxt.append(_clip(mid, 0, o["x1"], True))
            pieces = [q for q in nxt if len(q) >= 3]
        for poly in pieces:
            for f in range(len(tops) - 1, -2, -1):        # cut the cap by decks too
                lo = tops[f] if f >= 0 else -1e9
                hi = tops[f + 1] if f + 1 < len(tops) else 1e9
                part = _clip(_clip(poly, 1, lo, True), 1, hi, False)
                if len(part) >= 3:
                    dest = skin if f < 0 else by_deck.setdefault(f, Mesh())
                    dest.poly([(x, y, zs[0]) for x, y in part], looks["stern"], outward=(0.0, 0.0, 0.0))
    # reveals: floor, head and jambs from the hull back to the rooms' walls
    with uv_density(1.0):
        for o in openings:
            if o["side"] in "ew":
                sgn = 1 if o["side"] == "e" else -1
                x0 = o["wall"]
                for z in (o["z0"], o["z1"]):
                    xh = SP.half_width(h, z, (o["y0"] + o["y1"]) / 2)
                    rev.poly([(sgn * x0, o["y0"], z), (sgn * xh, o["y0"], z), (sgn * xh, o["y1"], z),
                              (sgn * x0, o["y1"], z)], "hull_plate_dark",
                             outward=(sgn * (x0 + xh) / 2, (o["y0"] + o["y1"]) / 2, (o["z0"] + o["z1"]) / 2))
                xa = SP.half_width(h, o["z0"], o["y0"] + 0.01)
                xb = SP.half_width(h, o["z1"], o["y0"] + 0.01)
                rev.poly([(sgn * x0, o["y0"], o["z0"]), (sgn * xa, o["y0"], o["z0"]), (sgn * xb, o["y0"], o["z1"]),
                          (sgn * x0, o["y0"], o["z1"])], "tread_plate", outward=(sgn * x0, o["y0"] - 1.0, o["z0"]))
                xa = SP.half_width(h, o["z0"], o["y1"] - 0.01)
                xb = SP.half_width(h, o["z1"], o["y1"] - 0.01)
                rev.poly([(sgn * x0, o["y1"], o["z0"]), (sgn * xa, o["y1"], o["z0"]), (sgn * xb, o["y1"], o["z1"]),
                          (sgn * x0, o["y1"], o["z1"])], "hull_plate_dark", outward=(sgn * x0, o["y1"] + 1.0, o["z0"]))
            else:
                z0, z1 = zs[0], o["wall"]
                for x in (o["x0"], o["x1"]):
                    rev.poly([(x, o["y0"], z0), (x, o["y0"], z1), (x, o["y1"], z1), (x, o["y1"], z0)],
                             "hull_plate_dark", outward=(0.0, (o["y0"] + o["y1"]) / 2, (z0 + z1) / 2))
                rev.poly([(o["x0"], o["y0"], z0), (o["x1"], o["y0"], z0), (o["x1"], o["y0"], z1),
                          (o["x0"], o["y0"], z1)], "tread_plate", outward=(0.0, o["y0"] - 1.0, (z0 + z1) / 2))
                rev.poly([(o["x0"], o["y1"], z0), (o["x1"], o["y1"], z0), (o["x1"], o["y1"], z1),
                          (o["x0"], o["y1"], z1)], "hull_plate_dark", outward=(0.0, o["y1"] + 1.0, (z0 + z1) / 2))
    return skin, rev, by_deck


def _gear_legs(h, ground, n=3):
    """Landing legs from the hull's belly to pads on the ground."""
    m = Mesh()
    L = h["L"]
    for k in range(n):
        z = -L / 2 + L * (0.15 + 0.7 * k / max(n - 1, 1))
        w, yb, yt = SP.space_frame(h, z)
        c = min(h["chamfer"], (yt - yb) / 2 - 0.01, w * 0.9)
        for s in (-1, 1):
            x = s * max(w - c - 0.3, 0.4)
            m.merge(cylinder(0.16, 0.12, yb - ground, "gunmetal", 8, "y", (x, (yb + ground) / 2, z)))
            m.merge(cylinder(0.24, 0.24, (yb - ground) * 0.45, "hull_plate_dark", 8, "y",
                             (x, yb - (yb - ground) * 0.22, z)))
            m.merge(box(0.9, 0.12, 0.9, "gunmetal", center=(x, ground + 0.06, z)))
            m.merge(box(0.5, 0.1, 0.12, "hazard", center=(x, yb - 0.05, z + 0.3)))
    return m


def _engines(h, kind, stern_open, glow=True):
    """Drive nozzles on the stern, or pods on pylons when the stern is a door."""
    m = Mesh()
    L = h["L"]
    z0 = -L / 2
    w, yb, yt = SP.space_frame(h, z0 + 0.01)
    mid = (yb + yt) / 2
    cap = "engine_glow" if glow else "gunmetal"
    if stern_open:
        for s in (-1, 1):
            r = min(h["B"] * 0.12, 1.8)
            zc = z0 + L * 0.14
            x = s * (h["B"] / 2 + r * 1.1)
            m.merge(cylinder(r, r * 0.85, L * 0.3, "hull_plate", 12, "z", (x, mid, zc), cap_mats=("hull_plate", cap)))
            m.merge(cylinder(r * 0.8, r * 0.95, 1.0, "gunmetal", 12, "z", (x, mid, zc - L * 0.15 - 0.5),
                             cap_mats=(cap, "gunmetal")))
            m.merge(box(abs(x) - h["B"] / 2 + 0.4, 0.4, L * 0.16, "hull_plate_dark",
                        center=(s * (h["B"] / 2 + (abs(x) - h["B"] / 2) / 2 - 0.2), mid, zc)))
        return m
    n = {"shuttle": 2, "corvette": 3, "explorer": 2, "superfreighter": 5}.get(kind, 2)
    r = min(w / (n + 0.6), (yt - yb) * 0.32) * 0.8
    for k in range(n):
        x = (k - (n - 1) / 2) * (2 * w / (n + 0.4))
        m.merge(cylinder(r * 0.85, r, 1.6, "gunmetal", 12, "z", (x, mid, z0 - 0.8), cap_mats=(cap, "gunmetal")))
        m.merge(cylinder(r * 1.05, r * 1.05, 0.3, "hull_plate_dark", 12, "z", (x, mid, z0 - 0.1)))
    return m


def _wings(h, kind):
    """(wings, fins on top)."""
    m, top = Mesh(), Mesh()
    L = h["L"]
    if kind in ("shuttle", "explorer"):
        z_le = -L * (0.0 if kind == "shuttle" else 0.05)
        w, yb, yt = SP.space_frame(h, z_le - 2.0)
        c = min(h["chamfer"], (yt - yb) / 2 - 0.01, w * 0.9)
        span = h["B"] * (0.55 if kind == "shuttle" else 0.35)
        wg = wing(L * 0.35, L * 0.12, span, sweep=L * 0.12, thickness=0.3, mats="hull_plate",
                  tip_mat="hull_plate_dark")
        right = wg.transformed(compose(translate(w - 0.3, yb + c + 0.2, z_le), rot_z(-0.08)))
        m.merge(right)
        m.merge(right.mirrored_x())
    if kind in ("shuttle", "corvette", "explorer"):
        n = 1 if kind != "corvette" else 2
        for k in range(n):
            z = -L / 2 + L * (0.18 + 0.12 * k)
            w, yb, yt = SP.space_frame(h, z)
            fin = wing(L * 0.16, L * 0.06, (yt - yb) * 0.7, sweep=L * 0.08, thickness=0.25, mats="hull_plate",
                       tip_mat="lamp_red")
            x = 0.0 if n == 1 else (k - 0.5) * w
            top.merge(fin.transformed(compose(translate(x, yt - 0.05, z + L * 0.16), rot_z(math.pi / 2))))
    return m, top


def _turret(x, y, z, turn=0.0):
    m = Mesh()
    m.merge(cylinder(1.0, 1.1, 0.4, "hull_plate_dark", 10, "y", (0.0, 0.2, 0.0)))
    m.merge(box(1.4, 0.8, 1.6, "hull_plate", center=(0.0, 0.8, 0.0)))
    for s in (-0.3, 0.3):
        m.merge(cylinder(0.1, 0.08, 2.6, "gunmetal", 8, "z", (s, 0.85, 1.9)))
    return m.transformed(compose(translate(x, y, z), rot_y(turn)))


def _dish(x, y, z, r=1.2):
    m = Mesh()
    m.merge(cylinder(0.12, 0.12, 1.4, "gunmetal", 6, "y", (x, y + 0.7, z)))
    m.merge(cylinder(r, 0.2, 0.4, "white_paint", 12, "y", (0.0, 0.0, 0.0)).transformed(
        compose(translate(x, y + 1.6, z), rot_x(-0.6))))
    m.merge(cylinder(0.04, 0.04, 0.8, "gunmetal", 4, "y", (x, y + 2.0, z + 0.3)))
    return m


def _decals(h, band, z, y):
    """The registry mark on both flanks at z, y (shiptex DECAL_BANDS)."""
    m = Mesh()
    v0, v1 = band / 4, (band + 1) / 4
    ln, ht = 3.2, 0.8
    for sgn in (1, -1):
        x = SP.half_width(h, z, y) + 0.02
        za, zb = (z - ln / 2, z + ln / 2) if sgn > 0 else (z + ln / 2, z - ln / 2)
        xa = SP.half_width(h, za, y) + 0.02
        xb = SP.half_width(h, zb, y) + 0.02
        if min(xa, xb, x) <= 0.1:
            continue
        m.poly([(sgn * xa, y - ht / 2, za), (sgn * xb, y - ht / 2, zb), (sgn * xb, y + ht / 2, zb),
                (sgn * xa, y + ht / 2, za)], "space_decal",
               uvs=[(0.0, v1), (1.0, v1), (1.0, v0), (0.0, v0)])
    return m


# --------------------------------------------------------------------------- the ships

@functools.lru_cache(maxsize=8)
def spaceship_plan(variant="shuttle", seed=0):
    return SP.generate(variant, seed, space=True)


def spaceship(variant="shuttle", seed=0, furnished=True, decay=-1.0):
    """A walkable spaceship on its landing gear (see the module docstring)."""
    p = spaceship_plan(variant, seed)
    h = p.meta["hull"]
    st = style_for(variant, seed, decay)
    dead = st["decay"] >= 0.5
    rng = H.rng_for("spaceship", variant, seed)
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_spaceship_{variant}_{seed}")
    S._sink_caps(m, p)
    ground = -h["gear"]
    entry = next(d for d in p.doors if d["rooms"][1] is None)
    f0 = entry["floor"]
    fy = p.floors[f0]["y"]
    ex, _, ez = p.edge(f0, tuple(entry["cell"]), entry["side"])
    hw = I.DOOR_W / 2 + 0.1
    if entry["side"] in "ew":
        sgn = 1 if entry["side"] == "e" else -1
        opening = {"side": entry["side"], "z0": ez - hw, "z1": ez + hw, "y0": fy, "y1": fy + I.DOOR_H + 0.1,
                   "wall": abs(ex)}
    else:
        opening = {"side": "n", "x0": ex - hw, "x1": ex + hw, "y0": fy, "y1": fy + I.DOOR_H + 0.1, "wall": ez}
    canopy = []
    top = len(p.floors) - 1
    for r in p.rooms_on(top):
        if r.kind in ("bridge", "cockpit"):
            canopy.append((p.z(r.rect[1]) - C / 2, p.z(r.rect[3] - 1) + C / 2))
    looks = {"side": "hull_plate", "top": "hull_plate", "stern": "hull_plate_dark"}
    skin, rev, flanks = space_hull(p, h, looks, [opening], canopy, rng, st["decay"] if dead else 0.0)
    m.add("hull", skin)
    for k, mesh in flanks.items():
        m.add("roof_hull" if k == "roof" else p.prefix(k) + "hull", mesh)
    m.add(p.prefix(f0) + "airlock", rev)
    # the way down: steps from a side door, a ramp from the stern
    way = Mesh()
    if opening["side"] in "ew":
        sgn = 1 if opening["side"] == "e" else -1
        xh = SP.half_width(h, ez, fy + 0.5)
        n = max(int(math.ceil((fy - ground) / 0.25)), 1)
        rise = (fy - ground) / n
        for k in range(n):
            x = xh + 0.15 + k * 0.32
            y = fy - (k + 1) * rise
            way.merge(box(0.34, 0.06, I.DOOR_W + 0.2, "tread_plate", center=(sgn * x, y + rise - 0.03, ez)))
        for zz in (ez - hw, ez + hw):
            way.merge(box(0.06, 0.06, 0.06, "gunmetal", center=(sgn * xh, fy, zz)))
        foot = (sgn * (xh + 0.15 + n * 0.32 + 0.6), ground, ez, -sgn * math.pi / 2)
        asm.box_collider(m, "boarding", (min(sgn * xh, sgn * (xh + n * 0.32)), ground,
                                         ez - hw), (max(sgn * xh, sgn * (xh + n * 0.32)), fy, ez + hw))
    else:
        z0 = -h["L"] / 2
        run = (fy - ground) * 2.2
        ang = math.atan2(fy - ground, run)
        ln = math.hypot(fy - ground, run)
        way.merge(box(opening["x1"] - opening["x0"], 0.12, ln, "tread_plate").transformed(
            compose(translate(ex, (fy + ground) / 2 + 0.07, z0 - run / 2), rot_x(-ang))))
        for x in (opening["x0"], opening["x1"]):
            way.merge(box(0.08, 0.3, ln, "hazard").transformed(
                compose(translate(x, (fy + ground) / 2 + 0.2, z0 - run / 2), rot_x(-ang))))
        foot = (ex, ground, z0 - run - 0.8, 0.0)
        asm.box_collider(m, "boarding", (opening["x0"], ground, z0 - run), (opening["x1"], fy - 0.2, z0))
    m.add("boarding", way)
    m.add("landing_gear", _gear_legs(h, ground, 3 if h["L"] > 25 else 2))
    m.add("engines", _engines(h, variant, opening["side"] == "n", glow=not dead))
    wings, fins = _wings(h, variant)
    m.add("wings", wings)
    if fins.tris:
        m.add("roof_fins", fins)
    hull_top = SP.space_frame(h, 0.0)[2]
    extras = Mesh()
    if variant == "corvette":
        for t, turn in ((0.62, 0.0), (0.3, math.pi)):
            z = -h["L"] / 2 + t * h["L"]
            extras.merge(_turret(0.0, SP.space_frame(h, z)[2], z, turn))
    if variant == "superfreighter":           # eight turrets: four down the spine, two on each flank
        for k in range(4):
            z = -h["L"] / 2 + (0.2 + 0.18 * k) * h["L"]
            w, yb, yt = SP.space_frame(h, z)
            extras.merge(_turret(0.0, yt, z, 0.0 if k >= 2 else math.pi))
            if k in (1, 2):
                for s in (-1, 1):
                    extras.merge(_turret(0.0, 0.0, 0.0, 0.0 if k >= 2 else math.pi).transformed(
                        compose(translate(s * w, (yb + yt) / 2 + 1.5, z), rot_z(-s * math.pi / 2))))
    if variant in ("explorer", "freighter", "derelict"):
        z = -h["L"] * 0.05
        extras.merge(_dish(h["B"] * 0.2, SP.space_frame(h, z)[2], z, 1.6 if variant == "explorer" else 1.0))
    zl = h["L"] * 0.2
    for s, mat in ((-1, "lamp_red"), (1, "lamp_green")):
        x = SP.half_width(h, zl, hull_top - 1.0)
        extras.merge(box(0.12, 0.3, 0.3, "gunmetal" if dead else mat, center=(s * (x + 0.06), hull_top - 1.0, zl)))
    band = rng.randrange(4)
    dy = (p.floors[0]["y"] + p.floors[-1]["y"]) / 2 + 1.2
    extras.merge(_decals(h, band, h["L"] * 0.18, dy))
    m.add("roof_fittings", extras)
    # colliders for the outer skin: a box per 2 m of length along each flank
    for j in range(-1, p.rows + 1):
        z = p.z(j) if 0 <= j < p.rows else (p.z(0) - C if j < 0 else p.z(p.rows - 1) + C)
        w, yb, yt = SP.space_frame(h, z)
        if w > 0.3:
            for s in (-1, 1):
                side = "e" if s > 0 else "w"
                if opening["side"] == side and opening["z0"] - 1 < z < opening["z1"] + 1:
                    lo_y = opening["y1"]
                    asm.box_collider(m, "hull", (min(s * w, s * (w - 0.3)), yb, z - C / 2),
                                     (max(s * w, s * (w - 0.3)), opening["y0"], z + C / 2))
                else:
                    lo_y = yb
                asm.box_collider(m, "hull", (min(s * w, s * (w - 0.3)), lo_y, z - C / 2),
                                 (max(s * w, s * (w - 0.3)), yt, z + C / 2))
    m.meta["spots"]["entrance"] = [[round(foot[0], 3), round(foot[1], 3), round(foot[2], 3), round(foot[3], 4)]]
    ix, iz = (ex - (0.6 if entry["side"] == "e" else -0.6 if entry["side"] == "w" else 0.0),
              ez + (0.6 if entry["side"] == "n" else 0.0))
    m.meta["spots"]["hatch"] = [[round(ix, 3), round(fy, 3), round(iz, 3), round(foot[3] + math.pi, 4)]]
    W._to_layout(m, LAYOUT)
    m.meta["variant"] = variant
    m.meta["spaceship"] = {"kind": variant, "ground": ground, "length": h["L"], "beam": h["B"],
                           "decks": len(p.floors), "decay": st["decay"], "door": opening["side"],
                           "hull": {k: v for k, v in h.items() if isinstance(v, (int, float, bool))}}
    return m


# --------------------------------------------------------------------------- small craft

CRAFT = ["fighter", "interceptor", "pod", "drone"]


def craft(variant="fighter", seed=0):
    """A small craft (not walked through): a fighter (a cockpit, swept wings,
    two engines), an interceptor (a dart with forward fins), an escape pod,
    a drone. y = 0 is the ground under its skids or gear."""
    m = H.model(f"spaceship_craft_{variant}_{seed}", "craft", LAYOUT, variant=variant)
    b = Mesh()
    if variant in ("fighter", "interceptor"):
        L = 9.0 if variant == "fighter" else 8.0
        h = dict(L=L, B=2.0 if variant == "fighter" else 1.6, nose=0.45, nose_p=1.4, tail=0.15, tail_w=0.8,
                 chamfer=0.35, space=True, bottom=0.9, top=2.3)
        skin, _, flanks = space_hull(_Bare(), h, {"side": "hull_plate", "top": "hull_plate",
                                                  "stern": "hull_plate_dark"}, (), [(0.1 * L, 0.32 * L)])
        b.merge(skin)
        for mesh in flanks.values():
            b.merge(mesh)
        if variant == "fighter":
            wg = wing(3.6, 1.2, 3.8, sweep=2.2, thickness=0.2, mats="hull_plate", tip_mat="hull_plate_dark")
            r = wg.transformed(compose(translate(0.8, 1.3, 0.0), rot_z(-0.05)))
        else:
            wg = wing(2.4, 0.6, 2.6, sweep=-0.6, thickness=0.16, mats="hull_plate", tip_mat="lamp_red")
            r = wg.transformed(compose(translate(0.6, 1.5, 1.2), rot_z(0.35)))
        b.merge(r)
        b.merge(r.mirrored_x())
        for s in ((-0.5, 0.5) if variant == "fighter" else (0.0,)):
            b.merge(cylinder(0.4, 0.45, 1.2, "gunmetal", 10, "z", (s, 1.6, -L / 2 - 0.4),
                             cap_mats=("engine_glow", "gunmetal")))
        for x in (-0.6, 0.6):
            b.merge(box(0.12, 0.9, 0.12, "gunmetal", center=(x, 0.45, L * 0.15)))
            b.merge(box(0.12, 0.9, 0.12, "gunmetal", center=(x, 0.45, -L * 0.25)))
        b.merge(box(0.1, 0.1, 1.6, "gunmetal", center=(1.9 if variant == "fighter" else 1.0, 1.3, 1.4)))
        b.merge(box(0.1, 0.1, 1.6, "gunmetal", center=(-1.9 if variant == "fighter" else -1.0, 1.3, 1.4)))
    elif variant == "pod":
        b.merge(cylinder(1.2, 1.2, 2.2, "hull_plate", 12, "y", (0.0, 1.5, 0.0), cap_mats=("heat_tiles", "hull_plate")))
        b.merge(cylinder(1.2, 0.6, 0.8, "hull_plate", 12, "y", (0.0, 3.0, 0.0), cap_mats=("hull_plate", "lamp_red")))
        b.merge(box(0.9, 1.6, 0.06, "airlock_door", center=(0.0, 1.5, 1.2)))
        b.merge(box(0.6, 0.4, 0.05, "viewport", center=(0.0, 2.6, 1.0)))
        for k in range(3):
            a = k * 2 * math.pi / 3
            b.merge(box(0.12, 0.6, 0.12, "gunmetal", center=(math.cos(a) * 1.0, 0.3, math.sin(a) * 1.0)))
    else:   # drone
        b.merge(box(1.0, 0.35, 1.0, {"default": "hull_plate_dark", "top": "hull_plate"}, center=(0.0, 1.0, 0.0)))
        b.merge(box(0.3, 0.2, 0.3, "monitor", center=(0.0, 0.8, 0.35)))
        for sx in (-1, 1):
            for sz in (-1, 1):
                b.merge(box(0.9, 0.08, 0.1, "gunmetal").transformed(
                    compose(translate(sx * 0.6, 1.05, sz * 0.6), rot_y(math.pi / 4 * sx * sz))))
                b.merge(cylinder(0.45, 0.45, 0.04, "carbon", 10, "y", (sx * 0.95, 1.15, sz * 0.95)))
        for x in (-0.35, 0.35):
            b.merge(box(0.06, 0.8, 0.06, "gunmetal", center=(x, 0.4, 0.0)))
    m.add("body", b)
    return m


class _Bare:
    """Stand-in for a plan: a small craft's hull has no decks."""
    floors = [{"y": 1.2}]


def furniture(variant="pilot_seat", seed=0):
    return _one(f"spaceship_{variant}_{seed}", FURNITURE[variant]())


register("walkable", "spaceship", spaceship, SP.SPACESHIP_KINDS,
         ("walkable", "spaceship", "vehicle", "interior", "space", "scifi"), LAYOUT, clips=S._clips(spaceship),
         params={"furnished": Param(True, doc="put the furniture in"),
                 "decay": Param(-1.0, -1.0, 1.0, "how run down (0 to 1; -1: the variant's own)")})
register("spaceship", "furniture", furniture, PIECES, ("furniture", "spaceship", "interior", "scifi"), LAYOUT)
register("spaceship", "craft", craft, CRAFT, ("vehicle", "spaceship", "scifi"), LAYOUT)
