"""Items: weapons, shields, magic, tools, consumables, treasure, worn gear and
headwear, in the "folk" atlas. Characters hold and wear them; recipes can
hang them on any character socket.

Sockets (see assembly.py; a socket's +Y is its normal):

  grip  where a hand closes: the item's +Y runs along the handle towards the
        blade, head or muzzle and its +Z is the "business" side (an edge, a
        barrel, an axe bit). A character's hand_r / hand_l socket takes it.
  head  hats and helmets: on the head's axis at the brow line, facing down
        (a character's "head" socket); `size` is the head's width.
  eyes  visors and goggles: on the head's axis at eye level.
  back  packs, quivers and bedrolls, worn on a character's "back".
  hip   pouches, holsters and sheaths, worn on "hip_l" or "hip_r".
  arm   shields, on a character's forearm ("arm_l").
  base  where the item rests on the ground or a table.

Sizes are real-world metres; characters scale items to their style.
"""

import math

from .. import assembly as asm
from ..mesh import (Mesh, apply, box, compose, cross, cylinder, extrude, loft, normalize, rot_x, rot_y, rot_z,
                    scale, sphere, sub, translate)
from ..registry import Param, register
from . import houses as H

LAYOUT = "folk"
TAU = 2 * math.pi


def rng_for(*key):
    return H.rng_for("items", *key)


def model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- geometry helpers

def rod(r0, r1, y0, y1, mat, sides=6, x=0.0, z=0.0):
    """A tapered rod along Y from y0 to y1."""
    return cylinder(r0, r1, y1 - y0, mat, sides, "y", (x, (y0 + y1) / 2, z))


def bar_z(r, z0, z1, mat, y=0.0, sides=6, x=0.0):
    """A round bar along Z."""
    return cylinder(r, r, z1 - z0, mat, sides, "z", (x, y, (z0 + z1) / 2))


def tube(points, radii, mat, sides=6, closed=False):
    """A tube through `points`, radius radii[i] at each (or one radius)."""
    if isinstance(radii, (int, float)):
        radii = [radii] * len(points)
    rings = []
    n = len(points)
    for i, p in enumerate(points):
        a = points[(i - 1) % n] if closed or i > 0 else p
        b = points[(i + 1) % n] if closed or i < n - 1 else p
        t = normalize(sub(b, a))
        ref = (0.0, 1.0, 0.0) if abs(t[1]) < 0.9 else (1.0, 0.0, 0.0)
        u = normalize(cross(t, ref))
        v = cross(t, u)
        r = radii[i]
        rings.append([(p[0] + r * (math.cos(k * TAU / sides) * u[0] + math.sin(k * TAU / sides) * v[0]),
                       p[1] + r * (math.cos(k * TAU / sides) * u[1] + math.sin(k * TAU / sides) * v[1]),
                       p[2] + r * (math.cos(k * TAU / sides) * u[2] + math.sin(k * TAU / sides) * v[2]))
                      for k in range(sides)])
    if closed:
        rings.append(rings[0])
    return loft(rings, mat, caps=(not closed, not closed))


def hoop(r, thick, mat, y=0.0, sides=12, axis="y", centre=(0.0, 0.0, 0.0), squash=1.0):
    """A torus: a ring of radius r about `axis` (squash scales its second axis)."""
    cx, cy, cz = centre
    pts = []
    for k in range(sides):
        a = k * TAU / sides
        c, s = math.cos(a) * r, math.sin(a) * r * squash
        pts.append({"y": (cx + c, cy + y, cz + s), "z": (cx + c, cy + s, cz + y), "x": (cx + y, cy + s, cz + c)}[axis])
    return tube(pts, thick, mat, 5, closed=True)


def slab(pts_xy, z0, z1, front, back=None, side=None):
    """A flat plate: a convex outline in X-Y extruded from z0 (back) to z1 (front)."""
    m = Mesh()
    inside = (sum(p[0] for p in pts_xy) / len(pts_xy), sum(p[1] for p in pts_xy) / len(pts_xy), (z0 + z1) / 2)
    m.poly([(x, y, z1) for x, y in pts_xy], front, outward=inside)
    m.poly([(x, y, z0) for x, y in pts_xy], back or front, outward=inside)
    n = len(pts_xy)
    for i in range(n):
        (ax, ay), (bx, by) = pts_xy[i], pts_xy[(i + 1) % n]
        m.poly([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)], side or back or front, outward=inside)
    return m


def outline(kind, w, h, k=10):
    """Convex outlines (centred on the origin) for shields and badges."""
    if kind == "round":
        return [(math.cos(a) * w / 2, math.sin(a) * h / 2) for a in (TAU * i / k for i in range(k))]
    if kind == "kite":
        top = [(math.cos(a) * w / 2, h * 0.22 + math.sin(a) * w * 0.3) for a in
               (math.pi * i / (k // 2) for i in range(k // 2 + 1))]
        return [(0.0, -h / 2), (w / 2 * 0.75, -h * 0.05)] + top + [(-w / 2 * 0.75, -h * 0.05)]
    if kind == "heater":
        return [(0.0, -h / 2), (w / 2 * 0.8, -h * 0.2), (w / 2, h * 0.15), (w / 2, h / 2), (-w / 2, h / 2),
                (-w / 2, h * 0.15), (-w / 2 * 0.8, -h * 0.2)]
    return [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]


def edge_blade(y0, y1, width, thick, mat="blade", tip=0.18, curve=0.0, back=None):
    """A blade along Y, thin in X with its edges on +-Z (or a single edge on +Z
    with a flat back when `back` is set); `curve` sweeps it towards -Z."""
    rings = []
    steps = 6
    for i in range(steps + 1):
        t = i / steps
        y = y0 + (y1 - y0) * t
        w = width * (1.0 if t < 1 - tip else max((1 - t) / tip, 0.0) * 0.98 + 0.02)
        z = -curve * t * t
        if back is None:
            rings.append([(0.0, y, z + w / 2), (thick / 2, y, z), (0.0, y, z - w / 2), (-thick / 2, y, z)])
        else:
            rings.append([(0.0, y, z + w / 2), (thick / 2, y, z - w / 2 + back), (thick / 2, y, z - w / 2),
                          (-thick / 2, y, z - w / 2), (-thick / 2, y, z - w / 2 + back)])
    return loft(rings, mat)


def grip(m, part="body", size=0.03):
    asm.add_socket(m, "grip", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), part, size, kind="grip")


def base_flat(m, y, part="body"):
    """Rests upright, its bottom at height y."""
    asm.add_socket(m, "base", (0.0, y, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), part, 0.1)


def base_side(m, y=0.0, x=0.0, part="body"):
    """Lies on its -X side (long items: blades, tools, guns)."""
    asm.add_socket(m, "base", (-x, y, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), part, 0.1)


def one(name, mesh_, kind, **meta):
    m = model(name, kind, **meta)
    m.add("body", mesh_)
    return m


# =========================================================================== melee weapons

MELEE = ["sword", "longsword", "greatsword", "dagger", "katana", "scimitar", "axe", "battleaxe", "mace",
         "warhammer", "spear", "halberd", "club", "baton", "energy_blade"]


def _hilt(b, rng, grip_len, guard_w, metal, wrap):
    """Grip, crossguard (across Z, like the edges) and pommel; the hand sits at y = 0."""
    b.merge(rod(0.016, 0.017, -grip_len / 2, grip_len / 2, wrap))
    b.merge(box(0.03, 0.025, guard_w, metal, center=(0.0, grip_len / 2 + 0.012, 0.0)))
    if rng.random() < 0.5:
        b.merge(sphere(0.026, rng.pick(["gem_red", "gem_blue", metal]), 3, 6, center=(0.0, -grip_len / 2 - 0.02, 0.0)))
    else:
        b.merge(box(0.03, 0.035, 0.045, metal, center=(0.0, -grip_len / 2 - 0.018, 0.0)))
    return grip_len / 2 + 0.025


def melee(variant="sword", seed=0):
    """Swords, axes, maces, hammers, polearms and batons, held at the grip."""
    rng = rng_for("melee", variant, seed)
    b = Mesh()
    metal = rng.pick(["steel", "iron", "brass"]) if variant not in ("baton", "energy_blade") else "polymer"
    wrap = rng.pick(["leather", "leather_dark", "leather_red", "rope"])
    j = lambda v: v * rng.uniform(0.92, 1.08)  # noqa: E731
    if variant in ("sword", "longsword", "greatsword", "dagger"):
        blade_len, width, grip_len, guard = {"sword": (0.75, 0.05, 0.14, 0.2), "longsword": (0.95, 0.05, 0.24, 0.24),
                                             "greatsword": (1.25, 0.075, 0.34, 0.34),
                                             "dagger": (0.26, 0.04, 0.1, 0.1)}[variant]
        y0 = _hilt(b, rng, grip_len, j(guard), metal, wrap)
        b.merge(edge_blade(y0, y0 + j(blade_len), width, 0.012, tip=0.12))
    elif variant == "katana":
        b.merge(rod(0.016, 0.016, -0.15, 0.13, "trim_silver" if rng.random() < 0.5 else wrap))
        b.merge(cylinder(0.045, 0.045, 0.012, "gold" if rng.random() < 0.3 else "iron", 8, "y", (0.0, 0.14, 0.0)))
        b.merge(edge_blade(0.146, 0.146 + j(0.72), 0.032, 0.008, tip=0.08, curve=0.04, back=0.006))
    elif variant == "scimitar":
        _hilt(b, rng, 0.13, 0.15, metal, wrap)
        b.merge(edge_blade(0.09, 0.09 + j(0.7), 0.065, 0.01, tip=0.25, curve=0.12, back=0.012))
    elif variant in ("axe", "battleaxe"):
        top = j(0.62 if variant == "axe" else 0.9)
        b.merge(rod(0.02, 0.018, -0.18, top, rng.pick(["oak", "dark_wood", "wood_light"])))
        h = 0.16 if variant == "axe" else 0.26
        bit = [(0.02, top - 0.02), (0.02, top - 0.1), (0.14, top - 0.05 - h * 0.6), (0.17, top - 0.05),
               (0.15, top + h * 0.3)]
        b.merge(extrude([(z, y) for z, y in bit], 0.012, "blade"))
        if variant == "battleaxe":
            b.merge(extrude([(-z, y) for z, y in reversed(bit)], 0.012, "blade"))
        b.merge(box(0.05, 0.1, 0.05, metal, center=(0.0, top - 0.05, 0.0)))
    elif variant == "mace":
        b.merge(rod(0.017, 0.017, -0.12, 0.45, metal if rng.random() < 0.5 else wrap))
        b.merge(sphere(0.06, metal, 4, 6, center=(0.0, 0.5, 0.0)))
        for k in range(6):
            a = k * TAU / 6
            b.merge(box(0.05, 0.12, 0.012, metal, center=(0.05, 0.5, 0.0)).transformed(  # a radial flange
                translate(0.0, 0.5, 0.0), rot_y(a), translate(0.0, -0.5, 0.0)))
    elif variant == "warhammer":
        b.merge(rod(0.018, 0.018, -0.2, 0.7, rng.pick(["oak", "dark_wood"])))
        b.merge(box(0.07, 0.07, 0.2, metal, center=(0.0, 0.68, 0.02)))
        b.merge(box(0.05, 0.05, 0.03, metal, center=(0.0, 0.68, 0.135)))
        b.merge(cylinder(0.025, 0.002, 0.1, metal, 4, "z", (0.0, 0.68, -0.13)))
    elif variant in ("spear", "halberd"):
        top = j(1.6)
        b.merge(rod(0.018, 0.016, -0.5, top, rng.pick(["oak", "wood_light"])))
        b.merge(edge_blade(top, top + (0.3 if variant == "spear" else 0.22), 0.06, 0.012, tip=0.45))
        if variant == "halberd":
            b.merge(extrude([(0.02, top - 0.02), (0.02, top - 0.2), (0.2, top - 0.25), (0.22, top + 0.03)], 0.012,
                            "blade"))
            b.merge(cylinder(0.02, 0.002, 0.14, "blade", 4, "z", (0.0, top - 0.1, -0.08)))
        b.merge(cylinder(0.022, 0.022, 0.08, metal, 6, "y", (0.0, top - 0.04, 0.0)))
    elif variant == "club":
        b.merge(rod(0.02, 0.055, -0.15, 0.6, rng.pick(["oak", "dark_wood", "wood_light"]), 7))
        if rng.random() < 0.5:
            for k in range(5):
                a = k * TAU / 5 + 0.4
                b.merge(cylinder(0.012, 0.001, 0.04, "iron", 4, "x", (0.06, 0.45 + 0.03 * k, 0.0)).transformed(
                    rot_y(a)))
    elif variant == "baton":
        b.merge(rod(0.016, 0.016, -0.12, 0.45, "polymer", 8))
        b.merge(bar_z(0.014, 0.0, 0.12, "polymer", y=0.08))
    else:  # energy blade: an emitter and a glowing blade
        b.merge(rod(0.02, 0.02, -0.12, 0.12, "polymer", 8))
        b.merge(rod(0.024, 0.024, 0.12, 0.15, "chrome", 8))
        b.merge(rod(0.004, 0.004, -0.05, 0.05, "neon_cyan", 4, z=0.021))
        b.merge(edge_blade(0.15, 0.15 + j(0.8), 0.035, 0.012, "blade_glow", tip=0.06))
    m = one(f"melee_{variant}_{seed}", b, "weapon", hold="staff" if variant in ("spear", "halberd") else
            "two_hand" if variant in ("greatsword", "battleaxe", "warhammer") else "one_hand")
    grip(m)
    base_side(m, x=0.01)
    return m


# =========================================================================== ranged weapons

RANGED = ["shortbow", "longbow", "crossbow", "revolver", "pistol", "rifle", "shotgun", "smg", "smart_pistol"]


def _stave(half, bend, r, mat):
    pts = [(0.0, half * t, -bend * t * t) for t in [k / 6 for k in range(-6, 7)]]
    radii = [r * (1.0 - 0.55 * abs(k / 6)) for k in range(-6, 7)]
    return tube(pts, radii, mat, 5), pts[0], pts[-1]


def ranged(variant="pistol", seed=0):
    """Bows (held upright, the string towards the archer), a crossbow and
    guns (the grip in the hand, the barrel along +Z)."""
    rng = rng_for("ranged", variant, seed)
    b = Mesh()
    dark = rng.pick(["gunmetal", "polymer", "iron"])
    wood = rng.pick(["oak", "dark_wood", "wood_light"])
    hold = "aim"
    if variant in ("shortbow", "longbow"):
        half = 0.55 if variant == "shortbow" else 0.85
        stave, lo, hi = _stave(half, 0.16, 0.022, wood)
        b.merge(stave)
        b.merge(tube([lo, hi], 0.003, "cloth_white", 3))
        b.merge(rod(0.026, 0.026, -0.06, 0.06, "leather_dark", 6))
        hold = "bow"
    elif variant == "crossbow":
        b.merge(box(0.05, 0.06, 0.65, wood, center=(0.0, 0.07, 0.12)))
        prod, lo, hi = _stave(0.32, 0.1, 0.014, "iron")
        across = compose(translate(0.0, 0.08, 0.44), rot_z(math.pi / 2))  # the prod lies across the front
        b.merge(prod.transformed(across))
        b.merge(tube([apply(across, lo), apply(across, hi)], 0.003, "cloth_white", 3))
        b.merge(box(0.03, 0.1, 0.04, wood, center=(0.0, 0.0, 0.0)))
    elif variant == "revolver":
        b.merge(box(0.03, 0.11, 0.04, wood, center=(0.0, 0.0, -0.01), shift=(0.0, -0.02)))
        b.merge(box(0.03, 0.045, 0.09, dark, center=(0.0, 0.075, 0.02)))
        b.merge(cylinder(0.022, 0.022, 0.04, dark, 6, "z", (0.0, 0.075, 0.04)))
        b.merge(bar_z(0.009, 0.06, 0.24, dark, y=0.085))
    elif variant in ("pistol", "smart_pistol"):
        b.merge(box(0.03, 0.11, 0.045, "polymer", center=(0.0, 0.0, -0.01), shift=(0.0, -0.025)))
        b.merge(box(0.032, 0.038, 0.2, dark if variant == "pistol" else "panel_dark", center=(0.0, 0.074, 0.05)))
        b.merge(box(0.012, 0.025, 0.04, dark, center=(0.0, 0.035, 0.04)))
        if variant == "smart_pistol":
            b.merge(box(0.034, 0.008, 0.16, "neon_cyan", center=(0.0, 0.06, 0.05)))
            b.merge(box(0.02, 0.03, 0.05, "screen", center=(0.0, 0.105, 0.0)))
    else:  # long guns: stock behind, barrel ahead
        length = {"rifle": 0.55, "shotgun": 0.5, "smg": 0.22}[variant]
        b.merge(box(0.03, 0.1, 0.04, "polymer" if variant == "smg" else wood, center=(0.0, 0.0, 0.0),
                    shift=(0.0, -0.02)))
        b.merge(box(0.045, 0.07, 0.3, dark, center=(0.0, 0.08, 0.06)))
        b.merge(bar_z(0.014 if variant != "shotgun" else 0.02, 0.2, 0.2 + length, dark, y=0.09))
        if variant == "smg":
            b.merge(box(0.03, 0.14, 0.035, dark, center=(0.0, 0.0, 0.14)))
            b.merge(box(0.02, 0.05, 0.22, dark, center=(0.0, 0.08, -0.18)))
        else:
            b.merge(box(0.04, 0.09, 0.32, wood, center=(0.0, 0.05, -0.24), top=(1.0, 0.9)))
            b.merge(box(0.045, 0.035, 0.3, wood, center=(0.0, 0.065, 0.36)))
            if variant == "rifle":
                b.merge(box(0.025, 0.09, 0.045, dark, center=(0.0, 0.01, 0.12)))
                b.merge(bar_z(0.018, -0.02, 0.16, "gunmetal", y=0.14))
        hold = "rifle"
    m = one(f"ranged_{variant}_{seed}", b, "weapon", hold=hold)
    grip(m)
    base_side(m, x=0.025)
    return m



# =========================================================================== shields

SHIELDS = ["round", "kite", "heater", "tower", "buckler", "riot", "energy"]


def shield(variant="round", seed=0):
    """Shields facing +Z, the "arm" socket on the back where the forearm goes
    (a character's arm_l) and a "grip" for holding one in a hand."""
    rng = rng_for("shield", variant, seed)
    face = rng.pick(["crest_red", "crest_blue", "oak", "dark_wood", "plate", "leather"])
    rim = rng.pick(["iron", "steel", "brass"])
    w, h, shape = {"round": (0.75, 0.75, "round"), "kite": (0.55, 1.0, "kite"), "heater": (0.6, 0.75, "heater"),
                   "tower": (0.65, 1.25, "rect"), "buckler": (0.36, 0.36, "round"), "riot": (0.55, 1.0, "rect"),
                   "energy": (0.6, 0.85, "heater")}[variant]
    b = Mesh()
    if variant == "riot":
        b.merge(slab(outline("rect", w, h), 0.0, 0.012, "glass", "polymer", "polymer"))
        b.merge(box(w - 0.1, 0.05, 0.03, "paint_black", center=(0.0, 0.2, 0.02)))
    elif variant == "energy":
        b.merge(slab(outline(shape, w, h), 0.0, 0.01, "magic_blue", "panel_dark", "light_strip"))
        b.merge(box(0.12, 0.12, 0.05, "panel_dark", center=(0.0, 0.0, -0.02)))
    else:
        thick = 0.03 if variant != "buckler" else 0.02
        b.merge(slab(outline(shape, w * 0.94, h * 0.94), 0.0, thick, face, "oak", rim))
        b.merge(slab(outline(shape, w, h), -0.005, thick * 0.6, rim))
        if shape == "round":
            b.merge(sphere(w * 0.12, rim, 4, 8, center=(0.0, 0.0, thick), stretch=(1.0, 1.0, 0.6)))
    b.merge(box(0.03, 0.12, 0.03, "leather_dark", center=(0.0, 0.0, -0.035)))
    m = one(f"shield_{variant}_{seed}", b, "shield", hold="shield")
    asm.add_socket(m, "arm", (0.0, 0.0, -0.05), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.05, kind="arm")
    asm.add_socket(m, "grip", (0.0, 0.0, -0.05), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), "body", 0.03, kind="grip")
    asm.add_socket(m, "base", (0.0, 0.0, -0.06), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", 0.1)
    return m


# =========================================================================== magic

MAGIC = ["staff", "gnarled_staff", "crystal_staff", "wand", "orb", "tome"]


def magic(variant="staff", seed=0):
    """Staffs (held upright), a wand, an orb and a spell book."""
    rng = rng_for("magic", variant, seed)
    glow = rng.pick(["magic_blue", "magic_purple", "magic_green", "fire"])
    b = Mesh()
    hold = "staff"
    if variant in ("staff", "gnarled_staff", "crystal_staff"):
        top = 1.2 * rng.uniform(0.95, 1.08)
        if variant == "gnarled_staff":
            pts = [(0.02 * math.sin(k * 1.7 + seed), -0.6 + k * (top + 0.6) / 8, 0.02 * math.cos(k * 1.3)) for k in
                   range(9)]
            b.merge(tube(pts, [0.024 - 0.001 * k for k in range(9)], rng.pick(["dark_wood", "oak"]), 6))
            claw = [(0.04 * math.cos(a), top + 0.05, 0.04 * math.sin(a)) for a in (0.3, 2.4, 4.5)]
            for c in claw:
                b.merge(tube([pts[-1], c, (c[0] * 0.4, top + 0.14, c[2] * 0.4)], [0.012, 0.01, 0.004], "dark_wood", 4))
            b.merge(sphere(0.045, glow, 4, 6, center=(0.0, top + 0.08, 0.0)))
        else:
            b.merge(rod(0.018, 0.022, -0.6, top, rng.pick(["oak", "wood_light", "dark_wood"])))
            b.merge(cylinder(0.026, 0.026, 0.06, "trim_gold", 6, "y", (0.0, top - 0.1, 0.0)))
            if variant == "crystal_staff":
                gem = rng.pick(["crystal", "gem_blue", "gem_purple", "gem_green"])
                b.merge(cylinder(0.07, 0.001, 0.26, gem, 6, "y", (0.0, top + 0.19, 0.0)))
                b.merge(cylinder(0.001, 0.07, 0.1, gem, 6, "y", (0.0, top + 0.01, 0.0)))
                for k in range(3):
                    a = k * TAU / 3
                    b.merge(tube([(0.0, top - 0.02, 0.0), (math.cos(a) * 0.06, top + 0.06, math.sin(a) * 0.06),
                                  (math.cos(a) * 0.04, top + 0.14, math.sin(a) * 0.04)], 0.008, "gold", 4))
            else:
                b.merge(hoop(0.09, 0.014, "brass", 0.0, 10, "z", centre=(0.0, top + 0.1, 0.0)))
                b.merge(sphere(0.06, glow, 4, 8, center=(0.0, top + 0.1, 0.0)))
    elif variant == "wand":
        b.merge(rod(0.011, 0.006, -0.08, 0.3, rng.pick(["dark_wood", "bone", "wood_light"]), 5))
        b.merge(rod(0.014, 0.014, -0.1, -0.06, "trim_gold", 6))
        b.merge(sphere(0.012, glow, 3, 5, center=(0.0, 0.31, 0.0)))
        hold = "one_hand"
    elif variant == "orb":
        b.merge(sphere(0.07, glow, 5, 8, center=(0.0, 0.09, 0.0)))
        b.merge(hoop(0.072, 0.006, "gold", 0.09, 12, "y"))
        b.merge(cylinder(0.04, 0.03, 0.03, "gold", 6, "y", (0.0, 0.015, 0.0)))
        hold = "orb"
    else:  # tome: a book with a clasp
        cover = rng.pick(["book_red", "book_blue", "book_brown"])
        b.merge(box(0.04, 0.24, 0.18, {"default": "pages", "left": cover, "right": cover, "back": cover},
                    center=(0.0, 0.0, 0.0)))
        b.merge(box(0.046, 0.25, 0.012, cover, center=(0.0, 0.0, -0.092)))
        b.merge(box(0.05, 0.03, 0.02, "gold", center=(0.0, 0.0, 0.09)))
        hold = "book"
    m = one(f"magic_{variant}_{seed}", b, "magic", hold=hold)
    grip(m)
    if variant in ("orb", "tome"):
        base_flat(m, -0.12 if variant == "tome" else 0.0)
    else:
        base_side(m, x=0.02)
    return m


# =========================================================================== tools

TOOLS = ["pickaxe", "shovel", "hammer", "smith_hammer", "wrench", "saw", "pitchfork", "lantern", "torch",
         "fishing_rod", "frying_pan", "broom",
         # work tools (procibattle.work.TOOLS)
         "hoe", "watering_can", "sickle", "shears", "milk_pail", "tongs", "mortar", "herb_knife", "healer_bag"]


def tool(variant="pickaxe", seed=0):
    """Hand tools, a lantern and a torch, held at the grip."""
    rng = rng_for("tool", variant, seed)
    wood = rng.pick(["oak", "wood_light", "dark_wood"])
    metal = rng.pick(["iron", "steel"])
    b = Mesh()
    hold = "one_hand"
    if variant == "pickaxe":
        b.merge(rod(0.018, 0.016, -0.25, 0.6, wood))
        b.merge(tube([(0.0, 0.5, -0.28), (0.0, 0.6, -0.1), (0.0, 0.62, 0.0), (0.0, 0.6, 0.1), (0.0, 0.5, 0.28)],
                     [0.004, 0.018, 0.026, 0.018, 0.004], metal, 5))
        hold = "two_hand"
    elif variant in ("shovel", "pitchfork", "broom"):
        b.merge(rod(0.016, 0.016, -0.7, 0.5, wood))
        if variant == "shovel":
            b.merge(slab(outline("heater", 0.24, 0.3), -0.004, 0.004, metal).transformed(translate(0.0, -0.85, 0.0)))
        elif variant == "pitchfork":
            b.merge(box(0.02, 0.03, 0.22, metal, center=(0.0, -0.72, 0.0)))
            for k in range(-1, 2):
                b.merge(rod(0.006, 0.002, -1.02, -0.72, metal, 4, z=k * 0.09))
        else:
            b.merge(box(0.05, 0.32, 0.3, "hay", center=(0.0, -0.86, 0.0), top=(0.8, 0.25)))
            b.merge(cylinder(0.035, 0.035, 0.05, "rope", 8, "y", (0.0, -0.72, 0.0)))
        hold = "staff"  # held near the top, the head down by the feet
    elif variant in ("hammer", "smith_hammer"):
        size = 1.0 if variant == "hammer" else 1.4
        b.merge(rod(0.014 * size, 0.013 * size, -0.1, 0.28 * size, wood))
        b.merge(box(0.03 * size, 0.03 * size, 0.12 * size, metal, center=(0.0, 0.27 * size, 0.0)))
    elif variant == "wrench":
        b.merge(box(0.012, 0.28, 0.03, "chrome", center=(0.0, 0.08, 0.0)))
        b.merge(hoop(0.028, 0.01, "chrome", 0.0, 8, "x", centre=(0.0, 0.25, 0.0)))
    elif variant == "saw":
        b.merge(box(0.03, 0.12, 0.04, wood, center=(0.0, 0.0, 0.0)))
        b.merge(slab([(0.0, 0.04), (0.0, 0.1), (0.5, 0.06), (0.5, 0.03)], -0.002, 0.002, "steel")
                .transformed(rot_y(-math.pi / 2)))
    elif variant == "lantern":
        b.merge(hoop(0.04, 0.005, metal, 0.0, 8, "z"))
        b.merge(box(0.12, 0.16, 0.12, {"default": "glass", "top": metal, "bottom": metal}, center=(0.0, -0.13, 0.0)))
        b.merge(cylinder(0.03, 0.03, 0.08, "fire", 6, "y", (0.0, -0.13, 0.0)))
        b.merge(box(0.14, 0.02, 0.14, metal, center=(0.0, -0.04, 0.0), top=(0.6, 0.6)))
        for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            b.merge(box(0.012, 0.16, 0.012, metal, center=(x * 0.06, -0.13, z * 0.06)))
        hold = "lantern"
    elif variant == "torch":
        b.merge(rod(0.018, 0.024, -0.15, 0.35, wood))
        b.merge(cylinder(0.035, 0.03, 0.08, "rope", 6, "y", (0.0, 0.34, 0.0)))
        b.merge(cylinder(0.04, 0.001, 0.16, "fire", 6, "y", (0.0, 0.46, 0.0)))
        hold = "torch"
    elif variant == "fishing_rod":
        b.merge(rod(0.014, 0.003, -0.25, 1.6, rng.pick(["bone", "wood_light", "carbon"]), 5))
        b.merge(cylinder(0.03, 0.03, 0.03, "chrome", 8, "x", (0.025, 0.05, 0.0)))
        hold = "staff"
    elif variant == "hoe":
        b.merge(rod(0.016, 0.016, -0.7, 0.5, wood))
        b.merge(box(0.012, 0.1, 0.16, metal, center=(0.0, -0.74, 0.07)))
        b.merge(box(0.03, 0.04, 0.03, metal, center=(0.0, -0.68, 0.0)))
        hold = "staff"
    elif variant == "watering_can":
        tin = rng.pick(["copper", "brass", "metal"])
        b.merge(cylinder(0.09, 0.08, 0.2, tin, 10, "y", (0.0, -0.12, 0.0)))
        b.merge(tube([(0.0, -0.18, 0.07), (0.0, -0.1, 0.18), (0.0, -0.02, 0.27)], [0.018, 0.014, 0.012], tin, 6))
        b.merge(cylinder(0.022, 0.03, 0.03, tin, 8, "z", (0.0, 0.0, 0.29)))
        b.merge(hoop(0.08, 0.009, tin, 0.0, 10, "x", centre=(0.0, 0.0, -0.02), squash=0.8))
        hold = "lantern"
    elif variant == "sickle":
        b.merge(rod(0.016, 0.014, -0.1, 0.13, wood))
        pts = [(0.0, 0.14 + 0.16 * math.sin(a), 0.16 * (1 - math.cos(a))) for a in
               (i * math.pi / 7 for i in range(9))]
        b.merge(tube(pts, [0.008, 0.012, 0.014, 0.014, 0.013, 0.011, 0.009, 0.006, 0.002], metal, 4))
    elif variant == "shears":
        for side in (-1, 1):
            b.merge(slab([(-0.012, 0.0), (0.012, 0.0), (0.004, 0.22), (-0.002, 0.22)], -0.003, 0.003, "steel")
                    .transformed(rot_z(side * 0.08)).transformed(translate(side * 0.01, 0.03, 0.0)))
        b.merge(hoop(0.04, 0.008, metal, 0.0, 10, "z", centre=(0.0, 0.0, 0.0), squash=0.6))
    elif variant == "milk_pail":
        b.merge(cylinder(0.11, 0.13, 0.24, rng.pick(["oak", "wood_light"]), 10, "y", (0.0, -0.18, 0.0)))
        for y in (-0.26, -0.1):
            b.merge(cylinder(0.125 if y > -0.2 else 0.115, 0.13, 0.02, "iron", 10, "y", (0.0, y, 0.0)))
        b.merge(cylinder(0.105, 0.105, 0.005, "paint_white", 10, "y", (0.0, -0.08, 0.0)))
        b.merge(hoop(0.12, 0.006, "iron", 0.0, 10, "x", centre=(0.0, -0.06, 0.0), squash=0.7))
        hold = "lantern"
    elif variant == "tongs":
        for side in (-1, 1):
            b.merge(tube([(side * 0.012, -0.1, 0.0), (side * 0.01, 0.2, 0.0), (side * 0.03, 0.32, 0.0),
                          (side * 0.012, 0.4, 0.0)], 0.008, "iron", 4))
        b.merge(cylinder(0.014, 0.014, 0.04, "iron", 6, "z", (0.0, 0.2, 0.0)))
    elif variant == "mortar":
        b.merge(cylinder(0.08, 0.06, 0.08, "rock", 10, "y", (0.0, 0.04, 0.0)))
        b.merge(cylinder(0.065, 0.065, 0.01, "dirt", 10, "y", (0.0, 0.08, 0.0)))
        b.merge(tube([(0.02, 0.06, 0.0), (0.06, 0.2, 0.0)], [0.016, 0.012], "rock", 6))
        hold = "item"
    elif variant == "herb_knife":
        b.merge(rod(0.012, 0.014, -0.1, 0.02, rng.pick(["bone", "oak"])))
        b.merge(slab([(-0.002, 0.02), (0.002, 0.02), (0.02, 0.1), (0.012, 0.16), (-0.004, 0.09)], -0.003, 0.003,
                     "steel").transformed(rot_y(math.pi / 2)))
    elif variant == "healer_bag":
        b.merge(box(0.3, 0.2, 0.14, {"default": "leather_red", "front": "medic_cross"}, center=(0.0, -0.12, 0.0),
                    top=(0.85, 0.8)))
        b.merge(hoop(0.06, 0.01, "leather_dark", 0.0, 8, "z", centre=(0.0, 0.0, 0.0), squash=0.8))
        hold = "lantern"
    else:  # frying pan
        b.merge(rod(0.012, 0.014, -0.1, 0.15, "leather_dark"))
        b.merge(cylinder(0.11, 0.13, 0.04, "iron", 10, "z", (0.0, 0.29, -0.02)))  # its cooking side faces +Z
    m = one(f"tool_{variant}_{seed}", b, "tool", hold=hold)
    grip(m)
    base_side(m, x=0.02)
    return m


# =========================================================================== work resources

def _lumps(b, rng, mat, n=3, size=0.05, fleck=None, y=0.0):
    """A little heap of faceted lumps (ore, stone, coal), flecks of metal on them."""
    for k in range(n):
        a = k * TAU / n + rng.uniform(-0.3, 0.3)
        r = size * rng.uniform(0.75, 1.1)
        x, z = math.cos(a) * size * 0.8, math.sin(a) * size * 0.8
        b.merge(sphere(r, mat, 2, 5, center=(x, y + r * 0.7, z), stretch=(1.0, 0.75, 1.1)))
        if fleck:
            for j in range(2):
                fa = rng.uniform(0, TAU)
                b.merge(sphere(r * 0.28, fleck, 2, 4, center=(x + math.cos(fa) * r * 0.8, y + r * 0.9,
                                                              z + math.sin(fa) * r * 0.8)))
    if n > 1:
        r = size * 0.85
        b.merge(sphere(r, mat, 2, 5, center=(0.0, y + r * 1.5, 0.0), stretch=(1.0, 0.75, 1.0)))
        if fleck:
            b.merge(sphere(r * 0.3, fleck, 2, 4, center=(r * 0.5, y + r * 2.0, 0.0)))


def _leafy(b, rng, stem, leaf, n=5, h=0.16, spread=0.05):
    """A sprig: a stem and leaves up it."""
    b.merge(rod(0.005, 0.003, 0.0, h, stem, 4))
    for k in range(n):
        a = k * 2.4
        y = h * (0.35 + 0.6 * k / n)
        b.merge(sphere(0.018, leaf, 2, 4, center=(math.cos(a) * spread * 0.6, y, math.sin(a) * spread * 0.6),
                       stretch=(0.6, 1.6, 0.35)))


_ORE_FLECK = {"copper_ore": "copper", "tin_ore": "steel", "iron_ore": "rust", "silver_ore": "silver",
              "gold_ore": "gold"}
_BARS = {"copper_bar": "copper", "bronze_bar": "bronze", "iron_bar": "iron", "steel_bar": "steel",
         "silver_bar": "silver"}
_HERBS = {"redleaf": "cloth_red", "bluecap": "cloth_blue", "moonpetal": "linen", "bitterroot": "suede",
          "emberbloom": "cloth_orange"}


def _resource_names():
    from .. import work
    return [n for n, d in work.RESOURCES.items() if d["model"][0] == "items/resource"]


RESOURCES = _resource_names()


def resource(variant="iron_ore", seed=0):
    """The resources of procibattle.work as things to hold, carry and drop: ore, bars, parts, crops, seeds,
    produce, herbs, potions and medical supplies (those with a model elsewhere, bread or gold bars, are not
    here). Each stands on its "base" socket and is held at the grip."""
    from .. import work
    if variant not in work.RESOURCES:
        raise ValueError(f"unknown resource {variant!r}")
    rng = rng_for("resource", variant, seed)
    b = Mesh()
    kind = work.RESOURCES[variant]["kind"]
    if variant in _ORE_FLECK:
        _lumps(b, rng, "rock", 3, 0.05, _ORE_FLECK[variant])
    elif variant in ("stone", "coal"):
        _lumps(b, rng, "rock" if variant == "stone" else "coal", 3, 0.05)
    elif variant == "rough_gem":
        _lumps(b, rng, "rock", 2, 0.05)
        for k in range(3):
            a = k * TAU / 3
            b.merge(cylinder(0.014, 0.001, 0.07, "gem_purple", 5, "y", (math.cos(a) * 0.02, 0.09, math.sin(a) * 0.02)))
    elif variant == "clay":
        b.merge(sphere(0.07, "clay", 3, 8, center=(0.0, 0.03, 0.0), stretch=(1.0, 0.5, 0.8)))
    elif variant in _BARS:
        b.merge(box(0.16, 0.045, 0.07, _BARS[variant], center=(0.0, 0.0225, 0.0), top=(0.8, 0.7)))
    elif variant == "nails":
        for k in range(5):
            a = rng.uniform(0, math.pi)
            nail = rod(0.003, 0.001, 0.0, 0.08, "iron", 4)
            nail.merge(cylinder(0.007, 0.007, 0.003, "iron", 6, "y", (0.0, 0.08, 0.0)))
            b.merge(nail.transformed(rot_z(math.pi / 2)).transformed(rot_y(a)).transformed(
                translate(rng.uniform(-0.03, 0.03), 0.004 + k * 0.004, rng.uniform(-0.03, 0.03))))
    elif variant == "horseshoe":
        pts = [(0.06 * math.sin(a), 0.01, 0.06 * math.cos(a)) for a in (i * 1.4 * math.pi / 10 - 0.7 * math.pi
                                                                         for i in range(11))]
        b.merge(tube(pts, 0.011, "iron", 4))
    elif variant == "blade_blank":
        b.merge(box(0.05, 0.008, 0.5, "steel", center=(0.0, 0.004, 0.05)))
        b.merge(box(0.014, 0.012, 0.12, "iron", center=(0.0, 0.006, -0.26)))
    elif variant == "tool_head":
        b.merge(tube([(0.0, 0.02, -0.12), (0.0, 0.035, 0.0), (0.0, 0.02, 0.12)], [0.006, 0.02, 0.006], "iron", 5))
    elif variant == "brick":
        b.merge(box(0.2, 0.06, 0.1, "clay", center=(0.0, 0.03, 0.0)))
    elif variant == "cut_gem":
        b.merge(cylinder(0.001, 0.03, 0.03, "gem_purple", 8, "y", (0.0, 0.015, 0.0)))     # the pavilion, point down
        b.merge(cylinder(0.03, 0.018, 0.012, "gem_purple", 8, "y", (0.0, 0.036, 0.0)))    # the crown
    elif kind == "seed":
        b.merge(sphere(0.05, "sacks", 3, 7, center=(0.0, 0.0, 0.0), stretch=(1.0, 1.3, 1.0), hemisphere=True))
        b.merge(cylinder(0.02, 0.03, 0.03, "sacks", 6, "y", (0.0, 0.075, 0.0)))
        b.merge(cylinder(0.022, 0.022, 0.008, "rope", 6, "y", (0.0, 0.065, 0.0)))
    elif variant == "wheat":
        for k in range(7):
            a = k * TAU / 7
            lean = rot_z(math.cos(a) * 0.15)
            stalk = rod(0.003, 0.003, 0.0, 0.34, "wheat", 3)
            stalk.merge(sphere(0.012, "wheat", 2, 4, center=(0.0, 0.36, 0.0), stretch=(1.0, 3.0, 1.0)))
            b.merge(stalk.transformed(lean).transformed(translate(math.cos(a) * 0.02, 0.0, math.sin(a) * 0.02)))
        b.merge(cylinder(0.03, 0.03, 0.02, "rope", 6, "y", (0.0, 0.14, 0.0)))
    elif variant == "carrot":
        b.merge(cylinder(0.003, 0.022, 0.15, "cloth_orange", 6, "y", (0.0, 0.075, 0.0)))
        leaves = Mesh()
        _leafy(leaves, rng, "leaves", "leaves", 4, 0.1, 0.03)
        b.merge(leaves.transformed(translate(0.0, 0.15, 0.0)))
    elif variant == "potato":
        b.merge(sphere(0.045, "suede", 3, 6, center=(0.0, 0.035, 0.0), stretch=(1.3, 0.8, 1.0)))
    elif variant == "gourd":
        for k in range(6):
            a = k * TAU / 6
            b.merge(sphere(0.07, "cloth_orange", 3, 6, center=(math.cos(a) * 0.04, 0.08, math.sin(a) * 0.04),
                           stretch=(0.7, 0.9, 0.7)))
        b.merge(rod(0.008, 0.006, 0.15, 0.2, "leaves", 5))
    elif variant == "flax":
        for k in range(5):
            a = k * TAU / 5
            stem = rod(0.002, 0.002, 0.0, 0.3, "leaves", 3)
            stem.merge(sphere(0.01, "cloth_blue", 2, 5, center=(0.0, 0.31, 0.0)))
            b.merge(stem.transformed(rot_z(math.cos(a) * 0.12)).transformed(
                translate(math.cos(a) * 0.015, 0.0, math.sin(a) * 0.015)))
        b.merge(cylinder(0.022, 0.022, 0.02, "rope", 6, "y", (0.0, 0.12, 0.0)))
    elif variant in ("flour", "feed"):
        b.merge(box(0.18, 0.2, 0.12, "linen" if variant == "flour" else "sacks", center=(0.0, 0.1, 0.0),
                    top=(0.8, 0.6)))
        b.merge(cylinder(0.025, 0.04, 0.05, "linen" if variant == "flour" else "sacks", 6, "y", (0.0, 0.225, 0.0)))
        b.merge(cylinder(0.03, 0.03, 0.01, "rope", 6, "y", (0.0, 0.21, 0.0)))
    elif variant in ("linen", "leather"):
        mat = "linen" if variant == "linen" else "leather"
        b.merge(cylinder(0.05, 0.05, 0.24, mat, 10, "x", (0.0, 0.05, 0.0)))
        b.merge(cylinder(0.015, 0.015, 0.26, "oak", 6, "x", (0.0, 0.05, 0.0)))
    elif variant == "yarn":
        b.merge(sphere(0.05, "knit", 4, 8, center=(0.0, 0.05, 0.0)))
    elif variant == "wool":
        for k in range(5):
            a = k * TAU / 5
            b.merge(sphere(0.035, "wool", 3, 6, center=(math.cos(a) * 0.035, 0.03, math.sin(a) * 0.035)))
        b.merge(sphere(0.04, "wool", 3, 6, center=(0.0, 0.06, 0.0)))
    elif variant == "milk":
        b.merge(cylinder(0.05, 0.045, 0.13, "paint_white", 8, "y", (0.0, 0.065, 0.0)))    # a jug of milk
        b.merge(cylinder(0.045, 0.025, 0.04, "glass", 8, "y", (0.0, 0.15, 0.0)))
        b.merge(cylinder(0.025, 0.02, 0.05, "glass", 8, "y", (0.0, 0.185, 0.0)))
        b.merge(cylinder(0.022, 0.022, 0.015, "oak", 6, "y", (0.0, 0.215, 0.0)))
    elif variant == "egg":
        b.merge(sphere(0.025, "linen", 3, 7, center=(0.0, 0.032, 0.0), stretch=(1.0, 1.3, 1.0)))
    elif variant == "hide":
        pts = [(math.cos(a) * 0.2 * (0.8 + 0.2 * math.sin(a * 4)), math.sin(a) * 0.15) for a in
               (i * TAU / 12 for i in range(12))]
        b.merge(slab(pts, -0.004, 0.004, "hide").transformed(rot_x(-math.pi / 2)).transformed(translate(0, 0.004, 0)))
    elif variant == "butter":
        b.merge(box(0.12, 0.05, 0.07, "cloth_yellow", center=(0.0, 0.025, 0.0)))
    elif variant in _HERBS:
        root = variant == "bitterroot"
        _leafy(b, rng, "leaves", "leaves" if root else _HERBS[variant], 6, 0.16)
        if root:
            b.merge(cylinder(0.012, 0.004, 0.08, "suede", 5, "y", (0.0, -0.03, 0.0)))
        else:
            b.merge(sphere(0.02, _HERBS[variant], 2, 6, center=(0.0, 0.17, 0.0)))
    elif kind == "potion":
        liquid = {"antidote": "potion_green", "warming_draught": "fire", "tonic": "potion_purple"}[variant]
        _flask(b, liquid, 0.04, 0.15)
    elif variant == "bandage":
        b.merge(cylinder(0.035, 0.035, 0.06, "linen", 10, "y", (0.0, 0.03, 0.0)))
        b.merge(box(0.05, 0.002, 0.04, "linen", center=(0.04, 0.001, 0.02)))
    elif variant == "salve":
        b.merge(cylinder(0.04, 0.045, 0.045, "clay", 10, "y", (0.0, 0.0225, 0.0)))          # an open pot
        b.merge(cylinder(0.036, 0.036, 0.004, "leaves", 10, "y", (0.0, 0.046, 0.0)))
    elif variant == "splint":
        for x in (-0.03, 0.03):
            b.merge(box(0.025, 0.01, 0.3, "wood_light", center=(x, 0.005, 0.0)))
        for z in (-0.09, 0.09):
            b.merge(box(0.09, 0.014, 0.03, "linen", center=(0.0, 0.007, z)))
    else:
        raise ValueError(f"no model for resource {variant!r} (its model is {work.RESOURCES[variant]['model']})")
    m = one(f"resource_{variant}_{seed}", b, "resource", hold="item", resource=variant)
    lo, hi = b.bounds()
    asm.add_socket(m, "grip", (0.0, (lo[1] + hi[1]) / 2, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.03,
                   kind="grip")
    base_flat(m, lo[1])
    return m


# =========================================================================== consumables

CONSUMABLES = ["health_potion", "mana_potion", "poison", "elixir", "bread", "apple", "cheese", "ham", "scroll",
               "book", "bottle", "medkit", "stim", "ration"]


def _flask(b, liquid, body, height, square=False):
    """A glass flask from y = 0: a body of liquid, a glass neck and a cork."""
    if square:
        b.merge(box(body * 1.6, height * 0.6, body * 1.6, liquid, center=(0.0, height * 0.3, 0.0)))
    else:
        b.merge(sphere(body, liquid, 4, 8, center=(0.0, body, 0.0), stretch=(1.0, height * 0.6 / (2 * body), 1.0)))
    top = height * 0.6
    b.merge(cylinder(body * 0.3, body * 0.25, height * 0.3, "glass", 6, "y", (0.0, top + height * 0.12, 0.0)))
    b.merge(cylinder(body * 0.28, body * 0.3, height * 0.12, "oak", 6, "y", (0.0, top + height * 0.3, 0.0)))
    return height


def consumable(variant="health_potion", seed=0):
    """Potions, food, scrolls, books and modern supplies; they stand on their
    "base" socket and are held at the grip."""
    rng = rng_for("consumable", variant, seed)
    b = Mesh()
    if variant in ("health_potion", "mana_potion", "poison", "elixir"):
        liquid = {"health_potion": "potion_red", "mana_potion": "potion_blue", "poison": "potion_green",
                  "elixir": "potion_purple"}[variant]
        h = _flask(b, liquid, 0.045 if variant != "elixir" else 0.035, 0.16 if variant != "elixir" else 0.22,
                   square=variant == "poison")
    elif variant == "bread":
        b.merge(sphere(0.1, "bread", 4, 8, center=(0.0, 0.0, 0.0), stretch=(0.7, 0.55, 1.4), hemisphere=True))
        h = 0.06
    elif variant == "apple":
        b.merge(sphere(0.04, "apple", 4, 7, center=(0.0, 0.04, 0.0), stretch=(1.0, 0.9, 1.0)))
        b.merge(rod(0.003, 0.002, 0.07, 0.09, "dark_wood", 4))
        h = 0.08
    elif variant == "cheese":
        b.merge(extrude([(0.0, 0.0), (0.0, 0.07), (0.16, 0.0)], 0.12, {"default": "cheese", "back": "leather_red"}))
        h = 0.07
    elif variant == "ham":
        b.merge(sphere(0.07, "meat", 4, 7, center=(0.0, 0.06, 0.04), stretch=(0.9, 0.8, 1.2)))
        b.merge(bar_z(0.012, -0.1, 0.0, "bone", y=0.06))
        b.merge(sphere(0.018, "bone", 3, 5, center=(0.0, 0.06, -0.1)))
        h = 0.12
    elif variant == "scroll":
        b.merge(cylinder(0.025, 0.025, 0.24, "parchment", 8, "x", (0.0, 0.025, 0.0)))
        b.merge(cylinder(0.027, 0.027, 0.02, rng.pick(["cloth_red", "cloth_blue", "trim_gold"]), 8, "x",
                         (0.0, 0.025, 0.0)))
        h = 0.05
    elif variant == "book":
        cover = rng.pick(["book_red", "book_blue", "book_brown"])
        b.merge(box(0.17, 0.05, 0.23, {"default": "pages", "top": cover, "bottom": cover, "left": cover},
                    center=(0.0, 0.025, 0.0)))
        h = 0.05
    elif variant == "bottle":
        b.merge(cylinder(0.035, 0.035, 0.18, "glass", 8, "y", (0.0, 0.09, 0.0)))
        b.merge(cylinder(0.036, 0.036, 0.07, "parchment", 8, "y", (0.0, 0.09, 0.0)))
        b.merge(cylinder(0.035, 0.012, 0.05, "glass", 8, "y", (0.0, 0.205, 0.0)))
        b.merge(rod(0.012, 0.012, 0.23, 0.28, "glass", 6))
        h = 0.28
    elif variant == "medkit":
        b.merge(box(0.3, 0.2, 0.1, {"default": "paint_white", "front": "medic_cross", "back": "medic_cross"},
                    center=(0.0, 0.1, 0.0)))
        b.merge(box(0.1, 0.03, 0.03, "polymer", center=(0.0, 0.215, 0.0)))
        h = 0.2
    elif variant == "stim":
        b.merge(rod(0.012, 0.012, 0.0, 0.12, "glass", 6))
        b.merge(rod(0.009, 0.009, 0.01, 0.11, "neon_cyan", 6))
        b.merge(rod(0.015, 0.015, 0.12, 0.15, "chrome", 6))
        b.merge(rod(0.002, 0.001, -0.03, 0.0, "chrome", 3))
        h = 0.15
    else:  # ration pack
        b.merge(box(0.14, 0.04, 0.2, {"default": rng.pick(["cloth_olive", "plastic_grey", "canvas"]),
                                      "top": "parchment"}, center=(0.0, 0.02, 0.0)))
        h = 0.04
    m = one(f"consumable_{variant}_{seed}", b, "consumable", hold="item")
    asm.add_socket(m, "grip", (0.0, h / 2, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.03, kind="grip")
    base_flat(m, 0.0)
    return m


# =========================================================================== treasure

TREASURE = ["coin", "coin_stack", "coin_pile", "gem", "gold_bar", "ring", "crown", "goblet", "key", "idol", "chest",
            "data_chip"]
GEMS = ["gem_red", "gem_blue", "gem_green", "gem_purple", "gem_yellow"]


def _coin(b, x, y, z, r=0.013):
    b.merge(cylinder(r, r, 0.003, "gold", 8, "y", (x, y + 0.0015, z), cap_mats=("coin", "coin")))


def _cut_gem(b, mat, r, y):
    b.merge(cylinder(0.001, r, r * 0.7, mat, 8, "y", (0.0, y + r * 0.35, 0.0)))  # the pavilion, point down
    b.merge(cylinder(r, r * 0.6, r * 0.4, mat, 8, "y", (0.0, y + r * 0.9, 0.0)))  # the crown, table up


def treasure(variant="coin", seed=0):
    """Loot: coins, gems, gold, jewellery, a key, an idol, a chest that opens
    (its "lid" swings on a hinge) and a data chip."""
    rng = rng_for("treasure", variant, seed)
    b = Mesh()
    extra = None
    head = None
    if variant == "coin":
        _coin(b, 0.0, 0.0, 0.0)
    elif variant == "coin_stack":
        for k in range(rng.randint(5, 12)):
            _coin(b, rng.uniform(-0.001, 0.001), k * 0.003, rng.uniform(-0.001, 0.001))
    elif variant == "coin_pile":
        b.merge(cylinder(0.12, 0.02, 0.06, "gold", 10, "y", (0.0, 0.03, 0.0)))
        for _ in range(16):
            a, r = rng.uniform(0, TAU), rng.uniform(0.0, 0.12)
            _coin(b, math.cos(a) * r, 0.06 * (1 - r / 0.12) - 0.001, math.sin(a) * r)
    elif variant == "gem":
        _cut_gem(b, rng.pick(GEMS), 0.025, 0.0)
    elif variant == "gold_bar":
        b.merge(box(0.08, 0.04, 0.18, "gold", center=(0.0, 0.02, 0.0), top=(0.75, 0.88)))
    elif variant == "ring":
        b.merge(hoop(0.011, 0.0025, rng.pick(["gold", "silver"]), 0.0, 10, "z", centre=(0.0, 0.011, 0.0)))
        b.merge(sphere(0.005, rng.pick(GEMS), 2, 6, center=(0.0, 0.024, 0.0)))
    elif variant == "crown":
        r = 0.095
        b.merge(cylinder(r, r * 1.05, 0.05, "gold", 12, "y", (0.0, 0.025, 0.0)))
        for k in range(8):
            a = k * TAU / 8
            b.merge(cylinder(0.018, 0.001, 0.06, "gold", 4, "y", (math.cos(a) * r, 0.08, math.sin(a) * r)))
            b.merge(sphere(0.008, rng.pick(GEMS), 2, 5, center=(math.cos(a) * r * 1.04, 0.025, math.sin(a) * r * 1.04)))
        head = 0.0
    elif variant == "goblet":
        mat = rng.pick(["gold", "silver", "bronze"])
        b.merge(cylinder(0.04, 0.035, 0.008, mat, 8, "y", (0.0, 0.004, 0.0)))
        b.merge(rod(0.007, 0.007, 0.008, 0.08, mat))
        b.merge(cylinder(0.012, 0.045, 0.08, mat, 8, "y", (0.0, 0.12, 0.0)))
        b.merge(sphere(0.006, rng.pick(GEMS), 2, 5, center=(0.0, 0.11, 0.035)))
    elif variant == "key":
        b.merge(hoop(0.018, 0.004, "iron" if rng.random() < 0.5 else "brass", 0.0, 8, "z", centre=(0.0, 0.02, 0.0)))
        b.merge(rod(0.004, 0.004, 0.038, 0.12, "iron"))
        b.merge(box(0.004, 0.03, 0.02, "iron", center=(0.0, 0.105, 0.011)))
    elif variant == "idol":
        mat = rng.pick(["gold", "bronze", "bone", "crystal"])
        b.merge(box(0.07, 0.03, 0.06, mat, center=(0.0, 0.015, 0.0)))
        b.merge(box(0.05, 0.08, 0.04, mat, center=(0.0, 0.07, 0.0), top=(0.8, 0.8)))
        b.merge(sphere(0.03, mat, 3, 6, center=(0.0, 0.135, 0.0)))
        for s in (-1, 1):
            b.merge(sphere(0.006, rng.pick(GEMS), 2, 4, center=(s * 0.011, 0.14, 0.026)))
    elif variant == "chest":
        w, d, hgt = 0.7, 0.45, 0.35
        wood = rng.pick(["oak", "dark_wood"])
        band = rng.pick(["iron", "brass"])
        b.merge(box(w, hgt, d, wood, center=(0.0, hgt / 2, 0.0)))
        for x in (-0.25, 0.25):
            b.merge(box(0.05, hgt + 0.01, d + 0.01, band, center=(x, hgt / 2, 0.0)))
        b.merge(box(0.07, 0.09, 0.02, band, center=(0.0, hgt - 0.05, d / 2 + 0.01)))
        def arch(r):  # a half-round profile (z, y) from the hinge at z = 0 over to the front
            return [(d / 2 - math.cos(a) * r, math.sin(a) * r) for a in (math.pi * k / 6 for k in range(7))]
        lid = Mesh()  # in the hinge's space: the hinge runs along the back top edge
        lid.merge(extrude(arch(d / 2), w, wood))
        for x in (-0.25, 0.25):
            lid.merge(extrude(arch(d / 2 + 0.008), 0.05, band, x_center=x))
        extra = ("lid", lid, (0.0, hgt, -d / 2))
    else:  # data chip
        b.merge(box(0.05, 0.004, 0.07, {"default": "panel_dark", "top": "screen"}, center=(0.0, 0.002, 0.0)))
        b.merge(box(0.04, 0.005, 0.01, "gold", center=(0.0, 0.0025, 0.03)))
    m = one(f"treasure_{variant}_{seed}", b, "treasure")
    if extra:
        name, mesh_, at = extra
        m.add(name, mesh_, at, parent="body")
        H.joint(m, name, "x", -1.6, 0.0)
    lo, hi = b.bounds()
    asm.add_socket(m, "grip", (0.0, (lo[1] + hi[1]) / 2, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.03,
                   kind="grip")
    base_flat(m, lo[1] if variant != "crown" else 0.0)
    if head is not None:
        asm.add_socket(m, "head", (0.0, head + 0.01, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.1, kind="head")
    m.meta["hold"] = "item"
    return m


def treasure_clips(variant, seed):
    return asm.joint_clips(lambda: treasure(variant, seed), 8, 8, "open")


# =========================================================================== worn gear

GEAR = ["backpack", "quiver", "bedroll", "pouch", "satchel", "canteen", "holster", "sheath"]
BACK_GEAR = {"backpack", "quiver", "bedroll"}


def gear(variant="backpack", seed=0):
    """Packs worn on the "back" socket (they hang behind it, along -Z) and
    pouches, holsters and sheaths worn on a hip (they stand out along +X)."""
    rng = rng_for("gear", variant, seed)
    cloth = rng.pick(["canvas", "leather", "leather_dark", "cloth_brown", "cloth_olive"])
    b = Mesh()
    if variant == "backpack":
        b.merge(box(0.32, 0.42, 0.18, cloth, center=(0.0, -0.18, -0.1)))
        b.merge(box(0.33, 0.14, 0.19, rng.pick(["leather", "leather_dark"]), center=(0.0, -0.02, -0.1)))
        b.merge(box(0.22, 0.16, 0.06, cloth, center=(0.0, -0.26, -0.21)))
        if rng.random() < 0.6:
            b.merge(cylinder(0.07, 0.07, 0.42, rng.pick(["cloth_green", "cloth_red", "cloth_grey"]), 8, "x",
                             (0.0, 0.1, -0.1)))
    elif variant == "quiver":
        tilt = translate(0.0, -0.15, -0.08)
        q = rod(0.055, 0.05, -0.3, 0.3, rng.pick(["leather", "leather_red", "leather_dark"]), 8)
        q.merge(cylinder(0.058, 0.058, 0.04, "trim_gold", 8, "y", (0.0, 0.26, 0.0)))
        fl = rng.pick(["cloth_red", "cloth_white", "cloth_blue", "cloth_green"])
        for k in range(6):
            a = k * TAU / 6
            x, z = math.cos(a) * 0.028, math.sin(a) * 0.028
            q.merge(rod(0.004, 0.004, 0.3, 0.38, "wood_light", 3, x=x, z=z))
            q.merge(box(0.002, 0.06, 0.02, fl, center=(x, 0.41, z)))
        b.merge(q.transformed(tilt, rot_z(-0.35)))
    elif variant == "bedroll":
        b.merge(cylinder(0.09, 0.09, 0.5, rng.pick(["cloth_red", "cloth_green", "cloth_brown", "plaid", "knit"]), 8,
                         "x", (0.0, 0.0, -0.1)))
        for x in (-0.15, 0.15):
            b.merge(cylinder(0.095, 0.095, 0.03, "leather_dark", 8, "x", (x, 0.0, -0.1)))
    elif variant == "pouch":
        b.merge(box(0.06, 0.12, 0.12, cloth, center=(0.03, -0.06, 0.0)))
        b.merge(box(0.065, 0.05, 0.125, "leather_dark", center=(0.033, -0.02, 0.0)))
    elif variant == "satchel":
        b.merge(box(0.08, 0.24, 0.3, cloth, center=(0.04, -0.12, 0.0)))
        b.merge(box(0.085, 0.12, 0.305, rng.pick(["leather", "leather_dark"]), center=(0.043, -0.05, 0.0)))
        b.merge(box(0.09, 0.03, 0.04, "brass", center=(0.045, -0.1, 0.0)))
    elif variant == "canteen":
        b.merge(cylinder(0.08, 0.08, 0.05, rng.pick(["iron", "cloth_olive", "leather"]), 10, "x", (0.03, -0.1, 0.0)))
        b.merge(rod(0.012, 0.012, -0.02, 0.0, "polymer", 6, x=0.03))
    elif variant == "holster":
        b.merge(box(0.05, 0.2, 0.08, "leather_dark", center=(0.03, -0.12, 0.0), top=(1.0, 1.2)))
        b.merge(box(0.03, 0.09, 0.04, "polymer", center=(0.03, 0.02, -0.02), shift=(0.0, -0.02)))
    else:  # a sheathed sword hanging back from the hip
        s = Mesh()
        s.merge(box(0.025, 0.8, 0.06, "leather_dark", center=(0.0, -0.4, 0.0), top=(1.0, 0.9)))
        s.merge(box(0.03, 0.05, 0.065, "brass", center=(0.0, -0.78, 0.0)))
        s.merge(box(0.03, 0.025, 0.2, "iron", center=(0.0, 0.012, 0.0)))
        s.merge(rod(0.016, 0.016, 0.025, 0.17, "leather"))
        s.merge(sphere(0.024, "brass", 3, 6, center=(0.0, 0.19, 0.0)))
        b.merge(s.transformed(translate(0.05, 0.0, 0.0), rot_x(0.5)))
    m = one(f"gear_{variant}_{seed}", b, "gear")
    if variant in BACK_GEAR:
        asm.add_socket(m, "back", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", 0.15, kind="back")
    else:
        asm.add_socket(m, "hip", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", 0.08, kind="hip")
    lo, _ = b.bounds()
    base_flat(m, lo[1])
    return m


# =========================================================================== headwear

HEADWEAR = ["wizard_hat", "hood", "cowboy_hat", "straw_hat", "top_hat", "cap", "beanie", "hard_hat", "police_cap",
            "chef_hat", "nasal_helm", "great_helm", "horned_helm", "circlet", "headset", "visor", "goggles"]
EYEWEAR = {"visor", "goggles"}

# A head as hats see it (`size` is its width w): a cranium rising 0.55 w above
# the brow line, 1.12 times as deep as it is wide; the chin about 0.75 w below
# the brow and the eyes 0.17 w below it. Characters build their heads to match.
CROWN = 0.55
DEPTH = 1.12


def _shell(w, scale, y_low, mat, open_front=None, lat=4, lon=12, top=CROWN, open_below=0.0):
    """A shell over the cranium (scaled out by `scale`), carried straight down
    to y_low below the brow; open_front (radians either side of +Z) leaves
    the face open below the height open_below (the brow, unless given)."""
    a, c = w / 2 * scale, w / 2 * DEPTH * scale
    rings, ys = [], []
    if y_low < 0:
        for y in (y_low, y_low / 2):
            rings.append([(math.sin(k * TAU / lon) * a, y, math.cos(k * TAU / lon) * c) for k in range(lon)])
            ys.append(y)
    for i in range(lat + 1):
        phi = math.pi / 2 * i / lat
        r = math.cos(phi) if i < lat else 0.06
        y = math.sin(phi) * w * top * scale
        rings.append([(math.sin(k * TAU / lon) * a * r, y, math.cos(k * TAU / lon) * c * r) for k in range(lon)])
        ys.append(y)
    m = Mesh()
    centre = (0.0, w * 0.1, 0.0)
    for j in range(len(rings) - 1):
        for k in range(lon):
            k2 = (k + 1) % lon
            mid = (k + 0.5) * TAU / lon  # 0 faces +Z
            if open_front and ys[j] < open_below - 0.001 and abs(math.atan2(math.sin(mid), math.cos(mid))) < open_front:
                continue
            m.poly([rings[j][k], rings[j][k2], rings[j + 1][k2], rings[j + 1][k]], mat, outward=centre)
    return m


def _brim(w, r_out, mat, y=0.0, droop=0.0, curl=0.0, thick=0.01, lon=14):
    """A flat (or drooping, side-curled) hat brim around the crown."""
    a, c = w / 2 * 1.06, w / 2 * DEPTH * 1.06
    inner = [(math.sin(k * TAU / lon) * a, y, math.cos(k * TAU / lon) * c) for k in range(lon)]
    outer = [(math.sin(k * TAU / lon) * a * r_out, y - droop + curl * math.sin(k * TAU / lon) ** 2,
              math.cos(k * TAU / lon) * c * r_out) for k in range(lon)]
    m = Mesh()
    for k in range(lon):
        k2 = (k + 1) % lon
        top = [inner[k], inner[k2], outer[k2], outer[k]]
        m.poly(top, mat, outward=(0.0, y - 1.0, 0.0))
        m.poly([(p[0], p[1] - thick, p[2]) for p in top], mat, outward=(0.0, y + 1.0, 0.0))
    for k in range(lon):
        k2 = (k + 1) % lon
        m.poly([outer[k], outer[k2], (outer[k2][0], outer[k2][1] - thick, outer[k2][2]),
                (outer[k][0], outer[k][1] - thick, outer[k][2])], mat, outward=(0.0, y, 0.0))
    return m


def headwear(variant="wizard_hat", seed=0, size=0.16):
    """Hats, hoods and helmets (on the "head" socket, at the brow line) and
    eyewear (on "eyes"), fitted to a head `size` metres wide."""
    rng = rng_for("headwear", variant, seed)
    w = size
    b = Mesh()
    sock = "head"
    if variant == "wizard_hat":
        cloth = rng.pick(["cloth_purple", "cloth_blue", "cloth_navy", "cloth_maroon", "cloth_grey"])
        b.merge(_brim(w, 2.0, cloth, droop=0.02 * w / 0.16))
        tip = (rng.uniform(-0.3, 0.3) * w, w * 2.6, -w * 0.5)
        b.merge(tube([(0.0, 0.0, 0.0), (0.0, w * 1.1, -w * 0.05), (tip[0] * 0.5, w * 2.0, -w * 0.25), tip],
                     [w * 0.56, w * 0.36, w * 0.15, w * 0.02], cloth, 10))
        b.merge(cylinder(w * 0.58, w * 0.56, w * 0.12, "trim_gold", 10, "y", (0.0, w * 0.06, 0.0)))
    elif variant == "hood":
        cloth = rng.pick(["cloth_brown", "cloth_green", "cloth_grey", "cloth_black", "cloth_maroon", "linen"])
        b.merge(_shell(w, 1.16, -w * 1.1, cloth, open_front=1.0, top=CROWN * 1.05))
        if rng.random() < 0.4:  # a pointed tail
            b.merge(cylinder(w * 0.1, 0.001, w * 0.5, cloth, 5, "z", (0.0, w * 0.3, -w * 0.8)).transformed(rot_x(-0.6)))
    elif variant in ("cowboy_hat", "straw_hat"):
        mat = "suede" if variant == "cowboy_hat" else "hay"
        b.merge(_brim(w, 2.3 if variant == "cowboy_hat" else 2.6, mat, curl=0.07 * w / 0.16 if variant == "cowboy_hat"
                      else 0.0, droop=0.0 if variant == "cowboy_hat" else 0.015 * w / 0.16))
        b.merge(_shell(w, 1.08, 0.0, mat, top=CROWN * 1.5))
        b.merge(cylinder(w * 0.6, w * 0.6, w * 0.13, "leather_dark" if variant == "cowboy_hat" else "cloth_red", 12,
                         "y", (0.0, w * 0.07, 0.0)))
    elif variant == "top_hat":
        b.merge(_brim(w, 1.6, "cloth_black", curl=0.04 * w / 0.16))
        b.merge(cylinder(w * 0.56, w * 0.6, w * 1.1, "cloth_black", 12, "y", (0.0, w * 0.55, 0.0)))
        b.merge(cylinder(w * 0.57, w * 0.57, w * 0.15, rng.pick(["cloth_red", "cloth_grey"]),
                         12, "y", (0.0, w * 0.09, 0.0)))
    elif variant in ("cap", "beanie", "hard_hat"):
        mat = {"cap": rng.pick(["cloth_red", "cloth_blue", "cloth_black", "denim", "cloth_green"]),
               "beanie": rng.pick(["knit", "cloth_red", "cloth_grey", "cloth_navy"]),
               "hard_hat": rng.pick(["paint_yellow", "paint_white", "paint_red"])}[variant]
        b.merge(_shell(w, 1.08 if variant != "hard_hat" else 1.15, -w * 0.08, mat, top=CROWN * 1.05))
        if variant == "cap":
            b.merge(slab([(-w * 0.45, 0.0), (w * 0.45, 0.0), (w * 0.3, w * 0.55), (-w * 0.3, w * 0.55)], 0.0,
                         w * 0.03, mat).transformed(translate(0.0, -w * 0.02, w * 0.45), rot_x(math.pi / 2 + 0.12)))
        elif variant == "beanie":
            b.merge(cylinder(w * 0.6, w * 0.6, w * 0.18, mat, 12, "y", (0.0, -w * 0.02, 0.0)))
        else:
            b.merge(_brim(w * 1.08, 1.25, mat, y=-w * 0.06))
            b.merge(box(w * 0.12, w * 0.08, w * 1.1, mat, center=(0.0, w * 0.6, 0.0)))
    elif variant == "police_cap":
        crown = CROWN * w * 1.05  # the flat top clears the cranium
        oval = scale(1.0, 1.0, DEPTH)
        b.merge(cylinder(w * 0.55, w * 0.66, crown, "cloth_navy", 12, "y", (0.0, crown / 2, 0.0)).transformed(oval))
        b.merge(cylinder(w * 0.72, w * 0.72, w * 0.08, "cloth_navy", 12, "y", (0.0, crown, 0.0)).transformed(oval))
        b.merge(slab([(-w * 0.4, 0.0), (w * 0.4, 0.0), (w * 0.28, w * 0.3), (-w * 0.28, w * 0.3)], 0.0, w * 0.025,
                     "paint_black").transformed(translate(0.0, 0.0, w * 0.5), rot_x(math.pi / 2 + 0.35)))
        b.merge(box(w * 0.14, w * 0.14, w * 0.02, "badge", center=(0.0, w * 0.2, w * 0.68)))
    elif variant == "chef_hat":
        b.merge(cylinder(w * 0.58, w * 0.58, w * 0.2, "cloth_white", 12, "y", (0.0, w * 0.1, 0.0)))
        b.merge(sphere(w * 0.6, "cloth_white", 4, 10, center=(0.0, w * 0.6, 0.0), stretch=(1.1, 0.9, 1.15)))
    elif variant in ("nasal_helm", "horned_helm"):
        metal = rng.pick(["iron", "steel", "bronze"])
        b.merge(_shell(w, 1.12, -w * 0.12, metal, top=CROWN * 1.15))
        b.merge(cylinder(w * 0.63, w * 0.63, w * 0.1, "brass" if metal != "bronze" else "iron", 12, "y",
                         (0.0, -w * 0.06, 0.0)))
        b.merge(box(w * 0.07, w * 0.4, w * 0.04, metal, center=(0.0, -w * 0.22, w * 0.64)))
        if variant == "horned_helm":
            for s in (-1, 1):
                b.merge(tube([(s * w * 0.5, w * 0.2, 0.0), (s * w * 0.85, w * 0.35, 0.0), (s * w * 1.0, w * 0.75, -w * 0.1),
                              (s * w * 0.9, w * 1.05, -w * 0.15)], [w * 0.11, w * 0.08, w * 0.05, w * 0.01], "bone", 6))
    elif variant == "great_helm":
        metal = rng.pick(["plate", "steel", "plate_dark"])
        b.merge(_shell(w, 1.15, -w * 0.95, metal, top=CROWN * 1.0))
        b.merge(box(w * 0.85, w * 0.05, w * 0.1, "paint_black", center=(0.0, -w * 0.17, w * 0.62)))
        b.merge(box(w * 0.06, w * 0.7, w * 0.06, "brass", center=(0.0, -w * 0.45, w * 0.64)))
    elif variant == "circlet":
        b.merge(hoop(w * 0.56, w * 0.02, rng.pick(["gold", "silver"]), 0.0, 14, "y", squash=DEPTH))
        b.merge(sphere(w * 0.05, rng.pick(GEMS), 2, 6, center=(0.0, 0.0, w * 0.63)))
    elif variant == "headset":
        arch = [(math.cos(a) * w * 0.6, math.sin(a) * w * 0.62, 0.0) for a in (math.pi * k / 8 for k in range(9))]
        b.merge(tube(arch, w * 0.03, "polymer", 5))
        for s in (-1, 1):
            b.merge(cylinder(w * 0.18, w * 0.18, w * 0.12, "polymer", 8, "x", (s * w * 0.6, -w * 0.3, 0.0)))
        b.merge(tube([(w * 0.62, -w * 0.35, 0.0), (w * 0.55, -w * 0.6, w * 0.4), (w * 0.15, -w * 0.62, w * 0.62)],
                     w * 0.02, "polymer", 4))
    else:  # eyewear, on the eye line
        sock = "eyes"
        if variant == "visor":
            arc = [(math.sin(a) * w * 0.62, 0.0, math.cos(a) * w * 0.66) for a in
                   (k * 0.25 - 1.5 for k in range(13))]
            for p, q in zip(arc, arc[1:]):
                b.merge(slab([(0.0, -w * 0.1), (1.0, -w * 0.1), (1.0, w * 0.1), (0.0, w * 0.1)], 0.0, 1.0, "visor")
                        .transformed(_between(p, q, w * 0.02)))
            b.merge(hoop(w * 0.6, w * 0.02, "polymer", w * 0.11, 14, "y", squash=DEPTH))
        else:
            for s in (-1, 1):
                b.merge(cylinder(w * 0.13, w * 0.13, w * 0.1, "brass", 8, "z", (s * w * 0.18, 0.0, w * 0.62),
                                 cap_mats=("brass", "glass")))
            b.merge(hoop(w * 0.58, w * 0.03, "leather_dark", 0.0, 14, "y", squash=DEPTH))
    m = one(f"headwear_{variant}_{seed}", b, "headwear")
    asm.add_socket(m, sock, (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", w / 2, kind=sock)
    asm.add_socket(m, "base", (0.0, -w * (0.95 if variant == "great_helm" else 0.1), 0.0), (0.0, -1.0, 0.0),
                   (0.0, 0.0, 1.0), "body", w / 2)
    return m


def _between(p, q, depth):
    """A matrix taking the unit slab (x 0..1, z 0..1) to span p..q, `depth` thick, facing out."""
    d = sub(q, p)
    length_ = math.hypot(d[0], d[2])
    a = math.atan2(d[0], d[2])
    return compose(translate(*p), rot_y(a - math.pi / 2), scale(length_, 1.0, depth))


# =========================================================================== registry

_T = ("item",)
register("items", "melee", melee, MELEE, _T + ("weapon", "melee"), LAYOUT)
register("items", "ranged", ranged, RANGED, _T + ("weapon", "ranged"), LAYOUT)
register("items", "shield", shield, SHIELDS, _T + ("armour", "shield"), LAYOUT)
register("items", "magic", magic, MAGIC, _T + ("magic", "fantasy"), LAYOUT)
register("items", "tool", tool, TOOLS, _T + ("tool",), LAYOUT)
register("items", "resource", resource, RESOURCES, _T + ("resource", "work", "loot"), LAYOUT)
register("items", "consumable", consumable, CONSUMABLES, _T + ("consumable", "loot"), LAYOUT)
register("items", "treasure", treasure, TREASURE, _T + ("treasure", "loot"), LAYOUT, clips=treasure_clips)
register("items", "gear", gear, GEAR, _T + ("gear", "wearable"), LAYOUT)
register("items", "headwear", headwear, HEADWEAR, _T + ("headwear", "wearable"), LAYOUT,
         params={"size": Param(0.16, 0.08, 0.6, "the head's width, metres")})
