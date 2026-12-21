"""Jungle kit: rainforest trees (a buttressed kapok, a strangler fig, a
canopy tree hung with lianas, banana, tree fern, bamboo, a jungle palm and
a cycad), understorey plants, overgrown temple ruins, an explorer's camp,
jungle animals, small creatures, ground tiles and rainforest, clearing,
river, temple and bamboo grove patches (atlas layout "jungle", which the
swamp kit shares; the animals are beast rigs on the "folk" atlas).

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Trees and plants hang their leaves on a
"crown" part that rocks in "sway". Ruins are mossy where they face up and
hung with vines; the stepped shrine has a "summit" socket and a "stairs"
socket at the foot of its stair. Walls and rope bridges run along +x from
x = 0 with end_a / end_b sockets. The hammock swings in "swing", the
campfire flickers in "burn". Small creatures are jointed models on the
jungle atlas: snakes slither, frogs hop, butterflies and dragonflies flap,
the turtle walks. Ground tiles are 8 x 8 m, top surface at y = 0.05.
Standard library only.
"""

import math

from .. import assembly as asm
from .. import beast, registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, extrude, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import campfire, fin, floor, meta_size

LAYOUT = "jungle"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("jungle", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _hash(p, salt=0):
    v = math.sin(p[0] * 12.9898 + p[1] * 78.233 + p[2] * 37.719 + salt * 3.1) * 43758.5453
    return v - math.floor(v)


def overgrown(mesh, moss="temple_moss", up=0.55, patches=0.2, salt=0):
    """Moss takes the faces that look up, and a scatter of whole other faces."""
    out = Mesh()
    for a, b, c, ua, ub, uc, mat in mesh.tris:
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        ln = math.sqrt(sum(x * x for x in n)) or 1.0
        n = tuple(round(x / ln, 2) for x in n)
        plane = round(sum(n[i] * a[i] for i in range(3)), 1)              # the same for every triangle of a face
        if n[1] > up or (n[1] > -0.3 and _hash(n, salt + plane) < patches):
            mat = moss
        out.tris.append((a, b, c, ua, ub, uc, mat))
    return out


def vine(top, length, rng, mat="liana", r=0.03, leaves=True):
    """A liana hanging from `top`, swinging a little out of true, with leaves along it."""
    pts, x, z = [], top[0], top[2]
    segs = max(2, int(length / 0.8))
    for i in range(segs + 1):
        t = i / segs
        pts.append((x + math.sin(t * 3 + rng.uniform(0, 1)) * 0.12, top[1] - length * t,
                    z + math.cos(t * 2.5 + rng.uniform(0, 1)) * 0.12))
    m = N.limb(pts, [r] * len(pts), mat, 4)
    if leaves:
        for i in range(1, len(pts), 2):
            p = pts[i]
            a = rng.uniform(0, TAU)
            N.strip([p, (p[0] + math.cos(a) * 0.3, p[1] - 0.1, p[2] + math.sin(a) * 0.3)], [0.02, 0.18],
                    "jungle_leaf", m=m)
    return m


def leaf(m, base, heading, length, width, rise, droop, mat, segs=6, shape=None):
    """One big leaf (or frond) arching out from base along heading."""
    path = N.arc(base, heading, length, rise, droop, segs)
    shape = shape or [0.05, 0.55, 0.9, 1.0, 0.85, 0.5, 0.0]
    if len(shape) != len(path):
        shape = [shape[min(int(i * len(shape) / len(path)), len(shape) - 1)] for i in range(len(path))]
        shape[-1] = 0.0
    N.strip(path, [w * width for w in shape], mat, m=m)
    return path


def _buttress(a, reach, h, mat, thick=0.22):
    """A buttress root: a thin triangular fin running out from the trunk at heading a."""
    fin_ = extrude([(0.2, -0.05), (reach, -0.05), (reach * 0.85, 0.25), (0.2, h)], thick, mat)
    return fin_.transformed(rot_y(a))


def _collide_trunk(m, r, h=4.0):
    asm.box_collider(m, "body", (-r, 0.0, -r), (r, h, r))
    m.meta["trunk_radius"] = round(r, 3)


# --------------------------------------------------------------------------- trees

TREES = ["kapok", "strangler_fig", "canopy", "banana", "tree_fern", "bamboo", "jungle_palm", "cycad"]


def tree(variant="kapok", seed=0, height=0.0):
    """Rainforest trees. height 0 picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = _model(f"jungle_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    base_h = {"kapok": 21.0, "strangler_fig": 15.0, "canopy": 13.0, "banana": 4.2, "tree_fern": 5.0, "bamboo": 9.0,
              "jungle_palm": 12.0, "cycad": 2.2}[variant]
    h = height or base_h * rng.uniform(0.85, 1.1)
    r = 0.3
    with uv_density(1.0):
        if variant in ("kapok", "canopy"):
            kapok = variant == "kapok"
            r = 0.75 if kapok else 0.45
            t, top = N.trunk(h * 0.86, r, r * 0.55, rng, "kapok_bark" if kapok else "bark", 0.02, 5, 9)
            b.merge(t)
            for k in range(rng.randrange(5, 7) if kapok else rng.randrange(3, 5)):
                a = TAU * k / 6 + rng.uniform(-0.3, 0.3)
                b.merge(_buttress(a, (2.8 if kapok else 1.4) * rng.uniform(0.8, 1.2), (4.0 if kapok else 1.8)
                                  * rng.uniform(0.8, 1.2), "kapok_bark" if kapok else "bark"))
            spread = h * (0.42 if kapok else 0.38)
            ends = []
            for k in range(rng.randrange(5, 8)):                         # big limbs reaching out level
                a = TAU * k / 6 + rng.uniform(-0.4, 0.4)
                L = spread * rng.uniform(0.6, 0.95)
                y0 = top[1] - rng.uniform(0.5, 2.5)
                end = (top[0] + math.cos(a) * L, y0 + L * 0.3, top[2] + math.sin(a) * L)
                crown.merge(N.limb([(top[0], y0, top[2]), (top[0] + math.cos(a) * L * 0.5, y0 + L * 0.25,
                                                            top[2] + math.sin(a) * L * 0.5), end],
                                   [r * 0.45, r * 0.3, r * 0.15], "kapok_bark" if kapok else "bark", 6))
                ends.append(end)
            for e in ends + [top]:                                       # a flat umbrella of foliage
                for _ in range(2):
                    c = (e[0] + rng.uniform(-1.2, 1.2), e[1] + rng.uniform(0.3, 1.2), e[2] + rng.uniform(-1.2, 1.2))
                    crown.merge(N.blob(c, rng.uniform(2.0, 3.0) * (1.0 if kapok else 0.8), "jungle_leaf", rng,
                                       (1.25, 0.7, 1.25), 0.3, 4, 8))
            for e in ends[:4]:                                           # lianas hanging from the limbs
                crown.merge(vine((e[0] * 0.8, e[1] - 0.3, e[2] * 0.8), e[1] * rng.uniform(0.45, 0.8), rng))
            if not kapok:
                for e in ends[:3]:                                       # bromeliads perched on the limbs
                    crown.merge(_rosette(rng, (e[0] * 0.6, e[1] - 0.5, e[2] * 0.6), 0.35, "bromeliad", 7))
            pivot = (0.0, h * 0.55, 0.0)
        elif variant == "strangler_fig":
            r = 1.1
            for k in range(12):                                          # netted roots fused round the dead host
                a = TAU * k / 12 + rng.uniform(-0.15, 0.15)
                twist = rng.uniform(-0.6, 0.6)
                pts = []
                for i in range(6):
                    t = i / 5
                    rr = r * (1.0 - 0.35 * t) + (0.6 if i == 0 else 0.0)
                    aa = a + twist * t
                    pts.append((math.cos(aa) * rr, h * 0.7 * t - (0.05 if i == 0 else 0.0), math.sin(aa) * rr))
                b.merge(N.limb(pts, [0.2, 0.16, 0.14, 0.13, 0.12, 0.12], "strangler", 5))
            for k in range(3):                                           # cross-ties between the roots
                y = h * (0.15 + 0.2 * k)
                pts = [(math.cos(TAU * j / 8) * (r * (1 - 0.35 * y / (h * 0.7))), y + rng.uniform(-0.3, 0.3),
                        math.sin(TAU * j / 8) * (r * (1 - 0.35 * y / (h * 0.7)))) for j in range(9)]
                b.merge(N.limb(pts, [0.08] * 9, "strangler", 4))
            top = (0.0, h * 0.7, 0.0)
            ends = []
            for k in range(6):
                a = TAU * k / 6 + rng.uniform(-0.3, 0.3)
                L = h * rng.uniform(0.25, 0.35)
                end = (math.cos(a) * L, top[1] + L * 0.5, math.sin(a) * L)
                crown.merge(N.limb([top, end], [0.3, 0.12], "strangler", 5))
                ends.append(end)
                crown.merge(N.blob((end[0], end[1] + 0.6, end[2]), rng.uniform(2.0, 2.8), "jungle_leaf", rng,
                                   (1.2, 0.7, 1.2), 0.3, 4, 8))
                if k % 2 == 0:                                           # aerial roots dropping to the ground
                    crown.merge(N.limb([(end[0] * 0.8, end[1] - 0.2, end[2] * 0.8),
                                        (end[0] * 0.85, end[1] * 0.4, end[2] * 0.85),
                                        (end[0] * 0.9, 0.0, end[2] * 0.9)], [0.05, 0.04, 0.06], "strangler", 4))
            crown.merge(N.blob((0.0, top[1] + 2.5, 0.0), 3.0, "jungle_leaf", rng, (1.2, 0.7, 1.2), 0.3, 4, 8))
            b = floor(b)
            m.parts["body"].mesh = b
            pivot = (0.0, h * 0.65, 0.0)
        elif variant == "banana":
            r = 0.16
            stems = rng.randrange(1, 4)
            for s in range(stems):
                a = rng.uniform(0, TAU)
                off = 0.0 if s == 0 else rng.uniform(0.5, 0.9)
                hh = h * (1.0 if s == 0 else rng.uniform(0.5, 0.8))
                base = (math.cos(a) * off, 0.0, math.sin(a) * off)
                top = (base[0], hh * 0.62, base[2])
                b.merge(N.limb([(base[0], -0.03, base[2]), top], [r * 1.2, r * 0.8], "palm_trunk", 7))
                for k in range(rng.randrange(6, 9)):                     # paddle leaves, ragged and arching
                    ha = TAU * k / 7 + rng.uniform(-0.2, 0.2)
                    leaf(crown, (top[0], top[1] - 0.1, top[2]), ha, hh * 0.5, 0.65 * hh / 4.2, hh * 0.35,
                         hh * 0.45, "banana_leaf")
                if s == 0:                                               # a hanging bunch and its purple bud
                    c = (top[0] + 0.35, top[1] - 0.5, top[2])
                    for j in range(5):
                        crown.merge(cylinder(0.12, 0.1, 0.15, "fruit", 7, "y", (c[0], c[1] - j * 0.16, c[2])))
                    crown.merge(sphere(0.13, "rafflesia", 3, 7, (c[0], c[1] - 1.0, c[2]), (1.0, 1.6, 1.0)))
            pivot = (0.0, h * 0.5, 0.0)
        elif variant == "tree_fern":
            r = 0.16
            t, top = N.trunk(h * 0.8, r, r * 0.8, rng, "bark_dark", 0.1, 4, 7)
            b.merge(t)
            for k in range(rng.randrange(10, 14)):                       # lacy fronds spraying out
                ha = TAU * k / 12 + rng.uniform(-0.15, 0.15)
                leaf(crown, top, ha, h * 0.5, 0.7, h * 0.15, h * 0.28, "tree_fern")
            for k in range(5):
                ha = TAU * k / 5
                crown.merge(N.limb([top, (top[0] + math.cos(ha) * 0.3, top[1] + 0.3, top[2] + math.sin(ha) * 0.3)],
                                   [0.06, 0.02], "fern", 4))                # fiddleheads uncurling
            pivot = (0.0, h * 0.75, 0.0)
        elif variant == "bamboo":
            r = 1.0
            for k in range(rng.randrange(12, 18)):                       # a clump of culms leaning outward
                a = rng.uniform(0, TAU)
                off = rng.uniform(0.0, 0.8)
                hh = h * rng.uniform(0.6, 1.1)
                lean = rng.uniform(0.05, 0.18) * hh
                base = (math.cos(a) * off, -0.03, math.sin(a) * off)
                tip = (base[0] + math.cos(a) * lean, hh, base[2] + math.sin(a) * lean)
                mat = "bamboo" if rng.random() < 0.8 else "bamboo_dry"
                b.merge(N.limb([base, tip], [0.07, 0.05], mat, 6))
                for j in range(4):                                       # leafy sprays near the top
                    t = 0.6 + 0.12 * j
                    p = (base[0] + (tip[0] - base[0]) * t, hh * t, base[2] + (tip[2] - base[2]) * t)
                    for _ in range(3):
                        ha = rng.uniform(0, TAU)
                        leaf(crown, p, ha, 0.7, 0.14, 0.1, 0.35, "leaves_light", 3, [0.1, 1.0, 0.6, 0.0])
            pivot = (0.0, h * 0.4, 0.0)
        elif variant == "jungle_palm":
            r = 0.18
            lean = rng.uniform(0.04, 0.12)
            a = rng.uniform(0, TAU)
            top = (math.cos(a) * lean * h, h, math.sin(a) * lean * h)
            path = N.bent((0.0, -0.03, 0.0), top, (-math.cos(a) * lean * h * 0.5, -math.sin(a) * lean * h * 0.5), 5)
            b.merge(N.limb(path, [r * 1.4, r, r * 0.95, r * 0.9, r * 0.9, r * 0.9], "palm_trunk", 7))
            b.merge(cylinder(r * 1.05, r * 1.0, 1.2, "palm_frond", 8, "y", (top[0], top[1] - 0.6, top[2])))  # crownshaft
            for k in range(rng.randrange(9, 12)):
                ha = TAU * k / 10 + rng.uniform(-0.15, 0.15)
                leaf(crown, top, ha, h * 0.35, 1.0, 1.0 - (k % 2) * 0.6, h * 0.3, "palm_frond")
            for k in range(3):
                ha = TAU * k / 3
                crown.merge(sphere(0.12, "fruit", 3, 6, (top[0] + math.cos(ha) * 0.25, top[1] - 0.8,
                                                        top[2] + math.sin(ha) * 0.25)))
            pivot = top
        elif variant == "cycad":
            r = 0.3
            b.merge(N.limb([(0.0, -0.03, 0.0), (0.0, h * 0.5, 0.0), (0.0, h * 0.62, 0.0)], [r * 1.1, r, r * 0.9],
                           "palm_trunk", 8))
            top = (0.0, h * 0.6, 0.0)
            for k in range(rng.randrange(14, 18)):                       # a stiff rosette of fronds
                ha = TAU * k / 16 + rng.uniform(-0.1, 0.1)
                leaf(crown, top, ha, h * 0.75, 0.5, h * 0.35, h * 0.2, "cycad")
            crown.merge(sphere(0.22, "fruit", 3, 8, (0.0, top[1] + 0.15, 0.0), (1.0, 1.6, 1.0)))
            pivot = top
        else:
            raise ValueError(variant)
    N.sway(m, crown, pivot, 0.025)
    meta_size(m)
    _collide_trunk(m, r, min(h, 4.0))
    return m


def tree_clips(variant, seed):
    return asm.joint_clips(lambda: tree(variant, seed), 8, 4, "sway")


def _rosette(rng, c, size, mat, n=8, centre="bromeliad"):
    """A bromeliad-style rosette of upturned leaves around a coloured heart."""
    m = Mesh()
    for k in range(n):
        a = TAU * k / n + rng.uniform(-0.2, 0.2)
        leaf(m, c, a, size, size * 0.35, size * 0.5, size * 0.2, mat if k % 2 else "leaves_dark", 4,
             [0.3, 1.0, 0.7, 0.0])
    m.merge(sphere(size * 0.2, centre, 2, 6, (c[0], c[1] + size * 0.15, c[2])))
    return m


# --------------------------------------------------------------------------- plants

PLANTS = ["monstera", "elephant_ear", "heliconia", "bromeliad", "orchid", "pitcher_plant", "rafflesia", "fern",
          "ground_cover", "giant_lily"]


def plant(variant="monstera", seed=0):
    """Understorey plants; their leaves rock in "sway"."""
    rng = _rng("plant", variant, seed)
    m = _model(f"jungle_{variant}_{seed}", "plant")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    k = rng.uniform(0.85, 1.15)
    with uv_density(1.0):
        if variant in ("monstera", "elephant_ear"):
            split = variant == "monstera"
            for j in range(rng.randrange(5, 8)):
                a = TAU * j / 6 + rng.uniform(-0.3, 0.3)
                L = (1.1 if split else 1.4) * k * rng.uniform(0.8, 1.1)
                stalk_end = (math.cos(a) * L * 0.5, L * rng.uniform(0.6, 0.9), math.sin(a) * L * 0.5)
                b.merge(N.limb([(0.0, 0.0, 0.0), stalk_end], [0.03, 0.02], "palm_frond", 4))
                leaf(crown, stalk_end, a, L * 0.8, L * (0.75 if split else 0.65), 0.05, L * 0.35,
                     "monstera" if split else "jungle_leaf", 5, [0.4, 0.9, 1.0, 0.8, 0.4, 0.0])
            pivot = (0.0, 0.5, 0.0)
        elif variant == "heliconia":
            for j in range(rng.randrange(4, 7)):                         # tall paddle leaves
                a = rng.uniform(0, TAU)
                hh = 1.8 * k * rng.uniform(0.8, 1.1)
                top = (math.cos(a) * 0.2, hh * 0.6, math.sin(a) * 0.2)
                b.merge(N.limb([(0.0, 0.0, 0.0), top], [0.03, 0.02], "palm_frond", 4))
                leaf(crown, top, a, hh * 0.45, 0.35, hh * 0.25, hh * 0.15, "banana_leaf", 5)
            for j in range(3):                                           # hanging zig-zag bracts
                a = TAU * j / 3 + 0.5
                c = (math.cos(a) * 0.35, 1.3 * k, math.sin(a) * 0.35)
                crown.merge(N.limb([(c[0] * 0.3, 0.0, c[2] * 0.3), c], [0.02, 0.015], "palm_frond", 4))
                for i in range(5):
                    s = 1 if i % 2 else -1
                    p = (c[0] + s * 0.06, c[1] - i * 0.1, c[2])
                    crown.merge(S.lathe([(0.0, 0.0), (0.05, 0.03), (0.0, 0.14)], 5, "heliconia")
                                .transformed(translate(*p), rot_z(s * 1.2)))
            pivot = (0.0, 0.4, 0.0)
        elif variant == "bromeliad":
            crown.merge(_rosette(rng, (0.0, 0.0, 0.0), 0.6 * k, "bromeliad", 12))
            crown.merge(cylinder(0.03, 0.02, 0.6, "heliconia", 5, "y", (0.0, 0.3, 0.0)))
            crown.merge(sphere(0.07, "heliconia", 3, 6, (0.0, 0.62, 0.0), (1.0, 1.8, 1.0)))
            pivot = (0.0, 0.0, 0.0)
        elif variant == "orchid":
            b.merge(N.rock(rng, 0.3, "moss_stone", 0.6))                 # clinging to a mossy stone
            for j in range(3):
                a = TAU * j / 3
                leaf(crown, (0.0, 0.3, 0.0), a, 0.35, 0.12, 0.05, 0.1, "jungle_leaf", 3, [0.4, 1.0, 0.6, 0.0])
            for j in range(2):                                           # arching sprays of flowers
                a = rng.uniform(0, TAU)
                path = N.arc((0.0, 0.3, 0.0), a, 0.5 * k, 0.5, 0.35, 5)
                crown.merge(N.limb(path, [0.012] * len(path), "palm_frond", 3))
                for p in path[2:]:
                    for i in range(5):
                        t = TAU * i / 5
                        crown.merge(sphere(0.04, "orchid", 2, 4, (p[0] + math.cos(t) * 0.04, p[1] - 0.02,
                                                                  p[2] + math.sin(t) * 0.04), (1.0, 0.4, 1.0)))
            pivot = (0.0, 0.3, 0.0)
        elif variant == "pitcher_plant":
            for j in range(rng.randrange(4, 7)):                         # jugs on tendrils, lids up
                a = TAU * j / 5 + rng.uniform(-0.3, 0.3)
                d = rng.uniform(0.25, 0.5)
                hh = rng.uniform(0.2, 0.4) * k
                c = (math.cos(a) * d, 0.0, math.sin(a) * d)
                jug = S.lathe([(0.0, 0.0), (0.08, 0.04), (0.1, hh * 0.5), (0.07, hh * 0.9), (0.08, hh)], 8, "pitcher",
                              caps=False)
                crown.merge(jug.transformed(translate(*c)))
                crown.merge(cylinder(0.085, 0.085, 0.02, "rafflesia", 8, "y", (c[0], hh, c[2])))
                fin(crown, [(c[0] - 0.06, hh + 0.01, c[2]), (c[0] + 0.06, hh + 0.01, c[2]), (c[0], hh + 0.12, c[2] - 0.05)],
                    "pitcher")
            for j in range(4):
                leaf(crown, (0.0, 0.05, 0.0), TAU * j / 4, 0.4, 0.12, 0.08, 0.1, "jungle_leaf", 3, [0.3, 1.0, 0.6, 0.0])
            pivot = (0.0, 0.0, 0.0)
        elif variant == "rafflesia":
            R = 0.45 * k
            for j in range(5):                                           # five fat warty petals
                a = TAU * j / 5
                b.merge(sphere(R * 0.55, "rafflesia", 3, 8, (math.cos(a) * R * 0.75, 0.06, math.sin(a) * R * 0.75),
                               (1.0, 0.25, 0.8)).transformed(rot_y(-a)))
            b.merge(cylinder(R * 0.45, R * 0.38, 0.22, "rafflesia", 12, "y", (0.0, 0.12, 0.0)))
            b.merge(cylinder(R * 0.3, R * 0.3, 0.02, "char", 12, "y", (0.0, 0.235, 0.0)))
            pivot = (0.0, 0.0, 0.0)
        elif variant == "fern":
            for j in range(rng.randrange(8, 12)):
                a = TAU * j / 10 + rng.uniform(-0.2, 0.2)
                leaf(crown, (0.0, 0.05, 0.0), a, 0.9 * k, 0.35, 0.5, 0.45, "fern", 5)
            pivot = (0.0, 0.0, 0.0)
        elif variant == "ground_cover":
            for _ in range(rng.randrange(14, 22)):                       # a mat of heart-shaped leaves
                c = (rng.uniform(-1.0, 1.0), 0.02, rng.uniform(-1.0, 1.0))
                a = rng.uniform(0, TAU)
                leaf(crown, c, a, rng.uniform(0.15, 0.3), 0.18, 0.08, 0.04,
                     rng.pick(["jungle_leaf", "leaves_dark", "monstera"]), 3, [0.6, 1.0, 0.5, 0.0])
            pivot = (0.0, 0.0, 0.0)
        elif variant == "giant_lily":
            for j in range(rng.randrange(2, 4)):                         # huge rimmed pads on still water
                R = rng.uniform(0.7, 1.1) * k
                a = TAU * j / 3 + rng.uniform(-0.4, 0.4)
                c = (math.cos(a) * R * 1.1 if j else 0.0, 0.02, math.sin(a) * R * 1.1 if j else 0.0)
                b.merge(cylinder(R, R, 0.03, "rafflesia", 16, "y", c, cap_mats=("rafflesia", "lily_pad")))
                b.merge(N.limb([(c[0] + math.cos(t) * R, 0.08, c[2] + math.sin(t) * R)
                                for t in (TAU * i / 16 for i in range(17))], [0.05] * 17, "rafflesia", 4, caps=False))
            crown.merge(sphere(0.15, "mosquito_net", 3, 8, (0.0, 0.18, 0.0), (1.0, 0.8, 1.0)))   # a white bloom
            pivot = (0.0, 0.0, 0.0)
        else:
            raise ValueError(variant)
    N.sway(m, crown, pivot, 0.04)
    meta_size(m)
    return m


def plant_clips(variant, seed):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- ruins

RUINS = ["stepped_shrine", "carved_head", "stele", "idol", "archway", "wall", "stairs", "altar", "pillar",
         "fallen_pillar"]


def _steps(b, w, n, rise, tread, z0, y0, mat="temple_stone"):
    """A flight of n steps climbing toward -z from z0."""
    for i in range(n):
        b.merge(box(w, rise * (i + 1), tread, {"default": mat, "top": "temple_stone"},
                    center=(0.0, y0 + rise * (i + 1) / 2, z0 - tread * (i + 0.5))))


def ruin(variant="stepped_shrine", seed=0, length=0.0):
    """Overgrown temple ruins: moss on what faces up, vines hung over them.
    length: the wall's run along +x in metres (0: 6 m)."""
    rng = _rng("ruin", variant, seed)
    m = _model(f"jungle_ruin_{variant}_{seed}", "ruin")
    b = Mesh()
    trim = Mesh()                                                        # vines draped over the top
    with uv_density(1.0):
        if variant == "stepped_shrine":
            tiers = 4
            base, step_h = 12.0, 1.5
            for t in range(tiers):
                w = base - t * 2.4
                b.merge(box(w, step_h, w, {"default": "temple_stone", "top": "temple_stone"},
                            center=(0.0, step_h * (t + 0.5), 0.0)))
                b.merge(box(w + 0.2, 0.2, w + 0.2, "temple_carved", center=(0.0, step_h * (t + 1) - 0.1, 0.0)))
            top = step_h * tiers
            n = int(top / 0.3)                                           # the stair up the front
            for i in range(n):
                b.merge(box(3.0, 0.3 * (i + 1), 0.3, {"default": "temple_stone", "top": "temple_stone"},
                            center=(0.0, 0.15 * (i + 1), base / 2 + 1.2 - (i + 0.5) * (base / 2 + 1.2 - (base - 2.4 *
                                                                                                         (tiers - 1)) / 2) / n)))
            for s in (-1, 1):                                            # balustrades
                b.merge(N.limb([(s * 1.7, 0.0, base / 2 + 1.2), (s * 1.7, top, (base - 2.4 * (tiers - 1)) / 2)],
                               [0.25, 0.25], "temple_carved", 4))
            sw = base - 2.4 * tiers + 0.6                               # the little shrine on top
            H.walls(b, -sw / 2, -sw / 2, sw / 2, sw / 2, top, top + 2.6, "temple_carved", 2.0)
            b.merge(box(sw + 0.6, 0.6, sw + 0.6, "temple_stone", center=(0.0, top + 2.9, 0.0)))
            b.merge(box(sw * 0.6, 0.9, sw * 0.6, "temple_carved", center=(0.0, top + 3.6, 0.0)))
            fin(b, [(-0.6, top, sw / 2 + 0.01), (0.6, top, sw / 2 + 0.01), (0.6, top + 1.9, sw / 2 + 0.01),
                    (-0.6, top + 1.9, sw / 2 + 0.01)], "char")
            asm.add_socket(m, "summit", (0.0, top, sw / 2 + 0.6), (0.0, 1.0, 0.0), part="body", kind="spawn")
            asm.add_socket(m, "stairs", (0.0, 0.0, base / 2 + 1.2), (0.0, 0.0, 1.0), part="body", kind="path")
            for _ in range(8):
                a = rng.uniform(0, TAU)
                t = rng.randrange(tiers)
                w = (base - t * 2.4) / 2
                p = (math.cos(a) * w * 0.98, step_h * (t + 1), math.sin(a) * w * 0.98)
                trim.merge(vine(p, step_h * rng.uniform(0.6, 1.0), rng))
            m.meta.update(top=top, walkable=True)
        elif variant == "carved_head":
            s = rng.uniform(1.8, 2.4)
            b.merge(box(1.6 * s, 2.0 * s, 1.5 * s, "temple_carved", center=(0.0, s * 1.0 - 0.15 * s, 0.0)))
            b.merge(box(1.7 * s, 0.5 * s, 1.6 * s, "temple_stone", center=(0.0, 1.95 * s, 0.0)))     # a helmet band
            for sx in (-1, 1):
                b.merge(cylinder(0.22 * s, 0.22 * s, 0.25 * s, "temple_stone", 10, "x",
                                 (sx * 0.9 * s, 1.0 * s, 0.0)))                                      # ear spools
            f = 0.76 * s
            b.merge(box(1.4 * s, 0.16 * s, 0.14 * s, "temple_stone", center=(0.0, 1.55 * s, f)))     # the brow
            for sx in (-1, 1):
                b.merge(box(0.42 * s, 0.22 * s, 0.06 * s, "char", center=(sx * 0.38 * s, 1.33 * s, f)))   # deep eyes
            b.merge(extrude([(f - 0.02 * s, 0.85 * s), (f + 0.3 * s, 0.9 * s), (f - 0.02 * s, 1.45 * s)], 0.42 * s,
                            "temple_carved"))                                                          # the nose
            b.merge(box(0.8 * s, 0.22 * s, 0.16 * s, "temple_stone", center=(0.0, 0.62 * s, f + 0.03 * s)))  # lips
            b.merge(box(0.6 * s, 0.05 * s, 0.05 * s, "char", center=(0.0, 0.62 * s, f + 0.12 * s)))
            for j in range(4):
                side = j % 2
                p = ((rng.uniform(-0.6, 0.6) * s, 2.15 * s, 0.82 * s) if side == 0 else
                     (rng.choice((-1, 1)) * 0.87 * s, 2.15 * s, rng.uniform(-0.6, 0.6) * s))
                trim.merge(vine(p, rng.uniform(0.6, 1.3) * s, rng))
            trim = trim.transformed(translate(0.0, -0.3 * s, 0.0))
            b = floor(b.transformed(translate(0.0, -0.3 * s, 0.0), rot_x(rng.uniform(-0.1, 0.05))))   # sunk and tilted
        elif variant == "stele":
            h = rng.uniform(2.4, 3.4)
            b.merge(box(1.1, 0.3, 0.8, "temple_stone", center=(0.0, 0.15, 0.0)))
            b.merge(box(0.9, h, 0.35, {"default": "temple_stone", "front": "temple_carved", "back": "temple_carved"},
                        center=(0.0, 0.3 + h / 2, 0.0)))
            b.merge(box(1.0, 0.15, 0.45, "temple_stone", center=(0.0, 0.3 + h + 0.07, 0.0)))
            trim.merge(vine((0.35, 0.3 + h, 0.24), h * 0.7, rng))
            b = b.transformed(rot_z(rng.uniform(-0.08, 0.08)))
        elif variant == "idol":
            b.merge(box(1.4, 0.8, 1.4, "temple_stone", center=(0.0, 0.4, 0.0)))
            b.merge(box(1.0, 1.0, 0.8, "temple_carved", center=(0.0, 1.3, 0.0)))        # a squat seated body
            b.merge(box(1.1, 0.9, 0.9, "temple_carved", center=(0.0, 2.25, 0.05)))      # a big head
            b.merge(box(1.3, 0.25, 0.3, "gold", center=(0.0, 2.8, 0.05)))               # a gold crest
            for sx in (-1, 1):
                b.merge(sphere(0.12, "jade", 3, 8, (sx * 0.25, 2.35, 0.5)))           # jade eyes
                b.merge(box(0.22, 0.7, 0.25, "temple_stone", center=(sx * 0.62, 1.2, 0.25)))   # arms
            b.merge(box(0.5, 0.08, 0.06, "char", center=(0.0, 2.0, 0.51)))
            for j in range(3):                                           # offerings at the foot
                a = -0.6 + j * 0.6
                b.merge(S.lathe([(0.0, 0.0), (0.14, 0.02), (0.16, 0.12), (0.12, 0.16)], 8, "terracotta")
                        .transformed(translate(math.sin(a) * 0.5, 0.8, 0.55)))
        elif variant == "archway":
            w, h = 3.2, 4.0
            for s in (-1, 1):
                b.merge(box(1.2, h, 1.4, "temple_stone", center=(s * (w / 2 + 0.6), h / 2, 0.0)))
            for i in range(5):                                           # a corbelled vault closing in
                y = h + i * 0.4
                inset = (i + 1) * 0.3
                for s in (-1, 1):
                    b.merge(box(1.2 + inset, 0.4, 1.4, "temple_stone",
                                center=(s * (w / 2 + 0.6 - inset / 2), y + 0.2, 0.0)))
            b.merge(box(w + 2.4, 0.6, 1.5, "temple_carved", center=(0.0, h + 2.3, 0.0)))
            for i in range(4):
                trim.merge(vine((-w / 2 + i * w / 3, h + 2.0, 0.72), rng.uniform(1.2, 3.0), rng))
            asm.add_socket(m, "way", (0.0, 0.0, 0.7), (0.0, 0.0, 1.0), part="body", kind="path")
        elif variant == "wall":
            L = length or 6.0
            n = max(1, round(L / 1.5))
            tops = []
            for i in range(n):                                           # blocks, the top course broken
                x = (i + 0.5) * L / n
                hh = rng.uniform(1.2, 2.6) if rng.random() < 0.4 else 2.6
                b.merge(box(L / n - 0.04, hh, 0.9, "temple_stone", center=(x, hh / 2, 0.0)))
                if hh > 2.5:
                    b.merge(box(L / n, 0.3, 1.0, "temple_carved", center=(x, hh + 0.15, 0.0)))
                    hh += 0.3
                tops.append((x, hh))
            for _ in range(max(2, n // 2)):
                x, hh = rng.pick(tops)
                trim.merge(vine((x + rng.uniform(-0.4, 0.4), hh - 0.05, 0.52), rng.uniform(0.6, hh * 0.8), rng))
            for _ in range(n // 2):                                      # fallen blocks
                b.merge(box(0.6, 0.4, 0.5, "temple_stone").transformed(
                    translate(rng.uniform(0.2, L - 0.2), 0.18, rng.uniform(0.8, 1.6)), rot_y(rng.uniform(0, 1))))
            asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), part="body", kind="wall")
            asm.add_socket(m, "end_b", (L, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="wall")
            m.meta["length"] = L
        elif variant == "stairs":
            _steps(b, 3.0, 8, 0.3, 0.4, 1.6, 0.0)
            b.merge(box(3.4, 2.4, 1.6, "temple_stone", center=(0.0, 1.2, -2.4)))
            for s in (-1, 1):
                b.merge(N.limb([(s * 1.7, 0.0, 1.6), (s * 1.7, 2.4, -1.6)], [0.25, 0.25], "temple_carved", 4))
            for _ in range(3):
                i = rng.randrange(8)
                b.merge(box(0.5, 0.3, 0.35, "temple_stone").transformed(
                    translate(rng.uniform(-1.4, 1.4), 0.15, 2.2 + rng.uniform(0, 0.8)), rot_y(rng.uniform(0, 1))))
                del i
            m.meta["walkable"] = True
        elif variant == "altar":
            b.merge(box(2.2, 0.3, 1.4, "temple_stone", center=(0.0, 0.15, 0.0)))
            b.merge(box(1.8, 0.8, 1.0, "temple_carved", center=(0.0, 0.7, 0.0)))
            b.merge(box(2.0, 0.2, 1.2, "temple_stone", center=(0.0, 1.2, 0.0)))
            b.merge(S.lathe([(0.0, 0.0), (0.3, 0.05), (0.35, 0.2)], 10, "obsidian").transformed(translate(0.0, 1.3, 0.0)))
            b.merge(sphere(0.12, "jade", 3, 8, (0.6, 1.4, 0.2)))
        elif variant == "pillar":
            h = rng.uniform(3.0, 4.4)
            b.merge(box(1.0, 0.3, 1.0, "temple_stone", center=(0.0, 0.15, 0.0)))
            b.merge(box(0.7, h, 0.7, "temple_carved", center=(0.0, 0.3 + h / 2, 0.0)))
            b.merge(box(1.0, 0.35, 1.0, "temple_stone", center=(0.0, h + 0.47, 0.0)))
            trim.merge(vine((0.36, h + 0.6, 0.36), h * 0.8, rng))
            trim.merge(vine((-0.36, h + 0.6, 0.2), h * 0.5, rng))
        elif variant == "fallen_pillar":
            for j in range(3):                                           # drums lying where they fell
                L = rng.uniform(0.9, 1.4)
                drum = box(0.7, L, 0.7, "temple_carved").transformed(rot_z(math.pi / 2))
                drum = drum.transformed(translate(j * 1.4 - 1.4, 0.33, rng.uniform(-0.3, 0.3)), rot_y(rng.uniform(-0.3, 0.3)))
                b.merge(drum)
            b.merge(box(1.0, 0.35, 1.0, "temple_stone").transformed(translate(2.6, 0.5, 0.6), rot_z(0.4)))
        else:
            raise ValueError(variant)
        b = overgrown(b, salt=seed)
    lo, _ = b.bounds()
    if lo[1] < -0.04:
        b = b.transformed(translate(0.0, -lo[1] - 0.02, 0.0))
    b.merge(trim)
    m.add("body", b)
    meta_size(m)
    lo, hi = b.bounds()
    asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), (hi[0], hi[1], hi[2]))
    return m


# --------------------------------------------------------------------------- camp

CAMP = ["tent", "hammock", "rope_bridge", "dugout", "stilt_hut", "campfire", "supply_cache", "log_drum", "lookout"]


def _ladder(m, x, z, y0, y1, mat="bamboo", w=0.5):
    for s in (-1, 1):
        m.merge(N.limb([(x + s * w / 2, y0, z), (x + s * w / 2, y1, z)], [0.04, 0.04], mat, 4))
    for i in range(int((y1 - y0) / 0.35)):
        m.merge(cylinder(0.025, 0.025, w, mat, 4, "x", (x, y0 + 0.3 + i * 0.35, z)))


def camp(variant="tent", seed=0, length=0.0):
    """An explorer's jungle camp. The hammock swings in "swing", the campfire
    flickers in "burn". length: the rope bridge's span along +x (0: 10 m)."""
    rng = _rng("camp", variant, seed)
    m = _model(f"jungle_camp_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "tent":
            w, d, h = 2.2, 2.8, 1.8
            for s in (-1, 1):
                b.merge(box(w * 0.72, 0.04, d, "canvas").transformed(translate(s * w * 0.27, h / 2, 0.0), rot_z(-s * 0.9)))
            fin(b, [(-w / 2, 0.0, -d / 2), (w / 2, 0.0, -d / 2), (0.0, h, -d / 2)], "canvas")
            fin(b, [(-w / 2, 0.0, d / 2), (w / 2, 0.0, d / 2), (0.0, h, d / 2)], "mosquito_net")   # a netted door
            for z in (-d / 2 - 0.05, d / 2 + 0.05):
                b.merge(N.limb([(0.0, 0.0, z), (0.0, h + 0.15, z)], [0.03, 0.03], "bamboo", 4))
            b.merge(N.limb([(0.0, h + 0.1, -d / 2 - 0.4), (0.0, h + 0.1, d / 2 + 0.4)], [0.025, 0.025], "rope", 4))
            b.merge(box(w + 0.6, 0.03, d + 0.4, "canvas", center=(0.0, h + 0.5, 0.0)))   # a rain fly above
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * (w / 2 + 0.3), h + 0.5, sz * (d / 2 + 0.2)), (sx * (w / 2 + 0.6), 0.0, sz *
                                                                                         (d / 2 + 0.4))], [0.01, 0.01], "rope", 3))
            asm.add_socket(m, "door", (0.0, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
        elif variant == "hammock":
            span = 3.4
            for s in (-1, 1):
                b.merge(N.limb([(s * span / 2, -0.05, 0.0), (s * span / 2, 2.0, 0.0)], [0.08, 0.07], "bamboo", 6))
            sling = Mesh()
            pts = [(-span / 2 + 0.1 + (span - 0.2) * t, 1.6 - 0.75 * math.sin(t * math.pi), 0.0)
                   for t in (i / 10 for i in range(11))]
            N.strip(pts, [0.02, 0.4, 0.75, 0.85, 0.9, 0.9, 0.9, 0.85, 0.75, 0.4, 0.02], "hammock", (0.0, 0.0, 1.0), sling)
            m.add("sling", sling.transformed(translate(0.0, -1.6, 0.0)), offset=(0.0, 1.6, 0.0), parent="body")
            H.joint(m, "sling", "x", -0.18, 0.18)
            asm.add_socket(m, "seat", (0.0, 0.95, 0.0), (0.0, 1.0, 0.0), part="body", kind="seat")
        elif variant == "rope_bridge":
            L = length or 10.0
            sag = L * 0.06
            n = max(4, int(L / 0.35))
            deck = lambda t: 0.9 - sag * math.sin(t * math.pi)  # noqa: E731
            for i in range(n):                                           # planks, a few missing
                if i and i < n - 1 and rng.random() < 0.08:
                    continue
                t = (i + 0.5) / n
                b.merge(box(0.22, 0.05, 1.2, "planks", center=(t * L, deck(t), 0.0)))
            for s in (-1, 1):
                for y in (0.0, 1.0):                                     # foot and hand ropes
                    pts = [(t * L, deck(t) + y + (0.02 if y == 0 else 0.0), s * 0.6) for t in (i / 12 for i in range(13))]
                    b.merge(N.limb(pts, [0.025] * 13, "rope", 4, caps=False))
                for i in range(1, 12):
                    t = i / 12
                    b.merge(N.limb([(t * L, deck(t), s * 0.6), (t * L, deck(t) + 1.0, s * 0.6)], [0.01, 0.01], "rope", 3))
                for x in (-0.3, L + 0.3):                                # posts at each end
                    b.merge(N.limb([(x, -0.05, s * 0.75), (x, 2.0, s * 0.75)], [0.1, 0.09], "logs", 6))
            asm.add_socket(m, "end_a", (0.0, 0.9, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, 0.9, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            m.meta.update(length=L, walkable=True, deck=0.9, sag=round(sag, 3))
        elif variant == "dugout":
            L = rng.uniform(4.5, 6.0)
            prof = [(-L / 2, 0.06), (-L / 2 + 0.5, 0.3), (-L / 4, 0.4), (L / 4, 0.4), (L / 2 - 0.5, 0.3), (L / 2, 0.06)]
            hull = N.limb([(0.0, 0.42, z) for z, _ in prof], [r for _, r in prof], "logs", 10)
            low = Mesh()                                                 # keep the lower half: a hollowed log
            low.tris = [t for t in hull.tris if (t[0][1] + t[1][1] + t[2][1]) / 3 <= 0.43]
            b.merge(low)
            rim = [(x * 0.97, 0.43, z) for z, r in prof for x in (r,)]
            b.merge(N.limb(rim, [0.04] * len(rim), "logs", 4))
            b.merge(N.limb([(-x, y, z) for x, y, z in rim], [0.04] * len(rim), "logs", 4))
            b.merge(box(0.66, 0.02, L - 1.6, "dark_wood", center=(0.0, 0.2, 0.0)))     # the hollowed floor
            for z in (-0.8, 0.8):
                b.merge(box(0.66, 0.05, 0.25, "planks", center=(0.0, 0.32, z)))
            b.merge(N.limb([(0.25, 0.42, -0.6), (-0.2, 0.42, 1.4)], [0.03, 0.03], "oak", 4))   # a paddle
            b.merge(box(0.16, 0.03, 0.5, "oak", center=(-0.25, 0.42, 1.55)))
            m.meta["seats"] = 2
        elif variant == "stilt_hut":
            w, d, y = 3.6, 3.2, 1.8
            for sx in (-1, 1):
                for sz in (-1, 0, 1):
                    b.merge(N.limb([(sx * w / 2, -0.05, sz * d / 2), (sx * w / 2, y, sz * d / 2)], [0.1, 0.09], "logs", 6))
            b.merge(box(w + 0.6, 0.15, d + 1.4, "bamboo_dry", center=(0.0, y + 0.07, 0.4)))    # floor and a porch
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, y + 0.15, y + 2.2, "bamboo_dry", 1.0)
            H.gable_roof(b, -w / 2, -d / 2, w / 2, d / 2, y + 2.2, 1.8, "thatch", "thatch", ridge="z", overhang=0.7,
                         rake=0.5, thick=0.2, trim="bamboo")
            H.door(b, (0.0, y + 0.15, d / 2), (0.0, 1.0), 0.9, 1.7, "char", "bamboo", 0.06)
            _ladder(b, 0.0, d / 2 + 1.2, 0.0, y + 0.1)
            asm.add_socket(m, "door", (0.0, y + 0.15, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = y + 0.15
        elif variant == "campfire":
            flame = campfire(rng, b)
            for s in (-1, 1):                                            # a spit on forked sticks
                b.merge(N.limb([(s * 0.7, 0.0, 0.0), (s * 0.7, 0.9, 0.0)], [0.03, 0.025], "oak", 4))
            b.merge(cylinder(0.02, 0.02, 1.6, "oak", 4, "x", (0.0, 0.88, 0.0)))
            b.merge(sphere(0.12, "fruit", 3, 6, (0.0, 0.78, 0.0), (1.4, 0.8, 0.8)))
            m.add("flame", flame, offset=(0.0, 0.1, 0.0), parent="body")
            H.joint(m, "flame", "y", -0.5, 0.5)
            asm.add_socket(m, "light", (0.0, 0.6, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "supply_cache":
            for j in range(rng.randrange(3, 6)):
                x, z = rng.uniform(-0.8, 0.8), rng.uniform(-0.6, 0.6)
                if rng.random() < 0.5:
                    b.merge(box(0.6, 0.45, 0.45, "crate").transformed(translate(x, 0.23, z), rot_y(rng.uniform(0, 1))))
                else:
                    b.merge(sphere(0.3, "sacks", 3, 7, (x, 0.2, z), (1.0, 0.7, 1.3)))
            b.merge(cylinder(0.28, 0.28, 0.8, "barrel", 10, "y", (1.0, 0.4, 0.5)))
            tarp = Mesh()
            for s in (-1, 1):
                tarp.merge(box(1.4, 0.03, 2.6, "canvas").transformed(translate(s * 0.6, 1.3, 0.0), rot_z(-s * 0.5)))
            b.merge(tarp)
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.2, 0.0, sz * 1.2), (sx * 1.2, 1.05, sz * 1.2)], [0.03, 0.03], "bamboo", 4))
            b.merge(N.limb([(0.0, 1.62, -1.3), (0.0, 1.62, 1.3)], [0.03, 0.03], "bamboo", 4))
        elif variant == "log_drum":
            L = 1.6
            b.merge(cylinder(0.35, 0.35, L, "logs", 12, "x", (0.0, 0.55, 0.0), cap_mats=("log_end", "log_end")))
            b.merge(box(L * 0.7, 0.02, 0.06, "char", center=(0.0, 0.905, 0.0)))     # the slit
            for s in (-1, 1):
                b.merge(box(0.12, 0.4, 0.6, "dark_wood", center=(s * 0.55, 0.2, 0.0)))
                b.merge(N.limb([(s * 0.3, 0.95, 0.4), (s * 0.15, 1.05, 0.7)], [0.02, 0.03], "oak", 4))   # sticks
        elif variant == "lookout":
            y = 5.0
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.3, -0.05, sz * 1.3), (sx * 1.0, y + 1.1, sz * 1.0)], [0.12, 0.09], "logs", 6))
            b.merge(box(2.6, 0.15, 2.6, "bamboo_dry", center=(0.0, y, 0.0)))
            for s in (-1, 1):
                b.merge(cylinder(0.04, 0.04, 2.2, "bamboo", 4, "x", (0.0, y + 0.9, s * 1.0)))
                b.merge(cylinder(0.04, 0.04, 2.2, "bamboo", 4, "z", (s * 1.0, y + 0.9, 0.0)))
            H.hip_roof(b, -1.1, -1.1, 1.1, 1.1, y + 1.9, 1.2, "thatch", 0.5, 0.15, "bamboo")
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.0, y + 1.1, sz * 1.0), (sx * 1.0, y + 1.95, sz * 1.0)], [0.05, 0.05], "bamboo", 4))
            _ladder(b, 0.0, 1.45, 0.0, y)
            asm.add_socket(m, "lookout", (0.0, y + 0.1, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta.update(floor=y + 0.08)
        else:
            raise ValueError(variant)
    meta_size(m)
    if variant not in ("rope_bridge", "hammock", "campfire"):
        lo, hi = b.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.9, 0.0, lo[2] * 0.9), (hi[0] * 0.9, hi[1], hi[2] * 0.9))
    return m


def camp_clips(variant, seed, **params):
    if variant == "hammock":
        return asm.joint_clips(lambda: camp(variant, seed, **params), 8, 4, "swing")
    if variant == "campfire":
        return asm.joint_clips(lambda: camp(variant, seed, **params), 8, 6, "burn")
    return H.idle(lambda: camp(variant, seed, **params))


# --------------------------------------------------------------------------- animals (beast rigs, folk atlas)

ANIMALS = {
    "jaguar": ("quad", dict(length=1.3, shoulder=0.66, chest=(0.18, 0.22), hips=(0.16, 0.18), neck=0.22, neck_r=0.1,
                            neck_angle=0.3, head=0.22, head_r=0.11, snout=0.08, snout_r=0.065, leg_r=0.065, paw=0.085,
                            ears="round", ear=0.055, tail="thin", tail_len=0.75, tail_r=0.04, tail_lift=-0.8,
                            tail_curl=0.4, coat="fur_tawny", belly="fur_white", eyes="eye_yellow"),
               ["fur_tawny", "fur_tawny", "fur_black"], ("growl", "roar", "growl", "roar"), (1.5, 9.0)),
    "tapir": ("quad", dict(length=1.6, shoulder=0.95, chest=(0.3, 0.34), hips=(0.32, 0.36), tuck=0.0, neck=0.25,
                           neck_r=0.18, neck_angle=0.1, head=0.38, head_r=0.13, snout=0.28, snout_r=0.06, leg_r=0.08,
                           paw=0.1, stance="straight", ears="round", ear=0.07, tail="thin", tail_len=0.08,
                           tail_r=0.04, fangs=False, hooves=True, coat="fur_dark", belly="fur_white", feet="horn",
                           eyes="paint_black"),
              ["fur_dark", "fur_black", "fur_grey"], ("squeak", "snort", "squeak", "squeak"), (1.0, 4.5)),
    "capybara": ("quad", dict(length=1.0, shoulder=0.5, chest=(0.22, 0.24), hips=(0.24, 0.27), tuck=0.0, neck=0.12,
                              neck_r=0.14, neck_angle=0.25, head=0.26, head_r=0.1, snout=0.14, snout_r=0.08,
                              leg_r=0.05, paw=0.06, stance="straight", ears="small", ear=0.04, tail="thin",
                              tail_len=0.03, tail_r=0.03, fangs=False, coat="fur_tawny", belly="fur_tawny",
                              eyes="paint_black"),
                 ["fur_tawny", "fur_dark"], ("squeak", "grunt", "squeak", "squeak"), (0.9, 4.0)),
    "monkey": ("quad", dict(length=0.55, shoulder=0.42, chest=(0.1, 0.12), hips=(0.09, 0.1), tuck=0.1, neck=0.1,
                            neck_r=0.05, neck_angle=0.6, head=0.12, head_r=0.07, snout=0.04, snout_r=0.04, leg_r=0.03,
                            paw=0.04, stance="straight", ears="round", ear=0.04, tail="thin", tail_len=0.7,
                            tail_r=0.025, tail_lift=0.5, tail_curl=0.6, hands=True, coat="fur_dark", belly="fur_tawny",
                            eyes="paint_black"),
               ["fur_dark", "fur_tawny", "fur_black"], ("screech", "screech", "screech", "squeak"), (1.3, 5.5)),
    "anteater": ("quad", dict(length=1.3, shoulder=0.7, chest=(0.18, 0.22), hips=(0.17, 0.2), neck=0.3, neck_r=0.1,
                              neck_angle=-0.1, head=0.45, head_r=0.06, snout=0.4, snout_r=0.025, leg_r=0.06, paw=0.09,
                              ears="small", ear=0.04, tail="bushy", tail_len=0.8, tail_r=0.14, tail_lift=-0.2,
                              fangs=False, coat="fur_grey", belly="fur_black", eyes="paint_black"),
                 ["fur_grey", "fur_dark"], ("snort", "hiss", "snort", "snort"), (0.9, 3.5)),
    "parrot": ("flyer", dict(body=(0.07, 0.08, 0.14), head=0.06, span=0.75, chord=0.18, hover=1.6, wing="bird", ears=0.0,
                             beak=0.05, tail=0.22, fangs=False, coat="paint_red", wing_mat="paint_yellow",
                             eyes="paint_black", beak_mat="paint_white", feet="paint_black"),
               ["paint_red", "paint_yellow", "skin_green"], ("screech", "screech", "screech", "screech"), (0.0, 0.0)),
    "toucan": ("flyer", dict(body=(0.07, 0.08, 0.13), head=0.065, span=0.7, chord=0.17, hover=1.6, wing="bird",
                             ears=0.0, beak=0.16, tail=0.14, fangs=False, coat="paint_black", wing_mat="paint_black",
                             eyes="eye_yellow", beak_mat="paint_yellow", feet="skin_grey"),
               ["paint_black"], ("squeak", "screech", "squeak", "squeak"), (0.0, 0.0)),
}


def animal(variant="jaguar", seed=0):
    """Jungle animals on procibattle.beast rigs (in the "folk" atlas)."""
    rng = _rng("animal", variant, seed)
    plan, kw, coats, voice, speeds = ANIMALS[variant]
    cls = beast.Flyer if plan == "flyer" else beast.Quad
    spec = cls(**kw)
    spec.coat = rng.pick(coats)
    spec = spec.scaled(rng.uniform(0.92, 1.08))
    m = (beast.flyer if plan == "flyer" else beast.quadruped)(spec, f"jungle_{variant}_{seed}")
    beast._finish(m)
    names = ("alert", "attack", "hurt", "die")
    m.meta.update(kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)})
    if speeds[0]:
        m.meta.update(walk_speed=speeds[0], run_speed=speeds[1])
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- small creatures (jungle atlas)

CRITTERS = ["snake", "banded_snake", "tree_frog", "poison_frog", "butterfly", "dragonfly", "river_turtle"]


def _snake(m, rng, length, r, skin, n=8):
    seg = length / n
    prev = None
    for i in range(n):
        part = Mesh()
        rr = r * (1.0 - 0.6 * max(0.0, (i - n * 0.5) / (n * 0.5)))
        part.merge(cylinder(rr * 0.92, rr, seg * 1.08, skin, 8, "z", (0.0, 0.0, -seg / 2)))
        if i == 0:
            part.merge(sphere(rr * 1.3, skin, 3, 8, (0.0, 0.01, 0.02), (1.1, 0.7, 1.5)))
            for sx in (-1, 1):
                part.merge(sphere(rr * 0.28, "fish_eye", 2, 5, (sx * rr * 0.8, rr * 0.4, rr * 0.9)))
            part.merge(N.limb([(0.0, -0.01, rr * 1.8), (0.0, -0.01, rr * 2.8)], [0.006, 0.003], "paint_red", 3))
        if i == n - 1:
            part.merge(cylinder(rr * 0.9, 0.003, seg, skin, 8, "z", (0.0, 0.0, -seg * 1.5)))
        name = "body" if i == 0 else f"seg_{i}"
        off = (0.0, r, length / 2) if i == 0 else (0.0, 0.0, -seg)
        m.add(name, part, offset=off, parent=prev)
        if i:
            H.joint(m, name, "y", -0.32, 0.32)
        prev = name


def critter(variant="snake", seed=0):
    """Small jungle creatures, facing +z on y = 0, their moving parts on
    joints: snakes slither, frogs hop, wings flap, the turtle walks."""
    rng = _rng("critter", variant, seed)
    k = rng.uniform(0.9, 1.1)
    m = _model(f"jungle_{variant}_{seed}", "creature")
    with uv_density(0.4):
        if variant in ("snake", "banded_snake"):
            big = variant == "snake"
            _snake(m, rng, (2.4 if big else 1.0) * k, (0.06 if big else 0.025) * k,
                   "snake_green" if big else "snake_banded")
            m.meta["venomous"] = not big
        elif variant in ("tree_frog", "poison_frog"):
            s = (0.07 if variant == "tree_frog" else 0.04) * k
            skin = "frog_green" if variant == "tree_frog" else "frog_poison"
            b = Mesh()
            b.merge(sphere(s, skin, 3, 8, (0.0, s * 0.9, 0.0), (1.0, 0.7, 1.3)))
            for sx in (-1, 1):
                b.merge(sphere(s * 0.35, "paint_red" if variant == "tree_frog" else "paint_black", 3, 6,
                               (sx * s * 0.6, s * 1.35, s * 0.8)))
                b.merge(sphere(s * 0.35, skin, 2, 5, (sx * s * 0.8, s * 0.3, s * 0.7), (0.6, 1.4, 0.6)))   # front legs
            m.add("body", b)
            for sx, side in ((-1, "l"), (1, "r")):
                leg = Mesh()
                leg.merge(sphere(s * 0.5, skin, 2, 5, (sx * s * 0.4, 0.0, -s * 0.2), (0.7, 0.5, 1.6)))
                leg.merge(sphere(s * 0.3, skin, 2, 5, (sx * s * 0.6, -s * 0.35, s * 0.3), (0.9, 0.3, 1.0)))
                m.add(f"leg_{side}", leg, offset=(sx * s * 0.6, s * 0.5, -s * 0.8), parent="body")
                H.joint(m, f"leg_{side}", "x", -0.6, 0.2)
            m.meta["venomous"] = variant == "poison_frog"
        elif variant in ("butterfly", "dragonfly"):
            fly = variant == "dragonfly"
            b = Mesh()
            L = (0.09 if fly else 0.04) * k
            b.merge(cylinder(L * 0.08, L * 0.05, L * (1.8 if fly else 1.0), "snake_green" if fly else "paint_black", 6,
                             "z", (0.0, 0.0, -L * (0.7 if fly else 0.2))))
            b.merge(sphere(L * 0.14, "paint_black" if not fly else "fish_eye", 3, 6, (0.0, 0.0, L * 0.35)))
            m.add("body", b, offset=(0.0, 0.8, 0.0))
            for sx, side in ((-1, "l"), (1, "r")):
                w = Mesh()
                if fly:
                    for dz in (0.02, -0.05):
                        pts = [(0.0, 0.0, dz + 0.01), (sx * L * 1.2, 0.0, dz + 0.005), (sx * L * 1.25, 0.0, dz - 0.02),
                               (0.0, 0.0, dz - 0.01)]
                        fin(w, pts, "dragonfly_wing")
                else:
                    fin(w, [(0.0, 0.0, L * 0.2), (sx * L * 1.1, 0.0, L * 0.9), (sx * L * 1.3, 0.0, 0.0),
                            (0.0, 0.0, -L * 0.1)], "butterfly_wing")
                    fin(w, [(0.0, 0.0, -L * 0.1), (sx * L * 0.9, 0.0, -L * 0.3), (sx * L * 0.5, 0.0, -L * 0.9)],
                        "butterfly_wing")
                m.add(f"wing_{side}", w, offset=(sx * 0.003, 0.0, 0.0), parent="body")
                H.joint(m, f"wing_{side}", "z", -0.9 if side == "l" else -0.2, 0.2 if side == "l" else 0.9)
            m.meta["flies"] = True
        elif variant == "river_turtle":
            b = Mesh()
            b.merge(sphere(0.3 * k, "turtle_shell", 3, 10, (0.0, 0.08, 0.0), (0.85, 0.5, 1.0), hemisphere=True))
            b.merge(sphere(0.27 * k, "turtle_skin", 2, 10, (0.0, 0.09, 0.0), (0.82, 0.12, 0.95)))
            b.merge(sphere(0.07 * k, "turtle_skin", 3, 8, (0.0, 0.12, 0.34 * k), (0.9, 0.8, 1.3)))
            for sx in (-1, 1):
                b.merge(sphere(0.012, "fish_eye", 2, 5, (sx * 0.04 * k, 0.15, 0.4 * k)))
            m.add("body", b)
            for name, x, z in (("fore_l", -1, 0.17), ("fore_r", 1, 0.17), ("hind_l", -1, -0.17), ("hind_r", 1, -0.17)):
                f = Mesh()
                f.merge(sphere(0.045, "turtle_skin", 2, 6, (x * 0.04, -0.03, 0.0), (1.0, 0.6, 1.4)))
                m.add(name, f, offset=(x * 0.2 * k, 0.07, z * k), parent="body")
                H.joint(m, name, "x", -0.45, 0.45)
        else:
            raise ValueError(variant)
    meta_size(m)
    m.meta["animal"] = variant
    return m


def critter_clips(variant, seed=0):
    name = {"snake": "slither", "banded_snake": "slither", "tree_frog": "hop", "poison_frog": "hop",
            "butterfly": "flap", "dragonfly": "flap", "river_turtle": "walk"}[variant]
    fps = {"flap": 16, "hop": 8}.get(name, 8)
    return asm.joint_clips(lambda: critter(variant, seed), 8, fps, name)


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["jungle_floor", "leaf_litter", "laterite", "moss", "river_mud", "temple_paving", "shallows"]


def ground(variant="jungle_floor", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"jungle_floor": "jungle_floor", "leaf_litter": "leaf_litter", "laterite": "laterite", "moss": "moss",
           "river_mud": "river_mud", "temple_paving": "temple_stone", "shallows": "swamp_water"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant in ("shallows", "temple_paving") else 2.0)
        if variant in ("jungle_floor", "leaf_litter"):
            for _ in range(rng.randrange(4, 9)):                         # seedlings
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 4, 0.25, 0.1, "jungle_leaf", 0.04, 0.6, c=c), translate(0.0, 0.05, 0.0))
        elif variant == "temple_paving":
            for _ in range(rng.randrange(3, 7)):                         # weeds in the cracks
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 5, 0.2, 0.15, "fern", 0.02, 0.5, c=c), translate(0.0, 0.05, 0.0))
    return H.one(f"jungle_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0],
                 water=variant == "shallows")


PATCHES = ["rainforest", "clearing", "river", "temple", "bamboo_grove"]


def _kit(aid, variant, seed=0, **params):
    """A kit model built through the registry, so a patch keeps its asset names."""
    return registry.build(aid, variant, seed=seed, **params)


def _mixed(a, b, seed):
    return lambda i, j, x, z: ("jungle/ground", b if scatter.noise(x, z, 18.0, seed) > 0.55 else a)


def patch(variant="rainforest", seed=0, size=32.0, density=1.0):
    """A square of jungle, size metres a side (8 m steps). rainforest: giant
    trees over a thick understorey; clearing: an explorer's camp; river: a
    shallow river across the middle with a rope bridge over it; temple: a
    stepped shrine among fallen ruins; bamboo_grove: dense bamboo."""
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

    under = [L("jungle/plant", {"monstera": 2, "elephant_ear": 2, "heliconia": 1, "fern": 3, "bromeliad": 1,
                                "ground_cover": 2, "pitcher_plant": 0.4, "orchid": 0.4}, 1.8, 0.85 * dens, 0.4, 0.5, 4),
             L("jungle/tree", {"banana": 2, "tree_fern": 3, "cycad": 1, "jungle_palm": 1}, 3.5, 0.6 * dens, 0.4, 0.6, 4)]
    big = L("jungle/tree", {"kapok": 1, "strangler_fig": 1, "canopy": 3}, 8.0, 0.85 * dens, 0.3, 1.8, 5, inset=2.0)
    tiles = _mixed("jungle_floor", "leaf_litter", seed)
    if variant == "rainforest":
        layers = [big] + under + [L("jungle/critter", {"butterfly": 1, "tree_frog": 1, "snake": 0.3}, 8.0, 0.2 * dens,
                                    0.0, 0.2, 2)]
        if size >= 24:
            put(_kit("jungle/ruin", "stele", seed), rng.uniform(-half / 3, half / 3), rng.uniform(-half / 3, half / 3),
                rng.uniform(0, TAU), 2.0)
    elif variant == "clearing":
        for v, (x, z), t in (("tent", (-2.5, -1.0), 0.3), ("campfire", (1.0, 0.5), 0.0), ("hammock", (3.0, -2.5), 1.2),
                             ("supply_cache", (-2.0, 3.0), 2.0), ("log_drum", (2.5, 2.8), 0.5)):
            put(_kit("jungle/camp", v, seed), x, z, t)
        keep.append((0.0, 0.0, 6.5))
        if size >= 32:
            put(_kit("jungle/camp", "lookout", seed), -half + 6.0, half - 6.0, 0.8, 3.0)
        layers = [big] + under
        tiles = lambda i, j, x, z: ("jungle/ground", "laterite" if math.hypot(x, z) < 6 else  # noqa: E731
                                    ("leaf_litter" if scatter.noise(x, z, 18.0, seed) > 0.55 else "jungle_floor"))
    elif variant == "river":
        w = scatter.TILE
        tiles = lambda i, j, x, z: ("jungle/ground", "shallows" if abs(x) < w / 2 + 0.1 else  # noqa: E731
                                    ("river_mud" if abs(x) < w * 1.5 + 0.1 else "jungle_floor"))
        paths.append(([(0.0, -half), (0.0, half)], w + 3.0))
        put(_kit("jungle/camp", "rope_bridge", seed, length=w + 4.0), -(w + 4.0) / 2, rng.uniform(-half / 3, half / 3))
        put(_kit("jungle/camp", "dugout", seed), w / 2 + 1.6, rng.uniform(-half / 2, half / 2), rng.uniform(-0.3, 0.3))
        for j in range(int(size // 6)):                                  # lilies and turtles in the water
            z = -half + 3.0 + j * 6.0 + rng.uniform(-1.0, 1.0)
            put(_kit("jungle/plant", "giant_lily", seed + j), rng.uniform(-w / 2 + 1.2, w / 2 - 1.2), z, rng.uniform(0, TAU))
        put(_kit("jungle/critter", "river_turtle", seed), w / 2 + 0.6, rng.uniform(-half / 2, half / 2), -1.2)
        layers = [big] + under
    elif variant == "temple":
        put(_kit("jungle/ruin", "stepped_shrine", seed), 0.0, -2.0, 0.0, 9.5)
        paths.append(([(0.0, 5.0), (0.0, half)], 4.0))
        spots = [(-9.0, 7.0), (9.0, 7.5), (-10.0, -8.0), (10.0, -7.0), (-5.0, 10.0), (5.5, 10.5)]
        kinds = ["stele", "pillar", "fallen_pillar", "carved_head", "idol", "pillar"]
        for k, ((x, z), v) in enumerate(zip(spots, kinds)):
            if max(abs(x), abs(z)) < half - 1.5:
                put(_kit("jungle/ruin", v, seed + k), x, z, rng.uniform(-0.4, 0.4) + (math.pi if z < 0 else 0.0), 2.5)
        if size >= 32:
            put(_kit("jungle/ruin", "wall", seed, length=8.0), -half + 2.0, -half + 3.0, 0.0, 0.0)
            put(_kit("jungle/ruin", "archway", seed), 0.0, half - 3.0, 0.0, 3.0)
        tiles = lambda i, j, x, z: ("jungle/ground", "temple_paving" if max(abs(x), abs(z)) < 10.0 else  # noqa: E731
                                    ("moss" if scatter.noise(x, z, 18.0, seed) > 0.5 else "jungle_floor"))
        layers = [big, under[0]]
    elif variant == "bamboo_grove":
        layers = [L("jungle/tree", {"bamboo": 1}, 2.8, 0.95 * dens, 0.5, 1.2, 5),
                  L("jungle/plant", {"fern": 2, "ground_cover": 2}, 2.5, 0.4 * dens, 0.3, 0.5, 3)]
        if size >= 24:
            put(_kit("jungle/ruin", "altar", seed), 0.0, 0.0, rng.uniform(0, TAU), 3.0)
        tiles = _mixed("leaf_litter", "moss", seed)
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"jungle_patch_{variant}_{seed}", LAYOUT, extra)


register("jungle", "tree", tree, TREES, ("jungle", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="kapok, strangler fig, canopy tree, banana, tree fern, bamboo, jungle palm, cycad",
         params={"height": Param(0.0, 0.0, 30.0, "height in metres (0: from the seed)")})
register("jungle", "plant", plant, PLANTS, ("jungle", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="monstera, elephant ear, heliconia, bromeliad, orchid, pitcher plant, carrion flower, fern, ground "
             "cover and giant water lilies")
register("jungle", "ruin", ruin, RUINS, ("jungle", "ruin", "building"), LAYOUT,
         doc="a stepped shrine, a carved head, a stele, an idol, an archway, walls, stairs, an altar and pillars",
         params={"length": Param(0.0, 0.0, 40.0, "wall length in metres (0: 6 m)")})
register("jungle", "camp", camp, CAMP, ("jungle", "prop"), LAYOUT, clips=camp_clips,
         doc="tent, hammock, rope bridge, dugout canoe, stilt hut, campfire, supply cache, log drum, lookout",
         params={"length": Param(0.0, 0.0, 40.0, "rope bridge span in metres (0: 10 m)")})
register("jungle", "animal", animal, list(ANIMALS), ("jungle", "animal", "creature"), "folk", clips=animal_clips,
         doc="jaguar, tapir, capybara, monkey, anteater, parrot and toucan on beast rigs")
register("jungle", "critter", critter, CRITTERS, ("jungle", "animal", "creature"), LAYOUT, clips=critter_clips,
         doc="snakes, frogs, a butterfly, a dragonfly and a river turtle")
register("jungle", "ground", ground, GROUNDS, ("jungle", "tile"), LAYOUT)
register("jungle", "patch", patch, PATCHES, ("jungle", "scatter"), LAYOUT,
         doc="rainforest, a camp clearing, a river, temple ruins and a bamboo grove on 8 m ground tiles",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer plants than usual")})
