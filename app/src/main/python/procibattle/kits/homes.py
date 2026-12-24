"""Ordinary buildings for the classical, steampunk and gothic kits: the homes
and shops that fill a town's streets round its landmarks (procibattle.region).
Not a kit of its own; each function builds into a kit's model and body mesh,
standing on y = 0 with its front (and a "door" socket) facing +z, and returns
its walls' (width, height, depth) for the collider. Standard library only.
"""

import math

from .. import assembly as asm
from .. import shapes as S
from ..mesh import box, cylinder
from . import houses as H
from . import nature as N

FRONT, BACK, LEFT, RIGHT = (0.0, 1.0), (0.0, -1.0), (-1.0, 0.0), (1.0, 0.0)


def _door(m, x, y, z):
    asm.add_socket(m, "door", (x, y, z + 0.4), (0.0, 0.0, 1.0), part="body", kind="door")


def _band(b, w, d, y, h, mat, out=0.08):
    b.merge(box(w + 2 * out, h, d + 2 * out, mat, center=(0.0, y, 0.0)))


# --------------------------------------------------------------------------- classical (the heritage atlas)

def classical_house(m, b, rng):
    """A two-storey town house: a red dado, shuttered windows, a tiled roof and now and then a balcony."""
    w, d, h = rng.pick([7.0, 8.0, 9.0]), 8.0, rng.uniform(5.6, 6.4)
    wall = rng.pick(["plaster", "plaster", "limestone_blocks", "fresco"])
    H.floor_slab(b, -w / 2 - 0.15, -d / 2 - 0.15, w / 2 + 0.15, d / 2 + 0.15, -0.1, 0.25, "stone")
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.25, h, "plaster" if wall == "fresco" else wall, 2.0)
    _band(b, w, d, 0.75, 1.0, "terracotta" if wall != "limestone_blocks" else "stone", 0.03)
    _band(b, w, d, 3.2, 0.14, "marble" if wall == "limestone_blocks" else "terracotta", 0.05)
    dx = rng.pick([-1, 1]) * (w / 2 - 1.7)
    H.door(b, (dx, 0.25, d / 2 + 0.03), FRONT, 1.2, 2.3, "dark_wood", "marble", 0.14)
    shutters = rng.pick(["cloth_red", "copper_patina", "dark_wood"])
    for x in (-w / 2 + 1.6, 0.0, w / 2 - 1.6):
        H.window(b, (x, 4.6, d / 2), FRONT, 0.7, 1.1, "char", "marble", shutters=shutters)
        H.window(b, (x, 4.6, -d / 2), BACK, 0.7, 1.1, "char", "marble", sill=False)
    for x in (-dx, -dx * 0.25):
        H.window(b, (x, 2.2, d / 2 + 0.03), FRONT, 0.6, 0.6, "iron_bars", "marble", sill=False)
    for z in (-2.0, 2.0):
        for n in (LEFT, RIGHT):
            H.window(b, (n[0] * w / 2, 4.6, z), n, 0.7, 1.1, "char", "marble")
    H.gable_roof(b, -w / 2, -d / 2, w / 2, d / 2, h, 1.5, "roof_tile", "plaster", ridge="x", overhang=0.5, rake=0.25,
                 thick=0.14, trim="terracotta", under="dark_wood")
    if rng.random() < 0.5:                                     # a timber balcony over the door
        b.merge(box(2.6, 0.14, 1.0, "planks", center=(dx * 0.72, 3.45, d / 2 + 0.5)))
        H.railing(b, dx * 0.72 - 1.25, dx * 0.72 + 1.25, d / 2 + 0.95, 3.52, 0.85, "dark_wood", 0.25)
    for k in range(rng.randrange(1, 4)):                       # jars by the door
        x = dx - math.copysign(1.2 + 0.5 * k, dx)
        b.merge(S.lathe([(0.0, 0.0), (0.1, 0.02), (0.2, 0.3), (0.09, 0.55), (0.13, 0.62)], 8, "terracotta",
                        center=(x, 0.0, d / 2 + 0.45)))
    _door(m, dx, 0.25, d / 2)
    return w, h, d


def classical_shop(m, b, rng):
    """A shop open to the street: a marble counter with sunk jars, an awning on poles and a room over it."""
    w, d, h = rng.pick([5.5, 6.5]), 7.0, 5.4
    H.floor_slab(b, -w / 2 - 0.1, -d / 2, w / 2 + 0.1, d / 2 + 0.2, -0.1, 0.2, "stone", "travertine")
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.2, h, "plaster", 2.0, "blr")
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 2.9, h, "plaster", 2.0, "f")
    for sx in (-1, 1):
        b.merge(box(0.5, 2.7, 0.5, "limestone_blocks", center=(sx * (w / 2 - 0.25), 1.55, d / 2 - 0.25)))
    H.walls(b, w / 2 - 0.12, -d / 2 + 3.0, -w / 2 + 0.12, d / 2 - 0.1, 0.2, 2.9, "fresco", 2.0, "f")
    b.merge(box(w - 0.24, 2.7, 0.1, "fresco", center=(0.0, 1.55, -d / 2 + 3.2)))
    b.merge(box(w - 0.24, 0.1, 3.8, "dark_wood", center=(0.0, 2.9, d / 2 - 1.95)))
    cw = w * 0.55
    cx = -w / 2 + 0.6 + cw / 2
    b.merge(box(cw, 0.95, 0.7, "marble", center=(cx, 0.675, d / 2 - 0.45)))
    b.merge(box(cw + 0.1, 0.08, 0.8, "porphyry", center=(cx, 1.19, d / 2 - 0.45)))
    for k in range(3):                                         # jars sunk in the counter
        b.merge(cylinder(0.2, 0.2, 0.04, "char", 10, "y", (cx + (k - 1) * cw * 0.3, 1.25, d / 2 - 0.45)))
    for k in range(5):
        b.merge(S.lathe([(0.0, 0.0), (0.08, 0.02), (0.16, 0.25), (0.07, 0.45), (0.1, 0.5)], 8, "pottery_figure",
                        center=(-w / 2 + 0.7 + k * (w - 1.4) / 4, 1.72, -d / 2 + 3.5)))
    b.merge(box(w - 0.6, 0.06, 0.4, "planks", center=(0.0, 1.69, -d / 2 + 3.45)))
    H.awning(b, -w / 2 + 0.1, w / 2 - 0.1, d / 2 + 0.02, 2.95, 1.7, 0.5,
             rng.pick(["cloth_red", "cloth_white", "cloth_purple"]))
    for sx in (-1, 1):
        b.merge(box(0.07, 2.35, 0.07, "oak", center=(sx * (w / 2 - 0.2), 1.17, d / 2 + 1.62)))
    for x in (-w / 4, w / 4):
        H.window(b, (x, 4.3, d / 2), FRONT, 0.7, 1.0, "char", "marble", shutters="dark_wood")
    H.gable_roof(b, -w / 2, -d / 2, w / 2, d / 2, h, 1.3, "roof_tile", "plaster", ridge="x", overhang=0.4, rake=0.15,
                 thick=0.14, trim="terracotta", under="dark_wood")
    _door(m, w / 2 - 1.0, 0.2, d / 2)
    return w, h, d


def classical_tenement(m, b, rng):
    """Four storeys of brick flats round a stair, shops behind arches below, balconies above."""
    w, d, fh = 14.0, 10.0, 3.0
    n = rng.pick([3, 4])
    h = 0.2 + 3.6 + fh * n
    H.floor_slab(b, -w / 2 - 0.2, -d / 2 - 0.2, w / 2 + 0.2, d / 2 + 0.2, -0.1, 0.2, "stone", "travertine")
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.2, 3.8, "limestone_blocks", 2.0)
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 3.8, h, rng.pick(["brick", "plaster"]), 2.0)
    for k in range(4):                                         # shop fronts, and the stair's door second from the left
        x = -w / 2 + (k + 0.5) * w / 4
        if k == 1:
            H.door(b, (x, 0.2, d / 2), FRONT, 1.3, 2.4, "oak", "marble", 0.16)
        else:
            H.door(b, (x, 0.2, d / 2), FRONT, 2.2, 2.7, "char", "travertine", 0.16)
            b.merge(box(1.3, 0.9, 0.5, "marble", center=(x - 0.4, 0.65, d / 2 + 0.2)))
            H.awning(b, x - 1.3, x + 1.3, d / 2 + 0.02, 3.3, 1.2, 0.4, rng.pick(["cloth_red", "cloth_white", "linen"]))
    _band(b, w, d, 3.8, 0.22, "travertine", 0.12)
    for f in range(n):
        y = 3.8 + f * fh + 1.6
        if f:
            _band(b, w, d, 3.8 + f * fh, 0.12, "travertine", 0.05)
        for k in range(5):
            x = -w / 2 + (k + 0.5) * w / 5
            H.window(b, (x, y, d / 2), FRONT, 0.8, 1.3, "char", "travertine", shutters=rng.pick([None, "dark_wood"]))
            H.window(b, (x, y, -d / 2), BACK, 0.8, 1.3, "char", "travertine", sill=False)
        for z in (-3.0, 0.0, 3.0):
            for s in (LEFT, RIGHT):
                H.window(b, (s[0] * w / 2, y, z), s, 0.8, 1.3, "char", "travertine", sill=False)
        if f < n - 1:
            x = rng.pick([-w / 5, 0.0, w / 5])
            yb = 3.8 + f * fh + 0.35
            b.merge(box(2.6, 0.14, 0.9, "planks", center=(x, yb, d / 2 + 0.5)))
            H.railing(b, x - 1.25, x + 1.25, d / 2 + 0.9, yb + 0.07, 0.8, "dark_wood", 0.3)
    H.hip_roof(b, -w / 2, -d / 2, w / 2, d / 2, h, 2.2, "roof_tile", overhang=0.5, thick=0.15, trim="terracotta",
               under="dark_wood")
    _door(m, -w / 8, 0.2, d / 2)
    return w, h, d


# --------------------------------------------------------------------------- steampunk (the salvage atlas)

def _stack(b, x, z, y0, y1, r=0.16):
    """A riveted stove pipe with a cowl."""
    b.merge(cylinder(r, r, y1 - y0, "iron", 8, "y", (x, (y0 + y1) / 2, z)))
    b.merge(cylinder(r * 1.9, 0.0, 0.3, "copper_patina", 8, "y", (x, y1 + 0.25, z)))


def _riser(b, x, z, y0, y1, reach):
    """A steam main up a wall, bending along under the eaves."""
    b.merge(N.limb([(x, y0, z), (x, y1, z), (x, y1, z + reach)], [0.09] * 3, "copper_patina", 6))
    for y in (y0 + 0.4, (y0 + y1) / 2, y1 - 0.3):
        b.merge(box(0.3, 0.1, 0.3, "brass_plate", center=(x, y, z)))


def steampunk_terrace(m, b, rng):
    """A tall brick town house: a mansard roof, a bay window, brass trim and a steam main up its side."""
    w, d, fh = rng.pick([6.0, 7.0]), 9.0, 3.2
    n = rng.pick([2, 3])
    h = 0.6 + fh * n
    wall = rng.pick(["soot_brick", "brick"])
    H.floor_slab(b, -w / 2 - 0.05, -d / 2 - 0.05, w / 2 + 0.05, d / 2 + 0.05, 0.0, 0.6, "stone")
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.6, h, wall, 2.0)
    side = rng.pick([-1, 1])
    dx, bx = side * (w / 2 - 1.2), -side * w * 0.2
    for k in range(3):
        b.merge(box(1.8, 0.2, 1.2 - 0.35 * k, "stone", center=(dx, 0.1 + 0.2 * k, d / 2 + 0.05 + (1.2 - 0.35 * k) / 2)))
    H.door(b, (dx, 0.6, d / 2), FRONT, 1.1, 2.3, rng.pick(["mahogany", "paint_red", "oak"]), "cast_iron", 0.14)
    b.merge(box(1.7, 0.12, 0.9, "cast_iron", center=(dx, 3.25, d / 2 + 0.45)))
    b.merge(box(0.22, 0.3, 0.22, "lamp_amber", center=(dx - side * 0.85, 2.7, d / 2 + 0.2)))
    bw = w * 0.42
    H.walls(b, bx - bw / 2, d / 2, bx + bw / 2, d / 2 + 0.9, 0.0, 0.6 + fh * (n - 1) + 0.2, wall, 2.0, "flr")
    for f in range(n):
        y = 0.6 + fh * f + 1.65
        proud = 0.9 if f < n - 1 else 0.0
        H.window(b, (bx, y, d / 2 + proud), FRONT, bw * 0.66, 1.7, "window_old", "cast_iron")
        if f:
            H.window(b, (dx, y, d / 2), FRONT, 0.9, 1.6, "window_old", "cast_iron")
        for z in (-2.5, 1.5):
            for s in (LEFT, RIGHT):
                H.window(b, (s[0] * w / 2, y, z), s, 0.9, 1.6, "window_old", "cast_iron", sill=False)
        for x in (-w / 4, w / 4):
            H.window(b, (x, y, -d / 2), BACK, 0.9, 1.6, "window_old", "cast_iron", sill=False)
        if f:
            _band(b, w, d, 0.6 + fh * f, 0.14, "stone", 0.05)
    top = 0.6 + fh * (n - 1) + 0.2
    b.merge(box(bw + 0.3, 0.16, 1.1, "copper_patina", center=(bx, top + 0.08, d / 2 + 0.5)))
    _band(b, w, d, h + 0.1, 0.24, "cast_iron", 0.18)
    H.gambrel_roof(b, -w / 2, -d / 2, w / 2, d / 2, h + 0.2, 3.0, "slate", wall, overhang=0.12, thick=0.14,
                   trim="cast_iron")
    b.merge(box(1.5, 1.7, 0.3, "copper_patina", center=(0.0, h + 1.15, d / 2 - 0.5)))       # a dormer
    H.window(b, (0.0, h + 1.1, d / 2 - 0.35), FRONT, 0.8, 1.1, "window_old", "brass_plate", sill=False)
    H.chimney(b, -side * (w / 2 - 0.5), -1.5, h, h + 4.2, 0.8, 0.8, "soot_brick", "cast_iron")
    _stack(b, side * (w / 2 - 0.8), -2.6, h, h + 4.0)
    _riser(b, side * (w / 2 + 0.15), -d / 2 + 0.6, 0.0, h - 0.5, d * 0.5)
    _door(m, dx, 0.6, d / 2 + 1.2)
    asm.add_socket(m, "smoke", (-side * (w / 2 - 0.5), h + 4.5, -1.5), (0.0, 1.0, 0.0), part="body", kind="emitter")
    return w, h, d


def steampunk_shop(m, b, rng):
    """A two-storey shop: a brass-framed glass front under a fanned awning, a big cog for its sign."""
    w, d, h = rng.pick([7.0, 8.0]), 8.0, 7.0
    trim = rng.pick(["mahogany", "copper_patina", "boiler_iron"])
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.0, h, "soot_brick", 2.0)
    b.merge(box(w, 0.6, 0.16, trim, center=(0.0, 0.3, d / 2 + 0.08)))
    for sx in (-1, 1):
        cx = sx * (w / 4 + 0.35)
        H.window(b, (cx, 1.75, d / 2), FRONT, w / 2 - 1.3, 2.1, "window_old", "brass_plate", sill=False, frame=0.12)
        b.merge(box(0.3, 3.4, 0.24, trim, center=(sx * (w / 2 - 0.15), 1.7, d / 2 + 0.12)))
    H.door(b, (0.0, 0.0, d / 2), FRONT, 1.1, 2.5, "mahogany", "brass_plate", 0.12)
    b.merge(box(w + 0.1, 0.55, 0.26, trim, center=(0.0, 3.35, d / 2 + 0.13)))
    H.awning(b, -w / 2 + 0.2, w / 2 - 0.2, d / 2 + 0.27, 3.15, 1.3, 0.45, rng.pick(["cloth_red", "cloth_brown",
                                                                                     "cloth_tan"]))
    b.merge(cylinder(0.75, 0.75, 0.14, "gear_brass", 16, "z", (0.0, 4.9, d / 2 + 0.1)))      # the sign
    for x in (-w / 3, w / 3):
        H.window(b, (x, 5.2, d / 2), FRONT, 1.0, 1.8, "window_old", "cast_iron")
    for x in (-w / 4, w / 4):
        H.window(b, (x, 5.2, -d / 2), BACK, 1.0, 1.8, "window_old", "cast_iron", sill=False)
    for s in (LEFT, RIGHT):
        H.window(b, (s[0] * w / 2, 5.2, 0.0), s, 1.0, 1.8, "window_old", "cast_iron", sill=False)
    H.flat_roof(b, -w / 2, -d / 2, w / 2, d / 2, h, "plate_bolted", 0.7, "soot_brick", "cast_iron")
    b.merge(cylinder(0.9, 0.9, 1.6, "copper", 12, "y", (-w / 4, h + 0.8, -1.5)))             # a tank on the roof
    b.merge(cylinder(0.9, 0.2, 0.4, "copper_patina", 12, "y", (-w / 4, h + 1.8, -1.5)))
    _stack(b, w / 4, -2.0, h, h + 2.6)
    _stack(b, w / 4 + 0.6, -2.0, h, h + 2.0, 0.12)
    _door(m, 0.0, 0.0, d / 2)
    asm.add_socket(m, "smoke", (w / 4, h + 2.9, -2.0), (0.0, 1.0, 0.0), part="body", kind="emitter")
    return w, h, d


def steampunk_factory(m, b, rng):
    """A works: a saw-tooth roof of north lights, tall iron windows, twin stacks and a boiler outside."""
    w, d, h = 20.0, 13.0, 6.5
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.0, h, "soot_brick", 2.0)
    _band(b, w, d, 0.4, 0.8, "stone", 0.06)
    _band(b, w, d, h - 0.15, 0.3, "stone", 0.1)
    bays = 5
    bw = w / bays
    for k in range(bays + 1):                                  # brick piers
        for z in (-d / 2, d / 2):
            b.merge(box(0.5, h, 0.5, "brick", center=(-w / 2 + min(max(k * bw, 0.25), w - 0.25), h / 2, z)))
    gate = rng.pick([1, 3])
    for k in range(bays):
        x = -w / 2 + (k + 0.5) * bw
        if k == gate:
            H.door(b, (x, 0.0, d / 2 + 0.06), FRONT, 3.0, 4.0, "plate_bolted", "cast_iron", 0.2)
        else:
            H.window(b, (x, 3.4, d / 2), FRONT, 2.2, 3.4, "window_old", "cast_iron", frame=0.14)
        H.window(b, (x, 3.4, -d / 2), BACK, 2.2, 3.4, "window_old", "cast_iron", sill=False)
        x0, x1 = -w / 2 + k * bw, -w / 2 + (k + 1) * bw        # one tooth: glass up, slate down
        for z in (-d / 2, d / 2):
            b.poly([(x0, h, z), (x1, h, z), (x0 + 0.5, h + 2.2, z)], "soot_brick", outward=(x, h, z * 0.5))
        b.poly([(x0, h, -d / 2), (x0 + 0.5, h + 2.2, -d / 2), (x0 + 0.5, h + 2.2, d / 2), (x0, h, d / 2)],
               "window_old", outward=(x1, h, 0.0))
        b.poly([(x0 + 0.5, h + 2.2, -d / 2), (x1, h, -d / 2), (x1, h, d / 2), (x0 + 0.5, h + 2.2, d / 2)],
               "slate", outward=(x0 + 1.0, h - 3.0, 0.0))
    for z in (-3.0, 0.0, 3.0):
        for s in (LEFT, RIGHT):
            H.window(b, (s[0] * w / 2, 3.4, z), s, 1.6, 3.0, "window_old", "cast_iron", sill=False)
    for x in (-w / 2 + 2.0, -w / 2 + 5.0):                     # the stacks stand in the yard behind
        z = -d / 2 - 1.6
        b.merge(box(2.0, 2.0, 2.0, "stone", center=(x, 1.0, z)))
        b.merge(cylinder(0.85, 0.55, 15.0, "soot_brick", 12, "y", (x, 9.5, z)))
        b.merge(cylinder(0.75, 0.75, 0.5, "cast_iron", 12, "y", (x, 17.0, z)))
    b.merge(cylinder(1.1, 1.1, 5.0, "boiler_iron", 14, "x", (4.5, 1.5, -d / 2 - 1.6)))
    for x in (3.0, 6.0):
        b.merge(box(0.4, 0.8, 1.9, "stone", center=(x, 0.4, -d / 2 - 1.6)))
        b.merge(cylinder(1.14, 1.14, 0.15, "brass_plate", 14, "x", (x, 1.5, -d / 2 - 1.6)))
    b.merge(N.limb([(4.5, 2.5, -d / 2 - 1.6), (4.5, 4.4, -d / 2 - 1.6), (4.5, 4.4, -d / 2 + 0.2)], [0.2] * 3,
                   "copper", 8))
    for x in (-w / 2 + 2.0, -w / 2 + 5.0):
        asm.add_socket(m, "smoke_a" if x < -w / 2 + 3 else "smoke_b", (x, 17.6, -d / 2 - 1.6), (0.0, 1.0, 0.0),
                       part="body", kind="emitter")
    _door(m, -w / 2 + (gate + 0.5) * bw, 0.0, d / 2)
    return w, h, d


# --------------------------------------------------------------------------- gothic (the heritage atlas)

def gothic_townhouse(m, b, rng):
    """A narrow, tall house under a steep front gable: jettied floors, leaded windows, a lamp by the door."""
    w, d = rng.pick([5.5, 6.5]), 8.5
    n = rng.pick([2, 3])
    lit = {rng.randrange(6), rng.randrange(6)}
    H.floor_slab(b, -w / 2 - 0.05, -d / 2 - 0.05, w / 2 + 0.05, d / 2 + 0.05, -0.1, 0.4, "stone")
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.4, 3.4, rng.pick(["moss_stone", "limestone_blocks", "brick"]), 2.0)
    side = rng.pick([-1, 1])
    H.door(b, (side * (w / 2 - 1.3), 0.4, d / 2), FRONT, 1.1, 2.3, "dark_wood", "stone", 0.16)
    b.merge(box(1.7, 0.2, 0.9, "stone", center=(side * (w / 2 - 1.3), 0.1, d / 2 + 0.5)))
    H.window(b, (-side * (w / 2 - 1.6), 2.0, d / 2), FRONT, 1.4, 1.5, "window_glow", "dark_wood")
    b.merge(box(0.06, 0.06, 0.6, "wrought_iron", center=(side * (w / 2 - 0.35), 2.9, d / 2 + 0.3)))
    b.merge(box(0.22, 0.34, 0.22, "lamp_amber", center=(side * (w / 2 - 0.35), 2.68, d / 2 + 0.5)))
    skin = rng.pick(["manor_siding", "plaster", "plaster"])
    y, k = 3.4, 0
    zf = d / 2
    for f in range(n - 1):                                     # each floor leans further over the street
        zf += 0.35
        H.walls(b, -w / 2, -d / 2, w / 2, zf, y, y + 2.9, skin, 1.0 if skin == "manor_siding" else 2.0)
        b.merge(box(w + 0.16, 0.2, zf + d / 2 + 0.16, "dark_wood", center=(0.0, y + 0.02, (zf - d / 2) / 2)))
        if skin == "plaster":
            H.half_timber(b, -w / 2, -d / 2, w / 2, zf, y + 0.12, y + 2.9, "dark_wood", 1.3)
        for x in (-w / 2 + 1.35, w / 2 - 1.35):
            H.window(b, (x, y + 1.6, zf + 0.05), FRONT, 0.8, 1.4, "window_glow" if k in lit else "lancet_window",
                     "dark_wood")
            H.window(b, (x, y + 1.6, -d / 2 - 0.05), BACK, 0.8, 1.4, "lancet_window", "dark_wood", sill=False)
            k += 1
        y += 2.9
    rise = w * 0.95
    H.gable_roof(b, -w / 2, -d / 2, w / 2, zf, y, rise, "slate", skin, ridge="z", overhang=0.3, rake=0.35, thick=0.14,
                 trim="dark_wood", under="dark_wood", end_cell=1.0 if skin == "manor_siding" else 2.0)
    H.window(b, (0.0, y + 1.3, zf + 0.02), FRONT, 0.7, 1.3, "window_glow" if 5 in lit else "lancet_window", "dark_wood")
    b.merge(box(0.05, 1.0, 0.05, "wrought_iron", center=(0.0, y + rise + 0.6, zf + 0.2)))
    x, z, top = -side * (w / 2 - 0.6), -d / 2 + 1.6, y + rise + 0.6
    b.merge(box(0.7, top - y + 0.4, 0.7, "brick", center=(x, (top + y - 0.4) / 2, z)))
    b.merge(box(0.85, 0.14, 0.85, "stone", center=(x, top + 0.07, z)))
    b.merge(cylinder(0.14, 0.11, 0.45, "terracotta", 8, "y", (x, top + 0.36, z)))
    _door(m, side * (w / 2 - 1.3), 0.4, d / 2 + 0.5)
    return w, y, d


def gothic_cottage(m, b, rng):
    """A low stone cottage sinking under a steep mossy roof, its chimney leaning."""
    w, d, h = rng.pick([7.0, 8.0]), 5.5, 2.7
    H.floor_slab(b, -w / 2 - 0.1, -d / 2 - 0.1, w / 2 + 0.1, d / 2 + 0.1, -0.1, 0.2, "stone")
    H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.2, h, "moss_stone", 2.0)
    side = rng.pick([-1, 1])
    dx = side * 0.8
    H.door(b, (dx, 0.2, d / 2), FRONT, 1.0, 2.0, "weathered", "dark_wood", 0.14)
    for x, lit in ((dx - side * 2.0, True), (dx + side * 1.7, rng.random() < 0.5)):
        H.window(b, (x, 1.6, d / 2), FRONT, 0.9, 0.9, "window_glow" if lit else "lancet_window", "dark_wood")
    H.window(b, (0.0, 1.6, -d / 2), BACK, 0.9, 0.9, "lancet_window", "dark_wood", sill=False)
    H.gable_roof(b, -w / 2, -d / 2, w / 2, d / 2, h, 3.4, rng.pick(["rotted_shingle", "slate"]), "moss_stone",
                 ridge="x", overhang=0.45, rake=0.3, thick=0.2, trim="dark_wood", under="dark_wood")
    x = -side * (w / 2 + 0.3)
    b.merge(N.limb([(x, -0.05, 0.0), (x, h, 0.0), (x - side * 0.15, h + 4.0, 0.0)], [0.75, 0.6, 0.42], "stone", 6))
    b.merge(box(0.9, 0.14, 0.9, "gravestone", center=(x - side * 0.15, h + 4.05, 0.0)))
    b.merge(box(1.4, 0.5, 0.5, "bark", center=(dx + side * 2.0, 0.25, d / 2 + 0.4)))          # firewood under the eaves
    _door(m, dx, 0.2, d / 2)
    return w, h, d
