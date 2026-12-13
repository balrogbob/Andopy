"""Kitbash kit: parts to build bigger models and prefabs from.

Mechanical parts (joints, pistons, link plates, gears, rotors, fasteners,
caps), pipes and cables, panels, housings, beams and trusses, ladders and
rails; architectural trims (columns, arches, mouldings, balustrades,
ornaments, window frames, buttresses); fantasy pieces (crystals, braziers,
lanterns, chains, rune stones, banners); assemblies built from those parts
(robot arms, turret mounts, mech legs, cranes...) and a greebler that packs
small parts onto a surface.

Every part has sockets (see assembly.py) where others snap on: "base" is the
face it stands on (normal -y), pipes and beams have "end_a" and "end_b",
panels have "back". Moving parts (hinge leaves, piston rods, rotors, gears)
are separate parts listed in meta["joints"], so assemblies can animate them.
Most parts take parameters (size, length, radius...): `python -m procibattle
kits` lists them. Textures repeat every half metre (mesh.uv_density), so
small and large parts share one texel density.

Atlas layout: "kitbash". Standard library only.
"""

import math
import random

from .. import assembly as asm
from .. import shapes as S
from ..mesh import Mesh, Model, box, compose, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register

TAU = 2 * math.pi
CELL = 0.5  # metres per texture tile
LAYOUT = "kitbash"

# colour schemes the seed picks from: body, trim, dark, accent, shiny metal
SCHEMES = [
    {"body": "panel_light", "trim": "panel_dark", "dark": "gunmetal", "accent": "paint_orange", "shiny": "chrome"},
    {"body": "panel_dark", "trim": "panel_lines", "dark": "carbon", "accent": "paint_yellow", "shiny": "chrome"},
    {"body": "paint_yellow", "trim": "panel_dark", "dark": "gunmetal", "accent": "hazard", "shiny": "metal"},
    {"body": "paint_white", "trim": "panel_light", "dark": "carbon", "accent": "paint_blue", "shiny": "chrome"},
    {"body": "paint_green", "trim": "gunmetal", "dark": "iron", "accent": "paint_red", "shiny": "metal"},
    {"body": "paint_red", "trim": "panel_dark", "dark": "gunmetal", "accent": "paint_white", "shiny": "chrome"},
    {"body": "plate_bolted", "trim": "panel_dark", "dark": "rust", "accent": "paint_yellow", "shiny": "brass"},
    {"body": "paint_blue", "trim": "panel_light", "dark": "gunmetal", "accent": "paint_orange", "shiny": "chrome"},
]
STONES = ["ashlar", "sandstone", "marble", "stone", "carved", "moss_stone"]


def _rng(*key):
    return random.Random("kitbash-" + "-".join(map(str, key)))


def _scheme(rng):
    return dict(rng.choice(SCHEMES))


def _model(name, **meta):
    return Model(name, dict(meta, atlas=LAYOUT))


def _one(name, mesh, **meta):
    m = _model(name, **meta)
    m.add("body", mesh)
    return m


def _base_socket(m, y=0.0, size=0.2, part="body"):
    asm.add_socket(m, "base", (0.0, y, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), part, size)


def _top_socket(m, y, size=0.2, part="body", name="top"):
    asm.add_socket(m, name, (0.0, y, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part, size)


def _joint(m, part, axis, lo=-0.6, hi=0.6, kind="rotate", spin=None):
    j = {"part": part, "axis": axis, "type": kind, "range": [lo, hi]}
    if spin:
        j["spin"] = spin
    m.meta.setdefault("joints", []).append(j)


def cyl(r, h, mat, sides=12, y0=0.0, r1=None):
    """Upright cylinder (or cone) from y0 to y0 + h."""
    return S.lathe([(r, y0), (r if r1 is None else r1, y0 + h)], sides, mat)


def strut(a, b, w, mat, d=None, round_=False):
    """A bar from point a to point b, w wide (and d deep)."""
    d = w if d is None else d
    v = tuple(b[i] - a[i] for i in range(3))
    length = math.sqrt(sum(c * c for c in v))
    if length < 1e-6:
        return Mesh()
    piece = cyl(w / 2, length, mat, 8) if round_ else box(w, length, d, mat, center=(0.0, length / 2, 0.0))
    return piece.transformed(asm.frame(a, v))


def on_x(mesh):
    """Turn a mesh built along +z (a plate) so its thickness runs along x."""
    return mesh.transformed(rot_y(-math.pi / 2))


def lay_flat(mesh):
    """Turn a mesh built in the xy plane (a plate, facing +z) to lie on the ground, facing up."""
    return mesh.transformed(rot_x(-math.pi / 2))


def ear(width, height, r, thick, hole, mat):
    """A clevis ear: a plate in the yz plane, flat foot at y=0, round top with a hole at height."""
    outline = S.hull2d(S.rect(width, 0.02, 0.0, 0.01) + S.circle(r, 12, 0.0, height))
    return on_x(S.plate(outline, thick, mat, holes=[S.circle(hole, 10, 0.0, height)], bevel=thick * 0.15))


def ring_of(mesh, n, radius, y=0.0, phase=0.0):
    """n copies of mesh around the y axis."""
    out = Mesh()
    for i in range(n):
        a = phase + TAU * i / n
        out.merge(mesh, compose(translate(math.cos(a) * radius, y, math.sin(a) * radius), rot_y(-a)))
    return out


def hex_bolt(r, mat="chrome", h=None):
    h = r * 0.7 if h is None else h
    return S.lathe([(r * 1.35, 0.0), (r * 1.35, h * 0.25), (r, h * 0.3), (r, h)], 6, mat)


def bolt_ring(n, radius, r, y, mat="chrome"):
    return ring_of(hex_bolt(r, mat), n, radius, y)


# --------------------------------------------------------------------------- joints

def joint(variant="clevis", seed=0, size=0.4):
    """Pivots and mounts. The moving piece is the part "arm" (or "top"), which
    turns about the axis in meta["joints"]; its socket "arm" is where the
    next piece goes."""
    rng = _rng("joint", variant, seed)
    c = _scheme(rng)
    s = size
    m = _model(f"joint_{variant}_{seed}", kind="joint", size=s)
    with uv_density(CELL):
        if variant == "clevis":
            body = S.bevel_box(s, s * 0.18, s * 0.8, s * 0.03, c["body"], (0.0, s * 0.09, 0.0))
            for x in (-0.32 * s, 0.32 * s):
                body.merge(ear(s * 0.55, s * 0.55, s * 0.24, s * 0.12, s * 0.09, c["trim"]).transformed(
                    translate(x, s * 0.18, 0.0)))
            body.merge(cyl(s * 0.085, s * 0.86, c["shiny"], 10).transformed(
                compose(translate(-0.43 * s, s * 0.73, 0.0), rot_z(-math.pi / 2))))
            body.merge(bolt_ring(4, s * 0.3, s * 0.04, s * 0.18, c["shiny"]).transformed(rot_y(math.pi / 4)))
            m.add("body", body)
            tongue = S.plate(S.hull2d(S.circle(s * 0.2, 12) + S.rect(s * 0.32, 0.02, 0.0, s * 0.9)), s * 0.4,
                             {"face": c["body"], "side": c["trim"]}, holes=[], bevel=s * 0.03)
            m.add("arm", on_x(tongue), (0.0, s * 0.73, 0.0), parent="body")
            _joint(m, "arm", "x", -1.0, 1.0)
            asm.add_socket(m, "arm", (0.0, s * 0.9, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "arm", s * 0.3)
        elif variant == "hinge":
            leaf = S.bevel_box(s, s * 0.06, s * 0.5, s * 0.015, c["body"], (0.0, s * 0.03, -s * 0.25))
            leaf.merge(cyl(s * 0.07, s * 0.3, c["trim"], 10).transformed(
                compose(translate(-0.5 * s, s * 0.07, 0.0), rot_z(-math.pi / 2))))
            leaf.merge(cyl(s * 0.07, s * 0.3, c["trim"], 10).transformed(
                compose(translate(0.2 * s, s * 0.07, 0.0), rot_z(-math.pi / 2))))
            m.add("body", leaf)
            flap = S.bevel_box(s, s * 0.06, s * 0.5, s * 0.015, c["body"], (0.0, 0.0, s * 0.25))
            flap.merge(cyl(s * 0.07, s * 0.38, c["trim"], 10).transformed(
                compose(translate(-0.19 * s, 0.0, 0.0), rot_z(-math.pi / 2))))
            flap.merge(cyl(s * 0.03, s * 1.04, c["shiny"], 8).transformed(
                compose(translate(-0.52 * s, 0.0, 0.0), rot_z(-math.pi / 2))))
            m.add("arm", flap, (0.0, s * 0.07, 0.0), parent="body")
            _joint(m, "arm", "x", -1.4, 0.2)
            asm.add_socket(m, "arm", (0.0, 0.03, s * 0.3), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "arm", s * 0.3)
        elif variant == "knuckle":
            body = S.bevel_box(s * 0.7, s * 0.5, s * 0.7, s * 0.06, c["body"], (0.0, s * 0.25, 0.0))
            body.merge(cyl(s * 0.3, s * 0.08, c["trim"], 12, s * 0.5))
            m.add("body", body)
            top = cyl(s * 0.26, s * 0.18, c["dark"], 12)
            top.merge(S.bevel_box(s * 0.36, s * 0.5, s * 0.36, s * 0.04, c["body"], (0.0, s * 0.4, 0.0)))
            top.merge(bolt_ring(6, s * 0.2, s * 0.03, s * 0.18, c["shiny"]))
            m.add("arm", top, (0.0, s * 0.58, 0.0), parent="body")
            _joint(m, "arm", "y", -1.2, 1.2)
            asm.add_socket(m, "arm", (0.0, s * 0.65, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "arm", s * 0.18)
        elif variant == "universal":
            def yoke(mat):
                y = S.bevel_box(s * 0.5, s * 0.12, s * 0.3, s * 0.02, mat, (0.0, s * 0.06, 0.0))
                for x in (-0.2 * s, 0.2 * s):
                    y.merge(ear(s * 0.28, s * 0.3, s * 0.14, s * 0.08, s * 0.05, mat).transformed(
                        translate(x, s * 0.12, 0.0)))
                return y
            base = cyl(s * 0.18, s * 0.2, c["dark"], 12)
            base.merge(yoke(c["body"]).transformed(translate(0.0, s * 0.2, 0.0)))
            m.add("body", base)
            cross = S.bevel_box(s * 0.2, s * 0.2, s * 0.2, s * 0.03, c["shiny"])
            cross.merge(cyl(s * 0.05, s * 0.5, c["shiny"], 8).transformed(compose(translate(-0.25 * s, 0, 0), rot_z(-math.pi / 2))))
            cross.merge(cyl(s * 0.05, s * 0.5, c["shiny"], 8).transformed(compose(translate(0, 0, -0.25 * s), rot_x(math.pi / 2))))
            m.add("cross", cross, (0.0, s * 0.62, 0.0), parent="body")
            # the same yoke upside down and turned 90 degrees: its pin holes meet the cross
            top = yoke(c["trim"]).transformed(compose(translate(0.0, s * 0.42, 0.0), rot_y(math.pi / 2), rot_x(math.pi)))
            top.merge(cyl(s * 0.18, s * 0.2, c["dark"], 12, s * 0.42))
            m.add("arm", top, (0.0, 0.0, 0.0), parent="cross")
            _joint(m, "cross", "x", -0.5, 0.5)
            _joint(m, "arm", "z", -0.5, 0.5)
            asm.add_socket(m, "arm", (0.0, s * 0.62, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "arm", s * 0.18)
        elif variant == "ball":
            cup = S.lathe([(s * 0.42, 0.0), (s * 0.42, s * 0.1), (s * 0.3, s * 0.14), (s * 0.3, s * 0.3),
                           (s * 0.22, s * 0.4)], 12, c["body"])
            m.add("body", cup)
            ball = sphere(s * 0.24, c["shiny"], 5, 10)
            ball.merge(cyl(s * 0.1, s * 0.5, c["trim"], 10, s * 0.1))
            m.add("arm", ball, (0.0, s * 0.36, 0.0), parent="body")
            _joint(m, "arm", "x", -0.5, 0.5)
            asm.add_socket(m, "arm", (0.0, s * 0.6, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "arm", s * 0.1)
        elif variant == "turntable":
            base = S.lathe([(s * 0.75, 0.0), (s * 0.75, s * 0.12), (s * 0.68, s * 0.16), (s * 0.6, s * 0.16)], 16,
                           c["body"])
            base.merge(bolt_ring(12, s * 0.66, s * 0.03, s * 0.14, c["shiny"]))
            m.add("body", base)
            top = S.lathe([(s * 0.58, 0.0), (s * 0.58, s * 0.1), (s * 0.4, s * 0.14), (s * 0.4, s * 0.22)], 16,
                          c["trim"])
            top.merge(S.bevel_box(s * 0.12, s * 0.06, s * 0.3, s * 0.01, c["accent"], (0.0, s * 0.1, s * 0.45)))
            m.add("arm", top, (0.0, s * 0.16, 0.0), parent="body")
            _joint(m, "arm", "y", -math.pi, math.pi)
            asm.add_socket(m, "arm", (0.0, s * 0.22, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "arm", s * 0.4)
        else:
            raise ValueError(variant)
    _base_socket(m, 0.0, s * 0.4)
    return m


# --------------------------------------------------------------------------- pistons

def piston(variant="hydraulic", seed=0, length=1.2, radius=0.08, extend=0.5):
    """A cylinder and rod along +y. The rod is the part "rod"; it slides out by
    `extend` (0..1) of its stroke, which is length * 0.45."""
    rng = _rng("piston", variant, seed)
    c = _scheme(rng)
    L, r = length, radius
    stroke = L * 0.45
    m = _model(f"piston_{variant}_{seed}", kind="piston", stroke=round(stroke, 4))
    with uv_density(CELL):
        if variant == "pneumatic":
            barrel = S.bevel_box(r * 2.4, L * 0.55, r * 2.4, r * 0.3, c["body"], (0.0, L * 0.3, 0.0))
            barrel.merge(S.bevel_box(r * 2.8, L * 0.06, r * 2.8, r * 0.1, c["trim"], (0.0, L * 0.05, 0.0)))
            barrel.merge(S.bevel_box(r * 2.8, L * 0.06, r * 2.8, r * 0.1, c["trim"], (0.0, L * 0.56, 0.0)))
            barrel.merge(cyl(r * 0.35, r * 1.6, "brass", 8).transformed(
                compose(translate(r * 1.2, L * 0.15, 0.0), rot_z(-math.pi / 2))))
            rod_r = r * 0.4
        elif variant == "telescopic":
            barrel = S.lathe([(r * 1.4, 0.0), (r * 1.4, L * 0.05), (r * 1.25, L * 0.07), (r * 1.25, L * 0.55),
                              (r * 1.35, L * 0.56), (r * 1.35, L * 0.6), (r * 0.9, L * 0.6)], 12, c["body"])
            rod_r = r * 0.6
        else:
            barrel = S.lathe([(r * 0.7, 0.0), (r * 1.3, 0.0), (r * 1.3, L * 0.06), (r, L * 0.08), (r, L * 0.5),
                              (r * 1.2, L * 0.52), (r * 1.2, L * 0.57), (r * 0.55, L * 0.58)], 12,
                             c["body"], seg_mats=[None, c["trim"], None, None, c["trim"], c["trim"], None])
            barrel.merge(cyl(r * 0.3, r * 1.4, "hose", 8).transformed(
                compose(translate(r * 0.9, L * 0.12, 0.0), rot_z(-math.pi / 2))))
            rod_r = r * 0.5
        barrel.merge(on_x(S.plate(S.stadium(0.0, r * 1.1), r * 0.8, c["trim"], holes=[S.circle(r * 0.4, 8)])).transformed(
            translate(0.0, -r * 0.6, 0.0)))  # mounting eye
        m.add("body", barrel)
        rod = S.lathe([(rod_r, 0.0), (rod_r, L * 0.5), (rod_r * 1.5, L * 0.5), (rod_r * 1.5, L * 0.56)], 10, "chrome")
        rod.merge(on_x(S.plate(S.stadium(0.0, r * 1.0), r * 0.8, c["trim"], holes=[S.circle(r * 0.4, 8)])).transformed(
            translate(0.0, L * 0.56 + r * 0.5, 0.0)))
        if variant == "telescopic":
            inner = S.lathe([(r, 0.0), (r, L * 0.5), (r * 1.1, L * 0.5), (r * 1.1, L * 0.53)], 12, c["trim"])
            m.add("stage", inner, (0.0, L * 0.1 + extend * stroke * 0.5, 0.0), parent="body")
            m.add("rod", rod, (0.0, extend * stroke * 0.5, 0.0), parent="stage")
            _joint(m, "stage", "y", L * 0.1, L * 0.1 + stroke * 0.5, "slide")
            _joint(m, "rod", "y", 0.0, stroke * 0.5, "slide")
        else:
            m.add("rod", rod, (0.0, L * 0.08 + extend * stroke, 0.0), parent="body")
            _joint(m, "rod", "y", L * 0.08, L * 0.08 + stroke, "slide")
    asm.add_socket(m, "base", (0.0, -r * 0.6, 0.0), (0.0, -1.0, 0.0), None, "body", r)
    asm.add_socket(m, "end", (0.0, L * 0.56 + r * 1.5, 0.0), (0.0, 1.0, 0.0), None, "rod", r)
    return m


def piston_clips(variant, seed):
    return asm.joint_clips(lambda: piston(variant, seed), 8, 8, "extend")


# --------------------------------------------------------------------------- link plates and brackets

def link(variant="arm", seed=0, length=0.6, thickness=0.04):
    """Flat linkage pieces in the xy plane (thickness along z). Sockets
    hole_a, hole_b... sit on the front face at each hole."""
    rng = _rng("link", variant, seed)
    c = _scheme(rng)
    L, t = length, thickness
    r = max(L * 0.16, 0.03)
    holes, outline, centres = [], None, []
    if variant == "arm":
        centres = [(-L / 2, 0.0), (L / 2, 0.0)]
        outline = S.stadium(L, r)
        if L > 6 * r:  # a lightening slot down the middle
            holes.append(S.stadium(L - 4.4 * r, r * 0.4))
    elif variant == "plate3":
        centres = [(math.cos(a) * L / 2, math.sin(a) * L / 2) for a in (math.pi / 2, math.pi * 7 / 6, -math.pi / 6)]
        outline = S.lobes(centres, r)
    elif variant == "plate4":
        centres = [(-L / 2, -L / 3), (L / 2, -L / 3), (L / 2, L / 3), (-L / 2, L / 3)]
        outline = S.lobes(centres, r)
        holes.append(S.circle(L * 0.15, 10))
    elif variant == "dogbone":
        centres = [(-L / 2, 0.0), (L / 2, 0.0)]
        outline = S.hull2d(S.circle(r * 1.3, 12, -L / 2) + S.circle(r * 1.3, 12, L / 2))
        outline = [(x, y * (0.55 if abs(x) < L / 2 - r else 1.0)) for x, y in outline]
    elif variant == "gusset":
        centres = [(-L / 2, -L / 2 + r), (L / 2 - r, -L / 2 + r), (-L / 2, L / 2 - r)]
        outline = S.hull2d([(-L / 2 - r * 0.6, -L / 2), (L / 2, -L / 2), (-L / 2 - r * 0.6, L / 2)] +
                           S.circle(r, 8, -L / 2, L / 2 - r) + S.circle(r, 8, L / 2 - r, -L / 2 + r))
        holes.append(S.ccw([(-L * 0.25, -L * 0.25), (L * 0.05, -L * 0.25), (-L * 0.25, L * 0.05)]))
    elif variant == "cam":
        centres = [(0.0, 0.0)]
        outline = S.hull2d(S.circle(L * 0.3, 16) + S.circle(L * 0.15, 10, L * 0.35, 0.0))
    elif variant == "bracket_l":
        m = _model(f"link_{variant}_{seed}", kind="bracket")
        with uv_density(CELL):
            foot = S.plate(S.rounded_rect(L, L * 0.6, r * 0.5), t, c["body"],
                           holes=[S.circle(r * 0.35, 8, -L * 0.3, 0.0), S.circle(r * 0.35, 8, L * 0.3, 0.0)])
            body = lay_flat(foot).transformed(translate(0.0, t / 2, 0.0))
            wall_ = S.plate(S.rounded_rect(L, L * 0.6, r * 0.5), t, c["body"],
                            holes=[S.circle(r * 0.35, 8, -L * 0.3, 0.0), S.circle(r * 0.35, 8, L * 0.3, 0.0)])
            body.merge(wall_.transformed(translate(0.0, L * 0.3, -L * 0.3 + t / 2)))
            for x in (-L * 0.45, L * 0.45):
                g = S.plate([(0.0, 0.0), (L * 0.45, 0.0), (0.0, L * 0.45)], t * 0.8, c["trim"])
                body.merge(on_x(g).transformed(compose(translate(x, t, -L * 0.3 + t), rot_y(math.pi))))
            m.add("body", body)
        _base_socket(m, 0.0, L * 0.3)
        asm.add_socket(m, "wall", (0.0, L * 0.3, -L * 0.3), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", L * 0.3)
        return m
    else:
        raise ValueError(variant)
    holes = holes + [S.circle(r * 0.45, 10, x, y) for x, y in centres]
    m = _model(f"link_{variant}_{seed}", kind="link")
    with uv_density(CELL):
        plate = S.plate(outline, t, {"face": c["body"], "side": c["trim"], "hole": c["dark"]}, holes=holes,
                        bevel=t * 0.2)
        m.add("body", plate)
    for k, (x, y) in enumerate(centres):
        asm.add_socket(m, "hole_" + "abcd"[k], (x, y, t / 2), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", r * 0.45)
    asm.add_socket(m, "back", (0.0, 0.0, -t / 2), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", r)
    return m


# --------------------------------------------------------------------------- gears

def gear(variant="spur", seed=0, radius=0.3, teeth=16, thickness=0.06):
    """Gears and wheels in the xy plane, turning about z. The part "gear"
    spins; its clip turns it one tooth per loop, so it repeats seamlessly."""
    rng = _rng("gear", variant, seed)
    c = _scheme(rng)
    R, t = radius, thickness
    m = _model(f"gear_{variant}_{seed}", kind="gear", teeth=teeth)
    with uv_density(CELL):
        hub = S.lathe([(R * 0.2, 0.0), (R * 0.2, t * 1.6)], 12, c["dark"]).transformed(
            compose(translate(0.0, 0.0, -t * 0.8), rot_x(math.pi / 2)))
        if variant == "spur":
            g = S.plate(S.gear(R * 0.88, R, teeth), t, {"face": c["shiny"], "side": c["shiny"]},
                        holes=[S.circle(R * 0.08, 8)] + [S.circle(R * 0.16, 10, math.cos(a) * R * 0.52,
                                                                  math.sin(a) * R * 0.52)
                                                         for a in (TAU * k / 5 for k in range(5))])
        elif variant == "sprocket":
            g = S.plate(S.gear(R * 0.84, R, teeth, 0.25), t * 0.5, c["dark"],
                        holes=[S.circle(R * 0.08, 8)] + [S.ccw(S.transform2d(S.stadium(R * 0.18, R * 0.09), *(
                            math.cos(a) * R * 0.5, math.sin(a) * R * 0.5), a)) for a in (TAU * k / 6 for k in range(6))])
        elif variant == "pulley":
            g = S.lathe([(R * 0.25, -t), (R, -t), (R, -t * 0.7), (R * 0.82, -t * 0.2), (R * 0.82, t * 0.2),
                         (R, t * 0.7), (R, t), (R * 0.25, t)], 16, c["body"],
                        seg_mats=[None, None, c["dark"], c["dark"], c["dark"], None, None]).transformed(rot_x(math.pi / 2))
        elif variant == "ring":
            g = S.plate(S.circle(R, 20), t, c["body"],
                        holes=[S.circle(R * 0.55, 20)] + [S.circle(R * 0.05, 6, math.cos(a) * R * 0.78,
                                                                   math.sin(a) * R * 0.78)
                                                          for a in (TAU * k / 8 for k in range(8))], bevel=t * 0.2)
            hub = Mesh()
        elif variant == "bevel":
            g = S.lathe([(R * 0.25, -t), (R, -t), (R * 0.7, t * 1.5), (R * 0.25, t * 1.5)], teeth * 2, c["shiny"]).transformed(
                rot_x(math.pi / 2))
            tooth = box(R * 0.08, t * 1.2, R * 0.3, c["shiny"])
            for k in range(teeth):
                a = TAU * k / teeth
                g.merge(tooth.transformed(compose(rot_z(a), translate(0.0, R * 0.86, t * 0.1), rot_x(-0.5))))
        elif variant == "wheel":  # a spoked hand wheel
            rim = [(math.cos(a) * R, math.sin(a) * R, 0.0) for a in (TAU * k / 16 for k in range(16))]
            g = S.sweep(rim, S.circle(t * 0.6, 6), c["accent"], closed=True)
            for k in range(4):
                a = TAU * k / 4 + math.pi / 4
                g.merge(strut((0.0, 0.0, 0.0), (math.cos(a) * R, math.sin(a) * R, 0.0), t * 0.6, c["shiny"], round_=True))
        else:
            raise ValueError(variant)
        g.merge(hub)
        m.add("body", cyl(R * 0.1, t * 3.0, "chrome", 8).transformed(compose(translate(0.0, 0.0, -t * 2.2),
                                                                              rot_x(math.pi / 2))))
        m.add("gear", g, parent="body")
    _joint(m, "gear", "z", 0.0, TAU, spin=TAU / max(teeth, 1) if variant in ("spur", "sprocket", "bevel") else TAU / 4)
    asm.add_socket(m, "axle_back", (0.0, 0.0, -t * 2.2), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", R * 0.1)
    asm.add_socket(m, "axle_front", (0.0, 0.0, t * 0.8), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "gear", R * 0.2)
    return m


def gear_clips(variant, seed):
    return asm.joint_clips(lambda: gear(variant, seed), 4, 12, "spin")


# --------------------------------------------------------------------------- rotors

def _blade(r0, r1, chord, twist, mat, thick=0.02):
    """A twisted blade from radius r0 to r1 along +x, flat in the xz plane at the hub."""
    rings = []
    for k in range(3):
        t = k / 2
        x = r0 + (r1 - r0) * t
        ch = chord * (1.0 - 0.45 * t)
        a = twist * (1 - t)
        ca, sa = math.cos(a), math.sin(a)
        sec = [(-ch / 2, -thick / 2), (ch / 2, -thick / 2), (ch / 2, thick / 2), (-ch / 2, thick / 2)]
        rings.append([(x, z * sa + y * ca, z * ca - y * sa) for z, y in sec])
    from ..mesh import loft
    return loft(rings, mat)


def rotor(variant="propeller", seed=0, radius=0.6, blades=3):
    """Spinning blades about z (facing +z). The part "rotor" spins."""
    rng = _rng("rotor", variant, seed)
    c = _scheme(rng)
    R = radius
    m = _model(f"rotor_{variant}_{seed}", kind="rotor", blades=blades)
    with uv_density(CELL):
        body = Mesh()
        rot = Mesh()
        if variant == "propeller":
            body.merge(S.lathe([(R * 0.12, 0.0), (R * 0.12, R * 0.2)], 10, c["dark"]).transformed(
                compose(translate(0.0, 0.0, -R * 0.25), rot_x(math.pi / 2))))
            rot.merge(S.lathe([(R * 0.14, 0.0), (R * 0.14, R * 0.08), (0.0, R * 0.3)], 10, c["accent"]).transformed(
                rot_x(math.pi / 2)))
            for k in range(blades):
                rot.merge(_blade(R * 0.1, R, R * 0.22, 0.7, c["dark"], R * 0.03).transformed(
                    compose(rot_z(TAU * k / blades), translate(0.0, 0.0, R * 0.05))))
        elif variant in ("fan", "turbine"):
            depth = R * (0.4 if variant == "fan" else 0.9)
            duct = S.lathe([(R * 1.12, 0.0), (R * 1.18, depth * 0.1), (R * 1.18, depth * 0.9), (R * 1.12, depth),
                            (R * 1.03, depth), (R * 1.03, 0.0)], 20, c["body"], caps=False).transformed(
                compose(translate(0.0, 0.0, -depth * 0.6), rot_x(math.pi / 2)))
            for k in range(3 if variant == "fan" else 4):
                a = TAU * k / (3 if variant == "fan" else 4)
                duct.merge(strut((math.cos(a) * R * 0.15, math.sin(a) * R * 0.15, -depth * 0.45),
                                 (math.cos(a) * R * 1.05, math.sin(a) * R * 1.05, -depth * 0.45), R * 0.04, c["trim"]))
            duct.merge(S.lathe([(R * 0.18, 0.0), (R * 0.18, depth * 0.4), (0.0, depth * 0.55)], 10, c["trim"]).transformed(
                compose(translate(0.0, 0.0, -depth * 0.55), rot_x(-math.pi / 2))))
            body.merge(duct)
            n = blades if variant == "fan" else max(blades, 12)
            for k in range(n):
                rot.merge(_blade(R * 0.15, R, R * (0.35 if variant == "fan" else 0.18), 0.6, c["shiny"],
                                 R * 0.02).transformed(rot_z(TAU * k / n)))
            rot.merge(S.lathe([(R * 0.2, 0.0), (R * 0.2, R * 0.08), (0.0, R * 0.22)], 12, c["dark"]).transformed(
                rot_x(math.pi / 2)))
            blades = n
        elif variant == "impeller":
            body.merge(S.lathe([(R * 0.15, 0.0), (R * 0.15, R * 0.3)], 10, c["dark"]).transformed(
                compose(translate(0.0, 0.0, -R * 0.35), rot_x(math.pi / 2))))
            rot.merge(S.plate(S.circle(R, 20), R * 0.06, c["shiny"], bevel=R * 0.01).transformed(
                translate(0.0, 0.0, -R * 0.03)))
            for k in range(blades):  # curved vanes standing up from the disc
                a = TAU * k / blades
                arc_ = [(a + 0.5 * t, R * (0.22 + 0.76 * t)) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
                w = R * 0.025  # half the vane's thickness, across the vane (around the hub)
                side_a = [(math.cos(b - w / rr) * rr, math.sin(b - w / rr) * rr) for b, rr in arc_]
                side_b = [(math.cos(b + w / rr) * rr, math.sin(b + w / rr) * rr) for b, rr in arc_]
                vane = S.plate(side_a + side_b[::-1], R * 0.18, c["trim"])
                rot.merge(vane.transformed(translate(0.0, 0.0, R * 0.09)))
            rot.merge(S.lathe([(R * 0.2, 0.0), (R * 0.1, R * 0.25)], 10, c["dark"]).transformed(rot_x(math.pi / 2)))
        else:
            raise ValueError(variant)
        m.add("body", body)
        m.add("rotor", rot, parent="body")
    _joint(m, "rotor", "z", 0.0, TAU, spin=TAU / blades)
    asm.add_socket(m, "mount", (0.0, 0.0, -R * 0.45 if variant != "propeller" else -R * 0.25), (0.0, 0.0, -1.0),
                   (0.0, 1.0, 0.0), "body", R * 0.15)
    return m


def rotor_clips(variant, seed):
    return asm.joint_clips(lambda: rotor(variant, seed), 4, 16, "spin")


# --------------------------------------------------------------------------- fasteners and caps

def fastener(variant="bolt", seed=0, size=0.06):
    """Small hardware standing on y=0 (size is the head's radius)."""
    rng = _rng("fastener", variant, seed)
    c = _scheme(rng)
    r = size
    with uv_density(CELL * 0.25):
        if variant == "bolt":
            mesh = S.lathe([(r * 1.3, 0.0), (r * 1.3, r * 0.15)], 12, c["shiny"])
            mesh.merge(hex_bolt(r, c["shiny"], r * 0.8).transformed(translate(0.0, r * 0.15, 0.0)))
            mesh.merge(cyl(r * 0.5, r * 0.6, c["shiny"], 8, r * 0.95))
            top = r * 1.55
        elif variant == "hex_nut":
            mesh = lay_flat(S.plate(S.ngon(r, 6), r * 0.8, c["shiny"], holes=[S.circle(r * 0.5, 8)],
                                    bevel=r * 0.08)).transformed(translate(0.0, r * 0.4, 0.0))
            top = r * 0.8
        elif variant == "rivet":
            mesh = S.lathe([(r, 0.0), (r * 0.9, r * 0.25), (r * 0.6, r * 0.45), (0.0, r * 0.55)], 10, c["shiny"])
            top = r * 0.55
        elif variant in ("screw", "cross_screw"):
            mesh = S.lathe([(r, 0.0), (r, r * 0.2), (r * 0.8, r * 0.4), (0.0, r * 0.45)], 12, c["shiny"])
            mesh.merge(box(r * 1.5, r * 0.06, r * 0.2, c["dark"], center=(0.0, r * 0.42, 0.0)))
            if variant == "cross_screw":
                mesh.merge(box(r * 0.2, r * 0.06, r * 1.5, c["dark"], center=(0.0, r * 0.42, 0.0)))
            top = r * 0.45
        elif variant == "washer":
            mesh = lay_flat(S.plate(S.circle(r, 16), r * 0.15, c["shiny"], holes=[S.circle(r * 0.45, 10)])).transformed(
                translate(0.0, r * 0.075, 0.0))
            top = r * 0.15
        elif variant == "stud_row":
            mesh = Mesh()
            for k in range(5):
                mesh.merge(hex_bolt(r * 0.6, c["shiny"]).transformed(translate((k - 2) * r * 2.2, 0.0, 0.0)))
            top = r * 0.45
        else:
            raise ValueError(variant)
    m = _one(f"fastener_{variant}_{seed}", mesh, kind="fastener")
    _base_socket(m, 0.0, r)
    _top_socket(m, top, r)
    return m


def cap(variant="disc", seed=0, radius=0.25):
    """Round caps, covers and ports standing on y=0."""
    rng = _rng("cap", variant, seed)
    c = _scheme(rng)
    R = radius
    with uv_density(CELL):
        if variant == "disc":
            mesh = S.lathe([(R, 0.0), (R, R * 0.12), (R * 0.9, R * 0.2), (R * 0.4, R * 0.2), (R * 0.35, R * 0.26),
                            (0.0, R * 0.26)], 20, c["body"], seg_mats=[None, None, None, c["trim"], c["trim"]])
            mesh.merge(ring_of(box(R * 0.25, R * 0.02, R * 0.06, c["dark"]), 4, R * 0.65, R * 0.2))
            top = R * 0.26
        elif variant == "dome":
            prof = [(R, 0.0), (R, R * 0.1)] + [(R * 0.92 * math.cos(a), R * 0.1 + R * 0.6 * math.sin(a))
                                               for a in (math.pi / 2 * k / 5 for k in range(6))]
            mesh = S.lathe(prof, 16, c["body"], seg_mats=[c["trim"]] + [None] * 6)
            top = R * 0.7
        elif variant == "hub":
            mesh = S.lathe([(R, 0.0), (R, R * 0.15), (R * 0.75, R * 0.2), (R * 0.75, R * 0.35), (R * 0.45, R * 0.4),
                            (R * 0.45, R * 0.55), (0.0, R * 0.55)], 16, c["body"],
                           seg_mats=[None, None, c["trim"], None, c["dark"], c["dark"]])
            mesh.merge(bolt_ring(8, R * 0.87, R * 0.06, R * 0.15, c["shiny"]))
            top = R * 0.55
        elif variant == "cutout":
            mesh = lay_flat(S.plate(S.circle(R, 24), R * 0.15, c["body"], holes=[S.circle(R * 0.3, 12)] + [
                S.transform2d(S.rect(R * 0.2, R * 0.1), math.cos(a) * R * 0.65, math.sin(a) * R * 0.65, a)
                for a in (TAU * k / 6 for k in range(6))], bevel=R * 0.03)).transformed(translate(0.0, R * 0.075, 0.0))
            mesh.merge(cyl(R * 0.3, R * 0.25, c["dark"], 12))
            top = R * 0.25
        elif variant == "vent_cap":
            mesh = S.lathe([(R, 0.0), (R, R * 0.2), (R * 0.85, R * 0.3), (0.0, R * 0.3)], 16, c["body"])
            for k in range(5):
                z = (k - 2) * R * 0.28
                mesh.merge(box(R * 1.2 * math.sqrt(max(0.0, 1 - (z / R) ** 2)), R * 0.05, R * 0.1, c["dark"],
                               center=(0.0, R * 0.31, z)))
            top = R * 0.3
        elif variant == "lens":
            mesh = S.lathe([(R, 0.0), (R, R * 0.2), (R * 0.8, R * 0.25), (R * 0.8, R * 0.1)], 16, c["trim"], caps=False)
            mesh.merge(S.lathe([(R * 0.8, R * 0.1), (R * 0.6, R * 0.25), (0.0, R * 0.3)], 16,
                               rng.choice(["lamp_white", "lamp_red", "screen", "light_strip"])))
            mesh.merge(S.lathe([(R, 0.0), (0.0, 0.0)], 16, c["trim"]))
            top = R * 0.3
        elif variant == "port":
            mesh = S.lathe([(R, 0.0), (R, R * 0.3), (R * 0.75, R * 0.3), (R * 0.75, R * 0.15), (0.0, R * 0.15)], 16,
                           c["shiny"], seg_mats=[None, None, c["dark"], c["dark"]])
            for k in range(3):
                a = TAU * k / 3
                mesh.merge(cyl(R * 0.08, R * 0.2, "brass", 6).transformed(translate(math.cos(a) * R * 0.35, R * 0.15,
                                                                                    math.sin(a) * R * 0.35)))
            top = R * 0.3
        elif variant == "dish":
            prof = [(R * 0.12, R * 0.3)] + [(R * math.sin(a), R * 0.3 + R * 0.45 * (1 - math.cos(a)))
                                            for a in (1.3 * k / 6 for k in range(1, 7))]
            # out along the outer (lower) surface, back along the inner (upper) one
            mesh = S.lathe(prof + [(prof[-1][0] * 0.97, prof[-1][1] + R * 0.03)] + [(p0 * 0.97, p1 + R * 0.03)
                                                                                for p0, p1 in reversed(prof[:-1])],
                           16, c["shiny"], caps=False, follow=True)
            mesh.merge(cyl(R * 0.1, R * 0.3, c["dark"], 8))
            mesh.merge(strut((0.0, R * 0.3, 0.0), (0.0, R * 0.95, 0.0), R * 0.04, c["trim"], round_=True))
            mesh.merge(sphere(R * 0.06, "lamp_red", 3, 6, (0.0, R * 0.95, 0.0)))
            top = R * 0.95
        else:
            raise ValueError(variant)
    m = _one(f"cap_{variant}_{seed}", mesh, kind="cap")
    _base_socket(m, 0.0, R)
    _top_socket(m, top, R * 0.4)
    return m


# --------------------------------------------------------------------------- pipes and cables

def _flange(r, mat, bolt_mat):
    f = S.lathe([(r * 1.6, 0.0), (r * 1.6, r * 0.35), (r * 1.1, r * 0.45)], 16, mat)
    f.merge(bolt_ring(6, r * 1.35, r * 0.12, r * 0.35, bolt_mat))
    return f


def pipe(variant="straight", seed=0, length=2.0, radius=0.1):
    """Pipes along +y from y=0 (end_a, normal -y). Bends turn towards +x."""
    rng = _rng("pipe", variant, seed)
    c = _scheme(rng)
    mat = rng.choice(["metal", "rust", "copper", "paint_yellow", "paint_red", "gunmetal", "paint_green"])
    L, r = length, radius
    sides = 10
    prof = S.circle(r, sides)
    mesh = Mesh()
    ends = {"end_a": ((0.0, 0.0, 0.0), (0.0, -1.0, 0.0))}
    with uv_density(CELL):
        if variant == "straight":
            mesh.merge(cyl(r, L, mat, sides))
            for y, flip in ((0.0, False), (L, True)):
                f = _flange(r, c["trim"], c["shiny"])
                mesh.merge(f.transformed(compose(translate(0.0, y, 0.0), rot_x(math.pi))) if flip else f)
            ends["end_b"] = ((0.0, L, 0.0), (0.0, 1.0, 0.0))
        elif variant in ("elbow", "elbow45"):
            ang = math.pi / 2 if variant == "elbow" else math.pi / 4
            br = r * 3
            pts = [(0.0, 0.0, 0.0), (0.0, r * 0.5, 0.0)] + [
                (br - br * math.cos(ang * k / 8), r * 0.5 + br * math.sin(ang * k / 8), 0.0) for k in range(1, 9)]
            end = pts[-1]
            d = (math.sin(ang), math.cos(ang), 0.0)
            pts.append((end[0] + d[0] * r * 0.5, end[1] + d[1] * r * 0.5, 0.0))
            mesh.merge(S.sweep(pts, prof, mat))
            ends["end_b"] = (pts[-1], d)
        elif variant in ("tee", "cross"):
            mesh.merge(cyl(r, L, mat, sides))
            mesh.merge(cyl(r * 1.25, r * 3, c["trim"], sides, L / 2 - r * 1.5))
            branches = [(1.0, 0.0)] if variant == "tee" else [(1.0, 0.0), (-1.0, 0.0)]
            for sx, _ in branches:
                mesh.merge(cyl(r, L / 2, mat, sides).transformed(compose(translate(0.0, L / 2, 0.0), rot_z(-sx * math.pi / 2))))
                ends["branch_" + ("x" if sx > 0 else "nx")] = ((sx * L / 2, L / 2, 0.0), (sx, 0.0, 0.0))
            ends["end_b"] = ((0.0, L, 0.0), (0.0, 1.0, 0.0))
        elif variant == "reducer":
            mesh.merge(S.lathe([(r, 0.0), (r, L * 0.3), (r * 0.6, L * 0.6), (r * 0.6, L)], sides, mat))
            ends["end_b"] = ((0.0, L, 0.0), (0.0, 1.0, 0.0))
        elif variant == "valve":
            mesh.merge(cyl(r, L, mat, sides))
            mesh.merge(S.bevel_box(r * 3, r * 3, r * 3, r * 0.4, c["body"], (0.0, L / 2, 0.0)))
            mesh.merge(cyl(r * 0.25, r * 2.5, c["shiny"], 8).transformed(compose(translate(0.0, L / 2, r * 1.4),
                                                                                 rot_x(math.pi / 2))))
            for y in (0.0, L):
                mesh.merge(_flange(r, c["trim"], c["shiny"]).transformed(
                    compose(translate(0.0, y, 0.0), rot_x(math.pi if y else 0.0))))
            ends["end_b"] = ((0.0, L, 0.0), (0.0, 1.0, 0.0))
            m = _one(f"pipe_{variant}_{seed}", mesh, kind="pipe")
            wheel = [(math.cos(a) * r * 2, math.sin(a) * r * 2, 0.0) for a in (TAU * k / 12 for k in range(12))]
            w = S.sweep(wheel, S.circle(r * 0.18, 6), c["accent"], closed=True)
            for k in range(3):
                a = TAU * k / 3
                w.merge(strut((0.0, 0.0, 0.0), (math.cos(a) * r * 2, math.sin(a) * r * 2, 0.0), r * 0.2, c["shiny"]))
            m.add("wheel", w, (0.0, L / 2, r * 3.9), parent="body")
            _joint(m, "wheel", "z", 0.0, TAU, spin=TAU / 3)
            for name, (p, n) in ends.items():
                asm.add_socket(m, name, p, n, None, "body", r)
            return m
        elif variant == "coupling":
            mesh.merge(cyl(r, L, mat, sides))
            mesh.merge(_flange(r, c["trim"], c["shiny"]).transformed(translate(0.0, L / 2 - r * 0.35, 0.0)))
            mesh.merge(_flange(r, c["trim"], c["shiny"]).transformed(compose(translate(0.0, L / 2 + r * 0.35, 0.0),
                                                                             rot_x(math.pi))))
            ends["end_b"] = ((0.0, L, 0.0), (0.0, 1.0, 0.0))
        elif variant == "hose":
            pts = [(0.0, 0.0, 0.0)]
            for k in range(1, 13):
                t = k / 12
                pts.append((L * 0.3 * math.sin(t * math.pi) * (1 - t), L * t, L * 0.15 * math.sin(t * TAU)))
            mesh.merge(S.sweep(pts, prof, "hose"))
            for p, flip in ((pts[0], False), (pts[-1], True)):
                f = S.lathe([(r * 1.3, 0.0), (r * 1.3, r * 1.2)], sides, c["shiny"])
                mesh.merge(f.transformed(compose(translate(*p), rot_x(math.pi) if flip else rot_x(0.0))))
            ends["end_b"] = (pts[-1], (0.0, 1.0, 0.0))
        elif variant == "cable":
            sag = L * 0.25
            pts = [(L * k / 12, -sag * math.sin(math.pi * k / 12), 0.0) for k in range(13)]
            mesh.merge(S.sweep(pts, S.circle(r * 0.5, 6), "cable"))
            ends = {"end_a": ((0.0, 0.0, 0.0), (-1.0, 0.0, 0.0)), "end_b": ((L, 0.0, 0.0), (1.0, 0.0, 0.0))}
        elif variant == "bundle":
            n = rng.choice([3, 4, 5])
            for k in range(n):
                x = (k - (n - 1) / 2) * r * 2.4
                mesh.merge(cyl(r, L, rng.choice(["metal", "copper", "paint_yellow", "gunmetal", "hose"]), sides).transformed(
                    translate(x, 0.0, 0.0)))
            for y in (L * 0.2, L * 0.8):
                mesh.merge(S.bevel_box(n * r * 2.4 + r, r * 0.6, r * 2.6, r * 0.1, c["trim"], (0.0, y, 0.0)))
            ends["end_b"] = ((0.0, L, 0.0), (0.0, 1.0, 0.0))
        else:
            raise ValueError(variant)
    m = _one(f"pipe_{variant}_{seed}", mesh, kind="pipe")
    for name, (p, n) in ends.items():
        asm.add_socket(m, name, p, n, None, "body", r)
    return m


# --------------------------------------------------------------------------- panels

def panel(variant="inset", seed=0, width=1.0, height=1.0, depth=0.08):
    """Wall panels in the xy plane, back face on z=0 facing -z (socket "back"),
    front facing +z. Centred on x, standing on y=0."""
    rng = _rng("panel", variant, seed)
    c = _scheme(rng)
    W, H, D = width, height, depth
    cy = H / 2
    m = _model(f"panel_{variant}_{seed}", kind="panel")
    with uv_density(CELL):
        body = Mesh()
        if variant == "inset":
            body.merge(S.plate(S.rect(W, H, 0.0, cy), D * 0.6, c["trim"], holes=[S.rect(W * 0.8, H * 0.8, 0.0, cy)],
                               bevel=D * 0.1, center_z=D * 0.3))
            body.merge(S.bevel_box(W * 0.8, H * 0.8, D * 0.35, D * 0.08, c["body"], (0.0, cy, D * 0.17)))
            for x in (-W * 0.45, W * 0.45):
                for y in (H * 0.05, H * 0.95):
                    body.merge(hex_bolt(D * 0.15, c["shiny"]).transformed(compose(translate(x, y, D * 0.6),
                                                                                  rot_x(math.pi / 2))))
        elif variant == "armor":
            outline = S.rounded_rect(W, H, min(W, H) * 0.18, 1, 0.0, cy, chamfer=True)
            body.merge(S.plate(outline, D, {"face": c["body"], "side": c["trim"]}, bevel=D * 0.35, center_z=D / 2))
            body.merge(S.plate(S.rounded_rect(W * 0.5, H * 0.12, H * 0.05, 1, 0.0, H * 0.82, True), D * 0.3,
                               c["accent"], center_z=D + D * 0.1))
        elif variant == "hex":
            r = min(W, H) / 2
            body.merge(S.plate(S.ngon(r, 6), D, {"face": c["body"], "side": c["trim"]}, bevel=D * 0.3).transformed(
                translate(0.0, cy, D / 2)))
            body.merge(S.plate(S.ngon(r * 0.55, 6), D * 0.4, c["trim"]).transformed(translate(0.0, cy, D * 1.1)))
        elif variant in ("vent", "grille", "screen", "tread"):
            inner = {"vent": "vent", "grille": "hex_mesh", "screen": "screen", "tread": "tread_plate"}[variant]
            body.merge(S.plate(S.rect(W, H, 0.0, cy), D, c["trim"], holes=[S.rect(W * 0.82, H * 0.82, 0.0, cy)],
                               bevel=D * 0.2, center_z=D / 2))
            body.merge(box(W * 0.84, H * 0.84, D * 0.4, inner, center=(0.0, cy, D * 0.3)))
            if variant == "screen":
                body.merge(box(W * 0.1, H * 0.05, D * 0.2, "lamp_green", center=(W * 0.36, H * 0.04, D * 0.8)))
        elif variant == "louvre":
            body.merge(S.plate(S.rect(W, H, 0.0, cy), D, c["trim"], holes=[S.rect(W * 0.86, H * 0.86, 0.0, cy)],
                               center_z=D / 2))
            body.merge(box(W * 0.86, H * 0.86, D * 0.1, "grille", center=(0.0, cy, D * 0.1)))
            n = max(3, int(H / 0.12))
            for k in range(n):
                y = H * 0.07 + H * 0.86 * (k + 0.5) / n
                body.merge(box(W * 0.86, H * 0.86 / n * 1.1, D * 0.12, c["body"]).transformed(
                    compose(translate(0.0, y, D * 0.5), rot_x(0.6))))
        elif variant == "hatch":
            body.merge(S.plate(S.rounded_rect(W, H, min(W, H) * 0.15, 3, 0.0, cy), D * 0.5, c["trim"], center_z=D * 0.25))
            body.merge(S.plate(S.rounded_rect(W * 0.86, H * 0.86, min(W, H) * 0.12, 3, 0.0, cy), D * 0.4,
                               {"face": c["body"], "side": c["dark"]}, bevel=D * 0.1, center_z=D * 0.65))
            handle = [(-W * 0.15, cy, D * 0.85), (-W * 0.15, cy, D * 1.3), (W * 0.15, cy, D * 1.3), (W * 0.15, cy, D * 0.85)]
            body.merge(S.sweep(handle, S.circle(D * 0.12, 6), c["shiny"]))
            for y in (H * 0.25, H * 0.75):
                body.merge(cyl(D * 0.25, H * 0.15, c["shiny"], 8, y - H * 0.075).transformed(translate(-W * 0.47, 0.0, D * 0.6)))
            body.merge(box(W * 0.3, H * 0.05, D * 0.1, "hazard", center=(0.0, H * 0.15, D * 0.9)))
        elif variant == "crate":
            body.merge(box(W, H, D * 0.5, "crate", center=(0.0, cy, D * 0.25)))
            bw = min(W, H) * 0.1
            frame = S.plate(S.rect(W, H, 0.0, cy), D * 0.5, c["trim"], holes=[S.rect(W - 2 * bw, H - 2 * bw, 0.0, cy)],
                            center_z=D * 0.75)
            body.merge(frame)
            body.merge(strut((-W / 2 + bw, bw, D * 0.75), (W / 2 - bw, H - bw, D * 0.75), bw, c["trim"], D * 0.5))
            body.merge(strut((W / 2 - bw, bw, D * 0.75), (-W / 2 + bw, H - bw, D * 0.75), bw, c["trim"], D * 0.5))
        else:
            raise ValueError(variant)
        m.add("body", body)
    asm.add_socket(m, "back", (0.0, cy, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", min(W, H) / 2)
    asm.add_socket(m, "front", (0.0, cy, D), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", min(W, H) / 4)
    return m


# --------------------------------------------------------------------------- housings

def housing(variant="motor", seed=0, size=0.6):
    """Machine bodies standing on y=0: motors, cells, tanks, boxes, sensors, lamps, thrusters."""
    rng = _rng("housing", variant, seed)
    c = _scheme(rng)
    s = size
    m = _model(f"housing_{variant}_{seed}", kind="housing")
    top = s
    with uv_density(CELL):
        body = Mesh()
        if variant == "motor":  # lying along z on two feet
            r, L = s * 0.4, s * 1.2
            core = S.lathe([(r * 0.8, 0.0), (r, L * 0.06), (r, L * 0.94), (r * 0.8, L)], 14, c["body"])
            for k in range(14):  # cooling fins
                core.merge(box(r * 0.08, L * 0.8, r * 0.25, c["trim"]).transformed(
                    compose(rot_y(TAU * k / 14), translate(r * 1.05, L / 2, 0.0))))
            core.merge(cyl(r * 0.15, L * 0.25, "chrome", 8, L))
            core.merge(S.lathe([(r * 0.55, 0.0), (r * 0.55, L * 0.03)], 12, c["dark"]).transformed(translate(0.0, L, 0.0)))
            body.merge(core.transformed(compose(translate(0.0, r * 1.25, -L / 2), rot_x(math.pi / 2))))
            for z in (-L * 0.35, L * 0.35):
                body.merge(S.bevel_box(r * 2.2, r * 0.5, L * 0.12, r * 0.05, c["trim"], (0.0, r * 0.25, z)))
            body.merge(S.bevel_box(r * 0.9, r * 0.6, r * 0.9, r * 0.06, c["dark"], (0.0, r * 2.4, -L * 0.1)))
            top = r * 2.7
            asm.add_socket(m, "shaft", (0.0, r * 1.25, L * 0.75), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", r * 0.15)
        elif variant in ("power_cell", "capsule"):
            r, L = s * 0.3, s * 1.2
            prof = [(r * 0.5, 0.0), (r, r * 0.4), (r, L - r * 0.4), (r * 0.5, L)]
            body.merge(S.lathe(prof, 12, c["body"]))
            if variant == "power_cell":
                for y in (L * 0.3, L * 0.5, L * 0.7):
                    body.merge(cyl(r * 1.04, L * 0.05, "light_strip", 12, y))
                body.merge(cyl(r * 0.3, r * 0.3, "brass", 8, L))
                top = L + r * 0.3
            else:
                body.merge(S.bevel_box(r * 0.8, L * 0.4, r * 0.3, r * 0.05, "glass", (0.0, L * 0.5, r * 0.9)))
                top = L
        elif variant == "tank":  # a horizontal tank on saddles
            r, L = s * 0.45, s * 1.6
            prof = [(0.0, 0.0), (r * 0.7, r * 0.12), (r, r * 0.4), (r, L - r * 0.4), (r * 0.7, L - r * 0.12), (0.0, L)]
            t = S.lathe(prof, 14, c["body"])
            t.merge(S.bevel_box(r * 0.5, r * 0.5, r * 0.25, r * 0.04, c["trim"], (0.0, L / 2, r)))  # manhole
            body.merge(t.transformed(compose(translate(0.0, r * 1.3, -L / 2), rot_x(math.pi / 2))))
            for z in (-L * 0.3, L * 0.3):
                body.merge(S.plate([(-r * 0.9, 0.0), (r * 0.9, 0.0), (r * 0.9, r * 0.6), (-r * 0.9, r * 0.6)], L * 0.08,
                                   c["trim"], center_z=z))
            body.merge(box(r * 0.15, r * 0.3, L * 0.5, "hazard", center=(r * 0.98, r * 1.3, 0.0)))
            top = r * 2.3
        elif variant == "junction_box":
            w, h, d = s, s * 1.2, s * 0.4
            body.merge(S.bevel_box(w, h, d, d * 0.06, {"default": c["body"], "front": c["body"]}, (0.0, h / 2, 0.0)))
            body.merge(box(w * 0.85, h * 0.85, d * 0.04, c["trim"], center=(0.0, h / 2, d / 2 + 0.01)))
            body.merge(box(w * 0.2, h * 0.1, d * 0.05, "decal_marks", center=(0.0, h * 0.75, d / 2 + 0.03)))
            body.merge(box(w * 0.04, h * 0.15, d * 0.08, c["shiny"], center=(w * 0.33, h * 0.5, d / 2 + 0.04)))
            for k in range(3):
                body.merge(cyl(d * 0.12, h * 0.4, c["dark"], 8, -h * 0.4).transformed(translate((k - 1) * w * 0.25, h * 0.0, 0.0)))
            top = h
        elif variant == "servo":
            body.merge(S.bevel_box(s * 0.6, s * 0.5, s * 0.9, s * 0.05, c["body"], (0.0, s * 0.25, 0.0)))
            body.merge(box(s * 0.62, s * 0.1, s * 0.7, c["trim"], center=(0.0, s * 0.3, 0.0)))
            m.add("body", body)
            horn = cyl(s * 0.2, s * 0.1, c["dark"], 12)
            horn.merge(S.plate(S.stadium(s * 0.5, s * 0.08), s * 0.04, c["shiny"]).transformed(
                compose(translate(0.0, s * 0.12, 0.0), rot_x(-math.pi / 2))))
            m.add("horn", horn, (0.0, s * 0.5, s * 0.2), parent="body")
            _joint(m, "horn", "y", -1.0, 1.0)
            _base_socket(m, 0.0, s * 0.3)
            asm.add_socket(m, "horn", (0.0, s * 0.14, 0.0), (0.0, 1.0, 0.0), None, "horn", s * 0.15)
            return m
        elif variant == "sensor":  # a camera head on a stalk
            body.merge(cyl(s * 0.08, s * 0.5, c["dark"], 8))
            m.add("body", body)
            head = S.bevel_box(s * 0.35, s * 0.3, s * 0.55, s * 0.04, c["body"], (0.0, 0.0, 0.0))
            head.merge(box(s * 0.45, s * 0.04, s * 0.65, c["trim"], center=(0.0, s * 0.17, s * 0.05)))  # hood
            head.merge(S.lathe([(s * 0.1, 0.0), (s * 0.1, s * 0.1), (s * 0.07, s * 0.12)], 12, c["dark"]).transformed(
                compose(translate(0.0, 0.0, s * 0.27), rot_x(math.pi / 2))))
            head.merge(S.lathe([(s * 0.07, 0.0), (0.0, s * 0.02)], 12, "screen").transformed(
                compose(translate(0.0, 0.0, s * 0.39), rot_x(math.pi / 2))))
            head.merge(box(s * 0.04, s * 0.04, s * 0.02, "lamp_red", center=(s * 0.12, s * 0.08, s * 0.28)))
            m.add("head", head, (0.0, s * 0.62, 0.0), parent="body")
            _joint(m, "head", "y", -0.9, 0.9)
            _base_socket(m, 0.0, s * 0.1)
            return m
        elif variant == "lamp":
            body.merge(S.bevel_box(s * 0.3, s * 0.08, s * 0.3, s * 0.02, c["trim"], (0.0, s * 0.04, 0.0)))
            for x in (-s * 0.22, s * 0.22):
                body.merge(box(s * 0.04, s * 0.4, s * 0.08, c["trim"], center=(x, s * 0.25, 0.0)))
            m.add("body", body)
            head = S.lathe([(s * 0.12, -s * 0.2), (s * 0.18, -s * 0.05), (s * 0.18, s * 0.15), (s * 0.15, s * 0.15)],
                           12, c["body"]).transformed(rot_x(math.pi / 2))
            head.merge(S.lathe([(s * 0.15, 0.0), (0.0, s * 0.02)], 12, "lamp_white").transformed(
                compose(translate(0.0, 0.0, s * 0.15), rot_x(math.pi / 2))))
            m.add("head", head, (0.0, s * 0.4, 0.0), parent="body")
            _joint(m, "head", "x", -0.8, 0.3)
            _base_socket(m, 0.0, s * 0.15)
            return m
        elif variant == "thruster":
            r = s * 0.4
            prof = [(r * 0.5, 0.0), (r * 0.7, r * 0.3), (r * 0.75, r * 0.8), (r * 1.1, r * 1.8), (r * 1.15, r * 2.0),
                    (r * 1.0, r * 2.0), (r * 0.55, r * 0.9)]
            body.merge(S.lathe(prof, 14, c["trim"], seg_mats=[None, None, "heat", "heat", c["dark"], "heat"],
                               caps=False))
            body.merge(S.lathe([(r * 0.55, r * 0.9), (0.0, r * 0.95)], 14, "fire", caps=False))
            body.merge(S.lathe([(r * 0.8, -r * 0.5), (r * 0.8, 0.0), (r * 0.5, 0.0)], 14, c["body"]))
            body = body.transformed(compose(translate(0.0, r * 0.5, 0.0), rot_x(math.pi), translate(0.0, -r * 2.0, 0.0)))
            top = r * 2.5
            asm.add_socket(m, "exhaust", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), None, "body", r)
            m.add("body", body)
            _top_socket(m, top, r * 0.8, name="mount")
            return m
        elif variant == "radiator":
            w, h, d = s, s * 0.8, s * 0.3
            body.merge(S.bevel_box(w, h * 0.1, d, d * 0.05, c["trim"], (0.0, h * 0.05, 0.0)))
            body.merge(S.bevel_box(w, h * 0.1, d, d * 0.05, c["trim"], (0.0, h * 0.95, 0.0)))
            n = 12
            for k in range(n):
                x = -w * 0.45 + w * 0.9 * k / (n - 1)
                body.merge(box(w * 0.02, h * 0.8, d * 0.9, c["body"], center=(x, h / 2, 0.0)))
            for x in (-w * 0.48, w * 0.48):
                body.merge(cyl(d * 0.15, h * 0.2, "copper", 8, h).transformed(translate(x, 0.0, 0.0)))
            top = h
        elif variant == "battery":
            w, h, d = s, s * 0.6, s * 0.6
            body.merge(S.bevel_box(w, h, d, s * 0.04, c["body"], (0.0, h / 2, 0.0)))
            body.merge(box(w * 1.01, h * 0.2, d * 1.01, c["accent"], center=(0.0, h * 0.6, 0.0)))
            for x, mat in ((-w * 0.3, "paint_red"), (w * 0.3, "paint_black")):
                body.merge(cyl(s * 0.06, s * 0.08, mat, 8, h).transformed(translate(x, 0.0, 0.0)))
            body.merge(box(w * 0.3, h * 0.25, d * 0.02, "screen", center=(0.0, h * 0.3, d / 2 + 0.005)))
            top = h
        elif variant == "generator":
            w, h, d = s * 1.6, s, s
            body.merge(S.bevel_box(w, h * 0.15, d * 1.1, s * 0.03, c["trim"], (0.0, h * 0.075, 0.0)))
            body.merge(S.bevel_box(w * 0.95, h * 0.85, d, s * 0.08, c["body"], (0.0, h * 0.57, 0.0)))
            body.merge(box(w * 0.35, h * 0.45, d * 1.02, "vent", center=(-w * 0.2, h * 0.55, 0.0)))
            body.merge(box(w * 0.2, h * 0.2, d * 1.02, "screen", center=(w * 0.28, h * 0.65, 0.0)))
            body.merge(cyl(s * 0.08, s * 0.5, "heat", 8, h).transformed(translate(w * 0.35, 0.0, -d * 0.25)))
            top = h * 1.5
        else:
            raise ValueError(variant)
        m.add("body", body)
    _base_socket(m, 0.0, s * 0.3)
    _top_socket(m, top, s * 0.2)
    return m


# --------------------------------------------------------------------------- beams, trusses, rails

BEAM_SECTIONS = ["i", "h", "c", "angle", "t", "box", "tube", "round"]


def _section(kind, w, t):
    h = w
    if kind == "i":
        return [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (t / 2, -h / 2 + t), (t / 2, h / 2 - t),
                (w / 2, h / 2 - t), (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, h / 2 - t), (-t / 2, h / 2 - t),
                (-t / 2, -h / 2 + t), (-w / 2, -h / 2 + t)], []
    if kind == "h":
        return [(x, y) for y, x in _section("i", w, t)[0]][::-1], []
    if kind == "c":
        return [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2 + t, -h / 2 + t),
                (-w / 2 + t, h / 2 - t), (w / 2, h / 2 - t), (w / 2, h / 2), (-w / 2, h / 2)], []
    if kind == "angle":
        return [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2 + t, -h / 2 + t), (-w / 2 + t, h / 2),
                (-w / 2, h / 2)], []
    if kind == "t":
        return [(-t / 2, -h / 2), (t / 2, -h / 2), (t / 2, h / 2 - t), (w / 2, h / 2 - t), (w / 2, h / 2),
                (-w / 2, h / 2), (-w / 2, h / 2 - t), (-t / 2, h / 2 - t)], []
    if kind == "box":
        return S.rect(w, h), [S.rect(w - 2 * t, h - 2 * t)]
    if kind == "tube":
        return S.circle(w / 2, 12), [S.circle(w / 2 - t, 12)]
    return S.circle(w / 2, 10), []


def beam(variant="i", seed=0, length=3.0, width=0.2):
    """Structural sections running along +y from y=0 (end_a) to length (end_b)."""
    rng = _rng("beam", variant, seed)
    mat = rng.choice(["paint_yellow", "paint_red", "metal", "rust", "gunmetal", "paint_blue", "paint_white"])
    outline, holes = _section(variant, width, width * 0.12)
    with uv_density(CELL):
        mesh = S.plate(outline, length, {"face": "gunmetal" if holes else mat, "side": mat}, holes=holes)
        mesh = mesh.transformed(compose(translate(0.0, length / 2, 0.0), rot_x(-math.pi / 2)))
    m = _one(f"beam_{variant}_{seed}", mesh, kind="beam")
    asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), None, "body", width / 2)
    asm.add_socket(m, "end_b", (0.0, length, 0.0), (0.0, 1.0, 0.0), None, "body", width / 2)
    asm.add_socket(m, "side", (0.0, length / 2, width / 2), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "body", width / 2)
    return m


def truss(variant="flat", seed=0, length=4.0, width=0.6, bays=4):
    """Lattice girders along +y: flat (two chords), box (four), triangle (three)."""
    rng = _rng("truss", variant, seed)
    mat = rng.choice(["paint_yellow", "paint_red", "metal", "rust", "paint_white", "gunmetal"])
    w, L = width, length
    t = w * 0.12
    if variant == "flat":
        chords = [(-w / 2, 0.0), (w / 2, 0.0)]
    elif variant == "box":
        chords = [(-w / 2, -w / 2), (w / 2, -w / 2), (w / 2, w / 2), (-w / 2, w / 2)]
    elif variant == "triangle":
        chords = [(-w / 2, -w * 0.29), (w / 2, -w * 0.29), (0.0, w * 0.58)]
    else:
        raise ValueError(variant)
    mesh = Mesh()
    with uv_density(CELL):
        for x, z in chords:
            mesh.merge(box(t, L, t, mat, center=(x, L / 2, z)))
        n = len(chords)
        pairs = [(0, 1)] if n == 2 else [(i, (i + 1) % n) for i in range(n)]
        for k in range(bays + 1):
            y = L * k / bays
            for i, j in pairs:
                a, b = chords[i], chords[j]
                mesh.merge(strut((a[0], y, a[1]), (b[0], y, b[1]), t * 0.7, mat))
                if k < bays:
                    y2 = L * (k + 1) / bays
                    p, q = ((a, b) if k % 2 == 0 else (b, a))
                    mesh.merge(strut((p[0], y, p[1]), (q[0], y2, q[1]), t * 0.6, mat))
        for y in (0.0, L):  # end plates
            mesh.merge(box(w + t * 2, t * 0.6, (w if variant != "flat" else t) + t * 2, "gunmetal", center=(0.0, y, 0.0)))
    m = _one(f"truss_{variant}_{seed}", mesh, kind="truss")
    asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), None, "body", w / 2)
    asm.add_socket(m, "end_b", (0.0, L, 0.0), (0.0, 1.0, 0.0), None, "body", w / 2)
    return m


def rail(variant="ladder", seed=0, length=3.0):
    """Ladders (up +y) and handrails (along +x), standing on y=0."""
    rng = _rng("rail", variant, seed)
    c = _scheme(rng)
    mat = rng.choice(["paint_yellow", "metal", "chrome", "paint_red", "gunmetal"])
    L = length
    mesh = Mesh()
    with uv_density(CELL):
        if variant in ("ladder", "cage_ladder"):
            for x in (-0.22, 0.22):
                mesh.merge(box(0.05, L, 0.05, mat, center=(x, L / 2, 0.0)))
            n = max(2, int(L / 0.3))
            for k in range(n):
                y = (k + 0.5) * L / n
                mesh.merge(cyl(0.018, 0.44, mat, 6).transformed(compose(translate(-0.22, y, 0.0), rot_z(-math.pi / 2))))
            if variant == "cage_ladder":
                for k in range(int(L / 0.9)):
                    y = 2.2 + k * 0.9
                    if y > L:
                        break
                    hoop = [(-0.3 * math.cos(math.pi * i / 8), y, 0.35 + 0.35 * math.sin(math.pi * i / 8))
                            for i in range(9)]  # a half circle behind the climber, open at the ladder
                    mesh.merge(S.sweep([(-0.25, y, 0.0)] + hoop + [(0.25, y, 0.0)], S.circle(0.015, 4), mat))
                for x in (-0.28, 0.0, 0.28):
                    zz = 0.35 + (0.35 if x == 0 else 0.2)
                    mesh.merge(box(0.03, max(0.1, L - 2.2), 0.03, mat, center=(x, 2.2 + (L - 2.2) / 2, zz)))
            asm_end = (0.0, L, 0.0)
        elif variant == "handrail":
            n = max(2, int(L / 1.2) + 1)
            for k in range(n):
                x = L * k / (n - 1)
                mesh.merge(cyl(0.025, 1.05, mat, 8).transformed(translate(x, 0.0, 0.0)))
                mesh.merge(S.bevel_box(0.12, 0.02, 0.12, 0.005, c["trim"], (x, 0.01, 0.0)))
            for y in (0.5, 1.05):
                mesh.merge(cyl(0.025, L, mat, 8).transformed(compose(translate(0.0, y, 0.0), rot_z(-math.pi / 2))))
            mesh.merge(box(L, 0.1, 0.01, "hazard", center=(L / 2, 0.06, 0.03)))
            asm_end = (L, 0.0, 0.0)
        elif variant == "grab_handle":
            pts = [(-L * 0.1, 0.0, 0.0), (-L * 0.1, 0.0, 0.08), (L * 0.1, 0.0, 0.08), (L * 0.1, 0.0, 0.0)]
            mesh.merge(S.sweep(pts, S.circle(0.015, 6), mat))
            for x in (-L * 0.1, L * 0.1):
                mesh.merge(S.lathe([(0.03, 0.0), (0.03, 0.01)], 8, c["trim"]).transformed(
                    compose(translate(x, 0.0, 0.0), rot_x(math.pi / 2))))
            asm_end = (0.0, 0.0, 0.08)
        else:
            raise ValueError(variant)
    m = _one(f"rail_{variant}_{seed}", mesh, kind="rail")
    _base_socket(m, 0.0, 0.2)
    asm.add_socket(m, "end", asm_end, (0.0, 1.0, 0.0) if variant != "handrail" else (1.0, 0.0, 0.0), None, "body", 0.1)
    return m


def pylon(variant="scifi", seed=0, height=4.0):
    """Tall stacked columns: scifi (stacked hex and drum sections with flared
    fins), lattice (a tapering steel tower), obelisk."""
    rng = _rng("pylon", variant, seed)
    c = _scheme(rng)
    H = height
    mesh = Mesh()
    with uv_density(CELL):
        if variant == "scifi":
            y = 0.0
            r = H * 0.12
            mesh.merge(S.lathe([(r * 1.6, 0.0), (r * 1.6, H * 0.04), (r * 1.2, H * 0.08)], 8, c["trim"]))
            y = H * 0.08
            while y < H * 0.85:
                kind = rng.choice(["hex", "drum", "ring", "taper", "box"])
                h = H * rng.uniform(0.05, 0.14)
                rr = r * rng.uniform(0.6, 1.2)
                mat = rng.choice([c["body"], c["trim"], c["body"], c["dark"]])
                if kind == "hex":
                    mesh.merge(S.lathe([(rr, y), (rr, y + h)], 6, mat))
                elif kind == "drum":
                    mesh.merge(S.lathe([(rr * 0.9, y), (rr * 1.1, y + h * 0.2), (rr * 1.1, y + h * 0.8), (rr * 0.9, y + h)], 12, mat))
                elif kind == "ring":
                    mesh.merge(S.lathe([(rr * 1.3, y), (rr * 1.3, y + h * 0.3)], 12, c["accent"]))
                    mesh.merge(S.lathe([(rr * 0.6, y), (rr * 0.6, y + h)], 8, c["dark"]))
                elif kind == "taper":
                    mesh.merge(S.lathe([(rr * 1.2, y), (rr * 0.7, y + h)], 8, mat))
                else:
                    mesh.merge(S.bevel_box(rr * 1.6, h, rr * 1.6, rr * 0.15, mat, (0.0, y + h / 2, 0.0)))
                y += h
            # flared fins at the top, like a crown
            fin = S.plate([(0.0, 0.0), (r * 2.4, r * 1.2), (r * 2.8, r * 2.6), (r * 2.2, r * 2.0), (r * 0.8, r * 1.8),
                           (0.0, r * 1.2)], r * 0.25, c["body"], bevel=r * 0.05)
            for k in range(4):
                mesh.merge(fin.transformed(compose(translate(0.0, y - r * 0.5, 0.0), rot_y(TAU * k / 4 + math.pi / 4))))
            mesh.merge(S.lathe([(r * 0.7, y), (r * 0.7, y + r), (0.0, y + r * 2.4)], 8, c["dark"]))
            mesh.merge(cyl(r * 0.2, r * 0.6, "light_strip", 6, y + r * 2.0))
            top = y + r * 2.6
        elif variant == "lattice":
            w0, w1 = H * 0.2, H * 0.06
            corners = lambda w, yy: [(-w / 2, yy, -w / 2), (w / 2, yy, -w / 2), (w / 2, yy, w / 2), (-w / 2, yy, w / 2)]  # noqa: E731
            levels = 6
            mat = rng.choice(["paint_red", "metal", "rust", "paint_white"])
            for k in range(levels):
                y0, y1 = H * k / levels, H * (k + 1) / levels
                a = corners(w0 + (w1 - w0) * k / levels, y0)
                b = corners(w0 + (w1 - w0) * (k + 1) / levels, y1)
                for i in range(4):
                    mesh.merge(strut(a[i], b[i], H * 0.015, mat))
                    mesh.merge(strut(a[i], b[(i + 1) % 4], H * 0.008, mat))
                    mesh.merge(strut(b[i], b[(i + 1) % 4], H * 0.01, mat))
            mesh.merge(cyl(H * 0.005, H * 0.15, "metal", 6, H))
            mesh.merge(sphere(H * 0.012, "lamp_red", 3, 6, (0.0, H * 1.15, 0.0)))
            top = H * 1.15
        elif variant == "obelisk":
            mat = rng.choice(STONES)
            w = H * 0.16
            mesh.merge(S.bevel_box(w * 1.8, H * 0.06, w * 1.8, H * 0.01, mat, (0.0, H * 0.03, 0.0)))
            mesh.merge(box(w, H * 0.85, w, mat, center=(0.0, H * 0.06 + H * 0.425, 0.0), top=(0.7, 0.7)))
            mesh.merge(box(w * 0.7, H * 0.09, w * 0.7, "gold", center=(0.0, H * 0.955, 0.0), top=(0.02, 0.02)))
            if rng.random() < 0.5:  # a band of glowing runes
                mesh.merge(box(w * 0.94, H * 0.3, w * 0.94, "rune_glow", center=(0.0, H * 0.4, 0.0), top=(0.9, 0.9)))
            top = H
        else:
            raise ValueError(variant)
    m = _one(f"pylon_{variant}_{seed}", mesh, kind="pylon")
    _base_socket(m, 0.0, H * 0.1)
    _top_socket(m, top, H * 0.03)
    return m


# --------------------------------------------------------------------------- architecture

def _stone(rng):
    return rng.choice(STONES)


def column(variant="plain", seed=0, height=3.0, radius=0.25):
    """Columns standing on y=0 with a base and a capital. Variants: plain,
    fluted, square, clustered (gothic), twisted, broken."""
    rng = _rng("column", variant, seed)
    mat = rng.choice(["marble", "sandstone", "ashlar", "stone", "marble"])
    H, r = height, radius
    mesh = Mesh()
    with uv_density(CELL):
        base_h, cap_h = r * 0.9, r * 0.9
        mesh.merge(S.bevel_box(r * 2.8, r * 0.35, r * 2.8, r * 0.05, mat, (0.0, r * 0.175, 0.0)))
        mesh.merge(S.lathe([(r * 1.3, r * 0.35), (r * 1.3, r * 0.5), (r * 1.15, r * 0.6), (r * 1.15, r * 0.7),
                            (r * 1.05, base_h)], 16, mat))
        shaft_top = H - cap_h
        if variant == "broken":
            shaft_top = H * rng.uniform(0.35, 0.65)
        if variant in ("plain", "broken"):
            mesh.merge(S.lathe([(r, base_h), (r * 0.98, (base_h + shaft_top) / 2), (r * 0.88, shaft_top)], 14, mat,
                               caps=variant != "broken"))
            if variant == "broken":  # a jagged break on top
                top = [(math.cos(TAU * k / 14 + math.pi / 14) * r * 0.9,
                        shaft_top + rng.uniform(-0.15, 0.2) * r, math.sin(TAU * k / 14 + math.pi / 14) * r * 0.9)
                       for k in range(14)]
                centre = (0.0, shaft_top + r * 0.1, 0.0)
                for k in range(14):
                    a, b = top[k], top[(k + 1) % 14]
                    mesh.poly([centre, b, a], mat)
                    ra = (math.cos(TAU * k / 14 + math.pi / 14) * r * 0.88, shaft_top, math.sin(TAU * k / 14 + math.pi / 14) * r * 0.88)
                    rb = (math.cos(TAU * (k + 1) / 14 + math.pi / 14) * r * 0.88, shaft_top,
                          math.sin(TAU * (k + 1) / 14 + math.pi / 14) * r * 0.88)
                    mesh.poly([ra, rb, b, a], mat)
                for k in range(rng.randint(2, 4)):  # fallen chunks
                    a = rng.random() * TAU
                    d = r * rng.uniform(1.8, 3.0)
                    mesh.merge(S.bevel_box(r * 0.8, r * 0.6, r * 0.7, r * 0.1, mat).transformed(
                        compose(translate(math.cos(a) * d, r * 0.3, math.sin(a) * d), rot_y(rng.random() * 3))))
        elif variant == "fluted":
            flutes = S.star(r, r * 0.9, 12)
            shaft = S.plate(flutes, shaft_top - base_h, mat).transformed(
                compose(translate(0.0, (base_h + shaft_top) / 2, 0.0), rot_x(-math.pi / 2)))
            mesh.merge(shaft)
        elif variant == "square":
            mesh.merge(S.bevel_box(r * 1.8, shaft_top - base_h, r * 1.8, r * 0.08, mat,
                                   (0.0, (base_h + shaft_top) / 2, 0.0)))
            for k in range(4):  # recessed panels
                mesh.merge(box(r * 1.0, (shaft_top - base_h) * 0.7, r * 0.06, "carved").transformed(
                    compose(rot_y(TAU * k / 4), translate(0.0, (base_h + shaft_top) / 2, r * 0.9))))
        elif variant == "clustered":
            mesh.merge(cyl(r * 0.7, shaft_top - base_h, mat, 10, base_h))
            for k in range(6):
                a = TAU * k / 6
                mesh.merge(cyl(r * 0.28, shaft_top - base_h, mat, 8, base_h).transformed(
                    translate(math.cos(a) * r * 0.72, 0.0, math.sin(a) * r * 0.72)))
        elif variant == "twisted":
            rings, n = [], 12
            from ..mesh import loft
            for k in range(n + 1):
                y = base_h + (shaft_top - base_h) * k / n
                a = math.pi * 1.5 * k / n
                sq = [(math.cos(a + math.pi / 4 + TAU * i / 4) * r * 1.15, y, math.sin(a + math.pi / 4 + TAU * i / 4) * r * 1.15)
                      for i in range(4)]
                rings.append(sq)
            mesh.merge(loft(rings, mat))
        else:
            raise ValueError(variant)
        if variant != "broken":
            mesh.merge(S.lathe([(r * 0.88, shaft_top), (r * 1.1, shaft_top + cap_h * 0.3), (r * 1.3, shaft_top + cap_h * 0.6),
                                (r * 1.3, shaft_top + cap_h * 0.7)], 16, mat))
            mesh.merge(S.bevel_box(r * 2.8, cap_h * 0.3, r * 2.8, r * 0.05, mat, (0.0, H - cap_h * 0.15, 0.0)))
    m = _one(f"column_{variant}_{seed}", mesh, kind="column")
    _base_socket(m, 0.0, r)
    if variant != "broken":
        _top_socket(m, H, r)
    return m


def _arch_outline(kind, span, rise, spring, W, H):
    """Outer edge of an arched wall piece with the opening cut in from the bottom."""
    hw = span / 2
    if kind == "round":
        top = [(math.cos(math.pi * (1 - k / 12)) * hw, spring + math.sin(math.pi * (1 - k / 12)) * hw) for k in range(13)]
    elif kind == "pointed":
        # two arcs of radius r: the left one is centred at (r - hw) on the springing
        # line and rises until it reaches the middle, then it is mirrored
        r = span * 0.85
        ang_top = math.acos((r - hw) / r)
        left = [((r - hw) - r * math.cos(t), spring + r * math.sin(t)) for t in (ang_top * k / 6 for k in range(7))]
        right = [(-x, y) for x, y in reversed(left)][1:]
        top = left + right
    elif kind == "segmental":
        r = (hw * hw + rise * rise) / (2 * rise)
        cy = spring + rise - r
        a0 = math.asin(hw / r)
        top = [(r * math.sin(-a0 + 2 * a0 * k / 10), cy + r * math.cos(-a0 + 2 * a0 * k / 10)) for k in range(11)]
    else:
        raise ValueError(kind)
    inner = [(-hw, 0.0)] + top + [(hw, 0.0)]
    return [(-W / 2, 0.0)] + inner + [(W / 2, 0.0), (W / 2, H), (-W / 2, H)]


def arch(variant="round", seed=0, span=2.0, depth=0.6):
    """An arched wall piece (the opening runs to the ground) in the xy plane,
    depth along z. Variants: round, pointed, segmental."""
    rng = _rng("arch", variant, seed)
    mat = _stone(rng)
    hw = span / 2
    spring = span * 1.0
    rise = {"round": hw, "pointed": span * 0.75, "segmental": span * 0.25}[variant]
    W, H = span + span * 0.6, spring + rise + span * 0.3
    outline = S.ccw(_arch_outline(variant, span, rise, spring, W, H))
    with uv_density(CELL):
        mesh = S.plate(outline, depth, {"face": mat, "side": mat, "hole": mat})
        # keystone and impost blocks
        ky = spring + rise
        mesh.merge(box(span * 0.16, span * 0.28, depth * 1.08, "carved", center=(0.0, ky + span * 0.08, 0.0),
                       top=(1.4, 1.0)))
        for x in (-hw - span * 0.08, hw + span * 0.08):
            mesh.merge(box(span * 0.36, span * 0.08, depth * 1.1, mat, center=(x, spring, 0.0)))
        mesh.merge(box(W * 1.04, span * 0.06, depth * 1.12, mat, center=(0.0, H - span * 0.03, 0.0)))
    m = _one(f"arch_{variant}_{seed}", mesh, kind="arch", span=span)
    _base_socket(m, 0.0, span / 2)
    _top_socket(m, H, span / 2)
    return m


TRIM_PROFILES = {
    # (x out from the wall, y up), counter-clockwise; scaled by size
    "cornice": [(0.0, 0.0), (0.25, 0.0), (0.25, 0.15), (0.45, 0.35), (0.45, 0.5), (0.8, 0.75), (0.8, 1.0), (0.0, 1.0)],
    "step": [(0.0, 0.0), (0.2, 0.0), (0.2, 0.4), (0.4, 0.4), (0.4, 0.7), (0.6, 0.7), (0.6, 1.0), (0.0, 1.0)],
    "bead": [(0.0, 0.2), (0.3, 0.2), (0.3, 0.8), (0.0, 0.8)],
    "chevron": [(0.0, 0.0), (0.3, 0.2), (0.5, 0.5), (0.3, 0.8), (0.0, 1.0)],
    "plinth": [(0.0, 0.0), (0.5, 0.0), (0.5, 0.6), (0.3, 0.8), (0.3, 1.0), (0.0, 1.0)],
}
TRIM_KINDS = ["cornice", "step", "plinth", "dentil", "crenellation", "chevron", "bead", "rope"]


def trim(variant="cornice", seed=0, length=2.0, size=0.3):
    """Mouldings that run along +x from x=0, fixed to a wall on z=0 (they
    stick out along +z). Crenellations stand up from y=0."""
    rng = _rng("trim", variant, seed)
    mat = rng.choice(["ashlar", "sandstone", "marble", "stone", "carved", "plaster"] if variant != "chevron" else
                     ["panel_light", "panel_dark", "paint_white", "gold"])
    L, s = length, size
    mesh = Mesh()
    path = [(0.0, 0.0, 0.0), (L, 0.0, 0.0)]
    with uv_density(CELL):
        if variant in TRIM_PROFILES and variant not in ("bead",):
            prof = [(x * s, y * s) for x, y in TRIM_PROFILES[variant]]
            mesh.merge(S.sweep(path, prof, mat))
            if variant == "chevron":
                n = max(1, int(L / (s * 1.2)))
                for k in range(n):
                    x = (k + 0.5) * L / n
                    fin = S.plate([(0.0, 0.0), (s * 0.5, s * 0.25), (s * 0.5, s * 0.75), (0.0, s * 0.5)], s * 0.12,
                                  rng.choice(["paint_orange", "light_strip", "panel_dark"]))
                    mesh.merge(on_x(fin).transformed(translate(x, s * 0.1, 0.0)))
        elif variant == "dentil":
            mesh.merge(S.sweep(path, [(0.0, s * 0.6), (s * 0.5, s * 0.6), (s * 0.5, s), (0.0, s)], mat))
            n = max(1, int(L / (s * 0.5)))
            for k in range(n):
                mesh.merge(box(s * 0.25, s * 0.45, s * 0.35, mat, center=((k + 0.5) * L / n, s * 0.37, s * 0.175)))
        elif variant == "crenellation":
            mesh.merge(box(L, s, s * 1.2, mat, center=(L / 2, s / 2, 0.0)))
            n = max(1, int(L / (s * 2)))
            for k in range(n):
                mesh.merge(S.bevel_box(L / n * 0.55, s * 1.2, s * 1.2, s * 0.06, mat, ((k + 0.5) * L / n, s * 1.6, 0.0)))
        elif variant == "bead":
            mesh.merge(S.sweep(path, [(0.0, s * 0.35), (s * 0.15, s * 0.35), (s * 0.15, s * 0.65), (0.0, s * 0.65)], mat))
            n = max(1, int(L / (s * 0.6)))
            for k in range(n):
                mesh.merge(sphere(s * 0.28, mat, 4, 8, ((k + 0.5) * L / n, s * 0.5, s * 0.18)))
        elif variant == "rope":
            for strand in range(2):
                pts = [(L * k / 48, s * 0.5 + math.cos(k * 0.8 + strand * math.pi) * s * 0.18,
                        s * 0.3 + math.sin(k * 0.8 + strand * math.pi) * s * 0.18) for k in range(49)]
                mesh.merge(S.sweep(pts, S.circle(s * 0.2, 6), rng.choice(["oak", "canvas", "gold"]) if strand == 0 else mat))
        else:
            raise ValueError(variant)
    m = _one(f"trim_{variant}_{seed}", mesh, kind="trim", length=L)
    asm.add_socket(m, "back", (L / 2, s / 2, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", s)
    asm.add_socket(m, "end_a", (0.0, s / 2, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", s)
    asm.add_socket(m, "end_b", (L, s / 2, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", s)
    return m


def ornament(variant="finial", seed=0, size=0.5):
    """Decorative pieces standing on y=0 (corbels and crests hang on a wall at z=0)."""
    rng = _rng("ornament", variant, seed)
    mat = rng.choice(["marble", "sandstone", "stone", "carved", "bronze", "gold", "iron"])
    s = size
    with uv_density(CELL):
        if variant == "finial":
            mesh = S.lathe([(s * 0.25, 0.0), (s * 0.25, s * 0.1), (s * 0.12, s * 0.2), (s * 0.2, s * 0.35),
                            (s * 0.2, s * 0.45), (s * 0.08, s * 0.55), (s * 0.08, s * 0.65), (0.0, s * 1.1)], 8, mat)
            mesh.merge(sphere(s * 0.13, mat, 4, 8, (0.0, s * 0.7, 0.0)))
            top = s * 1.1
        elif variant == "corbel":  # an S-curved bracket under a ledge, on the wall z=0
            prof = [(0.0, 0.0), (s * 0.15, 0.0)] + [(s * 0.15 + s * 0.45 * (1 - math.cos(t * math.pi / 2)), s * t * 0.8)
                                                   for t in (0.25, 0.5, 0.75, 1.0)] + [(s * 0.6, s), (0.0, s)]
            mesh = on_x(S.plate(prof, s * 0.4, mat))  # the profile's x becomes +z
            top = s
        elif variant == "keystone":
            mesh = box(s * 0.5, s * 0.8, s * 0.5, mat, center=(0.0, s * 0.4, 0.0), top=(1.5, 1.0))
            mesh.merge(sphere(s * 0.1, "gold", 3, 6, (0.0, s * 0.45, s * 0.27)))
            top = s * 0.8
        elif variant == "rosette":
            petals = S.ccw([(math.cos(a) * s * (0.5 if k % 2 == 0 else 0.33), math.sin(a) * s * (0.5 if k % 2 == 0 else 0.33))
                            for k, a in enumerate(TAU * i / 16 for i in range(16))])
            mesh = S.plate(petals, s * 0.1, mat, bevel=s * 0.03).transformed(translate(0.0, s * 0.5, s * 0.05))
            mesh.merge(S.lathe([(s * 0.15, 0.0), (s * 0.12, s * 0.08), (0.0, s * 0.12)], 8, "gold").transformed(
                compose(translate(0.0, s * 0.5, s * 0.1), rot_x(math.pi / 2))))
            top = s
        elif variant == "crest":
            shield = S.ccw([(-s * 0.4, s), (s * 0.4, s), (s * 0.4, s * 0.5), (s * 0.25, s * 0.2), (0.0, s * 0.05),
                            (-s * 0.25, s * 0.2), (-s * 0.4, s * 0.5)])
            colour = rng.choice(["cloth_red", "cloth_blue", "paint_green", "cloth_purple"])
            mesh = S.plate(shield, s * 0.08, {"face": colour, "side": "gold"}, bevel=s * 0.02).transformed(
                translate(0.0, 0.0, s * 0.04))
            mesh.merge(S.plate(S.offset(shield, s * 0.04), s * 0.05, "gold").transformed(translate(0.0, 0.0, s * 0.01)))
            mesh.merge(S.plate(S.star(s * 0.15, s * 0.06, 5), s * 0.04, "gold").transformed(translate(0.0, s * 0.6, s * 0.1)))
            top = s
        elif variant == "spike":
            mesh = S.lathe([(s * 0.3, 0.0), (s * 0.3, s * 0.1)], 8, "iron")
            for k in range(5):
                a = TAU * k / 5
                tilt = 0.0 if k == 0 else 0.5
                sp = S.lathe([(s * 0.08, 0.0), (0.0, s * (0.9 if k == 0 else 0.6))], 6, "iron")
                mesh.merge(sp.transformed(compose(translate(math.cos(a) * s * 0.15 * (k > 0), s * 0.1,
                                                            math.sin(a) * s * 0.15 * (k > 0)), rot_y(-a), rot_z(-tilt))))
            top = s
        elif variant == "urn":
            mesh = S.lathe([(s * 0.2, 0.0), (s * 0.2, s * 0.08), (s * 0.1, s * 0.15), (s * 0.3, s * 0.45),
                            (s * 0.32, s * 0.6), (s * 0.18, s * 0.8), (s * 0.25, s * 0.85), (s * 0.25, s * 0.9),
                            (s * 0.18, s * 0.9)], 12, mat)
            top = s * 0.9
        else:
            raise ValueError(variant)
    m = _one(f"ornament_{variant}_{seed}", mesh, kind="ornament")
    if variant in ("corbel", "rosette", "crest"):
        asm.add_socket(m, "back", (0.0, s / 2, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", s * 0.3)
    else:
        _base_socket(m, 0.0, s * 0.3)
        _top_socket(m, top, s * 0.1)
    return m


def baluster_mesh(h, mat, r=None):
    r = h * 0.12 if r is None else r
    return S.lathe([(r, 0.0), (r, h * 0.08), (r * 0.6, h * 0.14), (r * 1.1, h * 0.4), (r * 0.5, h * 0.72),
                    (r * 0.75, h * 0.82), (r * 0.75, h * 0.9), (r, h * 0.92), (r, h)], 8, mat)


def balustrade(variant="railing", seed=0, length=2.0, height=0.9):
    """Balusters and railings along +x from x=0, standing on y=0."""
    rng = _rng("balustrade", variant, seed)
    mat = rng.choice(["marble", "sandstone", "stone", "plaster"])
    L, H = length, height
    mesh = Mesh()
    with uv_density(CELL):
        if variant == "baluster":
            mesh.merge(baluster_mesh(H, mat))
            m = _one(f"balustrade_{variant}_{seed}", mesh, kind="baluster")
            _base_socket(m, 0.0, H * 0.1)
            _top_socket(m, H, H * 0.1)
            return m
        mesh.merge(S.bevel_box(L, H * 0.12, H * 0.3, H * 0.02, mat, (L / 2, H * 0.06, 0.0)))
        mesh.merge(S.bevel_box(L, H * 0.1, H * 0.34, H * 0.02, mat, (L / 2, H * 0.95, 0.0)))
        inner = H * 0.78
        if variant == "railing":
            n = max(2, int(L / (H * 0.3)))
            for k in range(n):
                mesh.merge(baluster_mesh(inner, mat).transformed(translate((k + 0.5) * L / n, H * 0.12, 0.0)))
        elif variant == "gothic":
            n = max(1, int(L / (H * 0.6)))
            w = L / n
            for k in range(n):
                cx = (k + 0.5) * w
                out = _arch_outline("pointed", w * 0.6, w * 0.45, inner * 0.35, w, inner)
                mesh.merge(S.plate(S.ccw(out), H * 0.12, mat).transformed(translate(cx, H * 0.12, 0.0)))
        elif variant == "iron":
            mat = rng.choice(["iron", "gunmetal", "bronze"])
            n = max(2, int(L / 0.15))
            for k in range(n):
                x = (k + 0.5) * L / n
                mesh.merge(box(0.025, inner, 0.025, mat, center=(x, H * 0.12 + inner / 2, 0.0)))
                mesh.merge(S.lathe([(0.03, 0.0), (0.0, 0.08)], 4, mat).transformed(translate(x, H * 0.95 + H * 0.05, 0.0)))
        else:
            raise ValueError(variant)
    m = _one(f"balustrade_{variant}_{seed}", mesh, kind="balustrade")
    _base_socket(m, 0.0, H * 0.2)
    asm.add_socket(m, "end_a", (0.0, H / 2, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", H * 0.2)
    asm.add_socket(m, "end_b", (L, H / 2, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "body", H * 0.2)
    return m


def window_frame(variant="gothic", seed=0, width=1.2, height=2.4, depth=0.4):
    """Window surrounds in a block of wall (xy plane, depth along z), with glass."""
    rng = _rng("window", variant, seed)
    mat = _stone(rng)
    W, H, D = width, height, depth
    bw = W * 0.25
    with uv_density(CELL):
        if variant == "gothic":
            hole = _arch_outline("pointed", W, W * 0.6, H - W * 0.6, W, H)[1:-3]
            glass = "stained_glass"
        elif variant == "round":
            hole = S.circle(W / 2, 16, 0.0, H / 2)
            glass = "stained_glass"
        elif variant == "arrow_slit":
            hole = S.ccw([(-W * 0.06, H * 0.1), (W * 0.06, H * 0.1), (W * 0.06, H * 0.45), (W * 0.25, H * 0.45),
                          (W * 0.25, H * 0.55), (W * 0.06, H * 0.55), (W * 0.06, H * 0.9), (-W * 0.06, H * 0.9),
                          (-W * 0.06, H * 0.55), (-W * 0.25, H * 0.55), (-W * 0.25, H * 0.45), (-W * 0.06, H * 0.45)])
            glass = None
        elif variant == "square":
            hole = S.rect(W, H * 0.8, 0.0, H * 0.5)
            glass = "window"
        else:
            raise ValueError(variant)
        hole = S.ccw(hole)
        if variant == "gothic":  # lift the opening off the ground
            hole = [(x, y * 0.85 + H * 0.08) for x, y in hole]
        outer = S.rect(W + 2 * bw, H + bw, 0.0, H / 2)
        mesh = S.plate(outer, D, {"face": mat, "side": mat, "hole": "carved"}, holes=[hole])
        if glass:
            mesh.merge(S.plate(hole, D * 0.05, glass))
            if variant in ("gothic", "square"):
                ys = [p[1] for p in hole]
                mesh.merge(box(W * 0.05, max(ys) - min(ys), D * 0.15, mat, center=(0.0, (max(ys) + min(ys)) / 2, 0.0)))
        mesh.merge(box(W + 2 * bw + 0.1, bw * 0.3, D * 1.3, mat, center=(0.0, bw * 0.15, D * 0.1)))  # sill
    m = _one(f"window_{variant}_{seed}", mesh, kind="window")
    _base_socket(m, 0.0, W / 2)
    asm.add_socket(m, "back", (0.0, H / 2, -D / 2), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", W / 2)
    return m


def buttress(variant="stepped", seed=0, height=4.0, depth=1.6):
    """Buttresses against a wall at z=0, sticking out along +z."""
    rng = _rng("buttress", variant, seed)
    mat = _stone(rng)
    H, D = height, depth
    w = D * 0.45
    with uv_density(CELL):
        if variant == "stepped":
            prof = [(0.0, 0.0), (D, 0.0), (D, H * 0.35), (D * 0.7, H * 0.45), (D * 0.7, H * 0.7), (D * 0.4, H * 0.8),
                    (D * 0.4, H), (0.0, H)]
            mesh = on_x(S.plate(S.ccw(prof), w, mat))
        elif variant == "flying":
            pier = [(D * 0.7, 0.0), (D, 0.0), (D, H * 1.05), (D * 0.85, H * 1.15), (D * 0.7, H * 1.05)]
            mesh = on_x(S.plate(S.ccw(pier), w, mat))
            arc_ = [(D * 0.7 - D * 0.7 * (1 - math.cos(t * math.pi / 2)), H * 0.55 + H * 0.3 * math.sin(t * math.pi / 2))
                    for t in (k / 6 for k in range(7))]
            top = [(x, y + H * 0.12 + (D * 0.7 - x) * 0.2) for x, y in arc_]
            flyer = S.ccw(arc_ + top[::-1])
            mesh.merge(on_x(S.plate(flyer, w * 0.7, mat)))
            mesh.merge(ornament("finial", seed, D * 0.4).parts["body"].mesh.transformed(translate(0.0, H * 1.15, D * 0.85)))
        else:
            raise ValueError(variant)
    m = _one(f"buttress_{variant}_{seed}", mesh, kind="buttress")
    _base_socket(m, 0.0, w)
    asm.add_socket(m, "back", (0.0, H / 2, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", w)
    return m


# --------------------------------------------------------------------------- fantasy

def _flame(h, r):
    """A flickering flame: two crossed, tapering blades."""
    f = Mesh()
    blade = S.plate([(-r, 0.0), (r, 0.0), (r * 0.6, h * 0.5), (0.0, h), (-r * 0.5, h * 0.55)], r * 0.1, "fire")
    f.merge(blade)
    f.merge(blade.transformed(rot_y(math.pi / 2)))
    return f


def crystal(variant="cluster", seed=0, size=1.0):
    """Glowing crystals: cluster (on a rock), single, floating (over a rune plinth)."""
    rng = _rng("crystal", variant, seed)
    s = size

    def shard(r, h):
        return S.lathe([(r, 0.0), (r, h), (0.0, h + r * 1.8)], 6, "crystal")

    mesh = Mesh()
    with uv_density(CELL):
        if variant == "cluster":
            mesh.merge(sphere(s * 0.45, "rock", 3, 7, (0.0, 0.0, 0.0), (1.2, 0.5, 1.0), hemisphere=True))
            for k in range(rng.randint(5, 8)):
                a = rng.random() * TAU
                d = s * rng.uniform(0.0, 0.3) if k else 0.0
                h = s * rng.uniform(0.4, 1.0) * (1.4 if k == 0 else 1.0)
                tilt = 0.0 if k == 0 else rng.uniform(0.3, 0.8)
                mesh.merge(shard(s * rng.uniform(0.07, 0.13), h).transformed(
                    compose(translate(math.cos(a) * d, s * 0.1, math.sin(a) * d), rot_y(-a), rot_z(-tilt))))
            top = s * 1.4
        elif variant == "single":
            mesh.merge(S.lathe([(0.0, 0.0), (s * 0.18, s * 0.3), (s * 0.18, s * 1.1), (0.0, s * 1.5)], 6, "crystal"))
            top = s * 1.5
        elif variant == "floating":
            mesh.merge(S.bevel_box(s * 0.8, s * 0.25, s * 0.8, s * 0.04, "ashlar", (0.0, s * 0.125, 0.0)))
            mesh.merge(cyl(s * 0.36, s * 0.03, "rune_glow", 12, s * 0.25))
            m = _one(f"crystal_{variant}_{seed}", mesh, kind="crystal")
            gem = S.lathe([(0.0, -s * 0.4), (s * 0.2, 0.0), (0.0, s * 0.5)], 6, "crystal")
            m.add("gem", gem, (0.0, s * 0.9, 0.0), parent="body")
            _joint(m, "gem", "y", 0.0, TAU, spin=TAU / 6)
            _base_socket(m, 0.0, s * 0.4)
            return m
        else:
            raise ValueError(variant)
    m = _one(f"crystal_{variant}_{seed}", mesh, kind="crystal")
    _base_socket(m, 0.0, s * 0.4)
    _top_socket(m, top, s * 0.1)
    return m


def crystal_clips(variant, seed):
    if variant != "floating":
        return {"idle": {"models": [crystal(variant, seed)], "fps": 1, "loop": True, "rigid": True}}
    return asm.joint_clips(lambda: crystal(variant, seed), 6, 8, "spin")


def light(variant="brazier", seed=0, size=1.0):
    """Fire and lamps: brazier, lantern, torch, candles, sconce (on a wall at z=0)."""
    rng = _rng("light", variant, seed)
    s = size
    metal = rng.choice(["iron", "bronze", "brass", "gunmetal"])
    mesh = Mesh()
    with uv_density(CELL):
        if variant == "brazier":
            for k in range(3):
                a = TAU * k / 3
                mesh.merge(strut((math.cos(a) * s * 0.35, 0.0, math.sin(a) * s * 0.35),
                                 (math.cos(a) * s * 0.15, s * 0.6, math.sin(a) * s * 0.15), s * 0.04, metal))
            mesh.merge(S.lathe([(s * 0.1, s * 0.55), (s * 0.32, s * 0.7), (s * 0.36, s * 0.82), (s * 0.3, s * 0.82),
                                (s * 0.08, s * 0.66)], 10, metal))
            mesh.merge(sphere(s * 0.25, "obsidian", 2, 7, (0.0, s * 0.75, 0.0), (1.0, 0.3, 1.0), hemisphere=True))
            mesh.merge(_flame(s * 0.5, s * 0.18).transformed(translate(0.0, s * 0.75, 0.0)))
            top = s * 1.3
        elif variant == "lantern":
            mesh.merge(S.bevel_box(s * 0.3, s * 0.05, s * 0.3, s * 0.01, metal, (0.0, s * 0.025, 0.0)))
            mesh.merge(box(s * 0.22, s * 0.3, s * 0.22, "glow", center=(0.0, s * 0.2, 0.0)))
            for x in (-s * 0.12, s * 0.12):
                for z in (-s * 0.12, s * 0.12):
                    mesh.merge(box(s * 0.03, s * 0.32, s * 0.03, metal, center=(x, s * 0.2, z)))
            mesh.merge(box(s * 0.32, s * 0.1, s * 0.32, metal, center=(0.0, s * 0.4, 0.0), top=(0.3, 0.3)))
            handle = [(-s * 0.08, s * 0.45, 0.0), (-s * 0.08, s * 0.58, 0.0), (s * 0.08, s * 0.58, 0.0),
                      (s * 0.08, s * 0.45, 0.0)]
            mesh.merge(S.sweep(handle, S.circle(s * 0.012, 4), metal))
            top = s * 0.58
        elif variant == "torch":
            mesh.merge(cyl(s * 0.03, s * 0.6, "dark_wood", 6))
            mesh.merge(cyl(s * 0.06, s * 0.15, "canvas", 6, s * 0.55, s * 0.05))
            mesh.merge(_flame(s * 0.35, s * 0.08).transformed(translate(0.0, s * 0.68, 0.0)))
            top = s * 1.0
        elif variant == "candles":
            for k in range(rng.randint(3, 6)):
                a = rng.random() * TAU
                d = s * rng.uniform(0.0, 0.15)
                h = s * rng.uniform(0.1, 0.3)
                x, z = math.cos(a) * d, math.sin(a) * d
                mesh.merge(cyl(s * 0.03, h, "bone", 8).transformed(translate(x, 0.0, z)))
                mesh.merge(_flame(s * 0.07, s * 0.02).transformed(translate(x, h, z)))
            top = s * 0.4
        elif variant == "sconce":
            mesh.merge(S.bevel_box(s * 0.15, s * 0.3, s * 0.04, s * 0.01, metal, (0.0, s * 0.35, s * 0.02)))
            mesh.merge(strut((0.0, s * 0.3, 0.02), (0.0, s * 0.45, s * 0.25), s * 0.03, metal))
            mesh.merge(S.lathe([(s * 0.03, 0.0), (s * 0.08, s * 0.08)], 8, metal).transformed(translate(0.0, s * 0.45, s * 0.25)))
            mesh.merge(_flame(s * 0.25, s * 0.06).transformed(translate(0.0, s * 0.52, s * 0.25)))
            m = _one(f"light_{variant}_{seed}", mesh, kind="light")
            asm.add_socket(m, "back", (0.0, s * 0.35, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), "body", s * 0.1)
            return m
        else:
            raise ValueError(variant)
    m = _one(f"light_{variant}_{seed}", mesh, kind="light")
    _base_socket(m, 0.0, s * 0.2)
    _top_socket(m, top, s * 0.05)
    return m


def chain(variant="straight", seed=0, links=8, size=0.1):
    """A chain of alternating links hanging down -y from a ring at y=0 (straight),
    or sagging along +x between two hooks (hanging)."""
    rng = _rng("chain", variant, seed)
    s = size
    metal = rng.choice(["iron", "gunmetal", "bronze", "rust", "gold"])
    link_mesh = S.plate(S.stadium(s * 0.9, s * 0.5), s * 0.18, metal, holes=[S.stadium(s * 0.9, s * 0.25)])
    mesh = Mesh()
    with uv_density(CELL * 0.25):
        pitch = s * 1.5
        if variant == "straight":
            for k in range(links):
                mesh.merge(link_mesh.transformed(compose(translate(0.0, -k * pitch, 0.0), rot_z(math.pi / 2),
                                                         rot_x(math.pi / 2 if k % 2 else 0.0))))
            end = (0.0, -(links - 1) * pitch - s * 0.95, 0.0)
            normal = (0.0, -1.0, 0.0)
        elif variant == "hanging":
            L = links * pitch * 0.85
            sag = L * 0.25
            for k in range(links):
                t = (k + 0.5) / links
                p = (L * t, -sag * math.sin(math.pi * t), 0.0)
                d = (1.0, -sag * math.pi * math.cos(math.pi * t) / L, 0.0)
                ang = math.atan2(d[1], d[0])
                mesh.merge(link_mesh.transformed(compose(translate(*p), rot_z(ang), rot_x(math.pi / 2 if k % 2 else 0.0))))
            end = (L, 0.0, 0.0)
            normal = (1.0, 0.0, 0.0)
        else:
            raise ValueError(variant)
    m = _one(f"chain_{variant}_{seed}", mesh, kind="chain")
    asm.add_socket(m, "top", (0.0, s * 0.5, 0.0) if variant == "straight" else (0.0, 0.0, 0.0),
                   (0.0, 1.0, 0.0) if variant == "straight" else (-1.0, 0.0, 0.0), None, "body", s * 0.3)
    asm.add_socket(m, "end", end, normal, None, "body", s * 0.3)
    return m


def rune_stone(variant="standing", seed=0, size=1.5):
    """Carved stones with glowing runes: standing, slab (a tablet), circle (a ring of small stones)."""
    rng = _rng("rune_stone", variant, seed)
    s = size
    mat = rng.choice(["ashlar", "moss_stone", "stone", "obsidian", "sandstone"])
    mesh = Mesh()
    with uv_density(CELL):
        if variant == "standing":
            mesh.merge(box(s * 0.5, s, s * 0.3, mat, center=(0.0, s * 0.5, 0.0), top=(0.75, 0.8),
                           shift=(rng.uniform(-0.05, 0.05) * s, 0.0)))
            # the front leans back as the stone tapers: tilt the rune panel to match
            lean = math.atan2(s * 0.3 * 0.2 / 2, s)
            mesh.merge(box(s * 0.3, s * 0.6, s * 0.01, "rune_glow").transformed(
                compose(translate(0.0, s * 0.5, s * 0.15 * 0.9 + 0.006), rot_x(-lean))))
            top = s
        elif variant == "slab":
            prof = [(-s * 0.35, 0.0), (s * 0.35, 0.0), (s * 0.35, s * 0.75)] + \
                   [(math.cos(a) * s * 0.35, s * 0.75 + math.sin(a) * s * 0.3) for a in (math.pi * k / 8 for k in range(1, 8))] + \
                   [(-s * 0.35, s * 0.75)]
            mesh.merge(S.plate(S.ccw(prof), s * 0.15, mat, bevel=s * 0.02))
            mesh.merge(box(s * 0.4, s * 0.55, s * 0.02, "rune_glow", center=(0.0, s * 0.5, s * 0.07)))
            top = s * 1.05
        elif variant == "circle":
            for k in range(7):
                a = TAU * k / 7
                h = s * rng.uniform(0.5, 0.8)
                mesh.merge(box(s * 0.25, h, s * 0.18, mat, center=(0.0, h / 2, 0.0), top=(0.8, 0.8)).transformed(
                    compose(translate(math.cos(a) * s, 0.0, math.sin(a) * s), rot_y(-a + math.pi / 2))))
            mesh.merge(lay_flat(S.plate(S.circle(s * 0.35, 12), s * 0.04, "rune_glow")).transformed(
                translate(0.0, s * 0.02, 0.0)))
            top = s * 0.1
        else:
            raise ValueError(variant)
    m = _one(f"rune_stone_{variant}_{seed}", mesh, kind="rune_stone")
    _base_socket(m, 0.0, s * 0.2)
    _top_socket(m, top, s * 0.1)
    return m


def banner(variant="hanging", seed=0, width=0.8, height=1.6):
    """Cloth banners in the xy plane facing +z: hanging (from a rod, socket
    "top"), pole (on a pole standing on y=0), tattered."""
    rng = _rng("banner", variant, seed)
    cloth = rng.choice(["cloth_red", "cloth_blue", "cloth_purple", "paint_green"])
    W, H = width, height
    mesh = Mesh()
    with uv_density(CELL * 2):
        def cloth_mesh(y0):
            cols = 6
            bottom = []
            for i in range(cols + 1):
                x = -W / 2 + W * i / cols
                if variant == "tattered":
                    y = y0 - H + rng.uniform(0.0, 0.25) * H
                elif i == cols // 2:
                    y = y0 - H - W * 0.25  # a point in the middle
                else:
                    y = y0 - H
                bottom.append((x, y))
            outline = [(W / 2, y0), (-W / 2, y0)] + bottom
            outline = S.ccw(outline)
            plate = S.plate(outline, 0.02, {"face": cloth, "side": cloth})
            # gentle folds: shift vertices in z with x
            out = Mesh()
            out.tris = [tuple((p[0], p[1], p[2] + 0.04 * math.sin(p[0] / W * TAU * 1.5)) for p in t[:3]) + t[3:]
                        for t in plate.tris]
            return out
        if variant in ("hanging", "tattered"):
            mesh.merge(cloth_mesh(0.0))
            mesh.merge(cyl(0.025, W * 1.3, "dark_wood", 6).transformed(compose(translate(-W * 0.65, 0.02, 0.0),
                                                                                rot_z(-math.pi / 2))))
            mesh.merge(ornament("crest", seed, W * 0.5).parts["body"].mesh.transformed(translate(0.0, -H * 0.65, 0.03)))
        elif variant == "pole":
            ph = H * 2.2
            mesh.merge(cyl(0.03, ph, "dark_wood", 6))
            mesh.merge(sphere(0.06, "gold", 3, 6, (0.0, ph + 0.04, 0.0)))
            mesh.merge(cyl(0.02, W * 1.1, "dark_wood", 6).transformed(compose(translate(-W * 0.55, ph - 0.1, 0.05),
                                                                                rot_z(-math.pi / 2))))
            mesh.merge(cloth_mesh(ph - 0.1).transformed(translate(0.0, 0.0, 0.05)))
            mesh.merge(ornament("crest", seed, W * 0.5).parts["body"].mesh.transformed(translate(0.0, ph - 0.1 - H * 0.65, 0.08)))
        else:
            raise ValueError(variant)
    m = _one(f"banner_{variant}_{seed}", mesh, kind="banner")
    if variant == "pole":
        _base_socket(m, 0.0, 0.05)
    else:
        asm.add_socket(m, "top", (0.0, 0.02, 0.0), (0.0, 1.0, 0.0), None, "body", 0.05)
    return m


# --------------------------------------------------------------------------- tools (end effectors)

def tool(variant="gripper", seed=0, size=0.4):
    """End effectors for arms, pointing +y from a mount on y=0 (socket "base")."""
    rng = _rng("tool", variant, seed)
    c = _scheme(rng)
    s = size
    m = _model(f"tool_{variant}_{seed}", kind="tool")
    with uv_density(CELL):
        if variant == "gripper":
            m.add("body", S.bevel_box(s * 0.8, s * 0.35, s * 0.35, s * 0.04, c["body"], (0.0, s * 0.175, 0.0)))
            for side in (-1, 1):
                finger = S.bevel_box(s * 0.1, s * 0.55, s * 0.3, s * 0.02, c["trim"], (0.0, s * 0.275, 0.0))
                finger.merge(box(s * 0.04, s * 0.25, s * 0.28, "rubber", center=(-side * s * 0.07, s * 0.4, 0.0)))
                name = "finger_l" if side < 0 else "finger_r"
                m.add(name, finger, (side * s * 0.3, s * 0.35, 0.0), parent="body")
                closing = -side * s * 0.15  # fingers slide towards each other
                _joint(m, name, "x", min(0.0, closing), max(0.0, closing), "slide")
        elif variant == "claw":
            m.add("body", S.lathe([(s * 0.3, 0.0), (s * 0.3, s * 0.15), (s * 0.2, s * 0.3)], 10, c["body"]))
            for k in range(3):
                a = TAU * k / 3
                finger = strut((0.0, 0.0, 0.0), (0.0, s * 0.4, s * 0.12), s * 0.07, c["trim"])
                finger.merge(strut((0.0, s * 0.4, s * 0.12), (0.0, s * 0.65, -s * 0.02), s * 0.06, c["dark"]))
                name = f"finger_{k}"
                m.add(name, finger, (math.cos(a) * s * 0.18, s * 0.28, math.sin(a) * s * 0.18), parent="body")
                m.parts[name].rot = (0.0, -a + math.pi / 2, 0.0)  # Ry @ Rx: the curl about local x, then the yaw
                _joint(m, name, "x", -0.1, 0.45)
        elif variant == "drill":
            m.add("body", S.lathe([(s * 0.3, 0.0), (s * 0.3, s * 0.3), (s * 0.15, s * 0.45)], 10, c["body"]))
            bit = S.lathe([(s * 0.08, 0.0), (s * 0.08, s * 0.5), (0.0, s * 0.7)], 6, c["shiny"])
            for k in range(6):  # a spiral flute
                bit.merge(box(s * 0.18, s * 0.04, s * 0.04, c["dark"], center=(0.0, s * 0.08 * k + s * 0.06, 0.0)).transformed(
                    rot_y(k * 0.9)))
            m.add("bit", bit, (0.0, s * 0.45, 0.0), parent="body")
            _joint(m, "bit", "y", 0.0, TAU, spin=TAU / 6)
        elif variant == "welder":
            body = S.bevel_box(s * 0.3, s * 0.3, s * 0.3, s * 0.04, c["body"], (0.0, s * 0.15, 0.0))
            body.merge(strut((0.0, s * 0.3, 0.0), (0.0, s * 0.7, s * 0.15), s * 0.06, c["shiny"], round_=True))
            body.merge(S.lathe([(s * 0.05, 0.0), (s * 0.02, s * 0.1)], 6, "heat").transformed(
                compose(translate(0.0, s * 0.7, s * 0.15), rot_x(0.36))))
            body.merge(sphere(s * 0.04, "light_strip", 3, 6, (0.0, s * 0.8, s * 0.19)))
            body.merge(S.sweep([(s * 0.15, s * 0.1, 0.0), (s * 0.3, s * 0.0, 0.0), (s * 0.3, -s * 0.3, 0.0)],
                               S.circle(s * 0.025, 5), "hose"))
            m.add("body", body)
        elif variant == "magnet":
            body = cyl(s * 0.12, s * 0.3, c["dark"], 8)
            body.merge(S.lathe([(s * 0.32, s * 0.3), (s * 0.32, s * 0.45), (s * 0.25, s * 0.5), (s * 0.1, s * 0.5)], 14,
                               c["accent"]).transformed(compose(translate(0.0, s * 0.8, 0.0), rot_x(math.pi))))
            body.merge(cyl(s * 0.33, s * 0.03, "hazard", 14, s * 0.47))
            m.add("body", body)
        else:
            raise ValueError(variant)
    _base_socket(m, 0.0, s * 0.3)
    return m


def tool_clips(variant, seed):
    return asm.joint_clips(lambda: tool(variant, seed), 6, 8, "work")


# --------------------------------------------------------------------------- assemblies

def _head(name, mesh, base_y=0.0):
    m = _one(name, mesh)
    _base_socket(m, base_y, 0.2)
    return m


def _forget_rest(m):
    """Make the current pose the joints' rest pose (ranges are relative to it)."""
    for j in m.meta.get("joints", []):
        j.pop("rest", None)


def _set_ranges(m, ranges):
    """Set the working range of joints by the end of their part name."""
    for j in m.meta.get("joints", []):
        hits = [sfx for sfx in ranges if j["part"].endswith(sfx)]
        if hits:
            j["range"] = list(ranges[max(hits, key=len)])


ASSEMBLIES = ["robot_arm", "saw_arm", "turret_mount", "mech_leg", "crane_arm", "sensor_mast"]


def assembly(variant="robot_arm", seed=0, size=1.0):
    """Machines snapped together from the parts above with sockets. Every
    moving part keeps its joint, so the "work" clip animates the whole rig."""
    rng = _rng("assembly", variant, seed)
    s = size
    pick = lambda opts: opts[rng.randrange(len(opts))]  # noqa: E731
    v = seed
    if variant in ("robot_arm", "saw_arm"):
        base = joint("turntable", v, s * 0.9) if variant == "robot_arm" else joint("knuckle", v, s * 0.6)
        base.name = f"assembly_{variant}_{seed}"
        asm.attach(base, "arm", joint("clevis", v, s * 0.5), "base", prefix="shoulder/")
        asm.attach(base, "shoulder/arm", beam(pick(["box", "i", "tube"]), v, s * 1.1, s * 0.22), "end_a", prefix="upper/")
        asm.attach(base, "upper/end_b", joint("clevis", v + 1, s * 0.4), "base", prefix="elbow/")
        asm.attach(base, "elbow/arm", beam(pick(["box", "c", "tube"]), v + 1, s * 0.9, s * 0.18), "end_a", prefix="fore/")
        if variant == "robot_arm":
            asm.attach(base, "fore/end_b", joint("clevis", v + 2, s * 0.3), "base", prefix="wrist/")
            asm.attach(base, "wrist/arm", tool(pick(["gripper", "claw", "drill", "welder", "magnet"]), v, s * 0.35),
                       "base", prefix="tool/")
        else:
            saw = gear("sprocket", v, s * 0.45, 28, s * 0.03)
            asm.attach(base, "fore/end_b", saw, "axle_back", prefix="saw/")
        _set_ranges(base, {"shoulder/arm": (-0.4, 0.4), "elbow/arm": (-0.5, 0.4), "wrist/arm": (-0.5, 0.5),
                           "arm": (-0.8, 0.8)})
        asm.pose(base, {"arm": 1.2, "shoulder/arm": -0.5, "elbow/arm": 1.5, "wrist/arm": 0.6})
        _forget_rest(base)
        m = base
    elif variant == "turret_mount":
        m = joint("turntable", v, s * 1.2)
        m.name = f"assembly_{variant}_{seed}"
        asm.attach(m, "arm", joint("clevis", v, s * 0.9), "base", prefix="yoke/")
        c = _scheme(rng)
        with uv_density(CELL):
            head = S.bevel_box(s * 0.6, s * 0.45, s * 0.9, s * 0.06, c["body"], (0.0, s * 0.1, 0.0))
            for x in (-s * 0.14, s * 0.14):
                head.merge(cyl(s * 0.06, s * 1.2, c["dark"], 8).transformed(compose(translate(x, s * 0.15, s * 0.3),
                                                                                     rot_x(math.pi / 2))))
                head.merge(cyl(s * 0.08, s * 0.12, c["trim"], 8).transformed(compose(translate(x, s * 0.15, s * 1.4),
                                                                                      rot_x(math.pi / 2))))
            head.merge(box(s * 0.2, s * 0.12, s * 0.2, "screen", center=(s * 0.32, s * 0.25, s * 0.1)))
        asm.attach(m, "yoke/arm", _head("head", head, -s * 0.12), "base", prefix="gun/")
        _set_ranges(m, {"yoke/arm": (-0.4, 0.3), "arm": (-1.2, 1.2)})
    elif variant == "mech_leg":
        m = joint("knuckle", v, s * 0.5)
        m.name = f"assembly_{variant}_{seed}"
        asm.attach(m, "arm", joint("clevis", v, s * 0.5), "base", prefix="hip/")
        asm.attach(m, "hip/arm", beam("box", v, s * 1.0, s * 0.25), "end_a", prefix="thigh/")
        asm.attach(m, "thigh/end_b", joint("clevis", v + 1, s * 0.45), "base", prefix="knee/")
        asm.attach(m, "knee/arm", beam("box", v + 1, s * 1.0, s * 0.2), "end_a", prefix="shin/")
        asm.attach(m, "shin/end_b", joint("ball", v, s * 0.4), "base", prefix="ankle/")
        foot = panel("armor", v, s * 0.6, s * 0.9, s * 0.12)
        asm.attach(m, "ankle/arm", foot, "back", prefix="foot/")
        _set_ranges(m, {"hip/arm": (-0.5, 0.4), "knee/arm": (-0.4, 0.5), "ankle/arm": (-0.3, 0.3), "arm": (-0.2, 0.2)})
        asm.pose(m, {"hip/arm": 0.5, "knee/arm": -1.0, "ankle/arm": 0.5})
        _forget_rest(m)
        # built down from the hip mount: turn it over so the foot stands on y=0
        lo, hi = m.world_mesh().bounds()
        m.parts["body"].rot = (math.pi, 0.0, 0.0)
        m.parts["body"].offset = (0.0, hi[1], 0.0)
    elif variant == "crane_arm":
        m = joint("turntable", v, s * 1.4)
        m.name = f"assembly_{variant}_{seed}"
        asm.attach(m, "arm", joint("clevis", v, s * 0.8), "base", prefix="luff/")
        asm.attach(m, "luff/arm", truss("triangle", v, s * 4.0, s * 0.5, 6), "end_a", prefix="boom/")
        asm.attach(m, "boom/end_b", tool("magnet", v, s * 0.6), "base", prefix="hook/")
        _set_ranges(m, {"luff/arm": (-0.3, 0.3), "arm": (-0.8, 0.8)})
        asm.pose(m, {"luff/arm": -0.9})
        _forget_rest(m)
    elif variant == "sensor_mast":
        m = pylon("lattice", v, s * 4.0)
        m.name = f"assembly_{variant}_{seed}"
        asm.attach(m, "top", joint("knuckle", v, s * 0.4), "base", prefix="pan/")
        asm.attach(m, "pan/arm", cap("dish", v, s * 1.2), "base", prefix="dish/")
        _set_ranges(m, {"pan/arm": (-math.pi, math.pi)})
    else:
        raise ValueError(variant)
    m.meta["kind"] = "assembly"
    m.meta["atlas"] = LAYOUT
    return m


def assembly_clips(variant, seed):
    return asm.joint_clips(lambda: assembly(variant, seed), 8, 6, "work")


# --------------------------------------------------------------------------- greebles

GREEBLE_STYLES = ["scifi", "industrial", "ornate", "pipes"]


def greeble_surface(width=2.0, depth=2.0, style="scifi", seed=0, density=0.7, plate=True):
    """A Mesh of small parts packed on the plane y=0 over width x depth
    (centred on the origin, facing +y): ready to merge onto any flat face."""
    rng = _rng("greeble", style, seed, width, depth)
    c = _scheme(rng)
    g = 0.1  # packing grid, metres
    nx, nz = max(1, int(width / g)), max(1, int(depth / g))
    used = [[False] * nz for _ in range(nx)]
    out = Mesh()
    with uv_density(CELL):
        if plate:
            out.merge(box(width, 0.04, depth, {"scifi": c["trim"], "industrial": "tread_plate", "ornate": "carved",
                                                "pipes": "panel_dark"}[style], center=(0.0, 0.02, 0.0)))
        y0 = 0.04 if plate else 0.0
        tries = int(nx * nz * density * 0.6) + 8
        sizes = {"scifi": [(2, 2), (3, 2), (4, 3), (2, 6), (6, 2), (3, 3), (1, 4)],
                 "industrial": [(2, 2), (3, 3), (4, 2), (2, 5), (1, 6), (5, 3)],
                 "ornate": [(3, 3), (2, 2), (4, 4), (6, 1), (1, 6)],
                 "pipes": [(1, 12), (12, 1), (2, 10), (10, 2), (2, 2), (3, 3)]}[style]
        for _ in range(tries):
            sw, sd = rng.choice(sizes)
            if rng.random() < 0.5:
                sw, sd = sd, sw
            sw, sd = min(sw, nx), min(sd, nz)
            i0, k0 = rng.randrange(0, nx - sw + 1), rng.randrange(0, nz - sd + 1)
            if any(used[i][k] for i in range(i0, i0 + sw) for k in range(k0, k0 + sd)):
                continue
            for i in range(i0, i0 + sw):
                for k in range(k0, k0 + sd):
                    used[i][k] = True
            w, d = sw * g * 0.9, sd * g * 0.9
            cx = -width / 2 + (i0 + sw / 2) * g
            cz = -depth / 2 + (k0 + sd / 2) * g
            out.merge(_greeble_piece(style, rng, c, w, d, y0).transformed(translate(cx, 0.0, cz)))
    return out


def _greeble_piece(style, rng, c, w, d, y0):
    p = Mesh()
    small, big = min(w, d), max(w, d)
    along_x = w >= d
    if style == "scifi":
        kind = rng.choice(["block", "block", "cap", "vent", "strip", "screen", "stack", "pipe"])
    elif style == "industrial":
        kind = rng.choice(["block", "bolts", "pipe", "junction", "valve", "tread", "hazard", "cap"])
    elif style == "ornate":
        kind = rng.choice(["carved", "rosette", "bead", "arcade", "boss", "carved"])
    else:
        kind = rng.choice(["pipe", "pipe", "pipe", "clamp", "valve", "cap"])
    h = small * rng.uniform(0.3, 0.9)
    if kind == "block":
        p.merge(S.bevel_box(w, h, d, small * 0.12, rng.choice([c["body"], c["trim"], c["dark"]]), (0.0, y0 + h / 2, 0.0)))
        if rng.random() < 0.5:
            p.merge(S.bevel_box(w * 0.6, h * 0.4, d * 0.6, small * 0.06, c["trim"], (0.0, y0 + h * 1.2, 0.0)))
    elif kind == "cap":
        r = small * 0.45
        p.merge(S.lathe([(r, y0), (r, y0 + h * 0.4), (r * 0.7, y0 + h * 0.5), (r * 0.7, y0 + h * 0.8), (0.0, y0 + h * 0.8)],
                        10, c["trim"], seg_mats=[None, None, c["dark"], c["dark"]]))
    elif kind == "vent":
        p.merge(box(w, h * 0.4, d, "vent", center=(0.0, y0 + h * 0.2, 0.0)))
    elif kind == "strip":
        p.merge(box(w, h * 0.3, d, c["dark"], center=(0.0, y0 + h * 0.15, 0.0)))
        p.merge(box(w * (0.9 if along_x else 0.3), h * 0.1, d * (0.3 if along_x else 0.9), "light_strip",
                    center=(0.0, y0 + h * 0.33, 0.0)))
    elif kind == "screen":
        p.merge(S.bevel_box(w, h * 0.5, d, small * 0.08, c["dark"], (0.0, y0 + h * 0.25, 0.0)))
        p.merge(box(w * 0.8, h * 0.02, d * 0.8, "screen", center=(0.0, y0 + h * 0.5, 0.0)))
    elif kind == "stack":
        for k in range(3):
            f = 1 - k * 0.25
            p.merge(S.bevel_box(w * f, h * 0.35, d * f, small * 0.05, rng.choice([c["body"], c["trim"]]),
                                (0.0, y0 + h * 0.35 * (k + 0.5), 0.0)))
    elif kind in ("pipe", "clamp"):
        r = small * 0.3
        a, b = ((-w / 2, y0 + r, 0.0), (w / 2, y0 + r, 0.0)) if along_x else ((0.0, y0 + r, -d / 2), (0.0, y0 + r, d / 2))
        p.merge(strut(a, b, r * 2, rng.choice(["metal", "copper", "paint_yellow", "gunmetal", "hose"]), round_=True))
        n = max(1, int(big / 0.4))
        for k in range(n):
            t = (k + 0.5) / n - 0.5
            cxz = (t * w, 0.0) if along_x else (0.0, t * d)
            p.merge(box(r * 0.8 if along_x else r * 2.6, r * 2.2, r * 2.6 if along_x else r * 0.8, c["trim"],
                        center=(cxz[0], y0 + r * 1.1, cxz[1])))
    elif kind == "junction":
        p.merge(S.bevel_box(w, h, d, small * 0.05, c["body"], (0.0, y0 + h / 2, 0.0)))
        p.merge(box(w * 0.3, h * 0.2, d * 1.02, "decal_marks", center=(0.0, y0 + h * 0.7, 0.0)))
    elif kind == "valve":
        r = small * 0.3
        p.merge(cyl(r, h, c["trim"], 8, y0))
        rim = [(math.cos(a) * r * 1.6, y0 + h, math.sin(a) * r * 1.6) for a in (TAU * k / 8 for k in range(8))]
        p.merge(S.sweep(rim, S.circle(r * 0.15, 4), c["accent"], closed=True))
    elif kind == "bolts":
        n = max(2, int(big / 0.1))
        for k in range(n):
            t = (k + 0.5) / n - 0.5
            p.merge(hex_bolt(0.02, c["shiny"]).transformed(translate(t * w if along_x else 0.0, y0, 0.0 if along_x else t * d)))
    elif kind == "tread":
        p.merge(box(w, 0.02, d, "tread_plate", center=(0.0, y0 + 0.01, 0.0)))
    elif kind == "hazard":
        p.merge(S.bevel_box(w, h * 0.5, d, small * 0.05, "hazard", (0.0, y0 + h * 0.25, 0.0)))
    elif kind == "carved":
        p.merge(S.bevel_box(w, h * 0.5, d, small * 0.1, rng.choice(["carved", "marble", "ashlar"]), (0.0, y0 + h * 0.25, 0.0)))
    elif kind == "rosette":
        r = small * 0.45
        petals = S.star(r, r * 0.65, 8)
        p.merge(lay_flat(S.plate(petals, r * 0.2, rng.choice(["marble", "gold", "carved"]))).transformed(
            translate(0.0, y0 + r * 0.1, 0.0)))
        p.merge(sphere(r * 0.25, "gold", 3, 6, (0.0, y0 + r * 0.2, 0.0)))
    elif kind == "bead":
        n = max(1, int(big / (small * 1.1)))
        for k in range(n):
            t = (k + 0.5) / n - 0.5
            p.merge(sphere(small * 0.4, "marble", 3, 6, (t * w if along_x else 0.0, y0 + small * 0.3, 0.0 if along_x else t * d)))
    elif kind == "arcade":
        n = max(1, int(big / small))
        for k in range(n):
            t = (k + 0.5) / n - 0.5
            outline = S.ccw(_arch_outline("round", small * 0.5, small * 0.25, small * 0.3, small * 0.9, small * 0.9))
            piece = lay_flat(S.plate(outline, small * 0.15, "carved")).transformed(translate(0.0, y0 + small * 0.075, 0.0))
            if not along_x:
                piece = piece.transformed(rot_y(math.pi / 2))
            p.merge(piece.transformed(translate(t * w if along_x else 0.0, 0.0, 0.0 if along_x else t * d)))
    elif kind == "boss":
        p.merge(S.lathe([(small * 0.45, y0), (small * 0.45, y0 + h * 0.2), (small * 0.3, y0 + h * 0.5), (0.0, y0 + h * 0.6)],
                        8, rng.choice(["gold", "bronze", "marble"])))
    return p


def greeble(variant="scifi", seed=0, width=2.0, depth=2.0, density=0.7):
    """A greebled panel: small parts packed onto a base plate lying on y=0."""
    mesh = greeble_surface(width, depth, variant, seed, density)
    m = _one(f"greeble_{variant}_{seed}", mesh, kind="greeble")
    _base_socket(m, 0.0, min(width, depth) / 2)
    return m


# --------------------------------------------------------------------------- registry

_P = Param
_MECH = ("kitbash", "mechanical", "scifi")
_ARCH = ("kitbash", "architecture", "fantasy")
register("kitbash", "joint", joint, ["clevis", "hinge", "knuckle", "universal", "ball", "turntable"], _MECH, LAYOUT,
         clips=lambda v, s: asm.joint_clips(lambda: joint(v, s), 8, 8, "work"),
         params={"size": _P(0.4, 0.05, 5.0, "overall size in metres")})
register("kitbash", "piston", piston, ["hydraulic", "pneumatic", "telescopic"], _MECH, LAYOUT, clips=piston_clips,
         params={"length": _P(1.2, 0.2, 10.0, "closed length"), "radius": _P(0.08, 0.01, 1.0),
                 "extend": _P(0.5, 0.0, 1.0, "how far the rod is out")})
register("kitbash", "link", link, ["arm", "plate3", "plate4", "dogbone", "gusset", "cam", "bracket_l"], _MECH, LAYOUT,
         params={"length": _P(0.6, 0.05, 6.0), "thickness": _P(0.04, 0.005, 0.5)})
register("kitbash", "gear", gear, ["spur", "sprocket", "pulley", "ring", "bevel", "wheel"], _MECH, LAYOUT,
         clips=gear_clips, params={"radius": _P(0.3, 0.02, 5.0), "teeth": _P(16, 6, 96), "thickness": _P(0.06, 0.005, 1.0)})
register("kitbash", "rotor", rotor, ["propeller", "fan", "turbine", "impeller"], _MECH, LAYOUT, clips=rotor_clips,
         params={"radius": _P(0.6, 0.05, 10.0), "blades": _P(3, 2, 24)})
register("kitbash", "fastener", fastener, ["bolt", "hex_nut", "rivet", "screw", "cross_screw", "washer", "stud_row"],
         _MECH, LAYOUT, params={"size": _P(0.06, 0.005, 1.0, "head radius")})
register("kitbash", "cap", cap, ["disc", "dome", "hub", "cutout", "vent_cap", "lens", "port", "dish"], _MECH, LAYOUT,
         params={"radius": _P(0.25, 0.02, 5.0)})
register("kitbash", "pipe", pipe, ["straight", "elbow", "elbow45", "tee", "cross", "reducer", "valve", "coupling",
                                   "hose", "cable", "bundle"], _MECH + ("industrial",), LAYOUT,
         clips=lambda v, s: asm.joint_clips(lambda: pipe(v, s), 6, 6, "work") if v == "valve" else
         {"idle": {"models": [pipe(v, s)], "fps": 1, "loop": True, "rigid": True}},
         params={"length": _P(2.0, 0.1, 30.0), "radius": _P(0.1, 0.01, 2.0)})
register("kitbash", "panel", panel, ["inset", "armor", "hex", "vent", "grille", "screen", "tread", "louvre", "hatch",
                                     "crate"], _MECH, LAYOUT,
         params={"width": _P(1.0, 0.1, 10.0), "height": _P(1.0, 0.1, 10.0), "depth": _P(0.08, 0.01, 1.0)})
register("kitbash", "housing", housing, ["motor", "power_cell", "capsule", "tank", "junction_box", "servo", "sensor",
                                         "lamp", "thruster", "radiator", "battery", "generator"], _MECH, LAYOUT,
         clips=lambda v, s: asm.joint_clips(lambda: housing(v, s), 8, 6, "work"),
         params={"size": _P(0.6, 0.05, 10.0)})
register("kitbash", "beam", beam, BEAM_SECTIONS, _MECH + ("structure",), LAYOUT,
         params={"length": _P(3.0, 0.1, 50.0), "width": _P(0.2, 0.02, 3.0)})
register("kitbash", "truss", truss, ["flat", "box", "triangle"], _MECH + ("structure",), LAYOUT,
         params={"length": _P(4.0, 0.5, 60.0), "width": _P(0.6, 0.1, 5.0), "bays": _P(4, 1, 40)})
register("kitbash", "rail", rail, ["ladder", "cage_ladder", "handrail", "grab_handle"], _MECH + ("structure",), LAYOUT,
         params={"length": _P(3.0, 0.3, 30.0)})
register("kitbash", "pylon", pylon, ["scifi", "lattice", "obelisk"], ("kitbash", "structure", "scifi", "fantasy"),
         LAYOUT, params={"height": _P(4.0, 0.5, 60.0)})
register("kitbash", "tool", tool, ["gripper", "claw", "drill", "welder", "magnet"], _MECH, LAYOUT, clips=tool_clips,
         params={"size": _P(0.4, 0.05, 5.0)})
register("kitbash", "assembly", assembly, ASSEMBLIES, _MECH + ("assembly",), LAYOUT, clips=assembly_clips,
         params={"size": _P(1.0, 0.2, 10.0)})
register("kitbash", "greeble", greeble, GREEBLE_STYLES, ("kitbash", "greeble", "scifi", "architecture"), LAYOUT,
         params={"width": _P(2.0, 0.2, 20.0), "depth": _P(2.0, 0.2, 20.0), "density": _P(0.7, 0.05, 1.0)})
register("kitbash", "column", column, ["plain", "fluted", "square", "clustered", "twisted", "broken"], _ARCH, LAYOUT,
         params={"height": _P(3.0, 0.5, 30.0), "radius": _P(0.25, 0.05, 3.0)})
register("kitbash", "arch", arch, ["round", "pointed", "segmental"], _ARCH, LAYOUT,
         params={"span": _P(2.0, 0.3, 20.0), "depth": _P(0.6, 0.05, 5.0)})
register("kitbash", "trim", trim, TRIM_KINDS, _ARCH, LAYOUT,
         params={"length": _P(2.0, 0.1, 50.0), "size": _P(0.3, 0.02, 3.0)})
register("kitbash", "ornament", ornament, ["finial", "corbel", "keystone", "rosette", "crest", "spike", "urn"], _ARCH,
         LAYOUT, params={"size": _P(0.5, 0.05, 5.0)})
register("kitbash", "balustrade", balustrade, ["baluster", "railing", "gothic", "iron"], _ARCH, LAYOUT,
         params={"length": _P(2.0, 0.3, 30.0), "height": _P(0.9, 0.3, 3.0)})
register("kitbash", "window_frame", window_frame, ["gothic", "round", "arrow_slit", "square"], _ARCH, LAYOUT,
         params={"width": _P(1.2, 0.2, 10.0), "height": _P(2.4, 0.3, 15.0), "depth": _P(0.4, 0.05, 3.0)})
register("kitbash", "buttress", buttress, ["stepped", "flying"], _ARCH, LAYOUT,
         params={"height": _P(4.0, 1.0, 40.0), "depth": _P(1.6, 0.3, 10.0)})
register("kitbash", "crystal", crystal, ["cluster", "single", "floating"], ("kitbash", "fantasy"), LAYOUT,
         clips=crystal_clips, params={"size": _P(1.0, 0.1, 10.0)})
register("kitbash", "light", light, ["brazier", "lantern", "torch", "candles", "sconce"], ("kitbash", "fantasy", "light"),
         LAYOUT, params={"size": _P(1.0, 0.1, 5.0)})
register("kitbash", "chain", chain, ["straight", "hanging"], ("kitbash", "fantasy", "mechanical"), LAYOUT,
         params={"links": _P(8, 2, 200), "size": _P(0.1, 0.01, 2.0)})
register("kitbash", "rune_stone", rune_stone, ["standing", "slab", "circle"], ("kitbash", "fantasy"), LAYOUT,
         params={"size": _P(1.5, 0.2, 10.0)})
register("kitbash", "banner", banner, ["hanging", "pole", "tattered"], ("kitbash", "fantasy"), LAYOUT,
         params={"width": _P(0.8, 0.2, 5.0), "height": _P(1.6, 0.3, 10.0)})
