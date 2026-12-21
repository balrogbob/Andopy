"""Walled market city kit: lime-washed houses with roof terraces, a tower
house, a domed hall, a courtyard house round a fountain, a caravan inn round
a great yard, a slender tower, a city gate, a crenellated wall and an arcade
(each wall-like piece any length), market stalls by their goods (spices,
fruit, rugs, pottery, lamps, brass and cloth), street things (a fountain, a
well, pots, spice sacks, a pile of rugs, a hanging lamp, a cart, a planter
and a laundry line), trees and plants (date palm, fig, orange, olive;
oleander, bougainvillea on a trellis, prickly pear and potted herbs),
animals (camel, donkey, goat, cat and pigeon), ground tiles and market,
street, courtyard, caravan and oasis patches (atlas layout "bazaar"). The
designs are original and drawn from no one city; every pattern is geometric
and nothing carries writing.

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Houses have a "door" socket at
meta["floor"] and those with a flat roof a walkable "roof" socket at
meta["roof"]; the courtyard house and the caravan inn have a "courtyard"
socket. The wall and the arcade run along +x from x = 0 with "end_a" /
"end_b" sockets. Ground tiles are 8 x 8 m, top surface at y = 0.05.
Standard library only.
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

LAYOUT = "bazaar"
TAU = N.TAU
WALLS = ("whitewash_wall", "whitewash_wall", "plaster_pink", "plaster_blue", "adobe", "sandstone")


def _rng(*key):
    return N.rng_for("bazaar", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _solid(m, part="body", shrink=0.9, top=None):
    lo, hi = m.parts[part].mesh.bounds()
    asm.box_collider(m, part, (lo[0] * shrink, 0.0, lo[2] * shrink),
                     (hi[0] * shrink, top if top is not None else hi[1], hi[2] * shrink))


def arch(w, h, mat, segs=8, z=0.0, y0=0.0, x=0.0, facing=1.0):
    """A round-headed arch shape standing on y0, w wide and h to its crown, facing +z (or -z)."""
    r = w / 2
    pts = [(x - r, y0, z), (x + r, y0, z)]
    for k in range(segs + 1):
        a = math.pi * k / segs
        pts.append((x + r * math.cos(a), y0 + h - r + r * math.sin(a), z))
    m = Mesh()
    m.poly(pts, mat, outward=(x, y0 + h / 2, z - facing))
    return m


def _doorway(b, x, y0, w, h, z, door="cedar_door", frame="arch_stone", facing=1.0):
    """An arched door with a band of arch stones round it."""
    b.merge(arch(w + 0.5, h + 0.25, frame, 10, z + 0.01 * facing, y0, x, facing))
    b.merge(arch(w, h, door, 10, z + 0.02 * facing, y0, x, facing))


def _parapet(b, hw, hd, y, h=0.8, mat="whitewash_wall", t=0.25, merlons=False):
    """A low wall round a flat roof (crenellated if merlons)."""
    for sz in (-1, 1):
        b.merge(box(2 * hw, h, t, mat, center=(0.0, y + h / 2, sz * (hd - t / 2))))
    for sx in (-1, 1):
        b.merge(box(t, h, 2 * hd - 2 * t, mat, center=(sx * (hw - t / 2), y + h / 2, 0.0)))
    if merlons:
        for sz in (-1, 1):
            n = max(2, int(2 * hw / 1.2))
            for i in range(n):
                x = -hw + (i + 0.5) * 2 * hw / n
                b.merge(box(0.6, 0.6, t, mat, center=(x, y + h + 0.3, sz * (hd - t / 2))))
        for sx in (-1, 1):
            n = max(2, int(2 * hd / 1.2))
            for i in range(1, n - 1):
                z = -hd + (i + 0.5) * 2 * hd / n
                b.merge(box(t, 0.6, 0.6, mat, center=(sx * (hw - t / 2), y + h + 0.3, z)))


def _block(b, hw, hd, h, wall, roof="roof_plaster", y0=0.0):
    """A cube of a building with a flat plastered roof."""
    b.merge(box(2 * hw, h, 2 * hd, wall, center=(0.0, y0 + h / 2, 0.0)))
    flat_poly([(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)], y0 + h + 0.01, roof, cell=2.0, mesh=b)


def _window(b, x, y, z, w=0.6, h=0.9, screen=False, facing=1.0):
    if screen:                                                            # a screened bay jutting out
        b.merge(box(w + 0.3, h + 0.3, 0.5, "lattice_screen", center=(x, y, z + 0.25 * facing)))
        b.merge(box(w + 0.5, 0.12, 0.6, "dark_wood", center=(x, y + h / 2 + 0.2, z + 0.3 * facing)))
    else:
        b.merge(arch(w, h, "paint_black", 6, z + 0.01 * facing, y - h / 2, x, facing))


# --------------------------------------------------------------------------- buildings

BUILDINGS = ["house", "tower_house", "domed_hall", "courtyard_house", "caravanserai", "tower", "gate"]


def building(variant="house", seed=0):
    """The city's buildings, fronts facing +z."""
    rng = _rng("building", variant, seed)
    m = _model(f"bazaar_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    wall = rng.pick(WALLS)
    with uv_density(1.0):
        if variant == "house":
            w, d, h = rng.uniform(5.0, 7.0), rng.uniform(5.0, 6.5), rng.uniform(3.4, 4.2)
            _block(b, w / 2, d / 2, h, wall)
            _parapet(b, w / 2, d / 2, h, 0.9, wall)
            _doorway(b, -w / 4, 0.0, 1.0, 2.2, d / 2)
            _window(b, w / 4, h * 0.6, d / 2, screen=rng.uniform(0, 1) > 0.5)
            for k in range(int(h / 0.3)):                                 # an outside stair to the roof
                sh = h * (k + 1) / int(h / 0.3)
                b.merge(box(0.9, sh, 0.32, wall, center=(w / 2 + 0.45, sh / 2, d / 2 - 0.3 - 0.32 * k)))
            b.merge(cylinder(0.9, 0.9, 0.04, rng.pick(["awning_red", "awning_blue"]), 4, "y",
                             (-w / 4, h + 2.0, -d / 4)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(-w / 4 + sx * 0.6, h, -d / 4 + sz * 0.6), (-w / 4 + sx * 0.6, h + 2.0,
                                    -d / 4 + sz * 0.6)], [0.03, 0.03], "dark_wood", 4))
            asm.add_socket(m, "door", (-w / 4, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "roof", (w / 8, h, d / 8), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta.update(floor=0.0, roof=round(h, 3))
            _solid(m, top=h)
        elif variant == "tower_house":
            w, d, h = rng.uniform(4.5, 5.5), rng.uniform(4.5, 5.5), rng.uniform(9.0, 11.0)
            _block(b, w / 2, d / 2, h, wall)
            _parapet(b, w / 2, d / 2, h, 0.8, wall, merlons=True)
            _doorway(b, 0.0, 0.0, 1.0, 2.2, d / 2)
            for y in (h * 0.45, h * 0.75):
                _window(b, 0.0, y, d / 2, screen=y > h * 0.6)
                for sx in (-1, 1):
                    _window(b, sx * w / 3, y, d / 2, 0.35, 0.6)
            for sx in (-1, 1):                                            # side windows
                side = Mesh()
                _window(side, 0.0, h * 0.6, w / 2, 0.4, 0.7)
                b.merge(side.transformed(rot_y(sx * math.pi / 2)))
            asm.add_socket(m, "door", (0.0, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "roof", (0.0, h, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta.update(floor=0.0, roof=round(h, 3))
            _solid(m, top=h)
        elif variant == "domed_hall":
            s, h = rng.uniform(8.0, 10.0), rng.uniform(5.0, 6.0)
            wall = rng.pick(["sandstone", "whitewash_wall", "limestone_blocks"])
            _block(b, s / 2, s / 2, h, wall)
            _parapet(b, s / 2, s / 2, h, 0.6, wall)
            R = s * 0.36
            b.merge(cylinder(R, R, 1.4, wall, 16, "y", (0.0, h + 0.7, 0.0)))
            for k in range(8):                                            # small windows round the drum
                a = TAU * k / 8
                win = arch(0.4, 0.8, "paint_black", 4, R + 0.01, h + 0.3)
                b.merge(win.transformed(rot_y(-a)))
            b.merge(sphere(R + 0.1, "dome_tile", 6, 16, (0.0, h + 1.4, 0.0), (1.0, 1.1, 1.0), hemisphere=True))
            b.merge(cylinder(0.08, 0.03, 1.4, "brass", 6, "y", (0.0, h + 1.4 + R * 1.1 + 0.6, 0.0)))
            b.merge(sphere(0.18, "brass", 3, 8, (0.0, h + 1.4 + R * 1.1 + 0.25, 0.0)))
            b.merge(box(s * 0.5, h * 0.85, 0.3, "zellige", center=(0.0, h * 0.425, s / 2 + 0.15)))   # a tiled portal
            _doorway(b, 0.0, 0.0, s * 0.25, h * 0.65, s / 2 + 0.3, "cedar_door")
            asm.add_socket(m, "door", (0.0, 0.0, s / 2 + 0.4), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(floor=0.0, dome=round(h + 1.4 + R * 1.1, 3))
            _solid(m, top=h)
        elif variant == "courtyard_house":
            S, h = rng.uniform(13.0, 16.0), rng.uniform(4.0, 4.8)
            c = S * 0.5                                                   # the open courtyard
            t = (S - c) / 2
            for sz in (-1, 1):
                b.merge(box(S, h, t, wall, center=(0.0, h / 2, sz * (S / 2 - t / 2))))
                flat_poly([(-S / 2, sz * S / 2), (S / 2, sz * S / 2), (S / 2, sz * (S / 2 - t)),
                           (-S / 2, sz * (S / 2 - t))], h + 0.01, "roof_plaster", cell=2.0, mesh=b)
            for sx in (-1, 1):
                b.merge(box(t, h, c, wall, center=(sx * (S / 2 - t / 2), h / 2, 0.0)))
                flat_poly([(sx * S / 2, -c / 2), (sx * (S / 2 - t), -c / 2), (sx * (S / 2 - t), c / 2),
                           (sx * S / 2, c / 2)], h + 0.01, "roof_plaster", cell=2.0, mesh=b)
            _parapet(b, S / 2, S / 2, h, 0.7, wall)
            flat_poly([(-c / 2, -c / 2), (c / 2, -c / 2), (c / 2, c / 2), (-c / 2, c / 2)], 0.02, "zellige", cell=2.0,
                      mesh=b)
            for k in range(4):                                            # arches round the yard
                face = Mesh()
                for i in (-1, 0, 1):
                    _doorway(face, i * c / 3, 0.0, c / 4, 2.6, c / 2, "paint_black", "arch_stone", facing=-1.0)
                b.merge(face.transformed(rot_y(k * math.pi / 2)))
            b.merge(_fountain(rng, 0.9))
            _doorway(b, 0.0, 0.0, 1.3, 2.6, S / 2)
            asm.add_socket(m, "door", (0.0, 0.0, S / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "courtyard", (c / 4, 0.02, c / 4), (0.0, 1.0, 0.0), part="body", kind="spot")
            asm.add_socket(m, "roof", (0.0, h, S / 2 - t / 2), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta.update(floor=0.0, roof=round(h, 3), courtyard=[round(c, 2), round(c, 2)], water=True)
            for sz in (-1, 1):
                asm.box_collider(m, "body", (-S / 2, 0.0, sz * S / 2 if sz < 0 else S / 2 - t),
                                 (S / 2, h, -S / 2 + t if sz < 0 else S / 2))
            for sx in (-1, 1):
                asm.box_collider(m, "body", (-S / 2 if sx < 0 else S / 2 - t, 0.0, -c / 2),
                                 (-S / 2 + t if sx < 0 else S / 2, h, c / 2))
        elif variant == "caravanserai":
            S, h, t = rng.uniform(26.0, 32.0), 6.0, 4.0
            c = S - 2 * t
            wall = rng.pick(["mud_brick", "sandstone", "adobe"])
            for sz in (-1, 1):
                if sz > 0:                                                # the front, split round the gate
                    gw = 4.0
                    for sx in (-1, 1):
                        b.merge(box(S / 2 - gw / 2, h, t, wall, center=(sx * (S / 4 + gw / 4), h / 2, S / 2 - t / 2)))
                    b.merge(box(gw + 2.4, h + 2.5, t + 0.6, wall, center=(0.0, (h + 2.5) / 2 + 0.0, S / 2 - t / 2)))
                else:
                    b.merge(box(S, h, t, wall, center=(0.0, h / 2, -S / 2 + t / 2)))
            for sx in (-1, 1):
                b.merge(box(t, h, c, wall, center=(sx * (S / 2 - t / 2), h / 2, 0.0)))
            flat_poly([(-S / 2, -S / 2), (S / 2, -S / 2), (S / 2, -c / 2), (-S / 2, -c / 2)], h + 0.01, "roof_plaster",
                      cell=2.0, mesh=b)
            flat_poly([(-S / 2, c / 2), (S / 2, c / 2), (S / 2, S / 2), (-S / 2, S / 2)], h + 0.01, "roof_plaster",
                      cell=2.0, mesh=b)
            for sx in (-1, 1):
                flat_poly([(sx * S / 2, -c / 2), (sx * (S / 2 - t), -c / 2), (sx * (S / 2 - t), c / 2),
                           (sx * S / 2, c / 2)], h + 0.01, "roof_plaster", cell=2.0, mesh=b)
            _parapet(b, S / 2, S / 2, h, 0.9, wall, merlons=True)
            for k in range(4):                                            # an arcade of bays round the yard
                face = Mesh()
                n = max(3, int(c / 3.2))
                for i in range(n):
                    x = -c / 2 + (i + 0.5) * c / n
                    _doorway(face, x, 0.0, c / n * 0.65, 3.4, c / 2, "paint_black", "arch_stone", facing=-1.0)
                b.merge(face.transformed(rot_y(k * math.pi / 2)))
            _doorway(b, 0.0, 0.0, 3.6, 5.2, S / 2 + 0.3, "paint_black")  # the great gate
            b.merge(box(5.6, 0.7, 0.2, "zellige", center=(0.0, h + 1.4, S / 2 + 0.31)))
            b.merge(_well(rng))
            asm.add_socket(m, "gate", (0.0, 0.0, S / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "door", (0.0, 0.0, S / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "courtyard", (c / 4, 0.0, c / 4), (0.0, 1.0, 0.0), part="body", kind="spot")
            asm.add_socket(m, "roof", (0.0, h, -S / 2 + t / 2), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta.update(floor=0.0, roof=h, courtyard=[round(c, 2), round(c, 2)], walkable=True)
            asm.box_collider(m, "body", (-S / 2, 0.0, -S / 2), (S / 2, h, -S / 2 + t))
            for sx in (-1, 1):
                asm.box_collider(m, "body", (min(sx * S / 2, sx * (S / 2 - t)), 0.0, -S / 2 + t),
                                 (max(sx * S / 2, sx * (S / 2 - t)), h, S / 2))
                asm.box_collider(m, "body", (min(sx * 2.0, sx * (S / 2 - t)), 0.0, S / 2 - t),
                                 (max(sx * 2.0, sx * (S / 2 - t)), h, S / 2))
        elif variant == "tower":
            R, h = rng.uniform(1.3, 1.7), rng.uniform(16.0, 22.0)
            wall = rng.pick(["sandstone", "whitewash_wall", "mud_brick"])
            b.merge(box(2 * R + 1.2, 4.0, 2 * R + 1.2, wall, center=(0.0, 2.0, 0.0)))
            b.merge(cylinder(R, R * 0.9, h - 4.0, wall, 12, "y", (0.0, 4.0 + (h - 4.0) / 2, 0.0)))
            for y in (h * 0.4, h * 0.6):
                b.merge(cylinder(R + 0.05, R * 0.95 + 0.05, 0.5, "zellige", 12, "y", (0.0, y, 0.0)))
            b.merge(cylinder(R + 0.6, R + 0.6, 0.2, wall, 12, "y", (0.0, h - 2.6, 0.0)))   # the balcony
            for k in range(12):
                a = TAU * k / 12
                b.merge(cylinder(0.04, 0.04, 0.8, "dark_wood", 4, "y", (math.cos(a) * (R + 0.5), h - 2.1,
                                                                         math.sin(a) * (R + 0.5))))
            b.merge(cylinder(R * 0.7, R * 0.7, 2.2, wall, 12, "y", (0.0, h - 1.3, 0.0)))
            b.merge(sphere(R * 0.75, "dome_tile", 4, 12, (0.0, h - 0.2, 0.0), (1.0, 1.3, 1.0), hemisphere=True))
            b.merge(cylinder(0.05, 0.02, 1.0, "brass", 6, "y", (0.0, h + R + 0.3, 0.0)))
            _doorway(b, 0.0, 0.0, 0.9, 2.2, R + 0.6)
            asm.add_socket(m, "door", (0.0, 0.0, R + 0.7), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "lookout", (0.0, h - 2.5, R + 0.3), (0.0, 0.0, 1.0), part="body", kind="spawn")
            m.meta.update(floor=0.0)
            asm.box_collider(m, "body", (-R - 0.6, 0.0, -R - 0.6), (R + 0.6, h, R + 0.6))
        elif variant == "gate":
            w, h, d = 4.0, 8.0, 5.0
            wall = rng.pick(["mud_brick", "sandstone", "adobe"])
            for sx in (-1, 1):                                            # two flanking towers
                b.merge(box(4.0, h + 2.0, d + 1.0, wall, center=(sx * (w / 2 + 2.0), (h + 2.0) / 2, 0.0)))
                tower = Mesh()
                _parapet(tower, 2.0, (d + 1.0) / 2, h + 2.0, 0.5, wall, 0.3, merlons=True)
                b.merge(tower.transformed(translate(sx * (w / 2 + 2.0), 0.0, 0.0)))
            b.merge(box(w, h - 5.5, d, wall, center=(0.0, 5.5 + (h - 5.5) / 2, 0.0)))   # over the passage
            for s in (-1, 1):
                _doorway(b, 0.0, 0.0, w - 0.2, 5.5, s * d / 2, "paint_black", "arch_stone", facing=float(s))
            b.merge(box(w + 0.4, 0.6, 0.15, "zellige", center=(0.0, 6.4, d / 2 + 0.05)))
            asm.add_socket(m, "gate", (0.0, 0.0, d / 2), (0.0, 0.0, 1.0), part="body", kind="door")
            for sx in (-1, 1):
                asm.box_collider(m, "body", (min(sx * w / 2, sx * (w / 2 + 4.0)), 0.0, -d / 2 - 0.5),
                                 (max(sx * w / 2, sx * (w / 2 + 4.0)), h + 2.0, d / 2 + 0.5))
            m.meta["opening"] = [w - 0.2, 5.5]
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def _fountain(rng, r=1.2):
    """An eight-sided tiled basin with a column and a bowl spilling water."""
    m = Mesh()
    m.merge(cylinder(r, r, 0.6, "zellige", 8, "y", (0.0, 0.3, 0.0), cap_mats=("marble", "marble")))
    m.merge(cylinder(r + 0.08, r + 0.08, 0.1, "marble", 8, "y", (0.0, 0.62, 0.0)))
    m.merge(cylinder(r - 0.12, r - 0.12, 0.02, "pond_water", 8, "y", (0.0, 0.64, 0.0)))
    m.merge(cylinder(0.12, 0.15, 1.0, "marble", 8, "y", (0.0, 1.0, 0.0)))
    m.merge(sphere(r * 0.38, "marble", 3, 10, (0.0, 1.45, 0.0), (1.0, 0.35, 1.0)))
    m.merge(cylinder(r * 0.32, r * 0.32, 0.02, "pond_water", 10, "y", (0.0, 1.55, 0.0)))
    m.merge(cylinder(0.05, 0.02, 0.4, "brass", 6, "y", (0.0, 1.75, 0.0)))
    return m


def _well(rng):
    m = Mesh()
    m.merge(cylinder(0.8, 0.8, 0.8, "sandstone", 12, "y", (0.0, 0.4, 0.0)))
    m.merge(cylinder(0.62, 0.62, 0.02, "paint_black", 12, "y", (0.0, 0.81, 0.0)))
    for sx in (-1, 1):
        m.merge(N.limb([(sx * 0.7, 0.8, 0.0), (sx * 0.7, 2.2, 0.0)], [0.06, 0.05], "dark_wood", 5))
    m.merge(N.limb([(-0.8, 2.15, 0.0), (0.8, 2.15, 0.0)], [0.05, 0.05], "dark_wood", 5))
    m.merge(cylinder(0.12, 0.12, 0.12, "dark_wood", 8, "z", (0.0, 2.15, 0.0)))
    m.merge(cylinder(0.01, 0.01, 0.8, "rope", 3, "y", (0.0, 1.7, 0.0)))
    m.merge(cylinder(0.14, 0.11, 0.22, "copper", 8, "y", (0.0, 1.2, 0.0)))
    return m


def building_clips(variant, seed):
    return H.idle(lambda: building(variant, seed))


# --------------------------------------------------------------------------- walls and arcades

STRUCTURES = ["wall", "arcade"]


def structure(variant="wall", seed=0, length=0.0):
    """A crenellated city wall with a walk along its top (meta["walkway"])
    and an arcade of arches under a flat roof, each `length` metres along +x
    (0: 12 m)."""
    rng = _rng("structure", variant, seed)
    m = _model(f"bazaar_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    L = length or 12.0
    with uv_density(1.0):
        if variant == "wall":
            mat = rng.pick(["mud_brick", "adobe", "sandstone"])
            h, t = 5.0, 1.6
            b.merge(box(L, h, t, mat, center=(L / 2, h / 2, 0.0), top=(1.0, 0.9)))
            flat_poly([(0.0, -t * 0.45), (L, -t * 0.45), (L, t * 0.45), (0.0, t * 0.45)], h + 0.01, "roof_plaster",
                      cell=2.0, mesh=b)
            n = max(2, int(L / 1.2))
            for i in range(n):
                x = (i + 0.5) * L / n
                b.merge(box(0.6, 0.7, 0.3, mat, center=(x, h + 0.35, t * 0.45 - 0.15)))
            asm.box_collider(m, "body", (0.0, 0.0, -t / 2), (L, h, t / 2))
            m.meta.update(walkway=h)
        elif variant == "arcade":
            mat = rng.pick(["whitewash_wall", "sandstone", "plaster_pink"])
            d, h = 3.0, 3.6
            n = max(1, int(round(L / 3.0)))
            bay = L / n
            for i in range(n + 1):                                        # piers front and back
                for z in (0.0, -d):
                    b.merge(box(0.5, h, 0.5, mat, center=(i * bay, h / 2, z)))
            b.merge(box(L + 0.5, 0.9, d + 0.5, mat, center=(L / 2, h + 0.45, -d / 2)))
            flat_poly([(-0.25, -d - 0.25), (L + 0.25, -d - 0.25), (L + 0.25, 0.25), (-0.25, 0.25)], h + 0.91,
                      "roof_plaster", cell=2.0, mesh=b)
            for i in range(n):                                            # a round arch over every bay
                cx = (i + 0.5) * bay
                r = bay / 2 - 0.25
                pts = [(cx + r * math.cos(math.pi * k / 10), h - r + r * math.sin(math.pi * k / 10) - 0.15, 0.2)
                       for k in range(11)]
                b.merge(N.limb(pts, [0.14] * 11, "arch_stone", 5, caps=False))
            flat_poly([(0.0, -d), (L, -d), (L, 0.0), (0.0, 0.0)], 0.02, "zellige", cell=2.0, mesh=b)
            m.meta.update(walkable=True, roof=h + 0.9)
        else:
            raise ValueError(variant)
    asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
    asm.add_socket(m, "end_b", (L, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
    m.meta["length"] = L
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


# --------------------------------------------------------------------------- market stalls

STALLS = ["spices", "fruit", "rugs", "pottery", "lamps", "brass", "cloth"]


def stall(variant="spices", seed=0):
    """A market stall under a striped awning, named for its goods; a
    "trader" spot behind the counter. The lamp stall's lamps glow."""
    rng = _rng("stall", variant, seed)
    m = _model(f"bazaar_stall_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    w, d = 3.0, 1.6
    with uv_density(1.0):
        for sx in (-1, 1):
            for sz in (-1, 1):
                b.merge(N.limb([(sx * w / 2, -0.05, sz * d / 2), (sx * w / 2, 2.3 + (0.3 if sz < 0 else 0.0),
                                                                   sz * d / 2)], [0.05, 0.05], "dark_wood", 5))
        cloth = rng.pick(["awning_blue", "awning_red"])
        b.poly([(-w / 2 - 0.2, 2.6, -d / 2 - 0.2), (w / 2 + 0.2, 2.6, -d / 2 - 0.2), (w / 2 + 0.2, 2.2, d / 2 + 0.6),
                (-w / 2 - 0.2, 2.2, d / 2 + 0.6)], cloth, outward=(0.0, 0.0, 0.0))
        b.poly([(-w / 2 - 0.2, 2.58, -d / 2 - 0.2), (w / 2 + 0.2, 2.58, -d / 2 - 0.2), (w / 2 + 0.2, 2.18, d / 2 + 0.6),
                (-w / 2 - 0.2, 2.18, d / 2 + 0.6)], cloth, outward=(0.0, 5.0, 0.0))
        for i in range(7):                                                # a scalloped valance
            x = -w / 2 - 0.2 + (i + 0.5) * (w + 0.4) / 7
            b.merge(sphere(0.2, cloth, 2, 6, (x, 2.15, d / 2 + 0.6), (1.0, 0.8, 0.1)))
        b.merge(box(w, 0.9, d * 0.6, "planks", center=(0.0, 0.45, d * 0.2)))      # the counter
        top = 0.9
        if variant == "spices":
            for i, mat in enumerate(("spice_red", "spice_yellow", "spice_green", "spice_brown", "spice_red")):
                x = -w / 2 + 0.35 + i * (w - 0.7) / 4
                b.merge(cylinder(0.22, 0.22, 0.12, "brass_tray", 10, "y", (x, top + 0.06, d * 0.2)))
                b.merge(cylinder(0.2, 0.02, 0.3, mat, 10, "y", (x, top + 0.27, d * 0.2)))
            for k in range(3):
                b.merge(sphere(0.3, "sacks", 3, 8, (-1.0 + k, 0.3, d / 2 + 0.5), (1.0, 1.1, 1.0)))
                b.merge(cylinder(0.24, 0.24, 0.03, rng.pick(["spice_red", "spice_yellow", "spice_brown"]), 8, "y",
                                 (-1.0 + k, 0.62, d / 2 + 0.5)))
        elif variant == "fruit":
            for i, mat in enumerate(("oranges", "dates", "pomegranate", "olives")):
                x = -w / 2 + 0.45 + i * (w - 0.9) / 3
                b.merge(cylinder(0.32, 0.26, 0.2, "cloth_woven", 10, "y", (x, top + 0.1, d * 0.2)))
                b.merge(sphere(0.3, mat, 3, 8, (x, top + 0.2, d * 0.2), (1.0, 0.5, 1.0), hemisphere=True))
        elif variant == "rugs":
            b.merge(N.limb([(-w / 2, 2.0, -d / 2 + 0.1), (w / 2, 2.0, -d / 2 + 0.1)], [0.03, 0.03], "dark_wood", 4))
            for i in range(3):                                            # rugs hung from the back rail
                x = -w / 2 + 0.55 + i * (w - 1.1) / 2
                b.merge(box(0.9, 1.6, 0.03, rng.pick(["carpet_star", "kilim", "rug"]),
                            center=(x, 1.2, -d / 2 + 0.12)))
            for k in range(4):
                b.merge(box(1.4, 0.08, 0.9, rng.pick(["carpet_star", "kilim", "rug"]),
                            center=(0.0, top + 0.04 + 0.08 * k, d * 0.2)))
        elif variant == "pottery":
            for i in range(5):
                x = -w / 2 + 0.35 + i * (w - 0.7) / 4
                s = rng.uniform(0.14, 0.22)
                b.merge(sphere(s, rng.pick(["pottery_blue", "terracotta", "pottery_blue"]), 3, 9, (x, top + s, d * 0.2),
                               (1.0, 1.2, 1.0)))
            for k in range(3):
                b.merge(sphere(0.35, "terracotta", 3, 9, (-1.0 + k, 0.35, d / 2 + 0.6), (1.0, 1.25, 1.0)))
                b.merge(cylinder(0.14, 0.18, 0.2, "terracotta", 8, "y", (-1.0 + k, 0.85, d / 2 + 0.6)))
        elif variant == "lamps":
            for i in range(5):                                            # lamps hung from the awning frame
                x = -w / 2 + 0.35 + i * (w - 0.7) / 4
                y = 1.75 - 0.15 * (i % 2)
                b.merge(cylinder(0.008, 0.008, 2.35 - y, "iron", 3, "y", (x, (2.35 + y) / 2 + 0.1, 0.1)))
                b.merge(sphere(0.16, "lamp_glass", 3, 8, (x, y, 0.1), (1.0, 1.3, 1.0)))
                b.merge(cylinder(0.08, 0.02, 0.14, "brass", 6, "y", (x, y + 0.24, 0.1)))
            for i in range(3):
                b.merge(sphere(0.14, "lamp_glass", 3, 8, (-0.8 + 0.8 * i, top + 0.14, d * 0.2)))
            asm.add_socket(m, "light", (0.0, 1.7, 0.1), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "brass":
            for i in range(3):
                b.merge(cylinder(0.4 - 0.05 * i, 0.4 - 0.05 * i, 0.03, "brass_tray", 14, "y",
                                 (-0.8, top + 0.02 + 0.04 * i, d * 0.2)))
            for i in range(3):
                x = 0.0 + 0.5 * i
                b.merge(sphere(0.16, "copper", 3, 8, (x, top + 0.16, d * 0.2), (1.0, 1.1, 1.0)))
                b.merge(N.limb([(x, top + 0.3, d * 0.2), (x + 0.12, top + 0.45, d * 0.2), (x + 0.2, top + 0.4,
                                                                                         d * 0.2)], [0.02] * 3,
                               "brass", 4))
        elif variant == "cloth":
            for i in range(6):                                            # bolts of cloth stacked on the counter
                mat = ("cloth_red", "cloth_yellow", "cloth_teal", "cloth_blue", "cloth_green", "cloth_white")[i]
                b.merge(cylinder(0.1, 0.1, 1.1, mat, 8, "x", (-0.6 * (i // 3), top + 0.1 + 0.2 * (i // 3),
                                                              d * 0.2 - 0.25 + 0.22 * (i % 3))))
            for i in range(3):
                b.merge(box(0.7, 1.4, 0.02, rng.pick(["cloth_red", "cloth_teal", "cloth_woven"]),
                            center=(0.6, 1.3, -d / 2 + 0.1 + 0.08 * i)))
        else:
            raise ValueError(variant)
    asm.add_socket(m, "trader", (0.0, 0.0, -d / 2 + 0.4), (0.0, 0.0, 1.0), part="body", kind="spot")
    m.meta["goods"] = variant
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    asm.box_collider(m, "body", (-w / 2, 0.0, -0.1), (w / 2, 0.9, d / 2))
    return m


# --------------------------------------------------------------------------- street things

PROPS = ["fountain", "well", "pottery", "spice_sacks", "rug_pile", "hanging_lamp", "cart", "planter", "laundry_line"]


def prop(variant="fountain", seed=0):
    """Things of the streets and yards. The fountain and well have
    meta["water"]; the hanging lamp a "light" socket; the laundry sways in
    "sway"."""
    rng = _rng("prop", variant, seed)
    m = _model(f"bazaar_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "fountain":
            b.merge(_fountain(rng, rng.uniform(1.1, 1.5)))
            m.meta["water"] = True
        elif variant == "well":
            b.merge(_well(rng))
            m.meta["water"] = True
        elif variant == "pottery":
            n = rng.randrange(4, 7)
            for k in range(n):                                            # jars in a loose ring
                a, dd = TAU * k / n + rng.uniform(-0.2, 0.2), 0.0 if k == 0 else rng.uniform(0.7, 0.9)
                s = rng.uniform(0.32, 0.38) if k == 0 else rng.uniform(0.18, 0.28)
                c = (math.cos(a) * dd, s * 1.2, math.sin(a) * dd)
                b.merge(sphere(s, rng.pick(["terracotta", "pottery_blue", "clay"]), 3, 9, c, (1.0, 1.25, 1.0)))
                b.merge(cylinder(s * 0.4, s * 0.5, s * 0.35, "terracotta", 8, "y", (c[0], c[1] + s * 1.3, c[2])))
        elif variant == "spice_sacks":
            for k in range(rng.randrange(3, 6)):
                x = -1.0 + 0.6 * k
                b.merge(sphere(0.3, "sacks", 3, 8, (x, 0.3, 0.0), (1.0, 1.15, 1.0)))
                b.merge(cylinder(0.27, 0.27, 0.06, "sacks", 8, "y", (x, 0.64, 0.0)))
                b.merge(cylinder(0.24, 0.02, 0.2, rng.pick(["spice_red", "spice_yellow", "spice_green", "spice_brown"]),
                                 8, "y", (x, 0.77, 0.0)))
        elif variant == "rug_pile":
            for k in range(rng.randrange(5, 9)):
                b.merge(box(1.8 - 0.05 * k, 0.08, 1.2 - 0.03 * k, rng.pick(["carpet_star", "kilim", "rug"]),
                            center=(rng.uniform(-0.05, 0.05), 0.04 + 0.08 * k, 0.0)).transformed(
                                rot_y(rng.uniform(-0.15, 0.15))))
            b.merge(cylinder(0.12, 0.12, 1.6, rng.pick(["kilim", "rug"]), 10, "x", (0.0, 0.12, 0.9)))
        elif variant == "hanging_lamp":
            b.merge(box(0.2, 0.2, 0.05, "iron", center=(0.0, 2.6, -0.02)))
            b.merge(N.limb([(0.0, 2.6, 0.0), (0.0, 2.6, 0.6), (0.0, 2.5, 0.7)], [0.02] * 3, "iron", 4))
            b.merge(sphere(0.2, "lamp_glass", 3, 8, (0.0, 2.15, 0.7), (1.0, 1.4, 1.0)))
            b.merge(N.cone(0.16, 0.2, 2.4, "brass", 8, c=(0.0, 0.7)))
            b.merge(cylinder(0.008, 0.008, 0.2, "iron", 3, "y", (0.0, 2.5, 0.7)))
            asm.add_socket(m, "light", (0.0, 2.15, 0.7), (0.0, -1.0, 0.0), part="body", kind="light")
            m.meta["wall_mounted"] = True
        elif variant == "cart":
            b.merge(box(1.6, 0.1, 1.0, "planks", center=(0.0, 0.7, 0.0)))
            for s in (-1, 1):
                b.merge(box(1.6, 0.3, 0.05, "planks", center=(0.0, 0.9, s * 0.5)))
                b.merge(cylinder(0.55, 0.55, 0.08, "dark_wood", 12, "z", (0.0, 0.55, s * 0.6)))
                b.merge(N.limb([(0.8, 0.72, s * 0.3), (2.2, 0.5, s * 0.25)], [0.04, 0.035], "dark_wood", 5))
            for k in range(4):
                b.merge(sphere(0.2, rng.pick(["oranges", "pomegranate", "sacks"]), 3, 7,
                               (-0.5 + 0.35 * k, 0.9, rng.uniform(-0.2, 0.2))))
        elif variant == "planter":
            b.merge(cylinder(0.4, 0.3, 0.6, "terracotta", 10, "y", (0.0, 0.3, 0.0)))
            b.merge(cylinder(0.44, 0.44, 0.08, "terracotta", 10, "y", (0.0, 0.62, 0.0)))
            b.merge(cylinder(0.36, 0.36, 0.02, "dirt", 10, "y", (0.0, 0.6, 0.0)))
            crown = Mesh()
            for _ in range(4):
                c = (rng.uniform(-0.2, 0.2), rng.uniform(0.9, 1.2), rng.uniform(-0.2, 0.2))
                crown.merge(N.blob(c, 0.3, rng.pick(["oleander", "bougainvillea"]), rng, (1.2, 0.9, 1.2), 0.25, 3, 7))
            N.sway(m, crown, (0.0, 0.6, 0.0), 0.04)
        elif variant == "laundry_line":
            L = rng.uniform(4.0, 6.0)
            for x in (0.0, L):
                b.merge(N.limb([(x, -0.05, 0.0), (x, 2.4, 0.0)], [0.05, 0.04], "dark_wood", 5))
            line = Mesh()
            pts = [(L * t / 8, 2.3 - 0.25 * math.sin(math.pi * t / 8), 0.0) for t in range(9)]
            line.merge(N.limb(pts, [0.008] * 9, "rope", 3, caps=False))
            n = rng.randrange(3, 6)
            for k in range(n):                                            # cloths pegged on the line
                t = (k + 0.5 + rng.uniform(-0.15, 0.15)) / n
                x = L * t
                y = 2.3 - 0.25 * math.sin(math.pi * t)
                cw, ch = rng.uniform(0.4, 0.7), rng.uniform(0.5, 0.9)
                line.merge(box(cw, ch, 0.02, rng.pick(["cloth_red", "cloth_white", "cloth_teal", "cloth_yellow",
                                                       "kilim"]), center=(x, y - ch / 2, 0.0)))
            m.add("laundry", line.transformed(translate(0.0, -2.3, 0.0)), offset=(0.0, 2.3, 0.0), parent="body")
            H.joint(m, "laundry", "x", -0.12, 0.12)
            m.meta["length"] = round(L, 2)
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant in ("fountain", "well", "cart", "planter"):
        _solid(m)
    return m


def prop_clips(variant, seed):
    if variant in ("laundry_line", "planter"):
        return asm.joint_clips(lambda: prop(variant, seed), 8, 4, "sway")
    return H.idle(lambda: prop(variant, seed))


# --------------------------------------------------------------------------- trees and plants

TREES = ["date_palm", "fig", "orange", "olive"]


def tree(variant="date_palm", seed=0, height=0.0):
    """A date palm hung with fruit, a spreading fig, a round orange tree and
    a gnarled olive. height 0 picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = _model(f"bazaar_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    h = height or {"date_palm": 11.0, "fig": 5.0, "orange": 4.5, "olive": 5.0}[variant] * rng.uniform(0.85, 1.15)
    with uv_density(1.0):
        if variant == "date_palm":
            r = 0.25
            lean = rng.uniform(0.2, 0.7)
            pts = [(0.0, -0.05, 0.0), (lean * 0.3, h * 0.35, 0.0), (lean * 0.7, h * 0.7, 0.0), (lean, h, 0.0)]
            b.merge(N.limb(pts, [r * 1.3, r, r * 0.95, r * 0.9], "palm_trunk", 7))
            top = pts[-1]
            for k in range(rng.randrange(12, 16)):
                a = TAU * k / 14 + rng.uniform(-0.15, 0.15)
                N.strip(N.arc(top, a, 3.6, rng.uniform(0.6, 1.4), 2.0, 6), [0.1, 0.5, 0.6, 0.5, 0.4, 0.2, 0.0],
                        "palm_frond", m=crown)
            for k in range(rng.randrange(3, 6)):                          # clusters of dates under the crown
                a = rng.uniform(0, TAU)
                c = (top[0] + math.cos(a) * 0.45, top[1] - 0.6, top[2] + math.sin(a) * 0.45)
                crown.merge(sphere(0.28, "dates", 3, 7, c, (0.9, 1.4, 0.9)))
            pivot = top
            rr = r
        elif variant in ("fig", "orange", "olive"):
            r = {"fig": 0.16, "orange": 0.11, "olive": 0.2}[variant]
            mat = {"fig": "bark", "orange": "bark_dark", "olive": "bark_dark"}[variant]
            if variant == "olive":                                        # a twisted, split old trunk
                for s in (-1, 1):
                    pts = [(s * 0.15, -0.05, 0.0), (s * 0.3, h * 0.2, 0.1 * s), (s * 0.1, h * 0.4, -0.1 * s)]
                    b.merge(N.limb(pts, [r, r * 0.8, r * 0.6], mat, 6))
                top = (0.0, h * 0.4, 0.0)
            else:
                t, top = N.trunk(h * (0.35 if variant == "fig" else 0.4), r, r * 0.75, rng, mat, 0.15, 3, 6)
                b.merge(t)
            leaf = {"fig": "fig_leaf", "orange": "orange_leaf", "olive": "leaves_light"}[variant]
            spread = {"fig": 0.45, "orange": 0.3, "olive": 0.38}[variant]
            for k in range(5):
                a = TAU * k / 5 + rng.uniform(-0.3, 0.3)
                end = (top[0] + math.cos(a) * h * spread, top[1] + h * rng.uniform(0.15, 0.3),
                       top[2] + math.sin(a) * h * spread)
                crown.merge(N.limb([top, end], [r * 0.6, r * 0.25], mat, 5))
                crown.merge(N.blob(end, h * 0.2, leaf, rng, (1.3, 0.85, 1.3), 0.3, 3, 8))
            crown.merge(N.blob((top[0], top[1] + h * 0.4, top[2]), h * 0.24, leaf, rng, (1.3, 0.9, 1.3), 0.3, 3, 8))
            pivot = top
            rr = r
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    N.sway(m, floor(crown), pivot, 0.03)
    meta_size(m)
    m.meta["trunk_radius"] = round(rr, 3)
    asm.box_collider(m, "body", (-rr, 0.0, -rr), (rr, min(h, 3.0), rr))
    return m


def tree_clips(variant, seed):
    return asm.joint_clips(lambda: tree(variant, seed), 8, 4, "sway")


PLANTS = ["oleander", "bougainvillea", "prickly_pear", "herbs"]


def plant(variant="oleander", seed=0):
    """An oleander in flower, bougainvillea over a trellis (meta["trellis"]
    is its width, its back at z = 0), a prickly pear and pots of herbs."""
    rng = _rng("plant", variant, seed)
    m = _model(f"bazaar_{variant}_{seed}", "plant")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "oleander":
            for _ in range(6):
                c = (rng.uniform(-0.5, 0.5), rng.uniform(0.6, 1.5), rng.uniform(-0.5, 0.5))
                b.merge(N.limb([(0.0, -0.02, 0.0), c], [0.03, 0.02], "twigs", 3))
                crown.merge(N.blob(c, 0.4, "oleander", rng, (1.2, 0.9, 1.2), 0.25, 3, 7))
        elif variant == "bougainvillea":
            w = rng.uniform(2.0, 3.0)
            for x in (-w / 2, w / 2):
                b.merge(N.limb([(x, -0.05, 0.0), (x, 2.6, 0.0)], [0.03, 0.03], "dark_wood", 4))
            for y in (0.8, 1.6, 2.4):
                b.merge(N.limb([(-w / 2, y, 0.0), (w / 2, y, 0.0)], [0.02, 0.02], "dark_wood", 4))
            b.merge(N.limb([(0.0, -0.02, 0.15), (0.1, 1.0, 0.15), (-0.2, 2.0, 0.15)], [0.05, 0.04, 0.03], "bark_dark", 5))
            for _ in range(9):
                c = (rng.uniform(-w / 2, w / 2), rng.uniform(0.6, 2.8), rng.uniform(0.15, 0.35))
                crown.merge(N.blob(c, 0.45, "bougainvillea", rng, (1.3, 0.9, 0.6), 0.25, 3, 7))
            m.meta["trellis"] = round(w, 2)
        elif variant == "prickly_pear":
            pads = [((0.0, 0.35, 0.0), 0.0), ((0.25, 0.8, 0.0), 0.5), ((-0.25, 0.85, 0.05), -0.4), ((0.35, 1.25, 0.0), 0.2),
                    ((-0.05, 1.3, 0.0), -0.1)]
            for c, a in pads:
                pad = sphere(0.3, "prickly_pear", 3, 9, (0.0, 0.0, 0.0), (0.9, 1.2, 0.25))
                b.merge(pad.transformed(translate(*c), rot_y(rng.uniform(-0.6, 0.6))))
            for c, _ in pads[3:]:
                b.merge(sphere(0.06, "pomegranate", 2, 6, (c[0], c[1] + 0.35, c[2])))
        elif variant == "herbs":
            for k in range(3):
                x = -0.5 + 0.5 * k
                b.merge(cylinder(0.18, 0.14, 0.28, "terracotta", 8, "y", (x, 0.14, 0.0)))
                crown.merge(N.blob((x, 0.4, 0.0), 0.18, rng.pick(["leaves", "leaves_light", "spice_green"]), rng,
                                   (1.1, 0.9, 1.1), 0.3, 2, 6))
        else:
            raise ValueError(variant)
    if not crown.tris:
        crown.merge(sphere(0.01, "leaves", 1, 3, (0.0, 0.1, 0.0)))
    m.parts["body"].mesh = floor(b)
    N.sway(m, floor(crown), (0.0, 0.0, 0.0), 0.04)
    meta_size(m)
    return m


def plant_clips(variant, seed):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- animals

ANIMALS = {
    "camel": ("quad", dict(length=1.9, shoulder=1.6, chest=(0.3, 0.38), hips=(0.26, 0.32), tuck=0.2, neck=0.9,
                           neck_r=0.12, neck_angle=0.5, head=0.4, head_r=0.11, snout=0.18, snout_r=0.08, leg_r=0.07,
                           paw=0.12, stance="straight", ears="small", ear=0.06, tail="thin", tail_len=0.4,
                           tail_r=0.04, tail_lift=-0.6, fangs=False, coat="coat_camel", belly="coat_camel",
                           feet="fur_sand", eyes="paint_black"),
              ["coat_camel"], ("bellow", "bellow", "grunt", "bellow"), (1.4, 9.0), (2, 6)),
    "donkey": ("quad", dict(length=1.1, shoulder=0.95, chest=(0.22, 0.27), hips=(0.2, 0.24), tuck=0.1, neck=0.4,
                            neck_r=0.1, neck_angle=0.6, head=0.4, head_r=0.1, snout=0.16, snout_r=0.07, leg_r=0.05,
                            paw=0.06, stance="straight", ears="long", ear=0.22, tail="thin", tail_len=0.4,
                            tail_r=0.03, tail_lift=-0.6, fangs=False, hooves=True, mane=True, coat="coat_donkey",
                            belly="fur_white", feet="paint_black", eyes="paint_black", mane_mat="fur_dark"),
               ["coat_donkey"], ("honk", "honk", "snort", "honk"), (1.1, 6.0), (1, 3)),
    "goat": ("quad", dict(length=0.9, shoulder=0.65, chest=(0.17, 0.21), hips=(0.15, 0.19), tuck=0.15, neck=0.3,
                          neck_r=0.07, neck_angle=0.75, head=0.24, head_r=0.07, snout=0.1, snout_r=0.045, leg_r=0.035,
                          paw=0.05, stance="straight", ears="floppy", ear=0.12, tail="thin", tail_len=0.1,
                          tail_r=0.03, tail_lift=0.6, horns="back", horn=0.16, fangs=False, hooves=True,
                          coat="fur_dark", belly="fur_brown", feet="paint_black", eyes="eye_yellow", horn_mat="horn"),
             ["fur_dark", "fur_brown", "fur_cream"], ("baa", "snort", "baa", "baa"), (1.1, 7.0), (3, 8)),
    "cat": ("quad", dict(length=0.45, shoulder=0.25, chest=(0.08, 0.09), hips=(0.08, 0.09), tuck=0.05, neck=0.08,
                         neck_r=0.05, neck_angle=0.5, head=0.1, head_r=0.06, snout=0.03, snout_r=0.03, leg_r=0.02,
                         paw=0.03, stance="straight", ears="pointy", ear=0.04, tail="thin", tail_len=0.35,
                         tail_r=0.015, tail_lift=0.5, coat="fur_tawny", belly="fur_cream", eyes="eye_yellow"),
            ["fur_tawny", "fur_grey", "fur_dark", "fur_cream"], ("hiss", "hiss", "hiss", "hiss"), (0.8, 5.0), (1, 2)),
    "pigeon": ("flyer", dict(body=(0.07, 0.07, 0.14), head=0.04, span=0.6, chord=0.14, hover=3.0, wing="bird",
                             ears=0.0, beak=0.025, tail=0.08, fangs=False, coat="feather_pigeon",
                             wing_mat="feather_pigeon", eyes="paint_red", beak_mat="paint_black",
                             feet="paint_red"),
               ["feather_pigeon"], ("squeak", "squeak", "squeak", "squeak"), (0.0, 0.0), (4, 12)),
}


def animal(variant="camel", seed=0):
    """Animals of the streets and caravans on procibattle.beast rigs (in the "bazaar" atlas)."""
    m = beast_animal(ANIMALS, LAYOUT, "bazaar", variant, seed, _rng("animal", variant, seed))
    if variant == "camel":                                              # the hump
        body = m.parts["body"].mesh
        lo, hi = body.bounds()
        body.merge(sphere(0.42, "coat_camel", 4, 10,
                          (0.0, hi[1] - 0.12, (lo[2] + hi[2]) / 2 - 0.05), (0.7, 1.35, 1.15), hemisphere=True))
        meta_size(m)
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["cobbles", "packed_earth", "sand", "paving", "zellige", "marble", "roof", "grass"]


def ground(variant="cobbles", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"cobbles": "cobble_sand", "packed_earth": "packed_earth", "sand": "sand", "paving": "flagstone",
           "zellige": "zellige", "marble": "marble", "roof": "roof_plaster", "grass": "grass"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 2.0)
        if variant in ("sand", "grass"):
            for _ in range(rng.randrange(2, 5)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 5, 0.3, 0.15, "dry_grass" if variant == "sand" else "leaves", 0.03, 0.45, c=c),
                        translate(0.0, 0.05, 0.0))
    return H.one(f"bazaar_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


PATCHES = ["market", "street", "courtyard", "caravan", "oasis"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="market", seed=0, size=48.0, density=1.0):
    """A square of the city, size metres a side (8 m steps). market: rows of
    stalls round a fountain; street: houses and tower houses both sides of a
    cobbled street with lamps, pots and a laundry line; courtyard: a
    courtyard house among orange trees; caravan: a caravan inn with camels,
    donkeys and palms on the sand; oasis: a pool under date palms with goats
    and a tent. Patches under 40 m leave out the biggest pieces."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 2, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    L = scatter.Layer
    extra, keep, paths = [], [], []
    big = size >= 40

    def put(model, x, z, turn=0.0, r=0.0):
        extra.append((model, (x, z), turn))
        if r:
            keep.append((x, z, r))

    def group(v, n, centre, spread):
        for k in range(n):
            a, d = rng.uniform(0, TAU), rng.uniform(0.3, 1.0) * spread
            x, z = centre[0] + math.cos(a) * d, centre[1] + math.sin(a) * d
            if max(abs(x), abs(z)) < half - 1.0:
                put(_kit("bazaar/animal", v, seed + k), x, z, rng.uniform(0, TAU))

    pots = L("bazaar/plant", {"herbs": 1, "oleander": 1}, 6.0, 0.3 * dens, 0.3, 0.6, 4, inset=1.5)
    if variant == "market":
        put(_kit("bazaar/prop", "fountain", seed), 0.0, 0.0, 0.0, 2.5)
        rows = 2 if big else 1
        k = 0
        for r in range(rows):
            for s in (-1, 1):
                z = s * (5.0 + 7.0 * r)
                n = max(2, int((size - 6) / 4.2))
                for i in range(n):
                    x = -half + 3.0 + (i + 0.5) * (size - 6) / n
                    put(_kit("bazaar/stall", STALLS[k % len(STALLS)], seed + k), x, z, 0.0 if s < 0 else math.pi, 1.8)
                    k += 1
        group("pigeon", rng.randrange(4, 8), (2.0, 2.0), 2.0)
        group("cat", 1, (-half / 2, 2.0), 1.0)
        layers = [pots]
        tiles = lambda i, j, x, z: ("bazaar/ground", "zellige" if max(abs(x), abs(z)) < 4 else "cobbles")  # noqa
    elif variant == "street":
        n = max(2, int(size / 8))
        for i in range(n):
            x = -half + (i + 0.5) * size / n
            for s in (-1, 1):
                v = "tower_house" if rng.uniform(0, 1) < 0.25 else "house"
                put(_kit("bazaar/building", v, seed + i * 2 + (s > 0)), x, s * (half / 2 + 1.5),
                    0.0 if s < 0 else math.pi, 4.0)
        for k in range(n):
            x = -half + (k + 0.5) * size / n
            if k % 2:
                put(_kit("bazaar/prop", rng.pick(["pottery", "planter", "spice_sacks", "cart"]), seed + k), x, 3.0,
                    0.0, 1.0)
        if big:
            put(_kit("bazaar/prop", "laundry_line", seed), -2.0, -3.5, 0.0, 0.0)
        paths.append(([(-half, 0.0), (half, 0.0)], 5.0))
        group("cat", 2, (0.0, 0.0), 4.0)
        group("donkey", 1, (half / 3, 0.0), 1.0)
        layers = [pots]
        tiles = lambda i, j, x, z: ("bazaar/ground", "cobbles" if abs(z) < 6 else "packed_earth")  # noqa: E731
    elif variant == "courtyard":
        put(_kit("bazaar/building", "courtyard_house" if big else "house", seed), 0.0, 0.0, 0.0, 9.0 if big else 4.5)
        for k, (x, z) in enumerate(((-half + 4, -half + 4), (half - 4, -half + 4), (-half + 4, half - 4))):
            put(_kit("bazaar/plant", "bougainvillea", seed + k), x, z, rng.uniform(0, TAU), 1.5)
        layers = [L("bazaar/tree", {"orange": 2, "fig": 1, "olive": 1}, 7.0, 0.6 * dens, 0.3, 1.5, 5, inset=2.0), pots]
        tiles = lambda i, j, x, z: ("bazaar/ground", "cobbles" if max(abs(x), abs(z)) < 10 else "packed_earth")  # noqa
    elif variant == "caravan":
        if big:
            put(_kit("bazaar/building", "caravanserai", seed), 0.0, -half / 4, 0.0, 22.0)
            group("camel", rng.randrange(3, 6), (half / 2, half - 5.0), 3.0)
        else:
            put(_kit("bazaar/prop", "well", seed), 0.0, -2.0, 0.0, 1.5)
            group("camel", 3, (3.0, 4.0), 3.0)
        group("donkey", 2, (-half / 2, half / 2), 2.0)
        layers = [L("bazaar/tree", {"date_palm": 1}, 9.0, 0.5 * dens, 0.3, 2.0, 5, inset=2.0),
                  L("bazaar/plant", {"prickly_pear": 1}, 6.0, 0.3 * dens, 0.3, 0.8, 4)]
        tiles = lambda i, j, x, z: ("bazaar/ground", "packed_earth" if abs(z - half / 2) < 4 else "sand")  # noqa
    elif variant == "oasis":
        R = min(7.0, half * 0.4)
        put(_kit("bazaar/prop", "well", seed), R + 3.0, -R, 0.0, 1.5)
        keep.append((0.0, 0.0, R + 0.5))
        group("goat", rng.randrange(4, 8), (-half / 2, half / 2), 3.0)
        group("camel", 2, (half / 2, half / 2), 2.0)
        layers = [L("bazaar/tree", {"date_palm": 3, "fig": 1}, 5.5, 0.8 * dens, 0.4, 2.0, 5, inset=2.0),
                  L("bazaar/plant", {"oleander": 1, "prickly_pear": 1}, 4.0, 0.4 * dens, 0.3, 0.8, 4)]

        def tiles(i, j, x, z):
            d = math.hypot(x, z)
            return ("bazaar/ground", "grass" if d < R + 6 else "sand")
        pool = Mesh()
        N.water(pool, N.oval(R, R * 0.8, 16, rng, 0.08), 0.07, "pond_water")
        put(H.one(f"bazaar_pool_{seed}", pool, "prop", LAYOUT, water=True), 0.0, 0.0, 0.0)
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"bazaar_patch_{variant}_{seed}", LAYOUT, extra)


register("bazaar", "building", building, BUILDINGS, ("bazaar", "building"), LAYOUT, clips=building_clips,
         doc="a house with a roof terrace, a tower house, a domed hall, a courtyard house, a caravan inn, a tower "
             "and a city gate")
register("bazaar", "structure", structure, STRUCTURES, ("bazaar", "prop", "walkable"), LAYOUT,
         doc="a crenellated city wall and an arcade",
         params={"length": Param(0.0, 0.0, 60.0, "length along +x (0: 12 m)")})
register("bazaar", "stall", stall, STALLS, ("bazaar", "prop"), LAYOUT,
         doc="market stalls selling spices, fruit, rugs, pottery, lamps, brass and cloth")
register("bazaar", "prop", prop, PROPS, ("bazaar", "prop"), LAYOUT, clips=prop_clips,
         doc="a fountain, a well, pots, spice sacks, a pile of rugs, a hanging lamp, a cart, a planter and a "
             "laundry line")
register("bazaar", "tree", tree, TREES, ("bazaar", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="a date palm, a fig, an orange tree and an olive",
         params={"height": Param(0.0, 0.0, 20.0, "height in metres (0: from the seed)")})
register("bazaar", "plant", plant, PLANTS, ("bazaar", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="oleander, bougainvillea on a trellis, prickly pear and potted herbs")
register("bazaar", "animal", animal, list(ANIMALS), ("bazaar", "animal", "creature"), LAYOUT,
         clips=animal_clips, doc="camel, donkey, goat, cat and pigeon on beast rigs")
register("bazaar", "ground", ground, GROUNDS, ("bazaar", "tile"), LAYOUT)
register("bazaar", "patch", patch, PATCHES, ("bazaar", "scatter"), LAYOUT,
         doc="a market, a street, a courtyard house, a caravan halt and an oasis on 8 m ground tiles",
         params={"size": Param(48.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer plants than usual")})
