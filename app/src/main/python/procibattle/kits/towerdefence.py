"""The tower defence kit: towers to build and upgrade, the creeps that walk
the path, the path itself and whole generated maps. Towers (arrow, cannon,
mage, frost, tesla, mortar, laser and missile) come at three levels
(`level`), each taller and better armed than the last. Their heads turn to
aim in "aim" (the mage's orb and the frost crystal spin in it); each has a
"muzzle" socket and meta stats (range, damage, rate, splash, slow, chain,
targets, cost and the cost of the next level). Creeps (a slime, a runner, a
brute, a bat, an armoured beetle, a swarmer, a raptor and a boss) are beast
rigs on the "folk" atlas with their hit points, speed, armour and bounty
in meta. 4 m tiles lay the path (straight, corner, tee, cross, spawn and
goal), build pads and blocked ground in four themes; props include the
crystal core to defend, the spawn portal, barricades, spike traps, a gold
mine and a range ring; projectiles fly along +z. A map is a whole level: a
winding path from a portal to the core, pads beside it, scenery, and in
meta the path's waypoints, the pads and a list of waves.

Everything but the creeps is on the "arcade" atlas, which the shoot-em-up
kit shares.
"""

import math

from .. import assembly as asm
from .. import beast, registry
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, flat_poly, rot_x, rot_y, rot_z, scale, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import fin, floor, meta_size, torus

LAYOUT = "arcade"
TAU = N.TAU
CELL = 4.0
THEMES = ["meadow", "desert", "frost", "volcano"]
_GROUND = {"meadow": "grass", "desert": "sand", "frost": "snow", "volcano": "ash"}
_PATH = {"meadow": "td_path", "desert": "sandstone", "frost": "ice", "volcano": "basalt"}
_ROCK = {"meadow": "rock", "desert": "sandstone", "frost": "rock", "volcano": "basalt"}


def _rng(*key):
    return N.rng_for("towerdefence", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- towers

TOWERS = ["arrow", "cannon", "mage", "frost", "tesla", "mortar", "laser", "missile"]
# range (m), damage, shots/s, splash radius, slow, chain, targets, cost; each level multiplies
STATS = {
    "arrow": (14.0, 8, 2.0, 0.0, 0.0, 0, "both", 60),
    "cannon": (11.0, 30, 0.6, 2.0, 0.0, 0, "ground", 90),
    "mage": (12.0, 18, 1.0, 0.0, 0.0, 0, "both", 110),
    "frost": (10.0, 4, 1.2, 2.5, 0.4, 0, "both", 80),
    "tesla": (9.0, 14, 1.0, 0.0, 0.0, 3, "ground", 120),
    "mortar": (20.0, 45, 0.35, 3.0, 0.0, 0, "ground", 130),
    "laser": (15.0, 6, 8.0, 0.0, 0.0, 0, "both", 150),
    "missile": (22.0, 40, 0.5, 1.5, 0.0, 0, "air", 140),
}
SCIFI = {"tesla", "laser", "missile"}


def stats(variant, level=1):
    """A tower's numbers at a level (1 to 3)."""
    rng_, dmg, rate, splash, slow, chain, targets, cost = STATS[variant]
    k = level - 1
    return {"range": round(rng_ * (1 + 0.15 * k), 2), "damage": round(dmg * (1 + 0.6 * k), 1),
            "rate": round(rate * (1 + 0.2 * k), 2), "splash": round(splash * (1 + 0.25 * k), 2),
            "slow": round(min(0.8, slow * (1 + 0.25 * k)), 2), "chain": chain + k if chain else 0,
            "targets": targets, "cost": cost, "upgrade": round(cost * (0.8 + 0.4 * k)) if level < 3 else None}


def _base(b, variant, level, rng):
    """The tower's body; returns the height its head sits at."""
    h = 1.6 + level * 1.1
    if variant in SCIFI:
        b.merge(box(3.4, 0.4, 3.4, "hull_plate_dark", center=(0.0, 0.2, 0.0)))
        b.merge(S.lathe([(1.4, 0.4), (1.1, h * 0.5), (0.9, h - 0.3), (1.2, h - 0.15), (1.2, h), (0.0, h)], 8,
                        "panel_tech", seg_mats=["panel_tech", "panel_tech", "gunmetal", "gunmetal", "gunmetal"]))
        for k in range(4):
            a = TAU * k / 4 + TAU / 8
            b.merge(box(0.25, h * 0.5, 0.25, "hazard" if level == 3 else "gunmetal",
                        center=(math.cos(a) * 1.35, 0.4 + h * 0.25, math.sin(a) * 1.35)).transformed(rot_y(0.0)))
        for k in range(level):
            b.merge(cylinder(1.15 - k * 0.05, 1.15 - k * 0.05, 0.08, "energy_blue", 8, "y", (0.0, 0.9 + k * 0.8, 0.0)))
    else:
        mat = "planks" if level == 1 and variant == "arrow" else ("stone" if level < 3 else "marble")
        b.merge(box(3.4, 0.3, 3.4, "flagstone", center=(0.0, 0.15, 0.0)))
        b.merge(S.lathe([(1.5, 0.3), (1.25, h), (0.0, h)], 8 if level < 3 else 12, mat))
        b.merge(S.lathe([(1.45, h), (1.45, h + 0.15), (0.0, h + 0.15)], 12, "stone" if level < 3 else "gold"))
        n = 8
        for k in range(n):                                          # crenellations
            a = TAU * k / n
            b.merge(box(0.4, 0.45, 0.3, mat, center=(0.0, 0.0, 0.0)).transformed(rot_y(-a)),
                    translate(math.cos(a) * 1.3, h + 0.37, math.sin(a) * 1.3))
        H.door(b, (0.0, 0.3, 1.45), (0.0, 1.0), 0.8, 1.4, "dark_wood", "stone", 0.08)
        if level >= 2:
            for k in range(2):
                a = TAU * (k + 0.25) / 2
                H.window(b, (math.cos(a) * 1.3, h * 0.6, math.sin(a) * 1.3), (math.cos(a), math.sin(a)), 0.3, 0.6,
                         "lamp_amber", "stone", sill=False)
        h += 0.15
    if level == 3:                                                  # a banner and the upgrade badge
        side = "banner_blue" if variant not in SCIFI else "hazard"
        b.merge(box(0.7, 1.2, 0.04, side, center=(0.0, h * 0.55, 1.55 if variant not in SCIFI else 1.25)))
    if level >= 2:
        b.merge(box(0.5, 0.5, 0.04, "upgrade_star", center=(0.9, 0.9, 1.45 if variant not in SCIFI else 1.2)))
    return h


def _head(variant, level, rng):
    """The turning head, in its own frame (y = 0 at the tower top); returns
    the mesh and the muzzle position."""
    hd = Mesh()
    if variant == "arrow":
        hd.merge(cylinder(0.9, 0.9, 0.15, "oak", 8, "y", (0.0, 0.08, 0.0)))
        bows = 1 if level < 3 else 2
        for i in range(bows):
            x = (i - (bows - 1) / 2) * 0.6
            hd.merge(box(0.18, 0.18, 1.4, "dark_wood", center=(x, 0.55, 0.2)))
            arc = [(x + math.sin(t) * 0.7, 0.55, 0.75 - (1 - math.cos(t)) * 0.4) for t in (-1.2, -0.6, 0.0, 0.6, 1.2)]
            hd.merge(N.limb(arc, [0.05] * 5, "oak", 4))
            hd.merge(N.limb([arc[0], (x, 0.55, 0.0), arc[-1]], [0.01] * 3, "canvas", 3))
            hd.merge(cylinder(0.025, 0.025, 1.2, "iron", 4, "z", (x, 0.62, 0.4)))
        hd.merge(box(0.3, 0.5, 0.3, "oak", center=(0.0, 0.3, -0.1)))
        muzzle = (0.0, 0.62, 1.0)
    elif variant == "cannon":
        hd.merge(cylinder(0.85, 0.85, 0.2, "iron", 10, "y", (0.0, 0.1, 0.0)))
        n = 1 if level == 1 else 2
        for i in range(n):
            x = (i - (n - 1) / 2) * 0.5
            barrel = S.lathe([(0.3, 0.0), (0.26, 0.4), (0.2, 1.4), (0.24, 1.5), (0.24, 1.6), (0.16, 1.6)], 10,
                             "gunmetal" if level < 3 else "brass")
            hd.merge(barrel.transformed(rot_x(math.pi / 2)), translate(x, 0.6, -0.3))
        for sx in (-0.55, 0.55):
            hd.merge(box(0.12, 0.7, 0.9, "dark_wood", center=(sx, 0.45, -0.1)))
        muzzle = (0.0, 0.6, 1.35)
    elif variant == "mage":
        hd.merge(sphere(0.45 + 0.1 * level, "magic_purple", 3, 10, (0.0, 1.1, 0.0)))
        for k in range(level):
            ring = torus(0.8 + k * 0.25, 0.04, "gold", 16, 4)
            hd.merge(ring.transformed(rot_x(0.5 + k * 0.6)).transformed(rot_z(k * 0.9)), translate(0.0, 1.1, 0.0))
        for k in range(4):
            a = TAU * k / 4
            hd.merge(N.limb([(math.cos(a) * 1.0, 0.0, math.sin(a) * 1.0), (math.cos(a) * 0.7, 0.5, math.sin(a) * 0.7)],
                            [0.08, 0.04], "arcane_stone", 4))
        muzzle = (0.0, 1.1, 0.0)
    elif variant == "frost":
        for k in range(3 + level * 2):
            a = TAU * k / (3 + level * 2)
            tilt = 0.0 if k == 0 else 0.45
            r = 0.2 if k == 0 else 0.13
            L = 1.6 + 0.3 * level if k == 0 else rng.uniform(0.8, 1.3)
            cr = S.lathe([(r, 0.0), (r, L * 0.8), (0.0, L)], 6, "ice")
            cr = cr.transformed(rot_z(tilt)).transformed(rot_y(a))
            hd.merge(cr, translate(0.0, 0.1, 0.0))
        hd.merge(cylinder(0.8, 0.6, 0.2, "frost", 8, "y", (0.0, 0.1, 0.0)))
        muzzle = (0.0, 1.2, 0.0)
    elif variant == "tesla":
        h = 1.2 + 0.4 * level
        hd.merge(cylinder(0.35, 0.3, h, "copper_coil", 10, "y", (0.0, h / 2, 0.0)))
        for k in range(level + 1):
            hd.merge(torus(0.42, 0.06, "copper", 12, 4, 0.3 + k * h / (level + 1)))
        hd.merge(sphere(0.45, "chrome", 3, 10, (0.0, h + 0.35, 0.0)))
        for k in range(3):                                          # arcs crackling off the ball
            a = TAU * k / 3
            pts = [(0.0, h + 0.35, 0.0)]
            for j in range(1, 4):
                pts.append((math.cos(a) * 0.3 * j, h + 0.35 - 0.15 * j + rng.uniform(-0.1, 0.1),
                            math.sin(a) * 0.3 * j))
            hd.merge(N.limb(pts, [0.03] * 4, "tesla_arc", 3))
        muzzle = (0.0, h + 0.35, 0.0)
    elif variant == "mortar":
        hd.merge(cylinder(0.9, 0.9, 0.25, "iron", 10, "y", (0.0, 0.12, 0.0)))
        n = 1 if level < 3 else 2
        for i in range(n):
            x = (i - (n - 1) / 2) * 0.7
            tube = S.lathe([(0.42, 0.0), (0.38, 1.2), (0.46, 1.3), (0.46, 1.4), (0.34, 1.4)], 10, "gunmetal")
            hd.merge(tube.transformed(rot_x(0.55)), translate(x, 0.3, -0.35))
            hd.merge(box(0.9, 0.4, 0.5, "iron", center=(x, 0.4, -0.3)))
        muzzle = (0.0, 1.45, 0.4)
    elif variant == "laser":
        hd.merge(box(1.0, 0.5, 1.2, "panel_tech", center=(0.0, 0.35, -0.1)))
        hd.merge(S.lathe([(0.15, 0.0), (0.6, 0.35), (0.62, 0.4), (0.0, 0.4)], 12, "chrome").transformed(rot_x(math.pi / 2)),
                 translate(0.0, 0.7, 0.5))
        hd.merge(cylinder(0.12, 0.12, 0.6 + 0.2 * level, "gunmetal", 8, "z", (0.0, 0.7, 0.9 + 0.1 * level)))
        hd.merge(sphere(0.14, "laser_cyan", 2, 6, (0.0, 0.7, 1.2 + 0.2 * level)))
        muzzle = (0.0, 0.7, 1.35 + 0.2 * level)
    elif variant == "missile":
        hd.merge(cylinder(0.8, 0.8, 0.2, "gunmetal", 8, "y", (0.0, 0.1, 0.0)))
        pods = 2 + 2 * level
        for side in (-1, 1):
            pod = box(0.6, 0.7, 1.4, "hull_plate", center=(0.0, 0.0, 0.0))
            for k in range(pods // 2):
                r, c = divmod(k, 2)
                pod.merge(cylinder(0.1, 0.1, 0.1, "missile_body", 6, "z", (-0.13 + c * 0.26, 0.17 - r * 0.25, 0.7)))
                pod.merge(S.lathe([(0.1, 0.0), (0.0, 0.18)], 6, "paint_red").transformed(rot_x(math.pi / 2)),
                          translate(-0.13 + c * 0.26, 0.17 - r * 0.25, 0.75))
            hd.merge(pod.transformed(rot_x(-0.3)), translate(side * 0.55, 0.75, 0.0))
        muzzle = (0.0, 0.9, 0.8)
    else:
        raise ValueError(variant)
    return hd, muzzle


def tower(variant="arrow", seed=0, level=1):
    """A tower at a level (1 to 3) on a 4 m cell; see the module doc."""
    level = max(1, min(3, int(round(level))))
    rng = _rng("tower", variant, seed)
    m = _model(f"td_{variant}_{level}_{seed}", "tower", tower=variant, level=level, cell=[CELL, CELL],
               **stats(variant, level))
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        h = _base(b, variant, level, rng)
        hd, muzzle = _head(variant, level, rng)
    k = 1.0 if variant in SCIFI else 1.45                         # fantasy heads stand proud of the battlements
    if k != 1.0:
        hd = hd.transformed(scale(k, k, k))
        muzzle = tuple(c * k for c in muzzle)
        h += 0.3
    m.add("head", hd, (0.0, h, 0.0), parent="body")
    if variant in ("mage", "frost"):
        H.joint(m, "head", "y", 0.0, TAU, spin=TAU / (4 if variant == "mage" else 5))
    else:
        H.joint(m, "head", "y", -1.2, 1.2)
    asm.add_socket(m, "muzzle", muzzle, (0.0, 0.0, 1.0), part="head", kind="weapon")
    asm.add_socket(m, "range", (0.0, 0.05, 0.0), (0.0, 1.0, 0.0), part="body", kind="marker")
    asm.box_collider(m, "body", (-1.7, 0.0, -1.7), (1.7, h, 1.7))
    m.parts["body"].mesh = floor(b, -0.05)
    meta_size(m)
    return m


def tower_clips(variant, seed=0, **params):
    return asm.joint_clips(lambda: tower(variant, seed, **params), 8, 6, "aim")


# --------------------------------------------------------------------------- creeps (beast rigs, folk atlas)

CREEPS = ["slime", "runner", "brute", "bat", "beetle", "swarmer", "raptor", "boss"]
# hp, speed (m/s), armour, bounty, flying, lives taken at the core
CREEP_STATS = {"slime": (40, 1.6, 0, 3, False, 1), "runner": (30, 3.6, 0, 4, False, 1),
               "brute": (160, 1.1, 4, 10, False, 2), "bat": (25, 2.8, 0, 4, True, 1),
               "beetle": (90, 1.4, 8, 8, False, 1), "swarmer": (12, 2.6, 0, 1, False, 1),
               "raptor": (70, 3.0, 2, 7, False, 1), "boss": (1200, 0.9, 10, 80, False, 10)}


def creep(variant="slime", seed=0):
    """A creep on a procibattle.beast rig (folk atlas), with its stats in meta."""
    rng = _rng("creep", variant, seed)
    name = f"td_{variant}_{seed}"
    if variant == "slime":
        m = beast.blob(beast.Blob(mat=rng.pick(["slime_green", "slime_blue", "slime_purple"]),
                                  core=rng.pick([None, "gem"])).scaled(rng.uniform(0.9, 1.2)), name)
    elif variant in ("runner", "brute", "boss"):
        kw = {"runner": dict(length=0.8, shoulder=0.55, coat=rng.pick(["fur_grey", "fur_dark"]), ears="pointy"),
              "brute": dict(length=1.5, shoulder=0.95, chest=(0.48, 0.52), hips=(0.4, 0.44), stance="straight",
                            horns="ram", horn=0.4, coat="fur_dark", tusks=0.14, leg_r=0.13, tail="thin",
                            neck=0.3, neck_r=0.2, head=0.36, head_r=0.16, snout=0.2, snout_r=0.11, hooves=True),
              "boss": dict(length=2.8, shoulder=1.7, chest=(0.85, 0.95), hips=(0.7, 0.78), stance="straight",
                           horns="straight", horn=0.9, spines=7, coat="scales_black", belly="hide", tusks=0.3,
                           leg_r=0.24, tail="thick", tail_len=1.4, tail_r=0.22, eyes="eye_glow", neck=0.5,
                           neck_r=0.34, head=0.6, head_r=0.28, snout=0.4, snout_r=0.18, horn_mat="horn")}[variant]
        m = beast.quadruped(beast.Quad(**kw), name)
    elif variant == "bat":
        m = beast.flyer(beast.Flyer(body=(0.16, 0.14, 0.22), head=0.11, ears=0.1, span=1.3, chord=0.35, hover=2.2,
                                    coat="fur_dark"), name)
    elif variant in ("beetle", "swarmer"):
        shell, k = {"beetle": ("chitin_black", 2.6), "swarmer": ("chitin_red", 0.9)}[variant]
        spec = beast.Bug(thorax=(0.12, 0.08, 0.09), abdomen=(0.17, 0.12, 0.2), head=0.06, height=0.1, legs=3,
                         reach=0.32, leg_r=0.016, jaws="mandibles", eyes=2, horn=0.12 if variant == "beetle" else 0.0,
                         shell=shell)
        m = beast.bug(spec.scaled(k), name)
    elif variant == "raptor":
        m = beast.biped(beast.Biped(hip=0.9, length=1.1, coat=rng.pick(["scales_green", "scales_gold"])), name)
    else:
        raise ValueError(variant)
    beast._finish(m)
    hp, speed, armour, bounty, flying, lives = CREEP_STATS[variant]
    m.meta.update(kind="creep", creep=variant, hp=hp, speed=speed, armour=armour, bounty=bounty, flying=flying,
                  lives=lives, walk_speed=speed, run_speed=speed)
    return m


def creep_clips(variant, seed=0):
    return beast.clips(creep(variant, seed))


# --------------------------------------------------------------------------- tiles

TILES = ["straight", "corner", "tee", "cross", "spawn", "goal", "pad", "open", "rocks", "trees", "water"]
_LINKS = {"straight": "ns", "corner": "ne", "tee": "nes", "cross": "nesw", "spawn": "n", "goal": "s"}


def tile(variant="straight", seed=0, theme="meadow"):
    """A 4 x 4 m cell, top at y = 0.05. Path tiles run along z (north is
    -z); a corner turns north to east, a tee adds south. meta["links"] lists
    the sides the path leaves by; "blocked" tiles cannot be built on."""
    rng = _rng("tile", variant, theme, seed)
    m = Mesh()
    g = _GROUND.get(theme, "grass")
    p = _PATH.get(theme, "td_path")
    h = CELL / 2
    with uv_density(1.0):
        H.walls(m, -h, -h, h, h, 0.0, 0.05, "dirt", 1.0)
        links = _LINKS.get(variant, "")
        if links:
            flat_poly([(-h, -h), (h, -h), (h, h), (-h, h)], 0.05, g, cell=2.0, mesh=m)
            w = 1.3
            parts = [(-w, -w, w, w)]
            for side in links:
                parts.append({"n": (-w, -h, w, -w), "s": (-w, w, w, h), "e": (w, -w, h, w), "w": (-h, -w, -w, w)}[side])
            for x0, z0, x1, z1 in parts:
                flat_poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], 0.06, p, cell=2.0, mesh=m)
            for _ in range(rng.randrange(2, 5)):                    # stones along the edge
                side = rng.pick(links)
                t = rng.uniform(-h, h)
                along = side in "ns"
                c = (rng.pick([-1, 1]) * (w + 0.15), t) if along else (t, rng.pick([-1, 1]) * (w + 0.15))
                m.merge(N.rock(rng, 0.12, _ROCK.get(theme, "rock"), 0.6, c=c), translate(0.0, 0.05, 0.0))
            if variant == "spawn":
                m.merge(cylinder(1.2, 1.2, 0.03, "spawn_swirl", 16, "y", (0.0, 0.08, 0.0)))
            elif variant == "goal":
                m.merge(S.lathe([(1.5, 0.05), (1.5, 0.25), (0.0, 0.25)], 8, "arcane_stone"))
        elif variant == "pad":
            flat_poly([(-h, -h), (h, -h), (h, h), (-h, h)], 0.05, g, cell=2.0, mesh=m)
            m.merge(box(3.6, 0.1, 3.6, {"default": "flagstone", "top": "build_pad"}, center=(0.0, 0.1, 0.0)))
        else:
            flat_poly([(-h, -h), (h, -h), (h, h), (-h, h)], 0.05, "water" if variant == "water" else g, cell=2.0,
                      mesh=m)
            if variant == "rocks":
                for _ in range(rng.randrange(3, 6)):
                    c = (rng.uniform(-1.4, 1.4), rng.uniform(-1.4, 1.4))
                    m.merge(N.rock(rng, rng.uniform(0.4, 0.9), _ROCK.get(theme, "rock"), 0.7, c=c),
                            translate(0.0, 0.05, 0.0))
            elif variant == "trees":
                for _ in range(rng.randrange(1, 3)):
                    c = (rng.uniform(-1.0, 1.0), 0.0, rng.uniform(-1.0, 1.0))
                    th = rng.uniform(2.5, 4.0)
                    if theme == "desert":
                        m.merge(S.lathe([(0.25, 0.0), (0.22, th * 0.7), (0.0, th * 0.75)], 8, "moss"),
                                translate(c[0], 0.05, c[2]))
                        for s in (-1, 1):
                            m.merge(N.limb([(c[0], th * 0.35, c[2]), (c[0] + s * 0.6, th * 0.4, c[2]),
                                            (c[0] + s * 0.6, th * 0.6, c[2])], [0.14, 0.13, 0.1], "moss", 6))
                    elif theme == "volcano":
                        m.merge(N.limb([(c[0], 0.05, c[2]), (c[0] + 0.2, th * 0.6, c[2]),
                                        (c[0] - 0.3, th, c[2] + 0.2)], [0.18, 0.1, 0.05], "basalt", 5))
                    else:
                        m.merge(cylinder(0.18, 0.14, th * 0.5, "dark_wood", 6, "y", (c[0], th * 0.25, c[2])))
                        crown = "snow" if theme == "frost" else "leaves"
                        for k in range(3):
                            r = 1.1 - k * 0.3
                            m.merge(S.lathe([(r, 0.0), (0.0, th * 0.4)], 7, crown),
                                    translate(c[0], th * 0.3 + k * th * 0.2, c[2]))
            elif variant == "open":
                for _ in range(rng.randrange(0, 4)):
                    c = (rng.uniform(-1.6, 1.6), rng.uniform(-1.6, 1.6))
                    m.merge(N.tuft(rng, 5, 0.3, 0.12, "dry_grass" if theme != "meadow" else "grass", 0.03, 0.3, c=c),
                            translate(0.0, 0.05, 0.0))
    blocked = variant in ("rocks", "trees", "water") or bool(links)
    return H.one(f"td_tile_{variant}_{theme}_{seed}", m, "tile", LAYOUT, footprint=[CELL, CELL], theme=theme,
                 links=list(links), blocked=blocked, buildable=variant == "pad", water=variant == "water")


# --------------------------------------------------------------------------- props

PROPS = ["crystal_core", "spawn_portal", "barricade", "spike_trap", "gold_mine", "range_ring", "banner", "crates"]


def prop(variant="crystal_core", seed=0):
    """Things of the battlefield. The core spins and glows (meta hp); the
    portal's swirl turns in "run"; the spikes rise and fall in "run"; the
    range ring is 1 m across, to scale to a tower's range."""
    rng = _rng("prop", variant, seed)
    m = _model(f"td_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    clip = None
    with uv_density(1.0):
        if variant == "crystal_core":
            b.merge(S.lathe([(1.6, 0.0), (1.6, 0.3), (1.2, 0.5), (0.8, 0.6), (0.8, 1.0), (0.0, 1.0)], 8, "arcane_stone"))
            for k in range(4):
                a = TAU * k / 4 + TAU / 8
                b.merge(N.limb([(math.cos(a) * 1.4, 0.3, math.sin(a) * 1.4), (math.cos(a) * 0.9, 2.2, math.sin(a) * 0.9)],
                               [0.15, 0.08], "arcane_stone", 5))
            gem = Mesh()
            gem.merge(S.lathe([(0.0, -0.9), (0.6, 0.0), (0.0, 1.1)], 6, "crystal_core"))
            for k in range(5):
                a = TAU * k / 5
                gem.merge(S.lathe([(0.0, -0.3), (0.18, 0.0), (0.0, 0.5)], 5, "crystal_core")
                          .transformed(rot_z(0.6)).transformed(rot_y(a)), translate(0.0, -0.4, 0.0))
            m.add("gem", gem, (0.0, 2.3, 0.0), parent="body")
            H.joint(m, "gem", "y", 0.0, TAU, spin=TAU / 6)
            asm.add_socket(m, "light", (0.0, 2.3, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta.update(hp=20, glows=True, goal=True)
            clip = "run"
        elif variant == "spawn_portal":
            for sx in (-1, 1):
                b.merge(box(0.6, 3.6, 0.6, "arcane_stone", center=(sx * 1.7, 1.8, 0.0)))
            arch = [(math.cos(t) * 1.7, 3.6 + math.sin(t) * 0.8, 0.0) for t in [k * math.pi / 8 for k in range(9)]]
            b.merge(N.limb(arch, [0.32] * 9, "arcane_stone", 6))
            swirl = Mesh()
            swirl.merge(cylinder(1.45, 1.45, 0.05, "spawn_swirl", 16, "z", (0.0, 0.0, 0.0)))
            m.add("swirl", swirl, (0.0, 1.9, 0.0), parent="body")
            H.joint(m, "swirl", "z", 0.0, TAU, spin=TAU / 8)
            b.merge(cylinder(0.12, 0.12, 0.2, "rune_glow", 8, "y", (1.7, 3.7, 0.32)))
            b.merge(cylinder(0.12, 0.12, 0.2, "rune_glow", 8, "y", (-1.7, 3.7, 0.32)))
            m.meta.update(spawn=True, glows=True)
            clip = "run"
        elif variant == "barricade":
            for k in range(3):
                x = -1.2 + k * 1.2
                b.merge(N.limb([(x - 0.5, 0.0, -0.4), (x + 0.5, 1.2, 0.4)], [0.08, 0.06], "oak", 5))
                b.merge(N.limb([(x + 0.5, 0.0, -0.4), (x - 0.5, 1.2, 0.4)], [0.08, 0.06], "oak", 5))
            b.merge(N.limb([(-1.8, 0.6, 0.0), (1.8, 0.6, 0.0)], [0.09, 0.09], "dark_wood", 5))
            m.meta["blocks"] = True
        elif variant == "spike_trap":
            b.merge(box(3.0, 0.5, 3.0, {"default": "concrete", "top": "tread_plate"}, center=(0.0, 0.25, 0.0)))
            sp = Mesh()
            for i in range(5):
                for j in range(5):
                    sp.merge(S.lathe([(0.15, 0.0), (0.0, 0.5)], 4, "steel"),
                             translate(-1.1 + i * 0.55, 0.0, -1.1 + j * 0.55))
            m.add("spikes", sp, (0.0, 0.0, 0.0), parent="body")
            H.joint(m, "spikes", "y", 0.0, 0.45, kind="slide")
            m.meta.update(trap=True, damage=20)
            clip = "run"
        elif variant == "gold_mine":
            b.merge(S.lathe([(1.8, 0.0), (1.2, 1.2), (0.0, 1.5)], 8, "rock"))
            b.merge(box(1.2, 1.4, 0.6, "dark_wood", center=(0.0, 0.7, 1.45)))
            b.merge(box(0.8, 1.0, 0.1, "paint_black", center=(0.0, 0.55, 1.76)))
            b.merge(box(0.8, 0.5, 1.2, "iron", center=(1.6, 0.45, 1.6)))
            b.merge(box(0.7, 0.2, 1.0, "gold_pile", center=(1.6, 0.75, 1.6)))
            for z in (1.2, 2.0):
                b.merge(cylinder(0.18, 0.18, 0.95, "gunmetal", 8, "x", (1.6, 0.18, z)))
            m.meta.update(income=10, interval=8.0)
        elif variant == "range_ring":
            k = 4                                       # a 4 x 4 grid of quads, one tile across the whole ring
            for i in range(k):
                for j in range(k):
                    u0, u1, v0, v1 = i / k, (i + 1) / k, j / k, (j + 1) / k
                    b.poly([(u0 - 0.5, 0.08, v0 - 0.5), (u1 - 0.5, 0.08, v0 - 0.5),
                            (u1 - 0.5, 0.08, v1 - 0.5), (u0 - 0.5, 0.08, v1 - 0.5)], "range_ring",
                           outward=(0.0, -1.0, 0.0), uvs=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
            m.meta["scale_to"] = "range"
        elif variant == "banner":
            b.merge(cylinder(0.05, 0.05, 3.0, "dark_wood", 6, "y", (0.0, 1.5, 0.0)))
            b.merge(box(0.8, 1.3, 0.04, rng.pick(["banner_blue", "banner_red"]), center=(0.45, 2.3, 0.0)))
        elif variant == "crates":
            for k in range(rng.randrange(2, 5)):
                s = rng.uniform(0.6, 0.9)
                b.merge(box(s, s, s, "planks", center=(rng.uniform(-0.6, 0.6), s / 2 + (k // 3) * 0.7,
                                                       rng.uniform(-0.6, 0.6))).transformed(rot_y(rng.uniform(-0.3, 0.3))))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    m.meta["clip"] = clip
    return m


def prop_clips(variant, seed=0):
    build = lambda: prop(variant, seed)  # noqa: E731
    return asm.joint_clips(build, 8, 8, "run") if build().meta.get("clip") else H.idle(build)


# --------------------------------------------------------------------------- projectiles

PROJECTILES = ["arrow", "cannonball", "magic_orb", "frost_shard", "lightning", "mortar_shell", "laser", "missile"]


def projectile(variant="arrow", seed=0):
    """A shot flying along +z, its middle at the origin (the laser and the
    lightning are 1 m long, to stretch to the target)."""
    rng = _rng("projectile", variant, seed)
    m = _model(f"td_shot_{variant}_{seed}", "projectile")
    b = Mesh()
    with uv_density(4.0):
        if variant == "arrow":
            b.merge(cylinder(0.02, 0.02, 0.9, "oak", 4, "z", (0.0, 0.0, 0.0)))
            b.merge(S.lathe([(0.05, 0.0), (0.0, 0.14)], 4, "iron").transformed(rot_x(math.pi / 2)), translate(0.0, 0.0, 0.45))
            for a in (0.0, math.pi / 2):
                vane = Mesh()
                fin(vane, [(0.0, 0.0, -0.45), (0.0, 0.0, -0.28), (0.0, 0.09, -0.47)], "white_paint")
                fin(vane, [(0.0, 0.0, -0.45), (0.0, 0.0, -0.28), (0.0, -0.09, -0.47)], "white_paint")
                b.merge(vane.transformed(rot_z(a)))
        elif variant == "cannonball":
            b.merge(sphere(0.18, "iron", 4, 8))
        elif variant == "magic_orb":
            b.merge(sphere(0.18, "magic_purple", 3, 8))
            b.merge(S.lathe([(0.12, 0.0), (0.0, 0.6)], 6, "magic_blue").transformed(rot_x(-math.pi / 2)))
        elif variant == "frost_shard":
            b.merge(S.lathe([(0.0, -0.25), (0.08, 0.0), (0.0, 0.35)], 5, "ice").transformed(rot_x(math.pi / 2)))
        elif variant == "lightning":
            pts = [(0.0, 0.0, -0.5)]
            for k in range(1, 6):
                pts.append((rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), -0.5 + k * 0.2))
            b.merge(N.limb(pts, [0.03] * len(pts), "tesla_arc", 3))
        elif variant == "mortar_shell":
            b.merge(S.lathe([(0.0, -0.25), (0.14, -0.2), (0.14, 0.05), (0.0, 0.3)], 8, "gunmetal").transformed(rot_x(math.pi / 2)))
        elif variant == "laser":
            b.merge(cylinder(0.05, 0.05, 1.0, "laser_cyan", 6, "z", (0.0, 0.0, 0.0)))
        elif variant == "missile":
            body = S.lathe([(0.0, -0.4), (0.07, -0.38), (0.07, 0.25), (0.0, 0.42)], 8, "missile_body",
                           seg_mats=["gunmetal", "missile_body", "paint_red"])
            b.merge(body.transformed(rot_x(math.pi / 2)))
            for a in range(4):
                vane = Mesh()
                fin(vane, [(0.0, 0.07, -0.38), (0.0, 0.07, -0.2), (0.0, 0.18, -0.4)], "gunmetal")
                b.merge(vane.transformed(rot_z(a * math.pi / 2)))
            b.merge(cylinder(0.05, 0.01, 0.25, "engine_glow", 6, "z", (0.0, 0.0, -0.52)))
        else:
            raise ValueError(variant)
    m.add("body", b)
    m.meta.update(projectile=variant, speed={"laser": 0.0, "lightning": 0.0, "mortar_shell": 14.0}.get(variant, 24.0),
                  arc=variant in ("mortar_shell", "cannonball"))
    meta_size(m)
    return m


# --------------------------------------------------------------------------- maps

def _path_cells(n, rng):
    """A winding path across an n x n grid from the west edge to the east:
    runs north or south in every third column, joined by runs east."""
    r = rng.randrange(1, n - 1)
    cells = [(0, r)]
    c = 0
    while c < n - 1:
        step = min(3, n - 1 - c)
        for _ in range(step):
            c += 1
            cells.append((c, r))
        if c >= n - 1:
            break
        target = rng.randrange(1, n - 1)
        while abs(target - r) < 2 and n > 4:
            target = rng.randrange(1, n - 1)
        d = 1 if target > r else -1
        while r != target:
            r += d
            cells.append((c, r))
    return cells


def _waves(rng, n=12):
    """A list of waves: what comes, how many, how far apart and how much
    tougher than the last."""
    pool = [["slime"], ["slime", "runner"], ["runner", "bat"], ["beetle", "slime"], ["swarmer"],
            ["brute", "runner"], ["bat", "raptor"], ["beetle", "brute"], ["raptor", "swarmer", "bat"]]
    out = []
    for k in range(n):
        if (k + 1) % 6 == 0:
            out.append({"wave": k + 1, "creeps": {"boss": 1, "slime": 6}, "interval": 1.2, "hp_scale": round(1 + 0.15 * k, 2)})
            continue
        kinds = pool[k] if k < len(pool) else rng.pick(pool)
        count = 8 + k * 2 + (12 if "swarmer" in kinds else 0)
        out.append({"wave": k + 1, "creeps": {c: max(1, count // len(kinds)) for c in kinds},
                    "interval": round(max(0.35, 1.1 - 0.05 * k), 2), "hp_scale": round(1 + 0.15 * k, 2)})
    return out


GROUND = ["pad", "open", "rocks", "trees", "water"]              # what a cell off the path can be


def _check_path(path, n):
    cells = [(int(c), int(r)) for c, r in path]
    if len(cells) < 3:
        raise ValueError("a path needs at least 3 cells")
    if len(set(cells)) != len(cells):
        raise ValueError("a path can't cross itself")
    if any(not (0 <= c < n and 0 <= r < n) for c, r in cells):
        raise ValueError(f"a path's cells go from 0 to {n - 1}")
    if any(abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1 for a, b in zip(cells, cells[1:])):
        raise ValueError("each cell of a path should touch the next, side to side")
    return cells


def plan(variant="meadow", seed=0, size=36.0, waves=12, path=None, ground=None):
    """What a map is made of, without building it: a dict of n (cells a side), cells (the path's, from
    the portal to the core), kinds (every cell's kind, row by row from the north: "path" or one of
    GROUND), tiles (what map_ lays) and the map's meta. path: your own cells [(column, row), ...], each
    beside the last, in place of a generated path; ground: {(column, row): kind} for cells off it."""
    rng = _rng("map", variant, seed)
    n = max(5, int(round(size / CELL)))
    half = n * CELL / 2
    drawn = path is not None
    cells = _check_path(path, n) if drawn else _path_cells(n, rng)
    on = set(cells)
    ground = {(int(c), int(r)): v for (c, r), v in (ground or {}).items()}
    for v in ground.values():
        if v not in GROUND:
            raise ValueError(f"a cell's ground should be one of {GROUND}, not {v!r}")
    kinds = [["open"] * n for _ in range(n)]
    tiles, pads = [], []

    def centre(c, r):
        return (-half + (c + 0.5) * CELL, -half + (r + 0.5) * CELL)

    def links(i):
        c, r = cells[i]
        out = set()
        for j in (i - 1, i + 1):
            if 0 <= j < len(cells):
                c2, r2 = cells[j]
                out.add({(0, -1): "n", (0, 1): "s", (1, 0): "e", (-1, 0): "w"}[(c2 - c, r2 - r)])
        return out
    turn_of = {"n": 0.0, "e": -math.pi / 2, "s": math.pi, "w": math.pi / 2}
    for i, (c, r) in enumerate(cells):
        ls = links(i)
        kinds[r][c] = "path"
        if i == 0:
            v, turn = "spawn", turn_of[next(iter(ls))]
        elif i == len(cells) - 1:
            v, turn = "goal", turn_of[{"n": "s", "s": "n", "e": "w", "w": "e"}[next(iter(ls))]]
        elif ls in ({"n", "s"}, {"e", "w"}):
            v, turn = "straight", (0.0 if ls == {"n", "s"} else math.pi / 2)
        else:
            v = "corner"                                            # the tile turns north to east
            turn = {frozenset("ne"): 0.0, frozenset("es"): -math.pi / 2, frozenset("sw"): math.pi,
                    frozenset("wn"): math.pi / 2}[frozenset(ls)]
        tiles.append((c, r, v, (c + r) % 3, turn))
    for r in range(n):
        for c in range(n):
            if (c, r) in on:
                continue
            cr = _rng("cell", variant, seed, c, r) if drawn else rng     # a drawn path leaves the rest as it was
            near = any((c + dc, r + dr) in on for dc in (-1, 0, 1) for dr in (-1, 0, 1))
            roll = cr.random()
            if near and roll < 0.55:
                v = "pad"
            elif not near and roll < 0.3:
                v = cr.pick(["rocks", "trees", "trees"] + (["water"] if variant != "volcano" else []))
            else:
                v = "open"
            turn = cr.randrange(4) * math.pi / 2 if v != "pad" else 0.0
            v = ground.get((c, r), v)
            if v == "pad":
                turn = 0.0
                pads.append(centre(c, r))
            kinds[r][c] = v
            tiles.append((c, r, v, (c * 7 + r) % 4, turn))
    way = [centre(*cells[0])]
    for i in range(1, len(cells) - 1):
        (c0, r0), (c1, r1), (c2, r2) = cells[i - 1], cells[i], cells[i + 1]
        if (c1 - c0, r1 - r0) != (c2 - c1, r2 - r1):
            way.append(centre(c1, r1))
    way.append(centre(*cells[-1]))
    (sx, sz), (gx, gz) = way[0], way[-1]
    grid = [[{"path": "path", "pad": "pad", "open": "open"}.get(k, "blocked") for k in row] for row in kinds]
    meta = dict(footprint=[n * CELL, n * CELL], cell=CELL, theme=variant,
                path=[[round(a, 2), round(b, 2)] for a, b in way], pads=[[round(a, 2), round(b, 2)] for a, b in pads],
                spawn=[round(sx, 2), round(sz, 2)], goal=[round(gx, 2), round(gz, 2)], waves=_waves(rng, int(waves)),
                grid=grid, lives=20, gold=200 + 20 * len(pads) // 4)
    return {"n": n, "cells": cells, "kinds": kinds, "tiles": tiles, "meta": meta}


MAPS = THEMES


def map_(variant="meadow", seed=0, size=36.0, waves=12, path=None, ground=None):
    """A whole level of 4 m cells, size metres a side: a path from a portal on
    the west edge to the core on the east, build pads beside it and scenery.
    meta["path"] holds the waypoints (x, z) at each turn, meta["pads"] the
    pads' centres, meta["waves"] the waves and meta["grid"] the cells
    ("path", "pad", "open" or "blocked") row by row from the north. path and
    ground lay it out by hand (see plan)."""
    p = plan(variant, seed, size, waves, path, ground)
    sc = asm.scene(f"td_map_{variant}_{seed}", LAYOUT)
    half = p["n"] * CELL / 2
    for c, r, v, s, turn in p["tiles"]:
        asm.place(sc, registry.build("towerdefence/tile", v, seed=s, theme=variant),
                  (-half + (c + 0.5) * CELL, 0.0, -half + (r + 0.5) * CELL), turn, name=f"cell_{c}_{r}")
    way = p["meta"]["path"]
    (sx, sz), (gx, gz) = way[0], way[-1]
    dx, dz = p["cells"][1][0] - p["cells"][0][0], p["cells"][1][1] - p["cells"][0][1]
    asm.place(sc, registry.build("towerdefence/prop", "spawn_portal", seed), (sx - 1.2 * dx, 0.05, sz - 1.2 * dz),
              math.atan2(dx, dz), name="portal")
    asm.place(sc, registry.build("towerdefence/prop", "crystal_core", seed), (gx, 0.3, gz), 0.0, name="core")
    sc.meta.update(p["meta"])
    return sc


register("towerdefence", "tower", tower, TOWERS, ("towerdefence", "tower", "building"), LAYOUT, clips=tower_clips,
         params={"level": Param(1, 1, 3, "the tower's level, 1 to 3")},
         doc="arrow, cannon, mage, frost, tesla, mortar, laser and missile towers at three levels")
register("towerdefence", "creep", creep, CREEPS, ("towerdefence", "creature", "enemy"), "folk", clips=creep_clips,
         doc="a slime, a runner, a brute, a bat, an armoured beetle, a swarmer, a raptor and a boss")
register("towerdefence", "tile", tile, TILES, ("towerdefence", "tile"), LAYOUT,
         params={"theme": Param("meadow", doc="the ground's look", choices=THEMES)},
         doc="4 m path tiles (straight, corner, tee, cross, spawn, goal), a build pad and open or blocked ground")
register("towerdefence", "prop", prop, PROPS, ("towerdefence", "prop"), LAYOUT, clips=prop_clips,
         doc="the crystal core, a spawn portal, barricades, a spike trap, a gold mine, a range ring, a banner and crates")
register("towerdefence", "projectile", projectile, PROJECTILES, ("towerdefence", "projectile", "effect"), LAYOUT,
         doc="an arrow, a cannonball, a magic orb, a frost shard, lightning, a mortar shell, a laser and a missile")
register("towerdefence", "map", map_, MAPS, ("towerdefence", "level", "scatter"), LAYOUT,
         doc="a whole level on meadow, desert, frost or volcanic ground",
         params={"size": Param(36.0, 20.0, 96.0, "side of the square in metres (4 m cells)"),
                 "waves": Param(12, 1, 60, "how many waves to list")})
