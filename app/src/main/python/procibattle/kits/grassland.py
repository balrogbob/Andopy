"""Grassland kit: savanna and prairie. Trees (a flat-topped acacia, a fat
baobab, a candelabra succulent tree, a lone spreading oak and a thorn bush),
grasses and flowers, landmarks (termite mounds, a granite kopje, boulders, a
waterhole, sun-bleached bones and a fallen trunk), a homestead and camp (a
canvas lodge on a deck, a thorn kraal, a round thatched hut, a lookout, a
wind pump, a campfire, a water trough and round hay bales), grazing herds and
their hunters, ground tiles and savanna, prairie, waterhole, kopje,
migration and homestead patches (atlas layout "upland", which the mountain
kit shares; the animals are beast rigs on the same atlas).

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Trees and plants hang their leaves on a
"crown" part that rocks in "sway". The wind pump's wheel turns in "spin",
the campfire flickers in "burn". The lodge, hut and lookout have door or
lookout sockets; the kraal is a ring with a gate gap facing +z. The
waterhole is water (meta water). herd() lays out a herd of one animal for a
patch or a level; animals carry their herd size in meta["herd"]. Ground
tiles are 8 x 8 m, top surface at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import beast, registry, scatter
from ..mesh import Mesh, box, cylinder, flat_poly, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import campfire, floor, meta_size

LAYOUT = "upland"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("grassland", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _collide_trunk(m, r, h=4.0):
    asm.box_collider(m, "body", (-r, 0.0, -r), (r, h, r))
    m.meta["trunk_radius"] = round(r, 3)


def _solid(m, part="body", shrink=0.9):
    lo, hi = m.parts[part].mesh.bounds()
    asm.box_collider(m, part, (lo[0] * shrink, 0.0, lo[2] * shrink), (hi[0] * shrink, hi[1], hi[2] * shrink))


def flat_crown(rng, c, r, mat, layers=2, thick=0.35):
    """An umbrella of foliage: flattened lumps spread round c."""
    m = Mesh()
    for k in range(layers * 4):
        a = TAU * k / (layers * 4) + rng.uniform(-0.3, 0.3)
        d = r * (0.25 + 0.5 * (k % layers) / max(layers - 1, 1)) * rng.uniform(0.8, 1.1)
        p = (c[0] + math.cos(a) * d, c[1] + rng.uniform(-0.2, 0.25), c[2] + math.sin(a) * d)
        m.merge(N.blob(p, r * rng.uniform(0.42, 0.55), mat, rng, (1.4, thick, 1.4), 0.25, 3, 8))
    m.merge(N.blob((c[0], c[1] + 0.2, c[2]), r * 0.5, mat, rng, (1.5, thick, 1.5), 0.25, 3, 8))
    return m


# --------------------------------------------------------------------------- trees

TREES = ["acacia", "baobab", "candelabra", "lone_oak", "thorn_bush"]


def tree(variant="acacia", seed=0, height=0.0):
    """Savanna and prairie trees. height 0 picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = _model(f"grassland_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    base_h = {"acacia": 7.5, "baobab": 13.0, "candelabra": 6.0, "lone_oak": 14.0, "thorn_bush": 2.4}[variant]
    h = height or base_h * rng.uniform(0.85, 1.12)
    with uv_density(1.0):
        if variant == "acacia":
            r = 0.22
            fork = h * rng.uniform(0.35, 0.45)
            t, top = N.trunk(fork, r, r * 0.8, rng, "acacia_bark", 0.08, 3, 7)
            b.merge(t)
            spread = h * 0.55
            for k in range(rng.randrange(3, 5)):                       # limbs forking up and out
                a = TAU * k / 4 + rng.uniform(-0.4, 0.4)
                L = spread * rng.uniform(0.55, 0.8)
                end = (top[0] + math.cos(a) * L, h * rng.uniform(0.82, 0.92), top[2] + math.sin(a) * L)
                mid = (top[0] + math.cos(a) * L * 0.4, (top[1] + end[1]) * 0.5, top[2] + math.sin(a) * L * 0.4)
                crown.merge(N.limb([top, mid, end], [r * 0.7, r * 0.45, r * 0.25], "acacia_bark", 5))
            crown.merge(flat_crown(rng, (top[0], h * 0.93, top[2]), spread * 0.75, "acacia_leaf", 2, 0.22))
            pivot = (top[0], fork, top[2])
        elif variant == "baobab":
            r = h * 0.12 * rng.uniform(0.9, 1.15)
            pts = [(0.0, -0.05, 0.0), (0.0, h * 0.2, 0.0), (0.0, h * 0.5, 0.0), (0.0, h * 0.72, 0.0)]
            b.merge(N.limb(pts, [r * 1.05, r * 1.15, r * 0.95, r * 0.6], "baobab_bark", 10))
            top = (0.0, h * 0.72, 0.0)
            for k in range(rng.randrange(6, 9)):                       # stubby root-like branches
                a = TAU * k / 7 + rng.uniform(-0.3, 0.3)
                L = h * rng.uniform(0.18, 0.3)
                end = (math.cos(a) * L, h * rng.uniform(0.82, 0.98), math.sin(a) * L)
                crown.merge(N.limb([top, end], [r * 0.32, r * 0.1], "baobab_bark", 5))
                for _ in range(2):                                     # small sparse leaf clumps
                    for j in range(2):
                        tw = (end[0] + rng.uniform(-0.6, 0.6), end[1] + rng.uniform(0.0, 0.6),
                              end[2] + rng.uniform(-0.6, 0.6))
                        crown.merge(N.limb([end, tw], [0.06, 0.03], "baobab_bark", 4))
                        crown.merge(N.blob(tw, 0.55, "leaves_light", rng, (1.0, 0.7, 1.0), 0.25, 3, 6))
            pivot = top
        elif variant == "candelabra":
            r = 0.25
            stem = h * 0.3
            t, top = N.trunk(stem, r, r * 0.9, rng, "acacia_bark", 0.04, 2, 7)
            b.merge(t)
            for k in range(rng.randrange(14, 20)):                     # arms curving out then up, like a candelabra
                a = TAU * k / 7 + rng.uniform(-0.25, 0.25)
                out = rng.uniform(0.8, 1.2) if k % 2 else rng.uniform(1.6, 2.4)
                tip_h = h * rng.uniform(0.75, 1.0)
                pts = [(top[0] + math.cos(a) * 0.06, top[1] - 0.2 - 0.045 * k, top[2] + math.sin(a) * 0.06),
                       (top[0] + math.cos(a) * out * 0.7, top[1] + 0.25, top[2] + math.sin(a) * out * 0.7),
                       (top[0] + math.cos(a) * out, top[1] + 1.0, top[2] + math.sin(a) * out),
                       (top[0] + math.cos(a) * out, tip_h, top[2] + math.sin(a) * out)]
                crown.merge(N.limb(pts, [0.16, 0.15, 0.14, 0.11], "euphorbia", 6))
            pivot = top
        elif variant == "lone_oak":
            r = 0.6
            t, top = N.trunk(h * 0.42, r, r * 0.6, rng, "bark_dark", 0.05, 4, 9, 0.25)
            b.merge(t)
            ends = []
            for k in range(rng.randrange(5, 7)):                       # a broad wind-shaped crown
                a = TAU * k / 6 + rng.uniform(-0.3, 0.3)
                L = h * rng.uniform(0.35, 0.5)
                end = (top[0] + math.cos(a) * L, top[1] + L * 0.45, top[2] + math.sin(a) * L)
                crown.merge(N.limb([top, (top[0] + math.cos(a) * L * 0.5, top[1] + L * 0.3, top[2] + math.sin(a) * L * 0.5),
                                    end], [r * 0.45, r * 0.3, r * 0.15], "bark_dark", 6))
                ends.append(end)
            for e in ends + [(top[0], top[1] + h * 0.3, top[2])]:
                for _ in range(4):
                    c = (e[0] + rng.uniform(-1.6, 1.6), e[1] + rng.uniform(-0.2, 1.4), e[2] + rng.uniform(-1.6, 1.6))
                    crown.merge(N.blob(c, rng.uniform(1.4, 2.0), rng.pick(["leaves", "leaves_dark"]), rng,
                                       (1.2, 0.8, 1.2), 0.3, 4, 7))
            pivot = (top[0], top[1], top[2])
        elif variant == "thorn_bush":
            r = 0.15
            for k in range(rng.randrange(6, 9)):                       # twiggy stems from one root
                a = TAU * k / 7 + rng.uniform(-0.3, 0.3)
                L = h * rng.uniform(0.5, 0.9)
                end = (math.cos(a) * L * 0.8, h * rng.uniform(0.6, 1.0), math.sin(a) * L * 0.8)
                b.merge(N.limb([(0.0, -0.03, 0.0), (end[0] * 0.5, end[1] * 0.6, end[2] * 0.5), end], [0.07, 0.05, 0.02],
                               "thorn_scrub", 4))
                crown.merge(N.blob(end, h * rng.uniform(0.25, 0.35), rng.pick(["acacia_leaf", "thorn_scrub"]), rng,
                                   (1.3, 0.6, 1.3), 0.3, 3, 7))
            pivot = (0.0, h * 0.5, 0.0)
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    N.sway(m, crown, pivot, 0.02 if variant in ("baobab", "candelabra") else 0.03)
    meta_size(m)
    _collide_trunk(m, max(r, 0.15), min(h, 4.0))
    return m


def tree_clips(variant, seed):
    return asm.joint_clips(lambda: tree(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- plants

PLANTS = ["savanna_grass", "bunchgrass", "seed_grass", "wildflowers", "aloe", "thistle", "dry_shrub"]


def plant(variant="savanna_grass", seed=0):
    """Grasses, flowers and low plants; their leaves rock in "sway"."""
    rng = _rng("plant", variant, seed)
    m = _model(f"grassland_{variant}_{seed}", "plant")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    k = rng.uniform(0.85, 1.15)
    with uv_density(1.0):
        if variant == "savanna_grass":
            for _ in range(rng.randrange(4, 7)):                       # a stand of tall golden clumps
                c = (rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6))
                crown.merge(N.tuft(rng, 14, 1.3 * k, 0.25, "savanna_grass", 0.03, 0.35, c))
            pivot_h = 0.0
        elif variant == "bunchgrass":
            crown.merge(N.tuft(rng, 26, 0.7 * k, 0.3, "prairie_grass", 0.03, 0.5))
            pivot_h = 0.0
        elif variant == "seed_grass":
            for j in range(rng.randrange(8, 13)):                      # stems topped by feathery heads
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.35)
                base = (math.cos(a) * d, -0.02, math.sin(a) * d)
                top = (base[0] + rng.uniform(-0.2, 0.2), 1.1 * k * rng.uniform(0.8, 1.1), base[2] + rng.uniform(-0.2, 0.2))
                crown.merge(N.limb([base, top], [0.012, 0.008], "dry_grass", 3))
                crown.merge(N.blob((top[0], top[1] + 0.1, top[2]), 0.06, "seed_heads", rng, (0.7, 2.2, 0.7), 0.2, 3, 5))
            crown.merge(N.tuft(rng, 10, 0.4 * k, 0.3, "dry_grass", 0.025, 0.5))
            pivot_h = 0.0
        elif variant == "wildflowers":
            crown.merge(N.tuft(rng, 14, 0.4 * k, 0.45, "wildflower_mix", 0.025, 0.4))
            for j in range(rng.randrange(7, 12)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.45)
                base = (math.cos(a) * d, -0.02, math.sin(a) * d)
                top = (base[0], rng.uniform(0.35, 0.6) * k, base[2])
                crown.merge(N.limb([base, top], [0.01, 0.008], "prairie_grass", 3))
                crown.merge(sphere(0.05, rng.pick(["flowers", "bloom", "gentian", "thistle"]), 2, 6,
                                   (top[0], top[1] + 0.03, top[2]), (1.0, 0.45, 1.0)))
            pivot_h = 0.0
        elif variant == "aloe":
            for j in range(rng.randrange(10, 14)):                     # thick upturned leaves in a rosette
                a = TAU * j / 12 + rng.uniform(-0.1, 0.1)
                path = N.arc((0.0, 0.02, 0.0), a, 0.55 * k, 0.45 * k, 0.15 * k, 4)
                N.strip(path, [0.16, 0.14, 0.1, 0.05, 0.0], "aloe", m=b)
            for j in range(rng.randrange(1, 3)):                       # a flower spike or two
                a = rng.uniform(0, TAU)
                base = (math.cos(a) * 0.05, 0.2, math.sin(a) * 0.05)
                top = (base[0] + math.cos(a) * 0.15, 1.3 * k, base[2] + math.sin(a) * 0.15)
                crown.merge(N.limb([base, top], [0.02, 0.012], "aloe", 4))
                crown.merge(sphere(0.07, "paint_red", 3, 6, (top[0], top[1] - 0.12, top[2]), (0.8, 2.6, 0.8)))
            pivot_h = 0.2
        elif variant == "thistle":
            for j in range(rng.randrange(2, 4)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.2)
                base = (math.cos(a) * d, -0.02, math.sin(a) * d)
                top = (base[0], rng.uniform(0.7, 1.1) * k, base[2])
                crown.merge(N.limb([base, top], [0.02, 0.012], "prairie_grass", 4))
                for i in range(3):                                     # spiny leaves up the stem
                    ha = rng.uniform(0, TAU)
                    p = (base[0], top[1] * (0.2 + 0.2 * i), base[2])
                    N.strip(N.arc(p, ha, 0.25, 0.05, 0.08, 3), [0.08, 0.09, 0.05, 0.0], "euphorbia", m=crown)
                crown.merge(sphere(0.07, "thistle", 3, 7, (top[0], top[1] + 0.04, top[2]), (1.0, 1.1, 1.0)))
            crown.merge(N.tuft(rng, 6, 0.3, 0.2, "prairie_grass", 0.02, 0.5))
            pivot_h = 0.0
        elif variant == "dry_shrub":
            for j in range(rng.randrange(7, 11)):
                a = rng.uniform(0, TAU)
                L = rng.uniform(0.4, 0.8) * k
                end = (math.cos(a) * L * 0.7, L, math.sin(a) * L * 0.7)
                b.merge(N.limb([(0.0, -0.02, 0.0), end], [0.03, 0.01], "twigs", 3))
                crown.merge(N.tuft(rng, 5, 0.3, 0.08, "dry_grass", 0.02, 0.6, (end[0], end[2])),
                            translate(0.0, end[1] - 0.1, 0.0))
            pivot_h = 0.1
        else:
            raise ValueError(variant)
    N.sway(m, crown, (0.0, pivot_h, 0.0), 0.06)
    meta_size(m)
    return m


def plant_clips(variant, seed):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- landmarks

FEATURES = ["termite_mound", "kopje", "boulder", "waterhole", "bones", "fallen_log"]


def feature(variant="termite_mound", seed=0):
    """Landmarks of open country. The kopje has a "lookout" socket on its top
    rock; the waterhole is water (meta water) with a "drink" socket at its edge."""
    rng = _rng("feature", variant, seed)
    m = _model(f"grassland_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "termite_mound":
            h = rng.uniform(2.0, 3.6)
            b.merge(N.limb([(0.0, -0.05, 0.0), (0.0, h * 0.35, 0.0), (0.05, h * 0.75, 0.02), (0.0, h, 0.0)],
                           [0.9, 0.7, 0.35, 0.08], "termite_clay", 9))
            for k in range(rng.randrange(2, 5)):                       # turrets and buttresses
                a = rng.uniform(0, TAU)
                d = rng.uniform(0.4, 0.8)
                th = h * rng.uniform(0.35, 0.7)
                b.merge(N.limb([(math.cos(a) * d, -0.05, math.sin(a) * d),
                                (math.cos(a) * d * 0.7, th * 0.6, math.sin(a) * d * 0.7),
                                (math.cos(a) * d * 0.6, th, math.sin(a) * d * 0.6)], [0.4, 0.22, 0.05], "termite_clay", 7))
            b.merge(N.rock(rng, 1.1, "termite_clay", 0.35, 0.15, 0.05))
        elif variant == "kopje":
            top = 0.0
            for k in range(rng.randrange(7, 11)):                      # a heap of rounded granite boulders
                a = rng.uniform(0, TAU)
                d = rng.uniform(0.0, 4.0)
                s = rng.uniform(1.4, 2.6) * (1.0 - d / 8)
                rock = N.rock(rng, s, "granite", 0.65, 0.12, 0.1, 4, 8, (math.cos(a) * d, math.sin(a) * d))
                b.merge(rock)
            peak = N.rock(rng, 1.5, "granite", 0.6, 0.1, 0.0, 4, 8)
            lo, hi = b.bounds()
            top = hi[1] * 0.85
            b.merge(peak.transformed(translate(0.0, top - 0.2, 0.0)))
            b.merge(N.rock(rng, 1.2, "lichen", 0.25, 0.1, 0.0, 3, 7).transformed(translate(0.0, top + 0.8, 0.0)))
            lo, hi = b.bounds()
            asm.add_socket(m, "lookout", (0.0, hi[1], 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta["top"] = round(hi[1], 3)
        elif variant == "boulder":
            b.merge(N.rock(rng, rng.uniform(0.8, 1.6), rng.pick(["granite", "granite_dark"]), 0.7, 0.15, 0.08, 4, 8))
        elif variant == "waterhole":
            rx, rz = rng.uniform(4.0, 5.5), rng.uniform(3.0, 4.2)
            rim = N.oval(rx + 1.4, rz + 1.4, 14, rng, 0.1)
            flat_poly(rim, 0.04, "mud", cell=2.0, mesh=b)                 # a trampled mud rim
            N.water(b, N.oval(rx, rz, 14, rng, 0.08), 0.06, "waterhole")
            for k in range(rng.randrange(6, 10)):                      # reeds and stones at the edge
                a = rng.uniform(0, TAU)
                p = (math.cos(a) * (rx + 0.6), math.sin(a) * (rz + 0.6))
                if k % 2:
                    b.merge(N.tuft(rng, 8, 0.8, 0.25, "savanna_grass", 0.025, 0.3, p))
                else:
                    b.merge(N.rock(rng, 0.3, "granite", 0.6, c=p))
            asm.add_socket(m, "drink", (0.0, 0.05, rz + 0.4), (0.0, 0.0, -1.0), part="body", kind="spot")
            m.meta.update(water=True, pool=[round(rx, 2), round(rz, 2)])
        elif variant == "bones":
            s = rng.uniform(0.8, 1.2)
            b.merge(sphere(0.22 * s, "bone", 3, 8, (0.6 * s, 0.14 * s, 0.0), (1.0, 0.7, 1.5)))     # the skull
            for sx in (-1, 1):                                         # horns curling off it
                b.merge(N.limb([(0.6 * s + sx * 0.12, 0.2 * s, -0.05), (0.6 * s + sx * 0.4, 0.3 * s, -0.2),
                                (0.6 * s + sx * 0.5, 0.5 * s, 0.0)], [0.05, 0.035, 0.01], "horn", 5))
            b.merge(N.limb([(0.3 * s, 0.08, 0.0), (-1.2 * s, 0.08, 0.1)], [0.05, 0.04], "bone", 5))   # spine
            for i in range(7):                                         # ribs arching over it
                x = 0.1 * s - i * 0.18 * s
                for sz in (-1, 1):
                    b.merge(N.limb([(x, 0.08, 0.0), (x, 0.35 * s, sz * 0.25 * s), (x - 0.05, 0.05, sz * 0.4 * s)],
                                   [0.025, 0.02, 0.015], "bone", 4))
        elif variant == "fallen_log":
            L = rng.uniform(4.0, 7.0)
            r = rng.uniform(0.3, 0.45)
            b.merge(N.limb([(-L / 2, r * 0.9, 0.0), (0.0, r * 0.85, 0.1), (L / 2, r * 0.6, -0.1)], [r, r * 0.9, r * 0.6],
                           "acacia_bark", 8, cap_mat="log_end"))
            for k in range(3):                                         # snapped-off branches
                x = rng.uniform(-L / 3, L / 2.5)
                a = rng.uniform(0.3, 1.2) * rng.pick([-1, 1])
                b.merge(N.limb([(x, r * 1.4, 0.0), (x + 0.6, r * 1.4 + 0.9, a)], [0.09, 0.04], "acacia_bark", 5))
            b.merge(N.tuft(rng, 10, 0.5, 0.4, "savanna_grass", 0.025, 0.4, (L / 3, 0.5)))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant not in ("waterhole", "bones"):
        _solid(m)
    return m


# --------------------------------------------------------------------------- homestead and camp

CAMP = ["canvas_lodge", "kraal", "round_hut", "lookout", "wind_pump", "campfire", "water_trough", "hay_bales"]


def _ladder(m, x, z, y0, y1, mat="planks", w=0.5):
    for s in (-1, 1):
        m.merge(N.limb([(x + s * w / 2, y0, z), (x + s * w / 2, y1, z)], [0.04, 0.04], mat, 4))
    for i in range(int((y1 - y0) / 0.35)):
        m.merge(cylinder(0.025, 0.025, w, mat, 4, "x", (x, y0 + 0.3 + i * 0.35, z)))


def camp(variant="canvas_lodge", seed=0, radius=0.0):
    """A homestead or camp on open grassland. The wind pump's wheel turns in
    "spin", the campfire flickers in "burn". radius: the kraal's (0: 6 m)."""
    rng = _rng("camp", variant, seed)
    m = _model(f"grassland_camp_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "canvas_lodge":
            w, d, y = 4.0, 5.0, 0.6
            for sx in (-1, 1):
                for sz in (-1, 0, 1):
                    b.merge(box(0.18, y, 0.18, "logs", center=(sx * (w / 2 + 0.3), y / 2 - 0.03, sz * d / 2)))
            b.merge(box(w + 0.8, 0.12, d + 1.8, "planks", center=(0.0, y + 0.06, 0.6)))      # the deck and its porch
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, y + 0.12, y + 1.6, "canvas", 1.0)
            H.gable_roof(b, -w / 2, -d / 2, w / 2, d / 2, y + 1.6, 1.3, "canvas", "canvas", ridge="z", overhang=0.5,
                         rake=0.3, thick=0.05, trim="dark_wood")
            H.door(b, (0.0, y + 0.12, d / 2), (0.0, 1.0), 1.0, 1.4, "canvas", "dark_wood", 0.05)
            for sx in (-1, 1):                                         # porch posts and a rail
                b.merge(N.limb([(sx * (w / 2 + 0.3), y + 0.1, d / 2 + 1.4), (sx * (w / 2 + 0.3), y + 2.2, d / 2 + 1.4)],
                               [0.06, 0.06], "logs", 5))
            b.merge(box(w + 0.6, 0.06, 0.06, "dark_wood", center=(0.0, y + 0.9, d / 2 + 1.45)))
            for i in range(3):                                         # steps down to the ground
                b.merge(box(1.2, 0.08, 0.3, "planks", center=(0.0, y * (2 - i) / 3, d / 2 + 1.7 + 0.3 * i)))
            asm.add_socket(m, "door", (0.0, y + 0.12, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = y + 0.12
        elif variant == "kraal":
            R = radius or 6.0
            n = max(12, int(TAU * R / 0.9))
            gap = 0.22                                                  # radians left open for the gate, facing +z
            for k in range(n):
                a = TAU * k / n
                if abs(((a - math.pi / 2 + math.pi) % TAU) - math.pi) < gap:
                    continue
                p = (math.cos(a) * R, 0.55, math.sin(a) * R)
                b.merge(N.blob(p, 0.7, "kraal_thorn", rng, (1.0, 0.85, 0.8), 0.3, 3, 6))
            for s in (-1, 1):                                          # gate posts and a pole across
                a = math.pi / 2 + s * gap
                b.merge(N.limb([(math.cos(a) * R, -0.05, math.sin(a) * R), (math.cos(a) * R, 1.5, math.sin(a) * R)],
                               [0.08, 0.07], "logs", 5))
            b.merge(cylinder(0.05, 0.05, 2 * R * math.sin(gap), "logs", 4, "x", (0.0, 1.1, R * math.cos(gap))))
            asm.add_socket(m, "gate", (0.0, 0.0, R), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(radius=R, pen=True)
        elif variant == "round_hut":
            R, wh = 2.2, 1.9
            b.merge(cylinder(R, R, wh, "daub", 14, "y", (0.0, wh / 2, 0.0)))
            b.merge(cylinder(R + 0.08, R + 0.08, 0.25, "drystone", 14, "y", (0.0, 0.12, 0.0)))   # a stone footing
            b.merge(N.cone(R + 0.6, 2.2, wh, "thatch", 14, droop=0.25))
            b.merge(cylinder(0.08, 0.02, 0.6, "dark_wood", 5, "y", (0.0, wh + 2.4, 0.0)))     # the finial
            H.door(b, (0.0, 0.0, R), (0.0, 1.0), 0.8, 1.6, "dark_wood", "dark_wood", 0.05)
            asm.add_socket(m, "door", (0.0, 0.0, R + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = 0.0
        elif variant == "lookout":
            y = 4.5
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.3, -0.05, sz * 1.3), (sx * 1.0, y + 1.0, sz * 1.0)], [0.12, 0.09], "logs", 6))
            for t in (0.3, 0.6):                                       # cross bracing
                yy = y * t
                for s in (-1, 1):
                    b.merge(cylinder(0.04, 0.04, 2.4, "logs", 4, "x", (0.0, yy, s * (1.3 - 0.3 * t))))
            b.merge(box(2.6, 0.15, 2.6, "planks", center=(0.0, y, 0.0)))
            for s in (-1, 1):
                b.merge(cylinder(0.04, 0.04, 2.2, "logs", 4, "x", (0.0, y + 0.9, s * 1.0)))
                b.merge(cylinder(0.04, 0.04, 2.2, "logs", 4, "z", (s * 1.0, y + 0.9, 0.0)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.0, y + 1.0, sz * 1.0), (sx * 1.0, y + 2.0, sz * 1.0)], [0.05, 0.05], "logs", 4))
            H.hip_roof(b, -1.1, -1.1, 1.1, 1.1, y + 2.0, 0.9, "thatch", 0.5, 0.15, "logs")
            _ladder(b, 0.0, 1.45, 0.0, y)
            asm.add_socket(m, "lookout", (0.0, y + 0.08, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta["floor"] = y + 0.08
        elif variant == "wind_pump":
            th = 8.0
            for sx in (-1, 1):                                         # a tapering steel lattice tower
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.2, -0.05, sz * 1.2), (sx * 0.25, th, sz * 0.25)], [0.05, 0.04], "galvanised", 4))
            for i in range(1, 5):
                y, half = th * i / 5, 1.2 - (1.2 - 0.25) * i / 5
                for s in (-1, 1):
                    b.merge(cylinder(0.025, 0.025, half * 2, "galvanised", 4, "x", (0.0, y, s * half)))
                    b.merge(cylinder(0.025, 0.025, half * 2, "galvanised", 4, "z", (s * half, y, 0.0)))
            b.merge(box(0.4, 0.35, 0.9, "galvanised", center=(0.0, th + 0.2, 0.0)))          # the gearbox
            b.merge(N.limb([(0.0, th + 0.25, -0.3), (0.0, th + 0.25, -2.6)], [0.03, 0.03], "galvanised", 4))
            b.merge(box(0.02, 1.2, 1.4, "paint_red", center=(0.0, th + 0.4, -2.6)))           # the tail vane
            b.merge(N.limb([(0.0, th, 0.0), (0.0, -0.05, 0.0)], [0.025, 0.025], "iron", 4))   # the pump rod
            wheel = Mesh()
            for k in range(16):                                        # a ring of angled sheet-steel blades
                a = TAU * k / 16
                blade = box(0.32, 0.9, 0.02, "galvanised").transformed(rot_y(0.5))
                wheel.merge(blade.transformed(translate(0.0, 0.85, 0.0)).transformed(rot_z(a)))
            for k in range(2):
                pts = [(math.cos(TAU * j / 20) * (0.45 + k * 0.85), math.sin(TAU * j / 20) * (0.45 + k * 0.85), 0.0)
                       for j in range(21)]
                wheel.merge(N.limb(pts, [0.02] * 21, "galvanised", 4, caps=False))
            wheel.merge(cylinder(0.12, 0.12, 0.2, "iron", 8, "z"))
            m.add("wheel", wheel, offset=(0.0, th + 0.25, 0.55), parent="body")
            H.joint(m, "wheel", "z", 0.0, TAU / 16, spin=TAU / 16)
            b.merge(cylinder(1.4, 1.4, 1.6, "galvanised", 16, "y", (3.2, 0.8, 0.0)))           # a round steel tank
            b.merge(cylinder(1.3, 1.3, 0.02, "water", 16, "y", (3.2, 1.55, 0.0)))
            b.merge(N.limb([(0.0, 0.3, 0.0), (1.9, 1.5, 0.0)], [0.04, 0.04], "iron", 4))
            asm.box_collider(m, "body", (-1.3, 0.0, -1.3), (1.3, th, 1.3))
            asm.box_collider(m, "body", (1.8, 0.0, -1.4), (4.6, 1.6, 1.4))
            m.meta["water_point"] = [3.2, 0.0]
        elif variant == "campfire":
            flame = campfire(rng, b)
            for k in range(3):                                         # logs to sit on round it
                a = TAU * k / 3 + 0.4
                log = cylinder(0.18, 0.18, 1.4, "logs", 8, "x", cap_mats=("log_end", "log_end"))
                b.merge(log.transformed(translate(math.cos(a) * 1.5, 0.18, math.sin(a) * 1.5), rot_y(-a + math.pi / 2)))
            m.add("flame", flame, offset=(0.0, 0.1, 0.0), parent="body")
            H.joint(m, "flame", "y", -0.5, 0.5)
            asm.add_socket(m, "light", (0.0, 0.6, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "water_trough":
            L = 3.0
            b.merge(box(L, 0.55, 0.8, "galvanised", center=(0.0, 0.42, 0.0)))
            b.merge(box(L - 0.1, 0.02, 0.7, "water", center=(0.0, 0.66, 0.0)))
            for s in (-1, 1):
                b.merge(box(0.12, 0.2, 0.9, "dark_wood", center=(s * (L / 2 - 0.3), 0.1, 0.0)))
            asm.add_socket(m, "drink", (0.0, 0.0, 0.8), (0.0, 0.0, -1.0), part="body", kind="spot")
        elif variant == "hay_bales":
            spots = [(-0.8, 0.0, 0.0), (0.8, 0.0, 0.1), (0.0, 1.2, 0.05)]
            for j, (x, y, z) in enumerate(spots[:rng.randrange(2, 4)]):
                b.merge(cylinder(0.65, 0.65, 1.2, "hay", 14, "z", (x, y + 0.62, z), cap_mats=("hay", "hay")))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant in ("canvas_lodge", "round_hut", "lookout", "water_trough", "hay_bales"):
        _solid(m)
    return m


def camp_clips(variant, seed, **params):
    if variant == "wind_pump":
        return asm.joint_clips(lambda: camp(variant, seed, **params), 8, 8, "spin")
    if variant == "campfire":
        return asm.joint_clips(lambda: camp(variant, seed, **params), 8, 6, "burn")
    return H.idle(lambda: camp(variant, seed, **params))


# --------------------------------------------------------------------------- animals (beast rigs, upland atlas)

# plan, spec, coats, voice (alert, attack, hurt, die), (walk, run) speeds, (herd low, herd high), mane
ANIMALS = {
    "zebra": ("quad", dict(length=1.5, shoulder=1.3, chest=(0.26, 0.32), hips=(0.27, 0.32), tuck=0.05, neck=0.6,
                           neck_r=0.13, neck_angle=0.8, head=0.5, head_r=0.1, snout=0.18, snout_r=0.07, leg_r=0.05,
                           paw=0.07, stance="straight", ears="pointy", ear=0.1, tail="thin", tail_len=0.55,
                           tail_r=0.03, tail_lift=-1.2, fangs=False, hooves=True, mane=True, coat="coat_zebra",
                           belly="coat_zebra", feet="paint_black", eyes="paint_black", mane_mat="paint_black"),
              ["coat_zebra"], ("honk", "snort", "squeak", "grunt"), (1.4, 12.0), (6, 14)),
    "antelope": ("quad", dict(length=1.0, shoulder=0.85, chest=(0.15, 0.19), hips=(0.15, 0.18), tuck=0.25, neck=0.4,
                              neck_r=0.07, neck_angle=0.8, head=0.26, head_r=0.06, snout=0.1, snout_r=0.04, leg_r=0.03,
                              paw=0.04, stance="straight", ears="long", ear=0.1, tail="thin", tail_len=0.15,
                              tail_r=0.02, tail_lift=0.3, horns="straight", horn=0.32, fangs=False, hooves=True,
                              coat="coat_antelope", belly="fur_white", feet="paint_black", eyes="paint_black"),
                 ["coat_antelope"], ("snort", "snort", "squeak", "grunt"), (1.5, 14.0), (8, 20)),
    "wildebeest": ("quad", dict(length=1.6, shoulder=1.35, chest=(0.3, 0.36), hips=(0.24, 0.28), tuck=0.05, neck=0.5,
                                neck_r=0.15, neck_angle=0.35, head=0.5, head_r=0.1, snout=0.25, snout_r=0.08,
                                leg_r=0.05, paw=0.07, stance="straight", ears="small", ear=0.07, tail="thin",
                                tail_len=0.6, tail_r=0.03, tail_lift=-1.2, horns="ram", horn=0.3, fangs=False,
                                hooves=True, mane=True, coat="coat_wildebeest", belly="coat_wildebeest",
                                feet="paint_black", eyes="paint_black", mane_mat="fur_black"),
                   ["coat_wildebeest"], ("moo", "snort", "grunt", "bellow"), (1.3, 11.0), (12, 30)),
    "giraffe": ("quad", dict(length=1.8, shoulder=2.6, chest=(0.32, 0.4), hips=(0.28, 0.34), tuck=0.05, neck=2.1,
                             neck_r=0.14, neck_angle=1.15, head=0.55, head_r=0.1, snout=0.18, snout_r=0.07,
                             leg_r=0.06, paw=0.08, stance="straight", ears="pointy", ear=0.12, tail="thin",
                             tail_len=0.8, tail_r=0.03, tail_lift=-1.3, horns="straight", horn=0.14, fangs=False,
                             hooves=True, coat="coat_giraffe", belly="coat_giraffe", feet="paint_black", eyes="paint_black",
                             horn_mat="fur_dark"),
                ["coat_giraffe"], ("snort", "snort", "grunt", "grunt"), (1.2, 9.0), (3, 7)),
    "elephant": ("quad", dict(length=2.6, shoulder=2.9, chest=(0.75, 0.85), hips=(0.72, 0.8), tuck=0.0, neck=0.4,
                              neck_r=0.5, neck_angle=0.15, head=0.85, head_r=0.45, snout=0.3, snout_r=0.2,
                              leg_r=0.3, paw=0.35, stance="straight", ears="small", ear=0.05, tail="thin",
                              tail_len=0.9, tail_r=0.05, tail_lift=-1.3, tusks=0.0, fangs=False, coat="hide_elephant",
                              belly="hide_elephant", skin="hide_elephant", feet="hide_grey", eyes="paint_black"),
                 ["hide_elephant"], ("bellow", "bellow", "grunt", "bellow"), (1.2, 6.5), (4, 9)),
    "lion": ("quad", dict(length=1.7, shoulder=1.05, chest=(0.27, 0.32), hips=(0.24, 0.27), neck=0.35, neck_r=0.15,
                          neck_angle=0.35, head=0.34, head_r=0.16, snout=0.14, snout_r=0.1, leg_r=0.09, paw=0.12,
                          ears="round", ear=0.06, tail="thin", tail_len=0.9, tail_r=0.04, tail_lift=-0.7,
                          tail_curl=0.3, mane=True, coat="fur_tawny", belly="fur_cream", eyes="eye_yellow",
                          mane_mat="mane_lion"),
             ["fur_tawny"], ("roar", "roar", "growl", "growl"), (1.4, 14.0), (3, 7)),
    "hyena": ("quad", dict(length=1.2, shoulder=0.85, chest=(0.22, 0.25), hips=(0.16, 0.18), tuck=0.15, neck=0.3,
                           neck_r=0.11, neck_angle=0.4, head=0.3, head_r=0.1, snout=0.12, snout_r=0.07, leg_r=0.055,
                           paw=0.07, ears="round", ear=0.07, tail="bushy", tail_len=0.3, tail_r=0.05,
                           coat="coat_hyena", belly="fur_sand", eyes="paint_black"),
              ["coat_hyena"], ("howl", "growl", "squeak", "howl"), (1.4, 11.0), (4, 9)),
    "bison": ("quad", dict(length=2.2, shoulder=1.75, chest=(0.55, 0.65), hips=(0.4, 0.44), tuck=0.0, neck=0.4,
                           neck_r=0.35, neck_angle=-0.05, head=0.5, head_r=0.22, snout=0.18, snout_r=0.14,
                           leg_r=0.12, paw=0.13, stance="straight", ears="small", ear=0.06, tail="thin",
                           tail_len=0.45, tail_r=0.04, tail_lift=-1.2, horns="straight", horn=0.2, fangs=False,
                           hooves=True, mane=True, coat="coat_bison", belly="coat_bison", feet="paint_black",
                           eyes="paint_black", mane_mat="coat_bison"),
              ["coat_bison"], ("moo", "bellow", "grunt", "bellow"), (1.2, 10.0), (8, 20)),
    "meerkat": ("quad", dict(length=0.28, shoulder=0.13, chest=(0.05, 0.05), hips=(0.05, 0.055), tuck=0.0,
                             neck=0.08, neck_r=0.03, neck_angle=0.6, head=0.07, head_r=0.03, snout=0.04,
                             snout_r=0.018, leg_r=0.014, paw=0.018, stance="straight", ears="small", ear=0.015,
                             tail="thin", tail_len=0.22, tail_r=0.012, tail_lift=-0.3, coat="fur_sand",
                             belly="fur_cream", eyes="paint_black"),
                ["fur_sand"], ("squeak", "squeak", "squeak", "squeak"), (0.6, 3.0), (5, 12)),
    "vulture": ("flyer", dict(body=(0.18, 0.18, 0.32), head=0.08, span=2.4, chord=0.5, hover=6.0, wing="bird",
                              ears=0.0, beak=0.08, tail=0.3, fangs=False, coat="fur_dark", wing_mat="fur_dark",
                              eyes="paint_black", beak_mat="bone", feet="paint_black"),
                ["fur_dark", "fur_brown"], ("screech", "screech", "screech", "squeak"), (0.0, 0.0), (3, 8)),
}


def beast_animal(table, layout, prefix, variant, seed, rng):
    """One animal from a table like ANIMALS on a beast rig, its materials on `layout`."""
    plan, kw, coats, voice, speeds, flock = table[variant][:6]
    cls = beast.Flyer if plan == "flyer" else beast.Quad
    spec = cls(**kw)
    spec.coat = rng.pick(coats)
    spec = spec.scaled(rng.uniform(0.93, 1.07))
    m = (beast.flyer if plan == "flyer" else beast.quadruped)(spec, f"{prefix}_{variant}_{seed}")
    beast._finish(m)
    names = ("alert", "attack", "hurt", "die")
    m.meta.update(atlas=layout, kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)},
                  herd=list(flock))
    if speeds[0]:
        m.meta.update(walk_speed=speeds[0], run_speed=speeds[1])
    return m


def _elephant_head(m):
    """A hanging trunk, tusks curving forward and broad flapping ears on the head."""
    head = m.parts["head"].mesh
    lo, hi = head.bounds()
    z, y = hi[2] - 0.1, lo[1] * 0.3
    head.merge(N.limb([(0.0, y, z), (0.0, y - 0.5, z + 0.35), (0.0, y - 1.15, z + 0.4), (0.0, y - 1.6, z + 0.2)],
                      [0.2, 0.15, 0.11, 0.07], "hide_elephant", 7))
    for sx in (-1, 1):
        head.merge(N.limb([(sx * 0.22, y - 0.15, z - 0.15), (sx * 0.3, y - 0.6, z + 0.25),
                           (sx * 0.26, y - 0.55, z + 0.75)], [0.08, 0.06, 0.02], "bone", 6))
        ear = sphere(0.85, "hide_elephant", 3, 9, (0.0, 0.0, 0.0), (0.1, 1.0, 0.85))
        head.merge(ear.transformed(translate(sx * (hi[0] + 0.15), lo[1] * 0.1, lo[2] + 0.3), rot_y(sx * 0.6)))


def animal(variant="zebra", seed=0):
    """Grassland animals on procibattle.beast rigs (in the "upland" atlas)."""
    m = beast_animal(ANIMALS, LAYOUT, "grassland", variant, seed, _rng("animal", variant, seed))
    if variant == "elephant":
        _elephant_head(m)
        meta_size(m)
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


def herd(variant, seed=0, count=0, centre=(0.0, 0.0), spread=0.0, heading=None):
    """A herd of one grassland or mountain animal: [(variant, seed, (x, z), turn)].
    count 0 picks one in the animal's herd range; spread 0 from the count. They
    face roughly the same way (heading, radians, or from the seed)."""
    table = ANIMALS if variant in ANIMALS else _mountain_animals()
    rng = _rng("herd", variant, seed)
    lo, hi = table[variant][5]
    count = count or rng.randrange(lo, hi + 1)
    size = max(table[variant][1].get("length", 0.6), 0.5)
    spread = spread or size * 1.6 * math.sqrt(count)
    heading = rng.uniform(0, TAU) if heading is None else heading
    out = []
    for i in range(count):
        for _ in range(12):                                            # not on top of one another
            r, a = spread * math.sqrt(rng.random()), rng.uniform(0, TAU)
            p = (centre[0] + math.cos(a) * r, centre[1] + math.sin(a) * r * 0.7)
            if all(math.dist(p, q) > size * 1.1 for _, _, q, _ in out):
                break
        out.append((variant, seed * 101 + i, p, heading + rng.uniform(-0.5, 0.5)))
    return out


def _mountain_animals():
    from .mountain import ANIMALS as MA
    return MA


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["savanna", "dry_grass", "red_earth", "cracked_earth", "prairie", "trail", "waterhole"]


def ground(variant="savanna", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"savanna": "savanna_grass", "dry_grass": "dry_grass", "red_earth": "red_earth",
           "cracked_earth": "cracked_earth", "prairie": "prairie_grass", "trail": "trail",
           "waterhole": "waterhole"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant == "waterhole" else 2.0)
        tufts = {"savanna": ("savanna_grass", 0.6), "prairie": ("prairie_grass", 0.45), "dry_grass": ("dry_grass", 0.4),
                 "red_earth": ("dry_grass", 0.3)}.get(variant)
        if tufts:
            for _ in range(rng.randrange(5, 10)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 6, tufts[1], 0.15, tufts[0], 0.025, 0.45, c=c), translate(0.0, 0.05, 0.0))
    return H.one(f"grassland_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0],
                 water=variant == "waterhole")


PATCHES = ["savanna", "prairie", "waterhole", "kopje", "migration", "homestead"]


def _kit(aid, variant, seed=0, **params):
    """A kit model built through the registry, so a patch keeps its asset names."""
    return registry.build(aid, variant, seed=seed, **params)


def _mixed(a, b, seed, scale=18.0, cut=0.55):
    return lambda i, j, x, z: ("grassland/ground", b if scatter.noise(x, z, scale, seed) > cut else a)


def patch(variant="savanna", seed=0, size=32.0, density=1.0):
    """A square of grassland, size metres a side (8 m steps). savanna: acacias,
    termite mounds and a few grazers; prairie: tall grass, flowers, a lone oak
    and bison; waterhole: animals drinking round a pool; kopje: a lion pride on
    a granite outcrop; migration: a great herd crossing; homestead: round huts,
    a kraal, a wind pump and a trough."""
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

    def herd_of(v, n=0, centre=(0.0, 0.0), spread=0.0):
        for var, s, (x, z), t in herd(v, seed + len(extra), n, centre, spread):
            if max(abs(x), abs(z)) < half - 1.0:
                put(_kit("grassland/animal", var, s), x, z, t)

    grass = L("grassland/plant", {"savanna_grass": 4, "seed_grass": 2, "dry_shrub": 0.6, "aloe": 0.3}, 1.8,
              0.85 * dens, 0.3, 0.5, 4)
    trees = L("grassland/tree", {"acacia": 5, "thorn_bush": 2, "baobab": 0.4, "candelabra": 0.6}, 9.0, 0.7 * dens,
              0.2, 2.0, 5, inset=2.0)
    tiles = _mixed("savanna", "dry_grass", seed)
    if variant == "savanna":
        layers = [trees, grass, L("grassland/feature", {"termite_mound": 2, "boulder": 1}, 12.0, 0.4 * dens, 0.0, 1.5, 3)]
        herd_of(rng.pick(["zebra", "antelope", "giraffe"]), 0, (rng.uniform(-4, 4), rng.uniform(-4, 4)))
    elif variant == "prairie":
        layers = [L("grassland/plant", {"bunchgrass": 4, "seed_grass": 2, "wildflowers": 2, "thistle": 0.5}, 2.0,
                    0.8 * dens, 0.3, 0.5, 4)]
        put(_kit("grassland/tree", "lone_oak", seed), -half / 3, -half / 3, rng.uniform(0, TAU), 3.0)
        herd_of("bison", 0, (half / 4, half / 4), half / 4)
        tiles = _mixed("prairie", "dry_grass", seed, 22.0, 0.65)
    elif variant == "waterhole":
        put(_kit("grassland/feature", "waterhole", seed), 0.0, 0.0, 0.0, 7.5)
        for k, v in enumerate(("elephant", "zebra", "wildebeest", "antelope")[:2 + int(size >= 32) * 2]):
            a = TAU * k / 4 + rng.uniform(-0.3, 0.3)
            herd_of(v, 3 if v == "elephant" else 5, (math.cos(a) * 8.5, math.sin(a) * 8.5), 2.5)
        layers = [trees, grass]
        tiles = lambda i, j, x, z: ("grassland/ground", "red_earth" if math.hypot(x, z) < 9 else  # noqa: E731
                                    ("dry_grass" if scatter.noise(x, z, 18.0, seed) > 0.55 else "savanna"))
    elif variant == "kopje":
        put(_kit("grassland/feature", "kopje", seed), 0.0, 0.0, 0.0, 6.5)
        for k in range(rng.randrange(3, 6)):                           # a pride lazing round the rocks
            a = rng.uniform(0, TAU)
            put(_kit("grassland/animal", "lion", seed + k), math.cos(a) * 6.0, math.sin(a) * 6.0, a + math.pi / 2)
        layers = [L("grassland/tree", {"thorn_bush": 3, "candelabra": 1}, 6.0, 0.6 * dens, 0.2, 1.5, 4), grass]
        tiles = lambda i, j, x, z: ("grassland/ground", "red_earth" if math.hypot(x, z) < 7 else "savanna")  # noqa: E731
    elif variant == "migration":
        herd_of("wildebeest", int(min(40, size * 0.9)), (0.0, 0.0), half * 0.7)
        herd_of("zebra", int(min(16, size * 0.3)), (rng.uniform(-half / 3, half / 3), rng.uniform(-half / 3, half / 3)),
                half * 0.4)
        paths.append(([(-half, -half / 2), (half, half / 2)], 10.0))
        layers = [trees, grass]
        tiles = lambda i, j, x, z: ("grassland/ground", "trail" if abs(z - x / 2) < 4.5 else  # noqa: E731
                                    ("dry_grass" if scatter.noise(x, z, 18.0, seed) > 0.5 else "savanna"))
    elif variant == "homestead":
        for v, (x, z), t in (("round_hut", (-4.5, -3.0), 0.4), ("round_hut", (-1.0, -6.0), 0.0),
                             ("campfire", (-1.5, -1.0), 0.0), ("water_trough", (5.5, 2.0), 1.57),
                             ("hay_bales", (2.5, -5.5), 0.3)):
            put(_kit("grassland/camp", v, seed), x, z, t)
        put(_kit("grassland/camp", "wind_pump", seed), 6.0, -2.5, 0.0)
        if size >= 32:
            put(_kit("grassland/camp", "kraal", seed, radius=5.0), -half + 7.0, half - 7.0, 0.0)
            keep.append((-half + 7.0, half - 7.0, 6.0))
        keep.append((0.0, -2.0, 9.0))
        layers = [trees, grass]
        tiles = lambda i, j, x, z: ("grassland/ground", "red_earth" if math.hypot(x, z + 2) < 8 else  # noqa: E731
                                    ("dry_grass" if scatter.noise(x, z, 18.0, seed) > 0.55 else "savanna"))
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"grassland_patch_{variant}_{seed}", LAYOUT, extra)


register("grassland", "tree", tree, TREES, ("grassland", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="flat-topped acacia, baobab, candelabra succulent tree, lone oak, thorn bush",
         params={"height": Param(0.0, 0.0, 25.0, "height in metres (0: from the seed)")})
register("grassland", "plant", plant, PLANTS, ("grassland", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="tall savanna grass, bunchgrass, seed grass, wildflowers, aloe, thistle and a dry shrub")
register("grassland", "feature", feature, FEATURES, ("grassland", "rock", "prop"), LAYOUT,
         doc="a termite mound, a granite kopje, a boulder, a waterhole, bleached bones and a fallen trunk")
register("grassland", "camp", camp, CAMP, ("grassland", "prop", "building"), LAYOUT, clips=camp_clips,
         doc="canvas lodge on a deck, thorn kraal, round thatched hut, lookout, wind pump, campfire, water trough, "
             "hay bales",
         params={"radius": Param(0.0, 0.0, 20.0, "the kraal's radius in metres (0: 6 m)")})
register("grassland", "animal", animal, list(ANIMALS), ("grassland", "animal", "creature"), LAYOUT,
         clips=animal_clips,
         doc="zebra, antelope, wildebeest, giraffe, elephant, lion, hyena, bison, meerkat and vulture on beast rigs")
register("grassland", "ground", ground, GROUNDS, ("grassland", "tile"), LAYOUT)
register("grassland", "patch", patch, PATCHES, ("grassland", "scatter"), LAYOUT,
         doc="savanna, prairie, a waterhole, a kopje with lions, a migration and a homestead on 8 m ground tiles",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer plants than usual")})
