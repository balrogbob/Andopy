"""Skies for 3D scenes: a gradient from zenith to horizon to ground, sun disc and
glow, drifting fbm clouds, and stars and a moon at night, as cubemap faces or one
equirectangular panorama, plus the lighting that goes with them. Needs numpy.

    from procibattle import sky
    s = sky.make("dusk", seed=2)
    faces = s.cubemap(256)        # {"px": HxWx3 uint8, "nx", "py", "ny", "pz", "nz"}
    pano = s.panorama(1024)       # 1024 x 512 equirectangular
    light = s.lighting()          # sun direction and colour, ambient, fog...

Cubemap faces follow the OpenGL convention (GL_TEXTURE_CUBE_MAP_POSITIVE_X ...
with row 0 uploaded first): sample with the view direction and the sky lines up
with world space, +Y up. The sun's azimuth is measured from +Z towards +X.
"""

import math

import numpy as np

from .noise import fbm, rng_for

#  colours are 0..255; sun/moon: (elevation, azimuth) in degrees, None for none;
#  cover: share of the sky under cloud; stars: 0..1 brightness
PRESETS = {
    "day": dict(zenith=(58, 116, 204), horizon=(176, 206, 234), ground=(96, 100, 104), sun=(55.0, 135.0),
                sun_colour=(255, 246, 228), glow=0.25, cover=0.4, cloud=(250, 250, 252), shade=(186, 194, 210),
                stars=0.0, moon=None),
    "dawn": dict(zenith=(46, 66, 128), horizon=(250, 168, 116), ground=(70, 62, 66), sun=(4.0, 80.0),
                 sun_colour=(255, 176, 112), glow=0.9, cover=0.35, cloud=(255, 196, 170), shade=(120, 100, 128),
                 stars=0.15, moon=None),
    "dusk": dict(zenith=(32, 40, 96), horizon=(240, 124, 82), ground=(54, 44, 50), sun=(3.0, 280.0),
                 sun_colour=(255, 140, 80), glow=1.0, cover=0.4, cloud=(250, 150, 120), shade=(90, 64, 96),
                 stars=0.3, moon=None),
    "night": dict(zenith=(5, 8, 22), horizon=(22, 32, 54), ground=(10, 12, 16), sun=None,
                  sun_colour=(150, 170, 220), glow=0.0, cover=0.25, cloud=(44, 52, 72), shade=(16, 20, 32),
                  stars=1.0, moon=(38.0, 200.0)),
    "overcast": dict(zenith=(148, 154, 162), horizon=(194, 196, 200), ground=(92, 94, 96), sun=(40.0, 160.0),
                     sun_colour=(214, 216, 220), glow=0.05, cover=0.95, cloud=(196, 198, 204), shade=(120, 124, 132),
                     stars=0.0, moon=None),
    "storm": dict(zenith=(58, 62, 72), horizon=(102, 108, 116), ground=(46, 48, 50), sun=(30.0, 120.0),
                  sun_colour=(150, 156, 170), glow=0.0, cover=1.0, cloud=(86, 90, 100), shade=(40, 42, 50),
                  stars=0.0, moon=None),
}

# per face: direction of pixel (s, t), s and t in -1..1 across columns and down rows
_FACES = {
    "px": lambda s, t: (np.ones_like(s), -t, -s),
    "nx": lambda s, t: (-np.ones_like(s), -t, s),
    "py": lambda s, t: (s, np.ones_like(s), t),
    "ny": lambda s, t: (s, -np.ones_like(s), -t),
    "pz": lambda s, t: (s, -t, np.ones_like(s)),
    "nz": lambda s, t: (-s, -t, -np.ones_like(s)),
}
FACES = list(_FACES)


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _direction(elevation, azimuth):
    e, a = math.radians(elevation), math.radians(azimuth)
    return np.array([math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a)])


def _sample(field, u, v):
    """Bilinear lookup into a tileable square field at (u, v) in field cells (wrapping)."""
    n = field.shape[0]
    u0, v0 = np.floor(u), np.floor(v)
    fu, fv = u - u0, v - v0
    i0, j0 = u0.astype(int) % n, v0.astype(int) % n
    i1, j1 = (i0 + 1) % n, (j0 + 1) % n
    return ((field[j0, i0] * (1 - fu) + field[j0, i1] * fu) * (1 - fv)
            + (field[j1, i0] * (1 - fu) + field[j1, i1] * fu) * fv)


class Sky:
    """A sky from a preset (see make())."""

    def __init__(self, preset="day", seed=0, cover=None, sun=None, drift=(0.0, 0.0)):
        self.preset, self.seed = preset, seed
        p = dict(PRESETS[preset])
        if cover is not None:
            p["cover"] = cover
        if sun is not None:
            p["sun"] = sun
        self.p = p
        self.sun_dir = None if p["sun"] is None else _direction(*p["sun"])
        self.moon_dir = None if p["moon"] is None else _direction(*p["moon"])
        rng = rng_for("sky", preset, seed)
        self._clouds = fbm(256, rng, 4, 6)
        self._detail = fbm(256, rng, 16, 3)
        self._moon_spots = fbm(64, rng, 4, 4)
        self.drift = drift  # cloud offset in cloud-layer units, for animating

    def colour(self, d):
        """Sky colour (float RGB 0..255) for unit directions d (..., 3)."""
        p = self.p
        x, y, z = d[..., 0], d[..., 1], d[..., 2]
        zen, hor, gnd = (np.array(p[k], dtype=float) for k in ("zenith", "horizon", "ground"))
        up = np.clip(y, 0.0, 1.0)[..., None]
        out = hor + (zen - hor) * np.sqrt(up)
        out = out + (gnd - hor) * _smooth(0.0, 0.12, -y)[..., None]
        sun_colour = np.array(p["sun_colour"], dtype=float)
        if self.sun_dir is not None:
            c = np.clip(d @ self.sun_dir, -1.0, 1.0)
            # a wide warm band along the horizon on the sun's side (dawn, dusk)
            side = np.clip((x * self.sun_dir[0] + z * self.sun_dir[2]) /
                           (np.hypot(x, z) * np.hypot(self.sun_dir[0], self.sun_dir[2]) + 1e-9), 0.0, 1.0)
            band = p["glow"] * side ** 2 * np.exp(-np.abs(y) * 6.0)
            out = out + (sun_colour - out) * np.clip(band, 0.0, 1.0)[..., None] * 0.6
            halo = np.exp((c - 1.0) * 40.0) * 0.5 + np.exp((c - 1.0) * 400.0) * 0.6
            out = out + sun_colour * halo[..., None] * (0.4 + p["glow"])
        out = self._clouds_over(out, d)
        if self.sun_dir is not None and p["cover"] < 0.9:
            disc = _smooth(math.cos(math.radians(1.6)), math.cos(math.radians(1.3)), c)
            out = out + (np.array([255.0, 252.0, 240.0]) - out) * disc[..., None] * self._clear(d)[..., None]
        if p["stars"] > 0:
            out = out + self._stars(d)[..., None] * p["stars"] * self._clear(d)[..., None]
        if self.moon_dir is not None:
            out = self._moon(out, d)
        return np.clip(out, 0.0, 255.0)

    def _layer(self, d):
        """Cloud density 0..1 where each direction meets a flat layer overhead (0 below the horizon)."""
        y = np.maximum(d[..., 1], 1e-3)
        u = d[..., 0] / y * 40.0 + self.drift[0] * 256.0
        v = d[..., 2] / y * 40.0 + self.drift[1] * 256.0
        n = _sample(self._clouds, u, v) * 0.8 + _sample(self._detail, u * 2.0, v * 2.0) * 0.2
        lo = 1.0 - self.p["cover"]
        dens = _smooth(lo * 0.62, lo * 0.62 + 0.18, n) if self.p["cover"] < 1.0 else 0.75 + 0.25 * n
        return dens * _smooth(0.0, 0.12, d[..., 1])

    def _clear(self, d):
        return 1.0 - self._layer(d)

    def _clouds_over(self, out, d):
        p = self.p
        dens = self._layer(d)
        lit = np.array(p["cloud"], dtype=float)
        dark = np.array(p["shade"], dtype=float)
        y = np.maximum(d[..., 1], 1e-3)
        thick = _sample(self._clouds, d[..., 0] / y * 40.0 + 6.0 + self.drift[0] * 256.0,
                        d[..., 2] / y * 40.0 + 6.0 + self.drift[1] * 256.0)
        col = dark + (lit - dark) * np.clip(1.2 - thick, 0.0, 1.0)[..., None]
        if self.sun_dir is not None:
            near = np.exp((np.clip(d @ self.sun_dir, -1, 1) - 1.0) * 8.0)
            col = col + np.array(p["sun_colour"], dtype=float) * near[..., None] * 0.35
        # clouds melt into the haze towards the horizon
        haze = _smooth(0.0, 0.3, d[..., 1])[..., None]
        col = out + (col - out) * (0.55 + 0.45 * haze)
        return out + (col - out) * dens[..., None]

    def _stars(self, d):
        k = 300.0
        cell = np.floor(d * k).astype(np.int64)
        h = (cell[..., 0] * 73856093) ^ (cell[..., 1] * 19349663) ^ (cell[..., 2] * 83492791) ^ (self.seed * 2654435761)
        h = (h ^ (h >> 13)) * 1274126177
        r = (h & 0xFFFF) / 65535.0
        bright = np.where(r < 0.012, (r / 0.012) ** 2 * 230.0 + 25.0, 0.0)
        return bright * _smooth(0.0, 0.15, d[..., 1])

    def _moon(self, out, d):
        c = np.clip(d @ self.moon_dir, -1.0, 1.0)
        r = math.radians(2.2)
        glow = np.exp((c - 1.0) * 60.0) * 40.0
        out = out + np.array([150.0, 170.0, 210.0]) * glow[..., None] / 255.0 * self._clear(d)[..., None]
        # disc: project onto a plane facing the moon for its craters
        a = np.cross(self.moon_dir, [0.0, 1.0, 0.0])
        a /= np.linalg.norm(a)
        b = np.cross(a, self.moon_dir)
        u, v = d @ a / r, d @ b / r
        inside = (u * u + v * v < 1.0) & (c > 0)
        spots = _sample(self._moon_spots, (u + 1.0) * 32.0, (v + 1.0) * 32.0)
        col = np.array([226.0, 224.0, 210.0]) * (0.75 + 0.35 * spots)[..., None]
        edge = _smooth(1.0, 0.9, np.sqrt(u * u + v * v))
        m = (inside * edge * self._clear(d))[..., None]
        return out + (col - out) * m

    # ---- output

    def face(self, name, size=256):
        """One cubemap face (size x size x 3 uint8)."""
        g = (np.arange(size) + 0.5) / size * 2.0 - 1.0
        t, s = np.meshgrid(g, g, indexing="ij")
        d = np.stack(_FACES[name](s, t), -1)
        d /= np.linalg.norm(d, axis=-1, keepdims=True)
        return self.colour(d).astype(np.uint8)

    def cubemap(self, size=256):
        """The six faces, keyed px nx py ny pz nz (OpenGL order and orientation)."""
        return {name: self.face(name, size) for name in FACES}

    def panorama(self, width=1024):
        """An equirectangular image (width x width/2 x 3 uint8): longitude across from
        -Z through +X, latitude down from straight up."""
        height = width // 2
        lon = ((np.arange(width) + 0.5) / width * 2.0 - 1.0) * math.pi
        lat = (0.5 - (np.arange(height) + 0.5) / height) * math.pi
        la, lo = np.meshgrid(lat, lon, indexing="ij")
        d = np.stack([np.cos(la) * np.sin(lo), np.sin(la), -np.cos(la) * np.cos(lo)], -1)
        return self.colour(d).astype(np.uint8)

    def lighting(self):
        """What a renderer needs to light a scene under this sky (colours 0..1):
        sun_dir (towards the light: the sun, else the moon, else straight up),
        sun_colour, sun_intensity, ambient (the sky's mean colour above the horizon),
        ground (the hemisphere colour below), fog (the horizon colour), fog_density
        (per metre, for exp fog) and clear_colour."""
        p = self.p
        rng = rng_for("sky-ambient", self.seed)
        d = rng.normal(size=(512, 3))
        d[:, 1] = np.abs(d[:, 1])
        d /= np.linalg.norm(d, axis=-1, keepdims=True)
        ambient = self.colour(d).mean(0) / 255.0
        if self.sun_dir is not None:
            to_light, strength = self.sun_dir, max(0.0, math.sin(math.radians(p["sun"][0]))) ** 0.5
        elif self.moon_dir is not None:
            to_light, strength = self.moon_dir, 0.25
        else:
            to_light, strength = np.array([0.0, 1.0, 0.0]), 0.1
        strength *= 1.0 - 0.7 * p["cover"]
        fog = np.array(p["horizon"], dtype=float) / 255.0
        return {"sun_dir": tuple(float(v) for v in to_light),
                "sun_colour": tuple(float(v) / 255.0 for v in p["sun_colour"]),
                "sun_intensity": round(float(strength), 3),
                "ambient": tuple(round(float(v), 3) for v in ambient),
                "ground": tuple(round(v / 255.0, 3) for v in p["ground"]),
                "fog": tuple(round(float(v), 3) for v in fog),
                "fog_density": round(0.004 + 0.012 * p["cover"] ** 2, 4),
                "clear_colour": tuple(round(float(v), 3) for v in fog)}


def make(preset="day", seed=0, cover=None, sun=None, drift=(0.0, 0.0)):
    """A Sky from PRESETS. cover overrides the cloud cover (0..1), sun the sun's
    (elevation, azimuth) in degrees, drift moves the clouds (in tiles of the cloud
    pattern: animate it a little per frame and re-render, or just scroll)."""
    return Sky(preset, seed, cover, sun, drift)
