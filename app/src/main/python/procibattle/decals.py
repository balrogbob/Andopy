"""Decals: marks to lay on the ground or a wall, as transparent RGBA images
with a matching normal map. Needs numpy.

    img, info = decals.make("blood_splat", size=128, seed=2)
    nrm = decals.normal("bullet_hole", size=128, seed=2)   # tangent space, +Y up
    sheet, uvs = decals.atlas(["puddle", "crack", "moss"], size=128)

info says how to use one: "size_m" (its width in metres), "surface"
("ground", "wall" or "any"), "blend" ("alpha", or "additive" for the
glowing rune circle) and "tile" ("v" for footprints and tracks, which repeat
along the image's height to make a trail; "none" otherwise). Images are
drawn top-down: for a ground decal, image up is world -z.
"""

import math

import numpy as np

from .noise import fbm, palette, rng_for, value_noise, worley
from .texgen import normal_map


def _grid(n):
    c = (np.arange(n) + 0.5) / n * 2 - 1
    x, y = np.meshgrid(c, c)  # y grows downwards (image space)
    return x, y


def _wavy(rng, theta, amount, lobes=(2, 3, 5, 7)):
    """A ragged edge: a sum of sines round the circle, in [-amount, amount]."""
    out = np.zeros_like(theta)
    for k in lobes:
        out += np.sin(k * theta + rng.uniform(0, 2 * math.pi)) / k
    return out / sum(1 / k for k in lobes) * amount


def _blob(x, y, cx, cy, r, rng, rough=0.25, soft=0.08):
    """A soft-edged blob with a ragged outline: 1 inside, 0 outside."""
    dx, dy = x - cx, y - cy
    d = np.sqrt(dx * dx + dy * dy)
    edge = r * (1 + _wavy(rng, np.arctan2(dy, dx), rough))
    return np.clip((edge - d) / max(soft * r, 1e-3), 0, 1)


def _ellipse(x, y, cx, cy, rx, ry, angle=0.0, soft=0.02):
    c, s = math.cos(angle), math.sin(angle)
    u = ((x - cx) * c + (y - cy) * s) / rx
    v = (-(x - cx) * s + (y - cy) * c) / ry
    d = np.sqrt(u * u + v * v)
    return np.clip((1 - d) / max(soft / min(rx, ry), 1e-3), 0, 1)


def _col(n, rgb):
    return np.zeros((n, n, 3)) + np.array(rgb, float)


# Each painter: (n, rng) -> colour (n, n, 3), alpha (n, n) in [0, 1], height (n, n) in [0, 1]

def _blood_splat(n, rng):
    x, y = _grid(n)
    a = _blob(x, y, 0.0, 0.0, 0.38, rng, 0.35)
    for _ in range(int(rng.integers(14, 26))):  # droplets flung outward
        ang, dist = rng.uniform(0, 2 * math.pi), rng.uniform(0.35, 0.9)
        r = rng.uniform(0.015, 0.06) * (1.1 - dist)
        cx, cy = math.cos(ang) * dist, math.sin(ang) * dist
        a = np.maximum(a, _ellipse(x, y, cx, cy, r * 2.2, r, ang))
        a = np.maximum(a, _ellipse(x, y, cx * 0.8, cy * 0.8, r * 1.4, r * 0.4, ang))  # its streak
    shade = 0.75 + 0.35 * value_noise(n, 8, rng)
    colour = _col(n, (120, 12, 14)) * shade[:, :, None]
    return colour, a * 0.92, a * 0.15


def _blood_pool(n, rng):
    x, y = _grid(n)
    a = _blob(x, y, 0.0, 0.05, 0.62, rng, 0.18, 0.04)
    depth = np.clip(a * 1.5, 0, 1)
    colour = palette(depth, [(0, (130, 20, 18)), (1, (70, 6, 8))])
    sheen = np.clip(1 - np.abs(y + 0.25 + 0.1 * x) * 8, 0, 1) * a * 0.4  # a highlight
    colour = colour + sheen[:, :, None] * 120
    return colour, a * 0.95, a * 0.1


def _bullet_hole(n, rng):
    x, y = _grid(n)
    d = np.sqrt(x * x + y * y)
    theta = np.arctan2(y, x)
    hole = np.clip((0.16 - d) / 0.03, 0, 1)
    ring = np.clip((0.42 + _wavy(rng, theta, 0.12) - d) / 0.06, 0, 1)
    cracks = np.zeros_like(d)
    for _ in range(int(rng.integers(5, 9))):  # radial cracks
        a0 = rng.uniform(0, 2 * math.pi)
        length = rng.uniform(0.5, 0.95)
        dist = np.abs(np.sin(theta - a0)) * d
        cracks = np.maximum(cracks, np.clip(1 - dist / 0.012, 0, 1) * (np.cos(theta - a0) > 0) * (d < length))
    a = np.maximum(np.maximum(hole, ring * 0.55), cracks * 0.8)
    colour = palette(np.clip(1 - d / 0.45, 0, 1), [(0, (90, 86, 80)), (0.7, (40, 38, 36)), (1, (8, 8, 8))])
    height = np.clip(0.5 + ring * 0.25 - hole * 0.5 - cracks * 0.2, 0, 1)
    return colour, a, height


def _crack(n, rng):
    x, y = _grid(n)
    f1, f2, _ = worley(n, 5, rng)
    wob = fbm(n, rng, 4, 3)
    edge = np.clip(1 - (f2 - f1 + (wob - 0.5) * 0.15) / 0.06, 0, 1)
    mask = _blob(x, y, 0.0, 0.0, 0.7, rng, 0.3, 0.5)
    a = edge * mask
    colour = _col(n, (24, 22, 20))
    return colour, np.clip(a * 1.2, 0, 1), 1 - a * 0.6


def _scorch(n, rng):
    x, y = _grid(n)
    noise = value_noise(n, 6, rng) * 0.6 + value_noise(n, 16, rng) * 0.4
    a = _blob(x, y, 0.0, 0.0, 0.7, rng, 0.2, 0.6) * (0.7 + 0.4 * noise)
    colour = _col(n, (22, 18, 16)) * (0.7 + 0.6 * noise[:, :, None])
    return colour, np.clip(a, 0, 0.9), a * 0.05


def _puddle(n, rng):
    x, y = _grid(n)
    a = _blob(x, y, 0.0, 0.0, 0.66, rng, 0.25, 0.1)
    sky = palette(np.clip(0.5 - y * 0.5, 0, 1), [(0, (70, 80, 92)), (1, (150, 165, 180))])  # a reflection
    colour = sky * (0.9 + 0.2 * value_noise(n, 4, rng))[:, :, None]
    rim = np.clip(a * (1 - a) * 4, 0, 1)
    colour = colour * (1 - rim[:, :, None] * 0.5) + np.array([60.0, 50, 40]) * rim[:, :, None] * 0.5
    return colour, a * 0.75, 0.5 - a * 0.05


def _oil_stain(n, rng):
    x, y = _grid(n)
    a = _blob(x, y, 0.0, 0.0, 0.55, rng, 0.3, 0.3)
    for _ in range(4):
        a = np.maximum(a, _blob(x, y, rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), rng.uniform(0.1, 0.22), rng,
                                0.3, 0.4))
    tint = np.clip(np.sin((np.sqrt(x * x + y * y) * 22 + value_noise(n, 5, rng) * 6)) * 0.5 + 0.5, 0, 1)
    colour = _col(n, (20, 20, 24)) + tint[:, :, None] * np.array([18.0, 8, 26]) * a[:, :, None]
    return colour, a * 0.85, a * 0.03


def _moss(n, rng):
    x, y = _grid(n)
    a = _blob(x, y, 0.0, 0.0, 0.62, rng, 0.35, 0.3)
    clumps = fbm(n, rng, 8, 4)
    a = a * np.clip((clumps - 0.3) * 3, 0, 1)
    colour = palette(clumps, [(0, (40, 62, 22)), (0.5, (78, 110, 36)), (1, (130, 150, 60))])
    return colour, a, a * clumps


def _leaves(n, rng):
    x, y = _grid(n)
    colour = np.zeros((n, n, 3))
    a = np.zeros((n, n))
    height = np.zeros((n, n))
    tones = [(170, 70, 20), (200, 120, 30), (150, 40, 20), (180, 150, 50), (110, 70, 30)]
    for _ in range(int(rng.integers(28, 44))):
        cx, cy = rng.uniform(-0.85, 0.85), rng.uniform(-0.85, 0.85)
        if cx * cx + cy * cy > 0.8:
            continue
        r = rng.uniform(0.05, 0.1)
        ang = rng.uniform(0, math.pi)
        leaf = _ellipse(x, y, cx, cy, r, r * 0.45, ang)
        tone = np.array(tones[int(rng.integers(0, len(tones)))], float) * rng.uniform(0.8, 1.1)
        colour = colour * (1 - leaf[:, :, None]) + tone * leaf[:, :, None]
        a = np.maximum(a, leaf)
        height = np.maximum(height, leaf * rng.uniform(0.3, 0.6))
    return colour, a, height


def _dirt(n, rng):
    x, y = _grid(n)
    noise = fbm(n, rng, 6, 4)
    a = _blob(x, y, 0.0, 0.0, 0.62, rng, 0.25, 0.5) * np.clip(noise * 1.6, 0, 1)
    colour = palette(noise, [(0, (70, 50, 30)), (1, (130, 100, 64))])
    return colour, np.clip(a, 0, 0.9), noise * a * 0.5


def _snow(n, rng):
    x, y = _grid(n)
    noise = fbm(n, rng, 5, 4)
    a = _blob(x, y, 0.0, 0.0, 0.6, rng, 0.3, 0.35) * np.clip(0.5 + noise, 0, 1)
    colour = palette(noise, [(0, (200, 210, 225)), (1, (250, 252, 255))])
    return colour, np.clip(a * 1.2, 0, 1), a * (0.6 + 0.4 * noise)


def _footprints(n, rng):
    """Boot prints, two to a tile, walking up the image; tiles along v."""
    x, y = _grid(n)
    a = np.zeros((n, n))
    for side, cy in ((-1, 0.5), (1, -0.5)):
        cx = side * 0.16
        sole = _ellipse(x, y, cx, cy - 0.12, 0.1, 0.2, 0.0, 0.03)
        heel = _ellipse(x, y, cx, cy + 0.24, 0.085, 0.1, 0.0, 0.03)
        ridges = (np.sin(y * n * 0.9) > 0) * 0.35 + 0.65  # tread
        a = np.maximum(a, np.maximum(sole, heel) * ridges)
    colour = _col(n, (52, 40, 30))
    return colour, a * 0.8, 0.5 - a * 0.3


def _paw_prints(n, rng):
    x, y = _grid(n)
    a = np.zeros((n, n))
    for side, cy in ((-1, 0.5), (1, -0.5)):
        cx = side * 0.14
        a = np.maximum(a, _ellipse(x, y, cx, cy + 0.06, 0.09, 0.075, 0.0, 0.02))
        for tx, ty in ((-0.08, -0.08), (-0.03, -0.13), (0.03, -0.13), (0.08, -0.08)):
            a = np.maximum(a, _ellipse(x, y, cx + tx, cy + ty, 0.03, 0.038, 0.0, 0.01))
    colour = _col(n, (56, 44, 34))
    return colour, a * 0.8, 0.5 - a * 0.3


def _tyre_tracks(n, rng):
    x, y = _grid(n)
    a = np.zeros((n, n))
    for cx in (-0.55, 0.55):
        band = np.clip((0.2 - np.abs(x - cx)) / 0.02, 0, 1)
        tread = (np.sin((y + np.abs(x - cx) * 0.6) * math.pi * 8) > -0.2) * 0.5 + 0.5  # chevrons, 8 a tile
        a = np.maximum(a, band * tread)
    colour = _col(n, (46, 38, 30))
    return colour, a * 0.7, 0.5 - a * 0.25



def _hoof_prints(n, rng):
    """Shod hooves at a walk: a horseshoe's U, toe up the image, two to a tile; tiles along v."""
    x, y = _grid(n)
    a = np.zeros((n, n))
    for side, cy in ((-1, 0.5), (1, -0.5)):
        cx = side * 0.2
        outer = _ellipse(x, y, cx, cy, 0.17, 0.2, 0.0, 0.02)
        inner = _ellipse(x, y, cx, cy, 0.11, 0.14, 0.0, 0.02)
        heel = np.clip((cy + 0.08 - y) / 0.02, 0, 1)                   # the shoe's U is open at the heel
        shoe = outer * (1 - inner) * heel
        frog = _ellipse(x, y, cx, cy + 0.07, 0.035, 0.08, 0.0, 0.02)    # the V in the middle of the hoof
        sole = outer * 0.25
        a = np.maximum(a, np.maximum(np.maximum(shoe, frog * 0.6), sole))
    colour = _col(n, (54, 42, 32))
    return colour, a * 0.8, 0.5 - a * 0.3


def _bike_track(n, rng):
    """One narrow knobbly tyre's line down the middle (a bicycle or a motorbike); tiles along v."""
    x, y = _grid(n)
    wob = np.sin(y * math.pi * 2) * 0.03                              # a rider never holds quite straight
    band = np.clip((0.1 - np.abs(x - wob)) / 0.02, 0, 1)
    knobs = (np.sin(y * math.pi * 16) > 0) * 0.45 + 0.55
    colour = _col(n, (48, 38, 30))
    return colour, band * knobs * 0.75, 0.5 - band * knobs * 0.25


def _tank_treads(n, rng):
    """Two broad caterpillar tracks with their cross bars, 10 links a tile; tiles along v."""
    x, y = _grid(n)
    a = np.zeros((n, n))
    for cx in (-0.62, 0.62):
        band = np.clip((0.32 - np.abs(x - cx)) / 0.02, 0, 1)
        bars = np.clip((np.abs(np.sin(y * math.pi * 10)) - 0.35) * 4, 0, 1)
        a = np.maximum(a, band * (0.35 + 0.65 * bars))
    colour = _col(n, (44, 36, 28))
    return colour, a * 0.8, 0.5 - a * 0.35


def _skid_marks(n, rng):
    """Two black rubber streaks where a car braked hard, darkest where it stopped (the top)."""
    x, y = _grid(n)
    a = np.zeros((n, n))
    swerve = rng.uniform(-0.15, 0.15)
    for cx in (-0.5, 0.5):
        path = cx * 0.85 + swerve * (1 - (y + 1) / 2) ** 2
        band = np.clip((0.12 - np.abs(x - path)) / 0.03, 0, 1)
        ends = np.clip((0.9 - np.abs(y)) / 0.15, 0, 1)                 # faded in and out, no hard edge
        a = np.maximum(a, band * ends * np.clip((1 - y) / 1.4, 0.15, 1) * (0.75 + 0.25 * fbm(n, rng, 8, 3)))
    colour = _col(n, (18, 18, 20))
    return colour, np.clip(a, 0, 1) * 0.85, 0.5 - a * 0.05


def _claw_marks(n, rng):
    x, y = _grid(n)
    a = np.zeros((n, n))
    height = np.full((n, n), 0.5)
    lean = rng.uniform(-0.3, 0.3)
    for k in range(4):
        cx = -0.36 + 0.24 * k + rng.uniform(-0.03, 0.03)
        t = np.clip((y + 0.75) / 1.5, 0, 1)  # along the slash
        mid = cx + lean * y + 0.08 * np.sin(t * math.pi)
        width = 0.035 * np.sin(t * math.pi) ** 0.7
        gash = np.clip((width - np.abs(x - mid)) / 0.01, 0, 1) * (np.abs(y) < 0.75)
        a = np.maximum(a, gash)
        height = np.minimum(height, 0.5 - gash * 0.45)
    colour = _col(n, (30, 24, 20)) + np.clip(height - 0.3, 0, 1)[:, :, None] * 40
    return colour, a, height


def _rune_circle(n, rng):
    x, y = _grid(n)
    d = np.sqrt(x * x + y * y)
    theta = np.arctan2(y, x)
    glow = np.zeros_like(d)
    for r, w in ((0.88, 0.018), (0.74, 0.012), (0.34, 0.012)):
        glow = np.maximum(glow, np.clip(1 - np.abs(d - r) / w, 0, 1))
    k = int(rng.integers(5, 8))  # a star of k points between the rings
    for i in range(k):
        a0, a1 = 2 * math.pi * i / k, 2 * math.pi * (i + 2) / k
        p0, p1 = np.array([math.cos(a0), math.sin(a0)]) * 0.74, np.array([math.cos(a1), math.sin(a1)]) * 0.74
        seg = p1 - p0
        t = np.clip(((x - p0[0]) * seg[0] + (y - p0[1]) * seg[1]) / (seg @ seg), 0, 1)
        dist = np.hypot(x - (p0[0] + t * seg[0]), y - (p0[1] + t * seg[1]))
        glow = np.maximum(glow, np.clip(1 - dist / 0.01, 0, 1))
    marks = 24  # glyph ticks round the band between the outer rings
    band = (d > 0.76) & (d < 0.86)
    cell = np.floor((theta + math.pi) / (2 * math.pi) * marks)
    pattern = rng.integers(0, 4, marks)
    frac = ((theta + math.pi) / (2 * math.pi) * marks) % 1
    tick = np.zeros_like(d)
    for v in range(4):
        sel = pattern[cell.astype(int) % marks] == v
        shape = [np.abs(frac - 0.5) < 0.08, np.abs(d - 0.81) < 0.01, np.abs(frac - 0.3) < 0.07,
                 (np.abs(frac - 0.5) < 0.25) & (np.abs(d - 0.79) < 0.008)][v]
        tick = np.maximum(tick, (sel & shape & band).astype(float))
    glow = np.maximum(glow, tick)
    halo = np.clip(1 - np.abs(d - 0.8) / 0.25, 0, 1) * 0.25
    hue = [(120, 170, 255), (190, 110, 255), (90, 230, 160), (255, 140, 60)][int(rng.integers(0, 4))]
    a = np.clip(glow + halo, 0, 1)
    colour = np.array(hue, float) * (0.6 + 0.4 * glow[:, :, None]) + glow[:, :, None] * 80
    return colour, a, 0.5 + glow * 0.05


def _slime(n, rng):
    x, y = _grid(n)
    a = _blob(x, y, 0.0, 0.1, 0.32, rng, 0.25, 0.1)
    for k in range(5):  # a trail behind it
        a = np.maximum(a, _blob(x, y, rng.uniform(-0.1, 0.1), 0.35 + 0.12 * k, 0.24 - 0.035 * k, rng, 0.3, 0.2))
    colour = palette(a, [(0, (90, 160, 40)), (1, (140, 220, 70))])
    sheen = np.clip(1 - np.hypot(x + 0.1, y + 0.05) / 0.1, 0, 1)
    colour = colour + sheen[:, :, None] * 100
    return colour, a * 0.8, a * 0.3


def _paint_splat(n, rng):
    x, y = _grid(n)
    a = _blob(x, y, 0.0, 0.0, 0.4, rng, 0.4, 0.05)
    for _ in range(int(rng.integers(10, 18))):
        ang, dist = rng.uniform(0, 2 * math.pi), rng.uniform(0.4, 0.85)
        r = rng.uniform(0.02, 0.07)
        a = np.maximum(a, _ellipse(x, y, math.cos(ang) * dist, math.sin(ang) * dist, r, r, 0.0, 0.01))
    hues = [(220, 40, 40), (40, 120, 220), (240, 200, 40), (60, 180, 80), (230, 230, 230), (180, 60, 200)]
    colour = _col(n, hues[int(rng.integers(0, len(hues)))]) * (0.9 + 0.1 * value_noise(n, 8, rng))[:, :, None]
    return colour, a, a * 0.1


# name: (painter, size in metres, surface, blend, tile)
DECALS = {
    "blood_splat": (_blood_splat, 1.2, "any", "alpha", "none"),
    "blood_pool": (_blood_pool, 1.4, "ground", "alpha", "none"),
    "bullet_hole": (_bullet_hole, 0.15, "wall", "alpha", "none"),
    "crack": (_crack, 1.5, "any", "alpha", "none"),
    "scorch": (_scorch, 2.5, "any", "alpha", "none"),
    "puddle": (_puddle, 1.6, "ground", "alpha", "none"),
    "oil_stain": (_oil_stain, 1.5, "ground", "alpha", "none"),
    "moss": (_moss, 1.2, "any", "alpha", "none"),
    "leaves": (_leaves, 1.5, "ground", "alpha", "none"),
    "dirt": (_dirt, 2.0, "any", "alpha", "none"),
    "snow": (_snow, 2.0, "ground", "alpha", "none"),
    "footprints": (_footprints, 0.8, "ground", "alpha", "v"),
    "paw_prints": (_paw_prints, 0.6, "ground", "alpha", "v"),
    "tyre_tracks": (_tyre_tracks, 2.2, "ground", "alpha", "v"),
    "hoof_prints": (_hoof_prints, 0.6, "ground", "alpha", "v"),
    "bike_track": (_bike_track, 0.5, "ground", "alpha", "v"),
    "tank_treads": (_tank_treads, 3.4, "ground", "alpha", "v"),
    "skid_marks": (_skid_marks, 2.0, "ground", "alpha", "none"),
    "claw_marks": (_claw_marks, 0.8, "wall", "alpha", "none"),
    "rune_circle": (_rune_circle, 3.0, "ground", "additive", "none"),
    "slime": (_slime, 1.2, "ground", "alpha", "none"),
    "paint_splat": (_paint_splat, 1.0, "any", "alpha", "none"),
}
NAMES = list(DECALS)


def _paint(name, size, seed):
    try:
        painter = DECALS[name][0]
    except KeyError:
        raise ValueError(f"unknown decal {name!r}: use one of {NAMES}") from None
    return painter(size, rng_for("decal", name, seed))


def make(name, size=128, seed=0):
    """(RGBA uint8 image, info) for decal `name`."""
    colour, alpha, _ = _paint(name, size, seed)
    _, size_m, surface, blend, tile = DECALS[name]
    img = np.concatenate([np.clip(colour, 0, 255), np.clip(alpha, 0, 1)[:, :, None] * 255], axis=2)
    return img.astype(np.uint8), {"size_m": size_m, "surface": surface, "blend": blend, "tile": tile, "size": size}


def normal(name, size=128, seed=0, strength=None):
    """The decal's tangent-space normal map (RGB uint8, OpenGL convention)."""
    _, alpha, height = _paint(name, size, seed)
    return normal_map(height * np.clip(alpha * 2, 0, 1), size / 16 if strength is None else strength)


def atlas(names=None, size=128, seed=0, columns=None, normals=False):
    """Pack decals into one sheet: (image, {name: dict(uv=[u0, v0, u1, v1], ...info)}),
    plus the matching normal sheet when normals=True."""
    names = list(names or NAMES)
    columns = columns or math.ceil(math.sqrt(len(names)))
    rows = math.ceil(len(names) / columns)
    sheet = np.zeros((rows * size, columns * size, 4), np.uint8)
    nsheet = np.zeros((rows * size, columns * size, 3), np.uint8) + np.array([128, 128, 255], np.uint8)
    index = {}
    for i, name in enumerate(names):
        r, c = divmod(i, columns)
        img, info = make(name, size, seed)
        sheet[r * size:(r + 1) * size, c * size:(c + 1) * size] = img
        if normals:
            nsheet[r * size:(r + 1) * size, c * size:(c + 1) * size] = normal(name, size, seed)
        index[name] = dict(info, uv=[c / columns, r / rows, (c + 1) / columns, (r + 1) / rows])
    return (sheet, index, nsheet) if normals else (sheet, index)
