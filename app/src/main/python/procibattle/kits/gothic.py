"""The gothic kit: graveyards, haunted houses and ruined abbeys under a low
moon. Graves of many kinds (headstones, crosses, an obelisk, a slab, a
weeping angel, an open grave and a sunken one); a mausoleum, a chapel,
cemetery railings and a gate that opens, a crypt entrance down to the dead,
a haunted manor and a ruined abbey; lantern posts, a coffin whose lid lifts,
candelabra, a gargoyle, benches, a bubbling cauldron, pumpkins and carved
lanterns, a scarecrow, a well, bones and a floating ghost; dead oaks, a
weeping willow, yews, thorn bushes, a pumpkin patch and toadstools; ravens,
bats, a black cat, wolves and a grave spider on beast rigs; ground tiles;
and patches: a graveyard, haunted grounds round the manor, abbey ruins and
a pumpkin field. Everything but the animals is on the "heritage" atlas,
which the classical kit shares.

Doors and gates face +z. Things that glow (lit windows, candles, lanterns,
the ghost) set meta["glows"] and most have a "light" socket.
"""

import math

from .. import assembly as asm
from .. import beast, registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import homes
from . import houses as H
from . import nature as N
from .classical import arched, column
from .frost import fin, floor, meta_size

LAYOUT = "heritage"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("gothic", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _place(m, mesh, x, z, turn=0.0, y=0.0):
    m.merge(mesh.transformed(rot_y(turn)), translate(x, y, z))


def _tilt(mesh, ax, az):
    """Lean a gravestone: tip it about x then z, about its foot."""
    return mesh.transformed(rot_z(az)).transformed(rot_x(ax))


def _spike(m, x, z, y0, y1, r=0.018, mat="wrought_iron"):
    m.merge(N.limb([(x, y0, z), (x, y1, z)], [r, r], mat, 4))
    m.merge(cylinder(r * 2.4, 0.0, 0.09, mat, 4, "y", (x, y1 + 0.045, z)))


def _railing(m, x0, x1, z, h=1.5, step=0.16, mat="wrought_iron"):
    for k in range(int((x1 - x0) / step) + 1):
        _spike(m, x0 + k * step, z, 0.0, h)
    for y in (0.15, h * 0.85):
        m.merge(box(x1 - x0, 0.04, 0.04, mat, center=((x0 + x1) / 2, y, z)))


def _lancets(m, xs, y, z, n, w=0.8, h=2.0, lit=(), mat="lancet_window"):
    """Pointed windows (painted on) along a wall facing n ((0, 1) is +z)."""
    for i, x in enumerate(xs):
        H.window(m, (x, y, z) if n[1] else (z, y, x), n, w, h, "window_glow" if i in lit else mat, "stone", sill=False)


def _pumpkin(r=0.25, mat="pumpkin", ribs=10):
    p = S.lathe([(0.0, 0.0), (r * 0.7, r * 0.1), (r, r * 0.7), (r * 0.75, r * 1.3), (0.0, r * 1.4)], ribs, mat)
    p.merge(N.limb([(0.0, r * 1.35, 0.0), (r * 0.08, r * 1.65, r * 0.05)], [r * 0.08, r * 0.05], "olive_bark", 4))
    return p


def _carved_face(m, r):
    """The carved face of a lantern gourd (_pumpkin's shape), curving round its front (+z)."""
    def rad(y):
        t = y / r
        return r * (0.7 + 0.3 * (t - 0.1) / 0.6 if t < 0.7 else 1.0 - 0.25 * (t - 0.7) / 0.6) * 1.03
    angs = [-0.75, -0.25, 0.25, 0.75]
    ys = [0.4 * r, 0.75 * r, 1.1 * r]
    for i in range(3):
        for j in range(2):
            pts, uvs = [], []
            for a, y in ((angs[i], ys[j]), (angs[i + 1], ys[j]), (angs[i + 1], ys[j + 1]), (angs[i], ys[j + 1])):
                pts.append((math.sin(a) * rad(y), y, math.cos(a) * rad(y)))
                uvs.append(((a - angs[0]) / (angs[-1] - angs[0]), 1.0 - (y - ys[0]) / (ys[-1] - ys[0])))
            m.poly(pts, "jack_lantern", outward=(0.0, r * 0.7, 0.0), uvs=uvs)
    return m


def _candle(m, x, y, z, h=0.2, r=0.025, name=None, model=None):
    m.merge(cylinder(r, r, h, "candle_wax", 6, "y", (x, y + h / 2, z)))
    flame = sphere(r * 0.9, "fire", 2, 5, (0.0, 0.0, 0.0), (0.6, 1.8, 0.6))
    if model is not None and name:
        model.add(name, flame, (x, y + h + r * 1.2, z), parent="body")
        H.joint(model, name, "z", -0.25, 0.25)
    else:
        m.merge(flame, translate(x, y + h + r * 1.2, z))


# --------------------------------------------------------------------------- graves

GRAVES = ["headstone", "cross", "obelisk", "slab", "angel", "open_grave", "sunken"]


def grave(variant="headstone", seed=0):
    """A grave, its head to -z and the plot (2 m) running to +z. Most lean
    a little with age. open_grave is dug out with the earth heaped beside
    it (meta pit); sunken has slumped into the ground."""
    rng = _rng("grave", variant, seed)
    m = _model(f"gothic_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    lean = (rng.uniform(-0.12, 0.08), rng.uniform(-0.08, 0.08))
    stone = rng.pick(["gravestone", "gravestone", "moss_stone", "stone"])
    with uv_density(1.0):
        if variant in ("headstone", "sunken"):
            w, h = rng.uniform(0.55, 0.8), rng.uniform(0.7, 1.1)
            s = Mesh()
            s.merge(box(w, h - w / 2, 0.14, stone, center=(0.0, (h - w / 2) / 2, 0.0)))
            if rng.random() < 0.6:                                      # a rounded top
                top = cylinder(w / 2, w / 2, 0.14, stone, 10, "z", (0.0, 0.0, 0.0))
                s.merge(top.transformed(translate(0.0, h - w / 2, 0.0)))
            else:
                s.merge(box(w, w / 2, 0.14, stone, center=(0.0, h - w / 4, 0.0), top=(0.4, 1.0)))
            s.merge(box(w * 0.8, h * 0.45, 0.01, "inscription", center=(0.0, h * 0.5, 0.075)))
            if variant == "sunken":
                lean = (rng.uniform(0.25, 0.4) * rng.pick([1, -1]), rng.uniform(-0.3, 0.3))
                s = s.transformed(translate(0.0, -h * 0.3, 0.0))
            b.merge(_tilt(s, *lean), translate(0.0, 0.0, -0.9))
        elif variant == "cross":
            h = rng.uniform(1.0, 1.5)
            s = Mesh()
            s.merge(box(0.5, 0.25, 0.4, stone, center=(0.0, 0.125, 0.0)))
            s.merge(box(0.14, h, 0.14, stone, center=(0.0, h / 2 + 0.2, 0.0)))
            s.merge(box(0.6, 0.14, 0.14, stone, center=(0.0, h * 0.72 + 0.2, 0.0)))
            if rng.random() < 0.5:                                      # a ring round the crossing
                ring = S.lathe([(0.24, -0.03), (0.3, -0.03), (0.3, 0.03), (0.24, 0.03)], 14, stone,
                               follow=True).transformed(rot_x(math.pi / 2))
                s.merge(ring, translate(0.0, h * 0.72 + 0.2, 0.0))
            b.merge(_tilt(s, *lean), translate(0.0, 0.0, -0.9))
        elif variant == "obelisk":
            H.floor_slab(b, -0.45, -1.35, 0.45, -0.45, -0.05, 0.3, "gravestone", "gravestone", 1.0)
            b.merge(box(0.6, 0.5, 0.6, "marble", center=(0.0, 0.55, -0.9)))
            b.merge(box(0.4, 0.3, 0.01, "inscription", center=(0.0, 0.55, -0.595)))
            h = rng.uniform(2.0, 3.0)
            b.merge(box(0.4, h, 0.4, "marble", center=(0.0, 0.8 + h / 2, -0.9), top=(0.6, 0.6)))
            H.spire(b, 0.0, -0.9, 0.8 + h, 1.1 + h, 0.24, "marble")
        elif variant == "slab":
            H.floor_slab(b, -0.5, -1.0, 0.5, 1.0, -0.05, 0.35, stone, "gravestone", 1.0)
            b.merge(box(0.7, 0.01, 1.3, "inscription", center=(0.0, 0.355, 0.0)))
            b.merge(box(0.12, 0.012, 0.6, stone, center=(0.0, 0.36, -0.2)))
            b.merge(box(0.4, 0.012, 0.12, stone, center=(0.0, 0.36, -0.3)))
        elif variant == "angel":
            H.floor_slab(b, -0.5, -1.4, 0.5, -0.5, -0.05, 0.9, "gravestone", "gravestone", 1.0)
            b.merge(box(0.7, 0.4, 0.01, "inscription", center=(0.0, 0.5, -0.495)))
            y = 0.9
            mat = rng.pick(["marble", "moss_stone", "gravestone"])
            b.merge(S.lathe([(0.24, y), (0.2, y + 0.6), (0.14, y + 1.0), (0.07, y + 1.15), (0.0, y + 1.15)], 10, mat,
                            center=(0.0, 0.0, -0.95)))
            b.merge(sphere(0.1, mat, 3, 7, (0.0, y + 1.25, -0.92), (0.9, 1.1, 1.0)))
            for sx in (-1, 1):                                          # wings, and hands over the face
                fin(b, [(sx * 0.08, y + 1.05, -1.05), (sx * 0.55, y + 1.3, -1.2), (sx * 0.5, y + 0.6, -1.15),
                        (sx * 0.12, y + 0.4, -1.05)], mat)
                b.merge(N.limb([(sx * 0.13, y + 1.0, -0.95), (sx * 0.12, y + 0.95, -0.8), (sx * 0.04, y + 1.22, -0.83)],
                               [0.035, 0.03, 0.025], mat, 5))
        elif variant == "open_grave":
            for x0, x1, z0, z1 in ((-0.6, -0.45, -1.0, 1.0), (0.45, 0.6, -1.0, 1.0), (-0.45, 0.45, -1.0, -0.85),
                                   (-0.45, 0.45, 0.85, 1.0)):
                H.floor_slab(b, x0, z0, x1, z1, -1.6, 0.0, "grave_soil", "grave_soil", 1.0)
            b.merge(box(0.9, 0.02, 1.7, "grave_soil", center=(0.0, -1.6, 0.0)))
            for sx in (-1, 1):                                          # the pit's walls, seen from inside
                b.poly([(sx * 0.45, -1.6, -0.85), (sx * 0.45, 0.0, -0.85), (sx * 0.45, 0.0, 0.85), (sx * 0.45, -1.6, 0.85)],
                       "grave_soil", outward=(sx * 1.0, -0.8, 0.0))
            for sz in (-1, 1):
                b.poly([(-0.45, -1.6, sz * 0.85), (0.45, -1.6, sz * 0.85), (0.45, 0.0, sz * 0.85), (-0.45, 0.0, sz * 0.85)],
                       "grave_soil", outward=(0.0, -0.8, sz * 1.0))
            b.merge(N.blob((1.25, 0.05, 0.0), 0.7, "grave_soil", rng, (0.7, 0.5, 1.4), 0.2))
            b.merge(N.limb([(1.1, 0.2, 0.6), (1.4, 1.2, 0.9)], [0.025, 0.025], "dark_wood", 4))   # a spade
            b.merge(box(0.2, 0.28, 0.03, "iron", center=(1.08, 0.12, 0.58)))
            b.merge(box(0.6, 0.9, 0.14, stone, center=(0.0, 0.45, -1.3)))
            m.meta["pit"] = [0.0, -1.6, 0.0]
            asm.add_socket(m, "pit", (0.0, -1.6, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
        else:
            raise ValueError(variant)
        if variant in ("headstone", "cross", "angel", "sunken"):        # the plot: a low mound of earth
            b.merge(N.blob((0.0, -0.05, 0.15), 0.7, "grave_soil" if rng.random() < 0.5 else "cemetery_grass", rng,
                           (0.55, 0.18, 1.3), 0.12))
    if variant != "open_grave":
        m.parts["body"].mesh = floor(b)
    meta_size(m)
    asm.box_collider(m, "body", (-0.4, 0.0, -1.0), (0.4, 0.8, -0.8))
    return m


# --------------------------------------------------------------------------- structures

STRUCTURES = ["mausoleum", "chapel", "cemetery_fence", "cemetery_gate", "crypt_entrance", "haunted_manor",
              "ruined_abbey", "townhouse", "cottage"]
HOMES = {"townhouse": homes.gothic_townhouse, "cottage": homes.gothic_cottage}


def structure(variant="mausoleum", seed=0, length=0.0):
    """Gothic buildings. The mausoleum's and the crypt's doors and the
    gate's leaves are parts with joints (clip "open"); cemetery_fence runs
    along +x (length, 0 means 8 m) with end sockets so runs chain, and the
    gate (4 m) fits in a run."""
    rng = _rng("structure", variant, seed)
    m = _model(f"gothic_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "mausoleum":
            W, D, h = 4.0, 5.0, 3.6
            H.floor_slab(b, -W / 2 - 0.4, -D / 2 - 0.4, W / 2 + 0.4, D / 2 + 1.6, -0.1, 0.4, "gravestone", "flagstone",
                         1.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.4, 0.4 + h, "limestone_blocks", 1.0)
            for sx in (-1, 1):
                _place(b, column("doric", h, 0.2, "marble"), sx * (W / 2 - 0.35), D / 2 + 1.0, y=0.4)
            b.merge(box(W + 0.3, 0.5, D + 1.6, "marble", center=(0.0, 0.4 + h + 0.25, 0.55)))
            b.merge(box(W * 0.6, 0.35, 0.02, "inscription", center=(0.0, 0.4 + h + 0.25, D / 2 + 1.36)))
            H.gable_roof(b, -W / 2 - 0.15, -D / 2 - 0.25, W / 2 + 0.15, D / 2 + 1.35, 0.4 + h + 0.5, 1.2, "slate",
                         "gravestone", ridge="z", overhang=0.15, rake=0.1, thick=0.15, trim="marble", under="stone")
            door = Mesh()
            door.merge(box(1.4, 2.4, 0.08, "wrought_iron", center=(0.7, 1.2, 0.0)))
            door.merge(box(1.2, 2.2, 0.01, "iron_bars", center=(0.7, 1.2, 0.05)))
            m.add("door", door, (-0.7, 0.4, D / 2 + 0.03), parent="body")
            H.joint(m, "door", "y", 0.0, 1.6)
            b.merge(box(1.4, 2.4, 0.02, "crypt_wall", center=(0.0, 1.6, D / 2 - 0.02)))
            for sx in (-1, 1):                                          # urns on the corners
                b.merge(S.lathe([(0.0, 0.0), (0.15, 0.05), (0.22, 0.25), (0.12, 0.42), (0.16, 0.5)], 10, "marble"),
                        translate(sx * (W / 2 - 0.1), 0.4 + h + 0.5, D / 2 + 1.2))
            asm.add_socket(m, "door", (0.0, 0.4, D / 2 + 0.6), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "tomb", (0.0, 0.4, -0.5), (0.0, 1.0, 0.0), part="body", kind="prop")
            asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, 0.4 + h, D / 2))
            m.meta.update(floor=0.4, walkable=True)
        elif variant == "chapel":
            W, D, h = 6.0, 10.0, 4.5
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, -0.1, 0.3, "stone", "flagstone", 2.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.3, 0.3 + h, "limestone_blocks", 2.0)
            for sx in (-1, 1):
                for k in range(4):                                      # buttresses between the windows
                    z = -D / 2 + 0.8 + k * (D - 1.6) / 3
                    b.merge(box(0.5, h * 0.8, 0.5, "limestone_blocks", center=(sx * (W / 2 + 0.25), 0.3 + h * 0.4, z),
                                top=(0.6, 1.0)))
                _lancets(b, [-D / 2 + 0.8 + (k + 0.5) * (D - 1.6) / 3 for k in range(3)], 2.3, sx * W / 2, (sx, 0.0),
                         0.8, 2.2, lit={1} if rng.random() < 0.5 else ())
            H.gable_roof(b, -W / 2, -D / 2, W / 2, D / 2, 0.3 + h, 3.2, "slate", "limestone_blocks", ridge="z",
                         overhang=0.35, rake=0.2, trim="stone", under="dark_wood")
            H.door(b, (0.0, 0.3, D / 2), (0.0, 1.0), 1.6, 2.8, "dark_wood", "stone", 0.15)
            H.window(b, (0.0, 0.3 + h + 0.9, D / 2), (0.0, 1.0), 1.2, 1.6, "stained_glass", "stone", sill=False)
            H.window(b, (0.0, 2.8, -D / 2), (0.0, -1.0), 1.6, 3.0, "church_window", "stone", sill=False)
            t = 2.4                                                     # the bell tower over the door
            H.walls(b, -t / 2, D / 2 - t, t / 2, D / 2, 0.3 + h + 2.0, 0.3 + h + 4.6, "limestone_blocks", 1.0)
            for n, at in (((0.0, 1.0), (0.0, 0.3 + h + 3.6, D / 2)), ((1.0, 0.0), (t / 2, 0.3 + h + 3.6, D / 2 - t / 2)),
                          ((-1.0, 0.0), (-t / 2, 0.3 + h + 3.6, D / 2 - t / 2))):
                H.window(b, at, n, 0.7, 1.4, "lancet_window", "stone", sill=False)
            H.spire(b, 0.0, D / 2 - t / 2, 0.3 + h + 4.6, 0.3 + h + 9.5, t + 0.3, "slate", 8)
            b.merge(box(0.06, 0.7, 0.06, "wrought_iron", center=(0.0, 0.3 + h + 9.8, D / 2 - t / 2)))
            b.merge(box(0.4, 0.06, 0.06, "wrought_iron", center=(0.0, 0.3 + h + 9.9, D / 2 - t / 2)))
            asm.add_socket(m, "door", (0.0, 0.3, D / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "altar", (0.0, 0.3, -D / 2 + 1.2), (0.0, 0.0, 1.0), part="body", kind="prop")
            asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, 0.3 + h, D / 2))
            m.meta.update(floor=0.3, walkable=True, glows=True)
        elif variant == "cemetery_fence":
            L = length or 8.0
            n = max(1, round(L / 2.5))
            for i in range(n + 1):
                x = L * i / n
                b.merge(box(0.36, 1.8, 0.36, "gravestone", center=(x, 0.9, 0.0)))
                b.merge(box(0.46, 0.1, 0.46, "stone", center=(x, 1.85, 0.0)))
                b.merge(sphere(0.14, "stone", 3, 6, (x, 2.0, 0.0)))
                if i < n:
                    _railing(b, x + 0.25, L * (i + 1) / n - 0.25, 0.0, 1.55)
            b.merge(box(L, 0.25, 0.28, "gravestone", center=(L / 2, 0.08, 0.0)))
            H.run_sockets(m, L)
            m.meta["length"] = L
            asm.box_collider(m, "body", (0.0, 0.0, -0.18), (L, 1.8, 0.18))
        elif variant == "cemetery_gate":
            L = 4.0
            for x in (0.0, L):
                b.merge(box(0.6, 2.8, 0.6, "gravestone", center=(x, 1.4, 0.0)))
                b.merge(box(0.75, 0.15, 0.75, "stone", center=(x, 2.88, 0.0)))
                b.merge(S.lathe([(0.0, 0.0), (0.16, 0.06), (0.24, 0.25), (0.14, 0.4), (0.18, 0.48)], 10, "stone"),
                        translate(x, 2.95, 0.0))
            arch = Mesh()                                               # an iron arch over the way with a sign
            pts = [(0.3 + (L - 0.6) * (1 - math.cos(math.pi * k / 10)) / 2, 2.6 + 0.8 * math.sin(math.pi * k / 10))
                   for k in range(11)]
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                arch.merge(N.limb([(ax, ay, 0.0), (bx, by, 0.0)], [0.03, 0.03], "wrought_iron", 4))
                arch.merge(N.limb([(ax, 2.6, 0.0), (ax, ay, 0.0)], [0.012, 0.012], "wrought_iron", 3))
            arch.merge(box(1.8, 0.35, 0.03, "wrought_iron", center=(L / 2, 3.1, 0.0)))
            b.merge(arch)
            for name, hinge, s in (("leaf_l", 0.3, 1), ("leaf_r", L - 0.3, -1)):
                leaf = Mesh()
                lw = L / 2 - 0.32
                x0, x1 = min(0.0, s * lw), max(0.0, s * lw)
                _railing(leaf, x0 + 0.05, x1 - 0.05, 0.0, 2.1, 0.14)
                leaf.merge(box(lw, 0.05, 0.05, "wrought_iron", center=((x0 + x1) / 2, 1.1, 0.0)))
                for k in range(3):                                      # curls
                    c = (x0 + lw * (k + 0.5) / 3, 0.65, 0.0)
                    leaf.merge(cylinder(0.12, 0.12, 0.03, "wrought_iron", 8, "z", c))
                m.add(name, leaf, offset=(hinge, 0.0, 0.0), parent="body")
                H.joint(m, name, "y", *((0.0, 1.5) if s < 0 else (-1.5, 0.0)))
            H.run_sockets(m, L)
            asm.add_socket(m, "way", (L / 2, 0.0, 0.0), (0.0, 0.0, 1.0), part="body", kind="path")
        elif variant == "crypt_entrance":
            W, D = 3.2, 3.6
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.0, 2.8, "moss_stone", 1.0, "blr")
            for sx in (-1, 1):
                b.merge(box(0.6, 3.0, 0.6, "gravestone", center=(sx * (W / 2 - 0.1), 1.5, D / 2)))
            b.merge(box(W + 0.4, 0.6, 0.7, "gravestone", center=(0.0, 3.0, D / 2)))
            b.merge(box(W * 0.6, 0.3, 0.02, "inscription", center=(0.0, 3.0, D / 2 + 0.36)))
            H.gable_roof(b, -W / 2, -D / 2, W / 2, D / 2, 2.8, 1.0, "slate", "moss_stone", ridge="z", overhang=0.2,
                         rake=0.1, thick=0.15, trim="gravestone", under="stone")
            for k in range(7):                                          # steps down into the dark
                y = -0.3 * (k + 1)
                z = D / 2 - 0.6 - k * 0.38
                b.merge(box(W - 1.0, 0.3, 0.38, "flagstone", center=(0.0, y + 0.15, z)))
            for sx in (-1, 1):
                b.poly([(sx * (W / 2 - 0.5), -2.4, D / 2), (sx * (W / 2 - 0.5), 0.0, D / 2),
                        (sx * (W / 2 - 0.5), 0.0, -D / 2), (sx * (W / 2 - 0.5), -2.4, -D / 2)], "crypt_wall",
                       outward=(sx * 5.0, -1.2, 0.0))
            b.merge(box(W - 1.0, 2.4, 0.05, "crypt_wall", center=(0.0, -1.2, -D / 2 + 0.2)))
            b.merge(box(W - 1.0, 0.02, D, "char", center=(0.0, -2.4, 0.0)))
            door = Mesh()
            door.merge(box(W - 1.4, 2.5, 0.05, "iron_bars", center=((W - 1.4) / 2, 1.25, 0.0)))
            door.merge(box(W - 1.4, 0.08, 0.08, "wrought_iron", center=((W - 1.4) / 2, 2.45, 0.0)))
            m.add("door", door, (-(W - 1.4) / 2, 0.0, D / 2 + 0.25), parent="body")
            H.joint(m, "door", "y", 0.0, 1.7)
            asm.add_socket(m, "stairs", (0.0, -2.1, -D / 2 + 0.6), (0.0, 0.0, -1.0), part="body", kind="dungeon")
            asm.add_socket(m, "door", (0.0, 0.0, D / 2 + 0.6), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(leads_to="dungeon", depth=2.4)
        elif variant == "haunted_manor":
            W, D, fh = 12.0, 9.0, 3.2
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, -0.2, 0.6, "stone", "planks", 2.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.6, 0.6 + 2 * fh, "manor_siding", 1.0)
            b.merge(box(W + 0.1, 0.12, D + 0.1, "dark_wood", center=(0.0, 0.6 + fh, 0.0)))
            lit = {rng.randrange(6), rng.randrange(6)}
            k = 0
            for fl in range(2):
                y = 0.6 + fl * fh + 1.7
                for x in (-4.0, -2.0, 2.0, 4.0) if fl == 0 else (-4.0, -2.0, 0.0, 2.0, 4.0):
                    mat = "window_glow" if k in lit else "lancet_window"
                    H.window(b, (x, y, D / 2), (0.0, 1.0), 0.8, 1.6, mat, "dark_wood", sill=True)
                    if rng.random() < 0.3:                              # a shutter hanging off
                        fin(b, [(x + 0.45, y - 0.8, D / 2 + 0.05), (x + 0.85, y - 0.9, D / 2 + 0.3),
                                (x + 0.85, y + 0.6, D / 2 + 0.3), (x + 0.45, y + 0.8, D / 2 + 0.05)], "weathered")
                    k += 1
                for z in (-2.5, 2.5):
                    for sx in (-1, 1):
                        H.window(b, (sx * W / 2, y, z), (sx, 0.0), 0.8, 1.6, "lancet_window", "dark_wood")
            H.door(b, (0.0, 0.6, D / 2), (0.0, 1.0), 1.4, 2.5, "dark_wood", "dark_wood", 0.12)
            H.porch(b, -2.0, 2.0, D / 2, 1.8, 0.6, 2.6, "rotted_shingle", "planks", "dark_wood", trim="dark_wood")
            H.gable_roof(b, -W / 2, -D / 2, W / 2, D / 2, 0.6 + 2 * fh, 3.4, "rotted_shingle", "manor_siding",
                         overhang=0.4, trim="dark_wood", under="dark_wood")
            for x in (-W / 2 + 1.2, W / 2 - 1.5):
                y0, y1 = 0.6 + 2 * fh, 0.6 + 2 * fh + 4.2
                b.merge(box(0.8, y1 - y0, 0.7, "brick", center=(x, (y0 + y1) / 2, -1.5)))
                b.merge(box(1.0, 0.15, 0.9, "stone", center=(x, y1 + 0.07, -1.5)))
                for dx in (-0.2, 0.2):
                    b.merge(cylinder(0.09, 0.08, 0.4, "terracotta", 6, "y", (x + dx, y1 + 0.35, -1.5)))
            t = 3.0                                                     # the corner tower with its witch's hat
            tx, tz = W / 2 - 0.5, D / 2 - 0.5
            b.merge(cylinder(t / 2, t / 2, 3 * fh + 0.6, "manor_siding", 10, "y", (tx, (3 * fh + 0.6) / 2, tz)))
            for fl in range(3):
                H.window(b, (tx, 0.6 + fl * fh + 1.7, tz + t / 2 + 0.01), (0.0, 1.0), 0.6, 1.4,
                         "window_glow" if fl == 2 else "lancet_window", "dark_wood", sill=False)
            H.spire(b, tx, tz, 3 * fh + 0.6, 3 * fh + 6.0, t + 0.5, "rotted_shingle", 10)
            b.merge(box(0.05, 0.9, 0.05, "wrought_iron", center=(tx, 3 * fh + 6.3, tz)))
            for x in range(-5, 6, 1):                                    # cresting along the ridge
                _spike(b, x * 0.9, 0.0, 0.6 + 2 * fh + 3.35, 0.6 + 2 * fh + 3.7, 0.012)
            for _ in range(rng.randrange(2, 5)):                        # holes torn in the roof
                x = rng.uniform(-W / 2 + 1, W / 2 - 3)
                b.merge(box(0.9, 0.05, 0.6, "char", center=(x, 0.6 + 2 * fh + 1.6, rng.pick([-1, 1]) * D * 0.22)))
            fin(b, [(-W / 2 - 0.02, 0.6, 1.0), (-W / 2 - 0.02, 0.6, 3.6), (-W / 2 - 0.02, 4.6, 3.0),
                    (-W / 2 - 0.02, 3.0, 1.2)], "ivy")
            asm.add_socket(m, "door", (0.0, 0.6, D / 2 + 2.0), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "light", (tx, 0.6 + 2 * fh + 1.7, tz + t / 2 + 0.3), (0.0, 0.0, 1.0), part="body",
                           kind="light")
            asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, 0.6 + 2 * fh, D / 2))
            m.meta.update(floor=0.6, floors=[0.6, 0.6 + fh], walkable=True, glows=True, haunted=True)
        elif variant == "ruined_abbey":
            W, D = 9.0, 22.0
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, -0.1, 0.1, "flagstone", "flagstone", 2.0)
            bays = 5
            bay = D / bays
            for sx in (-1, 1):                                          # the arcaded walls, broken off unevenly
                wall = Mesh()
                arched(wall, -D / 2, D / 2, 0.1, 7.5, 0.9, [(-D / 2 + bay * (i + 0.5), bay * 0.5) for i in range(bays)],
                       "moss_stone", pointed=True, inner="limestone_blocks")
                cut = [rng.uniform(3.0, 7.5) for _ in range(bays + 1)]
                kept = Mesh()
                for t in wall.tris:                                     # drop what has fallen: above a ragged line
                    c = [(t[0][i] + t[1][i] + t[2][i]) / 3 for i in range(3)]
                    k = min(bays, max(0, int((c[0] + D / 2) / bay)))
                    if c[1] <= cut[k] + 0.4:
                        kept.tris.append(t)
                kept = kept.transformed(rot_y(-sx * math.pi / 2))
                b.merge(kept, translate(sx * W / 2, 0.0, 0.0))
            front = Mesh()                                              # the west front: a great window and a gable
            arched(front, -W / 2 - 0.45, W / 2 + 0.45, 0.1, 11.0, 1.2, [(0.0, 3.6)], "moss_stone", pointed=True,
                   inner="limestone_blocks")
            b.merge(front, translate(0.0, 0.0, D / 2))
            fin(b, [(-W / 2 - 0.45, 11.0, D / 2 + 0.6), (W / 2 + 0.45, 11.0, D / 2 + 0.6), (0.0, 14.0, D / 2 + 0.6)],
                "moss_stone")
            fin(b, [(-W / 2 - 0.45, 11.0, D / 2 - 0.6), (W / 2 + 0.45, 11.0, D / 2 - 0.6), (0.0, 14.0, D / 2 - 0.6)],
                "moss_stone")
            b.merge(box(1.4, rng.uniform(3, 6), 1.4, "moss_stone", center=(W / 2 - 0.4, 1.5, -D / 2 + 0.7)))
            b.merge(box(1.4, rng.uniform(2, 4), 1.4, "moss_stone", center=(-W / 2 + 0.4, 1.0, -D / 2 + 0.7)))
            for _ in range(rng.randrange(10, 16)):
                c = (rng.uniform(-W / 2 - 2, W / 2 + 2), rng.uniform(-D / 2, D / 2))
                b.merge(N.rock(rng, rng.uniform(0.2, 0.6), rng.pick(["rubble", "moss_stone", "limestone_blocks"]), 0.6, c=c))
            for _ in range(5):
                sx = rng.pick([-1, 1])
                z = rng.uniform(-D / 2 + 1, D / 2 - 1)
                fin(b, [(sx * (W / 2 + 0.47), 0.1, z - 1.0), (sx * (W / 2 + 0.47), 0.1, z + 1.0),
                        (sx * (W / 2 + 0.47), rng.uniform(2.0, 3.5), z + 0.6), (sx * (W / 2 + 0.47), 2.5, z - 0.8)], "ivy")
            asm.add_socket(m, "door", (0.0, 0.1, D / 2 + 1.0), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "altar", (0.0, 0.1, -D / 2 + 2.0), (0.0, 0.0, 1.0), part="body", kind="prop")
            for sx in (-1, 1):
                asm.box_collider(m, "body", (sx * W / 2 - 0.45, 0.0, -D / 2), (sx * W / 2 + 0.45, 3.0, D / 2))
            m.meta.update(floor=0.1, walkable=True, ruined=True)
        elif variant in HOMES:
            w, h, d = HOMES[variant](m, b, rng)
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
        else:
            raise ValueError(variant)
    if variant != "crypt_entrance":
        m.parts["body"].mesh = floor(b, -0.05)
    meta_size(m)
    return m


def structure_clips(variant, seed=0, **params):
    build = lambda: structure(variant, seed, **params)  # noqa: E731
    if variant in ("mausoleum", "cemetery_gate", "crypt_entrance"):
        return asm.joint_clips(build, 8, 6, "open")
    return H.idle(build)


# --------------------------------------------------------------------------- props

PROPS = ["lantern_post", "coffin", "candelabra", "gargoyle", "bench", "cauldron", "pumpkin", "jack_lantern",
         "scarecrow", "well", "bone_pile", "ghost"]


def prop(variant="lantern_post", seed=0):
    """Things of the graveyard and the haunted house. The coffin's lid
    lifts ("open"); the candelabra's flames flicker, the cauldron bubbles and
    the ghost drifts up and down ("run")."""
    rng = _rng("prop", variant, seed)
    m = _model(f"gothic_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    moving = False
    with uv_density(1.0):
        if variant == "lantern_post":
            h = rng.uniform(2.6, 3.2)
            b.merge(S.lathe([(0.16, 0.0), (0.12, 0.3), (0.06, 0.4), (0.05, h - 0.4), (0.08, h - 0.35)], 8,
                            "wrought_iron"))
            b.merge(box(0.3, 0.42, 0.3, "lamp_amber", center=(0.0, h - 0.1, 0.0), top=(1.3, 1.3)))
            H.spire(b, 0.0, 0.0, h + 0.11, h + 0.4, 0.45, "wrought_iron")
            for sx in (-1, 1):
                b.merge(box(0.03, 0.45, 0.03, "wrought_iron", center=(sx * 0.17, h - 0.1, 0.17)))
                b.merge(box(0.03, 0.45, 0.03, "wrought_iron", center=(sx * 0.17, h - 0.1, -0.17)))
            asm.add_socket(m, "light", (0.0, h - 0.1, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta.update(glows=True, light="lamp_amber")
        elif variant == "coffin":
            L, w = 2.0, 0.65
            prof = [(-w * 0.35, -L / 2), (w * 0.35, -L / 2), (w / 2, L * 0.22), (w * 0.3, L / 2), (-w * 0.3, L / 2),
                    (-w / 2, L * 0.22)]
            box_ = Mesh()
            for (ax, az), (bx, bz) in zip(prof, prof[1:] + prof[:1]):
                box_.poly([(ax, 0.0, az), (bx, 0.0, bz), (bx, 0.45, bz), (ax, 0.45, az)], "dark_wood",
                          outward=(0.0, 0.2, 0.0))
                box_.poly([(ax, 0.45, az), (bx, 0.45, bz), (bx, 0.05, bz), (ax, 0.05, az)], "velvet",
                          outward=(ax * 3, 0.2, az * 3))
            box_.poly([(x, 0.06, z) for x, z in prof], "velvet", outward=(0.0, -1.0, 0.0))
            box_.poly([(x, 0.0, z) for x, z in prof], "dark_wood", outward=(0.0, 1.0, 0.0))
            b.merge(box_)
            lid = Mesh()
            lid.poly([(x + w / 2, 0.0, z) for x, z in prof], "dark_wood", outward=(w / 2, -1.0, 0.0))
            lid.poly([(x + w / 2, 0.06, z) for x, z in prof], "dark_wood", outward=(w / 2, -1.0, 0.0))
            for (ax, az), (bx, bz) in zip(prof, prof[1:] + prof[:1]):
                lid.poly([(ax + w / 2, 0.0, az), (bx + w / 2, 0.0, bz), (bx + w / 2, 0.06, bz), (ax + w / 2, 0.06, az)],
                         "dark_wood", outward=(w / 2, 0.03, 0.0))
            lid.merge(box(0.06, 0.012, 0.5, "gold", center=(w / 2, 0.066, 0.1)))
            lid.merge(box(0.3, 0.012, 0.06, "gold", center=(w / 2, 0.066, 0.2)))
            m.add("lid", lid, (-w / 2, 0.45, 0.0), parent="body")
            H.joint(m, "lid", "z", 0.0, 1.4)
            asm.add_socket(m, "inside", (0.0, 0.06, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
            moving = True
        elif variant == "candelabra":
            h = rng.uniform(1.4, 1.8)
            b.merge(S.lathe([(0.22, 0.0), (0.18, 0.05), (0.04, 0.2), (0.03, h - 0.1), (0.07, h)], 10, "gold"))
            n = rng.pick([3, 5])
            for k in range(n):
                x = (k - (n - 1) / 2) * 0.16
                y = h + 0.12 - abs(x) * 0.4
                if x:
                    b.merge(N.limb([(0.0, h - 0.05, 0.0), (x * 0.6, h - 0.08, 0.0), (x, y - 0.05, 0.0)],
                                   [0.015, 0.015, 0.015], "gold", 4))
                b.merge(cylinder(0.04, 0.03, 0.05, "gold", 6, "y", (x, y, 0.0)))
                _candle(b, x, y + 0.025, 0.0, rng.uniform(0.12, 0.22), 0.022, f"flame_{k}", m)
            b.merge(N.limb([(0.0, h, 0.0), (0.0, h + 0.5, 0.0)], [0.002, 0.002], "cobweb", 3))
            asm.add_socket(m, "light", (0.0, h + 0.3, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta.update(glows=True, light="candle")
            moving = True
        elif variant == "gargoyle":
            mat = rng.pick(["moss_stone", "gravestone", "stone"])
            b.merge(box(0.7, 0.5, 0.7, mat, center=(0.0, 0.25, 0.0)))
            b.merge(sphere(0.3, mat, 4, 8, (0.0, 0.8, -0.05), (0.9, 1.1, 1.1)))       # crouched body
            b.merge(sphere(0.17, mat, 4, 8, (0.0, 1.15, 0.22), (1.0, 0.9, 1.2)))      # head, jutting forward
            b.merge(box(0.16, 0.08, 0.18, mat, center=(0.0, 1.08, 0.38)))              # jaw
            for sx in (-1, 1):
                b.merge(N.limb([(sx * 0.12, 1.25, 0.2), (sx * 0.2, 1.45, 0.1)], [0.04, 0.005], mat, 4))     # horns
                b.merge(sphere(0.03, "glow", 2, 4, (sx * 0.07, 1.18, 0.35)))
                b.merge(N.limb([(sx * 0.2, 0.75, 0.15), (sx * 0.22, 0.55, 0.3), (sx * 0.2, 0.5, 0.33)],
                               [0.06, 0.05, 0.04], mat, 5))                   # forelegs, gripping the ledge
                b.merge(N.limb([(sx * 0.25, 0.7, -0.15), (sx * 0.3, 0.55, 0.05), (sx * 0.28, 0.5, 0.15)],
                               [0.09, 0.07, 0.05], mat, 5))
                fin(b, [(sx * 0.15, 1.0, -0.2), (sx * 0.65, 1.5, -0.4), (sx * 0.7, 1.0, -0.5), (sx * 0.5, 0.7, -0.35),
                        (sx * 0.2, 0.7, -0.25)], mat)                         # folded wings
            b.merge(N.limb([(0.0, 0.6, -0.3), (0.2, 0.52, -0.5), (0.3, 0.5, -0.3)], [0.05, 0.04, 0.02], mat, 4))
        elif variant == "bench":
            if rng.random() < 0.5:
                for sx in (-1, 1):
                    b.merge(box(0.2, 0.45, 0.45, "gravestone", center=(sx * 0.7, 0.225, 0.0)))
                b.merge(box(1.8, 0.1, 0.5, "stone", center=(0.0, 0.5, 0.0)))
            else:
                for sx in (-1, 1):
                    b.merge(N.limb([(sx * 0.7, 0.0, 0.25), (sx * 0.7, 0.45, 0.2), (sx * 0.7, 0.9, -0.25)],
                                   [0.025, 0.025, 0.02], "wrought_iron", 4))
                    b.merge(N.limb([(sx * 0.7, 0.0, -0.2), (sx * 0.7, 0.45, 0.1)], [0.025, 0.025], "wrought_iron", 4))
                for k in range(4):
                    b.merge(box(1.6, 0.04, 0.09, "weathered", center=(0.0, 0.46, -0.15 + k * 0.11)))
                for k in range(3):
                    b.merge(box(1.6, 0.09, 0.04, "weathered", center=(0.0, 0.58 + k * 0.11, -0.18 - k * 0.03)))
            asm.add_socket(m, "seat", (0.0, 0.5, 0.0), (0.0, 0.0, 1.0), part="body", kind="seat")
        elif variant == "cauldron":
            b.merge(S.lathe([(0.0, 0.08), (0.35, 0.15), (0.5, 0.4), (0.48, 0.65), (0.42, 0.72), (0.45, 0.75)], 12,
                            "iron"))
            b.merge(cylinder(0.42, 0.42, 0.02, "ecto", 12, "y", (0.0, 0.68, 0.0)))
            for k in range(3):
                a = TAU * k / 3
                b.merge(N.limb([(math.cos(a) * 0.32, 0.2, math.sin(a) * 0.32), (math.cos(a) * 0.4, 0.0, math.sin(a) * 0.4)],
                               [0.04, 0.03], "iron", 4))
            for k in range(6):
                a = TAU * k / 6 + 0.3
                b.merge(N.limb([(math.cos(a) * 0.15, 0.0, math.sin(a) * 0.15), (math.cos(a) * 0.45, 0.04,
                                                                                 math.sin(a) * 0.45)],
                               [0.04, 0.035], "dark_wood", 4))
            N.fire(b, 0.02, 0.18)
            bubbles = Mesh()
            for k in range(5):
                a = TAU * k / 5
                bubbles.merge(sphere(rng.uniform(0.04, 0.08), "ecto", 2, 5, (math.cos(a) * 0.22, 0.0, math.sin(a) * 0.2)))
            bubbles.merge(sphere(0.18, "steam", 2, 6, (0.0, 0.35, 0.0), (1.2, 0.5, 1.2)))
            m.add("bubbles", bubbles, (0.0, 0.7, 0.0), parent="body")
            H.joint(m, "bubbles", "y", 0.0, TAU / 5, spin=TAU / 5)
            asm.add_socket(m, "light", (0.0, 0.9, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta.update(glows=True, light="ecto")
            moving = True
        elif variant in ("pumpkin", "jack_lantern"):
            r = rng.uniform(0.2, 0.32)
            p = _pumpkin(r)
            if variant == "jack_lantern":
                _carved_face(p, r)
                asm.add_socket(m, "light", (0.0, r * 0.7, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
                m.meta.update(glows=True, light="candle")
            b.merge(p)
            for _ in range(2 if variant == "pumpkin" else 0):
                a = rng.uniform(0, TAU)
                b.merge(N.limb([(0.0, r * 1.5, 0.0), (math.cos(a) * r * 1.4, r * 0.4, math.sin(a) * r * 1.4),
                                (math.cos(a) * r * 2.4, 0.03, math.sin(a) * r * 2.4)], [0.012, 0.01, 0.008], "grape_vine",
                               3))
        elif variant == "scarecrow":
            b.merge(N.limb([(0.0, -0.3, 0.0), (0.0, 2.1, 0.0)], [0.05, 0.04], "dead_wood", 5))
            b.merge(N.limb([(-0.8, 1.55, 0.0), (0.8, 1.55, 0.0)], [0.035, 0.035], "dead_wood", 5))
            b.merge(S.lathe([(0.2, 0.9), (0.28, 1.2), (0.3, 1.6), (0.12, 1.7)], 8, rng.pick(["sacks", "cloth_red",
                                                                                              "linen"])))
            for sx in (-1, 1):
                b.merge(cylinder(0.09, 0.07, 0.6, "sacks", 6, "x", (sx * 0.5, 1.55, 0.0)))
                b.merge(N.tuft(rng, 5, 0.18, 0.05, "hay", 0.02, 1.2, c=(sx * 0.82, 0.0)), translate(0.0, 1.5, 0.0))
            b.merge(sphere(0.2, "sacks", 3, 7, (0.0, 1.9, 0.0)))
            b.merge(box(0.12, 0.04, 0.01, "char", center=(0.0, 1.88, 0.2)))
            b.merge(S.lathe([(0.4, 2.0), (0.38, 2.04), (0.18, 2.05), (0.15, 2.3), (0.02, 2.5)], 8, "hay"))
            b.merge(N.tuft(rng, 8, 0.25, 0.1, "hay", 0.02, 0.6), translate(0.0, 0.85, 0.0))
        elif variant == "well":
            b.merge(S.lathe([(0.8, 0.0), (0.8, 0.8), (0.6, 0.8), (0.6, 0.0)], 14, "moss_stone", follow=True, caps=False))
            b.merge(cylinder(0.6, 0.6, 0.02, "water", 14, "y", (0.0, 0.25, 0.0)))
            for sx in (-1, 1):
                b.merge(box(0.12, 1.6, 0.12, "dark_wood", center=(sx * 0.75, 1.5, 0.0)))
            b.merge(cylinder(0.08, 0.08, 1.6, "dark_wood", 6, "x", (0.0, 1.9, 0.0)))
            b.merge(cylinder(0.1, 0.1, 0.6, "rope", 6, "x", (0.0, 1.9, 0.0)))
            b.merge(N.limb([(0.0, 1.85, 0.0), (0.0, 1.2, 0.0)], [0.01, 0.01], "rope", 3))
            b.merge(S.lathe([(0.1, 0.0), (0.14, 0.25)], 8, "dark_wood"), translate(0.0, 0.95, 0.0))
            H.gable_roof(b, -1.0, -0.6, 1.0, 0.6, 2.3, 0.6, "rotted_shingle", "weathered", overhang=0.2, rake=0.1,
                         thick=0.08, trim="dark_wood", under="dark_wood")
        elif variant == "bone_pile":
            for _ in range(rng.randrange(10, 18)):
                a = rng.uniform(0, TAU)
                d = rng.uniform(0.0, 0.5)
                c = (math.cos(a) * d, rng.uniform(0.03, 0.15), math.sin(a) * d)
                t = rng.uniform(0, TAU)
                L = rng.uniform(0.25, 0.45)
                e = (c[0] + math.cos(t) * L, c[1] + rng.uniform(-0.05, 0.05), c[2] + math.sin(t) * L)
                b.merge(N.limb([c, e], [0.02, 0.02], "bone", 4))
                for p in (c, e):
                    b.merge(sphere(0.03, "bone", 2, 4, p))
            for _ in range(rng.randrange(1, 4)):
                c = (rng.uniform(-0.4, 0.4), 0.1, rng.uniform(-0.4, 0.4))
                b.merge(sphere(0.1, "bone", 3, 7, c, (0.85, 0.9, 1.0)))
                for sx in (-1, 1):
                    b.merge(sphere(0.025, "char", 2, 4, (c[0] + sx * 0.035, c[1] + 0.01, c[2] + 0.085)))
        elif variant == "ghost":
            ghost = Mesh()
            ghost.merge(S.lathe([(0.0, 0.0), (0.35, 0.02), (0.3, 0.5), (0.24, 1.0), (0.2, 1.3), (0.0, 1.5)], 10, "wisp"))
            for k in range(6):                                          # a ragged hem
                a = TAU * k / 6
                ghost.merge(N.limb([(math.cos(a) * 0.3, 0.05, math.sin(a) * 0.3),
                                    (math.cos(a) * 0.36, -0.25, math.sin(a) * 0.36)], [0.07, 0.01], "wisp", 4))
            for sx in (-1, 1):
                ghost.merge(N.limb([(sx * 0.2, 1.05, 0.0), (sx * 0.45, 0.85, 0.2), (sx * 0.5, 0.75, 0.35)],
                                   [0.06, 0.05, 0.03], "wisp", 4))
                ghost.merge(sphere(0.05, "marble_black", 2, 4, (sx * 0.08, 1.25, 0.17), (1.0, 1.5, 0.5)))
            m.add("ghost", ghost, (0.0, 0.6, 0.0), parent="body")
            H.joint(m, "ghost", "y", 0.0, 0.3, kind="slide")
            m.meta.update(glows=True, floats=True, light="wisp")
            moving = True
        else:
            raise ValueError(variant)
    if variant not in ("well",) and b.tris:
        m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant not in ("ghost",):
        lo, hi = b.bounds()
        asm.box_collider(m, "body", (lo[0] * 0.8, 0.0, lo[2] * 0.8), (hi[0] * 0.8, hi[1], hi[2] * 0.8))
    m.meta["moving"] = moving
    return m


def prop_clips(variant, seed=0):
    build = lambda: prop(variant, seed)  # noqa: E731
    if variant == "coffin":
        return asm.joint_clips(build, 8, 6, "open")
    if variant in ("candelabra", "cauldron", "ghost"):
        return asm.joint_clips(build, 8, 8, "run")
    return H.idle(build)


# --------------------------------------------------------------------------- plants

PLANTS = ["dead_oak", "weeping_willow", "yew", "thorn_bush", "pumpkin_patch", "toadstools"]


def plant(variant="dead_oak", seed=0):
    """Gloomy growth. Crowns sway in "sway"."""
    rng = _rng("plant", variant, seed)
    m = _model(f"gothic_{variant}_{seed}", "plant")
    b = Mesh()
    m.add("body", b)
    crown = Mesh()
    pivot = (0.0, 0.0, 0.0)
    with uv_density(1.0):
        if variant == "dead_oak":
            h = rng.uniform(5.0, 7.0)
            tr, top = N.trunk(h * 0.5, 0.42, 0.22, rng, "bark_dark", 0.25, 4, 8, 0.3)
            b.merge(tr)
            pivot = (top[0], top[1], top[2])

            def branch(p, a, e, L, r, depth):
                tip = (p[0] + math.cos(a) * math.cos(e) * L, p[1] + math.sin(e) * L, p[2] + math.sin(a) * math.cos(e) * L)
                mid = ((p[0] + tip[0]) / 2 + rng.uniform(-0.2, 0.2), (p[1] + tip[1]) / 2 + rng.uniform(-0.1, 0.3),
                       (p[2] + tip[2]) / 2 + rng.uniform(-0.2, 0.2))
                crown.merge(N.limb([p, mid, tip], [r, r * 0.75, r * 0.5], "bark_dark", 5 if depth == 0 else 3))
                if depth < 2:
                    for _ in range(rng.randrange(2, 4)):
                        branch(tip, a + rng.uniform(-0.9, 0.9), e + rng.uniform(-0.5, 0.3), L * 0.6, r * 0.5, depth + 1)
            for k in range(rng.randrange(3, 5)):
                branch(top, TAU * k / 4 + rng.uniform(-0.4, 0.4), rng.uniform(0.2, 0.7), rng.uniform(1.6, 2.4), 0.15, 0)
            m.meta["trunk_radius"] = 0.42
            if rng.random() < 0.5:                                      # an old crow's nest
                crown.merge(sphere(0.3, "dead_wood", 2, 6, (top[0] + 0.5, top[1] + 0.6, top[2]), (1.0, 0.5, 1.0)))
        elif variant == "weeping_willow":
            h = rng.uniform(5.0, 7.0)
            tr, top = N.trunk(h * 0.55, 0.35, 0.2, rng, "bark", 0.15, 4, 8, 0.2)
            b.merge(tr)
            pivot = top
            crown.merge(N.blob((top[0], top[1] + 1.0, top[2]), 2.2, "leaves_dark", rng, (1.0, 0.55, 1.0), 0.15))
            for k in range(26):                                         # curtains of hanging strands
                a = TAU * k / 26 + rng.uniform(-0.1, 0.1)
                r = rng.uniform(1.6, 2.4)
                x, z = top[0] + math.cos(a) * r, top[2] + math.sin(a) * r
                y0 = top[1] + 1.0 + rng.uniform(-0.2, 0.4)
                y1 = rng.uniform(0.4, 1.4)
                w = 0.25
                fin(crown, [(x - math.sin(a) * w, y0, z + math.cos(a) * w), (x + math.sin(a) * w, y0, z - math.cos(a) * w),
                            (x + math.cos(a) * 0.3 + math.sin(a) * w * 0.4, y1, z + math.sin(a) * 0.3 - math.cos(a) * w * 0.4),
                            (x + math.cos(a) * 0.3 - math.sin(a) * w * 0.4, y1, z + math.sin(a) * 0.3 + math.cos(a) * w * 0.4)],
                    "leaves")
            m.meta["trunk_radius"] = 0.35
        elif variant == "yew":
            h = rng.uniform(3.0, 4.5)
            b.merge(N.limb([(0.0, 0.0, 0.0), (0.0, h * 0.4, 0.0)], [0.35, 0.28], "bark_dark", 7))
            for k in range(rng.randrange(4, 7)):
                c = (rng.uniform(-0.7, 0.7), h * rng.uniform(0.45, 0.85), rng.uniform(-0.7, 0.7))
                crown.merge(N.blob(c, rng.uniform(0.9, 1.3), "leaves_dark", rng, (1.0, 1.0, 1.0), 0.2))
            for _ in range(8):
                c = (rng.uniform(-1.2, 1.2), h * rng.uniform(0.3, 0.9), rng.uniform(-1.2, 1.2))
                crown.merge(sphere(0.04, "cloth_red", 2, 4, c))                      # red berries
            pivot = (0.0, h * 0.4, 0.0)
            m.meta["trunk_radius"] = 0.35
        elif variant == "thorn_bush":
            for k in range(rng.randrange(12, 20)):
                a = rng.uniform(0, TAU)
                L = rng.uniform(0.5, 1.1)
                p0 = (0.0, 0.0, 0.0)
                p1 = (math.cos(a) * L * 0.5, L * 0.5, math.sin(a) * L * 0.5)
                p2 = (math.cos(a + 0.4) * L, L * rng.uniform(0.4, 0.9), math.sin(a + 0.4) * L)
                crown.merge(N.limb([p0, p1, p2], [0.025, 0.015, 0.005], "dead_wood", 3))
                for t in (0.4, 0.7):
                    q = (p1[0] * t * 2 if t < 0.5 else p2[0] * t, p1[1] * t * 2 if t < 0.5 else p2[1] * t,
                         p1[2] * t * 2 if t < 0.5 else p2[2] * t)
                    crown.merge(N.limb([q, (q[0] + 0.06, q[1] + 0.05, q[2])], [0.008, 0.001], "dead_wood", 3))
            b.merge(N.tuft(rng, 6, 0.3, 0.3, "dead_grass", 0.03, 0.5))
        elif variant == "pumpkin_patch":
            for k in range(rng.randrange(5, 9)):
                c = (rng.uniform(-1.4, 1.4), rng.uniform(-1.4, 1.4))
                r = rng.uniform(0.15, 0.3)
                b.merge(_pumpkin(r, "pumpkin"), translate(c[0], -0.02, c[1]))
            for k in range(10):                                         # vines and leaves along the ground
                a = rng.uniform(0, TAU)
                p = [(math.cos(a) * 0.3 * j, 0.04, math.sin(a + 0.3 * j) * 0.4 * j) for j in range(5)]
                crown.merge(N.limb(p, [0.015] * 5, "grape_vine", 3))
                for j in (2, 4):
                    x, _, z = p[j]
                    crown.poly([(x - 0.15, 0.06, z - 0.12), (x + 0.15, 0.06, z - 0.12), (x + 0.12, 0.15, z + 0.14),
                                (x - 0.12, 0.15, z + 0.14)], "grape_vine")
            m.meta["harvest"] = "pumpkins"
        elif variant == "toadstools":
            glow = rng.random() < 0.4
            for _ in range(rng.randrange(4, 9)):
                c = (rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5))
                h = rng.uniform(0.08, 0.35)
                b.merge(cylinder(0.02, 0.03, h, "candle_wax", 6, "y", (c[0], h / 2, c[1])))
                crown.merge(sphere(rng.uniform(0.05, 0.12), "ghost_glow" if glow else "cloth_red", 3, 7, (c[0], h, c[1]),
                                   (1.0, 0.6, 1.0), hemisphere=True))
            m.meta["glows"] = glow
        else:
            raise ValueError(variant)
    if crown.tris:
        N.sway(m, crown, pivot, 0.02 if variant in ("dead_oak", "yew") else 0.04)
    if b.tris:
        m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def plant_clips(variant, seed=0):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- animals (beast rigs, folk atlas)

ANIMALS = {
    "raven": ("flyer", dict(body=(0.07, 0.07, 0.14), head=0.05, span=0.9, chord=0.2, hover=1.8, wing="bird", ears=0.0,
                            beak=0.06, tail=0.1, fangs=False, coat="fur_black", wing_mat="fur_black",
                            eyes="eye_yellow", beak_mat="chitin_black", feet="claw"),
              ["fur_black"], ("screech", "screech", "screech", "screech"), (0.0, 0.0)),
    "bat": ("flyer", dict(body=(0.06, 0.05, 0.09), head=0.045, span=0.6, chord=0.18, hover=2.2, wing="bat", ears=0.05,
                          coat="fur_dark", wing_mat="membrane", eyes="eye_red", fangs=True),
            ["fur_dark", "fur_black"], ("screech", "screech", "squeak", "squeak"), (0.0, 0.0)),
    "black_cat": ("quad", dict(length=0.5, shoulder=0.26, chest=(0.06, 0.08), hips=(0.06, 0.07), neck=0.1,
                               neck_r=0.035, head=0.09, head_r=0.045, snout=0.04, snout_r=0.025, leg_r=0.018, paw=0.025,
                               ear=0.045, tail="thin", tail_len=0.35, tail_r=0.015, tail_lift=0.9, tail_curl=0.35,
                               coat="fur_black", belly="fur_black", eyes="eye_yellow"),
                  ["fur_black"], ("hiss", "hiss", "squeak", "hiss"), (0.8, 4.0)),
    "wolf": ("quad", dict(length=1.05, shoulder=0.75, coat="fur_grey", belly="fur_white", eyes="eye_yellow"),
             ["fur_grey", "fur_black", "fur_dark"], ("howl", "growl", "growl", "howl"), (1.4, 7.5)),
}

BUGS = {
    "grave_spider": (dict(thorax=(0.12, 0.08, 0.12), abdomen=(0.2, 0.16, 0.25), head=0.07, height=0.2, legs=4,
                          reach=0.55, leg_r=0.02, jaws="fangs", eyes=8, shell="chitin_black", eye_mat="eye_red"),
                     ["chitin_black", "chitin_brown"], ("hiss", "hiss", "squeak", "hiss")),
}


def animal(variant="raven", seed=0):
    """Creatures of the night on procibattle.beast rigs (in the "folk" atlas)."""
    rng = _rng("animal", variant, seed)
    names = ("alert", "attack", "hurt", "die")
    if variant in BUGS:
        kw, shells, voice = BUGS[variant]
        spec = beast.Bug(**kw)
        spec.shell = rng.pick(shells)
        spec = spec.scaled(rng.uniform(0.9, 1.15))
        m = beast.bug(spec, f"gothic_{variant}_{seed}")
        beast._finish(m)
        m.meta.update(kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)},
                      walk_speed=0.6, run_speed=2.5)
        return m
    plan, kw, coats, voice, speeds = ANIMALS[variant]
    cls = beast.Flyer if plan == "flyer" else beast.Quad
    spec = cls(**kw)
    spec.coat = rng.pick(coats)
    spec = spec.scaled(rng.uniform(0.9, 1.1))
    m = (beast.flyer if plan == "flyer" else beast.quadruped)(spec, f"gothic_{variant}_{seed}")
    beast._finish(m)
    m.meta.update(kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)})
    if speeds[0]:
        m.meta.update(walk_speed=speeds[0], run_speed=speeds[1])
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["cemetery_grass", "grave_soil", "dead_grass", "mud", "cobble", "flagstone", "leaf_litter"]


def ground(variant="cemetery_grass", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. leaf_litter is dead grass
    strewn with fallen autumn leaves."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"leaf_litter": "dead_grass"}.get(variant, variant)
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 2.0)
        if variant in ("cemetery_grass", "dead_grass"):
            for _ in range(rng.randrange(3, 7)):
                c = (rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5))
                m.merge(N.tuft(rng, 6, 0.35, 0.15, "dead_grass" if variant == "dead_grass" else "cemetery_grass", 0.03,
                               0.4, c=c), translate(0.0, 0.05, 0.0))
        elif variant == "leaf_litter":
            for _ in range(rng.randrange(20, 30)):
                x, z = rng.uniform(-3.8, 3.8), rng.uniform(-3.8, 3.8)
                a = rng.uniform(0, TAU)
                w = rng.uniform(0.1, 0.18)
                m.poly([(x + math.cos(a) * w, 0.055, z + math.sin(a) * w), (x - math.sin(a) * w * 0.6, 0.055,
                                                                             z + math.cos(a) * w * 0.6),
                        (x - math.cos(a) * w, 0.055, z - math.sin(a) * w), (x + math.sin(a) * w * 0.6, 0.055,
                                                                            z - math.cos(a) * w * 0.6)][::-1],
                       "leaves_autumn", outward=(x, -1.0, z))
    return H.one(f"gothic_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0])


PATCHES = ["graveyard", "haunted_grounds", "abbey_ruins", "pumpkin_field"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="graveyard", seed=0, size=32.0, density=1.0):
    """A square of the gothic world, size metres a side (8 m steps).
    graveyard: rows of graves inside iron railings with a gate, a chapel or
    a mausoleum and a crypt; haunted_grounds: the haunted manor among dead
    trees and lantern posts; abbey_ruins: a ruined abbey and its old graves;
    pumpkin_field: pumpkin patches and a scarecrow round a well."""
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

    def mix_tiles(a, b, cut=0.55):
        return lambda i, j, x, z: ("gothic/ground", b if scatter.noise(x, z, 16.0, seed) > cut else a)

    gloom = L("gothic/plant", {"dead_oak": 2, "thorn_bush": 3, "yew": 1, "toadstools": 2}, 6.0, 0.4 * dens, 0.3, 1.0, 4)
    if variant == "graveyard":
        tiles = mix_tiles("cemetery_grass", "grave_soil", 0.62)
        R = half - 1.5
        side = 2 * R
        for k in range(4):                                             # iron railings round it, the gate in front
            turn = k * math.pi / 2
            ox, oz = [(-R, R), (R, R), (R, -R), (-R, -R)][k]
            dx, dz = math.cos(turn), -math.sin(turn)
            if k == 0:
                w1 = (side - 4.0) / 2
                put(_kit("gothic/structure", "cemetery_fence", seed + k, length=w1), ox, oz, turn)
                put(_kit("gothic/structure", "cemetery_gate", seed), ox + dx * w1, oz + dz * w1, turn)
                put(_kit("gothic/structure", "cemetery_fence", seed + 9, length=w1), ox + dx * (w1 + 4.0),
                    oz + dz * (w1 + 4.0), turn)
            else:
                put(_kit("gothic/structure", "cemetery_fence", seed + k, length=side), ox, oz, turn)
        if half >= 16:
            put(_kit("gothic/structure", rng.pick(["chapel", "mausoleum"]), seed), 0.0, -R + 6.5, 0.0, 6.0)
            put(_kit("gothic/structure", "crypt_entrance", seed), R - 4.0, -R + 3.5, 0.0, 2.6)
        paths.append(([(0.0, half), (0.0, -R + 9.0)], 2.5))
        kinds = ["headstone", "headstone", "headstone", "cross", "cross", "slab", "sunken", "angel", "obelisk"]
        z = R - 3.0
        j = 0
        while z > -R + (12.0 if half >= 16 else 3.0):
            for x in [i * 1.8 for i in range(-int((R - 2) / 1.8), int((R - 2) / 1.8) + 1)]:
                if abs(x) < 2.0 or rng.random() > 0.8 * dens:
                    continue
                v = rng.pick(kinds) if rng.random() > 0.04 else "open_grave"
                put(_kit("gothic/grave", v, seed + j), x + rng.uniform(-0.1, 0.1), z, rng.uniform(-0.08, 0.08), 0.0)
                j += 1
            z -= 3.2
        for x in (-2.2, 2.2):
            put(_kit("gothic/prop", "lantern_post", seed), x, R - 1.5, 0.0, 0.3)
        layers = [L("gothic/plant", {"yew": 1, "dead_oak": 1}, 9.0, 0.15 * dens, 0.0, 1.2, 2)]
    elif variant == "haunted_grounds":
        tiles = mix_tiles("dead_grass", "leaf_litter", 0.5)
        if half >= 16:
            put(_kit("gothic/structure", "haunted_manor", seed), 0.0, -half + 9.0, 0.0, 9.0)
        paths.append(([(0.0, half), (0.0, -half + 15.0)], 3.0))
        for k in range(int(half / 5)):
            for sx in (-1, 1):
                put(_kit("gothic/prop", "lantern_post", seed + k), sx * 2.2, half - 3.0 - k * 6.0, 0.0, 0.3)
        put(_kit("gothic/prop", "ghost", seed), rng.uniform(-half / 2, half / 2), rng.uniform(0, half / 2), 0.0, 0.0)
        put(_kit("gothic/prop", "well", seed), -half + 4.0, half - 5.0, 0.0, 1.0)
        layers = [L("gothic/plant", {"dead_oak": 3, "weeping_willow": 1, "thorn_bush": 2}, 7.0, 0.5 * dens, 0.3, 1.8, 4),
                  L("gothic/grave", {"headstone": 2, "sunken": 2, "cross": 1}, 6.0, 0.2 * dens, 0.6, 0.8, 3),
                  L("gothic/prop", {"pumpkin": 2, "jack_lantern": 1, "bench": 1}, 6.0, 0.2 * dens, 0.2, 0.6, 3)]
    elif variant == "abbey_ruins":
        tiles = mix_tiles("cemetery_grass", "flagstone", 0.7)
        if half >= 16:
            put(_kit("gothic/structure", "ruined_abbey", seed), 0.0, 0.0, rng.uniform(-0.2, 0.2), 13.0)
        layers = [L("gothic/grave", {"headstone": 2, "sunken": 3, "cross": 2, "slab": 1}, 4.0, 0.5 * dens, 0.5, 0.8, 4),
                  gloom, L("gothic/prop", {"gargoyle": 1, "bone_pile": 1}, 9.0, 0.15 * dens, 0.0, 0.6, 2)]
    elif variant == "pumpkin_field":
        tiles = mix_tiles("grave_soil", "dead_grass", 0.6)
        put(_kit("gothic/prop", "well", seed), 0.0, 0.0, 0.0, 1.2)
        put(_kit("gothic/prop", "scarecrow", seed), 4.0, -3.0, rng.uniform(0, TAU), 0.8)
        put(_kit("gothic/prop", "cauldron", seed), -3.5, 3.5, 0.0, 0.8)
        layers = [L("gothic/plant", {"pumpkin_patch": 5, "thorn_bush": 1}, 3.5, 0.75 * dens, 0.2, 1.6, 4),
                  L("gothic/prop", {"jack_lantern": 1, "pumpkin": 2}, 5.0, 0.3 * dens, 0.2, 0.5, 3),
                  L("gothic/plant", {"dead_oak": 1}, 10.0, 0.15 * dens, 0.0, 2.0, 2)]
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"gothic_patch_{variant}_{seed}", LAYOUT, extra)


_LEN = {"length": Param(0.0, 0.0, 60.0, "a cemetery fence's length in metres (0: 8 m)")}
register("gothic", "grave", grave, GRAVES, ("gothic", "prop", "grave"), LAYOUT,
         doc="headstones, crosses, an obelisk, a slab, a weeping angel, an open grave and a sunken one")
register("gothic", "structure", structure, STRUCTURES, ("gothic", "building"), LAYOUT, params=_LEN,
         clips=structure_clips,
         doc="a mausoleum, a chapel, cemetery railings and gate, a crypt entrance, a haunted manor, a ruined abbey, "
             "a jettied town house and a cottage")
register("gothic", "prop", prop, PROPS, ("gothic", "prop"), LAYOUT, clips=prop_clips,
         doc="lantern posts, a coffin, a candelabra, a gargoyle, benches, a cauldron, pumpkins and carved lanterns, a "
             "scarecrow, a well, bones and a ghost")
register("gothic", "plant", plant, PLANTS, ("gothic", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="a dead oak, a weeping willow, a yew, a thorn bush, a pumpkin patch and toadstools")
register("gothic", "animal", animal, list(ANIMALS) + list(BUGS), ("gothic", "animal", "creature"), "folk",
         clips=animal_clips, doc="a raven, a bat, a black cat, a wolf and a grave spider")
register("gothic", "ground", ground, GROUNDS, ("gothic", "tile"), LAYOUT)
register("gothic", "patch", patch, PATCHES, ("gothic", "scatter"), LAYOUT,
         doc="a graveyard, haunted grounds round the manor, abbey ruins and a pumpkin field",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer things than usual")})
