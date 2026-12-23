"""City kit: buildings, cars and street furniture (atlas layout "urban").
Standard library only.

Buildings stand on y = 0 with their street front facing +z, on a 4 m module
(footprints are whole multiples of 4 m, so they line up with road tiles and
the RTS map grid). Facade textures repeat per window bay and floor, so every
building shares one window scale. meta: footprint [width, depth] in metres,
floors, height, entrance (a point on the front wall).

Cars face +z with each wheel a separate part (wheel_fl, wheel_fr, wheel_rl,
wheel_rr) pivoting on its axle; the "drive" clip spins them.
"""

import math
import random

from .. import signs
from ..mesh import (Mesh, Model, box, compose, cross, cylinder, extrude, flat_poly, normalize, prism, rot_x,
                    scale, sphere, translate, wall)
from ..props import displace
from . import vehicles as V
from ..registry import register

FLOOR_H = 3.2
MODULE = 4.0


class _R(random.Random):
    def pick(self, seq):
        return seq[self.randrange(len(seq))]


def _model(name, mesh, **meta):
    m = Model(name, {"atlas": "urban", **meta})
    m.add("root", mesh)
    return m


def _tilt_x(angle, pivot):
    """Rotate about the x axis through `pivot`."""
    return compose(translate(*pivot), rot_x(angle), translate(-pivot[0], -pivot[1], -pivot[2]))


def decal(mesh, centre, right, w, h, material, uv=(0.0, 0.0, 1.0, 1.0), up=(0.0, 1.0, 0.0)):
    """A w x h rectangle at `centre` spanning `right` and `up`, facing cross(right, up),
    showing the uv rectangle (u0, v0, u1, v1) of its material's tile (v down)."""
    r, u = normalize(right), normalize(up)
    hw, hh = w / 2, h / 2
    pts = [tuple(centre[i] - r[i] * hw - u[i] * hh for i in range(3)),
           tuple(centre[i] + r[i] * hw - u[i] * hh for i in range(3)),
           tuple(centre[i] + r[i] * hw + u[i] * hh for i in range(3)),
           tuple(centre[i] - r[i] * hw + u[i] * hh for i in range(3))]
    u0, v0, u1, v1 = uv
    uvs = [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
    n = cross(r, u)
    behind = tuple(centre[i] - n[i] for i in range(3))
    return mesh.poly(pts, material, outward=behind, uvs=uvs)


# --------------------------------------------------------------------------- buildings

def _sides(w, d):
    """The four walls of a w x d footprint centred on the origin:
    (a, b, outward normal (x, z), name), with the front at +z."""
    hw, hd = w / 2, d / 2
    return [((-hw, hd), (hw, hd), (0.0, 1.0), "front"), ((hw, hd), (hw, -hd), (1.0, 0.0), "right"),
            ((hw, -hd), (-hw, -hd), (0.0, -1.0), "back"), ((-hw, -hd), (-hw, hd), (-1.0, 0.0), "left")]


def _walls(m, w, d, y0, y1, mat, cell, fit=True, v_origin=None, only=None):
    for a, b, n, name in _sides(w, d):
        if only and name not in only:
            continue
        out = ((a[0] + b[0]) / 2 + n[0], (a[1] + b[1]) / 2 + n[1])
        wall(a, b, y0, y1, mat, cell=cell, outside=out, fit=fit, mesh=m, v_origin=v_origin)


def _bays(a, b, bay):
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    count = max(1, round(length / bay))
    return [(a[0] + (b[0] - a[0]) * (i + 0.5) / count, a[1] + (b[1] - a[1]) * (i + 0.5) / count)
            for i in range(count)], length / count


def _windows(m, w, d, y0, floors, floor_h, bay, mat="window", size=(1.3, 1.6), sill=0.9, only=None, skip=None):
    """Window decals on every bay of every floor (skip(side, bay_index, floor) -> True leaves a gap)."""
    for a, b, n, name in _sides(w, d):
        if only and name not in only:
            continue
        right = (b[0] - a[0], 0.0, b[1] - a[1])
        centres, bw = _bays(a, b, bay)
        for f in range(floors):
            y = y0 + f * floor_h + sill + size[1] / 2
            for i, (x, z) in enumerate(centres):
                if skip and skip(name, i, f):
                    continue
                decal(m, (x + n[0] * 0.03, y, z + n[1] * 0.03), right, min(size[0], bw * 0.8), size[1], mat)


def _parapet(m, w, d, y, mat, h=0.6, t=0.25):
    """A low wall round a flat roof, with a tarred roof inside it."""
    hw, hd = w / 2, d / 2
    _walls(m, w, d, y, y + h, mat, cell=(MODULE, 1.0))
    for a, b, n, _ in _sides(w - 2 * t, d - 2 * t):  # inner faces look inwards
        out = ((a[0] + b[0]) / 2 - n[0], (a[1] + b[1]) / 2 - n[1])
        wall(a, b, y, y + h, mat, cell=(MODULE, 1.0), outside=out, mesh=m)
    for x0, z0, x1, z1 in ((-hw, -hd, hw, -hd + t), (-hw, hd - t, hw, hd), (-hw, -hd + t, -hw + t, hd - t),
                           (hw - t, -hd + t, hw, hd - t)):
        flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], y + h, "concrete", mesh=m)
    flat_poly([(-hw + t, -hd + t), (hw - t, -hd + t), (hw - t, hd - t), (-hw + t, hd - t)], y, "roof_tar",
              cell=MODULE, mesh=m)


ROOFTOP_KINDS = ["ac", "vent", "tank", "hut", "antenna", "dish"]


def rooftop_item(m, kind, x, y, z):
    """One rooftop detail standing at (x, y, z)."""
    if kind == "ac":
        m.merge(box(1.2, 0.9, 0.9, {"default": "metal", "top": "grille"}, center=(x, y + 0.45, z)))
    elif kind == "vent":
        m.merge(cylinder(0.25, 0.25, 0.9, "metal", 8, "y", (x, y + 0.45, z)))
        m.merge(cylinder(0.4, 0.1, 0.25, "metal", 8, "y", (x, y + 1.0, z)))
    elif kind == "tank":  # a wooden water tower
        for sx in (-0.6, 0.6):
            for sz in (-0.6, 0.6):
                m.merge(box(0.15, 2.0, 0.15, "planks", center=(x + sx, y + 1.0, z + sz)))
        m.merge(cylinder(1.0, 1.0, 1.8, "planks", 10, "y", (x, y + 2.9, z), cap_mats=("planks", "roof_metal")))
        m.merge(cylinder(1.05, 0.1, 0.6, "roof_metal", 10, "y", (x, y + 4.1, z)))
    elif kind == "hut":  # the stair hut
        m.merge(box(2.2, 2.4, 2.2, {"default": "concrete", "top": "roof_tar"}, center=(x, y + 1.2, z)))
        m.merge(box(0.9, 2.0, 0.04, "door", center=(x, y + 1.0, z + 1.11)))
    elif kind == "antenna":
        m.merge(cylinder(0.05, 0.02, 4.0, "metal", 6, "y", (x, y + 2.0, z)))
        for h in (2.5, 3.0, 3.5):
            m.merge(box(1.2 - (h - 2.5) * 0.4, 0.03, 0.03, "metal", center=(x, y + h, z)))
    elif kind == "dish":
        m.merge(cylinder(0.06, 0.06, 0.8, "metal", 6, "y", (x, y + 0.4, z)))
        m.merge(cylinder(0.5, 0.08, 0.25, "white_paint", 10, "z", (x, y + 0.95, z + 0.05)))
    else:
        raise ValueError(f"unknown rooftop item {kind!r}")
    return m


def _rooftop(m, rng, w, d, y, kinds=("ac", "ac", "vent", "tank", "hut")):
    """A few rooftop details placed inside the parapet, apart from each other."""
    placed = []
    for _ in range(rng.randint(2, 4)):
        kind = rng.pick(kinds)
        for _try in range(8):
            x = rng.uniform(-w / 2 + 1.5, w / 2 - 1.5)
            z = rng.uniform(-d / 2 + 1.5, d / 2 - 1.5)
            if all(math.hypot(x - px, z - pz) > 2.4 for px, pz in placed):
                placed.append((x, z))
                rooftop_item(m, kind, x, y, z)
                break


def _entrance(m, x, z, w=1.4, h=2.3, canopy=True):
    """A door on the front (+z) wall, with a small concrete canopy."""
    decal(m, (x, h / 2, z + 0.03), (1.0, 0.0, 0.0), w, h, "door")
    if canopy:
        m.merge(box(w + 0.8, 0.12, 1.0, "concrete", center=(x, h + 0.25, z + 0.5)))


def _shop_floor(m, rng, w, d, sides=("front",)):
    """Ground-floor shopfronts with a sign board and an awning on each street side."""
    for a, b, n, name in _sides(w, d):
        if name not in sides:
            continue
        right = (b[0] - a[0], 0.0, b[1] - a[1])
        rl = math.hypot(right[0], right[2])
        rn = (right[0] / rl, 0.0, right[2] / rl)
        centres, bw = _bays(a, b, MODULE)
        for (x, z) in centres:
            decal(m, (x + n[0] * 0.02, 1.75, z + n[1] * 0.02), right, bw - 0.3, 3.3, "shopfront")
        # a sign board along the front, showing one of the atlas's four shop names
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        along_x = abs(rn[0]) > 0.5
        m.merge(box(rl - 0.6 if along_x else 0.3, 0.7, 0.3 if along_x else rl - 0.6, "gunmetal",
                    center=(mid[0] + n[0] * 0.15, 3.75, mid[1] + n[1] * 0.15)))
        decal(m, (mid[0] + n[0] * 0.31, 3.75, mid[1] + n[1] * 0.31), right, rl - 0.8, 0.55, "shop_sign",
              signs.SHOP_SIGN_BANDS[rng.randrange(4)])
        # a striped awning sloping out and down from the wall
        awn = rng.pick(["awning_red", "awning_green", "awning_blue"])
        depth, drop, span = 1.3, 0.6, rl - 1.0
        top = (mid[0], 3.25, mid[1])
        c = (top[0] + n[0] * depth / 2, top[1] - drop / 2, top[2] + n[1] * depth / 2)
        slope = (n[0] * depth, -drop, n[1] * depth)
        sl = math.sqrt(sum(s * s for s in slope))
        up_in = tuple(-s / sl for s in slope)
        decal(m, c, rn, span, sl, awn, up=up_in)
        decal(m, c, tuple(-r for r in rn), span, sl, awn, up=up_in)  # the underside
        lip = (top[0] + n[0] * (depth + 0.01), top[1] - drop - 0.15, top[2] + n[1] * (depth + 0.01))
        decal(m, lip, rn, span, 0.3, awn)


def building(variant="shop", seed=0):
    """variants: shop (1-2 floors over a shop, 8 x 8 m), corner_shop (shops on two
    sides, 12 x 12 m), apartment (4-7 floors with balconies, 12 x 12 m), office
    (6-12 floors of curtain wall, 16 x 16 m), tower (14-26 floors with a setback
    and a crown, 16 x 16 m)."""
    rng = _R(f"city-building-{variant}-{seed}")
    m = Mesh()
    bay = 3.0
    floor_h = FLOOR_H
    if variant in ("shop", "corner_shop"):
        w = d = 8.0 if variant == "shop" else 12.0
        floors = rng.randint(1, 2) + (1 if variant == "corner_shop" else 0)
        ground = 4.4
        wall_mat = rng.pick(["brick", "plaster", "brick", "stone"])
        top = ground + floors * FLOOR_H
        sides = ("front",) if variant == "shop" else ("front", "right")
        _walls(m, w, d, 0.0, ground, "concrete", (MODULE, ground),
               only=[s for s in ("front", "right", "back", "left") if s not in sides])
        _walls(m, w, d, 0.0, ground, "plaster", (MODULE, ground), only=sides)
        _shop_floor(m, rng, w, d, sides)
        _walls(m, w, d, ground, top, wall_mat, (MODULE, FLOOR_H), v_origin=ground)
        m.merge(box(w + 0.3, 0.25, d + 0.3, "concrete", center=(0.0, ground, 0.0)))  # cornice over the shops
        _windows(m, w, d, ground, floors, FLOOR_H, bay, only=("front", "back") + sides)
        _parapet(m, w, d, top, wall_mat)
        _rooftop(m, rng, w, d, top, ("ac", "vent", "ac"))
        entrance = (0.0, d / 2)
        floors += 1
    elif variant == "apartment":
        w = d = 12.0
        floors = rng.randint(4, 7)
        wall_mat = rng.pick(["brick", "plaster", "brick"])
        top = floors * FLOOR_H + 0.4
        _walls(m, w, d, 0.0, top, wall_mat, (MODULE, FLOOR_H))
        m.merge(box(w + 0.1, 0.8, d + 0.1, "concrete", center=(0.0, 0.4, 0.0)))  # plinth
        _windows(m, w, d, 0.4, floors, FLOOR_H, bay, skip=lambda side, i, f: side == "front" and f == 0 and i == 1)
        _entrance(m, -1.5, d / 2)
        for f in range(1, floors):  # balconies on the front
            if rng.random() < 0.2:
                continue
            for x in (-4.5, 4.5):
                y = 0.4 + f * FLOOR_H
                m.merge(box(2.4, 0.15, 1.2, "concrete", center=(x, y, d / 2 + 0.6)))
                m.merge(box(2.4, 0.9, 0.05, "metal", center=(x, y + 0.5, d / 2 + 1.18)))
                for sx in (-1.18, 1.18):
                    m.merge(box(0.05, 0.9, 1.2, "metal", center=(x + sx, y + 0.5, d / 2 + 0.6)))
        _parapet(m, w, d, top, wall_mat)
        _rooftop(m, rng, w, d, top, ("tank", "hut", "vent", "ac"))
        entrance = (-1.5, d / 2)
    elif variant in ("office", "tower"):
        w = d = 16.0
        floor_h = 3.6
        floors = rng.randint(6, 12) if variant == "office" else rng.randint(14, 26)
        lobby = 4.8
        lower = floors if variant == "office" else int(floors * rng.uniform(0.55, 0.7))
        top_low = lobby + (lower - 1) * floor_h
        _walls(m, w, d, 0.0, lobby, "office_glass", (MODULE, lobby))
        m.merge(box(w + 0.6, 0.4, d + 0.6, "office_band", center=(0.0, lobby, 0.0)))
        _walls(m, w, d, lobby, top_low, "office_glass", (bay, floor_h), v_origin=lobby)
        for f in range(1, lower - 1, 2 if floors > 10 else 1):  # spandrel bands
            m.merge(box(w + 0.2, 0.3, d + 0.2, "office_band", center=(0.0, lobby + f * floor_h, 0.0)))
        for x in (-w / 2, w / 2):  # corner fins
            for z in (-d / 2, d / 2):
                m.merge(box(0.5, top_low, 0.5, "office_band", center=(x, top_low / 2, z)))
        _entrance(m, 0.0, d / 2, 2.4, 3.0)
        top = top_low
        if variant == "tower":
            w2 = d2 = 12.0
            top_hi = top_low + (floors - lower) * floor_h
            flat_poly([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)], top_low, "roof_tar",
                      cell=MODULE, mesh=m)
            _walls(m, w2, d2, top_low, top_hi, "office_glass", (bay, floor_h), v_origin=lobby)
            e = w2 / 2 + 0.3
            m.merge(prism([(-e, -e), (e, -e), (e, e), (-e, e)], top_hi, top_hi + 2.5,
                          {"top": "roof_tar", "side": "office_band"}, cell=(MODULE, 2.5)))
            m.merge(cylinder(0.15, 0.05, 9.0, "metal", 6, "y", (0.0, top_hi + 7.0, 0.0)))
            m.merge(box(0.3, 0.3, 0.3, "lamp_red", center=(0.0, top_hi + 11.6, 0.0)))  # aircraft warning light
            _rooftop(m, rng, w, d, top_low, ("ac", "ac", "vent"))
            top = top_hi + 2.5
        else:
            _parapet(m, w, d, top, "office_band", 1.0, 0.3)
            _rooftop(m, rng, w, d, top, ("ac", "ac", "vent", "hut"))
        entrance = (0.0, d / 2)
    else:
        raise ValueError(f"unknown building {variant!r}")
    return _model(f"building_{variant}_{seed}", m, kind="building", footprint=[w, d],
                  footprint_tiles=[int(w // MODULE), int(d // MODULE)], floors=floors, floor_height=floor_h,
                  height=round(top, 2), entrance=[entrance[0], 0.0, entrance[1]], blocks_movement=True)


# --------------------------------------------------------------------------- cars

CAR_PAINTS = ["car_red", "car_blue", "car_white", "car_black", "car_silver", "car_green", "car_white", "car_silver"]
# length, width, wheel radius, wheelbase, body height, cabin (start z, end z, height, side inset)
CARS = {
    "sedan": (4.5, 1.8, 0.34, 2.7, 0.75, (-1.35, 0.85, 0.62, 0.15)),
    "hatchback": (3.9, 1.75, 0.32, 2.45, 0.75, (-1.75, 0.65, 0.66, 0.12)),
    "taxi": (4.5, 1.8, 0.34, 2.7, 0.75, (-1.35, 0.85, 0.62, 0.15)),
    "van": (5.0, 1.95, 0.36, 3.1, 0.9, (-2.45, 1.55, 1.15, 0.05)),
    "pickup": (5.2, 1.9, 0.38, 3.2, 0.85, (-0.2, 1.3, 0.72, 0.1)),
    "bus": (11.0, 2.5, 0.5, 6.0, 1.2, (-5.45, 5.45, 1.75, 0.0)),
    "school_bus": (10.5, 2.4, 0.5, 5.8, 1.2, (-5.2, 4.2, 1.6, 0.0)),
    "truck": (7.5, 2.4, 0.5, 4.2, 1.1, (1.9, 3.65, 1.25, 0.05)),
    # emergency vehicles (livery and lamp_blue: emergencytex.py)
    "ambulance": (6.2, 2.2, 0.4, 3.8, 0.95, (1.45, 3.0, 1.2, 0.05)),
    "fire_engine": (8.6, 2.5, 0.5, 4.6, 1.15, (1.9, 4.2, 1.45, 0.0)),
    "ladder_truck": (10.8, 2.5, 0.52, 5.6, 1.1, (3.1, 5.3, 1.45, 0.0)),
    "police_car": (4.8, 1.85, 0.34, 2.8, 0.75, (-1.4, 0.9, 0.62, 0.15)),
    "police_van": (5.2, 2.0, 0.36, 3.2, 0.9, (-2.55, 1.6, 1.2, 0.05)),
}
EMERGENCY = {"ambulance", "fire_engine", "ladder_truck", "police_car", "police_van"}
LIVERY = [(0.0, i / 6, 1.0, (i + 1) / 6) for i in range(6)]   # emergencytex.LIVERY_BANDS (no numpy here)
# per vehicle: (body paint, check band, word band, the lightbar's two colours)
SERVICE = {"ambulance": ("car_white", 0, 3, ("lamp_red", "lamp_white")),
           "fire_engine": ("car_red", 2, 5, ("lamp_red", "lamp_white")),
           "ladder_truck": ("car_red", 2, 5, ("lamp_red", "lamp_white")),
           "police_car": ("car_white", 1, 4, ("lamp_blue", "lamp_red")),
           "police_van": ("car_white", 1, 4, ("lamp_blue", "lamp_blue"))}


def _lightbar(body, y, z, width, colours, phase):
    """A bar of lamps across the roof at height y: in phase 0 the left half
    lit in the first colour, in phase 1 the right half in the second (the
    other half dark): the "lights" clip flashes between them."""
    body.merge(box(width, 0.06, 0.3, "gunmetal", center=(0.0, y + 0.03, z)))
    n = 4
    seg = (width - 0.1) / n
    for k in range(n):
        x = -width / 2 + 0.05 + seg * (k + 0.5)
        left = k < n // 2
        lit = (left and phase == 0) or (not left and phase == 1)
        mat = colours[0 if left else 1] if lit else "plastic_grey"
        body.merge(box(seg - 0.03, 0.12, 0.26, mat, center=(x, y + 0.12, z)))


def _livery(body, hw, y, z0, z1, h, band):
    """A livery band down both sides from z0 to z1, centred at height y."""
    for sx, right in ((1, (0.0, 0.0, -1.0)), (-1, (0.0, 0.0, 1.0))):
        decal(body, (sx * (hw + 0.012), y, (z0 + z1) / 2), right, z1 - z0, h, "livery", LIVERY[band])


def _emergency(model, body, variant, length, width, top, c0, c1, cab_h, paint, phase):
    """What makes a vehicle an emergency one: the ambulance's box body, the
    fire engine's lockers, ladders and hose, the ladder truck's turntable
    and ladder (a part, raised by the "raise" clip), livery and lightbars."""
    hl, hw = length / 2, width / 2
    _, checks, words, lamps = SERVICE[variant]
    extra = []
    roof = top + cab_h + 0.06
    if variant == "ambulance":
        mod_h = 1.75
        body.merge(box(width + 0.04, mod_h, hl + c0 - 0.05, {"default": "car_white", "back": "door"},
                       center=(0.0, top + mod_h / 2, (-hl + c0) / 2)))
        _livery(body, hw + 0.02, top + 0.35, -hl + 0.2, c0 - 0.2, 0.32, checks)
        _livery(body, hw + 0.02, top + 1.0, -hl + 0.6, c0 - 0.6, 0.4, words)
        _livery(body, hw, top - 0.3, c0 + 0.1, hl - 0.4, 0.3, checks)
        for sx in (-1, 1):
            for z in (-hl + 0.15, c0 - 0.15):
                body.merge(box(0.14, 0.14, 0.14, lamps[0] if (phase == 0) == (sx < 0) else "plastic_grey",
                               center=(sx * (hw - 0.05), top + mod_h + 0.07, z)))
        _lightbar(body, roof, (c0 + c1) / 2, width - 0.5, lamps, phase)
    elif variant in ("fire_engine", "ladder_truck"):
        locker_h = 1.5 if variant == "fire_engine" else 1.1
        body.merge(box(width + 0.02, locker_h, hl + c0 - 0.1, {"default": "car_red", "top": "grille"},
                       center=(0.0, top + locker_h / 2, (-hl + c0) / 2)))
        n = 3
        span = (hl + c0 - 0.6) / n
        for sx in (-1, 1):
            for k in range(n):
                z = -hl + 0.35 + span * (k + 0.5)
                body.merge(box(0.03, locker_h - 0.3, span - 0.12, "garage_door",
                               center=(sx * (hw + 0.02), top + locker_h / 2 + 0.05, z)))
        _livery(body, hw + 0.02, top - 0.25, -hl + 0.2, hl - 0.4, 0.3, checks)
        for sx in (-1, 1):     # the crew cab doors' word boards
            decal(body, (sx * (hw + 0.024), top + 0.4, (c0 + c1) / 2), (0.0, 0.0, -sx), c1 - c0 - 0.3, 0.42,
                  "livery", LIVERY[words])
        if variant == "fire_engine":
            mid = -hl + (hl + c0) * 0.55
            for sx in (-1, 1):  # the pump panel
                body.merge(box(0.06, 0.9, 1.0, "metal", center=(sx * (hw + 0.04), top + 0.6, c0 - 0.6)))
                for k in range(3):
                    body.merge(cylinder(0.07, 0.07, 0.06, "lamp_white" if k == 1 else "road_yellow", 8, "x",
                                        (sx * (hw + 0.08), top + 0.35 + k * 0.25, c0 - 0.6)))
            body.merge(box(width - 0.4, 0.35, hl + c0 - 1.4, "canvas", center=(0.0, top + locker_h + 0.18,
                                                                               (-hl + c0) / 2 - 0.4)))
            for sx in (-1, 1):  # a ladder racked along the top
                for rail in (-0.15, 0.15):
                    body.merge(box(0.05, 0.06, hl + c0 - 0.6, "metal",
                                   center=(sx * (hw - 0.3) + rail, top + locker_h + 0.45, mid)))
                for k in range(int((hl + c0 - 0.8) // 0.35)):
                    body.merge(box(0.3, 0.04, 0.04, "metal",
                                   center=(sx * (hw - 0.3), top + locker_h + 0.45, -hl + 0.5 + k * 0.35)))
        else:     # the turntable at the back, the ladder folded forward over the cab (its own part)
            body.merge(cylinder(0.9, 0.9, 0.35, "gunmetal", 12, "y", (0.0, top + locker_h + 0.17, -hl + 1.3)))
            ladder = Mesh()
            run = length - 1.6
            for x in (-0.45, 0.45):
                ladder.merge(box(0.08, 0.22, run, "metal", center=(x, 0.0, run / 2)))
                ladder.merge(box(0.05, 0.05, run, "metal", center=(x * 0.8, 0.35, run / 2)))
            for k in range(int(run // 0.4)):
                ladder.merge(box(0.9, 0.04, 0.04, "galvanised", center=(0.0, 0.05, 0.2 + k * 0.4)))
            ladder.merge(box(0.7, 0.5, 0.5, "car_red", center=(0.0, 0.15, -0.05)))
            extra.append(("ladder", ladder, (0.0, top + locker_h + 0.55, -hl + 1.3)))
            model.meta["ladder"] = "ladder"
        _lightbar(body, roof, c1 - 0.25, width - 0.3, lamps, phase)
        body.merge(box(width + 0.04, 0.25, 0.12, "metal", center=(0.0, top - 0.55, hl + 0.02)))
    else:     # police: checks along the sides, the word on the doors, a lightbar, a push bar
        _livery(body, hw, top - 0.32, -hl + 0.4, hl - 0.45, 0.24, checks)
        if variant == "police_van":
            _livery(body, hw - 0.05 + 0.0, top + 0.55, c0 + 0.3, c1 - 0.3, 0.35, words)
            _lightbar(body, roof, c1 - 0.5, width - 0.3, lamps, phase)
        else:
            for sx in (-1, 1):
                decal(body, (sx * (hw + 0.012), top - 0.05, 0.0), (0.0, 0.0, -sx), 1.6, 0.26, "livery",
                      LIVERY[words])
            _lightbar(body, top + cab_h + 0.04, (c0 + c1) / 2, width - 0.6, lamps, phase)
        for x in (-0.35, 0.35):     # a push bar: two uprights and a rail
            body.merge(box(0.07, 0.45, 0.07, "car_black", center=(x, top - 0.3, hl + 0.14)))
        body.merge(box(0.9, 0.07, 0.07, "car_black", center=(0.0, top - 0.12, hl + 0.14)))
    return extra


# what the garage kit's wheels and panes are made of, in the urban atlas
_URBAN_OF = {"tyre_road": "tyre", "tyre_knobby": "tyre", "chrome": "metal", "brushed_alu": "metal",
             "disc_brake": "gunmetal", "steel": "metal"}


def _urban(mesh):
    mesh.tris = [t[:6] + (_URBAN_OF.get(t[6], t[6]),) for t in mesh.tris]
    return mesh


def _span(prof, z):
    """(lowest, highest) y of the convex side profile at z."""
    ys = []
    for (z0, y0), (z1, y1) in zip(prof, prof[1:] + prof[:1]):
        if min(z0, z1) - 1e-9 <= z <= max(z0, z1) + 1e-9 and abs(z1 - z0) > 1e-9:
            ys.append(y0 + (y1 - y0) * (z - z0) / (z1 - z0))
        elif abs(z1 - z0) <= 1e-9 and abs(z - z0) < 1e-9:
            ys += [y0, y1]
    return min(ys), max(ys)


def _lower_body(body, prof, width, paint, wheels, panel=0.26):
    """The body below the windows: a narrower tub down the middle (its sides
    dark, the inside of the wheel wells) and a side panel each side cut in
    vertical strips, each strip's bottom lifted over the wheel arches."""
    hw = width / 2
    inner = width - 2 * panel
    body.merge(extrude(prof, inner, {"default": paint, "left": "rubber", "right": "rubber"}))
    z_lo, z_hi = min(z for z, _ in prof), max(z for z, _ in prof)
    cuts = {z for z, _ in prof}
    arches = []
    for zw, r in wheels:
        ra = r + 0.07
        arches.append((zw, ra))
        for k in range(13):
            cuts.add(zw - ra + 2 * ra * k / 12)
    cuts = sorted(z for z in cuts if z_lo - 1e-9 <= z <= z_hi + 1e-9)

    def bottom(z):
        y = _span(prof, z)[0]
        for zw, ra in arches:
            if abs(z - zw) < ra:
                y = max(y, r_axle + math.sqrt(max(ra * ra - (z - zw) ** 2, 0.0)))
        return y
    r_axle = wheels[0][1] if wheels else 0.0
    for za, zb in zip(cuts, cuts[1:]):
        if zb - za < 1e-4:
            continue
        ya0, ya1 = bottom(za), _span(prof, za)[1]
        yb0, yb1 = bottom(zb), _span(prof, zb)[1]
        if ya1 - ya0 < 0.02 or yb1 - yb0 < 0.02:
            continue
        strip = [(za, ya0), (zb, yb0), (zb, yb1), (za, ya1)]
        for sx in (-1, 1):
            body.merge(extrude(strip, panel, {"default": paint, "bottom": "rubber",
                                              ("right" if sx > 0 else "left"): "rubber"},
                               x_center=sx * (hw - panel / 2)))


def _slope_pane(a, b, x0, x1, mat, inset=0.06, out=1.0):
    """A pane on the sloped face from a = (z, y) to b = (z, y), across x0..x1, inset from its edges."""
    (za, ya), (zb, yb) = a, b
    L = math.hypot(zb - za, yb - ya)
    t = inset / L
    pa = (za + (zb - za) * t, ya + (yb - ya) * t)
    pb = (zb - (zb - za) * t, yb - (yb - ya) * t)
    n = (0.0, (zb - za) / L * out, -(yb - ya) / L * out)
    if n[1] < 0:
        n = tuple(-c for c in n)
    pts = [(x0, pa[1], pa[0]), (x1, pa[1], pa[0]), (x1, pb[1], pb[0]), (x0, pb[1], pb[0])]
    return V._pane(pts, mat, n)


def _cabin(body, c0, c1, top, cab_h, w, rake, paint, pillars=1):
    """The cabin: a painted shell with the windscreen, back light and side
    windows as panes set on it, divided by `pillars` door pillars."""
    f_top, b_top = c1 - rake * 0.9, c0 + rake * 0.6
    cab = [(c0, top), (c1, top), (f_top, top + cab_h), (b_top, top + cab_h)]
    body.merge(extrude(cab, w, paint))
    hw = w / 2
    body.merge(_slope_pane((c1, top + 0.04), (f_top, top + cab_h), -hw + 0.07, hw - 0.07, "glass"))
    body.merge(_slope_pane((c0, top + 0.04), (b_top, top + cab_h), -hw + 0.08, hw - 0.08, "glass"))
    y0, y1 = top + 0.07, top + cab_h - 0.06
    za, zb = c0 + 0.08, c1 - 0.08
    edges = [za + (zb - za) * k / (pillars + 1) for k in range(pillars + 2)]
    for sx in (-1, 1):
        for k, (e0, e1) in enumerate(zip(edges, edges[1:])):
            g0 = e0 + (0.04 if k else 0.0)
            g1 = e1 - (0.04 if k < pillars else 0.0)
            # follow the rake at the two ends
            lean_b = rake * 0.6 * (y1 - top) / cab_h if k == 0 else 0.0
            lean_f = rake * 0.9 * (y1 - top) / cab_h if k == pillars else 0.0
            pts = [(sx * hw, y0, g0), (sx * hw, y0, g1), (sx * hw, y1, g1 - lean_f), (sx * hw, y1, g0 + lean_b)]
            body.merge(V._pane(pts if sx > 0 else pts[::-1], "glass", (sx, 0.0, 0.0)))
    for sx in (-1, 1):  # door mirrors
        body.merge(box(0.05, 0.1, 0.06, paint, center=(sx * (hw + 0.06), top + 0.08, c1 - 0.15)))
        body.merge(box(0.12, 0.11, 0.1, paint, center=(sx * (hw + 0.14), top + 0.12, c1 - 0.18)))


def _front_and_back(body, hl, hw, low, top, nose, tail, variant):
    """Lamps and grille as panes on the nose and tail, rounded bumpers, door handles."""
    face_f, face_b = top - nose * 0.6, top - tail * 0.6
    y_l = min(face_f - 0.14, top - 0.2)
    for sx in (-1, 1):
        body.merge(V._front_pane(hl, sx * (hw - 0.42), sx * (hw - 0.1), y_l - 0.08, y_l + 0.06, "lamp_white"))
        body.merge(V._front_pane(-hl, sx * (hw - 0.4), sx * (hw - 0.1), face_b - 0.2, face_b - 0.05, "lamp_red",
                                 s=-1))
        body.merge(V._front_pane(hl, sx * (hw - 0.1), sx * (hw - 0.04), y_l - 0.08, y_l + 0.06, "lamp_amber"))
    body.merge(V._front_pane(hl, -hw + 0.5, hw - 0.5, y_l - 0.14, y_l + 0.05, "grille"))
    for z, s in ((hl, 1), (-hl, -1)):  # bumpers: a bar with rounded ends
        y = low + 0.14
        body.merge(box(2 * hw - 0.2, 0.17, 0.14, "gunmetal", center=(0.0, y, z + s * 0.05)))
        for sx in (-1, 1):
            body.merge(cylinder(0.085, 0.085, 0.158, "gunmetal", 8, "y", (sx * (hw - 0.1), y, z + s * 0.035)))
    if variant not in ("bus", "school_bus"):
        for sx in (-1, 1):
            for z in (0.15, -0.9):
                body.merge(box(0.03, 0.03, 0.14, "metal", center=(sx * (hw + 0.015), top - 0.12, z)))


def car(variant="sedan", seed=0, lights=0):
    """variants: sedan, hatchback, taxi, van, pickup, bus, school_bus, truck (box truck); and the
    emergency ones: ambulance, fire_engine, ladder_truck (its ladder a part), police_car, police_van
    (livery, lightbars; `lights` 0 or 1 is the flash's phase)."""
    rng = _R(f"city-car-{variant}-{seed}")
    length, width, wr, base, body_h, (c0, c1, cab_h, inset) = CARS[variant]
    paint = {"taxi": "car_yellow", "school_bus": "car_yellow",
             "bus": rng.pick(["car_red", "car_blue", "car_white", "car_green"])}.get(
        variant, rng.pick(CAR_PAINTS))
    if variant in SERVICE:
        paint = SERVICE[variant][0]
        if variant == "police_car" and rng.random() < 0.4:
            paint = "car_black"
    model = Model(f"car_{variant}_{seed}", {"atlas": "urban", "kind": "vehicle", "paint": paint,
                                            "length": length, "width": width, "wheel_radius": wr})
    body = Mesh()
    hl, hw = length / 2, width / 2
    floor = wr * 0.9
    top = floor + body_h
    # lower body: a side profile extruded across the car, with a sloped nose and tail
    nose, tail = (0.35, 0.25) if variant not in ("bus", "school_bus", "van", "truck", "ambulance", "fire_engine",
                                                 "ladder_truck", "police_van") else (0.12, 0.05)
    low = wr * 0.32  # the sills ride low; the wheels show through arches cut in the side panels
    prof = [(-hl, low + 0.16), (-hl + 0.12, low), (hl - 0.14, low), (hl, low + 0.18),
            (hl, top - nose * 0.6), (hl - nose, top), (-hl + tail, top), (-hl, top - tail * 0.6)]
    axles = {"f": hl - 2.2, "r": -hl + 2.8} if variant in ("bus", "school_bus") else {"f": base / 2, "r": -base / 2}
    if variant == "ladder_truck":      # a tandem at the back
        axles = {"f": base / 2, "r": -base / 2 + 0.65, "t": -base / 2 - 0.65}
    elif variant == "fire_engine":
        axles = {"f": hl - 1.55, "r": -base / 2 - 0.4}
    _lower_body(body, prof, width, paint, [(z, wr) for z in axles.values()])
    if variant in ("bus", "school_bus"):  # a band of windows between painted strips
        mid = (c0 + c1) / 2
        body.merge(box(width - 0.04, cab_h * 0.55, c1 - c0 - 0.2, "glass", center=(0.0, top + cab_h * 0.35, mid)))
        body.merge(box(width + 0.012, cab_h * 0.25, c1 - c0 + 0.012, paint, center=(0.0, top + cab_h * 0.06, mid)))
        body.merge(box(width + 0.012, cab_h * 0.2, c1 - c0 + 0.012, paint, center=(0.0, top + cab_h * 0.72, mid)))
        if variant == "school_bus":   # black rub rails down the sides, a bonnet in front of the cab
            for y in (floor + 0.35, top - 0.15):
                body.merge(box(width + 0.04, 0.08, length - 0.3, "car_black", center=(0.0, y, 0.0)))
        else:
            body.merge(box(1.6, 0.25, 3.0, "metal", center=(0.0, top + cab_h * 0.82 + 0.12, -2.0)))  # roof unit
            decal(body, (hw + 0.02, top + 0.15, 0.0), (0.0, 0.0, -1.0), 4.0, 0.5, "billboard",
                  signs.BILLBOARD_HALVES[rng.randrange(2)])
    else:  # the cabin: a trapezoid profile, glass all round under a painted roof
        rake = 0.35 if variant in ("sedan", "taxi", "hatchback", "pickup", "police_car") else 0.12
        _cabin(body, c0, c1, top, cab_h, width - 2 * inset, rake, paint,
               pillars=2 if variant in ("sedan", "taxi", "police_car") else 1 if variant != "pickup" else 0)
    if variant == "pickup":  # an open bed behind the cab
        for x in (-hw + 0.05, hw - 0.05):
            body.merge(box(0.1, 0.45, hl + c0 - 0.15, paint, center=(x, top + 0.22, (-hl + c0) / 2)))
        body.merge(box(width, 0.45, 0.1, paint, center=(0.0, top + 0.22, -hl + 0.05)))
        flat_poly([(-hw + 0.1, -hl + 0.1), (hw - 0.1, -hl + 0.1), (hw - 0.1, c0 - 0.1), (-hw + 0.1, c0 - 0.1)],
                  top + 0.01, "gunmetal", mesh=body)
    if variant == "truck":  # a box body behind the cab
        body.merge(box(width + 0.05, 2.4, 5.2, {"default": "white_paint", "back": "door"},
                       center=(0.0, top + 1.2, -hl + 2.7)))
        for sx, right in ((1, (0.0, 0.0, -1.0)), (-1, (0.0, 0.0, 1.0))):
            decal(body, (sx * (hw + 0.035), top + 1.2, -hl + 2.7), right, 4.6, 1.6, "billboard",
                  signs.BILLBOARD_HALVES[rng.randrange(2)])
    if variant == "taxi":
        body.merge(box(0.6, 0.18, 0.25, "shop_sign", center=(0.0, top + cab_h + 0.15, (c0 + c1) / 2)))
    extra = _emergency(model, body, variant, length, width, top, c0, c1, cab_h, paint, lights) \
        if variant in SERVICE else []
    _front_and_back(body, hl, hw, low, top, nose, tail, variant)
    model.add("body", body)
    for name, mesh, at in extra:
        model.add(name, mesh, at, parent="body")
    big = wr >= 0.45
    tw = 0.3 if big else 0.22
    for side, zs in axles.items():
        for xs, lr in ((hw - tw / 2 - 0.03, "l"), (-hw + tw / 2 + 0.03, "r")):
            w = V.wheel(wr, tw, "truck" if big else "car", "tyre_road", "chrome", dual=big and side != "f")
            if xs < 0:  # the right-hand wheels are the left's mirror (a twin's inner tyre inboard)
                w = w.transformed(scale(-1.0, 1.0, 1.0))
            # 20-sided: its flat bottom face, not its round radius, sits on the road
            model.add(f"wheel_{side}{lr}", _urban(w), (xs, wr * math.cos(math.pi / 20), zs), parent="body")
    model.meta["wheels"] = [n for n in model.parts if n.startswith("wheel_")]
    return model


def car_clips(variant, seed):
    """idle, and drive: the wheels turn (10-sided wheels repeat every 36 degrees,
    so four frames of a 36 degree turn loop seamlessly); the emergency vehicles
    add lights (the lightbar flashing, parked) and respond (flashing while
    driving), and the ladder truck raise (its ladder lifts and swings)."""
    def frames_of(k_lights):
        out = []
        for k in range(4):
            m = car(variant, seed, lights=k_lights[k])
            for w in m.meta["wheels"]:
                m.parts[w].rot = (k * (2 * math.pi / 10) / 4, 0.0, 0.0)
            out.append(m)
        return out
    clips = {"idle": {"models": [car(variant, seed)], "fps": 1, "loop": True, "rigid": True},
             "drive": {"models": frames_of([0, 0, 0, 0]), "fps": 16, "loop": True, "rigid": True}}
    if variant in SERVICE:
        clips["lights"] = {"models": [car(variant, seed, lights=k) for k in (0, 1)], "fps": 4, "loop": True,
                           "rigid": True}
        clips["respond"] = {"models": frames_of([0, 0, 1, 1]), "fps": 16, "loop": True, "rigid": True}
    if variant == "ladder_truck":
        raise_ = []
        for k in range(8):
            m = car(variant, seed)
            t = k / 7
            m.parts["ladder"].rot = (-0.75 * min(1.0, t * 1.6), 0.6 * max(0.0, t * 1.6 - 0.6), 0.0)
            raise_.append(m)
        clips["raise"] = {"models": raise_, "fps": 6, "loop": False, "rigid": True}
    return clips


# --------------------------------------------------------------------------- street furniture

def bench(variant="park", seed=0):
    """variants: park (wooden slats on iron legs), metal (perforated steel)."""
    m = Mesh()
    slat = "planks" if variant == "park" else "grille"
    for x in (-0.75, 0.75):
        m.merge(box(0.06, 0.45, 0.5, "gunmetal", center=(x, 0.225, 0.0)))
        m.merge(box(0.06, 0.45, 0.06, "gunmetal", center=(x, 0.65, -0.24)))
    m.merge(box(1.8, 0.06, 0.48, slat, center=(0.0, 0.46, 0.0)))
    m.merge(box(1.8, 0.4, 0.05, slat, center=(0.0, 0.75, -0.26)).transformed(_tilt_x(-0.2, (0.0, 0.55, -0.24))))
    return _model(f"bench_{variant}_{seed}", m, kind="furniture", footprint_radius=0.9, blocks_movement=True)


def bin_(variant="litter", seed=0):
    """variants: litter (round street bin), wheelie, recycling (three bins), dumpster."""
    m = Mesh()
    if variant == "litter":
        m.merge(cylinder(0.25, 0.22, 0.85, "plastic_green", 10, "y", (0.0, 0.425, 0.0),
                         cap_mats=("plastic_green", "gunmetal")))
        m.merge(cylinder(0.27, 0.27, 0.06, "gunmetal", 10, "y", (0.0, 0.86, 0.0)))
    elif variant == "wheelie":
        m.merge(box(0.6, 1.0, 0.7, "plastic_grey", center=(0.0, 0.55, 0.0), top=(1.05, 1.05)))
        m.merge(box(0.66, 0.06, 0.78, "plastic_grey", center=(0.0, 1.08, -0.02)))
        for x in (-0.25, 0.25):
            m.merge(cylinder(0.08, 0.08, 0.06, "rubber", 8, "x", (x, 0.08, -0.32)))
    elif variant == "recycling":
        for x, mat in ((-0.7, "plastic_blue"), (0.0, "plastic_green"), (0.7, "plastic_grey")):
            m.merge(box(0.6, 1.0, 0.65, mat, center=(x, 0.5, 0.0)))
            m.merge(box(0.62, 0.05, 0.67, "gunmetal", center=(x, 1.02, 0.0)))
    else:
        m.merge(box(1.9, 1.2, 1.1, "plastic_green", center=(0.0, 0.7, 0.0), top=(1.0, 1.08)))
        m.merge(box(1.95, 0.08, 1.25, "plastic_grey", center=(0.0, 1.34, -0.05)).transformed(
            _tilt_x(0.08, (0.0, 1.34, -0.6))))
        for x in (-0.8, 0.8):
            for z in (-0.4, 0.4):
                m.merge(cylinder(0.08, 0.08, 0.06, "rubber", 8, "x", (x, 0.08, z)))
    return _model(f"bin_{variant}_{seed}", m, kind="furniture",
                  footprint_radius=1.1 if variant == "dumpster" else 0.5, blocks_movement=True)


def hydrant(variant="red", seed=0):
    """variants: red, yellow."""
    mat = "car_red" if variant == "red" else "car_yellow"
    m = cylinder(0.14, 0.14, 0.55, mat, 8, "y", (0.0, 0.32, 0.0))
    m.merge(cylinder(0.2, 0.2, 0.08, mat, 8, "y", (0.0, 0.04, 0.0)))
    m.merge(cylinder(0.16, 0.06, 0.15, mat, 8, "y", (0.0, 0.66, 0.0)))
    m.merge(cylinder(0.06, 0.06, 0.4, "metal", 6, "x", (0.0, 0.42, 0.0)))
    m.merge(cylinder(0.07, 0.07, 0.12, "metal", 6, "z", (0.0, 0.42, 0.14)))
    return _model(f"hydrant_{variant}_{seed}", m, kind="furniture", footprint_radius=0.25, blocks_movement=True)


def bus_stop(variant="shelter", seed=0):
    """variants: shelter (glass shelter with a bench and an advert), post (a stop sign on a pole)."""
    rng = _R(f"city-bus-{variant}-{seed}")
    m = Mesh()
    if variant == "shelter":
        for x in (-1.6, 1.6):
            for z in (-0.6, 0.6):
                m.merge(box(0.08, 2.4, 0.08, "metal", center=(x, 1.2, z)))
        m.merge(box(3.5, 0.12, 1.6, {"default": "metal", "top": "roof_metal"}, center=(0.0, 2.45, 0.0)))
        m.merge(box(3.2, 1.9, 0.03, "glass", center=(0.0, 1.25, -0.6)))
        m.merge(box(0.03, 1.9, 1.1, "glass", center=(-1.6, 1.25, 0.0)))
        m.merge(box(0.06, 1.8, 1.1, "gunmetal", center=(1.6, 1.25, 0.0)))  # the advert frame
        decal(m, (1.64, 1.25, 0.0), (0.0, 0.0, -1.0), 1.0, 1.7, "poster", signs.POSTER_HALVES[rng.randrange(2)])
        decal(m, (1.56, 1.25, 0.0), (0.0, 0.0, 1.0), 1.0, 1.7, "poster", signs.POSTER_HALVES[rng.randrange(2)])
        m.merge(box(2.0, 0.06, 0.4, "metal", center=(-0.3, 0.48, -0.35)))
        for x in (-1.1, 0.5):
            m.merge(box(0.05, 0.45, 0.05, "metal", center=(x, 0.23, -0.35)))
        radius = 1.8
    else:
        m.merge(cylinder(0.04, 0.04, 2.8, "metal", 8, "y", (0.0, 1.4, 0.0)))
        m.merge(box(0.5, 0.5, 0.04, "sign_back", center=(0.0, 2.5, 0.0)))
        decal(m, (0.0, 2.5, 0.025), (1.0, 0.0, 0.0), 0.46, 0.46, "sign_info")
        m.merge(box(0.3, 0.5, 0.06, "plastic_grey", center=(0.0, 1.5, 0.04)))  # timetable
        radius = 0.3
    return _model(f"bus_stop_{variant}_{seed}", m, kind="furniture", footprint_radius=radius, blocks_movement=True)


def kiosk(variant="news", seed=0):
    """variants: news (a newsstand), food (a food stall with an awning)."""
    rng = _R(f"city-kiosk-{variant}-{seed}")
    m = Mesh()
    m.merge(box(2.2, 2.4, 1.8, {"default": "plastic_green" if variant == "news" else "white_paint",
                                "top": "roof_metal"}, center=(0.0, 1.2, 0.0)))
    decal(m, (0.0, 1.3, 0.91), (1.0, 0.0, 0.0), 1.8, 1.0, "shopfront")
    m.merge(box(2.3, 0.08, 0.5, "metal", center=(0.0, 0.85, 1.1)))  # the counter
    m.merge(box(2.3, 0.45, 0.06, "gunmetal", center=(0.0, 2.6, 0.9)))
    decal(m, (0.0, 2.6, 0.94), (1.0, 0.0, 0.0), 2.2, 0.4, "shop_sign", signs.SHOP_SIGN_BANDS[rng.randrange(4)])
    if variant == "food":
        awn = rng.pick(["awning_red", "awning_blue", "awning_green"])
        for right in ((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)):
            decal(m, (0.0, 2.15, 1.35), right, 2.4, 1.0, awn, up=(0.0, 0.5, -0.87))
    return _model(f"kiosk_{variant}_{seed}", m, kind="furniture", footprint_radius=1.4, blocks_movement=True)


def planter(variant="box", seed=0):
    """variants: box (a concrete planter with a shrub), round, tree (a street tree in a grate)."""
    rng = _R(f"city-planter-{variant}-{seed}")
    m = Mesh()
    if variant == "box":
        m.merge(box(1.6, 0.6, 0.8, {"default": "concrete", "top": "dirt"}, center=(0.0, 0.3, 0.0)))
        m.merge(displace(sphere(0.5, "leaves", 4, 6, (0.0, 0.85, 0.0), (1.4, 0.8, 0.7)), rng, 0.08))
    elif variant == "round":
        m.merge(cylinder(0.55, 0.45, 0.55, "concrete", 10, "y", (0.0, 0.275, 0.0), cap_mats=("concrete", "dirt")))
        m.merge(displace(sphere(0.5, "leaves", 4, 6, (0.0, 0.85, 0.0), (1.0, 0.9, 1.0)), rng, 0.08))
    else:
        flat_poly([(-0.6, -0.6), (0.6, -0.6), (0.6, 0.6), (-0.6, 0.6)], 0.02, "grille", mesh=m)
        h = rng.uniform(2.2, 3.0)
        m.merge(cylinder(0.11, 0.09, h, "bark", 6, "y", (0.0, h / 2, 0.0)))
        m.merge(displace(sphere(1.4, "leaves", 5, 7, (0.0, h + 1.0, 0.0), (1.0, 0.9, 1.0)), rng, 0.25))
        for a in (0.0, math.pi / 2):  # stakes
            m.merge(box(0.05, 1.4, 0.05, "planks", center=(0.35 * math.cos(a), 0.7, 0.35 * math.sin(a))))
    return _model(f"planter_{variant}_{seed}", m, kind="furniture", footprint_radius=0.8,
                  blocks_movement=variant != "tree")


def billboard(variant="pole", seed=0):
    """variants: pole (a double-sided 8 m board on a pole), wall (a board to fix on a wall, back at z = 0)."""
    rng = _R(f"city-billboard-{variant}-{seed}")
    m = Mesh()
    halves = signs.BILLBOARD_HALVES
    if variant == "pole":
        m.merge(cylinder(0.35, 0.3, 6.0, "metal", 8, "y", (0.0, 3.0, 0.0)))
        m.merge(box(8.0, 3.0, 0.5, "gunmetal", center=(0.0, 7.5, 0.0)))
        decal(m, (0.0, 7.5, 0.26), (1.0, 0.0, 0.0), 7.6, 2.7, "billboard", halves[rng.randrange(2)])
        decal(m, (0.0, 7.5, -0.26), (-1.0, 0.0, 0.0), 7.6, 2.7, "billboard", halves[rng.randrange(2)])
        m.merge(box(8.0, 0.08, 0.8, "grille", center=(0.0, 5.95, 0.4)))  # the walkway
        radius = 4.0
    else:
        m.merge(box(6.0, 2.4, 0.3, "gunmetal", center=(0.0, 1.2, 0.15)))
        decal(m, (0.0, 1.2, 0.31), (1.0, 0.0, 0.0), 5.7, 2.1, "billboard", halves[rng.randrange(2)])
        radius = 3.0
    return _model(f"billboard_{variant}_{seed}", m, kind="furniture", footprint_radius=radius, blocks_movement=True)


def street_box(variant="mailbox", seed=0):
    """Small street boxes. variants: mailbox, parking_meter, vending (a drinks
    machine), phone (a phone booth), bike_rack, news_box."""
    rng = _R(f"city-box-{variant}-{seed}")
    m = Mesh()
    if variant == "mailbox":
        m.merge(box(0.5, 1.05, 0.45, "car_blue", center=(0.0, 0.62, 0.0)))
        m.merge(cylinder(0.25, 0.25, 0.45, "car_blue", 8, "z", (0.0, 1.15, 0.0)))
        m.merge(box(0.3, 0.04, 0.02, "gunmetal", center=(0.0, 0.95, 0.235)))
        for x in (-0.2, 0.2):
            m.merge(box(0.05, 0.1, 0.4, "gunmetal", center=(x, 0.05, 0.0)))
    elif variant == "parking_meter":
        m.merge(cylinder(0.04, 0.04, 1.1, "gunmetal", 6, "y", (0.0, 0.55, 0.0)))
        m.merge(box(0.22, 0.4, 0.16, {"default": "metal", "front": "glass"}, center=(0.0, 1.3, 0.0)))
    elif variant == "vending":
        m.merge(box(1.0, 1.9, 0.8, {"default": rng.pick(["car_red", "car_blue"]), "front": "shopfront"},
                    center=(0.0, 0.95, 0.0)))
        decal(m, (0.0, 1.75, 0.41), (1.0, 0.0, 0.0), 0.95, 0.25, "shop_sign", signs.SHOP_SIGN_BANDS[0])
    elif variant == "phone":
        m.merge(box(1.0, 2.4, 1.0, {"default": "glass", "top": "car_red"}, center=(0.0, 1.2, 0.0)))
        for x in (-0.48, 0.48):
            for z in (-0.48, 0.48):
                m.merge(box(0.08, 2.4, 0.08, "car_red", center=(x, 1.2, z)))
        m.merge(box(1.05, 0.25, 1.05, "car_red", center=(0.0, 2.5, 0.0)))
    elif variant == "bike_rack":
        for x in (-0.9, -0.3, 0.3, 0.9):
            m.merge(box(0.05, 0.8, 0.05, "metal", center=(x, 0.4, -0.3)))
            m.merge(box(0.05, 0.8, 0.05, "metal", center=(x, 0.4, 0.3)))
            m.merge(box(0.05, 0.05, 0.65, "metal", center=(x, 0.8, 0.0)))
    else:
        m.merge(box(0.5, 1.0, 0.45, {"default": rng.pick(["car_yellow", "car_red", "car_green"]), "front": "glass"},
                    center=(0.0, 0.5, 0.0)))
    return _model(f"street_box_{variant}_{seed}", m, kind="furniture", footprint_radius=0.6, blocks_movement=True)


def rooftop(variant="ac", seed=0):
    """Rooftop details to scatter on any flat roof: ac, vent, tank (water tower),
    hut (stair hut), antenna, dish."""
    return _model(f"rooftop_{variant}_{seed}", rooftop_item(Mesh(), variant, 0.0, 0.0, 0.0), kind="furniture",
                  footprint_radius=1.2, blocks_movement=True)


def fountain(variant="round", seed=0):
    """variants: round (a basin with a central column), square."""
    m = Mesh()
    if variant == "round":
        m.merge(cylinder(2.0, 2.0, 0.6, "stone", 14, "y", (0.0, 0.3, 0.0), cap_mats=("stone", "water")))
    else:
        m.merge(box(4.0, 0.6, 4.0, {"default": "stone", "top": "water"}, center=(0.0, 0.3, 0.0)))
    m.merge(cylinder(0.35, 0.25, 1.4, "stone", 8, "y", (0.0, 1.0, 0.0)))
    m.merge(cylinder(0.8, 0.6, 0.2, "stone", 10, "y", (0.0, 1.7, 0.0), cap_mats=("stone", "water")))
    m.merge(cylinder(0.08, 0.02, 0.8, "water", 6, "y", (0.0, 2.2, 0.0)))
    return _model(f"fountain_{variant}_{seed}", m, kind="furniture", footprint_radius=2.1, blocks_movement=True)


_STREET = ("furniture", "street", "prop")
register("city", "building", building, ["shop", "corner_shop", "apartment", "office", "tower"],
         ("building", "structure"), "urban",
         doc="shops, corner shops, apartment blocks, offices and towers on a 4 m module")
register("city", "car", car, list(CARS), ("vehicle", "car"), "urban", clips=car_clips,
         doc="cars, vans, pickups, taxis, buses and trucks with spinning wheels; ambulances, fire engines, a "
             "ladder truck and police cars and vans with livery and flashing lightbars")
register("city", "bench", bench, ["park", "metal"], _STREET, "urban")
register("city", "bin", bin_, ["litter", "wheelie", "recycling", "dumpster"], _STREET, "urban")
register("city", "hydrant", hydrant, ["red", "yellow"], _STREET, "urban")
register("city", "bus_stop", bus_stop, ["shelter", "post"], _STREET, "urban")
register("city", "kiosk", kiosk, ["news", "food"], _STREET, "urban")
register("city", "planter", planter, ["box", "round", "tree"], _STREET + ("vegetation",), "urban")
register("city", "billboard", billboard, ["pole", "wall"], _STREET, "urban")
register("city", "street_box", street_box, ["mailbox", "parking_meter", "vending", "phone", "bike_rack", "news_box"],
         _STREET, "urban")
register("city", "rooftop", rooftop, ROOFTOP_KINDS, ("rooftop", "prop"), "urban")
register("city", "fountain", fountain, ["round", "square"], _STREET, "urban")
