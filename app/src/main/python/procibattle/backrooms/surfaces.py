"""What the backrooms' levels are made of: pictures that tile, each in its own colours, and pictures laid on once
(arrows on a wall, stains, a sign). All of it is drawn from scratch.

    shade, relief = pictures(names, 512)     # (len(names), 512, 512, 4) of uint8 each, their first row at the bottom
        shade: RGB, and how solid it is (for what's laid on); relief: the normal's x and y, roughness, metal
    SIZE["brick"]                            # how many metres a picture covers, across and up
    COMMON                                   # those every level has; a level has its own besides (Level.looks)

A level of your own can add more: MATERIALS["moss"] = (1.2, 1.2, 0.9, 0.0) and MAKERS["moss"] = a function of a maker
(m.x, m.y: 0 to 1; m.noise(from, to); m.rng) that gives (colours, height, roughness, metal, how deep[, how solid]).
"""
import importlib
import math

import numpy as np

from .. import fonts
from ..hifi.surfaces import _Maker

# name: (metres across, metres up, roughness, metal)
MATERIALS = {
    # every level's
    "plain": (1.0, 1.0, 0.7, 0.0), "metal": (0.8, 0.8, 0.35, 1.0), "cloth": (0.4, 0.4, 0.95, 0.0),
    "lamp": (1.0, 1.0, 0.5, 0.0), "arrow": (1, 1, 0.9, 0.0), "arrow_thin": (1, 1, 0.9, 0.0), "stain": (1, 1, 0.8, 0.0),
    "drips": (1, 1, 0.8, 0.0), "scratches": (1, 1, 0.9, 0.0), "wet_sign": (1, 1, 0.45, 0.0),
    "exit_sign": (1, 1, 0.5, 0.0), "note": (1, 1, 0.9, 0.0), "battery": (1, 1, 0.4, 0.2), "drink": (1, 1, 0.35, 0.4),
    "party": (2.4, 2.4, 0.8, 0.0), "shadow": (1, 1, 0.9, 0.0), "pool_tile": (1.2, 1.2, 0.12, 0.0),
    "steel_door": (1, 1, 0.5, 0.35),
    # level 0
    "wallpaper": (1.2, 1.2, 0.82, 0.0), "wallpaper_wrong": (1.2, 1.2, 0.82, 0.0), "carpet": (1.6, 1.6, 0.98, 0.0),
    "ceiling_tile": (1.2, 1.2, 0.95, 0.0), "lamp_panel": (0.6, 0.6, 0.4, 0.0), "skirting": (1.6, 0.4, 0.5, 0.0),
    # level 1
    "concrete": (4.8, 4.8, 0.85, 0.0), "slab": (9.6, 9.6, 0.7, 0.0), "soffit": (4.8, 4.8, 0.92, 0.0),
    "conduit": (1.0, 1.0, 0.45, 0.8), "bay_line": (1, 1, 0.8, 0.0),
    # level 2
    "plaster": (3.2, 3.2, 0.85, 0.0), "green_band": (3.2, 1.2, 0.42, 0.0), "cement": (4.8, 4.8, 0.86, 0.0),
    "soot": (4.8, 4.8, 0.8, 0.0), "lagging": (2.4, 1.6, 0.40, 0.85), "rust": (1.2, 1.2, 0.75, 0.35),
    # level 3
    "brick": (1.92, 1.92, 0.22, 0.0), "band": (3.2, 3.2, 0.9, 0.0), "floor_tile": (2.4, 2.4, 0.42, 0.0),
    "black_skirting": (1.6, 0.4, 0.4, 0.0), "enamel": (1.6, 1.6, 0.45, 0.25), "cabinet": (1, 1, 0.45, 0.3),
    # level 4
    "office_white": (3.2, 3.2, 0.8, 0.0), "office_blue": (3.2, 3.2, 0.7, 0.0), "office_carpet": (2.4, 2.4, 0.97, 0.0),
    "grey_tile": (1.2, 1.2, 0.93, 0.0), "vent": (1, 1, 0.5, 0.4), "drawers": (1, 1, 0.42, 0.3),
    "blind": (0.6, 1.0, 0.6, 0.0), "radiator": (0.6, 0.6, 0.45, 0.0), "wood_door": (1, 1, 0.5, 0.0),
    # level 5
    "hotel_carpet": (2.4, 2.4, 0.96, 0.0), "cream": (2.4, 2.4, 0.6, 0.0), "red_silk": (0.8, 0.8, 0.55, 0.0),
    "moulding": (1.0, 0.25, 0.5, 0.0), "dark_wood": (1.6, 1.6, 0.38, 0.0), "gilt": (0.8, 0.8, 0.35, 0.9),
    "marble": (2.4, 2.4, 0.15, 0.0), "rug": (1, 1, 0.95, 0.0), "painted": (1.6, 0.4, 0.5, 0.0),
             "leaf": (1, 1, 0.5, 0.0),
    "hotel_door": (1, 1, 0.35, 0.0), "painting": (1, 1, 0.45, 0.0),
    # the poolrooms
    "pool_floor": (1.2, 1.2, 0.2, 0.0), "pool_edge": (1.2, 1.2, 0.15, 0.0), "beach_ball": (1, 1, 0.3, 0.0),
    "playwall": (3.2, 3.2, 0.55, 0.0), "slide": (2.4, 1.6, 0.42, 0.0), "playmat": (2.4, 2.4, 0.45, 0.0)
}
SIZE = {n: m[:2] for n, m in MATERIALS.items()}
COMMON = ["plain", "metal", "cloth", "lamp", "arrow", "arrow_thin", "stain", "drips", "scratches", "wet_sign",
          "exit_sign", "note", "battery", "drink", "party", "shadow", "pool_tile", "steel_door"]


def rgb(c, k=1.0):
    """A colour times a picture, or the colour all over."""
    k = np.asarray(k, float)
    return np.asarray(c, float) * (k[..., None] if k.ndim else k)


def mix(a, b, k):
    k = np.clip(k, 0, 1)[..., None]
    return a * (1 - k) + np.asarray(b, float) * k


def step(a, b, x):
    k = np.clip((x - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)


def line(m, points, wide):
    """How much of a pen's line through points covers each place, 0 to 1; wide in shares of the picture, one number or
    one a point."""
    out = np.full((m.n, m.n), 9.0)
    wide = np.broadcast_to(wide, (len(points), ))
    for (ax, ay), (bx, by), wa, wb in zip(points, points[1:], wide, wide[1:]):
        d = np.array((bx - ax, by - ay))
        t = np.clip(((m.x - ax) * d[0] + (m.y - ay) * d[1]) / max(1e-9, d @ d), 0, 1)
        out = np.minimum(out, np.hypot(m.x - ax - d[0] * t, m.y - ay - d[1] * t) - (wa + (wb - wa) * t))
    return np.clip(0.5 - out * m.n, 0, 1)


def over(ink, *at):
    """A drawing put down again and again, shifted by shares of the picture and running on over its edges."""
    n = len(ink)
    return np.maximum.reduce([np.roll(ink, (round(y * n), round(x * n)), (0, 1)) for x, y in at])


def cracks(m, count, wide, wander):
    """Cracks that run on over the edges of the picture."""
    out = np.zeros((m.n, m.n))
    for _ in range(count):
        p = np.cumsum(np.concatenate([m.rng.random((1, 2)), m.rng.normal(0, wander, (15, 2)) +
                                      m.rng.normal(0, wander, 2)]), 0)
        for off in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            out = np.maximum(out, line(m, [tuple(q) for q in p + off], wide))
    return out


def write(m, img, text, middle, high, colour, style="square", wide=None):
    """A line of capitals on a picture. middle: (x, y) from the bottom left; high: of a capital; wide: at the most."""
    size = max(7, int(high * m.n))
    letters = [fonts.glyph(c, style, size, weight=1.15) for c in text]
    across = sum(g["xadvance"] for _, g in letters)
    if wide is not None and across > wide * m.n and size > 7:
        return write(m, img, text, middle, min(high * wide * m.n / across, (size - 0.5) / m.n), colour, style, wide)
    x, y = int(middle[0] * m.n - across / 2), int((1 - middle[1]) * m.n - size / 2)
    top = img[::-1]
    for glyph, g in letters:
        h, w = glyph.shape[:2]
        gx, gy = x + g["xoffset"], y + g["yoffset"]
        x0, y0, x1, y1 = max(0, gx), max(0, gy), min(m.n, gx + w), min(m.n, gy + h)
        if x1 > x0 and y1 > y0:
            a = glyph[y0 - gy:y1 - gy, x0 - gx:x1 - gx, 3:] / 255.0
            top[y0:y1, x0:x1, :3] = top[y0:y1, x0:x1, :3] * (1 - a) + np.asarray(colour) * a
        x += g["xadvance"]
    return img


def tiles(m, across, up, joint, soft=1.5, shift=0.0):
    """(how much of a tile there is, not joint; its row and its column; how near its edge). joint: a share of the
    picture; shift: how far along every other row is."""
    r = np.floor(m.y * up).astype(int)
    x = m.x * across + (r % 2) * shift
    c = np.floor(x).astype(int) % across
    far = np.minimum(np.minimum(x % 1, 1 - x % 1) / across, np.minimum(m.y * up % 1, 1 - m.y * up % 1) / up)
    return step(joint * 0.5, joint * 0.5 + soft / m.n, far), r, c, far


def fall(m, count, long, wide=0.012):
    """Runs of damp down a wall, 0 to 1."""
    out = np.zeros((m.n, m.n))
    for _ in range(count):
        x, top, far, w = m.rng.random(), m.rng.random(), m.rng.uniform(0.3, 1.0) * long, m.rng.uniform(0.4, 1.6) * wide
        d = np.abs((m.x - x + 0.006 * np.sin(m.y * 2 * np.pi * 2 + x * 9) + 0.5) % 1.0 - 0.5)
        down = (top - m.y) % 1.0
        out = np.maximum(out, np.exp(-(d / w) ** 2) * np.clip(1 - down / far, 0, 1) * step(0, 0.02, down))
    return out


def _ones(m):
    return np.ones((m.n, m.n))


# -- every level's ----------------------------------------------------------------------------------------------------
def _plain(m):
    return rgb((1, 1, 1), 0.95 + 0.03 * m.noise(2, 40)), 0.5 + 0.05 * m.noise(20, 90, 0.3), 0.7, 0.0, 0.4


def _metal(m):
    g, dirt = m.noise(20, 128, 0.2, (0.05, 1.0)), np.clip(m.noise(2, 12), 0, 1)
    return rgb((0.8, 0.8, 0.8), 0.95 + 0.06 * g - 0.07 * dirt), 0.5 + 0.08 * g, 0.35 + 0.2 * dirt + 0.08 * g, 1.0, 0.4


def _cloth(m):
    w = np.sin(m.x * 2 * np.pi * 40) * np.sin(m.y * 2 * np.pi * 40)
    c = rgb((0.9, 0.9, 0.9), 0.85 + 0.10 * w + 0.12 * m.noise(1, 8))
    return c, 0.5 + 0.2 * w + 0.4 * m.noise(1, 6), 0.95, 0.0, 1.2


def _arrow(m, thin=False):
    """By hand, with a lump of charcoal; the thin ones tell lies."""
    n = 9
    t = np.linspace(0, 1, n)
    shaky = m.rng.normal(0, 0.010 if thin else 0.006, (n, 2))
    bend = 0.05 * np.sin(t * 3.0 + (1.0 if thin else 0.2))
    shaft = [(0.08 + 0.78 * a + s[0], 0.48 + b + s[1]) for a, b, s in zip(t, bend, shaky)]
    tip = shaft[-1]
    ink = line(m, shaft, 0.010 if thin else np.linspace(0.034, 0.018, n))
    for side in (0.15, -0.13):
        ink = np.maximum(ink, line(m, [tip, (tip[0] - 0.17, tip[1] + side)], 0.010 if thin else (0.018, 0.030)))
    if thin:                                             # (and a hook at the tail)
        ink = np.maximum(ink, line(m, [shaft[0], (0.06, 0.42), (0.10, 0.36)], 0.010))
    grain = np.clip(0.75 + 0.6 * m.noise(12, 128, 0.3), 0, 1)
    return rgb((0.13, 0.11, 0.07), _ones(m)), _ones(m) * 0.5, 0.9, 0.0, 0.0, ink * (0.35 + 0.65 * grain) * 0.88


def _stain(m):
    r = np.hypot(m.x - 0.5, m.y - 0.5) * 2 + 0.22 * m.noise(1, 6)
    ring = step(0.85, 0.70, r) * (0.45 + 0.55 * step(0.45, 0.72, r))
    return rgb((0.22, 0.17, 0.08), _ones(m)), _ones(m) * 0.5, 0.55, 0.0, 0.0, \
        np.clip(ring, 0, 1) * 0.55 * (0.8 + 0.3 * m.noise(3, 30))


def _drips(m):
    a = fall(m, 16, 0.8, 0.02) * step(0.0, 0.15, m.x) * step(1.0, 0.85, m.x) * step(0.0, 0.05, m.y)
    return rgb((0.20, 0.15, 0.07), _ones(m)), _ones(m) * 0.5, 0.6, 0.0, 0.0, a * 0.6


def _scratches(m):
    """Somebody has been counting something."""
    ink = np.zeros((m.n, m.n))
    for k in range(14):
        row, i = divmod(k, 5)
        bx, by = 0.12 + 0.16 * i, 0.72 - 0.27 * row
        if i == 4:
            a = [(bx - 0.66, by), (bx - 0.10, by + 0.14)]
        else:
            a = [(bx + m.rng.normal(0, 0.012), by - 0.03), (bx + m.rng.normal(0, 0.012), by + 0.18)]
        ink = np.maximum(ink, line(m, a, 0.007))
    return rgb((0.16, 0.12, 0.07), _ones(m)), _ones(m) * 0.5, 0.9, 0.0, 0.0, ink * (0.6 + 0.4 * m.noise(20, 90, 0.3))


def _wet_sign(m):
    """Someone sliding off a puddle."""
    c = rgb((0.90, 0.68, 0.08), 1 + 0.04 * m.noise(2, 20))
    black = line(m, [(0.5, 0.93), (0.12, 0.40), (0.88, 0.40), (0.5, 0.93)], 0.022)
    for a, w in (([(0.42, 0.76), (0.47, 0.60), (0.62, 0.555)], (0.030, 0.040, 0.026)),
                 ([(0.27, 0.465), (0.72, 0.465)], 0.014), ([(0.33, 0.545), (0.38, 0.515)], 0.010),
                 ([(0.29, 0.585), (0.36, 0.560)], 0.010), ([(0.70, 0.56), (0.76, 0.53)], 0.010)):
        black = np.maximum(black, line(m, a, w))
    c = mix(c, (0.05, 0.05, 0.05), black)
    for text, at in (("CAUTION", 0.27), ("WET FLOOR", 0.13)):
        write(m, c, text, (0.5, at), 0.10, (0.05, 0.05, 0.05), "square", 0.86)
    return c, _ones(m) * 0.5, 0.45, 0.0, 0.2


def _exit_sign(m):
    c = rgb((0.05, 0.36, 0.18), _ones(m))
    edge = np.maximum(np.abs(m.x - 0.5), np.abs(m.y - 0.5))
    c = mix(c, (0.85, 1.0, 0.88), ((edge > 0.455) & (edge < 0.475)).astype(float))
    write(m, c, "EXIT", (0.5, 0.5), 0.5, (0.88, 1.0, 0.90), "square", 0.80)
    return c, _ones(m) * 0.5, 0.5, 0.0, 0.0


def _note(m):
    c = rgb((0.90, 0.87, 0.76), 0.98 + 0.04 * m.noise(1, 9))
    c = mix(c, (0.62, 0.70, 0.78), (np.abs((m.y * 13) % 1.0 - 0.5) < 0.045) * (m.y < 0.80) * 0.7)
    c = mix(c, (0.80, 0.42, 0.38), (np.abs(m.x - 0.13) < 0.005) * 0.8)
    for k, text in enumerate(("TO WHOEVER", "FINDS THIS", "PLEASE READ", "BEFORE YOU GO", "ANY FARTHER")):
        write(m, c, text, (0.54, 0.84 - k * 0.154), 0.09, (0.13, 0.15, 0.30), "rounded", 0.76)
    return c, 0.5 + 0.2 * m.noise(1, 7), 0.9, 0.0, 0.4


def _battery(m):
    c = np.where((m.y > 0.70)[..., None], (0.75, 0.52, 0.20), (0.14, 0.15, 0.17))
    return write(m, c, "BATTERY", (0.5, 0.36), 0.18, (0.92, 0.92, 0.88), "square", 0.9), _ones(m) * 0.5, 0.4, 0.2, 0.0


def _drink(m):
    c = np.where((np.abs(m.y - 0.5) < 0.30)[..., None], (0.86, 0.88, 0.86), (0.16, 0.46, 0.52))
    c = mix(c, (0.93, 0.72, 0.20), (np.hypot(m.x - 0.5, m.y - 0.5) < 0.27).astype(float))
    return write(m, c, "BARLEY FIZZ", (0.5, 0.5), 0.16, (0.10, 0.22, 0.30), "rounded",
                 0.9), _ones(m) * 0.5, 0.35, 0.4, 0.0


def _party(m):
    """Wallpaper for a birthday."""
    c = rgb((0.96, 0.90, 0.78), 1 + 0.02 * m.noise(30, 120, 0.2))
    hues = ((0.92, 0.36, 0.42), (0.25, 0.62, 0.86), (0.98, 0.76, 0.22), (0.42, 0.76, 0.42), (0.70, 0.45, 0.82))
    stripe = np.floor(m.x * 10).astype(int) % 5
    for k, h in enumerate(hues):
        c = mix(c, h, (stripe == k) * 0.42)
    for k in range(26):
        cx, cy, r = m.rng.random(), m.rng.random(), m.rng.uniform(0.018, 0.040)
        d = np.hypot((m.x - cx + 0.5) % 1 - 0.5, (m.y - cy + 0.5) % 1 - 0.5)
        c = mix(c, hues[k % 5], step(r, r - 2.0 / m.n, d))
    return c, _ones(m) * 0.5, 0.8, 0.0, 0.2


def _shadow(m):
    r = np.hypot(m.x - 0.5, m.y - 0.5) * 2
    return rgb((0, 0, 0), _ones(m)), _ones(m) * 0.5, 0.9, 0.0, 0.0, step(1.0, 0.15, r) * 0.6


def _steel_door(m):
    c = rgb((0.24, 0.30, 0.31), 0.95 + 0.06 * m.noise(2, 30) - 0.10 * np.clip(m.noise(1, 7), 0, 1))
    inner = (np.abs(m.x - 0.5) < 0.36) & (np.abs(m.y - 0.5) < 0.42)
    edge = line(m, [(0.14, 0.08), (0.86, 0.08), (0.86, 0.92), (0.14, 0.92), (0.14, 0.08)], 0.004)
    s = m.scratches(50, 0.1)
    return mix(c, (0.5, 0.5, 0.48), s * 0.5) * (1 - 0.5 * edge[..., None]), 0.5 + 0.1 * inner - 0.2 * edge, \
        0.5 - 0.1 * s, 0.35, 1.0


# -- level 0 ----------------------------------------------------------------------------------------------------------
def _paper(m, wrong=False):
    """A yellow wallpaper: sprigs of three leaves in staggered rows, over broad stripes; wrong: upside down."""
    m.rng = np.random.default_rng(31)                    # (both the same but for that)
    y = 1 - m.y if wrong else m.y
    ink = np.zeros((m.n, m.n))
    for k in range(2):                                   # two sets of rows, one half a step along from the other
        u = (m.x * 6 + k * 0.5) % 1.0 - 0.5
        v = (y * 4 + k * 0.5) % 1.0 - 0.5
        for a, long in ((0.0, 0.40), (0.95, 0.27), (-0.95, 0.27)):
            s, c = math.sin(a), math.cos(a)
            along, side = u * s + v * 1.5 * c + 0.10, u * c - v * 1.5 * s
            w = 0.085 * np.sin(np.pi * np.clip(along / long, 0, 1)) ** 0.8
            ink = np.maximum(ink, step(0.0, 0.03, w - np.abs(side)) * ((along > 0) & (along < long)))
        ink = np.maximum(ink, step(0.055, 0.035, np.hypot(u, v * 1.5 + 0.22)))
    stripe = 0.5 + 0.5 * np.sign(np.sin(m.x * 2 * np.pi * 6))
    fibre, age = m.noise(40, 200, 0.2), m.noise(1, 5)
    c = rgb((0.78, 0.705, 0.42), 1.0 + 0.030 * stripe + 0.045 * fibre + 0.035 * age)
    c = mix(c, (0.60, 0.51, 0.25), ink * 0.62)
    c = mix(c, (0.56, 0.45, 0.20), np.clip(m.noise(2, 9) - 0.75, 0, 1) * 0.35)
    return c, 0.5 + 0.10 * ink + 0.06 * fibre, 0.82 - 0.08 * ink, 0.0, 0.8


def _carpet(m):
    """Loops in rows, each a little its own way."""
    n = 40
    row = np.floor(m.y * n)
    u, v = (m.x * n + (row % 2) * 0.5) % 1.0 - 0.5, (m.y * n) % 1.0 - 0.5
    loop = np.clip(1 - np.hypot(u * 1.5, v * 1.9) * 1.5, 0, 1)
    fluff, worn, damp = m.noise(50, 250, 0.1), m.noise(2, 12), np.clip(m.noise(1, 4) - 0.3, 0, 1)
    k = 0.66 + 0.40 * loop + 0.16 * fluff + 0.08 * worn
    c = mix(rgb((0.55, 0.465, 0.29), k), (0.27, 0.215, 0.12), damp * 0.40)
    return c, 0.25 + 0.55 * loop + 0.14 * fluff, 0.98 - 0.25 * damp, 0.0, 1.6


def _ceiling(m, old=True):
    """Tiles two by two, in a thin steel grid."""
    t, r, c_, far = tiles(m, 2, 2, 0.020)
    shade = m.rng.uniform(0.93, 1.03, (2, 2))[r % 2, c_]
    pits = np.clip(m.noise(30, 160, 0.4) - 0.55, 0, 1) * step(0.012, 0.03, far)
    c = rgb((0.66, 0.60, 0.45) if old else (0.60, 0.61, 0.61), shade * (1 + 0.03 * m.noise(2, 20)) - pits * 0.45)
    c = mix(rgb((0.50, 0.46, 0.35) if old else (0.42, 0.42, 0.42), _ones(m)), c, t)
    return c, 0.35 + 0.35 * t * step(0.0, 0.03, far) - 0.25 * pits, 0.95, 0.0, 1.3


def _lamp_panel(m):
    """A prismatic lens."""
    a = np.sin(m.x * 2 * np.pi * 18) * np.sin(m.y * 2 * np.pi * 18)
    edge = np.maximum(np.abs(m.x - 0.5), np.abs(m.y - 0.5))
    return rgb((1.0, 1.0, 1.0), (0.93 + 0.07 * a) * step(0.5, 0.475, edge) * 0.9 + 0.1), 0.5 + 0.3 * a, 0.4, 0.0, 1.0


def _skirting(m):
    k = 0.96 + 0.05 * m.noise(2, 40, 1.0, (0.2, 1)) - 0.12 * np.clip(m.noise(3, 20), 0, 1)
    return rgb((0.80, 0.72, 0.46), k), 0.5 + 0.03 * m.noise(8, 60), 0.5, 0.0, 0.4


MAKERS = {"plain": _plain, "metal": _metal, "cloth": _cloth,
          "lamp": lambda m: (rgb((1, 1, 1), _ones(m)), _ones(m) * 0.5, 0.5, 0.0, 0.0),
          "arrow": _arrow, "arrow_thin": lambda m: _arrow(m, True), "stain": _stain, "drips": _drips,
          "scratches": _scratches, "wet_sign": _wet_sign, "exit_sign": _exit_sign, "note": _note, "battery": _battery,
          "drink": _drink, "party": _party, "shadow": _shadow, "steel_door": _steel_door, "wallpaper": _paper,
          "wallpaper_wrong": lambda m: _paper(m, True), "carpet": _carpet, "ceiling_tile": _ceiling,
          "grey_tile": lambda m: _ceiling(m, False), "lamp_panel": _lamp_panel, "skirting": _skirting}

_made = {}


def picture(name, size=512):
    """(shade, relief) of one material: (size, size, 4) of uint8."""
    if (name, size) not in _made:
        importlib.import_module(".paints", __package__)  # (it puts the rest of MAKERS in)
        c, h, r, metal, deep, *solid = MAKERS[name](_Maker(size, 100 + list(MATERIALS).index(name)))
        nx, ny = ((np.roll(h, 1, a) - np.roll(h, -1, a)) * deep * size / 256.0 * 1.5 for a in (1, 0))
        k = 1.0 / np.sqrt(1 + nx * nx + ny * ny)
        full = np.ones((size, size))
        shade = np.dstack([c, full * (solid[0] if solid else 1.0)])
        bump = np.dstack([nx * k * 0.5 + 0.5, ny * k * 0.5 + 0.5, full * np.clip(r, 0.05, 1.0), full * metal])
        _made[name, size] = tuple(np.clip(v * 255.0 + 0.5, 0, 255).astype(np.uint8) for v in (shade, bump))
    return _made[name, size]


def pictures(names, size=512):
    """See the module's doc."""
    both = [picture(n, size) for n in names]
    return np.stack([a for a, _ in both]), np.stack([b for _, b in both])
