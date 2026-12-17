"""Forest kit: broadleaf and conifer trees in four seasons, bushes, ground
plants, rocks, deadwood, camp props, ponds and streams, ground tiles and
scattered woodland patches (atlas layout "wilds", shared with the desert kit).

Trees, bushes and rocks take a season (summer, autumn, winter, spring):
broadleaf trees turn and then drop their leaves, conifers and rocks carry
snow in winter. Trees and bushes put their foliage on a "crown" part that
rocks in the "sway" clip, and give a box collider round the trunk. Models
stand on y = 0 centred on the origin; meta has height and footprint
(radius). The log bridge and the stream run along +x from x = 0 with
end_a / end_b sockets. Ground tiles are 8 x 8 m, top surface at y = 0.05.
Patches scatter the kit across a square of ground (see scatter.py).
Standard library only.
"""

import math

from .. import assembly as asm
from .. import scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, flat_poly, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..props import displace
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .kitbash import strut

LAYOUT = N.LAYOUT
TAU = N.TAU
SEASON = {"season": Param("summer", doc="summer, autumn, winter (bare and snowy) or spring", choices=N.SEASONS)}

# foliage by tree and season (winter: bare)
FOLIAGE = {
    "oak": ("leaves", "leaves_autumn", "leaves_light"),
    "birch": ("leaves_light", "leaves_gold", "leaves_light"),
    "maple": ("leaves_dark", "leaves_autumn", "leaves_light"),
    "willow": ("willow", "leaves_gold", "willow"),
    "blossom": ("leaves_light", "leaves_autumn", "blossom"),
    "sapling": ("leaves_light", "leaves_gold", "leaves_light"),
}


def _rng(*key):
    return N.rng_for("forest", *key)


def _leaf(kind, season):
    """The foliage material of a broadleaf tree in a season, or None when bare."""
    if season == "winter":
        return None
    return FOLIAGE[kind][{"summer": 0, "autumn": 1, "spring": 2}[season]]


def _branches(rng, body, base_y, top_y, n, reach, r, mat, up=0.5):
    """n limbs leaving the trunk between base_y and top_y; returns their tips."""
    tips = []
    for k in range(n):
        a = TAU * k / n + rng.uniform(-0.4, 0.4)
        y0 = base_y + (top_y - base_y) * rng.uniform(0.0, 1.0)
        out = reach * rng.uniform(0.7, 1.1)
        tip = (math.cos(a) * out, y0 + out * up * rng.uniform(0.8, 1.3), math.sin(a) * out)
        mid = (tip[0] * 0.5, (y0 + tip[1]) / 2 + 0.15 * out, tip[2] * 0.5)
        body.merge(N.limb([(0.0, y0, 0.0), mid, tip], [r, r * 0.7, r * 0.35], mat, 5))
        tips.append(tip)
    return tips


def _twigs(rng, m, tips, length, r, mat):
    """Bare winter twigs fanning out from each limb tip."""
    for t in tips:
        for _ in range(3):
            a = rng.uniform(0, TAU)
            end = (t[0] + math.cos(a) * length, t[1] + length * rng.uniform(0.3, 0.9), t[2] + math.sin(a) * length)
            m.merge(N.limb([t, end], [r, r * 0.3], mat, 4))


TREES = ["oak", "birch", "maple", "willow", "blossom", "sapling", "pine", "spruce", "redwood", "dead"]


def tree(variant="oak", seed=0, season="summer", height=0.0):
    """A tree on y = 0. height 0 picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = N.model(f"forest_{variant}_{seed}", "tree", season=season)
    body, crown = Mesh(), Mesh()
    m.add("body", body)
    base_h = {"oak": 9.0, "birch": 11.0, "maple": 10.0, "willow": 9.0, "blossom": 6.0, "sapling": 3.0,
              "pine": 16.0, "spruce": 14.0, "redwood": 26.0, "dead": 8.0}[variant]
    h = height or base_h * rng.uniform(0.85, 1.15)
    s = h / base_h
    leaf = _leaf(variant, season) if variant in FOLIAGE else None
    reach = 1.0
    trunk_r = 0.3 * s
    pivot = (0.0, h * 0.4, 0.0)
    with uv_density(1.0):
        if variant in ("oak", "maple", "blossom", "sapling"):
            bark = "bark" if variant != "blossom" else "bark_dark"
            trunk_r = {"oak": 0.42, "maple": 0.32, "blossom": 0.22, "sapling": 0.07}[variant] * s
            split = h * {"oak": 0.4, "maple": 0.45, "blossom": 0.3, "sapling": 0.5}[variant]
            reach = h * {"oak": 0.38, "maple": 0.28, "blossom": 0.45, "sapling": 0.25}[variant]
            tm, top = N.trunk(split * 1.3, trunk_r, trunk_r * 0.6, rng, bark, 0.04, 3, 7, flare=0.3)
            body.merge(tm)
            n = rng.randrange(3, 6) if variant != "sapling" else 2
            tips = _branches(rng, body, split * 0.8, split * 1.25, n, reach * 0.75, trunk_r * 0.6, bark,
                             0.6 if variant == "maple" else 0.4)
            pivot = (0.0, split, 0.0)
            if leaf:
                size = reach * {"oak": 0.55, "maple": 0.6, "blossom": 0.5, "sapling": 0.7}[variant]
                for t in tips + [(top[0], top[1] + size * 0.4, top[2])]:
                    crown.merge(N.blob((t[0], t[1] + size * 0.2, t[2]), size * rng.uniform(0.85, 1.15), leaf, rng,
                                       (1.0, 0.8 if variant != "blossom" else 0.6, 1.0)))
                if variant != "sapling":
                    crown.merge(N.blob((top[0], top[1] + size * 0.5, top[2]), reach * 0.7, leaf, rng, (1.1, 0.7, 1.1)))
            else:
                _twigs(rng, crown, tips, reach * 0.35, trunk_r * 0.2, bark)
            if variant == "sapling":                                     # a stake and a tie
                body.merge(box(0.05, 1.6, 0.05, "planks", center=(0.15, 0.8, 0.0)))
                body.merge(box(0.2, 0.05, 0.12, "rope", center=(0.08, 1.3, 0.0)))
        elif variant == "birch":
            trunk_r = 0.18 * s
            tm, top = N.trunk(h, trunk_r, trunk_r * 0.35, rng, "bark_birch", 0.06, 5, 6)
            body.merge(tm)
            reach = h * 0.16
            tips = _branches(rng, body, h * 0.45, h * 0.85, rng.randrange(4, 7), reach, trunk_r * 0.4, "bark_birch", 0.9)
            pivot = (0.0, h * 0.45, 0.0)
            if leaf:
                for t in tips + [top]:
                    crown.merge(N.blob(t, reach * rng.uniform(0.55, 0.8), leaf, rng, (0.9, 1.3, 0.9)))
            else:
                _twigs(rng, crown, tips, reach * 0.4, trunk_r * 0.15, "bark_birch")
        elif variant == "willow":
            trunk_r = 0.45 * s
            split = h * 0.35
            tm, top = N.trunk(split * 1.2, trunk_r, trunk_r * 0.7, rng, "bark_dark", 0.1, 3, 7, flare=0.35)
            body.merge(tm)
            reach = h * 0.42
            tips = _branches(rng, body, split * 0.8, split * 1.1, 5, reach * 0.6, trunk_r * 0.5, "bark_dark", 0.9)
            pivot = (0.0, split, 0.0)
            dome_y = split + h * 0.4
            curtain = leaf or "twigs"
            if leaf:
                crown.merge(N.blob((0.0, dome_y, 0.0), reach * 0.85, leaf, rng, (1.0, 0.45, 1.0), 0.12))
            else:
                _twigs(rng, crown, tips, reach * 0.3, trunk_r * 0.12, "bark_dark")
            strands = 26 if leaf else 18
            for k in range(strands):                                    # hanging curtains of switches
                a0, a1 = TAU * k / strands, TAU * (k + (0.55 if leaf else 0.3)) / strands
                r = reach * rng.uniform(0.7, 0.95)
                y1 = dome_y - reach * 0.1
                y0 = max(0.6, h * rng.uniform(0.08, 0.35))
                H.sheet((math.cos(a0) * r, math.sin(a0) * r), (math.cos(a1) * r, math.sin(a1) * r), y0, y1, curtain,
                        1.0, crown)
        elif variant in ("pine", "spruce", "redwood"):
            needles = "pine" if variant == "pine" else "pine_dark"
            bark = "bark_red" if variant == "redwood" else "bark"
            trunk_r = {"pine": 0.3, "spruce": 0.32, "redwood": 1.1}[variant] * s
            body.merge(N.trunk(h * 0.92, trunk_r, trunk_r * 0.25, rng, bark, 0.02, 4, 8 if variant == "redwood" else 7,
                               flare=0.5 if variant == "redwood" else 0.15)[0])
            first = {"pine": 0.55, "spruce": 0.12, "redwood": 0.5}[variant]
            tiers = {"pine": rng.randrange(3, 5), "spruce": rng.randrange(6, 9), "redwood": rng.randrange(6, 8)}[variant]
            width = {"pine": 0.2, "spruce": 0.3, "redwood": 0.16}[variant] * h
            reach = width
            pivot = (0.0, h * first, 0.0)
            for k in range(tiers):
                t = k / tiers
                y = h * (first + (0.95 - first) * t)
                r = width * (1 - 0.8 * t) * rng.uniform(0.9, 1.1)
                th = h * (0.95 - first) / tiers * 1.9
                crown.merge(N.cone(r, th, y, needles, 8, droop=r * 0.25, rng=rng, cap="bark_dark"))
                if season == "winter":
                    crown.merge(N.cone(r * 0.82, th * 0.55, y + th * 0.3, "snow", 8, droop=r * 0.1))
            if variant == "pine":                                       # a few bare stubs below the crown
                for k in range(3):
                    a = rng.uniform(0, TAU)
                    y = h * rng.uniform(0.25, 0.5)
                    body.merge(strut((0.0, y, 0.0), (math.cos(a) * 0.7, y + 0.3, math.sin(a) * 0.7), 0.04, bark))
        elif variant == "dead":
            trunk_r = 0.32 * s
            tm, top = N.trunk(h, trunk_r, trunk_r * 0.4, rng, "bark_dark", 0.12, 4, 6, flare=0.3)
            body.merge(tm)
            reach = h * 0.25
            tips = _branches(rng, body, h * 0.35, h * 0.8, rng.randrange(3, 6), reach, trunk_r * 0.45, "bark_dark", 0.7)
            _twigs(rng, body, tips[: len(tips) // 2 + 1], reach * 0.35, trunk_r * 0.12, "bark_dark")
            body.merge(cylinder(trunk_r * 0.4, trunk_r * 0.4, 0.04, "log_end", 6, "y", (top[0], top[1], top[2])))
        else:
            raise ValueError(variant)
    if len(crown):
        N.sway(m, crown, pivot)
    asm.box_collider(m, "body", (-trunk_r, 0.0, -trunk_r), (trunk_r, h * 0.5, trunk_r))
    m.meta.update(height=round(m.world_mesh().bounds()[1][1], 2), footprint=round(max(reach, trunk_r * 2), 2),
                  trunk_radius=round(trunk_r, 3))
    return m


def tree_clips(variant, seed):
    build = lambda: tree(variant, seed)  # noqa: E731
    if variant == "dead":
        return H.idle(build)
    return asm.joint_clips(build, 8, 4, "sway")


BUSHES = ["round", "berry", "fern", "flowering", "juniper", "bramble"]


def bush(variant="round", seed=0, season="summer"):
    rng = _rng("bush", variant, seed)
    m = N.model(f"forest_bush_{variant}_{seed}", "bush", season=season)
    body, crown = Mesh(), Mesh()
    m.add("body", body)
    winter = season == "winter"
    size = rng.uniform(0.8, 1.2)
    with uv_density(1.0):
        if variant in ("round", "berry", "flowering"):
            mat = {"round": ("leaves", "leaves_autumn", "leaves_light"), "berry": ("berries", "leaves_autumn", "leaves_light"),
                   "flowering": ("leaves_dark", "leaves_gold", "leaves_dark")}[variant]
            mat = None if winter else mat[{"summer": 0, "autumn": 1, "spring": 2}[season]]
            if mat:
                for _ in range(rng.randrange(3, 5)):
                    r = size * rng.uniform(0.45, 0.7)
                    c = (rng.uniform(-0.5, 0.5) * size, r * 0.75, rng.uniform(-0.5, 0.5) * size)
                    crown.merge(N.blob(c, r, mat, rng, (1.0, 0.8, 1.0)))
                if variant == "flowering" and season in ("summer", "spring"):
                    for _ in range(14):
                        a, rr = rng.uniform(0, TAU), size * rng.uniform(0.5, 0.95)
                        crown.merge(sphere(0.1, "bloom", 2, 5, (math.cos(a) * rr, size * rng.uniform(0.6, 1.1),
                                                                math.sin(a) * rr)))
            else:
                for k in range(12):                                    # bare stems arching out of a clump
                    a = TAU * k / 12 + rng.uniform(-0.2, 0.2)
                    r0 = size * rng.uniform(0.05, 0.3)
                    base = (math.cos(a) * r0, 0.0, math.sin(a) * r0)
                    path = N.arc(base, a, size * rng.uniform(0.5, 0.9), size * rng.uniform(1.2, 1.7), size * 0.3, 3)
                    crown.merge(N.limb(path, [0.035, 0.025, 0.015, 0.006], "twigs", 4))
                    if k % 2:
                        mid = path[2]
                        tip = (mid[0] + math.cos(a + 0.8) * size * 0.3, mid[1] + size * 0.3,
                               mid[2] + math.sin(a + 0.8) * size * 0.3)
                        crown.merge(N.limb([mid, tip], [0.015, 0.005], "twigs", 3))
        elif variant == "fern":
            mat = "leaves_autumn" if season in ("autumn", "winter") else "fern"
            for k in range(rng.randrange(7, 11)):
                a = TAU * k / 9 + rng.uniform(-0.2, 0.2)
                path = N.arc((0.0, 0.05, 0.0), a, size * rng.uniform(0.8, 1.1), size * 0.7, size * 0.6)
                N.strip(path, [0.08, 0.3, 0.34, 0.28, 0.16, 0.0], mat, m=crown)
        elif variant == "juniper":
            for _ in range(rng.randrange(3, 5)):
                r = size * rng.uniform(0.5, 0.8)
                c = (rng.uniform(-0.6, 0.6) * size, r * 0.5, rng.uniform(-0.6, 0.6) * size)
                crown.merge(N.blob(c, r, "pine_dark", rng, (1.2, 0.6, 1.2), 0.25))
                if winter:
                    crown.merge(N.snowcap((c[0], c[2]), r * 0.8, c[1] + r * 0.45, 0.12))
        elif variant == "bramble":
            for k in range(10):                                        # arching canes
                a = rng.uniform(0, TAU)
                path = N.arc((0.0, 0.0, 0.0), a, size * rng.uniform(0.9, 1.4), size * 1.1, size * 0.9, 4)
                crown.merge(N.limb(path, [0.04, 0.035, 0.03, 0.02, 0.01], "twigs", 4))
            if not winter:
                mat = "leaves_autumn" if season == "autumn" else "berries"
                for _ in range(3):
                    c = (rng.uniform(-0.6, 0.6) * size, size * 0.5, rng.uniform(-0.6, 0.6) * size)
                    crown.merge(N.blob(c, size * 0.45, mat, rng, (1.2, 0.6, 1.2), 0.3, 3, 6))
        else:
            raise ValueError(variant)
    N.sway(m, N.seat(crown, 0.04), (0.0, 0.0, 0.0), 0.06)
    lo, hi = m.world_mesh().bounds()
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    return m


def bush_clips(variant, seed):
    return asm.joint_clips(lambda: bush(variant, seed), 8, 4, "sway")


PLANTS = ["grass", "wildflowers", "mushrooms", "toadstools", "reeds", "lily_pads"]


def _mushroom(rng, x, z, h, r, cap):
    m = cylinder(r * 0.28, r * 0.22, h, "fungus", 6, "y", (x, h / 2, z))
    m.merge(S.lathe([(r * 0.3, h * 0.9), (r, h * 0.95), (r * 0.85, h * 1.15), (r * 0.4, h * 1.3), (0.0, h * 1.35)], 8,
                    cap, center=(x, 0.0, z)))
    return m


def plant(variant="grass", seed=0):
    """Small ground plants: tufts of grass, wildflowers, mushrooms and
    toadstools, reeds with bulrushes, lily pads (float on water at y = 0.03)."""
    rng = _rng("plant", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        if variant == "grass":
            for k in range(rng.randrange(2, 4)):
                m.merge(N.tuft(rng, 14, rng.uniform(0.3, 0.55), 0.25, "grass", 0.025,
                               c=(rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4))))
        elif variant == "wildflowers":
            m.merge(N.tuft(rng, 16, 0.35, 0.45, "grass", 0.02))
            for _ in range(rng.randrange(8, 14)):
                a, r = rng.uniform(0, TAU), rng.uniform(0, 0.5)
                x, z, h = math.cos(a) * r, math.sin(a) * r, rng.uniform(0.3, 0.55)
                m.merge(N.limb([(x, 0.0, z), (x, h, z)], [0.012, 0.01], "fern", 3, caps=False))
                m.merge(sphere(0.06, rng.pick(["bloom", "flowers", "blossom"]), 2, 5, (x, h, z), (1.0, 0.5, 1.0)))
        elif variant in ("mushrooms", "toadstools"):
            cap = "mushroom_brown" if variant == "mushrooms" else "mushroom_red"
            for _ in range(rng.randrange(3, 7)):
                a, r = rng.uniform(0, TAU), rng.uniform(0, 0.35)
                size = rng.uniform(0.6, 1.2) * (1.0 if variant == "mushrooms" else 1.4)
                m.merge(_mushroom(rng, math.cos(a) * r, math.sin(a) * r, 0.12 * size, 0.08 * size, cap))
        elif variant == "reeds":
            m.merge(N.tuft(rng, 22, 1.6, 0.4, "reeds", 0.025, 0.2))
            for _ in range(rng.randrange(3, 6)):
                a, r = rng.uniform(0, TAU), rng.uniform(0, 0.35)
                x, z, h = math.cos(a) * r, math.sin(a) * r, rng.uniform(1.3, 1.8)
                m.merge(N.limb([(x, 0.0, z), (x, h, z)], [0.015, 0.012], "reeds", 3, caps=False))
                m.merge(cylinder(0.04, 0.04, 0.22, "dark_wood", 6, "y", (x, h - 0.1, z)))
        elif variant == "lily_pads":
            for _ in range(rng.randrange(4, 8)):
                a, r = rng.uniform(0, TAU), rng.uniform(0, 0.9)
                pad = rng.uniform(0.15, 0.3)
                flat_poly(N.oval(pad, pad, 8, c=(math.cos(a) * r, math.sin(a) * r)), 0.03, "lily_pad", mesh=m)
            m.merge(sphere(0.08, "blossom", 2, 6, (0.1, 0.03, 0.1), (1.0, 0.7, 1.0), hemisphere=True))
        else:
            raise ValueError(variant)
    lo, hi = m.bounds()
    return N.one(f"forest_plant_{variant}_{seed}", m, "plant", height=round(hi[1], 2),
                 footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))


ROCKS = ["boulder", "mossy", "cluster", "slab", "outcrop", "pebbles", "standing_stone"]


def rock(variant="boulder", seed=0, season="summer"):
    """Rocks and stones; in winter they carry snow."""
    rng = _rng("rock", variant, seed)
    m = Mesh()
    caps = []
    with uv_density(1.0):
        if variant in ("boulder", "mossy"):
            size = rng.uniform(0.9, 1.6)
            m.merge(N.rock(rng, size, "rock" if variant == "boulder" else "lichen"))
            top = m.bounds()[1][1]
            if variant == "mossy":
                m.merge(N.blob((0.1, top - size * 0.25, 0.0), size * 0.75, "moss", rng, (1.0, 0.35, 1.0), 0.1))
            caps.append(((0.0, 0.0), size * 0.6, top))
        elif variant in ("cluster", "outcrop"):
            k = rng.randrange(3, 6) if variant == "cluster" else rng.randrange(4, 7)
            big = 0.8 if variant == "cluster" else 1.8
            for i in range(k):
                a, r = TAU * i / k + rng.uniform(-0.3, 0.3), big * rng.uniform(0.6, 1.4)
                c = (math.cos(a) * r, math.sin(a) * r) if i else (0.0, 0.0)
                size = big * rng.uniform(0.5, 1.0) * (1.4 if not i else 1.0)
                piece = N.rock(rng, size, "rock" if variant == "cluster" else "lichen", 0.8 if variant == "cluster"
                               else 1.2, c=c)
                m.merge(piece)
                caps.append((c, size * 0.5, piece.bounds()[1][1]))
        elif variant == "slab":
            size = rng.uniform(1.4, 2.2)
            m.merge(N.rock(rng, size, "rock", 0.25, 0.12, 0.03, 3, 6))
            caps.append(((0.0, 0.0), size * 0.7, m.bounds()[1][1]))
        elif variant == "pebbles":
            for _ in range(rng.randrange(8, 14)):
                a, r = rng.uniform(0, TAU), rng.uniform(0, 0.9)
                m.merge(N.rock(rng, rng.uniform(0.08, 0.22), rng.pick(["rock", "gravel", "lichen"]), 0.6, 0.15, 0.02, 2, 5,
                               c=(math.cos(a) * r, math.sin(a) * r)))
        elif variant == "standing_stone":
            h = rng.uniform(2.4, 3.6)
            stone = box(1.0, h, 0.6, "lichen", center=(0.0, h / 2, 0.0), top=(0.75, 0.8))
            m.merge(N.seat(displace(stone, rng, 0.06)))
            caps.append(((0.0, 0.0), 0.35, m.bounds()[1][1]))
        else:
            raise ValueError(variant)
        if season == "winter":
            for c, r, y in caps:
                m.merge(N.snowcap(c, r, y - r * 0.25, r * 0.45))
    lo, hi = m.bounds()
    out = N.one(f"forest_rock_{variant}_{seed}", m, "rock", season=season, height=round(hi[1], 2),
                footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    if variant != "pebbles":
        asm.box_collider(out, "body", (lo[0] * 0.85, 0.0, lo[2] * 0.85), (hi[0] * 0.85, hi[1], hi[2] * 0.85))
    return out


DEBRIS = ["fallen_log", "hollow_log", "stump", "mossy_stump", "branches", "leaf_pile", "log_pile"]


def _log(m, a, b, r, bark="bark", sides=8):
    """A log from a to b with sawn ends."""
    m.merge(N.limb([a, b], [r, r * 0.92], bark, sides, cap_mat="log_end"))


def debris(variant="fallen_log", seed=0):
    """Deadwood on the forest floor."""
    rng = _rng("debris", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        if variant == "fallen_log":
            L, r = rng.uniform(4.0, 7.0), rng.uniform(0.25, 0.4)
            _log(m, (-L / 2, r * 0.95, 0.0), (L / 2, r * 0.9, rng.uniform(-0.4, 0.4)), r, rng.pick(["bark", "bark_dark", "bark_birch"]))
            m.merge(N.blob((rng.uniform(-L / 4, L / 4), r * 1.6, 0.0), r * 1.1, "moss", rng, (1.6, 0.35, 0.9), 0.1))
            for _ in range(2):                                         # broken-off limb stubs
                x = rng.uniform(-L / 3, L / 3)
                m.merge(strut((x, r * 1.2, 0.0), (x + 0.3, r * 1.2 + 0.6, rng.uniform(-0.3, 0.3)), 0.05, "bark"))
        elif variant == "hollow_log":
            L, r = rng.uniform(3.0, 4.5), rng.uniform(0.45, 0.6)
            shell = S.lathe([(r * 0.7, -L / 2), (r, -L / 2), (r, L / 2), (r * 0.7, L / 2), (r * 0.7, -L / 2)], 10,
                            "bark_dark", seg_mats=["log_end", "bark_dark", "log_end", "bark_dark"], caps=False, follow=True)
            m.merge(shell.transformed(translate(0.0, r * 0.9, 0.0), rot_z(math.pi / 2)))
            m.merge(N.blob((0.3, r * 1.75, 0.0), r * 0.8, "moss", rng, (1.8, 0.3, 0.9), 0.1))
            m.merge(plant("mushrooms", seed).parts["body"].mesh.transformed(translate(-L / 3, r * 1.6, 0.0)))
        elif variant in ("stump", "mossy_stump"):
            r, h = rng.uniform(0.35, 0.6), rng.uniform(0.4, 0.8)
            m.merge(S.lathe([(r * 1.5, -0.03), (r * 1.15, 0.12), (r, 0.3), (r, h)], 8, "bark", caps=False))
            m.merge(cylinder(r, r, 0.02, "log_end", 8, "y", (0.0, h, 0.0)))
            for k in range(4):                                         # roots running into the ground
                a = TAU * k / 4 + rng.uniform(-0.3, 0.3)
                m.merge(N.limb([(math.cos(a) * r, 0.15, math.sin(a) * r), (math.cos(a) * r * 2.4, 0.0, math.sin(a) * r * 2.4)],
                               [r * 0.3, r * 0.08], "bark", 5))
            if variant == "mossy_stump":
                m.merge(N.blob((0.0, h, 0.0), r * 1.05, "moss", rng, (1.0, 0.35, 1.0), 0.1))
                m.merge(plant("toadstools", seed).parts["body"].mesh.transformed(translate(r * 1.6, 0.0, 0.2)))
        elif variant == "branches":
            for _ in range(rng.randrange(6, 10)):
                a = rng.uniform(0, math.pi)
                L = rng.uniform(1.0, 2.2)
                c = (rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6))
                y = rng.uniform(0.04, 0.25)
                d = (math.cos(a) * L / 2, math.sin(a) * L / 2)
                m.merge(N.limb([(c[0] - d[0], y, c[1] - d[1]), (c[0] + d[0], y + 0.05, c[1] + d[1])],
                               [0.05, 0.025], rng.pick(["bark", "bark_dark", "twigs"]), 4))
        elif variant == "leaf_pile":
            mat = rng.pick(["leaves_autumn", "leaves_gold", "forest_floor"])
            for _ in range(3):
                c = (rng.uniform(-0.5, 0.5), 0.0, rng.uniform(-0.5, 0.5))
                m.merge(N.blob(c, rng.uniform(0.5, 0.8), mat, rng, (1.3, 0.4, 1.3), 0.15, 3, 7))
            m = N.seat(m, 0.04)
        elif variant == "log_pile":
            L = rng.uniform(2.5, 3.5)
            r = 0.2
            rows = [4, 3, 2]
            for j, n in enumerate(rows):
                for k in range(n):
                    z = (k - (n - 1) / 2) * r * 2.05
                    _log(m, (-L / 2, r + j * r * 1.75, z), (L / 2, r + j * r * 1.75, z), r * rng.uniform(0.9, 1.05))
            for z in (-1, 1):                                          # chocks
                m.merge(box(0.12, 0.3, 0.12, "dark_wood", center=(-L / 2 + 0.3, 0.15, z * r * 4.4)))
        else:
            raise ValueError(variant)
    lo, hi = m.bounds()
    return N.one(f"forest_{variant}_{seed}", m, "debris", height=round(hi[1], 2),
                 footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))


CAMP = ["campfire", "tent", "lean_to", "log_seat", "chopping_block", "firewood", "deer_stand", "trail_sign",
        "log_bridge", "stepping_stones"]


def camp(variant="campfire", seed=0, length=0.0):
    """Camp and trail props. log_bridge runs along +x from x = 0 (length:
    its span, 0 picks 6 m) with end_a / end_b sockets. campfire: its flames
    are on a "flame" part that flickers in the "burn" clip."""
    rng = _rng("camp", variant, seed)
    m = N.model(f"forest_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "campfire":
            flat_poly(N.oval(0.6, 0.6, 10), 0.02, "ash", mesh=b)
            for k in range(9):                                         # a ring of stones
                a = TAU * k / 9
                b.merge(N.rock(rng, 0.17, "rock", 0.7, 0.15, 0.02, 2, 6, c=(math.cos(a) * 0.72, math.sin(a) * 0.72)))
            for k in range(4):                                         # logs leaning into a cone
                a = TAU * k / 4 + 0.4
                b.merge(N.limb([(math.cos(a) * 0.5, 0.05, math.sin(a) * 0.5), (0.0, 0.5, 0.0)], [0.06, 0.05], "bark", 5))
            flame = Mesh()
            N.fire(flame, 0.0, 0.22)
            m.add("flame", flame, offset=(0.0, 0.05, 0.0), parent="body")
            H.joint(m, "flame", "y", 0.0, TAU, spin=TAU)
            asm.add_socket(m, "light", (0.0, 0.6, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "tent":
            w, d, h = 2.2, 2.6, 1.5
            mat = rng.pick(["canvas", "canvas", "cloth_red"])
            for sx in (-1, 1):
                b.poly([(sx * w / 2, 0.0, -d / 2), (sx * w / 2, 0.0, d / 2), (0.0, h, d / 2), (0.0, h, -d / 2)], mat,
                       outward=(0.0, h / 3, 0.0))
                b.poly([(sx * w / 2, 0.0, -d / 2), (0.0, h, -d / 2), (0.0, h, d / 2), (sx * w / 2, 0.0, d / 2)], mat,
                       outward=(sx * w, h, 0.0))
            b.poly([(-w / 2, 0.0, -d / 2), (w / 2, 0.0, -d / 2), (0.0, h, -d / 2)], mat, outward=(0.0, h / 3, 0.0))
            for sx in (-1, 1):                                         # the door flaps, pinned back
                b.poly([(0.0, 0.0, d / 2), (sx * w / 2, 0.0, d / 2), (0.0, h, d / 2)], mat, outward=(0.0, h / 3, d))
            flat_poly([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)], 0.02, "dark_wood", mesh=b)
            for z in (-d / 2 - 0.02, d / 2 + 0.02):
                b.merge(cylinder(0.03, 0.03, h + 0.15, "oak", 5, "y", (0.0, (h + 0.15) / 2, z)))
            for z in (-1, 1):                                          # guy ropes
                b.merge(strut((0.0, h, z * (d / 2 + 0.02)), (0.0, 0.0, z * (d / 2 + 0.9)), 0.012, "rope"))
            m.meta["footprint"] = [w, d]
        elif variant == "lean_to":
            w, d, h = 2.6, 1.8, 1.7
            for x in (-w / 2, w / 2):                                  # forked uprights and a ridge pole
                b.merge(N.limb([(x, 0.0, 0.0), (x, h, 0.0)], [0.07, 0.05], "bark", 5))
            b.merge(N.limb([(-w / 2 - 0.2, h, 0.0), (w / 2 + 0.2, h, 0.0)], [0.06, 0.05], "bark", 5))
            n = 9
            for k in range(n):                                         # poles laid from the ridge to the ground
                x = -w / 2 + w * (k + 0.5) / n
                b.merge(N.limb([(x, h + 0.05, 0.05), (x, 0.0, -d)], [0.05, 0.04], "bark", 4))
            pts = [(-w / 2, h + 0.1, 0.1), (w / 2, h + 0.1, 0.1), (w / 2, 0.06, -d + 0.05), (-w / 2, 0.06, -d + 0.05)]
            b.poly(pts, "thatch", outward=(0.0, 0.0, 0.0))
            b.poly(list(reversed(pts)), "fern")
            flat_poly([(-w / 2, -d * 0.8), (w / 2, -d * 0.8), (w / 2, 0.4), (-w / 2, 0.4)], 0.03, "needles", mesh=b)
        elif variant == "log_seat":
            for k in range(rng.randrange(2, 4)):
                a = TAU * k / 3 + rng.uniform(-0.2, 0.2)
                c = (math.cos(a) * 1.4, math.sin(a) * 1.4)
                d = (-math.sin(a) * 0.9, math.cos(a) * 0.9)
                _log(b, (c[0] - d[0], 0.2, c[1] - d[1]), (c[0] + d[0], 0.2, c[1] + d[1]), 0.2)
        elif variant == "chopping_block":
            b.merge(cylinder(0.32, 0.34, 0.55, "bark", 8, "y", (0.0, 0.275, 0.0), cap_mats=("log_end", "log_end")))
            handle = N.limb([(0.0, 0.0, 0.0), (0.0, 0.75, 0.0)], [0.025, 0.022], "oak", 5)
            handle.merge(box(0.04, 0.12, 0.22, "iron", center=(0.0, 0.72, 0.06), top=(1.0, 0.7)))
            b.merge(handle.transformed(translate(0.05, 0.55, -0.05), rot_x(-0.5), rot_y(0.4)))
            for k in range(5):                                         # split billets
                a = TAU * k / 5
                piece = box(0.12, 0.4, 0.14, "log_end").transformed(rot_z(math.pi / 2))
                b.merge(piece.transformed(translate(math.cos(a) * 0.75, 0.065, math.sin(a) * 0.75), rot_y(a + 0.5)))
        elif variant == "firewood":
            L, r = 1.4, 0.1
            for j in range(5):
                for k in range(6 - j % 2):
                    z = (k - (5 - j % 2) / 2) * r * 2.05
                    _log(b, (-L / 2, r + j * r * 1.95, z), (L / 2, r + j * r * 1.95, z), r * rng.uniform(0.85, 1.1),
                         "bark_birch" if rng.random() < 0.2 else "bark", sides=6)
            for x in (-L / 2 - 0.15, L / 2 + 0.15):
                for z in (-0.65, 0.65):
                    b.merge(box(0.08, 1.1, 0.08, "oak", center=(x, 0.55, z)))
            b.merge(box(L + 0.6, 0.06, 1.6, "planks", center=(0.0, 1.13, 0.0), top=(1.0, 1.0)))
        elif variant == "deer_stand":
            h = 3.6
            for x in (-0.7, 0.7):
                for z in (-0.7, 0.7):
                    b.merge(N.limb([(x * 1.3, 0.0, z * 1.3), (x, h, z)], [0.08, 0.07], "bark", 5))
            b.merge(box(1.7, 0.1, 1.7, "planks", center=(0.0, h, 0.0)))
            for z in (-0.8, 0.8):
                b.merge(box(1.7, 0.08, 0.08, "dark_wood", center=(0.0, h + 0.9, z)))
                b.merge(box(1.7, 0.5, 0.05, "weathered", center=(0.0, h + 0.4, z)))
            b.merge(box(0.08, 0.08, 1.7, "dark_wood", center=(-0.8, h + 0.9, 0.0)))
            for k in range(int(h / 0.35)):                             # ladder up the front
                y = 0.3 + k * 0.35
                b.merge(box(0.6, 0.05, 0.05, "oak", center=(0.0, y, 0.95 + (h - y) * 0.12)))
            for x in (-0.3, 0.3):
                b.merge(strut((x, 0.0, 1.4), (x, h, 0.95), 0.04, "oak"))
        elif variant == "trail_sign":
            b.merge(N.limb([(0.0, -0.05, 0.0), (0.0, 2.0, 0.0)], [0.08, 0.07], "bark", 6))
            for k in range(rng.randrange(1, 4)):
                a = rng.uniform(0, TAU)
                arm = box(0.9, 0.2, 0.05, "weathered", center=(0.55, 1.75 - k * 0.3, 0.0))
                arm.merge(box(0.2, 0.14, 0.05, "weathered", center=(1.08, 1.75 - k * 0.3, 0.0), top=(0.2, 1.0)))
                b.merge(arm, rot_y(a))
            b.merge(box(0.3, 0.3, 0.06, "trail", center=(0.0, 1.95, 0.09)))
        elif variant == "log_bridge":
            L = length or 6.0
            for z in (-0.5, 0.5):
                _log(b, (0.0, 0.25, z), (L, 0.25, z), 0.25)
            n = max(2, int(L / 0.25))
            for k in range(n):
                x = (k + 0.5) * L / n
                b.merge(box(L / n - 0.03, 0.08, 1.6, "planks", center=(x, 0.53, 0.0)))
            for z in (-0.8, 0.8):
                for x in (0.15, L / 2, L - 0.15):
                    b.merge(N.limb([(x, 0.5, z), (x, 1.4, z)], [0.05, 0.045], "bark", 5))
                b.merge(N.limb([(0.15, 1.35, z), (L - 0.15, 1.35, z)], [0.045, 0.045], "bark", 5))
            H.run_sockets(m, L)
            m.meta["length"] = L
        elif variant == "stepping_stones":
            for k in range(5):
                x = k * 0.75
                b.merge(N.rock(rng, rng.uniform(0.26, 0.34), "moss_stone", 0.4, 0.1, 0.03, 3, 7,
                               c=(x, rng.uniform(-0.2, 0.2))))
            H.run_sockets(m, 3.0)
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


WATERS = ["pond", "marsh", "stream"]


def water(variant="pond", seed=0, length=0.0):
    """Ponds and streams sitting on the ground: a muddy bank up to y = 0.08
    round water at y = 0.06. stream runs along +x from x = 0 (length: 0
    picks 8 m) with end_a / end_b sockets, so stretches chain."""
    rng = _rng("water", variant, seed)
    m = N.model(f"forest_{variant}_{seed}", "water")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant in ("pond", "marsh"):
            pools = [((0.0, 0.0), rng.uniform(3.0, 4.5), rng.uniform(2.2, 3.2))]
            if variant == "marsh":
                pools = [((rng.uniform(-3, 3), rng.uniform(-3, 3)), rng.uniform(1.2, 2.2), rng.uniform(1.0, 1.8))
                         for _ in range(4)]
            for c, rx, rz in pools:
                shore = N.oval(rx + 0.6, rz + 0.6, 14, rng, 0.06, c)
                inner = N.oval(rx, rz, 14, None, 0.0, c)
                for k in range(14):                                    # a sloping bank of mud
                    a0, a1 = shore[k], shore[(k + 1) % 14]
                    i0, i1 = inner[k], inner[(k + 1) % 14]
                    b.poly([(a0[0], 0.0, a0[1]), (a1[0], 0.0, a1[1]), (i1[0], 0.08, i1[1]), (i0[0], 0.08, i0[1])],
                           "mud", outward=(c[0], -1.0, c[1]))
                N.water(b, inner, 0.06)
                for _ in range(rng.randrange(2, 4)):                   # reeds round the edge
                    a = rng.uniform(0, TAU)
                    p = (c[0] + math.cos(a) * rx, c[1] + math.sin(a) * rz)
                    b.merge(plant("reeds", rng.randrange(99)).parts["body"].mesh.transformed(translate(p[0], 0.06, p[1])))
                pads = plant("lily_pads", rng.randrange(99)).parts["body"].mesh
                b.merge(pads.transformed(translate(c[0] + rx * 0.3, 0.04, c[1])))
                if variant == "pond":
                    for _ in range(3):
                        a = rng.uniform(0, TAU)
                        b.merge(N.rock(rng, rng.uniform(0.3, 0.5), "moss_stone", 0.6,
                                       c=(c[0] + math.cos(a) * (rx + 0.4), c[1] + math.sin(a) * (rz + 0.4))))
            m.meta["footprint"] = 5.5
        elif variant == "stream":
            L = length or 8.0
            n = max(2, int(L / 1.0))
            wid = [rng.uniform(1.4, 1.9) for _ in range(n + 1)]
            wid[0] = wid[-1] = 1.6
            for k in range(n):                                         # banks and water, a strip per metre
                x0, x1 = L * k / n, L * (k + 1) / n
                for sz in (-1, 1):
                    w0, w1 = wid[k] / 2 * sz, wid[k + 1] / 2 * sz
                    b.poly([(x0, 0.08, w0), (x1, 0.08, w1), (x1, 0.0, w1 + 0.5 * sz), (x0, 0.0, w0 + 0.5 * sz)], "mud",
                           outward=(0.0, -1.0, 0.0))
                flat_poly([(x0, -wid[k] / 2), (x1, -wid[k + 1] / 2), (x1, wid[k + 1] / 2), (x0, wid[k] / 2)], 0.06,
                          "water", cell=2.0, mesh=b)
            for _ in range(int(L / 2)):
                x = rng.uniform(0.5, L - 0.5)
                b.merge(N.rock(rng, rng.uniform(0.12, 0.25), "moss_stone", 0.6, c=(x, rng.uniform(-0.5, 0.5))))
            H.run_sockets(m, L)
            m.meta.update(length=L, footprint=[L, 2.6])
        else:
            raise ValueError(variant)
    return m


GROUNDS = ["forest_floor", "needles", "moss", "grass", "trail", "snow"]


def ground(variant="forest_floor", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. trail: a path along z through
    leaf litter."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    top = 0.05
    with uv_density(1.0):
        if variant == "trail":
            H.walls(m, -4.0, -4.0, 4.0, 4.0, 0.0, top, "dirt", 1.0)
            xs = [-4.0, -0.9, 0.9, 4.0]
            for i, mat in enumerate(("forest_floor", "trail", "forest_floor")):
                flat_poly([(xs[i], -4), (xs[i + 1], -4), (xs[i + 1], 4), (xs[i], 4)], top, mat, cell=2.0, mesh=m)
        else:
            N.ground_tile(m, variant, top)
        if variant in ("forest_floor", "grass", "moss"):
            for _ in range(rng.randrange(2, 5)):
                c = (rng.choice((-3.0, 3.0)), rng.uniform(-3.2, 3.2))
                m.merge(N.tuft(rng, 8, 0.3, 0.2, "grass" if variant != "moss" else "fern", 0.02, c=c),
                        translate(0.0, top, 0.0))
    return N.one(f"forest_ground_{variant}_{seed}", m, "tile", footprint=[8.0, 8.0])


def _trail(floor, px):
    """Ground tiles with a trail down the column of tiles centred on x = px."""
    return lambda i, j, x, z: ("forest/ground", "trail" if abs(x - px) < 1 else floor)


PATCHES = ["woodland", "pine_forest", "birch_grove", "redwoods", "clearing", "swamp"]


def _patch_layers(variant, season, density):
    L = scatter.Layer
    s = {"season": season}

    def trees(mix, spacing, cluster=0.4):
        return L("forest/tree", mix, spacing, min(1.0, 0.85 * density), cluster, 0.9, 3, s)

    under = [L("forest/rock", {"boulder": 2, "mossy": 3, "cluster": 1, "slab": 1}, 9.0, 0.5 * density, 0.0, 1.0, 2, s),
             L("forest/debris", {"fallen_log": 2, "stump": 2, "mossy_stump": 1, "branches": 2, "leaf_pile": 1}, 8.0,
               0.5 * density, 0.3, 1.0, 2),
             L("forest/bush", {"round": 3, "berry": 1, "fern": 3, "bramble": 1}, 3.2, 0.5 * density, 0.5, 0.6, 3, s),
             L("forest/plant", {"grass": 4, "wildflowers": 1, "mushrooms": 1, "toadstools": 1}, 1.8,
               min(1.0, 0.6 * density), -0.5, 0.25, 3)]
    if variant == "woodland":
        return [trees({"oak": 3, "maple": 2, "birch": 1, "dead": 0.3}, 6.5)] + under
    if variant == "pine_forest":
        under[2] = L("forest/bush", {"juniper": 2, "fern": 2}, 4.0, 0.35 * density, 0.5, 0.6, 3, s)
        under[3] = L("forest/plant", {"grass": 2, "mushrooms": 1}, 2.5, 0.4 * density, -0.5, 0.25, 3)
        return [trees({"pine": 2, "spruce": 3, "dead": 0.2}, 4.5, 0.3)] + under
    if variant == "birch_grove":
        return [trees({"birch": 6, "sapling": 1}, 4.0, 0.2)] + under
    if variant == "redwoods":
        return [trees({"redwood": 3, "spruce": 1}, 9.0, 0.2)] + under
    if variant == "clearing":
        return [trees({"oak": 2, "maple": 1, "pine": 1, "birch": 1}, 7.0, 0.9)] + under
    if variant == "swamp":
        return [trees({"willow": 3, "dead": 2}, 8.0, 0.6),
                L("forest/plant", {"reeds": 3, "grass": 2}, 2.0, 0.7 * density, 0.0, 0.3, 3)] + under[:2]
    raise ValueError(variant)


def patch(variant="woodland", seed=0, size=32.0, density=1.0, season="summer"):
    """A square of forest ground scattered with the kit, size metres a side
    (rounded to the 8 m ground tiles). clearing: an open glade with a camp
    beside a trail running through on z; swamp: ponds among willows and reeds."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE, round(size / scatter.TILE) * scatter.TILE)
    floor = {"pine_forest": "needles", "redwoods": "needles", "clearing": "grass", "swamp": "moss"}.get(variant,
                                                                                                    "forest_floor")
    if season == "winter":
        floor = "snow"
    keep, paths, extra = [], [], []
    tiles = ("forest/ground", floor)
    trail = None
    if variant == "clearing":
        cols = round(size / scatter.TILE)
        px = 0.0 if cols % 2 else -scatter.TILE / 2               # the trail runs down the middle column of tiles
        camp_at = (px + 5.0, rng.uniform(-3.0, 3.0))
        extra.append((camp("campfire", seed), camp_at, 0.0))
        extra.append((camp("tent", seed), (camp_at[0] + 3.0, camp_at[1] - 2.0), rng.uniform(0, TAU)))
        extra.append((camp("log_seat", seed), camp_at, rng.uniform(0, TAU)))
        keep.append((camp_at[0], camp_at[1], 6.0))
        paths.append(([(px, -size / 2), (px, size / 2)], 3.6))
        if season != "winter":
            trail = _trail(floor, px)
    elif variant == "swamp":
        for k in range(max(1, int(size * size / 600))):
            c = (rng.uniform(-size / 3, size / 3), rng.uniform(-size / 3, size / 3))
            extra.append((water("pond", seed + k), c, rng.uniform(0, TAU)))
            keep.append((c[0], c[1], 5.0))
    layers = _patch_layers(variant, season, density)
    sc = scatter.scatter(layers, size, seed, keep, paths, trail or tiles, f"forest_patch_{variant}_{seed}", LAYOUT, extra)
    sc.meta["season"] = season
    return sc


_LEN = {"length": Param(0.0, 0.0, 30.0, "run length in metres (0: the default)")}
register("forest", "tree", tree, TREES, ("forest", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="oak, birch, maple, willow, blossom, sapling, pine, spruce, redwood, dead; crown sways",
         params=dict(SEASON, height=Param(0.0, 0.0, 60.0, "height in metres (0: from the seed)")))
register("forest", "bush", bush, BUSHES, ("forest", "vegetation"), LAYOUT, clips=bush_clips, params=SEASON)
register("forest", "plant", plant, PLANTS, ("forest", "vegetation"), LAYOUT)
register("forest", "rock", rock, ROCKS, ("forest", "rock"), LAYOUT, params=SEASON)
register("forest", "debris", debris, DEBRIS, ("forest", "prop"), LAYOUT)
register("forest", "camp", camp, CAMP, ("forest", "prop"), LAYOUT, clips=camp_clips, params=_LEN)
register("forest", "water", water, WATERS, ("forest", "water"), LAYOUT, params=_LEN)
register("forest", "ground", ground, GROUNDS, ("forest", "tile"), LAYOUT)
register("forest", "patch", patch, PATCHES, ("forest", "scatter"), LAYOUT,
         doc="scattered woodland, pine forest, birch grove, redwoods, clearing, swamp on 8 m ground tiles",
         params=dict(SEASON, size=Param(32.0, 8.0, 128.0, "side of the square in metres (8 m steps)"),
                     density=Param(1.0, 0.1, 2.0, "more or fewer items than usual")))
