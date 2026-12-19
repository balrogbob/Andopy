"""Frost kit: snow-laden trees, ice formations, snow drifts and forts, an
Arctic camp (igloo, hide tent, sled, an ice-fishing hole), Arctic animals,
snow and ice ground tiles and scattered tundra, snowy forest, glacier,
frozen lake and ice field patches (atlas layout "frost", which the Norse
kit shares; the animals are on the "folk" atlas with the other beasts).

Models stand on y = 0 centred on the origin; meta has height and footprint
(radius). Trees hang their crowns on a "crown" part that rocks in "sway",
the campfire flickers in "burn" and the ice-fishing rod twitches in "fish".
Snow walls run along +x from x = 0 with end_a / end_b sockets. Animals are
procibattle.beast rigs with idle, walk, run, attack, hit and die clips.
Ground tiles are 8 x 8 m, top surface at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import beast, scatter
from .. import shapes as S
from ..mesh import (Mesh, box, cross, cylinder, flat_poly, length, rot_x, rot_y, rot_z, scale, sphere, sub, translate,
                    uv_density)
from ..props import displace
from ..registry import Param, register
from . import houses as H
from . import nature as N

LAYOUT = "frost"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("frost", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def meta_size(m):
    """height and footprint (a radius) from every part, in model space."""
    lo, hi = [1e9] * 3, [-1e9] * 3
    for name, part in m.parts.items():
        if part.mesh is None or not part.mesh.tris:
            continue
        a, b = part.mesh.transformed(m.world_matrix(name)).bounds()
        lo = [min(lo[i], a[i]) for i in range(3)]
        hi = [max(hi[i], b[i]) for i in range(3)]
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    return m


def one(name, mesh_, kind, collide=True, layout=LAYOUT, **meta):
    m = H.one(name, mesh_, kind, layout, **meta)
    meta_size(m)
    if collide:
        lo, hi = mesh_.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.8, 0.0, lo[2] * 0.8), (hi[0] * 0.8, hi[1], hi[2] * 0.8))
    return m


def recolour(mesh, pick):
    """A copy of mesh with each face's material set to pick(centre, normal_y, material)."""
    out = Mesh()
    for a, b, c, ua, ub, uc, mat in mesh.tris:
        ctr = tuple((a[i] + b[i] + c[i]) / 3 for i in range(3))
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        ln = math.sqrt(sum(x * x for x in n)) or 1.0
        out.tris.append((a, b, c, ua, ub, uc, pick(ctr, n[1] / ln, mat)))
    return out


def snowed(mesh, mat="snow", up=0.55):
    """Snow settles on faces that look up."""
    return recolour(mesh, lambda c, ny, m: mat if ny > up else m)


def upper(mesh, y=0.0):
    """Only the faces above y (a dome's top half, an arch's top)."""
    out = Mesh()
    out.tris = [t for t in mesh.tris if (t[0][1] + t[1][1] + t[2][1]) / 3 >= y - 1e-6]
    return out


def floor(mesh, y=-0.04):
    """Press anything below y up onto it: ice and snow that would poke through the ground sit on it instead.
    Triangles pressed flat into a line are dropped."""
    out = Mesh()
    lift = lambda p: (p[0], max(p[1], y), p[2])  # noqa: E731
    for a, b, c, ua, ub, uc, mat in mesh.tris:
        a, b, c = lift(a), lift(b), lift(c)
        if length(cross(sub(b, a), sub(c, a))) > 1e-9:
            out.tris.append((a, b, c, ua, ub, uc, mat))
    return out


def fin(m, pts, mat):
    m.poly(list(pts), mat)
    m.poly(list(reversed(pts)), mat)
    return m


def torus(R, r, mat, sides=14, tube=6, y=0.0):
    pts = [(R * math.cos(TAU * k / sides), y, R * math.sin(TAU * k / sides)) for k in range(sides + 1)]
    return N.limb(pts, [r] * len(pts), mat, tube, caps=False)


def campfire(rng, m, y=0.0):
    """A ring of stones, crossed logs and a flame part; returns the flame mesh."""
    for k in range(8):
        a = TAU * k / 8
        m.merge(N.rock(rng, 0.12, "stone", 0.6, c=(math.cos(a) * 0.45, math.sin(a) * 0.45)), translate(0.0, y, 0.0))
    for k in range(3):
        a = TAU * k / 3
        m.merge(cylinder(0.06, 0.06, 0.7, "logs", 6, "x").transformed(translate(0.0, y + 0.08, 0.0), rot_y(a),
                                                                       rot_z(0.15)))
    flame = Mesh()
    N.fire(flame, 0.0, 0.18)
    return flame


# --------------------------------------------------------------------------- trees

TREES = ["snowy_pine", "snowy_spruce", "frozen_birch", "dead", "krummholz"]


def tree(variant="snowy_pine", seed=0, height=0.0):
    """Trees of the snowline: conifers whose tiers carry snow, a bare birch
    rimed with frost, a dead snag and a wind-stunted krummholz. height 0
    picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = _model(f"frost_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    base_h = {"snowy_pine": 9.0, "snowy_spruce": 11.0, "frozen_birch": 7.0, "dead": 6.0, "krummholz": 2.0}[variant]
    h = height or base_h * rng.uniform(0.8, 1.2)
    with uv_density(1.0):
        if variant in ("snowy_pine", "snowy_spruce", "krummholz"):
            spruce = variant == "snowy_spruce"
            low = variant == "krummholz"
            t, top = N.trunk(h * (0.7 if low else 1.0), 0.22 * h / 9 + 0.06, 0.06, rng, "bark_dark",
                             0.3 if low else 0.04, 3, 6, 0.3)
            b.merge(t)
            tiers = 3 if low else (6 if spruce else 4)
            r0 = (0.55 if spruce else 0.45) * h * (0.9 if low else 0.38)
            for k in range(tiers):
                f = k / tiers
                y = h * (0.15 + 0.82 * f) if not low else h * (0.2 + 0.6 * f)
                r = r0 * (1 - f * 0.85)
                th = h * (0.32 if spruce else 0.28) * (1 - f * 0.3)
                tier = N.cone(r, th, y, "snow_pine" if spruce else "pine_dark", 9, droop=r * 0.25, rng=rng,
                              cap="pine_dark")
                if low:
                    tier = tier.transformed(scale(1.5, 1.0, 1.15))
                crown.merge(snowed(tier, "snow", 0.8))
                crown.merge(N.snowcap((0.0, 0.0), r * 0.55, y + th * 0.35, th * 0.18, 8))
            pivot = (0.0, h * 0.3, 0.0)
        elif variant == "frozen_birch":
            t, top = N.trunk(h, 0.14, 0.05, rng, "bark_birch", 0.1, 4, 7)
            b.merge(t)
            for _ in range(rng.randrange(7, 11)):                     # bare branches furred with frost
                y = rng.uniform(0.35, 0.95) * h
                a = rng.uniform(0, TAU)
                L = rng.uniform(0.8, 1.8) * (1.1 - y / h)
                path = [(0.0, y, 0.0), (math.cos(a) * L * 0.5, y + L * 0.35, math.sin(a) * L * 0.5),
                        (math.cos(a) * L, y + L * 0.8, math.sin(a) * L)]
                crown.merge(N.limb(path, [0.04, 0.025, 0.008], "frost", 4))
                for _ in range(2):
                    p = path[rng.randrange(1, 3)]
                    a2 = a + rng.uniform(-0.9, 0.9)
                    crown.merge(N.limb([p, (p[0] + math.cos(a2) * 0.4, p[1] + 0.35, p[2] + math.sin(a2) * 0.4)],
                                       [0.015, 0.004], "frost", 3))
            pivot = (0.0, h * 0.4, 0.0)
        elif variant == "dead":
            t, top = N.trunk(h, 0.2, 0.07, rng, "weathered", 0.08, 4, 7)
            b.merge(snowed(t, "snow", 0.8))
            for _ in range(rng.randrange(3, 6)):
                y = rng.uniform(0.4, 0.9) * h
                a = rng.uniform(0, TAU)
                L = rng.uniform(0.6, 1.4)
                crown.merge(snowed(N.limb([(0.0, y, 0.0), (math.cos(a) * L, y + L * 0.3, math.sin(a) * L)],
                                          [0.06, 0.015], "weathered", 4), "snow", 0.6))
            pivot = (0.0, h * 0.5, 0.0)
        else:
            raise ValueError(variant)
        b.merge(N.snowcap((0.0, 0.0), 0.7 if variant != "krummholz" else 1.2, 0.0, 0.12, 8))  # snow round the foot
    N.sway(m, crown, pivot, 0.03)
    meta_size(m)
    r = 0.22 * h / 9 + 0.06 if variant != "frozen_birch" else 0.14
    m.meta["trunk_radius"] = round(r, 3)
    asm.box_collider(m, "body", (-r, 0.0, -r), (r, min(h, 4.0), r))
    return m


def tree_clips(variant, seed):
    return asm.joint_clips(lambda: tree(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- ice

ICE = ["iceberg", "ice_spikes", "ice_arch", "frozen_waterfall", "ice_boulder", "seracs"]


def ice(variant="iceberg", seed=0):
    """Ice formations, glassy blue with snow on what faces up. The iceberg
    is what shows above the water line (y = 0)."""
    rng = _rng("ice", variant, seed)
    m = Mesh()
    with uv_density(0.8):
        if variant == "iceberg":
            r = rng.uniform(4.0, 7.0)
            berg = sphere(r, "blue_ice", 4, 9, (0.0, 0.0, 0.0), (1.0, rng.uniform(0.6, 1.1), rng.uniform(0.7, 1.0)))
            berg = upper(displace(berg, rng, r * 0.18), 0.0)
            m.merge(snowed(berg, "snow_drift", 0.7))
            for _ in range(rng.randrange(1, 3)):                     # a pinnacle or two
                c = (rng.uniform(-r * 0.4, r * 0.4), rng.uniform(-r * 0.3, r * 0.3))
                hh = rng.uniform(2.0, 4.0)
                spike = displace(N.cone(r * 0.3, hh, r * 0.5, "glacier", 6, c), rng, 0.3)
                m.merge(snowed(spike, "snow_drift", 0.75))
            flat_poly(N.oval(r * 1.05, r * 0.9, 12, rng, 0.1), 0.0, "frost", mesh=m)
        elif variant == "ice_spikes":
            for _ in range(rng.randrange(5, 9)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 1.2)
                base = (math.cos(a) * d, -0.05, math.sin(a) * d)
                hh = rng.uniform(1.0, 3.5) * (1.3 - d / 2)
                lean = rng.uniform(0.0, 0.3)
                tip = (base[0] + math.cos(a) * lean * hh, hh, base[2] + math.sin(a) * lean * hh)
                m.merge(N.limb([base, tip], [rng.uniform(0.15, 0.3), 0.01], rng.pick(["blue_ice", "icicle", "glacier"]),
                               6))
        elif variant == "ice_arch":
            span, rise = rng.uniform(5.0, 8.0), rng.uniform(3.5, 5.0)
            pts = [(-span / 2 + span * t, math.sin(math.pi * t) * rise, 0.0) for t in (i / 8 for i in range(9))]
            pts[0] = (pts[0][0], -0.05, 0.0)
            pts[-1] = (pts[-1][0], -0.05, 0.0)
            arch = N.limb(pts, [1.1, 0.9, 0.75, 0.65, 0.6, 0.65, 0.75, 0.9, 1.1], "blue_ice", 8)
            arch = displace(arch.transformed(scale(1.0, 1.0, 1.4)), rng, 0.12)
            m.merge(snowed(arch, "snow", 0.7))
        elif variant == "frozen_waterfall":
            h = rng.uniform(5.0, 8.0)
            cliff = box(6.0, h, 2.5, "rock", center=(0.0, h / 2, -1.25))
            m.merge(snowed(displace(cliff, rng, 0.3), "snow", 0.6))
            for _ in range(rng.randrange(14, 22)):                   # the frozen fall: hanging columns of ice
                x = rng.uniform(-1.6, 1.6)
                top = (x, h + 0.1, rng.uniform(0.0, 0.2))
                bot_y = rng.uniform(0.0, h * 0.5) if rng.random() < 0.35 else -0.04
                m.merge(N.limb([top, (x * 1.05, (h + bot_y) / 2, 0.35), (x, bot_y, 0.3)],
                               [rng.uniform(0.18, 0.35), rng.uniform(0.15, 0.3), 0.05 if bot_y > 0 else 0.3],
                               rng.pick(["icicle", "blue_ice"]), 6))
            flat_poly(N.oval(2.4, 1.6, 12, rng, 0.1, c=(0.0, 1.4)), 0.02, "frozen_lake", mesh=m)
        elif variant == "ice_boulder":
            r = rng.uniform(0.6, 1.4)
            m.merge(snowed(N.rock(rng, r, "blue_ice", 0.7, 0.18, 0.04), "snow", 0.7))
        elif variant == "seracs":
            for _ in range(rng.randrange(4, 7)):
                c = (rng.uniform(-3.0, 3.0), rng.uniform(-2.0, 2.0))
                w, hh = rng.uniform(1.0, 2.2), rng.uniform(2.5, 6.0)
                blk = box(w, hh, w * rng.uniform(0.7, 1.2), "glacier", center=(0.0, hh / 2 - 0.05, 0.0))
                blk = displace(blk.transformed(rot_y(rng.uniform(0, TAU)), rot_z(rng.uniform(-0.15, 0.15))), rng, 0.15)
                m.merge(snowed(N.seat(blk, 0.04), "snow_drift", 0.6), translate(c[0], 0.0, c[1]))
        else:
            raise ValueError(variant)
    return one(f"frost_ice_{variant}_{seed}", floor(m), "ice", collide=variant != "ice_spikes")


# --------------------------------------------------------------------------- snow

SNOW = ["drift", "mound", "snowman", "snow_wall", "snow_fort", "snow_angel"]


def snow(variant="drift", seed=0, length=0.0):
    """Snow shapes. snow_wall runs along +x from x = 0 for `length` metres
    (0: 4 m) with end_a / end_b sockets; the fort is a ring of them."""
    rng = _rng("snow", variant, seed)
    m = _model(f"frost_snow_{variant}_{seed}", "terrain")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant in ("drift", "mound"):
            rx, rz = (rng.uniform(2.5, 4.0), rng.uniform(1.0, 1.6)) if variant == "drift" else (rng.uniform(1.0, 2.0),) * 2
            hh = rng.uniform(0.5, 1.0) if variant == "drift" else rng.uniform(0.4, 0.9)

            def height(x, z, rx=rx, rz=rz, hh=hh):
                d = (x / rx) ** 2 + (z / rz) ** 2
                lean = 1.0 + (0.35 * x / rx if variant == "drift" else 0.0)     # the windward slope is gentle
                return max(0.0, hh * (1 - d) * lean)
            N.heightfield(rx * 2.1, rz * 2.1, 12, 8, height, "snow_drift", m=b)
        elif variant == "snowman":
            y = 0.0
            for k, r in enumerate((0.45, 0.33, 0.24)):
                r *= rng.uniform(0.9, 1.1)
                b.merge(sphere(r, "snow", 4, 9, (0.0, y + r * 0.9, 0.0)))
                y += r * 1.75
                if k == 1:                                            # buttons and stick arms
                    for j in range(3):
                        b.merge(sphere(0.03, "char", 2, 4, (0.0, y - r * 1.75 + r * (0.6 + 0.45 * j), r * 0.98)))
                    for s in (-1, 1):
                        sh = (s * r * 0.9, y - r * 0.6, 0.0)
                        b.merge(N.limb([sh, (s * (r + 0.4), sh[1] + 0.25, 0.05), (s * (r + 0.55), sh[1] + 0.45, 0.0)],
                                       [0.02, 0.015, 0.005], "bark", 4))
            hy = y - 0.24 * 0.9
            for s in (-1, 1):
                b.merge(sphere(0.025, "char", 2, 4, (s * 0.08, hy + 0.06, 0.21)))
            b.merge(N.limb([(0.0, hy, 0.2), (0.0, hy - 0.01, 0.38)], [0.03, 0.004], "hide", 5))   # a carrot-ish nose
            b.merge(torus(0.22, 0.05, "cloth_red", 12, 5, y - 0.24 * 1.75 - 0.02))                # the scarf
            b.merge(cylinder(0.16, 0.16, 0.22, "char", 8, "y", (0.0, y + 0.05, 0.0)))               # the hat
            b.merge(cylinder(0.24, 0.24, 0.02, "char", 10, "y", (0.0, y - 0.06, 0.0)))
        elif variant in ("snow_wall", "snow_fort"):
            def wall(L):
                w = Mesh()
                n = max(1, round(L / 0.8))
                for j in range(3):
                    for k in range(n):
                        x0, x1 = L * k / n, L * (k + 1) / n
                        off = 0.2 if j % 2 else 0.0
                        x0, x1 = min(L, x0 + off), min(L, x1 + off)
                        if x1 - x0 > 0.1:
                            w.merge(box(x1 - x0 - 0.03, 0.38, 0.55, "snow_block", center=((x0 + x1) / 2, 0.19 + j * 0.4,
                                                                                            0.0)))
                return w
            if variant == "snow_wall":
                L = length or 4.0
                b.merge(wall(L))
                H.run_sockets(m, L)
                m.meta["length"] = L
            else:
                r = rng.uniform(2.5, 3.5)
                sides = 7
                for k in range(sides):
                    if k == 0:
                        continue                                      # the gap is the way in
                    a0, a1 = TAU * k / sides, TAU * (k + 1) / sides
                    p0 = (math.cos(a0) * r, math.sin(a0) * r)
                    p1 = (math.cos(a1) * r, math.sin(a1) * r)
                    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                    b.merge(wall(L).transformed(translate(p0[0], 0.0, p0[1]), rot_y(-ang)))
                for _ in range(rng.randrange(4, 8)):                  # a pile of snowballs
                    b.merge(sphere(0.09, "snow", 2, 6, (rng.uniform(-0.5, 0.5), 0.09, rng.uniform(-0.5, 0.5))))
        elif variant == "snow_angel":
            flat_poly(N.oval(1.3, 1.4, 14, rng, 0.08), 0.03, "snow", mesh=b)
            for s in (-1, 1):                                         # the wings swept in the snow
                fin(b, [(0.0, 0.035, 0.3), (s * 0.85, 0.035, 0.5), (s * 0.8, 0.035, -0.1)], "packed_snow")
                fin(b, [(s * 0.1, 0.035, -0.3), (s * 0.4, 0.035, -0.95), (s * 0.15, 0.035, -0.95)], "packed_snow")
            flat_poly(N.oval(0.18, 0.2, 8, c=(0.0, 0.62)), 0.036, "packed_snow", mesh=b)
            flat_poly([(-0.22, 0.4), (0.22, 0.4), (0.18, -0.3), (-0.18, -0.3)], 0.036, "packed_snow", mesh=b)
        else:
            raise ValueError(variant)
    meta_size(m)
    if variant in ("snow_wall", "snow_fort", "snowman"):
        lo, hi = b.bounds()
        asm.box_collider(m, "body", lo, hi)
    return m


# --------------------------------------------------------------------------- camp

CAMP = ["igloo", "hide_tent", "sled", "ski_rack", "ice_hole", "campfire", "cairn", "supply_cache", "signpost"]


def camp(variant="igloo", seed=0):
    """An Arctic camp. The campfire flickers in "burn"; the ice-fishing
    hole's rod twitches in "fish"."""
    rng = _rng("camp", variant, seed)
    m = _model(f"frost_camp_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "igloo":
            r = rng.uniform(1.6, 2.1)
            dome = sphere(r, "snow_block", 5, 14, (0.0, 0.0, 0.0), hemisphere=True)
            b.merge(dome)
            tunnel = floor(upper(cylinder(0.6, 0.6, 1.4, "snow_block", 10, "z", (0.0, 0.0, r + 0.4)), 0.0))
            b.merge(tunnel)
            fin(b, [(-0.5, 0.0, r + 1.11), (0.5, 0.0, r + 1.11), (0.4, 0.45, r + 1.11), (0.0, 0.55, r + 1.11),
                    (-0.4, 0.45, r + 1.11)], "char")
            b.merge(N.snowcap((0.0, 0.0), r + 0.6, 0.0, 0.15, 12))
            asm.add_socket(m, "door", (0.0, 0.0, r + 1.1), (0.0, 0.0, 1.0), part="body", kind="door")
        elif variant == "hide_tent":
            h, r = 2.6, 1.8
            poles = [(math.cos(TAU * k / 7) * r, math.sin(TAU * k / 7) * r) for k in range(7)]
            for p in poles:                                           # poles poking out at the top
                b.merge(N.limb([(p[0], 0.0, p[1]), (-p[0] * 0.15, h + 0.5, -p[1] * 0.15)], [0.04, 0.03], "oak", 4))
            cover = S.lathe([(r, 0.0), (r * 0.35, h * 0.75), (0.12, h)], 7, "hide", caps=False)
            b.merge(cover)
            fin(b, [(r * 0.9, 0.01, -0.45), (r * 0.9, 0.01, 0.45), (r * 0.62, 1.3, 0.0)], "char")
            b.merge(box(1.2, 0.04, 0.9, "fur_rug", center=(r + 0.9, 0.02, 0.0)))
        elif variant == "sled":
            L = rng.uniform(1.8, 2.4)
            for s in (-0.35, 0.35):                                   # runners curling up at the front
                b.merge(N.limb([(s, 0.04, -L / 2), (s, 0.04, L / 2 - 0.3), (s, 0.2, L / 2), (s, 0.45, L / 2 - 0.05)],
                               [0.03] * 4, "oak", 4))
                for z in (-L / 3, 0.0, L / 3):
                    b.merge(cylinder(0.025, 0.025, 0.25, "oak", 4, "y", (s, 0.17, z)))
            b.merge(box(0.85, 0.05, L * 0.85, "planks", center=(0.0, 0.32, -0.05)))
            b.merge(box(0.7, 0.35, L * 0.5, "canvas", center=(0.0, 0.52, -0.15)))
            for z in (-0.5, 0.1):
                b.merge(torus(0.38, 0.02, "rope", 8, 3).transformed(translate(0.0, 0.52, z), rot_z(math.pi / 2),
                                                                     scale(1.0, 0.5, 1.0)))
            b.merge(N.limb([(0.0, 0.3, L / 2), (0.0, 0.25, L / 2 + 1.2)], [0.015, 0.015], "rope", 3))
        elif variant == "ski_rack":
            for x in (-0.9, 0.9):
                b.merge(cylinder(0.05, 0.05, 1.5, "oak", 6, "y", (x, 0.75, 0.0)))
            b.merge(cylinder(0.04, 0.04, 2.0, "oak", 6, "x", (0.0, 1.4, 0.0)))
            for k in range(rng.randrange(3, 6)):
                x = -0.7 + 0.32 * k
                b.merge(box(0.08, 1.9, 0.02, rng.pick(["oak", "dark_wood"]), center=(x, 0.95, 0.12)).transformed(
                    rot_x(0.12)))
                b.merge(cylinder(0.012, 0.012, 1.3, "metal", 4, "y", (x + 0.12, 0.65, 0.14)))
        elif variant == "ice_hole":
            flat_poly(N.oval(1.6, 1.6, 14, rng, 0.08), 0.03, "frozen_lake", mesh=b)
            flat_poly(N.oval(0.35, 0.35, 10), 0.035, "water", mesh=b)
            b.merge(torus(0.38, 0.05, "frost", 12, 4, 0.04))
            b.merge(box(0.35, 0.4, 0.3, "oak", center=(-0.7, 0.2, 0.0)))          # a stool
            b.merge(box(0.4, 0.3, 0.3, "weathered", center=(-0.6, 0.15, 0.6)))    # the catch box
            rod = Mesh()
            rod.merge(N.limb([(0.0, 0.0, 0.0), (0.55, 0.25, 0.0)], [0.015, 0.006], "oak", 4))
            rod.merge(N.limb([(0.55, 0.25, 0.0), (0.6, -0.2, 0.0)], [0.002, 0.002], "rope", 3))
            m.add("rod", rod, offset=(-0.55, 0.45, 0.0), parent="body")
            H.joint(m, "rod", "z", -0.08, 0.12)
        elif variant == "campfire":
            flame = campfire(rng, b)
            m.add("flame", flame, parent="body")
            H.joint(m, "flame", "y", 0.0, TAU, spin=TAU / 3)
            for k in range(2):
                a = rng.uniform(0, TAU)
                b.merge(box(0.7, 0.3, 0.3, "logs", center=(math.cos(a) * 1.0, 0.15, math.sin(a) * 1.0)).transformed(
                    rot_y(a)))
            asm.add_socket(m, "light", (0.0, 0.4, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "cairn":
            y = 0.0
            for k in range(rng.randrange(4, 7)):
                r = 0.45 * (1 - k * 0.12)
                stone = N.rock(rng, r, rng.pick(["stone", "rock", "moss_stone"]), 0.45, 0.12, 0.0)
                lo, hi = stone.bounds()
                b.merge(snowed(stone, "snow", 0.8), translate(rng.uniform(-0.05, 0.05), y - 0.03, 0.0))
                y += (hi[1] - lo[1]) * 0.85
        elif variant == "supply_cache":
            b.merge(box(0.9, 0.7, 0.7, "crate", center=(-0.4, 0.35, 0.0)))
            b.merge(box(0.7, 0.55, 0.6, "crate", center=(0.5, 0.27, 0.1)))
            b.merge(S.lathe([(0.0, 0.0), (0.28, 0.0), (0.32, 0.4), (0.28, 0.8), (0.0, 0.8)], 10, "barrel"),
                    translate(0.1, 0.0, -0.7))
            tarp = [(-0.95, 0.75, -0.4), (0.9, 0.6, -0.4), (0.95, 0.58, 0.45), (-0.9, 0.73, 0.45)]
            b.poly(tarp, "canvas", outward=(0.0, 0.0, 0.0))
            b.merge(N.snowcap((-0.3, 0.0), 0.5, 0.74, 0.08, 7))
        elif variant == "signpost":
            b.merge(cylinder(0.06, 0.07, 2.2, "weathered", 6, "y", (0.0, 1.1, 0.0)))
            for k in range(rng.randrange(2, 4)):
                a = rng.uniform(0, TAU)
                arm = box(0.9, 0.18, 0.04, "oak", center=(0.5, 0.0, 0.0))
                b.merge(snowed(arm.transformed(translate(0.0, 1.9 - 0.3 * k, 0.0), rot_y(a)), "snow", 0.8))
            b.merge(N.snowcap((0.0, 0.0), 0.4, 0.0, 0.1, 7))
        else:
            raise ValueError(variant)
    meta_size(m)
    if variant in ("igloo", "hide_tent", "supply_cache", "cairn"):
        lo, hi = b.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.8, 0.0, lo[2] * 0.8), (hi[0] * 0.8, hi[1], hi[2] * 0.8))
    return m


def camp_clips(variant, seed):
    if variant == "campfire":
        return asm.joint_clips(lambda: camp(variant, seed), 6, 12, "burn")
    if variant == "ice_hole":
        return asm.joint_clips(lambda: camp(variant, seed), 8, 6, "fish")
    return H.idle(lambda: camp(variant, seed))


# --------------------------------------------------------------------------- animals

ANIMALS = {
    "polar_bear": ("quad", dict(length=1.7, shoulder=1.15, chest=(0.36, 0.4), hips=(0.34, 0.38), tuck=0.05, neck=0.45,
                                neck_r=0.17, neck_angle=0.25, head=0.36, head_r=0.14, snout=0.2, snout_r=0.08,
                                leg_r=0.1, paw=0.15, stance="straight", ears="round", ear=0.07, tail="thin",
                                tail_len=0.12, tail_r=0.05, coat="fur_white", belly="fur_white", eyes="paint_black"),
                   ["fur_white"], ("growl", "growl", "growl", "growl"), (2.2, 6.0)),
    "snow_wolf": ("quad", dict(length=1.1, shoulder=0.8, coat="fur_white", belly="fur_white", eyes="eye_yellow"),
                  ["fur_white", "fur_grey", "fur_white"], ("howl", "growl", "growl", "howl"), (1.6, 8.0)),
    "reindeer": ("quad", dict(length=1.5, shoulder=1.15, chest=(0.24, 0.3), hips=(0.22, 0.27), tuck=0.2, neck=0.5,
                              neck_r=0.1, neck_angle=0.75, head=0.36, head_r=0.08, snout=0.16, snout_r=0.055,
                              leg_r=0.045, paw=0.07, stance="straight", ears="small", ear=0.09, tail="thin",
                              tail_len=0.12, tail_r=0.04, tail_lift=0.4, horns="antlers", horn=0.75, fangs=False,
                              hooves=True, mane=True, coat="fur_tawny", belly="fur_white", feet="horn",
                              eyes="paint_black", horn_mat="bone"),
                 ["fur_tawny", "fur_grey", "fur_dark"], ("snort", "snort", "bellow", "bellow"), (1.4, 7.0)),
    "arctic_fox": ("quad", dict(length=0.6, shoulder=0.34, chest=(0.075, 0.09), hips=(0.07, 0.08), neck=0.14,
                                neck_r=0.045, head=0.12, head_r=0.055, snout=0.08, snout_r=0.025, leg_r=0.02, paw=0.03,
                                ear=0.05, ears="round", tail_len=0.4, tail_r=0.055, tail_lift=-0.3, coat="fur_white",
                                belly="fur_white", eyes="paint_black"),
                   ["fur_white", "fur_white", "fur_grey"], ("squeak", "growl", "squeak", "squeak"), (1.2, 6.5)),
    "snow_hare": ("quad", dict(length=0.4, shoulder=0.26, chest=(0.08, 0.09), hips=(0.09, 0.1), tuck=0.0, neck=0.06,
                               neck_r=0.05, neck_angle=0.6, head=0.09, head_r=0.05, snout=0.04, snout_r=0.03,
                               leg_r=0.018, paw=0.05, ears="long", ear=0.12, tail="thin", tail_len=0.05,
                               tail_r=0.035, tail_lift=0.8, fangs=False, coat="fur_white", belly="fur_white",
                               eyes="paint_black"),
                  ["fur_white", "fur_tawny"], ("squeak", "squeak", "squeak", "squeak"), (1.5, 7.0)),
    "musk_ox": ("quad", dict(length=1.5, shoulder=1.1, chest=(0.36, 0.42), hips=(0.32, 0.36), tuck=0.0, neck=0.2,
                             neck_r=0.2, neck_angle=0.05, head=0.36, head_r=0.13, snout=0.16, snout_r=0.09,
                             leg_r=0.07, paw=0.1, stance="straight", ears="small", ear=0.05, tail="thin",
                             tail_len=0.1, tail_r=0.04, horns="ram", horn=0.32, fangs=False, hooves=True, mane=True,
                             coat="fur_dark", belly="fur_dark", feet="horn", eyes="paint_black", horn_mat="bone"),
                ["fur_dark", "fur_black"], ("bellow", "snort", "bellow", "bellow"), (1.2, 5.5)),
    "snow_owl": ("flyer", dict(body=(0.1, 0.11, 0.14), head=0.08, span=1.2, chord=0.26, hover=1.9, wing="bird",
                               ears=0.0, beak=0.04, tail=0.1, fangs=False, coat="fur_white", wing_mat="fur_white",
                               eyes="eye_yellow", beak_mat="paint_black", feet="paint_black"),
                 ["fur_white"], ("screech", "screech", "screech", "screech"), (0.0, 0.0)),
}


def animal(variant="polar_bear", seed=0):
    """Arctic animals on procibattle.beast rigs (in the "folk" atlas)."""
    rng = _rng("animal", variant, seed)
    plan, kw, coats, voice, speeds = ANIMALS[variant]
    cls = beast.Flyer if plan == "flyer" else beast.Quad
    spec = cls(**kw)
    spec.coat = rng.pick(coats)
    if plan == "quad" and variant != "reindeer":
        spec.belly = spec.coat if spec.coat != "fur_tawny" else "fur_white"
    spec = spec.scaled(rng.uniform(0.9, 1.1))
    m = (beast.flyer if plan == "flyer" else beast.quadruped)(spec, f"frost_{variant}_{seed}")
    beast._finish(m)
    names = ("alert", "attack", "hurt", "die")
    m.meta.update(kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)})
    if speeds[0]:
        m.meta.update(walk_speed=speeds[0], run_speed=speeds[1])
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["snow", "packed_snow", "drift", "ice", "frozen_lake", "tundra", "snow_rock", "permafrost"]


def ground(variant="snow", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"snow": "snow", "packed_snow": "packed_snow", "drift": "snow_drift", "ice": "blue_ice",
           "frozen_lake": "frozen_lake", "tundra": "tundra_scrub", "snow_rock": "snow_rock",
           "permafrost": "permafrost"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant in ("snow", "drift", "frozen_lake", "ice") else 2.0)
        if variant == "tundra":
            for _ in range(rng.randrange(6, 12)):
                m.merge(N.tuft(rng, 6, 0.15, 0.15, rng.pick(["dry_grass", "lichen", "moss"]), 0.015, 0.4,
                               c=(rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))), translate(0.0, 0.05, 0.0))
        elif variant == "snow_rock":
            for _ in range(rng.randrange(3, 6)):
                stone = N.rock(rng, rng.uniform(0.15, 0.4), "rock", 0.5, 0.15, -0.02, 2, 6,
                               c=(rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5)))
                m.merge(snowed(stone, "snow", 0.6))
    return H.one(f"frost_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


PATCHES = ["tundra", "snow_forest", "glacier", "frozen_lake", "ice_field"]


def _patch_layers(variant, density):
    L = scatter.Layer
    dens = min(1.0, density)
    if variant == "tundra":
        return [L("frost/ice", {"ice_boulder": 1}, 10.0, 0.3 * dens, 0.0, 1.2, 2),
                L("frost/camp", {"cairn": 1}, 14.0, 0.2 * dens, 0.0, 0.6, 2),
                L("frost/tree", {"krummholz": 2, "dead": 1}, 7.0, 0.4 * dens, 0.4, 0.6, 3),
                L("frost/snow", {"drift": 2, "mound": 2}, 7.0, 0.4 * dens, 0.2, 2.0, 3, turn=False)]
    if variant == "snow_forest":
        return [L("frost/tree", {"snowy_pine": 3, "snowy_spruce": 3, "frozen_birch": 1, "dead": 0.3}, 5.0,
                  0.85 * dens, 0.5, 0.7, 4),
                L("frost/snow", {"mound": 2, "drift": 1}, 6.0, 0.35 * dens, -0.3, 1.5, 3, turn=False),
                L("frost/tree", {"krummholz": 1}, 4.0, 0.3 * dens, -0.4, 0.6, 2)]
    if variant == "glacier":
        return [L("frost/ice", {"seracs": 2, "ice_spikes": 2, "ice_boulder": 2}, 7.0, 0.7 * dens, 0.4, 2.0, 3,
                  inset=3.5),
                L("frost/ice", {"ice_arch": 1}, 20.0, 0.3 * dens, 0.0, 3.5, 1, inset=4.0),
                L("frost/snow", {"drift": 2}, 6.0, 0.4 * dens, 0.0, 2.0, 3, turn=False)]
    if variant == "frozen_lake":
        return [L("frost/camp", {"ice_hole": 2}, 9.0, 0.35 * dens, 0.3, 1.5, 3),
                L("frost/ice", {"ice_boulder": 1}, 10.0, 0.2 * dens, 0.0, 1.2, 2),
                L("frost/snow", {"drift": 1, "mound": 1}, 8.0, 0.2 * dens, 0.0, 2.0, 2, turn=False)]
    if variant == "ice_field":
        return [L("frost/ice", {"ice_spikes": 2, "ice_boulder": 3}, 6.0, 0.6 * dens, 0.4, 1.4, 3),
                L("frost/snow", {"drift": 3}, 6.0, 0.5 * dens, 0.0, 2.0, 3, turn=False)]
    raise ValueError(variant)


def patch(variant="snow_forest", seed=0, size=32.0, density=1.0):
    """A square of snow or ice scattered with the kit, size metres a side
    (rounded to the 8 m ground tiles). frozen_lake: ice in the middle, snow
    round the edge; ice_field: mostly bare blue ice."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2

    def lake(i, j, x, z):
        edge = max(abs(x), abs(z)) > half - scatter.TILE
        return ("frost/ground", "snow" if edge else "frozen_lake")
    tiles = {"tundra": _mixed("tundra", "snow", seed), "snow_forest": _mixed("snow", "packed_snow", seed),
             "glacier": _mixed("drift", "ice", seed), "frozen_lake": lake if size >= 24 else ("frost/ground",
                                                                                              "frozen_lake"),
             "ice_field": _mixed("ice", "drift", seed)}[variant]
    extra, keep = [], []
    if variant == "tundra" and size >= 24:
        extra.append((camp("hide_tent", seed), (rng.uniform(-4, 4), rng.uniform(-4, 4)), rng.uniform(0, TAU)))
        keep.append((extra[-1][1][0], extra[-1][1][1], 4.0))
    layers = _patch_layers(variant, density)
    return scatter.scatter(layers, size, seed, keep, (), tiles, f"frost_patch_{variant}_{seed}", LAYOUT, extra)


def _mixed(a, b, seed):
    return lambda i, j, x, z: ("frost/ground", b if scatter.noise(x, z, 20.0, seed) > 0.55 else a)


_LEN = {"length": Param(0.0, 0.0, 30.0, "snow wall length in metres (0: 4 m)")}
register("frost", "tree", tree, TREES, ("frost", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="snowy pine and spruce, a frosted birch, a dead snag and a krummholz",
         params={"height": Param(0.0, 0.0, 30.0, "height in metres (0: from the seed)")})
register("frost", "ice", ice, ICE, ("frost", "ice", "rock"), LAYOUT,
         doc="an iceberg, ice spikes, an ice arch, a frozen waterfall, an ice boulder and seracs")
register("frost", "snow", snow, SNOW, ("frost", "terrain"), LAYOUT, params=_LEN,
         doc="drifts and mounds, a snowman, snow-block walls and a fort, a snow angel")
register("frost", "camp", camp, CAMP, ("frost", "prop"), LAYOUT, clips=camp_clips,
         doc="igloo, hide tent, sled, ski rack, ice-fishing hole, campfire, cairn, supply cache, signpost")
register("frost", "animal", animal, list(ANIMALS), ("frost", "animal", "creature"), "folk", clips=animal_clips,
         doc="polar bear, snow wolf, reindeer, arctic fox, snow hare, musk ox and a snow owl on beast rigs")
register("frost", "ground", ground, GROUNDS, ("frost", "tile"), LAYOUT)
register("frost", "patch", patch, PATCHES, ("frost", "scatter"), LAYOUT,
         doc="tundra, snowy forest, glacier, frozen lake and ice field on 8 m ground tiles",
         params={"size": Param(32.0, 8.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer items than usual")})
