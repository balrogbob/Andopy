"""The shoot-em-up kit: everything a scrolling shooter needs, made to be
seen from above (or the side) with the nose along +z. Player ships
(interceptor, striker, gunship and delta) bank in "bank" and carry muzzle
sockets, an engine socket and a small hitbox in meta. Enemies (a drone, a
fighter, a bomber, a turret pod, a kamikaze dart, a carrier, a saucer and a
mine) carry their hit points, score and a suggested flight pattern; bosses
(a battleship, a fortress, a serpent and a mothership) have turrets that
turn in "attack" and a glowing weak point. Bullets fly along +z; pickups
spin in "spin". Backdrop tiles are 8 m squares of ground or space seen
from above, and a stage lays a long strip of them (scrolling along +z) with
ground turrets and, in meta, the timed waves of enemies with their
formation paths.

On the "arcade" atlas, shared with the tower defence kit.
"""

import math

from .. import assembly as asm
from .. import registry
from .. import shapes as S
from ..mesh import (Mesh, box, cylinder, flat_poly, loft, ring, rot_x, rot_y, rot_z, sphere, translate,
                    uv_density, wing)
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import fin, meta_size, torus

LAYOUT = "arcade"
TAU = N.TAU
TILE = 8.0


def _rng(*key):
    return N.rng_for("shmup", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _hull(stations, mats, sides=8, seg_mats=None):
    """A body along z from [(z, half width, half height, centre y)], nose first."""
    return loft([ring((0.0, y, z), rx, ry, sides, "z") for z, rx, ry, y in stations], mats, seg_mats=seg_mats)


def _pair(mesh, x=0.0, y=0.0, z=0.0, dihedral=0.0):
    left = mesh.transformed(translate(x, y, z), rot_z(dihedral))
    return Mesh().merge(left).merge(left.mirrored_x())


def _engine(m, at, r, mat="hull_plate_dark"):
    x, y, z = at
    m.merge(cylinder(r, r * 0.85, r * 1.6, mat, 8, "z", (x, y, z)))
    m.merge(cylinder(r * 0.7, r * 0.3, r * 1.4, "engine_glow", 8, "z", (x, y, z - r * 1.4)))


# --------------------------------------------------------------------------- player ships

SHIPS = ["interceptor", "striker", "gunship", "delta"]
# speed (m/s), hitbox radius (m), shots, bombs, shield
SHIP_STATS = {"interceptor": (14.0, 0.25, 2, 2, 0), "striker": (11.0, 0.3, 3, 3, 0),
              "gunship": (8.0, 0.4, 5, 3, 1), "delta": (12.0, 0.3, 2, 2, 1)}


def ship(variant="interceptor", seed=0, paint="hull_hero"):
    """A player's ship, nose along +z, about 3 m long; it rolls in "bank"."""
    speed, hitbox, shots, bombs, shield = SHIP_STATS[variant]
    m = _model(f"shmup_{variant}_{seed}", "ship", ship=variant, speed=speed, hitbox=hitbox, shots=shots,
               bombs=bombs, shield=shield, player=True)
    b = Mesh()
    muzzles = []
    with uv_density(2.0):
        if variant == "interceptor":
            b.merge(_hull([(1.8, 0.02, 0.02, 0.0), (1.1, 0.22, 0.18, 0.0), (0.0, 0.32, 0.25, 0.02),
                           (-1.2, 0.3, 0.22, 0.0), (-1.4, 0.24, 0.18, 0.0)], paint))
            b.merge(_pair(wing(1.3, 0.4, 1.4, sweep=0.9, thickness=0.08, mats=paint, tip_mat="paint_red"),
                          0.2, 0.0, 0.3))
            b.merge(_pair(wing(0.5, 0.2, 0.45, sweep=0.3, thickness=0.05, mats=paint), 0.1, 0.25, -0.9, 1.2))
            _engine(b, (0.0, 0.0, -1.4), 0.18)
            muzzles = [(-1.5, 0.0, 0.0), (1.5, 0.0, 0.0)]
            for x, _, _ in muzzles:
                b.merge(cylinder(0.05, 0.05, 0.8, "gunmetal", 6, "z", (x, 0.0, 0.1)))
            muzzles = [(x, 0.0, 0.5) for x, _, _ in muzzles]
        elif variant == "striker":
            b.merge(_hull([(1.6, 0.05, 0.05, 0.0), (0.9, 0.3, 0.2, 0.0), (-0.6, 0.4, 0.28, 0.0),
                           (-1.4, 0.34, 0.24, 0.0)], paint))
            b.merge(_pair(wing(1.4, 0.7, 1.1, sweep=0.35, thickness=0.1, mats=paint, tip_mat="paint_red"),
                          0.3, -0.05, 0.4))
            for sx in (-1, 1):
                _engine(b, (sx * 0.9, 0.0, -1.1), 0.2)
                b.merge(cylinder(0.06, 0.06, 1.0, "gunmetal", 6, "z", (sx * 1.35, -0.05, 0.1)))
            muzzles = [(0.0, 0.0, 1.7), (-1.35, -0.05, 0.6), (1.35, -0.05, 0.6)]
        elif variant == "gunship":
            b.merge(_hull([(1.5, 0.3, 0.2, 0.0), (0.9, 0.55, 0.32, 0.0), (-0.9, 0.6, 0.35, 0.0),
                           (-1.6, 0.45, 0.3, 0.0)], paint, sides=6))
            b.merge(_pair(box(1.0, 0.18, 1.6, paint, center=(0.5, 0.0, -0.2), top=(0.7, 0.9)), 0.4))
            for sx in (-1, 1):
                b.merge(box(0.4, 0.35, 1.6, "hull_plate_dark", center=(sx * 1.4, 0.0, -0.4)))
                _engine(b, (sx * 1.4, 0.0, -1.3), 0.17)
                for k in (0, 1):
                    b.merge(cylinder(0.05, 0.05, 0.9, "gunmetal", 6, "z", (sx * (0.6 + k * 0.5), -0.1, 1.1)))
                    muzzles.append((sx * (0.6 + k * 0.5), -0.1, 1.6))
            muzzles.insert(0, (0.0, 0.0, 1.6))
        elif variant == "delta":
            body = Mesh()
            fin(body, [(0.0, 0.0, 1.9), (1.6, 0.0, -1.3), (0.0, 0.0, -0.9)], paint)
            fin(body, [(0.0, 0.0, 1.9), (0.0, 0.0, -0.9), (-1.6, 0.0, -1.3)], paint)
            b.merge(body)
            b.merge(_hull([(1.9, 0.02, 0.02, 0.02), (0.6, 0.25, 0.2, 0.05), (-1.0, 0.3, 0.18, 0.05)], paint, 6))
            for sx in (-1, 1):
                fin(b, [(sx * 1.2, 0.0, -1.0), (sx * 1.3, 0.5, -1.25), (sx * 1.25, 0.0, -1.3)], "paint_red")
            _engine(b, (0.0, 0.05, -1.0), 0.2)
            muzzles = [(0.0, 0.0, 2.0)]
        else:
            raise ValueError(variant)
        b.merge(sphere(0.2, "cockpit", 3, 8, (0.0, 0.18, 0.55), stretch=(0.9, 0.7, 1.8)))
    m.add("body", b)
    H.joint(m, "body", "z", -0.6, 0.6)
    for i, mz in enumerate(muzzles):
        asm.add_socket(m, f"muzzle_{i}", mz, (0.0, 0.0, 1.0), part="body", kind="weapon")
    asm.add_socket(m, "engine", (0.0, 0.0, -1.6), (0.0, 0.0, -1.0), part="body", kind="effect")
    asm.add_socket(m, "shield", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), part="body", kind="effect")
    meta_size(m)
    return m


def ship_clips(variant, seed=0, **params):
    return asm.joint_clips(lambda: ship(variant, seed, **params), 8, 6, "bank")


# --------------------------------------------------------------------------- enemies

ENEMIES = ["drone", "fighter", "bomber", "turret_pod", "kamikaze", "carrier", "saucer", "mine"]
# hp, score, speed, pattern (a suggestion for the game)
ENEMY_STATS = {"drone": (2, 50, 6.0, "sine"), "fighter": (5, 120, 8.0, "swoop"), "bomber": (20, 400, 3.0, "line"),
               "turret_pod": (12, 200, 0.0, "ground"), "kamikaze": (1, 80, 14.0, "dive"),
               "carrier": (60, 1500, 1.5, "line"), "saucer": (8, 250, 5.0, "zigzag"), "mine": (3, 60, 1.0, "drift")}


def enemy(variant="drone", seed=0):
    """An enemy craft, nose along -z (toward the player); spinning parts
    turn in "run"."""
    hp, score, speed, pattern = ENEMY_STATS[variant]
    m = _model(f"shmup_{variant}_{seed}", "enemy", enemy=variant, hp=hp, score=score, speed=speed, pattern=pattern)
    b = Mesh()
    m.add("body", b)
    spin_part = None
    guns = []
    with uv_density(2.0):
        if variant == "drone":
            b.merge(sphere(0.45, "hull_foe", 3, 8, stretch=(1.0, 0.6, 1.0)))
            b.merge(sphere(0.16, "boss_eye", 2, 6, (0.0, 0.0, -0.38)))
            ring_ = torus(0.75, 0.07, "gunmetal", 12, 4)
            for k in range(3):
                a = TAU * k / 3
                ring_.merge(box(0.08, 0.04, 0.4, "gunmetal", center=(0.0, 0.0, 0.0))
                            .transformed(rot_y(a)), translate(math.sin(a) * 0.55, 0.0, math.cos(a) * 0.55))
            spin_part = ring_
            guns = [(0.0, 0.0, -0.45)]
        elif variant == "fighter":
            b.merge(_hull([(-1.4, 0.02, 0.02, 0.0), (-0.8, 0.22, 0.16, 0.0), (0.6, 0.3, 0.22, 0.0),
                           (1.0, 0.24, 0.18, 0.0)], "hull_foe"))
            fwd = wing(1.0, 0.3, 1.2, sweep=-0.5, thickness=0.07, mats="hull_foe", tip_mat="armour_red")
            b.merge(_pair(fwd.transformed(rot_y(math.pi)), 0.2, 0.0, -0.1))
            b.merge(sphere(0.17, "visor", 2, 6, (0.0, 0.15, -0.5), stretch=(0.8, 0.6, 1.5)))
            _engine(b, (0.0, 0.0, 1.1), 0.15)
            guns = [(-0.8, 0.0, -1.0), (0.8, 0.0, -1.0)]
        elif variant == "bomber":
            b.merge(_hull([(-2.0, 0.3, 0.25, 0.0), (-1.2, 0.6, 0.4, 0.0), (1.2, 0.6, 0.4, 0.0),
                           (2.0, 0.4, 0.3, 0.0)], "hull_foe", 6))
            b.merge(_pair(wing(1.6, 0.9, 2.4, sweep=0.0, thickness=0.14, mats="hull_foe",
                               tip_mat="armour_red").transformed(rot_y(math.pi)), 0.4, 0.0, -0.6))
            for sx in (-1.4, 1.4):
                _engine(b, (sx, 0.0, 1.3), 0.25)
            b.merge(box(0.6, 0.3, 1.4, "hazard", center=(0.0, -0.4, 0.0)))
            guns = [(0.0, -0.4, 0.0)]
        elif variant == "turret_pod":
            b.merge(S.lathe([(1.2, 0.0), (1.1, 0.35), (0.8, 0.5), (0.0, 0.5)], 8, "hull_plate_dark"))
            head = Mesh()
            head.merge(sphere(0.55, "hull_foe", 3, 8, (0.0, 0.2, 0.0), stretch=(1.0, 0.7, 1.0)))
            for sx in (-0.18, 0.18):
                head.merge(cylinder(0.07, 0.07, 1.0, "gunmetal", 6, "z", (sx, 0.25, -0.6)))
            head.merge(sphere(0.12, "boss_eye", 2, 6, (0.0, 0.45, -0.35)))
            m.add("turret", head, (0.0, 0.5, 0.0), parent="body")
            H.joint(m, "turret", "y", -1.4, 1.4)
            asm.add_socket(m, "gun_0", (0.0, 0.25, -1.1), (0.0, 0.0, -1.0), part="turret", kind="weapon")
            m.meta["ground"] = True
        elif variant == "kamikaze":
            b.merge(_hull([(-1.2, 0.01, 0.01, 0.0), (-0.3, 0.2, 0.2, 0.0), (0.6, 0.16, 0.16, 0.0)], "hull_foe", 6))
            for k in range(3):
                a = TAU * k / 3
                vane = Mesh()
                fin(vane, [(0.0, 0.15, 0.2), (0.0, 0.5, 0.7), (0.0, 0.14, 0.6)], "armour_red")
                b.merge(vane.transformed(rot_z(a)))
            b.merge(cylinder(0.12, 0.05, 0.4, "engine_glow", 6, "z", (0.0, 0.0, 0.8)))
            b.merge(sphere(0.1, "boss_eye", 2, 6, (0.0, 0.0, -0.9)))
        elif variant == "carrier":
            b.merge(_hull([(-3.5, 0.6, 0.4, 0.0), (-2.5, 1.4, 0.7, 0.0), (2.5, 1.4, 0.7, 0.0),
                           (3.5, 1.0, 0.55, 0.0)], "hull_foe", 6))
            b.merge(box(1.6, 0.5, 4.0, "station_deck", center=(0.0, 0.7, 0.0)))
            b.merge(box(0.6, 0.9, 1.0, "hull_plate_dark", center=(0.9, 1.3, 1.2)))
            for x in (-0.9, 0.9):                                   # launch bays
                b.merge(box(0.6, 0.4, 0.05, "lamp_red", center=(x, 0.0, -3.0)))
            for sx in (-1.0, 0.0, 1.0):
                _engine(b, (sx, 0.0, 3.6), 0.3)
            guns = [(-1.2, 0.5, -2.0), (1.2, 0.5, -2.0)]
            for g in guns:
                b.merge(cylinder(0.2, 0.2, 0.3, "gunmetal", 8, "y", g))
            m.meta["launches"] = "drone"
        elif variant == "saucer":
            b.merge(S.lathe([(0.0, -0.25), (0.6, -0.2), (1.2, 0.0), (0.6, 0.15), (0.0, 0.2)], 14, "hull_foe"))
            b.merge(sphere(0.45, "cockpit", 3, 10, (0.0, 0.15, 0.0), stretch=(1.0, 0.7, 1.0)))
            lights = Mesh()
            for k in range(8):
                a = TAU * k / 8
                lights.merge(sphere(0.08, "lamp_red" if k % 2 else "lamp_amber", 2, 5,
                                    (math.cos(a) * 1.05, 0.03, math.sin(a) * 1.05)))
            spin_part = lights
            guns = [(0.0, -0.25, 0.0)]
        elif variant == "mine":
            b.merge(sphere(0.5, "hull_plate_dark", 3, 8))
            for k in range(10):
                a, e = TAU * k / 10 * 1.618 % TAU, math.acos(1 - 2 * (k + 0.5) / 10)
                d = (math.sin(e) * math.cos(a), math.cos(e), math.sin(e) * math.sin(a))
                spike = S.lathe([(0.07, 0.0), (0.0, 0.3)], 4, "steel")
                yaw, pitch = math.atan2(d[0], d[2]), math.acos(max(-1.0, min(1.0, d[1])))
                b.merge(spike.transformed(rot_y(yaw), rot_x(pitch)), translate(d[0] * 0.45, d[1] * 0.45, d[2] * 0.45))
            b.merge(sphere(0.12, "lamp_red", 2, 5, (0.0, 0.5, 0.0)))
            m.meta["explodes"] = 2.5
        else:
            raise ValueError(variant)
    if spin_part is not None:
        m.add("spinner", spin_part, (0.0, 0.0, 0.0), parent="body")
        H.joint(m, "spinner", "y", 0.0, TAU, spin=TAU)
    for i, g in enumerate(guns):
        asm.add_socket(m, f"gun_{i}", g, (0.0, 0.0, -1.0), part="body", kind="weapon")
    m.meta["hitbox"] = round(max(0.35, (b.bounds()[1][0] - b.bounds()[0][0]) * 0.35), 2)
    meta_size(m)
    return m


def enemy_clips(variant, seed=0):
    build = lambda: enemy(variant, seed)  # noqa: E731
    return asm.joint_clips(build, 8, 8, "run") if build().joints else H.idle(build)


# --------------------------------------------------------------------------- bosses

BOSSES = ["battleship", "fortress", "serpent", "mothership"]


def _turret(r=0.5, barrels=2, mat="hull_foe"):
    t = Mesh()
    t.merge(cylinder(r, r * 0.85, r * 0.6, mat, 8, "y", (0.0, r * 0.3, 0.0)))
    for k in range(barrels):
        x = (k - (barrels - 1) / 2) * r * 0.45
        t.merge(cylinder(r * 0.12, r * 0.12, r * 2.0, "gunmetal", 6, "z", (x, r * 0.35, -r * 1.3)))
    return t


def boss(variant="battleship", seed=0):
    """A boss, nose along -z: turrets turn in "attack", and its weak point
    (meta["weak_point"], a socket) glows. meta hp and phases."""
    m = _model(f"shmup_boss_{variant}_{seed}", "boss", boss=variant)
    b = Mesh()
    turrets = []
    with uv_density(1.0):
        if variant == "battleship":
            b.merge(_hull([(-9.0, 0.5, 0.5, 0.0), (-7.0, 2.6, 1.2, 0.0), (5.0, 3.0, 1.4, 0.0), (8.0, 2.4, 1.2, 0.0)],
                          "hull_boss", 6))
            b.merge(box(3.0, 1.6, 4.0, "hull_plate_dark", center=(0.0, 1.8, 2.0), top=(0.7, 0.8)))
            b.merge(box(1.8, 1.2, 2.0, "hull_boss", center=(0.0, 3.0, 2.2), top=(0.8, 0.8)))
            for sx in (-2.0, 0.0, 2.0):
                _engine(b, (sx, 0.0, 8.2), 0.7)
            turrets = [(0.0, 1.4, -5.0, 0.9, 3), (-1.6, 1.3, -1.8, 0.6, 2), (1.6, 1.3, -1.8, 0.6, 2),
                       (0.0, 3.6, 2.2, 0.5, 2), (-2.2, 1.2, 5.5, 0.5, 2), (2.2, 1.2, 5.5, 0.5, 2)]
            weak = (0.0, 2.7, 3.25)
            hp, phases = 600, 3
        elif variant == "fortress":
            b.merge(box(12.0, 1.6, 12.0, "hull_boss", center=(0.0, 0.8, 0.0), top=(0.85, 0.85)))
            b.merge(box(6.0, 1.4, 6.0, "hull_plate_dark", center=(0.0, 2.3, 0.0), top=(0.8, 0.8)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(cylinder(1.2, 1.4, 2.4, "hull_boss", 8, "y", (sx * 5.0, 1.2, sz * 5.0)))
                    turrets.append((sx * 5.0, 2.4, sz * 5.0, 0.8, 2))
            turrets.append((0.0, 3.0, -1.8, 0.7, 3))
            weak = (0.0, 3.1, 0.6)
            hp, phases = 900, 3
            m.meta["ground"] = True
        elif variant == "serpent":
            hp, phases = 500, 2
            weak = None
        elif variant == "mothership":
            b.merge(S.lathe([(0.0, -1.2), (5.0, -0.9), (9.0, -0.2), (9.0, 0.2), (6.0, 0.8), (2.5, 1.6), (0.0, 1.8)],
                            20, "hull_boss", seg_mats=["hull_plate_dark", "hull_boss", "energy_violet", "hull_boss",
                                                       "hull_boss", "hull_plate_dark"]))
            for k in range(6):
                a = TAU * k / 6
                turrets.append((math.cos(a) * 6.0, 0.6, math.sin(a) * 6.0, 0.6, 2))
            b.merge(cylinder(2.0, 2.0, 0.3, "hull_plate_dark", 16, "y", (0.0, -1.15, 0.0)))
            weak = (0.0, -1.35, 0.0)
            hp, phases = 1200, 4
        else:
            raise ValueError(variant)
    m.add("body", b)
    if variant == "serpent":                                        # a chain of segments that sways
        n = 10
        prev = "body"
        b.merge(_hull([(-2.2, 0.3, 0.3, 0.0), (-1.4, 1.3, 1.0, 0.0), (0.6, 1.5, 1.1, 0.0), (1.4, 1.1, 0.9, 0.0)],
                      "hull_boss", 8))
        for sx in (-1, 1):
            b.merge(S.lathe([(0.25, 0.0), (0.0, 1.6)], 5, "bone").transformed(rot_x(-1.1), rot_z(sx * 0.5)),
                    translate(sx * 0.8, 0.8, -0.4))
            b.merge(sphere(0.25, "boss_eye", 2, 6, (sx * 0.65, 0.55, -1.3)))
        turrets.append((0.0, -0.6, -1.9, 0.4, 1))
        for k in range(n):
            r = 1.0 - 0.06 * k
            seg = Mesh()
            seg.merge(sphere(r, "hull_boss", 3, 8, (0.0, 0.0, 0.9 * r), stretch=(1.0, 0.85, 1.0)))
            seg.merge(S.lathe([(0.25 * r, 0.0), (0.0, 0.8 * r)], 4, "armour_red"), translate(0.0, 0.7 * r, 0.9 * r))
            if k == n - 1:
                fin(seg, [(0.0, 0.0, 1.6 * r), (1.0, 0.0, 3.0), (0.0, 0.0, 2.4)], "armour_red")
                fin(seg, [(0.0, 0.0, 1.6 * r), (0.0, 0.0, 2.4), (-1.0, 0.0, 3.0)], "armour_red")
            name = f"seg_{k}"
            m.add(name, seg, (0.0, 0.0, 1.4 if k == 0 else 1.75 * (1.0 - 0.06 * (k - 1))), parent=prev)
            H.joint(m, name, "y", -0.35, 0.35)
            prev = name
        weak = (0.0, 0.0, -0.2)
    for i, (x, y, z, r, barrels) in enumerate(turrets):
        name = f"turret_{i}"
        m.add(name, _turret(r, barrels), (x, y, z), parent="body")
        H.joint(m, name, "y", -1.2, 1.2)
        asm.add_socket(m, f"gun_{i}", (0.0, r * 0.35, -r * 2.3), (0.0, 0.0, -1.0), part=name, kind="weapon")
    if weak is not None:
        b.merge(sphere(0.6 if variant != "serpent" else 0.4, "boss_eye", 3, 8, weak))
        asm.add_socket(m, "weak_point", weak, (0.0, 1.0, 0.0), part="body", kind="target")
    m.meta.update(hp=hp, phases=phases, score=hp * 20, turrets=len(turrets), weak_point="weak_point")
    meta_size(m)
    return m


def boss_clips(variant, seed=0):
    return asm.joint_clips(lambda: boss(variant, seed), 12, 6, "attack")


# --------------------------------------------------------------------------- bullets and pickups

BULLETS = ["player_shot", "enemy_orb", "laser", "spread_shot", "missile", "bomb", "beam"]


def bullet(variant="player_shot", seed=0):
    """A shot flying along +z, centred on the origin (the beam is 1 m long,
    to stretch)."""
    m = _model(f"shmup_bullet_{variant}_{seed}", "projectile", bullet=variant)
    b = Mesh()
    with uv_density(4.0):
        if variant == "player_shot":
            b.merge(sphere(0.12, "shot_yellow", 2, 6, stretch=(1.0, 1.0, 3.0)))
        elif variant == "enemy_orb":
            b.merge(sphere(0.18, "shot_pink", 2, 8))
            b.merge(sphere(0.1, "glow", 2, 6, (0.0, 0.1, 0.0)))
        elif variant == "laser":
            b.merge(cylinder(0.06, 0.06, 1.2, "laser_cyan", 6, "z"))
        elif variant == "spread_shot":
            for a in (-0.3, 0.0, 0.3):
                b.merge(sphere(0.08, "plasma_green", 2, 5, stretch=(1.0, 1.0, 2.5)).transformed(rot_y(a)),
                        translate(math.sin(a) * 0.3, 0.0, math.cos(a) * 0.3 - 0.3))
        elif variant == "missile":
            body = S.lathe([(0.0, -0.4), (0.07, -0.38), (0.07, 0.25), (0.0, 0.42)], 8, "missile_body",
                           seg_mats=["gunmetal", "missile_body", "paint_red"])
            b.merge(body.transformed(rot_x(math.pi / 2)))
            for k in range(4):
                vane = Mesh()
                fin(vane, [(0.0, 0.07, -0.38), (0.0, 0.07, -0.2), (0.0, 0.18, -0.4)], "gunmetal")
                b.merge(vane.transformed(rot_z(k * math.pi / 2)))
            b.merge(cylinder(0.05, 0.01, 0.3, "engine_glow", 6, "z", (0.0, 0.0, -0.55)))
        elif variant == "bomb":
            b.merge(sphere(0.25, "paint_black", 3, 8, stretch=(1.0, 1.0, 1.4)))
            for k in range(4):
                vane = Mesh()
                fin(vane, [(0.0, 0.1, -0.3), (0.0, 0.25, -0.5), (0.0, 0.1, -0.5)], "hazard")
                b.merge(vane.transformed(rot_z(k * math.pi / 2)))
        elif variant == "beam":
            b.merge(cylinder(0.3, 0.3, 1.0, "energy_blue", 8, "z"))
            b.merge(cylinder(0.12, 0.12, 1.02, "glow", 6, "z"))
        else:
            raise ValueError(variant)
    m.add("body", b)
    m.meta.update(speed={"beam": 0.0, "bomb": 6.0, "missile": 18.0, "enemy_orb": 9.0}.get(variant, 30.0),
                  player=variant in ("player_shot", "laser", "spread_shot", "missile", "bomb", "beam"),
                  damage={"player_shot": 1, "laser": 2, "spread_shot": 1, "missile": 4, "bomb": 20, "beam": 6,
                          "enemy_orb": 1}[variant])
    meta_size(m)
    return m


PICKUPS = ["weapon", "shield", "speed", "bomb", "life", "score_gem", "coin"]
_BADGE = {"weapon": "power_weapon", "shield": "power_shield", "speed": "power_speed", "bomb": "power_bomb",
          "life": "power_life"}


def pickup(variant="weapon", seed=0):
    """A pickup that floats and spins in "spin": a capsule wearing its badge,
    a gem or a coin."""
    m = _model(f"shmup_pickup_{variant}_{seed}", "pickup", pickup=variant,
               value={"score_gem": 500, "coin": 100}.get(variant, 0))
    p = Mesh()
    with uv_density(2.0):
        if variant in _BADGE:
            p.merge(cylinder(0.45, 0.45, 0.25, "chrome", 12, "z"))
            for side in (-1, 1):                                    # the badge on both faces
                pts, uvs = [], []
                for k in range(12):
                    a = TAU * k / 12 * side
                    pts.append((math.cos(a) * 0.43, math.sin(a) * 0.43, side * 0.13))
                    uvs.append((0.5 + 0.5 * math.cos(a) * side, 0.5 - 0.5 * math.sin(a)))
                p.poly(pts, _BADGE[variant], outward=(0.0, 0.0, 0.0), uvs=uvs)
            p.merge(torus(0.47, 0.06, "gold", 16, 4).transformed(rot_x(math.pi / 2)))
        elif variant == "score_gem":
            p.merge(S.lathe([(0.0, -0.5), (0.4, 0.0), (0.28, 0.2), (0.0, 0.25)], 8, "score_gem"))
        elif variant == "coin":
            p.merge(cylinder(0.4, 0.4, 0.08, "gold", 16, "z"))
            p.merge(torus(0.4, 0.04, "gold", 16, 4).transformed(rot_x(math.pi / 2)))
        else:
            raise ValueError(variant)
    m.add("body", Mesh())
    m.add("spinner", p, (0.0, 0.8, 0.0), parent="body")
    H.joint(m, "spinner", "y", 0.0, TAU, spin=TAU / 2)
    m.meta["radius"] = 0.6
    meta_size(m)
    return m


def pickup_clips(variant, seed=0):
    return asm.joint_clips(lambda: pickup(variant, seed), 8, 8, "spin")


# --------------------------------------------------------------------------- backdrops and stages

BACKDROPS = ["ocean", "forest", "city", "desert", "station", "space"]


def backdrop(variant="ocean", seed=0):
    """An 8 m square of ground (or space) seen from above, top at y = 0,
    with low scenery on it; tile them along +z to scroll."""
    rng = _rng("backdrop", variant, seed)
    m = Mesh()
    h = TILE / 2
    mat = {"ocean": "ocean_deep", "forest": "canopy_top", "city": "rooftops", "desert": "sand",
           "station": "station_deck", "space": "starfield"}[variant]
    with uv_density(1.0):
        quad = flat_poly([(0.0, 0.0), (TILE, 0.0), (TILE, TILE), (0.0, TILE)], 0.0, mat, cell=TILE)
        m.merge(quad, translate(-h, 0.0, -h))
        if variant == "ocean":
            for _ in range(rng.randrange(0, 2)):
                c = (rng.uniform(-2.5, 2.5), rng.uniform(-2.5, 2.5))
                m.merge(N.rock(rng, rng.uniform(0.5, 1.2), "rock", 0.5, c=c))
        elif variant == "forest":
            for _ in range(rng.randrange(3, 7)):
                c = (rng.uniform(-3.4, 3.4), 0.0, rng.uniform(-3.4, 3.4))
                r = rng.uniform(0.6, 1.1)
                m.merge(sphere(r, "leaves", 2, 7, (c[0], r * 0.6, c[2]), stretch=(1.0, 0.6, 1.0)))
        elif variant == "city":
            for i in range(2):
                for j in range(2):
                    if rng.random() < 0.7:
                        w, d, hh = rng.uniform(1.8, 3.0), rng.uniform(1.8, 3.0), rng.uniform(0.6, 2.4)
                        m.merge(box(w, hh, d, {"default": "concrete", "top": "roof_tar"},
                                    center=(-2.0 + i * 4.0, hh / 2, -2.0 + j * 4.0)))
        elif variant == "desert":
            for _ in range(rng.randrange(1, 4)):
                c = (rng.uniform(-3.0, 3.0), rng.uniform(-3.0, 3.0))
                m.merge(N.rock(rng, rng.uniform(0.4, 1.0), "sandstone", 0.6, c=c))
        elif variant == "station":
            for k in range(rng.randrange(1, 4)):
                x, z = rng.uniform(-3.0, 3.0), rng.uniform(-3.0, 3.0)
                m.merge(box(rng.uniform(0.6, 1.6), rng.uniform(0.3, 0.8), rng.uniform(0.6, 1.6),
                            rng.pick(["panel_tech", "hull_plate_dark", "plate_bolted"]), center=(x, 0.3, z)))
            m.merge(box(0.3, 0.06, TILE, "energy_blue", center=(rng.pick([-2.0, 2.0]), 0.03, 0.0)))
        elif variant == "space":
            if rng.random() < 0.5:
                c = (rng.uniform(-2.0, 2.0), rng.uniform(-2.0, 2.0))
                m.merge(N.rock(rng, rng.uniform(0.5, 1.4), "asteroid", 0.8, c=c), translate(0.0, 0.5, 0.0))
    return H.one(f"shmup_bg_{variant}_{seed}", m, "tile", LAYOUT, footprint=[TILE, TILE], theme=variant)


STAGES = ["ocean", "forest", "city", "space"]
_STAGE_ENEMIES = {"ocean": ["drone", "fighter", "bomber", "kamikaze"], "forest": ["drone", "fighter", "saucer", "mine"],
                  "city": ["fighter", "kamikaze", "bomber", "saucer"], "space": ["drone", "saucer", "mine", "carrier"]}
_STAGE_BOSS = {"ocean": "battleship", "forest": "serpent", "city": "fortress", "space": "mothership"}
_FORMATIONS = {"line": [[-6, 0], [6, 0]], "vee": [[0, 0], [-2, 2], [2, 2], [-4, 4], [4, 4]],
               "column": [[0, 0], [0, 3], [0, 6], [0, 9]], "arc": [[-6, 2], [-3, 0], [0, -1], [3, 0], [6, 2]]}
_PATHS = {"sine": [[-6, 0], [-3, -10], [3, -20], [-3, -30], [6, -40]], "swoop": [[-8, 0], [0, -12], [8, -6], [10, 0]],
          "line": [[0, 0], [0, -40]], "dive": [[0, 0], [0, -6], ["player"]],
          "zigzag": [[-6, 0], [6, -8], [-6, -16], [6, -24]], "drift": [[0, 0], [1, -40]]}


def stage(variant="ocean", seed=0, length=160.0, waves=10):
    """A scrolling stage: a strip of backdrop tiles 24 m wide and length
    metres long along +z (the player flies toward +z), with ground turrets.
    meta["waves"] lists when each wave comes (in metres of scroll), which
    enemy, how many, its formation offsets and the flight path relative to
    where it enters; the boss waits at the end."""
    rng = _rng("stage", variant, seed)
    sc = asm.scene(f"shmup_stage_{variant}_{seed}", LAYOUT)
    rows = max(4, int(round(length / TILE)))
    cols = 3
    ground = {"ocean": "ocean", "forest": "forest", "city": "city", "space": "space"}[variant]
    for r in range(rows):
        for c in range(cols):
            v = ground
            if variant == "space" and 0.3 < r / rows < 0.6:
                v = "station"
            elif variant == "ocean" and r > rows * 0.75:
                v = "desert"
            x, z = (c - (cols - 1) / 2) * TILE, (r + 0.5) * TILE
            asm.place(sc, registry.build("shmup/backdrop", v, seed=(r * 3 + c) % 5), (x, 0.0, z),
                      rng.randrange(4) * math.pi / 2, name=f"bg_{c}_{r}")
    turrets = []
    if variant != "space":
        for k in range(max(1, rows // 4)):
            z = rng.uniform(0.2, 0.85) * rows * TILE
            x = rng.uniform(-9.0, 9.0)
            y = 2.4 if variant == "city" else 0.0
            asm.place(sc, registry.build("shmup/enemy", "turret_pod", seed=k), (x, y, z), 0.0, name=f"turret_{k}")
            turrets.append([round(x, 2), round(y, 2), round(z, 2)])
    pool = _STAGE_ENEMIES[variant]
    out = []
    n = int(waves)
    for k in range(n):
        e = pool[k % len(pool)] if k < len(pool) else rng.pick(pool)
        form = rng.pick(list(_FORMATIONS))
        if e in ("bomber", "carrier"):
            form = "line" if e == "bomber" else "column"
        out.append({"wave": k + 1, "at": round((k + 1) * rows * TILE * 0.85 / (n + 1), 1), "enemy": e,
                    "count": 1 if e == "carrier" else len(_FORMATIONS[form]), "formation": _FORMATIONS[form],
                    "path": _PATHS[ENEMY_STATS[e][3]] if ENEMY_STATS[e][3] in _PATHS else _PATHS["line"],
                    "enter_x": round(rng.uniform(-6.0, 6.0), 1)})
    out.append({"wave": n + 1, "at": round(rows * TILE * 0.92, 1), "boss": _STAGE_BOSS[variant]})
    sc.meta.update(footprint=[cols * TILE, rows * TILE], scroll="+z", scroll_speed=4.0, width=cols * TILE,
                   length=rows * TILE, turrets=turrets, waves=out, boss=_STAGE_BOSS[variant], theme=variant)
    return sc


register("shmup", "ship", ship, SHIPS, ("shmup", "ship", "vehicle"), LAYOUT, clips=ship_clips,
         params={"paint": Param("hull_hero", doc="the hull's colour", choices=["hull_hero", "armour_blue",
                                                                              "armour_red", "white_paint"])},
         doc="player ships: interceptor, striker, gunship and delta")
register("shmup", "enemy", enemy, ENEMIES, ("shmup", "enemy", "vehicle"), LAYOUT, clips=enemy_clips,
         doc="a drone, a fighter, a bomber, a turret pod, a kamikaze dart, a carrier, a saucer and a mine")
register("shmup", "boss", boss, BOSSES, ("shmup", "boss", "enemy"), LAYOUT, clips=boss_clips,
         doc="bosses: a battleship, a fortress, a serpent and a mothership")
register("shmup", "bullet", bullet, BULLETS, ("shmup", "projectile", "effect"), LAYOUT,
         doc="the player's shot, an enemy orb, a laser, a spread shot, a missile, a bomb and a beam")
register("shmup", "pickup", pickup, PICKUPS, ("shmup", "pickup"), LAYOUT, clips=pickup_clips,
         doc="weapon, shield, speed, bomb and life capsules, a score gem and a coin")
register("shmup", "backdrop", backdrop, BACKDROPS, ("shmup", "tile"), LAYOUT,
         doc="8 m squares of ocean, forest, city, desert, station deck or space, seen from above")
register("shmup", "stage", stage, STAGES, ("shmup", "level"), LAYOUT,
         doc="a scrolling stage over ocean, forest, city or space, with its waves",
         params={"length": Param(160.0, 48.0, 800.0, "the strip's length in metres"),
                 "waves": Param(10, 1, 60, "how many waves before the boss")})
