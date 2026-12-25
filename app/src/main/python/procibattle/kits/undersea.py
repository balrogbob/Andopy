"""Undersea kit: bases on the sea floor and what works round them (atlas
layout "undersea", all invented designs).

  undersea/module     parts of a base on an 8 m plot, joined by glass
                      tunnels: habitat, lab, command, dome (a garden under
                      glass), greenhouse, moon_pool (a hull with water for a
                      floor, a boat below it), power, storage, workshop,
                      sphere (an observation ball on a mast), airlock, dock
                      (a collar for submarines), junction, tunnel, corner
  undersea/base       whole bases of those modules: outpost, research,
                      mining, farm, colony, derelict (dark, grown over)
  undersea/sub        bubble (a clear sphere between two floats), deep_diver,
                      glider, crawler (tracks on the bottom), tug, scooter
                      (one diver holds on), rov, bell (hangs on its cable)
  undersea/equipment  floodlight, turbine (in the current), vent_tap,
                      pipeline, drill, ore_lift, kelp_rack, oyster_rack,
                      fish_pen, sonar, beacon, deco_chamber, tank_rack,
                      lift_bag, supply_pod, battery
  undersea/vent       black_smoker, white_smoker, chimneys, tubeworms, seep,
                      whale_fall
  undersea/ground     8 m tiles: silt, nodules, basalt, vent_field, sand,
                      plaza (deck plates set in the silt)
  undersea/patch      scenes: base_site, kelp_farm, fish_farm, vent_field,
                      mining_site

Everything stands on y = 0, the sea floor. Modules meet at TUBE_Y = 2.2 m:
each has sockets on the sides that have a door (kind "tunnel", named n, s,
e and w: +z, -z, +x, -x), all PLOT / 2 = 4 m from the middle, so modules
snap together or to a 4 m tunnel piece:

    asm.attach(lab, "n", registry.build("undersea/module", "tunnel"), "a")

Subs face +z; "seat" sockets hold the crew and "mate" is the hatch that
meets a dock's collar. Thrusters spin and rudders turn ("drive", "left",
"right"); arms, drills, valves and doors move in the clip named by
meta["work_clip"]. Standard library only.
"""

import math

from .. import assembly as asm
from .. import registry
from .. import scatter
from .. import shapes as S
from ..mesh import Mesh, Model, box, compose, cylinder, extrude, flat_poly, rot_x, rot_y, rot_z, sphere, translate
from ..registry import Param, register
from . import vehicles as V
from .items import hoop, rng_for

LAYOUT = "undersea"
TAU = 2 * math.pi
PLOT = 8.0  # metres: a module's square
TUBE_Y = 2.2  # metres: the middle of every tunnel and door
TUBE_R = 1.3
SIDES = {"n": (0.0, 1.0), "e": (1.0, 0.0), "s": (0.0, -1.0), "w": (-1.0, 0.0)}
HULLS = ["base_white", "base_orange", "base_yellow", "base_teal"]
_bar, _path, _add = V._bar, V._path, V._add


def _rng(*key):
    return rng_for("undersea", *key)


def _model(name, kind, **meta):
    return Model(name, {"atlas": LAYOUT, "kind": kind, **meta})


def _joint(m, part, axis, lo=0.0, hi=0.0, spin=None, role=None):
    V._joint(m, part, axis, lo, hi, spin, role)


def _done(m, collide=True):
    lo, hi = m.world_mesh().bounds()
    m.meta.update(height=round(hi[1], 2), width=round(hi[0] - lo[0], 2), length=round(hi[2] - lo[2], 2),
                  footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    if collide and not m.meta.get("colliders"):
        part = "body" if "body" in m.parts else next(iter(m.parts))
        asm.box_collider(m, part, (lo[0] * 0.95, max(0.0, lo[1]), lo[2] * 0.95), (hi[0] * 0.95, hi[1], hi[2] * 0.95))
    return m


# --------------------------------------------------------------------------- shared pieces

def _two_sided(m, quad, mat, centre):
    """A see-through pane: seen from outside and from inside."""
    m.poly(quad, mat, outward=centre)
    a, b, c, d = quad
    mid = tuple(sum(p[i] for p in quad) / 4 for i in range(3))
    m.poly([a, d, c, b], mat, outward=tuple(2 * mid[i] - centre[i] for i in range(3)))


def glass_dome(r, h, y=0.0, sides=16, rows=4, mat="dome_pane", centre=(0.0, 0.0), frame="base_white"):
    """A see-through dome of panes in a frame, r wide at y and h high, a cap on its crown."""
    m = Mesh()
    cx, cz = centre
    top = math.pi / 2 * 0.86
    rings = []
    for i in range(rows + 1):
        a = top * i / rows
        rr, yy = r * math.cos(a), y + h * math.sin(a) / math.sin(top)
        rings.append([(cx + rr * math.cos(TAU * k / sides), yy,
                       cz + rr * math.sin(TAU * k / sides)) for k in range(sides)])
    c = (cx, y, cz)
    for lo, hi in zip(rings, rings[1:]):
        for k in range(sides):
            _two_sided(m, [lo[k], lo[(k + 1) % sides], hi[(k + 1) % sides], hi[k]], mat, c)
    for k in range(0, sides, 2):  # ribs, and a ring at the foot
        m.merge(_path([ring_[k] for ring_ in rings], 0.05, frame, 5))
    m.merge(hoop(r, 0.12, frame, y, sides, "y", (cx, 0.0, cz)))
    rt = r * math.cos(top)
    m.merge(S.lathe([(rt + 0.12, y + h - 0.06), (rt + 0.08, y + h + 0.1), (rt * 0.5, y + h + 0.2),
                     (0.0, y + h + 0.24)], sides, frame,
                    center=(cx, 0.0, cz)))
    m.merge(cylinder(0.07, 0.05, 0.12, "lamp_red", 8, "y", (cx, y + h + 0.28, cz)))
    return m


def _legs(m, pts, y, mat="gunmetal", r=0.1, pad=0.42):
    """Legs with foot pads in the silt."""
    for x, z in pts:
        k = 0.16
        m.merge(_bar((x, y, z), (x * (1 + k), 0.12, z * (1 + k)), r, mat, 8))
        m.merge(_bar((x, y * 0.55, z), (x * 0.72, y, z * 0.72), r * 0.5, "steel", 5))
        m.merge(cylinder(pad, pad * 0.7, 0.14, "ballast_block", 10, "y", (x * (1 + k), 0.07, z * (1 + k))))


def _doorway(m, side, r0, closed=False, mat="base_white"):
    """The neck from a module's hull (r0 from the middle) out to the socket at 4 m, its flange and,
    when nothing is joined there, a hatch."""
    dx, dz = SIDES[side]
    turn = math.atan2(dx, dz)
    n = Mesh()
    L = PLOT / 2 - r0
    n.merge(cylinder(TUBE_R + 0.06, TUBE_R + 0.06, L, mat, 16, "z", (0.0, TUBE_Y, r0 + L / 2),
                     cap_mats=("base_dark", "base_dark")))
    n.merge(cylinder(TUBE_R + 0.2, TUBE_R + 0.2, 0.16, "gunmetal", 16, "z", (0.0, TUBE_Y, PLOT / 2 - 0.09)))
    if closed:
        n.merge(cylinder(TUBE_R - 0.15, TUBE_R - 0.2, 0.1, "steel", 16, "z", (0.0, TUBE_Y, PLOT / 2 + 0.03),
                         cap_mats=("wheel_hatch",) * 2))
        n.merge(box(0.5, 0.08, 0.1, "lamp_amber", center=(0.0, TUBE_Y + TUBE_R + 0.3, PLOT / 2 - 0.09)))
    m.merge(n.transformed(rot_y(turn)))


def _tunnel(L, glass=True, mat="base_white", dark=False):
    """A tunnel along z, L long, centred: a deck, hoops and see-through walls."""
    m = Mesh()
    n = max(1, int(round(L / 2.0)))
    step, sides = L / n, 14
    a0 = -0.62
    arc_ = [a0 + (math.pi - 2 * a0) * k / sides for k in range(sides + 1)]
    for i in range(n):
        z0, z1 = -L / 2 + i * step, -L / 2 + (i + 1) * step
        for a, b in zip(arc_, arc_[1:]):
            pa, pb = (TUBE_R * math.cos(a), TUBE_Y + TUBE_R * math.sin(a)), (TUBE_R * math.cos(b),
                                                                             TUBE_Y + TUBE_R * math.sin(b))
            quad = [(pa[0], pa[1], z0), (pa[0], pa[1], z1), (pb[0], pb[1], z1), (pb[0], pb[1], z0)]
            c = (0.0, TUBE_Y, (z0 + z1) / 2)
            if glass:
                m.poly(quad, "tunnel_glass", outward=c)
                m.poly([quad[0], quad[3], quad[2], quad[1]], "tunnel_glass",
                       outward=(pa[0] * 3, TUBE_Y + (pa[1] - TUBE_Y) * 3, c[2]))
            else:
                m.poly(quad, mat, outward=c)
    for i in range(n + 1):
        z = -L / 2 + i * step
        z = min(max(z, -L / 2 + 0.06), L / 2 - 0.06)
        m.merge(S.sweep([(TUBE_R * 1.02 * math.cos(a), TUBE_Y + TUBE_R * 1.02 * math.sin(a), z) for a in arc_],
                        [(-0.06, -0.05), (0.06, -0.05), (0.06, 0.05), (-0.06, 0.05)], mat))
    w = 2 * TUBE_R * math.cos(a0)
    y = TUBE_Y + TUBE_R * math.sin(a0)
    m.merge(box(w + 0.04, 0.14, L, {"default": mat, "top": "grate_floor"}, center=(0.0, y - 0.07, 0.0)))
    m.merge(box(w * 0.6, 0.26, L, "base_dark", center=(0.0, y - 0.27, 0.0)))
    lamp = "lamp_red" if dark else "light_panel"
    for i in range(n):
        z = -L / 2 + (i + 0.5) * step
        for s in (1, -1):
            m.merge(box(0.05, 0.05, step * 0.5, lamp, center=(s * (w / 2 - 0.05), y + 0.03, z)))
    return m


def _pipes(m, r, y, seed, n=3):
    """Conduits running down a hull's side to the sea floor."""
    rng = _rng("pipes", seed)
    for _ in range(n):
        a = rng.uniform(0, TAU)
        c, s = math.cos(a), math.sin(a)
        m.merge(_path([(c * r, y, s * r), (c * (r + 0.24), y * 0.7, s * (r + 0.24)),
                       (c * (r + 0.3), 0.1, s * (r + 0.3)),
                       (c * (r + 1.0), 0.06, s * (r + 1.0))], rng.uniform(0.04, 0.08),
                       rng.pick(["neoprene", "rust", "cable", "steel"]), 6))


def _thruster(m, name, at, r=0.32, parent="body", axis="z"):
    """A ducted thruster: the duct is on the parent, the propeller spins."""
    duct = S.lathe([(r, -0.2), (r * 1.14, -0.2), (r * 1.18, 0.0), (r * 1.06, 0.2), (r * 0.98, 0.2), (r, -0.2)], 14,
                   "base_dark",
                   caps=False, follow=True)
    for k in range(3):
        a = TAU * k / 3 + 0.5
        duct.merge(_bar((0.0, -0.14, 0.0), (r * 1.05 * math.cos(a), -0.14, r * 1.05 * math.sin(a)), 0.022, "steel", 5))
    duct.merge(cylinder(r * 0.26, r * 0.16, 0.26, "gunmetal", 8, "y", (0.0, -0.12, 0.0)))
    turn = rot_x(math.pi / 2) if axis == "z" else None
    m.parts[parent].mesh.merge(duct.transformed(compose(translate(*at), turn) if turn else translate(*at)))
    p = cylinder(r * 0.2, r * 0.2, 0.1, "brass", 8, "y")
    for k in range(4):
        p.merge(box(r * 0.8, 0.02, r * 0.3, "brass",
                    center=(r * 0.55, 0.0, 0.0)).transformed(compose(rot_y(TAU * k / 4), rot_x(0.5))))
    m.add(name, p.transformed(turn) if turn else p, _add(at, (0.0, 0.0, 0.08) if turn else (0.0, 0.08, 0.0)),
          parent=parent)
    _joint(m, name, axis, spin=TAU / 4 * 2)


def _lamp(m, at, r=0.12, to=(0.0, 0.0, 1.0)):
    """A round lamp looking along `to` (x and z only)."""
    turn = math.atan2(to[0], to[2])
    m.merge(cylinder(r * 0.8, r, r * 1.2, "base_dark", 10, "z", cap_mats=("base_dark", "flood_lamp")).transformed(
        compose(translate(*at), rot_y(turn), rot_x(0.25))))


# --------------------------------------------------------------------------- modules

MODULES = ["habitat", "lab", "command", "dome", "greenhouse", "moon_pool", "power", "storage", "workshop", "sphere",
           "airlock",
           "dock", "junction", "tunnel", "corner"]
# the sides with a door, unless the builder is told which
_DOORS = {"habitat": "ns", "sphere": "s", "airlock": "s", "dock": "s", "tunnel": "", "corner": ""}


def module(variant="habitat", seed=0, hull="any", doors="any", open_doors="", dark=False):
    """One part of a base. doors: the sides that have one ("nesw"); open_doors: those a tunnel is
    joined to, which get no hatch; dark: nobody home, lamps out and the hull grown over."""
    rng = _rng("module", variant, seed)
    hull = hull if hull in HULLS + ["base_overgrown"] else rng.pick(HULLS)
    if dark:
        hull = "base_overgrown"
    trim = rng.pick(["base_orange", "base_teal", "base_yellow"]) if hull == "base_white" else "base_white"
    if dark:
        trim = "base_overgrown"
    window = "base_dark" if dark else "lit_window"
    port = "porthole" if dark else "hull_window"
    m = _model(f"undersea_{variant}_{seed}", "structure", variant=variant, hull=hull, plot=PLOT)
    if doors == "any":
        doors = _DOORS.get(variant, "nesw")
    if variant in ("tunnel", "corner"):
        return _tunnel_piece(m, variant, trim if hull == "base_white" else hull, dark)
    b = Mesh()
    neck = 3.0
    lamp = "lamp_red" if dark else "lamp_white"
    if variant == "habitat":  # a long pressure hull on legs, rounded at both ends
        R, L = 2.0, 6.4
        prof = [(0.0, -L / 2), (R * 0.62, -L / 2 + 0.2), (R * 0.92, -L / 2 + 0.7), (R, -L / 2 + 1.2),
                (R, L / 2 - 1.2), (R * 0.92, L / 2 - 0.7),
                (R * 0.62, L / 2 - 0.2), (0.0, L / 2)]
        b.merge(S.lathe(prof, 20, hull, caps=False).transformed(compose(translate(0.0, 2.35, 0.0), rot_x(math.pi / 2))))
        for z in (-1.9, 0.0, 1.9):
            b.merge(cylinder(R + 0.07, R + 0.07, 0.16, trim, 20, "z", (0.0, 2.35, z)))
        for s in (1, -1):
            for z in (-0.95, 0.95):
                b.merge(box(0.3, 0.8, 1.3, {"default": trim, "left" if s > 0 else "right": window},
                            center=(s * (R - 0.08), 2.7, z)))
        b.merge(box(0.7, 0.5, 3.4, trim, center=(0.0, 2.35 + R + 0.1, 0.0)))
        b.merge(cylinder(0.35, 0.35, 0.5, "steel", 12, "y", (0.0, 2.35 + R + 0.4, 1.0), cap_mats=("wheel_hatch",) * 2))
        _legs(b, [(s * 1.35, z) for s in (1, -1) for z in (-1.9, 1.9)], 1.1)
        neck = 2.6
    elif variant == "lab":  # a drum of two floors, a gallery of windows round it
        b.merge(S.lathe([(1.9, 0.7), (3.0, 1.0), (3.1, 1.3), (3.1, 3.3), (2.8, 3.6), (2.5, 3.8), (2.5, 5.0),
                         (2.2, 5.4), (1.0, 5.75), (0.0, 5.8)], 16,
                        hull, [None, trim, None, None, trim, window, trim, None, None]))
        _legs(b, [(2.0 * math.cos(TAU * k / 6 + 0.52), 2.0 * math.sin(TAU * k / 6 + 0.52)) for k in range(6)], 1.0)
        for k in range(8):
            a = TAU * (k + 0.5) / 8
            b.merge(box(0.12, 1.3, 0.16, trim, center=(0.0, 4.4, 2.52)).transformed(rot_y(a)))
            b.merge(cylinder(0.34, 0.34, 0.12, "steel", 12, "z", (0.0, 2.35, 3.06),
                             cap_mats=(port, port)).transformed(rot_y(a)))
        b.merge(cylinder(0.5, 0.3, 0.5, "sonar_face", 12, "y", (0.0, 6.0, 0.0)))
        b.merge(_bar((0.0, 6.2, 0.0), (0.0, 7.2, 0.0), 0.035, "steel"))
        b.merge(cylinder(0.08, 0.06, 0.14, lamp, 8, "y", (0.0, 7.25, 0.0)))
    elif variant == "command":  # a saucer over a core, a ring of glass and a bridge on top
        b.merge(S.lathe([(1.5, 0.0), (1.7, 0.4), (1.7, 1.2), (3.0, 1.35), (3.05, 3.1), (3.7, 3.7), (3.85, 4.1),
                         (3.75, 4.9), (3.3, 5.3),
                         (2.0, 5.6), (1.9, 6.4), (1.4, 6.8), (0.0, 6.9)], 20, hull,
                        ["ballast_block", trim, None, None, trim, None, window, trim, None,
                         "acrylic" if not dark else "base_dark", trim, None]))
        for k in range(10):
            a = TAU * k / 10
            b.merge(_bar((3.86 * math.cos(a), 4.08, 3.86 * math.sin(a)), (3.76 * math.cos(a), 4.92,
                                                                          3.76 * math.sin(a)), 0.07, trim, 6))
        for k in range(3):
            a = TAU * k / 3 + 0.3
            b.merge(_bar((1.0 * math.cos(a), 6.8, 1.0 * math.sin(a)), (1.1 * math.cos(a), 8.4 - k * 0.5,
                                                                       1.1 * math.sin(a)), 0.035, "steel"))
            b.merge(cylinder(0.07, 0.05, 0.12, "lamp_red", 8, "y", (1.1 * math.cos(a), 8.46 - k * 0.5,
                                                                    1.1 * math.sin(a))))
        for k in range(4):
            b.merge(box(0.3, 1.5, 0.9, "base_dark", center=(0.0, 0.75, 2.0), top=(0.8, 0.3),
                        shift=(0.0, -0.25)).transformed(rot_y(TAU * (k + 0.5) / 4)))
    elif variant in ("dome", "greenhouse"):
        R = 3.6 if variant == "dome" else 3.45
        b.merge(S.lathe([(2.6, 0.0), (R - 0.1, 0.5), (R + 0.15, 0.9), (R + 0.15, 1.25), (R - 0.05, 1.35)], 20, hull,
                        ["ballast_block", None, trim, None],
                        caps=False))
        ground = "grass" if variant == "dome" else "space_floor"
        b.merge(cylinder(R, R, 0.06, "base_dark", 20, "y", (0.0, 1.32, 0.0), cap_mats=("base_dark", ground)))
        if dark:
            ground = "dirt"
        b.merge(glass_dome(R, 3.5 if variant == "dome" else 2.7, 1.35, 20, 5, frame=trim))
        if variant == "dome":  # a small park: a tree, beds, a bench by a pool
            trunk = _path([(0.3, 1.35, 0.2), (0.35, 2.2, 0.25), (0.15, 3.0, 0.1)], 0.14, "dirt", 7)
            b.merge(trunk)
            if not dark:
                for x, y, z, r in ((0.15, 3.5, 0.1, 0.9), (0.8, 3.2, 0.5, 0.6), (-0.45, 3.2, -0.3, 0.65)):
                    b.merge(sphere(r, "leaves", 6, 9, (x, y, z), (1.0, 0.8, 1.0)))
            for k in range(5):
                a = TAU * k / 5 + 0.4
                b.merge(cylinder(0.5, 0.55, 0.24, trim, 10, "y", (2.3 * math.cos(a), 1.45, 2.3 * math.sin(a)),
                                 cap_mats=(trim, "dirt")))
                if not dark:
                    b.merge(sphere(0.42, "leaves", 5, 8, (2.3 * math.cos(a), 1.72, 2.3 * math.sin(a)), (1.0, 0.7, 1.0)))
            b.merge(cylinder(0.75, 0.75, 0.06, "base_white", 14, "y", (-1.0, 1.37, 0.9),
                             cap_mats=("base_white", "water")))
            b.merge(box(1.1, 0.06, 0.34, "canvas", center=(-1.0, 1.75, -0.6)))
            for s in (1, -1):
                b.merge(box(0.08, 0.36, 0.3, "gunmetal", center=(-1.0 + s * 0.42, 1.55, -0.6)))
        else:  # racks of greens under magenta lamps
            for x in (-1.7, -0.55, 0.55, 1.7):
                L = 2 * math.sqrt(max(0.4, (R - 0.75) ** 2 - x * x))
                for y in (1.75, 2.55):
                    if y > 2 and abs(x) > 1:
                        continue
                    b.merge(box(0.62, 0.12, L, {"default": "base_white", "top": "dirt"}, center=(x, y, 0.0)))
                    if not dark:
                        for k in range(int(L / 0.42)):
                            b.merge(sphere(0.2, "leaves", 4, 7, (x, y + 0.16, -L / 2 + 0.24 + k * 0.42),
                                           (1.2, 0.9, 1.0)))
                    lit = {"default": "steel", "bottom": "base_dark" if dark else "growth_lamp"}
                    b.merge(box(0.4, 0.05, L, lit, center=(x, y + 0.62, 0.0)))
                for z in (-L / 2 + 0.05, L / 2 - 0.05):
                    b.merge(_bar((x, 1.35, z), (x, 3.17 if abs(x) < 1 else 2.37, z), 0.03, "steel", 5))
    elif variant == "moon_pool":  # a hall on tall legs, open below; light falls out of it on the water
        H = 1.7
        w = 5.8
        for s in (1, -1):
            b.merge(box(1.4, 0.5, w, {"default": hull, "bottom": "base_dark"}, center=(s * 2.2, H + 0.25, 0.0)))
            b.merge(box(3.0, 0.5, 1.4, {"default": hull, "bottom": "base_dark"}, center=(0.0, H + 0.25, s * 2.2)))
        b.merge(box(3.0, 0.05, 3.0, "moon_pool" if not dark else "water", center=(0.0, H + 0.24, 0.0)))
        prof = [(-w / 2, H + 0.5), (w / 2, H + 0.5), (w / 2, 3.9), (w / 2 - 0.8, 4.8), (-w / 2 + 0.8, 4.8),
                (-w / 2, 3.9)]
        b.merge(extrude(prof, w, hull))
        for z in (-1.42, 1.42):
            b.merge(S.sweep([(sx, y, z) for sx, y in ((w / 2 + 0.05, H), (w / 2 + 0.05, 4.85), (-w / 2 - 0.05, 4.85),
                                                      (-w / 2 - 0.05, H))],
                            [(-0.1, -0.08), (0.1, -0.08), (0.1, 0.08), (-0.1, 0.08)], trim))
        for s in (1, -1):
            for z in (2.1, -2.1):
                b.merge(box(0.1, 0.7, 1.1, {"default": trim, "left" if s > 0 else "right": window},
                            center=(s * (w / 2 + 0.02), 3.5, z)))
        _legs(b, [(s1 * 2.5, s2 * 2.5) for s1 in (1, -1) for s2 in (1, -1)], H + 0.1, r=0.17, pad=0.6)
        for s1 in (1, -1):
            for s2 in (1, -1):
                b.merge(box(0.3, 0.06, 0.3, "flood_lamp" if not dark else "base_dark",
                            center=(s1 * 1.75, H - 0.02, s2 * 1.75)))
        b.merge(_bar((1.7, H + 0.2, 0.9), (1.7, 0.1, 0.9), 0.03, "paint_yellow"))  # the ladder down to the sand
        b.merge(_bar((1.7, H + 0.2, 0.5), (1.7, 0.1, 0.5), 0.03, "paint_yellow"))
        for k in range(5):
            b.merge(_bar((1.7, 0.3 + k * 0.32, 0.5), (1.7, 0.3 + k * 0.32, 0.9), 0.022, "paint_yellow", 5))
        neck = w / 2 - 0.1
    elif variant == "power":  # a reactor in its shield, cooled by fins
        b.merge(S.lathe([(2.9, 0.0), (2.9, 0.6), (2.2, 0.9), (2.2, 3.4), (1.9, 3.9), (1.2, 4.3), (0.0, 4.4)], 16, hull,
                        ["ballast_block", "base_dark", None, trim, None, None]))
        for k in range(16):
            a = TAU * (k + 0.5) / 16
            if min(abs(math.sin(a)), abs(math.cos(a))) < 0.4:
                continue
            b.merge(box(0.08, 2.5, 0.9, "steel", center=(0.0, 2.1, 2.55), top=(1.0, 0.7)).transformed(rot_y(a)))
        for y in (1.2, 3.2):
            b.merge(hoop(2.23, 0.07, "steel", y, 20, "y"))
        b.merge(hoop(2.21, 0.05, "reactor_glow" if not dark else "base_dark", 3.55, 20, "y"))
        for k in range(4):
            a = TAU * (k + 0.5) / 4
            b.merge(_path([(1.0 * math.cos(a), 4.2, 1.0 * math.sin(a)), (1.7 * math.cos(a), 4.6, 1.7 * math.sin(a)),
                           (2.9 * math.cos(a), 3.4, 2.9 * math.sin(a)), (3.0 * math.cos(a), 0.5, 3.0 * math.sin(a))],
                           0.12, "rust" if dark else "steel", 8))
        b.merge(box(0.8, 0.5, 0.05, "hazard", center=(0.0, 1.6, 2.24)).transformed(rot_y(TAU / 8)))
        neck = 2.0
    elif variant == "storage":  # tanks and lockers round a core
        b.merge(S.lathe([(1.6, 0.4), (1.7, 0.7), (1.7, 3.8), (1.3, 4.2), (0.0, 4.3)], 14, hull,
                        [None, None, trim, None]))
        for k in range(4):
            a = TAU * (k + 0.5) / 4
            x, z = 2.75 * math.cos(a), 2.75 * math.sin(a)
            t = S.lathe([(0.0, 0.35), (0.6, 0.45), (0.85, 0.75), (0.85, 3.3), (0.6, 3.6), (0.0, 3.7)], 14,
                        "tank_silver" if k % 2 else trim, caps=False,
                        center=(x, 0.0, z))
            b.merge(t)
            for y in (1.0, 3.0):
                b.merge(cylinder(0.89, 0.89, 0.12, "gunmetal", 14, "y", (x, y, z)))
            for j in range(3):
                c, s = math.cos(TAU * j / 3 + a), math.sin(TAU * j / 3 + a)
                b.merge(_bar((x + 0.7 * c, 0.9, z + 0.7 * s), (x + 0.8 * c, 0.0, z + 0.8 * s), 0.06, "gunmetal", 5))
            b.merge(_path([(x, 3.65, z), (x * 0.9, 4.0, z * 0.9), (x * 0.4, 4.0, z * 0.4)], 0.07, "steel", 6))
        _legs(b, [(1.2, 1.2), (-1.2, 1.2), (1.2, -1.2), (-1.2, -1.2)], 0.7)
        neck = 1.5
    elif variant == "workshop":  # a boxy hall with a big round door and a crane
        w, d = 5.6, 5.6
        prof = [(-d / 2, 0.5), (d / 2, 0.5), (d / 2, 3.6), (d / 2 - 0.7, 4.3), (-d / 2 + 0.7, 4.3), (-d / 2, 3.6)]
        b.merge(extrude(prof, w, hull))
        b.merge(box(w + 0.3, 0.5, d + 0.3, "ballast_block", center=(0.0, 0.25, 0.0)))
        for x in (-w / 2, 0.0, w / 2):
            b.merge(S.sweep([(x, y, z) for z, y in ((d / 2 + 0.04, 0.5), (d / 2 + 0.04, 3.62), (d / 2 - 0.68, 4.36),
                                                    (-d / 2 + 0.68, 4.36), (-d / 2 - 0.04, 3.62),
                                                    (-d / 2 - 0.04, 0.5))], [(-0.1, -0.08), (0.1, -0.08), (0.1, 0.08),
                                                                             (-0.1, 0.08)], trim))
        b.merge(box(1.7, 0.5, 1.6, "container_blue", center=(-1.3, 4.6, -0.8)))
        b.merge(cylinder(0.3, 0.3, 0.5, "gunmetal", 12, "y", (1.5, 4.5, 0.6)))
        b.merge(_path([(1.5, 4.7, 0.6), (1.5, 6.0, 0.6), (3.4, 6.5, 0.6)], 0.12, "paint_yellow", 6))
        b.merge(_bar((3.35, 6.45, 0.6), (3.35, 5.2, 0.6), 0.02, "cable"))
        b.merge(box(0.3, 0.3, 0.3, "gunmetal", center=(3.35, 5.1, 0.6)))
        for s in (1, -1):
            _lamp(b, (s * 2.3, 4.0, d / 2 + 0.1))
        neck = d / 2 - 0.2
    elif variant == "sphere":  # an observation ball at the end of a short bridge
        b.merge(S.lathe([(1.4, 0.0), (1.2, 0.4), (0.7, 0.9), (0.6, 1.3)], 12, "ballast_block", [None, None, hull]))
        cy = 3.0
        b.merge(_ball(2.3, cy, hull, trim, "acrylic" if not dark else "base_dark"))
        b.merge(cylinder(1.15, 1.15, 0.2, "base_dark", 14, "y", (0.0, 1.0, 0.0)))
        for k in range(3):
            a = math.pi / 2 + (k - 1) * 0.6
            b.merge(_bar((2.3 * math.cos(a), cy + 2.3 * math.sin(a), 0.05),
                         (2.55 * math.cos(a), cy + 2.55 * math.sin(a), 0.2), 0.05, "gunmetal", 5))
            _lamp(b, (2.55 * math.cos(a), cy + 2.55 * math.sin(a), 0.25), 0.16)
        neck = 1.8
    elif variant == "airlock":  # a chamber with a wide door on the sea and steps down
        b.merge(S.lathe([(2.2, 0.5), (2.4, 0.8), (2.4, 3.6), (2.0, 4.1), (0.0, 4.3)], 16, hull,
                        [None, None, trim, None]))
        b.merge(cylinder(2.6, 2.7, 0.5, "ballast_block", 16, "y", (0.0, 0.25, 0.0)))
        b.merge(box(2.8, 3.0, 1.2, trim, center=(0.0, 2.1, 2.2)))
        for k in range(3):
            b.merge(box(2.0, 0.2, 0.4, "tread_plate", center=(0.0, 0.5 - k * 0.18, 3.05 + k * 0.4)))
        for s in (1, -1):
            b.merge(_path([(s * 1.1, 1.5, 2.9), (s * 1.1, 1.5, 3.4), (s * 1.1, 0.9, 4.0), (s * 1.1, 0.0, 4.0)], 0.03,
                          "paint_yellow"))
            b.merge(box(0.14, 0.5, 0.06, "lamp_green" if s > 0 and not dark else "lamp_red",
                        center=(s * 1.24, 2.6, 2.82)))
            _lamp(b, (s * 1.0, 3.75, 2.75))
        m.add("body", b)
        door = cylinder(1.0, 1.0, 0.14, "steel", 18, "z", (-1.0, 0.0, 0.0), cap_mats=("wheel_hatch", "wheel_hatch"))
        m.add("door", door, (1.0, 1.85, 2.88), parent="body")
        _joint(m, "door", "y", 0.0, 1.9, role="work")
        m.meta["work_clip"] = "open"
        neck = 2.2
    elif variant == "dock":  # a mast with a collar a submarine backs into, lamps to steer by
        b.merge(S.lathe([(2.0, 0.0), (1.8, 0.6), (1.3, 1.0), (1.3, 3.4), (1.5, 3.7), (1.5, 4.6), (1.1, 5.0),
                         (0.0, 5.1)], 14, hull,
                        ["ballast_block", None, None, trim, None, trim, None]))
        b.merge(cylinder(1.1, 1.1, 2.6, hull, 14, "z", (0.0, TUBE_Y, 1.9)))
        b.merge(S.lathe([(0.75, 0.0), (1.35, 0.0), (1.45, 0.45), (1.3, 0.5), (0.8, 0.15), (0.75, 0.0)], 16,
                        "neoprene", caps=False, follow=True).transformed(
            compose(translate(0.0, TUBE_Y, 3.2), rot_x(math.pi / 2))))
        b.merge(cylinder(0.76, 0.76, 0.08, "steel", 14, "z", (0.0, TUBE_Y, 3.24), cap_mats=("wheel_hatch",) * 2))
        for s in (1, -1):
            b.merge(_path([(s * 1.1, 3.6, 0.6), (s * 1.9, 3.7, 2.2), (s * 1.9, 3.7, 4.2)], 0.09, "paint_yellow", 6))
            b.merge(_path([(s * 1.9, 3.7, 4.2), (s * 1.9, 2.2, 4.3), (s * 1.6, 1.5, 4.2)], 0.09, "paint_yellow", 6))
            for k in range(3):
                b.merge(box(0.12, 0.12, 0.12, "lamp_green" if s > 0 else "lamp_red",
                            center=(s * 1.9, 3.85, 2.4 + k * 0.8)))
        b.merge(_bar((0.0, 5.1, 0.0), (0.0, 6.6, 0.0), 0.05, "steel"))
        b.merge(cylinder(0.12, 0.09, 0.2, "lamp_amber" if not dark else "base_dark", 10, "y", (0.0, 6.7, 0.0)))
        asm.add_socket(m, "berth", (0.0, TUBE_Y, 3.7), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), part="body", size=0.8,
                       kind="mate")
        neck = 1.1
    else:  # junction: a small round node
        b.merge(S.lathe([(1.2, 0.5), (1.9, 0.9), (2.1, 1.3), (2.1, 3.3), (1.7, 3.9), (0.9, 4.2), (0.0, 4.25)], 16,
                        hull, [None, None, None, trim, None, None]))
        _legs(b, [(1.3, 1.3), (-1.3, 1.3), (1.3, -1.3), (-1.3, -1.3)], 0.9)
        for k in range(4):
            a = TAU * (k + 0.5) / 4
            b.merge(cylinder(0.36, 0.36, 0.14, "steel", 12, "z", (0.0, 2.5, 2.05),
                             cap_mats=(port, port)).transformed(rot_y(a)))
        b.merge(cylinder(0.6, 0.6, 0.3, "acrylic" if not dark else "base_dark", 12, "y", (0.0, 4.25, 0.0)))
        neck = 1.9
    if "body" not in m.parts:
        m.add("body", b)
    front = {"sphere": "s", "airlock": "s", "dock": "s"}.get(variant)
    for side in "nesw":
        if side in doors and (front is None or side == front):
            _doorway(b, side, neck, side not in open_doors, trim)
            dx, dz = SIDES[side]
            asm.add_socket(m, side, (dx * PLOT / 2, TUBE_Y, dz * PLOT / 2), (dx, 0.0, dz), (0.0, 1.0, 0.0),
                           part="body", size=TUBE_R * 2,
                           kind="tunnel")
            if variant in ("sphere", "dock", "power", "storage"):  # a long neck gets a prop
                b.merge(_bar((dx * 3.4, TUBE_Y - TUBE_R, dz * 3.4), (dx * 3.4, 0.0, dz * 3.4), 0.1, "gunmetal", 6))
    if variant in ("lab", "command", "power", "junction", "airlock"):
        _pipes(b, {"lab": 2.9, "command": 1.8, "power": 2.95, "junction": 1.9, "airlock": 2.4}[variant], 1.4, seed)
    if dark:
        for k in range(5):  # weed and fans have moved in
            a, r = rng.uniform(0, TAU), rng.uniform(2.6, 3.6)
            for j in range(4):
                b.merge(_ribbon((r * math.cos(a) + rng.uniform(-0.3, 0.3), 0.0,
                                 r * math.sin(a) + rng.uniform(-0.3, 0.3)), rng.uniform(0.7, 1.8), rng))
    m.meta["doors"] = "".join(s for s in "nesw" if s in (m.meta.get("sockets") or {}))
    return _done(m)


def _ball(r, cy, hull, trim, glass):
    """A sphere with its front half glass, looking to +z, in a hooped frame."""
    m = Mesh()
    b = S.lathe([(0.0, -r), (r * 0.6, -r * 0.8), (r * 0.86, -r * 0.5), (r, 0.0), (r * 0.93, r * 0.38),
                 (r * 0.7, r * 0.72), (r * 0.36, r * 0.94), (0.0, r)],
                18, hull, [hull, hull, trim, glass, glass, glass, glass], caps=False)
    m.merge(b.transformed(compose(translate(0.0, cy, 0.0), rot_x(math.pi / 2))))
    m.merge(cylinder(r + 0.08, r + 0.08, 0.2, trim, 18, "z", (0.0, cy, 0.05)))
    for k in range(3):
        a = math.pi * k / 3
        m.merge(_path([(math.cos(a) * r * 1.01 * math.cos(t), cy + math.sin(a) * r * 1.01 * math.cos(t),
                        r * 1.01 * math.sin(t))
                       for t in (math.pi * i / 10 for i in range(11))], 0.05, trim, 5))
    return m


def _ribbon(at, h, rng, mat="kelp"):
    """One blade of weed, bent by the current."""
    x, y, z = at
    a = rng.uniform(0, TAU)
    dx, dz = math.cos(a), math.sin(a)
    w = 0.09
    pts = [(x + dx * h * 0.05 * k * k * 0.5, y + h * k / 3, z + dz * h * 0.05 * k * k * 0.5) for k in range(4)]
    m = Mesh()
    for i in range(3):
        p, q = pts[i], pts[i + 1]
        wa, wb = w * (1 - i * 0.22), w * (1 - (i + 1) * 0.3)
        quad = [(p[0] - dz * wa, p[1], p[2] + dx * wa), (p[0] + dz * wa, p[1], p[2] - dx * wa), (q[0] + dz * wb, q[1],
                                                                                                 q[2] - dx * wb),
                (q[0] - dz * wb, q[1], q[2] + dx * wb)]
        m.poly(quad, mat)
        m.poly(list(reversed(quad)), mat)
    return m


def _tunnel_piece(m, variant, mat, dark):
    b = Mesh()
    if variant == "tunnel":
        b.merge(_tunnel(4.0, True, mat, dark))
        for z in (-1.0, 1.0):
            b.merge(_bar((0.0, 1.0, z), (0.0, 0.0, z), 0.1, "gunmetal", 6))
            b.merge(cylinder(0.4, 0.3, 0.12, "ballast_block", 10, "y", (0.0, 0.06, z)))
        m.add("body", b)
        ends = {"a": ((0.0, TUBE_Y, -2.0), (0.0, 0.0, -1.0)), "b": ((0.0, TUBE_Y, 2.0), (0.0, 0.0, 1.0))}
        asm.box_collider(m, "body", (-TUBE_R, 0.8, -2.0), (TUBE_R, TUBE_Y + TUBE_R, 2.0))
    else:  # a corner: from -z round to +x
        b.merge(S.lathe([(0.9, 0.9), (1.45, 1.2), (1.5, 3.2), (1.2, 3.7), (0.0, 3.8)], 14, mat,
                        [None, None, None, None]))
        for x, z, turn in ((0.0, -1.7, 0.0), (1.7, 0.0, math.pi / 2)):
            b.merge(_tunnel(0.8, False, mat, dark).transformed(compose(translate(x, 0.0, z), rot_y(turn))))
        b.merge(_bar((0.0, 1.0, 0.0), (0.0, 0.0, 0.0), 0.16, "gunmetal", 8))
        b.merge(cylinder(0.6, 0.45, 0.14, "ballast_block", 12, "y", (0.0, 0.07, 0.0)))
        m.add("body", b)
        ends = {"a": ((0.0, TUBE_Y, -2.0), (0.0, 0.0, -1.0)), "b": ((2.0, TUBE_Y, 0.0), (1.0, 0.0, 0.0))}
    for name, (pos, n) in ends.items():
        asm.add_socket(m, name, pos, n, (0.0, 1.0, 0.0), part="body", size=TUBE_R * 2, kind="tunnel")
    return _done(m)


# --------------------------------------------------------------------------- bases

BASES = {  # the middle, what must be there, what may fill up, how many modules in all
    "outpost": ("junction", ["habitat", "airlock", "power"], ["storage", "sphere"], 4),
    "research": ("lab", ["command", "moon_pool", "habitat", "power", "sphere", "airlock"],
                 ["lab", "storage", "greenhouse"], 9),
    "mining": ("workshop", ["power", "storage", "habitat", "airlock", "dock"], ["storage", "workshop", "power"], 8),
    "farm": ("greenhouse", ["greenhouse", "habitat", "moon_pool", "airlock", "storage"], ["greenhouse", "dome"], 8),
    "colony": ("dome", ["command", "habitat", "habitat", "greenhouse", "power", "moon_pool", "dock", "airlock",
                        "lab"], ["habitat", "dome", "storage",
               "sphere"], 13),
    "derelict": ("command", ["habitat", "lab", "power", "airlock"], ["storage", "greenhouse", "habitat"], 7),
}
_ENDS = ("airlock", "dock", "sphere")  # one door only: always at the edge
PITCH = PLOT + 4.0  # metres between the middles of neighbours: a plot and a tunnel


def base_layout(variant="research", seed=0, modules=0):
    """Where a base's modules stand: a list of {"module", "cell", "turn", "open"} on a grid PITCH
    apart, joined into one piece, and the tunnels as pairs of cells."""
    rng = _rng("layout", variant, seed)
    hub, need, more, count = BASES[variant]
    count = modules or count
    kinds = list(need)
    while len(kinds) < count - 1:
        kinds.append(rng.pick(more))
    kinds = kinds[:max(1, count - 1)]
    kinds.sort(key=lambda k: k in _ENDS)  # the ends go on last, at the rim
    placed, links = {(0, 0): hub}, []
    for kind in kinds:
        spots = []
        for (cx, cz), k in placed.items():
            if k in _ENDS or k == "habitat" and sum((cx, cz) in link for link in links) >= 2:
                continue
            for name, (dx, dz) in SIDES.items():
                if k == "habitat" and dx:  # a habitat has doors at its two ends only
                    continue
                c = (cx + int(dx), cz + int(dz))
                if c in placed or kind == "habitat" and dx:
                    continue
                near = sum((c[0] + int(ax), c[1] + int(az)) in placed for ax, az in SIDES.values())
                spots.append((abs(c[0]) + abs(c[1]) + near * 0.4 + rng.random() * 1.2, c, (cx, cz)))
        if not spots:
            continue
        _, c, frm = min(spots)
        placed[c] = kind
        links.append((frm, c))
    joined = {tuple(sorted(link)) for link in links}
    for a in sorted(placed):  # neighbours with doors facing get a second way round now and then
        for dx, dz in ((1, 0), (0, 1)):
            b = (a[0] + dx, a[1] + dz)
            if b not in placed or tuple(sorted((a, b))) in joined:
                continue
            ka, kb = placed[a], placed[b]
            if ka in _ENDS or kb in _ENDS or dx and "habitat" in (ka, kb) or rng.random() > 0.6:
                continue
            links.append((a, b))
            joined.add(tuple(sorted((a, b))))
    out = []
    for c, kind in placed.items():
        open_ = ""
        for a, b in links:
            if c in (a, b):
                o = b if c == a else a
                d = (float(o[0] - c[0]), float(o[1] - c[1]))
                open_ += next(k for k, v in SIDES.items() if v == d)
        turn = 0.0
        if kind in _ENDS:  # its one door ("s") turns to the tunnel
            turn = {"s": 0.0, "w": math.pi / 2, "n": math.pi, "e": -math.pi / 2}[open_[0]]
            open_ = "s"
        out.append({"module": kind, "cell": c, "turn": turn, "open": "".join(sorted(open_))})
    return {"modules": out, "tunnels": links, "pitch": PITCH}


def base(variant="research", seed=0, modules=0, hull="any"):
    rng = _rng("base", variant, seed)
    dark = variant == "derelict"
    plan = base_layout(variant, seed, modules)
    hull = hull if hull in HULLS else rng.pick(HULLS)
    sc = asm.scene(f"undersea_base_{variant}_{seed}", LAYOUT, variant=variant)
    xs = [p["cell"][0] for p in plan["modules"]]
    zs = [p["cell"][1] for p in plan["modules"]]
    ox, oz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2

    def at(c):
        return ((c[0] - ox) * PITCH, 0.0, (c[1] - oz) * PITCH)
    for k, p in enumerate(plan["modules"]):
        piece = module(p["module"], seed + k,
                       hull if k % 3 else ("base_white" if hull != "base_white" else "base_orange"), "any", p["open"],
                       dark)
        name = asm.place(sc, piece, at(p["cell"]), p["turn"], name=f"{p['module']}_{k}")
        for side in p["open"]:  # joined already
            sc.meta["sockets"].pop(f"{name}/{side}", None)
    for k, (a, b) in enumerate(plan["tunnels"]):
        pa, pb = at(a), at(b)
        mid = ((pa[0] + pb[0]) / 2, 0.0, (pa[2] + pb[2]) / 2)
        t = _model(f"tunnel_{k}", "structure")
        _tunnel_piece(t, "tunnel", hull if not dark else "base_overgrown", dark)
        name = asm.place(sc, t, mid, math.pi / 2 if a[0] != b[0] else 0.0, name=f"tunnel_{k}")
        for side in "ab":
            sc.meta["sockets"].pop(f"{name}/{side}", None)
    lo, hi = sc.world_mesh().bounds()
    sc.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2),
                   modules=len(plan["modules"]),
                   tunnels=len(plan["tunnels"]), size=[round(hi[0] - lo[0], 1), round(hi[2] - lo[2], 1)])
    return sc


# --------------------------------------------------------------------------- submarines and the like

SUBS = ["bubble", "deep_diver", "glider", "crawler", "tug", "scooter", "rov", "bell"]


def _arm(m, name, at, L=1.1, side=1, parent="body"):
    """A manipulator: two links and a claw; its shoulder is the working joint."""
    a = Mesh()
    a.merge(sphere(0.1, "gunmetal", 5, 8))
    a.merge(_bar((0.0, 0.0, 0.0), (side * 0.08, -0.16, L * 0.55), 0.05, "steel", 6))
    a.merge(sphere(0.075, "gunmetal", 5, 8, (side * 0.08, -0.16, L * 0.55)))
    a.merge(_bar((side * 0.08, -0.16, L * 0.55), (-side * 0.06, -0.12, L), 0.04, "steel", 6))
    for s in (1, -1):
        a.merge(_path([(-side * 0.06, -0.12, L), (-side * 0.06 + s * 0.09, -0.12, L + 0.12), (-side * 0.06 + s * 0.02,
                                                                                              -0.12, L + 0.24)], 0.02,
                                                                                              "hydraulic", 5))
    m.add(name, a, at, parent=parent)
    _joint(m, name, "x", -0.55, 0.0, role="work")
    m.meta["work_clip"] = "reach"


def sub(variant="bubble", seed=0, hull="any"):
    rng = _rng("sub", variant, seed)
    hull = hull if hull in HULLS else rng.pick(HULLS)
    trim = "base_white" if hull != "base_white" else "base_orange"
    m = _model(f"sub_{variant}_{seed}", "vehicle", vehicle="submersible", variant=variant, hull=hull)
    b = Mesh()
    seats = []
    if variant == "bubble":
        r, cy = 0.95, 1.25
        b.merge(_ball(r, cy, hull, trim, "acrylic"))
        for s in (1, -1):  # floats either side
            f = S.lathe([(0.0, -1.35), (0.2, -1.28), (0.34, -1.0), (0.36, 0.8), (0.24, 1.15), (0.0, 1.25)], 14, hull,
                        caps=False)
            b.merge(f.transformed(compose(translate(s * 1.15, 0.62, -0.1), rot_x(math.pi / 2))))
            for z in (-0.6, 0.4):
                b.merge(cylinder(0.375, 0.375, 0.08, "base_dark", 14, "z", (s * 1.15, 0.62, z)))
                b.merge(_bar((s * 1.05, 0.8, z), (s * 0.5, 1.2, z * 0.6), 0.06, "gunmetal", 6))
            b.merge(box(0.12, 0.1, 2.2, "gunmetal", center=(s * 1.15, 0.05, -0.1)))
            b.merge(_bar((s * 1.15, 0.3, 0.6), (s * 1.15, 0.08, 0.6), 0.04, "gunmetal", 5))
            b.merge(_bar((s * 1.15, 0.3, -0.8), (s * 1.15, 0.08, -0.8), 0.04, "gunmetal", 5))
            _lamp(b, (s * 0.75, 2.15, 0.55), 0.13)
        b.merge(box(1.0, 0.7, 1.0, hull, center=(0.0, 1.15, -1.0), top=(0.8, 0.8)))
        b.merge(_bar((-0.8, 2.12, 0.5), (0.8, 2.12, 0.5), 0.035, "gunmetal"))
        b.merge(cylinder(0.36, 0.36, 0.2, "steel", 12, "y", (0.0, 2.25, -0.25), cap_mats=("wheel_hatch",) * 2))
        m.add("body", b)
        _thruster(m, "prop_l", (0.75, 1.5, -1.45), 0.26)
        _thruster(m, "prop_r", (-0.75, 1.5, -1.45), 0.26)
        for s in (1, -1):
            b.merge(_bar((s * 0.45, 1.3, -1.2), (s * 0.55, 1.45, -1.4), 0.05, "gunmetal", 5))
        _arm(m, "arm_l", (0.55, 0.5, 0.75), 0.9, 1)
        _arm(m, "arm_r", (-0.55, 0.5, 0.75), 0.9, -1)
        b.merge(box(1.2, 0.1, 0.12, "gunmetal", center=(0.0, 0.5, 0.7)))
        b.merge(box(1.0, 0.24, 0.4, "fish_net", center=(0.0, 0.3, 1.15)))
        seats = [(0.0, 0.85, -0.05)]
    elif variant == "deep_diver":
        L = 5.4
        prof = [(0.0, -L / 2), (0.3, -L / 2 + 0.3), (0.8, -L / 2 + 1.2), (1.0, -L / 2 + 2.2), (1.05, 0.8),
                (0.95, L / 2 - 0.8), (0.6, L / 2 - 0.2), (0.0, L / 2)]
        body = S.lathe(prof, 16, hull, caps=False).transformed(compose(translate(0.0, 1.35, 0.0), rot_x(math.pi / 2)))
        b.merge(body)
        b.merge(box(1.5, 0.7, 2.8, "buoyancy_foam", center=(0.0, 2.2, -0.2), top=(0.8, 0.85)))
        b.merge(box(0.7, 0.7, 1.0, trim, center=(0.0, 2.8, 0.3), top=(0.8, 0.7)))
        b.merge(cylinder(0.26, 0.26, 0.1, "steel", 12, "y", (0.0, 3.18, 0.3), cap_mats=("wheel_hatch",) * 2))
        for x, y in ((0.0, 1.3), (0.42, 1.2), (-0.42, 1.2)):
            z = L / 2 - 0.25 if x == 0 else L / 2 - 0.42
            b.merge(cylinder(0.17, 0.2, 0.2, "brass", 12, "z", (x, y, z), cap_mats=("brass", "acrylic")))
        for s in (1, -1):
            b.merge(box(0.14, 0.14, 3.6, "gunmetal", center=(s * 0.75, 0.07, 0.0)))
            for z in (-1.2, 1.2):
                b.merge(_bar((s * 0.6, 0.7, z), (s * 0.75, 0.1, z), 0.06, "gunmetal", 5))
            for k in range(2):
                _lamp(b, (s * (0.35 + 0.35 * k), 2.45, 1.5), 0.13)
            b.merge(box(0.3, 0.1, 0.5, "zinc", center=(s * 0.95, 1.1, -1.2)))
        b.merge(box(1.3, 0.35, 0.7, "gunmetal", center=(0.0, 0.42, 2.0)))
        b.merge(box(1.2, 0.05, 0.6, "fish_net", center=(0.0, 0.62, 2.0)))
        b.merge(box(1.6, 0.06, 0.6, trim, center=(0.0, 1.35, -L / 2 + 0.7)))
        m.add("body", b)
        fin = box(0.07, 1.5, 0.7, trim, center=(0.0, 0.0, -0.35))
        m.add("rudder", fin, (0.0, 1.35, -L / 2 + 0.35), parent="body")
        _joint(m, "rudder", "y", -0.5, 0.5, role="steer")
        for s, side in ((1, "l"), (-1, "r")):
            _thruster(m, f"prop_{side}", (s * 1.2, 1.5, -1.5), 0.32)
            b.merge(_bar((s * 0.8, 1.5, -1.4), (s * 1.0, 1.5, -1.5), 0.07, "gunmetal", 5))
        _arm(m, "arm_l", (0.62, 0.75, 1.9), 1.3, 1)
        _arm(m, "arm_r", (-0.62, 0.75, 1.9), 1.3, -1)
        seats = [(0.0, 0.8, 1.2), (0.0, 0.8, 0.2)]
    elif variant == "glider":
        prof = [(0.0, -2.0), (0.14, -1.9), (0.42, -1.0), (0.55, 0.2), (0.48, 1.1), (0.24, 1.7), (0.0, 1.85)]
        b.merge(S.lathe(prof, 14, hull, [None, None, None, None, "acrylic", "acrylic"], caps=False).transformed(
            compose(translate(0.0, 0.75, 0.0), rot_x(math.pi / 2))))
        for s in (1, -1):
            wing = [(s * 0.4, 0.72, 0.5), (s * 2.4, 0.95, -0.7), (s * 2.4, 0.95, -1.1), (s * 0.4, 0.72, -0.9)]
            for dy, o in ((0.05, -1.0), (-0.05, 1.0)):
                b.poly([(x, y + dy, z) for x, y, z in wing], trim, outward=(s * 1.4, 0.8 + o * 9, -0.4))
            for i in range(4):
                p, q = wing[i], wing[(i + 1) % 4]
                b.poly([(p[0], p[1] - 0.05, p[2]), (q[0], q[1] - 0.05, q[2]), (q[0], q[1] + 0.05, q[2]),
                        (p[0], p[1] + 0.05, p[2])], trim,
                       outward=(s * 1.4, 0.8, -0.4))
            b.merge(box(0.06, 0.6, 0.45, hull, center=(s * 2.4, 1.05, -0.95), top=(1.0, 0.6)))
            b.merge(cylinder(0.05, 0.05, 0.1, "lamp_green" if s > 0 else "lamp_red", 8, "z", (s * 2.4, 0.95, -0.66)))
            _lamp(b, (s * 0.3, 0.42, 1.3), 0.08)
            b.merge(box(0.1, 0.2, 1.6, "gunmetal", center=(s * 0.35, 0.1, 0.0)))
            b.merge(_bar((s * 0.35, 0.18, 0.4), (s * 0.3, 0.4, 0.4), 0.04, "gunmetal", 5))
            b.merge(_bar((s * 0.35, 0.18, -0.5), (s * 0.3, 0.4, -0.5), 0.04, "gunmetal", 5))
        m.add("body", b)
        m.add("rudder", box(0.05, 0.9, 0.5, trim, center=(0.0, 0.35, -0.25), top=(1.0, 0.6)), (0.0, 0.85, -1.5),
              parent="body")
        _joint(m, "rudder", "y", -0.5, 0.5, role="steer")
        _thruster(m, "prop", (0.0, 0.75, -2.05), 0.3)
        seats = [(0.0, 0.4, 0.55)]
    elif variant == "crawler":
        from .farming import _track
        t = Mesh()
        for tri in _track(3.0, 0.46, 0.55, "neoprene").tris:
            t.tris.append(tri[:6] + ({"rubber": "neoprene", "farm_grey": "base_dark"}.get(tri[6], tri[6]),))
        for s in (1, -1):
            b.merge(t.transformed(translate(s * 1.15, 0.0, 0.0)))
            b.merge(box(0.62, 0.06, 3.9, trim, center=(s * 1.15, 1.02, 0.0)))
            b.merge(box(0.3, 0.3, 1.8, "gunmetal", center=(s * 0.75, 0.7, 0.0)))
            for k in range(2):
                _lamp(b, (s * (0.3 + 0.5 * k), 2.75, 1.35), 0.13)
        b.merge(S.bevel_box(1.3, 0.6, 3.8, 0.1, "base_dark", (0.0, 0.95, 0.0)))
        b.merge(_ball(0.95, 1.95, hull, trim, "acrylic").transformed(translate(0.0, 0.0, 0.9)))
        b.merge(S.lathe([(0.0, -1.15), (0.6, -1.05), (0.85, -0.7), (0.85, 0.8)], 14, hull, caps=False).transformed(
            compose(translate(0.0, 1.85, -0.75), rot_x(math.pi / 2))))
        b.merge(box(0.6, 0.35, 1.4, "buoyancy_foam", center=(0.0, 2.8, -0.8)))
        b.merge(cylinder(0.3, 0.3, 0.14, "steel", 12, "z", (0.0, 1.85, -1.95), cap_mats=("wheel_hatch",) * 2))
        b.merge(_bar((0.0, 2.9, -1.3), (0.0, 4.0, -1.4), 0.03, "steel"))
        b.merge(cylinder(0.07, 0.06, 0.12, "lamp_amber", 8, "y", (0.0, 4.05, -1.4)))
        m.add("body", b)
        _arm(m, "arm_l", (0.7, 1.15, 1.9), 1.3, 1)
        _arm(m, "arm_r", (-0.7, 1.15, 1.9), 1.3, -1)
        seats = [(0.0, 1.4, 0.8), (0.0, 1.3, -0.6)]
    elif variant == "tug":
        b.merge(extrude([(-2.2, 0.4), (1.6, 0.4), (2.2, 0.9), (1.9, 1.3), (-2.2, 1.3)], 2.6, hull))
        b.merge(box(2.4, 0.06, 2.6, "tread_plate", center=(0.0, 1.33, -0.85)))
        b.merge(_ball(0.85, 1.9, hull, trim, "acrylic").transformed(translate(0.0, 0.0, 1.1)))
        for s in (1, -1):
            b.merge(box(0.4, 0.36, 4.0, "neoprene", center=(s * 1.42, 0.8, 0.0)))
            b.merge(box(0.18, 0.4, 3.0, "gunmetal", center=(s * 0.9, 0.2, -0.2)))
            b.merge(_path([(s * 1.1, 1.35, -0.2), (s * 1.1, 2.5, -0.5), (0.0, 2.7, -0.5)], 0.06, "paint_yellow"))
            _lamp(b, (s * 0.95, 1.55, 1.75), 0.15)
        b.merge(cylinder(0.28, 0.28, 0.9, "steel", 12, "x", (0.0, 1.75, -1.0)))
        for s in (1, -1):
            b.merge(cylinder(0.42, 0.42, 0.06, "paint_yellow", 14, "x", (s * 0.48, 1.75, -1.0)))
            b.merge(box(0.08, 0.5, 0.4, "gunmetal", center=(s * 0.58, 1.55, -1.0)))
        b.merge(_path([(0.0, 1.95, -1.2), (0.0, 1.7, -2.2)], 0.03, "cable"))
        m.add("body", b)
        for k, x in enumerate((-0.8, 0.0, 0.8)):
            _thruster(m, f"prop_{k}", (x, 0.85, -2.35), 0.34)
        asm.add_socket(m, "tow", (0.0, 1.7, -2.3), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), part="body", size=0.3,
                       kind="hitch")
        asm.add_socket(m, "cargo_deck", (0.0, 1.36, -0.5), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=1.6,
                       kind="cargo")
        seats = [(0.0, 1.45, 1.0)]
    elif variant == "scooter":
        b.merge(S.lathe([(0.0, -0.6), (0.14, -0.5), (0.2, -0.1), (0.2, 0.3), (0.13, 0.5), (0.0, 0.56)], 14, hull,
                        [None, None, trim, None, "acrylic"],
                        caps=False).transformed(compose(translate(0.0, 0.3, 0.0), rot_x(math.pi / 2))))
        b.merge(_path([(-0.34, 0.42, -0.2), (-0.2, 0.5, -0.05), (0.2, 0.5, -0.05), (0.34, 0.42, -0.2)], 0.018,
                      "gunmetal"))
        for s in (1, -1):
            b.merge(_bar((s * 0.28, 0.455, -0.13), (s * 0.36, 0.41, -0.22), 0.024, "neoprene", 6))
            b.merge(box(0.05, 0.12, 0.3, "gunmetal", center=(s * 0.12, 0.06, 0.0)))
        b.merge(cylinder(0.05, 0.06, 0.08, "gunmetal", 8, "z", (0.0, 0.55, 0.2), cap_mats=("gunmetal", "flood_lamp")))
        m.add("body", b)
        _thruster(m, "prop", (0.0, 0.3, -0.62), 0.17)
        for s, g in ((1, "grip_l"), (-1, "grip_r")):
            asm.add_socket(m, g, (s * 0.32, 0.44, -0.18), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.05,
                           kind="grip")
    elif variant == "rov":
        b.merge(box(1.0, 0.34, 1.3, "buoyancy_foam", center=(0.0, 0.88, 0.0)))
        for s in (1, -1):
            for z in (0.58, -0.58):
                b.merge(_bar((s * 0.45, 0.05, z), (s * 0.45, 0.72, z), 0.035, "gunmetal", 5))
            b.merge(box(0.1, 0.07, 1.4, "neoprene", center=(s * 0.45, 0.035, 0.0)))
            b.merge(_bar((s * 0.45, 0.4, -0.58), (s * 0.45, 0.4, 0.58), 0.03, "gunmetal", 5))
            _lamp(b, (s * 0.3, 0.62, 0.62), 0.09)
        b.merge(cylinder(0.15, 0.15, 0.8, "tank_silver", 12, "z", (0.0, 0.35, -0.1)))
        b.merge(sphere(0.13, "acrylic", 6, 10, (0.0, 0.45, 0.58)))
        b.merge(_path([(0.0, 1.05, -0.3), (0.0, 1.5, -0.5), (0.1, 1.8, -1.1), (0.0, 2.6, -1.4)], 0.025, "paint_orange"))
        m.add("body", b)
        for s, side in ((1, "l"), (-1, "r")):
            _thruster(m, f"prop_{side}", (s * 0.28, 0.42, -0.6), 0.14)
        _arm(m, "arm_l", (0.36, 0.25, 0.6), 0.7, 1)
        _arm(m, "arm_r", (-0.36, 0.25, 0.6), 0.7, -1)
    else:  # bell
        b.merge(S.lathe([(0.95, 0.75), (1.05, 0.9), (1.05, 2.0), (0.8, 2.5), (0.3, 2.75), (0.0, 2.8)], 16, hull,
                        [trim, None, None, None, None], caps=False))
        b.merge(S.lathe([(0.9, 2.0), (0.9, 0.75), (0.95, 0.75)], 16, "bulkhead", caps=False, follow=True))
        b.merge(cylinder(0.9, 0.9, 0.05, "moon_pool", 16, "y", (0.0, 0.95, 0.0)))
        for k in range(6):
            a = TAU * k / 6
            b.merge(cylinder(0.2, 0.22, 0.12, "brass", 12, "z", (0.0, 1.6, 1.05),
                             cap_mats=("brass", "acrylic")).transformed(rot_y(a)))
        for k in range(4):
            a = TAU * (k + 0.5) / 4
            c, s = math.cos(a), math.sin(a)
            b.merge(_bar((1.0 * c, 0.95, 1.0 * s), (1.15 * c, 0.1, 1.15 * s), 0.05, "gunmetal", 5))
            b.merge(cylinder(0.12, 0.12, 1.1, "tank_silver", 10, "y", (1.2 * c, 1.5, 1.2 * s)))
        b.merge(hoop(1.15, 0.05, "ballast_block", 0.12, 18, "y"))
        b.merge(_bar((0.0, 2.75, 0.0), (0.0, 7.0, 0.0), 0.03, "cable"))
        b.merge(_path([(0.2, 2.7, 0.0), (0.3, 4.0, 0.1), (0.15, 5.6, -0.1), (0.2, 7.0, 0.0)], 0.035, "paint_orange"))
        b.merge(hoop(0.2, 0.04, "steel", 0.0, 12, "z", (0.0, 2.9, 0.0)))
        for s in (1, -1):
            _lamp(b, (s * 0.7, 2.35, 0.75), 0.12)
        m.add("body", b)
        seats = [(0.5, 1.2, 0.0), (-0.5, 1.2, 0.0)]
    for k, at in enumerate(seats):
        asm.add_socket(m, "rider" if k == 0 else f"seat_{k}", at, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body",
                       size=0.4, kind="seat")
    top = {"bubble": 1.6, "deep_diver": 1.4, "glider": 6.0, "crawler": 1.8, "tug": 2.4, "scooter": 1.8, "rov": 1.2,
           "bell": 0.0}[variant]
    depth = {"bubble": 1000, "deep_diver": 6500, "glider": 300, "crawler": 4000, "tug": 800, "scooter": 60,
             "rov": 6000, "bell": 450}[variant]
    lo, _hi = m.world_mesh().bounds()
    if seats and variant != "bell":
        asm.add_socket(m, "mate", (0.0, TUBE_Y if variant == "tug" else 1.5, lo[2]), (0.0, 0.0, -1.0),
                       (0.0, 1.0, 0.0), part="body", size=0.8, kind="mate")
    m.meta.update(top_speed=top, max_depth=depth, wheels=[])
    return _done(m)


# --------------------------------------------------------------------------- equipment

EQUIPMENT = ["floodlight", "turbine", "vent_tap", "pipeline", "drill", "ore_lift", "kelp_rack", "oyster_rack",
             "fish_pen", "sonar", "beacon",
             "deco_chamber", "tank_rack", "lift_bag", "supply_pod", "battery"]


def equipment(variant="floodlight", seed=0, length=8.0):
    rng = _rng("equipment", variant, seed)
    m = _model(f"undersea_{variant}_{seed}", "prop", variant=variant)
    b = Mesh()
    if variant == "floodlight":
        for k in range(3):
            a = TAU * k / 3
            b.merge(_bar((0.0, 1.0, 0.0), (0.9 * math.cos(a), 0.05, 0.9 * math.sin(a)), 0.05, "gunmetal", 6))
            b.merge(cylinder(0.2, 0.16, 0.1, "ballast_block", 8, "y", (0.9 * math.cos(a), 0.05, 0.9 * math.sin(a))))
        b.merge(_bar((0.0, 0.8, 0.0), (0.0, 3.6, 0.0), 0.07, "paint_yellow", 8))
        b.merge(box(1.5, 0.1, 0.1, "gunmetal", center=(0.0, 3.5, 0.0)))
        for x in (-0.5, 0.5):
            for y in (3.35, 3.8):
                b.merge(box(0.6, 0.36, 0.2, {"default": "base_dark", "front": "flood_lamp"},
                            center=(0.0, 0.0, 0.0)).transformed(
                    compose(translate(x, y, 0.12), rot_x(0.35))))
        b.merge(box(0.4, 0.5, 0.3, "base_orange", center=(0.0, 0.7, -0.2)))
        m.add("body", b)
        asm.add_socket(m, "light", (0.0, 3.6, 0.3), (0.0, -0.35, 0.94), (0.0, 1.0, 0.0), part="body", size=1.0,
                       kind="light")
    elif variant == "turbine":  # three blades in the current
        b.merge(cylinder(1.5, 1.3, 0.5, "ballast_block", 14, "y", (0.0, 0.25, 0.0)))
        b.merge(cylinder(0.34, 0.24, 5.0, "base_yellow", 14, "y", (0.0, 2.9, 0.0)))
        b.merge(S.lathe([(0.0, -1.1), (0.24, -0.95), (0.42, -0.2), (0.42, 0.5), (0.36, 0.62)], 14,
                        "base_yellow").transformed(
            compose(translate(0.0, 5.5, 0.0), rot_x(math.pi / 2))))
        b.merge(box(0.08, 0.9, 0.7, "base_yellow", center=(0.0, 6.1, -0.75), top=(1.0, 0.6)))
        b.merge(_path([(0.3, 0.7, 0.3), (1.2, 0.5, 1.2), (2.2, 0.08, 1.8), (3.2, 0.06, 1.7)], 0.06, "cable"))
        m.add("body", b)
        rot = S.lathe([(0.36, 0.0), (0.3, 0.3), (0.0, 0.5)], 12, "base_white").transformed(rot_x(math.pi / 2))
        for k in range(3):
            blade = Mesh()
            rows = [(0.3, 0.2, 0.7), (1.0, 0.42, 0.5), (2.0, 0.3, 0.3), (3.1, 0.12, 0.12)]
            quads = []
            for y, w, tw in rows:
                c, s = math.cos(tw), math.sin(tw)
                quads.append([(-w * c, y, -w * s), (0.0, y, 0.07), (w * c, y, w * s), (0.0, y, -0.07)])
            for q0, q1 in zip(quads, quads[1:]):
                for i in range(4):
                    j = (i + 1) % 4
                    mid = tuple((sum(p[a] for p in q0) + sum(p[a] for p in q1)) / 8 for a in range(3))
                    blade.poly([q0[i], q0[j], q1[j], q1[i]], "blade_white", outward=mid)
            blade.poly(quads[-1], "blade_white", outward=(0.0, 0.0, 0.0))
            rot.merge(blade.transformed(compose(translate(0.0, 0.0, 0.14), rot_z(TAU * k / 3))))
        m.add("rotor", rot, (0.0, 5.5, 0.64), parent="body")
        _joint(m, "rotor", "z", spin=TAU / 3)
        asm.box_collider(m, "body", (-0.6, 0.0, -0.6), (0.6, 5.5, 0.6))
    elif variant == "vent_tap":  # a hood over a vent, heat drawn off to the base
        b.merge(vent_mesh(rng, 1.5, 0.7))
        b.merge(S.lathe([(1.5, 1.4), (1.35, 2.0), (0.55, 2.9), (0.5, 3.5)], 14, "base_dark", ["steel", None, None],
                        caps=False))
        b.merge(S.lathe([(0.5, 3.0), (1.4, 1.4)], 14, "rust", caps=False, follow=True))
        for k in range(4):
            a = TAU * (k + 0.5) / 4
            c, s = math.cos(a), math.sin(a)
            b.merge(_bar((1.45 * c, 1.6, 1.45 * s), (2.0 * c, 0.05, 2.0 * s), 0.09, "gunmetal", 6))
            b.merge(cylinder(0.32, 0.26, 0.12, "ballast_block", 10, "y", (2.0 * c, 0.06, 2.0 * s)))
        b.merge(_path([(0.0, 3.4, 0.0), (0.0, 3.9, 0.3), (0.0, 3.7, 1.8), (0.0, 0.5, 2.6), (0.0, 0.35, 4.0)], 0.2,
                      "steel", 10))
        for t in ((0.0, 3.72, 1.75), (0.0, 1.4, 2.42)):
            b.merge(sphere(0.3, "base_orange", 6, 10, t))
        m.add("body", b)
        w = hoop(0.42, 0.035, "paint_red", 0.0, 14, "z")
        for k in range(4):
            a = TAU * k / 4
            w.merge(_bar((0.0, 0.0, 0.0), (0.42 * math.cos(a), 0.42 * math.sin(a), 0.0), 0.022, "paint_red", 5))
        m.add("valve", w, (0.0, 1.4, 2.86), parent="body")
        b.merge(_bar((0.0, 1.4, 2.4), (0.0, 1.4, 2.86), 0.05, "steel"))
        _joint(m, "valve", "z", 0.0, 3.0, role="work")
        m.meta["work_clip"] = "turn"
    elif variant == "pipeline":  # along +x from x = 0
        n = max(1, int(round(length / 4.0)))
        L = n * 4.0
        for z, r, mat in ((-0.3, 0.26, "base_orange"), (0.32, 0.16, "steel")):
            b.merge(cylinder(r, r, L, mat, 12, "x", (L / 2, 0.75, z)))
            for k in range(n + 1):
                x = min(max(k * 4.0, 0.07), L - 0.07)
                b.merge(cylinder(r + 0.09, r + 0.09, 0.14, "gunmetal", 12, "x", (x, 0.75, z)))
        for k in range(n):
            x = k * 4.0 + 2.0
            b.merge(box(0.3, 0.42, 1.3, "ballast_block", center=(x, 0.21, 0.0)))
            b.merge(box(0.2, 0.1, 1.2, "gunmetal", center=(x, 0.46, 0.0)))
            b.merge(cylinder(0.3, 0.3, 0.12, "zinc", 12, "x", (x - 0.6, 0.75, -0.3)))
        m.add("body", b)
        asm.add_socket(m, "end_a", (0.0, 0.75, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), part="body", size=0.5,
                       kind="pipe")
        asm.add_socket(m, "end_b", (L, 0.75, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), part="body", size=0.5, kind="pipe")
        asm.box_collider(m, "body", (0.0, 0.0, -0.65), (L, 1.0, 0.65))
    elif variant == "drill":
        for k in range(4):
            a = TAU * (k + 0.5) / 4
            c, s = math.cos(a), math.sin(a)
            b.merge(_bar((0.7 * c, 6.2, 0.7 * s), (2.3 * c, 0.2, 2.3 * s), 0.1, "paint_yellow", 6))
            b.merge(cylinder(0.5, 0.4, 0.2, "ballast_block", 10, "y", (2.3 * c, 0.1, 2.3 * s)))
            for y, y2 in ((1.6, 3.2), (3.2, 4.8)):
                b2 = a + TAU / 4
                f0, f1 = 2.3 - 1.6 * (y - 0.2) / 6.0, 2.3 - 1.6 * (y2 - 0.2) / 6.0
                b.merge(_bar((f0 * c, y, f0 * s), (f1 * math.cos(b2), y2, f1 * math.sin(b2)), 0.04, "steel", 5))
                b.merge(_bar((f0 * c, y, f0 * s), (f0 * math.cos(b2), y, f0 * math.sin(b2)), 0.05, "paint_yellow", 5))
        b.merge(box(1.5, 0.3, 1.5, "gunmetal", center=(0.0, 6.3, 0.0)))
        b.merge(box(0.9, 0.7, 0.9, "base_orange", center=(0.0, 6.8, 0.0)))
        b.merge(S.lathe([(1.2, 0.02), (0.9, 0.25), (0.45, 0.3), (0.3, 0.1)], 12, "cut_ore", caps=False))
        b.merge(cylinder(0.3, 0.3, 0.02, "paint_black", 12, "y", (0.0, 0.05, 0.0)))
        for s in (1, -1):
            _lamp(b, (s * 0.7, 6.0, 0.75), 0.14)
        m.add("body", b)
        bit = cylinder(0.12, 0.12, 5.2, "steel", 10, "y", (0.0, 3.4, 0.0))
        for k in range(10):
            bit.merge(box(0.5, 0.05, 0.12, "hydraulic", center=(0.0, 0.9 + k * 0.13, 0.0)).transformed(rot_y(k * 0.63)))
        bit.merge(S.lathe([(0.0, 0.1), (0.3, 0.55), (0.34, 0.8), (0.12, 0.95)], 10, "hydraulic"))
        m.add("bit", bit, (0.0, 0.0, 0.0), parent="body")
        _joint(m, "bit", "y", spin=TAU / 2)
    elif variant == "ore_lift":  # a bucket chain up from a hopper of cut ore
        b.merge(box(2.6, 1.4, 2.2, {"default": "base_yellow", "top": "cut_ore"}, center=(0.0, 0.9, 0.0),
                    top=(1.15, 1.15)))
        for s1 in (1, -1):
            for s2 in (1, -1):
                b.merge(_bar((s1 * 1.1, 0.6, s2 * 0.9), (s1 * 1.3, 0.0, s2 * 1.1), 0.08, "gunmetal", 5))
        b.merge(box(0.9, 0.12, 0.12, "gunmetal", center=(0.0, 7.2, 0.0)))
        for s in (1, -1):
            b.merge(_bar((s * 0.45, 1.4, 0.0), (s * 0.45, 7.3, 0.0), 0.07, "paint_yellow", 6))
            for k in range(5):
                b.merge(_bar((-0.45, 1.9 + k * 1.05, 0.0), (0.45, 1.9 + k * 1.05 + 0.5, 0.0), 0.03, "steel", 5))
        for k in range(6):
            for z in (0.32, -0.32):
                y = 1.9 + k * 0.95 + (0.4 if z < 0 else 0.0)
                b.merge(box(0.5, 0.4, 0.3, {"default": "steel", "top": "cut_ore" if z > 0 else "steel"},
                            center=(0.0, y, z), top=(1.1, 1.2)))
        for z in (0.32, -0.32):
            b.merge(_bar((0.0, 1.5, z), (0.0, 7.2, z), 0.03, "cable"))
        b.merge(sphere(0.8, "buoyancy_foam", 7, 12, (0.0, 8.0, 0.0), (1.0, 0.8, 1.0)))
        m.add("body", b)
        wh = cylinder(0.36, 0.36, 0.3, "gunmetal", 14, "x")
        for k in range(8):
            wh.merge(box(0.3, 0.1, 0.1, "steel", center=(0.0, 0.38, 0.0)).transformed(rot_x(TAU * k / 8)))
        m.add("wheel", wh, (0.0, 7.1, 0.0), parent="body")
        _joint(m, "wheel", "x", spin=TAU / 8)
    elif variant == "kelp_rack":  # ropes of kelp between posts
        L = 6.0
        for x in (-1.8, 0.0, 1.8):
            for z in (-L / 2, L / 2):
                b.merge(_bar((x, 0.0, z), (x, 3.4, z), 0.07, "galvanised", 6))
                b.merge(cylinder(0.3, 0.24, 0.16, "ballast_block", 8, "y", (x, 0.08, z)))
                b.merge(sphere(0.2, "paint_orange", 5, 8, (x, 3.55, z)))
            b.merge(_path([(x, 3.2, -L / 2), (x, 3.06, 0.0), (x, 3.2, L / 2)], 0.025, "rope"))
            for k in range(13):
                z = -L / 2 + 0.3 + k * (L - 0.6) / 12
                h = rng.uniform(1.7, 2.7)
                for turn in (0.0, math.pi / 2):
                    for s in (1, -1):
                        q = [(-0.16, -h, 0.0), (0.16, -h, 0.0), (0.2, 0.0, 0.0), (-0.2, 0.0, 0.0)]
                        k2 = Mesh()
                        k2.poly(q if s > 0 else [q[1], q[0], q[3], q[2]], "kelp_line")
                        b.merge(k2.transformed(compose(translate(x, 3.12, z), rot_y(turn + rng.uniform(-0.2, 0.2)))))
        for z in (-L / 2, L / 2):
            b.merge(_bar((-1.8, 3.35, z), (1.8, 3.35, z), 0.05, "galvanised", 5))
        m.add("body", b)
    elif variant == "oyster_rack":
        for y in (0.5, 1.05, 1.6):
            for x in (-0.9, 0.9):
                b.merge(box(1.6, 0.16, 1.1, {"default": "plastic_black", "top": "oyster_tray"}, center=(x, y, 0.0)))
        for x in (-1.75, 0.0, 1.75):
            for z in (-0.56, 0.56):
                b.merge(_bar((x, 0.0, z), (x, 1.85, z), 0.035, "galvanised", 5))
            b.merge(_bar((x, 1.8, -0.56), (x, 1.8, 0.56), 0.03, "galvanised", 5))
        for k in range(8):
            b.merge(sphere(0.09, "barnacle", 4, 6, (rng.uniform(-1.6, 1.6), 0.05, rng.uniform(-0.8, 0.8)),
                           (1.0, 0.6, 1.0)))
        m.add("body", b)
    elif variant == "fish_pen":  # a net cage, fish going round in it
        R, H = 3.6, 5.0
        sides = 16
        for y in (0.7, H / 2 + 0.3, H):
            b.merge(hoop(R, 0.09, "base_orange" if y == H else "plastic_black", y, sides, "y"))
        for k in range(sides):
            a, a2 = TAU * k / sides, TAU * (k + 1) / sides
            p, q = (R * math.cos(a), R * math.sin(a)), (R * math.cos(a2), R * math.sin(a2))
            _two_sided(b, [(p[0], 0.7, p[1]), (q[0], 0.7, q[1]), (q[0], H, q[1]), (p[0], H, p[1])], "fish_net",
                       (0.0, H / 2, 0.0))
            for y, up in ((H, 1), (0.7, -1)):
                for s in (1, -1):
                    b.poly([(p[0], y, p[1]), (q[0], y, q[1]), (0.0, y + up * 0.35, 0.0)], "fish_net",
                           outward=(0.0, y - up * s * 9, 0.0))
            if k % 4 == 0:
                b.merge(_bar((p[0], 0.7, p[1]), (p[0] * 1.35, 0.05, p[1] * 1.35), 0.03, "cable"))
                b.merge(box(0.5, 0.3, 0.5, "ballast_block", center=(p[0] * 1.35, 0.15, p[1] * 1.35)))
                b.merge(sphere(0.28, "paint_orange", 5, 8, (p[0] * 1.03, H + 0.25, p[1] * 1.03)))
        m.add("body", b)
        school = Mesh()
        for k in range(26):
            a, r, y = rng.uniform(0, TAU), rng.uniform(1.2, 3.0), rng.uniform(1.4, H - 0.6)
            f = sphere(0.2, "scales_silver", 5, 7, (0.0, 0.0, 0.0), (0.4, 0.62, 1.5))
            tail = [(0.0, 0.0, -0.26), (0.0, 0.14, -0.44), (0.0, -0.14, -0.44)]
            f.poly(tail, "fin", outward=(-1.0, 0.0, 0.0))
            f.poly(tail, "fin", outward=(1.0, 0.0, 0.0))
            school.merge(f.transformed(compose(rot_y(a), translate(r, y, 0.0))))
        m.add("school", school, (0.0, 0.0, 0.0), parent="body")
        _joint(m, "school", "y", spin=-TAU / 8)
    elif variant == "sonar":
        b.merge(cylinder(0.9, 0.7, 0.3, "ballast_block", 12, "y", (0.0, 0.15, 0.0)))
        b.merge(_bar((0.0, 0.3, 0.0), (0.0, 2.6, 0.0), 0.1, "gunmetal", 8))
        for k in range(3):
            a = TAU * k / 3
            b.merge(_bar((0.0, 1.4, 0.0), (0.75 * math.cos(a), 0.3, 0.75 * math.sin(a)), 0.05, "gunmetal", 5))
        b.merge(box(0.4, 0.5, 0.3, "base_orange", center=(0.0, 0.9, 0.18)))
        m.add("body", b)
        head = box(1.7, 0.8, 0.16, {"default": "base_dark", "front": "sonar_face"}, center=(0.0, 0.3, 0.1))
        head.merge(cylinder(0.16, 0.16, 0.3, "gunmetal", 10, "y"))
        head.merge(cylinder(0.06, 0.05, 0.1, "lamp_red", 8, "y", (0.0, 0.76, 0.1)))
        m.add("head", head, (0.0, 2.75, 0.0), parent="body")
        _joint(m, "head", "y", spin=TAU)
    elif variant == "beacon":
        b.merge(cylinder(0.5, 0.4, 0.24, "ballast_block", 12, "y", (0.0, 0.12, 0.0)))
        b.merge(_bar((0.0, 0.2, 0.0), (0.0, 1.9, 0.0), 0.05, "base_yellow", 8))
        for y in (0.6, 1.1):
            b.merge(cylinder(0.056, 0.056, 0.2, "paint_black", 8, "y", (0.0, y, 0.0)))
        b.merge(cylinder(0.14, 0.14, 0.24, "lamp_amber", 10, "y", (0.0, 2.0, 0.0)))
        b.merge(S.lathe([(0.18, 2.12), (0.16, 2.2), (0.0, 2.26)], 10, "base_dark"))
        m.add("body", b)
        asm.add_socket(m, "light", (0.0, 2.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.3,
                       kind="light")
    elif variant == "deco_chamber":  # where divers sit out the pressure
        b.merge(S.lathe([(0.0, -1.9), (0.7, -1.8), (1.05, -1.4), (1.05, 1.4), (0.7, 1.8), (0.0, 1.9)], 18,
                        "base_white", caps=False).transformed(
            compose(translate(0.0, 1.35, 0.0), rot_z(math.pi / 2))))
        for x in (-1.0, 0.0, 1.0):
            b.merge(cylinder(1.09, 1.09, 0.12, "base_orange", 18, "x", (x, 1.35, 0.0)))
        for x in (-0.5, 0.5):
            b.merge(cylinder(0.24, 0.26, 0.14, "steel", 12, "z", (x, 1.6, 1.02), cap_mats=("steel", "hull_window")))
        for x in (-1.1, 1.1):
            b.merge(box(0.3, 0.5, 1.7, "gunmetal", center=(x, 0.25, 0.0)))
        b.merge(cylinder(0.5, 0.5, 0.2, "steel", 14, "x", (1.92, 1.35, 0.0), cap_mats=("wheel_hatch",) * 2))
        b.merge(box(0.8, 0.6, 0.2, "base_dark", center=(0.0, 0.85, 1.2)))
        b.merge(box(0.7, 0.4, 0.02, "space_console", center=(0.0, 0.9, 1.31)))
        for k in range(3):
            b.merge(cylinder(0.12, 0.12, 1.4, "tank_silver", 10, "x", (0.0, 0.3, -0.7 - k * 0.26)))
        m.add("body", b)
    elif variant == "tank_rack":
        for k in range(8):
            x, z = (k % 4 - 1.5) * 0.3, (k // 4 - 0.5) * 0.34
            mat = rng.pick(["base_yellow", "tank_silver", "base_orange", "plastic_blue"])
            b.merge(S.lathe([(0.1, 0.1), (0.11, 0.14), (0.11, 0.72), (0.07, 0.8), (0.03, 0.83)], 10, mat,
                            center=(x, 0.0, z)))
            b.merge(cylinder(0.035, 0.035, 0.08, "chrome", 8, "y", (x, 0.87, z)))
        b.merge(box(1.35, 0.1, 0.8, "gunmetal", center=(0.0, 0.05, 0.0)))
        for s in (1, -1):
            for z in (-0.36, 0.0, 0.36):
                b.merge(_bar((s * 0.65, 0.05, z), (s * 0.65, 0.95, z), 0.022, "paint_yellow", 5))
        for z in (-0.36, 0.0, 0.36):
            for y in (0.5, 0.95):
                b.merge(_bar((-0.65, y, z), (0.65, y, z), 0.018, "paint_yellow", 5))
        m.add("body", b)
    elif variant == "lift_bag":  # a bag of air bringing a crate up
        b.merge(S.lathe([(0.35, 2.4), (0.95, 3.2), (1.1, 3.9), (0.85, 4.5), (0.4, 4.8), (0.0, 4.85)], 14,
                        "paint_orange", [None, "paint_yellow", None, None, None],
                        caps=False))
        b.merge(S.lathe([(1.05, 3.8), (0.92, 3.2), (0.33, 2.42)], 14, "paint_orange", caps=False, follow=True))
        for k in range(4):
            a = TAU * (k + 0.5) / 4
            b.merge(_bar((0.36 * math.cos(a), 2.4, 0.36 * math.sin(a)), (0.6 * math.cos(a), 1.35, 0.6 * math.sin(a)),
                         0.02, "rope", 4))
        b.merge(box(1.1, 0.8, 1.1, "crate", center=(0.0, 0.95, 0.0)))
        m.add("body", b)
        asm.add_socket(m, "bubbles", (0.0, 2.5, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.4,
                       kind="effect")
    elif variant == "supply_pod":
        b.merge(S.lathe([(0.0, 0.5), (0.5, 0.55), (0.9, 0.9), (0.95, 2.4), (0.6, 2.95), (0.0, 3.1)], 14,
                        "base_orange", [None, "base_dark", None, "base_white", None],
                        caps=False))
        for k in range(4):
            a = TAU * (k + 0.5) / 4
            c, s = math.cos(a), math.sin(a)
            b.merge(_path([(0.85 * c, 1.2, 0.85 * s), (1.5 * c, 0.6, 1.5 * s), (1.6 * c, 0.05, 1.6 * s)], 0.06,
                          "gunmetal", 5))
            b.merge(cylinder(0.24, 0.18, 0.08, "gunmetal", 10, "y", (1.6 * c, 0.04, 1.6 * s)))
        b.merge(cylinder(0.08, 0.06, 0.14, "lamp_amber", 8, "y", (0.0, 3.16, 0.0)))
        b.merge(box(0.8, 1.0, 0.04, "airlock_door", center=(0.0, 1.6, 0.925)))
        b.merge(_two_crates(rng).transformed(translate(1.7, 0.0, 1.2)))
        m.add("body", b)
    else:  # battery
        b.merge(box(2.4, 0.3, 1.4, "ballast_block", center=(0.0, 0.15, 0.0)))
        for k in range(3):
            x = (k - 1) * 0.76
            b.merge(S.bevel_box(0.66, 1.3, 1.1, 0.08, "base_teal", (x, 0.95, 0.0)))
            b.merge(box(0.4, 0.1, 0.03, "lamp_green" if k else "lamp_amber", center=(x, 1.35, 0.56)))
            b.merge(box(0.44, 0.5, 0.03, "hazard", center=(x, 0.85, 0.555)))
            b.merge(_path([(x, 1.6, 0.2), (x, 1.85, 0.0), (x, 1.6, -0.3)], 0.05, "cable"))
        b.merge(_path([(1.1, 0.8, -0.5), (1.6, 0.5, -0.7), (2.2, 0.06, -0.6), (2.9, 0.05, -0.3)], 0.06, "cable"))
        m.add("body", b)
    return _done(m)


def _two_crates(rng):
    m = Mesh()
    m.merge(box(0.7, 0.6, 0.7, "crate", center=(0.0, 0.3, 0.0)))
    m.merge(box(0.6, 0.5, 0.6, rng.pick(["container_blue", "container_red", "container_green"]),
                center=(0.05, 0.85, 0.05)))
    return m


# --------------------------------------------------------------------------- vents

VENTS = ["black_smoker", "white_smoker", "chimneys", "tubeworms", "seep", "whale_fall"]


def vent_mesh(rng, h=3.0, r=0.8):
    """A knobbly sulphide chimney on its mound, h high."""
    m = Mesh()
    rows = 6
    sides = 10
    rings = []
    lean = (rng.uniform(-0.12, 0.12) * h, rng.uniform(-0.12, 0.12) * h)
    for i in range(rows + 1):
        t = i / rows
        rr = r * (1.0 - 0.62 * t ** 0.6)
        ring_ = []
        for k in range(sides):
            a = TAU * k / sides
            w = rr * rng.uniform(0.82, 1.2)
            ring_.append((lean[0] * t * t + w * math.cos(a), h * t + rng.uniform(-0.04, 0.04) * h * (0 < i < rows),
                          lean[1] * t * t + w * math.sin(a)))
        rings.append(ring_)
    for i, (lo, hi) in enumerate(zip(rings, rings[1:])):
        c = (lean[0] * ((i + 0.5) / rows) ** 2, h * (i + 0.5) / rows, lean[1] * ((i + 0.5) / rows) ** 2)
        for k in range(sides):
            j = (k + 1) % sides
            m.poly([lo[k], lo[j], hi[j]], "vent_chimney", outward=c)
            m.poly([lo[k], hi[j], hi[k]], "vent_chimney", outward=c)
    top = rings[-1]
    inner = [(lean[0] + (x - lean[0]) * 0.6, y - 0.12 * r, lean[1] + (z - lean[1]) * 0.6) for x, y, z in top]
    for k in range(sides):
        j = (k + 1) % sides
        m.poly([top[k], top[j], inner[j], inner[k]], "vent_mat", outward=(lean[0], 0.0, lean[1]))
    m.poly(inner, "char", outward=(lean[0], 0.0, lean[1]))
    m.merge(S.lathe([(r * 2.1, 0.0), (r * 1.5, h * 0.06), (r * 0.8, h * 0.16)], 12, "vent_mat", caps=False))
    return m


def _plume(h, rng, mat="black_smoke"):
    """Smoke going up from y = 0, wider and thinner as it climbs, bending with the current."""
    m = Mesh()
    for k in range(7):
        t = k / 6
        r = 0.16 + 0.42 * t
        m.merge(sphere(r, mat, 5, 8, (t * t * h * 0.35 + rng.uniform(-0.08, 0.08), h * t, rng.uniform(-0.1, 0.1)),
                       (1.0, 1.2, 1.0)))
    return m


def _worms(m, x, z, n, rng, spread=0.6):
    for _ in range(n):
        a, r = rng.uniform(0, TAU), spread * math.sqrt(rng.random())
        px, pz = x + r * math.cos(a), z + r * math.sin(a)
        h = rng.uniform(0.5, 1.5)
        tip = (px + (px - x) * 0.5 + rng.uniform(-0.1, 0.1), h, pz + (pz - z) * 0.5 + rng.uniform(-0.1, 0.1))
        m.merge(_path([(px, 0.0, pz), ((px + tip[0]) / 2 + rng.uniform(-0.05, 0.05), h * 0.5, (pz + tip[2]) / 2),
                       tip], 0.035, "worm_tube", 6))
        m.merge(S.lathe([(0.02, 0.0), (0.075, 0.08), (0.06, 0.24), (0.0, 0.32)], 6, "worm_plume", center=tip,
                        caps=False))


def vent(variant="black_smoker", seed=0):
    rng = _rng("vent", variant, seed)
    m = _model(f"vent_{variant}_{seed}", "nature", variant=variant)
    b = Mesh()
    if variant in ("black_smoker", "white_smoker"):
        h = rng.uniform(2.6, 3.6)
        b.merge(vent_mesh(rng, h, 0.75))
        m.add("body", b)
        for k in range(10):
            a, r = rng.uniform(0, TAU), rng.uniform(1.1, 1.7)
            b.merge(sphere(rng.uniform(0.1, 0.22), "vent_chimney", 4, 7, (r * math.cos(a), 0.06, r * math.sin(a)),
                           (1.1, 0.7, 1.0)))
        _worms(b, 1.3, 0.6, 7, rng, 0.35)
        top = max(p[1] for t in b.tris for p in t[:3] if abs(p[0]) < 1.0)
        plume = _plume(3.0, rng, "black_smoke" if variant == "black_smoker" else "worm_tube")
        rim = [p for t in b.tris for p in t[:3] if p[1] > top - 0.15]
        cx, cz = sum(p[0] for p in rim) / len(rim), sum(p[2] for p in rim) / len(rim)
        m.add("plume", plume, (cx, top, cz), parent="body")
        asm.add_socket(m, "smoke", (cx, top, cz), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.4,
                       kind="effect")
    elif variant == "chimneys":
        for k in range(5):
            a, r = TAU * k / 5 + rng.uniform(-0.3, 0.3), 0.0 if k == 0 else rng.uniform(1.3, 1.9)
            b.merge(vent_mesh(rng, rng.uniform(1.2, 2.2) if k else 4.2, 0.42 if k else 0.7).transformed(
                translate(r * math.cos(a), 0.0, r * math.sin(a))))
        m.add("body", b)
    elif variant == "tubeworms":
        _worms(b, 0.0, 0.0, 34, rng, 1.0)
        for k in range(9):
            a, r = rng.uniform(0, TAU), rng.uniform(0.2, 1.3)
            b.merge(sphere(rng.uniform(0.14, 0.3), rng.pick(["pillow_basalt", "vent_chimney"]), 4, 7,
                           (r * math.cos(a), 0.05, r * math.sin(a)), (1.2, 0.6, 1.0)))
        m.add("body", b)
    elif variant == "seep":
        b.merge(flat_poly([(1.9 * rng.uniform(0.8, 1.1) * math.cos(-TAU * k / 14),
                            1.9 * rng.uniform(0.8, 1.1) * math.sin(-TAU * k / 14)) for k in range(14)],
                          0.03, "vent_mat"))
        for k in range(26):
            a, r = rng.uniform(0, TAU), 1.7 * math.sqrt(rng.random())
            b.merge(sphere(rng.uniform(0.08, 0.16), rng.pick(["shell", "oyster_tray", "barnacle"]), 4, 6,
                           (r * math.cos(a), 0.06, r * math.sin(a)), (1.4, 0.7, 0.9)))
        m.add("body", b)
        for k in range(3):
            asm.add_socket(m, f"bubbles_{k}", (rng.uniform(-1, 1), 0.05, rng.uniform(-1, 1)), (0.0, 1.0, 0.0),
                           (0.0, 0.0, 1.0), part="body", size=0.2, kind="effect")
    else:  # a whale's bones on the silt
        L = 9.0
        for k in range(15):
            z = L / 2 - 2.0 - k * 0.46
            r = 0.2 - 0.008 * k
            b.merge(cylinder(r, r, 0.3, "bone", 8, "z", (0.0, 0.42 - 0.018 * k, z)))
            b.merge(box(0.07, 0.4 - 0.018 * k, 0.16, "bone", center=(0.0, 0.7 - 0.028 * k, z - 0.05)))
            if 1 <= k <= 8:
                h = 1.5 * math.sin(math.pi * (k + 1) / 11)
                for s in (1, -1):
                    if rng.random() < 0.12:
                        continue
                    pts = [(0.1 * s, 0.45, z), (0.75 * s, 0.6 + h * 0.75, z - 0.1), (1.15 * s, 0.5 + h * 0.3, z - 0.15),
                           (1.0 * s, 0.02, z - 0.1)]
                    b.merge(_path(pts, 0.055, "bone", 6))
        b.merge(S.lathe([(0.0, 0.0), (0.55, 0.1), (0.62, 0.7), (0.3, 1.9), (0.0, 2.5)], 10, "bone",
                        caps=False).transformed(
            compose(translate(0.0, 0.42, L / 2 - 1.8), rot_x(math.pi / 2 + 0.06))))
        for s in (1, -1):
            b.merge(_path([(0.55 * s, 0.15, L / 2 - 1.9), (0.85 * s, 0.12, L / 2 - 0.6),
                           (0.12 * s, 0.1, L / 2 + 0.7)], 0.1, "bone", 7))
        for k in range(16):
            b.merge(sphere(rng.uniform(0.06, 0.13), rng.pick(["anemone", "worm_plume", "barnacle"]), 4, 6,
                           (rng.uniform(-1.4, 1.4), 0.05, rng.uniform(-3.4, 3.6)), (1.0, 0.8, 1.0)))
        m.add("body", b)
    return _done(m)


# --------------------------------------------------------------------------- ground and scenes

T = scatter.TILE
GROUND = ["silt", "nodules", "basalt", "vent_field", "sand", "plaza"]


def ground(variant="silt", seed=0):
    rng = _rng("ground", variant, seed)
    mat = {"silt": "abyss_silt", "nodules": "nodule_bed", "basalt": "pillow_basalt", "vent_field": "pillow_basalt",
           "sand": "seabed", "plaza": "abyss_silt"}[variant]
    m = _model(f"undersea_ground_{variant}_{seed}", "tile", variant=variant)
    top = 0.05
    b = Mesh()
    b.merge(box(T, top, T, {"default": "abyss_silt", "top": mat}, center=(0.0, top / 2, 0.0)))
    if variant == "silt":
        for _ in range(rng.randint(2, 5)):
            r = rng.uniform(0.2, 0.7)
            b.merge(sphere(r, "abyss_silt", 4, 9, (rng.uniform(-3, 3), 0.0, rng.uniform(-3, 3)), (1.3, 0.22, 1.0),
                           hemisphere=True))
    elif variant == "nodules":
        for _ in range(34):
            r = rng.uniform(0.06, 0.15)
            b.merge(sphere(r, "char", 4, 6, (rng.uniform(-3.8, 3.8), top + r * 0.3, rng.uniform(-3.8, 3.8)),
                           (1.0, 0.7, 1.0)))
    elif variant in ("basalt", "vent_field"):
        for _ in range(12 if variant == "basalt" else 5):
            r = rng.uniform(0.3, 0.8)
            b.merge(sphere(r, "pillow_basalt", 5, 9, (rng.uniform(-3.1, 3.1), 0.0, rng.uniform(-3.1, 3.1)),
                           (1.2, 0.45, 1.0), hemisphere=True))
        if variant == "vent_field":
            for i in range(4):
                x, z, r = rng.uniform(-2.6, 2.6), rng.uniform(-2.6, 2.6), rng.uniform(0.6, 1.2)
                b.merge(flat_poly([(x + r * rng.uniform(0.7, 1.1) * math.cos(-TAU * k / 10),
                                    z + r * rng.uniform(0.7, 1.1) * math.sin(-TAU * k / 10))
                                   for k in range(10)], top + 0.012 + 0.004 * i, "vent_mat"))
    elif variant == "sand":
        for _ in range(5):
            b.merge(sphere(rng.uniform(0.1, 0.25), "rock", 4, 7, (rng.uniform(-3.6, 3.6), top,
                                                                  rng.uniform(-3.6, 3.6)), (1.2, 0.6, 1.0)))
    else:
        for i in range(3):
            for j in range(3):
                b.merge(box(2.3, 0.06, 2.3, {"default": "gunmetal",
                                             "top": "tread_plate" if (i + j) % 2 else "grate_floor"},
                            center=((i - 1) * 2.45, top + 0.03, (j - 1) * 2.45)))
        for s1 in (1, -1):
            for s2 in (1, -1):
                b.merge(cylinder(0.06, 0.06, 0.3, "lamp_amber", 8, "y", (s1 * 3.85, 0.2, s2 * 3.85)))
    m.add("ground", b)
    m.meta.update(size=T, height=round(b.bounds()[1][1], 2), footprint=T / 2)
    return m


PATCHES = ["base_site", "kelp_farm", "fish_farm", "vent_field", "mining_site"]


def patch(variant="base_site", seed=0, size=48.0, density=1.0):
    """A square of the deep at work, size metres a side (8 m steps): a base with lamps, subs and
    pipes round it; rows of kelp and oysters; net pens; a field of vents; a mine."""
    rng = _rng("patch", variant, seed)
    size = max(T * 3, round(size / T) * T)
    half = size / 2
    extra, keep = [], []
    L = scatter.Layer

    def put(aid, v, x, z, turn=0.0, s=0, r=None, **kw):
        piece = registry.build(aid, v, seed + s, **kw)
        extra.append((piece, (x, z), turn))
        keep.append((x, z, r if r is not None else piece.meta["footprint"] + 0.3))

    weeds = [L("undersea/vent", {"tubeworms": 1.0}, 7.0, 0.3 * density)]
    tiles = {"base_site": ["silt"], "kelp_farm": ["sand"], "fish_farm": ["sand"],
             "vent_field": ["vent_field", "basalt"], "mining_site": ["nodules"]}[variant]

    def tile(i, j, x, z):
        return "undersea/ground", _rng("tile", variant, seed, i, j).pick(tiles)
    if variant == "base_site":
        kind = "colony" if size >= 80 else "research" if size >= 64 else "outpost"
        b = base(kind, seed)
        extra.append((b, (0.0, 0.0), 0.0))
        for inst in b.meta["instances"]:
            keep.append((inst["pos"][0], inst["pos"][2], 5.5))
        for k, (sx, sz) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1))):
            x, z = sx * (half - 3.5), sz * (half - 3.5)
            if all(math.hypot(x - kx, z - kz) > kr + 1.5 for kx, kz, kr in keep):
                v = ("floodlight", "beacon", "sonar", "battery")[k]
                put("undersea/equipment", v, x, z, math.atan2(-x, -z), k)
        for k in range(20):  # a sub or two where there is room
            x, z = rng.uniform(-half + 4, half - 4), rng.uniform(-half + 4, half - 4)
            clear = all(math.hypot(x - kx, z - kz) > kr + 3.0 for kx, kz, kr in keep)
            if clear and sum(1 for e in extra if e[0].meta.get("vehicle")) < 2:
                put("undersea/sub", rng.pick(["crawler", "bubble", "tug", "deep_diver"]), x, z, rng.uniform(0, TAU), k)
        layers = [L("coast/seaweed", {"red_weed": 1.0, "kelp": 1.0}, 4.0, 0.4 * density),
                  L("coast/coral", {"fan": 1.0, "soft": 1.0}, 5.0, 0.4 * density)]
    elif variant == "kelp_farm":
        n = int(size // 8)
        for i in range(n):
            for j in range(n):
                x, z = (i - (n - 1) / 2) * 8.0, (j - (n - 1) / 2) * 8.0
                if i == n // 2:
                    if j == n // 2:
                        put("undersea/sub", "tug", x, z, 0.0, 3)
                    elif j == 0:
                        put("undersea/equipment", "supply_pod", x, z, 0.0, 1)
                    continue
                put("undersea/equipment", "oyster_rack" if j % 3 == 2 else "kelp_rack", x, z, 0.0, i * 7 + j)
        layers = [L("coast/seaweed", {"seagrass": 3.0, "sea_lettuce": 1.0}, 2.4, 0.6 * density)]
    elif variant == "fish_farm":
        n = max(1, int(size // 14))
        for i in range(n):
            for j in range(n):
                put("undersea/equipment", "fish_pen", (i - (n - 1) / 2) * 13.0, (j - (n - 1) / 2) * 13.0, 0.0,
                    i * 3 + j, 5.0)
        put("undersea/equipment", "pipeline", -half + 4.0, half - 1.2, 0.0, 5, 0.0, length=size - 8.0)
        layers = [L("coast/seaweed", {"seagrass": 2.0, "kelp": 1.0}, 3.0, 0.5 * density),
                  L("coast/fish", {"cod": 1.0, "bream": 1.0}, 7.0, 0.25 * density)]
    elif variant == "vent_field":
        put("undersea/equipment", "vent_tap", 0.0, 0.0, 0.0, 0)
        put("undersea/sub", "rov", 5.0, 5.0, -2.2, 1)
        layers = [L("undersea/vent", {"black_smoker": 2.0, "white_smoker": 1.0, "chimneys": 1.5}, 8.0, 0.8 * density),
                  *weeds,
                  L("undersea/vent", {"seep": 1.0}, 9.0, 0.3 * density)]
    else:
        put("undersea/equipment", "drill", -half * 0.45, half * 0.3, 0.0, 0)
        put("undersea/equipment", "drill", -half * 0.45, -half * 0.45, 0.3, 1)
        put("undersea/equipment", "ore_lift", half * 0.35, 0.0, 0.0, 2)
        put("undersea/sub", "crawler", 0.0, half * 0.45, 2.0, 3)
        put("undersea/equipment", "floodlight", 0.0, -half * 0.6, 0.0, 4)
        put("undersea/equipment", "battery", half * 0.6, half * 0.55, math.pi, 5)
        put("undersea/equipment", "lift_bag", half * 0.6, -half * 0.55, 0.0, 6)
        layers = [L("coast/seabed", {"rock": 1.0, "urchin": 0.4}, 5.0, 0.5 * density)]
    m = scatter.scatter(layers, size, seed, keep, (), tile, f"undersea_patch_{variant}_{seed}", LAYOUT, extra)
    m.meta["variant"] = variant
    return m


# --------------------------------------------------------------------------- registration

_HULL = {"hull": Param("any", choices=["any"] + HULLS, doc="hull colour")}
register("undersea", "module", module, MODULES, ("undersea", "structure"), LAYOUT, clips=V.vehicle_clips(module),
         doc="parts of an undersea base on 8 m plots, joined by glass tunnels at their n, e, s and w sockets",
         params=dict(_HULL, doors=Param("any", doc='the sides with a door, such as "ns" (any: the usual ones)'),
                     open_doors=Param("", doc="the doors a tunnel is joined to: no hatch on them"),
                     dark=Param(False, doc="abandoned: lamps out, hull grown over")))
register("undersea", "base", base, list(BASES), ("undersea", "structure", "prefab"), LAYOUT, doc="whole undersea bases",
         params=dict(_HULL, modules=Param(0, 0, 24, "how many modules (0: the usual number)")))
register("undersea", "sub", sub, SUBS, ("undersea", "vehicle", "drivable"), LAYOUT, clips=V.vehicle_clips(sub),
         doc="submersibles, a seabed crawler, a diver's scooter, an rov and a diving bell", params=_HULL)
register("undersea", "equipment", equipment, EQUIPMENT, ("undersea", "prop"), LAYOUT, clips=V.vehicle_clips(equipment),
         doc="lamps, turbines, drills, pipes, farms and gear for the sea floor",
         params={"length": Param(8.0, 4.0, 64.0, "the pipeline's length in metres")})
register("undersea", "vent", vent, VENTS, ("undersea", "nature"), LAYOUT,
         doc="hydrothermal vents, tubeworms, a cold seep, a whale fall")
register("undersea", "ground", ground, GROUND, ("undersea", "tile", "ground"), LAYOUT,
         doc="8 m tiles of the deep sea floor")
register("undersea", "patch", patch, PATCHES, ("undersea", "scatter"), LAYOUT,
         doc="scenes on the sea floor on 8 m tiles",
         params={"size": Param(48.0, 24.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.0, 3.0, "how much grows there")})
