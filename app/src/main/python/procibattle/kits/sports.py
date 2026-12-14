"""Sports grounds, stadiums and pools (the "sports" atlas layout).

    registry.build("sports/field", "american_football", 0, size="major_league")
    registry.build("sports/field", "school_field", 3)              # a school's
    registry.build("sports/pool", "public_outdoor", 1)

sports/field variants: american_football, soccer, baseball, hockey, track,
tennis, volleyball, basketball and school_field (a high school's: an
American football field with soccer goals under the goal posts and soccer
lines in yellow, ringed by a 400 m running track). Every one is marked
out to real dimensions, at three sizes (the `size` param):

    school         a fence, aluminium bleachers, a small scoreboard and
                   light poles (an outdoor rink, outdoor courts)
    small_league   stands along both sides, a press box, floodlight towers,
                   a scoreboard, a ticket booth and a snack stand (the
                   rink and the courts get a hall round them)
    major_league   two-tier stands all round (a bowl inside an arena for the
                   rink and the courts), roofs over the long sides, big
                   screens, floodlight masts and advertising boards

`cover` puts an indoor sport outdoors or the other way round, `crowd`
fills that fraction of the seats with spectators (cut-out billboards).

sports/pool variants: public_outdoor, public_indoor, school_outdoor and
school_indoor. A school's is a 25 m competition pool (lanes, starting
blocks, backstroke flags, a pace clock and bleachers); a public one has a
shallow end sloping to a deep end, diving boards, a toddler pool, a slide
(outdoors), loungers, parasols and a snack stand. The indoor ones are in a
hall with changing rooms. meta["water"] lists each pool's water as
{"rect": [x0, z0, x1, z1], "surface": y, "floor": y} for swimming.

Everything sits on y=0 at the origin, the long axis along x; meta["extent"]
is (x0, z0, x1, z1). Stands have aisles with half steps (walkable, every
row reachable) and steps down to the ground. Names of teams, grounds and
advertisers are made up (see sportstex.py).
"""

import math

from .. import assembly as asm
from .. import sportstex as TX
from ..mesh import Mesh, Model, arc, box, cylinder, flat_poly, loft, ring, rot_x, rot_y, translate, wall
from ..registry import Param, register
from . import houses as H
from .city import decal

LAYOUT = "sports"
SIZES = ["school", "small_league", "major_league"]
FIELDS = ["american_football", "soccer", "baseball", "hockey", "track", "tennis", "volleyball", "basketball",
          "school_field"]
POOLS = ["public_outdoor", "public_indoor", "school_outdoor", "school_indoor"]
INDOOR = {"hockey", "basketball", "volleyball"}   # indoors from small_league up (see `cover`)
SY = 0.03       # top of a playing surface
LY = 0.05       # line markings
W = "white_paint"
YELLOW = "paint_yellow"


# --------------------------------------------------------------------------- helpers

def _tiled(mesh, p00, p10, p01, mat, cell, two=False):
    """A flat quad p00, p10, p10 + (p01 - p00), p01 cut into tiles of cell
    (cu, cv) metres (u along p00->p10, v along p00->p01), each showing the
    whole tile (a part one at the far ends). two: visible from both sides."""
    cu, cv = (cell, cell) if isinstance(cell, (int, float)) else cell
    eu = [p10[i] - p00[i] for i in range(3)]
    ev = [p01[i] - p00[i] for i in range(3)]
    lu, lv = math.sqrt(sum(c * c for c in eu)), math.sqrt(sum(c * c for c in ev))
    nu, nv = max(1, math.ceil(lu / cu - 1e-6)), max(1, math.ceil(lv / cv - 1e-6))
    for i in range(nu):
        s0, s1 = i * cu / lu, min(1.0, (i + 1) * cu / lu)
        for j in range(nv):
            t0, t1 = j * cv / lv, min(1.0, (j + 1) * cv / lv)
            pts = [tuple(p00[k] + eu[k] * s + ev[k] * t for k in range(3))
                   for s, t in ((s0, t0), (s1, t0), (s1, t1), (s0, t1))]
            uu, vv = (s1 - s0) * lu / cu, (t1 - t0) * lv / cv
            uvs = [(0.0, 1.0), (uu, 1.0), (uu, 1.0 - vv), (0.0, 1.0 - vv)]
            mesh.poly(pts, mat, uvs=uvs)
            if two:
                mesh.poly(list(reversed(pts)), mat, uvs=list(reversed(uvs)))
    return mesh


def _rect(mesh, x0, z0, x1, z1, y, mat, cell=None):
    return flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], y, mat, cell, mesh=mesh)


def _line(mesh, a, b, w=0.1, mat=W, y=LY):
    """A painted line from a to b (x, z), w wide."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dz)
    if n < 1e-6:
        return mesh
    nx, nz = -dz / n * w / 2, dx / n * w / 2
    return flat_poly([(a[0] + nx, a[1] + nz), (b[0] + nx, b[1] + nz), (b[0] - nx, b[1] - nz),
                      (a[0] - nx, a[1] - nz)], y, mat, mesh=mesh)


def _path(mesh, pts, w=0.1, mat=W, y=LY, closed=False):
    pts = list(pts) + ([pts[0]] if closed else [])
    for a, b in zip(pts, pts[1:]):
        _line(mesh, a, b, w, mat, y)
    return mesh


def _arc(mesh, cx, cz, r, a0, a1, w=0.1, mat=W, y=LY):
    seg = max(4, int(abs(a1 - a0) * r / 0.8))
    return _path(mesh, arc(cx, cz, r, a0, a1, seg), w, mat, y)


def _box_lines(mesh, x0, z0, x1, z1, w=0.1, mat=W, y=LY):
    h = w / 2
    for a, b in (((x0 - h, z0), (x1 + h, z0)), ((x0 - h, z1), (x1 + h, z1)), ((x0, z0), (x0, z1)), ((x1, z0), (x1,
                                                                                                               z1))):
        _line(mesh, a, b, w, mat, y)
    return mesh


def _disc(mesh, cx, cz, r, mat=W, y=LY, seg=16):
    return flat_poly(arc(cx, cz, r, 0, 2 * math.pi, seg)[:-1], y, mat, mesh=mesh)


def _rounded(hx, hz, r, seg=8):
    """A rounded rectangle's outline (counter-clockwise seen from above)."""
    pts = []
    for cx, cz, a0 in ((hx - r, hz - r, 0.0), (-hx + r, hz - r, math.pi / 2), (-hx + r, -hz + r, math.pi),
                       (hx - r, -hz + r, 1.5 * math.pi)):
        pts += arc(cx, cz, r, a0, a0 + math.pi / 2, seg)
    return pts


def _stadium(half_straight, r, seg=24):
    """A running track's shape (two straights and two half circles)."""
    return (arc(half_straight, 0.0, r, -math.pi / 2, math.pi / 2, seg)
            + arc(-half_straight, 0.0, r, math.pi / 2, 1.5 * math.pi, seg))


def _ground_decal(mesh, x, z, w, h, mat, uv=(0.0, 0.0, 1.0, 1.0), facing=1, y=LY + 0.002):
    """A decal lying on the ground at (x, z), reading upright for someone
    standing on the +z side (facing=1) or the -z side (facing=-1)."""
    right, up = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0)) if facing > 0 else ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    return decal(mesh, (x, y, z), right, w, h, mat, uv, up)


def _fence(mesh, pts, h=1.2, mat="chainlink", closed=True, post=2.5, gaps=()):
    """A fence along pts: tiled mesh panels (both sides) and posts."""
    pts = list(pts) + ([pts[0]] if closed else [])
    for k, (a, b) in enumerate(zip(pts, pts[1:])):
        if k in gaps:
            continue
        _tiled(mesh, (a[0], 0.0, a[1]), (b[0], 0.0, b[1]), (a[0], h, a[1]), mat, (2.0, h), two=True)
        n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) // post))
        for i in range(n + 1):
            x, z = a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n
            mesh.merge(cylinder(0.03, 0.03, h + 0.05, "galvanised", 6, center=(x, (h + 0.05) / 2, z)))
        mesh.merge(box(math.hypot(b[0] - a[0], b[1] - a[1]), 0.04, 0.04, "galvanised",
                       center=(0.0, h, 0.0)).transformed(translate((a[0] + b[0]) / 2, 0.0, (a[1] + b[1]) / 2),
                                                         rot_y(math.atan2(-(b[1] - a[1]), b[0] - a[0]))))
    return mesh


def _model(name, **meta):
    return Model(name, {"atlas": LAYOUT, **meta})


def _put(m, mesh_or_model, pos, turn=0.0, name=None):
    """Place a piece (a Mesh or a Model) in m at pos (x, z) or (x, y, z), turned about y."""
    if isinstance(mesh_or_model, Mesh):
        sub = _model(name or "piece")
        sub.add("body", mesh_or_model)
        mesh_or_model = sub
    pos = (pos[0], 0.0, pos[1]) if len(pos) == 2 else pos
    return asm.place(m, mesh_or_model, pos, turn, name)


# --------------------------------------------------------------------------- pieces (each faces +z)

def uprights(width=5.64, top=9.0):
    """American football goal posts: a padded post behind the end line, a
    gooseneck to the crossbar (3.05 m up, on the line), two uprights and
    wind ribbons. width: 5.64 m (pro, college) or 7.07 m (high school)."""
    g = Mesh()
    g.merge(cylinder(0.13, 0.13, 3.0, YELLOW, 10, center=(0.0, 1.5, -2.2)))
    g.merge(cylinder(0.3, 0.3, 2.0, "padding", 10, center=(0.0, 1.0, -2.2)))
    g.merge(cylinder(0.1, 0.1, 2.3, YELLOW, 8, "z", center=(0.0, 2.95, -1.1)))
    g.merge(cylinder(0.09, 0.09, 0.2, YELLOW, 8, center=(0.0, 3.0, 0.0)))
    g.merge(cylinder(0.08, 0.08, width + 0.12, YELLOW, 8, "x", center=(0.0, 3.05, 0.0)))
    for s in (-1, 1):
        g.merge(cylinder(0.06, 0.06, top - 3.05, YELLOW, 8, center=(s * width / 2, (top + 3.05) / 2, 0.0)))
        g.merge(box(0.04, 0.9, 0.12, "cloth_red", center=(s * width / 2, top - 0.25, 0.1)))
    return g


def soccer_goal(width=7.32, height=2.44, depth=1.6):
    """A soccer goal: white posts and crossbar, a net sloping back to a
    ground frame (the mouth faces +z, the goal line at z=0)."""
    g = Mesh()
    for s in (-1, 1):
        g.merge(cylinder(0.06, 0.06, height, W, 8, center=(s * width / 2, height / 2, 0.0)))
        g.merge(cylinder(0.025, 0.025, depth, "galvanised", 6, "z", center=(s * width / 2, 0.03, -depth / 2)))
        _tiled(g, (s * width / 2, 0.0, 0.0), (s * width / 2, 0.0, -depth), (s * width / 2, height, 0.0), "net_white",
               1.2, two=True)
    g.merge(cylinder(0.06, 0.06, width + 0.12, W, 8, "x", center=(0.0, height, 0.0)))
    g.merge(cylinder(0.025, 0.025, width, "galvanised", 6, "x", center=(0.0, 0.03, -depth)))
    top_back = -0.8
    _tiled(g, (-width / 2, height, 0.0), (width / 2, height, 0.0), (-width / 2, height, top_back), "net_white", 1.2,
           two=True)
    _tiled(g, (-width / 2, height, top_back), (width / 2, height, top_back), (-width / 2, 0.0, -depth), "net_white",
           1.2, two=True)
    for s in (-1, 1):   # the triangle between the side panel and the slope
        p = [(s * width / 2, height, 0.0), (s * width / 2, height, top_back), (s * width / 2, 0.0, -depth)]
        g.poly(p, "net_white", uvs=[(0, 1), (0.5, 1), (0.5, 0)])
        g.poly(list(reversed(p)), "net_white", uvs=[(0.5, 0), (0.5, 1), (0, 1)])
    return g


def corner_flag():
    g = Mesh()
    g.merge(cylinder(0.02, 0.02, 1.5, W, 6, center=(0.0, 0.75, 0.0)))
    for p in ([(0.0, 1.5, 0.0), (0.0, 1.5, 0.45), (0.0, 1.15, 0.45), (0.0, 1.15, 0.0)],):
        g.poly(p, "cloth_red")
        g.poly(list(reversed(p)), "cloth_red")
    return g


def hockey_goal():
    """A hockey goal: red posts 1.83 m apart and 1.22 m high, a white
    frame and net behind (the mouth faces +z)."""
    g = Mesh()
    w, h, d = 1.83, 1.22, 1.0
    for s in (-1, 1):
        g.merge(cylinder(0.03, 0.03, h, "paint_red", 8, center=(s * w / 2, h / 2, 0.0)))
        g.merge(cylinder(0.02, 0.02, d, W, 6, "z", center=(s * w / 2, 0.02, -d / 2)))
        _tiled(g, (s * w / 2, 0.0, 0.0), (s * w / 2, 0.0, -d), (s * w / 2, h, 0.0), "net_white", 0.6, two=True)
    g.merge(cylinder(0.03, 0.03, w + 0.06, "paint_red", 8, "x", center=(0.0, h, 0.0)))
    _tiled(g, (-w / 2, h, 0.0), (w / 2, h, 0.0), (-w / 2, 0.0, -d), "net_white", 0.6, two=True)
    return g


def tennis_net(span=12.8):
    """A tennis net across z (posts at +-span/2): 1.07 m at the posts, 0.914 m
    in the middle under a white tape, a centre strap."""
    g = Mesh()
    for s in (-1, 1):
        g.merge(cylinder(0.04, 0.04, 1.1, "gunmetal", 8, center=(0.0, 0.55, s * span / 2)))
        z0, z1 = s * span / 2, 0.0
        _tiled(g, (0.0, 0.05, z1), (0.0, 0.05, z0), (0.0, 0.914, z1), "net_white", 0.6, two=True)
        g.merge(box(0.03, 0.06, span / 2, W, center=(0.0, 0.94, s * span / 4)))
    g.merge(box(0.025, 0.9, 0.05, W, center=(0.0, 0.47, 0.0)))
    return g


def volleyball_net(span=11.0, top=2.43):
    """A volleyball net across z: posts at +-span/2, a 1 m deep net with its
    top at `top`, the antennae over the sidelines (at +-4.5 m)."""
    g = Mesh()
    for s in (-1, 1):
        g.merge(cylinder(0.05, 0.05, top + 0.15, "galvanised", 8, center=(0.0, (top + 0.15) / 2, s * span / 2)))
        g.merge(cylinder(0.15, 0.15, 0.08, "gunmetal", 8, center=(0.0, 0.04, s * span / 2)))
        for k in range(9):
            g.merge(cylinder(0.006, 0.006, 0.1, "paint_red" if k % 2 else W, 4,
                             center=(0.0, top - 1.0 + 0.05 + k * 0.2, s * 4.5)))
        g.merge(cylinder(0.006, 0.006, 0.8, "paint_red", 4, center=(0.0, top + 0.4, s * 4.5)))
    _tiled(g, (0.0, top - 1.0, -span / 2 + 0.1), (0.0, top - 1.0, span / 2 - 0.1), (0.0, top, -span / 2 + 0.1),
           "net_white", 0.5, two=True)
    g.merge(box(0.03, 0.07, span - 0.2, W, center=(0.0, top - 0.035, 0.0)))
    return g


def basketball_hoop(rim=3.05):
    """A hoop on a padded post behind the baseline (origin on the baseline):
    the backboard 1.2 m in, the rim's centre 1.575 m in and 3.05 m up."""
    g = Mesh()
    g.merge(box(1.0, 0.3, 1.0, "concrete", center=(0.0, 0.15, -1.1)))
    g.merge(cylinder(0.1, 0.1, rim + 0.4, "gunmetal", 10, center=(0.0, (rim + 0.4) / 2, -1.1)))
    g.merge(box(0.4, 1.8, 0.4, "padding", center=(0.0, 0.9, -1.1)))
    g.merge(box(0.12, 0.12, 2.35, "gunmetal", center=(0.0, rim + 0.3, 0.05)))
    g.merge(box(1.8, 1.05, 0.04, {"front": "glass", "back": "glass", "default": W}, center=(0.0, rim + 0.4, 1.2)))
    for (sx, sy, x, y) in ((1.8, 0.05, 0.0, rim + 0.9), (1.8, 0.05, 0.0, rim - 0.1), (0.05, 1.05, -0.88, rim + 0.4),
                           (0.05, 1.05, 0.88, rim + 0.4), (0.59, 0.05, 0.0, rim + 0.15), (0.05, 0.45, -0.28,
                                                                                          rim + 0.36),
                           (0.05, 0.45, 0.28, rim + 0.36)):
        g.merge(box(sx, sy, 0.02, W, center=(x, y, 1.23)))
    n = 12
    for i in range(n):
        a = 2 * math.pi * (i + 0.5) / n
        g.merge(box(0.13, 0.02, 0.02, "paint_red").transformed(translate(0.23 * math.sin(a), rim,
                                                                         1.575 + 0.23 * math.cos(a)),
                                                                rot_y(a)))
    g.merge(loft([ring((0.0, rim, 1.575), 0.22, 0.22, 10, "y"), ring((0.0, rim - 0.4, 1.575), 0.14, 0.14, 10, "y")],
                 "net_white", caps=(False, False)))
    return g


def base_bag():
    return box(0.38, 0.08, 0.38, W, center=(0.0, 0.04, 0.0))


def foul_pole(h=12.0):
    g = Mesh()
    g.merge(cylinder(0.15, 0.12, h, YELLOW, 10, center=(0.0, h / 2, 0.0)))
    _tiled(g, (0.0, 3.0, 0.0), (0.0, 3.0, -0.6), (0.0, h - 0.5, 0.0), "chainlink", (0.6, 2.0), two=True)
    return g


def dugout(length=12.0):
    """A dugout facing +z: a back wall, ends and a roof, a bench, a rail."""
    g = Mesh()
    g.merge(box(length, 2.4, 0.25, "cast_concrete", center=(0.0, 1.2, -1.6)))
    for s in (-1, 1):
        g.merge(box(0.25, 2.4, 1.8, "cast_concrete", center=(s * (length / 2 - 0.12), 1.2, -0.8)))
    g.merge(box(length, 0.2, 2.2, {"top": "roof_tar", "default": "cast_concrete"}, center=(0.0, 2.5, -0.65)))
    g.merge(box(length - 1.0, 0.08, 0.4, "oak", center=(0.0, 0.45, -1.25)))
    g.merge(box(length - 1.0, 0.45, 0.06, "galvanised", center=(0.0, 0.225, -1.1)))
    g.merge(box(length - 0.6, 0.05, 0.05, "galvanised", center=(0.0, 1.0, 0.2)))
    for k in range(4):
        g.merge(cylinder(0.025, 0.025, 1.0, "galvanised", 6, center=(-length / 2 + 0.5 + k * (length - 1) / 3, 0.5,
                                                                     0.2)))
    return g


def team_bench(length=6.0, roof=False):
    """A team bench on the touchline, with a clear shelter over it if roof."""
    g = Mesh()
    g.merge(box(length, 0.06, 0.4, "plastic_blue", center=(0.0, 0.45, -0.2)))
    g.merge(box(length, 0.4, 0.05, "plastic_blue", center=(0.0, 0.75, -0.42)))
    for k in range(int(length // 1.5) + 1):
        x = -length / 2 + 0.2 + k * (length - 0.4) / max(1, int(length // 1.5))
        g.merge(box(0.05, 0.45, 0.35, "gunmetal", center=(x, 0.225, -0.2)))
    if roof:
        g.merge(box(length + 0.4, 2.2, 0.03, "glass", center=(0.0, 1.1, -0.75)))
        g.merge(box(length + 0.4, 0.06, 1.4, "plastic_grey", center=(0.0, 2.2, -0.1)))
        for s in (-1, 1):
            g.merge(box(0.03, 2.2, 1.3, "glass", center=(s * (length / 2 + 0.2), 1.1, -0.1)))
    return g


def press_box(width=8.0):
    """A press box: a cabin with a window band facing +z and a flat roof."""
    g = Mesh()
    g.merge(box(width, 2.6, 3.0, {"front": "cladding", "default": "cladding", "top": "roof_tar"}, center=(0.0, 1.3,
                                                                                                          0.0)))
    g.merge(box(width - 0.6, 1.0, 0.05, "glass", center=(0.0, 1.5, 1.51)))
    g.merge(box(width + 0.6, 0.12, 3.6, "roof_metal", center=(0.0, 2.66, 0.2)))
    return g


def scoreboard(width=8.0, height=3.6, lift=3.0):
    """A scoreboard on two posts: the board (HOME, GUEST, a clock) and a
    name strip on top, facing +z."""
    g = Mesh()
    for s in (-1, 1):
        g.merge(box(0.3, lift + height, 0.3, "gunmetal", center=(s * width * 0.35, (lift + height) / 2, -0.3)))
    g.merge(box(width + 0.3, height + 0.3, 0.4, "panel_dark", center=(0.0, lift + height / 2, 0.0)))
    decal(g, (0.0, lift + height / 2, 0.21), (1.0, 0.0, 0.0), width, height, "scoreboard")
    g.merge(box(width + 0.3, height * 0.3, 0.3, "panel_dark", center=(0.0, lift + height * 1.17, 0.0)))
    decal(g, (0.0, lift + height * 1.17, 0.16), (1.0, 0.0, 0.0), width, height * 0.28, "ad_board", TX.AD_BANDS[0])
    return g


def big_screen(width=20.0, height=11.0, lift=12.0):
    """A stadium's big screen on a steel frame (face +z, its foot at y=0)."""
    g = Mesh()
    for s in (-1, 1):
        for zz in (-1.5, 0.0):
            g.merge(box(0.4, lift + height, 0.4, "steel", center=(s * width * 0.4, (lift + height) / 2, zz - 0.4)))
    for k in range(int(lift // 4)):
        g.merge(box(width * 0.8, 0.2, 0.2, "steel", center=(0.0, 2.0 + 4 * k, -1.15)))
    g.merge(box(width + 0.6, height + 0.6, 1.0, "panel_dark", center=(0.0, lift + height / 2, 0.0)))
    decal(g, (0.0, lift + height / 2, 0.51), (1.0, 0.0, 0.0), width, height, "jumbotron")
    return g


def light_pole(height=18.0, lamps=4):
    """A light pole: a tapered mast and a crossbar of lamps facing +z."""
    g = Mesh()
    g.merge(cylinder(0.25, 0.12, height, "galvanised", 10, center=(0.0, height / 2, 0.0)))
    g.merge(box(lamps * 0.8 + 0.4, 0.12, 0.12, "galvanised", center=(0.0, height - 0.3, 0.15)))
    for i in range(lamps):
        x = (i - (lamps - 1) / 2) * 0.8
        g.merge(box(0.6, 0.45, 0.35, {"front": "lamp_white", "default": "gunmetal"}).transformed(
            translate(x, height, 0.35), rot_x(0.35)))
    return g


def floodlight(height=35.0):
    """A floodlight tower: a lattice mast and a bank of 4 x 3 lamps at the
    top, tilted down towards +z."""
    g = Mesh()
    b, t = 1.6, 0.6
    for sx in (-1, 1):
        for sz in (-1, 1):
            g.merge(box(0.18, height, 0.18, "galvanised", center=(0.0, height / 2, 0.0), shift=(0.0, 0.0)).transformed(
                translate(sx * (b + t) / 4, 0.0, sz * (b + t) / 4)))
    for k in range(int(height // 3)):
        y = 1.5 + k * 3
        w = b - (b - t) * y / height
        for zz in (-w / 2, w / 2):
            g.merge(box(w, 0.08, 0.08, "galvanised", center=(0.0, y, zz)))
        for xx in (-w / 2, w / 2):
            g.merge(box(0.08, 0.08, w, "galvanised", center=(xx, y, 0.0)))
    bank = Mesh()
    bank.merge(box(6.0, 4.4, 0.3, "gunmetal", center=(0.0, 0.0, -0.2)))
    for i in range(4):
        for j in range(3):
            bank.merge(box(1.2, 1.1, 0.4, {"front": "lamp_white", "default": "gunmetal"},
                           center=(-2.1 + 1.4 * i, -1.35 + 1.35 * j, 0.15)))
    g.merge(bank.transformed(translate(0.0, height + 1.5, 0.6), rot_x(0.3)))
    g.merge(box(5.0, 0.2, 2.0, "tread_plate", center=(0.0, height - 0.6, 0.2)))
    return g


def snack_stand():
    """A snack stand: a box with a counter, a shutter half up, a menu board."""
    g = Mesh()
    g.merge(box(6.0, 3.0, 4.0, {"top": "roof_tar", "default": "cladding"}, center=(0.0, 1.5, 0.0)))
    g.merge(box(5.0, 1.2, 0.05, "roll_shutter", center=(0.0, 2.3, 2.03)))
    g.merge(box(5.0, 1.0, 0.05, "panel_dark", center=(0.0, 1.0, 2.03)))
    g.merge(box(5.2, 0.08, 0.5, "countertop", center=(0.0, 1.05, 2.25)))
    decal(g, (0.0, 3.35, 2.04), (1.0, 0.0, 0.0), 4.0, 0.7, "menu_board")
    g.merge(box(4.2, 0.8, 0.1, "panel_dark", center=(0.0, 3.35, 1.98)))
    g.merge(box(6.4, 0.1, 1.4, "cloth_red", center=(0.0, 3.0, 2.6)))
    return g


def ticket_booth():
    g = Mesh()
    g.merge(box(2.4, 2.5, 2.0, {"top": "roof_tar", "default": "cladding"}, center=(0.0, 1.25, 0.0)))
    g.merge(box(1.6, 0.9, 0.04, "glass", center=(0.0, 1.5, 1.01)))
    g.merge(box(1.8, 0.06, 0.35, "countertop", center=(0.0, 1.0, 1.15)))
    g.merge(box(3.0, 0.12, 2.8, "roof_metal", center=(0.0, 2.56, 0.2)))
    return g


def umpire_chair(height=1.9):
    """A tall umpire's chair with a ladder at the back, facing +z."""
    g = Mesh()
    for sx in (-1, 1):
        for sz in (-1, 1):
            g.merge(cylinder(0.03, 0.03, height, "galvanised", 6, center=(sx * 0.35, height / 2, sz * 0.35)))
    g.merge(box(0.8, 0.06, 0.8, "oak", center=(0.0, height, 0.0)))
    g.merge(box(0.55, 0.06, 0.45, "plastic_green", center=(0.0, height + 0.45, -0.05)))
    g.merge(box(0.55, 0.5, 0.05, "plastic_green", center=(0.0, height + 0.7, -0.28)))
    g.merge(box(0.06, 0.45, 0.06, "galvanised", center=(0.0, height + 0.22, -0.05)))
    g.merge(box(0.8, 0.5, 0.04, "plastic_green", center=(0.0, height - 0.25, 0.4)))
    for k in range(int(height // 0.35)):
        g.merge(box(0.6, 0.03, 0.03, "galvanised", center=(0.0, 0.3 + k * 0.35, -0.38)))
    return g


def lifeguard_chair():
    """A lifeguard's chair 2.4 m up, white, with a red rescue float and a
    parasol, facing +z."""
    g = umpire_chair(2.4)
    g.tris = [t[:6] + (W if t[6] in ("galvanised", "oak") else "paint_red" if t[6] == "plastic_green" else t[6],)
              for t in g.tris]
    g.merge(cylinder(0.025, 0.025, 1.6, W, 6, center=(0.3, 3.2, -0.2)))
    g.merge(loft([ring((0.3, 4.0, -0.2), 1.0, 1.0, 10, "y"), ring((0.3, 4.3, -0.2), 0.05, 0.05, 10, "y")], "cloth_red"))
    g.merge(box(0.9, 0.2, 0.08, "paint_red", center=(0.0, 1.4, 0.42)))
    return g


def starting_block():
    """A swimming starting block: a sloped white top on a post, its lane
    number panel facing the pool (+z) and a backstroke grip."""
    g = Mesh()
    g.merge(box(0.5, 0.7, 0.5, "cast_concrete", center=(0.0, 0.35, -0.4)))
    g.merge(box(0.55, 0.05, 0.7, {"top": "tread_plate", "default": W}).transformed(translate(0.0, 0.76, -0.2),
                                                                                    rot_x(0.17)))
    g.merge(box(0.5, 0.06, 0.12, "plastic_blue", center=(0.0, 0.62, -0.6)))
    g.merge(cylinder(0.02, 0.02, 0.5, "chrome", 6, "x", center=(0.0, 0.6, 0.18)))
    return g


def pool_ladder(depth=1.2):
    """A pool ladder hooked over the edge (origin on the edge, the pool at +z)."""
    g = Mesh()
    for s in (-1, 1):
        g.merge(cylinder(0.025, 0.025, depth + 0.9, "chrome", 6, center=(s * 0.3, (0.9 - depth) / 2, 0.15)))
        g.merge(cylinder(0.025, 0.025, 0.45, "chrome", 6, "z", center=(s * 0.3, 0.9, -0.07)))
        g.merge(cylinder(0.025, 0.025, 0.9, "chrome", 6, center=(s * 0.3, 0.45, -0.3)))
    for k in range(int(depth // 0.3)):
        g.merge(box(0.6, 0.03, 0.08, "chrome", center=(0.0, -0.3 - 0.3 * k, 0.15)))
    return g


def diving_board(height=1.0):
    """A springboard (1 m) or a platform tower with a board (3 m), the
    board reaching out over the pool (+z) from the edge (z=0)."""
    g = Mesh()
    if height <= 1.5:
        g.merge(box(1.0, height, 1.2, "cast_concrete", center=(0.0, height / 2, -1.6)))
        g.merge(box(0.4, height - 0.1, 0.4, "gunmetal", center=(0.0, (height - 0.1) / 2, 0.4)))
    else:
        for sx in (-1, 1):
            for sz in (-2.8, -0.6):
                g.merge(box(0.25, height, 0.25, W, center=(sx * 0.7, height / 2, sz)))
        g.merge(box(1.8, 0.15, 3.0, {"top": "tread_plate", "default": W}, center=(0.0, height - 0.08, -1.7)))
        for k in range(int(height // 0.3)):
            g.merge(box(0.7, 0.04, 0.12, "chrome", center=(0.0, 0.3 + 0.3 * k, -3.4 - 0.12 * k)))
        for sx in (-1, 1):
            g.merge(box(0.05, 1.0, 3.0, "chrome", center=(sx * 0.9, height + 0.5, -1.7)))
    g.merge(box(0.5, 0.08, 4.8, {"top": "tread_plate", "default": W}, center=(0.0, height, 0.4 + 1.2)))
    return g


def water_slide(height=5.0):
    """A slide tower: a platform on legs with a ladder, and a chute curving
    down into the pool (it lands at +z, past z=0)."""
    g = Mesh()
    for sx in (-1, 1):
        for sz in (-1, 1):
            g.merge(box(0.2, height, 0.2, "galvanised", center=(sx * 0.9, height / 2, -4.0 + sz * 0.9)))
    g.merge(box(2.2, 0.15, 2.2, "tread_plate", center=(0.0, height, -4.0)))
    for k in range(int(height // 0.3)):
        g.merge(box(0.7, 0.04, 0.1, "galvanised", center=(0.0, 0.3 + 0.3 * k, -5.2 - 0.06 * k)))
    n = 16
    pts = []
    for i in range(n + 1):
        t = i / n
        a = math.pi * 0.9 * t
        pts.append((2.5 * math.sin(a) * (1 - t) + 0.0, height + 0.1 - (height - 0.3) * t,
                    -4.0 + 1.1 + 4.0 * t - 1.5 * math.sin(a) * (1 - t)))
    for a, b in zip(pts, pts[1:]):
        dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        ln = math.sqrt(dx * dx + dy * dy + dz * dz)
        yaw = math.atan2(dx, dz)
        pitch = -math.atan2(dy, math.hypot(dx, dz))
        seg = Mesh()
        seg.merge(box(0.9, 0.06, ln + 0.05, "plastic_blue", center=(0.0, 0.0, 0.0)))
        for s in (-1, 1):
            seg.merge(box(0.06, 0.35, ln + 0.05, "plastic_blue", center=(s * 0.45, 0.17, 0.0)))
        g.merge(seg.transformed(translate((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2), rot_y(yaw),
                                rot_x(pitch)))
        if (pts.index(a)) % 4 == 2:
            g.merge(box(0.12, a[1], 0.12, "galvanised", center=(a[0], a[1] / 2, a[2])))
    return g


def lounger():
    g = Mesh()
    g.merge(box(0.65, 0.08, 1.4, W, center=(0.0, 0.32, 0.3)))
    g.merge(box(0.65, 0.5, 0.08, W, center=(0.0, 0.6, -0.55), shift=(0.0, -0.35)))
    for sx in (-1, 1):
        for z in (-0.3, 0.9):
            g.merge(box(0.05, 0.3, 0.05, "plastic_grey", center=(sx * 0.28, 0.15, z)))
    return g


def parasol():
    g = Mesh()
    g.merge(cylinder(0.03, 0.03, 2.4, W, 6, center=(0.0, 1.2, 0.0)))
    g.merge(cylinder(0.25, 0.25, 0.1, "concrete", 8, center=(0.0, 0.05, 0.0)))
    g.merge(loft([ring((0.0, 2.0, 0.0), 1.3, 1.3, 8, "y"), ring((0.0, 2.45, 0.0), 0.05, 0.05, 8, "y")],
                 "cloth_blue", caps=(True, False)))
    return g


def pace_clock():
    g = Mesh()
    g.merge(box(0.1, 2.0, 0.1, "gunmetal", center=(0.0, 1.0, -0.1)))
    g.merge(box(1.0, 1.0, 0.12, "panel_dark", center=(0.0, 2.3, 0.0)))
    decal(g, (0.0, 2.3, 0.07), (1.0, 0.0, 0.0), 0.9, 0.9, "scoreboard")
    return g


def hurdle():
    g = Mesh()
    for s in (-1, 1):
        g.merge(box(0.04, 0.84, 0.04, "gunmetal", center=(s * 0.55, 0.42, 0.0)))
        g.merge(box(0.04, 0.04, 0.7, "gunmetal", center=(s * 0.55, 0.02, -0.3)))
    g.merge(box(1.18, 0.07, 0.02, {"front": "road_white", "default": "car_black"}, center=(0.0, 0.84, 0.0)))
    return g


def high_jump():
    """A high jump: a landing mat and two standards with the bar between
    them (the run-up is at +z)."""
    g = Mesh()
    g.merge(box(6.0, 0.7, 4.0, "padding", center=(0.0, 0.35, -2.0)))
    for s in (-1, 1):
        g.merge(box(0.3, 0.05, 0.3, "gunmetal", center=(s * 2.1, 0.025, 0.2)))
        g.merge(cylinder(0.03, 0.03, 2.4, W, 6, center=(s * 2.1, 1.2, 0.2)))
    g.merge(cylinder(0.015, 0.015, 4.0, YELLOW, 6, "x", center=(0.0, 1.8, 0.2)))
    return g


def lane_rope(length=25.0):
    """A lane rope: floats along x in red and white, blue at the ends."""
    g = Mesh()
    n = int(length // 1.0)
    for i in range(n):
        x = -length / 2 + (i + 0.5) * length / n
        mat = "cloth_blue" if i < 5 or i >= n - 5 else ("paint_red" if i % 2 else W)
        g.merge(cylinder(0.06, 0.06, length / n - 0.04, mat, 8, "x", center=(x, 0.0, 0.0)))
    return g


def backstroke_flags(width=21.0):
    g = Mesh()
    for s in (-1, 1):
        g.merge(cylinder(0.03, 0.03, 2.0, W, 6, center=(s * width / 2, 1.0, 0.0)))
    g.merge(cylinder(0.008, 0.008, width, W, 4, "x", center=(0.0, 1.9, 0.0)))
    for k in range(int(width // 0.6)):
        x = -width / 2 + 0.3 + k * 0.6
        p = [(x - 0.2, 1.9, 0.0), (x + 0.2, 1.9, 0.0), (x, 1.6, 0.0)]
        mat = ("paint_red", W, "cloth_blue")[k % 3]
        g.poly(p, mat)
        g.poly(list(reversed(p)), mat)
    return g


PIECES = {
    "uprights": uprights, "uprights_school": lambda: uprights(7.07, 7.0), "soccer_goal": soccer_goal,
    "corner_flag": corner_flag, "hockey_goal": hockey_goal, "tennis_net": tennis_net, "volleyball_net": volleyball_net,
    "basketball_hoop": basketball_hoop, "base": base_bag, "foul_pole": foul_pole, "dugout": dugout,
    "team_bench": team_bench, "sideline_shelter": lambda: team_bench(6.0, True), "press_box": press_box,
    "scoreboard": scoreboard, "big_screen": big_screen, "light_pole": light_pole, "floodlight": floodlight,
    "snack_stand": snack_stand, "ticket_booth": ticket_booth, "umpire_chair": umpire_chair,
    "lifeguard_chair": lifeguard_chair, "starting_block": starting_block, "pool_ladder": pool_ladder,
    "springboard": diving_board, "diving_tower": lambda: diving_board(3.0), "water_slide": water_slide,
    "lounger": lounger, "parasol": parasol, "pace_clock": pace_clock, "hurdle": hurdle, "high_jump": high_jump,
    "lane_rope": lane_rope, "backstroke_flags": backstroke_flags,
}


# --------------------------------------------------------------------------- stands

def stand(length=30.0, rows=10, rise=0.4, tread=0.8, base=0.0, crowd=0.0, rng=None, bleacher=False, block=12.0,
          fascia=False, steps=True):
    """A straight stand facing +z: its front along z=0 (centred on x), rows
    climbing towards -z, `base` metres up at the front. Aisles every
    `block` metres have half steps between rows, and steps come down to
    the ground in front, so every row can be walked to. bleacher: an
    aluminium bleacher on legs (else concrete with tip-up seats). crowd:
    the share of seats with someone in them. fascia: a clad front wall with
    adverts (an upper tier). steps=False: no steps down to the ground in
    front (an upper tier). meta: rows, rise, tread, base, top (the back
    row's height), depth and length."""
    rng = rng or H.rng_for("stand", length, rows)
    m = _model("stand", kind="stand")
    g, s, c = Mesh(), Mesh(), Mesh()
    hl = length / 2
    n = max(1, round(length / block))
    aisles = [-hl + length * i / n for i in range(1, n)] or [0.0]
    aw = 1.2
    cuts = sorted([-hl] + [x for a in aisles for x in (a - aw / 2, a + aw / 2)] + [hl])
    segs = [(cuts[i], cuts[i + 1]) for i in range(0, len(cuts), 2)]
    mat = "galvanised" if bleacher else "cast_concrete"
    top = base + rows * rise
    for k in range(rows):
        y = base + (k + 1) * rise
        za, zb = -k * tread, -(k + 1) * tread
        _rect(g, -hl, zb, hl, za, y, "tread_plate" if bleacher else "concrete", 2.0)
        y0 = 0.0 if k == 0 else y - rise
        if bleacher:
            wall((-hl, za), (hl, za), max(y0, y - 0.2), y, mat, 2.0, outside=(0.0, za + 1.0), mesh=g)
            legs = [-hl + 3.0 * i for i in range(1, int(length // 3) + 1) if -hl + 3.0 * i < hl]
            for x in [-hl + 0.1] + legs + [hl - 0.1]:
                g.merge(box(0.08, y, 0.08, "galvanised", center=(x, y / 2, zb + 0.1)))
        else:
            wall((-hl, za), (hl, za), y0, y, mat, 2.0, outside=(0.0, za + 1.0), mesh=g)
            for sx in (-1, 1):
                wall((sx * hl, zb), (sx * hl, za), 0.0, y, mat, 2.0, outside=(sx * (hl + 1.0), za), mesh=g)
        for x0, x1 in segs:
            if bleacher:
                s.merge(box(x1 - x0, 0.05, 0.3, "galvanised", center=((x0 + x1) / 2, y + 0.42, zb + 0.22)))
                s.merge(box(x1 - x0, 0.42, 0.04, "galvanised", center=((x0 + x1) / 2, y + 0.21, zb + 0.35)))
            else:
                _tiled(s, (x0, y, zb + 0.22), (x1, y, zb + 0.22), (x0, y + 0.85, zb + 0.22), "stadium_seats", (1.0,
                                                                                                               0.85))
                s.merge(box(x1 - x0, 0.85, 0.2, "plastic_grey", center=((x0 + x1) / 2, y + 0.425, zb + 0.11)))
            if crowd > 0:
                x = x0
                while x < x1 - 0.5:
                    xe = min(x1, x + 4.0)
                    if rng.random() < crowd:
                        _tiled(c, (x, y + 0.05, zb + 0.4), (xe, y + 0.05, zb + 0.4), (x, y + 1.2, zb + 0.4), "crowd",
                               (2.0, 1.15))
                    x = xe
        if k < rows - 1:
            for a in aisles:
                g.merge(box(aw, rise / 2, tread / 2, "concrete", center=(a, y + rise / 4, zb + tread / 4)))
        asm.box_collider(m, "structure", (-hl, 0.0, zb), (hl, y, za))
    y0 = base + rise
    if y0 > 0.3 and steps:
        steps = int(math.ceil(y0 / 0.3))
        h = y0 / steps
        for a in aisles:
            for j in range(1, steps):
                g.merge(box(aw, y0 - j * h, 0.35, "concrete", center=(a, (y0 - j * h) / 2, 0.35 * j - 0.175)))
            asm.box_collider(m, "structure", (a - aw / 2, 0.0, 0.0), (a + aw / 2, y0 - h, 0.35 * (steps - 1)))
    if base > 0.6:
        for x0, x1 in segs:
            g.merge(box(x1 - x0, 1.0, 0.05, "glass", center=((x0 + x1) / 2, y0 + 0.5, -0.05)))
    zb = -rows * tread
    if bleacher:
        g.merge(box(length, 0.05, 0.05, "galvanised", center=(0.0, top + 1.0, zb + 0.05)))
        for i in range(int(length // 3) + 1):
            g.merge(box(0.05, 1.0, 0.05, "galvanised", center=(-hl + i * length / int(length // 3), top + 0.5,
                                                               zb + 0.05)))
    else:
        wall((-hl, zb), (hl, zb), 0.0, top + 1.1, "cladding", (4.0, 3.0), outside=(0.0, zb - 1.0), mesh=g)
        wall((-hl, zb + 0.2), (hl, zb + 0.2), top, top + 1.1, "cast_concrete", 2.0, outside=(0.0, 0.0), mesh=g)
        g.merge(box(length, 0.1, 0.25, "cast_concrete", center=(0.0, top + 1.15, zb + 0.1)))
    if fascia:
        wall((-hl, 0.02), (hl, 0.02), 0.0, y0, "cladding", (4.0, 3.0), outside=(0.0, 1.0), mesh=g)
        for x in [-hl + 8.0 * i for i in range(int(length // 8))]:
            decal(g, (x + 4.0, y0 - 1.0, 0.05), (1.0, 0.0, 0.0), 7.6, 1.2, "ad_board",
                  TX.AD_BANDS[int(rng.randrange(4))])
    m.add("structure", g)
    m.add("seats", s)
    if c.tris:
        m.add("crowd", c)
    m.meta.update(rows=rows, rise=rise, tread=tread, base=base, top=top, depth=rows * tread, length=length)
    return m


def canopy(length, depth, height, lights=True):
    """A stand roof: a sheet cantilevered towards +z from columns at its back
    (z=-depth), floodlights along the front edge."""
    g = Mesh()
    g.merge(box(length, 0.3, depth + 2.0, {"top": "roof_metal", "default": "steel"}, center=(0.0, height,
                                                                                             -depth / 2 + 1.0)))
    n = max(2, int(length // 12))
    for i in range(n + 1):
        x = -length / 2 + i * length / n
        g.merge(box(0.5, height, 0.5, "steel", center=(x, height / 2, -depth - 0.6)))
        g.merge(box(0.3, 1.2, depth + 2.0, "steel", center=(x, height + 0.75, -depth / 2 + 1.0), top=(1.0, 0.3)))
    if lights:
        for i in range(int(length // 4)):
            g.merge(box(1.2, 0.4, 0.5, {"bottom": "lamp_white", "front": "lamp_white", "default": "gunmetal"},
                        center=(-length / 2 + 2.0 + 4.0 * i, height - 0.35, 1.6)))
    return g


def _face(x, z, tx, tz):
    """The turn that makes a piece at (x, z) face the point (tx, tz)."""
    return math.atan2(tx - x, tz - z)


def _sides(size, hx, hz, small):
    if size == "school":
        return ["s"] if small else ["s", "n"]
    if size == "small_league":
        return ["s", "n"]
    return ["s", "n", "w", "e"]


def _place_stand(m, st, side, hx, hz, gap, name):
    pos, turn = {"s": ((0.0, hz + gap), math.pi), "n": ((0.0, -hz - gap), 0.0),
                 "w": ((-hx - gap, 0.0), math.pi / 2), "e": ((hx + gap, 0.0), -math.pi / 2)}[side]
    return _put(m, st, pos, turn, name)


def _venue(m, rng, size, variant, hx, hz, crowd, indoor):
    """Stands, lights, scoreboards, fences and the rest round a playing area
    of half sizes hx, hz (the edge of its run-off)."""
    small = hx < 30.0
    big = variant in ("american_football", "soccer", "school_field", "track")
    gap = 3.0 if size == "major_league" else 2.0
    sides = _sides(size, hx, hz, small)
    depth = {}
    tops = {}
    for side in sides:
        length = 2 * hx if side in "sn" else 2 * hz
        if size == "school":
            rows = (8 if side == "s" else 5) if big else (4 if small else 6)
            length = min(length - 4.0, 40.0 if side == "s" else 24.0) if big else min(length - 2.0, 24.0)
            st = stand(length, rows, 0.4, 0.75, 0.0, crowd, rng, bleacher=True)
        elif size == "small_league":
            rows = 12 if big else 8
            length = length * (0.8 if big else 1.0)
            st = stand(length, rows, 0.4, 0.8, 0.4, crowd, rng)
        else:
            rows = 20 if big else 14
            st = stand(length, rows, 0.4, 0.8, 1.0, crowd, rng)
        _place_stand(m, st, side, hx, hz, gap, f"stand_{side}")
        depth[side], tops[side] = st.meta["depth"], st.meta["top"]
        if size == "major_league":
            up = stand(length, 12 if big else 8, 0.5, 0.8, st.meta["top"] + 3.0, crowd, rng, fascia=True, steps=False)
            _place_stand(m, up, side, hx, hz, gap + st.meta["depth"] + 2.0, f"upper_{side}")
            depth[side] += 2.0 + up.meta["depth"]
            tops[side] = up.meta["top"]
            if side in "sn" and not indoor:
                roof = canopy(length, up.meta["depth"] + 2.0, up.meta["top"] + 5.0)
                _place_stand(m, roof, side, hx, hz, gap + st.meta["depth"] + 2.0, f"roof_{side}")
    reach_x = hx + gap + max(depth.get("w", 0.0), depth.get("e", 0.0))
    reach_z = hz + gap + max(depth.get("s", 0.0), depth.get("n", 0.0))
    if "s" in tops and size != "major_league" and (big or size == "small_league"):
        pb = press_box(10.0 if size == "small_league" else 7.0)
        top = tops["s"]
        legs = Mesh()
        for sx in (-1, 1):
            legs.merge(box(0.3, top, 0.3, "steel", center=(sx * 3.0, top / 2, 1.2)))
        pb.merge(legs.transformed(translate(0.0, -top, 0.0)))
        _put(m, pb, (0.0, top + 0.1, hz + gap + depth["s"] + 0.6), math.pi, "press_box")
    if indoor:
        x0, z0, x1, z1 = -reach_x - 3.0, -reach_z - 3.0, reach_x + 3.0, reach_z + 3.0
        hall_h = max([t for t in tops.values()] + [6.0]) + (9.0 if size == "major_league" else 6.0)
        _hall(m, rng, x0, z0, x1, z1, hall_h, 2)
        if size == "major_league":
            cube = Mesh()
            for k in range(4):
                face = Mesh()
                face.merge(box(8.0, 4.6, 0.3, "panel_dark", center=(0.0, 0.0, 3.0)))
                decal(face, (0.0, 0.0, 3.16), (1.0, 0.0, 0.0), 7.6, 4.2, "jumbotron")
                cube.merge(face.transformed(rot_y(k * math.pi / 2)))
            cube.merge(box(6.0, 4.6, 6.0, "panel_dark"))
            for sx in (-1, 1):
                cube.merge(box(0.08, hall_h - 15.0, 0.08, "steel", center=(sx * 2.0, (hall_h - 15.0) / 2 + 2.3, 0.0)))
            _put(m, cube, (0.0, 12.0, 0.0), 0.0, "centre_screen")
        else:
            _put(m, scoreboard(8.0, 3.6, hall_h - 7.0), (x0 + 0.4, 0.0), math.pi / 2, "scoreboard")
        return x0, z0, x1, z1
    x0, z0, x1, z1 = -reach_x - 4.0, -reach_z - 4.0, reach_x + 4.0, reach_z + 4.0
    if size == "school":
        if "e" not in depth:
            _put(m, scoreboard(8.0 if big else 4.0, 3.6 if big else 2.0, 3.0), (hx + 6.0 if big else hx + 2.0, 0.0),
                 -math.pi / 2, "scoreboard")
        for k, (sx, sz) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
            if big:
                x, z = sx * hx * 0.55, sz * (hz + gap + depth.get("s" if sz > 0 else "n", 0.0) + 1.5)
            else:
                x, z = sx * (hx + 2.5), sz * (hz + 2.5)
            _put(m, light_pole(18.0 if big else 10.0, 4 if big else 2), (x, z), _face(x, z, 0.0, 0.0), f"light_{k + 1}")
        fence = Mesh()
        _fence(fence, [(x0 + 1, z0 + 1), (x1 - 1, z0 + 1), (x1 - 1, z1 - 1), (x0 + 1, z1 - 1)], 1.8, gaps=())
        m.add("fence", fence)
        _gate(m, fence, x0 + 1, z1 - 1, x1 - 1)
        return x0, z0, x1, z1
    if size == "small_league":
        if "e" not in depth:
            _put(m, scoreboard(12.0, 5.0, 5.0), (hx + 8.0, 0.0), -math.pi / 2, "scoreboard")
        for k, (sx, sz) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
            x, z = sx * (hx * 0.7 if big else hx + 2.0), sz * (reach_z + 2.0)
            _put(m, floodlight(25.0 if big else 15.0), (x, z), _face(x, z, 0.0, 0.0), f"floodlight_{k + 1}")
        z1 += 8.0
        _put(m, ticket_booth(), (x0 + 8.0, z1 - 3.0), 0.0, "ticket_booth")
        _put(m, snack_stand(), (x1 - 10.0, reach_z + 3.5), 0.0, "snack_stand")
        fence = Mesh()
        _fence(fence, [(x0 + 1, z0 + 1), (x1 - 1, z0 + 1), (x1 - 1, z1 - 1), (x0 + 1, z1 - 1)], 2.4)
        m.add("fence", fence)
        _gate(m, fence, x0 + 1, z1 - 1, x1 - 1)
        return x0, z0, x1, z1
    # major league: screens, masts, adverts and a name board
    boards = Mesh()
    for (a, b) in (((-hx, hz), (hx, hz)), ((hx, -hz), (-hx, -hz)), ((-hx, -hz), (-hx, hz)), ((hx, hz), (hx, -hz))):
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        k = max(1, int(ln // 8))
        for i in range(k):
            p = (a[0] + (b[0] - a[0]) * (i + 0.5) / k, a[1] + (b[1] - a[1]) * (i + 0.5) / k)
            boards.merge(box(ln / k - 0.2, 0.9, 0.2, "panel_dark").transformed(
                translate(p[0], 0.45, p[1]), rot_y(math.atan2(-(b[1] - a[1]), b[0] - a[0]))))
            d = (-(b[1] - a[1]) / ln, (b[0] - a[0]) / ln)
            if d[0] * p[0] + d[1] * p[1] > 0:
                d = (-d[0], -d[1])                                # towards the pitch
            centre = (p[0] + d[0] * 0.11, 0.45, p[1] + d[1] * 0.11)
            decal(boards, centre, (d[1], 0.0, -d[0]), ln / k - 0.4, 0.8, "ad_board", TX.AD_BANDS[int(rng.randrange(4))])
    m.add("ad_boards", boards)
    for k, sx in enumerate((-1, 1)):
        x, z = sx * (hx + gap + 6.0), -sx * (hz + gap + 6.0)
        _put(m, big_screen(20.0, 11.0, max(tops.values()) - 4.0), (x, z), _face(x, z, 0.0, 0.0), f"big_screen_{k + 1}")
    for k, (sx, sz) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        x, z = sx * (reach_x + 3.0), sz * (reach_z + 3.0)
        if not big:
            continue
        _put(m, floodlight(45.0), (x, z), _face(x, z, 0.0, 0.0), f"floodlight_{k + 1}")
    sign = Mesh()
    zs = hz + gap + depth["s"] + 0.3
    sign.merge(box(30.0, 5.0, 0.4, "panel_dark", center=(0.0, tops["s"] - 3.0, zs - 0.1)))
    band = {"baseball": 1, "track": 0}.get(variant, 3)
    decal(sign, (0.0, tops["s"] - 3.0, zs + 0.11), (1.0, 0.0, 0.0), 29.0, 4.6, "stadium_sign", TX.SIGN_BANDS[band])
    m.add("name_board", sign)
    for k, sx in enumerate((-1, 1)):
        _put(m, ticket_booth(), (sx * 12.0, reach_z + 4.0), 0.0, f"ticket_booth_{k + 1}")
        _put(m, snack_stand(), (sx * 30.0, reach_z + 5.0), 0.0, f"snack_stand_{k + 1}")
    return x0 - 4.0, z0 - 4.0, x1 + 4.0, z1 + 12.0


def _gate(m, fence, x0, z, x1):
    """Cut a 4 m gate into the fence's south side (its middle), with posts."""
    gx = (x0 + x1) / 2
    keep = []
    for t in fence.tris:
        xs = [p[0] for p in t[:3]]
        zs = [p[2] for p in t[:3]]
        if t[6] == "chainlink" and all(abs(zz - z) < 0.05 for zz in zs) and gx - 2.0 < sum(xs) / 3 < gx + 2.0:
            continue
        keep.append(t)
    fence.tris = keep
    for sx in (-1, 1):
        fence.merge(box(0.12, 2.6, 0.12, "galvanised", center=(gx + sx * 2.0, 1.3, z)))


def _hall(m, rng, x0, z0, x1, z1, height, band):
    """An arena or pool hall round the rect: clad walls with a band of high
    windows, a doorway with the ground's name over it in the middle of the
    south wall, a flat roof on trusses with lights under it."""
    g = Mesh()
    door = 6.0
    cx = (x0 + x1) / 2
    win0, win1 = height - 4.0, height - 1.0
    for a, b in (((x0, z0), (x1, z0)), ((x1, z0), (x1, z1)), ((x1, z1), (x0, z1)), ((x0, z1), (x0, z0))):
        parts = [(a, b)]
        if a[1] == z1 and b[1] == z1:
            parts = [((x1, z1), (cx + door / 2, z1)), ((cx - door / 2, z1), (x0, z1))]
            for y0, y1 in ((3.5, height),):
                wall((cx + door / 2, z1), (cx - door / 2, z1), y0, y1, "cladding", (4.0, 3.0), outside=(cx, z1 + 1),
                     mesh=g)
                wall((cx + door / 2, z1), (cx - door / 2, z1), y0, y1, "panel_dark", 3.0, outside=(cx, z1 - 1), mesh=g)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        out = (mid[0] + (1 if mid[0] >= x1 - 0.01 else -1 if mid[0] <= x0 + 0.01 else 0) * 5,
               mid[1] + (1 if mid[1] >= z1 - 0.01 else -1 if mid[1] <= z0 + 0.01 else 0) * 5)
        inn = (cx, (z0 + z1) / 2)
        for p, q in parts:
            for y0, y1, mo, mi in ((0.0, win0, "cladding", "panel_dark"), (win0, win1, "glass", "glass"),
                                   (win1, height, "cladding", "panel_dark")):
                wall(p, q, y0, y1, mo, (4.0, 3.0) if mo == "cladding" else 4.0, outside=out, mesh=g)
                wall(p, q, y0, y1, mi, 3.0 if mi != "glass" else 4.0, outside=inn, mesh=g)
    if band is not None:
        decal(g, (cx, 5.2, z1 + 0.05), (1.0, 0.0, 0.0), 14.0, 3.0, "stadium_sign", TX.SIGN_BANDS[band])
    g.merge(box(door + 3.0, 0.2, 3.0, "roof_metal", center=(cx, 3.6, z1 + 1.5)))
    m.add("hall", g)
    roof = Mesh()
    flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], height, "roof_metal", 4.0, mesh=roof)
    flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], height - 0.05, "panel_dark", 4.0, up=False, mesh=roof)
    nx = max(2, int((x1 - x0) // 8))
    for i in range(1, nx):
        x = x0 + i * (x1 - x0) / nx
        roof.merge(box(0.3, 1.6, z1 - z0, "steel", center=(x, height - 0.9, (z0 + z1) / 2), top=(1.0, 1.0)))
        for j in range(1, max(2, int((z1 - z0) // 8))):
            z = z0 + j * (z1 - z0) / max(2, int((z1 - z0) // 8))
            roof.merge(box(1.2, 0.2, 1.2, {"bottom": "light_panel", "default": "gunmetal"}, center=(x, height - 1.8,
                                                                                                    z)))
    m.add("roof", roof)
    asm.box_collider(m, "hall", (x0 - 0.2, 0.0, z0 - 0.2), (x1 + 0.2, height, z0))
    asm.box_collider(m, "hall", (x0 - 0.2, 0.0, z0), (x0, height, z1))
    asm.box_collider(m, "hall", (x1, 0.0, z0), (x1 + 0.2, height, z1))
    asm.box_collider(m, "hall", (x0, 0.0, z1), (cx - door / 2, height, z1 + 0.2))
    asm.box_collider(m, "hall", (cx + door / 2, 0.0, z1), (x1, height, z1 + 0.2))
    asm.box_collider(m, "roof", (x0, height - 0.05, z0), (x1, height + 0.1, z1))


# --------------------------------------------------------------------------- the playing areas

FOOTBALL_L, FOOTBALL_W, GOAL_LINE = 109.73, 48.77, 45.72
HASHES = {"school": 8.13, "small_league": 6.1, "major_league": 2.82}


def _american_football(m, rng, size, surface=True, decals=True):
    """An American football field: 120 yards with the end zones, a line every
    5 yards, hash marks every yard (high school, college or pro spacing),
    the yard numbers, a crest at midfield, goal posts on the end lines and
    benches along the sidelines."""
    L, Wd = FOOTBALL_L, FOOTBALL_W
    hx, hz = L / 2 + 8.0, Wd / 2 + 7.0
    if surface:
        s = Mesh()
        _rect(s, -hx, -hz, hx, hz, SY, "turf", 9.144)
        m.add("pitch", s)
    g = Mesh()
    _box_lines(g, -L / 2, -Wd / 2, L / 2, Wd / 2, 0.2)
    for k in range(21):
        x = -GOAL_LINE + k * 4.572
        _line(g, (x, -Wd / 2), (x, Wd / 2), 0.2 if k in (0, 20) else 0.1)
    hs = HASHES[size]
    for k in range(1, 100):
        if k % 5:
            x = -GOAL_LINE + k * 0.9144
            for z in (-hs, hs):
                _line(g, (x, z - 0.3), (x, z + 0.3), 0.1)
            for sz in (-1, 1):
                _line(g, (x, sz * (Wd / 2 - 0.1)), (x, sz * (Wd / 2 - 0.7)), 0.1)
    for sx in (-1, 1):                     # the try lines
        _line(g, (sx * (GOAL_LINE - 2.74), -0.5), (sx * (GOAL_LINE - 2.74), 0.5), 0.1)
    if decals:
        for k in range(1, 10):
            yard = 10 * min(k, 10 - k)
            x = -GOAL_LINE + k * 9.144
            band = TX.NUMBER_BANDS[yard // 10 - 1]
            _ground_decal(g, x, Wd / 2 - 10.0, 2.4, 1.83, "yard_numbers", band, 1)
            _ground_decal(g, x, -(Wd / 2 - 10.0), 2.4, 1.83, "yard_numbers", band, -1)
        _ground_decal(g, 0.0, 0.0, 9.0, 9.0, "team_crest", TX.CREST_QUADS[int(rng.randrange(4))])
    m.add("lines", g)
    width, top = (7.07, 7.0) if size == "school" else (5.64, 9.0 if size == "small_league" else 10.5)
    for sx in (-1, 1):
        _put(m, uprights(width, top), (sx * L / 2, 0.0), -sx * math.pi / 2, f"goal_posts_{'e' if sx > 0 else 'w'}")
    for k, x in enumerate((-10.0, 0.0, 10.0)):
        _put(m, team_bench(8.0), (x, Wd / 2 + 4.5), math.pi, f"home_bench_{k + 1}")
        _put(m, team_bench(8.0), (x, -(Wd / 2 + 4.5)), 0.0, f"away_bench_{k + 1}")
    return hx, hz


SOCCER = {"school": (91.0, 55.0), "small_league": (100.0, 64.0), "major_league": (105.0, 68.0)}


def _soccer(m, rng, size, surface=True, L=None, Wd=None, mat=W, edges=True, extras=True, part="lines"):
    """A soccer pitch: touch and goal lines, the halfway line, the centre
    circle, the penalty and goal areas with their spots and arcs, corner
    arcs, goals and corner flags."""
    if L is None:
        L, Wd = SOCCER[size]
    hx, hz = L / 2 + 6.0, Wd / 2 + 6.0
    if surface:
        s = Mesh()
        _rect(s, -hx, -hz, hx, hz, SY, "turf", 10.0)
        m.add("pitch", s)
    g = Mesh()
    w = 0.12
    if edges:
        _box_lines(g, -L / 2, -Wd / 2, L / 2, Wd / 2, w, mat)
    y = LY + (0.0 if edges else 0.003)
    _line(g, (0.0, -Wd / 2), (0.0, Wd / 2), w, mat, y)
    _arc(g, 0.0, 0.0, 9.15, 0.0, 2 * math.pi, w, mat, y)
    _disc(g, 0.0, 0.0, 0.15, mat, y + 0.001)
    pa_w = min(40.32, Wd - 4.0) / 2
    phi = math.acos(5.5 / 9.15)
    for sx in (-1, 1):
        gx = sx * L / 2
        _path(g, [(gx, -pa_w), (gx - sx * 16.5, -pa_w), (gx - sx * 16.5, pa_w), (gx, pa_w)], w, mat, y)
        _path(g, [(gx, -9.16), (gx - sx * 5.5, -9.16), (gx - sx * 5.5, 9.16), (gx, 9.16)], w, mat, y)
        _disc(g, gx - sx * 11.0, 0.0, 0.15, mat, y + 0.001)
        a = math.pi if sx > 0 else 0.0
        _arc(g, gx - sx * 11.0, 0.0, 9.15, a - phi, a + phi, w, mat, y)
        if edges:
            for sz in (-1, 1):
                a0 = math.atan2(-sz, -sx)
                _arc(g, gx, sz * Wd / 2, 1.0, a0 - math.pi / 4, a0 + math.pi / 4, w, mat, y)
        _put(m, soccer_goal(7.32, 2.44, 1.6), (gx, 0.0), -sx * math.pi / 2, f"goal_{'e' if sx > 0 else 'w'}")
        if extras:
            for sz in (-1, 1):
                _put(m, corner_flag(), (gx, sz * Wd / 2), 0.0,
                     f"corner_flag_{'e' if sx > 0 else 'w'}{'s' if sz > 0 else 'n'}")
    if extras:
        for k, x in enumerate((-6.0, 6.0)):
            _put(m, team_bench(6.0, True), (x, Wd / 2 + 4.0), math.pi, f"bench_{k + 1}")
    if part in m.parts:
        m.parts[part].mesh.merge(g)
    else:
        m.add(part, g)
    return hx, hz


TRACK_STRAIGHT, TRACK_R, LANE = 84.39, 36.5, 1.22


def _track(m, rng, lanes, infield=True, events="all"):
    """A 400 m running track: two 84.39 m straights and two bends of inner
    radius 36.5 m, `lanes` lanes of 1.22 m, the finish line, hurdles out on
    the home straight, and in the infield (turf) a long jump, a high jump
    and (events="all") a shot put circle."""
    hs, R = TRACK_STRAIGHT / 2, TRACK_R
    Ro = R + lanes * LANE
    t = Mesh()
    for sz in (-1, 1):
        _rect(t, -hs, min(sz * R, sz * (Ro + 1.0)), hs, max(sz * R, sz * (Ro + 1.0)), SY, "track_red", 2.0)
    seg = 32
    for cx, a0 in ((hs, -math.pi / 2), (-hs, math.pi / 2)):
        inner, outer = arc(cx, 0.0, R, a0, a0 + math.pi, seg), arc(cx, 0.0, Ro + 1.0, a0, a0 + math.pi, seg)
        for i in range(seg):
            flat_poly([inner[i], outer[i], outer[i + 1], inner[i + 1]], SY, "track_red", 2.0, mesh=t)
    m.add("track", t)
    g = Mesh()
    for i in range(lanes + 1):
        r = R + i * LANE
        w = 0.1 if i == 0 else 0.05
        for sz in (-1, 1):
            _line(g, (-hs, sz * r), (hs, sz * r), w)
        _arc(g, hs, 0.0, r, -math.pi / 2, math.pi / 2, w)
        _arc(g, -hs, 0.0, r, math.pi / 2, 1.5 * math.pi, w)
    _line(g, (hs, R), (hs, Ro), 0.1)
    for i in range(lanes):          # staggered 400 m starts on the bend
        a = math.pi / 2 - (i * 7.04) / (R + (i + 0.5) * LANE)
        r0, r1 = R + i * LANE, R + (i + 1) * LANE
        _line(g, (hs + r0 * math.cos(a), r0 * math.sin(a)), (hs + r1 * math.cos(a), r1 * math.sin(a)), 0.05)
    if infield:
        s = Mesh()
        flat_poly(_stadium(hs, R, 24), SY, "turf", 9.144, mesh=s)
        m.add("infield", s)
    if events:
        lj = Mesh()
        zr = -(R - 4.0)
        _rect(lj, -30.0, zr - 0.61, 10.0, zr + 0.61, SY + 0.004, "track_red", 2.0)
        _rect(lj, 11.0, zr - 1.4, 20.0, zr + 1.4, SY + 0.004, "beach_sand", 3.0)
        _line(lj, (10.0, zr - 0.61), (10.0, zr + 0.61), 0.2)
        m.add("long_jump", lj)
        _put(m, high_jump(), (-(hs + 22.0), 0.0), math.pi / 2, "high_jump")
        hj = Mesh()
        flat_poly([(-(hs + 22.0) + 1.0, -8.0), (-(hs + 8.0), -8.0), (-(hs + 8.0), 8.0), (-(hs + 22.0) + 1.0, 8.0)],
                  SY + 0.004, "track_red", 2.0, mesh=hj)
        m.add("high_jump_fan", hj)
        if events == "all":
            sp = Mesh()
            cx = hs + 3.0
            _disc(sp, cx, 0.0, 1.2, "concrete", SY + 0.004, 20)
            _arc(sp, cx, 0.0, 1.0675, 0.0, 2 * math.pi, 0.05)
            for a in (-0.305, 0.305):
                _line(sp, (cx + 1.07 * math.cos(a), 1.07 * math.sin(a)), (cx + 22.0 * math.cos(a), 22.0 * math.sin(a)),
                      0.05)
            m.add("shot_put", sp)
            for i in range(min(lanes, 8)):
                for k in range(8):
                    _put(m, hurdle(), (hs - 13.0 - 8.5 * k, R + (i + 0.5) * LANE), -math.pi / 2,
                         f"hurdle_{i + 1}_{k + 1}")
    m.add("track_lines", g)
    return hs + Ro + 2.0, Ro + 2.0


def _school_field(m, rng, size, decals=True):
    """A high school's field: the track round an American football field
    with soccer goals under the goal posts and the soccer lines in yellow."""
    lanes = {"school": 6, "small_league": 8, "major_league": 8}[size]
    hx, hz = _track(m, rng, lanes, events="jumps")
    _american_football(m, rng, size, surface=False, decals=decals)
    _soccer(m, rng, size, surface=False, L=FOOTBALL_L, Wd=FOOTBALL_W, mat=YELLOW, edges=False, extras=False,
            part="soccer_lines")
    return hx, hz


BASEBALL = {"school": (91.0, 110.0, 10.0), "small_league": (100.0, 120.0, 15.0), "major_league": (101.0, 122.0, 25.0)}


def _baseball(m, rng, size, crowd):
    """A baseball park with home plate at the origin and centre field
    towards -z: bases 27.43 m apart, the mound, the infield's dirt and grass,
    foul lines, batter's boxes, a warning track, the outfield wall with foul
    poles, dugouts, a backstop, and stands along the lines and behind home."""
    B, lines_d, centre_d, pole_h = 27.43, *BASEBALL[size]
    r2 = math.sqrt(0.5)
    d_r, d_l = (r2, -r2), (-r2, -r2)              # down the first and third base lines
    n_r, n_l = (r2, r2), (-r2, r2)                # out of play, beside them

    def fence_d(theta):
        t = theta / (math.pi / 4)
        return lines_d + (centre_d - lines_d) * (1 - t * t)

    fpts = [(fence_d(th) * math.sin(th), -fence_d(th) * math.cos(th))
            for th in [-math.pi / 4 + i * (math.pi / 2) / 40 for i in range(41)]]
    e_l, e_r = fpts[0], fpts[-1]
    foul = 16.0
    back = arc(0.0, 0.0, 18.0, math.pi / 4, 3 * math.pi / 4, 12)
    poly = back + [(e_l[0] + n_l[0] * foul, e_l[1] + n_l[1] * foul)] + fpts + [(e_r[0] + n_r[0] * foul,
                                                                                e_r[1] + n_r[1] * foul)]
    s = Mesh()
    flat_poly(poly, SY, "turf", 8.0, mesh=s)
    for a, b in zip(fpts, fpts[1:]):
        pa = (a[0] * (1 - 4.6 / math.hypot(*a)), a[1] * (1 - 4.6 / math.hypot(*a)))
        pb = (b[0] * (1 - 4.6 / math.hypot(*b)), b[1] * (1 - 4.6 / math.hypot(*b)))
        flat_poly([pa, a, b, pb], SY + 0.004, "infield_dirt", 3.0, mesh=s)
    P = (0.0, -18.44)
    t_hit = 13.04 + math.sqrt(13.04 ** 2 - (18.44 ** 2 - 29.0 ** 2))
    pr, pl = (d_r[0] * t_hit, d_r[1] * t_hit), (d_l[0] * t_hit, d_l[1] * t_hit)
    ar, al = math.atan2(pr[1] - P[1], pr[0]), math.atan2(pl[1] - P[1], pl[0])
    if al > ar:
        al -= 2 * math.pi
    dirt = [(0.0, 0.0), pr] + arc(P[0], P[1], 29.0, ar, al, 20)[1:-1] + [pl]
    flat_poly(dirt, SY + 0.004, "infield_dirt", 3.0, mesh=s)
    home, first, second, third = (0.0, 0.0), (B * r2, -B * r2), (0.0, -2 * B * r2), (-B * r2, -B * r2)
    cen = (0.0, -B * r2)
    grass = [(cen[0] + (p[0] - cen[0]) * 0.8, cen[1] + (p[1] - cen[1]) * 0.8) for p in (home, first, second, third)]
    flat_poly(grass, SY + 0.008, "turf", 8.0, mesh=s)
    _disc(s, 0.0, 0.0, 4.0, "infield_dirt", SY + 0.012, 20)
    for p in (first, second, third):
        _disc(s, p[0], p[1], 2.0, "infield_dirt", SY + 0.012, 12)
    m.add("pitch", s)
    g = Mesh()
    for d, e in ((d_r, e_r), (d_l, e_l)):
        _line(g, (d[0] * 0.3, d[1] * 0.3), e, 0.1)
    for sx in (-1, 1):
        _box_lines(g, sx * 1.07 - 0.61, -0.91, sx * 1.07 + 0.61, 0.91, 0.08)
    _path(g, [(-0.55, 0.91), (-0.55, 3.35), (0.55, 3.35), (0.55, 0.91)], 0.08)
    flat_poly([(-0.216, -0.216), (0.216, -0.216), (0.216, 0.0), (0.0, 0.216), (-0.216, 0.0)], LY + 0.002, W, mesh=g)
    m.add("lines", g)
    mound = cylinder(2.74, 0.8, 0.25, "infield_dirt", 16, center=(P[0], SY + 0.125, P[1]))
    mound.merge(box(0.61, 0.03, 0.15, W, center=(P[0], SY + 0.26, P[1])))
    m.add("mound", mound)
    for name, p in (("first_base", first), ("second_base", second), ("third_base", third)):
        _put(m, base_bag(), (p[0], SY, p[1]), math.pi / 4, name)
    wallm = Mesh()
    h = 2.4
    for a, b in zip(fpts, fpts[1:]):
        if size == "school":
            _tiled(wallm, (a[0], 0.0, a[1]), (b[0], 0.0, b[1]), (a[0], h, a[1]), "chainlink", (2.0, h), two=True)
        else:
            wall(a, b, 0.0, h, "padding", (2.0, h), outside=(0.0, 0.0), mesh=wallm)
            wall(a, b, 0.0, h, "cladding", (4.0, h), outside=(a[0] * 2, a[1] * 2), mesh=wallm)
        wallm.merge(box(math.hypot(b[0] - a[0], b[1] - a[1]) + 0.05, 0.08, 0.3, YELLOW).transformed(
            translate((a[0] + b[0]) / 2, h, (a[1] + b[1]) / 2), rot_y(math.atan2(-(b[1] - a[1]), b[0] - a[0]))))
    side = [(e_r[0] + n_r[0] * foul, e_r[1] + n_r[1] * foul)] + back + [(e_l[0] + n_l[0] * foul,
                                                                         e_l[1] + n_l[1] * foul)]
    _fence(wallm, side[:1] + [e_r], 1.2, closed=False)
    _fence(wallm, [e_l] + side[-1:], 1.2, closed=False)
    _fence(wallm, [side[0], back[0]], 1.2, closed=False)
    _fence(wallm, [back[-1], side[-1]], 1.2, closed=False)
    _fence(wallm, back, 6.0 if size == "school" else 4.0, "netting" if size != "school" else "chainlink", closed=False)
    m.add("walls", wallm)
    for e, nm in ((e_l, "foul_pole_l"), (e_r, "foul_pole_r")):
        _put(m, foul_pole(pole_h), e, _face(e[0], e[1], 0.0, 0.0), nm)
    for d, n_, nm in ((d_r, n_r, "dugout_1b"), (d_l, n_l, "dugout_3b")):
        p = (d[0] * 22.0 + n_[0] * 11.0, d[1] * 22.0 + n_[1] * 11.0)
        _put(m, dugout(12.0), p, math.atan2(-n_[0], -n_[1]), nm)
    tops = []
    stands = []
    if size == "school":
        for d, n_, nm in ((d_r, n_r, "stand_1b"), (d_l, n_l, "stand_3b")):
            stands.append((stand(16.0, 6, 0.4, 0.75, 0.0, crowd, rng, bleacher=True), d, n_, 18.0, 18.0, nm))
    else:
        rows = 12 if size == "small_league" else 20
        base = 0.4 if size == "small_league" else 1.0
        for d, n_, nm in ((d_r, n_r, "stand_1b"), (d_l, n_l, "stand_3b")):
            stands.append((stand(40.0, rows, 0.4, 0.8, base, crowd, rng), d, n_, 40.0, 18.0, nm))
        stands.append((stand(30.0, rows, 0.4, 0.8, base, crowd, rng), (0.0, 0.0), (0.0, 1.0), 0.0, 21.0, "stand_home"))
    for st, d, n_, along, off, nm in stands:
        p = (d[0] * along + n_[0] * off, d[1] * along + n_[1] * off)
        _put(m, st, p, math.atan2(-n_[0], -n_[1]), nm)
        tops.append(st.meta["top"])
        if size == "major_league":
            up = stand(st.meta["length"], 12, 0.5, 0.8, st.meta["top"] + 3.0, crowd, rng, fascia=True, steps=False)
            off2 = off + st.meta["depth"] + 2.0
            _put(m, up, (d[0] * along + n_[0] * off2, d[1] * along + n_[1] * off2), math.atan2(-n_[0], -n_[1]),
                 nm.replace("stand", "upper"))
            tops.append(up.meta["top"])
    zc = -centre_d
    if size == "major_league":
        bl = stand(50.0, 10, 0.4, 0.8, 0.6, crowd, rng)
        _put(m, bl, (0.0, zc - 6.0), 0.0, "bleachers_outfield")
        _put(m, big_screen(24.0, 12.0, bl.meta["top"] + 2.0), (0.0, zc - 6.0 - bl.meta["depth"] - 3.0), 0.0,
             "big_screen")
        lights = [(sx * 70.0, 30.0) for sx in (-1, 1)] + [(sx * 95.0, -70.0) for sx in (-1, 1)] + \
                 [(sx * 45.0, zc - 30.0) for sx in (-1, 1)]
        for k, (x, z) in enumerate(lights):
            _put(m, floodlight(45.0), (x, z), _face(x, z, 0.0, -50.0), f"floodlight_{k + 1}")
    else:
        _put(m, scoreboard(10.0 if size == "small_league" else 8.0, 4.0, 4.0), (0.0, zc - 8.0), 0.0, "scoreboard")
        if size == "small_league":
            lights = [(sx * 55.0, 25.0) for sx in (-1, 1)] + [(sx * 80.0, -60.0) for sx in (-1, 1)]
            for k, (x, z) in enumerate(lights):
                _put(m, floodlight(30.0), (x, z), _face(x, z, 0.0, -50.0), f"floodlight_{k + 1}")
            _put(m, ticket_booth(), (-10.0, 42.0), 0.0, "ticket_booth")
            _put(m, snack_stand(), (12.0, 42.0), 0.0, "snack_stand")
        else:
            for k, (x, z) in enumerate(((-40.0, 8.0), (40.0, 8.0), (-70.0, -60.0), (70.0, -60.0))):
                _put(m, light_pole(20.0, 4), (x, z), _face(x, z, 0.0, -45.0), f"light_{k + 1}")
    return None


RINK = {"school": (56.0, 26.0, 7.0), "small_league": (60.0, 30.0, 8.5), "major_league": (60.96, 25.9, 8.53)}


def _rink_half_width(L, Wd, r, x):
    ax = abs(x) - (L / 2 - r)
    return Wd / 2 if ax <= 0 else Wd / 2 - r + math.sqrt(max(0.0, r * r - ax * ax))


def _hockey(m, rng, size, indoor):
    """An ice rink: rounded boards with adverts, glass above them, the red
    centre line, blue lines, goal lines, the faceoff circles and spots,
    creases, goals, team benches and penalty boxes."""
    L, Wd, r = RINK[size]
    outline = _rounded(L / 2, Wd / 2, r, 8)
    s = Mesh()
    flat_poly(outline, SY, "rink_ice", 6.0, mesh=s)
    m.add("ice", s)
    g = Mesh()
    _line(g, (0.0, -Wd / 2), (0.0, Wd / 2), 0.3, "paint_red")
    for sx in (-1, 1):
        _line(g, (sx * 7.62, -Wd / 2), (sx * 7.62, Wd / 2), 0.3, "plastic_blue")
        gx = sx * (L / 2 - 3.35)
        hw = _rink_half_width(L, Wd, r, gx)
        _line(g, (gx, -hw), (gx, hw), 0.05, "paint_red")
        a = math.pi / 2 if sx < 0 else -math.pi / 2
        flat_poly(arc(gx, 0.0, 1.83, a, a + math.pi, 10), LY - 0.004, "plastic_blue", mesh=g)
        _arc(g, gx, 0.0, 1.83, a, a + math.pi, 0.05, "paint_red")
        for sz in (-1, 1):
            fx = sx * (L / 2 - 3.35 - 6.1)
            _arc(g, fx, sz * 6.71, 4.57, 0.0, 2 * math.pi, 0.05, "paint_red")
            _disc(g, fx, sz * 6.71, 0.3, "paint_red")
            _disc(g, sx * 6.1, sz * 6.71, 0.3, "paint_red")
        _put(m, hockey_goal(), (gx, SY), -sx * math.pi / 2, f"goal_{'e' if sx > 0 else 'w'}")
    _arc(g, 0.0, 0.0, 4.57, 0.0, 2 * math.pi, 0.05, "plastic_blue")
    _disc(g, 0.0, 0.0, 0.15, "plastic_blue")
    m.add("lines", g)
    b = Mesh()
    for a, c in zip(outline, outline[1:] + outline[:1]):
        mx = (a[0] + c[0]) / 2
        wall(a, c, 0.0, 1.07, "rink_boards", (4.0, 1.07), outside=(0.0, 0.0), mesh=b)
        wall(a, c, 0.0, 1.07, W, 2.0, outside=(a[0] * 2, a[1] * 2), mesh=b)
        gh = 2.4 if abs(mx) > L / 2 - r else 1.5
        wall(a, c, 1.07, 1.07 + gh, "glass", None, outside=(0.0, 0.0), mesh=b)
        wall(a, c, 1.07, 1.07 + gh, "glass", None, outside=(a[0] * 2, a[1] * 2), mesh=b)
        b.merge(box(math.hypot(c[0] - a[0], c[1] - a[1]) + 0.02, 0.06, 0.2, "plastic_grey").transformed(
            translate(mx, 1.07, (a[1] + c[1]) / 2), rot_y(math.atan2(-(c[1] - a[1]), c[0] - a[0]))))
    m.add("boards", b)
    for k, x in enumerate((-8.0, 8.0)):
        _put(m, team_bench(7.0), (x, Wd / 2 + 1.4), math.pi, f"bench_{k + 1}")
    for k, x in enumerate((-2.5, 2.5)):
        _put(m, team_bench(3.0), (x, -(Wd / 2 + 1.4)), 0.0, f"penalty_box_{k + 1}")
    floor = Mesh()
    _rect(floor, -(L / 2 + 4.0), -(Wd / 2 + 4.0), L / 2 + 4.0, Wd / 2 + 4.0, SY - 0.01,
          "concrete" if indoor else "asphalt", 2.0)
    m.add("surround", floor)
    return L / 2 + 4.0, Wd / 2 + 4.0


def _tennis(m, rng, size):
    """Tennis: a court of 23.77 x 10.97 m (singles and doubles lines) in a
    36.6 x 18.3 m surround, the net, an umpire's chair, benches; two courts
    side by side at a school, hard courts or clay, a high fence."""
    n = 2 if size == "school" else 1
    court, run = {"school": ("court_blue", "court_green"), "small_league": ("clay_court", "clay_court"),
                  "major_league": ("court_blue", "court_green")}[size]
    hx, hz = 18.29, n * 18.29 / 2
    s = Mesh()
    _rect(s, -hx, -hz, hx, hz, SY, run, 3.0)
    g = Mesh()
    for i in range(n):
        zc = (i - (n - 1) / 2) * 18.29
        if court != run:
            _rect(s, -11.885, zc - 5.485, 11.885, zc + 5.485, SY + 0.004, court, 3.0)
        for sx in (-1, 1):
            _line(g, (sx * 11.885, zc - 5.535), (sx * 11.885, zc + 5.535), 0.1)
            _line(g, (sx * 11.885, zc - 0.05), (sx * 11.785, zc - 0.05), 0.05)
            _line(g, (sx * 6.40, zc - 4.115), (sx * 6.40, zc + 4.115), 0.05)
        for z in (5.485, 4.115):
            for sz in (-1, 1):
                _line(g, (-11.885, zc + sz * z), (11.885, zc + sz * z), 0.05)
        _line(g, (-6.40, zc), (6.40, zc), 0.05)
        _put(m, tennis_net(12.8), (0.0, SY, zc), 0.0, f"net_{i + 1}")
        if i == 0:
            _put(m, umpire_chair(), (0.0, zc - 7.3), 0.0, "umpire_chair")
        for k, x in enumerate((-2.0, 2.0)):
            _put(m, team_bench(2.0), (x, zc + 7.6 if n == 1 else zc + (7.6 if i else -7.6)),
                 math.pi if (n == 1 or i) else 0.0, f"bench_{i + 1}_{k + 1}")
    m.add("pitch", s)
    m.add("lines", g)
    if size != "major_league":
        f = Mesh()
        _fence(f, [(-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)], 3.0)
        _gate(m, f, -hx, hz, hx)
        m.add("court_fence", f)
    return hx, hz


def _volleyball(m, rng, size, indoor):
    """Volleyball: indoors an 18 x 9 m court with attack lines in a free
    zone; outdoors a 16 x 8 m sand court with strap lines and timber edging."""
    if indoor:
        L, Wd, free = 18.0, 9.0, {"school": 3.0, "small_league": 5.0, "major_league": 6.5}[size]
        court, run, lm = ("gym_floor", "gym_floor", W) if size == "school" else ("court_blue", "court_green", W)
    else:
        L, Wd, free = 16.0, 8.0, 3.0
        court, run, lm = "beach_sand", "beach_sand", "cloth_blue"
    hx, hz = L / 2 + free, Wd / 2 + free
    s = Mesh()
    _rect(s, -hx, -hz, hx, hz, SY, run, 3.0)
    if court != run:
        _rect(s, -L / 2, -Wd / 2, L / 2, Wd / 2, SY + 0.004, court, 3.0)
    m.add("pitch", s)
    g = Mesh()
    _box_lines(g, -L / 2, -Wd / 2, L / 2, Wd / 2, 0.05, lm)
    if indoor:
        _line(g, (0.0, -Wd / 2), (0.0, Wd / 2), 0.05, lm)
        for sx in (-1, 1):
            _line(g, (sx * 3.0, -Wd / 2), (sx * 3.0, Wd / 2), 0.05, lm)
    else:
        e = Mesh()
        for (sx_, sz_, x, z) in ((2 * hx, 0.15, 0.0, -hz), (2 * hx, 0.15, 0.0, hz), (0.15, 2 * hz, -hx, 0.0),
                                 (0.15, 2 * hz, hx, 0.0)):
            e.merge(box(sx_, 0.2, sz_, "oak", center=(x, 0.1, z)))
        m.add("edging", e)
    m.add("lines", g)
    _put(m, volleyball_net(Wd + 2.0, 2.43), (0.0, SY, 0.0), 0.0, "net")
    _put(m, umpire_chair(1.5), (0.0, -(Wd / 2 + 1.8)), 0.0, "referee_stand")
    for k, x in enumerate((-5.0, 5.0)):
        _put(m, team_bench(3.0), (x, Wd / 2 + free - 1.0), math.pi, f"bench_{k + 1}")
    return hx, hz


def _basketball(m, rng, size, indoor):
    """Basketball: a 28 x 15 m court (25.6 x 15.24 at a school), the centre
    circle, the keys, free-throw circles, three-point lines, restricted
    areas, hoops on padded posts and benches."""
    L, Wd = (25.6, 15.24) if size == "school" else (28.0, 15.0)
    r3, key_w = (6.02, 3.66) if size == "school" else (6.75, 4.9)
    hx, hz = L / 2 + 3.0, Wd / 2 + 3.0
    court, run, key = ("gym_floor", "gym_floor", "court_blue") if indoor else ("court_blue", "court_green",
                                                                               "court_green")
    s = Mesh()
    _rect(s, -hx, -hz, hx, hz, SY, run, 3.0)
    if court != run:
        _rect(s, -L / 2, -Wd / 2, L / 2, Wd / 2, SY + 0.004, court, 3.0)
    g = Mesh()
    _box_lines(g, -L / 2, -Wd / 2, L / 2, Wd / 2, 0.05)
    _line(g, (0.0, -Wd / 2), (0.0, Wd / 2), 0.05)
    _arc(g, 0.0, 0.0, 1.8, 0.0, 2 * math.pi, 0.05)
    zc = Wd / 2 - 0.9
    for sx in (-1, 1):
        bx = sx * (L / 2 - 1.575)
        ft = sx * (L / 2 - 5.8)
        _rect(g, min(sx * L / 2, ft), -key_w / 2, max(sx * L / 2, ft), key_w / 2, LY - 0.004, key)
        _path(g, [(sx * L / 2, -key_w / 2), (ft, -key_w / 2), (ft, key_w / 2), (sx * L / 2, key_w / 2)], 0.05)
        _arc(g, ft, 0.0, 1.8, 0.0, 2 * math.pi, 0.05)
        a = math.pi if sx > 0 else 0.0
        _arc(g, bx, 0.0, 1.25, a - math.pi / 2, a + math.pi / 2, 0.05)
        if r3 > zc:
            dx = math.sqrt(r3 * r3 - zc * zc)
            phi = math.atan2(zc, dx)
            for sz in (-1, 1):
                _line(g, (sx * L / 2, sz * zc), (bx - sx * dx, sz * zc), 0.05)
        else:
            phi = math.pi / 2
        _arc(g, bx, 0.0, r3, a - phi, a + phi, 0.05)
        _put(m, basketball_hoop(), (sx * L / 2, SY, 0.0), -sx * math.pi / 2, f"hoop_{'e' if sx > 0 else 'w'}")
    m.add("pitch", s)
    m.add("lines", g)
    for k, x in enumerate((-5.0, 5.0)):
        _put(m, team_bench(4.0), (x, Wd / 2 + 2.2), math.pi, f"bench_{k + 1}")
    return hx, hz


# --------------------------------------------------------------------------- pools

def _holes_cut(x0, z0, x1, z1, holes):
    """The rect minus the hole rects, as a list of rects."""
    xs = sorted({x0, x1} | {h[0] for h in holes if x0 < h[0] < x1} | {h[2] for h in holes if x0 < h[2] < x1})
    out = []
    for a, b in zip(xs, xs[1:]):
        mid = (a + b) / 2
        cuts = sorted((h[1], h[3]) for h in holes if h[0] < mid < h[2])
        z = z0
        for c0, c1 in cuts:
            if c0 > z:
                out.append((a, z, b, c0))
            z = max(z, c1)
        if z < z1:
            out.append((a, z, b, z1))
    return out


def _basin(m, name, x0, z0, x1, z1, profile, water=0.15):
    """A pool basin let into the deck: a tiled floor following `profile`
    ([(x, depth), ...] from x0 to x1), tiled walls, a dark waterline band,
    the water and its colliders. Returns the meta["water"] entry."""
    g = Mesh()
    for (xa, da), (xb, db) in zip(profile, profile[1:]):
        _tiled(g, (xa, -da, z0), (xa, -da, z1), (xb, -db, z0), "pool_lining", 1.0)
        asm.box_collider(m, name, (xa, -max(da, db) - 0.3, z0), (xb, -max(da, db), z1))
        for z, out in ((z0, z0 - 1.0), (z1, z1 + 1.0)):
            lo = min(da, db)
            wall((xa, z), (xb, z), -lo, 0.0, "pool_lining", 1.0, outside=((xa + xb) / 2, (z0 + z1) / 2), mesh=g)
            if abs(da - db) > 1e-6:
                deep = xb if db > da else xa
                tri = [(xa, -da, z), (xb, -db, z), (deep, -lo, z)]
                g.poly(tri, "pool_lining", outward=((xa + xb) / 2, -lo, out))
    for x, d in ((x0, profile[0][1]), (x1, profile[-1][1])):
        wall((x, z0), (x, z1), -d, 0.0, "pool_lining", 1.0, outside=((x0 + x1) / 2, (z0 + z1) / 2), mesh=g)
    e = 0.004
    for a, b in (((x0 + e, z0 + e), (x1 - e, z0 + e)), ((x1 - e, z0 + e), (x1 - e, z1 - e)),
                 ((x1 - e, z1 - e), (x0 + e, z1 - e)), ((x0 + e, z1 - e), (x0 + e, z0 + e))):
        wall(a, b, -water - 0.15, -0.05, "tile_dark", 2.0, outside=((x0 + x1) / 2, (z0 + z1) / 2), mesh=g)
    dmax = max(d for _, d in profile)
    for lo, hi in (((x0 - 0.3, -dmax, z0 - 0.3), (x0, 0.0, z1 + 0.3)), ((x1, -dmax, z0 - 0.3), (x1 + 0.3, 0.0,
                                                                                                z1 + 0.3)),
                   ((x0, -dmax, z0 - 0.3), (x1, 0.0, z0)), ((x0, -dmax, z1), (x1, 0.0, z1 + 0.3))):
        asm.box_collider(m, name, lo, hi)
    m.add(name, g)
    w = Mesh()
    _rect(w, x0, z0, x1, z1, -water, "pool_water", 4.0)
    flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], -water - 0.002, "pool_water", 4.0, up=False, mesh=w)
    m.add(name + "_water", w)
    return {"rect": [x0, z0, x1, z1], "surface": -water, "floor": -dmax, "part": name + "_water"}


def pool(variant="public_outdoor", seed=0, crowd=0.0):
    """A swimming pool (see the module docstring)."""
    rng = H.rng_for("sports-pool", variant, seed)
    public, indoor = variant.startswith("public"), variant.endswith("indoor")
    m = _model(f"sports_pool_{variant}_{seed}", kind="pool")
    waters = []
    if public:
        main = (-12.5, -6.25, 12.5, 6.25)
        waters.append(_basin(m, "pool", *main, [(-12.5, 1.1), (0.0, 1.1), (5.0, 3.5), (12.5, 3.5)]))
        kid = (-27.0, -4.0, -19.0, 4.0)
        waters.append(_basin(m, "toddler_pool", *kid, [(kid[0], 0.4), (kid[2], 0.4)], 0.1))
        holes = [main, kid]
        deck = (-34.0, -18.0, 22.0, 18.0) if not indoor else (-31.0, -12.0, 18.0, 12.0)
    else:
        main = (-12.5, -10.5, 12.5, 10.5)
        waters.append(_basin(m, "pool", *main, [(-12.5, 2.0), (12.5, 2.0)]))
        lanes = Mesh()
        for k in range(8):
            zc = -10.0 + 1.25 + 2.5 * k
            _tiled(lanes, (-10.5, -1.995, zc - 1.25), (-10.5, -1.995, zc + 1.25), (10.5, -1.995, zc - 1.25),
                   "lane_lines",
                   2.5)
        m.parts["pool"].mesh.merge(lanes)
        holes = [main]
        deck = (-18.5, -21.0, 18.5, 15.5)
    if indoor:
        deck = (deck[0] - 8.0, deck[1], deck[2], deck[3])
    d = Mesh()
    for r in _holes_cut(*deck, holes):
        _rect(d, *r, 0.0, "floor_tile" if indoor else "paving", 2.0)
        asm.box_collider(m, "deck", (r[0], -0.3, r[1]), (r[2], 0.0, r[3]))
    for h in holes:      # the coping round each pool
        x0, z0, x1, z1 = h
        for a, b in (((x0, z0), (x1, z0)), ((x1, z0), (x1, z1)), ((x1, z1), (x0, z1)), ((x0, z1), (x0, z0))):
            mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            ox, oz = (0.0 if a[0] == b[0] else 0.0), 0.0
            if a[1] == b[1]:
                oz = 0.2 if mz >= (z0 + z1) / 2 else -0.2
            else:
                ox = 0.2 if mx >= (x0 + x1) / 2 else -0.2
            _line(d, (a[0] + ox, a[1] + oz), (b[0] + ox, b[1] + oz), 0.4, "concrete", 0.004)
    m.add("deck", d)
    x0, z0, x1, z1 = main
    if public:
        for z in (-2.1, 2.1):
            _put(m, lane_rope(25.0), (0.0, -0.15, z), 0.0, f"rope_{'n' if z < 0 else 's'}")
        _put(m, diving_board(1.0), (x1, 2.5), -math.pi / 2, "springboard")
        _put(m, diving_board(3.0), (x1, -2.5), -math.pi / 2, "diving_tower")
        for k, (x, z, t, dep) in enumerate(((-10.5, z0, 0.0, 1.1), (-10.5, z1, math.pi, 1.1), (9.5, z0, 0.0, 3.5),
                                            (9.5, z1, math.pi, 3.5))):
            _put(m, pool_ladder(dep), (x, z), t, f"ladder_{k + 1}")
        _put(m, lifeguard_chair(), (-3.0, z1 + 1.6), math.pi, "lifeguard_chair")
        if not indoor:
            _put(m, water_slide(5.0), (6.0, z1), math.pi, "water_slide")
            for k in range(12):
                x = deck[0] + 3.0 + k * 4.0
                _put(m, lounger(), (x, deck[1] + 3.0), 0.0, f"lounger_{k + 1}")
                if k % 2:
                    _put(m, parasol(), (x + 2.0, deck[1] + 3.2), 0.0, f"parasol_{k // 2 + 1}")
            for k in range(6):
                _put(m, lounger(), (deck[0] + 3.0 + k * 2.0, deck[3] - 3.0), math.pi, f"lounger_s{k + 1}")
            _put(m, snack_stand(), (deck[0] + 6.0, deck[3] - 9.0), math.pi / 2, "snack_stand")
    else:
        for k in range(9):
            _put(m, lane_rope(25.0), (0.0, -0.15, -10.0 + 2.5 * k), 0.0, f"rope_{k + 1}")
        for k in range(8):
            _put(m, starting_block(), (x0, -10.0 + 1.25 + 2.5 * k), math.pi / 2, f"block_{k + 1}")
        for k, x in enumerate((x0 + 5.0, x1 - 5.0)):
            _put(m, backstroke_flags(22.0), (x, 0.0), math.pi / 2, f"flags_{k + 1}")
        _put(m, pace_clock(), (x1 + 2.5, z0 + 2.0), -math.pi / 2, "pace_clock")
        for k, (x, z, t) in enumerate(((x0 + 1.5, z0, 0.0), (x1 - 1.5, z0, 0.0), (x0 + 1.5, z1, math.pi),
                                       (x1 - 1.5, z1, math.pi))):
            _put(m, pool_ladder(2.0), (x, z), t, f"ladder_{k + 1}")
        _put(m, lifeguard_chair(), (0.0, z1 + 1.8), math.pi, "lifeguard_chair")
        st = stand(22.0, 5 if not indoor else 6, 0.4, 0.75 if not indoor else 0.8, 0.0 if not indoor else 0.4, crowd,
                   rng, bleacher=not indoor)
        _put(m, st, (0.0, z0 - 3.0), 0.0, "stand")
    if indoor:
        cx0 = deck[0]
        ch = Mesh()
        ch.merge(box(7.0, 3.0, deck[3] - deck[1] - 4.0, {"top": "concrete", "default": "wall_tile"},
                     center=(cx0 + 3.5, 1.5, (deck[1] + deck[3]) / 2)))
        for k, z in enumerate((deck[1] + 6.0, deck[3] - 6.0)):
            decal(ch, (cx0 + 7.01, 1.05, z), (0.0, 0.0, -1.0), 1.0, 2.1, "door_flush")
            decal(ch, (cx0 + 7.01, 2.45, z), (0.0, 0.0, -1.0), 0.6, 0.3, "exit_sign")
        m.add("changing_rooms", ch)
        asm.box_collider(m, "changing_rooms", (cx0, 0.0, deck[1] + 2.0), (cx0 + 7.0, 3.0, deck[3] - 2.0))
        _hall(m, rng, deck[0], deck[1], deck[2], deck[3], 10.0 if public else 9.0, None)
    else:
        f = Mesh()
        _fence(f, [(deck[0], deck[1]), (deck[2], deck[1]), (deck[2], deck[3]), (deck[0], deck[3])], 1.8)
        _gate(m, f, deck[0], deck[3], deck[2])
        m.add("fence", f)
    ext = (deck[0] - 6.0, deck[1] - 6.0, deck[2] + 6.0, deck[3] + 10.0)
    _site(m, ext, "paving" if indoor else "lawn", holes=[deck])
    m.meta.update(variant=variant, public=public, indoor=indoor, water=waters, extent=ext)
    return m


# --------------------------------------------------------------------------- whole grounds

def _site(m, ext, mat, holes=()):
    """The ground round everything (y=0), with a collider."""
    x0, z0, x1, z1 = ext
    g = Mesh()
    for r in _holes_cut(x0, z0, x1, z1, list(holes)):
        _rect(g, *r, 0.0, mat, 4.0)
    m.add("ground", g)
    for r in _holes_cut(x0, z0, x1, z1, list(holes)):
        asm.box_collider(m, "ground", (r[0], -0.3, r[1]), (r[2], SY if not holes else 0.0, r[3]))


def _extent(m, margin=6.0, grid=2.0):
    lo, hi = [1e9, 1e9], [-1e9, -1e9]
    from ..mesh import apply
    for name, part in m.parts.items():
        if not part.mesh.tris:
            continue
        a, b = part.mesh.bounds()
        mat = m.world_matrix(name)
        for x in (a[0], b[0]):
            for z in (a[2], b[2]):
                p = apply(mat, (x, 0.0, z))
                lo[0], lo[1] = min(lo[0], p[0]), min(lo[1], p[2])
                hi[0], hi[1] = max(hi[0], p[0]), max(hi[1], p[2])
    f = lambda v, up: (math.ceil if up else math.floor)(v / grid) * grid  # noqa: E731
    return f(lo[0] - margin, False), f(lo[1] - margin, False), f(hi[0] + margin, True), f(hi[1] + margin, True)


def field(variant="american_football", seed=0, size="school", cover="auto", crowd=0.0, decals=True):
    """A sports ground (see the module docstring)."""
    rng = H.rng_for("sports-field", variant, seed, size)
    indoor = (variant in INDOOR and size != "school") if cover == "auto" else cover == "indoor"
    m = _model(f"sports_{variant}_{size}_{seed}", kind="sports_field")
    if variant == "baseball":
        _baseball(m, rng, size, crowd)
        hx = hz = None
    else:
        if variant == "american_football":
            hx, hz = _american_football(m, rng, size, decals=decals)
        elif variant == "soccer":
            hx, hz = _soccer(m, rng, size)
        elif variant == "track":
            hx, hz = _track(m, rng, 6 if size == "school" else 8)
        elif variant == "school_field":
            hx, hz = _school_field(m, rng, size, decals)
        elif variant == "hockey":
            hx, hz = _hockey(m, rng, size, indoor)
        elif variant == "tennis":
            hx, hz = _tennis(m, rng, size)
        elif variant == "volleyball":
            hx, hz = _volleyball(m, rng, size, indoor)
        elif variant == "basketball":
            hx, hz = _basketball(m, rng, size, indoor)
        else:
            raise ValueError(f"unknown sports field {variant!r}")
        _venue(m, rng, size, variant, hx, hz, crowd, indoor)
    ext = _extent(m)
    _site(m, ext, "concrete" if (indoor or size == "major_league") else "lawn")
    m.meta.update(variant=variant, size=size, indoor=indoor, extent=ext,
                  field=None if hx is None else [round(-hx, 3), round(-hz, 3), round(hx, 3), round(hz, 3)])
    return m


def stand_asset(variant="bleacher", seed=0, length=24.0, rows=8, crowd=0.0):
    rng = H.rng_for("sports-stand", variant, seed)
    if variant == "bleacher":
        m = stand(length, rows, 0.4, 0.75, 0.0, crowd, rng, bleacher=True)
    elif variant == "upper_tier":
        m = stand(length, rows, 0.5, 0.8, 8.0, crowd, rng, fascia=True, steps=False)
    else:
        m = stand(length, rows, 0.4, 0.8, 0.4, crowd, rng)
    m.name = f"sports_stand_{variant}_{seed}"
    return m


def furniture(variant="soccer_goal", seed=0):
    m = _model(f"sports_{variant}_{seed}", kind="prop")
    m.add("body", PIECES[variant]())
    return m


_SIZE = Param("school", doc="school, small_league or major_league", choices=SIZES)
register("sports", "field", field, FIELDS, ("sports", "modern", "outdoor", "venue", "stadium"), LAYOUT,
         params={"size": _SIZE,
                 "cover": Param("auto", doc="auto, indoor or outdoor (a hall round it or not)",
                                choices=["auto", "indoor", "outdoor"]),
                 "crowd": Param(0.0, 0.0, 1.0, "the share of seats with spectators in them"),
                 "decals": Param(True, doc="the yard numbers and the crest on the field")})
register("sports", "pool", pool, POOLS, ("sports", "modern", "pool", "water"), LAYOUT,
         params={"crowd": Param(0.0, 0.0, 1.0, "the share of seats with spectators in them")})
register("sports", "stand", stand_asset, ["bleacher", "concrete", "upper_tier"], ("sports", "modern", "stand"), LAYOUT,
         params={"length": Param(24.0, 6.0, 200.0, "metres along the front"),
                 "rows": Param(8, 2, 40, "rows of seats"),
                 "crowd": Param(0.0, 0.0, 1.0, "the share of seats with spectators in them")})
register("sports", "furniture", furniture, list(PIECES), ("furniture", "modern", "sports"), LAYOUT)
