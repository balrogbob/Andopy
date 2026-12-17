"""Work: the world things of the activity packs, in the "folk" atlas (they
share it with characters, items and creatures), each tied to its entry in
procibattle.work:

  work/rock     every rock source: boulder, clay bank, coal seam, copper, tin,
                iron, silver and gold veins and a gem geode; `stage` whole,
                cracked or rubble (broken, waiting to come back)
  work/herb     the herb patches (redleaf, bluecap, bitterroot, moonpetal,
                emberbloom); `picked` leaves the cut stems
  work/crop     wheat, carrot, potato, flax and gourd at every growth stage
                (seed, sprout, young, grown, ripe, wilted)
  work/field    a plot of tilled soil `cells` x `rows` metres, `wet` or dry,
                optionally `edged` with planks
  work/animal   the farm animals (dappled cow, woolback sheep, speckled hen,
                tusked hog, shaggy goat): clips idle, walk, run, eat, hit and
                die; `young` for calves, lambs and chicks, `shorn` sheep
  work/station  the 17 stations (smelter, forge, anvil, grindstone, workbench,
                mill, oven, loom, spinning wheel, churn, cheese press, tanning
                rack, apothecary's bench, alembic, drying rack, healer's table,
                healer's cot): clips idle and work (wheels turn, bellows
                pump, dashers churn); `lit` fires in the ones that burn fuel

Every model's meta names its work entry ("source", "crop", "animal" or
"station", with the numbers from procibattle.work), its activity (clip and
sounds, work.activity) and meta["spots"]["work"]: places to stand and work it,
as [x, y, z, yaw] with yaw the heading to face (0 faces +Z, pi/2 faces +X).
Stations also have sockets "in" and "out" (on their left and right sides, for
belts and hoppers) and a box collider.
"""

import math

from .. import assembly as asm
from .. import beast
from .. import work as W
from ..mesh import Mesh, box, cylinder, sphere
from ..registry import Param, register
from .items import _leafy, hoop, rod, rng_for

LAYOUT = "folk"
TAU = 2 * math.pi


def _model(name, kind, **meta):
    from ..mesh import Model
    return Model(name, {"atlas": LAYOUT, "kind": kind, **meta})


def _spots(r, n=4, phase=0.0, y=0.0):
    """n places round a thing at radius r, each facing it."""
    out = []
    for k in range(n):
        a = phase + k * TAU / n
        x, z = math.sin(a) * r, math.cos(a) * r
        out.append([round(x, 3), y, round(z, 3), round(math.atan2(-x, -z), 4)])
    return out


def _collider(m, lo, hi, part="body"):
    m.meta["colliders"] = [{"type": "box", "part": part, "center": [round((a + b) / 2, 4) for a, b in zip(lo, hi)],
                            "size": [round(max(b - a, 0.01), 4) for a, b in zip(lo, hi)]}]


def _finish(m):
    (x0, y0, z0), (x1, y1, z1) = m.world_mesh().bounds()
    m.meta["height"] = round(y1, 3)
    m.meta["footprint"] = [round(x1 - x0, 3), round(z1 - z0, 3)]
    if "colliders" not in m.meta:
        _collider(m, (x0, 0.0, z0), (x1, y1, z1))
    return m


def _lump(b, rng, r, mat, centre, squash=0.8):
    """A faceted lump: a low sphere with a random stretch and a few bumps."""
    cx, cy, cz = centre
    b.merge(sphere(r, mat, 3, 7, center=centre, stretch=(rng.uniform(0.85, 1.15), squash, rng.uniform(0.85, 1.15))))
    for _ in range(3):
        a = rng.uniform(0, TAU)
        k = rng.uniform(0.35, 0.55)
        b.merge(sphere(r * k, mat, 2, 6, center=(cx + math.cos(a) * r * 0.65, cy + r * squash * rng.uniform(0.0, 0.4),
                                                 cz + math.sin(a) * r * 0.65), stretch=(1.0, 0.8, 1.0)))


def _on_surface(rng, r, squash, centre, up=0.15):
    """A point on a lump's surface (the upper part) and its outward direction."""
    a = rng.uniform(0, TAU)
    e = rng.uniform(up, 1.1)
    d = (math.cos(a) * math.cos(e), math.sin(e) * squash, math.sin(a) * math.cos(e))
    return tuple(c + v * r * 0.92 for c, v in zip(centre, d)), d


# =========================================================================== rocks

ROCKS = [n for n, s in W.SOURCES.items() if s["kind"] == "rock"]
ROCK_STAGES = ("whole", "cracked", "rubble")
# source: (rock material, what shows in it, its material, base radius)
ROCK_LOOK = {
    "boulder": ("rock", None, None, 0.55),
    "clay_bank": ("clay", "dirt", "dirt", 0.6),
    "coal_seam": ("rock", "lumps", "coal", 0.6),
    "copper_vein": ("rock", "flecks", "copper", 0.6),
    "tin_vein": ("rock", "flecks", "steel", 0.6),
    "iron_vein": ("rock", "flecks", "rust", 0.65),
    "silver_vein": ("rock", "flecks", "silver", 0.65),
    "gold_vein": ("rock", "flecks", "gold", 0.7),
    "gem_geode": ("rock", "crystals", "gem_purple", 0.7),
}
GEM_MATS = ["gem_purple", "gem_blue", "gem_green", "gem_red", "crystal"]


def _show(b, rng, kind, mat, r, squash, centre, n):
    if kind == "flecks":
        for _ in range(n):
            p, d = _on_surface(rng, r, squash, centre)
            b.merge(sphere(r * rng.uniform(0.07, 0.12), mat, 2, 4, center=p, stretch=(1.0, 0.7, 1.0)))
    elif kind == "lumps":
        for _ in range(n):
            p, d = _on_surface(rng, r, squash, centre)
            b.merge(box(r * 0.22, r * 0.16, r * 0.2, mat, center=p))
    elif kind == "crystals":
        for _ in range(n):
            p, d = _on_surface(rng, r, squash, centre, 0.4)
            h = r * rng.uniform(0.3, 0.55)
            tip = tuple(a + v * h for a, v in zip(p, d))
            b.merge(beast.cone(p, tip, r * 0.09, mat, 5))
    elif kind == "dirt":  # a grassy-dirt cap on the clay
        b.merge(sphere(r * 0.75, mat, 2, 7, center=(centre[0], centre[1] + r * squash * 0.55, centre[2]),
                       stretch=(1.05, 0.35, 1.05)))
        b.merge(sphere(r * 0.45, "leaves", 2, 6, center=(centre[0] + r * 0.2, centre[1] + r * squash * 0.75,
                                                          centre[2] - r * 0.1), stretch=(1.0, 0.3, 1.0)))


def rock(variant="iron_vein", seed=0, stage="whole", size=1.0):
    """A rock to mine: its ore shows on it; cracked after a few strokes, rubble once broken."""
    rng = rng_for("work-rock", variant, seed)
    mat, kind, show, r = ROCK_LOOK[variant]
    r *= size * rng.uniform(0.9, 1.1)
    squash = 0.55 if variant == "clay_bank" else 0.75
    if variant == "gem_geode":
        show = rng.pick(GEM_MATS)
    b = Mesh()
    if stage == "rubble":
        for k in range(5):
            a = k * TAU / 5 + rng.uniform(-0.3, 0.3)
            rr = r * rng.uniform(0.16, 0.24)
            c = (math.cos(a) * r * 0.35, rr * 0.5, math.sin(a) * r * 0.35)
            b.merge(sphere(rr, mat, 2, 5, center=c, stretch=(1.0, 0.7, 1.1)))
        b.merge(sphere(r * 0.25, mat, 2, 6, center=(0.0, r * 0.12, 0.0), stretch=(1.2, 0.6, 1.0)))
        top = r * 0.3
    else:
        cracked = stage == "cracked"
        k = 0.8 if cracked else 1.0
        centre = (0.0, r * squash * 0.55 * k, 0.0)
        _lump(b, rng, r * k, mat, centre, squash)
        if variant == "boulder" and rng.random() < 0.6:  # moss on its top
            b.merge(sphere(r * 0.6, "moss", 2, 7, center=(0.0, centre[1] + r * squash * 0.7 * k, 0.0),
                           stretch=(1.0, 0.25, 0.9)))
        if kind:
            _show(b, rng, kind, show, r * k, squash, centre, 3 if cracked else 6)
        if cracked:  # chips knocked off lie round its foot
            for _ in range(3):
                a = rng.uniform(0, TAU)
                rr = r * rng.uniform(0.1, 0.16)
                b.merge(sphere(rr, mat, 2, 5, center=(math.cos(a) * r * 1.05, rr * 0.5, math.sin(a) * r * 1.05)))
        top = centre[1] + r * squash * k
    s = W.SOURCES[variant]
    m = _model(f"{variant}_{stage}_{seed}", "work", source=variant, stage=stage, stages=list(ROCK_STAGES),
               work=dict(s), activity=W.activity(variant), mineable=stage != "rubble")
    m.add("body", b)
    m.meta["spots"] = {"work": _spots(r + 0.55, 4, rng.uniform(0, TAU))}
    if stage == "rubble":
        m.meta["colliders"] = []
    else:
        _collider(m, (-r * 0.9, 0.0, -r * 0.9), (r * 0.9, top, r * 0.9))
    return _finish(m)


# =========================================================================== herbs

HERBS = [n for n, s in W.SOURCES.items() if s["kind"] == "herb"]
HERB_LOOK = {  # patch: (flower material, leaf material, flower shape)
    "redleaf_patch": ("cloth_red", "leaves", "leaf"),
    "bluecap_patch": ("cloth_blue", "leaves", "cap"),
    "bitterroot_patch": ("suede", "leaves", "root"),
    "moonpetal_patch": ("magic_blue", "leaves", "star"),
    "emberbloom_patch": ("fire", "leather_dark", "star"),
}


def herb(variant="redleaf_patch", seed=0, picked=False):
    """A patch of a herb to gather; picked leaves short cut stems."""
    rng = rng_for("work-herb", variant, seed)
    flower, leaf, shape = HERB_LOOK[variant]
    b = Mesh()
    b.merge(sphere(0.26, "dirt", 1, 8, center=(0.0, 0.0, 0.0), stretch=(1.0, 0.12, 1.0), hemisphere=True))
    n = 8
    for k in range(n):
        a = k * 2.4 + rng.uniform(-0.3, 0.3)
        d = 0.03 + 0.15 * math.sqrt((k + 0.5) / n)
        x, z = math.cos(a) * d, math.sin(a) * d
        if picked:
            b.merge(rod(0.006, 0.004, 0.0, 0.05, leaf, 4, x, z))
            continue
        sprig = Mesh()
        h = rng.uniform(0.24, 0.34)
        _leafy(sprig, rng, leaf, leaf if shape != "leaf" else flower, 6, h, 0.08)
        if shape == "cap":
            sprig.merge(sphere(0.035, flower, 2, 6, center=(0.0, h + 0.01, 0.0), stretch=(1.0, 0.6, 1.0)))
        elif shape == "star":
            for j in range(5):
                pa = j * TAU / 5
                sprig.merge(sphere(0.02, flower, 2, 4, center=(math.cos(pa) * 0.025, h, math.sin(pa) * 0.025),
                                   stretch=(1.4, 0.4, 0.6)))
        elif shape == "root":  # the root shows at the soil
            sprig.merge(cylinder(0.025, 0.012, 0.06, flower, 5, center=(0.0, 0.0, 0.0)))
        b.merge(sprig.transformed(_at(x, 0.0, z, rng.uniform(0, TAU))))
    s = W.SOURCES[variant]
    m = _model(f"{variant}_{seed}", "work", source=variant, picked=picked, work=dict(s), activity=W.activity(variant))
    m.add("body", b)
    m.meta["spots"] = {"work": _spots(0.6, 2, rng.uniform(0, TAU))}
    m.meta["colliders"] = []
    return _finish(m)


def _at(x, y, z, yaw=0.0):
    from ..mesh import compose, rot_y, translate
    return compose(translate(x, y, z), rot_y(yaw))


# =========================================================================== crops

CROPS = list(W.CROPS)
CROP_STAGES = list(W.CROP_STAGES)
GROWTH = {"seed": 0.0, "sprout": 0.25, "young": 0.55, "grown": 0.85, "ripe": 1.0, "wilted": 0.8}


def _blade(h, w, mat, lean=0.0, yaw=0.0):
    """A leaf blade: a flat tapering sliver up to h, leaning out."""
    b = Mesh()
    pts = [(-w, 0.0, 0.0), (w, 0.0, 0.0), (w * 0.5, h * 0.6, lean * 0.5), (0.0, h, lean)]
    b.poly([pts[0], pts[1], pts[2], pts[3]], mat)
    b.poly([pts[3], pts[2], pts[1], pts[0]], mat)
    from ..mesh import rot_y
    return b.transformed(rot_y(yaw))


def crop(variant="wheat", seed=0, stage="ripe"):
    """One plant of a crop at a growth stage (on a 1 m plot cell)."""
    rng = rng_for("work-crop", variant, seed)
    g = GROWTH[stage]
    wilt = stage == "wilted"
    green = "suede" if wilt else "leaves"
    b = Mesh()
    b.merge(sphere(0.14, "dirt", 1, 7, center=(0.0, 0.0, 0.0), stretch=(1.0, 0.35, 1.0), hemisphere=True))
    if stage == "seed":
        for k in range(3):
            b.merge(sphere(0.012, "wheat", 1, 4, center=(0.03 * (k - 1), 0.045, 0.02 * (k % 2))))
    elif variant in ("wheat", "flax"):
        n = 9
        ripe = stage == "ripe"
        for k in range(n):
            a = k * 2.4
            d = 0.03 + 0.08 * math.sqrt((k + 0.5) / n)
            x, z = math.cos(a) * d, math.sin(a) * d
            h = (0.9 if variant == "wheat" else 0.8) * g * rng.uniform(0.85, 1.1)
            stalk = "wheat" if (ripe and variant == "wheat") else green
            lean = 0.12 if wilt else 0.03
            b.merge(_blade(h, 0.006, stalk, lean, a).transformed(_at(x, 0.0, z)))
            if stage in ("grown", "ripe", "wilted"):
                top = (x + math.cos(a) * lean, h, z + math.sin(a) * lean)
                if variant == "wheat":
                    b.merge(sphere(0.018, "wheat" if not wilt else "suede", 2, 5,
                                   center=(top[0], top[1] - 0.04, top[2]), stretch=(0.8, 2.6, 0.8)))
                else:
                    b.merge(sphere(0.02, "cloth_blue" if ripe else green, 2, 5, center=top, stretch=(1.2, 0.5, 1.2)))
    elif variant in ("carrot", "potato"):
        n = 6 if variant == "carrot" else 8
        for k in range(n):
            a = k * TAU / n + rng.uniform(-0.2, 0.2)
            h = (0.35 if variant == "carrot" else 0.45) * g
            b.merge(_blade(h, 0.012 if variant == "carrot" else 0.03, green, 0.12 * g + (0.1 if wilt else 0.0), a))
        if variant == "potato" and stage == "ripe":
            for k in range(3):
                a = k * TAU / 3
                b.merge(sphere(0.02, "cloth_white", 2, 5, center=(math.cos(a) * 0.08, 0.42, math.sin(a) * 0.08)))
        if stage in ("grown", "ripe", "wilted"):  # the crop shows at the soil
            if variant == "carrot":
                b.merge(cylinder(0.035, 0.02, 0.05, "cloth_orange", 6, center=(0.0, 0.045, 0.0)))
            else:
                b.merge(sphere(0.045, "suede", 2, 5, center=(0.06, 0.035, 0.03), stretch=(1.2, 0.8, 1.0)))
    elif variant == "gourd":
        n = 6
        from .items import tube as _tube
        vine = [(0.0, 0.04, 0.0)]
        for k in range(n):  # a vine wandering over the ground, big leaves along it
            a = k * TAU / n + rng.uniform(-0.3, 0.3)
            d = 0.1 + 0.3 * g
            x, z = math.cos(a) * d, math.sin(a) * d
            vine.append((x * 0.6, 0.03, z * 0.6))
            leaf = sphere(0.1 * max(g, 0.3), green, 3, 7, stretch=(1.0, 0.15, 0.8))
            b.merge(leaf.transformed(_at(x, 0.04 + 0.03 * (k % 2), z, a), _rot_x(-0.25)))
        b.merge(_tube(vine, 0.008, green, 4))
        if stage in ("grown", "ripe", "wilted"):
            r = 0.09 if stage == "grown" else 0.15
            mat = "leaves" if stage == "grown" else ("cloth_orange" if not wilt else "suede")
            g_ = Mesh()
            for j in range(6):  # ribs
                a = j * TAU / 6
                g_.merge(sphere(r * 0.55, mat, 2, 5, center=(math.cos(a) * r * 0.45, r * 0.8, math.sin(a) * r * 0.45),
                                stretch=(0.8, 1.3, 0.8)))
            g_.merge(rod(0.012, 0.008, r * 1.5, r * 1.9, "leather_dark", 4))
            b.merge(g_.transformed(_at(0.05, 0.0, -0.05)))
    c = W.crop(variant)
    m = _model(f"{variant}_{stage}_{seed}", "work", crop=variant, stage=stage, stages=CROP_STAGES, work=c,
               ripe=stage == "ripe", activity=W.activity("harvest" if stage == "ripe" else "water"), tile=1.0)
    m.add("body", b)
    m.meta["spots"] = {"work": _spots(0.55, 2)}
    m.meta["colliders"] = []
    return _finish(m)


# =========================================================================== fields

def field(variant="plot", seed=0, cells=3, rows=3, wet=False, edged=True):
    """A plot of tilled soil: `rows` furrows of `cells` 1 m cells, wet (a sheen
    of water in the furrows) or dry, with a plank edge or none. meta["cells"]
    lists each cell's centre, where crops go."""
    rng = rng_for("work-field", variant, seed)
    w, d = float(cells), float(rows)
    b = Mesh()
    b.merge(box(w, 0.06, d, "dirt", center=(0.0, 0.03, 0.0)))
    centres = []
    for j in range(rows):
        z = -d / 2 + 0.5 + j
        b.merge(box(w - 0.1, 0.08, 0.5, "dirt", center=(0.0, 0.1, z), top=(1.0, 0.6)))
        if wet:
            b.merge(box(w - 0.15, 0.01, 0.12, "glass", center=(0.0, 0.065, z + 0.42 if j < rows - 1 else z - 0.4)))
        for i in range(cells):
            centres.append([round(-w / 2 + 0.5 + i, 3), 0.14, round(z, 3)])
    if edged:
        for sx, sz, cx, cz in ((w + 0.1, 0.06, 0.0, d / 2 + 0.03), (w + 0.1, 0.06, 0.0, -d / 2 - 0.03),
                               (0.06, d, w / 2 + 0.03, 0.0), (0.06, d, -w / 2 - 0.03, 0.0)):
            b.merge(box(sx, 0.18, sz, "wood_light", center=(cx, 0.09, cz)))
    for _ in range(int(w * d)):  # clods
        x, z = rng.uniform(-w / 2 + 0.1, w / 2 - 0.1), rng.uniform(-d / 2 + 0.1, d / 2 - 0.1)
        b.merge(sphere(0.03, "dirt", 1, 4, center=(x, 0.13, z)))
    m = _model(f"field_{cells}x{rows}_{seed}", "work", field=True, wet=wet, cells=centres, tile=1.0,
               activity=W.activity("till"))
    m.add("body", b)
    m.meta["spots"] = {"work": [[c[0], 0.0, c[2] + 0.55, math.pi] for c in centres]}
    m.meta["colliders"] = []
    m.meta["walkable"] = True
    return _finish(m)


# =========================================================================== animals

ANIMALS = list(W.ANIMALS)
ANIMAL_SPECS = {
    "dappled_cow": ("quad", dict(length=1.6, shoulder=1.25, chest=(0.3, 0.36), hips=(0.28, 0.33), tuck=0.08,
                                 neck=0.3, neck_r=0.14, neck_angle=0.2, head=0.4, head_r=0.12, snout=0.16,
                                 snout_r=0.1, leg_r=0.065, paw=0.1, stance="straight", ears="small", ear=0.1,
                                 tail="thin", tail_len=0.75, tail_r=0.025, tail_lift=-1.3, tail_curl=0.05,
                                 horns="straight", horn=0.1, fangs=False, hooves=True, coat="fur_white",
                                 belly="fur_white", skin="skin_pink", feet="horn", eyes="paint_black"),
                    ["fur_white", "fur_tawny"], ["fur_dark", "fur_black"]),
    "woolback_sheep": ("quad", dict(length=0.95, shoulder=0.72, chest=(0.2, 0.23), hips=(0.19, 0.22), tuck=0.0,
                                    neck=0.16, neck_r=0.08, neck_angle=0.35, head=0.22, head_r=0.075, snout=0.1,
                                    snout_r=0.05, leg_r=0.03, paw=0.045, stance="straight", ears="floppy", ear=0.07,
                                    tail="thin", tail_len=0.15, tail_r=0.035, tail_lift=-1.2, fangs=False,
                                    hooves=True, coat="fur_dark", belly="fur_dark", skin="paint_black", feet="horn",
                                    eyes="paint_black"),
                       ["fur_dark", "fur_white", "fur_black"], ["wool"]),
    "speckled_hen": ("biped", dict(length=0.2, hip=0.17, chest=(0.11, 0.12), hips=(0.1, 0.11), pitch=0.45,
                                   neck=0.08, neck_r=0.035, neck_angle=-0.2, head=0.06, head_r=0.028, snout=0.03,
                                   snout_r=0.01, leg_r=0.01, paw=0.03, arm=0.0, tail_len=0.12, tail_r=0.045,
                                   tail_lift=0.9, tail_curl=0.15, fangs=False, coat="fur_tawny",
                                   belly="fur_tawny", skin="paint_yellow", mouth="paint_yellow", feet="paint_yellow",
                                   eyes="paint_black"),
                     ["fur_tawny", "fur_white", "fur_dark", "fur_black"], ["fur_white", "fur_dark"]),
    "tusked_hog": ("quad", dict(length=1.05, shoulder=0.68, chest=(0.22, 0.26), hips=(0.21, 0.24), tuck=0.0,
                                neck=0.12, neck_r=0.15, neck_angle=0.1, head=0.24, head_r=0.11, snout=0.18,
                                snout_r=0.07, leg_r=0.045, paw=0.06, stance="straight", ears="floppy", ear=0.09,
                                tail="thin", tail_len=0.16, tail_r=0.015, tail_lift=0.6, tail_curl=-0.9, tusks=0.05,
                                fangs=False, hooves=True, coat="skin_pink", belly="skin_pink", skin="skin_pink",
                                feet="horn", eyes="paint_black"),
                   ["skin_pink", "skin_pink", "skin_pink", "fur_dark"], ["fur_dark", "fur_black"]),
    "shaggy_goat": ("quad", dict(length=0.9, shoulder=0.72, chest=(0.15, 0.19), hips=(0.14, 0.17), tuck=0.15,
                                 neck=0.22, neck_r=0.07, neck_angle=0.55, head=0.22, head_r=0.07, snout=0.11,
                                 snout_r=0.045, leg_r=0.03, paw=0.045, stance="straight", ears="pointy", ear=0.08,
                                 tail="thin", tail_len=0.12, tail_r=0.03, tail_lift=0.7, horns="back", horn=0.2,
                                 fangs=False, hooves=True, mane=True, coat="fur_grey", belly="fur_white",
                                 skin="paint_black", feet="horn", eyes="eye_yellow"),
                    ["fur_grey", "fur_white", "fur_dark", "fur_tawny"], ["fur_white", "fur_dark"]),
}
ANIMAL_CLIPS = beast.CLIPS + beast.GRAZE


def _spec(variant, rng, young):
    plan, kw, coats, marks = ANIMAL_SPECS[variant]
    cls = beast.Quad if plan == "quad" else beast.Biped
    spec = cls(**kw)
    spec.coat = rng.pick(coats)
    if variant != "woolback_sheep":
        spec.belly = spec.coat if variant != "shaggy_goat" else spec.belly
    k = rng.uniform(0.92, 1.08) * (0.55 if young else 1.0)
    spec = spec.scaled(k)
    if young:  # bigger heads and shorter legs on the little ones
        for name in ("head", "head_r", "snout_r", "ear"):
            setattr(spec, name, getattr(spec, name) * 1.3)
        if plan == "quad":
            spec.horn = spec.horn * 0.3
            spec.tusks = 0.0
    return plan, spec, marks


def animal(variant="dappled_cow", seed=0, young=False, shorn=False):
    """A farm animal (an invented breed) on a procibattle.beast rig. A young
    one is small with a big head; a shorn sheep has no fleece."""
    rng = rng_for("work-animal", variant, seed)
    plan, spec, marks = _spec(variant, rng, young)
    m = (beast.quadruped if plan == "quad" else beast.biped)(spec, f"{variant}_{seed}")
    body = m.parts["body"].mesh
    L = spec.length
    cx, cy = spec.chest
    hx, hy = spec.hips
    if variant == "dappled_cow":
        mark = rng.pick(marks)
        for _ in range(8):  # dapples over the back and flanks: flat patches on the hide
            z = rng.uniform(-0.38, 0.38) * L
            side = rng.pick([-1, 1])
            a = rng.uniform(-0.3, 1.3)
            rx, ry = (cx + hx) / 2, (cy + hy) / 2
            nx, ny = side * math.cos(a), math.sin(a)
            patch = sphere(rx * rng.uniform(0.3, 0.45), mark, 3, 8, stretch=(1.0, 0.18, 1.3))
            patch = patch.transformed(_at(nx * rx * 0.96, ny * ry * 0.96, z), _rot_z(math.atan2(-nx, ny)))
            body.merge(patch)
        if not young:  # the udder
            body.merge(sphere(hx * 0.45, "skin_pink", 2, 6, center=(0.0, -hy * 0.85, -L * 0.3),
                              stretch=(1.0, 0.7, 1.1)))
        m.meta["graze"] = 1.5
    elif variant == "woolback_sheep" and not shorn:
        for k in range(9):  # a fleece of puffs over the body
            z = (-0.42 + 0.84 * k / 8) * L
            r = (cx if z > 0 else hx) * 1.25
            body.merge(sphere(r, "wool", 4, 9, center=(0.0, cy * 0.15, z), stretch=(1.0, 1.0, 0.9)))
        m.parts["neck"].mesh.merge(sphere(spec.neck_r * 1.8, "wool", 3, 8, center=(0.0, 0.0, spec.neck * 0.3)))
        m.meta["graze"] = 1.2
    elif variant == "speckled_hen":
        mark = rng.pick(marks)
        for side in (-1, 1):  # folded wings
            body.merge(sphere(cx * 0.7, spec.coat, 2, 6, center=(side * cx * 0.8, cy * 0.15, L * 0.2),
                              stretch=(0.35, 0.75, 1.4)))
        for _ in range(8):
            body.merge(sphere(cx * 0.12, mark, 1, 4, center=(rng.uniform(-1, 1) * cx * 0.9, rng.uniform(0, 1) * cy,
                                                              rng.uniform(-0.2, 0.7) * L)))
        head = m.parts["head"].mesh
        r = spec.head_r
        head.merge(box(r * 0.4, r * 0.9, r * 1.6, "maw", center=(0.0, r * 1.2, spec.head * 0.15)))  # the comb
        head.merge(sphere(r * 0.35, "maw", 2, 4, center=(0.0, -r * 1.1, spec.head * 0.5), stretch=(0.6, 1.2, 0.8)))
        m.meta["graze"] = 1.4
    elif variant == "tusked_hog":
        m.meta["graze"] = 0.9
    elif variant == "shaggy_goat":
        jaw = m.parts["jaw"].mesh
        jaw.merge(beast.cone((0.0, -spec.head_r * 0.3, spec.head * 0.7), (0.0, -spec.head_r * 1.9, spec.head * 0.6),
                             spec.head_r * 0.35, rng.pick(marks), 5))  # the beard
        m.meta["graze"] = 1.0
    beast._finish(m)
    a = W.animal(variant)
    call = W.ANIMAL_CALLS[variant]
    name, pitch = (call, 1.0) if isinstance(call, str) else call
    pitch *= 1.35 if young else 1.0
    m.meta.update(kind="animal", animal=variant, work=a, young=young, shorn=shorn,
                  activity=W.activity(variant), voice={"call": (name, round(pitch, 2))},
                  gives=not young and not (variant == "woolback_sheep" and shorn))
    m.meta["spots"] = {"work": [[round(s * (cx * 1.2 + 0.45), 3), 0.0, round(-L * 0.15, 3), -s * math.pi / 2]
                                for s in (1, -1)]}
    return m


def animal_clips(variant, seed=0, **params):
    return beast.clips(animal(variant, seed, **params), ANIMAL_CLIPS)


# =========================================================================== stations

STATIONS = list(W.STATIONS)
FUELLED = {n for n, s in W.STATIONS.items() if s[2]}


def _legs(b, w, d, h, mat, r=0.035, inset=0.06):
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.merge(box(r * 2, h, r * 2, mat, center=(sx * (w / 2 - inset), h / 2, sz * (d / 2 - inset))))


def _table(b, w, d, h, top="oak", legs="dark_wood"):
    _legs(b, w, d, h - 0.05, legs)
    b.merge(box(w, 0.05, d, top, center=(0.0, h - 0.025, 0.0)))


def _fire(m, at, r, lit, parent="body"):
    """A bed of coals and, when lit, flames (a part, "fire", that flickers in the work clip)."""
    x, y, z = at
    m.parts[parent].mesh.merge(sphere(r, "coal", 1, 6, center=(x, y, z), stretch=(1.0, 0.3, 1.0), hemisphere=True))
    if lit:
        f = Mesh()
        for k in range(3):
            a = k * TAU / 3
            f.merge(beast.cone((math.cos(a) * r * 0.35, 0.0, math.sin(a) * r * 0.35),
                               (math.cos(a) * r * 0.15, r * 1.4, math.sin(a) * r * 0.15), r * 0.35, "fire", 5))
        m.add("fire", f, (x, y + r * 0.2, z), parent=parent)
        _joint(m, "fire", "y", -0.4, 0.4)


def _joint(m, part, axis, lo, hi, kind="rotate", spin=None):
    j = {"part": part, "axis": axis, "type": kind, "range": [lo, hi]}
    if spin:
        j["spin"] = spin
    m.meta.setdefault("joints", []).append(j)


def _wheel(r, thick, rim, spokes=6, hub="iron", axis="z"):
    b = hoop(r, thick, rim, axis=axis)
    for k in range(spokes):
        a = k * TAU / spokes
        if axis == "z":
            b.merge(box(0.02, r * 2, 0.02, rim).transformed(_rot_z(a)))
        else:
            b.merge(box(0.02, r * 2, 0.02, rim).transformed(_rot_x(a)))
    b.merge(cylinder(r * 0.12, r * 0.12, thick * 3, hub, 8, axis))
    return b


def _rot_z(a):
    from ..mesh import rot_z
    return rot_z(a)


def _rot_x(a):
    from ..mesh import rot_x
    return rot_x(a)


def _bottles(b, rng, n, x0, x1, y, z):
    mats = ["potion_red", "potion_blue", "potion_green", "potion_purple", "glass"]
    for k in range(n):
        x = x0 + (x1 - x0) * (k + 0.5) / n
        h = rng.uniform(0.08, 0.14)
        b.merge(cylinder(0.03, 0.03, h, rng.pick(mats), 6, center=(x, y + h / 2, z + rng.uniform(-0.04, 0.04))))
        b.merge(cylinder(0.01, 0.01, 0.03, "oak", 4, center=(x, y + h + 0.015, z)))


def _herb_bunches(b, rng, x0, x1, y, z, n=5):
    mats = ["leaves", "cloth_red", "cloth_blue", "suede", "linen"]
    for k in range(n):
        x = x0 + (x1 - x0) * (k + 0.5) / n
        b.merge(rod(0.004, 0.004, y - 0.06, y, "rope", 3, x, z))
        b.merge(cylinder(0.01, 0.045, 0.16, rng.pick(mats), 5, center=(x, y - 0.14, z)))


def _station_mesh(m, variant, rng, lit):
    """Builds the station into m; returns (width, depth, height)."""
    b = m.parts["body"].mesh
    if variant == "smelter":
        b.merge(cylinder(0.55, 0.42, 1.2, "rock", 10, center=(0.0, 0.6, 0.0)))
        b.merge(cylinder(0.3, 0.22, 0.8, "clay", 8, center=(0.0, 1.6, 0.0)))
        b.merge(box(0.4, 0.4, 0.12, "coal", center=(0.0, 0.3, 0.45)))  # the mouth
        _fire(m, (0.0, 0.12, 0.56), 0.15, lit)
        b.merge(cylinder(0.1, 0.08, 0.1, "clay", 8, center=(0.0, 0.62, 0.62)))  # a crucible on the lip
        return 1.1, 1.1, 2.0
    if variant == "forge":
        b.merge(box(1.3, 0.75, 0.9, "clay", center=(0.0, 0.375, 0.0)))
        b.merge(box(1.2, 0.06, 0.8, "rock", center=(0.0, 0.78, 0.0)))
        _fire(m, (0.0, 0.8, 0.05), 0.28, lit)
        b.merge(box(1.1, 0.1, 0.7, "rock", center=(0.0, 1.7, -0.05), top=(0.6, 0.6)))  # the hood
        b.merge(box(0.35, 1.0, 0.35, "rock", center=(0.0, 2.2, -0.1)))
        for sx in (-1, 1):
            b.merge(box(0.08, 0.9, 0.08, "rock", center=(sx * 0.5, 1.25, -0.3)))
        bel = Mesh()  # the bellows: a leather wedge hinged at its back
        bel.merge(box(0.3, 0.06, 0.5, "oak", center=(0.0, 0.0, -0.25)))
        bel.merge(box(0.26, 0.14, 0.44, "leather", center=(0.0, -0.08, -0.25), top=(1.0, 0.4)))
        m.add("bellows", bel, (0.85, 0.75, 0.25), (0.0, -math.pi / 2, 0.0))
        b.merge(box(0.3, 0.06, 0.5, "oak", center=(0.85, 0.6, 0.0)))
        b.merge(box(0.08, 0.6, 0.08, "dark_wood", center=(0.85, 0.3, 0.0)))
        _joint(m, "bellows", "x", 0.0, 0.35)
        return 1.6, 0.9, 2.7
    if variant == "anvil":
        b.merge(cylinder(0.24, 0.26, 0.5, "dark_wood", 10, center=(0.0, 0.25, 0.0)))
        b.merge(box(0.18, 0.12, 0.3, "iron", center=(0.0, 0.56, 0.0), top=(1.4, 1.0)))
        b.merge(box(0.22, 0.12, 0.5, "iron", center=(0.0, 0.68, 0.0)))
        b.merge(beast.cone((0.0, 0.68, 0.25), (0.0, 0.7, 0.45), 0.06, "iron", 5))  # the horn
        b.merge(box(0.03, 0.04, 0.22, "steel", center=(0.06, 0.76, 0.0)))
        return 0.6, 0.9, 0.8
    if variant == "grindstone":
        _legs(b, 0.5, 0.7, 0.55, "oak", 0.03)
        b.merge(box(0.55, 0.05, 0.08, "oak", center=(0.0, 0.55, 0.25)))
        b.merge(box(0.55, 0.05, 0.08, "oak", center=(0.0, 0.55, -0.25)))
        wheel = cylinder(0.32, 0.32, 0.1, "rock", 14, "x")
        wheel.merge(cylinder(0.03, 0.03, 0.6, "iron", 6, "x"))
        wheel.merge(box(0.03, 0.2, 0.03, "iron", center=(0.3, -0.1, 0.0)))  # the crank
        wheel.merge(box(0.1, 0.03, 0.03, "dark_wood", center=(0.34, -0.2, 0.0)))
        m.add("wheel", wheel, (0.0, 0.72, 0.0))
        _joint(m, "wheel", "x", 0.0, TAU, spin=TAU)
        b.merge(box(0.2, 0.12, 0.2, "wood_light", center=(0.0, 0.48, 0.0)))  # the water trough
        return 0.7, 0.8, 1.05
    if variant == "workbench":
        _table(b, 1.6, 0.7, 0.85)
        b.merge(box(1.5, 0.04, 0.6, "dark_wood", center=(0.0, 0.25, 0.0)))  # the shelf
        b.merge(box(0.12, 0.14, 0.18, "iron", center=(0.7, 0.92, 0.3)))  # the vice
        b.merge(box(0.7, 0.04, 0.22, "wood_light", center=(-0.2, 0.89, 0.05)))  # a plank
        b.merge(box(0.3, 0.01, 0.1, "steel", center=(0.3, 0.875, -0.15)))  # a saw blade
        b.merge(box(0.08, 0.03, 0.12, "oak", center=(0.48, 0.885, -0.15)))
        b.merge(box(0.04, 0.04, 0.2, "iron", center=(-0.6, 0.89, -0.2)))
        return 1.6, 0.7, 0.95
    if variant == "mill":
        b.merge(cylinder(0.42, 0.45, 0.55, "oak", 12, center=(0.0, 0.275, 0.0)))
        b.merge(cylinder(0.36, 0.36, 0.12, "rock", 12, center=(0.0, 0.6, 0.0)))
        top = cylinder(0.35, 0.35, 0.14, "rock", 12)
        top.merge(cylinder(0.05, 0.05, 0.03, "wheat", 6, center=(0.0, 0.08, 0.0)))
        top.merge(rod(0.025, 0.025, 0.0, 0.4, "dark_wood", 5, 0.26, 0.0))  # the handle
        m.add("stone", top, (0.0, 0.73, 0.0))
        _joint(m, "stone", "y", 0.0, TAU, spin=TAU)
        b.merge(cylinder(0.14, 0.1, 0.35, "sacks", 7, center=(0.62, 0.175, 0.15)))
        b.merge(cylinder(0.12, 0.08, 0.3, "linen", 7, center=(0.6, 0.15, -0.25)))
        return 1.3, 1.0, 1.2
    if variant == "oven":
        b.merge(box(1.2, 0.6, 1.1, "rock", center=(0.0, 0.3, 0.0)))
        b.merge(sphere(0.55, "clay", 4, 10, center=(0.0, 0.6, 0.0), stretch=(1.0, 0.95, 1.0), hemisphere=True))
        b.merge(box(0.34, 0.26, 0.2, "coal", center=(0.0, 0.73, 0.47)))  # the mouth
        _fire(m, (0.0, 0.62, 0.3), 0.13, lit)
        b.merge(cylinder(0.08, 0.07, 0.35, "clay", 7, center=(0.0, 1.25, -0.15)))
        b.merge(box(0.12, 0.04, 0.12, "bread", center=(0.4, 0.62, 0.45)))
        return 1.2, 1.1, 1.45
    if variant == "loom":
        for sx in (-1, 1):
            b.merge(box(0.07, 1.5, 0.07, "oak", center=(sx * 0.6, 0.75, -0.3)))
            b.merge(box(0.07, 0.9, 0.07, "oak", center=(sx * 0.6, 0.45, 0.35)))
            b.merge(box(0.07, 0.07, 0.7, "oak", center=(sx * 0.6, 0.85, 0.02)))
        b.merge(cylinder(0.05, 0.05, 1.25, "oak", 6, "x", (0.0, 1.45, -0.3)))
        b.merge(cylinder(0.07, 0.07, 1.2, "linen", 8, "x", (0.0, 0.85, 0.35)))  # the cloth beam
        b.merge(box(1.1, 0.6, 0.01, "linen", center=(0.0, 1.15, -0.05)))  # the warp
        beater = box(1.15, 0.08, 0.05, "dark_wood", center=(0.0, 0.0, 0.0))
        for sx in (-1, 1):
            beater.merge(box(0.04, 0.6, 0.04, "dark_wood", center=(sx * 0.55, 0.3, 0.0)))
        m.add("beater", beater, (0.0, 0.62, 0.15))
        _joint(m, "beater", "x", -0.15, 0.2)
        b.merge(box(1.2, 0.05, 0.25, "wood_light", center=(0.0, 0.45, 0.65)))  # the bench
        _legs(b, 1.2, 0.25, 0.45, "oak", 0.025, 0.04)
        return 1.3, 1.1, 1.55
    if variant == "spinning_wheel":
        b.merge(box(0.9, 0.08, 0.22, "oak", center=(0.0, 0.38, 0.0)))
        for x, z in ((-0.4, 0.1), (-0.4, -0.1), (0.4, 0.0)):
            b.merge(rod(0.02, 0.02, 0.0, 0.38, "oak", 5, x, z))
        for sz in (-1, 1):
            b.merge(box(0.04, 0.45, 0.04, "oak", center=(-0.2, 0.62, sz * 0.06)))
        m.add("wheel", _wheel(0.3, 0.025, "oak", 8, "dark_wood", "x"), (-0.2, 0.8, 0.0))
        _joint(m, "wheel", "x", 0.0, TAU, spin=TAU)
        b.merge(cylinder(0.04, 0.04, 0.12, "wool", 6, "x", (0.35, 0.62, 0.0)))  # the bobbin
        b.merge(box(0.04, 0.24, 0.04, "oak", center=(0.35, 0.5, 0.0)))
        b.merge(sphere(0.09, "wool", 2, 6, center=(0.3, 0.5, 0.25)))
        return 1.0, 0.7, 1.15
    if variant == "churn":
        b.merge(cylinder(0.22, 0.17, 0.75, "oak", 10, center=(0.0, 0.375, 0.0)))
        for y in (0.15, 0.6):
            b.merge(hoop(0.2 if y < 0.4 else 0.18, 0.012, "iron", y=y))
        b.merge(cylinder(0.18, 0.18, 0.03, "dark_wood", 10, center=(0.0, 0.76, 0.0)))
        dasher = rod(0.02, 0.02, -0.2, 0.55, "wood_light", 5)
        dasher.merge(box(0.12, 0.02, 0.12, "wood_light", center=(0.0, -0.2, 0.0)))
        m.add("dasher", dasher, (0.0, 0.8, 0.0))
        _joint(m, "dasher", "y", -0.12, 0.08, kind="slide")
        return 0.5, 0.5, 1.4
    if variant == "cheese_press":
        b.merge(box(0.8, 0.1, 0.5, "oak", center=(0.0, 0.5, 0.0)))
        _legs(b, 0.8, 0.5, 0.45, "dark_wood", 0.03)
        for sx in (-1, 1):
            b.merge(box(0.07, 0.8, 0.07, "oak", center=(sx * 0.32, 0.95, 0.0)))
        b.merge(box(0.75, 0.08, 0.1, "oak", center=(0.0, 1.38, 0.0)))
        b.merge(cylinder(0.16, 0.16, 0.12, "cheese", 10, center=(0.0, 0.61, 0.0)))
        b.merge(cylinder(0.18, 0.18, 0.04, "wood_light", 10, center=(0.0, 0.57, 0.0)))
        press = cylinder(0.17, 0.17, 0.05, "wood_light", 10)
        press.merge(rod(0.025, 0.025, 0.0, 0.7, "iron", 6))
        press.merge(box(0.4, 0.025, 0.025, "iron", center=(0.0, 0.66, 0.0)))
        m.add("press", press, (0.0, 0.7, 0.0))
        _joint(m, "press", "y", 0.0, 0.08, kind="slide")
        return 0.8, 0.5, 1.45
    if variant == "tanning_rack":
        for sx in (-1, 1):
            b.merge(box(0.08, 1.6, 0.08, "dark_wood", center=(sx * 0.6, 0.8, 0.0)))
        for y in (0.3, 1.5):
            b.merge(box(1.3, 0.07, 0.07, "dark_wood", center=(0.0, y, 0.0)))
        b.merge(box(0.95, 1.0, 0.02, "hide", center=(0.0, 0.9, 0.0)))
        for k in range(6):  # the lacing
            x = -0.5 + k * 0.2
            b.merge(box(0.01, 0.2, 0.01, "rope", center=(x, 1.43, 0.0)))
            b.merge(box(0.01, 0.2, 0.01, "rope", center=(x, 0.37, 0.0)))
        b.merge(cylinder(0.18, 0.15, 0.3, "oak", 8, center=(0.75, 0.15, 0.35)))  # a tub
        return 1.4, 0.6, 1.6
    if variant == "apothecary_bench":
        _table(b, 1.4, 0.65, 0.9)
        b.merge(box(1.4, 0.7, 0.05, "dark_wood", center=(0.0, 1.25, -0.3)))  # the back board
        b.merge(box(1.35, 0.03, 0.18, "oak", center=(0.0, 1.3, -0.2)))  # its shelf
        _bottles(b, rng, 7, -0.6, 0.6, 1.315, -0.2)
        _herb_bunches(b, rng, -0.6, 0.6, 1.62, -0.24)
        b.merge(cylinder(0.08, 0.06, 0.09, "rock", 8, center=(0.3, 0.945, 0.1)))  # a mortar
        b.merge(rod(0.012, 0.018, 0.96, 1.08, "rock", 5, 0.33, 0.1))
        _bottles(b, rng, 3, -0.5, -0.2, 0.9, 0.12)
        b.merge(box(0.25, 0.02, 0.18, "parchment", center=(-0.05, 0.91, 0.12)))
        return 1.4, 0.65, 1.7
    if variant == "alembic":
        b.merge(box(0.9, 0.4, 0.6, "rock", center=(0.0, 0.2, 0.0)))
        _fire(m, (-0.2, 0.4, 0.0), 0.12, lit)
        b.merge(sphere(0.2, "copper", 4, 10, center=(-0.2, 0.68, 0.0)))  # the still
        b.merge(cylinder(0.08, 0.03, 0.22, "copper", 8, center=(-0.2, 0.95, 0.0)))
        from .items import tube as _tube
        b.merge(_tube([(-0.2, 1.05, 0.0), (0.05, 1.08, 0.0), (0.28, 0.85, 0.0)], 0.015, "copper"))
        b.merge(sphere(0.1, "glass", 3, 8, center=(0.3, 0.58, 0.0)))
        b.merge(cylinder(0.04, 0.025, 0.12, "glass", 6, center=(0.3, 0.73, 0.0)))
        b.merge(sphere(0.07, "potion_purple", 2, 6, center=(0.3, 0.55, 0.0), stretch=(1.0, 0.6, 1.0)))
        b.merge(box(0.25, 0.08, 0.25, "oak", center=(0.3, 0.44, 0.0)))
        return 0.9, 0.6, 1.15
    if variant == "drying_rack":
        for sx in (-1, 1):
            b.merge(box(0.06, 1.7, 0.06, "oak", center=(sx * 0.65, 0.85, 0.0)))
        for y in (1.65, 1.2):
            b.merge(box(1.4, 0.05, 0.05, "oak", center=(0.0, y, 0.0)))
            _herb_bunches(b, rng, -0.6, 0.6, y - 0.03, 0.0, 6)
        b.merge(box(0.4, 0.15, 0.3, "sacks", center=(0.0, 0.075, 0.25)))
        return 1.4, 0.6, 1.72
    if variant == "healer_table":
        _table(b, 1.3, 0.7, 0.88, "wood_light", "oak")
        for k in range(4):  # rolled bandages
            b.merge(cylinder(0.04, 0.04, 0.08, "linen", 8, "x", (-0.5 + k * 0.1, 0.92, -0.15)))
        b.merge(cylinder(0.14, 0.1, 0.06, "metal", 10, center=(0.25, 0.91, 0.1)))  # a bowl
        b.merge(cylinder(0.12, 0.12, 0.01, "glass", 10, center=(0.25, 0.93, 0.1)))
        b.merge(box(0.3, 0.12, 0.2, "cloth_red", center=(0.0, 0.94, -0.15)))
        b.merge(box(0.08, 0.005, 0.08, "medic_cross", center=(0.0, 1.002, -0.15)))
        _bottles(b, rng, 3, 0.35, 0.6, 0.88, -0.2)
        b.merge(box(0.35, 0.02, 0.06, "wood_light", center=(-0.3, 0.89, 0.15)))  # splints
        b.merge(box(0.35, 0.02, 0.06, "wood_light", center=(-0.3, 0.91, 0.2)))
        return 1.3, 0.7, 1.0
    if variant == "healer_cot":
        _legs(b, 0.85, 2.0, 0.45, "oak", 0.035)
        b.merge(box(0.85, 0.08, 2.0, "oak", center=(0.0, 0.45, 0.0)))
        b.merge(box(0.8, 0.12, 1.9, "linen", center=(0.0, 0.55, 0.0)))
        b.merge(box(0.82, 0.04, 1.2, rng.pick(["cloth_blue", "cloth_green", "cloth_red", "cloth_tan"]),
                    center=(0.0, 0.63, 0.3)))
        b.merge(sphere(0.18, "cloth_white", 2, 6, center=(0.0, 0.66, -0.75), stretch=(1.6, 0.5, 0.9)))
        return 0.85, 2.0, 0.75
    raise ValueError(f"unknown station {variant!r}: use one of {STATIONS}")


def station(variant="forge", seed=0, lit=True):
    """A work station; the ones that burn fuel have a fire when lit."""
    rng = rng_for("work-station", variant, seed)
    lit = lit and variant in FUELLED
    m = _model(f"{variant}_{seed}", "work", station=variant, lit=lit)
    m.add("body", Mesh())
    w, d, h = _station_mesh(m, variant, rng, lit)
    label, skill, fuel, what = W.STATIONS[variant]
    m.meta.update(work={"label": label, "skill": skill, "fuel": fuel, "for": what},
                  recipes=sorted(W.recipes(station=variant)), activity=W.activity(variant))
    # stand in front of it (+Z), facing it; healers stand at the cot's side
    if variant == "healer_cot":
        m.meta["spots"] = {"work": [[round(w / 2 + 0.45, 3), 0.0, 0.0, -math.pi / 2]],
                           "patient": [[0.0, 0.62, -0.1, 0.0]]}
    else:
        m.meta["spots"] = {"work": [[0.0, 0.0, round(d / 2 + 0.45, 3), math.pi]]}
    y = min(h * 0.6, 0.9)
    asm.add_socket(m, "in", (-w / 2, y, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), size=0.3, kind="item_in")
    asm.add_socket(m, "out", (w / 2, y, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), size=0.3, kind="item_out")
    _collider(m, (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
    return _finish(m)


def station_clips(variant, seed=0, **params):
    return asm.joint_clips(lambda: station(variant, seed, **params), 12, 12, "work")


# =========================================================================== registry

register("work", "rock", rock, ROCKS, ("work", "rock", "mining", "resource_node"), LAYOUT,
         doc="rocks to mine, by stage", params={
             "stage": Param("whole", choices=list(ROCK_STAGES), doc="whole, cracked or rubble (broken)"),
             "size": Param(1.0, 0.4, 3.0, "scale")})
register("work", "herb", herb, HERBS, ("work", "plant", "herbalism", "resource_node"), LAYOUT,
         doc="herb patches to gather", params={"picked": Param(False, doc="only cut stems left")})
register("work", "crop", crop, CROPS, ("work", "plant", "farming", "crop"), LAYOUT,
         doc="crops at every growth stage", params={
             "stage": Param("ripe", choices=CROP_STAGES, doc="growth stage")})
register("work", "field", field, ["plot"], ("work", "farming", "ground"), LAYOUT,
         doc="tilled soil plots", params={
             "cells": Param(3, 1, 12, "cells across (1 m each)"), "rows": Param(3, 1, 12, "furrows"),
             "wet": Param(False, doc="watered"), "edged": Param(True, doc="plank edging")})
register("work", "animal", animal, ANIMALS, ("work", "animal", "husbandry", "creature"), LAYOUT,
         clips=animal_clips, doc="farm animals (invented breeds)", params={
             "young": Param(False, doc="a calf, lamb, piglet, kid or chick"),
             "shorn": Param(False, doc="a sheep without its fleece")})
register("work", "station", station, STATIONS, ("work", "station", "prop"), LAYOUT, clips=station_clips,
         doc="work stations with work spots and item sockets", params={
             "lit": Param(True, doc="a fire in stations that burn fuel")})
