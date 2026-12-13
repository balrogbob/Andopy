"""Construction kit: site machines, cranes, scaffolding, buildings under
construction, site cabins and containers, fences, barriers, material stacks
and piles, ground tiles and small site props (atlas layout "urban", so a
building site shares one texture with the roads and city kits).

Conventions as everywhere: metres, +y up, models face +z.

- Machines face +z with their wheels as parts named wheel_* (tracked
  machines have their sprockets and idlers as wheel_* too), and every working
  part (house, boom, stick, bucket, blade, arms, bed, drum, mast, carriage)
  on a joint in meta["joints"]. Clips: idle, work (every joint swings through
  its range) and drive (the wheels turn).
- Ground tiles are 8 x 8 m like the road tiles, centred on the origin.
- Structures (scaffolds, frames, fences) are built on the 2 m grid of the
  modular buildings, and fences carry end_a / end_b sockets so panels chain.

Standard library only.
"""

import math
import random

from .. import assembly as asm
from .. import shapes as S
from ..mesh import Mesh, Model, box, cylinder, flat_poly, wall, rot_x, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from .kitbash import cyl, on_x, strut

LAYOUT = "urban"
TAU = 2 * math.pi
MACHINE_PAINTS = ["machine_yellow", "machine_yellow", "machine_yellow", "orange", "car_red", "white_paint",
                  "car_green"]


class _R(random.Random):
    def pick(self, seq):
        return seq[self.randrange(len(seq))]


def _rng(*key):
    return _R("construction-" + "-".join(str(k) for k in key))


def _model(name, kind, **meta):
    return Model(name, {"atlas": LAYOUT, "kind": kind, **meta})


def _one(name, mesh, kind, **meta):
    m = _model(name, kind, **meta)
    m.add("body", mesh)
    return m


def _joint(m, part, axis, lo, hi, kind="rotate", spin=None):
    j = {"part": part, "axis": axis, "type": kind, "range": [lo, hi]}
    if spin:
        j["spin"] = spin
    m.meta.setdefault("joints", []).append(j)


def _pin(x0, x1, r, mat="gunmetal", y=0.0, z=0.0):
    """A pin (or boss) along x from x0 to x1, centred at (y, z)."""
    return cylinder(r, r, abs(x1 - x0), mat, 8, "x", ((x0 + x1) / 2, y, z))


def _bar(a, b, w, d, mat):
    """A box-section member from a to b ((z, y) pairs in the yz plane), w wide (along x) and d deep."""
    v = (0.0, b[1] - a[1], b[0] - a[0])
    length = math.hypot(v[1], v[2])
    if length < 1e-6:
        return Mesh()
    # the frame's +y runs along the member and its +z along world x, so the box is (d, length, w)
    return box(d, length, w, mat, center=(0.0, length / 2, 0.0)).transformed(
        asm.frame((0.0, a[1], a[0]), v, (1.0, 0.0, 0.0)))


def _ram(a, b, r, paint="gunmetal"):
    """A hydraulic ram from a to b (3D points): a painted barrel and a chrome rod."""
    mid = tuple(a[i] + (b[i] - a[i]) * 0.55 for i in range(3))
    m = strut(a, mid, r * 2, paint, round_=True)
    m.merge(strut(mid, b, r * 1.1, "galvanised", round_=True))
    return m


def _sheet(a, b, y0, y1, mat, cell=1.0):
    """A thin vertical sheet from ground point a to b ((x, z)), seen from both
    sides, its texture repeating every `cell` metres (atlas tiles cannot wrap,
    so the face is split into cells): fences, netting, tarps."""
    m = Mesh()
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = (dz, -dx)
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    for sgn in (1, -1):
        wall(a, b, y0, y1, mat, cell=cell, outside=(mid[0] + sgn * n[0], mid[1] + sgn * n[1]), mesh=m)
    return m


# --------------------------------------------------------------------------- machine pieces

def _cab(w, h, d, paint, frame="gunmetal", beacon=True):
    """An operator's cab standing on y=0, centred on x and z: glass all round
    between corner posts, under a painted roof."""
    m = Mesh()
    m.merge(box(w * 0.94, h * 0.9, d * 0.94, "glass", center=(0.0, h * 0.45, 0.0)))
    m.merge(box(w, h * 0.22, d, paint, center=(0.0, h * 0.11, 0.0)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.merge(box(0.08, h * 0.9, 0.08, frame, center=(sx * (w / 2 - 0.04), h * 0.45, sz * (d / 2 - 0.04))))
    m.merge(S.bevel_box(w + 0.08, 0.1, d + 0.08, 0.03, paint, (0.0, h * 0.9 + 0.05, 0.0)))
    if beacon:
        m.merge(cylinder(0.07, 0.07, 0.12, "lamp_amber", 6, "y", (w * 0.3, h * 0.9 + 0.16, -d * 0.3)))
    return m


def _wheel(r, w, paint):
    """A tyre on a painted hub, its axle along x through the origin."""
    m = cylinder(r, r, w, "tyre", 12, "x", (0.0, 0.0, 0.0), cap_mats=("rubber", "rubber"))
    for sx in (-1, 1):
        m.merge(cylinder(r * 0.55, r * 0.5, 0.04, paint, 8, "x", (sx * (w / 2 + 0.01), 0.0, 0.0)))
        for k in range(5):
            a = TAU * k / 5
            m.merge(box(0.03, r * 0.08, r * 0.08, "gunmetal",
                        center=(sx * (w / 2 + 0.04), math.sin(a) * r * 0.3, math.cos(a) * r * 0.3)))
    return m


def _wheels(m, axles, r, w, track, paint, parent="body"):
    """Wheels on each axle z (both sides of a track gauge)."""
    names = []
    first = sum(1 for n in m.parts if n.startswith("wheel_") and n.endswith("l"))  # axles already added
    for i, z in enumerate(axles):
        for sx, side in ((1, "l"), (-1, "r")):
            name = f"wheel_{first + i}{side}"
            m.add(name, _wheel(r, w, paint), (sx * track / 2, r, z), parent=parent)
            names.append(name)
    m.meta["wheels"] = m.meta.get("wheels", []) + names
    return names


def _tracks(m, length, gauge, width, height, parent="body"):
    """Crawler tracks: two belts (track material round the rim, steel side
    plates), with the sprocket (rear), idler (front) and rollers as wheel_*
    parts on the outer faces."""
    belt = S.plate(S.stadium(length - height, height / 2, 4), width, {"face": "gunmetal", "side": "track"})
    names = []
    body = m.parts[parent].mesh
    for sx, side in ((1, "l"), (-1, "r")):
        body.merge(on_x(belt).transformed(translate(sx * gauge / 2, height / 2, 0.0)))
        r = height * 0.36
        spots = [(-length / 2 + height / 2, r * 1.05), (length / 2 - height / 2, r)]
        n_rollers = max(2, int(length / 1.1))
        spots += [(-length / 2 + height + (length - 2 * height) * k / (n_rollers - 1), r * 0.55)
                  for k in range(n_rollers)]
        for k, (z, rr) in enumerate(spots):
            disc = cylinder(rr, rr, 0.06, "gunmetal", 10, "x", (0.0, 0.0, 0.0), cap_mats=("metal", "metal"))
            for b in range(4 if k < 2 else 3):
                a = TAU * b / (4 if k < 2 else 3)
                disc.merge(box(0.04, rr * 0.18, rr * 0.18, "rust" if k < 2 else "metal",
                               center=(sx * 0.04, math.sin(a) * rr * 0.55, math.cos(a) * rr * 0.55)))
            y = height / 2 if k < 2 else rr + 0.04
            name = f"wheel_{side}{k}"
            m.add(name, disc, (sx * (gauge / 2 + width / 2 + 0.03), y, z), parent=parent)
            names.append(name)
    m.meta["wheels"] = m.meta.get("wheels", []) + names
    return names


def _bucket(w, size, paint, teeth=True):
    """A digging bucket hanging from a pin at the origin, opening towards +z
    and down. size is the depth of the bowl."""
    s = size
    outline = [(0.0, 0.0), (s * 0.35, 0.05), (s * 0.75, -s * 0.25), (s * 0.9, -s * 0.7), (s * 0.6, -s * 1.05),
               (s * 0.25, -s * 0.95), (s * 0.05, -s * 0.55), (-s * 0.12, -s * 0.2)]
    m = on_x(S.plate(outline, w, {"face": paint, "side": paint}))
    m.merge(box(w * 0.98, 0.04, s * 0.45, "gunmetal", center=(0.0, -s * 1.0, s * 0.42)))  # wear plate
    m.merge(_pin(-w * 0.35, w * 0.35, s * 0.08, "galvanised"))
    if teeth:
        n = max(3, int(w / 0.25))
        for k in range(n):
            x = -w / 2 + w * (k + 0.5) / n
            m.merge(box(w / n * 0.45, 0.06, s * 0.22, "gunmetal", center=(x, -s * 1.05, s * 0.68),
                        top=(0.6, 0.4)))
    return m


def _counterweight(w, h, d, paint):
    return S.bevel_box(w, h, d, min(h, d) * 0.25, {"top": paint, "bottom": paint, "side": paint, "bevel": paint})


def _grille(m, w, h, x, y, z, normal_z=-1):
    m.merge(box(w, h, 0.03, "grille", center=(x, y, z + normal_z * 0.01)))


# --------------------------------------------------------------------------- machines

MACHINES = ["excavator", "mini_excavator", "bulldozer", "wheel_loader", "backhoe", "dump_truck", "mixer_truck",
            "forklift", "telehandler", "roller", "skid_steer", "mobile_crane"]


def machine(variant="excavator", seed=0):
    rng = _rng("machine", variant, seed)
    paint = rng.pick(MACHINE_PAINTS)
    m = _model(f"machine_{variant}_{seed}", "vehicle", paint=paint)
    m.add("body", Mesh())
    with uv_density(1.0):
        BUILDERS[variant](m, rng, paint)
    if "wheels" not in m.meta:
        m.meta["wheels"] = []
    return m


def _excavator(m, rng, paint, scale=1.0):
    s = scale
    body = m.parts["body"].mesh
    L, G, W, H = 4.4 * s, 2.6 * s, 0.6 * s, 0.9 * s
    _tracks(m, L, G, W, H)
    body.merge(box(G - W, 0.5 * s, L * 0.7, "gunmetal", center=(0.0, H * 0.6, 0.0)))
    body.merge(cyl(0.9 * s, 0.25 * s, "gunmetal", 12, H * 0.85))
    if s < 0.7:  # mini excavators have a dozer blade
        body.merge(box(G + W * 0.6, 0.4 * s, 0.12 * s, paint, center=(0.0, 0.25 * s, L / 2 + 0.25 * s)))
        body.merge(strut((0.0, 0.3 * s, L / 2 - 0.2), (0.0, 0.3 * s, L / 2 + 0.2 * s), 0.6 * s, paint))
    hy = H * 0.85 + 0.25 * s
    house = Mesh()
    house.merge(S.bevel_box(2.6 * s, 1.0 * s, 2.8 * s, 0.12 * s, paint, (0.0, 0.5 * s, -0.4 * s)))
    house.merge(_counterweight(2.6 * s, 0.8 * s, 0.6 * s, paint).transformed(translate(0.0, 0.6 * s, -1.95 * s)))
    house.merge(box(1.3 * s, 0.25 * s, 1.4 * s, "gunmetal", center=(0.5 * s, 1.1 * s, -1.0 * s)))  # engine hood
    _grille(house, 1.0 * s, 0.35 * s, 0.6 * s, 0.6 * s, -2.25 * s)
    house.merge(cylinder(0.06 * s, 0.06 * s, 0.6 * s, "gunmetal", 6, "y", (0.9 * s, 1.4 * s, -1.2 * s)))
    house.merge(_cab(1.0 * s, 1.6 * s, 1.5 * s, paint).transformed(translate(-0.75 * s, 1.0 * s, 0.25 * s)))
    m.add("house", house, (0.0, hy, 0.0), parent="body")
    _joint(m, "house", "y", -0.7, 0.7)
    # boom: up and forward from the pivot, then down to the stick pin
    pivot = (0.35 * s, 0.9 * s, 0.9 * s)
    knee, tip = (2.3 * s, 1.9 * s), (4.6 * s, 1.0 * s)
    boom = _bar((0.0, 0.0), knee, 0.42 * s, 0.6 * s, paint)
    boom.merge(_bar(knee, tip, 0.38 * s, 0.5 * s, paint))
    boom.merge(_pin(-0.3 * s, 0.3 * s, 0.14 * s))
    boom.merge(_pin(-0.26 * s, 0.26 * s, 0.12 * s, "gunmetal", tip[1], tip[0]))
    for x in (-0.22 * s, 0.22 * s):
        boom.merge(_ram((x, -0.55 * s, 0.25 * s), (x, 1.1 * s, 1.6 * s), 0.08 * s))
    boom.merge(_ram((0.0, 2.15 * s, 2.0 * s), (0.0, 1.55 * s, 4.1 * s), 0.07 * s))
    m.add("boom", boom, pivot, parent="house")
    m.parts["boom"].rot = (-0.14, 0.0, 0.0)  # rest with the bucket just off the ground
    _joint(m, "boom", "x", -0.3, 0.15)
    stick = _bar((0.0, 0.0), (0.7 * s, -2.4 * s), 0.3 * s, 0.4 * s, paint)
    stick.merge(_bar((0.0, 0.0), (-0.35 * s, 0.45 * s), 0.3 * s, 0.35 * s, paint))
    stick.merge(_ram((0.0, 0.3 * s, -0.25 * s), (0.0, -1.7 * s, 0.75 * s), 0.06 * s))
    m.add("stick", stick, (0.0, tip[1], tip[0]), parent="boom")
    _joint(m, "stick", "x", -0.45, 0.35)
    m.add("bucket", _bucket(0.9 * s, 0.9 * s, paint), (0.0, -2.4 * s, 0.7 * s), parent="stick")
    _joint(m, "bucket", "x", -0.8, 0.5)


def _mini_excavator(m, rng, paint):
    _excavator(m, rng, paint, 0.55)


def _bulldozer(m, rng, paint):
    body = m.parts["body"].mesh
    L, G, W, H = 3.6, 2.2, 0.6, 0.85
    _tracks(m, L, G, W, H)
    body.merge(box(G - W, 0.7, L * 0.95, paint, center=(0.0, H * 0.75, -0.05)))
    body.merge(S.bevel_box(1.5, 0.9, 1.9, 0.12, paint, (0.0, H + 0.6, 0.75)))       # engine
    _grille(body, 1.2, 0.6, 0.0, H + 0.6, 1.71, normal_z=1)
    body.merge(cylinder(0.07, 0.07, 0.7, "gunmetal", 6, "y", (0.4, H + 1.35, 1.2)))  # exhaust
    body.merge(_cab(1.5, 1.6, 1.4, paint).transformed(translate(0.0, H + 0.15, -0.75)))
    body.merge(box(G + W, 0.08, 1.2, paint, center=(0.0, H + 0.1, -1.1)))              # fenders
    blade = Mesh()
    for sx in (-1, 1):  # push arms from the pivot (on the track frames) to the blade
        blade.merge(_bar((0.0, 0.0), (1.4, 0.1), 0.2, 0.25, paint).transformed(translate(sx * (G / 2 - 0.05), 0.0, 0.0)))
    blade.merge(_ram((0.0, 1.1, -0.4), (0.0, 0.5, 1.2), 0.07))
    face = [(1.45, -0.45), (1.75, -0.45), (1.62, 0.2), (1.5, 0.75), (1.3, 0.95), (1.25, 0.8), (1.4, 0.2)]
    blade.merge(on_x(S.plate(face, G + W + 0.3, {"face": paint, "side": paint})))
    blade.merge(box(G + W + 0.3, 0.06, 0.3, "gunmetal", center=(0.0, -0.45, 1.62)))
    m.add("blade", blade, (0.0, 0.5, 0.4), parent="body")
    _joint(m, "blade", "x", -0.25, 0.05)
    ripper = _bar((0.0, 0.0), (-0.7, -0.2), 0.8, 0.15, paint)
    ripper.merge(_bar((-0.7, -0.2), (-0.82, -0.6), 0.12, 0.2, "gunmetal"))
    m.add("ripper", ripper, (0.0, 0.7, -L / 2 + 0.1), parent="body")
    _joint(m, "ripper", "x", -0.15, 0.35)


def _loader_arms(m, paint, pivot, reach, drop, width, bucket_w, bucket_size, parent="body"):
    arms = Mesh()
    for sx in (-1, 1):
        arms.merge(_bar((0.0, 0.0), (reach * 0.55, -drop * 0.2), 0.16, 0.32, paint).transformed(
            translate(sx * width / 2, 0.0, 0.0)))
        arms.merge(_bar((reach * 0.55, -drop * 0.2), (reach, -drop), 0.16, 0.3, paint).transformed(
            translate(sx * width / 2, 0.0, 0.0)))
    arms.merge(box(width, 0.18, 0.2, paint, center=(0.0, -drop * 0.25, reach * 0.55)))  # cross tube
    arms.merge(_ram((0.0, -drop * 0.15, reach * 0.3), (0.0, -drop * 0.4, reach * 0.9), 0.07))
    m.add("arms", arms, pivot, parent=parent)
    _joint(m, "arms", "x", -0.6, 0.05)
    m.add("bucket", _loader_bucket(bucket_w, bucket_size, paint), (0.0, -drop, reach), parent="arms")
    _joint(m, "bucket", "x", -0.5, 0.4)


def _loader_bucket(w, s, paint):
    """A wide loader bucket hanging from its pins, mouth forward (+z)."""
    outline = [(0.0, 0.25 * s), (-0.25 * s, 0.1 * s), (-0.3 * s, -0.5 * s), (-0.05 * s, -0.75 * s),
               (s * 0.75, -0.78 * s), (s * 0.7, -0.62 * s), (s * 0.15, -0.55 * s), (s * 0.12, -0.05 * s),
               (s * 0.35, 0.45 * s), (s * 0.2, 0.5 * s)]
    m = on_x(S.plate(outline, w, {"face": paint, "side": paint}))
    m.merge(box(w + 0.02, 0.04, s * 0.2, "gunmetal", center=(0.0, -0.76 * s, s * 0.66)))
    return m


def _wheel_loader(m, rng, paint):
    body = m.parts["body"].mesh
    r = 0.8
    body.merge(S.bevel_box(1.6, 1.0, 5.0, 0.15, paint, (0.0, r + 0.2, -0.3)))
    body.merge(S.bevel_box(2.0, 1.1, 1.8, 0.15, paint, (0.0, r + 0.75, -2.0)))       # engine
    _grille(body, 1.6, 0.7, 0.0, r + 0.8, -2.91)
    body.merge(_counterweight(2.2, 0.5, 0.4, paint).transformed(translate(0.0, r + 0.1, -3.0)))
    body.merge(_cab(1.6, 1.8, 1.6, paint).transformed(translate(0.0, r + 0.7, -0.3)))
    for z in (1.4, -1.9):
        body.merge(box(2.7, 0.08, 1.6, paint, center=(0.0, r * 2 + 0.05, z)))      # mudguards
    _wheels(m, [1.4, -1.9], r, 0.6, 2.1, paint)
    _loader_arms(m, paint, (0.0, r + 1.1, 1.0), 2.1, 1.0, 1.4, 2.6, 1.1)


def _backhoe(m, rng, paint):
    body = m.parts["body"].mesh
    rf, rr = 0.5, 0.75
    body.merge(S.bevel_box(1.3, 0.8, 4.0, 0.12, paint, (0.0, 1.0, 0.1)))
    body.merge(S.bevel_box(1.3, 0.75, 1.6, 0.12, paint, (0.0, 1.6, 1.2)))            # engine
    _grille(body, 1.0, 0.5, 0.0, 1.55, 2.01, normal_z=1)
    body.merge(_cab(1.8, 1.7, 1.6, paint).transformed(translate(0.0, 1.3, -0.6)))
    for sx in (-1, 1):  # stabiliser legs at the back
        body.merge(_bar((0.0, 0.0), (-0.4, -1.0), 0.18, 0.2, paint).transformed(translate(sx * 0.9, 1.1, -1.6)))
        body.merge(box(0.35, 0.06, 0.35, "gunmetal", center=(sx * 0.9, 0.1, -2.0)))
    _wheels(m, [1.3], rf, 0.4, 1.7, paint)
    _wheels(m, [-0.9], rr, 0.55, 1.8, paint)
    _loader_arms(m, paint, (0.0, 1.7, 0.2), 2.5, 1.05, 1.4, 2.2, 0.8)
    swing = Mesh()
    swing.merge(box(0.5, 0.6, 0.4, paint, center=(0.0, 0.0, 0.0)))
    m.add("swing", swing, (0.0, 1.2, -2.1), parent="body")
    _joint(m, "swing", "y", -0.8, 0.8)
    boom = _bar((0.0, 0.0), (-1.3, 1.4), 0.3, 0.42, paint)
    boom.merge(_bar((-1.3, 1.4), (-2.4, 1.2), 0.28, 0.36, paint))
    boom.merge(_ram((0.0, 0.1, -0.3), (0.0, 1.2, -1.6), 0.06))
    m.add("hoe_boom", boom, (0.0, 0.15, -0.15), parent="swing")
    _joint(m, "hoe_boom", "x", -0.15, 0.35)
    stick = _bar((0.0, 0.0), (-0.3, -1.8), 0.22, 0.3, paint)
    m.add("hoe_stick", stick, (0.0, 1.2, -2.4), parent="hoe_boom")
    _joint(m, "hoe_stick", "x", -0.4, 0.4)
    m.add("hoe_bucket", _bucket(0.6, 0.6, paint).transformed(rot_y(math.pi)), (0.0, -1.8, -0.3), parent="hoe_stick")
    _joint(m, "hoe_bucket", "x", -0.5, 0.7)


def _truck_cab(body, paint, z_front, width=2.4, floor=1.0):
    """A cab-over truck cab whose front face is at z_front."""
    body.merge(S.bevel_box(width, 1.9, 1.9, 0.15, paint, (0.0, floor + 0.95, z_front - 0.95)))
    body.merge(box(width - 0.3, 0.8, 0.05, "glass", center=(0.0, floor + 1.35, z_front + 0.005)))
    for sx in (-1, 1):
        body.merge(box(0.05, 0.6, 1.0, "glass", center=(sx * (width / 2 + 0.005), floor + 1.4, z_front - 0.8)))
        body.merge(box(0.3, 0.14, 0.05, "lamp_white", center=(sx * (width / 2 - 0.35), floor + 0.3, z_front + 0.01)))
        body.merge(box(0.05, 0.4, 0.05, "gunmetal", center=(sx * (width / 2 + 0.15), floor + 1.5, z_front - 0.3)))
    _grille(body, width * 0.6, 0.5, 0.0, floor + 0.55, z_front + 0.01, normal_z=1)
    body.merge(box(width + 0.1, 0.25, 0.2, "gunmetal", center=(0.0, floor - 0.05, z_front + 0.05)))
    body.merge(cylinder(0.07, 0.07, 0.12, "lamp_amber", 6, "y", (0.0, floor + 1.98, z_front - 0.6)))


def _chassis(body, length, z_mid, floor=1.0):
    for sx in (-1, 1):
        body.merge(box(0.18, 0.3, length, "gunmetal", center=(sx * 0.5, floor - 0.15, z_mid)))


def _dump_truck(m, rng, paint):
    body = m.parts["body"].mesh
    r = 0.52
    _truck_cab(body, paint, 4.0)
    _chassis(body, 7.6, 0.3)
    _wheels(m, [2.9, -1.2, -2.6], r, 0.45, 2.0, "gunmetal")
    bed_paint = rng.pick(["galvanised", paint, "car_red", "car_blue"])
    bed = Mesh()
    L = 4.8
    bed.merge(box(2.4, 0.12, L, bed_paint, center=(0.0, 0.06, L / 2)))
    for sx in (-1, 1):
        bed.merge(box(0.08, 1.1, L, bed_paint, center=(sx * 1.16, 0.6, L / 2)))
        for k in range(5):
            bed.merge(box(0.1, 1.1, 0.08, "gunmetal", center=(sx * 1.22, 0.6, 0.3 + k * (L - 0.6) / 4)))
    bed.merge(box(2.4, 1.4, 0.08, bed_paint, center=(0.0, 0.75, L - 0.04)))
    bed.merge(box(2.4, 0.15, 0.6, bed_paint, center=(0.0, 1.45, L + 0.2)))           # cab guard
    bed.merge(box(2.4, 1.0, 0.08, bed_paint, center=(0.0, 0.55, 0.04)))              # tailgate
    m.add("bed", bed, (0.0, 1.05, -3.3), parent="body")
    _joint(m, "bed", "x", -0.8, 0.0)
    body.merge(_ram((0.0, 1.0, 1.3), (0.0, 1.3, 1.6), 0.1))


def _mixer_truck(m, rng, paint):
    body = m.parts["body"].mesh
    r = 0.52
    _truck_cab(body, paint, 4.0, floor=1.0)
    _chassis(body, 7.6, 0.3)
    _wheels(m, [2.9, -1.2, -2.6], r, 0.45, 2.0, "gunmetal")
    body.merge(box(1.4, 0.5, 0.5, "gunmetal", center=(0.0, 1.25, 1.6)))               # front pedestal
    body.merge(box(1.6, 1.2, 0.5, "gunmetal", center=(0.0, 1.6, -2.9)))               # rear pedestal
    body.merge(cyl(0.35, 0.8, "galvanised", 10, 1.1).transformed(translate(0.0, 0.0, 1.3)))  # water tank
    m.add("drum_mount", Mesh(), (0.0, 2.35, -0.6), parent="body")
    m.parts["drum_mount"].rot = (0.18, 0.0, 0.0)
    drum_col = rng.pick(["white_paint", paint, "orange", "car_blue"])
    prof = [(0.25, -2.6), (0.7, -2.45), (1.15, -1.6), (1.2, -0.4), (1.05, 0.6), (0.55, 2.0), (0.4, 2.15)]
    drum = S.lathe(prof, 14, drum_col, seg_mats=["gunmetal", None, None, None, None, "gunmetal"])
    for k in range(3):  # spiral blades (outside, for show)
        a0 = TAU * k / 3
        path = [(math.cos(a0 + t * 2.2) * 1.18, -1.6 + t * 2.0, math.sin(a0 + t * 2.2) * 1.18) for t in
                (i / 6 for i in range(7))]
        drum.merge(S.sweep(path, S.rect(0.05, 0.08), "gunmetal"))
    m.add("drum", drum.transformed(rot_x(-math.pi / 2)), (0.0, 0.0, 0.0), parent="drum_mount")
    _joint(m, "drum", "z", 0.0, TAU, spin=TAU / 7)
    chute = strut((0.0, 1.5, -3.3), (0.0, 1.0, -4.1), 0.35, "galvanised", 0.15)
    body.merge(chute)


def _forklift(m, rng, paint):
    body = m.parts["body"].mesh
    body.merge(S.bevel_box(1.15, 0.7, 2.2, 0.1, paint, (0.0, 0.55, -0.2)))
    body.merge(_counterweight(1.2, 0.8, 0.5, paint).transformed(translate(0.0, 0.7, -1.2)))
    body.merge(box(0.7, 0.4, 0.6, "gunmetal", center=(0.0, 1.05, -0.3)))              # seat base
    body.merge(box(0.5, 0.5, 0.1, "rubber", center=(0.0, 1.45, -0.6)))
    for sx in (-1, 1):  # overhead guard
        for z in (0.55, -0.9):
            body.merge(box(0.06, 1.4, 0.06, "gunmetal", center=(sx * 0.5, 1.6, z)))
    for k in range(5):
        body.merge(box(1.06, 0.04, 0.05, "gunmetal", center=(0.0, 2.3, 0.55 - k * 0.36)))
    body.merge(cylinder(0.06, 0.06, 0.1, "lamp_amber", 6, "y", (0.0, 2.38, -0.9)))
    _wheels(m, [0.55], 0.33, 0.25, 1.1, "gunmetal")
    _wheels(m, [-1.0], 0.27, 0.2, 1.0, "gunmetal")
    mast = Mesh()
    for sx in (-1, 1):
        mast.merge(box(0.08, 2.3, 0.12, "gunmetal", center=(sx * 0.35, 1.15, 0.0)))
    mast.merge(box(0.78, 0.08, 0.12, "gunmetal", center=(0.0, 2.25, 0.0)))
    mast.merge(box(0.78, 0.08, 0.12, "gunmetal", center=(0.0, 0.1, 0.0)))
    mast.merge(_ram((0.0, 0.1, -0.05), (0.0, 1.8, -0.05), 0.05))
    m.add("mast", mast, (0.0, 0.15, 0.9), parent="body")
    _joint(m, "mast", "x", -0.12, 0.05)
    carriage = box(0.86, 0.5, 0.06, paint, center=(0.0, 0.3, 0.1))
    for sx in (-1, 1):
        carriage.merge(box(0.1, 0.5, 0.05, "gunmetal", center=(sx * 0.25, 0.3, 0.16)))
        carriage.merge(box(0.1, 0.05, 1.1, "gunmetal", center=(sx * 0.25, 0.08, 0.7)))
    m.add("carriage", carriage, (0.0, 0.0, 0.0), parent="mast")
    _joint(m, "carriage", "y", 0.0, 1.6, "slide")


def _telehandler(m, rng, paint):
    body = m.parts["body"].mesh
    body.merge(S.bevel_box(2.2, 0.6, 4.6, 0.12, paint, (0.0, 0.95, 0.0)))
    body.merge(S.bevel_box(0.9, 0.9, 1.8, 0.1, paint, (0.75, 1.6, -1.2)))            # engine pod
    body.merge(_cab(0.9, 1.7, 1.5, paint).transformed(translate(-0.65, 1.25, 0.4)))
    _wheels(m, [1.5, -1.5], 0.62, 0.5, 2.0, paint)
    boom = _bar((0.0, 0.0), (4.6, 0.0), 0.5, 0.5, paint)
    boom.merge(_ram((0.0, -0.4, 1.0), (0.0, -0.1, 2.6), 0.08))
    m.add("boom", boom, (0.2, 1.75, -1.9), parent="body")
    m.parts["boom"].rot = (-0.12, 0.0, 0.0)
    _joint(m, "boom", "x", -0.6, 0.12)
    ext = _bar((0.0, 0.0), (2.2, 0.0), 0.36, 0.36, "machine_yellow" if paint != "machine_yellow" else "galvanised")
    ext.merge(box(1.1, 0.5, 0.12, paint, center=(0.0, -0.15, 2.25)))
    for sx in (-1, 1):
        ext.merge(box(0.1, 0.05, 1.1, "gunmetal", center=(sx * 0.35, -0.38, 2.8)))
    m.add("boom_ext", ext, (0.0, 0.0, 2.6), parent="boom")
    _joint(m, "boom_ext", "z", 0.0, 1.8, "slide")


def _roller(m, rng, paint):
    body = m.parts["body"].mesh
    body.merge(S.bevel_box(1.7, 1.0, 2.2, 0.15, paint, (0.0, 1.0, -0.9)))
    body.merge(box(2.2, 0.3, 0.9, paint, center=(0.0, 1.45, 1.2)))                    # drum frame
    for sx in (-1, 1):
        body.merge(box(0.12, 0.9, 0.9, paint, center=(sx * 1.08, 1.0, 1.2)))
    body.merge(box(0.5, 0.5, 0.5, "rubber", center=(0.0, 1.8, -0.5)))                 # seat
    for sx in (-1, 1):  # canopy
        body.merge(box(0.06, 1.3, 0.06, "gunmetal", center=(sx * 0.75, 2.1, -1.8)))
        body.merge(box(0.06, 1.3, 0.06, "gunmetal", center=(sx * 0.75, 2.1, 0.05)))
    body.merge(S.bevel_box(1.7, 0.1, 2.1, 0.03, paint, (0.0, 2.8, -0.9)))
    drum = cylinder(0.75, 0.75, 2.0, "galvanised", 14, "x", (0.0, 0.0, 0.0), cap_mats=(paint, paint))
    for k in range(4):
        a = TAU * k / 4
        drum.merge(box(0.04, 0.1, 0.1, "gunmetal", center=(1.03, math.sin(a) * 0.4, math.cos(a) * 0.4)))
    m.add("wheel_drum", drum, (0.0, 0.75, 1.2), parent="body")
    m.meta["wheels"] = ["wheel_drum"]
    _wheels(m, [-1.6], 0.65, 0.55, 1.9, paint)


def _skid_steer(m, rng, paint):
    body = m.parts["body"].mesh
    body.merge(S.bevel_box(1.5, 0.8, 2.2, 0.1, paint, (0.0, 0.75, -0.1)))
    body.merge(_cab(1.0, 1.15, 1.1, paint, beacon=False).transformed(translate(0.0, 1.15, 0.1)))
    body.merge(_counterweight(1.5, 0.6, 0.3, paint).transformed(translate(0.0, 0.8, -1.25)))
    for sx in (-1, 1):  # upright towers carrying the arm pivots
        body.merge(box(0.15, 1.3, 0.35, paint, center=(sx * 0.68, 1.7, -0.9)))
    _wheels(m, [0.55, -0.6], 0.36, 0.3, 1.55, "gunmetal")
    _loader_arms(m, paint, (0.0, 2.3, -0.9), 2.4, 1.78, 1.45, 1.7, 0.6)


def _mobile_crane(m, rng, paint):
    body = m.parts["body"].mesh
    r = 0.6
    body.merge(S.bevel_box(2.5, 0.9, 10.0, 0.12, paint, (0.0, 1.35, 0.0)))
    body.merge(S.bevel_box(1.2, 1.5, 1.8, 0.12, paint, (0.6, 2.5, 4.0)))
    body.merge(box(1.05, 0.9, 0.05, "glass", center=(0.6, 2.7, 4.91)))
    _wheels(m, [3.6, 2.2, -2.2, -3.6], r, 0.5, 2.1, "gunmetal")
    for z in (3.0, -3.0):  # outriggers, set out on pads
        for sx in (-1, 1):
            body.merge(box(1.6, 0.25, 0.3, paint, center=(sx * 1.9, 1.15, z)))
            body.merge(box(0.18, 0.9, 0.18, "gunmetal", center=(sx * 2.6, 0.6, z)))
            body.merge(box(0.6, 0.08, 0.6, "gunmetal", center=(sx * 2.6, 0.04, z)))
            body.merge(box(0.08, 0.2, 0.08, "stripe_red", center=(sx * 2.7, 1.15, z)))
    turret = Mesh()
    turret.merge(S.bevel_box(2.2, 1.0, 3.0, 0.15, paint, (0.0, 0.5, -0.6)))
    turret.merge(_counterweight(2.4, 0.8, 0.8, paint).transformed(translate(0.0, 0.5, -2.4)))
    turret.merge(_cab(0.8, 1.3, 1.3, paint).transformed(translate(-0.8, 0.3, 0.7)))
    m.add("turret", turret, (0.0, 1.8, -1.5), parent="body")
    _joint(m, "turret", "y", -0.9, 0.9)
    boom = _bar((0.0, 0.0), (7.5, 0.0), 0.75, 0.8, paint)
    boom.merge(_pin(-0.45, 0.45, 0.2))
    boom.merge(_ram((0.0, -0.9, 0.3), (0.0, -0.2, 3.0), 0.14))
    m.add("boom", boom, (0.4, 1.1, -1.2), parent="turret")
    m.parts["boom"].rot = (-0.55, 0.0, 0.0)
    _joint(m, "boom", "x", -0.35, 0.25)
    ext = _bar((0.0, 0.0), (6.5, 0.0), 0.55, 0.6, "white_paint" if paint != "white_paint" else "galvanised")
    ext.merge(cylinder(0.25, 0.25, 0.3, "gunmetal", 10, "x", (0.0, 0.0, 6.6)))       # sheave
    ext.merge(strut((0.0, -0.25, 6.6), (0.0, -2.5, 6.6), 0.03, "rubber", round_=True))
    ext.merge(box(0.35, 0.45, 0.3, "machine_yellow", center=(0.0, -2.7, 6.6)))       # hook block
    ext.merge(S.sweep([(0.0, -2.95, 6.6), (0.0, -3.15, 6.6), (0.0, -3.25, 6.72), (0.0, -3.1, 6.82)],
                      S.circle(0.04, 5), "gunmetal"))
    m.add("boom_ext", ext, (0.0, 0.0, 1.0), parent="boom")
    _joint(m, "boom_ext", "z", 0.0, 5.0, "slide")


BUILDERS = {
    "excavator": _excavator, "mini_excavator": _mini_excavator, "bulldozer": _bulldozer,
    "wheel_loader": _wheel_loader, "backhoe": _backhoe, "dump_truck": _dump_truck, "mixer_truck": _mixer_truck,
    "forklift": _forklift, "telehandler": _telehandler, "roller": _roller, "skid_steer": _skid_steer,
    "mobile_crane": _mobile_crane,
}


def machine_clips(variant, seed):
    """idle; work (every joint through its range, the mixer drum turning) for
    machines with working parts; and drive (the wheels turn: they are
    12-sided, so a 30 degree turn loops)."""
    clips = asm.joint_clips(lambda: machine(variant, seed), 8, 6, "work")
    if not machine(variant, seed).meta.get("joints"):  # a roller just rolls
        del clips["work"]
    frames = []
    for k in range(4):
        mm = machine(variant, seed)
        for w in mm.meta["wheels"]:
            mm.parts[w].rot = (k * (TAU / 12) / 4, 0.0, 0.0)
        frames.append(mm)
    clips["drive"] = {"models": frames, "fps": 12, "loop": True, "rigid": True}
    return clips


# --------------------------------------------------------------------------- lattices

def _lattice(h, w, mat, bay=None, chord=0.12, lace=0.06):
    """A square lattice mast w wide from y=0 to y=h: corner chords, a ring of
    bars at each bay and a diagonal on every face of every bay."""
    bay = bay or w * 1.4
    n = max(1, round(h / bay))
    bay = h / n
    m = Mesh()
    c = w / 2
    corners = [(-c, -c), (c, -c), (c, c), (-c, c)]
    for x, z in corners:
        m.merge(box(chord, h, chord, mat, center=(x, h / 2, z)))
    for k in range(n + 1):
        y = k * bay
        for i in range(4):
            (x0, z0), (x1, z1) = corners[i], corners[(i + 1) % 4]
            m.merge(strut((x0, y, z0), (x1, y, z1), lace, mat))
            if k < n:
                a, b = ((x0, y, z0), (x1, y + bay, z1)) if (k + i) % 2 else ((x1, y, z1), (x0, y + bay, z0))
                m.merge(strut(a, b, lace, mat))
    return m


def _jib(length, w, h, mat, chord=0.1, lace=0.05):
    """A triangular lattice jib along +z from z=0: two bottom chords w apart
    and a top chord h above them, laced on all three faces."""
    n = max(1, round(length / (h * 1.2)))
    bay = length / n
    m = Mesh()
    bl, br, top = (-w / 2, 0.0), (w / 2, 0.0), (0.0, h)
    for x, y in (bl, br, top):
        m.merge(box(chord, chord, length, mat, center=(x, y, length / 2)))
    for k in range(n):
        z0, z1 = k * bay, (k + 1) * bay
        m.merge(strut((bl[0], 0.0, z0), (br[0], 0.0, z0), lace, mat))
        for (xa, ya), (xb, yb) in ((bl, top), (br, top), (bl, br)):
            a, b = ((xa, ya, z0), (xb, yb, z1)) if k % 2 else ((xb, yb, z0), (xa, ya, z1))
            m.merge(strut(a, b, lace, mat))
    return m


# --------------------------------------------------------------------------- tower crane

def tower_crane(variant="hammerhead", seed=0, height=30.0, jib=30.0):
    """A tower crane on a concrete base. Parts: mast (body), slew (turns on y:
    cab, jib, counter-jib, counterweights), trolley (slides along the jib),
    hook (slides up and down). variants: hammerhead (flat top) and luffing
    (the jib raises on a joint)."""
    rng = _rng("tower_crane", variant, seed)
    mat = rng.pick(["machine_yellow", "machine_yellow", "white_paint", "car_red", "orange"])
    H, J = height, jib
    m = _model(f"tower_crane_{variant}_{seed}", "structure", paint=mat, height=H, jib=J)
    with uv_density(1.0):
        base = box(5.0, 1.0, 5.0, "cast_concrete", center=(0.0, 0.5, 0.0))
        for x, z in ((-1.6, -1.6), (1.6, -1.6), (1.6, 1.6), (-1.6, 1.6)):
            base.merge(box(0.4, 0.3, 0.4, "gunmetal", center=(x * 0.5, 1.15, z * 0.5)))
        base.merge(_lattice(H - 1.0, 1.8, mat).transformed(translate(0.0, 1.0, 0.0)))
        for k in range(int((H - 1.0) / 2.5)):  # the ladder inside the mast
            base.merge(box(0.4, 0.03, 0.03, "gunmetal", center=(0.0, 1.5 + k * 2.5, 0.6)))
        m.add("body", base)
        slew = Mesh()
        slew.merge(box(2.4, 1.2, 2.4, mat, center=(0.0, 0.6, 0.0)))
        slew.merge(cyl(1.0, 0.3, "gunmetal", 12, -0.3))
        slew.merge(_cab(1.4, 1.9, 1.6, mat, beacon=False).transformed(translate(1.6, -0.6, 1.0)))
        cj = J * 0.32
        slew.merge(_jib(cj, 2.0, 0.6, mat).transformed(translate(0.0, 1.2, 0.0), rot_y(math.pi)))
        slew.merge(box(2.0, 0.05, cj, "galvanised", center=(0.0, 1.22, -cj / 2)))       # walkway
        for k in range(3):
            slew.merge(box(2.2, 1.3, 0.7, "cast_concrete", center=(0.0, 0.6, -cj + 0.4 + k * 0.75)))
        slew.merge(box(1.4, 1.0, 1.6, "gunmetal", center=(0.0, 1.8, -cj * 0.5)))         # hoist winch
        if variant == "hammerhead":
            apex = 1.2 + 5.0
            slew.merge(_lattice(5.0, 1.4, mat, 2.5, 0.1, 0.05).transformed(translate(0.0, 1.2, 0.0)))
            slew.merge(_jib(J, 1.6, 1.8, mat).transformed(translate(0.0, 1.2, 0.0)))
            for z, y in ((J * 0.65, 3.0), (-cj + 0.5, 1.4)):      # ties from the apex
                for sx in (-1, 1):
                    slew.merge(strut((sx * 0.3, apex, 0.0), (sx * 0.6, y, z), 0.05, "gunmetal", round_=True))
            slew.merge(cylinder(0.08, 0.08, 0.15, "lamp_red", 6, "y", (0.0, apex + 0.1, 0.0)))
            m.add("slew", slew, (0.0, H, 0.0), parent="body")
            jib_part = "slew"
            jib_y = 1.2
        else:  # luffing: a short tower and a jib on its own joint
            slew.merge(_lattice(3.0, 1.4, mat, 1.5, 0.1, 0.05).transformed(translate(0.0, 1.2, 0.0)))
            m.add("slew", slew, (0.0, H, 0.0), parent="body")
            jib_mesh = _jib(J, 1.4, 1.4, mat)
            jib_mesh.merge(cylinder(0.08, 0.08, 0.15, "lamp_red", 6, "y", (0.0, 1.5, J)))
            m.add("jib", jib_mesh, (0.0, 1.4, 1.0), parent="slew")
            m.parts["jib"].rot = (-0.6, 0.0, 0.0)
            _joint(m, "jib", "x", -0.35, 0.35)
            jib_part = "jib"
            jib_y = 0.0
        _joint(m, "slew", "y", -math.pi, math.pi, spin=TAU / 24)
        trolley = box(1.6, 0.3, 1.0, "gunmetal", center=(0.0, -0.15, 0.0))
        m.add("trolley", trolley, (0.0, jib_y, J * 0.5), parent=jib_part)
        _joint(m, "trolley", "z", -J * 0.38, J * 0.42, "slide")
        drop = 8.0
        hook = strut((0.3, 0.0, 0.0), (0.3, drop, 0.0), 0.03, "rubber", round_=True)
        hook.merge(strut((-0.3, 0.0, 0.0), (-0.3, drop, 0.0), 0.03, "rubber", round_=True))
        hook.merge(box(0.9, 0.7, 0.4, "machine_yellow", center=(0.0, -0.3, 0.0)))
        hook.merge(S.sweep([(0.0, -0.65, 0.0), (0.0, -0.95, 0.0), (0.0, -1.1, 0.18), (0.0, -0.95, 0.3)],
                           S.circle(0.06, 6), "gunmetal"))
        m.add("hook", hook, (0.0, -0.3 - drop, 0.0), parent="trolley")
        _joint(m, "hook", "y", -drop * 0.5, drop * 0.6, "slide")
        if variant != "hammerhead":
            # a luffing jib tilts the trolley with it; keep the hook hanging
            m.parts["hook"].rot = (0.6, 0.0, 0.0)
    m.meta["footprint"] = [5.0, 5.0]
    return m


def tower_crane_clips(variant, seed):
    # few frames: a 50 m crane makes very large sprite cells, and the sheet
    # (one row per frame) has to stay under the 16384 px texture limit
    return asm.joint_clips(lambda: tower_crane(variant, seed), 6, 3, "work")


# --------------------------------------------------------------------------- scaffolding

def scaffold(variant="plain", seed=0, bays=3, lifts=3):
    """Tube-and-board scaffolding on the 2 m grid: `bays` x 2 m along x,
    `lifts` x 2 m high, 1 m deep (z from 0 to 1, the building face at z=0 and
    the outside at +z). variants: plain, netted (debris netting on the outside),
    sheeted (blue tarp), stair_tower (one bay with flights of stairs)."""
    bays = 1 if variant == "stair_tower" else bays
    W, D, Hl = bays * 2.0, 1.0 if variant != "stair_tower" else 2.0, 2.0
    H = lifts * Hl
    m = Mesh()
    tube = 0.05
    with uv_density(1.0):
        xs = [k * 2.0 for k in range(bays + 1)]
        for x in xs:
            for z in (0.0, D):
                m.merge(strut((x, 0.0, z), (x, H + 1.0, z), tube, "galvanised", round_=True))
                m.merge(box(0.15, 0.02, 0.15, "gunmetal", center=(x, 0.01, z)))
                m.merge(box(0.22, 0.04, 0.22, "planks", center=(x, -0.02, z)))  # sole board
        for k in range(lifts + 1):
            y = k * Hl
            for z in (0.0, D):  # ledgers along x
                m.merge(strut((0.0, y, z), (W, y, z), tube, "galvanised", round_=True))
            for x in xs:        # transoms across
                m.merge(strut((x, y, -0.15), (x, y, D + 0.15), tube, "galvanised", round_=True))
            if k == 0:
                continue
            # boards, toe board and guard rails on the outside
            if variant != "stair_tower":
                m.merge(box(W, 0.04, D - 0.1, "planks", center=(W / 2, y + 0.03, D / 2)))
            m.merge(box(W, 0.15, 0.03, "planks", center=(W / 2, y + 0.1, D + 0.02)))
            for gy in (0.5, 1.0):
                m.merge(strut((0.0, y + gy, D + 0.05), (W, y + gy, D + 0.05), tube, "galvanised", round_=True))
        for b in range(bays):  # face bracing on the outside, alternating
            x0, x1 = (b * 2.0, b * 2.0 + 2.0) if b % 2 else (b * 2.0 + 2.0, b * 2.0)
            m.merge(strut((x0, 0.0, D + 0.08), (x1, min(H, 4.0), D + 0.08), tube, "galvanised", round_=True))
        if variant == "netted":
            m.merge(_sheet((-0.05, D + 0.12), (W + 0.05, D + 0.12), 0.0, H + 1.0, "netting"))
        elif variant == "sheeted":
            m.merge(_sheet((-0.05, D + 0.12), (W + 0.05, D + 0.12), 0.0, H + 1.0, "tarp_blue", 2.0))
        elif variant == "stair_tower":
            for k in range(lifts):
                y0 = k * Hl
                x0, x1 = (0.15, 1.85) if k % 2 == 0 else (1.85, 0.15)
                z = 0.55 if k % 2 == 0 else 1.45
                steps = 8
                for i in range(steps):
                    t = (i + 0.5) / steps
                    m.merge(box(0.22, 0.04, 0.8, "galvanised",
                                center=(x0 + (x1 - x0) * t, y0 + Hl * t, z)))
                for sz in (-0.42, 0.42):
                    m.merge(strut((x0, y0, z + sz), (x1, y0 + Hl, z + sz), 0.04, "galvanised"))
                m.merge(box(2.0, 0.04, 0.9, "planks", center=(1.0, y0 + Hl + 0.03, 1.45 if k % 2 == 0 else 0.55)))
    model = _one(f"scaffold_{variant}_{seed}", m, "structure", footprint=[W, D], height=H + 1.0)
    asm.add_socket(model, "end_a", (0.0, 0.0, D / 2), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.5)
    asm.add_socket(model, "end_b", (W, 0.0, D / 2), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.5)
    return model


# --------------------------------------------------------------------------- buildings under construction

def _ibeam(a, b, h, mat, flange=None):
    """An I section from a to b, h deep: flanges and a web, with the web in the
    plane of the member and world up (or world z for a vertical column)."""
    v = tuple(b[i] - a[i] for i in range(3))
    length = math.sqrt(sum(c * c for c in v))
    f = flange or h * 0.6
    t = max(0.015, h * 0.08)
    up = (0.0, 0.0, 1.0) if abs(v[1]) > 0.9 * length else (0.0, 1.0, 0.0)
    m = box(t, length, h, mat, center=(0.0, length / 2, 0.0))       # web: depth along frame z (up)
    for s in (-1, 1):
        m.merge(box(f, length, t, mat, center=(0.0, length / 2, s * (h / 2 - t / 2))))
    return m.transformed(asm.frame(a, v, up))


def frame(variant="concrete", seed=0, floors=4, width=3, depth=2):
    """A building going up, on a 4 m column grid (width x depth modules), floors
    of 3.2 m: concrete (slabs, columns, props, rebar starters and formwork at the
    top), steel (primed I beams, metal deck lower floors, bracing) or timber
    (stud walls, partly sheathed, floor joists, roof trusses when finished)."""
    rng = _rng("frame", variant, seed)
    if variant == "timber":
        floors = min(floors, 3)
    fh, mod = 3.2, 4.0
    W, D = width * mod, depth * mod
    xs = [i * mod - W / 2 for i in range(width + 1)]
    zs = [j * mod - D / 2 for j in range(depth + 1)]
    m = Mesh()
    top = floors * fh
    with uv_density(2.0):
        m.merge(box(W + 0.6, 0.3, D + 0.6, "cast_concrete", center=(0.0, 0.15, 0.0)))  # ground slab
        if variant == "concrete":
            done = max(1, floors - 1)  # floors finished below the one being formed
            for k in range(1, floors + 1):
                y = k * fh
                for x in xs:
                    for z in zs:
                        m.merge(box(0.4, fh - 0.25, 0.4, "cast_concrete", center=(x, y - fh / 2 + 0.17, z)))
                if k <= done:
                    m.merge(box(W + 0.4, 0.25, D + 0.4, "cast_concrete", center=(0.0, y + 0.05, 0.0)))
                else:  # the top: formwork deck on props, rebar starters on the columns
                    m.merge(box(W + 0.4, 0.05, D + 0.4, "plywood", center=(0.0, y - 0.05, 0.0)))
                    for i in range(width * 2):
                        for j in range(depth * 2):
                            px, pz = -W / 2 + (i + 0.5) * 2.0, -D / 2 + (j + 0.5) * 2.0
                            m.merge(strut((px, y - fh + 0.2, pz), (px, y - 0.08, pz), 0.06, "galvanised",
                                          round_=True))
                    for z in (-D / 2 - 0.2, D / 2 + 0.2):
                        m.merge(box(W + 0.4, 0.35, 0.04, "plywood", center=(0.0, y + 0.15, z)))
                    for x in (-W / 2 - 0.2, W / 2 + 0.2):
                        m.merge(box(0.04, 0.35, D + 0.4, "plywood", center=(x, y + 0.15, 0.0)))
                    # a rebar mat (weld mesh) over part of the deck
                    x0, x1 = -W * 0.45, W * 0.15
                    flat_poly([(x0, -D * 0.4), (x1, -D * 0.4), (x1, D * 0.4), (x0, D * 0.4)], y + 0.1, "weld_mesh",
                              cell=1.0, mesh=m)
                    for x in xs:
                        for z in zs:
                            for dx in (-0.12, 0.12):
                                for dz in (-0.12, 0.12):
                                    m.merge(box(0.025, 1.0, 0.025, "rebar", center=(x + dx, y + 0.5, z + dz)))
            # edge protection on the finished floors
            for k in range(1, done + 1):
                y = k * fh + 0.18
                for z in (-D / 2 - 0.2, D / 2 + 0.2):
                    m.merge(_sheet((-W / 2 - 0.2, z), (W / 2 + 0.2, z), y, y + 1.0, "netting"))
        elif variant == "steel":
            deck = max(0, floors - 2)
            for x in xs:
                for z in zs:
                    m.merge(_ibeam((x, 0.3, z), (x, top + 0.1, z), 0.3, "primer"))
                    m.merge(box(0.5, 0.04, 0.5, "gunmetal", center=(x, 0.32, z)))
            for k in range(1, floors + 1):
                y = k * fh
                for z in zs:
                    m.merge(_ibeam((xs[0], y, z), (xs[-1], y, z), 0.35, "primer"))
                for x in xs:
                    m.merge(_ibeam((x, y, zs[0]), (x, y, zs[-1]), 0.3, "primer"))
                if k <= deck:
                    m.merge(box(W, 0.12, D, "cast_concrete", center=(0.0, y + 0.24, 0.0)))
                elif k == deck + 1:
                    m.merge(box(W * 0.5, 0.05, D, "galvanised", center=(-W / 4, y + 0.2, 0.0)))
            for k in range(floors):  # cross bracing in the end bays
                y0, y1 = k * fh + 0.3, (k + 1) * fh
                for x0, x1 in ((xs[0], xs[1]), (xs[-2], xs[-1])):
                    for z in (zs[0], zs[-1]):
                        m.merge(strut((x0, y0, z), (x1, y1, z), 0.06, "gunmetal"))
                        m.merge(strut((x1, y0, z), (x0, y1, z), 0.06, "gunmetal"))
        else:  # timber
            stud = 0.6
            for k in range(floors):
                y0 = 0.3 + k * fh
                for (ax, az), (bx, bz) in (((xs[0], zs[0]), (xs[-1], zs[0])), ((xs[-1], zs[0]), (xs[-1], zs[-1])),
                                           ((xs[-1], zs[-1]), (xs[0], zs[-1])), ((xs[0], zs[-1]), (xs[0], zs[0]))):
                    L = math.hypot(bx - ax, bz - az)
                    ux, uz = (bx - ax) / L, (bz - az) / L
                    n = int(L / stud)
                    for i in range(n + 1):
                        x, z = ax + ux * i * stud, az + uz * i * stud
                        m.merge(box(0.09 if ux else 0.045, fh - 0.3, 0.045 if ux else 0.09, "plywood",
                                    center=(x, y0 + fh / 2 - 0.1, z)))
                    for yy in (y0 + 0.02, y0 + fh - 0.22):  # plates
                        m.merge(strut((ax, yy, az), (bx, yy, bz), 0.09, "plywood", 0.045))
                    if rng.random() < 0.7 - 0.25 * k:   # sheathing on part of the wall
                        sheath = rng.uniform(0.3, 0.9) * L
                        cx, cz = ax + ux * sheath / 2, az + uz * sheath / 2
                        nx, nz = uz * 0.06, -ux * 0.06
                        m.merge(strut((cx + nx, y0, cz + nz), (cx + nx, y0 + fh - 0.2, cz + nz), sheath if ux else 0.012,
                                      "osb", 0.012 if ux else sheath))
                y = y0 + fh - 0.2
                for i in range(int(W / 0.6) + 1):  # floor joists
                    x = -W / 2 + i * 0.6
                    m.merge(box(0.045, 0.22, D, "plywood", center=(x, y + 0.11, 0.0)))
                if k < floors - 1:
                    m.merge(box(W, 0.02, D * rng.uniform(0.4, 1.0), "osb", center=(0.0, y + 0.23, -D * 0.1)))
            if rng.random() < 0.6:  # roof trusses on the top
                y = 0.3 + floors * fh
                for i in range(int(W / 0.6) + 1):
                    x = -W / 2 + i * 0.6
                    pts = [(x, y, -D / 2), (x, y + D * 0.35, 0.0), (x, y, D / 2)]
                    m.merge(strut(pts[0], pts[1], 0.045, "plywood", 0.15))
                    m.merge(strut(pts[1], pts[2], 0.045, "plywood", 0.15))
                    m.merge(strut(pts[0], pts[2], 0.045, "plywood", 0.15))
                top += D * 0.35
    return _one(f"frame_{variant}_{seed}", m, "building", footprint=[W + 0.6, D + 0.6], floors=floors,
                floor_height=fh, height=top + 1.0)


# --------------------------------------------------------------------------- cabins and containers

def _container(L, colour, doors=True):
    """A shipping container L long (along x), 2.44 wide, 2.6 high, on y=0: corner
    posts, corrugated walls and roof, doors at the +x end."""
    W, H = 2.44, 2.6
    m = Mesh()
    m.merge(box(L - 0.2, H - 0.2, W - 0.08, {"default": colour, "top": colour}, center=(0.0, H / 2, 0.0)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.merge(box(0.16, H, 0.16, colour, center=(sx * (L / 2 - 0.08), H / 2, sz * (W / 2 - 0.08))))
            for y in (0.06, H - 0.06):
                m.merge(box(0.18, 0.12, 0.18, "gunmetal", center=(sx * (L / 2 - 0.09), y, sz * (W / 2 - 0.09))))
        for y in (0.08, H - 0.08):
            m.merge(box(L, 0.16, 0.12, colour, center=(0.0, y, sx * (W / 2 - 0.06))))
    if doors:
        m.merge(box(0.04, H - 0.3, W - 0.3, colour, center=(L / 2 - 0.08, H / 2, 0.0)))
        for z in (-0.6, -0.3, 0.3, 0.6):  # locking bars
            m.merge(box(0.04, H - 0.4, 0.04, "galvanised", center=(L / 2 - 0.04, H / 2, z)))
        m.merge(box(0.03, H - 0.3, 0.02, "gunmetal", center=(L / 2 - 0.05, H / 2, 0.0)))
    return m


def _cabin_box(L, W, H, door_x, windows):
    m = Mesh()
    m.merge(box(L, H, W, {"default": "cabin", "top": "roof_metal"}, center=(0.0, H / 2 + 0.2, 0.0)))
    for x in (-L / 2 + 0.3, L / 2 - 0.3):
        for z in (-W / 2 + 0.3, W / 2 - 0.3):
            m.merge(box(0.3, 0.2, 0.3, "blocks", center=(x, 0.1, z)))
    m.merge(box(0.9, 2.0, 0.04, "door", center=(door_x, 1.2, W / 2 + 0.01)))
    for x in windows:
        m.merge(box(1.1, 0.9, 0.04, "window", center=(x, 1.6, W / 2 + 0.01)))
        m.merge(box(1.1, 0.9, 0.04, "window", center=(x, 1.6, -W / 2 - 0.01)))
    # steel steps up to the door
    m.merge(box(1.0, 0.2, 0.7, "galvanised", center=(door_x, 0.2, W / 2 + 0.4)))
    m.merge(box(1.0, 0.04, 0.35, "galvanised", center=(door_x, 0.1, W / 2 + 0.9)))
    return m


CABINS = ["site_office", "stacked_office", "toilet", "container_20", "container_40", "container_office"]


def cabin(variant="site_office", seed=0):
    rng = _rng("cabin", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        if variant == "site_office":
            m.merge(_cabin_box(6.0, 2.6, 2.6, 1.8, [-1.6, 0.2]))
            fp = [6.0, 3.6]
        elif variant == "stacked_office":
            m.merge(_cabin_box(6.0, 2.6, 2.6, 1.8, [-1.6, 0.2]))
            upper = _cabin_box(6.0, 2.6, 2.6, -1.8, [0.0, 1.8]).transformed(translate(0.0, 2.8, 0.0))
            m.merge(upper)
            # an outside stair and landing on the front
            for i in range(12):
                t = (i + 0.5) / 12
                m.merge(box(0.9, 0.04, 0.25, "galvanised", center=(1.5 - 3.0 * t * 0.9, 0.2 + 2.8 * t, 2.1)))
            m.merge(strut((1.6, 0.2, 2.6), (-1.2, 3.0, 2.6), 0.06, "galvanised", round_=True))
            m.merge(box(1.4, 0.06, 1.0, "galvanised", center=(-1.8, 3.0, 1.8)))
            m.merge(strut((-2.5, 3.0, 2.3), (-1.1, 3.0, 2.3), 0.05, "galvanised", round_=True))
            fp = [6.0, 3.6]
        elif variant == "toilet":
            col = rng.pick(["plastic_blue", "plastic_green", "orange", "plastic_grey"])
            m.merge(S.bevel_box(1.1, 2.2, 1.1, 0.06, col, (0.0, 1.1, 0.0)))
            m.merge(S.lathe([(0.62, 2.2), (0.55, 2.35), (0.0, 2.4)], 8, "white_paint", phase=math.pi / 8))
            m.merge(box(0.8, 1.9, 0.04, col, center=(0.0, 1.0, 0.56)))
            m.merge(box(0.2, 0.06, 0.03, "lamp_green", center=(0.25, 1.2, 0.59)))
            m.merge(box(0.4, 0.3, 0.02, "white_paint", center=(0.0, 1.85, 0.59)))
            fp = [1.2, 1.2]
        elif variant in ("container_20", "container_40"):
            L = 6.06 if variant == "container_20" else 12.19
            m.merge(_container(L, rng.pick(["container_red", "container_blue", "container_green"])))
            fp = [L, 2.44]
        elif variant == "container_office":
            c = _container(6.06, rng.pick(["container_red", "container_blue", "container_green", "cabin"]), False)
            c.merge(box(1.4, 0.9, 0.04, "window", center=(-1.0, 1.5, 1.23)))
            c.merge(box(0.9, 2.0, 0.04, "door", center=(1.6, 1.05, 1.23)))
            c.merge(box(0.6, 0.5, 0.25, "plastic_grey", center=(0.0, 2.2, 1.35)))  # AC unit
            m.merge(c)
            fp = [6.06, 2.44]
        else:
            raise ValueError(variant)
    return _one(f"cabin_{variant}_{seed}", m, "building", footprint=fp)


# --------------------------------------------------------------------------- fences and barriers

FENCES = ["chainlink", "temp_panel", "hoarding", "ped_barrier", "gate"]


def fence(variant="chainlink", seed=0, length=0.0):
    """A run of fence along +x from x=0, standing on y=0, its face to +z.
    Sockets end_a and end_b chain runs together."""
    rng = _rng("fence", variant, seed)
    L = length or {"chainlink": 5.0, "temp_panel": 3.5, "hoarding": 4.8, "ped_barrier": 2.3, "gate": 4.0}[variant]
    m = _model(f"fence_{variant}_{seed}", "fence", length=L)
    m.add("body", Mesh())
    body = m.parts["body"].mesh
    with uv_density(1.0):
        if variant in ("chainlink", "gate"):
            H = 2.0
            posts = [0.0, L] if variant == "gate" else [i * L / max(1, round(L / 2.5)) for i in
                                                         range(round(L / 2.5) + 1)]
            for x in posts:
                body.merge(cyl(0.04, H + 0.1, "galvanised", 8).transformed(translate(x, 0.0, 0.0)))
                body.merge(cyl(0.05, 0.04, "galvanised", 8, H + 0.1).transformed(translate(x, 0.0, 0.0)))
            if variant == "chainlink":
                body.merge(strut((0.0, H, 0.0), (L, H, 0.0), 0.04, "galvanised", round_=True))
                body.merge(_sheet((0.0, 0.0), (L, 0.0), 0.0, H - 0.05, "chainlink", 0.5))
            else:  # two leaves hinged on the posts
                for name, x0, sgn in (("leaf_a", 0.0, 1), ("leaf_b", L, -1)):
                    leaf = Mesh()
                    w = L / 2 - 0.06
                    for y in (0.15, H - 0.1):
                        leaf.merge(strut((0.0, y, 0.0), (sgn * w, y, 0.0), 0.04, "galvanised", round_=True))
                    for x in (0.0, sgn * w):
                        leaf.merge(strut((x, 0.15, 0.0), (x, H - 0.1, 0.0), 0.04, "galvanised", round_=True))
                    leaf.merge(strut((0.0, 0.15, 0.0), (sgn * w, H - 0.1, 0.0), 0.03, "galvanised", round_=True))
                    leaf.merge(_sheet((0.0, 0.0), (sgn * w, 0.0), 0.17, H - 0.13, "chainlink", 0.5))
                    m.add(name, leaf, (x0 + sgn * 0.06, 0.0, 0.0), parent="body")
                    # positive y turns swing leaf_a (pointing +x) and negative ones leaf_b to -z: both open inwards
                    _joint(m, name, "y", min(0.0, sgn * 1.4), max(0.0, sgn * 1.4))
                body.merge(box(0.3, 0.3, 0.02, "site_sign", center=(L / 2 - 0.4, 1.3, 0.04)))
        elif variant == "temp_panel":
            H = 2.0
            for x in (0.05, L - 0.05):
                body.merge(strut((x, 0.12, 0.0), (x, H, 0.0), 0.04, "galvanised", round_=True))
                body.merge(S.bevel_box(0.65, 0.14, 0.24, 0.03, "rubber", (x, 0.07, 0.0)))   # foot block
            for y in (0.12, H):
                body.merge(strut((0.05, y, 0.0), (L - 0.05, y, 0.0), 0.04, "galvanised", round_=True))
            body.merge(_sheet((0.05, 0.0), (L - 0.05, 0.0), 0.12, H, "weld_mesh"))
            body.merge(box(0.08, 0.1, 0.08, "gunmetal", center=(0.0, H - 0.3, 0.0)))     # clamp
            if rng.random() < 0.4:
                body.merge(box(1.2, 0.9, 0.02, "site_sign", center=(L / 2, 1.2, 0.02)))
        elif variant == "hoarding":
            H = 2.4
            n = max(1, round(L / 2.4))
            for i in range(n):
                x0 = i * L / n
                body.merge(box(L / n, H, 0.02, {"default": "plywood", "front": "hoarding"},
                               center=(x0 + L / n / 2, H / 2, 0.0)))
            for i in range(n + 1):  # posts and struts behind
                x = i * L / n
                body.merge(box(0.1, H, 0.1, "plywood", center=(x, H / 2, -0.06)))
                body.merge(strut((x, 0.0, -1.2), (x, H * 0.7, -0.06), 0.08, "plywood"))
                body.merge(box(0.4, 0.2, 0.4, "cast_concrete", center=(x, 0.1, -1.2)))
        elif variant == "ped_barrier":
            H = 1.1
            for x in (0.05, L - 0.05):
                body.merge(strut((x, 0.15, 0.0), (x, H, 0.0), 0.04, "galvanised", round_=True))
                body.merge(strut((x - 0.02, 0.0, -0.4), (x - 0.02, 0.15, 0.0), 0.03, "galvanised"))
                body.merge(strut((x - 0.02, 0.0, 0.4), (x - 0.02, 0.15, 0.0), 0.03, "galvanised"))
            for y in (0.15, H):
                body.merge(strut((0.05, y, 0.0), (L - 0.05, y, 0.0), 0.04, "galvanised", round_=True))
            for i in range(1, int(L / 0.12)):
                x = i * 0.12
                body.merge(box(0.015, H - 0.15, 0.015, "galvanised", center=(x, (H + 0.15) / 2, 0.0)))
        else:
            raise ValueError(variant)
    asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.3)
    asm.add_socket(m, "end_b", (L, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.3)
    return m


def fence_clips(variant, seed):
    if variant == "gate":
        return asm.joint_clips(lambda: fence(variant, seed), 8, 4, "open")
    return {"idle": {"models": [fence(variant, seed)], "fps": 1, "loop": True, "rigid": True}}


BARRIERS = ["jersey", "water_filled", "plastic_fence", "trench_plate", "road_plate_sign"]


def barrier(variant="jersey", seed=0):
    rng = _rng("barrier", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        if variant == "jersey":
            L = 3.0
            prof = [(-0.3, 0.0), (0.3, 0.0), (0.3, 0.08), (0.2, 0.3), (0.08, 0.8), (-0.08, 0.8), (-0.2, 0.3),
                    (-0.3, 0.08)]
            m.merge(S.plate(prof, L, "concrete").transformed(rot_y(math.pi / 2)))
            if rng.random() < 0.5:
                m.merge(box(L * 0.98, 0.12, 0.02, "stripe_red", center=(0.0, 0.6, 0.13)))
            fp = [L, 0.6]
        elif variant == "water_filled":
            L = 2.0
            col = rng.pick(["orange", "white_paint", "car_red"])
            prof = [(-0.25, 0.0), (0.25, 0.0), (0.25, 0.1), (0.12, 0.35), (0.1, 0.8), (-0.1, 0.8), (-0.12, 0.35),
                    (-0.25, 0.1)]
            m.merge(S.plate(prof, L, col, bevel=0.03).transformed(rot_y(math.pi / 2)))
            m.merge(cylinder(0.06, 0.06, 0.04, "white_paint", 8, "y", (0.6, 0.81, 0.0)))
            fp = [L, 0.5]
        elif variant == "plastic_fence":
            L = 2.0
            col = rng.pick(["orange", "car_red"])
            for x in (-L / 2 + 0.05, L / 2 - 0.05):
                m.merge(box(0.08, 1.0, 0.08, col, center=(x, 0.5, 0.0)))
                m.merge(S.bevel_box(0.3, 0.1, 0.6, 0.03, col, (x, 0.05, 0.0)))
            for y in (0.4, 0.85):
                m.merge(box(L, 0.18, 0.04, "stripe_red" if col == "car_red" else col, center=(0.0, y, 0.0)))
            m.merge(_sheet((-L / 2 + 0.05, 0.0), (L / 2 - 0.05, 0.0), 0.5, 0.75, "weld_mesh"))
            fp = [L, 0.6]
        elif variant == "trench_plate":
            m.merge(box(3.0, 0.03, 2.0, "gunmetal", center=(0.0, 0.015, 0.0)))
            for x in (-1.3, 1.3):
                m.merge(cylinder(0.08, 0.08, 0.02, "galvanised", 8, "y", (x, 0.04, 0.0)))
            fp = [3.0, 2.0]
        elif variant == "road_plate_sign":
            m.merge(box(0.9, 0.9, 0.03, "site_sign", center=(0.0, 0.85, 0.0)))
            for sx in (-1, 1):
                m.merge(strut((sx * 0.35, 0.0, -0.4), (sx * 0.35, 1.3, 0.0), 0.04, "galvanised"))
                m.merge(strut((sx * 0.35, 0.0, 0.4), (sx * 0.35, 1.3, 0.0), 0.04, "galvanised"))
            m.merge(box(0.4, 0.1, 0.25, "sandbag", center=(0.0, 0.05, -0.45)))
            fp = [0.9, 0.9]
        else:
            raise ValueError(variant)
    return _one(f"barrier_{variant}_{seed}", m, "prop", footprint=fp, blocks_movement=variant != "trench_plate")


# --------------------------------------------------------------------------- stacks of materials

def _pallet(w=1.2, d=1.0):
    m = Mesh()
    for z in (-d / 2 + 0.05, 0.0, d / 2 - 0.05):
        m.merge(box(w, 0.08, 0.1, "planks", center=(0.0, 0.04, z)))
    for x in (-w / 2 + 0.05, 0.0, w / 2 - 0.05):
        m.merge(box(0.1, 0.06, d, "planks", center=(x, 0.11, 0.0)))
    for i in range(6):
        m.merge(box(w * 0.98 / 6 * 0.8, 0.02, d, "planks", center=(-w / 2 + (i + 0.5) * w / 6, 0.15, 0.0)))
    return m


STACKS = ["bricks", "blocks", "bags", "lumber", "plywood", "pipes", "steel", "rebar", "scaffold_tubes", "pallets",
          "cable_drum", "kerbs"]


def stack(variant="bricks", seed=0):
    """Materials as they are delivered: on pallets, on timber bearers or in racks."""
    rng = _rng("stack", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        if variant in ("bricks", "blocks", "bags"):
            m.merge(_pallet())
            h = {"bricks": 0.75, "blocks": 0.9, "bags": 0.6}[variant]
            mat = {"bricks": "brick", "blocks": "blocks", "bags": "bags"}[variant]
            m.merge(box(1.1, h, 0.95, mat, center=(0.0, 0.16 + h / 2, 0.0)))
            if variant != "bags":  # the shrink wrap straps
                for x in (-0.3, 0.3):
                    m.merge(box(0.03, h + 0.01, 0.96, "white_paint", center=(x, 0.16 + h / 2, 0.0)))
            if variant == "bags" and rng.random() < 0.6:
                m.merge(box(0.55, 0.15, 0.4, "bags", center=(0.2, 0.16 + h + 0.075, 0.1)))
            fp = [1.2, 1.0]
        elif variant in ("lumber", "plywood"):
            L = 4.8 if variant == "lumber" else 2.44
            Wd = 1.2
            for x in (-L * 0.35, 0.0, L * 0.35):
                m.merge(box(0.1, 0.1, Wd, "planks", center=(x, 0.05, 0.0)))
            if variant == "lumber":
                rows = rng.randint(4, 7)
                for r in range(rows):
                    y = 0.1 + r * 0.1
                    for k in range(8):
                        z = -Wd / 2 + (k + 0.5) * Wd / 8
                        m.merge(box(L, 0.095, Wd / 8 * 0.95, {"default": "planks", "left": "lumber", "right": "lumber"},
                                    center=(rng.uniform(-0.05, 0.05), y + 0.05, z)))
                    if r % 2 == 1:  # sticks between the layers
                        for x in (-L * 0.35, 0.0, L * 0.35):
                            m.merge(box(0.04, 0.01, Wd, "planks", center=(x, y + 0.1, 0.0)))
            else:
                sheets = rng.randint(10, 30)
                m.merge(box(L, sheets * 0.018, Wd, {"default": "osb" if rng.random() < 0.4 else "plywood"},
                            center=(0.0, 0.1 + sheets * 0.009, 0.0)))
            fp = [L, Wd]
        elif variant == "pipes":
            r, L = 0.45, 2.5
            rows = [3, 2, 1] if rng.random() < 0.6 else [2, 1]
            for i, n in enumerate(rows):
                for k in range(n):
                    x = (k - (n - 1) / 2) * r * 2.05
                    y = r + i * r * 1.75
                    p = S.lathe([(r, -L / 2), (r, L / 2), (r * 0.8, L / 2), (r * 0.8, -L / 2), (r, -L / 2)], 12,
                                "concrete", caps=False, follow=True)
                    m.merge(p.transformed(translate(x, y, 0.0), rot_x(math.pi / 2)))
            for z in (-0.8, 0.8):
                m.merge(box(len(rows) * r * 2.4, 0.1, 0.1, "planks", center=(0.0, 0.0, z)).transformed(
                    translate(0.0, 0.05, 0.0)))
            fp = [rows[0] * r * 2.1, L]
        elif variant == "steel":
            L = 6.0
            for x in (-2.0, 0.0, 2.0):
                m.merge(box(0.1, 0.12, 1.4, "planks", center=(x, 0.06, 0.0)))
            for r in range(rng.randint(2, 3)):
                for k in range(4):
                    z = -0.5 + k * 0.33
                    y = 0.12 + r * 0.32 + 0.15
                    m.merge(_ibeam((-L / 2, y, z), (L / 2, y, z), 0.3, "primer", 0.18))
            fp = [L, 1.4]
        elif variant == "rebar":
            L = 6.0
            for x in (-2.0, 0.0, 2.0):
                m.merge(box(0.1, 0.12, 1.4, "planks", center=(x, 0.06, 0.0)))
            for b in range(rng.randint(2, 4)):
                z = -0.45 + b * 0.32
                m.merge(cylinder(0.12, 0.12, L, "rebar", 8, "x", (rng.uniform(-0.2, 0.2), 0.24, z),
                                 cap_mats=("rust", "rust")))
                for x in (-2.2, 0.0, 2.2):
                    m.merge(cylinder(0.125, 0.125, 0.04, "orange", 8, "x", (x, 0.24, z)))
            fp = [L, 1.4]
        elif variant == "scaffold_tubes":
            L = 4.0
            for x in (-1.6, 0.0, 1.6):
                m.merge(box(0.08, 0.6, 1.0, "galvanised", center=(x, 0.3, 0.0)))
            for r in range(4):
                for k in range(8):
                    z = -0.45 + k * 0.13
                    m.merge(cylinder(0.025, 0.025, L, "galvanised", 6, "x", (0.0, 0.08 + r * 0.06, z)))
            fp = [L, 1.0]
        elif variant == "pallets":
            n = rng.randint(3, 10)
            for k in range(n):
                m.merge(_pallet().transformed(translate(rng.uniform(-0.03, 0.03), k * 0.16, 0.0),
                                              rot_y(rng.uniform(-0.05, 0.05))))
            fp = [1.2, 1.0]
        elif variant == "cable_drum":
            r, w = 0.8, 0.8
            m.merge(cylinder(r, r, 0.06, "planks", 14, "x", (w / 2, r, 0.0)))
            m.merge(cylinder(r, r, 0.06, "planks", 14, "x", (-w / 2, r, 0.0)))
            m.merge(cylinder(r * 0.75, r * 0.75, w - 0.06, rng.pick(["rubber", "orange", "plastic_green"]), 14, "x",
                             (0.0, r, 0.0)))
            m.merge(cylinder(0.08, 0.08, w + 0.2, "gunmetal", 8, "x", (0.0, r, 0.0)))
            for z in (-0.6, 0.6):
                m.merge(box(w + 0.2, 0.1, 0.12, "planks", center=(0.0, 0.05, z)))
            fp = [w + 0.2, r * 2]
        elif variant == "kerbs":
            m.merge(_pallet())
            for r in range(3):
                for k in range(3):
                    m.merge(box(0.9, 0.25, 0.13, "kerb", center=(0.0, 0.16 + r * 0.26 + 0.125, -0.3 + k * 0.3)))
            fp = [1.2, 1.0]
        else:
            raise ValueError(variant)
    return _one(f"stack_{variant}_{seed}", m, "prop", footprint=fp, blocks_movement=True)


# --------------------------------------------------------------------------- piles

PILES = ["dirt", "gravel", "sand", "rubble", "topsoil", "mud"]


def pile(variant="dirt", seed=0, size=2.0):
    """A heap of loose material on y=0, `size` metres across (radius about
    size/2), lumpy and a little irregular."""
    from ..props import displace

    rng = _rng("pile", variant, seed)
    mat = {"dirt": "dirt", "gravel": "gravel", "sand": "sand", "rubble": "rubble", "topsoil": "dirt",
           "mud": "mud"}[variant]
    R = size / 2
    h = R * {"sand": 0.55, "gravel": 0.6, "mud": 0.35}.get(variant, 0.7)
    prof = [(R, 0.0)] + [(R * (1 - t) ** 0.8, h * math.sin(t * math.pi / 2)) for t in (0.25, 0.5, 0.75, 0.92)] + \
           [(0.0, h)]
    with uv_density(1.0):
        mesh = S.lathe(prof, 12, mat)
    mesh = displace(mesh, rng, R * 0.12, 1.0, 1.0)
    # keep the base flat on the ground
    mesh.tris = [tuple((p[0], max(0.0, p[1]), p[2]) for p in t[:3]) + t[3:] for t in mesh.tris]
    mesh = mesh.transformed(rot_y(rng.uniform(0, TAU)))
    if variant == "rubble":
        for _ in range(int(size * 3)):
            a, r = rng.uniform(0, TAU), rng.uniform(0, R * 0.8)
            y = h * (1 - (r / R)) * 0.9
            chunk = box(rng.uniform(0.15, 0.4), rng.uniform(0.1, 0.25), rng.uniform(0.15, 0.4),
                        rng.pick(["brick", "concrete", "rebar"]), center=(0.0, 0.0, 0.0))
            mesh.merge(chunk.transformed(translate(math.cos(a) * r, y, math.sin(a) * r),
                                         rot_y(rng.uniform(0, TAU)), rot_x(rng.uniform(-0.4, 0.4))))
    return _one(f"pile_{variant}_{seed}", mesh, "prop", footprint=[size, size], height=h, blocks_movement=True)


# --------------------------------------------------------------------------- ground tiles

GROUNDS = ["dirt_lot", "mud", "gravel_pad", "excavation", "foundation", "trench"]


def _ring(outer, inner, y_out, y_in, mat, mesh, below):
    """Quads between two concentric axis-aligned rectangles (outer at y_out,
    inner at y_in), facing away from the point `below` (inside the ground)."""
    (ox, oz), (ix, iz) = outer, inner
    o = [(-ox, y_out, -oz), (ox, y_out, -oz), (ox, y_out, oz), (-ox, y_out, oz)]
    i = [(-ix, y_in, -iz), (ix, y_in, -iz), (ix, y_in, iz), (-ix, y_in, iz)]
    for k in range(4):
        quad = [o[k], o[(k + 1) % 4], i[(k + 1) % 4], i[k]]
        mesh.poly(quad, mat, outward=below)


def ground(variant="dirt_lot", seed=0):
    """8 x 8 m site ground tiles centred on the origin, the top at y=0 (pits go
    below it). They line up with the road tiles."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    T = 4.0
    sq = [(-T, -T), (T, -T), (T, T), (-T, T)]
    with uv_density(2.0):
        if variant in ("dirt_lot", "mud", "gravel_pad"):
            flat_poly(sq, 0.0, {"dirt_lot": "dirt", "mud": "mud", "gravel_pad": "gravel"}[variant], cell=4.0, mesh=m)
            if variant == "mud":
                for _ in range(3):
                    x, z = rng.uniform(-3, 3), rng.uniform(-3, 3)
                    flat_poly(S.circle(rng.uniform(0.4, 0.9), 8, x, z), 0.01, "water", mesh=m)
            if variant == "gravel_pad":
                for x in (-T, T):
                    m.merge(box(0.1, 0.12, 2 * T, "kerb", center=(x - 0.05 * (1 if x > 0 else -1), 0.06, 0.0)))
        elif variant == "excavation":
            d = 2.4
            _ring((T, T), (3.0, 3.0), 0.0, 0.0, "dirt", m, (0.0, -5.0, 0.0))
            _ring((3.0, 3.0), (2.0, 2.0), 0.0, -d, "mud", m, (0.0, -20.0, 0.0))  # the earth is below and around
            flat_poly([(-2.0, -2.0), (2.0, -2.0), (2.0, 2.0), (-2.0, 2.0)], -d, "mud", cell=4.0, mesh=m)
            flat_poly(S.circle(0.6, 8, 0.8, -0.6), -d + 0.01, "water", mesh=m)
            m.merge(box(0.7, 0.4, 0.7, "concrete", center=(-1.2, -d + 0.2, 1.2)))   # a pump
            for x in (-3.1, 3.1):  # edge barriers
                m.merge(_sheet((x, -3.1), (x, 3.1), 0.0, 1.0, "weld_mesh"))
            for z in (-3.1, 3.1):
                m.merge(_sheet((-3.1, z), (3.1, z), 0.0, 1.0, "weld_mesh"))
        elif variant == "foundation":
            flat_poly(sq, 0.0, "dirt", cell=4.0, mesh=m)
            m.merge(box(6.0, 0.35, 6.0, "cast_concrete", center=(0.0, 0.175, 0.0)))
            for x in (-3.0, 3.0):     # formwork boards still round the edge on two sides
                m.merge(box(0.04, 0.45, 6.1, "plywood", center=(x * 1.01, 0.22, 0.0)))
            for i in range(4):        # column starter bars
                for j in range(4):
                    x, z = -2.4 + i * 1.6, -2.4 + j * 1.6
                    if (i + j) % 2 == 0:
                        for dx in (-0.1, 0.1):
                            for dz in (-0.1, 0.1):
                                m.merge(box(0.025, 1.2, 0.025, "rebar", center=(x + dx, 0.95, z + dz)))
        elif variant == "trench":
            d, w = 1.6, 1.0
            flat_poly([(-T, -T), (-w / 2, -T), (-w / 2, T), (-T, T)], 0.0, "dirt", cell=4.0, mesh=m)
            flat_poly([(w / 2, -T), (T, -T), (T, T), (w / 2, T)], 0.0, "dirt", cell=4.0, mesh=m)
            for sx in (-1, 1):
                x = sx * w / 2
                m.poly([(x, 0.0, -T), (x, 0.0, T), (x, -d, T), (x, -d, -T)], "mud", outward=(x + sx, -0.5, 0.0))
            flat_poly([(-w / 2, -T), (w / 2, -T), (w / 2, T), (-w / 2, T)], -d, "mud", cell=4.0, mesh=m)
            for z in (-2.5, 0.0, 2.5):  # trench shoring: plates and struts
                for sx in (-1, 1):
                    m.merge(box(0.06, d, 1.8, "gunmetal", center=(sx * (w / 2 - 0.04), -d / 2, z)))
                m.merge(cylinder(0.05, 0.05, w - 0.1, "orange", 6, "x", (0.0, -0.5, z)))
            m.merge(cylinder(0.3, 0.3, 2 * T, "concrete", 10, "z", (0.0, -d + 0.3, 0.0)))  # the pipe being laid
            for z in (-T + 0.3, T - 0.3):
                m.merge(box(0.1, 0.6, 0.1, "orange", center=(-w / 2 - 0.2, 0.3, z)))
        else:
            raise ValueError(variant)
    return _one(f"ground_{variant}_{seed}", m, "tile", footprint=[8.0, 8.0], connects="")


# --------------------------------------------------------------------------- site props

PROPS = ["wheelbarrow", "cement_mixer", "generator", "light_tower", "compressor", "skip", "sign_board", "ladder",
         "gang_box", "ibc_tank", "temp_lights", "hard_hat"]


def site_prop(variant="wheelbarrow", seed=0):
    rng = _rng("site_prop", variant, seed)
    m = _model(f"site_prop_{variant}_{seed}", "prop")
    m.add("body", Mesh())
    body = m.parts["body"].mesh
    paint = rng.pick(["machine_yellow", "orange", "car_red", "car_green", "car_blue"])
    with uv_density(0.5):
        if variant == "wheelbarrow":
            tray = S.lathe([(0.12, 0.0), (0.32, 0.28)], 4, paint, phase=math.pi / 4, caps=False)
            tray.merge(S.lathe([(0.32, 0.28), (0.3, 0.27), (0.11, 0.01)], 4, "gunmetal", phase=math.pi / 4,
                               caps=False, follow=True))
            body.merge(tray.transformed(translate(0.0, 0.32, 0.05)))
            for sx in (-1, 1):
                body.merge(strut((sx * 0.22, 0.4, -0.75), (sx * 0.08, 0.25, 0.45), 0.035, "gunmetal", round_=True))
                body.merge(strut((sx * 0.2, 0.0, -0.3), (sx * 0.2, 0.35, -0.3), 0.03, "gunmetal", round_=True))
                body.merge(cylinder(0.025, 0.025, 0.15, "rubber", 6, "z", (sx * 0.22, 0.42, -0.8)))
            m.add("wheel_0", _wheel(0.18, 0.08, "gunmetal"), (0.0, 0.18, 0.45), parent="body")
            m.meta["wheels"] = ["wheel_0"]
        elif variant == "cement_mixer":
            body.merge(box(0.6, 0.06, 0.06, paint, center=(0.0, 0.5, 0.0)))
            for sx in (-1, 1):
                body.merge(strut((sx * 0.3, 0.0, -0.3), (sx * 0.25, 0.75, 0.0), 0.05, paint))
                body.merge(strut((sx * 0.3, 0.0, 0.35), (sx * 0.25, 0.75, 0.0), 0.05, paint))
            body.merge(box(0.3, 0.25, 0.25, "gunmetal", center=(0.25, 0.85, -0.15)))
            m.add("drum_mount", Mesh(), (0.0, 0.9, 0.05), parent="body")
            m.parts["drum_mount"].rot = (0.5, 0.0, 0.0)
            drum = S.lathe([(0.2, -0.35), (0.38, -0.2), (0.38, 0.05), (0.18, 0.35), (0.16, 0.4)], 12, paint,
                           seg_mats=[paint, "gunmetal", paint, paint])
            m.add("drum", drum.transformed(rot_x(-math.pi / 2)), parent="drum_mount")
            _joint(m, "drum", "z", 0.0, TAU, spin=TAU / 6)
            m.add("wheel_0l", _wheel(0.15, 0.07, "gunmetal"), (0.33, 0.15, -0.3), parent="body")
            m.add("wheel_0r", _wheel(0.15, 0.07, "gunmetal"), (-0.33, 0.15, -0.3), parent="body")
            m.meta["wheels"] = ["wheel_0l", "wheel_0r"]
        elif variant == "generator":
            body.merge(S.bevel_box(1.6, 1.2, 0.9, 0.08, paint, (0.0, 0.7, 0.0)))
            body.merge(box(1.7, 0.1, 1.0, "gunmetal", center=(0.0, 0.05, 0.0)))
            _grille(body, 0.6, 0.5, -0.4, 0.75, 0.46, normal_z=1)
            body.merge(box(0.3, 0.2, 0.02, "lamp_amber", center=(0.45, 0.9, 0.46)))
            body.merge(cylinder(0.05, 0.05, 0.3, "gunmetal", 6, "y", (0.6, 1.4, -0.2)))
            body.merge(box(0.2, 0.15, 0.04, "orange", center=(0.6, 0.55, 0.47)))       # sockets
        elif variant == "light_tower":
            body.merge(S.bevel_box(1.2, 1.0, 2.0, 0.08, paint, (0.0, 0.85, 0.0)))
            body.merge(strut((0.0, 0.55, 1.0), (0.0, 0.45, 2.0), 0.08, "gunmetal"))       # tow bar
            for sx in (-1, 1):
                body.merge(strut((sx * 0.6, 0.6, 0.6), (sx * 1.2, 0.0, 0.6), 0.06, "gunmetal"))
                body.merge(strut((sx * 0.6, 0.6, -0.6), (sx * 1.2, 0.0, -0.6), 0.06, "gunmetal"))
            body.merge(strut((0.0, 1.35, -0.6), (0.0, 7.0, -0.6), 0.12, "galvanised"))
            head = Mesh()
            head.merge(box(1.4, 0.08, 0.08, "gunmetal", center=(0.0, 0.0, 0.0)))
            for x in (-0.5, -0.17, 0.17, 0.5):
                for y in (-0.2, 0.2):
                    head.merge(box(0.3, 0.3, 0.15, "gunmetal", center=(x, y, 0.0)))
                    head.merge(box(0.26, 0.26, 0.02, "lamp_white", center=(x, y, 0.08)))
            m.add("head", head, (0.0, 7.1, -0.5), parent="body")
            m.parts["head"].rot = (0.25, 0.0, 0.0)
            _joint(m, "head", "y", -0.8, 0.8)
            m.add("wheel_0l", _wheel(0.28, 0.15, "gunmetal"), (0.68, 0.28, 0.0), parent="body")
            m.add("wheel_0r", _wheel(0.28, 0.15, "gunmetal"), (-0.68, 0.28, 0.0), parent="body")
            m.meta["wheels"] = ["wheel_0l", "wheel_0r"]
        elif variant == "compressor":
            body.merge(S.bevel_box(1.2, 0.9, 1.8, 0.12, paint, (0.0, 0.85, -0.1)))
            _grille(body, 0.8, 0.4, 0.0, 0.85, -1.01)
            body.merge(strut((0.0, 0.5, 0.8), (0.0, 0.42, 1.8), 0.08, "gunmetal"))
            body.merge(cylinder(0.06, 0.06, 0.1, "gunmetal", 6, "z", (0.0, 0.42, 1.82)))
            for k in range(2):
                body.merge(cylinder(0.04, 0.04, 0.1, "gunmetal", 6, "x", (0.62, 0.8 + k * 0.15, 0.5)))
            body.merge(S.sweep([(0.66, 0.8, 0.5), (0.8, 0.6, 0.6), (0.7, 0.2, 0.9), (0.2, 0.05, 1.4)],
                               S.circle(0.03, 5), "rubber"))
            m.add("wheel_0l", _wheel(0.3, 0.15, "gunmetal"), (0.7, 0.3, -0.2), parent="body")
            m.add("wheel_0r", _wheel(0.3, 0.15, "gunmetal"), (-0.7, 0.3, -0.2), parent="body")
            m.meta["wheels"] = ["wheel_0l", "wheel_0r"]
        elif variant == "skip":
            col = rng.pick(["machine_yellow", "car_green", "car_blue", "orange"])
            prof = [(-1.3, 0.0), (1.3, 0.0), (1.9, 1.2), (-1.9, 1.2)]
            outer = S.plate(prof, 1.7, col)
            body.merge(outer)
            body.merge(box(3.6, 0.04, 1.6, rng.pick(["rubble", "rubble", "planks"]), center=(0.0, 1.1, 0.0)))
            for x in (-1.0, 1.0):
                body.merge(box(0.08, 0.3, 1.8, col, center=(x, 0.95, 0.0)))
            for sx in (-1, 1):
                body.merge(box(0.3, 0.06, 0.06, "gunmetal", center=(sx * 1.85, 1.15, 0.9)))
            if rng.random() < 0.5:
                for _ in range(4):
                    body.merge(box(rng.uniform(0.3, 1.2), 0.1, 0.12, rng.pick(["planks", "plywood", "brick"]),
                                   center=(rng.uniform(-1.2, 1.2), 1.18, rng.uniform(-0.6, 0.6))))
        elif variant == "sign_board":
            body.merge(box(1.2, 0.9, 0.03, "site_sign", center=(0.0, 1.45, 0.0)))
            for sx in (-1, 1):
                body.merge(strut((sx * 0.55, 0.0, 0.0), (sx * 0.55, 1.95, 0.0), 0.05, "galvanised", round_=True))
                body.merge(S.bevel_box(0.6, 0.12, 0.2, 0.03, "rubber", (sx * 0.55, 0.06, 0.0)))
        elif variant == "ladder":
            H = 3.6
            lean = 0.27
            for sx in (-1, 1):
                body.merge(box(0.06, H, 0.04, "galvanised", center=(sx * 0.22, H / 2, 0.0)))
            for k in range(int(H / 0.28)):
                body.merge(box(0.44, 0.03, 0.03, "galvanised", center=(0.0, 0.2 + k * 0.28, 0.0)))
            body.merge(box(0.5, 0.04, 0.08, "rubber", center=(0.0, 0.02, 0.0)))
            m.parts["body"].rot = (-lean, 0.0, 0.0)
        elif variant == "gang_box":
            body.merge(S.bevel_box(1.2, 0.7, 0.65, 0.04, paint, (0.0, 0.4, 0.0)))
            body.merge(box(1.25, 0.06, 0.7, "gunmetal", center=(0.0, 0.78, 0.0)))
            for x in (-0.4, 0.4):
                body.merge(box(0.12, 0.1, 0.04, "gunmetal", center=(x, 0.6, 0.34)))
            body.merge(box(1.3, 0.06, 0.06, "gunmetal", center=(0.0, 0.03, 0.25)))
            body.merge(box(1.3, 0.06, 0.06, "gunmetal", center=(0.0, 0.03, -0.25)))
        elif variant == "ibc_tank":
            body.merge(box(1.2, 0.14, 1.0, "gunmetal", center=(0.0, 0.07, 0.0)))
            body.merge(S.bevel_box(1.1, 0.95, 0.92, 0.05, "white_paint", (0.0, 0.62, 0.0)))
            body.merge(box(1.16, 1.0, 0.98, "weld_mesh", center=(0.0, 0.62, 0.0)))
            body.merge(cylinder(0.12, 0.12, 0.06, "plastic_grey", 8, "y", (0.0, 1.13, 0.0)))
            body.merge(cylinder(0.05, 0.05, 0.12, "gunmetal", 6, "z", (0.0, 0.25, 0.5)))
        elif variant == "temp_lights":
            body.merge(S.bevel_box(0.6, 0.5, 0.6, 0.05, paint, (0.0, 0.3, 0.0)))
            body.merge(strut((0.0, 0.55, 0.0), (0.0, 2.6, 0.0), 0.08, "galvanised", round_=True))
            head = S.bevel_box(0.35, 0.95, 0.25, 0.04, "gunmetal", (0.0, 3.0, 0.0))
            for k, lamp in enumerate(("lamp_red", "lamp_amber", "lamp_green")):
                head.merge(cylinder(0.1, 0.1, 0.04, lamp, 8, "z", (0.0, 3.3 - k * 0.3, 0.14)))
            body.merge(head)
            body.merge(box(0.4, 0.3, 0.02, "lamp_amber", center=(0.0, 2.3, 0.05)))
            body.merge(box(0.5, 0.25, 0.4, "galvanised", center=(0.0, 0.7, -0.25)))  # battery
        elif variant == "hard_hat":
            col = rng.pick(["machine_yellow", "white_paint", "orange", "car_blue"])
            body.merge(sphere(0.13, col, 4, 10, (0.0, 0.0, 0.0), (1.0, 0.9, 1.15), hemisphere=True))
            body.merge(cylinder(0.15, 0.17, 0.015, col, 10, "y", (0.0, 0.008, 0.03)))
            body.merge(box(0.025, 0.03, 0.22, col, center=(0.0, 0.1, 0.0)))   # the ridge, sunk into the crown
        else:
            raise ValueError(variant)
    return m


def site_prop_clips(variant, seed):
    if variant in ("cement_mixer", "light_tower"):
        return asm.joint_clips(lambda: site_prop(variant, seed), 6, 6, "work")
    return {"idle": {"models": [site_prop(variant, seed)], "fps": 1, "loop": True, "rigid": True}}


# --------------------------------------------------------------------------- registry

_SITE = ("construction", "prop")
register("construction", "machine", machine, MACHINES, ("construction", "vehicle", "machine"), LAYOUT,
         clips=machine_clips, doc="excavators, dozers, loaders, trucks, forklifts, rollers and cranes")
register("construction", "tower_crane", tower_crane, ["hammerhead", "luffing"], ("construction", "structure"), LAYOUT,
         clips=tower_crane_clips, params={"height": Param(30.0, 10.0, 80.0, "mast height"),
                                          "jib": Param(30.0, 10.0, 70.0, "jib length")})
register("construction", "scaffold", scaffold, ["plain", "netted", "sheeted", "stair_tower"],
         ("construction", "structure"), LAYOUT,
         params={"bays": Param(3, 1, 12, "2 m bays along x"), "lifts": Param(3, 1, 15, "2 m lifts")})
register("construction", "frame", frame, ["concrete", "steel", "timber"], ("construction", "building", "structure"),
         LAYOUT, params={"floors": Param(4, 1, 15), "width": Param(3, 1, 8, "4 m modules"),
                         "depth": Param(2, 1, 6, "4 m modules")})
register("construction", "cabin", cabin, CABINS, ("construction", "building"), LAYOUT)
register("construction", "fence", fence, FENCES, ("construction", "fence"), LAYOUT, clips=fence_clips,
         params={"length": Param(0.0, 0.0, 30.0, "run length in metres (0: one panel)")})
register("construction", "barrier", barrier, BARRIERS, _SITE + ("street",), LAYOUT)
register("construction", "stack", stack, STACKS, _SITE, LAYOUT)
register("construction", "pile", pile, PILES, _SITE, LAYOUT, params={"size": Param(2.0, 0.5, 12.0, "width in metres")})
register("construction", "ground", ground, GROUNDS, ("construction", "tile"), LAYOUT)
register("construction", "site_prop", site_prop, PROPS, _SITE, LAYOUT, clips=site_prop_clips)
