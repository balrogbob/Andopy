"""RTS map generator: terrain, erosion, rivers, biomes, resources, start
positions and scenery. Needs numpy.

    m = terrain.generate(size=128, players=4, style="temperate", seed=7)
    m.save("assets/maps/my_map")        # heightmap, colour map, minimap, grids, objects.json
    m.export_glb("assets/maps/my_map/terrain.glb")

A map is a grid of `size` x `size` cells, each CELL metres across (the same
as a building tile). Everything is placed by cell coordinates (x, y), with
x to the east and y to the south, origin at the top-left corner. World space
for the GLB is metres, +Y up, +X east, +Z south, centred on the map.

Fairness: every player gets the same resources at the same distances from
their start, starts are spread out and flattened for a base, and the
generator guarantees a land route between every pair of starts.
"""

import json
import math
import os
import random
import struct

import numpy as np

from .noise import rng_for, value_noise

CELL = 4.0

TYPES = ["water", "shallows", "sand", "grass", "forest", "dirt", "rock", "snow", "mud"]
T = {name: i for i, name in enumerate(TYPES)}
TYPE_CHARS = "~-.,TdR*m"  # one character per type for the text tile grid
TYPE_COLOURS = {  # minimap colours
    "water": (36, 74, 120), "shallows": (60, 110, 150), "sand": (210, 190, 140), "grass": (92, 136, 56),
    "forest": (48, 92, 42), "dirt": (128, 100, 66), "rock": (124, 120, 112), "snow": (236, 240, 246),
    "mud": (90, 74, 52),
}
TEXTURE_FOR = {"water": "water", "shallows": "water", "sand": "sand", "grass": "grass", "forest": "grass",
               "dirt": "dirt", "rock": "rock", "snow": "snow", "mud": "mud"}

STYLES = {
    #              water%  relief  moisture  snowline  layout        default theme names
    "temperate": dict(water=0.22, relief=1.0, moisture=0.55, snow=0.93, layout="continent"),
    "islands":   dict(water=0.48, relief=0.9, moisture=0.6, snow=0.97, layout="islands"),
    "desert":    dict(water=0.06, relief=0.8, moisture=0.12, snow=1.1, layout="continent"),
    "arctic":    dict(water=0.25, relief=1.0, moisture=0.4, snow=0.55, layout="continent"),
    "highlands": dict(water=0.12, relief=1.5, moisture=0.45, snow=0.8, layout="ridges"),
    "river":     dict(water=0.10, relief=0.7, moisture=0.65, snow=1.1, layout="valley"),
}


class Map:
    """A generated map. Grids are numpy arrays indexed [y, x]."""

    def __init__(self, size, seed, style):
        self.size, self.seed, self.style = size, seed, style
        self.height = None      # float [0, 1]
        self.water_level = 0.0
        self.types = None       # int index into TYPES
        self.rivers = None      # bool
        self.route = None       # bool: fords and cuttings carved to connect the starts
        self.walkable = None    # bool: ground units can drive here
        self.buildable = None   # bool: flat, dry, free
        self.resources = []     # dicts: type, x, y, amount, owner (player index or None)
        self.starts = []        # (x, y) per player
        self.props = []         # dicts: prop, x, y, rotation, seed
        self.name = ""
        self.max_height_m = MAX_HEIGHT_M

    # ----------------------------------------------------------------- outputs
    def tile_grid(self):
        """The type grid as a list of strings, one character per cell."""
        return ["".join(TYPE_CHARS[t] for t in row) for row in self.types]

    def minimap(self, scale=2, markers=True):
        """Flat-colour overview with hill shading, starts and resources marked."""
        cols = np.array([TYPE_COLOURS[t] for t in TYPES], float)
        img = cols[self.types]
        img *= _hillshade(self.height, 6.0)[:, :, None] * 0.5 + 0.6
        img = np.repeat(np.repeat(img, scale, 0), scale, 1)
        if markers:
            for r in self.resources:
                c = {"ore": (240, 200, 60), "crystal": (90, 200, 255), "oil": (20, 20, 20)}[r["type"]]
                _dot(img, r["x"] * scale + scale / 2, r["y"] * scale + scale / 2, scale * 1.2, c)
            for i, (x, y) in enumerate(self.starts):
                _dot(img, x * scale + scale / 2, y * scale + scale / 2, scale * 2.6, (255, 255, 255))
                _dot(img, x * scale + scale / 2, y * scale + scale / 2, scale * 1.8, PLAYER_COLOURS[i % len(PLAYER_COLOURS)])
        return np.clip(img, 0, 255).astype(np.uint8)

    def colour_map(self, px_per_cell=4, texture_size=None):
        """Full-resolution terrain texture: world textures blended by type,
        with hill shading. (size * px_per_cell) pixels square."""
        from .texgen import world_texture

        n = self.size * px_per_cell
        texture_size = texture_size or max(32, 16 * px_per_cell)  # one repeat per 16 cells
        out = np.zeros((n, n, 3))
        total = np.zeros((n, n))
        for ti, tname in enumerate(TYPES):
            mask = (self.types == ti).astype(float)
            if not mask.any():
                continue
            mask = np.kron(mask, np.ones((px_per_cell, px_per_cell)))
            mask = blur(mask, max(1, px_per_cell // 2))  # soft transitions
            tex = world_texture(TEXTURE_FOR[tname], texture_size, self.seed).astype(float)
            reps = n // texture_size + 1
            tex = np.tile(tex, (reps, reps, 1))[:n, :n]
            if tname == "forest":  # canopy shade; the trees themselves are props
                tex = tex * np.array([0.62, 0.8, 0.6])
            if tname in ("water", "shallows"):  # calm the pattern, darken with depth
                depth = np.clip((self.water_level - np.kron(self.height, np.ones((px_per_cell, px_per_cell))))
                                / 0.08, 0, 1)[:, :, None]
                flat = np.array([70, 130, 150]) * (1 - depth) + np.array([24, 58, 96]) * depth
                tex = tex * 0.3 + flat * 0.7
            out += tex * mask[:, :, None]
            total += mask
        out /= np.maximum(total, 1e-6)[:, :, None]
        h = np.kron(self.height, np.ones((px_per_cell, px_per_cell)))
        shade = _hillshade(blur(h, px_per_cell // 2 + 1), 6.0 / px_per_cell)
        land = np.kron(self.types >= T["sand"], np.ones((px_per_cell, px_per_cell)))
        out *= (1 + (shade - 0.75) * 0.6 * land)[:, :, None]
        return np.clip(out, 0, 255).astype(np.uint8)

    def objects(self):
        return {
            "name": self.name, "seed": self.seed, "style": self.style, "size": self.size, "cell_m": CELL,
            "water_level": round(float(self.water_level), 4), "max_height_m": self.max_height_m,
            "coordinates": "cells: x east, y south, origin top-left",
            "starts": [{"player": i, "x": int(x), "y": int(y)} for i, (x, y) in enumerate(self.starts)],
            "resources": self.resources, "props": self.props,
            "types": TYPES, "type_chars": TYPE_CHARS,
        }

    def save(self, folder, px_per_cell=4):
        """Write everything for this map into `folder`."""
        from . import pngio

        os.makedirs(folder, exist_ok=True)
        pngio.write_png16(os.path.join(folder, "heightmap16.png"), self.height * 65535)
        pngio.write_png(os.path.join(folder, "heightmap.png"), (self.height * 255).astype(np.uint8))
        pngio.write_png(os.path.join(folder, "colour.png"), self.colour_map(px_per_cell))
        pngio.write_png(os.path.join(folder, "minimap.png"), self.minimap(2))
        pngio.write_png(os.path.join(folder, "walkable.png"), (self.walkable * 255).astype(np.uint8))
        pngio.write_png(os.path.join(folder, "buildable.png"), (self.buildable * 255).astype(np.uint8))
        with open(os.path.join(folder, "tiles.txt"), "w") as f:
            f.write("\n".join(self.tile_grid()) + "\n")
        with open(os.path.join(folder, "map.json"), "w") as f:
            json.dump(self.objects(), f, indent=1)

    def export_glb(self, path, step=1, px_per_cell=4):
        """Terrain as a textured GLB mesh (one vertex per `step` cells)."""
        from . import pngio

        h = self.height[::step, ::step]
        n = h.shape[0]
        span = self.size * CELL
        xs = np.linspace(-span / 2, span / 2, n)
        X, Z = np.meshgrid(xs, xs)
        Y = np.maximum(h, self.water_level) * self.max_height_m
        pos = np.stack([X, Y, Z], -1).reshape(-1, 3).astype(np.float32)
        gy, gx = np.gradient(Y, xs[1] - xs[0])
        nor = np.stack([-gx, np.ones_like(Y), -gy], -1)
        nor = (nor / np.linalg.norm(nor, axis=-1, keepdims=True)).reshape(-1, 3).astype(np.float32)
        u = np.linspace(0, 1, n)
        U, V = np.meshgrid(u, u)
        uv = np.stack([U, V], -1).reshape(-1, 2).astype(np.float32)
        idx = np.arange(n * n).reshape(n, n)
        a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:]
        tris = np.stack([a, c, b, b, c, d], -1).reshape(-1).astype(np.uint32)  # CCW seen from above
        png = pngio.encode_png(self.colour_map(px_per_cell))
        _write_grid_glb(path, pos, nor, uv, tris, png, self.name or "terrain")


PLAYER_COLOURS = [(220, 50, 40), (40, 100, 230), (50, 180, 70), (240, 200, 40), (150, 70, 200), (240, 130, 30),
                  (40, 200, 210), (230, 230, 230)]


# --------------------------------------------------------------------------- helpers

def _hillshade(h, z=6.0):
    gy, gx = np.gradient(h * z * h.shape[0] / 64)
    n = np.stack([-gx, -gy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    light = np.array([-0.5, -0.6, 0.62])
    light /= np.linalg.norm(light)
    return np.clip(n @ light, 0, 1)


def _dot(img, cx, cy, r, colour):
    h, w = img.shape[:2]
    y0, y1 = int(max(cy - r, 0)), int(min(cy + r + 1, h))
    x0, x1 = int(max(cx - r, 0)), int(min(cx + r + 1, w))
    yy, xx = np.mgrid[y0:y1, x0:x1]
    m = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r
    img[y0:y1, x0:x1][m] = colour


def blur(img, radius=1):
    """Box blur with clamped edges (maps do not wrap, unlike textures)."""
    out = img.astype(float)
    if radius < 1:
        return out
    k = 2 * radius + 1
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (radius + 1, radius)
        c = np.cumsum(np.pad(out, pad, mode="edge"), axis=axis)
        hi = np.take(c, np.arange(k, k + out.shape[axis]), axis=axis)
        lo = np.take(c, np.arange(0, out.shape[axis]), axis=axis)
        out = (hi - lo) / k
    return out


def _fbm(n, rng, period, octaves=6, gain=0.5):
    out, amp, tot = np.zeros((n, n)), 1.0, 0.0
    for o in range(octaves):
        out += value_noise(n, period * 2 ** o, rng) * amp
        tot += amp
        amp *= gain
    return out / tot


def _normalise(a):
    return (a - a.min()) / (a.max() - a.min() + 1e-12)


MAX_HEIGHT_M = 60.0
WALK_SLOPE = 0.6    # rise over run; steeper than this is cliff (about 31 degrees)
BUILD_SLOPE = 0.22


def relief_m(size):
    """Height range in metres for a map `size` cells across: relief scales with
    the map, so small maps are not all cliffs (MAX_HEIGHT_M at 128 cells)."""
    return MAX_HEIGHT_M * size / 128.0


def _slope(h):
    """Slope as rise over run in metres (height 0..1 spans relief_m(size))."""
    gy, gx = np.gradient(h)
    return np.sqrt(gx * gx + gy * gy) * relief_m(h.shape[0]) / CELL


def _neighbour_mean(h):
    p = np.pad(h, 1, mode="edge")
    return (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4


def _fill(h, eps=1e-5):
    """Priority-flood depression filling, so water always finds a way to the edge."""
    import heapq

    n = h.shape[0]
    out = h.copy()
    done = np.zeros(h.shape, dtype=bool)
    heap = []
    for i in range(n):
        for (y, x) in ((0, i), (n - 1, i), (i, 0), (i, n - 1)):
            if not done[y, x]:
                done[y, x] = True
                heapq.heappush(heap, (out[y, x], y, x))
    while heap:
        z, y, x = heapq.heappop(heap)
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < n and 0 <= nx < n and not done[ny, nx]:
                done[ny, nx] = True
                if out[ny, nx] <= z:
                    out[ny, nx] = z + eps
                heapq.heappush(heap, (out[ny, nx], ny, nx))
    return out


def _flow(h):
    """D8 downhill neighbour and flow accumulation (cells draining through each cell)."""
    n = h.shape[0]
    pad = np.pad(h, 1, mode="edge")
    best = np.zeros_like(h)
    tgt = np.full(h.shape, -1, dtype=np.int64)
    idx = np.arange(n * n).reshape(n, n)
    pidx = np.pad(idx, 1, mode="constant", constant_values=-1)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            nb = pad[1 + dy:1 + dy + n, 1 + dx:1 + dx + n]
            drop = (h - nb) / math.hypot(dx, dy)
            better = drop > best
            best = np.where(better, drop, best)
            tgt = np.where(better, pidx[1 + dy:1 + dy + n, 1 + dx:1 + dx + n], tgt)
    acc = np.ones(n * n)
    order = np.argsort(-h, axis=None)
    flat_t = tgt.reshape(-1)
    for i in order:  # highest first: pass each cell's water downhill
        t = flat_t[i]
        if t >= 0:
            acc[t] += acc[i]
    return acc.reshape(n, n), tgt


def _erode(h, rng, iterations=6, k=0.0035, talus=0.012):
    """Stream-power fluvial erosion (cuts valleys) plus thermal erosion (softens cliffs)."""
    for _ in range(iterations):
        acc, _ = _flow(_fill(h))
        s = _slope(h) * CELL / relief_m(h.shape[0])
        h = h - k * np.sqrt(acc) * s * (1.0 + 0.3 * rng.random(h.shape))
        for _ in range(3):  # thermal: move material from steep cells to their neighbours
            avg = _neighbour_mean(h)
            excess = np.clip((h - avg) - talus, 0, None)
            h = h - excess * 0.5 + blur(excess * 0.5, 1)
    return h


def _base_height(n, rng, layout, relief):
    y, x = np.mgrid[0:n, 0:n] / (n - 1) * 2 - 1
    noise = _fbm(n, rng, 3, 7)
    if layout == "islands":
        bumps = np.zeros((n, n))
        shape = _fbm(n, rng, 4, 3)
        for _ in range(int(rng.integers(5, 9))):
            cx, cy = rng.uniform(-0.75, 0.75, 2)
            r = rng.uniform(0.2, 0.42)
            wobble = 0.65 + 0.7 * shape
            d = np.clip(1 - ((x - cx) ** 2 + (y - cy) ** 2) / (r * wobble) ** 2, 0, 1)
            bumps = np.maximum(bumps, d * d * (3 - 2 * d))  # smooth shoulders, no cones
        h = noise * 0.75 + bumps * 0.35
    elif layout == "ridges":
        ridged = 1 - np.abs(_fbm(n, rng, 2, 6) * 2 - 1)
        h = noise * 0.5 + ridged ** 2 * 0.7
    elif layout == "valley":
        a = rng.uniform(0, math.pi)
        d = np.abs(x * math.cos(a) + y * math.sin(a) + 0.15 * np.sin(3 * (x * math.sin(a) - y * math.cos(a))))
        h = noise * 0.6 + np.clip(d, 0, 1) * 0.6
    else:  # continent: high middle, falling towards the edges
        edge = np.clip(1 - np.maximum(np.abs(x), np.abs(y)) ** 3, 0, 1)
        h = noise * 0.75 + edge * 0.35
    h = _normalise(h)
    return _normalise(h ** (1.0 / max(relief, 0.3)))


def _connected(walk, a, b):
    """Breadth-first search over walkable cells (4-neighbour)."""
    from collections import deque

    n = walk.shape[0]
    seen = np.zeros_like(walk, dtype=bool)
    q = deque([a])
    seen[a[1], a[0]] = True
    while q:
        x, y = q.popleft()
        if (x, y) == b:
            return True
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < n and 0 <= ny < n and walk[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                q.append((nx, ny))
    return False


def _write_grid_glb(path, pos, nor, uv, tris, png, name):
    blob = bytearray()
    views = []

    def push(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        v = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
        if target:
            v["target"] = target
        blob.extend(data)
        views.append(v)
        return len(views) - 1

    acc = [
        {"bufferView": push(pos.tobytes(), 34962), "componentType": 5126, "count": len(pos), "type": "VEC3",
         "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
        {"bufferView": push(nor.tobytes(), 34962), "componentType": 5126, "count": len(nor), "type": "VEC3"},
        {"bufferView": push(uv.tobytes(), 34962), "componentType": 5126, "count": len(uv), "type": "VEC2"},
        {"bufferView": push(tris.tobytes(), 34963), "componentType": 5125, "count": len(tris), "type": "SCALAR"},
    ]
    img_view = push(png)
    while len(blob) % 4:
        blob.append(0)
    gltf = {
        "asset": {"version": "2.0", "generator": "procibattle"}, "scene": 0,
        "scenes": [{"name": name, "nodes": [0]}], "nodes": [{"name": "terrain", "mesh": 0}],
        "meshes": [{"name": "terrain", "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
                                                       "indices": 3, "material": 0, "mode": 4}]}],
        "materials": [{"name": "terrain", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
                                                                   "metallicFactor": 0.0, "roughnessFactor": 0.95}}],
        "textures": [{"sampler": 0, "source": 0}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "images": [{"bufferView": img_view, "mimeType": "image/png"}],
        "buffers": [{"byteLength": len(blob)}], "bufferViews": views, "accessors": acc,
    }
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack("<I4s", len(js), b"JSON") + js)
        f.write(struct.pack("<I4s", len(blob), b"BIN\x00") + bytes(blob))


# --------------------------------------------------------------------------- generation

def generate(size=128, players=2, style="temperate", seed=0, resources_per_player=2, neutral_resources=None,
             prop_density=1.0, name=None):
    """Generate a Map. size is in cells (each CELL metres); players 1..8."""
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}: use one of {sorted(STYLES)}")
    if not 1 <= players <= 8:
        raise ValueError("players must be between 1 and 8")
    cfg = STYLES[style]
    rng = rng_for("map", style, seed)
    pr = random.Random(f"map-{style}-{seed}")
    m = Map(size, seed, style)
    m.max_height_m = relief_m(size)
    n = size

    # 1. terrain and erosion
    h = _base_height(n, rng, cfg["layout"], cfg["relief"])
    h = _normalise(_erode(h, rng, iterations=max(3, n // 32)))
    m.water_level = float(np.quantile(h, cfg["water"]))

    # 2. rivers: cells with a large catchment, carved just below the water level
    acc, _ = _flow(_fill(h))
    river_threshold = n * n * (0.012 if cfg["moisture"] > 0.3 else 0.03)
    rivers = (acc > river_threshold) & (h > m.water_level)
    rivers = blur(rivers.astype(float), 1) > 0.25
    h = np.where(rivers, np.minimum(h, m.water_level - 0.004), h)
    m.rivers = rivers

    # 3. biomes from height, slope and moisture
    slope = _slope(h)
    wet = _normalise(_fbm(n, rng, 2, 4)) * 0.7 + cfg["moisture"] * 0.6
    near_water = blur((h < m.water_level).astype(float), 3) > 0.05
    land_h = np.clip((h - m.water_level) / (1 - m.water_level + 1e-9), 0, 1)
    types = np.full((n, n), T["grass"])
    if cfg["moisture"] < 0.2:  # desert palette
        types[:] = T["sand"]
        types[(wet > 0.62) & (land_h < 0.6)] = T["dirt"]
        types[near_water & (land_h < 0.15)] = T["grass"]  # oases
    else:
        types[wet > 0.75] = T["forest"]
        types[(wet < 0.35) & (land_h > 0.2)] = T["dirt"]
        types[near_water & (land_h < 0.06)] = T["sand"]
        types[(wet > 0.85) & (land_h < 0.12)] = T["mud"]
    types[(slope > WALK_SLOPE) | (land_h > 0.8)] = T["rock"]
    types[land_h > cfg["snow"]] = T["snow"]
    if style == "arctic":
        types[((types == T["grass"]) | (types == T["dirt"])) & (land_h > 0.12)] = T["snow"]
    types[h < m.water_level] = T["shallows"]
    types[h < m.water_level - 0.035] = T["water"]

    # 4. starts: spread-out flat dry sites (farthest-point sampling), then flattened
    margin = max(6, n // 10)
    cand = [(x, y) for y in range(margin, n - margin, 2) for x in range(margin, n - margin, 2)
            if types[y, x] >= T["sand"] and types[y, x] != T["rock"] and slope[y, x] < BUILD_SLOPE]
    if not cand:
        cand = [(x, y) for y in range(margin, n - margin, 2) for x in range(margin, n - margin, 2)]
    # prefer sites with lots of flat land around them
    flat = blur(((slope < BUILD_SLOPE) & (types >= T["sand"])).astype(float), 4)
    cand.sort(key=lambda p: -flat[p[1], p[0]])
    cand = cand[:max(len(cand) // 3, players * 4)]
    starts = [cand[0]]
    if players > 1:  # first pick the site farthest from the map centre
        starts = [max(cand, key=lambda p: (p[0] - n / 2) ** 2 + (p[1] - n / 2) ** 2)]
    while len(starts) < players:
        starts.append(max(cand, key=lambda p: min((p[0] - s[0]) ** 2 + (p[1] - s[1]) ** 2 for s in starts)))
    base_r = max(5, n // 18)
    yy, xx = np.mgrid[0:n, 0:n]
    for sx, sy in starts:  # flatten a base area, make it buildable ground
        d = np.sqrt((xx - sx) ** 2 + (yy - sy) ** 2)
        w = np.clip((base_r * 1.6 - d) / (base_r * 0.6), 0, 1)
        target = max(h[sy, sx], m.water_level + 0.03)
        h = h * (1 - w) + target * w
        core = d < base_r
        types[core & ((types < T["sand"]) | (types == T["rock"]) | (types == T["forest"]) | (types == T["mud"]))] = \
            T["dirt" if cfg["moisture"] < 0.2 else "grass"]
    m.starts = starts

    # 5. guarantee land routes between starts (raise a causeway where needed)
    slope = _slope(h)
    walk = ((types >= T["sand"]) & (slope < WALK_SLOPE)) | (types == T["shallows"])
    route = np.zeros((n, n), dtype=bool)  # carved fords and cuttings stay passable
    for i in range(1, len(starts)):
        if not _connected(walk, starts[0], starts[i]):
            (x0, y0), (x1, y1) = starts[0], starts[i]
            steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
            for k in range(steps):
                t = k / max(steps - 1, 1)
                cx, cy = int(round(x0 + (x1 - x0) * t)), int(round(y0 + (y1 - y0) * t))
                for oy in range(-1, 2):
                    for ox in range(-1, 2):
                        px, py = cx + ox, cy + oy
                        if 0 <= px < n and 0 <= py < n:
                            if types[py, px] < T["sand"]:
                                types[py, px] = T["shallows"]  # a ford: wadeable shallows
                                h[py, px] = max(h[py, px], m.water_level - 0.01)
                            elif slope[py, px] >= WALK_SLOPE:
                                types[py, px] = T["dirt"]  # a cut through the cliff
                            walk[py, px] = True
                            route[py, px] = True

    # 6. resources: identical rings around each start, plus contested fields
    used = np.zeros((n, n), dtype=bool)
    resources = []
    kinds = ["ore", "ore", "crystal", "oil"]
    ring_r = base_r * 1.9
    def field_ok(x, y):
        return 2 <= x < n - 2 and 2 <= y < n - 2 and walk[y, x] and types[y, x] >= T["sand"]

    for p, (sx, sy) in enumerate(starts):
        # same pattern and distance for everyone; it is turned (preferring the side
        # away from the map centre) until every field lands on reachable ground
        away = math.atan2(sy - n / 2, sx - n / 2)
        spots = None
        for turn in [0] + [sign * k * math.pi / 12 for k in range(1, 13) for sign in (1, -1)]:
            cand_spots = []
            for k in range(resources_per_player):
                a = away + turn + (k - (resources_per_player - 1) / 2) * 1.1
                cand_spots.append((int(round(sx + math.cos(a) * ring_r)), int(round(sy + math.sin(a) * ring_r))))
            if all(field_ok(x, y) for x, y in cand_spots):
                spots = cand_spots
                break
        if spots is None:  # nowhere fits: fall back to the away side, clamped onto the map
            spots = [(min(max(x, 2), n - 3), min(max(y, 2), n - 3)) for x, y in cand_spots]
        for k, (rx, ry) in enumerate(spots):
            kind = kinds[k % len(kinds)]
            resources.append({"type": kind, "x": rx, "y": ry, "amount": 5000 if kind != "oil" else 3000, "owner": p})
            types[ry - 1:ry + 2, rx - 1:rx + 2] = np.where(types[ry - 1:ry + 2, rx - 1:rx + 2] < T["sand"],
                                                           T["sand"], types[ry - 1:ry + 2, rx - 1:rx + 2])
            used[max(ry - 3, 0):ry + 4, max(rx - 3, 0):rx + 4] = True
    neutral = players if neutral_resources is None else neutral_resources
    centre = (sum(s[0] for s in starts) / len(starts), sum(s[1] for s in starts) / len(starts))
    for k in range(neutral):  # contested: between each pair of neighbouring starts, or around the centre
        if players > 1:
            a, b = starts[k % players], starts[(k + 1) % players]
            t = 0.5
            rx, ry = int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t)
            rx = int((rx + centre[0]) / 2)
            ry = int((ry + centre[1]) / 2)
        else:
            ang = 2 * math.pi * k / max(neutral, 1)
            rx, ry = int(centre[0] + math.cos(ang) * n * 0.25), int(centre[1] + math.sin(ang) * n * 0.25)
        rx, ry = min(max(rx, 2), n - 3), min(max(ry, 2), n - 3)
        if types[ry, rx] < T["sand"]:
            types[ry - 1:ry + 2, rx - 1:rx + 2] = T["sand"]
        resources.append({"type": pr.choice(["ore", "crystal"]), "x": rx, "y": ry, "amount": 8000, "owner": None})
        used[max(ry - 3, 0):ry + 4, max(rx - 3, 0):rx + 4] = True
    m.resources = resources

    # 7. scenery
    for sx, sy in starts:
        used[max(sy - base_r, 0):sy + base_r + 1, max(sx - base_r, 0):sx + base_r + 1] = True
    props = []
    density = {"forest": 0.35, "grass": 0.02, "dirt": 0.01, "rock": 0.05, "sand": 0.006, "snow": 0.015, "mud": 0.02}
    choices = {
        "forest": ["pine", "pine", "oak"] if style != "desert" else ["palm"],
        "grass": ["bush", "oak", "rock"], "dirt": ["rock", "dead_tree", "bush"], "rock": ["boulders", "rock"],
        "sand": ["palm", "rock"] if style in ("desert", "islands") else ["rock"],
        "snow": ["pine", "rock", "dead_tree"], "mud": ["dead_tree", "bush"],
    }
    if style == "arctic":
        choices["forest"] = ["pine", "dead_tree"]
    for y in range(n):
        for x in range(n):
            if used[y, x]:
                continue
            tname = TYPES[types[y, x]]
            p = density.get(tname, 0) * prop_density
            if p and pr.random() < p:
                props.append({"prop": pr.choice(choices[tname]), "x": round(x + pr.random(), 2),
                              "y": round(y + pr.random(), 2), "rotation": round(pr.uniform(0, 360), 1),
                              "seed": pr.randint(0, 999)})
    for _ in range(max(1, n // 32)):  # a few ruins in the open
        x, y = pr.randrange(n), pr.randrange(n)
        if not used[y, x] and types[y, x] in (T["grass"], T["dirt"], T["sand"]):
            props.append({"prop": pr.choice(["ruin_wall", "rubble_pile", "crater"]), "x": x, "y": y,
                          "rotation": round(pr.uniform(0, 360), 1), "seed": pr.randint(0, 999)})
    m.props = props

    # 8. final grids
    m.height = np.clip(h, 0, 1)
    m.types = types
    slope = _slope(m.height)
    m.walkable = ((types >= T["sand"]) & (slope < WALK_SLOPE)) | (types == T["shallows"]) | route
    m.route = route
    blocked = np.zeros((n, n), dtype=bool)
    for r in resources:
        blocked[max(r["y"] - 1, 0):r["y"] + 2, max(r["x"] - 1, 0):r["x"] + 2] = True
    for p in props:
        blocked[min(int(p["y"]), n - 1), min(int(p["x"]), n - 1)] = True
    m.buildable = m.walkable & (types >= T["sand"]) & (slope < BUILD_SLOPE) & ~blocked
    if name is None:
        from .names import MAP_LANDFORMS, Names
        name = Names(f"{style}-{seed}", "hard").map_name(MAP_LANDFORMS[style])
    m.name = name
    return m
