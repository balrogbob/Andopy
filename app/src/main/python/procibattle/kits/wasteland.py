"""The wasteland kit: what is left after the end of the world. Rusted car
wrecks (the city cars, stripped, sunk and crumpled), scrap shacks, lean-tos,
watchtowers, scrap walls and gates, a bunker, a ruined block and a water
tower; barricades of tyres, sandbags, stakes, concrete, drums and barbed
wire; props such as radiation barrels, scrap and tyre piles, a burning
barrel, a generator and a wind turbine that turn, warning signs, a fuel
pump, a shopping cart, a mattress and a scavenger's cart; dead and mutated
plants; mutated animals on beast rigs; ground tiles; and patches: a
scrapyard, a walled settlement, a ruined town, a highway of wrecks and a
radiation zone. Everything but the animals is on the "salvage" atlas, which
the steampunk kit shares.
"""

import math

from .. import assembly as asm
from .. import beast, registry, scatter
from ..mesh import Mesh, box, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import fin, floor, meta_size

LAYOUT = "salvage"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("wasteland", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _post(m, x, z, y1, r=0.06, mat="rust", y0=-0.05, sides=6):
    m.merge(N.limb([(x, y0, z), (x, y1, z)], [r, r * 0.9], mat, sides))


def _hash(p, seed):
    h = math.sin(round(p[0], 3) * 12.9898 + round(p[1], 3) * 78.233 + round(p[2], 3) * 37.719 + seed * 0.618) * 43758.5
    return h - math.floor(h)


def _remap(mesh, table, default=None, drop=None):
    """A copy of mesh with its materials renamed by table (default for the rest)."""
    out = Mesh()
    for t in mesh.tris:
        mat = t[6]
        if drop and drop(t):
            continue
        out.tris.append(t[:6] + (table.get(mat, default or mat),))
    return out


def _warp(mesh, fn):
    out = Mesh()
    for t in mesh.tris:
        out.tris.append((fn(t[0]), fn(t[1]), fn(t[2])) + t[3:])
    return out


def _tyre(r=0.36, w=0.24):
    return cylinder(r, r, w, "tyre", 10, "y", (0.0, 0.0, 0.0), cap_mats=("rubber", "rubber"))


def _drum(mat="drum", r=0.29, h=0.88):
    d = cylinder(r, r, h, mat, 10, "y", (0.0, h / 2, 0.0), cap_mats=("rust", "rust"))
    for y in (h * 0.33, h * 0.66):
        d.merge(cylinder(r + 0.012, r + 0.012, 0.03, "rust", 10, "y", (0.0, y, 0.0)))
    return d


def _ladder(m, x, z, y0, y1, w=0.45, mat="rust", axis="x"):
    for s in (-1, 1):
        a = (x + s * w / 2, y0, z) if axis == "x" else (x, y0, z + s * w / 2)
        b = (a[0], y1, a[2])
        m.merge(N.limb([a, b], [0.025, 0.025], mat, 4))
    k = int((y1 - y0) / 0.3)
    for i in range(1, k + 1):
        y = y0 + i * 0.3
        m.merge(box(w, 0.03, 0.03, mat, center=(x, y, z)) if axis == "x" else box(0.03, 0.03, w, mat, center=(x, y, z)))


def _spikes(m, x0, x1, y, z, rng, mat="rebar", step=0.3, h=0.35):
    x = x0
    while x <= x1:
        lean = rng.uniform(-0.15, 0.15)
        m.merge(N.limb([(x, y - 0.1, z), (x + lean * h, y + h * rng.uniform(0.6, 1.2), z)], [0.02, 0.004], mat, 4))
        x += step * rng.uniform(0.7, 1.3)


# --------------------------------------------------------------------------- wrecks

WRECKS = ["sedan", "hatchback", "pickup", "van", "bus", "school_bus", "truck"]
_PAINT = {"car_red": "wreck_red", "car_blue": "wreck_blue", "car_green": "wreck_green", "car_white": "wreck_cream",
          "car_yellow": "wreck_cream", "car_silver": "wreck_blue", "car_black": "rust_flake",
          "white_paint": "wreck_cream", "livery": "wreck_cream", "shop_sign": "rust", "billboard": "rust",
          "door": "rust", "garage_door": "rust", "plastic_grey": "rubber", "lamp_white": "glass", "lamp_red": "glass",
          "lamp_blue": "glass"}


def wreck(variant="sedan", seed=0):
    """A city car long abandoned: faded and rusted, crumpled, its glass
    smashed, wheels gone so it sits down on the missing corners."""
    rng = _rng("wreck", variant, seed)
    car = registry.build("city/car", variant, seed)
    r = car.meta.get("wheel_radius", 0.34)
    gone = {w for w in car.meta["wheels"] if rng.random() < 0.55}
    keep = [p for p in car.parts if p not in gone]
    for w in gone:
        del car.parts[w]
    whole = Mesh()
    for name in keep:
        whole.merge(car.parts[name].mesh, car.world_matrix(name))
    lo, hi = whole.bounds()
    drops = {}
    for w in car.meta["wheels"]:
        left, front = w.endswith("l") if False else w[-1] == "l", w[-2] == "f"
        drops[(left, front)] = r * 0.85 if w in gone else 0.0

    def sink(p):
        u = (p[0] - lo[0]) / max(1e-6, hi[0] - lo[0])          # 1 at +x (left)
        v = (p[2] - lo[2]) / max(1e-6, hi[2] - lo[2])          # 1 at +z (front)
        d = (drops[(False, False)] * (1 - u) * (1 - v) + drops[(True, False)] * u * (1 - v)
             + drops[(False, True)] * (1 - u) * v + drops[(True, True)] * u * v)
        dent = (_hash(p, seed) - 0.5) * 0.08 * min(1.0, p[1] / max(0.5, hi[1]))
        return (p[0] + dent * 0.5, p[1] - d + dent, p[2])

    body = _warp(_remap(whole, _PAINT), sink)
    with uv_density(1.0):
        for _ in range(rng.randrange(1, 4)):                           # a door or panel lying by it
            x = rng.choice((-1, 1)) * (hi[0] + rng.uniform(0.3, 1.0))
            z = rng.uniform(lo[2], hi[2])
            panel = box(1.0, 0.04, 0.8, rng.pick(["rust_flake", "wreck_cream", "rust"]), center=(0.0, 0.0, 0.0))
            body.merge(panel.transformed(translate(x, 0.04, z), rot_y(rng.uniform(0, TAU)), rot_z(rng.uniform(-0.1, 0.1))))
        for w in gone:                                                 # a bare tyre off the rim
            if rng.random() < 0.4:
                body.merge(_tyre(r, 0.22).transformed(translate(hi[0] + rng.uniform(0.5, 1.5), 0.11,
                                                                rng.uniform(lo[2], hi[2]))))
    body = floor(body, 0.0)
    m = _model(f"wasteland_{variant}_wreck_{seed}", "prop", wreck=variant)
    m.add("body", body)
    blo, bhi = body.bounds()
    asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), (hi[0], bhi[1] * 0.9, hi[2]))
    asm.add_socket(m, "loot", (hi[0] * 0.5, bhi[1] * 0.5, 0.0), (1.0, 0.0, 0.0), part="body", kind="loot")
    meta_size(m)
    return m


# --------------------------------------------------------------------------- structures

STRUCTURES = ["scrap_shack", "lean_to", "watchtower", "scrap_wall", "gate", "bunker", "ruined_block", "water_tower"]


def _sheets(m, rng, x0, x1, y0, y1, z, mats=("scrap_panel", "corrugated_rust", "shack_boards", "wreck_blue",
                                                "wreck_red", "rust_flake"), width=(0.8, 1.4), ragged=0.5):
    """A run of upright scrap sheets of mixed stuff and height, seen from both sides."""
    x = x0
    while x < x1 - 0.05:
        w = min(x1 - x, rng.uniform(*width))
        top = y1 - rng.uniform(0.0, ragged)
        H.sheet((x, z + rng.uniform(-0.03, 0.03)), (x + w, z + rng.uniform(-0.03, 0.03)), y0, top, rng.pick(list(mats)),
                1.0, m)
        x += w - 0.05


def structure(variant="scrap_shack", seed=0, length=0.0):
    """Wasteland buildings. length: a scrap wall's run in metres (0: 6 m);
    the gate is 4 m wide and runs on from a wall's end."""
    rng = _rng("structure", variant, seed)
    m = _model(f"wasteland_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "scrap_shack":
            w, d, h = rng.uniform(3.6, 4.6), rng.uniform(3.0, 3.6), 2.4
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.0, h, "scrap_panel", 1.0, "fb")
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.0, h, "corrugated_rust", 1.0, "lr")
            H.shed_roof(b, -w / 2, -d / 2, w / 2, d / 2, h, 0.5, "corrugated_rust", "scrap_panel", overhang=0.35,
                        thick=0.06, trim="rust", under="shack_boards")
            H.door(b, (-0.7, 0.0, d / 2), (0.0, 1.0), 0.9, 1.9, "shack_boards", "rust", 0.06)
            H.window(b, (0.9, 1.45, d / 2), (0.0, 1.0), 0.7, 0.5, "broken_glass", "rust", sill=False)
            b.merge(cylinder(0.09, 0.09, 1.2, "galvanised", 8, "y", (w / 2 - 0.4, h + 0.9, -0.6)))
            for i in range(3):                                            # tyres holding the roof down
                b.merge(_tyre(0.3, 0.2).transformed(translate(-w / 2 + 0.8 + i * 1.2, h + 0.42 - (i % 2) * 0.05, 0.1)))
            for i in range(4):                                            # sandbags along the side
                b.merge(sphere(0.3, "sandbag", 3, 7, (w / 2 + 0.25, 0.14 + (i // 3) * 0.24, -d / 2 + 0.4 + (i % 3) * 0.55),
                               (0.8, 0.42, 1.0)))
            fin(b, [(-w / 2 - 0.02, 0.4, -0.8), (-w / 2 - 0.02, 0.4, 0.6), (-w / 2 - 0.02, 1.9, 0.7),
                    (-w / 2 - 0.02, 1.9, -0.9)], "patched_tarp")
            asm.add_socket(m, "door", (-0.7, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
        elif variant == "lean_to":
            w, h = 3.4, 2.6
            _sheets(b, rng, -w / 2, w / 2, 0.0, h, -1.2, ragged=0.2)
            for x in (-w / 2 + 0.1, w / 2 - 0.1):
                _post(b, x, 1.2, 1.9, 0.05, "dead_wood")
            roof = box(w + 0.4, 0.04, 2.8, "patched_tarp").transformed(rot_x(math.atan2(h - 1.9, 2.4)))
            b.merge(roof.transformed(translate(0.0, (h + 1.9) / 2 + 0.03, 0.0)))
            b.merge(box(0.6, 0.6, 0.6, "crate", center=(-1.0, 0.3, -0.7)))
            b.merge(box(1.8, 0.16, 0.9, "tattered_cloth", center=(0.5, 0.08, -0.5)))          # a bedroll
            b.merge(_drum("rust").transformed(translate(1.4, 0.0, 0.8)))
            asm.add_socket(m, "shelter", (0.5, 0.16, -0.5), (0.0, 1.0, 0.0), part="body", kind="seat")
        elif variant == "watchtower":
            top = rng.uniform(4.2, 5.0)
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.5, -0.04, sz * 1.5), (sx * 1.15, top, sz * 1.15)], [0.08, 0.07], "rust", 6))
                for k in range(2):                                         # cross bracing
                    y0, y1 = top * k / 2, top * (k + 1) / 2
                    f0, f1 = 1.5 - 0.35 * y0 / top, 1.5 - 0.35 * y1 / top
                    b.merge(N.limb([(sx * f0, y0 + 0.1, -f0), (sx * f1, y1 - 0.1, f1)], [0.03, 0.03], "rebar", 4))
                    b.merge(N.limb([(-f0, y0 + 0.1, sx * f0), (f1, y1 - 0.1, sx * f1)], [0.03, 0.03], "rebar", 4))
            b.merge(box(3.0, 0.12, 3.0, "planks", center=(0.0, top + 0.06, 0.0)))
            y = top + 0.12
            for (a, c) in (((-1.5, 1.5), (1.5, 1.5)), ((1.5, 1.5), (1.5, -1.5)), ((-1.5, -1.5), (-1.5, 1.5)),
                           ((1.5, -1.5), (0.2, -1.5))):
                H.sheet(a, c, y, y + 1.05, rng.pick(["scrap_panel", "corrugated_rust", "shack_boards"]), 1.0, b)
            for sx in (-1, 1):
                for sz in (-1, 1):
                    _post(b, sx * 1.45, sz * 1.45, y + 2.3, 0.04, "rust", y)
            roof = box(3.4, 0.05, 3.4, "corrugated_rust").transformed(rot_z(0.12))
            b.merge(roof.transformed(translate(0.0, y + 2.35, 0.0)))
            _ladder(b, -0.65, -1.6, 0.0, y + 0.9, 0.5)
            b.merge(box(0.6, 0.4, 0.3, "lamp_amber", center=(1.2, y + 1.3, 1.55)))       # a lamp
            asm.add_socket(m, "lookout", (0.0, y, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.add_socket(m, "ladder", (-0.65, 0.0, -1.9), (0.0, 0.0, -1.0), part="body", kind="path")
            asm.add_socket(m, "light", (1.2, y + 1.3, 1.8), (0.0, 0.0, 1.0), part="body", kind="light")
            m.meta.update(top=y, walkable=True)
        elif variant == "scrap_wall":
            L = length or 6.0
            n = max(1, round(L / 2.0))
            for i in range(n + 1):
                _post(b, L * i / n, 0.0, 2.7, 0.07, "rust")
            _sheets(b, rng, 0.0, L, 0.0, rng.uniform(2.2, 2.5), 0.08)
            _spikes(b, 0.1, L - 0.1, 2.2, 0.08, rng)
            for i in range(n):                                            # a rail behind, at the back
                b.merge(box(L / n, 0.08, 0.08, "rust", center=(L * (i + 0.5) / n, 1.6, -0.03)))
            H.run_sockets(m, L)
            m.meta["length"] = L
            asm.box_collider(m, "body", (0.0, 0.0, -0.1), (L, 2.3, 0.15))
        elif variant == "gate":
            L = 4.0
            for x in (0.1, L - 0.1):
                b.merge(box(0.3, 3.2, 0.3, "rust_flake", center=(x, 1.6, 0.0)))
                b.merge(box(0.4, 0.1, 0.4, "rust", center=(x, 3.25, 0.0)))
            b.merge(box(L, 0.25, 0.25, "girder", center=(L / 2, 3.1, 0.0)))
            b.merge(box(L * 0.7, 0.5, 0.04, "scrawled_sign", center=(L / 2, 3.55, 0.0)))
            for name, hinge, s in (("leaf_l", 0.28, 1), ("leaf_r", L - 0.28, -1)):
                leaf = Mesh()
                lw = L / 2 - 0.3
                H.sheet((0.0, 0.0), (s * lw, 0.0), 0.15, 2.6, rng.pick(["scrap_panel", "corrugated_rust"]), 1.0, leaf)
                for yy in (0.5, 1.6, 2.4):
                    leaf.merge(box(lw, 0.1, 0.1, "rust", center=(s * lw / 2, yy, 0.06)))
                leaf.merge(N.limb([(0.0, 0.5, 0.06), (s * lw, 2.4, 0.06)], [0.04, 0.04], "rust", 4))
                _spikes(leaf, min(0.0, s * lw) + 0.1, max(0.0, s * lw) - 0.1, 2.6, 0.0, rng)
                m.add(name, leaf, offset=(hinge, 0.0, 0.0), parent="body")
                H.joint(m, name, "y", *((0.0, 1.3) if s < 0 else (-1.3, 0.0)))
            H.run_sockets(m, L)
            asm.add_socket(m, "door", (L / 2, 0.0, 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["length"] = L
        elif variant == "bunker":
            b.merge(sphere(1.0, "dirt", 4, 12, (0.0, 0.0, -1.2), (4.2, 2.3, 3.4), hemisphere=True))
            b.merge(box(3.4, 2.7, 0.8, "concrete", center=(0.0, 1.35, 1.9)))
            for s in (-1, 1):                                              # wing walls angled out
                wing = box(2.0, 1.6, 0.4, "concrete", center=(0.0, 0.8, 0.0), top=(1.0, 1.0))
                b.merge(wing.transformed(translate(s * 2.3, 0.0, 2.6), rot_y(s * 0.5)))
                for i in range(5):
                    b.merge(sphere(0.3, "sandbag", 3, 7, (s * (2.1 + (i % 2) * 0.1), 1.75 + (i // 3) * 0.2,
                                                         2.1 + (i % 3) * 0.55), (0.8, 0.4, 1.0)))
            H.door(b, (0.0, 0.0, 2.3), (0.0, 1.0), 1.5, 2.0, "bunker_door", "concrete", 0.12)
            for x, z in ((-1.4, -1.8), (1.2, -2.6)):
                b.merge(cylinder(0.14, 0.14, 1.2, "galvanised", 8, "y", (x, 2.0, z)))
                b.merge(cylinder(0.24, 0.0, 0.2, "rust", 8, "y", (x, 2.7, z)))
            b.merge(box(2.0, 0.08, 0.6, "hazard", center=(0.0, 2.74, 2.3)))
            asm.add_socket(m, "door", (0.0, 0.0, 2.5), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-3.4, 0.0, -4.0), (3.4, 2.2, 2.3))
        elif variant == "ruined_block":
            S_, fl = 8.0, 3.0
            half = S_ / 2
            walls = [((-half, half), (half, half), "f"), ((half, half), (half, -half), "r"),
                     ((half, -half), (-half, -half), "b"), ((-half, -half), (-half, half), "l")]
            for a, c, side in walls:
                seg = 1.0
                n = int(S_ / seg)
                for i in range(n):
                    t0, t1 = i / n, (i + 1) / n
                    p0 = (a[0] + (c[0] - a[0]) * t0, a[1] + (c[1] - a[1]) * t0)
                    p1 = (a[0] + (c[0] - a[0]) * t1, a[1] + (c[1] - a[1]) * t1)
                    top = fl * 2 * rng.uniform(0.35, 1.0) if rng.random() < 0.7 else fl * rng.uniform(0.3, 0.9)
                    door = side == "f" and i in (3, 4)
                    mat = "brick" if side in "fr" else "plaster"
                    for y0, y1 in ((0.0, 1.0), (2.3, fl + 1.0), (fl + 2.3, fl * 2)):
                        if door and y0 == 0.0:
                            continue
                        if i % 3 == 1 and y0 == 2.3 - 2.3 + 0.0 and False:
                            continue
                        y1 = min(y1, top)
                        if y1 > y0 + 0.1:
                            H.sheet(p0, p1, y0, y1, mat, 1.0, b)
                    if (i % 3 != 1 or side == "b") and top > 1.0:          # wall between the windows
                        for y0, y1 in ((1.0, 2.3), (fl + 1.0, fl + 2.3)):
                            if door and y0 == 1.0:
                                continue
                            y1 = min(y1, top)
                            if y1 > y0 + 0.1:
                                H.sheet(p0, p1, y0, y1, mat, 1.0, b)
            for x in (-half, 0.0, half):                                    # columns, rebar out of the broken ones
                for z in (-half, half):
                    h = fl * 2 if rng.random() < 0.5 else fl * rng.uniform(1.1, 1.8)
                    b.merge(box(0.4, h, 0.4, "concrete", center=(x, h / 2, z)))
                    if h < fl * 2:
                        for k in range(3):
                            b.merge(N.limb([(x + rng.uniform(-0.12, 0.12), h - 0.1, z + rng.uniform(-0.12, 0.12)),
                                            (x + rng.uniform(-0.3, 0.3), h + rng.uniform(0.3, 0.7),
                                             z + rng.uniform(-0.3, 0.3))], [0.015, 0.012], "rebar", 4))
            gone = {(i, j) for i in range(4) for j in range(4) if rng.random() < 0.3 and (i, j) != (0, 0)}
            for i in range(4):                                             # the upper floor, holed
                for j in range(4):
                    if (i, j) in gone or (i == 3 and j in (1, 2)):
                        continue
                    b.merge(box(2.0, 0.22, 2.0, "concrete", center=(-half + 1 + i * 2, fl - 0.11, -half + 1 + j * 2)))
            for k in range(12):                                            # stairs up the right-hand side
                b.merge(box(1.1, 0.25, 0.4, "concrete", center=(half - 0.7, 0.125 + k * 0.25, half - 0.6 - k * 0.42)))
            for _ in range(rng.randrange(4, 8)):                           # rubble heaps
                c = (rng.uniform(-half + 1, half - 2), rng.uniform(-half + 1, half - 1))
                b.merge(N.rock(rng, rng.uniform(0.4, 0.9), "rubble", 0.45, c=c))
            asm.add_socket(m, "door", (0.0, 0.0, half + 0.2), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "upstairs", (-half + 1.0, fl, -half + 1.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta.update(floors=[0.0, fl], walkable=True)
        elif variant == "water_tower":
            top = rng.uniform(5.0, 6.0)
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.4, -0.04, sz * 1.4), (sx * 1.1, top, sz * 1.1)], [0.1, 0.09], "rust", 6))
                b.merge(N.limb([(sx * 1.3, top * 0.45, -1.3), (sx * 1.3, top * 0.45, 1.3)], [0.03] * 2, "rebar", 4))
                b.merge(N.limb([(-1.3, top * 0.45, sx * 1.3), (1.3, top * 0.45, sx * 1.3)], [0.03] * 2, "rebar", 4))
            b.merge(cylinder(1.6, 1.6, 2.4, "rust_flake", 14, "y", (0.0, top + 1.2, 0.0), cap_mats=("rust", "rust")))
            for y in (top + 0.4, top + 2.0):
                b.merge(cylinder(1.63, 1.63, 0.06, "rust", 14, "y", (0.0, y, 0.0)))
            b.merge(cylinder(1.75, 0.15, 0.8, "corrugated_rust", 14, "y", (0.0, top + 2.8, 0.0)))
            b.merge(N.limb([(0.4, top, 0.3), (0.4, 1.0, 0.3), (0.4, 0.8, 0.8)], [0.06] * 3, "galvanised", 6))
            _ladder(b, 0.0, -1.7, 0.0, top + 2.4, 0.45)
            b.merge(_drum("rust").transformed(translate(0.6, 0.0, 1.0)))
            asm.add_socket(m, "tap", (0.4, 0.75, 0.9), (0.0, -1.0, 0.0), part="body", kind="use")
            asm.box_collider(m, "body", (-1.5, 0.0, -1.5), (1.5, top + 3.2, 1.5))
        else:
            raise ValueError(variant)
    meta_size(m)
    return m


def structure_clips(variant, seed=0, **params):
    build = lambda: structure(variant, seed, **params)  # noqa: E731
    if variant == "gate":
        return asm.joint_clips(build, 8, 4, "open")
    return H.idle(build)


# --------------------------------------------------------------------------- barricades

BARRICADES = ["tyre_wall", "sandbags", "spike_barrier", "jersey_barrier", "drum_line", "barbed_fence"]


def barricade(variant="tyre_wall", seed=0, length=4.0):
    """Barricades that run along +x for `length` metres, with end_a and end_b
    sockets so runs chain."""
    rng = _rng("barricade", variant, seed)
    L = max(1.0, length)
    m = _model(f"wasteland_{variant}_{seed}", "prop", length=L)
    b = Mesh()
    m.add("body", b)
    height = 1.0
    with uv_density(1.0):
        if variant == "tyre_wall":
            n = max(1, int(L / 0.74))
            for i in range(n):
                for k in range(rng.randrange(2, 5)):
                    x = (i + 0.5) * L / n + rng.uniform(-0.05, 0.05)
                    b.merge(_tyre().transformed(translate(x, 0.12 + k * 0.24, rng.uniform(-0.05, 0.05))))
                    height = max(height, 0.24 * (k + 1))
        elif variant == "sandbags":
            for row in range(3):
                n = max(1, int(L / 0.62))
                for i in range(n - (row % 2)):
                    x = (i + 0.5 + (row % 2) * 0.5) * L / n
                    b.merge(sphere(0.34, "sandbag", 3, 7, (x, 0.13 + row * 0.24, rng.uniform(-0.03, 0.03)),
                                   (0.95, 0.42, 0.62)))
            height = 0.85
        elif variant == "spike_barrier":
            n = max(1, round(L / 2.0))
            for i in range(n):
                x0 = i * L / n
                b.merge(N.limb([(x0 + 0.05, 0.55, 0.0), (x0 + L / n - 0.05, 0.55, 0.0)], [0.09, 0.09], "dead_wood", 6))
                for k in range(3):
                    x = x0 + (k + 0.5) * L / n / 3
                    for a in (0.8, -0.8):
                        dz, dy = math.sin(a), math.cos(a)
                        b.merge(N.limb([(x, 0.55 - dy * 0.75, -dz * 0.75), (x, 0.55 + dy * 0.75, dz * 0.75)],
                                       [0.06, 0.01], "dead_wood", 5))
            height = 1.1
        elif variant == "jersey_barrier":
            n = max(1, round(L / 2.0))
            for i in range(n):
                x = (i + 0.5) * L / n
                seg = Mesh()
                seg.merge(box(L / n - 0.04, 0.3, 0.62, "concrete", center=(0.0, 0.15, 0.0)))
                seg.merge(box(L / n - 0.04, 0.55, 0.5, "concrete", center=(0.0, 0.575, 0.0), top=(1.0, 0.4)))
                if rng.random() < 0.5:
                    seg.merge(box(L / n * 0.5, 0.25, 0.01, "hazard", center=(0.0, 0.18, 0.315)))
                b.merge(seg.transformed(translate(x, 0.0, rng.uniform(-0.06, 0.06)), rot_y(rng.uniform(-0.05, 0.05))))
            height = 0.85
        elif variant == "drum_line":
            n = max(1, int(L / 0.66))
            for i in range(n):
                x = (i + 0.5) * L / n
                mat = rng.pick(["drum", "rust", "drum", "rad_barrel"])
                if rng.random() < 0.15:
                    b.merge(cylinder(0.29, 0.29, 0.88, mat, 10, "z", (x, 0.29, 0.5), cap_mats=("rust", "rust")))
                else:
                    b.merge(_drum(mat).transformed(translate(x, 0.0, rng.uniform(-0.05, 0.05))))
            height = 0.9
        elif variant == "barbed_fence":
            n = max(1, round(L / 2.5))
            for i in range(n + 1):
                x = L * i / n
                b.merge(N.limb([(x, -0.04, 0.0), (x + rng.uniform(-0.05, 0.05), 1.5, 0.0)], [0.05, 0.04], "dead_wood", 5))
            H.sheet((0.0, 0.0), (L, 0.0), 0.1, 1.5, "barbed_wire", 1.0, b)
            coil = [(L * t / 40, 1.6 + 0.15 * math.sin(t * 2.3), 0.15 * math.cos(t * 2.3)) for t in range(41)]
            b.merge(N.limb(coil, [0.01] * len(coil), "barbed_wire", 3))
            height = 1.75
        else:
            raise ValueError(variant)
    H.run_sockets(m, L)
    asm.box_collider(m, "body", (0.0, 0.0, -0.3), (L, height, 0.3))
    meta_size(m)
    return m


# --------------------------------------------------------------------------- props

PROPS = ["rad_barrel", "scrap_pile", "tyre_pile", "burn_barrel", "generator", "wind_turbine", "warning_sign",
         "signpost", "fuel_pump", "shopping_cart", "mattress", "scavenger_cart"]


def prop(variant="rad_barrel", seed=0):
    """Wasteland props. The burning barrel's flames flicker in "burn", the
    generator's fan and the wind turbine's rotor spin in "spin"."""
    rng = _rng("prop", variant, seed)
    m = _model(f"wasteland_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "rad_barrel":
            n = rng.randrange(1, 4)
            for j in range(n):
                if j == 2:
                    b.merge(cylinder(0.29, 0.29, 0.88, "rad_barrel", 10, "x", (0.2, 0.29, 0.75), cap_mats=("rust", "rust")))
                else:
                    b.merge(_drum("rad_barrel").transformed(translate(j * 0.62, 0.0, 0.0)))
            pool = N.oval(0.7, 0.5, 12, rng, 0.2, c=(0.6, 0.6))
            N.water(b, pool, 0.02, "rad_sludge")
            m.meta["hazard"] = "radiation"
            m.meta["glows"] = True
        elif variant == "scrap_pile":
            for _ in range(rng.randrange(8, 14)):
                c = (rng.uniform(-1.0, 1.0), rng.uniform(-0.8, 0.8))
                y = max(0.05, 0.9 - math.hypot(*c) * 0.7) * rng.uniform(0.3, 1.0)
                kind = rng.random()
                mat = rng.pick(["scrap_panel", "rust_flake", "corrugated_rust", "wreck_blue", "wreck_red", "rust"])
                if kind < 0.5:
                    piece = box(rng.uniform(0.5, 1.2), 0.04, rng.uniform(0.4, 0.9), mat)
                elif kind < 0.8:
                    piece = cylinder(0.06, 0.06, rng.uniform(0.8, 1.6), rng.pick(["rust", "galvanised"]), 6, "x")
                else:
                    piece = box(0.4, 0.3, 0.3, rng.pick(["rust", "grille", "gunmetal"]))
                b.merge(piece.transformed(translate(c[0], y, c[1]), rot_y(rng.uniform(0, TAU)), rot_x(rng.uniform(-0.6, 0.6)),
                                          rot_z(rng.uniform(-0.6, 0.6))))
            b.merge(sphere(1.0, "rust_dust", 3, 8, (0.0, 0.0, 0.0), (1.0, 0.22, 0.75), hemisphere=True))
            asm.add_socket(m, "loot", (0.0, 0.5, 0.0), (0.0, 1.0, 0.0), part="body", kind="loot")
        elif variant == "tyre_pile":
            for k in range(rng.randrange(6, 11)):
                if k < 5:
                    c = (math.cos(k * 1.3) * 0.5, math.sin(k * 1.3) * 0.5)
                    b.merge(_tyre().transformed(translate(c[0], 0.12 + (k // 4) * 0.24, c[1])))
                else:
                    t = _tyre().transformed(rot_x(rng.uniform(0.6, 1.4)), rot_y(rng.uniform(0, TAU)))
                    b.merge(t.transformed(translate(rng.uniform(-0.5, 0.5), 0.45, rng.uniform(-0.5, 0.5))))
        elif variant == "burn_barrel":
            b.merge(_drum("rust_flake"))
            for k in range(6):                                            # holes punched round the side
                a = TAU * k / 6
                fin(b, [(math.cos(a) * 0.3, 0.2, math.sin(a) * 0.3), (math.cos(a + 0.2) * 0.3, 0.2, math.sin(a + 0.2) * 0.3),
                        (math.cos(a + 0.2) * 0.3, 0.3, math.sin(a + 0.2) * 0.3),
                        (math.cos(a) * 0.3, 0.3, math.sin(a) * 0.3)], "furnace_glow")
            flame = Mesh()
            N.fire(flame, 0.0, 0.22)
            m.add("flame", flame, offset=(0.0, 0.88, 0.0), parent="body")
            H.joint(m, "flame", "y", -0.6, 0.6)
            asm.add_socket(m, "light", (0.0, 1.3, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta["glows"] = True
        elif variant == "generator":
            b.merge(box(1.4, 0.12, 0.8, "rust", center=(0.0, 0.06, 0.0)))
            for x in (-0.65, 0.65):                                       # a frame of pipe
                for z in (-0.35, 0.35):
                    b.merge(box(0.06, 0.9, 0.06, "rust", center=(x, 0.5, z)))
            b.merge(box(0.7, 0.5, 0.55, "gunmetal", center=(-0.2, 0.42, 0.0)))     # the engine
            b.merge(cylinder(0.22, 0.22, 0.6, "paint_red", 10, "x", (-0.2, 0.86, 0.0)))  # the fuel tank
            b.merge(cylinder(0.25, 0.25, 0.3, "grille", 12, "x", (0.45, 0.45, 0.0)))
            b.merge(N.limb([(-0.5, 0.7, -0.2), (-0.5, 1.2, -0.2), (-0.7, 1.4, -0.2)], [0.03] * 3, "rust", 5))
            b.merge(N.limb([(0.6, 0.3, 0.3), (1.0, 0.05, 0.9), (1.8, 0.03, 1.2)], [0.02] * 3, "rubber", 4))
            fan = Mesh()
            for k in range(4):
                fan.merge(box(0.03, 0.4, 0.08, "metal", center=(0.0, 0.2, 0.0)).transformed(rot_x(TAU * k / 4)))
            m.add("fan", fan, offset=(0.62, 0.45, 0.0), parent="body")
            H.joint(m, "fan", "x", 0.0, TAU, spin=TAU / 4)
            asm.add_socket(m, "power", (1.8, 0.03, 1.2), (0.0, 1.0, 0.0), part="body", kind="power")
        elif variant == "wind_turbine":
            h = rng.uniform(4.5, 6.0)
            b.merge(N.limb([(0.0, -0.04, 0.0), (0.0, h, 0.0)], [0.1, 0.07], "rust", 6))
            for a in (0.0, TAU / 3, 2 * TAU / 3):                         # guy wires
                b.merge(N.limb([(0.0, h * 0.7, 0.0), (math.cos(a) * 2.2, 0.0, math.sin(a) * 2.2)], [0.008] * 2, "rope", 3))
            b.merge(box(0.3, 0.3, 0.6, "scrap_panel", center=(0.0, h, 0.0)))
            fin(b, [(0.0, h - 0.2, -0.3), (0.0, h + 0.2, -0.3), (0.0, h + 0.5, -1.3), (0.0, h - 0.3, -1.3)], "wreck_cream")
            rotor = Mesh()
            for k in range(3):
                blade = box(0.4, 1.6, 0.03, rng.pick(["scrap_panel", "galvanised", "corrugated_rust"]),
                            center=(0.0, 0.9, 0.0), top=(0.6, 1.0))
                rotor.merge(blade.transformed(rot_z(TAU * k / 3)))
            rotor.merge(cylinder(0.14, 0.05, 0.3, "rust", 8, "z", (0.0, 0.0, 0.1)))
            m.add("rotor", rotor.transformed(rot_y(0.0)), offset=(0.0, h, 0.38), parent="body")
            H.joint(m, "rotor", "z", 0.0, TAU, spin=TAU / 3)
            asm.add_socket(m, "power", (0.0, 0.0, 0.3), (0.0, 0.0, 1.0), part="body", kind="power")
        elif variant == "warning_sign":
            for x in (-0.5, 0.5):
                _post(b, x, 0.0, 1.9, 0.04, "dead_wood")
            board = box(1.3, 1.0, 0.04, "warning_skull", center=(0.0, 0.0, 0.0)).transformed(rot_z(rng.uniform(-0.08, 0.08)))
            b.merge(board.transformed(translate(0.0, 1.35, 0.04)))
            b.merge(sphere(0.12, "bone", 3, 7, (0.0, 1.98, 0.0), (1.0, 0.9, 1.2)))     # a skull on top
        elif variant == "signpost":
            _post(b, 0.0, 0.0, 2.6, 0.06, "dead_wood")
            for k in range(rng.randrange(2, 5)):
                a = rng.uniform(0, TAU)
                y = 2.3 - k * 0.38
                arrow = Mesh()
                arrow.merge(box(1.0, 0.24, 0.04, rng.pick(["scrawled_sign", "rust", "wreck_cream"]), center=(0.55, 0.0, 0.0)))
                fin(arrow, [(1.05, -0.15, 0.021), (1.25, 0.0, 0.021), (1.05, 0.15, 0.021)], "scrawled_sign")
                fin(arrow, [(1.05, -0.15, -0.021), (1.05, 0.15, -0.021), (1.25, 0.0, -0.021)], "scrawled_sign")
                b.merge(arrow.transformed(translate(0.0, y, 0.0), rot_y(a)))
            for k in range(3):
                b.merge(cylinder(0.03, 0.03, 0.4, "bone", 5, "x", (0.0, 0.3 + k * 0.06, 0.08)).transformed(
                    rot_y(rng.uniform(-0.5, 0.5))))
        elif variant == "fuel_pump":
            b.merge(box(0.9, 0.12, 0.6, "concrete", center=(0.0, 0.06, 0.0)))
            b.merge(box(0.6, 1.5, 0.4, "wreck_red", center=(0.0, 0.87, 0.0)))
            b.merge(box(0.64, 0.3, 0.44, "rust_flake", center=(0.0, 1.75, 0.0)))
            b.merge(box(0.4, 0.3, 0.02, "broken_glass", center=(0.0, 1.3, 0.21)))
            b.merge(N.limb([(0.3, 1.1, 0.0), (0.55, 0.6, 0.2), (0.6, 0.05, 0.5), (0.3, 0.04, 0.9)], [0.025] * 4,
                           "rubber", 4))
            b.merge(box(0.08, 0.2, 0.06, "rust", center=(0.3, 0.06, 0.95)))
        elif variant == "shopping_cart":
            cart = Mesh()
            for sx in (-1, 1):
                H.sheet((sx * 0.25, -0.45), (sx * 0.28, 0.45), 0.35, 0.95, "chainlink", 1.0, cart)
            H.sheet((-0.25, -0.45), (0.25, -0.45), 0.35, 0.95, "chainlink", 1.0, cart)
            H.sheet((-0.28, 0.45), (0.28, 0.45), 0.35, 0.95, "chainlink", 1.0, cart)
            cart.merge(box(0.5, 0.02, 0.9, "grille", center=(0.0, 0.36, 0.0)))
            cart.merge(N.limb([(-0.28, 1.05, -0.55), (0.28, 1.05, -0.55)], [0.02, 0.02], "rust", 4))
            for sx in (-1, 1):
                cart.merge(N.limb([(sx * 0.26, 0.95, -0.45), (sx * 0.28, 1.05, -0.55)], [0.012] * 2, "chrome", 4))
                for z in (-0.4, 0.4):
                    cart.merge(N.limb([(sx * 0.22, 0.36, z), (sx * 0.22, 0.08, z)], [0.012] * 2, "chrome", 4))
                    cart.merge(cylinder(0.06, 0.06, 0.03, "rubber", 8, "x", (sx * 0.22, 0.06, z)))
            for _ in range(rng.randrange(1, 4)):
                cart.merge(box(0.3, 0.2, 0.25, rng.pick(["crate", "sacks", "rust"]),
                               center=(rng.uniform(-0.1, 0.1), 0.5, rng.uniform(-0.3, 0.3))))
            tip = rng.random() < 0.3
            b.merge(cart.transformed(translate(0.0, 0.29, 0.0), rot_z(1.35)) if tip else cart)
        elif variant == "mattress":
            for x in (-0.55, 0.55):
                b.merge(box(1.0, 0.14, 1.9, "planks", center=(x * 0.9, 0.07, 0.0)))
            b.merge(box(1.9, 0.2, 1.9, "tattered_cloth", center=(0.0, 0.24, 0.0)))
            b.merge(box(0.5, 0.12, 0.35, "cloth_tan", center=(-0.5, 0.4, -0.6)))
            asm.add_socket(m, "bed", (0.0, 0.34, 0.0), (0.0, 1.0, 0.0), part="body", kind="bed")
        elif variant == "scavenger_cart":
            b.merge(box(1.0, 0.1, 1.6, "planks", center=(0.0, 0.6, 0.0)))
            for s in (-1, 1):
                b.merge(box(0.05, 0.35, 1.6, "shack_boards", center=(s * 0.5, 0.8, 0.0)))
                b.merge(H.wheel(0.45, 0.1, "tyre", "rust").transformed(translate(s * 0.62, 0.45, 0.2)))
                b.merge(N.limb([(s * 0.35, 0.65, -0.8), (s * 0.3, 0.85, -1.9)], [0.03] * 2, "dead_wood", 4))
            b.merge(box(0.1, 0.55, 0.06, "dead_wood", center=(0.0, 0.33, -0.7)))
            for _ in range(rng.randrange(3, 6)):
                piece = rng.pick(["crate", "rust", "scrap_panel", "sacks", "galvanised"])
                b.merge(box(rng.uniform(0.3, 0.6), rng.uniform(0.2, 0.4), rng.uniform(0.3, 0.5), piece).transformed(
                    translate(rng.uniform(-0.25, 0.25), 0.85, rng.uniform(-0.5, 0.5)), rot_y(rng.uniform(-0.4, 0.4))))
            asm.add_socket(m, "handle", (0.0, 0.85, -1.9), (0.0, 0.0, -1.0), part="body", kind="grip")
        else:
            raise ValueError(variant)
    if variant not in ("burn_barrel", "generator", "wind_turbine"):
        m.parts["body"].mesh = floor(b) if b.tris else b
    meta_size(m)
    return m


def prop_clips(variant, seed=0):
    build = lambda: prop(variant, seed)  # noqa: E731
    if variant == "burn_barrel":
        return asm.joint_clips(build, 8, 12, "burn")
    if variant in ("generator", "wind_turbine"):
        return asm.joint_clips(build, 8, 12, "spin")
    return H.idle(build)


# --------------------------------------------------------------------------- plants

PLANTS = ["dead_tree", "dry_bush", "tumbleweed", "glow_cactus", "weeds", "glow_fungus"]


def plant(variant="dead_tree", seed=0):
    """Dead and mutated growth: a bare tree, a dry bush, a tumbleweed, a
    cactus covered in glowing pustules, weeds through the cracks and glowing
    fungus. All but the tumbleweed sway in "sway"; the tumbleweed rolls."""
    rng = _rng("plant", variant, seed)
    m = _model(f"wasteland_{variant}_{seed}", "plant")
    b = Mesh()
    m.add("body", b)
    crown = Mesh()
    pivot = (0.0, 0.0, 0.0)
    with uv_density(1.0):
        if variant == "dead_tree":
            h = rng.uniform(3.5, 5.5)
            tr, top = N.trunk(h * 0.55, 0.22, 0.12, rng, "dead_wood", 0.2, 3, 7, 0.2)
            b.merge(tr)
            pivot = (top[0], h * 0.5, top[2])
            for k in range(rng.randrange(4, 7)):
                a = rng.uniform(0, TAU)
                y0 = h * rng.uniform(0.35, 0.55)
                L = rng.uniform(1.0, 2.0)
                t = (y0 / top[1]) ** 2
                c0 = (top[0] * t, y0, top[2] * t)
                tip = (c0[0] + math.cos(a) * L, y0 + L * rng.uniform(0.6, 1.0), c0[2] + math.sin(a) * L)
                crown.merge(N.limb([c0, ((c0[0] + tip[0]) * 0.5, (y0 + tip[1]) / 2 + 0.2, (c0[2] + tip[2]) * 0.5), tip],
                                   [0.08, 0.05, 0.015], "dead_wood", 5))
                for j in range(2):
                    t2 = (tip[0] + rng.uniform(-0.5, 0.5), tip[1] + rng.uniform(0.1, 0.5), tip[2] + rng.uniform(-0.5, 0.5))
                    crown.merge(N.limb([tip, t2], [0.015, 0.005], "dead_wood", 4))
            m.meta["trunk_radius"] = 0.22
        elif variant == "dry_bush":
            for k in range(rng.randrange(10, 16)):
                a = rng.uniform(0, TAU)
                L = rng.uniform(0.4, 0.9)
                crown.merge(N.limb([(0.0, 0.0, 0.0), (math.cos(a) * L * 0.5, L * 0.6, math.sin(a) * L * 0.5),
                                    (math.cos(a) * L, L * rng.uniform(0.5, 1.0), math.sin(a) * L)], [0.025, 0.015, 0.004],
                                   "dead_wood", 3))
            b.merge(N.tuft(rng, 8, 0.3, 0.3, "dead_grass", 0.03, 0.5))
        elif variant == "tumbleweed":
            ball = Mesh()
            for k in range(40):                                           # stems curling round a ball
                a, e = rng.uniform(0, TAU), rng.uniform(-1.3, 1.3)
                da = rng.uniform(0.8, 1.6) * rng.pick([1, -1])
                pts = []
                for j in range(4):
                    aa, ee = a + da * j / 3, e + 0.3 * j / 3
                    rr = 0.42 * (0.6 + 0.4 * j / 3)
                    pts.append((math.cos(aa) * math.cos(ee) * rr, math.sin(ee) * rr * 0.95, math.sin(aa) * math.cos(ee) * rr))
                ball.merge(N.limb(pts, [0.01, 0.008, 0.006, 0.004], "dead_wood", 3))
            m.add("ball", ball, offset=(0.0, 0.45, 0.0), parent="body")
            H.joint(m, "ball", "x", 0.0, TAU, spin=TAU)
        elif variant == "glow_cactus":
            h = rng.uniform(1.4, 2.4)
            b.merge(cylinder(0.22, 0.2, h, "wreck_green", 8, "y", (0.0, h / 2, 0.0)))
            b.merge(sphere(0.2, "wreck_green", 3, 8, (0.0, h, 0.0), hemisphere=True))
            for s in (-1, 1):
                y = h * rng.uniform(0.35, 0.6)
                arm = [(0.0, y, 0.0), (s * 0.45, y, 0.0), (s * 0.45, y + 0.6, 0.0)]
                b.merge(N.limb(arm, [0.13, 0.12, 0.1], "wreck_green", 7))
            for _ in range(rng.randrange(6, 11)):
                a, y = rng.uniform(0, TAU), rng.uniform(0.2, h)
                b.merge(sphere(rng.uniform(0.04, 0.08), "rad_glow", 2, 6, (math.cos(a) * 0.22, y, math.sin(a) * 0.22)))
            pivot = (0.0, 0.0, 0.0)
            crown.merge(sphere(0.12, "rad_glow", 3, 6, (0.0, h + 0.18, 0.0)))
            m.meta["glows"] = True
        elif variant == "weeds":
            for _ in range(rng.randrange(3, 6)):
                c = (rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6))
                crown.merge(N.tuft(rng, 7, rng.uniform(0.3, 0.7), 0.15, rng.pick(["dead_grass", "wreck_green"]), 0.03,
                                   0.4, c=c))
        elif variant == "glow_fungus":
            for _ in range(rng.randrange(4, 9)):
                c = (rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5))
                h = rng.uniform(0.1, 0.45)
                b.merge(cylinder(0.025, 0.03, h, "mutant_hide", 6, "y", (c[0], h / 2, c[1])))
                crown.merge(sphere(rng.uniform(0.06, 0.14), rng.pick(["rad_glow", "rad_glow", "aether_glow"]), 2, 7,
                                   (c[0], h, c[1]), (1.0, 0.55, 1.0), hemisphere=True))
            m.meta["glows"] = True
        else:
            raise ValueError(variant)
    if crown.tris:
        N.sway(m, crown, pivot, 0.05 if variant != "dead_tree" else 0.03)
    if b.tris:
        m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def plant_clips(variant, seed=0):
    build = lambda: plant(variant, seed)  # noqa: E731
    return asm.joint_clips(build, 8, 8 if variant == "tumbleweed" else 4, "roll" if variant == "tumbleweed" else "sway")


# --------------------------------------------------------------------------- animals (beast rigs, folk atlas)

ANIMALS = {
    "scrap_hound": ("quad", dict(length=0.95, shoulder=0.62, chest=(0.15, 0.2), hips=(0.12, 0.15), tuck=0.35,
                                 neck=0.24, neck_r=0.07, neck_angle=0.45, head=0.21, head_r=0.075, snout=0.15,
                                 snout_r=0.04, leg_r=0.035, paw=0.05, stance="digitigrade", ears="pointy", ear=0.08,
                                 tail="thin", tail_len=0.4, tail_r=0.03, coat="fur_grey", belly="fur_dark",
                                 eyes="eye_red"),
                    ["fur_grey", "fur_dark", "fur_tawny", "skin_pink"], ("growl", "growl", "squeak", "growl"),
                    (1.3, 7.0)),
    "giant_rat": ("quad", dict(length=1.0, shoulder=0.34, chest=(0.16, 0.16), hips=(0.2, 0.19), tuck=0.0, neck=0.1,
                               neck_r=0.1, neck_angle=0.15, head=0.24, head_r=0.08, snout=0.14, snout_r=0.04,
                               leg_r=0.04, paw=0.05, stance="straight", ears="round", ear=0.06, tail="thin",
                               tail_len=0.9, tail_r=0.035, tail_lift=-0.15, tail_mat="skin_pink", coat="fur_grey",
                               belly="fur_dark", eyes="eye_red"),
                  ["fur_grey", "fur_dark", "skin_pink"], ("squeak", "hiss", "squeak", "squeak"), (1.0, 4.5)),
    "mutant_boar": ("quad", dict(length=1.4, shoulder=0.8, chest=(0.3, 0.36), hips=(0.26, 0.3), tuck=0.05,
                                 neck=0.16, neck_r=0.18, neck_angle=0.1, head=0.36, head_r=0.14, snout=0.16,
                                 snout_r=0.08, leg_r=0.07, paw=0.07, stance="straight", ears="small", ear=0.06,
                                 tail="thin", tail_len=0.25, tusks=0.14, fangs=False, hooves=True, spines=5,
                                 coat="skin_pink", belly="skin_pink", eyes="eye_glow"),
                    ["skin_pink", "hide_grey", "hide"], ("growl", "roar", "growl", "roar"), (1.2, 6.0)),
    "vulture": ("flyer", dict(body=(0.12, 0.12, 0.24), head=0.06, span=2.0, chord=0.42, hover=2.4, wing="bird",
                              ears=0.0, beak=0.1, tail=0.16, fangs=False, coat="fur_dark", wing_mat="fur_dark",
                              eyes="eye_red", beak_mat="horn", feet="claw"),
                ["fur_dark", "fur_black"], ("screech", "screech", "screech", "screech"), (0.0, 0.0)),
}

BUGS = {
    "dust_scorpion": (dict(thorax=(0.2, 0.1, 0.22), abdomen=(0.22, 0.12, 0.3), head=0.1, height=0.22, legs=4,
                           reach=0.65, leg_r=0.03, tail=5, tail_len=0.9, pincers=0.4, eyes=2, shell="chitin_brown",
                           eye_mat="eye_glow"),
                      ["chitin_brown", "chitin_red"], ("hiss", "rattle", "squeak", "hiss")),
    "rad_roach": (dict(thorax=(0.16, 0.08, 0.16), abdomen=(0.24, 0.1, 0.36), head=0.1, height=0.16, legs=3,
                       reach=0.5, leg_r=0.02, jaws="mandibles", eyes=2, shell="chitin_brown", eye_mat="eye_glow"),
                  ["chitin_brown", "chitin_black"], ("hiss", "hiss", "squeak", "squeak")),
}


def animal(variant="scrap_hound", seed=0):
    """Mutated wasteland animals on procibattle.beast rigs (in the "folk" atlas)."""
    rng = _rng("animal", variant, seed)
    names = ("alert", "attack", "hurt", "die")
    if variant in BUGS:
        kw, shells, voice = BUGS[variant]
        spec = beast.Bug(**kw)
        spec.shell = rng.pick(shells)
        spec = spec.scaled(rng.uniform(0.9, 1.15))
        m = beast.bug(spec, f"wasteland_{variant}_{seed}")
        beast._finish(m)
        m.meta.update(kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)},
                      walk_speed=0.8, run_speed=3.5)
        return m
    plan, kw, coats, voice, speeds = ANIMALS[variant]
    cls = beast.Flyer if plan == "flyer" else beast.Quad
    spec = cls(**kw)
    spec.coat = rng.pick(coats)
    spec = spec.scaled(rng.uniform(0.9, 1.1))
    m = (beast.flyer if plan == "flyer" else beast.quadruped)(spec, f"wasteland_{variant}_{seed}")
    beast._finish(m)
    m.meta.update(kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)})
    if speeds[0]:
        m.meta.update(walk_speed=speeds[0], run_speed=speeds[1])
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["wasteland", "cracked_earth", "dust_drift", "scorched_earth", "cracked_road", "rubble", "rad_pool"]


def ground(variant="wasteland", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. cracked_road runs along x
    with faded lines; rad_pool is glowing sludge (meta water)."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"rad_pool": "rad_sludge"}.get(variant, variant)
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant in ("rad_pool", "cracked_road") else 2.0)
        if variant == "cracked_road":
            for x in (-3.0, 0.0, 3.0):
                m.merge(box(1.6, 0.005, 0.15, "road_yellow", center=(x, 0.053, 0.0)))
            for z in (-3.6, 3.6):
                m.merge(box(8.0, 0.005, 0.15, "road_white", center=(0.0, 0.053, z)))
        elif variant in ("wasteland", "cracked_earth", "scorched_earth"):
            for _ in range(rng.randrange(2, 6)):
                c = (rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5))
                m.merge(N.tuft(rng, 5, 0.25, 0.12, "dead_grass", 0.02, 0.5, c=c), translate(0.0, 0.05, 0.0))
        elif variant == "rubble":
            for _ in range(rng.randrange(6, 12)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.rock(rng, rng.uniform(0.1, 0.35), rng.pick(["rubble", "concrete", "brick"]), 0.6, c=c),
                        translate(0.0, 0.05, 0.0))
    return H.one(f"wasteland_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0],
                 water=variant == "rad_pool", hazard="radiation" if variant == "rad_pool" else None)


PATCHES = ["scrapyard", "settlement", "ruined_town", "highway", "rad_zone"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="scrapyard", seed=0, size=32.0, density=1.0):
    """A square of wasteland, size metres a side (8 m steps). scrapyard:
    heaps of scrap, tyres and wrecks; settlement: shacks inside a scrap wall
    with a gate and a watchtower; ruined_town: broken blocks along a cracked
    road with wrecks; highway: a road of abandoned cars; rad_zone: glowing
    pools, leaking barrels, mutated growth and warning signs."""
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

    def mix_tiles(a, b, cut=0.55):
        return lambda i, j, x, z: ("wasteland/ground", b if scatter.noise(x, z, 16.0, seed) > cut else a)

    scrub = L("wasteland/plant", {"dry_bush": 3, "weeds": 3, "dead_tree": 1, "tumbleweed": 1}, 6.0, 0.5 * dens, 0.3,
              0.8, 4)
    if variant == "scrapyard":
        tiles = mix_tiles("wasteland", "cracked_earth", 0.55)
        layers = [L("wasteland/wreck", {"sedan": 2, "hatchback": 2, "pickup": 1, "van": 1}, 8.0, 0.6 * dens, 0.3, 3.0,
                    4),
                  L("wasteland/prop", {"scrap_pile": 4, "tyre_pile": 2, "burn_barrel": 0.5, "rad_barrel": 0.5}, 5.0,
                    0.7 * dens, 0.4, 1.5, 4), scrub]
        put(_kit("wasteland/structure", "scrap_shack", seed), 0.0, 0.0, rng.uniform(0, TAU), 4.0)
    elif variant == "settlement":
        tiles = mix_tiles("wasteland", "dust_drift", 0.6)
        R = half - 3.0
        side = 2 * R
        for k in range(4):                                             # a ring of scrap wall with a gate in front
            turn = k * math.pi / 2
            ox, oz = [(-R, R), (R, R), (R, -R), (-R, -R)][k]
            dx, dz = math.cos(turn), -math.sin(turn)
            if k == 0:
                w1 = (side - 4.0) / 2
                put(_kit("wasteland/structure", "scrap_wall", seed + k, length=w1), ox, oz, turn)
                put(_kit("wasteland/structure", "gate", seed), ox + dx * w1, oz + dz * w1, turn)
                put(_kit("wasteland/structure", "scrap_wall", seed + 9, length=w1), ox + dx * (w1 + 4.0),
                    oz + dz * (w1 + 4.0), turn)
                paths.append(([(0.0, R), (0.0, half)], 3.0))
            else:
                put(_kit("wasteland/structure", "scrap_wall", seed + k, length=side), ox, oz, turn)
            keep.append((ox + dx * side / 2, oz + dz * side / 2, 0.0))
        put(_kit("wasteland/structure", "watchtower", seed), R - 2.5, R - 2.5, 0.0, 2.6)
        n = 2 if size < 32 else 4
        for j in range(n):
            a = TAU * (j + 0.5) / n + math.pi / 4
            r = R * 0.55
            put(_kit("wasteland/structure", "scrap_shack" if j % 2 == 0 else "lean_to", seed + j),
                math.cos(a) * r, math.sin(a) * r - 1.0, a + math.pi / 2, 3.2)
        put(_kit("wasteland/prop", "burn_barrel", seed), 0.0, -1.0, 0.0, 1.0)
        put(_kit("wasteland/prop", "wind_turbine", seed), -R + 2.0, -R + 2.0, 0.0, 1.5)
        put(_kit("wasteland/prop", "generator", seed), -R + 3.6, -R + 2.0, 0.0, 1.2)
        paths.append(([(0.0, half), (0.0, -1.0)], 2.5))
        layers = [L("wasteland/prop", {"scrap_pile": 1, "tyre_pile": 1, "mattress": 1, "scavenger_cart": 1}, 6.0,
                    0.35 * dens, 0.2, 1.4, 4),
                  L("wasteland/plant", {"weeds": 1, "dry_bush": 1}, 5.0, 0.25 * dens, 0.2, 0.6, 3)]
    elif variant == "ruined_town":
        road = lambda i, j, x, z: ("wasteland/ground", "cracked_road") if abs(z) < 4.5 else (  # noqa: E731
            "wasteland/ground", "rubble" if scatter.noise(x, z, 12.0, seed) > 0.6 else "wasteland")
        tiles = road
        paths.append(([(-half, 0.0), (half, 0.0)], 16.0))
        x = -half + 5.0
        k = 0
        while x < half - 4.0:
            z = (half - 4.0) if k % 2 == 0 else -(half - 4.0)
            if half >= 16.0:
                put(_kit("wasteland/structure", "ruined_block", seed + k), x, z, 0.0 if z < 0 else math.pi, 6.0)
            x += 10.0
            k += 1
        for j in range(2 + int(size / 16)):
            put(_kit("wasteland/wreck", rng.pick(["sedan", "hatchback", "van", "bus"]), seed + j),
                rng.uniform(-half + 3, half - 3), rng.pick([-4.0, 4.0]) + rng.uniform(-2.0, 2.0),
                rng.uniform(1.2, 1.9) * rng.pick([1, -1]), 3.0)
        layers = [L("wasteland/prop", {"scrap_pile": 2, "signpost": 0.5, "shopping_cart": 1, "fuel_pump": 0.4}, 8.0,
                    0.4 * dens, 0.2, 1.2, 4), scrub]
    elif variant == "highway":
        tiles = lambda i, j, x, z: ("wasteland/ground", "cracked_road") if abs(z) < 4.5 else (  # noqa: E731
            "wasteland/ground", "dust_drift" if scatter.noise(x, z, 14.0, seed) > 0.6 else "wasteland")
        x = -half + 6.5                                                # a bus is 11 m long
        j = 0
        while x < half - 6.5:
            lane = rng.pick([-5.8, -2.2, 2.2, 5.8])
            v = rng.pick(WRECKS)
            put(_kit("wasteland/wreck", v, seed + j), x, lane + rng.uniform(-0.4, 0.4),
                (math.pi / 2 if lane > 0 else -math.pi / 2) + rng.uniform(-0.3, 0.3), 2.5)
            x += rng.uniform(5.0, 9.0) + (6.0 if v in ("bus", "school_bus", "truck") else 0.0)
            j += 1
        put(_kit("wasteland/barricade", "jersey_barrier", seed, length=6.0), -3.0, 0.0, 0.0)
        layers = [scrub, L("wasteland/prop", {"tyre_pile": 1, "signpost": 1}, 10.0, 0.25 * dens, 0.0, 1.2, 3)]
    elif variant == "rad_zone":
        pool = lambda i, j, x, z: ("wasteland/ground", "rad_pool") if scatter.noise(x, z, 14.0, seed) > 0.68 else (  # noqa
            "wasteland/ground", "scorched_earth" if scatter.noise(x, z, 9.0, seed + 3) > 0.5 else "wasteland")
        tiles = pool
        for j in range(4):
            a = TAU * j / 4 + 0.4
            put(_kit("wasteland/prop", "warning_sign", seed + j), math.cos(a) * (half - 2.0), math.sin(a) * (half - 2.0),
                -a - math.pi / 2, 1.0)
        put(_kit("wasteland/animal", "mutant_boar", seed), rng.uniform(-half / 3, half / 3), rng.uniform(-half / 3, half / 3),
            rng.uniform(0, TAU), 1.5)
        layers = [L("wasteland/prop", {"rad_barrel": 3, "scrap_pile": 1}, 6.0, 0.5 * dens, 0.5, 1.2, 4),
                  L("wasteland/plant", {"glow_cactus": 2, "glow_fungus": 3, "dead_tree": 1}, 5.0, 0.6 * dens, 0.4, 0.9, 4)]
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"wasteland_patch_{variant}_{seed}", LAYOUT, extra)


_LEN = {"length": Param(0.0, 0.0, 60.0, "a scrap wall's length in metres (0: 6 m)")}
register("wasteland", "wreck", wreck, WRECKS, ("wasteland", "vehicle", "wreck", "prop"), LAYOUT,
         doc="rusted, crumpled city cars, buses and trucks with smashed glass, sunk where their wheels are gone")
register("wasteland", "structure", structure, STRUCTURES, ("wasteland", "building"), LAYOUT, params=_LEN,
         clips=structure_clips,
         doc="a scrap shack, a lean-to, a watchtower, scrap walls and a gate, a bunker, a ruined block, a water tower")
register("wasteland", "barricade", barricade, BARRICADES, ("wasteland", "barricade", "prop"), LAYOUT,
         params={"length": Param(4.0, 1.0, 40.0, "length of the run in metres")},
         doc="tyre walls, sandbags, a stake barrier, concrete barriers, a line of drums and a barbed wire fence")
register("wasteland", "prop", prop, PROPS, ("wasteland", "prop"), LAYOUT, clips=prop_clips,
         doc="radiation barrels, scrap and tyre piles, a burning barrel, a generator and a wind turbine, signs, a fuel "
             "pump, a shopping cart, a mattress and a scavenger's cart")
register("wasteland", "plant", plant, PLANTS, ("wasteland", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="a dead tree, a dry bush, a tumbleweed, a glowing cactus, weeds and glowing fungus")
register("wasteland", "animal", animal, list(ANIMALS) + list(BUGS), ("wasteland", "animal", "creature"), "folk",
         clips=animal_clips, doc="a scrap hound, a giant rat, a mutant boar, a vulture, a dust scorpion and a rad roach")
register("wasteland", "ground", ground, GROUNDS, ("wasteland", "tile"), LAYOUT)
register("wasteland", "patch", patch, PATCHES, ("wasteland", "scatter"), LAYOUT,
         doc="a scrapyard, a walled settlement, a ruined town, a highway of wrecks and a radiation zone",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer things than usual")})
