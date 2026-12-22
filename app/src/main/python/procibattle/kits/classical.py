"""The classical kit: an invented ancient world of marble and bronze. Temples
(a colonnaded one, a small porch-fronted one, a round one and a ruin),
columns of three orders, broken and fallen ones, an open-air theatre, an
arena, an aqueduct that runs on, a stoa, a triumphal arch and a courtyard
villa; galleys under oar and sail, a merchant ship and a fishing boat;
statues, busts, altars, braziers, amphorae, a fountain, a sundial, a chariot,
a bronze tripod, a scroll shelf and an olive press; olive trees, cypresses,
stone pines, laurel, a vine pergola and acanthus; ground tiles; and patches:
a forum, a hilltop sanctuary, an olive grove and a field of ruins. All on the
"heritage" atlas, which the gothic kit shares.

The temples face +z (their steps and door on the front). Galleys point
their bows along +z with the deck at y = 0 and meta["waterline"] below it;
their oar banks are parts (oars_l, oars_r, and oars_l2 / oars_r2 on a
bireme) that dip and lift about the gunwale in the "row" clip, and the
sail swings on its mast.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import homes
from . import houses as H
from . import nature as N
from .boats import _hull, _skin
from .frost import fin, floor, meta_size

LAYOUT = "heritage"
TAU = N.TAU
ORDERS = ("doric", "ionic", "corinthian")


def _rng(*key):
    return N.rng_for("classical", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- shared pieces

def column(order="doric", h=5.0, r=0.35, mat="marble_white", broken=0.0, rng=None):
    """A column standing on y = 0, h tall: a base (not doric), a shaft that
    swells a little and narrows (16 sides, so it reads as fluted) and its
    order's capital. broken > 0 snaps it at that fraction of the shaft with a
    jagged top and no capital."""
    m = Mesh()
    base = 0.0
    if order != "doric":
        m.merge(S.lathe([(r * 1.35, 0.0), (r * 1.35, 0.08), (r * 1.2, 0.14), (r * 1.15, 0.22), (r * 1.05, 0.26)],
                        16, mat))
        base = 0.26
    cap_h = {"doric": 0.35, "ionic": 0.4, "corinthian": 0.8}[order]
    shaft = h - base - cap_h
    top = base + shaft * (broken or 1.0)
    prof = []
    for k in range(5):
        t = k / 4
        if base + shaft * t > top + 1e-6:
            break
        prof.append((r * (1.0 + 0.04 * math.sin(t * math.pi * 0.8) - 0.18 * t), base + shaft * t))
    if prof[-1][1] < top - 1e-6:
        prof.append((r * (1.0 - 0.18 * (top - base) / shaft), top))
    m.merge(S.lathe(prof, 16, mat))
    if broken:
        rr = prof[-1][0]
        for k in range(5):                                               # a jagged break
            a = TAU * k / 5 + (rng.uniform(0, 1) if rng else 0.3)
            m.merge(box(rr * 0.9, 0.12 + 0.18 * ((k * 7) % 3) / 2, rr * 0.7, mat,
                        center=(math.cos(a) * rr * 0.4, top, math.sin(a) * rr * 0.4)), rot_y(a))
        return m
    y = base + shaft
    rt = r * 0.82
    if order == "doric":
        m.merge(S.lathe([(rt, y), (r * 1.25, y + 0.2)], 16, mat, caps=False))
        m.merge(box(r * 2.6, 0.15, r * 2.6, mat, center=(0.0, y + 0.275, 0.0)))
    elif order == "ionic":
        m.merge(S.lathe([(rt, y), (r * 1.0, y + 0.12)], 16, mat))
        m.merge(box(r * 2.5, 0.16, r * 1.9, mat, center=(0.0, y + 0.2, 0.0)))
        for sx in (-1, 1):                                               # scroll volutes either side
            m.merge(cylinder(r * 0.36, r * 0.36, r * 1.9, mat, 10, "z", (sx * r * 1.1, y + 0.08, 0.0)))
            m.merge(cylinder(r * 0.16, r * 0.16, r * 1.95, "marble", 8, "z", (sx * r * 1.1, y + 0.08, 0.0)))
        m.merge(box(r * 2.4, 0.08, r * 2.4, mat, center=(0.0, y + 0.36, 0.0)))
    else:
        m.merge(S.lathe([(rt, y), (r * 1.05, y + 0.55), (r * 1.25, y + 0.66)], 16, mat))
        for k in range(8):                                               # two rows of acanthus leaves
            a = TAU * k / 8 + (0.0 if k % 2 else TAU / 16)
            for row, (h0, h1, lean) in enumerate(((0.0, 0.32, 0.18), (0.18, 0.55, 0.26))):
                c, s = math.cos(a), math.sin(a)
                rr = rt * (1.02 + 0.06 * row)
                w = r * 0.32
                fin(m, [(c * rr - s * w, y + h0, s * rr + c * w), (c * rr + s * w, y + h0, s * rr - c * w),
                        (c * (rr + lean) + s * w * 0.6, y + h1, s * (rr + lean) - c * w * 0.6),
                        (c * (rr + lean * 1.3), y + h1 + 0.08, s * (rr + lean * 1.3)),
                        (c * (rr + lean) - s * w * 0.6, y + h1, s * (rr + lean) + c * w * 0.6)], "laurel")
        m.merge(box(r * 2.7, 0.14, r * 2.7, mat, center=(0.0, y + 0.73, 0.0)))
    return m


def _steps(m, x0, z0, x1, z1, n=3, rise=0.22, tread=0.35, mat="marble", top="travertine"):
    """A stepped platform (the temple's crepidoma); returns its top height."""
    for k in range(n):
        g = (n - 1 - k) * tread
        H.floor_slab(m, x0 - g, z0 - g, x1 + g, z1 + g, k * rise - (0.3 if k == 0 else 0.0), (k + 1) * rise, mat,
                     top if k == n - 1 else mat, 1.0)
    return n * rise


def _entablature(m, x0, z0, x1, z1, y, h=0.9, mat="marble_white"):
    """Architrave, frieze and cornice right round a rectangle, from y up."""
    H.walls(m, x0, z0, x1, z1, y, y + h * 0.4, mat, 1.0)
    H.walls(m, x0 + 0.02, z0 + 0.02, x1 - 0.02, z1 - 0.02, y + h * 0.4, y + h * 0.8, "frieze", 1.0)
    H.floor_slab(m, x0 - 0.15, z0 - 0.15, x1 + 0.15, z1 + 0.15, y + h * 0.8, y + h, mat, mat, 1.0)
    return y + h


def _roof(m, x0, z0, x1, z1, y, rise):
    """A tiled gable roof with the ridge running front to back and a carved
    pediment in each end."""
    H.gable_roof(m, x0, z0, x1, z1, y, rise, "roof_tile", "marble_white", ridge="z", overhang=0.25, rake=0.25, thick=0.2,
                 trim="marble_white", under="marble")


def _arc(cx, sp, r, n=8, pointed=False):
    """The head of an arch from its left springing point over to its right:
    a half circle, or a pointed (equilateral) arch of two arcs."""
    if not pointed:
        return [(cx + r * math.cos(math.pi * (1 - i / n)), sp + r * math.sin(math.pi * (1 - i / n))) for i in range(n + 1)]
    half = n // 2
    left = [(cx + r - 2 * r * math.cos(math.pi / 3 * i / half), sp + 2 * r * math.sin(math.pi / 3 * i / half))
            for i in range(half + 1)]
    return left + [(2 * cx - x, y) for x, y in reversed(left[:-1])]


def arched(m, x0, x1, y0, y1, depth, spans, mat="sandstone", z=0.0, spring=None, inner=None, pointed=False):
    """A wall from x0 to x1 (y0..y1, depth thick, centred on z) pierced by
    arches: spans is a list of (centre x, width). The arch springs at
    `spring` (default: two thirds of the height less its rise); pointed makes
    gothic arches instead of round ones."""
    zf, zb = z + depth / 2, z - depth / 2
    spans = sorted(spans)
    edges = [x0]
    for cx, w in spans:
        edges += [cx - w / 2, cx + w / 2]
    edges.append(x1)
    for k in range(0, len(edges), 2):                                  # the piers between the arches
        a, b = edges[k], edges[k + 1]
        if b - a > 1e-3:
            m.merge(box(b - a, y1 - y0, depth, mat, center=((a + b) / 2, (y0 + y1) / 2, z)))
    for cx, w in spans:
        r = w / 2
        rise = r * (math.sqrt(3) if pointed else 1.0)
        sp = spring if spring is not None else y0 + (y1 - y0) * 0.62 - rise
        pts = _arc(cx, sp, r, 8, pointed)
        for i in range(len(pts) - 1):
            (ax, ay), (bx, by) = pts[i], pts[i + 1]
            for zz, o in ((zf, z - 1.0), (zb, z + 1.0)):
                m.poly([(ax, ay, zz), (bx, by, zz), (bx, y1, zz), (ax, y1, zz)], mat, outward=((ax + bx) / 2, ay, o))
            m.poly([(ax, ay, zf), (bx, by, zf), (bx, by, zb), (ax, ay, zb)], inner or mat, outward=(cx, y1 + 5.0, z))
        m.poly([(cx - r, y1, zf), (cx + r, y1, zf), (cx + r, y1, zb), (cx - r, y1, zb)], mat, outward=(cx, y1 - 1.0, z))
        for sx in (-1, 1):                                             # the jambs up to the springing
            m.poly([(cx + sx * r, y0, zf), (cx + sx * r, sp, zf), (cx + sx * r, sp, zb), (cx + sx * r, y0, zb)],
                   inner or mat, outward=(cx + sx * (r + 1.0), y0, z))
    return m


def _figure(m, h=1.8, mat="marble_white", pose=0, base=(0.0, 0.0, 0.0)):
    """A robed standing figure (a statue: no face, just the drape)."""
    x, y, z = base
    m.merge(S.lathe([(h * 0.15, 0.0), (h * 0.14, h * 0.3), (h * 0.12, h * 0.55), (h * 0.13, h * 0.72),
                     (h * 0.06, h * 0.8), (0.0, h * 0.8)], 10, mat, center=(x, y, z)))
    m.merge(sphere(h * 0.07, mat, 4, 8, (x, y + h * 0.87, z), (0.9, 1.1, 1.0)))
    m.merge(N.limb([(x - h * 0.12, y + h * 0.72, z), (x - h * 0.16, y + h * 0.5, z + h * 0.05),
                    (x - h * 0.1, y + h * 0.42, z + h * 0.12)], [h * 0.04, h * 0.035, h * 0.03], mat, 6))
    if pose == 0:                                                       # an arm raised, holding a spear
        hand = (x + h * 0.22, y + h * 1.0, z + h * 0.05)
        m.merge(N.limb([(x + h * 0.12, y + h * 0.72, z), hand], [h * 0.04, h * 0.03], mat, 6))
        m.merge(N.limb([(hand[0], y + h * 0.05, hand[2]), (hand[0], y + h * 1.2, hand[2])], [0.02, 0.02], "bronze", 4))
    elif pose == 1:                                                     # an arm out, offering
        m.merge(N.limb([(x + h * 0.12, y + h * 0.72, z), (x + h * 0.2, y + h * 0.55, z + h * 0.2)],
                       [h * 0.04, h * 0.03], mat, 6))
        m.merge(sphere(h * 0.04, "gold", 3, 6, (x + h * 0.2, y + h * 0.57, z + h * 0.24)))
    else:                                                               # a shield on the arm
        m.merge(N.limb([(x + h * 0.12, y + h * 0.72, z), (x + h * 0.18, y + h * 0.5, z + h * 0.1)],
                       [h * 0.04, h * 0.03], mat, 6))
        m.merge(cylinder(h * 0.17, h * 0.17, 0.04, "bronze_shield", 12, "z", (x + h * 0.2, y + h * 0.5, z + h * 0.15)))
    return m


def _amphora(m, x, z, h=0.7, mat="terracotta", y=0.0, tilt=0.0):
    a = S.lathe([(0.0, 0.0), (h * 0.06, 0.02 * h), (h * 0.2, h * 0.3), (h * 0.22, h * 0.5), (h * 0.12, h * 0.75),
                 (h * 0.06, h * 0.82), (h * 0.07, h)], 10, mat)
    for sx in (-1, 1):
        a.merge(N.limb([(sx * h * 0.06, h * 0.92, 0.0), (sx * h * 0.17, h * 0.88, 0.0), (sx * h * 0.17, h * 0.72, 0.0)],
                       [0.015, 0.015, 0.015], mat, 4))
    m.merge(a.transformed(rot_z(tilt)), translate(x, y, z))
    return m


def _place(m, mesh, x, z, turn=0.0, y=0.0):
    m.merge(mesh.transformed(rot_y(turn)), translate(x, y, z))


# --------------------------------------------------------------------------- temples and columns

TEMPLES = ["peripteral", "prostyle", "tholos", "ruined"]


def temple(variant="peripteral", seed=0, order="auto"):
    """A temple facing +z. peripteral: columns all round a walled cella;
    prostyle: a small cella with a porch of four columns; tholos: a round
    temple with a ring of columns and a cone roof; ruined: a peripteral one
    open to the sky, its columns snapped and its drums fallen. order: doric,
    ionic, corinthian or auto."""
    rng = _rng("temple", variant, seed)
    order = order if order in ORDERS else rng.pick(ORDERS)
    m = _model(f"classical_{variant}_{seed}", "building", order=order)
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant in ("peripteral", "ruined"):
            nx, nz = 6, rng.pick([9, 10, 11])
            sp = 2.3
            W, D = (nx - 1) * sp, (nz - 1) * sp
            top = _steps(b, -W / 2 - 1.0, -D / 2 - 1.0, W / 2 + 1.0, D / 2 + 1.0)
            ch = 6.0
            ruined = variant == "ruined"
            for i in range(nx):
                for j in range(nz):
                    if 0 < i < nx - 1 and 0 < j < nz - 1:
                        continue
                    x, z = -W / 2 + i * sp, -D / 2 + j * sp
                    if ruined:
                        k = rng.random()
                        if k < 0.2:
                            continue
                        brk = 0.0 if k > 0.65 else rng.uniform(0.15, 0.8)
                    else:
                        brk = 0.0
                    _place(b, column(order, ch, 0.38, "marble_white", brk, rng), x, z, y=top)
            cw, cd = W - 2.6, D - 4.4
            if ruined:
                cella_h = [rng.uniform(1.0, 3.5) for _ in range(4)]
                H.walls(b, -cw / 2, -cd / 2, cw / 2, cd / 2, top, top + cella_h[0], "marble", 1.0, "b")
                H.walls(b, -cw / 2, -cd / 2, cw / 2, cd / 2, top, top + cella_h[1], "marble", 1.0, "l")
                H.walls(b, -cw / 2, -cd / 2, cw / 2, cd / 2, top, top + cella_h[2], "moss_stone", 1.0, "r")
                for sx in (-1, 1):                                       # what is left of the front wall
                    b.merge(box(cw / 2 - 1.0, cella_h[3], 0.5, "marble", center=(sx * (cw / 4 + 0.5), top + cella_h[3] / 2,
                                                                                 cd / 2 - 0.25)))
                # a stretch of entablature still standing over the front corner
                b.merge(box(sp * 2 + 0.8, 0.9, 1.0, "frieze", center=(-W / 2 + sp, top + ch + 0.45, D / 2)))
                for _ in range(rng.randrange(4, 8)):                    # fallen drums
                    x = rng.uniform(-W / 2 - 3.0, W / 2 + 3.0)
                    z = rng.pick([-1, 1]) * rng.uniform(D / 2 + 1.8, D / 2 + 4.0) if rng.random() < 0.5 else \
                        rng.uniform(-D / 2, D / 2)
                    if abs(x) < W / 2 + 1.5 and abs(z) < D / 2 + 1.5:
                        x = rng.pick([-1, 1]) * (W / 2 + rng.uniform(2.0, 3.5))
                    drum = cylinder(0.38, 0.36, rng.uniform(0.7, 1.4), rng.pick(["marble_white", "marble", "moss_stone"]),
                                    14, "x", (0.0, 0.36, 0.0))
                    _place(b, drum, x, z, rng.uniform(0, TAU))
                for _ in range(rng.randrange(5, 9)):
                    c = (rng.uniform(-W / 2, W / 2), rng.uniform(-D / 2, D / 2))
                    b.merge(N.rock(rng, rng.uniform(0.2, 0.5), rng.pick(["marble", "rubble", "travertine"]), 0.5, c=c),
                            translate(0.0, top, 0.0))
                for _ in range(6):
                    c = (rng.uniform(-W / 2 - 1, W / 2 + 1), rng.uniform(-D / 2 - 1, D / 2 + 1))
                    b.merge(N.tuft(rng, 6, 0.4, 0.2, "dead_grass", 0.03, 0.4, c=c), translate(0.0, top, 0.0))
            else:
                H.walls(b, -cw / 2, -cd / 2, cw / 2, cd / 2, top, top + ch, "marble", 2.0)
                for sx in (-1, 1):                                       # antae: the cella's thickened ends
                    b.merge(box(0.6, ch, 0.6, "marble_white", center=(sx * (cw / 2 - 0.3), top + ch / 2, cd / 2 - 0.3)))
                H.door(b, (0.0, top, cd / 2), (0.0, 1.0), 2.2, 4.2, "bronze", "marble_white", 0.2)
                y = _entablature(b, -W / 2 - 0.5, -D / 2 - 0.5, W / 2 + 0.5, D / 2 + 0.5, top + ch, 1.2)
                H.floor_slab(b, -W / 2 - 0.5, -D / 2 - 0.5, W / 2 + 0.5, D / 2 + 0.5, top + ch, y - 0.01, "marble",
                             "fresco", 1.0)
                _roof(b, -W / 2 - 0.5, -D / 2 - 0.5, W / 2 + 0.5, D / 2 + 0.5, y, 2.2)
                for sz in (-1, 1):                                       # acroteria on the gable ends
                    b.merge(sphere(0.35, "gold", 3, 6, (0.0, y + 2.45, sz * (D / 2 + 0.7)), (1.0, 1.4, 0.4)))
                asm.add_socket(m, "door", (0.0, top, cd / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
                asm.add_socket(m, "altar", (0.0, 0.0, D / 2 + 4.0), (0.0, 0.0, 1.0), part="body", kind="prop")
                asm.add_socket(m, "cult_statue", (0.0, top, -cd / 2 + 1.5), (0.0, 0.0, 1.0), part="body", kind="prop")
            asm.box_collider(m, "body", (-W / 2 - 1.0, -0.3, -D / 2 - 1.0), (W / 2 + 1.0, top + ch, D / 2 + 1.0))
            m.meta.update(floor=top, walkable=True, width=W + 2.0, depth=D + 2.0)
        elif variant == "prostyle":
            cw, cd, ch = 6.0, 7.5, 5.0
            porch = 3.0
            top = _steps(b, -cw / 2 - 0.4, -cd / 2 - 0.4, cw / 2 + 0.4, cd / 2 + porch, 4, 0.25)
            H.walls(b, -cw / 2, -cd / 2, cw / 2, cd / 2, top, top + ch, "marble", 2.0)
            H.door(b, (0.0, top, cd / 2), (0.0, 1.0), 1.6, 3.2, "bronze", "marble_white", 0.15)
            for i in range(4):
                x = -cw / 2 + 0.4 + i * (cw - 0.8) / 3
                _place(b, column(order, ch, 0.3), x, cd / 2 + porch - 0.5, y=top)
            y = _entablature(b, -cw / 2 - 0.1, -cd / 2 - 0.1, cw / 2 + 0.1, cd / 2 + porch - 0.1, top + ch, 0.9)
            H.floor_slab(b, -cw / 2, cd / 2, cw / 2, cd / 2 + porch - 0.2, top + ch, y - 0.01, "marble", "fresco", 1.0)
            _roof(b, -cw / 2 - 0.1, -cd / 2 - 0.1, cw / 2 + 0.1, cd / 2 + porch - 0.1, y, 1.6)
            asm.add_socket(m, "door", (0.0, top, cd / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "altar", (0.0, 0.0, cd / 2 + porch + 3.0), (0.0, 0.0, 1.0), part="body", kind="prop")
            asm.box_collider(m, "body", (-cw / 2 - 0.4, -0.3, -cd / 2 - 0.4), (cw / 2 + 0.4, top + ch, cd / 2 + porch))
            m.meta.update(floor=top, walkable=True)
        elif variant == "tholos":
            R, n, ch = 4.2, 12, 5.0
            b.merge(S.lathe([(R + 1.3, -0.3), (R + 1.3, 0.25), (R + 0.95, 0.25), (R + 0.95, 0.5), (R + 0.6, 0.5),
                             (R + 0.6, 0.75)], 24, "marble"))
            b.merge(cylinder(R + 0.6, R + 0.6, 0.002, "mosaic", 24, "y", (0.0, 0.751, 0.0)))
            top = 0.75
            for k in range(n):
                a = TAU * (k + 0.5) / n
                _place(b, column(order, ch, 0.28), math.cos(a) * R, math.sin(a) * R, y=top)
            rc = R - 1.4
            b.merge(cylinder(rc, rc, ch, "marble", 20, "y", (0.0, top + ch / 2, 0.0), cap_mats=("marble", "marble")))
            H.door(b, (0.0, top, rc + 0.02), (0.0, 1.0), 1.4, 3.0, "bronze", "marble_white", 0.12)
            y = top + ch
            b.merge(S.lathe([(R + 0.45, y), (R + 0.45, y + 0.5), (R + 0.55, y + 0.55), (R + 0.55, y + 0.75)], 24,
                            "frieze", caps=False))
            b.merge(S.lathe([(R + 0.8, y + 0.75), (R + 0.55, y + 0.95), (0.6, y + 2.8), (0.0, y + 3.0)], 24, "roof_tile"))
            b.merge(cylinder(R + 0.5, R + 0.5, 0.01, "marble", 24, "y", (0.0, y + 0.01, 0.0)))
            b.merge(sphere(0.3, "gold", 3, 6, (0.0, y + 3.2, 0.0), (0.8, 1.5, 0.8)))
            asm.add_socket(m, "door", (0.0, top, rc + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-rc, 0.0, -rc), (rc, top + ch, rc))
            m.meta.update(floor=top, walkable=True)
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b, -0.05)
    meta_size(m)
    return m


COLUMNS = ["doric", "ionic", "corinthian", "broken", "fallen"]


def column_asset(variant="doric", seed=0, height=0.0):
    """A single column on a square plinth (height: 0 means 4.5 to 6 m).
    broken: snapped part way up, rubble at its foot; fallen: its drums lying
    in a line where it toppled."""
    rng = _rng("column", variant, seed)
    m = _model(f"classical_column_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    h = height or rng.uniform(4.5, 6.0)
    order = variant if variant in ORDERS else rng.pick(ORDERS)
    with uv_density(1.0):
        if variant != "fallen":
            H.floor_slab(b, -0.6, -0.6, 0.6, 0.6, -0.1, 0.3, "marble", "marble", 1.0)
        if variant in ORDERS:
            _place(b, column(order, h, 0.36), 0.0, 0.0, y=0.3)
        elif variant == "broken":
            _place(b, column(order, h, 0.36, rng.pick(["marble_white", "marble"]), rng.uniform(0.3, 0.7), rng), 0.0, 0.0,
                   y=0.3)
            for _ in range(rng.randrange(3, 6)):
                a = rng.uniform(0, TAU)
                d = rng.uniform(0.9, 1.6)
                b.merge(N.rock(rng, rng.uniform(0.15, 0.3), "marble", 0.6, c=(math.cos(a) * d, math.sin(a) * d)))
            b.merge(N.tuft(rng, 6, 0.4, 0.4, "dead_grass", 0.03, 0.4, c=(0.7, 0.4)))
        elif variant == "fallen":
            turn = rng.uniform(-0.3, 0.3)
            n = rng.randrange(3, 5)
            x = 0.0
            for k in range(n):
                L = rng.uniform(0.9, 1.3)
                drum = cylinder(0.37, 0.35, L, rng.pick(["marble_white", "marble"]), 16, "x", (0.0, 0.36, 0.0))
                _place(b, drum, x + L / 2, rng.uniform(-0.15, 0.15), turn + rng.uniform(-0.25, 0.25))
                x += L + rng.uniform(0.05, 0.4)
            cap = column(order, 1.2, 0.36).transformed(rot_z(-math.pi / 2))
            _place(b, cap, x + 0.2, 0.0, turn, 0.4)
            H.floor_slab(b, -1.4, -0.6, -0.2, 0.6, -0.1, 0.3, "marble", "moss_stone", 1.0)
            for _ in range(3):
                b.merge(N.tuft(rng, 6, 0.35, 0.3, "grass", 0.03, 0.4, c=(rng.uniform(0, x), rng.uniform(-0.6, 0.6))))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b, -0.05)
    meta_size(m)
    lo, hi = b.bounds()
    asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), (hi[0], hi[1], hi[2]))
    return m


# --------------------------------------------------------------------------- civic buildings

BUILDINGS = ["theatre", "arena", "aqueduct", "stoa", "triumphal_arch", "villa", "house", "shop", "tenement"]
HOMES = {"house": homes.classical_house, "shop": homes.classical_shop, "tenement": homes.classical_tenement}


def building(variant="stoa", seed=0, length=0.0):
    """Civic buildings. theatre: a half bowl of stone seats round a round
    floor and a stage building; arena: an oval of arcades round a sand floor;
    aqueduct: arches carrying a water channel along +x (length: its run, 0
    means 16 m), with end sockets so runs chain; stoa: a long colonnade with
    a back wall; triumphal_arch: three arches under an inscribed attic;
    villa: rooms round a courtyard with a pool open to the sky; house, shop
    and tenement: the ordinary buildings of a town's streets."""
    rng = _rng("building", variant, seed)
    m = _model(f"classical_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "theatre":
            R0, rows, tread, rise = 5.0, 12, 0.8, 0.42
            n = 18
            for k in range(rows):                                        # the seats: a half ring per row
                r0, r1, y = R0 + k * tread, R0 + (k + 1) * tread, (k + 1) * rise
                for i in range(n):
                    a0, a1 = math.pi * i / n, math.pi * (i + 1) / n
                    p = [(math.cos(a) * r, math.sin(a) * r) for a in (a0, a1) for r in (r0, r1)]
                    (ax, az), (bx, bz), (cx, cz), (dx, dz) = p[0], p[1], p[2], p[3]
                    mat = "limestone_blocks" if i % 6 else "marble"
                    b.poly([(ax, y, -az), (cx, y, -cz), (dx, y, -dz), (bx, y, -bz)], "marble" if i % 6 else "travertine",
                           outward=(0.0, y - 1.0, 0.0))
                    b.poly([(ax, y, -az), (cx, y, -cz), (cx, 0.0, -cz), (ax, 0.0, -az)], mat, outward=(0.0, y, 0.0))
                    if k == rows - 1:
                        b.poly([(bx, y, -bz), (dx, y, -dz), (dx, 0.0, -dz), (bx, 0.0, -bz)], mat,
                               outward=(0.0, y, 0.0))
                for sx in (-1, 1):
                    b.poly([(sx * r0, 0.0, 0.0), (sx * r1, 0.0, 0.0), (sx * r1, y, 0.0), (sx * r0, y, 0.0)],
                           "limestone_blocks", outward=(sx * (r0 + r1) / 2, y / 2, -1.0))
            b.merge(cylinder(R0, R0, 0.06, "mosaic", 20, "y", (0.0, 0.03, 0.0)))  # the orchestra
            sw = 2 * (R0 + rows * tread)
            H.floor_slab(b, -sw / 2 + 2, 1.2, sw / 2 - 2, 4.2, 0.0, 1.2, "travertine", "planks", 1.0)   # the stage
            H.walls(b, -sw / 2 + 2, 4.2, sw / 2 - 2, 5.4, 0.0, 6.5, "limestone_blocks", 1.0)
            for i in range(5):
                x = -sw / 2 + 4 + i * (sw - 8) / 4
                _place(b, column("ionic", 4.5, 0.22), x, 4.0, y=1.2)
                if i % 2 == 0:
                    H.door(b, (x + (sw - 8) / 8 if i < 4 else x - (sw - 8) / 8, 1.2, 4.2), (0.0, -1.0), 1.4, 2.6,
                           "dark_wood", "marble_white", 0.1)
            b.merge(box(sw - 3.6, 0.5, 1.4, "marble_white", center=(0.0, 6.75, 4.8)))
            asm.add_socket(m, "stage", (0.0, 1.2, 2.7), (0.0, 0.0, -1.0), part="body", kind="spawn")
            asm.box_collider(m, "body", (-sw / 2 + 2, 0.0, 1.2), (sw / 2 - 2, 6.5, 5.4))
            m.meta.update(seats=rows, walkable=True)
        elif variant == "arena":
            A, B = 18.0, 13.0                                            # outer half axes
            w = 4.0
            n = 28
            tiers = 2
            th = 4.5
            for i in range(n):                                           # an oval of arcade bays
                a0, a1 = TAU * i / n, TAU * (i + 1) / n
                am = (a0 + a1) / 2
                c = (math.cos(am) * (A - w / 2), math.sin(am) * (B - w / 2))
                p0 = (math.cos(a0) * A, math.sin(a0) * B)
                p1 = (math.cos(a1) * A, math.sin(a1) * B)
                seg = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                turn = -math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                bay = Mesh()
                for t in range(tiers):
                    arched(bay, -seg / 2, seg / 2, t * th, (t + 1) * th, 0.8, [(0.0, seg * 0.55)],
                            "travertine" if t == 0 else "sandstone", z=0.0)
                    bay.merge(box(seg, 0.25, 0.9, "marble", center=(0.0, (t + 1) * th - 0.1, 0.05)))
                bay.merge(box(seg, 1.2, 0.8, "travertine", center=(0.0, tiers * th + 0.6, 0.0)))
                o = (math.cos(am) * (A - 0.4), math.sin(am) * (B - 0.4))
                _place(b, bay, o[0], o[1], turn)
                # the seats sloping down to the wall round the floor
                ri0, ri1 = (math.cos(a0) * (A - w), math.sin(a0) * (B - w)), (math.cos(a1) * (A - w), math.sin(a1) * (B - w))
                ro0, ro1 = (math.cos(a0) * (A - 0.8), math.sin(a0) * (B - 0.8)), (math.cos(a1) * (A - 0.8),
                                                                                    math.sin(a1) * (B - 0.8))
                b.poly([(ri0[0], 2.4, ri0[1]), (ri1[0], 2.4, ri1[1]), (ro1[0], tiers * th, ro1[1]),
                        (ro0[0], tiers * th, ro0[1])], "limestone_blocks", outward=(c[0], 0.0, c[1]))
                b.poly([(ri0[0], 0.0, ri0[1]), (ri1[0], 0.0, ri1[1]), (ri1[0], 2.4, ri1[1]), (ri0[0], 2.4, ri0[1])],
                       "fresco", outward=(c[0] * 1.2, 1.2, c[1] * 1.2))
            fl = [(math.cos(TAU * i / 24) * (A - w), 0.03, math.sin(TAU * i / 24) * (B - w)) for i in range(24)]
            b.poly(fl, "arena_sand", outward=(0.0, -1.0, 0.0))
            asm.add_socket(m, "floor", (0.0, 0.03, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            for sx in (-1, 1):
                asm.add_socket(m, f"gate_{'e' if sx > 0 else 'w'}", (sx * A, 0.0, 0.0), (sx, 0.0, 0.0), part="body",
                               kind="door")
            m.meta.update(floor_radius=[A - w, B - w], walkable=True)
        elif variant == "aqueduct":
            L = length or 16.0
            n = max(1, round(L / 4.0))
            span = L / n
            h = rng.uniform(9.0, 12.0)
            arched(b, 0.0, L, 0.0, h * 0.55, 1.6, [(span * (i + 0.5), span * 0.62) for i in range(n)], "sandstone")
            arched(b, 0.0, L, h * 0.55, h - 1.0, 1.3, [(span * (i + 0.5), span * 0.62) for i in range(n)], "sandstone")
            b.merge(box(L, 0.2, 1.9, "travertine", center=(L / 2, h * 0.55, 0.0)))
            b.merge(box(L, 0.9, 1.5, "limestone_blocks", center=(L / 2, h - 0.55, 0.0)))   # the channel
            for sz in (-1, 1):
                b.merge(box(L, 0.4, 0.25, "limestone_blocks", center=(L / 2, h + 0.1, sz * 0.62)))
            N.water(b, [(0.0, -0.5), (L, -0.5), (L, 0.5), (0.0, 0.5)], h - 0.02, "water")
            H.run_sockets(m, L)
            asm.box_collider(m, "body", (0.0, 0.0, -0.8), (L, h, 0.8))
            m.meta.update(length=L, channel=round(h, 2))
        elif variant == "stoa":
            L = rng.pick([16.0, 20.0, 24.0])
            D, ch = 5.0, 4.8
            top = _steps(b, -L / 2, -D / 2, L / 2, D / 2, 2, 0.25)
            H.walls(b, -L / 2, -D / 2, L / 2, -D / 2 + 0.5, top, top + ch, "fresco", 2.0, "f")
            H.walls(b, -L / 2, -D / 2, L / 2, -D / 2 + 0.5, top, top + ch, "limestone_blocks", 2.0, "blr")
            for i in range(int(L / 2) + 1):
                _place(b, column("doric", ch, 0.28), -L / 2 + 0.4 + i * (L - 0.8) / int(L / 2), D / 2 - 0.4, y=top)
            for sx in (-1, 1):
                H.walls(b, sx * L / 2 - (0.5 if sx > 0 else 0.0), -D / 2, sx * L / 2 + (0.5 if sx < 0 else 0.0),
                        D / 2 - 1.0, top, top + ch, "limestone_blocks", 2.0, "lrf")
            b.merge(box(L + 0.2, 0.8, 0.6, "frieze", center=(0.0, top + ch + 0.4, D / 2 - 0.4)))
            H.shed_roof(b, -L / 2 - 0.1, -D / 2, L / 2 + 0.1, D / 2 - 0.1, top + ch + 0.8, 1.0, "roof_tile", "marble",
                        overhang=0.3, thick=0.15, trim="marble_white", under="marble")
            for i in range(3):
                asm.add_socket(m, f"stall_{i}", (-L / 3 + i * L / 3, top, -D / 2 + 1.2), (0.0, 0.0, 1.0), part="body",
                               kind="prop")
            asm.box_collider(m, "body", (-L / 2, 0.0, -D / 2), (L / 2, top + ch, -D / 2 + 0.5))
            m.meta.update(floor=top, walkable=True, length=L)
        elif variant == "triumphal_arch":
            W, D, h = 14.0, 4.0, 11.0
            arched(b, -W / 2, W / 2, 0.0, h * 0.72, D, [(0.0, 4.4), (-4.6, 2.2), (4.6, 2.2)], "marble_white",
                    inner="frieze")
            b.merge(box(W + 0.3, 0.4, D + 0.3, "marble", center=(0.0, h * 0.72 + 0.2, 0.0)))
            b.merge(box(W - 0.4, h * 0.28 - 0.4, D - 0.3, "marble_white", center=(0.0, h * 0.86, 0.0)))
            for sz in (-1, 1):
                b.merge(box(7.0, 1.6, 0.05, "inscription", center=(0.0, h * 0.86, sz * (D / 2 - 0.12))))
                for sx in (-1, 1):
                    for x in (sx * 2.9, sx * 6.3):                     # engaged columns on the piers
                        _place(b, column("corinthian", h * 0.72, 0.28), x, sz * (D / 2 + 0.2), y=0.0)
            b.merge(box(W + 0.4, 0.3, D + 0.4, "marble", center=(0.0, h + 0.15, 0.0)))
            b.merge(box(3.0, 1.2, 1.6, "bronze", center=(0.0, h + 0.9, 0.0)))              # a bronze group on top
            _place(b, _figure(Mesh(), 2.2, "bronze", 0), 0.0, 0.0, y=h + 1.5)
            asm.add_socket(m, "road", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), part="body", kind="path")
            for sx in (-1, 1):
                asm.box_collider(m, "body", (sx * 2.2 if sx > 0 else -W / 2, 0.0, -D / 2),
                                 (W / 2 if sx > 0 else -2.2, h, D / 2))
            m.meta.update(walkway=4.4)
        elif variant == "villa":
            W, D, h = 18.0, 14.0, 4.0
            cw, cd = 8.0, 6.0
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, -0.1, 0.3, "stone", "mosaic", 2.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.3, 0.3 + h, "plaster", 2.0)
            H.walls(b, -cw / 2, -cd / 2, cw / 2, cd / 2, 0.3, 0.3 + h, "fresco", 2.0)
            H.door(b, (0.0, 0.3, D / 2), (0.0, 1.0), 1.8, 2.8, "dark_wood", "marble_white", 0.12)
            for x in (-W / 2 + 2.5, W / 2 - 2.5):
                H.window(b, (x, 2.6, D / 2), (0.0, 1.0), 0.6, 0.8, "iron_bars", "marble_white", sill=False)
            for sx in (-1, 1):                                          # the wings' roofs slope into the court
                H.shed_roof(b, -W / 2, sx * cd / 2 if sx > 0 else -D / 2, W / 2, D / 2 if sx > 0 else -cd / 2,
                            0.3 + h, -1.2 if sx > 0 else 1.2, "roof_tile", "plaster", overhang=0.4, thick=0.15,
                            trim="terracotta", under="dark_wood")
            for sx in (-1, 1):
                H.shed_roof(b, sx * cw / 2 if sx > 0 else -W / 2 + 0.01, -cd / 2, W / 2 - 0.01 if sx > 0 else -cw / 2,
                            cd / 2, 0.3 + h + 0.3, 0.9, "roof_tile", "plaster", overhang=0.1, thick=0.15,
                            trim="terracotta", under="dark_wood")
            pool = [(-2.0, -1.5), (2.0, -1.5), (2.0, 1.5), (-2.0, 1.5)]
            H.walls(b, -2.1, -1.6, 2.1, 1.6, 0.0, 0.45, "marble", 1.0)
            N.water(b, pool, 0.33, "water")
            for x, z in ((-3.4, -2.4), (3.4, -2.4), (-3.4, 2.4), (3.4, 2.4)):
                _place(b, column("ionic", h, 0.18), x, z, y=0.3)
            _place(b, _figure(Mesh(), 1.4, "marble_white", 1), 0.0, -2.6, y=0.3)
            asm.add_socket(m, "door", (0.0, 0.3, D / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "atrium", (0.0, 0.3, 2.2), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, 0.3 + h, D / 2))
            m.meta.update(floor=0.3, walkable=True)
        elif variant in HOMES:
            w, h, d = HOMES[variant](m, b, rng)
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b, -0.05)
    meta_size(m)
    return m


# --------------------------------------------------------------------------- ships

SHIPS = ["war_galley", "bireme", "merchant_ship", "fishing_boat"]


def _oars(n, length, z0, z1, side, y, B, lower=0.0):
    """A bank of n oars out of one side, pivoting together about the gunwale."""
    bank = Mesh()
    for k in range(n):
        z = z0 + (z1 - z0) * k / max(1, n - 1)
        a = (0.0, 0.0, z)
        tip = (side * length * 0.92, -length * 0.38 - lower, z - 0.2)
        bank.merge(N.limb([(-side * 0.6, 0.35, z), a, tip], [0.035, 0.035, 0.03], "oak", 4))
        blade = box(0.04, 0.7, 0.2, "galley_paint", center=(0.0, 0.0, 0.0)).transformed(rot_z(side * 1.15))
        bank.merge(blade, translate(tip[0], tip[1], tip[2]))
    return bank


def ship(variant="war_galley", seed=0):
    """A ship of the ancient sea, bow along +z (see the module doc)."""
    rng = _rng("ship", variant, seed)
    m = _model(f"classical_{variant}_{seed}", "boat", variant=variant, waterline=0.0, sails=[], masts=[], oars=[],
               helm=[0.0, 0.0, 0.0])
    body = Mesh()
    m.add("body", body)
    hull = rng.pick(["galley_paint", "hull_planks", "dark_wood"]) if variant != "fishing_boat" else "hull_planks"
    with uv_density(1.0):
        if variant in ("war_galley", "bireme"):
            L, B = (26.0, 3.6) if variant == "war_galley" else (30.0, 4.2)
            h = _hull(L, B, 1.6, 0.9, bow=0.35, bow_p=1.5, stern=0.45, stern_p=1.4, transom=0.0, full=2.2, keel_rise=0.2,
                      sheer=0.6, sheer_aft=1.8)
            body.merge(_skin(h, hull, bottom="hull_planks", boot="dark_wood", rail="oak"))
            body.merge(box(B * 0.8, 0.08, L * 0.8, "planks", center=(0.0, -0.04, -L * 0.02)))
            ram = cylinder(0.32, 0.04, 2.0, "bronze", 6, "z", (0.0, -1.0, L / 2 + 0.7))
            body.merge(ram)
            for sx in (-1, 1):                                          # painted eyes at the bow
                body.merge(box(0.03, 0.55, 0.9, "galley_paint", center=(sx * 0.62, -0.25, L / 2 - 1.2)))
                body.merge(sphere(0.18, "marble_white", 2, 6, (sx * 0.66, -0.25, L / 2 - 1.2), (0.3, 1.0, 1.4)))
                body.merge(sphere(0.09, "marble_black", 2, 6, (sx * 0.7, -0.25, L / 2 - 1.15), (0.3, 1.0, 1.0)))
            for k in range(5):                                          # the stern curling up and forward
                a = k / 4
                body.merge(box(0.22, 0.45, 0.3, "dark_wood",
                               center=(0.0, 1.0 + a * 1.4, -L / 2 - 0.2 + a * a * 0.9 - a * 0.3)))
            for sx in (-1, 1):                                          # shields along the rail
                for k in range(7):
                    z = -L * 0.3 + L * 0.55 * k / 6
                    body.merge(cylinder(0.38, 0.38, 0.04, "bronze_shield", 10, "x", (sx * (B / 2 + 0.05), 0.35, z)))
            n = 12 if variant == "war_galley" else 14
            banks = [("oars_l", -1, 0.0), ("oars_r", 1, 0.0)]
            if variant == "bireme":
                banks += [("oars_l2", -1, 0.7), ("oars_r2", 1, 0.7)]
            for name, side, low in banks:
                bank = _oars(n, 4.8 + low * 1.5, -L * 0.32 + low * 0.5, L * 0.3 + low * 0.5, side, 0.0, B, low)
                m.add(name, bank, (side * (B / 2 - 0.05), 0.15 - low, 0.0), parent="body")
                H.joint(m, name, "z", -0.18, 0.18)
                m.meta["oars"].append(name)
            mast_z, mast_h = L * 0.05, 9.0
            body.merge(cylinder(0.16, 0.1, mast_h, "oak", 6, "y", (0.0, mast_h / 2, mast_z)))
            m.meta["masts"].append([0.0, 0.0, mast_z, mast_h])
            sail = Mesh()
            sw = B * 2.2
            for k in range(4):
                x0, x1 = -sw / 2 + k * sw / 4, -sw / 2 + (k + 1) * sw / 4
                for pts in ([(x0, 3.0, 0.0), (x1, 3.0, 0.0), (x1, 8.2, 0.0), (x0, 8.2, 0.0)],):
                    sail.poly(pts, "cloth_purple" if k % 2 else "sailcloth")
                    sail.poly(pts[::-1], "cloth_purple" if k % 2 else "sailcloth")
            sail.merge(cylinder(0.07, 0.07, sw + 0.6, "oak", 5, "x", (0.0, 8.3, 0.0)))
            m.add("sail", sail, (0.0, 0.0, mast_z + 0.2), parent="body")
            H.joint(m, "sail", "y", -0.9, 0.9)
            m.meta["sails"].append("sail")
            for sx in (-1, 1):                                          # twin steering oars at the stern
                body.merge(N.limb([(sx * B * 0.42, 1.2, -L * 0.42), (sx * B * 0.52, -1.6, -L * 0.5)], [0.06, 0.05],
                                  "oak", 5))
                body.merge(box(0.05, 1.0, 0.5, "dark_wood", center=(sx * B * 0.52, -1.5, -L * 0.5)))
            m.meta.update(helm=[0.0, 0.0, -L * 0.4], waterline=-0.9, rowers=n * len(banks))
        elif variant == "merchant_ship":
            L, B = 18.0, 5.5
            h = _hull(L, B, 2.4, 1.5, bow=0.3, bow_p=1.3, stern=0.3, stern_p=1.3, transom=0.0, full=2.6, keel_rise=0.25,
                      bulwark=0.6, sheer=0.8, sheer_aft=1.2)
            body.merge(_skin(h, hull, bottom="hull_planks", rail="oak"))
            body.merge(box(B * 0.85, 0.08, L * 0.8, "planks", center=(0.0, -0.04, 0.0)))
            for k in range(rng.randrange(6, 11)):                       # cargo of amphorae and sacks
                x, z = rng.uniform(-B * 0.3, B * 0.3), rng.uniform(-L * 0.2, L * 0.25)
                if k % 3:
                    _amphora(body, x, z, 0.75, "terracotta")
                else:
                    body.merge(sphere(0.35, "sacks", 3, 7, (x, 0.2, z), (1.0, 0.6, 1.3)))
            body.merge(box(B * 0.6, 1.6, 2.4, {"default": "planks", "top": "canvas"}, center=(0.0, 0.8, -L * 0.36)))
            for k in range(5):                                          # a swan-necked sternpost
                a = k / 4
                body.merge(box(0.2, 0.45, 0.28, "dark_wood", center=(0.0, 1.3 + a * 1.2, -L / 2 + 0.2 + a * 0.8 - a * a)))
            mast_h = 11.0
            body.merge(cylinder(0.2, 0.12, mast_h, "oak", 6, "y", (0.0, mast_h / 2, 0.5)))
            m.meta["masts"].append([0.0, 0.0, 0.5, mast_h])
            sail = Mesh()
            pts = [(-5.0, 3.0, 0.0), (5.0, 3.0, 0.0), (5.0, 10.0, 0.0), (-5.0, 10.0, 0.0)]
            sail.poly(pts, "sailcloth")
            sail.poly(pts[::-1], "sailcloth")
            sail.merge(cylinder(0.08, 0.08, 10.6, "oak", 5, "x", (0.0, 10.1, 0.0)))
            m.add("sail", sail, (0.0, 0.0, 0.7), parent="body")
            H.joint(m, "sail", "y", -1.0, 1.0)
            m.meta["sails"].append("sail")
            body.merge(N.limb([(B * 0.4, 1.6, -L * 0.4), (B * 0.5, -2.2, -L * 0.48)], [0.07, 0.06], "oak", 5))
            body.merge(box(0.06, 1.3, 0.6, "dark_wood", center=(B * 0.5, -2.0, -L * 0.48)))
            m.meta.update(helm=[B * 0.3, 0.0, -L * 0.4], waterline=-1.5, cargo=True)
        elif variant == "fishing_boat":
            L, B = 6.0, 1.8
            h = _hull(L, B, 0.8, 0.45, bow=0.35, bow_p=1.4, stern=0.3, stern_p=1.6, transom=0.3, full=2.0,
                      keel_rise=0.2, sheer=0.3, sheer_aft=0.2)
            body.merge(_skin(h, hull, rail="oak"))
            for z in (-1.2, 0.4):
                body.merge(box(B * 0.85, 0.06, 0.3, "planks", center=(0.0, -0.2, z)))
            body.merge(box(0.8, 0.3, 0.6, "rope", center=(0.0, -0.5, -1.9)))     # a coil of net
            body.merge(sphere(0.25, "sacks", 2, 6, (0.4, -0.45, 1.6), (1.0, 0.6, 1.0)))
            for name, side in (("oars_l", -1), ("oars_r", 1)):
                bank = _oars(1, 2.8, -0.2, -0.2, side, 0.0, B)
                m.add(name, bank, (side * (B / 2 - 0.05), 0.1, 0.0), parent="body")
                H.joint(m, name, "z", -0.25, 0.25)
                m.meta["oars"].append(name)
            m.meta.update(helm=[0.0, -0.2, -1.2], waterline=-0.45)
        else:
            raise ValueError(variant)
    meta_size(m)
    return m


def ship_clips(variant, seed=0):
    build = lambda: ship(variant, seed)  # noqa: E731
    return asm.joint_clips(build, 8, 8, "row")


# --------------------------------------------------------------------------- props

PROPS = ["statue", "bust", "altar", "brazier", "amphora_rack", "urn", "fountain", "sundial", "chariot", "tripod",
         "scroll_shelf", "olive_press"]


def prop(variant="statue", seed=0):
    """Things of the forum, the temple and the villa. The brazier burns, the
    fountain runs and the olive press's stone turns in "run"; the chariot's
    wheels turn in "drive" (meta wheels)."""
    rng = _rng("prop", variant, seed)
    m = _model(f"classical_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    collide = True
    with uv_density(1.0):
        if variant == "statue":
            H.floor_slab(b, -0.6, -0.6, 0.6, 0.6, -0.05, 1.2, "marble", "marble", 1.0)
            b.merge(box(1.0, 0.3, 0.02, "inscription", center=(0.0, 0.7, 0.61)))
            mat = rng.pick(["marble_white", "bronze", "marble_white", "alabaster"])
            _figure(b, rng.uniform(1.9, 2.3), mat, rng.randrange(3), (0.0, 1.2, 0.0))
        elif variant == "bust":
            b.merge(box(0.36, 1.25, 0.36, "marble", center=(0.0, 0.62, 0.0), top=(0.85, 0.85)))
            b.merge(box(0.5, 0.06, 0.4, "marble", center=(0.0, 1.27, 0.0)))
            mat = rng.pick(["marble_white", "bronze", "alabaster"])
            b.merge(S.lathe([(0.26, 1.3), (0.24, 1.42), (0.1, 1.55), (0.0, 1.56)], 10, mat))
            b.merge(sphere(0.13, mat, 4, 8, (0.0, 1.69, 0.0), (0.9, 1.15, 1.0)))
            b.merge(sphere(0.03, mat, 2, 4, (0.0, 1.66, 0.13)))
            if rng.random() < 0.5:                                      # a laurel wreath
                for k in range(10):
                    a = TAU * k / 10
                    b.merge(sphere(0.03, "laurel", 2, 4, (math.cos(a) * 0.12, 1.76, math.sin(a) * 0.13), (1.0, 0.5, 1.8)))
        elif variant == "altar":
            H.floor_slab(b, -0.9, -0.6, 0.9, 0.6, -0.05, 0.2, "marble", "marble", 1.0)
            b.merge(box(1.4, 0.8, 0.9, "marble_white", center=(0.0, 0.6, 0.0)))
            for sz in (-1, 1):
                b.merge(box(1.2, 0.5, 0.02, "frieze", center=(0.0, 0.6, sz * 0.46)))
            b.merge(box(1.6, 0.12, 1.1, "marble", center=(0.0, 1.06, 0.0)))
            for sx in (-1, 1):                                          # bolster scrolls on the top
                b.merge(cylinder(0.1, 0.1, 1.1, "marble_white", 8, "z", (sx * 0.7, 1.18, 0.0)))
            b.merge(box(0.6, 0.06, 0.5, "ash", center=(0.0, 1.15, 0.0)))
            asm.add_socket(m, "offering", (0.0, 1.18, 0.0), (0.0, 1.0, 0.0), part="body", kind="prop")
        elif variant == "brazier":
            for k in range(3):
                a = TAU * k / 3
                b.merge(N.limb([(math.cos(a) * 0.35, 0.0, math.sin(a) * 0.35), (math.cos(a) * 0.15, 0.55,
                                                                                 math.sin(a) * 0.15),
                                (math.cos(a) * 0.28, 0.95, math.sin(a) * 0.28)], [0.03, 0.03, 0.025], "bronze", 5))
            b.merge(S.lathe([(0.0, 0.9), (0.3, 0.92), (0.45, 1.1), (0.47, 1.15)], 12, "bronze", caps=False, follow=False))
            b.merge(cylinder(0.42, 0.42, 0.04, "char", 12, "y", (0.0, 1.08, 0.0)))
            flame = Mesh()
            N.fire(flame, 0.0, 0.25)
            m.add("flame", flame, (0.0, 1.1, 0.0), parent="body")
            H.joint(m, "flame", "y", -0.3, 0.3)
            asm.add_socket(m, "light", (0.0, 1.5, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta["light"] = "fire"
        elif variant == "amphora_rack":
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(box(0.08, 1.4, 0.08, "dark_wood", center=(sx * 1.1, 0.7, sz * 0.35)))
            for y in (0.25, 0.85):
                for sz in (-1, 1):
                    b.merge(box(2.3, 0.06, 0.06, "dark_wood", center=(0.0, y, sz * 0.35)))
            for row, y in enumerate((0.27, 0.87)):
                for k in range(5):
                    if rng.random() < 0.15:
                        continue
                    _amphora(b, -0.9 + k * 0.45, 0.0, 0.62, rng.pick(["terracotta", "terracotta", "pottery_figure"]),
                             y - 0.05, 0.12 * rng.uniform(-1, 1))
            _amphora(b, 1.5, 0.3, 0.7, "terracotta")
        elif variant == "urn":
            h = rng.uniform(0.8, 1.2)
            b.merge(S.lathe([(0.0, 0.0), (h * 0.16, 0.0), (h * 0.1, h * 0.1), (h * 0.3, h * 0.45), (h * 0.26, h * 0.62),
                             (h * 0.18, h * 0.72), (h * 0.24, h * 0.8), (h * 0.24, h * 0.84), (h * 0.18, h * 0.84)],
                            12, "terracotta", seg_mats=["terracotta", "terracotta", "pottery_figure", "pottery_figure",
                                                        "terracotta", "terracotta", "marble_black", "marble_black"],
                            caps=False))
            for sx in (-1, 1):
                b.merge(N.limb([(sx * h * 0.25, h * 0.6, 0.0), (sx * h * 0.38, h * 0.62, 0.0), (sx * h * 0.38, h * 0.48,
                                                                                               0.0),
                                (sx * h * 0.28, h * 0.42, 0.0)], [0.02] * 4, "terracotta", 4))
        elif variant == "fountain":
            b.merge(S.lathe([(2.0, 0.0), (2.0, 0.55), (1.85, 0.55), (1.85, 0.15)], 20, "marble", follow=True,
                            caps=False))
            b.merge(cylinder(1.85, 1.85, 0.02, "mosaic", 20, "y", (0.0, 0.15, 0.0)))
            N.water(b, [(math.cos(TAU * k / 20) * 1.84, math.sin(TAU * k / 20) * 1.84) for k in range(20)], 0.42, "water")
            b.merge(cylinder(0.25, 0.3, 1.4, "marble_white", 10, "y", (0.0, 0.7, 0.0)))
            b.merge(S.lathe([(0.0, 1.4), (0.7, 1.45), (0.8, 1.6), (0.7, 1.62)], 14, "marble_white", caps=False))
            _figure(b, 0.9, "bronze", 1, (0.0, 1.45, 0.0))
            spray = Mesh()
            for k in range(6):
                a = TAU * k / 6
                spray.merge(N.limb([(math.cos(a) * 0.7, 1.55, math.sin(a) * 0.7), (math.cos(a) * 1.1, 1.3, math.sin(a) * 1.1),
                                    (math.cos(a) * 1.3, 0.45, math.sin(a) * 1.3)], [0.03, 0.04, 0.05], "water", 4))
            m.add("spray", spray, (0.0, 0.0, 0.0), parent="body")
            H.joint(m, "spray", "y", 0.0, TAU / 6, spin=TAU / 6)
            m.meta["water"] = True
        elif variant == "sundial":
            b.merge(cylinder(0.22, 0.28, 1.0, "marble", 10, "y", (0.0, 0.5, 0.0)))
            b.merge(S.lathe([(0.0, 1.0), (0.45, 1.0), (0.48, 1.08), (0.0, 1.08)], 16, "travertine"))
            b.merge(box(0.6, 0.002, 0.6, "inscription", center=(0.0, 1.081, 0.0)))
            fin(b, [(0.0, 1.08, -0.3), (0.0, 1.08, 0.2), (0.0, 1.38, -0.3)], "bronze")
        elif variant == "chariot":
            box_ = Mesh()
            box_.merge(box(1.2, 0.08, 1.0, "dark_wood", center=(0.0, 0.6, 0.0)))
            for pts in ([(-0.6, 0.6, 0.5), (0.6, 0.6, 0.5), (0.5, 1.3, 0.55), (-0.5, 1.3, 0.55)],
                        [(-0.6, 0.6, 0.5), (-0.6, 0.6, -0.4), (-0.6, 1.0, -0.4), (-0.5, 1.3, 0.55)],
                        [(0.6, 0.6, 0.5), (0.6, 0.6, -0.4), (0.6, 1.0, -0.4), (0.5, 1.3, 0.55)]):
                fin(box_, pts, "bronze_shield" if pts[0][2] == pts[1][2] else "bronze")
            b.merge(box_)
            b.merge(cylinder(0.04, 0.04, 1.7, "dark_wood", 6, "x", (0.0, 0.55, -0.1)))
            b.merge(N.limb([(0.0, 0.58, 0.4), (0.0, 0.8, 1.6), (0.0, 1.0, 2.4)], [0.05, 0.045, 0.04], "dark_wood", 5))
            b.merge(box(1.4, 0.06, 0.06, "dark_wood", center=(0.0, 1.0, 2.35)))   # the yoke
            wheels = []
            for sx, name in ((-1, "wheel_l"), (1, "wheel_r")):
                m.add(name, H.wheel(0.55, 0.08, hub="dark_wood", spokes=6, rim="bronze"), (sx * 0.8, 0.55, -0.1),
                      parent="body")
                wheels.append(name)
            m.meta.update(wheels=wheels, wheel_radius=0.55, kind="vehicle", seat=[0.0, 0.64, 0.0], horses=2)
            asm.add_socket(m, "driver", (0.0, 0.64, 0.0), (0.0, 0.0, 1.0), part="body", kind="seat")
            asm.add_socket(m, "hitch", (0.0, 1.0, 2.4), (0.0, 0.0, 1.0), part="body", kind="hitch")
        elif variant == "tripod":
            for k in range(3):
                a = TAU * k / 3
                b.merge(N.limb([(math.cos(a) * 0.45, 0.0, math.sin(a) * 0.45), (math.cos(a) * 0.32, 1.2, math.sin(a) * 0.32)],
                               [0.03, 0.025], "bronze", 5))
                b.merge(sphere(0.06, "bronze", 2, 5, (math.cos(a) * 0.45, 0.04, math.sin(a) * 0.45)))
            b.merge(S.lathe([(0.0, 1.0), (0.3, 1.05), (0.42, 1.25), (0.4, 1.35)], 12, "bronze", caps=False))
            for k in range(3):
                a = TAU * k / 3 + 0.5
                b.merge(N.limb([(math.cos(a) * 0.4, 1.33, math.sin(a) * 0.4), (math.cos(a) * 0.4, 1.58, math.sin(a) * 0.4)],
                               [0.015, 0.015], "gold", 4))
        elif variant == "scroll_shelf":
            W, D, h = 1.6, 0.45, 1.9
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.0, h, "dark_wood", 1.0, "blr")
            for k in range(5):
                y = 0.05 + k * (h - 0.1) / 4
                b.merge(box(W, 0.04, D, "dark_wood", center=(0.0, y, 0.0)))
                if k == 4:
                    continue
                for c in range(4):                                      # cubbies of scrolls
                    b.merge(box(0.02, (h - 0.1) / 4, D, "dark_wood", center=(-W / 2 + c * W / 4, y + (h - 0.1) / 8, 0.0)))
                for j in range(rng.randrange(6, 12)):
                    x = -W / 2 + 0.08 + rng.uniform(0, W - 0.16)
                    yy = y + 0.07 + (j % 3) * 0.08
                    b.merge(cylinder(0.04, 0.04, D * 0.9, rng.pick(["linen", "linen", "cloth_red", "canvas"]), 6, "z",
                                     (x, yy, 0.02)))
        elif variant == "olive_press":
            b.merge(S.lathe([(1.3, 0.0), (1.3, 0.8), (1.1, 0.8), (1.1, 0.6), (0.3, 0.6)], 18, "stone", follow=True))
            b.merge(cylinder(0.18, 0.18, 1.0, "stone", 8, "y", (0.0, 1.0, 0.0)))
            mill = Mesh()
            for sx in (-1, 1):                                          # two upright millstones on one axle
                mill.merge(cylinder(0.5, 0.5, 0.28, "limestone_blocks", 14, "x", (sx * 0.55, 0.5, 0.0)))
            mill.merge(cylinder(0.05, 0.05, 2.8, "dark_wood", 6, "x", (0.0, 0.5, 0.0)))
            m.add("mill", mill, (0.0, 0.6, 0.0), parent="body")
            H.joint(m, "mill", "y", 0.0, TAU, spin=TAU)
            b.merge(cylinder(0.04, 0.04, 0.6, "bronze", 6, "x", (1.45, 0.5, 0.0)))
            _amphora(b, 1.7, 0.6, 0.6, "terracotta")
            m.meta["work"] = "press"
        else:
            raise ValueError(variant)
    if variant not in ("brazier", "fountain", "chariot", "olive_press"):
        m.parts["body"].mesh = floor(b)
    meta_size(m)
    if collide:
        lo, hi = b.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.8, 0.0, lo[2] * 0.8), (hi[0] * 0.8, hi[1], hi[2] * 0.8))
    return m


def prop_clips(variant, seed=0):
    build = lambda: prop(variant, seed)  # noqa: E731
    if variant == "chariot":
        return H.drive_clips(build, math.pi / 3)
    if variant in ("brazier", "fountain", "olive_press"):
        return asm.joint_clips(build, 8, 8, "run")
    return H.idle(build)


# --------------------------------------------------------------------------- plants

PLANTS = ["olive_tree", "cypress", "stone_pine", "laurel_bush", "vine_pergola", "acanthus"]


def plant(variant="olive_tree", seed=0):
    """Plants of a dry, warm shore. Their crowns sway in "sway"."""
    rng = _rng("plant", variant, seed)
    m = _model(f"classical_{variant}_{seed}", "plant")
    b = Mesh()
    m.add("body", b)
    crown = Mesh()
    pivot = (0.0, 0.0, 0.0)
    with uv_density(1.0):
        if variant == "olive_tree":
            h = rng.uniform(3.0, 4.5)
            for k in range(rng.randrange(2, 4)):                        # a gnarled, split trunk
                a = rng.uniform(0, TAU)
                lean = rng.uniform(0.3, 0.8)
                pts = [(0.0, 0.0, 0.0), (math.cos(a) * lean * 0.3, h * 0.25, math.sin(a) * lean * 0.3),
                       (math.cos(a + 0.6) * lean * 0.5, h * 0.45, math.sin(a + 0.6) * lean * 0.5),
                       (math.cos(a) * lean, h * 0.6, math.sin(a) * lean)]
                b.merge(N.limb(pts, [0.24, 0.16, 0.14, 0.09], "olive_bark", 7))
                for j in range(3):
                    aa = a + rng.uniform(-1.2, 1.2)
                    tip = (pts[-1][0] + math.cos(aa) * 1.0, pts[-1][1] + rng.uniform(0.3, 0.9), pts[-1][2] + math.sin(aa) * 1.0)
                    crown.merge(N.limb([pts[-1], tip], [0.07, 0.03], "olive_bark", 5))
                    crown.merge(N.blob(tip, rng.uniform(0.4, 0.6), "olive_leaf", rng, (1.2, 0.65, 1.2), 0.3))
            pivot = (0.0, h * 0.5, 0.0)
            m.meta.update(trunk_radius=0.3, harvest="olives")
        elif variant == "cypress":
            h = rng.uniform(6.0, 9.0)
            b.merge(cylinder(0.12, 0.08, h * 0.3, "bark_dark", 6, "y", (0.0, h * 0.15, 0.0)))
            crown.merge(S.lathe([(0.0, h * 0.08), (0.55, h * 0.2), (0.6, h * 0.45), (0.42, h * 0.75), (0.0, h)], 9,
                                "leaves_dark"))
            pivot = (0.0, h * 0.1, 0.0)
            m.meta["trunk_radius"] = 0.12
        elif variant == "stone_pine":
            h = rng.uniform(7.0, 10.0)
            lean = rng.uniform(0.2, 0.8)
            tr, top = N.trunk(h * 0.8, 0.28, 0.14, rng, "bark", lean * 0.1, 4, 7)
            b.merge(tr)
            for k in range(rng.randrange(3, 5)):
                a = TAU * k / 4 + rng.uniform(-0.4, 0.4)
                tip = (top[0] + math.cos(a) * 1.8, top[1] + 0.6, top[2] + math.sin(a) * 1.8)
                crown.merge(N.limb([top, tip], [0.1, 0.06], "bark", 5))
            crown.merge(N.blob((top[0], top[1] + 1.0, top[2]), 3.2, "stone_pine", rng, (1.0, 0.32, 1.0), 0.15, 4, 9))
            crown.merge(sphere(3.0, "stone_pine", 3, 9, (top[0], top[1] + 0.85, top[2]), (1.0, 0.12, 1.0)))
            pivot = (top[0], top[1] - 1.0, top[2])
            m.meta["trunk_radius"] = 0.28
        elif variant == "laurel_bush":
            for _ in range(rng.randrange(4, 7)):
                c = (rng.uniform(-0.5, 0.5), rng.uniform(0.5, 1.3), rng.uniform(-0.5, 0.5))
                crown.merge(N.blob(c, rng.uniform(0.45, 0.7), "laurel", rng, (1.0, 0.9, 1.0), 0.25))
            b.merge(N.tuft(rng, 4, 0.5, 0.2, "bark", 0.03, 0.2))
        elif variant == "vine_pergola":
            W, D, h = 3.2, 2.4, 2.4
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(cylinder(0.1, 0.1, h, "marble_white", 8, "y", (sx * W / 2, h / 2, sz * D / 2)))
                b.merge(box(0.12, 0.12, D + 0.6, "oak", center=(sx * W / 2, h + 0.06, 0.0)))
            for k in range(6):
                b.merge(box(W + 0.6, 0.08, 0.08, "oak", center=(0.0, h + 0.16, -D / 2 - 0.2 + k * (D + 0.4) / 5)))
            for sx in (-1, 1):
                b.merge(N.limb([(sx * W / 2 + 0.15, 0.0, D / 2), (sx * W / 2 + 0.2, h * 0.5, D / 2 - 0.1),
                                (sx * W / 2 + 0.1, h + 0.2, D / 2 - 0.3)], [0.05, 0.04, 0.03], "olive_bark", 5))
            for k in range(14):
                x, z = rng.uniform(-W / 2, W / 2), rng.uniform(-D / 2, D / 2)
                w = rng.uniform(0.5, 0.9)
                crown.poly([(x - w, h + 0.24, z - w), (x + w, h + 0.24, z - w * 0.8), (x + w * 0.8, h + 0.24, z + w),
                            (x - w, h + 0.24, z + w * 0.8)], "grape_vine")
                crown.poly([(x - w, h + 0.22, z + w * 0.8), (x + w * 0.8, h + 0.22, z + w), (x + w, h + 0.22, z - w * 0.8),
                            (x - w, h + 0.22, z - w)], "grape_vine")
            for k in range(rng.randrange(5, 9)):                         # bunches of grapes hanging down
                x, z = rng.uniform(-W / 2 + 0.3, W / 2 - 0.3), rng.uniform(-D / 2 + 0.3, D / 2 - 0.3)
                crown.merge(sphere(0.12, "cloth_purple", 2, 6, (x, h - 0.05, z), (0.8, 1.4, 0.8)))
            pivot = (0.0, h, 0.0)
            asm.add_socket(m, "shade", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, h, D / 2))
        elif variant == "acanthus":
            for k in range(rng.randrange(7, 11)):
                a = TAU * k / 9 + rng.uniform(-0.2, 0.2)
                L = rng.uniform(0.5, 0.8)
                c, s = math.cos(a), math.sin(a)
                for side in (-1, 1):
                    fin(crown, [(0.0, 0.05, 0.0), (c * L * 0.5 - s * side * 0.18, L * 0.5, s * L * 0.5 + c * side * 0.18),
                                (c * L, L * 0.45, s * L)], "laurel")
            for k in range(rng.randrange(1, 3)):                        # a flower spike or two
                x, z = rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15)
                h = rng.uniform(0.9, 1.3)
                crown.merge(N.limb([(x, 0.0, z), (x, h, z)], [0.02, 0.01], "laurel", 4))
                for j in range(5):
                    crown.merge(sphere(0.04, "cloth_purple", 2, 4, (x, h * (0.6 + 0.08 * j), z), (1.0, 1.4, 1.0)))
        else:
            raise ValueError(variant)
    if crown.tris:
        N.sway(m, crown, pivot, 0.02 if variant in ("stone_pine", "cypress", "vine_pergola") else 0.04)
    if b.tris:
        m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def plant_clips(variant, seed=0):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["paving", "travertine", "mosaic", "arena_sand", "grass", "dry_grass", "soil", "gravel"]


def ground(variant="paving", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"paving": "flagstone", "dry_grass": "dead_grass"}.get(variant, variant)
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 2.0 if variant != "mosaic" else 4.0)
        if variant in ("grass", "dry_grass"):
            for _ in range(rng.randrange(3, 7)):
                c = (rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5))
                m.merge(N.tuft(rng, 6, 0.3, 0.15, "dead_grass" if variant == "dry_grass" else "grass", 0.03, 0.4, c=c),
                        translate(0.0, 0.05, 0.0))
        elif variant == "soil":
            for _ in range(rng.randrange(2, 5)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.rock(rng, rng.uniform(0.08, 0.2), "stone", 0.6, c=c), translate(0.0, 0.05, 0.0))
    return H.one(f"classical_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


PATCHES = ["forum", "sanctuary", "olive_grove", "ruins"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="forum", seed=0, size=32.0, density=1.0):
    """A square of the classical world, size metres a side (8 m steps).
    forum: a paved square with a temple at its head, stoas down the sides,
    statues and a fountain; sanctuary: a round temple and an altar among
    cypresses; olive_grove: rows of olive trees with a press and a vine
    pergola; ruins: a ruined temple among broken and fallen columns."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 2, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    L = scatter.Layer
    extra, keep, paths = [], [], []

    def put(model, x, z, turn=0.0, r=0.0):
        extra.append((model, (x, z), turn))
        if r:
            keep.append((x, z, r))

    def mix_tiles(a, b, cut=0.55):
        return lambda i, j, x, z: ("classical/ground", b if scatter.noise(x, z, 16.0, seed) > cut else a)

    scrub = L("classical/plant", {"laurel_bush": 2, "acanthus": 3, "cypress": 1}, 6.0, 0.4 * dens, 0.3, 0.8, 4)
    if variant == "forum":
        tiles = lambda i, j, x, z: ("classical/ground", "paving" if abs(x) < half - 4 and abs(z) < half - 4 else  # noqa
                                    "dry_grass")
        if half >= 16:
            put(_kit("classical/temple", "prostyle", seed), 0.0, -half + 7.0, 0.0, 7.0)
            for sx in (-1, 1):
                put(_kit("classical/building", "stoa", seed + (sx > 0)), sx * (half - 4.5), 2.0, -sx * math.pi / 2, 0.0)
                keep.append((sx * (half - 4.5), 2.0, 5.0))
        put(_kit("classical/prop", "fountain", seed), 0.0, 3.0, 0.0, 2.4)
        for k, (x, z) in enumerate(((-4.0, 6.0), (4.0, 6.0), (-4.0, 0.0), (4.0, 0.0))):
            put(_kit("classical/prop", "statue", seed + k), x, z, math.pi if z > 3 else 0.0, 0.9)
        paths.append(([(0.0, half), (0.0, -half + 9.0)], 3.0))
        layers = [L("classical/prop", {"bust": 1, "amphora_rack": 1, "urn": 2, "brazier": 1}, 6.0, 0.3 * dens, 0.2, 0.8,
                    3)]
    elif variant == "sanctuary":
        tiles = mix_tiles("grass", "dry_grass", 0.55)
        put(_kit("classical/temple", "tholos", seed), 0.0, -2.0, 0.0, 6.5)
        put(_kit("classical/prop", "altar", seed), 0.0, 6.5, 0.0, 1.2)
        for sx in (-1, 1):
            put(_kit("classical/prop", "brazier", seed + sx), sx * 2.0, 6.5, 0.0, 0.6)
            put(_kit("classical/prop", "tripod", seed + sx), sx * 5.5, 3.5, 0.0, 0.6)
        paths.append(([(0.0, half), (0.0, 7.5)], 2.5))
        layers = [L("classical/plant", {"cypress": 3, "laurel_bush": 2, "olive_tree": 1}, 4.0, 0.6 * dens, 0.3, 1.0, 4),
                  L("classical/column", {"broken": 1, "fallen": 1}, 9.0, 0.2 * dens, 0.0, 1.5, 3)]
    elif variant == "olive_grove":
        tiles = mix_tiles("soil", "dry_grass", 0.6)
        put(_kit("classical/prop", "olive_press", seed), half - 5.0, half - 5.0, 0.0, 2.2)
        put(_kit("classical/plant", "vine_pergola", seed), half - 5.0, half - 10.0, 0.0, 2.4)
        put(_kit("classical/prop", "amphora_rack", seed), half - 9.0, half - 4.0, 0.0, 1.4)
        for i in range(-3, 4):
            for j in range(-3, 4):
                x, z = i * 5.0 + (j % 2) * 1.5, j * 5.0
                if abs(x) > half - 2.0 or abs(z) > half - 2.0 or (x > half - 12 and z > half - 13):
                    continue
                if rng.random() < 0.85 * dens:
                    put(_kit("classical/plant", "olive_tree", seed + i * 7 + j), x + rng.uniform(-0.6, 0.6),
                        z + rng.uniform(-0.6, 0.6), rng.uniform(0, TAU), 1.8)
        layers = [L("classical/plant", {"acanthus": 1}, 6.0, 0.2 * dens, 0.2, 0.5, 2)]
    elif variant == "ruins":
        tiles = mix_tiles("dry_grass", "grass", 0.5)
        if half >= 16:
            put(_kit("classical/temple", "ruined", seed), 0.0, 0.0, rng.uniform(-0.3, 0.3), 12.0)
        layers = [L("classical/column", {"broken": 3, "fallen": 2, "doric": 0.5}, 7.0, 0.5 * dens, 0.3, 1.6, 4),
                  scrub, L("classical/plant", {"olive_tree": 1, "stone_pine": 1}, 9.0, 0.3 * dens, 0.2, 2.0, 3)]
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"classical_patch_{variant}_{seed}", LAYOUT, extra)


def _order(default="auto"):
    return {"order": Param(default, doc="the column order", choices=["auto"] + list(ORDERS))}


register("classical", "temple", temple, TEMPLES, ("classical", "building", "temple"), LAYOUT, params=_order(),
         doc="a colonnaded temple, a small porch-fronted one, a round one and a ruin, all facing +z")
register("classical", "column", column_asset, COLUMNS, ("classical", "prop", "column"), LAYOUT,
         params={"height": Param(0.0, 0.0, 20.0, "column height in metres (0: 4.5 to 6 m)")},
         doc="doric, ionic and corinthian columns on plinths, a broken one and a fallen one")
register("classical", "building", building, BUILDINGS, ("classical", "building"), LAYOUT,
         params={"length": Param(0.0, 0.0, 120.0, "an aqueduct's run in metres (0: 16 m)")},
         doc="an open-air theatre, an arena, an aqueduct, a stoa, a triumphal arch, a courtyard villa, a "
             "town house, a shop and a block of flats")
register("classical", "ship", ship, SHIPS, ("classical", "vehicle", "boat", "sea"), LAYOUT, clips=ship_clips,
         doc="a war galley with a bronze ram, a two-banked bireme, a merchant ship with its cargo and a fishing boat")
register("classical", "prop", prop, PROPS, ("classical", "prop"), LAYOUT, clips=prop_clips,
         doc="statues, busts, an altar, a brazier, amphorae, an urn, a fountain, a sundial, a chariot, a tripod, a scroll "
             "shelf and an olive press")
register("classical", "plant", plant, PLANTS, ("classical", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="an olive tree, a cypress, a stone pine, a laurel bush, a vine pergola and acanthus")
register("classical", "ground", ground, GROUNDS, ("classical", "tile"), LAYOUT)
register("classical", "patch", patch, PATCHES, ("classical", "scatter"), LAYOUT,
         doc="a forum, a hilltop sanctuary, an olive grove and a field of ruins",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer things than usual")})
