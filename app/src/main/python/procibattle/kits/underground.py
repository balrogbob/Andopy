"""Sewers and metro kit: modular sewer pieces on the 8 m grid (straight,
corner, tee, cross, a dead end under a manhole, a weir and an outfall), a
double-track metro tunnel and an island-platform station (any length), a
ticket hall with turnstiles and a street entrance; a metro train whose
doors slide open; turnstiles, ticket machines, benches, signals, a vent fan,
valves, a ladder and debris; rats, a sewer alligator and pigeons; street,
track and tunnel ground tiles and sewer-network and metro-line patches
(atlas layout "works"). Original designs; nothing carries writing.

Sewer pieces are 8 x 8 m centred on the origin: the channel bed is at
y = 0, the water at meta["water_level"] and the walkways either side at
meta["walkway"]; walls rise to 3.6 m and a ceiling slab closes them unless
roof = 0. meta["open"] lists the open sides ("n" = -z, "s" = +z, "e" = +x,
"w" = -x), each with a "sewer" socket at walkway height. Metro tunnels and
stations run along +x from x = 0 ("end_a" / "end_b"); the rails' tops are
at meta["rail_top"] and the platform at meta["platform"], which is where
the train's floor stands when it is placed on the rails (y = rail top).
The street entrance goes down below y = 0 to meta["depth"]. Ground tiles
are 8 x 8 m, top surface at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import beast, registry, scatter
from ..mesh import Mesh, box, cylinder, flat_poly, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import floor, meta_size
from .grassland import beast_animal

LAYOUT = "works"
TAU = N.TAU

CELL, HALF = 0.4, 4.0                     # the sewer grid: 20 x 20 cells of 0.4 m over an 8 m tile
CHAN, WALK, WALL = 1.2, 2.8, 3.6          # half widths of the channel, the walkways and the walls
WALKWAY, WATER, WALL_H, CEIL = 0.9, 0.5, 3.6, 0.4
DIRS = {"n": (0.0, -1.0), "s": (0.0, 1.0), "e": (1.0, 0.0), "w": (-1.0, 0.0)}
RAIL_TOP, PLATFORM = 0.2, 1.2


def _rng(*key):
    return N.rng_for("underground", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- sewers

SEWERS = {"straight": "ns", "corner": "se", "tee": "sew", "cross": "nsew", "end": "s", "weir": "ns", "outfall": "s"}


def _classify(open_sides, x, z):
    """What fills the sewer grid at (x, z): 3 channel, 2 walkway, 1 wall, 0 nothing."""
    best = 0
    for half, cls in ((CHAN, 3), (WALK, 2), (WALL, 1)):
        inside = abs(x) < half and abs(z) < half
        for d in open_sides:
            dx, dz = DIRS[d]
            along = x * dx + z * dz
            across = abs(x * dz - z * dx)
            inside = inside or (along > 0 and across < half)
        if inside:
            best = max(best, cls)
    return best


def turn_sides(sides, turn):
    """The open sides of a piece after turning it by turn (a multiple of 90 degrees) about y."""
    k = int(round(turn / (math.pi / 2))) % 4
    order = ["s", "e", "n", "w"]                         # +z -> +x -> -z -> -x under rot_y(+90)
    return "".join(sorted(order[(order.index(c) + k) % 4] for c in sides))


def sewer(variant="straight", seed=0, roof=1):
    """One 8 x 8 m sewer piece. straight, corner (s and e), tee (s, e, w),
    cross, end (s; a ladder up a manhole shaft, "manhole" socket on the
    ceiling), weir (a low wall across the channel; the water stands higher
    upstream, meta["drop"]) and outfall (s; the channel runs out through
    bars in the end wall, meta["outfall"])."""
    rng = _rng("sewer", variant, seed)
    sides = SEWERS[variant]
    m = _model(f"underground_sewer_{variant}_{seed}", "tile")
    b = Mesh()
    m.add("body", b)
    n = int(2 * HALF / CELL)
    with uv_density(1.0):
        rows = []                                                         # runs of like cells, row by row
        for j in range(n):
            z = -HALF + (j + 0.5) * CELL
            runs, i = [], 0
            while i < n:
                cls = _classify(sides, -HALF + (i + 0.5) * CELL, z)
                k = i
                while k + 1 < n and _classify(sides, -HALF + (k + 1.5) * CELL, z) == cls:
                    k += 1
                runs.append((i, k, cls))
                i = k + 1
            rows.append(runs)
        j = 0
        while j < n:                                                      # rows with the same runs make one block
            j1 = j
            while j1 + 1 < n and rows[j1 + 1] == rows[j]:
                j1 += 1
            z0, z1 = -HALF + j * CELL, -HALF + (j1 + 1) * CELL
            z, d = (z0 + z1) / 2, z1 - z0
            for i, k, cls in rows[j]:
                x0, x1 = -HALF + i * CELL, -HALF + (k + 1) * CELL
                cx, w = (x0 + x1) / 2, x1 - x0
                if cls == 3:
                    b.merge(box(w, 0.1, d, "sludge", center=(cx, 0.05, z)))
                    b.merge(box(w, 0.02, d, "sewer_water", center=(cx, WATER, z)))
                elif cls == 2:
                    b.merge(box(w, WALKWAY, d, "wet_stone", center=(cx, WALKWAY / 2, z), top=(1.0, 1.0)))
                elif cls == 1:
                    b.merge(box(w, WALL_H, d, "sewer_brick", center=(cx, WALL_H / 2, z)))
            j = j1 + 1
        if roof:
            b.merge(box(2 * WALL, CEIL, 2 * WALL, "sewer_brick", center=(0.0, WALL_H + CEIL / 2, 0.0)))
        for sx, z in ((1.0, -1.5), (-1.0, 1.5)):                          # pipes and stains on the walls
            if _classify(sides, sx * (WALK + 0.4), z) == 1:
                b.merge(cylinder(0.18, 0.18, 0.5, "pipe_run", 8, "x", (sx * (WALK - 0.1), 2.2, z)))
                b.merge(box(0.02, 1.4, 0.8, "outfall_stain", center=(sx * (WALK - 0.01), 1.6, z)))
        if sides == "ns":
            b.merge(cylinder(0.06, 0.06, 2 * HALF, "pipe_run", 6, "z", (WALK - 0.15, WALL_H - 0.4, 0.0)))
        for _ in range(rng.randrange(1, 4)):                              # moss and slime where the walls stay wet
            sx, z = rng.pick([-1.0, 1.0]), rng.uniform(-3.0, 3.0)
            if _classify(sides, sx * (WALK + 0.4), z) == 1 and abs(z) > 0.6:
                b.merge(box(0.02, rng.uniform(0.3, 0.8), rng.uniform(0.6, 1.4), rng.pick(["moss", "slime"]),
                            center=(sx * (WALK - 0.02), WALKWAY + 0.25, z)))
        if variant == "end":
            _ladder(b, 0.0, -WALK + 0.05, WALKWAY, WALL_H + CEIL + 0.2)
            b.merge(box(1.4, WALKWAY, 1.0, "wet_stone", center=(0.0, WALKWAY / 2, -WALK + 0.9)))
            if roof:
                b.merge(cylinder(0.45, 0.45, 0.02, "iron", 12, "y", (0.0, WALL_H + CEIL + 0.01, -WALK + 0.5)))
            asm.add_socket(m, "manhole", (0.0, WALL_H + CEIL, -WALK + 0.5), (0.0, 1.0, 0.0), part="body", kind="shaft")
        elif variant == "weir":
            b.merge(box(2 * CHAN, WATER + 0.3, 0.3, "concrete", center=(0.0, (WATER + 0.3) / 2, 0.0)))
            b.merge(box(2 * CHAN, 0.02, HALF - 0.15, "sewer_water", center=(0.0, WATER + 0.25, -(HALF + 0.15) / 2)))
            m.meta["drop"] = 0.25
        elif variant == "outfall":
            for k in range(7):
                x = -CHAN + (k + 0.5) * 2 * CHAN / 7
                b.merge(cylinder(0.04, 0.04, 2.6, "iron", 6, "y", (x, 1.3, -WALK + 0.1)))
            b.merge(box(2 * CHAN, 0.15, 0.2, "iron", center=(0.0, 2.6, -WALK + 0.1)))
            m.meta["outfall"] = True
    for d in sides:
        dx, dz = DIRS[d]
        asm.add_socket(m, d, (dx * HALF, WALKWAY, dz * HALF), (dx, 0.0, dz), part="body", kind="sewer")
    m.meta.update(open=list(sides), walkway=WALKWAY, water_level=WATER, water=True, walkable=True,
                  footprint=[8.0, 8.0], roof=bool(roof))
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    m.meta["footprint"] = [8.0, 8.0]
    return m


def _ladder(b, x, z, y0, y1, mat="iron"):
    for s in (-1, 1):
        b.merge(box(0.05, y1 - y0, 0.05, mat, center=(x + s * 0.22, (y0 + y1) / 2, z + 0.12)))
    for k in range(int((y1 - y0) / 0.3)):
        b.merge(box(0.44, 0.03, 0.03, mat, center=(x, y0 + 0.2 + 0.3 * k, z + 0.12)))


def sewer_clips(variant, seed):
    return H.idle(lambda: sewer(variant, seed))


# --------------------------------------------------------------------------- metro

METRO = ["tunnel", "station", "concourse", "entrance"]


def _track(b, L, z, rng):
    """One metro track along +x at z: sleepers on concrete, two rails and a covered third rail."""
    b.merge(box(L, 0.1, 2.6, "ballast", center=(L / 2, 0.05, z)))
    n = int(L / 0.7)
    for k in range(n):
        b.merge(box(0.22, 0.08, 2.2, "sleeper", center=((k + 0.5) * L / n, 0.12, z)))
    for s in (-1, 1):
        b.merge(box(L, 0.08, 0.07, "rail_steel", center=(L / 2, RAIL_TOP - 0.04, z + s * 0.72)))
    b.merge(box(L, 0.12, 0.25, "third_rail", center=(L / 2, 0.22, z + 1.2)))


def metro(variant="tunnel", seed=0, length=0.0, roof=1):
    """The metro: a double-track tunnel (length along +x, 0: 16 m) with
    signals; an island platform station between the tracks (0: 32 m) with
    columns, benches and a stair up ("exit" socket); a ticket hall with a
    row of turnstiles ("gates" socket); and a street entrance whose stair
    goes down to meta["depth"]."""
    rng = _rng("metro", variant, seed)
    m = _model(f"underground_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "tunnel":
            L = length or 16.0
            w, h = 10.0, 5.0
            b.merge(box(L, 0.2, w, "concrete", center=(L / 2, -0.1 + 0.1, 0.0)))
            for z in (-2.2, 2.2):
                _track(b, L, z, rng)
            for s in (-1, 1):
                b.merge(box(L, h, 0.4, "tunnel_lining", center=(L / 2, h / 2, s * (w / 2 + 0.2))))
                b.merge(box(L, 0.4, 0.5, "concrete", center=(L / 2, 0.8, s * (w / 2 - 0.25))))     # a walk ledge
                b.merge(cylinder(0.08, 0.08, L, "cable_bundle", 6, "x", (L / 2, 2.4, s * (w / 2 - 0.1))))
            b.merge(box(L, 0.6, 0.3, "concrete", center=(L / 2, 0.3, 0.0)))
            if roof:
                b.merge(box(L, 0.4, w + 0.8, "tunnel_lining", center=(L / 2, h + 0.2, 0.0)))
            for x in [L * (k + 0.5) / max(1, int(L / 16)) for k in range(max(1, int(L / 16)))]:
                b.merge(box(0.3, 0.5, 0.2, "paint_black", center=(x, 3.0, -w / 2 + 0.1)))
                b.merge(box(0.18, 0.18, 0.02, "signal_lamp", center=(x, 3.1, -w / 2 + 0.21)))
                asm.add_socket(m, f"signal_{int(x)}", (x, 3.1, -w / 2 + 0.3), (0.0, 0.0, 1.0), part="body",
                               kind="light")
            m.meta.update(tracks=[-2.2, 2.2])
            asm.box_collider(m, "body", (0.0, 0.0, -w / 2 - 0.4), (L, h, -w / 2))
            asm.box_collider(m, "body", (0.0, 0.0, w / 2), (L, h, w / 2 + 0.4))
        elif variant == "station":
            L = length or 32.0
            pw, w, h = 7.0, 16.0, 5.5
            tz = pw / 2 + 1.5
            b.merge(box(L, 0.1, w, "concrete", center=(L / 2, 0.05, 0.0)))
            for z in (-tz, tz):
                _track(b, L, z, rng)
            b.merge(box(L, PLATFORM, pw, "concrete", center=(L / 2, PLATFORM / 2, 0.0)))
            flat_poly([(0.0, -pw / 2), (L, -pw / 2), (L, pw / 2), (0.0, pw / 2)], PLATFORM + 0.01, "floor_tile",
                      cell=2.0, mesh=b)
            for s in (-1, 1):
                b.merge(box(L, 0.02, 0.5, "platform_edge", center=(L / 2, PLATFORM + 0.02, s * (pw / 2 - 0.25))))
                b.merge(box(L, h, 0.3, "metro_tile", center=(L / 2, h / 2, s * (w / 2 + 0.15))))
                b.merge(box(L, 0.6, 0.31, "metro_seat", center=(L / 2, 3.6, s * (w / 2 + 0.15))))  # a frieze
            for k in range(int(L / 6)):                                   # columns and benches down the platform
                x = (k + 0.5) * L / int(L / 6)
                if abs(x - L / 2) < 4.0:
                    continue
                b.merge(cylinder(0.3, 0.3, h - PLATFORM, "metro_tile", 10, "y", (x, (h + PLATFORM) / 2, 0.0)))
                if k % 2:
                    b.merge(_bench().transformed(translate(x + 1.6, PLATFORM, 0.9)))
            for k in range(int(L / 4)):
                b.merge(box(1.6, 0.08, 0.4, "light_panel", center=((k + 0.5) * L / int(L / 4), h - 0.3, 0.0)))
            for k in range(14):                                           # a stair up from mid-platform
                rise = 0.25 * (k + 1)
                b.merge(box(0.3, rise, 2.6, "concrete", center=(L / 2 - 2.4 + 0.3 * k, PLATFORM + rise / 2, 0.0)))
            for s in (-1, 1):
                b.merge(box(5.0, 1.0, 0.08, "steel", center=(L / 2 - 0.2, PLATFORM + 2.4, s * 1.35)))
            if roof:
                b.merge(box(L, 0.4, w + 0.6, "concrete", center=(L / 2, h + 0.2, 0.0)))
            asm.add_socket(m, "exit", (L / 2 + 1.8, PLATFORM + 3.5, 0.0), (1.0, 0.0, 0.0), part="body", kind="door")
            for k, z in enumerate((-tz, tz)):
                asm.add_socket(m, f"stop_{k}", (L / 2, RAIL_TOP, z), (0.0, 1.0, 0.0), part="body", kind="spot")
            m.meta.update(platform=PLATFORM, tracks=[-tz, tz], walkable=True)
            asm.box_collider(m, "body", (0.0, 0.0, -pw / 2), (L, PLATFORM, pw / 2))
            for s in (-1, 1):
                asm.box_collider(m, "body", (0.0, 0.0, min(s * w / 2, s * (w / 2 + 0.3))), (L, h,
                                 max(s * w / 2, s * (w / 2 + 0.3))))
        elif variant == "concourse":
            L, w, h = length or 16.0, 12.0, 3.6
            flat_poly([(0.0, -w / 2), (L, -w / 2), (L, w / 2), (0.0, w / 2)], 0.02, "floor_tile", cell=2.0, mesh=b)
            for s in (-1, 1):
                b.merge(box(L, h, 0.3, "metro_tile", center=(L / 2, h / 2, s * (w / 2 + 0.15))))
            if roof:
                b.merge(box(L, 0.3, w + 0.6, "concrete", center=(L / 2, h + 0.15, 0.0)))
                for k in range(int(L / 3)):
                    b.merge(box(0.4, 0.06, 1.6, "light_panel", center=((k + 0.5) * L / int(L / 3), h - 0.04, 0.0)))
            n = int((w - 2.0) / 1.2)
            for k in range(n):                                            # a line of turnstiles across the hall
                z = -w / 2 + 1.0 + (k + 0.5) * (w - 2.0) / n
                b.merge(_turnstile_body().transformed(translate(L / 2, 0.0, z)))
            for k in range(3):
                b.merge(_ticket_machine().transformed(translate(1.0, 0.0, -w / 2 + 2.0 + 1.4 * k), rot_y(-math.pi / 2)))
            asm.add_socket(m, "gates", (L / 2, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="door")
            m.meta.update(walkable=True, floor=0.0)
            for s in (-1, 1):
                asm.box_collider(m, "body", (0.0, 0.0, min(s * w / 2, s * (w / 2 + 0.3))), (L, h,
                                 max(s * w / 2, s * (w / 2 + 0.3))))
        elif variant == "entrance":
            depth, w = 5.0, 3.0
            steps = int(depth / 0.18)
            run = steps * 0.28
            b.merge(box(run + 1.6, 0.2, w + 0.8, "concrete", center=(run / 2, -depth - 0.1, 0.0)))
            for k in range(steps):
                y = -0.18 * (k + 1)
                b.merge(box(0.28, 0.18, w, "concrete", center=(0.28 * k + 0.14, y + 0.09, 0.0)))
            for s in (-1, 1):
                b.merge(box(run + 0.6, depth + 1.0, 0.25, "metro_tile", center=(run / 2, -depth / 2 + 0.5,
                                                                                 s * (w / 2 + 0.12))))
                b.merge(box(run + 0.6, 0.06, 0.06, "steel", center=(run / 2, 1.5, s * (w / 2 + 0.12))))
                for k in range(5):
                    b.merge(box(0.05, 1.0, 0.05, "steel", center=(k * run / 4, 1.0, s * (w / 2 + 0.12))))
            b.merge(box(0.25, depth + 1.0, w + 0.5, "metro_tile", center=(-0.12, -depth / 2 + 0.5, 0.0)))
            for s in (-1, 1):                                             # lamp posts at the top
                b.merge(cylinder(0.06, 0.06, 3.0, "paint_black", 6, "y", (-0.1, 1.5, s * (w / 2 + 0.4))))
                b.merge(sphere(0.25, "signal_lamp", 3, 8, (-0.1, 3.15, s * (w / 2 + 0.4))))
                asm.add_socket(m, f"lamp_{(s + 1) // 2}", (-0.1, 3.15, s * (w / 2 + 0.4)), (0.0, 1.0, 0.0),
                               part="body", kind="light")
            asm.add_socket(m, "top", (run + 0.6, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="door")
            asm.add_socket(m, "bottom", (run + 0.6, -depth, 0.0), (1.0, 0.0, 0.0), part="body", kind="door")
            m.meta.update(depth=depth, walkable=True)
            for s in (-1, 1):
                asm.box_collider(m, "body", (0.0, -depth, min(s * w / 2, s * (w / 2 + 0.25))),
                                 (run + 0.6, 1.5, max(s * w / 2, s * (w / 2 + 0.25))))
        else:
            raise ValueError(variant)
    if variant in ("tunnel", "station", "concourse"):
        H.run_sockets(m, length or {"tunnel": 16.0, "station": 32.0, "concourse": 16.0}[variant])
        m.meta["length"] = length or {"tunnel": 16.0, "station": 32.0, "concourse": 16.0}[variant]
    m.meta.update(rail_top=RAIL_TOP, roof=bool(roof))
    m.parts["body"].mesh = b if variant == "entrance" else floor(b)
    meta_size(m)
    return m


def metro_clips(variant, seed):
    return H.idle(lambda: metro(variant, seed))


def _bench():
    m = Mesh()
    m.merge(box(1.8, 0.06, 0.45, "steel", center=(0.0, 0.45, 0.0)))
    m.merge(box(1.8, 0.45, 0.05, "steel", center=(0.0, 0.7, -0.22)))
    for s in (-1, 1):
        m.merge(box(0.06, 0.45, 0.4, "paint_black", center=(s * 0.8, 0.22, 0.0)))
    return m


def _turnstile_body():
    m = Mesh()
    m.merge(box(0.35, 1.0, 0.9, "steel", center=(0.0, 0.5, 0.0)))
    m.merge(box(0.3, 0.02, 0.6, "paint_black", center=(0.0, 1.01, 0.0)))
    m.merge(box(0.06, 0.06, 0.06, "signal_lamp", center=(0.18, 0.9, 0.35)))
    return m


def _ticket_machine():
    m = Mesh()
    m.merge(box(0.8, 1.8, 0.5, "steel", center=(0.0, 0.9, 0.0)))
    m.merge(box(0.6, 0.4, 0.02, "light_panel", center=(0.0, 1.35, 0.26)))
    m.merge(box(0.4, 0.3, 0.02, "gauge_panel", center=(0.0, 0.95, 0.26)))
    m.merge(box(0.3, 0.06, 0.08, "paint_black", center=(0.0, 0.6, 0.27)))
    return m


# --------------------------------------------------------------------------- the train

TRAINS = ["car", "unit"]


def _car(b, x0, L, rng, doors, cabs=()):
    """One car along +x from x0, floor at 1.0: ribbed steel sides, windows, sliding door leaves (returned)."""
    w, h = 2.8, 3.6
    b.merge(box(L, h - 1.0, w, "metro_car", center=(x0 + L / 2, 1.0 + (h - 1.0) / 2, 0.0)))
    b.merge(box(L - 0.2, 0.3, w - 0.3, "steel", center=(x0 + L / 2, h + 0.15, 0.0)))
    b.merge(box(L - 1.0, 0.4, w - 0.4, "gunmetal", center=(x0 + L / 2, 0.75, 0.0)))
    for bx in (x0 + 2.5, x0 + L - 2.5):                                   # bogies
        b.merge(box(2.6, 0.4, 2.0, "gunmetal", center=(bx, 0.45, 0.0)))
        for k in (-0.9, 0.9):
            for s in (-1, 1):
                b.merge(cylinder(0.4, 0.4, 0.12, "steel", 10, "z", (bx + k, 0.4, s * 0.72)))
    nd = 3
    leaves = []
    for k in range(nd):
        x = x0 + (k + 0.5) * L / nd
        for s in (-1, 1):
            for wx in (x - 2.6, x + 2.6):
                b.merge(box(1.6, 1.0, 0.02, "train_window", center=(wx, 2.3, s * (w / 2 + 0.01))))
            leaves.append((x, s))
    for cab in cabs:                                                      # driving cabs at the ends
        cx = x0 if cab < 0 else x0 + L
        b.merge(box(0.04, 1.0, w - 0.6, "train_window", center=(cx + cab * 0.02, 2.5, 0.0)))
        for s in (-1, 1):
            b.merge(box(0.04, 0.25, 0.4, "paint_white", center=(cx + cab * 0.03, 1.4, s * 0.9)))
        b.merge(box(0.1, 0.6, w - 0.2, "paint_yellow", center=(cx + cab * 0.04, 1.2, 0.0)))
    for x, s in leaves:
        for k in (-1, 1):
            leaf = box(0.65, 1.95, 0.05, "metro_car", center=(0.0, 0.0, 0.0))
            leaf.merge(box(0.4, 0.8, 0.02, "train_window", center=(0.0, 0.35, s * 0.03)))
            doors.append((leaf, (x + k * 0.33, 1.0 + 0.98, s * (w / 2 + 0.03)), k))


def train(variant="car", seed=0):
    """A metro car (16 m, cabs both ends) or a three-car unit standing on
    its rails (y = 0 is the rail top); the floor is at meta["floor"] (1.0)
    to meet a platform. The door leaves slide open in "doors"."""
    rng = _rng("train", variant, seed)
    m = _model(f"underground_train_{variant}_{seed}", "vehicle")
    b = Mesh()
    m.add("body", b)
    cars = 1 if variant == "car" else 3
    L = 16.0
    doors = []
    with uv_density(1.0):
        for c in range(cars):
            x0 = c * (L + 0.6) - cars * (L + 0.6) / 2 + 0.3
            cabs = ([-1] if c == 0 else []) + ([1] if c == cars - 1 else [])
            _car(b, x0, L, rng, doors, cabs)
            if c:
                b.merge(box(0.6, 2.2, 1.4, "rubber", center=(x0 - 0.3, 2.1, 0.0)))   # the gangway between cars
    for k, (leaf, pos, side) in enumerate(doors):
        m.add(f"door_{k}", leaf, offset=pos, parent="body")
        H.joint(m, f"door_{k}", "x", 0.0, 0.6 * side, kind="slide")
    m.meta.update(floor=1.0, cars=cars, doors=len(doors), seats=cars * 40)
    asm.add_socket(m, "driver", (-cars * (L + 0.6) / 2 + 1.5, 1.0, 0.0), (-1.0, 0.0, 0.0), part="body", kind="seat")
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    asm.box_collider(m, "body", (-cars * (L + 0.6) / 2, 0.0, -1.4), (cars * (L + 0.6) / 2, 3.9, 1.4))
    return m


def train_clips(variant, seed):
    clips = H.idle(lambda: train(variant, seed))
    frames = []
    for k in range(8):
        v = train(variant, seed)
        t = 0.5 - 0.5 * math.cos(TAU * k / 8)
        for j in v.meta["joints"]:
            lo, hi = j["range"]
            v = asm.pose(v, {j["part"]: lo + (hi - lo) * t})
        frames.append(v)
    clips["doors"] = {"models": frames, "fps": 4, "loop": True, "rigid": True}
    return clips


# --------------------------------------------------------------------------- props

PROPS = ["turnstile", "ticket_machine", "bench", "signal", "vent_fan", "valve", "ladder", "debris", "sewer_grate"]


def prop(variant="turnstile", seed=0):
    """Things of the tunnels: a turnstile whose arms turn in "spin", a
    ticket machine with a lit screen, a bench, a track signal (a "light"
    socket), a vent fan that spins, a valve wheel that turns, a ladder
    (meta["height"]; a "top" socket), a heap of debris and a sewer grate."""
    rng = _rng("prop", variant, seed)
    m = _model(f"underground_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "turnstile":
            b.merge(_turnstile_body())
            arms = Mesh()
            for k in range(3):
                a = TAU * k / 3
                arms.merge(N.limb([(0.0, 0.0, 0.0), (0.05, math.sin(a) * 0.45, math.cos(a) * 0.45)], [0.03, 0.03],
                                  "steel", 5))
            m.add("arms", arms, offset=(0.2, 0.9, 0.0), parent="body")
            H.joint(m, "arms", "x", 0.0, TAU / 3, spin=TAU / 3)
        elif variant == "ticket_machine":
            b.merge(_ticket_machine())
        elif variant == "bench":
            b.merge(_bench())
        elif variant == "signal":
            b.merge(cylinder(0.06, 0.06, 2.4, "paint_black", 6, "y", (0.0, 1.2, 0.0)))
            b.merge(box(0.4, 1.1, 0.3, "paint_black", center=(0.0, 2.6, 0.0)))
            for k, mat in enumerate(("signal_lamp", "paint_red", "paint_yellow")):
                b.merge(cylinder(0.12, 0.12, 0.05, mat, 10, "z", (0.0, 2.95 - 0.33 * k, 0.16)))
                b.merge(box(0.3, 0.05, 0.18, "paint_black", center=(0.0, 3.08 - 0.33 * k, 0.24)))
            asm.add_socket(m, "light", (0.0, 2.95, 0.2), (0.0, 0.0, 1.0), part="body", kind="light")
        elif variant == "vent_fan":
            b.merge(cylinder(1.2, 1.2, 0.6, "gunmetal", 16, "z", (0.0, 1.3, 0.0)))
            b.merge(cylinder(1.05, 1.05, 0.02, "grate", 16, "z", (0.0, 1.3, 0.31)))
            b.merge(box(1.6, 0.3, 0.8, "gunmetal", center=(0.0, 0.15, 0.0)))
            fan2 = Mesh()
            for k in range(5):
                a = TAU * k / 5
                fan2.merge(N.limb([(0.0, 0.0, 0.0), (math.cos(a) * 0.95, math.sin(a) * 0.95, 0.0)], [0.12, 0.2],
                                  "steel", 4))
            fan2.merge(cylinder(0.18, 0.18, 0.2, "gunmetal", 10, "z", (0.0, 0.0, 0.0)))
            m.add("fan", fan2, offset=(0.0, 1.3, 0.1), parent="body")
            H.joint(m, "fan", "z", 0.0, TAU, spin=TAU)
        elif variant == "valve":
            b.merge(cylinder(0.15, 0.15, 1.6, "pipe_run", 10, "x", (0.0, 0.6, 0.0)))
            b.merge(cylinder(0.22, 0.22, 0.4, "gunmetal", 10, "y", (0.0, 0.7, 0.0)))
            b.merge(cylinder(0.04, 0.04, 0.5, "steel", 6, "y", (0.0, 1.1, 0.0)))
            wheel = Mesh()
            wheel.merge(S_ring(0.3, 0.03, "paint_red"))
            for k in range(3):
                a = TAU * k / 3
                wheel.merge(N.limb([(0.0, 0.0, 0.0), (math.cos(a) * 0.3, 0.0, math.sin(a) * 0.3)], [0.02, 0.02],
                                   "paint_red", 4))
            m.add("wheel", wheel, offset=(0.0, 1.35, 0.0), parent="body")
            H.joint(m, "wheel", "y", 0.0, TAU, spin=TAU)
        elif variant == "ladder":
            h = rng.uniform(3.0, 5.0)
            _ladder(b, 0.0, -0.12, 0.0, h)
            asm.add_socket(m, "top", (0.0, h, 0.0), (0.0, 1.0, 0.0), part="body", kind="climb")
            m.meta["climb"] = round(h, 2)
        elif variant == "debris":
            for _ in range(rng.randrange(4, 7)):
                c = (rng.uniform(-1.0, 1.0), 0.0, rng.uniform(-1.0, 1.0))
                b.merge(N.rock(rng, rng.uniform(0.3, 0.6), rng.pick(["sludge", "sacks", "planks", "scrap_metal"]),
                               0.5, 0.3, 0.1, 3, 6, c))
            b.merge(H.wheel(0.3, 0.15).transformed(translate(0.8, 0.3, -0.6)))
        elif variant == "sewer_grate":
            b.merge(box(1.2, 0.08, 1.2, "iron", center=(0.0, 0.04, 0.0)))
            b.merge(box(1.0, 0.02, 1.0, "grate", center=(0.0, 0.09, 0.0)))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant in ("ticket_machine", "turnstile", "vent_fan", "signal"):
        lo, hi = b.bounds()
        asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), (hi[0], hi[1], hi[2]))
    return m


def S_ring(r, t, mat, sides=16):
    """A thin ring lying in the xz plane."""
    m = Mesh()
    pts = [(math.cos(TAU * k / sides) * r, 0.0, math.sin(TAU * k / sides) * r) for k in range(sides + 1)]
    m.merge(N.limb(pts, [t] * len(pts), mat, 5, caps=False))
    return m


def prop_clips(variant, seed):
    if variant in ("turnstile", "vent_fan", "valve"):
        return asm.joint_clips(lambda: prop(variant, seed), 8, 8, "spin")
    return H.idle(lambda: prop(variant, seed))


# --------------------------------------------------------------------------- animals

ANIMALS = {
    "rat": ("quad", dict(length=0.22, shoulder=0.08, chest=(0.05, 0.05), hips=(0.06, 0.06), tuck=0.1, neck=0.03,
                         neck_r=0.03, neck_angle=0.2, head=0.06, head_r=0.03, snout=0.04, snout_r=0.015,
                         leg_r=0.012, paw=0.02, stance="digitigrade", ears="round", ear=0.02, tail="thin",
                         tail_len=0.2, tail_r=0.008, tail_lift=-0.3, coat="rat_fur", belly="fur_grey",
                         feet="hide", eyes="paint_black", tail_mat="hide"),
            ["rat_fur", "fur_dark", "fur_brown"], ("squeak", "squeak", "squeak", "squeak"), (0.8, 4.0), (3, 12)),
    "sewer_gator": ("quad", dict(length=2.2, shoulder=0.35, chest=(0.32, 0.22), hips=(0.3, 0.2), tuck=0.0,
                                 neck=0.2, neck_r=0.2, neck_angle=0.0, head=0.7, head_r=0.16, snout=0.5,
                                 snout_r=0.11, leg_r=0.08, paw=0.14, stance="sprawl", ears="small", ear=0.01,
                                 tail="thick", tail_len=1.8, tail_r=0.2, tail_lift=-0.1,
                                 coat="scales_olive", belly="hide", feet="claw", eyes="eye_yellow"),
                    ["scales_olive"], ("hiss", "hiss", "hiss", "growl"), (0.6, 3.5), (1, 1)),
    "pigeon": ("flyer", dict(body=(0.07, 0.07, 0.14), head=0.04, span=0.6, chord=0.14, hover=3.0, wing="bird",
                             ears=0.0, beak=0.025, tail=0.08, fangs=False, coat="feather_pigeon",
                             wing_mat="feather_pigeon", eyes="paint_red", beak_mat="paint_black",
                             feet="paint_red"),
               ["feather_pigeon"], ("squeak", "squeak", "squeak", "squeak"), (0.0, 0.0), (4, 12)),
}


def animal(variant="rat", seed=0):
    """Things that live down here, on procibattle.beast rigs (in the "works" atlas)."""
    return beast_animal(ANIMALS, LAYOUT, "underground", variant, seed, _rng("animal", variant, seed))


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["street", "manhole", "gutter", "track", "platform", "tunnel_floor", "sludge"]


def ground(variant="street", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. The manhole tile has a
    "manhole" socket at its cover; the track tile carries one metro track
    along x."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"street": "asphalt", "manhole": "asphalt", "gutter": "wet_asphalt", "track": "concrete",
           "platform": "floor_tile", "tunnel_floor": "concrete", "sludge": "sludge"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 2.0)
        if variant == "manhole":
            m.merge(cylinder(0.4, 0.4, 0.03, "iron", 14, "y", (0.0, 0.06, 0.0)))
        elif variant == "gutter":
            m.merge(box(0.9, 0.02, 0.5, "grate", center=(2.5, 0.06, 3.6)))
            m.merge(box(8.0, 0.15, 0.3, "concrete", center=(0.0, 0.08, 3.85)))
        elif variant == "track":
            t = Mesh()
            _track(t, 8.0, 0.0, rng)
            m.merge(t.transformed(translate(-4.0, 0.05, 0.0)))
        elif variant == "platform":
            m.merge(box(8.0, 0.02, 0.5, "platform_edge", center=(0.0, 0.06, 3.75)))
    one = H.one(f"underground_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])
    if variant == "manhole":
        asm.add_socket(one, "manhole", (0.0, 0.08, 0.0), (0.0, 1.0, 0.0), kind="shaft")
    return one


PATCHES = ["sewer_network", "metro_line"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def network(cols, rows, seed=0):
    """A tree of sewer runs over a cols x rows grid of 8 m cells: {(i, j): open sides}."""
    rng = _rng("network", seed)
    seen, links = {(cols // 2, rows // 2)}, {}
    frontier = [(cols // 2, rows // 2)]
    step = {"e": (1, 0), "w": (-1, 0), "s": (0, 1), "n": (0, -1)}
    back = {"e": "w", "w": "e", "s": "n", "n": "s"}
    while frontier:
        cell = frontier[rng.randrange(len(frontier))] if rng.uniform(0, 1) < 0.5 else frontier[-1]
        opts = [d for d, (di, dj) in step.items() if (cell[0] + di, cell[1] + dj) not in seen
                and 0 <= cell[0] + di < cols and 0 <= cell[1] + dj < rows]
        if not opts:
            frontier.remove(cell)
            continue
        d = rng.pick(opts)
        nxt = (cell[0] + step[d][0], cell[1] + step[d][1])
        links.setdefault(cell, set()).add(d)
        links.setdefault(nxt, set()).add(back[d])
        seen.add(nxt)
        frontier.append(nxt)
    return {c: "".join(sorted(s)) for c, s in links.items()}


def _piece_for(sides, rng):
    """The sewer variant and turn whose open sides are `sides`."""
    shapes = {"ns": ["straight", "straight", "weir"], "es": ["corner"], "esw": ["tee"], "ensw": ["cross"],
              "s": ["end", "end", "outfall"]}
    for k in range(4):
        for canon, variants in shapes.items():
            if turn_sides(canon, k * math.pi / 2) == sides:
                return rng.pick(variants), k * math.pi / 2
    raise ValueError(sides)


def patch(variant="sewer_network", seed=0, size=48.0, density=1.0, roof=0):
    """A stretch of the underworld, size metres a side (8 m steps).
    sewer_network: a branching tree of sewer pieces with rats, debris and
    a gator; metro_line: an island station between two lengths of tunnel
    with a train at the platform, and a ticket hall beside it. roof 0 (the
    default) leaves the ceilings off so it can be seen from above."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 2, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    extra = []

    def put(model, x, z, turn=0.0):
        extra.append((model, (x, z), turn))

    if variant == "sewer_network":
        n = int(size / 8)
        net = network(n, n, seed)
        cache = {}
        for (i, j), sides in sorted(net.items()):
            v, turn = _piece_for(sides, rng)
            if v not in cache:
                cache[v] = _kit("underground/sewer", v, seed, roof=roof)
            put(cache[v], -half + 4 + 8 * i, -half + 4 + 8 * j, turn)
            if rng.uniform(0, 1) < 0.25 * density:
                put(_kit("underground/animal", "rat", seed + i * 9 + j), -half + 4 + 8 * i + 2.0, -half + 4 + 8 * j + 0.3,
                    rng.uniform(0, TAU))
            if rng.uniform(0, 1) < 0.12 * density:
                put(_kit("underground/prop", "debris", seed + i + j), -half + 4 + 8 * i - 2.0, -half + 4 + 8 * j,
                    rng.uniform(0, TAU))
        gi, gj = rng.pick(sorted(net))
        put(_kit("underground/animal", "sewer_gator", seed), -half + 4 + 8 * gi, -half + 4 + 8 * gj, 0.0)
    elif variant == "metro_line":
        L = size
        st = min(32.0, L - 16.0)
        x0 = -half
        tun = (L - st) / 2
        put(_kit("underground/metro", "tunnel", seed, length=tun, roof=roof), x0, -4.0)
        put(_kit("underground/metro", "station", seed, length=st, roof=roof), x0 + tun, -4.0)
        put(_kit("underground/metro", "tunnel", seed + 1, length=tun, roof=roof), x0 + tun + st, -4.0)
        put(_kit("underground/train", "unit" if st >= 32 else "car", seed), x0 + tun + st / 2, -4.0 - 5.0)
        if size >= 32:
            put(_kit("underground/metro", "concourse", seed, length=min(16.0, st), roof=roof), x0 + tun,
                half - 7.0)
        for k in range(3):
            put(_kit("underground/animal", "rat", seed + k), x0 + 2 + 3 * k, -4.0 + 4.6)
    else:
        raise ValueError(variant)
    return scatter.scatter([], size, seed, [], [], None, f"underground_patch_{variant}_{seed}", LAYOUT, extra)


register("underground", "sewer", sewer, list(SEWERS), ("underground", "tile", "walkable"), LAYOUT, clips=sewer_clips,
         doc="8 m sewer pieces: straight, corner, tee, cross, a dead end under a manhole, a weir and an outfall",
         params={"roof": Param(1, 0, 1, "1: a ceiling slab over the walls; 0: open from above")})
register("underground", "metro", metro, METRO, ("underground", "building", "walkable"), LAYOUT, clips=metro_clips,
         doc="a double-track metro tunnel, an island-platform station, a ticket hall and a street entrance",
         params={"length": Param(0.0, 0.0, 120.0, "length along +x (0: the piece's own)"),
                 "roof": Param(1, 0, 1, "1: a ceiling; 0: open from above")})
register("underground", "train", train, TRAINS, ("underground", "vehicle", "train"), LAYOUT, clips=train_clips,
         doc="a metro car and a three-car unit whose doors slide open")
register("underground", "prop", prop, PROPS, ("underground", "prop"), LAYOUT, clips=prop_clips,
         doc="a turnstile, a ticket machine, a bench, a signal, a vent fan, a valve, a ladder, debris and a grate")
register("underground", "animal", animal, list(ANIMALS), ("underground", "animal", "creature"), LAYOUT,
         clips=animal_clips, doc="rats, a sewer alligator and pigeons on beast rigs")
register("underground", "ground", ground, GROUNDS, ("underground", "tile"), LAYOUT)
register("underground", "patch", patch, PATCHES, ("underground", "scatter"), LAYOUT,
         doc="a branching sewer network and a metro line with its station",
         params={"size": Param(48.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer animals and debris"),
                 "roof": Param(0, 0, 1, "1: keep the ceilings on")})
