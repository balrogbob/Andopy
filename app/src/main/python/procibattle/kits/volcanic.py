"""Volcanic kit: fire country. Rock (basalt columns, an obsidian outcrop, a
lava tube's mouth, a pumice boulder, a volcanic bomb, a spatter cone and a
tuff pillar), live vents (a steaming fumarole, a sulfur vent, a churning
lava pool, a fissure of any length, a lava fall, a geyser, a bubbling mud
pot), whole volcanoes for the skyline (a smoking stratovolcano with lava
running down one flank, a broad shield, a flooded caldera and a cinder
cone), trees and plants that come back after the fire, a research station
(an observatory, a sensor mast, a steel grate bridge, a bunker, hazard
posts, a lava barrier and a geothermal pipeline), ground tiles and lava
field, fumarole field, geyser basin, ash waste and research station patches
(atlas layout "ember", shared with the step-pyramid city kit).

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Lava, magma and fire are unlit; anything
with lava or heat says so in meta["hazard"] ("lava", "heat" or "steam").
Vents move: the fumarole and sulfur vent "puff", the lava pool "churn"s,
the lava fall "flow"s, the geyser "erupt"s and the mud pot "bubble"s; the
stratovolcano's plume rolls in "smoke". The fissure, bridge, barrier and
pipeline run along +x from x = 0 with "end_a" / "end_b" sockets. Ground
tiles are 8 x 8 m, top surface at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from ..mesh import Mesh, box, cylinder, flat_poly, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import floor, meta_size
from .mountain import _jag, terrain

LAYOUT = "ember"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("volcanic", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _solid(m, part="body", shrink=0.9):
    lo, hi = m.parts[part].mesh.bounds()
    asm.box_collider(m, part, (lo[0] * shrink, 0.0, lo[2] * shrink), (hi[0] * shrink, hi[1], hi[2] * shrink))


def _puffs(rng, base, n, r, rise, mat="steam", drift=0.25):
    """A column of soft blobs rising from base, swelling as they go."""
    m = Mesh()
    for i in range(n):
        t = i / max(n - 1, 1)
        c = (base[0] + rng.uniform(-drift, drift) * t * 3, base[1] + rise * t, base[2] + rng.uniform(-drift, drift) * t * 3)
        m.merge(N.blob(c, r * (0.6 + 1.2 * t), mat, rng, (1.0, 0.8, 1.0), 0.25, 3, 7))
    return m


# --------------------------------------------------------------------------- rock

ROCKS = ["basalt_columns", "obsidian_outcrop", "lava_tube", "pumice_boulder", "lava_bomb", "spatter_cone",
         "tuff_pillar"]


def rock(variant="basalt_columns", seed=0, height=0.0):
    """Volcanic rock. basalt_columns: a cluster of six-sided columns stepping
    up to a "top" socket (height sets the tallest, 0: from the seed);
    lava_tube: a tunnel mouth with an "entrance" socket; spatter_cone: a
    chimney of spatter glowing inside (a "light" socket)."""
    rng = _rng("rock", variant, seed)
    m = _model(f"volcanic_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "basalt_columns":
            top = height or rng.uniform(3.0, 6.0)
            w = 0.42
            best = (0.0, 0.0, 0.0)
            for i in range(-3, 4):
                for j in range(-3, 4):
                    x, z = (i + 0.5 * (j % 2)) * w * 1.73, j * w * 1.5
                    d = math.hypot(x, z)
                    if d > 2.6 + rng.uniform(-0.3, 0.3):
                        continue
                    hh = max(0.3, top * (1.0 - d / 3.2) * rng.uniform(0.75, 1.05))
                    col = cylinder(w, w, hh, "basalt", 6, "y", (x, hh / 2 - 0.03, z), cap_mats=("basalt", "pahoehoe"))
                    b.merge(col)
                    if hh > best[1]:
                        best = (x, hh, z)
            asm.add_socket(m, "top", best, (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta["top"] = round(best[1], 3)
        elif variant == "obsidian_outcrop":
            b.merge(_jag(N.rock(rng, 1.4, "basalt", 0.6, 0.15, 0.05, 4, 7), rng, 0.1))
            for k in range(rng.randrange(5, 9)):                         # glassy black shards
                a, d = rng.uniform(0, TAU), rng.uniform(0.2, 1.2)
                shard = N.rock(rng, rng.uniform(0.4, 0.8), "obsidian", 2.2, 0.1, 0.05, 3, 5,
                               (math.cos(a) * d, math.sin(a) * d))
                b.merge(_jag(shard, rng, 0.12))
        elif variant == "lava_tube":
            R, depth = 2.4, 5.0
            for z in (0.0, 1.25, 2.5, 3.75):                             # rough blocks arched over the floor
                for k in range(9):
                    a = math.pi * (k + 0.5) / 9
                    c = (math.cos(a) * R, math.sin(a) * R, -z)
                    blk = box(1.0, 0.9, 1.3, rng.pick(["pahoehoe", "basalt"]), center=c)
                    b.merge(_jag(blk, rng, 0.14))
            hump = terrain(R * 4, depth + 2, 10, 8, lambda x, z: max(0.0, (R + 1.0) * (1 - (x / (R * 2)) ** 2)
                                                                    - 0.15) if -depth - 0.5 < z < -0.3 else 0.0,
                           lambda x, y, z, ny: "pahoehoe" if ny > 0.6 else "aa_lava")
            b.merge(hump.transformed(translate(0.0, 0.0, -depth / 2)))
            flat_poly([(-R, 0.5), (R, 0.5), (R, -depth), (-R, -depth)], 0.04, "cinder", cell=2.0, mesh=b)
            b.merge(box(R * 2, R * 1.2, 0.2, "paint_black", center=(0.0, R * 0.6, -depth + 0.4)))   # the dark within
            asm.add_socket(m, "entrance", (0.0, 0.05, 0.6), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(tunnel=True, mouth=[round(2 * R, 2), round(R, 2)])
        elif variant == "pumice_boulder":
            b.merge(N.rock(rng, rng.uniform(0.6, 1.2), "pumice", 0.8, 0.22, 0.06, 4, 8))
        elif variant == "lava_bomb":
            L = rng.uniform(0.8, 1.4)
            bomb = sphere(L * 0.4, rng.pick(["basalt", "scoria"]), 4, 9, (0.0, L * 0.25, 0.0), (1.8, 0.9, 1.0))
            b.merge(_jag(bomb, rng, 0.06))
            for s in (-1, 1):                                            # the twisted tails it spun as it flew
                b.merge(N.limb([(s * L * 0.6, L * 0.25, 0.0), (s * L * 0.9, L * 0.3, 0.05)], [L * 0.15, 0.03],
                               "basalt", 5))
        elif variant == "spatter_cone":
            h = rng.uniform(1.8, 2.8)
            b.merge(_jag(N.limb([(0.0, -0.05, 0.0), (0.0, h * 0.5, 0.0), (0.0, h, 0.0)], [1.4, 0.9, 0.45], "scoria", 9,
                                caps=False), rng, 0.12))
            b.merge(cylinder(0.4, 0.4, 0.05, "magma", 9, "y", (0.0, h - 0.25, 0.0)))     # glowing within
            for _ in range(6):
                a = rng.uniform(0, TAU)
                b.merge(N.rock(rng, rng.uniform(0.15, 0.3), "scoria", 0.7, c=(math.cos(a) * 1.7, math.sin(a) * 1.7)))
            asm.add_socket(m, "light", (0.0, h, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta["hazard"] = "heat"
        elif variant == "tuff_pillar":
            h = height or rng.uniform(4.0, 7.0)
            col = N.limb([(0.0, -0.1, 0.0), (0.1, h * 0.5, 0.0), (0.0, h, 0.05)], [1.1, 0.7, 0.55], "tuff", 8)
            b.merge(_jag(col, rng, 0.1))
            b.merge(_jag(N.rock(rng, 0.95, "basalt", 0.45, 0.1, 0.0, 3, 7), rng, 0.08).transformed(
                translate(0.0, h - 0.2, 0.0)))                           # the hard cap that saved it
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant != "lava_tube":
        _solid(m)
    else:
        asm.box_collider(m, "body", (-3.4, 0.0, -5.5), (-2.0, 3.4, 0.5))
        asm.box_collider(m, "body", (2.0, 0.0, -5.5), (3.4, 3.4, 0.5))
    return m


# --------------------------------------------------------------------------- vents

VENTS = ["fumarole", "sulfur_vent", "lava_pool", "fissure", "lava_fall", "geyser", "mud_pot"]


def vent(variant="fumarole", seed=0, length=0.0):
    """Live vents. fissure: a glowing crack `length` metres along +x (0: 8 m)
    between ramparts of spatter. The geyser stands mid-eruption; in "erupt" its
    column sinks to a spout and surges back."""
    rng = _rng("vent", variant, seed)
    m = _model(f"volcanic_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant in ("fumarole", "sulfur_vent"):
            sul = variant == "sulfur_vent"
            for k in range(rng.randrange(5, 8)):                         # a crusty mound round the vent
                a = TAU * k / 6 + rng.uniform(-0.3, 0.3)
                d = rng.uniform(0.5, 1.2)
                b.merge(N.rock(rng, rng.uniform(0.35, 0.6), "sulfur_crust" if (sul or k % 2) else "fumarole_clay",
                               0.6, 0.15, 0.04, 3, 7, (math.cos(a) * d, math.sin(a) * d)))
            flat_poly(N.oval(1.8, 1.6, 10, rng, 0.1), 0.03, "fumarole_clay", cell=2.0, mesh=b)
            b.merge(cylinder(0.22, 0.3, 0.3, "char", 8, "y", (0.0, 0.1, 0.0)))
            plume = _puffs(rng, (0.0, 0.3, 0.0), 5 if sul else 7, 0.25, 2.2 if sul else 3.6)
            m.add("plume", plume, offset=(0.0, 0.0, 0.0), parent="body")
            H.joint(m, "plume", "y", 0.0, 0.5, kind="slide")
            m.meta["hazard"] = "steam"
        elif variant == "lava_pool":
            rx, rz = rng.uniform(1.8, 2.6), rng.uniform(1.5, 2.2)
            N.water(b, N.oval(rx, rz, 14, rng, 0.08), 0.12, "magma")
            for k in range(14):                                          # a crusted rim of cooled rock
                a = TAU * k / 14
                b.merge(N.rock(rng, rng.uniform(0.35, 0.55), rng.pick(["lava_crust", "basalt"]), 0.55,
                               c=(math.cos(a) * (rx + 0.3), math.sin(a) * (rz + 0.3))))
            crust = Mesh()
            for _ in range(rng.randrange(3, 6)):                         # plates of skin drifting on the melt
                a, d = rng.uniform(0, TAU), rng.uniform(0.2, 0.9)
                c = (math.cos(a) * d * rx * 0.6, math.sin(a) * d * rz * 0.6)
                flat_poly(N.oval(rng.uniform(0.3, 0.5), rng.uniform(0.25, 0.4), 6, rng, 0.2, c), 0.15, "lava_crust",
                          mesh=crust)
            m.add("crust", crust, parent="body")
            H.joint(m, "crust", "y", 0.0, TAU / 8, spin=TAU / 8)
            asm.add_socket(m, "light", (0.0, 0.6, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta.update(hazard="lava", lava=True, pool=[round(rx, 2), round(rz, 2)])
        elif variant == "fissure":
            L = length or 8.0
            n = max(4, int(L / 0.8))
            crack = [(L * i / n, 0.4 * math.sin(i * 1.3 + rng.uniform(-0.3, 0.3))) for i in range(n + 1)]
            for (x0, z0), (x1, z1) in zip(crack, crack[1:]):              # the glowing crack and its ramparts
                w = rng.uniform(0.25, 0.45)
                flat_poly([(x0, z0 - w), (x1, z1 - w), (x1, z1 + w), (x0, z0 + w)], 0.02, "magma", mesh=b)
                for s in (-1, 1):
                    b.merge(N.rock(rng, rng.uniform(0.35, 0.6), rng.pick(["scoria", "aa_lava", "lava_crust"]), 0.6,
                                   c=((x0 + x1) / 2, (z0 + z1) / 2 + s * (w + 0.45))))
            asm.add_socket(m, "end_a", (0.0, 0.0, crack[0][1]), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, 0.0, crack[-1][1]), (1.0, 0.0, 0.0), part="body", kind="path")
            m.meta.update(hazard="lava", lava=True, length=L)
        elif variant == "lava_fall":
            h = rng.uniform(3.0, 4.5)
            ledge = box(5.0, h, 3.0, "basalt", center=(0.0, h / 2 - 0.05, -2.0))
            b.merge(_jag(ledge, rng, 0.2))
            flat_poly(N.oval(2.2, 1.6, 12, rng, 0.1, (0.0, 1.4)), 0.08, "magma", mesh=b)      # the pool below
            for k in range(10):
                a = TAU * k / 10
                b.merge(N.rock(rng, 0.35, "lava_crust", 0.55, c=(math.cos(a) * 2.5, 1.4 + math.sin(a) * 1.9)))
            flow = Mesh()
            path = [(0.0, h + 0.05, -2.2), (0.0, h + 0.02, -0.6), (0.0, h * 0.6, -0.35), (0.0, h * 0.25, -0.2),
                    (0.0, 0.1, 0.6)]
            N.strip(path, [0.9, 1.0, 0.9, 1.1, 1.4], "magma", m=flow)
            m.add("flow", flow, parent="body")
            H.joint(m, "flow", "z", -0.05, 0.05, kind="slide")
            asm.add_socket(m, "light", (0.0, h * 0.5, 0.2), (0.0, 0.0, 1.0), part="body", kind="light")
            asm.box_collider(m, "body", (-2.5, 0.0, -3.5), (2.5, h, -0.5))
            m.meta.update(hazard="lava", lava=True)
        elif variant == "geyser":
            R = rng.uniform(2.2, 3.0)
            for k in range(3):                                           # sinter terraces stepping up to the vent
                r = R * (1 - k * 0.28)
                b.merge(cylinder(r, r + 0.15, 0.18, "sinter", 14, "y", (0.0, 0.09 + k * 0.18, 0.0)))
            N.water(b, N.oval(0.7, 0.7, 10), 0.56, "hot_spring")
            col = Mesh()
            col.merge(cylinder(0.35, 0.25, 6.0, "hot_spring", 9, "y", (0.0, 3.0, 0.0)))
            col.merge(_puffs(rng, (0.0, 6.0, 0.0), 4, 0.6, 2.0, "steam", 0.15))
            m.add("column", col, parent="body")
            H.joint(m, "column", "y", -6.6, 0.0, kind="slide")              # sinks to a spout, surges back
            m.meta.update(hazard="steam", water=True)
        elif variant == "mud_pot":
            rx = rng.uniform(1.2, 1.8)
            flat_poly(N.oval(rx + 0.6, rx + 0.4, 12, rng, 0.1), 0.03, "fumarole_clay", cell=2.0, mesh=b)
            N.water(b, N.oval(rx, rx * 0.85, 12, rng, 0.08), 0.06, "mud")
            for k in range(3):                                           # bubbles that swell and burst
                a = rng.uniform(0, TAU)
                bub = sphere(0.18 + 0.06 * k, "mud", 3, 7, (0.0, 0.0, 0.0), (1.0, 0.7, 1.0), hemisphere=True)
                part = f"bubble_{k}"
                m.add(part, bub, offset=(math.cos(a) * rx * 0.5, 0.0, math.sin(a) * rx * 0.4), parent="body")
                H.joint(m, part, "y", -0.1, 0.07, kind="slide")
            m.meta["hazard"] = "heat"
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def vent_clips(variant, seed, **params):
    name = {"fumarole": "puff", "sulfur_vent": "puff", "lava_pool": "churn", "fissure": None, "lava_fall": "flow",
            "geyser": "erupt", "mud_pot": "bubble"}[variant]
    if not name:
        return H.idle(lambda: vent(variant, seed, **params))
    return asm.joint_clips(lambda: vent(variant, seed, **params), 8, 6, name)


# --------------------------------------------------------------------------- volcanoes

PEAKS = ["stratovolcano", "shield", "caldera", "cinder_cone"]


def peak(variant="stratovolcano", seed=0, height=0.0):
    """A whole volcano: a steep stratovolcano smoking from its crater with
    lava running down one flank, a broad shield volcano veined with lava, a
    caldera holding a lake, a small steep cinder cone. A "summit" socket sits
    on the crater rim; meta["crater"] is [x, z, radius, floor height].
    height 0 picks one from the seed; the footprint grows with it."""
    rng = _rng("peak", variant, seed)
    m = _model(f"volcanic_peak_{variant}_{seed}", "terrain")
    base = {"stratovolcano": 50.0, "shield": 22.0, "caldera": 30.0, "cinder_cone": 16.0}[variant]
    h = height or base * rng.uniform(0.85, 1.15)
    k = h / base
    w = {"stratovolcano": 100.0, "shield": 120.0, "caldera": 110.0, "cinder_cone": 48.0}[variant] * k
    s = rng.randrange(1 << 20)
    R = w * 0.46
    crater = {"stratovolcano": 0.08, "shield": 0.12, "caldera": 0.34, "cinder_cone": 0.22}[variant] * w
    sink = {"stratovolcano": 0.12, "shield": 0.06, "caldera": 0.45, "cinder_cone": 0.3}[variant] * h
    power = {"stratovolcano": 1.6, "shield": 0.7, "caldera": 1.2, "cinder_cone": 1.1}[variant]
    heading = rng.uniform(0, TAU)

    def edge(x, z):
        return max(0.0, min(1.0, (w / 2 - abs(x)) / (w * 0.08), (w / 2 - abs(z)) / (w * 0.08)))

    def hf(x, z):
        r = math.hypot(x, z)
        noise = (scatter.noise(x, z, 8.0 * k, s) - 0.5) * h * 0.06
        if r > crater:
            t = max(0.0, 1.0 - (r - crater) / (R - crater))
            v = h * t ** power + noise * t
        else:                                                           # down into the crater
            v = h - sink * (1.0 - (r / crater) ** 2)
        return edge(x, z) * max(0.0, v)

    lava_side = variant in ("stratovolcano", "shield")

    def lava_here(x, z, y):
        if not lava_side or y > h * 0.97:
            return False
        a = math.atan2(z, x)
        off = abs(((a - heading + math.pi) % TAU) - math.pi)
        wiggle = (scatter.noise(x, z, 6.0 * k, s + 5) - 0.5) * 0.25
        return abs(off + wiggle) < (0.07 if variant == "stratovolcano" else 0.12) and y > h * 0.1

    def pick(x, y, z, ny):
        r = math.hypot(x, z)
        if r < crater * 1.05:
            return "cinder" if variant != "caldera" else "basalt"
        if lava_here(x, z, y):
            return "lava"
        if ny < 0.5:
            return "basalt" if scatter.noise(x, z, 7.0, s + 3) > 0.45 else "aa_lava"
        if y > h * 0.6:
            return "ash" if variant != "cinder_cone" else "scoria"
        if y < h * 0.18 and ny > 0.75:
            return "ash_grass" if scatter.noise(x, z, 10.0, s + 4) > 0.35 else "grass"
        return {"stratovolcano": "ash", "shield": "pahoehoe", "caldera": "tuff", "cinder_cone": "cinder"}[variant]

    b = Mesh()
    with uv_density(1.0):
        terrain(w, w, 32, 32, hf, pick, b)
        floor_y = h - sink
        if variant in ("stratovolcano", "shield"):                      # a lava lake in the crater
            N.water(b, N.oval(crater * 0.6, crater * 0.6, 12), floor_y + 0.3, "magma")
        elif variant == "caldera":                                       # a lake filling the caldera
            N.water(b, N.oval(crater * 0.85, crater * 0.85, 18), floor_y + sink * 0.35, "hot_spring")
    m.add("body", b)
    rim = (math.cos(heading + math.pi) * crater, h, math.sin(heading + math.pi) * crater)
    asm.add_socket(m, "summit", rim, (0.0, 1.0, 0.0), part="body", kind="spawn")
    if variant in ("stratovolcano", "shield"):
        asm.add_socket(m, "light", (0.0, floor_y + 1.0, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
    if variant == "stratovolcano":
        plume = _puffs(rng, (0.0, 0.0, 0.0), 6, h * 0.1, h * 0.7, "ash_cloud", 0.6)
        m.add("plume", plume, offset=(0.0, h, 0.0), parent="body")
        H.joint(m, "plume", "y", -0.2, 0.2)
    meta_size(m)
    m.meta.update(crater=[0.0, 0.0, round(crater, 2), round(floor_y, 2)], backdrop=True,
                  hazard="lava" if variant != "caldera" else "heat")
    return m


def peak_clips(variant, seed, **params):
    if variant == "stratovolcano":
        return asm.joint_clips(lambda: peak(variant, seed, **params), 8, 4, "smoke")
    return H.idle(lambda: peak(variant, seed, **params))


# --------------------------------------------------------------------------- trees and plants

TREES = ["dead_tree", "charred_stump", "pioneer_tree"]


def tree(variant="dead_tree", seed=0, height=0.0):
    """Trees after the fire: a dead tree burnt black, a charred stump and a
    gnarled pioneer tree tufted with red flowers. height 0: from the seed."""
    rng = _rng("tree", variant, seed)
    m = _model(f"volcanic_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    h = height or {"dead_tree": 7.0, "charred_stump": 1.4, "pioneer_tree": 6.0}[variant] * rng.uniform(0.85, 1.15)
    r = 0.25
    with uv_density(1.0):
        if variant == "dead_tree":
            t, top = N.trunk(h, r, 0.06, rng, "charred_wood", 0.1, 4, 7, 0.25)
            b.merge(t)
            for _ in range(rng.randrange(4, 7)):
                y = rng.uniform(0.35, 0.9) * h
                a = rng.uniform(0, TAU)
                L = rng.uniform(0.8, 2.0) * (1.1 - y / h)
                end = (math.cos(a) * L, y + L * 0.6, math.sin(a) * L)
                crown.merge(N.limb([(0.0, y, 0.0), end], [0.08, 0.015], "charred_wood", 4))
                crown.merge(N.limb([end, (end[0] * 1.2, end[1] + 0.4, end[2] * 1.2 + 0.2)], [0.015, 0.005], "char", 3))
            pivot = (0.0, h * 0.5, 0.0)
        elif variant == "charred_stump":
            r = 0.4
            t, top = N.trunk(h, r, r * 0.8, rng, "charred_wood", 0.05, 2, 8, 0.4)
            b.merge(t)
            b.merge(cylinder(r * 0.75, r * 0.75, 0.04, "char", 8, "y", (top[0], h + 0.01, top[2])))
            crown.merge(N.limb([(0.0, h * 0.7, 0.0), (0.6, h * 0.9, 0.2)], [0.08, 0.02], "charred_wood", 4))
            for _ in range(3):                                           # green shoots coming back at its foot
                a = rng.uniform(0, TAU)
                crown.merge(N.tuft(rng, 6, 0.4, 0.1, "pioneer_fern", 0.04, 0.5, (math.cos(a) * 0.6, math.sin(a) * 0.6)))
            pivot = (0.0, 0.0, 0.0)
        elif variant == "pioneer_tree":
            r = 0.18
            t, top = N.trunk(h * 0.45, r, r * 0.7, rng, "bark_dark", 0.2, 3, 6, 0.2)
            b.merge(t)
            for _ in range(rng.randrange(4, 6)):                         # crooked limbs, puffs of leaf and flower
                a = rng.uniform(0, TAU)
                L = h * rng.uniform(0.3, 0.45)
                mid = (top[0] + math.cos(a) * L * 0.5, top[1] + L * 0.2, top[2] + math.sin(a) * L * 0.5)
                end = (top[0] + math.cos(a + 0.4) * L, top[1] + L * 0.55, top[2] + math.sin(a + 0.4) * L)
                crown.merge(N.limb([top, mid, end], [r * 0.6, r * 0.4, r * 0.2], "bark_dark", 5))
                crown.merge(N.blob(end, h * 0.12, "leaves_dark", rng, (1.3, 0.8, 1.3), 0.3, 3, 7))
                for _ in range(4):
                    c = (end[0] + rng.uniform(-0.6, 0.6), end[1] + rng.uniform(0.1, 0.6), end[2] + rng.uniform(-0.6, 0.6))
                    crown.merge(sphere(0.14, "paint_red", 2, 6, c))
            pivot = top
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    N.sway(m, floor(crown), pivot, 0.01 if variant != "pioneer_tree" else 0.025)
    meta_size(m)
    m.meta["trunk_radius"] = round(r, 3)
    asm.box_collider(m, "body", (-r, 0.0, -r), (r, min(h, 4.0), r))
    return m


def tree_clips(variant, seed):
    return asm.joint_clips(lambda: tree(variant, seed), 8, 4, "sway")


PLANTS = ["fern", "fireweed", "ash_grass", "silver_rosette", "lichen_crust", "scrub"]


def plant(variant="fern", seed=0):
    """The first plants back on the lava; their leaves rock in "sway"."""
    rng = _rng("plant", variant, seed)
    m = _model(f"volcanic_{variant}_{seed}", "plant")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    k = rng.uniform(0.85, 1.15)
    with uv_density(1.0):
        if variant == "fern":
            for j in range(rng.randrange(7, 11)):                        # arching fronds from one crown
                a = TAU * j / 9 + rng.uniform(-0.2, 0.2)
                N.strip(N.arc((0.0, 0.05, 0.0), a, 0.9 * k, 0.5 * k, 0.4 * k, 5), [0.05, 0.28, 0.3, 0.22, 0.12, 0.0],
                        "pioneer_fern", m=crown)
        elif variant == "fireweed":
            crown.merge(N.tuft(rng, 10, 0.4 * k, 0.25, "ash_grass", 0.03, 0.4))
            for _ in range(rng.randrange(4, 7)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.25)
                base = (math.cos(a) * d, -0.02, math.sin(a) * d)
                top = (base[0], rng.uniform(0.8, 1.2) * k, base[2])
                crown.merge(N.limb([base, top], [0.015, 0.01], "pioneer_fern", 3))
                crown.merge(cylinder(0.07, 0.02, 0.45 * k, "fireweed", 6, "y", (top[0], top[1] - 0.05, top[2])))
        elif variant == "ash_grass":
            crown.merge(N.tuft(rng, 16, 0.45 * k, 0.3, "ash_grass", 0.03, 0.5))
        elif variant == "silver_rosette":
            for j in range(rng.randrange(18, 26)):                       # a ball of silver blades
                a = rng.uniform(0, TAU)
                rise = rng.uniform(0.1, 0.6)
                N.strip(N.arc((0.0, 0.1, 0.0), a, 0.5 * k, rise, 0.05, 3), [0.08, 0.06, 0.03, 0.0], "silver_rosette", m=b)
            if rng.random() < 0.6:                                       # its once-in-a-lifetime flower spike
                crown.merge(cylinder(0.18, 0.05, 1.4 * k, "fireweed", 8, "y", (0.0, 0.5 + 0.7 * k, 0.0)))
        elif variant == "lichen_crust":
            for _ in range(rng.randrange(4, 8)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.6)
                b.merge(N.rock(rng, rng.uniform(0.12, 0.25), rng.pick(["lichen", "moss"]), 0.25,
                               c=(math.cos(a) * d, math.sin(a) * d)))
        elif variant == "scrub":
            for _ in range(rng.randrange(6, 10)):
                a = rng.uniform(0, TAU)
                L = rng.uniform(0.4, 0.9) * k
                end = (math.cos(a) * L * 0.7, L, math.sin(a) * L * 0.7)
                b.merge(N.limb([(0.0, -0.02, 0.0), end], [0.03, 0.01], "twigs", 3))
                crown.merge(N.blob(end, 0.18, "leaves_dark", rng, (1.2, 0.8, 1.2), 0.3, 2, 6))
        else:
            raise ValueError(variant)
    N.sway(m, floor(crown), (0.0, 0.0, 0.0), 0.05)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def plant_clips(variant, seed):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- the research station

STRUCTURES = ["observatory", "sensor_mast", "grate_bridge", "bunker", "hazard_post", "barrier", "pipeline"]


def structure(variant="observatory", seed=0, length=0.0):
    """A volcano research station. observatory: a white dome on a concrete
    drum (a "door" socket); sensor_mast: a lattice mast whose beacon blinks
    in "blink"; grate_bridge, barrier and pipeline run `length` metres along
    +x (0: 10, 6 and 16 m) with "end_a" / "end_b" sockets, the bridge walkable
    at meta["deck"]; bunker: a half-buried concrete shelter (a "door")."""
    m = _model(f"volcanic_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "observatory":
            R, wh = 3.0, 3.2
            b.merge(cylinder(R, R, wh, "concrete", 16, "y", (0.0, wh / 2, 0.0)))
            b.merge(cylinder(R + 0.15, R + 0.15, 0.15, "galvanised", 16, "y", (0.0, wh + 0.07, 0.0)))
            dome = sphere(R, "observatory_white", 6, 16, (0.0, wh + 0.1, 0.0), hemisphere=True)
            b.merge(dome)
            for i in range(5):                                           # the shutter slit up the dome
                a = 0.25 + i * 0.25
                b.merge(box(0.8, 0.06, 0.7, "paint_black", center=(0.0, wh + 0.1 + R * math.sin(a) + 0.02,
                                                                  R * math.cos(a) + 0.02)))
            H.door(b, (0.0, 0.0, R), (0.0, 1.0), 1.0, 2.1, "galvanised", "paint_black", 0.06)
            for i in range(3):
                b.merge(box(1.4, 0.15 * (3 - i), 0.4, "concrete", center=(0.0, 0.075 * (3 - i), R + 0.2 + i * 0.4)))
            asm.add_socket(m, "door", (0.0, 0.0, R + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["floor"] = 0.0
        elif variant == "sensor_mast":
            hh = 7.0
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 0.6, -0.05, sz * 0.6), (sx * 0.15, hh, sz * 0.15)], [0.04, 0.03],
                                   "galvanised", 4))
            for i in range(1, 6):
                y, half = hh * i / 6, 0.6 - 0.45 * i / 6
                for s in (-1, 1):
                    b.merge(cylinder(0.02, 0.02, half * 2, "galvanised", 4, "x", (0.0, y, s * half)))
                    b.merge(cylinder(0.02, 0.02, half * 2, "galvanised", 4, "z", (s * half, y, 0.0)))
            b.merge(box(0.6, 0.8, 0.4, "galvanised", center=(0.0, 1.2, 0.5)))           # instrument boxes
            b.merge(box(0.5, 0.5, 0.5, "hazard_stripe", center=(0.8, 0.25, 0.8)))
            b.merge(N.limb([(0.0, hh, 0.0), (0.0, hh + 1.2, 0.0)], [0.02, 0.02], "metal", 4))   # an antenna
            beacon = sphere(0.14, "glow", 3, 8)
            m.add("beacon", beacon, offset=(0.0, hh + 0.2, 0.0), parent="body")
            H.joint(m, "beacon", "y", 0.0, TAU, spin=TAU)
            asm.add_socket(m, "light", (0.0, hh + 0.2, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            asm.box_collider(m, "body", (-0.6, 0.0, -0.6), (0.6, hh, 0.6))
        elif variant == "grate_bridge":
            L = length or 10.0
            y = 0.6
            b.merge(box(L, 0.08, 1.4, "steel_grate", center=(L / 2, y, 0.0)))
            for s in (-1, 1):
                b.merge(box(L, 0.2, 0.08, "galvanised", center=(L / 2, y - 0.05, s * 0.72)))
                b.merge(cylinder(0.03, 0.03, L, "galvanised", 4, "x", (L / 2, y + 1.05, s * 0.7)))
                for x in [i * L / max(1, int(L / 1.5)) for i in range(int(L / 1.5) + 1)]:
                    b.merge(box(0.06, 1.05, 0.06, "hazard_stripe", center=(x, y + 0.52, s * 0.7)))
            for x in (0.0, L):
                b.merge(box(1.0, y, 1.8, "concrete", center=(x, y / 2 - 0.05, 0.0)))
            asm.add_socket(m, "end_a", (0.0, y + 0.04, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, y + 0.04, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            asm.box_collider(m, "body", (0.0, y - 0.04, -0.7), (L, y + 0.04, 0.7))
            m.meta.update(length=L, walkable=True, deck=round(y + 0.04, 3))
        elif variant == "bunker":
            w, d, hh = 5.0, 4.0, 2.4
            b.merge(box(w, hh, d, "concrete", center=(0.0, hh / 2, 0.0)))
            b.merge(box(w + 0.4, 0.3, d + 0.4, "concrete", center=(0.0, hh + 0.15, 0.0)))
            mound = terrain(w + 4, d + 4, 10, 8, lambda x, z: min(hh + 0.2, max(0.0, (hh + 0.3) * 2.2 * (
                1 - max(abs(x) / (w / 2 + 2), abs(z) / (d / 2 + 2))))) if z < d / 2 - 0.2 else 0.0,
                            lambda x, y, z, ny: "ash" if ny > 0.6 else "cinder")
            b.merge(mound)
            H.door(b, (0.0, 0.0, d / 2), (0.0, 1.0), 1.0, 1.9, "galvanised", "hazard_stripe", 0.08)
            b.merge(box(1.2, 0.15, 0.08, "glass", center=(1.6, 1.8, d / 2 + 0.01)))     # a viewing slot
            asm.add_socket(m, "door", (0.0, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(floor=0.0, shelter=True)
        elif variant == "hazard_post":
            for x in (-1.0, 1.0):
                b.merge(cylinder(0.08, 0.08, 1.1, "hazard_stripe", 8, "y", (x, 0.55, 0.0)))
                b.merge(cylinder(0.2, 0.2, 0.12, "concrete", 8, "y", (x, 0.06, 0.0)))
            pts = [(-1.0 + 2.0 * i / 10, 0.95 - 0.15 * math.sin(math.pi * i / 10), 0.0) for i in range(11)]
            b.merge(N.limb(pts, [0.025] * 11, "rust", 4, caps=False))
            b.merge(box(0.4, 0.4, 0.03, "paint_red", center=(0.0, 0.62, 0.03)))         # a plain red warning plate
        elif variant == "barrier":
            L = length or 6.0
            n = max(1, int(L / 2.0))
            for i in range(n):                                           # precast blocks set end to end
                x = (i + 0.5) * L / n
                b.merge(box(L / n - 0.06, 1.0, 0.6, "concrete", center=(x, 0.5, 0.0), top=(1.0, 0.45)))
                b.merge(box(L / n - 0.4, 0.15, 0.02, "hazard_stripe", center=(x, 0.75, 0.2)))
            asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            asm.box_collider(m, "body", (0.0, 0.0, -0.3), (L, 1.0, 0.3))
            m.meta["length"] = L
        elif variant == "pipeline":
            L = length or 16.0
            y = 1.1
            b.merge(cylinder(0.3, 0.3, L, "galvanised", 10, "x", (L / 2, y, 0.0)))
            for i in range(int(L / 4) + 1):
                x = min(L, i * 4.0)
                b.merge(box(0.12, y - 0.25, 0.12, "rust", center=(x, (y - 0.25) / 2, 0.0)))
                b.merge(box(0.7, 0.12, 0.2, "rust", center=(x, y - 0.3, 0.0)))
                b.merge(cylinder(0.34, 0.34, 0.08, "metal", 10, "x", (x, y, 0.0)))     # flanges
            b.merge(cylinder(0.05, 0.05, 0.5, "metal", 6, "y", (L / 2, y + 0.5, 0.0)))   # a valve and its wheel
            b.merge(cylinder(0.22, 0.22, 0.04, "paint_red", 10, "y", (L / 2, y + 0.75, 0.0)))
            asm.add_socket(m, "end_a", (0.0, y, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, y, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            asm.box_collider(m, "body", (0.0, 0.0, -0.35), (L, y + 0.35, 0.35))
            m.meta["length"] = L
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant in ("observatory", "bunker", "hazard_post"):
        _solid(m)
    return m


def structure_clips(variant, seed, **params):
    if variant == "sensor_mast":
        return asm.joint_clips(lambda: structure(variant, seed, **params), 8, 4, "blink")
    return H.idle(lambda: structure(variant, seed, **params))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["basalt", "pahoehoe", "aa_lava", "cinder", "ash", "scoria", "sulfur", "lava", "sinter", "ash_grass"]


def ground(variant="basalt", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. The lava tile is
    meta["lava"] and meta["hazard"] == "lava"."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"sulfur": "sulfur_crust"}.get(variant, variant)
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant in ("lava", "pahoehoe") else 2.0)
        if variant in ("aa_lava", "cinder", "scoria"):
            for _ in range(rng.randrange(4, 9)):
                m.merge(N.rock(rng, rng.uniform(0.12, 0.35), rng.pick(["aa_lava", "basalt", "scoria"]), 0.6,
                               c=(rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))), translate(0.0, 0.05, 0.0))
        elif variant == "ash_grass":
            for _ in range(rng.randrange(5, 9)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 6, 0.3, 0.15, "ash_grass", 0.025, 0.45, c=c), translate(0.0, 0.05, 0.0))
    lava = variant == "lava"
    return H.one(f"volcanic_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0], lava=lava,
                 hazard="lava" if lava else None)


PATCHES = ["lava_field", "fumarole_field", "geyser_basin", "ash_waste", "research_station"]


def _kit(aid, variant, seed=0, **params):
    """A kit model built through the registry, so a patch keeps its asset names."""
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="lava_field", seed=0, size=32.0, density=1.0):
    """A square of volcanic country, size metres a side (8 m steps).
    lava_field: fresh flows with a fissure, a lava pool and spatter cones;
    fumarole_field: steaming vents on bleached ground; geyser_basin: geysers,
    hot springs and mud pots on sinter; ash_waste: dead trees in grey ash;
    research_station: an observatory, a mast and a bunker behind barriers."""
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

    def noisy(a, b, scale_=14.0, cut=0.55):
        return lambda i, j, x, z: ("volcanic/ground", b if scatter.noise(x, z, scale_, seed) > cut else a)

    plants = L("volcanic/plant", {"fern": 2, "ash_grass": 3, "silver_rosette": 0.6, "lichen_crust": 2, "fireweed": 1,
                                  "scrub": 1}, 2.2, 0.55 * dens, 0.4, 0.5, 4)
    rocks = L("volcanic/rock", {"lava_bomb": 2, "pumice_boulder": 2, "obsidian_outcrop": 0.6}, 7.0, 0.5 * dens, 0.0,
              1.4, 3)
    if variant == "lava_field":
        L_f = size * 0.7
        put(_kit("volcanic/vent", "fissure", seed, length=L_f), -L_f / 2, rng.uniform(-3, 3), 0.0)
        keep.append((0.0, 0.0, 3.0))
        put(_kit("volcanic/vent", "lava_pool", seed), half / 3, -half / 2.5, 0.0, 3.5)
        for k in range(rng.randrange(2, 4)):
            put(_kit("volcanic/rock", "spatter_cone", seed + k), rng.uniform(-half + 4, half - 4),
                rng.uniform(half / 4, half - 4), 0.0, 2.2)
        layers = [rocks, L("volcanic/plant", {"lichen_crust": 2, "fern": 1}, 3.0, 0.4 * dens, 0.3, 0.5, 4)]
        tiles = lambda i, j, x, z: ("volcanic/ground", "pahoehoe" if scatter.noise(x, z, 12.0, seed) > 0.5 else  # noqa
                                    ("aa_lava" if abs(z) > 5 else "cinder"))
    elif variant == "fumarole_field":
        for k in range(rng.randrange(4, 7)):
            v = rng.pick(["fumarole", "fumarole", "sulfur_vent", "mud_pot"])
            put(_kit("volcanic/vent", v, seed + k), rng.uniform(-half + 3, half - 3), rng.uniform(-half + 3, half - 3),
                0.0, 2.5)
        layers = [L("volcanic/plant", {"ash_grass": 3, "silver_rosette": 1, "lichen_crust": 1}, 2.4, 0.4 * dens, 0.4,
                    0.5, 4)]
        tiles = noisy("ash", "sulfur", 12.0, 0.62)
    elif variant == "geyser_basin":
        put(_kit("volcanic/vent", "geyser", seed), 0.0, 0.0, 0.0, 3.5)
        for k in range(rng.randrange(2, 4)):
            put(_kit("volcanic/vent", "mud_pot", seed + k), rng.uniform(-half + 4, half - 4),
                rng.uniform(-half + 4, half - 4), 0.0, 2.5)
        put(_kit("volcanic/vent", "fumarole", seed), half / 2.5, half / 2.5, 0.0, 2.0)
        layers = [L("volcanic/plant", {"ash_grass": 2, "lichen_crust": 1}, 3.0, 0.3 * dens, 0.4, 0.5, 4)]
        tiles = lambda i, j, x, z: ("volcanic/ground", "sinter" if math.hypot(x, z) < half * 0.6 else "ash_grass")  # noqa
    elif variant == "ash_waste":
        layers = [L("volcanic/tree", {"dead_tree": 4, "charred_stump": 3, "pioneer_tree": 0.5}, 6.0, 0.7 * dens, 0.3,
                    1.0, 5, inset=1.5), rocks, plants]
        tiles = noisy("ash", "ash_grass", 14.0, 0.6)
    elif variant == "research_station":
        put(_kit("volcanic/structure", "observatory", seed), -half / 3, -half / 3, 0.3, 4.5)
        put(_kit("volcanic/structure", "sensor_mast", seed), half / 3, -half / 3, 0.0, 1.5)
        put(_kit("volcanic/structure", "bunker", seed), half / 4, half / 6, -0.4, 4.5)
        put(_kit("volcanic/structure", "barrier", seed, length=size * 0.6), -size * 0.3, half - 3.0, 0.0)
        keep.append((0.0, half - 3.0, 2.0))
        if size >= 32:
            put(_kit("volcanic/vent", "fumarole", seed), -half / 2, half / 2 - 6.0, 0.0, 2.0)
        layers = [rocks, plants]
        tiles = noisy("cinder", "ash", 14.0, 0.5)
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"volcanic_patch_{variant}_{seed}", LAYOUT, extra)


register("volcanic", "rock", rock, ROCKS, ("volcanic", "rock", "prop"), LAYOUT,
         doc="basalt columns, an obsidian outcrop, a lava tube, a pumice boulder, a volcanic bomb, a spatter cone, "
             "a tuff pillar",
         params={"height": Param(0.0, 0.0, 12.0, "the columns' or pillar's height (0: from the seed)")})
register("volcanic", "vent", vent, VENTS, ("volcanic", "hazard", "prop"), LAYOUT, clips=vent_clips,
         doc="a fumarole, a sulfur vent, a lava pool, a fissure, a lava fall, a geyser and a mud pot, all moving",
         params={"length": Param(0.0, 0.0, 60.0, "the fissure's length along +x (0: 8 m)")})
register("volcanic", "peak", peak, PEAKS, ("volcanic", "terrain", "backdrop"), LAYOUT, clips=peak_clips,
         doc="a smoking stratovolcano, a shield volcano, a caldera with a lake and a cinder cone",
         params={"height": Param(0.0, 0.0, 120.0, "summit height in metres (0: from the seed)")})
register("volcanic", "tree", tree, TREES, ("volcanic", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="a burnt dead tree, a charred stump and a flowering pioneer tree",
         params={"height": Param(0.0, 0.0, 15.0, "height in metres (0: from the seed)")})
register("volcanic", "plant", plant, PLANTS, ("volcanic", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="a fern, fireweed, ash grass, a silver rosette, lichen crust and scrub")
register("volcanic", "structure", structure, STRUCTURES, ("volcanic", "prop", "building"), LAYOUT,
         clips=structure_clips,
         doc="an observatory, a sensor mast, a steel grate bridge, a bunker, hazard posts, a lava barrier, "
             "a geothermal pipeline",
         params={"length": Param(0.0, 0.0, 60.0, "the bridge's, barrier's or pipeline's length along +x")})
register("volcanic", "ground", ground, GROUNDS, ("volcanic", "tile"), LAYOUT)
register("volcanic", "patch", patch, PATCHES, ("volcanic", "scatter"), LAYOUT,
         doc="a lava field, a fumarole field, a geyser basin, an ash waste and a research station on 8 m tiles",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer plants than usual")})
