"""What can be found and used in the backrooms, as shapes: ways out, things to work, things to pick up.

    things.still(kind, s, soft, spot, plan)     # the part of a fixture that never moves, put into a chunk's shapes
    things.moving(kind, s, which)               # the part that does, or a thing that lies about, round its own origin
    things.pose(kind, k)                        # where the moving part is when it's open (or turned) k: 0 to 1
    things.HOLD[kind]                           # where a hand takes hold of it: (x, y, z) from the spot, shut

A spot's own frame: its origin on the floor at the wall's foot, Y up, Z out into the room, X to the right of whoever
stands with their back to the wall.
"""
import math

import numpy as np

from .shape import place

STEEL, BRASS, RED = (0.62, 0.63, 0.62), (0.80, 0.58, 0.26), (0.50, 0.06, 0.04)
DARK, WHITE, YELLOW = (0.05, 0.05, 0.05), (0.85, 0.85, 0.82), (0.75, 0.52, 0.14)
PARTY = ((0.85, 0.12, 0.16), (0.08, 0.35, 0.75), (0.95, 0.62, 0.05), (0.15, 0.60, 0.20), (0.50, 0.18, 0.70))
LOCKERS = ((0.32, 0.40, 0.42), (0.42, 0.36, 0.28), (0.36, 0.38, 0.30))

HOLD = {"door": (0.38, 1.02, 0.09), "lift": (0.0, 1.15, 0.06), "front": (0.06, 1.05, 0.10), "hatch": (0.0, 1.35, 0.14),
        "valve": (0.0, 1.12, 0.36), "switch": (0.13, 1.30, 0.34), "bell": (0.32, 1.06, 0.36),
        "locker": (0.17, 1.02, 0.24),
        "funrooms": (0.36, 0.98, 0.09), "poolrooms": (0.0, 1.05, 0.05),
        "street": (0.38, 1.02, 0.09), "hub": (0.0, 1.20, 0.10), "gate": (0.0, 1.10, 0.05),
        "drawers": (0.0, 0.88, 0.50), "room_door": (0.38, 1.02, 0.06),
        "slide": (0.0, 0.95, 0.45), "ladder": (0.0, 0.35, 0.10), "ghost": (0.0, 1.3, 0.0)}
LIES = ("battery", "drink", "note", "loose", "anchor", "key", "torch")
LOOSE = ("mug", "bottle", "tin", "half brick", "ball", "spanner")


def frame(spot):
    """A spot's own frame as a matrix, in metres from its chunk's corner."""
    return place((spot["x"], spot["y"], spot["z"]), spot["yaw"])


# -- what stays where it is -------------------------------------------------------------------------------------------
def _case(s, m, wide, high, deep, thick, look, tint):
    """A doorway's frame, standing out of the wall."""
    for x in (-1, 1):
        s.box((x * (wide + thick) / 2, (high + thick) / 2, deep / 2), (thick, high + thick, deep), look, tint, matrix=m,
              faces="lruf")
    s.box((0, high + thick / 2, deep / 2), (wide, thick, deep), look, tint, matrix=m, faces="udf")


def on(s, m, x, y, z, wide, high, look, tint=(1, 1, 1), glow=0.0, fit=True):
    """A flat picture facing out of the wall, x and y being its middle."""
    r = m[:3, :3]
    s.quad(r @ (x - wide / 2, y - high / 2, z) + m[:3, 3], r @ (wide, 0, 0), r @ (0, high, 0), look, tint, glow,
           fit=fit)


def _at(m, *p):
    return m[:3, :3] @ p + m[:3, 3]


def _sign(s, soft, m, y=2.32):
    s.box((0, y, 0.07), (0.50, 0.19, 0.10), "metal", (0.3, 0.3, 0.3), matrix=m, faces="lrudf")
    on(s, m, 0, y, 0.122, 0.46, 0.16, "exit_sign", glow=2.6)
    soft.halo(_at(m, 0, y, 0.25), 0.7, (0.25, 0.95, 0.5), 0.22)


def _door(s, soft, m, spot, plan):
    _case(s, m, 0.94, 2.06, 0.09, 0.07, "metal", (0.32, 0.33, 0.33))
    on(s, m, 0, 1.03, 0.040, 0.94, 2.06, "plain", (0.75, 0.95, 0.85), 0.5)
    _sign(s, soft, m)


def _hatch(s, soft, m, spot, plan):
    top = float(plan.top[spot["cell"]]) - spot["y"]
    for x in (-0.20, 0.20):
        s.tube(_at(m, x, 0, 0.14), _at(m, x, top, 0.14), 0.022, "metal", 8, YELLOW)
        for y in np.arange(0.4, top, 0.8):
            s.tube(_at(m, x, y, 0), _at(m, x, y, 0.14), 0.014, "metal", 6, YELLOW)
    for y in np.arange(0.30, top - 0.05, 0.30):
        s.tube(_at(m, -0.20, y, 0.14), _at(m, 0.20, y, 0.14), 0.016, "metal", 7, YELLOW)
    mid = _at(m, 0, top, 0.48)
    k = place(mid)
    s.lathe([(0.44, -0.07), (0.44, 0.0)], "metal", 20, k, (0.35, 0.35, 0.34))
    s.lathe([(0.35, 0.0), (0.35, -0.07), (0.44, -0.07)], "metal", 20, k, (0.35, 0.35, 0.34))
    s.lathe([(0.35, -0.012), (0.0, -0.011)], "lamp", 20, k, (0.72, 0.86, 1.0), 2.4)
    soft.halo(mid - (0, 0.25, 0), 1.3, (0.6, 0.8, 1.0), 0.25)


def _lift(s, soft, m, spot, plan):
    _case(s, m, 1.24, 2.10, 0.12, 0.14, "metal", (0.45, 0.45, 0.46))
    on(s, m, 0, 1.05, 0.040, 1.24, 2.10, "plain", (0.95, 0.88, 0.70), 1.1)
    s.box((0.86, 1.15, 0.03), (0.14, 0.26, 0.05), "metal", (0.5, 0.5, 0.5), matrix=m, faces="lrudf")
    s.box((0, 2.36, 0.06), (0.52, 0.16, 0.08), "metal", (0.2, 0.2, 0.2), matrix=m, faces="lrudf")
    for k in range(5):
        s.box((-0.18 + 0.09 * k, 2.36, 0.105), (0.055, 0.055, 0.01), "lamp", (1.0, 0.45, 0.10), 1.6 if k == 1 else 0.05,
              matrix=m, faces="f")


def _front(s, soft, m, spot, plan):
    _case(s, m, 1.60, 2.20, 0.12, 0.16, "dark_wood" if "dark_wood" in s.index else "plain", (1, 1, 1))
    on(s, m, 0, 1.10, 0.042, 1.60, 2.20, "plain", (0.80, 0.90, 1.0), 1.0)
    _sign(s, soft, m, 2.52)


def _valve(s, soft, m, spot, plan):
    top = float(plan.top[spot["cell"]]) - spot["y"]
    rust = "rust" if "rust" in s.index else "metal"
    s.tube(_at(m, 0, 0, 0.20), _at(m, 0, top, 0.20), 0.085, rust, 12)
    for y in (0.35, 0.92, 1.32, 2.1):
        s.tube(_at(m, 0, y - 0.02, 0.20), _at(m, 0, y + 0.02, 0.20), 0.13, rust, 12, caps=True)
    s.tube(_at(m, 0, 1.12, 0.20), _at(m, 0, 1.12, 0.34), 0.05, rust, 10)
    s.ball(_at(m, 0, 1.12, 0.20), 0.125, rust, rows=8, sides=14)


def _switch(s, soft, m, spot, plan):
    s.box((0, 1.28, 0.13), (0.72, 1.12, 0.26), "metal", (0.42, 0.46, 0.42), matrix=m, faces="lrudf")
    on(s, m, 0, 1.28, 0.262, 0.70, 1.10, "cabinet" if "cabinet" in s.index else "steel_door")
    s.box((0.13, 1.30, 0.275), (0.09, 0.30, 0.03), "metal", (0.25, 0.25, 0.25), matrix=m, faces="lrudf")
    top = float(plan.top[spot["cell"]]) - spot["y"]
    for x in (-0.22, 0.22):
        s.tube(_at(m, x, 1.84, 0.10), _at(m, x, top, 0.10), 0.022, "metal", 7, (0.4, 0.4, 0.4))
    s.box((-0.24, 1.66, 0.275), (0.05, 0.05, 0.03), "lamp", (1.0, 0.12, 0.05), 2.0, matrix=m, faces="lrudf")


def _bell(s, soft, m, spot, plan):
    wood = "dark_wood" if "dark_wood" in s.index else "plain"
    s.box((0, 0.50, 0.30), (1.70, 1.00, 0.44), wood, matrix=m, faces="lrf")
    s.box((0, 1.015, 0.30), (1.80, 0.05, 0.54), wood, (1.6, 1.5, 1.4), matrix=m)
    for x in (-0.55, 0.0, 0.55):
        s.box((x, 0.52, 0.53), (0.46, 0.66, 0.02), wood, (1.5, 1.4, 1.3), matrix=m, faces="lrudf")
    s.box((-0.45, 1.05, 0.30), (0.34, 0.03, 0.24), "cloth", (0.35, 0.05, 0.05), matrix=m)
    for k in range(12):                                  # keys nobody has asked for
        x, y = -0.55 + 0.22 * (k % 6), 1.72 + 0.24 * (k // 6)
        s.box((x, y, 0.02), (0.16, 0.18, 0.04), wood, (1.4, 1.3, 1.2), matrix=m, faces="lrudf")
        if k % 5 != 2:
            s.box((x, y - 0.01, 0.05), (0.025, 0.09, 0.015), "metal", BRASS, matrix=m, faces="lrudf")


def _locker(s, soft, m, spot, plan):
    tint = LOCKERS[spot.get("which", 0) % 3]
    for x in (-0.26, 0.26):
        s.box((x, 0.95, 0), (0.02, 1.90, 0.46), "metal", tint, matrix=m)
    s.box((0, 0.95, -0.22), (0.50, 1.90, 0.02), "metal", tint, matrix=m, faces="fb")
    for y in (0.04, 1.89):
        s.box((0, y, 0), (0.54, 0.03, 0.46), "metal", tint, matrix=m)


def _drawers(s, soft, m, spot, plan):
    s.box((0, 0.66, 0.24), (0.47, 1.32, 0.46), "metal", (0.20, 0.18, 0.165), matrix=m, faces="lrub")
    on(s, m, 0, 0.66, 0.472, 0.47, 1.32, "drawers" if "drawers" in s.index else "steel_door")


def _room_door(s, soft, m, spot, plan):
    """Its frame, on both sides of the opening."""
    look = "dark_wood" if "dark_wood" in s.index else "plain"
    tint = (1.3, 1.2, 1.1) if look == "dark_wood" else (0.45, 0.44, 0.42)
    c = plan.world.cell
    for x in (-1, 1):
        s.box((x * (c - 0.035), 1.06, 0), (0.07, 2.12, c + 0.08), look, tint, matrix=m, faces="lrfb")
    s.box((0, 2.10, 0), (2 * c, 0.07, c + 0.08), look, tint, matrix=m, faces="dfbu")


def _funrooms(s, soft, m, spot, plan):
    """A door from somebody's birthday, let into a wall that has nothing to do with it."""
    on(s, m, 0, 1.30, 0.020, 2.0, 2.5, "party", fit=False)
    for k in range(9):                                   # bricks of a toy's colours round it
        for x in (-0.53, 0.53):
            s.box((x, 0.15 + 0.235 * k, 0.06), (0.12, 0.22, 0.12), "plain", PARTY[(k + (x > 0)) % 5], matrix=m,
                  faces="lrudf")
    for k in range(5):
        s.box((-0.44 + 0.22 * k, 2.20, 0.06), (0.21, 0.13, 0.12), "plain", PARTY[(k + 2) % 5], matrix=m, faces="lrudf")
    on(s, m, 0, 1.03, 0.024, 0.94, 2.08, "plain", (1.0, 0.75, 0.45), 1.2)
    for k in range(11):                                  # bunting
        x = -1.0 + 0.2 * k
        y = 2.52 - 0.22 * (1 - x * x)
        s.add([_at(m, x - 0.08, y, 0.03), _at(m, x, y - 0.20, 0.03), _at(m, x + 0.08, y, 0.03)], m[:3, 2],
              [(0, 1), (0.5, 0), (1, 1)], "cloth", [(0, 1, 2)], PARTY[k % 5], 0.15)
    for k, (x, y) in enumerate(((-0.86, 1.72), (-0.98, 1.98), (0.92, 1.84))):
        at = _at(m, x, y, 0.24)
        s.ball(at, 0.15, "plain", PARTY[(k * 2) % 5], 0.12, (1, 1.18, 1), 10, 14)
        s.tube(at - (0, 0.17, 0), _at(m, x * 0.92, 0.7, 0.05), 0.004, "plain", 4, WHITE)
    soft.halo(_at(m, 0, 1.2, 0.5), 1.5, (1.0, 0.7, 0.4), 0.16)


def _poolrooms(s, soft, m, spot, plan):
    """A tiled opening that something green and bright gets out of, and a little water."""
    for x in (-1, 1):
        s.box((x * 0.62, 1.05, 0.10), (0.30, 2.1, 0.20), "pool_tile", matrix=m, faces="lrf")
    s.box((0, 2.25, 0.10), (1.54, 0.30, 0.20), "pool_tile", matrix=m, faces="lrudf")
    s.box((0, 0.06, 0.14), (1.54, 0.12, 0.28), "pool_tile", (0.7, 0.9, 0.85), matrix=m, faces="lruf")
    on(s, m, 0, 1.11, 0.022, 0.94, 1.98, "lamp", (0.10, 0.80, 0.66), 1.3)
    soft.halo(_at(m, 0, 1.2, 0.4), 1.7, (0.2, 1.0, 0.8), 0.26)


def _street(s, soft, m, spot, plan):
    """Somebody's front door: weatherboards about it, a step, a lamp, a mailbox, and daylight round its edges."""
    pink, trim = (0.90, 0.42, 0.34), (0.86, 0.85, 0.80)
    on(s, m, 0, 1.28, 0.012, 2.72, 2.50, "plain", tuple(0.45 * q for q in pink), fit=False)
    for k in range(13):                                  # the front of a house, as far as it goes
        y = 0.10 + 0.19 * k
        for x, wide in ((-0.98, 0.80), (0.98, 0.80)) if y < 2.2 else ((0.0, 2.76), ):
            s.box((x, y, 0.022), (wide, 0.182, 0.044), "plain", tuple(q * (0.94 + 0.06 * (k % 2)) for q in pink),
                  matrix=m, faces="lrudf")
    _case(s, m, 0.96, 2.10, 0.09, 0.11, "plain", trim)
    s.box((0, 0.045, 0.30), (1.30, 0.09, 0.56), "plain", (0.44, 0.42, 0.40), matrix=m, faces="lruf")
    on(s, m, 0, 1.05, 0.024, 0.95, 2.09, "lamp", (0.50, 0.72, 1.0), 2.2)
    s.box((0.78, 1.86, 0.09), (0.10, 0.10, 0.10), "metal", DARK, matrix=m)
    s.ball(_at(m, 0.78, 1.76, 0.11), 0.06, "lamp", (1.0, 0.80, 0.50), 2.4, rows=8, sides=12)
    s.box((-0.86, 1.20, 0.10), (0.26, 0.30, 0.12), "metal", (0.70, 0.70, 0.68), matrix=m, faces="lrudf")
    s.box((-0.86, 1.33, 0.115), (0.29, 0.04, 0.17), "metal", (0.70, 0.70, 0.68), matrix=m)
    soft.halo(_at(m, 0.78, 1.76, 0.2), 0.7, (1.0, 0.78, 0.45), 0.22)
    soft.halo(_at(m, 0, 1.0, 0.35), 1.5, (0.45, 0.70, 1.0), 0.12)


def _slide(s, soft, m, spot, plan):
    """The mouth of a slide, low in a wall, and lit from somewhere down inside it."""
    from .playrooms import sweep
    r = 0.62
    pts = [_at(m, 0, 0.80, z) for z in (0.02, 0.25, 0.5, 0.8)]
    sweep(s, pts, r, (0.95, 0.62, 0.12), 20, 0.05, 1)
    for k, z in enumerate((0.30, 0.20, 0.12, 0.05)):     # rings of light that go in and in
        s.lathe([(0.60 - 0.13 * k, z), (0.60 - 0.13 * k - 0.05, z)], "lamp", 20,
                m @ place((0, 0.80, 0), 0, math.pi / 2),
                PARTY[k], 0.45)
    s.lathe([(0.60, 0.02), (0.0, 0.02)], "lamp", 20, m @ place((0, 0.80, 0), 0, math.pi / 2), (1.0, 0.62, 0.26), 0.25)
    s.box((0, 0.09, 0.62), (1.0, 0.18, 0.5), "playmat" if "playmat" in s.index else "plain", PARTY[0], matrix=m)
    soft.halo(_at(m, 0, 0.85, 1.0), 2.0, (1.0, 0.72, 0.35), 0.16)


def _hub(s, soft, m, spot, plan):
    """A way to a place that's real, or as good as: an arch of old stones, with a warm light in it."""
    stone, r, high = (0.46, 0.44, 0.42), 0.775, 1.675
    look = "concrete" if "concrete" in s.index else "plain"
    for x in (-1, 1):
        for i in range(5):
            s.box((x * (r + 0.13), high * (i + 0.5) / 5, 0.12), (0.30, high / 5 - 0.008, 0.34 + 0.03 * (i % 2)),
                  look, stone, matrix=m)
    for i in range(9):
        a = math.pi * (i + 0.5) / 9
        at = m @ place((math.cos(a) * (r + 0.13), high + math.sin(a) * (r + 0.13), 0.12))
        c, k = math.cos(a - math.pi / 2), math.sin(a - math.pi / 2)
        s.box((0, 0, 0), (0.315, 0.30, 0.34 + 0.03 * (i % 2)), look, stone,
              matrix=at @ np.array(((c, -k, 0, 0), (k, c, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)), float))
    s.box((0, 0.012, 0.22), (2 * r + 0.9, 0.024, 0.62), look, stone, matrix=m, faces="lrudf")
    a = np.linspace(0, math.pi, 17)
    rim = [(r, 0.0), *((r * math.cos(q), high + r * math.sin(q)) for q in a), (-r, 0.0), (r, 0.0)]
    for (x0, y0), (x1, y1) in zip(rim, rim[1:]):         # (its light: a fan from the middle)
        p = np.array([_at(m, *q) for q in ((0, 1.1, 0.02), (x0, y0, 0.02), (x1, y1, 0.02))])
        s.add(p, np.tile(m[:3, 2], (3, 1)), np.zeros((3, 2)) + 0.5, "lamp", np.array([[0, 1, 2]]), (1.0, 0.62, 0.30),
              0.42)
    soft.halo(_at(m, 0, 1.3, 0.7), 2.4, (1.0, 0.74, 0.42), 0.16)


STILL = {"slide": _slide, "door": _door, "hatch": _hatch, "lift": _lift, "front": _front, "valve": _valve,
         "switch": _switch,
         "bell": _bell,
         "locker": _locker, "drawers": _drawers, "room_door": _room_door, "funrooms": _funrooms,
         "poolrooms": _poolrooms, "street": _street, "hub": _hub}
# how far out of the wall and how high its lamp is, its colour, and how far it reaches
LAMPS = {"slide": (1.4, 1.0, (1.5, 1.0, 0.45), 8.0), "door": (0.25, 2.3, (0.10, 0.45, 0.25), 3.0),
         "hatch": (0.5, 2.6, (0.9, 1.2, 1.6), 5.0),
         "funrooms": (0.6, 1.6, (1.5, 1.0, 0.6), 5.0), "poolrooms": (0.6, 1.2, (0.15, 1.6, 1.25), 6.0),
         "street": (0.6, 1.7, (1.3, 1.1, 0.8), 5.0), "hub": (0.9, 1.6, (2.2, 1.55, 0.95), 8.0),
         "front": (0.4, 2.4, (0.2, 0.5, 0.3), 3.5)}


def still(kind, s, soft, spot, plan):
    if kind in STILL:
        STILL[kind](s, soft, frame(spot), spot, plan)


def light(plan):
    """Puts the lamps of a plan's fixtures in."""
    for spot in plan.spots:
        if spot["kind"] in LAMPS:
            out, y, colour, reach = LAMPS[spot["kind"]]
            plan.lamp(*_at(frame(spot), 0, y, out), colour, reach)


# -- what moves -------------------------------------------------------------------------------------------------------
def _leaf(s, wide, high, look):
    """A door's leaf, hung at x = 0; its front is towards Z."""
    s.box((wide / 2, high / 2, 0), (wide, high, 0.045), look, fit=True)
    for z in (1, -1):
        s.tube((wide - 0.09, 1.0, 0), (wide - 0.09, 1.0, z * 0.075), 0.012, "metal", 8, BRASS)
        s.ball((wide - 0.09, 1.0, z * 0.085), 0.030, "metal", BRASS, rows=6, sides=10)


def _wheel(s, r=0.19, n=20):
    s.pipe([(r * math.sin(k * 2 * math.pi / n), r * math.cos(k * 2 * math.pi / n), 0.0) for k in range(n + 1)], 0.017,
           "metal", 8, RED)
    for k in range(5):
        a = k * 2 * math.pi / 5
        s.tube((0, 0, -0.02), (r * math.sin(a), r * math.cos(a), 0), 0.011, "metal", 6, RED)
    s.tube((0, 0, -0.05), (0, 0, 0.03), 0.032, "metal", 10, STEEL, caps=True)


def _torch(s):
    """Its lamp towards -Z, as it lies in a hand."""
    m = place((0, 0, 0.09), 0, -math.pi / 2)
    s.lathe([(0.0, 0.0), (0.019, 0.0), (0.019, 0.125), (0.024, 0.13), (0.032, 0.165), (0.032, 0.185)], "metal", 14, m,
            (0.13, 0.14, 0.15))
    s.lathe([(0.030, 0.183), (0.0, 0.180)], "lamp", 14, m, (1.0, 0.95, 0.82), 3.0)
    for k in range(4):
        s.lathe([(0.021, 0.02 + 0.024 * k), (0.021, 0.030 + 0.024 * k)], "plain", 14, m, (0.03, 0.03, 0.03))
    s.box((0, 0.021, 0.0), (0.012, 0.008, 0.022), "plain", (0.8, 0.25, 0.05))


def _can(s, r, h, look, sides=16):
    """A picture once round a can, its seam at the back."""
    a = np.linspace(0, 2 * math.pi, sides + 1)
    ring, i = np.stack([np.sin(a), 0 * a, np.cos(a)], 1), np.arange(sides)
    n = sides + 1
    s.add(np.concatenate([ring * r - (0, h, 0), ring * r + (0, h, 0)]), np.concatenate([ring, ring]),
          np.stack([np.tile(a / math.pi, 2), np.repeat((0.0, 1.0), n)], 1), look,
          np.concatenate([np.stack([i, i + 1, i + n + 1], 1), np.stack([i, i + n + 1, i + n], 1)]))


def _loose(s, which):
    name = LOOSE[which % len(LOOSE)]
    if name == "mug":
        tint = PARTY[which // 7 % 5]
        s.lathe([(0.0, -0.045), (0.036, -0.045), (0.040, 0.045), (0.036, 0.045), (0.033, -0.038), (0.0, -0.038)],
                "plain", 16,
                tint=tint)
        s.pipe([(0.038, 0.028, 0), (0.066, 0.018, 0), (0.066, -0.014, 0), (0.038, -0.028, 0)], 0.006, "plain", 6, tint)
    elif name == "bottle":
        s.lathe([(0, -0.11), (0.034, -0.11), (0.036, 0.03), (0.013, 0.07), (0.013, 0.115), (0, 0.115)], "metal", 14,
                tint=(0.10, 0.22, 0.10))
    elif name == "tin":
        s.lathe([(0, -0.05), (0.042, -0.05), (0.042, 0.05), (0, 0.05)], "metal", 16, tint=(0.6, 0.6, 0.58))
        s.lathe([(0.0425, -0.036), (0.0425, 0.036)], "plain", 16, tint=(0.60, 0.16, 0.10))
    elif name == "half brick":
        s.box((0, 0, 0), (0.11, 0.065, 0.10), "plain", (0.42, 0.16, 0.10))
    elif name == "ball":
        s.ball((0, 0, 0), 0.036, "cloth", (0.62, 0.70, 0.10), rows=8, sides=12)
    else:
        s.box((0, 0, 0), (0.022, 0.012, 0.17), "metal", STEEL)
        s.lathe([(0.016, -0.007), (0.026, -0.007), (0.026, 0.007), (0.016, 0.007)], "metal", 12, place((0, 0, 0.095)),
                STEEL)
        for x in (-1, 1):
            s.box((x * 0.017, 0, -0.10), (0.014, 0.014, 0.036), "metal", STEEL)


def _device(s):
    """An anchor: three brass feet, a stem, and a weight that hangs still in two hoops."""
    for k in range(3):
        a = k * 2 * math.pi / 3
        s.pipe([(0.15 * math.sin(a), 0.0, 0.15 * math.cos(a)), (0.09 * math.sin(a), 0.07, 0.09 * math.cos(a)),
                (0, 0.10, 0)],
               0.010, "metal", 7, BRASS)
    s.lathe([(0.03, 0.08), (0.018, 0.11), (0.018, 0.20), (0.03, 0.21)], "metal", 12, tint=BRASS)
    n = 18
    for yaw in (0.0, math.pi / 2):
        m = place((0, 0.31, 0), yaw)
        s.pipe([_at(m, 0.10 * math.sin(k * 2 * math.pi / n), 0.10 * math.cos(k * 2 * math.pi / n), 0)
                for k in range(n + 1)],
               0.006, "metal", 6, BRASS)
    s.ball((0, 0.31, 0), 0.045, "lamp", (0.35, 0.75, 1.0), 1.5, rows=8, sides=12)
    s.tube((0, 0.265, 0), (0, 0.41, 0), 0.004, "metal", 5, BRASS)


def _gate(s):
    """0.6 m of bars, as high as a door."""
    iron = (0.16, 0.16, 0.17)
    for x in np.arange(0.06, 0.60, 0.12):
        s.tube((x, 0.03, 0), (x, 2.28, 0), 0.012, "metal", 7, iron)
    for y in (0.10, 1.10, 2.20):
        s.box((0.30, y, 0), (0.60, 0.05, 0.022), "metal", iron)


def _wet_sign(s):
    for z in (1, -1):
        m = place((0, 0, z * 0.13), 0 if z > 0 else math.pi, -0.20)
        s.box((0, 0.31, 0), (0.30, 0.62, 0.014), "plain", (0.78, 0.55, 0.04), matrix=m)
        s.quad(_at(m, -0.14, 0.06, 0.008), m[:3, :3] @ (0.28, 0, 0), m[:3, :3] @ (0, 0.52, 0), "wet_sign", fit=True)


def moving(kind, s, which=0):
    """See the module's doc. False if there's no such part."""
    if kind == "door":
        _leaf(s, 0.92, 2.04, "steel_door")
    elif kind == "room_door":
        _leaf(s, 1.06, 2.06, next((n for n in ("hotel_door", "wood_door") if n in s.index), "steel_door"))
    elif kind == "funrooms":
        s.box((0.46, 1.03, 0), (0.92, 2.04, 0.045), "plain", PARTY[1])
        for k in range(4):
            s.ball((0.24 + 0.42 * (k % 2), 0.55 + 0.85 * (k // 2), 0.02), 0.13, "plain", PARTY[(k * 2) % 5],
                   squash=(1, 1, 0.12))
        s.ball((0.83, 1.0, 0.055), 0.042, "plain", PARTY[2], rows=8, sides=12)
    elif kind == "street":                               # six panels, a slot for letters, a round knob
        teal = (0.05, 0.30, 0.32)
        s.box((0.455, 1.03, 0), (0.91, 2.04, 0.045), "plain", teal)
        for x in (0.255, 0.655):
            for y, high in ((0.42, 0.50), (1.17, 0.56), (1.74, 0.30)):
                s.box((x, y, 0.022), (0.28, high, 0.014), "plain", tuple(1.35 * q for q in teal), faces="lrudf")
        s.box((0.455, 0.76, 0.03), (0.26, 0.055, 0.016), "metal", BRASS, faces="lrudf")
        s.ball((0.84, 1.0, 0.055), 0.034, "metal", BRASS, rows=8, sides=12)
    elif kind == "lift":
        s.box((0.31, 1.04, 0), (0.61, 2.07, 0.03), "metal", (0.55, 0.55, 0.56))
        s.box((0.31, 1.04, 0.016), (0.44, 1.8, 0.004), "metal", (0.48, 0.48, 0.49), faces="f")
    elif kind == "front":
        s.box((0.395, 1.09, 0), (0.79, 2.17, 0.05), "hotel_door" if "hotel_door" in s.index else "steel_door", fit=True)
        s.tube((0.72, 0.85, 0.06), (0.72, 1.25, 0.06), 0.014, "metal", 8, BRASS, caps=True)
    elif kind == "hatch":
        s.lathe([(0.0, 0.0), (0.345, 0.0), (0.345, 0.03), (0.0, 0.03)], "metal", 20, tint=(0.42, 0.40, 0.36))
        s.tube((-0.09, -0.02, 0), (0.09, -0.02, 0), 0.012, "metal", 6, STEEL)
    elif kind == "valve":
        _wheel(s)
    elif kind == "switch":
        s.box((0, 0, 0), (0.05, 0.05, 0.05), "metal", STEEL)
        s.tube((0, 0, 0), (0, 0, 0.16), 0.012, "metal", 8, STEEL)
        s.ball((0, 0, 0.17), 0.030, "plain", RED, rows=8, sides=12)
    elif kind == "bell":
        s.lathe([(0.055, 0.0), (0.055, 0.008), (0.0, 0.008)], "plain", 16, tint=DARK)
        s.lathe([(0.048, 0.014), (0.044, 0.032), (0.030, 0.046), (0.0, 0.052)], "metal", 16, tint=BRASS)
        s.tube((0, 0.05, 0), (0, 0.066, 0), 0.006, "metal", 8, STEEL, caps=True)
    elif kind == "locker":
        s.box((0.25, 0.96, 0), (0.50, 1.82, 0.018), "metal", LOCKERS[which % 3])
        for k in range(5):
            s.box((0.25, 1.52 + 0.045 * k, 0.010), (0.30, 0.016, 0.004), "plain", DARK, faces="f")
        s.box((0.44, 1.02, 0.02), (0.02, 0.12, 0.025), "metal", STEEL)
    elif kind == "gate":
        _gate(s)
    elif kind == "drawers":
        s.box((0, 0.16, 0.20), (0.40, 0.03, 0.42), "metal", (0.3, 0.28, 0.25))
        s.box((0, 0.30, 0.42), (0.44, 0.31, 0.02), "metal", (0.25, 0.23, 0.21))
        s.box((0, 0.27, 0.44), (0.12, 0.03, 0.025), "metal", STEEL)
    elif kind == "battery":                              # two of them
        for x in (-0.018, 0.018):
            m = place((x, 0, 0))
            s.lathe([(0, -0.032), (0.0165, -0.032)], "metal", 12, m)
            s.lathe([(0.0165, -0.032), (0.0165, 0.012)], "plain", 12, m, (0.03, 0.03, 0.035))
            s.lathe([(0.0165, 0.012), (0.0165, 0.030), (0.006, 0.030), (0.006, 0.035), (0, 0.035)], "metal", 12, m,
                    BRASS)
    elif kind == "drink":
        s.lathe([(0.0, -0.062), (0.028, -0.062), (0.033, -0.054)], "metal", 16, tint=STEEL)
        _can(s, 0.033, 0.054, "drink")
        s.lathe([(0.033, 0.054), (0.028, 0.062), (0.026, 0.058), (0.0, 0.058)], "metal", 16, tint=STEEL)
    elif kind == "note":
        s.quad((-0.10, -0.14, 0.004), (0.20, 0, 0), (0, 0.28, 0), "note", fit=True)
        s.quad((0.10, -0.14, 0.002), (-0.20, 0, 0), (0, 0.28, 0), "plain", (0.75, 0.72, 0.62))
    elif kind == "key":
        s.lathe([(0.012, -0.003), (0.020, -0.003), (0.020, 0.003), (0.012, 0.003)], "metal", 12, tint=BRASS)
        s.box((0, 0, 0.045), (0.007, 0.006, 0.06), "metal", BRASS)
        s.box((0.010, 0, 0.066), (0.016, 0.005, 0.014), "metal", BRASS)
    elif kind == "wet_sign":
        _wet_sign(s)
    elif kind == "torch":
        _torch(s)
    elif kind == "anchor":
        _device(s)
    elif kind == "loose":
        _loose(s, which)
    else:
        return False
    return True


def pose(kind, k, side=0):
    """See the module's doc: a 4x4 matrix in the spot's own frame. side: which half, for what has two."""
    if kind in ("door", "funrooms", "street"):
        return place((-0.46, 0.0, 0.055), -1.75 * k)
    if kind == "room_door":
        return place((-0.53, 0.0, -0.03), 1.6 * k)
    if kind == "lift":
        return place((0.55 * k if side else -0.62 - 0.55 * k, 0.0, 0.05))
    if kind == "front":
        if side:
            return place((0.79, 0.0, 0.06), 1.5 * k) @ np.diag((-1.0, 1.0, 1.0, 1.0))
        return place((-0.79, 0.0, 0.06), -1.5 * k)
    if kind == "hatch":
        return place((-0.33, 2.80, 0.48), 0, 0, -2.0 * k) @ place((0.33, 0, 0))
    if kind == "valve":
        return place((0, 1.12, 0.36), 0, 0, -k * 2 * math.pi * 1.25)
    if kind == "switch":
        return place((0.13, 1.30, 0.28), 0, -0.85 + 1.7 * k)
    if kind == "bell":
        return place((0.32, 1.04 - 0.004 * k, 0.36))
    if kind == "locker":
        return place((-0.25, 0.0, 0.235), -1.7 * k)
    if kind == "gate":
        return place((-0.30, 0.0, 0.0), 1.5 * k)
    if kind == "drawers":
        return place((0, 0.58, 0.02 + 0.32 * k))
    return np.eye(4)
