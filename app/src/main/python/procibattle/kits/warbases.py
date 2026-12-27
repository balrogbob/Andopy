"""The warfront kit's buildings, building sites, wrecks, ore and obstacles (registered by kits/warfront.py). A
building stands on its footprint, one metre a cell, its front to +z."""

import math

from .. import warkinds as K
from ..mesh import Mesh, uv_density
from . import nature as N
from .warshapes import (TAU, at, ball, bev, blade, both, bx, clips, cyl, greeble, hull, join, model, posed, shard,
                        torus, tube, wave)

WRECKS = ["machine", "flesh", "shards", "rubble", "nest", "ruin"]
NODES = ["ore", "ore_rich", "vent"]
DOODADS = ["rust", "glacier", "verdant", "ash", "deck"]


def _rng(*key):
    return N.rng_for("warfront", *key)


# --------------------------------------------------------------------------- the Compact


def _slab(n, h=0.12):
    """A poured pad with cut corners and a kerb of lamps."""
    w = n - 0.16
    m = join(bev(w, h, w, "fr_pad", 0, h / 2, 0, 0.05))
    for x in (-1, 1):
        for z in (-1, 1):
            m.merge(cyl(0.05, 0.05, 0.12, "fr_dark", x * (w / 2 - 0.12), h + 0.06, z * (w / 2 - 0.12), sides=6))
            m.merge(ball(0.045, "fr_lamp", x * (w / 2 - 0.12), h + 0.14, z * (w / 2 - 0.12), lat=3, lon=6))
    return m


def _block(sx, sy, sz, x, y, z, mat="fr_plate", roof="fr_steel", b=0.06, lip=True):
    """A bevelled block with a roof plate and a parapet."""
    m = bev(sx, sy, sz, mat, x, y + sy / 2, z, b)
    if lip:
        m.merge(bx(sx * 0.84, 0.05, sz * 0.84, roof, x, y + sy + 0.02, z))
    return m


def _stack(x, z, y0, h, r=0.11):
    return join(cyl(r, r * 0.8, h, "fr_steel", x, y0 + h / 2, z, sides=10),
                cyl(r * 1.1, r * 1.1, 0.08, "fr_stripe", x, y0 + h * 0.86, z, sides=10),
                cyl(r * 0.55, r * 0.55, 0.02, "fr_dark", x, y0 + h + 0.005, z, sides=10))


def _fan(r=0.26):
    return join(*[at(bx(r * 1.7, 0.02, r * 0.35, "fr_dark"), ry=k * TAU / 6, rz=0.0, y=0.001 * k) for k in range(3)],
                cyl(r * 0.2, r * 0.2, 0.06, "fr_steel", sides=8))


def _duct(r=0.3):
    return join(cyl(r * 1.15, r * 1.1, 0.14, "fr_steel", 0, 0.07, 0, sides=12),
                cyl(r, r, 0.02, "fr_scorch", 0, 0.145, 0, sides=12))


def _command(m, rng):
    body = join(_slab(5), _block(3.4, 0.9, 3.0, 0, 0.12, -0.5), _block(2.2, 0.7, 1.9, 0, 1.02, -0.7),
                bx(1.7, 0.24, 0.1, "fr_glass", 0, 1.46, 0.28), both(bx(0.1, 0.24, 1.3, "fr_glass", 1.13, 1.46, -0.7)),
                bx(2.4, 0.06, 0.5, "team_plate", 0, 1.08, 0.62), both(bx(0.5, 0.06, 2.4, "team_plate", 1.4, 1.08,
                                                                         -0.6)),
                bx(1.4, 0.72, 0.12, "fr_hatch", 0, 0.5, 1.03), both(bev(0.36, 1.0, 0.4, "fr_steel", 0.95, 0.6, 1.1)),
                bx(1.5, 0.03, 1.1, "fr_stripe", 0, 0.14, 1.7), both(_stack(1.4, -1.7, 0.9, 0.9)),
                both(tube([(1.75, 0.3, -1.2), (2.1, 0.3, -1.2), (2.1, 0.3, 0.6), (1.72, 0.3, 0.6)], 0.09, "fr_steel")),
                both(cyl(0.34, 0.34, 0.7, "fr_steel", 2.02, 0.47, 1.6, sides=12, caps=("fr_steel", "team_plate"))),
                at(greeble(rng, 1.7, 1.3, 0, ["fr_vent", "fr_steel", "fr_dark"], 7), 0, 1.76, -0.75))
    m.add("body", body)
    m.add(
        "dish",
        join(
            cyl(0.05, 0.07, 0.4, "fr_dark", 0, 0.2, 0),
            at(
                join(cyl(0.05, 0.5, 0.16, "la_pale", 0, 0, 0.1, "z", 14),
                     tube([(0, 0, 0.1), (0, 0, 0.42)], 0.02, "fr_dark", 4),
                     ball(0.05, "fr_lamp", 0, 0, 0.45, lat=3, lon=6)), 0, 0.46, 0, -0.6)), (0.6, 1.76, -1.1),
        parent="body")
    m.add(
        "light",
        join(cyl(0.02, 0.02, 0.5, "fr_dark", 0, 0.25, 0, sides=4), ball(0.05, "team_light", 0, 0.52, 0, lat=3, lon=6)),
        (-0.8, 1.76, -1.3), parent="body")
    return 12, 4, lambda t: {"dish": (0, TAU * t, 0)}


def _depot(m, rng):
    m.add(
        "body",
        join(
            _slab(2), *[
                join(cyl(0.38, 0.38, 0.62, "fr_plate", x, 0.43, z, sides=12, caps=("fr_plate", "fr_steel")),
                     cyl(0.4, 0.4, 0.1, "team_plate", x, 0.5, z, sides=12)) for x, z in ((-0.45, -0.42), (0.45, -0.42))
            ], _block(1.5, 0.42, 0.66, 0, 0.12, 0.42), bx(0.5, 0.3, 0.06, "fr_hatch", -0.35, 0.3, 0.77),
            bx(0.4, 0.2, 0.05, "fr_vent", 0.4, 0.32, 0.77),
            tube([(-0.45, 0.76, -0.42), (0, 0.9, -0.42), (0.45, 0.76, -0.42)], 0.05, "fr_steel"),
            bx(0.9, 0.04, 0.3, "team_plate", 0.0, 0.62, 0.42)))
    m.add("fan", _fan(0.14), (0.45, 0.63, 0.42), parent="body")
    return 3, 10, lambda t: {"fan": (0, TAU / 6 * t, 0)}


def _pump(m, rng):
    m.add(
        "body",
        join(
            _slab(3), cyl(0.9, 0.75, 0.6, "fr_steel", 0, 0.42, 0, sides=16),
            cyl(0.5, 0.5, 0.04, "ore_gas", 0, 0.73, 0, sides=16), torus(0.62, 0.09, "fr_plate", 20, 6, 0.74), *[
                at(
                    join(cyl(0.3, 0.3, 0.95, "fr_plate", 0, 0.6, 0, sides=12),
                         ball(0.3, "team_plate", 0, 1.07, 0, (1, 0.5, 1), 4, 12, True),
                         cyl(0.31, 0.31, 0.08, "fr_stripe", 0, 0.6, 0, sides=12)),
                    math.cos(a) * 1.12, 0,
                    math.sin(a) * 1.12) for a in (TAU / 8, 3 * TAU / 8, 5 * TAU / 8)
            ], tube([(0.8, 0.8, -0.8), (0.3, 1.2, -0.3), (0, 1.2, 0)], 0.08, "fr_steel"),
            tube([(-0.8, 0.8, -0.8), (-0.3, 1.2, -0.3), (0, 1.2, 0)], 0.08, "fr_steel"),
            _block(0.7, 0.5, 0.6, 0.8, 0.12, 0.85), bx(0.4, 0.3, 0.05, "fr_hatch", 0.8, 0.32, 1.17)))
    m.add(
        "piston",
        join(cyl(0.12, 0.12, 0.7, "fr_steel", 0, 0, 0, sides=10), cyl(0.24, 0.24, 0.14, "fr_dark", 0, 0.35, 0,
                                                                      sides=10)), (0, 1.0, 0), parent="body")
    return 6, 8, lambda t: {"piston": (0, 0, 0, 0, 0.14 * wave(t), 0)}


def _barracks(m, rng):
    m.add(
        "body",
        join(_slab(3), _block(2.3, 0.72, 1.7, 0, 0.12, -0.35), _block(1.0, 0.5, 0.9, -0.55, 0.84, -0.6),
             bx(0.7, 0.2, 0.06, "fr_glass", -0.55, 1.14, -0.12), bx(0.8, 0.56, 0.08, "fr_hatch", 0.45, 0.42, 0.53),
             both(bev(0.2, 0.8, 0.3, "fr_steel", 0.5, 0.5, 0.55)).transformed(N.translate(0.45, 0, 0)),
             bx(1.0, 0.05, 1.3, "team_plate", 0.55, 0.88, -0.4), bx(0.9, 0.02, 0.6, "fr_stripe", 0.45, 0.13, 1.0),
             _block(0.6, 0.36, 0.5, -0.9, 0.12, 0.95), *[bx(0.3, 0.16, 0.2, "fr_steel", x, 0.2, 1.1) for x in (-0.2, )],
             at(greeble(rng, 0.8, 0.7, 0, ["fr_vent", "fr_dark"], 4), -0.55, 1.38, -0.6)))
    m.add("flag",
          join(cyl(0.02, 0.02, 0.9, "fr_dark", 0, 0.45, 0, sides=4), bx(0.02, 0.24, 0.4, "team_plate", 0, 0.74, 0.21)),
          (0.95, 0.86, -0.95), parent="body")
    return 6, 8, lambda t: {"flag": (0, 0.35 * wave(t), 0.0)}


def _armoury(m, rng):
    m.add(
        "body",
        join(_slab(3), _block(2.0, 0.66, 1.6, 0.1, 0.12, -0.3),
             at(cyl(0.62, 0.62, 1.9, "fr_steel", sides=14, axis="x"), 0.1, 0.72, -0.4),
             *[at(cyl(0.65, 0.65, 0.14, "team_plate", sides=14, axis="x"), x, 0.72, -0.4) for x in (-0.5, 0.7)],
             bx(0.9, 0.5, 0.08, "fr_hatch", 0.1, 0.38, 0.54), _stack(-1.05, -0.95, 0.12, 1.5, 0.14),
             _stack(-1.05, -0.5, 0.12, 1.25,
                    0.14), *[bev(0.24, 0.24, 0.6, "fr_dark", x, 0.26, 1.0) for x in (-0.8, -0.45)],
             *[cyl(0.07, 0.07, 0.5, "fr_plate", x, 0.44, 1.0, "z", 8) for x in (-0.8, -0.45)]))
    m.add(
        "arm",
        join(cyl(0.09, 0.09, 0.5, "fr_stripe", 0, 0.25, 0), bx(0.1, 0.1, 0.8, "fr_stripe", 0, 0.5, 0.3),
             ball(0.05, "fr_flame", 0, 0.42, 0.68, lat=3, lon=6)), (0.85, 0.12, 0.85), parent="body")
    return 8, 8, lambda t: {"arm": (0, 0.9 * wave(t), 0)}


def _turret(m, rng):
    m.add(
        "body",
        join(_slab(2), cyl(0.62, 0.46, 0.5, "fr_plate", 0, 0.37, 0, sides=8),
             cyl(0.5, 0.5, 0.08, "team_plate", 0, 0.65, 0, sides=8),
             *[bev(0.2, 0.3, 0.3, "fr_steel", x, 0.27, z) for x in (-0.62, 0.62) for z in (-0.62, 0.62)]))
    m.add(
        "gun",
        join(bev(0.5, 0.36, 0.54, "fr_steel", 0, 0.2, 0), both(cyl(0.06, 0.05, 0.7, "fr_dark", 0.14, 0.22, 0.5, "z",
                                                                   8)), bx(0.3, 0.06, 0.3, "team_plate", 0, 0.4, -0.05),
             at(cyl(0.02, 0.14, 0.05, "la_pale", 0, 0, 0, "z", 8), -0.3, 0.42, -0.1)), (0, 0.7, 0), parent="body")
    return 8, 3, lambda t: {"gun": (0, 0.5 * wave(t), 0)}


def _works(m, rng):
    m.add(
        "body",
        join(
            _slab(4), _block(3.1, 1.1, 2.3, 0, 0.12, -0.55), *[
                at(bx(2.9, 0.3, 0.5, "fr_glass", 0, 0.15, 0, (1, 0.2), (0, -0.15)), 0, 1.24, z)
                for z in (-1.3, -0.7, -0.1)
            ], bx(1.7, 0.92, 0.1, "fr_hatch", -0.35, 0.6, 0.62),
            both(bev(0.24, 1.2, 0.36, "fr_steel", 0.98, 0.7, 0.66)).transformed(N.translate(-0.35, 0, 0)),
            bx(1.8, 0.03, 1.0, "fr_stripe", -0.35, 0.14, 1.3), bx(3.2, 0.14, 0.24, "team_plate", 0, 1.12, 0.64),
            _stack(1.3, -1.35, 1.2, 0.9, 0.15), _stack(0.9, -1.45, 1.2, 0.7, 0.12),
            _block(0.9, 0.7, 0.8, 1.35, 0.12, 1.2), bx(0.5, 0.2, 0.05, "fr_vent", 1.35, 0.5, 1.62),
            both(bx(0.14, 0.05, 2.2, "team_plate", 1.45, 1.24, -0.6))))
    m.add("crane", join(bx(0.14, 0.14, 2.0, "fr_stripe", 0, 0, 0), bx(0.3, 0.2, 0.3, "fr_dark", 0, 0, 0.4)),
          (0.55, 1.62, -0.6), parent="body")
    return 8, 6, lambda t: {"crane": (0, 0, 0, 0.8 * wave(t) - 0.5, 0, 0)}


def _proving(m, rng):
    m.add(
        "body",
        join(
            _slab(3), _block(1.5, 0.6, 1.2, -0.5, 0.12, -0.6), _block(0.8, 0.9, 0.7, -0.75, 0.72, -0.7),
            bx(0.6, 0.18, 0.05, "fr_glass", -0.75, 1.36, -0.34), bx(1.0, 0.04, 1.0, "fr_scorch", 0.8, 0.14, 0.75),
            bev(0.12, 0.7, 1.1, "fr_plate", 1.3, 0.47, 0.7), *[
                cyl(0.16 - k * 0.05, 0.16 - k * 0.05, 0.02, ("team_plate", "fr_plate", "team_plate")[k],
                    1.23 - k * 0.004, 0.5, 0.7, "x", 14) for k in range(3)
            ], bx(0.9, 0.05, 0.7, "team_plate", -0.4, 0.77, -0.2)))
    m.add(
        "gun",
        join(cyl(0.3, 0.36, 0.3, "fr_dark", 0, 0.15, 0, sides=10), bev(0.44, 0.36, 0.6, "fr_steel", 0, 0.48, 0),
             cyl(0.09, 0.075, 1.2, "fr_steel", 0, 0.52, 0.8, "z", 10),
             cyl(0.12, 0.12, 0.2, "fr_dark", 0, 0.52, 1.35, "z", 10)), (-0.75, 0.12, 0.75), (0, math.pi / 2, 0),
        parent="body")
    return 8, 6, lambda t: {"gun": (0, 0.12 * wave(t), 0, -0.12 * max(0, wave(t, 0.25)), 0, 0)}


def _airfield(m, rng):
    m.add(
        "body",
        join(
            _slab(4), cyl(1.25, 1.25, 0.1, "fr_dark", 0.45, 0.17, 0.45, sides=24, caps=("fr_dark", "fr_steel")),
            torus(1.0, 0.04, "fr_stripe", 28, 4, 0.23), torus(0.45, 0.04, "team_plate", 20, 4, 0.23), *[
                ball(0.05, "fr_lamp", 0.45 + math.cos(a) * 1.18, 0.24, 0.45 + math.sin(a) * 1.18, lat=3, lon=6)
                for a in (k * TAU / 8 for k in range(8))
            ], _block(1.0, 1.5, 1.0, -1.25, 0.12, -1.25), bev(1.3, 0.34, 1.3, "fr_steel", -1.25, 1.8, -1.25),
            bx(1.14, 0.2, 1.32, "fr_glass", -1.25, 1.82, -1.25), bx(1.32, 0.2, 1.14, "fr_glass", -1.25, 1.82, -1.25),
            bx(1.0, 0.06, 1.0, "team_plate", -1.25, 2.0, -1.25), _block(1.8, 0.5, 0.6, 0.6, 0.12, -1.45),
            bx(1.4, 0.05, 0.3, "team_plate", 0.6, 0.68, -1.45), _block(0.6, 0.5, 1.6, -1.5, 0.12, 0.6), *[
                cyl(0.18, 0.18, 0.5, "fr_plate", -1.5, 0.87, z, sides=10, caps=("fr_plate", "fr_dark"))
                for z in (0.1, 0.6, 1.1)
            ]))
    m.add("dish", join(cyl(0.03, 0.03, 0.24, "fr_dark", 0, 0.12, 0), bx(0.7, 0.16, 0.06, "la_pale", 0, 0.3, 0)),
          (-1.25, 2.03, -1.25), parent="body")
    return 8, 8, lambda t: {"dish": (0, TAU / 2 * t, 0)}


# --------------------------------------------------------------------------- the skarn


def _mound(n, h, rng, mat="sk_hide", lobes=9, spread=0.12):
    """A swollen foot with roots that run out to the edge of the footprint."""
    r = n / 2 - 0.1
    prof = [(0.0, 1.0), (0.45, 0.94), (0.72, 0.62), (0.9, 0.24), (1.0, 0.02)]
    a0 = rng.uniform(0, TAU)
    rings = []
    for f, y in prof:
        row = []
        for k in range(28):
            a = TAU * k / 28
            d = r * f * (1 - spread * f + spread * f * math.cos(lobes * a + a0))
            row.append((math.cos(a) * d, y * h, math.sin(a) * d))
        rings.append(row)
    m = Mesh()
    for j in range(len(rings) - 1):
        for k in range(28):
            k2 = (k + 1) % 28
            m.poly([rings[j][k], rings[j][k2], rings[j + 1][k2], rings[j + 1][k]], "sk_root" if j >= 2 else mat,
                   outward=(0, -h * 2, 0))
    for k in range(5):
        a = a0 + TAU * (k + rng.uniform(-0.2, 0.2)) / 5
        c, s = math.cos(a), math.sin(a)
        m.merge(
            tube([(c * r * 0.4, h * 0.9, s * r * 0.4), (c * r * 0.75, h * 0.55, s * r * 0.75),
                  (c * r * 1.0, 0.03, s * r * 1.0)], [0.1 * n / 3, 0.08 * n / 3, 0.03], "sk_vein", 5))
    return m


def _spikes(rng, n, r, y, size, lean=0.4, mat="sk_bone"):
    out = Mesh()
    a0 = rng.uniform(0, TAU)
    for k in range(n):
        a = a0 + TAU * k / n
        out.merge(
            at(at(shard(size * rng.uniform(0.75, 1.15), size * 0.14, mat, 5, 0.2), rx=0, rz=-lean),
               math.cos(a) * r, y,
               math.sin(a) * r, 0, -a))
    return out


def _sacs(rng, n, r, y, size):
    a0 = rng.uniform(0, TAU)
    return join(*[
        ball(size * rng.uniform(0.7, 1.1), "sk_sac",
             math.cos(a0 + TAU * k / n) * r, y,
             math.sin(a0 + TAU * k / n) * r, lat=4, lon=8) for k in range(n)
    ])


def _shellcap(r, h, y, n=6, team=True):
    """Plates that lap over each other round a dome."""
    out = Mesh()
    for k in range(n):
        a = TAU * k / n
        pts = [(r * 0.25, h), (r * 0.7, h * 0.8), (r * 1.05, h * 0.3)]
        wide = math.pi / n * 1.25
        prev = None
        for i, (rr, yy) in enumerate(pts):
            row = [(math.cos(a + d) * rr, y + yy + (0.05 if d == 0 else 0), math.sin(a + d) * rr)
                   for d in (-wide, 0, wide)]
            if prev:
                for q in (0, 1):
                    out.poly([prev[q], prev[q + 1], row[q + 1], row[q]],
                             "team_hide" if team and k % 2 == 0 and i == 1 else "sk_shell", outward=(0, y - r, 0))
            prev = row
    return out


def _heart(m, rng):
    m.add(
        "body",
        join(_mound(5, 0.9, rng), _spikes(rng, 8, 1.75, 0.35, 1.1, 0.5), _sacs(rng, 7, 1.5, 0.55, 0.3),
             both(tube([(1.9, 0.1, 1.2), (1.5, 1.4, 0.9), (0.6, 2.0, 0.4)], [0.2, 0.14, 0.03], "sk_bone", 7)),
             both(tube([(1.9, 0.1, -1.2), (1.5, 1.4, -0.9), (0.6, 2.0, -0.4)], [0.2, 0.14, 0.03], "sk_bone", 7))))
    m.add(
        "heart",
        join(
            ball(0.95, "sk_flesh", 0, 0, 0, (1, 0.85, 1.1), 8, 14), at(_shellcap(0.9, 0.75, 0, 6), 0, 0.16, 0),
            ball(0.3, "sk_sac", 0, 0.75, 0.1, lat=5, lon=10), *[
                tube([(math.cos(a) * 0.8, 0.2, math.sin(a) * 0.8), (math.cos(a) * 1.25, 0.1, math.sin(a) * 1.25),
                      (math.cos(a) * 1.5, -0.5, math.sin(a) * 1.5)], [0.12, 0.1, 0.09], "sk_vein", 6)
                for a in (0.4, 1.5, 2.7, 3.8, 5.2)
            ]), (0, 1.15, 0), parent="body")

    def beat(t):
        k = max(0.0, wave(t)) + 0.5 * max(0.0, wave(t, 0.7))
        return {"heart": (0.03 * k, 0.02 * k, 0, 0, 0.09 * k, 0)}

    return 8, 7, beat


def _pod(m, rng):
    m.add("body", join(_mound(2, 0.3, rng, lobes=6), _spikes(rng, 5, 0.7, 0.15, 0.45, 0.7)))
    m.add(
        "pod",
        join(ball(0.52, "sk_sac", 0, 0, 0, (1, 1.05, 1), 6, 12), at(_shellcap(0.52, 0.5, 0, 5), 0, 0.12, 0),
             torus(0.46, 0.07, "sk_flesh", 14, 5, -0.2)), (0, 0.55, 0), parent="body")
    return 6, 5, lambda t: {"pod": (0.05 * wave(t), 0, 0.05 * wave(t, 0.25), 0, 0.03 * wave(t), 0)}


def _siphon(m, rng):
    m.add(
        "body",
        join(_mound(3, 0.5, rng, lobes=7), torus(0.62, 0.17, "sk_flesh", 18, 6, 0.55),
             cyl(0.5, 0.5, 0.03, "ore_gas", 0, 0.52, 0, sides=16), _sacs(rng, 5, 1.05, 0.4, 0.22)))
    for k in range(4):
        a = TAU * (k + 0.5) / 4
        m.add(
            f"gill_{k}",
            tube([(0.75, 0, 0), (0.95, 0.75, 0), (0.45, 1.15, 0), (0.1, 0.85, 0)], [0.17, 0.14, 0.09, 0.02], "sk_shell",
                 6), (0, 0.4, 0), (0, a, 0), parent="body")
    return 6, 6, lambda t: {f"gill_{k}": (0, 0, 0.14 * wave(t, k / 4)) for k in range(4)}


def _clutch(m, rng):
    eggs = []
    for k in range(6):
        a = TAU * k / 6 + 0.3
        eggs.append(
            join(
                ball(0.24, "sk_sac",
                     math.cos(a) * 0.85, 0.5,
                     math.sin(a) * 0.85, (1, 1.25, 1), 5, 8),
                torus(0.2, 0.05, "sk_flesh", 10, 4,
                      0.36).transformed(N.translate(math.cos(a) * 0.85, 0,
                                                    math.sin(a) * 0.85))))
    m.add(
        "body",
        join(_mound(3, 0.42, rng, lobes=8), *eggs, _spikes(rng, 7, 1.2, 0.15, 0.55, 0.8),
             both(tube([(0.5, 0.3, -0.9), (0.5, 1.2, -0.6), (0.1, 1.35, 0.1)], [0.14, 0.1, 0.02], "sk_bone", 6))))
    m.add(
        "maw",
        join(ball(0.42, "sk_flesh", 0, 0, 0, (1, 0.8, 1), 5, 10), at(_shellcap(0.42, 0.36, 0, 5), 0, 0.1, 0),
             ball(0.14, "sk_eye", 0, 0.02, 0.36, lat=4, lon=8)), (0, 0.6, 0), parent="body")
    return 6, 6, lambda t: {"maw": (0.08 * wave(t), 0.2 * wave(t, 0.3), 0, 0, 0.05 * wave(t), 0)}


def _gland(m, rng):
    m.add(
        "body",
        join(_mound(3, 0.55, rng, lobes=5), at(ball(0.62, "sk_sac", 0, 0, 0, (1, 0.8, 1), 6, 12), -0.35, 0.75, -0.25),
             at(_shellcap(0.62, 0.5, 0, 5), -0.35, 0.8, -0.25), at(ball(0.4, "sk_sac", lat=5, lon=10), 0.65, 0.6, 0.4),
             at(_shellcap(0.4, 0.34, 0, 5), 0.65, 0.62, 0.4), _spikes(rng, 6, 1.15, 0.2, 0.6, 0.6)))
    m.add(
        "vane",
        join(tube([(0, 0, 0), (0.2, 0.7, 0), (0.0, 1.1, 0.1)], [0.12, 0.08, 0.02], "sk_bone", 6),
             tube([(0, 0, 0), (-0.25, 0.5, 0.1), (-0.15, 0.85, 0.2)], [0.1, 0.06, 0.01], "sk_bone", 6)),
        (0.35, 0.5, -0.7), parent="body")
    return 6, 5, lambda t: {"vane": (0.12 * wave(t), 0, 0.1 * wave(t, 0.25))}


def _maw(m, rng):
    m.add("body", join(_mound(2, 0.34, rng, lobes=6), _spikes(rng, 6, 0.72, 0.12, 0.45, 0.75)))
    neck = join(
        tube([(0, 0, 0), (0, 0.5, -0.16), (0, 0.85, 0.05)], [0.26, 0.2, 0.2], "sk_hide", 8),
        at(hull([(0.4, 0.13, 0.08, 0.05), (0.12, 0.24, 0.17, 0.03), (-0.16, 0.18, 0.15, 0.02)], "sk_shell", 8), 0, 0.92,
           0.08), at(hull([(0.38, 0.1, 0.05, -0.12), (0.05, 0.18, 0.08, -0.1)], "sk_bone", 8), 0, 0.92, 0.08),
        ball(0.1, "sk_sac", 0, 0.9, 0.36, lat=4, lon=8), both(ball(0.04, "sk_eye", 0.17, 1.04, 0.22, lat=3, lon=6)),
        bx(0.14, 0.04, 0.3, "team_hide", 0, 1.1, 0.02),
        both(tube([(0.2, 0.95, 0.0), (0.42, 1.15, -0.2), (0.34, 1.42, -0.3)], [0.06, 0.05, 0.005], "sk_bone", 5)))
    m.add("gun", neck, (0, 0.24, 0), parent="body")
    return 8, 4, lambda t: {"gun": (0.05 * wave(t, 0.25), 0.45 * wave(t), 0)}


def _warren(m, rng):
    hole = join(
        torus(0.62, 0.2, "sk_flesh", 18, 6), cyl(0.55, 0.55, 0.04, "fr_scorch", 0, 0.0, 0, sides=16), *[
            at(shard(0.3, 0.05, "sk_bone", 4, 0.1),
               math.cos(a) * 0.62, 0.1,
               math.sin(a) * 0.62, 0, -a, 0.9) for a in (TAU * k / 9 for k in range(9))
        ])
    m.add(
        "body",
        join(_mound(4, 0.75, rng, lobes=9), at(hole, 0.0, 0.72, 0.75, 0.5),
             at(ball(0.8, "sk_hide", 0, 0, 0, (1.2, 0.8, 1), 6, 14), 0, 0.85, -0.65),
             at(_shellcap(0.95, 0.8, 0, 7), 0, 0.85, -0.65), _sacs(rng, 6, 1.35, 0.42, 0.24),
             _spikes(rng, 9, 1.55, 0.2, 0.8, 0.6)))
    for k in range(3):
        m.add(
            f"arm_{k}",
            tube([(0, 0, 0), (0.12, 0.7, 0.1), (0.0, 1.1, 0.4), (-0.05, 1.0, 0.65)], [0.12, 0.09, 0.06, 0.01],
                 "sk_vein", 6), (-0.8 + 0.8 * k, 1.1, -0.9), parent="body")
    return 8, 6, lambda t: {f"arm_{k}": (0.15 * wave(t, k / 3), 0, 0.12 * wave(t, k / 3 + 0.25)) for k in range(3)}


def _spire(m, rng):
    m.add(
        "body",
        join(
            _mound(3, 0.5, rng, lobes=6),
            tube([(0, 0.3, 0), (0.1, 1.2, 0.0), (-0.05, 2.0, 0.05), (0.0, 2.7, 0.0)], [0.5, 0.32, 0.2, 0.03],
                 "sk_shell", 10), *[
                     ball(0.17, "sk_sac",
                          math.cos(a) * 0.36, y,
                          math.sin(a) * 0.36, lat=4, lon=8)
                     for a, y in ((0.4, 0.8), (2.2, 1.0), (4.2, 0.75), (5.4, 1.3))
                 ], *[
                     at(shard(0.4, 0.06, "sk_bone"),
                        math.cos(a) * 0.3, y,
                        math.sin(a) * 0.3, 0, -a, -1.0) for a, y in ((1.2, 1.4), (3.2, 1.6), (5.0, 1.8), (0.0, 1.9))
                 ], torus(0.34, 0.06, "team_hide", 14, 5, 1.15)))
    wing = Mesh()
    pts = [(0, 0, 0), (0.75, 0.5, 0.1), (0.95, 0.05, 0.05), (0.6, -0.35, 0.0), (0.1, -0.45, 0)]
    for q in (0.0, -0.02):
        for i in range(1, len(pts) - 1):
            wing.poly([(x, y, z + q) for x, y, z in (pts[0], pts[i], pts[i + 1])], "sk_membrane",
                      outward=(0.5, 0, 1 if q else -1))
    wing.merge(tube([(0, 0, 0), (0.5, 0.4, 0.07), (0.75, 0.5, 0.1)], [0.06, 0.04, 0.005], "sk_bone", 5))
    for k in range(3):
        m.add(f"wing_{k}", wing, (0, 1.5 + 0.1 * k, 0), (0, TAU * k / 3 + 0.6, 0), parent="body")
    return 8, 6, lambda t: {f"wing_{k}": (0, 0.16 * wave(t, k / 3), 0) for k in range(3)}


# --------------------------------------------------------------------------- the lattice


def _dais(n, sides=8):
    """Stepped stone with a lit line round it."""
    r = (n / 2 - 0.1) / math.cos(math.pi / sides) if sides == 4 else n / 2 - 0.08
    ph = math.pi / sides
    from ..shapes import lathe
    return lathe([(r, 0.0), (r, 0.1), (r * 0.94, 0.1), (r * 0.94, 0.14), (r * 0.9, 0.14), (r * 0.86, 0.22),
                  (0.0, 0.22)], sides, seg_mats=["la_stone", "la_stone", "la_light", "la_stone", "la_stone", "la_pale"],
                 phase=ph)


def _pillar(h, r, x, z, lean=0.0, turn=0.0, mat="la_pale"):
    """A blade of ceramic standing on its end, its rose metal foot lit."""
    b = join(blade([(r, 0.0), (r * 0.7, h * 0.7), (0.0, h), (-r * 0.7, h * 0.55), (-r, 0.0)], r * 0.9, mat),
             bx(r * 0.8, 0.1, r * 1.8, "la_rose", 0, 0.05, 0, (0.8, 0.9)))
    return at(at(b, rz=lean), x, 0.2, z, 0, turn)


def _ringed(n, f):
    return join(*[f(TAU * k / n) for k in range(n)])


def _core(m, rng):
    m.add(
        "body",
        join(
            _dais(5),
            _ringed(6, lambda a: _pillar(1.7, 0.42,
                                         math.cos(a) * 1.72,
                                         math.sin(a) * 1.72, 0.0, -a + math.pi / 2)),
            _ringed(
                6, lambda a: at(blade([(0.3, 0), (0, 0.5), (-0.3, 0), (0, -0.1)], 0.12, "team_enamel"),
                                math.cos(a + TAU / 12) * 1.95, 0.3,
                                math.sin(a + TAU / 12) * 1.95, 0, -a - TAU / 12 + math.pi / 2)),
            cyl(0.9, 0.6, 0.4, "la_stone", 0, 0.42, 0, sides=12), torus(0.72, 0.06, "la_light", 20, 4, 0.6)))
    m.add(
        "heart",
        join(at(shard(1.0, 0.55, "la_core", 6, 0.7), 0, 0, 0),
             _ringed(6, lambda a: at(shard(0.5, 0.09, "la_facet", 4, 0.6),
                                     math.cos(a) * 0.8, 0.0,
                                     math.sin(a) * 0.8))), (0, 1.5, 0), parent="body")
    m.add(
        "halo",
        join(
            torus(1.3, 0.07, "la_rose", 28, 5),
            _ringed(6, lambda a: at(bx(0.24, 0.12, 0.36, "team_enamel"),
                                    math.cos(a) * 1.3, 0,
                                    math.sin(a) * 1.3, 0, -a))), (0, 1.9, 0), parent="body")
    return 8, 5, lambda t: {
        "heart": (0, TAU / 6 * t, 0, 0, 0.07 * wave(t), 0), "halo": (0, -TAU / 6 * t, 0, 0, 0.04 * wave(t, 0.4), 0)
    }


def _beacon(m, rng):
    m.add(
        "body",
        join(
            _dais(2),
            _ringed(
                4, lambda a: _pillar(0.62, 0.17,
                                     math.cos(a + 0.785) * 0.62,
                                     math.sin(a + 0.785) * 0.62, 0.0, -a - 0.785 + math.pi / 2)),
            _ringed(
                4, lambda a: at(bx(0.2, 0.06, 0.4, "team_enamel"),
                                math.cos(a) * 0.68, 0.25,
                                math.sin(a) * 0.68, 0, -a))))
    m.add("heart", at(shard(0.62, 0.24, "la_core", 6, 0.6), 0, 0, 0), (0, 0.75, 0), parent="body")
    m.add("halo", _ringed(3, lambda a: ball(0.05, "la_light",
                                            math.cos(a) * 0.42, 0,
                                            math.sin(a) * 0.42, lat=3, lon=6)), (0, 0.85, 0), parent="body")
    return 8, 6, lambda t: {"heart": (0, TAU / 6 * t, 0, 0, 0.05 * wave(t), 0), "halo": (0.2, -TAU / 3 * t, 0)}


def _well(m, rng):
    m.add(
        "body",
        join(
            _dais(3), torus(0.8, 0.13, "la_rose", 22, 6, 0.35), cyl(0.7, 0.7, 0.04, "ore_gas", 0, 0.3, 0, sides=18),
            _ringed(
                4, lambda a: _pillar(1.2, 0.26,
                                     math.cos(a + 0.785) * 1.15,
                                     math.sin(a + 0.785) * 1.15, 0.0, -a - 0.785 + math.pi / 2)),
            _ringed(
                4, lambda a: at(bx(0.3, 0.08, 0.5, "team_enamel"),
                                math.cos(a) * 1.15, 0.26,
                                math.sin(a) * 1.15, 0, -a))))
    m.add("drop", join(at(shard(0.3, 0.2, "la_facet", 6, 1.6)), torus(0.36, 0.035, "la_light", 16, 4)), (0, 1.0, 0),
          parent="body")
    return 8, 7, lambda t: {"drop": (0, TAU / 6 * t, 0, 0, 0.2 * wave(t), 0)}


def _forge(m, rng):
    m.add(
        "body",
        join(
            _dais(3, 6),
            both(
                at(blade([(1.0, 0.0), (0.5, 1.0), (-0.4, 1.5), (-1.0, 0.6), (-0.9, 0.0)], 0.34, "la_pale"), 0.85, 0.2,
                   0, 0, 0, 0.18)),
            both(at(blade([(0.6, 0.0), (0, 0.5), (-0.7, 0.2)], 0.1, "team_enamel"), 1.04, 0.5, 0.0, 0, 0, 0.18)),
            bx(0.9, 0.5, 1.2, "la_stone", 0, 0.45, -0.1, (0.7, 0.8)), at(bx(0.6, 0.02, 0.5, "la_light", 0, 0.71, -0.1)),
            bx(0.7, 0.03, 0.6, "la_rose", 0, 0.235, 0.95)))
    m.add(
        "hammer",
        join(at(shard(0.34, 0.2, "la_facet", 4, 1.0), rx=0),
             _ringed(4, lambda a: ball(0.04, "la_light",
                                       math.cos(a) * 0.32, 0,
                                       math.sin(a) * 0.32, lat=3, lon=5))), (0, 1.25, -0.1), parent="body")
    return 6, 8, lambda t: {"hammer": (0, TAU / 4 * t, 0, 0, 0.16 * wave(t), 0)}


def _prism(m, rng):
    m.add(
        "body",
        join(
            _dais(3, 6),
            _ringed(
                3, lambda a: _pillar(1.0, 0.3,
                                     math.cos(a) * 1.0,
                                     math.sin(a) * 1.0, 0.0, -a + math.pi / 2, "la_stone")),
            _ringed(
                3, lambda a: at(bx(0.5, 0.1, 0.5, "team_enamel"),
                                math.cos(a + TAU / 6) * 0.95, 0.27,
                                math.sin(a + TAU / 6) * 0.95, 0, -a - TAU / 6)),
            cyl(0.5, 0.36, 0.3, "la_rose", 0, 0.37, 0, sides=6)))
    m.add("prism", join(at(shard(0.95, 0.42, "la_facet", 3, 0.75)), torus(0.6, 0.03, "la_light", 18, 4, 0.0)),
          (0, 1.15, 0), parent="body")
    return 8, 6, lambda t: {"prism": (0.05 * wave(t), TAU / 3 * t, 0, 0, 0.05 * wave(t), 0)}


def _spike(m, rng):
    m.add(
        "body",
        join(_dais(2),
             _ringed(4, lambda a: _pillar(0.7, 0.2,
                                          math.cos(a) * 0.55,
                                          math.sin(a) * 0.55, 0.25, -a + math.pi / 2)),
             cyl(0.28, 0.2, 0.3, "la_stone", 0, 0.37, 0, sides=8)))
    m.add(
        "gun",
        join(at(blade([(0.5, 0.0), (0.0, 0.16), (-0.4, 0.05), (0.0, -0.12)], 0.2, "la_pale"), 0, 0, 0),
             at(blade([(0.3, 0), (0, 0.1), (-0.3, 0.02)], 0.06, "team_enamel"), 0, 0.14, 0),
             ball(0.09, "la_core", 0, 0, 0.3, lat=4, lon=8), torus(0.3, 0.025, "la_rose", 14, 4)), (0, 1.0, 0),
        parent="body")
    return 8, 4, lambda t: {"gun": (0, 0.6 * wave(t), 0, 0, 0.04 * wave(t, 0.3), 0)}


def _lathe(m, rng):
    m.add(
        "body",
        join(
            _dais(4),
            both(
                at(blade([(1.5, 0.0), (0.9, 1.3), (-0.5, 1.7), (-1.5, 0.7), (-1.5, 0.0)], 0.4, "la_pale"), 1.2, 0.2,
                   -0.1, 0, 0, 0.15)),
            both(at(blade([(1.0, 0), (0.2, 0.6), (-1.1, 0.3)], 0.12, "team_enamel"), 1.42, 0.5, -0.1, 0, 0, 0.15)),
            at(blade([(0.9, 0.0), (0.4, 1.2), (-0.4, 1.2), (-0.9, 0.0)], 0.36, "la_stone"), 0, 0.2, -1.4, 0,
               math.pi / 2), cyl(0.7, 0.7, 0.06, "la_light", 0, 0.24, 0.1, sides=20),
            torus(0.78, 0.07, "la_rose", 22, 5, 0.27)))
    m.add(
        "ring",
        at(
            join(
                torus(0.8, 0.07, "la_rose", 24, 5),
                _ringed(
                    6, lambda a: at(shard(0.24, 0.07, "la_facet", 4, 0.6),
                                    math.cos(a) * 0.8, 0,
                                    math.sin(a) * 0.8, 0, -a, math.pi / 2))), rx=0.0), (0, 1.2, 0.1), (0.35, 0, 0),
        parent="body")
    m.add("heart", at(shard(0.4, 0.2, "la_core", 6, 0.8)), (0, 1.15, 0.1), parent="body")
    return 8, 7, lambda t: {"ring": (0, TAU / 6 * t, 0), "heart": (0, -TAU / 6 * t, 0, 0, 0.08 * wave(t), 0)}


def _vault(m, rng):
    m.add(
        "body",
        join(
            _dais(3, 4), *[
                at(blade([(0.9, 0.0), (0.0, 1.5), (-0.9, 0.0)], 0.3, "la_stone"),
                   math.cos(a) * 0.95, 0.2,
                   math.sin(a) * 0.95, 0, -a, 0) for a in (0, TAU / 4, TAU / 2, 3 * TAU / 4)
            ], bx(1.1, 0.7, 1.1, "la_stone", 0, 0.55, 0, (0.7, 0.7)),
            *[at(bx(0.3, 0.05, 0.02, "la_light"), 0, 0.5 + 0.12 * k, 0.55 - 0.045 * k, -0.25) for k in range(3)],
            *[at(bx(0.34, 0.08, 0.34, "team_enamel"), x, 0.26, z) for x in (-1.08, 1.08) for z in (-1.08, 1.08)]))
    m.add(
        "eye",
        join(ball(0.24, "la_core", lat=6, lon=12), at(torus(0.4, 0.04, "la_rose", 18, 4), rx=1.2),
             at(torus(0.48, 0.025, "la_light", 18, 4), rx=0.4, rz=0.7)), (0, 1.45, 0), parent="body")
    return 8, 5, lambda t: {"eye": (0, TAU / 1 * t, 0, 0, 0.05 * wave(t), 0)}


def _gate(m, rng):
    arch = join(*[
        at(bx(0.34, 0.5, 0.4, "la_pale" if k % 2 else "la_stone", 0, 0, 0, (0.9, 0.9)),
           math.cos(a) * 1.25, 0.25 + math.sin(a) * 1.55, 0, 0, 0, a)
        for k, a in enumerate(math.pi * i / 10 for i in range(11))
    ])
    m.add(
        "body",
        join(_dais(4), at(arch, z=-0.5),
             both(at(blade([(0.7, 0.0), (0.1, 1.2), (-0.6, 0.0)], 0.3, "la_pale"), 1.62, 0.2, 0.2, 0, 0, 0.1)),
             both(at(blade([(0.5, 0), (0.1, 0.7), (-0.4, 0)], 0.1, "team_enamel"), 1.78, 0.3, 0.2, 0, 0, 0.1)),
             bx(1.5, 0.05, 1.4, "la_rose", 0, 0.24, 0.6), both(bx(0.08, 0.04, 1.3, "la_light", 0.62, 0.28, 0.6))))
    m.add("veil", join(at(cyl(1.02, 1.02, 0.02, "la_core", sides=20, axis="z"), 0, 0, 0)), (0, 1.0, -0.5),
          parent="body")
    m.add("orbs",
          _ringed(3, lambda a: at(shard(0.26, 0.09, "la_facet", 4, 0.8),
                                  math.cos(a) * 1.5, 0,
                                  math.sin(a) * 0.9)), (0, 2.1, -0.4), parent="body")
    return 8, 6, lambda t: {"veil": (0, 0, TAU / 20 * wave(t)), "orbs": (0, 0.5 * wave(t), 0, 0, 0.08 * wave(t), 0)}


# --------------------------------------------------------------------------- together

_made = {}


def _building(variant):
    if variant not in _made:
        s = K.BUILDINGS[variant]
        m = model(f"warfront_{variant}", "building", building=variant, people=s["people"], footprint=[s["w"], s["h"]])
        with uv_density(1.0):
            frames, fps, f = globals()[f"_{variant}"](m, _rng(variant))
        lo, hi = m.world_mesh().bounds()
        m.meta["height"] = round(hi[1], 3)
        table = {"idle": (1, 1, True, lambda t: f(0.0)), "work": (frames, fps, True, f)}
        if "gun" in m.parts and s["weapon"]:
            table["attack"] = (4, 14, False,
                               lambda t: {"gun": (-0.06 * (1 - t), 0, 0, 0, 0, -0.1 * max(0.0, 1 - 2 * t))})
        _made[variant] = m, clips(m, table)
    return _made[variant]


def building(variant="command", seed=0):
    """A building of one of the three peoples on its footprint, its front to +z."""
    m, got = _building(variant)
    out = posed(got["idle"]["models"][0], {})
    out.meta = dict(m.meta)
    return out


def building_clips(variant, seed=0):
    return {k: dict(v, models=list(v["models"])) for k, v in _building(variant)[1].items()}


def site(variant="compact", seed=0, size=3, stage=0):
    """A building going up: size cells across, stage 0 (begun), 1 (half way) or 2 (nearly there)."""
    rng = _rng("site", variant, size, seed)
    n, h = size, 0.5 + 0.22 * size
    up = (stage + 1) / 3
    m = model(f"warfront_site_{variant}_{size}_{stage}", "building", people=variant, footprint=[size, size],
              stage=stage)
    b = Mesh()
    with uv_density(1.0):
        if variant == "compact":
            b.merge(_slab(n))
            w = n / 2 - 0.35
            k = max(2, n)
            for i in range(k):
                for j in range(k):
                    if 0 < i < k - 1 and 0 < j < k - 1:
                        continue
                    x, z = -w + 2 * w * i / (k - 1), -w + 2 * w * j / (k - 1)
                    b.merge(bx(0.07, h * up + 0.2, 0.07, "fr_stripe", x, 0.12 + (h * up + 0.2) / 2, z))
            for lv in range(stage + 1):
                y = 0.12 + h * (lv + 1) / 3
                for s in (-1, 1):
                    b.merge(bx(2 * w, 0.05, 0.06, "fr_steel", 0, y, s * w))
                    b.merge(bx(0.06, 0.05, 2 * w, "fr_steel", s * w, y, 0))
            if stage:
                b.merge(_block(1.5 * w, h * 0.6 * stage / 1.5, 1.4 * w, 0, 0.12, 0, "fr_steel", "fr_dark"))
            if stage == 2:
                b.merge(
                    at(greeble(rng, 1.3 * w, 1.2 * w, 0, ["fr_plate", "fr_vent"], 4 + n), 0, 0.12 + h * 0.8 + 0.04, 0))
            b.merge(greeble(rng, 2 * w - 0.3, 2 * w - 0.3, 0.12, ["fr_stripe", "fr_steel", "fr_plate"], 3 + n))
        elif variant == "skarn":
            b.merge(_mound(n, 0.22 + 0.12 * stage, rng, lobes=5 + n))
            r = (n / 2 - 0.3) * (0.45 + 0.22 * stage)
            b.merge(ball(r, "sk_sac", 0, r * 0.55, 0, (1, 0.95, 1), 7, 14))
            for k in range(6):
                a = TAU * k / 6
                b.merge(
                    tube([(math.cos(a) * r * 1.3, 0.05, math.sin(a) * r * 1.3),
                          (math.cos(a + 0.3) * r * 1.03, r * 0.7, math.sin(a + 0.3) * r * 1.03),
                          (math.cos(a + 0.7) * r * 0.3, r * 1.52, math.sin(a + 0.7) * r * 0.3)], [0.1, 0.08, 0.03],
                         "sk_flesh", 5))
            if stage:
                b.merge(_spikes(rng, 4 + n, r * 1.25, 0.1, 0.25 * n * 0.6 * stage / 2 + 0.1, 0.5))
        elif variant == "lattice":
            b.merge(_dais(n))
            b.merge(
                _ringed(
                    3 + n, lambda a: at(
                        shard(h * (0.35 + 0.3 * stage), 0.05 * n, "la_facet" if stage < 2 else "la_pale", 4, 0.5),
                        math.cos(a) * n * 0.33, 0.5 + h * 0.3 * (2 - stage),
                        math.sin(a) * n * 0.33, 0, -a, 0.25 * (2 - stage))))
            b.merge(
                at(shard(h * (0.3 + 0.25 * stage), 0.1 * n * (0.6 + 0.2 * stage), "la_core", 6, 0.6), 0, 0.5 + h * 0.3,
                   0))
            b.merge(torus(n * 0.36, 0.03, "la_light", 24, 4, 0.3 + 0.2 * stage))
        else:
            raise ValueError(variant)
    m.add("body", b)
    m.meta["height"] = round(b.bounds()[1][1], 3)
    return m


def wreck(variant="machine", seed=0, size=1.0):
    """What's left: of a machine, a creature, a construct (or of their bases: rubble, a nest, a ruin)."""
    rng = _rng("wreck", variant, seed)
    m, r = Mesh(), size / 2
    base = variant in ("rubble", "nest", "ruin")

    def spot(far=0.85):
        a, d = rng.uniform(0, TAU), r * math.sqrt(rng.uniform(0.02, 1)) * far
        return math.cos(a) * d, math.sin(a) * d

    with uv_density(0.8):
        m.merge(
            cyl(
                r * 0.95, r * 0.8, 0.03, {
                    "machine": "fr_scorch", "rubble": "fr_scorch", "flesh": "sk_flesh", "nest": "sk_root",
                    "shards": "la_stone", "ruin": "la_stone"
                }[variant], 0, 0.015, 0, sides=14))
        n = 14 + int(size * 4) if base else 7
        for k in range(n):
            x, z = spot()
            u = rng.uniform(0.12, 0.3) * (0.6 + 0.4 * size)
            turn = (rng.uniform(-0.7, 0.7), rng.uniform(0, TAU), rng.uniform(-0.7, 0.7))
            if variant in ("machine", "rubble"):
                mat = ("fr_plate", "fr_steel", "fr_scorch", "fr_dark", "team_plate")[k % 5]
                m.merge(at(bx(u * 1.5, u * rng.uniform(0.2, 0.7), u, mat), x, u * 0.35, z, *turn))
                if k % 5 == 0:
                    m.merge(
                        tube([(x, 0, z), (x + u * 0.3, u * 1.4, z), (x + u, u * 1.8, z + u * 0.4)],
                             [0.03 * (1 + r), 0.025 * (1 + r), 0.01], "fr_dark", 5))
            elif variant in ("flesh", "nest"):
                if k % 3 == 0:
                    m.merge(
                        tube([(x, 0, z), (x * 0.95, u * 1.6, z * 0.95), (x * 0.6, u * 2.2, z * 0.6)],
                             [u * 0.22, u * 0.16, 0.005], "sk_bone", 5))
                else:
                    m.merge(
                        at(
                            ball(u * 0.6, ("sk_shell", "sk_flesh", "sk_hide", "team_hide")[k % 4], 0, 0, 0,
                                 (1.4, 0.5, 1), 4, 7), x, u * 0.18, z, 0, turn[1], 0))
            else:
                m.merge(
                    at(
                        shard(u * 1.4, u * 0.36, ("la_pale", "la_stone", "la_facet", "team_enamel", "la_rose")[k % 5],
                              4, 0.6), x, u * 0.3, z, turn[0] * 1.8, turn[1], turn[2] * 1.8))
    out = model(f"warfront_wreck_{variant}_{seed}", "prop", footprint=[size, size])
    out.add("body", m)
    return out


def node(variant="ore", seed=0, left=1.0):
    """What there is to gather: a bank of ore two cells wide, or a vent three cells across. left is how much is."""
    rng = _rng("node", variant, seed)
    m = Mesh()
    with uv_density(0.6):
        if variant == "vent":
            m.merge(_vent_rock(rng))
            if left > 0:
                m.merge(cyl(0.5, 0.5, 0.03, "ore_gas", 0, 0.34, 0, sides=14))
        else:
            mat = "ore_rich" if variant == "ore_rich" else "ore_plain"
            k = 2 + int(round(9 * left))
            for i in range(5):
                m.merge(
                    at(ball(rng.uniform(0.2, 0.34), "ore_rock", 0, 0, 0, (1.3, 0.5, 1), 3, 6), rng.uniform(-0.75, 0.75),
                       0.03, rng.uniform(-0.28, 0.28), 0, rng.uniform(0, TAU)))
            for i in range(k):
                x, z = -0.8 + 1.6 * (i + 0.5) / k, rng.uniform(-0.24, 0.24)
                h = rng.uniform(0.35, 0.8) * (0.55 + 0.45 * left) * (1.1 - 0.4 * abs(x))
                m.merge(
                    at(shard(h, rng.uniform(0.09, 0.15), mat, 5, 0.2, rng.uniform(0, 1)), x, 0.06, z,
                       rng.uniform(-0.45, 0.45), 0, -x * 0.45 + rng.uniform(-0.2, 0.2)))
    out = model(f"warfront_{variant}_{seed}", "prop", footprint=[3, 3] if variant == "vent" else [2, 1])
    out.add("body", m)
    return out


def _vent_rock(rng):
    m, sides = Mesh(), 18
    rad = [rng.uniform(0.9, 1.08) for _ in range(sides)]
    rings = []
    for f, y in ((1.32, 0.0), (1.05, 0.26), (0.74, 0.5), (0.56, 0.46), (0.48, 0.2)):
        rings.append([(math.cos(TAU * k / sides) * f * rad[k], y * (0.8 + 0.3 * rad[(k * 5) % sides]) if y else 0.0,
                       math.sin(TAU * k / sides) * f * rad[k]) for k in range(sides)])
    for j in range(len(rings) - 1):
        for k in range(sides):
            k2 = (k + 1) % sides
            m.poly([rings[j][k], rings[j + 1][k], rings[j + 1][k2], rings[j][k2]], "ore_rock" if j < 2 else "fr_scorch")
    return m


def doodad(variant="rust", seed=0):
    """A cell's worth of what blocks the way: rock, ice, growth, basalt or a deck's machinery."""
    rng = _rng("doodad", variant, seed)
    m = Mesh()
    with uv_density(0.8):
        if variant == "deck":
            kind = seed % 3
            if kind == 0:
                m.merge(
                    join(bev(0.86, 0.6, 0.86, "fr_steel", 0, 0.3, 0), at(_duct(0.28), 0, 0.6, 0),
                         at(_fan(0.2), 0, 0.77, 0)))
            elif kind == 1:
                m.merge(
                    join(
                        *[
                            cyl(0.2, 0.2, 0.8, "fr_plate", x, 0.4, z, sides=10, caps=("fr_plate", "fr_dark"))
                            for x, z in ((-0.22, -0.2), (0.24, -0.16), (0.0, 0.24))
                        ], tube([(-0.22, 0.8, -0.2), (0, 1.0, 0), (0.24, 0.8, -0.16)], 0.04, "fr_dark")))
            else:
                m.merge(
                    join(bev(0.9, 0.4, 0.6, "fr_dark", 0, 0.2, 0), bx(0.6, 0.1, 0.3, "fr_vent", 0, 0.44, 0),
                         tube([(-0.4, 0.2, 0.36), (0.4, 0.2, 0.36)], 0.06, "fr_steel"),
                         ball(0.05, "fr_lamp", 0.36, 0.44, 0.2, lat=3, lon=6)))
        elif variant == "verdant":
            for i in range(3):
                x, z, h = rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), rng.uniform(0.5, 1.05)
                m.merge(
                    tube([(x, 0, z), (x * 1.2, h * 0.6, z * 1.1), (x * 1.5, h, z * 1.3)], [0.08, 0.06, 0.05], "sk_bone",
                         6))
                m.merge(
                    at(ball(rng.uniform(0.24, 0.38), "sk_vein", 0, 0, 0, (1.1, 0.42, 1.1), 3, 10, True), x * 1.5,
                       h - 0.03, z * 1.3, rng.uniform(-0.2, 0.2)))
            m.merge(ball(0.34, "ore_rock", 0, 0.0, 0, (1.3, 0.6, 1.2), 4, 7))
        else:
            mat = {"rust": "ore_rock", "glacier": "la_pale", "ash": "fr_dark"}[variant]
            for i in range(4):
                h = rng.uniform(0.4, 1.05) if i else rng.uniform(0.8, 1.25)
                x, z = (rng.uniform(-0.28, 0.28), rng.uniform(-0.28, 0.28)) if i else (0.0, 0.0)
                rr = rng.uniform(0.17, 0.3)
                sides = 6
                rings = []
                for f, y in ((1.25, 0.0), (1.0, 0.45), (0.72, 0.85), (0.3, 1.0)):
                    rings.append([(x + math.cos(TAU * k / sides) * rr * f * rng.uniform(0.8, 1.15),
                                   h * y * (rng.uniform(0.92, 1.05) if y else 1),
                                   z + math.sin(TAU * k / sides) * rr * f * rng.uniform(0.8, 1.15))
                                  for k in range(sides)])
                for j in range(3):
                    for k in range(sides):
                        k2 = (k + 1) % sides
                        m.poly([rings[j][k], rings[j][k2], rings[j + 1][k2], rings[j + 1][k]], mat,
                               outward=(x, h * 0.4, z))
                m.poly(rings[-1], mat, outward=(x, 0, z))
            if variant == "ash":
                m.merge(cyl(0.44, 0.44, 0.02, "fr_flame", 0, 0.01, 0, sides=10))
    out = model(f"warfront_doodad_{variant}_{seed}", "prop", footprint=[1, 1])
    out.add("body", m)
    return out
