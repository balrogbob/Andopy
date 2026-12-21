"""Swamp kit: bald cypress with its knees, mangroves on arching roots, live
oaks hung with moss and dead snags; marsh plants; a shack on stilts,
boardwalks, docks and plank bridges; a punt, traps, lanterns, a still and
a will-o'-the-wisp; swamp animals; ground tiles; and bayou, mangrove, bog,
boardwalk and haunted hollow patches. It shares the "jungle" atlas layout
with the jungle kit; the animals are beast rigs on the "folk" atlas.

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Trees and plants rock their leaves in
"sway". Boardwalks and plank bridges run along +x from x = 0 with end_a /
end_b sockets at deck height and are walkable; the dock runs out along +z
with a "mooring" socket at its end. The lantern swings in "swing", the
rocking chair rocks in "rock" and the wisp bobs in "float". Water tiles
(swamp water, duckweed) have meta["water"]; their top is at y = 0.05 like
every other tile, so trees and posts stand in them. Standard library only.
"""

import math

from .. import assembly as asm
from .. import beast, registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import fin, floor, meta_size
from .jungle import leaf, overgrown

LAYOUT = "jungle"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("swamp", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def hanging_moss(p, length, rng, width=0.35):
    """A beard of grey moss hanging from p."""
    m = Mesh()
    a = rng.uniform(0, math.pi)
    side = (math.cos(a), 0.0, math.sin(a))
    pts = [(p[0] + rng.uniform(-0.05, 0.05), p[1] - length * t, p[2] + rng.uniform(-0.05, 0.05))
           for t in (0.0, 0.35, 0.7, 1.0)]
    N.strip(pts, [width, width * 0.8, width * 0.5, 0.0], "spanish_moss", side, m)
    return m


def _knee(rng, c, h):
    """A cypress knee: a knobbly cone poking up from the mud."""
    return N.limb([(c[0], -0.03, c[1]), (c[0] + rng.uniform(-0.05, 0.05), h * 0.7, c[1]), (c[0], h, c[1])],
                  [0.12 * h + 0.05, 0.07 * h + 0.03, 0.02], "cypress_bark", 6)


def _canopy(crown, rng, centres, r, mat="leaves_dark", flat=0.6):
    for c in centres:
        crown.merge(N.blob(c, r * rng.uniform(0.8, 1.15), mat, rng, (1.25, flat, 1.25), 0.3, 4, 8))


# --------------------------------------------------------------------------- trees

TREES = ["cypress", "mangrove", "mossy_oak", "snag"]


def tree(variant="cypress", seed=0, height=0.0):
    """Swamp trees. height 0 picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = _model(f"swamp_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    base_h = {"cypress": 14.0, "mangrove": 7.0, "mossy_oak": 10.0, "snag": 8.0}[variant]
    h = height or base_h * rng.uniform(0.85, 1.15)
    r = 0.4
    with uv_density(1.0):
        if variant == "cypress":
            r = 0.45
            pts = [(0.0, -0.05, 0.0), (0.0, 0.6, 0.0), (0.0, 1.6, 0.0), (0.0, h * 0.5, 0.0), (0.0, h * 0.85, 0.0)]
            b.merge(N.limb(pts, [r * 2.6, r * 1.9, r * 1.1, r * 0.8, r * 0.5], "cypress_bark", 9))   # a flared foot
            for k in range(rng.randrange(5, 9)):                         # knees round about
                a = rng.uniform(0, TAU)
                d = rng.uniform(1.6, 3.2)
                b.merge(_knee(rng, (math.cos(a) * d, math.sin(a) * d), rng.uniform(0.3, 0.8)))
            tops = []
            for k in range(rng.randrange(4, 6)):                         # short level limbs and a flat top
                a = TAU * k / 5 + rng.uniform(-0.3, 0.3)
                y = h * rng.uniform(0.55, 0.85)
                L = h * rng.uniform(0.15, 0.25)
                end = (math.cos(a) * L, y + L * 0.2, math.sin(a) * L)
                crown.merge(N.limb([(0.0, y, 0.0), end], [r * 0.35, r * 0.15], "cypress_bark", 5))
                tops.append(end)
                for _ in range(2):
                    crown.merge(hanging_moss((end[0] * rng.uniform(0.5, 0.95), end[1] - 0.2, end[2] *
                                              rng.uniform(0.5, 0.95)), rng.uniform(1.0, 2.2), rng))
            _canopy(crown, rng, [(e[0], e[1] + 0.6, e[2]) for e in tops] + [(0.0, h * 0.92, 0.0)], h * 0.12, "willow",
                    0.5)
            pivot = (0.0, h * 0.5, 0.0)
        elif variant == "mangrove":
            r = 0.25
            y0 = rng.uniform(1.4, 2.0)
            for k in range(rng.randrange(8, 12)):                        # arching prop roots
                a = TAU * k / 10 + rng.uniform(-0.2, 0.2)
                d = rng.uniform(1.3, 2.2)
                pts = [(0.0, y0 + rng.uniform(-0.3, 0.3), 0.0), (math.cos(a) * d * 0.45, y0 + 0.35, math.sin(a) * d * 0.45),
                       (math.cos(a) * d * 0.85, y0 * 0.5, math.sin(a) * d * 0.85), (math.cos(a) * d, -0.04, math.sin(a) * d)]
                b.merge(N.limb(pts, [0.09, 0.07, 0.06, 0.06], "mangrove_bark", 5))
            t, top = N.trunk(h * 0.65, r, r * 0.6, rng, "mangrove_bark", 0.1, 4, 7)
            b.merge(t.transformed(translate(0.0, y0 - 0.3, 0.0)))
            top = (top[0], top[1] + y0 - 0.3, top[2])
            ends = []
            for k in range(5):
                a = TAU * k / 5 + rng.uniform(-0.3, 0.3)
                L = h * 0.3
                end = (top[0] + math.cos(a) * L, top[1] + L * 0.3, top[2] + math.sin(a) * L)
                crown.merge(N.limb([top, end], [r * 0.5, r * 0.2], "mangrove_bark", 5))
                ends.append(end)
                if k % 2 == 0:                                           # roots dropping from the branches
                    crown.merge(N.limb([(end[0] * 0.8, end[1] - 0.3, end[2] * 0.8), (end[0] * 0.85, 0.0, end[2] * 0.85)],
                                       [0.03, 0.04], "mangrove_bark", 4))
            _canopy(crown, rng, [(e[0], e[1] + 0.5, e[2]) for e in ends] + [(top[0], top[1] + 1.2, top[2])], h * 0.2,
                    "leaves_dark", 0.65)
            pivot = (0.0, h * 0.6, 0.0)
        elif variant == "mossy_oak":
            r = 0.55
            t, top = N.trunk(h * 0.4, r, r * 0.8, rng, "bark_dark", 0.05, 3, 8, 0.4)
            b.merge(t)
            ends = []
            for k in range(rng.randrange(5, 7)):                         # long low limbs, nearly level
                a = TAU * k / 6 + rng.uniform(-0.3, 0.3)
                L = h * rng.uniform(0.6, 0.85)
                y = top[1] * rng.uniform(0.7, 1.0)
                mid = (math.cos(a) * L * 0.5, y + L * 0.15, math.sin(a) * L * 0.5)
                end = (math.cos(a) * L, y + L * rng.uniform(-0.05, 0.25), math.sin(a) * L)
                crown.merge(N.limb([(0.0, y, 0.0), mid, end], [r * 0.5, r * 0.32, r * 0.12], "bark_dark", 6))
                ends.append(end)
                for t_ in (0.35, 0.6, 0.85):                             # moss dripping all along them
                    p = (math.cos(a) * L * t_, y + L * 0.15 * math.sin(t_ * math.pi) + (end[1] - y) * t_ * 0.5 - 0.15,
                         math.sin(a) * L * t_)
                    crown.merge(hanging_moss(p, rng.uniform(1.0, 2.0), rng, 0.45))
            _canopy(crown, rng, [(e[0] * 0.8, e[1] + 0.9, e[2] * 0.8) for e in ends] + [(0.0, top[1] + 2.2, 0.0)],
                    h * 0.22, "leaves_dark", 0.5)
            pivot = (0.0, top[1], 0.0)
        elif variant == "snag":
            r = 0.35
            t, top = N.trunk(h, r, r * 0.45, rng, "weathered", 0.08, 4, 7, 0.3)
            b.merge(t)
            b.merge(cylinder(r * 0.5, r * 0.2, 0.6, "rotten_wood", 6, "y", (top[0], top[1] + 0.25, top[2])))  # snapped
            for k in range(rng.randrange(3, 6)):                         # shelf fungus up the trunk
                y = rng.uniform(0.6, 0.7 * h)
                a = rng.uniform(0, TAU)
                rr = r * (1 - 0.55 * y / h)
                b.merge(sphere(0.22, "shelf_fungus", 2, 8, (math.cos(a) * rr, y, math.sin(a) * rr), (1.0, 0.25, 1.0),
                               hemisphere=True))
            for k in range(rng.randrange(2, 5)):                         # a few bare broken limbs
                y = rng.uniform(0.45, 0.85) * h
                a = rng.uniform(0, TAU)
                L = rng.uniform(0.8, 2.0)
                crown.merge(N.limb([(0.0, y, 0.0), (math.cos(a) * L, y + L * 0.4, math.sin(a) * L)], [0.08, 0.03],
                                   "weathered", 4))
                if rng.random() < 0.6:
                    crown.merge(hanging_moss((math.cos(a) * L * 0.7, y + L * 0.25, math.sin(a) * L * 0.7), 1.2, rng))
            pivot = (0.0, h * 0.5, 0.0)
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    N.sway(m, crown, pivot, 0.02)
    meta_size(m)
    asm.box_collider(m, "body", (-r, 0.0, -r), (r, min(h, 4.0), r))
    m.meta["trunk_radius"] = round(r, 3)
    return m


def tree_clips(variant, seed):
    return asm.joint_clips(lambda: tree(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- plants

PLANTS = ["cattails", "sawgrass", "water_lilies", "duckweed", "hyacinth", "cypress_knees", "bog_cotton", "fungus_stump"]


def plant(variant="cattails", seed=0):
    """Marsh plants; their leaves rock in "sway"."""
    rng = _rng("plant", variant, seed)
    m = _model(f"swamp_{variant}_{seed}", "plant")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    k = rng.uniform(0.85, 1.15)
    with uv_density(1.0):
        if variant == "cattails":
            crown.merge(N.tuft(rng, 18, 1.6 * k, 0.6, "reeds", 0.03, 0.25))
            for _ in range(rng.randrange(5, 9)):                         # brown velvet heads on stalks
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.5)
                x, z = math.cos(a) * d, math.sin(a) * d
                hh = rng.uniform(1.3, 1.9) * k
                crown.merge(N.limb([(x, 0.0, z), (x, hh + 0.25, z)], [0.012, 0.008], "reeds", 3))
                crown.merge(cylinder(0.045, 0.045, 0.28, "cattail", 7, "y", (x, hh, z)))
        elif variant == "sawgrass":
            crown.merge(N.tuft(rng, 30, 1.3 * k, 0.9, "sawgrass", 0.025, 0.5))
        elif variant == "water_lilies":
            for j in range(rng.randrange(4, 8)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 1.0)
                c = (math.cos(a) * d, 0.02, math.sin(a) * d)
                R = rng.uniform(0.18, 0.32)
                b.merge(cylinder(R, R, 0.015, "lily_pad", 10, "y", c, cap_mats=("lily_pad", "lily_pad")))
                if rng.random() < 0.4:
                    for i in range(6):
                        t = TAU * i / 6
                        crown.merge(sphere(0.05, "mosquito_net", 2, 4, (c[0] + math.cos(t) * 0.05, 0.07,
                                                                         c[2] + math.sin(t) * 0.05), (1.0, 0.5, 1.6)))
                    crown.merge(sphere(0.03, "fruit", 2, 5, (c[0], 0.09, c[2])))
        elif variant == "duckweed":
            for _ in range(rng.randrange(3, 6)):                         # floating green mats
                pts = N.oval(rng.uniform(0.5, 1.2), rng.uniform(0.4, 1.0), 10, rng, 0.2,
                             (rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8)))
                b.merge(_flat(pts, 0.012, "duckweed"))
        elif variant == "hyacinth":
            for _ in range(rng.randrange(5, 9)):                         # glossy bulb-stalked leaves
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.6)
                c = (math.cos(a) * d, 0.02, math.sin(a) * d)
                b.merge(sphere(0.06, "algae", 2, 5, c, (1.0, 0.6, 1.0)))
                leaf(crown, c, rng.uniform(0, TAU), 0.25, 0.18, 0.2, 0.0, "monstera", 3, [0.4, 1.0, 0.7, 0.0])
            for _ in range(rng.randrange(2, 4)):                         # lilac spikes
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.4)
                x, z = math.cos(a) * d, math.sin(a) * d
                crown.merge(N.limb([(x, 0.0, z), (x, 0.35, z)], [0.012, 0.01], "palm_frond", 3))
                crown.merge(cylinder(0.06, 0.03, 0.22, "hyacinth", 7, "y", (x, 0.42, z)))
        elif variant == "cypress_knees":
            for _ in range(rng.randrange(6, 12)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 1.4)
                b.merge(_knee(rng, (math.cos(a) * d, math.sin(a) * d), rng.uniform(0.25, 0.9)))
        elif variant == "bog_cotton":
            crown.merge(N.tuft(rng, 14, 0.5 * k, 0.5, "sawgrass", 0.02, 0.3))
            for _ in range(rng.randrange(6, 11)):                        # white cotton tufts nodding
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.45)
                x, z = math.cos(a) * d, math.sin(a) * d
                hh = rng.uniform(0.45, 0.7) * k
                crown.merge(N.limb([(x, 0.0, z), (x, hh, z)], [0.008, 0.006], "reeds", 3))
                crown.merge(sphere(0.06, "mosquito_net", 3, 6, (x, hh + 0.04, z), (1.0, 1.3, 1.0)))
        elif variant == "fungus_stump":
            b.merge(N.limb([(0.0, -0.04, 0.0), (0.0, 0.7, 0.0)], [0.4, 0.33], "rotten_wood", 9, cap_mat="log_end"))
            for _ in range(rng.randrange(4, 8)):
                a = rng.uniform(0, TAU)
                y = rng.uniform(0.15, 0.65)
                b.merge(sphere(0.2, "shelf_fungus", 2, 8, (math.cos(a) * 0.36, y, math.sin(a) * 0.36), (1.0, 0.25, 1.0),
                               hemisphere=True))
            b.merge(N.tuft(rng, 8, 0.2, 0.3, "moss", 0.03, 0.6).transformed(translate(0.0, 0.7, 0.0)))
        else:
            raise ValueError(variant)
    N.sway(m, crown, (0.0, 0.0, 0.0), 0.04)
    meta_size(m)
    return m


def _flat(pts, y, mat):
    from ..mesh import flat_poly
    return flat_poly(pts, y, mat, cell=1.0)


def plant_clips(variant, seed):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- structures

STRUCTURES = ["stilt_shack", "boardwalk", "dock", "plank_bridge", "ruined_shack"]
DECK = 0.6


def _post(m, x, z, y1, r=0.09, mat="logs", y0=-0.05):
    m.merge(N.limb([(x, y0, z), (x, y1, z)], [r, r * 0.9], mat, 6))


def _rail(m, x0, x1, z, y, mat="weathered"):
    for x in (x0, x1):
        _post(m, x, z, y + 0.9, 0.04, mat, y)
    m.merge(box(abs(x1 - x0), 0.07, 0.07, mat, center=((x0 + x1) / 2, y + 0.9, z)))


def structure(variant="stilt_shack", seed=0, length=0.0):
    """Swamp buildings and walkways. length: boardwalk, plank bridge or dock
    length in metres (0: 8 m, 6 m and 6 m)."""
    rng = _rng("structure", variant, seed)
    m = _model(f"swamp_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "stilt_shack":
            w, d, y = 4.4, 3.6, 1.3
            for sx in (-1, 0, 1):
                for sz in (-1, 1, 2):
                    _post(b, sx * w / 2, sz * d / 2 if sz < 2 else d / 2 + 1.6, y)
            b.merge(box(w + 0.3, 0.12, d + 1.9, "planks", center=(0.0, y + 0.06, 0.95)))      # floor and porch
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, y + 0.12, y + 2.4, "shack_boards", 1.0)
            H.gable_roof(b, -w / 2, -d / 2, w / 2, d / 2 + 1.7, y + 2.4, 1.2, "corrugated_rust", "shack_boards",
                         ridge="x", overhang=0.3, rake=0.3, thick=0.06, trim="weathered")
            H.door(b, (-0.8, y + 0.12, d / 2), (0.0, 1.0), 0.85, 1.9, "shack_boards", "weathered", 0.06)
            H.window(b, (1.1, y + 1.4, d / 2), (0.0, 1.0), 0.8, 0.7, "glass", "weathered", sill=False)
            H.window(b, (w / 2, y + 1.4, 0.0), (1.0, 0.0), 0.8, 0.7, "glass", "weathered", sill=False)
            for x in (-w / 2 - 0.1, w / 2 + 0.1):
                _post(b, x, d / 2 + 1.6, y + 2.4, 0.06, "weathered", y)
            _rail(b, 0.2, w / 2, d / 2 + 1.75, y + 0.12)
            for i in range(4):                                           # steps down from the porch
                b.merge(box(1.0, 0.08, 0.32, "planks", center=(-1.6, y - 0.3 * (i + 1) + 0.12, d / 2 + 2.05 + i * 0.32)))
            b.merge(cylinder(0.28, 0.28, 0.85, "drum", 10, "y", (w / 2 - 0.3, y + 0.55, d / 2 + 1.2)))
            b.merge(cylinder(0.16, 0.16, 1.2, "galvanised", 8, "y", (-w / 2 + 0.3, y + 2.9, -0.5)))   # a stovepipe
            asm.add_socket(m, "door", (-0.8, y + 0.12, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "porch", (1.2, y + 0.12, d / 2 + 0.9), (0.0, 1.0, 0.0), part="body", kind="seat")
            m.meta["floor"] = y + 0.12
        elif variant in ("boardwalk", "plank_bridge"):
            bridge = variant == "plank_bridge"
            L = length or (6.0 if bridge else 8.0)
            n = max(2, int(L / 0.3))
            rise = L * 0.08 if bridge else 0.0
            deck = lambda t: DECK + rise * math.sin(t * math.pi)  # noqa: E731
            for i in range(n):                                           # planks, the odd one askew
                t = (i + 0.5) / n
                pl = box(L / n - 0.03, 0.06, 1.4, "planks", center=(0.0, 0.0, 0.0))
                pl = pl.transformed(rot_y(rng.uniform(-0.04, 0.04)) if rng.random() < 0.15 else rot_y(0.0))
                b.merge(pl.transformed(translate(t * L, deck(t), 0.0)))
            for s in (-1, 1):                                            # stringers
                pts = [(t * L, deck(t) - 0.1, s * 0.55) for t in (i / 8 for i in range(9))]
                b.merge(N.limb(pts, [0.06] * 9, "weathered", 4))
            steps = max(1, round(L / 2.0))
            for i in range(steps + 1):                                   # posts down into the water
                t = i / steps
                for s in (-1, 1):
                    _post(b, t * L, s * 0.6, deck(t) - 0.05, 0.07)
            if bridge or rng.random() < 0.5:                             # a hand rail
                for s in ((-1, 1) if bridge else (1,)):
                    pts = [(t * L, deck(t) + 0.9, s * 0.65) for t in (i / 8 for i in range(9))]
                    b.merge(N.limb(pts, [0.035] * 9, "weathered", 4))
                    for i in range(steps + 1):
                        t = i / steps
                        _post(b, t * L, s * 0.65, deck(t) + 0.9, 0.035, "weathered", deck(t))
            asm.add_socket(m, "end_a", (0.0, DECK, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, DECK, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            m.meta.update(length=L, deck=DECK, walkable=True)
        elif variant == "dock":
            L = length or 6.0
            b.merge(box(2.4, 0.1, L, "planks", center=(0.0, DECK + 0.05, L / 2)))
            for i in range(int(L / 1.5) + 1):
                for s in (-1, 1):
                    _post(b, s * 1.1, min(i * 1.5, L - 0.1), DECK + (0.5 if i == int(L / 1.5) else 0.0), 0.1)
            b.merge(cylinder(0.12, 0.14, 0.35, "iron", 8, "y", (0.8, DECK + 0.27, L - 0.4)))  # a bollard
            b.merge(N.limb([(0.8, DECK + 0.3, L - 0.4), (1.2, DECK + 0.1, L + 0.2), (1.25, 0.05, L + 0.6)], [0.02] * 3,
                           "rope", 3))
            asm.add_socket(m, "mooring", (1.6, 0.05, L + 0.8), (0.0, 0.0, 1.0), part="body", kind="mooring")
            asm.add_socket(m, "end_a", (0.0, DECK + 0.1, 0.0), (0.0, 0.0, -1.0), part="body", kind="path")
            m.meta.update(length=L, deck=DECK + 0.1, walkable=True)
        elif variant == "ruined_shack":
            w, d, y = 3.6, 3.0, 0.9
            for sx in (-1, 1):
                for sz in (-1, 1):
                    _post(b, sx * w / 2, sz * d / 2, y if (sx, sz) != (1, 1) else y * 0.4)
            fl = box(w, 0.1, d, "rotten_wood", center=(0.0, 0.0, 0.0)).transformed(rot_z(0.12), rot_x(-0.08))
            b.merge(fl.transformed(translate(0.0, y - 0.1, 0.0)))
            H.walls(b, -w / 2, -d / 2, w / 2, -d / 2 + 0.1, y, y + 2.2, "shack_boards", 1.0, "f")   # one wall stands
            b.merge(box(0.1, 1.4, d * 0.6, "shack_boards").transformed(translate(-w / 2, y + 0.6, -d * 0.2), rot_z(0.25)))
            roof = box(w + 0.6, 0.05, d * 0.9, "corrugated_rust").transformed(rot_x(0.55), rot_z(-0.2))
            b.merge(roof.transformed(translate(0.2, y + 1.2, 0.3)))
            for _ in range(4):                                           # boards fallen in the mud
                b.merge(box(0.18, 0.04, rng.uniform(1.2, 2.2), "shack_boards").transformed(
                    translate(rng.uniform(-2.5, 2.5), 0.03, rng.uniform(1.8, 2.8)), rot_y(rng.uniform(0, TAU))))
            b.merge(cylinder(0.28, 0.28, 0.85, "rust", 10, "z", (1.8, 0.28, -2.0)))
            b = overgrown(b, "moss", 0.97, 0.1, seed)
            m.parts["body"].mesh = b
        else:
            raise ValueError(variant)
    lo, _ = b.bounds()
    if lo[1] < -0.06:
        m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant in ("stilt_shack", "ruined_shack"):
        lo, hi = m.parts["body"].mesh.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.85, 0.0, lo[2] * 0.85), (hi[0] * 0.85, hi[1], hi[2] * 0.85))
    return m


# --------------------------------------------------------------------------- props

PROPS = ["punt", "fish_trap", "crab_pot", "lantern_post", "rotten_log", "bones", "wisp", "still", "rocking_chair",
         "oil_drum"]


def prop(variant="punt", seed=0):
    """Swamp props. The lantern swings in "swing", the rocking chair rocks
    in "rock", the wisp bobs in "float" (with a "light" socket)."""
    rng = _rng("prop", variant, seed)
    m = _model(f"swamp_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "punt":
            L, w = 4.2, 1.1
            b.merge(box(w, 0.06, L, "planks", center=(0.0, 0.06, 0.0)))  # a flat bottom with raked ends
            for s in (-1, 1):
                b.merge(box(0.06, 0.35, L, "weathered", center=(s * w / 2, 0.22, 0.0)))
                fin(b, [(-w / 2, 0.06, s * L / 2), (w / 2, 0.06, s * L / 2), (w / 2, 0.4, s * (L / 2 + 0.35)),
                        (-w / 2, 0.4, s * (L / 2 + 0.35))], "weathered")
            b.merge(box(w, 0.05, 0.3, "planks", center=(0.0, 0.3, -0.8)))
            b.merge(N.limb([(0.3, 0.35, -1.6), (-0.2, 0.45, 2.4)], [0.025, 0.025], "bamboo_dry", 4))   # the pole
            b.merge(sphere(0.18, "sacks", 2, 6, (0.0, 0.2, 0.7), (1.2, 0.6, 1.0)))
            m.meta["seats"] = 1
        elif variant == "fish_trap":
            cone = S.lathe([(0.02, 0.0), (0.3, 0.15), (0.32, 0.9), (0.28, 1.2), (0.0, 1.25)], 10, "bamboo_dry", caps=False)
            b.merge(cone.transformed(translate(0.0, 0.0, 0.0)).transformed(rot_x(math.pi / 2), translate(0.0, 0.0, -0.6)))
            b = b.transformed(translate(0.0, 0.32, 0.0))
            for z in (-0.4, 0.4):
                b.merge(N.limb([(0.0, -0.04, z), (0.0, 0.7, z)], [0.03, 0.025], "oak", 4))
        elif variant == "crab_pot":
            s = 0.6
            for y in (0.02, s):
                for dz in (-s / 2, s / 2):
                    b.merge(box(s, 0.03, 0.03, "galvanised", center=(0.0, y, dz)))
                for dx in (-s / 2, s / 2):
                    b.merge(box(0.03, 0.03, s, "galvanised", center=(dx, y, 0.0)))
            for dx in (-s / 2, s / 2):
                for dz in (-s / 2, s / 2):
                    b.merge(box(0.03, s, 0.03, "galvanised", center=(dx, s / 2, dz)))
            b.merge(box(s - 0.05, s - 0.05, s - 0.05, "mosquito_net", center=(0.0, s / 2, 0.0)))
            b.merge(N.limb([(0.0, s, 0.0), (0.2, s + 0.15, 0.3), (0.4, 0.02, 0.8)], [0.012] * 3, "rope", 3))
            b.merge(sphere(0.1, "paint_red", 3, 6, (0.4, 0.1, 0.85)))
        elif variant == "lantern_post":
            b.merge(N.limb([(0.0, -0.04, 0.0), (0.0, 2.4, 0.0)], [0.07, 0.06], "weathered", 5))
            b.merge(box(0.9, 0.07, 0.07, "weathered", center=(0.4, 2.3, 0.0)))
            lamp = Mesh()
            lamp.merge(N.limb([(0.0, 0.0, 0.0), (0.0, -0.3, 0.0)], [0.006, 0.006], "iron", 3))
            lamp.merge(box(0.18, 0.24, 0.18, "glow", center=(0.0, -0.45, 0.0)))
            lamp.merge(box(0.22, 0.04, 0.22, "rust", center=(0.0, -0.31, 0.0)))
            lamp.merge(cylinder(0.12, 0.02, 0.1, "rust", 4, "y", (0.0, -0.28, 0.0)))
            m.add("lantern", lamp, offset=(0.75, 2.27, 0.0), parent="body")
            H.joint(m, "lantern", "x", -0.2, 0.2)
            asm.add_socket(m, "light", (0.75, 1.82, 0.0), (0.0, -1.0, 0.0), part="body", kind="light")
        elif variant == "rotten_log":
            L = rng.uniform(2.5, 4.0)
            log = cylinder(0.3, 0.26, L, "rotten_wood", 9, "x", (0.0, 0.24, 0.0), cap_mats=("log_end", "log_end"))
            b.merge(overgrown(log, "moss", 0.7, 0.1, seed))
            for _ in range(rng.randrange(3, 6)):
                x = rng.uniform(-L / 2 + 0.2, L / 2 - 0.2)
                a = rng.uniform(-0.6, 0.6) + (math.pi / 2 if rng.random() < 0.5 else -math.pi / 2)
                b.merge(sphere(0.15, "shelf_fungus", 2, 8, (x, 0.24 + math.sin(a) * 0.2, math.cos(a) * 0.29),
                               (1.0, 0.25, 1.0), hemisphere=True))
            b = b.transformed(rot_y(rng.uniform(0, TAU)))
        elif variant == "bones":
            b.merge(sphere(0.12, "bone", 3, 8, (0.0, 0.1, 0.0), (1.0, 0.9, 1.2)))   # a skull and its jaw
            b.merge(box(0.16, 0.05, 0.12, "bone", center=(0.0, 0.03, 0.12)))
            for sx in (-1, 1):
                b.merge(sphere(0.03, "char", 2, 5, (sx * 0.05, 0.13, 0.11)))
            for k in range(6):                                           # ribs scattered nearby
                a = rng.uniform(0, TAU)
                c = (0.4 + rng.uniform(0, 0.5), 0.02, rng.uniform(-0.4, 0.4))
                b.merge(N.limb([c, (c[0] + math.cos(a) * 0.35, 0.05, c[2] + math.sin(a) * 0.35)], [0.015, 0.012], "bone", 3))
        elif variant == "wisp":
            orb = Mesh()
            orb.merge(sphere(0.16, "wisp", 5, 10, (0.0, 0.0, 0.0)))               # a round glow trailing wisps
            for j in range(3):
                orb.merge(sphere(0.11 - 0.03 * j, "wisp", 4, 8, (0.02 * j, -0.17 - 0.12 * j, 0.0)))
            for j in range(4):
                a = TAU * j / 4 + rng.uniform(-0.3, 0.3)
                orb.merge(sphere(0.035, "wisp", 3, 6, (math.cos(a) * 0.32, rng.uniform(-0.2, 0.2), math.sin(a) * 0.32)))
            m.add("orb", orb, offset=(0.0, 1.2, 0.0), parent="body")
            H.joint(m, "orb", "y", -0.25, 0.25, "slide")
            asm.add_socket(m, "light", (0.0, 1.2, 0.0), (0.0, 1.0, 0.0), part="orb", kind="light")
            m.meta["glows"] = True
        elif variant == "still":
            b.merge(S.lathe([(0.0, 0.0), (0.45, 0.05), (0.5, 0.5), (0.35, 0.85), (0.1, 1.0), (0.08, 1.3)], 12, "copper")
                    .transformed(translate(0.0, 0.35, 0.0)))
            b.merge(cylinder(0.55, 0.55, 0.35, "stone", 10, "y", (0.0, 0.17, 0.0)))     # a firebox
            fin(b, [(-0.2, 0.02, 0.551), (0.2, 0.02, 0.551), (0.2, 0.25, 0.551), (-0.2, 0.25, 0.551)], "fire")
            coil = [(0.08 + 0.5 * t, 1.62 - 0.2 * t, 0.0) for t in (0.0, 0.5, 1.0)]
            coil += [(0.9 + 0.3 * math.cos(TAU * t * 2), 1.3 - 0.8 * t, 0.3 * math.sin(TAU * t * 2)) for t in
                     (i / 10 for i in range(1, 11))]
            b.merge(N.limb(coil, [0.03] * len(coil), "copper", 4))
            b.merge(cylinder(0.28, 0.28, 0.85, "barrel", 10, "y", (0.9, 0.42, 0.0)))
            for j in range(3):
                b.merge(S.lathe([(0.0, 0.0), (0.1, 0.02), (0.11, 0.2), (0.04, 0.28), (0.03, 0.32)], 8, "glass")
                        .transformed(translate(-0.7 + j * 0.25, 0.0, 0.6)))
        elif variant == "rocking_chair":
            chair = Mesh()
            for s in (-1, 1):
                chair.merge(N.limb([(s * 0.25, 0.08, z) for z in (-0.45, -0.2, 0.0, 0.2, 0.4)] and
                                   [(s * 0.25, 0.1 + 0.1 * (z * z) * 4, z) for z in (-0.45, -0.2, 0.0, 0.2, 0.45)],
                                   [0.025] * 5, "oak", 4))                   # rockers
                for z in (-0.2, 0.2):
                    chair.merge(box(0.04, 0.4, 0.04, "oak", center=(s * 0.25, 0.3, z)))
                chair.merge(box(0.04, 0.6, 0.04, "oak", center=(s * 0.24, 0.75, -0.25)).transformed(rot_x(-0.15)))
                chair.merge(box(0.05, 0.04, 0.5, "oak", center=(s * 0.28, 0.72, 0.0)))
            chair.merge(box(0.52, 0.05, 0.5, "planks", center=(0.0, 0.48, 0.0)))
            chair.merge(box(0.5, 0.5, 0.04, "planks", center=(0.0, 0.85, -0.28)).transformed(rot_x(-0.15)))
            m.add("chair", chair, offset=(0.0, 0.0, 0.0), parent="body")
            H.joint(m, "chair", "x", -0.15, 0.15)
            asm.add_socket(m, "seat", (0.0, 0.5, 0.0), (0.0, 1.0, 0.0), part="body", kind="seat")
        elif variant == "oil_drum":
            for j in range(rng.randrange(1, 4)):
                if j == 2:
                    b.merge(cylinder(0.3, 0.3, 0.88, "rust", 10, "z", (0.4, 0.3, 0.6)))
                else:
                    b.merge(cylinder(0.3, 0.3, 0.88, "drum" if j else "rust", 10, "y", (j * 0.65, 0.44, 0.0)))
        else:
            raise ValueError(variant)
    if variant not in ("wisp", "rocking_chair"):
        m.parts["body"].mesh = floor(b) if b.tris else b
    meta_size(m)
    return m


def prop_clips(variant, seed=0):
    build = lambda: prop(variant, seed)  # noqa: E731
    if variant == "lantern_post":
        return asm.joint_clips(build, 8, 4, "swing")
    if variant == "rocking_chair":
        return asm.joint_clips(build, 8, 4, "rock")
    if variant == "wisp":
        return asm.joint_clips(build, 12, 6, "float")
    return H.idle(build)


# --------------------------------------------------------------------------- animals (beast rigs, folk atlas)

ANIMALS = {
    "alligator": ("quad", dict(length=2.6, shoulder=0.32, chest=(0.3, 0.17), hips=(0.28, 0.16), tuck=0.0, neck=0.2,
                               neck_r=0.14, neck_angle=0.05, head=0.6, head_r=0.1, snout=0.45, snout_r=0.08, leg_r=0.06,
                               paw=0.1, stance="sprawl", ears=None, tail="thick", tail_len=2.2, tail_r=0.2,
                               tail_lift=-0.08, tail_curl=0.03, spines=6, coat="scales_black", belly="hide",
                               eyes="eye_yellow"),
                  ["scales_black", "scales_green"], ("hiss", "hiss", "growl", "hiss"), (0.8, 3.5)),
    "heron": ("flyer", dict(body=(0.08, 0.1, 0.2), head=0.05, span=1.7, chord=0.3, hover=1.7, wing="bird", ears=0.0,
                            beak=0.16, tail=0.12, fangs=False, coat="fur_grey", wing_mat="fur_grey", eyes="eye_yellow",
                            beak_mat="paint_yellow", feet="paint_black"),
              ["fur_grey", "fur_white"], ("screech", "screech", "screech", "screech"), (0.0, 0.0)),
    "nutria": ("quad", dict(length=0.6, shoulder=0.26, chest=(0.11, 0.12), hips=(0.13, 0.14), tuck=0.0, neck=0.08,
                            neck_r=0.08, neck_angle=0.2, head=0.14, head_r=0.065, snout=0.07, snout_r=0.045,
                            leg_r=0.025, paw=0.04, stance="straight", ears="small", ear=0.03, tail="thin",
                            tail_len=0.4, tail_r=0.025, tail_lift=-0.1, fangs=False, coat="fur_dark", belly="fur_tawny",
                            eyes="paint_black"),
               ["fur_dark", "fur_tawny"], ("squeak", "hiss", "squeak", "squeak"), (0.8, 3.5)),
}


def animal(variant="alligator", seed=0):
    """Swamp animals on procibattle.beast rigs (in the "folk" atlas)."""
    rng = _rng("animal", variant, seed)
    plan, kw, coats, voice, speeds = ANIMALS[variant]
    cls = beast.Flyer if plan == "flyer" else beast.Quad
    spec = cls(**kw)
    spec.coat = rng.pick(coats)
    spec = spec.scaled(rng.uniform(0.9, 1.1))
    m = (beast.flyer if plan == "flyer" else beast.quadruped)(spec, f"swamp_{variant}_{seed}")
    beast._finish(m)
    names = ("alert", "attack", "hurt", "die")
    m.meta.update(kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)})
    if speeds[0]:
        m.meta.update(walk_speed=speeds[0], run_speed=speeds[1])
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["swamp_water", "duckweed", "bog", "peat", "mud", "moss"]
WATER = {"swamp_water", "duckweed"}


def ground(variant="swamp_water", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        N.ground_tile(m, variant if variant != "mud" else "river_mud", 0.05, 4.0 if variant in WATER else 2.0)
        if variant in ("bog", "moss"):
            for _ in range(rng.randrange(4, 9)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 6, 0.3, 0.15, rng.pick(["sawgrass", "reeds", "moss"]), 0.02, 0.4, c=c),
                        translate(0.0, 0.05, 0.0))
    return H.one(f"swamp_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0], water=variant in WATER)


PATCHES = ["bayou", "mangrove", "bog", "boardwalk", "haunted"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="bayou", seed=0, size=32.0, density=1.0):
    """A square of swamp, size metres a side (8 m steps). bayou: cypress in
    still water with a shack on stilts, a dock and a punt; mangrove: a
    mangrove thicket on the water; bog: peat and pools crossed by a
    boardwalk; boardwalk: a long boardwalk through the swamp with lanterns;
    haunted: dead snags, mossy oaks, bones, a ruined shack and wisps."""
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
        return lambda i, j, x, z: ("swamp/ground", b if scatter.noise(x, z, 16.0, seed) > cut else a)

    marsh = L("swamp/plant", {"cattails": 3, "sawgrass": 2, "water_lilies": 2, "duckweed": 2, "hyacinth": 1,
                              "cypress_knees": 1}, 2.5, 0.6 * dens, 0.4, 0.6, 4)
    if variant == "bayou":
        tiles = mix_tiles("swamp_water", "duckweed", 0.6)
        if size >= 24:
            water = tiles
            bank = lambda i, j, x, z: ("swamp/ground", "mud") if x > half - scatter.TILE else water(i, j, x, z)  # noqa
            put(_kit("swamp/structure", "stilt_shack", seed), half - 4.0, -2.0, -math.pi / 2, 5.5)
            put(_kit("swamp/structure", "dock", seed, length=6.0), half - 7.0, 3.5, -math.pi / 2, 0.0)
            put(_kit("swamp/prop", "punt", seed), half - 12.0, 5.5, rng.uniform(1.3, 1.8), 2.5)
            put(_kit("swamp/prop", "still", seed), half - 2.5, 4.0, 0.0, 1.5)
            keep.append((half - 9.0, 3.5, 3.0))
            tiles = bank
        put(_kit("swamp/animal", "alligator", seed), rng.uniform(-half / 2, 0.0), rng.uniform(-half / 2, half / 2),
            rng.uniform(0, TAU), 2.0)
        layers = [L("swamp/tree", {"cypress": 4, "mossy_oak": 1}, 7.0, 0.7 * dens, 0.4, 1.5, 4, inset=1.5), marsh]
    elif variant == "mangrove":
        tiles = mix_tiles("swamp_water", "mud", 0.7)
        layers = [L("swamp/tree", {"mangrove": 1}, 5.0, 0.85 * dens, 0.5, 1.6, 5, inset=1.5),
                  L("swamp/plant", {"water_lilies": 1, "duckweed": 1}, 4.0, 0.3 * dens, 0.2, 0.6, 3)]
        if size >= 24:
            put(_kit("swamp/structure", "dock", seed, length=8.0), 0.0, -half, 0.0, 0.0)
            paths.append(([(0.0, -half), (0.0, -half + 12.0)], 5.0))
        put(_kit("swamp/animal", "heron", seed), rng.uniform(-half / 2, half / 2), rng.uniform(0.0, half / 2), 0.0, 1.0)
    elif variant == "bog":
        peaty = mix_tiles("bog", "peat", 0.55)
        tiles = lambda i, j, x, z: (("swamp/ground", "swamp_water") if scatter.noise(x, z, 12.0, seed + 7) > 0.68  # noqa
                                    else peaty(i, j, x, z))
        wl = size - 4.0
        put(_kit("swamp/structure", "boardwalk", seed, length=wl), -wl / 2, rng.uniform(-3.0, 3.0), 0.0)
        paths.append(([(-half, extra[-1][1][1]), (half, extra[-1][1][1])], 3.0))
        layers = [L("swamp/plant", {"bog_cotton": 3, "sawgrass": 2, "cattails": 1, "fungus_stump": 0.3}, 2.5,
                    0.9 * dens, 0.5, 0.6, 4),
                  L("swamp/plant", {"cypress_knees": 1, "fungus_stump": 1}, 6.0, 0.4 * dens, 0.2, 0.8, 3),
                  L("swamp/tree", {"snag": 3, "cypress": 1}, 7.0, 0.55 * dens, 0.2, 1.0, 3, inset=1.5),
                  L("swamp/prop", {"rotten_log": 1}, 9.0, 0.3 * dens, 0.0, 1.5, 3)]
    elif variant == "boardwalk":
        tiles = mix_tiles("swamp_water", "duckweed", 0.5)
        seg = 8.0
        row = -half + 6.0
        x, z, k = -half + 1.0, row, 0
        bend = math.radians(rng.uniform(20.0, 35.0))
        while row < half - 5.0 and k < 80:                                 # rows of runs that kink up and back down
            turn = (0.0, bend, 0.0, -bend)[k % 4]
            dx, dz = math.cos(turn), -math.sin(turn)
            length = max(2.0, min(seg, (half - 1.0 - x) / dx))
            put(_kit("swamp/structure", "boardwalk", seed + k, length=round(length, 2)), x, z, turn)
            paths.append(([(x, z), (x + dx * length, z + dz * length)], 3.0))
            if k % 2 == 0:
                put(_kit("swamp/prop", "lantern_post", seed + k), x + 1.0, z + 0.9, math.pi)
            x, z = x + dx * length, z + dz * length
            k += 1
            if x > half - 3.5:                                           # start the next row
                row += 10.0
                x, z, k = -half + 1.0, row, k + (-k) % 4
        layers = [L("swamp/tree", {"cypress": 3, "mossy_oak": 1}, 7.0, 0.65 * dens, 0.4, 1.5, 4, inset=1.5), marsh]
    elif variant == "haunted":
        tiles = mix_tiles("bog", "swamp_water", 0.6)
        put(_kit("swamp/structure", "ruined_shack", seed), 0.0, 0.0, rng.uniform(0, TAU), 4.0)
        for j in range(4):
            a = TAU * j / 4 + rng.uniform(-0.4, 0.4)
            put(_kit("swamp/prop", "wisp", seed + j), math.cos(a) * half * 0.55, math.sin(a) * half * 0.55)
        put(_kit("swamp/prop", "bones", seed), 3.0, 3.5, rng.uniform(0, TAU))
        layers = [L("swamp/tree", {"snag": 5, "mossy_oak": 1}, 5.0, 0.75 * dens, 0.4, 1.0, 4, inset=1.5),
                  L("swamp/plant", {"fungus_stump": 1, "sawgrass": 2, "cypress_knees": 1}, 3.5, 0.5 * dens, 0.3, 0.6, 3),
                  L("swamp/prop", {"rotten_log": 1, "bones": 0.4}, 8.0, 0.3 * dens, 0.0, 1.4, 3)]
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"swamp_patch_{variant}_{seed}", LAYOUT, extra)


_LEN = {"length": Param(0.0, 0.0, 60.0, "boardwalk, bridge or dock length in metres (0: its own)")}
register("swamp", "tree", tree, TREES, ("swamp", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="bald cypress with knees, mangrove, a live oak hung with moss, a dead snag",
         params={"height": Param(0.0, 0.0, 30.0, "height in metres (0: from the seed)")})
register("swamp", "plant", plant, PLANTS, ("swamp", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="cattails, sawgrass, water lilies, duckweed, water hyacinth, cypress knees, bog cotton, a fungus stump")
register("swamp", "structure", structure, STRUCTURES, ("swamp", "building"), LAYOUT, params=_LEN,
         doc="a shack on stilts, boardwalks, a dock, a plank bridge and a ruined shack")
register("swamp", "prop", prop, PROPS, ("swamp", "prop"), LAYOUT, clips=prop_clips,
         doc="a punt, fish trap, crab pot, lantern post, rotten log, bones, a wisp, a still, a rocking chair, drums")
register("swamp", "animal", animal, list(ANIMALS), ("swamp", "animal", "creature"), "folk", clips=animal_clips,
         doc="an alligator, a heron and a nutria on beast rigs")
register("swamp", "ground", ground, GROUNDS, ("swamp", "tile"), LAYOUT)
register("swamp", "patch", patch, PATCHES, ("swamp", "scatter"), LAYOUT,
         doc="bayou, mangrove, bog, boardwalk and haunted hollow on 8 m ground tiles",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer plants than usual")})
