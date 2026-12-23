"""The food kit: things to eat and drink and the kitchen they come from,
for cooking, survival, farming and restaurant games. Produce (fruit, veg,
mushrooms, cheese and eggs), the bakery (loaves, a baguette, rolls, a
croissant, cakes, cupcakes, donuts, a pie, cookies and a pretzel), meals
cooked to order (`cooked` is raw, cooked or burnt, and changes both the
look and what eating it does), drinks (some steaming) and the kitchen (plates and
bowls, pans and pots, a kettle, a stove whose oven opens, a fridge whose
door swings, a pantry shelf, a market stall and a laid table).

Everything to eat or drink has meta["nutrition"]: hunger and thirst it
restores (0..100), health (negative when it makes you ill), stamina, the
chance it makes you sick and how many days it keeps.

On the "pantry" atlas.
"""

import math

from .. import assembly as asm
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, prism, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import floor, meta_size, torus

LAYOUT = "pantry"
TAU = N.TAU
COOKED = ["raw", "cooked", "burnt"]


def _rng(*key):
    return N.rng_for("food", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _nutrition(m, hunger=0, thirst=0, health=0, stamina=0, sick=0.0, keeps=7):
    m.meta["nutrition"] = {"hunger": hunger, "thirst": thirst, "health": health, "stamina": stamina,
                           "sick": sick, "keeps_days": keeps}


def _ring(r, y, k, phase=0.0):
    return [(math.cos(phase + TAU * i / k) * r, y, math.sin(phase + TAU * i / k) * r) for i in range(k)]


def _arc(r, a0, a1, k, y=0.0):
    return [(math.cos(a0 + (a1 - a0) * i / (k - 1)) * r, y, math.sin(a0 + (a1 - a0) * i / (k - 1)) * r)
            for i in range(k)]


def _leaf(mat, length, width, at, turn=0.0, tilt=0.5):
    """A flat little leaf (a calyx point, a herb) lying out from `at`."""
    leaf = Mesh()
    pts = [(0.0, 0.0, 0.0), (width / 2, 0.0, length * 0.4), (0.0, 0.0, length), (-width / 2, 0.0, length * 0.4)]
    leaf.poly(pts, mat, outward=(0.0, -1.0, length * 0.4))
    leaf.poly(pts, mat, outward=(0.0, 1.0, length * 0.4))
    return leaf.transformed(translate(*at), rot_y(turn), rot_x(-tilt))


def _calyx(mat, r, y, k=5, length=None, tilt=0.3):
    out = Mesh()
    for i in range(k):
        out.merge(_leaf(mat, length or r * 1.2, r * 0.5, (0.0, y, 0.0), TAU * i / k, tilt))
    return out


def _stalk(y, h=0.02, r=0.004, mat="dark_wood", lean=0.004):
    return N.limb([(0.0, y - 0.004, 0.0), (lean, y + h * 0.6, 0.0), (lean * 2.5, y + h, 0.0)], [r, r * 0.9, r * 0.8],
                  mat, 5)


# --------------------------------------------------------------------------- produce

# hunger, keeps (days), size (m, for the texture scale)
PRODUCE = {
    "apple": (12, 30, 0.08), "pear": (12, 20, 0.1), "orange": (12, 30, 0.08), "lemon": (3, 30, 0.08),
    "banana": (14, 7, 0.18), "grapes": (10, 7, 0.16), "strawberry": (3, 4, 0.04), "watermelon": (40, 14, 0.36),
    "melon_slice": (8, 2, 0.24), "carrot": (8, 30, 0.18), "potato": (6, 60, 0.1), "onion": (4, 60, 0.08),
    "tomato": (6, 10, 0.08), "cabbage": (14, 30, 0.2), "corn": (14, 10, 0.22), "eggplant": (8, 10, 0.2),
    "chili": (2, 14, 0.08), "broccoli": (8, 7, 0.16), "pumpkin": (30, 60, 0.4), "mushroom": (4, 5, 0.08),
    "cheese": (20, 60, 0.16), "egg": (8, 21, 0.06),
}


def produce(variant="apple", seed=0):
    """Fruit, vegetables, a mushroom, a wedge of cheese and an egg, each on
    y = 0 at about life size. meta["nutrition"] (eat it raw)."""
    rng = _rng("produce", variant, seed)
    hunger, keeps, size = PRODUCE[variant]
    k = rng.uniform(0.9, 1.12)
    m = _model(f"food_{variant}_{seed}", "food", food=variant, group="produce")
    b = Mesh()
    with uv_density(1.0 / size):
        if variant == "apple":
            r = 0.04 * k
            b.merge(S.lathe([(0.004, 0.003), (r * 0.7, 0.008), (r, r * 0.8), (r * 0.9, r * 1.55), (r * 0.45, r * 1.72),
                             (0.003, r * 1.66)], 12, "apple"))
            b.merge(_stalk(r * 1.6))
            b.merge(_leaf("leaves", 0.03, 0.014, (0.004, r * 1.75, 0.0), 0.4, 0.2))
        elif variant == "pear":
            r = 0.04 * k
            b.merge(S.lathe([(0.004, 0.0), (r * 0.8, 0.01), (r, r * 0.9), (r * 0.6, r * 1.9), (r * 0.45, r * 2.4),
                             (0.004, r * 2.55)], 12, "pear_skin"))
            b.merge(_stalk(r * 2.5, 0.025))
        elif variant == "orange":
            r = 0.04 * k
            b.merge(sphere(r, "orange_peel", 6, 12, (0.0, r * 0.95, 0.0), (1.0, 0.95, 1.0)))
            b.merge(_calyx("leaves", 0.006, r * 1.88, 5, tilt=0.1))
        elif variant == "lemon":
            r = 0.032 * k
            b.merge(sphere(r, "lemon_peel", 6, 10, (0.0, r * 0.95, 0.0), (1.4, 0.95, 1.0)))
            for s in (-1, 1):
                b.merge(cylinder(r * 0.3, 0.003, r * 0.4, "lemon_peel", 6, "x", (s * r * 1.5, r * 0.95, 0.0)))
        elif variant == "banana":
            pts = [(math.sin(a) * 0.1 * k, 0.02 + (1 - math.cos(a)) * 0.07 * k, 0.0)
                   for a in [-0.9 + 1.8 * i / 6 for i in range(7)]]
            b.merge(N.limb(pts, [0.006, 0.014, 0.018, 0.019, 0.018, 0.014, 0.007], "banana_peel", 5))
            b.merge(N.limb([pts[-1], (pts[-1][0] + 0.012, pts[-1][1] + 0.012, 0.0)], [0.005, 0.004], "dark_wood", 4))
        elif variant == "grapes":
            for i in range(26):
                yy = 0.15 * (1 - i / 26)
                rad = 0.012 + 0.04 * (yy / 0.15)
                a = rng.uniform(0, TAU)
                b.merge(sphere(0.011, "grape_skin", 4, 6, (math.cos(a) * rad * rng.random(), yy + 0.012,
                                                            math.sin(a) * rad * rng.random())))
            b.merge(N.limb([(0.0, 0.03, 0.0), (0.0, 0.17, 0.0), (0.02, 0.19, 0.0)], [0.003, 0.003, 0.0025],
                           "dark_wood", 4))
        elif variant == "strawberry":
            r = 0.016 * k
            b.merge(S.lathe([(0.002, 0.0), (r * 0.6, r * 0.6), (r, r * 1.6), (r * 0.8, r * 2.1), (0.002, r * 2.2)],
                            10, "strawberry_skin"))
            b.merge(_calyx("leaves", r * 0.9, r * 2.15, 6, tilt=0.1))
        elif variant == "watermelon":
            r = 0.16 * k
            b.merge(sphere(r, "melon_rind", 7, 12, (0.0, r * 0.82, 0.0), (1.0, 0.82, 1.3)))
        elif variant == "melon_slice":
            R = 0.13 * k
            arc = _arc(R, math.pi * 0.25, math.pi * 0.75, 9)
            pts = [(0.0, 0.0)] + [(x, z - R * 0.5) for x, _, z in arc]
            b.merge(prism(pts, 0.0, 0.022, {"top": "melon_flesh", "side": "melon_flesh", "bottom": "melon_flesh"},
                          bottom=True))
            b.merge(N.limb([(x, 0.011, z - R * 0.5) for x, _, z in arc], [0.012] * len(arc), "melon_rind", 5))
            m.meta["shape"] = "wedge"
        elif variant == "carrot":
            L = 0.17 * k
            b.merge(cylinder(0.018, 0.002, L, "carrot_skin", 8, "z", (0.0, 0.018, 0.0)))
            for i in range(4):
                a = -0.6 + 0.4 * i
                b.merge(N.limb([(0.0, 0.018, -L / 2), (math.sin(a) * 0.02, 0.03, -L / 2 - 0.05),
                                (math.sin(a) * 0.045, 0.04, -L / 2 - 0.1)], [0.003, 0.002, 0.0015], "leaves", 3))
        elif variant == "potato":
            b.merge(N.blob((0.0, 0.03, 0.0), 0.04 * k, "potato_skin", rng, (1.3, 0.75, 1.0), 0.15, 5, 8))
        elif variant == "onion":
            r = 0.036 * k
            b.merge(S.lathe([(0.004, 0.0), (r * 0.8, r * 0.3), (r, r), (r * 0.6, r * 1.7), (0.006, r * 2.3),
                             (0.002, r * 2.5)], 10, "onion_skin"))
        elif variant == "tomato":
            r = 0.035 * k
            b.merge(sphere(r, "tomato_skin", 6, 12, (0.0, r * 0.8, 0.0), (1.0, 0.8, 1.0)))
            b.merge(_calyx("leaves", r * 0.6, r * 1.58, 5, tilt=0.0))
            b.merge(_stalk(r * 1.6, 0.01, 0.003, "leaves"))
        elif variant == "cabbage":
            r = 0.09 * k
            b.merge(sphere(r * 0.85, "cabbage_leaf", 6, 10, (0.0, r * 0.85, 0.0)))
            for i in range(6):
                a = TAU * i / 6 + rng.uniform(-0.2, 0.2)
                leaf = sphere(r * 0.7, "cabbage_leaf", 4, 6, (0.0, 0.0, 0.0), (1.0, 0.25, 1.0), hemisphere=True)
                b.merge(leaf.transformed(translate(math.cos(a) * r * 0.55, r * 0.5, math.sin(a) * r * 0.55),
                                         rot_y(-a), rot_z(1.1)))
        elif variant == "corn":
            L = 0.2 * k
            b.merge(cylinder(0.025, 0.016, L, "corn_kernels", 10, "z", (0.0, 0.026, 0.0)))
            for i in range(3):
                a = -0.8 + 0.8 * i
                b.merge(_leaf("cabbage_leaf", L * 0.9, 0.04, (math.sin(a) * 0.02, 0.02, -L / 2), a, -0.15))
        elif variant == "eggplant":
            L = 0.2 * k
            body = S.lathe([(0.003, 0.0), (0.04, 0.03), (0.045, 0.08), (0.03, 0.15), (0.02, L * 0.95), (0.004, L)], 10,
                           "eggplant_skin")
            b.merge(body.transformed(translate(0.0, 0.045, 0.0), rot_z(-math.pi / 2)))
            b.merge(_calyx("leaves", 0.02, 0.0, 5, 0.035, 0.9).transformed(translate(L * 0.88, 0.045, 0.0),
                                                                            rot_z(-math.pi / 2)))
            b.merge(cylinder(0.006, 0.005, 0.03, "leaves", 5, "x", (L + 0.01, 0.045, 0.0)))
        elif variant == "chili":
            pts = [(-0.04, 0.01, 0.0), (-0.01, 0.009, 0.006), (0.02, 0.008, 0.0), (0.04, 0.012, -0.012),
                   (0.05, 0.02, -0.02)]
            b.merge(N.limb(pts, [0.009, 0.009, 0.007, 0.004, 0.001], "chili_skin", 6))
            b.merge(N.limb([(-0.04, 0.01, 0.0), (-0.052, 0.016, 0.0)], [0.003, 0.0025], "leaves", 4))
        elif variant == "broccoli":
            b.merge(cylinder(0.02, 0.014, 0.08, "cabbage_leaf", 6, "y", (0.0, 0.04, 0.0)))
            for i in range(7):
                a = TAU * i / 7
                rr = 0.035 if i else 0.0
                b.merge(N.blob((math.cos(a) * rr, 0.1 - rr * 0.4, math.sin(a) * rr), 0.035, "broccoli", rng,
                               (1.0, 0.8, 1.0), 0.25))
            b.merge(N.blob((0.0, 0.11, 0.0), 0.04, "broccoli", rng, (1.0, 0.8, 1.0), 0.25))
        elif variant == "pumpkin":
            r = 0.18 * k
            for i in range(8):
                a = TAU * i / 8
                b.merge(sphere(r * 0.55, "pumpkin", 5, 8, (math.cos(a) * r * 0.45, r * 0.62, math.sin(a) * r * 0.45),
                               (0.9, 1.15, 0.9)))
            b.merge(N.limb([(0.0, r * 1.2, 0.0), (0.01, r * 1.4, 0.0), (0.03, r * 1.5, 0.0)], [0.018, 0.014, 0.012],
                           "leaves", 5))
        elif variant == "mushroom":
            r = 0.035 * k
            cap = rng.pick(["mushroom_red", "mushroom_brown"])
            b.merge(cylinder(0.01, 0.008, 0.04, "bread_crumb", 8, "y", (0.0, 0.02, 0.0)))
            b.merge(S.lathe([(0.006, 0.035), (r, 0.035), (r * 0.9, 0.05), (r * 0.5, 0.065), (0.002, 0.07)], 12, cap))
        elif variant == "cheese":
            pts = [(0.0, -0.02), (0.14, -0.05), (0.14, 0.05), (0.0, 0.02)]
            b.merge(prism([(x * k - 0.07, z) for x, z in pts], 0.0, 0.07 * k,
                          {"top": "cheese", "side": "cheese", "bottom": "cheese"}, bottom=True))
            m.meta["shape"] = "wedge"
        elif variant == "egg":
            b.merge(sphere(0.022 * k, "egg_shell", 6, 10, (0.0, 0.03 * k, 0.0), (1.0, 1.35, 1.0)))
        else:
            raise ValueError(variant)
    m.add("body", floor(b, 0.0))
    _nutrition(m, hunger, thirst=6 if variant in ("watermelon", "melon_slice", "orange", "grapes") else 0,
               health=2 if variant not in ("lemon", "chili", "potato") else 0,
               stamina=-2 if variant == "chili" else 0, sick=0.1 if variant == "egg" else 0.0, keeps=keeps)
    return meta_size(m)


# --------------------------------------------------------------------------- bakery

BAKERY = ["loaf", "baguette", "roll", "croissant", "layer_cake", "cake_slice", "cupcake", "donut", "pie", "cookie",
          "pretzel"]

BAKE_FOOD = {"loaf": (40, 5), "baguette": (35, 2), "roll": (12, 3), "croissant": (16, 2), "layer_cake": (80, 4),
             "cake_slice": (14, 3), "cupcake": (10, 3), "donut": (10, 2), "pie": (60, 4), "cookie": (5, 10),
             "pretzel": (12, 3)}


def bakery(variant="loaf", seed=0):
    """Breads, cakes and pastries on y = 0. The layer cake's candles burn."""
    rng = _rng("bakery", variant, seed)
    m = _model(f"food_{variant}_{seed}", "food", food=variant, group="bakery")
    b = Mesh()
    with uv_density(6.0):
        if variant == "loaf":
            b.merge(box(0.24, 0.07, 0.12, {"default": "bread_crust", "bottom": "bread_crust"}, center=(0.0, 0.035, 0.0)))
            top = sphere(0.12, "bread_crust", 4, 10, (0.0, 0.07, 0.0), (1.0, 0.45, 0.5), hemisphere=True)
            b.merge(top)
            for x in (-0.06, 0.0, 0.06):
                b.merge(box(0.012, 0.003, 0.07, "bread_crumb").transformed(translate(x, 0.121 - abs(x) * 0.25, 0.0),
                                                                            rot_y(0.3)))
        elif variant == "baguette":
            pts = [(-0.3 + 0.6 * i / 6, 0.028, 0.0) for i in range(7)]
            b.merge(N.limb(pts, [0.01, 0.026, 0.03, 0.03, 0.03, 0.026, 0.01], "bread_crust", 7))
            for i in range(4):
                b.merge(box(0.05, 0.003, 0.01, "bread_crumb").transformed(translate(-0.15 + 0.1 * i, 0.056, 0.0),
                                                                           rot_y(0.5)))
        elif variant == "roll":
            b.merge(sphere(0.045, "burger_bun", 5, 10, (0.0, 0.0, 0.0), (1.0, 0.7, 1.0), hemisphere=True))
        elif variant == "croissant":
            pts = [(math.cos(a) * 0.06, 0.022, math.sin(a) * 0.06) for a in [math.pi * (0.15 + 0.7 * i / 6)
                                                                              for i in range(7)]]
            b.merge(N.limb(pts, [0.006, 0.016, 0.022, 0.026, 0.022, 0.016, 0.006], "pastry_flaky", 7))
        elif variant == "layer_cake":
            R = 0.12
            b.merge(cylinder(R, R, 0.05, "cake_sponge", 16, "y", (0.0, 0.025, 0.0),
                             cap_mats=("cake_sponge", "frosting_white")))
            b.merge(cylinder(R, R, 0.012, "frosting_pink", 16, "y", (0.0, 0.056, 0.0)))
            b.merge(cylinder(R, R, 0.05, "cake_sponge", 16, "y", (0.0, 0.087, 0.0),
                             cap_mats=("cake_sponge", "frosting_pink")))
            b.merge(torus(R, 0.01, "frosting_white", 16, 4, 0.112))
            flames = Mesh()
            for x, z in _ring_xz(R * 0.6, 5):
                b.merge(cylinder(0.004, 0.004, 0.05, "paint_blue", 5, "y", (x, 0.137, z)))
                flames.merge(sphere(0.006, "fire", 3, 5, (x, 0.168, z), (1.0, 1.8, 1.0)))
            m.add("body", b)
            m.add("flames", flames, parent="body")
            H.joint(m, "flames", "y", -0.2, 0.2)
            m.meta["clip"] = "flicker"
            b = None
        elif variant == "cake_slice":
            R = 0.12
            pts = [(0.0, 0.0)] + [(math.cos(a) * R, math.sin(a) * R) for a in (-0.35, 0.0, 0.35)]
            b.merge(prism(pts, 0.0, 0.05, {"top": "frosting_pink", "side": "cake_sponge", "bottom": "plate_rim"},
                          bottom=True))
            b.merge(prism(pts, 0.05, 0.1, {"top": "frosting_white", "side": "cake_sponge"}))
            b.merge(sphere(0.012, "strawberry_skin", 4, 6, (R * 0.7, 0.11, 0.0)))
            b = b.transformed(translate(-R * 0.5, 0.0, 0.0))
        elif variant == "cupcake":
            b.merge(cylinder(0.025, 0.034, 0.04, "paper", 12, "y", (0.0, 0.02, 0.0)))
            b.merge(S.lathe([(0.036, 0.04), (0.036, 0.05), (0.025, 0.065), (0.018, 0.075), (0.008, 0.09), (0.002, 0.1)],
                            12, rng.pick(["frosting_pink", "frosting_white", "chocolate"])))
            b.merge(sphere(0.008, "strawberry_skin", 4, 6, (0.0, 0.104, 0.0)))
        elif variant == "donut":
            b.merge(torus(0.04, 0.022, "pastry_flaky", 14, 6, 0.022))
            b.merge(torus(0.04, 0.019, rng.pick(["donut_glaze", "chocolate", "sprinkles"]), 14, 6, 0.028))
        elif variant == "pie":
            R = 0.12
            b.merge(cylinder(R * 0.85, R, 0.04, "pie_lattice", 16, "y", (0.0, 0.02, 0.0),
                             cap_mats=("pie_lattice", "pie_lattice")))
            b.merge(torus(R, 0.012, "pastry_flaky", 16, 4, 0.04))
        elif variant == "cookie":
            b.merge(cylinder(0.04, 0.038, 0.01, "cookie_dough", 12, "y", (0.0, 0.005, 0.0)))
        elif variant == "pretzel":
            R, a0 = 0.05, -math.pi / 2 + 0.55
            loop = [(math.cos(a0 + (TAU - 1.1) * i / 14) * R, 0.012, math.sin(a0 + (TAU - 1.1) * i / 14) * R + 0.01)
                    for i in range(15)]
            b.merge(N.limb(loop, [0.009] * len(loop), "bread_crust", 5))
            for end, foot in ((loop[0], (-0.022, 0.014, -0.058)), (loop[-1], (0.022, 0.012, -0.058))):
                b.merge(N.limb([end, ((end[0] + foot[0]) / 2, 0.016, (end[2] + foot[2]) / 2 + 0.02), foot],
                               [0.009, 0.009, 0.008], "bread_crust", 5))
            b.merge(_dots_salt(rng, loop))
        else:
            raise ValueError(variant)
    if b is not None:
        m.add("body", b)
    hunger, keeps = BAKE_FOOD[variant]
    _nutrition(m, hunger, stamina=4 if variant in ("layer_cake", "cake_slice", "cupcake", "donut", "cookie") else 1,
               keeps=keeps)
    return meta_size(m)


def _dots_salt(rng, pts):
    out = Mesh()
    for _ in range(10):
        x, y, z = rng.pick(pts)
        out.merge(box(0.004, 0.003, 0.004, "salt", center=(x, y + 0.009, z)))
    return out


def _ring_xz(r, k):
    return [(math.cos(TAU * i / k) * r, math.sin(TAU * i / k) * r) for i in range(k)]


def bakery_clips(variant, seed=0):
    build = lambda: bakery(variant, seed)  # noqa: E731
    return asm.joint_clips(build, 6, 12, "flicker") if variant == "layer_cake" else H.idle(build)


# --------------------------------------------------------------------------- meals

MEALS = ["burger", "pizza", "sushi", "noodle_bowl", "soup", "steak", "roast_chicken", "fried_egg", "pancakes",
         "sausages", "bacon", "salad", "sandwich", "skewer"]

# hunger, health when cooked, keeps (days), does `cooked` change it, is it meat (raw makes you ill)
MEAL_FOOD = {
    "burger": (45, 2, 1, True, True), "pizza": (60, 1, 2, True, False), "sushi": (30, 4, 1, False, False),
    "noodle_bowl": (45, 3, 1, True, False), "soup": (30, 6, 2, False, False), "steak": (50, 6, 2, True, True),
    "roast_chicken": (70, 8, 3, True, True), "fried_egg": (12, 2, 1, True, True),
    "pancakes": (30, 1, 1, True, False), "sausages": (35, 2, 2, True, True), "bacon": (20, 1, 2, True, True),
    "salad": (15, 8, 1, False, False), "sandwich": (30, 3, 1, False, False), "skewer": (25, 4, 1, True, True),
}

# per cooked state: materials standing in for meat, dough and egg white
DONENESS = {
    "raw": {"steak": "steak_raw", "patty": "steak_raw", "poultry": "bread_crumb", "sausage": "bacon",
            "bacon": "bacon", "egg": "milk", "batter": "cake_sponge", "crust": "bread_crumb", "noodle": "wheat"},
    "cooked": {"steak": "steak_seared", "patty": "patty", "poultry": "roast_skin", "sausage": "sausage_skin",
               "bacon": "sausage_skin", "egg": "egg_white", "batter": "pancake", "crust": "bread_crust",
               "noodle": "noodles"},
    "burnt": {"steak": "char", "patty": "char", "poultry": "char", "sausage": "char", "bacon": "char",
              "egg": "char", "batter": "char", "crust": "char", "noodle": "noodles"},
}


def _plate(b, r=0.13, mat="plate_rim"):
    b.merge(S.lathe([(r * 0.6, 0.0), (r * 0.62, 0.006), (r * 0.7, 0.008), (r, 0.018), (r * 0.98, 0.02)], 18,
                    mat))
    b.merge(cylinder(r * 0.7, r * 0.7, 0.002, "porcelain", 18, "y", (0.0, 0.009, 0.0)))
    return 0.01


def _bowl(b, r=0.08, liquid=None, level=0.6):
    b.merge(S.lathe([(r * 0.45, 0.0), (r * 0.5, 0.01), (r * 0.85, r * 0.4), (r, r * 0.75), (r * 0.98, r * 0.75)],
                    16, "porcelain", caps=False))
    b.merge(cylinder(r * 0.45, r * 0.45, 0.002, "porcelain", 16, "y", (0.0, 0.001, 0.0)))
    if liquid:
        y = r * 0.75 * level
        rr = r * 0.5 + (r * 0.45) * (y / (r * 0.75))
        b.merge(cylinder(rr, rr, 0.002, liquid, 16, "y", (0.0, y, 0.0)))
        return y
    return 0.0


def _steam(m, y, spread=0.02, k=3):
    s = Mesh()
    for i in range(k):
        a = TAU * i / k
        s.merge(sphere(0.012 + 0.004 * i, "steam", 4, 6, (math.cos(a) * spread, 0.02 + i * 0.025,
                                                            math.sin(a) * spread)))
    m.add("steam", s, (0.0, y, 0.0), parent="body")
    H.joint(m, "steam", "y", 0.0, 0.04, kind="slide")


def meal(variant="burger", seed=0, cooked="cooked"):
    """A dish, plated where it would be. `cooked` (raw, cooked or burnt)
    changes the meat, eggs, batter and crusts of the dishes it applies to,
    and the nutrition: raw meat makes you ill, burnt food fills you less.
    Hot dishes steam (the "steam" clip). There is a "fork" socket."""
    if cooked not in COOKED:
        raise ValueError(cooked)
    rng = _rng("meal", variant, seed)
    hunger, health, keeps, cooks, meat = MEAL_FOOD[variant]
    state = cooked if cooks else "cooked"
    D = DONENESS[state]
    m = _model(f"food_{variant}_{state}_{seed}", "food", food=variant, group="meal", cooked=state)
    b = Mesh()
    hot = None
    with uv_density(5.0):
        if variant == "burger":
            b.merge(cylinder(0.05, 0.05, 0.02, "burger_bun", 12, "y", (0.0, 0.01, 0.0)))
            b.merge(cylinder(0.052, 0.052, 0.018, D["patty"], 12, "y", (0.0, 0.029, 0.0)))
            b.merge(cylinder(0.054, 0.054, 0.004, "cheese", 4, "y", (0.0, 0.04, 0.0)).transformed(rot_y(0.4)))
            b.merge(N.blob((0.0, 0.046, 0.0), 0.056, "lettuce", rng, (1.0, 0.08, 1.0), 0.12))
            b.merge(cylinder(0.044, 0.044, 0.006, "tomato_skin", 10, "y", (0.0, 0.052, 0.0)))
            b.merge(sphere(0.052, "burger_bun", 4, 12, (0.0, 0.055, 0.0), (1.0, 0.6, 1.0), hemisphere=True))
            top = 0.09
        elif variant == "pizza":
            b.merge(cylinder(0.17, 0.17, 0.015, "oak", 16, "y", (0.0, 0.0075, 0.0)))
            b.merge(cylinder(0.15, 0.15, 0.01, D["crust"], 16, "y", (0.0, 0.02, 0.0),
                             cap_mats=(D["crust"], "pizza_top" if state != "burnt" else "char")))
            b.merge(torus(0.145, 0.01, D["crust"], 16, 4, 0.026))
            for i in range(4):
                a = TAU * i / 8
                b.merge(box(0.3, 0.001, 0.002, "char", center=(0.0, 0.0255, 0.0)).transformed(rot_y(a)))
            top = 0.03
            hot = 0.03
        elif variant == "sushi":
            b.merge(box(0.28, 0.02, 0.12, "oak", center=(0.0, 0.01, 0.0)))
            for i in range(4):
                x = -0.09 + i * 0.06
                b.merge(cylinder(0.022, 0.022, 0.03, "nori", 10, "y", (x, 0.035, -0.02),
                                 cap_mats=("nori", "rice_grains")))
                b.merge(cylinder(0.01, 0.01, 0.002, rng.pick(["salmon_flesh", "egg_yolk", "lettuce"]), 8, "y",
                                 (x, 0.051, -0.02)))
            for i in range(2):
                x = -0.06 + i * 0.08
                b.merge(box(0.05, 0.016, 0.025, "rice_grains", center=(x, 0.028, 0.035)))
                b.merge(box(0.055, 0.008, 0.028, "salmon_flesh", center=(x, 0.04, 0.035)))
            top = 0.05
        elif variant == "noodle_bowl":
            y = _bowl(b, 0.08, "broth", 0.65)
            for i in range(10):
                a0 = rng.uniform(0, TAU)
                pts = [(math.cos(a0 + j * 0.5) * 0.035 * rng.uniform(0.4, 1.0), y + 0.004,
                        math.sin(a0 + j * 0.5) * 0.035) for j in range(4)]
                b.merge(N.limb(pts, [0.003] * 4, D["noodle"], 3))
            b.merge(cylinder(0.014, 0.014, 0.006, "egg_white", 8, "y", (0.02, y + 0.006, 0.015),
                             cap_mats=("egg_white", "egg_yolk")))
            for i in range(2):
                b.merge(cylinder(0.003, 0.003, 0.24, "dark_wood", 5, "z", (-0.04 + i * 0.012, y + 0.04, 0.0))
                        .transformed(rot_x(-0.35)))
            top, hot = y, y
        elif variant == "soup":
            y = _bowl(b, 0.075, rng.pick(["broth", "tomato_skin", "pumpkin"]), 0.7)
            for _ in range(3):
                b.merge(box(0.01, 0.004, 0.01, "bread_crust", center=(rng.uniform(-0.02, 0.02), y + 0.003,
                                                                       rng.uniform(-0.02, 0.02))))
            top, hot = y, y
        elif variant in ("steak", "roast_chicken", "fried_egg", "pancakes", "sausages", "bacon"):
            y = _plate(b)
            if variant == "steak":
                b.merge(N.blob((0.0, y + 0.014, 0.0), 0.07, D["steak"], rng, (1.2, 0.22, 0.85), 0.08, 4, 9))
                for x in (0.065, 0.075):
                    b.merge(sphere(0.012, "potato_skin", 4, 6, (x, y + 0.01, 0.04)))
                b.merge(N.blob((-0.06, y + 0.008, 0.05), 0.03, "broccoli", rng, (1.0, 0.6, 1.0)))
            elif variant == "roast_chicken":
                b.merge(N.blob((0.0, y + 0.045, 0.0), 0.075, D["poultry"], rng, (1.0, 0.65, 1.25), 0.06, 5, 9))
                for s in (-1, 1):
                    b.merge(N.limb([(s * 0.05, y + 0.04, 0.05), (s * 0.07, y + 0.05, 0.1)], [0.022, 0.012],
                                   D["poultry"], 6))
                    b.merge(sphere(0.006, "egg_white", 3, 5, (s * 0.072, y + 0.052, 0.112)))
            elif variant == "fried_egg":
                for i, x in enumerate((-0.04, 0.04)):
                    b.merge(N.blob((x, y + 0.004, 0.0), 0.045, D["egg"], rng, (1.0, 0.09, 1.0), 0.15, 3, 10))
                    b.merge(sphere(0.014, "egg_yolk", 3, 8, (x + 0.005, y + 0.007, 0.0), (1.0, 0.6, 1.0),
                                   hemisphere=True))
            elif variant == "pancakes":
                for i in range(4):
                    b.merge(cylinder(0.065, 0.06, 0.01, D["batter"], 14, "y", (0.0, y + 0.006 + i * 0.011, 0.0)))
                b.merge(cylinder(0.05, 0.05, 0.002, "maple_syrup", 12, "y", (0.0, y + 0.05, 0.0)))
                b.merge(box(0.02, 0.008, 0.02, "cheese", center=(0.0, y + 0.055, 0.0)))
            elif variant == "sausages":
                for i in range(3):
                    z = -0.03 + i * 0.03
                    b.merge(N.limb([(-0.05, y + 0.012, z), (0.0, y + 0.013, z + 0.008), (0.05, y + 0.012, z)],
                                   [0.012, 0.013, 0.012], D["sausage"], 6))
            else:
                for i in range(3):
                    z = -0.04 + i * 0.04
                    for j in range(4):                          # a strip rippled in four tilted pieces
                        b.merge(box(0.037, 0.004, 0.028, D["bacon"]).transformed(
                            translate(-0.055 + 0.036 * j, y + 0.006, z), rot_z(0.25 if j % 2 else -0.25)))
            top, hot = y + 0.03, y + 0.03
        elif variant == "salad":
            y = _bowl(b, 0.09)
            for _ in range(12):
                b.merge(N.blob((rng.uniform(-0.04, 0.04), 0.05, rng.uniform(-0.04, 0.04)), 0.03, "lettuce", rng,
                               (1.0, 0.4, 1.0), 0.3))
            for _ in range(4):
                b.merge(sphere(0.01, "tomato_skin", 4, 6, (rng.uniform(-0.04, 0.04), 0.07, rng.uniform(-0.04, 0.04))))
            top = 0.07
        elif variant == "sandwich":
            for i, mat in enumerate(("bread_crumb", "lettuce", "cheese", "steak_seared", "bread_crumb")):
                th = 0.014 if mat == "bread_crumb" else 0.006
                yy = [0.007, 0.017, 0.023, 0.029, 0.039][i]
                pts = [(-0.05, -0.05), (0.05, -0.05), (0.05, 0.05)]
                b.merge(prism(pts, yy - th / 2, yy + th / 2, {"top": mat, "side": "bread_crust" if mat == "bread_crumb"
                                                              else mat, "bottom": mat}, bottom=True))
            top = 0.05
        elif variant == "skewer":
            b.merge(cylinder(0.003, 0.003, 0.3, "wood_light", 5, "x", (0.0, 0.02, 0.0)))
            for i in range(6):
                x = -0.1 + i * 0.04
                mat = [D["steak"], "chili_skin", D["poultry"], "onion_skin", D["steak"], "tomato_skin"][i]
                b.merge(N.blob((x, 0.02, 0.0), 0.016, mat, rng, (0.9, 1.0, 1.0), 0.15))
            top, hot = 0.04, 0.04
        else:
            raise ValueError(variant)
    m.add("body", b)
    if hot is not None and state != "raw":
        _steam(m, hot)
        m.meta["clip"] = "steam"
    asm.add_socket(m, "fork", (0.0, top, 0.0), (0.0, 1.0, 0.0), part="body", kind="eat")
    sick, hp, fill = 0.0, health, hunger
    if state == "raw" and meat:
        sick, hp = 0.5, -15
    elif state == "raw":
        fill = hunger // 2
    elif state == "burnt":
        fill, hp = int(hunger * 0.4), -2
    _nutrition(m, fill, thirst=10 if variant in ("soup", "noodle_bowl") else 0, health=hp,
               stamina=6 if variant in ("pancakes", "noodle_bowl", "pizza") else 3, sick=sick,
               keeps=0 if state == "raw" and meat else keeps)
    return meta_size(m)


def meal_clips(variant, seed=0, cooked="cooked"):
    build = lambda: meal(variant, seed, cooked)  # noqa: E731
    clip = build().meta.get("clip")
    return asm.joint_clips(build, 8, 8, clip) if clip else H.idle(build)


# --------------------------------------------------------------------------- drinks

DRINKS = ["coffee_mug", "teacup", "teapot", "wine_bottle", "wine_glass", "milk_bottle", "juice_glass", "soda_can",
          "ale_mug", "water_jug"]

# thirst, hunger, stamina, health, keeps (days)
DRINK_FOOD = {
    "coffee_mug": (15, 0, 15, 0, 1), "teacup": (15, 0, 8, 1, 1), "teapot": (60, 0, 20, 4, 1),
    "wine_bottle": (40, 5, -10, -5, 365), "wine_glass": (10, 1, -3, -1, 2), "milk_bottle": (40, 10, 2, 4, 5),
    "juice_glass": (25, 4, 4, 3, 3), "soda_can": (25, 4, 6, -1, 365), "ale_mug": (25, 6, -4, -2, 1),
    "water_jug": (70, 0, 0, 0, 30),
}


def _glass_body(b, r0, r1, h, liquid, level, mat="glass", sides=12):
    b.merge(S.lathe([(r0, 0.0), (r1, h)], sides, mat, caps=False))
    b.merge(cylinder(r0, r0, 0.004, mat, sides, "y", (0.0, 0.002, 0.0)))
    if liquid:
        y = h * level
        b.merge(cylinder(r0 * 0.97, (r0 + (r1 - r0) * level) * 0.97, y, liquid, sides, "y", (0.0, y / 2 + 0.002, 0.0)))
    return h * level


def drink(variant="coffee_mug", seed=0):
    """Drinks, full. Hot ones steam ("steam" clip); there is a "sip" socket
    at the rim."""
    rng = _rng("drink", variant, seed)
    m = _model(f"food_{variant}_{seed}", "food", food=variant, group="drink")
    b = Mesh()
    hot = None
    with uv_density(8.0):
        if variant == "coffee_mug":
            b.merge(cylinder(0.04, 0.042, 0.09, rng.pick(["enamel_red", "porcelain", "plate_rim"]), 14, "y",
                             (0.0, 0.045, 0.0)))
            b.merge(cylinder(0.037, 0.037, 0.002, "coffee", 14, "y", (0.0, 0.08, 0.0)))
            b.merge(torus(0.025, 0.006, "porcelain", 10, 4).transformed(translate(0.045, 0.045, 0.0), rot_x(math.pi / 2)))
            top = hot = 0.09
        elif variant == "teacup":
            b.merge(cylinder(0.07, 0.07, 0.006, "plate_rim", 16, "y", (0.0, 0.003, 0.0)))
            b.merge(S.lathe([(0.022, 0.006), (0.04, 0.03), (0.046, 0.055)], 14, "porcelain", caps=False))
            b.merge(cylinder(0.022, 0.022, 0.002, "porcelain", 14, "y", (0.0, 0.007, 0.0)))
            b.merge(cylinder(0.043, 0.043, 0.002, "tea", 14, "y", (0.0, 0.048, 0.0)))
            b.merge(torus(0.016, 0.004, "porcelain", 10, 4).transformed(translate(0.05, 0.036, 0.0), rot_x(math.pi / 2)))
            top = hot = 0.055
        elif variant == "teapot":
            mat = rng.pick(["porcelain", "enamel_red", "terracotta"])
            b.merge(S.lathe([(0.04, 0.0), (0.075, 0.04), (0.07, 0.09), (0.04, 0.12)], 14, mat))
            b.merge(S.lathe([(0.042, 0.12), (0.03, 0.135), (0.008, 0.14)], 12, mat))
            b.merge(sphere(0.012, mat, 3, 6, (0.0, 0.145, 0.0)))
            b.merge(N.limb([(0.06, 0.05, 0.0), (0.1, 0.09, 0.0), (0.12, 0.12, 0.0)], [0.014, 0.01, 0.008], mat, 6))
            b.merge(torus(0.04, 0.008, mat, 10, 4).transformed(translate(-0.08, 0.075, 0.0), rot_x(math.pi / 2)))
            top, hot = 0.14, 0.13
        elif variant == "wine_bottle":
            b.merge(S.lathe([(0.036, 0.0), (0.036, 0.2), (0.02, 0.24), (0.013, 0.25), (0.013, 0.3)], 12, "bottle_green"))
            b.merge(cylinder(0.037, 0.037, 0.07, "paper", 12, "y", (0.0, 0.1, 0.0)))
            b.merge(cylinder(0.014, 0.014, 0.03, "wine_red", 10, "y", (0.0, 0.29, 0.0)))
            top = 0.3
        elif variant == "wine_glass":
            b.merge(cylinder(0.03, 0.03, 0.004, "glass", 12, "y", (0.0, 0.002, 0.0)))
            b.merge(cylinder(0.004, 0.004, 0.08, "glass", 6, "y", (0.0, 0.044, 0.0)))
            b.merge(S.lathe([(0.004, 0.084), (0.035, 0.11), (0.035, 0.15), (0.03, 0.18)], 14, "glass", caps=False))
            b.merge(S.lathe([(0.004, 0.086), (0.033, 0.11), (0.033, 0.13), (0.0, 0.13)], 14, "wine_red"))
            top = 0.18
        elif variant == "milk_bottle":
            b.merge(S.lathe([(0.035, 0.0), (0.035, 0.12), (0.022, 0.17), (0.02, 0.2)], 12, "milk"))
            b.merge(cylinder(0.021, 0.021, 0.008, "chrome", 10, "y", (0.0, 0.204, 0.0)))
            top = 0.21
        elif variant == "juice_glass":
            top = _glass_body(b, 0.03, 0.036, 0.11, "orange_juice", 0.85)
            b.merge(cylinder(0.012, 0.012, 0.004, "orange_peel", 10, "x", (0.036, 0.1, 0.0)))
        elif variant == "soda_can":
            b.merge(cylinder(0.033, 0.033, 0.11, "soda_label", 14, "y", (0.0, 0.06, 0.0), cap_mats=("chrome", "chrome")))
            b.merge(cylinder(0.028, 0.033, 0.006, "chrome", 14, "y", (0.0, 0.003, 0.0)))
            b.merge(cylinder(0.033, 0.028, 0.006, "chrome", 14, "y", (0.0, 0.118, 0.0)))
            top = 0.121
        elif variant == "ale_mug":
            b.merge(cylinder(0.045, 0.045, 0.13, "glass", 12, "y", (0.0, 0.065, 0.0), cap_mats=("glass", "foam")))
            b.merge(cylinder(0.042, 0.042, 0.1, "maple_syrup", 12, "y", (0.0, 0.052, 0.0)))
            b.merge(sphere(0.046, "foam", 3, 10, (0.0, 0.128, 0.0), (1.0, 0.3, 1.0), hemisphere=True))
            b.merge(torus(0.035, 0.008, "glass", 10, 4).transformed(translate(0.06, 0.065, 0.0), rot_x(math.pi / 2)))
            top = 0.14
        elif variant == "water_jug":
            b.merge(S.lathe([(0.05, 0.0), (0.065, 0.06), (0.05, 0.16), (0.045, 0.2), (0.055, 0.22)], 14, "terracotta",
                            caps=False))
            b.merge(cylinder(0.05, 0.05, 0.003, "terracotta", 14, "y", (0.0, 0.0015, 0.0)))
            b.merge(cylinder(0.047, 0.047, 0.002, "water", 14, "y", (0.0, 0.18, 0.0)))
            b.merge(N.limb([(-0.045, 0.19, 0.0), (-0.09, 0.15, 0.0), (-0.062, 0.07, 0.0)], [0.008] * 3, "terracotta", 4))
            top = 0.22
        else:
            raise ValueError(variant)
    m.add("body", b)
    if hot is not None:
        _steam(m, hot, 0.012)
        m.meta["clip"] = "steam"
    asm.add_socket(m, "sip", (0.0, top, 0.0), (0.0, 1.0, 0.0), part="body", kind="drink")
    thirst, hunger, stamina, health, keeps = DRINK_FOOD[variant]
    _nutrition(m, hunger, thirst, health, stamina, keeps=keeps)
    if variant in ("wine_bottle", "wine_glass", "ale_mug"):
        m.meta["nutrition"]["tipsy"] = {"wine_bottle": 0.6, "wine_glass": 0.15, "ale_mug": 0.2}[variant]
    return meta_size(m)


def drink_clips(variant, seed=0):
    build = lambda: drink(variant, seed)  # noqa: E731
    return asm.joint_clips(build, 8, 8, "steam") if build().meta.get("clip") else H.idle(build)


# --------------------------------------------------------------------------- kitchen

KITCHEN = ["plate", "bowl", "frying_pan", "pot", "kettle", "cutting_board", "rolling_pin", "stove", "fridge",
           "pantry_shelf", "market_stall", "table"]


def kitchen(variant="stove", seed=0):
    """Kitchenware and kitchen furniture. The stove's oven door and the
    fridge's door open ("open"); the pot's lid rattles ("boil"). Stoves have
    burner_N sockets for a pan; plates, bowls and pans a "food" socket;
    tables a place_N socket at each setting."""
    rng = _rng("kitchen", variant, seed)
    m = _model(f"food_{variant}_{seed}", "furniture" if variant in ("stove", "fridge", "pantry_shelf",
                                                                    "market_stall", "table") else "item",
               item=variant)
    b = Mesh()
    clip = None
    with uv_density(2.0 if variant in ("stove", "fridge", "pantry_shelf", "market_stall", "table") else 8.0):
        if variant == "plate":
            y = _plate(b)
            asm.add_socket(m, "food", (0.0, y, 0.0), (0.0, 1.0, 0.0), part="body", kind="food")
        elif variant == "bowl":
            _bowl(b, 0.08)
            asm.add_socket(m, "food", (0.0, 0.01, 0.0), (0.0, 1.0, 0.0), part="body", kind="food")
        elif variant == "frying_pan":
            b.merge(S.lathe([(0.1, 0.0), (0.12, 0.04), (0.115, 0.04)], 16, "cast_iron", caps=False))
            b.merge(cylinder(0.1, 0.1, 0.004, "cast_iron", 16, "y", (0.0, 0.002, 0.0)))
            b.merge(box(0.18, 0.015, 0.025, "cast_iron", center=(0.2, 0.035, 0.0)))
            asm.add_socket(m, "food", (0.0, 0.005, 0.0), (0.0, 1.0, 0.0), part="body", kind="food")
            asm.add_socket(m, "grip", (0.26, 0.035, 0.0), (0.0, 1.0, 0.0), part="body", kind="hand")
        elif variant == "pot":
            b.merge(cylinder(0.11, 0.11, 0.16, "steel", 16, "y", (0.0, 0.08, 0.0)))
            b.merge(cylinder(0.105, 0.105, 0.002, "broth", 16, "y", (0.0, 0.13, 0.0)))
            for s in (-1, 1):
                b.merge(box(0.04, 0.012, 0.03, "plastic_black", center=(s * 0.125, 0.14, 0.0)))
            lid = Mesh()
            lid.merge(S.lathe([(0.115, 0.0), (0.08, 0.02), (0.0, 0.025)], 16, "steel"))
            lid.merge(sphere(0.015, "plastic_black", 3, 6, (0.0, 0.035, 0.0)))
            m.add("body", b)
            m.add("lid", lid, (0.0, 0.16, 0.0), parent="body")
            H.joint(m, "lid", "y", 0.0, 0.012, kind="slide")
            _steam(m, 0.2, 0.05)
            clip = "boil"
        elif variant == "kettle":
            mat = rng.pick(["enamel_red", "chrome", "copper"])
            b.merge(S.lathe([(0.08, 0.0), (0.085, 0.08), (0.05, 0.15), (0.02, 0.16)], 14, mat))
            b.merge(sphere(0.015, "plastic_black", 3, 6, (0.0, 0.17, 0.0)))
            b.merge(N.limb([(0.07, 0.04, 0.0), (0.12, 0.12, 0.0), (0.14, 0.15, 0.0)], [0.014, 0.009, 0.007], mat, 6))
            b.merge(N.limb([(-0.04, 0.15, 0.0), (-0.02, 0.22, 0.0), (0.03, 0.22, 0.0), (0.05, 0.15, 0.0)],
                           [0.007] * 4, "plastic_black", 4).transformed(rot_y(math.pi / 2)))
        elif variant == "cutting_board":
            b.merge(box(0.36, 0.025, 0.24, "oak", center=(0.0, 0.0125, 0.0)))
            for i in range(3):
                b.merge(cylinder(0.025, 0.025, 0.006, "carrot_skin", 8, "y", (-0.08 + i * 0.03, 0.028, 0.04)))
            b.merge(box(0.18, 0.003, 0.035, "steel", center=(0.05, 0.027, -0.05)))
            b.merge(box(0.1, 0.018, 0.02, "plastic_black", center=(0.19, 0.034, -0.05)))
            asm.add_socket(m, "food", (0.0, 0.025, 0.0), (0.0, 1.0, 0.0), part="body", kind="food")
        elif variant == "rolling_pin":
            b.merge(cylinder(0.03, 0.03, 0.26, "wood_light", 12, "x", (0.0, 0.03, 0.0)))
            for s in (-1, 1):
                b.merge(cylinder(0.012, 0.016, 0.08, "wood_light", 8, "x", (s * 0.17, 0.03, 0.0)))
        elif variant == "stove":
            W, Hh, D = 0.76, 0.9, 0.64
            b.merge(box(W, Hh, D, {"default": "fridge_white", "top": "stove_top"}, center=(0.0, Hh / 2, 0.0)))
            b.merge(box(W, 0.18, 0.06, "fridge_white", center=(0.0, Hh + 0.09, -D / 2 + 0.03)))
            for i in range(4):
                b.merge(cylinder(0.018, 0.018, 0.02, "plastic_black", 8, "z", (-0.27 + i * 0.18, Hh - 0.07, D / 2 + 0.01)))
            flames = Mesh()
            for i, (x, z) in enumerate(((-0.2, -0.15), (0.2, -0.15), (-0.2, 0.15), (0.2, 0.15))):
                ring = torus(0.07, 0.008, "cast_iron", 12, 3, Hh + 0.01)
                b.merge(ring.transformed(translate(x, 0.0, z)))
                for j in range(8):
                    a = TAU * j / 8
                    flames.merge(cylinder(0.006, 0.001, 0.018, "glow", 3, "y",
                                          (x + math.cos(a) * 0.04, Hh + 0.012, z + math.sin(a) * 0.04)))
                asm.add_socket(m, f"burner_{i}", (x, Hh + 0.02, z), (0.0, 1.0, 0.0), part="body", kind="pan")
            b.merge(flames)
            door = Mesh()
            door.merge(box(W - 0.08, 0.5, 0.03, {"default": "fridge_white", "front": "oven_window"},
                           center=(0.0, 0.25, 0.015)))
            door.merge(box(W - 0.2, 0.025, 0.03, "chrome", center=(0.0, 0.46, 0.05)))
            m.add("body", b)
            m.add("door", door, (0.0, 0.1, D / 2), parent="body")
            H.joint(m, "door", "x", 0.0, 1.5)
            clip = "open"
        elif variant == "fridge":
            W, Hh, D = 0.7, 1.8, 0.68
            b.merge(box(W, Hh, D - 0.04, "fridge_white", center=(0.0, Hh / 2, -0.02)))
            b.merge(box(W - 0.06, Hh - 0.08, 0.01, "plastic_white", center=(0.0, Hh / 2, D / 2 - 0.045)))
            for k, y in enumerate((0.45, 0.85, 1.25)):
                b.merge(box(W - 0.08, 0.01, D - 0.12, "glass", center=(0.0, y, 0.0)))
                for j in range(3):
                    item = rng.pick(["milk", "orange_juice", "cheese", "tomato_skin", "egg_shell", "bottle_green"])
                    b.merge(box(0.1, 0.16, 0.1, item, center=(-0.2 + j * 0.2, y + 0.085, 0.05)))
            door = Mesh()
            door.merge(box(W, Hh, 0.04, {"default": "fridge_white", "front": "fridge_white"}, center=(W / 2, Hh / 2, 0.02)))
            door.merge(box(0.03, 0.4, 0.03, "chrome", center=(W - 0.06, Hh * 0.6, 0.06)))
            m.add("body", b)
            m.add("door", door, (-W / 2, 0.0, D / 2 - 0.04), parent="body")
            H.joint(m, "door", "y", -1.8, 0.0)
            clip = "open"
        elif variant == "pantry_shelf":
            W, Hh, D = 1.2, 1.8, 0.4
            for s in (-1, 1):
                b.merge(box(0.04, Hh, D, "oak", center=(s * (W / 2 - 0.02), Hh / 2, 0.0)))
            for y in (0.05, 0.5, 0.95, 1.4, 1.78):
                b.merge(box(W, 0.03, D, "oak", center=(0.0, y, 0.0)))
            for y in (0.065, 0.515, 0.965, 1.415):
                x = -W / 2 + 0.1
                while x < W / 2 - 0.12:
                    kind = rng.pick(["jar", "jar", "sack", "tin", "bottle", "bread"])
                    if kind == "jar":
                        fill = rng.pick(["strawberry_skin", "orange_peel", "maple_syrup", "chili_skin", "pear_skin"])
                        b.merge(cylinder(0.05, 0.05, 0.14, fill, 10, "y", (x, y + 0.07, 0.0), cap_mats=(fill, "cork")))
                        b.merge(cylinder(0.054, 0.054, 0.02, "gingham", 10, "y", (x, y + 0.15, 0.0)))
                        x += 0.13
                    elif kind == "sack":
                        b.merge(N.blob((x + 0.04, y + 0.12, 0.0), 0.12, "sacks", rng, (0.8, 1.1, 0.7), 0.08))
                        x += 0.22
                    elif kind == "tin":
                        b.merge(cylinder(0.04, 0.04, 0.11, "soda_label", 10, "y", (x, y + 0.055, 0.0),
                                         cap_mats=("chrome", "chrome")))
                        x += 0.1
                    elif kind == "bottle":
                        b.merge(S.lathe([(0.035, 0.0), (0.035, 0.18), (0.012, 0.24), (0.012, 0.28)], 8,
                                        "bottle_green").transformed(translate(x, y, 0.0)))
                        x += 0.1
                    else:
                        b.merge(box(0.22, 0.09, 0.12, "bread_crust", center=(x + 0.06, y + 0.045, 0.0)))
                        x += 0.26
        elif variant == "market_stall":
            W, D = 2.4, 1.2
            b.merge(box(W, 0.8, D, {"default": "planks", "top": "planks"}, center=(0.0, 0.4, 0.0)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(box(0.08, 2.2, 0.08, "oak", center=(sx * (W / 2 - 0.05), 1.1, sz * (D / 2 - 0.05))))
            b.merge(box(W + 0.3, 0.04, D + 0.4, "awning_red", center=(0.0, 2.25, 0.1)).transformed(rot_x(0.12)))
            b.merge(box(W + 0.3, 0.25, 0.02, "awning_red", center=(0.0, 2.17, D / 2 + 0.33)))
            goods = ["apple", "orange_peel", "lemon_peel", "tomato_skin", "potato_skin", "carrot_skin", "pear_skin",
                     "grape_skin", "eggplant_skin", "onion_skin", "corn_kernels", "cabbage_leaf"]
            for i in range(5):
                x = -W / 2 + 0.28 + i * 0.46
                b.merge(box(0.42, 0.14, 0.5, "crate", center=(x, 0.87, 0.15)).transformed(rot_x(-0.15)))
                g = rng.pick(goods)
                for j in range(6):
                    b.merge(sphere(0.06, g, 3, 6, (x + rng.uniform(-0.14, 0.14), 0.96 + rng.uniform(0.0, 0.04),
                                                   0.15 + rng.uniform(-0.18, 0.18))))
                b.merge(box(0.14, 0.1, 0.01, "price_tag", center=(x, 0.86, D / 2 + 0.03)))
            b.merge(box(0.6, 0.4, 0.03, "menu_board", center=(0.0, 1.9, -D / 2 + 0.02)))
            b.merge(box(0.4, 0.15, 0.3, "steel", center=(0.9, 0.875, -0.3)))
            asm.add_socket(m, "vendor", (0.0, 0.0, -D / 2 - 0.4), (0.0, 0.0, 1.0), part="body", kind="stand")
        elif variant == "table":
            W, D, Hh = 1.6, 0.9, 0.75
            b.merge(box(W, 0.04, D, "oak", center=(0.0, Hh - 0.02, 0.0)))
            b.merge(box(W + 0.06, 0.004, D + 0.06, "gingham", center=(0.0, Hh + 0.002, 0.0)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(box(0.06, Hh - 0.04, 0.06, "oak", center=(sx * (W / 2 - 0.08), (Hh - 0.04) / 2,
                                                                     sz * (D / 2 - 0.08))))
            dishes = ["steak", "roast_chicken", "pizza", "pancakes", "salad", "soup", "noodle_bowl", "sausages"]
            spots = [(-0.5, -0.28), (0.0, -0.28), (0.5, -0.28), (-0.5, 0.28), (0.0, 0.28), (0.5, 0.28)]
            for i, (x, z) in enumerate(spots):
                dish = meal(rng.pick(dishes), seed * 7 + i)
                for name, part in dish.parts.items():
                    if part.mesh is not None:
                        b.merge(part.mesh.transformed(translate(x, Hh + 0.004, z), dish.world_matrix(name)))
                asm.add_socket(m, f"place_{i}", (x, Hh, z * 1.9), (0.0, 0.0, 1.0 if z > 0 else -1.0), part="body",
                               kind="seat")
            for x in (-0.25, 0.25):
                d = drink(rng.pick(["wine_bottle", "water_jug", "teapot"]), seed + int(x * 8))
                for name, part in d.parts.items():
                    if part.mesh is not None and name == "body":
                        b.merge(part.mesh.transformed(translate(x, Hh + 0.004, 0.0)))
        else:
            raise ValueError(variant)
    if "body" not in m.parts:
        m.add("body", b)
    m.meta["clip"] = clip
    return meta_size(m)


def kitchen_clips(variant, seed=0):
    build = lambda: kitchen(variant, seed)  # noqa: E731
    clip = build().meta.get("clip")
    return asm.joint_clips(build, 8, 8, clip) if clip else H.idle(build)


register("food", "produce", produce, list(PRODUCE), ("food", "item", "pickup"), LAYOUT,
         clips=lambda v, seed=0: H.idle(lambda: produce(v, seed)),
         doc="Fruit, vegetables, mushrooms, cheese and eggs, with meta nutrition.")
register("food", "bakery", bakery, BAKERY, ("food", "item", "pickup"), LAYOUT, clips=bakery_clips,
         doc="Breads, cakes and pastries; the birthday cake's candles flicker.")
register("food", "meal", meal, MEALS, ("food", "item", "pickup"), LAYOUT, clips=meal_clips,
         params={"cooked": Param("cooked", doc="raw, cooked or burnt", choices=COOKED)},
         doc="Plated dishes cooked raw, cooked or burnt, with steam and nutrition.")
register("food", "drink", drink, DRINKS, ("food", "item", "pickup"), LAYOUT, clips=drink_clips,
         doc="Hot and cold drinks with thirst, stamina and tipsiness in meta.")
register("food", "kitchen", kitchen, KITCHEN, ("food", "furniture", "prop"), LAYOUT, clips=kitchen_clips,
         doc="Kitchenware and furniture: a stove and fridge that open, a market stall, a laid table.")
