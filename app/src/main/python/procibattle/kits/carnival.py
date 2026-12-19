"""The carnival kit: a travelling fair and its circus. Rides that turn (a
carousel whose horses rise and fall, a ferris wheel whose cabins hang
level, a swing ride, spinning teacups, a drop tower and a helter skelter);
stalls along the midway (a ticket booth, food, candy floss, ring toss, a
shooting gallery, a strength tester, a fortune teller and a prize stall);
tents (the big top, a small tent, a sideshow tent and a circus wagon);
props (balloons, bunting that runs on, lamp posts, benches, a popcorn
cart, a bin, piles of prizes, toffee apples, a circus pedestal and a hoop
of fire); ground tiles; and patches: a midway, a fairground and a circus.
On the "pennant" atlas, which the age of sail kit shares.

Rides turn in their "run" clip; the shooting gallery's targets and the
strength tester's puck move in theirs. Everything faces +z.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import fin, floor, meta_size, torus

LAYOUT = "pennant"
TAU = N.TAU
BRIGHT = ["cloth_red", "cloth_blue", "cloth_yellow", "cloth_purple", "paint_green", "cloth_white"]


def _rng(*key):
    return N.rng_for("carnival", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _line(m, a, b, r=0.02, mat="rope"):
    m.merge(N.limb([a, b], [r, r], mat, 3))


def _bulbs(m, pts, r=0.06):
    """A string of lit bulbs along a polyline."""
    for a, b in zip(pts, pts[1:]):
        _line(m, a, b, 0.012, "iron")
        for k in range(3):
            t = k / 3
            m.merge(sphere(r, "bulb_string", 2, 5, tuple(a[i] + (b[i] - a[i]) * t for i in range(3))))


def _cone_roof(r, y, h, mat, sides=16, eave=0.5):
    """A striped tent roof: a cone from radius r at y up to a point, with a
    scalloped valance hanging round its edge."""
    m = S.lathe([(r, 0.0), (r * 0.08, h * 0.92), (0.0, h)], sides, mat, center=(0.0, y, 0.0), caps=False)
    for k in range(sides):
        a0, a1 = TAU * k / sides, TAU * (k + 1) / sides
        am = (a0 + a1) / 2
        p0 = (math.cos(a0) * r, y, math.sin(a0) * r)
        p1 = (math.cos(a1) * r, y, math.sin(a1) * r)
        pm = (math.cos(am) * r * 0.99, y - eave, math.sin(am) * r * 0.99)
        fin(m, [p0, p1, pm], mat)
    return m


# --------------------------------------------------------------------------- rides

RIDES = ["carousel", "ferris_wheel", "swing_ride", "teacups", "drop_tower", "helter_skelter"]


def ride(variant="carousel", seed=0):
    """Fair rides (see the module doc). meta["seats"] counts the riders a
    ride takes; a "board" socket is where they get on."""
    rng = _rng("ride", variant, seed)
    m = _model(f"carnival_{variant}_{seed}", "ride", ride=variant)
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "carousel":
            R = 5.0
            b.merge(S.lathe([(R + 0.3, 0.0), (R + 0.3, 0.45), (0.0, 0.45)], 20, "midway_paint"))
            for k in range(3):                                          # steps up
                b.merge(box(1.6, 0.15, 0.3, "planks", center=(0.0, 0.08 + k * 0.15, R + 0.75 - k * 0.3)))
            deck = Mesh()
            deck.merge(S.lathe([(R, 0.0), (R, 0.12), (0.0, 0.12)], 20, "planks"))
            deck.merge(S.lathe([(0.9, 0.12), (0.9, 4.2), (0.0, 4.2)], 12, "mirror"))
            deck.merge(_cone_roof(R + 0.3, 4.3, 2.2, "big_top", 20, 0.0))
            deck.merge(S.lathe([(R + 0.3, 3.7), (R + 0.3, 4.3)], 20, "marquee_lights", caps=False))
            deck.merge(cylinder(0.08, 0.02, 0.8, "trim_gold", 6, "y", (0.0, 6.8, 0.0)))
            m.add("deck", deck, (0.0, 0.45, 0.0), parent="body")
            H.joint(m, "deck", "y", 0.0, TAU, spin=TAU / 8)
            n = 8
            for k in range(n):
                a = TAU * (k + 0.5) / n
                for ring, rr in enumerate((R * 0.78, R * 0.5)):
                    x, z = math.cos(a + ring * 0.4) * rr, math.sin(a + ring * 0.4) * rr
                    deck.merge(cylinder(0.04, 0.04, 3.7, "trim_gold", 6, "y", (x, 2.0, z)))
                    horse = Mesh()
                    coat = rng.pick(["carousel_paint", "carousel_paint", "cloth_white", "paint_black"])
                    horse.merge(box(0.35, 0.4, 1.1, coat, center=(0.0, 0.0, 0.0)))                 # barrel
                    horse.merge(box(0.2, 0.55, 0.25, coat, center=(0.0, 0.35, 0.55)).transformed(rot_x(-0.3)))
                    horse.merge(box(0.22, 0.22, 0.45, coat, center=(0.0, 0.6, 0.78)))                # head
                    for lx in (-0.12, 0.12):
                        for lz, tilt in ((0.4, -0.6), (-0.4, 0.5)):
                            horse.merge(box(0.08, 0.5, 0.08, coat, center=(lx, -0.3, lz)).transformed(rot_x(tilt)))
                    horse.merge(box(0.38, 0.06, 0.35, "velvet", center=(0.0, 0.22, -0.05)))          # saddle
                    horse.merge(box(0.06, 0.4, 0.3, "trim_gold", center=(0.0, 0.5, 0.5)))           # mane
                    name = f"horse_{k}_{ring}"
                    m.add(name, horse.transformed(rot_y(-(a + ring * 0.4))), (x, 1.2, z), parent="deck")
                    H.joint(m, name, "y", -0.25, 0.25, kind="slide")
            m.meta["seats"] = 2 * n
            asm.add_socket(m, "board", (0.0, 0.0, R + 1.0), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-R, 0.0, -R), (R, 4.5, R))
        elif variant == "ferris_wheel":
            Rw, hub = 9.0, 10.5
            for sx in (-1, 1):                                          # A-frames each side
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.6, 0.0, sz * 4.2), (sx * 1.2, hub, 0.0)], [0.22, 0.16], "ferris_paint", 6))
                b.merge(N.limb([(sx * 1.5, 4.0, -2.6), (sx * 1.5, 4.0, 2.6)], [0.1, 0.1], "ferris_paint", 5))
            b.merge(cylinder(0.25, 0.25, 2.8, "iron", 10, "x", (0.0, hub, 0.0)))
            b.merge(box(3.6, 0.3, 9.0, "midway_paint", center=(0.0, 0.15, 0.0)))
            b.merge(box(2.0, 1.2, 1.4, "ticket_sign", center=(2.8, 0.6, 3.4)))               # the operator's box
            wheel = Mesh()
            for sx in (-0.7, 0.7):
                wheel.merge(torus(Rw, 0.12, "ferris_paint", 24, 6).transformed(rot_z(math.pi / 2)), translate(sx, 0.0, 0.0))
                wheel.merge(torus(Rw * 0.55, 0.08, "ferris_paint", 16, 5).transformed(rot_z(math.pi / 2)),
                            translate(sx, 0.0, 0.0))
            n = 12
            for k in range(n):
                a = TAU * k / n
                for sx in (-0.7, 0.7):
                    wheel.merge(N.limb([(sx, 0.0, 0.0), (sx, math.sin(a) * Rw, math.cos(a) * Rw)], [0.07, 0.06],
                                       "ferris_paint", 4))
                p = (0.0, math.sin(a) * Rw, math.cos(a) * Rw)
                wheel.merge(cylinder(0.05, 0.05, 1.6, "iron", 5, "x", p))
                a1 = TAU * (k + 1) / n
                _bulbs(wheel, [(0.8, math.sin(a) * Rw, math.cos(a) * Rw), (0.8, math.sin(a1) * Rw, math.cos(a1) * Rw)], 0.07)
            m.add("wheel", wheel, (0.0, hub, 0.0), parent="body")
            H.joint(m, "wheel", "x", 0.0, TAU, spin=TAU / n)
            for k in range(n):                                          # cabins hang from the rim and stay level
                a = TAU * k / n
                cab = Mesh()
                col = BRIGHT[k % 5]
                cab.merge(box(1.2, 0.08, 1.1, col, center=(0.0, -1.5, 0.0)))
                cab.merge(box(1.2, 0.55, 0.08, col, center=(0.0, -1.2, 0.52)))
                cab.merge(box(1.2, 0.55, 0.08, col, center=(0.0, -1.2, -0.52)))
                cab.merge(box(0.08, 0.55, 1.1, col, center=(0.6, -1.2, 0.0)))
                cab.merge(box(0.08, 0.55, 1.1, col, center=(-0.6, -1.2, 0.0)))
                cab.merge(box(1.0, 0.12, 0.3, "velvet", center=(0.0, -1.3, -0.3)))
                cab.merge(_cone_roof(0.8, -0.35, 0.35, "umbrella_stripes", 8, 0.0))
                for sx in (-0.5, 0.5):
                    _line(cab, (sx, 0.0, 0.0), (sx, -0.95, 0.0), 0.025, "iron")
                name = f"cabin_{k}"
                m.add(name, cab, (0.0, math.sin(a) * Rw, math.cos(a) * Rw), parent="wheel")
                H.joint(m, name, "x", 0.0, TAU, spin=-TAU / n)
            m.meta["seats"] = 2 * n
            asm.add_socket(m, "board", (0.0, 0.3, 4.6), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-1.8, 0.0, -4.5), (1.8, 0.3, 4.5))
        elif variant == "swing_ride":
            b.merge(S.lathe([(2.2, 0.0), (2.2, 0.5), (0.6, 0.6), (0.0, 0.6)], 16, "midway_paint"))
            b.merge(S.lathe([(0.45, 0.5), (0.35, 7.5), (0.0, 7.5)], 12, "candy_stripe"))
            crown = Mesh()
            crown.merge(_cone_roof(4.2, 0.0, 1.6, "big_top", 16, 0.4))
            crown.merge(S.lathe([(4.2, -0.4), (4.2, 0.0)], 16, "marquee_lights", caps=False))
            crown.merge(sphere(0.3, "trim_gold", 3, 8, (0.0, 1.8, 0.0)))
            n = 12
            for k in range(n):
                a = TAU * k / n
                top = (math.cos(a) * 3.6, -0.3, math.sin(a) * 3.6)
                seat = (math.cos(a) * 5.2, -4.6, math.sin(a) * 5.2)          # flung out as it turns
                for off in (-0.2, 0.2):
                    o = (-math.sin(a) * off, 0.0, math.cos(a) * off)
                    _line(crown, (top[0] + o[0], top[1], top[2] + o[2]), (seat[0] + o[0], seat[1] + 0.5, seat[2] + o[2]),
                          0.015, "chrome")
                chair = box(0.5, 0.1, 0.45, BRIGHT[k % 5], center=(0.0, 0.0, 0.0))
                chair.merge(box(0.5, 0.45, 0.06, BRIGHT[k % 5], center=(0.0, 0.25, -0.2)))
                crown.merge(chair.transformed(rot_y(-a + math.pi / 2)), translate(*seat))
            m.add("crown", crown, (0.0, 7.2, 0.0), parent="body")
            H.joint(m, "crown", "y", 0.0, TAU, spin=TAU / n)
            m.meta["seats"] = n
            asm.add_socket(m, "board", (0.0, 0.0, 6.0), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-2.2, 0.0, -2.2), (2.2, 7.5, 2.2))
        elif variant == "teacups":
            R = 5.0
            b.merge(S.lathe([(R + 0.3, 0.0), (R + 0.3, 0.3), (0.0, 0.3)], 20, "checker"))
            for k in range(10):                                         # a low fence round it
                a = TAU * k / 10
                b.merge(cylinder(0.05, 0.05, 0.9, "trim_gold", 5, "y", (math.cos(a) * (R + 0.6), 0.45, math.sin(a) * (R + 0.6))))
            b.merge(torus(R + 0.6, 0.05, "trim_gold", 20, 4, 0.9))
            plate = Mesh()
            plate.merge(S.lathe([(R - 0.2, 0.0), (R - 0.2, 0.1), (0.0, 0.1)], 20, "midway_paint"))
            plate.merge(S.lathe([(0.6, 0.1), (0.5, 1.2), (0.9, 1.4), (0.0, 1.5)], 12, "carousel_paint"))   # a teapot
            plate.merge(sphere(0.12, "trim_gold", 2, 6, (0.0, 1.6, 0.0)))
            m.add("plate", plate, (0.0, 0.3, 0.0), parent="body")
            H.joint(m, "plate", "y", 0.0, TAU, spin=TAU / 6)
            for k in range(6):
                a = TAU * k / 6
                cup = S.lathe([(0.5, 0.0), (0.75, 0.25), (0.85, 0.9), (0.78, 0.9), (0.68, 0.3), (0.0, 0.3)], 14,
                              BRIGHT[k % 5], follow=True)
                cup.merge(S.lathe([(0.5, 0.0), (0.75, 0.25), (0.85, 0.9)], 14, "carousel_paint", caps=False))
                cup.merge(N.limb([(0.85, 0.75, 0.0), (1.1, 0.6, 0.0), (0.85, 0.3, 0.0)], [0.05, 0.05, 0.05], "carousel_paint", 4))
                cup.merge(cylinder(0.12, 0.12, 0.6, "chrome", 6, "y", (0.0, 0.6, 0.0)))
                cup.merge(cylinder(0.25, 0.25, 0.05, "chrome", 8, "y", (0.0, 0.92, 0.0)))   # the wheel to spin it
                name = f"cup_{k}"
                m.add(name, cup, (math.cos(a) * R * 0.62, 0.1, math.sin(a) * R * 0.62), parent="plate")
                H.joint(m, name, "y", 0.0, TAU, spin=-TAU)
            m.meta["seats"] = 24
            asm.add_socket(m, "board", (0.0, 0.0, R + 1.0), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-R, 0.0, -R), (R, 0.3, R))
        elif variant == "drop_tower":
            h = 28.0
            b.merge(box(5.0, 0.4, 5.0, "midway_paint", center=(0.0, 0.2, 0.0)))
            b.merge(H.lattice_tower(h, 2.4, 1.6, "ferris_paint", bays=8, leg=0.16, lace=0.06), translate(0.0, 0.4, 0.0))
            b.merge(_cone_roof(1.4, h + 0.4, 1.4, "big_top", 8, 0.2))
            b.merge(S.lathe([(1.2, h - 0.6), (1.2, h + 0.4)], 8, "marquee_lights", caps=False))
            car = Mesh()
            car.merge(S.lathe([(2.2, 0.0), (2.2, 0.4), (1.0, 0.4), (1.0, 0.0)], 12, "ticket_sign", follow=True, caps=False))
            car.merge(S.lathe([(2.2, 0.0), (1.0, 0.0)], 12, "iron", caps=False))
            for k in range(8):
                a = TAU * (k + 0.5) / 8
                seat = box(0.55, 0.9, 0.35, "velvet", center=(0.0, 0.65, 0.0))
                seat.merge(box(0.55, 0.1, 0.45, "velvet", center=(0.0, 0.2, 0.25)))
                seat.merge(N.limb([(-0.25, 1.0, 0.0), (-0.25, 1.0, 0.35), (-0.25, 0.4, 0.4)], [0.03] * 3, "chrome", 4))
                car.merge(seat.transformed(rot_y(math.pi / 2 - a)), translate(math.cos(a) * 1.7, 0.4, math.sin(a) * 1.7))
            m.add("car", car, (0.0, 1.0, 0.0), parent="body")
            H.joint(m, "car", "y", 0.0, h - 4.0, kind="slide")
            m.meta["seats"] = 8
            asm.add_socket(m, "board", (0.0, 0.0, 3.0), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-2.5, 0.0, -2.5), (2.5, h, 2.5))
        elif variant == "helter_skelter":
            h = 11.0
            b.merge(S.lathe([(2.0, 0.0), (1.6, h), (0.0, h)], 12, "candy_stripe"))
            b.merge(_cone_roof(2.0, h, 2.6, "big_top", 12, 0.3))
            b.merge(cylinder(0.04, 0.04, 1.6, "iron", 4, "y", (0.0, h + 3.2, 0.0)))
            _flag = [(0.0, h + 4.0, 0.0), (0.0, h + 4.0, 1.0), (0.0, h + 3.5, 0.0)]
            fin(b, _flag, "cloth_red")
            pts, rails = [], []
            turns, steps = 2.25, 54
            for k in range(steps + 1):                                   # the slide spiralling down
                t = k / steps
                a = TAU * turns * t + math.pi / 2
                y = h - 0.8 - (h - 1.4) * t
                r = 2.0 - 0.4 * (1 - t) + 0.75
                pts.append((math.cos(a) * r, y, math.sin(a) * r))
                rails.append((math.cos(a) * (r + 0.75), y + 0.3, math.sin(a) * (r + 0.75)))
            for k in range(steps):
                a0, a1 = pts[k], pts[k + 1]
                for p, q in ((a0, a1),):
                    i0 = (p[0] * 0.72, p[1], p[2] * 0.72)
                    i1 = (q[0] * 0.72, q[1], q[2] * 0.72)
                    o0 = (p[0] * 1.27, p[1], p[2] * 1.27)
                    o1 = (q[0] * 1.27, q[1], q[2] * 1.27)
                    fin(b, [i0, o0, o1, i1], "midway_paint")
            b.merge(N.limb(rails, [0.05] * len(rails), "trim_gold", 4))
            b.merge(box(1.4, 0.3, 1.6, "hay", center=(pts[-1][0] * 1.1, 0.15, pts[-1][2] * 1.1)))   # the mat
            H.door(b, (0.0, 0.0, 1.95), (0.0, 1.0), 0.9, 2.0, "dark_wood", "trim_gold", 0.08)
            m.meta["seats"] = 1
            asm.add_socket(m, "board", (0.0, 0.0, 2.6), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-2.0, 0.0, -2.0), (2.0, h, 2.0))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b, -0.05)
    meta_size(m)
    return m


def ride_clips(variant, seed=0):
    build = lambda: ride(variant, seed)  # noqa: E731
    return asm.joint_clips(build, 8, 8, "run")


# --------------------------------------------------------------------------- stalls

STALLS = ["ticket_booth", "food_stall", "candy_floss_stall", "ring_toss", "shooting_gallery", "strength_tester",
          "fortune_teller", "prize_stall"]


def _booth(b, w, d, h, roof, rng, sign=True):
    """A wooden stall open at the front (+z): back and side walls, a counter,
    a striped awning and a sign board on top."""
    paint = "midway_paint"
    H.floor_slab(b, -w / 2, -d / 2, w / 2, d / 2, -0.05, 0.15, "planks", "planks", 1.0)
    b.merge(box(w, h, 0.1, paint, center=(0.0, h / 2, -d / 2 + 0.05)))
    for sx in (-1, 1):
        b.merge(box(0.1, h, d, paint, center=(sx * (w / 2 - 0.05), h / 2, 0.0)))
    b.merge(box(w, 1.0, 0.2, paint, center=(0.0, 0.5, d / 2 - 0.1)))
    b.merge(box(w + 0.1, 0.06, 0.45, "planks", center=(0.0, 1.03, d / 2 - 0.1)))
    for sx in (-1, 1):
        b.merge(box(0.1, h - 1.0, 0.1, "trim_gold", center=(sx * (w / 2 - 0.05), 1.0 + (h - 1.0) / 2, d / 2 - 0.05)))
    b.merge(box(w, 0.08, d, paint, center=(0.0, h, 0.0)))
    H.awning(b, -w / 2 - 0.1, w / 2 + 0.1, d / 2, h + 0.1, 0.7, 0.2, roof, 0.15)
    if sign:
        b.merge(box(w * 0.9, 0.9, 0.08, "booth_sign", center=(0.0, h + 0.6, d / 2 - 0.1)))
        _bulbs(b, [(-w / 2, h + 1.1, d / 2 - 0.04), (w / 2, h + 1.1, d / 2 - 0.04)], 0.05)


def stall(variant="ticket_booth", seed=0):
    """Midway stalls (see the module doc). Games have a "play" socket at the
    counter and meta["game"]."""
    rng = _rng("stall", variant, seed)
    m = _model(f"carnival_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    roof = rng.pick(["stripes_red", "stripes_blue"])
    W, D, Hh = 3.2, 2.0, 3.0
    with uv_density(1.0):
        if variant == "ticket_booth":
            W, D = 1.8, 1.6
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, -0.05, 0.2, "planks", "planks", 1.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.2, 1.1, "carousel_paint", 1.0)
            for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                b.merge(box(0.12, 1.4, 0.12, "trim_gold", center=(sx * (W / 2 - 0.06), 1.8, sz * (D / 2 - 0.06))))
            b.merge(box(W - 0.1, 1.3, D - 0.1, "glass", center=(0.0, 1.8, 0.0)))
            b.merge(box(W, 0.6, D, "marquee_lights", center=(0.0, 2.8, 0.0)))
            b.merge(S.lathe([(W * 0.72, 0.0), (0.0, 1.0)], 4, "big_top", center=(0.0, 3.1, 0.0), phase=math.pi / 4))
            b.merge(sphere(0.12, "trim_gold", 2, 6, (0.0, 4.15, 0.0)))
            b.merge(box(1.4, 0.6, 0.05, "ticket_sign", center=(0.0, 0.65, D / 2 + 0.03)))
            m.meta["game"] = "tickets"
        elif variant == "strength_tester":
            W, D = 1.6, 2.0
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, -0.05, 0.15, "planks", "midway_paint", 1.0)
        else:
            _booth(b, W, D, Hh, roof, rng, sign=variant != "fortune_teller")
        if variant == "food_stall":
            b.merge(box(0.8, 0.9, 0.6, "glass", center=(-0.7, 1.5, 0.3)))        # the popcorn machine
            b.merge(box(0.76, 0.5, 0.56, "popcorn", center=(-0.7, 1.3, 0.3)))
            b.merge(box(0.84, 0.12, 0.64, "paint_red", center=(-0.7, 2.0, 0.3)))
            for k in range(5):
                x = 0.3 + k * 0.25
                b.merge(S.lathe([(0.06, 0.0), (0.09, 0.22)], 6, "stripes_red", caps=False), translate(x, 1.06, 1.0))
                b.merge(sphere(0.09, "popcorn", 2, 5, (x, 1.3, 1.0)))
            m.meta["food"] = "popcorn"
        elif variant == "candy_floss_stall":
            b.merge(S.lathe([(0.35, 0.0), (0.5, 0.35), (0.0, 0.35)], 12, "chrome", follow=False), translate(0.0, 1.06, 0.2))
            b.merge(N.blob((0.0, 1.55, 0.2), 0.35, "candy_floss", rng, (1.2, 0.8, 1.2), 0.2))
            for k in range(6):
                x = -1.2 + k * 0.45
                b.merge(cylinder(0.015, 0.015, 0.35, "wood_light", 4, "y", (x, 1.95, -0.9)))
                b.merge(N.blob((x, 2.25, -0.9), 0.17, "candy_floss", rng, (1.0, 1.2, 1.0), 0.15))
            for k in range(4):
                b.merge(sphere(0.08, "toffee_apple", 2, 6, (0.8 + k * 0.18, 1.14, 1.0)))
            m.meta["food"] = "candy_floss"
        elif variant == "ring_toss":
            for row in range(3):                                         # tiers of bottles
                y = 1.1 + row * 0.35
                b.merge(box(W - 0.5, 0.06, 0.35, "planks", center=(0.0, y, -0.4 - row * 0.3)))
                for k in range(7 - row):
                    x = -1.2 + (row * 0.2) + k * 0.4
                    b.merge(S.lathe([(0.05, 0.0), (0.05, 0.16), (0.02, 0.24), (0.02, 0.3)], 6,
                                    rng.pick(["glass", "paint_green", "lamp_amber"])), translate(x, y + 0.03, -0.4 - row * 0.3))
            for k in range(5):
                b.merge(torus(0.13, 0.025, rng.pick(BRIGHT), 10, 4).transformed(rot_x(0.0)), translate(-1.0 + k * 0.2, 1.1, 1.0))
            m.meta["game"] = "ring_toss"
        elif variant == "shooting_gallery":
            b.merge(box(W - 0.3, Hh - 1.1, 0.04, "painted_backdrop", center=(0.0, 1.1 + (Hh - 1.1) / 2, -D / 2 + 0.12)))
            targets = Mesh()
            for k in range(6):
                x = -1.5 + k * 0.6
                targets.merge(cylinder(0.18, 0.18, 0.04, "target", 12, "z", (x, 0.0, 0.0)))
                targets.merge(box(0.04, 0.3, 0.04, "iron", center=(x, -0.3, 0.0)))
            targets.merge(box(W - 0.4, 0.05, 0.08, "iron", center=(0.0, -0.45, 0.0)))
            m.add("targets", targets, (0.0, 1.6, -0.5), parent="body")
            H.joint(m, "targets", "x", -0.3, 0.3, kind="slide")
            for x in (-0.6, 0.6):                                          # rifles chained to the counter
                gun = box(0.06, 0.08, 0.8, "dark_wood", center=(0.0, 0.0, 0.0))
                gun.merge(cylinder(0.02, 0.02, 0.5, "iron", 5, "z", (0.0, 0.03, -0.55)))
                b.merge(gun.transformed(rot_y(0.2 * x)), translate(x, 1.12, 0.9))
            m.meta["game"] = "shooting"
        elif variant == "strength_tester":
            b.merge(box(0.5, 6.0, 0.3, "candy_stripe", center=(0.0, 3.6, -0.8)))      # the scale
            b.merge(cylinder(0.03, 0.03, 6.0, "chrome", 5, "y", (0.0, 3.6, -0.6)))
            b.merge(S.lathe([(0.0, 0.0), (0.25, 0.1), (0.3, 0.25), (0.0, 0.3)], 10, "trim_gold"), translate(0.0, 6.6, -0.6))
            b.merge(box(0.9, 0.25, 0.9, "rubber", center=(0.0, 0.27, 0.3)))
            for sx in (-1, 1):
                b.merge(N.limb([(sx * 0.3, 0.15, -0.8), (0.0, 1.8, -0.75)], [0.04, 0.03], "iron", 4))
            b.merge(cylinder(0.25, 0.25, 0.08, "target", 10, "y", (0.0, 0.42, 0.3)))
            puck = Mesh()
            puck.merge(box(0.2, 0.15, 0.12, "paint_red", center=(0.0, 0.0, 0.0)))
            m.add("puck", puck, (0.0, 0.8, -0.55), parent="body")
            H.joint(m, "puck", "y", 0.0, 5.6, kind="slide")
            mallet = box(0.35, 0.2, 0.2, "dark_wood", center=(0.0, 0.0, 0.0))
            mallet.merge(cylinder(0.03, 0.03, 1.0, "wood_light", 5, "y", (0.0, -0.5, 0.0)))
            b.merge(mallet.transformed(rot_z(0.3)), translate(0.8, 1.1, 0.6))
            b.merge(box(1.6, 0.7, 0.08, "booth_sign", center=(0.0, 7.2, -0.75)))
            m.meta["game"] = "strength"
        elif variant == "fortune_teller":
            for sx in (-1, 1):                                            # velvet curtains drawn back
                fin(b, [(sx * 1.55, 1.05, 1.1), (sx * 1.55, Hh, 1.15), (sx * 0.9, Hh, 1.15), (sx * 1.3, 1.05, 1.05)], "velvet")
            b.merge(box(W - 0.3, Hh - 1.1, 0.04, "harlequin", center=(0.0, 1.1 + (Hh - 1.1) / 2, -D / 2 + 0.12)))
            b.merge(box(1.0, 0.75, 0.7, "velvet", center=(0.0, 0.53, 0.0)))
            b.merge(cylinder(0.12, 0.08, 0.08, "trim_gold", 8, "y", (0.0, 0.94, 0.0)))
            b.merge(sphere(0.2, "fortune_glow", 3, 10, (0.0, 1.17, 0.0)))
            b.merge(box(W * 0.9, 0.9, 0.08, "circus_star", center=(0.0, Hh + 0.6, D / 2 - 0.1)))
            asm.add_socket(m, "light", (0.0, 1.17, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta.update(game="fortune", glows=True)
        elif variant == "prize_stall":
            for row in range(3):
                y = 1.1 + row * 0.38
                b.merge(box(W - 0.3, 0.05, 0.4, "planks", center=(0.0, y, -D / 2 + 0.35)))
                for k in range(6):
                    x = -1.25 + k * 0.5
                    c = (x, y + 0.18, -D / 2 + 0.35)
                    b.merge(N.blob(c, 0.15, rng.pick(["prize_plush", "prize_plush", "cloth_blue", "cloth_yellow"]), rng,
                                   (1.0, 1.1, 0.9), 0.15))
                    for ex in (-0.06, 0.06):
                        b.merge(sphere(0.04, "prize_plush", 2, 4, (x + ex, y + 0.33, -D / 2 + 0.35)))
            m.meta["game"] = "prizes"
        if variant != "ticket_booth":
            asm.add_socket(m, "play", (0.0, 0.0, D / 2 + 0.6), (0.0, 0.0, 1.0), part="body", kind="seat")
        else:
            asm.add_socket(m, "play", (0.0, 0.0, 1.4), (0.0, 0.0, 1.0), part="body", kind="seat")
        asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, Hh, D / 2))
    m.parts["body"].mesh = floor(b, -0.05)
    meta_size(m)
    return m


def stall_clips(variant, seed=0):
    build = lambda: stall(variant, seed)  # noqa: E731
    if variant in ("shooting_gallery", "strength_tester"):
        return asm.joint_clips(build, 8, 6, "run")
    return H.idle(build)


# --------------------------------------------------------------------------- tents and wagons

TENTS = ["big_top", "small_tent", "sideshow_tent", "wagon"]


def tent(variant="big_top", seed=0):
    """The circus's canvas. The big top has a ring of sawdust inside and a
    "door" socket; the wagon's wheels turn in "drive"."""
    rng = _rng("tent", variant, seed)
    m = _model(f"carnival_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "big_top":
            R, wall, n = 11.0, 3.2, 24
            b.merge(S.lathe([(R, 0.0), (R, wall)], n, "big_top", caps=False, follow=False))
            b.merge(S.lathe([(R - 0.05, wall), (R - 0.05, 0.0)], n, "canvas", caps=False, follow=True))
            roof = Mesh()
            for cx in (-2.5, 2.5):                                       # two king poles
                b.merge(cylinder(0.18, 0.15, 12.5, "paint_red", 8, "y", (cx, 6.25, 0.0)))
                b.merge(cylinder(0.03, 0.03, 1.8, "iron", 4, "y", (cx, 13.3, 0.0)))
                fin(b, [(cx, 14.1, 0.0), (cx, 14.1, -1.5), (cx, 13.5, 0.0)], "cloth_yellow")
            prof = [(R + 0.3, wall), (R * 0.55, wall + 4.0), (R * 0.2, wall + 7.3), (0.0, wall + 8.6)]
            roof.merge(S.lathe(prof, n, "big_top", caps=False))
            roof.merge(S.lathe(prof[::-1], n, "canvas", caps=False, follow=True))
            b.merge(roof)
            for k in range(n):                                           # scalloped valance at the eave
                a0, a1 = TAU * k / n, TAU * (k + 1) / n
                am = (a0 + a1) / 2
                fin(b, [(math.cos(a0) * (R + 0.3), wall, math.sin(a0) * (R + 0.3)),
                        (math.cos(a1) * (R + 0.3), wall, math.sin(a1) * (R + 0.3)),
                        (math.cos(am) * (R + 0.3), wall - 0.6, math.sin(am) * (R + 0.3))], "trim_gold")
            for k in range(n):                                           # guy ropes and stakes
                a = TAU * (k + 0.5) / n
                p = (math.cos(a) * R, wall, math.sin(a) * R)
                q = (math.cos(a) * (R + 2.4), 0.05, math.sin(a) * (R + 2.4))
                _line(b, p, q, 0.025)
                b.merge(cylinder(0.05, 0.05, 0.5, "wood_light", 4, "y", (q[0], 0.2, q[2])))
            b.merge(S.lathe([(6.5, 0.0), (6.5, 0.5), (6.1, 0.5), (6.1, 0.0)], 24, "carousel_paint", follow=True,
                            caps=False))                                 # the ring curb
            b.merge(cylinder(6.1, 6.1, 0.06, "sawdust", 24, "y", (0.0, 0.03, 0.0)))
            for k in range(3):                                           # tiered benches round the back
                r = 9.0 + k * 1.2
                for j in range(14):
                    a = math.pi + math.pi * (j + 0.5) / 14 - math.pi / 2 + math.pi / 2
                    b.merge(box(3.6, 0.15, 0.6, "planks", center=(0.0, 0.0, 0.0)).transformed(rot_y(-a + math.pi / 2)),
                            translate(math.cos(a) * r, 0.5 + k * 0.5, math.sin(a) * r))
            ent = Mesh()                                                 # the entrance porch
            ent.merge(box(3.4, 3.4, 2.0, "big_top", center=(0.0, 1.7, R + 0.6)))
            b.merge(ent)
            b.merge(box(2.4, 2.6, 0.06, "velvet", center=(0.0, 1.3, R + 1.62)))
            b.merge(box(3.6, 1.0, 0.1, "marquee_lights", center=(0.0, 3.9, R + 1.62)))
            asm.add_socket(m, "door", (0.0, 0.0, R + 2.0), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "ring", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.box_collider(m, "body", (-R, 0.0, -R), (R, wall, R))
            m.meta.update(walkable=True, interior="ring")
        elif variant == "small_tent":
            R = rng.uniform(1.8, 2.4)
            mat = rng.pick(["big_top", "stripes_blue", "umbrella_stripes"])
            b.merge(S.lathe([(R, 0.0), (R, 1.6)], 10, mat, caps=False))
            b.merge(_cone_roof(R + 0.15, 1.6, 2.0, mat, 10, 0.3))
            b.merge(cylinder(0.03, 0.03, 0.8, "iron", 4, "y", (0.0, 3.9, 0.0)))
            fin(b, [(0.0, 4.25, 0.0), (0.0, 4.25, -0.7), (0.0, 3.95, 0.0)], rng.pick(BRIGHT))
            b.merge(box(1.0, 1.4, 0.06, "velvet", center=(0.0, 0.7, R + 0.02)))
            asm.add_socket(m, "door", (0.0, 0.0, R + 0.4), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-R, 0.0, -R), (R, 1.6, R))
        elif variant == "sideshow_tent":
            W, D, h = 8.0, 5.0, 2.4
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.0, h, "stripes_red", 1.0)
            H.gable_roof(b, -W / 2, -D / 2, W / 2, D / 2, h, 1.8, "big_top", "stripes_red", overhang=0.3,
                         trim="trim_gold", under="canvas")
            for k in range(4):                                           # painted banners on a line out front
                x = -3.3 + k * 2.2
                b.merge(box(1.8, 2.0, 0.04, rng.pick(["painted_backdrop", "harlequin", "circus_star"]),
                            center=(x, 2.9, D / 2 + 1.2)))
            for x in (-4.3, 4.3):
                b.merge(cylinder(0.06, 0.06, 4.2, "paint_red", 6, "y", (x, 2.1, D / 2 + 1.2)))
            _line(b, (-4.3, 3.95, D / 2 + 1.2), (4.3, 3.95, D / 2 + 1.2), 0.02)
            b.merge(box(1.6, 2.0, 0.06, "velvet", center=(0.0, 1.0, D / 2 + 0.02)))
            b.merge(box(1.0, 0.9, 0.6, "ticket_sign", center=(2.0, 0.45, D / 2 + 0.6)))     # the barker's stand
            asm.add_socket(m, "door", (0.0, 0.0, D / 2 + 0.5), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, h, D / 2))
        elif variant == "wagon":
            L, W = 5.0, 2.2
            b.merge(box(W, 2.2, L, rng.pick(["harlequin", "circus_star", "carousel_paint"]), center=(0.0, 2.0, 0.0)))
            b.merge(box(W + 0.2, 0.15, L + 0.2, "trim_gold", center=(0.0, 3.15, 0.0)))
            b.merge(box(W + 0.2, 0.15, L + 0.2, "trim_gold", center=(0.0, 0.88, 0.0)))
            b.merge(H.cover(L, W / 2 + 0.1, 3.2, 0.0, 8, "big_top"))
            for z in (-1.0, 0.0, 1.0):                                    # bars over a window
                for k in range(5):
                    b.merge(cylinder(0.025, 0.025, 1.0, "trim_gold", 4, "y", (W / 2 + 0.03, 2.1, z * 1.4 + (k - 2) * 0.18)))
            b.merge(box(1.0, 0.1, 0.6, "dark_wood", center=(0.0, 1.0, L / 2 + 0.6)))          # the driver's bench
            b.merge(N.limb([(0.0, 0.5, L / 2), (0.0, 0.45, L / 2 + 2.2)], [0.05, 0.04], "dark_wood", 4))
            wheels = []
            for k, (sx, z, r) in enumerate(((-1, 1.6, 0.6), (1, 1.6, 0.6), (-1, -1.6, 0.7), (1, -1.6, 0.7))):
                w = H.wheel(r, 0.12, "dark_wood", "trim_gold", spokes=10, rim="trim_gold")
                name = f"wheel_{k}"
                m.add(name, w, (sx * (W / 2 + 0.1), r, z), parent="body")
                wheels.append(name)
            m.meta.update(wheels=wheels, vehicle="wagon")
            asm.box_collider(m, "body", (-W / 2, 0.0, -L / 2), (W / 2, 3.2, L / 2))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b, -0.05)
    meta_size(m)
    return m


def tent_clips(variant, seed=0):
    build = lambda: tent(variant, seed)  # noqa: E731
    if variant == "wagon":
        return H.drive_clips(build, TAU / 10)
    return H.idle(build)


# --------------------------------------------------------------------------- props

PROPS = ["balloons", "bunting_line", "lamp_post", "bench", "popcorn_cart", "bin", "prize_pile", "toffee_apples",
         "pedestal", "fire_hoop"]


def prop(variant="balloons", seed=0, length=0.0):
    """Things of the fair. bunting_line runs `length` metres along +x (0
    means 8 m) between two poles, with end sockets; balloons bob in
    "sway"."""
    rng = _rng("prop", variant, seed)
    m = _model(f"carnival_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "balloons":
            b.merge(box(0.3, 0.25, 0.3, "ticket_sign", center=(0.0, 0.125, 0.0)))
            bunch = Mesh()
            for k in range(rng.randrange(5, 9)):
                c = (rng.uniform(-0.45, 0.45), rng.uniform(1.7, 2.4), rng.uniform(-0.45, 0.45))
                bunch.merge(sphere(0.2, rng.pick(BRIGHT[:5]), 3, 8, c, (1.0, 1.2, 1.0)))
                _line(bunch, (0.0, 0.25, 0.0), (c[0], c[1] - 0.24, c[2]), 0.006, "cloth_white")
            N.sway(m, bunch, (0.0, 0.25, 0.0), 0.08)
        elif variant == "bunting_line":
            L = length or 8.0
            for x in (0.0, L):
                b.merge(cylinder(0.06, 0.06, 4.0, "paint_red", 6, "y", (x, 2.0, 0.0)))
                b.merge(sphere(0.1, "trim_gold", 2, 6, (x, 4.05, 0.0)))
            sag = 0.6
            n = max(2, round(L / 0.6))
            pts = [(L * k / n, 3.8 - sag * 4 * (k / n) * (1 - k / n), 0.0) for k in range(n + 1)]
            for a, c in zip(pts, pts[1:]):
                _line(b, a, c, 0.01, "rope")
                mid = ((a[0] + c[0]) / 2, (a[1] + c[1]) / 2 - 0.4, 0.0)
                pts3 = [(a[0], a[1], 0.0), (c[0], c[1], 0.0), mid]
                b.poly(pts3, "bunting", uvs=[(0.0, 0.0), (1.0, 0.0), (0.5, 1.0)])
                b.poly(pts3[::-1], "bunting", uvs=[(0.5, 1.0), (1.0, 0.0), (0.0, 0.0)])
            H.run_sockets(m, L)
            m.meta["length"] = L
        elif variant == "lamp_post":
            b.merge(S.lathe([(0.2, 0.0), (0.15, 0.3), (0.07, 0.4), (0.06, 3.4), (0.0, 3.4)], 8, "paint_green"))
            for sx in (-1, 1):
                b.merge(N.limb([(0.0, 3.2, 0.0), (sx * 0.45, 3.5, 0.0), (sx * 0.55, 3.3, 0.0)], [0.03] * 3, "paint_green", 4))
                b.merge(sphere(0.16, "lamp_white", 3, 8, (sx * 0.55, 3.1, 0.0)))
            b.merge(sphere(0.12, "trim_gold", 2, 6, (0.0, 3.5, 0.0)))
            asm.add_socket(m, "light", (0.0, 3.1, 0.0), (0.0, -1.0, 0.0), part="body", kind="light")
            m.meta.update(glows=True, light="lamp_white")
        elif variant == "bench":
            for k in range(3):
                b.merge(box(1.6, 0.04, 0.1, rng.pick(["paint_red", "paint_green"]), center=(0.0, 0.45, -0.15 + k * 0.13)))
                b.merge(box(1.6, 0.1, 0.04, "paint_red", center=(0.0, 0.62 + k * 0.13, -0.25)).transformed(rot_x(0.0)))
            for sx in (-0.7, 0.7):
                b.merge(N.limb([(sx, 0.0, 0.2), (sx, 0.45, 0.05), (sx, 0.0, -0.2)], [0.03] * 3, "iron", 4))
                b.merge(N.limb([(sx, 0.45, -0.25), (sx, 0.95, -0.3)], [0.025, 0.025], "iron", 4))
            asm.add_socket(m, "seat", (0.0, 0.45, 0.0), (0.0, 0.0, 1.0), part="body", kind="seat")
        elif variant == "popcorn_cart":
            b.merge(box(1.2, 0.8, 0.7, "paint_red", center=(0.0, 0.75, 0.0)))
            b.merge(box(1.1, 0.8, 0.6, "glass", center=(0.0, 1.55, 0.0)))
            b.merge(box(1.05, 0.4, 0.55, "popcorn", center=(0.0, 1.35, 0.0)))
            b.merge(S.lathe([(0.75, 0.0), (0.0, 0.4)], 4, "stripes_red", center=(0.0, 1.95, 0.0), phase=math.pi / 4))
            for sx in (-1, 1):
                b.merge(H.wheel(0.35, 0.06, "iron", "trim_gold", spokes=8, rim="iron").transformed(rot_y(0.0)),
                        translate(sx * 0.66, 0.35, 0.0))
            b.merge(N.limb([(0.6, 0.9, 0.0), (1.1, 1.0, 0.0)], [0.03, 0.03], "chrome", 4))
            b.merge(box(0.9, 0.3, 0.04, "booth_sign", center=(0.0, 1.0, 0.37)))
            m.meta["food"] = "popcorn"
        elif variant == "bin":
            b.merge(S.lathe([(0.25, 0.0), (0.28, 0.85), (0.0, 0.85)], 10, "paint_green"))
            b.merge(S.lathe([(0.3, 0.85), (0.3, 0.9), (0.0, 0.95)], 10, "paint_green"))
        elif variant == "prize_pile":
            for _ in range(rng.randrange(6, 10)):
                c = (rng.uniform(-0.5, 0.5), rng.uniform(0.15, 0.5), rng.uniform(-0.5, 0.5))
                b.merge(N.blob(c, rng.uniform(0.15, 0.25), rng.pick(["prize_plush", "cloth_blue", "cloth_yellow"]), rng,
                               (1.0, 1.0, 1.0), 0.2))
        elif variant == "toffee_apples":
            b.merge(box(0.6, 0.05, 0.4, "wood_light", center=(0.0, 0.025, 0.0)))
            for i in range(3):
                for j in range(2):
                    x, z = -0.2 + i * 0.2, -0.1 + j * 0.2
                    b.merge(sphere(0.08, "toffee_apple", 3, 8, (x, 0.13, z)))
                    b.merge(cylinder(0.008, 0.008, 0.2, "wood_light", 4, "y", (x, 0.28, z)))
        elif variant == "pedestal":
            b.merge(S.lathe([(0.8, 0.0), (0.8, 0.15), (0.7, 0.2), (0.7, 0.75), (0.8, 0.8), (0.0, 0.8)], 14,
                            "harlequin", seg_mats=["trim_gold", "trim_gold", "harlequin", "trim_gold", "trim_gold"]))
            b.merge(cylinder(0.8, 0.8, 0.02, "circus_star", 14, "y", (0.0, 0.81, 0.0)))
            asm.add_socket(m, "perch", (0.0, 0.82, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
        elif variant == "fire_hoop":
            for sx in (-1, 1):
                b.merge(cylinder(0.04, 0.04, 1.4, "chrome", 5, "y", (sx * 0.9, 0.7, 0.0)))
            b.merge(box(2.2, 0.06, 0.4, "chrome", center=(0.0, 0.03, 0.0)))
            hoop = torus(0.85, 0.05, "chrome", 18, 5).transformed(rot_x(math.pi / 2))
            b.merge(hoop, translate(0.0, 2.1, 0.0))
            for k in range(10):
                a = TAU * k / 10
                f = Mesh()
                N.fire(f, 0.0, 0.18)
                b.merge(f, translate(math.cos(a) * 0.85, 2.1 + math.sin(a) * 0.85, 0.0))
            m.meta.update(glows=True, hazard="fire")
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    lo, hi = b.bounds()
    if variant not in ("bunting_line", "balloons"):
        asm.box_collider(m, "body", (lo[0] * 0.8, 0.0, lo[2] * 0.8), (hi[0] * 0.8, max(hi[1], 0.3), hi[2] * 0.8))
    return m


def prop_clips(variant, seed=0, **params):
    build = lambda: prop(variant, seed, **params)  # noqa: E731
    if variant == "balloons":
        return asm.joint_clips(build, 8, 4, "sway")
    return H.idle(build)


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["sawdust", "grass", "boardwalk", "checker", "gravel"]


def ground(variant="sawdust", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"boardwalk": "planks"}.get(variant, variant)
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant == "checker" else 2.0)
        if variant in ("sawdust", "grass"):
            for _ in range(rng.randrange(2, 6)):                         # dropped tickets and confetti
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                fin(m, [(c[0], 0.06, c[1]), (c[0] + 0.25, 0.06, c[1]), (c[0] + 0.25, 0.06, c[1] + 0.25),
                        (c[0], 0.06, c[1] + 0.25)], "confetti")
    return H.one(f"carnival_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


PATCHES = ["midway", "fairground", "circus"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="midway", seed=0, size=32.0, density=1.0):
    """A square of the fair, size metres a side (8 m steps). midway: stalls
    facing each other along a sawdust walk with bunting overhead; fairground:
    rides on grass round a carousel; circus: the big top with wagons and
    tents round it."""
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

    crowd = L("carnival/prop", {"balloons": 1, "bench": 1, "bin": 1, "lamp_post": 1, "popcorn_cart": 0.5}, 6.0,
              0.3 * dens, 0.2, 0.8, 4)
    if variant == "midway":
        tiles = lambda i, j, x, z: ("carnival/ground", "sawdust" if abs(x) < 6 else "grass")  # noqa: E731
        paths.append(([(0.0, -half), (0.0, half)], 4.0))
        kinds = [s for s in STALLS if s != "ticket_booth"]
        rng.shuffle(kinds)
        n = max(2, int(size // 4.5))
        for k in range(n):
            z = -half + 3.0 + k * (size - 6.0) / max(1, n - 1)
            for side in (-1, 1):
                v = kinds[(k * 2 + (side > 0)) % len(kinds)]
                put(_kit("carnival/stall", v, seed + k), side * 4.0, z, -side * math.pi / 2, 2.0)
        for k in range(max(1, n // 2)):
            z = -half + 4.0 + k * 8.0
            put(_kit("carnival/prop", "bunting_line", seed, length=7.0), -3.5, z, 0.0)
        put(_kit("carnival/stall", "ticket_booth", seed), 0.0, -half + 1.5, 0.0, 1.5)
        layers = [crowd]
    elif variant == "fairground":
        tiles = lambda i, j, x, z: ("carnival/ground", "grass")  # noqa: E731
        put(_kit("carnival/ride", "carousel", seed), 0.0, 0.0, 0.0, 6.5)
        if half >= 16:
            put(_kit("carnival/ride", "ferris_wheel", seed), -half + 6.0, -half + 6.0, math.pi / 4, 6.0)
            put(_kit("carnival/ride", "teacups", seed), half - 7.0, -half + 7.0, 0.0, 6.5)
            put(_kit("carnival/ride", "helter_skelter", seed), half - 5.0, half - 5.0, 0.0, 3.5)
            put(_kit("carnival/ride", rng.pick(["swing_ride", "drop_tower"]), seed), -half + 7.0, half - 7.0, 0.0, 6.5)
        layers = [crowd, L("carnival/stall", {"food_stall": 1, "candy_floss_stall": 1, "ring_toss": 1}, 9.0,
                           0.25 * dens, 0.2, 2.0, 3)]
    elif variant == "circus":
        tiles = lambda i, j, x, z: ("carnival/ground", "grass")  # noqa: E731
        if half >= 16:
            put(_kit("carnival/tent", "big_top", seed), 0.0, -1.0, 0.0, 13.0)
            for k, x in enumerate((-half + 3.0, half - 3.0)):
                put(_kit("carnival/tent", "wagon", seed + k), x, half - 5.0, 0.2 * (1 - 2 * k), 3.0)
            put(_kit("carnival/tent", "small_tent", seed), -half + 4.0, -half + 4.0, 0.0, 2.6)
        else:
            put(_kit("carnival/tent", "sideshow_tent", seed), 0.0, -2.0, 0.0, 5.0)
            put(_kit("carnival/tent", "wagon", seed), 4.5, 4.0, 0.3, 3.0)
        layers = [L("carnival/prop", {"pedestal": 1, "lamp_post": 1, "balloons": 1, "fire_hoop": 0.4}, 7.0, 0.25 * dens,
                    0.2, 0.9, 3)]
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"carnival_patch_{variant}_{seed}", LAYOUT, extra)


register("carnival", "ride", ride, RIDES, ("carnival", "ride", "fair"), LAYOUT, clips=ride_clips,
         doc="a carousel, a ferris wheel, a swing ride, teacups, a drop tower and a helter skelter")
register("carnival", "stall", stall, STALLS, ("carnival", "building", "fair"), LAYOUT, clips=stall_clips,
         doc="a ticket booth, food and candy floss stalls, ring toss, a shooting gallery, a strength tester, a "
             "fortune teller and a prize stall")
register("carnival", "tent", tent, TENTS, ("carnival", "building", "circus"), LAYOUT, clips=tent_clips,
         doc="the big top, a small tent, a sideshow tent and a circus wagon")
register("carnival", "prop", prop, PROPS, ("carnival", "prop"), LAYOUT, clips=prop_clips,
         params={"length": Param(0.0, 0.0, 60.0, "a bunting line's length in metres (0: 8 m)")},
         doc="balloons, bunting, lamp posts, benches, a popcorn cart, a bin, prizes, toffee apples, a pedestal and a "
             "hoop of fire")
register("carnival", "ground", ground, GROUNDS, ("carnival", "tile"), LAYOUT)
register("carnival", "patch", patch, PATCHES, ("carnival", "scatter"), LAYOUT,
         doc="a midway, a fairground and a circus",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer things than usual")})
