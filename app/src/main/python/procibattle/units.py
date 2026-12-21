"""Procedural RTS unit generators: tanks, planes, boats and foot soldiers.

Every generator takes a variant and a seed and returns a mesh.Model. The same
variant and seed always give the same model; other seeds jitter proportions
and swap optional details, so a few seeds give a varied army.

Parts that move are separate, pivoted parts:
  tanks:    hull > turret > gun          (traverse the turret, elevate the gun)
  planes:   fuselage > prop / prop_N     (spin about Z)
  boats:    hull > turret_N > gun_N, radar, prop, ramp
  soldiers: pelvis > torso > head / arm_l / arm_r > forearm_*; legs > shins
"""

import math
import random

from .mesh import (Mesh, Model, box, cylinder, extrude, loft, panel, ring, rot_x, rot_y, rot_z, sphere,
                   translate, wing)

TAU = 2.0 * math.pi


class _Rand:
    def __init__(self, *key):
        self.r = random.Random("-".join(str(k) for k in key))

    def jit(self, value, amount=0.08):
        """value scaled by a random factor in [1 - amount, 1 + amount]."""
        return value * (1.0 + self.r.uniform(-amount, amount))

    def chance(self, p):
        return self.r.random() < p

    def pick(self, seq):
        return self.r.choice(seq)

    def int(self, a, b):
        return self.r.randint(a, b)

    def uniform(self, a, b):
        return self.r.uniform(a, b)


# =========================================================================== tanks

TANK_VARIANTS = ["light", "medium", "heavy", "artillery", "apc"]

_TANK_SPECS = {
    #             length width hull track  wheels turret barrel calibre
    "light":     (5.0, 2.7, 0.75, 0.50, 4, 0.80, 2.6, 0.065),
    "medium":    (6.6, 3.3, 0.85, 0.60, 5, 1.00, 4.2, 0.085),
    "heavy":     (7.8, 3.7, 0.95, 0.70, 6, 1.15, 5.2, 0.105),
    "artillery": (7.2, 3.4, 0.85, 0.62, 6, 1.00, 7.0, 0.110),
}


def _road_wheels(L, W, track_h, count, rng, side_x):
    m = Mesh()
    r = track_h * 0.32
    z0, z1 = -L / 2 + 0.75, L / 2 - 0.85
    for i in range(count):
        z = z0 + (z1 - z0) * i / max(count - 1, 1)
        m.merge(cylinder(r, r, 0.14, "rubber", 10, "x", (side_x, r + 0.06, z), cap_mats=("gunmetal", "gunmetal")))
        m.merge(cylinder(r * 0.45, r * 0.45, 0.2, "gunmetal", 6, "x", (side_x, r + 0.06, z)))
    # drive sprocket (front) and idler (rear)
    for z, y in ((L / 2 - 0.25, track_h * 0.58), (-L / 2 + 0.22, track_h * 0.52)):
        m.merge(cylinder(r * 0.9, r * 0.9, 0.16, "gunmetal", 8, "x", (side_x, y, z)))
    return m


def _tracks(L, W, track_h, tw, wheels, rng, skirts):
    m = Mesh()
    profile = [(-L / 2 + 0.35, 0.0), (L / 2 - 0.35, 0.0), (L / 2 + 0.05, track_h * 0.55),
               (L / 2 - 0.15, track_h), (-L / 2 + 0.1, track_h), (-L / 2 - 0.05, track_h * 0.5)]
    for sign in (1, -1):
        x = sign * (W / 2 - tw / 2)
        m.merge(extrude(profile, tw, {"left": "gunmetal", "right": "gunmetal", "default": "tread"}, x))
        m.merge(_road_wheels(L, W, track_h, wheels, rng, sign * (W / 2 + 0.02)))
        if skirts:
            m.merge(box(0.08, track_h * 0.5, L * 0.92, {"default": "panel", "left": "paint", "right": "paint"},
                        center=(sign * (W / 2 + 0.14), track_h * 0.72, 0.0)))
    return m


def _gun(length, calibre, rng, muzzle_brake, fume, mantlet=True):
    """Barrel along +Z from the pivot (the gun part's origin)."""
    m = Mesh()
    m.merge(cylinder(calibre * 1.7, calibre * 1.5, 0.6, "gunmetal", 8, "z", (0.0, 0.0, 0.3)))
    m.merge(cylinder(calibre, calibre, length, "gunmetal", 8, "z", (0.0, 0.0, length / 2)))
    if fume:
        m.merge(cylinder(calibre * 1.55, calibre * 1.55, length * 0.12, "gunmetal", 8, "z",
                         (0.0, 0.0, length * 0.55)))
    if muzzle_brake:
        m.merge(box(calibre * 2.6, calibre * 2.0, 0.35, "gunmetal", center=(0.0, 0.0, length - 0.1)))
    if mantlet:
        m.merge(box(calibre * 6.5, calibre * 5.0, 0.35, "panel", center=(0.0, 0.0, -0.05)))
    return m


def tank(variant="medium", seed=0):
    if variant == "apc":
        return _apc(seed)
    if variant not in _TANK_SPECS:
        raise ValueError(f"unknown tank variant {variant!r}: use one of {TANK_VARIANTS}")
    rng = _Rand("tank", variant, seed)
    L, W, hull_h, tw, wheels, tscale, barrel, cal = _TANK_SPECS[variant]
    L, W, hull_h = rng.jit(L, 0.07), rng.jit(W, 0.05), rng.jit(hull_h, 0.1)
    barrel, tscale = rng.jit(barrel, 0.1), rng.jit(tscale, 0.08)
    track_h = 0.95 + 0.1 * (W - 3.0)
    top = track_h + hull_h

    model = Model(f"tank_{variant}_{seed}", {"kind": "tank", "variant": variant, "seed": seed,
                                              "movement": "ground", "length": round(L, 2)})
    hull = Mesh()
    # lower hull between the tracks, with a sloped lower glacis
    hull.merge(extrude([(-L / 2 + 0.3, 0.35), (L / 2 - 0.55, 0.35), (L / 2 + 0.02, track_h), (-L / 2, track_h)],
                       W - 2 * tw + 0.02, "panel"))
    # upper hull over the tracks (the fenders), with an upper glacis
    glacis = rng.uniform(0.9, 1.5)
    hull.merge(extrude([(-L / 2, track_h), (L / 2 + 0.05, track_h), (L / 2 - glacis, top),
                        (-L / 2 + 0.2, top), (-L / 2, top - 0.25)],
                       W + 0.1, {"default": "paint", "bottom": "gunmetal"}))
    hull.merge(_tracks(L, W, track_h, tw, wheels, rng, skirts=(variant == "heavy" or rng.chance(0.25))))
    # rear deck: engine grille, exhausts, insignia
    hull.merge(panel((0.0, top + 0.01, -L / 2 + 0.9), (W * 0.28, 0.0, 0.0), (0.0, 0.0, -0.55), "grille"))
    for sx in (1, -1):
        hull.merge(cylinder(0.09, 0.09, 0.4, "gunmetal", 6, "z", (sx * W * 0.3, top - 0.2, -L / 2 - 0.15)))
        # headlights
        hull.merge(cylinder(0.08, 0.08, 0.12, "gunmetal", 6, "z", (sx * W * 0.38, top + 0.05, L / 2 - glacis + 0.1),
                            cap_mats=("gunmetal", "glow")))
    if rng.chance(0.7):  # stowage boxes on the fenders
        for sx in (1, -1):
            hull.merge(box(0.35, 0.3, L * 0.3, "panel", center=(sx * (W / 2 - 0.2), top + 0.15, -L * 0.1)))
    if rng.chance(0.5):  # spare track links on the glacis
        hull.merge(panel((0.0, top - 0.3, L / 2 - glacis * 0.6), (W * 0.25, 0.0, 0.0),
                         (0.0, 0.25, -0.25 * glacis), "tread", thickness=0.05))
    model.add("hull", hull)

    # turret
    turret = Mesh()
    open_top = variant == "artillery"
    R = W * (0.36 if open_top else 0.3) * tscale
    th = (0.95 if open_top else 0.7) * tscale
    front, rear = R * (1.1 if not open_top else 1.0), R * (1.35 if not open_top else 1.2)
    sides = rng.pick([6, 8]) if not open_top else 4
    phase = math.pi / sides

    def outline(y, k, dz=0.0):
        pts = []
        for i in range(sides):
            a = phase + TAU * i / sides
            s = math.sin(a)
            pts.append((math.cos(a) * R * k, y, s * (front if s > 0 else rear) * k + dz))
        return pts

    turret.merge(loft([outline(0.0, 1.0), outline(th, 0.82 if not open_top else 0.96, -0.1)], "paint",
                      cap_mats=("gunmetal", "paint")))
    turret.merge(loft([outline(0.12, 1.012), outline(0.28, 1.0)], "team", caps=(False, False)))
    turret.merge(panel((0.0, th + 0.01, -R * 0.55), (0.0, 0.0, -R * 0.35), (R * 0.35, 0.0, 0.0), "insignia"))
    if not open_top:
        cx, cz = R * 0.4, -R * 0.2
        turret.merge(cylinder(0.26, 0.24, 0.22, "paint", 8, "y", (cx, th + 0.1, cz), cap_mats=("paint", "panel")))
        turret.merge(cylinder(0.2, 0.2, 0.06, "team", 8, "y", (cx, th + 0.24, cz)))
        if rng.chance(0.6):  # roof machine gun
            turret.merge(cylinder(0.025, 0.025, 0.9, "gunmetal", 5, "z", (-R * 0.4, th + 0.3, 0.1)))
            turret.merge(box(0.12, 0.25, 0.25, "gunmetal", center=(-R * 0.4, th + 0.15, -0.2)))
        turret.merge(box(R * 1.3, 0.35, 0.45, "panel", center=(0.0, th * 0.5, -rear * 0.95)))  # bustle rack
    turret.merge(cylinder(0.015, 0.008, 1.8, "gunmetal", 4, "y", (-R * 0.6, th + 0.9, -rear * 0.6)))  # antenna
    tz = -L * (0.18 if open_top else 0.04)
    model.add("turret", turret, offset=(0.0, top, tz), parent="hull")

    elev = math.radians(28 if open_top else rng.uniform(0, 4))
    gun = _gun(barrel, cal, rng, muzzle_brake=(variant in ("heavy", "artillery") or rng.chance(0.4)),
               fume=(variant != "light" and rng.chance(0.7)))
    model.add("gun", gun, offset=(0.0, th * 0.48, front * 0.92), rot=(-elev, 0.0, 0.0), parent="turret")
    return model


def _apc(seed):
    rng = _Rand("tank", "apc", seed)
    L, W = rng.jit(7.0, 0.06), rng.jit(2.9, 0.05)
    axles = rng.pick([3, 4, 4])
    r = 0.55
    bottom, top = 0.62, rng.jit(2.0, 0.05)
    model = Model(f"tank_apc_{seed}", {"kind": "tank", "variant": "apc", "seed": seed,
                                        "movement": "ground", "length": round(L, 2)})
    hull = Mesh()
    nose = rng.uniform(0.9, 1.3)
    prof = [(-L / 2, bottom), (L / 2 - 0.4, bottom), (L / 2 + 0.15, bottom + 0.55), (L / 2 - nose, top),
            (-L / 2 + 0.1, top), (-L / 2, top - 0.2)]
    body = extrude(prof, W, {"default": "paint", "bottom": "gunmetal"})
    hull.merge(body)
    # sloped upper sides: a narrower roof layer
    hull.merge(box(W * 0.98, 0.05, L * 0.62, "team", center=(0.0, top - 0.35, -L * 0.12)))
    for i in range(axles):
        z = -L / 2 + 1.0 + (L - 2.2) * i / (axles - 1)
        for sx in (1, -1):
            x = sx * (W / 2 - 0.2)
            hull.merge(cylinder(r, r, 0.42, "rubber", 10, "x", (x, r, z), cap_mats=("rubber", "rubber")))
            hull.merge(cylinder(r * 0.45, r * 0.45, 0.46, "gunmetal", 6, "x", (x, r, z)))
    # driver vision blocks on the nose slope
    a = math.atan2(top - bottom - 0.55, nose + 0.15 - 0.0)
    for sx in (-0.3, 0.3):
        c = (sx * W, top - 0.18, L / 2 - nose + 0.25)
        hull.merge(panel(c, (0.22, 0.0, 0.0), (0.0, 0.08 * math.cos(a), 0.08 * math.sin(a)), "glass"))
    hull.merge(panel((0.0, top + 0.01, -L * 0.3), (0.0, 0.0, -0.45), (0.45, 0.0, 0.0), "insignia"))
    hull.merge(panel((0.0, (bottom + top) / 2, -L / 2 - 0.01), (-W * 0.25, 0.0, 0.0), (0.0, 0.45, 0.0), "panel",
                     thickness=0.04))  # rear door
    for sx in (1, -1):
        hull.merge(cylinder(0.08, 0.08, 0.12, "gunmetal", 6, "z", (sx * W * 0.4, bottom + 0.5, L / 2 - 0.25),
                            cap_mats=("gunmetal", "glow")))
    model.add("hull", hull)

    turret = Mesh()
    R = 0.55
    turret.merge(loft([ring((0, 0, 0), R, R * 1.2, 6, "y"), ring((0, 0.42, -0.05), R * 0.8, R * 0.95, 6, "y")],
                      "paint", cap_mats=("gunmetal", "panel")))
    turret.merge(loft([ring((0, 0.1, 0), R * 1.01, R * 1.21, 6, "y"), ring((0, 0.2, 0), R * 0.98, R * 1.17, 6, "y")],
                      "team", caps=(False, False)))
    model.add("turret", turret, offset=(0.0, top, L * 0.08), parent="hull")
    model.add("gun", _gun(rng.jit(2.2), 0.04, rng, False, False), offset=(0.0, 0.22, R * 1.1),
              rot=(-math.radians(3), 0.0, 0.0), parent="turret")
    return model


# =========================================================================== planes

PLANE_VARIANTS = ["fighter", "prop", "bomber"]


def _fuselage(stations, sides=8, mats="paint", seg_mats=None):
    """stations: [(z, rx, ry, y_offset)] from nose to tail."""
    rings = [ring((0.0, y, z), rx, ry, sides, "z") for z, rx, ry, y in stations]
    return loft(rings, mats, seg_mats=seg_mats)


def _pair(mesh, x=0.0, y=0.0, z=0.0, dihedral=0.0):
    """A wing-like mesh (built along +X) placed on both sides."""
    left = mesh.transformed(translate(x, y, z), rot_z(dihedral))
    right = left.mirrored_x()
    return Mesh().merge(left).merge(right)


def _propeller(radius, blades, rng, spinner="team"):
    m = Mesh()
    m.merge(cylinder(radius * 0.18, 0.02, radius * 0.35, spinner, 8, "z", (0.0, 0.0, radius * 0.17)))
    for i in range(blades):
        blade = box(radius * 0.16, radius, 0.035, "gunmetal", center=(0.0, radius * 0.55, 0.0), top=(0.6, 1.0))
        tip = box(radius * 0.1, radius * 0.12, 0.04, "team", center=(0.0, radius * 1.0, 0.0))
        b = Mesh().merge(blade).merge(tip)
        m.merge(b.transformed(rot_z(TAU * i / blades), rot_y(math.radians(25))))
    return m


def _engine_nacelle(radius, length_, prop=True):
    m = loft([ring((0, 0, length_ * 0.5), radius * 0.95, radius * 0.95, 8, "z"),
              ring((0, 0, length_ * 0.2), radius, radius, 8, "z"),
              ring((0, 0, -length_ * 0.5), radius * 0.4, radius * 0.45, 8, "z")], "paint",
             cap_mats=("gunmetal", "paint"), seg_mats=["gunmetal", None])
    return m


def plane(variant="fighter", seed=0):
    rng = _Rand("plane", variant, seed)
    model = Model(f"plane_{variant}_{seed}", {"kind": "plane", "variant": variant, "seed": seed,
                                              "movement": "air"})
    if variant == "fighter":
        L = rng.jit(14.0, 0.08)
        f = L / 14.0
        fus = _fuselage([(7.0 * f, 0.03, 0.03, 0.0), (5.6 * f, 0.38, 0.36, 0.0), (3.4 * f, 0.62, 0.66, 0.05),
                         (0.5 * f, 0.78, 0.8, 0.05), (-3.0 * f, 0.82, 0.72, 0.0), (-5.6 * f, 0.66, 0.6, 0.0),
                         (-7.0 * f, 0.52, 0.5, 0.0)], 8, "paint", seg_mats=["panel", None, None, None, None, None])
        fus.merge(sphere(0.5, "glass", 3, 8, (0.0, 0.5, 2.9 * f), (0.8, 0.85, 2.6), hemisphere=True))
        # intakes
        for sx in (1, -1):
            fus.merge(box(0.45, 0.7, 2.8 * f, {"default": "paint", "front": "grille"},
                          center=(sx * 0.85, -0.1, 0.6 * f), top=(0.8, 1.0)))
        # nozzle and afterburner
        fus.merge(cylinder(0.5, 0.42, 0.7, "gunmetal", 8, "z", (0.0, 0.0, -7.3 * f), cap_mats=("glow", "gunmetal")))
        sweep = rng.uniform(2.2, 3.4)
        root, span = rng.jit(5.0) * f, rng.jit(4.6) * f
        w = wing(root, root * rng.uniform(0.2, 0.3), span, sweep * f, 0.16, "paint", tip_mat="team",
                 decal="insignia", decal_at=0.6)
        fus.merge(_pair(w, 0.6, -0.15, 1.8 * f, math.radians(-3)))
        tail = wing(2.2 * f, 0.8 * f, 2.2 * f, 1.4 * f, 0.1, "paint", tip_mat="team")
        fus.merge(_pair(tail, 0.4, 0.0, -4.4 * f))
        twin = rng.chance(0.5)
        fin = wing(2.8 * f, 1.0 * f, 2.4 * f, 1.9 * f, 0.1, "paint", tip_mat="team")
        if twin:
            fus.merge(_pair(fin.transformed(rot_z(math.pi / 2)), 0.55, 0.45, -3.8 * f, math.radians(-15)))
        else:
            fus.merge(fin.transformed(translate(0.0, 0.55, -3.9 * f), rot_z(math.pi / 2)))
        if rng.chance(0.8):  # missiles under the wings
            for sx in (1, -1):
                for k in (0.45, 0.8):
                    x = sx * (0.6 + span * k)
                    z = 1.8 * f - sweep * f * k - root * 0.35
                    fus.merge(cylinder(0.09, 0.09, 2.2, "metal", 6, "z", (x, -0.4, z)))
                    fus.merge(cylinder(0.09, 0.005, 0.35, "team", 6, "z", (x, -0.4, z + 1.27)))
        model.add("fuselage", fus)
        model.meta["length"] = round(L, 2)
        return model

    if variant == "prop":
        L = rng.jit(9.5, 0.08)
        f = L / 9.5
        fus = _fuselage([(4.6 * f, 0.62, 0.62, 0.0), (3.6 * f, 0.66, 0.66, 0.0), (1.0 * f, 0.6, 0.68, 0.05),
                         (-2.0 * f, 0.45, 0.55, 0.05), (-4.8 * f, 0.12, 0.22, 0.25)], 8, "paint",
                        seg_mats=["gunmetal", None, None, None])
        fus.merge(sphere(0.42, "glass", 3, 8, (0.0, 0.6, 0.2 * f), (0.85, 0.9, 2.0), hemisphere=True))
        fus.merge(loft([ring((0, 0.0, 3.6 * f), 0.665, 0.665, 8, "z"), ring((0, 0.0, 3.2 * f), 0.665, 0.665, 8, "z")],
                       "team", caps=(False, False)))
        root, span = rng.jit(2.4) * f, rng.jit(5.4) * f
        w = wing(root, root * 0.55, span, root * 0.25, 0.2, "paint", tip_mat="team", decal="insignia", decal_at=0.65)
        fus.merge(_pair(w, 0.3, -0.35, 2.0 * f, math.radians(5)))
        fus.merge(_pair(wing(1.3 * f, 0.7 * f, 1.8 * f, 0.4 * f, 0.08, "paint", tip_mat="team"), 0.1, 0.2, -3.6 * f))
        fus.merge(wing(1.5 * f, 0.7 * f, 1.5 * f, 0.7 * f, 0.08, "paint", tip_mat="team")
                  .transformed(translate(0.0, 0.3, -3.5 * f), rot_z(math.pi / 2)))
        if rng.chance(0.6):  # fixed landing gear
            for sx in (1, -1):
                fus.merge(box(0.08, 0.9, 0.12, "gunmetal", center=(sx * 1.1, -0.8, 1.5 * f)))
                fus.merge(cylinder(0.3, 0.3, 0.14, "rubber", 8, "x", (sx * 1.1, -1.25, 1.5 * f)))
        model.add("fuselage", fus)
        model.add("prop", _propeller(1.3 * f, rng.pick([2, 3, 4]), rng), offset=(0.0, 0.0, 4.65 * f), parent="fuselage")
        model.meta["length"] = round(L, 2)
        return model

    if variant == "bomber":
        L = rng.jit(22.0, 0.07)
        f = L / 22.0
        fus = _fuselage([(11.0 * f, 0.15, 0.15, -0.1), (10.0 * f, 0.95, 0.95, 0.0), (7.5 * f, 1.35, 1.4, 0.05),
                         (-1.0 * f, 1.35, 1.45, 0.05), (-7.0 * f, 0.9, 1.0, 0.2), (-11.0 * f, 0.3, 0.45, 0.5)],
                        8, "paint", seg_mats=["glass", "glass", None, None, None])
        fus.merge(sphere(0.6, "glass", 3, 8, (0.0, 1.25, 6.8 * f), (1.0, 0.8, 2.0), hemisphere=True))  # cockpit
        fus.merge(sphere(0.5, "glass", 3, 8, (0.0, 1.35, -2.0 * f), hemisphere=True))  # dorsal turret
        fus.merge(cylinder(0.04, 0.04, 1.2, "gunmetal", 5, "z", (0.15, 1.65, -1.6 * f)))
        fus.merge(cylinder(0.04, 0.04, 1.2, "gunmetal", 5, "z", (-0.15, 1.65, -1.6 * f)))
        root, span = rng.jit(5.2) * f, rng.jit(14.0) * f
        w = wing(root, root * 0.45, span, root * 0.3, 0.45, "paint", tip_mat="team", decal="insignia", decal_at=0.75)
        fus.merge(_pair(w, 1.0, -0.2, 3.0 * f, math.radians(3)))
        fus.merge(_pair(wing(3.0 * f, 1.6 * f, 4.8 * f, 0.9 * f, 0.18, "paint", tip_mat="team"), 0.3, 0.4, -7.6 * f))
        twin = rng.chance(0.4)
        fin = wing(3.6 * f, 1.8 * f, 3.6 * f, 1.4 * f, 0.18, "paint", tip_mat="team")
        if twin:
            fin_up = fin.transformed(rot_z(math.pi / 2))
            for sx in (1, -1):
                fus.merge(fin_up.transformed(translate(sx * (5.0 * f), 0.0, -7.6 * f)))
        else:
            fus.merge(fin.transformed(translate(0.0, 0.8, -7.4 * f), rot_z(math.pi / 2)))
        model.add("fuselage", fus)
        engines = rng.pick([2, 4, 4])
        stations = [0.35] if engines == 2 else [0.28, 0.58]
        n = 0
        for s in stations:
            for sx in (1, -1):
                x = sx * (1.0 + span * s)
                z = 3.0 * f - root * 0.3 * s + 0.9
                y = -0.2 + math.tan(math.radians(3)) * (span * s) - 0.15
                fus.merge(_engine_nacelle(0.6 * f, 3.4 * f).transformed(translate(x, y, z)))
                model.add(f"prop_{n}", _propeller(1.6 * f, rng.pick([3, 4]), rng),
                          offset=(x, y, z + 1.75 * f), rot=(0.0, 0.0, n * 0.7), parent="fuselage")
                n += 1
        model.meta["length"] = round(L, 2)
        return model

    raise ValueError(f"unknown plane variant {variant!r}: use one of {PLANE_VARIANTS}")


# =========================================================================== boats

BOAT_VARIANTS = ["patrol", "destroyer", "landing", "submarine"]

# ring edges: deckL>wlL paint, wlL>chineL..chineR>wlR below the waterline, wlR>deckR paint, deckR>deckL deck
_HULL_EDGES = ["paint", "hull_low", "hull_low", "hull_low", "hull_low", "paint", "deck"]


def _hull_ring(z, hw, deck_y, draft, flat=0.75, keel_dz=0.0, bottom_dz=0.0):
    """Cross-section: deck edge, waterline, chine and keel on each side (y=0 is the waterline)."""
    return [(hw, deck_y, z), (hw * 0.97, 0.0, z), (hw * flat, -draft * 0.75, z + bottom_dz),
            (0.0, -draft, z + keel_dz), (-hw * flat, -draft * 0.75, z + bottom_dz), (-hw * 0.97, 0.0, z),
            (-hw, deck_y, z)]


def _ship_hull(L, W, D, draft, sheer, rng, flat=0.75):
    hw = W / 2
    stations = [(-0.5, 0.86, 0.0), (-0.3, 1.0, 0.0), (0.12, 1.0, 0.05), (0.33, 0.72, 0.3), (0.5, 0.0, 1.0)]
    rings = []
    for t, wscale, sh in stations:
        z = t * L
        if t == 0.5:
            rings.append(_hull_ring(z, 0.01, D + sheer, draft * 0.5, flat, keel_dz=-0.14 * L, bottom_dz=-0.08 * L))
        else:
            rings.append(_hull_ring(z, hw * wscale, D + sheer * sh, draft * (0.8 if t == -0.5 else 1.0), flat))
    return loft(rings, "paint", edge_mats=_HULL_EDGES, cap_mats=("paint", "paint"))


def _deck_y(L, D, sheer, z):
    """Approximate deck height at z (follows the sheer of _ship_hull)."""
    t = z / L
    if t < 0.12:
        return D + sheer * 0.05 * max(t + 0.3, 0) / 0.42
    if t < 0.33:
        return D + sheer * (0.05 + 0.25 * (t - 0.12) / 0.21)
    return D + sheer * (0.3 + 0.7 * (t - 0.33) / 0.17)


def _block(sx, sy, sz, center, glass_band=None):
    """Deckhouse box; glass_band=(height from top, band height) adds a window strip."""
    m = box(sx, sy, sz, {"default": "paint", "top": "panel"}, center=center)
    if glass_band:
        down, h = glass_band
        c = (center[0], center[1] + sy / 2 - down, center[2])
        m.merge(box(sx + 0.04, h, sz + 0.04, {"default": "glass", "top": "paint", "bottom": "paint"}, center=c))
    return m


def _naval_turret(size, barrels, length_, rng):
    t = Mesh()
    t.merge(extrude([(-size * 0.7, 0.0), (size * 0.75, 0.0), (size * 0.55, size * 0.5), (-size * 0.6, size * 0.55)],
                    size * 1.1, {"default": "paint", "top": "panel"}))
    t.merge(panel((0.0, size * 0.56, -size * 0.25), (0.0, 0.0, -size * 0.2), (size * 0.2, 0.0, 0.0), "team"))
    g = Mesh()
    for i in range(barrels):
        x = (i - (barrels - 1) / 2) * size * 0.35
        g.merge(cylinder(size * 0.07, size * 0.06, length_, "gunmetal", 6, "z", (x, 0.0, length_ / 2)))
    return t, g


def boat(variant="destroyer", seed=0):
    rng = _Rand("boat", variant, seed)
    model = Model(f"boat_{variant}_{seed}", {"kind": "boat", "variant": variant, "seed": seed,
                                             "movement": "water", "waterline_y": 0.0})
    if variant == "destroyer":
        L, W = rng.jit(32.0, 0.08), rng.jit(4.4, 0.06)
        D, draft, sheer = 1.6, 1.5, 1.0
        hull = _ship_hull(L, W, D, draft, sheer, rng)
        # bridge block, bridge, mast, funnel(s), aft deckhouse
        bz = L * 0.14
        hull.merge(_block(W * 0.62, 1.8, 4.2, (0.0, D + 0.9, bz)))
        hull.merge(_block(W * 0.5, 1.1, 2.6, (0.0, D + 2.35, bz + 0.4), glass_band=(0.2, 0.35)))
        hull.merge(panel((0.0, D + 2.92, bz + 0.2), (0.0, 0.0, -0.6), (0.6, 0.0, 0.0), "insignia"))
        mz = bz - 1.2
        hull.merge(cylinder(0.12, 0.08, 4.5, "gunmetal", 6, "y", (0.0, D + 4.2, mz)))
        hull.merge(box(2.2, 0.08, 0.08, "gunmetal", center=(0.0, D + 4.8, mz)))
        funnels = rng.pick([1, 2])
        for i in range(funnels):
            fz = -L * 0.04 - i * 3.2
            funnel = loft([ring((0, D, fz), 0.75, 1.1, 8, "y"), ring((0, D + 2.4, fz - 0.4), 0.62, 0.95, 8, "y"),
                           ring((0, D + 2.7, fz - 0.45), 0.62, 0.95, 8, "y")], "paint",
                          seg_mats=[None, "team"], cap_mats=("paint", "gunmetal"))
            hull.merge(funnel)
        hull.merge(_block(W * 0.55, 1.3, 5.0, (0.0, D + 0.65, -L * 0.24)))
        # torpedo tubes / AA mounts
        for sx in (1, -1):
            if rng.chance(0.7):
                hull.merge(cylinder(0.18, 0.18, 2.4, "gunmetal", 6, "z", (sx * W * 0.28, D + 0.3, -L * 0.13)))
            hull.merge(cylinder(0.35, 0.35, 0.3, "panel", 8, "y", (sx * W * 0.3, D + 1.95, bz - 1.4)))
        model.add("hull", hull)
        radar = box(1.6, 0.35, 0.12, "gunmetal").merge(box(0.12, 0.3, 0.12, "gunmetal", center=(0, -0.2, 0)))
        model.add("radar", radar, offset=(0.0, D + 6.6, mz), parent="hull")
        mounts = [(L * 0.32, 0.0), (L * 0.22, math.pi * 0 + 0.0)] if rng.chance(0.4) else [(L * 0.3, 0.0)]
        mounts.append((-L * 0.36, math.pi))
        for i, (z, yaw) in enumerate(mounts):
            size = 1.5
            t, g = _naval_turret(size, rng.pick([1, 2]), 2.6, rng)
            raised = 1.0 if i == 1 and len(mounts) == 3 else 0.0
            y = _deck_y(L, D, sheer, z) + raised
            if raised:
                hull.merge(cylinder(0.9, 1.0, raised, "paint", 8, "y", (0.0, y - raised / 2, z)))
            model.add(f"turret_{i}", t, offset=(0.0, y, z), rot=(0.0, yaw, 0.0), parent="hull")
            model.add(f"gun_{i}", g, offset=(0.0, size * 0.3, size * 0.55), rot=(-math.radians(8), 0.0, 0.0),
                      parent=f"turret_{i}")
        model.meta["length"] = round(L, 2)
        return model

    if variant == "patrol":
        L, W = rng.jit(14.0, 0.08), rng.jit(3.6, 0.06)
        D, draft, sheer = 1.1, 0.8, 0.6
        hull = _ship_hull(L, W, D, draft, sheer, rng, flat=0.85)
        cz = -L * 0.02
        hull.merge(_block(W * 0.66, 1.6, L * 0.3, (0.0, D + 0.8, cz), glass_band=(0.25, 0.45)))
        hull.merge(panel((0.0, D + 1.61, cz), (0.0, 0.0, -0.5), (0.5, 0.0, 0.0), "insignia"))
        hull.merge(box(W * 0.68, 0.06, L * 0.04, "team", center=(0.0, D + 1.2, cz + L * 0.15 + 0.03)))
        hull.merge(cylinder(0.06, 0.05, 2.4, "gunmetal", 6, "y", (0.0, D + 2.8, cz - 0.6)))
        hull.merge(box(1.0, 0.06, 0.06, "gunmetal", center=(0.0, D + 3.3, cz - 0.6)))
        hull.merge(cylinder(0.12, 0.12, 0.12, "glow", 6, "y", (0.0, D + 4.05, cz - 0.6)))
        for sx in (1, -1):  # rubber fenders
            hull.merge(cylinder(0.12, 0.12, L * 0.4, "rubber", 6, "z", (sx * (W / 2 + 0.04), D * 0.6, -L * 0.05)))
        model.add("hull", hull)
        tz = L * 0.28
        mount = cylinder(0.45, 0.4, 0.5, "panel", 8, "y", (0.0, 0.25, 0.0))
        mount.merge(box(0.9, 0.6, 0.12, "paint", center=(0.0, 0.8, 0.2)))  # gun shield
        model.add("turret_0", mount, offset=(0.0, _deck_y(L, D, sheer, tz), tz), parent="hull")
        g = Mesh()
        for x in (-0.12, 0.12):
            g.merge(cylinder(0.04, 0.04, 1.3, "gunmetal", 6, "z", (x, 0.0, 0.6)))
        g.merge(box(0.4, 0.25, 0.5, "gunmetal", center=(0.0, 0.0, -0.1)))
        model.add("gun_0", g, offset=(0.0, 0.7, 0.0), rot=(-math.radians(10), 0.0, 0.0), parent="turret_0")
        if rng.chance(0.6):
            aft = cylinder(0.3, 0.3, 0.4, "panel", 8, "y", (0.0, 0.2, 0.0))
            aft.merge(cylinder(0.035, 0.035, 1.0, "gunmetal", 5, "z", (0.0, 0.5, 0.5)))
            model.add("turret_1", aft, offset=(0.0, D, -L * 0.36), rot=(0.0, math.pi, 0.0), parent="hull")
        model.meta["length"] = round(L, 2)
        return model

    if variant == "landing":
        L, W = rng.jit(15.0, 0.06), rng.jit(5.0, 0.05)
        D, draft = 1.2, 0.9
        hw = W / 2
        rings = [_hull_ring(z, hw, D, draft, flat=0.95) for z in (-L / 2, L / 2 - 1.0)]
        rings.append(_hull_ring(L / 2, hw, D, draft * 0.3, flat=0.95, keel_dz=-0.6, bottom_dz=-0.5))
        hull = loft(rings, "paint", edge_mats=_HULL_EDGES, cap_mats=("paint", "paint"))
        wall_h = 1.3
        for sx in (1, -1):  # side walls of the well deck
            hull.merge(box(0.25, wall_h, L * 0.72, {"default": "paint", "top": "team"},
                           center=(sx * (hw - 0.125), D + wall_h / 2, L * 0.1)))
        wh = -L / 2 + 2.0  # wheelhouse at the stern
        hull.merge(_block(W * 0.9, 2.0, 3.2, (0.0, D + 1.0, wh)))
        hull.merge(_block(W * 0.5, 1.0, 1.8, (0.0, D + 2.5, wh), glass_band=(0.2, 0.35)))
        hull.merge(panel((0.0, D + 3.01, wh), (0.0, 0.0, -0.5), (0.5, 0.0, 0.0), "insignia"))
        hull.merge(cylinder(0.05, 0.05, 2.0, "gunmetal", 5, "y", (0.0, D + 4.0, wh - 0.4)))
        model.add("hull", hull)
        ramp = box(W - 0.5, 0.15, wall_h + 0.4, {"default": "paint", "back": "tread", "front": "panel"},
                   center=(0.0, 0.0, (wall_h + 0.4) / 2))
        ramp = ramp.transformed(rot_x(-math.pi / 2))  # stands up when closed; rotate the part to lower it
        model.add("ramp", ramp, offset=(0.0, D, L / 2 - 0.6), parent="hull")
        model.meta.update(length=round(L, 2), ramp_open_rotation_x=round(math.pi / 2 * 0.95, 4))
        return model

    if variant == "submarine":
        L = rng.jit(26.0, 0.07)
        R = rng.jit(1.5, 0.06)
        prof = [(0.5, 0.05), (0.47, 0.55), (0.38, 0.9), (0.1, 1.0), (-0.2, 1.0), (-0.38, 0.75), (-0.5, 0.06)]
        rings = [ring((0.0, -R * 0.6, t * L), R * r, R * r, 10, "z") for t, r in prof]
        hull = loft(rings, "panel", seg_mats=[None, None, None, None, None, None])
        hull.merge(loft([ring((0.0, -R * 0.6, 0.1 * L), R * 1.01, R * 1.01, 10, "z"),
                         ring((0.0, -R * 0.6, 0.06 * L), R * 1.01, R * 1.01, 10, "z")], "team", caps=(False, False)))
        sail_z = L * 0.18
        sail_h = R * 1.9
        hull.merge(extrude([(sail_z - 1.6, 0.0), (sail_z + 1.8, 0.0), (sail_z + 1.3, sail_h), (sail_z - 1.2, sail_h)],
                           0.9, {"default": "panel", "top": "team"}))
        hull.merge(_pair(wing(1.0, 0.6, 1.3, 0.2, 0.08, "panel"), 0.42, sail_h * 0.7, sail_z + 1.2))
        hull.merge(cylinder(0.08, 0.08, 1.2, "gunmetal", 5, "y", (0.0, sail_h + 0.6, sail_z)))
        tail_z = -L * 0.42
        fin = wing(1.6, 0.9, R * 1.3, 0.5, 0.1, "panel", tip_mat="team")
        for k in range(4):
            hull.merge(fin.transformed(translate(0.0, -R * 0.6, tail_z), rot_z(k * math.pi / 2 + math.pi / 4)))
        model.add("hull", hull)
        model.add("prop", _propeller(R * 0.55, 5, rng, spinner="gunmetal").transformed(rot_y(math.pi)),
                  offset=(0.0, -R * 0.6, -L * 0.5), parent="hull")
        model.meta.update(length=round(L, 2), dive_offset_y=round(-R * 1.6 - 2.0, 2))
        return model

    raise ValueError(f"unknown boat variant {variant!r}: use one of {BOAT_VARIANTS}")


# =========================================================================== soldiers

SOLDIER_VARIANTS = ["rifle", "rocket", "mg", "sniper", "officer"]
SOLDIER_POSES = ["idle", "walk", "aim", "run", "jump", "crouch", "die"]


def _limb(top_w, bottom_w, length_, depth, mat, bottom_d=None):
    """A rounded, tapered limb hanging down from its pivot at y=0: an eight-sided
    tube that swells a little below the joint, closed at both ends."""
    bottom_d = depth if bottom_d is None else bottom_d
    tw, bw, td, bd = top_w / 2, bottom_w / 2, depth / 2, bottom_d / 2
    rings = [ring((0.0, 0.0, 0.0), tw * 0.8, td * 0.8, 8, "y"),
             ring((0.0, -length_ * 0.12, 0.0), tw * 1.02, td * 1.02, 8, "y"),
             ring((0.0, -length_ * 0.55, 0.0), (tw + bw) / 2 * 1.04, (td + bd) / 2 * 1.04, 8, "y"),
             ring((0.0, -length_ * 0.92, 0.0), bw, bd, 8, "y"),
             ring((0.0, -length_, 0.0), bw * 0.8, bd * 0.8, 8, "y")]
    return loft(rings, mat)


def _weapon(kind, rng):
    """Weapon pointing along +Z with its grip at the origin."""
    m = Mesh()
    if kind in ("rifle", "sniper"):
        long_ = kind == "sniper"
        m.merge(box(0.05, 0.12, 0.3, "leather", center=(0.0, -0.02, -0.25), top=(1.0, 0.7)))   # stock
        m.merge(box(0.06, 0.1, 0.42, "gunmetal", center=(0.0, 0.0, 0.1)))                       # receiver
        blen = 0.6 if long_ else 0.4
        m.merge(cylinder(0.014, 0.014, blen, "gunmetal", 5, "z", (0.0, 0.02, 0.31 + blen / 2)))
        m.merge(box(0.04, 0.14, 0.06, "gunmetal", center=(0.0, -0.1, 0.12)))                    # magazine
        if long_:
            m.merge(cylinder(0.025, 0.025, 0.3, "gunmetal", 6, "z", (0.0, 0.09, 0.1), cap_mats=("glass", "glass")))
    elif kind == "mg":
        m.merge(box(0.06, 0.12, 0.25, "gunmetal", center=(0.0, -0.02, -0.25)))
        m.merge(box(0.09, 0.13, 0.5, "gunmetal", center=(0.0, 0.0, 0.12)))
        m.merge(cylinder(0.035, 0.03, 0.6, "gunmetal", 6, "z", (0.0, 0.02, 0.67)))
        m.merge(box(0.12, 0.12, 0.14, "paint", center=(-0.1, -0.06, 0.1)))  # ammo box
        for sx in (1, -1):  # folded bipod
            m.merge(box(0.015, 0.015, 0.3, "gunmetal", center=(sx * 0.03, -0.06, 0.6)))
    elif kind == "rocket":
        m.merge(cylinder(0.07, 0.07, 1.1, "paint", 8, "z", (0.0, 0.0, 0.1), cap_mats=("gunmetal", "gunmetal")))
        m.merge(cylinder(0.075, 0.075, 0.1, "team", 8, "z", (0.0, 0.0, 0.55)))
        m.merge(cylinder(0.06, 0.005, 0.2, "panel", 8, "z", (0.0, 0.0, 0.75)))  # warhead
        m.merge(box(0.04, 0.14, 0.05, "gunmetal", center=(0.0, -0.12, 0.0)))     # grip
        m.merge(box(0.05, 0.06, 0.1, "gunmetal", center=(0.08, 0.04, 0.15)))     # sight
    elif kind == "pistol":
        m.merge(box(0.035, 0.05, 0.16, "gunmetal", center=(0.0, 0.03, 0.05)))
        m.merge(box(0.03, 0.09, 0.04, "gunmetal", center=(0.0, -0.03, -0.01)))
    return m


def _part_world(model, name):
    m = Mesh()
    m.merge(model.parts[name].mesh, model.world_matrix(name))
    return m.tris


def soldier(variant="rifle", seed=0, pose="idle", phase=0.0):
    """Foot soldier about 1.8 m tall, feet at y=0.

    pose: "idle", "walk" and "run" (phase 0..1 = the frame of the cycle),
    "aim", "crouch" (crouched, aiming), "jump" (phase 0..1 from take-off to
    landing; the feet leave the ground, the game moves the sprite) and "die"
    (phase 0..1 from hit to lying on the ground).
    Each limb is its own pivoted part, so you can also animate them in-engine.
    """
    if variant not in SOLDIER_VARIANTS:
        raise ValueError(f"unknown soldier variant {variant!r}: use one of {SOLDIER_VARIANTS}")
    if pose not in SOLDIER_POSES:
        raise ValueError(f"unknown pose {pose!r}: use one of {SOLDIER_POSES}")
    rng = _Rand("soldier", variant, seed)
    build = rng.jit(1.0, 0.05)
    tall = rng.jit(1.0, 0.04)
    model = Model(f"soldier_{variant}_{seed}_{pose}", {"kind": "soldier", "variant": variant, "seed": seed,
                                                       "pose": pose, "phase": phase, "movement": "ground"})
    hip_y = 0.97 * tall
    moving = pose in ("walk", "run")
    amp = 1.6 if pose == "run" else 1.0
    swing = math.sin(TAU * phase) if moving else 0.0
    bob = abs(math.cos(TAU * phase)) * 0.03 * amp if moving else 0.0
    tuck = math.sin(math.pi * min(max(phase, 0.0), 1.0)) if pose == "jump" else 0.0
    fall = min(max(phase, 0.0), 1.0) if pose == "die" else 0.0
    aiming = pose in ("aim", "crouch")

    pelvis = loft([ring((0.0, -0.1, 0.0), 0.15 * build, 0.1 * build, 10, "y"),
                   ring((0.0, 0.0, 0.0), 0.17 * build, 0.105 * build, 10, "y"),
                   ring((0.0, 0.1, 0.0), 0.16 * build, 0.1 * build, 10, "y")], "cloth")
    pelvis.merge(cylinder(0.172 * build, 0.172 * build, 0.056, "leather", 10, "y", (0.0, 0.068, 0.0)))  # belt
    pelvis.merge(box(0.06, 0.045, 0.02, "metal", center=(0.0, 0.07, 0.112 * build)))              # buckle
    for sx in (-1, 1):  # a pouch on each hip, a canteen behind
        pelvis.merge(box(0.07, 0.09, 0.06, {"default": "leather", "top": "paint"},
                         center=(sx * 0.17 * build, 0.03, 0.03)))
    pelvis.merge(cylinder(0.04, 0.04, 0.11, "paint", 8, "y", (0.07, 0.02, -0.12 * build), cap_mats=("paint", "metal")))
    model.add("pelvis", pelvis, offset=(0.0, hip_y + bob, 0.0))

    # legs
    thigh_l, shin_l = 0.45 * tall, 0.42 * tall
    for side, sx in (("l", 1), ("r", -1)):
        s = swing * sx
        if moving:
            hip = -0.45 * s * amp - (0.15 if pose == "run" else 0.0)
            knee = max(0.0, 0.7 * amp * math.sin(TAU * phase + (0 if sx > 0 else math.pi) + 1.2))
            if pose == "run":
                knee += 0.25
        elif pose == "jump":  # knees drawn up towards the apex
            hip = -(0.35 + 0.75 * tuck) if sx > 0 else -(0.1 + 0.5 * tuck)
            knee = 0.45 + 1.3 * tuck if sx > 0 else 0.3 + 1.0 * tuck
        elif pose == "crouch":  # one knee down, the other foot forward
            hip, knee = (-1.45, 1.55) if sx > 0 else (0.2, 1.75)
        elif pose == "die":  # knees buckle as the body falls back
            hip, knee = -0.5 * fall * (1.0 if sx > 0 else 0.6), 0.9 * fall
        elif pose == "aim":
            hip, knee = (-0.25 if sx > 0 else 0.15), (0.25 if sx > 0 else 0.1)
        else:
            hip, knee = 0.0, 0.05
        model.add(f"thigh_{side}", _limb(0.15 * build, 0.12 * build, thigh_l, 0.16 * build, "cloth"),
                  offset=(sx * 0.09 * build, -0.08, 0.0), rot=(hip, 0.0, sx * 0.03), parent="pelvis")
        shin = _limb(0.12 * build, 0.1 * build, shin_l - 0.08, 0.14 * build, "cloth")
        boot = loft([ring((0.0, 0.0, 0.0), 0.064 * build, 0.075, 8, "y"),
                     ring((0.0, 0.085, 0.0), 0.062 * build, 0.072, 8, "y"),
                     ring((0.0, 0.15, 0.0), 0.06 * build, 0.068, 8, "y")], "leather")
        boot.merge(extrude([(-0.075, 0.025), (0.145, 0.025), (0.155, 0.05), (0.08, 0.1), (-0.075, 0.1)], 0.11 * build,
                           {"default": "leather", "bottom": "rubber"}))   # the foot, its toe forward
        boot.merge(box(0.12 * build, 0.025, 0.25, "rubber", center=(0.0, 0.0125, 0.035)))  # the sole
        shin.merge(boot.transformed(translate(0.0, -shin_l, 0.0)))
        model.add(f"shin_{side}", shin, offset=(0.0, -thigh_l, 0.0), rot=(knee, 0.0, 0.0), parent=f"thigh_{side}")

    # torso, with a team-coloured vest stripe and a backpack
    lean = {"aim": -0.12, "walk": -0.08, "run": -0.3, "jump": -0.18, "crouch": -0.15, "die": 0.35 * fall}.get(pose, 0.0)
    b = build
    torso = loft([ring((0.0, 0.0, 0.0), 0.16 * b, 0.1 * b, 10, "y"),
                  ring((0.0, 0.18, 0.005), 0.17 * b, 0.115 * b, 10, "y"),
                  ring((0.0, 0.36, 0.01), 0.205 * b, 0.13 * b, 10, "y"),
                  ring((0.0, 0.48, 0.0), 0.22 * b, 0.12 * b, 10, "y"),
                  ring((0.0, 0.56, 0.0), 0.11 * b, 0.08 * b, 10, "y")], "cloth")
    torso.merge(cylinder(0.07, 0.065, 0.05, "cloth", 8, "y", (0.0, 0.575, 0.0)))   # collar
    # a vest over the chest (team trim along its hem), webbing straps and pouches
    torso.merge(loft([ring((0.0, 0.2, 0.005), 0.182 * b, 0.127 * b, 10, "y"),
                      ring((0.0, 0.36, 0.01), 0.217 * b, 0.142 * b, 10, "y"),
                      ring((0.0, 0.45, 0.004), 0.224 * b, 0.134 * b, 10, "y")], "panel",
                     seg_mats=["panel", "panel"], caps=(False, False)))
    torso.merge(loft([ring((0.0, 0.17, 0.005), 0.185 * b, 0.13 * b, 10, "y"),
                      ring((0.0, 0.205, 0.005), 0.186 * b, 0.131 * b, 10, "y")], "team", caps=(False, False)))
    for sx in (-1, 1):
        strap = box(0.05, 0.3, 0.03, "leather", center=(sx * 0.1 * b, 0.36, 0.145 * b))
        torso.merge(strap.transformed(rot_z(sx * 0.12)))
        torso.merge(box(0.05, 0.3, 0.03, "leather", center=(sx * 0.1 * b, 0.36, -0.145 * b)))
    for x in (-0.11, 0.0, 0.11):  # magazine pouches across the vest
        torso.merge(box(0.075 * b, 0.09, 0.05, {"default": "leather", "top": "paint"},
                        center=(x * b, 0.28, 0.155 * b)))
    pack = {"rifle": (0.3, 0.34, 0.16), "sniper": (0.26, 0.3, 0.14), "mg": (0.32, 0.36, 0.18),
            "rocket": (0.3, 0.4, 0.18), "officer": (0.0, 0.0, 0.0)}[variant]
    if pack[0]:
        torso.merge(box(pack[0] * build, pack[1], pack[2], {"default": "panel", "top": "team"},
                        center=(0.0, 0.28, -0.12 * build - pack[2] / 2)))
    if variant == "rocket":  # spare rockets in the pack
        for x in (-0.07, 0.07):
            torso.merge(cylinder(0.05, 0.005, 0.16, "panel", 6, "y", (x, 0.56, -0.12 * build - pack[2] / 2)))
    model.add("torso", torso, offset=(0.0, 0.1, 0.0), rot=(lean, 0.0, 0.0), parent="pelvis")

    # head with helmet (or an officer's cap)
    head = cylinder(0.055, 0.055, 0.08, "skin", 6, "y", (0.0, 0.04, 0.0))
    head.merge(sphere(0.115, "skin", 5, 10, (0.0, 0.17, 0.01), (0.95, 1.1, 1.0)))
    for sx in (-1, 1):  # eyes and ears
        head.merge(box(0.025, 0.018, 0.012, "gunmetal", center=(sx * 0.042, 0.185, 0.122)))
        head.merge(sphere(0.022, "skin", 2, 6, (sx * 0.108, 0.165, 0.0), (0.5, 1.0, 0.8)))
    head.merge(box(0.03, 0.045, 0.03, "skin", center=(0.0, 0.155, 0.128), top=(0.6, 0.4)))  # nose
    if variant == "officer":
        head.merge(cylinder(0.125, 0.14, 0.08, "cloth", 8, "y", (0.0, 0.29, 0.0), cap_mats=("cloth", "team")))
        head.merge(box(0.18, 0.02, 0.1, "leather", center=(0.0, 0.255, 0.12)))
    else:
        head.merge(sphere(0.145, "paint", 4, 12, (0.0, 0.2, -0.005), (1.0, 0.85, 1.05), hemisphere=True))
        head.merge(cylinder(0.15, 0.15, 0.045, "team", 12, "y", (0.0, 0.225, -0.005)))
        head.merge(cylinder(0.165, 0.158, 0.022, "paint", 12, "y", (0.0, 0.199, -0.005)))  # the brim
        head.merge(box(0.17, 0.035, 0.03, {"default": "rubber", "front": "glass"},
                       center=(0.0, 0.272, 0.122)))                                     # goggles on the brow
        for sx in (-1, 1):  # chin strap
            head.merge(box(0.012, 0.12, 0.02, "leather", center=(sx * 0.112, 0.13, 0.03)))
    model.add("head", head, offset=(0.0, 0.52, 0.0), rot=(-lean * 0.8, 0.0, 0.0), parent="torso")

    # arms
    upper_l, fore_l = 0.3 * tall, 0.27 * tall
    gun = {"officer": "pistol"}.get(variant, variant)
    for side, sx in (("l", 1), ("r", -1)):
        if aiming:
            if gun == "rocket":
                shoulder, elbow, yaw = (-0.35, -1.4, 0.0) if sx < 0 else (-1.1, -0.6, -0.5)
            elif gun == "pistol":
                shoulder, elbow, yaw = (-1.45, 0.0, -0.15) if sx < 0 else (0.0, -0.2, 0.0)
            else:
                shoulder, elbow, yaw = (-1.15, -0.55, 0.25 * -sx) if sx < 0 else (-1.2, -0.25, -0.5)
        elif moving:
            shoulder, elbow, yaw = 0.35 * amp * swing * sx - 0.25, -0.7 - (0.5 if pose == "run" else 0.0), 0.0
        elif pose == "jump":
            shoulder, elbow, yaw = -0.6 - 0.5 * tuck, -0.9, 0.0
        elif pose == "die":  # arms flung out to the sides
            shoulder, elbow, yaw = -0.25 - 0.2 * fall, -0.75 + 0.45 * fall, 0.0
        else:
            shoulder, elbow, yaw = -0.25, -0.75, 0.0
        if not aiming and pose != "die" and gun in ("rifle", "sniper", "mg"):  # hands on the weapon at the chest
            shoulder, elbow, yaw = (shoulder * 0.3 - 0.35, -1.25, 0.0) if sx < 0 else (shoulder * 0.3 - 0.5, -1.35, 0.25)
        if not aiming and pose != "die" and gun == "rocket" and sx < 0:  # steadying the launcher on the shoulder
            shoulder, elbow, yaw = -0.6, -1.5, 0.0
        if gun == "pistol" and not aiming and pose != "die" and sx > 0:
            shoulder, elbow = 0.05 + (0.35 * amp * swing if moving else 0.0), -0.15
        upper = _limb(0.1 * build, 0.09 * build, upper_l, 0.1 * build, "cloth")
        upper.merge(box(0.105 * build, 0.07, 0.105 * build, "team", center=(0.0, -0.08, 0.0)))  # arm band
        roll = sx * (0.06 + 1.2 * fall)
        model.add(f"arm_{side}", upper, offset=(sx * 0.27 * build, 0.47, 0.0), rot=(shoulder, yaw, roll),
                  parent="torso")
        fore = _limb(0.09 * build, 0.075 * build, fore_l, 0.09 * build, "cloth")
        fore.merge(sphere(0.045, "skin", 3, 8, (0.0, -fore_l - 0.04, 0.0), (0.85, 1.1, 0.9)))  # hand
        fore.merge(cylinder(0.046, 0.046, 0.04, "leather", 8, "y", (0.0, -fore_l + 0.02, 0.0)))  # cuff
        model.add(f"forearm_{side}", fore, offset=(0.0, -upper_l, 0.0), rot=(elbow, 0.0, 0.0),
                  parent=f"arm_{side}")

    # weapon (child of the torso; placed per pose)
    w = _weapon(gun, rng)
    if gun == "pistol":
        if aiming:
            # in the right hand, at the end of the straight arm
            model.add("weapon", w, offset=(0.0, -fore_l - 0.08, 0.0), rot=(math.pi / 2, 0.0, 0.0),
                      parent="forearm_r")
        else:
            model.add("weapon", w, offset=(-0.24 * build, 0.02, 0.05), rot=(math.pi / 2 - 0.2, 0.0, 0.0),
                      parent="torso")
    elif gun == "rocket":
        if aiming:
            model.add("weapon", w, offset=(-0.2 * build, 0.6, 0.0), parent="torso")
        else:
            model.add("weapon", w, offset=(-0.2 * build, 0.58, -0.05), rot=(0.12, 0.0, 0.0), parent="torso")
    else:
        if aiming:
            model.add("weapon", w, offset=(-0.12 * build, 0.44, 0.3), rot=(0.0, 0.03, 0.0), parent="torso")
        else:  # port arms: diagonally across the chest, muzzle up and to the left
            # (when dying it is let go and settles flat across the body)
            model.add("weapon", w, offset=(0.0, 0.28, 0.24), rot=(-0.95, 0.0, -0.75), parent="torso")
    if pose == "die":  # the whole body tips over backwards about the feet
        p = model.parts["pelvis"]
        p.rot = (-1.45 * fall * fall * (3 - 2 * fall), 0.0, 0.0)
        if fall > 0:  # the weapon is let go: turn it towards the flattest angle
            wpart = model.parts["weapon"]
            start = wpart.rot
            best, best_top = start, None
            steps = [k * math.pi / 8 for k in range(-8, 8)]
            for rx in steps:
                for rz in steps:
                    wpart.rot = (rx, 0.0, rz)
                    top = max(v[1] for t in _part_world(model, "weapon") for v in t[:3])
                    if best_top is None or top < best_top - 1e-6:
                        best, best_top = wpart.rot, top
            wpart.rot = tuple(a + (b - a) * fall for a, b in zip(start, best))
    if pose in ("run", "crouch", "die"):  # keep the lowest point on the ground
        low = min(v[1] for t in model.world_mesh().tris for v in t[:3])
        p = model.parts["pelvis"]
        p.offset = (p.offset[0], p.offset[1] - low, p.offset[2])
    return model


# =========================================================================== registry

UNITS = {
    "tank": (tank, TANK_VARIANTS),
    "plane": (plane, PLANE_VARIANTS),
    "boat": (boat, BOAT_VARIANTS),
    "soldier": (soldier, SOLDIER_VARIANTS),
}


def build(kind, variant=None, seed=0, **kwargs):
    """build("tank", "heavy", seed=3) -> Model. variant defaults to the kind's first."""
    try:
        fn, variants = UNITS[kind]
    except KeyError:
        raise ValueError(f"unknown unit kind {kind!r}: use one of {sorted(UNITS)}") from None
    return fn(variant or variants[0], seed, **kwargs)
