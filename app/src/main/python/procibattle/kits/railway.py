"""Railway kit: track, trains and stations (atlas layout "railway").

Track pieces lie along +z from z = 0 on ballast, rails on standard gauge
(`gauge` changes it), their tops at meta["rail_top"] (0.45 m); every piece
has end_a (z = 0, facing -z) and end_b sockets, and meta["path"] (and on a
switch meta["path_diverge"]): the centreline at rail height, for running
trains along. Curves bend left (+x) or right; a switch's blades throw in
"throw"; a level crossing's booms come down in "close".

Rolling stock stands with its wheels on y = 0 (lift it by rail_top onto a
track), heading +z, with "front" and "rear" coupling sockets at buffer
height: asm.attach(car_a, "rear", car_b, "front") couples a train. Axles
are parts (axle_0, ...) that turn in "roll"; meta has length, axles (their
z), wheel radius and top speed. Steam engines have "smoke" and every
locomotive a "light" socket.

Stations stand beside a track laid along +z through their origin (the
platform edge at x = 1.55); props and buildings face +z. Ground tiles are
8 x 8 m with their tops at y = 0.05. railway/train couples whole trains;
chain() and lay() put track pieces end to end; railway/patch sets out a
station, a yard, a junction or a country line. Standard library only.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, loft, rot_x, rot_y, rot_z, scale, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import meta_size

LAYOUT = "railway"
TAU = 2 * math.pi
GAUGE = 1.435
RAIL_TOP = 0.45
BALLAST_TOP = 0.2
SLEEPER_TOP = 0.34
BUFFER_Y = 1.05            # buffer and coupling height above the rail
SPACING = 4.5              # between the centres of parallel tracks


def _rng(*key):
    return N.rng_for("railway", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- paths

def _line(L, step=4.0):
    n = max(1, math.ceil(L / step))
    return [(0.0, L * k / n, 0.0) for k in range(n + 1)]


def _arc(R, ang, hand=1, step=2.0, x0=0.0, z0=0.0, yaw0=0.0):
    """Points (x, z, heading) round a curve of radius R through ang radians,
    bending to the left (+x, hand 1) or the right (-1); heading 0 is +z."""
    n = max(2, math.ceil(R * ang / step))
    out = []
    for k in range(n + 1):
        t = ang * k / n
        lx, lz = hand * R * (1 - math.cos(t)), R * math.sin(t)
        c, s = math.cos(yaw0), math.sin(yaw0)
        out.append((x0 + lx * c + lz * s, z0 - lx * s + lz * c, yaw0 + hand * t))
    return out


def _left(yaw):
    return math.cos(yaw), -math.sin(yaw)


def _sweep(path, profile, mats, edge_mats=None, caps=(True, True)):
    """A profile [(across, y), ...] (across: metres to the left) carried along the path."""
    rings = []
    for x, z, yaw in path:
        lx, lz = _left(yaw)
        rings.append([(x + u * lx, y, z + u * lz) for u, y in profile])
    return loft(rings, mats, caps=caps, edge_mats=edge_mats)


def _resample(path, step):
    """Points every `step` metres along a path, with their headings."""
    out = [path[0]]
    carry = 0.0
    for (x0, z0, a0), (x1, z1, a1) in zip(path, path[1:]):
        seg = math.hypot(x1 - x0, z1 - z0)
        d = step - carry
        while d <= seg + 1e-9:
            t = d / seg
            out.append((x0 + (x1 - x0) * t, z0 + (z1 - z0) * t, a0 + (a1 - a0) * t))
            d += step
        carry = seg - (d - step)
    return out


def _length(path):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:]))


def track_mesh(path, gauge=GAUGE, sleepers="sleeper", ballast=True, low=0.0, rails=True):
    """Ballast, sleepers and rails along a path. `low` drops the ballast's top
    (for the second road of a switch or crossing, so the beds don't fight)."""
    m = Mesh()
    with uv_density(1.0):
        if ballast:
            top = BALLAST_TOP - low
            prof = [(-1.75 - low, low), (1.75 + low, low), (1.3, top), (-1.3, top)]
            m.merge(_sweep(path, prof, "ballast"))
        for x, z, yaw in _resample(path, 0.65)[:-1] if _length(path) > 0.7 else path[:1]:
            sl = box(gauge + 1.15, 0.14, 0.24, sleepers, center=(0.0, SLEEPER_TOP - 0.07, 0.0))
            m.merge(sl.transformed(translate(x, -low * 0.5, z), rot_y(yaw)))
        if rails:
            for s in (-1, 1):
                u = s * gauge / 2
                prof = [(u + 0.06, SLEEPER_TOP), (u - 0.06, SLEEPER_TOP), (u - 0.035, RAIL_TOP),
                        (u + 0.035, RAIL_TOP)]
                m.merge(_sweep(path, prof, "rail_rust", edge_mats=["rail_rust", "rail_rust", "rail_steel",
                                                                  "rail_rust"]))
    return m


def _path_meta(path, y=RAIL_TOP):
    return [[round(x, 3), y, round(z, 3)] for x, z, _ in path]


def _ends(m, path, names=("end_a", "end_b")):
    (xa, za, ya), (xb, zb, yb) = path[0], path[-1]
    asm.add_socket(m, names[0], (xa, 0.0, za), (-math.sin(ya), 0.0, -math.cos(ya)), (0.0, 1.0, 0.0), "body", 0.5)
    asm.add_socket(m, names[1], (xb, 0.0, zb), (math.sin(yb), 0.0, math.cos(yb)), (0.0, 1.0, 0.0), "body", 0.5)


# --------------------------------------------------------------------------- track

TRACK = ["straight", "curve", "switch", "diamond", "buffer_stop", "level_crossing", "girder_bridge", "viaduct",
         "tunnel_portal"]


def track(variant="straight", seed=0, length=0.0, radius=40.0, angle=22.5, hand="left", gauge=GAUGE,
          concrete=False, bare=False, height=10.0):
    """A piece of track (see the module doc). length: straights, bridges and
    viaducts (0: the piece's own); radius and angle (degrees): curves; hand:
    which way a curve or switch bends; concrete: concrete sleepers; bare:
    buffer stops, crossings, bridges and portals without their own track, to
    go with one of yours (a bare portal is a hole a train can run through);
    height: how tall a viaduct's piers are."""
    rng = _rng("track", variant, seed)
    sl = "concrete_sleeper" if concrete else "sleeper"
    turn = 1 if hand == "left" else -1
    m = _model(f"railway_{variant}_{seed}", "track", rail_top=RAIL_TOP, gauge=gauge)
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "straight":
            L = length or 8.0
            path = _line(L)
            b.merge(track_mesh(path, gauge, sl))
        elif variant == "curve":
            path = _arc(radius, math.radians(angle), turn)
            b.merge(track_mesh(path, gauge, sl))
            m.meta.update(radius=radius, angle=angle, hand=hand)
        elif variant == "switch":
            L = 10.0
            path = _line(L)
            ang = math.radians(10.0)
            R = 30.0
            arc = _arc(R, ang, turn)
            x, z, yaw = arc[-1]
            tail = (L - z) / math.cos(yaw)
            div = arc + [(x + math.sin(yaw) * tail, z + math.cos(yaw) * tail, yaw)]
            b.merge(track_mesh(path, gauge, sl))
            b.merge(track_mesh(_resample(div, 1.0), gauge, sl, low=0.01))
            # the switch blades: short rails by the heel that throw across
            blades = Mesh()
            for s in (-1, 1):
                blades.merge(box(0.06, 0.1, 3.2, "rail_steel", center=(s * (gauge / 2 - 0.05), 0.0, 1.6)))
            m.add("blades", blades, offset=(0.0, RAIL_TOP - 0.05, 0.4), parent="body")
            H.joint(m, "blades", "y", -turn * 0.02, turn * 0.02)
            b.merge(box(0.5, 0.6, 0.4, "paint_white", center=(-turn * 2.4, 0.3, 1.0)))     # the point lever
            b.merge(N.limb([(-turn * 2.4, 0.6, 1.0), (-turn * 2.2, 1.3, 1.2)], [0.03, 0.03], "paint_black", 4))
            ex, ez, eyaw = div[-1]
            asm.add_socket(m, "end_c", (ex, 0.0, ez), (math.sin(eyaw), 0.0, math.cos(eyaw)), (0.0, 1.0, 0.0),
                           "body", 0.5)
            m.meta["path_diverge"] = _path_meta(_resample(div, 1.0))
            m.meta["hand"] = hand
        elif variant == "diamond":
            L = 10.0
            path = _line(L)
            b.merge(track_mesh(path, gauge, sl))
            cross = [(-L / 2, L / 2, math.pi / 2), (L / 2, L / 2, math.pi / 2)]
            b.merge(track_mesh(_resample(cross, 2.0), gauge, sl, low=0.01))
            asm.add_socket(m, "end_c", (-L / 2, 0.0, L / 2), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.5)
            asm.add_socket(m, "end_d", (L / 2, 0.0, L / 2), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.5)
            m.meta["path_cross"] = _path_meta(_resample(cross, 1.0))
        elif variant == "buffer_stop":
            L = 6.0
            path = _line(L)
            if not bare:
                b.merge(track_mesh(path, gauge, sl))
            z = L - 0.6
            for s in (-1, 1):                                         # rails bent up into a frame
                b.merge(N.limb([(s * gauge / 2, RAIL_TOP, z - 1.6), (s * gauge / 2, 1.2, z - 0.2),
                                (s * gauge / 2, 1.3, z)], [0.05, 0.05, 0.05], "rail_rust", 4))
                b.merge(box(0.12, 1.3, 0.12, "rail_rust", center=(s * gauge / 2, 0.65 + 0.2, z)))
                b.merge(cylinder(0.12, 0.12, 0.35, "gunmetal", 8, "z", (s * 0.87, BUFFER_Y + RAIL_TOP, z - 0.4)))
                b.merge(cylinder(0.22, 0.22, 0.05, "metal", 10, "z", (s * 0.87, BUFFER_Y + RAIL_TOP, z - 0.6)))
            b.merge(box(2.6, 0.4, 0.3, "paint_red", center=(0.0, BUFFER_Y + RAIL_TOP, z - 0.15)))
            b.merge(box(2.2, 0.12, 0.3, "crossing_boom", center=(0.0, BUFFER_Y + RAIL_TOP + 0.26, z - 0.15)))
            b.merge(cylinder(0.08, 0.08, 0.15, "lamp_red", 8, "z", (0.0, BUFFER_Y + RAIL_TOP + 0.5, z - 0.3)))
            b.merge(box(0.12, 0.3, 0.12, "paint_black", center=(0.0, BUFFER_Y + RAIL_TOP + 0.4, z - 0.2)))
            asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.5)
            asm.box_collider(m, "body", (-1.4, 0.0, z - 0.7), (1.4, 2.0, z + 0.1))
        elif variant == "level_crossing":
            L, road = 10.0, 6.0
            path = _line(L)
            if not bare:
                b.merge(track_mesh(path, gauge, sl))
            z0, z1 = L / 2 - road / 2, L / 2 + road / 2
            # the road deck between and beside the rails, flush with them
            for x0, x1 in ((-5.0, -gauge / 2 - 0.08), (-gauge / 2 + 0.08, gauge / 2 - 0.08), (gauge / 2 + 0.08, 5.0)):
                b.merge(box(x1 - x0, RAIL_TOP - 0.01, road, {"default": "concrete", "top": "asphalt"},
                            center=((x0 + x1) / 2, (RAIL_TOP - 0.01) / 2, L / 2)))
            for z in (z0 + 0.15, z1 - 0.15):
                b.merge(box(10.0, 0.005, 0.12, "road_white", center=(0.0, RAIL_TOP - 0.005, z)))
            for k, s in enumerate((-1, 1)):                          # a boom each side of the line
                px, pz = s * 3.6, (z0 - 0.5) if s < 0 else (z1 + 0.5)
                b.merge(cylinder(0.12, 0.14, 1.2, "paint_white", 8, "y", (px, 0.6, pz)))
                b.merge(box(0.3, 0.5, 0.4, "paint_black", center=(px, 1.0, pz)))
                boom = box(0.12, 0.14, road + 0.4, "crossing_boom", center=(0.0, 0.0, -s * (road + 0.4) / 2))
                boom.merge(box(0.3, 0.3, 0.6, "paint_black", center=(0.0, 0.0, s * 0.4)))    # the counterweight
                name = f"boom_{k}"
                m.add(name, boom, offset=(px, 1.1, pz), rot=(s * 1.45, 0.0, 0.0), parent="body")
                H.joint(m, name, "x", 0.0, -s * 1.45)
                # warning lights and a crossbuck on a post
                lx, lz = s * 4.6, pz
                b.merge(cylinder(0.06, 0.06, 3.0, "paint_white", 6, "y", (lx, 1.5, lz)))
                b.merge(box(0.9, 0.3, 0.06, "paint_black", center=(lx, 2.3, lz)))
                for d in (-1, 1):
                    b.merge(cylinder(0.12, 0.12, 0.1, "lamp_red", 8, "z", (lx + d * 0.3, 2.3, lz - s * 0.06)))
                for a in (0.6, -0.6):
                    b.merge(box(1.3, 0.22, 0.04, "crossbuck", center=(lx, 2.9, lz - s * 0.05)).transformed(
                        translate(lx, 2.9, 0.0), rot_z(a), translate(-lx, -2.9, 0.0)))
            asm.add_socket(m, "road_a", (-5.0, 0.0, L / 2), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.5)
            asm.add_socket(m, "road_b", (5.0, 0.0, L / 2), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.5)
            m.meta["road"] = [z0, z1]
        elif variant == "girder_bridge":
            L = length or 20.0
            path = _line(L)
            depth = 6.0
            if not bare:
                b.merge(track_mesh(path, gauge, sl, ballast=False))
            b.merge(box(3.4, 0.25, L, "girder", center=(0.0, 0.08, L / 2)))                # the deck
            for s in (-1, 1):
                x = s * 2.4
                b.merge(box(0.4, 0.8, L, "girder", center=(x, -0.1, L / 2)))               # bottom chord
                b.merge(box(0.4, 0.4, L - 3.0, "girder", center=(x, 5.0, L / 2)))          # top chord
                n = max(3, round(L / 3.0))
                for k in range(n + 1):
                    z = 1.5 + (L - 3.0) * k / n
                    b.merge(box(0.3, 5.0, 0.3, "girder", center=(x, 2.5, z)))
                    if k < n:
                        z2 = 1.5 + (L - 3.0) * (k + 1) / n
                        a, c = ((z, 0.3), (z2, 4.9)) if k % 2 == 0 else ((z, 4.9), (z2, 0.3))
                        b.merge(N.limb([(x, a[1], a[0]), (x, c[1], c[0])], [0.1, 0.1], "girder", 4))
                b.merge(N.limb([(x, 0.3, 0.1), (x, 5.0, 1.5)], [0.15, 0.15], "girder", 4))     # the end rakers
                b.merge(N.limb([(x, 0.3, L - 0.1), (x, 5.0, L - 1.5)], [0.15, 0.15], "girder", 4))
            for k in range(max(2, round(L / 4.0)) + 1):               # top bracing
                z = 1.5 + (L - 3.0) * k / max(2, round(L / 4.0))
                b.merge(box(4.8, 0.2, 0.2, "girder", center=(0.0, 5.1, z)))
            for z in (-0.8, L + 0.8):                                 # stone abutments, down into the gap
                b.merge(box(6.0, depth, 1.6, "ashlar", center=(0.0, -0.5 - depth / 2, z)))
            m.meta["below"] = depth + 0.5
            m.meta["length"] = L
        elif variant == "viaduct":
            L = length or 30.0
            spans = max(1, round(L / 10.0))
            sp = L / spans
            path = _line(L)
            if not bare:
                b.merge(track_mesh(path, gauge, sl))
            b.merge(box(5.0, 1.0, L, {"default": "ashlar", "top": "ballast"}, center=(0.0, -0.5, L / 2)))
            for s in (-1, 1):                                         # parapets
                b.merge(box(0.4, 1.0, L, "ashlar", center=(s * 2.3, 0.5, L / 2)))
            r = sp / 2 - 0.9
            for k in range(spans + 1):                                # piers
                z = sp * k
                b.merge(box(4.6, height, 1.8, "brick", center=(0.0, -1.0 - height / 2, z)))
            for k in range(spans):                                    # the arches: rings of voussoirs and spandrels
                zc = sp * (k + 0.5)
                yc = -1.0 - height * 0.35
                n = 10
                for j in range(n):
                    a0, a1 = math.pi * j / n, math.pi * (j + 1) / n
                    am = (a0 + a1) / 2
                    p = (zc - math.cos(am) * (r + 0.25), yc + math.sin(am) * (r + 0.25))
                    seg = box(4.6, 0.5, math.pi * r / n + 0.06, "ashlar", center=(0.0, 0.0, 0.0))
                    b.merge(seg.transformed(translate(0.0, p[1], p[0]), rot_x(am - math.pi / 2)))
                    top = -1.0
                    bottom = yc + math.sin(am) * (r + 0.5)
                    if top - bottom > 0.05:
                        b.merge(box(4.6, top - bottom, math.pi * r / n + 0.06, "brick",
                                    center=(0.0, (top + bottom) / 2, p[0])))
            m.meta["below"] = height + 1.0
            m.meta["length"] = L
        elif variant == "tunnel_portal":
            L, face = 8.0, 6.0
            path = _line(face + 0.4)
            if not bare:
                b.merge(track_mesh(path, gauge, sl))
            w, h, ow, oh = 14.0, 8.0, 5.4, 5.6
            # the face round an arched opening
            b.merge(box((w - ow) / 2, h, 1.2, "ashlar", center=(-(w + ow) / 4, h / 2, face + 0.6)))
            b.merge(box((w - ow) / 2, h, 1.2, "ashlar", center=((w + ow) / 4, h / 2, face + 0.6)))
            spring = oh - ow / 2
            n = 9
            for j in range(n):
                a0, a1 = math.pi * j / n, math.pi * (j + 1) / n
                am = (a0 + a1) / 2
                x = -math.cos(am) * ow / 2
                y = spring + math.sin(am) * ow / 2
                b.merge(box(math.pi * ow / 2 / n + 0.05, h - y, 1.2, "ashlar", center=(x, (h + y) / 2, face + 0.6)))
                b.merge(box(math.pi * ow / 2 / n + 0.05, 0.4, 1.3, "brick", center=(0.0, 0.0, 0.0)).transformed(
                    translate(x, y + 0.15, face + 0.6), rot_z(math.pi / 2 - am)))
            b.merge(box(w + 0.6, 0.5, 1.5, "ashlar", center=(0.0, h + 0.25, face + 0.6)))   # the coping
            if not bare:
                b.merge(box(ow, oh, 0.1, "tunnel_dark", center=(0.0, oh / 2, face + 1.4)))  # the dark inside
            for s in (-1, 1):                                         # wing walls stepping down
                for k in range(3):
                    hh = h * (1 - 0.28 * (k + 1))
                    b.merge(box(1.0, hh, 1.0, "ashlar", center=(s * (w / 2 + 0.5 + k), hh / 2, face + 0.2 - k * 0.6)))
            hill = sphere(9.0, "grass", 4, 10, (0.0, 0.0, face + 9.0), (1.0, 0.95, 0.8), hemisphere=True)
            if not bare:
                b.merge(hill)
            for _ in range(rng.randrange(3, 6)):
                b.merge(N.tuft(rng, 8, 0.4, 0.4, "leaves", 0.04, 0.4,
                               c=(rng.uniform(-6, 6), face + rng.uniform(4, 12))))
            asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.5)
            asm.add_socket(m, "end_b", (0.0, 0.0, face + 0.4), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.5)
            m.meta["length"] = face + 0.4
            asm.box_collider(m, "body", (-w / 2 - 3, 0.0, face), (-ow / 2, h, face + 1.2))
            asm.box_collider(m, "body", (ow / 2, 0.0, face), (w / 2 + 3, h, face + 1.2))
        else:
            raise ValueError(variant)
    if variant not in ("buffer_stop", "tunnel_portal"):
        if "end_a" not in asm.sockets(m):
            _ends(m, path)
    m.meta["path"] = _path_meta(_resample(path, 1.0))
    m.meta.setdefault("length", round(_length(path), 3))
    meta_size(m)
    m.meta["walkable"] = True
    return m


def track_clips(variant, seed=0, **params):
    if variant == "switch":
        return asm.joint_clips(lambda: track(variant, seed, **params), 8, 6, "throw")
    if variant == "level_crossing":
        return asm.joint_clips(lambda: track(variant, seed, **params), 10, 6, "close")
    return H.idle(lambda: track(variant, seed, **params))


# --------------------------------------------------------------------------- rolling stock

def _wheelset(m, k, z, r, gauge=GAUGE, paint="iron", crank=False):
    """axle_k: two wheels on an axle at z, turning about x in "roll"."""
    a = Mesh()
    a.merge(cylinder(0.07, 0.07, gauge + 0.2, "gunmetal", 6, "x"))
    for s in (-1, 1):
        x = s * gauge / 2
        a.merge(cylinder(r, r, 0.12, "iron", 14, "x", (x, 0.0, 0.0), cap_mats=(paint, paint)))
        a.merge(cylinder(r * 1.07, r * 1.07, 0.03, "iron", 14, "x", (x - s * 0.07, 0.0, 0.0)))   # the flange
        a.merge(cylinder(r * 0.25, r * 0.25, 0.04, "gunmetal", 8, "x", (x + s * 0.08, 0.0, 0.0)))  # the hub
        if crank:                                                     # a counterweight and crank pin show it turn
            a.merge(box(0.04, r * 0.5, r * 0.6, "loco_black", center=(x + s * 0.07, -r * 0.55, 0.0)))
            a.merge(cylinder(0.06, 0.06, 0.12, "steel", 6, "x", (x + s * 0.12, r * 0.55, 0.0)))
    name = f"axle_{k}"
    m.add(name, a, offset=(0.0, r, z), parent="body")
    H.joint(m, name, "x", 0.0, TAU, spin=TAU)
    m.meta.setdefault("axles", []).append(round(z, 3))
    m.meta.setdefault("wheel_radii", []).append(r)
    return k + 1


def _bogie(b, m, k, z, r=0.46, wb=2.4, axles=2, gauge=GAUGE):
    """A bogie under the body at z: a side frame each side, a bolster, its wheelsets."""
    span = wb * (axles - 1)
    for s in (-1, 1):
        b.merge(box(0.12, 0.4, span + 1.0, "gunmetal", center=(s * (gauge / 2 + 0.2), r + 0.05, z)))
        for j in range(axles):                                        # axle boxes and springs
            zz = z - span / 2 + wb * j
            b.merge(box(0.22, 0.3, 0.35, "loco_black", center=(s * (gauge / 2 + 0.24), r, zz)))
    b.merge(box(gauge + 0.4, 0.25, 0.5, "gunmetal", center=(0.0, r + 0.3, z)))
    for j in range(axles):
        k = _wheelset(m, k, z - span / 2 + wb * j, r, gauge)
    return k


def _couplers(b, m, z_front, z_back, beam="paint_red", y=BUFFER_Y, hazard=False):
    """Buffer beams, buffers and couplings at both ends; front and rear sockets on the buffer faces."""
    for z, s in ((z_front, 1), (z_back, -1)):
        b.merge(box(2.7, 0.45, 0.18, "hazard" if hazard else beam, center=(0.0, y, z)))
        for x in (-0.87, 0.87):
            b.merge(cylinder(0.11, 0.11, 0.4, "gunmetal", 8, "z", (x, y, z + s * 0.25)))
            b.merge(cylinder(0.2, 0.2, 0.05, "metal", 10, "z", (x, y, z + s * 0.45)))
        b.merge(box(0.08, 0.08, 0.35, "iron", center=(0.0, y - 0.05, z + s * 0.25)))
        b.merge(torus_link(z + s * 0.42, y - 0.12))
    zf, zb = z_front + 0.475, z_back - 0.475
    asm.add_socket(m, "front", (0.0, y, zf), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.4, kind="coupling")
    asm.add_socket(m, "rear", (0.0, y, zb), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.4, kind="coupling")
    m.meta["length"] = round(zf - zb, 3)
    return zf, zb


def torus_link(z, y):
    """A coupling link hanging from the hook."""
    link = Mesh()
    link.merge(box(0.04, 0.2, 0.04, "iron", center=(-0.08, y, z)))
    link.merge(box(0.04, 0.2, 0.04, "iron", center=(0.08, y, z)))
    link.merge(box(0.2, 0.04, 0.04, "iron", center=(0.0, y - 0.1, z)))
    return link


def _shell(L, W, y0, y1, rise, side, roof, end=None, upper=None, waist=None, under="gunmetal", z=0.0, arc=6):
    """A carriage body: straight sides (in two colours split at `waist`), an arched roof, flat ends."""
    pts, mats = [(-W / 2, y0), (W / 2, y0)], [under]
    if waist:
        pts.append((W / 2, waist))
        mats.append(side)
    pts.append((W / 2, y1))
    mats.append(upper or side if waist else side)
    for k in range(1, arc):
        a = math.pi * k / arc
        pts.append((W / 2 * math.cos(a), y1 + rise * math.sin(a)))
        mats.append(roof)
    pts.append((-W / 2, y1))
    mats.append(roof)
    if waist:
        pts.append((-W / 2, waist))
        mats.append(upper or side)
    mats.append(side)
    rings = [[(x, y, z - L / 2) for x, y in pts], [(x, y, z + L / 2) for x, y in pts]]
    end = end or side
    return loft(rings, side, edge_mats=mats, cap_mats=(end, end))


def _windows(b, L, W, y0, y1, n, w, mat="train_window", margin=1.2, z=0.0, ends=True):
    """n windows along each side between y0 and y1 (and one each end when asked)."""
    for k in range(n):
        zz = z - L / 2 + margin + (L - 2 * margin) * (k + 0.5) / n
        for s in (-1, 1):
            b.merge(box(0.03, y1 - y0, w, mat, center=(s * (W / 2 + 0.01), (y0 + y1) / 2, zz)))
    if ends:
        for s in (-1, 1):
            for x in (-0.55, 0.55):
                b.merge(box(0.7, y1 - y0, 0.03, mat, center=(x, (y0 + y1) / 2, z + s * (L / 2 + 0.01))))


def _rolling(name, kind, **meta):
    m = _model(name, kind, rail_top=RAIL_TOP, **meta)
    m.add("body", Mesh())
    return m, m.parts["body"].mesh


def _done(m, b, w=1.4):
    meta_size(m)
    lo, hi = b.bounds()
    asm.box_collider(m, "body", (-w, 0.0, lo[2]), (w, hi[1], hi[2]))
    return m


LOCOS = ["steam_tank", "steam_express", "tender", "diesel_shunter", "diesel_mainline", "electric", "handcar"]
STEAM_LIVERIES = ["loco_green", "loco_red", "loco_maroon", "loco_black", "loco_blue"]


def loco(variant="steam_tank", seed=0, livery="auto"):
    """Locomotives (see the module doc). livery: a colour from the atlas, or auto."""
    rng = _rng("loco", variant, seed)
    m, b = _rolling(f"railway_{variant}_{seed}", "vehicle")
    k = 0
    with uv_density(1.0):
        if variant in ("steam_tank", "steam_express", "tender"):
            paint = livery if livery != "auto" else rng.pick(STEAM_LIVERIES)
            lag = "boiler_lagging" if paint == "loco_green" else paint
            m.meta["livery"] = paint
        if variant == "steam_tank":
            b.merge(box(1.2, 0.5, 8.4, "loco_black", center=(0.0, 0.9, 0.0)))
            b.merge(box(2.6, 0.08, 8.6, {"default": "loco_black", "top": "gunmetal"}, center=(0.0, 1.3, 0.0)))
            for z in (-1.6, 0.1, 1.8):
                k = _wheelset(m, k, z, 0.7, paint=paint, crank=True)
            for s in (-1, 1):
                b.merge(box(0.08, 0.12, 3.7, "steel", center=(s * (GAUGE / 2 + 0.2), 0.7, 0.1)))     # coupling rods
                b.merge(cylinder(0.32, 0.32, 1.0, paint, 10, "z", (s * 1.05, 0.95, 3.3)))           # cylinders
            b.merge(cylinder(0.72, 0.72, 4.4, lag, 14, "z", (0.0, 2.05, 0.9)))
            b.merge(cylinder(0.76, 0.76, 0.9, "smokebox", 14, "z", (0.0, 2.05, 3.55)))
            b.merge(cylinder(0.6, 0.6, 0.06, "smokebox", 14, "z", (0.0, 2.05, 4.02)))
            b.merge(box(1.2, 0.6, 0.9, "smokebox", center=(0.0, 1.55, 3.55)))
            b.merge(cylinder(0.2, 0.25, 0.7, "smokebox", 10, "y", (0.0, 3.05, 3.6)))
            b.merge(cylinder(0.28, 0.28, 0.08, "smokebox", 10, "y", (0.0, 3.42, 3.6)))
            b.merge(cylinder(0.28, 0.28, 0.35, "brass", 10, "y", (0.0, 2.85, 1.6)))
            b.merge(sphere(0.28, "brass", 3, 10, (0.0, 3.02, 1.6), hemisphere=True))
            b.merge(cylinder(0.1, 0.08, 0.3, "brass", 8, "y", (0.0, 2.85, -0.8)))
            for s in (-1, 1):                                         # side tanks
                b.merge(box(0.7, 1.3, 3.8, paint, center=(s * 1.0, 1.95, 0.9)))
            b.merge(box(2.6, 1.9, 2.0, paint, center=(0.0, 2.25, -2.3)))                     # the cab
            b.merge(box(2.8, 0.12, 2.4, "loco_black", center=(0.0, 3.26, -2.3)))
            for s in (-1, 1):
                b.merge(box(0.02, 0.8, 0.8, "char", center=(s * 1.31, 2.7, -2.1)))
                b.merge(cylinder(0.2, 0.2, 0.03, "glass", 10, "z", (s * 0.65, 2.75, -1.29)))
            b.merge(box(2.6, 1.5, 1.0, paint, center=(0.0, 2.05, -3.8)))                      # the bunker
            b.merge(sphere(0.6, "coal", 3, 8, (0.0, 2.8, -3.8), (1.6, 0.5, 0.8), hemisphere=True))
            _couplers(b, m, 4.3, -4.3)
            b.merge(cylinder(0.1, 0.1, 0.12, "lamp_white", 8, "z", (0.0, 1.45, 4.35)))
            asm.add_socket(m, "smoke", (0.0, 3.46, 3.6), (0.0, 1.0, 0.0), part="body", kind="smoke")
            asm.add_socket(m, "light", (0.0, 1.45, 4.45), (0.0, 0.0, 1.0), part="body", kind="light")
            m.meta.update(top_speed=20.0, power="steam")
        elif variant == "steam_express":
            b.merge(box(1.2, 0.5, 12.0, "loco_black", center=(0.0, 1.0, 0.3)))
            for z in (5.4, 4.3):
                k = _wheelset(m, k, z, 0.45)
            for z in (2.5, 0.5, -1.5):
                k = _wheelset(m, k, z, 0.95, paint=paint, crank=True)
            k = _wheelset(m, k, -3.7, 0.55)
            b.merge(box(2.8, 0.08, 11.6, {"default": "loco_black", "top": "gunmetal"}, center=(0.0, 1.98, -0.1)))
            for s in (-1, 1):
                b.merge(box(0.05, 0.35, 11.4, paint, center=(s * 1.42, 1.8, -0.1)))               # valances
                b.merge(box(0.08, 0.14, 4.1, "steel", center=(s * (GAUGE / 2 + 0.2), 0.95, 0.5)))
                b.merge(cylinder(0.4, 0.4, 1.3, paint, 10, "z", (s * 1.15, 1.15, 4.4)))
                b.merge(box(0.05, 1.6, 1.3, paint, center=(s * 1.38, 2.9, 4.6)))                  # smoke deflectors
            b.merge(cylinder(0.92, 0.84, 7.0, lag, 16, "z", (0.0, 2.95, 0.9)))
            b.merge(box(1.7, 1.0, 1.6, paint, center=(0.0, 2.45, -1.9)))                       # the firebox
            b.merge(cylinder(0.88, 0.88, 1.0, "smokebox", 16, "z", (0.0, 2.95, 4.9)))
            b.merge(cylinder(0.7, 0.7, 0.06, "smokebox", 16, "z", (0.0, 2.95, 5.42)))
            b.merge(cylinder(0.26, 0.3, 0.45, "smokebox", 10, "y", (0.0, 3.95, 4.9)))
            b.merge(cylinder(0.3, 0.3, 0.3, "brass", 10, "y", (0.0, 3.85, 1.8)))
            b.merge(sphere(0.3, "brass", 3, 10, (0.0, 4.0, 1.8), hemisphere=True))
            b.merge(box(2.8, 2.2, 2.2, paint, center=(0.0, 3.05, -3.7)))                       # the cab
            b.merge(box(3.0, 0.12, 2.6, "loco_black", center=(0.0, 4.2, -3.7)))
            for s in (-1, 1):
                b.merge(box(0.02, 0.9, 1.0, "char", center=(s * 1.41, 3.4, -3.5)))
                b.merge(cylinder(0.22, 0.22, 0.03, "glass", 10, "z", (s * 0.8, 3.7, -2.59)))
            _couplers(b, m, 5.8, -4.9)
            for x in (-0.8, 0.0, 0.8):
                b.merge(cylinder(0.1, 0.1, 0.12, "lamp_white", 8, "z", (x, 2.15 if x else 4.0, 5.86)))
            asm.add_socket(m, "smoke", (0.0, 4.18, 4.9), (0.0, 1.0, 0.0), part="body", kind="smoke")
            asm.add_socket(m, "light", (0.0, 2.15, 6.0), (0.0, 0.0, 1.0), part="body", kind="light")
            m.meta.update(top_speed=45.0, power="steam", tender=True)
        elif variant == "tender":
            b.merge(box(1.4, 0.5, 7.2, "loco_black", center=(0.0, 1.0, 0.0)))
            for z in (-2.3, 0.0, 2.3):
                k = _wheelset(m, k, z, 0.55)
            b.merge(box(2.8, 2.3, 7.0, paint, center=(0.0, 2.45, 0.0)))
            for s in (-1, 1):
                b.merge(box(0.06, 0.1, 7.0, "loco_black", center=(s * 1.42, 3.5, 0.0)))
            b.merge(sphere(1.0, "coal", 3, 8, (0.0, 3.55, 1.6), (1.25, 0.45, 1.8), hemisphere=True))
            b.merge(cylinder(0.3, 0.3, 0.25, "gunmetal", 8, "y", (0.0, 3.7, -2.4)))           # the water filler
            _couplers(b, m, 3.7, -3.7)
            m.meta.update(top_speed=45.0, power=None)
        elif variant == "diesel_shunter":
            paint = livery if livery != "auto" else rng.pick(["diesel_yellow", "loco_green", "diesel_blue",
                                                              "diesel_red"])
            m.meta["livery"] = paint
            b.merge(box(1.3, 0.5, 8.6, "loco_black", center=(0.0, 0.9, 0.0)))
            b.merge(box(2.7, 0.08, 9.0, {"default": "loco_black", "top": "gunmetal"}, center=(0.0, 1.3, 0.0)))
            for z in (-1.8, 0.0, 1.8):
                k = _wheelset(m, k, z, 0.6, crank=True)
            for s in (-1, 1):
                b.merge(box(0.08, 0.12, 3.8, "steel", center=(s * (GAUGE / 2 + 0.2), 0.6, 0.0)))
            b.merge(box(2.7, 2.6, 2.4, paint, center=(0.0, 2.6, -2.9)))                      # the cab
            b.merge(box(2.9, 0.12, 2.6, "gunmetal", center=(0.0, 3.95, -2.9)))
            _windows(b, 2.4, 2.7, 2.6, 3.5, 1, 1.4, z=-2.9, margin=0.2)
            b.merge(box(2.0, 1.9, 5.6, paint, center=(0.0, 2.25, 1.6)))                      # the long hood
            for s in (-1, 1):
                for j in range(3):
                    b.merge(box(0.03, 1.0, 1.1, "grille", center=(s * 1.01, 2.3, 0.2 + j * 1.5)))
            b.merge(box(1.5, 1.2, 0.03, "grille", center=(0.0, 2.3, 4.41)))
            b.merge(cylinder(0.12, 0.12, 0.5, "gunmetal", 8, "y", (0.0, 3.45, 0.8)))          # exhaust
            _couplers(b, m, 4.5, -4.5, hazard=True)
            for z, s in ((4.55, 1), (-4.55, -1)):
                b.merge(cylinder(0.12, 0.12, 0.1, "lamp_white", 8, "z", (0.0, 1.6, z)))
            asm.add_socket(m, "light", (0.0, 1.6, 4.65), (0.0, 0.0, 1.0), part="body", kind="light")
            m.meta.update(top_speed=12.0, power="diesel")
        elif variant in ("diesel_mainline", "electric"):
            elec = variant == "electric"
            if elec:
                side, upper = rng.pick([("electric_red", "electric_white"), ("loco_blue", "electric_white"),
                                        ("electric_white", "electric_red")])
            else:
                side = livery if livery != "auto" else rng.pick(["diesel_blue", "diesel_red", "loco_green",
                                                                 "diesel_yellow"])
                upper = side
            m.meta["livery"] = side
            L = 17.0 if elec else 18.0
            b.merge(box(2.7, 0.5, L, "gunmetal", center=(0.0, 1.2, 0.0)))
            b.merge(_shell(L, 2.85, 1.45, 3.5, 0.4, side, "gunmetal" if not elec else upper, upper=upper,
                           waist=2.6 if elec else None))
            for s in (-1, 1):                                         # cab ends: a yellow nose and windscreens
                zc = s * (L / 2 + 0.015)
                b.merge(box(2.6, 1.05, 0.03, "paint_yellow", center=(0.0, 2.0, zc)))
                for x in (-0.65, 0.65):
                    b.merge(box(1.0, 0.6, 0.04, "train_window", center=(x, 3.05, zc)))
                for x in (-1.0, 1.0):
                    b.merge(cylinder(0.1, 0.1, 0.06, "lamp_white" if s > 0 else "lamp_red", 8, "z",
                                     (x, 1.8, s * (L / 2 + 0.04))))
                for sx in (-1, 1):
                    b.merge(box(0.03, 0.6, 0.8, "train_window", center=(sx * 1.435, 3.05, s * (L / 2 - 1.0))))
                    b.merge(box(0.03, 1.8, 0.7, "door", center=(sx * 1.435, 2.4, s * (L / 2 - 2.0))))
            for sx in (-1, 1):
                for j in range(4 if not elec else 2):
                    b.merge(box(0.03, 0.9, 1.6, "grille" if not elec else "louvre",
                                center=(sx * 1.435, 2.9, -L / 2 + 4.0 + j * (L - 8.0) / 3)))
            if not elec:
                b.merge(box(2.0, 0.6, 5.0, "gunmetal", center=(0.0, 0.85, 0.0)))               # fuel tank
                b.merge(box(0.6, 0.15, 0.9, "grille", center=(0.0, 3.92, -3.0)))
            k = _bogie(b, m, k, L / 2 - 3.2, 0.55, 1.7, 3)
            k = _bogie(b, m, k, -L / 2 + 3.2, 0.55, 1.7, 3)
            _couplers(b, m, L / 2 + 0.1, -L / 2 - 0.1, beam="gunmetal")
            if elec:
                b.merge(box(1.2, 0.3, 3.0, "gunmetal", center=(0.0, 4.0, 0.0)))               # roof gear
                pan = Mesh()
                for s in (-1, 1):
                    pan.merge(N.limb([(s * 0.45, 0.0, 0.0), (s * 0.4, 0.9, -1.1), (s * 0.35, 1.7, 0.0)],
                                     [0.04, 0.03, 0.03], "gunmetal", 4))
                pan.merge(box(1.6, 0.06, 0.1, "copper", center=(0.0, 1.72, 0.0)))
                for zz in (-0.4, 0.4):
                    pan.merge(cylinder(0.08, 0.08, 0.2, "white_paint", 6, "y", (0.0, -0.1, zz)))
                m.add("pantograph", pan, offset=(0.0, 4.05, L / 4), parent="body")
                H.joint(m, "pantograph", "x", 0.0, 0.8)
            asm.add_socket(m, "light", (0.0, 1.8, L / 2 + 0.2), (0.0, 0.0, 1.0), part="body", kind="light")
            m.meta.update(top_speed=55.0 if elec else 40.0, power="electric" if elec else "diesel")
        elif variant == "handcar":
            k = _wheelset(m, k, 0.8, 0.3)
            k = _wheelset(m, k, -0.8, 0.3)
            b.merge(box(1.9, 0.12, 2.6, "planks", center=(0.0, 0.66, 0.0)))
            b.merge(box(0.5, 0.9, 0.5, "iron", center=(0.0, 1.17, 0.0)))
            b.merge(box(1.4, 0.06, 0.06, "iron", center=(0.0, 1.62, 0.0)))
            lever = Mesh()
            lever.merge(box(0.08, 0.08, 2.2, "dark_wood", center=(0.0, 0.0, 0.0)))
            for z in (-1.1, 1.1):
                lever.merge(cylinder(0.04, 0.04, 1.1, "dark_wood", 5, "x", (0.0, 0.0, z)))
            m.add("lever", lever, offset=(0.0, 1.7, 0.0), parent="body")
            H.joint(m, "lever", "x", -0.3, 0.3)
            _couplers(b, m, 1.3, -1.3, beam="dark_wood", y=0.66)
            m.meta.update(top_speed=6.0, power="hand", seat=[0.0, 0.72, 0.6])
        else:
            raise ValueError(variant)
    return _done(m, b)


CARS = ["coach", "carriage", "boxcar", "open_wagon", "flatcar", "log_car", "tanker", "hopper", "brake_van"]


def car(variant="coach", seed=0, load=-1.0, livery="auto"):
    """Carriages and wagons (see the module doc). load (0..1, -1 from the
    seed) fills open wagons, hoppers and flat cars."""
    rng = _rng("car", variant, seed)
    m, b = _rolling(f"railway_{variant}_{seed}", "vehicle")
    load = rng.uniform(0.3, 1.0) if load < 0 and rng.random() < 0.7 else max(0.0, load)
    k = 0
    with uv_density(1.0):
        if variant == "coach":
            side, upper = (livery, livery) if livery != "auto" else rng.pick(
                [("coach_maroon", "coach_cream"), ("coach_green", "coach_green"), ("coach_teak", "coach_teak"),
                 ("coach_maroon", "coach_maroon")])
            L, W = 15.0, 2.7
            b.merge(_shell(L, W, 1.0, 3.2, 0.35, side, "roof_metal", upper=upper, waist=2.2))
            n = 7
            for j in range(n):                                        # compartments: a door between two lights
                zz = -L / 2 + 0.8 + (L - 1.6) * (j + 0.5) / n
                for s in (-1, 1):
                    b.merge(box(0.025, 1.9, 0.75, side if side == upper else "coach_maroon",
                                center=(s * (W / 2 + 0.005), 2.0, zz)))
                    b.merge(box(0.03, 0.55, 0.45, "train_window", center=(s * (W / 2 + 0.01), 2.6, zz)))
                    for d in (-1, 1):
                        b.merge(box(0.03, 0.5, 0.35, "train_window", center=(s * (W / 2 + 0.01), 2.6, zz + d * 0.7)))
                    b.merge(box(0.03, 0.06, 0.06, "brass", center=(s * (W / 2 + 0.02), 2.0, zz + 0.3)))
            for s in (-1, 1):
                b.merge(box(0.25, 0.05, L - 1.0, "dark_wood", center=(s * (W / 2 + 0.12), 0.85, 0.0)))   # footboards
            b.merge(box(2.4, 0.4, L - 0.4, "gunmetal", center=(0.0, 0.8, 0.0)))
            k = _bogie(b, m, k, L / 2 - 2.5, 0.46, 2.4)
            k = _bogie(b, m, k, -L / 2 + 2.5, 0.46, 2.4)
            _couplers(b, m, L / 2 + 0.1, -L / 2 - 0.1, beam="loco_black")
            m.meta.update(livery=side, seats=48, top_speed=40.0)
        elif variant == "carriage":
            side, upper, band = rng.pick([("electric_white", "electric_white", "electric_red"),
                                          ("diesel_blue", "electric_white", "diesel_blue"),
                                          ("coach_cream", "coach_cream", "coach_green"),
                                          ("tank_silver", "tank_silver", "diesel_yellow")])
            L, W = 20.0, 2.85
            b.merge(_shell(L, W, 1.05, 3.4, 0.4, side, "gunmetal", upper=upper, waist=2.2))
            for s in (-1, 1):
                b.merge(box(0.02, 0.18, L - 0.2, band, center=(s * (W / 2 + 0.005), 2.1, 0.0)))
                for j in range(8):                                    # a band of windows
                    zz = -L / 2 + 4.0 + (L - 8.0) * (j + 0.5) / 8
                    b.merge(box(0.03, 0.85, 1.5, "train_window", center=(s * (W / 2 + 0.01), 2.75, zz)))
                for zz in (-L / 2 + 2.2, L / 2 - 2.2):                # plug doors
                    b.merge(box(0.03, 2.1, 1.2, band, center=(s * (W / 2 + 0.01), 2.1, zz)))
                    b.merge(box(0.035, 0.7, 0.4, "train_window", center=(s * (W / 2 + 0.015), 2.7, zz)))
            b.merge(box(2.5, 0.45, L - 0.5, "gunmetal", center=(0.0, 0.85, 0.0)))
            k = _bogie(b, m, k, L / 2 - 3.0, 0.42, 2.5)
            k = _bogie(b, m, k, -L / 2 + 3.0, 0.42, 2.5)
            _couplers(b, m, L / 2 + 0.05, -L / 2 - 0.05, beam="gunmetal")
            m.meta.update(livery=side, seats=72, top_speed=55.0)
        elif variant == "boxcar":
            side = livery if livery != "auto" else rng.pick(["freight_brown", "freight_red", "freight_grey"])
            L, W = 12.0, 2.8
            b.merge(_shell(L, W, 1.1, 3.6, 0.22, side, "gunmetal", arc=4))
            for s in (-1, 1):                                         # ribs, and the door on the far side
                for j in range(7):
                    b.merge(box(0.05, 2.5, 0.08, "loco_black", center=(s * (W / 2 + 0.02), 2.35, -L / 2 + 0.3 + j * (L - 0.6) / 6)))
            b.merge(box(0.06, 2.3, 2.6, side, center=(-(W / 2 + 0.05), 2.3, 0.0)))
            door = box(0.06, 2.3, 2.6, side)
            door.merge(box(0.08, 0.1, 2.7, "loco_black", center=(0.0, 1.1, 0.0)))
            door.merge(box(0.08, 0.1, 0.1, "iron", center=(0.02, 0.0, 1.1)))
            m.add("door", door, offset=(W / 2 + 0.05, 2.3, 0.0), parent="body")
            H.joint(m, "door", "z", 0.0, 2.4, kind="slide")
            b.merge(box(0.08, 0.08, 6.0, "iron", center=(W / 2 + 0.07, 3.5, 1.0)))          # the door rail
            b.merge(box(2.4, 0.4, L - 0.4, "gunmetal", center=(0.0, 0.9, 0.0)))
            k = _bogie(b, m, k, L / 2 - 2.2, 0.45, 1.8)
            k = _bogie(b, m, k, -L / 2 + 2.2, 0.45, 1.8)
            _couplers(b, m, L / 2 + 0.1, -L / 2 - 0.1, beam="loco_black")
            m.meta.update(livery=side, top_speed=30.0)
        elif variant in ("open_wagon", "hopper"):
            side = livery if livery != "auto" else rng.pick(
                ["freight_brown", "freight_red", "freight_grey"] if variant == "open_wagon" else ["freight_grey",
                                                                                                  "freight_brown"])
            if variant == "open_wagon":
                L, W, y0, h = 7.0, 2.6, 1.1, 1.1
                b.merge(box(W, 0.12, L, "planks", center=(0.0, y0, 0.0)))
                for s in (-1, 1):
                    b.merge(box(0.1, h, L, side, center=(s * (W / 2 - 0.05), y0 + h / 2, 0.0)))
                    b.merge(box(W, h, 0.1, side, center=(0.0, y0 + h / 2, s * (L / 2 - 0.05))))
                    for j in range(5):
                        b.merge(box(0.05, h, 0.1, "iron", center=(s * (W / 2 + 0.01), y0 + h / 2, -L / 2 + 0.2 + j * (L - 0.4) / 4)))
                k = _wheelset(m, k, 1.8, 0.45)
                k = _wheelset(m, k, -1.8, 0.45)
                b.merge(box(2.0, 0.35, L - 0.3, "gunmetal", center=(0.0, 0.85, 0.0)))
                for s in (-1, 1):
                    b.merge(box(0.12, 0.35, L - 1.0, "gunmetal", center=(s * (GAUGE / 2 + 0.2), 0.55, 0.0)))
                top, fill = y0 + 0.1, (W - 0.3, L - 0.3)
            else:
                L, W, y0, h = 10.0, 2.8, 1.0, 2.4
                b.merge(box(2.0, h, L - 0.6, side, center=(0.0, y0 + h / 2, 0.0), top=(1.4, 1.0)))
                for j in range(3):                                    # the chutes
                    b.merge(box(1.2, 0.6, 1.0, "gunmetal", center=(0.0, y0 - 0.1, -2.5 + j * 2.5), top=(1.4, 1.2)))
                for s in (-1, 1):
                    for j in range(6):
                        b.merge(box(0.06, h, 0.1, "loco_black",
                                    center=(s * (1.0 + 0.2 + 0.02), y0 + h / 2, -L / 2 + 0.6 + j * (L - 1.2) / 5)).transformed(
                                        translate(0.0, y0, 0.0), rot_z(-s * 0.16), translate(0.0, -y0, 0.0)))
                k = _bogie(b, m, k, L / 2 - 1.8, 0.45, 1.8)
                k = _bogie(b, m, k, -L / 2 + 1.8, 0.45, 1.8)
                top, fill = y0 + h - 0.2, (W - 0.3, L - 0.8)
            if load > 0:
                mat = rng.pick(["coal", "coal", "gravel", "sand"])
                heap = S.lathe([(1.0, 0.0), (0.85, 0.35), (0.4, 0.6), (0.0, 0.65)], 10, mat)
                heap = heap.transformed(scale(fill[0] / 2, load * (0.6 if variant == "open_wagon" else 0.8),
                                                  fill[1] / 2))
                b.merge(heap, translate(0.0, top - 0.2 + load * (h - 0.4) * (0.5 if variant == "open_wagon" else 0.3),
                                        0.0))
                m.meta["cargo"] = mat
            m.meta["load"] = round(load, 2)
            _couplers(b, m, L / 2, -L / 2, beam="loco_black")
            m.meta.update(livery=side, top_speed=25.0)
        elif variant in ("flatcar", "log_car"):
            L, W = 13.0, 2.7
            b.merge(box(W, 0.18, L, {"default": "gunmetal", "top": "planks"}, center=(0.0, 1.2, 0.0)))
            b.merge(box(0.5, 0.5, L - 0.4, "gunmetal", center=(0.0, 0.85, 0.0)))
            k = _bogie(b, m, k, L / 2 - 2.0, 0.42, 1.8)
            k = _bogie(b, m, k, -L / 2 + 2.0, 0.42, 1.8)
            if variant == "log_car":
                for s in (-1, 1):
                    for j in range(4):
                        b.merge(box(0.12, 1.9, 0.12, "iron", center=(s * (W / 2 - 0.08), 2.2, -L / 2 + 1.0 + j * (L - 2.0) / 3)))
                rows = max(1, round(load * 4))
                for j in range(rows):
                    for i in range(4 - j % 2):
                        x = -0.95 + i * 0.6 + (0.3 if j % 2 else 0.0)
                        r = rng.uniform(0.25, 0.3)
                        log = cylinder(r, r, L - 0.6 + rng.uniform(-0.3, 0.0), "logs", 8, "z", (x, 1.29 + r + j * 0.5, 0.0),
                                       cap_mats=("log_end", "log_end"))
                        b.merge(log)
                m.meta["load"] = round(rows / 4, 2)
            elif load > 0:
                n = 2 if load > 0.5 else 1
                for j in range(n):
                    zz = 0.0 if n == 1 else (j - 0.5) * 6.2
                    col = rng.pick(["container_red", "container_blue", "container_green"])
                    b.merge(box(2.44, 2.6, 6.06, col, center=(0.0, 1.29 + 1.3, zz)))
                m.meta["load"] = 1.0 if n == 2 else 0.5
            else:
                m.meta["load"] = 0.0
            _couplers(b, m, L / 2 + 0.05, -L / 2 - 0.05, beam="loco_black")
            m.meta.update(top_speed=30.0)
        elif variant == "tanker":
            side = livery if livery != "auto" else rng.pick(["tank_black", "tank_silver", "freight_grey"])
            L = 11.0
            b.merge(box(2.6, 0.12, L, {"default": "gunmetal", "top": "gunmetal"}, center=(0.0, 1.2, 0.0)))
            b.merge(cylinder(1.25, 1.25, L - 1.4, side, 16, "z", (0.0, 2.55, 0.0)))
            for s in (-1, 1):
                b.merge(sphere(1.25, side, 4, 16, (0.0, 2.55, s * (L / 2 - 0.7)), (1.0, 1.0, 0.25)))
                b.merge(box(0.1, 0.9, 0.12, "loco_black", center=(s * 0.9, 1.7, 3.0)))          # cradles
                b.merge(box(0.1, 0.9, 0.12, "loco_black", center=(s * 0.9, 1.7, -3.0)))
            b.merge(cylinder(0.45, 0.45, 0.4, side, 10, "y", (0.0, 3.95, 0.0)))               # the dome
            b.merge(cylinder(0.5, 0.5, 0.06, "gunmetal", 10, "y", (0.0, 4.17, 0.0)))
            for s in (-1, 1):                                         # a ladder up the side
                b.merge(box(0.05, 2.6, 0.05, "iron", center=(1.3, 2.5, s * 0.25)))
            for j in range(6):
                b.merge(box(0.05, 0.04, 0.5, "iron", center=(1.3, 1.5 + j * 0.4, 0.0)))
            k = _bogie(b, m, k, L / 2 - 2.0, 0.45, 1.8)
            k = _bogie(b, m, k, -L / 2 + 2.0, 0.45, 1.8)
            _couplers(b, m, L / 2, -L / 2, beam="loco_black")
            m.meta.update(livery=side, top_speed=30.0, cargo=rng.pick(["oil", "milk", "water", "chemicals"]))
        elif variant == "brake_van":
            side = livery if livery != "auto" else rng.pick(["freight_brown", "freight_red", "freight_grey"])
            L, W = 7.6, 2.6
            b.merge(box(W, 0.12, L, {"default": "gunmetal", "top": "planks"}, center=(0.0, 1.1, 0.0)))
            b.merge(_shell(4.6, W, 1.16, 3.1, 0.25, side, "loco_black", z=0.0, under=side))
            for s in (-1, 1):                                         # verandahs with rails, a bay window each side
                z = s * (L / 2 - 0.5)
                b.merge(box(0.06, 1.0, 0.06, "iron", center=(1.2, 1.7, z)))
                b.merge(box(0.06, 1.0, 0.06, "iron", center=(-1.2, 1.7, z)))
                b.merge(box(2.5, 0.06, 0.06, "iron", center=(0.0, 2.2, z)))
                b.merge(box(0.3, 0.9, 1.2, side, center=(s * (W / 2 + 0.15), 2.5, 0.0)))
                b.merge(box(0.02, 0.4, 0.8, "train_window", center=(s * (W / 2 + 0.31), 2.7, 0.0)))
                b.merge(box(0.6, 0.5, 0.03, "train_window", center=(0.0, 2.6, s * 2.31)))
                b.merge(box(0.7, 1.8, 0.03, "door", center=(0.8, 2.06, s * 2.31)))
            b.merge(cylinder(0.08, 0.08, 0.7, "loco_black", 6, "y", (0.6, 3.6, -1.0)))       # the stove pipe
            k = _wheelset(m, k, 2.0, 0.45)
            k = _wheelset(m, k, -2.0, 0.45)
            for s in (-1, 1):
                b.merge(box(0.12, 0.35, L - 1.4, "gunmetal", center=(s * (GAUGE / 2 + 0.2), 0.55, 0.0)))
            b.merge(cylinder(0.1, 0.1, 0.1, "lamp_red", 8, "z", (0.9, 2.0, -(L / 2 + 0.05))))
            _couplers(b, m, L / 2, -L / 2, beam="loco_black")
            m.meta.update(livery=side, top_speed=30.0)
        else:
            raise ValueError(variant)
    return _done(m, b)


def rolling_clips(build, name="roll"):
    return asm.joint_clips(build, 8, 12, name)


def loco_clips(variant, seed=0, **params):
    return rolling_clips(lambda: loco(variant, seed, **params))


def car_clips(variant, seed=0, **params):
    clips = rolling_clips(lambda: car(variant, seed, **params))
    if variant == "boxcar":
        clips.update({k: v for k, v in asm.joint_clips(lambda: _door_only(seed, **params), 8, 6, "open").items()
                      if k == "open"})
    return clips


def _door_only(seed, **params):
    m = car("boxcar", seed, **params)
    m.meta["joints"] = [j for j in m.meta["joints"] if j["part"] == "door"]
    return m


# --------------------------------------------------------------------------- stations

STATION = ["platform", "canopy", "station_house", "signal_box", "water_tower", "footbridge", "engine_shed"]
PLATFORM_EDGE = 1.55
PLATFORM_TOP = 1.2


def station(variant="platform", seed=0, length=0.0, width=4.0):
    """Station buildings (see the module doc). Platforms and canopies run
    along +z for `length` metres beside a track through the origin, `width`
    deep from its edge at x = 1.55; the footbridge spans `length` metres
    across +x; the engine shed is `length` deep with two roads."""
    rng = _rng("station", variant, seed)
    m = _model(f"railway_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    x0 = PLATFORM_EDGE
    with uv_density(1.0):
        if variant == "platform":
            L = length or 24.0
            x1 = x0 + width
            b.merge(box(width - 0.4, PLATFORM_TOP, L, {"default": "brick", "top": "platform_paving"},
                        center=((x0 + 0.4 + x1) / 2, PLATFORM_TOP / 2, L / 2)))
            b.merge(box(0.45, 0.12, L, {"default": "stone", "top": "platform_edge"},
                        center=(x0 + 0.225, PLATFORM_TOP - 0.06, L / 2)))
            b.merge(box(0.3, PLATFORM_TOP - 0.12, L, "brick", center=(x0 + 0.25, (PLATFORM_TOP - 0.12) / 2, L / 2)))
            for z0, s in ((0.0, -1), (L, 1)):                         # ramps down at the ends
                ramp = box(width - 0.4, PLATFORM_TOP, 3.0, {"default": "brick", "top": "platform_paving"},
                           center=((x0 + 0.4 + x1) / 2, PLATFORM_TOP / 2, z0 + s * 1.5), top=(1.0, 0.02),
                           shift=(0.0, -s * 1.47))
                b.merge(ramp)
            for j in range(max(1, int(L / 12))):                       # lamps along the back
                b.merge(_lamp_post(), translate(x1 - 0.5, PLATFORM_TOP, 6.0 + j * 12.0))
            asm.add_socket(m, "end_a", (x0 + width / 2, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.5)
            asm.add_socket(m, "end_b", (x0 + width / 2, 0.0, L), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.5)
            m.meta.update(length=L, top=PLATFORM_TOP, walkable=True, edge=x0)
            asm.box_collider(m, "body", (x0, 0.0, -3.0), (x1, PLATFORM_TOP, L + 3.0))
        elif variant == "canopy":
            L = length or 16.0
            back = x0 + width - 0.5
            y0 = PLATFORM_TOP
            n = max(2, round(L / 4.0)) + 1
            for j in range(n):
                z = L * j / (n - 1)
                b.merge(cylinder(0.1, 0.1, 3.4, "loco_green", 8, "y", (back, y0 + 1.7, z)))
                b.merge(N.limb([(back, y0 + 3.0, z), (back - 1.0, y0 + 3.35, z), (x0 + 0.3, y0 + 3.5, z)],
                               [0.07, 0.06, 0.05], "loco_green", 4))           # brackets
                b.merge(N.limb([(back, y0 + 2.6, z), (back - 0.8, y0 + 3.3, z)], [0.05, 0.05], "loco_green", 4))
            roof = Mesh()
            roof.poly([(x0 + 0.2, y0 + 3.55, -0.5), (back + 0.4, y0 + 3.85, -0.5), (back + 0.4, y0 + 3.85, L + 0.5),
                       (x0 + 0.2, y0 + 3.55, L + 0.5)], "roof_metal", outward=(x0 + 1.5, -10.0, L / 2))
            roof.poly([(x0 + 0.2, y0 + 3.5, L + 0.5), (back + 0.4, y0 + 3.8, L + 0.5), (back + 0.4, y0 + 3.8, -0.5),
                       (x0 + 0.2, y0 + 3.5, -0.5)], "planks", outward=(x0 + 1.5, 10.0, L / 2))
            b.merge(roof)
            b.merge(box(0.04, 0.55, L + 1.0, "canopy_valance", center=(x0 + 0.18, y0 + 3.25, L / 2)))
            for zz in (-0.52, L + 0.52):
                b.merge(box(back - x0 + 0.2, 0.5, 0.04, "canopy_valance", center=((x0 + back) / 2 + 0.1, y0 + 3.45, zz)))
            m.meta.update(length=L)
            asm.box_collider(m, "body", (back - 0.15, 0.0, 0.0), (back + 0.15, y0 + 3.4, L))
        elif variant == "station_house":
            w, d, h = rng.uniform(10.0, 14.0), 6.0, 3.6
            H.floor_slab(b, -w / 2 - 0.2, -d / 2 - 0.2, w / 2 + 0.2, d / 2 + 0.2, 0.0, 0.3, "stone")
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.3, h, "brick", 2.0)
            H.gable_roof(b, -w / 2, -d / 2, w / 2, d / 2, h, 2.2, "slate", "brick", ridge="x", overhang=0.5,
                         trim="white_paint")
            for x in (-w / 2 + 1.5, w / 2 - 1.5):
                H.chimney(b, x, -0.5, h, h + 3.2, 0.7, 0.6, "brick", "stone")
            H.door(b, (0.0, 0.3, d / 2), (0.0, 1.0), 1.3, 2.4, "door", trim="white_paint")
            for x in (-w / 2 + 1.5, -2.2, 2.2, w / 2 - 1.5):
                if abs(x) > 1.0:
                    H.window(b, (x, 1.9, d / 2), (0.0, 1.0), 1.1, 1.5, "window", trim="white_paint")
                H.window(b, (x if abs(x) > 1.0 else 0.0, 1.9, -d / 2), (0.0, -1.0), 1.1, 1.5, "window",
                         trim="white_paint")
            H.decal(b, (0.0, 3.2, d / 2), (0.0, 1.0), 3.6, 0.6, "name_board")
            H.decal(b, (-3.6, 1.7, d / 2), (0.0, 1.0), 0.9, 1.2, "timetable")
            H.decal(b, (3.6, 1.7, d / 2), (0.0, 1.0), 0.9, 1.2, "poster")
            b.merge(cylinder(0.4, 0.4, 0.12, "clock", 14, "z", (0.0, 4.6, d / 2 - 0.25)).transformed(
                translate(0.0, 0.0, 0.0)))
            b.merge(box(3.0, 0.12, 1.4, "roof_metal", center=(0.0, 2.95, d / 2 + 0.7)))          # a door canopy
            b.merge(box(3.2, 0.3, 0.04, "canopy_valance", center=(0.0, 2.8, d / 2 + 1.4)))
            asm.add_socket(m, "door", (0.0, 0.3, d / 2 + 0.05), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h + 2.2, d / 2))
        elif variant == "signal_box":
            w, d = 5.0, 3.4
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.0, 2.6, "brick", 2.0)
            H.floor_slab(b, -w / 2 - 0.1, -d / 2 - 0.1, w / 2 + 0.1, d / 2 + 0.1, 2.6, 2.8, "planks")
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 2.8, 5.0, "planks", 1.0, "blr")
            for x0_, x1_ in ((-w / 2, -w / 2 + 0.3), (w / 2 - 0.3, w / 2)):
                b.merge(box(x1_ - x0_, 2.2, 0.15, "planks", center=((x0_ + x1_) / 2, 3.9, d / 2)))
            for j in range(6):                                        # the long front window
                x = -w / 2 + 0.3 + (w - 0.6) * (j + 0.5) / 6
                b.merge(box((w - 0.6) / 6 - 0.08, 1.3, 0.05, "train_window", center=(x, 4.1, d / 2)))
                b.merge(box(0.08, 2.2, 0.15, "white_paint", center=(x - (w - 0.6) / 12, 3.9, d / 2)))
            b.merge(box(w, 0.7, 0.12, "planks", center=(0.0, 3.15, d / 2)))
            for s in (-1, 1):
                b.merge(box(0.05, 1.1, 2.2, "train_window", center=(s * (w / 2 + 0.02), 4.1, 0.0)))
            H.hip_roof(b, -w / 2, -d / 2, w / 2, d / 2, 5.0, 1.4, "slate", overhang=0.4, trim="white_paint")
            for j in range(7):                                        # steps up the side
                b.merge(box(1.0, 0.2, 0.35, "planks", center=(w / 2 + 0.6, 0.2 + j * 0.38, d / 2 - 0.3 - j * 0.36)))
            b.merge(box(1.2, 0.1, 1.2, "planks", center=(w / 2 + 0.6, 2.75, -d / 2 + 0.4)))
            H.decal(b, (0.0, 2.2, d / 2), (0.0, 1.0), 2.6, 0.45, "name_board")
            asm.add_socket(m, "door", (w / 2 + 0.6, 2.8, -d / 2 + 0.4), (1.0, 0.0, 0.0), part="body", kind="door")
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, 6.4, d / 2))
        elif variant == "water_tower":
            H.walls(b, -1.6, -1.6, 1.6, 1.6, 0.0, 4.5, "brick", 2.0)
            H.door(b, (0.0, 0.0, 1.6), (0.0, 1.0), 0.9, 2.0, "door", trim=None)
            b.merge(box(4.2, 0.3, 4.2, "stone", center=(0.0, 4.65, 0.0)))
            b.merge(box(4.0, 2.4, 4.0, {"default": "girder", "top": "water"}, center=(0.0, 6.0, 0.0)))
            for s in (-1, 1):
                b.merge(box(4.1, 0.1, 0.1, "loco_black", center=(0.0, 5.0 + s * 1.0 + 1.0, 2.02)))
            for j in range(9):                                        # a ladder up the tank
                b.merge(box(0.5, 0.04, 0.04, "iron", center=(1.2, 4.9 + j * 0.3, 2.08)))
            b.merge(N.limb([(2.0, 5.2, 0.0), (2.6, 5.2, 0.0), (2.6, 4.6, 0.0)], [0.15, 0.15, 0.12], "loco_black", 6))
            asm.box_collider(m, "body", (-2.1, 0.0, -2.1), (2.1, 7.2, 2.1))
        elif variant == "footbridge":
            S_ = length or 12.0
            y = 6.4
            b.merge(box(S_ + 2.0, 0.2, 2.0, {"default": "girder", "top": "planks"}, center=(0.0, y, 0.0)))
            for s in (-1, 1):                                         # lattice sides and a roof
                b.merge(box(S_ + 2.0, 0.2, 0.12, "girder", center=(0.0, y + 1.2, s * 1.0)))
                n = round(S_ / 1.0)
                for j in range(n + 1):
                    x = -S_ / 2 - 1.0 + (S_ + 2.0) * j / n
                    b.merge(N.limb([(x, y + 0.1, s * 1.0), (x + (S_ + 2.0) / n, y + 1.1, s * 1.0)], [0.04, 0.04],
                                   "girder", 4))
            b.merge(box(S_ + 2.4, 0.08, 2.6, "roof_metal", center=(0.0, y + 2.6, 0.0)))
            for x in (-S_ / 2 - 0.8, S_ / 2 + 0.8):
                for zz in (-0.9, 0.9):
                    b.merge(box(0.2, y + 2.6, 0.2, "girder", center=(x, (y + 2.6) / 2, zz)))
            for s in (-1, 1):                                         # a stair down each end, along -z
                x = s * (S_ / 2 + 0.2)
                steps = 18
                for j in range(steps):
                    yy = y - (j + 1) * (y - PLATFORM_TOP) / steps
                    b.merge(box(1.6, 0.12, 0.42, "planks", center=(x, yy, -1.2 - j * 0.4)))
                for xx in (x - 0.85, x + 0.85):
                    b.merge(N.limb([(xx, y + 1.0, -1.0), (xx, PLATFORM_TOP + 1.0, -1.2 - steps * 0.4)], [0.04, 0.04],
                                   "girder", 4))
                    b.merge(N.limb([(xx, y, -1.0), (xx, PLATFORM_TOP, -1.2 - steps * 0.4)], [0.1, 0.1], "girder", 4))
            m.meta.update(span=S_, deck=y)
            for x in (-S_ / 2 - 0.8, S_ / 2 + 0.8):
                asm.box_collider(m, "body", (x - 0.2, 0.0, -1.0), (x + 0.2, y + 2.6, 1.0))
        elif variant == "engine_shed":
            L = length or 24.0
            w, h = 11.0, 6.5
            for x in (-SPACING / 2, SPACING / 2):
                b.merge(track_mesh(
                                   [(x, z, 0.0) for z in [-0.5 + (L + 5.5) * k / 8 for k in range(9)]]))
            H.walls(b, -w / 2, 0.0, w / 2, L, 0.0, h, "brick", 2.0, "blr")
            # the front: brick piers between two tall doorways
            for xa, xb in ((-w / 2, -SPACING / 2 - 2.0), (-SPACING / 2 + 2.0, SPACING / 2 - 2.0),
                           (SPACING / 2 + 2.0, w / 2)):
                b.merge(box(xb - xa, h, 0.5, "brick", center=((xa + xb) / 2, h / 2, L)))
            for x in (-SPACING / 2, SPACING / 2):
                b.merge(box(4.0, h - 5.2, 0.5, "brick", center=(x, 5.2 + (h - 5.2) / 2, L)))
                b.merge(box(4.0, 5.2, 0.05, "tunnel_dark", center=(x, 2.6, L - 3.0)))
            H.gable_roof(b, -w / 2, 0.0, w / 2, L, h, 3.0, "roof_metal", "brick", ridge="z", overhang=0.4,
                         trim="loco_black")
            for j in range(max(2, int(L / 5))):                       # smoke vents on the ridge
                b.merge(box(1.2, 0.7, 1.6, "louvre", center=(0.0, h + 3.1, 2.5 + j * 5.0)))
                b.merge(box(1.6, 0.1, 2.0, "roof_metal", center=(0.0, h + 3.5, 2.5 + j * 5.0)))
            for k, x in enumerate((-SPACING / 2, SPACING / 2)):
                asm.add_socket(m, f"road_{k}", (x, 0.0, L + 5.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.5)
            m.meta.update(length=L, roads=[-SPACING / 2, SPACING / 2])
            asm.box_collider(m, "body", (-w / 2, 0.0, 0.0), (-w / 2 + 0.5, h, L))
            asm.box_collider(m, "body", (w / 2 - 0.5, 0.0, 0.0), (w / 2, h, L))
            asm.box_collider(m, "body", (-w / 2, 0.0, 0.0), (w / 2, h, 0.5))
        else:
            raise ValueError(variant)
    meta_size(m)
    return m


def _lamp_post(h=3.2, mat="loco_green"):
    p = Mesh()
    p.merge(cylinder(0.08, 0.06, h, mat, 8, "y", (0.0, h / 2, 0.0)))
    p.merge(cylinder(0.14, 0.14, 0.25, mat, 8, "y", (0.0, 0.12, 0.0)))
    p.merge(box(0.36, 0.45, 0.36, "lamp_white", center=(0.0, h + 0.2, 0.0), top=(1.25, 1.25)))
    p.merge(box(0.5, 0.08, 0.5, mat, center=(0.0, h + 0.46, 0.0), top=(0.4, 0.4)))
    return p


# --------------------------------------------------------------------------- props

PROPS = ["semaphore", "light_signal", "crossbuck", "speed_board", "milepost", "luggage_cart", "bench", "lamp_post",
         "platform_clock", "name_board", "water_crane", "coal_pile", "sleeper_stack", "rail_stack", "telegraph_pole",
         "lineside_fence", "buffer_lamp"]


def prop(variant="semaphore", seed=0, length=0.0):
    """Lineside and platform props (see the module doc). lineside_fence runs
    along +z for `length` metres (0: 8 m) with end_a / end_b sockets."""
    rng = _rng("prop", variant, seed)
    m = _model(f"railway_prop_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    collide = True
    with uv_density(1.0):
        if variant == "semaphore":
            h = rng.uniform(5.5, 7.0)
            b.merge(box(0.22, h, 0.22, "white_paint", center=(0.0, h / 2, 0.0), top=(0.7, 0.7)))
            b.merge(box(0.6, 0.3, 0.6, "concrete", center=(0.0, 0.15, 0.0)))
            b.merge(sphere(0.12, "loco_black", 2, 6, (0.0, h + 0.05, 0.0)))
            for j in range(int(h / 0.45) - 2):                        # the ladder
                b.merge(box(0.4, 0.04, 0.04, "iron", center=(0.0, 0.5 + j * 0.45, -0.3)))
            b.merge(box(0.05, h - 0.6, 0.05, "iron", center=(-0.2, h / 2, -0.3)))
            b.merge(box(0.05, h - 0.6, 0.05, "iron", center=(0.2, h / 2, -0.3)))
            arm = Mesh()
            arm.merge(box(1.3, 0.25, 0.04, "signal_arm", center=(-0.65, 0.0, 0.05)))
            for j, mat in enumerate(("lamp_red", "lamp_green")):      # the spectacle glasses
                arm.merge(cylinder(0.1, 0.1, 0.03, mat, 8, "z", (0.15, -0.15 - j * 0.24, 0.07)))
            arm.merge(box(0.12, 0.55, 0.03, "loco_black", center=(0.15, -0.27, 0.05)))
            m.add("arm", arm, offset=(-0.13, h - 0.6, 0.15), parent="body")
            H.joint(m, "arm", "z", 0.0, -0.75)
            b.merge(box(0.25, 0.3, 0.25, "loco_black", center=(0.25, h - 1.0, 0.12)))         # the lamp
            m.meta["aspect"] = "danger"
        elif variant == "light_signal":
            h = rng.uniform(3.8, 4.6)
            b.merge(cylinder(0.1, 0.1, h, "gunmetal", 8, "y", (0.0, h / 2, 0.0)))
            b.merge(box(0.55, 1.4, 0.3, "loco_black", center=(0.0, h + 0.5, 0.05)))
            b.merge(box(0.8, 1.7, 0.03, "loco_black", center=(0.0, h + 0.5, -0.12)))
            for j, mat in enumerate(("lamp_green", "lamp_amber", "lamp_red")):
                b.merge(cylinder(0.13, 0.13, 0.06, mat, 10, "z", (0.0, h + 0.05 + j * 0.42, 0.22)))
                b.merge(box(0.32, 0.05, 0.25, "loco_black", center=(0.0, h + 0.22 + j * 0.42, 0.3)))
            b.merge(box(0.6, 0.4, 0.6, "concrete", center=(0.0, 0.2, 0.0)))
        elif variant == "crossbuck":
            b.merge(cylinder(0.06, 0.06, 2.8, "paint_white", 6, "y", (0.0, 1.4, 0.0)))
            for a in (0.6, -0.6):
                b.merge(box(1.4, 0.24, 0.04, "crossbuck", center=(0.0, 0.0, 0.0)).transformed(
                    translate(0.0, 2.55, 0.05), rot_z(a)))
        elif variant == "speed_board":
            b.merge(cylinder(0.05, 0.05, 1.8, "gunmetal", 6, "y", (0.0, 0.9, 0.0)))
            b.merge(box(0.7, 0.5, 0.04, "paint_yellow", center=(0.0, 1.9, 0.0)))
            b.merge(box(0.4, 0.2, 0.045, "paint_black", center=(0.0, 1.9, 0.0)))
            collide = False
        elif variant == "milepost":
            b.merge(box(0.14, 1.1, 0.14, "white_paint", center=(0.0, 0.55, 0.0)))
            b.merge(box(0.45, 0.35, 0.05, "name_board", center=(0.0, 1.0, 0.08)).transformed(rot_y(0.4)))
            collide = False
        elif variant == "luggage_cart":
            b.merge(box(1.0, 0.08, 2.0, "planks", center=(0.0, 0.55, 0.0)))
            for z in (-0.7, 0.7):
                for s in (-1, 1):
                    b.merge(cylinder(0.25, 0.25, 0.06, "iron", 10, "x", (s * 0.5, 0.25, z)))
            b.merge(N.limb([(0.0, 0.55, 1.0), (0.0, 0.9, 1.7)], [0.03, 0.03], "iron", 4))
            b.merge(box(0.6, 0.06, 0.06, "iron", center=(0.0, 0.92, 1.72)))
            for j in range(rng.randrange(1, 4)):                     # trunks and parcels
                w, h = rng.uniform(0.5, 0.8), rng.uniform(0.3, 0.5)
                b.merge(box(w, h, 0.5, rng.pick(["leather", "crate", "sacks"]),
                            center=(rng.uniform(-0.1, 0.1), 0.59 + h / 2, -0.6 + j * 0.6)))
        elif variant == "bench":
            b.merge(box(1.8, 0.06, 0.45, "planks", center=(0.0, 0.45, 0.0)))
            b.merge(box(1.8, 0.4, 0.05, "planks", center=(0.0, 0.75, -0.22)).transformed(rot_x(-0.12)))
            for x in (-0.75, 0.75):
                b.merge(box(0.06, 0.45, 0.45, "loco_green", center=(x, 0.22, 0.0)))
                b.merge(box(0.06, 0.5, 0.06, "loco_green", center=(x, 0.7, -0.24)))
        elif variant == "lamp_post":
            b.merge(_lamp_post())
            asm.add_socket(m, "light", (0.0, 3.4, 0.0), (0.0, -1.0, 0.0), part="body", kind="light")
        elif variant == "platform_clock":
            b.merge(cylinder(0.07, 0.07, 2.8, "loco_green", 8, "y", (0.0, 1.4, 0.0)))
            b.merge(cylinder(0.4, 0.4, 0.25, "loco_green", 14, "z", (0.0, 3.1, 0.0)))
            for s in (-1, 1):
                b.merge(cylinder(0.34, 0.34, 0.02, "clock", 14, "z", (0.0, 3.1, s * 0.13)))
        elif variant == "name_board":
            for x in (-1.3, 1.3):
                b.merge(box(0.1, 2.2, 0.1, "loco_green", center=(x, 1.1, 0.0)))
            b.merge(box(3.0, 0.7, 0.08, "name_board", center=(0.0, 2.0, 0.0)))
            b.merge(box(3.1, 0.06, 0.12, "loco_green", center=(0.0, 2.38, 0.0)))
        elif variant == "water_crane":
            b.merge(cylinder(0.25, 0.2, 2.6, "loco_black", 10, "y", (0.0, 1.3, 0.0)))
            b.merge(cylinder(0.5, 0.5, 0.3, "loco_black", 10, "y", (0.0, 0.15, 0.0)))
            arm = Mesh()
            arm.merge(N.limb([(0.0, 0.0, 0.0), (0.0, 0.3, 0.8), (0.0, 0.2, 2.6)], [0.14, 0.13, 0.12], "loco_black", 8))
            arm.merge(N.limb([(0.0, 0.2, 2.6), (0.0, -0.9, 2.7)], [0.1, 0.12], "leather", 6))
            arm.merge(sphere(0.12, "brass", 2, 6, (0.0, 0.35, -0.3)))
            m.add("arm", arm, offset=(0.0, 2.6, 0.0), parent="body")
            H.joint(m, "arm", "y", -1.2, 1.2)
        elif variant == "coal_pile":
            r = rng.uniform(1.6, 2.4)
            b.merge(S.lathe([(r, 0.0), (r * 0.7, r * 0.35), (r * 0.25, r * 0.55), (0.0, r * 0.6)], 10, "coal"))
            for k in range(3):                                        # a stone kerb round it
                a = rng.uniform(0, TAU)
                b.merge(N.rock(rng, 0.2, "coal", 0.6, c=(math.cos(a) * (r + 0.2), math.sin(a) * (r + 0.2))))
        elif variant == "sleeper_stack":
            mat = rng.pick(["sleeper", "sleeper", "concrete_sleeper"])
            for j in range(rng.randrange(3, 6)):
                for i in range(4):
                    if j % 2:
                        b.merge(box(2.6, 0.14, 0.24, mat, center=(0.0, 0.07 + j * 0.15, -0.6 + i * 0.4)))
                    else:
                        b.merge(box(0.24, 0.14, 2.6, mat, center=(-0.6 + i * 0.4, 0.07 + j * 0.15, 0.0)))
        elif variant == "rail_stack":
            for j in range(3):
                b.merge(box(0.3, 0.12, 0.3, "sleeper", center=(0.0, 0.06 + j * 0.18, -3.0)))
                b.merge(box(0.3, 0.12, 0.3, "sleeper", center=(0.0, 0.06 + j * 0.18, 3.0)))
            for j in range(3):
                for i in range(4 - j):
                    x = -0.6 + i * 0.3 + j * 0.15
                    b.merge(box(0.13, 0.15, 9.0, {"default": "rail_rust", "top": "rail_steel"},
                                center=(x, 0.19 + j * 0.18, 0.0)))
        elif variant == "telegraph_pole":
            h = rng.uniform(6.5, 8.0)
            b.merge(cylinder(0.14, 0.11, h, "sleeper", 8, "y", (0.0, h / 2, 0.0)))
            for j in range(rng.randrange(1, 3)):
                y = h - 0.4 - j * 0.6
                b.merge(box(1.6, 0.1, 0.1, "sleeper", center=(0.0, y, 0.0)))
                for i in range(4):
                    b.merge(cylinder(0.05, 0.04, 0.14, "paint_white", 6, "y", (-0.65 + i * 0.43, y + 0.12, 0.0)))
            asm.add_socket(m, "wire_a", (0.0, h - 0.3, -0.1), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.2)
            asm.add_socket(m, "wire_b", (0.0, h - 0.3, 0.1), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.2)
        elif variant == "lineside_fence":
            L = length or 8.0
            n = max(1, round(L / 2.5))
            for j in range(n + 1):
                b.merge(box(0.1, 1.3, 0.1, "concrete", center=(0.0, 0.65, L * j / n)))
            for y in (0.4, 0.8, 1.2):
                b.merge(box(0.02, 0.02, L, "galvanised", center=(0.0, y, L / 2)))
            asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.3)
            asm.add_socket(m, "end_b", (0.0, 0.0, L), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.3)
            m.meta["length"] = L
        elif variant == "buffer_lamp":
            b.merge(box(0.3, 0.6, 0.3, "paint_black", center=(0.0, 0.3, 0.0)))
            b.merge(cylinder(0.12, 0.12, 0.1, "lamp_red", 8, "z", (0.0, 0.4, 0.16)))
            b.merge(cylinder(0.05, 0.05, 0.2, "paint_black", 6, "y", (0.0, 0.7, 0.0)))
            collide = False
        else:
            raise ValueError(variant)
    meta_size(m)
    if collide:
        lo, hi = b.bounds()
        asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), hi)
    return m


def prop_clips(variant, seed=0, **params):
    if variant == "semaphore":
        return asm.joint_clips(lambda: prop(variant, seed, **params), 8, 4, "clear")
    if variant == "water_crane":
        return asm.joint_clips(lambda: prop(variant, seed, **params), 10, 4, "swing")
    return H.idle(lambda: prop(variant, seed, **params))


# --------------------------------------------------------------------------- ground

GROUNDS = ["ballast", "cinders", "platform", "gravel", "verge"]


def ground(variant="ballast", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"ballast": "ballast", "cinders": "cinders", "platform": "platform_paving", "gravel": "gravel",
           "verge": "grass"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 2.0)
        if variant == "verge":
            for _ in range(rng.randrange(6, 12)):
                m.merge(N.tuft(rng, 6, 0.3, 0.2, rng.pick(["grass", "leaves", "flowers"]), 0.03, 0.4,
                               c=(rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))), translate(0.0, 0.05, 0.0))
        elif variant == "cinders":
            for _ in range(rng.randrange(2, 5)):
                m.merge(box(rng.uniform(0.4, 0.9), 0.04, rng.uniform(0.3, 0.6), "coal",
                            center=(rng.uniform(-3.5, 3.5), 0.06, rng.uniform(-3.5, 3.5))))
    return H.one(f"railway_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


# --------------------------------------------------------------------------- trains

TRAINS = ["local", "express", "freight", "shunting", "intercity", "electric"]
WAGONS = {"boxcar": 3, "open_wagon": 3, "tanker": 2, "hopper": 2, "flatcar": 1, "log_car": 1}


def _weighted(rng, table):
    total = sum(table.values())
    r = rng.uniform(0, total)
    for k, w in table.items():
        r -= w
        if r <= 0:
            return k
    return k


def consist(variant="local", seed=0, cars=0):
    """The vehicles of a train, front to back: [(asset id, variant, seed, params), ...]."""
    rng = _rng("train", variant, seed)
    if variant == "local":
        n = cars or rng.randrange(2, 4)
        return [("railway/loco", "steam_tank", seed, {})] + [("railway/car", "coach", seed, {})] * n
    if variant == "express":
        n = cars or rng.randrange(5, 9)
        paint = rng.pick(STEAM_LIVERIES)
        return ([("railway/loco", "steam_express", seed, {"livery": paint}),
                 ("railway/loco", "tender", seed, {"livery": paint})] + [("railway/car", "coach", seed + 1, {})] * n)
    if variant == "freight":
        n = cars or rng.randrange(6, 12)
        out = [("railway/loco", "diesel_mainline", seed, {})] if rng.random() < 0.6 else [
            ("railway/loco", "steam_express", seed, {"livery": "loco_black"}),
            ("railway/loco", "tender", seed, {"livery": "loco_black"})]
        out += [("railway/car", _weighted(rng, WAGONS), seed * 31 + k, {}) for k in range(n)]
        return out + [("railway/car", "brake_van", seed, {})]
    if variant == "shunting":
        n = cars or rng.randrange(2, 5)
        return [("railway/loco", "diesel_shunter", seed, {})] + [
            ("railway/car", _weighted(rng, WAGONS), seed * 17 + k, {}) for k in range(n)]
    if variant in ("intercity", "electric"):
        n = cars or rng.randrange(4, 8)
        lead = "diesel_mainline" if variant == "intercity" else "electric"
        return [("railway/loco", lead, seed, {})] + [("railway/car", "carriage", seed, {})] * n
    raise ValueError(variant)


def train(variant="local", seed=0, cars=0):
    """A whole train, coupled up: its nose at the origin heading +z, the
    rest trailing back along -z (see consist() for what's in it). cars:
    how many carriages or wagons (0: from the seed)."""
    parts = consist(variant, seed, cars)
    m = _model(f"railway_train_{variant}_{seed}", "vehicle", rail_top=RAIL_TOP)
    m.add("body", Mesh())
    asm.add_socket(m, "hitch", (0.0, BUFFER_Y, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.4)
    last, length, speeds = "hitch", 0.0, []
    for k, (aid, v, s, params) in enumerate(parts):
        vm = registry.build(aid, v, seed=s, **params)
        prefix = f"{k:02d}_{v}/"
        asm.attach(m, last, vm, "front", prefix=prefix)
        last = prefix + "rear"
        length += vm.meta["length"]
        if vm.meta.get("top_speed"):
            speeds.append(vm.meta["top_speed"])
    w = asm.socket_matrix(m, last)                                  # the last coupler, in train space
    del m.meta["sockets"][last]
    asm.add_socket(m, "rear", (w[0][3], w[1][3], w[2][3]), (w[0][1], w[1][1], w[2][1]), (0.0, 1.0, 0.0), "body", 0.4,
                   kind="coupling")
    asm.add_socket(m, "front", (0.0, BUFFER_Y, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.4, kind="coupling")
    m.meta.update(consist=[v for _, v, _, _ in parts], length=round(length, 3), top_speed=min(speeds),
                  axles=[], wheel_radii=[])
    meta_size(m)
    return m


def train_clips(variant, seed=0, **params):
    return rolling_clips(lambda: train(variant, seed, **params))


# --------------------------------------------------------------------------- laying track in a scene

def chain(pieces, at=(0.0, 0.0, 0.0), heading=0.0, seed=0):
    """Track pieces end to end (each one's end_a on the last one's end_b),
    from `at` heading `heading` (radians, 0 = +z). pieces: models or
    (variant, params) pairs. Returns [(model, pos, heading), ...] and the
    end: (x, y, z), heading."""
    x, y, z = at
    out = []
    for k, p in enumerate(pieces):
        model = p if not isinstance(p, tuple) else registry.build("railway/track", p[0], seed=seed + k, **p[1])
        out.append((model, (x, y, z), heading))
        end = asm.sockets(model)["end_b"]
        px, _, pz = end["pos"]
        nx, _, nz = end["normal"]
        c, s = math.cos(heading), math.sin(heading)
        x, z = x + px * c + pz * s, z - px * s + pz * c
        heading += math.atan2(nx, nz)
    return out, ((x, y, z), heading)


def lay(scene, pieces, at=(0.0, 0.0, 0.0), heading=0.0, name="track", seed=0):
    """Place track pieces end to end into a scene (see chain()); returns the end."""
    placed, end = chain(pieces, at, heading, seed)
    for k, (model, pos, turn) in enumerate(placed):
        asm.place(scene, model, pos, turn, name=f"{name}_{k}")
    return end


# --------------------------------------------------------------------------- patches

PATCHES = ["station", "yard", "junction", "countryside"]


def patch(variant="station", seed=0, size=48.0, density=1.0):
    """A stretch of railway on 8 m ground tiles, size metres a side (8 m
    steps), the line running along z. station: a double track between two
    platforms with a canopy, a footbridge, a station house and a train in;
    yard: four roads on cinders with an engine shed, a water tower, coal and
    parked wagons; junction: a branch leaving the main line through a switch
    by a signal box; countryside: a single line with a level crossing,
    telegraph poles and fences among trees."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 4, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    y0 = scatter.TILE_TOP
    later, keep, paths = [], [], []

    def put(model, x, z, turn=0.0, y=y0, r=0.0):
        later.append((model, (x, y, z), turn))
        if r:
            keep.append((x, z, r))

    def straight(x, z0, z1, **kw):
        if z1 - z0 > 0.5:
            put(registry.build("railway/track", "straight", seed=seed, length=z1 - z0, **kw), x, z0)
            paths.append(([(x, z0), (x, z1)], 4.0))

    def build(aid, v, s=None, **params):
        return registry.build(aid, v, seed=seed if s is None else s, **params)

    L = scatter.Layer
    trees = L("forest/tree", {"oak": 2, "birch": 2, "pine": 1, "maple": 1}, 6.0, 0.6 * dens, 0.4, 1.0, 4, inset=1.0)
    bushes = L("forest/bush", {"round": 2, "bramble": 1, "fern": 1}, 4.0, 0.4 * dens, 0.3, 0.6, 3)
    corridor = 0.0
    if variant == "station":
        tx = SPACING / 2
        pl = min(size - 12.0, 40.0)
        z0 = -pl / 2
        for x in (-tx, tx):
            straight(x, -half, half)
        put(build("railway/station", "platform", length=pl), tx, z0, r=0.0)
        put(build("railway/station", "platform", length=pl), -tx, z0 + pl, math.pi)
        put(build("railway/station", "canopy", length=pl * 0.5), tx, -pl * 0.25)
        put(build("railway/station", "canopy", length=pl * 0.4), -tx, pl * 0.2, math.pi)
        put(build("railway/station", "footbridge", length=12.0), 0.0, pl * 0.38)
        house = build("railway/station", "station_house")
        put(house, tx + PLATFORM_EDGE + 4.0 + 3.2, -2.0, -math.pi / 2, r=7.0)
        for k, (v, z) in enumerate((("bench", -6.0), ("bench", 4.0), ("platform_clock", 0.0), ("name_board", 9.0),
                                    ("luggage_cart", -11.0), ("name_board", -9.0))):
            x = tx + PLATFORM_EDGE + 2.6
            put(build("railway/prop", v, k), x, z, -math.pi / 2, y=PLATFORM_TOP + y0)
            put(build("railway/prop", "bench" if v == "luggage_cart" else v, k + 7), -x, -z, math.pi / 2,
                y=PLATFORM_TOP + y0)
        put(build("railway/train", "local", cars=max(1, int((pl - 14.0) / 16.2))), tx, z0 + pl - 2.0, 0.0,
            y=RAIL_TOP + y0)
        for s in (-1, 1):
            put(build("railway/prop", "light_signal", s), s * (tx + 2.4), s * (half - 3.0), 0.0 if s > 0 else
                math.pi)
        corridor = tx + PLATFORM_EDGE + 4.0 + 7.0
        tiles = lambda i, j, x, z: ("railway/ground", "gravel" if abs(x) < corridor else "verge")  # noqa: E731
    elif variant == "yard":
        xs = [(-1.5 + k) * SPACING for k in range(4)]
        shed_l = 20.0
        sz = -half + 1.0
        put(build("railway/station", "engine_shed", length=shed_l), 0.0, sz, r=0.0)
        keep.append((0.0, sz + shed_l / 2, 12.0))
        for k, x in enumerate(xs):
            start = sz + shed_l + 5.0 if abs(x) < SPACING else -half
            end = half - 6.0 if abs(x) > SPACING else half
            straight(x, start, end)
            if abs(x) > SPACING:
                put(build("railway/track", "buffer_stop", k), x, end)
            # parked wagons and an engine
            z = end - 2.0
            for j in range(rng.randrange(1, 4) if abs(x) > SPACING else rng.randrange(0, 2)):
                v = _weighted(rng, WAGONS) if j or abs(x) > SPACING else "diesel_shunter"
                vm = build("railway/car" if v in WAGONS else "railway/loco", v, seed * 7 + k * 3 + j)
                ln = vm.meta["length"]
                put(vm, x, z - ln / 2, 0.0, y=RAIL_TOP + y0)
                z -= ln + 0.2
        put(build("railway/station", "water_tower"), xs[0] - 6.0, 0.0, r=3.0)
        put(build("railway/prop", "water_crane"), xs[1] - SPACING / 2, 2.0, r=1.0)
        put(build("railway/prop", "coal_pile"), xs[3] + 6.0, -4.0, r=3.0)
        put(build("railway/prop", "sleeper_stack"), xs[3] + 6.0, 6.0, r=2.0)
        put(build("railway/prop", "rail_stack"), xs[0] - 6.0, 12.0, r=2.0)
        corridor = half
        trees = L("railway/prop", {"sleeper_stack": 1, "coal_pile": 1, "lamp_post": 2}, 6.0, 0.3 * dens, 0.0,
                  1.5, 3)
        bushes = L("forest/plant", {"grass": 1}, 3.0, 0.3 * dens, 0.0, 0.3, 2)
        tiles = ("railway/ground", "cinders")
    elif variant == "junction":
        tx = SPACING / 2
        straight(-tx, -half, half)
        sw = build("railway/track", "switch", hand="left")
        zs = -half + 2.0
        put(sw, tx, zs)
        straight(tx, zs + 10.0, half)
        end = asm.sockets(sw)["end_c"]
        heading = math.atan2(end["normal"][0], end["normal"][2])
        bx, bz = tx + end["pos"][0], zs + end["pos"][2]
        placed, ((cx, _, cz), h) = chain([("curve", {"radius": 60.0, "angle": 10.0, "hand": "left"})],
                                         (bx, 0.0, bz), heading, seed)
        run = min((half - 1.0 - cz) / math.cos(h), (half - 1.0 - cx) / math.sin(h))
        if run > 1.0:
            placed += chain([("straight", {"length": round(run, 2)})], (cx, 0.0, cz), h, seed)[0]
        for model, (x, _, z), turn in placed:
            put(model, x, z, turn)
        paths.append(([(bx, bz), (cx, cz), (cx + run * math.sin(h), cz + run * math.cos(h))], 4.0))
        for s, (x, z) in enumerate(((tx + 2.6, zs - 2.0), (-tx - 2.6, half - 4.0))):
            put(build("railway/prop", "semaphore", s), x, z, 0.0 if s == 0 else math.pi, r=0.6)
        put(build("railway/station", "signal_box"), -tx - 6.0, zs + 6.0, math.pi / 2, r=4.0)
        put(build("railway/prop", "telegraph_pole", 0), -tx - 3.5, 0.0)
        corridor = tx + 3.0
        tiles = lambda i, j, x, z: ("railway/ground", "gravel" if -corridor < x < corridor else "verge")  # noqa: E731
    elif variant == "countryside":
        zc = 0.0
        straight(0.0, -half, zc - 5.0)
        put(build("railway/track", "level_crossing"), 0.0, zc - 5.0, r=0.0)
        straight(0.0, zc + 5.0, half)
        road = Mesh()
        with uv_density(1.0):
            for s in (-1, 1):
                road.merge(box(half - 5.0, 0.02, 6.0, "asphalt", center=(s * (5.0 + (half - 5.0) / 2), 0.01, 0.0)))
                road.merge(box(half - 5.0, 0.005, 0.12, "road_white", center=(s * (5.0 + (half - 5.0) / 2), 0.025,
                                                                              -2.85)))
                road.merge(box(half - 5.0, 0.005, 0.12, "road_white", center=(s * (5.0 + (half - 5.0) / 2), 0.025,
                                                                              2.85)))
        put(H.one("road", road, "road", LAYOUT), 0.0, zc)
        paths.append(([(-half, zc), (half, zc)], 8.0))
        for k in range(int(size // 12)):
            z = -half + 6.0 + k * 12.0
            if abs(z - zc) > 6.0:
                put(build("railway/prop", "telegraph_pole", k), 3.6, z)
        for s in (-1, 1):
            for z0_, z1_ in ((-half, zc - 4.0), (zc + 4.0, half)):
                put(build("railway/prop", "lineside_fence", length=z1_ - z0_), s * 5.0, z0_)
        put(build("railway/prop", "milepost"), -2.6, -half + 8.0)
        corridor = 6.0
        tiles = ("railway/ground", "verge")
    else:
        raise ValueError(variant)
    if corridor < half:
        paths.append(([(0.0, -half), (0.0, half)], corridor * 2))
    sc = scatter.scatter([trees, bushes], size, seed, keep, paths, tiles, f"railway_patch_{variant}_{seed}",
                         LAYOUT)
    for k, (model, pos, turn) in enumerate(later):
        asm.place(sc, model, pos, turn, name=f"feature_{k}")
    return sc


# --------------------------------------------------------------------------- register

_TRACK_PARAMS = {
    "length": Param(0.0, 0.0, 120.0, "straights, bridges and viaducts: metres (0: the piece's own)"),
    "radius": Param(40.0, 8.0, 400.0, "curves: radius in metres"),
    "angle": Param(22.5, 5.0, 90.0, "curves: how far round, in degrees"),
    "hand": Param("left", choices=["left", "right"], doc="which way curves and switches bend"),
    "gauge": Param(GAUGE, 0.6, 1.7, "between the rails, metres"),
    "concrete": Param(False, doc="concrete sleepers instead of timber"),
    "bare": Param(False, doc="buffer stops, crossings, bridges and portals: without their own track"),
    "height": Param(10.0, 2.0, 40.0, "viaducts: how tall the piers are"),
}
register("railway", "track", track, TRACK, ("railway", "track", "rail"), LAYOUT, clips=track_clips,
         params=_TRACK_PARAMS,
         doc="straight, curve, switch, diamond, buffer stop, level crossing, girder bridge, viaduct, tunnel portal")
register("railway", "loco", loco, LOCOS, ("railway", "vehicle", "train"), LAYOUT, clips=loco_clips,
         params={"livery": Param("auto", doc="a livery colour from the atlas, or auto")},
         doc="steam tank and express engines, a tender, diesel shunter and mainline, electric, handcar")
register("railway", "car", car, CARS, ("railway", "vehicle", "train"), LAYOUT, clips=car_clips,
         params={"load": Param(-1.0, -1.0, 1.0, "how full (0..1; -1 from the seed)"),
                 "livery": Param("auto", doc="a livery colour from the atlas, or auto")},
         doc="coach, carriage, boxcar, open wagon, flatcar, log car, tanker, hopper, brake van")
register("railway", "train", train, TRAINS, ("railway", "vehicle", "train"), LAYOUT, clips=train_clips,
         params={"cars": Param(0, 0, 16, "carriages or wagons behind the engine (0: from the seed)")},
         doc="whole trains coupled up: local, express, freight, shunting, intercity, electric")
register("railway", "station", station, STATION, ("railway", "building"), LAYOUT,
         params={"length": Param(0.0, 0.0, 120.0, "platforms, canopies, footbridge span, shed depth (0: own)"),
                 "width": Param(4.0, 2.5, 10.0, "platform width")},
         doc="platform, canopy, station house, signal box, water tower, footbridge, engine shed")
register("railway", "prop", prop, PROPS, ("railway", "prop"), LAYOUT, clips=prop_clips,
         params={"length": Param(0.0, 0.0, 60.0, "lineside fence length (0: 8 m)")},
         doc="signals, crossing signs, boards, platform furniture, water crane, coal, stacks, poles, fences")
register("railway", "ground", ground, GROUNDS, ("railway", "tile"), LAYOUT)
register("railway", "patch", patch, PATCHES, ("railway", "scatter"), LAYOUT,
         doc="a station, a yard, a junction and a country line on 8 m ground tiles",
         params={"size": Param(48.0, 32.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer trees than usual")})
