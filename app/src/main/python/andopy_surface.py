"""Surface weather for any ground: snow that piles up and settles, ice on still water, glaze where wet
ground freezes, puddles where snow melts (or rain falls) faster than the ground soaks it up, and the grip
and drag they give walkers and vehicles. It is the voxel world's snow and ice for the other kinds of game
(procgen landscapes, maker levels, planet landings), worked out in native code (andopy_surface.c, built
into libandopy_voxel).

    import andopy_surface as sf
    surf = sf.Surface.from_landscape(land)             # a procgen.landscape (or Surface(ground, cell...))
    surf.step(dt, "blizzard", temp=-8, heat=[(x, z, 6.0, 40.0)])   # each frame, or every second or so
    spot = surf.at(x, z)                               # depth, grip, ice, glaze, water, puddle
    speed *= sf.drag(spot.depth)                       # deep snow slows a walker
    cover = sf.Cover(surf)                             # draws it (GL), after the ground and the water
    cover.draw(r)                                      # r: the procgen.Renderer, between begin() and end()

The state sits on a grid of nodes over the ground (a landscape's own vertices, so the snow follows its
triangles). Time runs `speed` times faster for the weather than for the game (60 by default: a second of
play is a minute of weather), so snow builds up over minutes of play, not days.
"""

import ctypes
import math
from collections import namedtuple

import numpy as np

SUPPORT = 0.05  # metres of ice that hold a walker
SPEED = 60.0
NO_WATER = -1e30

Spot = namedtuple("Spot", "depth grip ice glaze water puddle", defaults=(0.0,))
STATE = ("swe", "dens", "ice", "glaze", "wet", "pool")


class SurfaceError(RuntimeError):
    pass


class _Grid(ctypes.Structure):
    _fields_ = [("w", ctypes.c_int), ("d", ctypes.c_int), ("x0", ctypes.c_float), ("z0", ctypes.c_float),
                ("cell", ctypes.c_float), ("ground", ctypes.c_void_p), ("water", ctypes.c_void_p),
                ("open", ctypes.c_void_p), ("swe", ctypes.c_void_p), ("dens", ctypes.c_void_p),
                ("ice", ctypes.c_void_p), ("glaze", ctypes.c_void_p), ("wet", ctypes.c_void_p),
                ("warm", ctypes.c_void_p), ("pool", ctypes.c_void_p)]


class _Weather(ctypes.Structure):
    _fields_ = [("hours", ctypes.c_float), ("temp", ctypes.c_float), ("snowfall", ctypes.c_float),
                ("rain", ctypes.c_float), ("sun", ctypes.c_float), ("wind", ctypes.c_float),
                ("n_heat", ctypes.c_int), ("heat", ctypes.c_void_p)]


_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib
    from andopy_gui import _platform
    lib = _platform.load_library("andopy_voxel", "ANDOPY_VOXEL_LIB", SurfaceError)
    P, I, F = ctypes.c_void_p, ctypes.c_int, ctypes.c_float
    G = ctypes.POINTER(_Grid)
    for name, res, args in (("sw_step", I, [G, ctypes.POINTER(_Weather)]), ("sw_query", I, [G, I, P, P]),
                            ("sw_mesh", I, [G, I, F, I, I, I, I, P, I]),
                            ("sw_stats", F, [G, F, ctypes.POINTER(I)])):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    _lib = lib
    return lib


def available():
    """Whether the native library loads here."""
    try:
        _load()
        return True
    except (SurfaceError, OSError, AttributeError):
        return False


def drag(depth, knee=0.5):
    """How much snow `depth` metres deep slows a walker (1 none .. 0.25): at knee height (knee metres)
    to about half. Vehicles pass their own knee (a tank's 1.2, a buggy's 0.3)."""
    d = np.maximum(np.asarray(depth, dtype=float) - 0.05, 0.0)
    out = np.maximum(1.0 / (1.0 + d / (knee * 0.9)), 0.25)
    return float(out) if out.ndim == 0 else out


def conditions(weather=None, temp=None, sun=None):
    """{temp, snowfall, rain, sun, wind} for sw_step from a procibattle weather preset (its name or
    dict, or None for clear skies): snow presets snow (and are cold unless temp says otherwise), rain
    presets rain (freezing rain below 0), the preset's light is the sun."""
    p = {}
    if weather:
        if isinstance(weather, str):
            from procibattle import weather as W
            p = W.preset(weather)
        else:
            p = dict(weather)
    snow, wet = float(p.get("snow", 0.0)), float(p.get("wet", 0.0))
    if temp is None:
        temp = -4.0 - 6.0 * snow if snow > 0 else 10.0
    wind = p.get("wind", (0.0, 0.0))
    return {"temp": float(temp), "snowfall": 0.006 * snow, "rain": 6.0 * wet,
            "sun": float(p.get("light", 1.0) if sun is None else sun) * (0.3 if snow or wet else 1.0),
            "wind": min(1.0, math.hypot(*wind) / 7.0)}


class Surface:
    """Snow, ice and glaze over a grid of ground heights: ground[j, i] at (x0 + i * cell, z0 + j * cell)
    (NaN where there is no ground), water the water's level (one height or a grid; None for none),
    open how open each node is to the sky (0..1, a grid; None all open)."""

    def __init__(self, ground, cell, origin=(0.0, 0.0), water=None, open=None):
        self.ground = np.ascontiguousarray(ground, dtype=np.float32)
        if self.ground.ndim != 2 or min(self.ground.shape) < 2:
            raise SurfaceError("ground must be a grid of at least 2 x 2 heights")
        d, w = self.ground.shape
        self.cell, self.origin = float(cell), (float(origin[0]), float(origin[1]))
        if water is None:
            water = NO_WATER
        self.water = np.ascontiguousarray(np.broadcast_to(np.asarray(water, dtype=np.float32), (d, w)))
        o = np.ones((d, w)) if open is None else np.clip(np.asarray(open, dtype=float), 0, 1)
        self.open = np.ascontiguousarray(np.broadcast_to(np.round(o * 255), (d, w)).astype(np.uint8))
        z = np.zeros((d, w), np.float32)
        self.swe, self.ice, self.glaze, self.wet, self._warm = z.copy(), z.copy(), z.copy(), z.copy(), z.copy()
        self.pool = z.copy()  # puddles: metres of standing water
        self.dens = np.full((d, w), 0.1, np.float32)
        self.version = 0
        self._grid = _Grid(w, d, self.origin[0], self.origin[1], self.cell,
                           *[a.ctypes.data for a in (self.ground, self.water, self.open, self.swe, self.dens,
                                                     self.ice, self.glaze, self.wet, self._warm, self.pool)])
        self._lib = _load()

    # ---- making one

    @classmethod
    def from_landscape(cls, land, open=None):
        """Over a procibattle Landscape (procgen.landscape): its own vertices and water level."""
        water = None if land.water is None else float(land.water)
        return cls(land.heights, land.cell, (-land.half, -land.half), water, open)

    @classmethod
    def from_function(cls, height_at, lo, hi, cell=2.0, water=None, open=None):
        """Over any ground: height_at(x, z) (vectorised, or called per node) between lo = (x0, z0) and
        hi = (x1, z1), nodes cell metres apart."""
        w = max(2, int(math.ceil((hi[0] - lo[0]) / cell)) + 1)
        d = max(2, int(math.ceil((hi[1] - lo[1]) / cell)) + 1)
        xs, zs = lo[0] + np.arange(w) * cell, lo[1] + np.arange(d) * cell
        X, Z = np.meshgrid(xs, zs)
        try:
            ground = np.asarray(height_at(X, Z), dtype=float).reshape(d, w)
        except (TypeError, ValueError):
            ground = np.array([[height_at(float(x), float(z)) for x in xs] for z in zs], dtype=float)
        return cls(ground, cell, lo, water, open)

    @classmethod
    def from_level(cls, level, cell=1.0, water=("water", "river", "pond")):
        """Over a maker level (or any procibattle nav grid with its model): the top walkable floor of
        each column, sheltered where the level's model has a roof above it, and still water where the
        model has triangles of a `water` material (they freeze over; the floor under them stays the nav
        grid's business)."""
        g = getattr(level, "grid", level)
        model = getattr(level, "model", None)
        walk = np.nonzero(g.walk)[0]
        xs = g.origin[0] + (g.node_ix[walk] + 0.5) * g.cell
        zs = g.origin[1] + (g.node_iz[walk] + 0.5) * g.cell
        ys = np.asarray(g.node_y)[walk]
        lo = (float(xs.min()) - cell, float(zs.min()) - cell) if len(walk) else (0.0, 0.0)
        w = int((xs.max() - lo[0]) // cell) + 3 if len(walk) else 2
        d = int((zs.max() - lo[1]) // cell) + 3 if len(walk) else 2
        ground = np.full((d, w), -np.inf)
        ii = np.clip(np.round((xs - lo[0]) / cell).astype(int), 0, w - 1)
        jj = np.clip(np.round((zs - lo[1]) / cell).astype(int), 0, d - 1)
        np.maximum.at(ground, (jj, ii), ys)
        level_w = np.full((d, w), NO_WATER)
        open_ = np.ones((d, w))
        if model is not None:
            tris, mats = _model_triangles(model)
            wet = np.isin(mats, list(water)) if len(mats) else np.zeros(0, bool)
            if wet.any():
                top = _raster_top(tris[wet], lo, cell, w, d)
                has = np.isfinite(top)
                level_w[has] = top[has]
                # the bed under the water (not a bridge over it, nor a ford the nav grid walks through)
                under = has & (~np.isfinite(ground) | ((ground > top - 0.05) & (ground < top + 0.3)))
                ground[under] = top[under] - 1.0
            roof = _raster_top(tris[~wet], lo, cell, w, d)
            base = np.where(np.isfinite(ground), ground, np.where(level_w > -1e29, level_w, -1e9))
            open_[roof > np.maximum(base, level_w) + 0.6] = 0.0
        ground[~np.isfinite(ground)] = np.nan
        return cls(ground, cell, lo, level_w, open_)

    # ---- weather

    def step(self, dt, weather=None, temp=None, sun=None, heat=(), speed=SPEED, **rates):
        """Advances the surface by dt seconds of play (dt * speed of weather): weather is a procibattle
        preset (name or dict) or None, temp the air in degrees C, heat [(x, z, radius, degrees), ...]
        (fires, torches, lava, engines). rates (snowfall, rain, sun, wind) override the preset's.
        Returns how many nodes hold snow, ice or glaze."""
        c = conditions(weather, temp, sun)
        c.update(rates)
        heat = np.ascontiguousarray(np.asarray(heat, dtype=np.float32).reshape(-1, 4))
        wx = _Weather(dt * speed / 3600.0, c["temp"], c["snowfall"], c["rain"], c["sun"], c["wind"],
                      len(heat), heat.ctypes.data if len(heat) else None)
        n = self._lib.sw_step(ctypes.byref(self._grid), ctypes.byref(wx))
        self.version += 1
        return n

    # ---- queries

    def query(self, xz):
        """(n, 6) float32 for points (n, 2) of (x, z): depth, grip, ice, glaze, water level, puddle depth."""
        p = np.ascontiguousarray(np.asarray(xz, dtype=np.float32).reshape(-1, 2))
        out = np.empty((len(p), 6), np.float32)
        if len(p):
            self._lib.sw_query(ctypes.byref(self._grid), len(p), p.ctypes.data, out.ctypes.data)
        return out

    def at(self, x, z):
        """A Spot (depth, grip, ice, glaze, water level or None, puddle depth) under world (x, z)."""
        d, g, i, gl, wl, pd = (float(v) for v in self.query((x, z))[0])
        return Spot(d, g, i, gl, None if wl < -1e29 else wl, pd)

    def depth_at(self, x, z):
        return self.at(x, z).depth

    def grip_at(self, x, z):
        """1 bare ground, about 0.6-0.8 on snow, 0.12 on glaze, 0.08 on ice."""
        return self.at(x, z).grip

    def frozen_at(self, x, z, support=SUPPORT):
        """Whether (x, z) is water frozen hard enough to stand on."""
        s = self.at(x, z)
        return s.water is not None and s.ice >= support

    def sheltered_at(self, x, z):
        """Whether (x, z) is under a roof (no snow, rain or sun reaches it)."""
        i, j = self._node(x, z)
        return self.open[j, i] < 128

    def surface_at(self, x, z, ground_y):
        """Where feet rest: on the snow over ground_y, or on the ice over frozen water."""
        s = self.at(x, z)
        base = s.water + 0.03 if s.water is not None and s.ice >= SUPPORT else ground_y
        return base + s.depth

    def _node(self, x, z):
        d, w = self.ground.shape
        i = int(np.clip(round((x - self.origin[0]) / self.cell), 0, w - 1))
        j = int(np.clip(round((z - self.origin[1]) / self.cell), 0, d - 1))
        return i, j

    def puddle_at(self, x, z):
        """How deep the puddle at (x, z) is (metres; 0 for none)."""
        return self.at(x, z).puddle

    def puddles(self, deeper=0.002):
        """How many nodes hold a puddle deeper than `deeper` metres."""
        return int((self.pool > deeper).sum())

    def depth(self):
        """Snow depth (metres) at every node."""
        return np.where(self.swe > 0, self.swe / np.maximum(self.dens, 0.05), 0.0)

    def stats(self, deeper=0.01):
        """(nodes with snow deeper than `deeper`, the deepest)."""
        n = ctypes.c_int(0)
        deepest = self._lib.sw_stats(ctypes.byref(self._grid), deeper, ctypes.byref(n))
        return n.value, float(deepest)

    def mesh(self, kind="snow", lift=None, region=None):
        """(n, 10) float32 vertices (x, y, z, normal, RGBA) of triangles to draw blended over the ground:
        kind "snow" (snow cover and glaze), "ice" or "puddles"; lift raises it off the ground (default 3 cm
        for snow, 2 cm over the water for ice, 1 cm over the puddle's water); region (x0, z0, x1, z1) in world
        metres or None."""
        if lift is None:
            lift = {"ice": 0.02, "puddles": 0.01}.get(kind, 0.03)
        d, w = self.ground.shape
        if region is None:
            i0, j0, i1, j1 = 0, 0, w - 1, d - 1
        else:
            i0 = int(math.floor((region[0] - self.origin[0]) / self.cell))
            j0 = int(math.floor((region[1] - self.origin[1]) / self.cell))
            i1 = int(math.ceil((region[2] - self.origin[0]) / self.cell))
            j1 = int(math.ceil((region[3] - self.origin[1]) / self.cell))
        cap = max(0, (min(i1, w - 1) - max(i0, 0)) * (min(j1, d - 1) - max(j0, 0)) * 6)
        out = np.empty((max(cap, 1), 10), np.float32)
        n = self._lib.sw_mesh(ctypes.byref(self._grid), {"ice": 1, "puddles": 2}.get(kind, 0), lift, i0, j0, i1, j1,
                              out.ctypes.data, cap)
        return out[:n]

    # ---- saving

    def state(self):
        """The changing arrays, to save (load with restore)."""
        return {k: getattr(self, k).copy() for k in STATE}

    def restore(self, state):
        for k, v in state.items():
            getattr(self, k)[...] = np.asarray(v, dtype=np.float32).reshape(self.ground.shape)
        self.version += 1


def _model_triangles(model):
    """World-space triangles (n, 3, 3) of a procibattle model, without its moving parts (doors), and the
    material of each."""
    moving = {j["part"] for j in model.meta.get("joints", [])}
    pts, mats = [], []
    for name, part in model.parts.items():
        up, skip = name, False
        while up is not None:
            if up in moving:
                skip = True
                break
            up = model.parts[up].parent
        if skip or not part.mesh.tris:
            continue
        m = np.array(model.world_matrix(name), float)
        tri = np.array([t[:3] for t in part.mesh.tris], float).reshape(-1, 3)
        pts.append((tri @ m[:3, :3].T + m[:3, 3]).reshape(-1, 3, 3))
        mats += [t[-1] for t in part.mesh.tris]
    if not pts:
        return np.zeros((0, 3, 3)), np.zeros(0, object)
    return np.concatenate(pts), np.array(mats, dtype=object)


def _raster_top(tris, lo, cell, w, d):
    """The highest of the triangles over each node (-inf where none)."""
    from procibattle import nav
    top = np.full((d, w), -np.inf)
    if len(tris):
        iz, ix, y = nav._raster(np.asarray(tris, dtype=float), lo[0] - cell / 2, lo[1] - cell / 2, cell, w, d)
        np.maximum.at(top, (iz, ix), y)
    return top


# --------------------------------------------------------------------------- drawing

_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 3) in vec4 color;
uniform mat4 view, projection;
out vec3 v_normal;
out vec3 v_world;
out vec4 v_color;
void main() {
    v_world = position;
    v_normal = normal;
    v_color = color;
    gl_Position = projection * view * vec4(position, 1.0);
}
"""

_FS = """#version 300 es
precision mediump float;
in vec3 v_normal;
in vec3 v_world;
in vec4 v_color;
uniform vec3 light_dir;
uniform vec3 light_color;
uniform vec3 ambient;
uniform vec3 eye;
uniform vec3 fog_color;
uniform float fog_near;
uniform float fog_far;
uniform float shine;
out vec4 frag;
void main() {
    if (v_color.a < 0.01) discard;
    vec3 n = normalize(v_normal);
    vec3 l = normalize(-light_dir);
    vec3 v = normalize(eye - v_world);
    vec3 light = ambient + light_color * max(dot(n, l), 0.0);
    float spec = pow(max(dot(reflect(-l, n), v), 0.0), 24.0) * shine;
    float glint = step(0.985, fract(sin(dot(floor(v_world.xz * 9.0), vec2(12.9898, 78.233))) * 43758.5453));
    vec3 rgb = v_color.rgb * light + light_color * (spec + glint * 0.25 * max(dot(n, l), 0.0));
    float fog = clamp((distance(eye, v_world) - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    frag = vec4(mix(rgb, fog_color, fog), v_color.a);
}
"""


class Cover:
    """Draws a Surface's snow and ice with a procgen.Renderer: blended over the ground, lit by the
    renderer's sun, ambient and fog. draw(r) between r.begin() and r.end(), after the ground and water and
    before what stands on them (it writes depth, so feet sink into deep snow). It rebuilds its triangles
    when the surface has stepped or the camera has moved: those within radius metres of the camera."""

    def __init__(self, surface, radius=90.0, lift=0.03):
        self.surface, self.radius, self.lift = surface, radius, lift
        self._shader = None
        self._buffers = {}
        self._built = (-1, None)

    def _gl(self):
        from andopy_gui import scene
        from andopy_gui.gl import gles as g
        if self._shader is None:
            self._shader = scene.Shader(_VS, _FS)
            for kind in ("ice", "puddles", "snow"):
                vao = g.glGenVertexArrays(1)
                g.glBindVertexArray(vao)
                vbo = g.glGenBuffers(1)
                g.glBindBuffer(g.GL_ARRAY_BUFFER, vbo)
                g.glBufferData(g.GL_ARRAY_BUFFER, np.zeros((3, 10), np.float32), g.GL_DYNAMIC_DRAW)
                for loc, size, off in ((0, 3, 0), (1, 3, 12), (3, 4, 24)):
                    g.glEnableVertexAttribArray(loc)
                    g.glVertexAttribPointer(loc, size, g.GL_FLOAT, g.GL_FALSE, 40, off)
                g.glBindVertexArray(0)
                self._buffers[kind] = [vao, vbo, 0]
        return g

    def _rebuild(self, g, centre):
        s, r = self.surface, self.radius
        region = None if centre is None else (centre[0] - r, centre[2] - r, centre[0] + r, centre[2] + r)
        for kind in ("ice", "puddles", "snow"):
            data = s.mesh(kind, self.lift if kind == "snow" else None, region)
            buf = self._buffers[kind]
            g.glBindBuffer(g.GL_ARRAY_BUFFER, buf[1])
            g.glBufferData(g.GL_ARRAY_BUFFER, data if len(data) else np.zeros((3, 10), np.float32),
                           g.GL_DYNAMIC_DRAW)
            buf[2] = len(data)
        self._built = (s.version, None if centre is None else np.array(centre, dtype=float))

    def triangles(self):
        """How many triangles of (ice, snow) it drew last (puddles: puddle_triangles)."""
        return tuple(self._buffers.get(k, [0, 0, 0])[2] // 3 for k in ("ice", "snow"))

    def puddle_triangles(self):
        return self._buffers.get("puddles", [0, 0, 0])[2] // 3

    def draw(self, r):
        g = self._gl()
        centre = None if r.camera is None else np.asarray(r.camera.position, dtype=float)
        version, where = self._built
        moved = centre is not None and (where is None or np.linalg.norm(centre - where) > self.radius * 0.25)
        if version != self.surface.version or moved:
            self._rebuild(g, centre)
        if not any(b[2] for b in self._buffers.values()):
            return
        L = r._L
        sh = self._shader.use()
        sh.set("view", r._view)
        sh.set("projection", r._proj)
        sh.set("light_dir", L.sun_dir)
        sh.set("light_color", L.sun)
        sh.set("ambient", L.ambient)
        sh.set("eye", r.camera.position)
        sh.set("fog_color", L.fog)
        sh.set("fog_near", L.fog_near)
        sh.set("fog_far", L.fog_far if L.fog_far > 0 else 1e9)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glDisable(g.GL_CULL_FACE)
        for kind, shine in (("ice", 0.9), ("puddles", 1.0), ("snow", 0.15)):
            vao, _vbo, n = self._buffers[kind]
            if n:
                sh.set("shine", shine)
                g.glBindVertexArray(vao)
                g.glDrawArrays(g.GL_TRIANGLES, 0, n)
        g.glBindVertexArray(0)
        g.glDisable(g.GL_BLEND)
        r.resume()
