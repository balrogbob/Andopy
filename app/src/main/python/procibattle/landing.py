"""Planet landing: from orbit down to the ground of a space.Planet. Needs numpy.

The planet's surface is a cube sphere cut into a quadtree of square patches.
Far off, a few big patches cover it; as the camera comes down, patches near
it split into four, down to a few hundred metres across, while far ones stay
coarse and those past the horizon drop out. Heights come from the planet's
own fields (space.Planet: the same continents, seas and biomes as its
texture from orbit) with finer fractal detail added at each scale.

At the landing site the ground is a region (procibattle.region) in the
style the site's biome calls for (space.SURFACES), populated by the existing
generators: towns, roads, farms and forests on settled worlds, alien plants,
crystals, vents and craters elsewhere, and a landing pad or a colony.
Inside the region's square the sphere is laid flat on the region's ground,
exactly, so the patches meet its chunks; outside, the two blend over a few
km back into the planet's curve.

    from procibattle import landing, space
    p = space.planet("terran", seed=4)
    site = landing.Landing(p, seed=4)            # picks a good spot (or lat=, lon=)
    site.biome, site.style, site.hazard           # "forest", "temperate", None
    keys = site.surface.select(eye)               # patches to draw from eye (planet frame, metres)
    patch = site.surface.patch(keys[0])            # origin, positions, normals, colours, indices...
    r = site.region()                              # the ground at the site: chunks, instances...
    site.zone                                      # the landing pad (and colony) placements
    for step in site.descent(8): ...               # a camera path from orbit to the pad
    img = site.view(site.descent(8)[3])            # a preview render of one step

Frames. The planet frame is metres from the planet's centre, +Y its north
pole (space.Planet directions times radius). The local frame is the
region's: metres, x east and z south on the region's map, y up, the origin
on the sea-level sphere under the site raised by `base` (the ground level
the region sits at). to_local() and to_planet() convert points; directions
go through local_axes().
"""

import math

import numpy as np

from . import region as R
from . import space as S
from .noise import rng_for

# cube faces: (normal, u axis, v axis) with u x v = normal (outward winding)
FACES = [
    (np.array([1.0, 0, 0]), np.array([0, 0, -1.0]), np.array([0, 1.0, 0])),
    (np.array([-1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, 1.0, 0])),
    (np.array([0, 1.0, 0]), np.array([1.0, 0, 0]), np.array([0, 0, -1.0])),
    (np.array([0, -1.0, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0])),
    (np.array([0, 0, 1.0]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0])),
    (np.array([0, 0, -1.0]), np.array([-1.0, 0, 0]), np.array([0, 1.0, 0])),
]

#  land: metres from the sea to the highest peak; sea: deepest sea floor (metres);
#  rough: fine detail (share of a wavelength); liquid: what fills the seas
RELIEF = {
    "terran": dict(land=8000.0, sea=6000.0, rough=0.006), "ocean": dict(land=4000.0, sea=7000.0, rough=0.005),
    "jungle": dict(land=6000.0, sea=5000.0, rough=0.006), "desert": dict(land=7000.0, sea=3000.0, rough=0.006),
    "arid": dict(land=14000.0, sea=0.0, rough=0.008), "ice": dict(land=6000.0, sea=3000.0, rough=0.005),
    "tundra": dict(land=5000.0, sea=4000.0, rough=0.005), "lava": dict(land=9000.0, sea=2000.0, rough=0.008),
    "toxic": dict(land=5000.0, sea=3000.0, rough=0.005), "barren": dict(land=10000.0, sea=0.0, rough=0.009),
    "crystal": dict(land=9000.0, sea=0.0, rough=0.008), "city": dict(land=5000.0, sea=4000.0, rough=0.004),
}
LIQUID = {"lava": "lava", "toxic": "toxic"}  # kinds whose seas are not water
LIQUID_COLOURS = {"water": (36, 86, 140), "lava": (255, 110, 30), "toxic": (120, 150, 30)}
STAGES = ["space", "orbit", "high", "low", "ground"]
DENSITY = {"terran": 5500.0, "ocean": 4600.0, "jungle": 5300.0, "desert": 5000.0, "arid": 3900.0, "ice": 2600.0,
           "tundra": 4800.0, "lava": 5800.0, "toxic": 5200.0, "barren": 3300.0, "crystal": 4200.0, "city": 5500.0}
G = 6.674e-11
# the region style of worlds without life (their biomes' SURFACES styles assume plants)
# the ground lifeless worlds are known for (default sites prefer it, so the region fits round it)
SIGNATURE = {"desert": "desert", "arid": "rust_dust", "ice": "snow", "tundra": "tundra", "lava": "basalt",
             "toxic": "toxic_land", "barren": "crater_dust", "crystal": "crystal"}
LIFELESS = {"desert": "dust", "arid": "rust", "ice": "frozen", "tundra": "frozen", "lava": "volcanic",
            "toxic": "toxic", "barren": "barren", "crystal": "crystal"}


def _smooth(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def _rotations(n, seed):
    rng = rng_for("landing-rot", seed)
    out = []
    for _ in range(n):
        q, _r = np.linalg.qr(rng.normal(size=(3, 3)))
        out.append(q)
    return out


# --------------------------------------------------------------------------- the surface


class Surface:
    """A planet's ground as a quadtree of cube-sphere patches (see the module doc).
    Heights are metres above the planet's sea level; positions are metres in the
    planet frame."""
    rise = 0.0  # how soon the land climbs from the shore

    def __init__(self, planet, finest=400.0, detail=None):
        if planet.gas:
            raise ValueError(f"a {planet.kind} has no ground to land on")
        self.planet = planet
        self.R = planet.radius_km * 1000.0
        rel = RELIEF.get(planet.kind, RELIEF["barren"])
        self.land, self.depth, self.rough = rel["land"], rel["sea"], rel["rough"]
        self.sea = planet.k["sea"] or 0.0
        self.liquid = LIQUID.get(planet.kind, "water") if self.sea else None
        # the finest patch about `finest` metres across
        self.face_m = self.R * math.pi / 2
        self.max_level = int(max(2, math.ceil(math.log2(self.face_m / finest))))
        self._f0 = 40.0
        self.octaves = int(detail or max(4, math.ceil(math.log2(self.R / (self._f0 * 12.0)))))
        self._rot = _rotations(self.octaves, planet.seed * 31 + 5)
        self._ranks = np.sort(planet._height(S.fibonacci(6000)))
        self.site = None   # set by Landing: the flattened region at the landing site
        self._patches = {}
        self._bounds = {}

    # ---- heights

    def elevation(self, d):
        """Metres above sea level in unit directions d (..., 3), without the site."""
        d = np.asarray(d, float)
        p = self.planet
        h = p._height(d)
        rank = np.interp(h, self._ranks, np.linspace(0.0, 1.0, len(self._ranks)))
        if self.sea:  # most land low, a little of it high (peaks), seas shelving down
            up = np.clip((rank - self.sea) / max(1e-6, 1 - self.sea), 0, 1)
            down = np.clip((self.sea - rank) / max(self.sea, 1e-6), 0, 1)
            rise = self.rise * up + (1.0 - self.rise) * up ** 2.6
            base = np.where(rank >= self.sea, rise * self.land, -(down ** 0.7) * self.depth)
            high = up
        else:
            base = rank ** 2.0 * self.land
            high = rank
        return base + self.detail(d, rank) * (0.35 + 0.65 * high)[...]

    def detail(self, d, rank=None):
        """Fractal detail from tens of km down to tens of metres (metres)."""
        nz = self.planet.noise
        out = np.zeros(d.shape[:-1])
        f = self._f0
        for k in range(self.octaves):
            q = (d @ self._rot[k].T) * f + 9.1 * k
            n = nz.noise(q)
            if k < 3:
                n = (1.0 - np.abs(n)) * 1.4 - 0.7  # ridges for the big shapes
            out = out + n * (self.rough * self.R / f)
            f *= 2.0
        if rank is not None and self.sea:
            out = out * np.where(rank < self.sea, 0.35, 1.0)  # smoother sea floors
        return out

    # ---- positions (with the site laid flat)

    def positions(self, d):
        """Planet-frame points of the ground (metres) in unit directions d, and the
        weight (0..1) with which the landing site's flat region holds each."""
        d = np.asarray(d, float)
        free = d * (self.R + self.elevation(d))[..., None]
        if self.site is None:
            return free, np.zeros(d.shape[:-1])
        s = self.site
        up, ex, sz = s.axes
        cos = d @ up
        ahead = cos > 1e-3
        g = d / np.where(ahead, cos, 1.0)[..., None] * self.R  # gnomonic: onto the tangent plane at sea level
        x, z = g @ ex, g @ sz
        w = s.weight(x, z) * ahead
        if not w.any():
            return free, w
        y = s.local_height(x, z)
        flat = up * (self.R + s.base + y)[..., None] + ex * x[..., None] + sz * z[..., None]
        return free * (1 - w[..., None]) + flat * w[..., None], w

    def height(self, d):
        """Metres above sea level of the ground in directions d (the site included)."""
        p, _ = self.positions(d)
        return np.linalg.norm(p, axis=-1) - self.R

    # ---- the quadtree

    def patch_size(self, level):
        return self.face_m / (1 << level)

    def directions(self, key, n=16, pad=0):
        """Unit directions of a patch's (n+1) x (n+1) grid (pad extra rings round it)."""
        f, level, i, j = key
        N, U, V = FACES[f]
        k = 1 << level
        a = (np.arange(-pad, n + pad + 1) / n + i) / k * 2.0 - 1.0
        b = (np.arange(-pad, n + pad + 1) / n + j) / k * 2.0 - 1.0
        A, B = np.meshgrid(np.tan(a * math.pi / 4), np.tan(b * math.pi / 4))
        return _unit(N + U * A[..., None] + V * B[..., None])

    def _bound(self, key):
        if key not in self._bounds:
            c = self.directions(key, 1)
            centre = _unit(c.mean((0, 1)))
            ang = float(np.arccos(np.clip(c.reshape(-1, 3) @ centre, -1, 1)).max())
            if len(self._bounds) > 20000:
                self._bounds.clear()
            self._bounds[key] = (centre, ang)
        return self._bounds[key]

    def select(self, eye, split=1.6, max_level=None, cull=True):
        """Patch keys (face, level, i, j) to draw from `eye` (planet frame, metres):
        a patch splits while the eye is within split x its size of it, down to
        max_level; with cull, patches past the horizon are left out."""
        eye = np.asarray(eye, float)
        top = self.max_level if max_level is None else max_level
        dist = float(np.linalg.norm(eye))
        e = eye / dist
        ground = self.R + float(self.height(e[None])[0])  # patches near the eye lie about this far out
        horizon = math.acos(min(1.0, self.R / max(dist, self.R + 1.0)))
        slack = math.acos(self.R / (self.R + self.land * 0.5))  # mountains show over it
        out, stack = [], [(f, 0, 0, 0) for f in range(6)]
        while stack:
            key = stack.pop()
            centre, ang = self._bound(key)
            theta = math.acos(max(-1.0, min(1.0, float(centre @ e))))
            if cull and theta - ang > horizon + slack:
                continue
            size = self.patch_size(key[1])
            near = np.linalg.norm(eye - centre * ground) - ang * ground
            if key[1] < top and near < split * size:
                f, lv, i, j = key
                stack += [(f, lv + 1, 2 * i + a, 2 * j + b) for a in (0, 1) for b in (0, 1)]
            else:
                out.append(key)
        return out

    def patch(self, key, n=16, skirt=True, sink=True):
        """One patch as arrays for a GPU: {"key", "level", "size" (metres),
        "origin" (planet frame, float64: positions are relative to it),
        "positions", "normals" (float32), "colours" (uint8 RGB), "biomes" (index
        into space.BIOMES), "site" (0..1 held by the landing region), "indices"
        (uint32 triangles, outward), "water" (the sea surface over it, or None)}.
        With sink, ground the site's region holds sits a little below it, so the
        region's own (finer) chunks drawn there win the depth test."""
        return self.patches([key], n, skirt, sink)[0]

    def patches(self, keys, n=16, skirt=True, sink=True):
        """patch() for many keys at once (built together: far faster than one by one)."""
        ver = self.site is not None and self.site.version
        ck = [(k, n, skirt, sink, ver) for k in keys]
        todo = list(dict.fromkeys(k for k, c in zip(keys, ck) if c not in self._patches))
        if len(self._patches) + len(todo) > 1500:
            keep = set(ck)
            self._patches = {c: v for c, v in self._patches.items() if c in keep}
        for s in range(0, len(todo), 96):
            for key, out in zip(todo[s:s + 96], self._build(todo[s:s + 96], n, skirt, sink)):
                self._patches[(key, n, skirt, sink, ver)] = out
        return [self._patches[c] for c in ck]

    def _build(self, keys, n, skirt, sink):
        d = np.stack([self.directions(k, n, pad=1) for k in keys])           # K, n+3, n+3, 3
        size = np.array([self.patch_size(k[1]) for k in keys])[:, None, None]
        P, W = self.positions(d)
        # normals from the padded grid, so neighbouring patches shade alike
        du = P[:, 1:-1, 2:] - P[:, 1:-1, :-2]
        dv = P[:, 2:, 1:-1] - P[:, :-2, 1:-1]
        nor = _unit(np.cross(du, dv))
        core = d[:, 1:-1, 1:-1]
        nor = np.where((np.sum(nor * core, -1) < 0)[..., None], -nor, nor)
        P, W, d = P[:, 1:-1, 1:-1], W[:, 1:-1, 1:-1], core
        if sink and W.any():
            P = P - d * (W * (2.0 + size / n * 0.08))[..., None]
        f = self.planet.fields(d)
        col = f["colour"]
        steep = _smooth(0.82, 0.6, np.sum(nor * d, -1))
        rock = np.array(S.BIOME_COLOURS["bare_rock"], float)
        col = col + (rock - col) * (steep * 0.7)[..., None]
        if self.site is not None:
            up = self.site.axes[0]
            sel = (d @ up) > math.cos(min(math.pi / 2, (self.site.reach * 1.5 + self.site.blend * 8.0) / self.R * 1.5))
            if sel.any():
                c, w = self.site.colours(P[sel])
                col[sel] = col[sel] + (c - col[sel]) * w[:, None]
        shade = 0.92 + 0.16 * np.clip(self.planet.noise.noise(d * 900.0) + 0.5, 0, 1)
        col = np.clip(col * shade[..., None], 0, 255)
        m = n + 1
        idx = np.arange(m * m).reshape(m, m)
        a, b, c, e = idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]
        grid = np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, e], -1).reshape(-1, 3)])
        ring = np.concatenate([idx[0, :], idx[1:, -1], idx[-1, -2::-1], idx[-2:0:-1, 0]])
        kk = len(ring)
        nxt = np.roll(np.arange(kk), -1)
        skirt_tris = np.concatenate([np.stack([ring, ring[nxt], m * m + nxt], -1),
                                     np.stack([ring, m * m + nxt, m * m + np.arange(kk)], -1)])
        lowest = np.linalg.norm(P, axis=-1).min(axis=(1, 2))
        out = []
        for q, key in enumerate(keys):
            pos = P[q].reshape(-1, 3)
            nrm = nor[q].reshape(-1, 3)
            cols = col[q].reshape(-1, 3)
            bio = f["biome"][q].reshape(-1)
            site = W[q].reshape(-1)
            tris = grid.copy()
            if skirt:  # a curtain round the edge, hanging down, hides cracks between levels
                drop = self.patch_size(key[1]) * 0.04 + 5.0
                low = pos[ring] - _unit(pos[ring]) * drop
                pos = np.concatenate([pos, low])
                nrm = np.concatenate([nrm, nrm[ring]])
                cols = np.concatenate([cols, cols[ring]])
                bio = np.concatenate([bio, bio[ring]])
                site = np.concatenate([site, site[ring]])
                tris = np.concatenate([tris, skirt_tris])
            v = pos[tris]  # outward winding
            fn = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
            flip = np.sum(fn * v.mean(1), -1) < 0
            tris[flip] = tris[flip][:, ::-1]
            origin = P[q, n // 2, n // 2].astype(np.float64)
            water = None
            if self.liquid and lowest[q] < self.R + 0.5:
                wp = (d[q] * self.R).reshape(-1, 3) - origin
                water = {"positions": wp.astype(np.float32), "indices": tris[:2 * n * n].astype(np.uint32),
                         "colour": LIQUID_COLOURS[self.liquid]}
            out.append({"key": key, "level": key[1], "size": self.patch_size(key[1]), "origin": origin,
                        "positions": (pos - origin).astype(np.float32), "normals": nrm.astype(np.float32),
                        "colours": cols.astype(np.uint8), "biomes": bio.astype(np.int16),
                        "site": site.astype(np.float32), "indices": tris.astype(np.uint32), "water": water})
        return out

    def patch_model(self, key, n=16):
        """A patch as a Model in the space atlas: each triangle in its biome's tile
        (positions relative to meta["origin"])."""
        from .mesh import Mesh, Model, uv_density
        p = self.patch(key, n, skirt=True)
        pos, tri, bio = p["positions"].astype(float), p["indices"], p["biomes"]
        mesh = Mesh()
        with uv_density(max(1.0, p["size"] / n)):
            for t in tri:
                b = S.BIOMES[int(np.bincount(bio[t]).argmax())]
                c = pos[t].mean(0) + p["origin"]
                mesh.poly([tuple(pos[k]) for k in t], b, outward=tuple(c / np.linalg.norm(c) * 1e9 - p["origin"]))
        m = Model(f"patch_{'_'.join(map(str, key))}", {"atlas": "space", "kind": "planet_patch",
                                                      "origin": [float(v) for v in p["origin"]], "key": list(key)})
        m.add("ground", mesh)
        if p["water"] is not None:
            w = Mesh()
            wp = p["water"]["positions"].astype(float)
            mat = {"water": "ocean", "lava": "lava", "toxic": "toxic_sea"}[self.liquid]
            with uv_density(max(1.0, p["size"] / n)):
                for t in p["water"]["indices"]:
                    c = wp[t].mean(0) + p["origin"]
                    w.poly([tuple(wp[k]) for k in t], mat, outward=tuple(c / np.linalg.norm(c) * 1e9 - p["origin"]))
            m.add("sea", w)
        return m


# --------------------------------------------------------------------------- the landing site


class _Site:
    """The flat region at a landing site, as the Surface sees it."""

    def __init__(self, landing):
        self.landing = landing
        self.axes = landing.axes
        self.base = landing.base
        self.version = 0
        self.reach = landing.reach      # metres from the centre the region (or regions) cover
        self.blend = landing.blend

    def weight(self, x, z):
        m = np.maximum(np.abs(x), np.abs(z))
        return _smooth(self.reach + self.blend, self.reach, m)

    def tint(self, x, z):
        """How much of the region's ground colour far patches take (wider and rounder than weight)."""
        return _smooth(self.reach * 1.5 + self.blend * 8.0, self.reach, np.hypot(x, z))

    def local_height(self, x, z):
        return self.landing.ground(x, z)

    def colours(self, P):
        """(ground colour, tint weight) at planet-frame points P."""
        up, ex, sz = self.axes
        L = P - up * (self.landing.surface.R + self.base)
        x, z = L @ ex, L @ sz
        near = self.landing.ground_colour(x, z)
        mean = self.landing.ground_colour_mean()
        w = self.weight(x, z)
        return near * w[..., None] + mean * (1 - w[..., None]), np.maximum(self.tint(x, z), w)


class Landing:
    """A place to land on a planet (see the module doc).

    planet: a space.Planet (or a kind for space.planet(kind, seed)); lat, lon:
    the site in degrees (None: sites() picks a good one); size: the region's
    cells (8 m each; 256 is 2 km); regions: how many regions out from the
    centre one to lay flat (0: just it, 1: a 3 x 3 block); blend: metres over
    which the flat ground bends back into the planet; era: the settlers' era
    on inhabited worlds (None: by seed); colony: put a colony round the pad
    (None: on worlds nobody lives on)."""

    def __init__(self, planet, lat=None, lon=None, seed=0, size=256, regions=0, blend=3000.0, era=None,
                 colony=None, finest=400.0):
        if isinstance(planet, str):
            planet = S.planet(planet, seed)
        self.planet, self.seed = planet, seed
        self.surface = Surface(planet, finest)
        rng = rng_for("landing", planet.kind, planet.seed, seed)
        if lat is None or lon is None:
            pick = sites(planet, 1, seed)[0]
            lat, lon = pick["lat"], pick["lon"]
        self.lat, self.lon = float(lat), float(lon)
        self.dir = S.direction(np.array(self.lat), np.array(self.lon)).astype(float)
        self.biome, surf = planet.biome_at(self.lat, self.lon)
        surf = surf or ("plains", None, None)
        self.landscape = surf[0]
        self.style = surf[1] or "barren"
        self.hazard = surf[2] or (None if planet.atmosphere else "vacuum")
        if not planet.k.get("life"):
            self.style = LIFELESS.get(planet.kind, "barren")
        self.theme = getattr(planet, "theme", None)
        # a race's world: their own ground, and their settlements (procibattle.settlement), built
        # their way as far along as they are: tribal villages on worlds nobody else has settled
        self.race = self.theme if self.theme in S.RACES and getattr(planet, "era", None) else None
        self.style = S.THEME_STYLES.get(self.theme, {}).get(self.style, self.style)
        self.inhabited = bool(self.race) or (planet.inhabited and not R.STYLES[self.style].get("flora"))
        if self.race and era is None:
            era = planet.era
        if era is None:
            era = "cyber" if planet.kind == "city" else ["modern", "modern", "western", "medieval", "cyber"][
                int(rng.integers(5))]
        self.era = era
        self.colony = (not planet.inhabited) if colony is None else bool(colony)
        self.size, self.regions, self.blend = int(size) // R.CHUNK * R.CHUNK, int(regions), float(blend)
        self.span = self.size * R.CELL
        self.reach = self.span * (self.regions + 0.5)
        self.region_seed = int(rng.integers(100000))
        self.at = R.find_place(self.style, self.region_seed, self.size)
        # local axes: y up, x east and z south on the region's map (right-handed)
        up = self.dir
        north = _unit(np.array([0.0, 1.0, 0.0]) - up * up[1]) if abs(up[1]) < 0.999 else np.array([0.0, 0.0, -1.0])
        east = _unit(np.cross(north, up))
        self.axes = (up, east, -north)
        # the region sits at the planet's ground level here (sea level on the coast)
        raw = float(self.surface.elevation(self.dir[None])[0])
        self.base = 0.0 if (self.surface.sea and raw < 150.0) else max(raw, 0.0)
        self._regions = {}
        self.zone = None
        self.surface.site = _Site(self)
        self._make_zone(rng)
        self.surface.site.version += 1

    # ---- frames

    def local_axes(self):
        """(up, east, south) unit vectors in the planet frame."""
        return self.axes

    @property
    def origin(self):
        return self.dir * (self.surface.R + self.base)

    def to_local(self, p):
        up, ex, sz = self.axes
        q = np.asarray(p, float) - self.origin
        return np.stack([q @ ex, q @ up, q @ sz], -1)

    def to_planet(self, p):
        up, ex, sz = self.axes
        p = np.asarray(p, float)
        return self.origin + p[..., :1] * ex + p[..., 1:2] * up + p[..., 2:3] * sz

    def altitude(self, p):
        """Metres above the ground under planet-frame point p."""
        p = np.asarray(p, float)
        d = p / np.linalg.norm(p)
        return float(np.linalg.norm(p) - self.surface.R - self.surface.height(d[None])[0])

    def stage(self, altitude):
        """What to draw at an altitude (metres): "space" (the planet as one body,
        far off), "orbit" (big patches, the cloud shell), "high" (patches down to
        km), "low" (patches and the region's chunks round the site) or "ground"
        (the region's chunks, sky and haze; patches only on the horizon)."""
        R_ = self.surface.R
        if altitude > R_ * 2.0:
            return "space"
        if altitude > R_ * 0.08:
            return "orbit"
        if altitude > 25000.0:
            return "high"
        if altitude > 1500.0:
            return "low"
        return "ground"

    # ---- the ground at the site

    def region(self, ax=0, az=0):
        """The region ax, az regions east and south of the centre one (built once)."""
        key = (ax, az)
        if key not in self._regions:
            settle = None if self.inhabited else {}
            self._regions[key] = R.generate(self.style, self.era, self.region_seed, size=self.size,
                                            at=(self.at[0] + ax, self.at[1] + az), settlements=settle, race=self.race)
            if key == (0, 0) and self.zone is not None:
                self._clear_zone(self._regions[key])
        return self._regions[key]

    def wildlife(self, ax=0, az=0, density=1.0):
        """The animals of a region of a themed world (procibattle.alien): herds
        of the world's species where they would live, away from the landing
        zone ([] on worlds with no theme). See alien.populate."""
        if not self.theme:
            return []
        from . import alien
        keep = None
        if (ax, az) == (0, 0) and self.zone is not None:
            keep = (self.zone["centre"], self.zone["radius"] + 30.0)
        return alien.populate(self.region(ax, az), self.theme, self.planet.seed, seed=self.seed * 31 + ax * 7 + az,
                              density=density, keep_clear=keep, era=getattr(self.planet, "era", None))

    def residents(self, ax=0, az=0, density=1.0):
        """The folk of a race's settlements in a region: townsfolk before their
        buildings, traders at the markets, guards where the roads come in
        ([] on worlds without a race). See settlement.residents."""
        if not self.race:
            return []
        from . import settlement
        return settlement.residents(self.region(ax, az), self.planet.seed, seed=self.seed * 31 + ax * 7 + az,
                                    density=density)

    def _which(self, x, z):
        return (np.floor((np.asarray(x) + self.span / 2) / self.span).astype(int),
                np.floor((np.asarray(z) + self.span / 2) / self.span).astype(int))

    def ground(self, x, z):
        """Local ground height (y) at local x, z: the regions' ground inside them,
        the world's terrain of the region style round them."""
        x, z = np.asarray(x, float), np.asarray(z, float)
        wx = x + (self.at[0] + 0.5) * self.span
        wz = z + (self.at[1] + 0.5) * self.span
        h, _, _, _ = R.terrain(wx, wz, self.region_seed, self.style)
        ai, aj = self._which(x, z)
        lim = self.regions
        inside = (np.abs(ai) <= lim) & (np.abs(aj) <= lim)
        if inside.any():
            for a in range(-lim, lim + 1):
                for b in range(-lim, lim + 1):
                    sel = inside & (ai == a) & (aj == b)
                    if sel.any():
                        r = self.region(a, b)
                        h = np.where(sel, r.height_at(x - a * self.span, z - b * self.span), h)
        return h

    def ground_colour(self, x, z):
        """Float RGB of the ground's material at local x, z (for far patches)."""
        from .atlas import layout
        wc = layout("wilds").colours
        r = self.region()
        pal = r.spec["palette"]
        table = np.array([wc[R.ground_material(pal, r.era, t)] for t in R.TYPES], float)
        liquid = r.spec.get("liquid", "water")
        if liquid:
            table[R.T["water"]] = table[R.T["river"]] = LIQUID_COLOURS[liquid]
        i = np.clip(np.floor((np.asarray(x) + r.half) / R.CELL).astype(int), 0, r.size - 1)
        j = np.clip(np.floor((np.asarray(z) + r.half) / R.CELL).astype(int), 0, r.size - 1)
        return table[r.types[j, i]]

    def ground_colour_mean(self):
        if getattr(self, "_mean", None) is None:
            g = np.linspace(-self.span / 2, self.span / 2, 48)
            X, Z = np.meshgrid(g, g)
            self._mean = self.ground_colour(X, Z).reshape(-1, 3).mean(0)
        return self._mean

    def chunk(self, ci, cj, ax=0, az=0, ground=True):
        """One chunk of a region (see region.Region.chunk: the centre region's
        include the landing zone), with "offset": where the region's origin is
        in the local frame."""
        c = self.region(ax, az).chunk(ci, cj, ground=ground)
        c["offset"] = [ax * self.span, 0.0, az * self.span]
        return c

    def instances(self, ax=0, az=0):
        """Every placed asset of a region (the landing zone's pieces among them)."""
        return self.region(ax, az).instances()

    def zone_model(self, nature=True, layout=None):
        """The chunk with the landing pad, built into one prefab (see region.Region.chunk_model;
        layout defaults to the era's on settled worlds, "space" on alien ground, else "wilds")."""
        ci, cj = self.zone["placements"][0]["chunk"]
        layout = layout or ("space" if R.STYLES[self.style].get("flora") else None if self.inhabited else "wilds")
        m = self.region().chunk_model(ci, cj, layout=layout, nature=nature)
        m.meta["landing"] = self.info()
        return m

    def write(self, out, chunks="zone", engine="gltf", **kw):
        """Write the site's centre region with region.write (chunks: "zone" for the
        chunks round the pad, "all", or a list), plus landing.json (info())."""
        import json
        import os
        r = self.region()
        if chunks == "zone":
            ci, cj = self.zone["placements"][0]["chunk"]
            n = r.size // R.CHUNK
            chunks = [(a, b) for b in range(cj - 1, cj + 2) for a in range(ci - 1, ci + 2) if 0 <= a < n and 0 <= b < n]
        R.write(r, out, chunks=chunks, engine=engine, **kw)
        with open(os.path.join(out, "landing.json"), "w") as f:
            json.dump(self.info(), f, indent=1, default=float)
        return out

    # ---- the landing zone

    def _make_zone(self, rng):
        r = self.region()
        # the flattest dry ground near the middle, away from buildings
        n = r.size
        jj, ii = np.mgrid[0:n, 0:n]
        mid = (n - 1) / 2
        dist = np.hypot(ii - mid, jj - mid)
        ok = np.isnan(r.water) & ~np.isin(r.types, list(R.BUILT)) & (r.types != R.T["rock"])
        k = 5
        slope = np.pad(r.slope, k, mode="edge")
        worst = np.max([slope[k + a:k + a + n, k + b:k + b + n] for a in (-k, 0, k) for b in (-k, 0, k)], 0)
        off = np.hypot((ii % R.CHUNK) - (R.CHUNK - 1) / 2, (jj % R.CHUNK) - (R.CHUNK - 1) / 2)  # whole in one chunk
        score = worst * 40.0 + dist / n * 3.0 + (~ok) * 100.0 + off * 0.4
        for s in r.settlements:
            i0, j0, i1, j1 = s.rect
            score[max(0, j0 - 4):j1 + 4, max(0, i0 - 4):i1 + 4] += 50.0
        j, i = np.unravel_index(int(np.argmin(score)), score.shape)
        x, z = r.cell_xz(i, j)
        pad_r = 12.0
        reach = 60.0 if self.colony else pad_r + 6.0
        # flatten the ground under the zone
        vi = np.arange(n + 1) * R.CELL - r.half
        VX, VZ = np.meshgrid(vi, vi)
        dd = np.hypot(VX - x, VZ - z)
        level = float(np.median(r.heights[dd < reach]))
        w = _smooth(reach + 24.0, reach, dd)
        r.heights = r.heights * (1 - w) + level * w
        r.rough = r.rough * (1 - w)
        cells = np.hypot(*np.meshgrid(r.cell_xz(np.arange(n), 0)[0] - x, r.cell_xz(0, np.arange(n))[1] - z)) < reach
        r.types[cells & ok] = R.T["site"]
        r.cell_h = np.where(cells, level, r.cell_h)
        placements = []
        seed = int(rng.integers(1 << 30))
        turn = float(rng.uniform(0, 2 * math.pi))
        pad = R._placement("landing/outpost", "colony" if self.colony else "landing_pad", seed, {}, (x, level, z),
                           turn, role="landing_zone")
        placements.append(pad)
        ship = R._placement("walkable/spaceship", ["shuttle", "explorer", "freighter"][int(rng.integers(3))],
                            seed + 1, {}, (x, level + 0.5, z), turn + math.pi / 2, role="ship")
        placements.append(ship)
        for p in placements:
            p["chunk"] = [int((p["pos"][0] + r.half) // (R.CHUNK * R.CELL)),
                          int((p["pos"][2] + r.half) // (R.CHUNK * R.CELL))]
        self.zone = {"centre": [round(x, 2), round(level, 2), round(z, 2)], "radius": reach, "pad_top": level + 0.5,
                     "placements": placements, "colony": self.colony}
        self._clear_zone(r)
        r.placed = sorted(r.placed + placements, key=lambda p: (p["chunk"][1], p["chunk"][0]))

    def _in_zone(self, p):
        c = self.zone["centre"]
        return p.get("role") not in ("landing_zone", "ship") and \
            math.hypot(p["pos"][0] - c[0], p["pos"][2] - c[2]) < self.zone["radius"] + 6.0

    def _clear_zone(self, r):
        r.placed = [p for p in r.placed if not self._in_zone(p)]
        r._scatter_cache.clear()
        orig = R.Region._nature

        def nature(ci, cj, _r=r):
            return [p for p in orig(_r, ci, cj) if not self._in_zone(p)]
        r._nature = nature

    # ---- the world round the site

    def gravity(self):
        """Surface gravity (m/s^2) for the planet's size and kind."""
        rho = DENSITY.get(self.planet.kind, 4500.0)
        return round(4.0 / 3.0 * math.pi * G * rho * self.surface.R, 2)

    def info(self):
        p = self.planet
        return {"planet": p.kind, "seed": p.seed, "lat": round(self.lat, 4), "lon": round(self.lon, 4),
                "biome": self.biome, "region_style": self.style, "landscape": self.landscape, "hazard": self.hazard,
                "era": self.era if self.inhabited else None, "inhabited": self.inhabited, "colony": self.colony,
                "theme": self.theme, "race": self.race, "race_era": getattr(self.planet, "era", None),
                "base": round(self.base, 1), "radius_m": round(self.surface.R), "gravity": self.gravity(),
                "atmosphere": p.atmosphere is not None, "liquid": self.surface.liquid, "zone": self.zone,
                "day_hours": round(p.day_hours, 2), "region_size_m": self.span, "regions": self.regions}

    def sky(self, sun_elevation=50.0, sun_azimuth=140.0, seed=0):
        """The sky seen from the ground: a sky.Sky tinted by the planet's air
        (its colour, clouds as the planet has them), or for worlds without air,
        a space.SpaceSky with the sun in it."""
        if self.planet.atmosphere is None:
            sun_d = np.array([math.cos(math.radians(sun_elevation)) * math.sin(math.radians(sun_azimuth)),
                              math.sin(math.radians(sun_elevation)),
                              math.cos(math.radians(sun_elevation)) * math.cos(math.radians(sun_azimuth))])
            return S.sky("deep", seed, sun=(sun_d, 5800.0, 0.6))
        from . import sky as SK
        s = SK.Sky("day", seed, cover=min(0.9, self.planet.cloud_cover * 1.1), sun=(sun_elevation, sun_azimuth))
        a = np.array(self.planet.atmosphere, float)
        s.p = dict(s.p)
        s.p["zenith"] = tuple(np.clip(a * 0.55, 0, 255))
        s.p["horizon"] = tuple(np.clip(a * 0.55 + 110, 0, 255))
        if self.planet.kind in ("lava", "toxic"):
            s.p["cloud"] = tuple(np.clip(a * 0.8 + 40, 0, 255))
            s.p["shade"] = tuple(np.clip(a * 0.5, 0, 255))
        return s

    def haze(self):
        """(colour 0..255, metres for the air to thin out a view by e) or None without air."""
        if self.planet.atmosphere is None:
            return None
        a = np.array(self.planet.atmosphere, float)
        thick = {"toxic": 0.25, "lava": 0.4, "jungle": 0.7}.get(self.planet.kind, 1.0)
        return tuple(np.clip(a * 0.5 + 120, 0, 255)), 60000.0 * thick

    # ---- a way down

    def descent(self, steps=8, start=None, end=40.0):
        """Camera steps from far out (start metres up; three radii by default) down to
        `end` metres over the landing pad: a list of {"pos", "look" (planet frame),
        "local", "altitude", "stage"}. The path comes in from the south at a slant,
        so the site rises over the horizon and the pad is in view at the end."""
        R_ = self.surface.R
        start = float(start or R_ * 3.0)
        up, ex, sz = self.axes
        zone = self.to_planet(np.array(self.zone["centre"], float))
        out = []
        for k in range(steps):
            t = k / max(1, steps - 1)
            alt = math.exp(math.log(start) * (1 - t) + math.log(end) * t)
            back = min(0.9, alt * 1.4 / R_)          # how far south of the pad (radians)
            d = _unit(self.dir * math.cos(back) + sz * math.sin(back))
            pos = d * (R_ + self.base + self.zone["centre"][1] + alt)
            if back < 0.01:                          # close in: flat ground, offset in metres
                pos = zone + up * alt + sz * alt * 1.4
            look = np.zeros(3) if alt > R_ else zone
            ground = self.altitude(pos)
            out.append({"pos": pos, "look": look, "local": self.to_local(pos), "altitude": ground,
                        "stage": self.stage(ground)})
        return out

    # ---- a preview

    def view(self, step, width=480, height=270, fov=60.0, chunks=2, nature=True, sun=(0.4, 0.7, 0.55)):
        """A preview render (RGB uint8) from a descent() step (or any {"pos", "look"}):
        patches by the quadtree, the region's chunks and what stands on them near
        the ground, sky and haze. Slow-ish pure numpy: for docs and checks."""
        from . import preview
        return preview.landing_view(self, step, width, height, fov, chunks, nature, sun)


def sites(planet, n=6, seed=0, avoid=("deep_ocean", "ocean", "ice_sea", "toxic_sea", "lava")):
    """n landing sites on a planet: dicts of lat, lon, biome, region style; on
    land that suits a lander (not seas or lava), spread over the biomes."""
    if isinstance(planet, str):
        planet = S.planet(planet, seed)
    rng = rng_for("sites", planet.kind, planet.seed, seed)
    d = S._unit(rng.normal(size=(600, 3)))
    f = planet.fields(d)
    names = [S.BIOMES[int(b)] for b in f["biome"]]
    good = [k for k, b in enumerate(names) if b not in avoid and abs(d[k, 1]) < 0.85] or list(range(len(names)))
    if not planet.k.get("life") and planet.kind in SIGNATURE:  # its own ground first
        good.sort(key=lambda k: names[k] != SIGNATURE[planet.kind])
    out, seen = [], {}
    for k in good:
        if len(out) >= n:
            break
        b = names[k]
        if seen.get(b, 0) > len(out) // max(1, len(set(names[g] for g in good))):
            continue
        seen[b] = seen.get(b, 0) + 1
        la, lo = S.lat_lon(d[k])
        surf = S.SURFACES.get(b) or ("plains", "barren", None)
        out.append({"lat": round(float(la), 4), "lon": round(float(lo), 4), "biome": b, "style": surf[1],
                    "landscape": surf[0], "hazard": surf[2]})
    k = 0
    while len(out) < n:
        g = good[k % len(good)]
        la, lo = S.lat_lon(d[g])
        b = names[g]
        surf = S.SURFACES.get(b) or ("plains", "barren", None)
        out.append({"lat": round(float(la), 4), "lon": round(float(lo), 4), "biome": b, "style": surf[1],
                    "landscape": surf[0], "hazard": surf[2]})
        k += 1
    return out
