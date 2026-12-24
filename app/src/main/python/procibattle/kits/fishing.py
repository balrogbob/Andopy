"""The fishing kit: the fish you catch, the tackle you catch them with and
the places you fish from. Eight freshwater fish (trout, bass, pike, carp,
catfish, perch, koi and sunfish) swim in "swim", nose to +z, with how big
they grow, how rare they are, how hard they fight, where they live and what
they bite on in meta. Tackle is a rod whose tip bends in "cast" (with a
"tip" socket for the line), a reel whose handle turns, floats, lures, a
landing net, a tackle box whose lid opens, a cooler, a bait tin and a
bucket. Boats (a rowboat whose oars row, a flat-bottomed jon boat with an
outboard, a bass boat and a float tube) sit at their waterline. Places are
a dock that runs `length` metres, a fishing pier, a bait shop, an ice
fishing hut over its hole, a cleaning table and a rod rack. Ground tiles and
patches lay out a lake shore, a river bank, a frozen lake and a marina, each
with "spots" in meta where the fish are.

On the "leisure" atlas, shared with the golf kit.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, flat_poly, normalize, prism, rot_x, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .coast import FISH_PROFILE, _belly, _fin, _spindle
from .frost import floor, meta_size, torus

LAYOUT = "leisure"
TAU = N.TAU
TILE = 8.0


def _rng(*key):
    return N.rng_for("fishing", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- fish

# length (m), depth, width, skin, dorsal, tail, weight range (kg), rarity (0 common .. 1 rare), fight, habitat, bait
FISH = {
    "trout": (0.45, 0.1, 0.06, "trout_skin", 0.35, 0.8, (0.4, 3.0), 0.4, 0.7, "river", ["fly", "spinner", "worm"]),
    "bass": (0.45, 0.14, 0.08, "bass_skin", 0.5, 0.8, (0.5, 4.0), 0.3, 0.8, "lake", ["crank", "worm", "popper"]),
    "pike": (0.9, 0.13, 0.09, "pike_skin", 0.25, 0.8, (1.5, 12.0), 0.6, 0.9, "lake", ["spoon", "crank"]),
    "carp": (0.6, 0.2, 0.11, "carp_skin", 0.45, 0.8, (2.0, 14.0), 0.5, 0.6, "pond", ["corn", "bread", "worm"]),
    "catfish": (0.8, 0.14, 0.13, "catfish_skin", 0.2, 0.7, (1.0, 20.0), 0.6, 0.7, "river", ["worm", "cut_bait"]),
    "perch": (0.25, 0.08, 0.04, "perch_stripes", 0.6, 0.7, (0.1, 1.0), 0.1, 0.3, "lake", ["worm", "spinner"]),
    "koi": (0.5, 0.15, 0.09, "koi_skin", 0.4, 0.9, (1.0, 8.0), 0.9, 0.4, "pond", ["bread", "corn"]),
    "sunfish": (0.18, 0.12, 0.035, "sunfish_skin", 0.7, 0.6, (0.05, 0.6), 0.05, 0.2, "pond", ["worm", "bread"]),
}


def fish(variant="trout", seed=0):
    """A fish, nose to +z, belly on y = 0, its tail beating in "swim".
    meta: weight (kg) of this one and the range, rarity, fight, habitat,
    bait."""
    rng = _rng("fish", variant, seed)
    L, d, w, skin, dorsal, tail, (lo, hi), rarity, fight, habitat, bait = FISH[variant]
    k = rng.uniform(0.8, 1.25)
    L, d, w = L * k, d * k, w * k
    m = _model(f"fishing_{variant}_{seed}", "fish", fish=variant, weight=round(lo + (hi - lo) * ((k - 0.8) / 0.45), 2),
               weight_range=[lo, hi], rarity=rarity, fight=fight, habitat=habitat, bait=bait,
               length=round(L, 3), swim_speed=round(L * 2.0, 2))
    b, t = Mesh(), Mesh()
    th = d * tail
    cy = max(d / 2, th * 0.55) + 0.005
    with uv_density(1.0 / max(L, 0.2)):
        prof = FISH_PROFILE
        if variant == "pike":                                       # long and straight, a duck-bill snout
            prof = [(0.0, 0.2), (0.1, 0.45), (0.3, 0.9), (0.6, 1.0), (0.8, 0.8), (0.92, 0.45), (1.0, 0.15)]
        elif variant == "catfish":                                  # a broad flat head
            prof = [(0.0, 0.15), (0.15, 0.35), (0.4, 0.85), (0.7, 1.0), (0.9, 0.9), (1.0, 0.5)]
        elif variant == "sunfish":
            prof = [(0.0, 0.2), (0.15, 0.5), (0.35, 0.95), (0.6, 1.0), (0.85, 0.7), (1.0, 0.2)]
        body = _spindle(L, d, w, skin, prof, 12).transformed(translate(0.0, cy, 0.0))
        if variant not in ("koi",):
            body = _belly(body, cy - d * 0.15)
        b.merge(body)
        er = max(d * 0.08, 0.006)
        eye_z = L * (0.36 if variant != "catfish" else 0.4)
        for sx in (-1, 1):
            b.merge(sphere(er, "fish_eye", 3, 6, (sx * w * 0.36, cy + d * 0.12, eye_z)))
        # dorsal fin(s); a perch has a spiky first one
        _fin(b, [(0.0, cy + d * 0.45, L * 0.15), (0.0, cy + d * (0.5 + dorsal), L * 0.02),
                 (0.0, cy + d * 0.45, -L * 0.15)])
        if variant in ("perch", "bass"):
            _fin(b, [(0.0, cy + d * 0.42, -L * 0.12), (0.0, cy + d * (0.4 + dorsal * 0.6), -L * 0.18),
                     (0.0, cy + d * 0.4, -L * 0.3)])
        for sx in (-1, 1):                                          # pectoral fins
            p = (sx * w * 0.45, cy - d * 0.1, L * 0.2)
            _fin(b, [p, (p[0] + sx * d * 0.35, p[1] - d * 0.15, p[2] - d * 0.4), (p[0], p[1] - d * 0.05, p[2] - d * 0.3)])
        if variant == "catfish":                                    # whiskers
            for sx in (-1, 1):
                for j in range(2):
                    a = (0.0, cy - d * 0.05 * j, L / 2 - L * 0.02)
                    b.merge(N.limb([a, (sx * d * 0.6, cy - d * 0.3 - j * d * 0.2, L / 2 - L * 0.1)], [0.004, 0.002],
                                   "catfish_skin", 3))
        if variant == "carp" or variant == "koi":                   # barbels
            for sx in (-1, 1):
                b.merge(N.limb([(sx * w * 0.2, cy - d * 0.2, L / 2 - L * 0.03), (sx * w * 0.3, cy - d * 0.35, L / 2)],
                               [0.004, 0.002], "fin", 3))
        fork = 0.5 if variant in ("trout", "perch", "carp", "koi") else 0.9
        _fin(t, [(0.0, 0.0, 0.0), (0.0, th / 2, -th * 0.7), (0.0, th * 0.1 * fork, -th * 0.45 * fork),
                 (0.0, -th / 2, -th * 0.7)])
    m.add("body", b)
    m.add("tail", t, offset=(0.0, cy, -L / 2 + L * 0.02), parent="body")
    H.joint(m, "tail", "y", -0.35, 0.35)
    asm.add_socket(m, "mouth", (0.0, cy, L / 2), (0.0, 0.0, 1.0), part="body", kind="hook")
    return meta_size(m)


def fish_clips(variant, seed=0):
    return asm.joint_clips(lambda: fish(variant, seed), 8, 10, "swim")


# --------------------------------------------------------------------------- tackle

TACKLE = ["rod", "fly_rod", "reel", "float", "spoon", "crank", "popper", "landing_net", "tackle_box", "cooler",
          "bait_tin", "bucket"]


def tackle(variant="rod", seed=0):
    """Fishing gear at real size. The rods' tips bend in "cast" and their
    "tip" socket is where the line leaves; the reel's handle turns in "reel";
    the tackle box and cooler lids open in "open"."""
    rng = _rng("tackle", variant, seed)
    m = _model(f"fishing_{variant}_{seed}", "item", item=variant)
    b = Mesh()
    m.add("body", b)
    clip = None
    with uv_density(4.0):
        if variant in ("rod", "fly_rod"):
            L = 2.4 if variant == "rod" else 2.7
            b.merge(cylinder(0.016, 0.014, 0.35, "cork", 8, "z", (0.0, 0.0, 0.0)))
            b.merge(cylinder(0.012, 0.012, 0.1, "steel", 8, "z", (0.0, 0.0, 0.22)))
            butt = L * 0.5
            b.merge(cylinder(0.011, 0.007, butt, "hull_green" if variant == "rod" else "dark_wood", 6, "z",
                             (0.0, 0.0, 0.27 + butt / 2)))
            tip = Mesh()
            tip.merge(cylinder(0.007, 0.002, L - butt - 0.27, "hull_green" if variant == "rod" else "dark_wood", 6, "z",
                               (0.0, 0.0, (L - butt - 0.27) / 2)))
            for k in range(4):                                       # line guides
                z = (k + 0.5) * (L - butt - 0.27) / 4
                tip.merge(torus(0.008, 0.0015, "steel", 6, 3).transformed(rot_x(math.pi / 2)), translate(0.0, -0.01, z))
            m.add("tip", tip, (0.0, 0.0, 0.27 + butt), parent="body")
            H.joint(m, "tip", "x", -0.5, 0.1)
            asm.add_socket(m, "tip_line", (0.0, 0.0, L - butt - 0.27), (0.0, 0.0, 1.0), part="tip", kind="line")
            asm.add_socket(m, "grip", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), part="body", kind="hand")
            m.meta.update(length=L, line_weight=6 if variant == "rod" else 2)
            clip = "cast"
            if variant == "rod":
                b.merge(_reel_body(), translate(0.0, -0.05, 0.12))
        elif variant == "reel":
            b.merge(_reel_body())
            handle = Mesh()
            handle.merge(box(0.08, 0.008, 0.012, "gunmetal", center=(0.04, 0.0, 0.0)))
            handle.merge(cylinder(0.008, 0.008, 0.025, "cork", 6, "z", (0.08, 0.0, 0.015)))
            m.add("handle", handle, (0.04, 0.0, 0.0), parent="body")
            H.joint(m, "handle", "x", 0.0, TAU, spin=TAU)
            clip = "reel"
        elif variant == "float":
            b.merge(sphere(0.02, "bobber", 3, 8, (0.0, 0.02, 0.0)))
            b.merge(cylinder(0.002, 0.002, 0.03, "plastic_white", 4, "y", (0.0, 0.05, 0.0)))
            m.meta["floats"] = True
        elif variant == "spoon":
            sp = sphere(0.02, "lure_spoon", 3, 8, stretch=(0.6, 0.15, 1.6))
            b.merge(sp, translate(0.0, 0.0, 0.0))
            b.merge(torus(0.004, 0.001, "steel", 6, 3).transformed(rot_x(math.pi / 2)), translate(0.0, 0.0, 0.036))
            b.merge(N.limb([(0.0, 0.0, -0.032), (0.0, -0.006, -0.045), (0.0, 0.0, -0.05)], [0.001] * 3, "steel", 3))
        elif variant in ("crank", "popper"):
            L = 0.07 if variant == "crank" else 0.06
            body = _spindle(L, 0.02, 0.015, "lure_paint", FISH_PROFILE if variant == "crank" else
                            [(0.0, 0.3), (0.3, 1.0), (0.8, 1.0), (1.0, 0.7)], 8)
            b.merge(body)
            if variant == "crank":                                   # a diving lip
                b.merge(box(0.016, 0.001, 0.014, "plastic_white", center=(0.0, -0.004, L / 2 + 0.005)).transformed(
                    rot_x(0.6)))
            for z in (-L * 0.3, L * 0.15):                           # treble hooks
                b.merge(N.limb([(0.0, -0.01, z), (0.0, -0.022, z)], [0.0008, 0.0008], "steel", 3))
        elif variant == "landing_net":
            b.merge(cylinder(0.012, 0.012, 1.1, "dark_wood", 6, "z", (0.0, 0.0, 0.0)))
            hoop = torus(0.22, 0.008, "steel", 14, 3)
            b.merge(hoop, translate(0.0, 0.0, 0.77))
            bag = S.lathe([(0.21, 0.0), (0.16, -0.15), (0.06, -0.28), (0.0, -0.3)], 10, "net")
            b.merge(bag, translate(0.0, 0.0, 0.77))
        elif variant in ("tackle_box", "cooler"):
            W, D, Hh = (0.4, 0.22, 0.16) if variant == "tackle_box" else (0.6, 0.38, 0.36)
            mat = "tackle_green" if variant == "tackle_box" else "plastic_white"
            b.merge(box(W, Hh, D, {"default": mat, "top": "plastic_black" if variant == "tackle_box" else mat},
                        center=(0.0, Hh / 2, 0.0)))
            lid = Mesh()
            lid.merge(box(W + 0.01, 0.05, D + 0.01, mat if variant == "tackle_box" else "plastic_red",
                          center=(0.0, 0.025, D / 2)))
            lid.merge(box(0.12, 0.02, 0.03, "plastic_black", center=(0.0, 0.06, D / 2)))
            m.add("lid", lid, (0.0, Hh, -D / 2), parent="body")
            H.joint(m, "lid", "x", -1.6, 0.0)
            if variant == "tackle_box":                              # trays of lures under the lid
                for i in range(5):
                    b.merge(box(0.06, 0.012, 0.06, rng.pick(["lure_paint", "lure_spoon", "bobber", "worm_pink"]),
                                center=(-W / 2 + 0.05 + i * (W - 0.1) / 4, Hh + 0.002, 0.0)))
            clip = "open"
        elif variant == "bait_tin":
            b.merge(cylinder(0.06, 0.06, 0.06, "metal", 12, "y", (0.0, 0.03, 0.0)))
            b.merge(cylinder(0.055, 0.055, 0.005, "mud", 12, "y", (0.0, 0.057, 0.0)))
            for _ in range(4):
                a = rng.uniform(0, TAU)
                pts = [(math.cos(a + j * 0.7) * 0.03, 0.063, math.sin(a + j * 0.7) * 0.03) for j in range(4)]
                b.merge(N.limb(pts, [0.004] * 4, "worm_pink", 4))
        elif variant == "bucket":
            b.merge(S.lathe([(0.12, 0.0), (0.15, 0.3), (0.14, 0.3)], 12, "plastic_white", caps=False))
            b.merge(cylinder(0.12, 0.12, 0.01, "plastic_white", 12, "y", (0.0, 0.005, 0.0)))
            b.merge(cylinder(0.138, 0.138, 0.01, "pond_water", 12, "y", (0.0, 0.22, 0.0)))
            b.merge(N.limb([(math.cos(a) * 0.15, 0.3 + math.sin(a) * 0.12, 0.0) for a in
                            [k * math.pi / 6 for k in range(7)]], [0.004] * 7, "steel", 3))
        else:
            raise ValueError(variant)
    m.meta["clip"] = clip
    return meta_size(m)


def _reel_body():
    r = Mesh()
    r.merge(cylinder(0.03, 0.03, 0.03, "gunmetal", 12, "x", (0.0, 0.0, 0.0)))
    r.merge(cylinder(0.022, 0.022, 0.032, "steel", 10, "x", (0.0, 0.0, 0.0)))
    r.merge(box(0.01, 0.04, 0.02, "gunmetal", center=(0.0, 0.03, 0.0)))
    return r


def tackle_clips(variant, seed=0):
    build = lambda: tackle(variant, seed)  # noqa: E731
    clip = build().meta.get("clip")
    return asm.joint_clips(build, 8, 8, clip) if clip else H.idle(build)


# --------------------------------------------------------------------------- boats

BOATS = ["rowboat", "jon_boat", "bass_boat", "float_tube"]


def _open_hull(b, edge, y0, y1, side, lining, rim):
    """An open boat: flaring sides, a rim to walk your hands along, and a lined
    inside with a floor at y = 0.02. edge: (z, half width) from stern to bow.
    Returns inside(z0, z1): the outline of the space within, between two z."""
    def ring_(wide, long, y):
        left = [(x * wide, y, z * long) for z, x in edge]
        return left + [(-x, y, z) for x, y, z in reversed(left)]
    low, top = ring_(0.74, 0.93, y0), ring_(1.0, 1.0, y1)
    lip, foot = ring_(0.9, 0.965, y1), ring_(0.72, 0.92, 0.02)
    n = len(top)
    for i in range(n):
        j = (i + 1) % n
        out = normalize((top[i][0] + top[j][0], 0.0, 0.4 * (top[i][2] + top[j][2])))
        if i == n - 1:
            out = (0.0, 0.0, -1.0)                                   # the transom
        elif i == n // 2 - 1:
            out = (0.0, 0.0, 1.0)
        for face, material, way in (([low[i], low[j], top[j], top[i]], side, out),
                                    ([foot[i], foot[j], lip[j], lip[i]], lining, tuple(-v for v in out)),
                                    ([top[i], top[j], lip[j], lip[i]], rim, (0.0, 1.0, 0.0))):
            b.poly(face, material, tuple(sum(p[k] for p in face) / 4 - way[k] for k in range(3)))
    b.merge(flat_poly([(x, z) for x, _, z in foot], 0.02, lining, cell=1.0))
    b.merge(flat_poly([(x, z) for x, _, z in low], y0, side, cell=1.0, up=False))

    def inside(z0, z1):
        zs = sorted({max(z0, min(z1, z * 0.94)) for z, _ in edge})
        at = [(half_at(z) * 0.86, z) for z in zs]
        return at + [(-x, z) for x, z in reversed(at)]

    def half_at(z):
        z = max(edge[0][0], min(edge[-1][0], z / 0.94))
        for (za, a), (zb, c) in zip(edge, edge[1:]):
            if z <= zb:
                return a + (c - a) * (z - za) / (zb - za)
        return edge[-1][1]
    return inside


def boat(variant="rowboat", seed=0):
    """A small fishing boat, bow to +z, its floor at y = 0 and
    meta["waterline"] below it; rod holders are "rod_N" sockets."""
    rng = _rng("boat", variant, seed)
    m = _model(f"fishing_{variant}_{seed}", "boat", boat=variant)
    b = Mesh()
    m.add("body", b)
    rods = []
    clip = None
    with uv_density(1.0):
        if variant in ("rowboat", "jon_boat", "bass_boat"):
            L, W, Hh, wl = {"rowboat": (3.6, 1.4, 0.55, -0.2), "jon_boat": (4.2, 1.6, 0.5, -0.15),
                            "bass_boat": (5.6, 2.1, 0.6, -0.25)}[variant]
            hull = {"rowboat": rng.pick(["hull_white", "hull_red", "hull_green"]), "jon_boat": "metal",
                    "bass_boat": rng.pick(["hull_red", "paint_blue"])}[variant]
            bow = 0.15 if variant == "rowboat" else (0.8 if variant == "jon_boat" else 0.05)
            edge = []                                                # how wide it is, from the stern (-z) to the bow
            for t in (k / 8 for k in range(9)):
                taper = 1.0 if t < 0.55 else max(bow, math.cos((t - 0.55) / 0.45 * math.pi / 2))
                edge.append((-L / 2 + t * L, W / 2 * taper))
            inside = _open_hull(b, edge, wl - 0.05, Hh, hull, "planks" if variant == "rowboat" else "rubber",
                                "white_paint" if variant != "jon_boat" else "metal")
            if variant == "rowboat":
                for z in (-0.9, 0.2, 1.0):
                    b.merge(box(W * (0.88 if z < 0.5 else 0.62), 0.05, 0.28, "planks", center=(0.0, Hh * 0.6, z)))
                for side in (-1, 1):
                    oar = Mesh()
                    oar.merge(cylinder(0.025, 0.025, 2.2, "oak", 6, "x", (side * 1.1, 0.0, 0.0)))
                    oar.merge(box(0.45, 0.02, 0.14, "oak", center=(side * 2.0, 0.0, 0.0)))
                    name = "oar_l" if side < 0 else "oar_r"
                    m.add(name, oar, (side * W / 2, Hh + 0.05, -0.1), parent="body")
                    H.joint(m, name, "y", -0.5, 0.5)
                clip = "row"
                rods = [(-W / 2 + 0.1, Hh, -1.4), (W / 2 - 0.1, Hh, -1.4)]
            else:
                for z0, z1 in ((L / 2 - 1.6, L / 2), (-L / 2, -L / 2 + 1.0)):                       # casting decks
                    b.merge(prism(inside(z0, z1), 0.02, Hh - 0.08, "rubber", cell=1.0))
                for z in (-0.6, 0.4):
                    b.merge(cylinder(0.04, 0.04, 0.5, "chrome", 6, "y", (0.0, 0.25, z)))
                    b.merge(box(0.45, 0.12, 0.45, "leather", center=(0.0, 0.56, z)))
                if variant == "bass_boat":
                    b.merge(box(0.5, 0.45, 0.4, "hull_white", center=(W * 0.25, Hh + 0.1, 0.0)))   # console
                    b.merge(box(0.45, 0.02, 0.3, "glass", center=(W * 0.25, Hh + 0.4, 0.15)).transformed(rot_x(0.3)))
                    b.merge(box(0.3, 0.2, 0.6, "plastic_black", center=(0.0, Hh + 0.05, L / 2 - 0.3)))  # trolling motor
                motor = Mesh()
                motor.merge(box(0.4, 0.55, 0.5, "plastic_black", center=(0.0, 0.25, 0.0)))
                motor.merge(box(0.12, 0.7, 0.2, "gunmetal", center=(0.0, -0.3, 0.0)))
                prop = Mesh()
                for k in range(3):
                    prop.merge(box(0.03, 0.18, 0.06, "metal", center=(0.0, 0.09, 0.0)).transformed(rot_z(k * TAU / 3)))
                m.add("motor", motor, (0.0, Hh, -L / 2 - 0.2), parent="body")
                m.add("prop", prop, (0.0, -0.62, -0.15), parent="motor")
                H.joint(m, "motor", "y", -0.5, 0.5)
                H.joint(m, "prop", "z", 0.0, TAU, spin=TAU * 4)
                clip = "run"
                rods = [(-W / 2 + 0.15, Hh, -L / 2 + 0.5), (W / 2 - 0.15, Hh, -L / 2 + 0.5), (0.0, Hh, L / 2 - 0.4)]
            m.meta.update(waterline=wl, length=L, beam=W, seats=2 if variant != "bass_boat" else 3)
        elif variant == "float_tube":
            ring_ = torus(0.42, 0.16, "plastic_black", 14, 6, 0.0)
            b.merge(ring_, translate(0.0, 0.16, 0.0))
            b.merge(box(0.5, 0.05, 0.4, "canvas", center=(0.0, 0.05, 0.0)))
            b.merge(box(0.4, 0.4, 0.1, "canvas", center=(0.0, 0.4, -0.38)))
            for sx in (-1, 1):
                b.merge(box(0.18, 0.12, 0.3, "tackle_green", center=(sx * 0.45, 0.36, 0.0)))
            m.meta.update(waterline=-0.15, length=1.2, beam=1.2, seats=1)
            rods = [(0.5, 0.35, 0.1)]
        else:
            raise ValueError(variant)
    for i, r in enumerate(rods):
        asm.add_socket(m, f"rod_{i}", r, (0.0, 0.6, 0.8), part="body", kind="rod")
    asm.add_socket(m, "seat", (0.0, 0.3, 0.0), (0.0, 1.0, 0.0), part="body", kind="seat")
    m.meta["clip"] = clip
    return meta_size(m)


def boat_clips(variant, seed=0):
    build = lambda: boat(variant, seed)  # noqa: E731
    clip = build().meta.get("clip")
    return asm.joint_clips(build, 8, 6, clip) if clip else H.idle(build)


# --------------------------------------------------------------------------- places

PLACES = ["dock", "fishing_pier", "bait_shop", "ice_hut", "cleaning_table", "rod_rack", "bench", "sign"]


def place(variant="dock", seed=0, length=8.0):
    """Where you fish from. A dock runs `length` metres along +z from the
    shore at z = 0, its deck at y = 0.6 over water at y = 0 (piles reach
    down to y = -1.5); "end" and "shore" sockets chain it. The ice hut stands
    over its hole."""
    rng = _rng("place", variant, seed)
    m = _model(f"fishing_{variant}_{seed}", "building", place=variant)
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant in ("dock", "fishing_pier"):
            L = float(length) if variant == "dock" else max(12.0, float(length))
            W = 1.8 if variant == "dock" else 3.0
            deck = 0.6 if variant == "dock" else 1.6
            b.merge(box(W, 0.1, L, {"default": "weathered", "top": "dock_boards"}, center=(0.0, deck - 0.05, L / 2)))
            n = int(L // 2.5) + 1
            for k in range(n):
                z = min(L - 0.15, 0.15 + k * 2.5)
                for sx in (-1, 1):
                    b.merge(cylinder(0.11, 0.11, deck + 1.6, "logs", 8, "y", (sx * (W / 2 - 0.05), deck / 2 - 0.8, z)))
            if variant == "fishing_pier":                           # rails and a T end
                for sx in (-1, 1):
                    b.merge(box(0.08, 0.08, L, "weathered", center=(sx * (W / 2 - 0.04), deck + 1.0, L / 2)))
                    for k in range(n):
                        b.merge(box(0.08, 1.0, 0.08, "weathered", center=(sx * (W / 2 - 0.04), deck + 0.5,
                                                                         min(L - 0.15, 0.15 + k * 2.5))))
                b.merge(box(8.0, 0.1, 3.0, {"default": "weathered", "top": "dock_boards"}, center=(0.0, deck - 0.05,
                                                                                                    L + 1.5)))
                for x in (-3.8, 3.8):
                    b.merge(cylinder(0.11, 0.11, deck + 1.6, "logs", 8, "y", (x, deck / 2 - 0.8, L + 2.8)))
                b.merge(cylinder(0.18, 0.18, 0.04, "life_ring", 12, "z", (W / 2, deck + 0.7, L * 0.5)))
                L += 3.0
            else:
                b.merge(cylinder(0.12, 0.12, 0.3, "logs", 8, "y", (W / 2 - 0.1, deck + 0.15, L - 0.2)))
                b.merge(torus(0.22, 0.06, "life_ring", 12, 4).transformed(rot_x(math.pi / 2)),
                        translate(-W / 2 - 0.02, deck + 0.4, L * 0.6))
            asm.add_socket(m, "shore", (0.0, deck, 0.0), (0.0, 0.0, -1.0), part="body", kind="chain")
            asm.add_socket(m, "end", (0.0, deck, L), (0.0, 0.0, 1.0), part="body", kind="chain")
            m.meta.update(deck=deck, length=L, over_water=True)
        elif variant == "bait_shop":
            W, D, Hh = 5.0, 4.0, 3.0
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.0, Hh, "siding", 2.0)
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, 0.0, 0.15, "planks", "planks", 1.0)
            H.gable_roof(b, -W / 2, -D / 2, W / 2, D / 2, Hh, 1.2, "shingle", "siding", ridge="x")
            H.door(b, (-1.2, 0.0, D / 2), (0.0, 1.0), 0.9, 2.1, "front_door", "white_paint")
            H.window(b, (0.9, 1.5, D / 2), (0.0, 1.0), 1.4, 1.0, "house_window", "white_paint")
            b.merge(box(1.3, 1.0, 0.06, "bait_sign", center=(0.3, Hh + 0.4, D / 2 + 0.35)))
            H.awning(b, -W / 2 + 0.2, W / 2 - 0.2, D / 2, 2.4, 1.2, 0.35, "awning_green", 0.2)
            b.merge(box(1.0, 0.9, 0.6, "plastic_white", center=(1.8, 0.45, D / 2 + 0.7)))      # the bait cooler
            m.meta["shop"] = "bait"
            asm.add_socket(m, "door", (-1.2, 0.0, D / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
        elif variant == "ice_hut":
            b.merge(flat_poly([(-1.4, -1.4), (1.4, -1.4), (1.4, 1.4), (-1.4, 1.4)], 0.0, "frozen_lake", cell=2.8),
                    translate(0.0, 0.01, 0.0))
            b.merge(cylinder(0.18, 0.18, 0.02, "ice_hole", 12, "y", (0.6, 0.02, 2.0)))
            H.walls(b, -1.0, -1.2, 1.0, 1.2, 0.0, 2.0, rng.pick(["siding_blue", "hull_red", "siding"]), 2.0)
            H.gable_roof(b, -1.0, -1.2, 1.0, 1.2, 2.0, 0.5, "metal", "metal", ridge="z", overhang=0.15)
            H.door(b, (0.0, 0.0, 1.2), (0.0, 1.0), 0.7, 1.7, "front_door", "white_paint")
            b.merge(cylinder(0.06, 0.06, 0.8, "metal", 6, "y", (0.7, 2.4, -0.7)))           # stove pipe
            for sx in (-1, 1):                                       # runners
                b.merge(box(0.08, 0.08, 2.6, "metal", center=(sx * 0.9, 0.04, 0.0)))
            m.meta.update(hole=[0.6, 2.0], on_ice=True)
        elif variant == "cleaning_table":
            b.merge(box(1.4, 0.06, 0.6, "dock_boards", center=(0.0, 0.92, 0.0)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(box(0.06, 0.9, 0.06, "weathered", center=(sx * 0.62, 0.45, sz * 0.24)))
            b.merge(cylinder(0.01, 0.01, 0.4, "steel", 6, "y", (0.6, 1.15, -0.25)))
            b.merge(box(0.25, 0.02, 0.04, "steel", center=(-0.3, 0.96, 0.1)))
            b.merge(box(0.4, 0.3, 0.4, "plastic_white", center=(0.5, 0.15, 0.0)))
        elif variant == "rod_rack":
            b.merge(box(1.6, 0.08, 0.3, "oak", center=(0.0, 0.3, 0.0)))
            b.merge(box(1.6, 0.08, 0.3, "oak", center=(0.0, 1.4, -0.2)))
            for sx in (-0.75, 0.75):
                b.merge(box(0.08, 1.5, 0.08, "oak", center=(sx, 0.75, -0.1)))
            for k in range(5):
                x = -0.6 + k * 0.3
                b.merge(N.limb([(x, 0.34, 0.0), (x, 2.4, -0.35)], [0.01, 0.004], rng.pick(["hull_green", "dark_wood"]),
                               5))
                b.merge(cylinder(0.014, 0.014, 0.25, "cork", 6, "y", (x, 0.5, -0.02)))
        elif variant == "bench":
            b.merge(box(1.6, 0.06, 0.4, "weathered", center=(0.0, 0.45, 0.0)))
            for sx in (-0.65, 0.65):
                b.merge(box(0.08, 0.45, 0.35, "weathered", center=(sx, 0.22, 0.0)))
        elif variant == "sign":
            b.merge(cylinder(0.05, 0.05, 1.6, "weathered", 6, "y", (0.0, 0.8, 0.0)))
            b.merge(box(1.0, 0.5, 0.04, "bait_sign", center=(0.0, 1.4, 0.04)))
        else:
            raise ValueError(variant)
    if variant not in ("dock", "fishing_pier"):
        m.parts["body"].mesh = floor(b)
    return meta_size(m)


# --------------------------------------------------------------------------- plants

PLANTS = ["willow", "birch", "pine", "cattails", "water_lily", "bush"]


def plant(variant="willow", seed=0):
    """Plants of the water's edge; crowns sway in "sway"."""
    rng = _rng("plant", variant, seed)
    m = _model(f"fishing_{variant}_{seed}", "plant")
    b = Mesh()
    m.add("body", b)
    crown = Mesh()
    pivot = (0.0, 0.0, 0.0)
    with uv_density(1.0):
        if variant == "willow":
            h = rng.uniform(5.0, 7.0)
            b.merge(N.limb([(0.0, 0.0, 0.0), (0.2, h * 0.5, 0.1), (0.0, h * 0.8, 0.0)], [0.35, 0.25, 0.15], "bark", 7))
            pivot = (0.0, h * 0.8, 0.0)
            for k in range(14):                                     # hanging curtains of leaves
                a = TAU * k / 14 + rng.uniform(-0.1, 0.1)
                r = rng.uniform(1.8, 2.8)
                top = (math.cos(a) * r * 0.6, h * 0.95 + rng.uniform(-0.3, 0.3), math.sin(a) * r * 0.6)
                low = (math.cos(a) * r, rng.uniform(0.6, 1.6), math.sin(a) * r)
                mid = ((top[0] + low[0]) / 2 * 1.15, (top[1] + low[1]) / 2 + 0.6, (top[2] + low[2]) / 2 * 1.15)
                crown.merge(N.limb([top, mid, low], [0.35, 0.3, 0.12], "leaves", 4))
            crown.merge(N.blob((0.0, h * 0.95, 0.0), 1.8, "leaves", rng, (1.2, 0.5, 1.2)))
        elif variant == "birch":
            h = rng.uniform(6.0, 9.0)
            b.merge(N.limb([(0.0, 0.0, 0.0), (0.1, h * 0.6, 0.0), (0.0, h, 0.0)], [0.18, 0.13, 0.06], "bark_birch", 7))
            pivot = (0.0, h * 0.6, 0.0)
            for k in range(4):
                c = (rng.uniform(-0.8, 0.8), h * rng.uniform(0.65, 0.95), rng.uniform(-0.8, 0.8))
                crown.merge(N.blob(c, rng.uniform(0.8, 1.3), "leaves", rng, (1.0, 1.2, 1.0)))
        elif variant == "pine":
            h = rng.uniform(7.0, 10.0)
            b.merge(cylinder(0.22, 0.08, h, "bark", 7, "y", (0.0, h / 2, 0.0)))
            pivot = (0.0, h * 0.3, 0.0)
            for k in range(5):
                r = 2.2 - k * 0.4
                crown.merge(S.lathe([(r, 0.0), (0.0, h * 0.3)], 8, "pine"), translate(0.0, h * 0.25 + k * h * 0.14, 0.0))
        elif variant == "cattails":
            for _ in range(rng.randrange(8, 14)):
                x, z = rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6)
                hh = rng.uniform(1.2, 1.9)
                tip = (x + rng.uniform(-0.15, 0.15), hh, z + rng.uniform(-0.15, 0.15))
                crown.merge(N.limb([(x, 0.0, z), tip], [0.012, 0.008], "reeds", 4))
                crown.merge(cylinder(0.03, 0.03, 0.22, "dark_wood", 6, "y", (tip[0], hh - 0.2, tip[2])))
            crown.merge(N.tuft(rng, 10, 1.0, 0.5, "reeds", 0.03, 0.2))
        elif variant == "water_lily":
            for _ in range(rng.randrange(4, 8)):
                x, z, r = rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), rng.uniform(0.15, 0.3)
                b.merge(cylinder(r, r, 0.01, "lily_pad", 10, "y", (x, 0.005, z)))
            for _ in range(rng.randrange(1, 3)):
                x, z = rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8)
                for k in range(6):
                    a = TAU * k / 6
                    b.merge(sphere(0.05, "plastic_white", 2, 5, (x + math.cos(a) * 0.05, 0.05, z + math.sin(a) * 0.05),
                                   (0.6, 0.5, 1.2)))
                b.merge(sphere(0.03, "paint_yellow", 2, 5, (x, 0.07, z)))
            m.meta["floats"] = True
        elif variant == "bush":
            for _ in range(rng.randrange(3, 6)):
                r = rng.uniform(0.4, 0.7)
                c = (rng.uniform(-0.6, 0.6), r * 1.1 + rng.uniform(0.0, 0.3), rng.uniform(-0.6, 0.6))
                crown.merge(N.blob(c, r, "leaves", rng))
        else:
            raise ValueError(variant)
    if crown.tris:
        m.add("crown", crown, pivot, parent="body")
        m.parts["crown"].mesh = crown.transformed(translate(-pivot[0], -pivot[1], -pivot[2]))
        H.joint(m, "crown", "z", -0.03, 0.03)
    if not b.tris:
        b.merge(cylinder(0.05, 0.05, 0.02, "mud", 6, "y", (0.0, 0.01, 0.0)))
    m.parts["body"].mesh = floor(b, 0.0)
    return meta_size(m)


def plant_clips(variant, seed=0):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["shore_grass", "reeds", "mud_bank", "pebble_beach", "pond", "river", "frozen", "snow"]


def ground(variant="shore_grass", seed=0):
    """An 8 m ground tile, top at y = 0.05 (water too)."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"shore_grass": "grass", "reeds": "mud", "mud_bank": "mud", "pebble_beach": "pebbles", "pond": "pond_water",
           "river": "river_water", "frozen": "frozen_lake", "snow": "snow"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0)
        if variant == "reeds":
            for _ in range(rng.randrange(6, 12)):
                c = (rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5))
                m.merge(N.tuft(rng, 9, rng.uniform(1.0, 1.8), 0.3, "reeds", 0.03, 0.15, c=c), translate(0.0, 0.05, 0.0))
        elif variant == "pond":
            for _ in range(rng.randrange(0, 4)):
                x, z, r = rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5), rng.uniform(0.2, 0.4)
                m.merge(cylinder(r, r, 0.01, "lily_pad", 10, "y", (x, 0.06, z)))
        elif variant == "pebble_beach":
            for _ in range(rng.randrange(3, 7)):
                c = (rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5))
                m.merge(N.rock(rng, rng.uniform(0.1, 0.3), "rock", 0.6, c=c), translate(0.0, 0.05, 0.0))
        elif variant == "shore_grass":
            for _ in range(rng.randrange(2, 6)):
                c = (rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5))
                m.merge(N.tuft(rng, 7, 0.4, 0.15, "dry_grass", 0.03, 0.3, c=c), translate(0.0, 0.05, 0.0))
    return H.one(f"fishing_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[TILE, TILE],
                 water=variant in ("pond", "river"), ice=variant == "frozen")


PATCHES = ["lake_shore", "river_bank", "frozen_lake", "marina"]


def patch(variant="lake_shore", seed=0, size=40.0, density=1.0):
    """A place to fish, size metres square (8 m steps). lake_shore,
    marina and frozen_lake have the water to +z with a dock or huts out on
    it; river_bank has a river down the middle. meta["spots"] lists
    [x, z, fish...] where the fish are; boats float at their waterline."""
    size = max(scatter.TILE * 3, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    L = scatter.Layer
    extra, keep, spots, floats = [], [], [], {}

    def put(model, x, z, turn=0.0, r=0.0):
        if model.meta.get("waterline") is not None:
            floats[f"feature_{len(extra)}"] = 0.05 - model.meta["waterline"]
        extra.append((model, (x, z), turn))
        if r:
            keep.append((x, z, r))

    shore = half - 16.0                                             # the last two rows of tiles are water
    if variant in ("lake_shore", "marina", "frozen_lake"):
        water, edge, land = {"frozen_lake": ("frozen", "snow", "snow")}.get(variant, ("pond", "reeds", "shore_grass"))

        def tiles(i, j, x, z):
            if z > shore:
                return ("fishing/ground", water)
            return ("fishing/ground", edge if z > shore - 8 and (i % 3 != 1 or variant == "frozen_lake") else land)
        if variant == "frozen_lake":
            for k in range(3):
                x = (k - 1) * 9.0
                put(registry.build("fishing/place", "ice_hut", seed + k), x, shore + 6.0, 0.0, 3.0)
                spots.append([x + 0.6, shore + 8.0, "perch", "pike", "trout"])
            layers = [L("fishing/plant", {"pine": 1}, 5.0, 0.9 * dens, 0.3, 2.0, 3)]
        else:
            dock_x = -8.0 if variant == "marina" else 0.0
            put(registry.build("fishing/place", "dock", seed, length=10.0), dock_x, shore - 3.0, 0.0, 2.0)
            if variant == "marina":
                put(registry.build("fishing/place", "bait_shop", seed), -half + 6.0, shore - 12.0, 0.0, 4.0)
                put(registry.build("fishing/boat", "bass_boat", seed), dock_x + 3.0, shore + 4.0, 0.0)
                put(registry.build("fishing/boat", "jon_boat", seed), dock_x - 2.6, shore + 3.5, 0.0)
                put(registry.build("fishing/place", "fishing_pier", seed, length=12.0), 8.0, shore - 3.0, 0.0, 2.5)
                put(registry.build("fishing/place", "cleaning_table", seed), dock_x + 4.0, shore - 8.0, 0.0, 1.0)
            else:
                put(registry.build("fishing/boat", "rowboat", seed), 6.0, shore + 3.0, 0.6)
                put(registry.build("fishing/place", "bench", seed), 4.0, shore - 7.0, 0.0, 1.0)
                put(registry.build("fishing/place", "rod_rack", seed), -4.0, shore - 7.0, 0.0, 1.0)
                put(registry.build("fishing/plant", "water_lily", seed), -8.0, shore + 6.0, 0.0)
            spots = [[dock_x, shore + 9.0, "bass", "perch", "pike"], [-half + 6.0, shore + 10.0, "carp", "sunfish"],
                     [half - 6.0, shore + 12.0, "pike", "bass"]]
            layers = [L("fishing/plant", {"willow": 1, "birch": 2, "bush": 2}, 5.0, 0.9 * dens, 0.3, 1.6, 3)]
    elif variant == "river_bank":
        def tiles(i, j, x, z):
            if abs(x) < 4.5:
                return ("fishing/ground", "river")
            if abs(x) < 12.5:
                return ("fishing/ground", "pebble_beach" if (j % 2) else "mud_bank")
            return ("fishing/ground", "shore_grass")
        keep.append((0.0, 0.0, 0.0))
        for k, z in enumerate((-half * 0.5, half * 0.4)):
            spots.append([0.0, z, "trout", "catfish"])
            put(registry.build("fishing/place", "bench", seed + k), -6.5, z, math.pi / 2, 1.0)
        put(registry.build("fishing/place", "sign", seed), 6.5, 0.0, -math.pi / 2, 1.0)
        layers = [L("fishing/plant", {"willow": 1, "birch": 1, "bush": 2, "cattails": 2}, 5.0, 0.9 * dens, 0.3, 1.6, 3)]
    else:
        raise ValueError(variant)
    paths = [([(-half, 0.0), (half, 0.0)], 9.0)] if variant == "river_bank" else \
        [([(-half, shore - 2.0), (half, shore - 2.0)], 3.0), ([(-half, shore + 4.0), (half, shore + 4.0)], 16.0)]
    out = scatter.scatter(layers, size, seed, keep, [] if variant == "river_bank" else paths[1:], tiles,
                          f"fishing_patch_{variant}_{seed}", LAYOUT, extra)
    for name, y in floats.items():
        p = out.parts[name]
        p.offset = (p.offset[0], y, p.offset[2])
    out.meta.update(spots=[[round(v, 2) if isinstance(v, float) else v for v in s] for s in spots], theme=variant)
    return out


register("fishing", "fish", fish, list(FISH), ("fishing", "animal", "water"), LAYOUT, clips=fish_clips,
         doc="trout, bass, pike, carp, catfish, perch, koi and sunfish, with how big, rare and fierce they are")
register("fishing", "tackle", tackle, TACKLE, ("fishing", "item"), LAYOUT, clips=tackle_clips,
         doc="rods, a reel, a float, lures, a landing net, a tackle box, a cooler, a bait tin and a bucket")
register("fishing", "boat", boat, BOATS, ("fishing", "vehicle", "boat"), LAYOUT, clips=boat_clips,
         doc="a rowboat, a jon boat, a bass boat and a float tube")
register("fishing", "place", place, PLACES, ("fishing", "building", "prop"), LAYOUT,
         params={"length": Param(8.0, 3.0, 60.0, "a dock's length in metres")},
         doc="a dock, a fishing pier, a bait shop, an ice fishing hut, a cleaning table, a rod rack, a bench, a sign")
register("fishing", "plant", plant, PLANTS, ("fishing", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="a willow, a birch, a pine, cattails, water lilies and a bush")
register("fishing", "ground", ground, GROUNDS, ("fishing", "tile"), LAYOUT,
         doc="8 m tiles of shore grass, reeds, mud, pebbles, pond, river, ice and snow")
register("fishing", "patch", patch, PATCHES, ("fishing", "scatter"), LAYOUT,
         params={"size": Param(40.0, 24.0, 96.0, "side of the square in metres (8 m steps)")},
         doc="a lake shore, a river bank, a frozen lake with huts and a marina")
