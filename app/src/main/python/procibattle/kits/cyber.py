"""The cyber city kit (atlas layout "neon"): towers, low-rise shops, signs,
street props, hover vehicles, street tiles, skybridges and whole blocks.

Buildings sit on a 2 m grid (width and depth are counted in 2 m modules,
floors are 3 m) and stand on y = 0 with their front facing +z. Every building
carries sockets for recipes and kitbashing:

    roof                 the middle of the roof, facing up
    roof_fl/fr/bl/br     roof corners, 1.5 m in from the edges
    wall_<f|b|l|r>_low   on each face a third of the way up, facing out
    wall_<f|b|l|r>_high  two thirds of the way up
    corner_fl/fr/bl/br   on the vertical edges at mid-height, facing out diagonally
    door                 the street door, on the ground at the front

Signs are a separate part ("signs") and rooftop gear another ("roof"), so a
recipe can remove or restyle them. Signs, props and vehicles have a "base"
socket where they mount: on its back for wall signs, underneath for the rest,
so recipes can hang a sign on any wall socket. Standard library only.
"""

import math

from .. import assembly as asm
from .. import registry
from ..mesh import Mesh, box, cylinder, matmul, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from .kitbash import strut

LAYOUT = "neon"
TAU = 2 * math.pi
FLOOR = 3.0
GROUND = 4.5  # the street floor is taller
MODULE = 2.0
NEONS = ["neon_pink", "neon_cyan", "neon_green", "neon_yellow", "neon_purple", "neon_orange"]
SIGN_MATS = ["glyph_sign", "glyph_bar", "holo_ad", "led_ad", "ad_screen", "arrow_sign", "cross_sign"]
FACES = {"f": (0.0, 1.0), "b": (0.0, -1.0), "l": (-1.0, 0.0), "r": (1.0, 0.0)}


def rng_for(*key):
    return H.rng_for("cyber", *key)


def model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- pieces

def quad(m, c, r, u, w, h, mat, uv=(0.0, 0.0, 1.0, 1.0), both=False):
    """A w x h picture centred at c, spanning unit vectors r (right) and u (up),
    facing cross(r, u); both=True draws its back too (mirrored)."""
    n = (r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0])
    hw, hh = w / 2, h / 2
    pts = [tuple(c[i] - r[i] * hw - u[i] * hh for i in range(3)), tuple(c[i] + r[i] * hw - u[i] * hh for i in range(3)),
           tuple(c[i] + r[i] * hw + u[i] * hh for i in range(3)), tuple(c[i] - r[i] * hw + u[i] * hh for i in range(3))]
    u0, v0, u1, v1 = uv
    uvs = [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
    m.poly(pts, mat, outward=tuple(c[i] - n[i] for i in range(3)), uvs=uvs)
    if both:
        back = [pts[1], pts[0], pts[3], pts[2]]
        m.poly(back, mat, outward=tuple(c[i] + n[i] for i in range(3)), uvs=uvs)
    return m


def half(rng, vertical=True):
    """One of a two-sign tile's halves: (u0, v0, u1, v1)."""
    k = rng.randrange(2)
    return (k * 0.5, 0.0, k * 0.5 + 0.5, 1.0) if vertical else (0.0, k * 0.5, 1.0, k * 0.5 + 0.5)


def face_frame(face, w, d):
    """(point on the face's middle line at y = 0, outward normal, right) for a w x d box."""
    nx, nz = FACES[face]
    centre = (nx * w / 2, 0.0, nz * d / 2)
    return centre, (nx, 0.0, nz), (nz, 0.0, -nx)


def block(m, x0, z0, x1, z1, y0, y1, mat, cell, top="roof_tar", sides="fblr"):
    """A box of walls tiled in `cell` with a flat top."""
    H.walls(m, x0, z0, x1, z1, y0, y1, mat, cell, sides)
    if top:
        H.plane(m, (x0, y1, z1), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0),
                [(0, 0), (x1 - x0, 0), (x1 - x0, z1 - z0), (0, z1 - z0)], top, 2.0,
                inside=((x0 + x1) / 2, y1 - 1.0, (z0 + z1) / 2))
    return m


def ledge(m, w, d, y, mat="panel_dark", out=0.2, h=0.25):
    m.merge(box(w + 2 * out, h, d + 2 * out, mat, center=(0.0, y + h / 2, 0.0)))


def strip(m, a, b, mat, w=0.12):
    """A glowing tube or light strip from a to b."""
    m.merge(strut(a, b, w, mat))


def ac_unit(m, c, n, s=1.0):
    """A wall air-conditioner box on a wall facing n = (nx, nz)."""
    x, y, z = c
    m.merge(box(0.8 * s, 0.55 * s, 0.4 * s, {"default": "plastic_grey", "front": "vent"}),
            matmul(translate(x + n[0] * 0.2 * s, y, z + n[1] * 0.2 * s), rot_y(math.atan2(n[0], n[1]))))


def rooftop(m, rng, w, d, y, items=3):
    """Rooftop gear inside a w x d roof at height y: AC boxes, tanks, vents,
    antennas and dishes, kept apart."""
    placed = []
    for _ in range(items):
        for _try in range(10):
            x = rng.uniform(-w / 2 + 1.2, w / 2 - 1.2)
            z = rng.uniform(-d / 2 + 1.2, d / 2 - 1.2)
            if all(math.hypot(x - px, z - pz) > 2.0 for px, pz in placed):
                placed.append((x, z))
                kind = rng.pick(["ac", "ac", "tank", "vent", "antenna", "dish", "fan"])
                if kind == "ac":
                    m.merge(box(1.4, 1.0, 1.0, {"default": "galvanised", "top": "grille"}, center=(x, y + 0.5, z)))
                elif kind == "tank":
                    m.merge(cylinder(0.8, 0.8, 1.8, "galvanised", 10, "y", (x, y + 1.1, z)))
                    for sx in (-0.5, 0.5):
                        m.merge(box(0.12, 0.3, 1.2, "metal", center=(x + sx, y + 0.15, z)))
                elif kind == "vent":
                    m.merge(box(0.8, 1.2, 0.8, {"default": "metal", "front": "louvre"}, center=(x, y + 0.6, z)))
                elif kind == "antenna":
                    m.merge(cylinder(0.06, 0.02, 5.0, "metal", 6, "y", (x, y + 2.5, z)))
                    m.merge(sphere(0.12, "lamp_red", 3, 6, center=(x, y + 5.05, z)))
                elif kind == "dish":
                    m.merge(cylinder(0.06, 0.06, 0.9, "metal", 6, "y", (x, y + 0.45, z)))
                    m.merge(cylinder(0.7, 0.1, 0.3, "white_paint", 12, "z", (x, y + 1.1, z)))
                else:
                    m.merge(box(1.6, 0.5, 1.6, "galvanised", center=(x, y + 0.25, z)))
                    m.merge(cylinder(0.65, 0.65, 0.1, "grille", 12, "y", (x, y + 0.55, z)))
                break
    return m


def building_sockets(m, w, d, h, part="body"):
    """The sockets every building carries (see the module docstring)."""
    asm.add_socket(m, "roof", (0.0, h, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part, min(w, d) / 2)
    for name, sx, sz in (("fl", -1, 1), ("fr", 1, 1), ("bl", -1, -1), ("br", 1, -1)):
        asm.add_socket(m, f"roof_{name}", (sx * (w / 2 - 1.5), h, sz * (d / 2 - 1.5)), (0.0, 1.0, 0.0),
                       (0.0, 0.0, 1.0), part, 0.6)
        asm.add_socket(m, f"corner_{name}", (sx * w / 2, h / 2, sz * d / 2), (sx, 0.0, sz), (0.0, 1.0, 0.0), part, 0.5)
    for face in FACES:
        c, n, _ = face_frame(face, w, d)
        for level, frac in (("low", 1 / 3), ("high", 2 / 3)):
            asm.add_socket(m, f"wall_{face}_{level}", (c[0], h * frac, c[2]), n, (0.0, 1.0, 0.0), part, 1.0)
    asm.add_socket(m, "door", (0.0, 0.0, d / 2), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), part, 0.8)


def blade_sign(m, rng, c, n, h, w=0.9, mat="glyph_sign"):
    """A vertical sign standing out from a wall facing n at c (its top-middle
    on the wall), both faces lit, with a neon edge."""
    nx, nz = n
    r = (nx, 0.0, nz)  # the sign's faces look along the wall
    side = (nz, 0.0, -nx)
    mid = (c[0] + nx * (w / 2 + 0.1), c[1] - h / 2, c[2] + nz * (w / 2 + 0.1))
    uv = half(rng)
    for sgn in (1, -1):
        face = tuple(mid[i] + side[i] * sgn * 0.08 for i in range(3))
        quad(m, face, tuple(r[i] * sgn for i in range(3)), (0.0, 1.0, 0.0), w, h, mat, uv)
    m.merge(box(0.14, h, w, "panel_dark"), matmul(translate(*mid), rot_y(math.atan2(nz, -nx))))
    edge = rng.pick(NEONS)
    top = tuple(mid[i] + r[i] * w / 2 for i in range(3))
    strip(m, (top[0], mid[1] - h / 2, top[2]), (top[0], mid[1] + h / 2, top[2]), edge, 0.06)
    for k in (-1, 1):  # brackets
        y = mid[1] + k * h * 0.4
        strip(m, (c[0], y, c[2]), (c[0] + nx * 0.15, y, c[2] + nz * 0.15), "metal", 0.06)
    return m


def wall_sign(m, rng, c, n, w, h, mat=None):
    """A flat lit panel on a wall facing n, centred at c."""
    mat = mat or rng.pick(["glyph_bar", "led_ad", "ad_screen", "holo_ad"])
    nx, nz = n
    pos = (c[0] + nx * 0.12, c[1], c[2] + nz * 0.12)
    uv = half(rng, vertical=False) if mat in ("glyph_bar", "ad_screen") else (0.0, 0.0, 1.0, 1.0)
    quad(m, pos, (nz, 0.0, -nx), (0.0, 1.0, 0.0), w, h, mat, uv)
    m.merge(box(w + 0.15, h + 0.15, 0.1, "panel_dark"),
            matmul(translate(c[0] + nx * 0.06, c[1], c[2] + nz * 0.06), rot_y(math.atan2(nx, nz))))
    return m


def street_front(m, rng, w, d, gh, signs):
    """The ground floor: shopfronts, shutters, a door, neon bars and an awning."""
    bays = max(1, int(w // 4))
    bw = w / bays
    for k in range(bays):
        x = -w / 2 + bw * (k + 0.5)
        mat = rng.pick(["shopfront", "shopfront", "roll_shutter", "vending", "wall_tile"])
        if mat == "vending":
            for j in (-0.6, 0.6):
                m.merge(box(1.0, 2.0, 0.8, {"default": "panel_dark", "front": "vending"}, center=(x + j, 1.0, d / 2 + 0.4)))
            mat = "wall_tile"
        quad(m, (x, gh * 0.42, d / 2 + 0.02), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), bw - 0.3, gh * 0.8, mat)
        if rng.random() < signs:
            quad(m, (x, gh * 0.9, d / 2 + 0.25), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), bw - 0.4, 0.7, "glyph_bar",
                 half(rng, vertical=False))
        if rng.random() < 0.5:
            H.awning(m, x - bw / 2 + 0.2, x + bw / 2 - 0.2, d / 2, gh * 0.78, 1.0, 0.3, "panel_dark")
    strip(m, (-w / 2, gh - 0.1, d / 2 + 0.08), (w / 2, gh - 0.1, d / 2 + 0.08), rng.pick(NEONS), 0.08)


# --------------------------------------------------------------------------- towers

TOWERS = ["megablock", "residential", "corp_spire", "arcology", "stacked", "pagoda"]


def tower(variant="megablock", seed=0, floors=16, width=6, depth=5, signs=0.6):
    """A tower `floors` storeys over a taller street floor, width x depth 2 m modules."""
    rng = rng_for("tower", variant, seed)
    w, d = width * MODULE, depth * MODULE
    m = model(f"tower_{variant}_{seed}", "tower", floors=floors)
    body, sign, roof = Mesh(), Mesh(), Mesh()
    gh = GROUND
    with uv_density(2.0):
        block(body, -w / 2, -d / 2, w / 2, d / 2, 0.0, gh, "streaked_concrete", (4.0, gh), top=None)
        street_front(sign, rng, w, d, gh, signs)
        top = _shaft(body, sign, rng, variant, w, d, gh, floors, signs)
        _signs(sign, rng, variant, w, d, gh, top, signs)
        rooftop(roof, rng, *_roof_size(variant, w, d), top, rng.randint(2, 4) if variant != "pagoda" else 0)
    m.add("body", body)
    m.add("signs", sign, parent="body")
    m.add("roof", roof, parent="body")
    rw, rd = _roof_size(variant, w, d)
    building_sockets(m, w, d, top)
    for name, sx, sz in (("fl", -1, 1), ("fr", 1, 1), ("bl", -1, -1), ("br", 1, -1)):  # roof corners on the top block
        m.meta["sockets"][f"roof_{name}"]["pos"] = [sx * (rw / 2 - 1.5), top, sz * (rd / 2 - 1.5)]
    asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, top, d / 2))
    m.meta.update(height=round(top, 2), footprint=[w, d])
    return m


def _roof_size(variant, w, d):
    if variant == "arcology":
        return w * 0.45, d * 0.45
    if variant in ("corp_spire", "pagoda"):
        return w * 0.7, d * 0.7
    return w, d


def _facade(variant, rng):
    return {"megablock": "megablock", "residential": "night_windows", "corp_spire": rng.pick(["tower_glass",
            "mirror_glass"]), "arcology": "panel_cyber", "stacked": "megablock", "pagoda": "night_windows"}[variant]


FACADE_CELL = (8.0, 12.0)  # the window tiles hold 4 x 4 windows: 2 m bays, 3 m floors


def _shaft(body, sign, rng, variant, w, d, y0, floors, signs):
    """The tower above the street floor; returns the roof height."""
    mat = _facade(variant, rng)
    h = floors * FLOOR
    if variant == "corp_spire":
        top = y0 + h
        block(body, -w / 2, -d / 2, w / 2, d / 2, y0, top - 6, mat, FACADE_CELL, top=None)
        body.merge(box(w, 6.0, d, mat, center=(0.0, top - 3, 0.0), top=(0.7, 0.7)))
        H.plane(body, (-w * 0.35, top, d * 0.35), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0),
                [(0, 0), (w * 0.7, 0), (w * 0.7, d * 0.7), (0, d * 0.7)], "drone_pad", (w * 0.7, d * 0.7),
                inside=(0.0, top - 1, 0.0))
        for sx in (-1, 1):
            for sz in (-1, 1):
                strip(sign, (sx * w / 2, y0, sz * d / 2), (sx * w / 2, top - 6, sz * d / 2), "light_strip", 0.15)
        body.merge(cylinder(0.15, 0.03, 8.0, "chrome", 6, "y", (w * 0.25, top + 4.0, -d * 0.2)))
        return top
    if variant == "arcology":
        tiers = 3
        y = y0
        for t in range(tiers):
            f = 1.0 - t * 0.22
            th = h / tiers
            block(body, -w * f / 2, -d * f / 2, w * f / 2, d * f / 2, y, y + th,
                  mat if t % 2 == 0 else "tower_glass", FACADE_CELL)
            ledge(body, w * f, d * f, y + th - 0.3, "panel_dark", 0.3, 0.4)
            strip(sign, (-w * f / 2 - 0.3, y + th - 0.05, d * f / 2 + 0.3), (w * f / 2 + 0.3, y + th - 0.05,
                                                                            d * f / 2 + 0.3), rng.pick(NEONS), 0.1)
            y += th
        f = 1.0 - (tiers - 1) * 0.22
        body.merge(cylinder(0.2, 0.05, 10.0, "chrome", 6, "y", (0.0, y + 5.0, 0.0)))
        body.merge(sphere(0.3, "lamp_red", 3, 6, center=(0.0, y + 10.0, 0.0)))
        return y
    if variant == "stacked":
        y = y0
        while y < y0 + h - 0.1:
            bh = min(rng.choice([2, 3, 4]) * FLOOR, y0 + h - y)
            bw = w * rng.uniform(0.7, 1.0)
            bd = d * rng.uniform(0.7, 1.0)
            ox = rng.uniform(-(w - bw) / 2, (w - bw) / 2)
            oz = rng.uniform(-(d - bd) / 2, (d - bd) / 2)
            block(body, ox - bw / 2, oz - bd / 2, ox + bw / 2, oz + bd / 2, y, y + bh,
                  rng.pick(["megablock", "night_windows", "wall_tile", "streaked_concrete", "capsule"]), FACADE_CELL)
            for _ in range(rng.randint(1, 3)):
                face = rng.pick("fblr")
                c, n, r = face_frame(face, bw, bd)
                s = rng.uniform(-0.4, 0.4)
                ac_unit(body, (ox + c[0] + r[0] * s * bw, y + rng.uniform(0.5, bh - 0.8), oz + c[2] + r[2] * s * bd),
                        (n[0], n[2]))
            y += bh
        return y
    if variant == "pagoda":
        tiers = max(2, floors // 4)
        th = h / tiers
        y = y0
        for t in range(tiers):
            f = 1.0 - t * 0.5 / tiers
            block(body, -w * f / 2, -d * f / 2, w * f / 2, d * f / 2, y, y + th - 0.6, mat, FACADE_CELL, top=None)
            body.merge(box(w * f + 2.4, 0.6, d * f + 2.4, {"default": "panel_dark", "top": "roof_tar"},
                           center=(0.0, y + th - 0.3, 0.0), top=((w * f + 0.4) / (w * f + 2.4), (d * f + 0.4) / (d * f + 2.4))))
            e = rng.pick(["neon_pink", "neon_orange", "neon_cyan"])
            for sx, sz, tx, tz in ((-1, 1, 1, 1), (1, 1, 1, -1), (1, -1, -1, -1), (-1, -1, -1, 1)):
                a = (sx * (w * f / 2 + 1.2), y + th - 0.6, sz * (d * f / 2 + 1.2))
                b = (tx * (w * f / 2 + 1.2), y + th - 0.6, tz * (d * f / 2 + 1.2))
                strip(sign, a, b, e, 0.08)
            y += th
        body.merge(box(1.2, 4.0, 1.2, "panel_dark", center=(0.0, y + 2.0, 0.0), top=(0.1, 0.1)))
        return y
    # megablock and residential: one tall slab with ledges, AC units and balconies
    top = y0 + h
    block(body, -w / 2, -d / 2, w / 2, d / 2, y0, top, mat, FACADE_CELL)
    for k in range(0, floors, 4):
        ledge(body, w, d, y0 + k * FLOOR - 0.1, "streaked_concrete", 0.12, 0.2)
    ledge(body, w, d, top, "streaked_concrete", 0.15, 0.8)
    for face in "fblr":
        c, n, r = face_frame(face, w, d)
        span = w if face in "fb" else d
        for fl in range(floors):
            for bay in range(int(span // MODULE)):
                s = -span / 2 + (bay + 0.5) * MODULE
                y = y0 + fl * FLOOR
                p = (c[0] + r[0] * s, y, c[2] + r[2] * s)
                roll = rng.random()
                if variant == "megablock" and roll < 0.12:
                    ac_unit(body, (p[0], y + 0.4, p[2]), (n[0], n[2]))
                elif variant == "residential" and roll < 0.18 and face in "fb":
                    body.merge(box(1.8, 0.15, 0.9, "concrete"),
                               matmul(translate(p[0] + n[0] * 0.45, y + 0.05, p[2] + n[2] * 0.45),
                                      rot_y(math.atan2(n[0], n[2]))))
                    body.merge(box(1.8, 0.9, 0.06, "chainlink"),
                               matmul(translate(p[0] + n[0] * 0.88, y + 0.55, p[2] + n[2] * 0.88),
                                      rot_y(math.atan2(n[0], n[2]))))
    return top


def _signs(m, rng, variant, w, d, gh, top, signs):
    """Blade signs up the front corners and lit panels on the sides."""
    if signs <= 0:
        return
    for sx in (-1, 1):
        if rng.random() < signs:
            h = rng.uniform(4.0, min(9.0, top - gh - 1))
            y = gh + rng.uniform(h, min(top - 1, gh + 14))
            blade_sign(m, rng, (sx * (w / 2 - 0.6), y, d / 2), (0.0, 1.0), h, rng.uniform(0.8, 1.2))
    for face in ("l", "r"):
        if rng.random() < signs * 0.7 and variant not in ("pagoda",):
            c, n, _ = face_frame(face, w, d)
            pw = min(d - 1.0, rng.uniform(4.0, 8.0))
            y = rng.uniform(gh + 3, max(gh + 3.5, min(top - 4, gh + 20)))
            wall_sign(m, rng, (c[0], y, c[2]), (n[0], n[2]), pw, pw * rng.uniform(0.5, 0.8))


# --------------------------------------------------------------------------- low-rise

BUILDINGS = ["shop_row", "noodle_bar", "capsule_hotel", "clinic", "arcade", "garage"]


def building(variant="shop_row", seed=0, floors=2, width=5, signs=0.8):
    """A low-rise building: a street floor and up to `floors` - 1 more, 6 m deep."""
    rng = rng_for("building", variant, seed)
    w, d = width * MODULE, 6.0
    m = model(f"building_{variant}_{seed}", "building", floors=floors)
    body, sign, roof = Mesh(), Mesh(), Mesh()
    gh = GROUND
    top = gh + (floors - 1) * FLOOR
    upper = {"shop_row": "night_windows", "noodle_bar": "wall_tile", "capsule_hotel": "capsule", "clinic": "wall_tile",
             "arcade": "panel_cyber", "garage": "streaked_concrete"}[variant]
    with uv_density(2.0):
        block(body, -w / 2, -d / 2, w / 2, d / 2, 0.0, gh, "streaked_concrete", (4.0, gh), top=None, sides="blr")
        block(body, -w / 2, -d / 2, w / 2, d / 2, gh, top, upper, FACADE_CELL if upper == "night_windows" else 4.0,
              sides="fblr")
        H.flat_roof(body, -w / 2, -d / 2, w / 2, d / 2, top, "roof_tar", 0.6, "streaked_concrete", "concrete")
        front = {"garage": "garage_door", "arcade": "shopfront", "clinic": "shopfront", "noodle_bar": "shopfront",
                 "capsule_hotel": "capsule", "shop_row": None}[variant]
        if front is None:
            street_front(sign, rng, w, d, gh, signs)
        else:
            quad(body, (0.0, gh / 2, d / 2), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), w, gh, "streaked_concrete")
            bays = max(1, int(w // 4))
            for k in range(bays):  # one picture per 4 m bay, so nothing stretches
                x = -w / 2 + w / bays * (k + 0.5)
                quad(sign, (x, gh * 0.42, d / 2 + 0.02), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), w / bays - 0.4, gh * 0.8,
                     front)
        _shopfront_extras(body, sign, rng, variant, w, d, gh, top, signs)
        rooftop(roof, rng, w, d, top, rng.randint(1, 3))
    m.add("body", body)
    m.add("signs", sign, parent="body")
    m.add("roof", roof, parent="body")
    building_sockets(m, w, d, top)
    asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, top, d / 2))
    m.meta.update(height=round(top, 2), footprint=[w, d])
    return m


def _shopfront_extras(body, sign, rng, variant, w, d, gh, top, signs):
    if variant == "noodle_bar":
        H.awning(body, -w / 2 + 0.3, w / 2 - 0.3, d / 2, gh * 0.72, 1.4, 0.35, "panel_dark")
        quad(sign, (w / 2 - 1.3, 1.6, d / 2 + 0.05), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 1.6, 2.0, "menu_board")
        for k in range(5):  # paper lanterns
            x = -w / 2 + 1.0 + k * (w - 2.0) / 4
            sign.merge(sphere(0.22, "lamp_red", 4, 8, center=(x, gh * 0.72 - 0.25, d / 2 + 1.2), stretch=(1, 1.3, 1)))
    elif variant == "clinic":
        wall_sign(sign, rng, (0.0, gh + 1.2 if top > gh + 1 else gh * 0.9, d / 2), (0.0, 1.0), 1.6, 1.6, "cross_sign")
    elif variant == "arcade":
        for sx in (-1, 1):
            strip(sign, (sx * (w / 2 - 0.2), 0.0, d / 2 + 0.1), (sx * (w / 2 - 0.2), top, d / 2 + 0.1),
                  rng.pick(NEONS), 0.12)
        if top > gh + 1:
            wall_sign(sign, rng, (0.0, (gh + top) / 2, d / 2), (0.0, 1.0), w - 1.5, top - gh - 0.8, "led_ad")
    elif variant == "garage":
        quad(sign, (0.0, gh + 0.5 if top > gh + 1 else gh - 0.5, d / 2 + 0.05), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0),
             w * 0.6, 0.6, "hazard")
    if rng.random() < signs and top > gh + 2:
        blade_sign(sign, rng, (w / 2 - 0.5, top - 0.3, d / 2), (0.0, 1.0), min(4.0, top - 1.0), 0.8)
    for _ in range(rng.randint(0, 3)):  # cables sagging off the roof line
        x = rng.uniform(-w / 2 + 0.5, w / 2 - 0.5)
        body.merge(strut((x, top - 0.2, d / 2 + 0.05), (x + rng.uniform(-1, 1), gh + 0.3, d / 2 + 0.05), 0.08, "cable"))


# --------------------------------------------------------------------------- signs

SIGNS = ["blade", "bar", "screen", "holo", "arrow", "cross", "billboard"]


def sign(variant="blade", seed=0, width=1.0, height=4.0):
    """A sign with its mount ("base" socket) at the back, facing +z (screens,
    bars) or standing out from the wall (blades). A billboard stands on its
    base underneath instead; a holo spins."""
    rng = rng_for("sign", variant, seed)
    m = model(f"sign_{variant}_{seed}", "sign")
    body = Mesh()
    w, h = width, height
    if variant == "blade":
        blade_sign(body, rng, (0.0, h, 0.0), (0.0, 1.0), h, w)
        asm.add_socket(m, "base", (0.0, h / 2, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.3)
    elif variant in ("bar", "screen", "arrow", "cross"):
        mat = {"bar": "glyph_bar", "screen": rng.pick(["led_ad", "ad_screen", "data_wall"]), "arrow": "arrow_sign",
               "cross": "cross_sign"}[variant]
        hh = {"bar": w * 0.3, "arrow": w * 0.5, "cross": w}.get(variant, h)
        wall_sign(body, rng, (0.0, hh / 2, 0.0), (0.0, 1.0), w * (1 if variant != "screen" else 1.6), hh, mat)
        asm.add_socket(m, "base", (0.0, hh / 2, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.3)
    elif variant == "billboard":
        bw, bh = 4.0 * w, 2.0 * w
        for sx in (-1, 1):
            body.merge(box(0.2, h, 0.2, "metal", center=(sx * bw * 0.3, h / 2, -0.3)))
        strip(body, (-bw * 0.3, h * 0.5, -0.3), (bw * 0.3, h * 0.5, -0.3), "metal", 0.12)
        wall_sign(body, rng, (0.0, h + bh / 2, -0.1), (0.0, 1.0), bw, bh, rng.pick(["billboard", "led_ad", "ad_screen"]))
        body.merge(box(bw, 0.1, 0.8, "tread_plate", center=(0.0, h - 0.05, 0.1)))
        for k in range(3):
            body.merge(strut((-bw / 3 + k * bw / 3, h, 0.5), (-bw / 3 + k * bw / 3, h + 0.3, 0.8), 0.06, "lamp_white"))
        asm.add_socket(m, "base", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.5)
    else:  # holo: a projector puck with a spinning hologram above
        body.merge(cylinder(0.5 * w, 0.4 * w, 0.3, "panel_dark", 12, "y", (0.0, 0.15, 0.0)))
        body.merge(cylinder(0.3 * w, 0.3 * w, 0.04, "thruster", 12, "y", (0.0, 0.32, 0.0)))
        holo = Mesh()
        for k in range(2):
            a = k * math.pi / 2
            quad(holo, (0.0, h / 2, 0.0), (math.cos(a), 0.0, math.sin(a)), (0.0, 1.0, 0.0), w * 1.2, h * 0.85,
                 "holo_ad", both=True)
        m.add("body", body)
        m.add("holo", holo, (0.0, 0.35, 0.0), parent="body")
        H.joint(m, "holo", "y", 0.0, TAU, spin=TAU)
        asm.add_socket(m, "base", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.4)
        return m
    m.add("body", body)
    return m


# --------------------------------------------------------------------------- props

PROPS = ["vending", "holo_kiosk", "steam_vent", "ac_unit", "antenna", "dish", "bollard", "barrier", "trash",
         "food_cart", "bench", "street_lamp", "camera", "drone_pad", "water_tank", "generator", "cable_pole"]


def prop(variant="vending", seed=0):
    """Street and rooftop props, standing on their "base" socket at the origin."""
    rng = rng_for("prop", variant, seed)
    m = model(f"prop_{variant}_{seed}", "prop")
    b = Mesh()
    extra = None
    if variant == "vending":
        b.merge(box(1.0, 2.0, 0.8, {"default": rng.pick(["paint_red", "paint_blue", "paint_white", "panel_dark"]),
                                    "front": "vending"}, center=(0.0, 1.0, 0.0)))
        b.merge(box(1.0, 0.08, 0.1, rng.pick(NEONS), center=(0.0, 2.05, 0.4)))
    elif variant == "holo_kiosk":
        b.merge(box(0.9, 1.1, 0.6, {"default": "panel_cyber", "top": "screen"}, center=(0.0, 0.55, 0.0)))
        extra = Mesh()
        quad(extra, (0.0, 0.9, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 1.1, 1.6, "holo_ad", both=True)
    elif variant == "steam_vent":
        b.merge(box(1.2, 0.1, 1.2, "grate", center=(0.0, 0.05, 0.0)))
        for k in range(3):
            b.merge(sphere(0.35 + k * 0.15, "plastic_grey", 3, 6, center=(0.0, 0.4 + k * 0.5, 0.0)))
    elif variant == "ac_unit":
        b.merge(box(1.4, 1.0, 1.0, {"default": "galvanised", "top": "grille", "front": "vent"}, center=(0.0, 0.5, 0.0)))
        extra = cylinder(0.4, 0.4, 0.05, "grille", 10, "y", (0.0, 0.0, 0.0))
    elif variant == "antenna":
        b.merge(cylinder(0.08, 0.03, 6.0, "metal", 6, "y", (0.0, 3.0, 0.0)))
        for k in range(4):
            y = 2.5 + k * 0.8
            b.merge(box(1.4 - k * 0.3, 0.04, 0.04, "metal", center=(0.0, y, 0.0)))
        b.merge(sphere(0.12, "lamp_red", 3, 6, center=(0.0, 6.05, 0.0)))
    elif variant == "dish":
        b.merge(cylinder(0.08, 0.08, 1.2, "metal", 6, "y", (0.0, 0.6, 0.0)))
        extra = cylinder(0.9, 0.12, 0.35, "white_paint", 14, "z", (0.0, 0.0, 0.1))
        extra.merge(cylinder(0.03, 0.03, 0.8, "metal", 4, "z", (0.0, 0.0, 0.5)))
    elif variant == "bollard":
        b.merge(cylinder(0.14, 0.12, 0.9, "gunmetal", 8, "y", (0.0, 0.45, 0.0)))
        b.merge(cylinder(0.145, 0.145, 0.08, rng.pick(NEONS), 8, "y", (0.0, 0.75, 0.0)))
    elif variant == "barrier":
        b.merge(box(2.4, 0.9, 0.4, {"default": "concrete", "front": "hazard", "back": "hazard"}, center=(0.0, 0.45, 0.0),
                    top=(1.0, 0.5)))
        b.merge(box(2.0, 0.06, 0.42, "lane_glow", center=(0.0, 0.7, 0.0)))
    elif variant == "trash":
        b.merge(box(1.2, 1.1, 0.8, {"default": "paint_black", "top": "plastic_grey"}, center=(0.0, 0.55, 0.0)))
        for k in range(3):
            b.merge(sphere(0.3, "plastic_grey", 3, 6, center=(rng.uniform(-0.8, 0.8), 0.25, rng.uniform(0.5, 0.9))))
    elif variant == "food_cart":
        b.merge(box(1.8, 0.9, 0.9, {"default": "chrome", "front": "menu_board"}, center=(0.0, 0.75, 0.0)))
        for sx in (-0.7, 0.7):
            b.merge(cylinder(0.25, 0.25, 0.08, "tyre", 10, "z", (sx, 0.25, 0.48)))
        for sx in (-0.85, 0.85):
            b.merge(cylinder(0.03, 0.03, 1.1, "metal", 4, "y", (sx, 1.75, 0.0)))
        b.merge(box(2.2, 0.08, 1.3, "panel_dark", center=(0.0, 2.3, 0.0)))
        strip(b, (-1.1, 2.24, 0.66), (1.1, 2.24, 0.66), rng.pick(NEONS), 0.05)
        b.merge(cylinder(0.25, 0.22, 0.3, "metal", 10, "y", (0.4, 1.35, 0.0)))
    elif variant == "bench":
        b.merge(box(2.0, 0.1, 0.5, "panel_dark", center=(0.0, 0.45, 0.0)))
        b.merge(box(2.0, 0.5, 0.08, "panel_dark", center=(0.0, 0.75, -0.22)))
        for sx in (-0.8, 0.8):
            b.merge(box(0.1, 0.45, 0.45, "gunmetal", center=(sx, 0.22, 0.0)))
        b.merge(box(1.9, 0.04, 0.04, rng.pick(NEONS), center=(0.0, 0.39, 0.24)))
    elif variant == "street_lamp":
        b.merge(cylinder(0.12, 0.08, 6.0, "gunmetal", 8, "y", (0.0, 3.0, 0.0)))
        b.merge(strut((0.0, 5.8, 0.0), (0.0, 6.2, 1.6), 0.1, "gunmetal"))
        b.merge(box(0.3, 0.1, 1.2, "lamp_white", center=(0.0, 6.15, 1.5)))
        strip(b, (0.0, 0.4, 0.13), (0.0, 5.5, 0.13), rng.pick(["neon_cyan", "neon_pink"]), 0.05)
    elif variant == "camera":
        b.merge(box(0.12, 0.6, 0.12, "gunmetal", center=(0.0, 0.3, 0.0)))
        extra = box(0.25, 0.22, 0.5, {"default": "paint_white", "front": "screen"}, center=(0.0, 0.0, 0.15))
        extra.merge(sphere(0.04, "lamp_red", 2, 6, center=(0.08, 0.1, 0.42)))
    elif variant == "drone_pad":
        b.merge(box(3.0, 0.2, 3.0, {"default": "gunmetal", "top": "drone_pad"}, center=(0.0, 0.1, 0.0)))
        for sx in (-1.45, 1.45):
            for sz in (-1.45, 1.45):
                b.merge(sphere(0.06, "lamp_green", 2, 6, center=(sx, 0.22, sz)))
    elif variant == "water_tank":
        b.merge(cylinder(1.0, 1.0, 2.4, "galvanised", 12, "y", (0.0, 1.6, 0.0)))
        b.merge(cylinder(1.05, 0.1, 0.4, "galvanised", 12, "y", (0.0, 3.0, 0.0)))
        for sx in (-0.7, 0.7):
            for sz in (-0.7, 0.7):
                b.merge(box(0.1, 0.4, 0.1, "metal", center=(sx, 0.2, sz)))
    elif variant == "generator":
        b.merge(box(2.0, 1.2, 1.1, {"default": "paint_yellow", "front": "vent", "back": "decal_marks"},
                    center=(0.0, 0.6, 0.0)))
        b.merge(cylinder(0.1, 0.1, 0.8, "metal", 6, "y", (0.7, 1.5, -0.3)))
        b.merge(strut((-1.0, 0.3, 0.3), (-1.6, 0.0, 0.8), 0.08, "cable"))
    elif variant == "cable_pole":
        b.merge(cylinder(0.14, 0.1, 7.0, "gunmetal", 8, "y", (0.0, 3.5, 0.0)))
        b.merge(box(2.0, 0.12, 0.12, "gunmetal", center=(0.0, 6.6, 0.0)))
        for sx in (-0.9, 0.9):
            b.merge(strut((sx, 6.6, 0.0), (sx * 1.1, 4.5, 1.5), 0.05, "cable"))
            b.merge(strut((sx, 6.6, 0.0), (sx * 1.1, 4.8, -1.5), 0.05, "cable"))
        b.merge(box(0.5, 0.7, 0.35, {"default": "galvanised", "front": "hazard"}, center=(0.0, 4.0, 0.2)))
    else:
        raise ValueError(f"unknown prop {variant!r}")
    m.add("body", b)
    if variant == "camera":
        m.add("head", extra, (0.0, 0.65, 0.0), parent="body")
        H.joint(m, "head", "y", -1.0, 1.0)
    elif variant == "ac_unit":
        m.add("fan", extra, (0.0, 1.02, 0.0), parent="body")
        H.joint(m, "fan", "y", 0.0, TAU, spin=TAU)
    elif variant == "dish":
        m.add("dish", extra, (0.0, 1.3, 0.0), (-0.5, 0.0, 0.0), parent="body")
        H.joint(m, "dish", "y", -0.6, 0.6)
    elif variant == "holo_kiosk":
        m.add("holo", extra, (0.0, 1.15, 0.0), parent="body")
        H.joint(m, "holo", "y", 0.0, TAU, spin=TAU)
    asm.add_socket(m, "base", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.4)
    top = m.world_mesh().bounds()[1][1]
    asm.add_socket(m, "top", (0.0, top, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.3)
    return m


# --------------------------------------------------------------------------- vehicles

VEHICLES = ["hover_car", "hover_taxi", "hover_bike", "cargo_van", "delivery_drone", "med_hover", "police_hover",
            "fire_hover"]
PAINTS = ["car_red", "car_blue", "car_white", "car_black", "car_silver", "car_yellow", "panel_dark", "carbon"]


def _squircle(cx, cy, z, rx, ry, sides=16, k=0.55):
    """A rounded-rectangle ring about z (k < 1 squares it off)."""
    pts = []
    for i in range(sides):
        a = TAU * (i + 0.5) / sides
        c, sn = math.cos(a), math.sin(a)
        pts.append((cx + rx * math.copysign(abs(c) ** k, c), cy + ry * math.copysign(abs(sn) ** k, sn), z))
    return pts


def _hover_body(hull, L, W, H, paint, glow, pods=True):
    """A hover car's streamlined body: rounded sections lofted nose to tail,
    lamp strips set on its nose and tail, glowing skirts and (`pods`) a
    thruster nacelle at each corner."""
    from ..mesh import loft
    from .vehicles import _pane
    st = [(-0.5, 0.42, 0.55, 0.5), (-0.46, 0.49, 0.85, 0.48), (-0.3, 0.5, 1.0, 0.5), (0.2, 0.5, 1.0, 0.5),
          (0.38, 0.47, 0.82, 0.45), (0.5, 0.36, 0.42, 0.36)]
    # (z along the length, half width and height as shares of W and H, centre height)
    rings = [_squircle(0.0, H * yc, z * L, W * kx, H * ky * 0.5) for z, kx, ky, yc in st]
    hull.merge(loft(rings, paint))
    z_f, z_b = L * 0.5, -L * 0.5
    for sx in (-1, 1):  # lamps: a slit each side of the nose, a light bar across the tail
        hull.merge(_pane([(sx * W * 0.08, H * 0.36, z_f), (sx * W * 0.34, H * 0.36, z_f - 0.02),
                          (sx * W * 0.34, H * 0.46, z_f - 0.02), (sx * W * 0.08, H * 0.46, z_f)][::sx],
                         "lamp_white", (0.0, 0.0, 1.0)))
    hull.merge(_pane([(W * 0.34, H * 0.42, z_b), (-W * 0.34, H * 0.42, z_b), (-W * 0.34, H * 0.52, z_b),
                      (W * 0.34, H * 0.52, z_b)], "lamp_red", (0.0, 0.0, -1.0)))
    for sx in (-1, 1):  # a glowing skirt under each side, a crease line along it
        hull.merge(box(0.08, 0.06, L * 0.7, glow, center=(sx * W * 0.47, H * 0.04, 0.0)))
        hull.merge(box(0.03, 0.03, L * 0.62, "panel_dark", center=(sx * (W * 0.5 + 0.006), H * 0.55, 0.02)))
    if pods:
        for sx in (-1, 1):
            for sz in (-1, 1):
                c = (sx * W * 0.5, H * 0.25, sz * L * 0.3)
                hull.merge(cylinder(0.2, 0.17, 0.5, "panel_dark", 12, "z", c, cap_mats=("thruster", "panel_dark")))
                hull.merge(cylinder(0.15, 0.15, 0.04, "thruster", 12, "y", (c[0], c[1] - 0.2, c[2])))
                hull.merge(cylinder(0.205, 0.205, 0.06, paint, 12, "z", (c[0], c[1], c[2] + 0.12)))
    else:
        for sz in (-1, 1):
            hull.merge(cylinder(0.35, 0.3, 0.12, "thruster", 12, "y", (0.0, 0.0, sz * L * 0.32)))


def _canopy(hull, zc, length, w, base, h, roof):
    """A glass bubble canopy on the body: rounded rings lofted front to back
    with a painted roof strip over its crown."""
    from ..mesh import loft
    st = [(-0.5, 0.75, 0.05), (-0.32, 0.95, 0.75), (0.0, 1.0, 1.0), (0.22, 0.95, 0.85), (0.5, 0.75, 0.05)]
    rings = []
    for z, kx, ky in st:
        ring = []
        for i in range(9):
            a = math.pi * i / 8
            c, sn = math.cos(a), math.sin(a)
            ring.append((w / 2 * kx * math.copysign(abs(c) ** 0.7, c), base - 0.02 + h * ky * sn ** 0.7,
                         zc + z * length))
        rings.append(ring)
    hull.merge(loft(rings, "glass"))
    roof_rings = []
    for z, kx, ky in st[1:4]:
        roof_rings.append([(x * 0.55, y + 0.012, zz) for x, y, zz in
                           [(w / 2 * kx * math.copysign(abs(math.cos(a)) ** 0.7, math.cos(a)),
                             base - 0.02 + h * ky * math.sin(a) ** 0.7, zc + z * length)
                            for a in (math.pi * 0.3, math.pi * 0.5, math.pi * 0.7)]])
    for a, b in zip(roof_rings, roof_rings[1:]):
        for i in range(2):
            hull.poly([a[i], a[i + 1], b[i + 1], b[i]], roof, outward=(0.0, base - 1.0, zc))


def vehicle(variant="hover_car", seed=0, hover=0.6):
    """Hover vehicles floating `hover` metres up (the "hull" part bobs), with
    glowing thrusters underneath; the drone's rotors spin. The emergency
    ones: med_hover (a white box ambulance, green bands), police_hover (a
    black and white cruiser), fire_hover (a red heavy lifter with a water
    cannon on a turret); each with a lightbar."""
    rng = rng_for("vehicle", variant, seed)
    m = model(f"vehicle_{variant}_{seed}", "vehicle")
    hull = Mesh()
    paint = "taxi" if variant == "hover_taxi" else rng.pick(PAINTS)
    paint = {"med_hover": "paint_white", "police_hover": "paint_black", "fire_hover": "car_red"}.get(variant, paint)
    glow = rng.pick(["thruster", "neon_cyan", "neon_pink", "neon_purple"])
    rotors = []
    if variant in ("hover_car", "hover_taxi"):
        L, W = 4.4, 1.9
        _hover_body(hull, L, W, 0.62, paint, glow)
        _canopy(hull, -0.15, L * 0.52, W * 0.78, 0.6, 0.58, paint)
        if variant == "hover_taxi":
            hull.merge(box(0.6, 0.18, 0.3, {"default": "paint_black", "front": "lamp_amber"}, center=(0.0, 1.25, -0.1)))
    elif variant == "hover_bike":
        L = 2.4
        hull.merge(box(0.5, 0.45, L * 0.7, paint, center=(0.0, 0.45, 0.0), top=(0.8, 0.7)))
        hull.merge(box(0.35, 0.12, 0.7, "carbon", center=(0.0, 0.72, -0.25)))
        hull.merge(box(0.4, 0.35, 0.3, {"default": paint, "front": "glass"}, center=(0.0, 0.85, 0.65), shift=(0.0, -0.1)))
        for sz in (-1, 1):
            hull.merge(cylinder(0.35, 0.35, 0.22, "panel_dark", 12, "x", (0.0, 0.3, sz * L * 0.36)))
            hull.merge(cylinder(0.3, 0.3, 0.24, glow, 12, "x", (0.0, 0.3, sz * L * 0.36)))
    elif variant == "cargo_van":
        L, W = 6.0, 2.3
        hull.merge(box(W, 2.2, L * 0.7, {"default": paint, "back": "roll_shutter"}, center=(0.0, 1.2, -L * 0.15)))
        hull.merge(box(W, 1.4, L * 0.3, {"default": paint, "front": "glass"}, center=(0.0, 0.8, L * 0.35),
                       top=(1.0, 0.6), shift=(0.0, -0.2)))
        hull.merge(box(W + 0.02, 0.5, L * 0.5, "decal_marks", center=(0.0, 1.4, -L * 0.15)))
        for sx in (-1, 1):
            for sz in (-1, 1):
                hull.merge(cylinder(0.4, 0.35, 0.14, "thruster", 10, "y", (sx * 0.7, 0.05, sz * L * 0.3)))
        hull.merge(box(W * 0.8, 0.15, 0.05, "lamp_white", center=(0.0, 0.6, L / 2)))
    elif variant == "delivery_drone":
        hull.merge(box(0.6, 0.25, 0.6, {"default": paint, "top": "panel_cyber"}, center=(0.0, 0.5, 0.0)))
        hull.merge(box(0.45, 0.4, 0.45, {"default": "crate", "top": "crate"}, center=(0.0, 0.18, 0.0)))
        for k in range(4):
            a = math.pi / 4 + k * math.pi / 2
            tip = (math.cos(a) * 0.8, 0.6, math.sin(a) * 0.8)
            hull.merge(strut((0.0, 0.55, 0.0), tip, 0.06, "carbon"))
            hull.merge(cylinder(0.08, 0.08, 0.12, "gunmetal", 6, "y", tip))
            rotors.append(tip)
    elif variant in ("med_hover", "police_hover", "fire_hover"):
        L, W = {"med_hover": (5.6, 2.2), "police_hover": (4.6, 1.95), "fire_hover": (7.4, 2.6)}[variant]
        tall = variant != "police_hover"
        if tall:     # a box body behind a short cab
            hull.merge(box(W, 2.0, L * 0.66, {"default": paint, "back": "roll_shutter"},
                           center=(0.0, 1.1, -L * 0.17)))
            hull.merge(box(W, 1.3, L * 0.34, {"default": paint, "front": "glass"}, center=(0.0, 0.75, L * 0.33),
                           top=(1.0, 0.6), shift=(0.0, -0.2)))
        else:
            _hover_body(hull, L, W, 0.62, paint, glow, pods=False)
            _canopy(hull, -0.15, L * 0.52, W * 0.78, 0.6, 0.58, "paint_white")
        band = {"med_hover": "neon_green", "police_hover": "paint_blue", "fire_hover": "paint_yellow"}[variant]
        for sx in (-1, 1):
            hull.merge(box(0.02, 0.12 if not tall else 0.18, L * (0.9 if tall else 0.7), band,
                           center=(sx * (W / 2 + (0.012 if tall else 0.03)), 0.55 if tall else 0.22, 0.0)))
            hull.merge(box(0.12, 0.08, L * 0.8, glow, center=(sx * W / 2, 0.06, 0.0)))
        top = 2.1 if tall else 1.15
        z = L * 0.1 if tall else -0.15
        lamps = ("lamp_red", "neon_cyan") if variant == "police_hover" else ("lamp_red", "lamp_white")
        hull.merge(box(W * 0.7, 0.06, 0.3, "gunmetal", center=(0.0, top + 0.03, z)))
        for k in range(4):
            hull.merge(box(W * 0.16, 0.12, 0.26, lamps[k // 2], center=(-W * 0.26 + k * W * 0.175, top + 0.12, z)))
        hull.merge(box(W * 0.8, 0.12, 0.05, "lamp_white", center=(0.0, 0.42, L / 2)))
        hull.merge(box(W * 0.9, 0.1, 0.05, "lamp_red", center=(0.0, 0.45, -L / 2)))
        for sx in (-1, 1):
            for sz in (-1, 1):
                hull.merge(cylinder(0.4, 0.35, 0.14, "thruster", 10, "y", (sx * W * 0.3, 0.0, sz * L * 0.3)))
        if variant == "fire_hover":    # the water cannon on its turret, hose reels down the sides
            hull.merge(cylinder(0.5, 0.5, 0.3, "gunmetal", 10, "y", (0.0, 2.25, -L * 0.25)))
            hull.merge(cylinder(0.12, 0.08, 1.6, "chrome", 8, "z", (0.0, 2.55, -L * 0.25 + 0.8)))
            for sx in (-1, 1):
                hull.merge(cylinder(0.35, 0.35, 0.25, "hose", 10, "x", (sx * (W / 2 + 0.12), 1.2, -L * 0.3)))
        elif variant == "med_hover":
            for sx in (-1, 1):
                hull.merge(box(0.02, 0.5, 0.5, "neon_green", center=(sx * (W / 2 + 0.012), 1.4, -L * 0.2)))
    else:
        raise ValueError(f"unknown vehicle {variant!r}")
    m.add("body", Mesh())
    m.add("hull", hull, (0.0, hover, 0.0), parent="body")
    H.joint(m, "hull", "y", -0.08, 0.08, kind="slide")
    for k, tip in enumerate(rotors):
        blade = box(0.7, 0.015, 0.07, "carbon")
        blade.merge(box(0.07, 0.015, 0.7, "carbon"))
        m.add(f"rotor_{k}", blade, (tip[0], tip[1] + 0.08, tip[2]), parent="hull")
        H.joint(m, f"rotor_{k}", "y", 0.0, TAU, spin=TAU * (1 if k % 2 else -1))
    asm.add_socket(m, "base", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.5)
    asm.add_socket(m, "roof", (0.0, m.world_mesh().bounds()[1][1], 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "hull", 0.4)
    return m


def vehicle_clips(variant, seed):
    return asm.joint_clips(lambda: vehicle(variant, seed), 8, 8, "hover")


def prop_clips(variant, seed):
    return asm.joint_clips(lambda: prop(variant, seed), 8, 8, "work")


def sign_clips(variant, seed):
    return asm.joint_clips(lambda: sign(variant, seed), 8, 8, "spin")


# --------------------------------------------------------------------------- street tiles

STREETS = ["straight", "crossing", "t_junction", "plaza", "alley"]
TILE = 8.0
WALK = 1.5  # sidewalk width
KERB = 0.15


def street(variant="straight", seed=0):
    """An 8 m street tile centred on the origin, its road along z: wet
    asphalt, glowing lane lines, raised wet sidewalks and drains.
    meta["connects"] lists the sides the road leaves by (n, s, e, w)."""
    rng = rng_for("street", variant, seed)
    m = model(f"street_{variant}_{seed}", "street")
    b = Mesh()
    h = TILE / 2
    road = {"straight": "ns", "crossing": "nsew", "t_junction": "nse", "plaza": "", "alley": "ns"}[variant]
    with uv_density(4.0):
        if variant in ("plaza",):
            H.floor_slab(b, -h, -h, h, h, -0.2, KERB, "kerb", "wet_paving", 2.0)
            b.merge(box(2.0, 0.6, 2.0, {"default": "panel_dark", "top": "grate"}, center=(0.0, KERB + 0.3, 0.0)))
            strip(b, (-1.0, KERB + 0.62, 1.01), (1.0, KERB + 0.62, 1.01), rng.pick(NEONS), 0.06)
        else:
            H.floor_slab(b, -h, -h, h, h, -0.2, 0.0, "kerb", "wet_asphalt" if variant != "alley" else "wet_paving", 4.0)
            walk = WALK if variant != "alley" else 0.8
            for side, (x0, z0, x1, z1) in (("w", (-h, -h, -h + walk, h)), ("e", (h - walk, -h, h, h))):
                if side in road:
                    continue
                H.floor_slab(b, x0, z0, x1, z1, 0.0, KERB, "kerb", "wet_paving", 2.0)
            for side, (x0, z0, x1, z1) in (("n", (-h, -h, h, -h + walk)), ("s", (-h, h - walk, h, h))):
                if side in road:
                    continue
                H.floor_slab(b, x0, z0, x1, z1, 0.0, KERB, "kerb", "wet_paving", 2.0)
            if variant != "alley":
                for k in range(4):  # dashed glowing centre line
                    z = -h + 1.0 + k * 2.0
                    if variant == "straight" or abs(z) > 2.5:
                        b.merge(box(0.12, 0.02, 1.0, "lane_glow", center=(0.0, 0.01, z)))
                if "e" in road:
                    for k in range(4):
                        x = -h + 1.0 + k * 2.0
                        if abs(x) > 2.5:
                            b.merge(box(1.0, 0.02, 0.12, "lane_glow", center=(x, 0.01, 0.0)))
                if variant == "crossing":
                    for k in range(5):
                        b.merge(box(0.4, 0.02, 1.4, "road_white", center=(-2.0 + k * 0.8, 0.01, 2.9)))
            else:
                b.merge(box(0.6, 0.02, TILE, "grate", center=(0.0, 0.01, 0.0)))
            b.merge(box(0.8, 0.02, 0.4, "grate", center=(h - WALK - 0.5, 0.01, rng.uniform(-3, 3))))
    m.add("body", b)
    m.meta.update(connects=sorted(road), footprint=[TILE, TILE])
    return m


# --------------------------------------------------------------------------- walkways

WALKWAYS = ["skybridge", "rail", "pipe_run", "stairs"]


def walkway(variant="skybridge", seed=0, length=12.0):
    """Runs along +x from end_a (the origin) to end_b (length, 0, 0) for
    chaining between buildings: a glazed skybridge, a maglev rail on its
    beam, a run of pipes and cables, or a stair tower (length = its height)."""
    rng = rng_for("walkway", variant, seed)
    m = model(f"walkway_{variant}_{seed}", "walkway", length=length)
    b = Mesh()
    L = length
    if variant == "skybridge":
        b.merge(box(L, 0.4, 3.0, {"default": "panel_dark", "top": "tread_plate"}, center=(L / 2, 0.2, 0.0)))
        b.merge(box(L, 0.3, 3.0, "panel_dark", center=(L / 2, 3.15, 0.0)))
        for sz in (-1, 1):
            H.plane(b, (0.0, 0.4, sz * 1.5), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), [(0, 0), (L, 0), (L, 2.6), (0, 2.6)],
                    "tower_glass", (4.0, 2.6), inside=(L / 2, 1.5, 0.0))
            strip(b, (0.0, 0.45, sz * 1.55), (L, 0.45, sz * 1.55), rng.pick(NEONS), 0.06)
        for k in range(int(L // 3) + 1):
            for sz in (-1, 1):
                b.merge(box(0.12, 2.6, 0.12, "gunmetal", center=(min(k * 3.0, L), 1.7, sz * 1.5)))
    elif variant == "rail":
        b.merge(box(L, 0.9, 1.4, {"default": "concrete", "top": "panel_dark"}, center=(L / 2, -0.45, 0.0)))
        for sz in (-0.5, 0.5):
            b.merge(box(L, 0.15, 0.2, "chrome", center=(L / 2, 0.08, sz)))
        b.merge(box(L, 0.05, 0.1, "lane_glow", center=(L / 2, 0.02, 0.0)))
        for x in (L * 0.25, L * 0.75):
            b.merge(box(1.0, 8.0, 1.0, "streaked_concrete", center=(x, -4.9, 0.0), top=(0.8, 0.8)))
    elif variant == "pipe_run":
        for k, (y, z, r) in enumerate(((0.0, 0.0, 0.25), (0.3, 0.45, 0.15), (-0.1, -0.45, 0.18))):
            b.merge(cylinder(r, r, L, rng.pick(["galvanised", "rust", "metal"]), 10, "x", (L / 2, y, z)))
        b.merge(box(L, 0.25, 0.4, "cable_bundle", center=(L / 2, 0.5, -0.1)))
        for x in [k * 3.0 for k in range(int(L // 3) + 1)]:
            b.merge(box(0.1, 1.2, 1.4, "gunmetal", center=(min(x, L), 0.1, 0.0)))
    elif variant == "stairs":
        steps = max(4, int(L / 0.25))
        run = 4.0
        for k in range(steps):
            t = k / steps
            flight = int(t * 4)
            dirn = 1 if flight % 2 == 0 else -1
            x = (t * 4 % 1) * run if dirn == 1 else run - (t * 4 % 1) * run
            b.merge(box(0.4, 0.06, 1.2, "tread_plate", center=(x, k * L / steps, dirn * 0.65)))
        for x in (0.0, run):
            for z in (-1.3, 1.3):
                b.merge(box(0.12, L + 1.0, 0.12, "gunmetal", center=(x, (L + 1.0) / 2, z)))
        b.merge(box(run, L + 1.0, 0.05, "chainlink", center=(run / 2, (L + 1.0) / 2, -1.32)))
        m.add("body", b)
        asm.add_socket(m, "base", (run / 2, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.8)
        asm.add_socket(m, "top", (run / 2, L, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.8)
        return m
    else:
        raise ValueError(f"unknown walkway {variant!r}")
    m.add("body", b)
    H.run_sockets(m, L)
    return m


# --------------------------------------------------------------------------- blocks

BLOCKS = ["downtown", "market", "residential", "industrial", "arcology"]


def city_block(variant="downtown", seed=0, size=32, density=0.8):
    """A whole block (size x size m, a multiple of 8) as a prefab: street
    tiles round the edge, buildings on lots facing out, an alley or plaza in
    the middle, props on the sidewalks and hover traffic. "arcology" is a
    block (at least 56 m) taken up by one megablock (megablock/shell; its
    variant and seed are in meta["megablock"], for building its storeys)."""
    rng = rng_for("block", variant, seed)
    size = max(24, int(size // 8) * 8)
    if variant == "arcology":
        size = max(size, 56)
    scene = asm.scene(f"block_{variant}_{seed}", LAYOUT, size=size)
    cache = {}

    def put(aid, v, s, pos, turn, **params):
        key = (aid, v, s, tuple(sorted(params.items())))
        if key not in cache:
            cache[key] = registry.build(aid, v, s, **params)
        asm.place(scene, cache[key], pos, turn)

    half_ = size / 2
    # streets round the edge (straight tiles; crossings at the corners)
    for k in range(int(size // 8)):
        c = -half_ + 4 + k * 8
        for pos, turn in (((c, 0, half_ + 4), math.pi / 2), ((c, 0, -half_ - 4), math.pi / 2),
                          ((half_ + 4, 0, c), 0.0), ((-half_ - 4, 0, c), 0.0)):
            put("cyber/street", "straight", rng.randrange(4), pos, turn)
    for sx in (-1, 1):
        for sz in (-1, 1):
            put("cyber/street", "crossing", rng.randrange(4), (sx * (half_ + 4), 0, sz * (half_ + 4)), 0.0)
    # lots along each side, fronts facing the street: the north and south strips
    # run the whole width, the east and west strips fill the space between
    lot = min(12.0, half_ - 2.0)  # lot depth, leaving an alley down the middle
    if variant == "arcology":
        kind = rng.pick(["arcology", "hab_stack", "corp_spire", "vertical_slum"])
        mseed = rng.randrange(1000)
        put("megablock/shell", kind, mseed, (0.0, 0.0, 0.0), 0.0)
        scene.meta["megablock"] = {"variant": kind, "seed": mseed, "pos": [0.0, 0.0, 0.0]}
    tall = {"downtown": ["corp_spire", "arcology", "megablock"], "market": ["stacked", "pagoda"],
            "residential": ["residential", "megablock", "stacked"], "industrial": ["megablock"],
            "arcology": ["megablock"]}[variant]
    low = {"downtown": ["arcade", "clinic", "shop_row"], "market": ["noodle_bar", "shop_row", "capsule_hotel"],
           "residential": ["shop_row", "capsule_hotel", "noodle_bar"], "industrial": ["garage", "shop_row"],
           "arcology": ["shop_row"]}[variant]
    for face, turn, reach in (() if variant == "arcology" else
                              (("s", 0.0, half_), ("n", math.pi, half_), ("e", math.pi / 2, half_ - lot),
                               ("w", -math.pi / 2, half_ - lot))):
        x = -reach
        while reach - x >= 4.0:
            span = min(reach - x, rng.choice([8.0, 10.0, 12.0]))
            if reach - x - span < 4.0:  # no sliver left at the end
                span = reach - x
            mods = int(span // MODULE)
            if rng.random() < density * (0.6 if variant != "industrial" else 0.25) and mods >= 3:
                floors = rng.randint(8, 30) if variant == "downtown" else rng.randint(6, 16)
                depth = int(lot // MODULE)
                aid, v, params, d = "cyber/tower", rng.pick(tall), dict(floors=floors, width=mods, depth=depth), \
                    depth * MODULE
            else:
                aid, v, params, d = "cyber/building", rng.pick(low), dict(floors=rng.randint(1, 3), width=mods), 6.0
            off = half_ - d / 2
            cx = x + span / 2
            local = {"s": (cx, off), "n": (-cx, -off), "e": (off, -cx), "w": (-off, cx)}[face]
            put(aid, v, rng.randrange(1000), (local[0], 0.0, local[1]), turn, **params)
            x += span
    # sidewalk props and traffic
    for _ in range(int(size / 4 * density)):
        side = rng.pick([(0, 1), (0, -1), (1, 0), (-1, 0)])
        t = rng.uniform(-half_ + 2, half_ - 2)
        d = half_ + 1.0
        pos = (side[0] * d + side[1] * t, KERB, side[1] * d + side[0] * t)
        put("cyber/prop", rng.pick(["vending", "street_lamp", "bollard", "trash", "holo_kiosk", "bench", "food_cart"]),
            rng.randrange(4), pos, math.atan2(side[0], side[1]))
    for _ in range(int(size / 8 * density)):
        side = rng.pick([(0, 1), (0, -1), (1, 0), (-1, 0)])
        t = rng.uniform(-half_, half_)
        d = half_ + 4 + rng.pick([-1.5, 1.5])
        pos = (side[0] * d + side[1] * t, rng.uniform(0.0, 6.0), side[1] * d + side[0] * t)
        put("cyber/vehicle", rng.pick(["hover_car", "hover_car", "hover_taxi", "hover_bike", "cargo_van"]),
            rng.randrange(6), pos, math.atan2(side[1], side[0]))
    scene.meta.update(footprint=[size + 16, size + 16])
    return scene


# --------------------------------------------------------------------------- registry

_B = ("cyber", "building", "architecture", "scifi")
register("cyber", "tower", tower, TOWERS, _B + ("tower",), LAYOUT,
         params={"floors": Param(16, 4, 60, "storeys above the street floor"),
                 "width": Param(6, 3, 14, "2 m modules across"), "depth": Param(5, 3, 14, "2 m modules deep"),
                 "signs": Param(0.6, 0.0, 1.0, "how many signs")})
register("cyber", "building", building, BUILDINGS, _B, LAYOUT,
         params={"floors": Param(2, 1, 5, "storeys, the street floor included"),
                 "width": Param(5, 2, 10, "2 m modules across"), "signs": Param(0.8, 0.0, 1.0, "how many signs")})
register("cyber", "sign", sign, SIGNS, ("cyber", "sign", "prop", "scifi"), LAYOUT, clips=sign_clips,
         params={"width": Param(1.0, 0.3, 6.0, "metres (billboards: x 4)"), "height": Param(4.0, 0.5, 12.0, "metres")})
register("cyber", "prop", prop, PROPS, ("cyber", "prop", "street", "scifi"), LAYOUT, clips=prop_clips)
register("cyber", "vehicle", vehicle, VEHICLES, ("cyber", "vehicle", "scifi"), LAYOUT, clips=vehicle_clips,
         params={"hover": Param(0.6, 0.0, 30.0, "height above the ground, metres")})
register("cyber", "street", street, STREETS, ("cyber", "road", "tile"), LAYOUT)
register("cyber", "walkway", walkway, WALKWAYS, ("cyber", "structure", "scifi"), LAYOUT,
         params={"length": Param(12.0, 2.0, 60.0, "metres (stairs: height)")})
register("cyber", "block", city_block, BLOCKS, ("cyber", "prefab", "block"), LAYOUT,
         params={"size": Param(32, 24, 96, "metres, a multiple of 8"), "density": Param(0.8, 0.1, 1.0)})
