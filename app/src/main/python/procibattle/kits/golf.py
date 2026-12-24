"""The golf kit: whole holes, minigolf holes, the gear and the buildings.
A hole (par 3, 4 or 5, a dogleg either way or an island green) runs from
its tee at the origin up +z: rough, a mown fairway along a centre line, a
raised tee box with its markers, bunkers, water, trees and a putting green
with the cup and a flag that flutters in "wind". meta holds the par, the
length, the tee and pin, the centre line and each hazard. Minigolf holes are
felt lanes with bumper rails, from procibattle.golf's own holes: straight, an
L, a zigzag, a windmill whose sails turn, a ramp up to a second level, a
castle with a tunnel, posts, humps, a chicane, a hairpin, a roundabout, a
board to bank off and a block that slides across. Gear
is a ball, a tee, the clubs (a driver, an iron, a wedge and a putter, each
with a "grip" socket and the face along +z), a bag, a flagstick, a ball
washer, tee markers, a yardage post, a bunker rake, a bench and a bucket
of range balls. Vehicles are a golf cart and a utility cart whose wheels
turn in "drive", and a greens mower. Buildings are a clubhouse, a pro
shop, a halfway hut, a covered driving range bay and a cart shed.

On the "leisure" atlas, shared with the fishing kit.
"""

import math

from .. import assembly as asm
from .. import golf as rules
from .. import registry
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, flat_poly, rot_x, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import fin, floor, meta_size

LAYOUT = "leisure"
TAU = N.TAU
BALL = 0.0214                                                       # a ball's radius (m)


def _rng(*key):
    return N.rng_for("golf", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _ellipse(cx, cz, rx, rz, n=16, rng=None, turn=0.0, wobble=0.1):
    pts = []
    for k in range(n):
        a = TAU * k / n
        j = 1.0 + (rng.uniform(-wobble, wobble) if rng else 0.0)
        x, z = math.cos(a) * rx * j, math.sin(a) * rz * j
        c, s = math.cos(turn), math.sin(turn)
        pts.append((cx + x * c - z * s, cz + x * s + z * c))
    return pts


def _band(line, width):
    """An outline of a strip `width` wide along a polyline [(x, z)]."""
    left, right = [], []
    for i, (x, z) in enumerate(line):
        a = line[max(0, i - 1)]
        b = line[min(len(line) - 1, i + 1)]
        dx, dz = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dz) or 1.0
        nx, nz = -dz / ln, dx / ln
        w = width[i] if isinstance(width, (list, tuple)) else width
        left.append((x + nx * w / 2, z + nz * w / 2))
        right.append((x - nx * w / 2, z - nz * w / 2))
    return left + right[::-1]


# --------------------------------------------------------------------------- holes

HOLES = ["par3", "par4", "par5", "dogleg_left", "dogleg_right", "island_green"]


def _centre_line(variant, length, rng):
    if variant in ("dogleg_left", "dogleg_right"):
        side = -1 if variant == "dogleg_left" else 1
        corner = length * 0.6
        bend = math.radians(rng.uniform(30, 45))
        pts = [(0.0, z) for z in (0.0, corner * 0.35, corner * 0.7, corner)]
        rest = length - corner
        for k in (1, 2, 3):
            t = rest * k / 3
            pts.append((side * math.sin(bend) * t, corner + math.cos(bend) * t))
        return pts
    sway = rng.uniform(-0.04, 0.04) * length
    return [(sway * math.sin(t * math.pi), t * length) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]


def hole(variant="par4", seed=0, length=0.0):
    """One hole, the tee at the origin and the pin up +z (`length` metres
    from tee to pin; 0 picks one for the par). meta: par, length, tee, pin,
    green_radius, centre_line and hazards [{kind, x, z, rx, rz}]."""
    rng = _rng("hole", variant, seed)
    par = {"par3": 3, "par4": 4, "par5": 5, "dogleg_left": 4, "dogleg_right": 4, "island_green": 3}[variant]
    L = float(length) or {3: rng.uniform(120, 170), 4: rng.uniform(300, 380), 5: rng.uniform(440, 500)}[par]
    line = _centre_line(variant, L, rng)
    pin = line[-1]
    xs = [p[0] for p in line]
    x0, x1 = min(xs) - 40.0, max(xs) + 40.0
    z0, z1 = -20.0, L + 30.0
    m = _model(f"golf_{variant}_{seed}", "hole", par=par)
    ground = Mesh()
    hazards = []
    gr = rng.uniform(11.0, 15.0)
    with uv_density(1.0):
        H.walls(ground, x0, z0, x1, z1, -0.3, 0.0, "dirt", 4.0)
        flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], 0.0, "rough", cell=8.0, mesh=ground)
        if variant == "island_green":                               # water all the way to the green
            water = _ellipse(pin[0], pin[1], gr + 22.0, gr + 26.0, 20, rng, 0.0, 0.05)
            flat_poly(water, 0.005, "pond_water", cell=8.0, mesh=ground)
            hazards.append({"kind": "water", "x": round(pin[0], 2), "z": round(pin[1], 2), "rx": gr + 22.0,
                            "rz": gr + 26.0})
            flat_poly(_ellipse(pin[0], pin[1], gr + 4.0, gr + 4.0, 20, rng), 0.012, "rough", cell=8.0, mesh=ground)
        else:
            start = 1 if par > 3 else len(line) - 2
            fw = [(x, z) for x, z in line[start:]] if par > 3 else line[-2:]
            if par > 3:
                fw[0] = (fw[0][0], max(fw[0][1], 0.3 * L if par == 4 else 0.25 * L))
            width = [rng.uniform(28, 36) for _ in fw]
            flat_poly(_band(fw, width), 0.01, "fairway", cell=8.0, mesh=ground)
            if par == 5 or (par == 4 and rng.random() < 0.5):       # a pond across or beside the fairway
                t = 0.55 if par == 5 else 0.4
                i = min(len(line) - 2, int(t * (len(line) - 1)))
                cx = line[i][0] + rng.uniform(-14, 14) if par == 4 else line[i][0]
                cz = line[i][1] + (line[i + 1][1] - line[i][1]) * 0.5
                rx, rz = (rng.uniform(24, 34), rng.uniform(9, 13)) if par == 5 else (rng.uniform(9, 14), rng.uniform(14, 20))
                if par == 4:
                    cx = line[i][0] + rng.pick([-1, 1]) * 22.0
                flat_poly(_ellipse(cx, cz, rx, rz, 16, rng), 0.015, "pond_water", cell=8.0, mesh=ground)
                hazards.append({"kind": "water", "x": round(cx, 2), "z": round(cz, 2), "rx": round(rx, 2),
                                "rz": round(rz, 2)})
        flat_poly(_ellipse(pin[0], pin[1], gr, gr * 0.85, 20, rng, rng.uniform(0, 1), 0.06), 0.03, "putting_green",
                  cell=8.0, mesh=ground)
        for k in range(rng.randrange(2, 4)):                        # greenside bunkers
            a = rng.uniform(0, TAU)
            if variant != "island_green" and math.sin(a) < -0.6:          # not in front of the green
                a += math.pi
            r = gr + rng.uniform(2.0, 4.0)
            cx, cz = pin[0] + math.cos(a) * r, pin[1] + math.sin(a) * r * 0.85
            if variant == "island_green":
                cx, cz = pin[0] + math.cos(a) * (gr + 2.0), pin[1] + math.sin(a) * (gr + 2.0)
            rx, rz = rng.uniform(3.0, 5.0), rng.uniform(2.0, 3.0)
            flat_poly(_ellipse(cx, cz, rx, rz, 12, rng, a), 0.035, "bunker_sand", cell=8.0, mesh=ground)
            hazards.append({"kind": "bunker", "x": round(cx, 2), "z": round(cz, 2), "rx": rx, "rz": rz})
        if par > 3:                                                 # fairway bunkers at driving distance
            for k in range(rng.randrange(1, 3)):
                i = 2 if len(line) > 3 else 1
                cx = line[i][0] + rng.pick([-1, 1]) * rng.uniform(12, 18)
                cz = line[i][1] + rng.uniform(-15, 15)
                rx, rz = rng.uniform(4, 7), rng.uniform(6, 10)
                flat_poly(_ellipse(cx, cz, rx, rz, 12, rng), 0.02, "bunker_sand", cell=8.0, mesh=ground)
                hazards.append({"kind": "bunker", "x": round(cx, 2), "z": round(cz, 2), "rx": rx, "rz": rz})
        H.floor_slab(ground, -5.0, -6.0, 5.0, 4.0, 0.0, 0.25, "rough", "tee_box", 4.0)
        for x in (-2.0, 2.0):
            ground.merge(sphere(0.12, "paint_red" if par == 4 else ("paint_blue" if par == 5 else "plastic_white"),
                                2, 6, (x, 0.32, 0.0)))
        cup = Mesh()
        cup.merge(cylinder(0.15, 0.15, 0.002, "hole_cup", 12, "y", (0.0, 0.032, 0.0)))
        ground.merge(cup, translate(pin[0], 0.0, pin[1]))
    m.add("body", ground)
    pole = Mesh()
    pole.merge(cylinder(0.012, 0.012, 2.3, "plastic_white", 6, "y", (0.0, 1.15, 0.0)))
    m.add("flagstick", pole, (pin[0], 0.03, pin[1]), parent="body")
    flag = Mesh()
    fin(flag, [(0.0, 0.0, 0.0), (0.0, 0.0, 0.5), (0.0, -0.35, 0.5), (0.0, -0.35, 0.0)], "golf_flag")
    m.add("flag", flag, (0.0, 2.3, 0.0), parent="flagstick")
    H.joint(m, "flag", "y", -0.6, 0.6)
    # trees down the sides of the hole
    trees = 0
    for i in range(len(line) - 1):
        (ax, az), (bx, bz) = line[i], line[i + 1]
        seg = math.hypot(bx - ax, bz - az)
        nx, nz = -(bz - az) / seg, (bx - ax) / seg
        for k in range(int(seg // 18)):
            t = (k + rng.random()) * 18 / seg
            for side in (-1, 1):
                if rng.random() < 0.55:
                    off = side * rng.uniform(24, 34)
                    x, z = ax + (bx - ax) * t + nx * off, az + (bz - az) * t + nz * off
                    if x0 + 2 < x < x1 - 2 and z1 - 2 > z > 6.0 and math.hypot(x - pin[0], z - pin[1]) > gr + 8:
                        tree = registry.build("fishing/plant", rng.pick(["birch", "pine", "willow", "bush"]),
                                              seed=trees % 4)
                        asm.place(m, tree, (x, 0.0, z), rng.uniform(0, TAU), name=f"tree_{trees}")
                        trees += 1
    post = registry.build("golf/gear", "yardage_post", seed)
    zp = min(L - 50.0, L * 0.7)
    asm.place(m, post, (_x_at(line, zp) + 18.0, 0.0, zp), 0.0, name="yardage")
    asm.add_socket(m, "tee", (0.0, 0.25, 0.0), (0.0, 0.0, 1.0), part="body", kind="spawn")
    asm.add_socket(m, "pin", (pin[0], 0.03, pin[1]), (0.0, 1.0, 0.0), part="body", kind="goal")
    m.meta.update(length=round(L, 1), tee=[0.0, 0.0], pin=[round(pin[0], 2), round(pin[1], 2)], green_radius=round(gr, 2),
                  centre_line=[[round(x, 2), round(z, 2)] for x, z in line], hazards=hazards,
                  footprint=[round(x1 - x0, 1), round(z1 - z0, 1)], bounds=[x0, z0, x1, z1], trees=trees)
    return m


def _x_at(line, z):
    for (ax, az), (bx, bz) in zip(line, line[1:]):
        if az <= z <= bz:
            return ax + (bx - ax) * (z - az) / max(1e-6, bz - az)
    return line[-1][0]


def hole_clips(variant, seed=0, **params):
    return asm.joint_clips(lambda: hole(variant, seed, **params), 8, 6, "wind")


# --------------------------------------------------------------------------- minigolf

MINIGOLF = rules.MINI


def _wedge(m, x0, z0, x1, z1, foot, near, far, top, side, sides="nfew"):
    """A block over (x0, z0)-(x1, z1) from the height `foot` to a top that goes from `near` (at z0) to `far` (at z1);
    the sides to draw: n(ear), f(ar), e(ast, +x), w(est)."""
    m.poly([(x0, near, z0), (x0, far, z1), (x1, far, z1), (x1, near, z0)], top)
    if "n" in sides:
        m.poly([(x0, foot, z0), (x0, near, z0), (x1, near, z0), (x1, foot, z0)], side)
    if "f" in sides:
        m.poly([(x1, foot, z1), (x1, far, z1), (x0, far, z1), (x0, foot, z1)], side)
    if "e" in sides:
        m.poly([(x1, foot, z0), (x1, near, z0), (x1, far, z1), (x1, foot, z1)], side)
    if "w" in sides:
        m.poly([(x0, foot, z1), (x0, far, z1), (x0, near, z0), (x0, foot, z0)], side)
    return m


def _lane(m, hole):
    """The felt on its planks (over the humps too) and the rails."""
    h = rules.LANE / 2
    cells = hole.cells
    for (i, j), (a, b) in cells.items():
        x, z = i * rules.LANE, j * rules.LANE
        near, far = rules.FELT + a, rules.FELT + b
        open_ = "".join(s for s, c in (("n", (i, j - 1)), ("f", (i, j + 1)), ("e", (i + 1, j)), ("w", (i - 1, j)))
                        if c not in cells or cells[c] != (a, b))
        if any(abs(z - hz) < rz + h for _, hz, _, rz, _ in hole.humps):         # strips over the hump
            n = 10
            for k in range(n):
                z0, z1 = z - h + k * 2 * h / n, z - h + (k + 1) * 2 * h / n
                _wedge(m, x - h, z0, x + h, z1, 0.0, hole.height(x, z0 + 1e-4), hole.height(x, z1 - 1e-4),
                       "minigolf_felt", "planks", "ew")
        else:
            _wedge(m, x - h, z - h, x + h, z + h, 0.0, near, far, "minigolf_felt", "planks", open_)
    for x0, z0, x1, z1, (i, j), side in hole.rails():
        a, b = cells[i, j]
        if side == "n":
            b = a
        elif side == "f":
            a = b
        if side in "nf":                                    # between the side rails where there are any
            x0 += rules.RAIL * ((i - 1, j) not in cells)
            x1 -= rules.RAIL * ((i + 1, j) not in cells)
        y = rules.FELT
        rise = 0.32 if hole.humps and side in "ew" else 0.14
        _wedge(m, x0, z0, x1, z1, y + min(a, b) if a == b else y, y + a + rise, y + b + rise, "mini_bumper",
               "mini_bumper")


def minigolf(variant="straight", seed=0):
    """A minigolf hole on 1.5 m cells, felt at y = 0.08; the tee is at the origin. A seed other than 0 may mirror or
    lengthen it. The windmill's sails and the shuttle's block move in "run". It is made from
    procibattle.golf's mini_hole(variant, seed), which has the walls and slopes to roll a ball over."""
    hole = rules.mini_hole(variant, seed)
    m = _model(f"golf_mini_{variant}_{seed}", "hole", minigolf=variant)
    b = Mesh()
    m.add("body", b)
    clip = None
    felt = rules.FELT
    with uv_density(1.0):
        _lane(b, hole)
        tx, tz = hole.tee
        ex, ez = hole.pin
        ey = hole.height(ex, ez)
        b.merge(box(0.25, 0.005, 0.25, "plastic_black", center=(tx, 0.082, tz)))
        b.merge(cylinder(0.06, 0.06, 0.003, "hole_cup", 10, "y", (ex, ey + 0.001, ez)))
        b.merge(cylinder(0.008, 0.008, 0.8, "plastic_white", 6, "y", (ex, ey + 0.4, ez)))
        b.merge(fin(Mesh(), [(ex, ey + 0.8, ez), (ex, ey + 0.8, ez + 0.25), (ex, ey + 0.62, ez + 0.25),
                            (ex, ey + 0.62, ez)], "golf_flag"))
        if variant == "windmill":
            z = 4.5
            for x0, z0, x1, z1 in hole.blocks:              # either side of the way through, and the tower over it
                b.merge(box(x1 - x0, 0.45, z1 - z0, "plaster", center=((x0 + x1) / 2, felt + 0.225, z)))
            b.merge(box(1.6, 1.55, 1.2, "plaster", center=(0.0, felt + 1.225, z), top=(0.7, 0.7)))
            for sx in (-1, 1):
                b.merge(box(0.05, 0.45, 1.24, "dark_wood", center=(sx * 0.27, felt + 0.225, z)))
            b.merge(box(0.6, 0.06, 1.26, "dark_wood", center=(0.0, felt + 0.48, z)))
            b.merge(box(1.3, 0.6, 1.0, "roof_tile", center=(0.0, 2.38, z), top=(0.05, 1.0)))
            sails = Mesh()
            for k in range(4):
                sail = box(0.3, 1.15, 0.03, "windmill_sail", center=(0.0, 0.7, 0.0))
                sails.merge(sail.transformed(rot_z(k * TAU / 4)))
            sails.merge(cylinder(0.08, 0.08, 0.1, "dark_wood", 8, "z"))
            m.add("sails", sails, (0.0, felt + 1.31, hole.movers[0]["z"]), parent="body")
            H.joint(m, "sails", "z", 0.0, TAU, spin=TAU / 4)
            clip = "run"
        elif variant == "castle":
            cz = 3.0
            for x0, z0, x1, z1 in hole.blocks:
                s = 1 if x0 > 0 else -1
                b.merge(box(x1 - x0, 1.4, z1 - z0, "stone", center=((x0 + x1) / 2, felt + 0.7, cz)))
                b.merge(cylinder(0.4, 0.4, 1.9, "stone", 8, "y", (s * 1.1, 1.0, cz)))
                b.merge(S.lathe([(0.48, 0.0), (0.0, 0.8)], 8, "roof_tile"), translate(s * 1.1, 1.95, cz))
            b.merge(box(0.6, 0.8, 1.18, "stone", center=(0.0, 1.08, cz)))
            for k in range(-2, 3):
                b.merge(box(0.14, 0.16, 1.16, "stone", center=(k * 0.28, 1.56, cz)))
            b.merge(box(0.5, 0.5, 0.04, "cloth_red", center=(0.0, 1.14, cz - 0.62)))
        elif variant == "chicane":
            for x0, z0, x1, z1 in hole.blocks:
                b.merge(box(x1 - x0, 0.22, z1 - z0, "brick", center=((x0 + x1) / 2, felt + 0.11, (z0 + z1) / 2)))
        for x, z, r in hole.posts:
            b.merge(cylinder(r, r, 0.3, "paint_red", 10, "y", (x, felt + 0.15, z)))
            b.merge(cylinder(r * 1.25, r * 1.25, 0.06, "plastic_white", 10, "y", (x, felt + 0.32, z)))
        for ax, az, bx, bz in hole.boards:                  # the corner behind the board, filled in
            cx, cz = (ax, bz) if abs(ax) > abs(bx) else (bx, az)
            y = felt + 0.14
            b.poly([(ax, y, az), (cx, y, cz), (bx, y, bz)], "mini_bumper", outward=(cx, 0.0, cz))
            b.poly([(ax, felt, az), (bx, felt, bz), (bx, y, bz), (ax, y, az)], "mini_bumper", outward=(cx, y, cz))
        for mv in hole.movers:
            if mv["kind"] == "slider":
                block = box(mv["half"] * 2, 0.24, mv["deep"] * 2, "paint_red", center=(0.0, 0.13, 0.0))
                block.merge(box(mv["half"] * 1.6, 0.06, mv["deep"] * 1.4, "plastic_white", center=(0.0, 0.28, 0.0)))
                m.add("slider", block, (0.0, felt, mv["z"]), parent="body")
                H.joint(m, "slider", "x", -mv["swing"], mv["swing"], kind="slide")
                clip = "run"
    if variant == "ramp":
        m.meta["upper"] = 0.48
    asm.add_socket(m, "tee", (tx, felt, tz), (0.0, 0.0, 1.0), part="body", kind="spawn")
    asm.add_socket(m, "cup", (ex, ey, ez), (0.0, 1.0, 0.0), part="body", kind="goal")
    m.meta.update(par=hole.par, cells=[list(c) for c in hole.path], cell=rules.LANE, clip=clip)
    return meta_size(m)


def minigolf_clips(variant, seed=0):
    build = lambda: minigolf(variant, seed)  # noqa: E731
    return asm.joint_clips(build, 8, 8, "run") if build().meta.get("clip") else H.idle(build)


# --------------------------------------------------------------------------- gear

GEAR = ["ball", "tee", "driver", "iron", "wedge", "putter", "bag", "flagstick", "ball_washer", "tee_marker",
        "yardage_post", "rake", "bench", "ball_bucket"]


def gear(variant="ball", seed=0):
    """Golf gear at real size, standing on y = 0 (a club lies along +y,
    its head at the bottom and its face toward +z)."""
    rng = _rng("gear", variant, seed)
    m = _model(f"golf_{variant}_{seed}", "item", item=variant)
    b = Mesh()
    m.add("body", b)
    with uv_density(8.0):
        if variant == "ball":
            b.merge(sphere(BALL, "golf_ball", 4, 10, (0.0, BALL, 0.0)))
            m.meta["radius"] = BALL
        elif variant == "tee":
            b.merge(S.lathe([(0.0, 0.0), (0.003, 0.01), (0.0035, 0.045), (0.011, 0.053), (0.0, 0.054)], 8,
                            rng.pick(["oak", "plastic_white", "plastic_red"])))
        elif variant in ("driver", "iron", "wedge", "putter"):
            L = {"driver": 1.15, "iron": 0.95, "wedge": 0.9, "putter": 0.86}[variant]
            b.merge(cylinder(0.0065, 0.0045, L - 0.27, "steel", 6, "y", (0.0, 0.04 + (L - 0.27) / 2, 0.0)))
            b.merge(cylinder(0.011, 0.009, 0.27, "grip_rubber", 8, "y", (0.0, L - 0.135, 0.0)))
            if variant == "driver":
                head = sphere(0.055, "paint_black", 3, 10, (0.04, 0.03, 0.0), (1.1, 0.6, 1.0))
            elif variant == "putter":
                head = box(0.1, 0.03, 0.025, "club_head", center=(0.05, 0.015, 0.0))
            else:
                loft = 0.35 if variant == "iron" else 0.9
                head = box(0.075, 0.05, 0.012, "club_head", center=(0.04, 0.025, 0.0)).transformed(rot_x(-loft * 0.6))
            b.merge(head)
            asm.add_socket(m, "grip", (0.0, L - 0.12, 0.0), (0.0, 1.0, 0.0), part="body", kind="hand")
            asm.add_socket(m, "face", (0.05, 0.025, 0.02), (0.0, 0.0, 1.0), part="body", kind="hit")
            m.meta.update(club=variant, length=L, carry={"driver": 220, "iron": 150, "wedge": 90, "putter": 0}[variant],
                          loft={"driver": 10, "iron": 30, "wedge": 56, "putter": 3}[variant])
        elif variant == "bag":
            b.merge(cylinder(0.14, 0.13, 0.9, "golf_bag", 12, "y", (0.0, 0.45, 0.0)).transformed(rot_x(0.2)))
            for k in range(6):
                a = TAU * k / 6
                x, z = math.cos(a) * 0.07, math.sin(a) * 0.07
                b.merge(cylinder(0.02, 0.02, 0.25, "grip_rubber", 6, "y", (x, 0.98, z + 0.18)).transformed(rot_x(0.0)))
                b.merge(sphere(0.035, rng.pick(["club_head", "paint_black"]), 2, 6, (x, 1.12, z + 0.2)))
            for sx in (-1, 1):
                b.merge(N.limb([(sx * 0.1, 0.1, -0.1), (sx * 0.25, 0.0, -0.35)], [0.008, 0.008], "metal", 4))
        elif variant == "flagstick":
            b.merge(cylinder(0.012, 0.012, 2.3, "plastic_white", 6, "y", (0.0, 1.15, 0.0)))
            fl = Mesh()
            fin(fl, [(0.0, 0.0, 0.0), (0.0, 0.0, 0.5), (0.0, -0.35, 0.5), (0.0, -0.35, 0.0)], "golf_flag")
            m.add("flag", fl, (0.0, 2.3, 0.0), parent="body")
            H.joint(m, "flag", "y", -0.6, 0.6)
        elif variant == "ball_washer":
            b.merge(cylinder(0.04, 0.04, 0.9, "gunmetal", 6, "y", (0.0, 0.45, 0.0)))
            b.merge(box(0.2, 0.25, 0.12, "plastic_green", center=(0.0, 1.0, 0.0)))
            b.merge(cylinder(0.01, 0.01, 0.25, "steel", 6, "y", (0.0, 1.2, 0.0)))
            b.merge(box(0.1, 0.05, 0.02, "plastic_black", center=(0.0, 1.3, 0.0)))
        elif variant == "tee_marker":
            b.merge(sphere(0.12, rng.pick(["paint_red", "paint_blue", "plastic_white", "paint_yellow"]), 3, 8,
                           (0.0, 0.1, 0.0)))
        elif variant == "yardage_post":
            b.merge(box(0.12, 1.0, 0.12, "white_paint", center=(0.0, 0.5, 0.0)))
            b.merge(box(0.3, 0.3, 0.04, "yardage_post", center=(0.0, 0.85, 0.08)))
            b.merge(box(0.3, 0.3, 0.04, "yardage_post", center=(0.0, 0.85, -0.08)))
        elif variant == "rake":
            b.merge(cylinder(0.015, 0.015, 1.5, "plastic_white", 6, "z", (0.0, 0.03, 0.0)))
            b.merge(box(0.5, 0.04, 0.03, "plastic_black", center=(0.0, 0.03, 0.75)))
            for k in range(10):
                b.merge(box(0.01, 0.03, 0.03, "plastic_black", center=(-0.22 + k * 0.05, 0.015, 0.78)))
        elif variant == "bench":
            b.merge(box(1.5, 0.05, 0.4, "oak", center=(0.0, 0.45, 0.0)))
            b.merge(box(1.5, 0.3, 0.04, "oak", center=(0.0, 0.7, -0.2)))
            for sx in (-0.65, 0.65):
                b.merge(box(0.06, 0.45, 0.4, "iron", center=(sx, 0.22, 0.0)))
        elif variant == "ball_bucket":
            b.merge(S.lathe([(0.12, 0.0), (0.15, 0.25), (0.14, 0.25)], 10, "plastic_green", caps=False))
            b.merge(cylinder(0.12, 0.12, 0.01, "plastic_green", 10, "y", (0.0, 0.005, 0.0)))
            for _ in range(24):
                a, r = rng.uniform(0, TAU), rng.uniform(0.0, 0.12)
                b.merge(sphere(BALL, "golf_ball", 2, 6, (math.cos(a) * r, 0.24 + rng.uniform(0, 0.03), math.sin(a) * r)))
        else:
            raise ValueError(variant)
    return meta_size(m)


def gear_clips(variant, seed=0):
    build = lambda: gear(variant, seed)  # noqa: E731
    return asm.joint_clips(build, 8, 6, "wind") if build().joints else H.idle(build)


# --------------------------------------------------------------------------- vehicles

VEHICLES = ["cart", "utility_cart", "greens_mower"]


def vehicle(variant="cart", seed=0):
    """A cart or mower, front to +z; the wheels turn in "drive" (and the
    mower's reels). meta seats, speed."""
    rng = _rng("vehicle", variant, seed)
    m = _model(f"golf_{variant}_{seed}", "vehicle", vehicle=variant)
    b = Mesh()
    m.add("body", b)
    wheels = []
    with uv_density(1.0):
        if variant in ("cart", "utility_cart"):
            body = rng.pick(["cart_body", "hull_green", "cart_body"])
            b.merge(box(1.2, 0.35, 2.4, "plastic_black", center=(0.0, 0.42, 0.0)))
            b.merge(box(1.2, 0.5, 0.8, body, center=(0.0, 0.7, 0.85), top=(1.0, 0.7)))
            b.merge(box(1.1, 0.1, 0.5, "leather", center=(0.0, 0.75, -0.15)))
            b.merge(box(1.1, 0.5, 0.1, "leather", center=(0.0, 1.0, -0.42)))
            for x, z in ((-0.55, 0.65), (0.55, 0.65), (-0.55, -0.5), (0.55, -0.5)):
                b.merge(cylinder(0.025, 0.025, 1.3, "metal", 6, "y", (x, 1.25, z)))
            b.merge(box(1.3, 0.06, 1.4, body, center=(0.0, 1.92, 0.05)))
            b.merge(box(1.1, 0.6, 0.03, "glass", center=(0.0, 1.45, 0.68)))
            b.merge(cylinder(0.15, 0.15, 0.03, "plastic_black", 10, "y", (0.3, 1.05, 0.5)).transformed(rot_x(0.0)))
            if variant == "cart":
                b.merge(box(0.9, 0.3, 0.5, "plastic_black", center=(0.0, 0.75, -0.95)))
                b.merge(cylinder(0.14, 0.13, 0.9, "golf_bag", 10, "y", (-0.2, 1.2, -1.0)).transformed(rot_x(-0.25)))
                m.meta.update(seats=2, carries="bags")
            else:
                b.merge(box(1.2, 0.35, 1.0, {"default": "metal", "top": "plastic_black"}, center=(0.0, 0.8, -0.85)))
                m.meta.update(seats=2, carries="cargo")
            wheels = [(-0.62, 0.22, 0.8), (0.62, 0.22, 0.8), (-0.62, 0.22, -0.8), (0.62, 0.22, -0.8)]
            r = 0.22
            m.meta["speed"] = 6.5
        elif variant == "greens_mower":
            b.merge(box(1.0, 0.5, 1.2, "plastic_green", center=(0.0, 0.6, 0.0)))
            b.merge(box(0.5, 0.1, 0.5, "leather", center=(0.0, 0.9, -0.2)))
            b.merge(box(0.5, 0.5, 0.06, "leather", center=(0.0, 1.15, -0.45)))
            b.merge(cylinder(0.02, 0.02, 0.6, "metal", 6, "y", (0.0, 1.1, 0.35)))
            b.merge(cylinder(0.16, 0.16, 0.03, "plastic_black", 10, "y", (0.0, 1.4, 0.35)))
            for k, (x, z) in enumerate(((0.0, 0.95), (-0.6, 0.6), (0.6, 0.6))):
                reel = Mesh()
                reel.merge(cylinder(0.12, 0.12, 0.6, "plastic_green", 8, "x"))
                for j in range(5):
                    reel.merge(box(0.6, 0.02, 0.04, "steel", center=(0.0, 0.11, 0.0)).transformed(rot_x(j * TAU / 5)))
                m.add(f"reel_{k}", reel, (x, 0.14, z), parent="body")
                H.joint(m, f"reel_{k}", "x", 0.0, TAU, spin=TAU * 2)
            wheels = [(-0.5, 0.2, -0.45), (0.5, 0.2, -0.45)]
            r = 0.2
            m.meta.update(seats=1, speed=3.0)
        else:
            raise ValueError(variant)
    for i, (x, y, z) in enumerate(wheels):
        wh = cylinder(r, r, 0.18, "rubber", 10, "x")
        wh.merge(cylinder(r * 0.55, r * 0.55, 0.19, "chrome", 8, "x"))
        m.add(f"wheel_{i}", wh, (x, y, z), parent="body")
        H.joint(m, f"wheel_{i}", "x", 0.0, TAU, spin=TAU)
    asm.add_socket(m, "seat", (-0.25, 0.8, -0.15), (0.0, 1.0, 0.0), part="body", kind="seat")
    m.meta["wheels"] = [f"wheel_{i}" for i in range(len(wheels))]
    return meta_size(m)


def vehicle_clips(variant, seed=0):
    return asm.joint_clips(lambda: vehicle(variant, seed), 8, 8, "drive")


# --------------------------------------------------------------------------- buildings

BUILDINGS = ["clubhouse", "pro_shop", "halfway_hut", "range_bay", "cart_shed"]


def building(variant="clubhouse", seed=0):
    """Buildings of the course, front to +z, on a plinth at y = 0."""
    m = _model(f"golf_{variant}_{seed}", "building", building=variant)
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "clubhouse":
            W, D, Hh = 18.0, 10.0, 3.6
            H.floor_slab(b, -W / 2 - 1, -D / 2 - 1, W / 2 + 1, D / 2 + 3.5, 0.0, 0.3, "brick", "flagstone", 2.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.3, 0.3 + Hh, "siding_cream", 2.0)
            H.walls(b, -W / 4, -D / 2, W / 4, D / 2, 0.3 + Hh, 0.3 + Hh * 2, "siding_cream", 2.0)
            H.gable_roof(b, -W / 4, -D / 2, W / 4, D / 2, 0.3 + Hh * 2, 2.2, "shingle", "siding_cream", ridge="x")
            b.merge(box(W + 0.6, 0.2, D + 0.6, "shingle", center=(0.0, 0.3 + Hh + 0.1, 0.0)))
            for k in range(6):
                x = -W / 2 + 1.8 + k * (W - 3.6) / 5
                if abs(x) < 1.5:
                    continue
                H.window(b, (x, 0.3 + 1.7, D / 2), (0.0, 1.0), 1.4, 1.6, "house_window", "white_paint")
            for k in range(3):
                H.window(b, (-W / 4 + 2 + k * (W / 2 - 4) / 2, 0.3 + Hh + 1.7, D / 2), (0.0, 1.0), 1.2, 1.3,
                         "house_window", "white_paint")
            H.door(b, (0.0, 0.3, D / 2), (0.0, 1.0), 1.8, 2.4, "front_door", "white_paint")
            b.merge(box(W, 0.12, 3.2, "planks", center=(0.0, 0.36, D / 2 + 1.6)))       # terrace
            for x in (-W / 2 + 0.3, W / 2 - 0.3, -2.0, 2.0):
                b.merge(cylinder(0.1, 0.1, 2.9, "white_paint", 8, "y", (x, 1.75, D / 2 + 3.0)))
            b.merge(box(W + 0.4, 0.15, 3.4, "awning_green", center=(0.0, 3.25, D / 2 + 1.6)))
            m.meta["floors"] = 2
            asm.add_socket(m, "door", (0.0, 0.3, D / 2 + 0.5), (0.0, 0.0, 1.0), part="body", kind="door")
        elif variant in ("pro_shop", "halfway_hut"):
            W, D, Hh = (8.0, 6.0, 3.2) if variant == "pro_shop" else (4.0, 3.0, 2.8)
            H.floor_slab(b, -W / 2 - 0.5, -D / 2 - 0.5, W / 2 + 0.5, D / 2 + 0.5, 0.0, 0.2, "flagstone", "flagstone", 2.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.2, 0.2 + Hh, "siding_cream" if variant == "pro_shop" else "logs",
                    2.0)
            H.gable_roof(b, -W / 2, -D / 2, W / 2, D / 2, 0.2 + Hh, 1.3, "shingle",
                         "siding_cream" if variant == "pro_shop" else "logs", ridge="x")
            if variant == "pro_shop":
                H.door(b, (-1.5, 0.2, D / 2), (0.0, 1.0), 1.0, 2.2, "front_door", "white_paint")
                H.window(b, (1.4, 1.7, D / 2), (0.0, 1.0), 2.6, 1.6, "house_window", "white_paint")
                b.merge(box(1.4, 1.0, 0.06, "scorecard", center=(-1.5, 2.9, D / 2 + 0.1)))
            else:
                H.window(b, (0.0, 1.6, D / 2), (0.0, 1.0), 2.0, 1.0, "house_window", "white_paint")
                b.merge(box(2.4, 0.08, 0.5, "oak", center=(0.0, 1.05, D / 2 + 0.25)))
                H.awning(b, -1.4, 1.4, D / 2, 2.5, 0.8, 0.3, "awning_green", 0.15)
                m.meta["food"] = True
        elif variant == "range_bay":
            n = 5
            W = n * 3.0
            H.floor_slab(b, -W / 2, -2.0, W / 2, 2.5, 0.0, 0.2, "concrete", "concrete", 2.0)
            for k in range(n + 1):
                x = -W / 2 + k * 3.0
                b.merge(box(0.15, 3.0, 0.15, "white_paint", center=(x, 1.7, 2.3)))
                b.merge(box(0.15, 3.0, 0.15, "white_paint", center=(x, 1.7, -1.9)))
                if 0 < k < n:
                    b.merge(box(0.08, 1.2, 1.5, "plastic_white", center=(x, 0.8, 1.2)))
            b.merge(box(W + 0.6, 0.2, 5.0, "metal", center=(0.0, 3.25, 0.2), top=(1.0, 0.95)))
            for k in range(n):
                x = -W / 2 + 1.5 + k * 3.0
                b.merge(box(1.5, 0.03, 1.5, "driving_mat", center=(x, 0.215, 1.6)))
                asm.place(m, registry.build("golf/gear", "ball_bucket", k), (x + 0.9, 0.2, 1.0), 0.0, name=f"bucket_{k}")
                asm.add_socket(m, f"bay_{k}", (x, 0.23, 1.6), (0.0, 0.0, 1.0), part="body", kind="stand")
            m.meta["bays"] = n
        elif variant == "cart_shed":
            W, D = 12.0, 6.0
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, 0.0, 0.15, "concrete", "concrete", 2.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.15, 3.0, "siding", 2.0, sides="blr")
            b.merge(box(W + 0.4, 0.2, D + 0.6, "metal", center=(0.0, 3.1, 0.0), top=(1.0, 0.9)))
            for k in range(3):
                asm.place(m, registry.build("golf/vehicle", "cart", seed + k), (-3.5 + k * 3.5, 0.15, 0.0), 0.0,
                          name=f"cart_{k}")
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    return meta_size(m)


register("golf", "hole", hole, HOLES, ("golf", "level", "sports"), LAYOUT, clips=hole_clips,
         params={"length": Param(0.0, 0.0, 600.0, "tee to pin in metres (0: one for the par)")},
         doc="a par 3, 4 or 5, a dogleg either way and an island green, from tee to flag")
register("golf", "minigolf", minigolf, MINIGOLF, ("golf", "level", "minigolf"), LAYOUT, clips=minigolf_clips,
         doc="minigolf holes: straight, an L, a zigzag, a windmill, a ramp, a castle, posts, humps, a chicane, a "
             "hairpin, a roundabout, a bank shot and a shuttle")
register("golf", "gear", gear, GEAR, ("golf", "item", "prop"), LAYOUT, clips=gear_clips,
         doc="a ball, a tee, clubs, a bag, a flagstick, a ball washer, markers, a rake, a bench and range balls")
register("golf", "vehicle", vehicle, VEHICLES, ("golf", "vehicle"), LAYOUT, clips=vehicle_clips,
         doc="a golf cart, a utility cart and a greens mower")
register("golf", "building", building, BUILDINGS, ("golf", "building"), LAYOUT,
         doc="a clubhouse, a pro shop, a halfway hut, a driving range bay and a cart shed")
