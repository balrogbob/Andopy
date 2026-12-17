"""Faction emblems and flags, built heraldry-style from a seed. Needs numpy.

An emblem is a field shape (shield, roundel, hexagon...), a division of the
field (halves, quarters, a chevron, stripes...) and a central charge (star,
sun, bolt, gear, crown...), in up to four colours with a dark outline.

    img, spec = emblems.emblem(seed=4, primary="red")      # RGBA uint8, plus what was chosen
    flag, _ = emblems.flag(seed=4, primary="red")           # 3:2 flag with the same design
"""

import math
import random

import numpy as np

from .atlas import parse_colour

METALS = [(230, 196, 70), (220, 222, 226)]          # gold, silver
DARKS = [(28, 30, 34), (40, 34, 60), (30, 50, 40)]
SECONDARIES = [(236, 236, 230), (24, 26, 30), (200, 40, 36), (40, 80, 170), (40, 120, 60), (230, 190, 40),
               (120, 50, 150), (110, 70, 40)]

SHAPES = ["shield", "roundel", "hexagon", "diamond", "square", "banner"]
DIVISIONS = ["plain", "pale", "fess", "quarterly", "bend", "chevron", "cross", "saltire", "stripes", "bordure"]
CHARGES = ["star", "star6", "sun", "crescent", "bolt", "arrow", "gear", "crown", "diamond", "cross", "ring",
           "tower", "none"]


# --------------------------------------------------------------------------- geometry (masks on a grid)

def _grid(n):
    c = (np.arange(n) + 0.5) / n * 2 - 1
    x, y = np.meshgrid(c, -c)  # y up
    return x, y


def polygon(x, y, pts):
    """Even-odd point-in-polygon for every grid point."""
    inside = np.zeros(x.shape, dtype=bool)
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if y1 == y2:
            continue
        cond = (y1 > y) != (y2 > y)
        xi = (x2 - x1) * (y - y1) / (y2 - y1) + x1
        inside ^= cond & (x < xi)
    return inside


def _star_pts(points, r_out, r_in, rot=0.0, cx=0.0, cy=0.0):
    pts = []
    for i in range(points * 2):
        a = math.pi / 2 + rot + math.pi * i / points
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


def _shape(x, y, shape):
    if shape == "roundel":
        return x * x + y * y <= 0.92 ** 2
    if shape == "hexagon":
        return polygon(x, y, [(math.cos(a) * 0.95, math.sin(a) * 0.95) for a in
                              (math.pi / 6 + i * math.pi / 3 for i in range(6))])
    if shape == "diamond":
        return np.abs(x) + np.abs(y) <= 0.96
    if shape == "square":
        r = 0.22
        q = np.maximum(np.abs(x) - (0.86 - r), 0) ** 2 + np.maximum(np.abs(y) - (0.86 - r), 0) ** 2
        return q <= r * r
    if shape == "banner":  # hanging banner with a swallowtail
        return polygon(x, y, [(-0.7, 0.92), (0.7, 0.92), (0.7, -0.95), (0.0, -0.5), (-0.7, -0.95)])
    # heater shield: flat top, curved sides meeting at a point
    top = y <= 0.85
    upper = (np.abs(x) <= 0.8) & (y >= -0.1)
    lower = (y < -0.1) & ((np.abs(x) / 0.8) ** 2 + ((y + 0.1) / 0.9) ** 2 <= 1.0)
    return top & (upper | lower)


def _division(x, y, kind, rng):
    """Mask of the field that takes the secondary colour."""
    if kind == "pale":
        return x > 0
    if kind == "fess":
        return y < 0
    if kind == "quarterly":
        return (x > 0) ^ (y < 0)
    if kind == "bend":
        return y < x * rng.choice([1, -1])
    if kind == "chevron":
        return (y < 0.25 - np.abs(x) * 0.9) & (y > -0.3 - np.abs(x) * 0.9)
    if kind == "cross":
        return (np.abs(x) < 0.17) | (np.abs(y - 0.08) < 0.17)
    if kind == "saltire":
        return (np.abs(x - y) < 0.22) | (np.abs(x + y) < 0.22)
    if kind == "stripes":
        k = rng.choice([3, 4, 5])
        return (np.floor((y + 1) * k) % 2) == 1
    if kind == "bordure":
        return np.zeros(x.shape, dtype=bool)  # handled as a ring below
    return np.zeros(x.shape, dtype=bool)


def _charge(x, y, kind, scale=0.42):
    s = scale
    if kind == "star":
        return polygon(x, y, _star_pts(5, s, s * 0.42))
    if kind == "star6":
        return polygon(x, y, _star_pts(6, s, s * 0.55))
    if kind == "sun":
        d = np.sqrt(x * x + y * y)
        rays = polygon(x, y, _star_pts(12, s * 1.15, s * 0.6))
        return (d < s * 0.55) | rays
    if kind == "crescent":
        return (x * x + y * y < s * s) & ((x - s * 0.4) ** 2 + (y - s * 0.1) ** 2 > (s * 0.8) ** 2)
    if kind == "bolt":
        p = [(0.15, 1.0), (-0.45, -0.05), (-0.05, -0.05), (-0.25, -1.0), (0.45, 0.15), (0.05, 0.15)]
        return polygon(x, y, [(a * s, b * s) for a, b in p])
    if kind == "arrow":
        p = [(0, 1), (0.6, 0.2), (0.22, 0.2), (0.22, -1), (-0.22, -1), (-0.22, 0.2), (-0.6, 0.2)]
        return polygon(x, y, [(a * s, b * s) for a, b in p])
    if kind == "gear":
        d = np.sqrt(x * x + y * y)
        ang = np.arctan2(y, x)
        teeth = (np.cos(ang * 8) > 0.3) & (d < s)
        return ((d < s * 0.78) | teeth) & (d > s * 0.32)
    if kind == "crown":
        p = [(-1, -0.6), (1, -0.6), (1, 0.6), (0.6, 0.0), (0.3, 0.8), (0, 0.1), (-0.3, 0.8), (-0.6, 0.0), (-1, 0.6)]
        return polygon(x, y, [(a * s, b * s) for a, b in p])
    if kind == "diamond":
        return np.abs(x) / 0.7 + np.abs(y) <= s
    if kind == "cross":
        return ((np.abs(x) < s * 0.25) & (np.abs(y) < s)) | ((np.abs(y - s * 0.2) < s * 0.25) & (np.abs(x) < s * 0.75))
    if kind == "ring":
        d = np.sqrt(x * x + y * y)
        return (d < s) & (d > s * 0.62)
    if kind == "tower":
        body = (np.abs(x) < s * 0.55) & (y > -s) & (y < s * 0.55)
        merlons = (np.abs(x) < s * 0.75) & (y >= s * 0.55) & (y < s * 0.95) & ((np.floor((x / s + 0.75) * 3.4) % 2) == 0)
        door = (np.abs(x) < s * 0.2) & (y < -s * 0.35)
        return (body | merlons) & ~door
    return np.zeros(x.shape, dtype=bool)


def _dilate(mask, r):
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


# --------------------------------------------------------------------------- composition

def design(seed=0, primary=None):
    """Pick an emblem design: a dict of shape, division, charge and colours."""
    r = random.Random(f"emblem-{seed}")
    prim = parse_colour(primary) if primary is not None else r.choice(SECONDARIES)
    secondary = r.choice([c for c in SECONDARIES if sum(abs(a - b) for a, b in zip(c, prim)) > 160])
    metal = r.choice(METALS)
    dark = r.choice(DARKS)

    def contrast(c):  # worst-case distance from both field colours
        return min(sum(abs(a - b) for a, b in zip(c, prim)), sum(abs(a - b) for a, b in zip(c, secondary)))

    charge_colour = max([metal, (240, 240, 236), dark], key=contrast)
    return {
        "shape": r.choice(SHAPES), "division": r.choice(DIVISIONS), "charge": r.choice(CHARGES[:-1] * 3 + ["none"]),
        "primary": list(prim), "secondary": list(secondary), "metal": list(metal),
        "dark": list(dark), "charge_colour": list(charge_colour), "charge_rotation": r.choice([0.0, 0.0, 0.0, math.pi / 12]),
        "seed": seed,
    }


def _paint(spec, x, y, field, ss, rng):
    prim, sec = np.array(spec["primary"], float), np.array(spec["secondary"], float)
    metal, dark = np.array(spec["metal"], float), np.array(spec["dark"], float)
    out = np.zeros(x.shape + (3,))
    out[:] = prim
    div = _division(x, y, spec["division"], rng) & field
    out[div] = sec
    if spec["division"] == "bordure":
        inner = _shape(x * 1.18, y * 1.18, spec.get("shape", "roundel")) if spec.get("shape") else field
        out[field & ~inner] = sec
    if spec["charge"] != "none":
        a = spec["charge_rotation"]
        xr, yr = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
        charge = _charge(xr, yr, spec["charge"]) & field
        rim = _dilate(charge, max(1, ss * 2)) & field & ~charge
        cc = np.array(spec.get("charge_colour", spec["metal"]), float)
        out[rim] = dark if cc.sum() > 200 else metal
        out[charge] = cc
    # subtle shading: lighter top-left
    shade = 1.0 + 0.12 * (y - x) / 2
    return out * shade[:, :, None]


def emblem(seed=0, primary=None, size=256, spec=None, supersample=3):
    """RGBA emblem with a transparent background; returns (image, spec)."""
    spec = spec or design(seed, primary)
    rng = random.Random(f"emblem-paint-{spec['seed']}")
    n = size * supersample
    x, y = _grid(n)
    field = _shape(x, y, spec["shape"])
    colour = _paint(spec, x, y, field, supersample, rng)
    outline = _dilate(field, 3 * supersample) & ~field
    trim = field & ~_shape(x * 1.06, y * 1.06, spec["shape"])  # metal trim inside the edge
    colour[trim] = np.array(spec["metal"], float) * 0.9
    colour[outline] = np.array(spec["dark"], float)
    alpha = (field | outline).astype(float)
    return _finish(colour, alpha, size, supersample), spec


def flag(seed=0, primary=None, width=192, spec=None, supersample=3):
    """A 3:2 flag using the emblem's colours, division and charge; returns (RGBA image, spec)."""
    spec = spec or design(seed, primary)
    rng = random.Random(f"emblem-paint-{spec['seed']}")
    h = width * 2 // 3
    nw, nh = width * supersample, h * supersample
    cx = (np.arange(nw) + 0.5) / nw * 2 - 1
    cy = (np.arange(nh) + 0.5) / nh * 2 - 1
    x, y = np.meshgrid(cx * 1.5, -cy)
    field = np.ones(x.shape, dtype=bool)
    flag_spec = dict(spec, division="plain" if spec["division"] == "bordure" else spec["division"])
    colour = _paint(flag_spec, x, y, field, supersample, rng)
    edge = np.zeros(x.shape, dtype=bool)
    b = supersample * 2
    edge[:b, :] = edge[-b:, :] = edge[:, :b] = edge[:, -b:] = True
    colour[edge] = np.array(spec["dark"], float)
    k = supersample
    col = colour.reshape(h, k, width, k, 3).mean((1, 3))
    out = np.concatenate([col, np.full((h, width, 1), 255.0)], axis=2)
    return np.clip(out, 0, 255).astype(np.uint8), spec


def _finish(colour, alpha, size, k):
    col = (colour * alpha[:, :, None]).reshape(size, k, size, k, 3).mean((1, 3))
    a = alpha.reshape(size, k, size, k).mean((1, 3))
    col = col / np.maximum(a, 1e-6)[:, :, None]
    return np.clip(np.concatenate([col, a[:, :, None] * 255], axis=2), 0, 255).astype(np.uint8)
