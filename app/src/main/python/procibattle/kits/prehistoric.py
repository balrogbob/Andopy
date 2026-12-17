"""Prehistoric kit (the "alien" atlas): the plants, rocks and minerals of a
prehistoric world, and the nests and old bones its animals leave about.

  prehistoric/plant    fern, tree_fern, cycad, horsetail, scale_tree, conifer, giant_leaf, moss_mound
  prehistoric/rock     boulder, outcrop, spire, scree, slab
  prehistoric/mineral  iron, copper, gold, amber, sulfur, obsidian, quartz, crystal
  prehistoric/nest     ground_nest, mound_nest, hatched
  prehistoric/fossil   skull, ribcage, spine, bones

Plants with a crown put it on a "crown" part that rocks in the "sway"
clip. Trees, big rocks and minerals have a box collider. A mineral
deposit's meta names its resource and how much it holds (meta["resource"],
meta["amount"]) for a game that mines. Models stand on y = 0 centred on the
origin; meta has height and footprint (radius). Standard library only.
"""

import math

from .. import assembly as asm
from ..mesh import Mesh, cylinder, rot_x, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N

LAYOUT = "alien"
TAU = 2 * math.pi
PLANTS = ["fern", "tree_fern", "cycad", "horsetail", "scale_tree", "conifer", "giant_leaf", "moss_mound"]
ROCKS = ["boulder", "outcrop", "spire", "scree", "slab"]
MINERALS = {  # resource: (vein material, host rock, shards material or None, amount range)
    "iron": ("ore_iron", "rock_dark", None, (40, 120)),
    "copper": ("ore_copper", "rock", None, (30, 90)),
    "gold": ("ore_gold", "rock_grey", None, (5, 25)),
    "amber": ("amber", "rock", "amber", (8, 30)),
    "sulfur": ("sulfur", "rock_grey", None, (20, 60)),
    "obsidian": ("obsidian", "basalt", "obsidian", (20, 70)),
    "quartz": ("quartz", "rock", "quartz", (15, 50)),
    "crystal": ("crystal_glow", "rock_dark", "crystal_glow", (5, 20)),
}
NESTS = ["ground_nest", "mound_nest", "hatched"]
FOSSILS = ["skull", "ribcage", "spine", "bones"]


def _rng(*key):
    return H.rng_for("prehistoric", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _finish(m, collider=None):
    lo, hi = m.world_mesh().bounds()
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    if collider:
        r, h = collider
        asm.box_collider(m, "body", (-r, 0.0, -r), (r, h, r))
    return m


# --------------------------------------------------------------------------- plants

def _frond(base, heading, length, rise, droop, width, mat, m, segs=6):
    """An arching frond: a rib with leaflets either side, narrowing to the tip."""
    path = N.arc(base, heading, length, rise, droop, segs)
    path = [(x, max(y, 0.03), z) for x, y, z in path]  # drooping tips rest on the ground
    widths = [width * (0.5 + 0.5 * math.sin(math.pi * min(1.0, 0.15 + i / segs))) * (1 - i / (segs + 1))
              for i in range(segs + 1)]
    widths[-1] = 0.0
    return N.strip(path, widths, mat, m=m)


def _crown_of_fronds(rng, top, n, length, width, mats, m, rise=0.35, droop=0.8):
    for k in range(n):
        a = TAU * k / n + rng.uniform(-0.25, 0.25)
        L = length * rng.uniform(0.8, 1.15)
        _frond(top, a, L, L * rise * rng.uniform(0.7, 1.2), L * droop * rng.uniform(0.7, 1.2),
               width * rng.uniform(0.85, 1.15), rng.pick(mats), m)


def plant(variant="fern", seed=0, height=0.0):
    """A prehistoric plant on y = 0. height 0 picks one from the seed."""
    rng = _rng("plant", variant, seed)
    m = _model(f"prehistoric_{variant}_{seed}", "plant")
    body, crown = Mesh(), Mesh()
    m.add("body", body)
    pivot, collider = None, None
    with uv_density(1.0):
        if variant == "fern":
            h = height or rng.uniform(0.6, 1.3)
            _crown_of_fronds(rng, (0.0, 0.05, 0.0), rng.randrange(7, 12), h * 1.3, h * 0.35, ["fern", "frond_dark"],
                             body, rise=0.9, droop=0.9)
        elif variant == "tree_fern":
            h = height or rng.uniform(3.0, 6.5)
            r = 0.13 * (h / 4.5) ** 0.5
            tm, top = N.trunk(h, r * 1.3, r, rng, "treefern_bark", 0.1, 4, 7, flare=0.4)
            body.merge(tm)
            _crown_of_fronds(rng, top, rng.randrange(9, 14), h * 0.5, h * 0.12, ["fern", "frond_dark"], crown,
                             rise=0.45, droop=0.9)
            pivot, collider = top, (r * 1.3, h * 0.6)
        elif variant == "cycad":
            h = height or rng.uniform(0.8, 2.2)
            r = 0.22 * (h / 1.5) ** 0.5
            tm, top = N.trunk(h * 0.55, r, r * 0.85, rng, "cycad_trunk", 0.05, 3, 8, flare=0.2)
            body.merge(tm)
            n = rng.randrange(12, 18)
            for k in range(n):  # stiff, straight leaves in a rosette
                a = TAU * k / n + rng.uniform(-0.15, 0.15)
                L = h * rng.uniform(0.7, 0.95)
                up = rng.uniform(0.3, 0.9)
                tip = (top[0] + math.cos(a) * L * math.cos(up), top[1] + L * math.sin(up),
                       top[2] + math.sin(a) * L * math.cos(up))
                N.strip([top, ((top[0] + tip[0]) / 2, (top[1] + tip[1]) / 2 + 0.03, (top[2] + tip[2]) / 2), tip],
                        [h * 0.12, h * 0.14, 0.0], "cycad_leaf", m=crown)
            if rng.random() < 0.5:  # a cone in the middle
                crown.merge(sphere(r * 0.55, "scales_ochre", 4, 7, center=(top[0], top[1] + r * 0.4, top[2]),
                                   stretch=(1.0, 1.5, 1.0)))
            pivot, collider = top, (r, h * 0.5)
        elif variant == "horsetail":
            h = height or rng.uniform(1.0, 2.8)
            for _ in range(rng.randrange(6, 12)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.45) * h ** 0.5
                c = (math.cos(a) * d, 0.0, math.sin(a) * d)
                sh = h * rng.uniform(0.6, 1.0)
                r = 0.025 * h ** 0.5
                stem = N.limb(N.bent(c, (c[0], sh, c[2]), (rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1))),
                              [r, r * 0.9, r * 0.8, r * 0.6, r * 0.3], "horsetail", 5)
                body.merge(stem)
                for j in range(1, 6):  # whorls of thin needles at the joints
                    y = sh * j / 6.5
                    for q in range(6):
                        b = TAU * q / 6 + j
                        body.merge(N.blade((c[0], y, c[2]), sh * 0.04, 0.012, 1.2, b, "horsetail"))
                body.merge(sphere(r * 1.6, "cycad_trunk", 3, 5, center=(c[0], sh, c[2]), stretch=(1.0, 2.0, 1.0)))
        elif variant == "scale_tree":
            h = height or rng.uniform(12.0, 22.0)
            r = 0.35 * h / 16
            tm, top = N.trunk(h, r * 1.2, r * 0.7, rng, "scale_bark", 0.03, 5, 8, flare=0.35)
            body.merge(tm)
            tips = []
            for k in range(rng.randrange(2, 4)):  # the crown forks twice into tufted branches
                a = TAU * k / 3 + rng.uniform(-0.4, 0.4)
                mid = (top[0] + math.cos(a) * h * 0.08, top[1] + h * 0.06, top[2] + math.sin(a) * h * 0.08)
                body.merge(N.limb([top, mid], [r * 0.7, r * 0.5], "scale_bark", 6))
                for s in (-0.5, 0.5):
                    tip = (mid[0] + math.cos(a + s) * h * 0.08, mid[1] + h * 0.05, mid[2] + math.sin(a + s) * h * 0.08)
                    body.merge(N.limb([mid, tip], [r * 0.45, r * 0.3], "scale_bark", 5))
                    tips.append(tip)
            for t in tips:
                crown.merge(N.blob(t, h * 0.07, "frond_dark", rng, (1.0, 1.3, 1.0), 0.3))
                crown.merge(N.tuft(rng, 12, h * 0.08, h * 0.03, "frond_dark", w=h * 0.006, lean=0.6, c=(t[0], t[2]))
                            .transformed(translate(0.0, t[1], 0.0)))
            pivot, collider = top, (r * 1.2, h * 0.7)
        elif variant == "conifer":
            h = height or rng.uniform(14.0, 26.0)
            r = 0.4 * h / 20
            tm, top = N.trunk(h, r * 1.2, r * 0.4, rng, "bark_dark", 0.02, 5, 8, flare=0.3)
            body.merge(tm)
            for k in range(rng.randrange(10, 16)):  # level branches high up, tufts at their ends: an umbrella
                y = h * rng.uniform(0.62, 0.95)
                a = rng.uniform(0, TAU)
                L = h * 0.2 * (1.15 - (y / h - 0.62) * 1.6)
                tip = (math.cos(a) * L, y + L * 0.15, math.sin(a) * L)
                body.merge(N.limb([(0.0, y, 0.0), tip], [r * 0.3, r * 0.15], "bark_dark", 5))
                crown.merge(N.blob(tip, h * 0.06, "frond_dark", rng, (1.4, 0.55, 1.4), 0.25))
            crown.merge(N.blob(top, h * 0.07, "frond_dark", rng, (1.2, 0.7, 1.2), 0.25))
            pivot, collider = (0.0, h * 0.62, 0.0), (r * 1.2, h * 0.6)
        elif variant == "giant_leaf":
            h = height or rng.uniform(1.0, 2.2)
            for k in range(rng.randrange(4, 8)):
                a = rng.uniform(0, TAU)
                L = h * rng.uniform(0.8, 1.2)
                path = N.arc((0.0, 0.0, 0.0), a, L * 0.7, L * 0.9, L * 0.35, 6)
                body.merge(N.limb(path[:3], [0.03 * h, 0.025 * h, 0.02 * h], "horsetail", 4))
                widths = [0.0, h * 0.15, h * 0.42, h * 0.5, h * 0.42, h * 0.25, 0.0]
                N.strip(path, widths, "giant_leaf", m=body)
        elif variant == "moss_mound":
            h = height or rng.uniform(0.3, 0.7)
            body.merge(N.blob((0.0, h * 0.1, 0.0), h * 2.0, "moss", rng, (1.0, 0.4, 1.0), 0.25))
            for _ in range(rng.randrange(2, 5)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.5, 1.3) * h * 1.5
                _crown_of_fronds(rng, (math.cos(a) * d, h * 0.3, math.sin(a) * d), rng.randrange(4, 7), h * 1.1,
                                 h * 0.3, ["fern"], body, rise=0.8, droop=0.9)
        else:
            raise ValueError(f"unknown plant {variant!r}: use one of {PLANTS}")
    if len(crown):
        N.sway(m, crown, pivot)
    return _finish(m, collider)


def plant_clips(variant, seed=0, **params):
    build = lambda: plant(variant, seed, **params)  # noqa: E731
    if variant in ("tree_fern", "cycad", "scale_tree", "conifer"):
        return asm.joint_clips(build, 8, 4, "sway")
    return H.idle(build)


# --------------------------------------------------------------------------- rocks

def _boulder(rng, size, mat, c=(0.0, 0.0), flat=0.75):
    return N.rock(rng, size, mat, flat, 0.25, 0.05, 4, 8, c=c)


def rock(variant="boulder", seed=0):
    """Rocks of a young, rough world: boulders, outcrops of stacked blocks,
    tall spires, scree and flat slabs, some with moss."""
    rng = _rng("rock", variant, seed)
    body = Mesh()
    mats = ["rock", "rock_grey", "rock_dark"]
    with uv_density(1.0):
        if variant == "boulder":
            size = rng.uniform(1.2, 3.0)
            body.merge(_boulder(rng, size, rng.pick(mats)))
            if rng.random() < 0.5:
                body.merge(N.blob((0.0, body.bounds()[1][1] - size * 0.2, 0.0), size * 0.5, "moss", rng,
                                  (1.0, 0.3, 1.0), 0.1))
        elif variant == "outcrop":
            big = rng.uniform(2.0, 3.5)
            mat = rng.pick(mats)
            for i in range(rng.randrange(4, 8)):
                a, r = rng.uniform(0, TAU), big * rng.uniform(0.0, 0.9) * (1 if i else 0)
                body.merge(_boulder(rng, big * rng.uniform(0.6, 1.1), mat, (math.cos(a) * r, math.sin(a) * r),
                                    rng.uniform(0.6, 1.4)))
        elif variant == "spire":
            h = rng.uniform(5.0, 12.0)
            mat = rng.pick(mats)
            w = h * 0.18
            y = 0.0
            while y < h:  # stacked, shrinking lumps
                s = w * (1.0 - 0.6 * y / h) * rng.uniform(0.85, 1.15)
                body.merge(N.blob((rng.uniform(-0.1, 0.1) * w, y + s * 0.5, rng.uniform(-0.1, 0.1) * w), s, mat, rng,
                                  (1.0, 1.1, 1.0), 0.2))
                y += s * 0.75
        elif variant == "scree":
            for _ in range(rng.randrange(10, 18)):
                a, r = rng.uniform(0, TAU), rng.uniform(0, 2.2)
                body.merge(_boulder(rng, rng.uniform(0.2, 0.7), rng.pick(mats), (math.cos(a) * r, math.sin(a) * r),
                                    0.6))
        elif variant == "slab":
            size = rng.uniform(2.0, 4.0)
            body.merge(N.rock(rng, size, rng.pick(mats), 0.22, 0.12, 0.05, 3, 7))
            if rng.random() < 0.6:
                body.merge(N.blob((0.0, body.bounds()[1][1], 0.0), size * 0.35, "lichen", rng, (1.0, 0.15, 1.0), 0.1))
        else:
            raise ValueError(f"unknown rock {variant!r}: use one of {ROCKS}")
    m = H.one(f"prehistoric_rock_{variant}_{seed}", body, "rock", LAYOUT)
    lo, hi = body.bounds()
    if variant != "scree":
        asm.box_collider(m, "body", (lo[0] * 0.85, 0.0, lo[2] * 0.85), (hi[0] * 0.85, hi[1], hi[2] * 0.85))
    return _finish(m)


# --------------------------------------------------------------------------- minerals

def mineral(variant="iron", seed=0):
    """A deposit to mine: a rock knot run through with ore, and for amber,
    obsidian, quartz and crystal, shards or lumps of it sticking out."""
    vein, host, shard, (lo_amt, hi_amt) = MINERALS[variant]
    rng = _rng("mineral", variant, seed)
    body = Mesh()
    with uv_density(1.0):
        size = rng.uniform(1.4, 2.6)
        rock_mesh = _boulder(rng, size, host, flat=0.7)
        # veins: every third face of the rock in the ore instead
        rock_mesh.tris = [t[:6] + (vein,) if i % 3 == 0 else t for i, t in enumerate(rock_mesh.tris)]
        body.merge(rock_mesh)
        top = rock_mesh.bounds()[1][1]
        if shard == "amber":
            for _ in range(rng.randrange(3, 6)):
                a = rng.uniform(0, TAU)
                d = size * rng.uniform(0.15, 0.4)
                body.merge(sphere(size * rng.uniform(0.08, 0.15), "amber", 3, 6,
                                  center=(math.cos(a) * d, top * rng.uniform(0.6, 0.95), math.sin(a) * d),
                                  stretch=(1.0, 0.8, 1.0)))
        elif shard:
            for _ in range(rng.randrange(4, 9)):
                a = rng.uniform(0, TAU)
                d = size * rng.uniform(0.0, 0.3)
                L = size * rng.uniform(0.6, 1.1)
                r = L * 0.13
                s = cylinder(r, r * 0.15, L, shard, 6, "y", (0.0, L / 2, 0.0), cap_mats=(shard, shard))
                s = s.transformed(translate(math.cos(a) * d, top * rng.uniform(0.6, 0.8), math.sin(a) * d),
                                  rot_y(rng.uniform(0, TAU)), rot_x(rng.uniform(-0.6, 0.6)))
                body.merge(s)
    m = H.one(f"prehistoric_{variant}_deposit_{seed}", body, "mineral", LAYOUT, resource=variant,
              amount=int(rng.uniform(lo_amt, hi_amt)))
    lo, hi = body.bounds()
    asm.box_collider(m, "body", (lo[0] * 0.85, 0.0, lo[2] * 0.85), (hi[0] * 0.85, hi[1], hi[2] * 0.85))
    return _finish(m)


# --------------------------------------------------------------------------- nests and fossils

def nest(variant="ground_nest", seed=0):
    """A nest of eggs: a scrape ringed with mud and twigs, a mound of rotting
    plants, or one already hatched (broken shells)."""
    rng = _rng("nest", variant, seed)
    body = Mesh()
    r = rng.uniform(0.7, 1.3) * (1.4 if variant == "mound_nest" else 1.0)
    egg = rng.uniform(0.14, 0.26)
    with uv_density(1.0):
        n = 14
        for k in range(n):  # the rim
            a = TAU * k / n
            body.merge(N.blob((math.cos(a) * r, r * 0.08, math.sin(a) * r), r * 0.28, "mud", rng, (1.2, 0.55, 1.0),
                              0.2))
            if rng.random() < 0.6:
                b = a + rng.uniform(-0.5, 0.5)
                body.merge(N.limb([(math.cos(a) * r * 0.8, r * 0.12, math.sin(a) * r * 0.8),
                                   (math.cos(b) * r * 1.25, r * 0.2, math.sin(b) * r * 1.25)],
                                  [0.02, 0.015], "bark_dark", 4))
        if variant == "mound_nest":
            body.merge(N.blob((0.0, 0.0, 0.0), r * 0.95, "frond_dark", rng, (1.0, 0.45, 1.0), 0.25))
        count = rng.randrange(3, 8)
        for k in range(count):
            a, d = TAU * k / count + rng.uniform(-0.2, 0.2), r * rng.uniform(0.1, 0.45)
            c = (math.cos(a) * d, egg * 0.9 + (r * 0.25 if variant == "mound_nest" else 0.0), math.sin(a) * d)
            if variant == "hatched":
                body.merge(sphere(egg, "egg_shell", 4, 7, center=(c[0], egg * 0.3, c[2]), stretch=(0.85, 0.6, 0.85),
                                  hemisphere=True))
            else:
                body.merge(sphere(egg, "egg_shell", 4, 7, center=c, stretch=(0.8, 1.15, 0.8)))
    return _finish(H.one(f"prehistoric_{variant}_{seed}", body, "nest", LAYOUT, eggs=0 if variant == "hatched"
                         else count))


def fossil(variant="skull", seed=0):
    """Old bones half sunk in the ground: a great skull, a ribcage, a spine
    curving away, or scattered bones."""
    rng = _rng("fossil", variant, seed)
    body = Mesh()
    s = rng.uniform(0.8, 2.0)
    with uv_density(1.0):
        if variant == "skull":
            body.merge(sphere(0.5 * s, "bone", 4, 8, center=(0.0, 0.1 * s, 0.0), stretch=(0.8, 0.7, 1.5)))
            body.merge(sphere(0.32 * s, "bone", 3, 7, center=(0.0, 0.0, 0.75 * s), stretch=(0.7, 0.5, 1.2)))
            for side in (1, -1):
                body.merge(sphere(0.1 * s, "rock_dark", 3, 5, center=(side * 0.3 * s, 0.25 * s, 0.25 * s)))
                for k in range(4):
                    b = (side * 0.18 * s, -0.05 * s, (0.5 + 0.12 * k) * s)
                    body.merge(N.limb([b, (b[0], b[1] - 0.12 * s, b[2] + 0.02 * s)], [0.03 * s, 0.005], "claw", 4))
            if rng.random() < 0.6:
                body.merge(N.limb([(0.0, 0.3 * s, 0.4 * s), (0.0, 0.6 * s, 0.9 * s)], [0.08 * s, 0.01], "bone", 5))
        elif variant == "ribcage":
            n = rng.randrange(6, 10)
            for k in range(n):
                z = (k - n / 2) * 0.28 * s
                for side in (1, -1):
                    pts = [(side * 0.08 * s, 0.9 * s, z), (side * 0.6 * s, 0.75 * s, z), (side * 0.85 * s, 0.2 * s, z),
                           (side * 0.75 * s, -0.2 * s, z)]
                    body.merge(N.limb(pts, [0.05 * s, 0.045 * s, 0.035 * s, 0.025 * s], "bone", 5))
            body.merge(N.limb([(0.0, 0.92 * s, -n * 0.16 * s), (0.0, 0.92 * s, n * 0.16 * s)], [0.08 * s, 0.07 * s],
                              "bone", 6))
        elif variant == "spine":
            n = rng.randrange(10, 16)
            a = rng.uniform(0, TAU)
            for k in range(n):
                t = k / n
                c = (math.cos(a + t * 1.4) * 2.0 * s * t, 0.05, math.sin(a + t * 1.4) * 2.0 * s * t)
                body.merge(sphere(0.12 * s * (1 - 0.5 * t), "bone", 3, 6, center=c, stretch=(1.0, 0.8, 1.3)))
                body.merge(N.limb([c, (c[0], c[1] + 0.25 * s * (1 - t), c[2])], [0.03 * s, 0.01], "bone", 4))
        elif variant == "bones":
            for _ in range(rng.randrange(5, 10)):
                a, d = rng.uniform(0, TAU), rng.uniform(0, 1.5) * s
                c = (math.cos(a) * d, 0.04 * s, math.sin(a) * d)
                b = rng.uniform(0, TAU)
                L = rng.uniform(0.4, 1.2) * s
                e = (c[0] + math.cos(b) * L, 0.04 * s, c[2] + math.sin(b) * L)
                body.merge(N.limb([c, e], [0.05 * s, 0.04 * s], "bone", 5))
                for p in (c, e):
                    body.merge(sphere(0.07 * s, "bone", 3, 5, center=p))
        else:
            raise ValueError(f"unknown fossil {variant!r}: use one of {FOSSILS}")
        body = N.seat(body, 0.08 * s)
    return _finish(H.one(f"prehistoric_fossil_{variant}_{seed}", body, "fossil", LAYOUT))


HEIGHT = {"height": Param(0.0, 0.0, 40.0, "metres (0: from the seed)")}
register("prehistoric", "plant", plant, PLANTS, ("prehistoric", "vegetation"), LAYOUT, clips=plant_clips,
         params=HEIGHT, doc="ferns, tree ferns, cycads, horsetails, scale trees, umbrella conifers, giant leaves")
register("prehistoric", "rock", rock, ROCKS, ("prehistoric", "rock"), LAYOUT,
         doc="boulders, outcrops, spires, scree and slabs")
register("prehistoric", "mineral", mineral, list(MINERALS), ("prehistoric", "mineral", "resource"), LAYOUT,
         doc="deposits of iron, copper, gold, amber, sulfur, obsidian, quartz and glowing crystal")
register("prehistoric", "nest", nest, NESTS, ("prehistoric", "prop"), LAYOUT, doc="nests of eggs, hatched or not")
register("prehistoric", "fossil", fossil, FOSSILS, ("prehistoric", "prop"), LAYOUT,
         doc="skulls, ribcages, spines and bones half in the ground")
