"""Norse kit: a settlement of the far north on the frost atlas. Turf-roofed
longhouses, a great hall with carved gables, a pit hut, a storehouse on
stilts, a smithy, a boathouse and a watchtower; palisades, a gate and
wattle fences; runestones, carved posts, racks of shields and weapons, a
loom, an anvil, a cauldron, a high seat, a well and the rest of village
life; a longship beached on rollers and a rowing boat; and village,
farmstead and frozen-fjord harbour patches laid on the frost kit's ground.

Buildings stand on y = 0 with the front (and a "door" socket) facing +z.
Palisades and fences run along +x from x = 0 with end_a / end_b sockets;
the gate's leaves swing in "open", banners stir in "wave", the fire pit
flickers in "burn". Standard library only.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, prism, rot_x, rot_y, rot_z, scale, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import LAYOUT, fin, meta_size, recolour, torus
from .ship import sea_hull

TAU = N.TAU
SHIELDS = ["shield_red", "shield_blue", "shield_yellow"]


def _rng(*key):
    return N.rng_for("norse", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _collide(m, mesh, shrink=0.9):
    lo, hi = mesh.bounds()
    asm.box_collider(m, "body", (lo[0] * shrink, 0.0, lo[2] * shrink), (hi[0] * shrink, hi[1], hi[2] * shrink))


def shield(r=0.42, colours=("shield_red", "wool_natural"), quarters=4):
    """A round shield facing +z, its face painted in alternating wedges, an iron boss and rim."""
    disc = cylinder(r, r, 0.04, colours[0], 12, "z")

    def pick(c, ny, mat):
        if abs(c[2]) < 0.015:                                        # the rim's edge stays wood
            return "dark_wood"
        k = int((math.atan2(c[1], c[0]) % TAU) / (TAU / quarters))
        return colours[k % len(colours)]
    out = recolour(disc, pick)
    out.merge(sphere(r * 0.22, "iron", 3, 8, (0.0, 0.0, 0.03), (1.0, 1.0, 0.6), hemisphere=False))
    out.merge(torus(r, 0.02, "iron", 14, 4).transformed(rot_x(math.pi / 2)))
    return out


def _roof(b, x0, z0, x1, z1, y, rise, snow, rng, roof="sod", end="smoke_timber", ridge="x", overhang=0.45,
          rake=0.3, thick=0.3):
    """A pitched roof (sod unless told otherwise), with a blanket of snow
    down from the ridge over `snow` (0..1) of each slope."""
    H.gable_roof(b, x0, z0, x1, z1, y, rise, roof, end, ridge=ridge, overhang=overhang, rake=rake, thick=thick,
                 trim="tarred", roof_cell=2.0, end_cell=1.5, under="planks")
    if snow <= 0:
        return
    f = min(1.0, snow * rng.uniform(0.75, 1.0))
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    if ridge == "x":
        hw = (z1 - z0) / 2
        a, c = (x0, cz - hw * f), (x1, cz + hw * f)
    else:
        hw = (x1 - x0) / 2
        a, c = (cx - hw * f, z0), (cx + hw * f, z1)
    H.gable_roof(b, a[0], a[1], c[0], c[1], y + rise * (1 - f) + 0.04, rise * f, "snow", "snow", ridge=ridge,
                 overhang=0.0, rake=rake + 0.02, thick=0.06, trim="snow", roof_cell=2.0, end_cell=1.5, under="snow")


def _finials(b, x, y, z, along="x", mat="knotwork", h=1.1):
    """Crossed carved gable boards (dragon heads) where the ridge ends."""
    for s in (-1, 1):
        if along == "x":
            pts = [(x, y - 0.3, z + s * 0.5), (x, y + h * 0.6, z - s * 0.15), (x, y + h, z - s * 0.45)]
        else:
            pts = [(x + s * 0.5, y - 0.3, z), (x - s * 0.15, y + h * 0.6, z), (x - s * 0.45, y + h, z)]
        b.merge(N.limb(pts, [0.09, 0.07, 0.04], mat, 4))


def _bowed(L, W, bow=0.35, n=6):
    """A longhouse's boat-shaped outline: the long walls bow out in the middle (ccw, x along)."""
    pts = []
    for k in range(n + 1):
        x = -L / 2 + L * k / n
        pts.append((x, -(W / 2 + bow * math.sin(math.pi * k / n))))
    for k in range(n, -1, -1):
        x = -L / 2 + L * k / n
        pts.append((x, W / 2 + bow * math.sin(math.pi * k / n)))
    return pts


def _door(m, b, x, z, w=1.1, h=1.9, y=0.0):
    H.door(b, (x, y, z + 0.02), (0.0, 1.0), w, h, "studded_door", trim="dark_wood", frame=0.14)
    asm.add_socket(m, "door", (x, y, z + 0.05), (0.0, 0.0, 1.0), part="body", kind="door")


def _ladder(b, base, top, w=0.5, mat="weathered"):
    for s in (-1, 1):
        b.merge(N.limb([(base[0] + s * w / 2, base[1], base[2]), (top[0] + s * w / 2, top[1], top[2])],
                       [0.04, 0.04], mat, 4))
    n = max(2, int((top[1] - base[1]) / 0.35))
    for k in range(1, n):
        t = k / n
        p = [base[i] + (top[i] - base[i]) * t for i in range(3)]
        b.merge(cylinder(0.025, 0.025, w, mat, 4, "x", tuple(p)))


def _stilt(b, x, z, h, r=0.12):
    b.merge(cylinder(r, r, h, "tarred", 6, "y", (x, h / 2, z)))
    b.merge(box(r * 3.2, 0.12, r * 3.2, "stone", center=(x, h - 0.06, z)))


# --------------------------------------------------------------------------- buildings

BUILDINGS = ["longhouse", "great_hall", "hut", "storehouse", "smithy", "boathouse", "watchtower"]


def building(variant="longhouse", seed=0, snow=0.5):
    """The settlement's buildings (see the module doc). snow 0..1: how much
    has settled on the roof."""
    rng = _rng("building", variant, seed)
    m = _model(f"norse_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant in ("longhouse", "great_hall"):
            hall = variant == "great_hall"
            L = rng.uniform(18.0, 22.0) if hall else rng.uniform(12.0, 16.0)
            W = rng.uniform(7.0, 8.0) if hall else rng.uniform(5.0, 6.0)
            wall_h = 3.0 if hall else 2.0
            outline = _bowed(L, W, 0.4 if hall else 0.3)
            prism(outline, 0.0, wall_h, {"side": "smoke_timber" if hall else "daub", "top": "planks"}, cell=1.5,
                  mesh=b)
            # stone footing and the bowed walls' outer posts
            prism([(x * 1.02, z * 1.02) for x, z in outline], 0.0, 0.35, {"side": "stone", "top": "stone"}, cell=1.0,
                  mesh=b)
            for x, z in outline[1:-1]:
                if abs(abs(x) - L / 2) > 0.1:
                    b.merge(N.limb([(x * 1.03, 0.0, z * 1.06), (x * 1.0, wall_h + 0.1, z * 1.0)], [0.14, 0.12],
                                   "tarred", 5))
            rise = W * (0.62 if hall else 0.5)
            ww = W / 2 + (0.4 if hall else 0.3)
            _roof(b, -L / 2, -ww, L / 2, ww, wall_h, rise, snow, rng, "thatch" if hall else "sod")
            top = wall_h + rise
            for s in (-1, 1):
                _finials(b, s * (L / 2 + 0.3), top, 0.0, "x", "knotwork" if hall else "dark_wood", 1.3 if hall else 0.9)
            b.merge(box(0.9, 0.5, 0.9, "smoke_timber", center=(rng.uniform(-1.5, 1.5), top + 0.1, 0.0)))  # smoke hole
            _door(m, b, 0.0, W / 2 + (0.4 if hall else 0.3), 1.4 if hall else 1.1, 2.3 if hall else 1.8)
            if hall:
                for x in (-1.4, 1.4):                                 # a carved porch on two posts
                    b.merge(cylinder(0.16, 0.16, 2.8, "knotwork", 8, "y", (x, 1.4, W / 2 + 1.8)))
                    b.merge(N.limb([(x, 2.8, W / 2 + 1.8), (x * 0.4, 3.2, W / 2 + 1.8)], [0.1, 0.08], "carved", 4))
                _roof(b, -1.8, W / 2 + 0.3, 1.8, W / 2 + 2.2, 2.8, 1.1, snow, rng, "sod", "knotwork", "z", 0.25, 0.15,
                      0.2)
                for x in (-3.5, 3.5):
                    b.merge(shield(0.45, (rng.pick(SHIELDS), "wool_natural")),
                            translate(x, 1.7, W / 2 + 0.45 + 0.02))
            else:
                b.merge(box(1.4, 0.04, 0.9, "fur_rug", center=(0.0, 0.02, W / 2 + 1.0)))
            for k in range(rng.randrange(1, 3)):                     # firewood against the gable
                b.merge(_woodpile(rng), translate(-L / 2 - 0.8, 0.0, -1.5 + k * 2.0))
        elif variant == "hut":
            w, d = rng.uniform(3.5, 4.5), rng.uniform(3.0, 3.6)
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.0, 1.0, "wattle", 1.2)
            H.floor_slab(b, -w / 2 - 0.1, -d / 2 - 0.1, w / 2 + 0.1, d / 2 + 0.1, 0.0, 0.25, "sod", "sod")
            _roof(b, -w / 2, -d / 2, w / 2, d / 2, 1.0, 1.6, snow, rng, ridge="z", rake=0.0)
            _door(m, b, 0.0, d / 2, 0.9, 0.95)
        elif variant == "storehouse":
            st = 1.1
            w, d = 3.2, 2.6
            for x in (-w / 2 + 0.2, w / 2 - 0.2):
                for z in (-d / 2 + 0.2, d / 2 - 0.2):
                    _stilt(b, x, z, st)
            H.floor_slab(b, -w / 2, -d / 2, w / 2, d / 2, st, st + 0.15, "planks")
            H.walls(b, -w / 2 + 0.1, -d / 2 + 0.1, w / 2 - 0.1, d / 2 - 0.1, st + 0.15, st + 2.0, "tarred", 1.0)
            _roof(b, -w / 2, -d / 2, w / 2, d / 2, st + 2.0, 1.4, snow, rng)
            _door(m, b, 0.0, d / 2 - 0.1, 0.8, 1.4, st + 0.15)
            _ladder(b, (0.0, 0.0, d / 2 + 0.9), (0.0, st + 0.15, d / 2 + 0.05))
        elif variant == "smithy":
            w, d, h = 5.0, 4.0, 2.4
            for x in (-w / 2, w / 2):
                for z in (-d / 2, d / 2):
                    b.merge(cylinder(0.13, 0.13, h, "tarred", 6, "y", (x, h / 2, z)))
            H.walls(b, -w / 2, -d / 2, w / 2, -d / 2 + 0.15, 0.0, h, "wattle", 1.2, "b")
            _roof(b, -w / 2, -d / 2, w / 2, d / 2, h, 1.5, snow, rng)
            hearth = Mesh()                                           # the forge: stone hearth, glowing bed, bellows
            hearth.merge(box(1.4, 0.8, 1.0, "moss_stone", center=(-1.4, 0.4, -0.9)))
            hearth.merge(box(1.0, 0.05, 0.7, "hearth", center=(-1.4, 0.82, -0.9)))
            hearth.merge(box(0.6, 0.15, 0.8, "leather", center=(-2.25, 0.7, -0.9)))
            hearth.merge(box(0.5, 1.6, 0.5, "stone", center=(-1.4, 1.6, -1.25)))
            b.merge(hearth)
            b.merge(_anvil(), translate(0.3, 0.0, 0.2))
            b.merge(S.lathe([(0.0, 0.0), (0.35, 0.0), (0.38, 0.5), (0.0, 0.5)], 10, "barrel"), translate(1.3, 0.0, -0.8))
            b.merge(cylinder(0.33, 0.33, 0.02, "water", 10, "y", (1.3, 0.48, -0.8)))
            for k in range(3):                                        # tongs and hammers hung on the back wall
                b.merge(box(0.05, 0.6, 0.03, "iron", center=(0.5 + k * 0.3, 1.5, -d / 2 + 0.2)))
            asm.add_socket(m, "light", (-1.4, 1.0, -0.9), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "boathouse":
            L, W, h = 14.0, 6.0, 2.2
            for x in (-L / 2, 0.0, L / 2):
                for z in (-W / 2, W / 2):
                    b.merge(cylinder(0.15, 0.15, h, "tarred", 6, "y", (x, h / 2, z)))
            H.walls(b, -L / 2, -W / 2, L / 2, W / 2, 0.0, h, "smoke_timber", 1.5, "fb")
            _roof(b, -L / 2, -W / 2, L / 2, W / 2, h, 2.8, snow, rng)
            for s in (-1, 1):
                _finials(b, s * (L / 2 + 0.3), h + 2.8, 0.0, "x", "dark_wood", 0.8)
            for k in range(5):                                        # rollers for the boat
                b.merge(cylinder(0.12, 0.12, 2.0, "logs", 6, "z", (-L / 2 + 1.5 + k * 2.6, 0.12, 0.0)))
            for k in range(rng.randrange(2, 5)):
                b.merge(_oar(), translate(-L / 2 + 2 + k * 0.4, 1.65, -W / 2 + 0.25))
        elif variant == "watchtower":
            h, w = rng.uniform(5.5, 7.0), 2.6
            for x in (-1, 1):
                for z in (-1, 1):
                    b.merge(N.limb([(x * w * 0.62, 0.0, z * w * 0.62), (x * w * 0.45, h + 1.2, z * w * 0.45)],
                                   [0.16, 0.13], "logs", 6))
            for y in (h * 0.35, h * 0.7):                             # cross braces
                for a in range(4):
                    b.merge(box(w * 1.1, 0.12, 0.12, "weathered",
                                center=(0.0, y, w * (0.62 - 0.17 * y / h))).transformed(rot_y(a * math.pi / 2)))
            H.floor_slab(b, -w / 2 - 0.2, -w / 2 - 0.2, w / 2 + 0.2, w / 2 + 0.2, h, h + 0.15, "planks")
            for a in range(4):                                        # a breastwork of sharpened stakes
                for k in range(7):
                    x = -w / 2 - 0.1 + (w + 0.2) * k / 6
                    b.merge(_stake(0.07, 1.1).transformed(rot_y(a * math.pi / 2), translate(x, h + 0.15, w / 2 + 0.15)))
            roof = S.lathe([(w * 0.95, 0.0), (0.05, 1.6)], 4, "sod", phase=math.pi / 4, caps=False)
            for x in (-1, 1):
                for z in (-1, 1):
                    b.merge(cylinder(0.06, 0.06, 1.8, "logs", 5, "y", (x * w * 0.42, h + 1.05, z * w * 0.42)))
            b.merge(roof, translate(0.0, h + 1.9, 0.0))
            if snow > 0:
                f = min(1.0, snow * rng.uniform(0.75, 1.0))
                b.merge(S.lathe([(w * 0.95 * f + 0.03, 0.0), (0.05, 1.6 * f + 0.03)], 4, "snow", phase=math.pi / 4,
                                caps=False), translate(0.0, h + 1.9 + 1.6 * (1 - f), 0.0))
            _ladder(b, (0.0, 0.0, w * 0.75 + 0.6), (0.0, h + 0.15, w / 2 + 0.25))
            b.merge(S.lathe([(0.0, 0.0), (0.08, 0.0), (0.12, 0.5), (0.0, 0.55)], 6, "bone"),
                    translate(0.8, h + 1.1, 0.0))                       # the warning horn
            asm.add_socket(m, "lookout", (0.0, h + 0.15, 0.0), (0.0, 1.0, 0.0), part="body", kind="stand")
        else:
            raise ValueError(variant)
    meta_size(m)
    _collide(m, b, 0.85)
    return m


def _stake(r, h, mat="logs"):
    s = cylinder(r, r, h * 0.85, mat, 6, "y", (0.0, h * 0.425, 0.0))
    s.merge(S.lathe([(r, 0.0), (0.0, h * 0.15)], 6, mat, caps=False), translate(0.0, h * 0.85, 0.0))
    return s


def _woodpile(rng, w=1.6, rows=3):
    m = Mesh()
    for j in range(rows):
        n = rows + 1 - j
        for k in range(n):
            z = (k - (n - 1) / 2) * 0.24
            m.merge(cylinder(0.11, 0.11, w, "logs", 6, "x", (0.0, 0.11 + j * 0.2, z)))
            for s in (-1, 1):
                m.merge(cylinder(0.105, 0.105, 0.01, "log_end", 6, "x", (s * w / 2, 0.11 + j * 0.2, z)))
    return m


def _oar(L=3.2):
    o = cylinder(0.03, 0.03, L, "oak", 5, "y")
    o.merge(box(0.14, 0.6, 0.02, "oak", center=(0.0, -L / 2 + 0.3, 0.0)))
    return o.transformed(rot_x(0.08))


def _anvil():
    a = Mesh()
    a.merge(cylinder(0.22, 0.25, 0.45, "logs", 8, "y", (0.0, 0.225, 0.0)))
    a.merge(box(0.22, 0.12, 0.2, "iron", center=(0.0, 0.51, 0.0)))
    a.merge(box(0.5, 0.12, 0.2, "iron", center=(0.0, 0.63, 0.0)))
    a.merge(S.lathe([(0.1, 0.0), (0.0, 0.25)], 6, "iron", caps=True).transformed(translate(0.25, 0.63, 0.0),
                                                                                 rot_z(-math.pi / 2)))
    return a


# --------------------------------------------------------------------------- walls

WALLS = ["palisade", "gate", "wattle_fence"]


def wall(variant="palisade", seed=0, length=0.0, snow=0.5):
    """Defences. palisade and wattle_fence run along +x from x = 0 for
    `length` metres (0: 6 m) with end_a / end_b sockets; the gate's two
    leaves swing open in "open", with snow along its lintel unless snow is 0."""
    rng = _rng("wall", variant, seed)
    m = _model(f"norse_{variant}_{seed}", "wall")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "palisade":
            L = length or 6.0
            n = max(2, round(L / 0.32))
            for k in range(n):
                x = L * (k + 0.5) / n
                h = rng.uniform(3.0, 3.5)
                b.merge(_stake(0.17, h), translate(x, -0.05, rng.uniform(-0.03, 0.03)))
            for y in (0.9, 2.3):                                      # the rails behind the stakes
                b.merge(box(L, 0.14, 0.12, "weathered", center=(L / 2, y, -0.25)))
            b.merge(box(L, 0.08, 0.6, "planks", center=(L / 2, 2.05, -0.55)))   # a walkway for the defenders
            for k in range(max(1, int(L / 2.5)) + 1):
                x = min(L - 0.1, 0.1 + k * 2.5)
                b.merge(cylinder(0.07, 0.07, 2.05, "logs", 5, "y", (x, 1.02, -0.75)))
            H.run_sockets(m, L)
            m.meta["length"] = L
        elif variant == "wattle_fence":
            L = length or 6.0
            n = max(1, round(L / 1.2))
            for k in range(n + 1):
                b.merge(cylinder(0.05, 0.05, 1.25, "bark", 5, "y", (L * k / n, 0.6, 0.0)))
            for j in range(6):                                        # woven withies, in and out of the stakes
                y = 0.2 + j * 0.15
                pts = [(L * t / (2 * n), y, 0.05 * (1 if (t + j) % 2 else -1)) for t in range(2 * n + 1)]
                b.merge(N.limb(pts, [0.03] * len(pts), "wattle", 4))
            H.run_sockets(m, L)
            m.meta["length"] = L
        elif variant == "gate":
            span, h = 3.6, 4.8
            for s in (-1, 1):                                         # gate towers of stacked logs
                x = s * (span / 2 + 0.8)
                for k in range(9):
                    y = 0.2 + k * 0.32
                    if k % 2:
                        for zz in (-0.65, 0.65):
                            b.merge(cylinder(0.16, 0.16, 1.7, "logs", 6, "x", (x, y, zz)))
                    else:
                        for xx in (-0.65, 0.65):
                            b.merge(cylinder(0.16, 0.16, 1.7, "logs", 6, "z", (x + xx, y, 0.0)))
                H.floor_slab(b, x - 0.95, -0.95, x + 0.95, 0.95, 3.0, 3.12, "planks")
                for k in range(5):
                    b.merge(_stake(0.07, 1.0), translate(x - 0.8 + 0.4 * k, 3.12, 0.85))
            b.merge(box(span + 3.2, 0.35, 0.4, "knotwork", center=(0.0, h - 0.6, 0.4)))     # the carved lintel
            for s in (-1, 1):
                b.merge(N.limb([(s * (span / 2 + 1.6), h - 0.6, 0.4), (s * (span / 2 + 2.0), h - 0.2, 0.4),
                                (s * (span / 2 + 2.1), h + 0.25, 0.6)], [0.14, 0.11, 0.06], "carved", 4))
                if snow > 0:
                    b.merge(box(span + 3.4, 0.08, 0.5, "snow", center=(0.0, h - 0.38, 0.4)))
                leaf = Mesh()
                hw = span / 2
                for k in range(6):
                    leaf.merge(box(hw / 6 - 0.02, 3.0, 0.1, "planks",
                                   center=(-s * (hw / 12 + k * hw / 6), 1.55, 0.0)))
                for y in (0.6, 2.4):
                    leaf.merge(box(hw, 0.14, 0.06, "iron", center=(-s * hw / 2, y, 0.08)))
                leaf.merge(box(0.1, 0.1, 0.06, "iron", center=(-s * (hw - 0.2), 1.5, 0.12)))     # the latch ring
                name = f"leaf_{'l' if s < 0 else 'r'}"
                m.add(name, leaf, offset=(s * hw, 0.0, 0.0), parent="body")
                H.joint(m, name, "y", 0.0, -s * 1.5)
            asm.add_socket(m, "door", (0.0, 0.0, 0.5), (0.0, 0.0, 1.0), part="body", kind="door")
            for s in (-1, 1):
                asm.add_socket(m, "end_a" if s < 0 else "end_b", (s * (span / 2 + 1.75), 0.0, 0.0),
                               (float(s), 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.3)
        else:
            raise ValueError(variant)
    meta_size(m)
    lo, hi = b.bounds()
    if variant == "gate":
        for s in (-1, 1):
            x = s * (span / 2 + 0.8)
            asm.box_collider(m, "body", (x - 0.95, 0.0, -0.95), (x + 0.95, 3.1, 0.95))
    else:
        asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), hi)
    return m


def wall_clips(variant, seed, **params):
    if variant == "gate":
        return asm.joint_clips(lambda: wall(variant, seed, **params), 8, 6, "open")
    return H.idle(lambda: wall(variant, seed, **params))


# --------------------------------------------------------------------------- props

PROPS = ["runestone", "carved_post", "fire_pit", "drying_rack", "weapon_rack", "shield_rack", "barrels", "loom",
         "anvil", "cauldron", "high_seat", "long_table", "bench", "banner", "well"]


def prop(variant="runestone", seed=0, snow=0.5):
    """Village life (see the module doc). A runestone wears a cap of snow unless snow is 0."""
    rng = _rng("prop", variant, seed)
    m = _model(f"norse_prop_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    collide = True
    with uv_density(1.0):
        if variant == "runestone":
            h = rng.uniform(1.8, 2.6)
            stone = N.rock(rng, 0.6, "rock", 1.0, 0.08, 0.0)
            lo, hi = stone.bounds()
            stone = stone.transformed(scale(0.9 / max(hi[0] - lo[0], 0.1), h / max(hi[1] - lo[1], 0.1),
                                            0.4 / max(hi[2] - lo[2], 0.1)))
            stone = recolour(stone, lambda c, ny, mm: "runestone" if abs(ny) < 0.6 and c[1] > 0.15 else mm)
            b.merge(N.seat(stone, 0.05))
            if snow > 0:
                b.merge(N.snowcap((0.0, 0.0), 0.35, h - 0.25, 0.1, 7))
        elif variant == "carved_post":
            h = rng.uniform(2.4, 3.2)
            b.merge(cylinder(0.22, 0.2, h, "knotwork", 8, "y", (0.0, h / 2, 0.0)))
            b.merge(sphere(0.26, "carved", 3, 8, (0.0, h + 0.1, 0.0), (1.0, 1.2, 1.4)))           # a carved head
            b.merge(N.limb([(0.0, h + 0.1, 0.25), (0.0, h + 0.05, 0.55)], [0.12, 0.06], "carved", 5))
            for s in (-1, 1):
                b.merge(sphere(0.04, "shield_red", 2, 4, (s * 0.12, h + 0.2, 0.3)))
        elif variant == "fire_pit":
            flame = Mesh()
            for k in range(10):
                a = TAU * k / 10
                b.merge(N.rock(rng, 0.16, "stone", 0.6, c=(math.cos(a) * 0.7, math.sin(a) * 0.7)))
            b.merge(cylinder(0.6, 0.6, 0.02, "ash", 10, "y", (0.0, 0.01, 0.0)))
            for k in range(4):
                b.merge(cylinder(0.07, 0.07, 0.9, "logs", 6, "x").transformed(translate(0.0, 0.1, 0.0),
                                                                                 rot_y(TAU * k / 8)))
            N.fire(flame, 0.05, 0.28)
            for s in (-1, 1):                                         # a spit
                b.merge(N.limb([(s * 0.9, 0.0, 0.0), (s * 0.9, 1.0, 0.0)], [0.04, 0.03], "dark_wood", 4))
            b.merge(cylinder(0.025, 0.025, 2.0, "iron", 4, "x", (0.0, 0.95, 0.0)))
            m.add("flame", flame, parent="body")
            H.joint(m, "flame", "y", 0.0, TAU, spin=TAU / 3)
            asm.add_socket(m, "light", (0.0, 0.5, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            collide = False
        elif variant == "drying_rack":
            L = rng.uniform(2.5, 3.5)
            for x in (-L / 2, L / 2):
                for s in (-1, 1):
                    b.merge(N.limb([(x, 0.0, s * 0.6), (x, 2.0, 0.0)], [0.05, 0.04], "weathered", 4))
            for y in (1.95, 1.4):
                b.merge(cylinder(0.04, 0.04, L + 0.3, "weathered", 5, "x", (0.0, y, 0.0)))
                for k in range(int(L / 0.25)):                        # stockfish hung in pairs
                    x = -L / 2 + 0.15 + k * 0.25
                    for s in (-1, 1):
                        fish = box(0.1, 0.55, 0.03, "fish_dried", center=(0.0, -0.28, 0.0)).transformed(rot_x(s * 0.25))
                        b.merge(fish, translate(x, y, 0.0))
        elif variant == "weapon_rack":
            for x in (-0.9, 0.9):
                b.merge(cylinder(0.05, 0.05, 1.6, "dark_wood", 5, "y", (x, 0.8, 0.0)))
            for y in (0.3, 1.5):
                b.merge(box(1.9, 0.08, 0.1, "dark_wood", center=(0.0, y, 0.0)))
            for k in range(rng.randrange(3, 6)):
                x = -0.7 + k * 0.35
                kind = rng.pick(["spear", "axe", "spear"])
                b.merge(cylinder(0.022, 0.022, 2.0, "oak", 4, "y", (x, 1.05, 0.08)))
                if kind == "spear":
                    b.merge(S.lathe([(0.04, 0.0), (0.0, 0.3)], 4, "iron"), translate(x, 2.05, 0.08))
                else:
                    fin(b, [(x, 1.85, 0.08), (x + 0.22, 1.95, 0.08), (x + 0.24, 1.7, 0.08), (x, 1.75, 0.08)], "iron")
        elif variant == "shield_rack":
            L = 2.6
            for x in (-L / 2, L / 2):
                b.merge(cylinder(0.06, 0.06, 1.3, "tarred", 5, "y", (x, 0.65, 0.0)))
            b.merge(box(L, 0.1, 0.12, "tarred", center=(0.0, 1.15, 0.0)))
            for k in range(4):
                x = -L / 2 + 0.38 + k * (L - 0.76) / 3
                cols = (rng.pick(SHIELDS), rng.pick(["wool_natural", "shield_yellow", "dark_wood"]))
                b.merge(shield(0.36, cols, rng.pick([2, 4, 6])), translate(x, 0.78, 0.1))
        elif variant == "barrels":
            for k in range(rng.randrange(2, 5)):
                x, z = (k % 2) * 0.8 - 0.4, (k // 2) * 0.8 - 0.4
                bar = S.lathe([(0.0, 0.0), (0.3, 0.0), (0.35, 0.45), (0.3, 0.9), (0.0, 0.9)], 10, "barrel")
                b.merge(bar, translate(x, 0.0, z))
                b.merge(torus(0.34, 0.015, "iron", 10, 3, 0.25), translate(x, 0.0, z))
                b.merge(torus(0.34, 0.015, "iron", 10, 3, 0.65), translate(x, 0.0, z))
            b.merge(box(0.8, 0.5, 0.5, "sacks", center=(1.0, 0.25, 0.2)))
        elif variant == "loom":
            w = 1.6
            for x in (-w / 2, w / 2):
                b.merge(N.limb([(x, 0.0, -0.35), (x, 2.0, 0.0)], [0.05, 0.05], "oak", 4))
            b.merge(cylinder(0.06, 0.06, w + 0.3, "oak", 6, "x", (0.0, 2.0, 0.0)))
            cloth = Mesh()
            fin(cloth, [(-w / 2 + 0.08, 0.6, -0.26), (w / 2 - 0.08, 0.6, -0.26), (w / 2 - 0.08, 1.95, -0.02),
                        (-w / 2 + 0.08, 1.95, -0.02)], "wool_check")
            b.merge(cloth)
            for k in range(7):                                        # loom weights hanging on the warp
                b.merge(torus(0.06, 0.025, "stone", 8, 3).transformed(translate(-w / 2 + 0.2 + k * 0.2, 0.45, -0.3),
                                                                      rot_x(math.pi / 2)))
            b.merge(box(0.5, 0.35, 0.4, "wattle", center=(1.2, 0.18, 0.3)))
            b.merge(sphere(0.15, rng.pick(["wool_red", "wool_blue", "wool_natural"]), 3, 6, (1.2, 0.45, 0.3)))
        elif variant == "anvil":
            b.merge(_anvil())
            b.merge(box(0.3, 0.04, 0.08, "iron", center=(0.05, 0.71, 0.05)))                   # a hammer
            b.merge(cylinder(0.02, 0.02, 0.35, "oak", 4, "x", (0.25, 0.71, 0.05)))
        elif variant == "cauldron":
            for k in range(3):                                        # a tripod
                a = TAU * k / 3
                b.merge(N.limb([(math.cos(a) * 0.8, 0.0, math.sin(a) * 0.8), (0.0, 1.7, 0.0)], [0.04, 0.03],
                               "dark_wood", 4))
            pot = S.lathe([(0.0, 0.35), (0.3, 0.4), (0.4, 0.6), (0.36, 0.85), (0.33, 0.88)], 12, "iron", caps=False)
            b.merge(pot)
            b.merge(cylinder(0.33, 0.33, 0.02, "slush", 12, "y", (0.0, 0.8, 0.0)))
            b.merge(N.limb([(0.0, 1.7, 0.0), (0.0, 0.88, 0.0)], [0.01, 0.01], "iron", 3))
            flame = Mesh()
            N.fire(flame, 0.05, 0.18)
            b.merge(flame)
        elif variant == "high_seat":
            b.merge(box(1.2, 0.5, 0.8, "dark_wood", center=(0.0, 0.25, 0.0)))
            b.merge(box(1.2, 0.08, 0.7, "fur", center=(0.0, 0.54, 0.05)))
            b.merge(box(1.2, 1.4, 0.12, "knotwork", center=(0.0, 1.2, -0.38)))
            for s in (-1, 1):
                b.merge(box(0.12, 0.35, 0.7, "dark_wood", center=(s * 0.6, 0.72, 0.0)))
                b.merge(N.limb([(s * 0.55, 1.6, -0.38), (s * 0.6, 2.05, -0.38), (s * 0.45, 2.3, -0.25)],
                               [0.1, 0.08, 0.04], "carved", 4))                            # the high-seat pillars
            b.merge(box(1.4, 0.04, 1.0, "fur_rug", center=(0.0, 0.02, 0.9)))
        elif variant == "long_table":
            L = rng.uniform(3.0, 4.5)
            b.merge(box(L, 0.08, 0.9, "planks", center=(0.0, 0.78, 0.0)))
            for x in (-L / 2 + 0.3, L / 2 - 0.3):
                b.merge(box(0.1, 0.74, 0.7, "dark_wood", center=(x, 0.37, 0.0)))
            for k in range(rng.randrange(3, 7)):
                x = rng.uniform(-L / 2 + 0.3, L / 2 - 0.3)
                z = rng.pick([-0.25, 0.25])
                if rng.random() < 0.5:
                    b.merge(S.lathe([(0.0, 0.0), (0.06, 0.0), (0.07, 0.18), (0.0, 0.18)], 6, "bone"),
                            translate(x, 0.82, z))                    # a drinking horn's cup
                else:
                    b.merge(cylinder(0.16, 0.13, 0.05, "oak", 8, "y", (x, 0.845, z)))
                    b.merge(sphere(0.07, rng.pick(["fish_dried", "berries", "bark"]), 2, 5, (x, 0.88, z)))
        elif variant == "bench":
            L = rng.uniform(1.8, 2.8)
            b.merge(box(L, 0.08, 0.35, "planks", center=(0.0, 0.45, 0.0)))
            for x in (-L / 2 + 0.2, L / 2 - 0.2):
                b.merge(box(0.08, 0.41, 0.3, "dark_wood", center=(x, 0.205, 0.0)))
            b.merge(box(L * 0.4, 0.04, 0.35, "fur", center=(rng.uniform(-L / 4, L / 4), 0.51, 0.0)))
        elif variant == "banner":
            h = rng.uniform(3.5, 4.5)
            b.merge(cylinder(0.05, 0.05, h, "dark_wood", 6, "y", (0.0, h / 2, 0.0)))
            b.merge(sphere(0.08, "bronze", 3, 6, (0.0, h + 0.05, 0.0)))
            cloth = Mesh()
            col = rng.pick(["wool_red", "wool_blue", "shield_yellow"])
            pts = [(0.0, 0.0, 0.0), (1.1, -0.05, 0.0), (0.9, -0.7, 0.0), (1.1, -1.4, 0.0), (0.0, -1.4, 0.0)]
            fin(cloth, [pts[0], pts[1], pts[2], pts[4]], col)
            fin(cloth, [pts[2], pts[3], pts[4]], col)
            fin(cloth, [(0.25, -0.35, 0.012), (0.7, -0.35, 0.012), (0.7, -0.95, 0.012), (0.25, -0.95, 0.012)],
                "knotwork")
            fin(cloth, [(0.25, -0.95, -0.012), (0.7, -0.95, -0.012), (0.7, -0.35, -0.012), (0.25, -0.35, -0.012)],
                "knotwork")
            cloth.merge(cylinder(0.025, 0.025, 1.2, "dark_wood", 4, "x", (0.55, 0.0, 0.0)))
            m.add("cloth", cloth, offset=(0.05, h - 0.15, 0.0), parent="body")
            H.joint(m, "cloth", "y", -0.35, 0.35)
            collide = False
        elif variant == "well":
            b.merge(S.lathe([(0.75, 0.0), (0.75, 0.75), (0.55, 0.75), (0.55, 0.05)], 10, "moss_stone", caps=False))
            b.merge(cylinder(0.55, 0.55, 0.02, "blue_ice", 10, "y", (0.0, 0.4, 0.0)))
            for s in (-1, 1):
                b.merge(cylinder(0.07, 0.07, 1.8, "tarred", 5, "y", (s * 0.75, 0.9, 0.0)))
            b.merge(cylinder(0.08, 0.08, 1.7, "logs", 6, "x", (0.0, 1.55, 0.0)))
            b.merge(cylinder(0.11, 0.11, 0.5, "rope", 6, "x", (0.0, 1.55, 0.0)))
            _roof(b, -1.0, -0.6, 1.0, 0.6, 1.85, 0.6, 0.6, rng, "sod", "tarred", "x", 0.2, 0.1, 0.12)
            b.merge(N.limb([(0.0, 1.5, 0.0), (0.0, 1.0, 0.0)], [0.01, 0.01], "rope", 3))
            b.merge(S.lathe([(0.0, 0.0), (0.12, 0.0), (0.14, 0.2), (0.0, 0.2)], 8, "barrel"), translate(0.0, 0.8, 0.0))
        else:
            raise ValueError(variant)
    meta_size(m)
    if collide:
        _collide(m, b)
    return m


def prop_clips(variant, seed, **params):
    if variant == "fire_pit":
        return asm.joint_clips(lambda: prop(variant, seed, **params), 6, 12, "burn")
    if variant == "banner":
        return asm.joint_clips(lambda: prop(variant, seed, **params), 8, 6, "wave")
    return H.idle(lambda: prop(variant, seed, **params))


# --------------------------------------------------------------------------- boats

BOATS = ["longship", "rowing_boat"]


def boat(variant="longship", seed=0):
    """A longship drawn up on log rollers, oars shipped and sail furled
    round its yard, or a small clinker rowing boat on the shingle. The
    bow points along +z."""
    rng = _rng("boat", variant, seed)
    m = _model(f"norse_boat_{variant}_{seed}", "vehicle")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "longship":
            L, B, D = rng.uniform(16.0, 20.0), 3.8, 1.4
            h = dict(L=L, B=B, D=D, draft=0.7, bow=0.4, bow_p=1.4, stern=0.4, stern_p=1.4, transom=0.0, full=2.0,
                     keel_rise=0.3, bulwark=0.0, sheer=1.2, sheer_aft=1.2, flare=0.0, space=False)
            hull, bw = sea_hull(h, dict(hull="tarred", bottom="tarred", boot="dark_wood", bulwark="tarred",
                                        rail="oak"))
            hull.merge(bw)
            for end in (-1, 1):                                       # curling stem and stern posts
                for k in range(5):
                    a = k / 4
                    hull.merge(box(0.18, 0.5, 0.2, "knotwork" if end > 0 else "dark_wood",
                                   center=(0.0, 1.1 + a * 1.4, end * (L / 2 + 0.1 + a * 0.55 - (a ** 2) * 0.45))))
            hull.merge(sphere(0.32, "carved", 3, 6, (0.0, 2.75, L / 2 + 0.3), (0.8, 1.0, 1.5)))   # the beast head
            for sx in (-1, 1):
                for k in range(12):
                    z = -L * 0.3 + L * 0.6 * k / 11
                    hull.merge(shield(0.4, (SHIELDS[(k + (sx > 0)) % 3], "wool_natural")).transformed(
                        translate(sx * (B / 2 + 0.05), 0.4, z), rot_y(sx * math.pi / 2)))
            hull.merge(cylinder(0.16, 0.1, 8.0, "oak", 6, "y", (0.0, 4.0, 0.4)))               # mast with furled sail
            hull.merge(cylinder(0.32, 0.32, 7.0, "sail_stripes", 8, "z", (0.0, 1.0, -1.5)))  # yard and sail lowered
            hull.merge(cylinder(0.08, 0.08, 7.6, "oak", 5, "z", (0.0, 1.35, -1.5)))
            for k in range(6):                                        # shipped oars along the thwarts
                hull.merge(cylinder(0.035, 0.035, L * 0.55, "oak", 4, "z", (-0.9 + k * 0.36, 0.15, -0.5)))
            lo, _ = hull.bounds()
            b.merge(hull, translate(0.0, -lo[1] + 0.22, 0.0))
            for k in range(5):
                z = -L * 0.38 + L * 0.76 * k / 4
                b.merge(cylinder(0.12, 0.12, 2.6, "logs", 6, "x", (0.0, 0.12, z)))
            for s in (-1, 1):                                         # props under the hull
                b.merge(N.limb([(s * 1.5, 0.0, 0.0), (s * 0.9, 1.0, 0.0)], [0.08, 0.07], "weathered", 4))
        elif variant == "rowing_boat":
            L, B, D = rng.uniform(4.0, 5.0), 1.5, 0.6
            h = dict(L=L, B=B, D=D, draft=0.3, bow=0.4, bow_p=1.5, stern=0.35, stern_p=1.6, transom=0.0, full=2.0,
                     keel_rise=0.2, bulwark=0.0, sheer=0.45, sheer_aft=0.4, flare=0.0, space=False)
            hull, bw = sea_hull(h, dict(hull=rng.pick(["tarred", "weathered"]), bottom="tarred", boot="dark_wood",
                                        bulwark="tarred", rail="oak"))
            hull.merge(bw)
            for z in (-L * 0.2, L * 0.15):
                hull.merge(box(B * 0.8, 0.05, 0.25, "planks", center=(0.0, -0.15, z)))
            hull.merge(_oar(2.6).transformed(translate(0.25, -0.1, 0.0), rot_x(math.pi / 2)))
            hull.merge(_oar(2.6).transformed(translate(-0.25, -0.1, 0.2), rot_x(math.pi / 2)))
            hull.merge(torus(0.25, 0.03, "rope", 8, 3, -0.25), translate(0.0, 0.0, -L * 0.35))
            lo, _ = hull.bounds()
            b.merge(hull.transformed(translate(0.0, -lo[1] - 0.05, 0.0), rot_z(0.12)))
        else:
            raise ValueError(variant)
    meta_size(m)
    _collide(m, b, 0.8)
    return m


# --------------------------------------------------------------------------- patches

PATCHES = ["village", "farmstead", "harbour"]


def _snowy(seed):
    return lambda i, j, x, z: ("frost/ground", "packed_snow" if scatter.noise(x, z, 14.0, seed) > 0.5 else "snow")


def _kit(asset, variant, seed, length=None):
    params = {} if length is None else {"length": length}
    return registry.build(f"norse/{asset}", variant, seed=seed, **params)


def patch(variant="village", seed=0, size=48.0, density=1.0):
    """A Norse settlement on the frost kit's ground tiles, size metres a side
    (8 m steps). village: a ring palisade with a gate, a great hall,
    longhouses and village life; farmstead: a longhouse, a storehouse and
    fences; harbour: a frozen fjord edge with a boathouse and a longship."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 3, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    extra, keep = [], []

    def put(model, x, z, turn, r):
        extra.append((model, (x, z), turn))
        keep.append((x, z, r))

    L = scatter.Layer
    tiles = _snowy(seed)
    if variant == "village":
        R = half - 3.0
        sides = 12
        for k in range(sides):                                        # the palisade ring, gate to +z
            a0, a1 = TAU * k / sides + math.pi / 2, TAU * (k + 1) / sides + math.pi / 2
            p0 = (math.cos(a0) * R, math.sin(a0) * R)
            p1 = (math.cos(a1) * R, math.sin(a1) * R)
            if k == 0:
                mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
                ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                extra.append((_kit("wall", "gate", seed), mid, -ang + math.pi))
                continue
            seg = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
            extra.append((_kit("wall", "palisade", seed + k, seg), p0, -ang))
        keep.append((0.0, 0.0, 0.0))
        put(_kit("building", "great_hall", seed), 0.0, -R * 0.25, 0.0, 10.0)
        for k, (x, z, t) in enumerate(((-R * 0.55, R * 0.3, math.pi / 2), (R * 0.55, R * 0.3, -math.pi / 2),
                                       (-R * 0.5, -R * 0.65, 0.3), (R * 0.5, -R * 0.65, -0.3))):
            if size >= 48 or k < 2:
                v = rng.pick(["longhouse", "longhouse", "storehouse", "smithy", "hut"]) if k > 1 else "longhouse"
                put(_kit("building", v, seed + k), x, z, t, 7.0 if k < 2 else 5.0)
        put(_kit("prop", "fire_pit", seed), 0.0, R * 0.35, 0.0, 1.5)
        put(_kit("prop", "well", seed), R * 0.2, R * 0.45, 0.0, 1.2)
        # keep the gate road clear
        paths = [([(0.0, R + 4.0), (0.0, R * 0.35)], 3.0)]
        layers = [L("norse/prop", {"barrels": 2, "drying_rack": 1, "weapon_rack": 1, "shield_rack": 1,
                                   "banner": 1, "runestone": 0.5, "carved_post": 0.5}, 4.0, 0.5 * dens, 0.0, 1.2, 3),
                  L("frost/snow", {"drift": 1, "mound": 2}, 6.0, 0.3 * dens, 0.0, 1.5, 3, turn=False)]
        ring = [(math.cos(TAU * k / 24) * (R - 1.5), math.sin(TAU * k / 24) * (R - 1.5)) for k in range(25)]
        paths.append((ring, 3.0))
        outer = [L("frost/tree", {"snowy_pine": 2, "snowy_spruce": 1}, 5.0, 0.5 * dens, 0.4, 0.7, 3, inset=0.5)]
        sc = scatter.scatter(layers, size, seed, keep + [(0.0, 0.0, 0.0)], paths, tiles,
                             f"norse_patch_{variant}_{seed}", LAYOUT, extra)
        # trees only outside the wall
        outside = scatter.plan(outer, size, seed + 1, [(0.0, 0.0, R + 2.0)])
        for k, it in enumerate(outside):
            mdl = registry.build(it["asset"], it["variant"], seed=it["seed"])
            asm.place(sc, mdl, (it["pos"][0], 0.05, it["pos"][1]), it["turn"], name=f"tree_{k}")
        return sc
    if variant == "farmstead":
        put(_kit("building", "longhouse", seed), 0.0, -half * 0.2, 0.0, 9.0)
        put(_kit("building", "storehouse", seed), half * 0.45, half * 0.25, -0.4, 3.0)
        put(_kit("prop", "barrels", seed), -half * 0.45, half * 0.2, 0.5, 1.5)
        for k, (x, z, t, ln) in enumerate(((-half + 3, half - 3, 0.0, half * 0.8), (-half + 3, half - 3, math.pi / 2,
                                                                                     half * 0.6))):
            extra.append((_kit("wall", "wattle_fence", seed + k, ln), (x, z), t))
        layers = [L("norse/prop", {"drying_rack": 1, "bench": 1, "loom": 0.5, "cauldron": 0.5}, 5.0, 0.4 * dens,
                    0.0, 1.2, 3),
                  L("frost/tree", {"frozen_birch": 1, "snowy_pine": 2}, 6.0, 0.4 * dens, 0.5, 0.7, 3, inset=1.0),
                  L("frost/snow", {"drift": 1, "mound": 1}, 7.0, 0.3 * dens, 0.0, 1.5, 3, turn=False)]
        return scatter.scatter(layers, size, seed, keep, (), tiles, f"norse_patch_{variant}_{seed}", LAYOUT, extra)
    if variant == "harbour":
        shore = 0.0                                                   # z > shore is the frozen fjord

        def fjord(i, j, x, z):
            return ("frost/ground", "frozen_lake" if z > shore + scatter.TILE / 2 else
                    ("packed_snow" if scatter.noise(x, z, 12.0, seed) > 0.5 else "snow"))
        put(_kit("building", "boathouse", seed), -half * 0.35, -half * 0.3, math.pi / 2, 8.0)
        put(_kit("boat", "longship", seed), half * 0.25, 4.0, 0.0, 10.0)
        put(_kit("boat", "rowing_boat", seed), -half * 0.1, 6.0, 0.6, 3.0)
        put(_kit("prop", "drying_rack", seed), half * 0.4, -half * 0.45, 0.0, 2.0)
        layers = [L("norse/prop", {"barrels": 2, "drying_rack": 1, "bench": 0.5}, 5.0, 0.5 * dens, 0.0, 1.2, 3),
                  L("frost/camp", {"ice_hole": 1}, 8.0, 0.4 * dens, 0.0, 1.5, 3),
                  L("frost/ice", {"ice_boulder": 1}, 9.0, 0.2 * dens, 0.0, 1.2, 2)]
        sc = scatter.scatter([la for la in layers if la.asset != "frost/camp"], size, seed,
                             keep + [(0.0, half, half)], (), fjord, f"norse_patch_{variant}_{seed}", LAYOUT, extra)
        holes = scatter.plan([layers[1]], size, seed + 2, keep + [(0.0, -half, half + scatter.TILE / 2)])
        for k, it in enumerate(holes):
            asm.place(sc, registry.build(it["asset"], it["variant"], seed=it["seed"]),
                      (it["pos"][0], 0.05, it["pos"][1]), it["turn"], name=f"hole_{k}")
        return sc
    raise ValueError(variant)


_LEN = {"length": Param(0.0, 0.0, 40.0, "palisade or fence length in metres (0: 6 m)")}
_SNOW = Param(0.5, 0.0, 1.0, "how much snow has settled on it (0: none)")
register("norse", "building", building, BUILDINGS, ("norse", "building", "frost", "medieval"), LAYOUT,
         doc="longhouse, great hall, pit hut, storehouse on stilts, smithy, boathouse and watchtower",
         params={"snow": Param(0.5, 0.0, 1.0, "how much snow lies on the roofs")})
register("norse", "wall", wall, WALLS, ("norse", "wall", "frost"), LAYOUT, clips=wall_clips,
         params=dict(_LEN, snow=_SNOW),
         doc="a palisade of sharpened stakes, a gate with log towers, a wattle fence")
register("norse", "prop", prop, PROPS, ("norse", "prop", "frost"), LAYOUT, clips=prop_clips, params={"snow": _SNOW},
         doc="runestone, carved post, fire pit, drying rack, weapon and shield racks, barrels, loom, anvil, "
             "cauldron, high seat, long table, bench, banner, well")
register("norse", "boat", boat, BOATS, ("norse", "boat", "vehicle"), LAYOUT,
         doc="a longship on log rollers and a small rowing boat, drawn up on the shore")
register("norse", "patch", patch, PATCHES, ("norse", "scatter", "frost"), LAYOUT,
         doc="a palisaded village, a farmstead and a frozen-fjord harbour on the frost kit's ground",
         params={"size": Param(48.0, 24.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer items than usual")})
