"""Scatter: fill a stretch of ground with assets from any kit.

A scatter is a list of layers placed in order, big things first (trees,
then bushes, then plants and pebbles). Each layer names a registry asset
("forest/tree"), the variants to draw from with their weights, and how to
spread them:

    spacing   the closest two items of the layer may stand (Poisson-disc
              sampling, so the spread looks natural, never gridded)
    density   the share of those spots that get an item (0..1)
    cluster   0 spreads evenly; towards 1 items gather in clumps and leave
              glades; below 0 they gather in the glades instead (shared
              noise, so grass grows where the trees are not)
    radius    the room an item keeps clear: later layers stay at least
              their radius plus this away (a trunk, not the whole canopy,
              so bushes still grow under trees)
    seeds     how many different builds of each variant to use: a small
              pool keeps a scene cheap to instance in an engine
    params    build params, e.g. {"season": "autumn"}
    inset     how far from the edge of the area items stand (default:
              radius); give big pieces such as dunes their half-width

    layers = [scatter.Layer("forest/tree", {"oak": 3, "birch": 1}, spacing=6, radius=0.8, cluster=0.5),
              scatter.Layer("forest/bush", spacing=3, density=0.5, radius=0.6),
              scatter.Layer("forest/plant", {"grass": 4, "mushrooms": 1}, spacing=1.5, cluster=-0.6)]
    scene = scatter.scatter(layers, size=32, seed=7, ground=("forest/ground", "forest_floor"))

plan() returns just the placements (asset, variant, seed, pos, turn), for
engines that instance their own copies; scatter() builds them into a prefab
whose meta["instances"] lists the same. keep_out circles and paths
(polylines with a width) stay clear. Ground tiles, when given, cover the
area in 8 m tiles and items stand on their top surface. Standard library only.
"""

import math
import random

from . import assembly as asm
from . import registry

TAU = 2 * math.pi
TILE = 8.0
TILE_TOP = 0.05


class Layer:
    def __init__(self, asset, variants=None, spacing=4.0, density=1.0, cluster=0.0, radius=None, seeds=3,
                 params=None, turn=True, inset=None):
        self.asset = asset
        if variants is None or isinstance(variants, dict):
            self.variants = dict(variants or {})
        else:
            self.variants = {v: 1.0 for v in variants}
        self.spacing, self.density, self.cluster = spacing, density, cluster
        self.radius = spacing * 0.25 if radius is None else radius
        self.seeds, self.params, self.turn = seeds, dict(params or {}), turn
        self.inset = self.radius if inset is None else inset

    def pick(self, rng):
        names = list(self.variants) or registry.get(self.asset).variants
        weights = [self.variants.get(v, 1.0) for v in names]
        return rng.choices(names, weights)[0]


# --------------------------------------------------------------------------- noise and sampling

def _hash(i, j, seed):
    h = (i * 73856093) ^ (j * 19349663) ^ (seed * 83492791)
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFF) / float(0xFFFFFF)


def noise(x, z, scale, seed):
    """Smooth value noise in [0, 1] with features about `scale` metres across."""
    fx, fz = x / scale, z / scale
    i, j = math.floor(fx), math.floor(fz)
    tx, tz = fx - i, fz - j
    tx, tz = tx * tx * (3 - 2 * tx), tz * tz * (3 - 2 * tz)
    a = _hash(i, j, seed) * (1 - tx) + _hash(i + 1, j, seed) * tx
    b = _hash(i, j + 1, seed) * (1 - tx) + _hash(i + 1, j + 1, seed) * tx
    return a * (1 - tz) + b * tz


def clumps(x, z, seed, scale=12.0):
    """Two octaves of noise, stretched to use the whole [0, 1] range."""
    n = noise(x, z, scale, seed) * 0.7 + noise(x, z, scale / 2.7, seed + 1) * 0.3
    return min(1.0, max(0.0, (n - 0.5) * 1.8 + 0.5))


def poisson(w, d, spacing, rng, k=20):
    """Points in the w x d rectangle centred on the origin, no two closer
    than spacing (Bridson's algorithm)."""
    cell = spacing / math.sqrt(2)
    grid = {}
    pts = []
    active = []

    def fits(p):
        ci, cj = int((p[0] + w / 2) / cell), int((p[1] + d / 2) / cell)
        for i in range(ci - 2, ci + 3):
            for j in range(cj - 2, cj + 3):
                q = grid.get((i, j))
                if q is not None and (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 < spacing * spacing:
                    return False
        return True

    def add(p):
        grid[(int((p[0] + w / 2) / cell), int((p[1] + d / 2) / cell))] = p
        pts.append(p)
        active.append(p)

    add((rng.uniform(-w / 2, w / 2), rng.uniform(-d / 2, d / 2)))
    while active:
        i = rng.randrange(len(active))
        base = active[i]
        for _ in range(k):
            a, r = rng.uniform(0, TAU), spacing * (1 + rng.random())
            p = (base[0] + math.cos(a) * r, base[1] + math.sin(a) * r)
            if -w / 2 <= p[0] < w / 2 and -d / 2 <= p[1] < d / 2 and fits(p):
                add(p)
                break
        else:
            active[i] = active[-1]
            active.pop()
    return pts


def _seg_dist(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / max(dx * dx + dz * dz, 1e-9)
    t = min(1.0, max(0.0, t))
    return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dz * t)


class _Taken:
    """The items placed so far, hashed into a grid for quick clearance tests."""

    def __init__(self, cell=4.0):
        self.cell, self.grid, self.biggest = cell, {}, 0.0

    def add(self, p, r):
        key = (int(math.floor(p[0] / self.cell)), int(math.floor(p[1] / self.cell)))
        self.grid.setdefault(key, []).append((p, r))
        self.biggest = max(self.biggest, r)

    def clear(self, p, r):
        reach = int(math.ceil((r + self.biggest) / self.cell))
        ci, cj = int(math.floor(p[0] / self.cell)), int(math.floor(p[1] / self.cell))
        for i in range(ci - reach, ci + reach + 1):
            for j in range(cj - reach, cj + reach + 1):
                for q, qr in self.grid.get((i, j), ()):
                    if (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 < (r + qr) ** 2:
                        return False
        return True


def _size(size):
    return (float(size), float(size)) if isinstance(size, (int, float)) else (float(size[0]), float(size[1]))


def plan(layers, size=32.0, seed=0, keep_out=(), paths=()):
    """Where each item goes: a list of {"asset", "variant", "seed", "params",
    "pos": [x, z], "turn"} dicts, layer by layer. keep_out: (x, z, r)
    circles; paths: (points [(x, z), ...], width) polylines."""
    w, d = _size(size)
    rng = random.Random(f"scatter-{seed}")
    field = rng.randrange(1 << 20)
    taken = _Taken()
    out = []
    for li, layer in enumerate(layers):
        lrng = random.Random(f"scatter-{seed}-{li}-{layer.asset}")
        inset = min(layer.inset, w / 4, d / 4)                    # keep each item inside the area
        for p in poisson(w - 2 * inset, d - 2 * inset, layer.spacing, lrng):
            if any(math.hypot(p[0] - x, p[1] - z) < r + layer.radius for x, z, r in keep_out):
                continue
            if any(_seg_dist(p, a, b) < width / 2 + layer.radius
                   for pts, width in paths for a, b in zip(pts, pts[1:])):
                continue
            n = clumps(p[0], p[1], field)
            if layer.cluster < 0:
                n = 1 - n
            c = abs(layer.cluster)
            keep = layer.density * ((1 - c) + c * min(1.0, max(0.0, (n - 0.4) * 4)))
            if lrng.random() >= keep or not taken.clear(p, layer.radius):
                continue
            taken.add(p, layer.radius)
            out.append({"asset": layer.asset, "variant": layer.pick(lrng), "seed": lrng.randrange(layer.seeds),
                        "params": dict(layer.params), "pos": [round(p[0], 3), round(p[1], 3)],
                        "turn": round(lrng.uniform(0, TAU), 4) if layer.turn else 0.0})
    return out


def scatter(layers, size=32.0, seed=0, keep_out=(), paths=(), ground=None, name=None, layout=None, extra=()):
    """Build a scatter into a prefab. ground: (asset id, variant) or a
    function (column, row, x, z) -> (asset id, variant) for the 8 m tiles
    under it (None: no ground; items stand on y = 0). extra: (model, (x, z),
    turn) set pieces placed first, such as a pond. Returns the scene model;
    its meta["scatter"] counts the items of each asset."""
    w, d = _size(size)
    layout = layout or registry.get(layers[0].asset).layout
    sc = asm.scene(name or f"scatter_{seed}", layout)
    y = 0.0
    if ground:
        y = TILE_TOP
        cols, rows = max(1, round(w / TILE)), max(1, round(d / TILE))
        for i in range(cols):
            for j in range(rows):
                x, z = (i - (cols - 1) / 2) * TILE, (j - (rows - 1) / 2) * TILE
                aid, variant = ground(i, j, x, z) if callable(ground) else ground
                asm.place(sc, registry.build(aid, variant, seed=(i * 7 + j) % 4), (x, 0.0, z), name=f"ground_{i}_{j}")
    for k, (model, (x, z), turn) in enumerate(extra):
        asm.place(sc, model, (x, y, z), turn, name=f"feature_{k}")
    cache = {}
    counts = {}
    for k, item in enumerate(plan(layers, (w, d), seed, keep_out, paths)):
        key = (item["asset"], item["variant"], item["seed"], tuple(sorted(item["params"].items())))
        if key not in cache:
            cache[key] = registry.build(item["asset"], item["variant"], item["seed"], **item["params"])
        x, z = item["pos"]
        asm.place(sc, cache[key], (x, y, z), item["turn"], name=f"{item['variant']}_{k}")
        counts[item["asset"]] = counts.get(item["asset"], 0) + 1
    sc.meta["scatter"] = {"size": [w, d], "seed": seed, "counts": counts, "unique_models": len(cache)}
    sc.meta["footprint"] = [w, d]
    return sc
