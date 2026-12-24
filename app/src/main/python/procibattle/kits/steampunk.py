"""The steampunk kit: brass, steam and airships. Airships (a sky yacht, a
sky galleon with a walkable deck, a twin-envelope cargo lifter, a gyrocopter
and an ornithopter) whose propellers, rotors and wings move; machines (a
boiler, a beam engine, a spark coil, a calculating engine, a steam hammer, a
furnace, a telescope, an orrery and a clockwork automaton) that run;
buildings (a workshop, a clock tower, a mooring mast, a gas holder, a
chimney stack and an airship dock); props such as gas lamps, pipes, a steam
vent, gears, luggage, a workbench, an armchair, a horn gramophone, a long-case
clock and a drafting table; steam vehicles (a carriage, a traction engine and
a high-wheel cycle) whose wheels turn; ground tiles; and patches: a foundry
yard, an airfield and a factory street. Everything is on the "salvage" atlas,
which the wasteland kit shares.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import homes
from . import houses as H
from . import nature as N
from .frost import fin, floor, meta_size

LAYOUT = "salvage"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("steampunk", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _pipe(m, pts, r=0.06, mat="copper", sides=6):
    m.merge(N.limb(pts, [r] * len(pts), mat, sides))


def _gauge(m, c, n, r=0.12):
    """A round gauge on a face: a brass rim and a dial (n: the way it faces, in x or z)."""
    axis = "z" if abs(n[2]) > abs(n[0]) else "x"
    m.merge(cylinder(r, r, 0.04, "brass", 12, axis, c))
    k = 0.021 * (1 if (n[2] if axis == "z" else n[0]) > 0 else -1)
    off = (c[0] + (k if axis == "x" else 0.0), c[1], c[2] + (k if axis == "z" else 0.0))
    m.merge(cylinder(r * 0.85, r * 0.85, 0.005, "gauge_face", 12, axis, off))


def _wheel_gear(r, w, mat="gear_brass", teeth=12, axis="y"):
    """A gear: a toothed disc with the gear picture on its faces."""
    g = cylinder(r, r, w, "brass", teeth * 2, "y", (0.0, 0.0, 0.0), cap_mats=(mat, mat))
    for k in range(teeth):
        a = TAU * k / teeth
        g.merge(box(r * 0.2, w, r * 0.16, "brass", center=(0.0, 0.0, 0.0)).transformed(
            rot_y(a), translate(r * 1.05, 0.0, 0.0)))
    if axis == "x":
        g = g.transformed(rot_z(math.pi / 2))
    elif axis == "z":
        g = g.transformed(rot_x(math.pi / 2))
    return g


def _propeller(r, blades=4, mat="propeller_wood"):
    """A propeller turning about z, its hub at the origin."""
    p = Mesh()
    for k in range(blades):
        blade = box(r * 0.22, r, 0.04, mat, center=(0.0, r * 0.55, 0.0), top=(0.55, 1.0))
        p.merge(blade.transformed(rot_z(TAU * k / blades), rot_y(0.25)))
    p.merge(cylinder(r * 0.12, r * 0.04, r * 0.3, "brass", 8, "z", (0.0, 0.0, 0.08)))
    return p


def _envelope(length, r, mat="envelope_tan", trim="brass_plate"):
    """A cigar-shaped gas envelope lying along z, centred on the origin."""
    prof = [(0.0, 0.0), (r * 0.45, length * 0.04), (r * 0.8, length * 0.14), (r, length * 0.32), (r, length * 0.6),
            (r * 0.85, length * 0.8), (r * 0.45, length * 0.95), (0.0, length)]
    e = S.lathe(prof, 14, mat).transformed(translate(0.0, 0.0, -length / 2), rot_x(math.pi / 2))
    e.merge(S.lathe([(0.0, 0.0), (r * 0.2, length * 0.015), (r * 0.2, length * 0.03), (0.0, length * 0.035)], 10,
                    trim).transformed(translate(0.0, 0.0, length / 2 - length * 0.02), rot_x(math.pi / 2)))
    for s in (-1, 1):                                                  # the tail fins
        fin(e, [(0.0, s * r * 0.75, -length * 0.3), (0.0, s * r * 0.75, -length * 0.5),
                (0.0, s * r * 1.55, -length * 0.52), (0.0, s * r * 1.45, -length * 0.38)], "envelope_red")
        fin(e, [(s * r * 0.75, 0.0, -length * 0.3), (s * r * 0.75, 0.0, -length * 0.5),
                (s * r * 1.55, 0.0, -length * 0.52), (s * r * 1.45, 0.0, -length * 0.38)], "envelope_red")
    for k in range(5):                                                 # brass bands
        z = -length * 0.3 + k * length * 0.15
        e.merge(cylinder(r * 1.01 * (0.97 if k in (0, 4) else 1.0), r * 1.01, 0.12, trim, 14, "z", (0.0, 0.0, z)))
    return e


def _rigging(m, top, bottom_pts, mat="rope"):
    for p in bottom_pts:
        m.merge(N.limb([p, (p[0] * 0.6, top, p[2] * 0.9)], [0.015, 0.015], mat, 3))


# --------------------------------------------------------------------------- airships

AIRSHIPS = ["sky_yacht", "sky_galleon", "cargo_lifter", "gyrocopter", "ornithopter"]


def airship(variant="sky_yacht", seed=0):
    """Airships resting on the ground (their keels at y = 0). Propellers and
    rotors spin and the ornithopter's wings beat in "fly"; meta["hover"] is
    a good cruising height. Sockets: "helm" (the pilot's place), "mooring"
    at the nose, and "deck" on the galleon."""
    rng = _rng("airship", variant, seed)
    m = _model(f"steampunk_{variant}_{seed}", "vehicle", hover=0.0)
    b = Mesh()
    m.add("body", b)
    props = []
    env = rng.pick(["envelope_tan", "envelope_red"])
    with uv_density(1.0):
        if variant == "sky_yacht":
            L, r, gy = 14.0, 2.4, 3.6
            b.merge(_envelope(L, r, env).transformed(translate(0.0, gy + 1.0 + r, 0.0)))
            hull = box(1.6, 0.9, 5.0, "mahogany", center=(0.0, 0.45, 0.0), top=(1.25, 1.0))
            b.merge(hull)
            fin(b, [(-0.8, 0.0, 2.5), (0.8, 0.0, 2.5), (1.0, 0.9, 2.5), (0.0, 0.9, 3.6), (-1.0, 0.9, 2.5)], "mahogany")
            b.merge(box(2.0, 0.06, 6.0, "planks", center=(0.0, 0.93, 0.5)))
            b.merge(box(1.6, 1.4, 1.8, "brass_plate", center=(0.0, 1.66, -1.2)))           # the cabin
            for s in (-1, 1):
                fin(b, [(s * 0.81, 1.5, -1.8), (s * 0.81, 1.5, -1.3), (s * 0.81, 1.9, -1.3), (s * 0.81, 1.9, -1.8)],
                    "porthole")
                b.merge(box(0.04, 0.04, 5.0, "brass", center=(s * 0.98, 1.6, 0.8)))
                for z in (-1.6, 0.0, 1.6, 3.2):
                    b.merge(box(0.04, 0.66, 0.04, "brass", center=(s * 0.98, 1.27, z)))
                b.merge(N.limb([(s * 0.9, 1.2, -2.0), (s * 1.6, 1.4, -2.6)], [0.05, 0.04], "brass", 5))
                props.append((f"prop_{'l' if s > 0 else 'r'}", (s * 1.6, 1.4, -2.75), 0.9))
            _rigging(b, gy + 1.2, [(sx * 0.95, 1.6, z) for sx in (-1, 1) for z in (-2.0, 0.5, 2.8)])
            b.merge(cylinder(0.25, 0.25, 0.9, "boiler_iron", 10, "y", (0.0, 1.4, -2.3)))
            asm.add_socket(m, "helm", (0.0, 0.96, 1.8), (0.0, 0.0, 1.0), part="body", kind="seat")
            asm.add_socket(m, "mooring", (0.0, gy + 1.0 + r, L / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="mooring")
            m.meta.update(hover=40.0, crew=2)
        elif variant == "sky_galleon":
            L, r, gy = 30.0, 4.2, 6.0
            b.merge(_envelope(L, r, env).transformed(translate(0.0, gy + 2.0 + r, 0.0)))
            deck = 2.2
            hull = box(4.0, deck, 14.0, "dark_wood", center=(0.0, deck / 2, 0.0), top=(1.3, 1.0))
            b.merge(hull)
            fin(b, [(-2.0, 0.0, 7.0), (2.0, 0.0, 7.0), (2.6, deck, 7.0), (0.0, deck + 0.3, 10.0), (-2.6, deck, 7.0)],
                "dark_wood")
            b.merge(box(5.2, 0.1, 16.0, "planks", center=(0.0, deck + 0.05, 1.0)))
            for s in (-1, 1):
                b.merge(box(0.08, 0.8, 16.0, "dark_wood", center=(s * 2.6, deck + 0.4, 1.0)))
                xs = s * (2.0 * (1.0 + 0.3 * 1.5 / deck) + 0.01)           # the hull's side 1.5 m up
                for z in (-4.0, 0.0, 4.0):
                    fin(b, [(xs, 1.2, z - 0.3), (xs, 1.2, z + 0.3), (xs, 1.8, z + 0.3), (xs, 1.8, z - 0.3)], "porthole")
                b.merge(N.limb([(s * 2.4, deck + 0.6, -3.0), (s * 4.4, deck + 1.0, -3.0)], [0.12, 0.1], "brass", 6))
                b.merge(cylinder(0.6, 0.5, 2.4, "boiler_iron", 10, "z", (s * 4.4, deck + 1.0, -3.4)))
                props.append((f"prop_{'l' if s > 0 else 'r'}", (s * 4.4, deck + 1.0, -4.75), 1.6))
            b.merge(box(4.0, 2.4, 3.6, "brass_plate", center=(0.0, deck + 1.2, -5.0)))    # the stern castle
            b.merge(box(4.4, 0.15, 4.0, "dark_wood", center=(0.0, deck + 2.47, -5.0)))
            for x in (-1.2, 0.0, 1.2):
                fin(b, [(x - 0.3, deck + 1.0, -3.19), (x + 0.3, deck + 1.0, -3.19), (x + 0.3, deck + 1.8, -3.19),
                        (x - 0.3, deck + 1.8, -3.19)], "window_old")
            b.merge(cylinder(0.5, 0.5, 4.0, "smokebox", 10, "y", (0.0, deck + 2.0, -1.5)))     # the funnel
            b.merge(cylinder(0.6, 0.6, 0.2, "brass", 10, "y", (0.0, deck + 4.0, -1.5)))
            props.append(("prop_stern", (0.0, 1.5, -7.3), 1.3))
            _rigging(b, gy + 2.3, [(sx * 2.6, deck + 0.8, z) for sx in (-1, 1) for z in (-6.0, -2.0, 2.0, 6.0)])
            b.merge(cylinder(0.5, 0.5, 0.1, "dark_wood", 10, "z", (0.0, deck + 1.0, 8.2)))   # the wheel at the bow
            asm.add_socket(m, "helm", (0.0, deck + 0.1, 7.4), (0.0, 0.0, 1.0), part="body", kind="seat")
            asm.add_socket(m, "deck", (0.0, deck + 0.1, 2.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.add_socket(m, "mooring", (0.0, gy + 2.0 + r, L / 2 + 0.4), (0.0, 0.0, 1.0), part="body", kind="mooring")
            m.meta.update(hover=80.0, crew=12, deck=deck + 0.1, walkable=True)
        elif variant == "cargo_lifter":
            L, r, gy = 16.0, 2.2, 4.2
            for s in (-1, 1):
                b.merge(_envelope(L, r, env).transformed(translate(s * 2.6, gy + r, 0.0)))
            b.merge(box(7.6, 0.4, 0.4, "girder", center=(0.0, gy - 0.1, 0.0)))
            for z in (-4.0, 4.0):
                b.merge(box(7.6, 0.3, 0.3, "girder", center=(0.0, gy - 0.1, z)))
                b.merge(box(0.3, 0.3, 8.0, "girder", center=(0.0, gy - 0.1, 0.0)))
            for sx in (-1, 1):
                for z in (-3.0, 3.0):
                    b.merge(N.limb([(sx * 1.0, gy - 0.2, z), (sx * 0.9, 2.0, z * 0.4)], [0.02] * 2, "rope", 3))
            b.merge(box(2.2, 2.0, 3.2, "crate", center=(0.0, 1.0, 0.0)))                  # the slung load
            b.merge(box(1.4, 1.0, 1.4, "brass_plate", center=(0.0, gy - 0.8, 4.0)))      # the pilot's cab
            fin(b, [(-0.4, gy - 0.9, 4.71), (0.4, gy - 0.9, 4.71), (0.4, gy - 0.5, 4.71), (-0.4, gy - 0.5, 4.71)],
                "porthole")
            for s in (-1, 1):
                props.append((f"prop_{'l' if s > 0 else 'r'}", (s * 4.4, gy - 0.1, -4.3), 1.1))
                b.merge(box(0.6, 0.6, 1.0, "boiler_iron", center=(s * 4.4, gy - 0.1, -3.7)))
                b.merge(box(0.8, 0.2, 0.2, "girder", center=(s * 4.0, gy - 0.1, -3.7)))
            asm.add_socket(m, "helm", (0.0, gy - 1.3, 4.0), (0.0, 0.0, 1.0), part="body", kind="seat")
            asm.add_socket(m, "cargo", (0.0, 2.0, 0.0), (0.0, 1.0, 0.0), part="body", kind="cargo")
            asm.add_socket(m, "mooring", (0.0, gy + r, L / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="mooring")
            m.meta.update(hover=30.0, crew=1)
        elif variant == "gyrocopter":
            b.merge(box(0.12, 0.12, 2.4, "brass", center=(0.0, 0.55, 0.0)))               # the keel
            b.merge(box(0.6, 0.4, 0.7, "leather_quilt", center=(0.0, 0.85, 0.3)))         # the seat
            b.merge(box(0.6, 0.6, 0.08, "leather_quilt", center=(0.0, 1.25, -0.05)))
            b.merge(N.limb([(0.0, 0.6, -0.2), (0.0, 2.2, -0.2)], [0.05, 0.04], "brass", 6))   # the mast
            b.merge(cylinder(0.25, 0.25, 0.6, "copper", 10, "z", (0.0, 0.85, -0.7)))         # the little engine
            for x in (-0.55, 0.55):
                b.merge(N.limb([(0.0, 0.55, 0.3), (x, 0.25, 0.3)], [0.025] * 2, "brass", 4))
                b.merge(H.wheel(0.22, 0.06, "tyre", "brass", spokes=8).transformed(translate(x, 0.22, 0.3)))
            b.merge(H.wheel(0.14, 0.05, "tyre", "brass", spokes=6).transformed(translate(0.0, 0.14, 1.15)))
            b.merge(N.limb([(0.0, 0.55, 1.1), (0.0, 0.14, 1.15)], [0.02] * 2, "brass", 4))
            fin(b, [(0.0, 0.55, -1.2), (0.0, 1.3, -1.35), (0.0, 1.3, -1.0), (0.0, 0.6, -0.9)], "envelope_red")
            rotor = Mesh()
            for k in range(2):
                rotor.merge(box(4.2, 0.03, 0.22, "propeller_wood", center=(0.0, 0.0, 0.0)).transformed(rot_y(k * math.pi / 2 * 2)))
            rotor.merge(cylinder(0.1, 0.1, 0.12, "brass", 8, "y", (0.0, 0.0, 0.0)))
            m.add("rotor", rotor, offset=(0.0, 2.26, -0.2), parent="body")
            H.joint(m, "rotor", "y", 0.0, TAU, spin=TAU / 2 * 2)
            props.append(("prop_stern", (0.0, 0.85, -1.05), 0.55))
            asm.add_socket(m, "helm", (0.0, 1.05, 0.3), (0.0, 0.0, 1.0), part="body", kind="seat")
            m.meta.update(hover=15.0, crew=1)
        elif variant == "ornithopter":
            b.merge(sphere(0.8, "brass_plate", 4, 10, (0.0, 1.2, 0.4), (0.8, 0.75, 1.5)))   # the cockpit pod
            b.merge(sphere(0.55, "glass", 3, 8, (0.0, 1.55, 0.9), (0.8, 0.6, 1.0), hemisphere=True))
            b.merge(N.limb([(0.0, 1.2, -0.6), (0.0, 1.3, -2.8)], [0.25, 0.08], "brass", 8))
            fin(b, [(0.0, 1.3, -2.4), (0.0, 2.0, -2.9), (0.0, 2.0, -2.6), (0.0, 1.35, -2.0)], "envelope_red")
            fin(b, [(-0.8, 1.3, -2.8), (0.8, 1.3, -2.8), (0.5, 1.3, -2.3), (-0.5, 1.3, -2.3)], "envelope_red")
            for s in (-1, 1):                                              # skids
                b.merge(N.limb([(s * 0.5, 0.05, 1.2), (s * 0.5, 0.05, -0.8)], [0.04] * 2, "brass", 4))
                for z in (0.8, -0.4):
                    b.merge(N.limb([(s * 0.5, 0.05, z), (s * 0.3, 0.7, z)], [0.03] * 2, "brass", 4))
                wing = Mesh()
                for k in range(4):                                         # ribbed membrane wings
                    tip = (s * (3.6 - k * 0.3), 0.1 - k * 0.05, 0.4 - k * 0.55)
                    wing.merge(N.limb([(0.0, 0.0, 0.3 - k * 0.2), tip], [0.035, 0.015], "brass", 4))
                pts = [(0.0, 0.0, 0.4), (s * 3.6, 0.1, 0.4), (s * 2.7, -0.05, -1.25), (0.0, 0.0, -0.4)]
                fin(wing, pts, "envelope_tan")
                name = "wing_l" if s > 0 else "wing_r"
                m.add(name, wing, offset=(s * 0.55, 1.5, 0.2), parent="body")
                H.joint(m, name, "z", *((-0.35, 0.45) if s > 0 else (-0.45, 0.35)))
            asm.add_socket(m, "helm", (0.0, 1.2, 0.6), (0.0, 0.0, 1.0), part="body", kind="seat")
            m.meta.update(hover=20.0, crew=1)
        else:
            raise ValueError(variant)
        for name, at, r in props:
            m.add(name, _propeller(r, 4 if r > 0.8 else 3), offset=at, parent="body")
            H.joint(m, name, "z", 0.0, TAU, spin=TAU / 2)
    m.meta["props"] = [p[0] for p in props]
    meta_size(m)
    return m


def airship_clips(variant, seed=0):
    return asm.joint_clips(lambda: airship(variant, seed), 8, 12, "fly")


# --------------------------------------------------------------------------- machines

MACHINES = ["boiler", "beam_engine", "spark_coil", "calculating_engine", "steam_hammer", "furnace", "telescope",
            "orrery", "automaton"]


def machine(variant="boiler", seed=0):
    """Steam-age machines that run in "run": a boiler's valve wheel, a beam
    engine's beam and flywheel, a spark coil's arcs, the calculating engine's
    gear columns, the hammer, the furnace door, the telescope, the orrery's
    planets and the automaton's arms and winding key."""
    rng = _rng("machine", variant, seed)
    m = _model(f"steampunk_{variant}_{seed}", "machine")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "boiler":
            b.merge(box(3.2, 0.7, 1.8, "soot_brick", center=(0.0, 0.35, 0.0)))
            b.merge(cylinder(0.85, 0.85, 3.4, "boiler_iron", 14, "x", (0.0, 1.55, 0.0), cap_mats=("rust", "rust")))
            for x in (-1.0, 0.0, 1.0):
                b.merge(cylinder(0.87, 0.87, 0.08, "brass", 14, "x", (x, 1.55, 0.0)))
            fin(b, [(-1.4, 0.15, 0.91), (-0.8, 0.15, 0.91), (-0.8, 0.55, 0.91), (-1.4, 0.55, 0.91)], "furnace_glow")
            b.merge(cylinder(0.25, 0.25, 2.5, "smokebox", 10, "y", (1.3, 3.4, 0.0)))
            b.merge(cylinder(0.32, 0.32, 0.15, "brass", 10, "y", (1.3, 4.7, 0.0)))
            b.merge(cylinder(0.12, 0.08, 0.5, "brass", 8, "y", (-0.6, 2.6, 0.0)))            # the safety valve
            _gauge(b, (0.3, 1.9, 0.86), (0.0, 0.0, 1.0), 0.16)
            _pipe(b, [(-1.7, 1.55, 0.0), (-2.2, 1.55, 0.0), (-2.2, 0.1, 0.0)], 0.08, "copper")
            wheel = Mesh()
            wheel.merge(S.lathe([(0.2, -0.02), (0.22, 0.0), (0.22, 0.03), (0.2, 0.05)], 12, "brass", caps=False,
                                follow=True).transformed(rot_x(math.pi / 2)))
            for k in range(3):
                wheel.merge(box(0.4, 0.025, 0.025, "brass").transformed(rot_z(TAU * k / 6)))
            m.add("valve", wheel, offset=(-0.6, 1.4, 0.98), parent="body")
            H.joint(m, "valve", "z", -1.0, 1.0)
            asm.add_socket(m, "steam", (-0.6, 2.9, 0.0), (0.0, 1.0, 0.0), part="body", kind="emitter")
            asm.add_socket(m, "smoke", (1.3, 4.8, 0.0), (0.0, 1.0, 0.0), part="body", kind="emitter")
            asm.box_collider(m, "body", (-1.7, 0.0, -0.9), (1.7, 2.4, 0.9))
        elif variant == "beam_engine":
            b.merge(box(4.4, 0.4, 1.6, "stone", center=(0.0, 0.2, 0.0)))
            b.merge(cylinder(0.45, 0.45, 2.0, "boiler_iron", 12, "y", (-1.5, 1.4, 0.0), cap_mats=("brass", "brass")))
            for s in (-1, 1):                                              # an A frame of cast iron
                b.merge(N.limb([(s * 0.9, 0.4, -0.6), (0.0, 3.6, -0.6), (s * 0.9, 0.4, -0.6)], [0.1] * 3, "cast_iron", 6))
                b.merge(N.limb([(s * 0.9, 0.4, 0.6), (0.0, 3.6, 0.6), (s * 0.9, 0.4, 0.6)], [0.1] * 3, "cast_iron", 6))
            b.merge(cylinder(0.08, 0.08, 1.4, "steel", 8, "z", (0.0, 3.6, 0.0)))
            for s in (-1, 1):
                b.merge(box(0.3, 1.2, 0.2, "cast_iron", center=(1.6, 1.0, s * 0.5)))
            beam = box(3.6, 0.3, 0.2, "cast_iron", center=(0.0, 0.0, 0.0), top=(1.0, 1.0))
            beam.merge(box(0.5, 0.5, 0.24, "brass", center=(0.0, 0.0, 0.0)))
            beam.merge(N.limb([(-1.5, 0.0, 0.0), (-1.5, -1.2, 0.0)], [0.05] * 2, "steel", 6))   # the piston rod
            beam.merge(N.limb([(1.6, 0.0, 0.0), (1.6, -1.6, 0.0)], [0.06] * 2, "cast_iron", 6))  # the connecting rod
            m.add("beam", beam, offset=(0.0, 3.6, 0.0), parent="body")
            H.joint(m, "beam", "z", -0.18, 0.18)
            fly = Mesh()
            fly.merge(S.lathe([(1.0, -0.08), (1.1, -0.08), (1.1, 0.08), (1.0, 0.08)], 18, "cast_iron", caps=False,
                              follow=True).transformed(rot_z(math.pi / 2)))
            for k in range(6):
                fly.merge(box(0.1, 1.0, 0.06, "cast_iron", center=(0.0, 0.5, 0.0)).transformed(rot_x(TAU * k / 6)))
            fly.merge(cylinder(0.15, 0.15, 0.3, "brass", 8, "x", (0.0, 0.0, 0.0)))
            m.add("flywheel", fly, offset=(1.6, 1.3, 0.0), parent="body")
            H.joint(m, "flywheel", "x", 0.0, TAU, spin=TAU)
            asm.box_collider(m, "body", (-2.2, 0.0, -0.8), (2.2, 2.4, 0.8))
        elif variant == "spark_coil":
            b.merge(cylinder(0.7, 0.8, 0.4, "cast_iron", 12, "y", (0.0, 0.2, 0.0)))
            b.merge(cylinder(0.35, 0.35, 2.2, "copper_coil", 12, "y", (0.0, 1.5, 0.0), cap_mats=("brass", "brass")))
            for y in (0.45, 2.55):
                b.merge(cylinder(0.42, 0.42, 0.1, "brass", 12, "y", (0.0, y, 0.0)))
            b.merge(S.lathe([(0.0, -0.2), (0.6, -0.05), (0.7, 0.0), (0.6, 0.05), (0.0, 0.2)], 14, "copper")
                    .transformed(translate(0.0, 2.9, 0.0)))
            for s in (-1, 1):
                b.merge(N.limb([(s * 0.7, 0.4, 0.0), (s * 0.9, 0.9, 0.0), (s * 0.9, 1.3, 0.0)], [0.03] * 3, "copper", 5))
                b.merge(sphere(0.1, "brass", 3, 8, (s * 0.9, 1.35, 0.0)))
            arcs = Mesh()
            for k in range(4):
                a = TAU * k / 4 + rng.uniform(-0.3, 0.3)
                pts = [(math.cos(a) * 0.7, 0.0, math.sin(a) * 0.7)]
                for j in range(1, 4):
                    rr = 0.7 + j * 0.35
                    pts.append((math.cos(a + rng.uniform(-0.3, 0.3)) * rr, rng.uniform(-0.6, 0.3) * j / 3,
                                math.sin(a + rng.uniform(-0.3, 0.3)) * rr))
                arcs.merge(N.limb(pts, [0.03, 0.025, 0.02, 0.01], "tesla_arc", 3))
            m.add("arcs", arcs, offset=(0.0, 2.9, 0.0), parent="body")
            H.joint(m, "arcs", "y", -1.2, 1.2)
            asm.add_socket(m, "light", (0.0, 3.2, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta["glows"] = True
            asm.box_collider(m, "body", (-0.8, 0.0, -0.8), (0.8, 3.1, 0.8))
        elif variant == "calculating_engine":
            b.merge(box(2.8, 0.3, 1.2, "mahogany", center=(0.0, 0.15, 0.0)))
            b.merge(box(2.8, 0.12, 1.2, "brass_plate", center=(0.0, 2.2, 0.0)))
            for x in (-1.35, 1.35):
                for z in (-0.55, 0.55):
                    b.merge(cylinder(0.05, 0.05, 1.9, "brass", 8, "y", (x, 1.2, z)))
            for i in range(5):                                             # columns of figure wheels
                x = -1.0 + i * 0.5
                b.merge(cylinder(0.03, 0.03, 1.9, "steel", 6, "y", (x, 1.2, 0.0)))
                col = Mesh()
                for j in range(6):
                    col.merge(_wheel_gear(0.17, 0.08, teeth=10).transformed(translate(0.0, 0.4 + j * 0.27, 0.0)))
                m.add(f"column_{i}", col, offset=(x, 0.3, 0.0), parent="body")
                H.joint(m, f"column_{i}", "y", 0.0, TAU, spin=TAU / 5 * (1 if i % 2 else -1))
            crank = Mesh()
            crank.merge(box(0.05, 0.05, 0.4, "brass", center=(0.0, 0.0, 0.2)))
            crank.merge(N.limb([(0.0, 0.0, 0.4), (0.25, 0.0, 0.4)], [0.025] * 2, "mahogany", 6))
            m.add("crank", crank, offset=(1.45, 1.0, 0.0), parent="body")
            H.joint(m, "crank", "x", 0.0, TAU, spin=TAU)
            asm.box_collider(m, "body", (-1.4, 0.0, -0.6), (1.4, 2.3, 0.6))
        elif variant == "steam_hammer":
            b.merge(box(3.0, 0.3, 1.6, "stone", center=(0.0, 0.15, 0.0)))
            for s in (-1, 1):
                b.merge(box(0.4, 4.2, 0.6, "cast_iron", center=(s * 1.1, 2.4, 0.0), top=(0.7, 1.0)))
            b.merge(box(2.8, 0.5, 0.7, "cast_iron", center=(0.0, 4.6, 0.0)))
            b.merge(cylinder(0.4, 0.4, 1.2, "boiler_iron", 12, "y", (0.0, 5.4, 0.0), cap_mats=("brass", "brass")))
            b.merge(box(0.9, 0.6, 0.7, "iron", center=(0.0, 0.6, 0.0), top=(0.8, 0.8)))     # the anvil block
            _pipe(b, [(0.4, 5.6, 0.0), (1.6, 5.6, 0.0), (1.6, 0.3, 0.0)], 0.06)
            ram = Mesh()
            ram.merge(N.limb([(0.0, 0.0, 0.0), (0.0, 2.6, 0.0)], [0.07] * 2, "steel", 8))
            ram.merge(box(0.7, 0.6, 0.6, "iron", center=(0.0, -0.3, 0.0)))
            m.add("ram", ram, offset=(0.0, 1.9, 0.0), parent="body")
            H.joint(m, "ram", "y", -0.6, 0.6, "slide")
            asm.add_socket(m, "anvil", (0.0, 0.9, 0.0), (0.0, 1.0, 0.0), part="body", kind="work")
            asm.box_collider(m, "body", (-1.5, 0.0, -0.8), (1.5, 5.0, 0.8))
        elif variant == "furnace":
            b.merge(box(2.4, 2.6, 2.4, "soot_brick", center=(0.0, 1.3, 0.0), top=(0.8, 0.8)))
            fin(b, [(-0.5, 0.6, 1.21), (0.5, 0.6, 1.21), (0.5, 1.5, 1.21), (-0.5, 1.5, 1.21)], "furnace_glow")
            b.merge(cylinder(0.4, 0.3, 4.0, "soot_brick", 8, "y", (0.0, 4.6, -0.2)))
            b.merge(box(0.2, 0.2, 0.6, "cast_iron", center=(-0.7, 0.4, 1.4)))
            door = Mesh()
            door.merge(box(1.1, 1.0, 0.08, "cast_iron", center=(0.55, 0.5, 0.0)))
            door.merge(N.limb([(0.9, 0.5, 0.06), (0.9, 0.5, 0.2)], [0.025] * 2, "brass", 4))
            m.add("door", door, offset=(-0.55, 0.55, 1.26), parent="body")
            H.joint(m, "door", "y", -1.2, 0.0)
            for _ in range(rng.randrange(3, 6)):
                c = (rng.uniform(0.9, 1.6), rng.uniform(-1.4, 1.4))
                b.merge(N.rock(rng, 0.2, "coal", 0.6, c=c))
            asm.add_socket(m, "light", (0.0, 1.0, 1.5), (0.0, 0.0, 1.0), part="body", kind="light")
            asm.add_socket(m, "smoke", (0.0, 6.7, -0.2), (0.0, 1.0, 0.0), part="body", kind="emitter")
            asm.box_collider(m, "body", (-1.2, 0.0, -1.2), (1.2, 2.6, 1.2))
            m.meta["glows"] = True
        elif variant == "telescope":
            for k in range(3):                                             # a brass tripod
                a = TAU * k / 3
                b.merge(N.limb([(0.0, 1.2, 0.0), (math.cos(a) * 0.7, 0.0, math.sin(a) * 0.7)], [0.035, 0.03], "mahogany", 5))
            b.merge(cylinder(0.1, 0.1, 0.3, "brass", 8, "y", (0.0, 1.3, 0.0)))
            tube = Mesh()
            tube.merge(cylinder(0.12, 0.16, 1.8, "brass", 12, "z", (0.0, 0.0, 0.2), cap_mats=("glass", "glass")))
            tube.merge(cylinder(0.08, 0.08, 0.4, "brass", 10, "z", (0.0, 0.0, -0.85)))
            for z in (-0.4, 0.6):
                tube.merge(cylinder(0.17, 0.17, 0.06, "copper", 12, "z", (0.0, 0.0, z)))
            m.add("tube", tube, offset=(0.0, 1.5, 0.0), rot=(-0.5, 0.0, 0.0), parent="body")
            H.joint(m, "tube", "y", -0.6, 0.6)
        elif variant == "orrery":
            b.merge(cylinder(0.6, 0.7, 0.8, "mahogany", 12, "y", (0.0, 0.4, 0.0)))
            b.merge(cylinder(0.65, 0.65, 0.06, "brass", 12, "y", (0.0, 0.83, 0.0)))
            b.merge(cylinder(0.03, 0.03, 0.6, "brass", 6, "y", (0.0, 1.1, 0.0)))
            b.merge(sphere(0.16, "gold", 4, 10, (0.0, 1.45, 0.0)))
            mats = ["copper", "brass_plate", "copper_patina", "iron", "silver"]
            for i in range(4):
                arm = Mesh()
                r = 0.3 + i * 0.2
                arm.merge(N.limb([(0.0, 0.0, 0.0), (r, 0.0, 0.0), (r, 0.12 - i * 0.03, 0.0)], [0.012] * 3, "brass", 4))
                arm.merge(sphere(0.04 + 0.015 * i, mats[i], 3, 8, (r, 0.16 - i * 0.03, 0.0)))
                if i == 2:
                    arm.merge(sphere(0.02, "silver", 2, 6, (r + 0.1, 0.13, 0.0)))
                m.add(f"planet_{i}", arm, offset=(0.0, 1.1 + i * 0.05, 0.0), rot=(0.0, i * 1.7, 0.0), parent="body")
                H.joint(m, f"planet_{i}", "y", 0.0, TAU, spin=TAU / (i + 1) if i < 2 else TAU / 4 * (4 - i) / 2)
        elif variant == "automaton":
            b.merge(box(0.5, 0.1, 0.4, "cast_iron", center=(0.0, 0.05, 0.0)))
            for s in (-1, 1):
                b.merge(N.limb([(s * 0.14, 0.1, 0.0), (s * 0.14, 0.5, 0.02), (s * 0.15, 0.9, 0.0)], [0.06, 0.05, 0.06],
                               "brass", 6))
                b.merge(sphere(0.07, "copper", 3, 6, (s * 0.14, 0.5, 0.02)))
            b.merge(S.lathe([(0.12, 0.9), (0.26, 1.0), (0.3, 1.3), (0.28, 1.5), (0.18, 1.58)], 10, "brass_plate"))
            b.merge(cylinder(0.06, 0.06, 0.1, "copper", 8, "y", (0.0, 1.62, 0.0)))
            b.merge(sphere(0.16, "brass", 4, 10, (0.0, 1.8, 0.0), (1.0, 1.1, 1.0)))
            for s in (-1, 1):
                b.merge(cylinder(0.045, 0.045, 0.03, "aether_glow", 8, "z", (s * 0.06, 1.83, 0.15)))
            _gauge(b, (0.0, 1.25, 0.29), (0.0, 0.0, 1.0), 0.09)
            for s in (-1, 1):
                arm = Mesh()
                arm.merge(sphere(0.07, "copper", 3, 6, (0.0, 0.0, 0.0)))
                arm.merge(N.limb([(0.0, 0.0, 0.0), (0.03 * s, -0.3, 0.05), (0.0, -0.58, 0.12)], [0.045, 0.04, 0.035],
                                 "brass", 6))
                arm.merge(box(0.08, 0.1, 0.06, "cast_iron", center=(0.0, -0.64, 0.13)))
                name = "arm_l" if s > 0 else "arm_r"
                m.add(name, arm, offset=(s * 0.34, 1.45, 0.0), parent="body")
                H.joint(m, name, "x", -0.8, 0.3)
            key = Mesh()
            key.merge(cylinder(0.02, 0.02, 0.15, "brass", 6, "z", (0.0, 0.0, -0.07)))
            for s in (-1, 1):
                key.merge(sphere(0.07, "brass", 2, 6, (s * 0.07, 0.0, -0.16), (1.0, 0.6, 0.25)))
            m.add("key", key, offset=(0.0, 1.3, -0.28), parent="body")
            H.joint(m, "key", "z", 0.0, TAU, spin=TAU / 2)
            m.meta["voice"] = {"alert": ("buzz", 1.0)}
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(m.parts["body"].mesh, 0.0)
    meta_size(m)
    return m


def machine_clips(variant, seed=0):
    return asm.joint_clips(lambda: machine(variant, seed), 8, 8, "run")


# --------------------------------------------------------------------------- structures

STRUCTURES = ["workshop", "clock_tower", "mooring_mast", "gas_holder", "chimney_stack", "airship_dock",
              "terrace", "shop", "factory"]
HOMES = {"terrace": homes.steampunk_terrace, "shop": homes.steampunk_shop, "factory": homes.steampunk_factory}


def structure(variant="workshop", seed=0):
    """Steam-age buildings. The gas holder's bell rises and sinks in "breathe"."""
    rng = _rng("structure", variant, seed)
    m = _model(f"steampunk_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "workshop":
            w, d, h = 9.0, 7.0, 5.0
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.0, h, "soot_brick", 2.0)
            H.gable_roof(b, -w / 2, -d / 2, w / 2, d / 2, h, 2.2, "slate", "soot_brick", ridge="x", overhang=0.4,
                         rake=0.3, thick=0.12, trim="cast_iron", under="planks")
            for s in (-1, 1):                                              # a skylight down each slope
                sky = box(w * 0.6, 0.05, 1.4, "glass").transformed(rot_x(s * math.atan2(2.2, d / 2 + 0.4)))
                b.merge(sky.transformed(translate(0.0, h + 1.12, s * 1.8)))
            H.door(b, (-1.4, 0.0, d / 2), (0.0, 1.0), 2.6, 3.2, "dark_wood", "cast_iron", 0.18)
            for x in (1.6, 3.2):
                H.window(b, (x, 2.4, d / 2), (0.0, 1.0), 1.0, 1.6, "window_old", "cast_iron", sill=True)
            for z in (-1.6, 1.6):
                H.window(b, (w / 2, 2.4, z), (1.0, 0.0), 1.0, 1.6, "window_old", "cast_iron", sill=True)
            b.merge(cylinder(0.7, 0.7, 0.08, "gear_brass", 16, "z", (0.0, h + 0.9, d / 2 + 0.45)))
            H.chimney(b, -w / 2 + 1.0, -1.0, h, h + 4.0, 0.8, 0.8, "soot_brick", "cast_iron")
            _pipe(b, [(w / 2 + 0.15, 0.2, -d / 2 + 0.5), (w / 2 + 0.15, h - 0.5, -d / 2 + 0.5),
                      (w / 2 + 0.15, h - 0.5, 0.5)], 0.12, "copper_patina")
            _gauge(b, (w / 2 + 0.3, 1.6, -d / 2 + 0.5), (1.0, 0.0, 0.0), 0.18)
            asm.add_socket(m, "door", (-1.4, 0.0, d / 2 + 0.2), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "smoke", (-w / 2 + 1.0, h + 4.2, -1.0), (0.0, 1.0, 0.0), part="body", kind="emitter")
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
        elif variant == "clock_tower":
            s, h = 3.6, rng.uniform(13.0, 16.0)
            H.floor_slab(b, -s / 2 - 0.4, -s / 2 - 0.4, s / 2 + 0.4, s / 2 + 0.4, 0.0, 0.6, "stone")
            H.walls(b, -s / 2, -s / 2, s / 2, s / 2, 0.6, h, "soot_brick", 2.0)
            for y in (h * 0.4, h - 3.8):
                H.floor_slab(b, -s / 2 - 0.15, -s / 2 - 0.15, s / 2 + 0.15, s / 2 + 0.15, y, y + 0.25, "stone")
            cy = h - 1.9
            for n in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                c = (n[0] * (s / 2 + 0.06), cy, n[1] * (s / 2 + 0.06))
                axis = "z" if n[1] else "x"
                b.merge(cylinder(1.35, 1.35, 0.1, "cast_iron", 20, axis, c))
                c2 = (n[0] * (s / 2 + 0.12), cy, n[1] * (s / 2 + 0.12))
                b.merge(cylinder(1.2, 1.2, 0.02, "clock_dial", 20, axis, c2))
                H.window(b, (n[0] * s / 2, h * 0.25, n[1] * s / 2), n, 0.6, 1.4, "stained_glass", "stone", sill=True)
            H.floor_slab(b, -s / 2 - 0.2, -s / 2 - 0.2, s / 2 + 0.2, s / 2 + 0.2, h, h + 0.3, "stone")
            roof = box(s + 0.4, 3.6, s + 0.4, "copper_patina", center=(0.0, h + 0.3 + 1.8, 0.0), top=(0.02, 0.02))
            b.merge(roof)
            b.merge(N.limb([(0.0, h + 3.8, 0.0), (0.0, h + 5.2, 0.0)], [0.06, 0.01], "brass", 6))
            H.door(b, (0.0, 0.6, s / 2), (0.0, 1.0), 1.2, 2.4, "dark_wood", "stone", 0.15)
            asm.add_socket(m, "door", (0.0, 0.0, s / 2 + 0.6), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-s / 2, 0.0, -s / 2), (s / 2, h + 3.0, s / 2))
            m.meta["clock_height"] = cy
        elif variant == "mooring_mast":
            h = rng.uniform(14.0, 18.0)
            b.merge(H.lattice_tower(h, 4.0, 1.6, "girder", bays=6, leg=0.18, lace=0.07))
            H.floor_slab(b, -1.6, -1.6, 1.6, 1.6, h, h + 0.2, "tread_plate")
            for a, c in (((-1.6, 1.6), (1.6, 1.6)), ((1.6, 1.6), (1.6, -1.6)), ((-1.6, -1.6), (-1.6, 1.6))):
                b.merge(box(abs(c[0] - a[0]) + 0.05, 0.05, abs(c[1] - a[1]) + 0.05, "brass",
                            center=((a[0] + c[0]) / 2, h + 1.2, (a[1] + c[1]) / 2)))
            b.merge(cylinder(0.25, 0.3, 2.2, "cast_iron", 10, "y", (0.0, h + 1.3, 0.0)))
            b.merge(S.lathe([(0.6, -0.08), (0.7, 0.0), (0.6, 0.08)], 14, "brass").transformed(translate(0.0, h + 2.4, 0.0)))
            b.merge(box(0.5, 0.4, 0.5, "lamp_red", center=(0.0, h + 2.75, 0.0)))
            for k in range(int(h / 0.32)):                                 # a ladder up the -z face
                y = 0.3 + k * 0.32
                wz = (4.0 + (1.6 - 4.0) * y / h) / 2
                b.merge(box(0.6, 0.04, 0.04, "steel", center=(0.0, y, -wz - 0.05)))
            for s in (-1, 1):
                b.merge(N.limb([(s * 0.3, 0.0, -2.05), (s * 0.3, h, -0.85)], [0.025] * 2, "steel", 4))
            asm.add_socket(m, "mooring", (0.0, h + 2.4, 0.8), (0.0, 0.0, 1.0), part="body", kind="mooring")
            asm.add_socket(m, "top", (0.8, h + 0.2, 0.8), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.add_socket(m, "light", (0.0, h + 3.0, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta.update(top=h + 0.2, walkable=True)
        elif variant == "gas_holder":
            R, h = 6.0, 10.0
            for k in range(10):                                            # a ring of iron columns
                a = TAU * k / 10
                b.merge(cylinder(0.18, 0.18, h, "cast_iron", 8, "y", (math.cos(a) * R, h / 2, math.sin(a) * R)))
            for y in (h * 0.33, h * 0.66, h):
                b.merge(S.lathe([(R - 0.1, -0.12), (R + 0.1, -0.12), (R + 0.1, 0.12), (R - 0.1, 0.12)], 20, "girder",
                                caps=False, follow=True).transformed(translate(0.0, y, 0.0)))
            b.merge(cylinder(R - 0.2, R - 0.2, 1.0, "brick", 20, "y", (0.0, 0.5, 0.0)))
            bell = Mesh()
            bell.merge(cylinder(R - 0.4, R - 0.4, 5.0, "plate_bolted", 20, "y", (0.0, 2.5, 0.0), cap_mats=("rust", "rust")))
            bell.merge(sphere(R - 0.4, "rust", 3, 20, (0.0, 5.0, 0.0), (1.0, 0.12, 1.0), hemisphere=True))
            m.add("bell", bell, offset=(0.0, 1.0 + rng.uniform(0.5, 1.5), 0.0), parent="body")
            H.joint(m, "bell", "y", -0.8, 0.8, "slide")
            asm.box_collider(m, "body", (-R, 0.0, -R), (R, h, R))
        elif variant == "chimney_stack":
            h = rng.uniform(16.0, 22.0)
            H.floor_slab(b, -1.8, -1.8, 1.8, 1.8, 0.0, 2.5, "soot_brick")
            b.merge(cylinder(1.4, 0.8, h - 2.5, "soot_brick", 12, "y", (0.0, 2.5 + (h - 2.5) / 2, 0.0)))
            for t in (0.3, 0.6, 0.97):
                y = 2.5 + (h - 2.5) * t
                r = 1.4 + (0.8 - 1.4) * t
                b.merge(cylinder(r + 0.08, r + 0.08, 0.3, "cast_iron", 12, "y", (0.0, y, 0.0)))
            H.door(b, (0.0, 0.0, 1.8), (0.0, 1.0), 0.8, 1.4, "cast_iron", "stone", 0.1)
            asm.add_socket(m, "smoke", (0.0, h + 0.2, 0.0), (0.0, 1.0, 0.0), part="body", kind="emitter")
            asm.box_collider(m, "body", (-1.8, 0.0, -1.8), (1.8, h, 1.8))
        elif variant == "airship_dock":
            L, w, y = 16.0, 6.0, 6.0
            for z in (-L / 2 + 0.5, 0.0, L / 2 - 0.5):                    # girder trestles
                for x in (-w / 2 + 0.3, w / 2 - 0.3):
                    b.merge(box(0.35, y, 0.35, "girder", center=(x, y / 2, z)))
                b.merge(N.limb([(-w / 2 + 0.3, 0.3, z), (w / 2 - 0.3, y - 0.3, z)], [0.06] * 2, "girder", 4))
                b.merge(N.limb([(w / 2 - 0.3, 0.3, z), (-w / 2 + 0.3, y - 0.3, z)], [0.06] * 2, "girder", 4))
            H.floor_slab(b, -w / 2, -L / 2, w / 2, L / 2, y - 0.3, y, "girder", top="planks")
            b.merge(box(0.06, 0.06, L, "brass", center=(-w / 2 + 0.05, y + 1.0, 0.0)))     # a rail on the land side
            for z in range(-7, 8, 2):
                b.merge(box(0.05, 1.0, 0.05, "brass", center=(-w / 2 + 0.05, y + 0.5, float(z))))
            for z in (-5.0, 0.0, 5.0):                                     # bollards on the open side
                b.merge(cylinder(0.15, 0.18, 0.5, "cast_iron", 8, "y", (w / 2 - 0.3, y + 0.25, z)))
            k = int(y / 0.25)                                              # stairs up the back
            for i in range(k):
                b.merge(box(1.4, 0.25, 0.35, "tread_plate",
                            center=(-w / 2 - 0.8, 0.125 + i * 0.25, L / 2 - 0.2 - i * 0.35)))
            for z in (-L / 2 + 1.0, L / 2 - 1.0):                          # gas lamps
                b.merge(N.limb([(w / 2 - 0.4, y, z), (w / 2 - 0.4, y + 2.6, z)], [0.05, 0.04], "cast_iron", 6))
                b.merge(box(0.3, 0.4, 0.3, "lamp_amber", center=(w / 2 - 0.4, y + 2.8, z)))
            asm.add_socket(m, "berth", (w / 2 + 6.0, y + 2.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="mooring")
            asm.add_socket(m, "stairs", (-w / 2 - 0.8, 0.0, L / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="path")
            asm.add_socket(m, "deck", (0.0, y, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta.update(deck=y, walkable=True)
        elif variant in HOMES:
            w, h, d = HOMES[variant](m, b, rng)
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
        else:
            raise ValueError(variant)
    meta_size(m)
    return m


def structure_clips(variant, seed=0):
    build = lambda: structure(variant, seed)  # noqa: E731
    if variant == "gas_holder":
        return asm.joint_clips(build, 8, 2, "breathe")
    return H.idle(build)


# --------------------------------------------------------------------------- props

PROPS = ["gas_lamp", "pipe_cluster", "steam_vent", "gear_pile", "luggage", "workbench", "armchair", "gramophone",
         "longcase_clock", "drafting_table", "pressure_tank", "coal_scuttle"]


def prop(variant="gas_lamp", seed=0):
    """Steampunk props. The long-case clock's pendulum swings and the
    gramophone's disc turns in "run"."""
    rng = _rng("prop", variant, seed)
    m = _model(f"steampunk_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "gas_lamp":
            b.merge(cylinder(0.16, 0.12, 0.6, "cast_iron", 8, "y", (0.0, 0.3, 0.0)))
            b.merge(cylinder(0.06, 0.05, 2.6, "cast_iron", 8, "y", (0.0, 1.9, 0.0)))
            for s in (-1, 1):
                b.merge(box(0.5, 0.04, 0.04, "cast_iron", center=(0.0, 2.9, 0.0)).transformed(rot_y(s * math.pi / 4)))
            b.merge(cylinder(0.16, 0.12, 0.5, "lamp_amber", 6, "y", (0.0, 3.45, 0.0)))
            b.merge(cylinder(0.24, 0.02, 0.25, "copper_patina", 6, "y", (0.0, 3.82, 0.0)))
            asm.add_socket(m, "light", (0.0, 3.45, 0.0), (0.0, -1.0, 0.0), part="body", kind="light")
            m.meta["glows"] = True
        elif variant == "pipe_cluster":
            for k in range(rng.randrange(3, 6)):
                x, z = rng.uniform(-0.8, 0.8), rng.uniform(-0.4, 0.4)
                top = rng.uniform(1.0, 2.6)
                mat = rng.pick(["copper", "copper_patina", "brass", "boiler_iron"])
                r = rng.uniform(0.06, 0.14)
                _pipe(b, [(x, -0.04, z), (x, top, z), (x + rng.uniform(-0.8, 0.8), top, z + rng.uniform(-0.3, 0.3))], r, mat)
                b.merge(cylinder(r * 1.5, r * 1.5, 0.06, "brass", 8, "y", (x, top * 0.5, z)))
            _gauge(b, (0.0, 1.0, 0.5), (0.0, 0.0, 1.0), 0.14)
            b.merge(N.limb([(0.0, 1.0, 0.35), (0.0, 1.0, 0.48)], [0.03] * 2, "brass", 4))
        elif variant == "steam_vent":
            b.merge(box(1.2, 0.1, 1.2, "grate", center=(0.0, 0.05, 0.0)))
            b.merge(cylinder(0.12, 0.12, 0.5, "copper", 8, "y", (0.4, 0.25, 0.4)))
            plume = Mesh()
            for j in range(4):
                plume.merge(sphere(0.25 + 0.1 * j, "steam", 3, 7, (rng.uniform(-0.1, 0.1), 0.3 + j * 0.45, 0.0),
                                   (1.0, 0.8, 1.0)))
            m.add("plume", plume, offset=(0.0, 0.1, 0.0), parent="body")
            H.joint(m, "plume", "y", -0.4, 0.4)
            asm.add_socket(m, "steam", (0.0, 0.1, 0.0), (0.0, 1.0, 0.0), part="body", kind="emitter")
        elif variant == "gear_pile":
            for k in range(rng.randrange(5, 9)):
                g = _wheel_gear(rng.uniform(0.12, 0.4), 0.06, teeth=rng.pick([8, 10, 12]))
                g = g.transformed(rot_x(rng.uniform(-0.4, 0.4)), rot_z(rng.uniform(-0.3, 0.3)))
                b.merge(g.transformed(translate(rng.uniform(-0.5, 0.5), 0.05 + k * 0.05, rng.uniform(-0.5, 0.5))))
            b.merge(box(0.5, 0.35, 0.4, "crate", center=(0.7, 0.175, 0.3)))
        elif variant == "luggage":
            y = 0.0
            for k in range(rng.randrange(2, 4)):
                w, h, d = rng.uniform(0.7, 0.9) - k * 0.1, rng.uniform(0.3, 0.45), 0.5 - k * 0.05
                mat = rng.pick(["leather", "leather_dark", "velvet"])
                b.merge(box(w, h, d, mat, center=(0.0, y + h / 2, 0.0)).transformed(rot_y(rng.uniform(-0.2, 0.2))))
                for x in (-w / 3, w / 3):
                    b.merge(box(0.05, h + 0.01, d + 0.01, "brass", center=(x, y + h / 2, 0.0)))
                y += h
            b.merge(N.limb([(-0.15, y, 0.0), (-0.1, y + 0.1, 0.0), (0.1, y + 0.1, 0.0), (0.15, y, 0.0)], [0.015] * 4,
                           "leather_dark", 4))
            b.merge(sphere(0.18, "envelope_tan", 3, 8, (0.6, 0.18, 0.4), (1.2, 1.0, 0.8)))
        elif variant == "workbench":
            b.merge(box(2.0, 0.08, 0.9, "oak", center=(0.0, 0.92, 0.0)))
            for x in (-0.9, 0.9):
                for z in (-0.38, 0.38):
                    b.merge(box(0.08, 0.88, 0.08, "oak", center=(x, 0.44, z)))
            b.merge(box(1.9, 0.05, 0.8, "planks", center=(0.0, 0.25, 0.0)))
            b.merge(box(2.0, 1.0, 0.04, "planks", center=(0.0, 1.46, -0.43)))
            b.merge(box(0.6, 0.4, 0.02, "blueprint", center=(-0.4, 1.5, -0.4)))
            for k in range(5):                                             # tools hung on the board
                b.merge(box(0.04, 0.3, 0.03, rng.pick(["steel", "brass", "oak"]), center=(0.3 + k * 0.14, 1.45, -0.4)))
            b.merge(box(0.3, 0.2, 0.2, "cast_iron", center=(0.7, 1.06, 0.2)))           # a vice
            b.merge(_wheel_gear(0.12, 0.04).transformed(translate(-0.3, 0.98, 0.15)))
            b.merge(cylinder(0.05, 0.08, 0.2, "glass", 8, "y", (0.1, 1.06, 0.25)))
            asm.add_socket(m, "work", (0.0, 0.0, 0.8), (0.0, 0.0, 1.0), part="body", kind="work")
        elif variant == "armchair":
            b.merge(box(0.9, 0.35, 0.8, "leather_quilt", center=(0.0, 0.35, 0.0)))
            b.merge(box(0.9, 0.7, 0.2, "leather_quilt", center=(0.0, 0.85, -0.32)).transformed(rot_x(-0.08)))
            for s in (-1, 1):
                b.merge(box(0.16, 0.3, 0.8, "leather_quilt", center=(s * 0.45, 0.62, 0.0)))
                b.merge(N.limb([(s * 0.45, 0.78, -0.4), (s * 0.45, 0.82, 0.4)], [0.08] * 2, "leather_quilt", 8))
                for z in (-0.35, 0.35):
                    b.merge(cylinder(0.04, 0.03, 0.18, "mahogany", 6, "y", (s * 0.4, 0.09, z)))
            asm.add_socket(m, "seat", (0.0, 0.52, 0.05), (0.0, 1.0, 0.0), part="body", kind="seat")
        elif variant == "gramophone":
            b.merge(box(0.45, 0.25, 0.45, "mahogany", center=(0.0, 0.125, 0.0)))
            b.merge(N.limb([(0.15, 0.25, -0.15), (0.15, 0.45, -0.15), (0.1, 0.6, 0.05)], [0.02] * 3, "brass", 5))
            horn = S.lathe([(0.03, 0.0), (0.06, 0.25), (0.14, 0.45), (0.3, 0.6)], 12, "brass", caps=False)
            b.merge(horn.transformed(translate(0.1, 0.6, 0.05), rot_x(0.9)))
            disc = Mesh()
            disc.merge(cylinder(0.17, 0.17, 0.01, "paint_black", 14, "y", (0.0, 0.0, 0.0)))
            disc.merge(cylinder(0.05, 0.05, 0.012, "paint_red", 8, "y", (0.0, 0.002, 0.0)))
            m.add("disc", disc, offset=(-0.02, 0.26, 0.02), parent="body")
            H.joint(m, "disc", "y", 0.0, TAU, spin=TAU)
        elif variant == "longcase_clock":
            b.merge(box(0.55, 0.3, 0.35, "mahogany", center=(0.0, 0.15, 0.0)))
            b.merge(box(0.45, 1.3, 0.28, "mahogany", center=(0.0, 0.95, 0.0)))
            b.merge(box(0.55, 0.6, 0.35, "mahogany", center=(0.0, 1.9, 0.0)))
            b.merge(cylinder(0.2, 0.2, 0.02, "clock_dial", 16, "z", (0.0, 1.9, 0.18)))
            b.merge(box(0.6, 0.1, 0.4, "mahogany", center=(0.0, 2.25, 0.0)))
            fin(b, [(-0.16, 0.45, 0.141), (0.16, 0.45, 0.141), (0.16, 1.5, 0.141), (-0.16, 1.5, 0.141)], "glass")
            pend = Mesh()
            pend.merge(box(0.02, 0.8, 0.01, "brass", center=(0.0, -0.4, 0.0)))
            pend.merge(cylinder(0.08, 0.08, 0.02, "brass", 12, "z", (0.0, -0.82, 0.0)))
            m.add("pendulum", pend, offset=(0.0, 1.5, 0.12), parent="body")
            H.joint(m, "pendulum", "z", -0.2, 0.2)
        elif variant == "drafting_table":
            for x in (-0.6, 0.6):
                b.merge(N.limb([(x, 0.0, -0.3), (x, 0.9, 0.0), (x, 0.0, 0.3)], [0.03] * 3, "cast_iron", 5))
            top = box(1.4, 0.04, 1.0, "oak", center=(0.0, 0.0, 0.0))
            top.merge(box(1.0, 0.005, 0.7, "blueprint", center=(0.0, 0.023, 0.0)))
            top.merge(box(1.3, 0.03, 0.04, "brass", center=(0.0, 0.03, 0.1)))
            b.merge(top.transformed(translate(0.0, 1.0, 0.0), rot_x(0.35)))
            b.merge(cylinder(0.12, 0.12, 0.6, "envelope_tan", 8, "x", (0.0, 0.2, 0.4)))
            asm.add_socket(m, "work", (0.0, 0.0, 0.8), (0.0, 0.0, 1.0), part="body", kind="work")
        elif variant == "pressure_tank":
            b.merge(cylinder(0.5, 0.5, 1.8, "brass_plate", 12, "y", (0.0, 1.1, 0.0)))
            b.merge(sphere(0.5, "brass_plate", 3, 12, (0.0, 2.0, 0.0), (1.0, 0.5, 1.0), hemisphere=True))
            for k in range(3):
                a = TAU * k / 3
                b.merge(N.limb([(math.cos(a) * 0.4, 0.4, math.sin(a) * 0.4), (math.cos(a) * 0.55, -0.04, math.sin(a) * 0.55)],
                               [0.05, 0.05], "cast_iron", 5))
            _gauge(b, (0.0, 1.6, 0.52), (0.0, 0.0, 1.0), 0.12)
            _pipe(b, [(0.0, 2.25, 0.0), (0.0, 2.6, 0.0), (0.6, 2.6, 0.0)], 0.05)
            b.merge(box(0.6, 0.2, 0.01, "hazard", center=(0.0, 0.8, 0.505)))
        elif variant == "coal_scuttle":
            b.merge(box(0.9, 0.5, 0.6, "cast_iron", center=(0.0, 0.25, 0.0), top=(1.1, 1.1)))
            b.merge(N.rock(rng, 0.35, "coal", 0.5, c=(0.0, 0.0)).transformed(translate(0.0, 0.45, 0.0)))
            b.merge(N.limb([(-0.3, 0.5, 0.35), (0.6, 0.7, 0.7)], [0.02, 0.02], "oak", 4))
            b.merge(box(0.2, 0.04, 0.28, "iron", center=(-0.35, 0.5, 0.25)))
        else:
            raise ValueError(variant)
    if variant not in ("longcase_clock",):
        m.parts["body"].mesh = floor(b, 0.0) if b.tris else b
    meta_size(m)
    return m


def prop_clips(variant, seed=0):
    build = lambda: prop(variant, seed)  # noqa: E731
    if variant in ("longcase_clock", "gramophone", "steam_vent"):
        return asm.joint_clips(build, 8, 8, "run")
    return H.idle(build)


# --------------------------------------------------------------------------- vehicles

VEHICLES = ["steam_carriage", "traction_engine", "high_wheeler"]


def vehicle(variant="steam_carriage", seed=0):
    """Steam vehicles facing +z; their wheels (meta["wheels"]) turn in "drive"."""
    rng = _rng("vehicle", variant, seed)
    m = _model(f"steampunk_{variant}_{seed}", "vehicle")
    b = Mesh()
    m.add("body", b)
    wheels = []
    with uv_density(1.0):
        if variant == "steam_carriage":
            b.merge(box(1.6, 0.25, 3.4, rng.pick(["mahogany", "dark_wood", "oak"]), center=(0.0, 0.75, 0.0)))
            b.merge(box(1.4, 0.5, 1.0, "leather_quilt", center=(0.0, 1.1, 0.6)))          # the bench
            b.merge(box(1.4, 0.6, 0.15, "leather_quilt", center=(0.0, 1.45, 0.1)))
            b.merge(cylinder(0.4, 0.4, 1.1, "brass_plate", 12, "y", (0.0, 1.4, -1.1), cap_mats=("rust", "rust")))
            b.merge(cylinder(0.12, 0.16, 1.1, "smokebox", 8, "y", (0.0, 2.5, -1.2)))
            b.merge(cylinder(0.2, 0.2, 0.08, "brass", 8, "y", (0.0, 3.07, -1.2)))
            for s in (-1, 1):
                b.merge(box(0.08, 0.08, 1.8, "brass", center=(s * 0.82, 1.0, 0.4)))
                b.merge(box(0.3, 0.4, 0.06, "lamp_amber", center=(s * 0.65, 1.1, 1.72)))
            b.merge(N.limb([(0.0, 0.9, 1.3), (0.0, 1.4, 1.1)], [0.025] * 2, "brass", 4))
            b.merge(cylinder(0.2, 0.2, 0.03, "brass", 10, "x", (0.0, 1.45, 1.08)).transformed(rot_x(0.0)))
            for name, at, r in (("wheel_fl", (0.85, 0.5, 1.2), 0.5), ("wheel_fr", (-0.85, 0.5, 1.2), 0.5),
                                ("wheel_rl", (0.85, 0.6, -1.1), 0.6), ("wheel_rr", (-0.85, 0.6, -1.1), 0.6)):
                wheels.append((name, at, r, 0.12, 10))
            asm.add_socket(m, "seat", (0.0, 1.35, 0.6), (0.0, 1.0, 0.0), part="body", kind="seat")
            m.meta.update(seats=2, speed=6.0)
        elif variant == "traction_engine":
            b.merge(cylinder(0.55, 0.55, 2.8, "boiler_iron", 12, "z", (0.0, 1.5, 0.3), cap_mats=("smokebox", "rust")))
            for z in (-0.6, 0.4, 1.4):
                b.merge(cylinder(0.57, 0.57, 0.06, "brass", 12, "z", (0.0, 1.5, z)))
            b.merge(cylinder(0.18, 0.22, 1.6, "smokebox", 8, "y", (0.0, 2.8, 1.4)))
            b.merge(cylinder(0.26, 0.26, 0.1, "brass", 8, "y", (0.0, 3.6, 1.4)))
            b.merge(box(1.5, 1.4, 1.2, "boiler_iron", center=(0.0, 1.3, -1.4)))       # the firebox and footplate
            b.merge(box(1.8, 0.1, 1.4, "tread_plate", center=(0.0, 0.7, -1.9)))
            b.merge(box(2.0, 0.08, 3.6, "slate", center=(0.0, 3.2, -0.4)))   # the canopy
            for x in (-0.9, 0.9):
                for z in (-2.4, 1.4):
                    b.merge(box(0.06, 1.7, 0.06, "brass", center=(x, 2.35, z)))
            b.merge(cylinder(0.25, 0.25, 0.4, "boiler_iron", 10, "z", (0.0, 2.15, 0.4)))   # the cylinder on top
            fly = Mesh()
            fly.merge(S.lathe([(0.55, -0.06), (0.62, -0.06), (0.62, 0.06), (0.55, 0.06)], 16, "cast_iron", caps=False,
                              follow=True).transformed(rot_z(math.pi / 2)))
            for k in range(6):
                fly.merge(box(0.06, 0.55, 0.05, "cast_iron", center=(0.0, 0.28, 0.0)).transformed(rot_x(TAU * k / 6)))
            m.add("flywheel", fly, offset=(0.75, 2.0, -0.4), parent="body")
            H.joint(m, "flywheel", "x", 0.0, TAU, spin=TAU)
            wheels += [("wheel_fl", (0.75, 0.55, 1.3), 0.55, 0.25, 12), ("wheel_fr", (-0.75, 0.55, 1.3), 0.55, 0.25, 12),
                       ("wheel_rl", (1.0, 0.95, -1.5), 0.95, 0.45, 14), ("wheel_rr", (-1.0, 0.95, -1.5), 0.95, 0.45, 14)]
            asm.add_socket(m, "seat", (0.0, 0.75, -2.1), (0.0, 1.0, 0.0), part="body", kind="seat")
            asm.add_socket(m, "smoke", (0.0, 3.7, 1.4), (0.0, 1.0, 0.0), part="body", kind="emitter")
            asm.add_socket(m, "tow", (0.0, 0.8, -2.7), (0.0, 0.0, -1.0), part="body", kind="hitch")
            m.meta.update(seats=1, speed=3.0)
        elif variant == "high_wheeler":
            b.merge(N.limb([(0.0, 1.35, 0.1), (0.0, 1.45, -0.2), (0.0, 0.9, -0.7), (0.0, 0.3, -0.85)], [0.025] * 4,
                           "cast_iron", 5))
            b.merge(box(0.18, 0.06, 0.3, "leather_dark", center=(0.0, 1.5, -0.12)))
            b.merge(N.limb([(-0.3, 1.5, 0.15), (0.0, 1.45, 0.1), (0.3, 1.5, 0.15)], [0.015] * 3, "brass", 4))
            wheels += [("wheel_f", (0.0, 0.7, 0.0), 0.7, 0.05, 24), ("wheel_r", (0.0, 0.2, -0.85), 0.2, 0.04, 10)]
            asm.add_socket(m, "seat", (0.0, 1.55, -0.12), (0.0, 1.0, 0.0), part="body", kind="seat")
            m.meta.update(seats=1, speed=5.0)
        else:
            raise ValueError(variant)
        for name, at, r, w, spokes in wheels:
            m.add(name, H.wheel(r, w, "tyre" if r < 0.8 else "cast_iron", "brass" if r < 0.8 else "cast_iron",
                                spokes=spokes, rim="cast_iron"), offset=at, parent="body")
    m.meta["wheels"] = [w[0] for w in wheels]
    m.meta["wheel_radius"] = max(w[2] for w in wheels)
    meta_size(m)
    lo, hi = m.parts["body"].mesh.bounds()
    if variant != "high_wheeler":
        asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), (hi[0], hi[1], hi[2]))
    return m


def vehicle_clips(variant, seed=0):
    build = lambda: vehicle(variant, seed)  # noqa: E731
    clips = H.drive_clips(build, math.pi / 5)
    if variant == "traction_engine":
        clips.update({k: v for k, v in asm.joint_clips(build, 8, 8, "run").items() if k == "run"})
    return clips


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["cobble", "soot_brick", "grate", "planks", "tread_plate"]


def ground(variant="cobble", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05: cobbles, sooty brick paving,
    an iron grating, workshop boards and chequer plate."""
    m = Mesh()
    with uv_density(1.0):
        N.ground_tile(m, variant, 0.05, 2.0)
    return H.one(f"steampunk_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0], water=False)


PATCHES = ["foundry_yard", "airfield", "factory_street"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="foundry_yard", seed=0, size=32.0, density=1.0):
    """A square of the steam age, size metres a side (8 m steps).
    foundry_yard: a workshop, furnace, boiler, hammer and chimney with pipes
    and coal; airfield: a mooring mast with an airship, a dock and small
    craft; factory_street: workshops along a cobbled street lit by gas lamps
    under a clock tower."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 2, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    L = scatter.Layer
    extra, keep, paths = [], [], []

    def put(model, x, z, turn=0.0, r=0.0):
        extra.append((model, (x, z), turn))
        if r:
            keep.append((x, z, r))

    if variant == "foundry_yard":
        tiles = lambda i, j, x, z: ("steampunk/ground", "soot_brick" if scatter.noise(x, z, 12.0, seed) > 0.5  # noqa
                                    else "cobble")
        put(_kit("steampunk/structure", "workshop", seed), 0.0, -half + 5.0, 0.0, 6.5)
        put(_kit("steampunk/machine", "furnace", seed), -half / 2, 2.0, 0.0, 2.2)
        put(_kit("steampunk/machine", "boiler", seed), half / 2 - 1.0, 2.0, 0.0, 2.4)
        put(_kit("steampunk/machine", "steam_hammer", seed), 0.0, 3.0, 0.0, 2.2)
        if size >= 32:
            put(_kit("steampunk/structure", "chimney_stack", seed), half - 4.0, half - 4.0, 0.0, 2.8)
        paths.append(([(0.0, -half + 9.0), (0.0, half)], 3.0))
        layers = [L("steampunk/prop", {"pipe_cluster": 2, "gear_pile": 2, "coal_scuttle": 2, "pressure_tank": 1,
                                       "steam_vent": 1, "gas_lamp": 1}, 4.5, 0.6 * dens, 0.3, 1.2, 4)]
    elif variant == "airfield":
        tiles = lambda i, j, x, z: ("steampunk/ground", "cobble" if abs(x + half - 8.0) < 4.0  # noqa: E731
                                    else "tread_plate" if (i + j) % 5 == 0 else "planks")
        mast_x = half / 4
        put(_kit("steampunk/structure", "mooring_mast", seed), mast_x, 0.0, 0.0, 3.0)
        ship = _kit("steampunk/airship", rng.pick(["sky_yacht", "cargo_lifter"]), seed)
        sock = asm.sockets(ship)["mooring"]["pos"]
        mast = asm.sockets(extra[-1][0])["mooring"]["pos"]
        dy = mast[1] - sock[1]
        body = ship.parts["body"]                                      # lift the ship to the mast's ring
        body.offset = (body.offset[0], body.offset[1] + dy, body.offset[2])
        put(ship, mast_x - sock[0], mast[2] - sock[2] - 0.3, 0.0)
        keep.append((mast_x, 0.0 + 8.0, 6.0))
        if size >= 32:
            put(_kit("steampunk/structure", "airship_dock", seed), -half + 8.0, 0.0, 0.0, 6.0)
        put(_kit("steampunk/airship", "gyrocopter", seed), -half / 4, half - 5.0, rng.uniform(0, TAU), 2.5)
        put(_kit("steampunk/airship", "ornithopter", seed), half - 5.0, -half + 5.0, rng.uniform(0, TAU), 3.5)
        layers = [L("steampunk/prop", {"luggage": 3, "gas_lamp": 2, "pressure_tank": 1}, 6.0, 0.4 * dens, 0.3, 1.0, 4)]
    elif variant == "factory_street":
        tiles = lambda i, j, x, z: ("steampunk/ground", "cobble")  # noqa: E731
        paths.append(([(-half, 0.0), (half, 0.0)], 6.0))
        x = -half + 6.0
        k = 0
        while x < half - 5.0:
            for s in (-1, 1):
                put(_kit("steampunk/structure", "workshop", seed + k * 2 + (s > 0)), x, s * 7.5,
                    0.0 if s < 0 else math.pi, 6.0)
            x += 11.0
            k += 1
        for j in range(int(size / 8)):
            lx = -half + 4.0 + j * 8.0
            put(_kit("steampunk/prop", "gas_lamp", seed + j), lx, 3.2 * (1 if j % 2 else -1), 0.0)
        put(_kit("steampunk/vehicle", "steam_carriage", seed), rng.uniform(-half / 2, half / 2), 1.2, math.pi / 2, 2.0)
        layers = [L("steampunk/prop", {"luggage": 1, "pipe_cluster": 1, "steam_vent": 2}, 6.0, 0.3 * dens, 0.2,
                    0.8, 3)]
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"steampunk_patch_{variant}_{seed}", LAYOUT, extra)


register("steampunk", "airship", airship, AIRSHIPS, ("steampunk", "vehicle", "aircraft"), LAYOUT, clips=airship_clips,
         doc="a sky yacht, a sky galleon with a deck, a twin-envelope cargo lifter, a gyrocopter and an ornithopter")
register("steampunk", "machine", machine, MACHINES, ("steampunk", "machine", "prop"), LAYOUT, clips=machine_clips,
         doc="a boiler, a beam engine, a spark coil, a calculating engine, a steam hammer, a furnace, a telescope, "
             "an orrery and a clockwork automaton")
register("steampunk", "structure", structure, STRUCTURES, ("steampunk", "building"), LAYOUT, clips=structure_clips,
         doc="a workshop, a clock tower, a mooring mast, a gas holder, a chimney stack, an airship dock, a town "
             "house, a shop and a factory")
register("steampunk", "prop", prop, PROPS, ("steampunk", "prop"), LAYOUT, clips=prop_clips,
         doc="gas lamps, pipes, a steam vent, gears, luggage, a workbench, an armchair, a gramophone, a long-case "
             "clock, a drafting table, a pressure tank and a coal scuttle")
register("steampunk", "vehicle", vehicle, VEHICLES, ("steampunk", "vehicle"), LAYOUT, clips=vehicle_clips,
         doc="a steam carriage, a traction engine and a high-wheel cycle")
register("steampunk", "ground", ground, GROUNDS, ("steampunk", "tile"), LAYOUT)
register("steampunk", "patch", patch, PATCHES, ("steampunk", "scatter"), LAYOUT,
         doc="a foundry yard, an airfield with a moored airship and a factory street",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer things than usual")})
