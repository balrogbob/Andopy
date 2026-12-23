"""Aircraft: planes, helicopters, an autogyro, a tilt-thrust VTOL, an airship and a hot-air balloon, and
the airfield they use (atlas layout "ship"; the riveted skins, doped fabric, tail codes, envelope and
runway tiles are in shiptex.py). What each one weighs, how fast it goes and how it flies is in
procibattle.craft (AIRCRAFT, Flight).

- aircraft/plane: highwing, lowwing, biplane, floatplane, flying_boat, glider, fighter, airliner, cargo.
- aircraft/helicopter: light_heli, utility_heli, tandem_heli, gyrocopter, vtol.
- aircraft/lighter: airship, balloon.
- aircraft/airfield: runway, taxiway, helipad, hangar, tower, windsock, fuel_pump, beacon, apron_light;
  strip (a runway on a bank of its own, y = 0 its top, to stand in shallow water) and ring (a course's
  gate, to hang in the air: y = 0 its middle, flown through along z).

The nose points along +z and y = 0 is the ground under the wheels (the water line, for floats and hulls,
is meta["waterline"]). Moving parts are parts of their own, with joints: propellers prop_0... spin about
z, rotors (rotor, rotor_rear) about y, a tail rotor about x, the rudder about y and the elevator about x;
the cargo plane's ramp folds about x and the VTOL's nacelles tilt about x. meta["props"], ["rotors"],
["cockpit"] (where the pilot's eyes are), ["livery"] and ["craft"] (its craft.AIRCRAFT entry). Clips:
idle, and run (everything spinning; four frames loop). A livery (paint, second colour) and a tail code
band come from the seed; the codes are invented.
"""

import math
import random

from .. import craft
from ..mesh import Mesh, box, cylinder, loft, ring, rot_x, rot_y, rot_z, sphere, translate, wing
from ..registry import Param, register
from .city import decal
from . import houses as H

LAYOUT = "ship"
PLANES = ["highwing", "lowwing", "biplane", "floatplane", "flying_boat", "glider", "fighter", "airliner", "cargo"]
ROTORCRAFT = ["light_heli", "utility_heli", "tandem_heli", "gyrocopter", "vtol"]
LIGHTER = ["airship", "balloon"]
AIRFIELD = ["runway", "taxiway", "helipad", "hangar", "tower", "windsock", "fuel_pump", "beacon", "apron_light",
            "strip", "ring"]
PAINTS = ["air_white", "paint_red", "paint_yellow", "plastic_blue", "hull_navy", "hull_green", "paint_orange",
          "air_skin", "hull_red"]
TAU = 2 * math.pi


def _fuselage(stations, sides=10, mats="air_white", seg_mats=None, caps=(True, True)):
    """stations: [(z, half width, half height, centre y)] from nose to tail."""
    return loft([ring((0.0, y, z), rx, ry, sides, "z") for z, rx, ry, y in stations], mats, caps=caps,
                seg_mats=seg_mats)


def _pair(mesh, x=0.0, y=0.0, z=0.0, dihedral=0.0):
    """A wing built along +x, put on both sides."""
    left = mesh.transformed(translate(x, y, z), rot_z(dihedral))
    return Mesh().merge(left).merge(left.mirrored_x())


def _propeller(radius, blades=2, hub="gunmetal"):
    """A propeller in the xy plane, spinning about z."""
    m = Mesh()
    m.merge(cylinder(radius * 0.16, 0.02, radius * 0.32, hub, 8, "z", (0.0, 0.0, radius * 0.12)))
    for i in range(blades):
        b = box(radius * 0.13, radius * 0.95, 0.03, "gunmetal", center=(0.0, radius * 0.5, 0.0), top=(0.6, 1.0))
        b.merge(box(radius * 0.09, radius * 0.1, 0.035, "paint_yellow", center=(0.0, radius * 0.93, 0.0)))
        m.merge(b.transformed(rot_z(TAU * i / blades), rot_y(math.radians(20))))
    return m


def _rotor(radius, blades=2, chord=0.3):
    """A rotor in the xz plane, spinning about y (its hub at the origin)."""
    m = Mesh()
    m.merge(cylinder(0.18, 0.12, 0.35, "gunmetal", 8, "y", (0.0, 0.0, 0.0)))
    for i in range(blades):
        b = box(radius, 0.05, chord, "gunmetal", center=(radius / 2, 0.12, 0.0))
        b.merge(box(0.3, 0.055, chord * 1.02, "paint_yellow", center=(radius - 0.15, 0.12, 0.0)))
        m.merge(b.transformed(rot_y(TAU * i / blades)))
    return m


def _wheel(r, w=0.15):
    return cylinder(r, r, w, "rubber", 10, "x", (0.0, 0.0, 0.0), cap_mats=("metal", "metal"))


def _gear(body, points, r=0.25, leg=None):
    """Fixed landing gear: a wheel and a leg at each (x, z, height of the leg's top)."""
    for x, z, top in points:
        body.merge(_wheel(r).transformed(translate(x, r, z)))
        body.merge(cylinder(0.05, 0.05, max(top - r, 0.05), leg or "gunmetal", 5, "y", (x, r + (top - r) / 2, z)))


def _code(body, at, right, size, band):
    """A tail code (the band-th of four in tail_codes) as a decal."""
    v0, v1 = band / 4, (band + 1) / 4
    decal(body, at, right, size * 3.2, size, "tail_codes", (0.0, v0, 1.0, v1))


def _windows(body, z0, z1, y, x, count, h=0.3, mat="glass"):
    """A row of cabin windows on both sides (little panels standing proud of the skin)."""
    for k in range(count):
        z = z0 + (z1 - z0) * (k + 0.5) / count
        w = (z1 - z0) / count * 0.55
        for sx in (-1, 1):
            body.merge(box(0.04, h, w, mat, center=(sx * x, y, z)))


def _tail(m, body, z, y, fin_h, fin_chord, stab_span, stab_chord, paint, second, band, t=0.12, fin_x=0.0):
    """A fin with its rudder (part "rudder") and a tailplane with its elevator ("elevator")."""
    fin = wing(fin_chord, fin_chord * 0.55, fin_h, fin_chord * 0.35, t, paint, tip_mat=second)
    body.merge(fin.transformed(translate(fin_x, y, z + fin_chord * 0.7), rot_z(math.pi / 2)))
    _code(body, (fin_x + t / 2 + 0.01, y + fin_h * 0.45, z + fin_chord * 0.15), (0.0, 0.0, -1.0), fin_h * 0.18, band)
    _code(body, (fin_x - t / 2 - 0.01, y + fin_h * 0.45, z + fin_chord * 0.15), (0.0, 0.0, 1.0), fin_h * 0.18, band)
    rudder = box(t * 0.8, fin_h * 0.8, fin_chord * 0.3, second, center=(0.0, fin_h * 0.4, -fin_chord * 0.15))
    m.add("rudder", rudder, (fin_x, y + fin_h * 0.05, z - fin_chord * 0.3 + 0.02), parent="body")
    H.joint(m, "rudder", "y", -0.5, 0.5)
    stab = wing(stab_chord, stab_chord * 0.6, stab_span, stab_chord * 0.2, t * 0.8, paint, tip_mat=second)
    body.merge(_pair(stab, 0.0, y + 0.05, z + stab_chord * 0.75))
    elev = box(stab_span * 1.8, t * 0.7, stab_chord * 0.3, paint, center=(0.0, 0.0, -stab_chord * 0.15))
    m.add("elevator", elev, (0.0, y + 0.05, z - stab_chord * 0.25), parent="body")
    H.joint(m, "elevator", "x", -0.4, 0.4)


def _model(kind, seed, variant_paint):
    rng = random.Random(f"aircraft-{kind}-{seed}")
    paint = variant_paint if variant_paint in PAINTS else rng.choice(PAINTS)
    second = rng.choice([p for p in PAINTS if p != paint])
    band = rng.randrange(4)
    spec = craft.AIRCRAFT[kind]
    m = H.model(f"aircraft_{kind}_{seed}", "aircraft", LAYOUT, variant=kind, livery=[paint, second], code_band=band,
                craft=dict(spec), waterline=0.0, props=[], rotors=[])
    return m, rng, paint, second, band


def _add_prop(m, name, mesh, at, spin, parent="body"):
    m.add(name, mesh, at, (0.0, 0.0, spin), parent=parent)
    m.meta["props"].append(name)
    H.joint(m, name, "z", 0.0, TAU, spin=True)


def _add_rotor(m, name, mesh, at, spin, axis="y", parent="body"):
    rot = (0.0, spin, 0.0) if axis == "y" else (spin, 0.0, 0.0)
    m.add(name, mesh, at, rot, parent=parent)
    m.meta["rotors"].append(name)
    H.joint(m, name, axis, 0.0, TAU, spin=True)


# --------------------------------------------------------------------------- planes

def plane(variant="highwing", seed=0, paint="auto", spin=0.0):
    """A plane (see the module doc). spin: the propellers' turn in radians, for the run clip."""
    m, rng, paint, second, band = _model(variant, seed, paint)
    body = Mesh()
    m.add("body", body)
    fab = "doped_fabric" if variant == "biplane" else paint
    if variant in ("highwing", "floatplane", "lowwing", "biplane"):
        big = 1.35 if variant == "floatplane" else 1.0
        lift = 1.25 if variant == "floatplane" else 0.0  # sits up on its floats
        L = 7.0 * big
        y0 = 1.2 * big + lift
        body.merge(_fuselage([(L * 0.5, 0.35 * big, 0.35 * big, y0), (L * 0.42, 0.55 * big, 0.6 * big, y0 + 0.05),
                              (L * 0.15, 0.6 * big, 0.75 * big, y0 + 0.15), (-L * 0.1, 0.55 * big, 0.68 * big, y0 + 0.1),
                              (-L * 0.45, 0.15 * big, 0.25 * big, y0 + 0.35)], 10, fab))
        body.merge(box(1.15 * big, 0.04, L * 0.9, second, center=(0.0, y0 - 0.2, -0.1)))  # a cheat line
        cab_z = L * 0.12
        if variant == "biplane":
            body.merge(box(0.7, 0.12, 0.7, "leather_dark", center=(0.0, y0 + 0.62, cab_z - 0.4)))  # open cockpit
            body.merge(box(0.6, 0.25, 0.05, "glass", center=(0.0, y0 + 0.8, cab_z - 0.05)))       # windscreen
            m.meta["cockpit"] = [0.0, y0 + 1.1, cab_z - 0.4]
        else:
            body.merge(box(1.0 * big, 0.55 * big, 1.5 * big, "glass", center=(0.0, y0 + 0.55 * big, cab_z),
                           top=(0.9, 0.6)))
            m.meta["cockpit"] = [0.0, y0 + 0.7 * big, cab_z]
        span = spec_span(variant)
        chord = 1.5 * big
        if variant in ("highwing", "floatplane"):
            wy = y0 + 0.85 * big
            w = wing(chord, chord * 0.85, span / 2, 0.05, 0.16, paint, tip_mat=second)
            body.merge(_pair(w, 0.0, wy, cab_z + chord * 0.55, math.radians(2)))
            for sx in (-1, 1):  # struts from the wing to the fuselage's foot
                a, b = (sx * 0.5 * big, y0 - 0.45 * big, cab_z), (sx * span * 0.3, wy - 0.02, cab_z - 0.2)
                body.merge(_strut(a, b, 0.05, "metal"))
        elif variant == "lowwing":
            wy = y0 - 0.45
            w = wing(chord * 1.1, chord * 0.65, span / 2, 0.4, 0.2, paint, tip_mat=second)
            body.merge(_pair(w, 0.0, wy, cab_z + chord * 0.6, math.radians(5)))
        else:  # two wings and the struts between them
            for wy, k in ((y0 - 0.35, 0.95), (y0 + 1.15, 1.0)):
                w = wing(chord, chord, span / 2 * k, 0.15, 0.12, "doped_fabric", tip_mat=paint)
                body.merge(_pair(w, 0.0, wy, cab_z + chord * 0.8 + (0.3 if wy > y0 else 0.0)))
            for sx in (-1, 1):
                for x in (sx * span * 0.33,):
                    for dz in (0.1, -0.9):
                        body.merge(_strut((x, y0 - 0.3, cab_z + dz + 0.6), (x, y0 + 1.12, cab_z + dz + 0.9), 0.04, "oak"))
                body.merge(_strut((sx * 0.3, y0 + 0.4, cab_z + 0.7), (sx * 0.45, y0 + 1.12, cab_z + 0.9), 0.04, "metal"))
                body.merge(_strut((sx * 0.3, y0 - 0.3, cab_z + 0.6), (sx * span * 0.33, y0 + 1.1, cab_z - 0.1),
                                  0.012, "steel"))  # a flying wire
        _tail(m, body, -L * 0.4, y0 + 0.25, 1.3 * big, 1.3 * big, 1.5 * big, 0.9 * big, fab, second, band)
        cowl = "gunmetal" if variant == "biplane" else paint
        body.merge(cylinder(0.42 * big, 0.36 * big, 0.6, cowl, 10, "z", (0.0, y0, L * 0.5 + 0.1)))
        _add_prop(m, "prop_0", _propeller(1.0 * big, 2 if variant != "lowwing" else 3), (0.0, y0, L * 0.5 + 0.45), spin)
        if variant == "floatplane":
            for sx in (-1, 1):
                fl = _fuselage([(4.8, 0.05, 0.05, 0.25), (4.0, 0.3, 0.3, 0.32), (1.0, 0.38, 0.35, 0.35),
                                (-2.5, 0.3, 0.25, 0.4), (-4.0, 0.08, 0.08, 0.45)], 8, "air_skin")
                body.merge(fl.transformed(translate(sx * 1.4, 0.0, 0.0)))
                for dz in (1.6, -0.8):
                    body.merge(_strut((sx * 1.4, 0.6, dz), (sx * 0.55, y0 - 0.6, dz * 0.6), 0.06, "metal"))
            m.meta["waterline"] = 0.3
        elif variant == "biplane":
            _gear(body, [(0.75, L * 0.25, y0 - 0.5), (-0.75, L * 0.25, y0 - 0.5)], 0.35, "oak")
            body.merge(box(0.05, 0.25, 0.3, "gunmetal", center=(0.0, y0 + 0.1 - 0.1, -L * 0.45)))  # tailskid
        else:
            _gear(body, [(0.0, L * 0.38, y0 - 0.4), (1.1, -0.2, y0 - 0.5), (-1.1, -0.2, y0 - 0.5)], 0.25)
    elif variant == "flying_boat":
        L = 18.0
        hull = _fuselage([(9.0, 0.3, 0.4, 1.8), (7.5, 1.3, 1.4, 2.1), (3.0, 1.6, 1.8, 2.4), (-2.0, 1.5, 1.7, 2.6),
                          (-6.0, 0.9, 1.2, 3.0), (-9.0, 0.25, 0.4, 3.6)], 10, paint,
                         seg_mats=["air_skin", None, None, None, None])
        body.merge(hull)
        body.merge(box(2.6, 0.5, 9.0, "antifoul", center=(0.0, 0.45, 2.0), top=(0.55, 1.0)))  # the planing bottom
        body.merge(box(1.6, 0.5, 1.2, "glass", center=(0.0, 3.9, 6.2), top=(0.8, 0.6)))
        _windows(body, -4.0, 3.5, 2.7, 1.58, 7)
        wy = 4.4
        w = wing(3.2, 1.8, 14.0, 0.4, 0.35, paint, tip_mat=second)
        body.merge(_pair(w, 0.0, wy, 3.2, math.radians(1)))
        body.merge(box(1.2, 0.9, 3.0, paint, center=(0.0, wy - 0.45, 1.8)))  # pylon
        for k, sx in enumerate((-1, 1)):
            x = sx * 4.0
            body.merge(cylinder(0.75, 0.5, 4.0, paint, 10, "z", (x, wy + 0.1, 3.0)))
            _add_prop(m, f"prop_{k}", _propeller(1.8, 3), (x, wy + 0.1, 5.2), spin)
            fl = _fuselage([(1.2, 0.05, 0.05, 0.6), (0.5, 0.3, 0.3, 0.65), (-1.0, 0.08, 0.1, 0.75)], 8, paint)
            body.merge(fl.transformed(translate(sx * 12.5, 0.0, 1.8)))
            body.merge(_strut((sx * 12.5, 0.9, 1.8), (sx * 12.5, wy - 0.1, 1.8), 0.06, "metal"))
        _tail(m, body, -7.5, 3.4, 3.4, 2.6, 4.0, 1.8, paint, second, band, 0.2)
        m.meta["cockpit"] = [0.0, 4.0, 6.0]
        m.meta["waterline"] = 0.9
    elif variant == "glider":
        L = 8.0
        body.merge(_fuselage([(4.0, 0.08, 0.1, 0.8), (3.2, 0.33, 0.42, 0.85), (1.5, 0.36, 0.48, 0.85),
                              (-0.5, 0.2, 0.3, 0.95), (-4.0, 0.06, 0.1, 1.15)], 10, "air_white"))
        body.merge(sphere(0.38, "glass", 3, 10, (0.0, 1.15, 2.0), (0.85, 0.75, 3.0), hemisphere=True))
        w = wing(1.0, 0.45, 8.0, 0.25, 0.12, "air_white", tip_mat=paint)
        body.merge(_pair(w, 0.0, 1.25, 1.0, math.radians(3)))
        _tail(m, body, -3.6, 1.15, 1.3, 1.0, 1.4, 0.6, "air_white", paint, band, 0.08)
        body.merge(_wheel(0.18).transformed(translate(0.0, 0.18, 0.9)))
        m.meta["cockpit"] = [0.0, 1.35, 1.9]
    elif variant == "fighter":
        L = 15.0
        f = L / 14.0
        body.merge(_fuselage([(7.0 * f, 0.03, 0.03, 2.0), (5.6 * f, 0.38, 0.36, 2.0), (3.4 * f, 0.62, 0.66, 2.05),
                              (0.5 * f, 0.85, 0.8, 2.05), (-3.0 * f, 0.88, 0.72, 2.0), (-5.6 * f, 0.66, 0.6, 2.0),
                              (-7.0 * f, 0.52, 0.5, 2.0)], 10, paint))
        body.merge(sphere(0.5, "glass", 3, 10, (0.0, 2.5, 2.9 * f), (0.8, 0.85, 2.6), hemisphere=True))
        for sx in (1, -1):
            body.merge(box(0.45, 0.7, 2.8 * f, {"default": paint, "front": "gunmetal"},
                           center=(sx * 0.95, 1.9, 0.6 * f), top=(0.8, 1.0)))
        body.merge(cylinder(0.5, 0.42, 0.7, "gunmetal", 10, "z", (0.0, 2.0, -7.3 * f), cap_mats=("heat", "gunmetal")))
        w = wing(5.2 * f, 1.3 * f, 4.4 * f, 3.0 * f, 0.18, paint, tip_mat=second)
        body.merge(_pair(w, 0.7, 1.85, 1.8 * f, math.radians(-2)))
        _tail(m, body, -5.2 * f, 2.5, 2.4 * f, 2.6 * f, 2.2 * f, 1.8 * f, paint, second, band, 0.12)
        _gear(body, [(0.0, 4.2 * f, 1.6), (1.4, -1.0, 1.6), (-1.4, -1.0, 1.6)], 0.33)
        m.meta["cockpit"] = [0.0, 2.75, 3.1 * f]
    elif variant in ("airliner", "cargo"):
        cargo = variant == "cargo"
        L = 30.0 if cargo else 38.0
        R = 2.4 if cargo else 2.0
        y0 = R + (1.4 if cargo else 1.7)
        body.merge(_fuselage([(L * 0.5, 0.25, 0.25, y0 - R * 0.35), (L * 0.46, R * 0.75, R * 0.7, y0 - R * 0.15),
                              (L * 0.38, R, R, y0), (-L * 0.25, R, R, y0),
                              (-L * 0.45, R * 0.45, R * 0.55, y0 + (R * 0.6 if cargo else R * 0.45)),
                              (-L * 0.5, 0.25, 0.3, y0 + R * 0.8)], 12, "air_white" if not cargo else paint))
        if not cargo:
            body.merge(box(R * 2.03, 0.35, L * 0.75, paint, center=(0.0, y0 - 0.4, 0.0)))  # a cheat line
            _windows(body, -L * 0.3, L * 0.35, y0 + 0.4, R * 0.99, 26, 0.3)
        body.merge(box(R * 1.1, 0.45, 0.8, "glass", center=(0.0, y0 + R * 0.35, L * 0.45 - 0.2), top=(0.8, 0.5)))
        if cargo:  # high wing, four props, a rear ramp
            wy = y0 + R * 0.95
            w = wing(4.6, 2.6, 19.5, 0.5, 0.5, paint, tip_mat=second)
            body.merge(_pair(w, 0.0, wy, 3.0, math.radians(-1)))
            k = 0
            for sx in (-1, 1):
                for x in (6.0, 11.0):
                    body.merge(cylinder(0.8, 0.55, 4.0, paint, 10, "z", (sx * x, wy - 0.3, 2.4)))
                    _add_prop(m, f"prop_{k}", _propeller(2.0, 4), (sx * x, wy - 0.3, 4.6), spin + k)
                    k += 1
            ramp = box(R * 1.4, 0.2, 5.0, "tread_plate", center=(0.0, 0.0, -2.5))
            m.add("ramp", ramp, (0.0, y0 - R * 0.85, -L * 0.25), parent="body")
            H.joint(m, "ramp", "x", 0.0, 0.5)
            for sx in (-1, 1):  # gear pods
                body.merge(box(1.0, 1.4, 4.0, paint, center=(sx * (R + 0.3), y0 - R * 0.6, 0.0)))
            _gear(body, [(0.0, L * 0.38, y0 - R), (R + 0.3, 0.5, y0 - R * 0.9), (-R - 0.3, 0.5, y0 - R * 0.9)], 0.55)
            _tail(m, body, -L * 0.46, y0 + R * 0.7, 6.5, 5.0, 7.5, 3.2, paint, second, band, 0.35)
        else:  # low swept wing, two engines under it
            wy = y0 - R * 0.6
            w = wing(6.5, 1.6, 16.5, 6.0, 0.5, "air_white", tip_mat=paint)
            body.merge(_pair(w, R * 0.7, wy, 3.5, math.radians(5)))
            for k, sx in enumerate((-1, 1)):
                x = sx * 5.8
                nac = loft([ring((x, wy - 1.1, 3.3), 0.95, 0.95, 12, "z"), ring((x, wy - 1.1, 2.5), 1.05, 1.05, 12, "z"),
                            ring((x, wy - 1.1, 0.0), 0.7, 0.75, 12, "z")], paint, cap_mats=("gunmetal", "gunmetal"))
                body.merge(nac)
                _add_prop(m, f"prop_{k}", _propeller(0.85, 12, "chrome"), (x, wy - 1.1, 3.0), spin)  # the fan
            _gear(body, [(0.0, L * 0.38, y0 - R), (2.6, 0.3, wy), (-2.6, 0.3, wy)], 0.6)
            _tail(m, body, -L * 0.42, y0 + R * 0.6, 7.0, 5.0, 6.5, 3.0, paint, second, band, 0.35)
        m.meta["cockpit"] = [0.0, y0 + R * 0.3, L * 0.43]
    else:
        raise ValueError(variant)
    return m


def spec_span(kind):
    return craft.AIRCRAFT[kind]["span"]


def _strut(a, b, r, mat):
    """A round strut from point a to point b."""
    dx, dy, dz = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    c = cylinder(r, r, length, mat, 5, "y", (0.0, 0.0, 0.0))
    yaw = math.atan2(dx, dz)
    pitch = math.atan2(math.hypot(dx, dz), dy)
    return c.transformed(translate((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2), rot_y(yaw), rot_x(pitch))


# --------------------------------------------------------------------------- rotorcraft

def helicopter(variant="light_heli", seed=0, paint="auto", spin=0.0, tilt=0.0):
    """A helicopter, the autogyro or the VTOL (see the module doc). spin: rotors' and props' turn in radians;
    tilt: the VTOL's nacelles (0 up for hovering, pi/2 forward for flying)."""
    m, rng, paint, second, band = _model(variant, seed, paint)
    body = Mesh()
    m.add("body", body)
    if variant == "light_heli":
        body.merge(sphere(1.0, "glass", 4, 10, (0.0, 1.45, 0.9), (0.85, 0.85, 1.05)))
        body.merge(_fuselage([(0.6, 0.85, 0.75, 1.35), (-0.9, 0.8, 0.8, 1.45), (-1.5, 0.35, 0.4, 1.7),
                              (-5.6, 0.12, 0.15, 1.85)], 10, paint))
        body.merge(box(0.7, 0.5, 1.2, paint, center=(0.0, 2.25, -0.4), top=(0.7, 0.7)))       # the engine fairing
        for sx in (-1, 1):
            body.merge(box(0.08, 0.08, 2.8, "metal", center=(sx * 0.9, 0.05, 0.2)))             # skids
            for dz in (0.9, -0.6):
                body.merge(_strut((sx * 0.9, 0.05, dz), (sx * 0.5, 0.95, dz), 0.04, "metal"))
        body.merge(wing(0.6, 0.45, 0.9, 0.3, 0.06, paint, tip_mat=second).transformed(
            translate(0.0, 1.85, -5.0), rot_z(math.pi / 2)))
        _code(body, (0.37, 1.5, -1.2), (0.0, 0.0, -1.0), 0.28, band)
        _add_rotor(m, "rotor", _rotor(4.2, 2, 0.25), (0.0, 2.65, -0.3), spin)
        _add_rotor(m, "tail_rotor", _rotor(0.7, 2, 0.12).transformed(rot_z(math.pi / 2)), (0.2, 1.95, -5.5), spin * 3,
                   axis="x")
        m.meta["cockpit"] = [0.25, 1.6, 1.1]
    elif variant in ("utility_heli", "tandem_heli"):
        tandem = variant == "tandem_heli"
        L = 16.0 if tandem else 11.0
        y0 = 1.9
        body.merge(_fuselage([(L * 0.5, 0.5, 0.6, y0), (L * 0.42, 1.2, 1.1, y0 + 0.1), (L * 0.25, 1.35, 1.25, y0 + 0.2),
                              (-L * 0.25, 1.35, 1.25, y0 + 0.2),
                              (-L * 0.45, 0.6 if tandem else 0.4, 0.8 if tandem else 0.5, y0 + 0.5)], 10, paint))
        body.merge(box(1.6, 0.7, 1.0, "glass", center=(0.0, y0 + 0.5, L * 0.43), top=(0.85, 0.6)))
        _windows(body, -L * 0.2, L * 0.25, y0 + 0.35, 1.34, 5 if tandem else 3, 0.45)
        body.merge(box(0.05, 1.3, 1.6, second, center=(1.36, y0 - 0.05, 0.0)))                  # the sliding door
        if tandem:
            body.merge(box(1.0, 2.0, 2.6, paint, center=(0.0, y0 + 2.0, -L * 0.42), top=(0.7, 0.8)))   # rear pylon
            _add_rotor(m, "rotor", _rotor(9.1, 3, 0.55), (0.0, y0 + 1.7, L * 0.38), spin)
            _add_rotor(m, "rotor_rear", _rotor(9.1, 3, 0.55), (0.0, y0 + 3.1, -L * 0.42), -spin + 0.5)
            _gear(body, [(1.4, L * 0.3, y0 - 0.9), (-1.4, L * 0.3, y0 - 0.9), (1.4, -L * 0.3, y0 - 0.9),
                         (-1.4, -L * 0.3, y0 - 0.9)], 0.5)
            _code(body, (1.36, y0 + 0.8, -L * 0.35), (0.0, 0.0, -1.0), 0.5, band)
        else:
            body.merge(box(1.4, 0.8, 3.5, paint, center=(0.0, y0 + 1.5, 0.3), top=(0.8, 0.8)))      # engines
            body.merge(_fuselage([(-L * 0.45, 0.4, 0.5, y0 + 0.5), (-L * 1.05, 0.15, 0.2, y0 + 1.0)], 8, paint))
            fin = wing(1.4, 0.8, 1.8, 0.6, 0.12, paint, tip_mat=second)
            body.merge(fin.transformed(translate(0.0, y0 + 1.1, -L * 0.98), rot_z(math.pi / 2)))
            _add_rotor(m, "rotor", _rotor(8.2, 4, 0.5), (0.0, y0 + 2.0, 0.3), spin)
            _add_rotor(m, "tail_rotor", _rotor(1.5, 4, 0.2).transformed(rot_z(math.pi / 2)), (0.25, y0 + 1.8, -L * 1.0),
                       spin * 3, axis="x")
            _gear(body, [(0.0, L * 0.38, y0 - 0.9), (1.5, -L * 0.15, y0 - 0.9), (-1.5, -L * 0.15, y0 - 0.9)], 0.4)
            _code(body, (0.2, y0 + 0.7, -L * 0.7), (0.0, 0.0, -1.0), 0.35, band)
        m.meta["cockpit"] = [0.4, y0 + 0.6, L * 0.4]
    elif variant == "gyrocopter":
        body.merge(_fuselage([(1.4, 0.1, 0.12, 0.95), (0.9, 0.4, 0.45, 1.0), (-0.6, 0.38, 0.5, 1.05),
                              (-1.0, 0.25, 0.35, 1.15)], 10, paint))
        body.merge(box(0.6, 0.35, 0.05, "glass", center=(0.0, 1.55, 0.8)))
        body.merge(box(0.12, 2.0, 0.12, "steel", center=(0.0, 2.0, -0.6)))                       # the mast
        body.merge(box(0.1, 0.1, 2.6, "steel", center=(0.0, 0.5, -1.6)))                         # keel to the tail
        body.merge(wing(0.9, 0.7, 1.0, 0.3, 0.06, paint, tip_mat=second).transformed(
            translate(0.0, 0.55, -2.4), rot_z(math.pi / 2)))
        body.merge(cylinder(0.25, 0.2, 0.6, "gunmetal", 8, "z", (0.0, 1.3, -1.1)))
        _gear(body, [(0.0, 1.1, 0.7), (0.8, -0.4, 0.8), (-0.8, -0.4, 0.8)], 0.22)
        _add_rotor(m, "rotor", _rotor(4.2, 2, 0.2), (0.0, 3.05, -0.6), spin)
        _add_prop(m, "prop_0", _propeller(0.85, 3).transformed(rot_y(math.pi)), (0.0, 1.3, -1.5), -spin)
        m.meta["cockpit"] = [0.0, 1.5, 0.4]
    elif variant == "vtol":
        L = 16.0
        y0 = 2.0
        body.merge(_fuselage([(L * 0.5, 0.3, 0.3, y0), (L * 0.38, 1.3, 0.9, y0 + 0.1), (0.0, 1.8, 1.3, y0 + 0.25),
                              (-L * 0.3, 1.5, 1.2, y0 + 0.3), (-L * 0.5, 0.6, 0.6, y0 + 0.6)], 8, "hull_plate"))
        body.merge(box(1.6, 0.6, 2.2, "glass", center=(0.0, y0 + 0.85, L * 0.33), top=(0.6, 0.7)))
        w = wing(3.0, 2.2, 4.2, 0.6, 0.3, "hull_plate", tip_mat=second)
        body.merge(_pair(w, 1.2, y0 + 0.7, 1.2))
        for sx in (-1, 1):  # twin fins
            fin = wing(2.0, 1.0, 1.8, 0.9, 0.15, "hull_plate_dark", tip_mat=second)
            body.merge(fin.transformed(translate(sx * 1.0, y0 + 1.0, -L * 0.38), rot_z(math.pi / 2 + sx * 0.3)))
        _code(body, (1.81, y0 + 0.3, -2.0), (0.0, 0.0, -1.0), 0.45, band)
        for k, sx in enumerate((-1, 1)):
            nac = Mesh()
            nac.merge(cylinder(0.75, 0.75, 3.2, "hull_plate_dark", 10, "z", (0.0, 0.0, 0.0),
                               cap_mats=("engine_glow", "gunmetal")))
            name = "nacelle_l" if sx > 0 else "nacelle_r"
            m.add(name, nac, (sx * 5.6, y0 + 0.75, 0.6), (-math.pi / 2 + tilt, 0.0, 0.0), parent="body")
            H.joint(m, name, "x", -math.pi / 2, 0.0)
            _add_prop(m, f"prop_{k}", _propeller(2.2, 3), (0.0, 0.0, 1.75), spin + k, parent=name)
        _gear(body, [(0.0, L * 0.35, y0 - 1.0), (1.6, -1.0, y0 - 1.0), (-1.6, -1.0, y0 - 1.0)], 0.4)
        m.meta["cockpit"] = [0.0, y0 + 0.9, L * 0.35]
    else:
        raise ValueError(variant)
    return m


# --------------------------------------------------------------------------- lighter than air

def lighter(variant="balloon", seed=0, paint="auto", spin=0.0, burn=False):
    """The airship or the hot-air balloon (see the module doc); burn: the balloon's flame lit."""
    m, rng, paint, second, band = _model(variant, seed, paint)
    body = Mesh()
    m.add("body", body)
    if variant == "balloon":
        rings = []
        for k in range(13):  # an envelope: a narrow mouth over the burner, swelling to a round crown
            t = k / 12
            y = 3.6 + t * 16.0
            if t < 0.6:
                r = 1.3 + 6.7 * math.sin(t / 0.6 * math.pi / 2) ** 1.4
            else:
                r = 8.0 * math.sqrt(max(0.0, 1.0 - ((t - 0.6) / 0.4) ** 2))
            rings.append(ring((0.0, y, 0.0), max(r, 0.4), max(r, 0.4), 16, "y"))
        env = loft(rings, "envelope", caps=(True, True), cap_mats=("gunmetal", "envelope"))
        body.merge(env)
        body.merge(box(1.4, 1.1, 1.4, {"default": "planks", "top": "oak"}, center=(0.0, 0.55, 0.0)))  # basket
        for sx in (-1, 1):
            for sz in (-1, 1):
                body.merge(_strut((sx * 0.65, 1.1, sz * 0.65), (sx * 1.3, 3.7, sz * 1.3), 0.02, "rope"))
        body.merge(cylinder(0.3, 0.3, 0.4, "steel", 8, "y", (0.0, 2.9, 0.0)))                   # the burner
        flame = sphere(0.4, "fire", 3, 6, (0.0, 3.6, 0.0), (0.7, 1.8, 0.7))
        m.add("flame", flame if burn else Mesh(), (0.0, 0.0, 0.0), parent="body")
        m.meta["cockpit"] = [0.0, 1.7, 0.0]
    elif variant == "airship":
        L, R = 120.0, 12.5
        rings = []
        for k in range(14):
            t = k / 13
            z = L / 2 - t * L
            r = R * (math.sin(math.pi * t) ** 0.55 if 0 < t < 1 else 0.02)
            rings.append(ring((0.0, R + 14.0, z), max(r, 0.2), max(r, 0.2), 14, "z"))
        body.merge(loft(rings, "air_skin" if paint == "air_skin" else "canvas"))
        for a in range(4):  # cruciform fins
            fin = wing(14.0, 8.0, 10.0, 5.0, 0.6, paint, tip_mat=second)
            body.merge(fin.transformed(translate(0.0, R + 14.0, -L * 0.36), rot_z(a * math.pi / 2 + math.pi / 4)))
        body.merge(box(4.0, 3.5, 18.0, {"default": paint, "front": "glass"}, center=(0.0, 3.0, L * 0.12),
                       top=(0.85, 0.9)))  # the gondola
        _windows(body, L * 0.12 - 7.0, L * 0.12 + 7.0, 3.5, 2.02, 8, 1.0)
        body.merge(box(1.5, 10.5, 6.0, "canvas", center=(0.0, 9.0, L * 0.12)))
        for k, (sx, z) in enumerate(((-1, -10.0), (1, -10.0), (-1, 10.0), (1, 10.0))):
            x = sx * 9.0
            body.merge(cylinder(1.3, 0.8, 5.0, paint, 10, "z", (x, 9.0, z)))
            body.merge(_strut((x, 9.0, z), (sx * 2.0, 9.0, z), 0.2, "steel"))
            body.merge(_strut((x, 9.0, z), (sx * 6.0, 15.5, z), 0.15, "steel"))
            _add_prop(m, f"prop_{k}", _propeller(2.3, 3).transformed(rot_y(math.pi)), (x, 9.0, z - 2.8), spin + k)
        _code(body, (R + 0.05, R + 18.0, 10.0), (0.0, 0.0, -1.0), 4.0, band)
        _code(body, (-R - 0.05, R + 18.0, 10.0), (0.0, 0.0, 1.0), 4.0, band)
        m.meta["cockpit"] = [0.0, 3.5, L * 0.12 + 8.5]
    else:
        raise ValueError(variant)
    return m


# --------------------------------------------------------------------------- the airfield

def _strip_bank(b, length, width, deep=8.0):
    """The bank a runway at sea stands on: a flat top a little wider than the runway, sloping sides."""
    x, z, out = width / 2 + 5.0, length / 2 + 8.0, deep * 1.4
    top = [(-x, 0.0, -z), (x, 0.0, -z), (x, 0.0, z), (-x, 0.0, z)]
    foot = [(-x - out, -deep, -z - out), (x + out, -deep, -z - out), (x + out, -deep, z + out),
            (-x - out, -deep, z + out)]
    n = max(1, int(length / 24))
    for k in range(n):                          # in slabs, so that the concrete isn't stretched
        z0, z1 = -z + 2 * z * k / n, -z + 2 * z * (k + 1) / n
        b.poly([(-x, 0.0, z0), (x, 0.0, z0), (x, 0.0, z1), (-x, 0.0, z1)], "concrete", outward=(0.0, -1e6, 0.0))
    for i in range(4):
        a, c = i, (i + 1) % 4
        cut = n if i % 2 else 2

        def at(pts, t, a=a, c=c):
            return tuple(p + (q - p) * t for p, q in zip(pts[a], pts[c]))
        for k in range(cut):
            t0, t1 = k / cut, (k + 1) / cut
            b.poly([at(top, t0), at(top, t1), at(foot, t1), at(foot, t0)], "concrete", outward=(0.0, -deep, 0.0))


def _course_ring(b, size):
    """A ring to fly through, banded in two colours with lamps round it."""
    n, r0, w, d = 24, size / 2, 0.055 * size, 0.05 * size
    rim = [(math.cos(TAU * k / n), math.sin(TAU * k / n)) for k in range(n)]
    for k in range(n):
        (cx, cy), (ex, ey) = rim[k], rim[(k + 1) % n]
        mat = "paint_orange" if (k // 3) % 2 == 0 else "white_paint"
        rows = [(r0, -d / 2), (r0 + w, -d / 2), (r0 + w, d / 2), (r0, d / 2)]
        for (ra, za), (rb, zb) in zip(rows, rows[1:] + rows[:1]):
            mid = ((cx + ex) / 2 * (r0 + w / 2), (cy + ey) / 2 * (r0 + w / 2), 0.0)
            b.poly([(cx * ra, cy * ra, za), (ex * ra, ey * ra, za), (ex * rb, ey * rb, zb), (cx * rb, cy * rb, zb)],
                   mat, outward=mid)
    lamp = 0.03 * size
    for k in range(8):
        a = TAU * (k + 0.5) / 8
        b.merge(box(lamp, lamp, d * 1.5, "lamp_amber", center=((r0 + w * 0.5) * math.cos(a),
                                                               (r0 + w * 0.5) * math.sin(a), 0.0)))


def airfield(variant="runway", seed=0, length=600.0, size=24.0):
    """A piece of an airfield (see the module doc). length: the runway's, strip's or taxiway's, in metres;
    size: how wide a ring is inside."""
    m = H.model(f"aircraft_{variant}_{seed}", "airfield", LAYOUT, variant=variant)
    b = Mesh()
    m.add("body", b)
    if variant == "ring":
        _course_ring(b, size)
        m.meta["size"] = size
    elif variant in ("runway", "taxiway", "strip"):
        w = 15.0 if variant == "taxiway" else 30.0
        if variant == "strip":
            _strip_bank(b, length, w)
        step = 30.0
        n = max(1, int(length / step))
        for k in range(n):
            z0 = -length / 2 + k * step
            b.poly([(-w / 2, 0.02, z0), (-w / 2, 0.02, z0 + step), (w / 2, 0.02, z0 + step), (w / 2, 0.02, z0)], "runway",
                   outward=(0.0, -1e6, 0.0), uvs=[(0.0, 1.0), (0.0, 0.0), (1.0, 0.0), (1.0, 1.0)])
        for sx in (-1, 1):  # edge lines and lights
            b.merge(box(0.6, 0.01, length, "paint_yellow" if variant == "taxiway" else "white_paint",
                        center=(sx * (w / 2 - 1.0), 0.03, 0.0)))
            for k in range(int(length / 60) + 1):
                b.merge(box(0.3, 0.3, 0.3, "lamp_green" if variant == "taxiway" else "lamp_white",
                            center=(sx * (w / 2 + 1.0), 0.15, -length / 2 + k * 60)))
        if variant != "taxiway":  # threshold bars at each end
            for end in (-1, 1):
                for k in range(8):
                    x = -w / 2 + 3.0 + k * (w - 6.0) / 7
                    b.merge(box(1.6, 0.01, 30.0, "white_paint", center=(x, 0.031, end * (length / 2 - 20.0))))
                for k in range(-3, 4):
                    b.merge(box(0.4, 0.4, 0.4, "lamp_green" if end < 0 else "lamp_red",
                                center=(k * 3.5, 0.2, end * (length / 2 + 1.0))))
        m.meta["length"], m.meta["width"] = length, w
        m.meta["spots"] = {"threshold": [[0.0, 0.0, -length / 2 + 60.0, 0.0]], "far_end": [[0.0, 0.0, length / 2 - 60, math.pi]]}
    elif variant == "helipad":
        b.merge(box(20.0, 0.3, 20.0, "concrete", center=(0.0, 0.15, 0.0)))
        b.merge(box(12.0, 0.02, 12.0, "hull_green", center=(0.0, 0.32, 0.0)))
        for x in (-2.5, 2.5):
            b.merge(box(1.0, 0.03, 7.0, "white_paint", center=(x, 0.34, 0.0)))
        b.merge(box(4.0, 0.03, 1.0, "white_paint", center=(0.0, 0.34, 0.0)))
        for k in range(8):
            a = TAU * k / 8
            b.merge(box(0.4, 0.4, 0.4, "lamp_amber", center=(9.5 * math.cos(a), 0.45, 9.5 * math.sin(a))))
        m.meta["spots"] = {"pad": [[0.0, 0.32, 0.0, 0.0]]}
    elif variant == "hangar":
        W, D, Hh = 40.0, 36.0, 12.0
        rings = []
        for k in range(9):
            a = math.pi * k / 8
            rings.append((W / 2 * math.cos(a), Hh * 0.55 + Hh * 0.45 * math.sin(a)))
        for i in range(len(rings) - 1):
            (x0, y0), (x1, y1) = rings[i], rings[i + 1]
            b.poly([(x0, y0, -D / 2), (x1, y1, -D / 2), (x1, y1, D / 2), (x0, y0, D / 2)], "galvanised",
                   outward=(0.0, 0.0, 0.0))
        for sx in (-1, 1):
            b.merge(box(0.4, Hh * 0.55, D, "galvanised", center=(sx * W / 2, Hh * 0.275, 0.0)))
        back = [(x, y, -D / 2) for x, y in rings] + [(-W / 2, 0.0, -D / 2), (W / 2, 0.0, -D / 2)]
        b.poly(back, "galvanised", outward=(0.0, Hh * 0.4, 0.0))
        for k in range(4):  # the doors, half open
            x = -W / 2 + W * (k + 0.5) / 4 + (k - 1.5) * 1.5
            if k in (1, 2):
                continue
            b.merge(box(W / 4 - 0.2, Hh * 0.55, 0.3, "hull_grey", center=(x, Hh * 0.275, D / 2)))
        b.merge(box(W, 0.1, D, "concrete", center=(0.0, 0.05, 0.0)))
        m.meta["spots"] = {"inside": [[0.0, 0.1, 0.0, 0.0]], "door": [[0.0, 0.0, D / 2 + 6.0, 0.0]]}
    elif variant == "tower":
        b.merge(box(4.0, 14.0, 4.0, "concrete", center=(0.0, 7.0, 0.0)))
        b.merge(box(7.0, 3.2, 7.0, {"default": "glass", "top": "gunmetal", "bottom": "concrete"},
                    center=(0.0, 15.6, 0.0), top=(1.15, 1.15)))
        b.merge(box(7.8, 0.3, 7.8, "gunmetal", center=(0.0, 17.35, 0.0)))
        b.merge(cylinder(0.05, 0.05, 4.0, "steel", 5, "y", (2.0, 19.5, 2.0)))
        b.merge(box(0.3, 0.3, 0.3, "lamp_red", center=(2.0, 21.6, 2.0)))
        b.merge(box(6.0, 3.0, 8.0, "white_paint", center=(0.0, 1.5, -6.0)))
        m.meta["spots"] = {"cab": [[0.0, 14.0, 0.0, 0.0]]}
    elif variant == "windsock":
        b.merge(cylinder(0.08, 0.06, 6.0, "white_paint", 6, "y", (0.0, 3.0, 0.0)))
        sock = Mesh()
        for k in range(5):
            r0, r1 = 0.45 - k * 0.06, 0.45 - (k + 1) * 0.06
            sock.merge(loft([ring((0.0, 0.0, -k * 0.7), r0, r0, 8, "z"), ring((0.0, -0.05 * (k + 1), -(k + 1) * 0.7),
                                                                               r1, r1, 8, "z")],
                            "paint_orange" if k % 2 == 0 else "white_paint", caps=(False, False)))
        m.add("sock", sock, (0.0, 5.7, 0.0), parent="body")
        H.joint(m, "sock", "y", -math.pi, math.pi)
    elif variant == "fuel_pump":
        b.merge(box(1.2, 1.8, 0.8, "paint_red", center=(0.0, 0.9, 0.0)))
        b.merge(box(1.0, 0.5, 0.05, "screen", center=(0.0, 1.4, 0.41)))
        b.merge(cylinder(1.4, 1.4, 6.0, "white_paint", 12, "x", (0.0, 1.5, -3.0)))
        b.merge(box(0.2, 0.2, 2.0, "rubber", center=(0.7, 0.5, 0.9)))
    elif variant == "beacon":
        b.merge(cylinder(0.3, 0.2, 12.0, "galvanised", 6, "y", (0.0, 6.0, 0.0)))
        b.merge(box(1.4, 0.2, 1.4, "gunmetal", center=(0.0, 12.0, 0.0)))
        lamp = Mesh().merge(box(0.6, 0.5, 0.4, "lamp_green", center=(0.0, 0.0, 0.25)))
        lamp.merge(box(0.6, 0.5, 0.4, "lamp_white", center=(0.0, 0.0, -0.25)))
        m.add("lamp", lamp, (0.0, 12.4, 0.0), parent="body")
        H.joint(m, "lamp", "y", 0.0, TAU, spin=True)
    elif variant == "apron_light":
        b.merge(cylinder(0.15, 0.12, 14.0, "galvanised", 6, "y", (0.0, 7.0, 0.0)))
        b.merge(box(2.4, 0.4, 0.8, {"default": "gunmetal", "bottom": "lamp_white"}, center=(0.0, 14.0, 0.3)))
    else:
        raise ValueError(variant)
    return m


# --------------------------------------------------------------------------- clips

def _spin_clips(builder, sym):
    """idle, and run: every propeller and rotor turning (sym: the blades' symmetry angle, so 4 frames loop)."""
    def clips(variant, seed, **params):
        params.pop("spin", None)
        out = {"idle": {"models": [builder(variant, seed, **params)], "fps": 1, "loop": True, "rigid": True},
               "run": {"models": [builder(variant, seed, spin=k * sym / 4, **params) for k in range(4)], "fps": 24,
                       "loop": True, "rigid": True}}
        return out
    return clips


def _balloon_clips(variant, seed, **params):
    out = _spin_clips(lighter, TAU / 3)(variant, seed, **params)
    if variant == "balloon":
        out["burn"] = {"models": [lighter(variant, seed, burn=True), lighter(variant, seed, burn=False)],
                       "fps": 6, "loop": True, "rigid": True}
    return out


_PAINT = {"paint": Param("auto", doc="livery colour", choices=["auto"] + PAINTS)}
register("aircraft", "plane", plane, PLANES, ("vehicle", "aircraft", "air"), LAYOUT,
         clips=_spin_clips(plane, math.pi / 6), params=dict(_PAINT))
register("aircraft", "helicopter", helicopter, ROTORCRAFT, ("vehicle", "aircraft", "air", "rotorcraft"), LAYOUT,
         clips=_spin_clips(helicopter, math.pi), params=dict(_PAINT, tilt=Param(0.0, 0.0, math.pi / 2,
                                                                                 doc="VTOL nacelle tilt (radians)")))
register("aircraft", "lighter", lighter, LIGHTER, ("vehicle", "aircraft", "air"), LAYOUT, clips=_balloon_clips,
         params=dict(_PAINT, burn=Param(False, doc="the balloon's burner lit")))
register("aircraft", "airfield", airfield, AIRFIELD, ("airfield", "prop", "building"), LAYOUT,
         params={"length": Param(600.0, 60.0, 3000.0, doc="runway, strip or taxiway length (m)"),
                 "size": Param(24.0, 6.0, 80.0, doc="how wide a ring is inside (m)")})
