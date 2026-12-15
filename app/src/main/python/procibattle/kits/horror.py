"""Horror kit (the "alien" atlas): what grows and stands on a horror world.

  horror/plant  eye_stalk, tendril_bush, vein_tree, pod_cluster, spore_stalk, maw_bloom, flesh_mound
  horror/rock   boulder, bone_spire, ribbed_pillar, monolith, egg_cluster, husk

Plants with a crown put it on a "crown" part that rocks in the "sway" clip
(stalks of eyes, the vein tree's canopy, the spore stalk's cap). Big things
have a box collider. Models stand on y = 0 centred on the origin; meta has
height and footprint (radius). The races and animals are procibattle.horror.
Standard library only.
"""

import math

from .. import assembly as asm
from ..beast import eye, tube
from ..mesh import Mesh, sphere, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N

LAYOUT = "alien"
TAU = 2 * math.pi
PLANTS = ["eye_stalk", "tendril_bush", "vein_tree", "pod_cluster", "spore_stalk", "maw_bloom", "flesh_mound"]
ROCKS = ["boulder", "bone_spire", "ribbed_pillar", "monolith", "egg_cluster", "husk"]
EYES = ["eye_milky", "eye_void", "eye_red", "eye_yellow", "eye_glow"]


def _rng(*key):
    return H.rng_for("horror", *key)


def _finish(m, collider=None):
    lo, hi = m.world_mesh().bounds()
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    if collider:
        r, h = collider
        asm.box_collider(m, "body", (-r, 0.0, -r), (r, h, r))
    return m


def _stalk(rng, base, h, r, mat, lean=0.25):
    a = rng.uniform(0, TAU)
    top = (base[0] + math.cos(a) * h * lean, base[1] + h, base[2] + math.sin(a) * h * lean)
    pts = N.bent(base, top, (rng.uniform(-0.2, 0.2) * h, rng.uniform(-0.2, 0.2) * h))
    return tube(pts, [r * (1 - 0.6 * i / (len(pts) - 1)) for i in range(len(pts))], mat, 6), top


def _eyeball(top, r, mat, look=(0.0, 0.2, 1.0)):
    m = sphere(r, "flesh_pale", 3, 7, center=top)
    m.merge(eye((top[0] + look[0] * r * 0.8, top[1] + look[1] * r * 0.8, top[2] + look[2] * r * 0.8), look, r * 0.8,
                mat))
    return m


# --------------------------------------------------------------------------- plants

def plant(variant="eye_stalk", seed=0, height=0.0):
    """A horror plant on y = 0. height 0 picks one from the seed."""
    rng = _rng("plant", variant, seed)
    m = H.model(f"horror_{variant}_{seed}", "plant", LAYOUT)
    body, crown = Mesh(), Mesh()
    m.add("body", body)
    pivot, collider = None, None
    with uv_density(1.0):
        if variant == "eye_stalk":  # a clump of fleshy stalks, each ending in an eye that watches
            h = height or rng.uniform(0.8, 2.2)
            body.merge(N.blob((0.0, 0.05, 0.0), h * 0.25, "flesh_bruise", rng, (1.0, 0.5, 1.0), 0.25))
            for _ in range(rng.randrange(3, 8)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.2) * h
                sh = h * rng.uniform(0.55, 1.0)
                stem, top = _stalk(rng, (math.cos(a) * d, 0.0, math.sin(a) * d), sh, 0.035 * h, "tendril")
                body.merge(stem)
                look = (math.cos(a), rng.uniform(-0.1, 0.4), math.sin(a))
                crown.merge(_eyeball(top, 0.07 * h * rng.uniform(0.8, 1.3), rng.pick(EYES), look))
            pivot = (0.0, h * 0.4, 0.0)
        elif variant == "tendril_bush":  # tentacles rising out of the ground and curling over
            h = height or rng.uniform(0.6, 1.6)
            for _ in range(rng.randrange(6, 12)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.3) * h
                b = (math.cos(a) * d, 0.0, math.sin(a) * d)
                c = rng.uniform(0, TAU)
                sh = h * rng.uniform(0.6, 1.0)
                pts = [b, (b[0], sh * 0.5, b[2]),
                       (b[0] + math.cos(c) * sh * 0.2, sh * 0.9, b[2] + math.sin(c) * sh * 0.2),
                       (b[0] + math.cos(c) * sh * 0.4, sh * 0.85, b[2] + math.sin(c) * sh * 0.4),
                       (b[0] + math.cos(c) * sh * 0.45, sh * 0.65, b[2] + math.sin(c) * sh * 0.45)]
                r = 0.04 * h
                body.merge(tube(pts, [r, r * 0.8, r * 0.55, r * 0.3, r * 0.05], "tendril", 5))
        elif variant == "vein_tree":  # a trunk of sinew forking into veined, branching tubes, a canopy of membrane
            h = height or rng.uniform(4.0, 9.0)
            r = 0.16 * h / 6
            tm, top = N.trunk(h * 0.6, r * 1.4, r, rng, "sinew", 0.1, 4, 7, flare=0.5)
            body.merge(tm)
            for k in range(rng.randrange(4, 7)):
                a = TAU * k / 5 + rng.uniform(-0.3, 0.3)
                L = h * rng.uniform(0.3, 0.45)
                mid = (top[0] + math.cos(a) * L * 0.5, top[1] + L * 0.5, top[2] + math.sin(a) * L * 0.5)
                tip = (top[0] + math.cos(a) * L, top[1] + L * 0.45, top[2] + math.sin(a) * L)
                crown.merge(tube([top, mid, tip], [r * 0.7, r * 0.45, r * 0.15], "veined", 6))
                crown.merge(N.blob(tip, h * 0.09, "membrane_dark", rng, (1.3, 0.5, 1.3), 0.3))
                if rng.random() < 0.5:  # a pod hanging from the branch
                    crown.merge(sphere(h * 0.035, "pustule", 3, 6, center=(tip[0], tip[1] - h * 0.07, tip[2]),
                                       stretch=(1.0, 1.4, 1.0)))
            pivot, collider = top, (r * 1.4, h * 0.6)
        elif variant == "pod_cluster":  # swollen sacs with something moving inside, glowing at the seams
            h = height or rng.uniform(0.5, 1.4)
            for _ in range(rng.randrange(3, 7)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.3, 0.9) * h
                s = h * rng.uniform(0.18, 0.32)
                c = (math.cos(a) * d, s * 0.8, math.sin(a) * d)
                body.merge(sphere(s, rng.pick(["flesh_pale", "veined", "flesh_bruise"]), 4, 8, center=c,
                                  stretch=(1.0, 1.4, 1.0)))
                body.merge(sphere(s * 0.35, rng.pick(["ichor_green", "ichor_violet"]), 3, 6,
                                  center=(c[0], c[1] + s * 1.2, c[2])))
            collider = (h * 0.6, h)
        elif variant == "spore_stalk":  # a tall, ribbed stalk under a drooping, spotted cap
            h = height or rng.uniform(1.5, 4.0)
            stem, top = _stalk(rng, (0.0, 0.0, 0.0), h, 0.06 * h, "ribbed_tube", 0.1)
            body.merge(stem)
            crown.merge(sphere(h * 0.22, "spore_cap", 4, 9, center=(top[0], top[1], top[2]), stretch=(1.0, 0.45, 1.0)))
            for k in range(8):  # gills hanging below the cap
                a = TAU * k / 8
                b = (top[0] + math.cos(a) * h * 0.16, top[1] - h * 0.04, top[2] + math.sin(a) * h * 0.16)
                crown.merge(tube([b, (b[0], b[1] - h * 0.12, b[2])], [h * 0.012, h * 0.004], "tendril", 4))
            pivot, collider = top, (0.06 * h, h * 0.8)
        elif variant == "maw_bloom":  # petals of flesh round a mouth of teeth
            h = height or rng.uniform(0.6, 1.4)
            stem, top = _stalk(rng, (0.0, 0.0, 0.0), h * 0.6, 0.05 * h, "sinew", 0.1)
            body.merge(stem)
            crown.merge(sphere(h * 0.12, "teeth", 3, 8, center=top, stretch=(1.0, 0.5, 1.0)))
            n = rng.randrange(5, 8)
            for k in range(n):
                a = TAU * k / n
                tip = (top[0] + math.cos(a) * h * 0.35, top[1] + h * 0.25, top[2] + math.sin(a) * h * 0.35)
                mid = ((top[0] + tip[0]) / 2, top[1] + h * 0.18, (top[2] + tip[2]) / 2)
                N.strip([top, mid, tip], [h * 0.05, h * 0.16, 0.0], "flesh_red", m=crown)
            pivot = top
        elif variant == "flesh_mound":  # a heap of something alive, blistered, with eyes half open
            h = height or rng.uniform(0.4, 1.2)
            body.merge(N.blob((0.0, h * 0.2, 0.0), h * 1.4, rng.pick(["flesh_red", "flesh_bruise", "veined"]), rng,
                              (1.0, 0.45, 1.0), 0.3))
            for _ in range(rng.randrange(3, 9)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.2, 0.9) * h
                y = h * 0.2 + h * 0.63 * math.sqrt(max(0.0, 1 - (d / (h * 1.4)) ** 2)) + h * 0.02
                p = (math.cos(a) * d, y, math.sin(a) * d)
                if rng.random() < 0.5:
                    body.merge(eye(p, (math.cos(a) * 0.5, 1.0, math.sin(a) * 0.5), h * 0.12, rng.pick(EYES)))
                else:
                    body.merge(sphere(h * 0.08, "pustule", 3, 6, center=p))
        else:
            raise ValueError(f"unknown plant {variant!r}: use one of {PLANTS}")
    if len(crown):
        N.sway(m, crown, pivot or (0.0, 0.0, 0.0))
    return _finish(m, collider)


def plant_clips(variant, seed=0, **params):
    build = lambda: plant(variant, seed, **params)  # noqa: E731
    if variant in ("eye_stalk", "vein_tree", "spore_stalk", "maw_bloom"):
        return asm.joint_clips(build, 8, 4, "sway")
    return H.idle(build)


# --------------------------------------------------------------------------- rocks and remains

def rock(variant="boulder", seed=0):
    """Stone, bone and grown structures."""
    rng = _rng("rock", variant, seed)
    body = Mesh()
    collider = None
    with uv_density(1.0):
        if variant == "boulder":
            s = rng.uniform(0.8, 2.5)
            body.merge(N.rock(rng, s, rng.pick(["obsidian", "basalt", "rock_dark"]), 0.7, 0.3, 0.05, 4, 8))
            collider = (s * 0.7, s * 0.8)
        elif variant == "bone_spire":  # a curved spine of bone rising out of the ground, vertebrae and all
            h = rng.uniform(3.0, 8.0)
            a = rng.uniform(0, TAU)
            pts = [(math.cos(a) * h * 0.25 * (i / 6) ** 2, h * i / 6, math.sin(a) * h * 0.25 * (i / 6) ** 2)
                   for i in range(7)]
            body.merge(tube(pts, [h * 0.08 * (1 - i / 7) + 0.03 for i in range(7)], "bone", 6))
            for p in pts[1:-1]:
                body.merge(sphere(h * 0.05, "biomech_bone", 3, 6, center=p, stretch=(1.6, 0.6, 1.6)))
            collider = (h * 0.1, h)
        elif variant == "ribbed_pillar":  # a column grown like a hose and a backbone, tubes coiling up it
            h = rng.uniform(4.0, 10.0)
            r = h * 0.07
            body.merge(tube([(0.0, -0.1, 0.0), (0.0, h * 0.5, 0.0), (0.0, h, 0.0)], [r * 1.3, r, r * 0.8],
                            "biomech_black", 8))
            for k in range(2):
                pts = [(math.cos(t + k * math.pi) * r * 1.15, h * t / (3 * TAU), math.sin(t + k * math.pi) * r * 1.15)
                       for t in [i * 0.6 for i in range(int(3 * TAU / 0.6) + 1)]]
                body.merge(tube(pts, [r * 0.22] * len(pts), "ribbed_tube", 5))
            body.merge(sphere(r * 1.3, "biomech_bone", 4, 8, center=(0.0, h, 0.0), stretch=(1.0, 0.6, 1.0)))
            collider = (r * 1.4, h)
        elif variant == "monolith":  # a black slab of grown machinery, glowing ichor running down its grooves
            h = rng.uniform(3.0, 7.0)
            w = h * 0.3
            body.merge(tube([(0.0, -0.1, 0.0), (0.0, h * 0.55, 0.0), (0.0, h, 0.0)], [(w, w * 0.4), (w * 0.9, w * 0.35),
                                                                                    (w * 0.2, w * 0.1)],
                            "biomech_oil", 4))
            for k in (-1, 1):
                body.merge(tube([(k * w * 0.3, h * 0.05, w * 0.36), (k * w * 0.25, h * 0.6, w * 0.32)],
                                [w * 0.05, w * 0.04], rng.pick(["ichor_green", "ichor_violet"]), 4))
            collider = (w, h)
        elif variant == "egg_cluster":  # leathery eggs, some split open
            for _ in range(rng.randrange(4, 9)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.8)
                s = rng.uniform(0.25, 0.45)
                c = (math.cos(a) * d, s * 1.1, math.sin(a) * d)
                body.merge(sphere(s, "veined", 4, 8, center=c, stretch=(1.0, 1.4, 1.0)))
                if rng.random() < 0.35:
                    body.merge(sphere(s * 0.5, "ichor_green", 3, 6, center=(c[0], c[1] + s * 1.2, c[2]),
                                      stretch=(1.0, 0.4, 1.0)))
            body.merge(N.blob((0.0, 0.0, 0.0), 1.1, "membrane_dark", rng, (1.0, 0.2, 1.0), 0.3))
        elif variant == "husk":  # the shed, hollow shell of something huge: ribs over a cave of a body
            n = rng.randrange(6, 10)
            s = rng.uniform(2.0, 4.0)
            for k in range(n):
                z = (k - n / 2) * 0.35 * s
                for sd in (1, -1):
                    pts = [(sd * 0.1 * s, 1.5 * s, z), (sd * 0.9 * s, 1.2 * s, z + 0.1 * s), (sd * 1.2 * s, 0.4 * s, z),
                           (sd * 1.0 * s, -0.1, z - 0.1 * s)]
                    body.merge(tube(pts, [0.09 * s, 0.08 * s, 0.07 * s, 0.05 * s], "biomech_bone", 5))
            body.merge(tube([(0.0, 1.5 * s, -n * 0.2 * s), (0.0, 1.55 * s, 0.0), (0.0, 1.4 * s, n * 0.2 * s)],
                            [0.15 * s, 0.17 * s, 0.12 * s], "biomech_black", 7))
            body.merge(sphere(0.7 * s, "biomech_black", 4, 8, center=(0.0, 1.0 * s, n * 0.22 * s),
                              stretch=(0.8, 0.7, 1.5)))
            collider = (1.2 * s, 1.6 * s)
        else:
            raise ValueError(f"unknown rock {variant!r}: use one of {ROCKS}")
    return _finish(H.one(f"horror_{variant}_{seed}", body, "rock", LAYOUT), collider)


HEIGHT = {"height": Param(0.0, 0.0, 20.0, "metres (0: from the seed)")}
register("horror", "plant", plant, PLANTS, ("horror", "vegetation"), LAYOUT, clips=plant_clips, params=HEIGHT,
         doc="stalks of eyes, tendril bushes, vein trees, pods, spore stalks, maw blooms, mounds of flesh")
register("horror", "rock", rock, ROCKS, ("horror", "rock"), LAYOUT,
         doc="boulders, bone spires, ribbed pillars, ichor monoliths, egg clusters and the husks of huge things")
