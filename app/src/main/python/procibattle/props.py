"""Scenery props: trees, rocks, crates, barricades, ruins, resources and more.

Standard library only. Like units, every prop takes a seed and returns a
mesh.Model (units: metres, +Y up, base on y=0). Each model's meta says how
the game should treat it: footprint radius, whether it blocks movement, and
for resources what they yield.

    tree = props.build("pine", seed=3)
    for name in props.PROPS: ...
"""

import math
import random

from .mesh import (Mesh, Model, box, compose, cylinder, extrude, hexa, loft, panel, ring, rot_x, rot_y,
                   rot_z, sphere, translate)

TAU = 2.0 * math.pi


class _R(random.Random):
    def jit(self, v, a=0.15):
        return v * (1.0 + self.uniform(-a, a))


def displace(mesh, rng, amount, squash=1.0, scale=1.0):
    """Push every vertex (shared positions move together) out or in by up to
    `amount` along its direction from the mesh centre: lumpy rocks, bushes."""
    lo, hi = mesh.bounds()
    c = tuple((lo[i] + hi[i]) / 2 for i in range(3))
    moved = {}

    def move(p):
        k = (round(p[0], 4), round(p[1], 4), round(p[2], 4))
        if k not in moved:
            d = [p[i] - c[i] for i in range(3)]
            n = math.sqrt(sum(x * x for x in d)) or 1.0
            f = 1.0 + rng.uniform(-amount, amount) / max(n, 1e-6) * scale
            moved[k] = (c[0] + d[0] * f, c[1] + d[1] * f * squash, c[2] + d[2] * f)
        return moved[k]

    out = Mesh()
    out.tris = [(move(a), move(b), move(cc), ua, ub, uc, m) for a, b, cc, ua, ub, uc, m in mesh.tris]
    return out


def seat(mesh, sink=0.1):
    """Move a mesh up or down so its lowest point is `sink` below the ground."""
    lo, _ = mesh.bounds()
    return mesh.transformed(translate(0.0, -lo[1] - sink, 0.0))


def _model(name, seed, mesh, radius, blocks=True, category="scenery", **meta):
    m = Model(f"{name}_{seed}", {"kind": "prop", "prop": name, "seed": seed, "category": category,
                                "footprint_radius": round(radius, 2), "blocks_movement": blocks, **meta})
    m.add("root", mesh)
    return m


# --------------------------------------------------------------------------- vegetation

def pine(seed=0):
    r = _R(f"pine-{seed}")
    h = r.jit(8.0, 0.25)
    m = cylinder(0.22, 0.14, h * 0.35, "bark", 6, "y", (0, h * 0.175, 0))
    layers = r.randint(3, 4)
    for i in range(layers):
        t = i / layers
        base = h * (0.22 + 0.68 * t)
        rad = h * 0.3 * (1 - t * 0.7)
        cone = cylinder(rad, 0.05, h * 0.38, "pine", 7, "y", (0, base + h * 0.19, 0), cap_mats=("pine", "pine"))
        m.merge(cone.transformed(rot_y(r.uniform(0, TAU))))
    return _model("pine", seed, m, h * 0.3, height=round(h, 2))


def oak(seed=0):
    r = _R(f"oak-{seed}")
    h = r.jit(7.0, 0.2)
    m = cylinder(0.35, 0.25, h * 0.5, "bark", 6, "y", (0, h * 0.25, 0))
    for _ in range(r.randint(2, 3)):  # branches
        a = r.uniform(0, TAU)
        branch = cylinder(0.12, 0.08, h * 0.3, "bark", 5, "y", (0, h * 0.15, 0))
        m.merge(branch.transformed(translate(0, h * 0.42, 0), rot_y(a), rot_z(0.7)))
    for _ in range(r.randint(4, 6)):  # canopy blobs
        c = (r.uniform(-1, 1) * h * 0.18, h * r.uniform(0.62, 0.8), r.uniform(-1, 1) * h * 0.18)
        blob = sphere(h * r.uniform(0.18, 0.26), "leaves", 4, 7, c)
        m.merge(displace(blob, r, h * 0.04))
    return _model("oak", seed, m, h * 0.35, height=round(h, 2))


def palm(seed=0):
    r = _R(f"palm-{seed}")
    h = r.jit(8.0, 0.2)
    lean = r.uniform(0.1, 0.35)
    segs = 6
    rings = []
    for i in range(segs + 1):
        t = i / segs
        x = math.sin(t * lean * 2) * h * 0.25
        rings.append(ring((x, h * t, 0), 0.22 * (1 - 0.3 * t), 0.22 * (1 - 0.3 * t), 6, "y"))
    m = loft(rings, "bark")
    top = (math.sin(lean * 2) * h * 0.25, h, 0)
    for i in range(r.randint(6, 8)):
        a = TAU * i / 7 + r.uniform(-0.2, 0.2)
        frond = box(0.7, 0.04, h * 0.42, "palm", center=(0, 0, h * 0.21), top=(0.3, 1.0))
        m.merge(frond.transformed(translate(*top), rot_y(a), rot_x(r.uniform(0.25, 0.6))))
    m.merge(sphere(0.35, "bark", 3, 6, top))
    return _model("palm", seed, m, h * 0.3, height=round(h, 2))


def dead_tree(seed=0):
    r = _R(f"dead-{seed}")
    h = r.jit(6.0, 0.25)
    m = cylinder(0.28, 0.12, h, "char", 6, "y", (0, h / 2, 0))
    for _ in range(r.randint(3, 5)):
        y = h * r.uniform(0.4, 0.85)
        branch = cylinder(0.09, 0.03, h * r.uniform(0.25, 0.4), "char", 4, "y", (0, h * 0.15, 0))
        m.merge(branch.transformed(translate(0, y, 0), rot_y(r.uniform(0, TAU)), rot_z(r.uniform(0.5, 1.1))))
    return _model("dead_tree", seed, m, 0.6, height=round(h, 2))


def bush(seed=0):
    r = _R(f"bush-{seed}")
    m = Mesh()
    for _ in range(r.randint(2, 4)):
        s = r.uniform(0.6, 1.1)
        m.merge(displace(sphere(s, "leaves", 3, 7, (r.uniform(-0.6, 0.6), s * 0.6, r.uniform(-0.6, 0.6)),
                                (1, 0.75, 1)), r, s * 0.15))
    return _model("bush", seed, m, 1.3, blocks=False)


# --------------------------------------------------------------------------- rocks and resources

def rock(seed=0):
    r = _R(f"rock-{seed}")
    s = r.jit(1.6, 0.4)
    m = sphere(s, "rock", 4, 7, (0, s * 0.45, 0), (r.jit(1.0, 0.3), r.uniform(0.55, 0.8), r.jit(1.0, 0.3)))
    m = seat(displace(m, r, s * 0.18), s * 0.15)
    return _model("rock", seed, m, s * 1.1)


def boulders(seed=0):
    r = _R(f"boulders-{seed}")
    m = Mesh()
    for i in range(r.randint(3, 5)):
        s = r.uniform(0.6, 1.6)
        c = (r.uniform(-2, 2), s * 0.4, r.uniform(-2, 2))
        m.merge(displace(sphere(s, "rock", 3, 6, c, (1, r.uniform(0.6, 0.9), 1)), r, s * 0.2))
    return _model("boulders", seed, seat(m, 0.15), 3.2)


def _crystal_cluster(seed, mat, name, resource):
    r = _R(f"{name}-{seed}")
    m = seat(displace(sphere(1.2, "rock", 3, 6, (0, 0.2, 0), (1.4, 0.4, 1.4)), r, 0.25), 0.2)
    for _ in range(r.randint(5, 8)):
        hgt = r.uniform(0.8, 2.2)
        rad = hgt * 0.18
        shard = loft([ring((0, 0, 0), rad, rad, 5, "y"), ring((0, hgt * 0.8, 0), rad * 0.8, rad * 0.8, 5, "y"),
                      ring((0, hgt, 0), 0.01, 0.01, 5, "y")], mat)
        m.merge(shard.transformed(translate(r.uniform(-1, 1), 0.1, r.uniform(-1, 1)),
                                  rot_y(r.uniform(0, TAU)), rot_x(r.uniform(-0.45, 0.45))))
    return _model(name, seed, m, 1.8, category="resource", resource=resource, amount=r.choice([500, 750, 1000]))


def ore_node(seed=0):
    return _crystal_cluster(seed, "ore", "ore_node", "ore")


def crystal_node(seed=0):
    return _crystal_cluster(seed, "crystal", "crystal_node", "crystal")


def oil_seep(seed=0):
    r = _R(f"oil-{seed}")
    pts = []
    for i in range(10):
        a = TAU * i / 10
        rad = r.uniform(1.4, 2.4)
        pts.append((math.cos(a) * rad, 0.03, math.sin(a) * rad))
    m = Mesh().poly(pts, "oil", outward=(0, -1, 0))
    m.merge(displace(sphere(0.5, "rock", 3, 6, (1.8, 0.2, 0.6), (1, 0.6, 1)), r, 0.1))
    return _model("oil_seep", seed, m, 2.4, blocks=False, category="resource", resource="oil",
                  amount=r.choice([1000, 1500]))


# --------------------------------------------------------------------------- military clutter

def crate(seed=0):
    r = _R(f"crate-{seed}")
    s = r.uniform(0.8, 1.2)
    return _model("crate", seed, box(s, s, s, "crate", center=(0, s / 2, 0)).transformed(rot_y(r.uniform(0, 1))), s * 0.7)


def crate_stack(seed=0):
    r = _R(f"crates-{seed}")
    m = Mesh()
    for i in range(r.randint(3, 6)):
        s = r.uniform(0.8, 1.1)
        level = 0 if i < 3 else 1
        c = (r.uniform(-1.0, 1.0), s / 2 + level * 1.0, r.uniform(-1.0, 1.0))
        m.merge(box(s, s, s, "crate", center=c).transformed(rot_y(r.uniform(-0.3, 0.3))))
    return _model("crate_stack", seed, m, 1.8)


def _drum(c, rng, mat="drum"):
    m = cylinder(0.3, 0.3, 0.9, mat, 8, "y", (0, 0.45, 0), cap_mats=("rust", "metal"))
    return m.transformed(translate(c[0], 0, c[1]), rot_y(rng.uniform(0, TAU)))


def barrels(seed=0):
    r = _R(f"barrels-{seed}")
    m = Mesh()
    for i in range(r.randint(2, 5)):
        a = TAU * i / 5
        c = (math.cos(a) * 0.65, math.sin(a) * 0.65)
        m.merge(_drum(c, r))
    if r.random() < 0.4:  # one fallen over
        fallen = cylinder(0.3, 0.3, 0.9, "drum", 8, "y", (0, 0, 0), cap_mats=("rust", "metal"))
        m.merge(fallen.transformed(translate(1.4, 0.3, 0.3), rot_z(math.pi / 2), rot_x(r.uniform(0, 1))))
    return _model("barrels", seed, m, 1.4)


def sandbag_wall(seed=0, length=4.0, curve=0.0):
    r = _R(f"sandbags-{seed}")
    curve = curve or r.choice([0.0, 0.0, 0.6, 1.2])
    segs = max(2, int(length / 1.0))
    m = Mesh()
    for i in range(segs):
        t = (i + 0.5) / segs - 0.5
        a = t * curve
        x = math.sin(a) * length / max(curve, 1e-3) if curve else t * length
        z = (math.cos(a) - 1) * length / max(curve, 1e-3) if curve else 0.0
        seg = box(length / segs + 0.05, 1.0, 0.7, {"default": "sandbag", "top": "sandbag"}, center=(0, 0.5, 0),
                  top=(0.95, 0.75))
        m.merge(seg.transformed(translate(x, 0, z), rot_y(-a)))
    return _model("sandbag_wall", seed, m, length / 2, wall=True)


def fence(seed=0, length=6.0):
    r = _R(f"fence-{seed}")
    posts = int(length / 2) + 1
    m = Mesh()
    for i in range(posts):
        x = -length / 2 + i * length / (posts - 1)
        m.merge(box(0.12, 1.4 + r.uniform(-0.1, 0.1), 0.12, "planks", center=(x, 0.7, 0)))
    for y in (0.5, 1.1):
        m.merge(box(length, 0.1, 0.05, "planks", center=(0, y, 0.08)))
    return _model("fence", seed, m, length / 2, wall=True)


def tank_trap(seed=0):
    r = _R(f"trap-{seed}")
    m = Mesh()
    beam = box(0.18, 1.8, 0.18, "rust", center=(0, 0, 0))
    for axis in ((0.6, 0, 0.6), (-0.6, 0.6, 0), (0, -0.6, 0.6)):
        m.merge(beam.transformed(translate(0, 0.7, 0), rot_x(axis[0]), rot_y(axis[1] * 1.6), rot_z(axis[2])))
    return _model("tank_trap", seed, m.transformed(rot_y(r.uniform(0, TAU))), 0.9)


def barrier(seed=0):
    """Concrete jersey barrier."""
    r = _R(f"barrier-{seed}")
    prof = [(-0.3, 0.0), (0.3, 0.0), (0.3, 0.1), (0.12, 0.35), (0.08, 0.8), (-0.08, 0.8), (-0.12, 0.35), (-0.3, 0.1)]
    m = extrude([(x, y) for x, y in prof], 3.0, "concrete")  # profile across z, extruded along x
    if r.random() < 0.5:
        m.merge(panel((0, 0.45, 0.2), (0.6, 0, 0), (0, 0.12, -0.03), "hazard"))
    return _model("barrier", seed, m.transformed(rot_y(r.choice([0, math.pi / 2]))), 1.5, wall=True)


def tent(seed=0):
    r = _R(f"tent-{seed}")
    L, W, H = r.jit(4.0), r.jit(3.0), r.jit(2.2)
    m = extrude([(-W / 2, 0.0), (W / 2, 0.0), (0.0, H)], L, "canvas")
    m = m.transformed(rot_y(math.pi / 2))
    m.merge(box(0.08, H + 0.3, 0.08, "planks", center=(0, (H + 0.3) / 2, L / 2 + 0.05)))
    return _model("tent", seed, m, max(L, W) / 2)


def fuel_tank(seed=0):
    r = _R(f"fuel-{seed}")
    rad, h = r.jit(2.5), r.jit(4.0)
    m = cylinder(rad, rad, h, "metal", 12, "y", (0, h / 2, 0), cap_mats=("metal", "roof_metal"))
    m.merge(loft([ring((0, h * 0.7, 0), rad * 1.01, rad * 1.01, 12, "y"),
                  ring((0, h * 0.8, 0), rad * 1.01, rad * 1.01, 12, "y")], "team", caps=(False, False)))
    m.merge(box(0.1, h + 0.2, 0.5, "rust", center=(rad + 0.05, h / 2, 0)))  # ladder strip
    return _model("fuel_tank", seed, m, rad + 0.3)


def lamp_post(seed=0):
    m = cylinder(0.08, 0.06, 5.0, "gunmetal", 6, "y", (0, 2.5, 0))
    m.merge(box(0.9, 0.08, 0.08, "gunmetal", center=(0.4, 4.9, 0)))
    m.merge(box(0.35, 0.15, 0.25, {"default": "gunmetal", "bottom": "glow"}, center=(0.8, 4.8, 0)))
    return _model("lamp_post", seed, m, 0.3)


def telephone_pole(seed=0):
    r = _R(f"pole-{seed}")
    h = r.jit(7.0, 0.1)
    m = cylinder(0.14, 0.11, h, "bark", 6, "y", (0, h / 2, 0))
    m.merge(box(1.6, 0.12, 0.12, "planks", center=(0, h - 0.5, 0)))
    for x in (-0.65, -0.25, 0.25, 0.65):
        m.merge(cylinder(0.04, 0.04, 0.14, "glass", 5, "y", (x, h - 0.37, 0)))
    return _model("telephone_pole", seed, m.transformed(rot_y(r.uniform(0, TAU))), 0.3)


def ruin_wall(seed=0):
    """A broken wall segment with a jagged top and fallen rubble."""
    r = _R(f"ruin-{seed}")
    L = r.jit(6.0, 0.2)
    m = Mesh()
    cols = 6
    w = L / cols
    mat = r.choice(["brick", "concrete", "stone", "plaster"])
    for i in range(cols):
        h = max(0.4, r.uniform(0.3, 1.0) * 3.2 * (1 - abs(i - cols / 2) / cols * 0.6))
        x = -L / 2 + (i + 0.5) * w
        m.merge(box(w + 0.01, h, 0.35, {"default": mat, "top": "rubble"}, center=(x, h / 2, 0),
                    top=(1.0, 1.0), shift=(r.uniform(-0.1, 0.1), 0)))
    for _ in range(r.randint(3, 6)):
        s = r.uniform(0.3, 0.8)
        m.merge(seat(displace(sphere(s, "rubble", 2, 5, (r.uniform(-L / 2, L / 2), s * 0.3, r.uniform(-1.2, 1.2)),
                                     (1, 0.5, 1)), r, s * 0.25), 0.1))
    return _model("ruin_wall", seed, m, L / 2, wall=True)


def rubble_pile(seed=0):
    r = _R(f"rubble-{seed}")
    m = Mesh()
    for _ in range(r.randint(5, 9)):
        s = r.uniform(0.5, 1.4)
        mat = r.choice(["rubble", "rubble", "concrete", "brick", "char"])
        c = (r.uniform(-2, 2), s * 0.3, r.uniform(-2, 2))
        m.merge(displace(sphere(s, mat, 2, 5, c, (1, 0.5, 1)), r, s * 0.3))
    for _ in range(2):  # bent rebar
        m.merge(cylinder(0.03, 0.03, 1.6, "rust", 4, "y", (0, 0.8, 0)).transformed(
            translate(r.uniform(-1.5, 1.5), 0.2, r.uniform(-1.5, 1.5)), rot_z(r.uniform(-0.8, 0.8))))
    return _model("rubble_pile", seed, seat(m, 0.15), 2.4, blocks=False)


def crater(seed=0):
    """A shallow scorched crater: a flat ring that sits just above the ground."""
    r = _R(f"crater-{seed}")
    rad = r.jit(2.5, 0.3)
    n = 12
    inner = [(math.cos(TAU * i / n) * rad * 0.55 * r.uniform(0.85, 1.1), 0.02, math.sin(TAU * i / n) * rad * 0.55)
             for i in range(n)]
    rim = [(math.cos(TAU * i / n) * rad * r.uniform(0.9, 1.1), 0.25, math.sin(TAU * i / n) * rad * r.uniform(0.9, 1.1))
           for i in range(n)]
    outer = [(p[0] * 1.35, 0.01, p[2] * 1.35) for p in rim]
    m = Mesh().poly(inner, "char", outward=(0, -1, 0))
    for i in range(n):
        j = (i + 1) % n
        m.poly([inner[i], inner[j], rim[j], rim[i]], "dirt", outward=(0, -5, 0))
        m.poly([rim[i], rim[j], outer[j], outer[i]], "dirt", outward=(0, -5, 0))
    return _model("crater", seed, m, rad * 1.35, blocks=False, category="decal")


PROPS = {
    # vegetation
    "pine": pine, "oak": oak, "palm": palm, "dead_tree": dead_tree, "bush": bush,
    # rocks and resources
    "rock": rock, "boulders": boulders, "ore_node": ore_node, "crystal_node": crystal_node, "oil_seep": oil_seep,
    # military clutter and structures
    "crate": crate, "crate_stack": crate_stack, "barrels": barrels, "sandbag_wall": sandbag_wall, "fence": fence,
    "tank_trap": tank_trap, "barrier": barrier, "tent": tent, "fuel_tank": fuel_tank, "lamp_post": lamp_post,
    "telephone_pole": telephone_pole, "ruin_wall": ruin_wall, "rubble_pile": rubble_pile, "crater": crater,
}
VEGETATION = ["pine", "oak", "palm", "dead_tree", "bush"]
RESOURCES = ["ore_node", "crystal_node", "oil_seep"]


def build(name, seed=0, **kwargs):
    try:
        fn = PROPS[name]
    except KeyError:
        raise ValueError(f"unknown prop {name!r}: use one of {sorted(PROPS)}") from None
    return fn(seed, **kwargs)
