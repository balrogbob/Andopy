"""Atlas tiles for dungeons (the "dungeon" layout): dark stone, brick and
crypt walls, an ossuary of skulls, cave and mine rock, slimy sewer brick, a
carved frieze; flagstone, checkered, cave, wet and mossy floors, sludge,
lava, a pit, a rune circle, a drain grate and a pressure plate; iron bars,
cobwebs, a portcullis, dungeon doors and a trapdoor; scattered bones and
blood (cut-outs); banners, a tapestry, candle wax, slime, glowing mushrooms
and a heap of gold. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (n x n x 4 for cut-outs, alpha 0 or 255), u right,
v down: walls put the ground at the bottom of the tile.
"""

import math

import numpy as np

from . import atlas
from .noise import blur, fbm, mix, palette, rgb, shade, speckle, worley
from .sitetex import _rand
from .structtex import _courses, _grime
from .ui import sd_box, sd_circle, sd_segment
from .urbantex import _cov, _fill, _paint, _sd_poly, _xy

D = atlas.DUNGEON_COLOURS


def _rgba(img, alpha):
    return np.concatenate([img, np.where(alpha, 255.0, 0.0)[..., None]], -1)


# --------------------------------------------------------------------------- walls

def _blocks(n, rng, colour, rows, cols, mortar, bevel=0.6, tone=0.3):
    """Big stone blocks in running bond, each lit along its top and left edges."""
    yy, xx = np.mgrid[0:n, 0:n]
    h, w = n // rows, n // cols
    row = yy // h
    off = (row % 2) * (w // 2)
    ly, lx = (yy % h) / h, ((xx + off) % w) / w
    ids = row * 131 + (xx + off) // w * 31
    base = shade(_fill(n, colour), 1.0 - tone / 2 + tone * _rand(ids.astype(float)))
    base = shade(base, 0.82 + 0.3 * fbm(n, rng, 6, 4))
    edge = np.minimum(np.minimum(ly, 1 - ly) * h, np.minimum(lx, 1 - lx) * w)  # pixels to the block edge
    rim = np.clip(edge / max(2.0, n / 40), 0, 1)
    light = np.where((ly < 0.5) & (ly * h < lx * w) | (lx < 0.5) & (lx * w < ly * h), 1.0 + 0.25 * bevel, 1.0)
    out = shade(base, np.where(rim < 1, light * (0.75 + 0.25 * rim), 1.0))
    joint = edge < max(1.0, n / 64)
    out[joint] = rgb(mortar)[0, 0] * (0.85 + 0.3 * rng.random(joint.sum()))[:, None]
    return out, joint


def dungeon_wall(n, rng):
    """Large dark blocks with soot and damp towards the floor."""
    out, _ = _blocks(n, rng, D["dungeon_wall"], 4, 2, (40, 40, 44))
    return _grime(n, rng, out, 0.4) + speckle(n, rng, 10)[:, :, None]


def _moss(n, rng, out, amount=0.5, bottom=True):
    x, y = _xy(n)
    m = fbm(n, rng, 5, 5)
    t = np.clip((m - 0.62 + (0.25 * y if bottom else 0.0)) * 4.0 * amount, 0, 1)
    green = palette(fbm(n, rng, 10, 3), [(0.0, (46, 70, 34)), (1.0, (96, 120, 52))])
    return mix(out, green, t)


def dungeon_wall_mossy(n, rng):
    return _moss(n, rng, dungeon_wall(n, rng), 0.9) + speckle(n, rng, 8)[:, :, None]


def _cracks(n, rng, out, count=3, dark=0.35):
    """Branching hairline cracks (random walks)."""
    x, y = _xy(n)
    d = np.full((n, n), 9.0)
    for _ in range(count):
        px, py = rng.random(2)
        a = rng.uniform(0, 2 * math.pi)
        for _ in range(7):
            a += rng.uniform(-0.8, 0.8)
            qx, qy = px + math.cos(a) * 0.08, py + math.sin(a) * 0.08
            d = np.minimum(d, sd_segment(x, y, px, py, qx, qy))
            if rng.random() < 0.3:  # a short branch
                b = a + rng.choice([-1, 1]) * 1.1
                d = np.minimum(d, sd_segment(x, y, qx, qy, qx + math.cos(b) * 0.06, qy + math.sin(b) * 0.06))
            px, py = qx, qy
    c = _cov(d - 0.6 / n, n)
    out = shade(out, 1.0 - (1.0 - dark) * c)
    halo = _cov(d - 2.0 / n, n) * (1 - c)
    return shade(out, 1.0 + 0.12 * halo)


def dungeon_wall_cracked(n, rng):
    return _cracks(n, rng, dungeon_wall(n, rng), 4)


def dungeon_brick(n, rng):
    """Small old bricks, sooty and uneven."""
    out, _ = _courses(n, rng, 10, 5, rgb((52, 44, 40))[0, 0],
                      lambda n: shade(_fill(n, D["dungeon_brick"]), 0.75 + 0.4 * fbm(n, rng, 8, 3)))
    soot = np.clip(fbm(n, rng, 3, 4) - 0.45, 0, 1) * 1.4
    out = mix(out, rgb((30, 28, 28)), soot)
    return _grime(n, rng, out, 0.3) + speckle(n, rng, 12)[:, :, None]


def crypt_wall(n, rng):
    """Pale limestone ashlar, stained by damp."""
    out, _ = _blocks(n, rng, D["crypt_wall"], 5, 3, (110, 100, 84), tone=0.18)
    stain = np.clip(fbm(n, rng, 3, 5, stretch=(1, 4)) - 0.5, 0, 1) * 1.2
    out = mix(out, rgb((110, 100, 80)), stain)
    return _grime(n, rng, out, 0.35) + speckle(n, rng, 8)[:, :, None]


def ossuary(n, rng):
    """Rows of skulls set in dark mortar, with stacked long bones between the rows."""
    x, y = _xy(n)
    out = shade(_fill(n, (60, 52, 44)), 0.8 + 0.3 * fbm(n, rng, 6, 3))
    bone = rgb(D["bones_decal"])[0, 0]
    rows = 3
    for r in range(rows):
        cy = (r + 0.5) / rows
        # long bones under each row of skulls
        for k in range(3):
            by = cy + 0.11 + k * 0.035
            if by < 1:
                d = np.abs(y - by) - 0.013
                out = mix(out, shade(np.broadcast_to(bone, (n, n, 3)), 0.8 + 0.15 * k), _cov(d, n))
        for c in range(4):
            cx = (c + 0.5 + 0.5 * (r % 2)) / 4 % 1.0
            for wrap in (-1.0, 0.0, 1.0):
                sx = cx + wrap
                d = sd_circle(x, y, sx, cy - 0.01, 0.085)
                d = np.minimum(d, sd_box(x, y, sx, cy + 0.06, 0.05, 0.03, 0.01))
                tone = 0.85 + 0.2 * _rand(np.full((n, n), float(r * 7 + c)))
                skull = shade(np.broadcast_to(bone, (n, n, 3)), tone * (1.05 - 0.6 * np.clip(np.hypot(
                    x - sx + 0.03, y - cy + 0.05) - 0.03, 0, 1)))
                out = mix(out, skull, _cov(d, n))
                for ex in (-0.035, 0.035):
                    out = _paint(out, (24, 20, 18), _cov(sd_circle(x, y, sx + ex, cy - 0.005, 0.022), n))
                out = _paint(out, (34, 28, 24), _cov(_sd_poly(x, y, [(sx - 0.012, cy + 0.04), (sx + 0.012, cy + 0.04),
                                                                      (sx, cy + 0.015)]), n))
                for tx in (-0.03, -0.01, 0.01, 0.03):
                    out = _paint(out, (60, 50, 40), _cov(np.abs(x - sx - tx) - 0.003, n)
                                 * (np.abs(y - cy - 0.075) < 0.012))
    return _grime(n, rng, out, 0.2) + speckle(n, rng, 8)[:, :, None]


def _rock(n, rng, colour, facets=7, strata=0.25):
    """Rough rock: lit facets, strata and dark seams."""
    f1, f2, ids = worley(n, facets, rng)
    tone = _rand(ids.astype(float))
    x, y = _xy(n)
    out = shade(_fill(n, colour), 0.7 + 0.35 * tone + 0.25 * np.clip(f1, 0, 1))
    band = fbm(n, rng, 2, 4, stretch=(1, 4))
    out = shade(out, 1.0 - strata / 2 + strata * band)
    out[(f2 - f1) < 0.06] *= 0.55
    return shade(out, 0.85 + 0.25 * fbm(n, rng, 8, 3))


def cave_wall(n, rng):
    return _grime(n, rng, _rock(n, rng, D["cave_wall"]), 0.3) + speckle(n, rng, 14)[:, :, None]


def mine_wall(n, rng):
    """Rock with veins of ore glinting in it."""
    out = _rock(n, rng, D["mine_wall"], 8, 0.35)
    f1, _, ids = worley(n, 12, rng)
    vein = (f1 < 0.22) & (_rand(ids.astype(float) * 3.1) > 0.7)
    metal = np.where(_rand(ids.astype(float) * 5.7) > 0.5, 1, 0)[..., None]
    gold, copper = rgb((236, 190, 70))[0, 0], rgb((200, 120, 70))[0, 0]
    flecks = gold * metal + copper * (1 - metal)
    out = np.where(vein[..., None], flecks * (0.8 + 0.4 * (0.22 - f1[..., None]) / 0.22), out)
    return _grime(n, rng, out, 0.3) + speckle(n, rng, 14)[:, :, None]


def sewer_brick(n, rng):
    """Brick slick with slime below the waterline and drips above it."""
    out, _ = _courses(n, rng, 8, 4, rgb((50, 52, 40))[0, 0],
                      lambda n: shade(_fill(n, (104, 98, 76)), 0.8 + 0.3 * fbm(n, rng, 8, 3)))
    x, y = _xy(n)
    line = 0.72 + 0.03 * fbm(n, rng, 4, 3)
    slime = rgb((70, 96, 40))
    out = np.where((y > line)[..., None], mix(out, slime, 0.65), out)
    drips = (fbm(n, rng, 1, 3, stretch=(1, 24)) > 0.62) & (y > 0.3) & (y < line)
    out[drips] = mix(out, slime, 0.5)[drips]
    out[np.abs(y - line) < 0.012] *= 0.6
    return out + speckle(n, rng, 8)[:, :, None]


def wall_carving(n, rng):
    """A carved frieze: a band of figures and knotwork, lit from the top left."""
    x, y = _xy(n)
    h = np.zeros((n, n))
    h += 0.4 * (np.abs(y - 0.08) < 0.04) + 0.4 * (np.abs(y - 0.92) < 0.04)  # mouldings
    # repeating motif: a standing figure in an arch, twice across
    for cx in (0.25, 0.75):
        arch = np.minimum(sd_box(x, y, cx, 0.58, 0.17, 0.3), sd_circle(x, y, cx, 0.3, 0.17))
        h += 0.5 * _cov(arch, n) - 0.5 * _cov(arch + 0.03, n)
        body = np.minimum(sd_circle(x, y, cx, 0.32, 0.05), sd_box(x, y, cx, 0.58, 0.06, 0.18, 0.03))
        body = np.minimum(body, sd_segment(x, y, cx - 0.06, 0.48, cx - 0.12, 0.62) - 0.02)
        body = np.minimum(body, sd_segment(x, y, cx + 0.06, 0.48, cx + 0.12, 0.36) - 0.02)
        h += 0.8 * _cov(body, n)
    h = blur(h, max(1, n // 64))
    light = np.roll(h, 1, 0) - h + np.roll(h, 1, 1) - h
    out = shade(_fill(n, D["wall_carving"]), 0.85 + 0.2 * fbm(n, rng, 6, 4) + 1.6 * light - 0.15 * h)
    return _grime(n, rng, out, 0.25) + speckle(n, rng, 6)[:, :, None]


# --------------------------------------------------------------------------- floors

def _flags(n, rng, colour, cells=3, gap=(30, 30, 32), tone=0.3):
    """Irregular flagstones with dark gaps; returns (image, gap distance)."""
    f1, f2, ids = worley(n, cells, rng, 0.7)
    edge = (f2 - f1) * n / cells  # pixels to the joint
    base = shade(_fill(n, colour), 1 - tone / 2 + tone * _rand(ids.astype(float)))
    out = shade(base, 0.8 + 0.3 * fbm(n, rng, 8, 4))
    out = shade(out, 0.82 + 0.18 * np.clip(edge / (n / 20), 0, 1))  # worn, rounded edges
    joint = edge < max(1.2, n / 48)
    out[joint] = rgb(gap)[0, 0]
    return out, edge


def flagstone(n, rng):
    out, _ = _flags(n, rng, D["flagstone"])
    return out + speckle(n, rng, 10)[:, :, None]


def flagstone_dark(n, rng):
    out, _ = _flags(n, rng, D["flagstone_dark"], 4, (18, 18, 22))
    return out + speckle(n, rng, 8)[:, :, None]


def floor_cracked(n, rng):
    out, _ = _flags(n, rng, D["floor_cracked"])
    return _cracks(n, rng, out, 5) + speckle(n, rng, 10)[:, :, None]


def floor_mossy(n, rng):
    out, edge = _flags(n, rng, D["flagstone"])
    out = _moss(n, rng, out, 0.6, bottom=False)
    in_gaps = np.clip(1.0 - edge / (n / 14), 0, 1) * (fbm(n, rng, 6, 3) > 0.4)
    return mix(out, rgb((70, 100, 44)), in_gaps) + speckle(n, rng, 10)[:, :, None]


def floor_checker(n, rng):
    """Black and white marble in a 4 x 4 checker, veined and worn."""
    x, y = _xy(n)
    k = 4
    dark = ((np.floor(x * k) + np.floor(y * k)) % 2) == 1
    vein = np.abs(fbm(n, rng, 2, 5, stretch=(1, 2)) - 0.5) < 0.006 + 0.5 / n
    white = shade(_fill(n, (210, 206, 198)), 0.9 + 0.1 * fbm(n, rng, 6, 3))
    black = shade(_fill(n, (40, 40, 44)), 0.9 + 0.2 * fbm(n, rng, 6, 3))
    out = np.where(dark[..., None], black, white)
    out[vein] = np.where(dark[vein][..., None], rgb((80, 80, 88))[0, 0], rgb((176, 172, 166))[0, 0])
    out[((x * k) % 1 < 0.02) | ((y * k) % 1 < 0.02)] *= 0.6
    return shade(out, 0.9 + 0.12 * fbm(n, rng, 2, 3)) + speckle(n, rng, 6)[:, :, None]


def cave_floor(n, rng):
    """Packed earth with pebbles and rock showing through."""
    f1, f2, ids = worley(n, 10, rng)
    out = shade(_fill(n, D["cave_floor"]), 0.8 + 0.3 * fbm(n, rng, 5, 5))
    pebble = (f1 < 0.3) & (_rand(ids.astype(float)) > 0.55)
    stone = shade(_fill(n, (120, 114, 104)), 0.8 + 0.5 * (0.3 - f1) / 0.3 * pebble)
    out = np.where(pebble[..., None], stone, out)
    return out + speckle(n, rng, 14)[:, :, None]


def wet_stone(n, rng):
    """Dark flags with puddles that catch the light."""
    out, _ = _flags(n, rng, D["wet_stone"], 4, (22, 24, 28))
    wet = np.clip((fbm(n, rng, 3, 5) - 0.55) * 5, 0, 1)
    sheen = mix(out, rgb((120, 130, 140)), wet * 0.45 * fbm(n, rng, 12, 2))
    return sheen + speckle(n, rng, 6)[:, :, None]


def sludge(n, rng):
    """Murky green water with scum and bubbles."""
    f1, _, ids = worley(n, 14, rng)
    out = palette(fbm(n, rng, 4, 5), [(0.0, (40, 52, 26)), (0.6, (76, 92, 44)), (1.0, (120, 130, 60))])
    bubble = (f1 < 0.12) & (_rand(ids.astype(float)) > 0.8)
    out[bubble] = rgb((150, 160, 90))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def lava(n, rng):
    """Molten rock: bright flowing cores between darker, cooler skins."""
    heat = fbm(n, rng, 3, 5)
    f1, f2, _ = worley(n, 5, rng)
    heat = np.clip(heat * 0.7 + 0.5 * np.clip(f2 - f1, 0, 1), 0, 1)
    return palette(heat, [(0.0, (90, 16, 8)), (0.35, (200, 50, 10)), (0.6, (255, 130, 20)),
                          (0.85, (255, 210, 80)), (1.0, (255, 250, 200))])


def lava_crust(n, rng):
    """Cooled black rock split by glowing cracks."""
    f1, f2, _ = worley(n, 6, rng)
    out = shade(_fill(n, D["lava_crust"]), 0.75 + 0.4 * fbm(n, rng, 8, 4))
    crack = np.clip(1.0 - (f2 - f1) / 0.12, 0, 1)
    glow = palette(crack, [(0.0, (60, 20, 10)), (0.6, (230, 80, 20)), (1.0, (255, 200, 80))])
    return mix(out, glow, crack ** 1.5) + speckle(n, rng, 10)[:, :, None]


def pit(n, rng):
    """The walls of a hole: rock fading to black with depth (down the tile)."""
    x, y = _xy(n)
    rock = _rock(n, rng, (70, 64, 58), 6)
    return shade(rock, np.clip(1.0 - y * 1.1, 0.02, 1.0) ** 1.5)


def rune_floor(n, rng):
    """Dark flags with a glowing circle of runes (drawn unlit)."""
    out, _ = _flags(n, rng, (50, 54, 64), 3, (16, 16, 20))
    out = shade(out, 0.7)
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    glow = rgb((120, 200, 255))[0, 0]
    line = _cov(np.abs(r - 0.42) - 0.012, n) + _cov(np.abs(r - 0.3) - 0.008, n)
    a = np.arctan2(y - 0.5, x - 0.5)
    k = 12
    seg = (a / (2 * math.pi) * k) % 1.0
    idx = np.floor((a / (2 * math.pi) + 0.5) * k)
    rune = (r > 0.32) & (r < 0.4) & ((np.abs(seg - 0.5) < 0.06) | (np.abs(r - 0.36 + 0.02 * np.sin(idx * 2.3)) < 0.008)
                                     & (np.abs(seg - 0.5) < 0.3))
    star = np.zeros((n, n))
    pts = [(0.5 + 0.3 * math.cos(t * 4 * math.pi / 5 - math.pi / 2), 0.5 + 0.3 * math.sin(t * 4 * math.pi / 5 - math.pi / 2))
           for t in range(6)]
    for p, q in zip(pts, pts[1:]):
        star = np.maximum(star, _cov(sd_segment(x, y, p[0], p[1], q[0], q[1]) - 0.006, n))
    cov = np.clip(line + rune + star, 0, 1)
    halo = np.clip(blur(cov, max(1, n // 32)) * 1.5, 0, 1)
    out = mix(out, glow * 0.6, halo * 0.5)
    return mix(out, glow, cov)


def grate_floor(n, rng):
    """An iron drain grate over dark water."""
    x, y = _xy(n)
    out = shade(_fill(n, (20, 24, 26)), 0.7 + 0.6 * fbm(n, rng, 6, 3))
    k = 8
    bar = ((x * k) % 1 < 0.28) | ((y * 2) % 1 < 0.08)
    iron = shade(_fill(n, (70, 68, 66)), 0.8 + 0.3 * fbm(n, rng, 10, 3))
    out = np.where(bar[..., None], iron, out)
    rim = (np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.06)
    out[rim] = shade(iron, 1.1)[rim]
    return out + speckle(n, rng, 8)[:, :, None]


def pressure_plate(n, rng):
    """A square stone plate, slightly sunk, in a ring of flags."""
    out, _ = _flags(n, rng, D["flagstone"], 3)
    x, y = _xy(n)
    plate = sd_box(x, y, 0.5, 0.5, 0.3, 0.3, 0.02)
    inner = shade(_fill(n, (122, 116, 104)), 0.85 + 0.2 * fbm(n, rng, 8, 3))
    out = mix(out, rgb((24, 22, 20)), _cov(plate - 0.02, n))
    out = mix(out, inner, _cov(plate, n))
    out = shade(out, 1.0 - 0.25 * _cov(np.abs(plate + 0.03) - 0.006, n))
    return out + speckle(n, rng, 8)[:, :, None]


# --------------------------------------------------------------------------- fittings

def iron_bars(n, rng):
    """Upright bars with two flat cross straps and rivets (cut-out)."""
    x, y = _xy(n)
    k = 5
    fx = (x * k) % 1.0
    bar = np.abs(fx - 0.5) < 0.12
    strap = (np.abs(y - 0.12) < 0.04) | (np.abs(y - 0.88) < 0.04)
    out = shade(_fill(n, D["iron_bars"]), 0.75 + 0.5 * np.cos((fx - 0.5) * math.pi * 3).clip(0, 1) * bar
                + 0.2 * fbm(n, rng, 6, 3))
    out[strap] *= 1.15
    out = mix(out, rgb((120, 70, 40)), np.clip(fbm(n, rng, 5, 4) - 0.6, 0, 1) * 2)  # rust
    return _rgba(out, bar | strap)


def cobweb(n, rng):
    """A web spun out from the top-left corner (cut-out, for corners)."""
    x, y = _xy(n)
    r = np.hypot(x, y)
    a = np.arctan2(y, x)  # 0 .. pi/2 inside the tile
    spokes = 7
    sa = a / (math.pi / 2) * spokes
    spoke = np.abs(sa - np.round(sa)) * r * (math.pi / 2) / spokes < 0.9 / n
    ring_r = r * (1.0 + 0.06 * np.sin(sa * math.pi))  # sagging between spokes
    rings = np.abs((ring_r * 9) % 1.0 - 0.5) > 0.5 - 0.9 / n * 9
    web = (spoke | rings) & (r < 0.98 - 0.08 * fbm(n, rng, 3, 3))
    web &= rng.random((n, n)) > 0.12  # broken strands
    out = shade(_fill(n, D["cobweb"]), 0.85 + 0.15 * fbm(n, rng, 6, 2))
    return _rgba(out, web)


def portcullis(n, rng):
    """An iron lattice with spiked ends along the bottom (cut-out)."""
    x, y = _xy(n)
    k = 4
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    up = np.abs(fx - 0.5) < 0.1
    across = (np.abs(fy - 0.5) < 0.08) & (y < 0.86)
    spike = (y > 0.86) & (np.abs(fx - 0.5) < 0.1 * (1.0 - (y - 0.86) / 0.14))
    solid = (up & (y <= 0.86)) | across | spike
    out = shade(_fill(n, D["portcullis"]), 0.8 + 0.3 * fbm(n, rng, 6, 3))
    out[across] *= 1.15
    rivet = across & up
    out[rivet] *= 1.4
    return _rgba(out, solid)


def door_iron(n, rng):
    """Riveted iron plates with a barred window at eye level."""
    x, y = _xy(n)
    out = shade(_fill(n, D["door_iron"]), 0.75 + 0.3 * fbm(n, rng, 4, 5))
    seams = (np.abs(y - 0.35) < 0.008) | (np.abs(y - 0.7) < 0.008) | (np.abs(x - 0.5) < 0.006)
    out[seams] *= 0.5
    for ry in (0.04, 0.31, 0.39, 0.66, 0.74, 0.96):
        for rx in np.linspace(0.05, 0.95, 9):
            out = shade(out, 1 + 0.5 * _cov(sd_circle(x, y, rx, ry, 0.012), n))
    win = sd_box(x, y, 0.5, 0.2, 0.2, 0.08)
    out = mix(out, rgb((10, 10, 10)), _cov(win, n))
    for bx in (0.38, 0.46, 0.54, 0.62):
        out = mix(out, rgb((60, 58, 58)), _cov(np.maximum(win, np.abs(x - bx) - 0.012), n))
    out = mix(out, rgb((140, 80, 40)), np.clip(fbm(n, rng, 6, 4) - 0.58, 0, 1) * 2.5)
    return _grime(n, rng, out, 0.3) + speckle(n, rng, 8)[:, :, None]


def door_dungeon(n, rng):
    """Heavy dark planks with three studded iron bands and a ring pull."""
    x, y = _xy(n)
    k = 5
    fx = (x * k) % 1.0
    grain = fbm(n, rng, 3, 5, stretch=(10, 1))
    out = shade(_fill(n, D["door_dungeon"]), 0.75 + 0.3 * grain + 0.12 * _rand(np.floor(x * k)))
    out[fx < 0.05] *= 0.5
    iron = rgb((40, 38, 38))[0, 0]
    for cy in (0.15, 0.5, 0.85):
        band = np.abs(y - cy) < 0.045
        out[band] = iron * (0.9 + 0.2 * fbm(n, rng, 8, 2)[band])[:, None]
        for sx in np.linspace(0.07, 0.93, 7):
            out = shade(out, 1 + 1.2 * _cov(sd_circle(x, y, sx, cy, 0.016), n))
    out = _paint(out, (70, 66, 62), _cov(np.abs(sd_circle(x, y, 0.78, 0.62, 0.06)) - 0.012, n))
    return _grime(n, rng, out, 0.35)


def trapdoor(n, rng):
    """Square planks in an iron frame with a ring (seen from above)."""
    x, y = _xy(n)
    k = 4
    grain = fbm(n, rng, 3, 5, stretch=(1, 10))
    out = shade(_fill(n, D["trapdoor"]), 0.78 + 0.3 * grain + 0.1 * _rand(np.floor(y * k)))
    out[(y * k) % 1.0 < 0.05] *= 0.5
    frame = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.07
    out[frame] = rgb((50, 48, 46))[0, 0]
    out = _paint(out, (80, 76, 70), _cov(np.abs(sd_circle(x, y, 0.5, 0.75, 0.07)) - 0.014, n))
    return out + speckle(n, rng, 8)[:, :, None]


# --------------------------------------------------------------------------- clutter (decals)

def bones_decal(n, rng):
    """Scattered bones and a skull (cut-out, lay it on a floor)."""
    x, y = _xy(n)
    cov = np.zeros((n, n))
    for _ in range(7):
        cx, cy = rng.uniform(0.15, 0.85, 2)
        a = rng.uniform(0, math.pi)
        L = rng.uniform(0.1, 0.2)
        dx, dy = math.cos(a) * L, math.sin(a) * L
        d = sd_segment(x, y, cx - dx, cy - dy, cx + dx, cy + dy) - 0.02
        for s in (-1, 1):  # knobbly ends
            for side in (-1, 1):
                d = np.minimum(d, sd_circle(x, y, cx + s * dx - side * dy * 0.15, cy + s * dy + side * dx * 0.15, 0.025))
        cov = np.maximum(cov, _cov(d, n))
    sx, sy = rng.uniform(0.3, 0.7, 2)
    skull = np.minimum(sd_circle(x, y, sx, sy, 0.1), sd_box(x, y, sx, sy + 0.08, 0.055, 0.035, 0.01))
    cov = np.maximum(cov, _cov(skull, n))
    out = shade(_fill(n, D["bones_decal"]), 0.8 + 0.25 * fbm(n, rng, 8, 3))
    for ex in (-0.04, 0.04):
        out = _paint(out, (30, 26, 22), _cov(sd_circle(x, y, sx + ex, sy + 0.01, 0.025), n))
    return _rgba(out, cov > 0.5)


def blood_decal(n, rng):
    """Dried blood: a pool and drops (cut-out)."""
    x, y = _xy(n)
    blob = fbm(n, rng, 3, 4) - np.hypot(x - 0.5, y - 0.5) * 1.6  # a pool well inside the tile
    drops = np.zeros((n, n), bool)
    for _ in range(9):
        cx, cy = rng.uniform(0.1, 0.9, 2)
        drops |= sd_circle(x, y, cx, cy, rng.uniform(0.01, 0.03)) < 0
    mask = (blob > 0.05) | drops
    out = palette(fbm(n, rng, 6, 3), [(0.0, (60, 8, 8)), (1.0, (130, 26, 22))])
    return _rgba(out, mask)


# --------------------------------------------------------------------------- cloth and the rest

def _banner(n, rng, colour, emblem):
    """A hanging banner: cloth with a gold border and an emblem (sword, tower or star)."""
    x, y = _xy(n)
    out = shade(_fill(n, colour), 0.8 + 0.25 * fbm(n, rng, 3, 4, stretch=(1, 6)))
    out = shade(out, 0.85 + 0.15 * np.cos(x * math.pi * 6) ** 2)  # folds
    gold = (220, 180, 70)
    border = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    out = _paint(out, gold, _cov(np.abs(border - 0.07) - 0.015, n))
    if emblem == "sword":
        d = np.minimum(sd_box(x, y, 0.5, 0.52, 0.035, 0.26), sd_box(x, y, 0.5, 0.3, 0.14, 0.025))
        d = np.minimum(d, sd_circle(x, y, 0.5, 0.2, 0.04))
    elif emblem == "tower":
        d = np.minimum(sd_box(x, y, 0.5, 0.58, 0.13, 0.2), sd_box(x, y, 0.5, 0.36, 0.17, 0.04))
        for cx in (0.37, 0.5, 0.63):
            d = np.minimum(d, sd_box(x, y, cx, 0.29, 0.035, 0.04))
        d = np.maximum(d, -sd_box(x, y, 0.5, 0.7, 0.04, 0.08, 0.04))
    else:  # star
        pts = [(0.5 + (0.22 if k % 2 == 0 else 0.09) * math.sin(k * math.pi / 5),
                0.5 - (0.22 if k % 2 == 0 else 0.09) * math.cos(k * math.pi / 5)) for k in range(10)]
        d = _sd_poly(x, y, pts)
    return _paint(out, gold, _cov(d, n)) + speckle(n, rng, 6)[:, :, None]


def banner_red(n, rng):
    return _banner(n, rng, D["banner_red"], "sword")


def banner_blue(n, rng):
    return _banner(n, rng, D["banner_blue"], "tower")


def banner_green(n, rng):
    return _banner(n, rng, D["banner_green"], "star")


def tapestry(n, rng):
    """A woven hanging: patterned borders around a tree under a moon."""
    x, y = _xy(n)
    weave = 0.9 + 0.1 * (((x * n // 2) + (y * n // 2)) % 2)
    out = shade(_fill(n, D["tapestry"]), weave * (0.85 + 0.2 * fbm(n, rng, 4, 3)))
    border = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    band = border < 0.12
    check = ((np.floor(x * 16) + np.floor(y * 16)) % 2 == 0)
    out[band & check] = rgb((200, 160, 80))[0, 0]
    out[band & ~check] = rgb((50, 40, 60))[0, 0]
    trunk = sd_box(x, y, 0.5, 0.68, 0.04, 0.18)
    crown = sd_circle(x, y, 0.5, 0.42, 0.2)
    out = _paint(out, (70, 50, 30), _cov(trunk, n))
    out = _paint(out, (60, 110, 60), _cov(crown, n))
    for _ in range(6):
        fx, fy = rng.uniform(0.38, 0.62), rng.uniform(0.3, 0.52)
        out = _paint(out, (200, 60, 50), _cov(sd_circle(x, y, fx, fy, 0.025), n))
    out = _paint(out, (230, 220, 170), _cov(sd_circle(x, y, 0.78, 0.22, 0.06), n))
    return out + speckle(n, rng, 6)[:, :, None]


def candle_wax(n, rng):
    """Ivory wax with drips running down it."""
    x, y = _xy(n)
    out = shade(_fill(n, D["candle_wax"]), 0.88 + 0.1 * fbm(n, rng, 4, 3))
    drip = fbm(n, rng, 1, 3, stretch=(1, 10))
    run = y < 0.25 + 0.6 * drip
    out = np.where(run[..., None], shade(out, 1.06), shade(out, 0.94))
    return out + speckle(n, rng, 4)[:, :, None]


def slime(n, rng):
    """Glossy green ooze with bright highlights."""
    t = fbm(n, rng, 3, 5)
    out = palette(t, [(0.0, (40, 90, 20)), (0.6, (110, 190, 60)), (1.0, (200, 250, 120))])
    hi = np.clip((fbm(n, rng, 8, 2) - 0.7) * 6, 0, 1)
    return mix(out, rgb((240, 255, 220)), hi * 0.6)


def glowshroom(n, rng):
    """A glowing cap: cyan with pale spots and dark gills at the rim (drawn unlit)."""
    x, y = _xy(n)
    out = palette(fbm(n, rng, 3, 4), [(0.0, (30, 140, 170)), (1.0, (120, 250, 255))])
    f1, _, ids = worley(n, 6, rng)
    spot = (f1 < 0.2) & (_rand(ids.astype(float)) > 0.4)
    out[spot] = rgb((220, 255, 250))[0, 0]
    out[y > 0.85] *= 0.45
    return out


def gold_pile(n, rng):
    """A heap of coins, each a bright disc with a rim."""
    x, y = _xy(n)
    out = shade(_fill(n, (120, 90, 30)), 0.6 + 0.3 * fbm(n, rng, 6, 3))
    for _ in range(int(60 * (n / 64) ** 0.5) + 30):
        cx, cy = rng.random(2)
        r = rng.uniform(0.035, 0.06)
        squash = rng.uniform(0.5, 1.0)
        for wx in (-1, 0, 1):
            for wy in (-1, 0, 1):
                d = np.hypot((x - cx - wx), (y - cy - wy) / squash) - r
                c = _cov(d, n)
                if c.any():
                    tone = rng.uniform(0.8, 1.2)
                    face = rgb((236, 190, 70))[0, 0] * tone
                    out = mix(out, np.broadcast_to(face, (n, n, 3)), c)
                    out = shade(out, 1.0 - 0.25 * _cov(np.abs(d + 0.008) - 0.003, n))
    return out + speckle(n, rng, 10)[:, :, None]


PAINTERS = {name: fn for name, fn in globals().items()
            if callable(fn) and not name.startswith("_") and name in atlas.DUNGEON_COLOURS}
