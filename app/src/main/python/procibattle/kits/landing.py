"""Landing kit (the "space" atlas): what stands on the ground of other worlds.
Rock formations and alien plants (regions in the barren, rust, volcanic,
toxic and crystal styles scatter them), and the outposts settlers build:
landing pads, habitat domes and modules, greenhouses, masts, solar arrays,
drill rigs, tanks, and a whole colony as one prefab. Needs numpy.

    f = registry.build("landing/formation", "basalt_column", 3)
    p = registry.build("landing/flora", "glowcap", 1)           # glows (unlit caps)
    pad = registry.build("landing/outpost", "landing_pad", 0)   # meta["pad"]: where a ship sets down
    c = registry.build("landing/outpost", "colony", 2)          # pad, domes, modules, mast, solar...

Metres, +Y up, standing on y = 0 (rocks sink a little into the ground);
fronts and doors face +z.
"""

import math

import numpy as np

from .. import space as S
from ..assembly import box_collider
from ..mesh import Mesh, Model, box, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..noise import rng_for
from ..registry import Param, register
from .space import _lamp, _module, _rock_mesh, dish, truss_beam

LAYOUT = "space"
FORMATIONS = ["boulder", "outcrop", "basalt_column", "vent", "crystal_cluster", "crystal_spire", "hoodoo",
              "ice_spike"]
FLORA = ["bulb", "tendril", "glowcap", "spire", "fan"]
OUTPOSTS = ["landing_pad", "hab_dome", "hab_module", "greenhouse", "comms_mast", "solar_array", "drill_rig", "tank",
            "colony"]
TONES = {"grey": ("rock_grey", "regolith"), "dark": ("rock_dark", "basalt"), "red": ("rust_dust", "rock_grey"),
         "ice": ("ice_rock", "frost"), "pale": ("regolith", "crater_dust")}


def _retone(mesh, tone):
    """Swap the rock mesh's materials for a tone's pair."""
    a, b = TONES[tone]
    swap = {"rock_grey": a, "rock_dark": a, "regolith": b}
    mesh.tris = [t[:6] + (swap.get(t[6], t[6]),) for t in mesh.tris]
    return mesh


def _spike(r, length, mat, tip=0.12, sides=5, cap="crystal"):
    return cylinder(r, r * tip, length, mat, sides, "y", (0.0, length / 2, 0.0), cap_mats=(cap, mat))


def _lean(mesh, rng, base, amount=0.35):
    """Tilt a mesh standing at the origin by a random lean and put it at base."""
    return mesh.transformed(translate(*base), rot_y(float(rng.uniform(0, 2 * math.pi))),
                            rot_z(float(rng.uniform(-amount, amount))), rot_x(float(rng.uniform(-amount, amount))))


# --------------------------------------------------------------------------- formations


def formation(variant="boulder", seed=0, size=None, tone=None):
    """A rock formation `size` metres across (its own default when None): a
    boulder, an outcrop of slabs, basalt columns, a volcanic vent (glowing lava
    in its throat), a cluster or a spire of crystals, a hoodoo (a pillar of soft
    rock under a cap stone) or ice spikes (penitentes). tone: grey, dark, red,
    ice or pale rock."""
    rng = rng_for("formation", variant, seed)
    size = float(size or {"boulder": 3.0, "outcrop": 8.0, "basalt_column": 6.0, "vent": 10.0,
                          "crystal_cluster": 4.0, "crystal_spire": 3.0, "hoodoo": 4.0, "ice_spike": 4.0}[variant])
    tone = tone or {"basalt_column": "dark", "vent": "dark", "hoodoo": "red", "ice_spike": "ice",
                    "crystal_cluster": "dark", "crystal_spire": "dark"}.get(variant, "grey")
    m = Model(f"formation_{variant}_{seed}", {"atlas": LAYOUT, "kind": "formation"})
    mesh = Mesh()
    glow = Mesh()
    height = size * 0.6
    if variant == "boulder":
        rock, pos, _ = _rock_mesh("rocky", seed, size, 2, crater=False)
        mesh.merge(_retone(rock, tone).transformed(translate(0.0, size * 0.18, 0.0)))
        height = float(pos[:, 1].max() + size * 0.18)
    elif variant == "outcrop":
        for k in range(int(rng.integers(3, 6))):
            s = size * rng.uniform(0.3, 0.6)
            rock, _, _ = _rock_mesh("rocky", seed * 7 + k, s, 1, crater=False)
            a = rng.uniform(0, 2 * math.pi)
            d = size * rng.uniform(0.0, 0.3)
            mesh.merge(_retone(rock, tone).transformed(translate(d * math.cos(a), s * 0.25, d * math.sin(a)),
                                                       rot_z(rng.uniform(-0.6, 0.6)), rot_y(a)))
        height = size * 0.5
    elif variant == "basalt_column":
        a_, b_ = TONES[tone]
        cols = int(rng.integers(7, 15))
        for k in range(cols):
            r = size * rng.uniform(0.07, 0.11)
            ang, d = rng.uniform(0, 2 * math.pi), size * 0.4 * math.sqrt(rng.random())
            h = size * rng.uniform(0.3, 1.1) * (1.1 - d / size)
            mesh.merge(cylinder(r, r * 0.97, h, a_, 6, "y", (d * math.cos(ang), h / 2 - 0.2, d * math.sin(ang)),
                                cap_mats=(a_, b_)))
            height = max(height, h)
    elif variant == "vent":
        a_, b_ = TONES[tone]
        h = size * 0.35
        mesh.merge(cylinder(size * 0.5, size * 0.18, h, a_, 12, "y", (0.0, h / 2 - 0.3, 0.0), cap_mats=(a_, b_)))
        throat = cylinder(size * 0.15, size * 0.15, 0.2, "lava", 10, "y", (0.0, h - 0.25, 0.0),
                          cap_mats=("lava", "lava"))
        glow.merge(throat)
        for k in range(int(rng.integers(3, 7))):
            rock, _, _ = _rock_mesh("carbon", seed * 5 + k, size * rng.uniform(0.1, 0.2), 1, crater=False)
            ang = rng.uniform(0, 2 * math.pi)
            d = size * rng.uniform(0.45, 0.7)
            mesh.merge(_retone(rock, tone).transformed(translate(d * math.cos(ang), 0.1, d * math.sin(ang))))
        height = h
        m.meta["light"] = {"pos": [0.0, h + 0.5, 0.0], "colour": [1.0, 0.5, 0.15], "range": size * 2.0}
    elif variant in ("crystal_cluster", "crystal_spire"):
        rock, _, _ = _rock_mesh("crystal", seed, size * 0.45, 1, crater=False)
        mesh.merge(_retone(rock, tone).transformed(translate(0.0, size * 0.05, 0.0)))
        n = int(rng.integers(6, 12)) if variant == "crystal_cluster" else int(rng.integers(3, 6))
        for k in range(n):
            big = variant == "crystal_spire" and k == 0
            length = size * (rng.uniform(1.4, 2.2) if big else rng.uniform(0.35, 0.9))
            r = length * rng.uniform(0.09, 0.14)
            mat = "crystal_glow" if rng.random() < 0.5 else "crystal"
            spike = _spike(r, length, mat, 0.08, 6 if big else 5)
            base = (0.0, 0.0, 0.0) if big else (rng.uniform(-0.25, 0.25) * size, 0.0, rng.uniform(-0.25, 0.25) * size)
            (glow if mat == "crystal_glow" else mesh).merge(_lean(spike, rng, base, 0.15 if big else 0.6))
            height = max(height, length)
    elif variant == "hoodoo":
        a_, b_ = TONES[tone]
        y, r = 0.0, size * 0.32
        for k in range(int(rng.integers(3, 5))):
            h = size * rng.uniform(0.35, 0.6)
            r1 = r * rng.uniform(0.6, 0.85)
            mesh.merge(cylinder(r, r1, h, a_ if k % 2 == 0 else b_, 8, "y", (0.0, y + h / 2, 0.0)))
            y, r = y + h, r1 * rng.uniform(0.9, 1.1)
        cap, _, _ = _rock_mesh("rocky", seed * 3 + 1, size * 0.5, 1, crater=False)
        mesh.merge(_retone(cap, "dark").transformed(translate(0.0, y + size * 0.05, 0.0), rot_y(rng.uniform(0, 6))))
        height = y + size * 0.2
    elif variant == "ice_spike":
        for k in range(int(rng.integers(5, 11))):
            length = size * rng.uniform(0.4, 1.0)
            spike = _spike(length * 0.12, length, "ice_rock" if k % 3 else "frost", 0.05, 5, "frost")
            base = (rng.uniform(-0.35, 0.35) * size, -0.1, rng.uniform(-0.35, 0.35) * size)
            mesh.merge(_lean(spike, rng, base, 0.2))
            height = max(height, length)
    else:
        raise ValueError(f"unknown formation {variant!r}: use one of {FORMATIONS}")
    m.add("rock", mesh)
    if glow.tris:
        m.add("glow", glow)
    m.meta["formation"] = {"kind": variant, "size": size, "height": round(height, 2), "tone": tone}
    lo, hi = m.world_mesh().bounds()
    box_collider(m, "rock", lo, hi)
    return m


# --------------------------------------------------------------------------- flora


def flora(variant="bulb", seed=0, size=None, glow=None):
    """An alien plant about `size` metres tall: bulbs on stalks, tendrils
    curling up, glowcaps (fungi whose caps shine), a ribbed spire, or fans of
    fronds. glow: whether its lights shine (default by kind)."""
    rng = rng_for("flora", variant, seed)
    size = float(size or {"bulb": 2.5, "tendril": 3.5, "glowcap": 2.0, "spire": 6.0, "fan": 3.0}[variant])
    glow = (variant in ("glowcap", "bulb")) if glow is None or glow == -1 else bool(glow)
    lit = "bio_glow" if glow else "alien_cap"
    m = Model(f"flora_{variant}_{seed}", {"atlas": LAYOUT, "kind": "flora"})
    body, shine = Mesh(), Mesh()
    if variant == "bulb":
        for k in range(int(rng.integers(2, 5))):
            h = size * rng.uniform(0.5, 1.0)
            stalk = cylinder(size * 0.04, size * 0.03, h, "alien_frond", 5, "y", (0.0, h / 2, 0.0))
            bulb = sphere(size * rng.uniform(0.12, 0.2), "alien_skin", 5, 8, (0.0, h, 0.0), (1.0, 1.3, 1.0))
            spot = sphere(size * 0.06, lit, 3, 6, (0.0, h + size * 0.2, 0.0))
            base = (rng.uniform(-0.2, 0.2) * size, 0.0, rng.uniform(-0.2, 0.2) * size)
            ang = float(rng.uniform(0, 2 * math.pi))
            lean = float(rng.uniform(-0.3, 0.3))
            for mesh, part in ((stalk, body), (bulb, body), (spot, shine)):
                part.merge(mesh.transformed(translate(*base), rot_y(ang), rot_z(lean)))
    elif variant == "tendril":
        for k in range(int(rng.integers(3, 6))):
            ang = float(rng.uniform(0, 2 * math.pi))
            p = np.array([rng.uniform(-0.2, 0.2) * size, 0.0, rng.uniform(-0.2, 0.2) * size])
            d = np.array([math.cos(ang) * 0.3, 1.0, math.sin(ang) * 0.3])
            r = size * 0.06
            segs = 6
            for s in range(segs):
                step = size * rng.uniform(0.75, 1.0) / segs
                d = S._unit(d + np.array([math.cos(ang) * 0.25, 0.05 - 0.1 * s / segs, math.sin(ang) * 0.25]))
                q = p + d * step
                body.merge(_segment(p, q, r, r * 0.8, "alien_skin" if s % 2 else "alien_frond"))
                p, r = q, r * 0.8
            shine.merge(sphere(r * 1.6, lit if glow else "alien_cap", 3, 6, tuple(p)))
    elif variant == "glowcap":
        for k in range(int(rng.integers(1, 4))):
            h = size * (rng.uniform(0.7, 1.0) if k == 0 else rng.uniform(0.3, 0.6))
            r = h * rng.uniform(0.35, 0.5)
            base = (0.0, 0.0, 0.0) if k == 0 else (rng.uniform(-0.4, 0.4) * size, 0.0, rng.uniform(-0.4, 0.4) * size)
            body.merge(cylinder(r * 0.2, r * 0.15, h, "alien_skin", 6, "y", (base[0], h / 2, base[2])))
            cap = cylinder(r, r * 0.25, r * 0.5, lit, 10, "y", (base[0], h + r * 0.15, base[2]),
                           cap_mats=("alien_skin", lit))
            (shine if glow else body).merge(cap)
    elif variant == "spire":
        h = size
        ribs = int(rng.integers(5, 8))
        body.merge(cylinder(size * 0.16, size * 0.02, h, "alien_skin", ribs, "y", (0.0, h / 2, 0.0)))
        for k in range(int(rng.integers(3, 6))):
            y = h * rng.uniform(0.2, 0.75)
            ang = float(rng.uniform(0, 2 * math.pi))
            spine = _spike(size * 0.03, size * 0.25, "alien_frond", 0.1, 4, "alien_frond")
            body.merge(spine.transformed(translate(0.0, y, 0.0), rot_y(ang), rot_z(-1.1)))
        shine.merge(sphere(size * 0.04, lit, 3, 6, (0.0, h, 0.0)))
    elif variant == "fan":
        for k in range(int(rng.integers(3, 6))):
            h = size * rng.uniform(0.4, 1.0)
            ang = float(rng.uniform(0, 2 * math.pi))
            stalk = cylinder(size * 0.03, size * 0.025, h, "alien_skin", 5, "y", (0.0, h / 2, 0.0))
            w = size * rng.uniform(0.35, 0.55)
            leaf = Mesh()
            pts = [(0.0, h, 0.0)] + [(w * math.cos(a), h + w * 0.9 * math.sin(a), 0.0)
                                     for a in np.linspace(0.25, math.pi - 0.25, 6)]
            uvs = [(0.5, 1.0)] + [(0.5 + 0.5 * math.cos(a), 1.0 - math.sin(a))
                                  for a in np.linspace(0.25, math.pi - 0.25, 6)]
            leaf.poly(pts, "alien_frond", outward=(0.0, h, -1.0), uvs=uvs)
            leaf.poly(pts[::-1], "alien_frond", outward=(0.0, h, 1.0), uvs=uvs[::-1])
            for mesh in (stalk, leaf):
                body.merge(mesh.transformed(rot_y(ang), rot_z(float(rng.uniform(-0.25, 0.25)))))
    else:
        raise ValueError(f"unknown flora {variant!r}: use one of {FLORA}")
    m.add("plant", body)
    if shine.tris:
        m.add("glow", shine)
    m.meta["flora"] = {"kind": variant, "height": size, "glow": glow}
    if glow:
        m.meta["light"] = {"pos": [0.0, size, 0.0], "colour": [0.45, 1.0, 0.8], "range": size * 2.5}
    return m


def _segment(a, b, r0, r1, mat):
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    L = float(np.linalg.norm(d))
    c = cylinder(r0, r1, L, mat, 5, "y", (0.0, L / 2, 0.0))
    yaw = math.atan2(d[0], d[2])
    pitch = math.acos(max(-1.0, min(1.0, d[1] / max(L, 1e-9))))
    return c.transformed(translate(*a), rot_y(yaw), rot_x(pitch))


# --------------------------------------------------------------------------- outposts


def _pad(radius, lights=True):
    mesh, lamps = Mesh(), Mesh()
    sides = 6
    with uv_density(4.0):
        mesh.merge(cylinder(radius, radius * 1.04, 0.5, "gunmetal", sides, "y", (0.0, 0.25, 0.0),
                            cap_mats=("gunmetal", "pad_concrete")))
    # the painted band and the target circle, a hair above the deck
    y = 0.52
    for r0, r1, mat in ((radius * 0.78, radius * 0.88, "pad_marking"), (radius * 0.2, radius * 0.26, "pad_marking")):
        seg = 6 if r0 > radius * 0.5 else 16
        for i in range(seg):
            turn = math.pi / 6 * (seg == 6)
            a0, a1 = 2 * math.pi * i / seg + turn, 2 * math.pi * (i + 1) / seg + turn
            k = 1.0 if seg == 16 else 1.0
            pts = [(r0 * math.cos(a0) * k, y, r0 * math.sin(a0) * k), (r0 * math.cos(a1), y, r0 * math.sin(a1)),
                   (r1 * math.cos(a1), y, r1 * math.sin(a1)), (r1 * math.cos(a0), y, r1 * math.sin(a0))]
            mesh.poly(pts, mat, outward=(0.0, -10.0, 0.0), uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
    if lights:
        for i in range(6):
            a = 2 * math.pi * i / 6 + math.pi / 6
            _lamp(lamps, (radius * 0.97 * math.cos(a), 0.65, radius * 0.97 * math.sin(a)), "lamp_amber", 0.35)
    return mesh, lamps


def _dome(r, wall=1.0):
    m = Mesh()
    m.merge(cylinder(r, r, wall, "hab_module", 16, "y", (0.0, wall / 2, 0.0)))
    with uv_density(3.0):
        m.merge(sphere(r, "dome_glass", 5, 16, (0.0, wall, 0.0), hemisphere=True))
    m.merge(box(2.4, 2.6, 2.0, {"front": "airlock_door", "default": "hull_plate"}, (0.0, 1.3, r + 0.6)))
    return m


def _hab_module(length, r=2.2):
    m = Mesh()
    m.merge(_module(r, length, "hab_module", "x", (0.0, r + 0.9, 0.0), 10))
    m.merge(box(length * 0.8, 0.5, 0.06, "station_windows", (0.0, r + 1.3, r * 0.97)))
    for x in (-length * 0.35, length * 0.35):
        for z in (-r * 0.6, r * 0.6):
            m.merge(cylinder(0.15, 0.15, 1.2, "gunmetal", 5, "y", (x, 0.6, z)))
    m.merge(box(1.8, 2.2, 1.2, {"front": "airlock_door", "default": "hull_plate"}, (length / 2 + 0.4, r + 0.6, 0.0)))
    return m


def _greenhouse(length, r=3.0):
    m = Mesh()
    m.merge(box(length, 0.4, r * 2, {"top": "grate_floor", "default": "gunmetal"}, (0.0, 0.2, 0.0)))
    with uv_density(3.0):
        tube = cylinder(r, r, length, "dome_glass", 12, "x", (0.0, 0.4, 0.0), cap_mats=("dome_glass", "dome_glass"))
    m.tris = m.tris + [t for t in tube.tris if min(t[0][1], t[1][1], t[2][1]) >= 0.39]
    for x in np.linspace(-length * 0.4, length * 0.4, 4):
        for z in (-r * 0.45, r * 0.45):
            m.merge(box(length * 0.18, 0.5, 0.8, "jungle", (float(x), 0.65, z)))
    return m


def _mast(h):
    m, lamps = Mesh(), Mesh()
    m.merge(truss_beam((0.0, 0.0, 0.0), (0.0, h, 0.0), 0.9))
    m.merge(dish(2.2, 0.8).transformed(translate(0.0, h * 0.8, 0.6), rot_x(-0.5)))
    m.merge(box(1.6, 1.6, 1.6, "hull_plate", (0.0, 0.8, 0.0)))
    _lamp(lamps, (0.0, h + 0.3, 0.0), "lamp_red", 0.4)
    return m, lamps


def _solar(rows, cols):
    m = Mesh()
    for i in range(rows):
        for j in range(cols):
            x, z = (j - (cols - 1) / 2) * 4.2, (i - (rows - 1) / 2) * 3.4
            m.merge(cylinder(0.12, 0.12, 1.4, "gunmetal", 5, "y", (x, 0.7, z)))
            panel = box(3.8, 0.1, 2.2, {"top": "solar_panel", "default": "radiator"})
            m.merge(panel.transformed(translate(x, 1.5, z), rot_x(-0.45)))
    return m


def _drill(h):
    m, lamps = Mesh(), Mesh()
    m.merge(box(6.0, 0.6, 6.0, {"top": "hazard", "default": "gunmetal"}, (0.0, 0.3, 0.0)))
    for a in range(4):
        ang = math.pi / 4 + a * math.pi / 2
        m.merge(truss_beam((2.6 * math.cos(ang), 0.6, 2.6 * math.sin(ang)), (0.0, h, 0.0), 0.5))
    m.merge(cylinder(0.5, 0.5, h + 1.0, "steel", 8, "y", (0.0, (h + 1.0) / 2 - 0.5, 0.0)))
    m.merge(box(2.0, 1.6, 1.6, "paint_yellow", (0.0, h * 0.5, 0.0)))
    _lamp(lamps, (0.0, h + 0.3, 0.0), "lamp_amber", 0.4)
    return m, lamps


def _tanks():
    m = Mesh()
    for x in (-2.2, 2.2):
        m.merge(cylinder(1.8, 1.8, 5.0, "white_paint", 12, "y", (x, 2.9, 0.0), cap_mats=("gunmetal", "white_paint")))
        m.merge(sphere(1.8, "white_paint", 4, 12, (x, 5.4, 0.0), hemisphere=True))
        for z in (-1.2, 1.2):
            m.merge(cylinder(0.15, 0.15, 0.6, "gunmetal", 5, "y", (x, 0.3, z)))
    m.merge(cylinder(0.25, 0.25, 4.4, "pipe_run", 6, "x", (0.0, 1.2, 0.0)))
    return m


def outpost(variant="landing_pad", seed=0, radius=12.0, lights=True):
    """A building of a surface outpost: a landing pad (`radius` metres,
    meta["pad"]), a habitat dome, a habitat module on legs, a greenhouse, a
    comms mast with its dish, a solar array, a drill rig, fuel tanks, or a
    colony (a pad and the rest laid round it, meta["colony"] listing them)."""
    rng = rng_for("outpost", variant, seed)
    m = Model(f"outpost_{variant}_{seed}", {"atlas": LAYOUT, "kind": "outpost"})
    lamps = Mesh()
    if variant == "landing_pad":
        mesh, lamps = _pad(radius, lights)
        m.add("pad", mesh)
        m.meta["pad"] = {"centre": [0.0, 0.5, 0.0], "radius": radius, "top": 0.5}
        m.meta["spots"] = [{"name": "land", "pos": [0.0, 0.5, 0.0], "rot": [0.0, 0.0, 0.0]}]
    elif variant == "hab_dome":
        r = float(rng.uniform(5.0, 8.0))
        m.add("dome", _dome(r))
        m.meta["door"] = [0.0, 0.0, r + 1.6]
    elif variant == "hab_module":
        m.add("module", _hab_module(float(rng.uniform(8.0, 14.0))))
    elif variant == "greenhouse":
        m.add("greenhouse", _greenhouse(float(rng.uniform(10.0, 16.0))))
    elif variant == "comms_mast":
        mesh, lamps = _mast(float(rng.uniform(12.0, 20.0)))
        m.add("mast", mesh)
    elif variant == "solar_array":
        m.add("array", _solar(int(rng.integers(2, 4)), int(rng.integers(3, 6))))
    elif variant == "drill_rig":
        mesh, lamps = _drill(float(rng.uniform(9.0, 14.0)))
        m.add("rig", mesh)
    elif variant == "tank":
        m.add("tanks", _tanks())
    elif variant == "colony":
        return colony(seed, radius, lights)
    else:
        raise ValueError(f"unknown outpost {variant!r}: use one of {OUTPOSTS}")
    if lights and lamps.tris:
        m.add("lights", lamps)
    first = next(iter(m.parts))
    lo, hi = m.world_mesh().bounds()
    box_collider(m, first, lo, hi)
    return m


def colony(seed=0, radius=12.0, lights=True, pieces=None):
    """A pad in the middle and the colony's buildings round it. meta["colony"]
    lists each piece (kind, pos, turn); meta["pad"] is the pad's centre."""
    rng = rng_for("colony", seed)
    m = Model(f"colony_{seed}", {"atlas": LAYOUT, "kind": "outpost"})
    pad, pl = _pad(radius, lights)
    m.add("pad", pad)
    if lights:
        m.add("pad_lights", pl)
    kinds = pieces or (["hab_dome", "hab_dome", "hab_module", "greenhouse", "comms_mast", "solar_array", "tank"]
                       + (["drill_rig"] if rng.random() < 0.6 else []))
    placed = []
    ring = radius + 14.0
    angles = np.linspace(0, 2 * math.pi, len(kinds), endpoint=False) + rng.uniform(0, 1)
    for k, (kind, a) in enumerate(zip(kinds, angles)):
        d = ring + rng.uniform(0, 8)
        x, z = d * math.cos(a), d * math.sin(a)
        turn = math.atan2(-x, -z)  # doors (+z) face the pad
        piece = outpost(kind, int(rng.integers(1 << 30)), lights=lights)
        for name, part in piece.parts.items():
            m.add(f"{kind}_{k}_{name}", part.mesh.transformed(translate(x, 0.0, z), rot_y(turn)))
        placed.append({"kind": kind, "pos": [round(x, 2), 0.0, round(z, 2)], "turn": round(turn, 4)})
    m.meta["pad"] = {"centre": [0.0, 0.5, 0.0], "radius": radius, "top": 0.5}
    m.meta["colony"] = {"pieces": placed, "radius": ring + 12.0}
    m.meta["spots"] = [{"name": "land", "pos": [0.0, 0.5, 0.0], "rot": [0.0, 0.0, 0.0]}]
    return m


# --------------------------------------------------------------------------- the site


_SITES = {}


def _landing(kind, seed, size):
    from ..landing import Landing
    key = (kind, seed, size)
    if key not in _SITES:
        if len(_SITES) > 8:
            _SITES.clear()
        _SITES[key] = Landing(kind, seed=seed, size=size)
    return _SITES[key]


def site(variant="terran", seed=0, size=128, nature=True):
    """The landing site on a planet of a space kind (procibattle.landing): the
    chunk round the pad, with its pad or colony, the ship, and what grows or
    stands there, as one prefab. meta["landing"] has the site's info(); built in the space atlas."""
    return _landing(variant, seed, size).zone_model(nature, LAYOUT)


# --------------------------------------------------------------------------- registry

register("landing", "formation", formation, FORMATIONS, ("landing", "rock", "nature", "prop"), LAYOUT,
         params={"size": Param(0.0, 0.0, 40.0, "metres across (0: the kind's own)"),
                 "tone": Param("", doc="rock colour ('': the kind's own)", choices=["", *TONES])})
register("landing", "flora", flora, FLORA, ("landing", "plant", "nature", "prop"), LAYOUT,
         params={"size": Param(0.0, 0.0, 20.0, "metres tall (0: the kind's own)"),
                 "glow": Param(-1, -1, 1, "1: its lights shine, 0: they do not, -1: by kind")})
register("landing", "site", site, S.ROCKY, ("landing", "terrain", "prefab", "space"), "space",
         params={"size": Param(128, 64, 512, "the region's cells (8 m each)"),
                 "nature": Param(True, doc="plants and rocks")})
register("landing", "outpost", outpost, OUTPOSTS, ("landing", "outpost", "building", "space"), LAYOUT,
         params={"radius": Param(12.0, 6.0, 30.0, "landing pad radius (metres)"),
                 "lights": Param(True, doc="lamps on the pad and masts")})
