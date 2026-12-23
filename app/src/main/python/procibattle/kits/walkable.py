"""Walkable buildings: whole houses you can go into, built from a plan
(procibattle.plan). Every storey has its rooms, furnished, with doors that
open (each leaf a joint, the "open" clip swings them), windows, stairs up
(straight flights, spiral stairs or ladders) through holes in the floor above
with rails round them, ceilings, and a roof on top; the outside matches the
inside because both come from the same plan.

  medieval   cottage, townhouse, tavern, smithy, chapel, watch_tower,
             longhouse, barn (a ladder to the hay loft), market_hall (an
             open arcade under a hall), windmill (its sails turn) and
             watermill (its wheel turns)
             (atlas "rustic": the medieval kit's walls and roofs, the
             interiors kit's furniture)

Parts are named by storey ("f0_walls", "f1_room3/...", "f1_door_2", "roof"),
so cutaway(model, floor) leaves out everything above a storey (and that
storey's ceiling) for a camera looking down into it. meta holds the plan,
each storey's height, the rooms (kind, world rectangle, their own spots),
the doors (part, rooms, where), the links, and spots for the whole building:
"entrance" (outside the front door), "keeper", "hearth", "seats", "beds",
"work" (each a list of [x, y, z, yaw]).

Build one storey at a time with build(plan, style, floors=[k]): a tall
building's storeys come from the same plan, so they can be made as needed.

build() also takes a style as a dict (kits/modern.py makes offices and flats
that way): its own wall pieces, finishes per room kind on each side of a
wall, ceilings and lights, plain parapets round a flat roof with covered
rooms on it, switchback stairs and lifts (cars that slide up their shafts,
doors that slide apart; meta["lifts"]).
"""

import math

from .. import assembly as asm
from .. import plan as P
from ..mesh import Mesh, apply, box, compose, cylinder, flat_poly, rot_x, rot_y, scale, sphere, translate
from ..registry import Param, register
from . import houses as H
from . import interiors as I
from . import items
from . import medieval as M

C = P.C
T = I.THICK
SLAB = 0.12
PARAPET = 0.45  # how far battlements stand out past a deck's edge
PARAPET_H = 1.1  # a plain parapet's height (round a flat roof)
LIFT_SLIDE = 0.56  # how far each lift door leaf slides open
TURN = {"s": 0.0, "n": math.pi, "e": math.pi / 2, "w": -math.pi / 2}   # local +z toward the side
RISE = {"n": 0.0, "s": math.pi, "e": -math.pi / 2, "w": math.pi / 2}   # local -z toward the side


def _dir(side):
    return P.SIDES[side]


# --------------------------------------------------------------------------- styles and programs

STYLES = {
    "medieval": {
        "layout": "rustic", "inner": "plaster", "ceiling": "beamed", "glass": "window_leaded",
        "outer": [["stone", "timber"], ["timber"]],      # choices for the ground storey, then the ones above
        "floor": {"default": "planks", "smithy": "dirt", "chapel": "ashlar", "kitchen": "cobble",
                  "guardroom": "cobble", "store": "planks", "barn": "dirt", "longhouse": "dirt",
                  "arcade": "cobble", "mill": "planks"},
        "roofs": M.ROOFS, "gable": M.INFILL,
    },
    "castle": {
        "layout": "rustic", "inner": "plaster", "below": "rough", "ceiling": "beamed", "glass": "window_leaded",
        "outer": [["ashlar"]],
        "inner_by": {"great_hall": "ashlar", "guardroom": "ashlar", "armory": "ashlar", "winch": "ashlar",
                     "barracks": "ashlar", "chapel": "ashlar", "kitchen": "ashlar", "cell": "brickwork",
                     "interrogation": "brickwork", "corridor": "ashlar"},
        "floor": {"default": "planks", "great_hall": "flagstone", "kitchen": "cobble", "deck": "flagstone",
                  "guardroom": "flagstone", "armory": "flagstone", "winch": "planks", "passage": "cobble",
                  "corridor": "flagstone", "cell": "flagstone_dark", "interrogation": "flagstone_dark",
                  "cellar": "flagstone", "store": "flagstone", "chapel": "ashlar", "treasury": "flagstone_dark"},
        "roofs": ["slate"], "gable": ["ashlar"], "battlement": "ashlar", "tread": "ashlar", "frame": "ashlar",
        "post": "ashlar",
    },
}

PROGRAMS = {
    "medieval": {
        "cottage": {"size": ((4, 5), (3, 4)), "floors": [("split", [("cottage", 3), ("bedroom", 2)])],
                    "entry": ["cottage"]},
        "townhouse": {"size": ((4, 4), (5, 6)), "link": "straight", "entry": ["shop"], "sign": "key",
                      "floors": [("split", [("shop", 2), ("store", 1)]),
                                 ("split", [("cottage", 2), ("bedroom", 1)]),
                                 ("split", [("bedroom", 1), ("bedroom", 1)])]},
        "tavern": {"size": ((6, 8), (6, 7)), "link": "straight", "entry": ["tavern"], "sign": "tankard",
                   "floors": [("split", [("tavern", 3), ("kitchen", 1)]), ("corridor", [("bedroom", 1)] * 4)]},
        "smithy": {"size": ((4, 5), (3, 4)), "entry": ["smithy"], "sign": "anvil",
                   "floors": [("split", [("smithy", 3), ("store", 1)])]},
        "chapel": {"size": ((4, 5), (6, 7)), "height": 4.5, "entry": ["chapel"], "ground_windows": 0.8,
                   "floors": [("single", [("chapel", 1)])]},
        "watch_tower": {"size": ((4, 4), (4, 4)), "link": "spiral", "roof": "hip", "windows": 0.7,
                        "floors": [("single", [("guardroom", 1)])] * 3 + [("single", [("lookout", 1)])]},
        "longhouse": {"size": ((7, 8), (3, 4)), "height": 3.5, "entry": ["longhouse"], "roof": "hip",
                      "floors": [("single", [("longhouse", 1)])]},
        "barn": {"size": ((5, 6), (4, 4)), "link": "ladder", "heights": [3.5, 2.6], "entry": ["barn"],
                 "windows": 0.2, "ground_windows": 0.15,
                 "floors": [("single", [("barn", 1)]), ("single", [("loft", 1)])]},
        "market_hall": {"size": ((5, 6), (4, 4)), "link": "straight", "entry": ["arcade"],
                        "floors": [("single", [("arcade", 1)]), ("single", [("hall", 1)])]},
        "windmill": {"size": ((4, 4), (4, 4)), "link": "straight", "roof": "hip", "windows": 0.3, "sails": True,
                     "entry": ["mill"], "floors": [("single", [("store", 1)]), ("single", [("mill", 1)]),
                                                   ("single", [("store", 1)])]},
        "watermill": {"size": ((4, 5), (3, 4)), "link": "straight", "wheel": True, "entry": ["mill"],
                      "floors": [("split", [("mill", 2), ("store", 1)]), ("single", [("store", 1)])]},
    },
    "castle": {
        # the castle kit makes towers and gatehouses itself; these stand alone too
        "keep": {"size": ((8, 9), (7, 8)), "height": 3.5, "link": "spiral", "entry": ["great_hall"], "deck": True,
                 "windows": 0.4, "ground_windows": 0.25, "tries": 400,
                 "basements": [("corridor", [("cellar", 1), ("store", 1), ("guardroom", 1), ("cellar", 1)]),
                               ("corridor", [("cell", 1)] * 4 + [("interrogation", 2), ("guardroom", 1)])],
                 "floors": [("split", [("great_hall", 4), ("kitchen", 1), ("store", 1)]),
                            ("corridor", [("solar", 2), ("bedroom", 1), ("chapel", 2), ("treasury", 1)]),
                            ("corridor", [("barracks", 2), ("armory", 1), ("study", 1), ("bedroom", 1)])]},
        "tower_keep": {"size": ((6, 6), (6, 6)), "height": 3.5, "link": "spiral", "entry": ["great_hall"],
                       "deck": True, "windows": 0.4, "ground_windows": 0.2, "tries": 400,
                       "basements": [("split", [("cellar", 2), ("cell", 1), ("cell", 1)])],
                       "floors": [("split", [("great_hall", 3), ("store", 1)]),
                                  ("split", [("solar", 2), ("treasury", 1)]),
                                  ("split", [("barracks", 2), ("armory", 1)])]},
    },
}


# --------------------------------------------------------------------------- pieces

def _prism(m, pts, y0, y1, mat):
    """A flat-topped slab over the polygon pts ((x, z), counter-clockwise or not) from y0 to y1."""
    flat_poly(pts, y1, mat, mesh=m)
    flat_poly(pts, y0, mat, up=False, mesh=m)
    cx, cz = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        m.poly([(a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1])], mat,
               outward=(mx + (mx - cx), (y0 + y1) / 2, mz + (mz - cz)))


def _angle(side):
    dx, dz = _dir(side)
    return math.atan2(dx, dz)


def spiral_mesh(height, entry, exit_, radius=1.9, post=0.16, tread="planks"):
    """A spiral stair in a 2 x 2 cell block centred on the origin: its first
    tread reaches out toward the `entry` side, it climbs three quarters of a
    turn, and its last tread (flush with the floor above, `height` up) toward `exit_`."""
    m = Mesh()
    n = max(int(round(height / 0.25)), 8)
    a0, a1 = _angle(entry), _angle(exit_)
    sweep = 1.5 * math.pi
    sgn = 1.0 if abs(((a0 + sweep - a1) + math.pi) % (2 * math.pi) - math.pi) < 1e-6 else -1.0
    step = sweep / (n - 1)
    def wedge(lo, hi, y, r, segs=3):
        arc = [lo + (hi - lo) * t / segs for t in range(segs + 1)]
        pts = ([(math.sin(lo) * post, math.cos(lo) * post)] + [(math.sin(t) * r, math.cos(t) * r) for t in arc]
               + [(math.sin(hi) * post, math.cos(hi) * post)])
        _prism(m, pts, y - 0.07, y, tread)

    for k in range(n):
        a = a0 + sgn * k * step
        lo, hi = sorted((a - sgn * (step / 2 + 0.02), a + sgn * (step / 2 + 0.02)))
        wedge(lo, hi, height * (k + 1) / n, 2.0 if k in (0, n - 1) else radius)  # the end treads reach the block's edge
    # the quarter left open, at the top: a landing between the way off this
    # stair and the way onto the next one up (stacked in the same block)
    lo, hi = sorted((a0 + sgn * (sweep + step / 2), a0 + sgn * (2 * math.pi - step / 2)))
    wedge(lo, hi, height, 2.0, 4)
    m.merge(cylinder(post, post, height + 1.0, "dark_wood", 8, "y", (0.0, (height + 1.0) / 2, 0.0)))
    rail = []
    for k in range(2, n - 2):  # a handrail round the outside (clear of the ends), posts every third tread
        a = a0 + sgn * k * step
        y = height * (k + 1) / n
        x, z = math.sin(a) * (radius - 0.08), math.cos(a) * (radius - 0.08)
        rail.append((x, y + 0.9, z))
        if k % 3 == 2:
            m.merge(box(0.05, 0.9, 0.05, "oak", center=(x, y + 0.45, z)))
    if len(rail) > 1:
        m.merge(items.tube(rail, 0.03, "dark_wood", 5))
    return m


def _rail(m, a, b, y, mat="oak", top="dark_wood"):
    """A rail along (x, z) a to b at floor height y: posts, a top and a middle rail."""
    (ax, az), (bx, bz) = a, b
    length = math.hypot(bx - ax, bz - az)
    turn = math.atan2(bx - ax, bz - az)
    for t in (0.0, 0.5, 1.0):
        m.merge(box(0.07, 1.0, 0.07, mat, center=(ax + (bx - ax) * t, y + 0.5, az + (bz - az) * t)))
    for h in (1.0, 0.5):
        m.merge(box(0.06, 0.06, length, top).transformed(
            compose(translate((ax + bx) / 2, y + h, (az + bz) / 2), rot_y(turn))))


# --------------------------------------------------------------------------- furnishing

def _winch():
    """The windlass that raises a portcullis: a drum on a frame, spoked wheels, chains down."""
    m = Mesh()
    for x in (-0.9, 0.9):
        m.merge(box(0.16, 1.3, 0.9, "dark_wood", center=(x, 0.65, 0.0)))
    m.merge(cylinder(0.25, 0.25, 1.7, "oak", 10, "x", (0.0, 1.05, 0.0)))
    for x in (-1.05, 1.05):
        m.merge(cylinder(0.55, 0.55, 0.08, "dark_wood", 12, "x", (x, 1.05, 0.0)))
        for k in range(4):
            a = k * math.pi / 4
            m.merge(box(0.06, 1.4, 0.06, "dark_wood").transformed(
                compose(translate(x, 1.05, 0.0), rot_x(a))))
    for x in (-0.4, 0.4):
        m.merge(box(0.05, 1.0, 0.05, "iron", center=(x, 0.5, 0.0)))
    return H.one("winch", m, "furniture", "rustic")


def _millstone():
    m = Mesh()
    m.merge(box(1.9, 0.5, 1.9, "planks", center=(0.0, 0.25, 0.0)))
    m.merge(cylinder(0.8, 0.8, 0.25, "stone", 16, "y", (0.0, 0.62, 0.0)))
    m.merge(cylinder(0.78, 0.78, 0.25, "stone", 16, "y", (0.0, 0.88, 0.0)))
    m.merge(box(0.6, 0.5, 0.6, "planks", center=(0.0, 1.3, 0.0), top=(1.6, 1.6)))  # the hopper
    return H.one("millstone", m, "furniture", "rustic")


def _hay_bale():
    m = box(1.0, 0.5, 0.55, "hay", center=(0.0, 0.25, 0.0))
    for x in (-0.25, 0.25):
        m.merge(box(0.03, 0.52, 0.57, "rope", center=(x, 0.25, 0.0)))
    return H.one("hay_bale", m, "furniture", "rustic")


def _stall():
    """A horse stall against a wall (its back on z = 0): two boarded sides and a manger."""
    m = Mesh()
    for x in (-0.95, 0.95):
        m.merge(box(0.08, 1.3, 2.4, "planks", center=(x, 0.65, 1.2)))
        m.merge(box(0.14, 1.5, 0.14, "dark_wood", center=(x, 0.75, 2.4)))
    m.merge(box(1.8, 0.5, 0.5, "planks", center=(0.0, 0.8, 0.25)))
    m.merge(box(1.6, 0.1, 0.4, "hay", center=(0.0, 1.0, 0.25)))
    return H.one("stall", m, "furniture", "rustic")


CUSTOM = {"winch": _winch, "millstone": _millstone, "hay_bale": _hay_bale, "stall": _stall,
          "market_stall": lambda: M.prop("market_stall", 0)}


def _use(p, *names):
    for n in names:
        if (n, 0) not in p.cache:
            p.register(n, CUSTOM[n]())


def _side_walls(w, d):
    """The walls of a room's frame, longest first."""
    return ["n", "w", "e"] if w >= d else ["w", "e", "n"]


def _f_kitchen(p, w, d, rng):
    p.wall("fireplace:cooking", "w")
    p.group("table", "chair", (0.3, 0.0))
    p.wall("cupboard", "n", 0.0)
    for k in range(2):
        p.wall("barrel", "e", -d / 2 + 0.8 + 1.0 * k, k=k)
    p.wall("sacks", "n", w / 2 - 0.8)


def _f_store(p, w, d, rng):
    for k, (name, side) in enumerate([("barrel", "n"), ("crate", "n"), ("sacks", "e"), ("crate", "w"),
                                      ("barrel", "e"), ("sacks", "w"), ("crate", "e")]):
        p.wall(name, side, rng.uniform(-w / 3, w / 3) if side in "ns" else rng.uniform(-d / 3, d / 3), k=k)


def _f_guardroom(p, w, d, rng):
    p.wall("weapon_rack", "n", 0.0)
    p.group("table", "chair", (0.0, 0.0))
    p.wall("chest", "e", 0.0)
    p.wall("barrel", "w", 0.0)


def _f_lookout(p, w, d, rng):
    p.wall("barrel", "n", 0.0)


def _f_great_hall(p, w, d, rng):
    """The lord's seat at the far end, a high table before it, long tables down
    the hall, a great fireplace and banners."""
    hw, hd = w / 2, d / 2
    long_x = w >= d
    far = "n" if not long_x else rng.pick(["w", "e"])
    got = p.wall("throne", far, 0.0)
    if got:
        (x, _, z), t = got
        p.spots["keeper"] = [round(x, 3), 0.0, round(z, 3), round(t, 4)]
        fx, fz = math.sin(t), math.cos(t)
        p.free("long_table", (x + fx * 1.6, z + fz * 1.6), t + math.pi / 2)
        p.keep_out(x - 1.0, z - 1.0, x + 1.0, z + 1.0)
    side = "e" if far != "e" else "w"
    if far == "n":
        side = rng.pick(["w", "e"])
    got = p.wall("fireplace:grand", side)
    if got:
        (x, _, z), t = got
        p.spots["hearth"] = [round(x + math.sin(t) * 1.3, 3), 0.0, round(z + math.cos(t) * 1.3, 3), round(t, 4)]
        p.keep_out(x - 1.4, z - 1.4, x + 1.4, z + 1.4)
    along = math.pi / 2 if long_x else 0.0  # long tables down the hall's length
    rows = max(1, int((d if long_x else w) // 3.5))
    for k in range(rows):
        t = -hd + 2.2 + k * (d - 3.6) / max(rows - 1, 1) if long_x else -hw + 2.2 + k * (w - 3.6) / max(rows - 1, 1)
        near = (0.0, t) if long_x else (t, 0.0)
        p.group("long_table", "bench", near, along, k=k)
    for k, s in enumerate(("n", "s", "w", "e")):
        if s != far and s != side:
            p.wall("banner", s, rng.uniform(-1.5, 1.5), k=k)
    p.put("chandelier", (0.0, 0.0, 0.0), 0.0, solid=False)


def _f_solar(p, w, d, rng):
    p.wall("bed", "n", w / 2 - 1.0)
    p.spots["beds"].append([round(w / 2 - 1.0, 3), 0.0, round(-d / 2 + 1.0, 3), 0.0])
    got = p.wall("fireplace:hearth", "w")
    if got:
        p.spots["hearth"] = [round(got[0][0] + 1.2, 3), 0.0, round(got[0][2], 3), round(got[1], 4)]
    p.wall("wardrobe", "e", 0.0)
    p.wall("chest", "n", -w / 2 + 1.4)
    p.group("table", "chair", (0.0, 0.6))
    p.put("rug", (0.0, 0.0, 0.3), 0.0, solid=False)


def _f_armory(p, w, d, rng):
    for k, s in enumerate(_side_walls(w, d) * 2):
        p.wall("weapon_rack", s, (k - 1.5) * 1.6, k=k)
    p.wall("chest", "e" if w >= d else "n", 0.0)
    p.free("crate", (w / 4, d / 4), 0.2)


def _f_barracks(p, w, d, rng):
    n = 0
    for s in _side_walls(w, d):
        span = w if s in "ns" else d
        for t in [(-span / 2 + 1.0 + 1.6 * k) for k in range(max(1, int((span - 1.0) // 1.6)))]:
            got = p.wall("bed", s, t, k=n)
            if got:
                (x, _, z), turn = got
                p.spots["beds"].append([round(x, 3), 0.0, round(z, 3), round(turn, 4)])
                n += 1
    p.group("table", "stool", (0.0, 0.3))
    p.wall("chest", "n", 0.0)


def _f_treasury(p, w, d, rng):
    loot = p.spots.setdefault("loot", [])
    for k, s in enumerate(_side_walls(w, d) + ["n"]):
        got = p.wall("chest", s, rng.uniform(-0.8, 0.8), k=k)
        if got:
            (x, _, z), t = got
            loot.append([round(x, 3), 0.0, round(z, 3), round(t, 4)])
    for k in range(2):
        got = p.free("gold", (rng.uniform(-w / 4, w / 4), rng.uniform(-d / 4, d / 4)), 0.0, k=k)
        if got:
            loot.append([round(got[0][0], 3), 0.0, round(got[0][2], 3), 0.0])
    p.free("urn", (-w / 2 + 0.6, -d / 2 + 0.6))


def _f_winch(p, w, d, rng):
    _use(p, "winch")
    got = p.free("winch", (0.0, 0.0), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["work"].append([round(x, 3), 0.0, round(z + 1.0, 3), math.pi])
    p.wall("weapon_rack", "n", w / 3)
    p.wall("barrel", "w", 0.0)


def _f_cell(p, w, d, rng):
    p.wall("bedroll", "n", rng.uniform(-0.3, 0.3))
    p.wall("chains", "e" if rng.random() < 0.5 else "w", 0.0)
    p.free("bones", (0.3, 0.3), rng.uniform(0, 6.28))
    p.spots.setdefault("prisoner", []).append([0.0, 0.0, -0.3, math.pi])


def _f_interrogation(p, w, d, rng):
    p.free("table", (0.0, 0.0), 0.0)
    p.wall("chains", "n", -0.8)
    p.wall("chains", "n", 0.8, k=1)
    p.free("cage", (w / 2 - 1.0, -d / 2 + 1.0))
    p.free("brazier", (-w / 2 + 1.0, d / 2 - 1.4))


def _f_cellar(p, w, d, rng):
    p.wall("keg_rack", "n", 0.0, off=0.0)
    for k, (name, side) in enumerate([("barrel", "e"), ("barrel", "w"), ("crate", "e"), ("sacks", "w"),
                                      ("barrel", "n"), ("crate", "w")]):
        p.wall(name, side, rng.uniform(-w / 3, w / 3) if side in "ns" else rng.uniform(-d / 3, d / 3), k=k)
    p.free("cobweb", (w / 2 - 0.4, -d / 2 + 0.4))


def _f_study(p, w, d, rng):
    for k, s in enumerate(_side_walls(w, d)):
        p.wall("bookshelf", s, 0.0, k=k)
    p.group("table", "chair", (0.0, 0.4))
    p.free("candles", (w / 4, -d / 4))


def _f_longhouse(p, w, d, rng):
    got = p.free("campfire", (0.0, 0.0), 0.0)
    if got:
        p.spots["hearth"] = [round(got[0][0], 3), 0.0, round(got[0][2] + 1.2, 3), math.pi]
        p.keep_out(-1.3, -1.3, 1.3, 1.3)
    along = math.pi / 2 if w >= d else 0.0
    for k, t in enumerate((-1, 1)):
        near = (t * w / 4, 0.0) if w >= d else (0.0, t * d / 4)
        p.group("long_table", "bench", near, along, k=k)
    for k, s in enumerate(("w", "e") if w >= d else ("n",)):
        got = p.wall("bed", s, 0.0, k=k)
        if got:
            p.spots["beds"].append([round(got[0][0], 3), 0.0, round(got[0][2], 3), round(got[1], 4)])


def _f_barn(p, w, d, rng):
    _use(p, "stall", "hay_bale")
    for k, t in enumerate((-w / 2 + 1.2, -w / 2 + 3.2, w / 2 - 3.2, w / 2 - 1.2)):
        p.wall("stall", "n", t, k=k)
    for k in range(3):
        p.free("hay_bale", (rng.uniform(-w / 3, w / 3), d / 2 - 1.2), rng.uniform(-0.4, 0.4), k=k)
    p.wall("barrel", "e", d / 4)
    p.spots["work"].append([0.0, 0.0, 0.0, 0.0])


def _f_loft(p, w, d, rng):
    _use(p, "hay_bale")
    for k in range(6):
        p.free("hay_bale", (rng.uniform(-w / 2.5, w / 2.5), rng.uniform(-d / 2.5, d / 2.5)), rng.uniform(-0.5, 0.5),
               k=k)
    p.wall("sacks", "n", 0.0)


def _f_mill(p, w, d, rng):
    _use(p, "millstone")
    got = p.free("millstone", (0.0, -0.4), 0.0)
    if got:
        (x, _, z), _ = got
        p.spots["work"].append([round(x, 3), 0.0, round(z + 1.4, 3), math.pi])
    for k, s in enumerate(("w", "e", "n")):
        p.wall("sacks", s, rng.uniform(-0.8, 0.8), k=k)
    p.wall("crate", "e", d / 4)


def _f_arcade(p, w, d, rng):
    _use(p, "market_stall")
    for k, x in enumerate((-w / 4, w / 4)):
        got = p.free("market_stall", (x, -d / 6), 0.0, k=k)
        if got:
            (sx, _, sz), _ = got
            p.spots.setdefault("trader", []).append([round(sx, 3), 0.0, round(sz - 0.9, 3), 0.0])
    p.free("crate", (-w / 2 + 0.8, d / 2 - 0.8), 0.3)
    p.free("barrel", (w / 2 - 0.8, d / 2 - 0.8))


def _f_hall(p, w, d, rng):
    along = math.pi / 2 if d > w else 0.0
    p.group("long_table", "chair", (0.0, 0.0), along)
    p.wall("chest", "n", 0.0)
    p.wall("cupboard", "e", 0.0)


FILLS = {"kitchen": _f_kitchen, "store": _f_store, "guardroom": _f_guardroom, "lookout": _f_lookout,
         "great_hall": _f_great_hall, "solar": _f_solar, "armory": _f_armory, "barracks": _f_barracks,
         "treasury": _f_treasury, "winch": _f_winch, "cell": _f_cell, "interrogation": _f_interrogation,
         "cellar": _f_cellar, "study": _f_study, "longhouse": _f_longhouse, "barn": _f_barn, "loft": _f_loft,
         "mill": _f_mill, "arcade": _f_arcade, "hall": _f_hall}


def _local(turn, centre, x, z):
    """World (x, z) into a room's frame (turned `turn` about y, origin at centre)."""
    dx, dz = x - centre[0], z - centre[1]
    c, s = math.cos(turn), math.sin(turn)
    return dx * c - dz * s, dx * s + dz * c


def _world(turn, centre, x, z):
    c, s = math.cos(turn), math.sin(turn)
    return centre[0] + x * c + z * s, centre[1] - x * s + z * c


def _door_side(plan, room, door):
    """(cell in the room, side of it) of a door of the room."""
    c = tuple(door["cell"])
    if door["rooms"][0] == room.id:
        return c, door["side"]
    return plan.neighbour(c, door["side"]), P.OPPOSITE[door["side"]]


def furnish(plan, room, seed, spots, layout=None, fills=None):
    """A scene of the room's furniture in its own frame (its main door in the
    local south wall), its turn and centre; adds its spots (world) to `spots`."""
    kind = room.kind
    fills = FILLS if fills is None else fills
    if kind in P.PASSAGES or (kind not in I.ROOMS and kind not in fills):
        return None
    i0, j0, i1, j1 = room.rect
    x0, x1 = plan.x(i0) - C / 2 + T / 2, plan.x(i1 - 1) + C / 2 - T / 2
    z0, z1 = plan.z(j0) - C / 2 + T / 2, plan.z(j1 - 1) + C / 2 - T / 2
    centre = ((x0 + x1) / 2, (z0 + z1) / 2)
    doors = plan.doors_of(room)
    doors.sort(key=lambda d: d["rooms"][1] is not None)  # the way in from outside first
    y = plan.floors[room.floor]["y"]
    if doors:
        cell, side = _door_side(plan, room, doors[0])
        turn = TURN[side]
        ex, _, ez = plan.edge(room.floor, cell, side)
    else:  # reached only by a stair or ladder: the way in is where it lands
        cells = room.cells
        ends = [c for k in plan.links for c in (k.landing if k.floor + 1 == room.floor else
                                                k.approach if k.floor == room.floor else []) if c in cells]
        if not ends:
            return None
        turn = 0.0
        ex, _, ez = plan.centre(room.floor, ends[0])
    w, d = (x1 - x0, z1 - z0) if abs(math.sin(turn)) < 0.5 else (z1 - z0, x1 - x0)
    scene = asm.scene(f"room_{room.floor}_{room.id}", layout or I.LAYOUT)
    rng = I.rng_for("walkable", plan.name, seed, room.floor, room.id)
    if doors:
        dx, _ = _local(turn, centre, ex, ez)
        p = I._Placer(scene, w, d, seed + room.id, (dx, d / 2 - 1.0))
        p.keep_out(dx - 1.0, d / 2 - 1.6, dx + 1.0, d / 2)
    else:
        lx, lz = _local(turn, centre, ex, ez)
        p = I._Placer(scene, w, d, seed + room.id, (lx, lz))
        p.keep_out(lx - 1.0, lz - 1.0, lx + 1.0, lz + 1.0)
    for other in doors[1:]:
        oc, os_ = _door_side(plan, room, other)
        ox, _, oz = plan.edge(room.floor, oc, os_)
        lx, lz = _local(turn, centre, ox - _dir(os_)[0] * 0.8, oz - _dir(os_)[1] * 0.8)
        p.keep_out(lx - 1.0, lz - 1.0, lx + 1.0, lz + 1.0)
    gone = plan.holes(room.floor) | plan.stairs(room.floor)
    reserved = plan.reserved(room.floor)
    for c in room.cells:
        if c in reserved:
            corners = [_local(turn, centre, plan.x(c[0]) + sx * C / 2, plan.z(c[1]) + sz * C / 2)
                       for sx in (-1, 1) for sz in (-1, 1)]
            r = (min(q[0] for q in corners), min(q[1] for q in corners), max(q[0] for q in corners),
                 max(q[1] for q in corners))
            p.keep_out(r[0] - 0.1, r[1] - 0.1, r[2] + 0.1, r[3] + 0.1)
            if c in gone:  # no floor (or a flight): kept clear of, like furniture
                p.blocked |= p._cells(r)
    if kind in fills:
        fills[kind](p, w, d, rng)
    else:
        I._fill(p, kind, w, d, rng, "w")
    own = {}
    for name, val in p.spots.items():
        for s in (val if val and isinstance(val[0], list) else [val] if val else []):
            wx, wz = _world(turn, centre, s[0], s[2])
            got = [round(wx, 3), round(y, 3), round(wz, 3), round(s[3] + turn, 4)]
            own.setdefault(name, []).append(got)
            spots.setdefault(name, []).append(got)
    return scene, turn, centre, own


# --------------------------------------------------------------------------- building

def _hull_edges(plan, f):
    """Every (cell, side) of storey f's rooms with no room past it (a ship's
    decks: the plan's footprint is only the box round the hull)."""
    out = []
    for r in plan.rooms_on(f):
        for c in r.cells:
            for side in ("s", "e", "n", "w"):
                n = plan.neighbour(c, side)
                if not plan.inside(n) or plan.room_at(f, n) is None:
                    out.append((c, side))
    return out


def _hull_corners(plan, f):
    """Where outside walls meet at an outward corner (a post fills the gap
    their thickness leaves): (x, z) of each post."""
    out = set()
    for r in plan.rooms_on(f):
        if r.kind in P.DECKS:
            continue
        for c in r.cells:
            free = {side for side in P.SIDES
                    if not plan.inside(plan.neighbour(c, side)) or plan.room_at(f, plan.neighbour(c, side)) is None}
            for a, b in (("n", "e"), ("e", "s"), ("s", "w"), ("w", "n")):
                if a in free and b in free:
                    ax, az = _dir(a)
                    bx, bz = _dir(b)
                    x = plan.x(c[0]) + (ax + bx) * C / 2 + (ax + bx) * T / 2
                    z = plan.z(c[1]) + (az + bz) * C / 2 + (az + bz) * T / 2
                    out.add((round(x, 4), round(z, 4)))
    return sorted(out)


def _edge_matrix(plan, f, cell, side, out_by):
    """The matrix putting a wall piece (x along it, front +z) on a cell's edge,
    its front facing `side` and standing out_by metres past the edge."""
    ex, y, ez = plan.edge(f, cell, side)
    dx, dz = _dir(side)
    return compose(translate(ex + dx * out_by, y, ez + dz * out_by), rot_y(TURN[side]))


def _secret_piece(style, height, shelf_side):
    """A wall with a door-sized panel that swings (its leaf, hinged like a door's,
    faced like the wall), a bookshelf on the leaf's `shelf_side` (+1 front, -1
    back, 0 none): (piece, leaf)."""
    m = Mesh()
    face = I._WALL_FACE[style]
    hw = I.DOOR_W / 2
    for x0, x1, y0, y1 in ((-1.0, -hw, 0.0, height), (hw, 1.0, 0.0, height), (-hw, hw, I.DOOR_H, height)):
        I._run(m, x0, x1, y0, y1, face)
    for s in (-1, 1):  # the reveals, seen when it is open
        m.merge(box(0.02, I.DOOR_H, T, face, center=(s * (hw + 0.01), I.DOOR_H / 2, -T / 2)))
    leaf = box(I.DOOR_W - 0.04, I.DOOR_H - 0.02, T - 0.04, face, center=(hw - 0.02, I.DOOR_H / 2, -T / 2 + 0.05))
    if shelf_side:
        from . import dungeon as D
        shelf = D.prop("bookshelf", 0).world_mesh()
        z = 0.07 + 0.12 if shelf_side > 0 else -T + 0.03 - 0.12
        mat = compose(translate(hw - 0.02, 0.0, z), rot_y(0.0 if shelf_side > 0 else math.pi), scale(0.7, 0.98, 0.6))
        leaf.merge(shelf.transformed(mat))
    return m, leaf


def _bars_leaf():
    """A door of iron bars, hinged like a wooden one."""
    leaf = Mesh()
    w, h = I.DOOR_W - 0.04, I.DOOR_H - 0.03
    for sgn in (1, -1):
        pts = [(0.0, 0.0, 0.0), (w, 0.0, 0.0), (w, h, 0.0), (0.0, h, 0.0)]
        uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
        leaf.poly(pts if sgn > 0 else pts[::-1], "iron_bars", outward=(w / 2, h / 2, sgn),
                  uvs=uvs if sgn > 0 else uvs[::-1])
    for y in (0.04, h - 0.04):
        leaf.merge(box(w, 0.06, 0.05, "iron", center=(w / 2, y, 0.0)))
    for x in (0.03, w - 0.03):
        leaf.merge(box(0.06, h, 0.05, "iron", center=(x, h / 2, 0.0)))
    return leaf


def _parapet(m, mat, stone):
    """Battlements on an edge piece (x along it, +z out): a breastwork outside
    the edge, merlons on it, corbels under its overhang."""
    m.merge(box(2.0, 1.0, PARAPET, stone, center=(0.0, 0.5, PARAPET / 2)).transformed(mat))
    m.merge(box(0.9, 0.9, PARAPET, stone, center=(0.5, 1.45, PARAPET / 2)).transformed(mat))
    for x in (-0.5, 0.5):
        m.merge(box(0.3, 0.4, 0.2, stone, center=(x, -0.2, PARAPET - 0.1)).transformed(mat))


def _plain_parapet(m, mat, face, coping):
    """A plain parapet on an edge piece (x along it, +z out): a low wall over
    the outer wall below, a coping on top."""
    m.merge(box(2.0, PARAPET_H, T, face, center=(0.0, PARAPET_H / 2, T / 2)).transformed(mat))
    m.merge(box(2.0, 0.06, T + 0.1, coping, center=(0.0, PARAPET_H + 0.03, T / 2)).transformed(mat))


def _box_world(out, part, mat, lo, hi):
    """A box collider for a local box (lo, hi) under the matrix mat (turns of 90 degrees)."""
    pts = [apply(mat, (x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    asm.box_collider(out, part, tuple(min(p[k] for p in pts) for k in range(3)),
                     tuple(max(p[k] for p in pts) for k in range(3)))


def _style_of(st, plan, f, kind):
    """The wall style of a room's walls on storey f."""
    by = st.get("inner_by", {})
    if kind in by:
        return by[kind]
    if plan.level(f) < 0:
        return st.get("below", st["inner"])
    return st["inner"]


def build(plan, style="medieval", seed=0, floors=None, furnished=True, roof=True, name=None, extras=None):
    """A model of the plan (or only some storeys of it) in a STYLES style."""
    st = STYLES[style] if isinstance(style, str) else style
    rng = H.rng_for("walkable", plan.name, seed)
    want = set(range(len(plan.floors))) if floors is None else set(floors)
    top = len(plan.floors) - 1
    out = H.model(name or f"{plan.name}_{seed}", "walkable", st["layout"], style=style if isinstance(style, str)
                  else "custom")
    outer = []
    for f in range(len(plan.floors)):
        lv = plan.level(f)
        outer.append(st.get("below", st["outer"][0][0]) if lv < 0 else
                     rng.pick(st["outer"][min(lv, len(st["outer"]) - 1)]))
    stone = st.get("battlement", "ashlar")
    hull = st.get("hull", False)       # a ship: rooms walled in wherever the next cell is empty
    bare = set(st.get("bare_decks", ()))  # decks whose edges the hull's bulwark guards
    windows = {(f, tuple(c), s) for f, c, s in plan.windows}
    door_at = {}
    for d in (d for f in sorted(want) for d in plan.doors_on(f)):
        door_at[(d["floor"], tuple(d["cell"]), d["side"])] = d
        if d["rooms"][1] is not None:
            door_at[(d["floor"], plan.neighbour(tuple(d["cell"]), d["side"]), P.OPPOSITE[d["side"]])] = d
    spots, rooms_meta, doors_meta = {}, [], []
    x0, z0, x1, z1 = plan.extent
    n_door = 0
    if plan.base in want and not hull:
        found = Mesh()
        if plan.base == 0:
            found.merge(box(x1 - x0 + 2 * T + 0.2, 0.3, z1 - z0 + 2 * T + 0.2, st.get("foundation", "fieldstone"),
                            center=(0.0, -0.17, 0.0)))  # just under the floor (no z-fighting)
        else:  # a plinth round the walls (the storey below is inside)
            for (a, b, c, d) in ((x0 - T - 0.1, z0 - T - 0.1, x1 + T + 0.1, z0 - T),
                                 (x0 - T - 0.1, z1 + T, x1 + T + 0.1, z1 + T + 0.1),
                                 (x0 - T - 0.1, z0 - T, x0 - T, z1 + T), (x1 + T, z0 - T, x1 + T + 0.1, z1 + T)):
                found.merge(box(c - a, 0.3, d - b, st.get("foundation", "fieldstone"),
                                center=((a + c) / 2, -0.17, (b + d) / 2)))
        out.add("foundation" if plan.base == 0 else plan.prefix(plan.base) + "plinth", found)  # (cut away with f0)
        if plan.base == 0:
            asm.box_collider(out, "foundation", (x0 - T, -0.3, z0 - T), (x1 + T, 0.0, z1 + T))

    def hinge(part, mat, turn, lo, hi):
        if isinstance(leaf, tuple):  # a pair of sliding leaves (lift doors), in the wall's own frame
            parts = []
            for k, (piece, way) in enumerate(leaf):
                name = f"{part}_{'ab'[k]}"
                out.add(name, piece, apply(mat, (0.0, 0.0, 0.0)), (0.0, turn, 0.0))
                d = apply(rot_y(turn), (way, 0.0, 0.0))
                axis = "x" if abs(d[0]) > 0.5 else "z"
                H.joint(out, name, axis, 0.0, round(d[0 if axis == "x" else 2] * LIFT_SLIDE, 4), kind="slide")
                parts.append(name)
            return parts
        out.add(part, leaf, apply(mat, (-I.DOOR_W / 2 + 0.02, 0.0, -0.05)), (0.0, turn, 0.0))
        H.joint(out, part, "y", lo, hi)
        return [part]

    wall_fn = st.get("wall_fn", I.wall_mesh)
    faces = dict(I._WALL_FACE, **st.get("faces", {}))
    fills = dict(FILLS, **st.get("fills", {}))
    open_posts = st.get("open_posts", True)

    def opening_of(kind, window, f=None):
        if window and not kind and hull:
            return st.get("window_below", "window") if f is not None and f < plan.base else \
                st.get("window_kind", "window")
        if kind == "glass":
            return "glass_door"
        if kind == "lift":
            return "lift"
        if kind == "arch":
            return "arch"
        return "door" if kind else "window" if window else "none"

    for f in sorted(want):
        fl = plan.floors[f]
        y, h = fl["y"], fl["height"]
        pre = plan.prefix(f)
        deck = plan.is_deck(f)
        holes, stairs = plan.holes(f), plan.stairs(f)
        # floors
        slab = Mesh()
        for r in plan.rooms_on(f):
            mat = I._floor_mat(st["floor"].get(r.kind, st["floor"]["default"]))
            for c in r.cells:
                if c in holes:
                    continue
                cx, cz = plan.x(c[0]), plan.z(c[1])
                flat_poly([(cx - C / 2, cz - C / 2), (cx + C / 2, cz - C / 2), (cx + C / 2, cz + C / 2),
                           (cx - C / 2, cz + C / 2)], y, mat, cell=C, mesh=slab)
                for side in P.SIDES:  # the slab's edge round a hole
                    if plan.neighbour(c, side) in holes:
                        ex, _, ez = plan.edge(f, c, side)
                        dx, dz = _dir(side)
                        a = (ex - dz * C / 2, ez + dx * C / 2)
                        b = (ex + dz * C / 2, ez - dx * C / 2)
                        slab.poly([(a[0], y - SLAB, a[1]), (b[0], y - SLAB, b[1]), (b[0], y, b[1]), (a[0], y, a[1])],
                                  st.get("slab_edge", "dark_wood"), outward=(ex + dx, y - SLAB / 2, ez + dz))
        out.add(pre + "floor", slab)
        for r in plan.rooms_on(f):
            for c in r.cells:
                if c not in holes:
                    asm.box_collider(out, pre + "floor", (plan.x(c[0]) - C / 2, y - SLAB, plan.z(c[1]) - C / 2),
                                     (plan.x(c[0]) + C / 2, y, plan.z(c[1]) + C / 2))
        # outer walls, with windows and doors (or battlements on a deck, posts round an arcade)
        walls = Mesh()
        posts = set()
        for c, side in (_hull_edges(plan, f) if hull else plan.outer_edges()):
            room = plan.room_at(f, c)
            if room is None:
                continue
            d = door_at.get((f, c, side))
            kind = d.get("kind", "door") if d else None
            ex, _, ez = plan.edge(f, c, side)
            dx, dz = _dir(side)
            if hull and room.kind in P.DECKS:
                if f not in bare and kind not in ("open", "gate"):
                    _rail(walls, (ex - dz * C / 2 - dx * 0.05, ez + dx * C / 2 - dz * 0.05),
                          (ex + dz * C / 2 - dx * 0.05, ez - dx * C / 2 - dz * 0.05), y,
                          st.get("rail", "oak"), st.get("rail_top", "dark_wood"))
                    lo = (min(ex, ex - dx * 0.1) - abs(dz), y, min(ez, ez - dz * 0.1) - abs(dx))
                    hi = (max(ex, ex - dx * 0.1) + abs(dz), y + 1.05, max(ez, ez - dz * 0.1) + abs(dx))
                    asm.box_collider(out, pre + "walls", lo, hi)
                elif kind in ("open", "gate"):
                    doors_meta.append({"part": None, "floor": f, "rooms": [d["rooms"][0], None], "kind": kind,
                                       "pos": [round(ex, 3), round(y, 3), round(ez, 3)], "side": side})
                continue
            if deck and room.kind in P.DECKS:
                if kind not in ("open", "gate"):
                    mat = _edge_matrix(plan, f, c, side, 0.0)
                    if st.get("parapet") == "plain":
                        _plain_parapet(walls, mat, stone, st.get("coping", stone))
                        _box_world(out, pre + "walls", mat, (-1.0, 0.0, 0.0), (1.0, PARAPET_H, T))
                    else:
                        _parapet(walls, mat, stone)
                        _box_world(out, pre + "walls", mat, (-1.0, 0.0, 0.0), (1.0, 1.0, PARAPET))
                continue
            if room.kind in P.OPEN or kind in ("open", "gate"):
                if room.kind in P.OPEN:
                    for t in (-1, 1):
                        posts.add((round(ex + dz * t * C / 2 + dx * T / 2, 3),
                                   round(ez + dx * t * C / 2 + dz * T / 2, 3)))
                if d and kind in ("open", "gate"):
                    doors_meta.append({"part": None, "floor": f, "rooms": [d["rooms"][0], None], "kind": kind,
                                       "pos": [round(ex, 3), round(y, 3), round(ez, 3)], "side": side})
                continue
            mat = _edge_matrix(plan, f, c, side, T)
            leaf = None
            if kind == "secret":
                piece, leaf = _secret_piece(outer[f], h, -1)
            else:
                face = (outer[f], _style_of(st, plan, f, room.kind)) if st.get("two_faced") else outer[f]
                piece, leaf = wall_fn(face, opening_of(kind, (f, c, side) in windows, f), h, st["glass"])
            walls.merge(piece.transformed(mat))
            if leaf is not None:
                n_door += 1
                part = f"{pre}door_{n_door}"
                parts = hinge(part, mat, TURN[side], 0.0, 1.6)  # swings in
                doors_meta.append({"part": parts[0], "parts": parts, "floor": f, "rooms": [d["rooms"][0], None],
                                   "kind": kind, "pos": [round(ex, 3), round(y, 3), round(ez, 3)], "side": side})
            elif kind:
                doors_meta.append({"part": None, "floor": f, "rooms": [d["rooms"][0], None], "kind": kind,
                                   "pos": [round(ex, 3), round(y, 3), round(ez, 3)], "side": side})
            lo = (min(ex, ex + dx * T) - abs(dz), y, min(ez, ez + dz * T) - abs(dx))
            hi = (max(ex, ex + dx * T) + abs(dz), y + h, max(ez, ez + dz * T) + abs(dx))
            if not d:
                asm.box_collider(out, pre + "walls", lo, hi)
        wall_face = "dark_wood" if outer[f] == "timber" else faces[outer[f]]
        if hull:
            for px, pz in _hull_corners(plan, f):
                walls.merge(box(T, h, T, wall_face, center=(px, y + h / 2, pz)))
        elif deck and st.get("parapet") == "plain":
            for sx in (-1, 1):  # the parapet's corners
                for sz in (-1, 1):
                    px = (x1 if sx > 0 else x0) + sx * T / 2
                    pz = (z1 if sz > 0 else z0) + sz * T / 2
                    walls.merge(box(T, PARAPET_H, T, stone, center=(px, y + PARAPET_H / 2, pz)))
                    walls.merge(box(T + 0.1, 0.06, T + 0.1, st.get("coping", stone),
                                    center=(px, y + PARAPET_H + 0.03, pz)))
        elif deck:
            for sx in (-1, 1):  # the battlements' corners
                for sz in (-1, 1):
                    px = (x1 if sx > 0 else x0) + sx * PARAPET / 2
                    pz = (z1 if sz > 0 else z0) + sz * PARAPET / 2
                    walls.merge(box(PARAPET, 1.9, PARAPET, stone, center=(px, y + 0.95, pz)))
        else:
            for sx in (-1, 1):  # corner posts
                for sz in (-1, 1):
                    px = (x1 if sx > 0 else x0) + sx * T / 2
                    pz = (z1 if sz > 0 else z0) + sz * T / 2
                    walls.merge(box(T, h, T, wall_face, center=(px, y + h / 2, pz)))
        post_mat = st.get("post", "oak")
        for px, pz in posts:
            walls.merge(box(0.4, h, 0.4, post_mat, center=(px, y + h / 2, pz)))
            asm.box_collider(out, pre + "walls", (px - 0.2, y, pz - 0.2), (px + 0.2, y + h, pz + 0.2))
        # partitions between rooms, with posts where they meet
        inner_h = h - SLAB
        posts = set()
        for r in plan.rooms_on(f):
            for c in r.cells:
                for side in ("s", "e"):
                    n = plan.neighbour(c, side)
                    other = plan.room_at(f, n)
                    if other is None or other is r:
                        continue
                    if hull and r.kind in P.DECKS and other.kind in P.DECKS:
                        continue   # one open deck
                    d = door_at.get((f, c, side))
                    kind = d.get("kind", "door") if d else None
                    ex, _, ez = plan.edge(f, c, side)
                    dx, dz = _dir(side)
                    if kind != "open" or open_posts:
                        for t in (-1, 1):
                            posts.add((round(ex + dz * t * C / 2, 3), round(ez + dx * t * C / 2, 3)))
                    if kind == "open":
                        continue
                    wstyle = _style_of(st, plan, f, r.kind if r.kind not in P.SECRET else other.kind)
                    if st.get("two_faced") and kind not in ("secret", "bars"):  # each side in its own room's finish
                        wstyle = (wstyle, _style_of(st, plan, f, other.kind))
                    # its front toward c's room, its middle on the edge
                    mat = compose(translate(ex - dx * T / 2, y, ez - dz * T / 2), rot_y(TURN[P.OPPOSITE[side]]))
                    if kind == "secret":
                        piece, leaf = _secret_piece(wstyle, inner_h, -1 if r.kind in P.SECRET else 1)
                    elif kind == "bars":
                        if wstyle in I._WALL_FACE:
                            piece, _ = I.wall_mesh(wstyle, "door", inner_h, st["glass"])
                        else:    # a modern kit's wall (a police station's cells)
                            piece, _ = wall_fn(wstyle, "door", inner_h, st["glass"])
                        leaf = _bars_leaf()
                    else:
                        piece, leaf = wall_fn(wstyle, opening_of(kind, False), inner_h, st["glass"])
                    walls.merge(piece.transformed(mat))
                    parts = []
                    if leaf is not None:
                        n_door += 1
                        parts = hinge(f"{pre}door_{n_door}", mat, TURN[P.OPPOSITE[side]], 0.0, -1.6)
                    if d:
                        doors_meta.append({"part": parts[0] if parts else None, "parts": parts, "floor": f,
                                           "rooms": list(d["rooms"]), "kind": kind,
                                           "pos": [round(ex, 3), round(y, 3), round(ez, 3)], "side": side})
                    else:
                        lo = (min(ex - abs(dz), ex - dx * T / 2), y, min(ez - abs(dx), ez - dz * T / 2))
                        hi = (max(ex + abs(dz), ex + dx * T / 2), y + inner_h, max(ez + abs(dx), ez + dz * T / 2))
                        asm.box_collider(out, pre + "walls", lo, hi)
        for px, pz in posts:
            # a touch proud of the partitions, so its faces never lie in theirs
            walls.merge(box(T + 0.012, inner_h, T + 0.012, st.get("frame", "dark_wood"), center=(px, y + inner_h / 2, pz)))

        out.add(pre + "walls", walls)
        # rails round the holes (not across the way off the stairs)
        rails = Mesh()
        open_edges = set()
        for k in plan.links_from(f - 1):
            open_edges |= {c for c in k.landing}
        for k in plan.links_from(f):
            open_edges |= {c for c in k.approach}
        floor_cells = plan.floor_cells(f) | stairs
        for c in holes:
            for side in P.SIDES:
                n = plan.neighbour(c, side)
                if n in floor_cells and n not in open_edges and n not in holes and \
                        plan.room_at(f, n) is plan.room_at(f, c):  # (a wall stands between rooms)
                    ex, _, ez = plan.edge(f, c, side)
                    dx, dz = _dir(side)
                    ex, ez = ex - dx * 0.05, ez - dz * 0.05
                    _rail(rails, (ex - dz * C / 2, ez + dx * C / 2), (ex + dz * C / 2, ez - dx * C / 2), y,
                          st.get("rail", "oak"), st.get("rail_top", "dark_wood"))
        if rails.tris:
            out.add(pre + "rails", rails)
        # the ceiling: under the storey above (or the attic); none over a deck, but
        # its covered rooms (a stair head) have a flat roof
        ceil, lid = Mesh(), Mesh()
        above = plan.holes(f + 1) if f < top else set()
        under = "plaster" if st["ceiling"] == "plaster" else "planks"
        yc = y + h - SLAB
        for r in plan.rooms_on(f):
            if r.kind in P.DECKS:
                continue
            mat = st.get("ceiling_by", {}).get(r.kind, st.get("ceiling_mat", under))
            light = st.get("light_by", {}).get(r.kind, st.get("light"))
            lamp = st.get("lamp_by", {}).get(r.kind, st.get("lamp", "light_panel"))
            for c in r.cells:
                if c in above:
                    continue
                cx, cz = plan.x(c[0]), plan.z(c[1])
                flat_poly([(cx - C / 2, cz - C / 2), (cx + C / 2, cz - C / 2), (cx + C / 2, cz + C / 2),
                           (cx - C / 2, cz + C / 2)], yc, mat, cell=C, up=False, mesh=ceil)
                if st["ceiling"] == "beamed":
                    ceil.merge(box(C, 0.2, 0.18, "dark_wood", center=(cx, yc - 0.1, cz)))
                if light == "panels" and (c[0] + c[1]) % 2 == 0:
                    ceil.merge(box(0.6, 0.03, 1.2, lamp, center=(cx, yc - 0.015, cz)))
                elif light == "strips" and r.kind not in P.DECKS:  # a line of light down the middle of each cell
                    ceil.merge(box(0.12, 0.04, C, lamp, center=(cx, yc - 0.02, cz)) if c[0] % 2 else
                               box(C, 0.04, 0.12, lamp, center=(cx, yc - 0.02, cz)))
                if deck and not (hull and plan.room_at(f + 1, c) is not None):
                    # one slab per cell, overhanging only the outer edges (neighbours meet
                    # edge to edge) and clear of the ceiling under it
                    ex = [0.0 if (c[0] + dx, c[1]) in r.cells else 0.01 for dx in (-1, 1)]
                    ez = [0.0 if (c[0], c[1] + dz) in r.cells else 0.01 for dz in (-1, 1)]
                    lo, hi = yc + 0.006, y + h + 0.13
                    lid.merge(box(C + ex[0] + ex[1], hi - lo, C + ez[0] + ez[1], st.get("roof_slab", "roof_tar"),
                                  center=(cx + (ex[1] - ex[0]) / 2, (lo + hi) / 2, cz + (ez[1] - ez[0]) / 2)))
            if light == "pendant" and r.cells:
                i0, j0, i1, j1 = r.rect
                cx, cz = (plan.x(i0) + plan.x(i1 - 1)) / 2, (plan.z(j0) + plan.z(j1 - 1)) / 2
                ceil.merge(cylinder(0.01, 0.01, 0.5, "metal", 4, "y", (cx, yc - 0.25, cz)))
                ceil.merge(cylinder(0.08, 0.22, 0.22, st.get("shade", "white_paint"), 10, "y", (cx, yc - 0.6, cz)))
                ceil.merge(sphere(0.07, lamp, 4, 6, (cx, yc - 0.68, cz)))
        if ceil.tris:
            out.add(pre + "ceiling", ceil)
        if lid.tris:
            out.add("roof" + ("_" + pre[:-1] if pre else ""), lid)
            for r in plan.rooms_on(f):
                if r.kind not in P.DECKS and not (hull and all(plan.room_at(f + 1, c) for c in r.cells)):
                    i0, j0, i1, j1 = r.rect
                    asm.box_collider(out, "roof_" + pre[:-1], (plan.x(i0) - C / 2, y + h - SLAB, plan.z(j0) - C / 2),
                                     (plan.x(i1 - 1) + C / 2, y + h + 0.13, plan.z(j1 - 1) + C / 2))
        # the ways up
        for n_link, k in enumerate(plan.links_from(f)):
            sname = f"{pre}stairs" if n_link == 0 else f"{pre}stairs_{n_link + 1}"
            if k.kind == "straight":
                mid = ((plan.x(k.cells[0][0]) + plan.x(k.cells[-1][0])) / 2,
                       (plan.z(k.cells[0][1]) + plan.z(k.cells[-1][1])) / 2)
                flight = st["straight_fn"](h, len(k.cells)) if st.get("straight_fn") else \
                    I.stairs("straight", seed, h)
                asm.place(out, flight, (mid[0], y, mid[1]), RISE[k.exit], sname)
            elif k.kind == "spiral":
                xs = [plan.x(c[0]) for c in k.cells]
                zs = [plan.z(c[1]) for c in k.cells]
                cx, cz = sum(xs) / 4, sum(zs) / 4
                out.add(sname, spiral_mesh(h, k.entry, k.exit, tread=st.get("tread", "planks")),
                        (cx, y, cz))
            elif k.kind == "switchback":
                out.add(sname, switchback_mesh(plan, k, h, st.get("tread", "planks"), st.get("frame", "dark_wood")))
            else:
                ex, _, ez = plan.edge(f, k.cells[0], k.exit)
                asm.place(out, I.stairs("ladder", seed, h), (ex, y, ez), RISE[k.exit],
                          f"{pre}ladder" if n_link == 0 else f"{pre}ladder_{n_link + 1}")
        # furniture
        for r in plan.rooms_on(f):
            got = furnish(plan, r, seed, spots, st["layout"], fills) if furnished else None
            own = {}
            if got is not None:
                scene, turn, centre, own = got
                if scene.parts:
                    asm.place(out, scene, (centre[0], y, centre[1]), turn, f"{pre}room{r.id}")
            i0, j0, i1, j1 = r.rect
            rooms_meta.append({"id": r.id, "floor": f, "level": plan.level(f), "kind": r.kind,
                               "rect": [round(plan.x(i0) - C / 2, 3), round(plan.z(j0) - C / 2, 3),
                                        round(plan.x(i1 - 1) + C / 2, 3), round(plan.z(j1 - 1) + C / 2, 3)],
                               "y": y, "spots": own})
    if roof and top in want and not plan.is_deck(top):
        rf = Mesh()
        yt = plan.floors[top]["y"] + plan.floors[top]["height"]
        mat = extras.get("roof") if extras and extras.get("roof") else rng.pick(st["roofs"])
        hip = (extras or {}).get("roof_shape") == "hip"
        ridge = "x" if (x1 - x0) >= (z1 - z0) else "z"
        rise = min(x1 - x0, z1 - z0) * 0.45
        M._roof(rf, x0 - T, z0 - T, x1 + T, z1 + T, yt, rise, mat, rng.pick(st["gable"]), ridge=ridge, hip=hip)
        out.add("roof", rf)
    if extras and extras.get("sign") and plan.base in want:
        d = next((d for d in plan.doors if d["rooms"][1] is None), None)
        if d and d["side"] == "s":
            ex, _, ez = plan.edge(plan.base, tuple(d["cell"]), "s")
            sign = M.hanging_sign(extras["sign"], ex + 1.0, 2.6, ez + T)
            out.add("sign", sign)
    lifts = _lifts(out, plan, want, doors_meta, st)
    front = next((d for d in plan.doors if d["rooms"][1] is None), None)
    if front is not None:
        ex, ey, ez = plan.edge(front["floor"], tuple(front["cell"]), front["side"])
        dx, dz = _dir(front["side"])
        spots["entrance"] = [[round(ex + dx * 1.5, 3), ey, round(ez + dz * 1.5, 3),
                              round(math.atan2(-dx, -dz), 4)]]
    out.meta.update(plan=plan.to_dict(), spots=spots, rooms=rooms_meta, doors=doors_meta,
                    floors=[{"index": f, "level": plan.level(f), "y": fl["y"], "height": fl["height"],
                             "prefix": plan.prefix(f), "deck": plan.is_deck(f)}
                            for f, fl in enumerate(plan.floors)],
                    links=[dict(k.to_dict(), bottom=[list(plan.centre(k.floor, c)) for c in k.approach],
                                top=[list(plan.centre(k.floor + 1, c)) for c in k.landing]) for k in plan.links],
                    built=sorted(want), lifts=lifts)
    _to_layout(out, st["layout"])
    return out


def switchback_mesh(plan, k, height, tread="planks", wall="dark_wood"):
    """A switchback link's stairs (world coordinates): up the column of its
    approach cell, away from the entry side, onto a half landing across the
    far row, and back up the other column to the landing cell; a wall
    between the two flights."""
    xs = [plan.x(c[0]) for c in k.cells]
    zs = [plan.z(c[1]) for c in k.cells]
    centre = ((min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2)
    turn = TURN[k.entry]
    along = len({c[1] if k.entry in "ns" else c[0] for c in k.cells})
    ln = along * C                               # the block's depth (front at +ln / 2)
    ax, _ = _local(turn, centre, plan.x(k.approach[0][0]), plan.z(k.approach[0][1]))
    side = 1.0 if ax > 0 else -1.0               # the first flight's column: x = side * C / 2
    y = plan.floors[k.floor]["y"]
    half = height / 2
    n = max(2, round(half / 0.17))
    run = ln - C
    step = run / n
    rise = half / n
    loc = Mesh()
    width = C - T / 2 - 0.06                     # between the wall and the middle wall
    for f_, x in ((0, side * C / 2), (1, -side * C / 2)):
        for i in range(n):
            top = (i + 1) * rise + f_ * half
            if f_ == 0:
                z0, z1 = ln / 2 - (i + 1) * step, ln / 2 - i * step
            else:
                z0, z1 = -ln / 2 + C + i * step, -ln / 2 + C + (i + 1) * step
            bottom = max(0.0, top - 0.32) if f_ == 0 else top - 0.32
            loc.merge(box(width, top - bottom, z1 - z0, tread, center=(x - side * 0.0, (top + bottom) / 2,
                                                                         (z0 + z1) / 2)))
    loc.merge(box(2 * C - T, 0.3, C - T / 2, tread, center=(0.0, half - 0.15, -ln / 2 + C / 2 + T / 4)))
    loc.merge(box(0.12, height - SLAB, run, wall, center=(0.0, (height - SLAB) / 2, C / 2)))
    m = Mesh()
    mat = compose(translate(centre[0], y, centre[1]), rot_y(turn))
    m.merge(loc.transformed(mat))
    return m


def _lift_car(st):
    """A lift car, its floor's top at y = 0, its open front toward +z."""
    m = Mesh()
    w = C - T - 0.1
    wall = st.get("lift_wall", "steel")
    m.merge(box(w, 0.12, w, {"top": st.get("lift_floor", "tile_dark"), "default": wall}, center=(0.0, -0.06, 0.0)))
    for x in (-1, 1):
        m.merge(box(0.05, 2.4, w, wall, center=(x * (w / 2 - 0.025), 1.2, 0.0)))
    m.merge(box(w, 2.4, 0.05, st.get("lift_back", "mirror"), center=(0.0, 1.2, -w / 2 + 0.025)))
    m.merge(box(w, 0.08, w, wall, center=(0.0, 2.44, 0.0)))
    m.merge(box(0.6, 0.02, 0.6, st.get("lamp", "light_panel"), center=(0.0, 2.39, 0.0)))
    m.merge(box(0.03, 0.04, w - 0.3, wall, center=(w / 2 - 0.08, 0.95, 0.0)))  # a hand rail
    m.merge(box(0.02, 0.5, 0.25, st.get("lift_panel", "lift_panel"), center=(-w / 2 + 0.06, 1.25, w / 2 - 0.25)))
    return m


LIFT_ROOMS = {"lift", "shaft"}   # a lift's shaft: "lift" where it stops (a door), "shaft" where it passes


def _lift_runs(plan):
    """Each lift shaft as (cell, first storey, last storey, the storeys it stops at):
    a run of lift (or shaft) rooms on the same cell (the one by its doors), its first storey with a
    floor and the rest voids. Shafts can stack (a low-rise and a high-rise
    lift on the same cell), so the run ends where a floor comes back."""
    runs, seen = [], set()
    n = len(plan.floors)
    doors = set()   # the cells by a lift door: a car stands in each shaft's one
    for d in plan.doors:
        if d.get("kind") == "lift":
            doors.add(tuple(d["cell"]))
            doors.add(plan.neighbour(tuple(d["cell"]), d["side"]))
    for f in range(n):
        for r in plan.rooms_on(f):
            if r.kind not in LIFT_ROOMS:
                continue
            for c in r.cells:
                if c not in doors or (f, c) in seen or (f > 0 and c in plan.voids.get(f, ()) and
                                      _lift_room(plan, f - 1, c)):
                    continue
                g = f
                while g + 1 < n and c in plan.voids.get(g + 1, ()) and _lift_room(plan, g + 1, c):
                    g += 1
                for q in range(f, g + 1):
                    seen.add((q, c))
                stops = [q for q in range(f, g + 1) if plan.room_at(q, c).kind == "lift"]
                runs.append((c, f, g, stops))
    return runs


def _lift_room(plan, f, c):
    r = plan.room_at(f, c)
    return r is not None and r.kind in LIFT_ROOMS


def _lifts(out, plan, want, doors_meta, st):
    """A car in each lift shaft (see _lift_runs) whose storeys are built,
    sliding up and down (joint "y", from its lowest stop to its highest);
    meta for each: its car, where it is, the height of each stop, the door
    parts at each built stop, the storeys it serves and "base", the height
    the car is built at (the joint moves it from there: to stop at y, pose
    it at y - base)."""
    lifts = []
    number = 0
    for c0, f0, f1, stop_floors in _lift_runs(plan):
        # the door at a stop: on a lift room's edge, toward the cell the room opens on
        found = None
        for f in stop_floors:
            r = plan.room_at(f, c0)
            for d in plan.doors_on(f):
                if d.get("kind") != "lift" or r.id not in d["rooms"]:
                    continue
                cell, side = tuple(d["cell"]), d["side"]
                if cell == c0 or plan.neighbour(cell, side) == c0:
                    found = d
                    break
            if found:
                break
        if found is None or not stop_floors:
            continue
        number += 1
        c, side = tuple(found["cell"]), found["side"]
        shaft = plan.neighbour(c, side)
        if shaft != c0:
            c, side, shaft = shaft, P.OPPOSITE[side], c
        if not want & set(range(f0, f1 + 1)):
            continue
        out_side = P.OPPOSITE[side]          # the car's front, toward the door
        cx, cz = plan.x(shaft[0]), plan.z(shaft[1])
        dx, dz = _dir(out_side)
        cx, cz = cx - dx * 0.05, cz - dz * 0.05
        stops = [plan.floors[f]["y"] for f in stop_floors]
        # the car waits at the lowest stop that is built (its joint is the height above that)
        here = min(stop_floors, key=lambda f: (f not in want, abs(f - min(want))))
        y0 = plan.floors[here]["y"]
        part = f"lift_{number}_car"
        out.add(part, _lift_car(st), (cx, y0, cz), (0.0, TURN[out_side], 0.0))
        H.joint(out, part, "y", round(min(stops) - y0, 3), round(max(stops) - y0, 3), kind="slide")
        ex, _, ez = plan.edge(f0, c, side)
        at = {}
        for dm in doors_meta:
            if dm.get("kind") == "lift" and dm["floor"] in stop_floors and \
                    abs(dm["pos"][0] - ex) < 1e-3 and abs(dm["pos"][2] - ez) < 1e-3:
                at[str(dm["floor"])] = dm["parts"]
        lifts.append({"car": part, "pos": [round(cx, 3), round(cz, 3)], "stops": stops, "doors": at,
                      "front": out_side, "floors": stop_floors, "base": y0})
    return lifts


def _to_layout(model, layout_name):
    """Swap, in place, any material the layout lacks for its closest stand-in."""
    meshes = {id(p.mesh): p.mesh for p in model.parts.values()}
    mats = {t[6] for m in meshes.values() for t in m.tris}
    mapping = asm.material_map(mats, layout_name)
    for m in meshes.values():
        if any(mapping[t[6]] != t[6] for t in m.tris):
            m.tris = [t[:6] + (mapping[t[6]],) for t in m.tris]


def cutaway(model, level):
    """A copy of a walkable building without the storeys above `level` (0 the
    ground floor, -1 the first basement), the roof or that storey's ceiling:
    for looking down into it. Parts named "roof..." go too, and parts of
    buildings placed in a scene ("keep/f2_walls") count."""
    from ..views import without_parts
    floors = model.meta.get("floors", [])
    above = {fl["prefix"] for fl in floors if fl["level"] > level}
    ceiling = {fl["prefix"] + "ceiling" for fl in floors if fl["level"] == level}
    drop = [n for n in model.parts
            if any(seg.startswith("roof") or seg in ceiling or any(seg.startswith(p) for p in above)
                   for seg in n.split("/"))]
    return without_parts(model, drop)


# --------------------------------------------------------------------------- assets

def plan_for(style, variant, seed=0, floors=0, cols=0, rows=0):
    """The plan a walkable building of this style and variant is built from."""
    prog = PROGRAMS[style][variant]
    return P.generate(prog, seed, f"{style}_{variant}", cols, rows, floors, prog.get("tries", 40))


def medieval(variant="cottage", seed=0, floors=0, furnished=True, cutaway_floor=-1):
    """A walkable medieval building (see the module docstring), front door toward +z."""
    prog = PROGRAMS["medieval"][variant]
    p = plan_for("medieval", variant, seed, floors)
    m = build(p, "medieval", seed, furnished=furnished, name=f"walkable_medieval_{variant}_{seed}",
              extras={"sign": prog.get("sign"), "roof_shape": prog.get("roof"),
                      "roof": "slate" if variant in ("watch_tower", "chapel") else None})
    m.meta["variant"] = variant
    _mill_works(m, p, prog)
    return cutaway(m, cutaway_floor) if cutaway_floor >= 0 else m


def _mill_works(m, plan, prog):
    """A windmill's sails on the front gable, a watermill's wheel in a race along its right side."""
    x0, z0, x1, z1 = plan.extent
    top = plan.floors[-1]
    yt = top["y"] + top["height"]
    if prog.get("sails"):
        rise = min(x1 - x0, z1 - z0) * 0.45
        hub = Mesh()
        hub.merge(box(0.5, 0.5, 1.2, "dark_wood", center=(0.0, yt + rise * 0.45, z1 + T + 0.3)))
        m.add("roof_axle", hub)
        m.add("roof_sails", M.windmill_sails(), (0.0, yt + rise * 0.45, z1 + T + 0.95))
        H.joint(m, "roof_sails", "z", 0.0, 2 * math.pi, spin=math.pi / 2)
    if prog.get("wheel"):
        race = Mesh()
        a, b = x1 + T, x1 + T + 2.4
        H.walls(race, b, z0 - 1.0, b + 0.4, z1 + 1.0, 0.0, 0.6, "fieldstone", 1.0)
        H.floor_slab(race, a, z0 - 1.0, b, z1 + 1.0, -0.6, -0.3, "fieldstone", "water", 1.0)
        race.merge(cylinder(0.12, 0.12, 2.6, "iron", 8, "x", (a + 0.9, 2.0, 0.0)))
        m.add("race", race)
        m.add("wheel", M.water_wheel(), (a + 1.2, 2.0, 0.0))
        H.joint(m, "wheel", "x", 0.0, 2 * math.pi, spin=-2 * math.pi / M.WHEEL_PADDLES)


def _clips(variant, seed, **params):
    from .dungeon import _joint_frames
    return _joint_frames(medieval(variant, seed, **params))


register("walkable", "medieval", medieval, list(PROGRAMS["medieval"]), ("walkable", "building", "medieval", "interior"),
         "rustic", clips=_clips,
         params={"floors": Param(0, 0, 6, "storeys (0: the building's own)"),
                 "furnished": Param(True, doc="put the furniture in"),
                 "cutaway_floor": Param(-1, -1, 6, "leave out what is above this storey (-1: the whole building)")})
