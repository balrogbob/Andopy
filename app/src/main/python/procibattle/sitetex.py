"""Atlas tiles for building sites, in the "urban" layout: machine paint,
tracks and tyres, steel, rebar, timber sheets, fences and netting, site
signs and hoardings, containers, cast concrete, blocks, bags, sand and mud.
Needs numpy.

Painters take the tile size and a numpy Generator and return an n x n x 3
float image, or n x n x 4 for the see-through (cutout) materials, whose
fourth channel is the alpha: 255 for wire or cloth, 0 for the holes. The
colour under a hole is the material's own colour, so filtering does not
bleed dark fringes.
"""

import numpy as np

from . import atlas
from .noise import blur, fbm, mix, palette, rgb, shade, speckle, worley
from .urbantex import _cov, _fill, _sd_poly, _text, _xy

C = atlas.URBAN_COLOURS

HOARDING_WORDS = ["NEW HOMES", "COMING SOON", "WORKS AHEAD", "KEEP OUT", "SITE OFFICE", "BUILDING WORKS",
                  "NEW OFFICES", "RENEWAL", "FUTURE PARK", "PHASE TWO"]
_SYL = ["MOR", "TAN", "BRI", "COR", "VEL", "DUN", "ARK", "SEL", "HOL", "GRA", "PEN", "ROX"]


def _rand(seed_field):
    """A hash of an integer field into [0, 1) (stable per cell)."""
    return (np.sin(seed_field * 12.9898 + 78.233) * 43758.5453) % 1.0


def _wear(img, rng, dirt=(96, 80, 60), amount=0.35, bottom=True):
    """Scuffs, chips and dirt that collects towards the bottom of the tile."""
    n = img.shape[0]
    x, y = _xy(n)
    grime = fbm(n, rng, 4, 5)
    t = np.clip((grime - 0.55) * 3.0, 0, 1) * amount
    if bottom:
        t = np.clip(t + np.clip(y - 0.6, 0, 1) * amount * 1.2 * grime, 0, 1)
    out = mix(img, rgb(dirt), t)
    chips = rng.random((n, n)) > 0.992
    out[chips] = rgb((70, 70, 72))[0, 0]
    return out


def _paint(n, rng, colour, wear=0.3):
    out = shade(_fill(n, colour), 0.9 + 0.14 * fbm(n, rng, 3, 4))
    return _wear(out, rng, amount=wear) + speckle(n, rng, 4)[:, :, None]


def machine_yellow(n, rng):
    return _paint(n, rng, C["machine_yellow"], 0.35)


def primer(n, rng):
    out = shade(_fill(n, C["primer"]), 0.82 + 0.3 * fbm(n, rng, 6, 5))
    return out + speckle(n, rng, 10)[:, :, None]


def galvanised(n, rng):
    _, _, ids = worley(n, 10, rng)
    spangle = (ids % 7) / 7.0
    out = shade(_fill(n, C["galvanised"]), 0.88 + 0.12 * spangle + 0.06 * fbm(n, rng, 3, 3))
    return out + speckle(n, rng, 5)[:, :, None]


def rebar(n, rng):
    """Ribbed bars running along u (four to a tile), rusty."""
    x, y = _xy(n)
    k = 4
    fy = (y * k) % 1.0
    round_ = np.sqrt(np.clip(1 - ((fy - 0.5) * 2) ** 2, 0, 1))
    ribs = ((x * 24 + fy * 0.6) % 1.0) < 0.25
    base = palette(fbm(n, rng, 4, 4), [(0.0, (92, 52, 34)), (0.6, (128, 70, 40)), (1.0, (150, 96, 60))])
    out = shade(base, 0.45 + 0.65 * round_ + 0.15 * ribs)
    return out + speckle(n, rng, 8)[:, :, None]


def track(n, rng):
    """Crawler track shoes: plates across u with a raised grouser, 4 per tile along v."""
    x, y = _xy(n)
    k = 4
    fy = (y * k) % 1.0
    out = shade(_fill(n, C["track"]), 0.8 + 0.2 * fbm(n, rng, 3, 3))
    out[fy < 0.08] *= 0.45                      # gap between shoes
    grouser = (fy > 0.4) & (fy < 0.6)
    out[grouser] *= 1.35
    out[(fy > 0.6) & (fy < 0.66)] *= 0.6
    out[(x < 0.06) | (x > 0.94)] *= 0.7         # links at the edges
    return _wear(out, rng, (110, 90, 64), 0.25, bottom=False) + speckle(n, rng, 6)[:, :, None]


def tyre(n, rng):
    """Chunky off-road lugs in a chevron, along v."""
    x, y = _xy(n)
    k = 4
    chev = (y * k + np.abs(x - 0.5) * 1.2) % 1.0
    lug = (chev < 0.45) & (np.abs(x - 0.5) > 0.06)
    out = shade(_fill(n, C["tyre"]), 0.7 + 0.12 * fbm(n, rng, 3, 3))
    out[lug] *= 1.55
    out[lug & (chev < 0.08)] *= 1.2
    return out + speckle(n, rng, 5)[:, :, None]


def plywood(n, rng):
    x, y = _xy(n)
    grain = fbm(n, rng, 3, 5, stretch=(1, 10))
    out = palette(grain, [(0.0, (186, 150, 100)), (0.5, (210, 176, 124)), (1.0, (226, 198, 150))])
    f1, _, _ = worley(n, 3, rng)
    knot = np.clip(1 - f1 * 6, 0, 1)
    out = mix(out, rgb((150, 110, 66)), knot * 0.6)
    out[(x < 0.012) | (y < 0.012)] *= 0.75      # sheet edges every tile (1.2 x 2.4 m sheets at 2 tiles)
    return out + speckle(n, rng, 5)[:, :, None]


def osb(n, rng):
    """Oriented strand board: overlapping flakes of tan and brown."""
    out = _fill(n, C["osb"])
    k = max(8, n // 4)
    for _ in range(k * 3):
        w, h = rng.integers(2, max(3, n // 6)), rng.integers(1, max(2, n // 16))
        if rng.random() < 0.5:
            w, h = h, w
        x0, y0 = rng.integers(0, n), rng.integers(0, n)
        tone = rng.uniform(0.75, 1.2)
        ys = np.arange(y0, y0 + h) % n
        xs = np.arange(x0, x0 + w) % n
        out[np.ix_(ys, xs)] = rgb(C["osb"])[0, 0] * tone
    return blur(out, 1) * 0.6 + out * 0.4 + speckle(n, rng, 6)[:, :, None]


def chainlink(n, rng):
    """Diamond wire mesh (cutout): 8 diamonds per tile each way."""
    x, y = _xy(n)
    k = 8
    a = ((x + y) * k / 2) % 1.0
    b = ((x - y) * k / 2) % 1.0
    d = np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b))
    wire = d < max(0.06, 1.0 / n * k * 0.6)
    out = shade(_fill(n, C["chainlink"]), 0.85 + 0.2 * fbm(n, rng, 3, 3))
    alpha = np.where(wire, 255.0, 0.0)
    return np.concatenate([out, alpha[..., None]], -1)


def weld_mesh(n, rng):
    """Welded square mesh for temporary fence panels and rebar mats (cutout)."""
    x, y = _xy(n)
    kx, ky = 4, 8
    fx, fy = (x * kx) % 1.0, (y * ky) % 1.0
    w = max(0.04, 1.5 / n * kx)
    wire = (fx < w) | (fy < w * ky / kx)
    out = shade(_fill(n, C["weld_mesh"]), 0.85 + 0.2 * fbm(n, rng, 3, 3))
    out[wire & ((fx < w) & (fy < w * ky / kx))] *= 0.8   # weld blobs
    alpha = np.where(wire, 255.0, 0.0)
    return np.concatenate([out, alpha[..., None]], -1)


def netting(n, rng):
    """Green debris netting on scaffolds: a fine weave with small holes (cutout)."""
    x, y = _xy(n)
    k = max(8, n // 4)
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    hole = (fx > 0.5) & (fy > 0.5)
    out = shade(_fill(n, C["netting"]), 0.8 + 0.3 * fbm(n, rng, 3, 4, stretch=(1, 3)))
    out[(fx < 0.5) ^ (fy < 0.5)] *= 0.88
    alpha = np.where(hole, 0.0, 255.0)
    return np.concatenate([out, alpha[..., None]], -1)


def tarp_blue(n, rng):
    x, y = _xy(n)
    creases = fbm(n, rng, 3, 4, stretch=(1, 2))
    out = shade(_fill(n, C["tarp_blue"]), 0.72 + 0.45 * creases)
    weave = ((np.floor(x * n / 2) + np.floor(y * n / 2)) % 2) * 0.04
    return shade(out, 1 - weave) + speckle(n, rng, 4)[:, :, None]


def sand(n, rng):
    t = fbm(n, rng, 6, 5)
    out = palette(t, [(0.0, (180, 150, 104)), (0.5, (204, 176, 128)), (1.0, (224, 200, 150))])
    return out + speckle(n, rng, 18)[:, :, None]


def mud(n, rng):
    """Churned site mud with tyre ruts along v."""
    x, y = _xy(n)
    t = fbm(n, rng, 5, 5)
    out = palette(t, [(0.0, (70, 54, 38)), (0.5, (98, 76, 54)), (1.0, (126, 104, 78))])
    ruts = np.zeros((n, n))
    for cx in (0.28, 0.72):
        ruts += np.clip(1 - np.abs(x - cx) * 14, 0, 1)
    treads = (((y * 16) % 1.0) < 0.5) & (ruts > 0.3)
    out = shade(out, 1 - 0.25 * ruts)
    out[treads] *= 0.85
    wet = fbm(n, rng, 3, 3) > 0.68
    out[wet] = mix(out[wet], rgb((60, 58, 52))[0, 0], 0.5) + 18
    return out + speckle(n, rng, 10)[:, :, None]


def _container(n, rng, colour):
    """Corrugated container steel: ribs along v, rust streaks running down."""
    x, y = _xy(n)
    k = 8
    rib = np.abs(((x * k) % 1.0) - 0.5) * 2
    out = shade(_fill(n, colour), 0.72 + 0.36 * (rib > 0.5) + 0.08 * rib)
    streaks = fbm(n, rng, 2, 3, stretch=(6, 1))
    rust = np.clip((streaks - 0.6) * 3, 0, 1) * np.clip(y * 1.2, 0, 1)
    out = mix(out, rgb((120, 66, 36)), rust * 0.6)
    return out + speckle(n, rng, 5)[:, :, None]


def container_red(n, rng):
    return _container(n, rng, C["container_red"])


def container_blue(n, rng):
    return _container(n, rng, C["container_blue"])


def container_green(n, rng):
    return _container(n, rng, C["container_green"])


def cabin(n, rng):
    """Site cabin wall: white profiled sheet with horizontal ribs, a little grimy."""
    x, y = _xy(n)
    k = 6
    fy = (y * k) % 1.0
    out = shade(_fill(n, C["cabin"]), 0.9 + 0.1 * (fy > 0.5))
    out[fy < 0.06] *= 0.78
    return _wear(out, rng, (120, 112, 96), 0.25)


def cast_concrete(n, rng):
    """Concrete cast in formwork: panel seams every half tile and tie holes."""
    x, y = _xy(n)
    out = shade(_fill(n, C["cast_concrete"]), 0.86 + 0.18 * fbm(n, rng, 4, 5))
    k = 2
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    out[(fx < 0.012) | (fy < 0.012)] *= 0.8
    for hx in (0.25, 0.75):
        for hy in (0.25, 0.75):
            d = np.hypot(fx - hx, fy - hy)
            out[d < 0.035] *= 0.55
    pits = rng.random((n, n)) > 0.985
    out[pits] *= 0.7
    return out + speckle(n, rng, 8)[:, :, None]


def blocks(n, rng):
    """Concrete blocks (440 x 215 mm) in running bond: 2 blocks across, 4 courses."""
    x, y = _xy(n)
    cols, rows = 2, 4
    row = np.floor(y * rows)
    fx = (x * cols + 0.5 * (row % 2)) % 1.0
    fy = (y * rows) % 1.0
    cell = np.floor(x * cols + 0.5 * (row % 2)) + 7 * row
    tone = 0.9 + 0.14 * _rand(cell)
    out = shade(_fill(n, C["blocks"]), tone * (0.92 + 0.12 * fbm(n, rng, 6, 4)))
    joint = (fx < 0.025) | (fy < 0.05)
    out[joint] = rgb((150, 148, 140))[0, 0]
    return out + speckle(n, rng, 16)[:, :, None]


def bags(n, rng):
    """Stacked paper cement bags: 2 x 4 per tile, with a printed band."""
    x, y = _xy(n)
    cols, rows = 2, 4
    row = np.floor(y * rows)
    fx = (x * cols + 0.5 * (row % 2)) % 1.0
    fy = (y * rows) % 1.0
    bulge = np.sqrt(np.clip(1 - ((fx - 0.5) * 2) ** 2, 0, 1)) * np.sqrt(np.clip(1 - ((fy - 0.5) * 2) ** 2, 0, 1))
    out = shade(_fill(n, C["bags"]), 0.62 + 0.45 * bulge)
    band = (np.abs(fy - 0.5) < 0.12) & (np.abs(fx - 0.5) < 0.35)
    out[band] = mix(out[band], rgb((180, 50, 40))[0, 0], 0.75)
    return out + speckle(n, rng, 6)[:, :, None]


def lumber(n, rng):
    """End grain of sawn timber: a 4 x 4 grid of square ends with growth rings."""
    x, y = _xy(n)
    k = 4
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    cell = np.floor(x * k) + 5 * np.floor(y * k)
    cx, cy = _rand(cell) * 1.6 - 0.3, _rand(cell + 0.37) * 1.6 - 0.3
    r = np.hypot(fx - cx, fy - cy)
    rings = (np.sin(r * 60 + _rand(cell + 0.71) * 6) + 1) / 2
    out = palette(rings * 0.6 + 0.2 * fbm(n, rng, 4, 3),
                  [(0.0, (176, 136, 86)), (0.5, (204, 166, 112)), (1.0, (222, 190, 140))])
    out[(fx < 0.04) | (fy < 0.04)] = rgb((70, 56, 40))[0, 0]
    return out + speckle(n, rng, 5)[:, :, None]


def stripe_red(n, rng):
    x, y = _xy(n)
    band = ((x + y) * 2) % 1.0 < 0.5
    out = np.where(band[..., None], rgb((200, 34, 30)), rgb((236, 234, 228)))
    return _wear(out.astype(float), rng, (110, 100, 90), 0.2) + speckle(n, rng, 4)[:, :, None]


def _brand(rng):
    from .lettering import made_up_name
    return made_up_name(rng, 2, limit=6, pool=_SYL) + rng.choice([" BUILD", " & SONS", " GROUP", " WORKS"])


def hoarding(n, rng):
    """A painted site hoarding: one colour, a light band with a made-up builder's
    name and a slogan. One tile spans a 2.4 m panel, edge to edge."""
    x, y = _xy(n)
    base = [(30, 70, 52), (34, 52, 96), (60, 60, 64), (120, 30, 36)][rng.integers(4)]
    out = shade(_fill(n, base), 0.92 + 0.1 * fbm(n, rng, 3, 4))
    band = (y > 0.3) & (y < 0.62)
    out[band] = rgb((232, 230, 222))[0, 0]
    out[(y > 0.3) & (y < 0.33)] = rgb((236, 190, 40))[0, 0]
    _text(out, _brand(rng), base, 0.5, 0.42, 0.92, 0.11)
    _text(out, HOARDING_WORDS[rng.integers(len(HOARDING_WORDS))], (40, 40, 44), 0.5, 0.545, 0.94, 0.095)
    out[(x < 0.01) | (x > 0.99)] *= 0.6
    return out + speckle(n, rng, 4)[:, :, None]


def site_sign(n, rng):
    """A white board of safety pictograms (made-up, generic): blue 'wear' discs,
    a yellow warning triangle and a red no-entry disc, with a title bar."""
    x, y = _xy(n)
    out = _fill(n, (240, 240, 236))
    out[y < 0.2] = rgb((32, 92, 168))[0, 0]
    _text(out, "SAFETY FIRST", (255, 255, 255), 0.5, 0.1, 0.84, 0.1)
    for i, (cx, cy) in enumerate([(0.2, 0.42), (0.5, 0.42), (0.8, 0.42), (0.2, 0.75), (0.5, 0.75), (0.8, 0.75)]):
        d = np.hypot(x - cx, y - cy) - 0.12
        if i < 3:   # blue discs: a hard hat, boots, a vest
            out = mix(out, rgb((32, 92, 168)), _cov(d, n))
            if i == 0:
                dome = (np.hypot(x - cx, (y - cy - 0.01) * 1.3) < 0.07) & (y < cy + 0.01)
                out[dome] = rgb((255, 255, 255))[0, 0]
                brim = (np.abs(y - (cy + 0.02)) < 0.012) & (np.abs(x - cx) < 0.09)
                out[brim] = rgb((255, 255, 255))[0, 0]
            elif i == 1:
                boot = ((np.abs(x - cx + 0.02) < 0.025) & (y > cy - 0.07) & (y < cy + 0.05)) | \
                       ((np.abs(y - cy - 0.035) < 0.02) & (x > cx - 0.05) & (x < cx + 0.06))
                out[boot] = rgb((255, 255, 255))[0, 0]
            else:
                vest = (np.abs(x - cx) < 0.06) & (np.abs(y - cy) < 0.07) & ~((np.abs(x - cx) < 0.02) & (y < cy))
                out[vest] = rgb((255, 255, 255))[0, 0]
        elif i == 3:  # yellow triangle with a mark
            tri = [(cx, cy - 0.13), (cx + 0.13, cy + 0.1), (cx - 0.13, cy + 0.1)]
            d = _sd_poly(x, y, tri)
            out = mix(out, rgb((30, 30, 30)), _cov(d, n))
            out = mix(out, rgb((240, 196, 30)), _cov(d + 0.02, n))
            mark = ((np.abs(x - cx) < 0.012) & (y > cy - 0.05) & (y < cy + 0.03)) | (np.hypot(x - cx, y - cy - 0.06) < 0.014)
            out[mark] = rgb((30, 30, 30))[0, 0]
        elif i == 4:  # red no-entry disc
            out = mix(out, rgb((200, 30, 34)), _cov(d, n))
            bar = (np.abs(y - cy) < 0.025) & (np.abs(x - cx) < 0.08)
            out[bar] = rgb((255, 255, 255))[0, 0]
        else:          # green first-aid square
            sq = (np.abs(x - cx) < 0.11) & (np.abs(y - cy) < 0.11)
            out[sq] = rgb((30, 140, 70))[0, 0]
            cross = ((np.abs(x - cx) < 0.025) & (np.abs(y - cy) < 0.07)) | ((np.abs(y - cy) < 0.025) & (np.abs(x - cx) < 0.07))
            out[cross] = rgb((255, 255, 255))[0, 0]
    out[(x < 0.015) | (x > 0.985) | (y < 0.015) | (y > 0.985)] = rgb((120, 122, 126))[0, 0]
    return out


PAINTERS = {
    "machine_yellow": machine_yellow, "primer": primer, "galvanised": galvanised, "rebar": rebar,
    "track": track, "tyre": tyre, "plywood": plywood, "osb": osb, "chainlink": chainlink,
    "weld_mesh": weld_mesh, "netting": netting, "tarp_blue": tarp_blue, "sand": sand, "mud": mud,
    "container_red": container_red, "container_blue": container_blue, "container_green": container_green,
    "cabin": cabin, "cast_concrete": cast_concrete, "blocks": blocks, "bags": bags, "lumber": lumber,
    "stripe_red": stripe_red, "hoarding": hoarding, "site_sign": site_sign,
}
