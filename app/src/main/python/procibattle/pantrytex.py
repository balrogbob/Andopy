"""Atlas tiles of the pantry layout (the food kit) that no other atlas has.
Produce (a freckled pear, dimpled citrus peel, a banana's ribs, grapes'
bloom, a seeded strawberry, a striped melon rind and its pink flesh, a
ringed carrot, an eyed potato, an onion's papery skin, a glossy tomato, a
veined cabbage leaf, rows of corn kernels, an eggplant's sheen, a chili and
broccoli's florets); baking (a crust and its crumb, sponge cake, pink and
white frosting, chocolate, sprinkles, a lattice pie top, donut glaze,
cookie dough with chips, flaky pastry); meals (a sesame bun, a patty,
lettuce, a pizza's top, rice, nori, salmon's bands, noodles, broth, raw and
seared steak, roast skin, egg white and yolk, a pancake, syrup, a sausage,
bacon); drinks (coffee, tea, red wine, milk, orange juice, a soda label,
green bottle glass, foam) and the kitchen (a plate's rim, a gingham cloth,
red enamel, a stove top, an oven window, a fridge and a price tag). Needs
numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image, u right and v down. On round produce u runs round
it and v runs top to bottom.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, rgb, shade, speckle, worley
from .urbantex import _cov, _fill, _text, _xy

C = atlas.PANTRY_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _paint(img, cov, colour):
    return mix(img, rgb(colour), np.clip(cov, 0, 1)[..., None] if np.ndim(cov) == 2 else cov)


def _dots(n, rng, img, count, r0, r1, colour, shape=1.0):
    """Little round (or, with shape > 1, long) dots scattered so they wrap at u = 0/1."""
    x, y = _xy(n)
    for _ in range(count):
        cx, cy, r = rng.random(), rng.random(), rng.uniform(r0, r1)
        for ox in (-1, 0, 1):
            d = np.hypot((x - cx - ox) * shape, y - cy) - r
            img = _paint(img, _cov(d, n), colour)
    return img


def _gloss(img, x, y, cx=0.3, cy=0.3, r=0.12, k=0.35):
    return mix(img, rgb((255, 255, 255)), (np.exp(-(((x - cx) ** 2 + (y - cy) ** 2) / r ** 2)) * k)[..., None])


def _cells(n, rng, cells, colour, rim, depth=0.25, jitter=0.9):
    """Packed round lumps (kernels, grains, florets): bright in the middle, dark seams."""
    f1, f2, _ = worley(n, cells, rng, jitter)
    seam = np.clip((f2 - f1) * 4, 0, 1)
    out = _tone(n, rng, colour, 0.92, 1.06, 4, 4)
    out = mix(rgb(rim), out, seam[..., None])
    return shade(out, 1 - depth * f1)


def _liquid(n, rng, colour, swirl=0.08, rim=None):
    x, y = _xy(n)
    out = _tone(n, rng, colour, 0.92, 1.06, 2, 2)
    out = shade(out, 1 + swirl * (fbm(n, rng, 3, 3) - 0.5))
    if rim is not None:
        d = np.hypot(x - 0.5, y - 0.5)
        out = mix(out, rgb(rim), np.clip((d - 0.42) * 14, 0, 1)[..., None])
    return out


# --------------------------------------------------------------------------- produce

def pear_skin(n, rng):
    """A pear: yellow green with a russet blush and fine brown freckles."""
    x, y = _xy(n)
    out = _tone(n, rng, C["pear_skin"], 0.9, 1.08, 3, 4)
    out = mix(out, rgb((190, 120, 60)), (np.clip(fbm(n, rng, 2, 3) - 0.45, 0, 1) * 1.2)[..., None])
    return _dots(n, rng, out, 70, 0.003, 0.007, (120, 90, 50))


def orange_peel(n, rng):
    """Orange peel: dimpled with oil glands."""
    f1 = worley(n, 18, rng)[0]
    out = shade(_tone(n, rng, C["orange_peel"], 0.94, 1.06, 4, 3), 0.86 + 0.22 * np.clip(f1, 0, 1))
    return _gloss(out, *_xy(n))


def lemon_peel(n, rng):
    """Lemon peel: yellow, dimpled, paler toward the tips."""
    x, y = _xy(n)
    f1 = worley(n, 20, rng)[0]
    out = shade(_tone(n, rng, C["lemon_peel"], 0.94, 1.05, 4, 3), 0.88 + 0.18 * np.clip(f1, 0, 1))
    return mix(out, rgb((200, 210, 90)), (np.clip(np.abs(y - 0.5) - 0.38, 0, 1) * 6)[..., None])


def banana_peel(n, rng):
    """A banana: yellow ribs along it, brown sugar spots, green at the stalk end."""
    x, y = _xy(n)
    out = _tone(n, rng, C["banana_peel"], 0.94, 1.04, 3, 3)
    out = shade(out, 1 - 0.18 * np.exp(-((x * 5 % 1 - 0.5) / 0.06) ** 2))
    out = mix(out, rgb((130, 150, 50)), np.clip((0.12 - y) * 8, 0, 1)[..., None])
    return _dots(n, rng, out, 24, 0.006, 0.016, (100, 70, 30))


def grape_skin(n, rng):
    """Purple grape skin with its dusty bloom."""
    x, y = _xy(n)
    out = _tone(n, rng, C["grape_skin"], 0.85, 1.1, 3, 4)
    out = mix(out, rgb((170, 150, 190)), (np.clip(fbm(n, rng, 6, 3) - 0.5, 0, 1) * 0.9)[..., None])
    return _gloss(out, x, y, 0.35, 0.3, 0.1, 0.3)


def strawberry_skin(n, rng):
    """A strawberry: glossy red, yellow seeds in a diamond grid."""
    x, y = _xy(n)
    out = _tone(n, rng, C["strawberry_skin"], 0.85, 1.08, 3, 4)
    k = 9
    gx, gy = x * k, y * k
    gx = gx + (np.floor(gy) % 2) * 0.5
    d = np.hypot((gx % 1) - 0.5, ((gy % 1) - 0.5) * 1.6) / k
    out = shade(out, 1 - 0.25 * np.clip(1 - d * k * 2.5, 0, 1))
    out = _paint(out, _cov(d - 0.012, n), (240, 210, 90))
    return _gloss(out, x, y)


def melon_rind(n, rng):
    """A watermelon rind: dark wavy stripes on pale green, along v."""
    x, y = _xy(n)
    out = _tone(n, rng, (150, 190, 110), 0.92, 1.05, 3, 3)
    wav = np.sin((x + 0.03 * np.sin(y * 20) + 0.02 * fbm(n, rng, 4, 2)) * np.pi * 16)
    return mix(out, rgb(C["melon_rind"]), np.clip(wav * 2 + 0.6, 0, 1)[..., None] * 0.9)


def melon_flesh(n, rng):
    """Watermelon flesh: pink with black seeds, a white then green rind along the bottom."""
    x, y = _xy(n)
    out = _tone(n, rng, C["melon_flesh"], 0.9, 1.06, 6, 6)
    out = _dots(n, rng, out, 10, 0.012, 0.016, (30, 20, 20), 1.8)
    out = mix(out, rgb((236, 240, 210)), np.clip((y - 0.84) * 30, 0, 1)[..., None])
    return mix(out, rgb(C["melon_rind"]), np.clip((y - 0.92) * 30, 0, 1)[..., None])


def carrot_skin(n, rng):
    """A carrot: orange with fine rings round it."""
    x, y = _xy(n)
    out = _tone(n, rng, C["carrot_skin"], 0.92, 1.06, 3, 4)
    rings = np.sin(y * np.pi * 30 + fbm(n, rng, 4, 2) * 6)
    return shade(out, 1 - 0.18 * np.clip(rings - 0.6, 0, 1) * 2.5)


def potato_skin(n, rng):
    """A potato: dusty brown skin with dark eyes."""
    out = _tone(n, rng, C["potato_skin"], 0.82, 1.1, 5, 8)
    return _dots(n, rng, out, 6, 0.012, 0.02, (110, 80, 50), 1.6)


def onion_skin(n, rng):
    """An onion: coppery paper skin with fine veins running top to bottom."""
    x, y = _xy(n)
    out = _tone(n, rng, C["onion_skin"], 0.85, 1.1, 3, 3)
    veins = np.abs(np.sin((x + 0.02 * fbm(n, rng, 3, 2)) * np.pi * 22))
    return _gloss(shade(out, 0.84 + 0.18 * veins), x, y, 0.4, 0.4, 0.2, 0.2)


def tomato_skin(n, rng):
    """A tomato: glossy red."""
    x, y = _xy(n)
    return _gloss(_tone(n, rng, C["tomato_skin"], 0.9, 1.06, 3, 3), x, y, 0.3, 0.35, 0.14, 0.45)


def cabbage_leaf(n, rng):
    """A cabbage leaf: pale ribs fanning out from the bottom."""
    x, y = _xy(n)
    out = _tone(n, rng, C["cabbage_leaf"], 0.86, 1.08, 4, 4)
    ang = np.arctan2(x - 0.5, 1.05 - y)
    rib = np.exp(-((np.sin(ang * 7) ) / 0.12) ** 2)
    out = mix(out, rgb((220, 236, 190)), (rib * 0.75)[..., None])
    return mix(out, rgb((226, 240, 200)), np.exp(-((x - 0.5) / 0.04) ** 2)[..., None])


def corn_kernels(n, rng):
    """Corn: rows of yellow kernels."""
    x, y = _xy(n)
    out = _tone(n, rng, C["corn_kernels"], 0.94, 1.05, 4, 3)
    gx, gy = x * 8, y * 12
    d = np.maximum(np.abs((gx % 1) - 0.5) * 1.0, np.abs((gy % 1) - 0.5) * 1.15)
    out = shade(out, 1.08 - 0.5 * np.clip(d - 0.36, 0, 1) * 7)
    return _gloss(out, (x * 8) % 1, (y * 12) % 1, 0.35, 0.3, 0.18, 0.3)


def eggplant_skin(n, rng):
    """An eggplant: deep purple with a strong sheen."""
    x, y = _xy(n)
    out = _tone(n, rng, C["eggplant_skin"], 0.88, 1.08, 3, 3)
    return mix(out, rgb((200, 170, 220)), (np.exp(-((x - 0.3) / 0.05) ** 2) * 0.5)[..., None])


def chili_skin(n, rng):
    """A chili: shiny red, a few creases along it."""
    x, y = _xy(n)
    out = _tone(n, rng, C["chili_skin"], 0.86, 1.08, 3, 3)
    out = shade(out, 1 - 0.2 * np.exp(-((x * 3 % 1 - 0.5) / 0.05) ** 2))
    return mix(out, rgb((255, 200, 200)), (np.exp(-((x - 0.28) / 0.04) ** 2) * 0.5)[..., None])


def broccoli(n, rng):
    """Broccoli florets: knobbly green buds."""
    return _cells(n, rng, 16, C["broccoli"], (30, 60, 30), 0.35)


# --------------------------------------------------------------------------- baking

def bread_crust(n, rng):
    """A loaf's crust: golden brown, darker in patches, flour dust, a few splits."""
    x, y = _xy(n)
    out = _tone(n, rng, C["bread_crust"], 0.78, 1.12, 3, 6)
    out = mix(out, rgb((236, 226, 206)), (np.clip(fbm(n, rng, 5, 3) - 0.62, 0, 1) * 2)[..., None])
    split = np.abs(y - 0.5 - 0.06 * np.sin(x * 9)) < 0.015
    out[split] = out[split] * 1.3
    return out


def bread_crumb(n, rng):
    """The crumb: cream with holes of every size."""
    out = _tone(n, rng, C["bread_crumb"], 0.92, 1.05, 6, 6)
    f1 = worley(n, 14, rng)[0]
    return shade(out, 0.78 + 0.25 * np.clip(f1 * 2, 0, 1))


def cake_sponge(n, rng):
    """Sponge cake: yellow, fine holes."""
    out = _tone(n, rng, C["cake_sponge"], 0.9, 1.05, 8, 8)
    f1 = worley(n, 24, rng)[0]
    return shade(out, 0.86 + 0.16 * np.clip(f1 * 2, 0, 1))


def frosting_pink(n, rng):
    """Pink frosting, smoothed with swirls."""
    x, y = _xy(n)
    out = _tone(n, rng, C["frosting_pink"], 0.95, 1.04, 3, 2)
    return shade(out, 1 + 0.06 * np.sin((x + y + fbm(n, rng, 2, 3)) * 24))


def frosting_white(n, rng):
    """White frosting, smoothed with swirls."""
    x, y = _xy(n)
    out = _tone(n, rng, C["frosting_white"], 0.95, 1.02, 3, 2)
    return shade(out, 1 + 0.05 * np.sin((x - y + fbm(n, rng, 2, 3)) * 24))


def chocolate(n, rng):
    """Dark chocolate: a little gloss."""
    x, y = _xy(n)
    return _gloss(_tone(n, rng, C["chocolate"], 0.9, 1.08, 3, 3), x, y, 0.3, 0.3, 0.2, 0.15)


def sprinkles(n, rng):
    """Frosting covered in coloured sprinkles."""
    x, y = _xy(n)
    out = _tone(n, rng, C["sprinkles"], 0.95, 1.04, 3, 2)
    cols = [(230, 60, 60), (60, 130, 230), (250, 210, 50), (80, 190, 90), (250, 250, 250), (180, 80, 200)]
    for _ in range(90):
        cx, cy, a = rng.random(), rng.random(), rng.uniform(0, np.pi)
        ca, sa = np.cos(a), np.sin(a)
        for ox in (-1, 0, 1):
            dx, dy = x - cx - ox, y - cy
            u, v = dx * ca + dy * sa, -dx * sa + dy * ca
            d = np.maximum(np.abs(u) - 0.025, np.abs(v) - 0.008)
            out = _paint(out, _cov(d, n), cols[int(rng.integers(len(cols)))])
    return out


def pie_lattice(n, rng):
    """A lattice pie top: woven pastry strips over dark red filling."""
    x, y = _xy(n)
    out = _tone(n, rng, (130, 30, 50), 0.8, 1.1, 4, 4)
    pastry = _tone(n, rng, C["pie_lattice"], 0.85, 1.1, 4, 6)
    k = 4
    sx, sy = (x * k) % 1, (y * k) % 1
    hx = np.abs(sx - 0.5) < 0.3
    hy = np.abs(sy - 0.5) < 0.3
    over = (np.floor(x * k) + np.floor(y * k)) % 2 == 0
    top_x = hx & (~hy | over)
    top_y = hy & (~hx | ~over)
    out = np.where((hx | hy)[..., None], pastry, out)
    edge_x = hx & (np.abs(sx - 0.5) > 0.24) & top_x
    edge_y = hy & (np.abs(sy - 0.5) > 0.24) & top_y
    return np.where((edge_x | edge_y)[..., None], shade(pastry, 0.75), out)


def donut_glaze(n, rng):
    """Pink glaze with a drip edge along the bottom and dough below it."""
    x, y = _xy(n)
    out = _tone(n, rng, (220, 160, 90), 0.86, 1.06, 4, 4)
    edge = 0.72 + 0.06 * np.sin(x * np.pi * 10) + 0.04 * fbm(n, rng, 6, 2)
    glaze = _gloss(_tone(n, rng, C["donut_glaze"], 0.96, 1.04, 3, 2), x, y, 0.4, 0.3, 0.2, 0.3)
    return np.where((y < edge)[..., None], glaze, out)


def cookie_dough(n, rng):
    """A baked cookie: cracked golden dough with chocolate chips."""
    out = _tone(n, rng, C["cookie_dough"], 0.84, 1.1, 5, 8)
    f1, f2, _ = worley(n, 6, rng)
    out = shade(out, 1 - 0.2 * np.clip(1 - (f2 - f1) * 8, 0, 1))
    return _dots(n, rng, out, 12, 0.025, 0.04, C["chocolate"], 1.2)


def pastry_flaky(n, rng):
    """Flaky pastry: thin golden layers, browner at the edges of each flake."""
    x, y = _xy(n)
    out = _tone(n, rng, C["pastry_flaky"], 0.86, 1.1, 4, 6)
    layers = np.sin((y + 0.04 * fbm(n, rng, 4, 3)) * np.pi * 26)
    return shade(out, 0.9 + 0.14 * layers)


# --------------------------------------------------------------------------- meals

def burger_bun(n, rng):
    """A bun top: glossy brown with sesame seeds."""
    x, y = _xy(n)
    out = _gloss(_tone(n, rng, C["burger_bun"], 0.86, 1.08, 3, 4), x, y, 0.4, 0.35, 0.18, 0.25)
    return _dots(n, rng, out, 30, 0.008, 0.01, (246, 232, 196), 0.5)


def patty(n, rng):
    """A grilled patty: rough brown with char lines."""
    x, y = _xy(n)
    out = _tone(n, rng, C["patty"], 0.75, 1.15, 8, 12)
    grill = np.abs(((x + y) * 5) % 1 - 0.5) < 0.06
    return np.where(grill[..., None], shade(out, 0.45), out)


def lettuce(n, rng):
    """Lettuce: ruffled green with pale veins."""
    x, y = _xy(n)
    out = _tone(n, rng, C["lettuce"], 0.82, 1.12, 4, 4)
    vein = np.exp(-((np.sin((x + 0.1 * fbm(n, rng, 3, 2)) * np.pi * 5)) / 0.1) ** 2)
    return mix(out, rgb((210, 236, 170)), (vein * 0.6)[..., None])


def pizza_top(n, rng):
    """A pizza's top: melted cheese over red sauce, pepperoni and basil."""
    x, y = _xy(n)
    out = _tone(n, rng, (190, 50, 30), 0.85, 1.1, 4, 4)
    cheese = fbm(n, rng, 5, 4) > 0.42
    out = np.where(cheese[..., None], _tone(n, rng, C["pizza_top"], 0.86, 1.08, 6, 6), out)
    out = _dots(n, rng, out, 6, 0.06, 0.075, (170, 40, 40))
    return _dots(n, rng, out, 5, 0.02, 0.03, (50, 110, 40), 1.6)


def rice_grains(n, rng):
    """Cooked rice: packed white grains."""
    x, y = _xy(n)
    out = _tone(n, rng, C["rice_grains"], 0.9, 1.02, 6, 4)
    for _ in range(140):
        cx, cy, a = rng.random(), rng.random(), rng.uniform(0, np.pi)
        ca, sa = np.cos(a), np.sin(a)
        dx, dy = (x - cx + 0.5) % 1 - 0.5, (y - cy + 0.5) % 1 - 0.5
        d = np.hypot((dx * ca + dy * sa) / 2.4, -dx * sa + dy * ca) - 0.012
        out = mix(out, rgb((214, 212, 204)), np.clip(1 - np.abs(d) * n * 0.9, 0, 1)[..., None] * 0.5)
    return out


def nori(n, rng):
    """Nori: near black green with a pressed texture."""
    x, y = _xy(n)
    out = _tone(n, rng, C["nori"], 0.8, 1.2, 8, 10)
    return shade(out, 1 + 0.08 * np.sin(y * np.pi * 40))


def salmon_flesh(n, rng):
    """Salmon: orange flesh with pale fat bands."""
    x, y = _xy(n)
    out = _tone(n, rng, C["salmon_flesh"], 0.92, 1.06, 4, 4)
    band = np.abs(np.sin((y + 0.15 * x + 0.02 * fbm(n, rng, 3, 2)) * np.pi * 8))
    return mix(out, rgb((250, 224, 210)), np.clip(1 - band * 12, 0, 1)[..., None] * 0.9)


def noodles(n, rng):
    """A tangle of noodles."""
    x, y = _xy(n)
    out = shade(_fill(n, C["noodles"]), 0.55)
    for _ in range(28):
        p0, amp, f, ph = rng.random(), rng.uniform(0.02, 0.08), rng.uniform(4, 10), rng.uniform(0, 6)
        d = np.abs(((y - p0 - amp * np.sin(x * f + ph)) + 0.5) % 1 - 0.5) - 0.018
        k = rng.uniform(0.88, 1.06)
        out = _paint(out, _cov(d, n), tuple(min(255, int(c * k)) for c in C["noodles"]))
    return out


def broth(n, rng):
    """Broth: amber with drops of oil."""
    out = _liquid(n, rng, C["broth"], 0.1)
    return _dots(n, rng, out, 20, 0.006, 0.02, (230, 190, 100))


def steak_raw(n, rng):
    """Raw steak: red with white marbling."""
    out = _tone(n, rng, C["steak_raw"], 0.86, 1.08, 4, 6)
    m = np.abs(fbm(n, rng, 6, 4) - 0.5)
    return mix(out, rgb((240, 220, 210)), np.clip(1 - m * 30, 0, 1)[..., None] * 0.85)


def steak_seared(n, rng):
    """A seared steak: crusted brown with grill marks."""
    x, y = _xy(n)
    out = _tone(n, rng, C["steak_seared"], 0.8, 1.12, 8, 10)
    grill = np.abs(((x - y) * 4) % 1 - 0.5) < 0.05
    return np.where(grill[..., None], shade(out, 0.4), out)


def roast_skin(n, rng):
    """Roast poultry skin: crisp golden with dimples."""
    x, y = _xy(n)
    f1 = worley(n, 16, rng)[0]
    out = shade(_tone(n, rng, C["roast_skin"], 0.8, 1.12, 4, 6), 0.82 + 0.25 * np.clip(f1, 0, 1))
    return _gloss(out, x, y, 0.35, 0.3, 0.2, 0.25)


def egg_white(n, rng):
    """Cooked egg white: white, a little browned lace at the edge."""
    x, y = _xy(n)
    out = _tone(n, rng, C["egg_white"], 0.95, 1.02, 3, 2)
    lace = np.clip((np.hypot(x - 0.5, y - 0.5) - 0.42) * 10, 0, 1) * (fbm(n, rng, 8, 3) > 0.45)
    return mix(out, rgb((200, 150, 80)), (lace * 0.7)[..., None])


def egg_yolk(n, rng):
    """A yolk: glossy orange yellow."""
    x, y = _xy(n)
    return _gloss(_tone(n, rng, C["egg_yolk"], 0.92, 1.06, 2, 2), x, y, 0.35, 0.35, 0.12, 0.5)


def pancake(n, rng):
    """A pancake: golden brown, darker freckles from the pan."""
    out = _tone(n, rng, C["pancake"], 0.85, 1.08, 4, 5)
    spots = np.clip(fbm(n, rng, 10, 3) - 0.55, 0, 1) * 2.4
    return mix(out, rgb((140, 80, 30)), spots[..., None])


def maple_syrup(n, rng):
    """Syrup: deep amber, glossy streaks."""
    x, y = _xy(n)
    out = _liquid(n, rng, C["maple_syrup"], 0.15)
    return _gloss(out, x, y, 0.4, 0.4, 0.2, 0.3)


def sausage_skin(n, rng):
    """A sausage: browned, shiny, a few crinkles."""
    x, y = _xy(n)
    out = _tone(n, rng, C["sausage_skin"], 0.82, 1.1, 4, 6)
    out = shade(out, 1 - 0.15 * np.clip(np.sin((y + 0.05 * fbm(n, rng, 4, 2)) * np.pi * 14) - 0.7, 0, 1) * 3)
    return mix(out, rgb((240, 200, 170)), (np.exp(-((x - 0.3) / 0.05) ** 2) * 0.4)[..., None])


def bacon(n, rng):
    """Bacon: wavy bands of pink lean and white fat."""
    x, y = _xy(n)
    out = _tone(n, rng, C["bacon"], 0.86, 1.08, 4, 6)
    w = np.sin((y + 0.05 * np.sin(x * 12)) * np.pi * 6)
    return mix(out, rgb((240, 220, 200)), np.clip(w * 3 - 1.5, 0, 1)[..., None])


# --------------------------------------------------------------------------- drinks

def coffee(n, rng):
    """Black coffee with a ring of crema at the cup's edge."""
    return _liquid(n, rng, C["coffee"], 0.08, (150, 100, 60))


def tea(n, rng):
    """Tea: clear amber brown."""
    x, y = _xy(n)
    return _gloss(_liquid(n, rng, C["tea"], 0.06), x, y, 0.35, 0.35, 0.15, 0.25)


def wine_red(n, rng):
    """Red wine: deep red, paler at the rim."""
    return _liquid(n, rng, C["wine_red"], 0.06, (170, 50, 70))


def milk(n, rng):
    """Milk."""
    return _liquid(n, rng, C["milk"], 0.03)


def orange_juice(n, rng):
    """Orange juice with flecks of pulp."""
    out = _liquid(n, rng, C["orange_juice"], 0.08)
    return _dots(n, rng, out, 40, 0.003, 0.008, (255, 200, 90), 0.6)


def soda_label(n, rng):
    """A soda can's label: red with a white wave and the word FIZZ."""
    x, y = _xy(n)
    out = _tone(n, rng, C["soda_label"], 0.95, 1.04, 3, 2)
    wave = np.abs(y - 0.62 - 0.06 * np.sin(x * np.pi * 4)) < 0.04
    out[wave] = rgb((250, 250, 250))[0, 0]
    _text(out, "FIZZ", (250, 250, 250), 0.5, 0.36, 0.7, 0.22)
    return _gloss(out, x, y, 0.2, 0.5, 0.08, 0.3)


def bottle_green(n, rng):
    """Green bottle glass, with a streak of light down it."""
    x, y = _xy(n)
    out = _tone(n, rng, C["bottle_green"], 0.9, 1.06, 2, 2)
    return mix(out, rgb((200, 240, 210)), (np.exp(-((x - 0.3) / 0.04) ** 2) * 0.55)[..., None])


def foam(n, rng):
    """Froth: packed bubbles."""
    return _cells(n, rng, 20, C["foam"], (200, 180, 150), 0.12)


# --------------------------------------------------------------------------- kitchen

def plate_rim(n, rng):
    """A plate: white glaze, a blue band near the edge (the edge at v = 1)."""
    x, y = _xy(n)
    out = _tone(n, rng, C["plate_rim"], 0.96, 1.02, 3, 2)
    band = (np.abs(y - 0.82) < 0.03) | (np.abs(y - 0.9) < 0.01)
    out[band] = rgb((50, 80, 160))[0, 0]
    return out


def gingham(n, rng):
    """A red and white gingham cloth."""
    x, y = _xy(n)
    k = 8
    a = ((x * k) % 1) < 0.5
    b = ((y * k) % 1) < 0.5
    out = _tone(n, rng, (246, 244, 240), 0.95, 1.02, 3, 3)
    out = np.where((a ^ b)[..., None], mix(out, rgb(C["gingham"]), 0.55), out)
    out = np.where((a & b)[..., None], _fill(n, C["gingham"]), out)
    return shade(out, 0.94 + 0.08 * fbm(n, rng, 4, 3))


def enamel_red(n, rng):
    """Red enamel: glossy, a few chips showing black."""
    x, y = _xy(n)
    out = _gloss(_tone(n, rng, C["enamel_red"], 0.92, 1.06, 3, 2), x, y, 0.3, 0.3, 0.2, 0.3)
    return _dots(n, rng, out, 4, 0.006, 0.014, (30, 30, 34))


def stove_top(n, rng):
    """A stove top: dark glass with four ringed burners."""
    x, y = _xy(n)
    out = _tone(n, rng, C["stove_top"], 0.92, 1.06, 3, 3)
    for cx, cy, r in ((0.28, 0.28, 0.17), (0.72, 0.3, 0.13), (0.28, 0.72, 0.13), (0.72, 0.72, 0.17)):
        d = np.hypot(x - cx, y - cy)
        ring = (np.abs(d - r) < 0.012) | (np.abs(d - r * 0.55) < 0.01)
        out[ring] = rgb((110, 110, 116))[0, 0]
    return out


def oven_window(n, rng):
    """An oven door: dark glass in a steel frame, a handle bar along the top."""
    x, y = _xy(n)
    out = _tone(n, rng, (190, 192, 196), 0.94, 1.04, 3, 3)
    glass = np.maximum(np.abs(x - 0.5) - 0.36, np.abs(y - 0.58) - 0.3)
    out = _paint(out, _cov(glass, n), C["oven_window"])
    out = mix(out, rgb((120, 70, 40)), (np.clip(-glass * 4, 0, 1) * 0.25 * np.exp(-((y - 0.8) / 0.2) ** 2))[..., None])
    handle = np.maximum(np.abs(x - 0.5) - 0.34, np.abs(y - 0.12) - 0.03)
    return _paint(out, _cov(handle, n), (230, 232, 236))


def fridge_white(n, rng):
    """A fridge's door: white enamel, a seam and a long handle."""
    x, y = _xy(n)
    out = _tone(n, rng, C["fridge_white"], 0.95, 1.02, 3, 2)
    out[np.abs(y - 0.33) < 0.006] = rgb((150, 150, 156))[0, 0]
    handle = np.maximum(np.abs(x - 0.86) - 0.02, np.minimum(np.abs(y - 0.18) - 0.1, np.abs(y - 0.6) - 0.2))
    return _paint(out, _cov(handle, n), (180, 184, 190))


def price_tag(n, rng):
    """A market price card: a border and a price."""
    x, y = _xy(n)
    out = _tone(n, rng, C["price_tag"], 0.94, 1.04, 3, 3)
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    out = _paint(out, _cov(edge - 0.05, n), (40, 120, 60))
    _text(out, "$1.99", (200, 40, 30), 0.5, 0.5, 0.8, 0.45)
    return out


PAINTERS = {k: v for k, v in globals().items() if k in C}
