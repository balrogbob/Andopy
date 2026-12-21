"""Step-pyramid city kit: a painted city of stepped temples. Monuments (a
temple pyramid with a stair up its face and a shrine on top, a pyramid
with four stairs, a low platform to build on, a round temple, a ball court
and a colonnaded palace; any of them can stand ruined and overgrown),
homes and city pieces (a house and a round house, a granary on stilts, a
sweat bath, a market stall, a wall of any length and a corbel-arched
gateway), carved and everyday things (a stela, an altar, a serpent's head,
a brazier, painted pots, a grinding stone, a feathered standard and a
seated stone guardian), trees and crops (a silk-cotton tree, cacao, a
palm, maize, agave, squash and chilli), ground tiles and plaza, ball game,
farm, market and ruins patches (atlas layout "ember", shared with the
volcanic kit). The designs are original, drawn from no one site.

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Monuments are walkable: a "stairs" socket
at the foot of the stair, "summit" on top at meta["top"], a "door" at any
shrine; the platform's flat top is a "top" socket. The wall runs along +x
from x = 0 with "end_a" / "end_b" sockets. The brazier burns in "burn",
the standard's feathers sway in "sway". Ground tiles are 8 x 8 m, top
surface at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from ..mesh import Mesh, box, cylinder, flat_poly, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import floor, meta_size, recolour

LAYOUT = "ember"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("stepped", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _solid(m, part="body", shrink=0.9):
    lo, hi = m.parts[part].mesh.bounds()
    asm.box_collider(m, part, (lo[0] * shrink, 0.0, lo[2] * shrink), (hi[0] * shrink, hi[1], hi[2] * shrink))


def _ruin(mesh, rng):
    """Paint fades from the stone and moss takes the upward faces."""
    def pick(c, ny, mat):
        if mat.startswith("stucco") or mat in ("step_fret", "plaza_plaster"):
            mat = "temple_stone" if mat != "step_fret" else "temple_carved"
        if ny > 0.7 and scatter.noise(c[0], c[2], 3.0, 7) > 0.45:
            return "temple_moss"
        return mat
    return recolour(mesh, pick)


def _stair(b, x, z_foot, z_top, y_top, width, mat="stair_stone", rail="stucco_red", nz=1.0):
    """A straight stair rising along -z*nz from z_foot (ground) to z_top at
    y_top, with a balustrade either side. Returns the number of steps."""
    n = max(3, int(round(y_top / 0.32)))
    run = (z_foot - z_top) * nz
    d = run / n
    for k in range(n):
        h = y_top * (k + 1) / n
        z = z_foot * nz - (k + 0.5) * d
        b.merge(box(width, h, d + 0.02, mat, center=(x, h / 2, z * nz)))
    for s in (-1, 1):                                                   # sloping balustrades
        xs = x + s * (width / 2 + 0.3)
        pts = []
        for k in range(n):
            h = y_top * (k + 1) / n + 0.25
            z = z_foot * nz - (k + 0.5) * d
            pts.append((k, h, z))
        for k, h, z in pts:
            b.merge(box(0.6, h, d + 0.02, rail, center=(xs, h / 2, z * nz)))
    return n


def _serpent_head(rng, c, nz=1.0, s=1.0):
    """A carved serpent's head with open jaws, looking out along +z*nz."""
    m = Mesh()
    head = box(0.9 * s, 0.7 * s, 1.0 * s, "serpent_scales", center=(0.0, 0.45 * s, 0.0), top=(0.85, 0.8))
    m.merge(head)
    m.merge(box(0.9 * s, 0.25 * s, 0.5 * s, "serpent_scales", center=(0.0, 0.12 * s, 0.6 * s)))       # lower jaw
    m.merge(box(0.95 * s, 0.25 * s, 0.4 * s, "step_fret", center=(0.0, 0.72 * s, 0.6 * s)))            # upper lip
    m.merge(box(0.7 * s, 0.18 * s, 0.1 * s, "stucco_red", center=(0.0, 0.38 * s, 0.75 * s)))           # the gape
    for sx in (-1, 1):
        m.merge(sphere(0.12 * s, "jade", 2, 6, (sx * 0.32 * s, 0.7 * s, 0.38 * s)))                     # eyes
        m.merge(cylinder(0.05 * s, 0.0, 0.2 * s, "stucco_white", 4, "y", (sx * 0.3 * s, 0.32 * s, 0.82 * s)))  # fangs
    if nz < 0:
        m = m.transformed(rot_y(math.pi))
    return m.transformed(translate(c[0], c[1], c[2]))


# --------------------------------------------------------------------------- monuments

MONUMENTS = ["temple_pyramid", "radial_pyramid", "platform", "round_temple", "ball_court", "palace"]


def _tiers(b, rng, base, n, height, body, band, round_=False):
    """Stacked sloping tiers from `base` metres across up to `height`; returns the top's half size."""
    th = height / n
    top_half = base / 2
    for k in range(n):
        size = base * (1 - 0.55 * k / n)
        nxt = base * (1 - 0.55 * (k + 1) / n)
        y0 = k * th
        if round_:
            b.merge(cylinder(size / 2, nxt / 2 + 0.2, th, body, 20, "y", (0.0, y0 + th / 2, 0.0)))
            b.merge(cylinder(nxt / 2 + 0.25, nxt / 2 + 0.25, 0.35, band, 20, "y", (0.0, y0 + th - 0.17, 0.0)))
        else:
            sl = (nxt + 0.4) / size
            b.merge(box(size, th - 0.35, size, body, center=(0.0, y0 + (th - 0.35) / 2, 0.0), top=(sl, sl)))
            b.merge(box(nxt + 0.5, 0.35, nxt + 0.5, band, center=(0.0, y0 + th - 0.175, 0.0)))   # a carved cornice
        top_half = nxt / 2
    return top_half


def _shrine(b, m, y, half_w, half_d, z_c, roof_comb=True):
    """A small temple of red and white stucco on top, its door facing +z, with a pierced roof comb."""
    hw, hd, wh = half_w, half_d, 2.6
    H.walls(b, -hw, z_c - hd, hw, z_c + hd, y, y + wh, "stucco_red", 1.0)
    b.merge(box(1.1, 1.9, 0.12, "paint_black", center=(0.0, y + 0.95, z_c + hd + 0.01)))     # the dark doorway
    b.merge(box(hw * 2 + 0.4, 0.5, hd * 2 + 0.4, "step_fret", center=(0.0, y + wh + 0.25, z_c)))
    b.merge(box(hw * 2 + 0.6, 0.15, hd * 2 + 0.6, "stucco_white", center=(0.0, y + wh + 0.57, z_c)))
    if roof_comb:
        b.merge(box(hw * 1.6, 2.2, 0.35, "roof_comb", center=(0.0, y + wh + 1.75, z_c - hd * 0.3),
                    top=(0.8, 1.0)))
    asm.add_socket(m, "door", (0.0, y, z_c + hd + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")


def monument(variant="temple_pyramid", seed=0, size=0.0, tiers=0, ruined=0):
    """The great monuments. size: the base in metres (0: from the seed);
    tiers: how many (0: from the seed); ruined 1: paint gone, moss on the
    steps and a tree or two rooted in them."""
    rng = _rng("monument", variant, seed)
    m = _model(f"stepped_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    body, band = rng.pick([("stucco_white", "step_fret"), ("limestone_blocks", "step_fret"),
                           ("stucco_ochre", "serpent_scales")])
    with uv_density(1.0):
        if variant == "temple_pyramid":
            S = size or rng.uniform(18.0, 26.0)
            n = tiers or rng.randrange(5, 9)
            Hh = S * rng.uniform(0.5, 0.62)
            top_half = _tiers(b, rng, S, n, Hh, body, band)
            run = Hh * 0.85
            z_foot = top_half + run
            sw = S * 0.22
            _stair(b, 0.0, z_foot, top_half - 0.2, Hh, sw)
            for s in (-1, 1):                                            # serpents guarding the foot of the stair
                b.merge(_serpent_head(rng, (s * (sw / 2 + 0.3), 0.0, z_foot - 0.3)))
            flat_poly([(-top_half, -top_half), (top_half, -top_half), (top_half, top_half), (-top_half, top_half)],
                      Hh + 0.01, "plaza_plaster", cell=2.0, mesh=b)
            _shrine(b, m, Hh, top_half * 0.7, top_half * 0.45, -top_half * 0.35)
            asm.add_socket(m, "summit", (0.0, Hh, top_half * 0.5), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.add_socket(m, "stairs", (0.0, 0.0, z_foot + 0.6), (0.0, 0.0, 1.0), part="body", kind="path")
            m.meta.update(top=round(Hh, 3), tiers=n, base=round(S, 2), stair=[0.0, round(z_foot, 2),
                                                                              round(top_half, 2), round(sw, 2)])
        elif variant == "radial_pyramid":
            S = size or rng.uniform(16.0, 22.0)
            n = tiers or rng.randrange(4, 7)
            Hh = S * rng.uniform(0.42, 0.5)
            top_half = _tiers(b, rng, S, n, Hh, body, band)
            run = Hh * 0.85
            sw = S * 0.2
            for q in range(4):                                           # a stair up every face
                st = Mesh()
                _stair(st, 0.0, top_half + run, top_half - 0.2, Hh, sw)
                b.merge(st.transformed(rot_y(q * math.pi / 2)))
            flat_poly([(-top_half, -top_half), (top_half, -top_half), (top_half, top_half), (-top_half, top_half)],
                      Hh + 0.01, "plaza_plaster", cell=2.0, mesh=b)
            b.merge(cylinder(0.8, 0.8, 0.9, "temple_carved", 10, "y", (0.0, Hh + 0.45, 0.0)))   # an altar on top
            asm.add_socket(m, "summit", (0.0, Hh, 1.4), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.add_socket(m, "stairs", (0.0, 0.0, top_half + run + 0.6), (0.0, 0.0, 1.0), part="body", kind="path")
            m.meta.update(top=round(Hh, 3), tiers=n, base=round(S, 2), stairs_each_side=True)
        elif variant == "platform":
            S = size or rng.uniform(10.0, 14.0)
            n = tiers or 2
            Hh = 0.9 * n
            top_half = _tiers(b, rng, S, n, Hh, body, band)
            run = Hh * 1.2
            _stair(b, 0.0, top_half + run, top_half - 0.2, Hh, S * 0.3)
            flat_poly([(-top_half, -top_half), (top_half, -top_half), (top_half, top_half), (-top_half, top_half)],
                      Hh + 0.01, "plaza_plaster", cell=2.0, mesh=b)
            asm.add_socket(m, "top", (0.0, Hh, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.add_socket(m, "summit", (0.0, Hh, top_half * 0.5), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.add_socket(m, "stairs", (0.0, 0.0, top_half + run + 0.6), (0.0, 0.0, 1.0), part="body", kind="path")
            m.meta.update(top=round(Hh, 3), tiers=n, base=round(S, 2), deck=[round(top_half * 2, 2)] * 2)
        elif variant == "round_temple":
            S = size or rng.uniform(12.0, 16.0)
            n = tiers or 3
            Hh = 1.4 * n
            top_r = _tiers(b, rng, S, n, Hh, body, band, round_=True)
            run = Hh * 1.0
            _stair(b, 0.0, top_r + run, top_r - 0.4, Hh, S * 0.18)
            R = top_r * 0.6
            b.merge(cylinder(R, R, 3.0, "stucco_white", 18, "y", (0.0, Hh + 1.5, 0.0)))
            b.merge(cylinder(R + 0.15, R + 0.15, 0.4, "step_fret", 18, "y", (0.0, Hh + 2.8, 0.0)))
            b.merge(N.cone(R + 0.8, R * 1.4, Hh + 3.0, "thatch", 16, droop=0.3))
            b.merge(box(1.0, 1.9, 0.2, "paint_black", center=(0.0, Hh + 0.95, R)))
            asm.add_socket(m, "door", (0.0, Hh, R + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "summit", (0.0, Hh, R + 0.8), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.add_socket(m, "stairs", (0.0, 0.0, top_r + run + 0.6), (0.0, 0.0, 1.0), part="body", kind="path")
            m.meta.update(top=round(Hh, 3), tiers=n, base=round(S, 2))
        elif variant == "ball_court":
            L = size or rng.uniform(24.0, 30.0)
            alley = 5.0
            for s in (-1, 1):                                            # two long walls with sloping benches
                x = s * (alley / 2 + 2.2)
                b.merge(box(4.4, 1.0, L, body, center=(x, 0.5, 0.0), top=(1.0, 1.0)))
                bench = box(1.6, 1.0, L, "stucco_white", center=(s * (alley / 2 + 0.6), 0.5, 0.0),
                            top=(0.05, 1.0), shift=(s * 0.75, 0.0))
                b.merge(bench)
                b.merge(box(1.2, 4.0, L, body, center=(s * (alley / 2 + 1.8), 3.0, 0.0)))
                b.merge(box(1.4, 0.4, L + 0.2, band, center=(s * (alley / 2 + 1.8), 5.2, 0.0)))
                ring = N.limb([(s * (alley / 2 + 1.15), 3.6 + 0.55 * math.sin(TAU * i / 12),
                                0.55 * math.cos(TAU * i / 12)) for i in range(13)], [0.12] * 13, "temple_carved", 6,
                              caps=False)                               # a stone ring high on each wall
                b.merge(ring)
                b.merge(box(4.4, 0.02, L, "plaza_plaster", center=(x, 1.01, 0.0)))
            flat_poly([(-alley / 2, -L / 2), (alley / 2, -L / 2), (alley / 2, L / 2), (-alley / 2, L / 2)], 0.02,
                      "plaza_plaster", cell=2.0, mesh=b)
            for z in (-L / 2 + 1.0, 0.0, L / 2 - 1.0):                    # markers set in the alley floor
                b.merge(cylinder(0.5, 0.5, 0.03, "temple_carved", 12, "y", (0.0, 0.035, z)))
            for s in (-1, 1):
                asm.box_collider(m, "body", (s * (alley / 2) if s > 0 else -(alley / 2 + 4.4), 0.0, -L / 2),
                                 (alley / 2 + 4.4 if s > 0 else -alley / 2, 5.4, L / 2))
            m.meta.update(field=[round(alley, 2), round(L, 2)], top=5.4)
            asm.add_socket(m, "centre", (0.0, 0.02, 0.0), (0.0, 1.0, 0.0), part="body", kind="spot")
        elif variant == "palace":
            Lx = size or rng.uniform(22.0, 30.0)
            d = 8.0
            py = 1.8
            b.merge(box(Lx + 2.0, py, d + 4.0, body, center=(0.0, py / 2, 0.0)))
            b.merge(box(Lx + 2.3, 0.3, d + 4.3, band, center=(0.0, py - 0.15, 0.0)))
            _stair(b, 0.0, d / 2 + 2.0 + py * 1.2, d / 2 + 1.8, py, 6.0)
            wh = 3.4
            H.walls(b, -Lx / 2, -d / 2, Lx / 2, d / 2 - 2.0, py, py + wh, "stucco_white", 1.0)
            n_c = max(4, int(Lx / 3.0))
            for i in range(n_c + 1):                                     # a colonnade along the front
                x = -Lx / 2 + Lx * i / n_c
                b.merge(box(0.7, wh, 0.7, "stucco_red", center=(x, py + wh / 2, d / 2 - 0.4)))
            b.merge(box(Lx + 0.6, 0.35, d + 0.6, "stucco_white", center=(0.0, py + wh + 0.17, 0.0)))
            b.merge(box(Lx + 0.4, 1.0, d + 0.4, "step_fret", center=(0.0, py + wh + 0.85, 0.0), top=(0.97, 0.9)))
            for i in range(3):                                           # doorways into the rooms
                x = -Lx / 3 + Lx / 3 * i
                b.merge(box(1.2, 2.1, 0.12, "paint_black", center=(x, py + 1.05, d / 2 - 1.98)))
                asm.add_socket(m, f"door_{i}" if i else "door", (x, py, d / 2 - 1.8), (0.0, 0.0, 1.0), part="body",
                               kind="door")
            asm.add_socket(m, "stairs", (0.0, 0.0, d / 2 + 2.0 + py * 1.2 + 0.6), (0.0, 0.0, 1.0), part="body",
                           kind="path")
            asm.add_socket(m, "summit", (0.0, py, d / 2 + 0.5), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta.update(top=py, floor=py)
        else:
            raise ValueError(variant)
    if ruined:
        b = _ruin(b, rng)
        lo, hi = b.bounds()
        for _ in range(rng.randrange(2, 5)):                             # bushes rooted in the steps
            a, d = rng.uniform(0, TAU), rng.uniform(0.3, 0.6) * (hi[0] - lo[0]) / 2
            x, z = math.cos(a) * d, math.sin(a) * d
            b.merge(N.blob((x, 0.6, z), rng.uniform(0.8, 1.3), "leaves_dark", rng, (1.2, 0.8, 1.2), 0.3, 3, 7))
        m.meta["ruined"] = True
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant not in ("ball_court",):
        lo, hi = m.parts["body"].mesh.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.5, 0.0, lo[2] * 0.5), (hi[0] * 0.5, m.meta.get("top", hi[1]),
                                                                       hi[2] * 0.5))
    m.meta["walkable"] = True
    return m


# --------------------------------------------------------------------------- homes and city pieces

BUILDINGS = ["house", "round_house", "granary", "sweat_bath", "market_stall", "wall", "corbel_arch"]


def building(variant="house", seed=0, length=0.0):
    """Homes and city pieces. Houses and the sweat bath have a "door" socket;
    the wall runs `length` metres along +x (0: 10 m); the gateway's corbel
    arch is a "gate" socket."""
    rng = _rng("building", variant, seed)
    m = _model(f"stepped_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "house":
            w, d, py = rng.uniform(4.0, 5.5), rng.uniform(3.0, 3.8), 0.5
            b.merge(box(w + 1.2, py, d + 1.4, "fieldstone", center=(0.0, py / 2, 0.2)))
            wall = rng.pick(["adobe", "stucco_white", "ochre_plaster"])
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, py, py + 2.0, wall, 1.0)
            H.hip_roof(b, -w / 2, -d / 2, w / 2, d / 2, py + 2.0, 2.2, "thatch", 0.6, 0.2, "logs")
            b.merge(box(0.9, 1.7, 0.1, "paint_black", center=(0.0, py + 0.85, d / 2 + 0.01)))
            b.merge(box(1.4, py, 0.6, "fieldstone", center=(0.0, py / 2 - 0.1, d / 2 + 1.0)))
            asm.add_socket(m, "door", (0.0, py, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = py
        elif variant == "round_house":
            R = rng.uniform(2.0, 2.6)
            b.merge(cylinder(R + 0.4, R + 0.4, 0.4, "fieldstone", 14, "y", (0.0, 0.2, 0.0)))
            b.merge(cylinder(R, R, 1.9, "adobe", 14, "y", (0.0, 0.4 + 0.95, 0.0)))
            b.merge(N.cone(R + 0.7, 2.6, 2.3, "thatch", 14, droop=0.3))
            b.merge(box(0.8, 1.6, 0.2, "paint_black", center=(0.0, 0.4 + 0.8, R)))
            asm.add_socket(m, "door", (0.0, 0.4, R + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = 0.4
        elif variant == "granary":
            y = 1.4
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.0, -0.05, sz * 1.0), (sx * 1.0, y, sz * 1.0)], [0.12, 0.1], "logs", 6))
            b.merge(box(2.6, 0.15, 2.6, "planks", center=(0.0, y, 0.0)))
            b.merge(cylinder(1.1, 1.2, 1.6, "woven_mat", 12, "y", (0.0, y + 0.9, 0.0)))
            b.merge(N.cone(1.6, 1.6, y + 1.7, "thatch", 12, droop=0.2))
            b.merge(cylinder(0.04, 0.04, 1.9, "logs", 4, "z", (0.0, y * 0.5, 1.4)))     # a notched log ladder
            for i in range(3):
                b.merge(sphere(0.12, "maize_cob", 2, 6, (0.4 * (i - 1), y + 0.15, 1.2), (0.7, 1.6, 0.7)))
        elif variant == "sweat_bath":
            b.merge(sphere(2.0, "fieldstone", 4, 12, (0.0, 0.0, 0.0), (1.0, 0.7, 1.2), hemisphere=True))
            b.merge(box(0.9, 0.9, 1.0, "fieldstone", center=(0.0, 0.45, 2.2)))
            b.merge(box(0.6, 0.7, 0.1, "paint_black", center=(0.0, 0.35, 2.71)))
            b.merge(cylinder(0.2, 0.2, 0.6, "fieldstone", 8, "y", (0.0, 1.5, -0.6)))     # the smoke hole
            asm.add_socket(m, "door", (0.0, 0.0, 2.8), (0.0, 0.0, 1.0), part="body", kind="door")
        elif variant == "market_stall":
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.4, -0.05, sz * 1.0), (sx * 1.4, 2.2, sz * 1.0)], [0.07, 0.06], "logs", 5))
            H.hip_roof(b, -1.5, -1.1, 1.5, 1.1, 2.2, 0.9, "thatch", 0.4, 0.12, "logs")
            b.merge(box(3.0, 0.06, 2.2, "woven_mat", center=(0.0, 0.04, 0.0)))
            goods = rng.pick(["pots", "maize", "cacao", "cloth"])
            for i in range(6):
                x, z = -1.0 + (i % 3) * 1.0, -0.4 + (i // 3) * 0.8
                if goods == "pots":
                    b.merge(sphere(0.25, "pottery_painted", 3, 8, (x, 0.25, z), (1.0, 1.1, 1.0)))
                elif goods == "maize":
                    for j in range(3):
                        b.merge(sphere(0.07, "maize_cob", 2, 6, (x + j * 0.12 - 0.12, 0.12, z), (0.8, 0.8, 2.2)))
                elif goods == "cacao":
                    b.merge(sphere(0.18, "cacao_pod", 3, 7, (x, 0.16, z), (0.8, 0.8, 1.4)))
                else:
                    b.merge(box(0.6, 0.15, 0.45, rng.pick(["cloth_woven", "wool_red", "cloth_teal"]),
                                center=(x, 0.1, z)))
            asm.add_socket(m, "trader", (0.0, 0.0, -1.4), (0.0, 0.0, 1.0), part="body", kind="spot")
            m.meta["goods"] = goods
        elif variant == "wall":
            L = length or 10.0
            b.merge(box(L, 2.2, 0.9, "fieldstone", center=(L / 2, 1.1, 0.0), top=(1.0, 0.8)))
            b.merge(box(L, 0.08, 0.95, "stucco_white", center=(L / 2, 2.24, 0.0)))
            b.merge(box(L, 0.9, 0.04, "stucco_white", center=(L / 2, 1.5, 0.43)))
            asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            asm.box_collider(m, "body", (0.0, 0.0, -0.45), (L, 2.3, 0.45))
            m.meta["length"] = L
        elif variant == "corbel_arch":
            w, d, hh = 2.4, 3.0, 4.2
            for s in (-1, 1):                                            # piers and courses stepping in to a point
                b.merge(box(2.0, 2.4, d, "limestone_blocks", center=(s * (w / 2 + 1.0), 1.2, 0.0)))
                for k in range(5):
                    y = 2.4 + k * 0.36
                    inset = w / 2 - (k + 1) * (w / 2) / 5.4
                    b.merge(box(2.0 + w / 2 - inset, 0.36, d, "limestone_blocks",
                                center=(s * (inset + (2.0 + w / 2 - inset) / 2), y + 0.18, 0.0)))
            b.merge(box(w + 4.4, 0.6, d + 0.2, "step_fret", center=(0.0, hh + 0.3, 0.0)))
            b.merge(box(w + 4.6, 0.2, d + 0.4, "stucco_white", center=(0.0, hh + 0.7, 0.0)))
            asm.add_socket(m, "gate", (0.0, 0.0, d / 2), (0.0, 0.0, 1.0), part="body", kind="door")
            for s in (-1, 1):
                asm.box_collider(m, "body", (s * (w / 2) if s > 0 else -(w / 2 + 2.0), 0.0, -d / 2),
                                 (w / 2 + 2.0 if s > 0 else -w / 2, hh, d / 2))
            m.meta["opening"] = [w, 2.4]
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant in ("house", "round_house", "granary", "sweat_bath"):
        _solid(m)
    return m


# --------------------------------------------------------------------------- carved and everyday things

PROPS = ["stela", "altar", "serpent_head", "brazier", "pottery", "grinding_stone", "feather_standard", "guardian"]


def prop(variant="stela", seed=0):
    """Carved stones and everyday things. The brazier burns in "burn" (a
    "light" socket); the feathered standard sways in "sway". The carving is
    a pattern, not writing."""
    rng = _rng("prop", variant, seed)
    m = _model(f"stepped_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "stela":
            h = rng.uniform(2.6, 3.6)
            b.merge(box(1.4, 0.3, 0.9, "limestone_blocks", center=(0.0, 0.15, 0.0)))
            b.merge(box(1.0, h, 0.4, "temple_carved", center=(0.0, 0.3 + h / 2, 0.0), top=(0.95, 1.0)))
            b.merge(box(1.02, 0.3, 0.42, "step_fret", center=(0.0, 0.3 + h - 0.15, 0.0)))
            b.merge(box(1.2, 0.25, 1.2, "temple_carved", center=(0.0, 0.12, 1.2), top=(0.9, 0.9)))   # its altar
        elif variant == "altar":
            b.merge(cylinder(0.9, 0.95, 0.8, "temple_carved", 14, "y", (0.0, 0.4, 0.0)))
            b.merge(cylinder(0.92, 0.92, 0.12, "step_fret", 14, "y", (0.0, 0.74, 0.0)))
            b.merge(cylinder(0.3, 0.3, 0.06, "stucco_red", 10, "y", (0.0, 0.83, 0.0)))
        elif variant == "serpent_head":
            b.merge(_serpent_head(rng, (0.0, 0.0, 0.0), 1.0, 1.6))
        elif variant == "brazier":
            b.merge(cylinder(0.35, 0.45, 0.8, "temple_carved", 10, "y", (0.0, 0.4, 0.0)))
            b.merge(cylinder(0.55, 0.35, 0.3, "pottery_painted", 12, "y", (0.0, 0.95, 0.0)))
            b.merge(cylinder(0.5, 0.5, 0.02, "char", 12, "y", (0.0, 1.06, 0.0)))
            flame = Mesh()
            N.fire(flame, 0.0, 0.25)
            m.add("flame", flame, offset=(0.0, 1.07, 0.0), parent="body")
            H.joint(m, "flame", "y", -0.5, 0.5)
            asm.add_socket(m, "light", (0.0, 1.5, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "pottery":
            for k in range(rng.randrange(3, 6)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.7)
                s = rng.uniform(0.18, 0.35)
                c = (math.cos(a) * d, s, math.sin(a) * d)
                b.merge(sphere(s, rng.pick(["pottery_painted", "terracotta", "clay"]), 3, 9, c, (1.0, 1.1, 1.0)))
                b.merge(cylinder(s * 0.5, s * 0.6, s * 0.4, "terracotta", 8, "y", (c[0], c[1] + s * 1.15, c[2])))
        elif variant == "grinding_stone":
            b.merge(box(0.9, 0.25, 0.5, "basalt", center=(0.0, 0.2, 0.0), top=(1.0, 1.0), shift=(0.0, 0.0)))
            for sx in (-1, 1):
                b.merge(box(0.12, 0.15, 0.4, "basalt", center=(sx * 0.35, 0.07, 0.0)))
            b.merge(cylinder(0.07, 0.07, 0.55, "basalt", 8, "z", (0.0, 0.38, 0.0)))
            for i in range(4):
                b.merge(sphere(0.06, "maize_cob", 2, 6, (0.6 + 0.12 * i, 0.06, 0.3), (0.8, 0.8, 2.2)))
            b.merge(cylinder(0.25, 0.2, 0.25, "pottery_painted", 10, "y", (-0.7, 0.13, 0.3)))
        elif variant == "feather_standard":
            b.merge(cylinder(0.3, 0.35, 0.4, "temple_carved", 8, "y", (0.0, 0.2, 0.0)))
            b.merge(N.limb([(0.0, 0.3, 0.0), (0.0, 3.6, 0.0)], [0.05, 0.04], "dark_wood", 5))
            fan = Mesh()
            for k in range(11):                                          # a fan of long tail feathers
                a = -1.1 + 2.2 * k / 10
                dz = 0.012 * (k - 5)                                     # each a little behind the last
                path = [(0.0, 0.0, dz), (math.sin(a) * 0.6, math.cos(a) * 0.6, dz),
                        (math.sin(a) * 1.3, math.cos(a) * 1.25 - 0.1, dz)]
                N.strip(path, [0.05, 0.16, 0.0], "quetzal_feather", side=(math.cos(a), -math.sin(a), 0.0), m=fan)
            fan.merge(sphere(0.18, "jade", 2, 8))
            m.add("feathers", fan, offset=(0.0, 3.6, 0.0), parent="body")
            H.joint(m, "feathers", "z", -0.08, 0.08)
        elif variant == "guardian":
            b.merge(box(1.4, 0.5, 1.2, "limestone_blocks", center=(0.0, 0.25, 0.0)))
            b.merge(box(1.0, 1.1, 0.8, "temple_stone", center=(0.0, 1.05, -0.1)))         # a seated body
            b.merge(box(1.0, 0.35, 0.7, "temple_stone", center=(0.0, 0.68, 0.4)))         # knees
            b.merge(box(0.7, 0.75, 0.7, "temple_carved", center=(0.0, 1.95, -0.05)))       # head
            b.merge(box(1.1, 0.45, 0.2, "step_fret", center=(0.0, 2.45, -0.2)))            # a headdress
            for sx in (-1, 1):
                b.merge(box(0.2, 0.6, 0.6, "temple_stone", center=(sx * 0.6, 1.1, 0.15)))   # arms
                b.merge(sphere(0.08, "jade", 2, 6, (sx * 0.17, 2.05, 0.31)))               # inlaid eyes
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant in ("stela", "altar", "serpent_head", "guardian"):
        _solid(m)
    return m


def prop_clips(variant, seed):
    if variant == "brazier":
        return asm.joint_clips(lambda: prop(variant, seed), 8, 6, "burn")
    if variant == "feather_standard":
        return asm.joint_clips(lambda: prop(variant, seed), 8, 4, "sway")
    return H.idle(lambda: prop(variant, seed))


# --------------------------------------------------------------------------- trees and crops

TREES = ["silk_cotton", "cacao", "palm"]


def tree(variant="silk_cotton", seed=0, height=0.0):
    """A great buttressed silk-cotton tree, a cacao tree hung with pods and a
    palm. height 0 picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = _model(f"stepped_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    h = height or {"silk_cotton": 20.0, "cacao": 5.0, "palm": 9.0}[variant] * rng.uniform(0.85, 1.15)
    with uv_density(1.0):
        if variant == "silk_cotton":
            r = h * 0.05
            t, top = N.trunk(h * 0.7, r, r * 0.6, rng, "ceiba_bark", 0.03, 4, 9, 0.6)
            b.merge(t)
            for k in range(5):                                           # buttress roots
                a = TAU * k / 5 + rng.uniform(-0.2, 0.2)
                N.strip([(math.cos(a) * r * 0.6, h * 0.12, math.sin(a) * r * 0.6),
                          (math.cos(a) * r * 2.6, 0.0, math.sin(a) * r * 2.6)], [r * 0.9, 0.05], "ceiba_bark",
                         side=(0.0, 1.0, 0.0), m=b)
            for k in range(rng.randrange(5, 7)):                         # level limbs carrying a flat crown
                a = TAU * k / 6 + rng.uniform(-0.3, 0.3)
                L = h * rng.uniform(0.35, 0.5)
                end = (top[0] + math.cos(a) * L, top[1] + h * 0.1, top[2] + math.sin(a) * L)
                crown.merge(N.limb([top, end], [r * 0.4, r * 0.15], "ceiba_bark", 6))
                for j in range(4):
                    t = 0.45 + 0.18 * j
                    c = (top[0] + (end[0] - top[0]) * t + rng.uniform(-1.0, 1.0), end[1] + rng.uniform(0.0, 1.2),
                         top[2] + (end[2] - top[2]) * t + rng.uniform(-1.0, 1.0))
                    crown.merge(N.blob(c, h * 0.12, rng.pick(["leaves", "leaves_dark"]), rng, (1.5, 0.55, 1.5), 0.3, 3, 7))
            pivot = top
        elif variant == "cacao":
            r = 0.12
            t, top = N.trunk(h * 0.5, r, r * 0.8, rng, "bark", 0.1, 3, 6)
            b.merge(t)
            for _ in range(10):                                          # pods grow straight off the trunk
                y = rng.uniform(0.6, h * 0.5)
                a = rng.uniform(0, TAU)
                b.merge(sphere(0.11, "cacao_pod", 3, 7, (math.cos(a) * (r + 0.08), y, math.sin(a) * (r + 0.08)),
                               (0.8, 1.6, 0.8)))
            for _ in range(5):
                c = (rng.uniform(-1.0, 1.0), h * rng.uniform(0.55, 0.8), rng.uniform(-1.0, 1.0))
                crown.merge(N.limb([top, c], [0.07, 0.04], "bark", 5))
                crown.merge(N.blob(c, h * 0.16, "leaves_dark", rng, (1.2, 0.8, 1.2), 0.3, 3, 7))
            pivot = top
        elif variant == "palm":
            r = 0.18
            pts = [(0.0, -0.05, 0.0), (0.3, h * 0.4, 0.1), (0.5, h * 0.8, 0.2), (0.55, h, 0.25)]
            b.merge(N.limb(pts, [r * 1.3, r, r * 0.9, r * 0.8], "palm_trunk", 7))
            top = pts[-1]
            for k in range(rng.randrange(8, 12)):
                a = TAU * k / 10 + rng.uniform(-0.2, 0.2)
                N.strip(N.arc(top, a, 3.0, 0.8, 1.8, 5), [0.1, 0.6, 0.7, 0.5, 0.3, 0.0], "palm_frond", m=crown)
            pivot = top
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    N.sway(m, floor(crown), pivot, 0.02 if variant == "silk_cotton" else 0.04)
    meta_size(m)
    rr = {"silk_cotton": h * 0.05, "cacao": 0.12, "palm": 0.25}[variant]
    m.meta["trunk_radius"] = round(rr, 3)
    asm.box_collider(m, "body", (-rr, 0.0, -rr), (rr, min(h, 4.0), rr))
    return m


def tree_clips(variant, seed):
    return asm.joint_clips(lambda: tree(variant, seed), 8, 4, "sway")


PLANTS = ["maize", "agave", "squash", "chilli"]


def plant(variant="maize", seed=0):
    """Crops of the field: a stand of maize, an agave, squash vines and a chilli bush."""
    rng = _rng("plant", variant, seed)
    m = _model(f"stepped_{variant}_{seed}", "plant")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    k = rng.uniform(0.85, 1.15)
    with uv_density(1.0):
        if variant == "maize":
            for _ in range(rng.randrange(3, 6)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.35)
                base = (math.cos(a) * d, -0.02, math.sin(a) * d)
                hh = rng.uniform(1.8, 2.4) * k
                crown.merge(N.limb([base, (base[0], hh, base[2])], [0.03, 0.015], "maize_leaf", 4))
                for j in range(5):                                       # long leaves curving out and down
                    la = rng.uniform(0, TAU)
                    p = (base[0], hh * (0.25 + 0.14 * j), base[2])
                    N.strip(N.arc(p, la, 0.7, 0.2, 0.45, 4), [0.03, 0.09, 0.08, 0.05, 0.0], "maize_leaf", m=crown)
                crown.merge(sphere(0.06, "maize_cob", 2, 6, (base[0] + 0.07, hh * 0.55, base[2]), (0.9, 2.6, 0.9)))
                crown.merge(N.limb([(base[0], hh, base[2]), (base[0], hh + 0.3, base[2])], [0.015, 0.004],
                                   "dry_grass", 3))                      # the tassel
        elif variant == "agave":
            for j in range(rng.randrange(14, 20)):
                a = TAU * j / 16 + rng.uniform(-0.15, 0.15)
                rise = rng.uniform(0.4, 1.0)
                N.strip(N.arc((0.0, 0.05, 0.0), a, 0.9 * k, rise, 0.1, 4), [0.22, 0.2, 0.14, 0.07, 0.0], "agave_leaf",
                        m=b)
        elif variant == "squash":
            for j in range(rng.randrange(3, 5)):                         # trailing vines with broad leaves
                a = rng.uniform(0, TAU)
                path = [(math.cos(a) * 0.3 * t + 0.2 * math.sin(t * 3), 0.05, math.sin(a) * 0.3 * t)
                        for t in range(6)]
                crown.merge(N.limb(path, [0.02] * 6, "maize_leaf", 3, caps=False))
                for p in path[1::2]:
                    crown.merge(sphere(0.2, "leaves", 2, 7, (p[0], 0.12, p[2]), (1.2, 0.3, 1.2)))
                end = path[-1]
                b.merge(sphere(0.2, "squash", 3, 8, (end[0], 0.15, end[2]), (1.2, 0.8, 1.0)))
        elif variant == "chilli":
            for _ in range(5):
                c = (rng.uniform(-0.2, 0.2), rng.uniform(0.3, 0.6) * k, rng.uniform(-0.2, 0.2))
                b.merge(N.limb([(0.0, -0.02, 0.0), c], [0.02, 0.01], "twigs", 3))
                crown.merge(N.blob(c, 0.18, "leaves_dark", rng, (1.2, 0.8, 1.2), 0.3, 2, 6))
            for _ in range(10):
                a = rng.uniform(0, TAU)
                crown.merge(sphere(0.03, "paint_red", 2, 5, (math.cos(a) * 0.2, rng.uniform(0.3, 0.55),
                                                             math.sin(a) * 0.2), (0.7, 2.4, 0.7)))
        else:
            raise ValueError(variant)
    N.sway(m, floor(crown), (0.0, 0.0, 0.0), 0.05)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def plant_clips(variant, seed):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["plaza", "causeway", "milpa", "packed_earth", "paving", "grass", "overgrown"]


def ground(variant="plaza", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"plaza": "plaza_plaster", "causeway": "causeway", "milpa": "milpa_soil", "packed_earth": "dirt",
           "paving": "flagstone", "grass": "grass", "overgrown": "temple_moss"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 2.0)
        if variant in ("grass", "overgrown"):
            for _ in range(rng.randrange(4, 8)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 6, 0.35, 0.15, "leaves" if variant == "grass" else "pioneer_fern", 0.03, 0.45,
                               c=c), translate(0.0, 0.05, 0.0))
    return H.one(f"stepped_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


PATCHES = ["plaza", "ball_game", "farm", "market", "ruins"]


def _kit(aid, variant, seed=0, **params):
    """A kit model built through the registry, so a patch keeps its asset names."""
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="plaza", seed=0, size=48.0, density=1.0):
    """A square of the city, size metres a side (8 m steps). plaza: a temple
    pyramid over a plaster plaza of stelae, an altar and braziers; ball_game:
    a ball court between platforms; farm: maize and squash round houses and
    a granary; market: rows of stalls; ruins: an overgrown pyramid under
    silk-cotton trees. Patches under 40 m leave out the biggest piece."""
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

    big = size >= 40
    trees = L("stepped/tree", {"silk_cotton": 0.5, "cacao": 2, "palm": 2}, 9.0, 0.5 * dens, 0.3, 2.0, 5, inset=2.0)
    green = L("stepped/plant", {"agave": 1, "chilli": 1}, 4.0, 0.3 * dens, 0.3, 0.5, 4)
    if variant == "plaza":
        S = min(22.0, size * 0.45)
        if big:
            put(_kit("stepped/monument", "temple_pyramid", seed, size=S), 0.0, -half / 3, 0.0, S * 0.8)
        else:
            put(_kit("stepped/monument", "platform", seed, size=10.0), 0.0, -half / 3, 0.0, 7.0)
        for k, x in enumerate((-half / 2.5, half / 2.5)):
            put(_kit("stepped/prop", "stela", seed + k), x, half / 6, 0.0, 1.5)
            put(_kit("stepped/prop", "brazier", seed + k), x * 0.5, half / 6 + 2.0, 0.0, 0.8)
        put(_kit("stepped/prop", "altar", seed), 0.0, half / 5, 0.0, 1.5)
        for k, x in enumerate((-half + 4.0, half - 4.0)):
            put(_kit("stepped/building", "house", seed + k), x, half - 4.5, rng.uniform(2.8, 3.5), 4.0)
        layers = [trees]
        tiles = lambda i, j, x, z: ("stepped/ground", "plaza" if max(abs(x), abs(z)) < half - 6 else "grass")  # noqa
    elif variant == "ball_game":
        if big:
            put(_kit("stepped/monument", "ball_court", seed, size=min(28.0, size * 0.6)), 0.0, 0.0, 0.0, 9.0)
            for s in (-1, 1):
                put(_kit("stepped/prop", "stela", seed + s), s * half * 0.6, s * half * 0.4, 0.0, 1.5)
        else:
            put(_kit("stepped/monument", "ball_court", seed, size=size * 0.7), 0.0, 0.0, 0.0, 7.0)
        put(_kit("stepped/prop", "feather_standard", seed), half * 0.6, -half * 0.4, 0.0, 0.8)
        layers = [trees]
        tiles = lambda i, j, x, z: ("stepped/ground", "plaza" if abs(x) < 8 else "grass")  # noqa: E731
    elif variant == "farm":
        put(_kit("stepped/building", "house", seed), -half / 2, -half / 2, 0.3, 4.0)
        put(_kit("stepped/building", "round_house", seed), -half / 2 + 7, -half / 2 + 1, 0.0, 3.5)
        put(_kit("stepped/building", "granary", seed), -half / 2 + 2, -half / 2 + 7, 0.0, 2.2)
        put(_kit("stepped/prop", "grinding_stone", seed), -half / 2 + 4, -half / 2 + 4, 0.0)
        keep.append((-half / 2 + 3, -half / 2 + 3, 9.0))
        layers = [L("stepped/plant", {"maize": 5, "squash": 1.5, "chilli": 0.5}, 1.3, 0.9 * dens, 0.0, 0.4, 3),
                  L("stepped/tree", {"cacao": 2, "palm": 1}, 10.0, 0.4 * dens, 0.3, 2.0, 5, inset=2.0)]
        tiles = lambda i, j, x, z: ("stepped/ground", "packed_earth" if math.hypot(x + half / 2, z + half / 2) < 10  # noqa
                                    else "milpa")
    elif variant == "market":
        rows = max(2, int(size / 10))
        for i in range(rows):
            for j in range(rows):
                x = -half + (i + 0.5) * size / rows
                z = -half + (j + 0.5) * size / rows
                put(_kit("stepped/building", "market_stall", seed + i * 7 + j), x, z, rng.pick([0.0, math.pi]), 2.4)
        if big:
            put(_kit("stepped/prop", "pottery", seed), 0.0, 0.0, 0.0, 1.0)
        layers = [green]
        tiles = lambda i, j, x, z: ("stepped/ground", "plaza" if scatter.noise(x, z, 12.0, seed) > 0.3  # noqa
                                    else "packed_earth")
    elif variant == "ruins":
        S = min(20.0, size * 0.42)
        put(_kit("stepped/monument", "temple_pyramid" if big else "platform", seed, size=S if big else 10.0, ruined=1),
            0.0, -half / 4, 0.0, (S if big else 10.0) * 0.8 + 6.0)
        put(_kit("stepped/prop", "guardian", seed), half / 2.5, half / 3, -0.6, 1.5)
        put(_kit("stepped/prop", "serpent_head", seed), -half / 2.5, half / 3, 0.5, 1.5)
        layers = [L("stepped/tree", {"silk_cotton": 1, "palm": 1.5, "cacao": 1}, 10.0, 0.7 * dens, 0.3, 2.0, 5, inset=2.0), green]
        tiles = lambda i, j, x, z: ("stepped/ground", "overgrown" if scatter.noise(x, z, 10.0, seed) > 0.45  # noqa
                                    else "grass")
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"stepped_patch_{variant}_{seed}", LAYOUT, extra)


register("stepped", "monument", monument, MONUMENTS, ("stepped", "building", "walkable"), LAYOUT,
         doc="a temple pyramid, a four-stair pyramid, a platform, a round temple, a ball court and a palace",
         params={"size": Param(0.0, 0.0, 60.0, "the base in metres (0: from the seed)"),
                 "tiers": Param(0, 0, 12, "how many tiers (0: from the seed)"),
                 "ruined": Param(0, 0, 1, "1: paint gone, moss and bushes on the steps")})
register("stepped", "building", building, BUILDINGS, ("stepped", "building"), LAYOUT,
         doc="a house, a round house, a granary, a sweat bath, a market stall, a wall and a corbel-arched gate",
         params={"length": Param(0.0, 0.0, 60.0, "the wall's length along +x (0: 10 m)")})
register("stepped", "prop", prop, PROPS, ("stepped", "prop"), LAYOUT, clips=prop_clips,
         doc="a stela, an altar, a serpent's head, a brazier, pottery, a grinding stone, a feathered standard and "
             "a seated guardian")
register("stepped", "tree", tree, TREES, ("stepped", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="a buttressed silk-cotton tree, a cacao tree and a palm",
         params={"height": Param(0.0, 0.0, 35.0, "height in metres (0: from the seed)")})
register("stepped", "plant", plant, PLANTS, ("stepped", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="maize, agave, squash and chilli")
register("stepped", "ground", ground, GROUNDS, ("stepped", "tile"), LAYOUT)
register("stepped", "patch", patch, PATCHES, ("stepped", "scatter"), LAYOUT,
         doc="a temple plaza, a ball game, a farm, a market and overgrown ruins on 8 m ground tiles",
         params={"size": Param(48.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer plants than usual")})
