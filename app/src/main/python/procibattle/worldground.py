"""The ground of a whole planet, from orbit down to a step ahead of you: walk, drive or land anywhere. Needs numpy.

Ground is a landing.Surface (a cube sphere cut into square patches that split as they come near) with what that leaves
out close by: hills, crags, dunes and craters from kilometres down to a few metres, as the place calls for, and flat
places cleared for whatever is built. Patches go from one size to the next without a jump: each vertex knows where the
coarser patch would have it, and slides there before the coarser patch takes over.

    from procibattle import space, worldground
    ground = worldground.Ground(space.planet("terran", seed=4))
    keys = ground.select(eye)                    # the patches to draw from eye (metres, the planet's own axes)
    p = ground.arrays(keys[0])                   # origin, pos, slide, nor, nor2, col, col2, mix, idx, sea...
    near, far = ground.morph(p["size"])          # how far off a vertex begins to slide, and has got there
    ground.height(d)                             # metres over the sea in unit directions (..., 3)
    ground.stand(d)                              # one place: (height, normal, biome, how deep the water is)
    ground.flat(d, radius=60, blend=80)          # clear a place: its height

A place on a planet is a unit direction from its middle, in the planet's own axes; east(d) and north(d) are the ways
along the ground there, and along(d, east=…, north=…) goes some metres that way.
"""
import math

import numpy as np

from . import landing as L
from . import space as S

# how hilly each kind of planet is close by (metres, before the place has its say), how ridged (dunes, crags: 0 to 1),
# and how much of it craters are
HILLS = {"terran": (420.0, 0.25, 0.0), "ocean": (300.0, 0.2, 0.0), "jungle": (440.0, 0.2, 0.0),
         "desert": (260.0, 0.75, 0.0), "arid": (480.0, 0.7, 0.25), "ice": (380.0, 0.4, 0.1),
         "tundra": (300.0, 0.25, 0.0), "lava": (520.0, 0.6, 0.15), "toxic": (260.0, 0.3, 0.0),
         "barren": (300.0, 0.3, 1.0), "crystal": (500.0, 0.8, 0.2), "city": (120.0, 0.1, 0.0)}
WAVE = 5200.0  # the longest of them, metres
RANGES = 2900.0  # how high the mountain ranges stand over the country round them
CANYONS = 620.0  # how deep a canyon is, more or less
DRY = {"desert": -0.12, "arid": -0.12, "barren": -0.05, "rust": -0.12, "lava": 0.0}  # {kind: what has more of them}
OCTAVES = 9
# what the ground of each biome is made of: grass or moss, sand or dust, rock, snow (they add up to 1)
MIX = {"grassland": (1, 0, 0, 0), "forest": (.9, .1, 0, 0), "jungle": (1, 0, 0, 0), "savanna": (.55, .45, 0, 0),
       "desert": (0, 1, 0, 0), "shore": (0, 1, 0, 0), "tundra": (.45, .1, .25, .2), "snow": (0, 0, 0, 1),
       "ice_sea": (0, 0, 0, 1), "rust_dust": (0, .8, .2, 0), "crater_dust": (0, .8, .2, 0),
       "toxic_land": (.6, .4, 0, 0),
       "city_grid": (.3, .2, .5, 0), "deep_ocean": (0, 1, 0, 0), "ocean": (0, 1, 0, 0),
       "toxic_sea": (0, 1, 0, 0)}
_MIX = np.array([MIX.get(b, (0, 0, 1, 0)) for b in S.BIOMES], float)
SPLIT = 1.7  # a patch splits while the eye is within this many times its size


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def east(d):
    """The way east along the ground at a place (or places)."""
    d = np.asarray(d, float)
    e = np.stack([d[..., 2], np.zeros(d.shape[:-1]), -d[..., 0]], -1)
    n = np.linalg.norm(e, axis=-1, keepdims=True)
    return np.where(n > 1e-9, e / np.maximum(n, 1e-9), np.array([1.0, 0.0, 0.0]))


def north(d):
    return np.cross(np.asarray(d, float), east(d))


def details(size=256, seed=0):
    """What the ground is like close by: four pictures that tile, (4, size, size, 4) of uint8, of grass, sand, rock and
    snow. RGB is how light it is and its shade, around 128, to put on the ground's own colour; A is how high."""
    rng = np.random.default_rng(seed)
    fx, fy = np.meshgrid(np.fft.fftfreq(size) * size, np.fft.fftfreq(size) * size)
    f = np.hypot(fx, fy)

    def noise(low, high, slope=1.0, along=None):
        """Tiling noise with so many waves across, about -1 to 1. along: stretched, (x, y)."""
        low = min(low, size / 6)
        r = f if along is None else np.hypot(fx * along[0], fy * along[1])
        keep = np.where((r >= low) & (r <= high), 1.0 / np.maximum(r, 1.0) ** slope, 0.0)
        a = np.fft.ifft2(np.fft.fft2(rng.normal(size=(size, size))) * keep).real
        return a / (a.std() * 2.2)

    clumps, blades = noise(2, 12), noise(30, 110, 0.3, (1.0, 0.35)) + noise(30, 110, 0.3, (0.4, 1.0))
    grass = 0.45 * clumps + 0.45 * blades
    warp = noise(1, 5) * 0.9
    x = np.arange(size) / size
    ripple = np.sin((x[:, None] * 14 + 0.0 * x + warp * 0.55) * 2 * np.pi)
    sand = 0.35 * ripple * (0.6 + 0.4 * noise(1, 4)) + 0.25 * noise(40, 120, 0.2) + 0.2 * noise(2, 9)
    cracks = np.minimum(np.abs(noise(2, 14)), np.abs(noise(3, 20)))
    rock = 0.55 * noise(2, 60, 1.2) + 0.25 * noise(20, 100, 0.4) - 0.9 * np.exp(-(cracks / 0.045) ** 2)
    snow = 0.35 * noise(1, 9) + 0.1 * noise(50, 120, 0.2)
    out = np.zeros((4, size, size, 4))
    tints = ((8, 4, -9), (6, 0, -6), (5, 0, -4), (-3, 0, 5))
    for k, (a, deep) in enumerate(((grass, 46), (sand, 26), (rock, 40), (snow, 12))):
        a = np.clip(a - a.mean(), -1.6, 1.6)
        shade = noise(2, 16)
        for c in range(3):
            out[k, :, :, c] = 128 + a * deep + shade * tints[k][c]
        out[k, :, :, 3] = 128 + a * 75
    return np.clip(out, 0, 255).astype(np.uint8)


RIM = 0.17  # how wide a crater's rim is, for the size of the crater


class Ground(L.Surface):
    """See the module doc. finest: the size of the smallest patches (metres); n: cells along a patch's side."""

    rise = 0.07

    def __init__(self, planet, finest=36.0, n=32, hills=None):
        super().__init__(planet, finest)
        self.n = n
        self.hills = HILLS.get(planet.kind, HILLS["barren"]) if hills is None else hills
        self._turns = L._rotations(OCTAVES + 3, planet.seed * 17 + 3)
        self.flats = []  # [(direction, radius, blend, height)]
        self.digs = []  # [(direction, how deep, where its bottom ends, and its sides, how high its rim is)]: pits
        self.changes = []  # [(direction, radius, height)]: where it's been changed, for whoever draws it
        self._tri = self._skirt = None

    # ------------------------------------------------------------------ heights
    def elevation(self, d, dug=True):
        d = np.asarray(d, float)
        h = super().elevation(d)
        h = h + self._close(d, h)
        for at, r, blend, high in self.flats:
            far = np.linalg.norm(d - at, axis=-1) * self.R
            near = far < r + blend
            if near.any():
                w = 1.0 - L._smooth(r, r + blend, far)
                h = np.where(near, h + (high - h) * w, h)
        if dug and self.digs:
            mid = d.reshape(-1, 3)[d.size // 6]
            wide = np.linalg.norm(d.reshape(-1, 3) - mid, axis=-1).max() * self.R + 9.0
            for at, deep, a, b, lip in self.digs:
                if np.linalg.norm(at - mid) * self.R < wide + b * 1.5:
                    far = np.linalg.norm(d - at, axis=-1) * self.R
                    h = h - deep * (1.0 - L._smooth(a, b, far))
                    if lip:
                        h = h + lip * np.exp(-((far / b - 1.0) / RIM) ** 2)
        return h

    @staticmethod
    def brim(deep):
        """How far from its middle a pit's bottom ends, and its sides."""
        return 0.7, 2.2 + 0.45 * deep

    def dig(self, d, deep, wide=0.0):
        """A pit there, so deep. One that's there already (at the very same place) is that deep from now on.
        wide: it's a crater, whose bowl is so many metres from its middle to its rim."""
        self.undig(d)
        a, b = self.brim(deep) if not wide else (wide * 0.22, float(wide))
        self.digs.append((np.asarray(d, float), float(deep), a, b, deep * 0.22 if wide else 0.0))
        self._changed(d, b)

    def _changed(self, d, wide=0.0):
        d = np.asarray(d, float)
        self.changes.append((d, max(8.0, wide * 1.5), float(self.elevation(d[None], dug=False)[0])))

    def undig(self, d):
        """Filled in."""
        some = [q for q in self.digs if np.linalg.norm(q[0] - d) * self.R > 0.3]
        if len(some) < len(self.digs):
            wide = max(q[3] for q in self.digs if np.linalg.norm(q[0] - d) * self.R <= 0.3)
            self.digs = some
            self._changed(d, wide)

    def _close(self, d, h):
        """The hills: what's added to the planet's own heights h."""
        size, ridged, craters = self.hills
        nz, q = self.planet.noise, d * (self.R / WAVE)
        where = 0.5 + 0.5 * nz.noise(d * (self.R / 21000.0) + 3.7)  # some country's flat, some isn't
        amp = size * (0.25 + 1.9 * where * where)
        range_ = L._smooth(0.02, 0.42, nz.noise(d * (self.R / 190000.0) + 8.1)) * (size / 420.0)
        if self.sea:
            range_ = range_ * L._smooth(20.0, 900.0, h)
        if np.any(range_ > 0.0):
            m, peak, gain = d @ self._turns[OCTAVES + 2].T * (self.R / 30000.0), 0.0, 0.62
            for k in range(3):
                v = 1.0 - np.abs(nz.noise(m * 2.03 ** k + 1.9 * k)) * 1.6
                peak = peak + np.maximum(v, 0.0) ** 2 * gain
                gain *= 0.42
            h = h + peak * range_ * RANGES
            amp = amp * (1.0 + 0.8 * range_)
            lift = peak * range_ * RANGES
        else:
            lift = 0.0
        if self.sea:  # beaches are gentle, and so is the bottom of the sea
            amp = amp * (0.12 + 0.88 * L._smooth(0.0, 70.0, h)) * np.where(h < 0, 0.6, 1.0)
        out, gain, f = 0.0, 0.5, 1.0
        for k in range(OCTAVES):
            v = nz.noise(q @ self._turns[k].T * f + 5.3 * k)
            if ridged:
                v = v + ((0.55 - 2.0 * np.abs(v)) - v) * (ridged if k < 5 else ridged * 0.4)
            out = out + v * gain
            gain *= 0.47
            f *= 2.0
        out = out * amp
        if craters:
            for k, across in enumerate((2600.0, 700.0)):
                out = out + self._craters_of(d, across, k) * craters
        return out + lift - self._canyons(d, h + out, size)

    def canyon(self, d):
        """How much a place is in a canyon, 0 to 1 (its floor)."""
        nz = self.planet.noise
        some = L._smooth(0.0, 0.16, nz.noise(d * (self.R / 130000.0) + 21.3) - 0.1 - DRY.get(self.planet.kind, 0.0))
        if not np.any(some > 0.0):
            return some
        m = d @ self._turns[1].T * (self.R / 46000.0)
        v = np.abs(nz.noise(m + 2.7) + 0.16 * nz.noise(m * 4.3 + 9.2) + 0.03 * nz.noise(m * 19.0 + 4.4))
        side = 1.0 - L._smooth(0.016, 0.062, v)          # (its walls go down in steps, as its beds of rock do)
        step = side * 4.0
        return (0.45 * side + 0.55 * (np.floor(step) + L._smooth(0.45, 0.95, step % 1.0)) / 4.0) * some

    def _canyons(self, d, h, size):
        """What they take off the ground, whose height is h: never as far down as the sea."""
        got = self.canyon(d)
        if not np.any(got > 0.0):
            return 0.0
        deep = CANYONS * min(1.3, 0.35 + 0.65 * size / 420.0) * got
        return np.minimum(deep, np.maximum(h - 14.0, 0.0) * 0.96) if self.sea else deep

    def _craters_of(self, d, across, k):
        """Bowls with rims, one (or none) to each cell of a lattice."""
        q = d @ self._turns[OCTAVES + k].T * (self.R / across)
        cell = np.floor(q)
        out = np.zeros(d.shape[:-1])
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    c = cell + (dx, dy, dz)
                    salt = np.sin(c @ np.array([127.1, 311.7, 74.7]) + self.planet.seed) * 43758.5453
                    a, b = salt - np.floor(salt), (salt * 7.31) % 1.0
                    mid = c + 0.25 + 0.5 * np.stack([a, b, (salt * 3.17) % 1.0], -1)
                    r = 0.12 + 0.3 * b * b
                    u = np.linalg.norm(q - mid, axis=-1) / r
                    bowl = np.where(u < 1.0, u * u - 1.0, 0.0) * 0.7 + 0.3 * np.exp(-((u - 1.0) / 0.22) ** 2)
                    out = out + np.where((a > 0.45) & (u < 2.0), bowl * r * across * 0.28, 0.0)
        return out

    def height(self, d):
        """Metres above the sea of the ground in unit directions d (..., 3)."""
        return self.elevation(d)

    def flat(self, d, radius=60.0, blend=80.0, height=None):
        """Clears a flat place there, and gives its height (which has to be over any sea)."""
        d = unit(d)
        ring = self.along(d, np.cos(np.arange(8) * math.pi / 4) * radius, np.sin(np.arange(8) * math.pi / 4) * radius)
        high = float(np.mean(self.elevation(np.concatenate([d[None], ring])))) if height is None else float(height)
        if self.sea:
            high = max(high, 2.5)
        self.flats.append((d, float(radius), float(blend), high))
        self.changes.append((d, float(radius + blend), high))
        self._patches.clear()
        return high

    # ------------------------------------------------------------------ what it's made of
    def _paint(self, d, h, up, cell):
        """(colour, mix, glow) of a padded grid of places, for the grid without its two rings: soft where one kind of
        country meets another, whose edges wander, with beaches by the water, rock on steep slopes, snow on peaks."""
        nz, off, w = self.planet.noise, np.zeros(d.shape), 9000.0
        while w > cell * 3.0 and w > 30.0:
            q = d * (self.R / w)
            off += np.stack([nz.noise(q + c) for c in (0.3, 17.7, 41.1)], -1) * (0.55 * w)
            w /= 7.0
        dry = h > 0.0 if self.sea else np.ones(h.shape, bool)
        f = self.planet.fields(d + off / self.R, dry)
        b = f["biome"]
        col, mix, glow = np.clip(f["colour"] / 255.0, 0, 1), _MIX[b], np.clip(f["glow"] / 255.0, 0, 1)
        rough = nz.noise(d * (self.R / 260.0)) if cell < 200.0 else np.zeros(h.shape)
        colours = S.BIOME_COLOURS
        cold = np.isin(b, [S.BIOMES.index(x) for x in ("snow", "tundra", "ice_sea")])
        if self.sea:
            sand = np.array(colours["shore" if self.planet.kind != "toxic" else "toxic_land"], float) / 255.0
            wet = np.isin(b, [S.BIOMES.index(x) for x in ("deep_ocean", "ocean", "toxic_sea")])
            beach = np.where(cold, 0.0, L._smooth(16.0, 5.0, h + rough * 6.0))
            col = col + (sand * np.where(wet, 0.62, 1.0)[..., None] - col) * np.maximum(beach, wet)[..., None]
            mix = mix + (np.array([0.0, 1.0, 0.0, 0.0]) - mix) * np.maximum(beach, wet)[..., None]
            peak = L._smooth(2300.0, 2900.0, h + rough * 260.0) if self.planet.k.get("life") else np.zeros(h.shape)
            col = col + (np.array(colours["snow"], float) / 255.0 - col) * peak[..., None]
            mix = mix + (np.array([0.0, 0.0, 0.0, 1.0]) - mix) * peak[..., None]

        def soft(a):
            a = (a[:-2] + 2.0 * a[1:-1] + a[2:]) / 4.0
            return ((a[:, :-2] + 2.0 * a[:, 1:-1] + a[:, 2:]) / 4.0)[1:-1, 1:-1]

        col, mix, glow = soft(col), soft(mix), soft(glow)
        steep = L._smooth(0.90, 0.72, up + rough[2:-2, 2:-2] * 0.05)[..., None]
        mix = mix + (np.array([0.0, 0.0, 1.0, 0.0]) - mix) * steep
        rock = np.array(colours["bare_rock"], float) / 255.0 * 0.8 + col * 0.2
        col = col + (rock - col) * steep * 0.85
        mid = d[d.shape[0] // 2, d.shape[1] // 2]
        wide = np.linalg.norm(d[0, 0] - mid) * self.R
        for at, _, a, b, lip in self.digs:  # (whatever was thrown out of a crater lies round it, burnt)
            if lip and cell < b and np.linalg.norm(at - mid) * self.R < wide + b * 1.9:
                far = np.linalg.norm(d[2:-2, 2:-2] - at, axis=-1) * self.R / b
                if far.min() < 1.9:
                    torn = far + rough[2:-2, 2:-2] * 0.2 + nz.noise(d[2:-2, 2:-2] * (self.R / b * 3.0)) * 0.35
                    burnt = L._smooth(1.75, 0.95, torn)[..., None]
                    col = col + (np.array([0.085, 0.072, 0.062]) + col * 0.13 - col) * burnt * 0.9
                    mix = mix + (np.array([0.0, 0.0, 1.0, 0.0]) - mix) * burnt * 0.8
        return col, mix, glow

    # ------------------------------------------------------------------ places
    def along(self, d, east_m=0.0, north_m=0.0):
        """The places so many metres east and north of another."""
        d = unit(d)
        e, n = east(d), north(d)
        return unit(d + (np.asarray(east_m, float)[..., None] * e + np.asarray(north_m, float)[..., None] * n) / self.R)

    def stand(self, d, step=0.8):
        """(height, normal, biome, how deep the sea is there) at one place."""
        d = unit(d)
        e, n = east(d), north(d)
        k = step / self.R
        h = self.elevation(unit(np.stack([d, d + e * k, d - e * k, d + n * k, d - n * k])))
        up = unit(d - e * (h[1] - h[2]) / (2 * step) - n * (h[3] - h[4]) / (2 * step))
        biome = S.BIOMES[int(self.planet.fields(d[None])["biome"][0])]
        return float(h[0]), up, biome, max(0.0, -float(h[0])) if self.sea else 0.0

    def dry(self, d, slope=0.2, tries=200, seed=0, spread=3.0e4):
        """A place on land, flat enough to build on, as near to d as was found (it looks further and further off)."""
        rng = np.random.default_rng(seed)
        best = None
        while True:
            r = spread * np.linspace(0.0, 1.0, tries) ** 1.5
            a = rng.uniform(0, 2 * math.pi, tries)
            at = self.along(d, np.cos(a) * r, np.sin(a) * r)
            h = self.elevation(at)
            steep, one = np.zeros(tries), np.ones(tries)
            for x, y in ((40, 0), (-40, 0), (0, 40), (0, -40)):
                steep = np.maximum(steep, np.abs(self.elevation(self.along(at, x * one, y * one)) - h))
            bad = np.maximum(0.0, steep - 40 * slope) + (np.maximum(0.0, 6.0 - h) * 10 if self.sea else 0.0)
            k = int(np.argmax(bad <= 0.0)) if (bad <= 0.0).any() else int(np.argmin(bad))
            if best is None or bad[k] < best[0]:
                best = bad[k], at[k]
            if best[0] <= 0.0 or spread > self.R * 2:
                return best[1]
            spread *= 4.0

    # ------------------------------------------------------------------ patches
    def morph(self, size):
        """Between which distances a patch's vertices slide to where the coarser one has them."""
        return SPLIT * size * 1.55, SPLIT * size * 1.95

    def select(self, eye, split=SPLIT, max_level=None, cull=True):
        return super().select(eye, split, max_level, cull)

    def _index(self):
        if self._tri is None:
            m = self.n + 1
            idx = np.arange(m * m).reshape(m, m)
            a, b, c, e = idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]
            grid = np.concatenate([np.stack(t, -1).reshape(-1, 3) for t in ((a, b, c), (a, c, e))])
            ring = np.concatenate([idx[0, :], idx[1:, -1], idx[-1, -2::-1], idx[-2:0:-1, 0]])
            k = len(ring)
            nxt = np.roll(np.arange(k), -1)
            tris = np.concatenate([np.stack([ring, m * m + nxt, ring[nxt]], -1),
                                   np.stack([ring, m * m + np.arange(k), m * m + nxt], -1)])
            self._tri, self._skirt = (grid, tris), ring
        return self._tri

    @staticmethod
    def _coarse(a):
        """What the patch twice as big has at each vertex of a grid (y, x, ...)."""
        b = a.copy()
        b[0::2, 1::2] = (a[0::2, :-1:2] + a[0::2, 2::2]) / 2
        b[1::2, 0::2] = (a[:-1:2, 0::2] + a[2::2, 0::2]) / 2
        b[1::2, 1::2] = (a[:-1:2, :-1:2] + a[2::2, 2::2]) / 2
        return b

    def arrays(self, key):
        """A patch for a GPU: key, level, size (metres), origin (float64, the planet's axes), radius (of a ball about
        the origin that holds it and its water), and per vertex pos, slide (how far off the coarser patch has it), nor,
        nor2 (its normal there), col, col2 (RGB, 0 to 1), mix (grass, sand, rock, snow, 0 to 1), glow (RGB); idx, wound to be seen
        from outside; sea: the water's (pos, slide), or None where there's none."""
        n = self.n
        d = self.directions(key, n, pad=2)
        size = self.patch_size(key[1])
        high = self.elevation(d)
        P = d * (self.R + high)[..., None]
        nor = np.zeros_like(P)
        nor[1:-1, 1:-1] = unit(np.cross(P[1:-1, 2:] - P[1:-1, :-2], P[2:, 1:-1] - P[:-2, 1:-1]))
        full, core = d, slice(2, -2)
        d, P, nor = d[core, core], P[core, core], nor[core, core]
        nor = np.where((np.sum(nor * d, -1) < 0)[..., None], -nor, nor)
        col, mix, glow = self._paint(full, high, np.sum(nor * d, -1), size / n)
        origin = P[n // 2, n // 2].copy()
        pos = P - origin
        grid, tris = self._index()
        ring = self._skirt
        slide = self._coarse(pos) - pos
        out = {"key": key, "level": key[1], "size": size, "origin": origin,
               "radius": float(np.linalg.norm(pos, axis=-1).max())}
        drop = d.reshape(-1, 3)[ring] * (size * 0.03 + 0.5)
        for name, a in (("pos", pos), ("slide", slide), ("nor", nor), ("nor2", self._coarse(nor)), ("col", col),
                        ("col2", self._coarse(col)), ("mix", mix), ("glow", glow)):
            a = a.reshape(-1, a.shape[-1])
            low = a[ring] - drop if name == "pos" else a[ring]
            out[name] = np.concatenate([a, low]).astype(np.float32)
        out["idx"] = np.concatenate([grid, tris]).astype(np.uint32)
        v = out["pos"][grid[0]]  # (which way round the grid goes depends on the face)
        if np.dot(np.cross(v[1] - v[0], v[2] - v[0]), d[0, 0]) < 0:
            out["idx"] = out["idx"][:, ::-1].copy()
        out["sea"] = None
        if self.liquid and np.linalg.norm(P, axis=-1).min() < self.R + 1.0:
            sea = d * self.R - origin
            out["sea"] = tuple(a.reshape(-1, 3).astype(np.float32) for a in (sea, self._coarse(sea) - sea))
            out["radius"] = max(out["radius"], float(np.linalg.norm(sea, axis=-1).max()))  # (far over a deep floor)
        return out
