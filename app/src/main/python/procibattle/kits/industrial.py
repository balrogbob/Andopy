"""Industrial district kit: a factory under a sawtooth roof, a warehouse
with a loading dock, a power station with banded chimneys, a cooling tower,
a row of silos, a workshop and a works office; pipe racks, chain-link
fences, conveyor galleries and a gantry crane (each any length); shipping
containers, drums, gas cylinders, a transformer, pallets, scrap and coal
heaps, a control panel and a ladle of molten metal; yard, asphalt, gravel,
slag, coal and rail-yard ground tiles and works, power, container-yard,
scrapyard and depot patches (atlas layout "works"). Original designs; the
stencils are bars and chevrons, and nothing carries writing.

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Buildings have "door" sockets at
meta["floor"]; the warehouse's loading bays have "dock" sockets at
meta["dock"]; chimneys and the cooling tower have "smoke" sockets at their
tops. Runs (pipe rack, fence, conveyor, gantry crane) go along +x from
x = 0 with "end_a" / "end_b" sockets. Ground tiles are 8 x 8 m, top surface
at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, flat_poly, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import floor, meta_size

LAYOUT = "works"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("industrial", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _solid(m, part="body", shrink=0.95, top=None):
    lo, hi = m.parts[part].mesh.bounds()
    asm.box_collider(m, part, (lo[0] * shrink, 0.0, lo[2] * shrink),
                     (hi[0] * shrink, top if top is not None else hi[1], hi[2] * shrink))


def _panel(b, x, y, z, w, h, mat, facing=1.0, proud=0.03):
    """A flat picture (a door, a shutter, a window) on a wall facing +z or -z."""
    zz = z + proud * facing
    b.poly([(x - w / 2, y, zz), (x + w / 2, y, zz), (x + w / 2, y + h, zz), (x - w / 2, y + h, zz)], mat,
           outward=(x, y + h / 2, zz - facing))


def _side_panel(b, x, y, z, w, h, mat, facing=1.0, proud=0.03):
    """The same on a wall facing +x or -x."""
    xx = x + proud * facing
    b.poly([(xx, y, z - w / 2), (xx, y, z + w / 2), (xx, y + h, z + w / 2), (xx, y + h, z - w / 2)], mat,
           outward=(xx - facing, y + h / 2, z))


def chimney(b, x, z, h, r=1.0, mat="soot_brick"):
    """A tapering round chimney with banded warning paint near the top; returns its top."""
    b.merge(cylinder(r * 1.25, r * 1.25, 1.2, "concrete", 12, "y", (x, 0.6, z)))
    b.merge(cylinder(r, r * 0.7, h * 0.82 - 1.2, mat, 12, "y", (x, 1.2 + (h * 0.82 - 1.2) / 2, z)))
    b.merge(cylinder(r * 0.7, r * 0.62, h * 0.18, "stack_bands", 12, "y", (x, h * 0.91, z)))
    b.merge(cylinder(r * 0.7, r * 0.7, 0.25, "iron", 12, "y", (x, h + 0.12, z)))
    b.merge(cylinder(r * 0.55, r * 0.55, 0.02, "char", 12, "y", (x, h + 0.25, z)))
    return (x, h + 0.25, z)


def sawtooth_roof(b, hw, hd, y, teeth, rise, roof="corrugated_alu", glass="sawtooth_glass", end="brick"):
    """North-light roof: teeth running along x, each a slope rising to +z with a glazed face looking +z."""
    step = 2 * hd / teeth
    for i in range(teeth):
        z0, z1 = -hd + i * step, -hd + (i + 1) * step
        b.poly([(-hw, y, z0), (hw, y, z0), (hw, y + rise, z1), (-hw, y + rise, z1)], roof,
               outward=(0.0, y, z1))
        b.poly([(-hw, y, z1), (hw, y, z1), (hw, y + rise, z1), (-hw, y + rise, z1)], glass,
               outward=(0.0, y + rise / 2, z1 - 1.0))
        for sx in (-1, 1):
            b.poly([(sx * hw, y, z0), (sx * hw, y, z1), (sx * hw, y + rise, z1)], end,
                   outward=(0.0, y + rise / 3, (z0 + z1) / 2))


def _gable(b, hw, hd, y, rise, roof, end):
    """A pitched roof with its ridge along x."""
    for sz in (-1, 1):
        b.poly([(-hw - 0.3, y - 0.15, sz * (hd + 0.3)), (hw + 0.3, y - 0.15, sz * (hd + 0.3)), (hw + 0.3, y + rise, 0.0),
                (-hw - 0.3, y + rise, 0.0)], roof, outward=(0.0, y - 1.0, 0.0))
    for sx in (-1, 1):
        b.poly([(sx * hw, y, -hd), (sx * hw, y, hd), (sx * hw, y + rise, 0.0)], end,
               outward=(0.0, y + rise / 3, 0.0))


def _ladder(b, x, z, y0, y1, facing=1.0, mat="iron"):
    for s in (-1, 1):
        b.merge(box(0.05, y1 - y0, 0.05, mat, center=(x + s * 0.22, (y0 + y1) / 2, z + 0.12 * facing)))
    for k in range(int((y1 - y0) / 0.3)):
        b.merge(box(0.44, 0.03, 0.03, mat, center=(x, y0 + 0.2 + 0.3 * k, z + 0.12 * facing)))


# --------------------------------------------------------------------------- buildings

BUILDINGS = ["factory", "warehouse", "power_station", "cooling_tower", "silos", "workshop", "office"]


def building(variant="factory", seed=0):
    """The district's buildings, fronts facing +z."""
    rng = _rng("building", variant, seed)
    m = _model(f"industrial_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    m.meta["floor"] = 0.0
    with uv_density(1.0):
        if variant == "factory":
            w, d, h = rng.uniform(22.0, 28.0), rng.uniform(16.0, 20.0), rng.uniform(6.0, 7.0)
            wall = rng.pick(["brick", "soot_brick"])
            b.merge(box(w, h, d, wall, center=(0.0, h / 2, 0.0)))
            b.merge(box(w + 0.1, 0.5, d + 0.1, "concrete", center=(0.0, 0.25, 0.0)))
            sawtooth_roof(b, w / 2, d / 2, h, rng.randrange(4, 6), 2.4, end=wall)
            _panel(b, -w / 4, 0.0, d / 2, 4.5, 5.0, "shutter_door")
            _panel(b, w / 8, 0.0, d / 2, 1.1, 2.2, "paint_blue")
            for k in range(4):                                            # a row of high windows
                _panel(b, -w / 2 + 2.0 + k * 3.0 + (w / 2 if k > 1 else 0.0), 3.4, d / 2, 2.0, 2.0, "window_old")
            top = chimney(b, w / 2 + 2.5, -d / 4, rng.uniform(22.0, 28.0), 1.0, wall)
            asm.add_socket(m, "door", (w / 8, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "bay", (-w / 4, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "smoke", top, (0.0, 1.0, 0.0), part="body", kind="smoke")
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
            asm.box_collider(m, "body", (w / 2 + 1.3, 0.0, -d / 4 - 1.2), (w / 2 + 3.7, top[1], -d / 4 + 1.2))
        elif variant == "warehouse":
            w, d, h = rng.uniform(20.0, 26.0), rng.uniform(14.0, 18.0), rng.uniform(6.5, 8.0)
            wall = rng.pick(["corrugated_alu", "corrugated_rust", "corrugated_alu"])
            b.merge(box(w, h, d, wall, center=(0.0, h / 2, 0.0)))
            _gable(b, w / 2, d / 2, h, 2.2, "corrugated_alu" if wall != "corrugated_alu" else "roof_tar", wall)
            dock_h = 1.2
            b.merge(box(w, dock_h, 3.0, "concrete", center=(0.0, dock_h / 2, d / 2 + 1.5)))
            bays = max(2, int(w / 6))
            xs = [-w / 2 + (i + 0.5) * w / bays for i in range(bays)]
            for x in xs:
                _panel(b, x, dock_h, d / 2, 3.2, 4.0, "shutter_door")
                for s in (-1, 1):                                         # rubber bumpers on the dock face
                    b.merge(box(0.3, 0.5, 0.15, "dock_bumper", center=(x + s * 1.2, dock_h - 0.4, d / 2 + 3.07)))
                asm.add_socket(m, f"dock_{xs.index(x)}", (x, dock_h, d / 2 + 3.0), (0.0, 0.0, 1.0), part="body",
                               kind="dock")
            b.merge(box(w + 0.6, 0.15, 3.6, "corrugated_alu", center=(0.0, dock_h + 4.6, d / 2 + 1.8)))   # canopy
            for k in range(5):                                            # steps up to the dock
                b.merge(box(1.2, 0.24 * (k + 1), 0.3, "concrete", center=(w / 2 + 0.7, 0.12 * (k + 1),
                                                                           d / 2 + 3.0 - 0.3 * k - 0.15)))
            _side_panel(b, w / 2, 0.0, -d / 4, 1.1, 2.2, "paint_blue")
            asm.add_socket(m, "door", (w / 2 + 0.1, 0.0, -d / 4), (1.0, 0.0, 0.0), part="body", kind="door")
            m.meta.update(dock=dock_h, bays=bays)
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
            asm.box_collider(m, "body", (-w / 2, 0.0, d / 2), (w / 2, dock_h, d / 2 + 3.0))
        elif variant == "power_station":
            w, d, h = rng.uniform(30.0, 36.0), rng.uniform(18.0, 22.0), rng.uniform(16.0, 20.0)
            b.merge(box(w, h, d, "brick", center=(0.0, h / 2, 0.0)))
            b.merge(box(w + 0.4, 0.8, d + 0.4, "concrete", center=(0.0, h + 0.4, 0.0)))
            flat_poly([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)], h + 0.81, "roof_tar",
                      cell=2.0, mesh=b)
            for k in range(7):                                            # tall windows down the front
                x = -w / 2 + (k + 0.5) * w / 7
                _panel(b, x, h * 0.2, d / 2, 2.4, h * 0.6, "window_old")
                b.merge(box(0.8, h, 0.6, "brick", center=(x + w / 14, h / 2, d / 2 + 0.3)))    # piers
            b.merge(box(12.0, h * 0.55, 10.0, "soot_brick", center=(w / 2 + 6.0, h * 0.275, -d / 4)))  # boiler house
            flat_poly([(w / 2, -d / 4 - 5), (w / 2 + 12, -d / 4 - 5), (w / 2 + 12, -d / 4 + 5), (w / 2, -d / 4 + 5)],
                      h * 0.55 + 0.01, "roof_tar", cell=2.0, mesh=b)
            tops = [chimney(b, w / 2 + 6.0 + s * 3.0, -d / 4 - 2.0, h * 2.3, 1.4) for s in (-1, 1)]
            _panel(b, 0.0, 0.0, d / 2 + 0.6, 2.0, 3.0, "paint_blue")
            asm.add_socket(m, "door", (0.0, 0.0, d / 2 + 0.7), (0.0, 0.0, 1.0), part="body", kind="door")
            for k, t in enumerate(tops):
                asm.add_socket(m, f"smoke_{k}", t, (0.0, 1.0, 0.0), part="body", kind="smoke")
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2 + 0.6))
            asm.box_collider(m, "body", (w / 2, 0.0, -d / 4 - 5), (w / 2 + 12, h * 0.55, -d / 4 + 5))
        elif variant == "cooling_tower":
            R, h = rng.uniform(13.0, 16.0), rng.uniform(32.0, 40.0)
            prof = [(R, 3.0), (R * 0.86, h * 0.35), (R * 0.66, h * 0.75), (R * 0.68, h * 0.9), (R * 0.72, h)]
            inner = [(r - 0.4, y) for r, y in reversed(prof)]
            shell = S.lathe(prof + inner, 24, "cooling_concrete", caps=False, follow=True)
            b.merge(shell)
            for k in range(24):                                           # the raking legs it stands on
                a = TAU * k / 24
                for s in (-1, 1):
                    a2 = a + s * TAU / 96
                    b.merge(N.limb([(math.cos(a2) * (R + 0.3), 0.0, math.sin(a2) * (R + 0.3)),
                                    (math.cos(a) * R * 0.98, 3.1, math.sin(a) * R * 0.98)], [0.3, 0.3], "concrete", 4))
            flat_poly([(math.cos(TAU * k / 24) * (R - 0.4), math.sin(TAU * k / 24) * (R - 0.4)) for k in range(24)],
                      0.4, "sewer_water", cell=4.0, mesh=b)
            asm.add_socket(m, "smoke", (0.0, h, 0.0), (0.0, 1.0, 0.0), part="body", kind="smoke")
            asm.add_socket(m, "door", (0.0, 0.0, R + 0.4), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(water=True, steam=True)
            asm.box_collider(m, "body", (-R, 0.0, -R), (R, h, R))
        elif variant == "silos":
            n = rng.randrange(3, 5)
            r, h = rng.uniform(2.4, 3.0), rng.uniform(14.0, 18.0)
            x0 = -(n - 1) * (r * 2 + 0.4) / 2
            for k in range(n):
                x = x0 + k * (r * 2 + 0.4)
                b.merge(cylinder(r, r, h, "tank_silver", 16, "y", (x, h / 2, 0.0)))
                b.merge(N.cone(r + 0.05, 1.6, h, "tank_silver", 16, c=(x, 0.0)))
                for y in (h * 0.3, h * 0.6):
                    b.merge(cylinder(r + 0.04, r + 0.04, 0.15, "steel", 16, "y", (x, y, 0.0)))
            gw = -2 * x0 + 2 * r
            b.merge(box(gw, 2.4, 2.2, "corrugated_alu", center=(0.0, h + 2.4, 0.0)))        # conveyor gallery
            b.merge(box(gw + 0.2, 0.2, 2.4, "roof_tar", center=(0.0, h + 3.7, 0.0)))
            _ladder(b, x0 - r - 0.1, 0.0, 0.0, h + 1.2, -1.0)
            asm.add_socket(m, "spout", (x0, 1.0, 0.0), (0.0, -1.0, 0.0), part="body", kind="dock")
            m.meta["silos"] = n
            asm.box_collider(m, "body", (x0 - r, 0.0, -r), (-x0 + r, h + 3.6, r))
        elif variant == "workshop":
            w, d, h = rng.uniform(9.0, 12.0), rng.uniform(7.0, 9.0), rng.uniform(4.0, 5.0)
            wall = rng.pick(["brick", "soot_brick", "corrugated_rust"])
            b.merge(box(w, h, d, wall, center=(0.0, h / 2, 0.0)))
            _gable(b, w / 2, d / 2, h, 1.6, "corrugated_rust" if wall != "corrugated_rust" else "roof_tar", wall)
            _panel(b, -w / 5, 0.0, d / 2, 3.4, 3.4, "shutter_door")
            _panel(b, w / 4, 0.0, d / 2, 1.0, 2.1, "paint_blue")
            _panel(b, w / 4, 2.6, d / 2, 1.4, 1.0, "window_old")
            b.merge(box(3.0, 0.1, d, "corrugated_rust", center=(-w / 2 - 1.5, 2.8, 0.0)))   # lean-to on posts
            for z in (-d / 2 + 0.3, d / 2 - 0.3):
                b.merge(box(0.12, 2.8, 0.12, "steel", center=(-w / 2 - 2.8, 1.4, z)))
            asm.add_socket(m, "door", (w / 4, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "bay", (-w / 5, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
        elif variant == "office":
            w, d, fh = rng.uniform(12.0, 16.0), rng.uniform(8.0, 10.0), 3.4
            floors = rng.randrange(2, 4)
            h = fh * floors
            b.merge(box(w, h, d, rng.pick(["brick", "cast_concrete"]), center=(0.0, h / 2, 0.0)))
            H.flat_roof(b, -w / 2, -d / 2, w / 2, d / 2, h, "roof_tar", 0.5, "concrete", "concrete")
            for f in range(floors):                                       # ribbon windows
                b.merge(box(w - 1.2, 1.3, 0.06, "office_glass", center=(0.0, f * fh + 1.9, d / 2 + 0.03)))
            b.merge(box(2.4, 0.15, 1.4, "concrete", center=(0.0, 2.7, d / 2 + 0.7)))
            _panel(b, 0.0, 0.0, d / 2 + 0.06, 1.8, 2.3, "office_glass")
            b.merge(box(0.8, 1.2, 0.8, "vent", center=(w / 4, h + 0.6, 0.0)))
            asm.add_socket(m, "door", (0.0, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "roof", (-w / 4, h, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta.update(floors=floors, roof=h)
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def building_clips(variant, seed):
    return H.idle(lambda: building(variant, seed))


# --------------------------------------------------------------------------- runs

STRUCTURES = ["pipe_rack", "fence", "conveyor", "gantry_crane"]


def structure(variant="pipe_rack", seed=0, length=0.0):
    """Runs along +x, `length` metres (0: 16 m): a steel pipe rack, a
    chain-link fence with barbed strands on top, a covered conveyor gallery
    on trestles (meta["deck"]), and a gantry crane whose trolley travels in
    "travel" (the span is the length; meta["hook"])."""
    rng = _rng("structure", variant, seed)
    m = _model(f"industrial_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    L = length or 16.0
    with uv_density(1.0):
        if variant == "pipe_rack":
            h, w = rng.uniform(4.5, 6.0), 3.0
            n = max(1, int(round(L / 6.0)))
            for i in range(n + 1):
                x = L * i / n
                for s in (-1, 1):
                    b.merge(box(0.3, h, 0.3, "steel", center=(x, h / 2, s * w / 2)))
                for y in (h * 0.6, h):
                    b.merge(box(0.3, 0.3, w + 0.3, "steel", center=(x, y - 0.15, 0.0)))
            for k in range(rng.randrange(3, 5)):                          # pipes along both tiers
                y = (h * 0.6 if k % 2 else h) + 0.25 + 0.05 * (k // 2)
                z = -w / 2 + 0.5 + (k // 2) * 0.9 + (k % 2) * 0.4
                r = rng.uniform(0.15, 0.35)
                mat = rng.pick(["lagging", "pipe_run", "rust", "paint_yellow"])
                b.merge(cylinder(r, r, L, mat, 10, "x", (L / 2, y + r - 0.25, z)))
            m.meta["walkable"] = False
            asm.box_collider(m, "body", (0.0, h * 0.6 - 0.3, -w / 2), (L, h + 0.6, w / 2))
        elif variant == "fence":
            h = 2.4
            n = max(1, int(round(L / 3.0)))
            for i in range(n + 1):
                x = L * i / n
                b.merge(cylinder(0.04, 0.04, h + 0.5, "steel", 6, "y", (x, (h + 0.5) / 2, 0.0)))
                b.merge(N.limb([(x, h, 0.0), (x, h + 0.45, 0.35)], [0.03, 0.03], "steel", 4))
            b.merge(box(L, h, 0.02, "chainlink", center=(L / 2, h / 2, 0.0)))
            b.merge(cylinder(0.025, 0.025, L, "steel", 5, "x", (L / 2, h, 0.0)))
            for k in range(3):
                b.merge(cylinder(0.008, 0.008, L, "iron", 3, "x", (L / 2, h + 0.15 * (k + 1), 0.12 * (k + 1))))
            asm.box_collider(m, "body", (0.0, 0.0, -0.05), (L, h + 0.5, 0.05))
        elif variant == "conveyor":
            h = rng.uniform(5.0, 7.0)
            n = max(1, int(round(L / 8.0)))
            for i in range(n + 1):
                x = L * i / n
                for s in (-1, 1):
                    b.merge(N.limb([(x - 0.6, 0.0, s * 1.4), (x, h, s * 1.1)], [0.14, 0.12], "steel", 4))
                b.merge(box(0.25, 0.25, 2.4, "steel", center=(x, h - 0.12, 0.0)))
            b.merge(box(L, 0.3, 2.6, "steel", center=(L / 2, h + 0.15, 0.0)))
            b.merge(box(L, 0.05, 1.0, "conveyor_belt", center=(L / 2, h + 0.55, -0.4)))
            b.merge(box(L, 0.05, 0.8, "tread_plate", center=(L / 2, h + 0.33, 0.65)))
            for s in (-1, 1):
                b.merge(box(L, 2.2, 0.06, "corrugated_alu", center=(L / 2, h + 1.4, s * 1.3)))
            roof = Mesh()
            for sz in (-1, 1):
                roof.poly([(0.0, h + 2.5, sz * 1.45), (L, h + 2.5, sz * 1.45), (L, h + 3.0, 0.0), (0.0, h + 3.0, 0.0)],
                          "corrugated_alu", outward=(L / 2, h + 2.0, 0.0))
            b.merge(roof)
            m.meta.update(deck=round(h + 0.36, 3), walkable=True)
            asm.box_collider(m, "body", (0.0, h, -1.3), (L, h + 3.0, 1.3))
        elif variant == "gantry_crane":
            h = rng.uniform(10.0, 13.0)
            d = 6.0
            for x in (0.0, L):                                            # two A-frame legs on bogies
                for s in (-1, 1):
                    b.merge(N.limb([(x, 0.8, s * d / 2), (x, h, s * 0.6)], [0.35, 0.3], "crane_yellow", 6))
                    b.merge(box(1.4, 0.8, 1.0, "crane_yellow", center=(x, 0.4, s * d / 2)))
                    for k in (-1, 1):
                        b.merge(cylinder(0.3, 0.3, 0.2, "steel", 10, "z", (x + k * 0.45, 0.3, s * d / 2 + 0.55)))
                b.merge(box(0.4, 0.4, d, "crane_yellow", center=(x, 2.2, 0.0)))
            for s in (-1, 1):
                b.merge(box(L + 1.6, 1.2, 0.5, "crane_yellow", center=(L / 2, h + 0.6, s * 0.7)))
                b.merge(box(L, 0.05, 0.08, "rail_steel", center=(L / 2, h + 1.23, s * 0.7)))
            b.merge(box(2.4, 2.4, 1.8, "crane_yellow", center=(L - 1.6, h - 1.8, 1.6)))   # the operator's cab
            b.merge(box(2.2, 1.0, 0.05, "glass", center=(L - 1.6, h - 1.5, 2.52)))
            trolley = Mesh()
            trolley.merge(box(2.0, 1.0, 2.2, "crane_yellow", center=(0.0, 0.5, 0.0)))
            for s in (-1, 1):
                trolley.merge(cylinder(0.02, 0.02, 4.0, "steel", 4, "y", (s * 0.3, -2.0, 0.0)))
            trolley.merge(box(1.0, 0.4, 0.6, "hazard", center=(0.0, -4.2, 0.0)))
            trolley.merge(N.limb([(0.0, -4.4, 0.0), (0.0, -4.8, 0.0), (0.15, -5.0, 0.0), (0.2, -4.8, 0.0)],
                                 [0.06, 0.06, 0.05, 0.04], "steel", 5))
            m.add("trolley", trolley, offset=(L / 2, h + 1.25, 0.0), parent="body")
            H.joint(m, "trolley", "x", -L / 2 + 1.5, L / 2 - 1.5, kind="slide")
            m.meta.update(hook=round(h - 3.8, 2), span=L)
            for x in (0.0, L):
                asm.box_collider(m, "body", (x - 0.7, 0.0, -d / 2 - 0.5), (x + 0.7, h + 1.2, d / 2 + 0.5))
        else:
            raise ValueError(variant)
    H.run_sockets(m, L)
    m.meta["length"] = L
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def structure_clips(variant, seed):
    if variant == "gantry_crane":
        return asm.joint_clips(lambda: structure(variant, seed), 12, 4, "travel")
    return H.idle(lambda: structure(variant, seed))


# --------------------------------------------------------------------------- yard things

PROPS = ["container", "container_stack", "drums", "gas_cylinders", "transformer", "pallets", "scrap_heap",
         "coal_heap", "control_panel", "ladle"]


def _container(b, x, y, z, rng, turn=0.0, long=True):
    L = 12.2 if long else 6.1
    mat = rng.pick(["container_red", "container_blue", "container_green", "rust"])
    c = Mesh()
    c.merge(box(L, 2.6, 2.44, mat, center=(0.0, 1.3, 0.0)))
    for s in (-1, 1):                                                     # corner castings and door rods
        c.merge(box(0.08, 2.6, 2.5, "steel", center=(s * L / 2, 1.3, 0.0)))
    for k in (-0.6, -0.2, 0.2, 0.6):
        c.merge(cylinder(0.025, 0.025, 2.4, "steel", 4, "y", (L / 2 + 0.06, 1.3, k)))
    b.merge(c.transformed(translate(x, y, z), rot_y(turn)))
    return L


def prop(variant="container", seed=0):
    """Things of the works yard. The ladle tips and pours in "pour" (its
    molten metal is unlit, a "light" socket over it); the control panel's
    lamps glow; containers are 12 m long (meta["containers"] counts a stack)."""
    rng = _rng("prop", variant, seed)
    m = _model(f"industrial_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "container":
            _container(b, 0.0, 0.0, 0.0, rng)
            asm.add_socket(m, "doors", (6.2, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="door")
            m.meta["containers"] = 1
        elif variant == "container_stack":
            n = 0
            for row in range(2):
                for tier in range(rng.randrange(1, 4)):
                    _container(b, rng.uniform(-0.3, 0.3), tier * 2.62, (row - 0.5) * 2.6, rng)
                    n += 1
            m.meta["containers"] = n
        elif variant == "drums":
            for k in range(rng.randrange(4, 9)):
                x, z = (k % 3) * 0.62 - 0.62, (k // 3) * 0.62 - 0.62
                if k >= 6:
                    b.merge(cylinder(0.29, 0.29, 0.88, "barrel_steel", 10, "x", (x, 0.29, z + 1.4)))
                else:
                    b.merge(cylinder(0.29, 0.29, 0.88, rng.pick(["barrel_steel", "paint_blue", "rust", "paint_yellow"]),
                                     10, "y", (x, 0.44, z)))
            b.merge(box(1.9, 0.12, 1.9, "planks", center=(0.0, -0.06, 0.0)))
        elif variant == "gas_cylinders":
            b.merge(box(2.0, 1.6, 0.06, "steel", center=(0.0, 0.8, -0.35)))
            for k in range(6):
                x = -0.8 + 0.32 * k
                mat = rng.pick(["paint_black", "paint_red", "paint_white", "paint_orange"])
                b.merge(cylinder(0.12, 0.12, 1.3, mat, 8, "y", (x, 0.65, -0.15)))
                b.merge(sphere(0.12, mat, 2, 8, (x, 1.3, -0.15), hemisphere=True))
                b.merge(cylinder(0.035, 0.035, 0.12, "steel", 6, "y", (x, 1.47, -0.15)))
            b.merge(box(2.0, 0.05, 0.05, "iron", center=(0.0, 1.0, -0.02)))
        elif variant == "transformer":
            b.merge(box(3.4, 0.3, 2.6, "concrete", center=(0.0, 0.15, 0.0)))
            b.merge(box(2.2, 2.2, 1.6, "gunmetal", center=(0.0, 1.4, 0.0)))
            for s in (-1, 1):                                             # cooling fins
                for k in range(6):
                    b.merge(box(0.4, 1.6, 0.04, "gunmetal", center=(s * 1.3, 1.4, -0.6 + 0.24 * k)))
            for k in range(3):                                            # insulators
                x = -0.6 + 0.6 * k
                for j in range(4):
                    b.merge(cylinder(0.12 - 0.01 * j, 0.12 - 0.01 * j, 0.08, "paint_white", 8, "y",
                                     (x, 2.6 + 0.14 * j, 0.0)))
                b.merge(cylinder(0.02, 0.02, 0.6, "steel", 4, "y", (x, 3.4, 0.0)))
            b.merge(box(1.0, 0.6, 0.02, "hazard", center=(0.0, 1.5, 0.82)))
            m.meta["hazard"] = "shock"
        elif variant == "pallets":
            for k in range(rng.randrange(1, 4)):
                x = k * 1.3 - 1.3
                for t in range(rng.randrange(1, 5)):
                    b.merge(box(1.2, 0.14, 1.0, "planks", center=(x, 0.07 + 0.15 * t, 0.0)))
                top = 0.15 * t + 0.14
                if rng.uniform(0, 1) > 0.4:                               # a load wrapped on top
                    b.merge(box(1.1, 0.9, 0.95, rng.pick(["sacks", "crate", "tarp_blue"]), center=(x, top + 0.45, 0.0)))
        elif variant == "scrap_heap":
            for _ in range(rng.randrange(6, 10)):
                c = (rng.uniform(-2.2, 2.2), rng.uniform(0.0, 0.8), rng.uniform(-1.8, 1.8))
                b.merge(N.rock(rng, rng.uniform(1.1, 1.8), "scrap_metal", 0.6, 0.3, 0.2, 3, 6, c))
            for _ in range(3):                                            # girders and pipes sticking out
                a = rng.uniform(0, TAU)
                b.merge(box(4.0, 0.25, 0.25, rng.pick(["rust", "steel"]), center=(0.0, 1.4, 0.0)).transformed(
                    rot_y(a)))
            b.merge(H.wheel(0.45, 0.25).transformed(translate(1.6, 0.45, 1.0)))
        elif variant == "coal_heap":
            b.merge(N.rock(rng, 2.6, "coal", 0.55, 0.25, 0.0, 4, 10))
        elif variant == "control_panel":
            b.merge(box(1.6, 1.0, 0.7, "gunmetal", center=(0.0, 0.5, 0.0)))
            b.poly([(-0.8, 1.0, 0.35), (0.8, 1.0, 0.35), (0.8, 1.35, -0.2), (-0.8, 1.35, -0.2)], "gauge_panel",
                   outward=(0.0, 0.5, 0.0))
            b.merge(box(1.6, 1.6, 0.25, "gunmetal", center=(0.0, 2.15, -0.25)))
            b.merge(box(1.4, 0.8, 0.02, "gauge_panel", center=(0.0, 2.3, -0.11)))
            b.merge(box(1.6, 0.35, 0.55, "gunmetal", center=(0.0, 1.17, -0.08)))
            asm.add_socket(m, "operator", (0.0, 0.0, 0.8), (0.0, 0.0, -1.0), part="body", kind="spot")
        elif variant == "ladle":
            for s in (-1, 1):                                             # a stand with trunnions
                b.merge(box(0.4, 2.6, 0.6, "steel", center=(s * 1.6, 1.3, 0.0)))
            ladle = Mesh()
            ladle.merge(S.lathe([(0.0, -1.1), (0.9, -1.0), (1.2, 0.3), (1.15, 0.35), (1.05, 0.3), (0.8, -0.85),
                                 (0.0, -0.9)], 14, "gunmetal", follow=True))
            ladle.merge(cylinder(1.06, 1.06, 0.02, "molten", 14, "y", (0.0, 0.2, 0.0)))
            ladle.merge(box(0.4, 0.15, 0.5, "gunmetal", center=(0.0, 0.3, 1.2)))           # the lip
            for s in (-1, 1):
                ladle.merge(cylinder(0.15, 0.15, 0.5, "steel", 8, "x", (s * 1.35, 0.0, 0.0)))
            m.add("ladle", ladle, offset=(0.0, 2.2, 0.0), parent="body")
            H.joint(m, "ladle", "x", 0.0, 0.9)
            asm.add_socket(m, "light", (0.0, 2.8, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta["hazard"] = "heat"
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant not in ("drums", "pallets", "gas_cylinders"):
        _solid(m)
    return m


def prop_clips(variant, seed):
    if variant == "ladle":
        return asm.joint_clips(lambda: prop(variant, seed), 12, 4, "pour")
    return H.idle(lambda: prop(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["yard", "asphalt", "gravel", "slag", "coal", "rail_yard", "dirt", "cement"]


def ground(variant="yard", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. The rail yard tile carries
    a track along x on its ballast."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"yard": "yard_concrete", "asphalt": "asphalt", "gravel": "gravel", "slag": "slag", "coal": "coal",
           "rail_yard": "ballast", "dirt": "dirt", "cement": "cement_dust"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 2.0)
        if variant == "rail_yard":
            for k in range(13):
                m.merge(box(0.25, 0.1, 2.6, "sleeper", center=(-3.7 + k * 0.616, 0.1, 0.0)))
            for s in (-1, 1):
                m.merge(box(8.0, 0.12, 0.08, "rail_steel", center=(0.0, 0.21, s * 0.72)))
        if variant in ("dirt", "gravel"):
            for _ in range(rng.randrange(1, 4)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 5, 0.35, 0.15, "dry_grass", 0.03, 0.45, c=c), translate(0.0, 0.05, 0.0))
    return H.one(f"industrial_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0],
                 rail=variant == "rail_yard")


PATCHES = ["works", "power", "container_yard", "scrapyard", "depot"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="works", seed=0, size=64.0, density=1.0):
    """A square of the district, size metres a side (8 m steps). works: a
    factory and workshop round a yard with drums and pallets; power: a
    power station, cooling towers and a transformer yard; container_yard:
    stacks of containers under a gantry crane; scrapyard: heaps of scrap
    and slag inside a fence; depot: warehouses with a pipe rack and a rail
    siding. Patches under 48 m leave out the biggest pieces."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 2, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    L = scatter.Layer
    extra, keep, paths = [], [], []
    big = size >= 48

    def put(model, x, z, turn=0.0, r=0.0):
        extra.append((model, (x, z), turn))
        if r:
            keep.append((x, z, r))

    clutter = L("industrial/prop", {"drums": 2, "pallets": 2, "gas_cylinders": 1}, 7.0, 0.35 * dens, 0.4, 1.5, 4,
                inset=2.0)
    weeds = L("industrial/prop", {"pallets": 1}, 12.0, 0.1 * dens, 0.2, 1.2, 3, inset=2.0)
    fence = []
    if variant == "works":
        if big:
            put(_kit("industrial/building", "factory", seed), -half / 4, -half / 4, 0.0, 17.0)
        put(_kit("industrial/building", "workshop", seed), half / 2 - 4, half / 3, -math.pi / 2, 7.0)
        put(_kit("industrial/prop", "control_panel", seed), 2.0, half / 2, 0.0, 1.0)
        layers = [clutter]
        tiles = lambda i, j, x, z: ("industrial/ground", "yard")  # noqa: E731
    elif variant == "power":
        if big:
            put(_kit("industrial/building", "power_station", seed), -half / 4, -half / 2, 0.0, 22.0)
            put(_kit("industrial/building", "cooling_tower", seed), half - 17, half - 17, 0.0, 17.0)
        else:
            put(_kit("industrial/building", "cooling_tower", seed), 0.0, 0.0, 0.0, 17.0)
        for k in range(3):
            put(_kit("industrial/prop", "transformer", seed + k), -half + 5 + 4.5 * k, half - 6, 0.0, 2.5)
        put(_kit("industrial/structure", "fence", seed, length=16.0), -half + 2, half - 10, 0.0)
        layers = [weeds]
        tiles = lambda i, j, x, z: ("industrial/ground", "gravel" if z > half - 12 else "yard")  # noqa: E731
    elif variant == "container_yard":
        span = min(28.0, size - 8)
        if big:
            put(_kit("industrial/structure", "gantry_crane", seed, length=span), -span / 2, -half / 3, 0.0)
        rows = int((size - 8) / 6)
        for r in range(rows):
            for c in range(max(1, int((size - 6) / 14))):
                x = -half + 4 + 7.0 + c * 14.0
                z = -half + 5 + r * 6.0
                if big and abs(z + half / 3) < 4.5:
                    continue
                put(_kit("industrial/prop", "container_stack", seed + r * 7 + c), x, z, 0.0, 6.5)
        layers = []
        tiles = lambda i, j, x, z: ("industrial/ground", "asphalt" if (i + j) % 5 else "yard")  # noqa: E731
    elif variant == "scrapyard":
        for k in range(int(size / 8)):
            a = TAU * k / int(size / 8)
            put(_kit("industrial/prop", "scrap_heap", seed + k), math.cos(a) * half * 0.55, math.sin(a) * half * 0.55,
                rng.uniform(0, TAU), 3.0)
        put(_kit("industrial/prop", "coal_heap", seed), 0.0, 0.0, 0.0, 3.0)
        fence = [(-half + 1, -half + 1, 0.0), (half - 1, -half + 1, -math.pi / 2), (half - 1, half - 1, math.pi),
                 (-half + 1, half - 1, math.pi / 2)]
        layers = [L("industrial/prop", {"drums": 1, "scrap_heap": 1}, 8.0, 0.3 * dens, 0.4, 2.5, 4, inset=4.0)]
        tiles = lambda i, j, x, z: ("industrial/ground", "slag" if scatter.noise(x, z, 14.0, seed) > 0.55  # noqa
                                    else "dirt")
    elif variant == "depot":
        n = 2 if big else 1
        for k in range(n):
            put(_kit("industrial/building", "warehouse", seed + k), -half / 2 + k * half, -half / 4, 0.0, 14.0)
        put(_kit("industrial/structure", "pipe_rack", seed, length=size - 8), -half + 4, half / 4 + 2, 0.0)
        keep.append((0.0, half / 4 + 2, 2.0))
        paths.append(([(-half, half - 6), (half, half - 6)], 4.0))
        layers = [clutter]

        def tiles(i, j, x, z):
            return ("industrial/ground", "rail_yard" if abs(z - (half - 4)) < 4 else "asphalt")
    else:
        raise ValueError(variant)
    for x, z, turn in fence:
        put(_kit("industrial/structure", "fence", seed, length=size - 2), x, z, turn)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"industrial_patch_{variant}_{seed}", LAYOUT,
                           extra)


register("industrial", "building", building, BUILDINGS, ("industrial", "building"), LAYOUT, clips=building_clips,
         doc="a factory under a sawtooth roof, a warehouse with a loading dock, a power station, a cooling tower, "
             "silos, a workshop and a works office")
register("industrial", "structure", structure, STRUCTURES, ("industrial", "prop"), LAYOUT, clips=structure_clips,
         doc="a pipe rack, a chain-link fence, a conveyor gallery and a gantry crane",
         params={"length": Param(0.0, 0.0, 80.0, "length along +x (0: 16 m)")})
register("industrial", "prop", prop, PROPS, ("industrial", "prop"), LAYOUT, clips=prop_clips,
         doc="containers, drums, gas cylinders, a transformer, pallets, scrap and coal heaps, a control panel and "
             "a ladle of molten metal")
register("industrial", "ground", ground, GROUNDS, ("industrial", "tile"), LAYOUT)
register("industrial", "patch", patch, PATCHES, ("industrial", "scatter"), LAYOUT,
         doc="a works yard, a power station, a container yard, a scrapyard and a depot on 8 m ground tiles",
         params={"size": Param(64.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer things than usual")})
