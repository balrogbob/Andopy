"""Humanoid kit (the "alien" atlas): the plants and stones of a world whose
people stand on two legs.

  humanoid/plant  parasol_tree, spiral_tree, lantern_reed, bloom_shrub, fan_fern, puffball
  humanoid/rock   standing_stone, stone_arch, monolith, statue, toppled_head, balanced_stones

Trees with a crown put it on a "crown" part that rocks in the "sway" clip
(the parasol tree's canopy, the spiral tree's tufts, the reeds' lanterns).
The statues are of the world's people: procibattle.humanoid's bodies cut
in stone, holding a stone spear, with a long skull, a crest or horns.
Big things have a box collider. Models stand on y = 0 centred on the
origin; meta has height and footprint (radius). The races and wild things
are procibattle.humanoid. Standard library only.
"""

import math

from .. import assembly as asm
from .. import humanoid as HU
from ..beast import sheet, tube
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N

LAYOUT = "alien"
TAU = 2 * math.pi
PLANTS = ["parasol_tree", "spiral_tree", "lantern_reed", "bloom_shrub", "fan_fern", "puffball"]
ROCKS = ["standing_stone", "stone_arch", "monolith", "statue", "toppled_head", "balanced_stones"]
LEAVES = ["leaf_violet", "leaf_teal", "leaf_violet", "giant_leaf"]
STONES = ["rock_grey", "rock", "stone_carved"]


def _rng(*key):
    return H.rng_for("humanoid", *key)


def _finish(m, collider=None):
    lo, hi = m.world_mesh().bounds()
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    if collider:
        r, h = collider
        asm.box_collider(m, "body", (-r, 0.0, -r), (r, h, r))
    return m


def _at(c, yaw=0.0, tilt=0.0, roll=0.0):
    return compose(translate(*c), rot_y(yaw), rot_x(tilt), rot_z(roll))


# --------------------------------------------------------------------------- plants

def plant(variant="parasol_tree", seed=0, height=0.0):
    """A built plant on y = 0. height 0 picks one from the seed."""
    rng = _rng("plant", variant, seed)
    m = H.model(f"humanoid_{variant}_{seed}", "plant", LAYOUT)
    body, crown = Mesh(), Mesh()
    m.add("body", body)
    pivot, collider = None, None
    leaf = rng.pick(LEAVES)
    with uv_density(1.0):
        if variant == "parasol_tree":  # a pale leaning trunk under one wide flat canopy
            h = height or rng.uniform(5.0, 10.0)
            lean = (rng.uniform(-0.15, 0.15) * h, rng.uniform(-0.15, 0.15) * h)
            top = (lean[0], h * 0.9, lean[1])
            body.merge(tube(N.bent((0.0, 0.0, 0.0), top, (lean[0] * 0.3, lean[1] * 0.3)),
                            [h * 0.06, h * 0.045, h * 0.04, h * 0.035, h * 0.03], "bark_pale", 7))
            r = h * rng.uniform(0.45, 0.65)
            crown.merge(sphere(r, leaf, 3, 12, center=(top[0], h * 0.9, top[2]), stretch=(1.0, 0.16, 1.0)))
            crown.merge(sphere(r * 0.7, leaf, 3, 10, center=(top[0], h * 0.97, top[2]), stretch=(1.0, 0.2, 1.0)))
            pivot, collider = top, (h * 0.06, h)
        elif variant == "spiral_tree":  # a trunk twisting up, tufts on the turns and a bulb on top
            h = height or rng.uniform(4.0, 8.0)
            turns, r = rng.uniform(1.0, 2.0), h * 0.08
            pts = [(math.cos(t * TAU * turns) * r * (1 - t * 0.5), h * t, math.sin(t * TAU * turns) * r * (1 - t * 0.5))
                   for t in [i / 10 for i in range(11)]]
            body.merge(tube(pts, [h * 0.05 * (1 - 0.6 * i / 10) for i in range(11)], "bark_pale", 6))
            for i in range(3, 11, 2):
                p = pts[i]
                crown.merge(sphere(h * (0.12 - 0.006 * i), leaf, 3, 7, center=(p[0] * 2.5, p[1], p[2] * 2.5),
                                   stretch=(1.0, 0.55, 1.0)))
            crown.merge(sphere(h * 0.05, "glow_pod", 3, 6, center=pts[-1]))
            pivot, collider = (0.0, h * 0.3, 0.0), (h * 0.08, h)
        elif variant == "lantern_reed":  # a clump of tall reeds, each hung with a glowing pod
            h = height or rng.uniform(1.2, 2.6)
            for _ in range(rng.randrange(5, 10)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.25) * h
                b = (math.cos(a) * d, 0.0, math.sin(a) * d)
                hh = h * rng.uniform(0.7, 1.0)
                t = (b[0] + math.cos(a) * hh * 0.2, hh, b[2] + math.sin(a) * hh * 0.2)
                body.merge(tube(N.bent(b, t, (0.0, 0.0), 3), [h * 0.015] * 4, "horsetail", 4))
                hang = (t[0] + math.cos(a) * h * 0.06, t[1] - h * 0.08, t[2] + math.sin(a) * h * 0.06)
                crown.merge(tube([t, hang], [h * 0.006, h * 0.006], "horsetail", 3))
                crown.merge(sphere(h * 0.045, "glow_pod", 3, 6, center=hang, stretch=(0.8, 1.2, 0.8)))
            pivot = (0.0, h * 0.2, 0.0)
        elif variant == "bloom_shrub":  # a mound of leaves topped with big flowers
            h = height or rng.uniform(0.6, 1.4)
            for _ in range(rng.randrange(3, 6)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.35) * h
                body.merge(sphere(h * rng.uniform(0.35, 0.5), leaf, 3, 7,
                                  center=(math.cos(a) * d, h * 0.35, math.sin(a) * d), stretch=(1.0, 0.75, 1.0)))
            for _ in range(rng.randrange(3, 7)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.1, 0.45) * h
                c = (math.cos(a) * d, h * rng.uniform(0.6, 0.85), math.sin(a) * d)
                for k in range(5):
                    b = TAU * k / 5
                    tip = (c[0] + math.cos(b) * h * 0.16, c[1] + h * 0.07, c[2] + math.sin(b) * h * 0.16)
                    side = (math.cos(b + 0.6) * h * 0.05, 0.0, math.sin(b + 0.6) * h * 0.05)
                    body.merge(sheet([c, (c[0] + side[0] + (tip[0] - c[0]) * 0.5, c[1] + h * 0.04,
                                          c[2] + side[2] + (tip[2] - c[2]) * 0.5), tip,
                                      (c[0] - side[0] + (tip[0] - c[0]) * 0.5, c[1] + h * 0.04,
                                       c[2] - side[2] + (tip[2] - c[2]) * 0.5)], "petals"))
                body.merge(sphere(h * 0.04, "glow_pod", 2, 5, center=(c[0], c[1] + h * 0.03, c[2])))
        elif variant == "fan_fern":  # broad fronds fanned round a low heart
            h = height or rng.uniform(0.5, 1.3)
            n = rng.randrange(6, 10)
            for k in range(n):
                a = TAU * k / n + rng.uniform(-0.2, 0.2)
                ca, sa = math.cos(a), math.sin(a)
                L = h * rng.uniform(0.8, 1.1)
                root, mid, tip = (0.0, h * 0.1, 0.0), (ca * L * 0.5, h * 0.75, sa * L * 0.5), (ca * L, h * 0.55,
                                                                                              sa * L)
                wx, wz = -sa * L * 0.18, ca * L * 0.18
                body.merge(sheet([root, (mid[0] + wx, mid[1], mid[2] + wz), tip, (mid[0] - wx, mid[1], mid[2] - wz)],
                                 leaf))
            body.merge(sphere(h * 0.12, "bark_pale", 2, 6, center=(0.0, h * 0.08, 0.0)))
        elif variant == "puffball":  # a fat pale stalk under a great round cap, glowing spots
            h = height or rng.uniform(0.8, 2.5)
            body.merge(cylinder(h * 0.12, h * 0.16, h * 0.6, "bark_pale", 8, "y", (0.0, h * 0.3, 0.0)))
            body.merge(sphere(h * 0.36, rng.pick(["leaf_violet", "petals", "leaf_teal"]), 4, 10,
                              center=(0.0, h * 0.72, 0.0), stretch=(1.0, 0.78, 1.0)))
            for k in range(7):
                a, el = TAU * k / 7 + rng.uniform(-0.3, 0.3), rng.uniform(0.2, 1.0)
                p = (math.cos(a) * math.cos(el) * h * 0.355, h * 0.72 + math.sin(el) * h * 0.28,
                     math.sin(a) * math.cos(el) * h * 0.355)
                body.merge(sphere(h * 0.04, "glow_pod", 2, 5, center=p))
            collider = (h * 0.3, h)
        else:
            raise ValueError(f"unknown plant {variant!r}: use one of {PLANTS}")
    if len(crown):
        N.sway(m, crown, pivot or (0.0, 0.0, 0.0))
    return _finish(m, collider)


def plant_clips(variant, seed=0, **params):
    build = lambda: plant(variant, seed, **params)  # noqa: E731
    if variant in ("parasol_tree", "spiral_tree", "lantern_reed"):
        return asm.joint_clips(build, 8, 4, "sway")
    return H.idle(build)


# --------------------------------------------------------------------------- stones and monuments

def _statue_body(rng, h, stone):
    """A humanoid in stone, h metres tall, a spear in its hand: (mesh, the head's mesh in world space)."""
    q = HU.Humanoid(body=rng.pick(["slender", "average", "broad"]), height=h, head=rng.uniform(0.95, 1.25),
                    skin=stone, face=None, hair="bald", nose=True, ears=rng.random() < 0.5)
    mats = dict(wood=stone, edge=stone, fit=stone, leather=stone, armour=stone, ornament=stone, tech="stone")
    m = HU.body(q, "statue", dict(top=stone, bottom=stone, shoes=stone, skirt="robe", skirt_mat=stone,
                                  extras=[("cape", stone)]), "spear", culture=mats, seed=rng.randrange(1 << 20))
    part = rng.pick([HU.cranium, HU.crest, HU.head_horns, HU.ear_fins])
    part(m, 1.0, stone, {"skin": stone, "horn_mat": stone})
    head = Mesh().merge(m.parts["head"].mesh).transformed(m.world_matrix("head"))
    return m.world_mesh(), head


def rock(variant="standing_stone", seed=0):
    """Stones and monuments of a humanoid world on y = 0."""
    rng = _rng("rock", variant, seed)
    body = Mesh()
    collider = None
    with uv_density(1.0):
        if variant == "standing_stone":  # one to three tall carved stones, leaning a little
            for k in range(rng.randrange(1, 4)):
                h = rng.uniform(2.0, 4.5)
                a, d = rng.uniform(0, TAU), (0.0 if k == 0 else rng.uniform(1.2, 2.5))
                c = (math.cos(a) * d, h * 0.45, math.sin(a) * d)
                body.merge(box(h * 0.32, h, h * 0.16, {"default": "stone_carved", "top": "rock_grey"}, top=(0.8, 0.85))
                           .transformed(_at(c, rng.uniform(0, TAU), rng.uniform(-0.08, 0.08),
                                            rng.uniform(-0.08, 0.08))))
            collider = (2.0, 4.0)
        elif variant == "stone_arch":  # two pillars and a curved lintel of blocks
            w, h = rng.uniform(3.0, 5.0), rng.uniform(3.5, 6.0)
            t = w * 0.18
            for s in (-1, 1):
                body.merge(box(t, h, t, {"default": "stone_carved", "top": "rock_grey"},
                               center=(s * w / 2, h / 2, 0.0)))
            n = 7
            for k in range(n):
                a0 = math.pi * k / n
                c = (-math.cos(a0 + math.pi / n / 2) * w / 2, h + math.sin(a0 + math.pi / n / 2) * w * 0.3, 0.0)
                body.merge(box(w * 0.48 / n * 2.2, t * 0.8, t * 1.05, "rock_grey")
                           .transformed(_at(c, 0.0, 0.0, -(a0 + math.pi / n / 2) + math.pi / 2)))
            collider = (w / 2 + t, h + w * 0.3)
        elif variant == "monolith":  # a tall black slab, a line of light down its face
            h = rng.uniform(5.0, 9.0)
            body.merge(box(h * 0.28, h, h * 0.07, {"default": "obsidian", "front": "stone_carved",
                                                   "back": "stone_carved"}, center=(0.0, h / 2 - 0.1, 0.0)))
            body.merge(box(h * 0.03, h * 0.7, h * 0.075, rng.pick(HU.GLOWS), center=(0.0, h * 0.45, 0.0)))
            body.merge(cylinder(h * 0.3, h * 0.34, h * 0.06, "rock_grey", 8, "y", (0.0, h * 0.02, 0.0)))
            collider = (h * 0.15, h)
        elif variant == "statue":  # one of the people in stone, on a plinth, a stone spear in hand
            stone = rng.pick(["rock_grey", "rock", "bone"])
            p = rng.uniform(0.8, 1.6)
            h = rng.uniform(4.0, 8.0)
            mesh, _ = _statue_body(rng, h, stone)
            body.merge(box(h * 0.4, p, h * 0.3, {"default": "stone_carved", "top": "rock_grey"},
                           center=(0.0, p / 2, 0.0)))
            body.merge(mesh.transformed(translate(0.0, p, 0.0)))
            collider = (h * 0.22, h + p)
        elif variant == "toppled_head":  # the head of a fallen statue, on its cheek and sunk in the ground
            stone = rng.pick(["rock_grey", "rock", "bone"])
            h = rng.uniform(28.0, 45.0)
            _, head = _statue_body(rng, h, stone)
            (x0, y0, z0), (x1, y1, z1) = head.bounds()
            cx, cy, cz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
            r = (y1 - y0) / 2
            body.merge(head.transformed(compose(translate(0.0, r * 0.55, 0.0), rot_y(rng.uniform(0, TAU)),
                                                rot_z(rng.choice([-1, 1]) * 1.35), translate(-cx, -cy, -cz))))
            collider = (r, r * 1.3)
        elif variant == "balanced_stones":  # flat stones stacked high, each a little askew
            y = 0.0
            s = rng.uniform(1.5, 2.6)
            for k in range(rng.randrange(3, 6)):
                hh = s * rng.uniform(0.3, 0.5)
                body.merge(sphere(s * 0.6, rng.pick(STONES[:2]), 3, 8, center=(rng.uniform(-0.1, 0.1) * s, y + hh / 2,
                                                                                rng.uniform(-0.1, 0.1) * s),
                                  stretch=(1.0, hh / (s * 1.2), rng.uniform(0.7, 1.0))))
                y += hh * 0.9
                s *= rng.uniform(0.7, 0.9)
            collider = (1.0, y)
        else:
            raise ValueError(f"unknown rock {variant!r}: use one of {ROCKS}")
    return _finish(H.one(f"humanoid_{variant}_{seed}", body, "rock", LAYOUT), collider)


HEIGHT = {"height": Param(0.0, 0.0, 20.0, "metres (0: from the seed)")}
register("humanoid", "plant", plant, PLANTS, ("humanoid", "vegetation"), LAYOUT, clips=plant_clips, params=HEIGHT,
         doc="parasol trees, spiral trees, lantern reeds, bloom shrubs, fan ferns and puffballs")
register("humanoid", "rock", rock, ROCKS, ("humanoid", "rock"), LAYOUT,
         doc="standing stones, stone arches, monoliths, statues, a toppled head and balanced stones")
