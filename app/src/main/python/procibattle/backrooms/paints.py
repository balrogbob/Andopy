"""The pictures of levels 1 to 5 and of the poolrooms, for surfaces.py, which see."""
import math

import numpy as np

from .surfaces import MAKERS, _ones, cracks, fall, line, mix, over, rgb, step, tiles, write


# -- level 1 ----------------------------------------------------------------------------------------------------------
def _poured(m, name):
    big, mid, fine = m.noise(1, 5), m.noise(5, 30), m.noise(40, 220, 0.3)
    pits = np.clip(m.noise(20, 90, 0.4) - 0.8, 0, 1)
    k = 0.86 + 0.10 * big + 0.07 * mid + 0.05 * fine - 0.35 * pits
    if name == "slab":                                   # a floor that lorries have been over
        crack = cracks(m, 5, 0.0007, 0.025)
        t = tiles(m, 2, 2, 0.0028, 1.0)[0]
        oil = np.clip(m.noise(2, 8) - 0.75, 0, 1)
        c = rgb((0.47, 0.47, 0.45), k * (1 - 0.35 * oil) * (1 - 0.55 * crack) * (0.55 + 0.45 * t))
        return c, 0.5 + 0.05 * mid + 0.06 * fine - 0.2 * crack - 0.2 * (1 - t), 0.7 - 0.25 * oil, 0.0, 0.8
    if name == "soffit":                                 # the boards it was poured on have left their marks
        t, r, *_ = tiles(m, 1, 12, 0.004, 1.5)
        k = k * m.rng.uniform(0.90, 1.05, 12)[r % 12] * (0.8 + 0.2 * t)
        return rgb((0.40, 0.40, 0.385), k), 0.5 + 0.05 * fine + 0.12 * t, 0.92, 0.0, 0.9
    t = tiles(m, 2, 2, 0.003, 1.5)[0]
    run = fall(m, 40, 0.8, 0.008)
    chips = np.clip(m.noise(6, 40, 0.7) - 0.95, 0, 1)
    c = rgb((0.60, 0.60, 0.57), k * (0.72 + 0.28 * t))
    c = mix(c, (0.24, 0.22, 0.18), run * 0.50)
    c = mix(c, (0.36, 0.23, 0.13), np.clip(run * chips * 5, 0, 1) * 0.8)
    return c, 0.5 + 0.05 * fine - 0.22 * np.clip(chips * 4, 0, 1) - 0.1 * (1 - t), 0.85 - 0.25 * run, 0.0, 0.8


def _conduit(m):
    s = m.noise(3, 30)
    return rgb((0.50, 0.51, 0.50), 0.9 + 0.12 * s + 0.05
               * m.noise(30, 120, 0.2)), 0.5 + 0.05 * s, 0.45 + 0.15 * s, 0.8, 0.4


def _bay_line(m):
    a = np.clip(0.75 + 0.9 * m.noise(3, 60, 0.5), 0, 1) * step(0, 0.04, m.x) * step(1, 0.96, m.x)
    return rgb((0.80, 0.78, 0.66), _ones(m)), _ones(m) * 0.5, 0.8, 0.0, 0.0, a * 0.62


# -- level 2 ----------------------------------------------------------------------------------------------------------
def _plaster(m):
    """Damp, patched and blown."""
    big, mid, fine = m.noise(1, 5), m.noise(5, 28), m.noise(40, 220, 0.3)
    run, gone = fall(m, 60, 0.9, 0.007), np.clip(m.noise(4, 60, 0.9) - 1.0, 0, 1)
    c = rgb((0.70, 0.65, 0.52), 0.95 + 0.11 * big + 0.05 * mid + 0.05 * fine)
    c = mix(c, (0.34, 0.26, 0.14), run * 0.42 + np.clip(big - 0.45, 0, 1) * 0.7)
    c = mix(c, (0.40, 0.34, 0.25), np.clip(gone * 9, 0, 1))
    return c, 0.55 + 0.05 * mid + 0.05 * fine - 0.14 * np.clip(gone * 6, 0, 1), 0.85 - 0.2 * run, 0.0, 1.0


def _green_band(m):
    """Gloss paint over blocks."""
    t = tiles(m, 6, 4, 0.006, 2.0, 0.5)[0]
    gone = np.clip(np.clip(m.noise(5, 50, 0.6) - 0.90, 0, 1) * 8, 0, 1)
    c = rgb((0.105, 0.235, 0.155), 0.95 + 0.14 * m.noise(1, 9) + 0.05 * m.noise(20, 90, 0.3))
    c = mix(c * (0.65 + 0.35 * t[..., None]), (0.46, 0.42, 0.30), gone * 0.8)
    c = mix(c, (0.10, 0.09, 0.05), fall(m, 20, 0.8) * 0.4)
    return c, 0.4 + 0.25 * t - 0.2 * gone + 0.04 * m.noise(10, 60), 0.42 + 0.4 * gone, 0.0, 0.8


def _cement(m):
    big, fine, crack = m.noise(1, 6), m.noise(40, 220, 0.3), cracks(m, 4, 0.0011, 0.022)
    c = rgb((0.55, 0.50, 0.40), 0.92 + 0.10 * big + 0.06 * fine + 0.05 * m.noise(6, 30))
    return c * (1 - 0.7 * crack[..., None]), 0.5 + 0.06 * fine - 0.3 * crack, 0.86 - 0.15 * big, 0.0, 0.8


def _soot(m):
    return rgb((0.155, 0.125, 0.085), 0.9 + 0.25 * m.noise(1, 9) + 0.12 * m.noise(9, 70, 0.6)), \
        0.5 + 0.15 * m.noise(2, 14) + 0.05 * m.noise(30, 120, 0.3), 0.8 - 0.15 * m.noise(1, 7), 0.0, 1.2


def _lagging(m):
    """Foil wound round a pipe, dented and dull."""
    wrap = (m.y * 2 + m.x * 3) % 1.0
    seam = step(0.03, 0.0, np.minimum(wrap, 1 - wrap))
    dent, dirt = m.noise(2, 12), np.clip(m.noise(2, 16, 1.0, (1, 2)), 0, 1)
    c = rgb((0.70, 0.66, 0.56), 0.94 + 0.10 * dent - 0.35 * dirt - 0.16 * seam + 0.04 * m.noise(40, 160, 0.2))
    return c, 0.5 + 0.14 * dent - 0.10 * seam, 0.40 + 0.32 * dirt + 0.06 * dent, 0.85 - 0.35 * dirt, 1.1


def _rust(m):
    a, b = m.noise(3, 40, 0.7), m.noise(20, 160, 0.3)
    c = mix(rgb((0.33, 0.185, 0.125), 0.95 + 0.25 * b), (0.46, 0.28, 0.165), np.clip(a, 0, 1))
    c = mix(c, (0.20, 0.10, 0.075), np.clip(-a, 0, 1))
    return c, 0.5 + 0.10 * a + 0.12 * b, 0.75 + 0.12 * a, 0.35, 1.0


# -- level 3 ----------------------------------------------------------------------------------------------------------
def _brick(m):
    """Glazed, long and short by turns, no two the same."""
    rows, joint = 16, 0.0045
    r = np.floor(m.y * rows).astype(int)
    ends, ids = np.zeros((m.n, m.n)), np.zeros((m.n, m.n), int)
    for k in range(rows):
        cuts, at = [], m.rng.uniform(0, 0.08)
        while at < 1.0 - 0.03:
            cuts.append(at)
            at += 0.0625 if m.rng.random() < 0.35 else 0.125
        cuts, here = np.array(cuts), r == k
        x = m.x[here]
        j = np.searchsorted(cuts, x, "right") - 1
        lo = np.where(j < 0, cuts[-1] - 1, cuts[j])
        hi = np.where(j + 1 >= len(cuts), cuts[0] + 1, cuts[(j + 1) % len(cuts)])
        ends[here], ids[here] = np.minimum(x - lo, hi - x), k * 40 + j % len(cuts)
    far = np.minimum(ends, np.minimum(m.y * rows % 1, 1 - m.y * rows % 1) / rows)
    t = step(joint * 0.5, joint * 0.5 + 1.6 / m.n, far)
    light, hue = m.rng.normal(0, 1, 700)[ids], m.rng.random(700)[ids]
    speck = np.clip(m.noise(30, 200, 0.4) - 0.85, 0, 1)
    c = mix(rgb((0.53, 0.315, 0.185), _ones(m)), (0.64, 0.44, 0.26), hue * 0.55)
    c = c * (1 + 0.085 * light + 0.05 * m.noise(4, 40))[..., None]
    c = mix(c, (0.32, 0.13, 0.05), speck * 1.2 + np.clip(m.noise(8, 40) - 0.9, 0, 1))
    c = mix(rgb((0.33, 0.25, 0.15), 0.9 + 0.2 * m.noise(20, 90, 0.2)), c, t)
    return c, 0.25 + 0.45 * step(0.0, 0.014, far) + 0.03 * m.noise(6,
                                                                   40), 0.22 + 0.65 * (1 - t) + 0.05 * light, 0.0, 1.5


def _band(m):
    k = 0.95 + 0.08 * m.noise(1, 6) + 0.07 * m.noise(8, 50) + 0.05 * m.noise(40, 200, 0.3)
    c = mix(rgb((0.56, 0.54, 0.49), k), (0.30, 0.27, 0.22), np.clip(m.noise(2, 10) - 0.6, 0, 1))
    return c, 0.5 + 0.12 * m.noise(10, 90, 0.5), 0.9, 0.0, 0.2


def _floor_tile(m):
    t, r, c_, far = tiles(m, 4, 6, 0.004, 1.5, 0.5)
    shade, worn = m.rng.uniform(0.88, 1.06, (6, 8))[r % 6, c_], m.noise(2, 14)
    c = rgb((0.42, 0.41, 0.375), shade * (0.96 + 0.07 * worn + 0.05 * m.noise(30, 160, 0.2)))
    c = mix(rgb((0.19, 0.18, 0.16), _ones(m)), c, t)
    return c, 0.35 + 0.3 * step(0, 0.006, far) + 0.03 * worn, 0.42 + 0.22 * worn + 0.3 * (1 - t), 0.0, 1.0


def _black_skirting(m):
    return rgb((0.060, 0.057, 0.055), 0.95 + 0.2 * m.noise(2, 30)), 0.5 + 0.03 * m.noise(8, 60), \
        0.4 + 0.15 * m.noise(2, 20), 0.0, 0.4


def _enamel(m):
    s = m.scratches(40, 0.12)
    return mix(rgb((0.115, 0.115, 0.12), 0.95 + 0.12 * m.noise(1, 14)), (0.42, 0.40, 0.38), s * 0.5), \
        0.5 + 0.03 * m.noise(10, 70) - 0.1 * s, 0.45 - 0.12 * s, 0.25, 0.5


def _cabinet(m):
    """A switch cabinet's door."""
    c = rgb((0.33, 0.36, 0.33), 0.96 + 0.05 * m.noise(2, 30) - 0.10 * np.clip(m.noise(1, 9), 0, 1))
    c = mix(c, (0.92, 0.74, 0.12), ((np.abs(m.x - 0.5) < 0.13) & (np.abs(m.y - 0.79) < 0.11)).astype(float))
    c = mix(c, (0.06, 0.06, 0.06), line(m, [(0.53, 0.87), (0.47, 0.785), (0.53, 0.785), (0.47, 0.71)], 0.009))
    write(m, c, "POWER", (0.5, 0.60), 0.09, (0.90, 0.90, 0.86), "square", 0.7)
    for k in range(5):
        c = mix(c, (0.07, 0.07, 0.07), line(m, [(0.25, 0.10 + 0.035 * k), (0.75, 0.10 + 0.035 * k)], 0.006))
    return c, _ones(m) * 0.5, 0.45, 0.3, 0.3


# -- level 4 ----------------------------------------------------------------------------------------------------------
def _office_paint(m, base):
    """Gone over many times, scuffed since."""
    scuff = m.scratches(26, 0.10) * 0.4
    c = rgb(base, 0.96 + 0.035 * m.noise(1, 7) + 0.02 * m.noise(20, 140, 0.3))
    c = mix(c, (0.40, 0.36, 0.28), np.clip(m.noise(2, 12) - 0.95, 0, 1) * 0.5)
    return mix(c, (0.28, 0.28, 0.28), scuff * 0.4), 0.5 + 0.06 * m.noise(30, 200, 0.4) - 0.1 * scuff, 0.75, 0.0, 0.2


def _office_carpet(m):
    """Squares of it, laid this way and that."""
    t, r, c_, _ = tiles(m, 4, 4, 0.0022, 1.5)
    turn = (r + c_) % 2
    cord = np.where(turn == 0, np.sin(m.x * 2 * np.pi * 88), np.sin(m.y * 2 * np.pi * 88))
    fluff, worn = m.noise(50, 250, 0.1), m.noise(1, 9)
    k = (0.86 + 0.13 * fluff + 0.10 * cord + 0.10 * worn) * (0.97 + 0.05 * turn) * (0.82 + 0.18 * t)
    c = mix(rgb((0.345, 0.395, 0.465), k), (0.46, 0.47, 0.48), np.clip(worn - 0.5, 0, 1) * 0.35)
    return c, 0.45 + 0.20 * cord + 0.14 * fluff - 0.2 * (1 - t), 0.97, 0.0, 1.2


def _vent(m):
    edge = np.maximum(np.abs(m.x - 0.5), np.abs(m.y - 0.5))
    ring = (edge * 14) % 1.0
    c = rgb((0.50, 0.50, 0.50), 0.25 + 0.75 * step(0.25, 0.55, ring))
    c = mix(c, (0.5, 0.5, 0.5), (edge > 0.44).astype(float))
    return mix(c, (0.03, 0.03, 0.03), (edge < 0.05).astype(float)), 0.3 + 0.5 * ring, 0.5, 0.4, 1.0


def _drawers(m):
    """Four, a handle and a card on each."""
    v = (m.y * 4) % 1.0
    edge = np.minimum(np.minimum(m.x, 1 - m.x) - 0.03, np.minimum(v, 1 - v) / 4 - 0.008)
    c = rgb((0.225, 0.205, 0.185), 0.95 + 0.06 * m.noise(2, 30))
    c = c * (0.35 + 0.65 * step(0, 0.008, edge))[..., None]
    handle = (np.abs(m.x - 0.5) < 0.12) & (np.abs(v - 0.42) < 0.05)
    c = mix(c, (0.55, 0.54, 0.52), handle.astype(float))
    c = mix(c, (0.78, 0.74, 0.62), ((np.abs(m.x - 0.5) < 0.10) & (np.abs(v - 0.70) < 0.09)).astype(float))
    return c, 0.4 + 0.3 * step(0, 0.01, edge) + 0.2 * handle, 0.42, 0.3, 1.2


def _blind(m):
    s = (m.x * 6) % 1.0
    c = rgb((0.50, 0.40, 0.27), (0.70 + 0.35 * s) * (0.96 + 0.06 * m.noise(2, 40, 1.0, (1, 0.1))))
    return c * (0.45 + 0.55 * step(0.0, 0.10, s))[..., None], 0.3 + 0.5 * s, 0.6, 0.0, 1.0


def _radiator(m):
    s = np.abs((m.x * 6) % 1.0 - 0.5) * 2
    return rgb((0.74, 0.74, 0.71), 0.62 + 0.38 * step(0.95, 0.55, s)), 0.5 - 0.4 * step(0.5, 1.0, s), 0.45, 0.0, 1.6


def _grain(m, base, dark=0.14):
    return rgb(base, 0.95 + dark * m.noise(3, 60, 0.6, (1, 0.06)))


def _wood_door(m):
    glass = (np.abs(m.x - 0.72) < 0.09) & (np.abs(m.y - 0.72) < 0.17)
    return mix(_grain(m, (0.36, 0.21, 0.125)), (0.09, 0.10, 0.11), glass.astype(float)), 0.5 - 0.2 * glass, \
        0.5 - 0.3 * glass, 0.0, 0.6


# -- level 5 ----------------------------------------------------------------------------------------------------------
def _petals(m, middle, r, count, turn=0.0, deep=0.35):
    """How far inside a flower's edge each place is, in shares of the picture."""
    dx, dy = (m.x - middle[0] + 0.5) % 1 - 0.5, (m.y - middle[1] + 0.5) % 1 - 0.5
    a = np.arctan2(dy, dx)
    return r * (1 - deep + deep * np.abs(np.cos((a - turn) * count / 2))) - np.hypot(dx, dy)


def _curl(m, at, way, long, turns, wide):
    """A tendril that rolls up at its end, with leaves along it."""
    n = 26
    t = np.linspace(0, 1, n)
    a = way + turns * t ** 2 * 2 * math.pi
    p = np.cumsum(np.stack([np.cos(a), np.sin(a)], 1) * (long / n) * (1.25 - 0.75 * t[:, None]), 0) + (0.5, 0.5)
    ink = line(m, [tuple(q) for q in p], np.linspace(wide, wide * 0.45, n))
    for k, side in ((5, 1), (9, -1), (13, 1)):
        b = a[k] + side * 0.9
        tip = p[k] + np.array((math.cos(b), math.sin(b))) * long * 0.17
        ink = np.maximum(ink, line(m, [tuple(p[k]), tuple((p[k] + tip) / 2), tuple(tip)], (0.002, 0.012, 0.002)))
    return np.roll(ink, (round((at[1] - 0.5) * m.n), round((at[0] - 0.5) * m.n)), (0, 1))


def _hotel_carpet(m):
    """Pale flowers and tendrils over red, each second row shifted by half."""
    ink = np.zeros((m.n, m.n))
    for way, turns, long in ((0.4, 0.62, 0.40), (2.3, -0.58, 0.36), (3.7, 0.66, 0.38), (5.4, -0.60, 0.34)):
        ink = np.maximum(ink, _curl(m, (0.27, 0.27), way, long, turns, 0.0075))
    ink = over(ink, (0, 0), (0.5, 0.5))
    more = np.zeros((m.n, m.n))                          # and smaller ones between them, the other way about
    for way, turns, long in ((1.2, -0.55, 0.27), (2.9, 0.60, 0.25), (4.4, -0.62, 0.27), (6.0, 0.55, 0.25)):
        more = np.maximum(more, _curl(m, (0.77, 0.27), way, long, turns, 0.0055))
    ink = np.maximum(ink, over(more, (0, 0), (0.5, 0.5)))
    pile, worn = m.noise(60, 256, 0.1), m.noise(1, 7)
    c = rgb((0.44, 0.045, 0.055), 0.92 + 0.16 * pile + 0.10 * worn)
    c = mix(c, (0.68, 0.55, 0.38), ink * 0.85)
    for off in (0.0, 0.5):
        at = (0.27 + off, 0.27 + off)
        for r, count, turn, hue in ((0.105, 7, 0.2, (0.70, 0.58, 0.42)), (0.080, 7, 0.65, (0.50, 0.10, 0.09)),
                                    (0.056, 6, 0.0, (0.76, 0.64, 0.46)), (0.020, 1, 0.0, (0.34, 0.03, 0.05))):
            c = mix(c, hue, step(0, 1.6 / m.n, _petals(m, at, r, count, turn)))
        at = (0.77 + off, 0.27 + off)
        for r, count, hue in ((0.050, 5, (0.66, 0.52, 0.34)), (0.022, 5, (0.40, 0.05, 0.05))):
            c = mix(c, hue, step(0, 1.6 / m.n, _petals(m, at, r, count, 0.4)))
    return c * (0.96 + 0.10 * pile[..., None]), 0.5 + 0.2 * pile, 0.96, 0.0, 1.1


def _cream(m):
    k = 0.95 + 0.05 * m.noise(1, 6) + 0.03 * m.noise(20, 120, 0.3)
    c = mix(rgb((0.80, 0.755, 0.60), k), (0.50, 0.42, 0.28),
            fall(m, 14, 0.5) * 0.25 + np.clip(m.noise(2, 14) - 0.9, 0, 1))
    return c, 0.5 + 0.04 * m.noise(10, 90), 0.6, 0.0, 0.6


def _red_silk(m):
    """Damask: the pattern's only in how it shines."""
    p = np.maximum(_petals(m, (0.25, 0.25), 0.19, 4, 0.0, 0.5), _petals(m, (0.75, 0.75), 0.19, 4, 0.0, 0.5))
    p = np.maximum(p, np.maximum(_petals(m, (0.75, 0.25), 0.09, 6), _petals(m, (0.25, 0.75), 0.09, 6)))
    ink = step(0, 0.008, p) - step(0.045, 0.055, p) * 0.7
    c = rgb((0.40, 0.022, 0.030), 0.92 + 0.22 * ink + 0.06 * m.noise(40, 200, 0.2, (1, 0.2)))
    return c, 0.5 + 0.06 * ink, 0.62 - 0.20 * ink, 0.0, 0.5


def _moulding(m):
    """A rail seen from the front: rolls and hollows."""
    y = m.y
    h = 0.5 + 0.35 * np.sin(np.clip((y - 0.62) / 0.3, 0, 1) * np.pi) + 0.18 * np.sin(np.clip((y - 0.1) / 0.3, 0, 1)
                                                                                     * np.pi)
    c = rgb((0.80, 0.755, 0.60), 0.72 + 0.34 * h + 0.03 * m.noise(4, 40) - 0.25 * step(0.05, 0.0, np.abs(y - 0.5)))
    return c, h, 0.5, 0.0, 2.2


def _dark_wood(m):
    return _grain(m, (0.17, 0.10, 0.065), 0.30), 0.5 + 0.05 * m.noise(3, 60, 0.6, (1, 0.06)), 0.38, 0.0, 0.5


def _gilt(m):
    c = rgb((0.86, 0.60, 0.24), 0.9 + 0.12 * m.noise(4, 40))
    return c, 0.5 + 0.15 * m.noise(6, 30), 0.35 + 0.1 * m.noise(3, 20), 0.9, 0.8


def _marble(m):
    warp = 0.22 * m.noise(2, 14)
    vein = np.zeros((m.n, m.n))
    for a, b, k in ((2, 1, 0.0), (1, -2, 0.37), (3, 2, 0.71)):
        d = np.abs(((m.x * a + m.y * b + k + warp) % 1.0) - 0.5)
        vein = np.maximum(vein, step(0.020, 0.0, d) * np.clip(0.55 + 0.6 * m.noise(3, 18), 0, 1))
    c = rgb((0.42, 0.075, 0.060), 0.9 + 0.22 * m.noise(2, 24) + 0.05 * m.noise(40, 160, 0.3))
    return mix(c, (0.86, 0.72, 0.62), vein * 0.75), _ones(m) * 0.5, 0.15, 0.0, 0.0


def _rug(m):
    """Lozenges in a border, laid once over the floor of a lobby."""
    x, y = np.abs(m.x - 0.5), np.abs(m.y - 0.5)
    edge = np.maximum(x, y)
    u, v = (m.x * 6) % 1 - 0.5, (m.y * 6) % 1 - 0.5
    d = np.abs(u) + np.abs(v)
    odd = (np.floor(m.x * 6) + np.floor(m.y * 6)) % 2
    c = np.where((d < 0.5)[..., None], np.where(odd[..., None] > 0, (0.42, 0.30, 0.13), (0.30, 0.31, 0.20)),
                 (0.62, 0.50, 0.31))
    for lo, hi, hue in ((0.38, 0.42, (0.36, 0.06, 0.05)), (0.24, 0.30, (0.62, 0.50, 0.31)),
                        (0.0, 0.12, (0.48, 0.09, 0.07))):
        c = mix(c, hue, ((d >= lo) & (d < hi)).astype(float))
    for lo, hi, hue in ((0.40, 0.50, (0.62, 0.52, 0.34)), (0.415, 0.435, (0.36, 0.06, 0.05)),
                        (0.455, 0.5, (0.46, 0.05, 0.05))):
        c = mix(c, hue, ((edge >= lo) & (edge < hi)).astype(float))
    pile = m.noise(60, 256, 0.1)
    return c * (0.92 + 0.14 * pile + 0.08 * m.noise(1, 8))[..., None], 0.5 + 0.2 * pile, 0.95, 0.0, 0.8


def _painted(m):
    """A beam's side: a row of long shields on red, between gold lines."""
    u, v = (m.x * 2) % 1.0 - 0.5, m.y - 0.5
    c = rgb((0.36, 0.055, 0.045), 0.9 + 0.15 * m.noise(3, 40))
    r = np.maximum(np.abs(u) * 1.0 + np.clip(np.abs(v) - 0.12, 0, 1) * 1.2, np.abs(v) * 1.35)
    c = mix(c, (0.70, 0.50, 0.20), step(0.36, 0.35, r))
    c = mix(c, (0.80, 0.68, 0.42), step(0.325, 0.315, r))
    vine = np.abs(v - 0.13 * np.sin(u * 2 * np.pi * 3)) < 0.030
    c = mix(c, (0.40, 0.12, 0.07), vine * step(0.31, 0.29, r))
    c = mix(c, (0.72, 0.50, 0.20), (np.abs(np.abs(v) - 0.42) < 0.035).astype(float))
    return c, _ones(m) * 0.5, 0.5, 0.0, 0.3


def _leaf(m):
    """A palm's leaf: a rib and long fingers; what's between them isn't there."""
    y, x = m.y, np.abs(m.x - 0.5)
    solid = step(0.012, 0.006, x) * (y < 0.96)
    for k in range(13):
        at = 0.10 + 0.062 * k
        long = 0.46 * math.sin(math.pi * min(0.98, 0.18 + 0.74 * k / 12)) + 0.03
        t = x / long
        mid = at + t * 0.16 - t * t * 0.06
        wide = 0.026 * np.sin(np.pi * np.clip(0.12 + t * 0.88, 0, 1)) ** 0.7
        solid = np.maximum(solid, step(1.0, 0.98, t) * step(0.002, -0.002, np.abs(y - mid) - wide))
    c = rgb((0.11, 0.26, 0.075), 0.85 + 0.35 * y + 0.12 * m.noise(6, 60))
    return mix(c, (0.35, 0.42, 0.15), step(0.014, 0.004, x) * 0.6), _ones(m) * 0.5, 0.5, 0.0, 0.0, solid


def _hotel_door(m):
    """Dark, four panels."""
    c, h = _grain(m, (0.14, 0.085, 0.06), 0.28), _ones(m) * 0.7
    for x0, x1, y0, y1 in ((0.13, 0.46, 0.08, 0.42), (0.54, 0.87, 0.08, 0.42), (0.13, 0.46, 0.50, 0.93),
                           (0.54, 0.87, 0.50, 0.93)):
        d = np.minimum(np.minimum(m.x - x0, x1 - m.x), np.minimum(m.y - y0, y1 - m.y) * 1.8)
        h = h - 0.45 * step(0.0, 0.014, d) + 0.35 * step(0.03, 0.065, d)
        c = c * (1 - 0.45 * step(0.0, 0.006, d) * step(0.020, 0.012, d))[..., None]
    return c, h, 0.35, 0.0, 1.3


def _painting(m):
    """Hills under an evening sky, in a gilt frame."""
    x, y = m.x, m.y
    c = mix(rgb((0.62, 0.42, 0.26), 0.9 + 0.12 * m.noise(2, 14)), (0.24, 0.26, 0.32), step(0.45, 0.95, y))
    for k, hue in enumerate(((0.26, 0.24, 0.24), (0.17, 0.17, 0.13), (0.09, 0.10, 0.06))):
        top = 0.50 - 0.12 * k + 0.07 * np.sin(x * (5 + 3 * k) + k * 2.1) + 0.02 * np.sin(x * 23 + k)
        c = mix(c, hue, step(0.006, -0.006, y - top))
    c = mix(c, (0.80, 0.62, 0.36), step(0.045, 0.035, np.hypot(x - 0.66, y - 0.60)) * 0.8)
    edge = np.maximum(np.abs(x - 0.5), np.abs(y - 0.5))
    k = 0.6 + 0.4 * np.sin((edge - 0.41) * 70)
    return np.where((edge > 0.41)[..., None], rgb((0.58, 0.41, 0.17), k), c * 0.85), 0.5 + 0.3 * k * (edge > 0.41), \
        0.45, 0.0, 1.0


# -- the poolrooms ----------------------------------------------------------------------------------------------------
def _pool(m, base, n=8, uneven=0.03):
    t, r, c_, far = tiles(m, n, n, 0.006, 1.5)
    r = r % n
    shade, tilt = m.rng.uniform(1 - uneven * 1.6, 1 + uneven * 0.7, (n, n))[r, c_], m.rng.normal(0, 1, (2, n, n))
    c = mix(rgb((0.30, 0.35, 0.33), _ones(m)), rgb(base, shade * (1 + 0.015 * m.noise(2, 20))), t)
    lean = (tilt[0][r, c_] * (m.x * n % 1 - 0.5) + tilt[1][r, c_] * (m.y * n % 1 - 0.5)) * 0.03
    return c, 0.35 + 0.3 * step(0, 0.010, far) + lean, 0.13 + 0.7 * (1 - t), 0.0, 0.9


def _beach_ball(m):
    hues = ((0.92, 0.90, 0.84), (0.84, 0.30, 0.24), (0.92, 0.90, 0.84), (0.95, 0.72, 0.20), (0.92, 0.90, 0.84),
            (0.16, 0.34, 0.62))
    return np.asarray(hues)[np.floor(m.x * 6).astype(int) % 6], _ones(m) * 0.5, 0.3, 0.0, 0.0


# -- the playrooms ----------------------------------------------------------------------------------------------------
def _playwall(m):
    """Gloss paint, a hundred birthdays old: white, to be tinted."""
    big, mid, run = m.noise(1, 5), m.noise(5, 30), fall(m, 44, 0.85, 0.008)
    rub = np.clip(m.scratches(50, 0.10), 0, 1)
    c = rgb((0.93, 0.93, 0.91), 0.93 + 0.07 * big + 0.03 * mid)
    c = mix(c, (0.40, 0.40, 0.32), run * 0.30 + np.clip(big - 0.7, 0, 1) * 0.5)
    return mix(c, (0.45, 0.43, 0.40), rub * 0.30), 0.5 + 0.03 * mid - 0.05 * rub, 0.55 + 0.1 * big, 0.0, 0.7


def _slide(m):
    """A slide's plastic, which was bright once: chalky, streaked, and brown where the bolts are."""
    big, mid, run = m.noise(1, 6), m.noise(6, 40, 0.6), fall(m, 50, 0.9, 0.01)
    spots = np.clip(m.noise(8, 60, 0.8) - 1.1, 0, 1)
    c = rgb((0.90, 0.92, 0.88), 0.92 + 0.10 * big + 0.05 * mid)
    c = mix(c, (0.42, 0.36, 0.22), np.clip(run * 0.45 + spots * 2.2, 0, 0.85))
    return c, 0.5 + 0.03 * mid - 0.08 * np.clip(spots * 4, 0, 1), 0.42 + 0.25 * np.clip(run + spots, 0, 1), 0.0, 0.7


def _playmat(m):
    """Padded vinyl, seams and all: white, to be tinted."""
    t, _, _, far = tiles(m, 2, 2, 0.006, 2.0)
    puff = step(0.0, 0.10, far)
    c = rgb((0.90, 0.90, 0.90), (0.72 + 0.28 * t) * (0.93 + 0.05 * m.noise(1, 6) + 0.05 * m.noise(8, 50)))
    dirt = np.clip(m.noise(2, 20) - 0.6, 0, 1)
    return mix(c, (0.35, 0.32, 0.28), dirt * 0.5), 0.2 + 0.5 * puff + 0.03 * m.noise(20,
                                                                                     90), 0.45 + 0.2 * dirt, 0.0, 1.0


MAKERS.update({
    "playwall": _playwall, "slide": _slide, "playmat": _playmat,
    "concrete": lambda m: _poured(m, "concrete"), "slab": lambda m: _poured(m, "slab"),
    "soffit": lambda m: _poured(m, "soffit"), "conduit": _conduit, "bay_line": _bay_line, "plaster": _plaster,
    "green_band": _green_band, "cement": _cement, "soot": _soot, "lagging": _lagging, "rust": _rust, "brick": _brick,
    "band": _band, "floor_tile": _floor_tile, "black_skirting": _black_skirting, "enamel": _enamel, "cabinet": _cabinet,
    "office_white": lambda m: _office_paint(m, (0.76, 0.77, 0.77)),
    "office_blue": lambda m: _office_paint(m, (0.40, 0.575, 0.655)), "office_carpet": _office_carpet, "vent": _vent,
    "drawers": _drawers, "blind": _blind, "radiator": _radiator, "wood_door": _wood_door, "hotel_carpet": _hotel_carpet,
    "cream": _cream, "red_silk": _red_silk, "moulding": _moulding, "dark_wood": _dark_wood, "gilt": _gilt,
    "marble": _marble, "rug": _rug, "painted": _painted, "leaf": _leaf, "hotel_door": _hotel_door,
               "painting": _painting,
    "pool_tile": lambda m: _pool(m, (0.86, 0.86, 0.78)), "pool_floor": lambda m: _pool(m, (0.80, 0.86, 0.80)),
    "pool_edge": lambda m: _pool(m, (0.45, 0.66, 0.60), 12, 0.13), "beach_ball": _beach_ball
})
