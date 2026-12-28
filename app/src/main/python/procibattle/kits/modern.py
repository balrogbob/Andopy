"""Modern buildings you can walk through: office blocks and towers, apartment
blocks, walk-ups, and shops with flats over them, built from the plans of
procibattle.floorplan by the walkable kit's builder (atlas "modern").

  modern     office_block, office_tower, apartment_block, walkup, mixed_use:
             every storey furnished (desks, meeting rooms, break rooms,
             toilets; living rooms, kitchens, bedrooms, bathrooms; a lobby
             with a reception desk or mailboxes; shops and a cafe), a
             switchback stair up every storey, lifts that work (each car is
             a part that slides up its shaft, the doors slide open: see
             meta["lifts"]), a flat roof with a parapet, plant and a stair
             head; curtain walls on offices, brick, render or cladding on
             flats
  furniture  each piece on its own (desk, desk_pod, office_chair, sofa,
             bed_double, kitchen_run, toilet, ...)

The model's meta is the walkable kit's (plan, rooms, doors, links, spots,
floors) plus "lifts" and "building" (the plan's kind, storeys, core and
corridor row). Parts are named by storey ("f2_walls", "f2_room14/...") so
walkable.cutaway(model, level) opens up any storey.
"""

import math

from .. import assembly as asm
from .. import floorplan as FP
from .. import plan as P
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, sphere, translate, wall
from ..registry import Param, register
from . import dungeon as D
from . import houses as H
from . import interiors as I
from . import walkable as W

LAYOUT = "modern"
C = P.C
T = I.THICK
DOOR_W, DOOR_H = I.DOOR_W, I.DOOR_H
WIN_W, WIN_SILL, WIN_TOP = 1.4, 0.8, 2.35


def _one(name, m, kind="furniture"):
    return H.one(name, m, kind, LAYOUT)


# --------------------------------------------------------------------------- walls

FACES = {"curtain": "gunmetal", "render": "render", "brick": "brick", "brick_buff": "brick_buff",
         "cladding": "cladding", "concrete": "concrete", "drywall": "drywall", "paint_cream": "paint_cream",
         "paint_sage": "paint_sage", "paint_slate": "paint_slate", "paint_accent": "paint_accent",
         "kitchen_tile": "kitchen_tile", "bath_tile": "bath_tile", "wall_tile": "wall_tile",
         "glass_partition": "drywall", "logo_wall": "logo_wall", "wood_veneer": "wood_veneer"}
SOLID_OUTER = ["render", "brick", "brick_buff", "cladding"]
PAINTS = ["drywall", "paint_cream", "paint_sage", "paint_slate", "paint_accent"]


def _run(m, x0, x1, y0, y1, face, back=None, cap=None):
    """A slab of wall from x0 to x1 along z = 0 (THICK behind, its back in
    `back`), y0 to y1, its top (and any underside) in `cap`."""
    if x1 - x0 < 1e-6 or y1 - y0 < 1e-6:
        return
    back = back or face
    cap = cap or back
    D.wall_run(m, (x0, 0.0), (x1, 0.0), (0.0, 1.0), y0, y1, face, cap, back=False)
    wall((x1, -T), (x0, -T), y0, y1, back, cell=C, outside=((x0 + x1) / 2, -T - 1.0), mesh=m)
    if y0 > 0:
        m.poly([(x0, y0, 0.0), (x1, y0, 0.0), (x1, y0, -T), (x0, y0, -T)], cap,
               outward=((x0 + x1) / 2, y0 - 1.0, -T / 2))


def _glass(m, x0, x1, y0, y1, z, front, back):
    for sgn, mat in ((1, front), (-1, back)):
        pts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
        uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
        m.poly(pts if sgn > 0 else pts[::-1], mat, outward=(0.0, (y0 + y1) / 2, z + sgn),
               uvs=uvs if sgn > 0 else uvs[::-1])


def _leaf(mat, handle="chrome"):
    leaf = box(DOOR_W - 0.04, DOOR_H - 0.03, 0.05, {"front": mat, "back": mat, "default": "wood_veneer"
                                                     if mat == "door_flush" else "steel"},
               center=(DOOR_W / 2, DOOR_H / 2, 0.0))
    for z in (0.05, -0.05):
        leaf.merge(box(0.14, 0.03, 0.03, handle, center=(DOOR_W - 0.2, 1.02, z)))
    return leaf


def modern_wall(style="drywall", opening="none", height=3.0, glass="glass", faces=None, solid=None):
    """One 2 m wall from x = -1 to 1, facing +z (its back at z = -THICK): its
    mesh and its door (None, a leaf hinged at x = -DOOR_W / 2, or for a lift
    two sliding leaves with the way each opens). `style` may be a pair
    (front, back). Styles: curtain (glazing from floor to ceiling, dark
    spandrel glass over the slab), render, brick, brick_buff, cladding,
    concrete, the paints, kitchen_tile, bath_tile, wall_tile, wood_veneer,
    logo_wall, glass_partition. Openings: none, window, door, glass_door,
    arch, lift. Another kit can pass its own `faces` (style: material) and
    `solid` (its outside walls' styles)."""
    front, back = style if isinstance(style, tuple) else (style, style)
    faces = FACES if faces is None else faces
    solid = SOLID_OUTER if solid is None else solid
    m = Mesh()
    ff, fb = faces[front], faces[back]
    leaf = None
    if "curtain" in (front, back):
        top = height - 0.55
        _run(m, -1.0, 1.0, top, height, "spandrel", "spandrel", "gunmetal")
        doorway = opening in ("door", "glass_door", "arch")
        for x in (-0.985, 0.985) if doorway else (-0.985, 0.0, 0.985):   # no mullion across a doorway
            m.merge(box(0.06, top, T, "gunmetal", center=(x, top / 2, -T / 2)))
        m.merge(box(2.0, 0.08, T, "gunmetal", center=(0.0, 0.04, -T / 2)))
        if opening in ("door", "glass_door", "arch"):
            hw = DOOR_W / 2
            _glass(m, -0.955, -hw, 0.08, top, -T / 2, "office_glass", "glass")
            _glass(m, hw, 0.955, 0.08, top, -T / 2, "office_glass", "glass")
            _glass(m, -hw, hw, DOOR_H + 0.08, top, -T / 2, "office_glass", "glass")
            m.merge(box(2 * hw + 0.12, 0.08, T, "gunmetal", center=(0.0, DOOR_H + 0.04, -T / 2)))
            for s in (-1, 1):
                m.merge(box(0.06, DOOR_H, T, "gunmetal", center=(s * (hw + 0.03), DOOR_H / 2, -T / 2)))
            if opening != "arch":
                leaf = _leaf("door_glass")
        elif opening == "none":
            _run(m, -1.0, 1.0, 0.08, top, "spandrel", "spandrel", "gunmetal")
        else:
            _glass(m, -0.955, -0.03, 0.08, top, -T / 2, "office_glass", "glass")
            _glass(m, 0.03, 0.955, 0.08, top, -T / 2, "office_glass", "glass")
        return m, leaf
    if "glass_partition" in (front, back):
        rail = min(height, 2.7)
        for x in (-0.985, 0.985):
            m.merge(box(0.05, rail, 0.1, "gunmetal", center=(x, rail / 2, -T / 2)))
        m.merge(box(2.0, 0.06, 0.1, "gunmetal", center=(0.0, rail - 0.03, -T / 2)))
        m.merge(box(2.0, 0.05, 0.1, "gunmetal", center=(0.0, 0.025, -T / 2)))
        if height > rail:
            _run(m, -1.0, 1.0, rail, height, "drywall")
        if opening in ("door", "glass_door", "arch"):
            hw = DOOR_W / 2
            _glass(m, -0.96, -hw, 0.05, rail - 0.06, -T / 2, glass, glass)
            _glass(m, hw, 0.96, 0.05, rail - 0.06, -T / 2, glass, glass)
            if rail - 0.06 > DOOR_H:
                _glass(m, -hw, hw, DOOR_H, rail - 0.06, -T / 2, glass, glass)
            for s in (-1, 1):
                m.merge(box(0.05, DOOR_H, 0.1, "gunmetal", center=(s * hw, DOOR_H / 2, -T / 2)))
            if opening != "arch":
                leaf = _leaf("door_glass")
        else:
            _glass(m, -0.96, 0.96, 0.05, rail - 0.06, -T / 2, glass, glass)
            m.merge(box(1.9, 0.04, 0.01, "white_paint", center=(0.0, 1.2, -T / 2 + 0.006)))  # a manifestation band
            m.merge(box(1.9, 0.04, 0.01, "white_paint", center=(0.0, 1.2, -T / 2 - 0.006)))
        return m, leaf
    outer = front in solid
    if opening == "window" and height >= WIN_TOP + 0.2:
        hw, b, t = WIN_W / 2, WIN_SILL, min(WIN_TOP, height - 0.3)
    elif opening in ("door", "glass_door", "arch", "lift"):
        hw, b, t = DOOR_W / 2, 0.0, min(DOOR_H, height)
    else:
        hw = None
    if hw is None:
        spans = [(-1.0, 1.0, 0.0, height)]
    else:
        spans = [(-1.0, -hw, 0.0, height), (hw, 1.0, 0.0, height), (-hw, hw, 0.0, b), (-hw, hw, t, height)]
    for x0, x1, y0, y1 in spans:
        _run(m, x0, x1, y0, y1, ff, fb, "concrete" if outer else "drywall")
    if not outer:  # skirting on both faces
        for z, mat in ((0.012, ff), (-T - 0.012, fb)):
            if mat in ("kitchen_tile", "bath_tile", "wall_tile", "concrete"):
                continue
            for x0, x1 in ([(-1.0, -hw), (hw, 1.0)] if hw is not None and b == 0.0 else [(-1.0, 1.0)]):
                m.merge(box(x1 - x0, 0.09, 0.025, "white_paint", center=((x0 + x1) / 2, 0.045, z)))
    if hw is None:
        return m, None
    trim = "gunmetal" if outer else "steel" if opening == "lift" else "white_paint"
    for s in (-1, 1):
        # 6 mm proud of the reveals, so the trim's faces never lie in the wall's
        m.merge(box(0.06, t - b, T + 0.04, trim, center=(s * (hw + 0.024), (b + t) / 2, -T / 2)))
    m.merge(box(2 * hw + 0.12, 0.06, T + 0.04, trim, center=(0.0, t + 0.024, -T / 2)))
    if opening == "window":
        m.merge(box(2 * hw + 0.16, 0.05, T + 0.12, "stone" if outer else "white_paint",
                    center=(0.0, b - 0.025, -T / 2 + 0.04)))
        _glass(m, -hw, hw, b, t, -T / 2, glass, glass)
        m.merge(box(0.04, t - b, 0.06, trim, center=(0.0, (b + t) / 2, -T / 2)))
    elif opening == "door":
        leaf = _leaf("door_flush")
    elif opening == "glass_door":
        leaf = _leaf("door_glass")
    elif opening == "lift":
        z = -T / 2
        leaf = ((box(hw, DOOR_H - 0.02, 0.04, "lift_door", center=(-hw / 2, DOOR_H / 2, z)), -1.0),
                (box(hw, DOOR_H - 0.02, 0.04, "lift_door", center=(hw / 2, DOOR_H / 2, z)), 1.0))
        for zz in (0.02, -T - 0.02):
            m.merge(box(0.14, 0.3, 0.04, "lift_panel", center=(hw + 0.2, 1.2, zz)))
            m.merge(box(0.36, 0.14, 0.03, "floor_sign", center=(0.0, DOOR_H + 0.2, zz)))
    return m, leaf


# --------------------------------------------------------------------------- furniture

def _legs(m, w, d, h, mat="metal", t=0.05, inset=0.04):
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.merge(box(t, h, t, mat, center=(sx * (w / 2 - inset), h / 2, sz * (d / 2 - inset))))


def _screen(m, x, z, turn=0.0):
    """A monitor on a stand, its screen toward +z (turned `turn`)."""
    s = Mesh()
    s.merge(box(0.56, 0.34, 0.03, {"front": "monitor", "default": "gunmetal"}, center=(0.0, 0.98, 0.0)))
    s.merge(box(0.04, 0.2, 0.04, "gunmetal", center=(0.0, 0.84, -0.04)))
    s.merge(box(0.22, 0.02, 0.16, "gunmetal", center=(0.0, 0.751, -0.02)))
    s.merge(box(0.44, 0.02, 0.14, "plastic_grey", center=(0.0, 0.751, 0.2)))  # the keyboard
    m.merge(s.transformed(compose(translate(x, 0.0, z), rot_y(turn))))


def carcass(w, h, d, mat, at=(0.0, 0.0, 0.0), t=0.02, inside=None):
    """A cupboard with nothing in it and no front: at: the middle of its floor at the back; open toward +z."""
    x, y, z = at
    m, m2 = Mesh(), inside or mat
    m.merge(box(w, h, t, mat, center=(x, y + h / 2, z + t / 2)))
    for s in (-1, 1):
        m.merge(box(t, h, d - t, mat, center=(x + s * (w - t) / 2, y + h / 2, z + (d + t) / 2)))
    for k in (t / 2, h - t / 2):
        m.merge(box(w - 2 * t, t, d - t, m2 if k < h / 2 else mat, center=(x, y + k, z + (d + t) / 2)))
    return m


def drawer(model, name, w, h, d, at, mat, handle="chrome", out=0.72, turn=0.0, inside="gunmetal"):
    """A drawer of a model's body that slides out toward +z (turn: 0, or pi for toward -z): an open tray behind a
    front. at: the middle of the front's foot, shut."""
    t, m = 0.012, Mesh()
    m.merge(box(w, h, 0.02, mat, center=(0.0, h / 2, 0.0)))
    m.merge(box(min(0.14, w * 0.4), 0.02, 0.03, handle, center=(0.0, h * 0.62, 0.024)))
    long, tall = d - 0.04, h * 0.7
    m.merge(box(w - 0.05, t, long, inside, center=(0.0, 0.02, -long / 2 - 0.01)))
    for s in (-1, 1):
        m.merge(box(t, tall, long, inside, center=(s * (w - 0.05) / 2, 0.02 + tall / 2, -long / 2 - 0.01)))
    m.merge(box(w - 0.05, tall, t, inside, center=(0.0, 0.02 + tall / 2, -long - 0.01)))
    model.add(name, m, at, rot=(0.0, turn, 0.0), parent="body")
    H.joint(model, name, "z", 0.0, d * out * (-1 if turn else 1), kind="slide")


def _pedestal(model, x, z, turn=0.0):
    """The drawers under a desk."""
    s = -1 if turn else 1
    for k, (y, h) in enumerate(((0.33, 0.25), (0.05, 0.27))):
        drawer(model, f"drawer_{'b' if turn else 'a'}{k}", 0.36, h, 0.5, (s * x, y, z + s * 0.545), "plastic_grey",
               turn=turn)


def desk(drawers=True):
    """A desk with a monitor and a keyboard; you sit on its +z side."""
    m = Mesh()
    m.merge(box(1.6, 0.04, 0.8, {"top": "white_paint", "default": "steel"}, center=(0.0, 0.72, 0.0)))
    for x in (-0.76, 0.76):
        m.merge(box(0.05, 0.7, 0.7, "steel", center=(x, 0.35, 0.0)))
    m.merge(carcass(0.4, 0.6, 0.55, "plastic_grey", (0.5, 0.0, -0.325)))  # a pedestal
    _screen(m, -0.1, -0.15)
    out = _one("desk", m)
    if drawers:
        _pedestal(out, 0.5, -0.325)
    return out


def office_chair():
    """A swivel chair facing +z."""
    m = Mesh()
    m.merge(box(0.5, 0.08, 0.48, "fabric_grey", center=(0.0, 0.48, 0.0)))
    m.merge(box(0.46, 0.55, 0.06, "fabric_grey", center=(0.0, 0.8, -0.24)))
    m.merge(cylinder(0.03, 0.03, 0.4, "chrome", 6, "y", (0.0, 0.24, 0.0)))
    for k in range(5):
        a = k * 2 * math.pi / 5
        m.merge(box(0.05, 0.04, 0.3, "gunmetal").transformed(
            compose(translate(math.sin(a) * 0.15, 0.04, math.cos(a) * 0.15), rot_y(a))))
    for x in (-0.27, 0.27):
        m.merge(box(0.04, 0.2, 0.3, "gunmetal", center=(x, 0.62, 0.0)))
    return _one("office_chair", m)


def desk_pod():
    """Two desks back to back behind a screen, a chair at each (sitters at +z and -z)."""
    m = Mesh()
    d = desk(False).parts["body"].mesh
    c = office_chair().parts["body"].mesh
    for turn, z in ((0.0, 0.42), (math.pi, -0.42)):
        mat = compose(translate(0.0, 0.0, z), rot_y(turn))
        m.merge(d.transformed(mat))
        m.merge(c.transformed(compose(mat, translate(-0.1, 0.0, 0.75), rot_y(math.pi))))
    m.merge(box(1.6, 0.4, 0.04, "fabric_blue", center=(0.0, 0.94, 0.0)))
    out = _one("desk_pod", m)
    _pedestal(out, 0.5, 0.42 - 0.325)
    _pedestal(out, 0.5, -0.42 + 0.325, math.pi)
    return out


def chair():
    """A chair facing +z: a moulded seat on steel legs."""
    m = Mesh()
    m.merge(box(0.44, 0.05, 0.44, "plastic_grey", center=(0.0, 0.46, 0.0)))
    m.merge(box(0.42, 0.4, 0.04, "plastic_grey", center=(0.0, 0.7, -0.21), top=(1.0, 1.0)))
    _legs(m, 0.4, 0.4, 0.44, "chrome", 0.03)
    return _one("chair", m)


def meeting_table():
    m = Mesh()
    m.merge(box(2.4, 0.05, 1.1, {"top": "wood_veneer", "default": "gunmetal"}, center=(0.0, 0.73, 0.0)))
    for x in (-0.8, 0.8):
        m.merge(box(0.1, 0.7, 0.6, "gunmetal", center=(x, 0.35, 0.0)))
    m.merge(box(0.3, 0.02, 0.15, "gunmetal", center=(0.0, 0.765, 0.0)))  # a cable port
    return _one("meeting_table", m)


def filing_cabinet():
    m = Mesh()
    m.merge(carcass(0.46, 1.32, 0.6, "plastic_grey"))
    out = _one("filing_cabinet", m)
    for k in range(4):
        drawer(out, f"drawer_{k}", 0.42, 0.305, 0.56, (0.0, 0.03 + 0.317 * k, 0.6), "plastic_grey")
    return out


def bookshelf():
    """Shelves of books against a wall (back on z = 0)."""
    m = Mesh()
    w, h, d = 0.9, 1.9, 0.34
    m.merge(box(w, 0.03, d, "wood_veneer", center=(0.0, h - 0.015, d / 2)))
    for x in (-w / 2 + 0.015, w / 2 - 0.015):
        m.merge(box(0.03, h, d, "wood_veneer", center=(x, h / 2, d / 2)))
    m.merge(box(w, h, 0.02, "wood_veneer", center=(0.0, h / 2, 0.01)))
    books = ["book_red", "book_blue", "book_brown"]
    for k in range(5):
        y = 0.05 + k * 0.37
        m.merge(box(w - 0.06, 0.03, d - 0.02, "wood_veneer", center=(0.0, y, d / 2)))
        x = -w / 2 + 0.05
        i = k
        while x < w / 2 - 0.1:
            bw = 0.05 + 0.03 * ((i * 7) % 3)
            bh = 0.22 + 0.04 * ((i * 5) % 3)
            if (i * 3 + k) % 9 != 0:
                m.merge(box(bw, bh, d - 0.08, {"front": "pages", "default": books[i % 3]},
                            center=(x + bw / 2, y + 0.015 + bh / 2, d / 2)))
            x += bw + 0.005
            i += 1
    return _one("bookshelf", m)


def plant():
    """A potted plant."""
    m = Mesh()
    m.merge(cylinder(0.2, 0.16, 0.4, "terracotta", 10, "y", (0.0, 0.2, 0.0)))
    m.merge(cylinder(0.18, 0.18, 0.02, "mulch", 10, "y", (0.0, 0.39, 0.0)))
    for k, (x, y, z, r) in enumerate([(0.0, 0.85, 0.0, 0.3), (0.12, 1.05, 0.08, 0.22), (-0.1, 1.1, -0.06, 0.2),
                                      (0.05, 0.65, -0.1, 0.22)]):
        m.merge(sphere(r, "leaves", 4, 6, (x, y, z), stretch=(1.0, 1.2, 1.0)))
    m.merge(cylinder(0.02, 0.02, 0.5, "bark", 4, "y", (0.0, 0.6, 0.0)))
    return _one("plant", m)


def whiteboard():
    """A whiteboard on the wall (back on z = 0)."""
    m = box(1.8, 1.0, 0.03, {"front": "whiteboard", "default": "steel"}, center=(0.0, 1.45, 0.015))
    m.merge(box(1.6, 0.03, 0.08, "steel", center=(0.0, 0.94, 0.05)))
    return _one("whiteboard", m)


def corkboard():
    return _one("corkboard", box(1.2, 0.8, 0.03, {"front": "corkboard", "default": "wood_light"},
                                 center=(0.0, 1.5, 0.015)))


def wall_tv():
    """A large screen on the wall (back on z = 0), a low unit under it."""
    m = box(1.5, 0.86, 0.05, {"front": "tv_screen", "default": "gunmetal"}, center=(0.0, 1.45, 0.06))
    return _one("wall_tv", m)


def art():
    return _one("art", box(1.0, 0.7, 0.03, {"front": "artwork", "default": "gunmetal"}, center=(0.0, 1.6, 0.015)))


def print_art():
    return _one("print_art", box(0.8, 0.8, 0.03, {"front": "artwork_2", "default": "wood_light"},
                                 center=(0.0, 1.55, 0.015)))


def copier():
    m = Mesh()
    m.merge(box(0.7, 0.9, 0.6, "plastic_grey", center=(0.0, 0.45, 0.3)))
    m.merge(box(0.7, 0.14, 0.55, "white_paint", center=(0.0, 0.97, 0.28)))
    m.merge(box(0.2, 0.02, 0.12, "screen", center=(0.2, 1.05, 0.5)))
    m.merge(box(0.5, 0.03, 0.3, "white_paint", center=(-0.1, 0.7, 0.68)))
    return _one("copier", m)


def water_cooler():
    m = Mesh()
    m.merge(box(0.32, 1.0, 0.32, "white_paint", center=(0.0, 0.5, 0.2)))
    m.merge(cylinder(0.14, 0.14, 0.4, "water", 10, "y", (0.0, 1.22, 0.2)))
    m.merge(box(0.08, 0.06, 0.04, "plastic_blue", center=(0.0, 0.8, 0.38)))
    return _one("water_cooler", m)


def vending():
    m = Mesh()
    m.merge(box(0.9, 1.85, 0.8, {"front": "vending", "default": "gunmetal"}, center=(0.0, 0.925, 0.4)))
    return _one("vending", m)


def sofa(seats=3, fabric="fabric_grey"):
    """A sofa facing +z."""
    w = 0.7 * seats + 0.3
    m = Mesh()
    m.merge(box(w, 0.42, 0.85, fabric, center=(0.0, 0.25, 0.0)))
    m.merge(box(w, 0.45, 0.2, fabric, center=(0.0, 0.62, -0.33)))
    for x in (-w / 2 + 0.1, w / 2 - 0.1):
        m.merge(box(0.2, 0.25, 0.85, fabric, center=(x, 0.55, 0.0)))
    for k in range(seats):
        x = -w / 2 + 0.15 + 0.7 * (k + 0.5)
        m.merge(box(0.66, 0.1, 0.6, fabric, center=(x, 0.5, 0.08)))
    _legs(m, w - 0.1, 0.75, 0.04, "dark_wood", 0.05)
    return _one(f"sofa_{seats}", m)


def armchair(fabric="fabric_mustard"):
    m = Mesh()
    m.merge(box(0.8, 0.42, 0.8, fabric, center=(0.0, 0.25, 0.0)))
    m.merge(box(0.8, 0.45, 0.18, fabric, center=(0.0, 0.62, -0.31)))
    for x in (-0.32, 0.32):
        m.merge(box(0.16, 0.22, 0.8, fabric, center=(x, 0.55, 0.0)))
    _legs(m, 0.7, 0.7, 0.04, "dark_wood", 0.05)
    return _one("armchair", m)


def coffee_table():
    m = Mesh()
    m.merge(box(1.1, 0.04, 0.6, "wood_veneer", center=(0.0, 0.4, 0.0)))
    m.merge(box(1.0, 0.02, 0.5, "wood_veneer", center=(0.0, 0.12, 0.0)))
    _legs(m, 1.06, 0.56, 0.42, "gunmetal", 0.03)
    m.merge(box(0.25, 0.04, 0.18, "book_red", center=(0.2, 0.44, 0.05)))
    return _one("coffee_table", m)


def tv_unit():
    """A low unit against the wall (back on z = 0) with a TV on it."""
    m = Mesh()
    m.merge(box(1.6, 0.45, 0.42, "wood_veneer", center=(0.0, 0.225, 0.21)))
    m.merge(box(1.2, 0.7, 0.05, {"front": "tv_screen", "default": "gunmetal"}, center=(0.0, 0.85, 0.15)))
    m.merge(box(0.3, 0.02, 0.18, "gunmetal", center=(0.0, 0.46, 0.17)))
    return _one("tv_unit", m)


def rug():
    return _one("rug", box(2.0, 0.015, 1.4, "rug", center=(0.0, 0.008, 0.0)))


def floor_lamp():
    m = Mesh()
    m.merge(cylinder(0.15, 0.15, 0.03, "gunmetal", 10, "y", (0.0, 0.015, 0.0)))
    m.merge(cylinder(0.015, 0.015, 1.5, "gunmetal", 4, "y", (0.0, 0.77, 0.0)))
    m.merge(cylinder(0.12, 0.2, 0.25, "linen", 10, "y", (0.0, 1.6, 0.0)))
    return _one("floor_lamp", m)


def dining_table():
    m = Mesh()
    m.merge(box(1.4, 0.04, 0.85, "wood_light", center=(0.0, 0.74, 0.0)))
    _legs(m, 1.36, 0.8, 0.72, "wood_light", 0.05)
    return _one("dining_table", m)


def dining_chair():
    m = Mesh()
    m.merge(box(0.42, 0.04, 0.42, "wood_light", center=(0.0, 0.46, 0.0)))
    m.merge(box(0.4, 0.36, 0.03, "wood_light", center=(0.0, 0.7, -0.2)))
    _legs(m, 0.38, 0.38, 0.44, "wood_light", 0.035)
    return _one("dining_chair", m)


def cafe_table():
    m = Mesh()
    m.merge(cylinder(0.35, 0.35, 0.03, "marble", 12, "y", (0.0, 0.74, 0.0)))
    m.merge(cylinder(0.03, 0.03, 0.72, "gunmetal", 6, "y", (0.0, 0.37, 0.0)))
    m.merge(cylinder(0.22, 0.22, 0.02, "gunmetal", 10, "y", (0.0, 0.01, 0.0)))
    return _one("cafe_table", m)


def bed(width=1.6, duvet="duvet"):
    """A bed with its head against the wall (z = 0), its foot toward +z."""
    m = Mesh()
    ln = 2.05
    m.merge(box(width + 0.1, 0.3, ln, "wood_veneer", center=(0.0, 0.2, ln / 2)))
    m.merge(box(width, 0.2, ln - 0.1, "linen", center=(0.0, 0.45, ln / 2 + 0.03)))
    m.merge(box(width + 0.02, 0.08, ln * 0.62, duvet, center=(0.0, 0.58, ln * 0.62)))
    for k in range(2 if width > 1.2 else 1):
        x = 0.0 if width <= 1.2 else (k - 0.5) * width * 0.5
        m.merge(box(width * (0.42 if width > 1.2 else 0.7), 0.12, 0.38, "linen", center=(x, 0.61, 0.3)))
    m.merge(box(width + 0.1, 1.0, 0.06, "fabric_grey", center=(0.0, 0.5, 0.03)))
    return _one("bed_double" if width > 1.2 else "bed_single", m)


def nightstand():
    m = Mesh()
    m.merge(carcass(0.45, 0.5, 0.4, "wood_veneer"))
    m.merge(cylinder(0.08, 0.1, 0.2, "linen", 8, "y", (0.0, 0.7, 0.2)))
    m.merge(cylinder(0.02, 0.02, 0.1, "gunmetal", 4, "y", (0.0, 0.55, 0.2)))
    out = _one("nightstand", m)
    for k in range(2):
        drawer(out, f"drawer_{k}", 0.40, 0.22, 0.36, (0.0, 0.03 + 0.23 * k, 0.4), "wood_veneer", inside="linen")
    return out


def wardrobe():
    """A tall wardrobe against the wall (back on z = 0)."""
    m = Mesh()
    m.merge(carcass(1.2, 2.1, 0.58, "wood_veneer"))
    m.merge(box(1.14, 0.03, 0.5, "wood_veneer", center=(0.0, 1.75, 0.29)))
    m.merge(cylinder(0.015, 0.015, 1.14, "chrome", 6, "x", (0.0, 1.62, 0.3)))
    for k, mat in enumerate(("linen", "fabric_blue", "fabric_grey", "fabric_blue")):  # what hangs in it
        m.merge(box(0.05, 0.9, 0.42, mat, center=(-0.35 + 0.2 * k, 1.12, 0.29), top=(0.6, 0.7)))
    out = _one("wardrobe", m)
    for s, name in ((-1, "door_l"), (1, "door_r")):
        leaf = box(0.585, 2.03, 0.02, "wood_veneer", center=(-s * 0.2925, 1.015, 0.01))
        leaf.merge(box(0.02, 0.4, 0.03, "chrome", center=(-s * 0.53, 1.06, 0.035)))
        out.add(name, leaf, (s * 0.59, 0.035, 0.58), parent="body")
        H.joint(out, name, "y", 0.0, s * 1.7)
    return out


def kitchen_run(length=2.4):
    """Base units with a worktop, a sink and a hob, wall units and a tiled
    splashback, against the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(length, 0.86, 0.58, "white_paint", center=(0.0, 0.43, 0.3)))
    m.merge(box(length, 0.1, 0.58, "rubber", center=(0.0, 0.05, 0.28)))
    m.merge(box(length + 0.02, 0.04, 0.62, "countertop", center=(0.0, 0.88, 0.31)))
    for k in range(int(length / 0.6)):
        x = -length / 2 + 0.3 + 0.6 * k
        m.merge(box(0.58, 0.7, 0.01, "white_paint", center=(x, 0.47, 0.6)))
        m.merge(box(0.2, 0.02, 0.03, "chrome", center=(x, 0.76, 0.62)))
    m.merge(box(0.5, 0.02, 0.4, "steel", center=(-length / 2 + 0.55, 0.905, 0.3)))   # the sink
    m.merge(cylinder(0.015, 0.015, 0.25, "chrome", 4, "y", (-length / 2 + 0.55, 1.02, 0.1)))
    m.merge(box(0.55, 0.01, 0.5, "gunmetal", center=(length / 2 - 0.5, 0.905, 0.3)))  # the hob
    m.merge(box(length, 0.6, 0.02, "kitchen_tile", center=(0.0, 1.2, 0.01)))
    m.merge(box(length, 0.7, 0.34, "white_paint", center=(0.0, 1.85, 0.17)))
    m.merge(box(0.6, 0.12, 0.3, "steel", center=(length / 2 - 0.5, 1.45, 0.16)))     # an extractor
    return _one("kitchen_run", m)


def fridge():
    m = Mesh()
    m.merge(box(0.7, 1.85, 0.66, "appliance", center=(0.0, 0.925, 0.33)))
    m.merge(box(0.68, 0.01, 0.01, "steel", center=(0.0, 1.2, 0.665)))
    m.merge(box(0.03, 0.4, 0.04, "steel", center=(-0.28, 1.45, 0.68)))
    return _one("fridge", m)


def washing_machine():
    m = Mesh()
    m.merge(box(0.6, 0.85, 0.6, "appliance", center=(0.0, 0.425, 0.3)))
    m.merge(cylinder(0.2, 0.2, 0.03, "glass", 12, "z", (0.0, 0.42, 0.61)))
    return _one("washing_machine", m)


def toilet():
    """A toilet against the wall (back on z = 0), facing +z."""
    m = Mesh()
    m.merge(box(0.38, 0.4, 0.18, "porcelain", center=(0.0, 0.62, 0.09)))
    m.merge(cylinder(0.16, 0.2, 0.4, "porcelain", 10, "y", (0.0, 0.2, 0.42)))
    m.merge(cylinder(0.2, 0.2, 0.04, "white_paint", 10, "y", (0.0, 0.42, 0.42)))
    return _one("toilet", m)


def basin():
    """A basin on a vanity unit, a mirror over it (back on z = 0)."""
    m = Mesh()
    m.merge(box(0.8, 0.5, 0.46, "wood_veneer", center=(0.0, 0.55, 0.23)))
    m.merge(box(0.82, 0.04, 0.48, "porcelain", center=(0.0, 0.82, 0.24)))
    m.merge(cylinder(0.015, 0.015, 0.2, "chrome", 4, "y", (0.0, 0.92, 0.06)))
    m.merge(box(0.7, 0.8, 0.02, "mirror", center=(0.0, 1.5, 0.01)))
    return _one("basin", m)


def bathtub():
    """A bath along the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(1.7, 0.55, 0.75, "porcelain", center=(0.0, 0.275, 0.375)))
    m.merge(box(1.55, 0.02, 0.6, "water", center=(0.0, 0.45, 0.375)))
    m.merge(cylinder(0.015, 0.015, 0.15, "chrome", 4, "y", (-0.7, 0.62, 0.06)))
    return _one("bathtub", m)


def shower():
    """A shower tray with a glass screen in a corner (back on z = 0)."""
    m = Mesh()
    m.merge(box(0.9, 0.08, 0.9, "porcelain", center=(0.0, 0.04, 0.45)))
    _glass(m, -0.45, 0.45, 0.08, 2.0, 0.9, "glass", "glass")
    m.merge(cylinder(0.08, 0.08, 0.02, "chrome", 8, "y", (0.0, 2.0, 0.2)))
    m.merge(cylinder(0.012, 0.012, 1.4, "chrome", 4, "y", (0.0, 1.3, 0.03)))
    return _one("shower", m)


def cubicle():
    """A toilet cubicle against the wall (back on z = 0): two side panels, a
    door, a toilet inside."""
    m = Mesh()
    for x in (-0.48, 0.48):
        m.merge(box(0.03, 1.9, 1.5, "plastic_blue", center=(x, 1.1, 0.75)))
    m.merge(box(0.93, 1.9, 0.03, "plastic_blue", center=(0.0, 1.1, 1.5)))
    m.merge(toilet().parts["body"].mesh.transformed(translate(0.0, 0.0, 0.0)))
    return _one("cubicle", m)


def towel_rail():
    m = Mesh()
    for y in (0.9, 1.1, 1.3):
        m.merge(box(0.6, 0.02, 0.02, "chrome", center=(0.0, y, 0.08)))
    m.merge(box(0.5, 0.5, 0.03, "linen", center=(0.0, 1.0, 0.1)))
    return _one("towel_rail", m)


def reception_desk():
    """A reception counter facing +z (the visitor's side), a screen behind it."""
    m = Mesh()
    m.merge(box(2.6, 1.1, 0.4, {"front": "wood_veneer", "default": "white_paint"}, center=(0.0, 0.55, 0.3)))
    m.merge(box(2.7, 0.04, 0.5, "marble", center=(0.0, 1.12, 0.3)))
    m.merge(box(2.6, 0.04, 0.6, "white_paint", center=(0.0, 0.74, -0.1)))
    for x in (-1.25, 1.25):
        m.merge(box(0.06, 0.74, 0.6, "white_paint", center=(x, 0.37, -0.1)))
    _screen(m, 0.5, -0.2, math.pi)
    m.merge(office_chair().parts["body"].mesh.transformed(compose(translate(0.4, 0.0, -0.75), rot_y(0.0))))
    return _one("reception_desk", m)


def logo_panel():
    """A feature wall panel with the company's name (back on z = 0)."""
    return _one("logo_panel", box(3.0, 2.2, 0.06, {"front": "logo_wall", "default": "gunmetal"},
                                  center=(0.0, 1.5, 0.03)))


def mailboxes():
    return _one("mailboxes", box(1.4, 1.4, 0.3, {"front": "mailbox", "default": "steel"},
                                 center=(0.0, 1.1, 0.15)))


def cafe_counter():
    """A counter with a coffee machine, a cake case and a menu board on the wall (back on z = 0)."""
    m = Mesh()
    m.merge(box(2.6, 1.0, 0.6, {"front": "wood_light", "default": "white_paint"}, center=(0.0, 0.5, 1.3)))
    m.merge(box(2.7, 0.04, 0.7, "countertop", center=(0.0, 1.02, 1.3)))
    m.merge(box(0.6, 0.5, 0.45, "steel", center=(-0.7, 1.29, 1.25)))
    m.merge(box(0.7, 0.35, 0.45, "glass", center=(0.6, 1.21, 1.3)))
    m.merge(box(2.4, 0.9, 0.04, "menu_board", center=(0.0, 2.0, 0.02)))
    m.merge(box(2.4, 0.86, 0.5, "white_paint", center=(0.0, 0.43, 0.25)))
    return _one("cafe_counter", m)


def shop_shelf():
    """Shelving with goods on it (back on z = 0)."""
    m = Mesh()
    w, h, d = 1.8, 1.8, 0.45
    m.merge(box(w, h, 0.03, "metal", center=(0.0, h / 2, 0.015)))
    for x in (-w / 2, w / 2):
        m.merge(box(0.04, h, d, "metal", center=(x, h / 2, d / 2)))
    goods = ["plastic_blue", "plastic_green", "paint_red", "paint_yellow", "crate", "white_paint"]
    for k in range(4):
        y = 0.1 + 0.45 * k
        m.merge(box(w, 0.03, d, "metal", center=(0.0, y, d / 2)))
        for i in range(6):
            mat = goods[(i * 3 + k * 5) % len(goods)]
            m.merge(box(0.24, 0.26, 0.3, mat, center=(-w / 2 + 0.17 + 0.29 * i, y + 0.145, d / 2)))
    return _one("shop_shelf", m)


def shop_counter():
    m = Mesh()
    m.merge(box(1.6, 0.95, 0.6, {"front": "shopfront", "default": "white_paint"}, center=(0.0, 0.475, 0.0)))
    m.merge(box(1.7, 0.04, 0.7, "countertop", center=(0.0, 0.97, 0.0)))
    m.merge(box(0.35, 0.25, 0.3, "gunmetal", center=(0.4, 1.12, -0.05)))
    m.merge(box(0.3, 0.2, 0.02, "screen", center=(0.4, 1.3, -0.12)))
    return _one("shop_counter", m)


def storage_rack():
    """Steel racking with boxes (back on z = 0)."""
    m = Mesh()
    w, h, d = 1.8, 2.0, 0.6
    for x in (-w / 2, w / 2):
        for z in (0.03, d - 0.03):
            m.merge(box(0.05, h, 0.05, "galvanised", center=(x, h / 2, z)))
    for k in range(4):
        y = 0.15 + 0.6 * k
        m.merge(box(w, 0.04, d, "galvanised", center=(0.0, y, d / 2)))
        for i in range(3):
            if (i + k) % 4 != 3:
                m.merge(box(0.5, 0.36, 0.45, "crate" if (i + k) % 2 else "canvas",
                            center=(-0.55 + 0.55 * i, y + 0.2, d / 2)))
    return _one("storage_rack", m)


def hvac():
    """A rooftop air-handling unit: a cabinet, louvres, fans on top."""
    m = Mesh()
    m.merge(box(2.2, 1.2, 1.2, {"front": "louvre", "back": "louvre", "default": "galvanised"},
                center=(0.0, 0.6, 0.0)))
    for x in (-0.55, 0.55):
        m.merge(cylinder(0.42, 0.42, 0.12, "grille", 12, "y", (x, 1.26, 0.0)))
    m.merge(box(0.3, 0.3, 1.6, "galvanised", center=(0.9, 0.3, -1.2)))
    return _one("hvac", m)


def roof_vent():
    m = Mesh()
    m.merge(cylinder(0.2, 0.2, 0.9, "galvanised", 8, "y", (0.0, 0.45, 0.0)))
    m.merge(cylinder(0.34, 0.1, 0.2, "galvanised", 8, "y", (0.0, 1.0, 0.0)))
    return _one("roof_vent", m)


def solar_rack():
    """Two solar panels on a tilted frame."""
    m = Mesh()
    for x in (-0.55, 0.55):
        panel = box(1.0, 0.04, 1.6, {"top": "solar", "default": "metal"})
        m.merge(panel.transformed(compose(translate(x, 0.75, 0.0), rot_x(0.45))))
    for x in (-1.0, 1.0):
        m.merge(box(0.05, 0.9, 0.05, "metal", center=(x, 0.45, -0.6)))
        m.merge(box(0.05, 0.4, 0.05, "metal", center=(x, 0.2, 0.6)))
    return _one("solar_rack", m)


FURNITURE = {f.__name__: f for f in (
    desk, desk_pod, office_chair, chair, meeting_table, filing_cabinet, bookshelf, plant, whiteboard, corkboard,
    wall_tv, art, print_art, copier, water_cooler, vending, sofa, armchair, coffee_table, tv_unit, rug,
    floor_lamp, dining_table, dining_chair, cafe_table, bed, nightstand, wardrobe, kitchen_run, fridge,
    washing_machine, toilet, basin, bathtub, shower, cubicle, towel_rail, reception_desk, logo_panel, mailboxes,
    cafe_counter, shop_shelf, shop_counter, storage_rack, hvac, roof_vent, solar_rack)}
_PIECES = dict(FURNITURE, bed_double=lambda: bed(1.6), bed_single=lambda: bed(0.9, "fabric_teal"),
               sofa_3=lambda: sofa(3), sofa_2=lambda: sofa(2, "fabric_blue"), lobby_sofa=lambda: sofa(3, "leather"))
del _PIECES["bed"], _PIECES["sofa"]
PIECES = sorted(_PIECES)


def piece(name):
    """A piece of furniture by name (see PIECES)."""
    return _PIECES[name]()


# --------------------------------------------------------------------------- rooms

def _use(p, *names):
    for n in names:
        if (n, 0) not in p.cache:
            p.register(n, _PIECES[n]())


def _spot(p, key, x, z, turn):
    p.spots.setdefault(key, []).append([round(x, 3), 0.0, round(z, 3), round(turn, 4)])


def _seat_at(p, got, forward=0.75, key="work"):
    """A spot where someone works at a piece placed with p.wall/p.free (in front of it)."""
    if got:
        (x, _, z), t = got
        _spot(p, key, x + math.sin(t) * forward, z + math.cos(t) * forward, t + math.pi)


def _first(p, name, tries):
    """Against the first wall (side, along) of `tries` it fits."""
    for side, at in tries:
        got = p.wall(name, side, at)
        if got:
            return got
    return None


def _walls_by_length(w, d):
    return ["n", "w", "e"] if w >= d else ["w", "e", "n"]


def _f_open_office(p, w, d, rng):
    _use(p, "desk_pod", "filing_cabinet", "plant", "copier", "water_cooler", "whiteboard", "bookshelf")
    # rows of pods across the room, clear of the band inside the doors (+z) and a walk by the far wall
    along_x = w >= d
    turn = 0.0 if along_x else math.pi / 2
    if along_x:
        cols = max(1, int((w - 1.4) // 3.0))
        xs = [-w / 2 + (w - (cols - 1) * 3.0) / 2 + 3.0 * i for i in range(cols)]
        zs = []
        z = -d / 2 + 2.4
        while z <= d / 2 - 3.2:
            zs.append(z)
            z += 3.8
    else:
        rows = max(1, int((d - 3.4) // 3.0))
        zs = [-d / 2 + 1.6 + 3.0 * j for j in range(rows)]
        cols = max(1, int((w - 1.0) // 3.8))
        xs = [-w / 2 + (w - (cols - 1) * 3.8) / 2 + 3.8 * i for i in range(cols)]
    for x in xs:
        for z in zs:
            if p.put("desk_pod", (x, 0.0, z), turn):
                for s in (-1, 1):  # the two sitters
                    sx, sz = (x - 0.1, z + s * 1.17) if along_x else (x + s * 1.17, z + 0.1)
                    _spot(p, "work", sx, sz, math.atan2(x - sx, z - sz))
    walls = _walls_by_length(w, d)
    for k, s in enumerate(walls):
        p.wall("filing_cabinet", s, rng.uniform(-1.5, 1.5), k=k)
    p.wall("copier", walls[-1], 0.0)
    p.wall("water_cooler", walls[0], (w if walls[0] in "ns" else d) / 2 - 0.8)
    p.wall("whiteboard", walls[0], 0.0)
    for k, (x, z) in enumerate([(-w / 2 + 0.5, -d / 2 + 0.5), (w / 2 - 0.5, -d / 2 + 0.5)]):
        p.put("plant", (x, 0.0, z), 0.0, k=k)


def _f_meeting(p, w, d, rng):
    _use(p, "meeting_table", "chair", "whiteboard", "wall_tv", "plant")
    turn = 0.0 if w >= d else math.pi / 2
    p.group("meeting_table", "chair", (0.0, 0.0), turn)
    p.wall("wall_tv", "n" if w >= d else "w", 0.0)
    p.wall("whiteboard", "e" if w >= d else "n", 0.0)
    p.free("plant", (w / 2 - 0.5, -d / 2 + 0.5))


def _f_private_office(p, w, d, rng):
    _use(p, "desk", "office_chair", "chair", "bookshelf", "filing_cabinet", "plant", "print_art")
    got = p.wall("desk", "n", 0.0, off=0.0) if w >= d else p.wall("desk", "w", 0.0)
    if got:
        (x, _, z), t = got
        fx, fz = math.sin(t), math.cos(t)
        p.put("office_chair", (x - 0.1 * math.cos(t) + fx * 0.75, 0.0, z + fz * 0.75), t + math.pi)
        _seat_at(p, got, 0.75)
        p.put("chair", (x + fx * 1.7, 0.0, z + fz * 1.7), t + math.pi, k=1)
    p.wall("bookshelf", "e", 0.0)
    p.wall("filing_cabinet", "w" if w >= d else "n", 0.6)
    p.free("plant", (w / 2 - 0.5, d / 2 - 0.8))
    p.wall("print_art", "s", 0.0)


def _f_break_room(p, w, d, rng):
    _use(p, "kitchen_run", "fridge", "cafe_table", "chair", "vending", "sofa_2", "corkboard")
    got = p.wall("kitchen_run", "n", 0.0)
    if got:
        _seat_at(p, got, 0.8)
    p.wall("fridge", "n", w / 2 - 0.5)
    p.wall("vending", "w" if w >= d else "e", 0.0)
    p.group("cafe_table", "chair", (0.0, 0.4))
    if w * d > 18:
        p.group("cafe_table", "chair", (w / 4, 0.6), k=1)
    p.wall("sofa_2", "e" if w >= d else "w", 0.0)
    p.wall("corkboard", "s", 0.0)


def _f_toilets(p, w, d, rng):
    _use(p, "cubicle", "basin")
    n = 0
    for t in [(-w / 2 + 0.55 + 1.0 * k) for k in range(int((w - 0.2) // 1.0))]:
        if p.wall("cubicle", "n", t, k=n):
            n += 1
    side = "e" if w <= d else "s"
    for k in range(2):
        p.wall("basin", side if side != "s" else "w", (-0.5 + k) * 1.0, k=k)


def _f_lobby(p, w, d, rng):
    """A reception desk (or mailboxes, in flats) facing the doors, seats and plants."""
    _use(p, "reception_desk", "lobby_sofa", "coffee_table", "plant", "logo_panel", "mailboxes", "armchair")
    if w >= 6:
        got = p.free("reception_desk", (0.0, -d / 2 + 1.6), 0.0)
        if got:
            (x, _, z), _ = got
            p.spots["keeper"] = [round(x + 0.4, 3), 0.0, round(z - 0.75, 3), 0.0]
        p.wall("logo_panel", "n", 0.0)
    else:
        p.wall("mailboxes", "e" if rng.random() < 0.5 else "w", 0.0)
    got = p.wall("lobby_sofa", "w", 0.0)
    if got:
        p.spots["seats"].append([round(got[0][0] + 0.3, 3), 0.0, round(got[0][2], 3), round(got[1], 4)])
    p.free("coffee_table", (-w / 2 + 1.8, 0.0), math.pi / 2)
    for k, (x, z) in enumerate([(w / 2 - 0.5, d / 2 - 0.6), (-w / 2 + 0.5, d / 2 - 0.6)]):
        p.put("plant", (x, 0.0, z), 0.0, k=k)


def _f_cafe(p, w, d, rng):
    _use(p, "cafe_counter", "cafe_table", "chair", "plant", "art")
    got = p.wall("cafe_counter", "n", 0.0)
    if got:
        (x, _, z), t = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z + 0.6, 3), round(t, 4)]
    for k, (x, z) in enumerate([(-w / 4, d / 4), (w / 4, d / 4), (-w / 4, -0.2), (w / 4, -0.2)]):
        p.group("cafe_table", "chair", (x, z), k=k)
    p.wall("art", "w", 0.0)
    p.free("plant", (w / 2 - 0.5, d / 2 - 0.8))


def _f_shop(p, w, d, rng):
    _use(p, "shop_shelf", "shop_counter", "plant")
    for k, s in enumerate(["n", "w", "e", "n", "w", "e"]):
        p.wall("shop_shelf", s, (k // 3 - 0.5) * 2.0, k=k)
    got = p.free("shop_counter", (w / 4, d / 2 - 1.6), math.pi)
    if got:
        (x, _, z), t = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z - 0.6, 3), 0.0]


def _f_mail_room(p, w, d, rng):
    _use(p, "mailboxes", "storage_rack", "dining_table", "chair")
    for k, s in enumerate(["n", "w", "e"]):
        p.wall("mailboxes" if k == 0 else "storage_rack", s, 0.0, k=k)
    p.group("dining_table", "chair", (0.0, 0.3))


def _f_store(p, w, d, rng):
    _use(p, "storage_rack")
    for k, s in enumerate(["n", "w", "e", "n"]):
        p.wall("storage_rack", s, (k // 3) * 2.0 - 1.0, k=k)


def _living(p, w, d, rng, kitchen, studio):
    """A sofa facing a TV across a coffee table, an armchair, shelves; a
    kitchenette and a dining table when the flat has no kitchen; a bed in a
    studio. A deep room (the door at one end) has the TV at the far end and
    the kitchen by the door; a wide one has them at either side."""
    _use(p, "sofa_3", "sofa_2", "armchair", "coffee_table", "tv_unit", "bookshelf", "plant", "rug", "floor_lamp",
         "kitchen_run", "fridge", "dining_table", "dining_chair", "art", "bed_double", "nightstand")
    deep = d >= w
    across = w if deep else d   # the room's size across the way the sofa faces
    sofa_ = "sofa_3" if across >= 4.6 else "sofa_2"
    if studio:  # the bed first: it is the biggest thing
        got = p.wall("bed_double", "e", -d / 6 if deep else 0.0)
        if got:
            (x, _, z), t = got
            p.spots["beds"].append([round(x + math.sin(t) * 1.0, 3), 0.0, round(z + math.cos(t) * 1.0, 3),
                                    round(t, 4)])
            p.put("nightstand", (x + math.cos(t) * 1.15, 0.0, z - math.sin(t) * 1.15), t)
    tv = p.wall("tv_unit", "n" if deep else "w", -w / 6 if deep and studio else 0.0)
    if tv:
        (x, _, z), turn = tv
        fx, fz = math.sin(turn), math.cos(turn)
        sx, sz = fz, -fx  # to the side
        p.put("rug", (x + fx * 1.9, 0.0, z + fz * 1.9), turn, solid=False)
        p.put("coffee_table", (x + fx * 1.75, 0.0, z + fz * 1.75), turn + math.pi / 2)
        for name in (sofa_, "sofa_2"):
            if p.put(name, (x + fx * 2.9, 0.0, z + fz * 2.9), turn + math.pi):
                _spot(p, "seats", x + fx * 2.75, z + fz * 2.75, turn + math.pi)
                break
        for s in ((1, -1) if across >= 4.6 else ()):
            if p.put("armchair", (x + fx * 1.8 + sx * s * 1.45, 0.0, z + fz * 1.8 + sz * s * 1.45),
                     turn - s * math.pi / 2):
                break
    if kitchen:
        got = _first(p, "kitchen_run", [("w", d / 2 - 2.6), ("e", d / 2 - 2.6), ("w", 0.0)] if deep else
                     [("n", w / 4), ("n", -w / 4), ("e", 0.0)])
        if got:
            _seat_at(p, got, 0.8)
        p.wall("fridge", "w" if deep else "n", d / 2 - 1.0 if deep else w / 2 - 0.5)
        if not studio:
            p.group("dining_table", "dining_chair", (0.5, d / 2 - 3.2) if deep else (w / 4, 0.8))
    p.wall("bookshelf", "e" if not studio else "w", 0.0)
    p.free("plant", (w / 2 - 0.5, -d / 2 + 0.5))
    p.free("floor_lamp", (-w / 2 + 0.5, -d / 2 + 0.5))
    p.wall("art", "e", d / 4)


def _f_living(p, w, d, rng):
    _living(p, w, d, rng, False, False)


def _f_living_kitchen(p, w, d, rng):
    _living(p, w, d, rng, True, False)


def _f_studio(p, w, d, rng):
    _living(p, w, d, rng, True, True)


def _f_flat_kitchen(p, w, d, rng):
    _use(p, "kitchen_run", "fridge", "dining_table", "dining_chair")
    got = p.wall("kitchen_run", "n", 0.0)
    if got:
        _seat_at(p, got, 0.8)
    p.wall("fridge", "w", 0.0)
    p.group("dining_table", "dining_chair", (0.3, 0.6))


def _f_flat_bedroom(p, w, d, rng):
    _use(p, "bed_double", "bed_single", "nightstand", "wardrobe", "desk", "office_chair", "print_art")
    big = min(w, d) >= 3.5
    name = "bed_double" if big else "bed_single"
    side = "n" if w >= d else "w"
    got = p.wall(name, side, 0.0)
    if got:
        (x, _, z), t = got
        p.spots["beds"].append([round(x + math.sin(t) * 1.0, 3), 0.0, round(z + math.cos(t) * 1.0, 3), round(t, 4)])
        half = 1.15 if big else 0.75
        for k, s in enumerate((-1, 1)):
            p.put("nightstand", (x + math.cos(t) * s * half, 0.0, z - math.sin(t) * s * half), t, k=k)
    p.wall("wardrobe", "e" if side == "n" else "n", 0.0)
    if not big:
        got = p.wall("desk", "e" if side != "e" else "w", 0.0)
    p.wall("print_art", "s", 0.0)


def _f_bathroom(p, w, d, rng):
    _use(p, "bathtub", "shower", "toilet", "basin", "towel_rail")
    if max(w, d) >= 3.5:
        p.wall("bathtub", "n" if w >= d else "w", 0.0)
    else:
        p.wall("shower", "n", -w / 2 + 0.5)
    p.wall("toilet", "e", 0.0)
    p.wall("basin", "w", 0.0)
    p.wall("towel_rail", "s", w / 4, off=0.0)


def _f_flat_store(p, w, d, rng):
    _use(p, "washing_machine", "storage_rack")
    p.wall("washing_machine", "n", 0.0)


def _f_roof(p, w, d, rng):
    _use(p, "hvac", "roof_vent", "solar_rack")
    if w * d >= 20:
        p.free("hvac", (0.0, 0.0), 0.0 if w >= d else math.pi / 2)
    for k in range(int(w * d // 24)):
        p.free("solar_rack", (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)), math.pi, k=k)
    for k in range(2):
        p.free("roof_vent", (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)), 0.0, k=k)


FILLS = {"open_office": _f_open_office, "meeting": _f_meeting, "private_office": _f_private_office,
         "break_room": _f_break_room, "toilets": _f_toilets, "lobby": _f_lobby, "cafe": _f_cafe, "shop": _f_shop,
         "mail_room": _f_mail_room, "store": _f_store, "living": _f_living, "living_kitchen": _f_living_kitchen,
         "studio": _f_studio, "flat_kitchen": _f_flat_kitchen,
         "flat_bedroom": _f_flat_bedroom, "bathroom": _f_bathroom, "flat_store": _f_flat_store, "roof": _f_roof}


# --------------------------------------------------------------------------- styles

BASE = {
    "layout": LAYOUT, "inner": "drywall", "ceiling": "plaster", "glass": "glass", "wall_fn": modern_wall,
    "faces": FACES, "fills": FILLS, "frame": "drywall", "foundation": "concrete", "slab_edge": "concrete",
    "rail": "steel", "rail_top": "steel", "tread": "concrete", "parapet": "plain", "battlement": "concrete",
    "coping": "metal", "roof_slab": "roof_tar", "open_posts": False, "two_faced": True, "post": "concrete",
    "lamp": "light_panel", "below": "concrete",
}
SERVICE = {"stairwell": "concrete", "stair_head": "concrete", "lift": "concrete", "plant": "concrete",
           "store": "concrete", "roof": "concrete"}


def style_for(kind, seed=0):
    """The walkable builder's style for a building of this kind: its walls
    outside (the same all the way up), paint, floors, ceilings and lights."""
    rng = H.rng_for("modern-style", kind, seed)
    office = FP.PROGRAMS[kind]["units"] == "office"
    st = dict(BASE)
    if office:
        outer = "curtain"
        ground = "curtain"
        st.update(
            inner_by=dict(SERVICE, toilets="bath_tile", break_room=rng.pick(["paint_sage", "paint_accent"]),
                          meeting="glass_partition", lobby="paint_slate", cafe="paint_accent", mail_room="drywall"),
            floor={"default": "carpet_tile", "corridor": "carpet_grey", "lobby": rng.pick(["terrazzo", "tile_dark"]),
                   "toilets": "floor_tile", "break_room": "lino", "cafe": "parquet", "shop": "floor_tile",
                   "store": "concrete", "stairwell": "concrete", "stair_head": "concrete", "lift": "concrete",
                   "plant": "concrete", "roof": "paving", "mail_room": "lino"},
            ceiling_mat="ceiling_tile",
            ceiling_by={"stairwell": "concrete", "stair_head": "concrete", "plant": "concrete", "store": "concrete",
                        "lobby": "plaster", "cafe": "plaster"},
            light="panels", light_by={"stairwell": None, "stair_head": None, "store": None, "plant": None,
                                      "cafe": "pendant"})
    else:
        outer = rng.pick(SOLID_OUTER)
        ground = rng.pick([outer, "render", "brick"]) if kind != "mixed_use" else "curtain"
        paint = rng.pick(["drywall", "paint_cream", "paint_sage"])
        st.update(
            inner=paint,
            inner_by=dict(SERVICE, bathroom="bath_tile", flat_kitchen="kitchen_tile",
                          living=rng.pick([paint, "paint_cream", "paint_slate", "paint_accent"]),
                          living_kitchen=paint, studio=paint,
                          corridor="drywall", lobby="paint_slate", shop="drywall", cafe="paint_accent",
                          flat_store="drywall"),
            floor={"default": "laminate", "corridor": "carpet_grey", "lobby": "terrazzo", "bathroom": "floor_tile",
                   "flat_kitchen": "floor_tile", "flat_bedroom": rng.pick(["carpet_blue", "carpet_grey", "laminate"]),
                   "living": rng.pick(["laminate", "parquet"]), "living_kitchen": "laminate", "studio": "laminate",
                   "flat_store": "lino", "store": "concrete",
                   "shop": "floor_tile", "cafe": "parquet", "stairwell": "concrete", "stair_head": "concrete",
                   "lift": "concrete", "plant": "concrete", "roof": "paving"},
            ceiling_mat="plaster", ceiling_by={"stairwell": "concrete", "stair_head": "concrete", "plant": "concrete",
                                               "store": "concrete"},
            light="pendant", light_by={"corridor": "panels", "lobby": "panels", "shop": "panels",
                                       "stairwell": None, "stair_head": None, "plant": None, "store": None})
    st["outer_walls"] = (ground, outer)
    return st


# --------------------------------------------------------------------------- the building

def _outside(m, p, kind, st, seed):
    """An entrance canopy over the lobby doors, a name over it, signs and
    awnings over shops, a paved apron along the front."""
    rng = H.rng_for("modern-outside", kind, seed)
    x0, z0, x1, z1 = p.extent
    g = p.floors[0]["height"]
    ext = Mesh()
    fronts = [d for d in p.doors if d["floor"] == 0 and d["rooms"][1] is None]
    lobby = [d for d in fronts if p.rooms[d["rooms"][0]].kind == "lobby"]
    if lobby:
        xs = [p.x(d["cell"][0]) for d in lobby]
        cx, w = (min(xs) + max(xs)) / 2, max(xs) - min(xs) + 3.0
        ext.merge(box(w, 0.18, 1.8, {"top": "roof_tar", "default": "metal"},
                      center=(cx, min(g - 0.4, 2.9), z1 + T + 0.9)))
        for s in (-1, 1):
            ext.merge(box(0.08, 0.08, 1.8, "chrome", center=(cx + s * w / 2, min(g - 0.4, 2.9) - 0.12,
                                                             z1 + T + 0.9)))
        if FP.PROGRAMS[kind]["units"] == "office":
            ext.merge(box(3.2, 0.6, 0.12, {"front": "logo_wall", "default": "gunmetal"},
                          center=(cx, min(g - 0.4, 2.9) + 0.5, z1 + T + 0.08)))
        else:
            ext.merge(box(1.0, 0.3, 0.05, {"front": "floor_sign", "default": "gunmetal"},
                          center=(cx + w / 2 + 0.4, 2.2, z1 + T + 0.03)))
    for d in fronts:
        r = p.rooms[d["rooms"][0]]
        if r.kind in ("shop", "cafe"):
            i0, _, i1, _ = r.rect
            a, b = p.x(i0) - C / 2, p.x(i1 - 1) + C / 2
            yy = min(g - 0.35, 3.0)
            ext.merge(box(b - a - 0.4, 0.5, 0.1, {"front": "shop_sign", "default": "gunmetal"},
                          center=((a + b) / 2, yy, z1 + T + 0.05)))
            aw = box(b - a - 0.6, 0.06, 1.2, rng.pick(["awning_red", "awning_blue"]),
                     center=(0.0, 0.0, 0.0), shift=(0.0, -0.0))
            ext.merge(aw.transformed(compose(translate((a + b) / 2, yy - 0.5, z1 + T + 0.6),
                                             rot_x(0.35))))
    bals = {}
    for f, c, side in p.meta.get("balconies", []):  # a slab and a glass balustrade outside each balcony door
        ex, y, ez = p.edge(f, tuple(c), side)
        mat = compose(translate(ex, y, ez), rot_y(W.TURN[side]))
        bal = bals.setdefault(f, Mesh())
        piece_ = Mesh()
        piece_.merge(box(2.6, 0.16, 1.4, {"top": "paving", "default": "concrete"}, center=(0.0, -0.08, T + 0.7)))
        _glass(piece_, -1.3, 1.3, 0.05, 1.0, T + 1.38, "glass", "glass")
        piece_.merge(box(2.6, 0.05, 0.06, "steel", center=(0.0, 1.02, T + 1.38)))
        for x in (-1.28, 1.28):
            piece_.merge(box(0.05, 1.0, 1.4, "steel", center=(x, 0.52, T + 0.7)))
        bal.merge(piece_.transformed(mat))
        dx, dz = P.SIDES[side]
        a, b = (ex - 1.3, ez + dz * T) if dx == 0 else (ex + dx * T, ez - 1.3)
        c2, d2 = (ex + 1.3, ez + dz * (T + 1.4)) if dx == 0 else (ex + dx * (T + 1.4), ez + 1.3)
        part = p.prefix(f) + "balconies"
        asm.box_collider(m, part, (min(a, c2), y - 0.16, min(b, d2)), (max(a, c2), y, max(b, d2)))
    for f, bal in bals.items():
        m.add(p.prefix(f) + "balconies", bal)
    ext.merge(box(x1 - x0 + 4.0, 0.1, 3.0, "paving", center=(0.0, -0.06, z1 + T + 1.5)))
    m.add("outside", ext)
    asm.box_collider(m, "outside", (x0 - 2.0, -0.11, z1 + T), (x1 + 2.0, -0.01, z1 + T + 3.0))


def plan_for(kind, seed=0, floors=0):
    return FP.generate(kind, seed, floors)


def building(kind="office_block", seed=0, floors=0, furnished=True, cutaway_floor=-1):
    """A walkable modern building (see the module docstring), its front toward +z."""
    p = plan_for(kind, seed, floors)
    st = style_for(kind, seed)
    ground, outer = st.pop("outer_walls")
    n = len(p.floors)
    st["outer"] = [[ground]] + [[outer]] * (n - 2) + [["concrete"]]
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_modern_{kind}_{seed}")
    _outside(m, p, kind, st, seed)
    m.meta["variant"] = kind
    m.meta["building"] = dict(p.meta)
    return W.cutaway(m, cutaway_floor) if cutaway_floor >= 0 else m


def furniture(variant="desk", seed=0):
    m = piece(variant)
    m.name = f"modern_{variant}_{seed}"
    return m


def _clips(variant, seed, **params):
    from .dungeon import _joint_frames
    return _joint_frames(building(variant, seed, **params))


register("walkable", "modern", building, FP.KINDS, ("walkable", "building", "modern", "interior", "office",
                                                        "apartment"),
         LAYOUT, clips=_clips,
         params={"floors": Param(0, 0, 12, "storeys above ground (0: the building's own)"),
                 "furnished": Param(True, doc="put the furniture in"),
                 "cutaway_floor": Param(-1, -1, 12, "leave out what is above this storey (-1: the whole building)")})
register("modern", "furniture", furniture, PIECES, ("furniture", "modern", "interior"), LAYOUT)
