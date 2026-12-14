"""3D landscapes to walk about in: heightfields shaped by style, splat layers
(sand, grass, dirt, rock, snow) by height and slope, water, and the queries
a game needs. Needs numpy.

    from procibattle import landscape
    land = landscape.generate("hills", seed=3, size=64, cell=2.0)
    y = land.height_at(10.0, -4.5)              # ground height under a point
    pos, nor, uv, weights, idx = land.arrays()  # one grid for a GL mesh (uv 0..1 over the land)
    img = land.texture(px=8)                    # the splat layers blended from wilds tiles
    m = land.model()                            # a Model in the "wilds" atlas, water included

World space is metres, +Y up, centred on the origin: the land spans
-size*cell/2 .. +size*cell/2 in X and Z. heights has (size + 1) x (size + 1)
vertices indexed [z, x]. Two ways to draw it:

  arrays() + texture()  smooth blending: one texture stretched over the
                        land (uv), or the per-vertex layer weights to splat
                        your own tiling textures in a shader
  model()               flat-shaded triangles, each in the material of its
                        main layer, tiling from the wilds atlas like every
                        other kit (any exporter or renderer takes it)
"""

import math

import numpy as np

from .mesh import Mesh, Model, uv_density
from .noise import fbm, rng_for
from .terrain import _fill, _flow

LAYERS = ["sand", "grass", "dirt", "rock", "snow"]

# the wilds-atlas material of each layer, per palette
PALETTES = {
    "temperate": {"sand": "sand", "grass": "grass", "dirt": "dirt", "rock": "rock", "snow": "snow"},
    "autumn": {"sand": "sand", "grass": "forest_floor", "dirt": "dirt", "rock": "rock", "snow": "snow"},
    "desert": {"sand": "sand", "grass": "dry_grass", "dirt": "red_sand", "rock": "red_rock", "snow": "sandstone"},
    "swamp": {"sand": "mud", "grass": "moss", "dirt": "mud", "rock": "moss_stone", "snow": "grass"},
    "arctic": {"sand": "gravel", "grass": "lichen", "dirt": "gravel", "rock": "rock", "snow": "snow"},
    "dunes": {"sand": "sand", "grass": "dune", "dirt": "red_sand", "rock": "dune", "snow": "sandstone"},
}

#  relief: metres from the lowest to the highest point; water: the share of the land
#  under water (None: dry); snow: the share of the land below the snowline (None: none)
STYLES = {
    "plains": dict(relief=5.0, water=0.08, snow=None, shape="rolling", period=2, palette="temperate"),
    "hills": dict(relief=16.0, water=0.1, snow=None, shape="rolling", period=3, palette="temperate", erode=3),
    "mountains": dict(relief=34.0, water=0.05, snow=0.7, shape="ridged", period=2, palette="temperate", erode=4),
    "island": dict(relief=18.0, water=0.45, snow=None, shape="island", period=3, palette="temperate", erode=2),
    "canyon": dict(relief=26.0, water=0.04, snow=None, shape="canyon", period=2, palette="desert"),
    "dunes": dict(relief=5.0, water=None, snow=None, shape="dunes", period=2, palette="dunes"),
    "swamp": dict(relief=3.0, water=0.4, snow=None, shape="rolling", period=4, palette="swamp"),
    "tundra": dict(relief=10.0, water=0.12, snow=0.5, shape="rolling", period=3, palette="arctic", erode=2),
}
TILE_M = 4.0  # metres a material tile spans on the ground
WALK_SLOPE = 0.6  # rise over run (about 31 degrees): steeper is a cliff


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _wrap(a):
    """An n x n tileable field as n+1 x n+1 vertices (the last row and column repeat the first)."""
    return np.pad(a, ((0, 1), (0, 1)), mode="wrap")


def _norm(a):
    return (a - a.min()) / (a.max() - a.min() + 1e-12)


def _shape(shape, n, rng, period):
    """Heights 0..1 on an (n+1) x (n+1) grid."""
    base = _wrap(fbm(n, rng, period, 6))
    z, x = np.mgrid[0:n + 1, 0:n + 1] / n * 2.0 - 1.0
    if shape == "rolling":
        return _norm(base) ** 1.3
    if shape == "ridged":
        ridges = 1.0 - np.abs(_norm(_wrap(fbm(n, rng, period, 6))) * 2.0 - 1.0)
        return _norm(0.3 * _norm(base) + 0.7 * ridges ** 2) ** 1.5
    if shape == "island":
        wobble = _wrap(fbm(n, rng, 3, 3))
        d = np.sqrt(x * x + z * z) * (0.8 + 0.4 * wobble)
        return _norm(0.45 * base + 0.8 * (1.0 - _smooth(0.0, 1.0, d)))
    if shape == "canyon":  # terraced mesas cut by a winding gorge
        mesa = _norm(base)
        steps = 4.0
        k = mesa * steps
        terr = (np.floor(k) + _smooth(0.75, 1.0, k - np.floor(k))) / steps
        a = rng.uniform(0.0, math.pi)
        along = x * math.cos(a) + z * math.sin(a)
        across = -x * math.sin(a) + z * math.cos(a) + 0.25 * np.sin(along * 4.0 + rng.uniform(0, 6.3))
        gorge = 1.0 - _smooth(0.06, 0.22, np.abs(across))
        return _norm(0.35 + 0.65 * terr - 0.75 * gorge)
    if shape == "dunes":  # crests across the wind, bent by noise
        a = rng.uniform(0.0, math.pi)
        warp = _wrap(fbm(n, rng, 2, 4))
        u = (x * math.cos(a) + z * math.sin(a)) * 6.0 + warp * 4.0
        crest = np.abs(np.sin(u * math.pi / 2.0)) ** 0.7
        return _norm(0.7 * crest + 0.3 * base)
    raise ValueError(f"unknown shape {shape!r}")


def _erode(h, rng, iterations):
    """Streams cut valleys where water gathers; steep cells shed material to their neighbours."""
    n = h.shape[0] - 1
    for _ in range(iterations):
        acc, _ = _flow(_fill(h))
        gz, gx = np.gradient(h)
        slope = np.sqrt(gx * gx + gz * gz) * n
        carve = np.minimum(np.sqrt(acc) / n, 0.5) * np.minimum(slope, 2.0)
        h = h - 0.02 * carve * (1.0 + 0.3 * rng.random(h.shape))
        for _ in range(3):
            p = np.pad(h, 1, mode="edge")
            avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4.0
            excess = np.clip(h - avg - 0.6 / n, 0.0, None)
            q = np.pad(excess, 1, mode="edge")
            h = h - excess * 0.5 + (q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:]) / 8.0
    return _norm(h)


class Landscape:
    """A generated landscape (see the module docstring)."""

    def __init__(self, heights, cell, water, snow, palette, seed=0, style="custom"):
        self.heights = np.asarray(heights, dtype=float)
        self.n = self.heights.shape[0] - 1
        self.cell = float(cell)
        self.water = water  # metres, or None
        self.snow = snow    # snowline in metres, or None
        self.palette = palette
        self.seed, self.style = seed, style
        self.extent = self.n * self.cell
        self.half = self.extent / 2.0
        self.weights = self._layers()

    # ---- queries

    def _grid(self, x, z):
        gx = np.clip((np.asarray(x, dtype=float) + self.half) / self.cell, 0.0, self.n - 1e-9)
        gz = np.clip((np.asarray(z, dtype=float) + self.half) / self.cell, 0.0, self.n - 1e-9)
        return gx, gz

    def height_at(self, x, z):
        """Ground height (metres) under world (x, z), bilinear between vertices; arrays work too."""
        gx, gz = self._grid(x, z)
        i, j = gx.astype(int), gz.astype(int)
        fx, fz = gx - i, gz - j
        h = self.heights
        top = h[j, i] * (1 - fx) + h[j, i + 1] * fx
        bottom = h[j + 1, i] * (1 - fx) + h[j + 1, i + 1] * fx
        out = top * (1 - fz) + bottom * fz
        return float(out) if out.ndim == 0 else out

    def normal_at(self, x, z):
        e = self.cell * 0.5
        dx = (self.height_at(x + e, z) - self.height_at(x - e, z)) / (2 * e)
        dz = (self.height_at(x, z + e) - self.height_at(x, z - e)) / (2 * e)
        n = np.array([-dx, 1.0, -dz])
        return tuple(n / np.linalg.norm(n))

    def slope(self):
        """Rise over run at every vertex."""
        gz, gx = np.gradient(self.heights, self.cell)
        return np.sqrt(gx * gx + gz * gz)

    def walkable(self, max_slope=WALK_SLOPE, max_depth=0.4):
        """Cells (n x n, [z, x]) a walker can stand on: gentle enough and not under deep water."""
        s = self.slope()
        cell_s = np.maximum.reduce([s[:-1, :-1], s[1:, :-1], s[:-1, 1:], s[1:, 1:]])
        ok = cell_s <= max_slope
        if self.water is not None:
            h = self.heights
            mean = (h[:-1, :-1] + h[1:, :-1] + h[:-1, 1:] + h[1:, 1:]) / 4.0
            ok &= mean >= self.water - max_depth
        return ok

    def to_world(self, i, j):
        """World (x, z) of grid vertex (i, j) = (column, row)."""
        return i * self.cell - self.half, j * self.cell - self.half

    def scatter(self, count, layer="grass", spacing=3.0, seed=0, min_weight=0.6, max_slope=None):
        """Up to `count` points (x, y, z) where `layer` dominates, the ground is dry and
        no steeper than max_slope (default 0.35, any for rock), at least `spacing`
        metres apart: places for trees, boulders or spawns."""
        rng = rng_for("landscape-scatter", self.seed, layer, seed)
        w = self.weights[..., LAYERS.index(layer)]
        if max_slope is None:
            max_slope = math.inf if layer == "rock" else 0.35
        ok = (w >= min_weight) & (self.slope() <= max_slope)
        if self.water is not None:
            ok &= self.heights > self.water + 0.3
        js, is_ = np.nonzero(ok)
        out = []
        for k in rng.permutation(len(js)):
            x, z = self.to_world(is_[k] + rng.uniform(-0.45, 0.45), js[k] + rng.uniform(-0.45, 0.45))
            if all((x - p[0]) ** 2 + (z - p[2]) ** 2 >= spacing * spacing for p in out):
                out.append((x, self.height_at(x, z), z))
                if len(out) >= count:
                    break
        return out

    # ---- splat layers

    def _layers(self):
        h, s = self.heights, self.slope()
        rng = rng_for("landscape-layers", self.seed, self.style)
        patches = _wrap(fbm(self.n, rng, 4, 4))
        rock = _smooth(0.45, 0.85, s)
        if self.snow is None:
            snow = np.zeros_like(h)
        else:
            snow = _smooth(self.snow - 1.0, self.snow + 1.0, h + 2.0 * (patches - 0.5)) * (1.0 - rock * 0.6)
        if self.water is None:
            sand = np.zeros_like(h)
        else:
            beach = 0.2 + 0.05 * (h.max() - h.min())  # metres of shore above the water
            sand = 1.0 - _smooth(self.water + 0.5 * beach, self.water + beach, h)
        dirt = _smooth(0.58, 0.72, patches) * 0.8 + _smooth(0.22, 0.42, s) * 0.5
        w = np.stack([sand, np.zeros_like(h), dirt, rock, snow], -1)
        w[..., 1:3] *= (1.0 - np.clip(w[..., [0, 3, 4]].sum(-1, keepdims=True), 0, 1))
        w[..., 1] = np.clip(1.0 - w.sum(-1), 0.0, 1.0)
        return w / w.sum(-1, keepdims=True)

    def material(self, layer):
        return PALETTES[self.palette][layer]

    # ---- output

    def arrays(self):
        """(positions, normals, uvs, weights, indices) of one grid mesh, float32 / uint32:
        uv runs 0..1 over the land (for texture()), weights are the five layers per vertex."""
        n = self.n
        j, i = np.mgrid[0:n + 1, 0:n + 1]
        x, z = self.to_world(i, j)
        pos = np.stack([x, self.heights, z], -1).reshape(-1, 3)
        gz, gx = np.gradient(self.heights, self.cell)
        nor = np.stack([-gx, np.ones_like(gx), -gz], -1)
        nor /= np.linalg.norm(nor, axis=-1, keepdims=True)
        uv = np.stack([i / n, j / n], -1).reshape(-1, 2)
        a = (j[:-1, :-1] * (n + 1) + i[:-1, :-1]).reshape(-1)
        b, c, d = a + 1, a + n + 1, a + n + 2
        idx = np.concatenate([np.stack([a, c, b], -1), np.stack([b, c, d], -1)])
        return (pos.astype(np.float32), nor.reshape(-1, 3).astype(np.float32), uv.astype(np.float32),
                self.weights.reshape(-1, len(LAYERS)).astype(np.float32), idx.astype(np.uint32))

    def texture(self, px=8, tile=64, style="textured"):
        """The layers blended into one RGB image (n*px square) from the wilds atlas tiles,
        each tile spanning TILE_M metres, with a little hillshading."""
        from . import texgen
        tiles = texgen.layout_tiles("wilds", tile=tile, seed=self.seed)
        size = self.n * px
        g = (np.arange(size) + 0.5) / px  # grid coordinates of each pixel
        gi = np.minimum(g.astype(int), self.n - 1)
        f = g - gi
        w = self.weights
        fz, fx = f[:, None, None], f[None, :, None]
        J, I = gi[:, None], gi[None, :]
        weights = (w[J, I] * (1 - fx) * (1 - fz) + w[J, I + 1] * fx * (1 - fz) + w[J + 1, I] * (1 - fx) * fz
                   + w[J + 1, I + 1] * fx * fz)
        rng = rng_for("landscape-texture", self.seed)
        weights = weights * (0.75 + 0.5 * fbm(size, rng, 16, 3))[..., None]  # ragged edges between layers
        weights /= weights.sum(-1, keepdims=True)
        # box-filter each tile down to the pixels it covers here, so it does not shimmer
        tp = int(np.clip(2 ** round(math.log2(max(TILE_M / self.cell * px, 1.0))), 1, tile))
        ty = (g * self.cell / TILE_M * tp).astype(int) % tp
        out = np.zeros((size, size, 3))
        for k, layer in enumerate(LAYERS):
            img = tiles[self.material(layer)]
            if style == "flat":
                img = np.broadcast_to(img.reshape(-1, 3).mean(0), img.shape)
            small = img.reshape(tp, tile // tp, tp, tile // tp, 3).mean((1, 3))
            out += small[ty[:, None], ty[None, :]] * weights[..., k:k + 1]
        nx, _, nz = self.normal_field(size)
        shade = np.clip(0.85 + 0.35 * (-nx * 0.6 - nz * 0.4), 0.6, 1.15)  # light from the north-west
        return np.clip(out * shade[..., None], 0, 255).astype(np.uint8)

    def normal_field(self, size):
        """The ground normal resampled to size x size (x, y, z components)."""
        gz, gx = np.gradient(self.heights, self.cell)
        idx = np.minimum((np.arange(size) + 0.5) * (self.n + 1) / size, self.n).astype(int)
        gx, gz = gx[idx][:, idx], gz[idx][:, idx]
        ln = np.sqrt(gx * gx + gz * gz + 1.0)
        return -gx / ln, 1.0 / ln, -gz / ln

    def model(self, chunks=4, water=True):
        """Flat-shaded triangles in the wilds atlas: chunks x chunks parts, each triangle
        in its main layer's material, and a "water" part at the water level."""
        m = Model(f"landscape_{self.style}_{self.seed}",
                  {"atlas": "wilds", "kind": "terrain", "style": self.style, "cell": self.cell,
                   "water": self.water, "extent": self.extent})
        n, h, w = self.n, self.heights, self.weights
        step = max(1, math.ceil(n / chunks))
        with uv_density(TILE_M):
            for cj in range(0, n, step):
                for ci in range(0, n, step):
                    mesh = Mesh()
                    for j in range(cj, min(cj + step, n)):
                        for i in range(ci, min(ci + step, n)):
                            corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                            p = [(*self.to_world(a, b),) for a, b in corners]
                            pts = [(x, h[b, a], z) for (x, z), (a, b) in zip(p, corners)]
                            for tri, verts in (((0, 3, 1), (corners[0], corners[3], corners[1])),
                                               ((1, 3, 2), (corners[1], corners[3], corners[2]))):
                                lay = LAYERS[int(np.argmax(sum(w[b, a] for a, b in verts)))]
                                mesh.poly([pts[k] for k in tri], self.material(lay), outward=(0.0, -1e6, 0.0))
                    m.add(f"chunk_{ci // step}_{cj // step}", mesh)
            if water and self.water is not None:
                m.add("water", self.water_mesh())
        return m

    def water_mesh(self, margin=1):
        """Flat quads at the water level over every cell that dips below it (and `margin` cells around)."""
        h = self.heights
        low = np.minimum.reduce([h[:-1, :-1], h[1:, :-1], h[:-1, 1:], h[1:, 1:]]) < self.water
        for _ in range(margin):
            p = np.pad(low, 1)
            low = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
        mesh = Mesh()
        y = self.water
        for j, i in zip(*np.nonzero(low)):
            (x0, z0), (x1, z1) = self.to_world(i, j), self.to_world(i + 1, j + 1)
            mesh.poly([(x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)], "water", outward=(0.0, -1e6, 0.0))
        return mesh


def generate(style="hills", seed=0, size=64, cell=2.0, relief=None, water="default", palette=None):
    """A Landscape of `size` x `size` cells of `cell` metres in a STYLES style.
    relief overrides the height range (metres); water the share of the land under
    water (None: dry); palette the materials (PALETTES)."""
    spec = STYLES[style]
    rng = rng_for("landscape", style, seed)
    h = _shape(spec["shape"], size, rng, spec["period"])
    if spec.get("erode"):
        h = _erode(h, rng, spec["erode"])
    h = h * (spec["relief"] if relief is None else relief)
    share = spec["water"] if water == "default" else water
    level = None if share is None else float(np.quantile(h, share))
    snow = None if spec["snow"] is None else float(np.quantile(h, spec["snow"]))
    return Landscape(h, cell, level, snow, palette or spec["palette"], seed, style)


def _waves(size, frames, seed, count=10):
    """Water heights (frames x size x size): travelling waves that tile in space and loop in time."""
    rng = rng_for("landscape-water", seed)
    g = np.arange(size) / size * 2.0 * math.pi
    z, x = np.meshgrid(g, g, indexing="ij")
    out = np.zeros((frames, size, size))
    for _ in range(count):
        kx, kz = int(rng.integers(-6, 7)), int(rng.integers(-6, 7))
        if kx == 0 and kz == 0:
            kx = 1
        k = math.hypot(kx, kz)
        cycles = max(1, round(math.sqrt(k)))  # longer waves move slower, like deep water
        phase = rng.uniform(0.0, 2.0 * math.pi)
        for f in range(frames):
            out[f] += np.sin(kx * x + kz * z + phase + 2.0 * math.pi * cycles * f / frames) / k
    return out


def water_frames(size=128, frames=16, seed=0, colour=(36, 86, 132), alpha=200, normals=False):
    """A looping, tileable water surface: a list of `frames` RGBA images (uint8) with
    glints on the wave faces, or with normals=True the matching tangent-space normal
    maps (RGB, +Z up out of the surface) for a shader."""
    h = _waves(size, frames, seed)
    gx = (np.roll(h, -1, 2) - np.roll(h, 1, 2)) * size / 40.0  # central differences that wrap
    gz = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * size / 40.0
    ln = np.sqrt(gx * gx + gz * gz + 1.0)
    nx, ny, nz = -gx / ln, -gz / ln, 1.0 / ln  # tangent space: x across, y down the image, z out
    if normals:
        n = np.stack([nx, ny, nz], -1)
        return [((v * 0.5 + 0.5) * 255.0).round().astype(np.uint8) for v in n]
    half = np.array([0.35, -0.45, 0.82])
    half /= np.linalg.norm(half)
    spec = np.clip(nx * half[0] + ny * half[1] + nz * half[2], 0.0, 1.0) ** 24
    crest = np.clip((h - h.mean()) / (h.std() * 3.0), 0.0, 1.0)
    base = np.array(colour, dtype=float)
    col = base * (0.85 + 0.3 * crest)[..., None] + (255.0 - base) * (0.8 * spec + 0.15 * crest ** 2)[..., None]
    a = np.clip(alpha + 55.0 * spec, 0, 255)
    return [np.dstack([np.clip(c, 0, 255), a_]).astype(np.uint8) for c, a_ in zip(col, a)]
