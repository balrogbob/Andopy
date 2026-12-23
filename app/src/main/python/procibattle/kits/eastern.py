"""East Asian-inspired temple, garden and village kit: buildings under
curved roofs with upturned eaves (a tiered pagoda, a temple hall, a roofed
gate, a tea house, a village house, a bell tower whose bell swings and an
open pavilion), bridges and walls (a moon bridge, a zigzag bridge, a
plastered wall and stepping stones, each any length), garden things (stone
and paper lanterns, an incense burner, a potted dwarf pine, a scholar's
rock, a water basin with a bamboo tipper, a drum and a hand cart), trees and
plants (cherry, maple, a cloud-pruned pine, willow, bamboo; lotus, azalea,
tea and reeds), animals (a crane, a deer, a macaque and a red panda), ground
tiles and temple, garden, village, bamboo grove and cherry park patches
(atlas layout "pagoda"). The designs are original and drawn from no one
place; nothing carries writing.

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Buildings have a "door" socket at
meta["floor"]; the gate a "gate" socket. Bridges and walls run along +x
from x = 0 with "end_a" / "end_b" sockets; bridges are walkable. Ground
tiles are 8 x 8 m, top surface at y = 0.05. Standard library only.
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

LAYOUT = "pagoda"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("eastern", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _solid(m, part="body", shrink=0.85, top=None):
    lo, hi = m.parts[part].mesh.bounds()
    asm.box_collider(m, part, (lo[0] * shrink, 0.0, lo[2] * shrink),
                     (hi[0] * shrink, top if top is not None else hi[1], hi[2] * shrink))


# --------------------------------------------------------------------------- the curved roof

def curved_roof(b, hw, hd, y, rise, mat="tile_grey", overhang=0.9, lift=0.45, under="lacquer_red",
                ridge=True, rows=6, segs=8):
    """A hipped roof over the rectangle +-hw, +-hd whose slopes sag into a
    curve and whose corners turn up: eaves at y, ridge at y + rise. A square
    plan meets at a point. Returns the eave height at the corners."""
    if hd > hw:                                                           # the ridge runs along the longer side
        r = Mesh()
        top = curved_roof(r, hd, hw, y, rise, mat, overhang, lift, under, ridge, rows, segs)
        b.merge(r.transformed(rot_y(math.pi / 2)))
        return top
    ex, ez = hw + overhang, hd + overhang
    rx = max(ex - ez, 0.0)

    def h(t, s):
        return y + rise * t ** 1.7 + lift * abs(s) ** 3 * (1 - t) ** 2

    def face(pt):
        grid = [[pt(i / rows, -1 + 2 * j / segs) for j in range(segs + 1)] for i in range(rows + 1)]
        for i in range(rows):
            for j in range(segs):
                q = [grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]]
                q = [p for k, p in enumerate(q) if math.dist(p, q[k - 1]) > 1e-5]
                if len(q) < 3:
                    continue
                b.poly(q, mat, outward=(0.0, y - 2.0, 0.0))
                b.poly([(p[0], p[1] - 0.14, p[2]) for p in q], under, outward=(0.0, y + rise + 4.0, 0.0))
        for j in range(segs):                                             # the thick eave edge
            a, c = grid[0][j], grid[0][j + 1]
            b.poly([a, c, (c[0], c[1] - 0.14, c[2]), (a[0], a[1] - 0.14, a[2])], under, outward=(0.0, y, 0.0))

    def xw(t):
        return rx + (ex - rx) * (1 - t)

    for sz in (1, -1):
        face(lambda t, s, sz=sz: (s * xw(t), h(t, s), sz * ez * (1 - t)))
    for sx in (1, -1):
        face(lambda t, s, sx=sx: (sx * xw(t), h(t, s), s * ez * (1 - t)))
    if ridge and rx > 0.05:
        b.merge(box(2 * rx + 0.3, 0.3, 0.3, mat, center=(0.0, y + rise + 0.1, 0.0)))
        for sx in (-1, 1):                                                # curling ridge ends
            b.merge(N.limb([(sx * (rx + 0.1), y + rise + 0.1, 0.0), (sx * (rx + 0.35), y + rise + 0.35, 0.0),
                            (sx * (rx + 0.3), y + rise + 0.6, 0.0)], [0.14, 0.11, 0.05], mat, 6))
    elif ridge:
        b.merge(cylinder(0.18, 0.05, 0.9, "cast_bronze", 8, "y", (0.0, y + rise + 0.35, 0.0)))
    return y + lift


def _bracket_band(b, hw, hd, y, h=0.35):
    """The painted beams and brackets under the eaves."""
    H.walls(b, -hw - 0.15, -hd - 0.15, hw + 0.15, hd + 0.15, y, y + h, "painted_beam", 1.0)


def _posts(b, hw, hd, y0, y1, step=2.2, mat="lacquer_red", r=0.16, front_only=False):
    nx = max(1, int(round(2 * hw / step)))
    nz = max(1, int(round(2 * hd / step)))
    pts = set()
    for i in range(nx + 1):
        x = -hw + 2 * hw * i / nx
        pts.add((round(x, 3), round(hd, 3)))
        if not front_only:
            pts.add((round(x, 3), round(-hd, 3)))
    if not front_only:
        for k in range(nz + 1):
            z = -hd + 2 * hd * k / nz
            pts.add((round(-hw, 3), round(z, 3)))
            pts.add((round(hw, 3), round(z, 3)))
    for x, z in sorted(pts):
        b.merge(cylinder(r, r, y1 - y0, mat, 8, "y", (x, (y0 + y1) / 2, z)))


def _plinth(b, hw, hd, h, steps_w=2.0):
    b.merge(box(2 * hw, h, 2 * hd, "stone_base", center=(0.0, h / 2, 0.0)))
    n = max(2, int(round(h / 0.18)))
    for k in range(n):                                                    # steps up the front
        sh = h * (k + 1) / n
        b.merge(box(steps_w, sh, 0.32, "stone_base", center=(0.0, sh / 2, hd + 0.32 * (n - k) - 0.16)))
    return hd + 0.32 * n


# --------------------------------------------------------------------------- buildings

BUILDINGS = ["pagoda", "hall", "gate", "tea_house", "house", "bell_tower", "pavilion"]


def building(variant="pagoda", seed=0, tiers=0):
    """Buildings under curved roofs. tiers: the pagoda's storeys (0: from
    the seed). The bell tower's bell swings in "ring"."""
    rng = _rng("building", variant, seed)
    m = _model(f"eastern_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    tile = rng.pick(["tile_grey", "tile_grey", "tile_green", "tile_ochre"])
    with uv_density(1.0):
        if variant == "pagoda":
            n = tiers or rng.randrange(3, 8)
            base = rng.uniform(5.0, 6.5)
            py = 0.9
            _plinth(b, base / 2 + 0.8, base / 2 + 0.8, py)
            y = py
            for k in range(n):
                w = base * (1 - 0.45 * k / max(n - 1, 1))
                hh = 2.8 if k == 0 else 1.9
                H.walls(b, -w / 2, -w / 2, w / 2, w / 2, y, y + hh, "plaster_white" if k == 0 else "lacquer_red", 1.0)
                _posts(b, w / 2, w / 2, y, y + hh, 1.8, "lacquer_red", 0.13)
                if k == 0:
                    b.merge(box(1.4, 2.2, 0.1, "lattice", center=(0.0, y + 1.1, w / 2 + 0.02)))
                else:
                    b.merge(box(w + 0.6, 0.12, w + 0.6, "cypress_wood", center=(0.0, y + 0.06, 0.0)))   # a balcony
                _bracket_band(b, w / 2, w / 2, y + hh - 0.35)
                curved_roof(b, w / 2, w / 2, y + hh, w * 0.22, tile, 1.0 + 0.1 * w, 0.5, ridge=False)
                y += hh + w * 0.18
            for k in range(5):                                            # the stacked bronze rings of the finial
                b.merge(cylinder(0.32 - 0.04 * k, 0.32 - 0.04 * k, 0.12, "cast_bronze", 10, "y",
                                 (0.0, y + 0.2 + 0.32 * k, 0.0)))
            b.merge(cylinder(0.06, 0.06, 2.0, "cast_bronze", 6, "y", (0.0, y + 1.0, 0.0)))
            b.merge(sphere(0.2, "gold_leaf", 3, 8, (0.0, y + 2.1, 0.0)))
            asm.add_socket(m, "door", (0.0, py, base / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(tiers=n, floor=py)
        elif variant == "hall":
            w, d, py = rng.uniform(12.0, 16.0), rng.uniform(8.0, 10.0), 1.2
            _plinth(b, w / 2 + 1.0, d / 2 + 1.0, py, 4.0)
            wh = 4.2
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2 - 1.5, py, py + wh, "plaster_white", 1.0, sides="blr")
            nx = max(3, int(w / 2.6))
            for i in range(nx):                                           # a front of paper screens between red posts
                x0 = -w / 2 + w * i / nx
                b.merge(box(w / nx - 0.3, wh - 0.6, 0.1, "paper_screen" if i != nx // 2 else "lattice",
                            center=(x0 + w / nx / 2, py + (wh - 0.6) / 2, d / 2 - 1.5)))
            b.merge(box(w, 0.6, 0.12, "painted_beam", center=(0.0, py + wh - 0.3, d / 2 - 1.5)))
            _posts(b, w / 2, d / 2, py, py + wh, 2.6, "lacquer_red", 0.2)
            _bracket_band(b, w / 2, d / 2, py + wh)
            curved_roof(b, w / 2, d / 2, py + wh + 0.35, d * 0.42, tile, 1.6, 0.6)
            asm.add_socket(m, "door", (0.0, py, d / 2 - 1.3), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = py
        elif variant == "gate":
            w, d, hh = 5.0, 2.4, 4.4
            b.merge(box(w + 1.6, 0.3, d + 0.6, "stone_base", center=(0.0, 0.15, 0.0)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(cylinder(0.24, 0.22, hh, "lacquer_red", 10, "y", (sx * w / 2, 0.3 + hh / 2, sz * d / 3)))
                    b.merge(cylinder(0.36, 0.36, 0.3, "stone_base", 10, "y", (sx * w / 2, 0.45, sz * d / 3)))
            for sz in (-1, 1):
                b.merge(box(w + 1.2, 0.35, 0.3, "lacquer_red", center=(0.0, 0.3 + hh - 0.9, sz * d / 3)))
            _bracket_band(b, w / 2 + 0.2, d / 3 + 0.2, 0.3 + hh - 0.4, 0.4)
            curved_roof(b, w / 2 + 0.2, d / 2, 0.3 + hh, 1.4, tile, 1.0, 0.45)
            for sx in (-1, 1):                                            # the doors stand open
                b.merge(box(0.12, hh - 1.4, w / 2 - 0.3, "lacquer_red",
                            center=(sx * (w / 2 - 0.3), 0.3 + (hh - 1.4) / 2, d / 3 + (w / 2 - 0.3) / 2)))
            asm.add_socket(m, "gate", (0.0, 0.3, d / 2), (0.0, 0.0, 1.0), part="body", kind="door")
            for sx in (-1, 1):
                asm.box_collider(m, "body", (sx * w / 2 - 0.35, 0.0, -d / 2), (sx * w / 2 + 0.35, hh, d / 2))
            m.meta["opening"] = [w - 0.5, hh - 1.4]
        elif variant == "tea_house":
            w, d, py = 4.0, 3.4, 0.6
            for sx in (-1, 1):
                for sz in (-1, 0, 1):
                    b.merge(cylinder(0.1, 0.1, py, "fieldstone", 6, "y", (sx * w / 2, py / 2, sz * d / 2)))
            b.merge(box(w + 1.6, 0.14, d + 1.2, "cypress_wood", center=(0.0, py, 0.3)))      # a veranda all round
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, py + 0.07, py + 2.3, "paper_screen", 1.0)
            _posts(b, w / 2, d / 2, py, py + 2.3, 2.0, "cypress_wood", 0.09)
            curved_roof(b, w / 2, d / 2, py + 2.3, 1.6, rng.pick(["tile_grey", "thatch"]), 1.1, 0.25,
                        under="cypress_wood")
            b.merge(box(0.9, 0.12, 0.5, "stepping_stone", center=(0.0, 0.06, d / 2 + 1.5)))
            asm.add_socket(m, "door", (0.0, py, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = py + 0.07
        elif variant == "house":
            w, d, py = rng.uniform(6.0, 8.0), rng.uniform(4.5, 5.5), 0.4
            b.merge(box(w + 0.4, py, d + 0.4, "fieldstone", center=(0.0, py / 2, 0.0)))
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, py, py + 2.6, "plaster_white", 1.0)
            _posts(b, w / 2, d / 2, py, py + 2.6, 1.6, "dark_wood", 0.1)
            for sx in (-1, 1):
                b.merge(box(1.2, 1.0, 0.08, "lattice", center=(sx * w / 4, py + 1.5, d / 2 + 0.02)))
            b.merge(box(1.1, 2.0, 0.08, "dark_wood", center=(0.0, py + 1.0, d / 2 + 0.02)))
            curved_roof(b, w / 2, d / 2, py + 2.6, 1.9, "tile_grey", 0.8, 0.25, under="dark_wood")
            asm.add_socket(m, "door", (0.0, py, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = py
        elif variant == "bell_tower":
            w, hh = 3.6, 3.4
            b.merge(box(w + 1.0, 1.6, w + 1.0, "stone_base", center=(0.0, 0.8, 0.0), top=(0.9, 0.9)))
            y0 = 1.6
            _posts(b, w / 2, w / 2, y0, y0 + hh, w, "lacquer_red", 0.18)
            b.merge(box(w + 0.4, 0.3, 0.3, "lacquer_red", center=(0.0, y0 + hh - 0.5, 0.0)))   # the beam it hangs from
            _bracket_band(b, w / 2, w / 2, y0 + hh, 0.3)
            curved_roof(b, w / 2, w / 2, y0 + hh + 0.3, 1.6, tile, 1.0, 0.5)
            bell = Mesh()
            bell.merge(cylinder(0.55, 0.42, 1.3, "cast_bronze", 14, "y", (0.0, -1.0, 0.0)))
            bell.merge(sphere(0.42, "cast_bronze", 3, 14, (0.0, -0.35, 0.0), hemisphere=True))
            bell.merge(cylinder(0.08, 0.08, 0.3, "iron", 6, "y", (0.0, -0.05, 0.0)))
            for k in range(3):                                            # raised bands round the bell
                bell.merge(cylinder(0.53 - 0.03 * k, 0.53 - 0.03 * k, 0.06, "cast_bronze", 14, "y",
                                    (0.0, -1.5 + 0.45 * k, 0.0)))
            m.add("bell", bell, offset=(0.0, y0 + hh - 0.65, 0.0), parent="body")
            H.joint(m, "bell", "x", -0.25, 0.25)
            log = N.limb([(-1.6, 0.0, 0.0), (-0.65, 0.0, 0.0)], [0.12, 0.12], "logs", 6)
            m.add("striker", log, offset=(0.0, y0 + hh - 1.6, 0.0), parent="body")
            asm.add_socket(m, "door", (0.0, y0, w / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = y0
        elif variant == "pavilion":
            sides = rng.pick([4, 6, 8])
            R = rng.uniform(2.2, 3.0)
            b.merge(cylinder(R + 0.6, R + 0.6, 0.5, "stone_base", sides, "y", (0.0, 0.25, 0.0)))
            for k in range(sides):
                a = TAU * (k + 0.5) / sides
                b.merge(cylinder(0.13, 0.13, 2.8, "lacquer_red", 8, "y", (math.cos(a) * R, 1.9, math.sin(a) * R)))
                if k != sides // 4:                                       # a bench rail between the posts, open at the front
                    a2 = TAU * (k + 1.5) / sides
                    p, q = (math.cos(a) * R, 0.9, math.sin(a) * R), (math.cos(a2) * R, 0.9, math.sin(a2) * R)
                    b.merge(N.limb([p, q], [0.06, 0.06], "lacquer_red", 5))
            rr = R / math.cos(math.pi / sides)
            roof = Mesh()
            curved_roof(roof, rr * 0.75, rr * 0.75, 3.3, 1.8, tile, 0.9, 0.5)
            b.merge(roof.transformed(rot_y(math.pi / sides) if sides != 4 else rot_y(0.0)))
            b.merge(_ring_beam(R, 3.15, sides))
            asm.add_socket(m, "door", (0.0, 0.5, R + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(floor=0.5, sides=sides)
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant != "gate":
        _solid(m, top=m.meta.get("floor", 0.0) + 3.0)
    return m


def _ring_beam(R, y, sides):
    """A ring beam on top of a pavilion's posts."""
    m = Mesh()
    for k in range(sides):
        a, a2 = TAU * (k + 0.5) / sides, TAU * (k + 1.5) / sides
        m.merge(N.limb([(math.cos(a) * R, y, math.sin(a) * R), (math.cos(a2) * R, y, math.sin(a2) * R)],
                       [0.12, 0.12], "painted_beam", 5))
    return m


def building_clips(variant, seed):
    if variant == "bell_tower":
        return asm.joint_clips(lambda: building(variant, seed), 10, 6, "ring")
    return H.idle(lambda: building(variant, seed))


# --------------------------------------------------------------------------- bridges and walls

STRUCTURES = ["moon_bridge", "zigzag_bridge", "wall", "stepping_stones"]


def structure(variant="moon_bridge", seed=0, length=0.0):
    """Bridges and walls along +x from x = 0, `length` metres (0: from the
    variant). Bridges are walkable with a deck at meta["deck"] (the moon
    bridge's crown is meta["crown"])."""
    rng = _rng("structure", variant, seed)
    m = _model(f"eastern_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "moon_bridge":
            L = length or 8.0
            rise = L * 0.32
            n = 14
            w = 1.8
            pts = []
            for i in range(n + 1):
                t = i / n
                pts.append((L * t, 0.15 + rise * math.sin(math.pi * t)))
            for i in range(n):                                            # the arched deck, a slab per step
                (x0, y0), (x1, y1) = pts[i], pts[i + 1]
                seg = Mesh()
                seg.poly([(x0, y0, -w / 2), (x1, y1, -w / 2), (x1, y1, w / 2), (x0, y0, w / 2)], "cypress_wood",
                         outward=((x0 + x1) / 2, (y0 + y1) / 2 - 1, 0.0))
                seg.poly([(x0, y0 - 0.25, -w / 2), (x1, y1 - 0.25, -w / 2), (x1, y1 - 0.25, w / 2),
                          (x0, y0 - 0.25, w / 2)], "lacquer_red", outward=((x0 + x1) / 2, (y0 + y1) / 2 + 1, 0.0))
                for s in (-1, 1):
                    seg.poly([(x0, y0 - 0.25, s * w / 2), (x1, y1 - 0.25, s * w / 2), (x1, y1, s * w / 2),
                              (x0, y0, s * w / 2)], "lacquer_red", outward=((x0 + x1) / 2, (y0 + y1) / 2, 0.0))
                b.merge(seg)
            for s in (-1, 1):                                             # red railings following the arch
                rail = [(x, y + 0.9, s * (w / 2 - 0.05)) for x, y in pts]
                b.merge(N.limb(rail, [0.05] * len(rail), "lacquer_red", 5))
                for x, y in pts[::2]:
                    b.merge(cylinder(0.06, 0.06, 0.9, "lacquer_red", 6, "y", (x, y + 0.45, s * (w / 2 - 0.05))))
            asm.add_socket(m, "end_a", (0.0, 0.15, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, 0.15, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            m.meta.update(length=L, deck=0.15, crown=round(0.15 + rise, 3), walkable=True)
        elif variant == "zigzag_bridge":
            L = length or 10.0
            n = max(2, int(round(L / 2.5)))
            y = 0.45
            pts = [(L * i / n, (0.9 if i % 2 else -0.9) if 0 < i < n else 0.0) for i in range(n + 1)]
            for (x0, z0), (x1, z1) in zip(pts, pts[1:]):                 # planked runs turning at every post
                ln = math.hypot(x1 - x0, z1 - z0)
                ang = -math.atan2(z1 - z0, x1 - x0)
                run = Mesh()
                run.merge(box(ln + 0.6, 0.1, 1.2, "cypress_wood", center=(0.0, y, 0.0)))
                for sz in (-0.6, 0.6):
                    run.merge(box(ln + 0.5, 0.06, 0.06, "lacquer_red", center=(0.0, y + 0.7, sz)))
                b.merge(run.transformed(translate((x0 + x1) / 2, 0.0, (z0 + z1) / 2), rot_y(ang)))
            for x, z in pts:
                for sz in (-0.55, 0.55):
                    b.merge(cylinder(0.07, 0.07, y + 0.7, "dark_wood", 6, "y", (x, (y + 0.7) / 2, z + sz)))
            asm.add_socket(m, "end_a", (0.0, y, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, y, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            m.meta.update(length=L, deck=y + 0.05, walkable=True)
        elif variant == "wall":
            L = length or 10.0
            hh = 2.4
            b.merge(box(L, 0.5, 0.8, "stone_base", center=(L / 2, 0.25, 0.0)))
            b.merge(box(L, hh - 0.5, 0.5, "plaster_white", center=(L / 2, 0.5 + (hh - 0.5) / 2, 0.0)))
            cap = Mesh()
            curved_roof(cap, L / 2, 0.25, hh, 0.45, "tile_grey", 0.35, 0.0, under="dark_wood", ridge=True, rows=3,
                        segs=max(4, int(L)))
            b.merge(cap.transformed(translate(L / 2, 0.0, 0.0)))
            asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            asm.box_collider(m, "body", (0.0, 0.0, -0.4), (L, hh + 0.4, 0.4))
            m.meta["length"] = L
        elif variant == "stepping_stones":
            L = length or 6.0
            n = max(2, int(round(L / 0.75)))
            for i in range(n):
                x = L * (i + 0.5) / n
                z = 0.25 * math.sin(i * 1.3) + rng.uniform(-0.1, 0.1)
                s = N.rock(rng, rng.uniform(0.3, 0.38), "stepping_stone", 0.35, 0.08, 0.0, 3, 7, (x, z))
                b.merge(s)
            asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            m.meta.update(length=L, walkable=True)
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


# --------------------------------------------------------------------------- garden things

PROPS = ["stone_lantern", "paper_lantern", "incense_burner", "dwarf_pine", "scholar_rock", "water_basin", "drum",
         "hand_cart"]


def prop(variant="stone_lantern", seed=0):
    """Garden and temple things. Lanterns have a "light" socket; the water
    basin's bamboo tipper rocks in "tip"."""
    rng = _rng("prop", variant, seed)
    m = _model(f"eastern_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "stone_lantern":
            hh = rng.uniform(1.4, 2.0)
            b.merge(cylinder(0.4, 0.45, 0.2, "granite", 6, "y", (0.0, 0.1, 0.0)))
            b.merge(cylinder(0.12, 0.14, hh * 0.45, "granite", 8, "y", (0.0, 0.2 + hh * 0.225, 0.0)))
            y = 0.2 + hh * 0.45
            b.merge(cylinder(0.3, 0.32, 0.12, "granite", 6, "y", (0.0, y + 0.06, 0.0)))
            b.merge(box(0.42, 0.36, 0.42, "granite", center=(0.0, y + 0.3, 0.0)))
            for a in (0.0, math.pi / 2):                                  # the light box's windows
                win = box(0.2, 0.18, 0.44, "glow", center=(0.0, y + 0.3, 0.0))
                b.merge(win.transformed(rot_y(a)))
            b.merge(N.cone(0.48, 0.35, y + 0.55, "granite", 6, droop=0.08))
            b.merge(sphere(0.07, "granite", 2, 6, (0.0, y + 0.95, 0.0)))
            asm.add_socket(m, "light", (0.0, y + 0.3, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "paper_lantern":
            b.merge(N.limb([(0.0, -0.05, 0.0), (0.0, 2.4, 0.0), (0.5, 2.5, 0.0)], [0.05, 0.04, 0.03], "dark_wood", 5))
            lamp = sphere(0.3, "lantern_paper", 4, 12, (0.5, 1.95, 0.0), (1.0, 1.35, 1.0))
            b.merge(lamp)
            for y in (1.53, 2.37):
                b.merge(cylinder(0.14, 0.14, 0.06, "lacquer_black", 10, "y", (0.5, y, 0.0)))
            b.merge(cylinder(0.01, 0.01, 0.15, "rope", 3, "y", (0.5, 2.45, 0.0)))
            asm.add_socket(m, "light", (0.5, 1.95, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "incense_burner":
            b.merge(sphere(0.55, "cast_bronze", 4, 12, (0.0, 0.85, 0.0), (1.0, 0.7, 1.0)))
            for k in range(3):                                            # three legs
                a = TAU * k / 3
                b.merge(N.limb([(math.cos(a) * 0.35, 0.7, math.sin(a) * 0.35),
                                (math.cos(a) * 0.5, 0.0, math.sin(a) * 0.5)], [0.07, 0.05], "cast_bronze", 5))
            for s in (-1, 1):
                b.merge(N.limb([(s * 0.45, 1.05, 0.0), (s * 0.55, 1.3, 0.0), (s * 0.45, 1.45, 0.0)], [0.04] * 3,
                               "cast_bronze", 5))
            b.merge(cylinder(0.44, 0.44, 0.02, "char", 12, "y", (0.0, 1.2, 0.0)))
            for k in range(5):
                a = TAU * k / 5
                c = (math.cos(a) * 0.15, 1.2, math.sin(a) * 0.15)
                b.merge(N.limb([c, (c[0], 1.55, c[2])], [0.008, 0.008], "paint_red", 3))
                b.merge(sphere(0.02, "glow", 2, 4, (c[0], 1.55, c[2])))
        elif variant == "dwarf_pine":
            b.merge(box(0.9, 0.25, 0.6, "lacquer_black", center=(0.0, 0.125, 0.0), top=(1.1, 1.1)))
            b.merge(box(0.85, 0.02, 0.55, "moss_garden", center=(0.0, 0.26, 0.0)))
            pts = [(0.0, 0.25, 0.0), (0.15, 0.45, 0.05), (-0.1, 0.65, 0.0), (0.2, 0.85, -0.05)]
            b.merge(N.limb(pts, [0.06, 0.05, 0.04, 0.03], "bark_dark", 5))
            crown = Mesh()
            for c, r in (((0.3, 0.55, 0.05), 0.18), ((-0.2, 0.72, 0.0), 0.16), ((0.22, 0.92, -0.05), 0.2)):
                crown.merge(sphere(r, "cloud_pine", 2, 8, c, (1.3, 0.45, 1.1)))
            b.merge(crown)
        elif variant == "scholar_rock":
            b.merge(box(0.7, 0.18, 0.5, "dark_wood", center=(0.0, 0.09, 0.0)))
            for k in range(4):                                            # tall, holed and weathered
                c = (rng.uniform(-0.1, 0.1), 0.35 + 0.28 * k, rng.uniform(-0.08, 0.08))
                b.merge(N.blob(c, 0.2 - 0.02 * k, "stone", rng, (1.0, 1.4, 0.8), 0.35, 3, 7))
        elif variant == "water_basin":
            b.merge(N.rock(rng, 0.55, "granite", 0.65, 0.12, 0.0, 4, 9))
            b.merge(cylinder(0.32, 0.32, 0.03, "pond_water", 12, "y", (0.0, 0.55, 0.0)))
            b.merge(N.limb([(-0.9, -0.05, -0.2), (-0.9, 0.9, -0.2)], [0.04, 0.04], "bamboo", 6))
            b.merge(N.limb([(-0.9, 0.8, -0.2), (-0.4, 0.75, -0.1)], [0.03, 0.03], "bamboo", 6))   # the spout
            for s in (-1, 1):
                b.merge(N.limb([(0.9, -0.05, s * 0.18), (0.9, 0.5, s * 0.18)], [0.035, 0.035], "bamboo", 5))
            tipper = N.limb([(-0.55, 0.0, 0.0), (0.45, 0.0, 0.0)], [0.06, 0.06], "bamboo", 7)
            m.add("tipper", tipper, offset=(0.9, 0.42, 0.0), parent="body")
            H.joint(m, "tipper", "z", -0.4, 0.3)
            b.merge(N.rock(rng, 0.16, "stepping_stone", 0.6, 0.1, 0.0, 3, 6, (0.4, 0.0)))   # where it strikes
            m.meta["water"] = True
        elif variant == "drum":
            for sx in (-1, 1):
                b.merge(N.limb([(sx * 0.55, -0.05, 0.0), (sx * 0.55, 1.5, 0.0)], [0.05, 0.05], "lacquer_black", 5))
            drum = cylinder(0.5, 0.5, 0.6, "lacquer_red", 14, "z", (0.0, 1.0, 0.0), cap_mats=("hide", "hide"))
            b.merge(drum)
            b.merge(sphere(0.52, "lacquer_red", 3, 14, (0.0, 1.0, 0.0), (1.0, 1.0, 0.62)))
            for s in (-1, 1):
                b.merge(cylinder(0.51, 0.51, 0.04, "gold_leaf", 14, "z", (0.0, 1.0, s * 0.3)))
            b.merge(cylinder(0.02, 0.02, 0.5, "dark_wood", 4, "x", (0.0, 1.55, 0.3)))
        elif variant == "hand_cart":
            b.merge(box(1.2, 0.08, 0.8, "planks", center=(0.0, 0.6, 0.0)))
            for s in (-1, 1):
                b.merge(box(1.2, 0.25, 0.05, "planks", center=(0.0, 0.75, s * 0.4)))
                b.merge(cylinder(0.45, 0.45, 0.06, "dark_wood", 12, "z", (0.0, 0.45, s * 0.48)))
                b.merge(N.limb([(0.6, 0.62, s * 0.3), (1.7, 0.4, s * 0.25)], [0.035, 0.03], "dark_wood", 5))
            for k in range(3):
                b.merge(sphere(0.18, "sacks", 3, 7, (-0.35 + 0.35 * k, 0.78, 0.0), (1.2, 0.8, 1.0)))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant in ("stone_lantern", "incense_burner", "water_basin", "drum", "hand_cart"):
        _solid(m)
    return m


def prop_clips(variant, seed):
    if variant == "water_basin":
        return asm.joint_clips(lambda: prop(variant, seed), 12, 4, "tip")
    return H.idle(lambda: prop(variant, seed))


# --------------------------------------------------------------------------- trees and plants

TREES = ["cherry", "maple", "garden_pine", "willow", "bamboo"]


def tree(variant="cherry", seed=0, height=0.0):
    """Cherry in blossom, a red or gold maple, a cloud-pruned pine, a
    weeping willow and a clump of bamboo. height 0 picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = _model(f"eastern_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    h = height or {"cherry": 6.0, "maple": 7.0, "garden_pine": 4.5, "willow": 8.0, "bamboo": 9.0}[variant] * \
        rng.uniform(0.85, 1.15)
    with uv_density(1.0):
        if variant in ("cherry", "maple"):
            r = h * 0.035
            t, top = N.trunk(h * 0.45, r, r * 0.7, rng, "cherry_bark" if variant == "cherry" else "bark", 0.15, 3, 7)
            b.merge(t)
            leaf = "blossom" if variant == "cherry" else rng.pick(["maple_red", "maple_red", "maple_gold"])
            for k in range(rng.randrange(4, 6)):                          # limbs spreading out and up
                a = TAU * k / 5 + rng.uniform(-0.3, 0.3)
                L = h * rng.uniform(0.3, 0.42)
                end = (top[0] + math.cos(a) * L, top[1] + h * rng.uniform(0.15, 0.3), top[2] + math.sin(a) * L)
                crown.merge(N.limb([top, end], [r * 0.6, r * 0.25], "cherry_bark" if variant == "cherry" else "bark", 5))
                crown.merge(N.blob(end, h * 0.16, leaf, rng, (1.4, 0.8, 1.4), 0.3, 3, 8))
            crown.merge(N.blob((top[0], top[1] + h * 0.3, top[2]), h * 0.2, leaf, rng, (1.4, 0.8, 1.4), 0.3, 3, 8))
            m.meta["leaf"] = leaf
            pivot = top
        elif variant == "garden_pine":
            r = h * 0.05
            pts = [(0.0, -0.05, 0.0)]
            for i in range(1, 5):                                         # a leaning, twisting trunk
                pts.append((math.sin(i * 1.3) * h * 0.12 + i * h * 0.06, h * i / 4.5, math.cos(i * 0.9) * h * 0.05))
            b.merge(N.limb(pts, [r, r * 0.85, r * 0.7, r * 0.55, r * 0.4], "bark_dark", 7))
            for i, p in enumerate(pts[1:]):                               # flat pads of needles on each limb
                a = rng.uniform(0, TAU)
                L = h * (0.35 - 0.05 * i)
                end = (p[0] + math.cos(a) * L, p[1] + 0.2, p[2] + math.sin(a) * L)
                crown.merge(N.limb([p, end], [r * 0.4, r * 0.2], "bark_dark", 5))
                crown.merge(sphere(h * (0.17 - 0.02 * i), "cloud_pine", 2, 9, end, (1.4, 0.4, 1.2)))
            crown.merge(sphere(h * 0.12, "cloud_pine", 2, 9, (pts[-1][0], pts[-1][1] + 0.2, pts[-1][2]), (1.3, 0.5, 1.2)))
            pivot = pts[2]
        elif variant == "willow":
            r = h * 0.04
            t, top = N.trunk(h * 0.5, r, r * 0.7, rng, "bark_dark", 0.12, 3, 7)
            b.merge(t)
            crown.merge(N.blob((top[0], top[1] + h * 0.2, top[2]), h * 0.25, "willow", rng, (1.3, 0.7, 1.3), 0.25, 3, 8))
            for k in range(22):                                           # long hanging strands
                a = TAU * k / 22 + rng.uniform(-0.1, 0.1)
                d = h * rng.uniform(0.22, 0.33)
                p = (top[0] + math.cos(a) * d, top[1] + h * 0.25, top[2] + math.sin(a) * d)
                q = (p[0] * 1.05, rng.uniform(0.5, h * 0.25), p[2] * 1.05)
                N.strip([p, ((p[0] + q[0]) / 2 * 1.02, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2 * 1.02), q],
                        [0.35, 0.3, 0.1], "willow", side=(-math.sin(a), 0.0, math.cos(a)), m=crown)
            pivot = top
        elif variant == "bamboo":
            r = 0.06
            stems = rng.randrange(7, 12)
            tops = []
            for k in range(stems):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.8)
                base = (math.cos(a) * d, -0.05, math.sin(a) * d)
                hh = h * rng.uniform(0.75, 1.0)
                lean = (math.cos(a) * hh * 0.08, math.sin(a) * hh * 0.08)
                top = (base[0] + lean[0], hh, base[2] + lean[1])
                b.merge(N.limb([base, top], [r, r * 0.6], rng.pick(["bamboo", "bamboo", "bamboo_dry"]), 6))
                for j in range(1, 6):                                     # nodes
                    t = j / 6
                    c = (base[0] + lean[0] * t, hh * t, base[2] + lean[1] * t)
                    b.merge(cylinder(r * 1.15, r * 1.15, 0.04, "bamboo_dry", 6, "y", c))
                tops.append(top)
            for top in tops:
                for j in range(4):
                    y = top[1] * (0.55 + 0.12 * j)
                    c = (top[0] * y / top[1], y, top[2] * y / top[1])
                    for k in range(3):
                        a = rng.uniform(0, TAU)
                        N.strip(N.arc(c, a, 0.9, 0.1, 0.35, 3), [0.03, 0.12, 0.1, 0.0], "bamboo_leaf", m=crown)
            pivot = (0.0, h * 0.5, 0.0)
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    N.sway(m, floor(crown), pivot, 0.03)
    meta_size(m)
    rr = {"cherry": h * 0.035, "maple": h * 0.035, "garden_pine": h * 0.05, "willow": h * 0.04, "bamboo": 0.5}[variant]
    m.meta["trunk_radius"] = round(rr, 3)
    asm.box_collider(m, "body", (-rr, 0.0, -rr), (rr, min(h, 3.0), rr))
    return m


def tree_clips(variant, seed):
    return asm.joint_clips(lambda: tree(variant, seed), 8, 4, "sway")


PLANTS = ["lotus", "azalea", "tea", "reeds", "moss_mound"]


def plant(variant="lotus", seed=0):
    """Lotus pads and a flower (they float at y = 0, for pond water at 0),
    an azalea in flower, a clipped tea bush, reeds and a mound of moss."""
    rng = _rng("plant", variant, seed)
    m = _model(f"eastern_{variant}_{seed}", "plant")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "lotus":
            for _ in range(rng.randrange(4, 7)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.2, 1.0)
                c = (math.cos(a) * d, rng.uniform(0.08, 0.11), math.sin(a) * d)
                r = rng.uniform(0.25, 0.45)
                pad = flat_poly(N.oval(r, r, 10, rng, 0.06, (c[0], c[2])), c[1], "lotus_leaf")
                b.merge(pad)
            for _ in range(rng.randrange(1, 3)):
                c = (rng.uniform(-0.5, 0.5), 0.0, rng.uniform(-0.5, 0.5))
                crown.merge(N.limb([c, (c[0], 0.6, c[2])], [0.015, 0.015], "lotus_leaf", 4))
                for k in range(8):
                    a = TAU * k / 8
                    crown.merge(sphere(0.1, "lotus_flower", 2, 6, (c[0] + math.cos(a) * 0.08, 0.68,
                                                                   c[2] + math.sin(a) * 0.08), (0.6, 1.4, 0.6)))
                crown.merge(sphere(0.05, "gold_leaf", 2, 6, (c[0], 0.7, c[2])))
            m.meta["water"] = True
        elif variant == "azalea":
            for _ in range(5):
                c = (rng.uniform(-0.4, 0.4), rng.uniform(0.3, 0.55), rng.uniform(-0.4, 0.4))
                crown.merge(N.blob(c, 0.35, "azalea", rng, (1.3, 0.8, 1.3), 0.25, 3, 8))
        elif variant == "tea":
            for x in (-0.45, 0.0, 0.45):                                  # a clipped, rounded hedge
                crown.merge(sphere(0.45, "tea_bush", 3, 9, (x, 0.45, 0.0), (1.0, 0.85, 0.9)))
        elif variant == "reeds":
            crown.merge(N.tuft(rng, 18, 1.3, 0.3, "reeds", 0.04, 0.25))
        elif variant == "moss_mound":
            b.merge(sphere(0.6, "moss_garden", 3, 9, (0.0, 0.0, 0.0), (1.3, 0.45, 1.0), hemisphere=True))
            if rng.uniform(0, 1) > 0.4:
                b.merge(N.rock(rng, 0.25, "stone", 0.7, 0.15, 0.05, 3, 6, (0.3, 0.1)))
        else:
            raise ValueError(variant)
    if variant != "lotus":
        m.parts["body"].mesh = floor(b) if b.tris else b
    N.sway(m, floor(crown) if variant != "lotus" else crown, (0.0, 0.0, 0.0), 0.04)
    meta_size(m)
    return m


def plant_clips(variant, seed):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- animals

ANIMALS = {
    "deer": ("quad", dict(length=1.2, shoulder=0.85, chest=(0.2, 0.25), hips=(0.18, 0.22), tuck=0.18, neck=0.4,
                          neck_r=0.08, neck_angle=0.8, head=0.28, head_r=0.08, snout=0.12, snout_r=0.045, leg_r=0.04,
                          paw=0.05, stance="straight", ears="pointy", ear=0.1, tail="thin", tail_len=0.1,
                          tail_r=0.035, tail_lift=0.5, horns="antlers", horn=0.5, fangs=False, hooves=True,
                          coat="coat_deer", belly="fur_cream", feet="paint_black", eyes="paint_black",
                          horn_mat="horn"),
             ["coat_deer"], ("snort", "snort", "snort", "snort"), (1.3, 10.0), (3, 7)),
    "macaque": ("quad", dict(length=0.55, shoulder=0.4, chest=(0.13, 0.14), hips=(0.12, 0.13), tuck=0.05, neck=0.1,
                             neck_r=0.07, neck_angle=0.6, head=0.16, head_r=0.09, snout=0.04, snout_r=0.05,
                             leg_r=0.04, paw=0.05, stance="straight", ears="small", ear=0.03, tail="thin",
                             tail_len=0.1, tail_r=0.03, tail_lift=0.3, coat="coat_macaque", belly="fur_grey",
                             eyes="paint_black", feet="face_pink"),
                ["coat_macaque"], ("screech", "screech", "screech", "screech"), (1.0, 5.0), (4, 9)),
    "red_panda": ("quad", dict(length=0.6, shoulder=0.3, chest=(0.12, 0.13), hips=(0.12, 0.13), tuck=0.0, neck=0.1,
                               neck_r=0.08, neck_angle=0.4, head=0.15, head_r=0.09, snout=0.05, snout_r=0.04,
                               leg_r=0.04, paw=0.05, stance="straight", ears="round", ear=0.05, tail="bushy",
                               tail_len=0.45, tail_r=0.07, tail_lift=-0.1, coat="coat_red_panda",
                               belly="fur_dark", feet="fur_dark", eyes="paint_black"),
                  ["coat_red_panda"], ("squeak", "hiss", "squeak", "squeak"), (0.7, 3.5), (1, 2)),
    "crane": ("flyer", dict(body=(0.16, 0.14, 0.4), head=0.07, span=2.2, chord=0.45, hover=6.0, wing="bird",
                            ears=0.0, beak=0.16, tail=0.18, fangs=False, coat="feather_crane",
                            wing_mat="feather_crane", eyes="paint_black", beak_mat="dark_wood",
                            feet="paint_black"),
              ["feather_crane"], ("honk", "honk", "honk", "honk"), (0.0, 0.0), (2, 4)),
}


def animal(variant="deer", seed=0):
    """Garden and mountain-forest animals on procibattle.beast rigs (in the "pagoda" atlas)."""
    m = beast_animal(ANIMALS, LAYOUT, "eastern", variant, seed, _rng("animal", variant, seed))
    if variant == "macaque":                                            # a bare pink face
        head = m.parts["head"].mesh
        lo, hi = head.bounds()
        head.merge(sphere(0.07, "face_pink", 3, 8, ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2] - 0.02),
                          (1.0, 1.0, 0.5)))
    if variant == "crane":                                              # a red cap on the crown
        head = m.parts["head"].mesh
        lo, hi = head.bounds()
        head.merge(sphere(0.035, "paint_red", 2, 6, ((lo[0] + hi[0]) / 2, hi[1], (lo[2] + hi[2]) / 2)))
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["raked_gravel", "moss", "paving", "path", "grass", "pond", "rice_paddy", "petals", "tatami"]


def ground(variant="raked_gravel", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. pond and rice_paddy are
    water (meta["water"]); the pond's surface is a little below the rim."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"raked_gravel": "raked_gravel", "moss": "moss_garden", "paving": "flagstone", "path": "pebbles",
           "grass": "grass", "pond": "pond_water", "rice_paddy": "rice_paddy", "petals": "fallen_petals",
           "tatami": "tatami"}[variant]
    water = variant in ("pond", "rice_paddy")
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 2.0)
        if variant == "pond":
            for _ in range(rng.randrange(2, 4)):                          # a koi or two under the surface
                c = (rng.uniform(-3, 3), rng.uniform(-3, 3))
                fish = sphere(0.12, "koi_skin", 2, 7, (0.0, 0.0, 0.0), (0.5, 0.35, 1.6))
                m.merge(fish.transformed(translate(c[0], 0.0, c[1]), rot_y(rng.uniform(0, TAU))))
        if variant == "grass":
            for _ in range(rng.randrange(3, 6)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 6, 0.3, 0.15, "leaves", 0.03, 0.45, c=c), translate(0.0, 0.05, 0.0))
    return H.one(f"eastern_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0], water=water)


PATCHES = ["temple", "garden", "village", "bamboo_grove", "cherry_park"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="temple", seed=0, size=48.0, density=1.0):
    """A square of the setting, size metres a side (8 m steps). temple: a
    pagoda and a hall behind a gate, lanterns and a bell tower; garden: a pond
    with a moon bridge, lotus, stones, lanterns, pines and maples; village:
    houses among rice paddies and tea; bamboo_grove: dense bamboo with a
    path, deer and red pandas; cherry_park: cherry trees in bloom round a
    pavilion. Patches under 40 m leave out the biggest pieces."""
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
                put(_kit("eastern/animal", v, seed + k), x, z, rng.uniform(0, TAU))

    trees = L("eastern/tree", {"maple": 1, "garden_pine": 1, "cherry": 0.6}, 9.0, 0.5 * dens, 0.3, 2.0, 5, inset=2.0)
    shrubs = L("eastern/plant", {"azalea": 1, "moss_mound": 1.5}, 3.5, 0.4 * dens, 0.3, 0.6, 4)
    if variant == "temple":
        put(_kit("eastern/building", "gate", seed), 0.0, half - 3.0, 0.0, 4.0)
        if big:
            put(_kit("eastern/building", "hall", seed), 0.0, -half / 2.5, 0.0, 9.0)
            put(_kit("eastern/building", "pagoda", seed, tiers=5), -half / 2, half / 8, 0.0, 5.5)
            put(_kit("eastern/building", "bell_tower", seed), half / 2, half / 6, 0.0, 3.5)
        else:
            put(_kit("eastern/building", "pagoda", seed, tiers=3), 0.0, -half / 4, 0.0, 5.0)
        for k, x in enumerate((-2.5, 2.5)):
            put(_kit("eastern/prop", "stone_lantern", seed + k), x, half / 4, 0.0, 0.6)
        put(_kit("eastern/prop", "incense_burner", seed), 0.0, 0.0 if big else half / 6, 0.0, 1.0)
        paths.append(([(0.0, half), (0.0, -half / 3)], 3.0))
        layers = [trees, shrubs]
        tiles = lambda i, j, x, z: ("eastern/ground", "paving" if abs(x) < 4 else  # noqa: E731
                                    "raked_gravel" if max(abs(x), abs(z)) < half - 8 else "moss")
    elif variant == "garden":
        R = min(9.0, half * 0.45)
        if big:
            put(_kit("eastern/structure", "moon_bridge", seed, length=R * 1.1), -R * 0.55, 0.0, 0.0, 0.0)
            put(_kit("eastern/building", "tea_house", seed), half / 2, -half / 2, -0.6, 3.5)
        else:
            put(_kit("eastern/structure", "zigzag_bridge", seed, length=R * 1.4), -R * 0.7, 0.0, 0.0, 0.0)
        for k in range(rng.randrange(3, 6)):
            a = rng.uniform(0, TAU)
            put(_kit("eastern/plant", "lotus", seed + k), math.cos(a) * R * 0.5, math.sin(a) * R * 0.35, 0.0)
        for k, (x, z) in enumerate(((R + 2.0, R * 0.5), (-R - 1.5, -R * 0.4))):
            put(_kit("eastern/prop", "stone_lantern", seed + k), x, z, 0.0, 0.6)
        put(_kit("eastern/prop", "water_basin", seed), -half / 2, half / 2, 0.4, 1.2)
        put(_kit("eastern/prop", "scholar_rock", seed), R + 2.5, -R * 0.4, 0.0, 0.6)
        keep.append((0.0, 0.0, R + 0.6))
        group("crane", 2, (R * 0.3, R * 0.2), 1.5)
        layers = [trees, shrubs]

        def tiles(i, j, x, z):
            inside = (x / R) ** 2 + (z / (R * 0.7)) ** 2
            return ("eastern/ground", "pond" if inside < 0.8 else "raked_gravel" if inside < 2.2 else "moss")
    elif variant == "village":
        n = 3 if big else 2
        for k in range(n):
            x = -half + 6.0 + k * 9.0
            put(_kit("eastern/building", "house", seed + k), x, -half + 6.0, rng.uniform(-0.2, 0.2), 5.0)
        put(_kit("eastern/prop", "hand_cart", seed), -half + 4.0, -half + 12.0, 0.8, 1.2)
        keep.append((0.0, -half + 6.0, 6.0))
        paths.append(([(-half, -half + 11.0), (half, -half + 11.0)], 2.0))
        zp = -half + 11.0

        def tiles(i, j, x, z):
            if abs(z - zp) < 2.5:
                return ("eastern/ground", "path")
            return ("eastern/ground", "grass" if z < zp or (i + j) % 3 == 0 else "rice_paddy")
        nt = int(size / scatter.TILE)
        k = 0
        for i in range(nt):                                               # rows of tea on the dry fields
            for j in range(nt):
                x, z = -half + scatter.TILE * (i + 0.5), -half + scatter.TILE * (j + 0.5)
                if z > zp + 2.5 and (i + j) % 3 == 0 and rng.uniform(0, 1) < 0.8 * dens + 0.2:
                    for row in (-2.0, 0.0, 2.0):
                        for col in (-2.4, 0.0, 2.4):
                            put(_kit("eastern/plant", "tea", seed + k), x + col, z + row, 0.0)
                            k += 1
                    keep.append((x, z, 5.0))
        layers = [L("eastern/tree", {"willow": 1, "bamboo": 1}, 10.0, 0.3 * dens, 0.3, 2.0, 5, inset=2.0)]
    elif variant == "bamboo_grove":
        paths.append(([(-half, -half / 3), (half, half / 3)], 2.5))
        group("deer", rng.randrange(3, 6), (half / 3, -half / 3), 3.0)
        group("red_panda", 2, (-half / 3, half / 3), 2.0)
        layers = [L("eastern/tree", {"bamboo": 1}, 3.6, 0.6 * dens, 0.3, 1.0, 5, inset=1.0),
                  L("eastern/plant", {"moss_mound": 1}, 3.0, 0.3 * dens, 0.3, 0.6, 4)]
        tiles = lambda i, j, x, z: ("eastern/ground", "path" if abs(z - x / 3) < 4.5 else "moss")  # noqa: E731
    elif variant == "cherry_park":
        put(_kit("eastern/building", "pavilion", seed), 0.0, 0.0, 0.0, 4.5)
        for k in range(2):
            put(_kit("eastern/prop", "paper_lantern", seed + k), -3.5 + 7 * k, 4.0, 0.0, 0.5)
        layers = [L("eastern/tree", {"cherry": 1}, 6.5, 0.8 * dens, 0.2, 2.0, 5, inset=2.0), shrubs]
        tiles = lambda i, j, x, z: ("eastern/ground", "petals" if scatter.noise(x, z, 10.0, seed) > 0.4  # noqa
                                    else "grass")
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"eastern_patch_{variant}_{seed}", LAYOUT, extra)


register("eastern", "building", building, BUILDINGS, ("eastern", "building"), LAYOUT, clips=building_clips,
         doc="a tiered pagoda, a temple hall, a roofed gate, a tea house, a house, a bell tower and a pavilion",
         params={"tiers": Param(0, 0, 9, "the pagoda's storeys (0: from the seed)")})
register("eastern", "structure", structure, STRUCTURES, ("eastern", "prop", "walkable"), LAYOUT,
         doc="a moon bridge, a zigzag bridge, a plastered wall and stepping stones",
         params={"length": Param(0.0, 0.0, 40.0, "length along +x (0: from the variant)")})
register("eastern", "prop", prop, PROPS, ("eastern", "prop"), LAYOUT, clips=prop_clips,
         doc="stone and paper lanterns, an incense burner, a dwarf pine, a scholar's rock, a water basin with a "
             "bamboo tipper, a drum and a hand cart")
register("eastern", "tree", tree, TREES, ("eastern", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="cherry, maple, a cloud-pruned pine, a willow and bamboo",
         params={"height": Param(0.0, 0.0, 20.0, "height in metres (0: from the seed)")})
register("eastern", "plant", plant, PLANTS, ("eastern", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="lotus, azalea, a tea bush, reeds and a moss mound")
register("eastern", "animal", animal, list(ANIMALS), ("eastern", "animal", "creature"), LAYOUT,
         clips=animal_clips, doc="deer, macaque, red panda and crane on beast rigs")
register("eastern", "ground", ground, GROUNDS, ("eastern", "tile"), LAYOUT)
register("eastern", "patch", patch, PATCHES, ("eastern", "scatter"), LAYOUT,
         doc="a temple, a garden, a village, a bamboo grove and a cherry park on 8 m ground tiles",
         params={"size": Param(48.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer plants than usual")})
