"""Terrain tilesets for 2D maps, top-down and isometric, with corner-based
autotile transitions (Wang corner sets). Needs numpy.

Each terrain gets 16 transition tiles (one per combination of its four
corners: which corners belong to the terrain) drawn with transparency, plus
two extra full tiles with small details for variety. Maps are drawn as one
layer per terrain, lowest first (water, shallows, sand, ... snow): each layer
paints its terrain over the ones below with soft, organic edges, and the
edges match between neighbouring tiles.

    ts = tiles.tileset(size=32, view="topdown")      # or view="iso" (64 x 32 diamonds)
    layers = tiles.map_layers(game_map, ts)          # from terrain.generate()
    # layers: [{"terrain": "sand", "data": [[tile_id or -1, ...], ...]}, ...]

Tile ids: id = row * COLUMNS + column, where row is the terrain's index in
the tileset and column is the corner mask (NW=1, NE=2, SE=4, SW=8), or 16/17
for the detailed full variants. Column 0 (no corners) is left empty.
"""

import math

import numpy as np

from .noise import rng_for, value_noise

ORDER = ["water", "shallows", "sand", "mud", "dirt", "grass", "forest", "rock", "snow"]  # lowest first
COLUMNS = 18
NW, NE, SE, SW = 1, 2, 4, 8


def terrain_texture(name, size, seed=0):
    """A seamless RGB texture for a terrain type, as the map colour map uses it."""
    from .terrain import TEXTURE_FOR
    from .texgen import world_texture

    tex = world_texture(TEXTURE_FOR[name], size, seed).astype(float)
    if name == "forest":
        tex *= np.array([0.62, 0.8, 0.6])
    elif name == "water":
        tex = tex * 0.3 + np.array([30, 66, 104]) * 0.7
    elif name == "shallows":
        tex = tex * 0.3 + np.array([70, 130, 150]) * 0.7
    return np.clip(tex, 0, 255)


def _smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def corner_mask(bits, size, noise, softness=None):
    """Alpha (0..1) for a tile whose corners in `bits` (NW|NE|SE|SW) belong to the
    terrain. `noise` is a periodic size x size field in -1..1 shared by all tiles,
    so edges meet up between neighbours."""
    if bits in (0, 15):         # wholly out or in: no soft edge inside a full tile, at any size
        return np.full((size, size), float(bits == 15))
    c = [(bits >> i) & 1 for i in range(4)]  # NW, NE, SE, SW
    t = (np.arange(size) + 0.5) / size
    s, u = np.meshgrid(t, t)  # s: west->east, u: north->south
    f = (c[0] * (1 - s) * (1 - u) + c[1] * s * (1 - u) + c[2] * s * u + c[3] * (1 - s) * u)
    soft = softness if softness is not None else 1.5 / size
    return _smoothstep(0.5 - soft * 4, 0.5 + soft * 4, f + noise * 0.22)


def _details(tex, name, rng, margin):
    """Small decorations kept away from the edges, for the variant full tiles."""
    out = tex.copy()
    n = tex.shape[0]
    count = {"grass": 9, "forest": 7, "sand": 4, "dirt": 6, "rock": 5, "snow": 4, "mud": 5}.get(name, 0)
    colours = {"grass": [(62, 96, 40), (150, 160, 70), (210, 200, 90)], "forest": [(36, 64, 30), (70, 90, 40)],
               "sand": [(150, 130, 96), (230, 214, 170)], "dirt": [(90, 70, 50), (140, 120, 96)],
               "rock": [(90, 88, 84), (150, 146, 140)], "snow": [(200, 210, 222), (250, 252, 255)],
               "mud": [(60, 48, 34), (110, 92, 70)]}.get(name, [])
    yy, xx = np.mgrid[0:n, 0:n]
    for _ in range(count):
        r = rng.uniform(0.6, 1.8) * n / 32
        cx, cy = rng.uniform(margin + r, n - margin - r, 2)
        m = ((xx - cx) ** 2 + ((yy - cy) * 1.3) ** 2) < r * r
        out[m] = out[m] * 0.4 + np.array(colours[rng.integers(len(colours))]) * 0.6
    return out


def to_iso(tile_rgba, width):
    """Warp a square tile onto a 2:1 diamond `width` pixels wide (Tiled's
    isometric layout: the tile's north-west corner at the top of the diamond)."""
    src = tile_rgba.astype(float)
    n = src.shape[0]
    h = width // 2
    y, x = np.mgrid[0:h, 0:width] + 0.5
    xp = (x - width / 2) / (width / 2)
    yp = y / (h / 2)
    s = (xp + yp) / 2  # east
    u = (yp - xp) / 2  # south
    fx = np.clip(s * n - 0.5, 0, n - 1)
    fy = np.clip(u * n - 0.5, 0, n - 1)
    x0, y0 = np.floor(fx).astype(int), np.floor(fy).astype(int)
    x1, y1 = np.minimum(x0 + 1, n - 1), np.minimum(y0 + 1, n - 1)
    ax, ay = (fx - x0)[..., None], (fy - y0)[..., None]
    out = (src[y0, x0] * (1 - ax) * (1 - ay) + src[y0, x1] * ax * (1 - ay)
           + src[y1, x0] * (1 - ax) * ay + src[y1, x1] * ax * ay)
    # anti-aliased diamond edge
    edge = np.minimum.reduce([s, 1 - s, u, 1 - u]) * width / 2
    out[..., 3] *= edge > -0.5  # hard edge, half a pixel generous: neighbours overlap instead of leaving seams
    return np.clip(out, 0, 255).astype(np.uint8)


def tileset(size=32, view="topdown", terrains=None, seed=0):
    """Build a terrain tileset. size: tile width in pixels (iso tiles are size x size/2,
    drawn from size x size square tiles). Returns a dict with "image" (RGBA),
    "tile_width", "tile_height", "columns", "terrains" (row order), "view" and "seed"."""
    terrains = terrains or ORDER
    unknown = [t for t in terrains if t not in ORDER]
    if unknown:
        raise ValueError(f"unknown terrains {unknown}: use some of {ORDER}")
    terrains = [t for t in ORDER if t in terrains]  # keep the layering order
    src = size if view == "topdown" else size  # square source resolution
    tw, th = (size, size) if view == "topdown" else (size, size // 2)
    rng = rng_for("tiles", seed)
    noise = (value_noise(src, 3, rng) * 0.6 + value_noise(src, 6, rng) * 0.4) * 2 - 1
    img = np.zeros((len(terrains) * th, COLUMNS * tw, 4), np.uint8)
    for row, name in enumerate(terrains):
        tex = terrain_texture(name, src, seed)
        drng = rng_for("tile-details", name, seed)
        for col in range(COLUMNS):
            if col == 0:
                continue
            if col < 16:
                alpha = corner_mask(col, src, noise)
                rgb = tex
            else:
                alpha = np.ones((src, src))
                rgb = _details(tex, name, drng, max(2, src // 10))
            sq = np.dstack([rgb, alpha * 255]).astype(np.uint8)
            tile = sq if view == "topdown" else to_iso(sq, tw)
            img[row * th:(row + 1) * th, col * tw:(col + 1) * tw] = tile
    return {"image": img, "tile_width": tw, "tile_height": th, "columns": COLUMNS, "terrains": terrains,
            "view": view, "seed": seed, "corner_bits": {"nw": NW, "ne": NE, "se": SE, "sw": SW}}


def tile_id(ts, terrain, column):
    return ts["terrains"].index(terrain) * COLUMNS + column


def corner_grid(types, names):
    """Terrain rank at every cell corner ((n+1) x (n+1)): the most common of the
    up to four cells touching it, ties going to the higher terrain."""
    from .terrain import TYPES

    rank_of_type = np.array([names.index(t) if t in names else 0 for t in TYPES])
    ranks = rank_of_type[types]
    h, w = ranks.shape
    pad = np.pad(ranks, 1, mode="edge")
    quads = np.stack([pad[:-1, :-1], pad[:-1, 1:], pad[1:, :-1], pad[1:, 1:]], -1)  # (h+1, w+1, 4)
    k = len(names)
    counts = np.stack([(quads == r).sum(-1) for r in range(k)], -1).astype(float)
    counts += np.arange(k) * 0.01  # tie-break upwards
    return counts.argmax(-1)


def map_layers(game_map, ts, variety=0.15, seed=0):
    """Turn a terrain.Map into tile layers for this tileset, lowest terrain
    first. Cells hidden under a fully opaque higher layer are left empty (-1)."""
    names = ts["terrains"]
    corners = corner_grid(game_map.types, names)
    nw, ne, se, sw = corners[:-1, :-1], corners[:-1, 1:], corners[1:, 1:], corners[1:, :-1]
    rng = np.random.default_rng(seed)
    layers = []
    present = sorted(set(np.unique(corners).tolist()))
    for i, r in enumerate(present):
        bits = (nw >= r) * NW + (ne >= r) * NE + (se >= r) * SE + (sw >= r) * SW
        if i == 0:
            bits = np.full_like(bits, 15)
        if i + 1 < len(present):  # hidden if the next layer up covers the whole cell
            nxt = present[i + 1]
            covered = (nw >= nxt) & (ne >= nxt) & (se >= nxt) & (sw >= nxt)
            bits = np.where(covered, 0, bits)
        cols = bits.copy()
        full = bits == 15
        roll = rng.random(bits.shape)
        cols = np.where(full & (roll < variety), 16, cols)
        cols = np.where(full & (roll < variety / 2), 17, cols)
        data = np.where(bits == 0, -1, r * COLUMNS + cols)
        layers.append({"terrain": names[r], "data": data.astype(int).tolist()})
    return layers


def render_layers(layers, ts):
    """Compose map layers into one RGBA image (for previews, or a pre-baked map)."""
    tw, th = ts["tile_width"], ts["tile_height"]
    img = ts["image"]
    rows = len(layers[0]["data"])
    cols = len(layers[0]["data"][0])
    iso = ts["view"] == "iso"
    W = (cols + rows) * tw // 2 if iso else cols * tw
    H = (cols + rows) * th // 2 + th if iso else rows * th
    out = np.zeros((H, W, 4), float)
    for layer in layers:
        for y, row in enumerate(layer["data"]):
            for x, tid in enumerate(row):
                if tid < 0:
                    continue
                r, c = divmod(tid, COLUMNS)
                tile = img[r * th:(r + 1) * th, c * tw:(c + 1) * tw].astype(float)
                if iso:
                    px, py = (x - y) * tw // 2 + rows * tw // 2 - tw // 2, (x + y) * th // 2
                else:
                    px, py = x * tw, y * th
                a = tile[..., 3:4] / 255
                dst = out[py:py + th, px:px + tw]
                dst[..., :3] = dst[..., :3] * (1 - a) + tile[..., :3] * a
                dst[..., 3:4] = a + dst[..., 3:4] * (1 - a)
    out[..., 3] *= 255
    return np.clip(out, 0, 255).astype(np.uint8)


def iso_screen(x, y, tile_width, tile_height):
    """Screen pixel of the top corner of iso cell (x, y), relative to the map's (0, 0) cell."""
    return (x - y) * tile_width / 2, (x + y) * tile_height / 2


def ppm_for(ts):
    """Pixels per metre that makes sprites match this tileset (a cell is 4 m)."""
    return ts["tile_width"] / (4.0 * (math.sqrt(2) if ts["view"] == "iso" else 1.0))
