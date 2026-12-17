"""Desert kit: cacti, desert plants and trees, sandstone and red-rock
formations, sand dunes, ancient ruins, nomad camp props, oases, ground
tiles and scattered desert patches (atlas layout "wilds", shared with the
forest kit).

Models stand on y = 0 centred on the origin; meta has height and footprint
(radius). Palms, acacias, mesquite, yuccas and Joshua trees put their
crowns on a "crown" part that rocks in the "sway" clip; the tumbleweed
rolls in "roll" and the campfire flickers in "burn". Ruined walls run along
+x from x = 0 with end_a / end_b sockets. Ground tiles are 8 x 8 m, top
surface at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, flat_poly, prism, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..props import displace
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .kitbash import strut

LAYOUT = N.LAYOUT
TAU = N.TAU


def _rng(*key):
    return N.rng_for("desert", *key)


def _meta(m, mesh_):
    lo, hi = mesh_.bounds()
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    return m


def _one(name, mesh_, kind, collide=True, **meta):
    m = _meta(N.one(name, mesh_, kind, **meta), mesh_)
    if collide:
        lo, hi = mesh_.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.8, 0.0, lo[2] * 0.8), (hi[0] * 0.8, hi[1], hi[2] * 0.8))
    return m


def _flowers(rng, m, tops, size=0.08, chance=0.5):
    for t in tops:
        if rng.random() < chance:
            for k in range(3):
                a = TAU * k / 3 + rng.uniform(0, 1)
                m.merge(sphere(size, "bloom", 2, 5, (t[0] + math.cos(a) * size, t[1], t[2] + math.sin(a) * size),
                               (1.0, 0.6, 1.0)))


CACTI = ["saguaro", "barrel", "prickly_pear", "cholla", "organ_pipe"]


def cactus(variant="saguaro", seed=0):
    """Cacti; odd seeds are mostly in flower."""
    rng = _rng("cactus", variant, seed)
    m = Mesh()
    tops = []
    with uv_density(1.0):
        if variant == "saguaro":
            h = rng.uniform(5.0, 8.0)
            r = 0.32
            m.merge(N.limb([(0.0, -0.03, 0.0), (0.0, h * 0.5, 0.0), (0.0, h, 0.0)], [r, r, r * 0.9], "cactus", 10))
            m.merge(sphere(r * 0.9, "cactus", 3, 10, (0.0, h, 0.0), hemisphere=True))
            tops.append((0.0, h + r * 0.85, 0.0))
            a = rng.uniform(0, TAU)
            for k in range(rng.randrange(1, 4)):
                a += math.pi * rng.uniform(0.6, 1.4) if k else 0.0
                y0 = h * rng.uniform(0.35, 0.6)
                out, up = rng.uniform(0.7, 1.1), rng.uniform(1.2, 2.4)
                c, s = math.cos(a), math.sin(a)
                ar = r * 0.7
                path = [(0.0, y0, 0.0), (c * out * 0.6, y0 + 0.05, s * out * 0.6), (c * out, y0 + 0.4, s * out),
                        (c * out, y0 + up, s * out)]
                m.merge(N.limb(path, [ar, ar, ar, ar * 0.95], "cactus", 8))
                m.merge(sphere(ar * 0.95, "cactus", 3, 8, path[-1], hemisphere=True))
                tops.append((path[-1][0], path[-1][1] + ar * 0.9, path[-1][2]))
        elif variant == "barrel":
            for k in range(rng.randrange(1, 4)):
                a, d = rng.uniform(0, TAU), 0.0 if k == 0 else rng.uniform(0.5, 0.8)
                r = rng.uniform(0.28, 0.45) * (1.0 if k == 0 else 0.7)
                c = (math.cos(a) * d, 0.0, math.sin(a) * d)
                m.merge(S.lathe([(r * 0.8, -0.03), (r, r * 0.6), (r * 0.95, r * 1.4), (r * 0.6, r * 1.9), (0.0, r * 2.0)],
                                12, "cactus", center=c))
                tops.append((c[0], r * 2.0, c[2]))
        elif variant == "prickly_pear":
            def pad(base, a, tilt, size, depth):
                d = (math.sin(tilt) * math.cos(a), math.cos(tilt), math.sin(tilt) * math.sin(a))
                c = tuple(base[i] + d[i] * size * 0.9 for i in range(3))
                piece = sphere(size, "cactus", 3, 8, (0.0, 0.0, 0.0), (0.75, 1.0, 0.22))
                m.merge(piece.transformed(translate(*c), rot_y(-a), rot_z(-tilt)))
                top = tuple(c[i] + d[i] * size * 0.9 for i in range(3))
                if depth == 0:
                    tops.append(top)
                    return
                for _ in range(rng.randrange(1, 3)):
                    pad(top, a + rng.uniform(-0.6, 0.6), rng.uniform(-0.7, 0.7), size * 0.85, depth - 1)
            for k in range(rng.randrange(2, 4)):
                pad((rng.uniform(-0.3, 0.3), 0.0, rng.uniform(-0.3, 0.3)), rng.uniform(0, TAU), rng.uniform(-0.4, 0.4),
                    0.32, 2)
        elif variant == "cholla":
            h = rng.uniform(1.0, 1.6)
            m.merge(N.limb([(0.0, -0.03, 0.0), (0.0, h * 0.5, 0.0)], [0.1, 0.09], "twigs", 6))

            def branch(p, a, depth):
                L = rng.uniform(0.25, 0.4)
                q = (p[0] + math.cos(a) * L * 0.6, p[1] + L, p[2] + math.sin(a) * L * 0.6)
                m.merge(N.limb([p, q], [0.07, 0.06], "sage", 6))
                if depth == 0:
                    m.merge(sphere(0.065, "sage", 2, 6, q))
                    tops.append((q[0], q[1] + 0.05, q[2]))
                    return
                for _ in range(2):
                    branch(q, a + rng.uniform(-1.2, 1.2), depth - 1)
            for k in range(3):
                branch((0.0, h * 0.5, 0.0), TAU * k / 3 + rng.uniform(-0.3, 0.3), 2)
        elif variant == "organ_pipe":
            for k in range(rng.randrange(6, 11)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.5)
                h = rng.uniform(2.0, 4.0)
                lean = rng.uniform(0.0, 0.5)
                top = (math.cos(a) * (d + lean), h, math.sin(a) * (d + lean))
                path = [(math.cos(a) * d * 0.4, -0.03, math.sin(a) * d * 0.4),
                        (math.cos(a) * (d + lean * 0.9), h * 0.25, math.sin(a) * (d + lean * 0.9)),
                        (top[0], h * 0.6, top[2]), top]
                m.merge(N.limb(path, [0.16, 0.16, 0.15, 0.14], "cactus", 8))
                m.merge(sphere(0.14, "cactus", 2, 8, top, hemisphere=True))
                tops.append((top[0], top[1] + 0.12, top[2]))
        else:
            raise ValueError(variant)
        _flowers(rng, m, tops, 0.09 if variant != "cholla" else 0.05, 0.6 if seed % 2 else 0.15)
    if variant == "organ_pipe":
        m = N.seat(m, 0.04)
    return _one(f"desert_{variant}_{seed}", m, "cactus")


PLANTS = ["agave", "yucca", "joshua", "sagebrush", "tumbleweed", "dry_grass", "ocotillo", "wildflowers"]


def _rosette(rng, m, c, n, length, width, mat, spread=1.2):
    """Stiff blade leaves radiating up and out from c."""
    for k in range(n):
        a = TAU * k / n * 2.4
        lean = spread * (0.25 + 0.75 * (k % 5) / 4)
        m.merge(N.blade(c, length * rng.uniform(0.75, 1.05), width, min(lean, 1.5), a, mat))


def plant(variant="agave", seed=0):
    """Desert plants. tumbleweed: the ball is a part ("ball") that rolls in the "roll" clip."""
    rng = _rng("plant", variant, seed)
    m = N.model(f"desert_{variant}_{seed}", "plant")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "agave":
            size = rng.uniform(0.7, 1.1)
            _rosette(rng, b, (0.0, 0.0, 0.0), 18, size, 0.11 * size, "agave", 1.4)
            if seed % 3 == 0:                                          # a tall flower stalk
                h = rng.uniform(3.0, 4.5)
                b.merge(N.limb([(0.0, 0.0, 0.0), (0.0, h, 0.0)], [0.06, 0.03], "twigs", 5))
                for k in range(4):
                    y = h * (0.6 + 0.1 * k)
                    a = k * 2.1
                    tip = (math.cos(a) * 0.35, y + 0.15, math.sin(a) * 0.35)
                    b.merge(N.limb([(0.0, y, 0.0), tip], [0.02, 0.015], "twigs", 4))
                    b.merge(sphere(0.12, "leaves_gold", 2, 6, tip, (1.0, 0.6, 1.0)))
        elif variant in ("yucca", "joshua"):
            if variant == "yucca":
                h = rng.uniform(0.8, 1.6)
                b.merge(N.limb([(0.0, -0.03, 0.0), (0.0, h, 0.0)], [0.12, 0.1], "palm_trunk", 6))
                _rosette(rng, crown, (0.0, h, 0.0), 22, 0.8, 0.04, "agave", 2.6)
            else:
                h = rng.uniform(2.0, 3.0)
                b.merge(N.limb([(0.0, -0.03, 0.0), (0.0, h, 0.0)], [0.22, 0.16], "palm_trunk", 7))
                for k in range(rng.randrange(3, 6)):
                    a = TAU * k / 4 + rng.uniform(-0.4, 0.4)
                    out, up = rng.uniform(0.6, 1.4), rng.uniform(0.6, 1.4)
                    mid = (math.cos(a) * out * 0.7, h + up * 0.3, math.sin(a) * out * 0.7)
                    tip = (math.cos(a) * out, h + up, math.sin(a) * out)
                    b.merge(N.limb([(0.0, h - 0.2, 0.0), mid, tip], [0.13, 0.11, 0.09], "palm_trunk", 6))
                    _rosette(rng, crown, tip, 18, 0.65, 0.04, "sage", 2.6)
            N.sway(m, crown, (0.0, h, 0.0), 0.04)
        elif variant == "sagebrush":
            clump = Mesh()
            for _ in range(rng.randrange(7, 11)):                     # small grey tufts on woody stems
                r = rng.uniform(0.22, 0.38)
                c = (rng.uniform(-0.55, 0.55), rng.uniform(0.35, 0.75), rng.uniform(-0.55, 0.55))
                clump.merge(N.blob(c, r, "sage", rng, (1.0, 0.7, 1.0), 0.35, 3, 6))
                clump.merge(N.limb([(c[0] * 0.3, 0.0, c[2] * 0.3), c], [0.03, 0.02], "twigs", 4))
            b.merge(N.seat(clump, 0.03))
        elif variant == "tumbleweed":
            r = rng.uniform(0.35, 0.55)
            ball = Mesh()
            for k in range(36):                                        # a loose ball of curling twigs
                a, e = rng.uniform(0, TAU), rng.uniform(-1.3, 1.3)
                turn = rng.uniform(0.8, 1.6) * rng.choice((-1, 1))
                pts = []
                for j in range(4):
                    t = a + turn * j / 3
                    rr = r * rng.uniform(0.75, 1.05)
                    ee = e + 0.4 * j / 3
                    pts.append((math.cos(t) * math.cos(ee) * rr, math.sin(ee) * rr, math.sin(t) * math.cos(ee) * rr))
                ball.merge(N.limb(pts, [0.02, 0.018, 0.014, 0.008], "twigs", 3))
            ball.merge(sphere(r * 0.45, "twigs", 3, 6, (0.0, 0.0, 0.0)))
            m.add("ball", ball, offset=(0.0, r, 0.0), parent="body")
            H.joint(m, "ball", "z", -TAU, 0.0, spin=-TAU)
        elif variant == "dry_grass":
            for _ in range(rng.randrange(2, 4)):
                b.merge(N.tuft(rng, 18, rng.uniform(0.4, 0.7), 0.3, "dry_grass", 0.025, 0.5,
                               c=(rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4))))
        elif variant == "ocotillo":
            for k in range(rng.randrange(9, 14)):
                a = rng.uniform(0, TAU)
                lean = rng.uniform(0.1, 0.45)
                h = rng.uniform(2.5, 4.0)
                tip = (math.cos(a) * math.sin(lean) * h, math.cos(lean) * h, math.sin(a) * math.sin(lean) * h)
                path = N.bent((0.0, 0.0, 0.0), tip, (math.cos(a) * 0.15, math.sin(a) * 0.15), 3)
                b.merge(N.limb(path, [0.05, 0.04, 0.03, 0.015], "twigs", 4))
                if seed % 2 == 0:
                    b.merge(cylinder(0.04, 0.01, 0.3, "bloom", 4, "y", (tip[0], tip[1] + 0.1, tip[2])))
        elif variant == "wildflowers":
            b.merge(N.tuft(rng, 12, 0.3, 0.5, "sage", 0.02))
            for _ in range(rng.randrange(10, 16)):
                a, r = rng.uniform(0, TAU), rng.uniform(0, 0.6)
                x, z, h = math.cos(a) * r, math.sin(a) * r, rng.uniform(0.15, 0.4)
                b.merge(N.limb([(x, 0.0, z), (x, h, z)], [0.012, 0.01], "sage", 3, caps=False))
                b.merge(sphere(0.06, rng.pick(["bloom", "leaves_gold", "blossom"]), 2, 5, (x, h, z), (1.0, 0.5, 1.0)))
        else:
            raise ValueError(variant)
    return _meta(m, m.world_mesh())


def plant_clips(variant, seed):
    build = lambda: plant(variant, seed)  # noqa: E731
    if variant == "tumbleweed":
        return asm.joint_clips(build, 8, 8, "roll")
    if variant in ("yucca", "joshua"):
        return asm.joint_clips(build, 8, 4, "sway")
    return H.idle(build)


TREES = ["date_palm", "fan_palm", "acacia", "mesquite", "dead"]


def tree(variant="date_palm", seed=0, height=0.0):
    """Desert trees. height 0 picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = N.model(f"desert_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    base_h = {"date_palm": 9.0, "fan_palm": 11.0, "acacia": 6.0, "mesquite": 4.5, "dead": 5.0}[variant]
    h = height or base_h * rng.uniform(0.85, 1.15)
    trunk_r = 0.25
    reach = 2.0
    with uv_density(1.0):
        if variant in ("date_palm", "fan_palm"):
            lean = rng.uniform(0.05, 0.25) if variant == "date_palm" else rng.uniform(0.0, 0.06)
            a = rng.uniform(0, TAU)
            top = (math.cos(a) * lean * h, h, math.sin(a) * lean * h)
            path = N.bent((0.0, -0.03, 0.0), top, (-math.cos(a) * lean * h * 0.3, -math.sin(a) * lean * h * 0.3), 5)
            trunk_r = 0.3 if variant == "date_palm" else 0.25
            b.merge(N.limb(path, [trunk_r * 1.3, trunk_r, trunk_r * 0.95, trunk_r * 0.9, trunk_r * 0.88, trunk_r * 0.85],
                           "palm_trunk", 7))
            b.merge(sphere(trunk_r * 1.1, "palm_trunk", 3, 7, top))
            if variant == "date_palm":
                reach = h * 0.45
                for k in range(rng.randrange(12, 16)):                 # long feathered fronds arching out
                    ha = TAU * k / 13 + rng.uniform(-0.15, 0.15)
                    tier = k % 3
                    path = N.arc(top, ha, reach * rng.uniform(0.8, 1.05), 0.8 - tier * 0.5, reach * (0.55 + tier * 0.2), 6)
                    N.strip(path, [0.1, 0.9, 1.0, 0.85, 0.6, 0.3, 0.0], "palm", m=crown)
                for k in range(4):                                     # hanging bunches of dates
                    ha = TAU * k / 4 + 0.4
                    c = (top[0] + math.cos(ha) * 0.45, top[1] - 0.6, top[2] + math.sin(ha) * 0.45)
                    crown.merge(N.blob(c, 0.28, "leaves_gold", rng, (0.8, 1.3, 0.8), 0.2, 3, 6))
            else:
                reach = 3.0
                for k in range(16):                                    # a skirt of dead fronds
                    ha = TAU * k / 16
                    N.strip([(top[0] + math.cos(ha) * 0.3, top[1] - 0.2, top[2] + math.sin(ha) * 0.3),
                              (top[0] + math.cos(ha) * 0.45, top[1] - 2.2, top[2] + math.sin(ha) * 0.45)],
                             [0.5, 0.3], "dry_grass", m=crown)
                for k in range(rng.randrange(10, 14)):                 # round fans on stalks
                    ha = TAU * k / 12 + rng.uniform(-0.2, 0.2)
                    up = rng.uniform(-0.2, 0.9)
                    stalk_end = (top[0] + math.cos(ha) * 1.4, top[1] + 0.6 + up * 0.8, top[2] + math.sin(ha) * 1.4)
                    crown.merge(N.limb([top, stalk_end], [0.04, 0.03], "palm_trunk", 4))
                    for j in range(7):
                        fa = ha + (j - 3) * 0.22
                        tip = (stalk_end[0] + math.cos(fa) * 1.6, stalk_end[1] + up * 0.6 - 0.3,
                               stalk_end[2] + math.sin(fa) * 1.6)
                        N.strip([stalk_end, tip], [0.05, 0.4], "palm", m=crown)
            N.sway(m, crown, top, 0.03)
        elif variant in ("acacia", "mesquite"):
            acacia = variant == "acacia"
            trunk_r = 0.28 if acacia else 0.2
            split = h * (0.45 if acacia else 0.3)
            b.merge(N.trunk(split, trunk_r, trunk_r * 0.8, rng, "bark_dark", 0.15, 3, 6, flare=0.2)[0])
            reach = h * (0.6 if acacia else 0.5)
            tips = []
            for k in range(rng.randrange(3, 5)):
                a = TAU * k / 4 + rng.uniform(-0.4, 0.4)
                out = reach * rng.uniform(0.55, 0.85)
                tip = (math.cos(a) * out, h * (0.85 if acacia else 0.7) * rng.uniform(0.9, 1.05), math.sin(a) * out)
                mid = (tip[0] * 0.4, split + (tip[1] - split) * 0.6, tip[2] * 0.4)
                b.merge(N.limb([(0.0, split - 0.2, 0.0), mid, tip], [trunk_r * 0.7, trunk_r * 0.5, trunk_r * 0.25],
                               "bark_dark", 5))
                tips.append(tip)
            leaf = "leaves_dark" if acacia else "leaves_light"
            for t in tips:
                if acacia:                                             # a flat parasol of foliage
                    crown.merge(N.blob((t[0], t[1] + 0.3, t[2]), reach * 0.5, leaf, rng, (1.3, 0.25, 1.3), 0.12, 3, 8))
                else:
                    for _ in range(2):
                        c = (t[0] + rng.uniform(-0.4, 0.4), t[1] + rng.uniform(0.0, 0.4), t[2] + rng.uniform(-0.4, 0.4))
                        crown.merge(N.blob(c, reach * 0.3, leaf, rng, (1.0, 0.6, 1.0), 0.3, 3, 6))
            N.sway(m, crown, (0.0, split, 0.0), 0.03)
        elif variant == "dead":
            trunk_r = 0.22
            tm, top = N.trunk(h, trunk_r, trunk_r * 0.35, rng, "weathered", 0.2, 4, 6, flare=0.3)
            b.merge(tm)
            reach = h * 0.35
            for k in range(rng.randrange(3, 6)):
                a = rng.uniform(0, TAU)
                y0 = h * rng.uniform(0.3, 0.8)
                tip = (math.cos(a) * reach * rng.uniform(0.5, 1.0), y0 + rng.uniform(0.5, 1.5), math.sin(a) * reach)
                b.merge(N.limb([(0.0, y0, 0.0), tip], [trunk_r * 0.4, 0.02], "weathered", 4))
        else:
            raise ValueError(variant)
    asm.box_collider(m, "body", (-trunk_r, 0.0, -trunk_r), (trunk_r, h * 0.5, trunk_r))
    m.meta.update(height=round(m.world_mesh().bounds()[1][1], 2), footprint=round(reach, 2),
                  trunk_radius=round(trunk_r, 3))
    return m


def tree_clips(variant, seed):
    build = lambda: tree(variant, seed)  # noqa: E731
    if variant == "dead":
        return H.idle(build)
    return asm.joint_clips(build, 8, 4, "sway")


ROCKS = ["boulder", "red_boulder", "hoodoo", "arch", "butte", "rock_pile", "slab"]


def _wobbly(rng, rx, rz, sides=12, wobble=0.15):
    return N.oval(rx, rz, sides, rng, wobble)


def rock(variant="boulder", seed=0):
    """Sandstone and red-rock formations, from boulders up to a 20 m butte."""
    rng = _rng("rock", variant, seed)
    m = Mesh()
    with uv_density(2.0):
        if variant in ("boulder", "red_boulder"):
            size = rng.uniform(0.9, 1.8)
            m.merge(N.rock(rng, size, "sandstone" if variant == "boulder" else "red_rock", 0.65))
        elif variant == "hoodoo":
            y = 0.0
            w = rng.uniform(1.0, 1.4)
            for k in range(rng.randrange(3, 5)):                      # eroded drums narrowing upwards
                hgt = rng.uniform(1.0, 1.6)
                r = w * (1 - 0.18 * k) * rng.uniform(0.85, 1.05)
                drum = S.lathe([(r * 0.8, 0.0), (r, hgt * 0.35), (r * 0.7, hgt * 0.85), (r * 0.75, hgt)], 8, "red_rock")
                m.merge(displace(drum, rng, r * 0.08), translate(0.0, y - (0.03 if k == 0 else 0.0), 0.0))
                y += hgt
            cap = rng.uniform(0.9, 1.3) * w
            m.merge(N.blob((0.0, y + 0.3, 0.0), cap, "sandstone", rng, (1.0, 0.35, 1.0), 0.12))
            m = N.seat(m, 0.04)
        elif variant == "arch":
            span, height, t = rng.uniform(6.0, 9.0), rng.uniform(5.0, 7.0), rng.uniform(1.2, 1.6)
            for sx in (-1, 1):
                leg = box(t * 1.6, height * 0.7, t * 1.4, "red_rock", center=(sx * span / 2, height * 0.35 - 0.03, 0.0),
                          top=(0.75, 0.85))
                m.merge(displace(leg, rng, 0.2))
            pts, radii = [], []
            for k in range(9):
                a = math.pi * k / 8
                pts.append((-math.cos(a) * span / 2, height * 0.55 + math.sin(a) * height * 0.45, 0.0))
                radii.append(t * (0.75 + 0.35 * abs(math.cos(a))))
            m.merge(displace(N.limb(pts, radii, "red_rock", 7), rng, 0.15))
            m = N.seat(m, 0.04)
        elif variant == "butte":
            y = -0.03
            rx, rz = rng.uniform(8.0, 11.0), rng.uniform(6.0, 9.0)
            for k in range(rng.randrange(2, 4)):                      # tiers of strata
                hgt = rng.uniform(3.0, 5.0)
                prism(_wobbly(rng, rx, rz, 14, 0.12), y, y + hgt, {"top": "red_sand", "side": "red_rock"}, 4.0, 4.0,
                      mesh=m)
                y += hgt
                rx, rz = rx * rng.uniform(0.6, 0.8), rz * rng.uniform(0.6, 0.8)
            for _ in range(10):                                        # talus at the foot
                a = rng.uniform(0, TAU)
                d = rng.uniform(1.0, 1.15)
                m.merge(N.rock(rng, rng.uniform(0.6, 1.4), "red_rock", 0.6, c=(math.cos(a) * 9.5 * d, math.sin(a) * 7.5 * d)))
        elif variant == "rock_pile":
            for k in range(rng.randrange(4, 8)):
                a, r = rng.uniform(0, TAU), rng.uniform(0.0, 1.4)
                m.merge(N.rock(rng, rng.uniform(0.3, 0.9), rng.pick(["sandstone", "red_rock", "rock"]), 0.7,
                               c=(math.cos(a) * r, math.sin(a) * r)))
        elif variant == "slab":
            size = rng.uniform(1.5, 2.4)
            m.merge(N.rock(rng, size, "sandstone", 0.22, 0.1, 0.03, 3, 6))
        else:
            raise ValueError(variant)
    return _one(f"desert_rock_{variant}_{seed}", m, "rock", collide=variant != "arch")


DUNES = ["mound", "ridge", "crescent"]


def dune(variant="mound", seed=0):
    """Sand dunes standing on the ground: mound (about 12 m across), ridge
    (a long crest along x, gentle on the -z windward side, steep on the
    +z lee) and crescent (a barchan with its horns pointing +z)."""
    rng = _rng("dune", variant, seed)
    H_ = rng.uniform(1.8, 3.0)
    if variant == "mound":
        w, d = rng.uniform(10.0, 14.0), rng.uniform(9.0, 12.0)

        def height(x, z):
            r = (2 * x / w) ** 2 + (2 * z / d) ** 2
            return H_ * max(0.0, 1 - r) ** 2
    elif variant == "ridge":
        w, d = rng.uniform(14.0, 18.0), 10.0
        crest = rng.uniform(0.8, 1.6)

        def height(x, z):
            along = max(0.0, 1 - (2 * x / w) ** 2)
            s = (z - crest) / (d / 2 + crest) if z < crest else (z - crest) / (d / 2 - crest)
            across = max(0.0, 1 - abs(s)) ** (1.6 if z < crest else 0.7)
            wob = 1 + 0.15 * math.sin(x * 0.7 + seed)
            return H_ * along * across * wob
    elif variant == "crescent":
        w, d = 14.0, 12.0

        def height(x, z):
            body = max(0.0, 1 - (x / 5.0) ** 2 - ((z + 1.0) / 4.0) ** 2)
            bite = max(0.0, 1 - (x / 3.6) ** 2 - ((z - 2.2) / 3.0) ** 2)
            horns = max(0.0, 1 - ((abs(x) - 4.2) / 1.4) ** 2 - ((z - 2.5) / 3.0) ** 2) * 0.35
            return H_ * max(0.0, body ** 1.5 - 1.3 * bite + horns * (1 - body))
    else:
        raise ValueError(variant)
    m = Mesh()
    with uv_density(2.0):
        N.heightfield(w, d, int(w / 0.6), int(d / 0.6), height, "dune", m)
    m = m.transformed(translate(0.0, -0.03, 0.0))
    return _one(f"desert_dune_{variant}_{seed}", m, "dune", collide=False)


RUINS = ["column", "broken_column", "wall", "gate", "obelisk", "steps", "well"]


def _shaft(h, r, mat="sandstone", sides=10):
    return S.lathe([(r * 1.05, 0.0), (r, 0.15), (r * 0.9, h - 0.15), (r * 1.0, h)], sides, mat)


def ruin(variant="column", seed=0, length=0.0):
    """Weathered sandstone ruins. wall: a run along +x from x = 0 (length 0:
    6 m) with end_a / end_b sockets and a ragged, half-fallen top."""
    rng = _rng("ruin", variant, seed)
    m = N.model(f"desert_ruin_{variant}_{seed}", "ruin")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant in ("column", "broken_column"):
            b.merge(box(1.3, 0.4, 1.3, "sandstone", center=(0.0, 0.17, 0.0)))
            if variant == "column":
                h = rng.uniform(4.5, 6.0)
                b.merge(_shaft(h, 0.45), translate(0.0, 0.37, 0.0))
                b.merge(box(1.3, 0.25, 1.3, "carved", center=(0.0, h + 0.5, 0.0), top=(1.1, 1.1)))
                b.merge(box(1.45, 0.3, 1.45, "sandstone", center=(0.0, h + 0.77, 0.0)))
            else:
                h = rng.uniform(1.2, 2.4)
                b.merge(displace(_shaft(h, 0.45), rng, 0.04), translate(0.0, 0.37, 0.0))
                for k in range(rng.randrange(2, 4)):                  # toppled drums
                    a, d = rng.uniform(0, TAU), rng.uniform(1.3, 2.4)
                    drum = cylinder(0.44, 0.44, rng.uniform(0.8, 1.2), "sandstone", 10, "x", (0.0, 0.0, 0.0))
                    b.merge(drum.transformed(translate(math.cos(a) * d, 0.4, math.sin(a) * d), rot_y(rng.uniform(0, TAU))))
        elif variant == "wall":
            L = length or 6.0
            courses, ch = 5, 0.5
            for j in range(courses):
                n = max(1, round(L / 1.0))
                off = 0.5 * (j % 2)
                xs = [0.0] + [min(L, (k + off) * L / n) for k in range(1, n + 1)] + [L]
                xs = sorted(set(xs))
                for x0, x1 in zip(xs, xs[1:]):
                    if x1 - x0 < 0.1:
                        continue
                    if j >= 2 and rng.random() < 0.2 * j:              # fallen from the top courses
                        continue
                    b.merge(box(x1 - x0 - 0.03, ch - 0.03, 0.9, "sandstone" if j != 2 else "carved",
                                center=((x0 + x1) / 2, j * ch + ch / 2, 0.0)))
            for _ in range(rng.randrange(2, 5)):                       # fallen blocks at the foot
                x = rng.uniform(0.3, L - 0.3)
                blk = box(0.9, 0.45, 0.8, "sandstone")
                b.merge(blk.transformed(translate(x, 0.22, rng.choice((-1, 1)) * rng.uniform(0.9, 1.5)),
                                        rot_y(rng.uniform(0, TAU))))
            H.run_sockets(m, L)
            m.meta["length"] = L
        elif variant == "gate":
            span, h = 3.0, 4.2
            for sx in (-1, 1):
                b.merge(box(1.0, h, 1.0, "sandstone", center=(sx * (span / 2 + 0.5), h / 2 - 0.03, 0.0)))
                b.merge(box(1.2, 0.3, 1.2, "sandstone", center=(sx * (span / 2 + 0.5), 0.12, 0.0)))
            b.merge(box(span + 2.6, 0.9, 1.2, {"front": "carved", "back": "carved", "default": "sandstone"},
                        center=(0.0, h + 0.42, 0.0)))
            b.merge(box(span + 3.0, 0.2, 1.4, "sandstone", center=(0.0, h + 0.97, 0.0)))
            m.meta["opening"] = [span, h]
        elif variant == "obelisk":
            h = rng.uniform(6.0, 9.0)
            b.merge(box(1.8, 0.6, 1.8, "sandstone", center=(0.0, 0.27, 0.0)))
            b.merge(box(1.0, h, 1.0, {"front": "carved", "back": "carved", "default": "sandstone"},
                        center=(0.0, 0.57 + h / 2, 0.0), top=(0.7, 0.7)))
            b.merge(cylinder(0.5, 0.0, 0.6, "gold", 4, "y", (0.0, 0.57 + h + 0.3, 0.0)), rot_y(math.pi / 4))
        elif variant == "steps":
            for k in range(4):
                w = 6.0 - k * 1.2
                b.merge(box(w, 0.4, w, "sandstone", center=(0.0, 0.17 + k * 0.4, 0.0)))
            b.merge(box(1.2, 1.6, 0.2, "carved", center=(0.0, 1.57 + 0.8, 0.0)))
        elif variant == "well":
            b.merge(S.lathe([(0.9, -0.03), (1.0, 0.0), (1.0, 0.8), (0.75, 0.8), (0.75, 0.1)], 12, "sandstone",
                            caps=False, follow=True))
            flat_poly(N.oval(0.75, 0.75, 12), 0.1, "water", mesh=b)
            for sx in (-1, 1):
                b.merge(N.limb([(sx * 0.95, 0.0, 0.0), (sx * 0.75, 2.2, 0.0)], [0.07, 0.06], "dark_wood", 5))
            b.merge(cylinder(0.06, 0.06, 1.9, "dark_wood", 6, "x", (0.0, 2.1, 0.0)))
            b.merge(cylinder(0.01, 0.01, 1.2, "rope", 4, "y", (0.0, 1.5, 0.0)))
            b.merge(S.lathe([(0.12, 0.0), (0.15, 0.25)], 8, "barrel"), translate(0.0, 0.7, 0.0))
        else:
            raise ValueError(variant)
    lo, hi = m.world_mesh().bounds()
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    return m


CAMP = ["tent", "campfire", "pots", "rug", "skull", "ribcage", "wreck", "signpost"]


def camp(variant="tent", seed=0):
    """Nomad camp and desert-trail props."""
    rng = _rng("camp", variant, seed)
    m = N.model(f"desert_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "tent":
            w, d = 6.0, 4.0
            cloth = rng.pick(["stripes_red", "stripes_blue", "canvas"])
            rows = [(-d / 2, 1.5), (0.0, 2.4), (d / 2, 1.8)]           # (z, height) of each row of poles
            for z, hgt in rows:
                for x in (-w / 2, 0.0, w / 2):
                    b.merge(cylinder(0.05, 0.05, hgt, "dark_wood", 5, "y", (x, hgt / 2, z)))
            for (z0, h0), (z1, h1) in zip(rows, rows[1:]):
                for x0, x1 in ((-w / 2, 0.0), (0.0, w / 2)):
                    sag = 0.15
                    pts = [(x0, h0, z0), (x1, h0, z0), (x1, h1, z1), (x0, h1, z1)]
                    mid = ((x0 + x1) / 2, (h0 + h1) / 2 - sag, (z0 + z1) / 2)
                    for i in range(4):
                        tri = [pts[i], pts[(i + 1) % 4], mid]
                        b.poly(tri, cloth, outward=(mid[0], -5.0, mid[2]))
                        b.poly(list(reversed(tri)), cloth, outward=(mid[0], 5.0, mid[2]))
            H.sheet((-w / 2, -d / 2), (w / 2, -d / 2), 0.0, 1.5, cloth, 1.0, b)       # back wall
            flat_poly([(-w / 2 + 0.3, -d / 2 + 0.3), (w / 2 - 0.3, -d / 2 + 0.3), (w / 2 - 0.3, d / 2 - 0.3),
                       (-w / 2 + 0.3, d / 2 - 0.3)], 0.02, "rug", mesh=b)
            for z, _ in rows[::2]:                                     # guy ropes
                for x in (-w / 2, w / 2):
                    sz = 1 if z > 0 else -1
                    b.merge(strut((x, 1.5, z), (x * 1.25, 0.0, z + sz * 1.0), 0.012, "rope"))
            m.meta["footprint"] = [w, d]
        elif variant == "campfire":
            flat_poly(N.oval(0.6, 0.6, 10), 0.02, "ash", mesh=b)
            for k in range(8):
                a = TAU * k / 8
                b.merge(N.rock(rng, 0.17, "sandstone", 0.7, 0.15, 0.02, 2, 6, c=(math.cos(a) * 0.72, math.sin(a) * 0.72)))
            for k in range(3):
                a = TAU * k / 3 + 0.4
                b.merge(N.limb([(math.cos(a) * 0.5, 0.05, math.sin(a) * 0.5), (0.0, 0.4, 0.0)], [0.05, 0.04],
                               "weathered", 5))
            flame = Mesh()
            N.fire(flame, 0.0, 0.2)
            m.add("flame", flame, offset=(0.0, 0.05, 0.0), parent="body")
            H.joint(m, "flame", "y", 0.0, TAU, spin=TAU)
            asm.add_socket(m, "light", (0.0, 0.6, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            for sx in (-1, 1):                                         # a spit over the fire
                b.merge(N.limb([(sx * 0.8, 0.0, 0.0), (sx * 0.7, 0.9, 0.0)], [0.03, 0.025], "weathered", 4))
            b.merge(cylinder(0.02, 0.02, 1.7, "iron", 4, "x", (0.0, 0.88, 0.0)))
        elif variant == "pots":
            for k in range(rng.randrange(3, 6)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.8) if k else 0.0
                c = (math.cos(a) * d, 0.0, math.sin(a) * d)
                s = rng.uniform(0.7, 1.2)
                if rng.random() < 0.5:                                 # an amphora
                    prof = [(0.06, 0.0), (0.2, 0.15), (0.28, 0.45), (0.2, 0.75), (0.08, 0.85), (0.1, 0.95)]
                else:                                                  # a round jar
                    prof = [(0.15, 0.0), (0.3, 0.2), (0.28, 0.45), (0.16, 0.55), (0.18, 0.6)]
                b.merge(S.lathe([(r * s, y * s) for r, y in prof], 10, "terracotta", center=c))
            if rng.random() < 0.6:                                     # one broken on its side
                shard = S.lathe([(0.15, 0.0), (0.3, 0.2), (0.28, 0.45)], 8, "terracotta", caps=False)
                b.merge(shard.transformed(translate(1.0, 0.28, 0.3), rot_z(math.pi / 2)))
        elif variant == "rug":
            w, d = 2.4, 1.6
            flat_poly([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)], 0.02, "rug", mesh=b)
            for k in range(rng.randrange(2, 4)):
                c = (rng.uniform(-0.8, 0.8), 0.12, rng.choice((-0.6, 0.6)))
                b.merge(sphere(0.3, rng.pick(["cloth_red", "cloth_blue"]), 3, 8, c, (1.0, 0.35, 0.7)))
            b.merge(S.lathe([(0.12, 0.02), (0.16, 0.12), (0.06, 0.3), (0.03, 0.4)], 8, "gold"), translate(0.3, 0.0, 0.0))
        elif variant == "skull":
            sk = Mesh()
            sk.merge(sphere(0.2, "bone", 3, 7, (0.0, 0.18, 0.0), (1.0, 0.85, 1.1)))
            sk.merge(box(0.18, 0.14, 0.42, "bone", center=(0.0, 0.12, 0.3), top=(0.8, 0.9)))
            for sx in (-1, 1):
                sk.merge(N.limb([(sx * 0.15, 0.25, -0.05), (sx * 0.45, 0.3, -0.1), (sx * 0.6, 0.5, 0.05)],
                                [0.06, 0.04, 0.01], "bone", 5))
                H.decal(sk, (sx * 0.08, 0.22, 0.17), (0.0, 1.0), 0.07, 0.07, "obsidian")
            b.merge(sk.transformed(rot_x(-0.25)), translate(0.0, 0.02, 0.0))
        elif variant == "ribcage":
            n = rng.randrange(6, 9)
            L = n * 0.5
            b.merge(N.limb([(-L / 2 - 0.6, 0.1, 0.0), (-L / 2, 0.35, 0.0), (L / 2, 0.3, 0.0), (L / 2 + 0.5, 0.05, 0.0)],
                           [0.1, 0.12, 0.1, 0.05], "bone", 6))
            for k in range(n):
                x = -L / 2 + (k + 0.5) * L / n
                r = 1.0 * math.sin(math.pi * (k + 1) / (n + 1)) + 0.4
                for sz in (-1, 1):
                    pts = [(x, 0.35, 0.0)] + [(x + 0.1 * j, 0.35 + math.sin(j / 4 * math.pi) * r * 0.9 - 0.4 * j / 4,
                                                sz * r * (1 - math.cos(j / 4 * math.pi * 0.9)) * 0.7)
                                               for j in range(1, 5)]
                    b.merge(N.limb(pts, [0.06, 0.055, 0.05, 0.04, 0.03], "bone", 4))
            m.parts["body"].mesh = b = N.seat(b, 0.04)
        elif variant == "wreck":
            bed = box(3.2, 0.1, 1.4, "weathered").transformed(rot_z(0.18))
            b.merge(bed, translate(0.0, 0.45, 0.0))
            for sz in (-1, 1):
                side = box(3.0, 0.45, 0.06, "weathered").transformed(rot_z(0.18))
                b.merge(side, translate(0.1, 0.7, sz * 0.7))
            wheel = H.wheel(0.6, 0.08, hub="dark_wood", spokes=10, rim="iron")
            b.merge(wheel.transformed(translate(1.4, 0.58, 0.8), rot_y(math.pi / 2), rot_x(0.4)))
            flat = H.wheel(0.6, 0.08, hub="dark_wood", spokes=10, rim="iron")
            b.merge(flat.transformed(translate(-1.6, 0.05, -1.4), rot_z(math.pi / 2)))
            for _ in range(3):
                plank = box(1.4, 0.05, 0.18, "weathered")
                b.merge(plank.transformed(translate(rng.uniform(-2, 2), 0.03, rng.uniform(1.0, 2.0)),
                                          rot_y(rng.uniform(0, TAU))))
            drift = sphere(1.2, "sand", 3, 8, (0.4, 0.0, 0.2), (1.8, 0.4, 1.2), hemisphere=True)
            b.merge(displace(drift, rng, 0.08).transformed(translate(0.0, -0.03, 0.0)))     # drifted sand
        elif variant == "signpost":
            b.merge(N.limb([(0.0, -0.03, 0.0), (0.0, 2.3, 0.0)], [0.07, 0.06], "weathered", 6))
            for k in range(rng.randrange(1, 3)):
                a = rng.uniform(0, TAU)
                arm = box(1.0, 0.22, 0.05, "weathered", center=(0.6, 1.9 - k * 0.32, 0.0))
                arm.merge(box(0.22, 0.16, 0.05, "weathered", center=(1.2, 1.9 - k * 0.32, 0.0), top=(0.2, 1.0)))
                b.merge(arm, rot_y(a))
            for k in range(3):
                b.merge(N.rock(rng, 0.25, "sandstone", 0.7, 0.15, 0.02, 2, 6,
                               c=(math.cos(k * 2.1) * 0.35, math.sin(k * 2.1) * 0.35)))
        else:
            raise ValueError(variant)
    lo, hi = m.world_mesh().bounds()
    m.meta.setdefault("footprint", round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    m.meta["height"] = round(hi[1], 2)
    return m


def camp_clips(variant, seed):
    if variant == "campfire":
        return asm.joint_clips(lambda: camp(variant, seed), 6, 12, "burn")
    return H.idle(lambda: camp(variant, seed))


WATERS = ["oasis", "spring"]


def water(variant="oasis", seed=0):
    """An oasis pool ringed with grass and reeds, or a small rocky spring:
    a bank up to y = 0.08 round water at y = 0.06."""
    rng = _rng("water", variant, seed)
    m = Mesh()
    big = variant == "oasis"
    if variant not in WATERS:
        raise ValueError(variant)
    rx, rz = (rng.uniform(3.5, 5.0), rng.uniform(2.5, 3.5)) if big else (rng.uniform(1.0, 1.4), rng.uniform(0.8, 1.1))
    with uv_density(1.0):
        rings = [(rx + (1.8 if big else 0.6), 0.0, "sand"), (rx + (0.7 if big else 0.25), 0.06, "grass" if big else "mud"),
                 (rx, 0.08, None)]
        outlines = [N.oval(r, r * rz / rx, 16, None) for r, _, _ in rings]
        for (r0, y0, mat), (r1, y1, _), o0, o1 in zip(rings, rings[1:], outlines, outlines[1:]):
            for k in range(16):
                a0, a1, i0, i1 = o0[k], o0[(k + 1) % 16], o1[k], o1[(k + 1) % 16]
                m.poly([(a0[0], y0, a0[1]), (a1[0], y0, a1[1]), (i1[0], y1, i1[1]), (i0[0], y1, i0[1])], mat,
                       outward=(0.0, -1.0, 0.0))
        N.water(m, outlines[-1], 0.06)
        if big:
            for _ in range(rng.randrange(4, 7)):                      # reeds and grass at the water's edge
                a = rng.uniform(0, TAU)
                p = (math.cos(a) * rx, math.sin(a) * rz)
                m.merge(N.tuft(rng, 14, rng.uniform(0.8, 1.4), 0.35, "reeds", 0.025, 0.25, c=p), translate(0.0, 0.06, 0.0))
        else:
            for k in range(6):
                a = TAU * k / 6 + rng.uniform(-0.3, 0.3)
                m.merge(N.rock(rng, rng.uniform(0.25, 0.45), rng.pick(["sandstone", "rock"]), 0.6,
                               c=(math.cos(a) * (rx + 0.3), math.sin(a) * (rz + 0.3))))
    return _one(f"desert_{variant}_{seed}", m, "water", collide=False)


GROUNDS = ["sand", "dunes", "cracked_earth", "red_sand", "rocky", "salt_flat"]


def ground(variant="sand", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. rocky: gravel with stones."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"sand": "sand", "dunes": "dune", "cracked_earth": "cracked_earth", "red_sand": "red_sand",
           "rocky": "gravel", "salt_flat": "salt"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant in ("dunes", "cracked_earth", "salt_flat") else 2.0)
        if variant == "rocky":
            for _ in range(rng.randrange(4, 8)):
                m.merge(N.rock(rng, rng.uniform(0.15, 0.35), rng.pick(["rock", "sandstone"]), 0.6, 0.15, -0.02, 2, 6,
                               c=(rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5))))
    return N.one(f"desert_ground_{variant}_{seed}", m, "tile", footprint=[8.0, 8.0])


PATCHES = ["dunes", "cactus_flats", "oasis", "canyon", "scrub", "salt_flat"]


def _patch_layers(variant, density):
    L = scatter.Layer
    dens = min(1.0, density)
    if variant == "dunes":
        return [L("desert/dune", {"mound": 2, "ridge": 1, "crescent": 2}, 8.0, dens, 0.1, 3.5, 3, turn=False, inset=7.5),
                L("desert/plant", {"dry_grass": 3, "tumbleweed": 1}, 4.0, 0.4 * dens, -0.4, 0.4, 3),
                L("desert/camp", {"skull": 1, "ribcage": 1}, 20.0, 0.2 * dens, 0.0, 1.0, 2)]
    if variant == "cactus_flats":
        return [L("desert/cactus", {"saguaro": 3, "organ_pipe": 1}, 7.0, 0.7 * dens, 0.3, 0.8, 3),
                L("desert/rock", {"boulder": 2, "red_boulder": 2, "rock_pile": 2, "slab": 1}, 9.0, 0.5 * dens, 0.2,
                  1.2, 2),
                L("desert/cactus", {"barrel": 2, "prickly_pear": 3, "cholla": 2}, 3.5, 0.5 * dens, 0.4, 0.6, 3),
                L("desert/plant", {"dry_grass": 3, "agave": 1, "ocotillo": 1, "wildflowers": 1, "tumbleweed": 0.5}, 2.5,
                  0.5 * dens, -0.3, 0.3, 3)]
    if variant == "oasis":
        return [L("desert/tree", {"date_palm": 5, "fan_palm": 1}, 4.5, 0.75 * dens, 0.6, 0.6, 4),
                L("desert/plant", {"dry_grass": 3, "agave": 1, "wildflowers": 2}, 2.0, 0.6 * dens, 0.2, 0.3, 3),
                L("desert/rock", {"boulder": 1, "rock_pile": 1}, 9.0, 0.3 * dens, 0.0, 1.2, 2)]
    if variant == "canyon":
        return [L("desert/rock", {"hoodoo": 3, "arch": 1, "red_boulder": 3, "rock_pile": 2}, 7.0, 0.9 * dens, 0.4, 1.8,
                  3, inset=4.5),
                L("desert/plant", {"sagebrush": 3, "dry_grass": 2, "yucca": 1}, 3.0, 0.5 * dens, -0.4, 0.5, 3),
                L("desert/tree", {"dead": 1, "mesquite": 1}, 12.0, 0.3 * dens, 0.0, 0.6, 2)]
    if variant == "scrub":
        return [L("desert/plant", {"joshua": 2, "yucca": 2}, 7.0, 0.6 * dens, 0.4, 0.6, 3),
                L("desert/tree", {"mesquite": 2, "acacia": 1}, 10.0, 0.4 * dens, 0.3, 0.6, 2),
                L("desert/rock", {"boulder": 2, "rock_pile": 1}, 9.0, 0.4 * dens, 0.0, 1.2, 2),
                L("desert/plant", {"sagebrush": 4, "dry_grass": 3, "tumbleweed": 1, "wildflowers": 1}, 2.4, 0.6 * dens,
                  -0.2, 0.5, 3)]
    if variant == "salt_flat":
        return [L("desert/rock", {"slab": 1, "rock_pile": 1, "boulder": 1}, 10.0, 0.4 * dens, 0.0, 1.2, 2),
                L("desert/camp", {"skull": 2, "ribcage": 1, "wreck": 0.5, "signpost": 0.5}, 10.0, 0.4 * dens, 0.0, 1.0,
                  2),
                L("desert/plant", {"tumbleweed": 1, "dry_grass": 2}, 4.0, 0.4 * dens, 0.0, 0.4, 3)]
    raise ValueError(variant)


def patch(variant="cactus_flats", seed=0, size=32.0, density=1.0):
    """A square of desert ground scattered with the kit, size metres a side
    (rounded to the 8 m ground tiles). oasis: a palm-ringed pool in the
    middle; canyon: a butte on one side; salt_flat: a cracked salt pan."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE, round(size / scatter.TILE) * scatter.TILE)
    floor = {"dunes": "dunes", "canyon": "red_sand", "scrub": "sand", "salt_flat": "salt_flat",
             "cactus_flats": "sand", "oasis": "sand"}[variant]
    keep, extra = [], []
    tiles = ("desert/ground", floor)
    if variant == "oasis":
        extra.append((water("oasis", seed), (0.0, 0.0), rng.uniform(0, TAU)))
        keep.append((0.0, 0.0, 6.5))
    elif variant == "canyon" and size >= 24:
        c = (size / 2 - 8.0, rng.uniform(-size / 4, size / 4))
        extra.append((rock("butte", seed), c, rng.uniform(0, TAU)))
        keep.append((c[0], c[1], 11.0))
    elif variant == "cactus_flats":
        tiles = _mixed("sand", "rocky", seed)
    elif variant == "salt_flat":
        tiles = _mixed("salt_flat", "cracked_earth", seed)
    layers = _patch_layers(variant, density)
    return scatter.scatter(layers, size, seed, keep, (), tiles, f"desert_patch_{variant}_{seed}", LAYOUT, extra)


def _mixed(a, b, seed):
    """Ground tiles that are mostly a, with b in patches."""
    return lambda i, j, x, z: ("desert/ground", b if scatter.noise(x, z, 20.0, seed) > 0.55 else a)


_LEN = {"length": Param(0.0, 0.0, 30.0, "run length in metres (0: the default)")}
register("desert", "cactus", cactus, CACTI, ("desert", "vegetation"), LAYOUT,
         doc="saguaro, barrel, prickly pear, cholla, organ pipe; odd seeds mostly in flower")
register("desert", "plant", plant, PLANTS, ("desert", "vegetation"), LAYOUT, clips=plant_clips)
register("desert", "tree", tree, TREES, ("desert", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         params={"height": Param(0.0, 0.0, 30.0, "height in metres (0: from the seed)")})
register("desert", "rock", rock, ROCKS, ("desert", "rock"), LAYOUT)
register("desert", "dune", dune, DUNES, ("desert", "terrain"), LAYOUT)
register("desert", "ruin", ruin, RUINS, ("desert", "ruin"), LAYOUT, params=_LEN)
register("desert", "camp", camp, CAMP, ("desert", "prop"), LAYOUT, clips=camp_clips)
register("desert", "water", water, WATERS, ("desert", "water"), LAYOUT)
register("desert", "ground", ground, GROUNDS, ("desert", "tile"), LAYOUT)
register("desert", "patch", patch, PATCHES, ("desert", "scatter"), LAYOUT,
         doc="scattered dunes, cactus flats, oasis, canyon, scrub, salt flat on 8 m ground tiles",
         params={"size": Param(32.0, 8.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer items than usual")})
