"""Coast kit: fish, sea creatures, corals, seaweed, the seabed, shipwrecks,
beach props, piers and lighthouses, sea and shore ground tiles, and
scattered reef, kelp forest, beach, rocky shore and wreck site patches
(atlas layout "coast").

Models stand on y = 0 centred on the origin; meta has height and footprint
(radius). Fish and swimmers face +z with their bellies on y = 0 (lift them
to swim): tails, flukes, fins, flippers and wings are parts that beat in
the "swim" clip (the jellyfish "pulse", crabs and lobsters "scuttle", the
octopus "crawl"). Weed and kelp rock in "sway", the chest lid opens in
"open", the buoy bobs in "bob" and the lighthouse lamp turns in "beam".
Piers, jetties and breakwaters run along +x from x = 0 with end_a / end_b
sockets at deck height. Ground tiles are 8 x 8 m, top surface at y = 0.05.
Standard library only.
"""

import math

from .. import assembly as asm
from .. import scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, flat_poly, rot_x, rot_y, rot_z, scale, sphere, translate, uv_density
from ..props import displace
from ..registry import Param, register
from . import houses as H
from . import nature as N

LAYOUT = "coast"
TAU = N.TAU
CORALS_MATS = ["coral_red", "coral_pink", "coral_orange", "coral_purple", "coral_yellow"]


def _rng(*key):
    return N.rng_for("coast", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _meta(m):
    """height and footprint from every part's mesh (in model space)."""
    lo, hi = [1e9] * 3, [-1e9] * 3
    for name, part in m.parts.items():
        if part.mesh is None or not part.mesh.tris:
            continue
        a, b = part.mesh.transformed(m.world_matrix(name)).bounds()
        lo = [min(lo[i], a[i]) for i in range(3)]
        hi = [max(hi[i], b[i]) for i in range(3)]
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    return m


def _one(name, mesh_, kind, collide=True, **meta):
    m = H.one(name, mesh_, kind, LAYOUT, **meta)
    _meta(m)
    if collide:
        lo, hi = mesh_.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.8, 0.0, lo[2] * 0.8), (hi[0] * 0.8, hi[1], hi[2] * 0.8))
    return m


def _fin(m, pts, mat="fin"):
    """A thin fin: one polygon, both faces."""
    m.poly(list(pts), mat)
    m.poly(list(reversed(pts)), mat)
    return m


def _recolour(mesh, pick):
    """A copy of mesh with each face's material set to pick(centre, material)."""
    out = Mesh()
    for a, b, c, ua, ub, uc, mat in mesh.tris:
        ctr = tuple((a[i] + b[i] + c[i]) / 3 for i in range(3))
        out.tris.append((a, b, c, ua, ub, uc, pick(ctr, mat)))
    return out


def _belly(mesh, y, mat="fish_belly"):
    """Pale underneath: faces centred below y become mat."""
    return _recolour(mesh, lambda c, m: mat if c[1] < y else m)


def _torus(R, r, mat, sides=14, tube=6, y=0.0):
    pts = [(R * math.cos(TAU * k / sides), y, R * math.sin(TAU * k / sides)) for k in range(sides + 1)]
    return N.limb(pts, [r] * len(pts), mat, tube, caps=False)


def _spindle(L, d, w, mat, prof, sides=10):
    """A body of revolution along z (tail at -L/2, nose at +L/2), d tall and
    w wide; prof is [(t, f)] from tail (t = 0) to nose (t = 1), f the
    fraction of the half depth."""
    body = S.lathe([(d / 2 * f, L * t) for t, f in prof], sides, mat)
    return body.transformed(scale(w / d, 1.0, 1.0), translate(0.0, 0.0, -L / 2), rot_x(math.pi / 2))


FISH_PROFILE = [(0.0, 0.14), (0.12, 0.3), (0.3, 0.75), (0.5, 1.0), (0.7, 0.95), (0.85, 0.7), (0.95, 0.35),
                (1.0, 0.0)]


# --------------------------------------------------------------------------- fish

FISH = {
    # name: length, depth, width, skin, dorsal (x depth), tail (x depth)
    "reef": (0.22, 0.12, 0.05, "reef_stripes", 0.5, 0.7),
    "clownfish": (0.12, 0.06, 0.035, "clown_stripes", 0.45, 0.6),
    "angelfish": (0.22, 0.24, 0.035, "reef_stripes", 1.0, 0.6),
    "tuna": (1.8, 0.45, 0.34, "scales_blue", 0.4, 1.1),
    "cod": (0.9, 0.22, 0.16, "scales_green", 0.4, 0.8),
    "salmon": (0.8, 0.2, 0.12, "scales_red", 0.4, 0.8),
    "bream": (0.4, 0.18, 0.08, "scales_gold", 0.5, 0.8),
    "pufferfish": (0.3, 0.26, 0.26, "scales_gold", 0.2, 0.5),
    "swordfish": (2.6, 0.5, 0.36, "scales_silver", 0.9, 1.2),
    "flatfish": (0.5, 0.36, 0.06, "seabed", 0.0, 0.5),
}


def fish(variant="reef", seed=0):
    """Fish, nose to +z, belly on y = 0, the tail on its own part beating
    in "swim". reef fish come in three colours; pufferfish are spiny balls,
    swordfish carry a bill and flatfish lie flat with both eyes on top."""
    rng = _rng("fish", variant, seed)
    L, d, w, skin, dorsal, tail = FISH[variant]
    k = rng.uniform(0.85, 1.15)
    L, d, w = L * k, d * k, w * k
    if variant == "reef":
        skin = rng.pick(["reef_stripes", "scales_blue", "scales_gold", "scales_red"])
    m = _model(f"coast_{variant}_{seed}", "fish", swim_speed=round(L * 2.5, 2))
    b, t = Mesh(), Mesh()
    with uv_density(1.0 / max(L, 0.2)):
        if variant == "flatfish":                                     # a flat oval lying on the bottom
            cy = d * 0.08
            b.merge(_spindle(L, w * 2, d, skin, FISH_PROFILE).transformed(translate(0.0, cy, 0.0)))
            for s in (-0.25, 0.25):
                b.merge(sphere(L * 0.03, "fish_eye", 3, 6, (s * L * 0.12, cy + w * 0.6, L * 0.3)))
            fr = [(x * d * 0.55, cy, z * L * 0.5) for x, z in ((1, -0.6), (1.15, 0), (0.9, 0.6), (0, 0.85))]
            for sx in (-1, 1):                                        # the frill of fin round the edge
                _fin(b, [(sx * p[0], p[1], p[2]) for p in fr] + [(0.0, cy, -L * 0.3)], "fin")
            _fin(t, [(0.0, 0.0, 0.0), (d * 0.3 * tail, 0.0, -L * 0.18), (-d * 0.3 * tail, 0.0, -L * 0.18)])
            m.add("body", b)
            m.add("tail", t, offset=(0.0, cy, -L / 2 + 0.01), parent="body")
            H.joint(m, "tail", "x", -0.3, 0.3)
            return _meta(m)
        th = d * tail
        cy = max(d / 2, th * 0.55, d * (0.5 + dorsal) if variant == "angelfish" else 0.0) + 0.005
        if variant == "pufferfish":
            b.merge(_belly(sphere(d / 2, skin, 5, 10, (0.0, cy, 0.0)), cy - d * 0.2))
            for _ in range(28):                                       # spines
                u, a = rng.uniform(-0.8, 0.9), rng.uniform(0, TAU)
                n = (math.sqrt(1 - u * u) * math.cos(a), u, math.sqrt(1 - u * u) * math.sin(a))
                base = (n[0] * d * 0.47, cy + n[1] * d * 0.47, n[2] * d * 0.47)
                tip = (n[0] * d * 0.62, cy + n[1] * d * 0.62, n[2] * d * 0.62)
                b.merge(N.limb([base, tip], [d * 0.025, 0.002], "fin", 3))
            eye_z, eye_x, eye_y = d * 0.38, d * 0.22, cy + d * 0.1
        else:
            body = _spindle(L, d, w, skin, FISH_PROFILE, 12).transformed(translate(0.0, cy, 0.0))
            if variant == "clownfish":                                # three white bands
                body = _recolour(body, lambda c, m: "fish_belly" if any(abs(c[2] / L - z) < 0.06 for z in
                                                                         (0.28, 0.02, -0.26)) else m)
            elif skin != "reef_stripes":
                body = _belly(body, cy - d * 0.15)
            b.merge(body)
            eye_z, eye_x, eye_y = L * 0.34, w * 0.32, cy + d * 0.12
        er = max(d * 0.07, 0.008)
        for sx in (-1, 1):
            b.merge(sphere(er, "fish_eye", 3, 6, (sx * eye_x, eye_y, eye_z)))
        if dorsal:                                                    # dorsal and belly fins
            dz = L * 0.5 if variant != "pufferfish" else d
            _fin(b, [(0.0, cy + d * 0.42, dz * 0.25), (0.0, cy + d * (0.5 + dorsal), -dz * 0.05),
                     (0.0, cy + d * 0.45, -dz * 0.3)])
            if variant == "angelfish":
                _fin(b, [(0.0, cy - d * 0.42, dz * 0.1), (0.0, cy - d * (0.5 + dorsal), -dz * 0.2),
                         (0.0, cy - d * 0.4, -dz * 0.35)])
        for sx in (-1, 1):                                            # pectoral fins
            p = (sx * w * 0.45, cy - d * 0.1, L * 0.15 if variant != "pufferfish" else 0.0)
            _fin(b, [p, (p[0] + sx * d * 0.35, p[1] - d * 0.15, p[2] - d * 0.4), (p[0], p[1] - d * 0.05, p[2] - d * 0.3)])
        if variant == "swordfish":
            b.merge(cylinder(d * 0.06, 0.004, L * 0.45, "fin", 6, "z", (0.0, cy + d * 0.05, L / 2 + L * 0.2)))
        tz = L / 2 if variant != "pufferfish" else d / 2
        fork = 0.35 if variant in ("tuna", "swordfish") else 0.75
        _fin(t, [(0.0, 0.0, 0.0), (0.0, th / 2, -th * 0.7), (0.0, th * 0.1 * fork, -th * 0.45 * fork),
                 (0.0, -th / 2, -th * 0.7)])
        m.add("body", b)
        m.add("tail", t, offset=(0.0, cy, -tz + L * 0.02), parent="body")
        H.joint(m, "tail", "y", -0.35, 0.35)
    return _meta(m)


def fish_clips(variant, seed):
    return asm.joint_clips(lambda: fish(variant, seed), 8, 10, "swim")


# --------------------------------------------------------------------------- sea creatures

CREATURES = ["shark", "dolphin", "whale", "seal", "sea_turtle", "ray", "eel", "jellyfish", "octopus", "crab", "lobster",
             "starfish"]

_SHARK = [(0.0, 0.12), (0.15, 0.32), (0.35, 0.8), (0.55, 1.0), (0.75, 0.9), (0.9, 0.6), (1.0, 0.12)]
_DOLPHIN = [(0.0, 0.1), (0.15, 0.3), (0.4, 0.85), (0.6, 1.0), (0.8, 0.8), (0.9, 0.55), (0.95, 0.25), (1.0, 0.12)]
_WHALE = [(0.0, 0.08), (0.15, 0.3), (0.4, 0.85), (0.6, 1.0), (0.85, 0.95), (0.97, 0.7), (1.0, 0.3)]


def _swimmer(m, rng, L, d, w, skin, prof, mat_fin, dorsal, flukes, cy=None, flippers=0.35):
    """A shark, dolphin or whale: body, dorsal fin, pectoral flippers on
    their own parts, and a tail (upright, or flukes) beating in "swim"."""
    b, t = Mesh(), Mesh()
    cy = cy if cy is not None else d / 2 + 0.01
    body = _spindle(L, d, w, skin, prof, 12).transformed(translate(0.0, cy, 0.0))
    b.merge(body if skin in ("seal_fur",) else _belly(body, cy - d * 0.18))
    for sx in (-1, 1):
        b.merge(sphere(d * 0.04, "fish_eye", 3, 6, (sx * w * 0.36, cy + d * 0.05, L * 0.36)))
    if dorsal:
        _fin(b, [(0.0, cy + d * 0.45, L * 0.08), (0.0, cy + d * (0.5 + dorsal), -L * 0.08),
                 (0.0, cy + d * 0.46, -L * 0.12)], skin)
    m.add("body", b)
    for sx, side in ((-1, "l"), (1, "r")):
        f = Mesh()
        _fin(f, [(0.0, 0.0, 0.08 * L), (sx * d * flippers * 2, -d * 0.25, -L * 0.06), (0.0, 0.0, -0.04 * L)], skin)
        m.add(f"flipper_{side}", f, offset=(sx * w * 0.42, cy - d * 0.2, L * 0.18), parent="body")
        H.joint(m, f"flipper_{side}", "z", -0.15, 0.15)
    s = d * 0.6
    if flukes:                                                         # whale and dolphin flukes, flat
        for sx in (-1, 1):
            _fin(t, [(0.0, 0.0, 0.0), (sx * s, 0.0, -s * 0.55), (sx * s * 0.2, 0.0, -s * 0.35)], skin)
        axis = "x"
    else:                                                              # the shark's tall upper lobe
        _fin(t, [(0.0, 0.0, 0.0), (0.0, s * 0.9, -s * 0.8), (0.0, 0.0, -s * 0.25), (0.0, -s * 0.4, -s * 0.45)], skin)
        axis = "y"
    m.add("tail", t, offset=(0.0, cy, -L / 2 + L * 0.02), parent="body")
    H.joint(m, "tail", axis, -0.3, 0.3)


def creature(variant="shark", seed=0):
    """Sea creatures, facing +z on y = 0, their moving parts on joints (see
    the module docstring for the clips)."""
    rng = _rng("creature", variant, seed)
    k = rng.uniform(0.9, 1.1)
    m = _model(f"coast_{variant}_{seed}", "creature")
    with uv_density(0.5):
        if variant == "shark":
            _swimmer(m, rng, 3.5 * k, 0.75 * k, 0.6 * k, "shark_skin", _SHARK, "shark_skin", 0.6, False)
        elif variant == "dolphin":
            _swimmer(m, rng, 2.4 * k, 0.5 * k, 0.45 * k, "dolphin_skin", _DOLPHIN, "dolphin_skin", 0.45, True)
            m.parts["body"].mesh.merge(cylinder(0.08 * k, 0.05 * k, 0.25 * k, "dolphin_skin", 8, "z",
                                                (0.0, 0.2 * k, 1.27 * k)))
        elif variant == "whale":
            _swimmer(m, rng, 14.0 * k, 3.2 * k, 3.0 * k, "whale_skin", _WHALE, "whale_skin", 0.08, True, flippers=0.6)
        elif variant == "seal":
            _swimmer(m, rng, 1.7 * k, 0.5 * k, 0.5 * k, "seal_fur", _DOLPHIN, "seal_fur", 0.0, True, flippers=0.3)
        elif variant == "sea_turtle":
            b = Mesh()
            b.merge(sphere(0.55 * k, "turtle_shell", 3, 10, (0.0, 0.1, 0.0), (0.85, 0.45, 1.0), hemisphere=True))
            b.merge(sphere(0.5 * k, "turtle_skin", 2, 10, (0.0, 0.11, 0.0), (0.82, 0.12, 0.95)))
            b.merge(sphere(0.13 * k, "turtle_skin", 3, 8, (0.0, 0.2, 0.62 * k), (0.9, 0.8, 1.2)))
            for sx in (-1, 1):
                b.merge(sphere(0.025, "fish_eye", 2, 5, (sx * 0.08 * k, 0.25, 0.7 * k)))
            m.add("body", b)
            for name, x, z, size in (("fore_l", -1, 0.25, 0.5), ("fore_r", 1, 0.25, 0.5), ("hind_l", -1, -0.35, 0.25),
                                     ("hind_r", 1, -0.35, 0.25)):
                f = Mesh()
                _fin(f, [(0.0, 0.0, 0.08), (x * size * k, -0.05, -0.1), (x * size * k * 0.7, -0.04, -0.2),
                         (0.0, 0.0, -0.08)], "turtle_skin")
                m.add(name, f, offset=(x * 0.4 * k, 0.12, z * k), parent="body")
                H.joint(m, name, "z", -0.35, 0.35)
        elif variant == "ray":
            span, L = 1.6 * k, 1.2 * k
            b = Mesh()
            b.merge(sphere(0.3 * k, "ray_skin", 3, 10, (0.0, 0.08, 0.0), (0.9, 0.3, 1.6)))
            b.merge(cylinder(0.03, 0.004, L * 1.1, "ray_skin", 5, "z", (0.0, 0.06, -L * 0.9)))
            for sx in (-1, 1):
                b.merge(sphere(0.02, "fish_eye", 2, 5, (sx * 0.1 * k, 0.15, 0.3 * k)))
            m.add("body", b)
            for sx, side in ((-1, "l"), (1, "r")):
                wing = Mesh()
                pts = [(0.0, 0.0, L * 0.42), (sx * span * 0.3, 0.0, L * 0.25), (sx * span / 2, 0.0, -L * 0.05),
                       (sx * span * 0.25, 0.0, -L * 0.3), (0.0, 0.0, -L * 0.38)]
                wing.poly(pts, "ray_skin", outward=(0.0, -1.0, 0.0))
                wing.poly(pts, "fish_belly", outward=(0.0, 1.0, 0.0))
                m.add(f"wing_{side}", wing, offset=(sx * 0.2 * k, 0.08, 0.0), parent="body")
                H.joint(m, f"wing_{side}", "z", -0.3, 0.3)
        elif variant == "eel":
            seg, r, n = 0.3 * k, 0.07 * k, 6
            prev = None
            for i in range(n):
                part = Mesh()
                rr = r * (1.0 - 0.1 * i)
                part.merge(cylinder(rr * 0.9, rr, seg * 1.05, "eel_skin", 8, "z", (0.0, 0.0, -seg / 2)))
                if i == 0:
                    part.merge(sphere(rr * 1.1, "eel_skin", 3, 8, (0.0, 0.0, 0.02), (1.0, 0.9, 1.6)))
                    for sx in (-1, 1):
                        part.merge(sphere(rr * 0.25, "fish_eye", 2, 5, (sx * rr * 0.7, rr * 0.35, rr * 0.8)))
                _fin(part, [(0.0, rr * 0.8, 0.0), (0.0, rr * 1.6, -seg * 0.5), (0.0, rr * 0.8, -seg)])
                if i == n - 1:
                    _fin(part, [(0.0, rr, -seg), (0.0, 0.0, -seg * 1.6), (0.0, -rr, -seg)])
                name = "body" if i == 0 else f"seg_{i}"
                off = (0.0, r + 0.01, seg * n / 2 - seg) if i == 0 else (0.0, 0.0, -seg)
                m.add(name, part, offset=off, parent=prev)
                if i:
                    H.joint(m, name, "y", -0.35, 0.35)
                prev = name
        elif variant == "jellyfish":
            glow = seed % 2 == 1
            mat = "jelly_glow" if glow else "jelly"
            r, hang = 0.35 * k, 0.9 * k
            b, bell = Mesh(), Mesh()
            for j in range(8):                                        # trailing tentacles
                a = TAU * j / 8
                path = [(math.cos(a) * r * 0.8, hang, math.sin(a) * r * 0.8)]
                for s in range(1, 4):
                    path.append((math.cos(a) * r * (0.8 - 0.1 * s) + 0.05 * math.sin(s + j),
                                 hang * (1 - s / 3) + 0.02, math.sin(a) * r * (0.8 - 0.1 * s)))
                b.merge(N.limb(path, [0.012, 0.01, 0.007, 0.004], mat, 3))
            for j in range(4):                                         # frilly oral arms
                a = TAU * j / 4 + 0.4
                path = [(math.cos(a) * 0.05, hang, math.sin(a) * 0.05), (math.cos(a) * 0.08, hang * 0.6, math.sin(a) * 0.08),
                        (math.cos(a) * 0.04, hang * 0.25, math.sin(a) * 0.04)]
                N.strip(path, [0.08, 0.06, 0.02], mat, m=b)
            bell.merge(sphere(r, mat, 4, 12, (0.0, 0.0, 0.0), (1.0, 0.8, 1.0), hemisphere=True))
            m.add("body", b)
            m.add("bell", bell, offset=(0.0, hang, 0.0), parent="body")
            H.joint(m, "bell", "y", -0.06 * k, 0.06 * k, kind="slide")
            m.meta["glow"] = glow
        elif variant == "octopus":
            b = Mesh()
            b.merge(sphere(0.32 * k, "octopus", 4, 10, (0.0, 0.42 * k, -0.12 * k), (1.0, 1.25, 1.1)))
            for sx in (-1, 1):
                b.merge(sphere(0.045 * k, "fish_eye", 3, 6, (sx * 0.17 * k, 0.32 * k, 0.12 * k)))
            m.add("body", b)
            for j in range(8):
                a = TAU * (j + 0.5) / 8
                arm = Mesh()
                reach = 0.9 * k * rng.uniform(0.85, 1.1)
                curl = rng.uniform(-0.6, 0.6)
                path = [(0.0, 0.05, 0.0)]
                for s in range(1, 5):
                    f = s / 4
                    path.append((reach * f * math.cos(curl * f * f), 0.05 + 0.04 * math.sin(f * 3), reach * f * math.sin(
                        curl * f * f)))
                arm.merge(N.limb(path, [0.07 * k, 0.055 * k, 0.04 * k, 0.025 * k, 0.008], "octopus", 6))
                name = f"arm_{j}"
                m.add(name, arm.transformed(rot_y(-a)), offset=(math.cos(a) * 0.15 * k, 0.12, math.sin(a) * 0.15 * k),
                      parent="body")
                H.joint(m, name, "y", -0.18, 0.18)
        elif variant in ("crab", "lobster"):
            lob = variant == "lobster"
            mat = "crab_shell"
            b = Mesh()
            cy = 0.12 * k
            if lob:
                b.merge(_spindle(0.4 * k, 0.15 * k, 0.17 * k, mat, [(0.0, 0.6), (0.5, 1.0), (0.9, 0.7), (1.0, 0.0)],
                                 8).transformed(translate(0.0, cy, 0.1 * k)))
                for s in range(5):                                     # the segmented tail
                    z = -0.12 * k - s * 0.08 * k
                    b.merge(sphere(0.09 * k * (1 - s * 0.12), mat, 3, 8, (0.0, cy - 0.01 * s, z), (1.1, 0.6, 0.7)))
                _fin(b, [(0.0, cy - 0.05, -0.48 * k), (-0.12 * k, cy - 0.06, -0.6 * k), (0.12 * k, cy - 0.06, -0.6 * k)],
                     mat)
                for sx in (-1, 1):                                     # feelers
                    b.merge(N.limb([(sx * 0.04, cy + 0.04, 0.3 * k), (sx * 0.2 * k, cy + 0.12, 0.6 * k),
                                    (sx * 0.4 * k, cy + 0.06, 0.8 * k)], [0.008, 0.005, 0.002], mat, 3))
            else:
                b.merge(sphere(0.2 * k, mat, 3, 10, (0.0, cy, 0.0), (1.3, 0.5, 1.0)))
            for sx in (-1, 1):
                b.merge(sphere(0.02 * k, "fish_eye", 2, 5, (sx * 0.06 * k, cy + 0.08 * k, (0.3 if lob else 0.18) * k)))
            m.add("body", b)
            for sx, side in ((-1, "l"), (1, "r")):
                legs = Mesh()
                for j in range(4):
                    z = (0.08 - 0.07 * j) * k
                    legs.merge(N.limb([(0.0, 0.0, z), (sx * 0.2 * k, 0.06, z * 1.4), (sx * 0.3 * k, -cy + 0.005, z * 1.6)],
                                      [0.015 * k, 0.012 * k, 0.006], mat, 4))
                m.add(f"legs_{side}", legs, offset=(sx * 0.12 * k, cy, 0.0), parent="body")
                H.joint(m, f"legs_{side}", "x", -0.15, 0.15)
                claw = Mesh()
                claw.merge(N.limb([(0.0, 0.0, 0.0), (sx * 0.08 * k, 0.02, 0.12 * k)], [0.02 * k, 0.025 * k], mat, 5))
                claw.merge(sphere(0.06 * k, mat, 3, 7, (sx * 0.1 * k, 0.03, 0.2 * k), (0.8, 0.6, 1.4)))
                _fin(claw, [(sx * 0.08 * k, 0.03, 0.24 * k), (sx * 0.12 * k, 0.03, 0.34 * k), (sx * 0.06 * k, 0.03, 0.3 * k)],
                     mat)
                m.add(f"claw_{side}", claw, offset=(sx * 0.15 * k, cy, (0.3 if lob else 0.12) * k), parent="body")
                H.joint(m, f"claw_{side}", "y", -0.3, 0.3)
        elif variant == "starfish":
            b = Mesh()
            reach = 0.2 * k
            b.merge(sphere(0.06 * k, "starfish", 3, 10, (0.0, 0.0, 0.0), (1.0, 0.45, 1.0)))   # the central disc
            a0 = rng.uniform(0, TAU)
            for j in range(5):                                         # five thick arms, tapering to round tips
                a = a0 + TAU * j / 5 + rng.uniform(-0.08, 0.08)
                curl = rng.uniform(-0.25, 0.25)
                L = reach * rng.uniform(0.85, 1.1)
                pts = [(math.cos(a + curl * t * t) * L * t, 0.0, math.sin(a + curl * t * t) * L * t)
                       for t in (0.0, 0.35, 0.7, 1.0)]
                b.merge(N.limb(pts, [0.05 * k, 0.038 * k, 0.024 * k, 0.01 * k], "starfish", 6).transformed(
                    scale(1.0, 0.5, 1.0)))
                tip = pts[-1]
                b.merge(sphere(0.011 * k, "starfish", 2, 5, (tip[0], 0.0, tip[2]), (1.0, 0.6, 1.0)))
            m.add("body", N.seat(b, 0.004))
        else:
            raise ValueError(variant)
    return _meta(m)


def creature_clips(variant, seed):
    build = lambda: creature(variant, seed)  # noqa: E731
    if variant == "starfish":
        return H.idle(build)
    name = {"jellyfish": "pulse", "crab": "scuttle", "lobster": "scuttle", "octopus": "crawl"}.get(variant, "swim")
    return asm.joint_clips(build, 8, 6 if variant in ("whale", "jellyfish") else 10, name)


# --------------------------------------------------------------------------- corals

CORALS = ["branching", "staghorn", "brain", "table", "fan", "tube", "soft"]


def _branch(rng, m, p, d, length, r, depth, mat, spread):
    """A coral branch from p heading d, forking until depth runs out."""
    end = (p[0] + d[0] * length, p[1] + d[1] * length, p[2] + d[2] * length)
    mid = ((p[0] + end[0]) / 2 + rng.uniform(-0.03, 0.03), (p[1] + end[1]) / 2, (p[2] + end[2]) / 2 + rng.uniform(-0.03, 0.03))
    m.merge(N.limb([p, mid, end], [r, r * 0.9, r * 0.75], mat, 5))
    if depth <= 0:
        m.merge(sphere(r * 0.8, mat, 2, 5, end))
        return
    for _ in range(rng.randrange(2, 4)):
        a = rng.uniform(0, TAU)
        nd = (d[0] + math.cos(a) * spread, d[1] + 0.25, d[2] + math.sin(a) * spread)
        n = math.sqrt(sum(c * c for c in nd))
        _branch(rng, m, end, (nd[0] / n, nd[1] / n, nd[2] / n), length * rng.uniform(0.65, 0.85), r * 0.75, depth - 1,
                mat, spread)


def coral(variant="branching", seed=0):
    """Corals in five colours (every fifth seed bleached white)."""
    rng = _rng("coral", variant, seed)
    mat = "coral_bleached" if seed % 5 == 4 else rng.pick(CORALS_MATS)
    m = Mesh()
    with uv_density(2.0):
        if variant in ("branching", "staghorn"):
            stag = variant == "staghorn"
            for _ in range(rng.randrange(2, 4) if stag else 1):
                c = (rng.uniform(-0.2, 0.2), 0.0, rng.uniform(-0.2, 0.2)) if stag else (0.0, 0.0, 0.0)
                a = rng.uniform(0, TAU)
                d = (math.cos(a) * 0.3, 1.0, math.sin(a) * 0.3)
                n = math.sqrt(sum(x * x for x in d))
                _branch(rng, m, (c[0], -0.03, c[2]), tuple(x / n for x in d), 0.35 if stag else 0.3,
                        0.05 if stag else 0.07, 3 if stag else 2, mat, 0.9 if stag else 0.6)
        elif variant == "brain":
            r = rng.uniform(0.35, 0.6)
            m.merge(displace(sphere(r, "brain_coral", 4, 12, (0.0, -0.03, 0.0), (1.0, 0.7, 1.0), hemisphere=True), rng,
                             r * 0.05))
        elif variant == "table":
            h, r = rng.uniform(0.4, 0.7), rng.uniform(0.6, 0.9)
            m.merge(cylinder(0.12, 0.08, h, mat, 7, "y", (0.0, h / 2 - 0.03, 0.0)))
            top = cylinder(r * 0.92, r, 0.1, mat, 14, "y", (0.0, h, 0.0)).transformed(scale(1.0, 1.0, rng.uniform(0.8, 1.0)))
            m.merge(displace(top, rng, 0.02))
        elif variant == "fan":
            h, w = rng.uniform(0.7, 1.1), rng.uniform(0.6, 0.9)
            ribs = []
            for j in range(7):
                a = math.pi * (0.15 + 0.7 * j / 6)
                tip = (math.cos(a) * w * 0.7, math.sin(a) * h, 0.0)
                ribs.append(tip)
                m.merge(N.limb([(0.0, -0.03, 0.0), (tip[0] * 0.5, tip[1] * 0.5, 0.01), tip], [0.03, 0.02, 0.01], mat, 4))
            for a, c in zip(ribs, ribs[1:]):                           # webbing between the ribs
                _fin(m, [(0.0, 0.08, 0.0), a, c], mat)
            m.merge(cylinder(0.05, 0.04, 0.15, mat, 6, "y", (0.0, 0.04, 0.0)))
        elif variant == "tube":
            for _ in range(rng.randrange(4, 8)):
                c = (rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25))
                h, r = rng.uniform(0.25, 0.7), rng.uniform(0.04, 0.08)
                m.merge(cylinder(r, r * 1.2, h, mat, 7, "y", (c[0], h / 2 - 0.03, c[1]), cap_mats=(mat, "char")))
        elif variant == "soft":
            for _ in range(rng.randrange(5, 9)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.25)
                top = (math.cos(a) * d * 1.5, rng.uniform(0.2, 0.45), math.sin(a) * d * 1.5)
                m.merge(N.limb([(math.cos(a) * d, -0.03, math.sin(a) * d), top], [0.05, 0.035], mat, 5))
                m.merge(N.blob(top, rng.uniform(0.07, 0.12), "anemone" if rng.random() < 0.3 else mat, rng,
                               lumps=0.3, lat=3, lon=6))
        else:
            raise ValueError(variant)
    m = N.seat(m.transformed(scale(rng.uniform(1.3, 2.0))), 0.03)        # colonies grow big
    return _one(f"coast_coral_{variant}_{seed}", m, "coral", collide=variant in ("brain", "table"))


# --------------------------------------------------------------------------- seaweed

WEEDS = ["kelp", "seagrass", "red_weed", "sea_lettuce"]


def seaweed(variant="kelp", seed=0, height=0.0):
    """Weed rooted on the seabed, its fronds swaying in "sway". kelp grows
    `height` metres (0: 3 to 6 m) with gas floats near the top."""
    rng = _rng("seaweed", variant, seed)
    m = _model(f"coast_{variant}_{seed}", "vegetation")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "kelp":
            h = height or rng.uniform(3.0, 6.0)
            b.merge(N.rock(rng, 0.2, "rock", 0.5, 0.2, 0.05))
            for j in range(rng.randrange(3, 6)):
                a = rng.uniform(0, TAU)
                base = (math.cos(a) * 0.08, 0.05, math.sin(a) * 0.08)
                lean = (math.cos(a) * rng.uniform(0.2, 0.6), math.sin(a) * rng.uniform(0.2, 0.6))
                pts = N.bent(base, (base[0] + lean[0], h * rng.uniform(0.7, 1.0), base[2] + lean[1]),
                             (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3)), 6)
                b.merge(N.limb(pts[:3], [0.02, 0.018, 0.015], "kelp", 4))
                N.strip(pts[2:], [0.3, 0.4, 0.36, 0.28, 0.06], "kelp", m=crown)
                for i, p in enumerate(pts[2:6]):                          # blades off the stipe, each on a float
                    a2 = a + (1.6 if i % 2 else -1.6) + rng.uniform(-0.4, 0.4)
                    crown.merge(sphere(0.05, "kelp", 2, 5, p))
                    N.strip(N.arc(p, a2, rng.uniform(0.6, 1.0), 0.25, 0.1, 3), [0.06, 0.22, 0.18, 0.02], "kelp",
                            m=crown)
            pivot = (0.0, h * 0.3, 0.0)
        elif variant in ("seagrass", "red_weed", "sea_lettuce"):
            mat = {"seagrass": "seagrass", "red_weed": "seaweed_red", "sea_lettuce": "seagrass"}[variant]
            if variant == "seagrass":
                crown.merge(N.tuft(rng, 22, rng.uniform(0.4, 0.8), 0.25, mat, 0.012, 0.25))
            else:
                for _ in range(rng.randrange(6, 10)):
                    a = rng.uniform(0, TAU)
                    reach = rng.uniform(0.2, 0.45)
                    path = N.arc((0.0, 0.0, 0.0), a, reach, reach * (1.4 if variant == "red_weed" else 0.8), reach * 0.3, 3)
                    N.strip(path, [0.04, 0.16, 0.14, 0.03] if variant == "red_weed" else [0.06, 0.22, 0.2, 0.08], mat,
                            m=crown)
            pivot = (0.0, 0.0, 0.0)
        else:
            raise ValueError(variant)
    N.sway(m, crown, pivot, 0.08)
    return _meta(m)


def seaweed_clips(variant, seed):
    return asm.joint_clips(lambda: seaweed(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- the seabed

SEABED = ["rock", "barnacle_rock", "anemone", "sponge", "urchin", "clam", "shells", "pearl_bed"]


def seabed(variant="rock", seed=0):
    """Things on the sea floor: rocks, anemones, sponges, urchins, a giant
    clam (lid on a joint, "open"), a scatter of shells and a pearl bed."""
    rng = _rng("seabed", variant, seed)
    m = _model(f"coast_{variant}_{seed}", "seabed")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.5):
        if variant in ("rock", "barnacle_rock"):
            b.merge(N.rock(rng, rng.uniform(0.5, 1.1), "barnacle" if variant == "barnacle_rock" else "rock", 0.6))
            for _ in range(rng.randrange(1, 4)):
                a = rng.uniform(0, TAU)
                b.merge(N.rock(rng, rng.uniform(0.15, 0.3), "rock", 0.6, c=(math.cos(a) * 0.9, math.sin(a) * 0.9)))
        elif variant == "anemone":
            for _ in range(rng.randrange(1, 4)):
                c = (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2))
                r, h = rng.uniform(0.08, 0.14), rng.uniform(0.12, 0.25)
                b.merge(cylinder(r * 0.8, r, h, "anemone", 8, "y", (c[0], h / 2 - 0.02, c[1])))
                for j in range(14):
                    a = TAU * j / 14
                    base = (c[0] + math.cos(a) * r * 0.8, h - 0.02, c[1] + math.sin(a) * r * 0.8)
                    b.merge(N.blade(base, rng.uniform(0.1, 0.18), 0.012, rng.uniform(0.3, 0.7), a, "anemone"))
        elif variant == "sponge":
            for _ in range(rng.randrange(1, 4)):
                c = (rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25))
                h, r = rng.uniform(0.3, 0.8), rng.uniform(0.12, 0.22)
                b.merge(S.lathe([(r * 0.8, -0.03), (r, h * 0.5), (r * 1.15, h), (r * 0.7, h), (r * 0.6, h * 0.6)], 9,
                                "sponge", center=(c[0], 0.0, c[1]), follow=True))
        elif variant == "urchin":
            for _ in range(rng.randrange(1, 5)):
                c = (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3))
                r = rng.uniform(0.05, 0.09)
                b.merge(sphere(r, "urchin", 3, 8, (c[0], r * 0.7, c[1]), (1.0, 0.8, 1.0)))
                for _ in range(16):
                    u, a = rng.uniform(-0.2, 1.0), rng.uniform(0, TAU)
                    n = (math.sqrt(1 - u * u) * math.cos(a), u, math.sqrt(1 - u * u) * math.sin(a))
                    base = (c[0] + n[0] * r * 0.8, r * 0.7 + n[1] * r * 0.6, c[1] + n[2] * r * 0.8)
                    b.merge(N.limb([base, (base[0] + n[0] * r * 1.6, base[1] + n[1] * r * 1.6, base[2] + n[2] * r * 1.6)],
                                   [0.006, 0.001], "urchin", 3))
        elif variant == "clam":
            r = rng.uniform(0.35, 0.5)
            shell_ = sphere(r, "shell", 3, 10, (0.0, 0.0, 0.0), (1.0, 0.45, 0.75), hemisphere=True)
            b.merge(shell_.transformed(rot_x(math.pi)), translate(0.0, r * 0.45, 0.0))
            b.merge(sphere(r * 0.6, "octopus", 2, 8, (0.0, r * 0.45, 0.0), (1.0, 0.25, 0.7)))
            b.merge(sphere(r * 0.12, "pearl", 3, 6, (0.0, r * 0.52, 0.05)))
            lid = shell_.transformed(translate(0.0, 0.0, r * 0.75))
            m.add("lid", lid, offset=(0.0, r * 0.45, -r * 0.75), parent="body")
            H.joint(m, "lid", "x", -0.7, 0.0)
        elif variant in ("shells", "pearl_bed"):
            for _ in range(rng.randrange(6, 12)):
                c = (rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5))
                r = rng.uniform(0.03, 0.08)
                s = sphere(r, "shell", 2, 7, (0.0, 0.0, 0.0), (1.0, 0.4, 0.9), hemisphere=True)
                b.merge(s.transformed(translate(c[0], -0.005, c[1]), rot_y(rng.uniform(0, TAU))))
                if variant == "pearl_bed" and rng.random() < 0.4:
                    b.merge(sphere(r * 0.35, "pearl", 2, 6, (c[0], r * 0.45, c[1])))
            if variant == "shells":
                b.merge(creature("starfish", seed).parts["body"].mesh.transformed(translate(0.2, 0.0, -0.1),
                                                                                    scale(0.6, 1.0, 0.6)))
        else:
            raise ValueError(variant)
    return _meta(m)


def seabed_clips(variant, seed):
    if variant == "clam":
        return asm.joint_clips(lambda: seabed(variant, seed), 8, 4, "open")
    return H.idle(lambda: seabed(variant, seed))


# --------------------------------------------------------------------------- shipwrecks

WRECKS = ["hull", "bow", "mast", "anchor", "cannon", "chest", "amphora", "barrel_heap"]


def _rib(span, h, r, mat="dark_wood"):
    """A U-shaped hull rib in the x, y plane."""
    pts = []
    for j in range(7):
        a = math.pi * j / 6
        pts.append((math.cos(a) * span / 2, h - math.sin(a) * h, 0.0))
    return N.limb(pts, [r] * 7, mat, 5)


def wreck(variant="hull", seed=0):
    """A sunken ship and what spilled from it. hull: ribs and broken planking,
    keeled over and half buried; bow: the stem standing up out of the sand.
    The chest's lid opens in "open"."""
    rng = _rng("wreck", variant, seed)
    m = _model(f"coast_wreck_{variant}_{seed}", "wreck")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant in ("hull", "bow"):
            L = rng.uniform(10.0, 14.0) if variant == "hull" else rng.uniform(5.0, 7.0)
            span, h = 4.0, 2.6
            hull = Mesh()
            n = int(L / 1.0)
            for j in range(n + 1):
                z = -L / 2 + L * j / n
                taper = 1.0 - (max(0.0, (z / (L / 2)) - 0.4) / 0.6) ** 2 * 0.85 if variant == "hull" else 1 - j / n * 0.8
                if rng.random() < 0.85:
                    hull.merge(_rib(span * taper, h * (0.8 + 0.2 * taper), 0.09), translate(0.0, 0.0, z))
            for row in range(6):                                     # planking with gaps torn in it
                a = math.pi * (row + 0.5) / 6
                for j in range(n):
                    if rng.random() < 0.35:
                        continue
                    z0, z1 = -L / 2 + L * j / n, -L / 2 + L * (j + 1) / n
                    t0 = 1.0 - (max(0.0, (z0 / (L / 2)) - 0.4) / 0.6) ** 2 * 0.85 if variant == "hull" else 1 - j / n * 0.8
                    t1 = 1.0 - (max(0.0, (z1 / (L / 2)) - 0.4) / 0.6) ** 2 * 0.85 if variant == "hull" else 1 - (
                        j + 1) / n * 0.8
                    p = [(math.cos(a) * span / 2 * t, h * (0.8 + 0.2 * t) - math.sin(a) * h * (0.8 + 0.2 * t), z)
                         for t, z in ((t0, z0), (t1, z1))]
                    hull.merge(box(0.08, 0.55, z1 - z0 + 0.02, "weathered").transformed(
                        translate((p[0][0] + p[1][0]) / 2 * 1.03, (p[0][1] + p[1][1]) / 2, (z0 + z1) / 2),
                        rot_z(a - math.pi / 2)))
            hull.merge(box(0.3, 0.3, L, "dark_wood", center=(0.0, 0.1, 0.0)))  # the keel
            if variant == "hull":
                hull = hull.transformed(rot_z(rng.uniform(0.35, 0.6)), rot_y(rng.uniform(-0.2, 0.2)))
            else:
                hull = hull.transformed(rot_x(-0.9))
            hull = displace(hull, rng, 0.03)
            b.merge(N.seat(hull, 0.03))
            for _ in range(rng.randrange(3, 6)):                     # sand drifted against it
                a = rng.uniform(0, TAU)
                b.merge(N.rock(rng, rng.uniform(0.6, 1.2), "sand", 0.3, 0.1, 0.05,
                               c=(math.cos(a) * span * 0.5, math.sin(a) * L * 0.3)))
        elif variant == "mast":
            L = rng.uniform(7.0, 10.0)
            mast = cylinder(0.18, 0.12, L, "weathered", 8, "x", (0.0, 0.0, 0.0))
            mast.merge(cylinder(0.08, 0.08, L * 0.5, "weathered", 6, "z", (L * 0.2, 0.0, 0.0)))  # the yard
            mast.merge(box(0.5, 0.25, 0.5, "dark_wood", center=(L * 0.35, 0.0, 0.0)))           # the crow's nest
            b.merge(mast.transformed(translate(0.0, 0.18, 0.0), rot_y(rng.uniform(0, TAU)), rot_x(0.05)))
            sail = [(L * 0.2 - 0.1, 0.03, -1.4), (L * 0.2 + 1.6, 0.04, -1.2), (L * 0.2 + 2.0, 0.03, 0.6),
                    (L * 0.2, 0.03, 1.2)]
            b.poly(sail, "canvas", outward=(0.0, -1.0, 0.0))
            b.merge(N.limb([(0.0, 0.2, 0.0), (L * 0.3, 0.05, 1.5), (L * 0.5, 0.18, 0.0)], [0.025] * 3, "rope", 4))
        elif variant == "anchor":
            s = rng.uniform(1.0, 1.6)
            a = Mesh()
            a.merge(cylinder(0.07 * s, 0.07 * s, 1.8 * s, "rust", 6, "z", (0.0, 0.0, 0.0)))
            a.merge(_torus(0.18 * s, 0.035 * s, "rust", 10, 5).transformed(translate(0.0, 0.0, 1.05 * s), rot_z(
                math.pi / 2)))
            a.merge(cylinder(0.05 * s, 0.05 * s, 1.4 * s, "rust", 6, "x", (0.0, 0.0, 0.75 * s)))  # the stock
            arm = [(math.sin(t) * 0.75 * s, 0.0, -0.9 * s + (1 - math.cos(t)) * 0.75 * s) for t in
                   (-1.2, -0.6, 0.0, 0.6, 1.2)]
            a.merge(N.limb(arm, [0.06 * s] * 5, "rust", 6))
            for sx in (-1, 1):                                       # the flukes
                tip = arm[0] if sx < 0 else arm[-1]
                _fin(a, [tip, (tip[0] + sx * 0.12 * s, 0.0, tip[2] - 0.25 * s), (tip[0] - sx * 0.15 * s, 0.0, tip[2] - 0.2 * s)],
                     "rust")
            b.merge(N.seat(a.transformed(rot_z(math.pi / 2 - 0.2)), 0.05))
            b.merge(N.limb([(0.0, 0.1, 1.05 * s), (0.6, 0.03, 1.8 * s), (0.2, 0.04, 2.6 * s)], [0.03] * 3, "rust", 4))
        elif variant == "cannon":
            barrel = S.lathe([(0.0, 0.0), (0.2, 0.0), (0.22, 0.15), (0.2, 0.35), (0.16, 1.5), (0.13, 2.0), (0.15, 2.05),
                              (0.08, 2.05)], 10, "rust")
            b.merge(N.seat(barrel.transformed(rot_y(rng.uniform(0, TAU)), rot_x(math.pi / 2 - 0.05)), 0.05))
            for _ in range(rng.randrange(2, 5)):
                c = (rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8))
                b.merge(sphere(0.09, "iron", 3, 6, (c[0], 0.08, c[1])))
        elif variant == "chest":
            w, d, h = 0.9, 0.55, 0.45
            b.merge(box(w, h, d, "dark_wood", center=(0.0, h / 2, 0.0)))
            for x in (-w * 0.35, w * 0.35):
                b.merge(box(0.06, h + 0.02, d + 0.02, "rust", center=(x, h / 2, 0.0)))
            for _ in range(10):
                b.merge(sphere(0.05, "gold", 2, 5, (rng.uniform(-w * 0.35, w * 0.35), h - 0.03, rng.uniform(-0.15, 0.15))))
            lid = Mesh()
            lid.merge(box(w, 0.14, d, "dark_wood", center=(0.0, 0.07, d / 2)))
            lid.merge(box(0.12, 0.12, 0.04, "gold", center=(0.0, 0.0, d + 0.02)))
            m.add("lid", lid, offset=(0.0, h, -d / 2), parent="body")
            H.joint(m, "lid", "x", -1.2, -0.3)
            b.merge(N.rock(rng, 0.5, "sand", 0.25, 0.1, 0.04, c=(0.5, 0.2)))
        elif variant == "amphora":
            for j in range(rng.randrange(1, 4)):
                jar = S.lathe([(0.0, 0.0), (0.06, 0.0), (0.2, 0.3), (0.22, 0.45), (0.12, 0.7), (0.07, 0.75), (0.08, 0.85),
                               (0.06, 0.85)], 9, "terracotta")
                for sx in (-1, 1):
                    jar.merge(N.limb([(sx * 0.07, 0.8, 0.0), (sx * 0.18, 0.78, 0.0), (sx * 0.15, 0.62, 0.0)], [0.02] * 3,
                                     "terracotta", 4))
                c = (rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5))
                if j and rng.random() < 0.6:                             # toppled ones lie on their side
                    jar = N.seat(jar.transformed(rot_y(rng.uniform(0, TAU)), rot_z(math.pi / 2)), 0.06)
                b.merge(jar.transformed(translate(c[0], 0.0, c[1])))
        elif variant == "barrel_heap":
            for _ in range(rng.randrange(3, 6)):
                c = (rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8))
                bar = S.lathe([(0.0, 0.0), (0.26, 0.0), (0.32, 0.4), (0.26, 0.8), (0.0, 0.8)], 10, "barrel")
                bar = bar.transformed(rot_y(rng.uniform(0, TAU)), rot_z(math.pi / 2), translate(0.0, -0.4, 0.0))
                b.merge(N.seat(bar, 0.05), translate(c[0], 0.0, c[1]))
            b.merge(box(0.7, 0.5, 0.7, "crate", center=(0.4, 0.2, -0.6)).transformed(rot_y(0.4)))
        else:
            raise ValueError(variant)
    _meta(m)
    if variant in ("hull", "bow", "chest", "cannon"):
        lo, hi = b.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.8, 0.0, lo[2] * 0.8), (hi[0] * 0.8, hi[1], hi[2] * 0.8))
    return m


def wreck_clips(variant, seed):
    if variant == "chest":
        return asm.joint_clips(lambda: wreck(variant, seed), 8, 4, "open")
    return H.idle(lambda: wreck(variant, seed))


# --------------------------------------------------------------------------- beach

BEACH = ["umbrella", "deck_chair", "towel", "sandcastle", "driftwood", "rock_pool", "buoy", "lifebuoy", "palm",
         "boat_hauled", "net_rack"]


def beach(variant="umbrella", seed=0):
    """Beach things. The buoy bobs in "bob"; the palm sways in "sway"."""
    rng = _rng("beach", variant, seed)
    m = _model(f"coast_beach_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "umbrella":
            h, r = 2.2, rng.uniform(1.0, 1.3)
            tilt = rng.uniform(-0.2, 0.2)
            u = Mesh()
            u.merge(cylinder(0.025, 0.025, h, "white_paint", 6, "y", (0.0, h / 2 - 0.04, 0.0)))
            canopy = S.lathe([(r, 0.0), (r * 0.6, 0.22), (0.0, 0.35)], 8, "umbrella_stripes", caps=False)
            canopy = _recolour(canopy, lambda c, m: "white_paint" if int((math.atan2(c[2], c[0]) + TAU) / (
                TAU / 8)) % 2 else m)
            u.merge(canopy, translate(0.0, h - 0.4, 0.0))
            u.merge(S.lathe([(0.0, 0.35), (r * 0.6, 0.22), (r, 0.0)], 8, "white_paint", caps=False, follow=True),
                    translate(0.0, h - 0.41, 0.0))
            b.merge(u.transformed(rot_z(tilt)))
        elif variant == "deck_chair":
            for sx in (-0.3, 0.3):
                b.merge(N.limb([(sx, 0.0, -0.6), (sx, 0.85, 0.2)], [0.025] * 2, "oak", 4))
                b.merge(N.limb([(sx, 0.0, 0.5), (sx, 0.4, -0.2)], [0.025] * 2, "oak", 4))
            N.strip([(0.0, 0.85, 0.2), (0.0, 0.3, -0.25), (0.0, 0.28, 0.35)], [0.56] * 3,
                    rng.pick(["stripes_blue", "stripes_red", "beach_towel"]), side=(1.0, 0.0, 0.0), m=b)
        elif variant == "towel":
            b.merge(box(0.8, 0.012, 1.7, "beach_towel", center=(0.0, 0.006, 0.0)).transformed(rot_y(rng.uniform(-0.3, 0.3))))
            if rng.random() < 0.6:
                b.merge(box(0.3, 0.1, 0.2, rng.pick(["cloth_red", "cloth_blue"]), center=(0.2, 0.05, -0.6)))
        elif variant == "sandcastle":
            mat = "sand"
            b.merge(box(0.9, 0.22, 0.9, mat, center=(0.0, 0.1, 0.0)))
            for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                h = rng.uniform(0.3, 0.45)
                b.merge(cylinder(0.14, 0.17, h, mat, 8, "y", (sx * 0.4, h / 2, sz * 0.4)))
                for j in range(4):
                    a = TAU * j / 4
                    b.merge(box(0.06, 0.06, 0.06, mat, center=(sx * 0.4 + math.cos(a) * 0.1, h + 0.03,
                                                               sz * 0.4 + math.sin(a) * 0.1)))
            b.merge(cylinder(0.16, 0.2, 0.5, mat, 8, "y", (0.0, 0.47, 0.0)))
            b.merge(N.limb([(0.0, 0.7, 0.0), (0.0, 0.95, 0.0)], [0.008, 0.008], "oak", 3))
            _fin(b, [(0.0, 0.95, 0.0), (0.16, 0.9, 0.0), (0.0, 0.85, 0.0)], "cloth_red")
            b.merge(_torus(0.85, 0.08, "wet_sand", 16, 4).transformed(scale(1.0, 0.3, 1.0)))
        elif variant == "driftwood":
            L = rng.uniform(1.5, 3.5)
            a = rng.uniform(0, TAU)
            pts = N.bent((0.0, 0.12, 0.0), (L, 0.1, 0.0), (0.0, rng.uniform(-0.4, 0.4)), 4)
            log = N.limb(pts, [0.14, 0.12, 0.1, 0.08, 0.05], "driftwood", 7)
            for _ in range(rng.randrange(1, 3)):
                t = rng.randrange(1, 4)
                p = pts[t]
                log.merge(N.limb([p, (p[0] + 0.3, p[1] + 0.25, p[2] + rng.uniform(-0.5, 0.5))], [0.05, 0.02], "driftwood", 5))
            b.merge(N.seat(displace(log, rng, 0.02).transformed(rot_y(a), translate(-L / 2, 0.0, 0.0)), 0.04))
        elif variant == "rock_pool":
            rx, rz = rng.uniform(0.8, 1.3), rng.uniform(0.6, 1.0)
            N.water(b, N.oval(rx, rz, 12, rng, 0.1), 0.08)
            flat_poly(N.oval(rx, rz, 12, None), 0.02, "seabed", mesh=b)
            for j in range(10):
                a = TAU * j / 10 + rng.uniform(-0.2, 0.2)
                b.merge(N.rock(rng, rng.uniform(0.25, 0.4), rng.pick(["rock", "barnacle", "moss_stone"]), 0.6,
                               c=(math.cos(a) * (rx + 0.15), math.sin(a) * (rz + 0.15))))
            b.merge(creature("starfish", seed).parts["body"].mesh, translate(rx * 0.3, 0.02, 0.0))
            b.merge(N.tuft(rng, 8, 0.15, 0.15, "seaweed_red", 0.015, 0.4, c=(-rx * 0.4, rz * 0.2)))
        elif variant == "buoy":
            float_ = Mesh()
            float_.merge(S.lathe([(0.0, 0.0), (0.45, 0.1), (0.5, 0.5), (0.3, 0.6), (0.0, 0.6)], 10, "lighthouse_paint"))
            float_.merge(cylinder(0.04, 0.04, 1.0, "metal", 6, "y", (0.0, 1.1, 0.0)))
            float_.merge(sphere(0.12, "glow" if seed % 2 else "cloth_red", 3, 6, (0.0, 1.65, 0.0)))
            m.add("float", float_, offset=(0.0, 0.0, 0.0), parent="body")
            H.joint(m, "float", "y", 0.0, 0.08, kind="slide")
        elif variant == "lifebuoy":
            b.merge(cylinder(0.05, 0.05, 1.6, "white_paint", 6, "y", (0.0, 0.8, 0.0)))
            b.merge(box(0.6, 0.06, 0.04, "white_paint", center=(0.0, 1.3, 0.04)))
            ring = _recolour(_torus(0.28, 0.07, "lifebuoy", 16, 6), lambda c, m: "white_paint" if int(
                (math.atan2(c[2], c[0]) + TAU) / (TAU / 4)) % 2 else m)
            b.merge(ring.transformed(translate(0.0, 1.05, 0.12), rot_x(math.pi / 2)))
        elif variant == "palm":
            h = rng.uniform(5.0, 8.0)
            trunk_, top = N.trunk(h, 0.18, 0.13, rng, "palm_trunk", 0.25, 5, 7)
            b.merge(trunk_)
            crown = Mesh()
            for j in range(9):
                a = TAU * j / 9 + rng.uniform(-0.2, 0.2)
                N.strip(N.arc((0.0, 0.0, 0.0), a, rng.uniform(2.0, 2.8), 0.6, 1.6, 5), [0.1, 0.5, 0.6, 0.5, 0.3, 0.02], "palm",
                        m=crown)
            for j in range(3):
                crown.merge(sphere(0.12, "dark_wood", 2, 6, (math.cos(j * 2.1) * 0.15, -0.15, math.sin(j * 2.1) * 0.15)))
            N.sway(m, crown.transformed(translate(*top)), top)
        elif variant == "boat_hauled":
            hull = S.lathe([(0.0, -2.0), (0.5, -1.4), (0.75, 0.0), (0.6, 1.4), (0.0, 2.0)], 10, "planks", caps=False)
            hull = hull.transformed(scale(1.0, 0.6, 1.0), rot_x(math.pi / 2))
            keep = Mesh()
            for tri in hull.tris:                                    # cut the top off: an open boat
                if max(p[1] for p in tri[:3]) <= 0.05:
                    keep.tris.append(tri)
            b.merge(N.seat(keep.transformed(rot_z(rng.uniform(0.1, 0.25))), 0.03))
            b.merge(box(1.1, 0.05, 0.25, "oak", center=(0.0, 0.35, 0.3)))
            b.merge(N.limb([(0.3, 0.1, -1.6), (0.4, 0.15, -2.6), (0.1, 0.12, -3.0)], [0.025] * 3, "rope", 4))
        elif variant == "net_rack":
            for x in (-1.2, 1.2):
                b.merge(cylinder(0.05, 0.05, 1.8, "weathered", 6, "y", (x, 0.9, 0.0)))
            b.merge(cylinder(0.04, 0.04, 2.6, "weathered", 6, "x", (0.0, 1.75, 0.0)))
            b.poly([(-1.15, 1.72, 0.0), (1.15, 1.72, 0.0), (1.0, 0.4, 0.05), (-1.0, 0.3, 0.05)], "net",
                   outward=(0.0, 1.0, -1.0))
            b.poly([(-1.15, 1.72, 0.0), (1.15, 1.72, 0.0), (1.0, 0.4, 0.05), (-1.0, 0.3, 0.05)], "net",
                   outward=(0.0, 1.0, 1.0))
            for j in range(rng.randrange(2, 4)):
                b.merge(sphere(0.12, "cloth_red" if j % 2 else "glass", 3, 6, (rng.uniform(-0.8, 0.8), 0.12, 0.5)))
        else:
            raise ValueError(variant)
    return _meta(m)


def beach_clips(variant, seed):
    build = lambda: beach(variant, seed)  # noqa: E731
    if variant == "buoy":
        return asm.joint_clips(build, 8, 4, "bob")
    if variant == "palm":
        return asm.joint_clips(build, 8, 4, "sway")
    return H.idle(build)


# --------------------------------------------------------------------------- structures

STRUCTURES = ["pier", "jetty", "breakwater", "lighthouse", "beach_hut", "lifeguard_tower", "harbour_light"]


def _run_sockets(m, L, y):
    asm.add_socket(m, "end_a", (0.0, y, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.3)
    asm.add_socket(m, "end_b", (L, y, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.3)
    m.meta["length"] = L


def structure(variant="pier", seed=0, length=0.0):
    """Shore buildings. pier (deck at 2 m), jetty (deck at 0.8 m) and
    breakwater run along +x from x = 0 for `length` metres (0: the
    default) with end_a / end_b sockets at deck height. The lighthouse and
    harbour light turn their lamps in "beam"."""
    rng = _rng("structure", variant, seed)
    m = _model(f"coast_{variant}_{seed}", "structure")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant in ("pier", "jetty"):
            pier = variant == "pier"
            L = length or (12.0 if pier else 6.0)
            w, deck = (3.0, 2.0) if pier else (1.8, 0.8)
            b.merge(box(L, 0.12, w, "planks", center=(L / 2, deck, 0.0)))
            n = max(1, round(L / 3.0))
            for j in range(n + 1):
                x = min(L - 0.15, max(0.15, L * j / n))
                for z in (-w / 2 + 0.15, w / 2 - 0.15):
                    b.merge(cylinder(0.12, 0.12, deck, "dark_wood", 7, "y", (x, deck / 2 - 0.03, z)))
                    b.merge(cylinder(0.13, 0.13, 0.4, "barnacle", 7, "y", (x, 0.17, z)))
                    if pier:
                        b.merge(box(0.1, 1.0, 0.1, "weathered", center=(x, deck + 0.5, z)))
                if pier and j < n:
                    for z in (-w / 2 + 0.15, w / 2 - 0.15):
                        x1 = min(L - 0.15, L * (j + 1) / n)
                        b.merge(box(x1 - x, 0.08, 0.08, "weathered", center=((x + x1) / 2, deck + 0.95, z)))
            if not pier:
                for x in (0.6, L - 0.6):                             # bollards
                    b.merge(cylinder(0.1, 0.12, 0.35, "iron", 8, "y", (x, deck + 0.23, w / 2 - 0.2)))
                b.merge(box(0.5, deck, 0.05, "weathered", center=(L - 0.3, deck / 2, -w / 2 - 0.03)))
            _run_sockets(m, L, deck + 0.06)
        elif variant == "breakwater":
            L = length or 10.0
            for j in range(int(L / 0.9) + 1):
                x = min(L, j * 0.9 + rng.uniform(-0.2, 0.2))
                for z in (-0.9, 0.0, 0.9):
                    b.merge(N.rock(rng, rng.uniform(0.55, 0.8), rng.pick(["stone", "rock", "moss_stone"]), 0.8, 0.12,
                                   c=(max(0.4, min(L - 0.4, x)), z + rng.uniform(-0.2, 0.2))))
            b.merge(box(L, 0.3, 1.6, "ashlar", center=(L / 2, 1.0, 0.0)))
            _run_sockets(m, L, 1.15)
        elif variant in ("lighthouse", "harbour_light"):
            big = variant == "lighthouse"
            h, r0, r1 = (16.0, 2.4, 1.5) if big else (5.0, 0.9, 0.7)
            b.merge(cylinder(r0 + 0.6, r0 + 0.8, 0.8, "stone", 12, "y", (0.0, 0.37, 0.0)))
            prof = [(r0 + (r1 - r0) * j / 6, h * j / 6) for j in range(7)]
            bands = ["lighthouse_paint" if j % 2 == 0 and big else "white_paint" for j in range(6)]
            b.merge(S.lathe(prof, 12, "white_paint", seg_mats=bands, caps=False), translate(0.0, 0.7, 0.0))
            top = h + 0.7
            b.merge(cylinder(r1 + 0.5, r1 + 0.5, 0.2, "iron", 12, "y", (0.0, top, 0.0)))
            for j in range(16):                                      # the gallery railing
                a = TAU * j / 16
                b.merge(cylinder(0.03, 0.03, 0.9, "iron", 4, "y", (math.cos(a) * (r1 + 0.45), top + 0.5,
                                                                   math.sin(a) * (r1 + 0.45))))
            b.merge(_torus(r1 + 0.45, 0.04, "iron", 16, 4, top + 0.95))
            rr = r1 * 0.7
            b.merge(cylinder(rr, rr, 1.6, "glass", 10, "y", (0.0, top + 0.9, 0.0)))
            b.merge(S.lathe([(rr + 0.15, 0.0), (rr * 0.4, 0.7), (0.0, 1.0)], 10, "cloth_red" if big else "metal"),
                    translate(0.0, top + 1.7, 0.0))
            if big:
                b.merge(box(1.2, 2.2, 0.2, "dark_wood", center=(0.0, 1.8, r0 + 0.05)))
                for y in (5.0, 10.0):
                    b.merge(box(0.6, 0.9, 0.12, "glass", center=(0.0, y, r0 - (r0 - r1) * y / h + 0.03)))
            lamp = Mesh()
            lamp.merge(sphere(rr * 0.45, "glow", 3, 8, (0.0, 0.0, 0.0)))
            lamp.merge(cylinder(rr * 0.3, rr * 0.5, rr * 0.6, "glow", 8, "z", (0.0, 0.0, rr * 0.4)))
            m.add("lamp", lamp, offset=(0.0, top + 0.9, 0.0), parent="body")
            H.joint(m, "lamp", "y", 0.0, TAU, spin=TAU)
            asm.add_socket(m, "light", (0.0, top + 0.9, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "beach_hut":
            w, d, h = 2.2, 2.0, 2.2
            b.merge(box(w + 0.4, 0.3, d + 0.6, "planks", center=(0.0, 0.15, 0.2)))
            stripes = rng.pick(["stripes_blue", "stripes_red", "white_paint"])
            b.merge(box(w, h, d, stripes, center=(0.0, 0.3 + h / 2, 0.0)))
            roof = [(-w / 2 - 0.2, 0.3 + h, -d / 2 - 0.2), (w / 2 + 0.2, 0.3 + h, -d / 2 - 0.2),
                    (w / 2 + 0.2, 0.3 + h, d / 2 + 0.2), (-w / 2 - 0.2, 0.3 + h, d / 2 + 0.2)]
            ridge = 0.3 + h + 0.8
            c = (0.0, 0.3 + h, 0.0)
            b.poly([roof[0], roof[1], (w / 2 + 0.2, ridge, 0.0), (-w / 2 - 0.2, ridge, 0.0)], "white_paint", outward=c)
            b.poly([roof[2], roof[3], (-w / 2 - 0.2, ridge, 0.0), (w / 2 + 0.2, ridge, 0.0)], "white_paint", outward=c)
            for sx in (-1, 1):
                b.poly([roof[0 if sx < 0 else 1], roof[3 if sx < 0 else 2], (sx * (w / 2 + 0.2), ridge, 0.0)],
                       stripes, outward=c)
            b.merge(box(0.9, 1.8, 0.05, "white_paint", center=(0.0, 1.2, d / 2 + 0.02)))
        elif variant == "lifeguard_tower":
            deck = 2.2
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 0.9, 0.0, sz * 0.9), (sx * 0.7, deck, sz * 0.7)], [0.07] * 2, "white_paint", 6))
            b.merge(box(1.8, 0.12, 1.8, "planks", center=(0.0, deck, 0.0)))
            b.merge(box(1.4, 1.4, 1.4, "white_paint", center=(0.0, deck + 0.75, -0.1)))
            b.merge(box(1.2, 0.6, 0.05, "glass", center=(0.0, deck + 1.0, 0.62)))
            b.merge(S.lathe([(1.1, 0.0), (0.0, 0.5)], 4, "cloth_red", phase=math.pi / 4), translate(0.0, deck + 1.45, -0.1))
            for j in range(9):                                        # the ramp
                t = j / 8
                b.merge(box(0.8, 0.06, 0.32, "planks", center=(0.0, deck * (1 - t), 0.95 + 2.6 * t)))
            b.merge(cylinder(0.02, 0.02, 1.4, "metal", 4, "y", (0.7, deck + 2.2, -0.7)))
            _fin(b, [(0.7, deck + 2.85, -0.7), (1.2, deck + 2.7, -0.7), (0.7, deck + 2.5, -0.7)], "cloth_red")
            b.merge(_torus(0.25, 0.06, "lifebuoy", 12, 5).transformed(translate(0.9, deck - 0.6, 0.0),
                                                                        rot_z(math.pi / 2)))
        else:
            raise ValueError(variant)
    _meta(m)
    lo, hi = b.bounds()
    asm.box_collider(m, "body", lo, hi)
    return m


def structure_clips(variant, seed):
    build = lambda: structure(variant, seed)  # noqa: E731
    if variant in ("lighthouse", "harbour_light"):
        return asm.joint_clips(build, 12, 6, "beam")
    return H.idle(build)


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["seabed", "reef", "kelp_bed", "beach", "wet_sand", "shingle", "rock_shelf"]


def ground(variant="seabed", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"seabed": "seabed", "reef": "seabed", "kelp_bed": "seabed", "beach": "sand", "wet_sand": "wet_sand",
           "shingle": "pebbles", "rock_shelf": "rock"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant in ("seabed", "beach", "wet_sand") else 2.0)
        if variant == "reef":
            for _ in range(rng.randrange(8, 14)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.rock(rng, rng.uniform(0.1, 0.25), rng.pick(CORALS_MATS + ["brain_coral"]), 0.5, 0.25, -0.02,
                               2, 6, c=c))
        elif variant == "kelp_bed":
            for _ in range(rng.randrange(5, 9)):
                m.merge(N.tuft(rng, 6, 0.2, 0.15, "seagrass", 0.012, 0.3,
                               c=(rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))), translate(0.0, 0.05, 0.0))
        elif variant in ("beach", "wet_sand"):
            for _ in range(rng.randrange(3, 7)):
                c = (rng.uniform(-3.7, 3.7), rng.uniform(-3.7, 3.7))
                s = sphere(0.04, "shell", 2, 6, (0.0, 0.0, 0.0), (1.0, 0.4, 0.8), hemisphere=True)
                m.merge(s, translate(c[0], 0.045, c[1]))
        elif variant == "rock_shelf":
            for _ in range(rng.randrange(4, 8)):
                m.merge(N.rock(rng, rng.uniform(0.2, 0.45), rng.pick(["rock", "barnacle", "moss_stone"]), 0.4, 0.15, -0.02,
                               2, 6, c=(rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5))))
    return H.one(f"coast_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


PATCHES = ["reef", "kelp_forest", "beach", "rocky_shore", "wreck_site"]


def _patch_layers(variant, density):
    L = scatter.Layer
    dens = min(1.0, density)
    if variant == "reef":
        return [L("coast/coral", {"brain": 2, "table": 2, "staghorn": 2}, 3.2, 0.8 * dens, 0.6, 1.0, 4),
                L("coast/coral", {"branching": 3, "staghorn": 2, "fan": 2, "tube": 2, "soft": 3}, 1.6, 0.85 * dens, 0.5,
                  0.5, 4),
                L("coast/seabed", {"anemone": 2, "sponge": 2, "urchin": 1, "clam": 0.3, "rock": 1}, 3.0, 0.5 * dens, 0.3,
                  0.6, 3),
                L("coast/fish", {"reef": 4, "clownfish": 2, "angelfish": 2, "pufferfish": 0.5}, 3.5, 0.35 * dens, 0.5,
                  0.3, 3),
                L("coast/creature", {"starfish": 2, "octopus": 0.3, "sea_turtle": 0.2, "ray": 0.2}, 9.0, 0.3 * dens, 0.0,
                  1.0, 2)]
    if variant == "kelp_forest":
        return [L("coast/seaweed", {"kelp": 1}, 2.4, 0.85 * dens, 0.6, 0.4, 4),
                L("coast/seaweed", {"seagrass": 3, "red_weed": 1, "sea_lettuce": 1}, 1.6, 0.5 * dens, 0.2, 0.3, 3),
                L("coast/seabed", {"rock": 2, "barnacle_rock": 1, "urchin": 2}, 5.0, 0.4 * dens, 0.2, 1.0, 2),
                L("coast/fish", {"cod": 2, "bream": 2, "salmon": 1}, 6.0, 0.3 * dens, 0.4, 0.4, 3),
                L("coast/creature", {"seal": 0.4, "crab": 1, "lobster": 0.5}, 9.0, 0.3 * dens, 0.0, 0.5, 2)]
    if variant == "beach":
        return [L("coast/beach", {"umbrella": 3, "towel": 3, "deck_chair": 2, "sandcastle": 0.6}, 4.0, 0.5 * dens, 0.4,
                  0.5, 3),
                L("coast/beach", {"palm": 1}, 7.0, 0.3 * dens, 0.4, 0.6, 2, inset=3.0),
                L("coast/beach", {"driftwood": 2, "lifebuoy": 0.3}, 8.0, 0.3 * dens, 0.0, 0.6, 2),
                L("coast/seabed", {"shells": 1}, 5.0, 0.3 * dens, 0.0, 0.6, 2),
                L("coast/creature", {"crab": 1}, 8.0, 0.2 * dens, 0.0, 0.3, 2)]
    if variant == "rocky_shore":
        return [L("coast/seabed", {"rock": 3, "barnacle_rock": 3}, 3.5, 0.7 * dens, 0.4, 1.0, 3),
                L("coast/beach", {"rock_pool": 1, "driftwood": 1}, 7.0, 0.35 * dens, 0.0, 1.4, 2),
                L("coast/seaweed", {"red_weed": 2, "sea_lettuce": 2}, 2.5, 0.5 * dens, 0.2, 0.3, 3),
                L("coast/creature", {"crab": 2, "starfish": 1, "seal": 0.3}, 7.0, 0.3 * dens, 0.0, 0.5, 2)]
    if variant == "wreck_site":
        return [L("coast/wreck", {"mast": 1, "anchor": 1, "cannon": 2, "chest": 0.4, "amphora": 2, "barrel_heap": 1},
                  5.0, 0.5 * dens, 0.3, 1.0, 3),
                L("coast/coral", {"branching": 1, "brain": 1, "fan": 1, "tube": 1}, 3.5, 0.4 * dens, 0.3, 0.6, 3),
                L("coast/seaweed", {"seagrass": 2, "kelp": 0.5}, 3.0, 0.4 * dens, 0.3, 0.4, 3),
                L("coast/fish", {"reef": 2, "bream": 1}, 6.0, 0.3 * dens, 0.4, 0.3, 2),
                L("coast/creature", {"eel": 0.5, "octopus": 0.5, "shark": 0.15}, 12.0, 0.3 * dens, 0.0, 1.0, 2)]
    raise ValueError(variant)


def patch(variant="reef", seed=0, size=32.0, density=1.0):
    """A square of sea floor or shore scattered with the kit, size metres a
    side (rounded to the 8 m ground tiles). wreck_site: a wrecked hull in
    the middle."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE, round(size / scatter.TILE) * scatter.TILE)
    keep, extra = [], []
    tiles = {"reef": _mixed("reef", "seabed", seed), "kelp_forest": _mixed("kelp_bed", "seabed", seed),
             "beach": _mixed("beach", "wet_sand", seed), "rocky_shore": _mixed("rock_shelf", "shingle", seed),
             "wreck_site": ("coast/ground", "seabed")}[variant]
    if variant == "wreck_site":
        extra.append((wreck("hull", seed), (0.0, 0.0), rng.uniform(0, TAU)))
        keep.append((0.0, 0.0, min(8.0, size / 4)))
    layers = _patch_layers(variant, density)
    return scatter.scatter(layers, size, seed, keep, (), tiles, f"coast_patch_{variant}_{seed}", LAYOUT, extra)


def _mixed(a, b, seed):
    """Ground tiles that are mostly a, with b in patches."""
    return lambda i, j, x, z: ("coast/ground", b if scatter.noise(x, z, 20.0, seed) > 0.55 else a)


register("coast", "fish", fish, list(FISH), ("coast", "sea", "animal"), LAYOUT, clips=fish_clips,
         doc="reef fish, clownfish, angelfish, tuna, cod, salmon, bream, pufferfish, swordfish, flatfish; tails swim")
register("coast", "creature", creature, CREATURES, ("coast", "sea", "animal"), LAYOUT, clips=creature_clips,
         doc="shark, dolphin, whale, seal, sea turtle, ray, eel, jellyfish, octopus, crab, lobster, starfish")
register("coast", "coral", coral, CORALS, ("coast", "sea", "vegetation"), LAYOUT,
         doc="branching, staghorn, brain, table, fan, tube, soft; five colours, every fifth seed bleached")
register("coast", "seaweed", seaweed, WEEDS, ("coast", "sea", "vegetation"), LAYOUT, clips=seaweed_clips,
         params={"height": Param(0.0, 0.0, 12.0, "kelp height in metres (0: from the seed)")})
register("coast", "seabed", seabed, SEABED, ("coast", "sea", "prop"), LAYOUT, clips=seabed_clips)
register("coast", "wreck", wreck, WRECKS, ("coast", "sea", "ruin"), LAYOUT, clips=wreck_clips)
register("coast", "beach", beach, BEACH, ("coast", "prop"), LAYOUT, clips=beach_clips)
register("coast", "structure", structure, STRUCTURES, ("coast", "building"), LAYOUT, clips=structure_clips,
         params={"length": Param(0.0, 0.0, 60.0, "pier, jetty or breakwater length in metres (0: the default)")})
register("coast", "ground", ground, GROUNDS, ("coast", "tile"), LAYOUT)
register("coast", "patch", patch, PATCHES, ("coast", "scatter"), LAYOUT,
         doc="scattered reef, kelp forest, beach, rocky shore, wreck site on 8 m ground tiles",
         params={"size": Param(32.0, 8.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer items than usual")})
