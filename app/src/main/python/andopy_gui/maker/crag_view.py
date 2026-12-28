"""A cliff on the screen, for the climbing maker type (maker/climb_play.py, and the editor's maker/climb_edit.py): the
wall of procibattle's crag module, as one mesh with a colour of its own for every little cube, the rest of the mountain
in bigger ones, the valley under it, its trees and the sky.

    place = crag_view.Place(crag.Crag(plan), "dawn")
    each frame: place.draw(camera, f, t)            # the sky first, then everything
    place.gem(at, t); place.bell(at, swing)         # things on the wall, after it
"""
import math

import numpy as np

from andopy_gui import procgen, scene
from andopy_gui.gl import gles as g
from procibattle import crag as C
from procibattle.noise import rng_for

SKIES = {"dawn": (17.0, 62.0), "day": (52.0, 40.0), "dusk": (15.0, -62.0), "overcast": None, "night": (40.0, 35.0)}
BIG = 0.5                                       # a cube of the mountain's, metres
FAR = 1200.0
HANGS = 54                                      # how high the bell hangs from, in cubes of 1/32 m

_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
uniform mat4 view, projection, model;
out highp vec3 v_world;
out highp vec3 v_own;
flat out vec3 v_normal;
flat out int v_rock;
void main() {
    vec4 w = model * vec4(position, 1.0);
    v_world = w.xyz;
    v_own = position - normal * 0.004;
    v_normal = mat3(model) * normal;
    v_rock = int(uv.x + 0.5);
    gl_Position = projection * view * w;
}
"""

_FS = """#version 300 es
precision highp float;
precision highp sampler3D;
in highp vec3 v_world;
in highp vec3 v_own;
flat in vec3 v_normal;
flat in int v_rock;
uniform vec3 rocks[6];
uniform float cell, glow, shiny, vary, bright;
uniform vec3 light_dir, light_color, ambient, fog_color, eye;
uniform float fog_near, fog_far, baked;
uniform sampler3D air;
uniform vec3 corner, size;
out vec4 frag;
float hash(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yxz + 33.33);
    return fract((p.x + p.y) * p.z);
}
void main() {
    vec3 at = v_own / cell, cube = floor(at + 512.0);
    float far = distance(eye, v_world);
    vec3 n = normalize(v_normal), c = rocks[clamp(v_rock, 0, 5)];
    float near = clamp(1.6 - far * 0.022 / cell * 0.0625, 0.0, 1.0);
    c *= 1.0 + (hash(cube) - 0.5) * vary * (0.35 + 0.65 * near);
    c *= 1.0 + (hash(floor(cube / 5.0) + 91.0) - 0.5) * vary * 0.45;
    vec3 a = abs(fract(at) - 0.5), flat_ = step(abs(n), vec3(0.5));
    float edge = max(a.x * flat_.x, max(a.y * flat_.y, a.z * flat_.z));         // the seams between the cubes
    float wide = fwidth(edge) * 1.5;
    c *= 1.0 - 0.16 * smoothstep(0.44 - wide, 0.5, edge) * clamp(1.0 - wide * 3.0, 0.0, 1.0);
    float open = 1.0, sun = 1.0;
    if (baked > 0.5) {
        vec3 q = (v_world + n * 0.16 - corner) / size;
        vec2 s = texture(air, q).rg;
        open = s.r;
        sun = mix(s.g, 1.0, 0.04);
    }
    vec3 l = normalize(-light_dir), v = normalize(eye - v_world);
    float d = max(dot(n, l), 0.0);
    vec3 sky = ambient * mix(0.55, 1.1, n.y * 0.5 + 0.5) * open;
    vec3 rgb = c * (sky + light_color * (d * sun + 0.10 * open));
    rgb += light_color * shiny * sun * pow(max(dot(n, normalize(l + v)), 0.0), 30.0);
    rgb = mix(rgb, c * 1.6, glow);
    float fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    frag = vec4(mix(rgb, fog_color, fog * fog * (1.0 - glow * 0.5)) * bright, 1.0);
}
"""

_LAND_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in highp vec3 v_own;
flat in vec3 v_normal;
flat in int v_rock;
uniform sampler2D noise;
uniform vec3 grass, dry, rock;
uniform vec3 light_dir, light_color, ambient, fog_color, eye;
uniform float fog_near, fog_far, bright;
out vec4 frag;
void main() {
    vec2 p = v_world.xz;
    float far = distance(eye, v_world);
    vec3 n = normalize(cross(dFdx(v_world), dFdy(v_world)));
    n *= sign(n.y);
    vec3 a = texture(noise, p * 0.19).rgb, b = texture(noise, p * 0.021).rgb, c = texture(noise, p * 0.0033).rgb;
    vec3 col = mix(grass, dry, clamp(b.r * 1.5 - 0.4 + (c.g - 0.5) * 1.2, 0.0, 1.0));
    col *= (0.75 + 0.5 * a.g) * (0.85 + 0.3 * b.b);
    col = mix(col, rock * (0.7 + 0.6 * a.r), smoothstep(0.80, 0.62, n.y + (b.g - 0.5) * 0.12));
    float woods = smoothstep(0.50, 0.60, c.r + (b.b - 0.5) * 0.25) * smoothstep(60.0, 160.0, far);
    col = mix(col, vec3(0.13, 0.20, 0.12) * (0.6 + 0.8 * a.b), woods * 0.85);
    vec3 rgb = col * (ambient * 1.05 + light_color * max(dot(n, normalize(-light_dir)), 0.0));
    float fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    frag = vec4(mix(rgb, fog_color, 1.0 - (1.0 - fog) * (1.0 - fog)) * bright, 1.0);
}
"""

GRASS = {"granite": ((0.30, 0.40, 0.19), (0.46, 0.46, 0.25)), "sandstone": ((0.60, 0.50, 0.30), (0.74, 0.56, 0.36)),
         "limestone": ((0.36, 0.46, 0.22), (0.56, 0.54, 0.32)), "basalt": ((0.24, 0.36, 0.17), (0.34, 0.38, 0.22)),
         "ice": ((0.84, 0.88, 0.94), (0.92, 0.94, 0.98))}
WOOD = ((0.30, 0.21, 0.14), (0.15, 0.27, 0.15), (0.19, 0.33, 0.18), (0.24, 0.38, 0.20), (0.90, 0.93, 0.97),
        (0.12, 0.22, 0.13))
GEM = ((0.35, 0.85, 1.00), (0.62, 0.94, 1.00), (0.22, 0.60, 0.95), (0.85, 0.98, 1.00), (0.3, 0.7, 1.0), (1, 1, 1))
BRASS = ((0.80, 0.60, 0.24), (0.92, 0.74, 0.36), (0.60, 0.42, 0.16), (0.42, 0.29, 0.18), (0.50, 0.36, 0.23),
         (0.25, 0.24, 0.24))


def _smooth(a, b, x):
    k = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)


def _mesh(m, shade=None):
    uv = np.zeros((len(m["pos"]), 2), np.float32)
    uv[:, 0] = m["rock"]
    return scene.Mesh(m["pos"], m["nor"], uv, None, m["idx"])


def gem_cubes():
    """A crystal in little cubes: six-sided, pointed at both ends."""
    n = 11
    x, y, z = np.meshgrid(*(np.arange(k) - (k - 1) / 2 for k in (n, 15, n)), indexing="ij")
    wide = 4.4 - np.maximum(0, np.abs(y) - 2.5) * 0.95
    there = np.maximum(np.abs(x), (np.abs(x) + np.abs(z) * 1.732) / 2) < wide
    return np.where(there, 1 + (np.floor(np.arctan2(z, x) / math.pi * 3).astype(int) % 3) + (y > 5) * 1, 0)


def bell_cubes():
    """(its posts and beam, the bell that hangs from it), each in cubes of 1/32 m; the bell's middle is at its top."""
    frame = np.zeros((25, HANGS + 6, 7), int)
    frame[0:3, :, 2:5] = frame[22:, :, 2:5] = 4
    frame[:, HANGS:HANGS + 3, 2:5] = 5
    frame[0:3, 0:2, :] = frame[22:, 0:2, :] = 4
    bell = np.zeros((15, 18, 15), int)
    x, z = np.meshgrid(np.arange(15) - 7, np.arange(15) - 7, indexing="ij")
    r = np.hypot(x, z)
    for y in range(17):
        big = 7.2 if y < 2 else 6.2 - 0.16 * (y - 2) if y < 11 else 4.6 - 0.75 * (y - 11)
        bell[:, y + 1][(r <= big) & ((r > big - 1.6) | (y > 13))] = 2 if y in (2, 11) else 1 + (y < 2) * 2
    bell[6:9, 0:5, 6:9] = 6
    return frame, bell


def tree_cubes(rng, tall, snow):
    """A fir in cubes: tall of them high."""
    n = max(5, int(tall * 0.46)) | 1
    out = np.zeros((n, tall, n), int)
    x, z = np.meshgrid(np.arange(n) - n // 2, np.arange(n) - n // 2, indexing="ij")
    r, foot = np.hypot(x, z), max(1, int(tall * 0.16))
    out[n // 2, :foot + 1, n // 2] = 1
    for y in range(foot, tall):
        k = (y - foot) / max(1, tall - foot)
        tier = 1.0 - ((k * 4.0) % 1.0) * 0.42
        big = (n / 2) * (1 - k)**0.85 * tier + 0.3
        there = r + rng.uniform(-0.5, 0.35, r.shape) < big
        out[:, y][there] = rng.choice((2, 3, 4, 6), int(there.sum()), p=(0.35, 0.3, 0.15, 0.2))
        if snow:
            out[:, y][there & (rng.random(r.shape) < 0.45)] = 5
    return out


class Place:
    """See the module's doc. crag: a procibattle.crag.Crag; hour: one of SKIES; near: the wall alone, and a plain
    background (the editor's)."""

    shader = land = noise = None
    bright = 1.0                                # (less: the eyes are shut, or nearly)

    def __init__(self, crag, hour="day", near=False):
        self.crag, self.hour, self.near = crag, hour, near
        if Place.shader is None:
            Place.shader, Place.land = scene.Shader(_VS, _FS), scene.Shader(_VS, _LAND_FS)
            from andopy_gui.maker.bank_view import noise_picture
            Place.noise = scene.Texture(noise_picture())
            Place.gems = _mesh(C.greedy(gem_cubes(), (-5.5 / 32, -7.5 / 32, -5.5 / 32), 1 / 32))
            frame, bell = bell_cubes()
            Place.frame = _mesh(C.greedy(frame, (-12.5 / 32, 0, -3.5 / 32), 1 / 32))
            Place.brass = _mesh(C.greedy(bell, (-7.5 / 32, -18 / 32, -7.5 / 32), 1 / 32))
        self.sky = procgen.Sky(hour, crag.p["seed"] % 7, sun=SKIES[hour])
        self.lights = self.sky.apply(procgen.Lights())
        self.lights.fog_near, self.lights.fog_far = 40.0, 900.0
        if hour in ("dawn", "dusk", "night"):   # (nobody climbs by feel alone)
            self.lights.ambient = tuple(q * 1.7 + 0.06 for q in self.lights.ambient)
            self.lights.sun = tuple(q * 1.25 for q in self.lights.sun)
        self._own = []
        m = crag.mesh()
        self.corners, self.triangles = m["pos"], m["idx"]
        self.wall = self._keep(_mesh(m))
        self._bake()
        if not near:
            self._mountain()
            self._valley()
            self._trees()

    def _keep(self, mesh):
        self._own.append(mesh)
        return mesh

    def delete(self):
        for m in self._own:
            m.delete()
        self._own = []
        g.glDeleteTextures(1, [self.air])

    # ------------------------------------------------------------------ made once
    def _bake(self):
        step = 2
        a = self.crag.air(step, tuple(-np.asarray(self.lights.sun_dir, float)))
        a = np.ascontiguousarray(a.transpose(2, 1, 0, 3))        # (x goes fastest)
        self.air = int(g.glGenTextures(1))
        g.glBindTexture(g.GL_TEXTURE_3D, self.air)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexImage3D(g.GL_TEXTURE_3D, 0, g.GL_RG8, a.shape[2], a.shape[1], a.shape[0], 0, g.GL_RG,
                       g.GL_UNSIGNED_BYTE, a)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 4)
        for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR), (g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR),
                     (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE),
                     (g.GL_TEXTURE_WRAP_R, g.GL_CLAMP_TO_EDGE)):
            g.glTexParameteri(g.GL_TEXTURE_3D, k, v)
        self.box = tuple(float(q * step * C.CELL) for q in a.shape[2::-1])

    def _mountain(self):
        """The cliff to either side and the ground behind its top, in cubes of half a metre, with room for the wall."""
        c, rng = self.crag, rng_for("cragview", self.crag.p["seed"])
        half, wide = c.p["wide"] / 2, 58.0
        side = round((wide - half) / BIG)
        x = -half - side * BIG + (np.arange(2 * side + round(2 * half / BIG)) + 0.5) * BIG
        y = (np.arange(round((c.top + 14) / BIG)) + 0.5) * BIG
        z0 = float(c.corner[2])
        back = 88
        away = np.clip(np.abs(x) - half, 0, None)
        ends = [np.interp(y, (np.arange(c.ny) + 0.5) * C.CELL, (e + c._low) * C.CELL)
                for e in (np.median(c.face[:12], 0), np.median(c.face[-12:], 0))]
        face = np.where(x[:, None] < 0, ends[0][None], ends[1][None])
        grow = _smooth(0, 7, away)[:, None]
        face = face + 0.15 * (away > 0)[:, None] + grow * (C._waves(rng, x, y, 11.0) * 2.6 + C._waves(rng, x, y, 3.0))
        face = face + (_smooth(3, 40, away) * rng.uniform(1.0, 5.0))[:, None]
        z = z0 + (np.arange(back + round((face.max() - z0) / BIG) + 2) - back + 0.5) * BIG
        high = c.top + _smooth(1, 20, away)[:, None] * (C._waves(rng, x, z, 14.0) * 4.0 + 1.5)
        high = high + (_smooth(4, 40, z0 - z) * 5.0)[None] * (1 + 0.6 * C._waves(rng, x, z, 17.0))
        self.high = x, z, high                  # (for the trees)
        solid = (z[None, None] < face[:, :, None]) & (y[None, :, None] < high[:, None, :])
        inside = away <= 0
        solid[np.ix_(inside, np.ones(len(y), bool), z > z0)] = False
        blotch = C._waves(rng, x, y * 1.6, 6.0)
        if c.rock in ("sandstone", "limestone"):
            cuts = np.cumsum(rng.uniform(0.6, 2.6, 60))
            shade = rng.integers(1, 5, 61)[np.searchsorted(cuts, y[None] + 0.8 * C._waves(rng, x, y, 9.0) + 2)]
        else:
            shade = np.minimum(1 + (blotch > 0.2) + 2 * (C._waves(rng, x, y, 3.0, 2) > 0.4), 4)
        stuff = np.where(solid, shade[:, :, None], 0).astype(np.uint8)
        top = solid.copy()
        top[:, :-1] &= ~solid[:, 1:]
        stuff[top & (y[None, :, None] > 2)] = 5
        m = C.greedy(stuff, (x[0] - BIG / 2, 0.0, z[0] - BIG / 2), BIG, 0.002)
        self.sides, self.rest = (m["pos"], m["idx"]), self._keep(_mesh(m))

    def land_at(self, x, z):
        """How high the ground is there: the valley's."""
        c, rng = self.crag, rng_for("cragland", self.crag.p["seed"])
        x, z = np.asarray(x, float), np.asarray(z, float)
        far = np.hypot(x * 0.7, np.maximum(z, 0))
        a, b, h = rng.uniform(0, 6.28, 3)
        roll = np.sin(x / 61 + a) * np.cos(z / 53 + b) + 0.5 * np.sin(x / 23 + z / 31 + h)
        low = roll * np.clip((far - 8) * 0.06, 0, 6) - np.minimum(0.34 * np.maximum(0, far - 9), 78)
        hills = np.abs(np.sin(x / 140 + a) * np.cos(z / 170 + b)) + 0.5 * np.abs(np.sin(x / 57 + z / 71 + h))
        low = low + _smooth(330, 760, np.hypot(x, z)) * (90 + 150 * hills)
        up = np.clip(np.maximum((np.abs(x) - 44) / 34, (float(c.corner[2]) - 34 - z) / 9), 0, 1)
        up = up * _smooth(26, -14, z)
        return low + (c.top + 5 + roll * 3 - low) * _smooth(0, 1, up)

    def _valley(self):
        t = np.linspace(-1, 1, 113)
        q = np.sinh(t * 4.2) / np.sinh(4.2) * FAR * 0.8
        X, Z = np.meshgrid(q, q + 6.0, indexing="ij")
        H = self.land_at(X, Z)
        n = len(q)
        i = (np.arange(n - 1)[:, None] * n + np.arange(n - 1)).ravel()
        idx = np.concatenate([np.stack([i, i + 1, i + n], 1), np.stack([i + 1, i + n + 1, i + n], 1)])
        p = np.stack([X, H - 0.02, Z], -1).reshape(-1, 3)
        self.valley = self._keep(scene.Mesh(p, np.tile((0.0, 1.0, 0.0), (len(p), 1)), np.zeros((len(p), 2)), None, idx))

    def _trees(self):
        c, rng = self.crag, rng_for("cragtrees", self.crag.p["seed"])
        kinds, snow = [], c.rock == "ice"
        for cell, tall in ((0.25, 26), (0.25, 34), (0.5, 15), (1.0, 9)):
            kinds.append(C.greedy(tree_cubes(rng, tall, snow), (0, 0, 0), cell) | {"cell": cell})
        pos, nor, rock, idx, n = [], [], [], [], 0
        sparse = 0.45 if c.rock == "sandstone" else 1.0
        put = []
        for _ in range(int(230 * sparse)):      # down in the valley, and up behind the top
            a, far = rng.uniform(-1.35, 1.35), 13 + 200 * rng.random()**1.7
            x, z = far * math.sin(a), far * math.cos(a)
            put.append((x, float(self.land_at(x, z)) - 0.3, z, far))
        xs, zs, high = self.high
        for _ in range(int(60 * sparse)):
            i, k = rng.integers(len(xs)), rng.integers(len(zs) - 40)
            if zs[k] < c.corner[2] - 3.0 or abs(xs[i]) > c.p["wide"] / 2 + 5:
                if zs[k] < c.corner[2] - 1.0:
                    put.append((xs[i], float(np.floor(high[i, k] / BIG + 0.5)) * BIG - 0.05, zs[k], 30.0))
        for x, y, z, far in put:
            k = kinds[3 if far > 90 else 2 if far > 42 else rng.integers(2)]
            size = rng.uniform(0.75, 1.25)
            mid = np.array([k["pos"][:, 0].max() / 2, 0, k["pos"][:, 2].max() / 2])
            pos.append(((k["pos"] - mid) * size + (x, y, z)).astype(np.float32))
            nor.append(k["nor"])
            rock.append(k["rock"])
            idx.append(k["idx"] + n)
            n += len(k["pos"])
        self.trees = self._keep(_mesh({"pos": np.concatenate(pos), "nor": np.concatenate(nor),
                                       "rock": np.concatenate(rock), "idx": np.concatenate(idx)}))

    @staticmethod
    def bell_middle(at):
        """Where to strike the bell of a frame that stands at `at`."""
        return at[0], at[1] + (HANGS - 10) / 32, at[2]

    # ------------------------------------------------------------------ each frame
    def _use(self, s, model=None):
        L, r = self.lights, self.r
        s.use()
        for k, v in (("view", r.camera.view_matrix()), ("projection", r.camera.projection_matrix(r.aspect)),
                     ("model", np.eye(4, dtype=np.float32) if model is None else np.asarray(model, np.float32)),
                     ("light_dir", L.sun_dir), ("light_color", L.sun), ("ambient", L.ambient),
                     ("eye", r.camera.position), ("fog_color", L.fog), ("fog_near", L.fog_near),
                     ("fog_far", L.fog_far), ("bright", self.bright)):
            s.set(k, v)
        return s

    def cubes(self, mesh, colours, cell, model=None, glow=0.0, shiny=0.0, vary=0.22, baked=False):
        s = self._use(self.shader, model)
        for i, c in enumerate(colours):
            s.set(f"rocks[{i}]", tuple(float(q) for q in c))
        for k, v in (("cell", cell), ("glow", glow), ("shiny", shiny), ("vary", vary),
                     ("baked", 1.0 if baked else 0.0), ("air", 1)):
            s.set(k, v)
        g.glActiveTexture(g.GL_TEXTURE1)
        g.glBindTexture(g.GL_TEXTURE_3D, self.air)
        g.glActiveTexture(g.GL_TEXTURE0)
        s.set("corner", tuple(float(q) for q in self.crag.corner))
        s.set("size", self.box)
        mesh.draw()

    def draw(self, camera, f, t=0.0):
        """The sky, the mountain and the wall, by a camera; leaves the renderer (self.r) begun."""
        self.r = r = procgen.renderer()
        r.lights = self.lights
        fog = tuple(q * self.bright for q in self.lights.fog)
        scene.clear((0.16, 0.18, 0.21, 1) if self.near else (*fog, 1))
        r.begin(camera, f)
        if not self.near and self.bright > 0.5:
            self.sky.draw(r)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glEnable(g.GL_CULL_FACE)
        g.glCullFace(g.GL_BACK)
        look, ice = C.ROCKS[self.crag.rock], self.crag.rock == "ice"
        vary = 0.12 if ice else 0.24
        self.cubes(self.wall, look, C.CELL, None, 0.0, 0.35 if ice else 0.0, vary, True)
        if not self.near:
            self.cubes(self.rest, look, BIG, None, 0.0, 0.25 if ice else 0.0, vary)
            self.cubes(self.trees, WOOD, 0.25, None, 0.0, 0.0, 0.3)
            g.glDisable(g.GL_CULL_FACE)
            s = self._use(self.land)
            a, b = GRASS[self.crag.rock]
            for k, v in (("grass", a), ("dry", b), ("rock", look[0]), ("noise", 0)):
                s.set(k, v)
            self.noise.bind(0)
            self.valley.draw()
        g.glDisable(g.GL_CULL_FACE)
        r.resume()

    def gem(self, at, t, size=1.0):
        m = scene.translate(*at) @ scene.rotate_y(t * 70 % 360) @ scene.scale(size)
        self.cubes(self.gems, GEM, 1 / 32, m, 0.55 + 0.2 * math.sin(t * 2.4 + at[0] * 3), 0.6, 0.35)
        self.r.resume()

    def bell(self, at, swing=0.0):
        """at: its foot; swing: degrees."""
        self.cubes(self.frame, BRASS, 1 / 32, scene.translate(*at))
        m = scene.translate(at[0], at[1] + HANGS / 32, at[2]) @ scene.rotate_x(swing)
        self.cubes(self.brass, BRASS, 1 / 32, m, 0.0, 0.8, 0.10)
        self.r.resume()
