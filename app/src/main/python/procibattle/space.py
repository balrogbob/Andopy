"""Space from far off: skyboxes (stars, the galaxy's band, nebulae, distant
galaxies, a sun), planets seen from orbit and stars. Systems and galaxies are in
procibattle.galaxy; the models (planets, stars, asteroids, stations, warp gates)
in the space kit. Needs numpy.

    from procibattle import space
    sky = space.sky("nebula", seed=3)
    faces = sky.cubemap(512)            # {"px": HxWx3 uint8, ...} as procibattle.sky
    p = space.planet("terran", seed=7)
    img = p.texture(1024)               # 1024 x 512 equirectangular surface colour
    clouds = p.cloud_texture(1024)      # RGBA, alpha = cover (None without clouds)
    pos, nor, uv, idx = p.arrays(48)    # a UV sphere of radius 1 for that texture
    disc = p.render(256)                # the planet from space, lit, as RGBA
    p.biome_at(lat, lon)                # "forest", "ocean"... and what lies there (see SURFACES)

Directions are unit vectors, +Y up (a planet's north pole); longitude is
measured from +Z towards +X, so the texture's u runs east from -Z like
sky.panorama. Everything comes from 3D noise on the sphere, so nothing has a
seam or pinches at the poles.
"""

import math

import numpy as np

from .atlas import BIOME_COLOURS
from .noise import rng_for

# --------------------------------------------------------------------------- 3D noise


class Noise3:
    """Gradient (Perlin) noise in three dimensions, vectorised. noise() is about
    -1..1; fbm() and ridged() add octaves. Noise3.native: a quicker way to work out the same (perm, grad, p as
    float64, (..., 3)) -> values, or None to have it done here (Andopy has one: andopy_noise)."""
    native = None

    def __init__(self, seed=0):
        rng = rng_for("noise3", seed)
        self.perm = np.concatenate([rng.permutation(256)] * 2).astype(np.int64)
        g = rng.normal(size=(256, 3))
        self.grad = g / np.linalg.norm(g, axis=1, keepdims=True)

    def noise(self, p):
        p = np.asarray(p, dtype=float)
        if Noise3.native is not None:
            return Noise3.native(self.perm, self.grad, p)
        x, y, z = p[..., 0], p[..., 1], p[..., 2]
        xi, yi, zi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64), np.floor(z).astype(np.int64)
        xf, yf, zf = x - xi, y - yi, z - zi
        xi, yi, zi = xi & 255, yi & 255, zi & 255
        u, v, w = (t * t * t * (t * (t * 6 - 15) + 10) for t in (xf, yf, zf))
        perm, grad = self.perm, self.grad
        out = 0.0
        for dx in (0, 1):
            wx = u if dx else 1 - u
            px = perm[xi + dx]
            for dy in (0, 1):
                wy = v if dy else 1 - v
                py = perm[px + yi + dy]
                for dz in (0, 1):
                    wz = w if dz else 1 - w
                    g = grad[perm[py + zi + dz]]
                    d = g[..., 0] * (xf - dx) + g[..., 1] * (yf - dy) + g[..., 2] * (zf - dz)
                    out = out + wx * wy * wz * d
        return out * 1.15

    def fbm(self, p, octaves=5, lacunarity=2.0, gain=0.5):
        p = np.asarray(p, dtype=float)
        out, amp, total = 0.0, 1.0, 0.0
        for o in range(octaves):
            out = out + self.noise(p * lacunarity ** o + o * 17.31) * amp
            total += amp
            amp *= gain
        return out / total

    def ridged(self, p, octaves=4, lacunarity=2.0, gain=0.5):
        """0..1, high along thin ridges (cracks, mountain chains, filaments)."""
        p = np.asarray(p, dtype=float)
        out, amp, total = 0.0, 1.0, 0.0
        for o in range(octaves):
            out = out + (1.0 - np.abs(self.noise(p * lacunarity ** o + o * 31.7))) ** 2 * amp
            total += amp
            amp *= gain
        return out / total


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def fibonacci(n):
    """n directions spread evenly over the sphere."""
    k = np.arange(n) + 0.5
    y = 1.0 - 2.0 * k / n
    r = np.sqrt(1.0 - y * y)
    a = k * math.pi * (3.0 - math.sqrt(5.0))
    return np.stack([r * np.sin(a), y, r * np.cos(a)], -1)


def equirect_dirs(width):
    """Directions of an equirectangular image's pixels (width/2 x width x 3): u east from -Z, v down from north."""
    height = width // 2
    lon = ((np.arange(width) + 0.5) / width * 2.0 - 1.0) * math.pi
    lat = (0.5 - (np.arange(height) + 0.5) / height) * math.pi
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    return np.stack([np.cos(la) * np.sin(lo), np.sin(la), -np.cos(la) * np.cos(lo)], -1)


def lat_lon(d):
    """(latitude, longitude) in degrees of directions d."""
    d = np.asarray(d, dtype=float)
    return np.degrees(np.arcsin(np.clip(d[..., 1], -1, 1))), np.degrees(np.arctan2(d[..., 0], -d[..., 2]))


def direction(lat, lon):
    """The unit direction at latitude, longitude in degrees."""
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.sin(lo), np.sin(la), -np.cos(la) * np.cos(lo)], -1)


def blackbody(kelvin):
    """An approximate RGB (0..255) for a star's surface temperature."""
    t = np.clip(np.asarray(kelvin, dtype=float), 1000.0, 40000.0) / 100.0
    r = np.where(t <= 66, 255.0, 329.7 * np.maximum(t - 60, 1e-6) ** -0.1332)
    g = np.where(t <= 66, 99.47 * np.log(t) - 161.1, 288.1 * np.maximum(t - 60, 1e-6) ** -0.0755)
    b = np.where(t >= 66, 255.0, np.where(t <= 19, 0.0, 138.5 * np.log(np.maximum(t - 10, 1e-6)) - 305.0))
    return np.clip(np.stack([r, g, b], -1), 0.0, 255.0)


def _bilinear(img, u, v):
    """Sample an equirectangular image (H x W x C float) at u, v in 0..1 (u wraps)."""
    h, w = img.shape[:2]
    x, y = u * w - 0.5, np.clip(v * h - 0.5, 0, h - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    x0 %= w
    x1, y1 = (x0 + 1) % w, np.minimum(y0 + 1, h - 1)
    return ((img[y0, x0] * (1 - fx) + img[y0, x1] * fx) * (1 - fy)
            + (img[y1, x0] * (1 - fx) + img[y1, x1] * fx) * fy)


# --------------------------------------------------------------------------- skyboxes

#  stars: how many (1 = a dark country sky); band: the galaxy's glow; bulge: its core; dust: dark lanes
#  across the band; nebulae: (how many, strength); galaxies: distant ones; tint: the black between
SKY_PRESETS = {
    "deep": dict(stars=1.0, band=0.55, bulge=0.4, dust=0.5, nebulae=(1, 0.45), galaxies=5, tint=(2, 3, 8)),
    "nebula": dict(stars=0.9, band=0.4, bulge=0.3, dust=0.4, nebulae=(3, 1.0), galaxies=2, tint=(3, 3, 10)),
    "core": dict(stars=1.6, band=1.2, bulge=1.3, dust=0.9, nebulae=(1, 0.6), galaxies=0, tint=(5, 4, 6)),
    "void": dict(stars=0.25, band=0.08, bulge=0.05, dust=0.0, nebulae=(0, 0.0), galaxies=12, tint=(1, 1, 3)),
    "dust": dict(stars=0.8, band=0.6, bulge=0.5, dust=1.0, nebulae=(2, 0.7), galaxies=1, tint=(5, 3, 3),
                 palettes=["ember", "rust"]),
    "cluster": dict(stars=2.6, band=0.5, bulge=0.3, dust=0.3, nebulae=(1, 0.7), galaxies=1, tint=(2, 3, 9),
                    hot=True, palettes=["reflection"]),
}
SKY_KINDS = list(SKY_PRESETS)

# a nebula's glow (two colours, 0..255) and the dark of its dust
NEBULA_PALETTES = {
    "crimson": ((220, 50, 70), (255, 170, 90)),
    "teal": ((40, 190, 180), (120, 90, 230)),
    "magenta": ((220, 60, 200), (70, 90, 240)),
    "emerald": ((60, 210, 120), (40, 150, 230)),
    "ember": ((230, 110, 40), (150, 40, 90)),
    "rust": ((170, 80, 50), (90, 40, 30)),
    "reflection": ((80, 140, 255), (190, 220, 255)),
    "violet": ((150, 70, 230), (240, 90, 150)),
}


def _hash3(cell, salt):
    h = (cell[..., 0] * 73856093) ^ (cell[..., 1] * 19349663) ^ (cell[..., 2] * 83492791) ^ (salt * 2654435761)
    h = h & 0xFFFFFFFF
    h = ((h ^ (h >> 16)) * 0x45D9F3B) & 0xFFFFFFFF
    h = ((h ^ (h >> 16)) * 0x45D9F3B) & 0xFFFFFFFF
    return h ^ (h >> 16)


def _rand(h, k):
    """The k-th of a few 0..1 numbers drawn from hash h."""
    x = (h * (k * 2 + 1) + k * 0x9E3779B9) & 0xFFFFFFFF
    x = ((x ^ (x >> 15)) * 0x2C1B3C6D) & 0xFFFFFFFF
    x = ((x ^ (x >> 12)) * 0x297A2D39) & 0xFFFFFFFF
    return ((x ^ (x >> 15)) & 0xFFFFFF) / float(0xFFFFFF)


class SpaceSky:
    """Stars, the band of the galaxy, nebulae and distant galaxies around a point
    in space. See sky() for the arguments."""

    def __init__(self, preset="deep", seed=0, plane=None, core=None, sun=None, bright=(), nebulae=None):
        self.preset, self.seed = preset, seed
        self.p = dict(SKY_PRESETS[preset])
        rng = rng_for("space-sky", preset, seed)
        self.noise = Noise3(int(rng.integers(1 << 30)))
        self.salt = int(rng.integers(1 << 20))
        # the galaxy's plane (its normal) and the way to its core
        if plane is None:
            plane = _unit(np.array([rng.normal() * 0.5, 1.0, rng.normal() * 0.5]))
        self.plane = _unit(np.array(plane, dtype=float))
        if core is None:
            core = np.cross(self.plane, _unit(rng.normal(size=3)))
        core = np.array(core, dtype=float)
        core = core - self.plane * (core @ self.plane)
        self.core = _unit(core if np.linalg.norm(core) > 1e-6 else np.cross(self.plane, [1.0, 0.0, 0.0]))
        # the sun: (direction, colour 0..255, angular radius in degrees) or a kelvin temperature
        self.sun = None
        if sun is not None:
            d, col, size = sun if len(sun) == 3 else (*sun, 0.6)
            if np.isscalar(col):
                col = tuple(float(c) for c in blackbody(col))
            self.sun = (_unit(np.array(d, dtype=float)), np.array(col, dtype=float), math.radians(size))
        self.bright = [(_unit(np.array(d, dtype=float)), np.array(c, dtype=float), float(m)) for d, c, m in bright]
        count, strength = self.p["nebulae"] if nebulae is None else nebulae
        names = self.p.get("palettes") or list(NEBULA_PALETTES)
        self.nebulae = []
        for _ in range(int(count)):
            c = _unit(rng.normal(size=3))
            c = _unit(c - self.plane * (c @ self.plane) * 0.6)  # nebulae keep near the band
            pal = NEBULA_PALETTES[names[int(rng.integers(len(names)))]]
            self.nebulae.append(dict(centre=c, radius=float(rng.uniform(0.5, 1.0)), pal=pal,
                                     strength=float(strength * rng.uniform(0.7, 1.1)),
                                     offset=rng.uniform(-50, 50, 3), scale=float(rng.uniform(2.0, 3.5))))
        self.galaxies = []
        for _ in range(int(self.p["galaxies"])):
            c = _unit(rng.normal(size=3))
            a = _unit(np.cross(c, rng.normal(size=3)))
            b = np.cross(c, a)
            self.galaxies.append(dict(centre=c, a=a, b=b, size=float(rng.uniform(0.01, 0.035)),
                                      flat=float(rng.uniform(0.25, 0.9)),
                                      colour=np.array(rng.choice([(255, 236, 210), (220, 230, 255), (255, 214, 180)]),
                                                      dtype=float)))

    # ---- the parts

    def _band(self, d):
        g = d @ self.plane
        lat = np.exp(-(g / 0.14) ** 2)
        cosc = np.clip(d @ self.core, -1, 1)
        bulge = np.exp(-((np.arccos(cosc)) / 0.45) ** 2) * np.exp(-(g / 0.3) ** 2)
        weight = lat * self.p["band"] + bulge * self.p["bulge"]
        out = np.zeros(d.shape[:-1] + (3,))
        near = weight > 0.004
        if not near.any():
            return out, lat
        dn = d[near]
        cloud = 0.5 + self.noise.fbm(dn * 3.0, 5) * 1.6
        glow = np.clip(cloud, 0.0, 1.5) * weight[near]
        if self.p["dust"] > 0:
            lane = self.noise.ridged(dn * 4.0 + 9.0, 4)
            dark = _smooth(0.55, 0.85, lane) * np.exp(-((dn @ self.plane) / 0.06) ** 2) * self.p["dust"]
            glow = glow * (1.0 - np.clip(dark, 0, 0.92))
        warm = np.array([255.0, 226.0, 190.0])
        cool = np.array([180.0, 196.0, 240.0])
        t = np.clip(bulge[near] * 2.0, 0, 1)[:, None]
        out[near] = (cool + (warm - cool) * t) * glow[:, None] * 0.32
        return out, lat

    def _nebulae(self, d):
        out = np.zeros(d.shape[:-1] + (3,))
        for nb in self.nebulae:
            ang = np.arccos(np.clip(d @ nb["centre"], -1, 1))
            near = ang < nb["radius"] * 2.2
            if not near.any():
                continue
            dn = d[near]
            q = dn * nb["scale"] + nb["offset"]
            edge = self.noise.fbm(q * 0.7, 3) * 0.9
            fall = np.exp(-((ang[near] / nb["radius"]) * (1.0 - edge)) ** 2 * 2.5)
            gas = np.clip(self.noise.fbm(q, 5) * 2.2 + 0.45, 0, None) ** 1.6
            hue = _smooth(-0.25, 0.25, self.noise.fbm(q * 1.3 + 4.0, 3))[:, None]
            a, b = (np.array(c, dtype=float) for c in nb["pal"])
            col = a + (b - a) * hue
            fil = self.noise.ridged(q * 1.4 + 2.0, 3)
            dark = 1.0 - 0.5 * _smooth(0.7, 0.95, fil)
            out[near] += col * (gas * fall * dark * nb["strength"] * 0.9)[:, None]
        return out

    # cells: how many pixels apart; density; how wide (pixels); how bright
    _LAYERS = (3.0, 0.5, 0.55, 80.0), (9.0, 0.45, 0.75, 180.0), (30.0, 0.6, 1.1, 255.0)

    def _in_cells(self, cell, k, layer, lat=None):
        """The star in each of these cells: (whether there's one, the way to it, how bright it is, its colour)."""
        density, hot = self._LAYERS[layer][1], self.p.get("hot", False)
        h = _hash3(cell, self.salt * 7 + layer)
        jit = np.stack([_rand(h, 1), _rand(h, 2), _rand(h, 3)], -1) * 0.6 + 0.2
        c = _unit((cell + jit) / k)
        if lat is None:
            lat = np.exp(-((c @ self.plane) / 0.14) ** 2)
        dens = density * self.p["stars"] * (0.55 + 1.2 * lat) if layer < 2 else density * self.p["stars"] ** 0.5
        live = _rand(h, 0) < np.minimum(dens, 0.95)
        f = c * k - cell
        live &= np.all((f > 0.15) & (f < 0.85), -1)
        temp = 2800.0 + _rand(h, 5) ** (0.6 if hot else 1.6) * (26000.0 if hot else 12000.0)
        return live, c, _rand(h, 4) ** (2.5 if layer < 2 else 4.0), blackbody(temp)

    def points(self, width=1024, least=0.0):
        """The stars of panorama(width) themselves, to draw as sharp as the screen is: an n x 6 array of the way to
        each and its colour (0..255, dimmed by how bright it is), the brightest first. least: leaves out those whose
        colour's all below that. Draw them over panorama(width, stars=False)."""
        px, out = 2.0 * math.pi / width, []
        for layer, (cells, _, _, gain) in enumerate(self._LAYERS):
            k = 1.0 / (px * cells)
            n = int(math.ceil(k)) + 1
            g = np.arange(-n, n)
            yz = np.stack(np.meshgrid(g, g, indexing="ij"), -1).reshape(-1, 2)
            flat = ((yz + 0.5) ** 2).sum(-1)
            for x in g:                                  # those the sky goes through
                near = np.abs(np.sqrt(flat + (x + 0.5) ** 2) - k) < 0.88
                cell = np.concatenate([np.full((int(near.sum()), 1), x), yz[near]], 1).astype(np.int64)
                if len(cell):
                    live, c, mag, col = self._in_cells(cell, k, layer)
                    out.append(np.concatenate([c, col * (mag * gain / 255.0)[:, None]], 1)[live])
        out = np.concatenate(out)
        bright = out[:, 3:].max(1)
        out = out[np.argsort(-bright, kind="stable")]
        return out[:int((bright >= least).sum())].astype(np.float32)

    def _stars(self, d, lat, px):
        """Three layers of stars; each star is a soft dot some pixels across."""
        out = np.zeros(d.shape[:-1] + (3,))
        for layer, (cells, _, size, gain) in enumerate(self._LAYERS):
            k = 1.0 / (px * cells)
            live, c, mag, col = self._in_cells(np.floor(d * k).astype(np.int64), k, layer, lat)
            ang = np.linalg.norm(d - c, axis=-1)
            spot = np.exp(-(ang / (px * size * (0.6 + 0.8 * mag))) ** 2)
            out += col * (spot * mag * live * gain / 255.0)[..., None]
            if layer == 2:  # the brightest get a halo
                out += col * (np.exp(-(ang / (px * 5.0)) ** 2) * (mag > 0.6) * live * 0.25)[..., None]
        return out

    def _galaxies(self, d):
        out = np.zeros(d.shape[:-1] + (3,))
        for g in self.galaxies:
            near = (d @ g["centre"]) > math.cos(g["size"] * 4)
            if not near.any():
                continue
            dn = d[near]
            x, y = dn @ g["a"] / g["size"], dn @ g["b"] / (g["size"] * g["flat"])
            r2 = x * x + y * y
            out[near] += g["colour"] * (np.exp(-r2 * 1.5) * 0.35 + np.exp(-r2 * 25.0) * 0.6)[:, None]
        return out

    def _bright(self, d, px):
        out = np.zeros(d.shape[:-1] + (3,))
        for c, col, m in self.bright:
            ang = np.linalg.norm(d - c, axis=-1)
            out += col * (np.exp(-(ang / (px * 1.2)) ** 2) + np.exp(-(ang / (px * 6)) ** 2) * 0.2)[..., None] * m
        if self.sun is not None:
            c, col, r = self.sun
            r = max(r, px * 0.8)  # never narrower than a pixel
            ang = np.arccos(np.clip(d @ c, -1, 1))
            disc = _smooth(r * 1.05, r * 0.9, ang)
            glare = np.exp(-ang / (r * 3.0)) * 0.9 + np.exp(-ang / 0.25) * 0.25
            out += col * glare[..., None] + (np.array([255.0, 255.0, 250.0]) * 1.5 - col) * disc[..., None]
        return out

    def colour(self, d, px=None, stars=True):
        """Sky colour (float RGB 0..255) for unit directions d; px is a pixel's size in
        radians (stars are drawn a few pixels across); stars: whether to draw them (see points)."""
        d = _unit(d)
        px = px if px is not None else 0.003
        band, lat = self._band(d)
        out = np.array(self.p["tint"], dtype=float) + band + self._nebulae(d) + self._galaxies(d)
        out = out + (self._stars(d, lat, px) if stars else 0.0) + self._bright(d, px)
        return np.clip(out, 0.0, 255.0)

    # ---- output (as procibattle.sky)

    def face(self, name, size=256):
        from .sky import _FACES
        g = (np.arange(size) + 0.5) / size * 2.0 - 1.0
        t, s = np.meshgrid(g, g, indexing="ij")
        d = np.stack(_FACES[name](s, t), -1)
        return self.colour(d, 2.0 / size).astype(np.uint8)

    def cubemap(self, size=256):
        """The six faces, keyed px nx py ny pz nz (OpenGL order and orientation)."""
        from .sky import FACES
        return {name: self.face(name, size) for name in FACES}

    def panorama(self, width=1024, stars=True):
        """An equirectangular image, width x width/2, like sky.Sky.panorama."""
        return self.colour(equirect_dirs(width), 2.0 * math.pi / width, stars).astype(np.uint8)

    def lighting(self):
        """sun_dir (towards the light), sun_colour, sun_intensity, ambient, clear_colour
        (colours 0..1), as sky.Sky.lighting; without a sun the light is the band's core."""
        rng = rng_for("space-ambient", self.seed)
        d = _unit(rng.normal(size=(384, 3)))
        ambient = np.clip(self.colour(d, 0.01).mean(0) / 255.0 * 2.0 + 0.04, 0, 1)
        if self.sun is not None:
            to, col, strength = self.sun[0], self.sun[1] / 255.0, 1.0
        else:
            to, col, strength = self.core, np.array([0.8, 0.78, 0.75]), 0.25
        return {"sun_dir": tuple(float(v) for v in to), "sun_colour": tuple(round(float(v), 3) for v in col),
                "sun_intensity": strength, "ambient": tuple(round(float(v), 3) for v in ambient),
                "ground": tuple(round(float(v), 3) for v in ambient * 0.5), "fog": (0.0, 0.0, 0.0),
                "fog_density": 0.0, "clear_colour": tuple(round(v / 255.0, 3) for v in self.p["tint"])}


def sky(preset="deep", seed=0, plane=None, core=None, sun=None, bright=(), nebulae=None):
    """A SpaceSky from SKY_PRESETS (deep, nebula, core, void, dust, cluster).

    plane: the normal of the galaxy's disc (its band runs round the sky across it);
    core: the way to the galaxy's centre (the band bulges there); sun: (direction,
    colour or kelvin[, angular radius in degrees]) for a near star; bright: a list of
    (direction, colour, magnitude 0..1) for named neighbours; nebulae: (count,
    strength) instead of the preset's."""
    return SpaceSky(preset, seed, plane, core, sun, bright, nebulae)


# --------------------------------------------------------------------------- planets

# surface colour (0..255) of each biome; the names are also the space atlas's materials
BIOMES = list(BIOME_COLOURS)

# what a lander finds there: a landscape style, a region style (procibattle.region), hazard
SURFACES = {
    "deep_ocean": ("island", "coast", "water"), "ocean": ("island", "coast", "water"),
    "ice_sea": ("tundra", "arctic", "cold"), "shore": ("island", "coast", None),
    "grassland": ("plains", "temperate", None), "forest": ("hills", "temperate", None),
    "jungle": ("swamp", "swamp", None), "savanna": ("plains", "desert", None),
    "desert": ("dunes", "desert", "heat"), "tundra": ("tundra", "arctic", "cold"),
    "snow": ("mountains", "arctic", "cold"), "bare_rock": ("mountains", "highlands", None),
    "rust_dust": ("canyon", "rust", "thin_air"), "basalt": ("mountains", "volcanic", "heat"),
    "lava": ("canyon", "volcanic", "lava"), "toxic_sea": ("swamp", "toxic", "toxic"),
    "toxic_land": ("swamp", "toxic", "toxic"), "crystal": ("canyon", "crystal", None),
    "city_grid": ("plains", "temperate", None), "crater_dust": ("plains", "barren", "vacuum"),
}

#  sea: share under water (None: dry); relief: bumps on the low-poly model (share of the radius);
#  temp, moist: shifts to the climate; clouds: cover (0 none); atmo: the rim's colour (None: no air);
#  ice: |latitude| sine where the caps begin; craters: how many (per 100); ring: chance of rings
PLANET_KINDS = {
    "terran": dict(sea=0.62, relief=0.035, temp=0.0, moist=0.0, clouds=0.5, atmo=(110, 160, 255), ice=0.9,
                   craters=0, ring=0.04, radius=(5200, 7600), life=True),
    "ocean": dict(sea=0.9, relief=0.025, temp=0.05, moist=0.3, clouds=0.6, atmo=(100, 170, 255), ice=0.92,
                  craters=0, ring=0.04, radius=(4800, 8200), life=True),
    "jungle": dict(sea=0.35, relief=0.04, temp=0.25, moist=0.45, clouds=0.66, atmo=(110, 210, 170), ice=0.95,
                   craters=0, ring=0.05, radius=(4600, 7200), life=True),
    "desert": dict(sea=None, relief=0.04, temp=0.45, moist=-1.0, clouds=0.04, atmo=(236, 196, 140), ice=0.96,
                   craters=8, ring=0.06, radius=(3000, 6400)),
    "arid": dict(sea=None, relief=0.05, temp=0.1, moist=-1.0, clouds=0.0, atmo=(226, 156, 120), ice=0.86,
                 craters=30, ring=0.04, radius=(2400, 4200)),
    "ice": dict(sea=0.45, relief=0.03, temp=-0.9, moist=0.0, clouds=0.18, atmo=(190, 220, 255), ice=1.1,
                craters=12, ring=0.08, radius=(1800, 5200)),
    "tundra": dict(sea=0.35, relief=0.04, temp=-0.45, moist=-0.1, clouds=0.35, atmo=(160, 190, 240), ice=0.55,
                   craters=0, ring=0.05, radius=(3600, 6400)),
    "lava": dict(sea=None, relief=0.06, temp=1.0, moist=-1.0, clouds=0.22, atmo=(255, 120, 60), ice=1.1,
                 craters=6, ring=0.04, radius=(2400, 6000), glow=True),
    "toxic": dict(sea=0.45, relief=0.03, temp=0.6, moist=0.2, clouds=0.86, atmo=(200, 220, 80), ice=1.1,
                  craters=0, ring=0.06, radius=(4000, 7200)),
    "barren": dict(sea=None, relief=0.04, temp=-0.2, moist=-1.0, clouds=0.0, atmo=None, ice=1.1,
                   craters=90, ring=0.02, radius=(800, 3400)),
    "crystal": dict(sea=None, relief=0.07, temp=-0.3, moist=-1.0, clouds=0.0, atmo=(190, 140, 255), ice=0.9,
                    craters=20, ring=0.2, radius=(1600, 4200), glow=True),
    "city": dict(sea=0.3, relief=0.02, temp=0.0, moist=0.0, clouds=0.3, atmo=(150, 170, 230), ice=0.9,
                 craters=0, ring=0.15, radius=(5200, 7600), life=True),
    "gas_giant": dict(gas=True, clouds=0.0, atmo=(240, 220, 190), ring=0.45, radius=(40000, 80000),
                      palette=["gas_light", "gas_mid", "gas_dark", "gas_storm"]),
    "ice_giant": dict(gas=True, clouds=0.0, atmo=(170, 220, 255), ring=0.35, radius=(18000, 30000),
                      palette=["ice_giant_light", "ice_giant", "ice_giant_dark", "ice_giant_light"]),
}
PLANET_KINDS_LIST = list(PLANET_KINDS)
# procibattle.alien world themes a planet can have
THEMES = ["prehistoric", "furrian", "horror", "cybernetic", "robotic", "humanoid"]
RACES = ["furrian", "horror", "cybernetic", "robotic", "humanoid"]  # themes with intelligent folk, who have an era
ERAS = ["tribal", "modern", "scifi", "space"]  # how far a world's folk have come (procibattle.civ.ERAS)
TOWN_ERAS = {"tribal": None, "modern": "modern", "scifi": "cyber", "space": "cyber"}  # their towns' region era
# region styles (procibattle.region) a themed world's lush ground becomes
THEME_STYLES = {"prehistoric": {"temperate": "prehistoric", "swamp": "prehistoric", "coast": "prehistoric",
                                "highlands": "prehistoric"},
                "furrian": {},  # furrian worlds keep the ordinary styles: grassland, forest, hills
                "horror": {"temperate": "horror", "swamp": "horror", "coast": "horror", "highlands": "horror",
                           "autumn": "horror"},
                "cybernetic": {"temperate": "cybernetic", "swamp": "cybernetic", "coast": "cybernetic",
                               "highlands": "cybernetic", "autumn": "cybernetic", "desert": "rust"},
                "robotic": {"temperate": "robotic", "swamp": "robotic", "coast": "robotic", "highlands": "robotic",
                            "autumn": "robotic", "desert": "robotic", "tundra": "robotic"},
                "humanoid": {"temperate": "humanoid", "swamp": "humanoid", "coast": "humanoid",
                             "highlands": "humanoid", "autumn": "humanoid"}}
ROCKY = [k for k, v in PLANET_KINDS.items() if not v.get("gas")]


class Planet:
    """A planet from PLANET_KINDS; see planet()."""

    def __init__(self, kind="terran", seed=0, radius_km=None, rings=None, tilt=None, inhabited=None, name=None,
                 theme=None, era=None):
        if kind not in PLANET_KINDS:
            raise ValueError(f"unknown planet kind {kind!r}: use one of {PLANET_KINDS_LIST}")
        self.kind, self.seed = kind, seed
        k = self.k = PLANET_KINDS[kind]
        rng = rng_for("planet", kind, seed)
        self.noise = Noise3(int(rng.integers(1 << 30)))
        self.gas = bool(k.get("gas"))
        self.radius_km = float(radius_km if radius_km is not None else rng.uniform(*k["radius"]))
        self.tilt = float(tilt if tilt is not None else abs(rng.normal(0, 14)) * rng.choice([-1, 1]))
        self.day_hours = float(rng.uniform(9, 40) if self.gas else rng.uniform(16, 60))
        if rings is None:
            rings = bool(rng.random() < k["ring"])
        self.rings = None
        if rings:
            inner = float(rng.uniform(1.25, 1.6))
            self.rings = dict(inner=inner, outer=float(inner + rng.uniform(0.5, 1.2)),
                              colour=tuple(int(c) for c in rng.choice([(206, 190, 160), (190, 196, 206),
                                                                       (170, 150, 130), (214, 206, 190)])),
                              seed=int(rng.integers(1 << 30)))
        self.inhabited = bool(k.get("life") and rng.random() < 0.6) if inhabited is None else bool(inhabited)
        if kind == "city":
            self.inhabited = True
        if theme is None:  # a world with life and no cities is often an alien theme (procibattle.alien)
            wild = k.get("life") and not self.inhabited and kind != "city"
            roll = rng_for("planet-theme", kind, seed).random()
            theme = (None if not wild else "prehistoric" if roll < 0.45 else "furrian" if roll < 0.75
                     else "horror" if roll < 0.88 else "cybernetic" if roll < 0.95
                     else "robotic" if roll < 0.98 else "humanoid" if roll < 0.995 else None)
            if theme is None and self.inhabited and k.get("life") and kind != "city":
                race = rng_for("planet-race", kind, seed)  # or the people living there are folk (procibattle.civ)
                if race.random() < 0.4:
                    theme = RACES[int(race.integers(len(RACES)))]
                    era = era or ["modern", "scifi", "space"][int(race.integers(3))]
        elif theme not in THEMES:
            raise ValueError(f"unknown theme {theme!r}: use one of {THEMES}")
        if theme in RACES:
            era = era or ("modern" if self.inhabited else "tribal")
            if era not in ERAS:
                raise ValueError(f"unknown era {era!r}: use one of {ERAS}")
        else:
            era = None
        self.theme = theme
        self.era = era  # the folk's (procibattle.civ), on worlds with a race
        self.name = name
        self.atmosphere = k.get("atmo")
        self.cloud_cover = k.get("clouds", 0.0)
        self._craters = []
        n = int(round(k.get("craters", 0) * rng.uniform(0.7, 1.3)))
        for _ in range(n):
            c = _unit(rng.normal(size=3))
            self._craters.append((c, float(rng.uniform(0.02, 0.16) * rng.random() ** 1.5 + 0.015)))
        self._storms = []
        if self.gas:
            for _ in range(int(rng.integers(1, 4))):
                lat, lon = rng.uniform(-45, 45), rng.uniform(-180, 180)
                self._storms.append((direction(lat, lon), float(rng.uniform(0.06, 0.16)), float(rng.uniform(1.6, 2.6))))
            self._bands = (float(rng.uniform(7, 13)), float(rng.uniform(15, 25)), float(rng.uniform(0, 6)))
        sample = fibonacci(6000)
        self._ranks = np.sort(self._height(sample)) if not self.gas else None
        self._cache = {}

    # ---- the fields

    def _height(self, d):
        h = self.noise.fbm(d * 1.6, 6) + self.noise.ridged(d * 2.4 + 5.0, 3) * 0.18
        for c, r in self._craters:
            ang = np.arccos(np.clip(d @ c, -1, 1)) / r
            near = ang < 1.6
            if near.any():
                a = ang[near]
                h[near] += (np.where(a < 1.0, -0.12 * (1 - a * a), 0.0)
                            + 0.05 * np.exp(-((a - 1.0) / 0.18) ** 2)) * r * 3
        return h

    def _rank(self, h):
        return np.searchsorted(self._ranks, h) / len(self._ranks)

    def fields(self, d, dry=None):
        """Per direction: "rank" (0..1 height, the share of the surface lower), "biome"
        (index into BIOMES), "colour" (float RGB), "glow" (float RGB: lava, city lights).
        dry: where it's land (bool), for whoever knows better than the rank; it leaves out the shore."""
        d = _unit(d)
        if self.gas:
            return self._gas_fields(d)
        k, nz = self.k, self.noise
        rank = self._rank(self._height(d))
        lat = np.abs(d[..., 1])
        sea = k["sea"]
        land = rank - (sea or 0.0)
        temp = 1.0 - lat ** 1.5 * 1.2 - np.clip(land, 0, None) * 0.9 + k["temp"] + nz.fbm(d * 3.0 + 11.0, 4) * 0.5
        moist = nz.fbm(d * 2.2 + 23.0, 5) * 1.6 + 0.5 + k["moist"]
        fine = nz.fbm(d * 18.0 + 3.0, 3)
        b = np.full(d.shape[:-1], BIOMES.index("bare_rock"))
        B = BIOMES.index
        kind = self.kind
        water = rank < sea if sea else np.zeros_like(rank, dtype=bool)
        if dry is not None:
            water, land = ~dry & bool(sea), np.where(dry, np.maximum(land, 0.03), land)
        if kind in ("terran", "ocean", "jungle", "tundra", "city"):
            b = np.where(moist + fine * 0.6 > 0.55, B("forest"), B("grassland"))
            b = np.where((temp > 0.55) & (moist + fine * 0.5 > 0.6), B("jungle"), b)
            b = np.where((temp > 0.5) & (moist < 0.5), B("savanna"), b)
            b = np.where((temp > 0.62) & (moist < 0.3), B("desert"), b)
            b = np.where(temp < 0.22 + fine * 0.2, B("tundra"), b)
            b = np.where((rank > 0.965) & (temp < 0.6), B("bare_rock"), b)
            b = np.where(temp < -0.08 + fine * 0.15, B("snow"), b)
            b = np.where((land >= 0) & (land < 0.012 + fine * 0.01) & (temp > 0.2), B("shore"), b)
            if kind == "city":
                cityish = nz.fbm(d * 6.0 + 40.0, 3) + fine * 0.3 > -0.15
                b = np.where(cityish & (temp > 0.05), B("city_grid"), b)
        elif kind == "desert":
            b = np.where(rank > 0.8 + fine * 0.1, B("bare_rock"), B("desert"))
            b = np.where((moist > 0.55) & (rank < 0.4), B("savanna"), b)
        elif kind == "arid":
            b = np.where(rank > 0.85 + fine * 0.1, B("bare_rock"), B("rust_dust"))
            b = np.where(rank < 0.2 + fine * 0.1, B("basalt"), b)
        elif kind == "ice":
            b = np.where(rank > 0.7 + fine * 0.15, B("bare_rock"), B("snow"))
            b = np.where(nz.ridged(d * 5.0, 3) > 0.84, B("ice_sea"), b)
        elif kind == "lava":
            cracks = nz.ridged(d * 4.0 + 7.0, 4)
            b = np.where((cracks > 0.8) | (rank < 0.12), B("lava"), B("basalt"))
            b = np.where((rank > 0.88) & (cracks < 0.7), B("bare_rock"), b)
        elif kind == "toxic":
            b = np.where(rank > 0.9 + fine * 0.05, B("bare_rock"), B("toxic_land"))
        elif kind == "barren":
            b = np.where(rank > 0.75 + fine * 0.2, B("bare_rock"), B("crater_dust"))
            b = np.where(rank < 0.12, B("basalt"), b)
        elif kind == "crystal":
            b = np.where(nz.ridged(d * 3.0 + 2.0, 3) > 0.72, B("crystal"), B("bare_rock"))
            b = np.where(rank < 0.25 + fine * 0.1, B("crater_dust"), b)
        if sea:
            frozen = temp < 0.1 + fine * 0.1
            wb = np.where(rank < sea * 0.75, B("deep_ocean"), B("ocean"))
            if kind == "toxic":
                wb = np.full_like(b, B("toxic_sea"))
            wb = np.where(frozen | (kind == "ice"), B("ice_sea"), wb)
            b = np.where(water, wb, b)
        if not self.gas and k["ice"] < 1.0:
            b = np.where(lat + fine * 0.05 > k["ice"], B("snow"), b)
        table = np.array([BIOME_COLOURS[n] for n in BIOMES], dtype=float)
        col = table[b] * (0.88 + 0.22 * (nz.fbm(d * 9.0 + 1.0, 3) + 0.5))[..., None]
        if sea:  # water deepens away from the shore
            depth = np.clip((sea - rank) / max(sea, 1e-6), 0, 1)
            col = np.where(water[..., None] & (b[..., None] != B("ice_sea")),
                           col * (1.0 - 0.45 * depth[..., None]), col)
        glow = np.zeros_like(col)
        if kind == "lava":
            heat = _smooth(0.78, 0.95, nz.ridged(d * 4.0 + 7.0, 4)) + (rank < 0.12) * 0.8
            glow += np.array([255.0, 110.0, 20.0]) * np.clip(heat, 0, 1)[..., None]
        if kind == "crystal":
            glow += np.array([120.0, 80.0, 220.0]) * (b == B("crystal"))[..., None] * 0.35
        if self.inhabited:
            lights = _smooth(0.25, 0.6, nz.fbm(d * 14.0 + 50.0, 4) + 0.3)
            populated = (~water) & (b != B("snow")) & (b != B("ice_sea")) & (b != B("bare_rock"))
            if kind != "city":
                populated &= (temp > 0.25) & (temp < 0.9) & (land < 0.2)
                lights = lights * _smooth(0.1, 0.4, nz.fbm(d * 3.0 + 60.0, 3) + 0.25)
            glow += np.array([255.0, 200.0, 120.0]) * (lights * populated)[..., None] * 0.9
        return {"rank": rank, "biome": b, "colour": col, "glow": glow}

    def _gas_fields(self, d):
        nz = self.noise
        lat = np.arcsin(np.clip(d[..., 1], -1, 1))
        k1, k2, ph = self._bands
        warp = nz.fbm(d * np.array([2.0, 6.0, 2.0]), 4) * 0.25
        latw = lat + warp
        v = np.sin(latw * k1) * 0.55 + np.sin(latw * k2 + ph) * 0.3 + nz.fbm(d * np.array([3.0, 14.0, 3.0]) + 9, 4)
        v = (v + 1.2) / 2.4
        names = self.k["palette"]
        stops = np.array([BIOME_COLOURS[n] for n in names[:3]], dtype=float)
        t = np.clip(v, 0, 1)[..., None]
        col = np.where(t < 0.5, stops[0] + (stops[1] - stops[0]) * (t / 0.5),
                       stops[1] + (stops[2] - stops[1]) * ((t - 0.5) / 0.5))
        biome = np.where(v > 0.66, BIOMES.index(names[2]), np.where(v > 0.33, BIOMES.index(names[1]),
                                                                     BIOMES.index(names[0])))
        storm_c = np.array(BIOME_COLOURS[names[3]], dtype=float)
        for c, r, flat in self._storms:
            a = _unit(np.cross([0.0, 1.0, 0.0], c))
            x = (d @ a) / (r * flat)
            y = (d[..., 1] - c[1]) / r
            front = (d @ c) > 0
            e = np.exp(-(x * x + y * y) * 2.0) * front
            swirl = 0.5 + 0.5 * np.sin(np.sqrt(x * x + y * y) * 9.0 + np.arctan2(y, x) * 2)
            col = col + (storm_c * (0.8 + 0.3 * swirl)[..., None] - col) * e[..., None]
            biome = np.where(e > 0.5, BIOMES.index(names[3]), biome)
        rank = np.clip(v, 0, 1)
        return {"rank": rank, "biome": biome, "colour": col, "glow": np.zeros_like(col)}

    def biome_at(self, lat, lon):
        """(biome, SURFACES entry or None) at latitude, longitude in degrees."""
        f = self.fields(direction(np.array([lat], float), np.array([lon], float)))
        name = BIOMES[int(f["biome"][0])]
        return name, SURFACES.get(name)

    def biome_share(self, n=4000):
        """{biome: share of the surface}."""
        b = self.fields(fibonacci(n))["biome"]
        ids, counts = np.unique(b, return_counts=True)
        return {BIOMES[int(i)]: round(float(c) / n, 3) for i, c in zip(ids, counts)}

    # ---- images

    def _maps(self, width):
        if width not in self._cache:
            d = equirect_dirs(width)
            f = self.fields(d)
            col = f["colour"]
            if not self.gas:  # a little relief shading, lit from the north-west
                r = f["rank"]
                gx = np.roll(r, -1, 1) - np.roll(r, 1, 1)
                gy = np.vstack([r[1:2] - r[:1], r[2:] - r[:-2], r[-1:] - r[-2:-1]])
                water = np.isin(f["biome"], [BIOMES.index(n) for n in ("deep_ocean", "ocean", "toxic_sea")])
                shade = np.clip(1.0 + (gx + gy) * width * 0.02, 0.75, 1.2)
                col = col * np.where(water, 1.0, shade)[..., None]
            self._cache[width] = (np.clip(col, 0, 255), np.clip(f["glow"], 0, 255), f["biome"])
        return self._cache[width]

    def texture(self, width=1024):
        """The surface colour, equirectangular (width x width/2 x 3 uint8)."""
        return self._maps(width)[0].astype(np.uint8)

    def glow_texture(self, width=1024):
        """What shines on the night side (lava, city lights), RGB uint8, or None."""
        g = self._maps(width)[1]
        return g.astype(np.uint8) if g.max() > 0 else None

    def biome_map(self, width=512):
        """The biome index (into BIOMES) of each pixel of an equirectangular map."""
        return self._maps(width)[2]

    def cloud_texture(self, width=1024):
        """The clouds: RGBA uint8, alpha is the cover; None for a planet without clouds."""
        if not self.cloud_cover:
            return None
        d = equirect_dirs(width)
        a = self.cloud_cover_at(d)
        tint = {"lava": (90, 80, 76), "toxic": (210, 214, 120)}.get(self.kind, (250, 250, 252))
        rgb = np.broadcast_to(np.array(tint, dtype=float), a.shape + (3,)) * (0.85 + 0.15 * a)[..., None]
        return np.concatenate([rgb, (a * 255)[..., None]], -1).astype(np.uint8)

    def cloud_cover_at(self, d):
        """Cloud cover 0..1 in directions d (0 everywhere without clouds)."""
        d = _unit(d)
        if not self.cloud_cover:
            return np.zeros(d.shape[:-1])
        nz = self.noise
        q = d * 2.5 + 70.0
        warp = np.stack([nz.fbm(q + 1.0, 3), nz.fbm(q + 2.0, 3), nz.fbm(q + 3.0, 3)], -1)
        dens = nz.fbm(q * np.array([1.0, 2.2, 1.0]) + warp * 1.4, 6)
        lat = np.abs(d[..., 1])
        belt = 0.55 + 0.45 * np.cos(lat * math.pi * 3.0)  # cloudier at the equator and mid-latitudes
        lo = 0.24 - self.cloud_cover * 0.5
        return _smooth(lo, lo + 0.2, dens * belt) * (0.85 if self.cloud_cover < 0.8 else 1.0)

    def ring_texture(self, width=256):
        """The rings across (inner edge to outer edge): width x 1 x 4 RGBA uint8, or None."""
        if not self.rings:
            return None
        rng = rng_for("rings", self.rings["seed"])
        x = (np.arange(width) + 0.5) / width
        a = np.zeros(width)
        for _ in range(int(rng.integers(5, 10))):
            c, w = rng.uniform(0, 1), rng.uniform(0.03, 0.25)
            a += rng.uniform(0.2, 0.8) * _smooth(w, w * 0.6, np.abs(x - c))
        a += 0.15 * np.sin(x * rng.uniform(80, 160)) ** 2
        for _ in range(int(rng.integers(1, 3))):  # gaps
            c = rng.uniform(0.2, 0.8)
            a *= 1.0 - _smooth(0.02, 0.005, np.abs(x - c))
        a = np.clip(a, 0, 0.95) * _smooth(0.0, 0.05, x) * _smooth(1.0, 0.92, x)
        col = np.array(self.rings["colour"], dtype=float) * (0.8 + 0.3 * rng.random(width))[:, None]
        return np.concatenate([col, (a * 255)[:, None]], -1)[:, None, :].astype(np.uint8)

    def render(self, size=256, light=(-0.6, 0.35, 0.7), spin=0.0, view=18.0, glow=True, clouds=True, rings=True):
        """The planet as seen from space, lit from `light` (view space: +x right, +y up,
        +z towards you): size x size RGBA uint8, transparent around it. spin turns it
        (degrees of longitude); view is how far above its equator you look from (degrees)."""
        ext = (self.rings["outer"] * 1.02 if (rings and self.rings) else 1.12)
        g = ((np.arange(size) + 0.5) / size * 2.0 - 1.0) * ext
        X, Y = np.meshgrid(g, -g)
        r2 = X * X + Y * Y
        inside = r2 < 1.0
        Z = np.sqrt(np.clip(1.0 - r2, 0, 1))
        n = np.stack([X, Y, Z], -1)
        L = _unit(np.array(light, dtype=float))
        t = math.radians(self.tilt)
        tilt = np.array([[math.cos(t), -math.sin(t), 0], [math.sin(t), math.cos(t), 0], [0, 0, 1]])
        s = math.radians(spin)
        turn = np.array([[math.cos(s), 0, math.sin(s)], [0, 1, 0], [-math.sin(s), 0, math.cos(s)]])
        e = math.radians(view)
        incline = np.array([[1, 0, 0], [0, math.cos(e), -math.sin(e)], [0, math.sin(e), math.cos(e)]])
        tilt = incline @ tilt  # planet space -> view space, before the spin
        to_planet = turn @ tilt.T  # view space -> planet space
        d = n @ to_planet.T
        tw = max(256, 1 << int(math.ceil(math.log2(size * 3))))
        col, gl, _ = self._maps(tw)
        la, lo = lat_lon(d)
        u, v = (lo / 360.0 + 0.5) % 1.0, 0.5 - la / 180.0
        surf = _bilinear(col / 255.0, u, v)
        ndl = n @ L
        lit = _smooth(-0.08, 0.35, ndl) * np.clip(ndl * 0.6 + 0.5, 0, 1)
        out = surf * (lit[..., None] * 1.05 + 0.03)
        if glow and gl.max() > 0:
            out += _bilinear(gl / 255.0, u, v) * _smooth(0.15, -0.15, ndl)[..., None]
        if clouds and self.cloud_cover:
            ct = self.cloud_texture(tw // 2).astype(float) / 255.0
            c = _bilinear(ct, (u + 0.02) % 1.0, v)
            a = c[..., 3:4]
            out = out * (1 - a) + c[..., :3] * a * lit[..., None]
        if self.atmosphere is not None:
            atmo = np.array(self.atmosphere, dtype=float) / 255.0
            rim = (1.0 - Z) ** 2.5 * _smooth(-0.3, 0.4, ndl)
            out += atmo * rim[..., None] * 0.9
        rgba = np.zeros((size, size, 4))
        rgba[..., :3] = out
        rgba[..., 3] = inside
        if self.atmosphere is not None:  # the halo off the limb
            rr = np.sqrt(r2)
            facing = (n[..., :2] @ L[:2]) / np.maximum(rr, 1e-6)
            halo = _smooth(1.07, 1.0, rr) * (rr >= 1.0) * _smooth(-0.4, 0.3, facing)
            atmo = np.array(self.atmosphere, dtype=float) / 255.0
            rgba[..., :3] += atmo * (halo * 0.8)[..., None] * (~inside)[..., None]
            rgba[..., 3] = np.maximum(rgba[..., 3], halo * 0.8)
        if rings and self.rings:
            axis = tilt @ np.array([0.0, 1.0, 0.0])  # the ring plane's normal in view space
            if abs(axis[2]) > 1e-3:
                z = -(axis[0] * X + axis[1] * Y) / axis[2]
                p = np.stack([X, Y, z], -1)
                rho = np.linalg.norm(p, axis=-1)
                inner, outer = self.rings["inner"], self.rings["outer"]
                on = (rho > inner) & (rho < outer)
                front = on & (~inside | (z > Z))
                tex = self.ring_texture(256).astype(float)[:, 0] / 255.0
                idx = np.clip(((rho - inner) / (outer - inner) * 255).astype(int), 0, 255)
                rc, ra = tex[idx, :3], tex[idx, 3] * front
                # the planet's shadow on the rings
                b = p @ L
                cc = rho * rho - b * b
                shadow = (b < 0) & (cc < 1.0)
                rc = rc * np.where(shadow, 0.12, 0.25 + 0.75 * abs(L @ axis) ** 0.3)[..., None]
                rgba[..., :3] = rgba[..., :3] * (1 - ra[..., None]) + rc * ra[..., None]
                rgba[..., 3] = np.maximum(rgba[..., 3], ra)
        return (np.clip(rgba, 0, 1) * 255).astype(np.uint8)

    # ---- geometry

    def arrays(self, segments=48, relief=0.0):
        """(positions, normals, uvs, indices) of a UV sphere of radius 1 that texture()
        fits; relief > 0 lifts the land by that share of the radius."""
        rows, cols = segments // 2, segments
        la = np.linspace(90, -90, rows + 1)
        lo = np.linspace(-180, 180, cols + 1)
        LA, LO = np.meshgrid(la, lo, indexing="ij")
        d = direction(LA, LO)
        pos = d.copy()
        if relief and not self.gas:
            f = self.fields(d)
            h = np.clip(f["rank"] - (self.k["sea"] or 0.0), 0, None)
            pos = d * (1.0 + relief * h)[..., None]
        uv = np.stack([(LO + 180) / 360, (90 - LA) / 180], -1)
        a = (np.arange(rows)[:, None] * (cols + 1) + np.arange(cols)[None, :]).reshape(-1)
        b, c, e = a + 1, a + cols + 1, a + cols + 2
        idx = np.concatenate([np.stack([a, c, b], -1), np.stack([b, c, e], -1)])
        return (pos.reshape(-1, 3).astype(np.float32), d.reshape(-1, 3).astype(np.float32),
                uv.reshape(-1, 2).astype(np.float32), idx.astype(np.uint32))

    def info(self):
        """What a game shows about it."""
        out = {"kind": self.kind, "name": self.name, "radius_km": round(self.radius_km),
               "tilt": round(self.tilt, 1), "day_hours": round(self.day_hours, 1), "inhabited": self.inhabited,
               "theme": self.theme, "era": self.era,
               "atmosphere": self.atmosphere is not None, "rings": dict(self.rings) if self.rings else None}
        if not self.gas:
            out["biomes"] = self.biome_share(1500)
        return out


def planet(kind="terran", seed=0, radius_km=None, rings=None, tilt=None, inhabited=None, name=None, theme=None,
           era=None):
    """A Planet of a PLANET_KINDS kind: terran, ocean, jungle, desert, arid, ice,
    tundra, lava, toxic, barren, crystal, city, gas_giant, ice_giant. rings and
    inhabited (city lights) default to chance; tilt is the axis's lean in degrees.
    theme: what lives there (THEMES, procibattle.alien's world themes; None for
    none or settlers): by chance on worlds with life that nobody lives on, and
    on some settled ones, whose people are then a race (RACES) of a later
    era. era: how far a race has come (ERAS; tribal on wild worlds, modern
    on settled ones by default)."""
    return Planet(kind, seed, radius_km, rings, tilt, inhabited, name, theme, era)


def icosphere(detail=2):
    """(vertices, faces) of a unit icosphere subdivided `detail` times."""
    t = (1.0 + math.sqrt(5.0)) / 2.0
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
         (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11),
         (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    verts = [np.array(p, dtype=float) / np.linalg.norm(p) for p in v]
    for _ in range(detail):
        mid, nf = {}, []

        def m(a, b):
            key = (min(a, b), max(a, b))
            if key not in mid:
                p = verts[a] + verts[b]
                verts.append(p / np.linalg.norm(p))
                mid[key] = len(verts) - 1
            return mid[key]
        for a, b, c in f:
            ab, bc, ca = m(a, b), m(b, c), m(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        f = nf
    return np.array(verts), np.array(f)


# --------------------------------------------------------------------------- stars

#  kelvin, radius (suns), luminosity (suns), how common, the atlas material
STAR_CLASSES = {
    "blue_giant": (25000, 8.0, 20000.0, 0.02, "star_blue"),
    "blue_white": (11000, 2.5, 40.0, 0.05, "star_white"),
    "white": (8000, 1.6, 6.0, 0.08, "star_white"),
    "yellow_white": (6500, 1.2, 2.0, 0.12, "star_yellow"),
    "yellow": (5700, 1.0, 1.0, 0.16, "star_yellow"),
    "orange": (4500, 0.8, 0.35, 0.2, "star_orange"),
    "red_dwarf": (3200, 0.35, 0.03, 0.29, "star_red"),
    "red_giant": (3600, 40.0, 400.0, 0.03, "star_red"),
    "white_dwarf": (12000, 0.02, 0.005, 0.03, "star_white"),
    "neutron": (40000, 0.00002, 0.001, 0.02, "star_blue"),
}
STAR_KINDS = list(STAR_CLASSES)


class Star:
    """A star of a STAR_CLASSES class."""

    def __init__(self, kind="yellow", seed=0, name=None):
        if kind not in STAR_CLASSES:
            raise ValueError(f"unknown star class {kind!r}: use one of {STAR_KINDS}")
        self.kind, self.seed, self.name = kind, seed, name
        self.kelvin, self.radius, self.luminosity, _, self.material = STAR_CLASSES[kind]
        self.colour = tuple(int(c) for c in blackbody(self.kelvin))
        self.noise = Noise3(int(rng_for("star", kind, seed).integers(1 << 30)))

    def habitable_zone(self):
        """(inner, outer) AU where water stays liquid."""
        s = math.sqrt(self.luminosity)
        return 0.95 * s, 1.45 * s

    def frost_line(self):
        return 2.7 * math.sqrt(self.luminosity)

    def texture(self, width=512):
        """Its surface: granulation and dark spots, equirectangular RGB uint8."""
        d = equirect_dirs(width)
        gran = self.noise.fbm(d * 14.0, 4)
        spots = _smooth(0.55, 0.75, self.noise.fbm(d * 3.0 + 5.0, 4) + 0.35) * (np.abs(d[..., 1]) < 0.5)
        c = np.array(self.colour, dtype=float)
        hot = c + (255.0 - c) * 0.55
        out = hot * (0.9 + gran[..., None] * 0.5) * (1.0 - 0.6 * spots[..., None])
        return np.clip(out, 0, 255).astype(np.uint8)

    def render(self, size=128, corona=1.0):
        """A disc with limb darkening and a corona: size x size RGBA uint8."""
        ext = 1.0 + 1.6 * corona
        g = ((np.arange(size) + 0.5) / size * 2.0 - 1.0) * ext
        X, Y = np.meshgrid(g, -g)
        r = np.sqrt(X * X + Y * Y)
        mu = np.sqrt(np.clip(1.0 - r * r, 0, 1))
        c = np.array(self.colour, dtype=float) / 255.0
        hot = c + (1.0 - c) * 0.3
        d = _unit(np.stack([X, Y, mu + 1e-6], -1))
        gran = self.noise.fbm(d * 14.0, 3)
        disc = hot * (0.45 + 0.55 * mu)[..., None] * (0.92 + gran * 0.4)[..., None] * (r < 1)[..., None]
        ang = np.arctan2(Y, X)
        streak = 0.7 + 0.3 * self.noise.noise(np.stack([np.cos(ang) * 3, np.sin(ang) * 3, np.zeros_like(ang)], -1))
        cor = np.exp(-(np.maximum(r - 1, 0)) / (0.25 * corona + 1e-6)) * streak * (r >= 1) * corona
        rgb = disc + c * cor[..., None]
        a = np.clip((r < 1) + cor, 0, 1)
        return (np.clip(np.concatenate([rgb, a[..., None]], -1), 0, 1) * 255).astype(np.uint8)


def star(kind="yellow", seed=0, name=None):
    """A Star of a STAR_CLASSES class (blue_giant ... red_dwarf, red_giant, white_dwarf, neutron)."""
    return Star(kind, seed, name)
