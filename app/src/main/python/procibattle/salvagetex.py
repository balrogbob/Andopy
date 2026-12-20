"""Atlas tiles of the salvage layout (the wasteland and steampunk kits) that
no other atlas has: riveted scrap panels, wrecked cars' faded paint over
rust, flaking rust, barbed wire, bullet-pocked plate, a bunker door and duct
tape; wasteland dust, drifts, scorched earth, a cracked road, dead grass and
bleached dead wood; glowing radiation and its sludge; a radiation barrel,
a painted skull warning, scrawled signs, tattered cloth, a patched tarp and
a mutant's blotchy hide. For steampunk: polished riveted brass, verdigris
copper, brass gears, a pressure gauge's face, black boiler iron, cast iron,
a brass grille, a copper coil and a clock dial; an airship's envelope in tan
and red with its seams, a laminated propeller; quilted leather, velvet,
damask wallpaper, sooty brick and a blueprint; and the glows of a furnace,
of the aether and of a spark gap. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down), or n x n x 4 for the cut-out
barbed wire. The kits lay their models' UVs on face by face, so these are
patterns that repeat, not pictures, except the signs and dials.
"""

import numpy as np

from . import atlas
from .lettering import rune
from .noise import fbm, mix, rgb, shade, speckle, worley
from .sitetex import _rand, _wear
from .ui import sd_segment
from .urbantex import _cov, _fill, _xy

C = atlas.SALVAGE_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _rust(n, rng, img, amount=0.5, period=5):
    """Rust that eats in from blotches and runs down in streaks."""
    x, y = _xy(n)
    blot = fbm(n, rng, period, 5)
    streak = fbm(n, rng, 2, 4, stretch=(1, 10))
    t = np.clip((blot - (1.0 - amount)) * 4.0, 0, 1) + np.clip((streak - 0.6) * 3.0, 0, 1) * amount * y
    rust = shade(_fill(n, (128, 62, 30)), 0.7 + 0.5 * fbm(n, rng, 9, 3))
    return mix(img, rust, np.clip(t, 0, 1))


def _rivets(img, n, rng, step=0.25, r=0.025, inset=0.06, colour=None, edges=True):
    """Rows of round rivet heads along the tile's edges (or a full grid)."""
    x, y = _xy(n)
    base = img.mean(axis=(0, 1)) if colour is None else rgb(colour)[0, 0]
    pts = []
    k = int(round(1 / step))
    for i in range(k):
        t = (i + 0.5) / k
        if edges:
            pts += [(t, inset), (t, 1 - inset), (inset, t), (1 - inset, t)]
        else:
            pts += [(t, (j + 0.5) / k) for j in range(k)]
    for cx, cy in pts:
        d = np.hypot(x - cx, y - cy)
        cov = _cov(d - r, n)
        light = np.clip(1.2 - (y - cy + r) / (2 * r) * 0.6, 0.6, 1.3)
        img = mix(img, shade(base[None, None, :] * np.ones((n, n, 1)), light), cov)
    return img


def _plates(n, rng, colour, k=2, seam=0.012, tint=0.18):
    """A wall of sheet metal plates, each a slightly different shade."""
    x, y = _xy(n)
    i, j = np.floor(x * k), np.floor(y * k)
    tone = _rand(i * 7 + j * 13 + rng.integers(0, 100))
    out = shade(_fill(n, colour), 1.0 - tint + tint * tone + 0.12 * fbm(n, rng, 6, 3))
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    edge = (np.minimum(fx, 1 - fx) < seam * k) | (np.minimum(fy, 1 - fy) < seam * k)
    out[edge] *= 0.55
    return out


def _seams(n, rng, colour, k=3, vertical=True, width=0.02, dark=0.7):
    x, y = _xy(n)
    t = x if vertical else y
    out = _tone(n, rng, colour, 0.9, 1.06, 4, 4)
    f = (t * k) % 1.0
    out[np.minimum(f, 1 - f) < width * k] *= dark
    return out


def _sign(n, rng, board, ink, wear=0.35):
    out = _wear(_tone(n, rng, board, 0.8, 1.08, 3, 8), rng, amount=wear)
    return out, rgb(ink)[0, 0]


# --------------------------------------------------------------------------- scrap and wrecks

def scrap_panel(n, rng):
    """A patchwork of riveted scrap sheets in odd colours, rusting at the seams."""
    x, y = _xy(n)
    out = np.zeros((n, n, 3))
    cuts = sorted(rng.uniform(0.2, 0.8, 2))
    cols = [(128, 104, 86), (96, 110, 120), (150, 130, 96), (110, 116, 92), (140, 90, 70), (120, 120, 116)]
    for a, (x0, x1) in enumerate(((0, cuts[0]), (cuts[0], 1.0))):
        cy = rng.uniform(0.3, 0.7)
        for b, (y0, y1) in enumerate(((0, cy), (cy, 1.0))):
            m = (x >= x0) & (x < x1) & (y >= y0) & (y < y1)
            col = cols[int(rng.integers(0, len(cols)))]
            out[m] = shade(_fill(n, col), 0.85 + 0.2 * fbm(n, rng, 4, 3))[m]
            d = np.minimum(np.minimum(x - x0, x1 - x), np.minimum(y - y0, y1 - y))
            out[m & (d < 0.012)] *= 0.5
    out = _rust(n, rng, out, 0.45)
    return _rivets(out, n, rng, 0.2, 0.018, 0.04, (110, 100, 90)) + speckle(n, rng, 6)[:, :, None]


def _wreck(n, rng, colour):
    """Sun-faded car paint, peeling to primer and rust, with old dents."""
    out = shade(_fill(n, colour), 0.85 + 0.25 * fbm(n, rng, 3, 4))
    out = mix(out, rgb((200, 196, 186)), np.clip(fbm(n, rng, 2, 3) - 0.4, 0, 1) * 0.6)     # bleached
    peel = fbm(n, rng, 6, 5)
    out = mix(out, rgb((150, 146, 136)), np.clip((peel - 0.55) * 8, 0, 1))                  # primer
    out = _rust(n, rng, out, 0.5, 6)
    return out + speckle(n, rng, 6)[:, :, None]


def wreck_red(n, rng):
    """A wrecked car's red paint, faded pink, peeling and rusted."""
    return _wreck(n, rng, C["wreck_red"])


def wreck_blue(n, rng):
    """A wrecked car's blue paint, faded, peeling and rusted."""
    return _wreck(n, rng, C["wreck_blue"])


def wreck_cream(n, rng):
    """A wrecked car's cream paint, faded, peeling and rusted."""
    return _wreck(n, rng, C["wreck_cream"])


def wreck_green(n, rng):
    """A wrecked car's green paint, faded, peeling and rusted."""
    return _wreck(n, rng, C["wreck_green"])


def rust_flake(n, rng):
    """Deep rust: orange and brown scale lifting in flakes, pitted through."""
    f1, f2, ids = worley(n, 10, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, C["rust_flake"]), 0.65 + 0.6 * tone * (0.6 + 0.4 * fbm(n, rng, 5, 3)))
    out[(f2 - f1) < 0.03] *= 0.5
    pits = rng.random((n, n)) > 0.985
    out[pits] = rgb((40, 24, 16))[0, 0]
    return out + speckle(n, rng, 10)[:, :, None]


def barbed_wire(n, rng):
    """Two twisted strands with barbs every so often (cut-out)."""
    x, y = _xy(n)
    alpha = np.zeros((n, n))
    out = _tone(n, rng, C["barbed_wire"], 0.8, 1.1, 4, 6)
    for k, c in enumerate((0.3, 0.72)):
        for s in (0, np.pi):
            yy = c + 0.025 * np.sin(x * np.pi * 12 + s)
            alpha = np.maximum(alpha, _cov(np.abs(y - yy) - 0.012, n))
        for bx in np.arange(0.1 + 0.08 * k, 1.0, 0.25):                 # a barb: two short crossed spikes
            for sx in (-1, 1):
                d = np.abs((x - bx) * sx - (y - c)) / 1.414
                on = (np.abs(x - bx) < 0.04) & (np.abs(y - c) < 0.04)
                alpha = np.maximum(alpha, np.where(on, _cov(d - 0.008, n), 0))
    alpha = np.where(alpha > 0.4, 255.0, 0.0)
    return np.concatenate([out, alpha[..., None]], -1)


def bullet_plate(n, rng):
    """Steel plate dented and holed by bullets, scorched round each hole."""
    x, y = _xy(n)
    out = _rust(n, rng, _tone(n, rng, C["bullet_plate"], 0.85, 1.08, 4, 5), 0.25)
    for _ in range(9):
        cx, cy = rng.random(2)
        d = np.hypot(x - cx, y - cy)
        out = mix(out, rgb((60, 56, 50)), np.clip(1 - d / 0.06, 0, 1) * 0.7)
        out = mix(out, rgb((170, 168, 160)), _cov(np.abs(d - 0.022) - 0.006, n))
        out = mix(out, rgb((14, 12, 12)), _cov(d - 0.016, n))
    return out


def bunker_door(n, rng):
    """A blast door: heavy olive steel, a wheel lock, hazard stripes and stencils."""
    x, y = _xy(n)
    out = _rust(n, rng, _plates(n, rng, C["bunker_door"], 1, 0.01, 0.05), 0.2)
    rim = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.07
    stripe = ((x + y) * 6) % 1.0 < 0.5
    out[rim & stripe] = rgb((210, 170, 40))[0, 0]
    out[rim & ~stripe] = rgb((30, 30, 28))[0, 0]
    d = np.hypot(x - 0.5, y - 0.5)
    wheel = _cov(np.abs(d - 0.16) - 0.022, n)
    for a in range(3):
        t = a * np.pi / 3
        ln = np.abs((x - 0.5) * np.sin(t) - (y - 0.5) * np.cos(t))
        wheel = np.maximum(wheel, np.where(d < 0.16, _cov(ln - 0.015, n), 0))
    out = mix(out, rgb((150, 140, 110)), wheel)
    out = _rivets(out, n, rng, 0.125, 0.012, 0.11, (70, 74, 62))
    return _wear(out, rng, amount=0.3)


def duct_tape(n, rng):
    """Silver tape strips with a woven sheen and torn ends, over and across."""
    x, y = _xy(n)
    out = _tone(n, rng, C["duct_tape"], 0.85, 1.12, 3, 5)
    weave = (np.sin(x * n * 0.8) * np.sin(y * n * 0.8)) * 6
    out += weave[:, :, None]
    gap = np.abs(((y * 3 + 0.03 * np.sin(x * 40)) % 1.0) - 0.5) > 0.47
    out[gap] *= 0.7
    return out


# --------------------------------------------------------------------------- wasteland ground and growth

def wasteland(n, rng):
    """Ochre dust over hard ground, pebbles and the odd scrap glint."""
    out = _tone(n, rng, C["wasteland"], 0.78, 1.12, 3, 12)
    out = mix(out, rgb((120, 100, 80)), np.clip(fbm(n, rng, 6, 4) - 0.6, 0, 1) * 1.5)
    pebbles = rng.random((n, n)) > 0.985
    out[pebbles] = rgb((110, 96, 84))[0, 0]
    glint = rng.random((n, n)) > 0.998
    out[glint] = rgb((190, 190, 180))[0, 0]
    return out


def dust_drift(n, rng):
    """Wind-laid fine dust in shallow ripples."""
    x, y = _xy(n)
    f = fbm(n, rng, 3, 3)
    ripple = np.sin((y * 14 + f * 4) * np.pi * 2)
    return shade(_fill(n, C["dust_drift"]), 0.94 + 0.06 * ripple + 0.08 * f) + speckle(n, rng, 5)[:, :, None]


def scorched_earth(n, rng):
    """Blackened ground, ash in the hollows, embers long dead."""
    out = _tone(n, rng, C["scorched_earth"], 0.6, 1.15, 4, 12)
    out = mix(out, rgb((150, 146, 140)), np.clip(fbm(n, rng, 7, 4) - 0.62, 0, 1) * 2.0)
    cracks = np.abs(fbm(n, rng, 5, 3) - 0.5) < 0.012
    out[cracks] = rgb((20, 18, 16))[0, 0]
    return out


def cracked_road(n, rng):
    """Broken asphalt: a web of cracks with dead weeds coming through."""
    f1, f2, _ = worley(n, 5, rng)
    out = _tone(n, rng, C["cracked_road"], 0.82, 1.1, 5, 12)
    crack = (f2 - f1) < 0.02
    out[crack] = rgb((30, 30, 28))[0, 0]
    weed = crack & (fbm(n, rng, 6, 2) > 0.6)
    out[weed] = rgb((120, 120, 70))[0, 0]
    out = mix(out, rgb((150, 130, 100)), np.clip(fbm(n, rng, 3, 4) - 0.55, 0, 1) * 1.6)   # dust drifting over
    return out


def dead_grass(n, rng):
    """Dry, flattened straw-coloured blades."""
    x, y = _xy(n)
    out = _tone(n, rng, C["dead_grass"], 0.75, 1.1, 4, 10)
    blades = np.abs(((x * 30 + 3 * fbm(n, rng, 3, 3) + y * 4) % 1.0) - 0.5) < 0.1
    out[blades] *= 1.15
    return np.minimum(out, 255)


def dead_wood(n, rng):
    """Sun-bleached grey wood, split along the grain."""
    x, y = _xy(n)
    out = shade(_fill(n, C["dead_wood"]), 0.85 + 0.25 * fbm(n, rng, 2, 4, stretch=(8, 1)))
    split = np.abs(((x * 7 + 0.4 * fbm(n, rng, 2, 3)) % 1.0) - 0.5) < 0.02
    out[split] *= 0.45
    return out + speckle(n, rng, 5)[:, :, None]


# --------------------------------------------------------------------------- radiation

def rad_glow(n, rng):
    """A sickly green glow, brightest at its heart, crawling with motes."""
    x, y = _xy(n)
    out = shade(_fill(n, C["rad_glow"]), 0.75 + 0.35 * fbm(n, rng, 3, 4))
    motes = rng.random((n, n)) > 0.99
    out[motes] = rgb((230, 255, 200))[0, 0]
    return out


def rad_sludge(n, rng):
    """Glowing green ooze with oily swirls and bubbles."""
    x, y = _xy(n)
    swirl = fbm(n, rng, 3, 5)
    out = shade(_fill(n, C["rad_sludge"]), 0.6 + 0.7 * swirl)
    out = mix(out, rgb((200, 255, 120)), np.clip((swirl - 0.62) * 5, 0, 1))
    for _ in range(6):
        cx, cy, r = rng.random(), rng.random(), rng.uniform(0.02, 0.05)
        d = np.hypot(x - cx, y - cy)
        out = mix(out, rgb((220, 255, 160)), _cov(np.abs(d - r) - 0.006, n))
    return out


# --------------------------------------------------------------------------- signs and cloth

def rad_barrel(n, rng):
    """A yellow drum: ribs, a black band and the three-bladed radiation mark."""
    x, y = _xy(n)
    out = _rust(n, rng, _tone(n, rng, C["rad_barrel"], 0.85, 1.06, 3, 5), 0.25)
    for r in (0.12, 0.88):
        out[np.abs(y - r) < 0.02] *= 0.6
    cx, cy = 0.5, 0.5
    d = np.hypot(x - cx, y - cy)
    a = np.arctan2(y - cy, x - cx)
    blade = (np.cos(3 * (a + np.pi / 2)) > 0.5) & (d > 0.07) & (d < 0.24)
    mark = blade | (d < 0.045)
    out[mark] = rgb((26, 24, 20))[0, 0]
    return _wear(out, rng, amount=0.3)


def warning_skull(n, rng):
    """A skull and crossbones daubed in white on a rusty board."""
    x, y = _xy(n)
    out, ink = _sign(n, rng, (110, 70, 50), (226, 220, 200))
    out = _rust(n, rng, out, 0.35)
    skull = np.hypot((x - 0.5) / 0.2, (y - 0.4) / 0.18) < 1.0
    jaw = (np.abs(x - 0.5) < 0.1) & (y > 0.5) & (y < 0.62)
    bones = np.zeros((n, n), bool)
    for s in (-1, 1):
        ln = np.abs((x - 0.5) * s - (y - 0.72) * 1.2) / 1.5
        bones |= (ln < 0.025) & (np.abs(x - 0.5) < 0.32)
    paint = skull | jaw | bones
    out[paint] = ink
    for ex in (0.42, 0.58):
        out[np.hypot(x - ex, y - 0.38) < 0.05] = rgb((40, 30, 26))[0, 0]
    out[(np.abs(x - 0.5) < 0.02) & (np.abs(y - 0.47) < 0.03)] = rgb((40, 30, 26))[0, 0]
    drip = paint & (fbm(n, rng, 8, 2) > 0.7)
    out[drip] *= 0.9
    return out


def scrawled_sign(n, rng):
    """Hand-painted marks on a board: three lines of made-up letters and an arrow."""
    x, y = _xy(n)
    out, ink = _sign(n, rng, C["scrawled_sign"], (150, 40, 30))
    d = np.full(x.shape, 9.0)
    for r, count in ((0.22, 5), (0.5, 4), (0.78, 3)):        # three lines of daubed letters, the last ends in an arrow
        for k in range(count):
            cx = 0.14 + k * 0.17 + rng.uniform(-0.015, 0.015)
            d = np.minimum(d, rune(x, y, cx, r + rng.uniform(-0.02, 0.02), 0.17, rng))
    shaft = sd_segment(x, y, 0.66, 0.78, 0.86, 0.76)
    tip = np.minimum(sd_segment(x, y, 0.86, 0.76, 0.79, 0.69), sd_segment(x, y, 0.86, 0.76, 0.79, 0.84))
    d = np.minimum(d, np.minimum(shaft, tip))
    wob = 0.004 * np.sin(x * 40 + y * 31)                      # a wavering brush
    out[d + wob < 0.022] = ink
    return out


def tattered_cloth(n, rng):
    """Sun-rotted rag: faded, patched, its weave showing through."""
    x, y = _xy(n)
    out = _tone(n, rng, C["tattered_cloth"], 0.75, 1.1, 3, 6)
    out += (np.sin(x * n * 1.3) * np.sin(y * n * 1.3) * 5)[:, :, None]
    patch = (np.abs(x - 0.3) < 0.12) & (np.abs(y - 0.65) < 0.1)
    out[patch] = shade(_fill(n, (110, 90, 70)), 1.0)[patch]
    edge = patch & ((np.abs(np.abs(x - 0.3) - 0.12) < 0.012) | (np.abs(np.abs(y - 0.65) - 0.1) < 0.012))
    out[edge] = rgb((60, 50, 40))[0, 0]
    return _wear(out, rng, amount=0.4)


def patched_tarp(n, rng):
    """A blue-grey tarp, stained, with stitched-on patches."""
    x, y = _xy(n)
    out = _tone(n, rng, C["patched_tarp"], 0.8, 1.1, 3, 5)
    for _ in range(3):
        cx, cy, w, h = rng.random(), rng.random(), rng.uniform(0.1, 0.2), rng.uniform(0.1, 0.2)
        m = (np.abs(x - cx) < w) & (np.abs(y - cy) < h)
        out[m] = shade(_fill(n, (150, 130, 100) if rng.random() < 0.5 else (110, 120, 90)), 0.9)[m]
        stitch = m & ((np.abs(np.abs(x - cx) - w) < 0.01) | (np.abs(np.abs(y - cy) - h) < 0.01))
        out[stitch & (((x + y) * 60) % 1.0 < 0.5)] = rgb((40, 36, 30))[0, 0]
    return _wear(out, rng, amount=0.35)


def mutant_hide(n, rng):
    """Hairless blotchy pink and grey skin with sores and veins."""
    out = _tone(n, rng, C["mutant_hide"], 0.8, 1.1, 4, 6)
    out = mix(out, rgb((110, 100, 100)), np.clip(fbm(n, rng, 3, 4) - 0.5, 0, 1) * 1.6)
    vein = np.abs(fbm(n, rng, 5, 3) - 0.5) < 0.012
    out[vein] = mix(out[vein], rgb((120, 60, 80))[0, 0], 0.6)
    sores = fbm(n, rng, 9, 2) > 0.72
    out[sores] = mix(out[sores], rgb((170, 190, 90))[0, 0], 0.6)
    return out


# --------------------------------------------------------------------------- steampunk metal and machines

def brass_plate(n, rng):
    """Polished brass plates, riveted round, a warm sheen across them."""
    x, y = _xy(n)
    out = _plates(n, rng, C["brass_plate"], 2, 0.01, 0.1)
    out = shade(out, 0.9 + 0.25 * np.sin((x + y) * np.pi) ** 2)
    out = mix(out, rgb((120, 90, 40)), np.clip(fbm(n, rng, 5, 4) - 0.62, 0, 1) * 1.5)    # tarnish
    return _rivets(out, n, rng, 0.125, 0.014, 0.03, (220, 180, 100))


def copper_patina(n, rng):
    """Copper gone green: verdigris in drifts with bright copper rubbed through."""
    t = fbm(n, rng, 4, 5)
    out = mix(shade(_fill(n, (184, 110, 70)), 0.9 + 0.2 * fbm(n, rng, 8, 3)),
              shade(_fill(n, C["copper_patina"]), 0.85 + 0.3 * fbm(n, rng, 6, 3)), np.clip((t - 0.35) * 3, 0, 1))
    return out + speckle(n, rng, 6)[:, :, None]


def gear_brass(n, rng):
    """A brass cog face: teeth round the rim, spokes and a hub on dark steel."""
    x, y = _xy(n)
    out = _tone(n, rng, (60, 56, 52), 0.8, 1.05, 4, 6)
    d = np.hypot(x - 0.5, y - 0.5)
    a = np.arctan2(y - 0.5, x - 0.5)
    teeth = 0.42 + 0.05 * (np.cos(a * 16) > 0)
    body = (d < teeth) & ~((d > 0.14) & (d < 0.32) & (np.cos(a * 5) < 0.55))
    body &= d > 0.05
    gear = shade(_fill(n, C["gear_brass"]), 0.85 + 0.3 * np.clip(1 - d * 2, 0, 1) + 0.08 * fbm(n, rng, 6, 2))
    out[body] = gear[body]
    out[np.abs(d - 0.32) < 0.008] *= 0.7
    return out


def gauge_face(n, rng):
    """A pressure gauge's face: cream dial, ticks, a red zone and a needle."""
    x, y = _xy(n)
    d = np.hypot(x - 0.5, y - 0.5)
    a = np.arctan2(x - 0.5, 0.5 - y)                                   # 0 at the top, clockwise
    out = _tone(n, rng, (180, 140, 70), 0.85, 1.1, 3, 4)               # the brass bezel
    face = d < 0.42
    out[face] = shade(_fill(n, C["gauge_face"]), 0.95 + 0.05 * fbm(n, rng, 3, 2))[face]
    arc = (np.abs(a) < 2.3) & (d > 0.3) & (d < 0.38)
    ticks = arc & (np.abs(((a + 2.3) / 4.6 * 20) % 1.0 - 0.5) > 0.42)
    out[ticks] = rgb((30, 26, 22))[0, 0]
    out[arc & (a > 1.5) & (d > 0.34)] = rgb((190, 40, 30))[0, 0]
    t = 0.6
    nd = np.abs((x - 0.5) * np.cos(t) + (y - 0.5) * np.sin(t))
    needle = (nd < 0.012) & (d < 0.33) & ((x - 0.5) * np.sin(t) - (y - 0.5) * np.cos(t) > -0.05)
    out[needle] = rgb((20, 20, 20))[0, 0]
    out[d < 0.035] = rgb((40, 34, 28))[0, 0]
    return out


def boiler_iron(n, rng):
    """Black boiler plate, sooty, riveted on lapped seams."""
    out = _plates(n, rng, C["boiler_iron"], 2, 0.008, 0.12)
    out = mix(out, rgb((90, 60, 40)), np.clip(fbm(n, rng, 5, 4) - 0.6, 0, 1) * 1.4)
    return _rivets(out, n, rng, 0.1, 0.014, 0.05, (80, 78, 76))


def cast_iron(n, rng):
    """Rough cast iron with a scroll moulded in relief."""
    x, y = _xy(n)
    out = _tone(n, rng, C["cast_iron"], 0.75, 1.1, 8, 12)
    a = np.arctan2(y - 0.5, x - 0.5)
    d = np.hypot(x - 0.5, y - 0.5)
    spiral = np.abs(((d * 8 - a / np.pi) % 1.0) - 0.5) < 0.08
    out[spiral & (d < 0.4)] *= 1.35
    frame = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.05
    out[frame] *= 1.25
    return out


def brass_grille(n, rng):
    """A pierced brass grille of little diamonds over darkness."""
    x, y = _xy(n)
    k = 6
    a = ((x + y) * k) % 1.0
    b = ((x - y) * k) % 1.0
    hole = (np.abs(a - 0.5) < 0.32) & (np.abs(b - 0.5) < 0.32)
    out = shade(_fill(n, C["brass_grille"]), 0.85 + 0.25 * fbm(n, rng, 3, 3))
    out[hole] = rgb((24, 20, 16))[0, 0]
    return out


def copper_coil(n, rng):
    """Copper wire wound tight, each turn catching the light."""
    x, y = _xy(n)
    f = (y * 16 + 0.05 * x) % 1.0
    out = shade(_fill(n, C["copper_coil"]), 0.6 + 0.6 * np.sin(f * np.pi) ** 2)
    return out + speckle(n, rng, 4)[:, :, None]


def clock_dial(n, rng):
    """A clock face: cream enamel, twelve bold marks, two ornate hands."""
    x, y = _xy(n)
    d = np.hypot(x - 0.5, y - 0.5)
    a = np.arctan2(x - 0.5, 0.5 - y)
    out = _tone(n, rng, (40, 36, 32), 0.85, 1.05, 3, 4)
    face = d < 0.47
    out[face] = shade(_fill(n, C["clock_dial"]), 0.95 + 0.06 * fbm(n, rng, 3, 2))[face]
    ring = np.abs(d - 0.44) < 0.012
    out[ring] = rgb((40, 32, 26))[0, 0]
    marks = (d > 0.33) & (d < 0.41) & (np.abs(((a / (2 * np.pi) * 12) % 1.0) - 0.5) > 0.44)
    out[marks] = rgb((30, 24, 20))[0, 0]
    for t, ln, w in ((1.1, 0.3, 0.016), (-2.2, 0.22, 0.022)):
        nd = np.abs((x - 0.5) * np.cos(t) + (y - 0.5) * np.sin(t))
        along = (x - 0.5) * np.sin(t) - (y - 0.5) * np.cos(t)
        out[(nd < w) & (along > -0.03) & (along < ln)] = rgb((24, 20, 18))[0, 0]
    out[d < 0.025] = rgb((180, 140, 70))[0, 0]
    return out


# --------------------------------------------------------------------------- airships

def _envelope(n, rng, colour):
    """Doped airship fabric: long gores with stitched seams and rigging stains."""
    x, y = _xy(n)
    out = _tone(n, rng, colour, 0.88, 1.08, 3, 4)
    f = (x * 4) % 1.0
    out = shade(out, 0.92 + 0.12 * np.sin(f * np.pi))
    seam = np.minimum(f, 1 - f) < 0.02
    out[seam] *= 0.75
    stitch = seam & (((y * 40) % 1.0) < 0.5)
    out[stitch] *= 0.85
    out = mix(out, rgb((90, 80, 70)), np.clip(fbm(n, rng, 3, 4, stretch=(4, 1)) - 0.6, 0, 1) * 0.9)
    return out


def envelope_tan(n, rng):
    """Tan airship envelope fabric in gores."""
    return _envelope(n, rng, C["envelope_tan"])


def envelope_red(n, rng):
    """Oxblood airship envelope fabric in gores."""
    return _envelope(n, rng, C["envelope_red"])


def propeller_wood(n, rng):
    """Laminated propeller wood: thin glued layers in two tones, varnished."""
    x, y = _xy(n)
    lam = (np.floor(y * 9 + 0.15 * fbm(n, rng, 2, 3)) % 2)
    out = shade(_fill(n, C["propeller_wood"]), 0.8 + 0.25 * lam + 0.1 * fbm(n, rng, 2, 4, stretch=(1, 8)))
    return out + speckle(n, rng, 3)[:, :, None]


# --------------------------------------------------------------------------- parlours and workshops

def leather_quilt(n, rng):
    """Button-tufted oxblood leather: diamond quilting with a button at each point."""
    x, y = _xy(n)
    k = 3
    a = ((x + y) * k) % 1.0
    b = ((x - y) * k) % 1.0
    puff = np.sin(a * np.pi) * np.sin(b * np.pi)
    out = shade(_fill(n, C["leather_quilt"]), 0.6 + 0.55 * puff + 0.08 * fbm(n, rng, 6, 3))
    button = (np.minimum(a, 1 - a) < 0.06) & (np.minimum(b, 1 - b) < 0.06)
    out[button] = rgb((50, 22, 18))[0, 0]
    return out


def velvet(n, rng):
    """Deep red velvet: soft pile catching the light unevenly."""
    out = shade(_fill(n, C["velvet"]), 0.7 + 0.45 * fbm(n, rng, 2, 5))
    return out + speckle(n, rng, 4)[:, :, None]


def damask(n, rng):
    """Damask wallpaper: a repeating flourish in a darker tone with a gilt stripe."""
    x, y = _xy(n)
    out = _tone(n, rng, C["damask"], 0.92, 1.05, 3, 3)
    fx, fy = (x * 2) % 1.0, (y * 2) % 1.0
    off = ((np.floor(y * 2) % 2) * 0.5)
    fx = (fx + off) % 1.0
    leaf = (np.hypot((fx - 0.5) / 0.18, (fy - 0.5) / 0.32) < 1.0) & ~(np.hypot((fx - 0.5) / 0.08, (fy - 0.45) / 0.2) < 1)
    curl = np.abs(np.hypot(np.abs(fx - 0.5) - 0.22, fy - 0.7) - 0.1) < 0.025
    out[leaf | curl] = shade(_fill(n, (140, 100, 110)), 1.0)[leaf | curl]
    stripe = np.abs(x - 0.02) < 0.012
    out[stripe] = rgb((190, 160, 90))[0, 0]
    return out


def soot_brick(n, rng):
    """Industrial brick blackened with soot, lighter where rain washes it."""
    x, y = _xy(n)
    rows = 8
    r = np.floor(y * rows)
    bx = (x * 4 + (r % 2) * 0.5) % 1.0
    by = (y * rows) % 1.0
    tone = _rand(np.floor(x * 4 + (r % 2) * 0.5) * 17 + r * 31)
    out = shade(_fill(n, C["soot_brick"]), 0.8 + 0.3 * tone[:, :, None])
    mortar = (np.minimum(bx, 1 - bx) < 0.03) | (np.minimum(by, 1 - by) < 0.06)
    out[mortar] = rgb((70, 64, 58))[0, 0]
    out = mix(out, rgb((30, 26, 24)), np.clip(fbm(n, rng, 3, 4) - 0.35, 0, 1) * 1.2)
    return out + speckle(n, rng, 6)[:, :, None]


def blueprint(n, rng):
    """A blueprint: white lines of a machine on blue, grid and a title box."""
    x, y = _xy(n)
    out = _tone(n, rng, C["blueprint"], 0.92, 1.06, 3, 4)
    grid = (np.minimum((x * 16) % 1.0, 1 - (x * 16) % 1.0) < 0.04) | (np.minimum((y * 16) % 1.0, 1 - (y * 16) % 1.0) < 0.04)
    out[grid] = mix(out[grid], rgb((180, 200, 230))[0, 0], 0.25)
    ink = rgb((230, 236, 250))[0, 0]
    d = np.hypot(x - 0.4, y - 0.42)
    lines = (np.abs(d - 0.22) < 0.006) | (np.abs(d - 0.08) < 0.006)
    lines |= (np.abs(y - 0.42) < 0.004) & (x > 0.1) & (x < 0.85)
    lines |= ((np.abs(x - 0.7) < 0.004) | (np.abs(x - 0.86) < 0.004)) & (y > 0.3) & (y < 0.55)
    lines |= (x > 0.62) & (x < 0.94) & (np.abs(y - 0.84) < 0.004)
    out[lines] = ink
    return out


# --------------------------------------------------------------------------- glows

def furnace_glow(n, rng):
    """A furnace's heart: yellow-white coals fading to deep orange."""
    t = fbm(n, rng, 4, 5)
    out = mix(rgb((200, 60, 10)) * np.ones((n, n, 1)), rgb((255, 230, 140)), np.clip((t - 0.3) * 2, 0, 1))
    return out


def aether_glow(n, rng):
    """A cold blue-green glow in swirling bands."""
    x, y = _xy(n)
    t = np.sin((y * 6 + 2 * fbm(n, rng, 3, 4)) * np.pi) * 0.5 + 0.5
    return mix(shade(_fill(n, C["aether_glow"]), 0.7), rgb((220, 255, 250)), t * 0.6)


def tesla_arc(n, rng):
    """Forked violet-white sparks on a violet haze."""
    x, y = _xy(n)
    out = shade(_fill(n, C["tesla_arc"]), 0.6 + 0.3 * fbm(n, rng, 3, 3))
    for k in range(3):
        path = 0.2 + 0.3 * k + 0.12 * (fbm(n, rng, 4, 4) - 0.5) * 4
        bolt = np.abs(x - path) < 0.015
        out[bolt] = rgb((250, 245, 255))[0, 0]
    return out


PAINTERS = {k: v for k, v in globals().items() if k in C}
